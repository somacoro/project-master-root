"""抽出段階の診断: ペルソナ対話の発話（開発用・ラベル案つき）を、当時の文脈（配置・選択・直前の案）で解釈器に入れ直し、
応答全文・検証で破棄された根拠・一時的フラグを保存する。対話は進めない（1発話1呼び出し）。

費用の見積りだけ（APIを呼ばない・既定）: python3 analysis/interp_dev_replay.py
実行（承認後のみ）: /opt/miniconda3/envs/master-moc/bin/python analysis/interp_dev_replay.py --run --profile evaluation_sol \\
    --approve-cost-usd 0.5 --run-id <新しいID>
仕様: doc/research/extraction_diagnosis_spec_2026-11-25.md。ラベルは人手確認前の下書き（正解と呼ばない）。
"""
import argparse
import copy
import csv
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from extraction_scoring import score                                          # noqa: E402
from persona_reconstruct import Rebuilder, load_run                           # noqa: E402
from plaza_backend import temporality                                         # noqa: E402
from plaza_backend.config import apply_api_profile, ledger_path, load_config   # noqa: E402
from plaza_backend.llm_client import Ledger, estimate_tokens                   # noqa: E402
from plaza_backend.llm_interpreter import SYSTEM_PROMPT, LLMInterpreter, ProviderError   # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MAX_APPROVED_USD = 0.50          # 診断Aの許可額（これより大きい指定は受け付けない）
MAX_CONSECUTIVE_ERRORS = 3
LABELS = ROOT / "doc" / "research" / "state_formation" / "utterance_labels_draft_v2.csv"


def contexts(run="eval-persona-sol-1"):
    """ラベルのある発話ごとの (label, scene, selected, pending)。scene は当時の確定配置、pending は直前の案。"""
    labels = {(x["dialog_id"], int(x["turn"])): x for x in csv.DictReader(open(LABELS, encoding="utf-8-sig"))}
    rows, by = load_run(run)
    rb = Rebuilder()
    out = []
    for did, turns in by.items():
        if not any(k[0] == did for k in labels):
            continue
        d = rb.dialog(did, turns)
        acc = {a["turn"]: a["after"] for a in d["accepted"]}
        X, pend = d["initial_scene"], None
        for t in d["turns"]:
            if (did, t["turn"]) in labels:
                out.append((labels[(did, t["turn"])], copy.deepcopy(X), [t["selected"]] if t["selected"] else [],
                            copy.deepcopy(pend)))
            if t["status"] == "proposed":
                edit = rb.interp.interpret(X, None, [], t["intent"])["edit"]
                pend = {"proposal_id": f"replay-t{t['turn']}", "intent": edit}
            elif t["status"] == "withdrawn" or t["decision"] in ("accept", "reject"):
                pend = None
            X = acc.get(t["turn"], X)
    return out


def one(lab, scene, sel, pend, interp, icfg):
    """1発話1回の診断。入力文脈・全試行の生応答・検証前後・経路・一時的判定・費用を1行にまとめる。"""
    expected = json.loads(lab["expected_json"])
    row = {"item_id": lab["item_id"], "dialog_id": lab["dialog_id"], "turn": lab["turn"], "utterance": lab["utterance"],
           "label": {"expected": expected, "op_categories": lab["op_categories"], "temporary": lab["temporary"],
                     "label_status": lab["label_status"], "human_check": lab["human_check"]}}
    interp.call_meta = {"dialog": lab["dialog_id"], "turn": lab["turn"], "diagnosis_item": lab["item_id"]}
    interp.last_attempts, interp.last_payload = [], None
    stop = None
    try:
        r = interp.interpret(scene, lab["utterance"], sel, None, {"pending": pend} if pend else None)
        trace = r["evidence_trace"]
        final = []
        for e in r["evidence"]:
            j = temporality.judge(lab["utterance"], e["source_span"], icfg, bool(r.get("temporary_purpose"))) \
                if e["scope"] == "general" else (None, None)
            final.append({k: e[k] for k in ("feature_id", "polarity", "source_span", "scope")} | {"temporal_judgement": j[0],
                                                                                                 "temporal_reason": j[1]})
        row.update(status=r["status"], error_code=r.get("error_code"), message=r.get("message"),
                   edit=(r["edit"] or {}).get("relation_id"), raw_evidence_trace=trace, evidence_after_validation=final,
                   # セッションは失敗応答では根拠を記録しない（経路による喪失）
                   recorded_by_session=r["status"] in ("ok", "clarification_required") and not r.get("withdraw"),
                   temporary_flag=bool(r.get("temporary_purpose")), edit_exception=r.get("edit_exception"),
                   retractions=r.get("retractions"), unhandled=r.get("unhandled"),
                   score=score(lab["utterance"], expected, trace, r["evidence"]))
    except ProviderError as e:
        row.update(status="provider_error", message=str(e)[:300], score=score(lab["utterance"], expected, [], [], responded=False))
        stop = "budget" if str(e).startswith("budget") or "呼び出し上限" in str(e) else "error"
    except Exception as e:               # 検証側の想定外。1発話の失敗で全体を止めない
        row.update(status="internal_error", message=repr(e)[:300], score=score(lab["utterance"], expected, [], [], responded=False))
        stop = "error"
    row["attempts"] = interp.last_attempts
    row["input_context"] = interp.last_payload["messages"][1]["content"] if interp.last_payload else None
    return row, stop


def run(items, interp, sink, icfg):
    """1発話1回。sink(row) に1件ずつ渡す（途中停止でも残る）。戻り値 (実行済みID, 未実行ID, 停止理由)。"""
    done, errs = [], 0
    for i, (lab, scene, sel, pend) in enumerate(items):
        row, stop = one(lab, scene, sel, pend, interp, icfg)
        if stop == "budget" and not row["attempts"]:        # 呼び出し前に止まった発話は未実行
            return done, [x[0]["item_id"] for x in items[i:]], row["message"]
        sink(row)
        done.append(lab["item_id"])
        errs = errs + 1 if stop == "error" else 0
        if stop == "budget" or errs >= MAX_CONSECUTIVE_ERRORS:
            return done, [x[0]["item_id"] for x in items[i + 1:]], row["message"]
    return done, [], None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--profile", default="evaluation_sol")
    ap.add_argument("--approve-cost-usd", type=float)
    ap.add_argument("--run-id")
    a = ap.parse_args()
    items = contexts()
    cfg = apply_api_profile(load_config(), a.profile, run_id=a.run_id)
    price = cfg["api"]["pricing_per_1m"][cfg["llm"]["model"]]
    interp = LLMInterpreter(cfg)
    led = Ledger(ledger_path(cfg), cfg["api"])
    used = led.totals()["cost_usd"]
    old = [x for x in led.records() if x.get("run_id") == "eval-persona-sol-1" and x["role"] == "interpreter"]
    per = sum(x["cost_usd"] for x in old) / max(1, len(old))
    est_in = sum(estimate_tokens(interp._request(s, l["utterance"], sel, p), cfg["api"]["bytes_per_token_estimate"]) for l, s, sel, p in items)
    worst = (est_in * price["input"] + len(items) * cfg["roles"]["interpreter"]["max_completion_tokens"] * price["output"]) / 1e6
    print(json.dumps({"utterances": len(items), "model": cfg["llm"]["model"], "ledger_used_usd": round(used, 4),
                      "total_cap_usd": cfg["api"]["budget_usd_total"], "estimate_usd_from_measured_mean": round(per * len(items), 3),
                      "worst_case_usd": round(worst, 3), "executed": bool(a.run)}, ensure_ascii=False))
    if not a.run:
        return
    if not (a.approve_cost_usd and a.run_id) or a.approve_cost_usd > MAX_APPROVED_USD:
        sys.exit(f"--approve-cost-usd（{MAX_APPROVED_USD} 以下）と --run-id が必要")
    out = ROOT / "doc" / "research" / "state_formation" / a.run_id
    if out.exists():
        sys.exit(f"{out} は既にある")
    # 既存の総額上限と今回上限の小さい方（広げない）。台帳が再試行・不明な課金も含めて判定する
    cap = min(cfg["api"]["budget_usd_total"], used + a.approve_cost_usd)
    cfg["api"]["budget_usd_total"] = cap
    interp = LLMInterpreter(cfg)
    out.mkdir(parents=True)
    meta = {"run_id": a.run_id, "model": cfg["llm"]["model"], "prompt_version": cfg["llm"]["prompt_version"],
            "system_prompt_sha256": hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest(), "system_prompt": SYSTEM_PROMPT,
            "config_version": cfg["config_version"], "role_settings": {k: cfg["roles"]["interpreter"].get(k) for k in
                                                                       ("model", "reasoning_effort", "max_completion_tokens", "json_mode", "temperature")},
            "max_retries": cfg["llm"]["max_retries"], "temporary_scope_version": temporality.VERSION, "labels": LABELS.name,
            "labels_sha256": hashlib.sha256(LABELS.read_bytes()).hexdigest(), "approve_cost_usd": a.approve_cost_usd,
            "ledger_used_before_usd": used, "effective_total_cap_usd": cap, "profile": a.profile, "command": " ".join(sys.argv)}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    def sink(row):
        with open(out / "responses.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    done, undone, why = run(items, interp, sink, cfg["interpreter"])
    recs = [x for x in Ledger(ledger_path(cfg), cfg["api"]).records() if x.get("run_id") == a.run_id]
    meta.update(done=len(done), not_run=undone, stop_reason=why, api={
        "calls": len(recs), "errors": sum(x["status"] != "ok" for x in recs), "cost_usd": round(sum(x.get("cost_usd") or 0 for x in recs), 6),
        "cost_reserved_usd": round(sum(x.get("cost_reserved_usd") or 0 for x in recs), 6),
        "prompt_tokens": sum(x.get("prompt_tokens") or 0 for x in recs), "completion_tokens": sum(x.get("completion_tokens") or 0 for x in recs),
        "reasoning_tokens": sum(x.get("reasoning_tokens") or 0 for x in recs), "cached_tokens": sum(x.get("cached_tokens") or 0 for x in recs)})
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"done": len(done), "not_run": len(undone), "stop_reason": why, "api": meta["api"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
