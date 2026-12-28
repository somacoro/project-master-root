"""人物ごとの評価項目の一覧（pw-criteria-v29、開発版・未採用）。人物別記録（RecordStore）の証拠を発話の順に読み、同じ人・同じ親項目・同じ範囲の有効な評価を 1 件にする。

評価の種類: increase（数量なしの増加）／target（数量目標）／sufficiency（十分量）／max（上限）／exact（ちょうど・約）／less（少ないほどよい）／maintain（現在量の維持）／
  retain_part（一部の残存）／waived（許容で減点しない）／op_*（今回の操作。親の評価がない時だけ）
記録だけにするもの: 肯定・自動の存在下限・条件付きの希望・向きの決まらない希望・親の評価がある操作の達否・場所の決まらない希望（held に理由）。
必須（hards）は別の一覧にし、弱い言い直しでは消さない。親項目は v28 の項目名のまま（bench_count だけは seats を親にし、測定量を台数にする）。
"""
import copy
import re

from ..consensus_w2 import wishset2 as W2
from ..consensus_w28 import origin28 as OR

CRITERIA29_VERSION = "pw-criteria-v29"
EPS = 1e-6
SEEK = ("increase", "target")
PARENT = {"bench_count": "seats"}
# 環境の物理上限 N（根拠つき）。範囲の上限が分からない面積は None。範囲別の席・本数は、敷地全体の上限を上界として使う
N29 = {"bench_count": (10, "編集の規則の総数の上限"), "seats": (30, "ベンチ 10 台×3 席"), "rest_seats": (30, "席の上限"), "seats_near_existing": (30, "席の上限"), "seats_near_planted": (30, "席の上限"),
       "seats_near_any_tree": (30, "席の上限"), "planted_trees": (3, "新植の上限"), "table_count": (3, "机の上限"), "social_spots": (3, "机の上限"), "roof_count": (2, "屋根の上限"), "stage_count": (1, "ステージの上限"),
       "lawn_area": (729.0, "芝生の形の候補の最大面積"), "route_center_reach": (1, "二値"), "route_center_through": (1, "二値"), "route_center_through_paved": (1, "二値")}
RX_WEAK_MIN = re.compile(r"最低限|最低でも|最低|少なくとも")                       # 下限の語だけでは必須にしない
RX_PROHIBIT = re.compile(r"(?:増や|植え|置か|作ら|つくら|設け|入れ|し)ないで|ないよう(?:に)?して|やめて|禁止|してはいけない|してはならない")
RX_SHORT = re.compile(r"まだ|足りない|足りません|不足|不十分|もっと|さらに")


def parent_of(item):
    return PARENT.get(item, item)


def skey(scope):
    return W2.scope_key(scope).split("~dir:")[0]


def limit_of(item, n_init_trees=None):
    if item == "trees_preserved":
        return n_init_trees, "初期の木の数"
    return N29.get(item, (None, "範囲別の物理上限の根拠がない"))


def necessity29(text, span, others=()):
    """必須の語が、この項目の節に掛かっているか（origin28.necessity の判定。最低・少なくともは必須の語から外す）。"""
    f = lambda s: RX_WEAK_MIN.sub(lambda m: "＿" * len(m.group(0)), s or "")  # noqa: E731
    return OR.necessity(f(text), f(span), [f(o) for o in others])


def _slot(ev):
    t = ev.get("target") or {}
    return (parent_of(t.get("item")), skey(t.get("scope")))


def _crit(ev, typ, **kw):
    t = ev["target"]
    return dict({"person": ev["person"], "parent": parent_of(t["item"]), "item": t["item"], "scope": copy.deepcopy(t.get("scope")), "scope_key": skey(t.get("scope")), "type": typ, "q": None, "a": None, "ev_id": ev.get("ev_id"),
                 "utterance_id": ev.get("utterance_id"), "span": ev.get("span"), "ref_proposal_id": ev.get("base_proposal_id"), "utterance_ids": [ev.get("utterance_id")]}, **kw)


def _in_clause(a, b):
    a, b = OR.n(a), OR.n(b)
    return bool(a and b and (a in b or b in a))


def build29(person, evidence, base_id, val_at, texts=None, wish_state=None, level_state=None):
    """evidence: その人の証拠（発話の順）。val_at(案ID, 項目, 範囲) → 値か None。texts: {発話ID: 本文}。wish_state(項目, 範囲の鍵) → 記録の状態か None。level_state(ev_id) → 状態か None。
    戻り値: {criteria, hards, concessions, held, recorded, mentions, log}。"""
    texts = texts or {}
    act, before, hards, tol, conc, held, rec, ment, log = {}, {}, {}, [], [], [], [], [], []

    def say(ev, what, **kw):
        log.append(dict({"utterance_id": ev.get("utterance_id"), "ev_id": ev.get("ev_id"), "item": (ev.get("target") or {}).get("item"), "scope_key": skey((ev.get("target") or {}).get("scope")) if ev.get("target") else None, "what": what}, **kw))

    def mention(ev, kind, **kw):
        t = ev.get("target") or {}
        if t.get("item"):
            ment.append(dict({"slot": _slot(ev), "item": t["item"], "kind": kind, "utterance_id": ev.get("utterance_id"), "about": ev.get("base_proposal_id"), "span": ev.get("span"), "ev_id": ev.get("ev_id")}, **kw))

    def put(ev, c):
        k = _slot(ev)
        old = act.get(k)
        if old is not None:
            if old["type"] in ("increase", "target", "sufficiency", "max", "exact", "less"):
                before[k] = old
            c["utterance_ids"] = (old["utterance_ids"] if old["type"] == c["type"] else []) + [u for u in c["utterance_ids"] if not (old["type"] == c["type"] and u in old["utterance_ids"])]
            if old["type"] != c["type"] or old.get("q") != c.get("q") or old.get("a") != c.get("a"):
                say(ev, "replaced", old=[old["type"], old.get("q"), old.get("a"), old["item"]], new=[c["type"], c.get("q"), c.get("a"), c["item"]])
        act[k] = c

    def hard(ev, bound, value, why):
        k = (ev["target"]["item"], skey(ev["target"].get("scope")), bound)
        hards[k] = {"person": person, "item": k[0], "scope": copy.deepcopy(ev["target"].get("scope")), "scope_key": k[1], "bound": bound, "value": value, "why": why, "ev_id": ev.get("ev_id"), "utterance_id": ev.get("utterance_id"), "span": ev.get("span")}
        say(ev, "hard", bound=bound, value=value, why=why)

    spans = {}
    for e in evidence:
        spans.setdefault(e.get("utterance_id"), []).append(((e.get("target") or {}).get("item"), e.get("span")))

    def need(ev):
        it = ev["target"]["item"]
        n = necessity29(texts.get(ev.get("utterance_id")) or ev.get("span"), ev.get("span"), [s for i, s in spans.get(ev.get("utterance_id"), []) if i != it and s and s != ev.get("span")])
        return n["word"] if n["stated"] else None

    for ev in evidence:
        k, t = ev.get("kind"), ev.get("target") or {}
        it, sc = t.get("item"), t.get("scope")
        if k in ("importance_comparison", "situational_priority"):
            ment.append({"slot": None, "items": [(ev.get("comparison") or {}).get(x) for x in ("preferred", "over")], "kind": "comparison", "utterance_id": ev.get("utterance_id"), "about": ev.get("base_proposal_id"), "span": ev.get("span"), "ev_id": ev.get("ev_id")})
            continue
        if k == "conditional_concession":
            c = ev.get("comparison") or {}
            down = (ev.get("concession") or {}).get("decrease_of") or (ev.get("explicit_tolerance") or {}).get("item")
            if down and c.get("preferred"):
                conc.append({"person": person, "decrease_of": parent_of(down), "preferred": c["preferred"], "ref_proposal_id": ev.get("base_proposal_id"), "valid": (ev.get("valid") or {}).get("scope") or "this_turn", "ev_id": ev.get("ev_id"),
                             "utterance_id": ev.get("utterance_id"), "span": ev.get("span")})
            continue
        if it is None:
            continue
        slot = (parent_of(it), skey(sc))
        if sc and sc.get("kind") == "unresolved":
            if k in ("wish", "level_goal", "max_level13", "sufficiency", "retain_part29", "op_goal"):
                held.append({"item": it, "scope_key": slot[1], "kind": k, "reason": f"場所が決まらない（{sc.get('reason')}）", "utterance_id": ev.get("utterance_id"), "span": ev.get("span")})
            continue
        if k == "wish":
            d = "maintain" if ev.get("maintain") else ev.get("direction")
            if d == "+":
                old, why = act.get(slot), None
                mention(ev, "seek", short=bool(RX_SHORT.search(OR.n(ev.get("span")))))
                if old is not None and old["type"] in ("target", "sufficiency"):
                    v = val_at(ev.get("base_proposal_id"), old["item"], old["scope"])
                    if old["utterance_ids"][-1] == ev.get("utterance_id") or (old["type"] == "target" and (v is None or v < old["q"] - EPS)):
                        old["utterance_ids"].append(ev.get("utterance_id"))
                        say(ev, "target_kept", q=old["q"], value=v)
                        continue
                    why = "以前の数量・十分量に届いた後の、数量のない増加希望。飽和点を外す"
                put(ev, _crit(ev, "increase", note=why))
                w = need(ev)
                if w:
                    hard(ev, "exists", 0, f"必須の語『{w}』")
            elif d == "maintain":
                a = next((float(x["level"]["value"]) for x in evidence if x.get("kind") == "level_goal" and x.get("utterance_id") == ev.get("utterance_id") and x.get("span") == ev.get("span") and _slot(x) == slot and x["target"]["item"] == it
                          and (str(x["level"].get("source") or "").startswith("maintain") or x["level"].get("bound") == "floor_current")), None)
                a = val_at(ev.get("base_proposal_id"), it, sc) if a is None else a
                _maintain(ev, a, act, before, put, say, mention, hard, need, slot)
            elif d == "-":
                put(ev, _crit(ev, "less"))
                mention(ev, "less")
            else:
                rec.append({"item": it, "scope_key": slot[1], "kind": "wish_direction_unresolved", "utterance_id": ev.get("utterance_id"), "span": ev.get("span")})
        elif k == "level_goal":
            lv = ev.get("level") or {}
            src, v = str(lv.get("source") or ""), float(lv.get("value"))
            if src.startswith("maintain") or lv.get("bound") == "floor_current":
                cur = act.get(slot)
                if not (cur and cur["utterance_id"] == ev.get("utterance_id")) and not any(m["utterance_id"] == ev.get("utterance_id") and m["slot"] == slot and m["kind"] == "maintain" for m in ment):
                    _maintain(ev, v, act, before, put, say, mention, hard, need, slot)               # 台数の維持など、希望の記録を伴わない水準
            elif src == "existence_default":
                rec.append({"item": it, "scope_key": slot[1], "kind": "auto_existence", "utterance_id": ev.get("utterance_id"), "span": ev.get("span"), "value": v})
            elif v > 0:
                if level_state is not None and str(level_state(ev.get("ev_id")) or "").startswith("withdrawn"):
                    say(ev, "level_withdrawn")
                    continue
                old = act.get(slot)
                if old is not None and old["type"] == "max" and old["utterance_id"] == ev.get("utterance_id") and old["q"] == v:
                    put(ev, _crit(ev, "exact", q=v))
                else:
                    put(ev, _crit(ev, "target", q=v, unit=lv.get("unit"), stated=lv.get("stated"), provisional=((lv.get("stated") or {}).get("mode") == "delta") or bool(ev.get("exact_unsettled"))))
                mention(ev, "seek", q=v, short=bool(RX_SHORT.search(OR.n(ev.get("span")))))
                w = need(ev)
                if w:
                    hard(ev, "min", v, f"必須の語『{w}』")
        elif k == "max_level13":
            v = float((ev.get("level") or {}).get("value"))
            old = act.get(slot)
            same = old is not None and old["type"] == "target" and old["utterance_id"] == ev.get("utterance_id") and old["q"] == v
            put(ev, _crit(ev, "exact" if same else "max", q=v))
            mention(ev, "max", q=v)
            w = need(ev)
            if w or (v == 0 and RX_PROHIBIT.search(OR.n(ev.get("span")))):
                hard(ev, "max", v, f"必須の語『{w}』" if w else "明示の禁止")
        elif k == "sufficiency":
            v = ev.get("base_value")
            mention(ev, "affirm")
            if slot not in act:
                rec.append({"item": it, "scope_key": slot[1], "kind": "sufficiency_without_wish", "value": v, "utterance_id": ev.get("utterance_id"), "span": ev.get("span")})
            elif v is None:
                rec.append({"item": it, "scope_key": slot[1], "kind": "sufficiency_unmeasured", "utterance_id": ev.get("utterance_id"), "span": ev.get("span")})
            elif v > 0:
                put(ev, _crit(ev, "sufficiency", q=float(v)))
            else:
                put(ev, _crit(ev, "waived", note="量 0 で足りている"))
        elif k == "retain_part29":
            a = ev.get("base_value")
            mention(ev, "retain")
            if ev.get("quantity29"):                                                              # 数量つきの一部維持（『200㎡以上残したい』）は、その量への到達度
                put(ev, _crit(ev, "target", q=float(ev["quantity29"]["value"]), unit=ev["quantity29"]["unit"], retain=True, a=a))
            elif a is None or not a > 0:
                held.append({"item": it, "scope_key": slot[1], "kind": "retain_part", "reason": "基準案の量が 0 か不明", "utterance_id": ev.get("utterance_id"), "span": ev.get("span")})
                continue
            else:
                put(ev, _crit(ev, "retain_part", a=float(a)))
            w = need(ev)
            if w:
                hard(ev, "min" if ev.get("quantity29") else "exists", float(ev["quantity29"]["value"]) if ev.get("quantity29") else 0, f"必須の語『{w}』")
        elif k == "affirm29":
            mention(ev, "affirm")
            rec.append({"item": it, "scope_key": slot[1], "kind": "affirmation", "utterance_id": ev.get("utterance_id"), "span": ev.get("span")})
        elif k == "tolerance":
            mention(ev, "tolerance")
            whole = sc is None or sc.get("kind") in (None, "site")
            if ev.get("direction") != "-":
                rec.append({"item": it, "scope_key": slot[1], "kind": "tolerance_not_decrease", "direction": ev.get("direction"), "utterance_id": ev.get("utterance_id"), "span": ev.get("span")})
                continue
            this = (ev.get("valid") or {}).get("scope") == "this_turn"
            hit = [s for s in act if s[0] == slot[0] and (whole or s[1] == slot[1])]
            near = [s for s in act if s[0] == slot[0] and s not in hit and act[s]["type"] == "maintain"]
            if near:
                rec.append({"item": it, "scope_key": slot[1], "kind": "tolerance_other_scope_not_relaxed", "others": [s[1] for s in near], "utterance_id": ev.get("utterance_id"), "span": ev.get("span")})
            if this:
                tol.append({"slots": hit, "ref_proposal_id": ev.get("base_proposal_id"), "ev_id": ev.get("ev_id"), "utterance_id": ev.get("utterance_id"), "span": ev.get("span")})
                continue
            for s in hit:
                if act[s]["type"] == "maintain":
                    old, back = act[s], before.get(s)
                    act[s] = dict(copy.deepcopy(back), restored_by=ev.get("utterance_id")) if back is not None and back["type"] in SEEK else dict(old, type="waived", q=None, relaxed_by=ev.get("utterance_id"), relaxed_span=ev.get("span"))
                    say(ev, "maintain_relaxed", old=[old["type"], old.get("a")], new=[act[s]["type"], act[s].get("q")])
        elif k == "withdrawal":
            mention(ev, "withdraw")
            whole = sc is None or sc.get("kind") in (None, "site")
            for s in [s for s in act if s[0] == slot[0] and (whole or s[1] == slot[1])]:
                say(ev, "withdrawn", old=[act[s]["type"], act[s].get("q"), act[s].get("a")])
                del act[s]
                before.pop(s, None)
            for h in [h for h in hards if parent_of(h[0]) == slot[0] and (whole or h[1] == slot[1])]:
                del hards[h]
        elif k in ("not_required", "not_requested14"):
            mention(ev, "not_required")
            for h in [h for h in hards if parent_of(h[0]) == slot[0] and h[1] == slot[1] and h[2] in ("exists", "min")]:
                say(ev, "hard_released", bound=h[2])
                del hards[h]
            rec.append({"item": it, "scope_key": slot[1], "kind": "not_required", "utterance_id": ev.get("utterance_id"), "span": ev.get("span")})
        elif k == "op_goal":
            mention(ev, {"+": "seek", "-": "less", "maintain": "maintain"}.get(ev.get("direction"), "op"), op=True, short=bool(RX_SHORT.search(OR.n(ev.get("span")))))
        elif k == "conditional_wish":
            rec.append({"item": it, "scope_key": slot[1], "kind": "conditional_wish", "utterance_id": ev.get("utterance_id"), "span": ev.get("span")})
    # 記録の状態との照合（撤回・範囲の変更は、記録の処理の結果に従う）
    if wish_state is not None:
        for s in sorted(act):
            if act[s]["type"] == "increase":
                st = wish_state(act[s]["item"], s[1])
                if st not in (None, "active"):
                    held.append({"item": act[s]["item"], "scope_key": s[1], "kind": "wish", "reason": f"記録の状態 {st}", "utterance_id": act[s]["utterance_id"], "span": act[s]["span"]})
                    log.append({"utterance_id": act[s]["utterance_id"], "item": act[s]["item"], "scope_key": s[1], "what": "dropped_by_record_state", "state": st})
                    del act[s]
    # 今回だけの許容・条件付きの譲歩
    for x in tol:
        ok = x["ref_proposal_id"] == base_id
        for s in x["slots"]:
            if s in act and act[s]["type"] == "maintain":
                act[s].setdefault("this_turn_tolerance", []).append(dict(x, slots=None, active=ok))
                if ok:
                    act[s]["relief_all"] = x["ev_id"]
    live = []
    for x in conc:
        x["active"] = x["valid"] != "this_turn" or x["ref_proposal_id"] == base_id
        live.append(x)
        if x["active"]:
            for s, c in act.items():
                if s[0] == x["decrease_of"] and c["type"] == "maintain":
                    c.setdefault("relief_if", []).append({"preferred": x["preferred"], "ev_id": x["ev_id"], "utterance_id": x["utterance_id"]})
    return {"version": CRITERIA29_VERSION, "person": person, "base_id": base_id, "criteria": [act[s] for s in sorted(act)], "hards": [hards[h] for h in sorted(hards)], "concessions": live, "held": held, "recorded": rec, "mentions": ment, "log": log}


def _maintain(ev, a, act, before, put, say, mention, hard, need, slot):
    mention(ev, "maintain", a=a)
    old = act.get(slot)
    if a is None or not a > 0:
        say(ev, "maintain_zero_or_unknown_base", a=a)
        return
    if old is not None and old["type"] == "target" and not old.get("retain") and old["item"] == ev["target"]["item"] and old["q"] > a + EPS:
        old.setdefault("maintain_recorded", []).append({"a": a, "utterance_id": ev.get("utterance_id")})
        say(ev, "target_kept_over_maintain", q=old["q"], a=a)
    else:
        put(ev, _crit(ev, "maintain", a=float(a)))
    w = need(ev)
    if w:
        hard(ev, "min", float(a), f"必須の語『{w}』（現在量の維持）")


def op_criteria29(person, built, op_goals, base_val):
    """今回の操作（この基準案だけ）。同じ親項目・同じ範囲の評価があれば記録だけ。なければ、当巡だけの項目（または内訳）を作る。戻り値: (追加する項目, 記録)。"""
    have = {(c["parent"], c["scope_key"]) for c in built["criteria"]}
    parents = {c["parent"] for c in built["criteria"]}
    out, rec = [], []
    for g in op_goals:
        if g.get("person") != person:
            continue
        t = g["target"]
        s = (parent_of(t.get("item")), skey(t.get("scope")))
        base = {"ev_id": g.get("ev_id"), "utterance_id": g.get("utterance_id"), "item": t.get("item"), "scope_key": s[1], "goal_type": g.get("goal_type"), "direction": g.get("direction"), "quantity": copy.deepcopy(g.get("quantity"))}
        if not g.get("usable", True) or t.get("item") is None:
            rec.append(dict(base, use="held_unusable"))
            continue
        q, b, d = g.get("quantity") or {}, base_val(t["item"], t.get("scope")), g.get("direction")
        typ, tv = "op_binary", None
        if g.get("goal_type") == "quantity" and q.get("value") is not None and b is not None and q.get("mode") in ("delta", "total"):
            tv = float(q["value"]) if q["mode"] == "total" else (b + q["value"] if d != "-" else b - q["value"])
            if d == "-" and tv < 0:
                rec.append(dict(base, use="held_contradiction", why="減らす量が基準案の量を超える", base_value=b))
                continue
            typ = "op_upper" if d == "-" else ("op_keep" if d == "maintain" else "op_target")
            if typ != "op_upper" and not tv > 0:
                typ, tv = "op_upper", 0.0
        elif g.get("goal_type", "direction") == "direction":
            typ = {"+": "op_increase", "-": "op_less", "maintain": "op_keep"}.get(d, "op_binary")
            tv = b if d == "maintain" else None
            if typ == "op_keep" and not (b and b > 0):
                rec.append(dict(base, use="held_zero_base", base_value=b))
                continue
        info = dict(base, base_value=b, operation_target=tv)
        if s in have:
            rec.append(dict(info, use="recorded_only", why="同じ人・同じ項目・同じ範囲の評価が有効"))
            continue
        have.add(s)
        out.append(_crit(g, typ, q=tv, this_turn=True, op_ev_id=g.get("ev_id"), base_value=b))
        rec.append(dict(info, use="this_turn_sub" if s[0] in parents else "this_turn_item"))
    return out, rec
