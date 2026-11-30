"""距離方式のペルソナ評価の集計（dist-persona-v2 の dialogs.csv）。版: dist-persona-report-v1
主な表: 全対話（到達しない・失敗の多い対話を含む）を条件×課題で。行動評価（全条件共通）と内部監査（S だけ）を分ける。
H・M は内部監査ができない（not_auditable）。誤転用 0 とは数えない。各セル 1〜2 対話なので有意差・一般的な優位は言わない。
  python analysis/dist_persona_report.py <run_dir>
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

run = Path(sys.argv[1])
rows = list(csv.DictReader(open(run / "dialogs.csv", encoding="utf-8-sig")))
num = lambda x: float(x) if x not in ("", None) else None


def mean(v):
    v = [x for x in v if x is not None]
    return round(sum(v) / len(v), 3) if v else None


out = run / "report"
out.mkdir(exist_ok=True)
behav, audit, deleg = [], [], []
groups = {"全体": lambda r: True, **{p: (lambda r, p=p: r["persona"] == p) for p in sorted({r["persona"] for r in rows})}}
for g, f in groups.items():
    for c in dict.fromkeys(r["condition"] for r in rows):
        v = [r for r in rows if r["condition"] == c and f(r)]
        if not v:
            continue
        for t in ("task1", "task2"):
            reached = [r for r in v if r.get(f"{t}_reached") == "1"]
            behav.append({"group": g, "condition": c, "task": t, "dialogs": len(v), "technical_failure": sum(r["technical_failure"] == "1" for r in v),
                          "reached": len(reached), "in_interval": mean([num(r.get(f"{t}_in_interval")) for r in reached]),
                          "in_interval_n": sum(1 for r in reached if r.get(f"{t}_in_interval") not in ("", None)),
                          "violation_m": mean([num(r.get(f"{t}_violation_m")) for r in reached]),
                          "accepted_as_is": mean([num(r.get(f"{t}_first_delegation_accepted_as_is")) for r in reached]),
                          "revise_before": mean([num(r.get(f"{t}_revise_before")) for r in v]), "revise_after": mean([num(r.get(f"{t}_revise_after")) for r in reached]),
                          "questions_new": mean([num(r.get(f"{t}_questions_new")) for r in v]), "questions_reshown": mean([num(r.get(f"{t}_questions_reshown")) for r in v]),
                          "questions_answered": mean([num(r.get(f"{t}_questions_answered")) for r in v]),
                          "system_failed": mean([num(r.get(f"{t}_system_failed")) for r in v]), "clarification": mean([num(r.get(f"{t}_clarification")) for r in v]),
                          "covered": mean([num(r.get(f"{t}_covered")) for r in reached])})
            deleg.append({"group": g, "condition": c, "task": t, **{k: sum(int(num(r.get(f"{t}_{k}")) or 0) for r in v) for k in
                          ("delegation_requests", "delegation_ok", "delegation_misinterpreted", "delegation_failed", "concrete_read_as_delegation")}})
            a = [r.get(f"{t}_audit") for r in reached]
            audit.append({"group": g, "condition": c, "task": t, "auditable": a.count("auditable"), "not_auditable": a.count("not_auditable"),
                          "no_learning": a.count("no_learning"),
                          "misuse_among_auditable": (sum(1 for r in reached if r.get(f"{t}_misuse") == "1") if a.count("auditable") else ""),
                          "note": "H・M は内部状態を監査できない（誤転用 0 ではない）" if c in ("history_llm", "context_memory_llm") else ""})
for name, v in (("behavior", behav), ("delegation", deleg), ("audit", audit)):
    with open(out / f"{name}.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(v[0]))
        w.writeheader()
        w.writerows(v)
(out / "report.json").write_text(json.dumps({"dialogs": len(rows), "behavior": behav, "delegation": deleg, "audit": audit,
                                             "note": "行動評価（全条件）と内部監査（S だけ）を分けた。各セルは少数の対話"}, ensure_ascii=False, indent=1), encoding="utf-8")
print({"dialogs": len(rows), "behavior_rows": len(behav)})
