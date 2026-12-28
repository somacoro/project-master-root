"""比較（ベイズ更新）と再要求補正の有無だけを替えた 4 条件の選び直し（pw-compare-v31、開発版・未採用）。保存した対話の事後の分析だけに使い、実対話の選択には使わない。

  A … 比較なし・補正なし（同じ重みの計算に、比較を 1 件も渡さない）   B … 比較あり・補正なし   A+R … 比較なし・補正あり   B+R … 比較あり・補正あり（実対話の条件）
比較の有無は、重みの計算に渡す比較の一覧だけで切り替える。候補・評価の項目・満足度・幾何・明示必須・名指しの操作・集約・編集数・丸め・同点の順は、受け取った 1 組の引数をそのまま使う。
条件付きの譲歩による評価の緩和（relief_if）は評価の項目の側にあるので、4 条件で同じ。再要求の根拠 r も同じ。補正の除外（dropped）は条件ごとに計算し直し、比較のない条件に転用しない。
"""
import numpy as np

from ..consensus_w29 import select29 as SL

CONDITIONS = {"A": (False, False), "B": (True, False), "A+R": (False, True), "B+R": (True, True)}
ACTUAL = "B+R"
PAIRS = (("A", "B", "ベイズ更新（補正なし）"), ("A+R", "B+R", "ベイズ更新（補正あり。補正の除外の影響を含む）"), ("B", "B+R", "再要求の補正（比較あり）"), ("A", "A+R", "再要求の補正（比較なし）"))
EPS_W = 1e-9


def four31(kw, r, stage, lam, off=()):
    """kw: choose29 が score29 に渡した引数（persons・criteria・hards・comparisons・src・geom・n_edits・tie_rank・named_unmet・wset）。off: 比較を外す人（事後の確認用）。"""
    out = {}
    for name, (use_cmp, use_r) in CONDITIONS.items():
        comps = {p: (list(kw["comparisons"].get(p) or []) if use_cmp and p not in off else []) for p in kw["persons"]}
        rr = {p: (dict(r.get(p) or {}) if use_r else {}) for p in kw["persons"]}
        out[name] = SL.score29(**dict(kw, comparisons=comps, r=rr, stage=stage, lam=lam if use_r else 0.0))
    return out


def weight_view31(res, comparisons, r):
    """人ごとの重みの記録。r_original は元の再要求の根拠（4 条件で同じ）、r_used は実際に使った補正（補正なしの条件と、除外された項目は 0）。"""
    out = {}
    for p in res["persons"]:
        w = res["per"][p]["weights"]
        out[p] = {"K": w["K"], "grid_hypotheses": w["n_hypotheses"], "status": w["status"], "b": w["b"], "w": w["w"], "r_original": {k: int(bool((r.get(p) or {}).get(k))) for k in w["b"]}, "r_used": w["r_used"], "dropped": w["dropped"], "original_conflict": w["original_conflict"],
                  "comparisons": [dict(c, use="applied" if c["ev_id"] in w["applied"] else "held", why=None if c["ev_id"] in w["applied"] else ("no_hypothesis" if w["status"] == "no_hypothesis" else "評価の項目にない: " + "・".join(c[k] for k in ("preferred", "over") if c[k] not in w["b"]))) for c in comparisons.get(p) or []]}
    return out


def weight_diff31(a, b, key):
    """b − a。項目ごとの差と最大の絶対差。a・b は weight_view31 の戻り値。"""
    out = {}
    for p in a:
        d = {k: round(b[p][key][k] - a[p][key][k], 10) for k in a[p][key]}
        out[p] = {"diff": d, "max_abs": max([abs(x) for x in d.values()] or [0.0])}
    return out


def choice31(res, ids):
    i = res["chosen"]
    j = int(res["order"][1]) if len(res["order"]) > 1 else None
    f = res["first_by_key"]
    return {"status": res["status"], "chosen": None if i is None else ids[i], "index": i, "total": None if f is None else float(res["total"][f]), "margin_to_second": None if f is None or j is None else round(float(res["total"][j] - res["total"][f]), 9), "n_same_total_as_first": 0 if f is None else int((res["total"] == res["total"][f]).sum())}


def compare31(kw, r, stage, lam, ids, off=()):
    """1 回の選択の 4 条件。戻り値: (結果の辞書 {条件: score29 の戻り値}, 記録)。適用の有無・重みの数値差・選択差を別々に持つ。"""
    res = four31(kw, r, stage, lam, off)
    used = {c: {p: (list(kw["comparisons"].get(p) or []) if CONDITIONS[c][0] and p not in off else []) for p in kw["persons"]} for c in CONDITIONS}
    W = {c: weight_view31(res[c], used[c], r) for c in CONDITIONS}
    C = {c: choice31(res[c], ids) for c in CONDITIONS}
    diffs = []
    for a, b, what in PAIRS:
        db, dw = weight_diff31(W[a], W[b], "b"), weight_diff31(W[a], W[b], "w")
        diffs.append({"from": a, "to": b, "what": what, "b": db, "w": dw, "b_changed": any(x["max_abs"] > EPS_W for x in db.values()), "w_changed": any(x["max_abs"] > EPS_W for x in dw.values()),
                      "n_total_changed": int((res[a]["total"] != res[b]["total"]).sum()), "n_rank_changed": int((res[a]["rank"] != res[b]["rank"]).sum()), "first_changed": C[a]["chosen"] != C[b]["chosen"], "rank_of_from_first_in_to": None if C[a]["index"] is None else int(res[b]["rank"][C[a]["index"]])})
    n_app = sum(1 for p in W[ACTUAL].values() for c in p["comparisons"] if c["use"] == "applied")
    return res, {"off": list(off), "weights": W, "choice": C, "diffs": diffs, "n_comparisons_passed": sum(len(v) for v in used[ACTUAL].values()), "n_comparisons_applied": n_app,
                 "conditions_kept": {"n_hards": len(kw["hards"]), "n_geometry_violations": int((np.asarray(kw["geom"]) > 0).sum()), "named_unmet_max": 0 if kw.get("named_unmet") is None else int(np.max(kw["named_unmet"], initial=0)), "n_relief_if": sum(1 for p in kw["persons"] for c in kw["criteria"][p] if c.get("relief_if")), "n_relief_all": sum(1 for p in kw["persons"] for c in kw["criteria"][p] if c.get("relief_all"))}}
