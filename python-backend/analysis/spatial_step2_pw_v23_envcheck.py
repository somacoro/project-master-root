"""pw-dev-v23: 実送信の入口の、実行中の環境の確認（V23-6b）。接続確認が最初の送信の前で止まった原因（遅れて読み込む旧スクリプトが送信禁止の既定値を入れ直す）の修正を、無送信で確かめる。

envcheck … 接続確認と、FH・B の通し（中断と再開を含む）を、実送信と同じ入口・同じ順番で、127.0.0.1 の受け手・模擬承認・隔離台帳で動かし、許可の判定の後に PLAZA_* の環境変数へ触れた回数と場所を全て記録する。
child    … 上の 1 本（別プロセス）。PLAZA_API_DISABLED は最後まで設定したまま（値を目印に替えるだけ）で、実送信の許可（PLAZA_STEP2_REAL_API）は設定しない。認証情報を読まない
"""
import json
import os
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v23_real as RE  # noqa: E402

sys.argv = _ARGV
MARK = "no-send-check"
TOUCH = []


def watch():
    """許可の判定（restore_env）に当たる時点から後の、PLAZA_* への書き込み・既定値の設定・削除を記録する。値の設定そのものは変えない。"""
    T = type(os.environ)
    old = {k: getattr(T, k) for k in ("__setitem__", "__delitem__", "setdefault", "pop")}

    def wrap(name):
        def f(self, k, *a, **kw):
            if str(k).startswith("PLAZA"):
                TOUCH.append({"op": name, "key": k, "where": [f"{Path(x.filename).name}:{x.lineno}" for x in traceback.extract_stack()[:-1] if "importlib" not in x.filename and Path(x.filename).name != "os.py"][-5:]})
            return old[name](self, k, *a, **kw)
        return f
    for k in old:
        setattr(T, k, wrap(k))


def child(run_dir, o):
    import spatial_step2_pw_v23_exec as XE
    from plaza_backend.consensus_w23 import realport23 as RP
    unit, sc = o.pop("unit"), o.pop("script")
    os.environ["PLAZA_API_DISABLED"] = MARK
    before = set(sys.modules)
    watch()
    s = RE.build(run_dir, unit, "fake", None, o, XE.SCRIPTS[sc], XE.textmap())
    s.fh_mock = lambda: XE.fh_mock(s.E["sc"])
    posts, post = [], RP.RealPort23._post

    def _post(self, url, headers, payload, timeout):
        posts.append(len(TOUCH))                                            # 実の送信口なら、ここで環境をもう一度確かめる
        return post(self, url, headers, payload, timeout)
    RP.RealPort23._post = _post
    r = s.run()
    mods = sorted(m for m in set(sys.modules) - before if getattr(sys.modules[m], "__file__", None) and str(HERE.parent) in str(sys.modules[m].__file__))
    sets_env = [m for m in mods if "PLAZA_API_DISABLED" in Path(sys.modules[m].__file__).read_text(encoding="utf-8")]
    print(json.dumps({"halted": r["halted"], "dialogues": r["dialogues"], "n_posts": len(posts), "n_posts_after_touch": sum(1 for x in posts if x), "touches": TOUCH[:10], "n_touches": len(TOUCH), "flag_at_end": os.environ.get("PLAZA_API_DISABLED"), "late_modules": mods, "late_modules_with_flag": sets_env}, ensure_ascii=False, default=str))


COND = {
    "request": "【5】・【7】（無送信で完了できる作業）", "purpose": "接続確認が最初の送信の前で止まった原因を直した入口で、許可の判定の後に送信禁止の変数へ触れる処理が、接続確認・予備実験・再開のどの経路にも残っていないことを、送信せずに確かめる",
    "fix": "配置図の描画の時に遅れて読み込まれる旧スクリプト 2 本を、入口の読み込みの時（許可の判定より前）に読み込む。送信の直前の環境の再確認は残す（実行中に送信禁止になれば、今回と同じく止まる）",
    "runs": {"before": "直す前の入口での同じ記録（接続確認・予備実験の通し。条件を書く前の一時領域での原因調べ）", "C": "接続確認の通し", "A": "予備実験の通し（FH → B。V23-4 の A と同じ台本・同じ条件）", "F": "FH の対話を巡 1 で中断し、別プロセスで再開"},
    "criteria": ["N1 直す前の入口では、送信の前に送信禁止の変数へ触れる処理があり、接続確認の 3 送信が全て拒否される状態になる（停止の再現）", "N2 直した入口では、C・A・F の全ての送信の時点で、触れた回数が 0。最後まで 0", "N3 直した入口の A の最終の本文のハッシュと終わり方が、V23-4 の A と同じ（送る内容を変えていない）",
                 "N4 送信の許可がない時は、直した入口も何も書かず送らずに終わる", "N5 実台帳が開始時と同じで、止まった実行の保存物が変わっていない。確認は全て、送信禁止の変数を設定したまま・実送信の許可なし・127.0.0.1 の受け手で行う"],
    "not_claimed": "実の受理・使用量・課金。これで実送信の開始条件が満たされたとはしない（新しい実行 ID・開始条件の再確認・新しい承認記録・利用者の確認が要る）"}


def spawn(run_dir, o):
    import subprocess
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)
    r = subprocess.run([sys.executable, __file__, "child", str(run_dir), json.dumps(o)], cwd=str(HERE.parent), env=env, capture_output=True, text=True)
    ln = [x for x in r.stdout.splitlines() if x.startswith("{")]
    return {"rc": r.returncode, "out": json.loads(ln[-1]) if ln else None, "stderr": None if r.returncode in (0, 17) else r.stderr[-500:]}


def cmd_envcheck(a):
    import shutil
    import subprocess
    import time
    from concurrent.futures import ThreadPoolExecutor
    M, SM, CT = RE.M, RE.SM, RE.CT
    M.conditions("V23-6b_envfix", COND)
    files = M.FILES + (__file__, RE.__file__, SM.__file__)
    with M.Unit("V23-6b_envfix", files=files, impl_files=("python-backend/analysis/spatial_step2_pw_v23_real.py", "python-backend/analysis/spatial_step2_pw_v23_envcheck.py"), implemented="入口の読み込みの順番の修正と、実行中の環境の記録") as u:
        t0, T = time.time(), M.TMP / "envcheck"
        led0, stopped = CT.file_sha23(SM.REAL_LEDGER), {str(p.relative_to(RE.real_dir("connect"))): M.file_sha16(p) for p in sorted(RE.real_dir("connect").rglob("*")) if p.is_file()}
        shutil.rmtree(T, ignore_errors=True)
        T.mkdir(parents=True)
        F = {"unit": "pilot", "script": "rep", "plan": [["N1x3_r1", ["FH"]]]}
        jobs = {"C": {"unit": "connect", "script": "rep"}, "A": {"unit": "pilot", "script": "rep"}, "F1": dict(F, stop_at="round1:P:X", stop_method="FH")}
        with ThreadPoolExecutor(3) as ex:
            res = dict(zip(jobs, ex.map(lambda n: spawn(T / n[0], dict(jobs[n])), jobs)))
        res["F2"] = spawn(T / "F", dict(F))
        before = {n: json.loads([x for x in Path(p).read_text(encoding="utf-8").splitlines() if x.startswith("{")][-1]) for n, p in (("C", M.TMP / "env_before_C.txt"), ("A", M.TMP / "env_before_A.txt"))}
        ex_A = V_exec_A(M)
        fin = lambda d: sorted({(x["method"], x["round"], x["role"], x["person"], x["final_sha"]) for x in SM.rows(d / "final_bodies/final_log.jsonl")}, key=str)  # noqa: E731
        now = fin(T / "A")
        env = {k: v for k, v in os.environ.items() if k not in ("PLAZA_STEP2_REAL_API",)}
        env["PLAZA_API_DISABLED"] = "1"
        off = {x: subprocess.run([sys.executable, RE.__file__, "run", x], cwd=str(HERE.parent), env=env, capture_output=True, text=True) for x in ("connect", "pilot")}
        ok = [res[n]["out"] for n in ("C", "A", "F2")]
        crit = {COND["criteria"][0]: before["C"]["n_posts"] == before["C"]["n_posts_after_touch"] == 3 and before["C"]["n_touches"] > 0 and before["A"]["n_touches"] > 0,
                COND["criteria"][1]: all(x and x["n_touches"] == 0 and x["n_posts_after_touch"] == 0 and x["n_posts"] > 0 and not x["halted"] and not x["late_modules_with_flag"] for x in ok) and res["C"]["out"]["n_posts"] == 3 and res["F1"]["rc"] == 17,
                COND["criteria"][2]: now == ex_A["bodies"] and res["A"]["out"]["dialogues"] == ex_A["dialogues"],
                COND["criteria"][3]: all(r.returncode != 0 and "実送信は無効" in r.stderr for r in off.values()) and not RE.real_dir("pilot").exists(),
                COND["criteria"][4]: CT.file_sha23(SM.REAL_LEDGER) == led0 == M.V.load(M.PROT / "start_state_pw_v23.json")["ledger"]["sha256"] and stopped == {str(p.relative_to(RE.real_dir("connect"))): M.file_sha16(p) for p in sorted(RE.real_dir("connect").rglob("*")) if p.is_file()}}
        u.criteria = crit
        u.save("v6b/v6b_envfix.json", M.head("V23-6b_envfix", "env_after_permission_no_send_check", files, criteria=crit, before_fix=before, after_fix=res, n_bodies=len(now), exec_A=ex_A["source"], stopped_run_files=stopped, sec=round(time.time() - t0, 1)))
        u.findings = [f"直す前: 接続確認 {before['C']['n_posts_after_touch']}/{before['C']['n_posts']}・予備実験 {before['A']['n_posts_after_touch']}/{before['A']['n_posts']} 送信が拒否される状態。直した後: 触れた回数 {[x['n_touches'] for x in ok]}"]
        u.unverified = ["実の受理・使用量・課金（送信していない）"]
    M.show(crit)
    print(json.dumps({"after": res, "sec": round(time.time() - t0, 1)}, ensure_ascii=False)[:2500])


def V_exec_A(M):
    """V23-4 の A の最終の本文（一時領域の記録）と、保存した結果の終わり方。"""
    d = M.V.load(M.latest(M.RUN23 / "v4/v4_exec.json"))
    fin = sorted({(x["method"], x["round"], x["role"], x["person"], x["final_sha"]) for x in RE.SM.rows(M.TMP / "exec/A/final_bodies/final_log.jsonl")}, key=str)
    return {"bodies": fin, "dialogues": d["runs"]["A"]["out"]["dialogues"], "source": "v4/v4_exec（最新の再実行）の A と、その一時領域の本文の記録"}


COMMANDS = {"envcheck": cmd_envcheck}

if __name__ == "__main__" and _ARGV[1:2] == ["child"]:
    child(_ARGV[2], json.loads(_ARGV[3]))
