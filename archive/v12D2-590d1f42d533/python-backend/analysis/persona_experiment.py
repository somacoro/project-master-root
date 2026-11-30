"""ペルソナLLM利用者との対話による3条件比較（分岐対話。固定入力比較とは別に報告）。
事前登録: doc/research/persona_experiment_prereg_2026-11-21.md

使い方（実API、master-moc 環境）:
  /opt/miniconda3/envs/master-moc/bin/python analysis/persona_experiment.py --profile connectivity_luna \
      --personas P1_shade_reader --layouts L1_example --conditions no_preference,history_llm,explicit_state --trials 1 --run-id <id>
出力: doc/experiments/persona_dialogue/<run_id>/（dialogs.csv、transcripts.jsonl＝評価用、meta.json、
  sessions/<対話>/ = events.jsonl（解釈全文・根拠・候補・学習監査）、committed_scene.json、initial_scene.json、config_snapshot.json）
対話が1本終わるごとに追記するので、途中で止まっても終わった分と途中のセッションの記録は残る。
条件間で利用者役のモデル・プロンプト・観察範囲・予算をそろえる。ある条件の採否を別条件の提案へ流用しない（各対話は独立）。
"""
import argparse
import copy
import csv
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plaza_backend.config import apply_api_profile, ledger_path, load_config     # noqa: E402
from plaza_backend.llm_client import Ledger                                       # noqa: E402
from plaza_backend.llm_interpreter import LLMInterpreter                          # noqa: E402
from plaza_backend.persona import PersonaAgent                                    # noqa: E402
from plaza_backend.persona_dialogue import run_dialogue                           # noqa: E402
from plaza_backend.scene import normalize_scene                                   # noqa: E402
from plaza_backend.selectors import HistoryLLMSelector                            # noqa: E402
from plaza_backend.session import SessionService                                  # noqa: E402
from b_comparison import layouts                                                  # noqa: E402
import budget_guard                                                               # noqa: E402
from dialogue_metrics import from_session                                         # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BACK = ROOT / "python-backend"


def u(w, f):
    return sum(w[k] * (f.get(k) or 0.0) for k in w)


def write_rows(out, rows):
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(out / "dialogs.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def diagnostics(pid, res, w_star, ledger_inputs, transcript):
    diag = []
    for inp in ledger_inputs:
        d = u(w_star, inp["features_after"]) - u(w_star, inp["features_before"])
        if d < -0.05:
            diag.append(f"accepted_against_own_pref(Δ={d:+.3f},{inp['relation_id']})")
    if res["ambiguous_requests"] == 0:
        diag.append("no_ambiguous_request")
    if res["stop_reason"] != "finish":
        diag.append(f"stop:{res['stop_reason']}")
    retries = sum(1 for t in transcript if (t.get("persona_diag") or {}).get("attempts", 1) > 1)
    if retries:
        diag.append(f"persona_format_retries:{retries}")
    return diag


def run_cell(cfg, out, interp, sel, agent, scene, pid, lid, cond, trial, learner_id, max_turns, w_star):
    """対話1本。セッションの全記録（解釈・根拠・候補・学習監査・配置）を out/sessions/ に残す。

    cond は条件名、または explicit_state@<learner_id>（使用中の学習方式を指定した明示的選好状態）。
    """
    dialog_id = f"{pid}/{lid}/{cond}/t{trial}"
    svc = SessionService(cfg, out / "sessions", interpreter=interp, history_selector=sel)
    tr = []
    base_cond, _, lid_override = cond.partition("@")
    learner_id = lid_override or learner_id
    t0 = time.perf_counter()
    res = run_dialogue(svc, copy.deepcopy(scene), pid, agent, base_cond, learner_id, max_turns=max_turns, dialog_id=dialog_id,
                       transcript=tr, session_id=dialog_id.replace("/", "__"))
    elapsed = time.perf_counter() - t0
    pref = svc.state(res["session_id"])["preference_state"]
    sdir = out / "sessions" / res["session_id"]
    events = [json.loads(l) for l in open(sdir / "events.jsonl", encoding="utf-8")]
    met = from_session(events, tr, w_star, learner_id)
    init = svc.registry.evaluate(normalize_scene(copy.deepcopy(scene), svc.catalog))["values_by_id"]
    recs = [x for x in Ledger(ledger_path(cfg), cfg["api"]).records()
            if x.get("dialog") == dialog_id and x.get("run_id") == cfg["api"].get("run_id")]
    fails = defaultdict(int)
    for e in events:
        if e["event_type"] in ("failure", "clarification"):
            fails[e.get("code") or "clarification"] += 1
    row = {"dialog_id": dialog_id, "trial": trial, "persona": pid, "layout": lid, "condition": cond, "learner": learner_id,
           **{k: res[k] for k in ("turns", "stop_reason", "say", "revise", "accept", "reject", "finish",
                                  "persona_invalid", "system_failed", "clarification", "knowledge_recorded",
                                  "withdrawn", "proposals", "ambiguous_requests", "ambiguous_accepted",
                                  "learning_inputs")},
           "u_star_initial": round(u(w_star, init), 4), "u_star_final": round(u(w_star, res["final_features"]), 4),
           "delta_u_star": round(u(w_star, res["final_features"]) - u(w_star, init), 4),
           "w_shade": round(res["weights"]["shade_proximity"], 4),
           "w_central": round(res["weights"]["central_openness"], 4),
           "evidence": " ".join(f"{f}{p:+d}:{s}:{st}" for f, p, s, st in res["evidence"]),
           "failure_codes": " ".join(f"{k}:{v}" for k, v in sorted(fails.items())),
           "diagnostics": " ".join(diagnostics(pid, res, w_star, pref["learning_inputs"], tr)),
           "api_calls": len(recs), "api_cost_usd": round(sum(x.get("cost_usd") or 0 for x in recs), 6),
           "api_cost_by_role": json.dumps({r: round(sum(x.get("cost_usd") or 0 for x in recs if x.get("role") == r), 6)
                                           for r in sorted({x.get("role") for x in recs})}),
           "elapsed_s": round(elapsed, 1), **met}
    if "u_before_amb" in row:
        row["delta_u_after_amb"] = round(row["u_star_final"] - row["u_before_amb"], 6)
    return row, tr, res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--personas", required=True)
    ap.add_argument("--layouts", required=True)
    ap.add_argument("--conditions", default="no_preference,history_llm,explicit_state")
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--max-turns", type=int, default=10)
    ap.add_argument("--learner", default="explicit_retained_delta", help="使用中の学習方式（explicit_state 条件で候補選択に使う）")
    ap.add_argument("--approve-cost-usd", type=float, help="この run で許可された推定費用の上限。指定しないと実APIを始めない")
    ap.add_argument("--prompt-version")
    ap.add_argument("--block-min-usd", type=float, default=0.0, help="1ブロック（同じペルソナ・配置の全条件）を始める前に残っているべき額")
    ap.add_argument("--run-id", required=True)
    a = ap.parse_args()
    if not a.approve_cost_usd:
        sys.exit("--approve-cost-usd が無いため開始しない（追加のAPI予算は利用者の承認が必要）")
    out = ROOT / "doc" / "experiments" / "persona_dialogue" / a.run_id
    if out.exists():
        sys.exit(f"{out} は既にある（既存結果を上書きしない）")
    out.mkdir(parents=True)
    cfg = apply_api_profile(load_config(), a.profile, run_id=a.run_id)
    # 台帳の総額（過去分を含む）＋この run の許可額を超えないよう、総予算を絞る（広げることはしない）
    used = Ledger(ledger_path(cfg), cfg["api"]).totals()["cost_usd"]
    cfg["api"]["budget_usd_total"] = min(cfg["api"]["budget_usd_total"], used + a.approve_cost_usd)
    guard = budget_guard.apply(cfg, a.approve_cost_usd)
    if a.prompt_version:
        cfg["llm"]["prompt_version"] = a.prompt_version
    personas = json.loads((BACK / "personas" / "personas_v1.json").read_text(encoding="utf-8"))
    ev = json.loads((BACK / "personas" / "personas_eval_v1.json").read_text(encoding="utf-8"))
    lays = {l["layout_id"]: l for l in layouts()}
    interp = LLMInterpreter(cfg)
    rows, not_run = [], []
    stop_all = False
    for trial in range(a.trials):
        for pid in a.personas.split(","):
            for lid in a.layouts.split(","):
                left = cfg["api"]["budget_usd_total"] - Ledger(ledger_path(cfg), cfg["api"]).totals()["cost_usd"]
                if not stop_all and left < a.block_min_usd:
                    not_run.append(f"{pid}/{lid}/t{trial}")
                    print(json.dumps({"block_not_run": f"{pid}/{lid}/t{trial}", "left_usd": round(left, 4)}), flush=True)
                    continue
                for cond in a.conditions.split(","):
                    if stop_all:
                        not_run.append(f"{pid}/{lid}/{cond}/t{trial}")
                        continue
                    dialog_id = f"{pid}/{lid}/{cond}/t{trial}"
                    sel = HistoryLLMSelector(cfg) if cond == "history_llm" else None
                    agent = PersonaAgent(cfg, pid, personas["personas"][pid])
                    row, tr, res = run_cell(cfg, out, interp, sel, agent, lays[lid]["scene"], pid, lid, cond, trial, a.learner,
                                            a.max_turns, ev["w_star"][pid])
                    rows.append(row)
                    with open(out / "transcripts.jsonl", "a", encoding="utf-8") as f:
                        for t in tr:
                            f.write(json.dumps(t, ensure_ascii=False) + "\n")
                    write_rows(out, rows)
                    print(json.dumps({k: row[k] for k in ("dialog_id", "turns", "stop_reason", "accept", "reject", "revise",
                                                          "delta_u_star", "api_cost_usd")}, ensure_ascii=False), flush=True)
                    if res["stop_reason"] in ("budget", "network"):
                        stop_all = True
    recs = [x for x in Ledger(ledger_path(cfg), cfg["api"]).records() if x.get("run_id") == a.run_id]
    meta = {"run_id": a.run_id, "profile": a.profile, "models": {k: v["model"] for k, v in cfg["roles"].items()},
            "generation": {k: {kk: v.get(kk) for kk in ("reasoning_effort", "max_completion_tokens")} for k, v in cfg["roles"].items()},
            "prompt_versions": {"interpreter": cfg["llm"]["prompt_version"], "history_selector": cfg["history_llm"]["prompt_version"],
                                "persona": "persona-prompt-v1"},
            "personas_version": personas["version"], "learner": a.learner, "approve_cost_usd": a.approve_cost_usd,
            "config_version": cfg["config_version"], "feature_set_version": cfg["features"]["feature_set_version"],
            "learner_settings": {k: cfg["learner"].get(k) for k in ("eta", "norm_cap", "connection_version", "temporary_version", "direct_state")},
            "correction_version": cfg["interaction"]["correction_version"], "observation": "構造化シーン・変更内容・中立の提案説明・観察可能な対話。画像なし。",
            "max_turns": a.max_turns, "trials": a.trials, "stopped_by_budget": stop_all, "not_run": not_run, "budget_guard": guard,
            "retention_version": cfg["learner"].get("retention_version"),
            "api": {"calls": len(recs), "cost_usd": round(sum(x.get("cost_usd") or 0 for x in recs), 6),
                    "by_role": {r: round(sum(x.get("cost_usd") or 0 for x in recs if x.get("role") == r), 6)
                                for r in sorted({x.get("role") for x in recs})}},
            "command": " ".join(sys.argv)}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta["api"], ensure_ascii=False))


if __name__ == "__main__":
    main()
