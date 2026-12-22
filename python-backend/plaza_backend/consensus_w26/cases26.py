"""代表例の候補の比較・原因の区別・重みの格子（pw-cases-v26、分析側だけ）。支援の採点の式・順序は変えない。

保存した採点の行（全候補）から、基準案・対象の希望を改善できる最上位の候補・実際の選択案を取り出し、prereg_v26 の cause_procedure の順に原因を決める。
重みの格子は、保存した満足度に、人工の重みを掛けて同じ順序の規則で選び直す診断。その人物の優先関係ではない。
"""
import itertools
import math

import numpy as np

CAUSES = {"record_missing": "解釈・記録の欠落（棄却・保留・場所の脱落）", "not_in_utility": "効用にも下限にも含まれない", "no_candidate": "改善できる候補がない", "reflected": "選択案で反映された", "unmet_priority": "未達数最小の候補に絞ると、改善候補が残らない",
          "measure_blind": "支援側の測定量が、改善を捉えない", "own_tradeoff": "本人のほかの希望との交換", "others_aggregation": "他者の希望との競合・人物間集約", "edit_or_tie": "編集量・同順位の規則", "undetermined": "原因未確定"}


def smoothmax(v, tau):
    m = max(v)
    return m + tau * math.log(sum(math.exp((x - m) / tau) for x in v))


def loss(Ds, agg):
    return agg["mean_weight"] * (sum(Ds) / len(Ds)) + agg["max_weight"] * smoothmax(Ds, agg["softmax_tau"])


def plan_of(r, extra=None):
    """1 候補の、比較に使う欄。"""
    return dict({"cand_id": r["cand_id"], "rank": r["rank"], "geom": r["geom"], "ops": r["ops"], "n_edits": r["n_edits"], "unmet": r["unmet"], "unmet_levels": [list(x[:6]) for x in r["levels"] if x[6] is False], "F": r["F"], "M": r["M"], "total": r["total"],
                 "persons": {p: {"U": round(y["U"], 6), "D": round(y["D"], 6), "items": {i: {"w": round(y["w"].get(i, 0.0), 4), "s": round(y["s"][i], 4), "values": [[k.split(":", 1)[1], v, round(s, 4)] for k, v, s in y["detail"].get(i, [])]} for i in y["s"]}} for p, y in r["pp"].items()}}, **(extra or {}))


def causes(rows, chosen, improves, record, person, base, edit_step=1e-4):
    """rows: 現行の順の全候補。improves: 改善条件を満たすか（行 → 真偽）。record: {"state", "keys": 効用のキー [(項目, 範囲の値の名前)]}。戻り値: (最上位の改善候補, 件数, 原因の一覧, 詳しい記録)。"""
    imp = [r for r in rows if r["geom"] == 0 and improves(r)]
    lay = min(r["unmet"] for r in rows if r["geom"] == 0)
    in_lay = [r for r in imp if r["unmet"] == lay]
    n = {"candidates": len(rows), "valid": sum(1 for r in rows if r["geom"] == 0), "improving": len(imp), "min_unmet": lay, "in_min_layer": sum(1 for r in rows if r["geom"] == 0 and r["unmet"] == lay), "improving_in_min_layer": len(in_lay)}
    out, d = [], {}
    if record["state"] in ("rejected", "held", "not_evaluated") or record.get("place_lost"):
        out.append("record_missing")
    if not record.get("in_utility") and not record.get("as_floor"):
        out.append("not_in_utility")
    if not imp:
        return None, n, out + ["no_candidate"], d
    best = imp[0]
    if improves(chosen):
        return best, n, out + ["reflected"], d
    if not in_lay:
        out.append("unmet_priority")
        d["levels_lost_by_best"] = [list(x[:6]) for x, y in zip(best["levels"], chosen["levels"]) if x[6] is False and y[6] is True]
        d["levels_gained_by_best"] = [list(x[:6]) for x, y in zip(best["levels"], chosen["levels"]) if x[6] is True and y[6] is False]
    cmp_ = in_lay[0] if in_lay else best
    val = lambda r: {k: v for i, z in r["pp"].get(person, {}).get("detail", {}).items() for k, v, _ in z if any(k.split(":", 1)[1].startswith(x) for x in record["keys"])}  # noqa: E731
    vb, vi = val(base), val(cmp_)
    d.update(target_value={"base": vb, "improving": vi, "chosen": val(chosen)}, U={p: {"improving": round(cmp_["pp"][p]["U"], 6), "chosen": round(chosen["pp"][p]["U"], 6)} for p in chosen["pp"]}, total={"improving": cmp_["total"], "chosen": chosen["total"]}, compared=cmp_["cand_id"])
    vc = d["target_value"]["chosen"]
    d["blind_to"] = (["基準案"] if vb and all(abs(vi.get(k, vb[k]) - vb[k]) < 1e-9 for k in vb) else []) + (["選択案"] if vc and all(abs(vi.get(k, vc[k]) - vc[k]) < 1e-9 for k in vc) else [])
    if d["blind_to"]:
        out.append("measure_blind")
    d["contribution"] = {p: {i: round(chosen["pp"][p]["w"].get(i, 0.0) * (chosen["pp"][p]["s"][i] - cmp_["pp"][p]["s"][i]), 6) for i in chosen["pp"][p]["s"]} for p in chosen["pp"]}      # 正なら、選択案の方がその項目で得をしている
    ui, uc = cmp_["pp"].get(person, {}).get("U"), chosen["pp"].get(person, {}).get("U")
    if ui is not None:
        if ui < uc - 1e-9:
            out.append("own_tradeoff")
        elif cmp_["F"] > chosen["F"] + 1e-9 and len(chosen["pp"]) > 1:
            out.append("others_aggregation")
        if in_lay and abs(cmp_["F"] - chosen["F"]) <= edit_step * max(1, abs(cmp_["n_edits"] - chosen["n_edits"])) + 1e-9:
            out.append("edit_or_tie")
    return best, n, out or ["undetermined"], d


# ------------------------------------------------------------------------------------ 重みの格子
def grid(k, step):
    """合計 1・刻み step の重みの全ての組。"""
    m = round(1 / step)
    return [tuple(x / m for x in c) for c in itertools.product(range(m + 1), repeat=k) if sum(c) == m] if k > 1 else [(1.0,)]


def weight_room(rows, person, agg, tie_round, layer=True, rescale=False):
    """対象の人物の重みだけを格子で動かした時に、選ばれる候補。ほかの人物は現在の重みのまま。戻り値: 選択の種類・満足度の組の種類など。"""
    v = [r for r in rows if r["geom"] == 0]
    ps = list(v[0]["pp"])
    items = sorted(v[0]["pp"][person]["s"])
    if not items:
        return None
    S = np.array([[r["pp"][person]["s"][i] for i in items] for r in v])
    span = S.max(0) - S.min(0)
    lay = min(r["unmet"] for r in v)
    L = np.array([r["unmet"] == lay for r in v])
    span_lay = S[L].max(0) - S[L].min(0)
    S2 = (S - S.min(0)) / np.where(span > 0, span, 1.0) if rescale else S
    oth = [np.array([r["pp"][p]["D"] for r in v]) for p in ps if p != person]
    M_ = np.array([r["M"] for r in v])
    un = np.array([r["unmet"] for r in v], float) if layer else np.zeros(len(v))
    ed = np.array([r["n_edits"] for r in v], float)
    tie = np.array([r["tie_rank"] for r in v], float)
    w0 = [v[0]["pp"][person]["w"].get(i, 0.0) for i in items]
    tau = agg["softmax_tau"]

    def pick(w):
        D = 1.0 - S2 @ np.array(w)
        Ds = np.stack([D] + oth)
        m = Ds.max(0)
        F = agg["mean_weight"] * Ds.mean(0) + agg["max_weight"] * (m + tau * np.log(np.exp((Ds - m) / tau).sum(0)))
        tot = np.round(np.round(F, 9) + M_, tie_round)
        # 辞書式の順序（未達数 → 損失＋罰則 → 編集数 → 同順位の規則）
        k = np.flatnonzero(un == un.min())
        k = k[tot[k] == tot[k].min()]
        k = k[ed[k] == ed[k].min()]
        return int(k[np.argmin(tie[k])])
    cur = pick(w0)
    step = 0.1 if len(items) <= 5 else 0.2
    got = {}
    for w in grid(len(items), step):
        i = pick(w)
        got.setdefault(i, []).append(w)
    sat = {tuple(np.round(S[i], 6)) for i in got}
    return {"items": items, "n_weights": sum(len(x) for x in got.values()), "step": step, "current": {"weights": w0, "cand_id": v[cur]["cand_id"]}, "n_choices": len(got), "n_satisfaction_vectors": len(sat), "share_same_as_current": round(len(got.get(cur, [])) / sum(len(x) for x in got.values()), 4),
            "choices": sorted(({"cand_id": v[i]["cand_id"], "n_weights": len(x), "s": {a: round(float(b), 4) for a, b in zip(items, S[i])}, "unmet": int(v[i]["unmet"]), "ops": v[i]["ops"]} for i, x in got.items()), key=lambda z: -z["n_weights"])[:8],
            "s_range_all": {a: round(float(b), 4) for a, b in zip(items, span)}, "s_range_min_layer": {a: round(float(b), 4) for a, b in zip(items, span_lay)}, "n_min_layer": int(L.sum())}


def tradeoff(rows, person):
    """未達数最小の候補の中で、対象の人物の項目どうしに交換関係（一方を上げると、もう一方の最大に届かない組）があるか。"""
    v = [r for r in rows if r["geom"] == 0]
    lay = min(r["unmet"] for r in v)
    v = [r for r in v if r["unmet"] == lay]
    items = sorted(v[0]["pp"][person]["s"])
    S = np.array([[r["pp"][person]["s"][i] for i in items] for r in v]) if items else np.zeros((len(v), 0))
    out = []
    for a, b in itertools.combinations(range(len(items)), 2):
        ma, mb = S[:, a].max(), S[:, b].max()
        both = bool(((S[:, a] >= ma - 1e-9) & (S[:, b] >= mb - 1e-9)).any())
        var = S[:, a].max() - S[:, a].min() > 1e-9 and S[:, b].max() - S[:, b].min() > 1e-9
        out.append({"pair": [items[a], items[b]], "both_max_reachable": both, "both_vary": bool(var), "tradeoff": bool(var and not both)})
    best_all = bool(items) and bool((S >= S.max(0) - 1e-9).all(1).any())
    return {"n_layer": len(v), "pairs": out, "one_candidate_is_best_for_all_items": best_all}
