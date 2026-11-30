"""数理比較の感度分析（既存の rows.csv から、元の集計は変えない）。版: dist-sensitivity-v1（2026-12-01）
利用者設定と配置は交差している（同じ利用者が全配置に、同じ配置が全利用者に出る）。元の事前登録は利用者×配置の束で再標本した。
ここでは (a) 利用者だけで再標本、(b) 配置だけで再標本、(c) 両方を独立に再標本して交差した束を使う（pigeonhole/二元ブートストラップ）、
(d) 利用者を1人ずつ・配置を1つずつ除いたときの差の最小・最大、を事前登録と同じ仮説の差について出す。判定は元のまま変えない。
  python analysis/dist_sensitivity.py <run_dir>
"""
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

run = Path(sys.argv[1])
rows = [r for r in csv.DictReader(open(run / "rows.csv", encoding="utf-8-sig")) if r["form"] == "replay" and r["status"] == "ok"]
num = lambda x: float(x) if x not in ("", None) else None
by = {(r["sequence"], r["step"], r["condition"]): r for r in rows}
told = lambda r: r["track"] in ("stated", "asked")
SEL = {"H1 S−F 受容率（適切・伝わった）": ("distance_S", "distance_F", "in_interval", lambda r: told(r) and (r["family"] == "A" or (r["family"] == "B" and r["step"] == "delegate_task1") or r["family"] == "D")),
       "H1補助 S−V' 受容率": ("distance_S", "gaussian_scoped", "in_interval", lambda r: told(r) and (r["family"] == "A" or (r["family"] == "B" and r["step"] == "delegate_task1") or r["family"] == "D")),
       "H2a S−P 受容率（不適切）": ("distance_S", "distance_P", "in_interval", lambda r: (r["family"] == "B" and r["step"] == "delegate_task2") or r["family"] in ("C", "D")),
       "H2b S−P 受容率（適切・伝わった）": ("distance_S", "distance_P", "in_interval", lambda r: told(r) and (r["family"] == "A" or (r["family"] == "B" and r["step"] == "delegate_task1"))),
       "silent S−P 受容率": ("distance_S", "distance_P", "in_interval", lambda r: r["track"] == "silent" and r["family"] in ("A", "B", "C")),
       "H3 S−R 受容率（続き）": ("distance_S", "distance_R", "in_interval", lambda r: r["step"] == "continuation")}


def diffs(a, b, m, sel):
    out = []
    for (sq, st, c), r in by.items():
        if c == a and sel(r) and (sq, st, b) in by:
            out.append((r["layout"], r["profile"], num(r[m]) - num(by[(sq, st, b)][m])))
    return out


def boot(d, mode, B=2000, seed=0):
    cells = defaultdict(list)
    for lay, pro, v in d:
        cells[(lay, pro)].append(v)
    lays, pros = sorted({k[0] for k in cells}), sorted({k[1] for k in cells})
    rng, ms = random.Random(seed), []
    for _ in range(B):
        L = [lays[rng.randrange(len(lays))] for _ in lays] if mode in ("layout", "crossed") else lays
        P = [pros[rng.randrange(len(pros))] for _ in pros] if mode in ("profile", "crossed") else pros
        if mode == "cell":
            ks = list(cells)
            vals = [x for _ in ks for x in cells[ks[rng.randrange(len(ks))]]]
        else:
            vals = [x for l in L for p in P for x in cells.get((l, p), [])]
        if vals:
            ms.append(sum(vals) / len(vals))
    ms.sort()
    return [round(ms[int(0.025 * len(ms))], 4), round(ms[int(0.975 * len(ms)) - 1], 4)]


res = []
for name, (a, b, m, sel) in SEL.items():
    d = diffs(a, b, m, sel)
    if not d:
        continue
    mean = sum(x[2] for x in d) / len(d)
    loo_p = [sum(x[2] for x in d if x[1] != p) / max(1, sum(1 for x in d if x[1] != p)) for p in sorted({x[1] for x in d})]
    loo_l = [sum(x[2] for x in d if x[0] != l) / max(1, sum(1 for x in d if x[0] != l)) for l in sorted({x[0] for x in d})]
    res.append({"comparison": name, "n": len(d), "mean_diff": round(mean, 4), "ci_cell_prereg": boot(d, "cell"), "ci_profile_only": boot(d, "profile"),
                "ci_layout_only": boot(d, "layout"), "ci_crossed": boot(d, "crossed"),
                "leave_one_profile_out_min_max": [round(min(loo_p), 4), round(max(loo_p), 4)],
                "leave_one_layout_out_min_max": [round(min(loo_l), 4), round(max(loo_l), 4)],
                "per_profile_mean_min_max": [round(min(v), 4), round(max(v), 4)] if (v := [sum(x[2] for x in d if x[1] == p) / sum(1 for x in d if x[1] == p) for p in sorted({x[1] for x in d})]) else None})
out = run / "report_sensitivity_v1"
out.mkdir()
(out / "sensitivity.json").write_text(json.dumps({"version": "dist-sensitivity-v1", "note": "元の事前登録の判定（report/）は変えない。区間の計算方法だけを変えた感度分析", "rows": res},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")
for r in res:
    print(r)
