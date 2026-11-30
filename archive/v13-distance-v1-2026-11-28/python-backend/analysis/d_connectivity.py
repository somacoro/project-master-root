"""本比較D の直前の疎通確認（開発用 L1 だけ。評価対象外・課金あり）。凍結した open_run と run_D1.trial をそのまま使う。
  python analysis/d_connectivity.py --run-id D1-connectivity-1 --approve-cost-usd 0.1
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D                                    # noqa: E402
import run_D1 as R                                      # noqa: E402

CELLS = [("shade", "S_rel"), ("center", "S_policy"), ("avoid_shade", "S_rel"), ("none", "S_only")]

ap = argparse.ArgumentParser()
ap.add_argument("--run-id", required=True)
ap.add_argument("--approve-cost-usd", type=float, required=True)
a = ap.parse_args()
out = D.ROOT / "doc" / "experiments" / "D" / a.run_id
if out.exists():
    sys.exit(f"{out} は既にある（既存結果を上書きしない）")
cfg, info = D.open_run("D1-connectivity", a.run_id, a.approve_cost_usd)
lay = D.dev_layouts()[0]
assert lay["split"] == "tuning"
selector, base_cfg, rows, steps = R.HistoryLLMSelector(cfg), D.load_frozen_config(), [], []
for p, s in CELLS:
    rows += R.trial(base_cfg, lay, p, s, R.scenarios(p)[s], "structured", 1, steps, None, selector)
out.mkdir(parents=True)
D.write_csv(out / "fixed_input.csv", rows)
D.write_csv(out / "steps.csv", steps)
meta = {"run_id": a.run_id, "note": "開発用配置 L1 の疎通確認。評価対象外", "cells": CELLS, **info, "api": D.api_summary(cfg, a.run_id),
        "command": " ".join(sys.argv)}
(out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
h = [r for r in rows if r["condition"] in ("history_llm", "ALL")]
print(json.dumps({"history": [(r["trial"], r["status"], r.get("candidate_id"), r.get("latency_ms"), r.get("mock"), r.get("note")) for r in h],
                  "not_ok": sum(r["status"] != "ok" for r in rows), "api": meta["api"]}, ensure_ascii=False, indent=1))
