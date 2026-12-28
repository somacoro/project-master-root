"""v29 の採点と選択（pw-select-v29、開発版・未採用）。候補の配列をまとめて計算する。値は測定した生の物理量だけを使い、満足度から逆算しない。

段階 stage: D1＝既存の尺度のまま維持・部分維持・数量・操作を効用に移す／D2＝標準の満足度の式／D3＝D2 と同じ採点（重みの補正の有無は呼び出し側で決める）
選択の鍵: (幾何違反, [明示必須を全て満たす集合に限る], 名指しの操作の未達数, round(F+M,9), 編集数, 同点の鍵…)。維持・数量・自動の存在下限などの未達数は使わない。
集約 F＝不満の平均＋smoothmax(τ=0.05)、M＝1e-4×編集数、小数 9 桁は v28 と同じ。
"""
import numpy as np

from . import satisfaction29 as SA
from .criteria29 import EPS, limit_of
from .weights29 import LAMBDA29, adjust, base_weights

STAGES = ("D1", "D2", "D3")
SEAT_MODES = ("existence", "gathering")


def satisfy(c, src, stage):
    """1 つの評価の満足度（全候補）。戻り値: (配列か None, 式の名前, 印)。None は評価できない（理由は印）。"""
    t, it, sc, q = c["type"], c["item"], c["scope"], c.get("q")
    if t == "waived":
        return np.ones(src.n), "waived", None
    if t == "op_binary":
        m = src.met(c["op_ev_id"])
        return (None, "op_binary", "達否を判定できない") if m is None or np.isnan(m).any() else (m.astype(float), "met", None)
    n = src.col(it, sc)
    if n is None or np.isnan(n).any():
        return None, t, f"測れない候補がある（{src.n if n is None else int(np.isnan(n).sum())} / {src.n}）"
    N, _ = limit_of(it, src.init_trees)
    H = src.H(it)
    fix = None
    if t in ("increase", "op_increase"):
        mode = src.meaning(c)
        if mode in SEAT_MODES and it in ("seats", "rest_seats"):
            p = src.proxy(it, sc, mode)
            if p is not None:
                return p, f"proxy_{mode}", None
        s, name = (SA.linear(n, H), "linear") if H else (SA.rise(n, N), "n/N")
    elif t in ("target", "sufficiency"):
        s, name = (SA.linear(np.minimum(n, q) if t == "sufficiency" else n, H), "linear") if stage == "D1" and H else (SA.rise(n, q), "min(n/q,1)")
        fix = f"目標 {q} が物理上限 {N} を超える（原値のまま評価し、不足を残す）" if N is not None and q > N else None
    elif t == "maintain":
        s, name = (SA.linear(n, H), "linear") if stage == "D1" and H else (SA.keep(n, c["a"]), "min(n/a,1)")
    elif t == "retain_part":
        s, name = SA.remain(n, c["a"]), "1[n>0]"
    elif t in ("max", "op_upper"):
        s, name = SA.upper(n, q, N), "upper"
    elif t == "exact":
        s, name = SA.exact(n, q, N), "exact"
    elif t in ("less", "op_less"):
        s, name = SA.less(n, N), "1-n/N"
        if s is None and H:
            s, name, fix = SA.less(n, H), "1-n/H", "物理上限が不明なので、既存の尺度の上限 H で評価（N ではない）"
    elif t == "op_target":
        s, name = SA.rise(n, q), "min(n/q,1)"
    elif t == "op_keep":
        s, name = SA.keep(n, q), "min(n/a,1)"
    else:
        raise ValueError(f"評価の種類 {t!r} は定義にない")
    if s is None:
        return None, t, "物理上限が不明か 0、または目標が範囲の外なので、この式で評価できない"
    if c.get("relief_all"):
        s, name = np.ones(src.n), name + "+今回の許容"
    for x in c.get("relief_if") or []:
        ok = src.increased(x["preferred"], c["person"])
        if ok is None:
            fix = (fix or "") + f" 条件付きの許容（{x['ev_id']}）は、条件を測れないので保留"
        else:
            s, name = np.where(ok, 1.0, s), name + "+条件付きの許容"
    return np.asarray(s, dtype=float), name, fix


def rnd(a, nd):
    """v28 と同じ丸め（Python の round。numpy の round は桁をずらして丸めるので、最後の桁が違うことがある）。"""
    return np.array([round(x, nd) for x in np.asarray(a, dtype=float).tolist()])


def smoothmax_rows(D, tau):
    m = D.max(axis=0)
    return m + tau * np.log(sum(np.exp((d - m) / tau) for d in D))


def hard_status(hards, src):
    """明示必須ごとの充足（True／False／None）。None は測定不能で、充足にしない。戻り値: (充足の配列 [必須×候補]（1/0/nan）, 不足の配列)。"""
    M, S = np.full((len(hards), src.n), np.nan), np.full((len(hards), src.n), np.nan)
    for i, h in enumerate(hards):
        v = src.col(h["item"], h["scope"])
        if v is None:
            continue
        lack = np.maximum(0.0, h["value"] - v) if h["bound"] == "min" else (np.maximum(0.0, v - h["value"]) if h["bound"] == "max" else np.where(v > 1e-9, 0.0, 1.0))
        S[i] = lack
        M[i] = np.where(np.isnan(v), np.nan, (lack <= EPS).astype(float))
    return M, S


def score29(persons, criteria, hards, comparisons, r, src, stage, geom, n_edits, tie_rank, named_unmet=None, lam=None, wset=None, tau=0.05, lambda_edit=1e-4, nd=9):
    """criteria: {人: [評価]}、comparisons: {人: [比較]}、r: {人: {親項目: 0/1}}、tie_rank: 編集数の次の同点の鍵の順位。lam を省くと D3 だけ 0.25。"""
    if stage not in STAGES:
        raise ValueError(stage)
    lam = (LAMBDA29 if stage == "D3" else 0.0) if lam is None else lam
    per, held, U = {}, [], []
    use = [p for p in persons]
    for p in use:
        subs = {}
        for c in criteria[p]:
            s, name, fix = satisfy(c, src, stage)
            if s is None:
                held.append({"person": p, "item": c["item"], "scope_key": c["scope_key"], "type": c["type"], "reason": fix, "utterance_id": c["utterance_id"]})
                continue
            subs.setdefault(c["parent"], []).append({"c": c, "s": s, "formula": name, "flag": fix})
        bw = base_weights(sorted(subs), comparisons.get(p) or [], wset)
        ad = adjust(bw["b"], (r or {}).get(p) or {}, comparisons.get(p) or [], lam)
        sp = {k: sum(x["s"] for x in v) / len(v) for k, v in subs.items()}
        u = rnd(sum((ad["w"].get(k, 0.0) * sp[k] for k in sorted(sp)), np.zeros(src.n)), nd)
        per[p] = {"subs": subs, "s": sp, "U": u, "D": rnd(1.0 - u, nd), "weights": dict(bw, w=ad["w"], r=dict((r or {}).get(p) or {}), r_used=ad["r_used"], dropped=ad["dropped"], original_conflict=ad["original_conflict"], lam=lam)}
        U.append(u)
    na = [p for p in use if per[p]["weights"]["status"] == "no_hypothesis"]
    ps = [p for p in use if per[p]["weights"]["K"] > 0]
    D = np.array([per[p]["D"] for p in ps]) if ps else np.zeros((1, src.n))
    F = sum(D) / len(D) + smoothmax_rows(D, tau) if ps else np.zeros(src.n)
    total = rnd(F + lambda_edit * n_edits, nd)
    HM, HS = hard_status(hards, src)
    n_unmet = (HM != 1.0).sum(axis=0) if len(hards) else np.zeros(src.n, dtype=int)
    n_unknown = np.isnan(HM).sum(axis=0) if len(hards) else np.zeros(src.n, dtype=int)
    nm = np.zeros(src.n, dtype=int) if named_unmet is None else np.asarray(named_unmet, dtype=int)
    bad = geom > 0
    order = np.lexsort((tie_rank, n_edits, total, nm, n_unmet > 0, bad))
    rank = np.empty(src.n, dtype=int)
    rank[order] = np.arange(1, src.n + 1)
    ok = (~bad) & (n_unmet == 0)
    status = "ok"
    if na:
        status = "method_not_applicable"
    elif src.n == 0 or bad.all():
        status = "no_valid_candidate"
    elif not ok.any():
        status = "hard_unmeasurable" if ((~bad) & (n_unmet == n_unknown)).any() else "hard_not_satisfiable_in_set"
    out = {"stage": stage, "status": status, "chosen": int(order[0]) if status == "ok" else None, "first_by_key": int(order[0]) if src.n else None, "order": order, "rank": rank, "total": total, "F": rnd(F, nd), "per": per, "held": held,
           "hard_met": HM, "hard_short": HS, "hard_unmet": n_unmet, "named_unmet": nm, "not_applicable_persons": na, "persons": use}
    if status.startswith("hard"):                                                              # 評価側の試算だけ。提示しない
        o2 = np.lexsort((tie_rank, n_edits, total, nm, n_unmet, bad))
        i = int(o2[0])
        out["compromise_estimate"] = {"index": i, "note": "必須を満たさない。試算だけで、提示・合意に使わない", "n_unmet": int(n_unmet[i]), "short": [None if np.isnan(x) else float(x) for x in HS[:, i]]}
    return out


def why_below(res, i, j, geom, n_edits, tie_rank):
    """候補 i が候補 j（選ばれた案）より下になった最初の段。"""
    for name, a in (("geometry", geom > 0), ("hard", res["hard_unmet"] > 0), ("named_op", res["named_unmet"]), ("F_plus_M", res["total"]), ("n_edits", n_edits), ("tie", tie_rank)):
        if a[i] != a[j]:
            return name if a[i] > a[j] else f"{name}:above"
    return "same"
