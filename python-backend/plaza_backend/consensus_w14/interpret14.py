"""希望の解釈（pw-interpret-v14、開発版・未採用）。interpret13 の結果を後から直す（interpret13 は変えない）。

修正（規則名は RULES14_DEFAULT。どれも未採用の開発規則）:
  stage_relation      … 「中央とつながるステージ」の「中央」を設置場所（stage_count@中央）として読まない。全文の規則の stage_count の範囲の語が「〜と（つながる・一体・続く）」の関係を表す時は stage_center_link に読み替え、既にあれば落とす
  contained_dedup     … 全文の規則（③）の根拠が、構造化結果（①）の同じ種類の物体の根拠の span に含まれる時は落とす（同じ意味の二重の記録を防ぐ）。span が別の部分にある二つの意味は残す
  comparison_dedup    … 構造化結果（①）の比較の span と重なる全文の規則（③）の希望・最低水準・比較で、比較の項目（または同じ種類）を指すものを落とす。
                        比較は項目を自動で追加しない（records の既存の規則）ので、比較の中の項目名から希望を足さない。「ステージ」を設置（stage_count）と読んだ二つ目の比較も落とす。
                        条件書 V14-4 の優先規則（規則は構造化結果に同じ意味の根拠がない時だけ足す）の実装漏れ。V14-4 の結果を見た後に足した（posthoc PH-17）
  hold_blocks_all     … 条件付きの発話（「Ａを削ってまでＢを増やさなくていい」等の保留）と span が重なる、別経路の希望・上限・最低水準・操作目標・操作優先・十分性・比較を適用しない（v13 の hold_blocks_fulltext は操作優先だけだった）。
                        構造化結果が同じ span を無条件の否定として読んだ時は、規則の保留と矛盾するので両方を保留にする
  negation_classes    … 否定の区別。増設を要求しない（なくていい）＝not_requested（記録だけ）、追加禁止（植えたくない・植えないで）＝上限＝基準案の値、存在を望まない（いらない）＝上限 0
  stage_place_fill    … 全文の規則で「中央にステージを置きたい」（置き・設置）を設置場所 stage_count@中央 として補う（v13 の全文の規則は「置い」「設け」等だけで「置き」を取らなかった）。
                        どの経路にも stage_count がなく、関係（〜とつながる）の言い方でない時だけ。結果を見た後に足した規則（posthoc_additions_v14.json）
  remove_request      … 撤去の依頼（「木を撤去してほしい」等）を、否定・上限と区別して記録する。種類の撤去の権限がなければ unsupported13（op_not_permitted）、あれば対象の特定まで held13（remove_target_unresolved）。条件にはしない
  existence_origin    … 最低水準に由来（existence_default／quantity／maintain_base_value）を付け、existence_level=False なら existence_default を interpret12・interpret13 の両経路で落とす（v13 は interpret13 の経路だけ）
"""
import copy
import re
import unicodedata

from ..consensus_w5 import iprime3 as I3
from ..consensus_w13 import interpret13 as I13

INTERPRET14_VERSION = "pw-interpret-v14"
R1, R2, R2F = I13.R1, I13.R2, I13.R2F
RULES14_DEFAULT = {"stage_place_fill": True, "stage_relation": True, "contained_dedup": True, "comparison_dedup": True, "hold_blocks_all": True, "negation_classes": True, "remove_request": True, "existence_origin": True}
CMP_KINDS = ("importance_comparison", "situational_priority", "conditional_concession")
RX_REMOVE = re.compile(r"(?P<obj>木|樹木|ベンチ|屋根|ステージ|机|テーブル)(?:を|は)?(?:撤去|取り除|なくして|どけて|片付け)")
OBJ_TYPE = {"木": "tree", "樹木": "tree", "ベンチ": "bench", "屋根": "roof", "ステージ": "stage", "机": "table", "テーブル": "table"}
RX_STAGE_PLACE = re.compile(I13.LAB + r"[^、。]{0,6}?ステージ(?:が|を)(?:置き|設置|置け)")
RX_REL = re.compile(r"^(?:東|西|南|北|中央|真ん中)(?:側)?(?:の広場)?と(?:つなが|一体|続|一緒)")
RX_NOT_REQ = re.compile(r"なくて(?:も)?(?:いい|よい|大丈夫)")
RX_PROHIBIT = re.compile(r"たくない|ないで|ないでほしい|しないで")
RX_ABSENCE = re.compile(r"いらない|要らない|ない方がいい|ないほうがいい")
BLOCKABLE = ("wish", "max_level13", "op_priority", "level_goal", "op_goal", "sufficiency", "not_requested14", "importance_comparison", "situational_priority", "conditional_wish", "place_goal")


def _n(s):
    return unicodedata.normalize("NFKC", s or "")


def _item(e):
    t = e.get("target") or {}
    return t.get("item") if isinstance(t, dict) else None


def _type_of(item):
    d = I13.ITEMS13_INTERP.get(item)
    return d["type"] if d else None


def _overlap(a, b):
    a, b = _n(a), _n(b)
    return bool(a) and bool(b) and (a in b or b in a)


def interpret14(output, utterance, X, vocab, order=(), source_label=I3.IPRIME3_VERSION, rules=None, scene_spec=None, rules13=None, base_values=None, rules14=None):
    r14 = dict(RULES14_DEFAULT, **(rules14 or {}))
    r = I13.interpret13(output, utterance, X, vocab, order, source_label, rules=rules, scene_spec=scene_spec, rules13=rules13, base_values=base_values)
    r13 = r.get("rules13") or dict(I13.RULES13_DEFAULT, **(rules13 or {}))
    evs = [copy.deepcopy(e) for e in r["events"]]
    log = {"stage_relation": [], "contained_dedup": [], "held_blocked": [], "negation_classes": [], "existence_dropped": []}
    bv = base_values
    base = utterance.get("base_proposal_id")
    r1_spans = [(e.get("span"), _type_of(_item(e)), _item(e)) for e in evs if e.get("acquired_by") == R1 and e.get("span")]
    out = []
    # ⓪ ステージの設置場所（全文の規則の補い）
    log["stage_place_fill"] = []
    if r14["stage_place_fill"] and not any(_item(e) == "stage_count" for e in evs):
        m = RX_STAGE_PLACE.search(_n(utterance.get("text")))
        if m and not RX_REL.search(_n(utterance.get("text"))[m.start():]) and (m.groupdict() or {}).get("lab"):
            it = copy.deepcopy(I3.EMPTY)
            it.pop("evidence_id", None)
            it.pop("note", None)
            it.update(type="wish", span=m.group(0), item="stage_count", scope={"type": "label", "labels": [m.group("lab")], "logic": None, "text": None}, direction="+", persistence="persistent")
            r_fill = I13.interpret13({"evidence": [it]}, utterance, X, vocab, order, source_label, rules=rules, scene_spec=scene_spec, rules13=rules13, base_values=base_values)
            for e in r_fill["events"]:
                if _item(e) == "stage_count" and e.get("kind") in ("wish", "level_goal"):
                    evs.append(dict(e, acquired_by=R2F, rule="interpret14.stage_place_fill", extractor=INTERPRET14_VERSION))
                    log["stage_place_fill"].append({"kind": e.get("kind"), "span": m.group(0), "label": m.group("lab")})
    # ① ステージの関係（全文の規則だけの経路でも、構造化結果がある時も）
    link_kinds = {e.get("kind") for e in evs if _item(e) == "stage_center_link"}
    for e in evs:
        if r14["stage_relation"] and _item(e) == "stage_count" and e.get("acquired_by") in (R2, R2F) and RX_REL.search(_n(e.get("span"))):
            if e.get("kind") in link_kinds or any(_item(x) == "stage_center_link" and x.get("kind") == e.get("kind") for x in out):
                log["stage_relation"].append({"action": "dropped_duplicate_of_link", "kind": e.get("kind"), "span": e.get("span")})
                continue
            e = dict(e, target=dict(e["target"], item="stage_center_link", scope=None), reread14="「中央と…つながる」は設置場所ではなく中央との接続（stage_relation）")
            log["stage_relation"].append({"action": "reread_as_link", "kind": e.get("kind"), "span": e.get("span")})
        out.append(e)
    evs = out
    # ② 構造化結果に含まれる全文の規則の根拠を落とす
    if r14["contained_dedup"]:
        out = []
        for e in evs:
            it = _item(e)
            if e.get("acquired_by") in (R2, R2F) and it and e.get("kind") in ("wish", "level_goal", "op_goal", "max_level13") and any(
                    s and _n(e.get("span")) in _n(s) and (t == _type_of(it) and t is not None or i == it) for s, t, i in r1_spans):
                log["contained_dedup"].append({"kind": e.get("kind"), "item": it, "span": e.get("span")})
                continue
            out.append(e)
        evs = out
    # ②' 構造化結果の比較の span に含まれる、全文の規則の希望・比較を落とす（事後追加 PH-17）
    log["comparison_dedup"] = []
    if r14.get("comparison_dedup"):
        cmp_r1 = []
        for e in evs:
            c = e.get("comparison") if isinstance(e.get("comparison"), dict) else None
            if e.get("acquired_by") == R1 and e.get("kind") in CMP_KINDS and c and e.get("span"):
                its = {c.get("preferred"), c.get("over")} - {None}
                cmp_r1.append((e.get("span"), its, {_type_of(i) for i in its} - {None}))
        out = []
        for e in evs:
            if e.get("acquired_by") in (R2, R2F) and cmp_r1:
                if e.get("kind") in ("wish", "level_goal", "op_goal", "max_level13"):
                    its_e = {_item(e)} - {None}
                elif e.get("kind") in CMP_KINDS and isinstance(e.get("comparison"), dict):
                    its_e = {e["comparison"].get("preferred"), e["comparison"].get("over")} - {None}
                else:
                    its_e = set()
                hit = next((s for s, its, tys in cmp_r1 if its_e and _overlap(e.get("span"), s) and (its_e & its or {_type_of(i) for i in its_e} & tys)), None)
                if hit is not None:
                    log["comparison_dedup"].append({"kind": e.get("kind"), "items": sorted(its_e), "span": e.get("span"), "rule": e.get("rule"), "cmp_span": hit})
                    continue
            out.append(e)
        evs = out
    # ③ 保留と重なる別経路の読みを適用しない
    held = [e for e in evs if e.get("kind") == "held_interpretation"]
    if r14["hold_blocks_all"] and held:
        for e in evs:
            if e.get("kind") not in BLOCKABLE or e.get("kind") == "held_interpretation":
                continue
            h = next((h for h in held if _overlap(e.get("span"), h.get("span"))), None)
            if h is None:
                continue
            neg_r1 = (e.get("kind") == "wish" and e.get("direction") == "-") or e.get("kind") == "max_level13"     # 構造化の否定の希望と、そこから作った上限（上限の記録には direction がない）
            if e.get("acquired_by") == R1 and not neg_r1:
                continue                                         # 構造化結果の条件付きの読み（比較・譲歩など）はそのまま（規則より構造化結果を基本にする）
            e["kind_original14"] = e["kind"]
            e["kind"] = "held_alias14"
            e["note14"] = "条件付きの発話の保留と span が重なる読み。保留を優先して適用しない（hold_blocks_all）" + ("。構造化結果の無条件の否定と規則の保留が矛盾するので両方を保留" if e.get("acquired_by") == R1 else "")
            log["held_blocked"].append({"kind": e["kind_original14"], "item": _item(e), "span": e.get("span"), "acquired_by": e.get("acquired_by"), "held_span": h.get("span")})
    # ④ 否定の区別（全文の規則の − の読み）
    if r14["negation_classes"]:
        for e in evs:
            if e.get("kind") not in ("wish", "max_level13") or e.get("acquired_by") not in (R2, R2F):
                continue
            if e.get("kind") == "wish" and e.get("direction") != "-":
                continue
            sp = _n(e.get("span"))
            if RX_NOT_REQ.search(sp):
                cls = "not_requested"
            elif RX_ABSENCE.search(sp):
                cls = "absence"
            elif RX_PROHIBIT.search(sp):
                cls = "prohibit_add"
            else:
                cls = "negation_other"
            e["negation_class14"] = cls
            if cls == "not_requested":
                e["kind_original14"] = e["kind"]
                e["kind"] = "not_requested14"
                e["note14"] = "増設を要求しない（なくていい）。上限・向き − の希望にしない（記録だけ）"
            elif cls == "prohibit_add" and e["kind"] == "max_level13":
                it = _item(e)
                v = bv.value(X, base, it, (e.get("target") or {}).get("scope")) if bv is not None else None
                e["level"] = dict(e["level"], value=v if v is not None else e["level"]["value"], source="prohibit_add（基準案の値を上限。開発規則・未採用）")
            log["negation_classes"].append({"kind": e.get("kind_original14", e["kind"]), "class": cls, "item": _item(e), "span": e.get("span")})
    # ⑤ 撤去の依頼
    if r14["remove_request"]:
        for m in RX_REMOVE.finditer(_n(utterance.get("text"))):
            t = OBJ_TYPE[m.group("obj")]
            tr = (((scene_spec or {}).get("rules13") or {}).get("types") or {}).get(t) or {}
            rem = tr.get("remove") or {}
            permitted = any(v not in (None, "none", False) for v in (rem.values() if isinstance(rem, dict) else [rem]))
            com = {"span": m.group(0), "person": utterance["person"], "utterance_id": utterance["utterance_id"], "base_proposal_id": base, "rule": "interpret14.remove_request", "extractor": INTERPRET14_VERSION,
                   "acquired_by": R2F, "usable": False, "target": {"type": t, "object_text": m.group("obj")}}
            if not permitted:
                evs.append(dict(com, kind="unsupported13", reason="op_not_permitted", feature=f"remove_{t}", note=f"撤去の依頼。この環境では種類 {t} の撤去の権限がない（否定・上限条件にしない）"))
            else:
                evs.append(dict(com, kind="held13", reason="meaning_unresolved", detail="remove_target_unresolved（どの物体を撤去するか特定するまで条件にしない）"))
            log.setdefault("remove_request", []).append({"type": t, "permitted": permitted, "span": m.group(0)})
    # ⑥ 最低水準の由来
    if r14["existence_origin"]:
        out = []
        for e in evs:
            if e.get("kind") == "level_goal":
                src = (e.get("level") or {}).get("source")
                e["level_origin14"] = src if src in ("existence_default", "quantity", "maintain_base_value") else (src or "unknown")
                if not r13.get("existence_level", True) and src == "existence_default":
                    log["existence_dropped"].append({"item": _item(e), "span": e.get("span"), "rule": e.get("rule"), "converter": e.get("converter")})
                    continue
            out.append(e)
        evs = out
    added = dict(r["added"], v14=log)
    return dict(r, events=evs, added=added, version=INTERPRET14_VERSION, rules14=r14)
