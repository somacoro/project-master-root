"""項目の重みと、再要求の補正（pw-weights-v29、開発版・未採用）。

b … 明示の比較・今回の優先だけによる既存の更新（posterior13。格子 0.1・Luce β=1）の結果。毎回、有効な証拠から計算し直す
w … b(1+λr)/Σ b(1+λr)。r は、有効な再要求の根拠が 1 件以上ある親項目で 1。比較の学習件数には含めない。ベイズの事後ではない
有効な比較 i>j があり b_i>b_j の時、補正した z=b(1+λr) で z_j≥z_i になるなら、当巡の j の補正だけを外す。必要な範囲で繰り返し、最後に正規化する。
元から比較どおりでない（b_i≤b_j）組には original_conflict の印だけを付ける（補正で直さない）。
"""
from ..consensus_w13.weights13 import posterior13

LAMBDA29 = 0.25


def base_weights(items, comparisons, settings):
    p = posterior13(sorted(items), comparisons, settings)
    return {"b": dict(p["expected"]), "status": p["status"], "K": len(items), "n_hypotheses": (p.get("budget") or {}).get("grid_hypotheses"), "applied": p["applied"], "set_aside": p["set_aside"]}


def adjust(b, r, comparisons, lam):
    """戻り値: {w, z, r_used, dropped: [{item, because}], original_conflict: [...]}。"""
    on = {k: bool(r.get(k)) for k in b}
    dropped, orig = [], []
    pairs = [(c["preferred"], c["over"], c.get("ev_id")) for c in comparisons if c["preferred"] in b and c["over"] in b]
    for i, j, e in pairs:
        if b[i] <= b[j] + 1e-12:
            orig.append({"preferred": i, "over": j, "ev_id": e, "kind": "equal" if abs(b[i] - b[j]) <= 1e-12 else "contradicted_before_adjustment"})
    while True:
        z = {k: b[k] * (1.0 + (lam if on[k] else 0.0)) for k in b}
        bad = [(i, j, e) for i, j, e in pairs if on[j] and b[i] > b[j] + 1e-12 and z[j] >= z[i] - 1e-12]
        if not bad:
            break
        for i, j, e in bad:
            if on[j]:
                on[j] = False
                dropped.append({"item": j, "because": {"preferred": i, "over": j, "ev_id": e}})
    t = sum(z.values())
    same = not any(on.values()) or lam == 0                                  # 補正がない時は b をそのまま使う（v28 と同じ桁。10 桁の丸めの和で割り直さない）
    return {"w": dict(b) if same else {k: v / t for k, v in z.items()}, "z": z, "r_used": {k: int(v) for k, v in on.items()}, "dropped": dropped, "original_conflict": orig, "lambda": lam}
