"""実APIのパラメータ確認（少数・接続確認フェーズ）。評価データには使わない。

使い方（.env を読むため python-dotenv のある環境で）:
  cd python-backend && /opt/miniconda3/envs/master-moc/bin/python analysis/api_probe.py --profile connectivity_luna
結果: doc/research/api_probe_<profile>.json（キーは保存しない）
"""
import argparse
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import apply_api_profile, load_config     # noqa: E402
from plaza_backend.llm_client import APIError, BudgetExceeded, LLMClient, Ledger, load_env   # noqa: E402
from plaza_backend.config import ledger_path                       # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="connectivity_luna")
    a = ap.parse_args()
    load_env()
    cfg = apply_api_profile(load_config(), a.profile, run_id=f"probe-{a.profile}")
    msgs = [{"role": "system", "content": "Reply with a JSON object only."},
            {"role": "user", "content": '次のJSONをそのまま返してください: {"ok": true, "word": "木陰"}'}]
    probes = [("json_low_effort", {}), ("temperature_0", {"temperature": 0}),
              ("small_max_tokens_64", {"max_completion_tokens": 64})]
    out = {"profile": a.profile, "model": cfg["roles"]["interpreter"]["model"], "results": []}
    for name, override in probes:
        c = copy.deepcopy(cfg)
        c["roles"]["interpreter"].update(override)
        client = LLMClient(c, "interpreter", ledger=Ledger(ledger_path(c), c["api"]))
        try:
            content, rec = client.chat(msgs, meta={"purpose": f"probe:{name}"})
            ok_json = True
            try:
                json.loads(content)
            except ValueError:
                ok_json = False
            out["results"].append({"probe": name, "status": "ok", "valid_json": ok_json, "content": content[:200],
                                   **{k: rec.get(k) for k in ("prompt_tokens", "completion_tokens", "reasoning_tokens",
                                                              "cost_usd", "finish_reason", "response_model", "latency_ms")}})
        except (APIError, BudgetExceeded) as e:
            out["results"].append({"probe": name, "status": "error", "error": str(e)[:400]})
    t = Ledger(ledger_path(cfg), cfg["api"]).totals()
    out["ledger_totals_after"] = {"cost_usd": round(t["cost_usd"], 6), "calls": t["calls"], "by_phase": t["by_phase"]}
    p = ROOT / "doc" / "research" / f"api_probe_{a.profile}.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
