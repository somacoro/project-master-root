"""人物内の重み仮説・事前分布・尤度・事後分布（pw-weights-v0、開発版）。

式:
  U_p(x | h) = Σ_k w_{p,k}(h) s_{p,k}(x)                     （人物 p の効用。k は p の有効な評価項目、Σ_k w = 1）
  q'_p(h) ∝ q_p(h) L(z_p | h, 公開文脈)                       （小西 式8 の P(h|d,z) ∝ P(h|d)P(z|h) のうち z の部分）
  L(C ≻ D | h) = w_C^β / (w_C^β + w_D^β)                       （小西 表5 の issue comparison、β=1 が原形）
  E_q[U_p(x)] = Σ_k E_q[w_{p,k}] s_{p,k}(x)                    （線形なので期待重みで計算してよい）
具体的な配置案どうしの選択（例: 「AよりBの案がいい」）は論点比較と別に定義する:
  L(x ≻ y | h) = σ(β_c (U(x|h) − U(y|h)))                     （効用差と選択確率のロジット。β_c はシステムの設定。今回の確認例では未使用）
人物間の影響（集計）は select.py。ここは人物内だけ。重要度が不明な項目の既定は「仮説の一様事前分布」（期待重み 1/K）で、
本人の記録には書かない（システムの設定）。1回の発話で真の重みを確定しない（事後分布として保持する）。
"""
import itertools
import math

from . import WEIGHTS_VERSION

DEFAULTS = {
    "version": WEIGHTS_VERSION,
    "hypothesis_space": "grid",        # grid: 単体格子（各成分 ≥ step）/ rank: 小西 式9（順位から w=(n−r+1)/Σ）
    "grid_step": 0.1,
    "prior": "uniform",
    "luce_beta": 1.0,                  # 小西 表5 の原形は 1
    "repeat_policy": "count_once",     # 同じ人・同じ比較・変更の印なしの反復は再度掛けない（発話は独立な標本ではない）
    "contradiction_policy": "keep_both_and_flag",   # 変更の印なしの逆向きの比較は両方を残し、確認を記録する
    "change_policy": "supersede_opposite",          # 変更の印（やっぱり等）つきの逆向きの比較は旧い比較を置き換える
    "reinit_policy": "replay_active_evidence",      # 希望集合が変わったら仮説空間を作り直し、有効な比較を掛け直す
    "layout_choice_beta": 10.0,        # 配置選択の尤度（今回の確認例では未使用）
}
REASONS = {
    "grid": "K 項目の単体上の格子（各成分 ≥ step）。一様事前分布の期待重みは対称性から 1/K で、等重みの条件と一致する",
    "rank": "小西 式9: 順位 r の項目に (n−r+1)/Σ。仮説は順位の全順列。一様事前分布の期待重みは 1/K",
    "luce": "小西 表5 の論点比較の尤度（Luce の選択公理）。β は感度分析のための拡張（β=1 が原形）",
    "repeat": "同じ文の反復は新しい観測ではないとみなし再度掛けない（小西の手法は信号ごとに掛ける。感度分析で count_each も示す）",
    "reinit": "評価項目の集合が変わると仮説空間の次元が変わる。新しい空間で一様事前分布から作り直し、有効な比較を掛け直すことで、"
              "新しい根拠がないときも既存の相対関係（例: 芝生 ≻ 座席）を保つ",
    "unknown_default": "根拠のない項目は事前分布のまま（期待重みは他の根拠のない項目と等しい）。本人の記録には書かない",
}


def grid_hypotheses(items, step=0.1):
    K = len(items)
    if K == 0:
        return []
    if K == 1:
        return [{items[0]: 1.0}]
    n = int(round(1.0 / step))
    out = []
    for parts in itertools.product(range(1, n), repeat=K - 1):
        last = n - sum(parts)
        if last < 1:
            continue
        ws = list(parts) + [last]
        out.append({it: round(w / n, 10) for it, w in zip(items, ws)})
    return out


def rank_hypotheses(items):
    K = len(items)
    if K == 0:
        return []
    tot = sum(K - r + 1 for r in range(1, K + 1))
    seen, out = set(), []
    for perm in itertools.permutations(range(1, K + 1)):
        h = {it: round((K - r + 1) / tot, 10) for it, r in zip(items, perm)}
        key = tuple(h[i] for i in items)
        if key not in seen:
            seen.add(key)
            out.append(h)
    return out


def hypotheses(items, settings):
    items = sorted(items)
    if settings["hypothesis_space"] == "rank":
        return rank_hypotheses(items)
    return grid_hypotheses(items, settings["grid_step"])


def lik_issue_comparison(h, preferred, over, beta=1.0):
    a, b = h[preferred] ** beta, h[over] ** beta
    return a / (a + b)


def lik_layout_choice(h, s_x, s_y, beta_c):
    """具体的な配置 x を y より選んだ観測の尤度（別定義。今回の確認例では未使用）。"""
    du = sum(h[k] * (s_x[k] - s_y[k]) for k in h)
    return 1.0 / (1.0 + math.exp(-beta_c * du))


def posterior(items, comparisons, settings):
    """items: 有効な評価項目、comparisons: 適用する比較 [{ev_id, preferred, over}]。両方の項目が items にある比較だけ掛ける。"""
    items = sorted(items)
    H = hypotheses(items, settings)
    if not H:
        return {"items": [], "H": [], "prior": [], "post": [], "expected": {}, "applied": [], "set_aside": [c["ev_id"] for c in comparisons],
                "likelihood": {}}
    prior = [1.0 / len(H)] * len(H)
    q = list(prior)
    applied, aside, liks = [], [], {}
    for c in comparisons:
        if c["preferred"] in items and c["over"] in items:
            L = [lik_issue_comparison(h, c["preferred"], c["over"], settings["luce_beta"]) for h in H]
            liks[c["ev_id"]] = L
            q = [a * b for a, b in zip(q, L)]
            z = sum(q)
            q = [a / z for a in q]
            applied.append(c["ev_id"])
        else:
            aside.append(c["ev_id"])
    exp = {it: sum(qq * h[it] for qq, h in zip(q, H)) for it in items}
    return {"items": items, "H": H, "prior": prior, "post": q, "expected": {k: round(v, 10) for k, v in exp.items()},
            "applied": applied, "set_aside": aside, "likelihood": liks}


def equal_weights(items):
    return {it: 1.0 / len(items) for it in sorted(items)} if items else {}


def ordinal_feasible(H, relations, strict=True):
    """明示された順序関係（preferred ≻ over）をすべて満たす仮説。矛盾する関係の組があれば空。"""
    out = []
    for h in H:
        ok = True
        for r in relations:
            if r["preferred"] not in h or r["over"] not in h:
                continue
            if (h[r["preferred"]] <= h[r["over"]]) if strict else (h[r["preferred"]] < h[r["over"]]):
                ok = False
                break
        if ok:
            out.append(h)
    return out


def ordinal_decide(H_ord, s_x, s_y, eps=1e-9):
    """順序だけで決まるか: 順序と整合するすべての仮説で効用差の符号が同じなら決まる。"""
    if not H_ord:
        return {"decision": "hold", "why": "no_feasible_hypothesis"}
    ds = [sum(h[k] * (s_x[k] - s_y[k]) for k in h) for h in H_ord]
    if all(d > eps for d in ds):
        return {"decision": "x", "why": "all_consistent_hypotheses_agree", "min": min(ds), "max": max(ds)}
    if all(d < -eps for d in ds):
        return {"decision": "y", "why": "all_consistent_hypotheses_agree", "min": min(ds), "max": max(ds)}
    if all(abs(d) <= eps for d in ds):
        return {"decision": "tie", "why": "zero_difference"}
    return {"decision": "hold", "why": "needs_numeric_weights", "min": min(ds), "max": max(ds)}


def dominance(s_x, s_y, eps=1e-9):
    d = [s_x[k] - s_y[k] for k in s_x]
    if all(v >= -eps for v in d) and any(v > eps for v in d):
        return "x"
    if all(v <= eps for v in d) and any(v < -eps for v in d):
        return "y"
    if all(abs(v) <= eps for v in d):
        return "equal"
    return "tradeoff"
