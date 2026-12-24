"""pw-dev-v28 の実送信の入口（B 単独の技術予備・FH と B の本比較）。既定は送信無効。

  設計の保存（送信なし）  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v28_real.py design  <pilot|main>
  承認記録の作成（なし）  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v28_real.py approve <pilot|main>     （開始条件の記録が全て満たされた時だけ。main は予備の移行判定に合格した時だけ。一度だけ書く）
  実行・中断後の再開      env -u PLAZA_API_DISABLED PLAZA_STEP2_REAL_API=<実行 ID> python analysis/spatial_step2_pw_v28_real.py run <pilot|main>
  状態の確認（送信なし）  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v28_real.py status <pilot|main>
  通しの練習              PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v28_real.py child <保存先> <設定の JSON>

実行の表示には、対話の終わり方・配置・発話を出さない（初発の希望の一覧を固定する前に結果を見ないため）。詳しい結果は campaign_result.json に残る。
旧スクリプトの読み込みが送信禁止の既定値を入れ直すので、起動の時の環境を先に控え、run の時だけ読み込みの後に戻す。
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
import spatial_step2_pw_v28 as M  # noqa: E402
import spatial_step2_pw_v28_sim as SM  # noqa: E402
import spatial_step2_pw_report  # noqa: E402,F401  描画の時に遅れて読み込まれ、送信禁止の既定値を入れ直す旧スクリプト。許可の判定より前に読み込んでおく
import spatial_step2_pw_v3_report  # noqa: E402,F401  〃

sys.argv = _ARGV
CT, S17, V = SM.CT, SM.S17, M.V
RUN_IDS = {"pilot": "nd28-pilot-20261223a", "main": "nd28-main-20261223a"}
PLANS = {"pilot": [["N1x3_p1", ["B"]]], "main": [["N1x3_r1", ["FH", "B"]], ["N1x5_r1", ["B", "FH"]], ["N1x3_r2", ["B", "FH"]], ["N1x5_r2", ["FH", "B"]]]}      # prereg_v28.json の pilot・main と同じ（ready で照合する）
AP_DIR = M.PROT / "approvals"
READY = {"pilot": M.RUN28 / "v4" / "v4_ready.json", "main": M.RUN28 / "v5" / "v5_pilot.json"}
real_dir = lambda unit: M.OUT28 / "runs" / RUN_IDS[unit]  # noqa: E731
approval_path = lambda unit: AP_DIR / f"approval_{unit}_{RUN_IDS[unit]}.json"  # noqa: E731
QUOTE = {"pilot": "この指示により、以下の範囲を条件付きで承認します。 ・B単独予備1対話　最大44論理呼出し、88試行、追加3.00米ドル （…）両単位間で残額を流用しません。",
         "main": "この指示により、以下の範囲を条件付きで承認します。 （…）・予備合格後のFH・B本比較8対話　最大296論理呼出し、592試行、追加24.00米ドル （…）両単位間で残額を流用しません。"}


def real_requested(run_id):
    """起動の時の環境だけで決める（読み込みで入れ直された値は見ない）。"""
    return not _ENV["PLAZA_API_DISABLED"] and _ENV["PLAZA_STEP2_REAL_API"] == run_id


def restore_env(run_id):
    if not real_requested(run_id):
        raise SystemExit("実送信は無効（PLAZA_STEP2_REAL_API が実行 ID と一致し、PLAZA_API_DISABLED が未設定の時だけ動く）。何も書かず、送っていない")
    os.environ.pop("PLAZA_API_DISABLED", None)
    os.environ["PLAZA_STEP2_REAL_API"] = run_id


def assert_enabled():
    if os.environ.get("PLAZA_API_DISABLED"):
        raise SystemExit("組み立ての間に送信禁止が入れ直された。何も書かず、送っていない")


def prior_of(unit):
    return [RUN_IDS["pilot"]] if unit == "main" else []


def build(unit, approval=None):
    return SM.Sim28(real_dir(unit), unit, "real", approval, plan=PLANS[unit], run_id=RUN_IDS[unit], prior_runs=prior_of(unit))


def design_row(s):
    return {"kind": "execution_design_v28", "unit": s.unit, "run_id": s.run_id, "design_sha256": s.design["design_sha256"], "conditions_sha256": s.control.sha256, "caps": s.design["caps"], "budget_rule": s.design["budget_rule"], "plan": PLANS[s.unit], "conditions": s.cond}


def cmd_design(unit):
    s = build(unit)
    p, d = AP_DIR / f"design_{unit}.json", design_row(s)
    if p.exists() and V.load(p)["design_sha256"] != d["design_sha256"]:
        p = p.with_name(f"design_{unit}.{s.design['design_sha256'][:8]}.json")
    if not p.exists():
        M.check_normal(json.dumps(d, ensure_ascii=False, default=str), "design", p.name)
        V.jdump(p, d)
    print(json.dumps({"unit": unit, "run_id": s.run_id, "design_sha256": s.design["design_sha256"], "path": M.rel_root(p), "run_dir_exists": real_dir(unit).exists()}, ensure_ascii=False))
    return s


def approval_checks(unit):
    """承認記録を作る前の照合。戻り値: (組み立て, 開始条件の記録のパス, 記録, 問題)。"""
    rp = M.latest(READY[unit])
    r = V.load(rp) if rp else None
    s, bad = build(unit), []
    if not r or not r.get("all_ok"):
        bad.append("開始条件（main は予備の移行判定）の記録がないか、満たされていない")
    else:
        if (r.get("design_sha256") or {}).get(unit) not in (None, s.design["design_sha256"]) or r.get("implementation_version") != s.cond["identity"]["implementation_version"]:
            bad.append("設計・実行版が、開始条件の確認の時と違う")
        st = S17.prefix_state(SM.REAL_LEDGER, 10 ** 9)
        if (st["rows"], st["sha256"]) != (r["ledger"]["rows"], r["ledger"]["sha256"]):
            bad.append("実台帳が、開始条件の確認の時と違う")
        if float(r["estimate"]["total_usd"]) >= 30 or float(r["estimate"]["unit_usd"][unit]) > CT.UNIT_LIMITS28[unit]["approved_usd"]:
            bad.append("見込額が、停止の条件か単位の上限を超える")
    if s.cond["identity"]["criteria_sha256"] == "not_fixed_yet":
        bad.append("評価の仕様が固定されていない")
    if real_dir(unit).exists() or approval_path(unit).exists():
        bad.append("実行の保存先か、この実行 ID の承認記録がすでにある。上書き・再利用しない")
    if any(x.get("run_id") == s.run_id for x in SM.rows(SM.REAL_LEDGER)):
        bad.append("実台帳に同じ実行 ID の行がある")
    return s, rp, r, bad


def cmd_approve(unit):
    s, rp, r, bad = approval_checks(unit)
    if bad:
        raise SystemExit("承認記録を作らない: " + "; ".join(bad))
    rec = SM.approval_record28(s.design, SM.REAL_LEDGER, 10 ** 9, mock=False, approved_by="利用者（2026-12-23 の pw-dev-v28 の依頼【6】の条件付き承認。実行側が開始条件を確認して記録した）", approved_at=M.now(), quote=QUOTE[unit])
    rec.update(target=PLANS[unit], logical_calls=s.design["caps"]["logical_calls"], ready_record={"path": M.rel_root(rp), "sha16": M.file_sha16(rp)}, estimate=r["estimate"], git_head=subprocess.run(["git", "-C", str(M.ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip())
    bad, _ = build(unit, rec).gate.problems(set())                       # 承認記録を書く前に、実行の時と同じ照合に通す
    if bad:
        raise SystemExit("作った承認記録が照合に合わない。書かない: " + "; ".join(bad[:4]))
    M.check_normal(json.dumps(rec, ensure_ascii=False, default=str), "approval", approval_path(unit).name)
    AP_DIR.mkdir(parents=True, exist_ok=True)
    with open(approval_path(unit), "x", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, indent=1, default=str) + "\n")
    print(json.dumps({"approval": approval_path(unit).name, "ledger_rows": rec["ledger_rows_at_approval"], "ledger_usd": rec["ledger_at_approval_usd"], "caps": s.design["caps"]}, ensure_ascii=False))


def brief(r, s):
    """画面に出す要約。対話の終わり方・内容は出さない（技術的に終わった数だけ）。"""
    tech = ("technical_failure", "billing_unknown")
    d = r.get("dialogues") or {}
    return {"unit": s.unit, "stage": r.get("stage"), "halted": (r.get("halted") or {}).get("reason"), "n_planned": sum(len(m) for _, m in s.plan), "n_ended": len(d), "n_technical_incomplete": sum(1 for x in d.values() if x.get("reason") in tech or x.get("class") in tech), "not_started": len(r.get("not_started") or []),
            "totals": r.get("totals")}


def cmd_run(unit):
    run_id = RUN_IDS[unit]
    restore_env(run_id)
    if not approval_path(unit).exists():
        raise SystemExit("実の承認記録がない。何も書かず、送っていない")
    s = build(unit, V.load(approval_path(unit)))
    bad, _ = s.gate.problems(s.known())
    if bad:
        raise SystemExit("承認・設計・台帳の照合に合わない。何も書かず、送っていない: " + "; ".join(bad[:4]))
    assert_enabled()
    t0, at = time.time(), M.now()
    r = s.run()
    out = dict(brief(r, s), started_at=at, sec=round(time.time() - t0, 1), support_sec=[[k["nid"], k["sec"]] for k in s.keep])
    if real_dir(unit).exists() and r.get("stage") == "run":
        M.check_normal(json.dumps(out, ensure_ascii=False, default=str), "run_time", unit)
        with open(real_dir(unit) / "run_time.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(out, ensure_ascii=False, default=str) + "\n")
    print(json.dumps(out, ensure_ascii=False, default=str))


def cmd_status(unit):
    """進み具合（試行・費用・終わった対話の数だけ）。読むだけ。"""
    d = real_dir(unit)
    j = SM.rows(d / "ledgers/journal.jsonl")
    st = [V.load(p) for p in sorted((d / "states").glob("*_state.json")) if "_checkpoint_" not in p.name] if d.exists() else []
    print(json.dumps({"unit": unit, "exists": d.exists(), "halt": (d / "halt.json").exists(), "n_sent": sum(1 for r in j if r.get("status") == "send_begin"), "settled_usd": round(sum(float(r.get("settled_usd") or 0) for r in j if r.get("status") == "settled"), 6),
                      "billing_unknown": sum(1 for r in j if r.get("status") == "billing_unknown"), "invalid_or_empty": sum(1 for r in j if r.get("status") in ("invalid_output", "no_output")), "dialogues": [[x["dialogue"], x["method"], len(x["proposals"]), bool(x.get("terminated"))] for x in st]}, ensure_ascii=False))


def child_main(run_dir, o):
    """通しの練習（別プロセス。中断・再開の対照にも使う）。"""
    import spatial_step2_pw_v28_integ as IG
    unit, sc = o.pop("unit"), o.pop("script")
    t0 = time.time()
    s = SM.Sim28(run_dir, unit, "fake", None, dict(o, plan=o.get("plan") or PLANS[unit]), IG.SCRIPTS[sc], IG.textmap())
    s.fh_mock = lambda: IG.fh_mock(s.E["sc"], o.get("fh_plan"))
    IG.prepare(s, o)
    r = s.run()
    print(json.dumps({"halted": (r.get("halted") or {}).get("reason"), "stage": r.get("stage"), "dialogues": r["dialogues"], "not_started": r["not_started"], "totals": r.get("totals"), "sec": round(time.time() - t0, 1), "support_sec": [k["sec"] for k in s.keep], "recover": r.get("recover"), "problems": r.get("problems"),
                      "scan": {k: v for k, v in s.saved_scan().items() if k != "unexplained"}, "disabled_kept": os.environ.get("PLAZA_API_DISABLED"), "brief": brief(r, s), "n_http": sum(s.http.n.values()) if getattr(s, "http", None) else 0}, ensure_ascii=False, default=str))


if __name__ == "__main__":
    a = _ARGV[1:]
    if len(a) >= 3 and a[0] == "child":
        child_main(a[1], json.loads(a[2]))
    elif len(a) == 2 and a[0] in ("design", "approve", "run", "status") and a[1] in RUN_IDS:
        {"design": cmd_design, "approve": cmd_approve, "run": cmd_run, "status": cmd_status}[a[0]](a[1])
    else:
        raise SystemExit(__doc__)
