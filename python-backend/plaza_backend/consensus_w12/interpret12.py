"""抽出出力の検証と変換（pw-interpret-v12、開発版・未採用）。v11 の interpret11 の結果に、次を足す。規則を既定にすると interpret11 と同じイベントになる。

  1. 新しい項目（規則 object_items）: 抽出出力仕様 pw-iprime-v12（下の SCHEMA12）の項目 planted_trees・seats_near_planted・social_spots・surf_paved・
     route_center・route_center_paved を、既存の項目と同じ形の希望（wish）と最低水準（level_goal）に変える。数量がなく『植えたい』『ほしい』だけなら、
     最低水準は 1（存在）とする（研究者の設定。数量の語がある時はその値）。原発話全文の規則（RX_OBJECT）でも読む（取得経路 ③）。
  2. 範囲への追加の依頼の「移すなら」の対象の保留（規則 add_place=cond_or_hold）: 対象を特定できない時は cond.unresolved を付ける（conditions12 が保留にする）
  3. 明示の継続の語（条件付きの希望・移動先）: 根拠部分に『今後も』『ずっと』『これからも』『いつも』『引き続き』があれば persistence_explicit を付ける
  4. 複数解釈の保留（規則 nat_hold）: 『Ａを削ってまでＢを増やさなくていい』のような間接的な言い方を、解釈の候補（間接的な比較・操作の条件・十分性）
     の保留として記録する。重みも達成条件も変えない。持続性・許容範囲は決めない
"""
import copy
import re
import unicodedata

from ..consensus_w5 import iprime3 as I3
from ..consensus_w11 import interpret11 as I11
from .evaluator12 import OBJECT_ITEMS
from .rules12 import rules12, v11_part

INTERPRET12_VERSION = "pw-interpret-v12"
INTERPRET11_VERSION = I11.INTERPRET11_VERSION
place_goal_events = I11.place_goal_events
read_add_place = I11.read_add_place
R1, R2, R2F, R3 = I11.R1, I11.R2, I11.R2F, I11.R3
V12_ITEMS = ("planted_trees", "seats_near_planted", "social_spots", "surf_paved", "route_center", "route_center_paved")
SCHEMA12 = {"version": "pw-iprime-v12（開発版の仕様。実LLM の抽出性能は未確認）", "base": "pw-iprime-v3 の項目に、下の item を足す",
            "items_added": {"planted_trees": "新しく植える木（既存の木は含めない）", "seats_near_planted": "新しく植える木の近くの座席",
                            "social_spots": "机とベンチで集まれる場所（机の数・席数とは別）", "surf_paved": "硬質舗装のまとまった面",
                            "route_center": "中央を通って行き来できる動線", "route_center_paved": "舗装された、中央を通る動線"},
            "fields": "type（wish・op_request・withdrawal・sufficiency）、span、item、scope（label の東西南北・中央）、quantity（任意）、persistence",
            "not_inferred": ["樹種・樹冠の大きさ", "机の席数", "舗装の材料", "動線の幅（研究者の設定 1.5 m を使う）"]}
UNIT = {"planted_trees": "本", "seats_near_planted": "席", "social_spots": "か所", "surf_paved": "m2", "route_center": None, "route_center_paved": None}
RX_PERSIST = re.compile(r"今後も|これからも|ずっと|いつも|引き続き|次からも|毎回")
RX_OBJECT = [
    ("planted_trees", re.compile(r"(?P<lab>東|西|南|北)?(?:側)?(?:に|へ)?[^、。]{0,8}?(?:木|高木|樹木)を(?:新しく|新たに)?[^、。]{0,4}?植え")),
    ("seats_near_planted", re.compile(r"(?:新しく|新たに)?植えた木の(?:近く|下|そば)[^、。]{0,10}?(?:ベンチ|席|座)")),
    ("social_spots", re.compile(r"(?P<lab>東|西|南|北)?(?:側)?(?:に|は)?[^、。]{0,10}?(?:ベンチと(?:テーブル|机)|(?:テーブル|机)とベンチ)[^、。]{0,14}?(?:集ま|囲|交流)")),
    ("route_center", re.compile(r"(?:真ん中|中央)を(?:通り抜け|通っ|通れ|抜け)")),
    ("surf_paved", re.compile(r"(?P<lab>中央|真ん中)?[^、。]{0,6}?舗装(?:した|された|の)?[^、。]{0,6}?(?:広場|面|場所)")),
]
RX_INDIRECT = re.compile(r"(?P<a>芝生|芝|広場|座る場所|席|ベンチ|木|イベント)(?:を|が)(?:削っ|減らし|狭くし|なくし)てまで(?P<b>[^、。]{0,8}?)(?:を)?(?:増やさ|足さ|広げ|置か)なくて(?:も)?(?:いい|よい|大丈夫)")
WORD_ITEM = {"芝生": "lawn_area", "芝": "lawn_area", "広場": "event_area", "イベント": "event_area", "座る場所": "seats", "席": "seats", "ベンチ": "seats", "木": "rest_seats"}


def _nfkc(s):
    return unicodedata.normalize("NFKC", s or "")


def _scope_of(X, label, item):
    if not label:
        return None
    from ..consensus_w2 import extract2 as X2
    return X2.resolve_scope(X.geo, X.regions, label, "seats" if item in ("planted_trees", "seats_near_planted", "social_spots") else "event_area")


def object_events(items, utterance, X, route=R1, rule="interpret12.object_item"):
    """v12 の項目の抽出出力（または原発話全文の読み）を、希望と最低水準のイベントにする。"""
    uid, p, base = utterance["utterance_id"], utterance["person"], utterance.get("base_proposal_id")
    out = []
    for it in items:
        item = it["item"]
        labs = ((it.get("scope") or {}).get("labels") or [])
        sc = _scope_of(X, labs[0] if labs else None, item)
        pers = it.get("persistence") or "persistent"
        common = {"span": it.get("span"), "person": p, "utterance_id": uid, "base_proposal_id": base, "rule": rule, "extractor": INTERPRET12_VERSION, "valid": {"scope": "this_turn" if pers == "this_turn" else "persistent", "from_proposal": base},
                  "acquired_by": route, "iprime_type": it.get("type")}
        t = it.get("type", "wish")
        if t == "withdrawal":
            out.append(dict(common, kind="withdrawal", target={"item": item, "scope": sc}, direction=None, change_marker=True))
            continue
        if t == "sufficiency":
            out.append(dict(common, kind="sufficiency", target={"item": item, "scope": sc}, base_value=X._val(base, item, sc) if getattr(X, "value_fn", None) else None))
            continue
        q = it.get("quantity") or {}
        lvl = q.get("value") if q.get("value") is not None else (1 if item in ("planted_trees", "social_spots", "route_center", "route_center_paved") else None)
        if t == "op_request":
            if lvl is not None:
                out.append(dict(common, kind="op_goal", goal_type="quantity", target={"item": item, "scope": sc}, direction="+", valid={"scope": "this_turn", "from_proposal": base},
                                quantity={"value": lvl, "unit": UNIT[item], "mode": "total", "scope": sc}, usable=True, magnitude="stated" if q else "existence_default"))
            continue
        out.append(dict(common, kind="wish", target={"item": item, "scope": sc}, direction="+", change_marker=False, evaluability={"category": 2 if sc else 1, "reason": f"v12 の項目 {item}（開発版の評価）"}))
        if lvl is not None:
            out.append(dict(common, kind="level_goal", target={"item": item, "scope": sc}, level={"bound": "min", "value": lvl, "unit": UNIT[item], "source": "quantity" if q else "existence_default"},
                            converter=INTERPRET12_VERSION, not_inferred=["importance（重要度）"]))
    return out


def read_objects_fulltext(text):
    t = _nfkc(text)
    out = []
    for item, rx in RX_OBJECT:
        m = rx.search(t)
        if m:
            lab = m.groupdict().get("lab")
            if lab in ("真ん中",):
                lab = "中央"
            out.append({"type": "wish", "item": item, "span": m.group(0), "scope": {"type": "label" if lab else "none", "labels": [lab] if lab else []}, "persistence": "persistent"})
    return out


def read_indirect(text):
    out = []
    for m in RX_INDIRECT.finditer(_nfkc(text)):
        a = WORD_ITEM.get(m.group("a"))
        bw = next((w for w in WORD_ITEM if w in m.group("b")), None)
        b = WORD_ITEM.get(bw) if bw else None
        out.append({"pattern": "indirect_trade_off", "span": m.group(0), "a": a, "b": b,
                    "candidates": [{"reading": "importance_comparison（間接）", "preferred": a, "over": b, "persistence": "unknown"},
                                   {"reading": "操作の条件（Ａを減らすなら Ｂを足さない）", "condition_on": a, "blocked_op": f"increase:{b}", "valid": "this_turn?"},
                                   {"reading": "十分性（Ｂはこれ以上いらない）", "item": b}]})
    return out


def interpret12(output, utterance, X, vocab, order=(), source_label=I3.IPRIME3_VERSION, rules=None, scene_spec=None):
    rules = rules12(**(rules or {}))
    out = copy.deepcopy(output) if output is not None else {"evidence": []}
    ev_items = out.get("evidence") or []
    obj_items = [it for it in ev_items if isinstance(it, dict) and it.get("item") in V12_ITEMS] if rules["object_items"] else []
    rest = [it for it in ev_items if not (isinstance(it, dict) and it in obj_items)]
    r = I11.interpret11(dict(out, evidence=rest), utterance, X, vocab, order, source_label, rules=v11_part(rules), scene_spec=scene_spec)
    evs = list(r["events"])
    added = dict(r["added"])
    if rules["object_items"]:
        evs += object_events(obj_items, utterance, X, R1)
        got = {it["item"] for it in obj_items}
        ft = [x for x in read_objects_fulltext(utterance.get("text")) if x["item"] not in got]
        fe = object_events(ft, utterance, X, R2F, rule="interpret12.object_fulltext")
        evs += fe
        added["object_items"] = {"structured": sorted(got), "full_text": sorted({x["item"] for x in ft})}
    for e in evs:                                   # 明示の継続の語
        if e.get("kind") in ("conditional_wish", "op_goal") and RX_PERSIST.search(_nfkc(e.get("span") or "")):
            e["persistence_explicit"] = True
        if e.get("kind") == "place_goal" and rules["add_place"] == "cond_or_hold":
            c = e.get("cond") or {}
            if c.get("in_conditional_sentence") and not c.get("object_id"):
                e["cond"] = dict(c, unresolved=True, note="「移すなら」の対象が特定できない（保留。無条件の追加の依頼にしない）")
    if rules["nat_hold"]:
        hs = read_indirect(utterance.get("text"))
        for h in hs:
            evs.append(dict(h, kind="held_interpretation", person=utterance["person"], utterance_id=utterance["utterance_id"], base_proposal_id=utterance.get("base_proposal_id"),
                            acquired_by=R2F, rule="interpret12.indirect", not_applied_to=["weights", "conditions"]))
        added["held_interpretations"] = [h["pattern"] for h in hs]
    return dict(r, events=evs, rules=rules, added=added, version=INTERPRET12_VERSION, interpret11_version=r.get("version"))
