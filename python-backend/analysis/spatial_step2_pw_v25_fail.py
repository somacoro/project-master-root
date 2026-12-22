"""pw-dev-v25【2】: 実送信の失敗の分類と、停止・再開（V25-1 fail）。研究 API を使わない。実認証情報・実台帳を使わない。

  python analysis/spatial_step2_pw_v25.py fail
"""
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v25 as M  # noqa: E402
import spatial_step2_pw_v25_sim as SM  # noqa: E402

from plaza_backend.consensus_w20 import runner20 as RN20  # noqa: E402
from plaza_backend.consensus_w22 import transport22 as T22  # noqa: E402

V, FL, CT, DG = M.V, SM.FL, SM.CT, SM.DG
UNIT = "V25-1_fail"
FILES_F = M.FILES + (__file__, SM.__file__)
PKG = "python-backend/plaza_backend/consensus_w25/"
IMPL_F = ("python-backend/analysis/spatial_step2_pw_v25_fail.py", "python-backend/analysis/spatial_step2_pw_v25_sim.py", "python-backend/analysis/spatial_step2_pw_v25_gen.py") + tuple(PKG + f for f in ("failure25.py", "transport25.py", "runner25.py", "control25.py", "iprime_diag25.py", "source25.py", "savedscan25.py", "downstream25.py"))
F = lambda kind, n=None, **k: dict({"role": "I", "n": n, "kind": kind}, **k)  # noqa: E731
OLD24 = "doc/research/spatial_consensus/step2_v2/pref_weights/v24/protocol/request_pw_v24_2026-12-22.md"

# 事例: (故障の列, 期待)。n は I′ の何回目の HTTP か。期待: first＝最初の発話の区分（失敗の kind か ok）、halt＝停止の理由、sent＝HTTP の数、done＝有効な応答の件数、retry＝最初の発話の試行の数
CASES = {
    "truncated_empty_twice": ([F("truncated_empty", 1), F("truncated_empty", 2)], {"first": "truncated_empty", "halt": "first_check_failed", "sent": 2, "done": 0, "retry": 2}),
    "truncated_partial_twice": ([F("truncated_partial", 1), F("truncated_partial", 2)], {"first": "truncated_partial", "halt": "first_check_failed", "sent": 2, "done": 0, "retry": 2}),
    "truncated_empty_then_ok": ([F("truncated_empty", 1)], {"first": "ok", "halt": None, "sent": 6, "done": 5, "retry": 2}),
    "empty_stop_twice": ([F("empty", 1), F("empty", 2)], {"first": "empty_response", "halt": "first_check_failed", "sent": 2, "done": 0, "retry": 2}),
    "invalid_then_truncated": ([F("not_json", 1), F("truncated_empty", 2)], {"first": "mixed", "halt": "first_check_failed", "sent": 2, "done": 0, "retry": 2}),
    "invalid_twice": ([F("not_json", 1), F("not_json", 2)], {"first": "invalid_format", "halt": "first_check_failed", "sent": 2, "done": 0, "retry": 2}),
    "abnormal_finish_twice": ([F("content_filter", 1), F("content_filter", 2)], {"first": "abnormal_finish", "halt": "first_check_failed", "sent": 2, "done": 0, "retry": 2}),
    "normal_empty": ([], {"first": "ok", "halt": None, "sent": 5, "done": 5, "retry": 1}),
    "wrong_meaning": ([], {"first": "ok", "halt": None, "sent": 5, "done": 5, "retry": 1}),
    "timeout_first": ([F("timeout", 1)], {"first": "communication_failure", "halt": "first_check_failed", "sent": 1, "done": 0, "retry": 1}),
    "http_429_first": ([F("http_429", 1)], {"first": "rate_limited", "halt": "first_check_failed", "sent": 1, "done": 0, "retry": 1}),
    "usage_missing_first": ([F("usage_missing", 1)], {"first": "billing_unknown", "halt": "first_check_failed", "sent": 1, "done": 1, "retry": 1}),
    "timeout_second_only": ([F("timeout", 2)], {"first": "ok", "halt": None, "sent": 5, "done": 4, "retry": 1}),
    "timeout_then_429": ([F("timeout", 2), F("http_429", 3)], {"first": "ok", "halt": "billing_unknown_limit", "sent": 3, "done": 1, "retry": 1}),
    "truncated_empty_later": ([F("truncated_empty", 2), F("truncated_empty", 3)], {"first": "ok", "halt": None, "sent": 6, "done": 4, "retry": 1}),
    "auth_rejected": ([F("http_400", 1)], {"first": "auth_config", "halt": "transport_auth_config", "sent": 1, "done": 0, "retry": 1}),
    "tier_other": ([F("tier_priority", 1)], {"first": "auth_config", "halt": "transport_auth_config", "sent": 1, "done": 0, "retry": 1}),
    "bound_exceeded": ([F("bound_exceeded", 1)], {"first": "budget_or_cap", "halt": "bound_exceeded", "sent": 1, "done": 0, "retry": 1}),
    "validator_fault": ([], {"first": "internal_exception", "halt": "internal_exception", "sent": 1, "done": 0, "retry": 1}),
    "downstream_fault": ([], {"first": "ok", "halt": "internal_exception", "sent": 1, "done": 1, "retry": 1}),
}
CRASH = {"after_first_truncation_saved": ("after_response_saved", 1), "after_first_truncation_outcome": ("after_outcome", 1), "after_second_truncation_saved": ("after_response_saved", 2), "after_second_truncation_outcome": ("after_outcome", 2)}
COND = {
    "request": "【2】", "purpose": "応答を受信した打切りを通信失敗と区別し、正常な空を失敗にせず、停止と試行の上限が中断・再開で解除されないことを確かめる",
    "materials": "v24 の予備実験の保存済みの試行の記録（読むだけ）。偽の HTTP・隔離した台帳・模擬承認での I′ 単独の診断の実行。B の対話の経路は、台本の本人役と代用の支援処理",
    "cases": {k: v[1] for k, v in CASES.items()}, "crash": {k: list(v) for k, v in CRASH.items()}, "denominators": f"保存記録 1 件・故障の事例 {len(CASES)}・中断 {len(CRASH)}・B の対話 2・承認の不一致 6",
    "criteria": ["F1 v24 の保存記録: round0-X の失敗が、v24 の処理では communication_failure、v25 では truncated_empty（受信 2・出力 1,200・推論 1,200・精算 2 件）になる。元の記録は変えない",
                 "F2 故障の事例ごとの区分・停止の理由・HTTP の数・有効な応答の件数・試行の数が、上の期待と同じ",
                 "F3 正常な空と、構造は正しいが意味が違う応答は、1 試行で結果として保存され、技術失敗にも再試行にもならない",
                 "F4 停止した全ての事例で、同じ条件の再開は送信 0 で、停止の理由と最初の理由の記録が変わらない",
                 "F5 打切りの試行の保存の後・結果の記録の後に中断しても、再開を含めた試行は 1 論理呼び出し 2 回までで、2 回とも打切りなら停止する",
                 "F6 試行の記録・生の応答・精算（留保）・台帳の行が全事例で 1 対 1（課金不明は留保の行）で、区分が台帳の扱いと矛盾しない",
                 "F7 承認の不一致 6 種（v24 の依頼・v24 の実行 ID の接頭辞・金額・実の種類・承認の後の本文の変更は approval_stop、台帳の起点は ledger_mismatch）は、何も書かず送らずに止まる",
                 "F8 B の対話の経路: I′ の 2 試行が打切りなら未完了で止まり、failure_kind は truncated_empty。正常な空なら対話が続く"],
    "not_judged": "実サービスの失敗の形。出力上限 4,000 の十分性"}
WRONG = json.dumps({"evidence": [{"type": "wish", "span": "広場", "item": "seats", "object_text": None, "object_id_text": None, "scope": {"type": "site", "labels": [], "logic": None, "text": None}, "direction": "-", "quantity": None, "persistence": "persistent", "comparison": None, "restore": None,
                                  "concession": None, "proposal_ref": None, "condition_text": None, "change_marker": False, "understanding": "full", "unresolved": [], "topic": None}], "plan_reaction": None, "utterance_reading": {"unresolved": []}}, ensure_ascii=False)


def opts_of(name):
    o = {"faults": [dict(f) for f in CASES[name][0]]} if name in CASES else {}
    if name == "wrong_meaning":
        o["responder"] = lambda b, n: WRONG
    if name == "validator_fault":
        def boom(_):
            raise KeyError("synthetic")
        o["validate"] = boom
    if name == "downstream_fault":
        o["inject_downstream"] = "round0-X"
    return o


def facts(s, r):
    st, d = s.state() or {"results": {}}, s.dir
    j, raw, led = SM.rows(d / "ledgers/journal.jsonl"), SM.rows(d / SM.CT24.RAW_REL24), [x for x in SM.rows(s.gate.ledger_path) if x.get("run_id") == s.run_id]
    x = st["results"].get("round0-X") or {}
    cid = DG.Diag25(d / "nowhere", s.control, s.inputs, {}, None, None, None, {}, SM.DIALOGUE)._call_id("round0-X")
    at = FL.attempts25(j, cid)
    acc = [f"{q['call_id']}:{q['attempt']}" for q in j if q["status"] in ("settled", "billing_unknown")]
    f = FL.call_failure25(j, cid)
    ok_first = x.get("status") in ("ok", "replayed") and x.get("evidence_class") in ("evidence", "normal_empty") and bool(at) and at[-1]["failure_class"] == "ok"
    return {"first": "ok" if ok_first else f["kind"], "first_attempts": at, "halt": (r["halted"] or {}).get("reason"), "halt_detail": (r["halted"] or {}).get("detail"), "sent": s.http.n.get("I", 0) if hasattr(s, "http") else 0,
            "done": sum(1 for q in st["results"].values() if q.get("evidence_class") in ("evidence", "normal_empty")), "classes": {u: q.get("evidence_class") or q.get("status") for u, q in st["results"].items()}, "retry": len(at),
            "n_raw": len(raw), "n_ledger": len(led), "one_to_one": sorted(acc) == sorted(q["attempt_id"] for q in led) and len(set(acc)) == len(acc), "held_rows": sum(1 for q in led if q["status"] == "uncertain_hold"), "terminated": st.get("terminated"),
            "failure_classes_in_journal": [q["failure_class"] for q in j if q.get("failure_class")], "scan_ok": s.saved_scan()["ok"] if j else None}


def one_case(name, root):
    d = Path(root) / name
    s = SM.DiagSim25(d, opts=opts_of(name))
    a = facts(s, s.run())
    h0 = (d / "halt.json").read_text(encoding="utf-8") if (d / "halt.json").exists() else None
    s2 = SM.DiagSim25(d, opts={k: v for k, v in opts_of(name).items() if k in ("responder",)})
    r2 = s2.run()
    a["resume"] = {"sent": s2.http.n.get("I", 0) if hasattr(s2, "http") else 0, "halt": (r2["halted"] or {}).get("reason"), "halt_file_same": h0 == ((d / "halt.json").read_text(encoding="utf-8") if (d / "halt.json").exists() else None)}
    return name, a


def crash_case(name, root):
    d = Path(root) / f"crash_{name}"
    pt, n = CRASH[name]
    o = {"faults": [F("truncated_empty", 1), F("truncated_empty", 2)], "crash": {"point": pt, "role": "I", "nth": n}}
    p = subprocess.run([sys.executable, SM.__file__, "child", str(d), json.dumps(o)], cwd=str(HERE.parent), env=dict(os.environ, PLAZA_API_DISABLED="1"), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
    n1 = len(SM.rows(d / "final_bodies/http_log.jsonl"))
    s = SM.DiagSim25(d, opts={"faults": [F("truncated_empty", None, sticky=True)]})
    a = facts(s, s.run())
    s3 = SM.DiagSim25(d)
    r3 = s3.run()
    return name, {"rc": p.returncode, "expected_rc": SM.T25.CRASH_CODES24[pt], "http_before": n1, "http_total": len(SM.rows(d / "final_bodies/http_log.jsonl")), "attempts": a["retry"], "first": a["first"], "halt": a["halt"], "one_to_one": a["one_to_one"], "third_run": {"sent": s3.http.n.get("I", 0) if hasattr(s3, "http") else 0, "halt": (r3["halted"] or {}).get("reason")}}


def approval_cases(root):
    out, cs = {}, {"old_request": {"basis": {"request_path": OLD24, "request_sha256": SM.CT24.file_sha24(M.ROOT / OLD24)}}, "amount": {"approved_usd": 2.0}, "ledger_baseline": {"ledger_sha256_at_approval": "0" * 64}, "real_kind": {"mock": False}}
    for n, ov in cs.items():
        d = Path(root) / f"ap_{n}"
        s = SM.DiagSim25(d, opts={"approval_over": ov})
        r = s.run()
        out[n] = {"halt": (r["halted"] or {}).get("reason"), "problem": (r.get("problems") or [None])[0], "sent": s.http.n.get("I", 0) if hasattr(s, "http") else 0, "journal": len(SM.rows(d / "ledgers/journal.jsonl"))}
    d = Path(root) / "ap_old_prefix"
    s = SM.DiagSim25(d, run_id="fake-nd24-diag")
    r = s.run()
    out["old_run_id_prefix"] = {"halt": (r["halted"] or {}).get("reason"), "problem": (r.get("problems") or [None])[0], "sent": s.http.n.get("I", 0), "journal": len(SM.rows(d / "ledgers/journal.jsonl"))}
    d = Path(root) / "ap_inputs"

    def edit(x):                                                         # 後から足した入力の検査（inputcheck25）はこの対照では外し、承認の照合だけで止まることを見る。承認の後に送信予定本文が変わった形（承認は元の本文の設計で作る）
        x["round7-X"]["body"]["vocabulary"]["utterance"] += "。"
    s0 = SM.DiagSim25(d)
    s = SM.DiagSim25(d, opts={"skip_input_check": True, "edit_inputs": edit, "approval_over": {k: s0.gate.approval[k] for k in ("design_sha256", "conditions_sha256")}})
    r = s.run()
    out["body_changed_after_approval"] = {"halt": (r["halted"] or {}).get("reason"), "problem": (r.get("problems") or [None])[0], "sent": s.http.n.get("I", 0), "journal": len(SM.rows(d / "ledgers/journal.jsonl"))}
    return out


def dialogue_cases(root):
    import spatial_step2_pw_v22_fix as FX
    out = {}
    for n, faults in (("i_truncated_twice", [F("truncated_empty", 1), F("truncated_empty", 2)]), ("i_normal_empty", [])):
        d = Path(root) / f"dlg_{n}"
        tm = FX.TEXTMAP if n == "i_truncated_twice" else {}
        s = SM.Sim25(d, {"plan": [[SM.DIALOGUE, ["B"]]], "faults": faults, "max_proposals": 3}, FX.SCRIPTS["early"], tm)
        r = s.run()
        st = V.load(d / f"states/{SM.DIALOGUE}_B_state.json")
        out[n] = {"terminated": {k: (st["terminated"] or {}).get(k) for k in ("reason", "role", "utterance_id", "failure_kind", "class")}, "n_proposals": len(st["proposals"]), "evidence_classes": sorted({x["evidence_class"] for x in st["iprime"].values()}), "halt": (r["halted"] or {}).get("reason"), "runner": st["version"]}
    return out


def old_record():
    j = SM.rows(SM.SRC_DIR / "ledgers/journal.jsonl")
    st = V.load(SM.SRC_DIR / "states/N1x3_r1_B_state.json")
    cid = next(r["call_id"] for r in j if r.get("role") == "I")
    holder = type("X", (), {"T": type("T", (), {"ledger": type("L", (), {"rows": j})})})
    return {"v24_saved_failure_kind": st["terminated"]["failure_kind"], "v24_rule_again": RN20.Runner20.failure_detail(holder, cid)["kind"], "v25": FL.call_failure25(j, cid)}


def run_all():
    out = {"old_record": old_record()}
    with tempfile.TemporaryDirectory(prefix="pw25fail_", dir=str(tmp_root())) as root:
        SM.source(), SM.EN.env21("CS2"), SM.S22.specs_figs()
        out["cases"] = dict(one_case(n, root) for n in CASES)
        with ThreadPoolExecutor(4) as ex:
            out["crash"] = dict(ex.map(lambda n: crash_case(n, root), CRASH))
        out["approval"], out["dialogue"] = approval_cases(root), dialogue_cases(root)
    return out


def tmp_root():
    M.TMP.mkdir(parents=True, exist_ok=True)
    return M.TMP


def judge(o):
    c, k = COND["criteria"], o["cases"]
    q = o["old_record"]
    same = lambda n: all(k[n][f] == v for f, v in CASES[n][1].items())  # noqa: E731
    halted = [n for n in k if k[n]["halt"]]
    return {c[0]: q["v24_saved_failure_kind"] == q["v24_rule_again"] == "communication_failure" and q["v25"]["kind"] == "truncated_empty" and q["v25"]["n_received"] == 2 and all((a["completion_tokens"], a["reasoning_tokens"], a["accounting"]) == (1200, 1200, "settled") for a in q["v25"]["attempts"]),
            c[1]: all(same(n) for n in k), c[2]: all(k[n]["classes"].get("round0-X") == w and k[n]["retry"] == 1 and set(k[n]["classes"].values()) == {w} for n, w in (("normal_empty", "normal_empty"), ("wrong_meaning", "evidence"))),
            c[3]: bool(halted) and all(k[n]["resume"]["sent"] == 0 and k[n]["resume"]["halt"] == k[n]["halt"] and k[n]["resume"]["halt_file_same"] for n in halted),
            c[4]: all(x["rc"] == x["expected_rc"] and x["http_total"] == x["attempts"] == 2 and x["first"] == "truncated_empty" and x["halt"] == "first_check_failed" and x["one_to_one"] and x["third_run"] == {"sent": 0, "halt": "first_check_failed"} for x in o["crash"].values()),
            c[5]: all(x["one_to_one"] and x["n_ledger"] == x["sent"] and x["scan_ok"] and x["held_rows"] == sum(1 for z in x["failure_classes_in_journal"] if z in ("communication_failure", "rate_limited", "billing_unknown", "auth_config")) for x in k.values()),
            c[6]: all(x["halt"] == ("ledger_mismatch" if n == "ledger_baseline" else "approval_stop") and x["sent"] == 0 and x["journal"] == 0 for n, x in o["approval"].items()),
            c[7]: o["dialogue"]["i_truncated_twice"]["terminated"] == {"reason": "technical_failure", "role": "I", "utterance_id": "round0-X", "failure_kind": "truncated_empty", "class": "technical_failure"} and o["dialogue"]["i_truncated_twice"]["n_proposals"] == 0
            and o["dialogue"]["i_normal_empty"]["evidence_classes"] == ["normal_empty"] and o["dialogue"]["i_normal_empty"]["n_proposals"] > 0}


def cmd_fail(a):
    if not M.conditions_exist(UNIT):
        if not (M.PROT / "conditions" / f"{UNIT}.json").exists():
            M.dev_trial(UNIT, "I′ 単独の診断の組み立ての試し（故障なし）", "5 件の送信・精算・台帳・由来の照合が通った。round0-X の本文は出力上限（1,200→4,000）だけが v24 の実送信本文と違う", "①応答の文を復号せずに支援処理へ渡して内部例外 → 復号して渡す形に直した ②限定領域のパスを条件に書いて保存物の走査で止まった → 種類の名前とハッシュだけにした")
        if not (M.PROT / "conditions" / f"{UNIT}.json").exists():
            M.dev_trial(UNIT, "故障の事例の試し（期待の一部が不一致）", "入力の上界を超えた試行に区分がなかった → budget_or_cap を足した。ほかの不一致（使用量の欠落・処理区分・下流の例外の期待の書き方、台帳の起点の停止の理由）は期待の側の誤りで、期待を直した", "条件を書く前の試し")
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES_F, impl_files=IMPL_F, implemented="failure25・transport25・runner25・control25・iprime_diag25・source25・savedscan25") as u:
        out = run_all()
        u.criteria = crit = judge(out)
        u.save("v1/v1_failures.json", M.head(UNIT, "failure_classes_and_resume", FILES_F, criteria=dict(crit), **out))
        u.findings = [f"v24 の保存記録の区分: {out['old_record']['v24_rule_again']} → {out['old_record']['v25']['kind']}", f"故障の事例 {len(out['cases'])}・中断 {len(out['crash'])}・承認の不一致 {len(out['approval'])}・B の対話 2"]
        u.unverified = ["実サービスの失敗の形", "出力上限 4,000 で足りるか"]
    M.show(u.criteria)
    print(json.dumps({"mismatch": {n: {f: (out["cases"][n].get(f), v) for f, v in CASES[n][1].items() if out["cases"][n].get(f) != v} for n in CASES if any(out["cases"][n].get(f) != v for f, v in CASES[n][1].items())}, "crash": out["crash"], "approval": out["approval"], "dialogue": out["dialogue"]}, ensure_ascii=False, default=str)[:6000])


COMMANDS = {"fail": cmd_fail}
