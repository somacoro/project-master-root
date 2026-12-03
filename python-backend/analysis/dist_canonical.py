"""既存の run（dist-persona-v3.1 以前で正規予定が無いもの）の正規予定と除外対応を作る。版: dist-canonical-v1（2026-12-03、無料）。
  python analysis/dist_canonical.py <run_dir> --trial-start N --trials K [--layout-seed 303] [--write]

- 正規予定 = 指定した試行 × R1〜R6 × 配置 × 4 条件（dist_persona の予定と同じ順）。meta.json の scheduled は実行の履歴として残す。
- 結果の各行（dialogs.csv）と進行記録（progress.jsonl）の run・試行を検証する:
  dialog_id が正規予定に無い、または行の trial 列が dialog_id の試行と違う → excluded_rows（理由つき）。行は消さない。
- 送信前の開始不能（start_blocked_pre_send）: 技術的失敗の行で、その試行の時間帯に、この run の台帳記録（全役割）が 0、
  送受信の記録（record/api_calls.jsonl）にもその対話の記録が 0、行の api_calls も 0 のものだけ。途中まで API を呼んだ失敗・
  課金不明の通信失敗（台帳に記録が残る）は含めない。
- 台帳・記録は読むだけ。--write が無ければ結果を表示するだけで書かない。既に canonical_schedule.json があれば上書きしない。
"""
import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plaza_backend.config import ledger_path, load_config      # noqa: E402
from plaza_backend.llm_client import Ledger                     # noqa: E402
import dist_persona as R                                        # noqa: E402
import dist_sim                                                 # noqa: E402

VERSION = "dist-canonical-v1"


def _jsonl(p):
    p = Path(p)
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if p.exists() else []


def build(run, trial_start, trials, layout_seed=303, personas="R1,R2,R3,R4,R5,R6", conditions=",".join(R.CONDS)):
    run = Path(run)
    lays = dist_sim.layouts(layout_seed, R.PLAN["layouts"])
    full = [f"{p}/{sc['scene_id']}/{c}/t{t}" for t in range(trial_start, trial_start + trials) for p in personas.split(",")
            for sc in lays for c in conditions.split(",")]
    fs = set(full)
    rows = list(csv.DictReader(open(run / "dialogs.csv", encoding="utf-8-sig"))) if (run / "dialogs.csv").exists() else []
    prog = _jsonl(run / "progress.jsonl")
    cfg = load_config()
    led = [x for x in Ledger(ledger_path(cfg), cfg["api"]).records() if x.get("run_id") == run.name]
    rec = _jsonl(run / "record" / "api_calls.jsonl")
    excluded, blocked, checked = [], [], []
    for r in rows:
        did, att = r["dialog_id"], int(r.get("attempt") or 0)
        base = {"dialog_id": did, "attempt": att, "session_id": r.get("session_id"), "trial": r.get("trial"),
                "technical_failure": r.get("technical_failure")}
        if did not in fs or f"t{r.get('trial')}" != did.rsplit("/", 1)[-1]:
            excluded.append({**base, "reason": "not_in_canonical_schedule" if did not in fs else "trial_column_mismatch",
                             "note": "原記録は残す。採点・C0 検査・再開の判定に使わない"})
        if r.get("technical_failure") != "1":
            continue
        st = [p for p in prog if p["dialog_id"] == did and p["status"] == "started" and int(p.get("attempt", 0)) == att]
        dn = [p for p in prog if p["dialog_id"] == did and p["status"] == "done" and int(p.get("attempt", 0)) == att]
        if not st or not dn:
            continue
        t0, t1 = st[-1]["ts"], dn[-1]["ts"]
        in_win = [x for x in led if str(x.get("dialog", "")).startswith(did + "/")
                  and t0 - 1 <= datetime.fromisoformat(x["ts"]).timestamp() <= t1 + 1]
        n_rec = sum(1 for c in rec if str((c.get("context") or {}).get("dialog", "") or (c.get("ledger") or {}).get("dialog", "")).startswith(did))
        ev = {"ledger_records_in_attempt_window": len(in_win), "record_calls_for_dialog_in_run": n_rec,
              "row_api_calls": r.get("api_calls"), "task1_stop": r.get("task1_stop"), "seconds": r.get("seconds")}
        checked.append({**base, **ev})
        if len(in_win) == 0 and n_rec == 0 and str(r.get("api_calls")) in ("0", "0.0"):
            blocked.append({**base, **ev, "reason": "送信前の上限判定で停止（全役割で外部API送信0・モデル応答0）"})
    return {"version": VERSION, "run_id": run.name, "trials": list(range(trial_start, trial_start + trials)), "personas": personas.split(","),
            "layout_seed": layout_seed, "layouts": [sc["scene_id"] for sc in lays], "conditions": conditions.split(","), "scheduled": full,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "created_by": "analysis/dist_canonical.py（既存 run の後付け。原記録は変えない）",
            "meta_scheduled_history": len(json.loads((run / "meta.json").read_text(encoding="utf-8")).get("scheduled") or []),
            "excluded_rows": excluded, "start_blocked_pre_send": blocked, "technical_rows_checked": checked}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--trial-start", type=int, required=True)
    ap.add_argument("--trials", type=int, required=True)
    ap.add_argument("--layout-seed", type=int, default=303)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    c = build(a.run, a.trial_start, a.trials, a.layout_seed)
    p = Path(a.run) / R.CANON
    if a.write:
        if p.exists():
            sys.exit(f"{p} は既にある（上書きしない）")
        p.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in c.items() if k != "scheduled"} | {"scheduled_n": len(c["scheduled"])}, ensure_ascii=False, indent=1))
    return c


if __name__ == "__main__":
    main()
