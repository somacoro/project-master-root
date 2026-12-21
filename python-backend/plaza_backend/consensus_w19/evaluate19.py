"""独立評価（pw-evaluate-v19、開発版・未採用）。評価側だけで使う。支援側の解釈・人物別記録・推定重み・候補の採点・方式名は読まない。evaluate18 は変えない。

evaluate18 からの差:
  1. 空間関係の項目の範囲（focus_public19）。「中央とつながるステージ」の『中央』は関係の相手で、ステージの位置の範囲ではない。evaluate18 は文の中の場所の語をそのまま範囲にするので、
     stage_center_link を範囲＝中央で測り、中央の外から中央につながる配置（公開環境のステージの置き場は全て中央の外）を全て 0 と測っていた。
     ここでは、関係の語に一致した部分を除いた残りの文から位置の範囲を読む（「北側に設置し中央とつながるステージ」→ 関係＝中央との接続、位置＝北）。
  2. 改善の定義（progress19）。物理量の増減と、本人が求める水準への接近を分ける。公開発話に数量の条件（以上・以下・ちょうど）があれば、その水準までの接近だけを改善とし、
     既に満たしている数量がさらに増えても改善にしない（重点の種類を「既充足の維持」にする）。本人が後で「十分」「なくていい」と述べた項目も同じ。
  3. 改善機会と結果を別の関数に分ける。
       opportunity19 … 方式の選択を受け取らない。①評価可能か ②候補集合に本人の重点を改善できる案があるか ③その中に他者の既充足条件を全て保てる案があるか、を候補集合ごとに数える
       outcome19     … 方式が選んだ配置での ④本人の改善・維持・悪化 ⑤他者の既充足条件の維持・喪失 ⑥双方の条件充足・未達条件・個人別の不利益。②③は opportunity19 の値をそのまま写し、選択の結果から変えない
     選んだ配置が改善でも、候補集合に改善の案がない（②が偽）なら「機会の外の改善」として別に数え、機会ありの分母に入れない。
  4. 候補集合を名前つきで複数渡せる（共通の評価用候補・CS0・CS1 など）。共通の評価用候補での機会と、各方式が利用できる候補の中の機会を別に持つ。
  5. 分母（denominators19）。計画 → ①評価可能 → ②機会あり → ③両立機会あり → 本人の改善かつ他者の維持、の連鎖。他者の既充足 0 件・測定不能・重点不明・候補不足・探索打切り・未対応・技術失敗は
     理由ごとに数え、維持成功に含めない。
内部満足度（支援側の s）は評価側では使わない。明示条件の達成は conditions（評価側の条件）と重点の水準の met_base／met_next に出す。
"""
import hashlib
import json
import re

from ..consensus_w18 import evaluate18 as E18
from . import EVALUATE19_VERSION

NEXT_KINDS = E18.NEXT_KINDS + ("method_not_applicable", "state_mismatch", "no_candidates")
EXCLUDE_KINDS = dict(E18.EXCLUDE_KINDS, method_not_applicable="method_not_applicable", state_mismatch="state_mismatch", no_candidates="no_candidates")
FOCUS_UNKNOWN = ("focus_unknown", "multiple_focus", "unknown_persistence", "ambiguous_target")
EPS = 1e-9


def _relation_scope(text, matched):
    """関係の語に一致した部分（matched）を含む節から、その部分を除いた残りの文の場所の語（位置の範囲）。"""
    t = E18._n(text)
    for sent in re.split(r"[。！!？?]", t):
        for part in re.split(r"、|より", sent):
            if matched and matched in part:
                return E18.word_scope(part.replace(matched, " "))
    return None


def focus_public19(utterances, person, step_round):
    """focus_public18 の結果に、関係の項目の範囲の直しと、数量・十分性からの重点の種類を足す。"""
    fp = E18.focus_public18(utterances, person, step_round)
    texts = {u["utterance_id"]: u["text"] for u in utterances}
    wishes = []
    for w in fp.get("wishes") or []:
        w = dict(w)
        if w.get("relation"):
            sc = _relation_scope(texts.get(w.get("utterance_id"), ""), w.get("matched"))
            if sc != w.get("scope"):
                w["scope_v18"], w["scope"] = w.get("scope"), sc
                w["scope_note19"] = "関係の語の中の場所（関係の相手）を位置の範囲にしない。位置の範囲は関係の語を除いた残りの文から読む"
        wishes.append(w)
    fp = dict(fp, wishes=wishes, version=EVALUATE19_VERSION, evaluate18_version=E18.EVALUATE18_VERSION)
    if fp.get("item") is None:
        return fp
    w = next((x for x in wishes if x["item"] == fp["item"]), None)
    if fp.get("relation"):
        if w is not None:
            sc = w.get("scope")
        else:                                              # 重点の表明（一番・より）の文だけにある関係の項目: 一致した文から項目の語（関係の語）を除いた残りで位置の範囲を読む
            sc = None
            for span in fp.get("spans") or []:
                tg = E18.word_target(span)
                if tg and tg[2]:
                    sc = sc or E18.word_scope(E18._n(span).replace(tg[3], " "))
        if sc != fp.get("scope"):
            fp["scope_v18"], fp["scope"] = fp.get("scope"), sc
            fp["scope_note19"] = "関係の項目の範囲を位置の範囲に直した（evaluate18 は関係の相手の場所の語を範囲にしていた）"
    q = (w or {}).get("quantity")
    suff = [n for n in fp.get("conflicts") or [] if w is None or n.get("round", -1) >= w.get("round", -1)]
    fp["level19"] = None if not q else {"value": q["value"], "unit": q.get("unit"), "bound": q.get("bound") or "min", "bound_stated": q.get("bound"),
                                        "note": None if q.get("bound") else "条件の語がない数量。下限として扱う（ちょうどの読みは未確定）"}
    fp["sufficiency_stated19"] = [{"utterance_id": n.get("utterance_id"), "matched": n.get("matched")} for n in suff] or None
    return fp


def progress19(v, focus):
    """本人が求める水準への接近の度合い（大きいほど近い）。数量の条件があればその水準まで、なければ向き。"""
    lv = focus.get("level19")
    d = focus.get("direction") or "+"
    if lv:
        L, b = lv["value"], lv["bound"]
        return min(v, L) if b == "min" else -max(v - L, 0.0) if b == "max" else -abs(v - L)
    return -v if d == "-" else v


def focus_kind19(vb, focus):
    """重点の種類: improve（改善の余地を見る）・maintain（保つ希望）・satisfied_maintain（数量の水準を既に満たす、または本人が十分と述べた。これ以上の増加を改善にしない）。"""
    if (focus.get("direction") or "+") == "maintain":
        return "maintain"
    if focus.get("sufficiency_stated19"):
        return "satisfied_maintain"
    lv = focus.get("level19")
    if lv and vb is not None:
        L, b = lv["value"], lv["bound"]
        if (b == "min" and vb >= L - EPS) or (b == "max" and vb <= L + EPS) or (b == "exact" and abs(vb - L) <= EPS):
            return "satisfied_maintain"
    return "improve"


def change19(vb, vn, focus, kind):
    if vb is None or vn is None:
        return None
    if kind in ("maintain", "satisfied_maintain"):
        lv = focus.get("level19")
        if kind == "satisfied_maintain" and lv:
            pb, pn = progress19(vb, focus), progress19(vn, focus)
            return "worsened" if pn < pb - EPS else "maintained"
        s = -1 if (focus.get("direction") or "+") == "-" else 1
        return "worsened" if s * (vn - vb) < -EPS else "maintained"
    pb, pn = progress19(vb, focus), progress19(vn, focus)
    return "improved" if pn > pb + EPS else ("worsened" if pn < pb - EPS else "unchanged")


def level_met19(v, focus):
    lv = focus.get("level19")
    if not lv or v is None:
        return None
    L, b = lv["value"], lv["bound"]
    return v >= L - EPS if b == "min" else v <= L + EPS if b == "max" else abs(v - L) <= EPS


def _sig(o):
    return hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def opportunity19(measurer, conditions, base_state, candidate_sets, focus_public, candidate_info=None):
    """改善機会の判定（方式の選択を受け取らない）。
    conditions: 評価側の条件 [{id, person, item, scope, op, threshold}]。candidate_sets: {名前: 候補の配置の一覧}（同じ公開環境・編集権限で基準案から列挙した候補。例: common_eval・CS0・CS1）。
    focus_public: {person: focus_public19 の戻り値、または事前に保存した評価側の注釈（同じ形）}。candidate_info: {名前: {"truncated": bool, "shortage": bool}}。
    戻り値の persons[p]: ①evaluable・class・focus・value_base・others_satisfied・sets[名前] = {n, n_improving②, n_joint③, …}。signature は内容のハッシュ（outcome19 が写す）。"""
    ci = candidate_info or {}
    rows = []
    for c in conditions:
        vb = measurer.value(base_state, c["item"], c.get("scope"))
        rows.append(dict(c, value_base=vb, met_base=E18.cond_status(vb, c)))
    persons = sorted({c["person"] for c in conditions} | set(focus_public or {}))
    out = {"version": EVALUATE19_VERSION, "condition_rows_base": rows, "sets": {k: {"n": len(v), **(ci.get(k) or {})} for k, v in candidate_sets.items()}, "persons": {}}
    cache = {}

    def cvals(name, item, scope):
        key = (name, item, scope)
        if key not in cache:
            cache[key] = [measurer.value(st, item, scope) for st in candidate_sets[name]]
        return cache[key]
    for p in persons:
        fp = (focus_public or {}).get(p)
        others = [r for r in rows if r["person"] != p]
        others_sat = [r for r in others if r["met_base"]]
        e = {"n_others_conditions": len(others), "others_satisfied": [r["id"] for r in others_sat], "others_satisfied_zero": not others_sat, "others_unmeasurable_base": [r["id"] for r in others if r["value_base"] is None]}
        if fp is None:
            out["persons"][p] = dict(e, evaluable=False, cls="no_focus_input")
            continue
        if fp.get("item") is None:
            out["persons"][p] = dict(e, evaluable=False, cls=fp.get("category") or "focus_unknown", reason=fp.get("reason"), basis=fp.get("basis"))
            continue
        item, scope = fp["item"], fp.get("scope")
        fz = {"item": item, "scope": scope, "direction": fp.get("direction") or "+", "validity": fp.get("validity"), "origin_class": fp.get("origin_class"), "relation": fp.get("relation"), "category": fp.get("category"),
              "basis": fp.get("basis"), "level19": fp.get("level19"), "sufficiency_stated19": fp.get("sufficiency_stated19")}
        vb = measurer.value(base_state, item, scope)
        if vb is None:
            out["persons"][p] = dict(e, evaluable=False, cls="unevaluable", focus=fz, value_base=None, reason="重点の量を基準案で測定できない（未対応・評価不能）")
            continue
        kind = focus_kind19(vb, fz)
        e.update(evaluable=True, cls=kind, focus=fz, value_base=vb, focus_level_met_base=level_met19(vb, fz), sets={})
        pb = progress19(vb, fz)
        for name in candidate_sets:
            vals = cvals(name, item, scope)
            info = ci.get(name) or {}
            s = {"n": len(vals), "n_unmeasurable": sum(1 for v in vals if v is None), "truncated": bool(info.get("truncated")), "shortage": bool(info.get("shortage"))}
            if kind == "improve":
                opp = [i for i, v in enumerate(vals) if v is not None and progress19(v, fz) > pb + EPS]
                joint, joint_unmeas = [], 0
                if others_sat:
                    for i in opp:
                        st = [E18.cond_status(cvals(name, o["item"], o.get("scope"))[i], o) for o in others_sat]
                        if any(x is None for x in st):
                            joint_unmeas += 1
                        elif all(st):
                            joint.append(i)
                s.update(n_improving=len(opp), has_opportunity=bool(opp), n_joint=len(joint) if others_sat else None, has_joint=bool(joint) if others_sat else None, n_improving_others_unmeasurable=joint_unmeas,
                         best_value=max((vals[i] for i in opp), default=None) if fz["direction"] != "-" else min((vals[i] for i in opp), default=None),
                         no_opportunity_reason=None if opp else ("candidate_shortage" if not vals or info.get("shortage") else "search_truncated" if info.get("truncated") else "no_improving_candidate"))
            else:
                keep = [i for i, v in enumerate(vals) if v is not None and change19(vb, v, fz, kind) == "maintained"]
                s.update(n_improving=None, has_opportunity=None, n_joint=None, has_joint=None, n_keeping_own=len(keep))
            e["sets"][name] = s
        out["persons"][p] = e
    out["signature"] = _sig({"rows": rows, "persons": out["persons"], "sets": out["sets"]})
    return out


def outcome19(measurer, conditions, base_state, next_result, opportunity, set_name):
    """方式が選んだ配置（next_result）での結果。方式の名前は受け取らない。opportunity は opportunity19 の戻り値（変えない）。set_name は、その方式が利用できた候補集合の名前。
    next_result: {"kind": NEXT_KINDS, "state": 次案（proposed・no_change の時）}。"""
    kind = next_result.get("kind")
    assert kind in NEXT_KINDS, kind
    has_next = kind in ("proposed", "no_change")
    ns = next_result.get("state") if has_next else None
    rows = []
    for c in conditions:
        vb = measurer.value(base_state, c["item"], c.get("scope"))
        vn = measurer.value(ns, c["item"], c.get("scope")) if has_next else None
        mb, mn = E18.cond_status(vb, c), (E18.cond_status(vn, c) if has_next else None)
        rows.append(dict(c, value_base=vb, value_next=vn, met_base=mb, met_next=mn, lost_satisfied=bool(mb and mn is False), gained=bool(mb is False and mn), unmeasurable_next=bool(has_next and vn is None)))
    out = {"version": EVALUATE19_VERSION, "next_kind": kind, "set_name": set_name, "opportunity_signature": opportunity["signature"], "rows": rows, "persons": {},
           "both_conditions_met": bool(rows) and has_next and all(r["met_next"] for r in rows), "unmet_conditions_next": [r["id"] for r in rows if has_next and r["met_next"] is False],
           "unmeasurable_conditions_next": [r["id"] for r in rows if r["unmeasurable_next"]]}
    for p, o in opportunity["persons"].items():
        own_rows = [r for r in rows if r["person"] == p]
        e = {"evaluable": o["evaluable"], "cls": o["cls"], "others_satisfied_zero": o["others_satisfied_zero"]}
        s = (o.get("sets") or {}).get(set_name) or {}
        common = (o.get("sets") or {}).get("common_eval") or {}
        e["opportunity"] = {"in_set": s.get("has_opportunity"), "joint_in_set": s.get("has_joint"), "in_common_eval": common.get("has_opportunity"), "joint_in_common_eval": common.get("has_joint"),
                            "no_opportunity_reason": s.get("no_opportunity_reason")}
        if kind in EXCLUDE_KINDS:
            out["persons"][p] = dict(e, outcome=EXCLUDE_KINDS[kind], counted=False)
            continue
        if not o["evaluable"]:
            out["persons"][p] = dict(e, outcome=o["cls"], counted=False)
            continue
        fz = o["focus"]
        vb, vn = o["value_base"], measurer.value(ns, fz["item"], fz.get("scope"))
        if vn is None:
            out["persons"][p] = dict(e, outcome="unevaluable_next", counted=False, value_base=vb, value_next=None)
            continue
        ch = change19(vb, vn, fz, o["cls"])
        sat_ids = set(o["others_satisfied"])
        others_sat = [r for r in rows if r["id"] in sat_ids]
        lost = [r["id"] for r in others_sat if r["lost_satisfied"]]
        unmeas = [r["id"] for r in others_sat if r["unmeasurable_next"]]
        own_lost = [r["id"] for r in own_rows if r["lost_satisfied"]]
        e.update(counted=True, value_base=vb, value_next=vn, physical_delta=round(vn - vb, 4), focus_level_met_base=o.get("focus_level_met_base"), focus_level_met_next=level_met19(vn, fz), own_change=ch,
                 others_kept=[r["id"] for r in others_sat if r["met_next"]], others_lost=lost, others_unmeasurable_next=unmeas, others_kept_all=bool(others_sat) and not lost and not unmeas,
                 own_conditions_lost=own_lost, disadvantaged=bool(ch == "worsened" or own_lost))
        if o["cls"] in ("maintain", "satisfied_maintain"):
            e["outcome"] = ("maintain_kept" if ch == "maintained" else "maintain_worsened") if o["cls"] == "maintain" else ("satisfied_kept" if ch == "maintained" else "satisfied_worsened")
        elif ch == "improved":
            oth = "others_zero" if not others_sat else "others_unmeasurable" if unmeas else "others_lost" if lost else "others_kept"
            e["outcome"] = f"own_improved_{oth}"
            e["improved_outside_opportunity"] = s.get("has_opportunity") is False          # 候補集合に改善の案がないのに、選ばれた配置が改善（候補集合の外の案）。機会ありの分母に入れない
        elif s.get("has_opportunity") is False:
            e["outcome"] = s.get("no_opportunity_reason") or "no_improving_candidate"
        else:
            e["outcome"] = "own_unchanged_with_opportunity" if ch == "unchanged" else "own_worsened_with_opportunity"
        out["persons"][p] = e
    return out


def denominators19(pairs, persons=None):
    """pairs: [(opportunity19 の戻り値, outcome19 の戻り値)] の一覧（履歴・巡ごと）。人物・時点を単位に、分母の連鎖と理由別の数を数える。
    ②③は opportunity の値（候補集合 set_name）だけで決め、結果（選ばれた配置）から変えない。"""
    d = {"planned": 0, "excluded_technical": {}, "not_evaluable": {}, "evaluable": 0, "maintain_type": {"n": 0, "kept": 0, "worsened": 0}, "improve_type": 0, "no_opportunity": {}, "with_opportunity": 0, "others_satisfied_zero_with_opportunity": 0,
         "others_unmeasurable_with_opportunity": 0, "no_joint_candidate": 0, "with_joint_opportunity": 0,
         "among_opportunity": {"improved": 0, "unchanged": 0, "worsened": 0},
         "among_joint": {"improved_others_kept": 0, "improved_others_lost": 0, "improved_others_unmeasurable": 0, "unchanged": 0, "worsened": 0, "unchanged_or_worsened_others_lost": 0},
         "improved_outside_opportunity": 0, "disadvantaged": 0, "both_conditions_met_steps": 0, "n_steps": 0, "rows": []}
    for k, (opp, oc) in enumerate(pairs):
        d["n_steps"] += 1
        d["both_conditions_met_steps"] += int(bool(oc.get("both_conditions_met")))
        for p, r in oc["persons"].items():
            if persons is not None and p not in persons:
                continue
            d["planned"] += 1
            o = r["outcome"]
            row = {"step": k, "person": p, "outcome": o, "cls": r["cls"]}
            d["rows"].append(row)
            if o in EXCLUDE_KINDS.values():
                d["excluded_technical"][o] = d["excluded_technical"].get(o, 0) + 1
                continue
            if not r.get("counted"):
                d["not_evaluable"][o] = d["not_evaluable"].get(o, 0) + 1
                continue
            d["evaluable"] += 1
            d["disadvantaged"] += int(bool(r.get("disadvantaged")))
            if r["cls"] in ("maintain", "satisfied_maintain"):
                d["maintain_type"]["n"] += 1
                d["maintain_type"]["kept" if o.endswith("_kept") else "worsened"] += 1
                continue
            d["improve_type"] += 1
            op = r["opportunity"]
            if not op["in_set"]:
                reason = op.get("no_opportunity_reason") or "no_improving_candidate"
                d["no_opportunity"][reason] = d["no_opportunity"].get(reason, 0) + 1
                d["improved_outside_opportunity"] += int(bool(r.get("improved_outside_opportunity")))
                continue
            d["with_opportunity"] += 1
            ch = r["own_change"]
            d["among_opportunity"][ch] += 1
            row["with_opportunity"] = True
            if r["others_satisfied_zero"]:
                d["others_satisfied_zero_with_opportunity"] += 1
                continue
            if op["joint_in_set"] is None:
                d["others_unmeasurable_with_opportunity"] += 1
                continue
            if not op["joint_in_set"]:
                d["no_joint_candidate"] += 1
                continue
            d["with_joint_opportunity"] += 1
            row["with_joint_opportunity"] = True
            if ch == "improved":
                key = "improved_others_kept" if r["others_kept_all"] else ("improved_others_unmeasurable" if r["others_unmeasurable_next"] else "improved_others_lost")
            else:
                key = ch
                d["among_joint"]["unchanged_or_worsened_others_lost"] += int(bool(r["others_lost"]))
            d["among_joint"][key] += 1
    return d
