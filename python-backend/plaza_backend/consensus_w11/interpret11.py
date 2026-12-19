"""I′ の出力の検証と変換（v11。開発版・未採用）。v10 の interpret10 の結果に、次を足す。規則を既定にすると interpret10 と同じイベントになる。

  1. 範囲への追加の依頼（add_place）: 「（東西南北）側に（も）…ベンチ／席…を足して／追加／増やして」を語の類型で読み、place_goal（操作＝追加、対象＝ベンチ、場所＝その範囲、今回だけ）にする。
     I′ の構造化項目は「南側の座席を増やす向き」までで、操作（追加）と結果（純増）を区別しない。ここでは操作として別に記録し、評価の読み（追加の有無／条件付き／純増）は規則で切り替える。
     依頼の根拠部分から読めば取得経路 ②、技術失敗の発話の原発話全文から読めば ③（pipeline11 が呼ぶ）。
  2. 条件付きの希望の適用条件の常時記録（cond_record）: 移動の読みが入っていれば、cond_wish が切でも適用条件を読んで記録する（数えるかは別）。
  3. 地表別の項目への対応（surface_bind）: 地表の語のある最低水準・維持の下限・十分性を、希望と同じ規則で地表別の項目に付け替え、基準量を付け替え後の項目で数え直す。
"""
import re
import unicodedata

from ..consensus_w5 import iprime3 as I3
from ..consensus_w9 import surface9 as SF9
from ..consensus_w10 import fulltext10 as FT
from ..consensus_w10 import interpret10 as I10
from ..consensus_w10.rules10 import need_move
from .rules11 import rules11, v10_part

INTERPRET11_VERSION = "pw-interpret-place-v1"
R1, R2, R2F, R3 = I10.R1, I10.R2, I10.R2F, I10.R3
RX_ADD_PLACE = re.compile(r"(?P<lab>東|西|南|北)(?:側)?(?:に|へ)(?:も)?[^、。]{0,14}?(?:ベンチ|席|座席|いす|椅子)[^、。]{0,8}?(?:を)?(?:足し|足す|追加|増や|増設)(?!(?:し|さ)?(?:な|ず))")      # 否定（増やさない・追加しない）は依頼として読まない


def _nfkc(s):
    return unicodedata.normalize("NFKC", s or "")


def read_add_place(text):
    """範囲への追加の依頼を読む。戻り値: [{label, matched, in_conditional_sentence}]。条件の語（…を移すなら）と同じ文にあれば印を付ける（どこまで掛かるかは決めない）。"""
    t = _nfkc(text)
    out = []
    for sent in [s for s in re.split(r"。", t) if s]:
        cm = FT.RX_COND_MOVE.search(sent)
        for m in RX_ADD_PLACE.finditer(sent):
            out.append({"label": m.group("lab"), "matched": m.group(0), "in_conditional_sentence": bool(cm and m.start() >= cm.end()),
                        "cond_object_text": cm.group("obj").strip() if (cm and m.start() >= cm.end()) else None})
    return out


def place_goal_events(texts, utterance, X, route, spec=None, state=None):
    from ..consensus_w2 import extract2 as X2
    from ..consensus_w7 import move7 as M7
    uid, p, base = utterance["utterance_id"], utterance["person"], utterance.get("base_proposal_id")
    out, seen = [], set()
    for text in texts:
        for r in read_add_place(text):
            if r["label"] in seen:
                continue
            seen.add(r["label"])
            sc = X2.resolve_scope(X.geo, X.regions, r["label"], "seats")
            res = M7.resolve_object(spec, state, r["cond_object_text"]) if (r["cond_object_text"] and spec is not None and state is not None) else None
            out.append({"kind": "place_goal", "action": "add", "object": "bench", "target": {"item": "seats", "scope": sc}, "scope_label": r["label"], "span": r["matched"], "person": p, "utterance_id": uid,
                        "base_proposal_id": base, "rule": "interpret11.place_goal", "extractor": INTERPRET11_VERSION, "valid": {"scope": "this_turn", "from_proposal": base}, "acquired_by": route,
                        "cond": {"in_conditional_sentence": r["in_conditional_sentence"], "object_id": (res or {}).get("object_id") if (res or {}).get("unique") else None,
                                 "note": "条件の語と同じ文にある。条件がこの句まで掛かるかは文面から決まらない" if r["in_conditional_sentence"] else None},
                        "distinct_from": ["範囲内の席数の純増（結果）", "全体の最低数量"], "usable": not (sc and sc.get("kind") == "unresolved")})
    return out


def _bind_surface(evs, X, base, ext):
    from ..consensus_w10 import surface10 as SF10
    read = SF10.surface_from_text10 if ext else SF9.surface_from_text
    bound = []
    for e in evs:
        t = e.get("target") or {}
        if e.get("kind") not in ("level_goal", "sufficiency") or t.get("item") != "event_area":
            continue
        sc = t.get("scope")
        if sc is not None and sc.get("kind") not in (None, "site", "geographic"):
            continue
        r = read(e.get("span"))
        if r["status"] != "determined":
            continue
        item = f"surf_{r['surface']}"
        e["target"] = dict(t, item=item)
        e["retargeted_from"] = "event_area"
        if e["kind"] == "sufficiency":
            e["base_value"] = X._val(base, item, sc)
        elif (e.get("level") or {}).get("bound") == "floor_current":
            e["level"] = dict(e["level"], value=X._val(base, item, sc))
        bound.append({"kind": e["kind"], "item": item, "span": e.get("span")})
    return bound


def interpret11(output, utterance, X, vocab, order=(), source_label=I3.IPRIME3_VERSION, rules=None, scene_spec=None):
    rules = rules11(**(rules or {}))
    r10 = v10_part(rules)
    read_only = False
    if rules["cond_record"] and need_move(r10) and r10["cond_wish"] == "off":
        r10["cond_wish"] = "on"                    # 適用条件を読むだけ（数えるかは conditions11 が規則の cond_wish で決める）
        read_only = True
    r = I10.interpret10(output, utterance, X, vocab, order, source_label, rules=r10, scene_spec=scene_spec)
    evs = r["events"]
    added = dict(r["added"], cond_read_only=read_only)
    if rules["surface_bind"] and r10["surface"]:
        added["surface_bound"] = _bind_surface(evs, X, utterance.get("base_proposal_id"), r10["surface"] == "ext")
    if rules["add_place"] != "off":
        spans = [it.get("span") for it in (r["validation"].get("items") or []) if isinstance(it, dict) and it.get("type") == "op_request"]
        base = utterance.get("base_proposal_id")
        state = X.state_fn(base) if getattr(X, "state_fn", None) else None
        pe = place_goal_events(spans, utterance, X, R2, scene_spec or X.scene.spec, state)
        evs = evs + pe
        added["place_goals"] = [{"label": e["scope_label"], "span": e["span"], "acquired_by": e["acquired_by"]} for e in pe]
    return dict(r, events=evs, rules=rules, added=added, version=INTERPRET11_VERSION, interpret10_version=r["version"])
