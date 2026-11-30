"""実LLM解釈器の疎通（開発用 L1 だけ・評価対象外・課金あり）。凍結した open_run・run_D1.trial（nl）を記録層つきで使う。
  python analysis/d_connectivity_nl.py --run-id D-interp-connectivity-1 --approve-cost-usd 0.15
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D                                    # noqa: E402
import d_recorder                                       # noqa: E402
import run_D1 as R                                      # noqa: E402

CELLS = [("shade", "S_rel"), ("center", "S_eval")]
ap = argparse.ArgumentParser()
ap.add_argument("--run-id", required=True)
ap.add_argument("--approve-cost-usd", type=float, required=True)
a = ap.parse_args()
out = D.ROOT / "doc" / "experiments" / "D" / a.run_id
if out.exists():
    sys.exit(f"{out} は既にある")
d_recorder.install_transport()
holder = {"out": out}
d_recorder.install_d1(R, holder)
cfg, info = D.open_run("D-interp-connectivity", a.run_id, a.approve_cost_usd)
out.mkdir(parents=True)
(out / "record").mkdir()
d_recorder.REC.set_out(out / "record")
lay = D.dev_layouts()[0]
assert lay["split"] == "tuning"
interp, sel, rows, steps = R.LLMInterpreter(cfg), R.HistoryLLMSelector(cfg), [], []
for p, s in CELLS:
    rows += R.trial(D.load_frozen_config(), lay, p, s, R.scenarios(p)[s], "nl", 1, steps, interp, sel)
D.write_csv(out / "fixed_input.csv", rows)
D.write_csv(out / "steps.csv", steps)
meta = {"run_id": a.run_id, "note": "開発用配置 L1 の疎通。評価対象外", "cells": CELLS, **info, "recorder": d_recorder.VERSION, "recorder_sha256": d_recorder.self_hash(),
        "api": D.api_summary(cfg, a.run_id), "command": " ".join(sys.argv)}
(out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"steps": [(x["trial"].split("/")[1:3], x["utterance"], x["status"], x["evidence"], x["error_code"]) for x in steps],
                  "rows": [(r["trial"], r["condition"], r["status"], r.get("candidate_id")) for r in rows if r["condition"] in ("history_llm", "ALL", "no_preference")],
                  "api": meta["api"]}, ensure_ascii=False, indent=1))
