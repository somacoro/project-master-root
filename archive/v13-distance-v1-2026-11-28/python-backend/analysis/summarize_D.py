"""D1・D2 の集計（表を作るだけ。優劣の断定文は書かない）。使い方: python analysis/summarize_D.py D1|D2 <run_id>[,<run_id>...]
D1 と D2 は混ぜない。P3 型（avoid_shade / Q6）は別表と、含む・含まない両方の値を出す。
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D        # noqa: E402

TIE = 0.01


def load(runs, name):
    out = []
    for r in runs:
        with open(D.ROOT / "doc" / "experiments" / "D" / r / name, encoding="utf-8-sig") as f:
            out += [{**x, "run": r} for x in csv.DictReader(f)]
    return out


def num(x):
    return float(x) if x not in (None, "", "None") else None


def mean(v):
    v = [x for x in v if x is not None]
    return round(sum(v) / len(v), 4) if v else None


def d1(rows):
    ok = [r for r in rows if r["status"] == "ok"]
    per = defaultdict(list)                          # 履歴LLM の繰り返しは試行内で平均してから比べる
    for r in ok:
        per[(r["trial"], r["condition"])].append(r)
    cell = {k: {m: mean([num(x[m]) for x in v]) for m in ("gap", "abs_u", "improvement", "best_improvement", "moved_m", "nearest_tree_change_m")}
            | {"scenario": v[0]["scenario"], "profile": v[0]["profile"], "spread_gap": round(max(num(x["gap"]) for x in v) - min(num(x["gap"]) for x in v), 4)}
            for k, v in per.items()}
    table, pair = [], []
    groups = {"全体": lambda c: True, "P3型を除く": lambda c: c["profile"] != "avoid_shade", "P3型だけ": lambda c: c["profile"] == "avoid_shade"}
    groups.update({f"{c['profile']}/{c['scenario']}": (lambda c, p=c["profile"], s=c["scenario"]: c["profile"] == p and c["scenario"] == s) for c in cell.values()})
    for g, f in groups.items():
        for cond in sorted({k[1] for k in cell}):
            v = [c for k, c in cell.items() if k[1] == cond and f(c)]
            if v:
                table.append({"group": g, "condition": cond, "n": len(v), **{m: mean([c[m] for c in v]) for m in ("gap", "abs_u", "improvement", "best_improvement", "moved_m", "nearest_tree_change_m")}})
    for a in ("explicit_delta", "explicit_direct"):
        for b in ("no_preference", "history_llm"):
            for g in ("全体", "P3型を除く", "P3型だけ"):
                d = [cell[(t, b)]["gap"] - cell[(t, a)]["gap"] for (t, c) in cell if c == a and (t, b) in cell and groups[g](cell[(t, a)])]
                if d:
                    pair.append({"method": a, "vs": b, "group": g, "n": len(d), "mean_gap_reduction": mean(d), "win": sum(x >= TIE for x in d),
                                 "tie": sum(abs(x) < TIE for x in d), "loss": sum(x <= -TIE for x in d), "loss_rate": round(sum(x <= -TIE for x in d) / len(d), 3)})
    other = defaultdict(int)
    for r in rows:
        if r["status"] != "ok":
            other[(r["condition"], r["status"])] += 1
    return {"d1_table": table, "d1_pairs": pair, "d1_not_ok": [{"condition": k[0], "status": k[1], "n": v} for k, v in other.items()]}


def d2(rows):
    keep = [r for r in rows if r["technical_failure"] == "0"]
    out, tech = [], [{"dialog_id": r["dialog_id"], "stop": r["stop_reason"], "run": r["run"]} for r in rows if r["technical_failure"] == "1"]
    groups = {"全体": lambda r: True, "P3型を除く": lambda r: r["persona"] != "Q6", "P3型だけ": lambda r: r["persona"] == "Q6"}
    groups.update({p: (lambda r, p=p: r["persona"] == p) for p in sorted({r["persona"] for r in keep})})
    for g, f in groups.items():
        for cond in dict.fromkeys(r["condition"] for r in keep):
            v = [r for r in keep if r["condition"] == cond and f(r)]
            if not v:
                continue
            reached = [r for r in v if r["reached_delegation"] == "1"]
            m = lambda k, rs=reached: mean([num(r.get(k)) for r in rs])
            out.append({"group": g, "condition": cond, "dialogs": len(v), "reached": len(reached), "u_before": m("u_before_amb"), "abs_u": m("first_amb_abs_u"),
                        "improvement": m("first_amb_improvement"), "room": m("first_amb_best_improvement"), "gap_within_own_set": m("first_amb_gap"),
                        "moved_m": m("first_amb_moved_m"), "nearest_tree_change_m": m("first_amb_nearest_tree_change_m"),
                        "accepted_as_is": m("amb_accepted_as_is"), "revise_before": m("revise_before_amb"), "revise_after": m("revise_after_amb"),
                        "clarification_after": m("clarification_after_amb"), "fail_after": m("fail_after_amb"),
                        "clarification_all": mean([num(r["clarification"]) for r in v]), "system_failed_all": mean([num(r["system_failed"]) for r in v]),
                        "final_u": mean([num(r["u_star_final"]) for r in v]), "final_mean_distance_change_m": mean([num(r.get("final_mean_distance_change_m")) for r in v]),
                        **{f"gap_{k}": m(f"first_amb_gap_{k}") for k in ("general_only", "task_only", "evaluation_only", "both")}})
    return {"d2_table": out, "d2_technical": tech}


def main():
    kind, runs = sys.argv[1], sys.argv[2].split(",")
    res = d1(load(runs, "fixed_input.csv")) if kind == "D1" else d2(load(runs, "dialogs.csv"))
    out = D.ROOT / "doc" / "experiments" / "D" / runs[0] / "summary"
    out.mkdir(exist_ok=True)
    for k, v in res.items():
        if v:
            D.write_csv(out / f"{k}.csv", v)
    (out / "summary.json").write_text(json.dumps({"runs": runs, "note": "D1・D2 は混ぜない。D2 の gap は自分の候補集合内の値で、条件間で直接比べない。", **res},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: len(v) for k, v in res.items()})


if __name__ == "__main__":
    main()
