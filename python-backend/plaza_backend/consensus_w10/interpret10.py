"""I′ の出力の検証と変換（pw-interpret-integrated-v1、開発版・未採用）。I′ の指示文・出力仕様（pw-iprime-v3）は変えない。保存した応答をそのまま読める。

  1. v7 の検証と変換（単位・最低水準・維持。個別の移動の読みは、移動・操作間の優先・条件付きの希望・名指しの重複除去のどれかが入の時だけ）
  2. v9 の希望の意味（meaning_rule）。meaning_source="full_text" なら、根拠部分を公開の原発話の節の境界まで広げて読む（取得経路 ③）
  3. 操作間の優先（op_priority）: I′ の構造化項目に欄がない（①では取得できない）。依頼の根拠部分（②）か、公開の原発話全文（③）の語の類型から読み、
     増設の側に述べられた範囲（「南側に席を追加するより」の南）を保持する。全域の増設禁止には読み替えない
  4. 条件付きの希望の適用条件（cond_wish）: 条件の部分（I′ の condition_text）に移動の語と物体の呼び名がある時、対象の物体を公開の配置から決めて
     applies_when={type: target_moved, object_id} を付ける。決まらなければ undetermined（保留）。無条件の希望・移動の依頼には変換しない
  5. 十分性の測定量（suff_map="matched"）: 十分性の根拠部分から、席数／まとまり／面積のどれについての十分性かを読む。両方に当たる・どちらにも当たらない時は undetermined
  6. 地表の語（surface）: イベントに使える広さの希望のうち、根拠部分に地表の語が一つだけあるものを、地表別の項目に付け替える（surface9 の規則）
規則を全て切ると、v9 の全て切（v6 の変換）と同じイベントになる。
取得した経路（acquired_by）: R1_structured／R2_added_rule／R2F_full_text／R3_artificial。
"""
import re
import unicodedata

from ..consensus_w5 import iprime3 as I3
from ..consensus_w7 import interpret7 as I7
from ..consensus_w7 import move7 as M7
from ..consensus_w9 import meaning9 as M9
from ..consensus_w9 import move9 as MV9
from ..consensus_w9 import surface9 as SF9
from ..consensus_w9.interpret9 import R1, R2, R3, route_of as route_of9
from . import INTERPRET10_VERSION
from . import fulltext10 as FT
from .rules10 import interpret7_rules, rules10

R2F = FT.R2F
ROUTES = {"①": R1, "②": R2, "③": R2F, "④": R3}
RX_COND_OBJ = re.compile(r"^(?P<obj>.*?ベンチ[^をは]{0,12}?)(?:を|は).*?(?:移|動か)")
RX_COUNT_NOUN = re.compile(r"席数|座席|席|台数|台|人分|人")
AREA_ITEMS = ("lawn_area", "event_area") + tuple(SF9.SURFACE_ITEMS)


def _nfkc(s):
    return unicodedata.normalize("NFKC", s or "")


def read_op_priority10(text):
    """操作間の優先を語の類型で読み（move9.read_op_priority）、増設の側に述べられた範囲を足す。戻り値: [{kind, matched, add_scope}]。"""
    t = _nfkc(text)
    out = []
    for r in MV9.read_op_priority(text):
        add_scope = None
        if r["kind"] == "prefer_move_over_add":
            i = t.find(r["matched"])
            if i >= 0:
                a = max(t.rfind("、", 0, i), t.rfind("。", 0, i)) + 1
                cue = FT._scope_cue(t[a:i])
                if cue and cue["kind"] == "label":
                    add_scope = {"label": cue["label"], "matched": cue["matched"], "text": t[a:i]}
        out.append(dict(r, add_scope=add_scope))
    return out


def applies_when_of(cond_text, spec, state):
    """条件付きの希望の条件の部分から、適用条件を読む。"""
    t = _nfkc(cond_text)
    if not t or not I7.RX_MOVE.search(t):
        return {"type": "undetermined", "reason": "条件の部分に移動の語がない（移動以外の条件は今回の対象外）", "condition_text": cond_text}
    m = RX_COND_OBJ.search(t)
    if not m:
        return {"type": "undetermined", "reason": "条件の部分から対象の物体の呼び名を読めない", "condition_text": cond_text}
    res = M7.resolve_object(spec, state, m.group("obj")) if (spec is not None and state is not None) else {"unique": False, "how": "no_public_layout_given"}
    if not res.get("unique"):
        return {"type": "undetermined", "reason": "対象の物体が、公開の配置と目印から一意に決まらない", "object_text": m.group("obj"), "resolution": res, "condition_text": cond_text}
    return {"type": "target_moved", "object_id": res["object_id"], "object_text": m.group("obj"), "resolution": res, "condition_text": cond_text,
            "acquired_by": "R2（I′ の condition_text を規則で読み、公開の目印と配置に照合）"}


def cond_measure_of(span, item):
    """条件付きの希望が保つ量。席の項目で、まとまりの語があれば gathering。なければ項目の量そのもの。"""
    if item == "seats" and M9.LEX["gathering"].search(_nfkc(span)):
        return "gathering"
    return "area" if item in AREA_ITEMS else "count"


def suff_measure_of(span, item, has_quantity=False):
    """十分性が、どの測定量についてのものか（R2）。戻り値: {measure: count／gathering／area／undetermined, markers, reason}。"""
    t = _nfkc(span)
    if item in AREA_ITEMS:
        return {"measure": "area", "markers": {}, "reason": None, "acquired_by": R1}
    if item not in M9.SEAT_ITEMS:
        return {"measure": "count", "markers": {}, "reason": None, "acquired_by": R1}
    g = sorted(set(M9.LEX["gathering"].findall(t)))
    c = sorted(set(RX_COUNT_NOUN.findall(t)))
    mk = {"gathering": g, "count": c, "quantity": bool(has_quantity)}
    if g and (c or has_quantity):
        return {"measure": "undetermined", "markers": mk, "reason": "席数の語と、まとまりの語が併存する", "acquired_by": R2}
    if g:
        return {"measure": "gathering", "markers": mk, "reason": None, "acquired_by": R2}
    if c or has_quantity:
        return {"measure": "count", "markers": mk, "reason": None, "acquired_by": R2}
    return {"measure": "undetermined", "markers": mk, "reason": "席数・まとまりのどちらの語もない", "acquired_by": R2}


def op_priority_events(output, utterance, rules, move_target_ids=()):
    """操作間の優先のイベント（kind=op_priority）。I′ の構造化項目に欄はないので、依頼の根拠部分（②）か原発話全文（③）から読む。"""
    uid, p, base = utterance["utterance_id"], utterance["person"], utterance.get("base_proposal_id")
    out, seen = [], set()
    if rules["priority_source"] == "full_text":
        srcs = [(utterance["text"], R2F, None)]
    else:
        srcs = [(it.get("span"), R2, i) for i, it in enumerate((output or {}).get("evidence") or []) if isinstance(it, dict) and it.get("type") == "op_request"]
    for text, route, idx in srcs:
        for r in read_op_priority10(text):
            if r["kind"] in seen:
                continue
            seen.add(r["kind"])
            out.append({"kind": "op_priority", "priority": r["kind"], "label": MV9.PRIORITY_KINDS[r["kind"]], "span": text if route == R2 else r["matched"], "matched": r["matched"],
                        "add_scope": r["add_scope"], "person": p, "utterance_id": uid, "base_proposal_id": base, "rule": "interpret10.op_priority", "extractor": INTERPRET10_VERSION,
                        "valid": {"scope": "this_turn", "from_proposal": base}, "iprime_index": idx, "target_ids": list(move_target_ids), "acquired_by": route,
                        "not_inferred": ["評価項目間の重要度（重みは変えない）", "次の巡以降の優先", "述べていない範囲の増設の禁止"]})
    return out


def _conditional_requests(evs, items, spec, state, utterance):
    """cond_wish="on+req": I′ が今回の依頼（op_request）としながら condition_text に「（対象）を移すなら」を取り出していた証拠を、条件付きの記録に直す（条件書の保存後に足した処理）。
      保つ向きの依頼（項目あり） → 条件付きの希望（kind=conditional_wish。無条件の今回の操作目標にしない）
      個別の物体を指す依頼         → 移動する場合の条件（使えない移動の記録。移動の依頼にしない）
    適用条件が決まらない証拠は、元のイベントのまま残す。"""
    by_id = {it.get("evidence_id"): it for it in items if isinstance(it, dict)}
    out, conv = [], []
    for e in evs:
        it = by_id.get(e.get("iprime_evidence_id"))
        if e.get("kind") != "op_goal" or it is None or it.get("type") != "op_request" or not it.get("condition_text"):
            out.append(e)
            continue
        aw = applies_when_of(it["condition_text"], spec, state)
        if aw["type"] != "target_moved":
            out.append(e)
            continue
        t = e.get("target") or {}
        if e.get("goal_type", "direction") == "direction" and e.get("direction") == "maintain" and t.get("item"):
            ne = dict(e, kind="conditional_wish", valid={"scope": "conditional", "from_proposal": utterance.get("base_proposal_id")}, condition={"text": it["condition_text"], "applies_to_daily_layout": False},
                      converted_from="op_request_with_move_condition", acquired_by=R2)
            for k in ("goal_type", "usable", "magnitude"):
                ne.pop(k, None)
            out.append(ne)
            conv.append({"evidence_id": it.get("evidence_id"), "to": "conditional_wish", "item": t.get("item"), "span": e.get("span")})
        elif e.get("goal_type") in ("object_specific", "object_move") and it.get("object_id_text") and not (e.get("move") or {}).get("conditional"):
            res = M7.resolve_object(spec, state, it["object_id_text"]) if (spec is not None and state is not None) else {"unique": False}
            out.append(dict(e, goal_type="object_move", target={"item": t.get("item"), "scope": None, "object_id_text": it["object_id_text"], "object_id": res.get("object_id")}, direction=None, usable=False,
                            move={"resolution": res, "destination": M7.destination_of(it), "conditional": True}, converted_from="op_request_with_move_condition", acquired_by=R2,
                            needs_clarification="移す場合の条件として述べられた（移動の依頼ではない。保持するだけ）"))
            conv.append({"evidence_id": it.get("evidence_id"), "to": "conditional_move", "object_id": res.get("object_id"), "span": e.get("span")})
        else:
            out.append(e)
    return out, conv


def interpret10(output, utterance, X, vocab, order=(), source_label=I3.IPRIME3_VERSION, rules=None, scene_spec=None):
    rules = rules10(**(rules or {}))
    r = I7.interpret7(output, utterance, X, vocab, order, source_label, rules=interpret7_rules(rules), scene_spec=scene_spec)
    evs = r["events"]
    text, base = utterance["text"], utterance.get("base_proposal_id")
    state = X.state_fn(base) if getattr(X, "state_fn", None) else None
    spec = scene_spec or X.scene.spec
    added = {"op_priorities": [], "cond_conditions": [], "suff_measures": [], "surface": []}
    if rules["surface"]:
        new = []
        if rules["surface"] == "ext":
            from . import surface10 as SF10      # 地表の付け替えの拡張（撤回・不要の表明、否定の語）。循環を避けるため、使う時に読み込む
            retarget = SF10.retarget_event
        else:
            retarget = SF9.retarget_event_surface
        for e in evs:
            e2, rd = retarget(e)
            if rd is not None:
                added["surface"].append({"span": e.get("span"), "reading": e2.get("surface_reading"), "item": (e2.get("target") or {}).get("item")})
            new.append(e2)
        evs = new
    if rules["cond_wish"] == "on+req":
        evs, conv = _conditional_requests(evs, r["validation"].get("items") or [], spec, state, utterance)
        added["converted_conditional_requests"] = conv
    for e in evs:
        t = e.get("target") or {}
        if rules["meaning_rule"] and e["kind"] in ("wish", "conditional_wish") and t.get("item"):
            if rules["meaning_source"] == "full_text":
                src = FT.widen_to_clauses(text, e.get("span"))
                m = M9.classify_meaning(src, t.get("item"), e.get("direction"), has_quantity=bool(e.get("quantity_stated")))
                e["meaning"] = dict(m, acquired_by=R2F if src != e.get("span") else R2, source_text="full_text_clause", read_text=src)
            else:
                m = M9.classify_meaning(e.get("span"), t.get("item"), e.get("direction"), has_quantity=bool(e.get("quantity_stated")))
                e["meaning"] = dict(m, acquired_by=R2, source_text="span")
        if rules["cond_wish"] != "off" and e["kind"] == "conditional_wish" and t.get("item"):
            aw = applies_when_of((e.get("condition") or {}).get("text"), spec, state)
            e["applies_when"] = aw
            e["cond_measure"] = cond_measure_of(e.get("span"), t.get("item"))
            added["cond_conditions"].append({"item": t.get("item"), "scope": (t.get("scope") or {}).get("label") or "site", "direction": e.get("direction"), "applies_when": aw["type"],
                                             "object_id": aw.get("object_id"), "measure": e["cond_measure"]})
        if rules["suff_map"] == "matched" and e["kind"] == "sufficiency" and t.get("item"):
            e["suff_measure"] = suff_measure_of(e.get("span"), t.get("item"), has_quantity=bool(e.get("quantity") or e.get("quantity_stated")))
            added["suff_measures"].append({"item": t.get("item"), "scope": (t.get("scope") or {}).get("label") or "site", "measure": e["suff_measure"]["measure"]})
    if rules["op_priority"] != "off":
        tids = sorted({(e.get("target") or {}).get("object_id") for e in evs if e.get("kind") == "op_goal" and e.get("goal_type") == "object_move" and (e.get("target") or {}).get("object_id")})
        pe = op_priority_events(output, utterance, rules, tids)
        evs = evs + pe
        added["op_priorities"] = [{"priority": x["priority"], "add_scope": (x["add_scope"] or {}).get("label"), "acquired_by": x["acquired_by"], "matched": x["matched"]} for x in pe]
    return {"validation": r["validation"], "events": evs, "rules": rules, "version": INTERPRET10_VERSION, "interpret7_version": r["version"], "added": added}


def route_of(event):
    if event.get("acquired_by") in (R1, R2, R2F, R3):
        return event["acquired_by"]
    return route_of9(event)


def routes_of(event):
    d = {"content": route_of(event)}
    for k in ("meaning", "suff_measure"):
        if event.get(k):
            d[k] = event[k].get("acquired_by")
    if event.get("applies_when"):
        d["applies_when"] = R2 if event["applies_when"].get("type") == "target_moved" else None
    return d
