"""重み仮説の列挙の効率化と、計算量の事前確認（pw-weights13、開発版・未採用）。仮説の集合・値・尤度・事後分布の式は consensus_w.weights と同じ。

  grid_hypotheses_fast … 正の 0.1 刻みの格子（各成分 ≥ step、和 1）を、旧版（itertools.product で 9^(K−1) 回まわして和の条件で捨てる）と同じ辞書式の順に直接生成する。
                         件数は C(n−1, K−1)（n＝1/step＝10）。K=10 は等重み 1 仮説、K≥11 は 0 仮説（旧版と同じ。集合を変えていない）
  rank_weights_fast    … 順位重み E（records3.rank_weights）を、全ての並び（K!）を回さずに、部分集合の動的計画（K·2^K の状態）で線形拡大を数えて求める。
                         比較と整合する並びがない時は等重み（旧版と同じ）。丸めは旧版と同じ 10 桁
  budget(K)            … 希望の追加・採点の前に記録する計算量（格子の仮説数・旧版の列挙回数・E の並びの数・動的計画の状態数）と、適用不能（仮説 0）の判定
  posterior13          … consensus_w.weights.posterior と同じ計算（列挙だけ速い版）。仮説が 0 の時は status=no_hypothesis を返し、呼び出し側が記録する
旧版で計算できる条件（格子 K≤8、E K≤8）で旧版の関数と値が一致することを、作業単位 H2-2 と単体テストで確かめる。
"""
import itertools
import math

from ..consensus_w import weights as W
from ..consensus_w.weights import lik_issue_comparison

WEIGHTS13_VERSION = "pw-weights13-v1"
LIMITS = {"grid_max_hypotheses": 100000, "rank_max_dp_states": 2 ** 22, "rank_old_max_perms": 40320}


def n_grid(K, step=0.1):
    n = int(round(1.0 / step))
    if K <= 0:
        return 0
    if K == 1:
        return 1
    return math.comb(n - 1, K - 1) if K <= n else 0


def budget(K, step=0.1):
    n = int(round(1.0 / step))
    return {"K": K, "grid_hypotheses": n_grid(K, step), "old_grid_loops": (n - 1) ** (K - 1) if K >= 2 else K, "rank_permutations": math.factorial(K) if K >= 0 else 0,
            "rank_dp_states": K * (2 ** K) if K >= 1 else 0, "grid_applicable": n_grid(K, step) > 0,
            "note": "K=10 は等重み 1 仮説（比較は効かない）、K≥11 は 0 仮説（格子のベイズ更新は適用不能）" if K >= 10 else None}


def grid_hypotheses_fast(items, step=0.1):
    """旧版 grid_hypotheses と同じ仮説の列（順も同じ）。"""
    K = len(items)
    if K == 0:
        return []
    if K == 1:
        return [{items[0]: 1.0}]
    n = int(round(1.0 / step))
    if K > n:
        return []
    out = []

    def rec(prefix, remaining_slots, used):
        if remaining_slots == 0:
            last = n - used
            if last >= 1:
                ws = prefix + [last]
                out.append({it: round(w / n, 10) for it, w in zip(items, ws)})
            return
        # 残りの成分（この後の remaining_slots−1 個と最後の 1 個）が各 1 以上になる範囲だけ回す。旧版の product と同じ昇順
        hi = min(n - 1, n - used - remaining_slots)
        for v in range(1, hi + 1):
            rec(prefix + [v], remaining_slots - 1, used + v)
    rec([], K - 1, 0)
    return out


def hypotheses13(items, settings):
    items = sorted(items)
    if settings["hypothesis_space"] == "rank":
        return W.rank_hypotheses(items)
    return grid_hypotheses_fast(items, settings["grid_step"])


def posterior13(items, comparisons, settings):
    """consensus_w.weights.posterior と同じ戻り値に、status と budget を足す。"""
    items = sorted(items)
    b = budget(len(items), settings.get("grid_step", 0.1))
    H = hypotheses13(items, settings)
    if not H:
        return {"items": [], "H": [], "prior": [], "post": [], "expected": {}, "applied": [], "set_aside": [c["ev_id"] for c in comparisons], "likelihood": {},
                "status": "no_items" if not items else "no_hypothesis", "requested_items": items, "budget": b}
    prior = [1.0 / len(H)] * len(H)
    q = list(prior)
    applied, aside, liks = [], [], {}
    for c in comparisons:
        if c["preferred"] in items and c["over"] in items:
            L = [lik_issue_comparison(h, c["preferred"], c["over"], settings["luce_beta"]) for h in H]
            liks[c["ev_id"]] = L
            q = [a * bb for a, bb in zip(q, L)]
            z = sum(q)
            q = [a / z for a in q]
            applied.append(c["ev_id"])
        else:
            aside.append(c["ev_id"])
    exp = {it: sum(qq * h[it] for qq, h in zip(q, H)) for it in items}
    return {"items": items, "H": H, "prior": prior, "post": q, "expected": {k: round(v, 10) for k, v in exp.items()}, "applied": applied, "set_aside": aside, "likelihood": liks,
            "status": "ok" if len(H) > 1 else "single_hypothesis", "budget": b}


def rank_weights_fast(items, comparisons):
    """records3.rank_weights と同じ値（順位 r に (K−r+1)/Σ を当て、比較と整合する並びで平均。並びがなければ等重み）。"""
    items = sorted(items)
    K = len(items)
    if K == 0:
        return {}
    idx = {it: i for i, it in enumerate(items)}
    rel = [(idx[c["preferred"]], idx[c["over"]]) for c in comparisons if c["preferred"] in idx and c["over"] in idx]
    pred = [0] * K                                     # pred[b]: b より前に置く必要がある項目の集合（ビット）
    for a, b in rel:
        pred[b] |= 1 << a
    full = (1 << K) - 1
    f = [0] * (1 << K)                                 # f[S]: S を先頭に並べる並べ方の数
    f[0] = 1
    for S in range(1 << K):
        if not f[S]:
            continue
        for i in range(K):
            if not (S >> i) & 1 and (pred[i] & S) == pred[i]:
                f[S | (1 << i)] += f[S]
    g = [0] * (1 << K)                                 # g[S]: S を並べた後、残りを並べる並べ方の数
    g[full] = 1
    for S in range(full, -1, -1):
        if S == full:
            continue
        tot = 0
        for i in range(K):
            if not (S >> i) & 1 and (pred[i] & S) == pred[i]:
                tot += g[S | (1 << i)]
        g[S] = tot
    n = f[full]
    if n == 0:
        return W.equal_weights(items)
    tot_w = K * (K + 1) / 2.0
    acc = [0] * K                                      # Σ_{整合する並び} (K − pos)
    for S in range(1 << K):
        if not f[S]:
            continue
        pos = bin(S).count("1")
        for i in range(K):
            if not (S >> i) & 1 and (pred[i] & S) == pred[i]:
                acc[i] += f[S] * g[S | (1 << i)] * (K - pos)
    return {it: round(acc[i] / tot_w / n, 10) for it, i in idx.items()}


def rank_status(K):
    return {"K": K, "dp_states": K * (2 ** K), "old_permutations": math.factorial(K), "old_feasible": math.factorial(K) <= LIMITS["rank_old_max_perms"], "dp_feasible": K * (2 ** K) <= LIMITS["rank_max_dp_states"]}
