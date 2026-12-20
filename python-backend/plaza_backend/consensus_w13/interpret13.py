"""v13 の項目の解釈（pw-interpret-v13、開発版・未採用）。旧 4 項目と v12 の項目は interpret12 にそのまま渡し、v13 で評価できる項目を含む根拠だけをここで変換する。

旧版との違い
  1. 比較（importance_comparison・situational_priority・conditional_concession）の preferred・over に、旧 4 項目に加えて、この環境で評価できる v13 の項目を許す
     （旧版の iprime3.validate は旧 4 項目以外の比較を E4 で捨てる）。片方が利用できない・未登録の項目なら、比較は適用せず unsupported13 として記録する
  2. v13 の項目の否定（向き −）を正の希望にしない（v12 の object_events は向きを見ずに + にしていた）。開発規則 negation_absence が入の時、数の項目は 0 以下の上限条件（max_level）
  3. 十分性の基準量は、採点と同じ測定（measures13・同じ人物・項目・範囲）で基準案から数える
  4. 利用できない種類・未登録の物体・測定の定義がない希望は、原発話・根拠・人物・対象・場所・目的・理由を unsupported13 に残す（他の項目や全域のベンチに読み替えない）
  5. 同じ発話に保留の解釈（間接的な比較）があれば、原発話全文の操作の優先の読み（op_priority）を使わない（開発規則 hold_blocks_fulltext。C1b の二重の効き方を直す）
  6. 原発話全文の規則（取得経路 ③）で v13 の項目・比較を読む。比較の持続性は「今回は」→ 今回だけ、「今後も・ずっと・基本的に」→ 継続、それ以外は不明（継続の重みに入れない）
取得経路は ①構造化結果（R1）・②根拠部分（R2）・③原発話全文（R2F）・④人工のイベント を区別して記録する。模擬の抽出出力の成功は実LLM の抽出性能ではない。
"""
import copy
import re
import unicodedata

from ..consensus_w import scene_w as SW
from ..consensus_w5 import iprime3 as I3
from ..consensus_w12 import interpret12 as I12
from . import registry13 as R13

INTERPRET13_VERSION = "pw-interpret-v13"
R1, R2, R2F = I12.R1, I12.R2, I12.R2F
OLD_ITEMS = tuple(I3.ITEMS)
SURF_ITEMS = ("surf_paved", "surf_lawn", "surf_soil")
# v13 で解釈する項目: 必要な種類・単位・数の項目か・目的群（同じ目的の別の測定量を二重に重みにしない）
ITEMS13_INTERP = {
    "planted_trees": {"type": "tree", "needs": "add", "unit": "本", "count": True, "group": "tree_count", "label": "新しく植えた木の本数"},
    "trees_preserved": {"type": "tree", "needs": None, "unit": "本", "count": True, "group": "tree_preserve", "label": "その場に残る既存木"},
    "seats_near_existing": {"type": "tree", "needs": None, "unit": "席", "count": False, "group": "tree_seats", "label": "既存木の近くの席"},
    "seats_near_planted": {"type": "tree", "needs": "add", "unit": "席", "count": False, "group": "tree_seats", "label": "新植の木の近くの席"},
    "seats_near_any_tree": {"type": "tree", "needs": None, "unit": "席", "count": False, "group": "tree_seats", "label": "いずれかの木の近くの席"},
    "table_count": {"type": "table", "needs": "add", "unit": "台", "count": True, "group": "social", "label": "机の数"},
    "social_spots": {"type": "table", "needs": "add", "unit": "か所", "count": True, "group": "social", "label": "机とベンチの交流の場"},
    "roof_count": {"type": "roof", "needs": "add", "unit": "基", "count": True, "group": "roof", "label": "仮設屋根"},
    "covered_seats": {"type": "roof", "needs": "add", "unit": "席", "count": False, "group": "roof", "label": "屋根の下の席"},
    "covered_social_spots": {"type": "roof", "needs": "add", "unit": "か所", "count": True, "group": "roof", "label": "屋根の下の交流の場"},
    "stage_count": {"type": "stage", "needs": "add", "unit": "基", "count": True, "group": "stage", "label": "ステージ"},
    "stage_center_link": {"type": "stage", "needs": "add", "unit": "基", "count": True, "group": "stage", "label": "中央とつながるステージ"},
    "setup_units": {"type": None, "needs": None, "unit": "区画", "count": True, "group": "setup", "label": "テント等を置ける区画"},
    "surf_paved": {"type": "paving_region", "needs": None, "unit": "m2", "count": False, "group": "paved", "label": "舗装のまとまった面"},
    "route_center_reach": {"type": None, "needs": None, "unit": None, "count": True, "group": "center_route", "label": "中央への到達"},
    "route_center_through": {"type": None, "needs": None, "unit": None, "count": True, "group": "center_route", "label": "中央の通過"},
    "route_center_through_paved": {"type": "paving_region", "needs": None, "unit": None, "count": True, "group": "center_route", "label": "舗装の面での中央の通過"},
}
ALIASES = {"route_center": "route_center_through", "route_center_paved": "route_center_through_paved"}      # v12 の項目名（「通り抜け」）は通過に対応させる（開発規則・未採用）
NO_EXISTENCE_LEVEL = ("trees_preserved", "seats_near_existing", "seats_near_any_tree", "surf_paved")
GROUP_OF = dict({k: v["group"] for k, v in ITEMS13_INTERP.items()}, rest_seats="tree_seats", seats="seats", lawn_area="lawn", event_area="event")
RULES13_DEFAULT = {"items13": True, "negation_absence": True, "hold_blocks_fulltext": True, "same_purpose_alias": True, "fulltext13": True, "existence_level": True}
RX_PERSIST = re.compile(r"今後も|これからも|ずっと|いつも|引き続き|基本的に|次からも")
RX_THIS = re.compile(r"今回は|この案では|とりあえず|今だけ|今回だけ")
LAB = r"(?P<lab>東|西|南|北|中央|真ん中)?(?:側)?(?:に|へ|で|の)?"
# 原発話全文の規則（③）。上から順に読み、同じ項目は一度だけ
RX13 = [
    ("planted_trees", "-", re.compile(r"(?:木|高木|樹木)(?:は|を)?(?:新しく|新たに|これ以上)?(?:植えたくない|植えなくて(?:も)?(?:いい|よい)|植えないで|増やさなくて(?:も)?(?:いい|よい))")),
    ("planted_trees", "suff", re.compile(r"(?:今の|いまの|今ある)?木(?:の本数)?(?:は|で)(?:もう)?十分")),
    ("trees_preserved", "maintain", re.compile(r"(?:今の|いまの|今ある|既存の|もともとの)木(?:は|を)?(?:そのまま)?(?:残し|保存し|活かし|生かし|切らない)")),
    ("move_tree", "op", re.compile(r"(?:今の|いまの|既存の|あの|その)?木を(?:移し|移動し|動かし|植え替え)")),
    ("planted_trees", "+", re.compile(LAB + r"[^、。]{0,8}?(?:木|高木|樹木)を(?:新しく|新たに)?[^、。]{0,4}?植え(?:たい|てほしい|てください)")),
    ("covered_social_spots", "+", re.compile(r"屋根の下で[^、。]{0,8}?(?:机|テーブル)を囲")),
    ("covered_seats", "+", re.compile(r"屋根の下(?:で|に)[^、。]{0,6}?(?:座|休|ベンチ|席)")),
    ("roof_count", "-", re.compile(r"屋根(?:は|を)?(?:いらない|要らない|つけなくて(?:も)?(?:いい|よい)|置かなくて(?:も)?(?:いい|よい))")),
    ("roof_count", "+", re.compile(LAB + r"[^、。]{0,6}?(?:仮設の)?屋根(?:が|を)(?:ほしい|欲しい|つけ|設け|置い|かけ)")),
    ("stage_center_link", "+", re.compile(r"ステージ[^。]{0,16}?(?:中央|広場)[^。]{0,8}?(?:一体|一緒に使|つなが|続け)")),
    ("stage_count", "-", re.compile(r"ステージ(?:は|を)?(?:いらない|要らない|置かなくて(?:も)?(?:いい|よい))")),
    ("stage_count", "+", re.compile(LAB + r"[^、。]{0,6}?ステージ(?:が|を)(?:ほしい|欲しい|設け|置い|つく)")),
    ("setup_units", "+", re.compile(LAB + r"[^、。]{0,6}?(?:テント|出店|屋台|マルシェ|キッチンカー)[^、。]{0,6}?(?:を|が)?(?:置ける|出せる|並べられる|使える)(?:場所|スペース|空間|余地)")),
    ("stall_object", "unsupported", re.compile(r"(?:テント|屋台|キッチンカー|出店)(?:を|が)(?:置きたい|並べたい|出したい|ほしい|欲しい)")),
    ("social_spots", "+", re.compile(LAB + r"[^、。]{0,10}?(?:ベンチと(?:テーブル|机)|(?:テーブル|机)とベンチ|(?:机|テーブル)を囲)[^、。]{0,14}?(?:集ま|囲|交流|話せ)")),
    ("surf_paved", "+", re.compile(LAB + r"[^、。]{0,6}?舗装(?:した|された|の)?[^、。]{0,6}?(?:広場|面|場所)")),
    ("route_center_through", "+", re.compile(r"(?:真ん中|中央)を(?:通り抜け|通っ|通れ|抜け|横切)")),
]
UNSUPPORTED_RX = [("mist", "type_not_registered", re.compile(r"ミスト")), ("terrain", "type_not_registered", re.compile(r"起伏|丘を")), ("bicycle_sign", "type_not_registered", re.compile(r"自転車")),
                  ("vehicle_route", "type_not_registered", re.compile(r"車両|キッチンカーが通")), ("barefoot_surface", "measure_undefined", re.compile(r"裸足")),
                  ("view", "measure_undefined", re.compile(r"見通し|開放感")), ("curved_path", "measure_undefined", re.compile(r"曲が(?:る|った)(?:園路|道)|曲線"))]
WORDS13 = [("屋根の下の席", "covered_seats"), ("屋根の下", "covered_seats"), ("屋根", "roof_count"), ("ステージ", "stage_count"), ("舗装の広場", "surf_paved"), ("舗装", "surf_paved"),
           ("机", "social_spots"), ("テーブル", "social_spots"), ("新しい木", "planted_trees"), ("木を植える", "planted_trees"), ("植樹", "planted_trees"), ("新植", "planted_trees"),
           ("出店", "setup_units"), ("テント", "setup_units"), ("芝生", "lawn_area"), ("芝", "lawn_area"), ("イベント", "event_area"), ("中央の空き", "event_area"), ("空き", "event_area"),
           ("広場", "event_area"), ("席", "seats"), ("座る場所", "seats"), ("ベンチ", "seats")]
RX_CMP = re.compile(r"(?P<b>[^、。]{1,14}?)より(?:も)?(?P<a>[^、。]{1,14}?)(?:を|の方を|のほうを|が)(?:優先|大事|重視|大切)")


def _n(s):
    return unicodedata.normalize("NFKC", s or "")


def _word_item(text):
    t = _n(text)
    for w, it in WORDS13:
        if w in t:
            return ALIASES.get(it, it)
    return None


def availability(spec, item):
    """項目がこの環境で評価・達成できるか。戻り値: (区分, 理由)。区分: ok／type_unavailable_in_env／op_not_permitted（測定はできるが編集の権限がない）"""
    item = ALIASES.get(item, item)
    d = ITEMS13_INTERP.get(item)
    if d is None:
        return ("ok", None) if item in OLD_ITEMS or item in SURF_ITEMS else ("measure_undefined", f"項目 {item} は v13 の項目表にない")
    rules = (spec or {}).get("rules13") or {}
    t = d["type"]
    if t == "paving_region":
        if not (rules.get("regions") or {}).get("R_pave", {}).get("edit_variant"):
            return "op_not_permitted", "舗装の形を切り替える領域がこの環境にない（測定はできる）"
        return "ok", None
    if t is None:
        return "ok", None
    tr = (rules.get("types") or {}).get(t)
    if tr is None or not tr.get("available"):
        return "type_unavailable_in_env", f"種類 {t} はこの環境で利用できない"
    if d["needs"] == "add" and not tr.get("add"):
        return "op_not_permitted", f"種類 {t} の追加の権限がない（測定はできる）"
    return "ok", None


def _scope(X, label, item):
    if not label:
        return None
    if label == "真ん中":
        label = "中央"
    from ..consensus_w2 import extract2 as X2
    return X2.resolve_scope(X.geo, X.regions, label, "seats" if item not in ("lawn_area", "event_area", "surf_paved", "setup_units") else "event_area")


class BaseValues:
    """十分性・維持の基準量を、採点と同じ測定で基準案から数える（v13 の項目）。旧 4 項目は文脈の値関数（X._val）を使う。"""

    def __init__(self, spec, scopes, states):
        self.spec, self.scopes, self.states = spec, scopes, states
        self._ev = None

    def ev(self):
        if self._ev is None:
            from . import geometry13 as G13
            from . import measures13 as M13
            sc = G13.Scene13(self.spec)
            self._ev = M13.Evaluator13(None, sc, None, scopes=self.scopes, strict_env=False)
        return self._ev

    def value(self, X, base_id, item, sc):
        if item in OLD_ITEMS or item in SURF_ITEMS:
            return X._val(base_id, item, sc) if getattr(X, "value_fn", None) else None
        st = self.states.get(base_id)
        if st is None:
            return None
        return self.ev().value({"cand_id": f"BASE:{base_id}", "state": st}, item, sc)


def _common(it, utterance, route, rule, sc=None):
    return {"span": it.get("span"), "person": utterance["person"], "utterance_id": utterance["utterance_id"], "base_proposal_id": utterance.get("base_proposal_id"), "rule": rule,
            "extractor": INTERPRET13_VERSION, "acquired_by": route, "iprime_type": it.get("type")}


def unsupported(it, utterance, route, reason, feature, note, rule="interpret13.unsupported", target=None):
    sc = it.get("scope") or {}
    return dict(_common(it, utterance, route, rule), kind="unsupported13", reason=reason, feature=feature, note=note, usable=False, target=target or {"item": it.get("item"), "object_text": it.get("object_text"), "scope_labels": sc.get("labels") or []},
                purpose_text=it.get("object_text") or it.get("span"), valid={"scope": it.get("persistence") or "unknown", "from_proposal": utterance.get("base_proposal_id")})


def validate13(it, utterance_text, spec):
    """v13 の項目を含む根拠の検査。戻り値: 誤りの一覧（空なら可）。旧版の検査（span・type・persistence・数量）と同じ考え方。"""
    errs = []
    t = it.get("type")
    if t not in I3.TYPES:
        errs.append(f"E3: type {t!r}")
    if not it.get("span") or I3._norm(it["span"]) not in I3._norm(utterance_text):
        errs.append("E2: span が発話の部分文字列でない")
    if t in I3.EXPECTED_PERSIST and it.get("persistence") not in I3.EXPECTED_PERSIST[t]:
        errs.append(f"E5: {t} の persistence {it.get('persistence')} は不整合")
    if t in I3.NEEDS_PAIR:
        c = it.get("comparison") or {}
        a, b = ALIASES.get(c.get("preferred"), c.get("preferred")), ALIASES.get(c.get("over"), c.get("over"))
        ok_items = set(OLD_ITEMS) | set(SURF_ITEMS) | set(ITEMS13_INTERP)
        if a not in ok_items or b not in ok_items or a == b:
            errs.append("E4: 比較には異なる 2 項目（旧 4 項目・地表別・v13 の項目）が要る")
    q = it.get("quantity")
    if q is not None:
        if not isinstance(q, dict) or not isinstance(q.get("value"), int) or isinstance(q.get("value"), bool) or q["value"] <= 0:
            errs.append("E6: quantity.value は正の整数")
        elif q.get("unit") and (q["value"], q["unit"]) not in I3.quantity_pairs(it.get("span") or ""):
            errs.append("E8: 数量の組が span にない")
    return errs


def is_v13_item(it):
    if not isinstance(it, dict):
        return False
    item = ALIASES.get(it.get("item"), it.get("item"))
    if item in ITEMS13_INTERP and item not in I12.V12_ITEMS:
        return True
    if item in ITEMS13_INTERP and it.get("type") in ("wish", "op_request", "withdrawal", "sufficiency") and it.get("direction") in ("-", "maintain"):
        return True                                                      # v12 の項目の否定・維持は v13 で扱う（v12 は + にしていた）
    if it.get("type") in I3.NEEDS_PAIR:
        c = it.get("comparison") or {}
        return any(ALIASES.get(c.get(k), c.get(k)) not in OLD_ITEMS for k in ("preferred", "over"))
    return it.get("type") == "unsupported13"


def events13(items, utterance, X, spec, base_values, route=R1, rules=None, rule="interpret13.item"):
    """v13 の項目を含む根拠をイベントにする。"""
    rules = dict(RULES13_DEFAULT, **(rules or {}))
    out, rejected = [], []
    base = utterance.get("base_proposal_id")
    for it in items:
        if it.get("type") == "unsupported13":
            out.append(unsupported(it, utterance, route, it.get("reason", "measure_undefined"), it.get("feature"), it.get("note")))
            continue
        errs = validate13(it, utterance["text"], spec)
        if errs:
            rejected.append({"raw": it, "errors": errs})
            out.append(dict(_common(it, utterance, route, "interpret13.validate"), kind="interpret_rejected13", errors=errs, usable=False))
            continue
        t = it["type"]
        if t in I3.NEEDS_PAIR:
            c = it["comparison"]
            a, b = ALIASES.get(c["preferred"], c["preferred"]), ALIASES.get(c["over"], c["over"])
            bad = [(x, availability(spec, x)) for x in (a, b) if availability(spec, x)[0] in ("type_unavailable_in_env", "measure_undefined")]
            if bad:
                out.append(unsupported(it, utterance, route, bad[0][1][0], "comparison", f"比較の項目 {bad[0][0]} を評価できない（{bad[0][1][1]}）。比較は適用しない",
                                       target={"items": [a, b]}))
                continue
            pers = it.get("persistence")
            ev = dict(_common(it, utterance, route, rule), kind=t, target={"items": [a, b]}, comparison={"preferred": a, "over": b}, comparison_form=c.get("form"), change_marker=bool(it.get("change_marker")),
                      valid={"scope": {"persistent": "persistent", "unknown": "unknown", "this_turn": "this_turn", "conditional": "conditional"}.get(pers, "unknown"), "from_proposal": base})
            if t == "importance_comparison" and pers == "unknown":
                ev.update(persistence_unresolved=True, needs_clarification="比較の向きは読み取れるが、今後も続く優先か今回だけかが決まらない（継続的な重み更新に使わない）")
            if t == "conditional_concession":
                ev["concession"] = {"decrease_of": b}
            out.append(ev)
            continue
        item = ALIASES.get(it.get("item"), it.get("item"))
        av, why = availability(spec, item)
        if av in ("type_unavailable_in_env", "measure_undefined"):
            out.append(unsupported(it, utterance, route, av, item, why))
            continue
        d = ITEMS13_INTERP.get(item, {})
        labs = ((it.get("scope") or {}).get("labels") or [])
        logic = (it.get("scope") or {}).get("logic")
        if len(labs) > 1 and logic != "each":
            out.append(dict(_common(it, utterance, route, rule), kind="held13", reason="meaning_unresolved", detail="scope_logic（複数の範囲の結び方が決まらない）", target={"item": item, "scope_labels": labs}, usable=False))
            continue
        if (it.get("unresolved") or []) and any(u in ("object_ref", "target") for u in it["unresolved"]):
            out.append(dict(_common(it, utterance, route, rule), kind="held13", reason="meaning_unresolved", detail="対象が特定できない", target={"item": item, "scope_labels": labs}, usable=False))
            continue
        for lab in (labs or [None]):
            sc = _scope(X, lab, item)
            com = dict(_common(it, utterance, route, rule), valid={"scope": "this_turn" if it.get("persistence") == "this_turn" else "persistent", "from_proposal": base})
            dirn = it.get("direction") or "+"
            if t == "withdrawal":
                out.append(dict(com, kind="withdrawal", target={"item": item, "scope": sc}, direction=None, change_marker=True))
                continue
            if t in ("sufficiency", "not_required"):
                out.append(dict(com, kind="sufficiency", target={"item": item, "scope": sc}, base_value=base_values.value(X, base, item, sc), measure="measures13（採点と同じ）"))
                continue
            q = it.get("quantity") or {}
            if t == "op_request":
                bv = base_values.value(X, base, item, sc)
                lvl = q.get("value") if q.get("value") is not None else ((bv or 0) + 1 if d.get("count") else None)
                if av == "op_not_permitted":
                    out.append(unsupported(it, utterance, route, "op_not_permitted", item, why))
                    continue
                if lvl is not None and dirn == "+":
                    out.append(dict(com, kind="op_goal", goal_type="quantity", target={"item": item, "scope": sc}, direction="+", valid={"scope": "this_turn", "from_proposal": base},
                                    quantity={"value": lvl, "unit": d.get("unit"), "mode": "total", "scope": sc}, usable=True, magnitude="stated" if q else "base_plus_one", base_value=bv))
                continue
            if dirn == "-":
                out.append(dict(com, kind="wish", target={"item": item, "scope": sc}, direction="-", change_marker=False, evaluability={"category": 2 if sc else 1, "reason": "向き − の希望（重みにしない）"}))
                if rules["negation_absence"] and d.get("count"):
                    out.append(dict(com, kind="max_level13", target={"item": item, "scope": sc}, level={"bound": "max", "value": 0, "unit": d.get("unit"), "source": "negation_absence（開発規則・未採用）"}))
                continue
            if dirn == "maintain":
                bv = base_values.value(X, base, item, sc)
                out.append(dict(com, kind="wish", target={"item": item, "scope": sc}, direction="+", change_marker=False, maintain=True, evaluability={"category": 2 if sc else 1, "reason": "維持の希望"}))
                if bv is not None:
                    out.append(dict(com, kind="level_goal", target={"item": item, "scope": sc}, level={"bound": "min", "value": bv, "unit": d.get("unit"), "source": "maintain_base_value"}, converter=INTERPRET13_VERSION))
                continue
            out.append(dict(com, kind="wish", target={"item": item, "scope": sc}, direction="+", change_marker=False, evaluability={"category": 2 if sc else 1, "reason": f"v13 の項目 {item}"},
                            availability=av, availability_note=why))
            lvl = q.get("value") if q.get("value") is not None else (1 if (item not in NO_EXISTENCE_LEVEL and rules["existence_level"]) else None)
            if lvl is not None:
                out.append(dict(com, kind="level_goal", target={"item": item, "scope": sc}, level={"bound": "min", "value": lvl, "unit": d.get("unit"), "source": "quantity" if q else "existence_default"},
                                converter=INTERPRET13_VERSION, not_inferred=["importance（重要度）"]))
    return out, rejected


def read_fulltext13(text):
    """原発話全文の規則（③）。戻り値: 根拠の形の辞書の一覧（span は原発話の部分文字列）。"""
    t = _n(text)
    out, got = [], set()
    for item, mode, rx in RX13:
        m = rx.search(t)
        if not m or item in got:
            continue
        got.add(item)
        lab = (m.groupdict() or {}).get("lab")
        scope = {"type": "label" if lab else "none", "labels": [lab] if lab else []}
        pers = "this_turn" if RX_THIS.search(t) else "persistent"
        if mode == "unsupported":
            out.append({"type": "unsupported13", "span": m.group(0), "item": None, "object_text": m.group(0), "reason": "type_not_registered", "feature": item, "note": "テント・屋台・車両そのものの配置は未登録（置ける空間の確保とは別）", "scope": scope})
        elif mode == "op":
            out.append({"type": "unsupported13", "span": m.group(0), "item": None, "object_text": m.group(0), "reason": "move_tree_request", "feature": item, "note": "既存木の移動の依頼（権限と対象の特定は記録側で判定）", "scope": scope})
        elif mode == "suff":
            out.append({"type": "sufficiency", "item": item, "span": m.group(0), "scope": scope, "persistence": "until_changed"})
        elif mode == "+" and pers == "this_turn":                      # 「今回は」つきの依頼は今回だけの操作の依頼（継続の希望にしない）
            out.append({"type": "op_request", "item": item, "direction": "+", "span": m.group(0), "scope": scope, "persistence": "this_turn"})
        else:
            out.append({"type": "wish", "item": item, "direction": "+" if mode == "+" else mode, "span": m.group(0), "scope": scope, "persistence": "persistent"})
    for feat, reason, rx in UNSUPPORTED_RX:
        m = rx.search(t)
        if m:
            out.append({"type": "unsupported13", "span": m.group(0), "item": None, "object_text": m.group(0), "reason": reason, "feature": feat, "note": R13.NOT_IMPLEMENTED.get(feat) or "測定の定義がない", "scope": {"type": "none", "labels": []}})
    for m in RX_CMP.finditer(t):
        a, b = _word_item(m.group("a")), _word_item(m.group("b"))
        if a and b and a != b:
            if RX_THIS.search(t):
                typ, pers = "situational_priority", "this_turn"
            elif RX_PERSIST.search(t):
                typ, pers = "importance_comparison", "persistent"
            else:
                typ, pers = "importance_comparison", "unknown"
            out.append({"type": typ, "span": m.group(0), "comparison": {"preferred": a, "over": b, "form": "explicit"}, "persistence": pers, "change_marker": False})
    return out


def interpret13(output, utterance, X, vocab, order=(), source_label=I3.IPRIME3_VERSION, rules=None, scene_spec=None, rules13=None, base_values=None):
    """旧 4 項目と v12 の項目は interpret12 に、v13 の項目を含む根拠はここで変換する。戻り値は interpret12 と同じ形に、added.v13 を足したもの。"""
    r13 = dict(RULES13_DEFAULT, **(rules13 or {}))
    out = copy.deepcopy(output) if output is not None else {"evidence": []}
    ev_items = out.get("evidence") or []
    mine = [it for it in ev_items if r13["items13"] and is_v13_item(it)]
    rest = [it for it in ev_items if it not in mine]
    r = I12.interpret12(dict(out, evidence=rest), utterance, X, vocab, order, source_label, rules=rules, scene_spec=scene_spec)
    evs = list(r["events"])
    added = dict(r["added"])
    negated_v12 = []
    if r13["items13"]:                                   # v12 の全文の規則は否定を見ずに + の希望を作る。否定の時は取り除き、v13 の否定の読みに任せる
        txt = _n(utterance.get("text"))
        keep = []
        for e in evs:
            if e.get("rule") == "interpret12.object_fulltext" and e.get("span") and re.search(re.escape(_n(e["span"])) + r"[^、。]{0,8}?(?:たくない|なくて|ないで|いらない|要らない|ません)", txt):
                negated_v12.append({"kind": e.get("kind"), "item": (e.get("target") or {}).get("item"), "span": e.get("span")})
                continue
            keep.append(e)
        evs = keep
    if not r13["items13"]:
        return dict(r, version=INTERPRET13_VERSION, rules13=r13)
    bv = base_values or BaseValues(scene_spec, getattr(X, "geo", None), {})
    e1, rej1 = events13(mine, utterance, X, scene_spec, bv, R1, r13)
    evs += e1
    ft_items = []
    if r13["fulltext13"]:
        have = {ALIASES.get(it.get("item"), it.get("item")) for it in ev_items if isinstance(it, dict)}
        have |= {e["target"].get("item") for e in evs if isinstance(e.get("target"), dict) and e.get("target", {}).get("item")}
        have_pairs = {tuple(sorted(e["comparison"].values())) for e in evs if e.get("comparison")}
        for it in read_fulltext13(utterance.get("text")):
            if it.get("type") in I3.NEEDS_PAIR:
                if tuple(sorted([it["comparison"]["preferred"], it["comparison"]["over"]])) in have_pairs:
                    continue
            elif it.get("item") in have:
                continue
            elif it.get("type") == "unsupported13" and any(e.get("kind") == "unsupported13" and e.get("feature") == it.get("feature") for e in evs):
                continue
            ft_items.append(it)
        e3, rej3 = events13(ft_items, utterance, X, scene_spec, bv, R2F, r13, rule="interpret13.fulltext")
        # 旧 4 項目の比較は、全文の規則からは interpret12 側の経路に任せる（v13 では足さない）
        e3 = [e for e in e3 if not (e.get("comparison") and all(x in OLD_ITEMS for x in e["comparison"].values()))]
        evs += e3
    else:
        rej3 = []
    blocked = []
    if r13["hold_blocks_fulltext"] and any(e.get("kind") == "held_interpretation" for e in evs):
        for e in evs:
            if e.get("kind") == "op_priority" and e.get("acquired_by") in (R2, R2F):
                e["kind_original"] = "op_priority"
                e["kind"] = "held_alias13"
                e["note13"] = "同じ発話の保留の解釈と重なる原発話全文・根拠部分の操作の優先の読み。保留を優先するので適用しない（hold_blocks_fulltext）"
                blocked.append(e.get("matched") or e.get("span"))
    added["v13"] = {"v12_fulltext_dropped_as_negated": negated_v12, "structured_v13": [ALIASES.get(it.get("item"), it.get("item")) or it.get("type") for it in mine], "full_text_v13": [it.get("item") or it.get("feature") or it.get("type") for it in ft_items],
                    "rejected": rej1 + rej3, "op_priority_blocked_by_hold": blocked, "unsupported": [e["feature"] for e in evs if e.get("kind") == "unsupported13"]}
    val = dict(r["validation"])
    val["rejected"] = list(val.get("rejected") or []) + [{"index": None, "errors": x["errors"], "raw": x["raw"], "v13": True} for x in rej1 + rej3]
    return dict(r, events=evs, added=added, validation=val, version=INTERPRET13_VERSION, rules13=r13)
