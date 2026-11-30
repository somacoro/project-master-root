"""対話確認C の集計（APIを呼ばない）。少数の開発対話であり、優劣の一般的な結論・統計的な結論は出さない。
使い方: python3 analysis/scope_dialog_report.py --run dev-C-scope3-sol-1
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plaza_backend.geometry import validate_scene      # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    d = ROOT / "doc" / "experiments" / "persona_dialogue" / a.run
    rows = list(csv.DictReader(open(d / "dialogs.csv", encoding="utf-8-sig")))
    tr = [json.loads(l) for l in open(d / "transcripts.jsonl", encoding="utf-8")]
    out, md = [], [f"# 対話の経過（{a.run}、開発用・評価用の非公開理由は含めない）", ""]
    for r in rows:
        ev = [json.loads(l) for l in open(d / "sessions" / r["dialog_id"].replace("/", "__") / "events.jsonl", encoding="utf-8")]
        viol = sum(bool(validate_scene(e["proposed_scene"])) for e in ev if e["event_type"] == "proposal_presented")
        missing = [k for k in ("interpretation_completed", "candidates_generated", "proposal_presented") if not any(e["event_type"] == k for e in ev)]
        fails = [e["code"] for e in ev if e["event_type"] == "failure"]
        out.append({"dialog_id": r["dialog_id"], "stop": r["stop_reason"], "turns": r["turns"], "evidence_all": r["evidence_all"],
                    "adopted": r["adopted_edits"], "exception_excluded": r["excluded_exception_accepts"],
                    "state_general_at_delegation": r.get("first_amb_general_norm"), "state_task_at_delegation": r.get("first_amb_task_norm"),
                    "evidence_at_delegation": r.get("first_amb_active_evidence"), "gap": r.get("first_amb_gap"),
                    "gap_if_none": r.get("first_amb_gap_if_no_preference"), "gap_general_only": r.get("first_amb_gap_general_only"),
                    "gap_task_only": r.get("first_amb_gap_task_only"), "gap_both": r.get("first_amb_gap_both"),
                    "outcome": r["amb_outcome"], "as_is": r["amb_accepted_as_is"], "revise_before": r["revise_before_amb"],
                    "revise_after": r["revise_after_amb"], "fail_after": r["fail_after_amb"], "dU": r["delta_u_star"],
                    "direction_mismatch": r["direction_mismatch"], "constraint_violations": viol, "missing_records": " ".join(missing),
                    "failures": " ".join(fails), "cost": r["api_cost_usd"]})
        md += [f"## {r['dialog_id']}", ""]
        for t in tr:
            if t["dialog_id"] != r["dialog_id"]:
                continue
            p, s = t.get("persona_response") or {}, t.get("system") or {}
            e = " ".join(f"{x['feature_id']}{x['polarity']:+d}:{x['scope']}" for x in s.get("evidence_recorded") or [])
            md.append(f"- T{t['turn']} {p.get('decision')}「{p.get('utterance') or ''}」→ {s.get('status') or ''} {s.get('code') or ''} "
                      f"{s.get('relation') or ''} {'例外' if s.get('temporary') else ''} {('根拠 ' + e) if e else ''}")
        md.append("")
    with open(d / "scope_report.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    (d / "dialogs.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    for o in out:
        print(json.dumps(o, ensure_ascii=False))


main()
