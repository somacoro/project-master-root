"""抽出と保持範囲の確認（プロンプト版の比較）。仕様: doc/research/scope_v3/spec_2026-11-25.md §5〜6
見積りだけ（既定・APIなし）: python3 analysis/scope_eval.py --set dev --prompt interp-prompt-v3
実行: /opt/miniconda3/envs/master-moc/bin/python analysis/scope_eval.py --set dev --prompt interp-prompt-v3 --run --run-cap 0.2 --run-id <新>
set: dev（代表32件）/ synthetic（合成10件）/ unseen（未見43件。見た後は調整しない）
"""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import budget_guard                                                            # noqa: E402
import interp_dev_replay as R                                                  # noqa: E402
from extraction_scoring import OUTCOMES, scope_result, score                    # noqa: E402
from plaza_backend.config import apply_api_profile, ledger_path, load_catalog, load_config   # noqa: E402
from plaza_backend.llm_client import Ledger                                     # noqa: E402
from plaza_backend.llm_interpreter import PROMPTS, LLMInterpreter               # noqa: E402
from plaza_backend.scene import normalize_scene                                 # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
S3 = ROOT / "doc" / "research" / "scope_v3"
FILES = {"dev": S3 / "labels_dev_v3.csv", "synthetic": S3 / "synthetic_dev_v1.json",
         "unseen": ROOT / "doc" / "research" / "eval_v2" / "extraction_unseen_v2.json"}


def dev_labels():
    return {r["item_id"]: r for r in csv.DictReader(open(FILES["dev"], encoding="utf-8-sig"))}


def items(which):
    """[(label, scene, selected, pending)]。dev は当時の文脈、他は例のシーン。"""
    if which == "dev":
        lab = dev_labels()
        return [({**lab[l["item_id"]], "retractions": []}, sc, sel, p) for l, sc, sel, p in R.contexts() if lab[l["item_id"]]["subset"] == "1"]
    d = json.loads(FILES[which].read_text(encoding="utf-8"))
    scene = normalize_scene(json.loads((ROOT / "doc" / "examples" / "scene.example.json").read_text(encoding="utf-8")), load_catalog(load_config()))
    scene["scene_revision"] = 0
    out = []
    for x in d["items"]:
        pend = None
        if x["pending"]:
            pend = {"proposal_id": "pending", "intent": {"action": x["pending"]["action"], "resolved_target_ids": x["selected_ids"] or ["bench-001"],
                                                         "reference": {"type_id": x["pending"]["reference_type"]} if x["pending"]["reference_type"] else None,
                                                         "requested_scope": "single"}}
        out.append(({"item_id": x["id"], "dialog_id": which, "turn": "1", "utterance": x["utterance"],
                     "expected_json": json.dumps(x["expected"], ensure_ascii=False), "op_categories": x["category"], "temporary": "",
                     "label_status": "unconfirmed_draft", "human_check": "", "edit_exception": x["edit_exception"],
                     "retractions": x["retractions"]}, scene, x["selected_ids"], pend))
    return out


def summarize(rows, labels, prompt):
    """下書きラベルとの対応の件数（正解率ではない）。"""
    req, scope, exc, extra, ret = Counter(), Counter(), Counter(), Counter(), Counter()
    detail = []
    for r in rows:
        lab = labels[r["item_id"]]
        exp = json.loads(lab["expected_json"])
        sc = score(r["utterance"], exp, r.get("raw_evidence_trace") or [], r.get("evidence_after_validation") or [],
                   responded=bool(r.get("raw_evidence_trace") is not None))
        for x in sc["expected"]:
            if x["expected"]["extract"] == "required":
                req[x["outcome"]] += 1
                if x["outcome"] == "kept":
                    scope[f"{x['expected']['retention']}→{x['scope']}:{scope_result(x['expected']['retention'], x['scope'])}"] += 1
                detail.append((r["item_id"], x["expected"]["retention"], x["outcome"], x["scope"]))
        for e in sc["extra"]:
            extra[f"{e['fate']}:{e['scope']}"] += 1
            detail.append((r["item_id"], "余分", e["fate"], json.dumps(e["raw"], ensure_ascii=False)))
        flag = r.get("edit_exception") if prompt == "interp-prompt-v4" else r.get("temporary_flag")
        if lab["edit_exception"] in ("0", "1"):
            exc[f"label={lab['edit_exception']},flag={int(bool(flag))}"] += 1
            if int(bool(flag)) != int(lab["edit_exception"]):
                detail.append((r["item_id"], "例外の不一致", lab["edit_exception"], int(bool(flag))))
        want = {x["feature_id"] for x in (lab.get("retractions") or [])}
        got = {x["feature_id"] for x in (r.get("retractions") or [])}
        if want or got:
            ret["一致" if want == got else ("取りこぼし" if want - got else "余分")] += 1
            if want != got:
                detail.append((r["item_id"], "撤回", sorted(want), sorted(got)))
    sr = Counter(k.rsplit(":", 1)[1] for k in scope.elements())
    return {"utterances": len(rows), "required": {k: req[k] for k in OUTCOMES}, "scope_detail": dict(scope), "scope": dict(sr),
            "extra": dict(extra), "exception_vs_draft": dict(exc), "retractions": dict(ret),
            "status": dict(Counter(r["status"] for r in rows)), "detail": detail}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=list(FILES))
    ap.add_argument("--prompt", required=True, choices=list(PROMPTS))
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--run-cap", type=float)
    ap.add_argument("--run-id")
    a = ap.parse_args()
    its = items(a.set)
    cfg = apply_api_profile(load_config(), "evaluation_sol", run_id=a.run_id)
    cfg["llm"]["prompt_version"] = a.prompt
    led = Ledger(ledger_path(cfg), cfg["api"])
    old = [x for x in led.records() if x.get("run_id") == "diagA-sol-1" and x["status"] == "ok"]
    per = sum(x["cost_usd"] for x in old) / max(1, len(old))
    grow = (len(PROMPTS[a.prompt]) - len(PROMPTS["interp-prompt-v2"])) * 1.0 * 2 / 1e6      # 追加文字≒追加トークンとみなす概算
    est = {"set": a.set, "prompt": a.prompt, "calls": len(its), "estimate_usd": round((per + grow) * len(its), 4),
           "ledger_used_usd": round(led.totals()["cost_usd"], 4), "remaining_of_approval_usd": round(
               json.loads(budget_guard.FILE.read_text())["absolute_cap_usd"] - led.totals()["cost_usd"], 4), "executed": a.run}
    print(json.dumps(est, ensure_ascii=False))
    if not a.run:
        return
    if not (a.run_cap and a.run_id):
        sys.exit("--run-cap と --run-id が必要")
    out = S3 / a.run_id
    if out.exists():
        sys.exit("既にある")
    guard = budget_guard.apply(cfg, a.run_cap)
    interp = LLMInterpreter(cfg)
    out.mkdir(parents=True)
    meta = {**est, **guard, "run_id": a.run_id, "model": cfg["llm"]["model"], "config_version": cfg["config_version"],
            "system_prompt_sha256": hashlib.sha256(PROMPTS[a.prompt].encode()).hexdigest(), "system_prompt": PROMPTS[a.prompt],
            "labels_sha256": hashlib.sha256(FILES[a.set].read_bytes()).hexdigest(), "run_cap_usd": a.run_cap,
            "role_settings": {k: cfg["roles"]["interpreter"].get(k) for k in ("model", "reasoning_effort", "max_completion_tokens")},
            "items": [i[0]["item_id"] for i in its]}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    rows = []

    def sink(row):
        rows.append(row)
        with open(out / "responses.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    done, undone, why = R.run(its, interp, sink, cfg["interpreter"])
    recs = [x for x in led.records() if x.get("run_id") == a.run_id]
    meta.update(done=len(done), not_run=undone, stop_reason=why, api={
        "calls": len(recs), "errors": sum(x["status"] != "ok" for x in recs), "cost_usd": round(sum(x.get("cost_usd") or 0 for x in recs), 6),
        "cost_reserved_usd": round(sum(x.get("cost_reserved_usd") or 0 for x in recs), 6)})
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    sm = summarize(rows, {i[0]["item_id"]: i[0] for i in its}, a.prompt)
    (out / "summary.json").write_text(json.dumps(sm, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"done": len(done), "not_run": len(undone), "stop": why, "api": meta["api"]}, ensure_ascii=False))
    for k, v in sm.items():
        print(k, json.dumps(v, ensure_ascii=False))


if __name__ == "__main__":
    main()
