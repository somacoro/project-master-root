"""pw-dev-v25 の実送信の入口（I′ 単独の実抽出診断だけ）。既定は送信無効。

  設計の確認（送信なし） PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v25_real.py design
  承認記録の作成         PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v25_real.py approve      （開始条件の確認記録 V25-6 が全て満たされた時だけ）
  実行                   env -u PLAZA_API_DISABLED PLAZA_STEP2_REAL_API=<実行 ID> python analysis/spatial_step2_pw_v25_real.py run
  通しの練習             PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v25_real.py child <保存先>   （同じ組み立てで、127.0.0.1 の受け手・隔離した台帳・模擬承認。認証情報なし）

旧スクリプトの読み込みが送信禁止の既定値を入れ直すので、起動の時の環境を先に控え、run の時だけ読み込みの後に戻す（v24 と同じ）。本人役・FH は呼ばない。
"""
import os
import sys

_ENV = {k: os.environ.get(k) for k in ("PLAZA_API_DISABLED", "PLAZA_STEP2_REAL_API")}            # 他の読み込みより前に控える
_ARGV = sys.argv[:]
import json  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v25 as M  # noqa: E402
import spatial_step2_pw_v25_sim as SM  # noqa: E402
import spatial_step2_pw_report  # noqa: E402,F401  送信禁止の既定値を入れ直す旧スクリプト。許可の判定（restore_env）より前に読み込んでおく
import spatial_step2_pw_v3_report  # noqa: E402,F401  〃

sys.argv = _ARGV
CT, V = SM.CT, M.V
RUN_ID = "nd25-iprime-diag-20261222a"
AP_DIR = M.PROT / "approvals"
READY = M.RUN25 / "v6" / "v6_ready.json"
REAL_DIR = M.OUT25 / "runs" / RUN_ID
APPROVAL = AP_DIR / f"approval_iprime_diag_{RUN_ID}.json"
QUOTE = "この指示文が利用者から実行指示として送られた場合、決定記録の既存のAPI判断の委任条件に基づき、以下の範囲だけを、全開始条件成立後の条件付き実施対象とします。／I′単独の上記5発話／各1論理呼び出し、最大2試行／計5論理呼び出し、最大10試行／追加費用停止上限は合計1.20米ドル"


def real_requested():
    """起動の時の環境だけで決める（読み込みで入れ直された値は見ない）。"""
    return not _ENV["PLAZA_API_DISABLED"] and _ENV["PLAZA_STEP2_REAL_API"] == RUN_ID


def restore_env():
    if not real_requested():
        raise SystemExit("実送信は無効（PLAZA_STEP2_REAL_API が実行 ID と一致し、PLAZA_API_DISABLED が未設定の時だけ動く）。何も書かず、送っていない")
    os.environ.pop("PLAZA_API_DISABLED", None)
    os.environ["PLAZA_STEP2_REAL_API"] = RUN_ID


def build(approval=None):
    return SM.DiagSim25(REAL_DIR, "real", approval, run_id=RUN_ID)


def cmd_design():
    s = build()
    M.check_normal(json.dumps(s.design, ensure_ascii=False, default=str), "design", "design_iprime_diag.json")
    print(json.dumps({"run_id": s.run_id, "design_sha256": s.design["design_sha256"], "conditions_sha256": s.control.sha256, "caps": s.design["caps"], "criteria_sha": s.cond["identity"], "run_dir_exists": REAL_DIR.exists()}, ensure_ascii=False, default=str))


def cmd_approve():
    """承認記録。根拠は 2026-12-22 の v25 の依頼【7】の条件付きの承認と、決定記録の委任条件。開始条件が全て満たされた記録がなければ作らない。"""
    rp = M.latest(READY)
    ready, s = V.load(rp) if rp else None, build()
    if not ready or not ready["start_conditions_all_ok"] or ready["design_sha256"] != s.design["design_sha256"] or ready["implementation_version"] != s.cond["identity"]["implementation_version"]:
        raise SystemExit("開始条件の確認記録がないか、設計・実行版が確認の時と違う。承認記録を作らない")
    if REAL_DIR.exists() or APPROVAL.exists():
        raise SystemExit("実行の保存先か、この実行 ID の承認記録がすでにある。上書き・再利用しない")
    if any(r.get("run_id") == RUN_ID for r in SM.rows(SM.REAL_LEDGER)):
        raise SystemExit("実台帳に同じ実行 ID の行がある")
    st = SM.S24.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9)
    if (st["rows"], st["sha256"]) != (ready["ledger"]["rows"], ready["ledger"]["sha256"]):
        raise SystemExit("実台帳が開始条件の確認の時と違う。承認記録を作らない")
    rec = SM.approval_record25(s.design, SM.REAL_LEDGER, 10 ** 9, mock=False, approved_by="利用者（2026-12-22 の pw-dev-v25 の依頼【7】の条件付きの実施の承認。実行側が開始条件を確認して記録した）", approved_at=M.now(), quote=QUOTE)
    rec.update(target=list(SM.DG.TARGETS25), logical_calls=s.design["caps"]["logical_calls"], ready_sha16=M.file_sha16(rp), git_head=subprocess.run(["git", "-C", str(M.ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip())
    bad, _ = build(rec).gate.problems(set())                               # 書く前に、実行の時と同じ照合に通す
    if bad:
        raise SystemExit("作った承認記録が照合に合わない。書かない: " + "; ".join(bad[:4]))
    M.check_normal(json.dumps(rec, ensure_ascii=False, default=str), "approval", APPROVAL.name)
    AP_DIR.mkdir(parents=True, exist_ok=True)
    with open(APPROVAL, "x", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, indent=1, default=str) + "\n")
    print(json.dumps({"approval": APPROVAL.name, "ledger": st, "caps": s.design["caps"]}, ensure_ascii=False))


def summary(s, r, sec):
    st = s.state() or {}
    return {"run_id": s.run_id, "sec": sec, "halted": r.get("halted"), "terminated": st.get("terminated"), "first_check": st.get("first_check"), "problems": r.get("problems"), "results": {u: {k: x.get(k) for k in ("status", "evidence_class", "n_evidence", "downstream", "failure")} | {"attempts": x.get("attempts")} for u, x in (st.get("results") or {}).items()}}


def cmd_run():
    restore_env()
    if not APPROVAL.exists():
        raise SystemExit("実の承認記録がない。何も書かず、送っていない")
    s = build(V.load(APPROVAL))
    bad, _ = s.gate.problems(s.known())
    if bad:
        raise SystemExit("承認・設計・台帳の照合に合わない。何も書かず、送っていない: " + "; ".join(bad[:4]))
    if os.environ.get("PLAZA_API_DISABLED"):
        raise SystemExit("組み立ての間に送信禁止が入れ直された。何も書かず、送っていない")
    t0 = time.time()
    r = s.run()
    out = summary(s, r, round(time.time() - t0, 1))
    if REAL_DIR.exists():
        M.check_normal(json.dumps(out, ensure_ascii=False, default=str), "run_result", "run_time.json")
        q, n = REAL_DIR / "run_time.json", 1
        while q.exists():
            n += 1
            q = REAL_DIR / f"run_time.{n}.json"
        V.jdump(q, out)
    print(json.dumps(out, ensure_ascii=False, default=str))


def child_main(run_dir):
    """通しの練習。実の実行と同じ組み立て・同じ送信口の処理で、相手だけが 127.0.0.1。"""
    t0 = time.time()
    s = SM.DiagSim25(run_dir, "fake", opts={"port": "loopback", "delay": 0.2})
    r = s.run()
    out = summary(s, r, round(time.time() - t0, 1))
    print(json.dumps(dict(out, disabled_kept=os.environ.get("PLAZA_API_DISABLED"), scan=s.saved_scan()), ensure_ascii=False, default=str))


if __name__ == "__main__":
    a = _ARGV[1:]
    if len(a) == 2 and a[0] == "child":
        child_main(a[1])
    elif len(a) == 1 and a[0] in ("design", "approve", "run"):
        {"design": cmd_design, "approve": cmd_approve, "run": cmd_run}[a[0]]()
    else:
        raise SystemExit(__doc__)
