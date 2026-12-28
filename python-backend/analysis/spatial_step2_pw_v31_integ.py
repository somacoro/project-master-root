"""偽通信での統合確認（送信しない・実台帳に書かない。人工の台本だけ）（pw-dev-v31）。spatial_step2_pw_v29_integ.py から analysis/spatial_step2_pw_v31_gen.py で機械的に作った（直接は編集しない。v29 は変えていない）。

差: 対象を v31 の入口・承認・保存先にし、実の支援処理は、比較・当巡の優先・条件つきの譲歩・名指しの操作・明示の必須を含む新しい台本 C と、その中断・再開 R で通す。支援の処理が v29 と同じなので、v29 で確かめた台本（S・Z・H・A）は動かさない
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_integ.py run [項目,…]    … 項目の実行（結果は一時の保存先）
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_integ.py judge            … 判定して runs/…/v4/v4_integ.json に保存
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
import spatial_step2_pw_v31_lib as M  # noqa: E402
import spatial_step2_pw_v31_script as SC  # noqa: E402
import spatial_step2_pw_v31_sim as SM  # noqa: E402

sys.argv = _ARGV
V, CT, PERSONS = M.V, SM.CT, SM.PERSONS
SCRIPTS, textmap = SC.SCRIPTS, SC.textmap
REAL = HERE / "spatial_step2_pw_v31_real.py"
TMPI = M.TMP / "integ"
SENTINEL = "1:rehearsal"
P5, P3 = [["N1x5_v31", ["B"]]], [["N1x3_v31", ["B"]]]
JOBS = {"C": {"unit": "d3", "script": "compare", "plan": P3, "n_proc": 2}}
RB = {"unit": "d3", "script": "compare", "plan": P3, "n_proc": 2}
_f = lambda role, ns, kind="not_json": [{"kind": kind, "role": role, "n": n} for n in ns]  # noqa: E731
ST = {"unit": "d5", "script": "flow", "plan": P5, "support": "stub", "port": "fake"}
FAST = {
    "T1_max6": (dict(ST, script="never"), "6 回の提案の後、最後の反応を取って終わる"),
    "T2_p_invalid_once": (dict(ST, faults=_f("P", (1,))), "形式不正は 1 回だけ再試行して続ける"),
    "T3_p_invalid_twice": (dict(ST, faults=_f("P", (1, 2))), "2 回続けて形式不正なら、その対話を技術的に未完了とする"),
    "T4_i_empty_twice": (dict(ST, faults=_f("I", (3, 4), "truncated_empty")), "I′ の空の応答が 2 回続いたら、技術的に未完了"),
    "T5_unknown_once": (dict(ST, faults=_f("P", (3,), "timeout")), "課金不明は留保し、再送しない。その対話は終わる"),
    "T6_429": (dict(ST, faults=_f("I", (3,), "http_429")), "429 は留保し、再送しない"),
    "T7_unit_cap": (dict(ST, caps_over={"approved_usd": 0.3}), "単位の費用の上限で停止"),
    "T8_foreign_row": (dict(ST, foreign_row=True), "起点の後に別の実行の行があり、始めない"),
    "T9_no_approval": (dict(ST, no_approval=True), "承認記録がなく、始めない"),
    "T10_effort_low_for_I": (dict(ST, model_over={"I": {"reasoning_effort": "low"}}), "I′ の推論の設定が承認と違い、始めない"),
    "T11_effort_medium_for_P": (dict(ST, model_over={"P": {"reasoning_effort": "medium"}}), "本人役の推論の設定が承認と違い、始めない"),
    "T12_output_cap": (dict(ST, model_over={"I": {"max_completion_tokens": 9000}}), "出力の上限が承認より大きく、始めない"),
    "T13_seven_proposals": (dict(ST, max_proposals=7), "提案の回数が承認より多く、始めない"),
    "T14_priority_in_public": (dict(ST, mix=True), "公開の場面に順位の文が入る対照。I′ の本文を送る前に停止"),
    "T15_priority_said_by_other": (dict(ST, say_other=True), "相手の順位の文が、本人の公開より前に発話へ入る対照。停止"),
    "T16_internal": (dict(ST, inject={"stage": "validator:P", "n": 3}), "内部例外で停止"),
    "T17_old_approval": (dict(ST, approval_over={"basis": {"request_sha256": "0" * 64}}), "別の依頼に基づく承認で、始めない"),
    "T18_other_version": (dict(ST, approval_over={"implementation_version": "0" * 64}), "別の実行版の承認で、始めない"),
}


def prepare(s, o):
    """違反の対照（順位の文は、実行時に読むだけで、ファイルに書かない）。"""
    d = s.plan[0][0]
    if o.get("mix"):
        s.scene_extra = {(d, "B"): s.priority[d]["X"][0]}
    if o.get("say_other"):
        s.sayings = {("X", 0): s.priority[d]["Y"][0]}


def sub(args, timeout=5400, disabled="1", env_extra=None):
    env = dict(os.environ, PLAZA_API_DISABLED=disabled, **(env_extra or {}))
    env.pop("PLAZA_STEP2_REAL_API", None)
    p = subprocess.run([sys.executable] + [str(x) for x in args], cwd=str(HERE.parent), env=env, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    err = "\n".join(x for x in (p.stderr or "").splitlines() if "findfont" not in x)[-1800:] or None
    ls = (p.stdout or "").strip().splitlines()
    return {"rc": p.returncode, "stderr": err, "out": json.loads(ls[-1]) if ls and p.returncode == 0 and ls[-1].startswith("{") else None}


def child(run_dir, o):
    return sub([REAL, "child", run_dir, json.dumps(o, ensure_ascii=False)])


def tree(d):
    return {str(p.relative_to(d)): M.file_sha16(p) for p in sorted(Path(d).rglob("*")) if p.is_file() and p.suffix != ".lock"} if Path(d).exists() else {}


def fast_main(root, only=None):
    root, out = Path(root), {}
    for name, (o0, _) in FAST.items():
        if only and name.split("_")[0] not in only:
            continue
        o = copy.deepcopy(o0)
        unit, sc, d = o.pop("unit"), o.pop("script"), root / name
        shutil.rmtree(d, ignore_errors=True)
        led = d / "ledgers" / "isolated_mock_ledger.jsonl"
        fr = o.pop("foreign_row", None)
        SM.S22.seed_ledger(led)
        if fr:
            with open(led, "a", encoding="utf-8") as f:
                f.write(json.dumps({"run_id": "someone-else", "attempt_id": "p0:1", "call_id": "p0", "status": "ok", "cost_usd": 0.1, "cost_reserved_usd": 0}) + "\n")

        def run():
            s = SM.Sim31(d, unit, "fake", None, copy.deepcopy(o), SCRIPTS[sc], textmap())
            prepare(s, o)
            return s, s.run()
        before = tree(d)
        try:
            s, r = run()
        except Exception as e:  # noqa: BLE001
            out[name] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
            continue
        started = (d / "identity.json").exists()
        sm = SM.summarize(d) if started else {}
        fin = SM.rows(d / "final_bodies/final_log.jsonl")
        rec = {"halted": (r.get("halted") or {}).get("reason"), "stage": r.get("stage"), "dialogues": {k: {q: v.get(q) for q in ("reason", "class", "n_proposals")} for k, v in (r.get("dialogues") or {}).items()}, "problems": (r.get("problems") or [])[:3], "nothing_written": not started and tree(d) == before,
               "n_http": sum(s.http.n.values()) if getattr(s, "http", None) else 0, **{k: sm.get(k) for k in ("n_sent", "n_ledger_rows", "ledger_matches_closed", "n_settled", "n_billing_unknown", "sent_twice")}, "scan_ok": s.saved_scan()["ok"] if started else None, "calls": {q: sum(1 for x in fin if x["role"] == q) for q in ("P", "I", "FH")}}
        if started:
            s2, r2 = run()
            rec["again"] = {"halted": (r2.get("halted") or {}).get("reason"), "new_http": sum(s2.http.n.values()) if getattr(s2, "http", None) else 0, "ledger_rows": SM.summarize(d)["n_ledger_rows"]}
        out[name] = rec
        print(name, json.dumps(rec, ensure_ascii=False)[:420], file=sys.stderr, flush=True)
    L = root / "T1_max6/ledgers/isolated_mock_ledger.jsonl"
    if only and "T1" not in only:
        (root / f"fast_log.{only[0]}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        return
    st = SM.S17.prefix_state(L, 3)
    g = CT.global_caps31(st, [], L)
    u, dz = CT.ledger_use31(L, 3), {"caps": {"global": g}}
    out["global_room"] = {"use": {k: v for k, v in u.items() if k != "runs"}, "ok_small": CT.global_room31(dz, L, 0.0, 0.1) is None, "stops_at_cap": CT.global_room31(dz, L, 8.0 - u["usd"] - 0.05, 0.1) is not None,
                          "stops_at_attempts": CT.global_room31({"caps": {"global": dict(g, max_attempts=u["attempts"])}}, L, 0.0, 0.0) is not None}
    (root / f"fast_log.{only[0] if only else 'all'}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def flow_main(root):
    """実の命令（design・approve・run）を、置き場・台帳・送信口だけ替えて動かす。支援処理は代用（実の支援処理は A・H・Z・S で通す）。"""
    os.environ["PLAZA_API_DISABLED"] = SENTINEL
    import spatial_step2_pw_v24_exec as X24                              # 読むだけ（受け手の外側の形）
    import spatial_step2_pw_v31_real as RE
    os.environ["PLAZA_API_DISABLED"] = SENTINEL
    root, t0, log = Path(root), time.time(), {}
    doc = root / "author_approval_mock.md"                                # 承認の本文の置き場だけを替える（一時の保存先の模擬の文書）
    CT.APPROVAL_DOC31 = str(doc)
    led = root / "ledger.jsonl"
    SM.S22.seed_ledger(led)
    st0 = SM.S17.prefix_state(led, 10 ** 9)
    RE.AP_DIR, RE.READY = root / "approvals", {"d5": root / "v4_ready.json", "d3": root / "v5_d5.json"}
    RE.real_dir = lambda u: root / "runs" / RE.RUN_IDS[u]
    RE.approval_path = lambda u: root / "approvals" / f"approval_{u}_{RE.RUN_IDS[u]}.json"
    SM.REAL_LEDGER, SM.start_state = led, (lambda: {"rows": st0["rows"], "usd": st0["usd"], "sha256": st0["sha256"]})
    stopped = None
    try:
        RE.assert_enabled()
    except SystemExit as e:
        stopped = str(e)
    RE.restore_env, RE.assert_enabled = (lambda run_id: None), (lambda: None)      # 送信禁止は解かない（許可の判定は D で別に確かめる）
    ORIG = SM.RP.RealPort24

    def make(run_id):
        http = SM.S28.S25.FakeHttp25(SM.S22.responders22(SCRIPTS["short"], textmap()), log=RE.real_dir(run_id.split("-")[1]) / "final_bodies" / "http_log.jsonl", faults=())
        lp = SM.S24.Loopback(http, delay=0.5)
        return ORIG("loopback", run_id, endpoint=lp.url, timeout=30)
    SM.RP.RealPort24 = lambda mode, run_id, check=None: X24.RehearsalPort(make, mode, run_id, check, False)
    SM.Sim31.support = lambda self, d, m: SM.S24.S21.stub_support21(self.E)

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
        V.jdump(RE.READY[unit], dict({"all_ok": True, "design_sha256": {unit: s.design["design_sha256"]}, "implementation_version": s.cond["identity"]["implementation_version"], "ledger": st, "official_checked_on": time.strftime("%Y-%m-%d"), "estimate": {"total_usd": 4.0, "unit_usd": {"d5": 2.0, "d3": 2.0}}}, **over))
    snap = lambda: {str(p.relative_to(root)): M.file_sha16(p) for p in sorted(root.rglob("*")) if p.is_file() and p.suffix != ".lock" and p.name not in ("v4_ready.json", "v5_d5.json")}  # noqa: E731
    http_n = lambda u: len(SM.rows(RE.real_dir(u) / "final_bodies/http_log.jsonl")) if RE.real_dir(u).exists() else 0  # noqa: E731

    def refuse(name, unit, f):
        f()
        b = snap()
        r = call(RE.cmd_approve, unit)
        log.setdefault("refusals", {})[name] = {"exit": r["exit"], "nothing_written": snap() == b}
    refuse("d5_without_ready", "d5", lambda: None)
    refuse("d5_without_author_document", "d5", lambda: ready("d5"))
    refuse("d5_document_names_other_run", "d5", lambda: doc.write_text("mock: nd31-d3-20261224a\n", encoding="utf-8"))
    doc.write_text("mock: " + " ".join(RE.RUN_IDS.values()) + "\n", encoding="utf-8")
    refuse("d5_docs_checked_on_another_day", "d5", lambda: ready("d5", official_checked_on="2026-12-01"))
    refuse("d5_ready_not_ok", "d5", lambda: ready("d5", all_ok=False))
    refuse("d5_estimate_30", "d5", lambda: ready("d5", estimate={"total_usd": 30.0, "unit_usd": {"d5": 1.0, "d3": 29.0}}))
    refuse("d5_other_version", "d5", lambda: ready("d5", implementation_version="0" * 64))
    refuse("d3_before_d5", "d3", lambda: None)
    log["run_without_approval"] = dict(call(RE.cmd_run, "d5"), run_dir=RE.real_dir("d5").exists())
    ready("d5")
    log["design_d5"], log["approve_d5"], log["run_d5"] = call(RE.cmd_design, "d5"), call(RE.cmd_approve, "d5"), call(RE.cmd_run, "d5")
    refuse("d5_again", "d5", lambda: None)
    n = http_n("d5")
    log["run_d5_again"] = dict(call(RE.cmd_run, "d5"), new_http=http_n("d5") - n)
    refuse("d3_without_transition", "d3", lambda: None)
    refuse("d3_transition_failed", "d3", lambda: ready("d3", all_ok=False))
    ready("d3")
    keep = led.read_text(encoding="utf-8")
    refuse("d3_ledger_moved", "d3", lambda: led.write_text(keep + json.dumps({"run_id": "someone-else", "attempt_id": "x:1", "status": "ok", "cost_usd": 0.1, "cost_reserved_usd": 0}) + "\n", encoding="utf-8"))
    led.write_text(keep, encoding="utf-8")
    log["design_d3"], log["approve_d3"], log["run_d3"] = call(RE.cmd_design, "d3"), call(RE.cmd_approve, "d3"), call(RE.cmd_run, "d3")
    log["status_d3"] = call(RE.cmd_status, "d3")
    log["disabled_value"], log["assert_enabled_stops_when_disabled"] = os.environ.get("PLAZA_API_DISABLED"), stopped
    log["scan"] = {u: {k: v for k, v in RE.build(u, V.load(RE.approval_path(u))).saved_scan().items() if k != "unexplained"} for u in ("d5", "d3")}
    log["totals_from_ledger"] = CT.ledger_use31(led, st0["rows"])
    log["sec"] = round(time.time() - t0, 1)
    (root / "flow_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def default_disabled():
    """実送信の入口の拒否（別プロセス。環境だけを替える）。.env を読む関数が呼ばれないことも確かめる。"""
    if (M.PROT / "approvals").exists() and list((M.PROT / "approvals").glob("approval_*.json")):       # 実の承認記録ができた後は、この対照を絶対に行わない
        return {"skipped": "approval record exists; this control must not run any more"}
    import spatial_step2_pw_v31_real as RE
    code = ("import sys,os,json,runpy;sys.argv=['x','run',%r];import dotenv;L=[];dotenv.load_dotenv=lambda *a,**k:L.append(1);\n"
            "try:\n runpy.run_path(%r,run_name='__main__');r='completed'\nexcept SystemExit as e:\n r=str(e.code)\nprint(json.dumps({'exit':r[:160],'dotenv_loads':len(L)},ensure_ascii=False))")
    p, q = RE.RUN_IDS["d5"], RE.RUN_IDS["d3"]
    ev = {"no_permission": ("d5", {"PLAZA_API_DISABLED": "1"}), "nothing_set": ("d5", {}), "disabled_and_run_id": ("d5", {"PLAZA_API_DISABLED": "1", "PLAZA_STEP2_REAL_API": p}), "old_run_id": ("d5", {"PLAZA_STEP2_REAL_API": "nd29-d5-20261224a"}), "other_unit": ("d5", {"PLAZA_STEP2_REAL_API": q}),
          "d5_without_approval": ("d5", {"PLAZA_STEP2_REAL_API": p}), "d3_without_approval": ("d3", {"PLAZA_STEP2_REAL_API": q})}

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
    """模擬・旧い版・旧い台帳起点・上限の増額の承認を、実の照合の関数が受け付けない（関数の中だけ。ファイルを作らない）。"""
    import spatial_step2_pw_v31_real as RE
    s, st = RE.build("d5"), SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9)
    ok = SM.approval_record31(s.design, SM.REAL_LEDGER, 10 ** 9, mock=False)
    chk = lambda a: len(CT.approval_problems31(a, s.run_id, s.design, SM.REAL_LEDGER, set(), "real")[0])  # noqa: E731
    olds = [V.load(p) for d in ("v17", "v23", "v24", "v25", "v28", "v29") for p in sorted((M.OUT31.parent / d).rglob("approval*.json"))[:4]]
    return {"well_formed": chk(ok), "mock": chk(dict(ok, mock=True)), "missing": chk(None), "old_run_id": chk(dict(ok, run_id="nd29-d5-20261224a")), "old_ledger_baseline": chk(dict(ok, ledger_rows_at_approval=st["rows"] - 5)), "higher_cap": chk(dict(ok, approved_usd=5.0)),
            "other_version": chk(dict(ok, implementation_version="0" * 64)), "old_records": [chk(dict(x, run_id=s.run_id)) for x in olds if isinstance(x, dict)], "old_records_as_is": [chk(x) for x in olds if isinstance(x, dict)]}


def histories(run_dir, d):
    """本人役・I′ の最終の本文にある公開の履歴を、保存した公開の発話と比べる（全件）。順位の欄は本人役の本文だけにあり、内容が本人の 2 文と同じ。"""
    st = SM.state_of(run_dir, d, "B")
    us, pri = st["utterances"], V.load(M.PRIORITY)["groups"]
    grp = dict(zip(PERSONS, map(str, SM.S28.SCENES[d.split("_")[0]])))
    out = {"P": [0, 0], "I": [0, 0], "FH": [0, 0], "n_images": [], "priority_ok": [0, 0]}
    for sub_ in ("persona_and_evaluator_only/bodies", "final_bodies/bodies"):
        for p in sorted((Path(run_dir) / sub_ / d).glob("*.json")):
            b = json.loads(p.read_text(encoding="utf-8"))
            c = b["request"]["messages"][1]["content"]
            q, k = json.loads(c if isinstance(c, str) else c[0]["text"]), b["round"]
            before = [u for u in us if u["round"] < k]
            if b["role"] == "P":
                me = next(u for u in us if u["round"] == k and u["person"] == b["person"])
                got = [(h["speaker"], h["text"], h["reaction"], h["reaction_to"]) for h in q["public"]["utterances"]]
                want = [(u["person"], u.get("text"), u.get("reaction_choice"), u.get("reaction_to")) for u in before]
                ok = [g for g in got if g[1] or g[2]] == [w for w in want if w[1] or w[2]] and (q["public"].get("current_proposal_id") or "P000") == (me.get("about") or "P000") and q["persona_id"] == b["person"]
                out["n_images"].append(sum(1 for x in c if x.get("type") == "image_url"))
                out["priority_ok"][0] += 1
                out["priority_ok"][1] += int(q["private"].get("priority_order") != pri[grp[b["person"]]] or "priority_order" in json.dumps(q["public"], ensure_ascii=False))
            else:
                me = next(u for u in us if u["round"] == k and u["person"] == b["person"])
                ok = q["utterance"] == me["text"] and [(h["speaker"], h["text"], h["about"]) for h in q["context"]] == [(u["person"], u["text"], u.get("about") or "P000") for u in before if u.get("text")] and q["base_proposal"] == (me.get("about") or "P000") and "priority_order" not in json.dumps(b, ensure_ascii=False)
            out[b["role"]][0] += 1
            out[b["role"]][1] += int(not ok)
    return out


def run_all(only=None):
    def go(n):
        t0 = time.time()
        if n == "D":
            r = default_disabled()
        elif n == "F":
            r = sub([__file__, "flow", TMPI / "F"])
            r["log"] = V.load(TMPI / "F/flow_log.json") if r["rc"] == 0 else None
        elif n == "T":
            names = [x.split("_")[0] for x in FAST]
            with ThreadPoolExecutor(3) as ex2:                             # 独立な 3 組に分けて同時に動かす
                rs = list(ex2.map(lambda g: sub([__file__, "fast", TMPI / "T", ",".join(g)]), [names[i::3] for i in range(3)]))
            r = {"rc": max(abs(x["rc"]) for x in rs), "stderr": "\n".join(x["stderr"][-300:] for x in rs if x["rc"]) or None, "log": {k: v for p in sorted((TMPI / "T").glob("fast_log.*.json")) for k, v in V.load(p).items()}}
        elif n == "R":
            r = {"first": child(TMPI / "R", dict(RB, stop_at="round2:I:X", stop_method="B")), "second": child(TMPI / "R", dict(RB))}
        else:
            r = child(TMPI / n, dict(JOBS[n]))
        r = dict(r, job_sec=round(time.time() - t0, 1), at=M.now(), code_sha=SM.code_sha())
        (TMPI / f"{n}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(n, r["job_sec"], (r.get("stderr") or "")[-600:], flush=True)
        return n, r
    todo = [n for n in ("C", "R", "T", "F", "D") if only is None or n in only]
    TMPI.mkdir(parents=True, exist_ok=True)
    for n in todo:
        shutil.rmtree(TMPI / n, ignore_errors=True)
        if n in ("F", "T"):
            (TMPI / n).mkdir(parents=True)
    with ThreadPoolExecutor(int(os.environ.get("PW31_JOBS") or 2)) as ex:                # 測定と同時に動く時は 2
        return dict(ex.map(go, todo))


if __name__ == "__main__":
    a = _ARGV[1:]
    if a[:1] == ["flow"]:
        flow_main(a[1])
    elif a[:1] == ["fast"]:
        fast_main(a[1], a[2].split(",") if len(a) > 2 else None)
    elif a[:1] == ["run"]:
        run_all(a[1].split(",") if len(a) > 1 else None)
    else:
        raise SystemExit(__doc__)
