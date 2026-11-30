"""D1 構造化の記録の補完（追加APIなし・凍結コードは変えない）。
凍結した run_D1.trial を、履歴LLM だけ「入力を記録して先頭候補を返す」ものに替えて再生し、
各試行の入力・候補集合・好み／方針／評価の状態と根拠・更新の監査・処理時間を保存する。
元の run の fixed_input.csv と、候補集合ID・候補数・決定的な全条件の選択・特徴値（数値列すべて）が一致することを確かめる。
履歴LLM へ渡した本文は、台帳の est_input_tokens と再構成した本文の推定トークンを試行ごとに照合する。
  python analysis/d1_trace.py <run_id>
"""
import csv
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D                                    # noqa: E402
import run_D1 as R                                      # noqa: E402
from plaza_backend.llm_client import estimate_tokens    # noqa: E402


class RecordingSelector:
    """本物の履歴LLM と同じ本文を作って記録する（送らない）。"""

    def __init__(self, cfg):
        self.inner, self.call_meta, self.seen = R.HistoryLLMSelector(D.mock_history_config(cfg)), None, []

    def select(self, hist, text, scene, cands, registry, targets):
        desc = R_desc(cands, registry, targets)
        p = self.inner.build_payload(hist, text, scene, desc)
        self.seen.append({"payload": p, "scene": scene, "cands": cands})
        return self.inner.select(hist, text, scene, cands, registry, targets)


from plaza_backend.selectors import candidate_descriptions as R_desc    # noqa: E402

run_id = sys.argv[1]
run_dir = D.ROOT / "doc" / "experiments" / "D" / run_id
meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
out = run_dir / "trace"
if out.exists():
    sys.exit(f"{out} は既にある")
ok, diff, fid = D.check_freeze()
if not ok:
    sys.exit("凍結した版と違う: " + ", ".join(diff))
with open(run_dir / "fixed_input.csv", encoding="utf-8-sig") as f:
    orig = list(csv.DictReader(f))
cfg = D.load_frozen_config()
all_lays = {l["layout_id"]: l for l in D.eval_layouts() + D.dev_layouts()}
trials = list(dict.fromkeys(r["trial"] for r in orig))
made = []


class Keep(R.SessionService):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        made.append(self)


R.SessionService = Keep
bpt = cfg["api"]["bytes_per_token_estimate"]
ledger = {}
if not meta.get("offline_check"):
    for x in D.run_records(cfg, run_id):
        ledger.setdefault((x.get("trial"), x.get("repeat")), []).append(x)
out.mkdir()
bad, n_cmp, calls = [], 0, []
SKIP = {"condition", "status", "latency_ms", "rationale", "mock", "note"}
with open(out / "trials.jsonl", "w", encoding="utf-8") as fo:
    for tid in trials:
        lid, profile, scen, track = tid.split("/")
        sel, steplog = RecordingSelector(cfg), []
        t0 = time.perf_counter()
        rows = R.trial(cfg, all_lays[lid], profile, scen, R.scenarios(profile)[scen], track, 1, steplog, None, sel)
        ms = round((time.perf_counter() - t0) * 1000, 1)
        svc = made.pop()
        pref = next(iter(svc.sessions.values())).pref
        # 決定的な条件を列ごとに照合
        a = {r["condition"]: r for r in orig if r["trial"] == tid and r["condition"] not in ("history_llm",)}
        b = {r["condition"]: r for r in rows if r["condition"] not in ("history_llm",)}
        if set(a) != set(b):
            bad.append((tid, "conditions", sorted(set(a) ^ set(b))))
        for c in set(a) & set(b):
            for k in a[c]:
                if k in SKIP and k != "status":
                    continue
                x, y = a[c][k], b[c].get(k)
                y = "" if y is None else str(y)
                n_cmp += 1
                if x != y:
                    bad.append((tid, c, k, x, y))
        rec = {"freeze_id": fid, "trial": tid, "input": R.scenarios(profile)[scen], "ambiguous_request": R.AMBIG, "target": R.B2, "steps": steplog,
               "dialogue": pref["dialogue"], "evidence": pref["evidence"], "learning_inputs": pref["learning_inputs"],
               "learners": {k: pref["learners"][k] for k in R.LEARNERS.values()}, "task": pref["task"], "replay_ms_without_llm": ms}
        if sel.seen:
            s0 = sel.seen[0]
            body = json.dumps(s0["payload"]["messages"], ensure_ascii=False)
            est = estimate_tokens(s0["payload"], bpt)
            rec.update(candidate_set_id=rows[0]["candidate_set_id"], scene_at_delegation=s0["scene"], history_payload=s0["payload"],
                       history_payload_sha256=hashlib.sha256(body.encode()).hexdigest(), est_input_tokens=est,
                       candidates=[{"candidate_id": c["candidate_id"], "target_positions": c["target_positions"], "moved_m": round(c["moved_m"], 4),
                                    "features": c["features"]["values_by_id"]} for c in s0["cands"]],
                       selected={f"{r['condition']}" + (f"#{r['repeat']}" if r["condition"] == "history_llm" else ""): r.get("candidate_id") or r["status"]
                                 for r in orig if r["trial"] == tid})
            for (t, rep), xs in ledger.items():
                if t != tid:
                    continue
                for x in xs:
                    n_cmp += 1
                    if x["est_input_tokens"] != est:
                        bad.append((tid, "history_est_input_tokens", x["est_input_tokens"], est))
                    calls.append({k: x.get(k) for k in ("trial", "repeat", "call_id", "ts", "status", "error", "model", "response_model", "reasoning_effort", "prompt_tokens",
                                                         "completion_tokens", "reasoning_tokens", "cached_tokens", "cost_usd", "cost_reserved_usd", "latency_ms", "finish_reason")})
        fo.write(json.dumps(rec, ensure_ascii=False) + "\n")
if calls:
    D.write_csv(out / "api_calls.csv", calls)
(out / "verify.json").write_text(json.dumps({"run_id": run_id, "freeze_id": fid, "trials": len(trials), "compared_values": n_cmp, "mismatches": bad[:200],
                                             "n_mismatches": len(bad), "api_calls_matched": len(calls),
                                             "note": "再生は追加APIなし。履歴LLM の本文は推定トークン数の一致で照合（応答は fixed_input.csv の元の値）"},
                                            ensure_ascii=False, indent=1), encoding="utf-8")
print({"trials": len(trials), "compared": n_cmp, "mismatches": len(bad), "api_calls": len(calls)}, bad[:3])
