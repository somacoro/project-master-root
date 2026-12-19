"""採点と選択（pw-select-integrated-v1、開発版・未採用）。

v7 の採点（select7.score7。効用・十分性・集約 F・編集費用 M・同点規則は v5 のまま）の結果に、v9 と同じ処理（希望の意味の代理評価、最低条件を超える分の診断条件、
達成条件の一覧と未達の数え方）と、次を足す。v10 の規則を全て既定にすると select9.score9 と同じ結果になる（照合は tests と analysis の regress）。
  1. 対応する測定量の十分性（suff_map="matched"）: 十分性は、同じ対象・測定量・範囲の評価にだけ反映する。
       席数についての十分性（count）   … その項目・範囲の線形の評価 s(min(f, b)) と、存在の代理評価 min(1, min(f, b)/閾値) に反映する。まとまりの代理評価には反映しない
       まとまりについての十分性（gathering）… まとまりの代理評価 min(1, min(m, b_g)/g) にだけ反映する。b_g は十分性を述べた時の基準案での最大のまとまりの席数。席数の評価には反映しない
       面積についての十分性（area）     … その項目・範囲の線形の評価に反映する
       測定量が未確定（undetermined）   … 記録に残すだけで、どの評価にも反映しない
     "legacy"（既定）は v9 まで: 十分性は線形の評価にだけ効き、代理評価には効かない
  2. 達成条件: conditions10（単位・測定量・適用条件を含む鍵）。extra_conditions(row, cand) で、個別の移動・操作間の優先・条件付きの希望の条件を足す
  3. 名指しの ID がある時の同点の順: 同点規則の鍵の最後に、名指しの ID の位置を含む鍵（identity_key）と候補の順を足す（同じ物理配置で ID の位置だけが違う候補の順を決めるため）。
     名指しがなければ v9 と同じ鍵
  選択の鍵: (幾何違反あり, 未達数, round(F+M, 9), 編集数, 同点規則)
編集費用の係数（settings.lambda_edit）と同点規則（settings.tie_rule）は設定として切り替えられる（既定は 1e-4・tie-public-change-v1）。人物間の集約は変えない。
"""
from ..consensus_w import select as SL
from ..consensus_w2 import wishset2 as W2
from ..consensus_w5 import select5 as S5
from ..consensus_w7 import select7 as S7
from ..consensus_w9 import meaning9 as M9
from . import SELECT10_VERSION
from . import conditions10 as CD10
from .rules10 import rules10


def _scope_of(pm, item, scope_key):
    for sb in (pm.get("subs") or {}).get(item) or []:
        if sb["scope_key"] == scope_key:
            return sb["scope"]
    return None


def _re_evaluate(ev, cand, pm, pr, person, rules, min_levels, meaning_settings, suff_ctx):
    """1 人物・1 候補の満足度と効用を、意味・最低条件・十分性の規則つきで計算し直す。変わり得る内訳がなければ None。"""
    mean = pm.get("meaning") or {}
    sm = pm.get("suff_measure") or {}
    special = any(v["mode"] in ("existence", "gathering") for v in mean.values()) if rules["meaning_eval"] else False
    capped = rules["beyond_min"] == "cap" and any(k[0] == person for k in min_levels)
    matched = rules["suff_map"] == "matched" and bool(pm.get("suff"))
    if not special and not capped and not matched:
        return None
    s_parent, detail, proxies, suff_used = {}, {}, [], []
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
            kind = (m["mode"] if (px is not None and "s" in px) else "linear")
            meas = None
            b_count = b                                     # legacy: 十分性は線形の評価にだけ効く
            if rules["suff_map"] == "matched" and b is not None:
                meas = (sm.get((k, sk)) or {}).get("measure") or "undetermined"
                b_count = b if meas in ("count", "area") else None
                d2["suff_measure"] = meas
            if kind == "gathering":
                s = px["s"]
                if rules["suff_map"] == "matched" and meas == "gathering":
                    bg = (suff_ctx or {}).get((person, k, sk))
                    if bg is not None:
                        s = min(1.0, min(px["quantity"], bg) / px["threshold"])
                        d2["suff_gathering_base"] = bg
                        suff_used.append({"item": k, "scope_key": sk, "measure": "gathering", "applied_to": "gathering_proxy", "base": bg})
                    else:
                        d2["suff_unapplied"] = "まとまりの十分性の基準量が計算できない"
                elif b is not None:
                    d2["suff_unapplied"] = "席数（または未確定）の十分性は、まとまりの評価に反映しない"
                d2.update(meaning_mode=m["mode"], meaning_acquired_by=m["acquired_by"], proxy=px)
                proxies.append({"item": k, "scope_key": sk, **px})
            elif kind == "existence":
                s = px["s"]
                if rules["suff_map"] == "matched" and b_count is not None:
                    s = min(1.0, min(v, b_count) / px["threshold"])
                    suff_used.append({"item": k, "scope_key": sk, "measure": meas, "applied_to": "existence_proxy", "base": b_count})
                elif rules["suff_map"] == "matched" and b is not None:
                    d2["suff_unapplied"] = "まとまり（または未確定）の十分性は、席数の評価に反映しない"
                d2.update(meaning_mode=m["mode"], meaning_acquired_by=m["acquired_by"], proxy=px)
                proxies.append({"item": k, "scope_key": sk, **px})
            else:
                cap = v if b_count is None else min(v, b_count)
                lvl = min_levels.get((person, k, sk)) if rules["beyond_min"] == "cap" else None
                if lvl is not None:
                    cap = min(cap, lvl)
                    d2["beyond_min_capped_at"] = lvl
                s = ev.s_of(cap, k)
                if px is not None:
                    d2["proxy_unevaluable"] = px.get("unevaluable")
                if rules["suff_map"] == "matched" and b is not None:
                    if b_count is None:
                        d2["suff_unapplied"] = "まとまりの十分性は席数の評価に反映しない" if meas == "gathering" else "測定量が未確定の十分性は反映しない（保存だけ）"
                    else:
                        suff_used.append({"item": k, "scope_key": sk, "measure": meas, "applied_to": "linear", "base": b_count})
            d2["s"] = round(s, 6)
            vals.append(s)
            nd.append(d2)
        detail[k] = nd
        s_parent[k] = (sum(vals) / len(vals)) if vals else pr["s"].get(k, 0.0)
    U = sum(pm["weights"][k] * s_parent[k] for k in s_parent)
    return {"s": {k: round(v, 6) for k, v in s_parent.items()}, "w": pr["w"], "detail": detail, "U": round(U, 9), "D": round(1.0 - U, 9), "proxies": proxies, "re_evaluated": True, "suff_used": suff_used}


def score10(ev, cands, pms, op_goals=None, base=None, settings=None, levels=(), rules=None, base_id=None, meaning_settings=None, extra_conditions=None, named_ids=(), suff_ctx=None):
    rules = rules10(**(rules or {}))
    st = dict(S5.SETTINGS5, **(settings or {}))
    agg = st["aggregation"]
    lv_all = list(levels) if (rules["level"] or rules["maintain"]) else []
    r = S7.score7(ev, cands, pms, op_goals, base, settings, levels=lv_all, moves=(), use_levels=True, use_moves=False)
    rows = r["rows"]
    if not rows:
        return dict(r, select10_version=SELECT10_VERSION, rules=rules)
    by_c = {c["cand_id"]: c for c in cands}
    min_levels = {(lv.get("person"), lv["target"]["item"], W2.scope_key(lv["target"].get("scope"))): lv["level"]["value"] for lv in lv_all if lv["level"]["bound"] == "min"}
    persons = r["persons"]
    n_re = 0
    for row in rows:
        c = by_c[row["cand_id"]]
        changed = False
        for p in persons:
            new = _re_evaluate(ev, c, pms[p], row["per_person"][p], p, rules, min_levels, meaning_settings, suff_ctx)
            if new is not None:
                row["per_person"][p] = new
                changed = True
        if changed:
            n_re += 1
            Ds = [row["per_person"][p]["D"] for p in persons]
            F = agg["mean_weight"] * (sum(Ds) / len(Ds)) + agg["max_weight"] * SL.smoothmax(Ds, agg["softmax_tau"])
            row["F"] = round(F, 9)
            row["total"] = round(F + row["M"], st["tie_round"])
        conds = CD10.conditions_of(row, op_goals, lv_all, base_id, extra_conditions(row, c) if extra_conditions else ())
        cnt = CD10.count_unmet(conds)
        row["conditions"] = conds
        row["unmet_each"], row["unmet_dedup"], row["unmet_dedup_v9_key"], row["unmet_duplicates"] = cnt["each"], cnt["dedup"], cnt["dedup_v9_key"], cnt["duplicates"]
        row["n_not_applicable"] = cnt["n_not_applicable"]
        row["unmet_total"] = cnt[rules["unmet_count"]]
    head = lambda x: (x["geom"] > 0, x["unmet_total"], x["total"])  # noqa: E731
    if named_ids:
        idk = lambda x: (by_c[x["cand_id"]].get("identity_key") or by_c[x["cand_id"]]["physical_key"], x["order"])  # noqa: E731
    else:
        idk = lambda x: ()  # noqa: E731
    legacy = sorted(rows, key=lambda x: head(x) + (x["n_edits"], x["order"]))
    ruled = sorted(rows, key=lambda x: head(x) + (x["n_edits"],) + tuple(x["tie_key"]) + idk(x))
    use = ruled if st.get("tie_rule") == "tie-public-change-v1" else legacy
    for i, x in enumerate(use):
        x["rank"] = i + 1
    b = use[0]
    ties = [x["cand_id"] for x in use if head(x) == head(b)]
    return {"rows": use, "chosen": b["cand_id"], "chosen_legacy": legacy[0]["cand_id"], "chosen_tie_rule": ruled[0]["cand_id"], "ties": ties, "n_ties": len(ties),
            "tie_rule_changed_choice": legacy[0]["cand_id"] != ruled[0]["cand_id"], "by_id": {x["cand_id"]: x for x in use}, "rank": {x["cand_id"]: x["rank"] for x in use},
            "persons": persons, "settings": st, "effective_settings": dict(r["effective_settings"], select10_version=SELECT10_VERSION, rules=rules, n_rows_re_evaluated=n_re, named_ids=sorted(named_ids or [])),
            "levels_unmet_by_all_candidates": r.get("levels_unmet_by_all_candidates"), "n_candidates": len(rows), "select10_version": SELECT10_VERSION, "rules": rules}


def decided_by10(res):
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


def why_below(x, top):
    """ある候補が、選択案と比べてどの鍵で下になったか（選択の鍵の順）。"""
    if x["cand_id"] == top["cand_id"]:
        return "選択案"
    if (x["geom"] > 0) != (top["geom"] > 0):
        return "幾何の違反"
    if x["unmet_total"] != top["unmet_total"]:
        return f"未達数（{x['unmet_total']} 対 選択案 {top['unmet_total']}）"
    if x["total"] != top["total"]:
        return f"F+M（{x['total']} 対 選択案 {top['total']}）"
    return "同点規則（編集数・変化量・鍵の順）"
