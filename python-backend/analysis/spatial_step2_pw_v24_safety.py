"""pw-dev-v24【3】: 実行と承認の対応・内部例外の停止・処理区分・原応答の隔離・停止の維持（V24-3 safety）。研究 API を使わない。実認証情報・実台帳の書込みを使わない。

v23 で確かめた項目のうち、v24 で書き換えた経路（送信処理・照合・対話の実行）が影響するものを、v24 の処理で確かめ直す。v23 で起きていた不足（検証関数の例外の送り直し）は v23 の処理で再現する。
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
import spatial_step2_pw_v22_exec as EX  # noqa: E402  読むだけ（事例の入口・不変条件の計算）
import spatial_step2_pw_v22_fix as FX  # noqa: E402  読むだけ（資料の文の実行時の読み込み）
import spatial_step2_pw_v22_trace as TR  # noqa: E402  読むだけ（模擬の FH）
import spatial_step2_pw_v24 as M  # noqa: E402
import spatial_step2_pw_v24_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend import llm_client  # noqa: E402

V, S22, D, CT, RP, T24, FT, CN = M.V, SM.S22, "N1x3_r1", SM.CT, SM.RP, SM.T24, SM.FT, SM.CN
DC = "N1x3_c1"
FILES_S = M.FILES + (__file__, SM.__file__)
PK = "python-backend/plaza_backend/consensus_w24/"
IMPL_S = ("python-backend/analysis/spatial_step2_pw_v24_safety.py", "python-backend/analysis/spatial_step2_pw_v24_sim.py") + tuple(PK + f for f in ("control24.py", "transport24.py", "campaign24.py", "send24.py", "realport24.py", "faults24.py", "runner24.py", "connect24.py", "savedscan24.py"))
TMPS = M.TMP / "safety"
D1, TWO, DCON = [[D, ["FH", "B"]]], [[D, ["FH", "B"]], ["N1x5_r1", ["FH", "B"]]], [[DC, ["CONNECT"]]]
CC, F_ = T24.CRASH_CODES24, EX.F_
OVER = [F_("I", 2, "bound_exceeded")]                                  # 通算 10 回目の送信（FH の対話 8 回の後の、B の 2 件目の解釈）
CRASH_OVER = ("after_http_before_save", "after_response_saved", "after_account_row_before_halt", "after_settle_before_ledger", "after_ledger_before_outcome", "after_outcome")
USAGE = ("usage_missing", "usage_no_completion", "usage_null_completion", "usage_no_prompt", "usage_total_mismatch")
NET = {"timeout": "transport:timeout", "connection": "transport:connection", "http_500": "transport:http_5xx", "http_429": "transport:http_429", "bad_body": "transport:transport_exception", "http_400": "transport:http_4xx", "redirect": "transport:http_4xx"}
OLD_REQ = "doc/research/spatial_consensus/step2_v2/pref_weights/v23/protocol/request_pw_v23_2026-12-22.md"
FAULT_PILOT = {  # 段階: (何回目か, 起きる方式)。方式 FH の後に B を動かす
    "validator:P": (3, "FH"), "validator:FH": (2, "FH"), "fh_apply": (2, "FH"), "fh_apply_converted": (2, "FH"), "quantities": (2, "FH"), "render": (1, "FH"), "validator:I": (2, "B"), "support": (2, "B")}
FAULT_CONNECT = {"validator:P": 1, "validator:I": 1, "validator:FH": 1, "fh_apply": 1, "fh_apply_converted": 1}
COND = {
    "request": "【3】①②③・【5】", "purpose": "実行と承認の対応・内部例外・処理区分・原応答の隔離・停止の維持を、模擬の送信口と隔離した台帳で確かめる",
    "materials": "台本の本人役（early・max）、模擬の I′・FH、代用の支援処理、模擬の承認、隔離した模擬台帳。目印の対照だけ、本人役の資料の文を実行時に読む（保存物・文書・ログには目印のハッシュだけ）",
    "fault_stages": {"pilot": {k: list(v) for k, v in FAULT_PILOT.items()}, "connect": FAULT_CONNECT}, "http": list(NET), "usage": list(USAGE),
    "criteria": [
        "G1 実行と承認の対応: 実行 ID・実施単位・条件・実行版・依頼の原文・追加の指示・承認の根拠・設計・金額・種類・台帳の起点・説明できない台帳の行・試行の記録・保存応答（参照と生の本体の食い違いを含む）・状態・停止の帰属の不一致は、置き場の全ファイルが変わらないまま（鎖錠を除く）送信 0 で止まる。同じ条件での再開は最後まで進む。別の実行の記録を写した新しい置き場でも送らない",
        "G2 照合の時点: 開始の照合に通った後に台帳・承認・参照が変わっても、保存応答の再利用の前・送信の前・台帳への同期の前に見つけ、台帳の行も応答の再利用も足さずに止まる",
        "G3 内部例外（予備実験の形）: 8 つの段階のどこで起きても、理由 internal_exception で止まり、その呼び出しを送り直さず、後の送信・次の方式を始めない。受け取った応答・精算・台帳の行・停止の理由が残る。技術失敗に変えて返された例外も同じ。再開しても停止のまま・送信 0。例外の文は通常の記録に入らない",
        "G4 内部例外（接続確認の形）: 5 つの段階のどこで起きても、接続確認の合否・予備実験へ進む前の照合の両方が不合格になる。起きなければ両方とも合格する",
        "G5 区別: 応答の形式不正（JSON でない・打切り・空）は 1 論理呼び出し 2 試行まで送り直し、停止しない。通常の無効な提案は送り直さず、対話を続ける。v23 では検証関数の例外を送り直していた（再現）",
        "G6 停止の保存の前の中断: 内部例外・試行の上限・境界違反の停止の行の後に中断しても、再開で同じ理由の停止が立て直され、送信 0。入力の上界の超過と 5 点の中断が重なっても同じ",
        "G7 処理区分・画像: 応答の処理区分がない・要求と違う時は、設定の異常として止まり、その試行を予約額の 3 倍以上で留保する。上界の根拠より大きい画像は送らない",
        "G8 使用量と課金不明: 使用量の欠落・不整合の 5 種は予約額以上を留保し、上界の超過は止まる。通信の不明 7 種は送り直さない。課金不明の累計 2 件で後続が止まり、再開をまたいでも数え直さない。費用の規則 A の不変条件が保たれる",
        "G9 中断と再開: 中断 8 点（生の応答の保存と参照の行の間を含む）の再開が、中断なしと同じか、課金不明の留保（送り直しなし）になる。送信・台帳の行・参照の行の重複が 0",
        "G10 実の送信口は既定で使えない: 環境の指定・送信の無効・送信先・承認の種類・単位の上限・モデル設定・処理区分のどれか 1 つが違えば作れない・照合に通らない。確認の間に認証情報を読んでいない。実台帳は開始時と同じ",
        "G11 保存物の走査: 正規の発話の一致は由来を全て説明できる。直接の混入・評価側の識別値・認証情報の形・生の応答の文・公開でない欄・本人だけの図・読めないファイル・公開の欄の食い違いを入れた対照を全て見つける。持ち主が述べる前の引用は送る前に止まる。通常の実行の置き場は全て合格する"],
    "not_claimed": "模擬の失敗での機構の確認。実サービスの失敗の形・課金の扱いは未確認。言い換えによる意味の漏れは検査の対象外"}


def fresh(name):
    d = TMPS / name
    if d.exists():
        shutil.rmtree(d)
    return d


def sayings(kind):
    t = FX.private_sentence(1, 0)
    q = "さきほどの「" + t + "」という話に賛成です。席も増やしてほしいです。"
    return {"repeat_quote": {("X", 0): t, ("X", 1): t, ("Y", 1): q, ("Y", 2): q}, "before_owner": {("Y", 0): t}}[kind]


def make(d, o, cls=None):
    o = dict(o)
    script = o.pop("script", "early")
    sc = {p: v[1:] for p, v in FX.SCRIPTS["both_silent"].items()} if script == "silent_from_start" else FX.SCRIPTS[script]
    s = (cls or SM.Sim24)(d, o, sc, FX.TEXTMAP)
    if o.get("mix"):
        s.scene_extra = {(D, "FH"): FX.private_sentence(1, 0)}
    if o.get("say"):
        s.sayings = sayings(o["say"])
    if o.get("fh"):
        s.fh_mock = lambda: TR.fh_mock(s.E["sc"], o["fh"])
    return s


def child_main(argv):
    make(Path(argv[0]), json.loads(argv[1])).run()


def tree(d):
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(d).rglob("*")) if p.is_file() and p.suffix != ".lock"}


def one_to_one(a, lost_before_http=0):
    """lost_before_http: 送信の開始の記録の後・HTTP の前に中断した件数（受け手には届いていない）。"""
    return a["ledger_duplicates"] == 0 and a["ledger_matches_closed"] and a["sent_twice"] == 0 and abs(a["spent_usd"] - a["ledger_usd"]) < 1e-9 and a["n_sent"] == a["n_http"] + lost_before_http


ACC = ("n_attempts", "n_sent", "n_http", "n_responses_saved", "n_raw", "n_ledger_rows", "ledger_duplicates", "ledger_matches_closed", "sent_twice", "spent_usd", "ledger_usd", "n_internal_fault")


def crash_then(name, o1, o2=None, rc=None):
    """1 回目は別プロセス（中断）、2 回目は同じ条件の再開。"""
    d = fresh(name)
    c1, err, _ = SM.child_run(__file__, d, o1)
    a = SM.summarize(d)
    r2 = make(d, o2 if o2 is not None else {k: v for k, v in o1.items() if k not in ("crash", "faults", "inject")}).run()
    b, j = SM.summarize(d), SM.rows(d / "ledgers/journal.jsonl")
    idx = [x["attempt_id"] for x in SM.rows(d / "ledgers/responses.jsonl")]
    return {"rc": c1, "stderr": err if rc is not None and c1 != rc else None, "first_sent": a["n_sent"], "new_http": b["n_http"] - a["n_http"], "halted": (r2["halted"] or {}).get("reason"), "halt_detail": (r2["halted"] or {}).get("detail"), "recover": r2.get("recover"),
            "not_started": len(r2["not_started"]), "dialogues": {k: {"reason": v["reason"]} for k, v in r2["dialogues"].items()}, "accounts": {k: b[k] for k in ACC}, "held": [r.get("why") for r in j if r["status"] == "billing_unknown"], "ref_duplicates": len(idx) - len(set(idx))}


# ------------------------------------------------------------------------------------ G1・G2 照合
def edit_jsonl(p, f):
    rs = f(SM.rows(p))
    p.write_text("".join((x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)) + "\n" for x in rs), encoding="utf-8")


def upd(i, **kw):
    def f(rs):
        rs[i].update(kw)
        return rs
    return f


L, J, R, RAW, ST = "ledgers/isolated_mock_ledger.jsonl", "ledgers/journal.jsonl", "ledgers/responses.jsonl", str(CT.RAW_REL24), f"states/{D}_FH_state.json"


def preflight_cases():
    base, o0 = fresh("pf_base"), {"plan": D1}
    rc, err, _ = SM.child_run(__file__, base, dict(o0, crash={"point": "after_response_saved", "role": "P", "nth": 7}))
    other = fresh("pf_other")                                          # 別の実行 ID で終わった置き場
    make(other, dict(o0, run_id=SM.FAKE + "other")).run()
    ov = lambda **k: (None, dict(o0, approval_over=k))  # noqa: E731
    old = {"request_path": OLD_REQ, "request_sha256": CT.file_sha24(M.ROOT / OLD_REQ)}

    def raw_text(rs):
        rs[-1]["response"]["text"] = (rs[-1]["response"]["text"] or "") + " "
        return rs
    con = {"unit": "connect", "approved_usd": 13.97, "max_attempts": 148, "logical_calls": {"P": 42, "I": 22, "FH": 10}}
    cases = {
        "run_id": (None, dict(o0, run_id=SM.FAKE + "v24b")), "unit": (None, dict(o0, **con)), "conditions": (None, dict(o0, max_proposals=9)), "request_in_conditions": (None, dict(o0, request_path=OLD_REQ)),
        "no_approval": (None, dict(o0, no_approval=True)), "approval_real_kind": ov(mock=False), "approval_design": ov(design_sha256="0" * 64), "approval_text_changed": ov(quote="changed after the first run"), "approval_amount": ov(approved_usd=20.0), "approval_run_id": ov(run_id=SM.FAKE + "older"), "approval_unit": ov(unit="connect"),
        "basis_missing": ov(basis=None), "basis_no_section": ov(basis={"section": None}), "basis_no_delegation": ov(basis={"delegation": None}), "basis_old_request": ov(basis=old), "basis_request_changed": ov(basis={"request_sha256": "0" * 64}), "basis_no_amendment": ov(basis={"amendment_sha256": None}), "basis_amendment_changed": ov(basis={"amendment_sha256": "0" * 64}), "implementation_version_missing": ov(implementation_version=None),
        "implementation_version_old": ov(implementation_version="0" * 64), "conditions_sha_old": ov(conditions_sha256="0" * 64),
        "ledger_baseline_rows": ov(ledger_rows_at_approval=2), "ledger_baseline_usd": ov(ledger_at_approval_usd=9.0), "ledger_baseline_sha": ov(ledger_sha256_at_approval="0" * 64), "ledger_baseline_changed": (lambda d: edit_jsonl(d / L, upd(0, cost_usd=0.5)), o0),
        "ledger_foreign_row": (lambda d: edit_jsonl(d / L, lambda rs: rs + [{"run_id": "someone-else", "attempt_id": "x:1", "status": "ok", "cost_usd": 0.5, "cost_reserved_usd": 0}]), o0), "ledger_amount": (lambda d: edit_jsonl(d / L, upd(-1, cost_usd=0.0)), o0),
        "journal_other_run": (lambda d: edit_jsonl(d / J, upd(3, run_id="someone-else")), o0), "journal_no_run_id": (lambda d: edit_jsonl(d / J, upd(3, run_id=None)), o0), "journal_unreadable": (lambda d: open(d / J, "a").write('{"call_id": "cut'), o0),
        "raw_other_run": (lambda d: edit_jsonl(d / RAW, upd(-1, run_id="someone-else")), o0), "raw_other_request": (lambda d: edit_jsonl(d / RAW, upd(-1, final_sha="0" * 64)), o0), "raw_duplicate": (lambda d: edit_jsonl(d / RAW, lambda rs: rs + [rs[-1]]), o0),
        "raw_without_reservation": (lambda d: edit_jsonl(d / RAW, upd(-1, attempt_id="none:1")), o0), "raw_unreadable": (lambda d: open(d / RAW, "a").write('{"attempt_id": "cut'), o0), "raw_text_changed": (lambda d: edit_jsonl(d / RAW, raw_text), o0),
        "reference_other_request": (lambda d: edit_jsonl(d / R, upd(-1, final_sha="0" * 64)), o0), "reference_without_raw": (lambda d: edit_jsonl(d / RAW, lambda rs: rs[:-1]), o0),
        "state_other_run": (lambda d: shutil.copy(other / ST, d / ST), o0), "halt_other_run": (lambda d: (d / "halt.json").write_text(json.dumps({"reason": "cap_reached", "run_id": SM.FAKE + "other"}), encoding="utf-8"), o0),
        "identity_missing": (lambda d: (d / "identity.json").unlink(), o0), "conditions_missing": (lambda d: (d / "run_conditions.json").unlink(), o0)}

    def one(it):
        n, (f, o) = it
        d = fresh(f"pf_{n}")
        shutil.copytree(base, d)
        if f:
            f(d)
        t0 = tree(d)
        r = make(d, o).run()
        return n, {"halted": (r["halted"] or {}).get("reason"), "stage": r["stage"], "unchanged": tree(d) == t0, "started": bool(r["dialogues"]), "problem": (r.get("problems") or [None])[0]}
    out = dict(one(x) for x in cases.items())
    d = fresh("pf_ok")
    shutil.copytree(base, d)
    r = make(d, o0).run()
    s = SM.summarize(d)
    out["_resume_with_same_conditions"] = {"rc_first": rc, "stderr": err if rc != CC["after_response_saved"] else None, "halted": r["halted"], "recover": r["recover"], "dialogues": {k: v["reason"] for k, v in r["dialogues"].items()}, "one_to_one": one_to_one(s), "n_sent": s["n_sent"]}
    d = fresh("pf_foreign_copy")                                        # 別の実行の記録だけを新しい置き場へ写す
    for f in (J, R, RAW):
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(other / f, d / f)
    s = make(d, o0)
    t0 = tree(d)
    r = s.run()
    out["_foreign_records_in_new_dir"] = {"halted": (r["halted"] or {}).get("reason"), "stage": r["stage"], "unchanged": tree(d) == t0, "http": len(SM.rows(d / "final_bodies/http_log.jsonl"))}
    return out


class Late(SM.Sim24):
    """開始の照合に通った後（最初の対話の直前）に、記録を書き換える。"""

    def port(self):
        p = super().port()
        f = getattr(self, "in_http", None)
        if f:
            send = p.send

            def g(req):                                                 # 最初の送信の応答を受け取っている間に変わる
                r = send(req)
                if self.in_http:
                    self.in_http = None
                    f(self)
                return r
            p.send, self.at_late = g, {L: 3, R: 0, RAW: 0}
        return p

    def run_dialogue(self, d, m, T):
        f = getattr(self, "late", None)
        if f:
            self.late = None
            self.at_late = {k: len(SM.rows(self.dir / k)) for k in (L, R, RAW)}
            f(self)
        return super().run_dialogue(d, m, T)


def late_cases():
    """開始の照合の後に変わった記録を、再利用の前・台帳への同期の前に見つけるか。"""
    out = {}
    base = fresh("late_base")
    SM.child_run(__file__, base, {"plan": D1, "crash": {"point": "after_outcome", "role": "P", "nth": 7}})
    foreign = {"run_id": "someone-else", "attempt_id": "x:1", "status": "ok", "cost_usd": 0.5, "cost_reserved_usd": 0}

    def ap(s):
        s.gate.approval = dict(s.gate.approval, implementation_version="0" * 64)
    cs = {"reuse_ledger_foreign": (True, lambda s: edit_jsonl(s.dir / L, lambda rs: rs + [foreign])), "reuse_approval_replaced": (True, ap), "reuse_raw_changed": (True, lambda s: edit_jsonl(s.dir / RAW, upd(0, final_sha="0" * 64))),
          "presend_ledger_foreign": (False, lambda s: edit_jsonl(s.dir / L, lambda rs: rs + [foreign])), "presend_approval_replaced": (False, ap),
          "sync_ledger_foreign": (False, lambda s: edit_jsonl(s.dir / L, lambda rs: rs + [foreign])), "sync_approval_replaced": (False, ap)}
    for n, (resume, f) in cs.items():
        d = fresh(f"late_{n}")
        if resume:
            shutil.copytree(base, d)
        s = make(d, {"plan": D1}, cls=Late)
        s.in_http, s.late = (f, None) if n.startswith("sync") else (None, f)
        h0 = SM.summarize(d)["n_http"] if resume else 0
        r = s.run()
        j = SM.rows(d / J)
        vf = [x for x in j if x["status"] == "verification_failed"]
        mine = [x for x in SM.rows(d / L) if x.get("run_id") == s.run_id]
        out[n] = {"stage": r["stage"], "halted": (r["halted"] or {}).get("reason"), "where": [x.get("where") for x in vf], "new_http": SM.summarize(d)["n_http"] - h0, "replayed": sum(1 for x in j if x["status"] == "replayed"), "ledger_rows_added": len(SM.rows(d / L)) - s.at_late[L] - (1 if "foreign" in n else 0), "own_ledger_rows": len(mine),
                  "not_started": len(r["not_started"]), "raw_kept": len(SM.rows(d / RAW))}
        r2 = make(d, {"plan": D1}).run()
        out[n]["resume"] = {"halted": (r2["halted"] or {}).get("reason"), "new_http": SM.summarize(d)["n_http"] - h0 - out[n]["new_http"]}
    return out


# ------------------------------------------------------------------------------------ G3〜G6 内部例外
def fault_row(d, r, run_id):
    j, s = SM.rows(d / J), SM.summarize(d)
    fr = [x for x in j if x["status"] == "internal_fault"]
    i = next((k for k, x in enumerate(j) if x["status"] == "internal_fault"), len(j))
    normal = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in d.rglob("*") if p.is_file() and p.suffix in (".json", ".jsonl"))
    return {"halted": (r["halted"] or {}).get("reason"), "detail": (r["halted"] or {}).get("detail"), "n_fault_rows": len(fr), "stage": [x.get("stage") for x in fr], "error_type": [x.get("error_type") for x in fr], "sent_after_fault": sum(1 for x in j[i:] if x["status"] == "send_begin"),
            "attempts_of_the_call": sum(1 for x in j if x["status"] == "reserved" and fr and x["call_id"] == fr[0].get("call_id")), "dialogues": {k: v["reason"] for k, v in r["dialogues"].items()}, "not_started": r["not_started"], "one_to_one": one_to_one(s), "raw_eq_sent": s["n_raw"] == s["n_sent"] == s["n_responses_saved"],
            "all_settled": sum(1 for x in j if x["status"] == "settled") == s["n_sent"], "message_in_records": "秘密の文" in normal, "n_sent": s["n_sent"]}


def fault_pilot(stage):
    n, _ = FAULT_PILOT[stage]
    d = fresh("ft_" + stage.replace(":", "_"))
    s = make(d, {"plan": D1, "inject": {"stage": stage, "n": n}})
    out = fault_row(d, s.run(), s.run_id)
    out["scan_ok"] = s.saved_scan()["ok"]
    r2 = make(d, {"plan": D1}).run()                                    # 原因を除いた再開でも、停止は維持する
    out["resume"] = {"halted": (r2["halted"] or {}).get("reason"), "new_http": SM.summarize(d)["n_http"] - out["n_sent"], "started": list(r2["dialogues"])}
    return out


CON = {"unit": "connect", "plan": DCON, "run_id": SM.FAKE + "connect"}


def connect_out(name, o):
    d = fresh(name)
    s = make(d, dict(CON, **o))
    r = s.run()
    c, q = SM.check_connect(s), SM.recheck_connect(s, s.gate.approval)
    return {"halted": (r["halted"] or {}).get("reason"), "terminated": (c or {}).get("terminated"), "passed": (c or {}).get("passed"), "failed_checks": [k for k, v in ((c or {}).get("checks") or {}).items() if not v], "recheck_passed": q["passed"], "recheck_failed": [k for k, v in q["checks"].items() if not v], "n_sent": SM.summarize(d)["n_sent"],
            "one_to_one": one_to_one(SM.summarize(d)), "fh_class": ((c or {}).get("proposal") or {}).get("class")}


def fault_connect(stage):
    return connect_out("fc_" + stage.replace(":", "_"), {"inject": {"stage": stage, "n": FAULT_CONNECT[stage]}})


def connect_cases():
    """接続確認の正常・通常の無効な提案・本人役の無発話・形式不正の再試行・課金不明・処理区分。"""
    out = {"normal": connect_out("fc_ok", {}), "fh_invalid_proposal": connect_out("fc_inv", {"fh": {"1": "invalid"}}), "retry_not_json": connect_out("fc_retry", {"faults": [F_("I", 1, "not_json")]}), "malformed_twice": connect_out("fc_twice", {"faults": [F_("I", 1, "not_json"), F_("I", 2, "length")]}),
           "billing_unknown_one": connect_out("fc_unknown", {"faults": [F_("I", 1, "timeout")]}), "tier_priority": connect_out("fc_tier", {"faults": [F_("FH", 1, "tier_priority")]}), "silent": connect_out("fc_silent", {"script": "silent_from_start"})}
    return out


def kinds_cases():
    """形式不正・通常の無効な提案・内部例外の区別と、v23 の処理での再現。"""
    out = {}
    for k in ("not_json", "length", "empty"):
        d = fresh(f"kd_{k}")
        r = make(d, {"plan": D1, "faults": [F_("P", 3, k)]}).run()
        j = SM.rows(d / J)
        c = next(x["call_id"] for x in j if x["status"] in ("invalid_output", "no_output"))
        out[k] = {"halted": r["halted"], "attempts": sum(1 for x in j if x["status"] == "reserved" and x["call_id"] == c), "dialogues": {q: v["reason"] for q, v in r["dialogues"].items()}, "internal_fault": SM.summarize(d)["n_internal_fault"], "one_to_one": one_to_one(SM.summarize(d))}
    d = fresh("kd_invalid_proposal")
    r = make(d, {"plan": [[D, ["FH"]]], "script": "max", "max_proposals": 3, "fh": {"1": "invalid"}}).run()
    j, st = SM.rows(d / J), SM.state_of(d, D, "FH")
    out["invalid_proposal"] = {"halted": r["halted"], "classes": [a["class"] for a in st["attempt_log"]], "fh_attempts": [sum(1 for x in j if x["status"] == "reserved" and x["call_id"] == c) for c in dict.fromkeys(x["call_id"] for x in j if x["status"] == "reserved" and x["role"] == "FH")]}
    # v23: 検証関数の例外
    S23, n = SM.S23, {"n": 0}

    class Old(S23.Sim23):
        def cfg(self, d_, m, support=None):
            c = super().cfg(d_, m, support)
            f = c["validators"]["FH"]

            def g(*a, **k):
                n["n"] += 1
                if n["n"] == 2:
                    raise RuntimeError("synthetic")
                return f(*a, **k)
            c["validators"] = dict(c["validators"], FH=g)
            return c
    d = fresh("kd_old")
    r = Old(d, {"plan": D1}, FX.SCRIPTS["early"], FX.TEXTMAP).run()
    j = SM.rows(d / J)
    bad = [x for x in j if x["status"] == "invalid_output"]
    out["v23_reproduced"] = {"halted": (r["halted"] or {}).get("reason"), "error": [str(x.get("error"))[:60] for x in bad], "attempts_of_the_call": sum(1 for x in j if x["status"] == "reserved" and bad and x["call_id"] == bad[0]["call_id"]), "dialogues": {q: v["reason"] for q, v in r["dialogues"].items()}}
    return out


# ------------------------------------------------------------------------------------ G7・G8
def tier_cases():
    out = {}
    for k in ("tier_missing", "tier_priority"):
        d = fresh(f"tier_{k}")
        r = make(d, {"plan": D1, "faults": [F_("P", 3, k)]}).run()
        s, j = SM.summarize(d), SM.rows(d / J)
        h = [x for x in j if x["status"] == "billing_unknown"]
        res = {(x["call_id"], x["attempt"]): x for x in j if x["status"] == "reserved"}
        r2 = make(d, {"plan": D1}).run()
        out[k] = {"halted": (r["halted"] or {}).get("reason"), "why": [x["why"] for x in h], "held_ratio": [round(x["held_usd"] / res[(x["call_id"], x["attempt"])]["reserved_usd"], 3) for x in h], "raw_kept": s["n_raw"] == s["n_sent"], "one_to_one": one_to_one(s), "not_started": len(r["not_started"]), "last_sent": j[-1]["status"] != "send_begin",
                  "resume_halted": (r2["halted"] or {}).get("reason"), "resume_http": SM.summarize(d)["n_http"] - s["n_http"]}
    d = fresh("tier_image")
    s = make(d, {"plan": D1})
    f0 = SM.SD24.IMAGE_PATCHES24
    try:
        SM.SD24.IMAGE_PATCHES24 = f0 - 1                                  # 実際の図が、根拠より 1 区画大きい場合に当たる
        r = s.run()
    finally:
        SM.SD24.IMAGE_PATCHES24 = f0
    out["image_over"] = {"halted": (r["halted"] or {}).get("reason"), "n_http": SM.summarize(d)["n_http"], "detail": str((r["halted"] or {}).get("detail"))[:80]}
    d = fresh("tier_not_requested")                                      # 設定に処理区分がない: 承認の設定と違うので実の照合に通らない（port の対照）。要求にも入らない
    s = make(d, {"plan": D1, "model_over": {"P": {"service_tier": None}}})
    out["not_requested_real_check"] = CT._real_limits(s.design)
    return out


def usage_cases():
    out = {}
    for k in USAGE + ("bound_exceeded_no_completion", "completion_over"):
        d = fresh(f"usage_{k}")
        r = make(d, {"plan": D1, "faults": [F_("P", 3, k)]}).run()
        j = SM.rows(d / J)
        res = {f"{x['call_id']}:{x['attempt']}": x for x in j if x["status"] == "reserved"}
        held = [x for x in j if x["status"] == "billing_unknown"]
        out[k] = {"held": [x["why"] for x in held], "held_ge_reserved": all(x["held_usd"] >= res[f"{x['call_id']}:{x['attempt']}"]["reserved_usd"] - 1e-12 for x in held), "halted": (r["halted"] or {}).get("reason"), "n_settled_over": sum(1 for x in j if x["status"] == "settled" and x.get("bound_exceeded")), "accounts_ok": one_to_one(SM.summarize(d))}
    return out


def http_cases():
    out = {}
    for k in NET:
        d = fresh(f"http_{k}")
        s = make(d, {"plan": D1, "port": "loopback", "faults": [F_("P", 3, k)], "timeout": 1.0, "delay": 2.0})
        r = s.run()
        z, j = SM.summarize(d), SM.rows(d / J)
        held = [x for x in j if x["status"] == "billing_unknown"]
        txt = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in d.rglob("*") if p.is_file() and p.suffix in (".json", ".jsonl"))
        out[k] = {"held": [x["why"] for x in held], "halted": (r["halted"] or {}).get("reason"), "dialogues": {q: v["reason"] for q, v in r["dialogues"].items()}, "received": len(s.loop.seen), "n_sent": z["n_sent"], "one_to_one": one_to_one(z),
                  "resent": sum(1 for x in j if x["status"] == "reserved" and held and x["call_id"] == held[0]["call_id"]), "bodies_match": sorted(x["sha"] for x in s.loop.seen) == sorted(x["final_sha"] for x in j if x["status"] == "reserved"), "message_or_auth_saved": "synthetic message" in txt or "Bearer" in txt}
    d = fresh("http_two_unknown")
    r = make(d, {"plan": TWO, "faults": [F_("P", 3, "timeout"), F_("P", 5, "http_429")]}).run()
    out["_two_unknown"] = {"halted": (r["halted"] or {}).get("reason"), "not_started": len(r["not_started"]), "held": sum(1 for x in SM.rows(d / J) if x["status"] == "billing_unknown"), "one_to_one": one_to_one(SM.summarize(d))}
    return out


# ------------------------------------------------------------------------------------ G10 実の送信口
def port_controls():
    out, env0 = {}, {k: os.environ.get(k) for k in ("PLAZA_API_DISABLED", "PLAZA_STEP2_REAL_API")}
    rid = CT.REAL_RUN_PREFIX24 + "test-only"
    from plaza_backend.consensus_w22 import transport22 as T22

    def refused(f):
        try:
            f()
            return None
        except T22.NotConnected22 as e:
            return str(e)[:200]
    ok = lambda: []  # noqa: E731
    try:
        out["default"] = refused(lambda: RP.RealPort24("real", rid, check=ok))
        os.environ["PLAZA_STEP2_REAL_API"] = rid
        out["disabled_flag"] = refused(lambda: RP.RealPort24("real", rid, check=ok))
        os.environ.pop("PLAZA_API_DISABLED")
        os.environ["PLAZA_STEP2_REAL_API"] = rid + "x"
        out["other_run_id"] = refused(lambda: RP.RealPort24("real", rid, check=ok))
        os.environ["PLAZA_STEP2_REAL_API"] = rid
        out["no_check"] = refused(lambda: RP.RealPort24("real", rid))
        out["approval_problem"] = refused(lambda: RP.RealPort24("real", rid, check=lambda: ["approval record missing"]))
    finally:
        for k, v in env0.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
    out["loopback_other_host"] = refused(lambda: RP.RealPort24("loopback", rid, endpoint="http://example.invalid:80/v1"))
    out["unknown_mode"] = refused(lambda: RP.RealPort24("auto", rid))
    d = fresh("port_gate")
    s = make(d, {"plan": D1})
    out["fake_gate_on_real_ledger"] = refused(lambda: CT.Gate24(s.design, s.gate.approval, s.run_id, SM.REAL_LEDGER, SM.REAL_LEDGER, "fake"))
    out["real_gate_on_other_ledger"] = refused(lambda: CT.Gate24(s.design, s.gate.approval, s.run_id, s.gate.ledger_path, SM.REAL_LEDGER, "real"))
    led = s.gate.ledger_path                                             # 実の承認の照合の関数（人工の台帳と、保存しない試験用の記録だけ）

    def probs(unit="connect", caps=None, over=None, model=None, rid2=rid):
        cond = copy.deepcopy(s.cond)
        cond["identity"] = dict(cond["identity"], run_id=rid2, unit=unit)
        for r, ch in (model or {}).items():
            cond["model_cfg"][r].update(ch)
        dz = T22.design22(unit, rid2, cond, caps or SM.caps24(unit), "A")
        a = SM.approval_record24(dz, led, 3, mock=False, approved_by="TEST ONLY", quote="TEST ONLY（照合の関数の対照。保存しない）")
        for k, v in (over or {}).items():
            a[k] = dict(a[k], **v) if isinstance(v, dict) else v
        return CT.approval_problems24(a, rid2, dz, led, set(), "real")[0]
    old = {"request_path": OLD_REQ, "request_sha256": CT.file_sha24(M.ROOT / OLD_REQ)}
    out["real_check"] = {"complete_record": probs(), "mock_record": probs(over={"mock": True}), "cap_over_unit": probs(caps=SM.caps24("connect", approved_usd=1.01)), "attempts_over_unit": probs(caps=SM.caps24("connect", max_attempts=7)), "calls_over_unit": probs(caps=SM.caps24("connect", logical_calls={"P": 2, "I": 1, "FH": 1})),
                         "pilot_over_unit": probs(unit="pilot", caps=SM.caps24("pilot", approved_usd=13.98)), "unknown_unit": probs(unit="main", caps=SM.caps24("connect")), "other_model": probs(model={"P": {"model": "other-model"}}), "other_effort": probs(model={"I": {"reasoning_effort": "medium"}}), "other_output_cap": probs(model={"FH": {"max_completion_tokens": 3000}}),
                         "other_tier": probs(model={"P": {"service_tier": "auto"}}), "fake_run_id": probs(rid2=SM.FAKE + "x"), "v23_run_id": probs(rid2="nd23-connect-20261222a"), "old_request": probs(over={"basis": old}), "no_amendment": probs(over={"basis": {"amendment_path": None}}), "baseline_differs": probs(over={"ledger_at_approval_usd": 9.0}), "no_record": CT.approval_problems24(None, rid, s.design, led, set(), "real")[0]}
    out["env_file_loaded"] = llm_client._ENV_LOADED
    return out


# ------------------------------------------------------------------------------------ G11 走査
def scan_cases():
    out = {}
    d = fresh("sc_quote")
    s = make(d, {"plan": D1, "script": "max", "say": "repeat_quote", "max_proposals": 3})
    r = s.run()
    q = s.saved_scan()
    out["repeat_quote"] = {"halted": r["halted"], "ok": q["ok"], "n_explained": q["n_explained"], "n_files": q["n_files"], "n_restricted": q["n_restricted_files"], "history": all(json.loads(x)["ok"] for x in open(d / "saved_scan_history.jsonl", encoding="utf-8"))}
    d2 = fresh("sc_before_owner")
    r2 = make(d2, {"plan": D1, "script": "max", "say": "before_owner", "max_proposals": 3}).run()
    z = [x for x in SM.rows(d2 / "final_bodies/final_log.jsonl") if not x["scan"]["ok"]]
    out["before_owner"] = {"halted": (r2["halted"] or {}).get("reason"), "not_started": len(r2["not_started"]), "stopped_sent": sum(1 for x in z if x["final_sha"] in {h["sha"] for h in SM.rows(d2 / "final_bodies/http_log.jsonl")})}
    raw = SM.rows(d / RAW)
    p1 = next(x for x in raw if x["role"] == "P")
    _, figs = S22.specs_figs()
    figp = next(iter(figs.values()))
    add = lambda name, text: (lambda e: (e / name).write_text(text, encoding="utf-8"))  # noqa: E731

    def note(e):                                                        # 公開で述べた文でも、発話の欄の外
        p = e / f"states/{D}_B_state.json"
        x = V.load(p)
        x["proposals"][0]["note"] = FX.private_sentence(1, 0)
        p.write_text(json.dumps(x, ensure_ascii=False), encoding="utf-8")

    def public_part(e):
        def f(rs):
            k = next(i for i, x in enumerate(rs) if x["status"] == "ok" and x["role"] == "P" and (x["response"] or {}).get("utterance"))
            rs[k]["response"]["utterance"] += "。追記"
            return rs
        edit_jsonl(e / J, f)

    def residual(e):                                                    # 本人役の応答の公開でない欄の文が、通常の領域にある
        def f(rs):
            o = json.loads(rs[k0]["response"]["text"])
            o["memo_for_control"] = "この欄は公開しない試験用の文です"
            rs[k0]["response"]["text"] = json.dumps(o, ensure_ascii=False)
            return rs
        k0 = next(i for i, x in enumerate(SM.rows(e / RAW)) if x["role"] == "P")
        edit_jsonl(e / RAW, f)
        (e / "leftover.json").write_text(json.dumps({"x": "この欄は公開しない試験用の文です"}, ensure_ascii=False), encoding="utf-8")

    def rejected(e):                                                    # 不採用の応答の文が、通常の領域にある
        row = dict(copy.deepcopy(p1), attempt_id="rejected:1", response=dict(p1["response"], text="{\"utterance\": \"途中で切れた応答の試験用の文"))
        edit_jsonl(e / RAW, lambda rs: rs + [row])
        (e / "leftover.json").write_text(json.dumps({"x": row["response"]["text"]}, ensure_ascii=False), encoding="utf-8")

    def rejected_cut(e):                                                # 途中で切れた不採用の応答（採用された応答と違う文）の断片が、通常の領域にある
        t = "{\"utterance\": \"切れた応答だけにある試験用の文を続けて"
        edit_jsonl(e / RAW, lambda rs: rs + [dict(copy.deepcopy(p1), attempt_id="rejected:2", response=dict(p1["response"], text=t, finish_reason="length"))])
        (e / "leftover.jsonl").write_text(json.dumps({"response": t}, ensure_ascii=False) + "\n", encoding="utf-8")

    def figure(e):
        (e / "copy.png").write_bytes((M.ROOT / figp["path"]).read_bytes())                 # 図の置き場はリポジトリの先頭からの相対パス
    ctl = {"private_sentence_elsewhere": add("memo.json", json.dumps({"dialogue": D, "method": "B", "x": FX.private_sentence(3, 0)}, ensure_ascii=False)), "public_sentence_outside_utterance": note, "eval_marker": add("memo.json", json.dumps({"x": "EV" + "24-01"})),
           "auth_header": add("memo.json", json.dumps({"x": "Bea" + "rer abcdefghijklmnop"})), "key_shape": add("memo.jsonl", json.dumps({"x": "s" + "k-" + "a" * 24}) + "\n"), "unreadable": add("broken.json", "{"), "unreadable_xz": lambda e: (e / "x.json.xz").write_bytes(b"not xz"),
           "public_part_changed": public_part, "private_field_left": residual, "rejected_text_left": rejected, "rejected_cut_text_left": rejected_cut, "private_sentence_in_markdown": add("memo.md", "- " + FX.private_sentence(3, 0) + "\n"), "own_figure_copied": figure}
    det = {}
    for n, f in ctl.items():
        e = fresh(f"scx_{n}")
        shutil.copytree(d, e)
        f(e)
        s.dir = e
        try:
            q = s.saved_scan()
            det[n] = {"ok": q["ok"], "hit": [k for k in ("n_unexplained", "eval_mark_hits", "auth_hits", "unreadable", "raw_text_in_normal", "public_part_problems", "private_figures_in_normal") if q[k]]}
        except json.JSONDecodeError as ex:
            det[n] = {"ok": None, "hit": [type(ex).__name__]}
    out["controls"] = det
    return out


# ------------------------------------------------------------------------------------ 中断の組
def crash_jobs(ex):
    h = {f"over_{p}": ex.submit(crash_then, f"over_{p}", {"plan": TWO, "faults": OVER, "crash": {"point": p, "role": "I", "nth": 10}}, None, CC[p]) for p in CRASH_OVER}
    h["cap"] = ex.submit(crash_then, "stop_cap", {"plan": TWO, "max_attempts": 12, "crash": {"point": "after_stop_row_before_halt"}}, {"plan": TWO, "max_attempts": 12}, 29)
    h["boundary"] = ex.submit(crash_then, "stop_boundary", {"plan": TWO, "mix": True, "crash": {"point": "after_stop_row_before_halt"}}, {"plan": TWO}, 29)
    for st in ("validator:FH", "fh_apply"):
        h[f"fault_{st}"] = ex.submit(crash_then, "stop_fault_" + st.replace(":", "_"), {"plan": D1, "inject": {"stage": st, "n": 2}, "crash": {"point": "after_fault_row_before_halt"}}, {"plan": D1}, 31)
    ref = {"plan": D1}
    pts = {"after_reserve": ("P", 5), "after_send_begin": ("P", 5), "after_http_before_save": ("I", 9), "after_raw_before_reference": ("P", 6), "after_response_saved": ("FH", 3), "after_settle_before_ledger": ("P", 5), "after_ledger_before_outcome": ("I", 9), "after_outcome": ("P", 6)}
    c = {p: ex.submit(crash_then, f"combo_{p}", dict(ref, crash={"point": p, "role": r, "nth": n}), ref, CC[p]) for p, (r, n) in pts.items()}
    c["invalid_then_crash"] = ex.submit(crash_then, "combo_invalid", dict(ref, faults=[F_("I", 1, "not_json"), F_("I", 2, "length")], crash={"point": "after_outcome", "role": "I", "nth": 9}), dict(ref, faults=[F_("I", 1, "length")]), CC["after_outcome"])
    c["unknown_across_resume"] = ex.submit(crash_then, "combo_unknown", {"plan": TWO, "faults": [F_("P", 3, "usage_missing")], "crash": {"point": "after_send_begin", "role": "P", "nth": 7}}, {"plan": TWO}, CC["after_send_begin"])
    c["budget_then_crash"] = ex.submit(crash_then, "combo_budget", {"plan": TWO, "approved_usd": 0.45, "crash": {"point": "after_settle_before_ledger", "nth": 9}}, {"plan": TWO, "approved_usd": 0.45}, CC["after_settle_before_ledger"])
    return h, c


PARTS = {"preflight": preflight_cases, "late": late_cases, "connect": connect_cases, "kinds": kinds_cases, "tier": tier_cases, "usage": usage_cases, "http": http_cases, "port": port_controls, "scan": scan_cases,
         "fault_pilot_a": lambda: {k: fault_pilot(k) for k in list(FAULT_PILOT)[:4]}, "fault_pilot_b": lambda: {k: fault_pilot(k) for k in list(FAULT_PILOT)[4:]}, "fault_connect": lambda: {k: fault_connect(k) for k in FAULT_CONNECT}}


def part_main(name):
    (TMPS / f"part_{name}.json").write_text(json.dumps(PARTS[name](), ensure_ascii=False, default=str), encoding="utf-8")


def run_part(name):
    p = subprocess.run([sys.executable, __file__, "part", name], cwd=str(HERE.parent), env=dict(os.environ, PLAZA_API_DISABLED="1"), capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if p.returncode:
        raise RuntimeError(f"part {name}: " + (p.stderr or "")[-900:])
    return json.loads((TMPS / f"part_{name}.json").read_text(encoding="utf-8"))


def judge(out):
    """結果から、事前に固定した項目の合否を計算する。"""
    c, crit = COND["criteria"], {}
    pf, lt = out["preflight"], out["late"]
    cs, ok = {k: v for k, v in pf.items() if not k.startswith("_")}, pf["_resume_with_same_conditions"]
    crit[c[0]] = len(cs) >= 40 and all(v["stage"] == "preflight" and v["unchanged"] and not v["started"] and v["halted"] in ("approval_stop", "condition_mismatch", "ledger_mismatch", "cap_reached") for v in cs.values()) and ok["halted"] is None and set(ok["dialogues"].values()) == {"all_explicit_accept"} and ok["one_to_one"] \
        and pf["_foreign_records_in_new_dir"] == {"halted": "condition_mismatch", "stage": "preflight", "unchanged": True, "http": 0}
    crit[c[1]] = all(v["stage"] == "run" and v["halted"] in ("approval_stop", "condition_mismatch", "ledger_mismatch") and v["ledger_rows_added"] == 0 and v["replayed"] == 0 and v["resume"]["new_http"] == 0 and v["resume"]["halted"] for v in lt.values()) \
        and all(lt[k]["where"] == ["reuse_saved_response"] and lt[k]["new_http"] == 0 for k in lt if k.startswith("reuse")) and all(lt[k]["new_http"] == 0 for k in lt if k.startswith("presend")) and all(lt[k]["where"] == ["ledger_sync"] and lt[k]["raw_kept"] == lt[k]["new_http"] == 1 for k in lt if k.startswith("sync"))
    fp, fc, cn = dict(out["fault_pilot_a"], **out["fault_pilot_b"]), out["fault_connect"], out["connect"]
    crit[c[2]] = set(fp) == set(FAULT_PILOT) and all(v["halted"] == FT.REASON24 and v["n_fault_rows"] == 1 and v["sent_after_fault"] == 0 and v["attempts_of_the_call"] <= 1 and v["one_to_one"] and v["raw_eq_sent"] and v["all_settled"] and not v["message_in_records"] and v["scan_ok"]
                                                     and v["not_started"] == ([f"{D}|B"] if FAULT_PILOT[k][1] == "FH" else []) and v["resume"] == {"halted": FT.REASON24, "new_http": 0, "started": []} for k, v in fp.items())
    crit[c[3]] = set(fc) == set(FAULT_CONNECT) and all(v["halted"] == FT.REASON24 and not v["passed"] and not v["recheck_passed"] for v in fc.values()) and cn["normal"]["passed"] and cn["normal"]["recheck_passed"] and cn["fh_invalid_proposal"]["passed"] and cn["fh_invalid_proposal"]["fh_class"] not in ("proposed", None) \
        and cn["retry_not_json"]["passed"] and cn["retry_not_json"]["n_sent"] == 4 and all(not cn[k]["passed"] and not cn[k]["recheck_passed"] for k in ("malformed_twice", "billing_unknown_one", "tier_priority", "silent")) and cn["silent"]["n_sent"] == 1
    kd = out["kinds"]
    crit[c[4]] = all(kd[k]["halted"] is None and kd[k]["attempts"] == 2 and kd[k]["internal_fault"] == 0 and kd[k]["one_to_one"] for k in ("not_json", "length", "empty")) and kd["invalid_proposal"]["halted"] is None and kd["invalid_proposal"]["classes"][0] not in ("proposed",) and "proposed" in kd["invalid_proposal"]["classes"][1:] \
        and set(kd["invalid_proposal"]["fh_attempts"]) == {1} and kd["v23_reproduced"]["halted"] is None and kd["v23_reproduced"]["attempts_of_the_call"] == 2
    h = out["halt"]
    sv, lost = [h[f"over_{p}"] for p in CRASH_OVER if p != "after_http_before_save"], h["over_after_http_before_save"]
    crit[c[5]] = all(h[f"over_{p}"]["rc"] == CC[p] for p in CRASH_OVER) and all(x["new_http"] == 0 and x["halted"] == "bound_exceeded" and x["not_started"] == 4 and one_to_one(x["accounts"]) for x in sv) and lost["held"] == ["send_begun_without_saved_response"] and one_to_one(lost["accounts"]) \
        and h["cap"]["rc"] == h["boundary"]["rc"] == 29 and h["cap"]["halted"] == "cap_reached" and h["boundary"]["halted"] in ("boundary_stop", "condition_mismatch") and h["cap"]["new_http"] == h["boundary"]["new_http"] == 0 \
        and all(h[k]["rc"] == 31 and h[k]["halted"] == FT.REASON24 and h[k]["new_http"] == 0 and one_to_one(h[k]["accounts"]) for k in ("fault_validator:FH", "fault_fh_apply"))
    ti = out["tier"]
    crit[c[6]] = all(ti[k]["halted"] == ti[k]["resume_halted"] == "transport_auth_config" and len(ti[k]["held_ratio"]) == 1 and ti[k]["held_ratio"][0] >= 3.0 - 1e-6 and ti[k]["raw_kept"] and ti[k]["one_to_one"] and ti[k]["resume_http"] == 0 and ti[k]["not_started"] == 1 for k in ("tier_missing", "tier_priority")) \
        and ti["image_over"]["halted"] == "budget_cap_reached" and ti["image_over"]["n_http"] == 0 and bool(ti["not_requested_real_check"])
    us, ht, cb = out["usage"], out["http"], out["combinations"]
    inv, uk, two = out["budget_invariant"], cb["unknown_across_resume"], ht["_two_unknown"]
    crit[c[7]] = all(len(us[k]["held"]) == 1 and us[k]["held_ge_reserved"] and us[k]["halted"] is None and us[k]["accounts_ok"] for k in USAGE) and us["bound_exceeded_no_completion"]["halted"] == us["completion_over"]["halted"] == "bound_exceeded" and us["completion_over"]["n_settled_over"] == 1 \
        and all(v["held"] == [NET[k]] and v["received"] == v["n_sent"] and v["resent"] == 1 and v["one_to_one"] and v["bodies_match"] and not v["message_or_auth_saved"] and v["halted"] == ("transport_auth_config" if k in ("http_400", "redirect") else None) for k, v in ht.items() if not k.startswith("_")) \
        and two["halted"] == "billing_unknown_limit" and two["held"] == 2 and two["not_started"] == 2 and two["one_to_one"] and uk["halted"] == "billing_unknown_limit" and uk["new_http"] == 0 and len(uk["held"]) == 2 and cb["budget_then_crash"]["halted"] == "budget_cap_reached" and inv["ok"] and inv["settled_and_held"] <= 0.45 + 1e-9
    keys = lambda x: {m: [p.get("state_key") for p in (SM.state_of(x, D, m) or {"proposals": []})["proposals"]] for m in ("FH", "B")}  # noqa: E731
    kr = keys(TMPS / "combo_ref")
    same = lambda n: cb[n]["halted"] is None and {k: v["reason"] for k, v in cb[n]["dialogues"].items()} == cb["_reference"]["dialogues"] and keys(TMPS / f"combo_{n}") == kr and cb[n]["accounts"]["n_sent"] == cb["_reference"]["n_sent"]  # noqa: E731
    held = lambda n: cb[n]["held"] == ["send_begun_without_saved_response"] and sum(1 for v in cb[n]["dialogues"].values() if str(v["reason"]).startswith("billing_unknown")) == 1  # noqa: E731
    pts = [k for k in cb if k.startswith("after_")]
    out["crash_points"] = {p: "same_as_uninterrupted" if same(p) else "held_not_resent" if held(p) else "NG" for p in pts}
    iv = cb["invalid_then_crash"]
    crit[c[8]] = len(pts) == 8 and all(v == ("held_not_resent" if p in ("after_send_begin", "after_http_before_save") else "same_as_uninterrupted") for p, v in out["crash_points"].items()) and iv["dialogues"][f"{D}|B"]["reason"] == "technical_failure" and iv["new_http"] == 1 \
        and all(one_to_one(v["accounts"], int(v["rc"] == CC["after_send_begin"])) and v["ref_duplicates"] == 0 and v["accounts"]["n_raw"] == v["accounts"]["n_responses_saved"] for k, v in cb.items() if k != "_reference") and (cb["after_raw_before_reference"]["recover"] or {}).get("reference_rows_added") == 1
    po, rc = out["port"], out["port"]["real_check"]
    crit[c[9]] = all(po[k] for k in ("default", "disabled_flag", "other_run_id", "no_check", "approval_problem", "loopback_other_host", "unknown_mode", "fake_gate_on_real_ledger", "real_gate_on_other_ledger")) and rc["complete_record"] == [] and all(v for k, v in rc.items() if k != "complete_record") and po["env_file_loaded"] is False and out["real_ledger_same"]
    sc = out["scan"]
    crit[c[10]] = sc["repeat_quote"]["halted"] is None and sc["repeat_quote"]["ok"] and sc["repeat_quote"]["n_explained"] > 0 and sc["repeat_quote"]["history"] and sc["before_owner"]["halted"] == "boundary_stop" and sc["before_owner"]["stopped_sent"] == 0 and all(v["ok"] is not True for v in sc["controls"].values()) and out["clean_dirs"]["n"] > 20 and not out["clean_dirs"]["not_ok"]
    return crit


def clean_scan():
    """通常の実行の置き場（混入の対照を除く）を、全て走査する。"""
    names = [p.name for p in sorted(TMPS.iterdir()) if p.is_dir() and p.name.startswith(("combo_", "over_", "ft_", "fc_", "tier_", "usage_", "http_", "kd_")) and p.name not in ("kd_old", "tier_not_requested")]

    def one(n):
        ids = json.loads((TMPS / n / "identity.json").read_text(encoding="utf-8")) if (TMPS / n / "identity.json").exists() else {}
        plan = DCON if n.startswith("fc_") else TWO if (TMPS / n / f"states/{TWO[1][0]}_FH_state.json").exists() else D1
        s = make(TMPS / n, dict(CON) if n.startswith("fc_") else {"plan": plan})
        s.run_id = ids.get("run_id", s.run_id)
        q = s.saved_scan()
        return n, q["ok"], {k: q[k] for k in q if q[k] and k not in ("version", "ok", "n_files", "n_restricted_files", "n_explained")}
    rs = [one(n) for n in names]
    return {"n": len(rs), "not_ok": [(n, x) for n, ok, x in rs if not ok]}


def run_all():
    out, t0 = {}, time.time()
    if TMPS.exists():
        shutil.rmtree(TMPS)
    TMPS.mkdir(parents=True)
    led0 = V.file_sha(SM.REAL_LEDGER)
    with ThreadPoolExecutor(3) as ex, ThreadPoolExecutor(6) as ep:
        pj = {k: ep.submit(run_part, k) for k in PARTS}
        hj, cj = crash_jobs(ex)
        out["halt"], out["combinations"] = {k: v.result() for k, v in hj.items()}, {k: v.result() for k, v in cj.items()}
        out.update({k: v.result() for k, v in pj.items()})
    d = fresh("combo_ref")
    r = make(d, {"plan": D1}).run()
    out["combinations"]["_reference"] = {"dialogues": {k: v["reason"] for k, v in r["dialogues"].items()}, "n_sent": SM.summarize(d)["n_sent"]}
    out["budget_invariant"] = EX.invariant(SM.rows(TMPS / "combo_budget/ledgers/journal.jsonl"), "A", 0.45)
    out["clean_dirs"] = clean_scan()
    out["real_ledger_same"] = V.file_sha(SM.REAL_LEDGER) == led0 == V.load(M.PROT / "start_state_pw_v24.json")["ledger"]["sha256"]
    out["sec"] = round(time.time() - t0, 1)
    return out


def cmd_safety(a):
    M.conditions("V24-3_safety", COND)
    with M.Unit("V24-3_safety", files=FILES_S, impl_files=IMPL_S, implemented="control24・transport24・campaign24・send24・realport24・faults24・runner24・connect24・savedscan24") as u:
        out = run_all()
        u.criteria = crit = judge(out)
        u.save("v3/v3_safety.json", M.head("V24-3_safety", "send_safety_and_boundary", FILES_S, criteria=crit, **out))
        u.findings = [f"照合の不一致 {sum(1 for k in out['preflight'] if not k.startswith('_'))} 種で書込み 0", f"内部例外 {len(FAULT_PILOT)}＋{len(FAULT_CONNECT)} 段階で停止・送り直しなし", f"中断の再開 {out['crash_points']}"]
        u.unverified = ["実サービスの失敗の形・課金の扱い・処理区分の実際の値", "言い換えによる意味の漏れ"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("crash_points", "budget_invariant", "clean_dirs", "sec")}, ensure_ascii=False, default=str)[:3000])


COMMANDS = {"safety": cmd_safety}
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "child":
    child_main(sys.argv[2:])
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "part":
    part_main(sys.argv[2])
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "dev":                   # 開発時の試行（条件を書く前）。保存先は一時領域だけ
    o_ = run_all()
    (TMPS / "dev_all.json").write_text(json.dumps(o_, ensure_ascii=False, default=str), encoding="utf-8")
    for k_, v_ in judge(o_).items():
        print(v_, k_[:60])
    print(json.dumps({k: o_[k] for k in ("crash_points", "clean_dirs", "sec")}, ensure_ascii=False)[:1500])
