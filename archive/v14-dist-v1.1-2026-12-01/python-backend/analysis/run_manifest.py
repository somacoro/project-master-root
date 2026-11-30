"""対話確認C（dev-C-scope3-sol-1〜3）の実行マニフェストを、保存済みの記録だけから作る（APIを呼ばない、既存ファイルを変えない）。
各項目に出所を付ける: recorded（その run の記録）/ ledger（費用台帳）/ log（run_log.md・会話記録）/ inferred（推測）。
出力: doc/experiments/persona_dialogue/dev-C-manifest.json
"""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.llm_interpreter import PROMPTS         # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
E = ROOT / "doc" / "experiments" / "persona_dialogue"
RUNS = ("dev-C-scope3-sol-1", "dev-C-scope3-sol-2", "dev-C-scope3-sol-3")
CONDS = ("no_preference", "history_llm", "explicit_state@explicit_retained_delta", "explicit_state@explicit_direct_state")
EXCLUDED = ("dev-C-scope3-sol-1", "P4_shade_temporary/L3_two_trees/explicit_state@explicit_retained_delta/t0")


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode("utf-8")).hexdigest()


def main():
    led = [json.loads(l) for l in open(ROOT / "python-backend" / "data" / "api_ledger.jsonl", encoding="utf-8")]
    dialogs, configs = [], {}
    for run in RUNS:
        done = {json.loads(l)["dialog_id"] for l in open(E / run / "transcripts.jsonl", encoding="utf-8")}
        for d in sorted((E / run / "sessions").iterdir()):
            did = d.name.replace("__", "/")
            cfg = json.loads((d / "config_snapshot.json").read_text(encoding="utf-8"))["config"]
            c2 = json.loads(json.dumps(cfg))
            c2["api"].pop("budget_usd_total")
            c2["api"].pop("run_id", None)
            h = sha(json.dumps(c2, sort_keys=True, ensure_ascii=False))
            configs.setdefault(h, cfg)
            ev = [json.loads(l) for l in open(d / "events.jsonl", encoding="utf-8")]
            rec = [x for x in led if x.get("run_id") == run and x.get("dialog") == did]
            excluded = (run, did) == EXCLUDED
            dialogs.append({
                "dialog_id": did, "run": run, "status": "途中終了（比較から除外）" if excluded else "完了",
                "in_comparison": not excluded, "in_transcripts_jsonl": did in done, "config_hash_without_budget": h[:16],
                "started": ev[0]["timestamp"], "last_event": ev[-1]["timestamp"], "events": dict(Counter(x["event_type"] for x in ev)),
                "api_calls": len(rec), "api_errors": [{"ts": x["ts"], "role": x["role"], "error": x["error"][:90], "reserved_usd": x.get("cost_reserved_usd")}
                                                     for x in rec if x["status"] != "ok"],
                "cost_usd": round(sum(x.get("cost_usd") or 0 for x in rec), 6),
                "reserved_usd": round(sum(x.get("cost_reserved_usd") or 0 for x in rec), 6),
                **({"excluded_reason": "通信断（読み取りタイムアウト→切断→名前解決失敗）。利用者役の呼び出しで例外を受けられずランナーが終了。内容・成績による除外ではない",
                    "rerun_as": {"run": "dev-C-scope3-sol-2", "dialog_id": did, "attempts": 1,
                                 "rule": "技術的失敗のみ、途中の内容を見ずに1回だけやり直し"},
                    "note": "この対話の手番の記録は transcripts.jsonl に無い（対話の終了時に書く仕様だったため）。events.jsonl には残る"} if excluded else {})})
    ok = [d for d in dialogs if d["in_comparison"]]
    grid = Counter((d["dialog_id"].split("/")[0], d["dialog_id"].split("/")[2]) for d in ok)
    v4 = sha(PROMPTS["interp-prompt-v4"])
    dev_v4 = json.loads((ROOT / "doc/research/scope_v3/dev-v4-1/meta.json").read_text(encoding="utf-8"))["system_prompt_sha256"]
    cfg = next(iter(configs.values()))
    man = {
        "title": "対話確認C の実行マニフェスト（開発用、優劣の結論に使わない）", "generated_by": "analysis/run_manifest.py",
        "completed": len(ok), "excluded": len(dialogs) - len(ok), "expected_grid": "P1・P2・P4・P5 × 4条件 = 16",
        "grid_complete": len(ok) == 16 and all(v == 1 for v in grid.values()) and {k[1] for k in grid} == set(CONDS),
        "same_config_except_budget_and_run_id": len(configs) == 1,
        "settings": {"source": "recorded（各 session の config_snapshot.json）", "config_version": cfg["config_version"],
                     "feature_set_version": cfg["features"]["feature_set_version"], "correction_version": cfg["interaction"]["correction_version"],
                     "learner": {k: cfg["learner"].get(k) for k in ("eta", "norm_cap", "connection_version", "temporary_version",
                                                                    "temporary_scope_version", "retention_version", "direct_state")},
                     "planner": {k: cfg["planner"][k] for k in ("candidate_limit", "seed", "change_cost_weight", "hold_eps_m")},
                     "roles": {k: {x: v.get(x) for x in ("model", "reasoning_effort", "max_completion_tokens")} for k, v in cfg["roles"].items()},
                     "budget_usd_total_by_run": {d["run"]: None for d in dialogs}},
        "prompts": {"interpreter": {"version": cfg["llm"]["prompt_version"], "sha256": v4, "source": "inferred",
                                    "basis": "対話 run には本文のハッシュを保存していない。直前の dev-v4-1 の記録（recorded）と現在のコードのハッシュが"
                                    + ("一致する" if v4 == dev_v4 else "一致しない") + "ため、同じ本文と推測"},
                    "history_selector": {"version": cfg["history_llm"]["prompt_version"], "source": "recorded（版名のみ。本文のハッシュは無い）"},
                    "persona": {"version": "persona-prompt-v1", "source": "recorded（sol-2・sol-3 の meta。sol-1 は meta が無く inferred）"}},
        "communication_handling": [
            {"version": "net-v1", "runs": ["dev-C-scope3-sol-1"], "behavior": "解釈・履歴選択は例外を受けて失敗応答。利用者役の通信例外（OSError）は受けずランナーが終了",
             "source": "log（run_log.md）と、当時の traceback の行（persona.py act → llm_client.chat）。当時のコードの写しは無い（inferred）"},
            {"version": "net-v2", "runs": ["dev-C-scope3-sol-2", "dev-C-scope3-sol-3"], "behavior": "利用者役の OSError を stop_reason=network として記録し、残りを止める",
             "source": "log（run_log.md）。現在のコードと同じ版名は inferred"}],
        "scope_of_change": "net-v1→v2 は失敗時の扱いだけ。プロンプト・設定・規則・候補生成は config の比較で同一（予算値と run_id を除く）",
        "aborted_start": {"what": "2回目の起動の1度目はシェルの変数展開の誤りで引数エラー（開始前に終了）", "api_calls": 0, "source": "log・ledger（該当時刻の呼び出しなし）"},
        "cost": {"source": "ledger（公式単価の推定。実請求ではない）", "completed_usd": round(sum(d["cost_usd"] + d["reserved_usd"] for d in ok), 6),
                 "excluded_usd": round(sum(d["cost_usd"] + d["reserved_usd"] for d in dialogs if not d["in_comparison"]), 6),
                 "reserved_unknown_usd": round(sum(d["reserved_usd"] for d in dialogs), 6)},
        "reconstructed_meta_for_sol_1": {
            "recorded": {"sessions": 7, "dialogs_csv_rows": 6, "config": "config_snapshot.json（7セッション同一）"},
            "log": {"command": "persona_experiment.py --profile evaluation_sol --prompt-version interp-prompt-v4 --personas P2_open_center,P4_shade_temporary,"
                    "P1_shade_reader,P5_implicit_shade --layouts L3_two_trees --conditions（4条件） --trials 1 --max-turns 10 --approve-cost-usd 1.45 --block-min-usd 0.45"},
            "inferred": {"personas_version": "personas-v1（ファイルは変更していない）", "max_turns": "10（コマンドより）"},
            "unknown": ["終了時点で未開始だったブロックの記録（meta の not_run）は書かれていない"]},
        "dialogs": dialogs}
    for d in dialogs:
        man["settings"]["budget_usd_total_by_run"][d["run"]] = json.loads(
            (E / d["run"] / "sessions" / d["dialog_id"].replace("/", "__") / "config_snapshot.json").read_text(encoding="utf-8"))["config"]["api"]["budget_usd_total"]
    out = E / "dev-C-manifest.json"
    out.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: man[k] for k in ("completed", "excluded", "grid_complete", "same_config_except_budget_and_run_id", "cost")}, v4 == dev_v4)
    print([(d["dialog_id"], d["api_errors"], d["events"]) for d in dialogs if not d["in_comparison"]])


main()
