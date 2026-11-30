"""発話解釈の人手期待ラベル比較（doc/research/interp_gold_v1.json）。

使い方:
  ルール解釈器: python3 analysis/interp_eval.py --interpreter rule --split all
  実LLM（.env を読むため master-moc 環境）:
    /opt/miniconda3/envs/master-moc/bin/python analysis/interp_eval.py --interpreter llm --profile connectivity_luna --split dev
出力: doc/research/interp_eval/<run_id>/results.csv, summary.json
プレビュー文脈は構造化指示で作る（被評価の解釈器に依存しない）。LLM失敗は provider_error として記録し、ルールへ切り替えない。
"""
import argparse
import csv
import json
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import apply_api_profile, ledger_path, load_config    # noqa: E402
from plaza_backend.interpreter import MockInterpreter                             # noqa: E402
from plaza_backend.llm_client import Ledger                                       # noqa: E402
from plaza_backend.llm_interpreter import LLMInterpreter, ProviderError           # noqa: E402
from plaza_backend.session import SessionService                                  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
GOLD = ROOT / "doc" / "research" / "interp_gold_v1.json"
SCENE = ROOT / "doc" / "examples" / "scene.example.json"


def context_for(pending, tmp):
    if not pending:
        return None
    svc = SessionService(load_config(), tmp)
    sid = svc.create_session(json.loads(SCENE.read_text(encoding="utf-8")))["session_id"]
    intent = {"action": pending["action"], "resolved_target_ids": [pending["target"]]}
    if pending.get("reference"):
        intent["reference_type_id"] = pending["reference"]
    r = svc.propose(sid, {"base_scene_revision": 0, "selected_ids": [pending["target"]], "intent": intent})
    p = r["proposal"]
    return {"pending": {"proposal_id": p["proposal_id"], "intent": p["intent"]}}, svc.state(sid)["scene"]


def normalize(r):
    e = r.get("edit") or {}
    return {"status": "withdraw" if r.get("withdraw") else r["status"], "action": e.get("action"),
            "relation": e.get("relation_id"), "targets": e.get("resolved_target_ids"),
            "relative": bool(e.get("relative_to_preview")) if e else None,
            "evidence": sorted([[x["feature_id"], x["polarity"], x["scope"]] for x in r.get("evidence", [])]),
            "temporary": r.get("temporary_purpose")}


def compare(exp, got, interp_kind):
    fields = {}
    for k, v in exp.items():
        if k == "temporary":
            if interp_kind == "rule":
                fields[k] = None          # ルール解釈器はこの項目を持たない（評価対象外）
                continue
            fields[k] = bool(got.get("temporary")) == v
        elif k == "status":
            fields[k] = got["status"] in (v if isinstance(v, list) else [v])
        elif k == "evidence":
            fields[k] = sorted(v) == got["evidence"]
        else:
            fields[k] = got.get(k) == v
    scored = [x for x in fields.values() if x is not None]
    return all(scored), fields


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--interpreter", choices=["rule", "llm"], required=True)
    ap.add_argument("--profile")
    ap.add_argument("--split", default="dev", choices=["dev", "test", "all"])
    ap.add_argument("--ids", help="カンマ区切りで項目を限定（少数確認用）")
    ap.add_argument("--run-id")
    a = ap.parse_args()
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    items = [i for i in gold["items"] if a.split == "all" or i["split"] == a.split]
    if a.ids:
        keep = set(a.ids.split(","))
        items = [i for i in items if i["id"] in keep]
    run_id = a.run_id or f"interp-{a.interpreter}-{a.profile or 'rule'}-{a.split}-{time.strftime('%Y%m%d-%H%M%S')}"
    base = load_config()
    if a.interpreter == "llm":
        cfg = apply_api_profile(base, a.profile, run_id=run_id)
        interp = LLMInterpreter(cfg)
    else:
        cfg = base
        interp = MockInterpreter(cfg)
    scene0 = SessionService(base, tempfile.mkdtemp()).create_session(json.loads(SCENE.read_text(encoding="utf-8")))["scene"]
    rows = []
    for it in items:
        with tempfile.TemporaryDirectory() as tmp:
            ctx, scene = (context_for(it["pending"], tmp) if it["pending"] else (None, scene0))
            t0 = time.perf_counter()
            try:
                r = interp.interpret(scene, it["utterance"], it["selected"], context=ctx)
                got = normalize(r)
                meta = r.get("llm_meta") or {}
                err = ""
            except ProviderError as e:
                got = {"status": "provider_error", "action": None, "relation": None, "targets": None, "relative": None,
                       "evidence": [], "temporary": None}
                meta, err = {}, str(e)[:200]
            ok, fields = compare(it["expected"], got, a.interpreter)
            rows.append({"id": it["id"], "split": it["split"], "category": it["category"], "utterance": it["utterance"],
                         "correct": ok, **{f"ok_{k}": v for k, v in fields.items()},
                         "got": json.dumps(got, ensure_ascii=False), "expected": json.dumps(it["expected"], ensure_ascii=False),
                         "notes": json.dumps(r.get("normalized", []) if not err else [], ensure_ascii=False),
                         "error": err, "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                         "cost_usd": meta.get("cost_usd"), "attempts": meta.get("attempts"),
                         "raw": (meta.get("raw_response") or "")[:600]})
    out = ROOT / "doc" / "research" / "interp_eval" / run_id
    out.mkdir(parents=True, exist_ok=True)
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(out / "results.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    by_cat = defaultdict(lambda: [0, 0])
    for r in rows:
        by_cat[r["category"]][0] += r["correct"]
        by_cat[r["category"]][1] += 1
    cost = None
    if a.interpreter == "llm":
        recs = [x for x in Ledger(ledger_path(cfg), cfg["api"]).records() if x.get("run_id") == run_id]
        cost = {"calls": len(recs), "cost_usd": round(sum(x.get("cost_usd") or 0 for x in recs), 6),
                "prompt_tokens": sum(x.get("prompt_tokens") or 0 for x in recs),
                "completion_tokens": sum(x.get("completion_tokens") or 0 for x in recs),
                "reasoning_tokens": sum(x.get("reasoning_tokens") or 0 for x in recs)}
    summary = {"run_id": run_id, "interpreter": a.interpreter, "profile": a.profile, "split": a.split,
               "model": cfg["roles"]["interpreter"]["model"] if a.interpreter == "llm" else None,
               "prompt_version": cfg["llm"]["prompt_version"] if a.interpreter == "llm" else cfg["interpreter"]["id"],
               "n": len(rows), "correct": sum(r["correct"] for r in rows),
               "by_category": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_cat.items())},
               "incorrect_ids": [r["id"] for r in rows if not r["correct"]], "api": cost,
               "gold": gold["version"]}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
