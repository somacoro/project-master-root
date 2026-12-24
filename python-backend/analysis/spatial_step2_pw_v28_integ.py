"""pw-dev-v28 V28-3: 実送信の経路の、偽の通信での統合確認。研究 API を使わない・認証情報を読まない・実台帳へ書かない・送信禁止を解かない。

  A1（境南 1 班×3 班）・A2（1 班×5 班）… FH・B を、実際の支援処理と 127.0.0.1 の受け手で、初発から独立評価まで通す
  R  … A1 の B を途中で中断し、同じ保存先で再開する
  N  … 項目が 11 個以上の時の、方式の適用不能
  K・Z … 片方・双方に重みのつく希望がない時
  F  … 実の命令（承認記録 → 予備 → 移行の判定の記録 → 本比較の承認記録 → 8 対話）を、置き場・台帳・送信口だけ替えて動かす
  T  … 技術失敗・課金不明・429・上限・境界・例外・停止後の再開・承認の食い違い（支援処理は代用）
  D  … 送信の許可・承認記録がない起動の拒否（別プロセス）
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
import spatial_step2_pw_v22_fix as FX  # noqa: E402  読むだけ（私的資料の文を実行時に読む対照）
import spatial_step2_pw_v22_trace as TR  # noqa: E402  読むだけ
import spatial_step2_pw_v23_exec as X23  # noqa: E402  読むだけ（代表的な台本）
import spatial_step2_pw_v28 as M  # noqa: E402
import spatial_step2_pw_v28_sim as SM  # noqa: E402

sys.argv = _ARGV
V, CT, R18, PERSONS = M.V, SM.CT, SM.S22.R18, SM.PERSONS
T, W, lab = R18.T, R18.W, R18.H.lab
UNIT = "V28-3_integ"
REAL, EVALP = HERE / "spatial_step2_pw_v28_real.py", HERE / "spatial_step2_pw_v28_eval.py"
TMPI = M.TMP / "integ"
SENTINEL = "1:rehearsal"
FILES = M.FILES + (__file__, str(REAL), str(EVALP), SM.__file__)
PK = "python-backend/plaza_backend/consensus_w28/"
IMPL = tuple("python-backend/analysis/spatial_step2_pw_v28_" + f for f in ("integ.py", "real.py", "sim.py", "eval.py")) + tuple(PK + f for f in ("control28.py", "transport28.py", "runner28.py", "support28.py", "match28.py", "evaluate28.py"))
MANY = ["event_area", "lawn_area", "planted_trees", "roof_count", "route_center_reach", "seats_near_existing", "seats", "setup_units", "stage_count", "surf_paved", "table_count", "trees_preserved"]
MANY_T = "いろいろほしいです。"
KEEP = T("今ある木は残してほしいです。", [W("trees_preserved", "今ある木は残してほしい", direction="maintain")])
NOTHING = T("特に希望はありません。", [])
XA = X23.SCRIPTS["rep"]["X"][3]                                                # 改善の希望を伴う受容
SCRIPTS = {
    "rep": X23.SCRIPTS["rep"],
    "react": {"X": [R18.OPEN["X"], R18.COND, T(None, [], "hold"), XA, R18.ACCEPT], "Y": [R18.OPEN["Y"], R18.HOLD, T(None, [], None), R18.ACC_COND, R18.ACCEPT]},
    "short": {"X": [R18.OPEN["X"], R18.ACCEPT], "Y": [R18.OPEN["Y"], R18.ACCEPT]},
    "three": {"X": [R18.OPEN["X"], R18.RX[0], R18.ACCEPT], "Y": [R18.OPEN["Y"], R18.RY[0], R18.ACCEPT]},
    "never": {"X": [R18.OPEN["X"], R18.RX[0], R18.RX[1], R18.RX[0]], "Y": [R18.OPEN["Y"], R18.RY[0], R18.RY[1], R18.RY[0]]},
    "keep_only": {"X": [R18.OPEN["X"], R18.ACCEPT], "Y": [KEEP, R18.ACCEPT]},                # Y の初発は維持だけ（重みのつく希望がない）
    "no_wish": {"X": [KEEP, R18.ACCEPT], "Y": [NOTHING, R18.ACCEPT]},                        # どちらにも重みのつく希望がない
    "many": {"X": [T(MANY_T, [W(i, "いろいろほしい") for i in MANY]), R18.RX[1]], "Y": [R18.OPEN["Y"], R18.RY[0]]},
}
# 台本の初発の希望の一覧（評価の表の計算が通ることの確認用。実の対話の一覧ではない）
_w = lambda i, d, p, lb, sc, di, ki, how, pub, ind, sp, q=None, note=None: {"id": i, "dialogue": d, "person": p, "label": lb, "scope": sc, "direction": di, "kind": ki, "how": how, "public": pub, "independent": ind, "spans": [sp], "quantity": q, "note": note}  # noqa: E731
MOCK_WISHES = {"seen_when_written": "台本", "not_counted": [], "wishes": [
    w for d in ("N1x3_r1", "N1x5_r1") for w in (
        _w(f"{d}-X1", d, "X", "芝生", "中央", "+", "操作", "直接", ["lawn_area", "中央"], ["facts25", "lawn_area", "中央"], "中央に広い芝生がほしい"), _w(f"{d}-X2", d, "X", "屋根の下の席", None, "+", "操作", "直接", ["covered_seats", None], None, "屋根の下で座れる場所もほしい"))] + [
    _w("N1x3_r1-Y1", "N1x3_r1", "Y", "席の数", None, "+", "数量", "直接", ["seats", None], None, "席は少なくとも3席はほしい", {"bound": "min", "value": 3, "unit": "席"}), _w("N1x3_r1-Y2", "N1x3_r1", "Y", "新しい木", "西", "+", "操作", "直接", ["planted_trees", "西"], ["facts25", "planted_trees", "西"], "西側に新しく木を植えたい"),
    _w("N1x5_r1-Y1", "N1x5_r1", "Y", "座れる場所", None, "+", "操作", "直接", ["seats", None], ["facts25", "seats", None], "座れる場所を増やしてほしい"), _w("N1x5_r1-Y2", "N1x5_r1", "Y", "新しい木", "西", "+", "操作", "直接", ["planted_trees", "西"], ["facts25", "planted_trees", "西"], "西側に新しく木を植えたい")]}


def textmap():
    tm = X23.textmap()
    for sc in SCRIPTS.values():
        for ts in sc.values():
            for t in ts:
                if t.get("text"):
                    tm[t["text"]] = t["evidence"]
    return tm


def fh_mock(sc, plan=None):
    f = TR.fh_mock(sc, plan)
    pl = {int(k): v for k, v in (plan or {}).items()}

    def g(body, a):
        n = len(body["proposals"]) + 1
        if pl.get(n) == "no_change":
            return {"text": json.dumps({"status": "no_change", "ops": [], "reason": "模擬"}, ensure_ascii=False)}
        return f(body, a)
    return g


def prepare(s, o):
    """違反の対照（私的資料の文は、実行時に読むだけで、ファイルに書かない）。"""
    d = s.plan[0][0]
    if o.get("mix"):
        s.scene_extra = {(d, "FH"): FX.private_sentence(1, 0)}
    if o.get("say_before_owner"):
        s.sayings = {("Y", 0): FX.private_sentence(1, 0)}


A1P, A2P = [["N1x3_r1", ["FH", "B"]]], [["N1x5_r1", ["B", "FH"]]]
TWO = [["N1x3_r1", ["FH", "B"]], ["N1x5_r1", ["B", "FH"]]]
JOBS = {"A1": {"unit": "main", "script": "rep", "plan": A1P, "fh_plan": {"2": "invalid"}}, "A2": {"unit": "main", "script": "react", "plan": A2P, "fh_plan": {"2": "no_change"}, "support_inject": {"P002": "base_only"}},
        "N": {"unit": "pilot", "script": "many", "plan": [["N1x3_p1", ["B"]]]}, "K": {"unit": "main", "script": "keep_only", "plan": [["N1x3_r1", ["B"]]]}, "Z": {"unit": "main", "script": "no_wish", "plan": [["N1x5_r1", ["B"]]]}}
INJECTED = ("N1x5_r1|B", "P002")
RB = {"unit": "main", "script": "rep", "plan": [["N1x3_r1", ["B"]]]}
_f = lambda role, ns, kind="not_json": [{"kind": kind, "role": role, "n": n} for n in ns]  # noqa: E731
ST = {"unit": "main", "script": "three", "plan": TWO, "support": "stub", "port": "fake"}
FAST = {   # 名前: (設定, 期待)。I の回数は、初発の X・Y が 1・2 回目
    "T1_fh_invalid_twice": (dict(ST, faults=_f("FH", (1, 2))), "最初の対話だけ技術的に未完了。残りの 3 対話は完遂"),
    "T2_opening_fails": (dict(ST, faults=_f("P", (1, 2))), "最初の組の両方式が未完了。次の組は完遂"),
    "T3_unknown_once": (dict(ST, faults=_f("FH", (1,), "timeout")), "その対話だけ終わり、留保 1 件で残りを続ける"),
    "T4_unknown_and_429": (dict(ST, faults=_f("FH", (1,), "timeout") + _f("I", (3,), "http_429")), "留保 2 件で停止。後続は始めない"),
    "T5_internal": (dict(ST, inject={"stage": "fh_apply", "n": 1}), "内部例外で停止"),
    "T6_unit_cap": (dict(ST, caps_over={"approved_usd": 0.6}), "単位の費用の上限で停止"),
    "T7_boundary_fh": (dict(ST, mix=True), "公開の場面の説明に私的資料の文が入る対照。他の人の本文を送る前に停止"),
    "T8_boundary_before_owner": (dict(ST, say_before_owner=True), "他の人の私的資料の文が、本人の公開より前に発話へ入る対照。FH の本文を送る前に停止"),
    "T9_two_no_layout": (dict(ST, plan=[["N1x3_r1", ["FH"]]], fh_plan={"1": "invalid", "2": "invalid"}), "配置のない試行が 2 回続いて終了"),
    "T10_max_attempts": (dict(ST, script="never", max_proposals=2), "最大の試行の後、最後の反応を取って終了"),
    "T11_iprime_fails_after_accept": (dict(ST, plan=[["N1x3_r1", ["B"]]], faults=_f("I", (5, 6))), "双方の受容は観測済み。処理は技術的に未完了"),
    "T12_silent_retry_once": (dict(ST, plan=[["N1x3_r1", ["FH"]]], faults=_f("FH", (1,), "truncated_empty")), "空の応答は 1 回だけ再送して続ける"),
    "T13_prior_over": (dict(ST, prior_rows=[25.0]), "前の単位の使用額と単位の上限の合計が全体の上限を超え、始めない"),
    "T14_foreign_row": (dict(ST, foreign_row=True), "起点の後に別の実行の行があり、始めない"),
    "T15_no_approval": (dict(ST, no_approval=True), "承認記録がなく、始めない"), "T16_old_request": (dict(ST, approval_over={"basis": {"request_sha256": "0" * 64}}), "別の依頼に基づく承認で、始めない"),
    "T17_other_version": (dict(ST, approval_over={"implementation_version": "0" * 64}), "別の実行版の承認で、始めない"), "T18_model": (dict(ST, model_over={"I": {"max_completion_tokens": 1200}}), "出力の上限が承認と違い、始めない")}
COND = {
    "request": "■4", "prereg": "prereg_v28.json の integration（G1〜G12）", "jobs": {"A1・A2・R・N・K・Z": "実際の支援処理（CS2・v26 と v28 の受け側の規則・選択規則②・B だけ）", "F": "実の命令。支援処理は、予備と本比較の最初の組が実物、残りは代用", "T": "代用の支援処理。" + "／".join(f"{k}: {v[1]}" for k, v in FAST.items()), "D": "送信の許可・承認記録のない起動"},
    "script": {n: {p: [{"text": (t["text"] or "")[:40] or None, "reaction": t.get("choice")} for t in ts] for p, ts in sc.items()} for n, sc in SCRIPTS.items()},
    "difference_from_real": "保存先・台帳・承認記録の置き場、送信口（127.0.0.1 か関数）、応答（台本と模擬）。送信禁止は解かない。人工の対話なので、方式の優劣・実 LLM の挙動は見ない", "criteria_from_prereg": "G1〜G12 をそのまま使う", "injected": "A2 の方式 B の第 2 案は、候補を基準案だけに絞る注入で『変更なし』を作る。独立評価は、この 1 試行だけを候補集合の不一致として見つけるはずなので、見つけたことを確かめ、ほかの全試行に不一致がないことを求める",
    "gate": "未解決の問題が一つでもあれば実送信に進まない"}


# ==================================================================================== 別プロセス
def sub(args, timeout=3000, disabled="1", env_extra=None):
    env = dict(os.environ, PLAZA_API_DISABLED=disabled, **(env_extra or {}))
    env.pop("PLAZA_STEP2_REAL_API", None)
    p = subprocess.run([sys.executable] + [str(x) for x in args], cwd=str(HERE.parent), env=env, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    err = "\n".join(x for x in (p.stderr or "").splitlines() if "findfont" not in x)[-1800:] or None
    ls = (p.stdout or "").strip().splitlines()
    return {"rc": p.returncode, "stderr": err, "out": json.loads(ls[-1]) if ls and p.returncode == 0 and ls[-1].startswith("{") else None}


def child(run_dir, o):
    return sub([REAL, "child", run_dir, json.dumps(o, ensure_ascii=False)])


def flow_main(root):
    """実の命令（cmd_design・cmd_approve・cmd_run）を、置き場・台帳・送信口だけ替えて動かす。"""
    os.environ["PLAZA_API_DISABLED"] = SENTINEL
    import spatial_step2_pw_v24_exec as X24                              # 読むだけ（受け手の外側の形）
    import spatial_step2_pw_v28_real as RE
    os.environ["PLAZA_API_DISABLED"] = SENTINEL
    root, t0, log = Path(root), time.time(), {}
    led = root / "ledger.jsonl"
    SM.S22.seed_ledger(led)
    n_mod0 = set(sys.modules)
    st0 = SM.S17.prefix_state(led, 10 ** 9)
    spec = root / "evaluation_spec.json"
    spec.write_text(json.dumps({"note": "通しの練習用"}), encoding="utf-8")
    RE.AP_DIR, RE.READY = root / "approvals", {"pilot": root / "v4_ready.json", "main": root / "v5_pilot.json"}
    RE.real_dir = lambda u: root / "runs" / RE.RUN_IDS[u]
    RE.approval_path = lambda u: root / "approvals" / f"approval_{u}_{RE.RUN_IDS[u]}.json"
    SM.REAL_LEDGER, SM.start_state, SM.SPEC = led, (lambda: {"rows": st0["rows"], "usd": st0["usd"], "sha256": st0["sha256"]}), spec
    real_assert, stopped = RE.assert_enabled, None
    try:
        real_assert()
    except SystemExit as e:
        stopped = str(e)
    RE.restore_env, RE.assert_enabled = (lambda run_id: None), (lambda: None)      # 送信禁止は解かない（許可の判定は D で別に確かめる）
    ORIG = SM.RP.RealPort24

    def make(run_id):
        E = SM.EN.env21("CS2")
        http = SM.S25.FakeHttp25(SM.S22.responders22(SCRIPTS["short"], textmap(), fh=fh_mock(E["sc"])), log=RE.real_dir(run_id.split("-")[1]) / "final_bodies" / "http_log.jsonl", faults=())
        lp = SM.S24.Loopback(http, delay=3.0)
        return ORIG("loopback", run_id, endpoint=lp.url, timeout=30)
    SM.RP.RealPort24 = lambda mode, run_id, check=None: X24.RehearsalPort(make, mode, run_id, check, False)
    f0 = SM.Sim28.support
    SM.Sim28.support = lambda self, d, m: f0(self, d, m) if d in ("N1x3_p1", "N1x3_r1") else SM.S24.S21.stub_support21(self.E)

    def call(f, *a):
        b = io.StringIO()
        try:
            with redirect_stdout(b):
                f(*a)
            r = {"exit": None}
        except SystemExit as e:
            r = {"exit": str(e)[:300]}
        ls = [x for x in b.getvalue().strip().splitlines() if x.startswith("{")]
        return dict(r, out=json.loads(ls[-1]) if ls else None)

    def ready(unit, **over):
        s, st = RE.build(unit), SM.S17.prefix_state(led, 10 ** 9)
        V.jdump(RE.READY[unit], dict({"all_ok": True, "design_sha256": {unit: s.design["design_sha256"]}, "implementation_version": s.cond["identity"]["implementation_version"], "ledger": st, "estimate": {"total_usd": 10.0, "unit_usd": {"pilot": 1.0, "main": 9.0}}, "note": "通しの練習の人工の記録"}, **over))
    snap = lambda: {str(p.relative_to(root)): M.file_sha16(p) for p in sorted(root.rglob("*")) if p.is_file() and p.suffix != ".lock" and p.name not in ("v4_ready.json", "v5_pilot.json")}  # noqa: E731
    http_n = lambda u: len(SM.rows(RE.real_dir(u) / "final_bodies/http_log.jsonl")) if RE.real_dir(u).exists() else 0  # noqa: E731

    def refuse(name, unit, f):
        a = snap()
        f()
        b = snap()
        r = call(RE.cmd_approve, unit)
        log.setdefault("refusals", {})[name] = {"exit": r["exit"], "nothing_written": snap() == b, "approval": RE.approval_path(unit).exists(), "prepared_only": a.keys() <= b.keys()}
    refuse("pilot_without_ready", "pilot", lambda: None)
    refuse("pilot_ready_not_ok", "pilot", lambda: ready("pilot", all_ok=False))
    refuse("pilot_estimate_30", "pilot", lambda: ready("pilot", estimate={"total_usd": 30.0, "unit_usd": {"pilot": 1.0, "main": 29.0}}))
    refuse("pilot_other_version", "pilot", lambda: ready("pilot", implementation_version="0" * 64))
    refuse("main_before_pilot", "main", lambda: None)
    log["run_without_approval"] = dict(call(RE.cmd_run, "pilot"), run_dir=RE.real_dir("pilot").exists())
    ready("pilot")
    log["design_pilot"], log["approve_pilot"], log["run_pilot"] = call(RE.cmd_design, "pilot"), call(RE.cmd_approve, "pilot"), call(RE.cmd_run, "pilot")
    refuse("pilot_again", "pilot", lambda: None)
    n = http_n("pilot")
    log["run_pilot_again"] = dict(call(RE.cmd_run, "pilot"), new_http=http_n("pilot") - n)
    n_led = len(SM.rows(led))
    refuse("main_without_transition", "main", lambda: None)
    refuse("main_transition_failed", "main", lambda: ready("main", all_ok=False))
    ready("main")
    keep = led.read_text(encoding="utf-8")
    refuse("main_ledger_moved", "main", lambda: led.write_text(keep + json.dumps({"run_id": "someone-else", "attempt_id": "x:1", "status": "ok", "cost_usd": 0.1, "cost_reserved_usd": 0}) + "\n", encoding="utf-8"))
    led.write_text(keep, encoding="utf-8")
    log["design_main"], log["approve_main"] = call(RE.cmd_design, "main"), call(RE.cmd_approve, "main")
    ap = V.load(RE.approval_path("main"))
    log["main_baseline"] = {"rows": ap["ledger_rows_at_approval"], "expected": n_led, "global": ap["global"], "mock": ap["mock"], "unit": ap["unit"]}
    log["run_main"] = call(RE.cmd_run, "main")
    n = http_n("main")
    log["run_main_again"] = dict(call(RE.cmd_run, "main"), new_http=http_n("main") - n)
    log["status_main"] = call(RE.cmd_status, "main")
    log["disabled_value"], log["assert_enabled_stops_when_disabled"] = os.environ.get("PLAZA_API_DISABLED"), stopped
    late = [k for k in sys.modules if k not in n_mod0 and (getattr(sys.modules[k], "__file__", None) or "").startswith(str(HERE.parent))]
    rx = re.compile(r"environ(\.setdefault\(\s*|\.update\(.*|\[)[\"']PLAZA_API_DISABLED[\"'](\]\s*=[^=]|\s*,|\s*:)")
    log["late_modules_write_disabled"] = {k: bool(rx.search(Path(sys.modules[k].__file__).read_text(encoding="utf-8"))) for k in late}
    log["scan"] = {u: {k: v for k, v in RE.build(u, V.load(RE.approval_path(u))).saved_scan().items() if k != "unexplained"} for u in ("pilot", "main")}
    log["totals_from_ledger"] = CT.ledger_use28(led, st0["rows"])
    log["sec"] = round(time.time() - t0, 1)
    (root / "flow_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def tree(d):
    return {str(p.relative_to(d)): M.file_sha16(p) for p in sorted(Path(d).rglob("*")) if p.is_file() and p.suffix != ".lock"} if Path(d).exists() else {}


def fast_main(root):
    """T の全て（関数の偽の HTTP・代用の支援処理）。1 件ずつ、停止した時は同じ保存先でもう一度動かして、送信が増えず停止が残ることも見る。"""
    root, out = Path(root), {}
    for name, (o0, _) in FAST.items():
        o = copy.deepcopy(o0)
        o.pop("unit")
        sc, d = o.pop("script"), root / name
        led = d / "ledgers" / "isolated_mock_ledger.jsonl"
        pr, fr = o.pop("prior_rows", None), o.pop("foreign_row", None)
        SM.S22.seed_ledger(led)
        if pr or fr:
            with open(led, "a", encoding="utf-8") as f:
                for i, u in enumerate(pr or [0.1]):
                    f.write(json.dumps({"run_id": "fake-nd28-pilot" if pr else "someone-else", "attempt_id": f"p{i}:1", "call_id": f"p{i}", "status": "ok", "cost_usd": u, "cost_reserved_usd": 0}) + "\n")
            if pr:
                o["prior_runs"] = ["fake-nd28-pilot"]

        def run():
            s = SM.Sim28(d, "main", "fake", None, copy.deepcopy(o), SCRIPTS[sc], textmap())
            s.fh_mock = lambda: fh_mock(s.E["sc"], o.get("fh_plan"))
            prepare(s, o)
            r = s.run()
            return s, r
        before = tree(d)
        s, r = run()
        started = (d / "identity.json").exists()
        sm = SM.summarize(d) if started else {}
        st = {f"{x}|{m}": SM.state_of(d, x, m) for x, ms in s.plan for m in ms if (d / "states" / f"{x}_{m}_state.json").exists()}
        rec = {"halted": (r.get("halted") or {}).get("reason"), "halted_by": ((r.get("halted") or {}).get("detail") if isinstance((r.get("halted") or {}).get("detail"), (str, dict)) else None), "stage": r.get("stage"), "dialogues": {k: {q: v.get(q) for q in ("reason", "class", "failure_kind", "round")} for k, v in r["dialogues"].items()}, "not_started": r["not_started"],
               "problems": (r.get("problems") or [])[:3], "nothing_written": not started and tree(d) == before, "n_http": sum(s.http.n.values()) if getattr(s, "http", None) else 0, **{k: sm.get(k) for k in ("n_sent", "n_ledger_rows", "ledger_matches_closed", "sent_twice")}, "billing_unknown": (r.get("totals") or {}).get("billing_unknown"),
               "scan_ok": s.saved_scan()["ok"] if started else None, "completion": {k: {q: v for q, v in EV24().completion23(x, PERSONS).items() if q in ("observed_all_explicit_accept", "technical_completion", "class")} for k, x in st.items()}}
        if started:
            s2, r2 = run()
            rec["again"] = {"halted": (r2.get("halted") or {}).get("reason"), "new_http": sum(s2.http.n.values()) if getattr(s2, "http", None) else 0, "ledger_rows": SM.summarize(d)["n_ledger_rows"]}
        out[name] = rec
    st, dz = SM.S17.prefix_state(root / "T1_fh_invalid_twice/ledgers/isolated_mock_ledger.jsonl", 3), None
    g = CT.global_caps28(st, [], root / "T1_fh_invalid_twice/ledgers/isolated_mock_ledger.jsonl")
    dz = {"caps": {"global": g}}
    L = root / "T1_fh_invalid_twice/ledgers/isolated_mock_ledger.jsonl"
    u = CT.ledger_use28(L, 3)
    out["global_room"] = {"use": {k: v for k, v in u.items() if k != "runs"}, "ok_small": CT.global_room28(dz, L, 0.0, 0.1) is None, "stops_at_cap": CT.global_room28(dz, L, 27.0 - u["usd"] - 0.05, 0.1) is not None, "just_under": CT.global_room28(dz, L, 27.0 - u["usd"] - 0.2, 0.1) is None,
                          "stops_at_attempts": CT.global_room28({"caps": {"global": dict(g, max_attempts=u["attempts"])}}, L, 0.0, 0.0) is not None}
    (root / "fast_log.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def EV24():
    from plaza_backend.consensus_w24 import evaluate24
    return evaluate24


def default_disabled():
    """実送信の入口の拒否（別プロセス。環境だけを替える）。.env を読む関数が呼ばれないことも確かめる。"""
    if (M.PROT / "approvals").exists() and list((M.PROT / "approvals").glob("approval_*.json")):       # 実の承認記録ができた後は、この対照を絶対に行わない
        return {"skipped": {"error": "approval record exists; this control must not run any more"}}
    import spatial_step2_pw_v28_real as RE
    code = ("import sys,os,json,runpy;sys.argv=['x','run',%r];import dotenv;L=[];dotenv.load_dotenv=lambda *a,**k:L.append(1);\n"
            "try:\n runpy.run_path(%r,run_name='__main__');r='completed'\nexcept SystemExit as e:\n r=str(e.code)\nprint(json.dumps({'exit':r[:160],'dotenv_loads':len(L)},ensure_ascii=False))")
    p, q = RE.RUN_IDS["pilot"], RE.RUN_IDS["main"]
    ev = {"no_permission": ("pilot", {"PLAZA_API_DISABLED": "1"}), "nothing_set": ("pilot", {}), "disabled_and_run_id": ("pilot", {"PLAZA_API_DISABLED": "1", "PLAZA_STEP2_REAL_API": p}), "old_run_id": ("pilot", {"PLAZA_STEP2_REAL_API": "nd24-pilot-20261222a"}), "other_unit": ("main", {"PLAZA_STEP2_REAL_API": p}),
          "pilot_without_approval": ("pilot", {"PLAZA_STEP2_REAL_API": p}), "main_without_approval": ("main", {"PLAZA_STEP2_REAL_API": q})}

    def one(it):
        n, (unit, e) = it
        env = {k: v for k, v in os.environ.items() if k not in ("PLAZA_API_DISABLED", "PLAZA_STEP2_REAL_API", "OPENAI_API_KEY")}
        env.update(e)
        r = subprocess.run([sys.executable, "-c", code % (unit, str(REAL))], cwd=str(HERE.parent), env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return n, json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {"error": r.stderr[-300:]}
    with ThreadPoolExecutor(3) as ex:
        out = dict(ex.map(one, ev.items()))
    return dict(out, run_dirs_exist=[RE.real_dir(u).exists() for u in RE.RUN_IDS])


def approval_kinds():
    """模擬・旧い版・旧い依頼・旧い台帳起点・上限の増額の承認を、実の照合の関数が受け付けない（関数の中だけ。ファイルを作らない）。"""
    import spatial_step2_pw_v28_real as RE
    s, st = RE.build("pilot"), SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9)
    ok = SM.approval_record28(s.design, SM.REAL_LEDGER, 10 ** 9, mock=False)
    chk = lambda a, d=s.design, r=s.run_id: len(CT.approval_problems28(a, r, d, SM.REAL_LEDGER, set(), "real")[0])  # noqa: E731
    olds = [V.load(p) for d in ("v17", "v23", "v24", "v25") for p in sorted((M.PW / d).rglob("approval*.json"))[:4]]
    return {"well_formed": chk(ok), "mock": chk(dict(ok, mock=True)), "missing": chk(None), "old_run_id": chk(dict(ok, run_id="nd24-old")), "old_ledger_baseline": chk(dict(ok, ledger_rows_at_approval=st["rows"] - 5)), "higher_cap": chk(dict(ok, approved_usd=5.0)), "higher_global": chk(dict(ok, **{"global": dict(ok["global"], cap_usd=40.0)})),
            "other_version": chk(dict(ok, implementation_version="0" * 64)), "old_records": [chk(dict(x, run_id=s.run_id)) for x in olds if isinstance(x, dict)], "old_records_as_is": [chk(x) for x in olds if isinstance(x, dict)]}


# ==================================================================================== 保存物の照合
FH_KEYS = {"current_proposal_id", "history", "latest_valid_proposal_id", "objects", "operations", "proposals", "regions", "role", "round", "site", "slots"}
FORBID_FH = ("evidence", "weights", "records", "unmet", "origin28", "auto_existence", "persona_id", "ゾーニング", "未達", "重み")


def histories(run_dir, d, m):
    """本人役・I′・FH の最終の本文にある公開の履歴を、保存した公開の発話と比べる（全件）。"""
    st = SM.state_of(run_dir, d, m)
    us = st["utterances"]
    out = {"P": [0, 0], "I": [0, 0], "FH": [0, 0], "fh_keys": [], "fh_forbidden": [], "n_images": []}
    for sub_ in ("persona_and_evaluator_only/bodies", "final_bodies/bodies"):
        for p in sorted((Path(run_dir) / sub_ / d).glob("*.json")):
            b = json.loads(p.read_text(encoding="utf-8"))
            if b["method"] not in (("shared", m) if m == "B" or b["role"] == "P" else (m,)) or (m == "B" and b["role"] == "FH"):
                continue
            c = b["request"]["messages"][1]["content"]
            q = json.loads(c if isinstance(c, str) else c[0]["text"])
            k = b["round"]
            before = [u for u in us if u["round"] < k]
            if b["role"] == "P":
                me = next(u for u in us if u["round"] == k and u["person"] == b["person"])
                got = [(h["speaker"], h["text"], h["reaction"], h["reaction_to"]) for h in q["public"]["utterances"]]
                want = [(u["person"], u.get("text"), u.get("reaction_choice"), u.get("reaction_to")) for u in before]
                ok = [g for g in got if g[1] or g[2]] == [w for w in want if w[1] or w[2]] and (q["public"].get("current_proposal_id") or "P000") == (me.get("about") or "P000") and q["persona_id"] == b["person"]
                out["n_images"].append(sum(1 for x in c if x.get("type") == "image_url"))
            elif b["role"] == "I":
                me = next(u for u in us if u["round"] == k and u["person"] == b["person"])
                ok = q["utterance"] == me["text"] and [(h["speaker"], h["text"], h["about"]) for h in q["context"]] == [(u["person"], u["text"], u.get("about") or "P000") for u in before if u.get("text")] and q["base_proposal"] == (me.get("about") or "P000") and isinstance(c, str)
            else:
                ok = [(h["speaker"], h["text"]) for h in q["history"] if h["text"]] == [(u["person"], u["text"]) for u in us if u["round"] <= k and u.get("text")]
                t = json.dumps(q, ensure_ascii=False)
                out["fh_keys"].append(set(q) <= FH_KEYS)
                out["fh_forbidden"] += [w for w in FORBID_FH if w in t] + (["reason"] if any("reason" in x for x in q["proposals"]) else []) + ([] if isinstance(c, str) else ["image"])
            out[b["role"]][0] += 1
            out[b["role"]][1] += int(not ok)
    return out


def compare_resume(a, r):
    sa, sr = SM.state_of(a, "N1x3_r1", "B"), SM.state_of(r, "N1x3_r1", "B")
    fin = lambda d: {(x["role"], x["round"], x["person"]): x["final_sha"] for x in SM.rows(d / "final_bodies/final_log.jsonl") if x["method"] in ("shared", "B")}  # noqa: E731
    sm = SM.summarize(r)
    return {"same_layouts": [(p["proposal_id"], p.get("state_key"), p.get("cand_id")) for p in sa["proposals"]] == [(p["proposal_id"], p.get("state_key"), p.get("cand_id")) for p in sr["proposals"]], "same_end": sa["terminated"] == sr["terminated"], "same_bodies": fin(a) == fin(r), "resumed": sr["resumed"], "sent_twice": sm["sent_twice"],
            "ledger_matches_closed": sm["ledger_matches_closed"], "n_sent": sm["n_sent"], "n_http": sm["n_http"], "n_ledger_rows": sm["n_ledger_rows"], "tables": sorted(p.name for p in (r / "tables").rglob("*.xz")) == sorted(p.name for p in (a / "tables").rglob("*.xz"))}


def run_all(only=None):
    def go(n):
        t0 = time.time()
        if n == "D":
            r = default_disabled()
        elif n == "F":
            r = sub([__file__, "flow", TMPI / "F"])
            r["log"] = V.load(TMPI / "F/flow_log.json") if r["rc"] == 0 else None
        elif n == "T":
            r = sub([__file__, "fast", TMPI / "T"])
            r["log"] = V.load(TMPI / "T/fast_log.json") if r["rc"] == 0 else None
        elif n == "R":
            r = {"first": child(TMPI / "R", dict(RB, stop_at="round1:I:X", stop_method="B")), "second": child(TMPI / "R", dict(RB))}
        else:
            r = child(TMPI / n, dict(JOBS[n]))
        return n, dict(r, job_sec=round(time.time() - t0, 1))
    todo = [n for n in ("A1", "A2", "F", "N", "K", "R", "Z", "T", "D") if only is None or n in only]
    for n in todo:
        shutil.rmtree(TMPI / n, ignore_errors=True)
        if n in ("F", "T"):
            (TMPI / n).mkdir(parents=True)
    with ThreadPoolExecutor(5) as ex:
        return dict(ex.map(go, todo))


def evaluate(names=("A1", "A2", "K", "Z"), procs=4):
    import spatial_step2_pw_v28_eval as EV
    out = {}
    for n in names:
        plan = [(d, ms) for d, ms in JOBS[n]["plan"]]
        w = {k: ([x for x in v if x["dialogue"] == plan[0][0]] if isinstance(v, list) else v) for k, v in MOCK_WISHES.items()}
        E = SM.EN.env21("CS2")
        bad = EV.E28.list_problems28(w, EV.openings(TMPI / n, plan), {x["key"] for x in E["vocab15"]["available_items"]}, E["scopes"])
        ev, det = EV.evaluate_run28(TMPI / n, plan, w, procs, TMPI / "eval")
        ev["cost_time"] = EV.cost_time(TMPI / n, plan)
        out[n] = {"list_problems": bad, "judge": EV.judge(ev, plan), "ev": json.loads(json.dumps(ev, ensure_ascii=False, default=str)), "n_detail": len(det)}
    return out


def judge(res, ev, hist, led0):
    G = M.V.load(M.PROT / "prereg_v28.json")["integration"]["criteria"]
    F, TT, crit = (res["F"].get("log") or {}), (res["T"].get("log") or {}), {}
    att = {(n, a["dialogue"], a["attempt"]): a for n in ev for a in ev[n]["ev"]["attempts"]}
    dl = {k: v for n in ("A1", "A2") for k, v in ev[n]["ev"]["dialogues"].items()}
    ok_child = lambda n: res[n]["rc"] == 0 and res[n]["out"]["halted"] is None and not res[n]["out"]["not_started"]  # noqa: E731
    crit[G[0]] = all(ok_child(n) for n in ("A1", "A2")) and len(dl) == 4 and all(v["status"] == "技術的に完遂" for v in dl.values()) and all(all(ev[n]["judge"].values()) and not ev[n]["list_problems"] and ev[n]["n_detail"] == 4 for n in ("A1", "A2")) and ev["A2"]["injected_detected"] and all(r["change"] != "未確定" for n in ("A1", "A2") for r in ev[n]["ev"]["opening_wishes"])
    crit[G[1]] = all(h[r][0] > 0 and h[r][1] == 0 for h in hist.values() for r in (("P", "I") if "|B" in h["name"] else ("P",))) and all(set(h["n_images"]) == {2} for h in hist.values())
    crit[G[2]] = all(h["FH"][0] > 0 and h["FH"][1] == 0 and all(h["fh_keys"]) and not h["fh_forbidden"] for h in hist.values() if "|FH" in h["name"]) and TT["T7_boundary_fh"]["halted"] == "boundary_stop"
    cls = lambda n, m: [a["class"] for (x, d, _), a in att.items() if x == n and d.endswith("|" + m)]  # noqa: E731
    u2 = {u["utterance_id"]: u for u in dl["N1x5_r1|B"]["utterances"]}
    crit[G[3]] = cls("A1", "FH") == ["proposed", "invalid_content", "proposed"] and cls("A2", "FH")[1] == "no_change" == cls("A2", "B")[1] and u2["round2-X"]["text"] is None and u2["round2-X"]["reaction_choice"] == "hold" and u2["round2-Y"]["text"] is None and u2["round2-Y"]["reaction_choice"] is None and all(len(cls("A2", m)) == 3 for m in ("B", "FH"))
    crit[G[4]] = all(a["chain"]["c13_presented"] is not False and a["chain"]["c14_reaction"] is not False and a["chain"]["c12_base"] for a in att.values()) and all(not v["seen_mismatches"] for v in dl.values())
    crit[G[5]] = all(v["terminated"]["reason"] == "all_explicit_accept" and v["terminated"]["round"] == "round3" and v["termination_consistent"] for v in dl.values()) and [u2[f"round1-{p}"]["reaction_choice"] for p in PERSONS] == ["conditional_accept", "hold"] and TT["T9_two_no_layout"]["dialogues"]["N1x3_r1|FH"]["reason"] == "consecutive_no_layout_attempts" \
        and all(x["reason"] == "max_proposals_after_final_reaction" for x in TT["T10_max_attempts"]["dialogues"].values())
    c11 = TT["T11_iprime_fails_after_accept"]
    crit[G[6]] = c11["dialogues"]["N1x3_r1|B"]["reason"] == "technical_failure" and c11["completion"]["N1x3_r1|B"]["observed_all_explicit_accept"] and not c11["completion"]["N1x3_r1|B"]["technical_completion"]
    scans = [res[n]["out"]["scan"] for n in ("A1", "A2", "N", "K", "Z")] + [res["R"]["second"]["out"]["scan"]] + list(F["scan"].values())
    crit[G[7]] = all(s["ok"] and s["n_unexplained"] == 0 for s in scans) and all(TT[k]["halted"] == "boundary_stop" for k in ("T7_boundary_fh", "T8_boundary_before_owner")) and all(v["scan_ok"] for k, v in TT.items() if k.startswith("T") and v.get("scan_ok") is not None and k != "T8_boundary_before_owner")
    q = res["R"]["compare"]
    crit[G[8]] = res["R"]["first"]["rc"] == 17 and all(q[k] for k in ("same_layouts", "same_end", "same_bodies", "ledger_matches_closed", "tables")) and q["sent_twice"] == 0 and q["resumed"] == 1 and q["n_sent"] == q["n_http"] == q["n_ledger_rows"] and all(v["again"]["new_http"] == 0 for v in TT.values() if isinstance(v, dict) and v.get("again") and v["halted"]) and F["run_pilot_again"]["new_http"] == F["run_main_again"]["new_http"] == 0
    D, AK = res["D"], res["approval_kinds"]
    crit[G[9]] = all("error" not in x and x["exit"] != "completed" and x["dotenv_loads"] == 0 for k, x in D.items() if isinstance(x, dict)) and D["run_dirs_exist"] == [False, False] and AK["well_formed"] == 0 and all(AK[k] > 0 for k in AK if k not in ("well_formed", "old_records", "old_records_as_is")) and all(x > 0 for x in AK["old_records"] + AK["old_records_as_is"]) \
        and all(TT[k]["n_http"] == 0 and TT[k]["nothing_written"] and TT[k]["stage"] == "preflight" for k in ("T14_foreign_row", "T15_no_approval", "T16_old_request", "T17_other_version", "T18_model")) and all(v["exit"] and v["nothing_written"] for v in F["refusals"].values()) and all(v["again"]["halted"] == v["halted"] for v in TT.values() if isinstance(v, dict) and v.get("again") and v["halted"]) \
        and F["disabled_value"] == SENTINEL and not any(F["late_modules_write_disabled"].values()) and bool(F["assert_enabled_stops_when_disabled"]) and CT.file_sha28(SM.REAL_LEDGER) == led0 == SM.start_state()["sha256"]
    gr = TT["global_room"]
    crit[G[10]] = TT["T6_unit_cap"]["halted"] in ("budget_cap_reached", "cap_reached") and TT["T13_prior_over"]["n_http"] == 0 and TT["T13_prior_over"]["nothing_written"] and all(gr[k] for k in ("ok_small", "stops_at_cap", "just_under", "stops_at_attempts")) and TT["T3_unknown_once"]["halted"] is None and TT["T3_unknown_once"]["billing_unknown"] == 1 \
        and bool(TT["T4_unknown_and_429"]["halted"]) and TT["T4_unknown_and_429"]["billing_unknown"] == 2 and len(TT["T4_unknown_and_429"]["not_started"]) > 0
    done = lambda k: [n for n, v in TT[k]["completion"].items() if v["technical_completion"]]  # noqa: E731
    pm, mm = F["run_pilot"]["out"], F["run_main"]["out"]
    crit[G[11]] = len(done("T1_fh_invalid_twice")) == 3 and TT["T1_fh_invalid_twice"]["halted"] is None and sorted(done("T2_opening_fails")) == ["N1x5_r1|B", "N1x5_r1|FH"] and len(done("T3_unknown_once")) == 3 and TT["T5_internal"]["halted"] and len(TT["T5_internal"]["not_started"]) == 3 and TT["T12_silent_retry_once"]["halted"] is None and TT["T12_silent_retry_once"]["n_http"] == TT["T12_silent_retry_once"]["n_ledger_rows"]
    extra = {"H1 実の命令の流れ: 予備 1 対話 → 移行の記録 → 本比較 8 対話が、停止なしで終わり、台帳の起点・通算が合う": pm["halted"] is None and pm["n_ended"] == 1 and mm["halted"] is None and mm["n_ended"] == mm["n_planned"] == 8 and mm["n_technical_incomplete"] == 0 and F["main_baseline"]["rows"] == F["main_baseline"]["expected"] and F["main_baseline"]["mock"] is False
             and F["totals_from_ledger"]["attempts"] == pm["totals"]["n_attempts"] + mm["totals"]["n_attempts"],
             "H2 項目が 11 個以上の時は、方式の適用不能（method_not_applicable）として配置を作らず、2 試行で終わる。別の方式に切り替えない": res["N"]["rc"] == 0 and res["N"]["out"]["halted"] is None and [a["raw_kind"] for a in res["N"]["attempts"]] == ["method_not_applicable"] * 2 and res["N"]["out"]["dialogues"]["N1x3_p1|B"]["reason"] == "consecutive_no_layout_attempts",
             "H3 片方・双方に重みのつく希望がない対話が、内部例外なしに、採点・提示・反応・評価まで通る（重みのない人の効用は表に 0 と空で残す）": all(ok_child(n) and all(v["status"] == "技術的に完遂" for v in ev[n]["ev"]["dialogues"].values()) and all(q for k, q in ev[n]["judge"].items()) for n in ("K", "Z")) and [a["selection"]["weights"].get("Y") for a in ev["K"]["ev"]["attempts"]][0] == {}}
    return dict(crit, **extra)


def cmd_integ(a):
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES, impl_files=IMPL, implemented="実送信の入口（単位別・全体の上限、予備から本比較への移行）、候補別の採点表の保存、独立評価の本体") as u:
        t0, led0 = time.time(), CT.file_sha28(SM.REAL_LEDGER)
        shutil.rmtree(TMPI, ignore_errors=True)
        res, crit, ev, hist = collect(run_all(), a.procs, led0)
        u.criteria = crit
        slim = {n: {k: v for k, v in x["ev"].items() if k not in ("person_time", "later_wishes")} | {"list_problems": x["list_problems"], "judge": x["judge"], "judge_raw": x.get("judge_raw"), "injected_detected": x.get("injected_detected"), "n_person_time": len(x["ev"]["person_time"]), "n_later": len(x["ev"]["later_wishes"])} for n, x in ev.items()}
        u.save("v3/v3_integ.json", M.head(UNIT, "integration_v28", FILES, criteria=dict(crit), runs=res, evaluation=slim, histories=hist, code_sha=SM.code_sha(), sec=round(time.time() - t0, 1), note=COND["difference_from_real"]))
        u.findings = [f"A1・A2 の 4 対話、予備 1 ＋本比較 8 対話の流れ、失敗・停止の対照 {len(FAST)} 種、起動の拒否 {len(res['D']) - 1} 種"]
        u.unverified = ["実 LLM の応答・使用量・応答時間"]
    M.show(crit)


def collect(res, procs, led0):
    res["approval_kinds"] = approval_kinds()
    if res["R"]["second"]["rc"] == 0 and res["A1"]["rc"] == 0:
        res["R"]["compare"] = compare_resume(TMPI / "A1", TMPI / "R")
    if res["N"]["rc"] == 0:
        s = SM.state_of(TMPI / "N", "N1x3_p1", "B")
        res["N"]["attempts"] = [{k: x.get(k) for k in ("proposal_id", "raw_kind", "class", "valid")} for x in s["attempt_log"]]
    hist = {f"{n}:{d}|{m}": dict(histories(TMPI / n, d, m), name=f"{d}|{m}") for n in ("A1", "A2") for d, ms in JOBS[n]["plan"] for m in ms}
    ev = evaluate(procs=max(2, procs))
    x = next(a for a in ev["A2"]["ev"]["attempts"] if (a["dialogue"], a["attempt"]) == INJECTED)      # 候補を基準案だけに絞った注入。評価はこの試行だけを不一致として見つけるはず
    ev["A2"]["injected_detected"] = x["match"]["not_matched"] == ["candidates"] and x["chain"]["c6"] is False and [k for k, v in x["chain"].items() if v is False] == ["c6"]
    rest = [a for a in ev["A2"]["ev"]["attempts"] if a is not x]
    ev["A2"]["judge_raw"], ev["A2"]["judge"] = ev["A2"]["judge"], {k: (all(v is not False for a in rest for v in a["chain"].values()) if k.startswith("Q4") else all(a["match"]["overall"] != "mismatch" for a in rest) if k.startswith("Q5") else v) for k, v in ev["A2"]["judge"].items()}
    return res, judge(res, ev, hist, led0), ev, hist


COMMANDS = {"integ": cmd_integ}
if __name__ == "__main__" and len(_ARGV) > 2 and _ARGV[1] == "flow":
    flow_main(_ARGV[2])
elif __name__ == "__main__" and len(_ARGV) > 2 and _ARGV[1] == "fast":
    fast_main(_ARGV[2])
elif __name__ == "__main__" and len(_ARGV) > 2 and _ARGV[1] == "dev":          # 条件を書く前の試し（保存先は一時領域だけ）
    for k_, v_ in run_all(_ARGV[2:]).items():
        print(k_, json.dumps(v_, ensure_ascii=False, default=str)[:7000])
