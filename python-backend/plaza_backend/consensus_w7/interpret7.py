"""I′ の出力の検証と変換の局所修正（pw-interpret-unit-level-move-v1、開発版）。I′ の指示文・出力仕様（pw-iprime-v3）は変えない。保存した生応答をそのまま読み直せる。

v6 までの反例（R2 の保存記録。analysis/spatial_step2_pw_v7.py quantity・move）:
  U 単位   … 「東西それぞれの木のそばに少なくとも3席」を rest_seats・単位「席」で出した証拠が、検証の E6（席・人は seats だけ）で不採用になり、木の近くの席の希望が記録に入らなかった
  L 水準   … 「12 席以上」「少なくとも 6 席」「440 m² 以上」は、数を保持するだけで（quantity_stated）、達成したかを見る記録がなかった
  M 維持   … 「減らしたくない」「そのまま残したい」（向き maintain）は下限の一覧に残すだけで、選択には使っていなかった
  V 移動   … 「南西の階段そばのベンチを西の芝生の縁へ移してほしい」は、個別の物体の操作として保留（object_specific・使えない）か、item がないので E4 で不採用になった
v7 の扱い（rules で個別に切り替える。False なら v6 と同じ）:
  unit     … 単位「席」「人」を rest_seats にも認める。「台」は bench_count だけ（台を席に換算しない）
  level    … 数量つきの継続的な希望で、span に 以上・少なくとも・最低 がある時、最低水準（level_goal・bound=min）を足す。希望そのもの（向き）の変換は v6 のまま。
             面積（m²）は I′ の数量の欄にないので、lawn_area・event_area の希望の span の「数＋m²＋以上」から規則で読む。
             「以上」「少なくとも」を十分性（追加の利益の上限）に変換しない。数だけで語のない数量（「12 席ほしい」）は水準にしない（保持だけ。v6 と同じ）
  maintain … 向き maintain の継続的な希望: 数つき（上の読み）なら最低水準、数がなければ発話時の基準案での値を下限にする（bound=floor_current）。範囲が未確定・関係つきなら作らない
  move     … 個別の物体を指し、span に移動の語がある依頼を、移動の依頼（op_goal・goal_type=object_move）にする。対象の物体は、公開の配置と公開の目印から move7.resolve_object で決める。
             一意に決まらなければ使わない（保留）。item のない移動の依頼（E4 で止まっていたもの）も受け付ける
未確定のものを必須条件や全域の希望にしない: どちらか一方（either）・均等（equal）・未定義の場所・関係つきの範囲には水準を作らない。
"""
import copy
import re
import unicodedata

from ..consensus_w2 import extract2 as X2
from ..consensus_w5 import iprime3 as I3
from ..consensus_w6 import convert6 as C6
from . import INTERPRET7_VERSION
from . import move7 as M7

RULES_V6 = {"unit": False, "level": False, "maintain": False, "move": False}
RULES_V7 = {"unit": True, "level": True, "maintain": True, "move": True}
UNIT_ITEMS7 = {"台": ("bench_count",), "席": ("seats", "rest_seats"), "人": ("seats", "rest_seats")}
E6_UNIT = re.compile(r"^E6: 単位「(席|人)」と item rest_seats が合わない")
E4_ITEM = "E4: op_request には item が要る"
RX_MIN = re.compile(r"以上|少なくとも|最低")
RX_AREA_MIN = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:m²|㎡|m2|平米|平方メートル)\s*(?:以上)|(?:少なくとも|最低(?:でも)?)\s*(\d[\d,]*(?:\.\d+)?)\s*(?:m²|㎡|m2|平米|平方メートル)")
RX_MOVE = re.compile(r"移し|移す|移して|移動|動かして|動かす|ずらし|寄せ")
AREA_ITEMS = ("lawn_area", "event_area")


def _nfkc(s):
    return unicodedata.normalize("NFKC", s or "")


def validate7(output, utterance_text, vocab, rules=None):
    """v5 の検証（iprime3.validate）を通し、v7 の規則で受け付けられる不採用だけを戻す。戻り値は v5 と同じ形に restored（戻した証拠と理由）を足したもの。"""
    rules = dict(RULES_V7, **(rules or {}))
    v = I3.validate(output, utterance_text, vocab)
    if not isinstance(output, dict) or not isinstance(output.get("evidence"), list):
        return dict(v, restored=[])
    restored, keep, extra = [], [], []
    for r in v["rejected"]:
        raw = r.get("raw")
        errs = r["errors"]
        how = None
        if isinstance(raw, dict):
            if rules["unit"] and len(errs) == 1 and E6_UNIT.match(errs[0]) and raw.get("item") == "rest_seats":
                how = "unit_seat_accepted_for_rest_seats"
            elif rules["move"] and errs == [E4_ITEM] and raw.get("type") == "op_request" and raw.get("item") is None and raw.get("object_id_text") and RX_MOVE.search(raw.get("span") or ""):
                how = "move_request_without_item"
        if how is None:
            keep.append(r)
            continue
        probe = dict(copy.deepcopy(raw), item="seats", evidence_id=raw.get("evidence_id") or f"ev{r['index'] + 1}")
        v1 = I3.validate({"evidence": [probe]}, utterance_text, vocab)
        if v1["rejected"] or not v1["items"]:
            keep.append(r)
            continue
        it = v1["items"][0]
        it["item"] = raw.get("item")
        it["_v7_restored"] = how
        extra.append((r["index"], it))
        restored.append({"index": r["index"], "evidence_id": it["evidence_id"], "rule": how, "errors_before": errs})
    idx = lambda it: int(re.sub(r"\D", "", str(it.get("evidence_id") or "")) or 0)  # noqa: E731
    items = sorted(list(v["items"]) + [it for _, it in extra], key=idx)
    return dict(v, items=items, rejected=keep, restored=restored, ok=not keep and not v["output_errors"])


def read_min_level(it):
    """証拠 1 件から最低水準の読み。戻り値: None か {value, unit, source}。数と語が span にある時だけ（数を補わない）。"""
    span = _nfkc(it.get("span"))
    q = it.get("quantity")
    item = it.get("item")
    if q and q.get("unit") in UNIT_ITEMS7 and item in UNIT_ITEMS7[q["unit"]] and q.get("mode") in ("total", "per_scope_each", "unknown") and RX_MIN.search(span):
        return {"value": q["value"], "unit": q["unit"], "source": "quantity_with_min_word"}
    if item in AREA_ITEMS:
        m = RX_AREA_MIN.search(span)
        if m:
            return {"value": float((m.group(1) or m.group(2)).replace(",", "")), "unit": "m2", "source": "area_number_in_span"}
    return None


def _level_event(it, person, uid, base, source_label, item, scope, level, group=None):
    return {"kind": "level_goal", "span": it["span"], "person": person, "utterance_id": uid, "base_proposal_id": base, "rule": "I3+interpret7", "extractor": source_label,
            "valid": {"scope": "persistent", "from_proposal": base}, "iprime_evidence_id": it["evidence_id"], "iprime_type": it["type"], "understanding": it["understanding"],
            "target": dict({"item": item, "scope": scope}, **({"group": group} if group else {})), "level": dict(level), "converter": INTERPRET7_VERSION,
            "not_inferred": ["sufficiency（追加の利益の上限）", "importance（重要度）"]}


def _scope_ok(sc):
    return sc is None or sc.get("kind") in ("geographic", "use_region")


RX_HYPO = re.compile(r"なら|のであれば|とすれば|としたら|場合")


def to_events7(items, X, person, uid, base, vocab, order=(), source_label=I3.IPRIME3_VERSION, rules=None, scene_spec=None, utterance_text=None):
    rules = dict(RULES_V7, **(rules or {}))
    out = []
    for it in items:
        t, item = it["type"], it.get("item")
        # ---- 個別の物体の移動の依頼
        if rules["move"] and t == "op_request" and it.get("object_id_text") and RX_MOVE.search(it.get("span") or ""):
            state = X.state_fn(base) if getattr(X, "state_fn", None) else None
            res = M7.resolve_object(scene_spec or X.scene.spec, state, it["object_id_text"])
            dest = M7.destination_of(it)
            conditional = bool(RX_HYPO.search(_nfkc(it.get("span"))))        # 「移すなら…」: 移動そのものの依頼ではなく、移す場合の条件。単独では操作目標にしない
            usable = bool(res.get("unique")) and not conditional
            out.append({"kind": "op_goal", "goal_type": "object_move", "span": it["span"], "person": person, "utterance_id": uid, "base_proposal_id": base, "rule": "I3+interpret7", "extractor": source_label,
                        "valid": {"scope": "this_turn", "from_proposal": base}, "iprime_evidence_id": it["evidence_id"], "iprime_type": t, "understanding": it["understanding"],
                        "target": {"item": item, "scope": None, "object_id_text": it["object_id_text"], "object_id": res.get("object_id")}, "direction": None,
                        "move": {"resolution": res, "destination": dest, "conditional": conditional}, "usable": usable, "magnitude": "unresolved", "converter": INTERPRET7_VERSION,
                        "unresolved_parts": sorted(set(list(it["unresolved"]) + ([] if res.get("unique") else ["object_not_uniquely_resolved"]) + (["conditional_on_move"] if conditional else []))),
                        "needs_clarification": None if usable else ("移す場合の条件として述べられた（移動の依頼ではない。保持するだけ）" if conditional and res.get("unique")
                                                                    else "対象の物体が、公開の配置と目印から一意に決まらない（移動の依頼は保持するだけ）"),
                        "recorded_not_scored": ["移動先の範囲（芝生の縁など）", "通り道をふさがないという条件"]})
            continue
        if it.get("_v7_restored") == "move_request_without_item":       # move の規則が切られている時はここに来ない（検証で戻さない）
            continue
        evs = C6.to_events6([it], X, person, uid, base, vocab, order, source_label)
        # ---- 水準（最低水準・現在量の維持）
        if t == "wish" and item in I3.ITEMS and it["persistence"] == "persistent" and not I3._object_problem(it, vocab):
            lv = read_min_level(it) if (rules["level"] or rules["maintain"]) else None
            is_maintain = it["direction"] == "maintain"
            want_level = (lv is not None) and ((is_maintain and rules["maintain"]) or (not is_maintain and rules["level"]))
            want_floor = is_maintain and lv is None and rules["maintain"]
            if want_level or want_floor:
                wish_evs = [e for e in evs if e["kind"] == "wish"]
                for e in wish_evs:
                    tg = e.get("target") or {}
                    sc = tg.get("scope")
                    if tg.get("relation") or not _scope_ok(sc):
                        continue                                    # 関係つき・未確定の範囲・either／equal（scope=None で relation あり）は水準にしない
                    if want_level:
                        level = {"bound": "min", "value": lv["value"], "unit": lv["unit"], "source": lv["source"]}
                    else:
                        cur = X._val(base, item, sc)
                        if cur is None:
                            continue
                        level = {"bound": "floor_current", "value": cur, "unit": None, "source": "value_at_base_proposal", "base_proposal_id": base}
                    out_ev = _level_event(it, person, uid, base, source_label, item, sc, level, tg.get("group"))
                    evs.append(out_ev)
                    if want_level and e.get("quantity_stated"):     # 数は水準として表せたので、「目標水準は表せない」の確認待ちを外す（向きが未確定なら、その確認待ちは残す）
                        nc = (e.get("needs_clarification") or "").replace("数量つきの希望の目標水準は、今の記録で表せない（数は保持するだけ）", "").strip("。 ")
                        e["needs_clarification"] = nc or None
                        e["unresolved_parts"] = [u for u in e.get("unresolved_parts", []) if u != "quantity_level"]
                        e["level_recorded"] = True
        out.extend(evs)
    return out


def interpret7(output, utterance, X, vocab, order=(), source_label=I3.IPRIME3_VERSION, rules=None, scene_spec=None):
    """抽出の出力 → 検証（v5＋v7 の受け付け）→ イベント（v6 の変換＋v7 の水準・移動）。止まった証拠は適用せず、確認待ちに種類と span を残す。"""
    rules = dict(RULES_V7, **(rules or {}))
    v = validate7(output, utterance["text"], vocab, rules)
    evs = to_events7(v["items"], X, utterance["person"], utterance["utterance_id"], utterance.get("base_proposal_id"), vocab, order, source_label, rules, scene_spec)
    if v["rejected"] or v["output_errors"]:
        ce = {"kind": "clarification", "span": utterance["text"], "person": utterance["person"], "utterance_id": utterance["utterance_id"],
              "base_proposal_id": utterance.get("base_proposal_id"), "rule": "I3-rejected", "extractor": source_label,
              "valid": {"scope": "this_turn", "from_proposal": utterance.get("base_proposal_id")},
              "reason": "抽出の出力が検証に通らなかった（その部分は記録に適用していない）", "candidates": [], "validation_rejected": True,
              "rejected": [{"index": r["index"], "errors": r["errors"]} for r in v["rejected"]], "output_errors": v["output_errors"]}
        if any(rules.values()):       # v7 の規則を一つでも使う時だけ、止まった証拠の種類・span・向きを残す（受容の判定で使う）。全て切った時は v6 と同じ本体にする
            ce["rejected_raw"] = [{"index": r["index"], "type": r["raw"].get("type"), "span": r["raw"].get("span"), "direction": r["raw"].get("direction")} if isinstance(r.get("raw"), dict)
                                  else {"index": r["index"], "type": None, "span": None, "direction": None} for r in v["rejected"]]
        evs.append(ce)
    return {"validation": v, "events": evs, "rules": rules, "version": INTERPRET7_VERSION}
