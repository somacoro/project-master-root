"""対話確認C（完了16対話）を、本比較D用の併記指標で集計し直す（APIを呼ばない、既存の集計は変えない）。"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dialogue_metrics import from_session       # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
E = ROOT / "doc" / "experiments" / "persona_dialogue"


def main():
    man = json.loads((E / "dev-C-manifest.json").read_text(encoding="utf-8"))
    ws = json.loads((ROOT / "python-backend/personas/personas_eval_v1.json").read_text(encoding="utf-8"))["w_star"]
    rows = []
    for d in man["dialogs"]:
        if not d["in_comparison"]:
            continue
        pid, _, cond, _ = d["dialog_id"].split("/")
        ev = [json.loads(l) for l in open(E / d["run"] / "sessions" / d["dialog_id"].replace("/", "__") / "events.jsonl", encoding="utf-8")]
        tr = [t for t in map(json.loads, open(E / d["run"] / "transcripts.jsonl", encoding="utf-8")) if t["dialog_id"] == d["dialog_id"]]
        m = from_session(ev, tr, ws[pid], cond.partition("@")[2] or "explicit_retained_delta")
        rows.append({"dialog": d["dialog_id"], "persona": pid[:2], "condition": cond.replace("explicit_state@explicit_", ""), **{
            k: m.get(k) for k in ("reached_delegation", "first_amb_candidate_set_id", "u_before_amb", "first_amb_abs_u", "first_amb_improvement",
                                  "first_amb_best_improvement", "first_amb_gap", "first_amb_moved_m", "first_amb_nearest_tree_change_m",
                                  "first_amb_general_norm", "first_amb_task_norm", "first_amb_gap_general_only", "first_amb_gap_task_only",
                                  "first_amb_gap_both", "amb_outcome", "amb_accepted_as_is", "revise_before_amb", "revise_after_amb")}})
    with open(ROOT / "doc" / "research" / "pre_D" / "dialogC_metrics_v2.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    sets = defaultdict(set)
    for r in rows:
        sets[r["persona"]].add(r["first_amb_candidate_set_id"])
        print(r["persona"], r["condition"].ljust(14), "U", r["u_before_amb"], "→", r["first_amb_abs_u"], "改善", r["first_amb_improvement"], "/余地", r["first_amb_best_improvement"],
              "gap", r["first_amb_gap"], "移動", r["first_amb_moved_m"], "訂正", r["revise_before_amb"], r["revise_after_amb"], r["first_amb_candidate_set_id"][:6])
    print({k: len(v) for k, v in sets.items()}, "＝ペルソナごとの異なる候補集合の数（4条件）")


main()
