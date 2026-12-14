"""人物別効用と人物間集計による次案の選択（pw-select-v0、開発版）。

  s_{p,k}(x) = clip((f_k(x) − lo_k)/(hi_k − lo_k), 0, 1)       （f_k: 場面の特徴量。lo・hi は研究者の設定）
  U_p(x)     = Σ_k ŵ_{p,k} s_{p,k}(x)                           （ŵ: A=等重み 1/K、B=事後分布の期待重み）
  D_p(x)     = 1 − U_p(x)
  F(x)       = mean_p D_p(x) + smoothmax_τ(D(x))，smoothmax_τ = τ log Σ_p exp(D_p/τ)，τ = 0.05
               （consensus/compromise.py の PARAMS["aggregation"] と同じ形・同じ値。人物の重みは等しい。変更は相談の後）
  M(x)       = λ_edit × 編集数（λ_edit = 1e-4。変化の小さい案への同点の解消だけ）
  選択の鍵   = (幾何の違反あり, 今回の操作目標の未達の数, round(F+M, 9), 編集数, 候補の順)
今回の操作目標（op_goal）は compromise-v1 の T 項と同じく希望の平均に入れず、満たせる候補があればそれを優先する（A・B 共通）。
"""
import math

from . import SELECT_VERSION
from .scene_w import State, shape_area

SETTINGS = {
    "version": SELECT_VERSION,
    "aggregation": {"mean_weight": 1.0, "max_weight": 1.0, "softmax_tau": 0.05,
                    "source": "consensus/compromise.py PARAMS['aggregation'] (compromise-v1). person weights equal"},
    "lambda_edit": 1e-4,
    "tie_round": 9,
    "op_goal_mode": "lexicographic_first",
    "op_goal_eps": 1e-6,
}


def smoothmax(vals, tau):
    m = max(vals)
    return m + tau * math.log(sum(math.exp((v - m) / tau) for v in vals))


def s_value(f, lo, hi):
    return 0.0 if hi <= lo else float(min(1.0, max(0.0, (f - lo) / (hi - lo))))


class Evaluator:
    """候補の特徴量（範囲つき芝生を含む）と s の計算。候補の配置は保存済みのものを使う。"""

    def __init__(self, scene, norm=None):
        self.scene = scene
        self.norm = norm or scene.normalization()
        self._cache = {}

    def value(self, cand, item, scope=None):
        if item == "lawn_area" and scope:
            k = (cand["cand_id"], tuple(sorted(scope)))
            if k not in self._cache:
                st = State.from_json(cand["state"])
                self._cache[k] = self.scene.features(st, lawn_scope=set(scope))["lawn_area"]
            return self._cache[k]
        return cand["features"][item]

    def norm_for(self, item, scope=None):
        if item == "lawn_area" and scope:
            hi = 0.0
            for r in self.scene.spec["initial"]["regions"]:
                if r["id"] in scope:
                    vs = [shape_area(v) for v in (r.get("variants") or {}).values()] or [shape_area(r["shape"])]
                    hi += max(vs)
            return {"lo": 0.0, "hi": hi}
        return self.norm[item]

    def s(self, cand, item, scope=None):
        n = self.norm_for(item, scope)
        return s_value(self.value(cand, item, scope), n["lo"], n["hi"])


def score(ev, cands, person_models, settings=None, op_goals=None, base=None):
    """person_models: {p: {"weights": {item: w}, "scopes": {item: region_ids or None}}}。人物間集計まで計算して順位を返す。"""
    st = dict(SETTINGS, **(settings or {}))
    agg = st["aggregation"]
    persons = sorted(p for p, m in person_models.items() if m["weights"])
    rows = []
    for c in cands:
        per = {}
        for p in persons:
            m = person_models[p]
            s = {k: ev.s(c, k, (m.get("scopes") or {}).get(k)) for k in m["weights"]}
            U = sum(m["weights"][k] * s[k] for k in s)
            per[p] = {"s": {k: round(v, 6) for k, v in s.items()}, "w": {k: round(v, 6) for k, v in m["weights"].items()},
                      "U": round(U, 9), "D": round(1.0 - U, 9)}
        Ds = [per[p]["D"] for p in persons]
        F = (agg["mean_weight"] * (sum(Ds) / len(Ds)) + agg["max_weight"] * smoothmax(Ds, agg["softmax_tau"])) if Ds else 0.0
        M = st["lambda_edit"] * c["n_edits"]
        og = []
        for g in (op_goals or []):
            scope = g["target"].get("region_ids")
            v_c, v_b = ev.value(c, g["target"]["item"], scope), ev.value(base, g["target"]["item"], scope)
            og.append({"ev_id": g["ev_id"], "item": g["target"]["item"], "value": v_c, "base_value": v_b,
                       "met": v_c > v_b + st["op_goal_eps"]})
        n_geom = len(c["features"].get("geometry_violations") or [])
        rows.append({"cand_id": c["cand_id"], "order": c["order"], "n_edits": c["n_edits"], "per_person": per,
                     "F": round(F, 9), "M": round(M, 9), "total": round(F + M, st["tie_round"]),
                     "op_goals": og, "op_unmet": sum(1 for g in og if not g["met"]), "geom": n_geom})
    rows.sort(key=lambda r: (r["geom"] > 0, r["op_unmet"] if st["op_goal_mode"] == "lexicographic_first" else 0,
                             r["total"], r["n_edits"], r["order"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    best = rows[0]
    ties = [r["cand_id"] for r in rows if r["geom"] == best["geom"] and r["op_unmet"] == best["op_unmet"] and r["total"] == best["total"]]
    return {"rows": rows, "chosen": best["cand_id"], "tied_at_best_total": ties, "persons": persons, "settings": st}
