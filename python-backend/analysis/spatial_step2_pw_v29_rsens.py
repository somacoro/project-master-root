"""pw-dev-v29 の補足: 再要求補正の有無 r を差し替えた時に、保存済みの採点表で第 1 位が変わるか（評価側だけ。送信しない。支援側へ戻さない）。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_rsens.py <実行の保存先> <対話> <差し替えの指定.json>
指定: {"<案>": {"<名前>": {"<人>": {"<親項目>": 0/1}}}}。必ず「記録どおり」と「補正なし」も計算し、記録と一致することを先に確かめる。
計算は選択の本体を呼ばず、式から書き直したもの（U=Σw·s、w∝b(1+0.25r)、F=平均不満＋smoothmax τ=0.05、M=1e-4×編集数、小数 9 桁）。1 案ずつの差し替えで、変わった後の対話の続きは分からない。
出力は M.eval_dir（この作業の保存先の evaluator_only/eval29/<実行 ID>/）の rsens_<対話>.json。
"""
import json
import os
import sys
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import numpy as np  # noqa: E402
import spatial_step2_pw_v29_lib as M  # noqa: E402
import spatial_step2_pw_v29_sim as SM  # noqa: E402
from plaza_backend.consensus_w29 import match29 as MT  # noqa: E402

LAM, TAU = 0.25, 0.05


def weights(b, r):
    w = {p: b[p] * (1 + LAM * r.get(p, 0)) for p in b}
    t = sum(w.values())
    return {p: v / t for p, v in w.items()}


def total(a, P, w):
    D = np.array([1 - sum(w[q][p] * a[f"s:{q}|{p}"] for p in w[q]) for q in P])
    m = D.max(0)
    return np.round(D.mean(0) + m + TAU * np.log(np.exp((D - m) / TAU).sum(0)) + 1e-4 * a["n_edits"], 9), 1 - D


def main(run_dir, d, spec):
    run_dir, spec = Path(run_dir), json.loads(Path(spec).read_text(encoding="utf-8"))
    st, out = SM.state_of(run_dir, d, "B"), {"at": M.now(), "dialogue": d, "note": __doc__.split("\n")[4], "rows": []}
    for p in st["proposals"]:
        k = p["proposal_id"]
        v = st["support_trace"][k]["selection29"]["B"]
        if v["chosen"] is None or v["hards"] or v["named_conditions"]:
            out["rows"].append({"proposal_id": k, "skipped": "選択なし、または明示必須・名指し操作がある"})
            continue
        a, m = MT.load29(run_dir, d, "B", k)
        P = [q for q in ("X", "Y") if f"U:{q}" in a]
        b, r = {q: v["persons"][q]["b"] for q in P}, {q: v["persons"][q]["r"] for q in P}
        ok, i = a["geom"] == 0, m["cand_id"].index(v["chosen"])
        cases = {"記録どおり": r, "補正なし": {q: {} for q in P}}
        for name, ch in (spec.get(k) or {}).items():
            cases[name] = {q: dict(r[q], **(ch.get(q) or {})) for q in P}
        row = {"proposal_id": k, "chosen": v["chosen"], "cases": {}}
        for name, rr in cases.items():
            t, U = total(a, P, {q: weights(b[q], rr[q]) for q in P})
            best = t[ok].min()
            top = np.where(ok & (t == best))[0]
            row["cases"][name] = {"r1": {q: sorted(x for x in rr[q] if rr[q][x]) for q in P}, "chosen_total": float(t[i]), "chosen_is_top": bool(i in top), "n_better_than_chosen": int((ok & (t < t[i])).sum()), "best_total": float(best), "n_top": int(len(top)),
                                  "top": [{"cand_id": m["cand_id"][j], "ops": [o.get("variant") or f"{o['op']}:{o.get('type') or o.get('id')}@{o.get('slot') or ''}" for o in m["ops"][j]], "U": {q: round(float(U[n][j]), 4) for n, q in enumerate(P)}} for j in top[:3]]}
        c0, c1 = row["cases"]["記録どおり"], row["cases"]["補正なし"]
        t0, _ = total(a, P, {q: weights(b[q], r[q]) for q in P})
        row["same_as_record"] = bool(np.allclose(t0[ok], np.round(a["total"][ok], 9), atol=2e-9)) and c0["chosen_is_top"]
        row["no_adjust_same_as_record"] = v["first_without_adjustment"] is None or m["cand_id"].index(v["first_without_adjustment"]) in np.where(ok & (total(a, P, {q: weights(b[q], {}) for q in P})[0] == c1["best_total"]))[0]
        row["no_adjust_same_as_record"] = bool(row["no_adjust_same_as_record"])
        out["rows"].append(row)
    out["ok"] = all(r_.get("skipped") or (r_["same_as_record"] and r_["no_adjust_same_as_record"]) for r_ in out["rows"])
    f = M.eval_dir(run_dir) / f"rsens_{d}.json"
    if f.exists():
        n = 1
        while f.with_suffix(f".rerun{n}.json").exists():
            n += 1
        f = f.with_suffix(f".rerun{n}.json")
    f.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("記録の再現", out["ok"], f.name)
    for r_ in out["rows"]:
        for name, c in (r_.get("cases") or {}).items():
            print(r_["proposal_id"], name, "| 選択案は第1位" if c["chosen_is_top"] else f"| 選択案より上 {c['n_better_than_chosen']} 件", f"同点 {c['n_top']}", c["r1"], "" if c["chosen_is_top"] else c["top"][0])


if __name__ == "__main__":
    a_ = _A[1:]
    if len(a_) != 3:
        raise SystemExit(__doc__)
    main(*a_)
