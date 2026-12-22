"""pw-dev-v24【4】: 実送信の入口（spatial_step2_pw_v24_real.py）の命令を、実施予定条件のまま無送信で通す（V24-4 exec）。研究 API を使わない・認証情報を読まない・実台帳へ書かない・送信禁止を解かない。

flow … 実の命令（承認記録の作成 → 接続確認 → 再計算 → 更新後の台帳起点での予備実験の承認記録 → 予備実験）を、保存先・台帳・承認記録の置き場だけを一時領域へ替えて、そのまま動かす。
        送信口は 127.0.0.1 の受け手に替える（実際と同じ HTTP の処理）。対話の組み立て・支援処理・評価は予備実験と同じ関数。
"""
import copy
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v22_trace as TR  # noqa: E402  読むだけ（台本・模擬の FH）
import spatial_step2_pw_v23_exec as X23  # noqa: E402  読むだけ（代表的な台本）
import spatial_step2_pw_v24 as M  # noqa: E402
import spatial_step2_pw_v24_sim as SM  # noqa: E402
from plaza_backend.consensus_w22 import transport22 as T22  # noqa: E402

sys.argv = _ARGV
CT, FT, MT, V = SM.CT, SM.FT, SM.MT, M.V
REAL, EVALP = HERE / "spatial_step2_pw_v24_real.py", HERE / "spatial_step2_pw_v24_evalpilot.py"
SCRIPTS, textmap = X23.SCRIPTS, X23.textmap
D = "N1x3_r1"
TMPE = M.TMP / "exec"
SENTINEL = "1:rehearsal"                                              # 送信禁止の値（真として扱われる）。旧スクリプトが "1" を入れ直せば変わるので、入れ直しを見つけられる


def fh_mock(sc):
    return TR.fh_mock(sc, {"2": "invalid"})


FILES_E = M.FILES + (__file__, str(REAL), str(EVALP), SM.__file__)
PK = "python-backend/plaza_backend/consensus_w24/"
IMPL_E = tuple("python-backend/analysis/spatial_step2_pw_v24_" + f for f in ("exec.py", "real.py", "evalpilot.py", "sim.py")) + tuple(PK + f for f in ("connect24.py", "transport24.py", "realport24.py", "control24.py", "campaign24.py", "savedscan24.py", "match24.py", "evaluate24.py"))
TAMPERS = {"raw_missing": "生の応答の 1 行がない", "flag_only": "合格と書いた connect_check.json だけがあり、試行の記録に失敗がある", "halt_file": "停止の記録がある", "ledger_foreign": "実台帳に説明できない行がある", "private_left": "保存後に、本人役の資料の文が通常の領域にある", "fake_send": "実台帳の行が模擬の応答", "ready_other_design": "開始条件の確認の後に設計が変わった"}
COND = {
    "request": "【4】・【6】", "purpose": "実送信の入口の命令を、承認記録の作成から接続確認・予備実験への移行・独立評価まで、実施予定条件で無送信のまま通す。旧承認の存在・停止後の再開・移行の拒否・送信禁止の入れ直しを確かめる",
    "planned_conditions": {"scene": "境南 1 班×3 班", "methods": ["FH", "B"], "opening": "初発の公開発話を共有", "environment": "CS2・共通の編集権限（1 案 2 操作まで）・共通の終了判定", "max_proposals": 10, "stop_no_layout": 2, "figures": "研究用のゾーニング図（自分の班）と現在の公開配置図の 2 枚", "persona": "PERSONA_PROMPT21・必要条件なし",
                           "unit_caps": CT.UNIT_LIMITS24},
    "difference_from_real": "保存先・台帳・承認記録の置き場（一時領域）、送信口（127.0.0.1）、応答（台本と模擬）。送信禁止は解かないので、許可の判定（restore_env・assert_enabled）だけは別に確かめる。人工の対話なので、方式の優劣・実 LLM の挙動は見ない",
    "script": {p: [{"text": t["text"], "reaction": t.get("choice")} for t in ts] for p, ts in SCRIPTS["rep"].items()}, "fh_mock": "2 回目は存在しない置き場（配置のない試行）、ほかは公開の入力だけから検証を通る最初のベンチの追加",
    "runs": {"flow": "旧承認の記録（v23 の写しと、同じ版の別の実行 ID）がある置き場で、承認 → 接続確認 → 移行の拒否の対照 → 予備実験の承認 → 予備実験", "R": "同じ対話を、B の巡 1 の X の解釈の後で中断し、同じ保存先で再開", "C2": "接続確認で本人役が無発話", "C3": "接続確認で FH の形式不正が 2 回", "C4": "接続確認で I′ の形式不正が 1 回（再試行で成功）", "C5": "接続確認で FH の適用に内部例外", "C6": "接続確認で課金不明 1 件", "D": "実送信の入口を、許可なし・承認なし・違う実行 ID で起動"},
    "transition_refusals": TAMPERS,
    "criteria": [
        "E1 流れ: 旧承認の記録があっても、今回の実行 ID の承認記録を作れ、旧い記録は変わらない。接続確認（3 送信）の全項目と再計算が合格し、更新後の台帳起点（接続確認の行を含む）で予備実験の承認記録ができ、両方式とも停止・技術失敗なしに終了する。同じ実行 ID の承認記録を 2 度作らない。終わった実行をもう一度動かしても送信 0",
        "E2 対応: 接続確認・予備実験のそれぞれで、送信＝HTTP＝生の応答＝参照＝台帳の行の数が一致し、試行 ID が重ならない。予備実験の論理呼び出し・試行・費用が単位の上限の中。初発の本人役の発話は FH と B で共有され（送り直さない）、接続確認の応答は使われない",
        "E3 移行の拒否: 7 種の食い違いのどれでも、予備実験の承認記録を作らず、台帳・保存物を変えない",
        "E4 接続確認の失敗: 無発話（1 送信で未完了・再生成しない）・形式不正 2 回・内部例外・課金不明 1 件は、合否も再計算も不合格。形式不正 1 回の後の成功は合格（4 送信）",
        "E5 境界: 送った全ての本文で検査が通り、本人役の画像が自分の班の研究用の図と今の配置図の 2 枚。FH・I′ に画像・私的資料がない。FH の状態に I′ の解釈・人物別記録・重みがない。全ての置き場の保存物の走査に合格する",
        "E6 段のつながり: 支援処理・配置の適用・提示・次の発話（c1〜c12）が、B の全試行・FH の当てはまる項目で満たされる。独立の照合（基準案・名指し・候補の集合・採点・適用）が全試行で一致するか、配置のない試行として区別される",
        "E7 再開した R の、B の全ての配置・終了・最終の本文のハッシュが flow の予備実験と同じで、応答を得た論理呼び出しを送り直さない",
        "E8 独立評価: 全ての人物・時点に区分が付き、分母の合計が合い、配置のない試行・重点不明・未改善を除かずに出す。K1〜K7 の候補が巡 1 以降の全発話に付き、人手確認の欄は空のまま。技術的な完遂と観測した受容が別の欄にある",
        "E9 既定は無効: 許可なし・承認なし・違う実行 ID のどれでも、送信も保存もせずに終わる（.env を読まない）。模擬・旧い版・旧い依頼・旧い台帳起点・上限の増額の承認記録を、実の照合が受け付けない",
        "E10 送信禁止: flow・R・接続確認の間、送信禁止の値が入れ直されない（最初に入れた値のまま）。許可の判定の後に読み込まれるスクリプトに、送信禁止を書き換えるものがない。送信禁止が残っている時は、組み立ての後の確認が止める", "E11 実台帳のハッシュが開始時と同じで、実の保存先・実の承認記録が作られていない"],
    "not_claimed": "実 LLM の応答の質・使用量・画像の課金・応答時間は、接続確認まで分からない"}


# ------------------------------------------------------------------------------------ 流れ（別プロセス）
class RehearsalPort(T22.ChatPort22):
    """実の送信口の代わり（127.0.0.1）。照合の関数は実と同じものを送信口を作る時に呼ぶ。台帳の行は実の実行と同じ形になる（保存先は一時領域）。"""
    live = []

    def __init__(self, make, mode, run_id, check=None, fake=False):
        ps = check() if check else ["no check"]
        if mode != "real" or ps:
            raise RuntimeError(f"rehearsal port refused: {ps[:2]}")
        self.p, self.real, self.fake = make(run_id), not fake, fake
        RehearsalPort.live.append(self)
        self.name = "rehearsal（127.0.0.1）"

    last_error = property(lambda self: self.p.last_error)

    def send(self, req):
        r = self.p.send(req)
        if not self.fake and isinstance(r.get("usage"), dict):
            r = dict(r, usage={k: v for k, v in r["usage"].items() if k != "fake"})
        return r


def flow_main(root):
    """実の命令の関数（cmd_approve・cmd_run・recheck）を、置き場だけ替えて動かす。"""
    os.environ["PLAZA_API_DISABLED"] = SENTINEL
    import spatial_step2_pw_v24_real as RE
    import spatial_step2_pw_v22_fix as FX                             # 移行の拒否の対照だけが使う（この読み込みも既定値を入れ直すので、目印より前に済ませる）
    os.environ["PLAZA_API_DISABLED"] = SENTINEL                       # 読み込みが既定値を入れた後に、目印の値に替える
    at = {"root": Path(root), "script": "rep", "fake": False}
    led = lambda: at["root"] / "ledger.jsonl"  # noqa: E731
    log, t0 = {}, time.time()

    SM.S22.seed_ledger(led())
    n_mod0 = {k for k in sys.modules}

    def paths():
        r = at["root"]
        RE.AP_DIR, RE.READY, RE.real_dir = r / "approvals", r / "v5_ready.json", (lambda u, r=r: r / "runs" / RE.RUN_IDS[u])
        RE.approval_path = lambda u, r=r: r / "approvals" / f"approval_{u}_{RE.RUN_IDS[u]}.json"
        SM.REAL_LEDGER = led()

    paths()
    RE.restore_env = lambda run_id: None                               # 送信禁止は解かない（許可の判定は D で別に確かめる）
    real_assert, stopped = RE.assert_enabled, None
    try:
        real_assert()
    except SystemExit as e:
        stopped = str(e)
    RE.assert_enabled = lambda: None

    def make(run_id):
        E = SM.EN.env21("CS2")
        d = at["root"] / "runs" / run_id
        http = SM.FakeHttp24(SM.S22.responders22(SCRIPTS[at["script"]], textmap(), fh=fh_mock(E["sc"])), log=d / "final_bodies" / "http_log.jsonl", faults=())
        lp = SM.Loopback(http, delay=3.0)
        return ORIG("loopback", run_id, endpoint=lp.url, timeout=30)
    ORIG = RE.RP.RealPort24
    RE.RP.RealPort24 = lambda mode, run_id, check=None: RehearsalPort(make, mode, run_id, check, at["fake"])

    def call(f, *a):
        b = io.StringIO()
        try:
            with redirect_stdout(b):
                f(*a)
            r = {"exit": None}
        except SystemExit as e:
            r = {"exit": str(e)[:200]}
        ls = [x for x in b.getvalue().strip().splitlines() if x.startswith("{")]
        return dict(r, out=json.loads(ls[-1]) if ls else None)

    def ready():
        st = SM.S17.prefix_state(led(), 10 ** 9)
        ds = {u: RE.build(RE.real_dir(u), u, "real") for u in RE.RUN_IDS}
        V.jdump(RE.READY, {"start_conditions_all_ok": True, "design_sha256": {u: s.design["design_sha256"] for u, s in ds.items()}, "implementation_version": ds["pilot"].cond["identity"]["implementation_version"], "ledger": st, "note": "無送信の通しの人工の確認記録"})
    n_led = lambda: len(SM.rows(led()))  # noqa: E731
    sent = lambda u: SM.summarize(RE.real_dir(u))["n_http"] if RE.real_dir(u).exists() else 0  # noqa: E731
    # 旧承認の記録（v23 の写しと、同じ版の別の実行 ID）
    RE.AP_DIR.mkdir(parents=True)
    olds = []
    for p in sorted((M.OUT23 / "protocol/approvals").glob("approval_*.json")):
        shutil.copy(p, RE.AP_DIR / p.name)
        olds.append(p.name)
    (RE.AP_DIR / "approval_connect_nd24-connect-older.json").write_text(json.dumps({"run_id": "nd24-connect-older", "mock": False}), encoding="utf-8")
    olds.append("approval_connect_nd24-connect-older.json")
    h0 = {n: M.file_sha16(RE.AP_DIR / n) for n in olds}
    log["pilot_before_connect"] = call(RE.cmd_approve, "pilot")
    ready()
    log["pilot_before_connect_with_ready"] = call(RE.cmd_approve, "pilot")
    log["run_without_approval"] = call(RE.cmd_run, "connect")
    log["approve_connect"] = call(RE.cmd_approve, "connect")
    log["run_connect"] = call(RE.cmd_run, "connect")
    log["recheck"] = RE.recheck()
    log["approve_connect_again"] = call(RE.cmd_approve, "connect")
    n1 = sent("connect")
    log["run_connect_again"] = dict(call(RE.cmd_run, "connect"), new_http=sent("connect") - n1)
    # 移行の拒否の対照（置き場全体の写しに、1 点ずつ食い違いを入れる）
    keep, log["refusals"] = at["root"], {}
    J, RAW = "ledgers/journal.jsonl", str(CT.RAW_REL24)

    def edit(p, f):
        rs = f(SM.rows(p))
        p.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rs), encoding="utf-8")

    def tamper(n):
        c = RE.real_dir("connect")
        if n == "raw_missing":
            edit(c / RAW, lambda rs: rs[:-1])
        elif n == "flag_only":
            edit(c / J, lambda rs: rs + [dict(rs[-1], status="invalid_output", error="schema_test", halt="internal_exception")])
        elif n == "halt_file":
            (c / "halt.json").write_text(json.dumps({"reason": "cap_reached", "run_id": RE.RUN_IDS["connect"]}), encoding="utf-8")
        elif n == "ledger_foreign":
            edit(led(), lambda rs: rs + [{"run_id": "someone-else", "attempt_id": "x:1", "status": "ok", "cost_usd": 0.1, "cost_reserved_usd": 0}])
        elif n == "private_left":
            (c / "memo.json").write_text(json.dumps({"dialogue": "N1x3_c1", "method": "CONNECT", "x": FX.private_sentence(3, 0)}, ensure_ascii=False), encoding="utf-8")
        elif n == "fake_send":
            edit(led(), lambda rs: [dict(r, output_origin="mock") if r.get("run_id") == RE.RUN_IDS["connect"] else r for r in rs])
        elif n == "ready_other_design":
            r = V.load(RE.READY)
            V.jdump(RE.READY, dict(r, design_sha256=dict(r["design_sha256"], pilot="0" * 64)))
    snap = lambda: {str(p.relative_to(at["root"])): M.file_sha16(p) for p in sorted(at["root"].rglob("*")) if p.is_file() and p.suffix != ".lock"}  # noqa: E731
    for n in TAMPERS:
        at["root"] = keep.with_name(keep.name + "_x_" + n)
        shutil.copytree(keep, at["root"])
        paths()
        tamper(n)
        a = snap()
        r = call(RE.cmd_approve, "pilot")
        log["refusals"][n] = {"exit": r["exit"], "approval_written": RE.approval_path("pilot").exists(), "unchanged": snap() == a}
    at["root"] = keep
    paths()
    n2, st = n_led(), SM.S17.prefix_state(led(), 10 ** 9)
    log["approve_pilot"] = call(RE.cmd_approve, "pilot")
    ap = V.load(RE.approval_path("pilot"))
    log["pilot_baseline"] = {"rows": ap["ledger_rows_at_approval"], "expected_rows": n2, "sha_ok": ap["ledger_sha256_at_approval"] == st["sha256"], "basis": ap["basis"], "unit": ap["unit"], "mock": ap["mock"], "run_id": ap["run_id"]}
    log["prepare_sec"] = round(time.time() - t0, 1)
    log["run_pilot"] = call(RE.cmd_run, "pilot")
    n3 = sent("pilot")
    log["run_pilot_again"] = dict(call(RE.cmd_run, "pilot"), new_http=sent("pilot") - n3)
    log["old_approvals_unchanged"] = {n: M.file_sha16(RE.AP_DIR / n) for n in olds} == h0
    log["disabled_value"], log["assert_enabled_stops_when_disabled"] = os.environ.get("PLAZA_API_DISABLED"), stopped
    # 命令の実行中に遅れて読み込まれた、このリポジトリのモジュールが、送信禁止の値を書く文を持つか（未設定の時だけ入れる書き方は、目印の値では見えないので、文で確かめる）
    late = [k for k in sys.modules if k not in n_mod0 and (getattr(sys.modules[k], "__file__", None) or "").startswith(str(HERE.parent))]
    rx = re.compile(r"environ(\.setdefault\(\s*|\.update\(.*|\[)[\"']PLAZA_API_DISABLED[\"'](\]\s*=[^=]|\s*,|\s*:)")
    log["late_analysis_modules"] = {k: bool(rx.search(Path(sys.modules[k].__file__).read_text(encoding="utf-8"))) for k in late}
    log["disabled_writers_detected_by_rule"] = {n: bool(rx.search((HERE / f"{n}.py").read_text(encoding="utf-8"))) for n in ("spatial_step2_pw_report", "spatial_step2_pw_v3_report", "spatial_step2_pw_v22_fix")}
    s = RE.build(RE.real_dir("pilot"), "pilot", "real", ap)
    log["scan"] = {"pilot": s.saved_scan(), "connect": RE.build(RE.real_dir("connect"), "connect", "real", V.load(RE.approval_path("connect"))).saved_scan()}
    log["sec"] = round(time.time() - t0, 1)
    (at["root"] / "flow_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def sub(args, timeout=2400, disabled="1"):
    env = dict(os.environ, PLAZA_API_DISABLED=disabled)
    env.pop("PLAZA_STEP2_REAL_API", None)
    p = subprocess.run([sys.executable] + [str(x) for x in args], cwd=str(HERE.parent), env=env, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    err = "\n".join(x for x in (p.stderr or "").splitlines() if "findfont" not in x)[-1800:] or None
    ls = (p.stdout or "").strip().splitlines()
    return {"rc": p.returncode, "stderr": err, "out": json.loads(ls[-1]) if ls and p.returncode == 0 and ls[-1].startswith("{") else None}


def child(run_dir, o):
    return sub([REAL, "child", run_dir, json.dumps(o, ensure_ascii=False)])


def default_disabled():
    """実送信の入口の拒否（別プロセス。環境だけを替える。実の承認記録は作らない）。.env を読む関数が呼ばれないことも確かめる。"""
    if (M.PROT / "approvals").exists() and list((M.PROT / "approvals").glob("approval_*.json")):       # 実の承認記録ができた後は、許可を付けた起動の対照を絶対に行わない（実送信になりうる）
        return {"skipped": {"error": "approval record exists; this control must not run any more"}}
    code = ("import sys,os,json,runpy;sys.argv=['x','run',%r];import dotenv;L=[];dotenv.load_dotenv=lambda *a,**k:L.append(1);\n"
            "try:\n runpy.run_path(%r,run_name='__main__');r='completed'\nexcept SystemExit as e:\n r=str(e.code)\nprint(json.dumps({'exit':r[:160],'dotenv_loads':len(L)},ensure_ascii=False))")
    c, q = "nd24-connect-20261222a", "nd24-pilot-20261222a"
    ev = {"no_permission": ("connect", {"PLAZA_API_DISABLED": "1"}), "nothing_set": ("connect", {}), "disabled_and_run_id": ("connect", {"PLAZA_API_DISABLED": "1", "PLAZA_STEP2_REAL_API": c}), "other_run_id": ("connect", {"PLAZA_STEP2_REAL_API": "nd24-other"}), "old_run_id": ("connect", {"PLAZA_STEP2_REAL_API": "nd23-connect-20261222a"}),
          "other_unit": ("pilot", {"PLAZA_STEP2_REAL_API": c}), "connect_without_approval": ("connect", {"PLAZA_STEP2_REAL_API": c}), "pilot_without_approval": ("pilot", {"PLAZA_STEP2_REAL_API": q})}

    def one(it):
        n, (unit, e) = it
        env = {k: v for k, v in os.environ.items() if k not in ("PLAZA_API_DISABLED", "PLAZA_STEP2_REAL_API", "OPENAI_API_KEY")}
        env.update(e)
        p = subprocess.run([sys.executable, "-c", code % (unit, str(REAL))], cwd=str(HERE.parent), env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return n, json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {"error": p.stderr[-300:]}
    with ThreadPoolExecutor(3) as ex:
        return dict(ex.map(one, ev.items()))


def approval_kinds():
    """模擬・旧承認・違う単位の承認を、実の照合の関数が受け付けない（関数の中だけ。ファイルを作らない）。"""
    import spatial_step2_pw_v24_real as RE
    s = RE.build(RE.real_dir("connect"), "connect", "real")
    st = SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9)
    ok = SM.approval_record24(s.design, SM.REAL_LEDGER, 10 ** 9, mock=False)
    chk = lambda a: CT.approval_problems24(a, s.run_id, s.design, SM.REAL_LEDGER, set(), "real")[0]  # noqa: E731
    olds = [V.load(p) for d in ("v17", "v23") for p in sorted((M.PW / d).rglob("approval*.json"))[:4]]
    old23 = next((x for x in olds if isinstance(x, dict) and str(x.get("run_id")).startswith("nd23-connect")), {})
    return {"well_formed_has_no_problem": chk(ok) == [], "mock": len(chk(dict(ok, mock=True))), "missing": len(chk(None)), "old_run_id": len(chk(dict(ok, run_id="nd24-old"))), "old_ledger_baseline": len(chk(dict(ok, ledger_rows_at_approval=st["rows"] - 5))), "higher_cap": len(chk(dict(ok, approved_usd=5.0))), "other_design": len(chk(dict(ok, design_sha256="0" * 64))),
            "old_version": len(chk(dict(ok, implementation_version="0" * 64))), "v23_record_with_new_run_id": len(chk(dict(old23, run_id=s.run_id))), "old_approval_records": [len(chk(x)) for x in olds if isinstance(x, dict)], "run_dirs_exist": [RE.real_dir(u).exists() for u in RE.RUN_IDS], "approvals_exist": [RE.approval_path(u).exists() for u in RE.RUN_IDS]}


def compare_resume(a, r):
    sa, sr = SM.state_of(a, D, "B"), SM.state_of(r, D, "B")
    fin = lambda d: {(x["dialogue"], x["method"], x["role"], x["round"], x["person"]): x["final_sha"] for x in SM.rows(d / "final_bodies/final_log.jsonl")}  # noqa: E731
    return {"same_layouts": [(p["proposal_id"], p.get("state_key")) for p in sa["proposals"]] == [(p["proposal_id"], p.get("state_key")) for p in sr["proposals"]], "same_end": sa["terminated"] == sr["terminated"], "same_bodies": fin(a) == fin(r), "resumed": sr["resumed"], "n_bodies": len(fin(a)), "sent": [SM.summarize(x)["n_sent"] for x in (a, r)]}


def run_all(only=None):
    bad = lambda role, n, kind="not_json": [{"kind": kind, "role": role, "n": i} for i in range(1, n + 1)]  # noqa: E731
    cn = {"unit": "connect", "script": "rep"}
    r0 = {"unit": "pilot", "script": "rep"}
    jobs = {"C2": dict(cn, script="silent"), "C3": dict(cn, faults=bad("FH", 2)), "C4": dict(cn, faults=bad("I", 1)), "C5": dict(cn, inject={"stage": "fh_apply", "n": 1}), "C6": dict(cn, faults=bad("I", 1, "timeout"), timeout=1.0, delay=2.0)}

    def go(n):
        if n == "D":
            return n, default_disabled()
        if n == "flow":
            r = sub([__file__, "flow", TMPE / "flow"])
            r["log"] = V.load(TMPE / "flow/flow_log.json") if r["rc"] == 0 else None
            return n, r
        if n == "R":
            return n, {"first": child(TMPE / "R", dict(r0, stop_at="round1:I:X", stop_method="B")), "second": child(TMPE / "R", dict(r0))}
        return n, child(TMPE / n, dict(jobs[n]))
    todo = [n for n in ("flow", "R", "C2", "C3", "C4", "C5", "C6", "D") if only is None or n in only]
    with ThreadPoolExecutor(5) as ex:
        return dict(ex.map(go, todo))


def cmd_exec(a):
    import spatial_step2_pw_v24_evalpilot as EP
    M.conditions("V24-4_exec", COND)
    with M.Unit("V24-4_exec", files=FILES_E, impl_files=IMPL_E, implemented="実送信の入口（既定は無効）・承認記録の作成と移行の照合・接続確認の処理・実施予定条件の無送信の通し・独立評価の本体") as u:
        c, crit, out, t0 = COND["criteria"], {}, {}, time.time()
        led0 = CT.file_sha24(SM.REAL_LEDGER)
        shutil.rmtree(TMPE, ignore_errors=True)
        (TMPE / "flow").mkdir(parents=True)
        res = run_all()
        FL = res["flow"]["log"] or {}
        PD, CD = TMPE / "flow/runs/nd24-pilot-20261222a", TMPE / "flow/runs/nd24-connect-20261222a"
        out["runs"], out["default_disabled"], out["approval_kinds"] = {k: ({x: y for x, y in v.items() if x != "log"} if k == "flow" else v) for k, v in res.items() if k != "D"}, res["D"], approval_kinds()
        out["flow"], out["run_sec"] = FL, round(time.time() - t0, 1)
        dirs = {"flow_pilot": PD, "flow_connect": CD, **{n: TMPE / n for n in ("R", "C2", "C3", "C4", "C5", "C6")}}
        sm = {n: SM.summarize(d) for n, d in dirs.items()}
        out["records"] = {n: {k: v for k, v in s.items() if k in ("n_sent", "n_http", "n_responses_saved", "n_raw", "n_ledger_rows", "ledger_matches_closed", "http_matches_reserved", "all_scans_ok", "halted", "by_role_sent", "halt_file", "n_replayed", "run_ids", "sent_twice", "service_tiers")} for n, s in sm.items()}
        shutil.copytree(TMPE / "flow", TMPE / "eval_copy")                 # 評価の入力は写し（元の置き場に何も足さない）
        ev, det = EP.evaluate_run(TMPE / "eval_copy/runs/nd24-pilot-20261222a", [(D, ["FH", "B"])], min(8, a.procs + 2), TMPE / "ref", {D: SM.SCENES["N1x3"]})
        out["evaluation"] = ev
        out["resume"] = compare_resume(PD, TMPE / "R")
        st = {m: SM.state_of(PD, D, m) for m in ("FH", "B")}
        A, rc = (FL.get("run_pilot") or {}).get("out") or {}, FL.get("recheck") or {}
        led = lambda q, n: [x for x in SM.rows(TMPE / "flow/ledger.jsonl") if x.get("run_id") == q]  # noqa: E731
        lp, lc = led("nd24-pilot-20261222a", 0), led("nd24-connect-20261222a", 0)
        nohalt = lambda x: (x.get("exit"), ((x.get("out") or {}).get("halted"))) == (None, None)  # noqa: E731
        bl = FL.get("pilot_baseline") or {}
        crit[c[0]] = res["flow"]["rc"] == 0 and FL["old_approvals_unchanged"] and all(FL[k]["exit"] for k in ("pilot_before_connect", "pilot_before_connect_with_ready", "run_without_approval", "approve_connect_again")) and all(nohalt(FL[k]) for k in ("approve_connect", "run_connect", "approve_pilot", "run_pilot")) and rc.get("passed") is True and len(rc["checks"]) == 9 \
            and bl["rows"] == bl["expected_rows"] == 3 + sm["flow_connect"]["n_sent"] and bl["sha_ok"] and bl["mock"] is False and all(v["reason"] == "all_explicit_accept" for v in A["dialogues"].values()) and len(A["dialogues"]) == 2 and FL["run_connect_again"]["new_http"] == FL["run_pilot_again"]["new_http"] == 0
        one = lambda n, k: sm[n]["n_sent"] == sm[n]["n_http"] == sm[n]["n_responses_saved"] == sm[n]["n_raw"] == k  # noqa: E731
        lim, jp, jc = CT.UNIT_LIMITS24["pilot"], SM.rows(PD / "ledgers/journal.jsonl"), SM.rows(CD / "ledgers/journal.jsonl")
        crit[c[1]] = one("flow_pilot", len(lp)) and one("flow_connect", len(lc)) and len(lc) == 3 and not ({x["attempt_id"] for x in lp} & {x["attempt_id"] for x in lc}) and all(A["totals"]["logical_calls"][r] <= n for r, n in lim["logical_calls"].items()) and A["totals"]["n_attempts"] <= lim["max_attempts"] and A["totals"]["spent_usd"] <= lim["approved_usd"] \
            and sum(1 for x in jp if x["status"] == "replayed" and x["round"] == 0 and x["role"] == "P") >= 2 and [q["text"] for q in st["FH"]["utterances"][:2]] == [q["text"] for q in st["B"]["utterances"][:2]] and {x["run_id"] for x in jp} == {"nd24-pilot-20261222a"} and {x["run_id"] for x in jc} == {"nd24-connect-20261222a"}
        crit[c[2]] = set(FL["refusals"]) == set(TAMPERS) and all(v["exit"] and not v["approval_written"] and v["unchanged"] for v in FL["refusals"].values())
        ck = {n: ((res[n]["out"] or {}).get("check") or {}, (res[n]["out"] or {}).get("recheck") or {}) for n in ("C2", "C3", "C4", "C5", "C6")}
        crit[c[3]] = all(ck[n][0].get("passed") is False and ck[n][1].get("passed") is False for n in ("C2", "C3", "C5", "C6")) and ck["C4"][0].get("passed") is True and ck["C4"][1].get("passed") is True and [sm[n]["n_sent"] for n in ("C2", "C3", "C4", "C5", "C6")] == [1, 4, 4, 3, 2] and ck["C2"][0]["terminated"]["reason"] == "connect_incomplete" \
            and (res["C5"]["out"]["halted"] or {}).get("reason") == FT.REASON24
        fin = SM.rows(PD / "final_bodies/final_log.jsonl")
        own = {p: s for s, p in SM.S22.persona_materials(SM.SCENES["N1x3"])[1].items()}
        scans = {**(FL.get("scan") or {}), **{n: (res[n]["out"] or {}).get("scan") for n in ("C2", "C3", "C4", "C5", "C6")}, "R": (res["R"]["second"]["out"] or {}).get("scan")}
        out["scans"] = {n: {k: v for k, v in (s or {}).items() if k in ("ok", "n_files", "n_restricted_files", "n_explained", "n_unexplained")} for n, s in scans.items()}
        crit[c[4]] = all(r["scan"]["ok"] for r in fin) and all([i["sha256"] for i in r["images"]][:1] == [own[r["person"]]] and r["n_images"] == 2 for r in fin if r["role"] == "P") and all(r["n_images"] == 0 for r in fin if r["role"] != "P") and not st["FH"]["iprime"] and not st["FH"]["support_trace"] and all((s or {}).get("ok") is True for s in scans.values())
        need = {f"c{i}" for i in range(1, 12)} | {"c12_base"}
        crit[c[5]] = all(all(v is True for v in x["chain"].values()) and (need <= set(x["chain"]) if x["dialogue"].endswith("|B") else x["chain"]["no_iprime_support_weights"]) for x in ev["attempts"]) and all(x["match24"]["overall"] in (MT.OK, MT.NC) for x in ev["attempts"]) and any(x["class"] not in ("proposed", "no_change") for x in ev["attempts"])
        q = out["resume"]
        crit[c[6]] = res["R"]["first"]["rc"] == 17 and res["R"]["second"]["rc"] == 0 and q["same_layouts"] and q["same_end"] and q["same_bodies"] and q["resumed"] == 1 and q["sent"][0] == q["sent"][1] and sm["R"]["sent_twice"] == 0
        dn, rw = ev["denominators"]["all"], ev["person_time"]
        crit[c[7]] = len(rw) == 2 * len(ev["attempts"]) and sum(dn["by_class"].values()) == dn["all"] == len(rw) and all(r["cls"] in EP.EV22.CLASSES22 for r in rw) and any(r["cls"] == "no_valid_proposal" or r["attempt_class"] not in ("proposed", "no_change") for r in rw) and all(r["required_conditions"].startswith("置いていない") for r in rw) and all(
            x["human_confirmed"] is None for d_ in ev["dialogues"].values() for x in d_["process"]) and all(len(d_["process"]) == sum(1 for z in d_["utterances"] if z["round"] > 0) and d_["completion"]["technical_completion"] and d_["completion"]["observed_all_explicit_accept"] and d_["termination_consistent"] and not d_["seen_mismatch"] for d_ in ev["dialogues"].values())
        dd, ak = out["default_disabled"], out["approval_kinds"]
        crit[c[8]] = len(dd) == 8 and all("error" not in x and x["exit"] != "completed" and x["dotenv_loads"] == 0 for x in dd.values()) and ak["well_formed_has_no_problem"] and all(ak[k] > 0 for k in ("mock", "missing", "old_run_id", "old_ledger_baseline", "higher_cap", "other_design", "old_version", "v23_record_with_new_run_id")) and all(n > 0 for n in ak["old_approval_records"]) and len(ak["old_approval_records"]) >= 2
        kept = {"flow": FL.get("disabled_value"), **{n: ((res[n].get("second") or res[n])["out"] or {}).get("disabled_kept") for n in ("R", "C2", "C3", "C4", "C5", "C6")}}
        out["disabled_kept"] = kept
        crit[c[9]] = kept["flow"] == SENTINEL and all(v == "1" for k, v in kept.items() if k != "flow") and not any(FL["late_analysis_modules"].values()) and all(FL["disabled_writers_detected_by_rule"].values()) and bool(FL["assert_enabled_stops_when_disabled"])
        crit[c[10]] = CT.file_sha24(SM.REAL_LEDGER) == led0 == V.load(M.PROT / "start_state_pw_v24.json")["ledger"]["sha256"] and ak["run_dirs_exist"] == ak["approvals_exist"] == [False, False]
        out["sec"] = round(time.time() - t0, 1)
        u.criteria = crit
        u.save("v4/v4_exec.json", M.head("V24-4_exec", "planned_conditions_no_send_run", FILES_E, criteria=crit, **out))
        u.save_eval("v4_reference_items.json", det)
        u.findings = [f"無送信の通し: 接続確認 {sm['flow_connect']['n_sent']}・予備実験 {sm['flow_pilot']['n_sent']} 送信（模擬）、移行の拒否 {len(FL['refusals'])} 種", f"人物・時点 {dn['all']}（区分 {dn['by_class']}）"]
        u.unverified = ["実 LLM の応答・使用量・画像の課金・応答時間・処理区分の実際の値"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("records", "default_disabled", "approval_kinds", "resume", "scans", "disabled_kept", "run_sec", "sec")}, ensure_ascii=False, default=str)[:7000])


COMMANDS = {"exec": cmd_exec}
if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "flow":
    flow_main(sys.argv[2])
if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "dev":                   # 開発時の試行（条件を書く前。保存先は一時領域だけ）
    (TMPE / "flow").mkdir(parents=True, exist_ok=True)
    for k_, v_ in run_all(sys.argv[2:]).items():
        print(k_, json.dumps(v_, ensure_ascii=False, default=str)[:6000])
