"""pw-dev-v23【4】・【5】: 実送信の入口（spatial_step2_pw_v23_real.py）の組み立てを、実施予定条件のまま無送信で通す（V23-4 exec）。研究 API を使わない・認証情報を読まない・実台帳へ書かない。

違いは送信口（127.0.0.1 の受け手）・台帳（隔離した模擬台帳）・承認記録（模擬）・応答の由来の印だけ。対話の組み立て・支援処理・評価は予備実験と同じ関数。
"""
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v22_trace as TR  # noqa: E402  読むだけ（台本・模擬の FH）
import spatial_step2_pw_v23 as M  # noqa: E402
import spatial_step2_pw_v23_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w23 import control23 as CT  # noqa: E402

V, RF, R18 = M.V, TR.RF, TR.R18
T, W, mk = R18.T, R18.W, R18.mk
REAL = HERE / "spatial_step2_pw_v23_real.py"
EVALP = HERE / "spatial_step2_pw_v23_evalpilot.py"
WD = mk(type="withdrawal", span="屋根の下の席を優先という話は取り消します", item="covered_seats", persistence="persistent", change_marker=True)
SCRIPTS = {"rep": {"X": [TR.ADJ["X"][0], RF.SIT, T(RF.WDR, [WD], "request_change"), TR.ADJ["X"][3]], "Y": TR.ADJ["Y"]},
           "silent": {"X": [T(None, [], None)] + TR.ADJ["X"][1:], "Y": TR.ADJ["Y"]}}
D = "N1x3_r1"
TMPE = M.TMP / "exec"


def textmap():
    tm = TR.FC.textmap()
    for sc in SCRIPTS.values():
        for ts in sc.values():
            for t in ts:
                if t.get("text"):
                    tm[t["text"]] = t["evidence"]
    return tm


def fh_mock(sc):
    return TR.fh_mock(sc, {"2": "invalid"})


FILES_E = M.FILES + (__file__, str(REAL), str(EVALP), SM.__file__)
PK = "python-backend/plaza_backend/consensus_w23/"
IMPL_E = tuple("python-backend/analysis/spatial_step2_pw_v23_" + f for f in ("exec.py", "real.py", "evalpilot.py", "sim.py")) + tuple(PK + f for f in ("connect23.py", "transport23.py", "realport23.py", "control23.py", "campaign23.py"))
COND = {
    "request": "【4】・【5】", "purpose": "実送信の入口と同じ組み立て（予備実験の条件書・上限・支援処理・評価）で、代表的な模擬対話を最初から独立評価まで通し、中断・再開と、送信が既定で無効なことを確かめる",
    "planned_conditions": {"scene": "境南 1 班×3 班", "methods": ["FH", "B"], "opening": "初発の公開発話を共有", "environment": "CS2・共通の編集権限（1 案 2 操作まで）・共通の終了判定", "max_proposals": 10, "stop_no_layout": 2, "figures": "研究用のゾーニング図（自分の班）と現在の公開配置図の 2 枚", "persona": "PERSONA_PROMPT21・必要条件なし",
                           "unit_caps": CT.UNIT_LIMITS23["pilot"]},
    "difference_from_real": "送信口は 127.0.0.1（実際と同じ HTTP の処理）、応答は台本と模擬、台帳は隔離、承認は模擬。対話の台本は人工で、方式の優劣・実 LLM の挙動は見ない",
    "script": {p: [{"text": t["text"], "reaction": t.get("choice")} for t in ts] for p, ts in SCRIPTS["rep"].items()}, "fh_mock": "2 回目は存在しない置き場（配置のない試行）、ほかは公開の入力だけから検証を通る最初のベンチの追加",
    "runs": {"A": "中断なし（FH → B）", "R": "同じ対話を、B の巡 1 の X の解釈の後で中断し、同じ保存先で再開", "C1": "接続確認（3 論理呼び出し）", "C2": "接続確認で本人役が無発話", "C3": "接続確認で FH の形式不正が 2 回", "C4": "接続確認で I′ の形式不正が 1 回（再試行で成功）", "D": "実送信の入口を、許可なし・承認なし・旧承認・違う実行 ID で起動"},
    "criteria": [
        "E1 A が、予備実験の上限（42・22・10 論理呼び出し、148 試行、13.97 米ドル）の下で、停止・技術失敗なしに両方式とも終了し、送信＝HTTP＝保存応答＝台帳の行の数が一致する。初発の本人役の発話は共有され、B で送り直されない",
        "E2 送った全ての本文で境界の検査が通り、本人役の画像が自分の班の研究用の図と今の配置図の 2 枚。FH・I′ に画像・私的資料・評価側の識別値がない。FH の状態に I′ の解釈・人物別記録・重みがない",
        "E3 支援処理・配置の適用・提示・次の発話のつながり（V21-6 の c1〜c11）が、B の全試行・FH の当てはまる項目で満たされる。B が調べた候補集合は、評価側の参照候補集合と同じ",
        "E4 再開した R の、B の全ての配置・終了・最終の本文のハッシュが A と同じで、応答を得た論理呼び出しを送り直さない", "E5 独立評価: 全ての人物・時点に区分が付き、分母の合計が合い、配置のない試行・重点不明・未改善を除かずに出す。必要条件は置いていない。K1〜K7 の候補が巡 1 以降の全発話に付き、人手確認の欄は空のまま。技術的な完遂と観測した受容が別の欄にある",
        "E6 接続確認: C1 は 3 送信で全項目に合格、C2 は 1 送信・C3 は 4 送信で不合格（未完了として止まる）、C4 は 4 送信で合格。応答は別の保存先・別の実行 ID で、予備実験の側から再利用されない",
        "E7 実送信の入口は、許可なし・承認なし・旧承認・違う実行 ID のどれでも、送信も保存もせずに終わる（終了コードが 0 でない・保存先が作られない・.env を読まない）", "E8 実台帳のハッシュが開始時と同じ。保存物に、認証の値・私的資料の文（公開発話としての一致を除く）・評価側の識別値がない（私的な材料を含む本人役の本文は限定領域だけ）"],
    "not_claimed": "実 LLM の応答の質・使用量・画像の課金・応答時間は、接続確認まで分からない"}


def child(run_dir, o, timeout=1500):
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)
    p = subprocess.run([sys.executable, str(REAL), "child", str(run_dir), json.dumps(o, ensure_ascii=False)], cwd=str(HERE.parent), env=env, capture_output=True, text=True, timeout=timeout)
    err = "\n".join(x for x in (p.stderr or "").splitlines() if "findfont" not in x)[-1500:] or None
    ls = (p.stdout or "").strip().splitlines()
    return {"rc": p.returncode, "stderr": err, "out": json.loads(ls[-1]) if ls and p.returncode == 0 else None}


def default_disabled():
    """実送信の入口の拒否（別プロセス。実行 ID・許可の環境だけを替える。実の承認記録は作らない）。dotenv の読み込みを検知するため、.env を読む関数を呼ぶと失敗する場所指定で確かめる。"""
    from plaza_backend.consensus_w23 import control23  # noqa: F401
    out = {}
    if list((M.PROT / "approvals").glob("approval_*.json")):                      # 実の承認記録ができた後は、許可を付けた起動の対照を絶対に行わない（実送信になりうる）
        return {"skipped": {"error": "approval record exists; this control must not run any more"}}
    code = ("import sys,os,json,runpy;sys.argv=['x','run','connect'];import dotenv;L=[];dotenv.load_dotenv=lambda *a,**k:L.append(1);\n"
            "try:\n runpy.run_path(%r,run_name='__main__');r='completed'\nexcept SystemExit as e:\n r=str(e.code)\nprint(json.dumps({'exit':r[:160],'dotenv_loads':len(L)},ensure_ascii=False))" % str(REAL))
    for name, ev in {"no_permission": {"PLAZA_API_DISABLED": "1"}, "nothing_set": {}, "disabled_and_run_id": {"PLAZA_API_DISABLED": "1", "PLAZA_STEP2_REAL_API": "nd23-connect-20261222a"}, "other_run_id": {"PLAZA_STEP2_REAL_API": "nd23-other"}, "permission_without_approval": {"PLAZA_STEP2_REAL_API": "nd23-connect-20261222a"}}.items():
        env = {k: v for k, v in os.environ.items() if k not in ("PLAZA_API_DISABLED", "PLAZA_STEP2_REAL_API", "OPENAI_API_KEY")}
        env.update(ev)
        p = subprocess.run([sys.executable, "-c", code], cwd=str(HERE.parent), env=env, capture_output=True, text=True)
        out[name] = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {"error": p.stderr[-300:]}
    return out


def approval_kinds():
    """旧承認・模擬承認・違う単位の承認を、実の照合の関数が受け付けない（関数の中だけ。ファイルを作らない）。"""
    import spatial_step2_pw_v23_real as RE
    s = RE.build(RE.real_dir("connect"), "connect", "real")
    st = SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9)
    ok = SM.approval_record23(s.design, SM.REAL_LEDGER, 10 ** 9, mock=False)
    chk = lambda a: CT.approval_problems23(a, s.run_id, s.design, SM.REAL_LEDGER, set(), "real")[0]  # noqa: E731
    old = M.OUT22.parent / "v17"
    olds = [V.load(p) for p in sorted(old.rglob("*approval*.json"))[:3]]
    return {"well_formed_has_no_problem": chk(ok) == [], "mock": len(chk(dict(ok, mock=True))), "missing": len(chk(None)), "old_run_id": len(chk(dict(ok, run_id="nd23-old"))), "old_ledger_baseline": len(chk(dict(ok, ledger_rows_at_approval=st["rows"] - 5))), "higher_cap": len(chk(dict(ok, approved_usd=5.0))), "other_design": len(chk(dict(ok, design_sha256="0" * 64))),
            "v17_approval_records": [len(chk(x)) for x in olds if isinstance(x, dict)], "run_dir_exists": RE.real_dir("connect").exists()}


def compare_resume(a, r):
    sa, sr = SM.state_of(a, D, "B"), SM.state_of(r, D, "B")
    fin = lambda d: {(x["dialogue"], x["method"], x["role"], x["round"], x["person"]): x["final_sha"] for x in SM.rows(d / "final_bodies/final_log.jsonl")}  # noqa: E731
    return {"same_layouts": [(p["proposal_id"], p.get("state_key")) for p in sa["proposals"]] == [(p["proposal_id"], p.get("state_key")) for p in sr["proposals"]], "same_end": sa["terminated"] == sr["terminated"], "same_bodies": fin(a) == fin(r), "resumed": sr["resumed"], "n_bodies": len(fin(a)), "sent": [SM.summarize(x)["n_sent"] for x in (a, r)]}


def cmd_exec(a):
    M.conditions("V23-4_exec", COND)
    with M.Unit("V23-4_exec", files=FILES_E, impl_files=IMPL_E, implemented="実送信の入口（既定は無効）・接続確認の処理・実施予定条件の無送信の通し・独立評価の本体") as u:
        c, crit, out, t0 = COND["criteria"], {}, {}, time.time()
        led0 = CT.file_sha23(SM.REAL_LEDGER)
        if TMPE.exists():
            shutil.rmtree(TMPE)
        TMPE.mkdir(parents=True)
        cn = {"unit": "connect", "script": "rep"}
        bad = lambda role, n: [{"kind": "not_json", "role": role, "n": i} for i in range(1, n + 1)]  # noqa: E731
        jobs = {"A": {"unit": "pilot", "script": "rep"}, "R0": {"unit": "pilot", "script": "rep", "stop_at": "round1:I:X", "stop_method": "B"}, "C1": cn, "C2": dict(cn, script="silent"), "C3": dict(cn, faults=bad("FH", 2)), "C4": dict(cn, faults=bad("I", 1))}

        def go(n):
            if n == "D":
                return n, default_disabled()
            r = child(TMPE / n.replace("R0", "R"), dict(jobs[n]))
            if n == "R0":
                r = {"first": r, "second": child(TMPE / "R", {k: v for k, v in jobs[n].items() if not k.startswith("stop")})}
            return n, r
        with ThreadPoolExecutor(5) as ex:
            res = dict(ex.map(go, ["A", "R0", "C1", "C2", "C3", "C4", "D"]))
        out["runs"], out["default_disabled"], out["approval_kinds"] = {k: v for k, v in res.items() if k != "D"}, res["D"], approval_kinds()
        out["run_sec"] = round(time.time() - t0, 1)
        sm = {n: SM.summarize(TMPE / n) for n in ("A", "R", "C1", "C2", "C3", "C4")}
        out["records"] = {n: {k: v for k, v in s.items() if k in ("n_sent", "n_http", "n_responses_saved", "n_ledger_rows", "ledger_matches_closed", "http_matches_reserved", "all_scans_ok", "halted", "by_role_sent", "halt_file", "n_replayed", "run_ids", "sent_twice")} for n, s in sm.items()}
        import spatial_step2_pw_v23_evalpilot as EP
        ev, det = EP.evaluate_run(TMPE / "A", [(D, ["FH", "B"])], min(8, a.procs + 2), TMPE / "ref", {D: SM.SCENES["N1x3"]})
        out["evaluation"] = ev
        out["resume"] = compare_resume(TMPE / "A", TMPE / "R")
        A, st = res["A"]["out"], {m: SM.state_of(TMPE / "A", D, m) for m in ("FH", "B")}
        one = lambda s: s["n_sent"] == s["n_http"] == s["n_responses_saved"] == s["n_ledger_rows"]  # noqa: E731
        crit[c[0]] = res["A"]["rc"] == 0 and A["halted"] is None and all(x["reason"] == "all_explicit_accept" for x in A["dialogues"].values()) and len(A["dialogues"]) == 2 and one(sm["A"]) and all(A["totals"]["logical_calls"][r] <= n for r, n in CT.UNIT_LIMITS23["pilot"]["logical_calls"].items()) and sm["A"]["n_replayed"] == 2 and [u["text"] for u in st["FH"]["utterances"][:2]] == [u["text"] for u in st["B"]["utterances"][:2]]
        fin = SM.rows(TMPE / "A/final_bodies/final_log.jsonl")
        own = {p: s for s, p in SM.S22.persona_materials(SM.SCENES["N1x3"])[1].items()}
        crit[c[1]] = all(r["scan"]["ok"] for r in fin) and all([i["sha256"] for i in r["images"]][:1] == [own[r["person"]]] and r["n_images"] == 2 for r in fin if r["role"] == "P") and all(r["n_images"] == 0 for r in fin if r["role"] != "P") and not st["FH"]["iprime"] and not st["FH"]["support_trace"]
        need = {f"c{i}" for i in range(1, 12)}
        crit[c[2]] = all(all(x["chain"].values()) and (need <= set(x["chain"]) if x["dialogue"].endswith("|B") else x["chain"]["no_iprime_support_weights"]) for x in ev["attempts"]) and all(x["explored_same_as_reference"] is True for x in ev["attempts"] if x["dialogue"].endswith("|B"))
        q = out["resume"]
        crit[c[3]] = res["R0"]["first"]["rc"] == 17 and res["R0"]["second"]["rc"] == 0 and q["same_layouts"] and q["same_end"] and q["same_bodies"] and q["resumed"] == 1 and q["sent"][0] == q["sent"][1] and sm["R"]["sent_twice"] == 0
        dn, rw = ev["denominators"]["all"], ev["person_time"]
        crit[c[4]] = len(rw) == 2 * len(ev["attempts"]) and sum(dn["by_class"].values()) == dn["all"] == len(rw) and all(r["cls"] in EP.EV22.CLASSES22 for r in rw) and any(r["cls"] == "no_valid_proposal" or r["attempt_class"] not in ("proposed", "no_change") for r in rw) and all(r["required_conditions"].startswith("置いていない") for r in rw) and all(
            x["human_confirmed"] is None for d_ in ev["dialogues"].values() for x in d_["process"]) and all(len(d_["process"]) == sum(1 for z in d_["utterances"] if z["round"] > 0) and d_["completion"]["technical_completion"] and d_["completion"]["observed_all_explicit_accept"] and d_["termination_consistent"] and not d_["seen_mismatch"] for d_ in ev["dialogues"].values())
        ck = {n: (res[n]["out"] or {}).get("check") or {} for n in ("C1", "C2", "C3", "C4")}
        crit[c[5]] = ck["C1"].get("passed") is True and ck["C4"].get("passed") is True and ck["C2"].get("passed") is False and ck["C3"].get("passed") is False and [sm[n]["n_sent"] for n in ("C1", "C2", "C3", "C4")] == [3, 1, 4, 4] and all(one(sm[n]) for n in ck) and sm["C1"]["run_ids"] == [SM.FAKE + "connect"] and sm["A"]["run_ids"] == [SM.FAKE + "pilot"]
        dd, ak = out["default_disabled"], out["approval_kinds"]
        crit[c[6]] = all("error" not in x and x["exit"] != "completed" and x["dotenv_loads"] == 0 for x in dd.values()) and ak["well_formed_has_no_problem"] and not ak["run_dir_exists"] and all(ak[k] > 0 for k in ("mock", "missing", "old_run_id", "old_ledger_baseline", "higher_cap", "other_design")) and all(n > 0 for n in ak["v17_approval_records"])
        sp, _ = SM.S22.specs_figs()
        texts = {}
        for n in ("A", "R", "C1"):
            for p in (TMPE / n).rglob("*.json*"):
                if "persona_and_evaluator_only" not in p.parts and p.suffix in (".json", ".jsonl"):
                    texts[str(p.relative_to(TMPE))] = p.read_text(encoding="utf-8")
        marks = [m for g in SM.PS.GROUPS for m in SM.P21.private_markers21(sp[g])] + SM.Sim23.eval_marks()
        out["saved_scan"] = {"n_files": len(texts), "private_or_eval_hits": sum(1 for t in texts.values() for m in marks if m and m in t), "auth_hits": sum(1 for t in texts.values() if "Bearer" in t or "Authorization" in t), "n_private_bodies": len(list((TMPE / "A").rglob("persona_and_evaluator_only/bodies/*.json")))}
        crit[c[7]] = CT.file_sha23(SM.REAL_LEDGER) == led0 and out["saved_scan"]["private_or_eval_hits"] == 0 and out["saved_scan"]["auth_hits"] == 0 and out["saved_scan"]["n_private_bodies"] == len({r["final_sha"] for r in fin if r["role"] == "P"})
        out["sec"] = round(time.time() - t0, 1)
        u.criteria = crit
        u.save("v4/v4_exec.json", M.head("V23-4_exec", "planned_conditions_no_send_run", FILES_E, criteria=crit, **out))
        u.save_eval("v4_reference_items.json", det)
        u.findings = [f"無送信の通し: 送信 {sm['A']['n_sent']}・台帳 {sm['A']['n_ledger_rows']}・見かけの費用 {A['totals']['spent_usd']} 米ドル（模擬）", f"人物・時点 {dn['all']}（区分 {dn['by_class']}）"]
        u.unverified = ["実 LLM の応答・使用量・画像の課金・応答時間"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("runs", "records", "default_disabled", "approval_kinds", "resume", "saved_scan", "run_sec", "sec")}, ensure_ascii=False, default=str)[:9000])


COMMANDS = {"exec": cmd_exec}
