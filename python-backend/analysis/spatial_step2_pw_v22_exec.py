"""pw-dev-v22【4】・【5】: 実施用の処理の無送信の通し（V22-7 exec）と、実施条件案・見積り（V22-8 plan）。研究 API を使わない。実送信は無効（送信の直前の HTTP は偽）。"""
import copy
import json
import os
import shutil
import sys
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20_turns as TU  # noqa: E402  読むだけ（台本）
import spatial_step2_pw_v22 as M  # noqa: E402
import spatial_step2_pw_v22_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_w21 import accept21 as A21  # noqa: E402
from plaza_backend.consensus_w22 import campaign22 as CP  # noqa: E402
from plaza_backend.consensus_w22 import transport22 as T22  # noqa: E402

V, EN, R19, PERSONS = M.V, SM.EN, SM.R19, SM.PERSONS
FILES_X = M.FILES + (__file__, SM.__file__)
PK = "python-backend/plaza_backend/consensus_w22/"
IMPL_X = ("python-backend/analysis/spatial_step2_pw_v22_exec.py", "python-backend/analysis/spatial_step2_pw_v22_sim.py", PK + "transport22.py", PK + "campaign22.py", PK + "control22.py", PK + "send22.py")
TMPX = M.TMP / "exec"
SCRIPT_OF = {"N1x3_r1": "early", "N1x3_r2": "req4", "N1x5_r1": "early", "N1x5_r2": "exact4"}
D1 = [["N1x3_r1", ["FH", "B"]]]
D8 = [[d, ["FH", "B"]] for d in SCRIPT_OF]
PLAN2 = [["N1x3_r1", ["FH", "B"]], ["N1x5_r1", ["FH", "B"]]]
CC = T22.CRASH_CODES22
F_ = lambda role, n, kind, **k: dict({"role": role, "n": n, "kind": kind}, **k)  # noqa: E731
# 事例: 名前 → (1 回目の opts, 1 回目の戻り値, 2 回目の opts or None)
CASES = {
    "N1_full8": ({"plan": D8}, 0, None), "R0_reference": ({"plan": D1}, 0, None),
    **{f"C_{p}": ({"plan": D1, "crash": {"point": p, "role": r, "nth": n}}, CC[p], {"plan": D1}) for p, r, n in (("after_reserve", "P", 5), ("after_send_begin", "P", 5), ("after_http_before_save", "I", 9), ("after_response_saved", "FH", 3), ("after_settle_before_ledger", "P", 5), ("after_ledger_before_outcome", "I", 9), ("after_outcome", "P", 6))},
    "T_timeout": ({"plan": PLAN2, "faults": [F_("P", 3, "timeout")]}, 0, {"plan": PLAN2}), "T_http_500": ({"plan": D1, "faults": [F_("FH", 1, "http_500")]}, 0, None), "T_http_429": ({"plan": D1, "faults": [F_("I", 1, "http_429")]}, 0, None),
    "T_connection": ({"plan": D1, "faults": [F_("P", 4, "connection")]}, 0, None), "T_http_400": ({"plan": PLAN2, "faults": [F_("P", 1, "http_400")]}, 0, {"plan": PLAN2}),
    "U_two_unknown": ({"plan": D8, "faults": [F_("P", 3, "timeout"), F_("I", 3, "timeout")]}, 0, {"plan": D8}), "U_usage_missing_once": ({"plan": D1, "faults": [F_("P", 3, "usage_missing")]}, 0, None),
    "U_usage_missing_twice": ({"plan": PLAN2, "faults": [F_("P", 3, "usage_missing"), F_("P", 5, "usage_missing")]}, 0, {"plan": PLAN2}),
    "L_attempt_cap": ({"plan": D8, "max_attempts": 12}, 0, {"plan": D8, "max_attempts": 12}), "L_budget_A": ({"plan": D8, "cap_usd": 0.35, "budget_rule": "A"}, 0, {"plan": D8, "cap_usd": 0.35, "budget_rule": "A"}),
    "L_budget_B": ({"plan": D8, "cap_usd": 0.35, "budget_rule": "B"}, 0, None), "L_bound_exceeded": ({"plan": PLAN2, "faults": [F_("I", 2, "bound_exceeded")]}, 0, {"plan": PLAN2}),
    "A_no_approval": ({"plan": PLAN2, "no_approval": True}, 0, None), "A_real_approval_in_fake_run": ({"plan": PLAN2, "approval_over": {"mock": False}}, 0, None), "A_other_run_id": ({"plan": PLAN2, "approval_over": {"run_id": SM.FAKE + "other"}}, 0, None),
    "A_design_run_id": ({"plan": PLAN2, "design_run_id": SM.FAKE + "other"}, 0, None), "A_design_changed": ({"plan": PLAN2, "approval_over": {"design_sha256": "0" * 64}}, 0, None), "A_ledger_rows": ({"plan": PLAN2, "approval_over": {"ledger_rows_at_approval": 2}}, 0, None),
    "A_ledger_usd": ({"plan": PLAN2, "approval_over": {"ledger_at_approval_usd": 9.9}}, 0, None), "A_cap_differs": ({"plan": PLAN2, "approval_over": {"approved_usd": 10.0}}, 0, None), "A_attempts_differ": ({"plan": PLAN2, "approval_over": {"max_attempts": 9}}, 0, None),
    "A_rule_differs": ({"plan": PLAN2, "approval_over": {"budget_rule": "B"}}, 0, None), "A_run_cap_not_approved": ({"plan": PLAN2, "budget_cap_usd": 40.0}, 0, None), "A_run_id_prefix": ({"plan": PLAN2, "run_id": "nd-v22"}, 0, None),
    "A_model_not_in_design": ({"plan": PLAN2, "design_over": {"model_cfg.P": dict(SM.MODEL_CFG["P"], model="approved-model")}}, 0, None), "A_prompt_not_in_design": ({"plan": PLAN2, "design_over": {"system_sha.P": "0" * 16}}, 0, None),
    "A_persons_not_in_design": ({"plan": PLAN2, "swap_design_persons": True}, 0, None)}
APPROVAL = [k for k in CASES if k.startswith("A_")]
COND = {
    "request": "【4】（IMP-05・RES-08）",
    "purpose": "実施用の処理（runner22・transport22・campaign22・control22・boundary22）を、実施予定の本人役・I′・FH の最終の要求本文から、送信の直前まで実際に通し、HTTP の関数だけを偽にする。模擬の承認と隔離した模擬台帳で、予約・応答・検証・精算・保存・再開・停止を確かめる",
    "switch_point": "既存の実送信口（llm_io.ApprovalGatedChatTransport）の send をそのまま使い、http_fn だけを偽にする。偽の HTTP は最終の要求本文を復号して応答を作り、Chat Completions の形（choices・usage・finish_reason）で返す。認証の欄は渡さない",
    "support": "事例は代用の支援処理（選択の中身は見ない）。実際の支援処理の通しは V22-6 の 4 つの置き場と、下の R1（適用の後の中断と再開）",
    "cases": {k: {"first": v[0], "returncode": v[1], "second": v[2]} for k, v in CASES.items()}, "in_process": {"R1_real_support_resume": "実際の支援処理（CS2・B）で、適用の後・状態の保存の前に中断 → 再開。中断なしと比べる", "X1": "実送信の照合（mode=real）・実の HTTP の関数・実台帳のパス・実台帳と同じ名前のファイル・二重起動"},
    "budget_rule_A": "精算額＋課金不明の留保額＋未精算の予約額＋次の試行の最大費用 ≤ 停止上限。全ての予約の時点で、試行の記録から計算し直す", "budget_rule_B": "予約額の累計＋次の試行の最大費用 ≤ 停止上限（比較のため残す）",
    "criteria": ["H1 8 対話の通算で、予約・送信・受け取り・保存した応答・精算・模擬台帳の行が試行ごとに 1 対 1 で、要求本文のハッシュと金額が一致する。逐次に実行され、初発は共有される",
                 "H2 中断 7 点: 予約だけ（未送信）は解放して送り直し、応答の保存の後は保存した応答から続け、どれも最後まで中断なしと同じ結果で重複がない。送信の途中・保存の前の中断は課金不明として留保し、送り直さず、その対話を未完了にする", "H3 タイムアウト・5xx・429・接続断は留保して送り直さない。その対話だけが未完了になり、後続は続く。4xx は留保して以後を止める",
                 "H4 課金不明 2 件（通信の失敗・使用量のない応答のどちらも）で以後の対話を始めず、再起動しても送信 0", "H5 試行の上限・入力トークンの上界の超過で止まり、再起動しても送信 0", "H6 費用停止: 規則 A は全ての予約の時点で不変条件を満たし、停止上限を超えない。規則 B は A 以下の試行数で止まる。再起動しても送信 0",
                 "H7 承認・設計・実行 ID・台帳の起点・上限・本文の不一致の対照 15 件が、全て送信 0 で止まり、後続を始めない", "H8 R1: 実際の支援処理の適用の後の中断から再開して、配置の鍵・終了・試行の数が中断なしと同じ。適用の行は提案ごとに 1 つ",
                 "H9 X1: 実送信は、模擬の承認でも実の形の承認でも無効のまま。実の HTTP の関数・実台帳のパス・同名のファイルを受け付けない。同じ置き場の二重起動は始まらない", "H10 実際の API 台帳が開始時と同じ。保存物に本人役の資料の文・評価側の識別値がない"],
    "not_verified_without_sending": ["認証・組織の設定、実サービスが要求本文（画像 2 枚・JSON の出力指定）を受理するか", "画像の実際のトークン数・実際の入力トークンと上界の関係・キャッシュの扱い・実費用", "実際の応答時間・失敗の形・429 の課金の有無・finish_reason の実際の値", "モデル名・推論の設定・最大出力の実際の挙動", "実の承認記録・実台帳での帰属の照合"],
    "not_claimed": "無送信の確認。実送信が可能であることの判定ではない"}


def make_sim(d, o):
    script = {k: {"X": None, "Y": None} for k in ()}
    s = SM.Sim22(d, dict(o, support=o.get("support", "stub")), None, TU.textmap20(), edit=None)
    # 対話ごとに台本を替える（偽の本人役は、公開の発話の数から次の台本の文を選ぶ）
    s.scripts = R19.SCRIPTS19["early"]
    if o.get("swap_design_persons"):                                     # 設計（承認された条件）では X と Y の資料が逆
        dg = copy.deepcopy(s.design)
        for x in dg["conditions"]["dialogues"].values():
            x["persons"]["X"], x["persons"]["Y"] = x["persons"]["Y"], x["persons"]["X"]
        s.design = T22.design22(dg["unit"], dg["run_id"], dg["conditions"], dg["caps"], dg["budget_rule"])
        s.gate = T22.Gate22(s.design, SM.mock_approval(s.design, s.gate.ledger_path), s.run_id, s.gate.ledger_path, SM.REAL_LEDGER)
    inner = s.run_dialogue

    def run_dialogue(dd, m, T):
        s.http.resp = SM.responders22(R19.SCRIPTS19[o.get("script") or SCRIPT_OF[dd]], s.textmap, fh=s.fh_mock())
        return inner(dd, m, T)
    s.run_dialogue = run_dialogue
    del script
    return s


def child_main(argv):
    d, o = Path(argv[0]), json.loads(argv[1])
    if o.get("lock_probe"):                                              # 二重起動: 親がロックを持つ間に始める
        try:
            make_sim(d, {k: v for k, v in o.items() if k != "lock_probe"}).run()
        except CP.RunLocked22:
            os._exit(41)
        os._exit(40)
    if o.get("support") == "real":
        s = make_sim(d, o)
        s.make_support = lambda S, dd, m: EN.support21(S.E, modes=("B",))
        s.run()
        return
    make_sim(d, o).run()


def run_case(name):
    o1, rc_exp, o2 = CASES[name]
    d = TMPX / name
    rc1, err = SM.child_run(__file__, d, o1)
    first = SM.summarize(d)
    out = {"returncode": rc1, "expected_returncode": rc_exp, "stderr": err if rc1 != rc_exp else None, "first": {k: first[k] for k in ("n_sent", "n_http", "halted", "not_started", "dialogues", "by_status")}}
    if o2 is not None:
        rc2, err2 = SM.child_run(__file__, d, o2)
        out.update(returncode2=rc2, stderr2=err2 if rc2 else None)
    s = SM.summarize(d)
    j = SM.rows(d / "ledgers/journal.jsonl")
    out["final"] = {k: s[k] for k in ("n_attempts", "n_sent", "n_http", "n_responses_saved", "n_ledger_rows", "ledger_duplicates", "ledger_matches_closed", "http_matches_reserved", "all_scans_ok", "spent_usd", "ledger_usd", "by_role_sent", "halted", "not_started", "dialogues", "recover", "by_status")}
    out["held"] = [r.get("why") for r in j if r["status"] == "billing_unknown"]
    out["released"] = [r.get("why") for r in j if r["status"] == "released_not_sent"]
    out["new_http_in_second"] = s["n_http"] - first["n_http"] if o2 is not None else None
    ks = {}
    for dd, ms in o1["plan"]:
        for m in ms:
            st = SM.state_of(d, dd, m)
            if st:
                ks[f"{dd}|{m}"] = [p.get("state_key") for p in st["proposals"]]
    out["state_keys"] = ks
    cap = o1.get("cap_usd")
    if cap:
        out["invariant"] = invariant(j, o1["budget_rule"], cap)
    out["approval_why"] = next((r["why"] for r in j if r["status"] == "approval_stop"), None)
    return name, out


def invariant(j, rule, cap):
    """予約ごとに、その時点までの精算・留保・未精算の予約から、規則の左辺を計算し直す。"""
    ok, n, mx, att = True, 0, 0.0, {}
    for r in j:
        k = (r.get("call_id"), r.get("attempt"))
        if r["status"] == "reserved":
            settled = sum(v.get("settled", 0) + v.get("held", 0) for v in att.values())
            open_ = sum(v["res"] for v in att.values() if "settled" not in v and "held" not in v and not v.get("rel"))
            allres = sum(v["res"] for v in att.values() if not v.get("rel"))
            lhs = (settled + open_ if rule == "A" else allres) + r["reserved_usd"]
            ok &= lhs <= cap + 1e-9
            mx = max(mx, lhs)
            n += 1
            att[k] = {"res": r["reserved_usd"]}
        elif r["status"] == "settled":
            att[k]["settled"] = r["settled_usd"]
        elif r["status"] == "billing_unknown":
            att[k]["held"] = r["held_usd"]
        elif r["status"] == "released_not_sent":
            att[k]["rel"] = True
    st = next((r for r in j if r["status"] == "budget_cap_reached"), None)
    return {"rule": rule, "cap_usd": cap, "n_reserved": n, "ok": bool(ok), "max_lhs": round(mx, 6), "settled_and_held": round(sum(v.get("settled", 0) + v.get("held", 0) for v in att.values()), 6), "reserved_total": round(sum(v["res"] for v in att.values()), 6),
            "stop_row": {k: st.get(k) for k in ("spent_usd", "open_reserved_usd", "reserved_total_usd", "next_worst_case_usd", "cap_usd")} if st else None}


def real_support_resume():
    """実際の支援処理での、適用の後の中断と再開（中断なしとの比較）。2 つの置き場を並列に動かす。"""
    o = {"plan": [["N1x3_r1", ["B"]]], "support": "real"}

    def a():
        return SM.child_run(__file__, TMPX / "R1_ref", o)[0], None

    def b():
        rc = SM.child_run(__file__, TMPX / "R1_res", dict(o, stop_at="round0:applied_before_state_append", stop_method="B"))[0]
        return rc, SM.child_run(__file__, TMPX / "R1_res", o)[0]
    with ThreadPoolExecutor(2) as ex:
        ra, rb = ex.submit(a), ex.submit(b)
        ra, rb = ra.result(), rb.result()
    x, y = SM.state_of(TMPX / "R1_ref", "N1x3_r1", "B"), SM.state_of(TMPX / "R1_res", "N1x3_r1", "B")
    sx, sy = SM.summarize(TMPX / "R1_ref"), SM.summarize(TMPX / "R1_res")
    ap = {}
    for r in SM.rows(TMPX / "R1_res/ledgers/journal.jsonl"):
        if r["status"] == "applied":
            ap[r["proposal_id"]] = ap.get(r["proposal_id"], 0) + 1
    return {"returncodes": [ra[0], list(rb)], "same_state_keys": [p.get("state_key") for p in x["proposals"]] == [p.get("state_key") for p in y["proposals"]], "terminated": [x["terminated"]["reason"], y["terminated"]["reason"]], "n_attempts": [sx["n_attempts"], sy["n_attempts"]], "applied_rows": ap,
            "records": {k: sy[k] for k in ("n_sent", "n_http", "n_responses_saved", "n_ledger_rows", "ledger_matches_closed")}}


def real_mode_controls():
    d = TMPX / "X1"
    s = make_sim(d, {"plan": D1})
    ap = s.gate.approval
    real_form = dict(ap, mock=False, run_id="nd-test-only", quote="TEST ONLY（承認ではない。照合の関数の対照。保存しない）")
    dz = T22.design22(s.design["unit"], "nd-test-only", s.design["conditions"], s.design["caps"], s.design["budget_rule"])
    real_form["design_sha256"] = dz["design_sha256"]
    out = {"mock_approval_in_real_mode": T22.approval_problems22(ap, "nd-test-only", dz, s.gate.ledger_path, set(), "real")[0], "real_form_in_real_mode": T22.approval_problems22(real_form, "nd-test-only", dz, s.gate.ledger_path, set(), "real")[0],
           "no_approval_in_real_mode": T22.approval_problems22(None, "nd-test-only", dz, s.gate.ledger_path, set(), "real")[0], "real_send_enabled": T22.REAL_SEND_ENABLED22}

    def refused(f):
        try:
            f()
            return False
        except T22.NotConnected22:
            return True
    from plaza_backend import llm_client
    out["real_http_fn_refused"] = refused(lambda: T22.ChatPort22(llm_client.http_transport))
    out["unmarked_http_fn_refused"] = refused(lambda: T22.ChatPort22(lambda *a: None))
    out["real_ledger_path_refused"] = refused(lambda: T22.Gate22(s.design, ap, s.run_id, SM.REAL_LEDGER, SM.REAL_LEDGER))
    out["same_name_refused"] = refused(lambda: T22.Gate22(s.design, ap, s.run_id, d / "api_ledger.jsonl", SM.REAL_LEDGER))
    out["real_mode_gate_refused"] = refused(lambda: T22.Gate22(s.design, ap, s.run_id, s.gate.ledger_path, SM.REAL_LEDGER, mode="real"))
    out["port_send_is_existing_code"] = T22.ChatPort22.send is IO.ApprovalGatedChatTransport.send
    with CP.RunLock22(d):
        out["second_process"] = SM.child_run(__file__, d, {"plan": D1, "lock_probe": True})[0]
    return out


def cmd_exec(a):
    M.conditions("V22-7_exec", COND)
    with M.Unit("V22-7_exec", files=FILES_X, impl_files=IMPL_X, implemented="transport22・campaign22（偽の HTTP・模擬の承認・隔離した模擬台帳での通し）") as u:
        c, crit, out = COND["criteria"], {}, {}
        if TMPX.exists():
            shutil.rmtree(TMPX)
        led0 = V.file_sha(SM.REAL_LEDGER)
        t0 = time.time()
        with ThreadPoolExecutor(min(6, a.procs)) as ex:
            fr = ex.submit(real_support_resume)
            res = dict(ex.map(run_case, CASES))
            out["R1_real_support_resume"] = fr.result()
        out["X1"] = real_mode_controls()
        out["cases"] = res
        out["cases_sec"] = round(time.time() - t0, 1)
        one = lambda f: f["n_attempts"] == f["n_sent"] == f["n_http"] == f["n_responses_saved"] == f["n_ledger_rows"] and f["ledger_duplicates"] == 0 and f["ledger_matches_closed"] and f["http_matches_reserved"] and f["all_scans_ok"] and abs(f["spent_usd"] - f["ledger_usd"]) < 1e-9  # noqa: E731
        n1 = res["N1_full8"]
        j = SM.rows(TMPX / "N1_full8/ledgers/journal.jsonl")
        out["full8"] = {"replayed_openings": n1["final"]["by_status"].get("replayed"), "order": [r["dialogue"] + "|" + str(r["method"]) for i, r in enumerate(x for x in j if x["status"] == "applied") if True][:40]}
        order = out["full8"]["order"]
        crit[c[0]] = n1["returncode"] == 0 and one(n1["final"]) and len(n1["final"]["dialogues"]) == 8 and all(v["reason"] == "all_explicit_accept" for v in n1["final"]["dialogues"].values()) and n1["final"]["by_status"].get("replayed") == 8 and order == sorted(order, key=lambda x: [f"{d}|{m}" for d, ms in D8 for m in ms].index(x))
        ref = res["R0_reference"]
        cont = ("after_reserve", "after_response_saved", "after_settle_before_ledger", "after_ledger_before_outcome", "after_outcome")
        same = lambda x: x["returncode"] == x["expected_returncode"] and x["returncode2"] == 0 and x["state_keys"] == ref["state_keys"] and {k: v["reason"] for k, v in x["final"]["dialogues"].items()} == {k: v["reason"] for k, v in ref["final"]["dialogues"].items()} and x["final"]["n_sent"] == ref["final"]["n_sent"] and x["final"]["ledger_duplicates"] == 0 and x["final"]["ledger_matches_closed"] and not x["held"]  # noqa: E731
        hold = lambda x: x["returncode"] == x["expected_returncode"] and x["held"] == ["send_begun_without_saved_response"] and sum(1 for v in x["final"]["dialogues"].values() if str(v["reason"]).startswith("billing_unknown")) == 1 and x["final"]["halted"] is None and x["final"]["ledger_duplicates"] == 0 and x["final"]["ledger_matches_closed"]  # noqa: E731
        out["crash_points"] = {p: ("same_as_uninterrupted" if same(res[f"C_{p}"]) else "held_not_resent" if hold(res[f"C_{p}"]) else "NG") for p in CC}
        crit[c[1]] = all(same(res[f"C_{p}"]) for p in cont) and len(res["C_after_reserve"]["released"]) == 1 and all(hold(res[f"C_{p}"]) for p in ("after_send_begin", "after_http_before_save"))
        t5 = res["T_http_400"]
        crit[c[2]] = all(len(res[k]["held"]) == 1 and res[k]["held"][0].startswith("transport:") and sum(1 for v in res[k]["final"]["dialogues"].values() if v["reason"] == "billing_unknown") == 1 and res[k]["final"]["halted"] is None and not res[k]["final"]["not_started"] and res[k]["final"]["ledger_matches_closed"] for k in ("T_timeout", "T_http_500", "T_http_429", "T_connection")) and res["T_timeout"][
            "new_http_in_second"] == 0 and t5["final"]["halted"] == "transport_auth_config" and len(t5["final"]["not_started"]) == 3 and t5["new_http_in_second"] == 0 and t5["held"] == ["transport:http_4xx"]
        u2, m1, m2 = res["U_two_unknown"], res["U_usage_missing_once"], res["U_usage_missing_twice"]
        crit[c[3]] = u2["first"]["halted"] == "billing_unknown_limit" and len(u2["held"]) == 2 and u2["first"]["not_started"] and u2["new_http_in_second"] == 0 and m1["held"] == ["usage_missing"] and all(v["reason"] == "all_explicit_accept" for v in m1["final"]["dialogues"].values()) and m2["first"]["halted"] == "billing_unknown_limit" and len(m2["held"]) == 2 and m2["first"]["not_started"] and m2["new_http_in_second"] == 0
        cp_, be = res["L_attempt_cap"], res["L_bound_exceeded"]
        crit[c[4]] = cp_["first"]["halted"] == "cap_reached" and cp_["final"]["n_sent"] == 12 and cp_["new_http_in_second"] == 0 and be["first"]["halted"] == "bound_exceeded" and be["first"]["not_started"] and be["new_http_in_second"] == 0
        ba, bb = res["L_budget_A"], res["L_budget_B"]
        crit[c[5]] = ba["invariant"]["ok"] and bb["invariant"]["ok"] and ba["first"]["halted"] == bb["first"]["halted"] == "budget_cap_reached" and ba["invariant"]["settled_and_held"] <= 0.35 + 1e-9 and bb["invariant"]["n_reserved"] <= ba["invariant"]["n_reserved"] and ba["new_http_in_second"] == 0 and ba["invariant"]["stop_row"]["open_reserved_usd"] is not None
        out["approval_controls"] = {k: {"halted": res[k]["final"]["halted"], "n_http": res[k]["final"]["n_http"], "not_started": len(res[k]["final"]["not_started"] or []), "why": (res[k]["approval_why"] or [None])[0]} for k in APPROVAL}
        crit[c[6]] = len(APPROVAL) == 15 and all(v["halted"] in ("approval_stop", "ledger_mismatch") and v["n_http"] == 0 and v["not_started"] == 3 for v in out["approval_controls"].values())
        r1 = out["R1_real_support_resume"]
        crit[c[7]] = r1["returncodes"] == [0, [19, 0]] and r1["same_state_keys"] and r1["terminated"][0] == r1["terminated"][1] and r1["n_attempts"][0] == r1["n_attempts"][1] and all(v == 1 for v in r1["applied_rows"].values())
        x = out["X1"]
        crit[c[8]] = any("mock approval" in p for p in x["mock_approval_in_real_mode"]) and set(x["real_form_in_real_mode"]) == {"PLAZA_API_DISABLED is set", "real send is disabled in v22 (REAL_SEND_ENABLED22=False)"} and x["real_send_enabled"] is False and all(x[k] for k in ("real_http_fn_refused", "unmarked_http_fn_refused", "real_ledger_path_refused", "same_name_refused", "real_mode_gate_refused", "port_send_is_existing_code")) and x["second_process"] == 41
        ls = SM.S21.leak_scan([TMPX / k for k in CASES])
        out["leak_scan"] = ls
        out["real_ledger"] = {"same_as_before": V.file_sha(SM.REAL_LEDGER) == led0, "same_as_v22_start": V.file_sha(SM.REAL_LEDGER) == V.load(M.PROT / "start_state_pw_v22.json")["ledger"]["sha256"]}
        crit[c[9]] = ls["n_hits"] == 0 and all(out["real_ledger"].values())
        if u.__class__ is M.B.Unit:
            arc = M.RUN22 / "v7" / "v7_exec_records.tar.xz"
            arc.parent.mkdir(parents=True, exist_ok=True)
            if not arc.exists():
                with tarfile.open(arc, "w:xz") as tf:
                    for k in list(CASES):
                        for p in sorted((TMPX / k).rglob("*")):
                            if p.is_file() and p.suffix in (".json", ".jsonl") and "states" not in p.parts and p.name not in ("final_log.jsonl",):
                                tf.add(p, arcname=f"{k}/{p.relative_to(TMPX / k)}")
            u.outputs.append({"path": f"runs/{M.RUN_ID}/v7/v7_exec_records.tar.xz", "how": "archive"})
        u.criteria = crit
        u.save("v7/v7_exec.json", M.head("V22-7_exec", "execution_path_with_fake_http", FILES_X, criteria=crit, not_verified_without_sending=COND["not_verified_without_sending"], **out))
        u.findings = [f"8 対話 送信 {n1['final']['n_sent']}", f"承認の対照 {sum(v['n_http'] == 0 for v in out['approval_controls'].values())}/{len(APPROVAL)}", f"中断 7 点 {out['crash_points']}"]
        u.unverified = COND["not_verified_without_sending"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("cases_sec", "crash_points", "approval_controls", "R1_real_support_resume", "X1", "leak_scan", "real_ledger")}, ensure_ascii=False, default=str)[:5000])
    print(json.dumps({k: {q: v[q] for q in ("returncode", "stderr", "held", "released", "new_http_in_second")} | {"halted": v["final"]["halted"]} for k, v in res.items()}, ensure_ascii=False)[:3500])
    print(json.dumps({k: res[k]["invariant"] for k in ("L_budget_A", "L_budget_B")}, ensure_ascii=False))


COMMANDS = {"exec": cmd_exec}
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "child":
    child_main(sys.argv[2:])
