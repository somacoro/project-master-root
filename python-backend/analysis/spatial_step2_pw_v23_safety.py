"""pw-dev-v23【3】: 実送信前の安全性と情報境界の局所対照（V23-3 safety）。研究 API を使わない。実認証情報・実台帳の書込みを使わない。

v22 の処理で不足を再現し、v23 の処理で解消したかを同じ条件で確かめる。v22 の全面の再実行はしない（変えた経路だけ）。
"""
import copy
import hashlib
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
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v22_exec as EX  # noqa: E402  読むだけ（v22 の事例の入口・不変条件の計算）
import spatial_step2_pw_v22_fix as FX  # noqa: E402  読むだけ（資料の文の実行時の読み込み）
import spatial_step2_pw_v23 as M  # noqa: E402
import spatial_step2_pw_v23_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend import llm_client  # noqa: E402
from plaza_backend.consensus_w22 import transport22 as T22  # noqa: E402
from plaza_backend.consensus_w23 import boundary23 as BD  # noqa: E402
from plaza_backend.consensus_w23 import control23 as CT  # noqa: E402
from plaza_backend.consensus_w23 import realport23 as RP  # noqa: E402
from plaza_backend.consensus_w23 import send23 as SD  # noqa: E402
from plaza_backend.consensus_w23 import transport23 as T23  # noqa: E402

V, S22, D = M.V, SM.S22, "N1x3_r1"
FILES_S = M.FILES + (__file__, SM.__file__)
PK = "python-backend/plaza_backend/consensus_w23/"
IMPL_S = ("python-backend/analysis/spatial_step2_pw_v23_safety.py", "python-backend/analysis/spatial_step2_pw_v23_sim.py") + tuple(PK + f for f in ("boundary23.py", "control23.py", "transport23.py", "campaign23.py", "send23.py", "realport23.py"))
TMPS = M.TMP / "safety"
D1, TWO = [[D, ["FH", "B"]]], [[D, ["FH", "B"]], ["N1x5_r1", ["FH", "B"]]]
CC = T23.CRASH_CODES23
F_ = EX.F_
OVER = [F_("I", 2, "bound_exceeded")]                                  # 通算 10 回目の送信（FH の対話 8 回の後の、B の 2 件目の解釈）
CRASH_OVER = ("after_http_before_save", "after_response_saved", "after_account_row_before_halt", "after_settle_before_ledger", "after_ledger_before_outcome", "after_outcome")
USAGE = ("usage_missing", "usage_no_completion", "usage_null_completion", "usage_no_prompt", "usage_total_mismatch")
NET = {"timeout": "transport:timeout", "connection": "transport:connection", "http_500": "transport:http_5xx", "http_429": "transport:http_429", "bad_body": "transport:transport_exception", "http_400": "transport:http_4xx", "redirect": "transport:http_4xx"}
COND = {
    "request": "【3】", "purpose": "実接続前に解消すると指定された 5 点（停止の維持・使用量の欠落・照合の順番・同文の繰り返しの由来・中断と再開の組合せ）を、v22 で再現し v23 で確かめる",
    "materials": "台本の本人役（early・max）、模擬の I′・FH、代用の支援処理、模擬の承認、隔離した模擬台帳。由来の対照だけ、本人役の資料の文を実行時に読んで発話に入れる（保存物・文書・ログには目印のハッシュだけ）",
    "cases": {"halt": {"faults": OVER, "crash_points": CRASH_OVER, "also": "停止の行の後・停止の保存の前の中断（試行の上限・境界違反）"}, "usage": USAGE + ("bound_exceeded_no_completion", "completion_over"), "preflight": "応答の保存の後に中断した置き場の写しへ、1 点ずつ不一致を入れて再開する",
              "provenance": "X が同じ文を 3 つの巡で述べる・Y が後の巡で引用する・巡の違い・多すぎる一致・直接の混入", "combinations": "中断 7 点の再開、形式不正 2 回と中断、使用量の欠落と中断、課金不明 2 件が再開をまたぐ、試行・費用の上限と中断", "http": list(NET), "port": "実の送信口が、環境・承認・送信先のどれかを欠くと作れない"},
    "criteria": [
        "G1 停止の維持: 入力の上界の超過と、応答の保存から結果の記録までの 5 点の中断が重なっても、再開後の送信は 0 で、停止の理由は bound_exceeded のまま、会計（精算・台帳の行）は復元される。応答を保存できなかった 1 点は課金不明として留保し送り直さない。v22 では精算の後の中断で停止が失われ、送信が続く（再現）",
        "G2 停止の行の後・停止の保存の前に中断しても、再開で停止が立て直される（試行の上限・境界違反）",
        "G3 使用量の全部・一部の欠落・不整合の 5 種と、上界超過と出力の使用量の欠落の重なりは、0 や一部で精算せず、予約額以上を留保する。出力の上界の超過は停止する。v22 では出力の使用量の欠落が 0 で精算される（再現）",
        "G4 照合の順番: 実行 ID・実施単位・条件・承認・台帳の起点・説明できない台帳の行・台帳の行の金額・試行の記録・保存応答（実行 ID・要求のハッシュ・重複・予約なし）・状態・停止の帰属・読めない行の不一致は、どれも置き場の全ファイルが変わらないまま（鎖錠のファイルを除く）、送信 0 で止まる。直した条件での再開は最後まで進む。v22 は承認の不一致より前に、試行の記録と台帳へ書く（再現）",
        "G5 別の実行の応答（接続確認の応答を予備実験の置き場へ写した場合に当たる）は再利用されない",
        "G6 同文の繰り返し: 全ての一致が、正しい発話 ID・人物・巡・公開された巡に結ばれる。v22 は全て最初の巡に結ぶ（再現）。引用は、持ち主が先に述べた時だけ通る。巡・並びの食い違い、記録より多い一致、発話の欄の外の一致、持ち主が述べる前の引用は止まる",
        "G7 組合せ: 中断 7 点の再開が中断なしと同じか、課金不明の留保（送り直しなし）。形式不正の再試行の回数・課金不明の通算・上限が再開で戻らない。どの置き場でも送信の重複・台帳の行の重複が 0。費用の規則 A の不変条件を全ての予約の時点で満たす",
        "G8 実際と同じ HTTP の処理（127.0.0.1 の受け手）: 失敗 7 種が留保または停止になり、送り直さない。転送を追わない。応答の誤りの文・認証の欄の値を保存しない",
        "G9 実の送信口・実台帳は既定で使えない: 環境の指定・送信の無効・送信先・承認の種類・単位の上限・モデル設定のどれか 1 つが違えば作れない・照合に通らない。確認の間に認証情報を読んでいない",
        "G10 書込みの後の走査: 由来を入れた置き場の状態・試行の記録・応答は、説明できない一致 0（正規の発話だけ）。それ以外の全ての置き場は、目印の一致 0。直接の混入を入れた対照は検出する。実台帳は開始時と同じ"],
    "not_claimed": "模擬の失敗での機構の確認。実サービスの失敗の形・課金の扱いは未確認。言い換えによる意味の漏れは検査の対象外"}


def fresh(name):
    d = TMPS / name
    if d.exists():
        shutil.rmtree(d)
    return d


def make(d, o, **attrs):
    o = dict(o)
    script = o.pop("script", "early")
    s = SM.Sim23(d, o, FX.SCRIPTS[script], FX.TEXTMAP)
    if o.get("mix"):
        s.scene_extra = {(D, "FH"): FX.private_sentence(1, 0)}
    if o.get("say"):
        s.sayings = sayings(o["say"])
    for k, v in attrs.items():
        setattr(s, k, v)
    return s


def sayings(kind):
    t = FX.private_sentence(1, 0)
    q = "さきほどの「" + t + "」という話に賛成です。席も増やしてほしいです。"
    return {"repeat": {("X", 0): t, ("X", 1): t, ("X", 2): t}, "repeat_quote": {("X", 0): t, ("X", 1): t, ("Y", 1): q, ("Y", 2): q}, "before_owner": {("Y", 0): t}, "quote_same_round": {("X", 1): t, ("Y", 1): q}}[kind]


def child_main(argv):
    make(Path(argv[0]), json.loads(argv[1])).run()


def tree(d):
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(d).rglob("*")) if p.is_file() and p.name not in (".run.lock",) and p.suffix != ".lock"}


def crash_then(name, o1, o2=None, rc=None):
    """1 回目は別プロセス（中断）、2 回目は同じ条件の再開。"""
    d = fresh(name)
    c1, err, _ = SM.child_run(__file__, d, o1)
    a = SM.summarize(d)
    r2 = make(d, o2 if o2 is not None else {k: v for k, v in o1.items() if k not in ("crash", "faults")}).run()
    b = SM.summarize(d)
    j = SM.rows(d / "ledgers/journal.jsonl")
    return {"rc": c1, "stderr": err if rc is not None and c1 != rc else None, "first_sent": a["n_sent"], "new_http": b["n_http"] - a["n_http"], "halted": (r2["halted"] or {}).get("reason"), "halt_detail": (r2["halted"] or {}).get("detail"), "recover": r2.get("recover"), "not_started": len(r2["not_started"]), "dialogues": r2["dialogues"],
            "accounts": {k: b[k] for k in ("n_attempts", "n_sent", "n_http", "n_responses_saved", "n_ledger_rows", "ledger_duplicates", "ledger_matches_closed", "sent_twice", "spent_usd", "ledger_usd")}, "held": [r.get("why") for r in j if r["status"] == "billing_unknown"]}


def one_to_one(a, lost_before_http=0):
    """lost_before_http: 送信の開始の記録の後・HTTP の前に中断した件数（受け手には届いていない）。"""
    return a["ledger_duplicates"] == 0 and a["ledger_matches_closed"] and a["sent_twice"] == 0 and abs(a["spent_usd"] - a["ledger_usd"]) < 1e-9 and a["n_sent"] == a["n_http"] + lost_before_http


# ------------------------------------------------------------------------------------ 1・2 停止の維持
def halts(ex):
    jobs = {f"over_{p}": ex.submit(crash_then, f"over_{p}", {"plan": TWO, "faults": OVER, "crash": {"point": p, "role": "I", "nth": 10}}, None, CC[p]) for p in CRASH_OVER}
    jobs["cap"] = ex.submit(crash_then, "stop_cap", {"plan": TWO, "max_attempts": 12, "crash": {"point": "after_stop_row_before_halt"}}, {"plan": TWO, "max_attempts": 12}, 29)
    jobs["boundary"] = ex.submit(crash_then, "stop_boundary", {"plan": TWO, "mix": True, "crash": {"point": "after_stop_row_before_halt"}}, {"plan": TWO}, 29)

    def old():
        d = fresh("old_over")
        c, _ = S22.child_run(EX.__file__, d, {"plan": TWO, "faults": OVER, "crash": {"point": "after_settle_before_ledger", "role": "I", "nth": 10}})
        n = S22.summarize(d)["n_http"]
        c2, _ = S22.child_run(EX.__file__, d, {"plan": TWO})
        s = S22.summarize(d)
        return {"rc": [c, c2], "halted_after_resume": s["halted"], "new_http": s["n_http"] - n, "not_started": s["not_started"]}
    jobs["v22_reproduced"] = ex.submit(old)
    return jobs


# ------------------------------------------------------------------------------------ 3 使用量
def usage_cases():
    out = {}
    for k in USAGE + ("bound_exceeded_no_completion", "completion_over"):
        d = fresh(f"usage_{k}")
        r = make(d, {"plan": D1, "faults": [F_("P", 3, k)]}).run()
        j = SM.rows(d / "ledgers/journal.jsonl")
        res = {f"{x['call_id']}:{x['attempt']}": x for x in j if x["status"] == "reserved"}
        held = [x for x in j if x["status"] == "billing_unknown"]
        over = [x for x in j if x["status"] == "settled" and x.get("bound_exceeded")]
        out[k] = {"held": [x["why"] for x in held], "held_ge_reserved": all(x["held_usd"] >= res[f"{x['call_id']}:{x['attempt']}"]["reserved_usd"] - 1e-12 for x in held), "halted": (r["halted"] or {}).get("reason"), "n_settled_over": len(over), "dialogues": {q: v["reason"] for q, v in r["dialogues"].items()},
                  "accounts_ok": one_to_one(SM.summarize(d))}
    d = fresh("old_usage")
    f0 = S22.FakeHttp22
    try:
        S22.FakeHttp22 = SM.FakeHttp23
        s = S22.Sim22(d, {"plan": D1, "faults": [F_("P", 3, "usage_no_completion")]}, FX.SCRIPTS["early"], FX.TEXTMAP)
        s.run()
    finally:
        S22.FakeHttp22 = f0
    z = [x for x in SM.rows(d / "ledgers/journal.jsonl") if x["status"] == "settled" and x.get("completion_tokens") == 0]
    out["v22_reproduced"] = {"settled_with_zero_output": len(z), "held": sum(1 for x in SM.rows(d / "ledgers/journal.jsonl") if x["status"] == "billing_unknown")}
    return out


# ------------------------------------------------------------------------------------ 4・5 照合の順番
def edit_jsonl(p, f):
    rs = SM.rows(p)
    rs = f(rs)
    p.write_text("".join((x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)) + "\n" for x in rs), encoding="utf-8")


def upd(i, **kw):
    def f(rs):
        rs[i].update(kw)
        return rs
    return f


def preflight_cases():
    base = fresh("pf_base")
    o0 = {"plan": D1}
    rc, err, _ = SM.child_run(__file__, base, dict(o0, crash={"point": "after_response_saved", "role": "P", "nth": 7}))
    other = fresh("pf_other")                                          # 別の実行 ID で終わった置き場（接続確認に当たる）
    make(other, dict(o0, run_id=SM.FAKE + "other")).run()
    L, J, R, ST = "ledgers/isolated_mock_ledger.jsonl", "ledgers/journal.jsonl", "ledgers/responses.jsonl", f"states/{D}_FH_state.json"

    def state_other(d):
        shutil.copy(other / ST, d / ST)

    def halt_other(d):
        (d / "halt.json").write_text(json.dumps({"reason": "cap_reached", "run_id": SM.FAKE + "other"}), encoding="utf-8")
    cases = {
        "run_id": (None, dict(o0, run_id=SM.FAKE + "v23b")), "unit": (None, dict(o0, unit="connect", approved_usd=13.97, max_attempts=148, logical_calls={"P": 42, "I": 22, "FH": 10})), "conditions": (None, dict(o0, max_proposals=9)),
        "no_approval": (None, dict(o0, no_approval=True)), "approval_real_kind": (None, dict(o0, approval_over={"mock": False})), "approval_design": (None, dict(o0, approval_over={"design_sha256": "0" * 64})), "approval_text_changed": (None, dict(o0, approval_over={"quote": "changed after the first run"})),
        "approval_amount": (None, dict(o0, approval_over={"approved_usd": 20.0})), "ledger_baseline_rows": (None, dict(o0, approval_over={"ledger_rows_at_approval": 2})), "ledger_baseline_changed": (lambda d: edit_jsonl(d / L, upd(0, cost_usd=0.5)), o0),
        "ledger_foreign_row": (lambda d: edit_jsonl(d / L, lambda rs: rs + [{"run_id": "someone-else", "attempt_id": "x:1", "status": "ok", "cost_usd": 0.5, "cost_reserved_usd": 0}]), o0), "ledger_amount": (lambda d: edit_jsonl(d / L, upd(-1, cost_usd=0.0)), o0),
        "journal_other_run": (lambda d: edit_jsonl(d / J, upd(3, run_id="someone-else")), o0), "journal_no_run_id": (lambda d: edit_jsonl(d / J, upd(3, run_id=None)), o0), "journal_unreadable": (lambda d: open(d / J, "a").write('{"call_id": "cut'), o0),
        "response_other_run": (lambda d: edit_jsonl(d / R, upd(-1, run_id="someone-else")), o0), "response_other_request": (lambda d: edit_jsonl(d / R, upd(-1, final_sha="0" * 64)), o0), "response_duplicate": (lambda d: edit_jsonl(d / R, lambda rs: rs + [rs[-1]]), o0),
        "response_without_reservation": (lambda d: edit_jsonl(d / R, upd(-1, attempt_id="none:1")), o0), "response_unreadable": (lambda d: open(d / R, "a").write('{"attempt_id": "cut'), o0), "state_other_run": (state_other, o0), "halt_other_run": (halt_other, o0),
        "identity_missing": (lambda d: (d / "identity.json").unlink(), o0), "conditions_missing": (lambda d: (d / "run_conditions.json").unlink(), o0)}
    out = {}
    for n, (f, o) in cases.items():
        d = fresh(f"pf_{n}")
        shutil.copytree(base, d)
        if f:
            f(d)
        t0 = tree(d)
        r = make(d, o).run()
        out[n] = {"halted": (r["halted"] or {}).get("reason"), "stage": r["stage"], "unchanged": tree(d) == t0, "started": bool(r["dialogues"]), "problem": (r.get("problems") or [None])[0]}
    d = fresh("pf_ok")
    shutil.copytree(base, d)
    r = make(d, o0).run()
    s = SM.summarize(d)
    out["_resume_with_same_conditions"] = {"rc_first": rc, "stderr": err if rc != CC["after_response_saved"] else None, "halted": r["halted"], "recover": r["recover"], "dialogues": {k: v["reason"] for k, v in r["dialogues"].items()}, "one_to_one": one_to_one(s), "n_sent": s["n_sent"]}
    d = fresh("pf_foreign_copy")                                        # 別の実行の記録だけを新しい置き場へ写す
    (d / "ledgers").mkdir(parents=True)
    for f in ("journal.jsonl", "responses.jsonl"):
        shutil.copy(other / "ledgers" / f, d / "ledgers" / f)
    s = make(d, o0)                                                     # 模擬台帳（人工の 3 行）は承認の組み立ての時に作られる
    t0 = tree(d)
    r = s.run()
    out["_foreign_records_in_new_dir"] = {"halted": (r["halted"] or {}).get("reason"), "stage": r["stage"], "unchanged": tree(d) == t0, "http": len(SM.rows(d / "final_bodies/http_log.jsonl"))}
    b2 = fresh("old_pf")                                                # v22: 承認の不一致より前の書込み
    S22.child_run(EX.__file__, b2, {"plan": D1, "crash": {"point": "after_response_saved", "role": "P", "nth": 7}})
    n0 = [len(SM.rows(b2 / f)) for f in (J, L)]
    S22.child_run(EX.__file__, b2, {"plan": D1, "approval_over": {"design_sha256": "0" * 64}})
    out["_v22_reproduced"] = {"rows_written_before_the_approval_stop": {"journal": sum(1 for x in SM.rows(b2 / J)[n0[0]:] if x["status"] in ("settled", "ok", "replayed")), "ledger": len(SM.rows(b2 / L)) - n0[1]}, "halted": S22.summarize(b2)["halted"]}
    return out


# ------------------------------------------------------------------------------------ 6 由来
def bys(d, m, role):
    return [{"round": x["round"], "person": x["person"], "by": [(b["field"], b["utterance_id"], b["person"], b["round"], b["via"]) for e in x["scan"]["provenance"]["explained"] for b in e["by"]]} for x in SM.rows(d / "final_bodies/final_log.jsonl") if x["role"] == role and x.get("method") in (m, "shared")]


def provenance_cases():
    out = {}
    for k in ("repeat", "repeat_quote"):
        d = fresh(f"pv_{k}")
        r = make(d, {"plan": D1, "script": "max", "say": k, "max_proposals": 3}).run()
        j = SM.rows(d / "ledgers/journal.jsonl")
        bad, n = [], 0
        for x in SM.rows(d / "final_bodies/final_log.jsonl"):           # 一致の一つ一つを、試行の記録の発話と突き合わせる
            log = {q["utterance_id"]: q for q in BD.public_log23(j, x["dialogue"], x["method"])}
            for e in x["scan"]["provenance"]["explained"]:
                fields = [b["field"] for b in e["by"]]
                for b in e["by"]:
                    n += 1
                    q = log[b["utterance_id"]]
                    vis = x["round"] if x["role"] == "FH" or b["field"] == "utterance" else x["round"] - 1
                    if not (e["marker"] in {hashlib.sha256(FX.private_sentence(1, 0).encode()).hexdigest()[:10]} and FX.private_sentence(1, 0) in q["text"] and (q["person"], q["round"]) == (b["person"], b["round"]) and b["round"] <= vis and b["public_from_round"] == b["round"] + 1):
                        bad.append(b["utterance_id"])
                if len(fields) != len(set(fields)):
                    bad.append("dup")
        ids = lambda m, ro: sorted({b[1] for x in bys(d, m, ro) for b in x["by"]})  # noqa: E731
        out[k] = {"halted": r["halted"], "dialogues": {q: v["reason"] for q, v in r["dialogues"].items()}, "n_bound": n, "wrong": bad, "ids": {"FH": ids("FH", "FH"), "P": ids("B", "P"), "I": ids("B", "I")}, "all_ok": all(x["scan"]["ok"] for x in SM.rows(d / "final_bodies/final_log.jsonl")), "via": sorted({b[4] for m in ("FH", "B") for ro in ("P", "I", "FH") for x in bys(d, m, ro) for b in x["by"]})}
    for k in ("before_owner", "quote_same_round"):
        d = fresh(f"pv_{k}")
        r = make(d, {"plan": D1, "script": "max", "say": k, "max_proposals": 3}).run()
        z = [x for x in SM.rows(d / "final_bodies/final_log.jsonl") if not x["scan"]["ok"]]
        out[k] = {"halted": (r["halted"] or {}).get("reason"), "not_started": len(r["not_started"]), "stopped_sent": sum(1 for x in z if x["final_sha"] in {h["sha"] for h in SM.rows(d / "final_bodies/http_log.jsonl")}), "why": sorted({w for x in z for e in x["scan"]["provenance"]["unexplained"] for w in e["why"]})}
    d = fresh("pv_old_repeat")
    s = S22.Sim22(d, {"plan": D1, "max_proposals": 3}, FX.SCRIPTS["max"], FX.TEXTMAP)
    s.sayings = sayings("repeat")
    s.run()
    out["v22_reproduced"] = {"ids_in_FH_history": sorted({b[1] for x in bys(d, "FH", "FH") for b in x["by"]}), "n_matches_in_last_FH_body": max((len(x["by"]) for x in bys(d, "FH", "FH")), default=0)}
    # 部品の対照（人工の文）: 巡の食い違い・並びの違い・多すぎる一致・欄の外
    mk, t, P = "あいうえおかきくけこさしすせそ", "前に。あいうえおかきくけこさしすせそ。後に", ("X", "Y")
    log = [{"utterance_id": f"round{k}-{p}", "person": p, "round": k, "text": x, "call_id": "c", "attempt": 1} for k, p, x in ((0, "X", t), (0, "Y", "別の文です"), (1, "X", t), (1, "Y", "また別の文です"))]
    h = [{"round": f"round{r['round']}", "speaker": r["person"], "text": r["text"]} for r in log]

    def fh(hist, extra=""):
        u = {"history": hist, "operations": extra}
        q = BD.split_hits23({"X": [mk], "Y": []}, P, "FH", None, u, json.dumps(u, ensure_ascii=False), log, 1)
        return {"ok": not q["unexplained"], "ids": [b["utterance_id"] for e in q["explained"] for b in e["by"]]}

    def pb(us):
        u = {"public": {"utterances": us}}
        q = BD.split_hits23({"X": [mk], "Y": []}, P, "P", "Y", u, json.dumps(u, ensure_ascii=False), log, 2)
        return {"ok": not q["unexplained"], "ids": [b["utterance_id"] for e in q["explained"] for b in e["by"]]}

    def ip(ctx, ut="今の発話", log2=None, cur=2):
        u = {"utterance": ut, "speaker": "Y", "context": ctx}
        lg = (log2 or log) + [{"utterance_id": "round2-Y", "person": "Y", "round": 2, "text": "今の発話", "call_id": "c", "attempt": 1}]
        q = BD.split_hits23({"X": [mk], "Y": []}, P, "I", None, u, json.dumps(u, ensure_ascii=False), lg, cur)
        return {"ok": not q["unexplained"], "ids": [b["utterance_id"] for e in q["explained"] for b in e["by"]]}
    us = [{"speaker": r["person"], "text": r["text"]} for r in log]
    out["unit"] = {"FH_normal": fh(h), "FH_round_changed": fh(h[1:] + [dict(h[0], round="round1")]), "FH_one_more_copy": fh(h + [dict(h[0], round="round2")]), "FH_outside_field": fh(h, mk), "P_normal": pb(us), "P_reordered": pb([us[0], us[2], us[1], us[3]]), "P_one_missing": pb(us[1:]),
                   "P_one_more_copy": pb(us + [us[0]]), "I_context_full": ip(us), "I_context_truncated": ip(us[2:]), "I_context_not_tail": ip(us[:2]), "I_context_same_round_added": ip(us + [{"speaker": "X", "text": t}])}
    return out


# ------------------------------------------------------------------------------------ 7 組合せ
def combos(ex):
    ref = {"plan": D1}
    pts = {"after_reserve": ("P", 5), "after_send_begin": ("P", 5), "after_http_before_save": ("I", 9), "after_response_saved": ("FH", 3), "after_settle_before_ledger": ("P", 5), "after_ledger_before_outcome": ("I", 9), "after_outcome": ("P", 6)}
    jobs = {p: ex.submit(crash_then, f"combo_{p}", dict(ref, crash={"point": p, "role": r, "nth": n}), ref, CC[p]) for p, (r, n) in pts.items()}
    bad = [F_("I", 1, "not_json"), F_("I", 2, "length")]
    jobs["invalid_then_crash"] = ex.submit(crash_then, "combo_invalid", dict(ref, faults=bad, crash={"point": "after_outcome", "role": "I", "nth": 9}), dict(ref, faults=[F_("I", 1, "length")]), CC["after_outcome"])
    jobs["usage_partial_then_crash"] = ex.submit(crash_then, "combo_usage", dict(ref, faults=[F_("P", 3, "usage_no_completion")], crash={"point": "after_response_saved", "role": "P", "nth": 4}), ref, CC["after_response_saved"])
    jobs["unknown_across_resume"] = ex.submit(crash_then, "combo_unknown", {"plan": TWO, "faults": [F_("P", 3, "usage_missing")], "crash": {"point": "after_send_begin", "role": "P", "nth": 7}}, {"plan": TWO}, CC["after_send_begin"])
    jobs["budget_then_crash"] = ex.submit(crash_then, "combo_budget", {"plan": TWO, "approved_usd": 0.45, "crash": {"point": "after_settle_before_ledger", "nth": 9}}, {"plan": TWO, "approved_usd": 0.45}, CC["after_settle_before_ledger"])
    return jobs


# ------------------------------------------------------------------------------------ 8・9 HTTP・実の送信口
def http_cases():
    out = {}
    for k in NET:
        d = fresh(f"http_{k}")
        s = make(d, {"plan": D1, "port": "loopback", "faults": [F_("P", 3, k)], "timeout": 1.0, "delay": 2.0})
        r = s.run()
        z, j = SM.summarize(d), SM.rows(d / "ledgers/journal.jsonl")
        held = [x for x in j if x["status"] == "billing_unknown"]
        txt = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in d.rglob("*") if p.is_file() and p.suffix in (".json", ".jsonl"))
        out[k] = {"held": [x["why"] for x in held], "api_error": held[0].get("api_error") if held else None, "halted": (r["halted"] or {}).get("reason"), "dialogues": {q: v["reason"] for q, v in r["dialogues"].items()}, "received": len(s.loop.seen), "n_sent": z["n_sent"], "one_to_one": one_to_one(z),
                  "headers_ok": all(x["auth_is_loopback_constant"] and x["content_type"] == "application/json" for x in s.loop.seen), "bodies_match": sorted(x["sha"] for x in s.loop.seen) == sorted(x["final_sha"] for x in j if x["status"] == "reserved"), "message_or_auth_saved": "synthetic message" in txt or RP.LOOPBACK_AUTH23 in txt or "Bearer" in txt}
    return out


def port_controls():
    out, env0 = {}, {k: os.environ.get(k) for k in ("PLAZA_API_DISABLED", "PLAZA_STEP2_REAL_API")}
    rid = CT.REAL_RUN_PREFIX23 + "test-only"

    def refused(f):
        try:
            f()
            return None
        except T22.NotConnected22 as e:
            return str(e)[:200]
    ok = lambda: []  # noqa: E731
    try:
        out["default"] = refused(lambda: RP.RealPort23("real", rid, check=ok))
        os.environ["PLAZA_STEP2_REAL_API"] = rid
        out["disabled_flag"] = refused(lambda: RP.RealPort23("real", rid, check=ok))
        os.environ.pop("PLAZA_API_DISABLED")
        os.environ["PLAZA_STEP2_REAL_API"] = rid + "x"
        out["other_run_id"] = refused(lambda: RP.RealPort23("real", rid, check=ok))
        os.environ["PLAZA_STEP2_REAL_API"] = rid
        out["no_check"] = refused(lambda: RP.RealPort23("real", rid))
        out["approval_problem"] = refused(lambda: RP.RealPort23("real", rid, check=lambda: ["approval record missing"]))
    finally:
        for k, v in env0.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
    out["loopback_other_host"] = refused(lambda: RP.RealPort23("loopback", rid, endpoint="http://example.invalid:80/v1"))
    out["loopback_official"] = refused(lambda: RP.RealPort23("loopback", rid, endpoint=RP.OFFICIAL23))
    out["unknown_mode"] = refused(lambda: RP.RealPort23("auto", rid))
    d = fresh("port_gate")
    s = make(d, {"plan": D1})
    out["fake_gate_on_real_ledger"] = refused(lambda: CT.Gate23(s.design, s.gate.approval, s.run_id, SM.REAL_LEDGER, SM.REAL_LEDGER, "fake"))
    out["real_gate_on_other_ledger"] = refused(lambda: CT.Gate23(s.design, s.gate.approval, s.run_id, s.gate.ledger_path, SM.REAL_LEDGER, "real"))
    # 実の承認の照合の関数（人工の台帳と、保存しない試験用の記録だけ）
    led = s.gate.ledger_path

    def probs(unit="connect", caps=None, over=None, model=None, rid2=rid):
        cond = copy.deepcopy(s.cond)
        cond["identity"] = {"run_id": rid2, "unit": unit}
        for r, ch in (model or {}).items():
            cond["model_cfg"][r].update(ch)
        dz = T22.design22(unit, rid2, cond, caps or SM.caps23(unit), "A")
        a = SM.approval_record23(dz, led, 3, mock=False, approved_by="TEST ONLY", quote="TEST ONLY（照合の関数の対照。保存しない）")
        a.update(over or {})
        return CT.approval_problems23(a, rid2, dz, led, set(), "real")[0]
    out["real_check"] = {"complete_record": probs(), "mock_record": probs(over={"mock": True}), "cap_over_unit": probs(caps=SM.caps23("connect", approved_usd=0.73)), "attempts_over_unit": probs(caps=SM.caps23("connect", max_attempts=7)), "calls_over_unit": probs(caps=SM.caps23("connect", logical_calls={"P": 2, "I": 1, "FH": 1})),
                         "unknown_unit": probs(unit="main", caps=SM.caps23("connect")), "other_model": probs(model={"P": {"model": "other-model"}}), "other_effort": probs(model={"I": {"reasoning_effort": "medium"}}), "other_output_cap": probs(model={"FH": {"max_completion_tokens": 3000}}),
                         "fake_run_id": probs(rid2=SM.FAKE + "x"), "baseline_differs": probs(over={"ledger_at_approval_usd": 9.0}), "no_record": CT.approval_problems23(None, rid, s.design, led, set(), "real")[0]}
    out["env_file_loaded"] = llm_client._ENV_LOADED
    return out


# ------------------------------------------------------------------------------------ 10 走査
def scans():
    sp, _ = S22.specs_figs()
    out, dirty = {}, ("pv_", "old_", "stop_boundary")
    for k in ("repeat", "repeat_quote"):
        d, tot = TMPS / f"pv_{k}", {"n_explained": 0, "unexplained": []}
        j, mk = SM.rows(d / "ledgers/journal.jsonl"), S22.PS.markers_for((1, 3), sp)
        for m in ("FH", "B"):
            log = BD.public_log23(j, D, m)
            for obj in (SM.state_of(d, D, m), [x for x in j if x.get("method") in (m, "shared")], [x for x in SM.rows(d / "ledgers/responses.jsonl") if x.get("method") in (m, "shared")]):
                q = BD.scan_saved23(obj, mk, SM.PERSONS, log)
                tot["n_explained"] += q["n_explained"]
                tot["unexplained"] += q["unexplained"]
        rest = [x for f in ("ledgers/isolated_mock_ledger.jsonl", "final_bodies/final_log.jsonl", "campaign_history.jsonl") for x in SM.rows(d / f)]
        tot["other_files_unexplained"] = len(BD.scan_saved23(rest, mk, SM.PERSONS, [])["unexplained"])
        out[k] = dict(tot, n_unexplained=len(tot["unexplained"]), unexplained=tot["unexplained"][:4])
    d = TMPS / "pv_repeat"
    j, st = SM.rows(d / "ledgers/journal.jsonl"), SM.state_of(d, D, "B")
    log, mk = BD.public_log23(j, D, "B"), S22.PS.markers_for((1, 3), sp)
    a, b, c = copy.deepcopy(st), copy.deepcopy(st), copy.deepcopy(st)
    a["proposals"][0]["note"] = FX.private_sentence(3, 0)
    b["proposals"][0]["note"] = FX.private_sentence(1, 0)                # 公開で述べた文でも、発話を入れる欄でない場所
    c["utterances"][1]["text"] = FX.private_sentence(1, 0)               # 別の人の発話の欄
    out["direct_mix_detected"] = [len(BD.scan_saved23(x, mk, SM.PERSONS, log)["unexplained"]) for x in (a, b, c)]
    clean = [p for p in sorted(TMPS.iterdir()) if p.is_dir() and not p.name.startswith(dirty)]
    out["other_dirs"] = {"n_dirs": len(clean), **S22.S21.leak_scan(clean)}
    return out


PARTS = {"usage": usage_cases, "preflight": preflight_cases, "provenance": provenance_cases, "http": http_cases, "port": port_controls}


def part_main(name):
    (TMPS / f"part_{name}.json").write_text(json.dumps(PARTS[name](), ensure_ascii=False, default=str), encoding="utf-8")


def run_part(name):
    p = subprocess.run([sys.executable, __file__, "part", name], cwd=str(HERE.parent), env=dict(os.environ, PLAZA_API_DISABLED="1"), capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"part {name}: " + (p.stderr or "")[-500:])
    return json.loads((TMPS / f"part_{name}.json").read_text(encoding="utf-8"))


def cmd_safety(a):
    M.conditions("V23-3_safety", COND)
    with M.Unit("V23-3_safety", files=FILES_S, impl_files=IMPL_S, implemented="boundary23・control23・transport23・campaign23・realport23・send23") as u:
        c, crit, out = COND["criteria"], {}, {}
        led0, t0 = V.file_sha(SM.REAL_LEDGER), time.time()
        if TMPS.exists():
            shutil.rmtree(TMPS)
        TMPS.mkdir(parents=True)
        with ThreadPoolExecutor(4) as ex, ThreadPoolExecutor(5) as ep:
            pj = {k: ep.submit(run_part, k) for k in PARTS}
            hj, cj = halts(ex), combos(ex)
            out["halt"], out["combinations"] = {k: v.result() for k, v in hj.items()}, {k: v.result() for k, v in cj.items()}
            out.update({k: v.result() for k, v in pj.items()})
        d = fresh("combo_ref")
        r = make(d, {"plan": D1}).run()
        keys = lambda x: {m: [p.get("state_key") for p in (SM.state_of(x, D, m) or {"proposals": []})["proposals"]] for m in ("FH", "B")}  # noqa: E731
        kr = keys(d)
        out["combinations"]["_reference"] = {"dialogues": {k: v["reason"] for k, v in r["dialogues"].items()}, "n_sent": SM.summarize(d)["n_sent"]}
        # G1・G2
        h = out["halt"]
        sv = [h[f"over_{p}"] for p in CRASH_OVER if p != "after_http_before_save"]
        lost = h["over_after_http_before_save"]
        crit[c[0]] = all(h[f"over_{p}"]["rc"] == CC[p] for p in CRASH_OVER) and all(x["new_http"] == 0 and x["halted"] == "bound_exceeded" and x["not_started"] == 4 and one_to_one(x["accounts"]) for x in sv) and lost["held"] == ["send_begun_without_saved_response"] and lost["accounts"]["sent_twice"] == 0 and one_to_one(lost["accounts"]) \
            and h["v22_reproduced"]["halted_after_resume"] is None and h["v22_reproduced"]["new_http"] > 0
        crit[c[1]] = h["cap"]["rc"] == h["boundary"]["rc"] == 29 and h["cap"]["halted"] == "cap_reached" and h["boundary"]["halted"] in ("boundary_stop", "condition_mismatch") and h["cap"]["new_http"] == h["boundary"]["new_http"] == 0
        us = out["usage"]
        crit[c[2]] = all(len(us[k]["held"]) == 1 and us[k]["held_ge_reserved"] and us[k]["halted"] is None and us[k]["accounts_ok"] for k in USAGE) and us["bound_exceeded_no_completion"]["halted"] == us["completion_over"]["halted"] == "bound_exceeded" and us["bound_exceeded_no_completion"]["held_ge_reserved"] and us["completion_over"]["n_settled_over"] == 1 \
            and us["v22_reproduced"] == {"settled_with_zero_output": 1, "held": 0}
        pf = out["preflight"]
        cs = {k: v for k, v in pf.items() if not k.startswith("_")}
        ok = pf["_resume_with_same_conditions"]
        crit[c[3]] = len(cs) == 24 and all(v["stage"] == "preflight" and v["unchanged"] and not v["started"] and v["halted"] in ("approval_stop", "condition_mismatch", "ledger_mismatch", "cap_reached") for v in cs.values()) and ok["halted"] is None and set(ok["dialogues"].values()) == {"all_explicit_accept"} and ok["one_to_one"] \
            and pf["_v22_reproduced"]["rows_written_before_the_approval_stop"]["ledger"] >= 1 and pf["_v22_reproduced"]["rows_written_before_the_approval_stop"]["journal"] >= 1
        crit[c[4]] = pf["_foreign_records_in_new_dir"] == {"halted": "condition_mismatch", "stage": "preflight", "unchanged": True, "http": 0}
        pv, un = out["provenance"], out["provenance"]["unit"]
        r3 = ["round0-X", "round1-X", "round2-X"]
        crit[c[5]] = all(pv[k]["halted"] is None and not pv[k]["wrong"] and pv[k]["all_ok"] and pv[k]["n_bound"] > 0 for k in ("repeat", "repeat_quote")) and set(r3) <= set(pv["repeat"]["ids"]["FH"]) and set(r3) <= set(pv["repeat"]["ids"]["P"]) and set(r3) <= set(pv["repeat"]["ids"]["I"]) and pv["v22_reproduced"]["ids_in_FH_history"] == ["round0-X"] \
            and any(x.startswith("quoted_after_owner") for x in pv["repeat_quote"]["via"]) and all(pv[k]["halted"] == "boundary_stop" and pv[k]["stopped_sent"] == 0 for k in ("before_owner", "quote_same_round")) \
            and [k for k, v in un.items() if v["ok"]] == ["FH_normal", "P_normal", "I_context_full", "I_context_truncated"] and un["FH_normal"]["ids"] == un["P_normal"]["ids"] == un["I_context_full"]["ids"] == ["round0-X", "round1-X"] and un["I_context_truncated"]["ids"] == ["round1-X"]
        cb = out["combinations"]
        same = lambda n: cb[n]["halted"] is None and {k: v["reason"] for k, v in cb[n]["dialogues"].items()} == cb["_reference"]["dialogues"] and keys(TMPS / f"combo_{n}") == kr and cb[n]["accounts"]["n_sent"] == cb["_reference"]["n_sent"]  # noqa: E731
        held = lambda n: cb[n]["held"] == ["send_begun_without_saved_response"] and sum(1 for v in cb[n]["dialogues"].values() if str(v["reason"]).startswith("billing_unknown")) == 1  # noqa: E731
        pts = ("after_reserve", "after_send_begin", "after_http_before_save", "after_response_saved", "after_settle_before_ledger", "after_ledger_before_outcome", "after_outcome")
        out["crash_points"] = {p: "same_as_uninterrupted" if same(p) else "held_not_resent" if held(p) else "NG" for p in pts}
        inv = EX.invariant(SM.rows(TMPS / "combo_budget/ledgers/journal.jsonl"), "A", 0.45)
        out["budget_invariant"] = inv
        iv, up, uk = cb["invalid_then_crash"], cb["usage_partial_then_crash"], cb["unknown_across_resume"]
        crit[c[6]] = all(v == ("held_not_resent" if p in ("after_send_begin", "after_http_before_save") else "same_as_uninterrupted") for p, v in out["crash_points"].items()) and iv["dialogues"][f"{D}|B"]["reason"] == "technical_failure" and iv["new_http"] == 1 \
            and up["held"] == ["usage_partial:completion_tokens"] and {k: v["reason"] for k, v in up["dialogues"].items()} == cb["_reference"]["dialogues"] and uk["halted"] == "billing_unknown_limit" and uk["new_http"] == 0 and len(uk["held"]) == 2 and cb["budget_then_crash"]["halted"] == "budget_cap_reached" and inv["ok"] and inv["settled_and_held"] <= 0.45 + 1e-9 \
            and all(one_to_one(v["accounts"], int(v["rc"] == CC["after_send_begin"])) for k, v in cb.items() if k != "_reference")
        ht = out["http"]
        crit[c[7]] = all(v["held"] == [NET[k]] and v["received"] == v["n_sent"] and v["one_to_one"] and v["headers_ok"] and v["bodies_match"] and not v["message_or_auth_saved"] and v["halted"] == ("transport_auth_config" if k in ("http_400", "redirect") else None) for k, v in ht.items())
        po, rc = out["port"], out["port"]["real_check"]
        crit[c[8]] = all(po[k] for k in ("default", "disabled_flag", "other_run_id", "no_check", "approval_problem", "loopback_other_host", "loopback_official", "unknown_mode", "fake_gate_on_real_ledger", "real_gate_on_other_ledger")) and rc["complete_record"] == [] and all(v for k, v in rc.items() if k != "complete_record") and po["env_file_loaded"] is False
        out["scans"] = scans()
        z = out["scans"]
        out["real_ledger_same"] = V.file_sha(SM.REAL_LEDGER) == led0 == V.load(M.PROT / "start_state_pw_v23.json")["ledger"]["sha256"]
        crit[c[9]] = all(z[k]["n_unexplained"] == 0 and z[k]["n_explained"] > 0 and z[k]["other_files_unexplained"] == 0 for k in ("repeat", "repeat_quote")) and all(n >= 1 for n in z["direct_mix_detected"]) and z["other_dirs"]["n_hits"] == 0 and out["real_ledger_same"]
        out["sec"] = round(time.time() - t0, 1)
        u.criteria = crit
        u.save("v3/v3_safety.json", M.head("V23-3_safety", "send_safety_and_boundary", FILES_S, criteria=crit, **out))
        u.findings = [f"停止の維持 {sum(x['new_http'] == 0 for x in sv)}/5、照合の不一致 {len(cs)} 種で書込み 0", f"中断 7 点 {out['crash_points']}"]
        u.unverified = ["実サービスの失敗の形・課金の扱い", "言い換えによる意味の漏れ"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("halt", "usage", "crash_points", "budget_invariant", "scans", "sec")}, ensure_ascii=False, default=str)[:5000])


COMMANDS = {"safety": cmd_safety}
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "child":
    child_main(sys.argv[2:])
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "part":
    part_main(sys.argv[2])
