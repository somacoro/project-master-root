"""数理比較（dist_sim.py）の集計。独立単位は系列（利用者×配置×場面×track）。区間は系列単位のブートストラップ（seed 固定）。
  python analysis/dist_report.py <run_dir>
独立単位は利用者×配置（cluster）。区間はその束のブートストラップ（2000回、seed 0）。
主な表:
  delegate: 任せた最初の案の受容率・区間外距離・誤転用・取りこぼし・候補の被覆・移動量（replay、共通候補集合）
  pairs: 事前登録した対比較（S−F: H1、S−P: H2、S−R: H3 の続き、S−N、S−V'）の差と 95% 区間
  branch: 条件ごとに分岐した対話の、任せた案から受容までの訂正数・確認数・ベンチ1の提示数
"""
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

run = Path(sys.argv[1])
rows = list(csv.DictReader(open(run / "rows.csv", encoding="utf-8-sig")))
out = run / "report"
out.mkdir(exist_ok=True)
num = lambda x: float(x) if x not in ("", None) else None
COND = ("no_preference", "distance_F", "distance_P", "distance_R", "distance_S", "gaussian_scoped")
SHORT = dict(zip(COND, ("N", "F", "P", "R", "S", "V'")))


def cluster(seq):
    """独立単位: 利用者×配置（同じ利用者・配置の場面・track は束にして再標本する）。"""
    lay, prof = seq.split("/")[:2]
    return lay + "/" + prof


def boot(vals_by_seq, B=2000, seed=0):
    """系列ごとの値を、利用者×配置の束で再標本した平均の 95% 区間（パーセンタイル法）。"""
    groups = defaultdict(list)
    for k, v in vals_by_seq.items():
        groups[cluster(k)].append(v)
    keys = sorted(groups)
    if not keys:
        return None, None
    rng = random.Random(seed)
    ms = []
    for _ in range(B):
        s = [x for _ in keys for x in groups[keys[rng.randrange(len(keys))]]]
        ms.append(sum(s) / len(s))
    ms.sort()
    return round(ms[int(0.025 * B)], 4), round(ms[int(0.975 * B) - 1], 4)


def mean(v):
    v = [x for x in v if x is not None]
    return round(sum(v) / len(v), 4) if v else None


rep = [r for r in rows if r["form"] == "replay" and r["status"] == "ok"]
groups = {"all": lambda r: True}
for f in "ABCD":
    groups[f"family={f}"] = (lambda r, f=f: r["family"] == f)
for f in "ABCD":
    for t in ("stated", "asked", "silent"):
        groups[f"{f}/{t}"] = (lambda r, f=f, t=t: r["family"] == f and r["track"] == t)
steps = ("delegate_task1", "delegate_task2")
tab = []
for step in steps:
    for g, f in groups.items():
        for c in COND:
            v = [r for r in rep if r["step"] == step and r["condition"] == c and f(r)]
            if not v:
                continue
            tab.append({"step": step, "group": g, "condition": SHORT[c], "n": len(v), "in_interval": mean([num(r["in_interval"]) for r in v]),
                        "violation_m": mean([num(r["violation_m"]) for r in v]), "misuse": mean([num(r["misuse"]) for r in v]),
                        "missed": mean([num(r["missed"]) for r in v]), "covered": mean([num(r["covered"]) for r in v]),
                        "moved_m": mean([num(r["moved_m"]) for r in v]),
                        "in_interval_when_covered": mean([num(r["in_interval"]) for r in v if r["covered"] == "1"])})
# 対比較（系列で対にする。同じ系列の task1・task2 は別の時点として別に出す）
PAIRS = [("distance_S", "no_preference"), ("distance_S", "distance_F"), ("distance_S", "distance_P"), ("distance_S", "gaussian_scoped"),
         ("distance_S", "distance_R"), ("distance_P", "no_preference"), ("distance_F", "no_preference")]
pairs = []
by = {(r["sequence"], r["step"], r["condition"]): r for r in rep}
for step in steps:
    for g, f in groups.items():
        for a, b in PAIRS:
            for m in ("in_interval", "violation_m", "misuse"):
                vals = {}
                for (sq, st, c), r in by.items():
                    if st == step and c == a and f(r) and (sq, st, b) in by:
                        x, y = num(r[m]), num(by[(sq, st, b)][m])
                        if x is not None and y is not None:
                            vals[sq] = x - y
                if not vals:
                    continue
                lo, hi = boot(vals)
                pairs.append({"step": step, "group": g, "a": SHORT[a], "b": SHORT[b], "metric": m, "n_sequences": len(vals),
                              "mean_diff_a_minus_b": mean(list(vals.values())), "ci95_lo": lo, "ci95_hi": hi,
                              "a_better": sum((v > 0) if m == "in_interval" else (v < 0) for v in vals.values()),
                              "b_better": sum((v < 0) if m == "in_interval" else (v > 0) for v in vals.values())})
# 続き（E、H3）
cont = []
cont.append({"condition": "続きが不要（2回以内に受容）", "n": sum(1 for r in rows if r["form"] == "replay" and r["step"] == "continuation" and r["status"] == "not_needed"),
             "in_interval": None, "violation_m": None, "layer_object": None, "family_link_explicit": None})
for c in COND[:5]:
    v = [r for r in rep if r["step"] == "continuation" and r["condition"] == c]
    if v:
        cont.append({"condition": SHORT[c], "n": len(v), "in_interval": mean([num(r["in_interval"]) for r in v]),
                     "violation_m": mean([num(r["violation_m"]) for r in v]), "layer_object": mean([float(r["layer"] == "object") for r in v]),
                     "family_link_explicit": mean([float(r.get("family_link") == "explicit_continuation") for r in v])})
vals = {r["sequence"]: num(r["in_interval"]) - num(by[(r["sequence"], "continuation", "distance_R")]["in_interval"])
        for r in rep if r["step"] == "continuation" and r["condition"] == "distance_S" and (r["sequence"], "continuation", "distance_R") in by}
if vals:
    lo, hi = boot(vals)
    cont.append({"condition": "S−R（受容率の差）", "n": len(vals), "in_interval": mean(list(vals.values())), "violation_m": None, "layer_object": lo, "family_link_explicit": hi})
# 分岐（branch）
br = [r for r in rows if r["form"] == "branch" and r["status"] == "ok" and r["step"] == "delegate_task1"]
bt = []
for g, f in groups.items():
    for c in COND[:5]:
        v = [r for r in br if r["condition"] == c and f(r)]
        if v:
            bt.append({"group": g, "condition": SHORT[c], "n": len(v), "first_in_interval": mean([num(r["in_interval"]) for r in v]),
                       "corrections_after_delegation": mean([num(r.get("branch_corrections_to_interval")) for r in v]),
                       "not_reached_within_max": mean([float(num(r.get("branch_corrections_to_interval")) or 0) > 6 for r in v]),
                       "b1_proposals": mean([num(r["b1_proposals"]) for r in v]), "questions": mean([num(r["questions"]) for r in v])})
# 事前登録の判定（doc/research/distance_v1/prereg_math_2026-11-28.md §2）。値は (系列, 時点) ごと、束は利用者×配置
def hyp(a, b, metric, sel):
    vals = {}
    for (sq, st, c), r in by.items():
        if c == a and sel(r) and (sq, st, b) in by:
            x, y = num(r[metric]), num(by[(sq, st, b)][metric])
            if x is not None and y is not None:
                vals[f"{sq}|{st}"] = x - y
    lo, hi = boot(vals)
    return {"n": len(vals), "diff": mean(list(vals.values())), "ci95": [lo, hi]}


told = lambda r: r["track"] in ("stated", "asked")
appropriate = lambda r: told(r) and ((r["family"] == "A") or (r["family"] == "B" and r["step"] == "delegate_task1") or r["family"] == "D")
inappropriate = lambda r: (r["family"] == "B" and r["step"] == "delegate_task2") or r["family"] in ("C", "D")
h = {}
h["H1_S_minus_F_in_interval"] = hyp("distance_S", "distance_F", "in_interval", appropriate)
h["H1_aux_S_minus_Vprime_in_interval"] = hyp("distance_S", "gaussian_scoped", "in_interval", appropriate)
h["H2a_S_minus_P_misuse"] = hyp("distance_S", "distance_P", "misuse", inappropriate)
h["H2a_S_minus_P_in_interval"] = hyp("distance_S", "distance_P", "in_interval", inappropriate)
h["H2b_S_minus_P_in_interval_appropriate"] = hyp("distance_S", "distance_P", "in_interval", lambda r: told(r) and (r["family"] == "A" or (r["family"] == "B" and r["step"] == "delegate_task1")))
h["silent_tradeoff_S_minus_P_in_interval"] = hyp("distance_S", "distance_P", "in_interval", lambda r: r["track"] == "silent" and r["family"] in ("A", "B", "C"))
h["ref_S_minus_N_in_interval_all"] = hyp("distance_S", "no_preference", "in_interval", lambda r: r["step"].startswith("delegate"))
cv = {}
for r in rep:
    if r["step"] == "continuation" and r["condition"] == "distance_S" and (r["sequence"], "continuation", "distance_R") in by:
        cv[r["sequence"]] = num(r["in_interval"]) - num(by[(r["sequence"], "continuation", "distance_R")]["in_interval"])
lo, hi = boot(cv)
h["H3_S_minus_R_in_interval_continuation"] = {"n": len(cv), "diff": mean(list(cv.values())), "ci95": [lo, hi]}
P10, EQ = 0.10, 0.02
d = lambda k: h[k]
judge = {
    "H1": bool(d("H1_S_minus_F_in_interval")["diff"] is not None and d("H1_S_minus_F_in_interval")["diff"] >= P10 and d("H1_S_minus_F_in_interval")["ci95"][0] > 0),
    "H2": bool(d("H2a_S_minus_P_misuse")["diff"] is not None and d("H2a_S_minus_P_misuse")["diff"] <= -0.20 and d("H2a_S_minus_P_misuse")["ci95"][1] < 0
               and d("H2a_S_minus_P_in_interval")["diff"] >= P10 and d("H2a_S_minus_P_in_interval")["ci95"][0] > 0
               and d("H2b_S_minus_P_in_interval_appropriate")["ci95"][0] >= -EQ and d("H2b_S_minus_P_in_interval_appropriate")["ci95"][1] <= EQ),
    "H3": bool(d("H3_S_minus_R_in_interval_continuation")["diff"] is not None and d("H3_S_minus_R_in_interval_continuation")["diff"] >= P10
               and d("H3_S_minus_R_in_interval_continuation")["ci95"][0] > 0)}
fails = defaultdict(int)
for r in rows:
    if r["status"] not in ("ok", "not_needed"):
        fails[(r["form"], r["step"], r["status"])] += 1
res = {"hypotheses": h, "judgement_prereg": judge, "delegate": tab, "pairs": pairs, "continuation": cont, "branch": bt,
       "failures": [{"form": k[0], "step": k[1], "status": k[2], "n": v} for k, v in sorted(fails.items())],
       "sequences": len({r["sequence"] for r in rows})}
for k, v in res.items():
    if isinstance(v, list) and v:
        with open(out / f"{k}.csv", "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(v[0]))
            w.writeheader()
            w.writerows(v)
(out / "report.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print({k: (len(v) if isinstance(v, list) else v) for k, v in res.items()})
