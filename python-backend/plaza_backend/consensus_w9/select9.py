"""採点と選択（pw-select-conditions-meaning-v1、開発版・未採用）。

v7 の採点（select7.score7。効用・十分性・集約 F・編集費用 M・同点規則は v5 のまま）の結果に、次を足す。規則を全て切ると score5 と同じ結果になる。
  1. 希望の意味に対応する代理評価（meaning_eval）: 人物モデルの meaning に existence・gathering がある内訳は、meaning9.proxy_satisfaction の満足度に替える。
     他の内訳は既存の式のまま計算し直す（s = clip((f−lo)/(hi−lo))、十分性は s(min(f, b))）。
  2. 最低条件を超える分の便益（beyond_min="cap"）: その人物・項目・範囲に最低水準があれば s(min(f, 水準)) とする診断条件。既定の "linear" は既存のまま。
  3. 達成条件の一覧と、未達の数え方（unmet_count）: 鍵の 2 段目を、記録ごと（each）か、同等の条件は 1 つ（dedup）で数える。
  選択の鍵: (幾何違反あり, 未達数, round(F+M, 9), 編集数, 同点規則)
満足度を替えた人物は、効用 U・不満 D を同じ式で計算し直し、F は全員の D から同じ集約（平均＋滑らかな最大、τ）で計算し直す。
extra_conditions(row, cand) を渡すと、他のモジュール（move9 など）の達成条件を一覧に足せる（鍵と判定を持つ辞書の一覧を返す関数）。
"""
from ..consensus_w import select as SL
from ..consensus_w5 import select5 as S5
from ..consensus_w7 import select7 as S7
from . import SELECT9_VERSION
from . import conditions9 as CD9
from . import meaning9 as M9
from .rules9 import rules9


def _scope_of(pm, item, scope_key):
    for sb in (pm.get("subs") or {}).get(item) or []:
        if sb["scope_key"] == scope_key:
            return sb["scope"]
    return None


def _re_evaluate(ev, cand, pm, pr, person, rules, min_levels, meaning_settings):
    """1 人物・1 候補の満足度と効用を、意味と最低条件の規則つきで計算し直す。変わる内訳がなければ None。"""
    mean = pm.get("meaning") or {}
    special = any(v["mode"] in ("existence", "gathering") for v in mean.values()) if rules["meaning_eval"] else False
    capped = rules["beyond_min"] == "cap" and any(k[0] == person for k in min_levels)
    if not special and not capped:
        return None
    s_parent, detail, proxies = {}, {}, []
    for k, w in pm["weights"].items():
        ds = pr["detail"].get(k) or []
        vals, nd = [], []
        for d in ds:
            d2 = dict(d)
            if d.get("value") is None or "s" not in d:
                nd.append(d2)
                continue
            v, b, sk = d["value"], d.get("suff_base"), d["scope_key"]
            m = mean.get((k, sk)) if rules["meaning_eval"] else None
            px = M9.proxy_satisfaction(ev, cand, k, _scope_of(pm, k, sk), m["mode"], v, meaning_settings) if m and m["mode"] in ("existence", "gathering") else None
            if px is not None and "s" in px:
                s = px["s"]
                d2.update(meaning_mode=m["mode"], meaning_acquired_by=m["acquired_by"], proxy=px)
                proxies.append({"item": k, "scope_key": sk, **px})
            else:
                cap = v if b is None else min(v, b)
                lvl = min_levels.get((person, k, sk)) if rules["beyond_min"] == "cap" else None
                if lvl is not None:
                    cap = min(cap, lvl)
                    d2["beyond_min_capped_at"] = lvl
                s = ev.s_of(cap, k)
                if px is not None:
                    d2["proxy_unevaluable"] = px.get("unevaluable")
            d2["s"] = round(s, 6)
            vals.append(s)
            nd.append(d2)
        detail[k] = nd
        s_parent[k] = (sum(vals) / len(vals)) if vals else pr["s"].get(k, 0.0)
    U = sum(pm["weights"][k] * s_parent[k] for k in s_parent)
    return {"s": {k: round(v, 6) for k, v in s_parent.items()}, "w": pr["w"], "detail": detail, "U": round(U, 9), "D": round(1.0 - U, 9), "proxies": proxies, "re_evaluated": True}


def score9(ev, cands, pms, op_goals=None, base=None, settings=None, levels=(), rules=None, base_id=None, meaning_settings=None, extra_conditions=None):
    rules = rules9(**(rules or {}))
    st = dict(S5.SETTINGS5, **(settings or {}))
    agg = st["aggregation"]
    lv_all = list(levels) if (rules["level"] or rules["maintain"]) else []
    r = S7.score7(ev, cands, pms, op_goals, base, settings, levels=lv_all, moves=(), use_levels=True, use_moves=False)
    rows = r["rows"]
    if not rows:
        return dict(r, select9_version=SELECT9_VERSION, rules=rules)
    by_c = {c["cand_id"]: c for c in cands}
    from ..consensus_w2 import wishset2 as W2
    min_levels = {(lv.get("person"), lv["target"]["item"], W2.scope_key(lv["target"].get("scope"))): lv["level"]["value"] for lv in lv_all if lv["level"]["bound"] == "min"}
    persons = r["persons"]
    n_re = 0
    for row in rows:
        c = by_c[row["cand_id"]]
        changed = False
        for p in persons:
            new = _re_evaluate(ev, c, pms[p], row["per_person"][p], p, rules, min_levels, meaning_settings)
            if new is not None:
                row["per_person"][p] = new
                changed = True
        if changed:
            n_re += 1
            Ds = [row["per_person"][p]["D"] for p in persons]
            F = agg["mean_weight"] * (sum(Ds) / len(Ds)) + agg["max_weight"] * SL.smoothmax(Ds, agg["softmax_tau"])
            row["F"] = round(F, 9)
            row["total"] = round(F + row["M"], st["tie_round"])
        conds = CD9.conditions_of(row, op_goals, lv_all, base_id, extra_conditions(row, c) if extra_conditions else ())
        cnt = CD9.count_unmet(conds)
        row["conditions"] = conds
        row["unmet_each"], row["unmet_dedup"], row["unmet_duplicates"] = cnt["each"], cnt["dedup"], cnt["duplicates"]
        row["unmet_total"] = cnt[rules["unmet_count"]]
    head = lambda x: (x["geom"] > 0, x["unmet_total"], x["total"])  # noqa: E731
    legacy = sorted(rows, key=lambda x: head(x) + (x["n_edits"], x["order"]))
    ruled = sorted(rows, key=lambda x: head(x) + (x["n_edits"],) + x["tie_key"])
    use = ruled if st.get("tie_rule") == "tie-public-change-v1" else legacy
    for i, x in enumerate(use):
        x["rank"] = i + 1
    b = use[0]
    ties = [x["cand_id"] for x in use if head(x) == head(b)]
    return {"rows": use, "chosen": b["cand_id"], "chosen_legacy": legacy[0]["cand_id"], "chosen_tie_rule": ruled[0]["cand_id"], "ties": ties, "n_ties": len(ties),
            "tie_rule_changed_choice": legacy[0]["cand_id"] != ruled[0]["cand_id"], "by_id": {x["cand_id"]: x for x in use}, "rank": {x["cand_id"]: x["rank"] for x in use},
            "persons": persons, "settings": st, "effective_settings": dict(r["effective_settings"], select9_version=SELECT9_VERSION, rules=rules, n_rows_re_evaluated=n_re),
            "levels_unmet_by_all_candidates": r.get("levels_unmet_by_all_candidates"), "n_candidates": len(rows), "select9_version": SELECT9_VERSION, "rules": rules}


def decided_by9(res):
    rows = res["rows"]
    if not rows:
        return None
    b = rows[0]
    nxt = next((x for x in rows[1:] if x["cand_id"] not in res["ties"]), None)
    if nxt is None:
        return "全候補が同点（同点規則で決定）"
    if (b["geom"] > 0) != (nxt["geom"] > 0):
        return "幾何違反の有無"
    if b["unmet_total"] != nxt["unmet_total"]:
        return f"未達の達成条件の数（{b['unmet_total']} 対 次点 {nxt['unmet_total']}。数え方 {res['rules']['unmet_count']}）"
    return f"F+M（{b['total']} 対 次点 {nxt['total']}）" + (f"、同点 {len(res['ties'])} 件は同点規則" if len(res["ties"]) > 1 else "")
