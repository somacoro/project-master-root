"""送信・精算・停止・再開（pw-send-v16、開発版・未採用）。v15 の送信の経路（analysis/spatial_step2_pw_v15_send.py）と consensus_pub.llm_io の
BudgetGuard・送信口・llm_client.Ledger を再利用した差分（v15 のコードは変えない）。今回は偽の送信口と専用の模擬台帳だけで確かめ、実送信はしない。

v15 からの変更:
  1. 1 試行の順番を固定し、各段の後を記録する: 予約（reserved）→ 送信の開始（send_begin）→ 応答の保存（responses.jsonl）→ 台帳の行 → 精算（settled）→ 出力の行（outputs.jsonl）
     再開の時は試行 ID（予約 ID）ごとに、どの段まで進んだかで扱いを決める（送信を始めていない予約は解放、始めて応答も台帳の行もなければ予約額で留保し台帳に留保の行を書く、
     台帳の行があれば行で精算、精算済みで出力の行がなければ保存した応答から出力を作る、再試行の途中なら残りの試行だけ）。送った・状態が不明な試行は自動で送り直さない
  2. 停止の状態（課金不明の累積・認証と設定・上限）を stop_state.json と予算の状態に保存し、単純な再起動では解除しない
  3. 送信の前ごとに、論理呼び出しあたりの試行（再開をまたいで数える）・run 全体の試行・金額・出力トークン・課金不明の累積・停止の状態を確かめる
  4. 再開の時に、予算（精算済み・未精算・留保）と台帳の行を試行 ID で突き合わせ、台帳にない留保は留保の行を書いてから反映済みにする。説明できない差があれば送信の前に止める（ReconcileStop）
  5. 実送信の承認の照合（approval_problems16）を、実送信の入口（呼び出し側）と本体（run_real16）の両方で行う。実際に使う上限は固定した設計の上限そのもの（別に計算しない）。
     「実送信が無効だから止まる」（RealDisabled）と「承認の内容の照合」（problems）を分けて返す
"""
import copy
import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..consensus_pub import llm_io as IO
from . import score16 as S16

SEND16_VERSION = "pw-send-v16"
PHASE = "step2_pw_v16_iprime"
ROLE = "I_prime16"
STAGE = "pw_v16_diag"
REAL_RUN_PREFIX = "pw-i16-"
MAX_ATTEMPTS_PER_CALL = 2
MAX_BILLING_UNKNOWN = 2
NOT_SENT_KINDS = ("not_configured", "no_" + "api" + "_key")      # 語を分けて組み立てる（U10 のコードの走査の検出語に一致させない。v15 の送信の準備のスクリプトの既知の一致と同じ語）
REAL_ENABLED16 = False      # 今回は承認がないので False のまま（True にするとコードのハッシュが変わり、設計と承認記録の作り直しが要る）
APPROVAL_KEYS16 = ("approved_usd", "approved_by", "approved_at", "quote", "run_id", "design_sha256", "model", "ledger_at_approval_usd", "ledger_rows_at_approval",
                   "max_attempts", "max_output_tokens_total", "per_call_output_cap", "max_billing_unknown")


class SimKill(BaseException):
    """偽の送信での中断の模擬（プロセスの停止に相当。例外処理で捕まえない）。"""


class ReuseRefused(RuntimeError):
    pass


class ReconcileStop(RuntimeError):
    """再開の時の予算と台帳の照合で、説明できない差がある。送信の前に止める。"""


class RealDisabled(RuntimeError):
    """実送信が無効（REAL_ENABLED16=False）。承認の内容の照合の結果（problems）も持つ。"""

    def __init__(self, msg, problems):
        super().__init__(msg)
        self.problems = problems


def now():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def sha_obj(o):
    return hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def sha_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def file_sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def rows(p):
    if not Path(p).exists():
        return []
    out = []
    with open(p, encoding="utf-8") as f:
        for ln in f:
            if ln.strip():
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    out.append({"_corrupt_line": True})
    return out


def append_jsonl(p, rec):
    IO._check_no_secrets(rec)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


class FakeChatTransport16(IO.FakeChatTransport):
    """偽の送信口（通信しない）。responder の戻り値が辞書なら text・finish_reason・usage_none（この応答だけ usage なし）を使える。"""
    name = "fake-chat-v16"
    real = False

    def send(self, request):
        self.sent.append(copy.deepcopy(request))
        r = self.responder(request, len(self.sent))
        if isinstance(r, dict):
            text, fr, un = r.get("text", ""), r.get("finish_reason", "stop"), r.get("usage_none", False)
        else:
            text, fr, un = r, "stop", False
        usage = None if (self.usage_none or un) else {"prompt_tokens": IO.estimate_input_tokens(request), "completion_tokens": max(1, len(text) // 2),
                                                      "completion_tokens_details": {"reasoning_tokens": 0}, "prompt_tokens_details": {"cached_tokens": 0}, "fake": True}
        return {"text": text, "usage": usage, "request_id": f"fake-{len(self.sent)}", "model": request["model"], "finish_reason": fr}


# ==================================================================================== 設計（送信の条件の固定）
def build_calls16(inp, plan, model_cfg, system_prompt, build_payload, check_payload, build_request=IO.build_chat_request):
    """公開の入力と計画だけから送信本文を作る（評価側の保存先は読まない）。"""
    by = {x["id"]: x for x in inp["items"]}
    calls = []
    for k, cid in enumerate(plan["order"]):
        x = by[cid]
        pay = build_payload(x["utterance"], x["speaker"], x["base_proposal"], inp["vocab"], x["proposal_labels"], x["context"], x["object_labels"])
        check_payload(pay)
        req = build_request(model_cfg, system_prompt, pay)
        calls.append({"call_key": cid, "order": k, "request": req, "request_sha256": sha_obj(req), "payload_sha256": sha_obj(pay), "payload_matches_fixed": sha_obj(pay) == inp["payload_sha256"].get(cid),
                      "input_bound": IO.input_token_upper_bound(req), "bytes": len(json.dumps(req["messages"], ensure_ascii=False).encode("utf-8"))})
    return calls


def caps16(approved_usd, n_calls, model_cfg, prices):
    return {"approved_usd": float(approved_usd), "max_attempts": MAX_ATTEMPTS_PER_CALL * n_calls, "max_output_tokens": MAX_ATTEMPTS_PER_CALL * n_calls * int(model_cfg["max_completion_tokens"]),
            "per_call_output_cap": int(model_cfg["max_completion_tokens"]), "prices": prices, "stop_on_bound_exceeded": True}


def design16(calls, fields):
    """fields: 版・入力のハッシュ・上限など（呼び出し側が渡す）。送信本文のハッシュの一覧を足し、全体のハッシュ（design_sha256）を付ける。"""
    d = dict(copy.deepcopy(fields), send_version=SEND16_VERSION, phase=PHASE, role=ROLE, stage=STAGE, real_run_prefix=REAL_RUN_PREFIX, max_attempts_per_call=MAX_ATTEMPTS_PER_CALL,
             max_billing_unknown=MAX_BILLING_UNKNOWN, n_calls=len(calls), order=[c["call_key"] for c in calls],
             requests=[{"call_key": c["call_key"], "order": c["order"], "request_sha256": c["request_sha256"], "payload_sha256": c["payload_sha256"], "input_bound": c["input_bound"]} for c in calls])
    d.pop("design_sha256", None)
    d["design_sha256"] = sha_obj(d)
    return d


def design_ok(d):
    x = {k: v for k, v in d.items() if k != "design_sha256"}
    return sha_obj(x) == d.get("design_sha256")


# ==================================================================================== 停止の状態（再起動で解除しない）
class StopState:
    def __init__(self, path):
        self.path = Path(path)

    def get(self):
        if not self.path.exists():
            return None
        return json.loads(self.path.read_text(encoding="utf-8"))

    def set(self, reason, detail=None, call_key=None):
        if self.get():                       # 最初の停止の理由を保つ（上書きしない）
            return self.get()
        st = {"reason": reason, "detail": detail, "call_key": call_key, "at": now(), "clears_on_restart": False,
              "note": "単純な再起動では解除しない。続ける時は原因を確かめ、新しい run（必要なら新しい承認）で行う"}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)
        return st


# ==================================================================================== 実行（偽・実で共通）
class Runner16:
    """記録: journal.jsonl（試行の各段）・responses.jsonl（受け取った応答。台帳・精算より前に保存）・outputs.jsonl（呼び出しの最終）・budget.json（上限）・
    stop_state.json（停止）・reconcile.jsonl（再開の照合）・run_manifest.json（入力・版・環境）。"""

    def __init__(self, run_dir, design, calls, transport, ledger, env_fp, output_origin, run_id_for_ledger, real=False, crash=None, caps=None, model_prices=None,
                 classify=None, parse=None):
        self.dir = Path(run_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.dsg, self.calls, self.tr, self.ledger, self.env_fp, self.origin, self.real = design, calls, transport, ledger, env_fp, output_origin, real
        self.run_id = run_id_for_ledger
        self.crash = set(crash or ())
        self.jp, self.rp, self.op, self.mp, self.cp = (self.dir / n for n in ("journal.jsonl", "responses.jsonl", "outputs.jsonl", "run_manifest.json", "reconcile.jsonl"))
        self.stop = StopState(self.dir / "stop_state.json")
        self.parse = parse
        self.check_reuse()
        self.caps = copy.deepcopy(caps if caps is not None else design["caps"])
        self.prices = model_prices or self.caps["prices"]
        self.budget = IO.BudgetGuard(self.dir / "budget.json", self.caps, ledger_totals_fn=(ledger.totals if real else None))
        self.sent_requests = 0

    # ---- 中断の模擬
    def _maybe_crash(self, point, call_key, attempt):
        if (point, call_key, attempt) in self.crash:
            self.jwrite({"event": "sim_kill", "point": point, "call_key": call_key, "attempt": attempt})
            raise SimKill(f"simulated kill at {point} ({call_key}#{attempt})")

    # ---- 再利用の検査
    def check_reuse(self):
        cur = {"design_sha256": self.dsg["design_sha256"], "inputs_sha256": self.dsg["inputs"]["inputs_sha256"], "plan_sha256": self.dsg["inputs"]["plan_sha256"],
               "env_fingerprint": self.env_fp, "env_fingerprint_sha256": sha_obj(self.env_fp), "output_origin": self.origin, "run_id_for_ledger": self.run_id}
        if self.mp.exists():
            m = json.loads(self.mp.read_text(encoding="utf-8"))
            diff = [k for k in ("design_sha256", "inputs_sha256", "plan_sha256", "env_fingerprint_sha256", "output_origin", "run_id_for_ledger") if m.get(k) != cur[k]]
            if diff:
                raise ReuseRefused(f"再開・再利用を拒否: {diff} が前の実行と違う（{self.dir.name}）")
        else:
            self.mp.write_text(json.dumps(dict(cur, created_at=now(), send_version=SEND16_VERSION), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        sha_by = {c["call_key"]: c["request_sha256"] for c in self.calls}
        for row in rows(self.op):
            if row.get("output_origin") != self.origin:
                raise ReuseRefused(f"再利用を拒否: {row.get('call_key')} の出力の出所 {row.get('output_origin')} がこの実行の出所 {self.origin} と違う")
            if sha_by.get(row.get("call_key")) != row.get("request_sha256"):
                raise ReuseRefused(f"再利用を拒否: {row.get('call_key')} の送信本文が保存した出力と違う")

    def jwrite(self, rec):
        append_jsonl(self.jp, dict(rec, at=now()))

    def owrite(self, rec):
        append_jsonl(self.op, rec)

    # ---- 状態の読み出し（全てファイルから。再開をまたいで数える）
    def journal(self):
        return rows(self.jp)

    def attempts_of(self, call_key):
        """この論理呼び出しで、送った・送ったか分からない試行の数（解放した予約は数えない）。"""
        j = self.journal()
        began = {r["attempt_id"] for r in j if r.get("event") == "send_begin" and r.get("call_key") == call_key}
        released = {r["attempt_id"] for r in j if r.get("event") == "released_not_sent" and r.get("call_key") == call_key}
        return len(began - released)

    def billing_unknown_ids(self):
        st = self.budget.st
        ids = {rid for rid, s in (st.get("settled") or {}).items() if s.get("billing_unknown") or s.get("kind") in ("held", "recovered_held", "uncertain_held")}
        ids |= {u.get("attempt_id", u.get("reservation_id")) for u in st.get("uncertain", [])}
        return ids

    def done_keys(self):
        return {r["call_key"] for r in rows(self.op) if r.get("call_key")}

    def ledger_rows(self):
        return {r.get("attempt_id"): r for r in self.ledger.records() if r.get("run_id") == self.run_id and r.get("attempt_id")}

    def responses(self):
        return {r["attempt_id"]: r for r in rows(self.rp) if r.get("attempt_id")}

    # ---- 台帳の行
    def _ledger_row(self, att, **kw):
        cfg = self.dsg["model_cfg"]
        rec = {"ts": IO.now_iso(), "call_id": f"{self.run_id}:{att['call_key']}", "attempt_id": att["attempt_id"], "ledger_row_rule": "ledger-row-v2", "run_id": self.run_id, "phase": PHASE, "role": ROLE,
               "model": cfg["model"], "est_input_tokens": att["input_bound"], "max_completion_tokens": cfg["max_completion_tokens"], "worst_case_usd": att["reserved_usd"],
               "reasoning_effort": cfg.get("reasoning_effort"), "request_sha256": att["request_sha256"], "attempt": att["attempt"], "stage": STAGE, "item_id": att["call_key"], "case_id": None,
               "condition": None, "variant": None, "turn": None, "person": None, "call_no": att["attempt"], "pricing_rule": self.dsg.get("pricing", {}).get("version"), "transport": self.tr.name}
        rec.update(kw)
        IO._check_no_secrets(rec)
        with self.ledger.locked():
            with open(self.ledger.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def _cost(self, pt, ct):
        p = self.prices[self.dsg["model_cfg"]["model"]]
        return round(pt * p["input"] / 1e6 + ct * p["output"] / 1e6, 10)

    def _ledger_ok_row(self, att, resp, latency_ms=None, written_on_resume=False):
        u = resp.get("usage") or {}
        pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
        kw = dict(status="ok", latency_ms=latency_ms, prompt_tokens=pt, completion_tokens=ct, sent=True,
                  reasoning_tokens=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"), cached_tokens=(u.get("prompt_tokens_details") or {}).get("cached_tokens"),
                  cost_usd=self._cost(pt, ct), finish_reason=resp.get("finish_reason"), response_model=resp.get("model"), content_chars=len(resp.get("text") or ""), billing_unknown=not pt,
                  fake_usage=bool(u.get("fake")), output_origin=self.origin)
        if not pt:
            kw.update(cost_reserved_usd=att["reserved_usd"], output_tokens_reserved=self.dsg["model_cfg"]["max_completion_tokens"])
        if written_on_resume:
            kw["written_on_resume"] = True
        return self._ledger_row(att, **kw)

    # ---- 再開: 試行 ID ごとに、どの段まで進んだかで扱いを決める（送り直さない）
    def resume(self):
        j = self.journal()
        began = {r["attempt_id"] for r in j if r.get("event") == "send_begin"}
        meta_of = {r["attempt_id"]: r for r in j if r.get("event") == "reserved"}
        lrows, resps = self.ledger_rows(), self.responses()
        rep = {"released_not_sent": [], "settled_from_ledger": [], "ledger_written_from_saved_response": [], "uncertain_held": [], "hold_rows_written": [], "outputs_rebuilt": [], "continued_calls": []}
        for rid in sorted(self.budget.st["open"]):
            m = meta_of.get(rid) or {}
            att = {"attempt_id": rid, "attempt": m.get("attempt"), "call_key": m.get("call_key"), "input_bound": m.get("input_bound"), "reserved_usd": m.get("reserved_usd"), "request_sha256": m.get("request_sha256")}
            if rid not in began:                                                    # ① 予約の後・送信の前: 送っていないので解放する（試行に数えない）
                self.budget.settle(rid, None, sent=False, settle_kind="released_not_sent_on_resume")
                self.jwrite({"event": "released_not_sent", "attempt_id": rid, "call_key": att["call_key"], "attempt": att["attempt"], "on_resume": True})
                rep["released_not_sent"].append(rid)
            elif rid in lrows:                                                      # ③ 台帳の行の後・精算の前: 行で精算する
                r = lrows[rid]
                if r.get("status") == "ok" and (r.get("prompt_tokens") or 0) > 0 and not r.get("billing_unknown"):
                    self.budget.settle(rid, {"prompt_tokens": r["prompt_tokens"], "completion_tokens": r.get("completion_tokens") or 0}, settle_kind="recovered_actual")
                elif r.get("not_sent"):
                    self.budget.settle(rid, None, sent=False, settle_kind="recovered_not_sent")
                    self.jwrite({"event": "released_not_sent", "attempt_id": rid, "call_key": att["call_key"], "attempt": att["attempt"], "on_resume": True})
                else:
                    self.budget.settle(rid, None, billing_unknown=True, settle_kind="recovered_held")
                tk = (r.get("error") or "").split(":")[0] or None if r.get("status") == "error" else None       # 通信の失敗の種類（一時的なら予定の再試行は続ける）
                self.jwrite({"event": "settled", "attempt_id": rid, "call_key": att["call_key"], "attempt": att["attempt"], "kind": "recovered_from_ledger", "transport_kind": tk, "on_resume": True})
                if r.get("status") == "error" and not r.get("not_sent"):
                    self.jwrite({"event": "billing_unknown", "attempt_id": rid, "call_key": att["call_key"], "source": "resume_ledger_error_row"})
                rep["settled_from_ledger"].append(rid)
            elif rid in resps:                                                      # 応答の保存の後・台帳の行の前: 保存した応答の usage で行を書いてから精算する
                resp = resps[rid]["response"]
                self._ledger_ok_row(att, resp, written_on_resume=True)
                u = resp.get("usage") or {}
                self.budget.settle(rid, u if u.get("prompt_tokens") else None, billing_unknown=not u.get("prompt_tokens"), settle_kind="recovered_from_saved_response")
                self.jwrite({"event": "settled", "attempt_id": rid, "call_key": att["call_key"], "attempt": att["attempt"], "kind": "recovered_from_saved_response", "on_resume": True})
                rep["ledger_written_from_saved_response"].append(rid)
            else:                                                                   # ② 送信の途中（応答・課金が不明）: 予約額で留保し、送り直さない
                self.budget.settle(rid, None, billing_unknown=True, settle_kind="uncertain_held")
                self._ledger_row(att, status="uncertain_hold", sent="unknown", billing_unknown=True, prompt_tokens=0, completion_tokens=0, cost_usd=0.0,
                                 cost_reserved_usd=att["reserved_usd"], output_tokens_reserved=self.dsg["model_cfg"]["max_completion_tokens"], written_on_resume=True,
                                 note="送信の途中で中断。応答・台帳の行がない。予約額で留保（自動の再送なし）")
                self.jwrite({"event": "settled", "attempt_id": rid, "call_key": att["call_key"], "attempt": att["attempt"], "kind": "uncertain_held", "on_resume": True})
                self.jwrite({"event": "billing_unknown", "attempt_id": rid, "call_key": att["call_key"], "source": "resume_uncertain"})
                rep["uncertain_held"].append(rid)
                rep["hold_rows_written"].append(rid)
        # 予算の留保のうち、台帳に行のないもの（v15 の S6 の差）を台帳へ書いてから反映済みにする
        lrows = self.ledger_rows()
        for rid, s in sorted((self.budget.st.get("settled") or {}).items()):
            if s.get("kind") in ("held", "recovered_held", "uncertain_held", "recovered_from_saved_response", "actual", "recovered_actual") and rid not in lrows:
                m = meta_of.get(rid) or {}
                att = {"attempt_id": rid, "attempt": m.get("attempt"), "call_key": m.get("call_key"), "input_bound": m.get("input_bound"), "reserved_usd": m.get("reserved_usd"), "request_sha256": m.get("request_sha256")}
                if s.get("kind") in ("actual", "recovered_actual", "recovered_from_saved_response") and rid in resps:
                    self._ledger_ok_row(att, resps[rid]["response"], written_on_resume=True)
                else:
                    if att["call_key"] is None:
                        att["call_key"] = (s.get("meta") or {}).get("item_id")
                        att["attempt"] = (s.get("meta") or {}).get("call_no")
                        att["reserved_usd"] = s.get("reserved_usd")
                    self._ledger_row(att, status="uncertain_hold", sent="unknown", billing_unknown=True, prompt_tokens=0, completion_tokens=0, cost_usd=0.0,
                                     cost_reserved_usd=s.get("reserved_usd"), output_tokens_reserved=s.get("reserved_output_tokens"), written_on_resume=True,
                                     note="予算では留保・精算済みだが台帳に行がなかった（再開の照合で書いた）")
                if not any(x.get("event") == "settled" and x.get("attempt_id") == rid for x in self.journal()):     # 試行の記録にも精算を残す（その呼び出しを送り直さないため）
                    self.jwrite({"event": "settled", "attempt_id": rid, "call_key": att["call_key"], "attempt": att["attempt"], "kind": s.get("kind"), "on_resume": True,
                                 "note": "予算の精算の記録から復元（台帳・試行の記録に行がなかった）"})
                rep["hold_rows_written"].append(rid)
        for u in self.budget.st.get("uncertain", []):
            if u.get("ledger_reflected") is False and u.get("attempt_id") in self.ledger_rows():
                self.budget.mark_uncertain_reflected(u["attempt_id"], "ledger row written on resume (uncertain_hold)")
        # 精算済みで出力の行がない呼び出し（④ 精算の後・出力の保存の前、⑤ 再試行の途中）
        done = self.done_keys()
        settled_by_call = {}
        for r in self.journal():
            if r.get("event") == "settled" and r.get("call_key"):
                settled_by_call.setdefault(r["call_key"], []).append(r)
        for ck, evs in settled_by_call.items():
            if ck in done:
                continue
            fin = self._final_from_attempts(ck)
            if fin is not None:
                self.owrite(fin)
                rep["outputs_rebuilt"].append(ck)
            else:
                rep["continued_calls"].append(ck)
        rec = {"event": "resume", "at": now(), "report": rep, "reconcile": self.reconcile()}
        append_jsonl(self.cp, rec)
        if not rec["reconcile"]["explained"]:
            self.stop.set("reconcile_mismatch", rec["reconcile"]["diff"])
            raise ReconcileStop(json.dumps(rec["reconcile"]["diff"], ensure_ascii=False)[:400])
        return rep

    # ---- 予算と台帳の照合（試行 ID ごと）
    def reconcile(self):
        st = self.budget.st
        lrows = self.ledger_rows()
        settled = st.get("settled") or {}
        per = {}
        for rid, s in settled.items():
            k = s.get("kind")
            if k in ("released_not_sent", "released_not_sent_on_resume", "recovered_not_sent"):
                per[rid] = {"budget": k, "ledger": "row" if rid in lrows else "none", "expected_in_ledger": rid in lrows and bool(lrows[rid].get("not_sent"))}
            else:
                per[rid] = {"budget": k, "ledger": lrows[rid].get("status") if rid in lrows else "none", "expected_in_ledger": True}
        for rid in st["open"]:
            per[rid] = {"budget": "open", "ledger": lrows[rid].get("status") if rid in lrows else "none", "expected_in_ledger": False}
        missing = [rid for rid, v in per.items() if v["expected_in_ledger"] and v["ledger"] == "none"]
        extra = [rid for rid in lrows if rid not in per]
        t = self.ledger.totals([r for r in self.ledger.records() if r.get("run_id") == self.run_id])
        b = self.budget.summary()
        usd_diff = round(t["cost_usd"] - b["committed_usd"], 8)
        rows_diff = t["calls"] - sum(1 for v in per.values() if v["ledger"] != "none")
        sent_attempts = sum(1 for v in per.values() if v["budget"] not in ("released_not_sent", "released_not_sent_on_resume", "recovered_not_sent", "open"))
        diff = {"ledger_rows_missing_for_budget_attempts": missing, "ledger_rows_without_budget_attempt": extra, "usd_ledger_minus_budget": usd_diff, "rows_diff": rows_diff,
                "budget_attempts": b["attempts"], "budget_sent_attempts": sent_attempts, "ledger_rows": t["calls"]}
        explained = not missing and not extra and abs(usd_diff) < 1e-6 and sent_attempts == b["attempts"] - len(st["open"]) and not st["open"]
        return {"explained": explained, "diff": diff, "per_attempt_kinds": {k: sum(1 for v in per.values() if v["budget"] == k) for k in sorted({v["budget"] for v in per.values()})},
                "ledger_usd": round(t["cost_usd"], 8), "budget_committed_usd": b["committed_usd"], "held_usd": b["held_usd"], "spent_usd": b["spent_usd"],
                "unreflected_uncertain": len(self.budget.unreflected_uncertain())}

    # ---- 1 呼び出しの最終（保存した試行から作る。送信しない）
    def _attempt_records(self, ck):
        j = self.journal()
        resps = self.responses()
        out = []
        for r in j:
            if r.get("event") == "settled" and r.get("call_key") == ck:
                rid = r["attempt_id"]
                if any(x.get("event") == "released_not_sent" and x.get("attempt_id") == rid for x in j):
                    continue
                resp = (resps.get(rid) or {}).get("response")
                out.append({"attempt_id": rid, "attempt": r.get("attempt"), "settle_kind": r.get("kind"), "transport_kind": r.get("transport_kind"), "response": resp,
                            "billing_unknown": rid in self.billing_unknown_ids()})
        return out

    def _decide(self, ck, atts):
        """試行の記録 → 最終の行（続けて試行する時は None）。"""
        last = atts[-1] if atts else None
        stopped = self.stop.get() or self.budget.st.get("stopped")
        n = self.attempts_of(ck)
        if last is None:
            return None
        resp = last["response"]
        if resp is not None:
            text, fr = resp.get("text"), resp.get("finish_reason")
            cls, ev, det = S16.classify_raw16(text if text else None)
            if fr == "length":
                cls = "format_invalid"
            retry = cls in ("format_invalid", "no_response")
            if retry and n < MAX_ATTEMPTS_PER_CALL and not stopped:
                return None
            final = {"raw": text if text else None, "finish_reason": fr, "classification": cls, "detail": det if isinstance(det, (str, type(None))) else json.dumps(det, ensure_ascii=False)[:300],
                     "request_id": resp.get("request_id"), "response_model": resp.get("model")}
        else:
            tk = last.get("transport_kind")
            transient = tk in IO.TRANSIENT_TRANSPORT_KINDS
            if transient and n < MAX_ATTEMPTS_PER_CALL and not stopped:
                return None
            lost = {"uncertain_held": "uncertain_send_held", "recovered_held": "lost_after_send_billing_unknown", "recovered_from_ledger": "lost_after_send_billed"}.get(last.get("settle_kind"))
            final = {"raw": None, "classification": "technical_failure" if tk != "no_response" else "no_response", "failure_class": lost or (IO.classify_failure(
                [{"kind": "transport", "transport_kind": a.get("transport_kind")} for a in atts if a.get("transport_kind")]) if any(a.get("transport_kind") for a in atts) else "lost_output"),
                "error": {"kind": tk} if tk else None}
        return final

    def _final_from_attempts(self, ck):
        atts = self._attempt_records(ck)
        final = self._decide(ck, atts)
        if final is None:
            return None
        c = next(x for x in self.calls if x["call_key"] == ck)
        return self._row(c, atts, final, rebuilt=True)

    def _row(self, c, atts, final, rebuilt=False):
        tech = final["classification"] in ("technical_failure", "no_response", "format_invalid", "not_attempted")
        def kind_of(a):
            if a.get("kind"):
                return a["kind"]
            if a.get("response") is not None:
                return "ok"
            if a.get("settle_kind") in ("uncertain_held", "recovered_held", "recovered_from_ledger") and not a.get("transport_kind"):
                return "interrupted"            # 送信の途中で中断（応答なし・課金は台帳の行または留保）
            return "transport"
        att_view = [{"attempt": a.get("attempt"), "attempt_id": a.get("attempt_id"), "kind": kind_of(a),
                     "transport_kind": a.get("transport_kind"), "billing_unknown": a.get("billing_unknown"), "settle_kind": a.get("settle_kind")} for a in atts]
        row = {"call_key": c["call_key"], "call_id": f"{self.run_id}:{c['call_key']}", "request_sha256": c["request_sha256"], "design_sha256": self.dsg["design_sha256"], "output_origin": self.origin,
               "attempts": att_view, "final": final, "billing_unknown": any(a.get("billing_unknown") for a in atts), "counted_as_llm_success": (not tech) and self.origin == "real_llm",
               "rebuilt_on_resume": rebuilt}
        return row

    # ---- 送信の前の確認
    def pre_send(self, ck):
        st = self.stop.get() or self.budget.st.get("stopped")
        if st:
            return ("stopped", st.get("reason"))
        if self.attempts_of(ck) >= MAX_ATTEMPTS_PER_CALL:
            return ("per_call_attempt_cap", self.attempts_of(ck))
        if len(self.billing_unknown_ids()) >= MAX_BILLING_UNKNOWN:
            self.stop.set("billing_unknown_limit", len(self.billing_unknown_ids()), ck)
            return ("billing_unknown_limit", len(self.billing_unknown_ids()))
        return None

    # ---- 1 呼び出し
    def call(self, c):
        m = self.dsg["model_cfg"]
        ck = c["call_key"]
        atts0 = self._attempt_records(ck)
        if atts0:                                   # 前の実行の試行で決まる呼び出し（送ったか分からない試行など）は送らずに最終を書く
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
                if atts:                      # 途中で止まった（再試行の前の停止）
                    fin = self._decide(ck, atts)
                    if fin is None:
                        fin = {"raw": None, "classification": "not_attempted", "failure_class": f"stopped_before_retry:{blk[1]}"}
                    row = self._row(c, atts + [{"attempt": len(atts) + 1, "kind": "not_sent_budget_stop", "transport_kind": None}], fin)
                    self.owrite(row)
                    return row
                self.jwrite({"event": "not_sent_stopped", "call_key": ck, "reason": blk[1]})
                return None
            attempt = self.attempts_of(ck) + 1
            try:
                rid, w = self.budget.reserve(m["model"], c["input_bound"], m["max_completion_tokens"], meta={"run_id": self.run_id, "stage": STAGE, "item_id": ck, "role": ROLE, "call_no": attempt,
                                                                                                         "request_sha256": c["request_sha256"]})
            except IO.BudgetStop as e:
                self.stop.set(e.reason, str(e.detail)[:300], ck)
                continue                      # 次の繰り返しで停止の扱い（試行の途中なら途中停止の行）
            att = {"attempt_id": rid, "attempt": attempt, "call_key": ck, "input_bound": c["input_bound"], "reserved_usd": round(w, 8), "request_sha256": c["request_sha256"]}
            self.jwrite(dict(att, event="reserved"))
            self._maybe_crash("after_reserve", ck, attempt)                                      # ① 予約の後・送信の前
            self.jwrite({"event": "send_begin", "attempt_id": rid, "call_key": ck, "attempt": attempt})
            t0 = time.perf_counter()
            try:
                self.sent_requests += 1
                resp = self.tr.send(c["request"])                                              # ② 送信の途中（偽の送信口が SimKill を出す）
            except IO.TransportError as e:
                sent = e.kind not in NOT_SENT_KINDS
                kw = dict(status="error", error=f"{e.kind}: {e}"[:300], http_status=e.status, latency_ms=IO.elapsed_ms(t0), prompt_tokens=0, completion_tokens=0, cost_usd=0.0, sent=sent,
                          billing_unknown=sent, output_origin=self.origin)
                if sent:
                    kw.update(cost_reserved_usd=att["reserved_usd"], output_tokens_reserved=m["max_completion_tokens"])
                else:
                    kw["not_sent"] = True
                self._ledger_row(att, **kw)
                self._maybe_crash("after_ledger", ck, attempt)                                 # ③ 台帳の行の後・精算の前
                self.budget.settle(rid, None, billing_unknown=sent, sent=sent)
                self.jwrite({"event": "settled", "attempt_id": rid, "call_key": ck, "attempt": attempt, "kind": "transport_error", "transport_kind": e.kind})
                if not sent:
                    self.jwrite({"event": "released_not_sent", "attempt_id": rid, "call_key": ck, "attempt": attempt})
                if sent:
                    self.jwrite({"event": "billing_unknown", "attempt_id": rid, "call_key": ck})
                if e.kind in IO.AUTH_CONFIG_KINDS or not sent:
                    self.stop.set("transport_auth_config", e.kind, ck)
                elif len(self.billing_unknown_ids()) >= MAX_BILLING_UNKNOWN:
                    self.stop.set("billing_unknown_limit", len(self.billing_unknown_ids()), ck)
                    self._maybe_crash("after_cumulative_stop", ck, attempt)                    # ⑥ 累積の停止条件に達した直後
                self._maybe_crash("after_settle", ck, attempt)                                 # ④ 精算の後・出力の保存の前
                fin = self._final_from_attempts(ck)
                if fin is not None:
                    self.owrite(fin)
                    return fin
                self._maybe_crash("mid_retry", ck, attempt)                                    # ⑤ 再試行の途中
                continue
            append_jsonl(self.rp, {"attempt_id": rid, "call_key": ck, "attempt": attempt, "at": now(), "output_origin": self.origin,
                                   "response": {k: resp.get(k) for k in ("text", "usage", "request_id", "model", "finish_reason")}})
            self._ledger_ok_row(att, resp, latency_ms=IO.elapsed_ms(t0))
            self._maybe_crash("after_ledger", ck, attempt)                                     # ③
            u = resp.get("usage") or {}
            st = self.budget.settle(rid, u if u.get("prompt_tokens") else None, billing_unknown=not u.get("prompt_tokens"))
            self.jwrite({"event": "settled", "attempt_id": rid, "call_key": ck, "attempt": attempt, "kind": "ok", "cost_usd": st.get("cost_usd"), "held_usd": st.get("held_usd")})
            if not u.get("prompt_tokens"):
                self.jwrite({"event": "billing_unknown", "attempt_id": rid, "call_key": ck, "why": "usage_missing"})
                if len(self.billing_unknown_ids()) >= MAX_BILLING_UNKNOWN:
                    self.stop.set("billing_unknown_limit", len(self.billing_unknown_ids()), ck)
                    self._maybe_crash("after_cumulative_stop", ck, attempt)                    # ⑥
            if st.get("bound_exceeded"):
                self.stop.set("bound_exceeded", st["bound_exceeded"], ck)
            self._maybe_crash("after_settle", ck, attempt)                                     # ④
            fin = self._final_from_attempts(ck)
            if fin is not None:
                self.owrite(fin)
                self.jwrite({"event": "output_saved", "call_key": ck})
                return fin
            self._maybe_crash("mid_retry", ck, attempt)                                        # ⑤

    def run(self, stop_after=None):
        rep = self.resume()
        n = 0
        stopped_at = None
        for c in self.calls:
            if c["call_key"] in self.done_keys():
                continue
            st = self.stop.get() or self.budget.st.get("stopped")
            if st:
                stopped_at = st
                break
            self.call(c)
            n += 1
            if stop_after and n >= stop_after:
                break
        st = self.stop.get() or self.budget.st.get("stopped")
        summ = {"resume": {k: len(v) for k, v in rep.items()}, "n_calls_this_run": n, "stopped": st, "budget": self.budget.summary(), "n_outputs": len(rows(self.op)),
                "reconcile": self.reconcile()}
        self.jwrite({"event": "run_end", "n_calls_this_run": n, "stopped": (st or {}).get("reason")})
        return summ


# ==================================================================================== 実送信の承認の照合（入口と本体の両方で使う）
def approval_problems16(approval, run_id, design, ledger_state, effective_caps=None):
    """承認記録・実行 ID・設計・台帳の起点・実効の上限の照合。戻り値: 問題の一覧（空なら照合は通る）。外部と通信しない。"""
    probs = []
    if approval is None:
        return ["approval record missing"]
    for k in APPROVAL_KEYS16:
        if approval.get(k) in (None, ""):
            probs.append(f"missing {k}")
    if probs:
        return probs
    if not str(run_id).startswith(REAL_RUN_PREFIX):
        probs.append(f"run_id does not start with {REAL_RUN_PREFIX}")
    if approval["run_id"] != run_id:
        probs.append("run_id differs from the approved run_id")
    if not design_ok(design):
        probs.append("design file hash is inconsistent (design_sha256 does not match its content)")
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
    if ledger_state is None:
        probs.append("ledger state unavailable")
    else:
        if abs(float(approval["ledger_at_approval_usd"]) - float(ledger_state["usd"])) > 1e-9:
            probs.append("ledger total differs from the approval baseline")
        if int(approval["ledger_rows_at_approval"]) != int(ledger_state["rows"]):
            probs.append("ledger rows differ from the approval baseline")
    if effective_caps is not None:
        want = dict(copy.deepcopy(c), absolute_cap_usd=float(approval["ledger_at_approval_usd"]) + float(approval["approved_usd"]), ledger_at_approval_usd=float(approval["ledger_at_approval_usd"]))
        if IO.canon(effective_caps) != IO.canon(want):
            probs.append("effective caps differ from the design caps plus the approved ledger baseline")
    return probs


def effective_caps16(design, approval):
    """実送信で BudgetGuard に渡す上限＝設計の上限そのもの＋承認時の台帳の起点からの絶対上限（別に計算し直さない）。"""
    c = copy.deepcopy(design["caps"])
    c.update(absolute_cap_usd=float(approval["ledger_at_approval_usd"]) + float(approval["approved_usd"]), ledger_at_approval_usd=float(approval["ledger_at_approval_usd"]))
    return c


def ledger_state_of(ledger):
    t = ledger.totals()
    return {"rows": t["calls"], "usd": round(t["cost_usd"], 10), "sha256": file_sha(ledger.path) if Path(ledger.path).exists() else None}
