"""実LLM抽出器 I′ の新版（pw-iprime-v2-spec-draft）: 入出力仕様・指示文案・検証・イベントへの変換。今回は送信しない（仕様とモックでの接続確認だけ）。

役割分担（R1 の I′ と同じ）: LLM は発話の意味と根拠の範囲（span）の抽出だけを担当する。人物別の記録への適用・重み・幾何・効用・選択は
数理処理が担当する（LLM に重み・効用・配置案を出させない）。
R1 の I′（consensus_w1.llm_extract、pw-llm-extract-v1）との違い: 向き・数量と単位・複数範囲と未定義の場所・近接関係・今回限りの優先・
復元（水準／場所・形、基準案）・譲歩の対象・反応（受容・保留・修正要求）・理解の程度（full／partial／none）と未確定の欄 を出力に持つ。
入力・出力・対応する種類が違うので、R1 の成績をこの版の性能として使わない。

三つの段を分ける:
  1. 抽出した証拠（evidence）… LLM の出力。span と意味の欄だけ
  2. 検証（validate）        … 形式・列挙値・span が発話の部分文字列か・種類ごとの必須欄・持続性の整合・単位と項目の整合・
                                数量の数字が発話にあるか・禁止欄（重み・効用・順位など）。違反した証拠は適用せずに記録する（黙って直さない）
  3. 変換と適用（to_events → RecordStore4.apply_event）… 公開の場面で範囲を解決し、基準量・復元の基準を公開の案から引く。
                                未確定の部分がある操作は usable=False（実行しない）。確認できた部分は保持する
送信する情報は公開情報だけ（発話・中立の話者ラベル・基準案のラベル・公開の場所の語彙・追加できる物体・直前の公開発話・公開の案のラベルの列）。
"""
import copy
import json
import re

from ..consensus_w2 import extract2 as X2
from . import IPRIME2_VERSION
from . import extract4 as X4

ITEMS = ("lawn_area", "seats", "event_area", "rest_seats")
ITEMS_Q = ITEMS + ("bench_count",)
TYPES = ("wish", "op_request", "importance_comparison", "situational_priority", "sufficiency", "tolerance", "withdrawal", "not_required", "restore_request",
         "conditional_concession", "acceptance", "hold", "revise_request", "unsupported", "unclear")
SCOPE_TYPES = ("none", "label", "multi", "undefined_place", "relation")
PERSIST = ("persistent", "this_turn", "this_proposal", "until_changed", "conditional", "unknown")
EXPECTED_PERSIST = {"wish": ("persistent", "conditional"), "op_request": ("this_turn",), "importance_comparison": ("persistent",), "situational_priority": ("this_turn",),
                    "sufficiency": ("until_changed",), "tolerance": ("until_changed", "this_turn"), "withdrawal": ("persistent",), "not_required": ("persistent",),
                    "restore_request": ("this_turn",), "conditional_concession": ("this_turn", "conditional"), "acceptance": ("this_proposal",), "hold": ("this_proposal",),
                    "revise_request": ("this_proposal",), "unsupported": PERSIST, "unclear": PERSIST}
NEEDS_ITEM = ("wish", "op_request", "sufficiency", "tolerance", "withdrawal", "not_required", "restore_request")
NEEDS_PAIR = ("importance_comparison", "situational_priority")
ALLOWED_KEYS = ("evidence_id", "type", "span", "item", "object_text", "scope", "direction", "quantity", "persistence", "comparison", "restore", "concession",
                "change_marker", "understanding", "unresolved", "topic", "note")
FORBIDDEN_FIELD = re.compile(r"weight|utility|score|rank|importance_value|probability|layout|proposal_plan|coordinates", re.I)
UNIT_ITEM = {"台": "bench_count", "席": "seats", "人": "seats"}
EMPTY = {"evidence_id": None, "type": None, "span": None, "item": None, "object_text": None, "scope": {"type": "none", "labels": [], "logic": None, "text": None},
         "direction": None, "quantity": None, "persistence": "unknown", "comparison": None, "restore": None, "concession": None, "change_marker": False,
         "understanding": "full", "unresolved": [], "topic": None, "note": None}

OUTPUT_SCHEMA = {
    "version": IPRIME2_VERSION,
    "top": {"evidence": "list（根拠のない発話は空）"},
    "evidence_item": {
        "type": list(TYPES), "span": "根拠の部分（発話の原文のまま）",
        "item": list(ITEMS_Q) + [None], "object_text": "物体の語（カタログにない物体・述べていない時は null）",
        "scope": {"type": list(SCOPE_TYPES), "labels": "場所の語（公開の語彙にあるもの）", "logic": ["each", "either", "equal", None], "text": "原文の場所の言い方"},
        "direction": ["+", "-", "maintain", None],
        "quantity": {"value": "正の整数（発話にある数字だけ）", "unit": ["台", "席", "人"], "mode": ["delta", "total", "per_scope_each", "unknown"]},
        "persistence": list(PERSIST),
        "comparison": {"preferred": "重視する・守る側の item", "over": "劣後する・減ってよい側の item"},
        "restore": {"aspect": ["level", "shape_location", "unspecified"], "reference": ["previous", "initial", "named", "unknown"], "reference_proposal": "named の時の案のラベル"},
        "concession": {"decrease_of": "減ってよいと述べた item", "magnitude_word": "少し・多少などの語（量は決めない）"},
        "change_marker": "考えを変える語（やっぱり等）があれば true",
        "understanding": ["full", "partial", "none"], "unresolved": "partial・none の時に、決まらなかった欄の名前", "topic": "unsupported の短い説明", "note": "補足（任意）"},
}

SYSTEM_PROMPT_DRAFT = """広場の配置を話し合う参加者の発話から、配置の評価に使う根拠を抜き出してください。案を作る・評価する・気持ちや重要度の数値を推測することはしません。書かれていることだけを、決まらない部分は決まらないまま記録します。

評価項目 item:
lawn_area=芝生の広さ / seats=座れる量（席数） / event_area=イベントや催しに使える広さ / rest_seats=木の近くや木陰で休める席 / bench_count=ベンチの台数（数量つきの依頼で単位が「台」の時だけ）
どれにも当たらない内容に item を作らない（type は unsupported、topic に短い説明、item は null）。

種類 type と持続性 persistence:
wish=持続する希望（persistent。「〜の日だけ」など条件つきは conditional）
op_request=次の案に向けた一回の操作の依頼（this_turn。継続的な希望にしない）
importance_comparison=今後も続く、2項目のどちらを重視するかの表明（persistent。comparison に preferred と over）
situational_priority=「今回は」「この案では」と限定した優先（this_turn。comparison に preferred と over）
sufficiency=今の案の量で足りているという表明（until_changed。重要度が低い・撤去してよいとは読まない）
tolerance=ここまでなら減ってよい・変わってよいという条件の表明（until_changed）
withdrawal=以前の希望の取り下げ（persistent） / not_required=必ずしも必要ではない。反対ではない（persistent）
restore_request=前の状態に戻す依頼（this_turn。restore に aspect と reference）
conditional_concession=一方が減るのを今回だけ認めて他方を求める表明（this_turn。comparison の over と concession.decrease_of に減ってよい側）
acceptance=いま示されている案の受容 / hold=保留 / revise_request=対象を述べない修正の要求（いずれも this_proposal）
unclear=対象を特定できず確認が必要

欄の規則:
- span は根拠の部分を原文のまま。1つの発話から意味ごとに複数の evidence を出してよい。根拠のない発話は evidence を空にする。
- direction: 増やす・広げる・ほしい＝"+"、減らす・狭くする＝"-"、今のまま保つ＝"maintain"。向きを述べていなければ null。
- scope: 場所を述べていなければ type="none"。語彙にある場所は type="label" と labels。「東西両方に」＝type="multi", logic="each"、「どちらかに」＝"either"、「均等に」＝"equal"。語彙にない場所（例: 池のそば）は type="undefined_place" と text。「木の近くに」「トイレの近くに」など物との近さは type="relation" と text。場所を敷地全体に置き換えない。
- quantity: 発話にある数字だけ。単位は 台（ベンチの台数）・席・人。mode は 追加＝delta、合計＝total、「東西に n ずつ」＝per_scope_each、追加か合計か決まらなければ unknown。数字のない発話に数量を作らない。
- 物体がベンチ・座席でない時（テーブル・遊具・ステージなど）は type="unsupported"、object_text にその語。台数だけを取り出してベンチの依頼にしない。
- restore.aspect: 「元の広さ・数に」＝level、「元の形・位置・場所に」＝shape_location、「元に戻して」だけ＝unspecified。reference: 述べていなければ previous、「最初の状態」＝initial、案を名指し＝named と reference_proposal。
- 話者が述べていない優先順位・重み・許容量を作らない。2つを並べて挙げただけなら wish を2つにし、比較にしない。
- システムや他の人が出した案は、話者の好みの根拠にしない。context は指示語や「やっぱり」の理解にだけ使う。
- 一部しか読み取れない時は understanding="partial" とし、unresolved に決まらなかった欄の名前を書く。重み・効用・順位・配置案の欄は出力しない。

出力は次の形の JSON だけ:
{"evidence":[{"type":"","span":"","item":null,"object_text":null,"scope":{"type":"none","labels":[],"logic":null,"text":null},"direction":null,"quantity":null,"persistence":"","comparison":null,"restore":null,"concession":null,"change_marker":false,"understanding":"full","unresolved":[],"topic":null}]}"""

USER_KEYS = ("utterance", "speaker", "base_proposal", "place_labels", "addable_objects", "proposal_labels", "context")


def public_vocabulary(scene, geo_scopes):
    labels = sorted(geo_scopes)
    reg = sorted({lab for r in scene.spec["initial"]["regions"] for lab in (r.get("labels") or [])})
    types = scene.spec.get("edit_permission", {}).get("types", {})
    return {"place_labels": sorted(set(labels) | set(reg)), "addable_objects": sorted(t for t, v in types.items() if v.get("add"))}


def build_user_payload(utterance_text, speaker_label, base_label, vocab, proposal_labels=(), context=()):
    """I′ へ送るとしたらこの入力（公開情報だけ）。"""
    return {"utterance": utterance_text, "speaker": speaker_label, "base_proposal": base_label, "place_labels": list(vocab["place_labels"]),
            "addable_objects": list(vocab["addable_objects"]), "proposal_labels": list(proposal_labels), "context": [dict(c) for c in context]}


def build_request(payload, model=None, max_completion_tokens=1200, reasoning_effort="low"):
    ex = sorted(set(payload) - set(USER_KEYS))
    if ex:
        raise ValueError(f"I′ の入力に許可外の鍵: {ex}")
    return {"model": model, "messages": [{"role": "system", "content": SYSTEM_PROMPT_DRAFT}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False, sort_keys=True)}],
            "max_completion_tokens": max_completion_tokens, "response_format": {"type": "json_object"}, "reasoning_effort": reasoning_effort}


# ------------------------------------------------------------------ 検証
def _norm(s):
    return re.sub(r"\s+", "", s or "")


def validate(output, utterance_text, vocab):
    """戻り値: {ok, items:[正規化した証拠], rejected:[{index, errors, raw}], warnings:[...], output_errors:[...]}。違反した証拠は適用しない。"""
    res = {"ok": True, "items": [], "rejected": [], "warnings": [], "output_errors": []}
    if not isinstance(output, dict) or not isinstance(output.get("evidence"), list):
        return dict(res, ok=False, output_errors=["E1: 出力が {\"evidence\": [...]} の形でない"])
    extra_top = sorted(set(output) - {"evidence"})
    if extra_top:
        res["output_errors"].append(f"E1: 最上位に許可外の鍵 {extra_top}")
    utt = _norm(utterance_text)
    for i, raw in enumerate(output["evidence"]):
        errs, warns = [], []
        if not isinstance(raw, dict):
            res["rejected"].append({"index": i, "errors": ["E1: 証拠が辞書でない"], "raw": raw})
            continue
        bad_keys = sorted(k for k in raw if k not in ALLOWED_KEYS)
        if bad_keys:
            errs.append(f"E9: 許可外の欄 {bad_keys}" + ("（重み・効用・順位・配置案は出力しない）" if any(FORBIDDEN_FIELD.search(k) for k in bad_keys) else ""))
        it = dict(copy.deepcopy(EMPTY), **{k: copy.deepcopy(v) for k, v in raw.items() if k in ALLOWED_KEYS})
        it["scope"] = dict(EMPTY["scope"], **(it.get("scope") or {}))
        it["evidence_id"] = it.get("evidence_id") or f"ev{i + 1}"
        t = it["type"]
        if t not in TYPES:
            errs.append(f"E3: type {t!r} は定義にない")
        if not it["span"] or _norm(it["span"]) not in utt:
            errs.append("E2: span が発話の部分文字列でない")
        if it["item"] is not None and it["item"] not in ITEMS_Q:
            errs.append(f"E3: item {it['item']!r} は定義にない")
        if it["direction"] not in ("+", "-", "maintain", None):
            errs.append(f"E3: direction {it['direction']!r}")
        if it["persistence"] not in PERSIST:
            errs.append(f"E3: persistence {it['persistence']!r}")
        if it["scope"]["type"] not in SCOPE_TYPES:
            errs.append(f"E3: scope.type {it['scope']['type']!r}")
        if it["understanding"] not in ("full", "partial", "none"):
            errs.append(f"E3: understanding {it['understanding']!r}")
        if t in NEEDS_ITEM and it["item"] is None:
            errs.append(f"E4: {t} には item が要る")
        if t in NEEDS_PAIR or t == "conditional_concession":
            c = it["comparison"] or {}
            if c.get("preferred") not in ITEMS or c.get("over") not in ITEMS or c.get("preferred") == c.get("over"):
                errs.append(f"E4: {t} には異なる2項目の comparison（preferred・over）が要る")
        if t in EXPECTED_PERSIST and it["persistence"] in PERSIST and it["persistence"] not in EXPECTED_PERSIST[t]:
            errs.append(f"E5: {t} の persistence は {list(EXPECTED_PERSIST[t])} のいずれか（{it['persistence']} は不整合。持続する希望と今回限りの操作を混ぜない）")
        q = it["quantity"]
        if q is not None:
            if not isinstance(q, dict) or not isinstance(q.get("value"), int) or isinstance(q.get("value"), bool) or q.get("value") <= 0:
                errs.append("E6: quantity.value は正の整数")
            elif str(q["value"]) not in re.sub(r"[０-９]", lambda m: str("０１２３４５６７８９".index(m.group(0))), utterance_text):
                errs.append(f"E8: 数量 {q['value']} が発話にない")
            if isinstance(q, dict):
                if q.get("unit") not in UNIT_ITEM:
                    errs.append(f"E6: quantity.unit {q.get('unit')!r}")
                elif t != "unsupported" and it["item"] is not None and UNIT_ITEM[q["unit"]] != it["item"]:
                    errs.append(f"E6: 単位「{q['unit']}」と item {it['item']} が合わない（台＝bench_count、席・人＝seats）")
                if q.get("mode") not in ("delta", "total", "per_scope_each", "unknown"):
                    errs.append(f"E6: quantity.mode {q.get('mode')!r}")
            if t not in ("op_request", "unsupported", "wish", "sufficiency", "tolerance"):
                errs.append(f"E6: {t} に quantity は付けない")
        if t == "restore_request":
            r = it["restore"] or {}
            if r.get("aspect") not in ("level", "shape_location", "unspecified") or r.get("reference") not in ("previous", "initial", "named", "unknown"):
                errs.append("E4: restore_request には restore.aspect と restore.reference が要る")
            if r.get("reference") == "named" and not r.get("reference_proposal"):
                errs.append("E4: reference=named には reference_proposal が要る")
        if it["scope"]["type"] in ("label", "multi"):
            unknown = [l for l in it["scope"].get("labels") or [] if l not in vocab["place_labels"]]
            if not it["scope"].get("labels"):
                errs.append("E7: scope.labels が空")
            elif unknown:
                warns.append(f"W7: 公開の語彙にない場所 {unknown} → 未定義の場所として保留")
                it["scope"] = {"type": "undefined_place", "labels": [], "logic": None, "text": "・".join(unknown)}
            if it["scope"]["type"] == "multi" and it["scope"].get("logic") not in ("each", "either", "equal"):
                errs.append("E7: scope.type=multi には logic（each・either・equal）が要る")
        if it["understanding"] != "full" and not it["unresolved"]:
            warns.append("W10: understanding が full でないのに unresolved が空")
        if errs:
            res["rejected"].append({"index": i, "evidence_id": it["evidence_id"], "errors": errs, "raw": raw})
        else:
            res["items"].append(it)
        res["warnings"].extend({"index": i, "warning": w} for w in warns)
    res["ok"] = not res["rejected"] and not res["output_errors"]
    return res


# ------------------------------------------------------------------ イベントへの変換（記録への適用は呼び出し側）
def _scope_of(X, it, item):
    sc = it["scope"]
    if sc["type"] == "none":
        return None, None
    if sc["type"] == "label":
        labs = sc["labels"]
        if len(labs) == 1:
            return X2.resolve_scope(X.geo, X.regions, labs[0], item), None
        return {"kind": "unresolved", "label": "/".join(labs), "reason": "multiple_labels", "basis": f"場所の言葉が複数 {labs}"}, None
    if sc["type"] == "undefined_place":
        return {"kind": "unresolved", "label": sc.get("text"), "reason": "label_not_defined", "basis": f"『{sc.get('text')}』は定義済みの範囲・領域ラベルにない（敷地全体にしない）"}, None
    if sc["type"] == "relation":
        return None, f"near:{sc.get('text')}"
    return None, None


def to_events(items, X, person, uid, base, source_label=IPRIME2_VERSION):
    """検証を通った証拠 → 記録用のイベント（v3・v4 の形）。X は extract4.Extractor4（公開の場面・公開の案の値・配置）。"""
    out = []

    def mk(kind, it, valid, **kw):
        d = {"kind": kind, "span": it["span"], "person": person, "utterance_id": uid, "base_proposal_id": base, "rule": "I2", "extractor": source_label,
             "valid": {"scope": valid, "from_proposal": base}, "iprime_evidence_id": it["evidence_id"], "understanding": it["understanding"],
             "unresolved_parts": list(it["unresolved"])}
        d.update(kw)
        return d

    for it in items:
        t, item = it["type"], it["item"]
        sc, rel = _scope_of(X, it, item) if item else (None, None)
        d = it["direction"]
        if t == "wish":
            if item not in ITEMS:
                out.append(mk("unsupported", it, "persistent", target={"item": None, "object_text": it.get("object_text")}, feature="count_wish", label="台数そのものの継続的な希望",
                              need="台数を評価項目として持つ定義", usable=False))
                continue
            d = d or "+"
            if it["scope"]["type"] == "multi":
                labs, logic = it["scope"]["labels"], it["scope"]["logic"]
                if logic == "each":
                    gid = f"{uid}:each:{'|'.join(labs)}"
                    for lab in labs:
                        s2 = X2.resolve_scope(X.geo, X.regions, lab, item)
                        out.append(mk("wish", it, "persistent", target={"item": item, "scope": s2, "objects": X2.TARGET_OBJECTS.get(item), "group": {"id": gid, "logic": "each", "labels": labs}},
                                      direction=d, evaluability=X2.evaluability("wish", item, s2, d)))
                else:
                    r2 = f"{logic}:{'|'.join(labs)}"
                    out.append(mk("wish", it, "persistent", target={"item": item, "scope": None, "relation": r2, "objects": X2.TARGET_OBJECTS.get(item),
                                                                      "group": {"id": f"{uid}:{r2}", "logic": logic, "labels": labs}},
                                  direction=d, evaluability={"category": 4, "reason": f"複数範囲の論理『{logic}』の評価方法がない（保持だけ）"}))
                continue
            tgt = {"item": item, "scope": sc, "objects": X2.TARGET_OBJECTS.get(item)}
            if rel:
                tgt["relation"] = rel
            out.append(mk("conditional_wish" if it["persistence"] == "conditional" else "wish", it, it["persistence"], target=tgt, direction=d,
                          change_marker=bool(it["change_marker"]), evaluability=X2.evaluability("wish", item, sc, d, rel)))
        elif t == "op_request":
            q = it["quantity"]
            if q is None:
                usable = not (sc and sc.get("kind") == "unresolved") and not rel and d in ("+", "-", "maintain")
                out.append(mk("op_goal", it, "this_turn", target={"item": item, "scope": sc, "objects": X2.TARGET_OBJECTS.get(item)}, direction=d, goal_type="direction",
                              usable=usable, magnitude="unresolved", needs_clarification=None if usable else "範囲・関係・向きのいずれかが未確定",
                              evaluability=X2.evaluability("op_goal", item, sc, d or "+")))
                continue
            unresolved = list(it["unresolved"])
            obj = it.get("object_text")
            if obj and not X4.BENCH_WORDS.search(obj):
                out.append(mk("unsupported", it, "this_turn", target={"item": None, "object_text": obj, "scope": None}, feature="uncatalogued_object", label=f"『{obj}』（公開のカタログにない物体）",
                              need="種類の登録（寸法・定員・置ける場所）と、その数え方", usable=False, quantity_class="object_unsupported",
                              quantity_request={"value": q["value"], "unit": q["unit"], "mode": q["mode"], "object_text": obj}))
                continue
            qq = {"item": item, "unit": q["unit"], "value": q["value"], "mode": "capacity_unresolved" if q["mode"] == "unknown" and q["unit"] == "人" else q["mode"], "scope": sc}
            if sc and sc.get("kind") == "unresolved":
                unresolved.append("scope")
            if rel:
                qq["relation"] = rel
                unresolved.append("relation")
            if q["mode"] == "unknown":
                unresolved.append("delta_or_total")
            if q["mode"] == "per_scope_each":
                labs = it["scope"]["labels"] if it["scope"]["type"] == "multi" else []
                if len(labs) < 2:
                    unresolved.append("per_scope_labels")
                qq["per_scope"] = {lab: q["value"] for lab in labs}
                qq["scope"] = None
                qq["delta_or_total"] = "delta" if d == "+" else "unresolved"
                if d != "+":
                    unresolved.append("delta_or_total")
            unresolved = sorted(set(unresolved))
            usable = not unresolved
            qq["usable"] = usable
            out.append(mk("op_goal", it, "this_turn", target={"item": item, "scope": qq["scope"]}, direction="+", goal_type="quantity", quantity=qq, usable=usable, magnitude="stated",
                          confirmed_parts={"value": q["value"], "unit": q["unit"], "mode": q["mode"]}, unresolved_parts=unresolved,
                          needs_clarification=None if usable else f"未確定: {unresolved}"))
        elif t in ("importance_comparison", "situational_priority"):
            c = it["comparison"]
            out.append(mk(t, it, "persistent" if t == "importance_comparison" else "this_turn", target={"items": [c["preferred"], c["over"]]},
                          comparison={"preferred": c["preferred"], "over": c["over"]}, change_marker=bool(it["change_marker"])))
        elif t == "sufficiency":
            out.append(mk("sufficiency", it, "until_changed", target={"item": item, "scope": sc}, base_value=X._val(base, item, sc),
                          not_inferred=["lower_importance", "removal_permitted", "absolute_upper_bound"]))
        elif t == "tolerance":
            out.append(mk("tolerance", it, it["persistence"], target={"item": item, "scope": sc}, direction=d, quantity=it["quantity"]))
        elif t in ("withdrawal", "not_required"):
            out.append(mk(t, it, "persistent", target={"item": item, "scope": sc}, direction=None))
        elif t == "restore_request":
            r = it["restore"]
            ref = X.prev_of(base) if r["reference"] in ("previous", "unknown") else "P000" if r["reference"] == "initial" else r.get("reference_proposal")
            res = {"previous": "previous_proposal_assumed", "unknown": "previous_proposal_assumed", "initial": "named_initial", "named": "named_proposal"}[r["reference"]]
            tv = X._val(ref, item, sc) if ref else None
            cur = X._val(base, item, sc)
            ok = not (sc and sc.get("kind") == "unresolved") and ref is not None and tv is not None
            e = mk("restore_request", it, "this_turn", target={"item": item, "scope": sc, "objects": X2.TARGET_OBJECTS.get(item)}, goal_type="restore",
                   reference_proposal_id=ref, reference_resolution=res if ref else "no_referent", target_value=tv, current_value=cur,
                   direction=None if tv is None or cur is None else ("+" if tv > cur else "-" if tv < cur else "maintain"), usable=ok,
                   needs_clarification=None if ok else "復元の基準（どの案の状態か）が決まらない", restore_aspect=r["aspect"])
            e.update(X.shape_detail(item, sc, base, ref))
            out.append(e)
        elif t == "conditional_concession":
            c = it["comparison"]
            con = it["concession"] or {}
            out.append(mk("conditional_concession", it, "this_turn", target={"items": [c["preferred"], c["over"]]}, comparison={"preferred": c["preferred"], "over": c["over"]},
                          condition={"base_proposal_id": base, "decrease_of": con.get("decrease_of") or c["over"], "magnitude_word": con.get("magnitude_word"), "magnitude": "unresolved"},
                          explicit_tolerance={"item": con.get("decrease_of") or c["over"], "direction": "-", "magnitude": "unresolved", "valid": "this_turn"}))
        elif t == "acceptance":
            out.append(mk("acceptance", it, "this_proposal", target={"proposal_id": base}, reaction="accept"))
        elif t in ("hold", "revise_request"):
            out.append(mk("plan_reaction", it, "this_proposal", target={"proposal_id": base}, reaction="hold" if t == "hold" else "revise"))
        elif t == "unsupported":
            out.append(mk("unsupported", it, it["persistence"], target={"item": None, "object_text": it.get("object_text"), "scope": None}, feature="uncatalogued", label=it.get("topic") or it.get("object_text"),
                          need="評価項目・物体の種類の定義", usable=False, quantity_request=it["quantity"]))
        else:
            out.append(mk("clarification", it, "this_turn", reason=it.get("note") or "対象を特定できない", candidates=[]))
    return out


def interpret(output, utterance, X, vocab, source_label=IPRIME2_VERSION):
    """抽出の出力 → 検証 → イベント。違反した証拠があれば、その分は適用せず needs_review を立てる（他の証拠は保持する）。"""
    v = validate(output, utterance["text"], vocab)
    evs = to_events(v["items"], X, utterance["person"], utterance["utterance_id"], utterance.get("base_proposal_id"), source_label)
    if v["rejected"] or v["output_errors"]:
        evs.append({"kind": "clarification", "span": utterance["text"], "person": utterance["person"], "utterance_id": utterance["utterance_id"],
                    "base_proposal_id": utterance.get("base_proposal_id"), "rule": "I2-rejected", "extractor": source_label,
                    "valid": {"scope": "this_turn", "from_proposal": utterance.get("base_proposal_id")},
                    "reason": "抽出の出力が検証に通らなかった（その部分は記録に適用していない）", "candidates": [],
                    "rejected": [{"index": r["index"], "errors": r["errors"]} for r in v["rejected"]], "output_errors": v["output_errors"]})
    return {"validation": v, "events": evs}
