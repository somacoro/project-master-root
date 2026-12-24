"""pw-dev-v28: 本比較の終了時点の台帳・原結果・実行版を固定する（送信しない・読むだけ）。後続の版が実台帳に行を足しても、v28 の台帳の照合をこの時点の範囲だけでやり直せるようにする。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v28_close.py          … verification/close_state_v28.json を一度だけ書く
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v28_close.py verify   … 今の台帳・原結果・実行版を、固定した記録と比べる（書かない）
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v28 as M  # noqa: E402

sys.argv = _ARGV
V, ROOT, PROT, RUN28, OUT28 = M.V, M.ROOT, M.PROT, M.RUN28, M.OUT28
PATH = RUN28 / "verification" / "close_state_v28.json"
REAL_RUNS = ("nd28-pilot-20261223a", "nd28-main-20261223a")
LIMIT = 5_000_000


def ledger_lines():
    led = ROOT / V.load(PROT / "start_state_pw_v28.json")["ledger"]["path"]
    return [x for x in led.read_bytes().splitlines(keepends=True) if x.strip()]


def ledger_part(lines, start, end):
    """開始時の行数から終了時の行数までの範囲だけを数える。"""
    runs = {}
    for r in map(json.loads, lines[start:end]):
        x = runs.setdefault(str(r.get("run_id")), {"rows": 0, "usd": 0.0, "reserved_usd": 0.0})
        x["rows"] += 1
        x["usd"] = round(x["usd"] + float(r.get("cost_usd") or 0), 10)
        x["reserved_usd"] = round(x["reserved_usd"] + float(r.get("cost_reserved_usd") or 0), 10)
    return {"start_rows": start, "end_rows": end, "sha256_at_start": hashlib.sha256(b"".join(lines[:start])).hexdigest(), "sha256_at_end": hashlib.sha256(b"".join(lines[:end])).hexdigest(), "runs": runs, "added_usd": round(sum(x["usd"] + x["reserved_usd"] for x in runs.values()), 10)}


def raw_files():
    """実送信の 2 つの実行の保存物（空の排他用ファイルを除く）。評価側・本人役の置き場もパスとハッシュだけを残す。"""
    fs = [p for r in REAL_RUNS for p in sorted((OUT28 / "runs" / r).rglob("*")) if p.is_file() and p.name not in (".run.lock", ".progress.lock")]
    return {str(p.relative_to(OUT28)): [p.stat().st_size, V.file_sha(p)] for p in fs}


def impl_files():
    pk = HERE.parent / "plaza_backend" / "consensus_w28"
    return {str(p.relative_to(ROOT)): V.file_sha(p) for p in sorted(pk.glob("*.py")) + [HERE / f"spatial_step2_pw_v28{s}.py" for s in ("", "_sim", "_real")]}


def build():
    ss, lines = V.load(PROT / "start_state_pw_v28.json"), ledger_lines()
    sha = lambda rel: V.file_sha(ROOT / rel) if (ROOT / rel).exists() else None  # noqa: E731
    raw = raw_files()
    return {"run_id": M.RUN_ID, "kind": "close_state（本比較の終了時点の固定）", "saved_at": M.now(), "ledger": dict(ledger_part(lines, ss["ledger"]["rows"], len(lines)), path=ss["ledger"]["path"], start_sha_same=hashlib.sha256(b"".join(lines[:ss["ledger"]["rows"]])).hexdigest() == ss["ledger"]["sha256"]),
            "git_head": {"start": ss["git_head"], "close": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()},
            "older_versions": {"code_changed": [p for p, h in ss["code_sha256"].items() if sha(p) != h], "input_changed": [p for p, h in ss["input_sha256"].items() if sha(p) != h], "n_code": len(ss["code_sha256"]), "n_input": len(ss["input_sha256"])},
            "implementation_version": {r: V.load(OUT28 / "runs" / r / "identity.json")["implementation_version"] for r in REAL_RUNS}, "implementation_files": impl_files(),
            "raw": {"n_files": len(raw), "bytes": sum(x[0] for x in raw.values()), "files": raw}, "raw_over_5MB": {p: x[0] for p, x in raw.items() if x[0] > LIMIT}, "main_record_sha256": V.file_sha(M.latest(RUN28 / "v6" / "v6_main.json")),
            "use": "終了時の照合は、台帳をこの範囲（start_rows〜end_rows）だけで確かめる。end_rows の後の行は後続の版のもので、v28 の実行 ID が混ざっていないことだけを見る"}


def compare(rec):
    """固定した記録と今の状態の比較。戻り値: 項目ごとの真偽と、範囲の後の行の数。"""
    lines, lg = ledger_lines(), rec["ledger"]
    now_ = ledger_part(lines, lg["start_rows"], lg["end_rows"])
    after = [str(json.loads(x).get("run_id")) for x in lines[lg["end_rows"]:]]
    raw = raw_files()
    return {"ledger_range_same": len(lines) >= lg["end_rows"] and all(now_[k] == lg[k] for k in ("sha256_at_start", "sha256_at_end", "runs", "added_usd")), "no_v28_rows_after_close": not set(after) & set(REAL_RUNS),
            "raw_same": raw == {k: list(v) for k, v in rec["raw"]["files"].items()}, "implementation_same": impl_files() == rec["implementation_files"]}, {"rows_now": len(lines), "rows_after_close": len(after), "run_ids_after_close": sorted(set(after))}


def main():
    if len(_ARGV) > 1 and _ARGV[1] == "verify":
        ck, more = compare(V.load(PATH))
        print(json.dumps({"checks": ck, "ok": all(ck.values()), **more}, ensure_ascii=False))
        return
    if PATH.exists():
        raise SystemExit("固定の記録は既にある。上書きしない（verify で比べる）")
    d = build()
    M.check_normal(json.dumps(d, ensure_ascii=False), "close_state", PATH.name)
    PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(PATH, "x", encoding="utf-8") as f:
        f.write(json.dumps(d, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({k: d[k] for k in ("ledger", "git_head", "implementation_version", "raw_over_5MB")} | {"raw": [d["raw"]["n_files"], d["raw"]["bytes"]], "older": {k: (len(v) if isinstance(v, list) else v) for k, v in d["older_versions"].items()}}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
