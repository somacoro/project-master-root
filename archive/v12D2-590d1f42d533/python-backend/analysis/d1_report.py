"""D1 構造化の補助集計（D1 の実行前に固定。判定は plan_D_fixed のまま: 試行単位、|差|<0.01 は引き分け、平均が良く負け10%以下）。
summarize_D.py（凍結）の表に加え、配置別・寄与・履歴LLM のばらつき・P3 距離・失敗を出す。  python analysis/d1_report.py <run_id>[,<やり直しの run_id>] [--out DIR]
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D                              # noqa: E402
from summarize_D import TIE, load, mean, num      # noqa: E402

M = ("gap", "abs_u", "improvement", "best_improvement", "moved_m", "nearest_tree_change_m")
MAIN = ("no_preference", "history_llm", "explicit_delta", "explicit_direct")
runs = sys.argv[1].split(",")
out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else D.ROOT / "doc" / "experiments" / "D" / runs[0] / "report"
out.mkdir(parents=True)
rows = load(runs, "fixed_input.csv")
per = defaultdict(list)
for r in rows:
    if r["status"] == "ok":
        per[(r["trial"], r["condition"])].append(r)
cell = {}
for (t, c), v in per.items():
    g = [num(x["gap"]) for x in v]
    cell[(t, c)] = {**{m: sum(num(x[m]) for x in v) / len(v) for m in M}, "layout": v[0]["layout"], "profile": v[0]["profile"], "scenario": v[0]["scenario"],
                    "n_rep": len(v), "spread": max(g) - min(g), "same_choice": len({x["candidate_id"] for x in v}) == 1}
conds = list(dict.fromkeys(k[1] for k in cell))
G = {"全体": lambda c: True, "P3型を除く": lambda c: c["profile"] != "avoid_shade", "P3型だけ": lambda c: c["profile"] == "avoid_shade"}
GL = {**G, **{f"profile={p}": (lambda c, p=p: c["profile"] == p) for p in ("shade", "avoid_shade", "center", "none")},
      **{f"layout={l}": (lambda c, l=l: c["layout"] == l) for l in sorted({c["layout"] for c in cell.values()})},
      **{f"{p}/{s}": (lambda c, p=p, s=s: c["profile"] == p and c["scenario"] == s) for p, s in dict.fromkeys((c["profile"], c["scenario"]) for c in cell.values())}}


def pair(a, b, f):
    ks = [t for (t, c) in cell if c == a and (t, b) in cell and f(cell[(t, a)])]
    d = [cell[(t, b)]["gap"] - cell[(t, a)]["gap"] for t in ks]
    if not d:
        return None
    w, l = sum(x >= TIE for x in d), sum(x <= -TIE for x in d)
    return {"n": len(d), "mean_gap_reduction": round(sum(d) / len(d), 4), "win": w, "tie": len(d) - w - l, "loss": l, "loss_rate": round(l / len(d), 3),
            "improvement_diff": round(sum(cell[(t, a)]["improvement"] - cell[(t, b)]["improvement"] for t in ks) / len(ks), 4),
            "moved_diff_m": round(sum(cell[(t, a)]["moved_m"] - cell[(t, b)]["moved_m"] for t in ks) / len(ks), 3),
            "rule_met": bool(sum(d) > 0 and l / len(d) <= 0.10)}


def pairs(ps):
    return [{"a": a, "b": b, "group": g, **r} for a, b in ps for g, f in GL.items() for r in [pair(a, b, f)] if r]


res = {}
res["main_table"] = [{"group": g, "condition": c, "n": len(v), **{m: mean([x[m] for x in v]) for m in M}}
                     for g, f in GL.items() for c in MAIN + ("explicit_net_aux", "oracle") for v in [[x for k, x in cell.items() if k[1] == c and f(x)]] if v]
res["pairs_main"] = pairs([("explicit_delta", "no_preference"), ("explicit_direct", "no_preference"), ("explicit_delta", "history_llm"),
                           ("explicit_direct", "history_llm"), ("history_llm", "no_preference"), ("explicit_direct", "explicit_delta"),
                           ("explicit_net_aux", "no_preference"), ("explicit_net_aux", "history_llm")])
# 寄与（plan の「効果の分解」）。発言の保持=直接の好みだけ、採用差分=差分の好みだけ、方針=方針だけ、評価=評価だけ。すべて「なし」との差
CONTR = [("好み保持（発言）", "explicit_direct:general_only"), ("採用差分", "explicit_delta:general_only"),
         ("課題方針・差分", "explicit_delta:task_only"), ("課題方針・直接", "explicit_direct:task_only"),
         ("配置評価・差分", "explicit_delta:evaluation_only"), ("配置評価・直接", "explicit_direct:evaluation_only")]
res["contributions"] = [{"part": n, "arm": a, "group": g, **r} for n, a in CONTR for g, f in GL.items() for r in [pair(a, "no_preference", f)] if r]
h = [x for k, x in cell.items() if k[1] == "history_llm"]
res["history_spread"] = [{"group": g, "trials": len(v), "both_reps": sum(x["n_rep"] >= 2 for x in v), "same_choice": sum(x["same_choice"] for x in v if x["n_rep"] >= 2),
                          "mean_spread_gap": mean([x["spread"] for x in v]), "max_spread_gap": round(max(x["spread"] for x in v), 4),
                          "spread_over_tie": sum(x["spread"] >= TIE for x in v)} for g, f in GL.items() for v in [[x for x in h if f(x)]] if v]
res["p3_distance"] = []
for g, f in GL.items():
    for c in MAIN + ("explicit_net_aux",):
        v = [x for k, x in cell.items() if k[1] == c and x["profile"] == "avoid_shade" and f(x)]
        if v and not g.startswith(("profile=", "P3型")):
            dd = [x["nearest_tree_change_m"] for x in v]
            res["p3_distance"].append({"group": "P3型全体" if g == "全体" else g, "condition": c, "n": len(v), "mean_distance_change_m": mean(dd), "farther": sum(x > 1e-6 for x in dd),
                                       "same": sum(abs(x) <= 1e-6 for x in dd), "closer": sum(x < -1e-6 for x in dd), "moved_m": mean([x["moved_m"] for x in v]),
                                       "gap_gaussian_参考": mean([x["gap"] for x in v])})
res["p3_distance"] = [r for r in res["p3_distance"] if r["group"] in ("P3型全体",) or r["group"].startswith(("avoid_shade/", "layout="))]
cnt = defaultdict(int)
for r in rows:
    cnt[(r["condition"], r["status"])] += 1
res["status_counts"] = [{"condition": c, "status": s, "rows": n} for (c, s), n in sorted(cnt.items())]
res["no_candidate"] = [{"trial": t} for t in dict.fromkeys(r["trial"] for r in rows if r["status"].startswith("plan_failed"))]
one = {r["trial"]: r for r in rows}
res["script_steps"] = [{"trials": len(one), "trials_with_failed_steps": sum((num(r.get("steps_failed")) or 0) > 0 for r in one.values()),
                        "failed_trials": " ".join(t for t, r in one.items() if (num(r.get("steps_failed")) or 0) > 0)}]
res["latency_history_ms"] = [{"n": len(x), "mean": mean(x), "max": max(x)} for x in [[num(r["latency_ms"]) for r in rows if r["condition"] == "history_llm" and r.get("latency_ms")]] if x]
for k, v in res.items():
    if v:
        D.write_csv(out / f"{k}.csv", v)
(out / "report.json").write_text(json.dumps({"runs": runs, "trials": len(one), **res}, ensure_ascii=False, indent=1), encoding="utf-8")
print({k: len(v) for k, v in res.items()})
