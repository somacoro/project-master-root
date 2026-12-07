"""一対一対応の割当（assign-hungarian-v1）。

旧評価器 spatial/evaluate.py の match() は、同種で交換可能な物体の対応を全順列で求める（可動 10 台で 10! = 3,628,800 通り）。
ここでは同じ費用定義（中心距離[m] + 0.01 × yaw 誤差[度]、前面未確定は 180° 周期、樹木は距離のみ）のまま、
長方形の割当問題をハンガリー法（ポテンシャル付き最短増加路、O(n^2 m)）で解く。

規則（旧方式と同じものと、明記したもの）:
- アンカー・名前付き物体（在庫で count==1 かつ ids を持つ）は ID で固定対応し、割当に入れない（旧方式と同じ）。
- 台数が違う場合は少ない側をすべて対応させ、余りを missed（正解側）/ spurious（出力側）とする（旧方式と同じ）。
- 同点（最小費用の対応が複数）: 旧方式は辞書式で最初に見つかった順列、本方式はハンガリー法の探索順で決まる。
  最小費用は一致するが対応が異なり得るため、同点の可能性を「2組の入れ替えで費用が 1e-9 以内で等しい」組として報告する（tie_swaps）。
"""
import math

from ..spatial.evaluate import _pair_cost
from . import ASSIGN_VERSION

INF = float("inf")


def hungarian(cost):
    """cost: n 行 × m 列（n <= m）。戻り値: 行 i に割り当てた列の list（長さ n）と総費用。"""
    n = len(cost)
    if n == 0:
        return [], 0.0
    m = len(cost[0])
    if n > m:
        raise ValueError("hungarian() expects rows <= cols; transpose the problem")
    u = [0.0] * (n + 1)
    v = [0.0] * (m + 1)
    p = [0] * (m + 1)     # p[j]: 列 j に割り当てた行（1 始まり、0 は未割当）
    way = [0] * (m + 1)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [INF] * (m + 1)
        used = [False] * (m + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = INF
            j1 = 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    assign = [-1] * n
    for j in range(1, m + 1):
        if p[j]:
            assign[p[j] - 1] = j - 1
    total = sum(cost[i][assign[i]] for i in range(n))
    return assign, total


def _solve_rect(C):
    """任意の長方形。戻り値: [(row, col)]、総費用。"""
    n = len(C)
    m = len(C[0]) if n else 0
    if n == 0 or m == 0:
        return [], 0.0
    if n <= m:
        a, tot = hungarian(C)
        return [(i, j) for i, j in enumerate(a)], tot
    CT = [[C[i][j] for i in range(n)] for j in range(m)]
    a, tot = hungarian(CT)
    return [(i, j) for j, i in enumerate(a)], tot


def tie_swaps(C, pairs, eps=1e-9):
    """割り当てた2組 (i,j),(k,l) の入れ替え (i,l),(k,j) が同じ費用になる組（同点の可能性）。"""
    out = []
    for a in range(len(pairs)):
        for b in range(a + 1, len(pairs)):
            (i, j), (k, l) = pairs[a], pairs[b]
            if abs((C[i][j] + C[k][l]) - (C[i][l] + C[k][j])) <= eps:
                out.append(((i, j), (k, l)))
    return out


def match_hungarian(truth, pred, spec):
    """spatial.evaluate.match と同じ入出力（＋ assign_version・objective・ties）。"""
    anchors = {a["id"] for a in spec["fixed_anchors"]}
    named = set()
    for inv in spec["movable_inventory"]:
        if inv.get("ids") and inv["count"] == 1:
            named.update(inv["ids"])
    tmap = {o["id"]: o for o in truth}
    pairs, used_t, used_p = [], set(), set()
    for p in pred:
        if p["id"] in anchors or p["id"] in named:
            if p["id"] in tmap:
                pairs.append((tmap[p["id"]], p))
                used_t.add(p["id"])
                used_p.add(p["id"])
    types = sorted({o["type"] for o in truth} | {o["type"] for o in pred})
    objective = 0.0
    ties = []
    for t in types:
        T = [o for o in truth if o["type"] == t and o["id"] not in used_t and o["id"] not in anchors and o["id"] not in named]
        Pp = [o for o in pred if o["type"] == t and o["id"] not in used_p]
        if not T or not Pp:
            continue
        C = [[_pair_cost(ti, pj)[0] for pj in Pp] for ti in T]
        sol, tot = _solve_rect(C)
        objective += tot
        for (i, j), (k, l) in tie_swaps(C, sol):
            ties.append({"type": t, "a": [T[i]["id"], Pp[j]["id"]], "b": [T[k]["id"], Pp[l]["id"]]})
        for i, j in sol:
            pairs.append((T[i], Pp[j]))
            used_t.add(T[i]["id"])
            used_p.add(Pp[j]["id"])
    rows = []
    for t, p in pairs:
        _, d, ye, per = _pair_cost(t, p)
        rows.append({"truth_id": t["id"], "pred_id": p["id"], "type": t["type"], "pos_err_m": round(d, 4),
                     "yaw_err_deg": None if ye is None else round(ye, 3), "yaw_period": per,
                     "is_anchor": t["id"] in anchors})
    return {"pairs": rows, "missed": [o["id"] for o in truth if o["id"] not in used_t],
            "spurious": [o["id"] for o in pred if o["id"] not in used_p],
            "mapping": {r["pred_id"]: r["truth_id"] for r in rows},
            "assign_version": ASSIGN_VERSION, "objective_interchangeable": round(objective, 9), "tie_swaps": ties}


def objective_of(match_result, truth, pred, spec):
    """旧方式の結果からも同じ定義で交換可能物体の総費用を計算する（比較用。アンカー・名前付きは除く）。"""
    named = {a["id"] for a in spec["fixed_anchors"]}
    for inv in spec["movable_inventory"]:
        if inv.get("ids") and inv["count"] == 1:
            named.update(inv["ids"])
    tm = {o["id"]: o for o in truth}
    pm = {o["id"]: o for o in pred}
    tot = 0.0
    for r in match_result["pairs"]:
        if r["truth_id"] in named:
            continue
        t, p = tm[r["truth_id"]], pm[r["pred_id"]]
        tot += _pair_cost(t, p)[0]
    return tot


def assign_cost_matrix_min(C):
    """テスト用: 長方形の費用行列の最小総費用。"""
    return _solve_rect(C)[1]


def isclose(a, b, tol=1e-9):
    return math.isclose(a, b, rel_tol=0.0, abs_tol=tol)
