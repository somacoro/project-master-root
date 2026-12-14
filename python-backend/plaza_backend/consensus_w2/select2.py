"""範囲つきの人物別効用・操作目標・十分性を含む採点と、同時成立候補の集計（pw-select-scoped-v1、開発版）。

  s_{p,k,j}(x) = clip((f_{k,j}(x) − lo_k)/(hi_k − lo_k), 0, 1)    f_{k,j}: 項目 k を範囲 j で数えた値（geo.RegionalValues）。lo・hi は親項目の固定値
  十分性（suff-cap-v1, γ=0）: (p, k, j) に基準量 b があれば s' = s(min(f, b))（基準未満は従来どおり、超える分の追加利益だけ 0）
  s_{p,k}(x)   = mean_j s_{p,k,j}(x)     （親項目の内訳の平均。parent-mean-v1、暫定。内訳が1つ＝v0 と同じ）
  U_p(x)       = Σ_k w_{p,k} s_{p,k}(x)  （w は親項目の重み。A 等重み・B 事後の期待重み・E 固定順位重み）
  F, M, 選択の鍵は v0（consensus_w.select）と同じ: (幾何違反あり, 操作目標の未達数, round(F+M, 9), 編集数, 候補の順)
  操作目標: 範囲（geo / use_region）と向き（+ は基準案より大きい・− は小さい・maintain は下回らない）。範囲が未確定の操作目標は数えない。
範囲の内訳が全て数えられない（範囲が未確定）ときは、敷地全体の値で数え、その旨を行に記録する（site_fallback。黙って置き換えない）。
"""
from ..consensus_w import select as SL
from . import SELECT2_VERSION
from .geo import RegionalValues

SETTINGS = dict(SL.SETTINGS, version=SELECT2_VERSION, parent_rule="parent-mean-v1", suff_rule="suff-cap-v1", suff_gamma=0.0,
                unresolved_scope="site_fallback（記録つき）")


class Evaluator2:
    def __init__(self, scene, norm):
        self.scene = scene
        self.norm = norm            # 固定の尺度（比較の間で変えない）
        self.rv = RegionalValues(scene)
        self.clipped = {}

    def value(self, cand, item, scope=None):
        if scope and scope.get("kind") == "use_region" and item == "lawn_area":
            return self.rv.value(cand, item, scope)
        return self.rv.value(cand, item, scope)

    def s_of(self, v, item):
        n = self.norm[item]
        if v > n["hi"] + 1e-9:
            self.clipped[item] = self.clipped.get(item, 0) + 1
        return SL.s_value(v, n["lo"], n["hi"])


def score2(ev, cands, pms, op_goals=None, base=None, settings=None, gamma=0.0):
    st = dict(SETTINGS, **(settings or {}))
    agg = st["aggregation"]
    persons = sorted(p for p, m in pms.items() if m["weights"])
    rows = []
    for c in cands:
        per = {}
        for p in persons:
            m = pms[p]
            s_parent, detail = {}, {}
            for k, w in m["weights"].items():
                subs = (m.get("subs") or {}).get(k) or [{"scope": None, "scope_key": "site", "wish_id": None}]
                vals = []
                for sb in subs:
                    v = ev.value(c, k, sb["scope"])
                    rec = {"wish_id": sb.get("wish_id"), "scope_key": sb["scope_key"], "value": v}
                    if v is None:
                        rec["unevaluable"] = "scope_unresolved"
                        detail.setdefault(k, []).append(rec)
                        continue
                    b = (m.get("suff") or {}).get((k, sb["scope_key"]))
                    if b is not None:
                        lo_part = ev.s_of(min(v, b), k)
                        s = lo_part + gamma * (ev.s_of(v, k) - lo_part)
                        rec["suff_base"] = b
                    else:
                        s = ev.s_of(v, k)
                    rec["s"] = round(s, 6)
                    vals.append(s)
                    detail.setdefault(k, []).append(rec)
                if not vals:          # 範囲が全て未確定 → 敷地全体で数え、記録する
                    v = ev.value(c, k, None)
                    s = ev.s_of(v, k)
                    vals = [s]
                    detail[k].append({"scope_key": "site", "value": v, "s": round(s, 6), "site_fallback": True})
                s_parent[k] = sum(vals) / len(vals)
            U = sum(m["weights"][k] * s_parent[k] for k in s_parent)
            per[p] = {"s": {k: round(v, 6) for k, v in s_parent.items()}, "w": {k: round(v, 6) for k, v in m["weights"].items()},
                      "detail": detail, "U": round(U, 9), "D": round(1.0 - U, 9)}
        Ds = [per[p]["D"] for p in persons]
        F = (agg["mean_weight"] * (sum(Ds) / len(Ds)) + agg["max_weight"] * SL.smoothmax(Ds, agg["softmax_tau"])) if Ds else 0.0
        M = st["lambda_edit"] * c["n_edits"]
        og = []
        for g in (op_goals or []):
            if not g.get("usable", True):
                og.append({"ev_id": g.get("ev_id"), "item": g["target"]["item"], "skipped": "unusable (scope unresolved or direction unknown)"})
                continue
            sc = g["target"].get("scope")
            if sc is None and g["target"].get("region_ids"):
                sc = {"kind": "use_region", "region_ids": g["target"]["region_ids"]}
            it = g["target"]["item"]
            vc, vb = ev.value(c, it, sc), ev.value(base, it, sc)
            d = g.get("direction", "+")
            met = (vc > vb + st["op_goal_eps"]) if d == "+" else (vc < vb - st["op_goal_eps"]) if d == "-" else (vc >= vb - st["op_goal_eps"])
            og.append({"ev_id": g.get("ev_id"), "person": g.get("person"), "item": it, "scope": (sc or {}).get("label") or (sc or {}).get("region_ids"),
                       "direction": d, "value": vc, "base_value": vb, "met": met})
        counted = [g for g in og if "met" in g]
        n_geom = len(c["features"].get("geometry_violations") or [])
        rows.append({"cand_id": c["cand_id"], "order": c["order"], "n_edits": c["n_edits"], "per_person": per, "F": round(F, 9),
                     "M": round(M, 9), "total": round(F + M, st["tie_round"]), "op_goals": og,
                     "op_unmet": sum(1 for g in counted if not g["met"]), "geom": n_geom})
    rows.sort(key=lambda r: (r["geom"] > 0, r["op_unmet"], r["total"], r["n_edits"], r["order"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    if not rows:
        return {"rows": [], "chosen": None, "ties": [], "by_id": {}, "rank": {}, "persons": persons, "failure": "no_candidates"}
    b = rows[0]
    ties = [r["cand_id"] for r in rows if r["geom"] == b["geom"] and r["op_unmet"] == b["op_unmet"] and r["total"] == b["total"]]
    return {"rows": rows, "chosen": b["cand_id"], "ties": ties, "by_id": {r["cand_id"]: r for r in rows},
            "rank": {r["cand_id"]: r["rank"] for r in rows}, "persons": persons, "settings": {k: v for k, v in st.items() if k != "aggregation"}
            | {"aggregation": agg}}


def simultaneous_status(result, simultaneous_ids, error=None):
    """選択処理の完了後に、実際の選択IDと同時成立候補集合を照合する（12/14 追加確認の a_candidates は選択前に判定していた）。"""
    if error is not None:
        return {"status": "selection_failed", "reason": str(error), "chosen": None, "in_tie_set": None}
    if result is None or result.get("chosen") is None:
        return {"status": "unevaluable", "reason": (result or {}).get("failure", "no_result"), "chosen": None, "in_tie_set": None}
    sim = set(simultaneous_ids)
    ch = result["chosen"]
    if not sim:
        st = "no_simultaneous_candidate"
    elif ch in sim:
        st = "simultaneous_chosen"
    else:
        st = "simultaneous_exists_not_chosen"
    return {"status": st, "chosen": ch, "chosen_is_simultaneous": ch in sim, "in_tie_set": bool(sim & set(result["ties"])),
            "simultaneous_in_ties": sorted(sim & set(result["ties"])), "n_simultaneous": len(sim)}
