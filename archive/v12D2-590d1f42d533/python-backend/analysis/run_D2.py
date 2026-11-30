"""本比較D2: 条件ごとに分岐する対話。条件間で gap を直接比べず、絶対効用・改善と余地・到達・訂正・確認・失敗を並べる。
  実行（承認後）: python analysis/run_D2.py --trial 0 --run-id D2-t0 --approve-cost-usd 4.5
  技術的失敗だけのやり直し（1回だけ、結果を見る前）: --only dialog_id,... --run-id D2-t0-retry
  オフライン確認（開発用 L3、台本どおりの利用者・規則解釈・モック履歴、評価対象外）: --offline-check
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D                                                          # noqa: E402
from p3_metric import final_summary                                           # noqa: E402
from persona_experiment import run_cell                                       # noqa: E402
from plaza_backend.interpreter import MockInterpreter                         # noqa: E402
from plaza_backend.llm_interpreter import LLMInterpreter                      # noqa: E402
from plaza_backend.persona import PersonaAgent                                # noqa: E402
from plaza_backend.selectors import HistoryLLMSelector                        # noqa: E402

TECHNICAL = ("budget", "network", "consecutive_failures")


class ScriptAgent:
    """オフライン確認用の固定台本（利用者役の評価には使わない）。"""

    def __init__(self):
        self.q = [("say", "この配置は木から遠すぎる", None), ("say", "このベンチを木へ近づけて", "bench-001"), ("accept", None, None),
                  ("say", "このベンチをいい感じに配置して", "bench-002"), ("revise", "もう少し木へ近づけて", None), ("accept", None, None), ("finish", None, None)]
        self.call_meta = {}

    def act(self, obs):
        d, text, sel = self.q.pop(0)
        pid = (obs.get("pending_proposal") or {}).get("proposal_id")
        if d in ("revise", "accept") and not pid:
            d, text = "finish", None
        return {"decision": d, "utterance": text, "selected_object_id": sel, "evaluated_proposal_id": pid, "private_reason": ""}, {"attempts": 1}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trial", type=int, default=0)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--approve-cost-usd", type=float)
    ap.add_argument("--only", help="技術的失敗のやり直し用（dialog_id をカンマ区切り）")
    ap.add_argument("--offline-check", action="store_true")
    a = ap.parse_args()
    st = D.settings()["D2"]
    out = D.ROOT / "doc" / "experiments" / "D" / a.run_id
    if out.exists():
        sys.exit(f"{out} は既にある（既存結果を上書きしない）")
    personas = json.loads((D.BACK / "personas" / "personas_v2.json").read_text(encoding="utf-8"))
    ws = json.loads((D.BACK / "personas" / "personas_eval_v2.json").read_text(encoding="utf-8"))["w_star"]
    if a.offline_check:
        cfg, info = D.mock_history_config(D.load_frozen_config()), {"offline_check": True}
        lays, pids = [l for l in D.dev_layouts() if l["layout_id"].startswith("L3")], ["Q1"]
        interp = MockInterpreter(cfg)
    else:
        cfg, info = D.open_run("D2", a.run_id, a.approve_cost_usd)
        lays, pids = D.eval_layouts(st["layouts"]), st["personas"]
        interp = LLMInterpreter(cfg)
    out.mkdir(parents=True)
    rows, not_run, stop = [], [], False
    only = set(a.only.split(",")) if a.only else None
    for pid in pids:                                   # ブロック = 同じペルソナ・配置の全条件
        for lay in lays:
            lid = lay["layout_id"]
            left = cfg["api"]["budget_usd_total"] - D.Ledger(D.ledger_path(cfg), cfg["api"]).totals()["cost_usd"]
            if not a.offline_check and left < st["block_min_usd"]:
                stop = True
            for cond in st["conditions"]:
                did = f"{pid}/{lid}/{cond}/t{a.trial}"
                if only is not None and did not in only:
                    continue
                if stop:
                    not_run.append(did)
                    continue
                sel = HistoryLLMSelector(cfg) if cond == "history_llm" else None
                agent = ScriptAgent() if a.offline_check else PersonaAgent(cfg, pid, personas["personas"][pid])
                row, tr, res = run_cell(cfg, out, interp, sel, agent, lay["scene"], pid, lid, cond, a.trial, st["default_learner"], st["max_turns"], ws[pid])
                init = json.loads((out / "sessions" / res["session_id"] / "initial_scene.json").read_text(encoding="utf-8"))
                row.update({f"final_{k}": round(v, 3) for k, v in final_summary(init, res["final_scene"]).items()})
                row["technical_failure"] = int(res["stop_reason"] in TECHNICAL)
                rows.append(row)
                with open(out / "transcripts.jsonl", "a", encoding="utf-8") as f:
                    for t in tr:
                        f.write(json.dumps(t, ensure_ascii=False) + "\n")
                D.write_csv(out / "dialogs.csv", rows)
                print(json.dumps({k: row.get(k) for k in ("dialog_id", "turns", "stop_reason", "reached_delegation", "api_cost_usd")}, ensure_ascii=False), flush=True)
                if res["stop_reason"] == "budget":
                    stop = True
    meta = {"run_id": a.run_id, "trial": a.trial, "settings": st, "not_run": not_run, "technical_failures": [r["dialog_id"] for r in rows if r["technical_failure"]],
            "config_version": cfg["config_version"], "models": {k: v.get("model") for k, v in cfg["roles"].items()},
            "generation": {k: {x: v.get(x) for x in ("reasoning_effort", "max_completion_tokens")} for k, v in cfg["roles"].items()},
            **info, "command": " ".join(sys.argv), "api": D.api_summary(cfg, a.run_id)}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"dialogs": len(rows), "not_run": len(not_run), "technical": len(meta["technical_failures"]), "api": meta["api"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
