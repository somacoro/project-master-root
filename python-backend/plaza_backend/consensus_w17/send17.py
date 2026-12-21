"""送信・精算・停止・再開（pw-send-v17、開発版・未採用）。consensus_w16.send16 の Runner16 を継承した差分（send16 は変えない）。

v16 からの変更（V17-4。v16 結果書 §9.5 の指摘）:
  1. 精算の保存（budget.json）と試行の記録（journal の settled）の間の中断: v16 の再開は、予算では精算済み・試行の記録では未精算の試行を見落とし、
     その呼び出しに 2 回目の試行を送りえた。再開の最初に、予算の精算の記録から試行の記録（settled・released_not_sent・billing_unknown）を復元し、
     保存した応答があればそこから出力を作る（送り直さない）。認証・設定の不備の行が台帳にあれば停止も復元する
  2. 実送信の承認の照合（approval_problems17）: 承認の時点の台帳（行数・額・承認時点までの行のハッシュ）を、今の台帳の先頭の行と照合し、
     それより後の行は同じ run（実行 ID）の試行に帰属する正当な追記（予算の試行 ID と 1 対 1、重複なし）だけを許す。説明できない追記・変更・重複・欠けは止める。
     v16 は今の台帳の総額・行数を承認の起点とそのまま比べたので、自分の run の追記の後の再開が必ず止まった
  3. 送信の前ごとに（実送信の時）台帳の帰属の照合をやり直し、合わなければ送信の前に止める（停止は保存し、再起動で解除しない）
  4. 入口と本体は同じ照合（approval_problems17）と同じ実効の上限（effective_caps17）を使い、本体は入口から渡された照合の結果と自分の結果が一致することを確かめる
  5. REAL_ENABLED17=True: 実送信の可否は、承認記録・実行の許可（PLAZA_STEP2_REAL_API が実行 ID と一致）・PLAZA_API_DISABLED が未設定・照合の問題なし、の全てで決まる
     （v16 は REAL_ENABLED16=False で必ず止めていた。承認記録を作るまで、実送信は承認の照合で止まる）
"""
import copy
import hashlib
import json
import os
import time
from pathlib import Path

from ..consensus_pub import llm_io as IO
from ..consensus_w16 import send16 as S16

SEND17_VERSION = "pw-send-v17"
PHASE = S16.PHASE
ROLE = S16.ROLE
STAGE = S16.STAGE
REAL_RUN_PREFIX = S16.REAL_RUN_PREFIX
MAX_ATTEMPTS_PER_CALL = S16.MAX_ATTEMPTS_PER_CALL
MAX_BILLING_UNKNOWN = S16.MAX_BILLING_UNKNOWN
NOT_SENT_KINDS = S16.NOT_SENT_KINDS
REAL_ENABLED17 = True
APPROVAL_KEYS17 = S16.APPROVAL_KEYS16 + ("ledger_sha256_at_approval", "run_id_prefix")
SimKill, ReuseRefused, ReconcileStop = S16.SimKill, S16.ReuseRefused, S16.ReconcileStop
rows, append_jsonl, sha_obj, sha_text, file_sha, now = S16.rows, S16.append_jsonl, S16.sha_obj, S16.sha_text, S16.file_sha, S16.now
FakeChatTransport17 = S16.FakeChatTransport16
build_calls17, caps17, design_ok, StopState = S16.build_calls16, S16.caps16, S16.design_ok, S16.StopState


class LedgerAttributionStop(RuntimeError):
    """台帳の承認時点より後の行に、この run の試行に帰属できない行（説明できない追記・変更・重複・欠け）がある。"""


def design17(calls, fields):
    d = S16.design16(calls, fields)
    d.pop("design_sha256")
    d["send_version"] = SEND17_VERSION
    d["design_sha256"] = sha_obj(d)
    return d


# ==================================================================================== 台帳の照合（承認時点の行＋同じ run の正当な追記）
def ledger_lines(path):
    p = Path(path)
    if not p.exists():
        return []
    return p.read_bytes().splitlines(keepends=True)


def prefix_state(path, n_rows):
    """台帳の先頭 n_rows 行（空行を除く）の行数・額・ハッシュ。ハッシュは先頭の行のバイト列（改行を含む）の sha256。"""
    lines = [ln for ln in ledger_lines(path) if ln.strip()]
    head = lines[:n_rows]
    usd = 0.0
    for ln in head:
        r = json.loads(ln)
        usd += float(r.get("cost_usd") or 0.0) + float(r.get("cost_reserved_usd") or 0.0)
    return {"rows": len(head), "usd": round(usd, 10), "sha256": hashlib.sha256(b"".join(head)).hexdigest(), "total_rows": len(lines)}


def ledger_attribution(path, baseline, run_id, known_attempts=None):
    """baseline: {rows, usd, sha256}（承認の時点）。戻り値: {ok, problems, appended: [...], baseline_now}。
    known_attempts: この run の予算・試行の記録にある試行 ID の集合（None なら試行 ID の照合を省く＝入口の最初の照合）。"""
    probs = []
    lines = [ln for ln in ledger_lines(path) if ln.strip()]
    st = prefix_state(path, int(baseline["rows"]))
    if st["rows"] != int(baseline["rows"]):
        probs.append(f"ledger has fewer rows ({st['rows']}) than the approval baseline ({baseline['rows']})")
    if st["sha256"] != baseline["sha256"]:
        probs.append("ledger rows up to the approval baseline were changed (sha256 differs)")
    if abs(st["usd"] - float(baseline["usd"])) > 1e-9:
        probs.append("ledger total up to the approval baseline differs")
    appended = []
    seen = {}
    for i, ln in enumerate(lines[int(baseline["rows"]):]):
        try:
            r = json.loads(ln)
        except ValueError:
            probs.append(f"unparseable ledger row after the baseline (row {int(baseline['rows']) + i + 1})")
            continue
        rid, aid = r.get("run_id"), r.get("attempt_id")
        appended.append({"row": int(baseline["rows"]) + i + 1, "run_id": rid, "attempt_id": aid, "status": r.get("status")})
        if rid != run_id:
            probs.append(f"unexplained ledger row after the baseline from another run (row {int(baseline['rows']) + i + 1})")
            continue
        if not aid:
            probs.append(f"ledger row of this run without attempt_id (row {int(baseline['rows']) + i + 1})")
            continue
        if aid in seen:
            probs.append(f"duplicate ledger rows for attempt {aid}")
        seen[aid] = True
        if known_attempts is not None and aid not in known_attempts:
            probs.append(f"ledger row for an attempt unknown to this run's budget/journal ({aid})")
    return {"ok": not probs, "problems": probs, "appended": appended, "baseline_now": st}


def baseline_of(approval):
    return {"rows": int(approval["ledger_rows_at_approval"]), "usd": float(approval["ledger_at_approval_usd"]), "sha256": approval["ledger_sha256_at_approval"]}


def effective_caps17(design, approval):
    """実送信で BudgetGuard に渡す上限＝設計の上限そのもの＋承認時の台帳の額からの絶対上限（v16 と同じ規則）。"""
    c = copy.deepcopy(design["caps"])
    c.update(absolute_cap_usd=float(approval["ledger_at_approval_usd"]) + float(approval["approved_usd"]), ledger_at_approval_usd=float(approval["ledger_at_approval_usd"]))
    return c


def approval_problems17(approval, run_id, design, ledger_path, known_attempts=None, effective_caps=None):
    """承認記録・実行 ID・設計・台帳（承認時点の行＋同じ run の正当な追記）・実効の上限の照合。外部と通信しない。戻り値: (問題の一覧, 台帳の照合の結果)。"""
    if approval is None:
        return ["approval record missing"], None
    probs = [f"missing {k}" for k in APPROVAL_KEYS17 if approval.get(k) in (None, "")]
    if probs:
        return probs, None
    if not str(run_id).startswith(REAL_RUN_PREFIX) or approval["run_id_prefix"] != REAL_RUN_PREFIX:
        probs.append(f"run_id does not start with {REAL_RUN_PREFIX}")
    if approval["run_id"] != run_id:
        probs.append("run_id differs from the approved run_id")
    if design is None or not design_ok(design):
        probs.append("design file hash is inconsistent (design_sha256 does not match its content)")
        return probs, None
    if approval["design_sha256"] != design.get("design_sha256"):
        probs.append("design hash differs from the approved one")
    if approval["model"] != design["model_cfg"]["model"]:
        probs.append("model differs from the design")
    c = design["caps"]
    for ak, dk in (("approved_usd", "approved_usd"), ("max_attempts", "max_attempts"), ("max_output_tokens_total", "max_output_tokens"), ("per_call_output_cap", "per_call_output_cap")):
        if float(approval[ak]) != float(c[dk]):
            probs.append(f"{ak} differs from the design cap {dk}")
    if int(approval["max_billing_unknown"]) != int(design.get("max_billing_unknown", -1)):
        probs.append("max_billing_unknown differs from the design")
    la = None
    if ledger_path is None or not Path(ledger_path).exists():
        probs.append("ledger unavailable")
    else:
        la = ledger_attribution(ledger_path, baseline_of(approval), run_id, known_attempts)
        probs += la["problems"]
    if effective_caps is not None and IO.canon(effective_caps) != IO.canon(effective_caps17(design, approval)):
        probs.append("effective caps differ from the design caps plus the approved ledger baseline")
    return probs, la


# ==================================================================================== 実行（偽・実で共通）
class Runner17(S16.Runner16):
    """Runner16 の差分: 精算の保存と試行の記録の間の中断の復元、実送信の時の送信の前ごとの台帳の帰属の照合、中断の模擬の位置の追加。"""

    def __init__(self, *a, approval=None, ledger_baseline=None, **kw):
        self.approval = approval
        self.ledger_baseline = ledger_baseline
        super().__init__(*a, **kw)
        mp = json.loads(self.mp.read_text(encoding="utf-8"))
        if mp.get("send_version") not in (S16.SEND16_VERSION, SEND17_VERSION):
            raise ReuseRefused("unknown send version in run_manifest")

    # ---- 試行 ID の集合（予算・試行の記録）
    def known_attempt_ids(self):
        st = self.budget.st
        ids = set(st.get("settled") or {}) | set(st.get("open") or {})
        ids |= {r.get("attempt_id") for r in self.journal() if r.get("attempt_id")}
        return ids

    def ledger_guard(self, where):
        """台帳の起点（承認の時点）が渡された時（実送信の経路。偽の送信口と模擬台帳の確認を含む）: 起点より後の行が、この run の試行に帰属するか。合わなければ停止を保存して止める。"""
        if self.ledger_baseline is None:
            return None
        la = ledger_attribution(self.ledger.path, self.ledger_baseline, self.run_id, self.known_attempt_ids())
        if not la["ok"]:
            self.stop.set("ledger_attribution_mismatch", {"where": where, "problems": la["problems"][:10]})
            raise LedgerAttributionStop("; ".join(la["problems"][:5]))
        return la

    # ---- 再開: 予算の精算の記録から試行の記録を復元してから、v16 の再開
    def recover_settles_from_budget(self):
        j = self.journal()
        jset = {r["attempt_id"] for r in j if r.get("event") == "settled" and r.get("attempt_id")}
        jrel = {r["attempt_id"] for r in j if r.get("event") == "released_not_sent" and r.get("attempt_id")}
        meta = {r["attempt_id"]: r for r in j if r.get("event") == "reserved"}
        began = {r["attempt_id"] for r in j if r.get("event") == "send_begin"}
        lrows = self.ledger_rows()
        resps = self.responses()
        rec = []
        for rid, s in sorted((self.budget.st.get("settled") or {}).items()):
            if rid in jset or rid not in meta:
                continue
            m = meta[rid]
            k = s.get("kind")
            lr = lrows.get(rid) or {}
            tk = (lr.get("error") or "").split(":")[0] or None if lr.get("status") == "error" else None
            if k in ("released_not_sent", "released_not_sent_on_resume", "recovered_not_sent"):
                if rid in began:
                    self.jwrite({"event": "settled", "attempt_id": rid, "call_key": m.get("call_key"), "attempt": m.get("attempt"), "kind": "transport_error", "transport_kind": tk,
                                 "on_resume": True, "recovered_from": "budget_settled"})
                if rid not in jrel:
                    self.jwrite({"event": "released_not_sent", "attempt_id": rid, "call_key": m.get("call_key"), "attempt": m.get("attempt"), "on_resume": True, "recovered_from": "budget_settled"})
                if lr.get("not_sent") or tk in NOT_SENT_KINDS:
                    self.stop.set("transport_auth_config", tk, m.get("call_key"))
                rec.append({"attempt_id": rid, "kind": k})
                continue
            if rid not in began:
                continue
            ev = {"event": "settled", "attempt_id": rid, "call_key": m.get("call_key"), "attempt": m.get("attempt"), "kind": "recovered_from_budget_settle",
                  "budget_kind": k, "transport_kind": tk, "on_resume": True, "has_saved_response": rid in resps}
            self.jwrite(ev)
            if s.get("billing_unknown") or k in ("held", "recovered_held", "uncertain_held"):
                self.jwrite({"event": "billing_unknown", "attempt_id": rid, "call_key": m.get("call_key"), "source": "resume_budget_settle"})
            if tk in IO.AUTH_CONFIG_KINDS:
                self.stop.set("transport_auth_config", tk, m.get("call_key"))
            rec.append({"attempt_id": rid, "kind": k, "transport_kind": tk})
        return rec

    def resume(self):
        rec = self.recover_settles_from_budget()
        rep = super().resume()
        rep["recovered_settle_from_budget"] = [r["attempt_id"] for r in rec]
        if rec:
            append_jsonl(self.cp, {"event": "recover_settle_from_budget", "at": now(), "recovered": rec})
        self.ledger_guard("resume")
        return rep

    # ---- 1 呼び出し（v16 と同じ順番。精算の保存の直後の中断の位置を足し、実送信なら送信の前に台帳の照合）
    def call(self, c):
        m = self.dsg["model_cfg"]
        ck = c["call_key"]
        atts0 = self._attempt_records(ck)
        if atts0:
            fin0 = self._decide(ck, atts0)
            if fin0 is not None:
                row = self._row(c, atts0, fin0, rebuilt=True)
                self.owrite(row)
                return row
        while True:
            blk = self.pre_send(ck)
            if blk:
                if blk[0] == "per_call_attempt_cap":
                    fin = self._final_from_attempts(ck)
                    if fin:
                        self.owrite(fin)
                    return fin
                atts = self._attempt_records(ck)
                if atts:
                    fin = self._decide(ck, atts)
                    if fin is None:
                        fin = {"raw": None, "classification": "not_attempted", "failure_class": f"stopped_before_retry:{blk[1]}"}
                    row = self._row(c, atts + [{"attempt": len(atts) + 1, "kind": "not_sent_budget_stop", "transport_kind": None}], fin)
                    self.owrite(row)
                    return row
                self.jwrite({"event": "not_sent_stopped", "call_key": ck, "reason": blk[1]})
                return None
            self.ledger_guard(f"before_send:{ck}")
            attempt = self.attempts_of(ck) + 1
            try:
                rid, w = self.budget.reserve(m["model"], c["input_bound"], m["max_completion_tokens"], meta={"run_id": self.run_id, "stage": STAGE, "item_id": ck, "role": ROLE, "call_no": attempt,
                                                                                                         "request_sha256": c["request_sha256"]})
            except IO.BudgetStop as e:
                self.stop.set(e.reason, str(e.detail)[:300], ck)
                continue
            att = {"attempt_id": rid, "attempt": attempt, "call_key": ck, "input_bound": c["input_bound"], "reserved_usd": round(w, 8), "request_sha256": c["request_sha256"]}
            self.jwrite(dict(att, event="reserved"))
            self._maybe_crash("after_reserve", ck, attempt)
            self.jwrite({"event": "send_begin", "attempt_id": rid, "call_key": ck, "attempt": attempt})
            t0 = time.perf_counter()
            try:
                self.sent_requests += 1
                resp = self.tr.send(c["request"])
            except IO.TransportError as e:
                sent = e.kind not in NOT_SENT_KINDS
                kw = dict(status="error", error=f"{e.kind}: {e}"[:300], http_status=e.status, latency_ms=IO.elapsed_ms(t0), prompt_tokens=0, completion_tokens=0, cost_usd=0.0, sent=sent,
                          billing_unknown=sent, output_origin=self.origin)
                if sent:
                    kw.update(cost_reserved_usd=att["reserved_usd"], output_tokens_reserved=m["max_completion_tokens"])
                else:
                    kw["not_sent"] = True
                self._ledger_row(att, **kw)
                self._maybe_crash("after_ledger", ck, attempt)
                self.budget.settle(rid, None, billing_unknown=sent, sent=sent)
                self._maybe_crash("after_settle_before_journal", ck, attempt)            # 精算の保存の後・試行の記録の前（v17 で足した位置）
                self.jwrite({"event": "settled", "attempt_id": rid, "call_key": ck, "attempt": attempt, "kind": "transport_error", "transport_kind": e.kind})
                if not sent:
                    self.jwrite({"event": "released_not_sent", "attempt_id": rid, "call_key": ck, "attempt": attempt})
                if sent:
                    self.jwrite({"event": "billing_unknown", "attempt_id": rid, "call_key": ck})
                if e.kind in IO.AUTH_CONFIG_KINDS or not sent:
                    self.stop.set("transport_auth_config", e.kind, ck)
                elif len(self.billing_unknown_ids()) >= MAX_BILLING_UNKNOWN:
                    self.stop.set("billing_unknown_limit", len(self.billing_unknown_ids()), ck)
                    self._maybe_crash("after_cumulative_stop", ck, attempt)
                self._maybe_crash("after_settle", ck, attempt)
                fin = self._final_from_attempts(ck)
                if fin is not None:
                    self.owrite(fin)
                    return fin
                self._maybe_crash("mid_retry", ck, attempt)
                continue
            append_jsonl(self.rp, {"attempt_id": rid, "call_key": ck, "attempt": attempt, "at": now(), "output_origin": self.origin,
                                   "response": {k: resp.get(k) for k in ("text", "usage", "request_id", "model", "finish_reason")}})
            self._maybe_crash("after_response_saved", ck, attempt)
            self._ledger_ok_row(att, resp, latency_ms=IO.elapsed_ms(t0))
            self._maybe_crash("after_ledger", ck, attempt)
            u = resp.get("usage") or {}
            st = self.budget.settle(rid, u if u.get("prompt_tokens") else None, billing_unknown=not u.get("prompt_tokens"))
            self._maybe_crash("after_settle_before_journal", ck, attempt)                # 精算の保存の後・試行の記録の前（v17 で足した位置）
            self.jwrite({"event": "settled", "attempt_id": rid, "call_key": ck, "attempt": attempt, "kind": "ok", "cost_usd": st.get("cost_usd"), "held_usd": st.get("held_usd")})
            if not u.get("prompt_tokens"):
                self.jwrite({"event": "billing_unknown", "attempt_id": rid, "call_key": ck, "why": "usage_missing"})
                if len(self.billing_unknown_ids()) >= MAX_BILLING_UNKNOWN:
                    self.stop.set("billing_unknown_limit", len(self.billing_unknown_ids()), ck)
                    self._maybe_crash("after_cumulative_stop", ck, attempt)
            if st.get("bound_exceeded"):
                self.stop.set("bound_exceeded", st["bound_exceeded"], ck)
            self._maybe_crash("after_settle", ck, attempt)
            fin = self._final_from_attempts(ck)
            if fin is not None:
                self.owrite(fin)
                self.jwrite({"event": "output_saved", "call_key": ck})
                return fin
            self._maybe_crash("mid_retry", ck, attempt)

    def check_reuse(self):
        """v16 と同じ照合。新しい run の run_manifest には send_version＝v17 を書く。"""
        new = not self.mp.exists()
        super().check_reuse()
        if new:
            m = json.loads(self.mp.read_text(encoding="utf-8"))
            m["send_version"] = SEND17_VERSION
            self.mp.write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def ledger_state_of(ledger):
    return S16.ledger_state_of(ledger)


def seal_run(run_dir, extra=None):
    """run の記録のハッシュを封（run_seal.json）として保存する。採点はこの封と一致する時だけ行う。既にあれば上書きせず、内容が違えば止める。"""
    d = Path(run_dir)
    names = [n for n in ("outputs.jsonl", "responses.jsonl", "journal.jsonl", "budget.json", "stop_state.json", "run_manifest.json", "reconcile.jsonl") if (d / n).exists()]
    seal = {"sealed_at_first": now(), "files_sha256": {n: file_sha(d / n) for n in names}, "send_version": SEND17_VERSION, **(extra or {})}
    p = d / "run_seal.json"
    if p.exists():
        old = json.loads(p.read_text(encoding="utf-8"))
        if old["files_sha256"] != seal["files_sha256"]:
            raise RuntimeError("run_seal.json exists and the run files changed after sealing")
        return old, "same"
    p.write_text(json.dumps(seal, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return seal, "new"


def env_unblock_if_real(real, run_id, at_start):
    """実送信の時だけ、起動時に未設定だった PLAZA_API_DISABLED を外す（旧版の分析スクリプトの読み込みが既定値を入れ直す落とし穴の対策。v17 の送信の経路は旧版を読み込まないが、念のため）。
    at_start: 起動の時点の環境（{"PLAZA_API_DISABLED": 値 or None}）。戻り値: 外したか。"""
    if not real:
        return False
    if at_start.get("PLAZA_API_DISABLED") is None and os.environ.get("PLAZA_API_DISABLED") is not None and os.environ.get("PLAZA_STEP2_REAL_API") == run_id:
        os.environ.pop("PLAZA_API_DISABLED", None)
        return True
    return False
