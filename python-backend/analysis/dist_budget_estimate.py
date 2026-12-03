"""C3 を始める前の再見積もり（dist-budget-estimate-v1、2026-12-03、無料）。結果（成功・S の勝ち負け）は見ない。
  python analysis/dist_budget_estimate.py --basis-run <完了した run> --dialogs 72 --out <json> [--retry-reserve 4]

- 基準: basis-run の台帳記録のうち、技術的失敗なしで1回で完了した対話の 費用・呼び出し・出力トークン（全役割）。
- 保守的な必要量 = 対話数 × 平均 × 1.15 ＋ retry-reserve × 最大（費用は 90% 点ではなく最大で保守的に）。
- 判定: 保守的な必要量が、承認の残り（予算ファイルの起点＋累積承認 − 台帳累計）、運用上限の残り（呼び出し・出力トークン）に
  すべて収まれば feasible。収まらなければ待機（終了コード 3）。超えて実行しない。
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import BACKEND_ROOT, ledger_path, load_config   # noqa: E402
from plaza_backend.llm_client import Ledger                              # noqa: E402

VERSION = "dist-budget-estimate-v1"
DV = BACKEND_ROOT.parent / "doc" / "research" / "distance_v1"


def per_dialog(run, recs):
    rows = list(csv.DictReader(open(Path(run) / "dialogs.csv", encoding="utf-8-sig")))
    clean = [r["dialog_id"] for r in rows if r["technical_failure"] == "0" and str(r["attempt"]) == "0"
             and sum(1 for x in rows if x["dialog_id"] == r["dialog_id"]) == 1]
    agg = {}
    for x in recs:
        if x.get("run_id") != Path(run).name:
            continue
        d = "/".join(str(x.get("dialog", "")).split("/")[:4])
        a = agg.setdefault(d, {"usd": 0.0, "calls": 0, "out": 0})
        a["usd"] += (x.get("cost_usd") or 0) + (x.get("cost_reserved_usd") or 0)
        a["calls"] += 1
        a["out"] += (x.get("completion_tokens") or 0) + (x.get("output_tokens_reserved") or 0)
    return [agg[d] for d in clean if d in agg]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--basis-run", required=True)
    ap.add_argument("--dialogs", type=int, required=True)
    ap.add_argument("--retry-reserve", type=int, default=4)
    ap.add_argument("--margin", type=float, default=1.15)
    ap.add_argument("--budget", default=str(DV / "budget_dist.json"))
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    cfg = load_config()
    b = json.loads(Path(a.budget).read_text(encoding="utf-8"))
    led = Ledger(ledger_path(cfg), cfg["api"])
    recs = led.records()
    tot = led.totals(recs)
    pd = per_dialog(a.basis_run, recs)
    mean = {k: sum(x[k] for x in pd) / len(pd) for k in ("usd", "calls", "out")}
    mx = {k: max(x[k] for x in pd) for k in ("usd", "calls", "out")}
    need = {k: a.dialogs * mean[k] * a.margin + a.retry_reserve * mx[k] for k in mean}
    oc = b.get("operational_caps") or {}
    room = {"usd": b["ledger_at_approval_usd"] + b["approved_additional_usd"] - tot["cost_usd"],
            "calls": oc.get("max_calls_total", cfg["api"]["max_calls_total"]) - tot["calls"],
            "out": oc.get("max_output_tokens_total", cfg["api"]["max_output_tokens_total"]) - tot["output_tokens"]}
    ok = {k: need[k] <= room[k] for k in need}
    res = {"version": VERSION, "basis_run": str(a.basis_run), "basis_dialogs": len(pd), "dialogs": a.dialogs, "margin": a.margin,
           "retry_reserve": a.retry_reserve, "per_dialog_mean": mean, "per_dialog_max": mx, "expected": {k: a.dialogs * mean[k] for k in mean},
           "conservative_need": need, "room": room, "ledger_now": {"usd": tot["cost_usd"], "calls": tot["calls"], "output_tokens": tot["output_tokens"]},
           "fits": ok, "feasible": all(ok.values()),
           "rule": "保守的な必要量（平均×margin＋再試行の予備×最大）が承認の残り・運用上限の残りにすべて収まる場合だけ C3 を始める。結果は見ない"}
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))
    sys.exit(0 if res["feasible"] else 3)


if __name__ == "__main__":
    main()
