"""pw-dev-v15 V15-4: I′ v15 単独の実LLM抽出診断の送信の経路（開発版）。今回は偽の送信口だけで確かめ、実送信はしない。

  - 凍結した旧スクリプト（v13・v14 などの analysis）を読み込まない（読み込み時に PLAZA_API_DISABLED を入れ直すため）。plaza_backend の
    consensus_pub.llm_io（予約・精算・承認の送信口）・llm_client（共有台帳）・consensus_w15（I′ v15 の指示と入力の検査）だけを使う。
  - 送信本文は公開の入力（protocol/diag15_inputs.json）と計画（protocol/diag15_plan.json）だけから作る。評価側の保存先は読まない。
  - 実送信（real）は、承認記録・実行の許可（PLAZA_STEP2_REAL_API=<run_id>）・設計の固定ハッシュ・PLAZA_API_DISABLED の解除がそろわないと
    送信口を作れない。今回は承認がないので、real は送信口を作る前に必ず止まる（make_real_transport が NotApproved を出す）。
  - 偽の送信（fake）は専用の模擬台帳（runs/<run>/send_fake/<場面>/fake_ledger.jsonl）だけへ書き、実際の API 台帳・既存の実験結果を変えない。

  コマンド: fake（偽の送信で経路を確かめる）・estimate（費用・試行・時間の見積り）・manifest（送信の設計を固定して保存）・real（今回は必ず止まる）
"""
import argparse
import copy
import hashlib
import json
import math
import os
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
REAL_MODE = sys.argv[1:2] == ["real"]
if not REAL_MODE:
    os.environ.setdefault("PLAZA_API_DISABLED", "1")

from plaza_backend import config as CFG  # noqa: E402
from plaza_backend import llm_client as LC  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w15 import support15 as S15  # noqa: E402

ROOT = HERE.parent.parent
OUT15 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v15"
PROT = OUT15 / "protocol"
RUN_ID = "pw-v15-20261221a"
RUN15 = OUT15 / "runs" / RUN_ID
FAKE_DIR = RUN15 / "send_fake"
SEND_VERSION = "pw-send-v15"
PHASE = "step2_pw_v15_iprime"
ROLE = "I_prime15"
STAGE = "pw_v15_diag"
REAL_RUN_PREFIX = "pw-i15-"
MODEL_CFG = {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low"}
PRICES = {"gpt-6.2-sol": {"input": 2.50, "output": 10.0}}        # 予約・精算・停止の判定（保守的: 入力は全て 30 分のキャッシュ書き込みの単価）
PRICE_STANDARD = {"input": 2.00, "cached_input": 0.10, "cache_write_30m": 2.50, "cache_write_12h": 5.00, "output": 10.00}
PRICING = {
    "version": "i15-conservative-cachewrite-v1",
    "rule": "予約・精算・停止判定とも、入力トークンは全て 30 分のキャッシュ書き込みの単価 $2.50/1M、出力（推論を含む completion_tokens 全て）は $10/1M で数える。キャッシュ読み取りの割引は使わない",
    "official": {"checked_at": "2026-12-21（JST）", "how": "公式の公開ページを読んだ（研究資料は送っていない。照会はモデル名だけ）",
                 "sources": ["https://developers.openai.com/api/docs/pricing", "https://developers.openai.com/api/docs/models/gpt-6.2-sol", "https://developers.openai.com/api/docs/guides/prompt-caching"],
                 "standard_short_context_per_1m": PRICE_STANDARD,
                 "long_context": "入力 272,000 トークン超の送信は、その送信の全入力・出力に長文脈の単価（入力 $4.00・出力 $15.00）。今回の入力長は対象外",
                 "page_last_updated": "3 ページとも更新日の表示なし",
                 "unconfirmed": ["推論トークンの課金の扱いは公式ページに明記がない（completion_tokens を全て出力単価で数える。保守側）",
                                 "reasoning_effort=low・max_completion_tokens・response_format=json_object は gpt-6.2-sol のモデルのページに記載がない（Chat Completions の対応は記載あり）。"
                                 "同じモデル・同じ送信形が過去の実送信（pw-r1-20261214a・pw-i3-20261215a）で受理された記録はあるが、今回の公式の確認ではない",
                                 "地域処理（データ所在地）の 10% 加算は 2026-03-05 以降に公開のモデルが対象と書かれているが、gpt-6.2-sol の公開日の記載はない。既定の送信先（api.openai.com）では地域処理を選ばない"]},
    "past_estimates_not_used": "v14 の 0.85・5.40 USD は過去の見積り（v14 の入力・発話数）で、この見積りには使わない",
}
RETRY = {"max_attempts_per_call": 2, "retry_on": ["transport_transient（timeout・接続断・5xx・429・408）", "format_invalid（JSON でない・必須の欄がない・打ち切り）", "no_response（空の応答）"],
         "no_retry_on": ["内容の不正解・空の根拠・保留（意味の結果）", "認証・設定の不備（その場で止める）"],
         "stop_on": ["transport_auth_config", f"課金不明の試行が run 全体で {2} 回", "予約の上界を実 usage が超えた（bound_exceeded）", "上限（金額・試行数・出力トークン）", "承認・許可の欠け"],
         "after_attempts": "最大試行の後も失敗した呼び出しは技術失敗（failure_class 付き）として記録し、次の呼び出しへ進む。内容の採点から除き、別に数える",
         "resume": "送信の途中で終わった試行（予約あり・精算なし）は送り直さない。台帳の行があれば実績で精算し、なければ予約額で留保して未確定として残す（出力は失われた技術失敗）"}
MAX_BILLING_UNKNOWN = 2
NOT_SENT_KINDS = ("not_configured", "no_api_key")


class ReuseRefused(RuntimeError):
    pass


class SimKill(BaseException):
    """偽の送信での中断の模擬（プロセスの停止に相当。例外処理で捕まえない）。"""


def now():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def sha_obj(o):
    return hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def sha_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def file_sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def rel(p):
    return str(Path(p).resolve().relative_to(ROOT))


def save_new(path, obj):
    """確定した出力は上書きしない。同じ内容なら same、違えば *.rerunN.json に保存する。"""
    path = Path(path)
    body = json.dumps(obj, ensure_ascii=False, indent=1) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(body, encoding="utf-8")
        return path, "new"
    if path.read_text(encoding="utf-8") == body:
        return path, "same"
    n = 1
    while path.with_name(f"{path.stem}.rerun{n}{path.suffix}").exists():
        n += 1
    p2 = path.with_name(f"{path.stem}.rerun{n}{path.suffix}")
    p2.write_text(body, encoding="utf-8")
    return p2, f"rerun{n}"


# ==================================================================================== 送信本文（公開の入力だけから）
def load_inputs(inputs_path=None, plan_path=None):
    ip, pp = Path(inputs_path or PROT / "diag15_inputs.json"), Path(plan_path or PROT / "diag15_plan.json")
    inp, plan = json.loads(ip.read_text(encoding="utf-8")), json.loads(pp.read_text(encoding="utf-8"))
    if plan["files"]["diag15_inputs.json"] != file_sha(ip):
        raise SystemExit("公開の入力のハッシュが計画と違う（条件の固定後に入力が変わった）")
    return inp, plan, {"inputs_sha256": file_sha(ip), "plan_sha256": file_sha(pp)}


def build_calls(inp, plan, model_cfg=None, system_prompt=None):
    model_cfg, system_prompt = model_cfg or MODEL_CFG, system_prompt or IP15.SYSTEM_PROMPT15
    by = {x["id"]: x for x in inp["items"]}
    calls = []
    for k, cid in enumerate(plan["order"]):
        x = by[cid]
        pay = IP15.build_user_payload15(x["utterance"], x["speaker"], x["base_proposal"], inp["vocab"], x["proposal_labels"], x["context"], x["object_labels"])
        IP15.check_payload15(pay)
        psha = sha_obj(pay)
        req = IO.build_chat_request(model_cfg, system_prompt, pay)
        calls.append({"call_key": cid, "order": k, "request": req, "request_sha256": sha_obj(req), "payload_sha256": psha, "payload_matches_fixed": psha == inp["payload_sha256"].get(cid),
                      "input_bound": IO.input_token_upper_bound(req), "bytes": len(json.dumps(req["messages"], ensure_ascii=False).encode("utf-8"))})
    return calls


CODE_FILES = (Path(__file__), HERE.parent / "plaza_backend/consensus_w15/iprime15.py", HERE.parent / "plaza_backend/consensus_pub/llm_io.py", HERE.parent / "plaza_backend/consensus_w15/support15.py")


def design(calls, hashes, caps, model_cfg=None, system_prompt=None):
    d = {"version": SEND_VERSION, "phase": PHASE, "role": ROLE, "stage": STAGE, "real_run_prefix": REAL_RUN_PREFIX, "model_cfg": model_cfg or MODEL_CFG, "prices_used_per_1m": PRICES, "pricing": PRICING,
         "retry": RETRY, "max_billing_unknown": MAX_BILLING_UNKNOWN, "iprime_version": IP15.IPRIME15_VERSION, "system_prompt15_sha256": sha_text(system_prompt or IP15.SYSTEM_PROMPT15),
         "inputs": hashes, "n_calls": len(calls), "order": [c["call_key"] for c in calls],
         "requests": [{"call_key": c["call_key"], "order": c["order"], "request_sha256": c["request_sha256"], "input_bound": c["input_bound"]} for c in calls],
         "code_sha256": {rel(p): file_sha(p) for p in CODE_FILES}, "caps": caps}
    d["design_sha256"] = sha_obj(d)
    return d


def env_fingerprint(ledger_path, transport_name, model_cfg=None):
    return {"model_cfg": model_cfg or MODEL_CFG, "ledger_path": str(Path(ledger_path).resolve()), "transport": transport_name, "python": sys.version.split()[0], "llm_io": IO.LLM_IO_VERSION}


def caps_of(approved_usd, n_calls, model_cfg=None, absolute_cap_usd=None, ledger_at_approval_usd=None):
    m = model_cfg or MODEL_CFG
    c = {"approved_usd": float(approved_usd), "max_attempts": RETRY["max_attempts_per_call"] * n_calls, "max_output_tokens": RETRY["max_attempts_per_call"] * n_calls * m["max_completion_tokens"],
         "per_call_output_cap": m["max_completion_tokens"], "prices": PRICES, "stop_on_bound_exceeded": True}
    if absolute_cap_usd is not None:
        c.update(absolute_cap_usd=float(absolute_cap_usd), ledger_at_approval_usd=float(ledger_at_approval_usd))
    return c


# ==================================================================================== 台帳へ試行ごとに 1 行
class LedgerTransport15:
    """共有台帳（実）または模擬台帳（偽）へ試行ごとに 1 行（ledger-row-v2 と同じ欄）。役割・段階は v15 の値。認証の情報は書かない。"""

    def __init__(self, inner, ledger, run_id, after_append=None):
        self.inner, self.ledger, self.run_id, self.after_append = inner, ledger, run_id, after_append
        self.name, self.real = inner.name, inner.real
        self._att = None

    def set_attempt(self, ctx):
        self._att = dict(ctx)

    def send(self, request):
        att, self._att = self._att or {}, None
        cfg = att["model_cfg"]
        pr = PRICES[cfg["model"]]
        cost = lambda pt, ct, p: round(pt * p["input"] / 1e6 + ct * p["output"] / 1e6, 10)  # noqa: E731
        rec = {"ts": IO.now_iso(), "call_id": att["attempt_id"], "attempt_id": att["attempt_id"], "ledger_row_rule": "ledger-row-v2", "run_id": self.run_id, "phase": PHASE, "role": ROLE,
               "model": cfg["model"], "est_input_tokens": att["input_bound"], "max_completion_tokens": cfg["max_completion_tokens"], "worst_case_usd": att["reserved_usd"],
               "reasoning_effort": cfg.get("reasoning_effort"), "request_sha256": att["request_sha256"], "attempt": att["attempt"], "stage": STAGE, "item_id": att["call_key"], "case_id": None,
               "condition": None, "variant": None, "turn": None, "person": None, "call_no": att["attempt"], "pricing_rule": PRICING["version"], "transport": self.inner.name}
        t0 = time.perf_counter()
        try:
            resp = self.inner.send(request)
        except IO.TransportError as e:
            sent = e.kind not in NOT_SENT_KINDS
            rec.update(status="error", error=f"{e.kind}: {e}"[:300], http_status=e.status, latency_ms=IO.elapsed_ms(t0), prompt_tokens=0, completion_tokens=0, cost_usd=0.0, sent=sent, billing_unknown=sent)
            if sent:
                rec.update(cost_reserved_usd=att["reserved_usd"], output_tokens_reserved=cfg["max_completion_tokens"])
            else:
                rec["not_sent"] = True
            self._append(rec)
            raise
        u = resp.get("usage") or {}
        pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
        rec.update(status="ok", latency_ms=IO.elapsed_ms(t0), prompt_tokens=pt, completion_tokens=ct, sent=True, reasoning_tokens=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                   cached_tokens=(u.get("prompt_tokens_details") or {}).get("cached_tokens"), cost_usd=cost(pt, ct, pr), cost_usd_standard_rate=cost(pt, ct, {"input": 2.0, "output": 10.0}),
                   finish_reason=resp.get("finish_reason"), response_model=resp.get("model"), content_chars=len(resp.get("text") or ""), billing_unknown=not pt, fake_usage=bool(u.get("fake")))
        if not pt:
            rec.update(cost_reserved_usd=att["reserved_usd"], output_tokens_reserved=cfg["max_completion_tokens"])
        self._append(rec)
        if self.after_append:
            self.after_append(att)
        return resp

    def _append(self, rec):
        IO._check_no_secrets(rec)
        with self.ledger.locked():
            with open(self.ledger.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")


# ==================================================================================== 実行（偽・実で共通）
class Runner:
    """呼び出しごとに 予約 → 送信 → 精算 → 出力の記録。記録は run_dir の journal.jsonl（試行）・outputs.jsonl（呼び出しの最終）・budget.json（上限）。"""

    def __init__(self, run_dir, dsg, calls, transport, ledger, caps, env_fp, output_origin, real=False):
        self.dir = Path(run_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.dsg, self.calls, self.tr, self.ledger, self.env_fp, self.origin, self.real = dsg, calls, transport, ledger, env_fp, output_origin, real
        self.jp, self.op, self.mp = self.dir / "journal.jsonl", self.dir / "outputs.jsonl", self.dir / "run_manifest.json"
        self.check_reuse()
        self.budget = IO.BudgetGuard(self.dir / "budget.json", caps, ledger_totals_fn=(ledger.totals if real else None))
        self.stopped = None

    # ---- 再利用の検査（入力・版・環境が違えば止める）
    def check_reuse(self):
        cur = {"design_sha256": self.dsg["design_sha256"], "inputs_sha256": self.dsg["inputs"]["inputs_sha256"], "plan_sha256": self.dsg["inputs"]["plan_sha256"],
               "env_fingerprint": self.env_fp, "env_fingerprint_sha256": sha_obj(self.env_fp), "output_origin": self.origin}
        if self.mp.exists():
            m = json.loads(self.mp.read_text(encoding="utf-8"))
            diff = [k for k in ("design_sha256", "inputs_sha256", "plan_sha256", "env_fingerprint_sha256", "output_origin") if m.get(k) != cur[k]]
            if diff:
                raise ReuseRefused(f"再開・再利用を拒否: {diff} が前の実行と違う（{self.dir.name}）")
        else:
            self.mp.write_text(json.dumps(dict(cur, created_at=now()), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        sha_by = {c["call_key"]: c["request_sha256"] for c in self.calls}
        for row in self.rows(self.op):
            if sha_by.get(row["call_key"]) != row["request_sha256"]:
                raise ReuseRefused(f"再利用を拒否: {row['call_key']} の送信本文が保存した出力と違う")

    @staticmethod
    def rows(p):
        if not Path(p).exists():
            return []
        with open(p, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]

    def jwrite(self, rec):
        rec = dict(rec, at=now())
        IO._check_no_secrets(rec)
        with open(self.jp, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def owrite(self, rec):
        IO._check_no_secrets(rec)
        with open(self.op, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # ---- 再開: 送信の途中で終わった試行を照合する（送り直さない）
    def resume_reconcile(self):
        lrows = {r.get("attempt_id"): r for r in self.ledger.records() if r.get("run_id") == self.dsg.get("run_id_for_ledger")}

        def lookup(aid):
            r = lrows.get(aid)
            if r is None:
                return None
            return {"prompt_tokens": r.get("prompt_tokens") or 0, "completion_tokens": r.get("completion_tokens") or 0, "billing_unknown": r.get("billing_unknown"), "not_sent": r.get("not_sent"),
                    "row_ref": aid}
        opened = {aid: o.get("meta", {}) for aid, o in self.budget.st["open"].items()}
        res = self.budget.reconcile_open_on_resume(lookup)
        done = {r["call_key"] for r in self.rows(self.op)}
        for kind in ("recovered_actual", "recovered_held", "uncertain_new"):
            for ent in res[kind]:
                aid = ent.get("attempt_id")
                key = (opened.get(aid) or {}).get("item_id")
                self.jwrite({"event": "resume_reconciled", "kind": kind, "attempt_id": aid, "call_key": key})
                if key and key not in done:
                    lost = {"recovered_actual": "lost_after_send_billed", "recovered_held": "lost_after_send_billing_unknown", "uncertain_new": "uncertain_send_held"}[kind]
                    self.owrite({"call_key": key, "request_sha256": (opened.get(aid) or {}).get("request_sha256"), "design_sha256": self.dsg["design_sha256"], "output_origin": self.origin,
                                 "attempts": [{"attempt_id": aid, "kind": "interrupted", "resume": kind}], "final": {"raw": None, "classification": "technical_failure", "failure_class": lost,
                                                                                                                   "detail": "送信の途中で中断。送り直さない（自動の再送なし）"},
                                 "counted_as_llm_success": False})
                    done.add(key)
                    if kind != "recovered_actual":
                        self.n_billing_unknown_add()
        if self.real:
            for u in self.budget.unreflected_uncertain():
                self.budget.mark_uncertain_reflected(u.get("attempt_id"), "fake_or_real_ledger_row_not_found; held in budget only")
        return res

    def n_billing_unknown(self):
        return sum(1 for r in self.rows(self.jp) if r.get("event") == "billing_unknown")

    def n_billing_unknown_add(self):
        self.jwrite({"event": "billing_unknown", "source": "resume"})

    # ---- 1 呼び出し
    def call(self, c):
        m = self.dsg["model_cfg"]
        attempts = []
        final = None
        for att in range(1, RETRY["max_attempts_per_call"] + 1):
            try:
                rid, w = self.budget.reserve(m["model"], c["input_bound"], m["max_completion_tokens"], meta={"run_id": self.dsg.get("run_id_for_ledger"), "stage": STAGE, "item_id": c["call_key"],
                                                                                                          "role": ROLE, "call_no": att, "request_sha256": c["request_sha256"]})
            except IO.BudgetStop as e:
                self.stopped = {"reason": e.reason, "detail": str(e.detail)[:300], "call_key": c["call_key"], "attempt": att}
                self.jwrite({"event": "budget_stop", "call_key": c["call_key"], "attempt": att, "reason": e.reason})
                attempts.append({"attempt": att, "kind": "not_sent_budget_stop", "reason": e.reason})
                final = final or {"raw": None, "classification": "not_attempted", "failure_class": "budget_stop:" + e.reason}
                break
            self.jwrite({"event": "started", "call_key": c["call_key"], "attempt": att, "attempt_id": rid, "request_sha256": c["request_sha256"], "reserved_usd": round(w, 8)})
            self.tr.set_attempt({"attempt_id": rid, "attempt": att, "call_key": c["call_key"], "model_cfg": m, "input_bound": c["input_bound"], "reserved_usd": round(w, 8),
                                 "request_sha256": c["request_sha256"]})
            try:
                resp = self.tr.send(c["request"])
            except IO.TransportError as e:
                sent = e.kind not in NOT_SENT_KINDS
                st = self.budget.settle(rid, None, billing_unknown=bool(e.billing_unknown), sent=sent)
                attempts.append({"attempt": att, "attempt_id": rid, "kind": "transport", "transport_kind": e.kind, "billing_unknown": bool(e.billing_unknown), "sent": sent, "settle": st.get("held_usd")})
                self.jwrite({"event": "settled", "call_key": c["call_key"], "attempt": att, "attempt_id": rid, "kind": "transport_error", "transport_kind": e.kind, "held_usd": st.get("held_usd")})
                final = {"raw": None, "classification": "technical_failure" if e.kind != "no_response" else "no_response", "error": {"kind": e.kind, "detail": str(e)[:200]}}
                if sent and (e.billing_unknown or st.get("held_usd")):
                    self.jwrite({"event": "billing_unknown", "call_key": c["call_key"], "attempt_id": rid})
                if e.kind in IO.AUTH_CONFIG_KINDS or not sent:
                    self.stopped = {"reason": "transport_auth_config", "call_key": c["call_key"], "transport_kind": e.kind}
                    break
                if self.n_billing_unknown() >= MAX_BILLING_UNKNOWN:
                    self.stopped = {"reason": "billing_unknown_limit", "call_key": c["call_key"], "n": self.n_billing_unknown()}
                    break
                if e.kind in IO.TRANSIENT_TRANSPORT_KINDS:
                    continue
                break
            usage = resp.get("usage")
            st = self.budget.settle(rid, usage)
            self.jwrite({"event": "settled", "call_key": c["call_key"], "attempt": att, "attempt_id": rid, "kind": "ok", "cost_usd": st.get("cost_usd"), "held_usd": st.get("held_usd")})
            text, fr = resp.get("text"), resp.get("finish_reason")
            entry = {"raw": text if text else None, "error": None if text else {"kind": "no_response", "detail": "空の応答"}}
            parsed, perr = IP15.parse15(text if text else None, fr)
            cls, _, detail = S15.classify_entry(entry if text else {"raw": None, "error": {"kind": "no_response"}})
            if perr is not None and cls not in ("format_invalid", "no_response"):
                cls = "format_invalid"
            final = {"raw": text, "finish_reason": fr, "parse_error": perr, "classification": cls, "detail": detail, "request_id": resp.get("request_id"), "response_model": resp.get("model"),
                     "field_gaps": S15.field_gaps(text) if perr is None else None}             # PH15-12: 欠けた欄（分類とは別）
            attempts.append({"attempt": att, "attempt_id": rid, "kind": "ok" if perr is None else ("format_invalid" if cls == "format_invalid" else "no_response"), "classification": cls})
            if not usage or not usage.get("prompt_tokens"):
                self.jwrite({"event": "billing_unknown", "call_key": c["call_key"], "attempt_id": rid, "why": "usage_missing"})
                if self.n_billing_unknown() >= MAX_BILLING_UNKNOWN:
                    self.stopped = {"reason": "billing_unknown_limit", "call_key": c["call_key"], "n": self.n_billing_unknown()}
            if st.get("bound_exceeded"):
                self.stopped = {"reason": "bound_exceeded", "call_key": c["call_key"]}
            if perr is None or self.stopped:
                break
        fails = [a for a in attempts if a["kind"] in ("transport", "format_invalid", "no_response")]
        tech = final["classification"] in ("technical_failure", "no_response", "format_invalid", "not_attempted")
        row = {"call_key": c["call_key"], "request_sha256": c["request_sha256"], "design_sha256": self.dsg["design_sha256"], "output_origin": self.origin, "attempts": attempts,
               "final": dict(final, failure_class=(final.get("failure_class") or (IO.classify_failure([{"kind": "transport" if a["kind"] == "transport" else "format_invalid", "transport_kind": a.get("transport_kind")}
                                                                                                        for a in fails]) if tech else None))),
               "counted_as_llm_success": (not tech) and self.origin == "real_llm"}
        if final["classification"] != "not_attempted":
            self.owrite(row)
        return row

    def run(self, stop_after=None):
        res = self.resume_reconcile()
        done = {r["call_key"] for r in self.rows(self.op)}
        n = 0
        for c in self.calls:
            if self.budget.st.get("stopped") and not self.stopped:
                self.stopped = dict(self.budget.st["stopped"], at_call=c["call_key"])
            if self.stopped:
                break
            if c["call_key"] in done:
                continue
            self.call(c)
            n += 1
            if stop_after and n >= stop_after:
                break
        summ = {"resume": {k: len(v) for k, v in res.items()}, "n_new_calls": n, "stopped": self.stopped, "budget": self.budget.summary(), "n_outputs": len(self.rows(self.op))}
        self.jwrite({"event": "run_end", "n_new_calls": n, "stopped": (self.stopped or {}).get("reason")})
        return summ


# ==================================================================================== 実送信の送信口（今回は作れない）
def make_real_transport(run_id, approval_path, design_sha256, http_fn=None, headers_fn=None):
    """承認記録・実行の許可・設計のハッシュ・PLAZA_API_DISABLED の解除がそろわなければ NotApproved。今回は承認がないので必ず止まる。"""
    if not str(run_id).startswith(REAL_RUN_PREFIX):
        raise IO.NotApproved(f"run_id は {REAL_RUN_PREFIX} で始めること")
    return IO.ApprovalGatedChatTransport(approval_path, run_id, design_sha256, http_fn=http_fn, headers_fn=headers_fn)


REAL_ENABLED = False      # 今回は承認がないので False のまま。True にするとコードのハッシュが変わり、設計（design15）の作り直しと承認記録の設計ハッシュの更新が要る


def run_real(run_id, approval_path, run_dir, http_fn=None, headers_fn=None, ledger_path=None):
    """実送信の本体（偽・実で共通の Runner）。承認記録の額・試行数・出力トークンで上限を作り、設計のハッシュを承認記録と照合する。
    台帳は共有台帳（ledger_path を省くと config の場所）。ledger_at_approval_usd＋approved_usd を台帳全体の絶対上限にする。
    送信口は make_real_transport（承認記録・実行の許可・設計のハッシュ・PLAZA_API_DISABLED の解除）。"""
    ap = IO.load_approval(approval_path)
    inp, plan, hashes = load_inputs()
    calls = build_calls(inp, plan)
    caps = caps_of(ap["approved_usd"], len(calls), absolute_cap_usd=float(ap["ledger_at_approval_usd"]) + float(ap["approved_usd"]), ledger_at_approval_usd=ap["ledger_at_approval_usd"])
    caps.update(max_attempts=min(caps["max_attempts"], int(ap["max_attempts"])), max_output_tokens=min(caps["max_output_tokens"], int(ap["max_output_tokens_total"])))
    dsg = design(calls, hashes, caps_of(ap["approved_usd"], len(calls)))
    dsg["run_id_for_ledger"] = run_id
    if ap.get("model") != MODEL_CFG["model"]:
        raise IO.NotApproved("承認記録のモデルが設計と違う")
    inner = make_real_transport(run_id, approval_path, dsg["design_sha256"], http_fn=http_fn, headers_fn=headers_fn)
    lp = Path(ledger_path) if ledger_path else real_ledger_path()
    ledger = LC.Ledger(lp, {"pricing_per_1m": PRICES})
    tr = LedgerTransport15(inner, ledger, run_id)
    r = Runner(run_dir, dsg, calls, tr, ledger, caps, env_fingerprint(lp, inner.name), "real_llm", real=True)
    return r, r.run()


def cmd_real(a):
    """今回の依頼では実送信・追加課金の承認がない。REAL_ENABLED=False の間は、承認記録の有無にかかわらず送信口を作る前に止める。"""
    if not REAL_ENABLED:
        raise SystemExit("実送信は今回の依頼の範囲外（承認なし。REAL_ENABLED=False）。承認記録・実行の許可・停止上限の決定の後、別の依頼で使う。送信は 0 回")
    run_real(a.run_id, a.approval, RUN15 / "send_real" / a.run_id)


# ==================================================================================== 偽の送信の場面
def _payload_of(request):
    return json.loads(request["messages"][1]["content"])


def hold_item(utterance):
    it = copy.deepcopy(I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(type="hold", span=utterance[: min(len(utterance), 12)], persistence="unknown")
    return it


def responder_mixed(script=None):
    """入力（送信本文）だけから応答を作る。期待は使わない。script: {順番: 種類}（1 呼び出しの試行ごとの順）。"""
    script = script or {}
    seen = {}

    def f(request, n):
        pay = _payload_of(request)
        u = pay["utterance"]
        k = seen[u] = seen.get(u, 0) + 1
        kind = script.get((u, k)) or script.get(("*", n)) or "structured"
        if kind == "structured":
            return IP15.mock_output([hold_item(u)])
        if kind == "empty":
            return IP15.mock_output([])
        if kind == "partial":
            it = hold_item(u)
            it.pop("persistence", None)
            it.pop("scope", None)
            return IP15.mock_output([it])
        if kind == "invalid":
            return '{"evidence": [ {"type": "hold", '
        if kind == "blank":
            return ""
        if kind == "timeout":
            raise IO.TransportError("timeout", "simulated timeout", billing_unknown=True)
        if kind == "http_5xx":
            raise IO.TransportError("http_5xx", "simulated 503", billing_unknown=True, status=503)
        if kind == "auth":
            raise IO.TransportError("http_4xx", "simulated 401", billing_unknown=False, status=401)
        if kind == "kill_before":
            raise SimKill("simulated kill before the response")
        raise ValueError(kind)
    return f


def scenario_dir(name):
    d = FAKE_DIR / name
    if not d.exists():
        return d
    n = 1
    while (FAKE_DIR / f"{name}.rerun{n}").exists():
        n += 1
    return FAKE_DIR / f"{name}.rerun{n}"


def real_ledger_path():
    env = os.environ.pop("PLAZA_API_LEDGER", None)
    try:
        cfg = CFG.load_config() if hasattr(CFG, "load_config") else None
        p = CFG.ledger_path(cfg) if cfg else None
    finally:
        if env is not None:
            os.environ["PLAZA_API_LEDGER"] = env
    return Path(p).resolve() if p else None


def run_fake(name, calls, dsg, script=None, caps=None, kill_after_ledger=None, usage_none=False, d=None, stop_after=None, model_cfg=None):
    d = d or scenario_dir(name)
    d.mkdir(parents=True, exist_ok=True)
    lp = d / "fake_ledger.jsonl"
    rp = real_ledger_path()
    if rp is not None and lp.resolve() == rp:
        raise SystemExit("模擬台帳が実際の API 台帳と同じ場所を指している")
    ledger = LC.Ledger(lp, {"pricing_per_1m": PRICES})
    inner = IO.FakeChatTransport(responder_mixed(script), usage_none=usage_none)

    def after(att):
        if kill_after_ledger and (att["call_key"], att["attempt"]) in kill_after_ledger:
            raise SimKill("simulated kill after the ledger row")
    tr = LedgerTransport15(inner, ledger, dsg["run_id_for_ledger"], after_append=after)
    env_fp = env_fingerprint(lp, inner.name, model_cfg)
    r = Runner(d, dsg, calls, tr, ledger, caps or dsg["caps"], env_fp, "fake_transport")
    killed = None
    try:
        summ = r.run(stop_after=stop_after)
    except SimKill as e:
        killed = str(e)
        summ = {"killed": killed, "budget": r.budget.summary(), "n_outputs": len(r.rows(r.op))}
    return d, r, inner, ledger, summ


def sent_counts(inner):
    out = {}
    for req in inner.sent:
        k = sha_obj(req)
        out[k] = out.get(k, 0) + 1
    return out


def ledger_vs_budget(ledger, budget):
    t = ledger.totals()
    b = budget.summary()
    return {"ledger_rows": t["calls"], "ledger_usd": round(t["cost_usd"], 8), "budget_attempts": b["attempts"], "budget_committed_usd": round(b["committed_usd"], 8),
            "match": t["calls"] == b["attempts"] and abs(t["cost_usd"] - b["committed_usd"]) < 1e-6}


def cmd_fake(a):
    t0 = time.time()
    rp = real_ledger_path()
    real_before = {"exists": bool(rp and rp.exists()), "sha256": file_sha(rp) if rp and rp.exists() else None, "rows": sum(1 for _ in open(rp, encoding="utf-8")) if rp and rp.exists() else None}
    inp, plan, hashes = load_inputs()
    calls = build_calls(inp, plan)
    caps = caps_of(a.cap, len(calls))
    dsg = design(calls, hashes, caps)
    dsg["run_id_for_ledger"] = "pw-v15-fake-20261221"
    keys = [c["call_key"] for c in calls]
    U = {c["call_key"]: _payload_of(c["request"])["utterance"] for c in calls}
    crit, out = {}, {}
    # --- 0 送信本文: 入力と期待の分離・仕様・版・経路
    src = Path(__file__).read_text(encoding="utf-8")
    bad_tokens = ["evaluator" + "_only", "diag15_" + "expected", "EXP" + "15-", "spatial_step2_pw_v15_" + "diag", "score" + "15"]
    req_text = json.dumps([c["request"] for c in calls], ensure_ascii=False)
    crit["送信本文は公開の入力だけから作る（このスクリプトは評価側の保存先・期待・採点を参照せず、本文に期待の識別子・評価側の欄がない）"] = \
        not any(t in src for t in bad_tokens) and not any(t in req_text for t in ("EXP" + "15-", "readings", "should_change", "should_keep", "\"gold\"", "expect_id"))
    import ast
    imports = sorted({(n.module or "") for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom)} | {al.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Import) for al in n.names})
    crit["凍結した旧スクリプト（analysis の spatial_step2_*）を読み込まない"] = not any(m.startswith("spatial_step2") for m in imports)
    sysp = {c["request"]["messages"][0]["content"] for c in calls}
    crit["全呼び出しで指示（I′ v15）・モデル設定・出力の形が設計と一致し、本文の入力が固定した公開の入力と同じ（payload のハッシュ）"] = \
        sysp == {IP15.SYSTEM_PROMPT15} and all(c["request"]["model"] == MODEL_CFG["model"] and c["request"]["max_completion_tokens"] == MODEL_CFG["max_completion_tokens"]
                                                and c["request"].get("reasoning_effort") == MODEL_CFG["reasoning_effort"] and c["request"]["response_format"] == {"type": "json_object"} for c in calls) \
        and all(c["payload_matches_fixed"] for c in calls) and len(calls) == plan["n_items"]
    out["requests"] = {"n": len(calls), "bytes_mean": round(statistics.mean(c["bytes"] for c in calls)), "bytes_max": max(c["bytes"] for c in calls), "input_bound_sum": sum(c["input_bound"] for c in calls),
                       "design_sha256": dsg["design_sha256"]}
    # --- 1 正常・空・一部欠落・形式不正・応答なし・通信の失敗（1 回）
    script = {}
    for i, k in enumerate(keys):
        u = U[k]
        m = i % 6
        if m == 1:
            script[(u, 1)] = "empty"
        elif m == 2:
            script[(u, 1)] = "partial"
        elif m == 3:
            script[(u, 1)] = "invalid"
        elif m == 4:
            script[(u, 1)] = "blank"
    script[(U[keys[5]], 1)] = "timeout"
    script[(U[keys[11]], 1)] = "invalid"
    script[(U[keys[11]], 2)] = "invalid"
    d1, r1, in1, lg1, s1 = run_fake("S1_mixed", calls, dsg, script)
    rows1 = r1.rows(r1.op)
    from collections import Counter
    cls1 = Counter(r["final"]["classification"] for r in rows1)
    out["S1_mixed"] = {"dir": rel(d1), "summary": s1, "classification": dict(cls1), "n_retried": sum(1 for r in rows1 if len(r["attempts"]) > 1), "ledger_vs_budget": ledger_vs_budget(lg1, r1.budget),
                       "failure_classes": dict(Counter(r["final"].get("failure_class") for r in rows1 if r["final"].get("failure_class")))}
    crit["S1: 60 呼び出し全てに最終の記録があり、正常・空の根拠・形式不正（再試行後も）を区別して記録する（一部欠落の扱いも記録）"] = \
        len(rows1) == len(calls) and cls1.get("structured", 0) > 0 and cls1.get("empty_evidence", 0) > 0 and cls1.get("format_invalid", 0) >= 1 and s1["stopped"] is None
    crit["S1: 形式不正・空の応答・通信の一時的な失敗は 1 回だけ再試行し、論理呼び出しあたり最大 2 試行"] = \
        all(len(r["attempts"]) <= 2 for r in rows1) and all(len(r["attempts"]) == 2 for r in rows1 if script.get((U[r["call_key"]], 1)) in ("invalid", "blank", "timeout")) \
        and all(len(r["attempts"]) == 1 for r in rows1 if script.get((U[r["call_key"]], 1)) in (None, "empty", "partial"))
    crit["S1: 予約・精算: 模擬台帳の行数＝試行数、模擬台帳の額（実績＋留保）＝予算の確定額、偽の usage は実績に数えない印つき"] = out["S1_mixed"]["ledger_vs_budget"]["match"] and all(r.get("fake_usage") for r in lg1.records() if r["status"] == "ok")
    fg = [r for r in rows1 if ((r["final"].get("field_gaps") or {}).get("n_items_with_gaps") or 0) > 0]
    out["S1_mixed"]["n_field_gaps"] = len(fg)
    crit["S1（事後追加 PH15-12）: 欄の欠けた根拠の応答（一部欠落）を、分類（構造化）とは別に欠けた欄として記録する（模擬の一部欠落の呼び出しと一致）"] = \
        {r["call_key"] for r in fg} == {k for k in keys if script.get((U[k], 1)) == "partial"}
    crit["S1: 偽の送信の出力は実LLM の成功に数えない（counted_as_llm_success=false、output_origin=fake_transport）"] = all(not r["counted_as_llm_success"] and r["output_origin"] == "fake_transport" for r in rows1)
    # --- 2 再実行で二重送信・二重適用しない（同じ入力・版・環境）
    _, r1b, in1b, _, s1b = run_fake("S1_mixed", calls, dsg, script, d=d1)
    crit["S2: 完了した run を同じ条件で再実行しても送信 0 回・出力の行は増えない（二重送信・二重適用なし）"] = len(in1b.sent) == 0 and len(r1b.rows(r1b.op)) == len(calls) and s1b["n_new_calls"] == 0
    # --- 3 再利用の拒否（入力・版・環境の違い）
    refused = {}
    inp2 = copy.deepcopy(inp)
    inp2["items"][0]["utterance"] += "（変更）"
    calls2 = build_calls(inp2, plan)
    for nm, kw in (("input_changed", {"calls": calls2, "dsg": dsg}), ("version_changed", {"calls": calls, "dsg": dict(dsg, design_sha256="x" + dsg["design_sha256"][1:])}),
                   ("env_changed", {"calls": calls, "dsg": dsg, "model_cfg": dict(MODEL_CFG, max_completion_tokens=1000)})):
        try:
            run_fake("S1_mixed", kw["calls"], kw["dsg"], script, d=d1, model_cfg=kw.get("model_cfg"))
            refused[nm] = False
        except ReuseRefused as e:
            refused[nm] = str(e)[:160]
    out["S3_reuse_refusal"] = refused
    crit["S3: 入力・版（設計のハッシュ）・環境（モデル設定）が違う再開・再利用を拒否する"] = all(bool(v) for v in refused.values())
    # --- 4 課金不明の停止
    sc4 = {(U[keys[2]], 1): "timeout", (U[keys[2]], 2): "http_5xx"}
    d4, r4, in4, lg4, s4 = run_fake("S4_billing_unknown_stop", calls, dsg, sc4)
    out["S4_billing_unknown_stop"] = {"dir": rel(d4), "stopped": s4["stopped"], "n_outputs": s4["n_outputs"], "held_usd": s4["budget"]["held_usd"], "ledger_vs_budget": ledger_vs_budget(lg4, r4.budget)}
    crit["S4: 課金不明の試行が run 全体で 2 回になったら止まり、以後は送らない（留保は予約額）"] = (s4["stopped"] or {}).get("reason") == "billing_unknown_limit" and len(in4.sent) == 4 \
        and s4["budget"]["held_usd"] > 0 and out["S4_billing_unknown_stop"]["ledger_vs_budget"]["match"]
    # --- 5 試行数・金額の上限
    d5, r5, in5, lg5, s5 = run_fake("S5_attempt_cap", calls, dsg, {}, caps=dict(caps, max_attempts=5))
    d5b, r5b, in5b, lg5b, s5b = run_fake("S5_usd_cap", calls, dsg, {}, caps=dict(caps, approved_usd=0.01))
    out["S5_caps"] = {"attempt_cap": {"stopped": s5["stopped"], "sent": len(in5.sent), "ledger_rows": lg5.totals()["calls"]}, "usd_cap": {"stopped": s5b["stopped"], "sent": len(in5b.sent), "ledger_rows": lg5b.totals()["calls"]}}
    crit["S5: 試行数の上限で 6 回目の前に止まり、金額の上限（最悪値の予約が超える）では 1 回も送らない"] = (s5["stopped"] or {}).get("reason") == "attempt_cap" and len(in5.sent) == 5 and lg5.totals()["calls"] == 5 \
        and (s5b["stopped"] or {}).get("reason") == "usd_cap" and len(in5b.sent) == 0 and lg5b.totals()["calls"] == 0
    # --- 6 中断と再開（台帳の行の後で停止・応答の前で停止）
    k_after, k_before = keys[3], keys[7]
    d6, r6, in6, lg6, s6a = run_fake("S6_interrupt_resume", calls, dsg, {}, kill_after_ledger={(k_after, 1)})
    sc6 = {(U[k_before], 1): "kill_before"}
    _, r6b, in6b, lg6b, s6b = run_fake("S6_interrupt_resume", calls, dsg, sc6, d=d6)
    _, r6c, in6c, lg6c, s6c = run_fake("S6_interrupt_resume", calls, dsg, {}, d=d6)
    rows6 = r6c.rows(r6c.op)
    allsent = sent_counts(in6) | {}
    for x in (in6b, in6c):
        for k, v in sent_counts(x).items():
            allsent[k] = allsent.get(k, 0) + v
    sha_of = {c["call_key"]: c["request_sha256"] for c in calls}
    st6 = {r["call_key"]: r["final"] for r in rows6}
    out["S6_interrupt_resume"] = {"dir": rel(d6), "first": {"killed": s6a.get("killed"), "n_outputs": s6a["n_outputs"]}, "second": {"killed": s6b.get("killed"), "resume": s6b.get("resume")},
                                  "third": {"resume": s6c.get("resume"), "n_outputs": s6c["n_outputs"], "stopped": s6c.get("stopped")},
                                  "after_ledger": st6.get(k_after), "before_response": st6.get(k_before), "max_sends_per_request": max(allsent.values()), "ledger_vs_budget": ledger_vs_budget(lg6c, r6c.budget)}
    crit["S6: 中断の後の再開で、送信の途中だった呼び出しを送り直さず（各本文の送信は 1 回まで）、台帳の行があれば実績で精算・なければ予約額で留保し、出力は技術失敗として残す"] = \
        s6a.get("killed") and s6b.get("killed") and allsent.get(sha_of[k_after]) == 1 and allsent.get(sha_of[k_before]) == 1 and max(allsent.values()) == 1 \
        and (st6.get(k_after) or {}).get("failure_class") == "lost_after_send_billed" and (st6.get(k_before) or {}).get("failure_class") == "uncertain_send_held" \
        and len(rows6) == len(calls) and len({r["call_key"] for r in rows6}) == len(calls)
    crit["S6: 再開の後も、予算の試行数＝送信の試行数、予算の確定額は模擬台帳の額以上（未確定の留保を含む）"] = \
        r6c.budget.summary()["attempts"] == sum(allsent.values()) and r6c.budget.summary()["committed_usd"] + 1e-9 >= lg6c.totals()["cost_usd"]
    # --- 7 認証・設定の不備はその場で止める
    d7, r7, in7, lg7, s7 = run_fake("S7_auth_stop", calls, dsg, {(U[keys[1]], 1): "auth"})
    crit["S7: 認証・設定の不備（401）は再試行せずに止める"] = (s7["stopped"] or {}).get("reason") == "transport_auth_config" and len(in7.sent) == 2
    # --- 8 承認がない時は実送信の送信口を作れない
    gate = {}
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        rid = REAL_RUN_PREFIX + "test"
        fake_http = lambda *a_, **k_: (_ for _ in ()).throw(AssertionError("must not be called"))  # noqa: E731
        hdr = lambda: {"Content-Type": "application/json"}  # noqa: E731
        os.environ.pop("PLAZA_STEP2_REAL_API", None)
        for nm, fn in (("no_approval_record", lambda: make_real_transport(rid, Path(td) / "none.json", dsg["design_sha256"], http_fn=fake_http, headers_fn=hdr)),
                       ("wrong_run_prefix", lambda: make_real_transport("pw-v15-x", Path(td) / "none.json", dsg["design_sha256"], http_fn=fake_http, headers_fn=hdr))):
            try:
                fn()
                gate[nm] = False
            except IO.NotApproved as e:
                gate[nm] = str(e)[:120]
        ap = Path(td) / "approval.json"
        ap.write_text(json.dumps({"approved_usd": 1, "approved_by": "test", "approved_at": "t", "quote": "test", "run_id_prefix": REAL_RUN_PREFIX, "design_sha256": dsg["design_sha256"],
                                  "ledger_at_approval_usd": 0, "max_attempts": 1, "max_output_tokens_total": 1, "model": MODEL_CFG["model"]}), encoding="utf-8")
        for nm, fn in (("permit_env_missing", lambda: make_real_transport(rid, ap, dsg["design_sha256"], http_fn=fake_http, headers_fn=hdr)),
                       ("design_mismatch", lambda: (os.environ.__setitem__("PLAZA_STEP2_REAL_API", rid), make_real_transport(rid, ap, "0" * 64, http_fn=fake_http, headers_fn=hdr))),
                       ("api_disabled_default_http", lambda: (os.environ.__setitem__("PLAZA_STEP2_REAL_API", rid), make_real_transport(rid, ap, dsg["design_sha256"])))):
            try:
                fn()
                gate[nm] = False
            except IO.NotApproved as e:
                gate[nm] = str(e)[:120]
            finally:
                os.environ.pop("PLAZA_STEP2_REAL_API", None)
    try:
        cmd_real(None)
        gate["cmd_real"] = False
    except SystemExit as e:
        gate["cmd_real"] = str(e)[:80]
    out["S8_approval_gate"] = gate
    # --- 10 実送信の本体（run_real）を偽の HTTP・一時の模擬台帳・模擬の承認記録で通す（承認の検査・上限・台帳の絶対上限・出所の印）
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        rid = REAL_RUN_PREFIX + "fake-wiring"
        led = td / "fake_shared_ledger.jsonl"
        if rp is not None and led.resolve() == rp:
            raise SystemExit("模擬台帳が実際の API 台帳と同じ場所を指している")
        ap = td / "approval.json"
        dsg_ap = design(calls, hashes, caps_of(1.0, len(calls)))
        ap.write_text(json.dumps({"approved_usd": 1.0, "approved_by": "fake", "approved_at": "fake", "quote": "fake", "run_id_prefix": REAL_RUN_PREFIX, "design_sha256": dsg_ap["design_sha256"],
                                  "ledger_at_approval_usd": 0.0, "max_attempts": 4, "max_output_tokens_total": 4 * MODEL_CFG["max_completion_tokens"], "model": MODEL_CFG["model"]}), encoding="utf-8")
        resp_text = IP15.mock_output([])

        def http_ok(endpoint, headers, body, timeout):
            assert "Authorization" not in json.dumps(body)
            return {"id": "fake-http", "model": body["model"], "choices": [{"message": {"content": resp_text}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 1000, "completion_tokens": 50, "completion_tokens_details": {"reasoning_tokens": 0}, "prompt_tokens_details": {"cached_tokens": 0}}}
        hdr = lambda: {"Content-Type": "application/json"}  # noqa: E731
        os.environ["PLAZA_STEP2_REAL_API"] = rid
        try:
            r10, s10 = run_real(rid, ap, td / "run", http_fn=http_ok, headers_fn=hdr, ledger_path=led)
            rows10 = r10.rows(r10.op)
            led10 = LC.Ledger(led, {"pricing_per_1m": PRICES}).records()
            try:
                ap2 = td / "approval_bad.json"
                ap2.write_text(json.dumps(dict(json.loads(ap.read_text(encoding="utf-8")), approved_usd=2.0)), encoding="utf-8")
                run_real(rid, ap2, td / "run_bad", http_fn=http_ok, headers_fn=hdr, ledger_path=led)
                bad_amount_refused = False
            except IO.NotApproved:
                bad_amount_refused = True
        finally:
            os.environ.pop("PLAZA_STEP2_REAL_API", None)
    out["S10_real_wiring_fake_http"] = {"stopped": s10["stopped"], "n_outputs": len(rows10), "ledger_rows": len(led10), "roles": sorted({x.get("role") for x in led10}), "phases": sorted({x.get("phase") for x in led10}),
                                        "origins": sorted({x["output_origin"] for x in rows10}), "amount_change_refused": bad_amount_refused}
    crit["S10: 実送信の本体を偽の HTTP で通すと、承認記録の試行数（4）で止まり、台帳の行（役割 I_prime15・段階）と出力が一致し、承認額を変えた承認記録は設計のハッシュの不一致で拒否する"] = \
        (s10["stopped"] or {}).get("reason") == "attempt_cap" and len(rows10) == 4 and len(led10) == 4 and out["S10_real_wiring_fake_http"]["roles"] == [ROLE] \
        and out["S10_real_wiring_fake_http"]["phases"] == [PHASE] and bad_amount_refused
    crit["S8: 承認記録・実行の許可・設計のハッシュ・送信禁止の解除のどれかが欠けると実送信の送信口を作れず、real コマンドは今回必ず止まる"] = all(bool(v) for v in gate.values())
    # --- 9 秘密情報・U10（記録の範囲）
    files = [p for p in FAKE_DIR.rglob("*") if p.is_file()]
    blob = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in files)
    crit["S9: 偽の送信の記録（台帳・試行・出力・予算）に認証の情報（Authorization・Bearer・sk-・API キーの欄）がない"] = not any(t in blob for t in ("Authorization", "Bearer ", "\"sk-", "OPENAI_API_KEY", "api_key"))
    rp_after = {"exists": bool(rp and rp.exists()), "sha256": file_sha(rp) if rp and rp.exists() else None, "rows": sum(1 for _ in open(rp, encoding="utf-8")) if rp and rp.exists() else None}
    crit["実際の API 台帳は変わらない（偽の送信は専用の模擬台帳だけへ書く）"] = rp_after == real_before and all((p.name != "api_ledger.jsonl") for p in files)
    out["real_ledger"] = {"path": rel(rp) if rp else None, "before": real_before, "after": rp_after}
    res = {"run_id": RUN_ID, "unit": "V15-4_send_fake", "kind": "send_path_fake（偽の送信口。実送信 0 回）", "api_calls": 0, "saved_at": now(), "send_version": SEND_VERSION,
           "code_sha256": dsg["code_sha256"], "results": out, "criteria": crit, "all_criteria_met": all(crit.values()), "sec": round(time.time() - t0, 1),
           "note": "偽の送信口の応答は送信本文（公開の入力）だけから作った模擬で、実LLM の出力・採点の対象ではない。usage も模擬（fake=true）"}
    p, how = save_new(RUN15 / "v4/v4_send_fake.json", res)
    progress_mark("V15-4_send_fake", res, [rel(p)])
    for k, v in crit.items():
        print(("OK  " if v else "NG  ") + k)
    print(rel(p), how)


# ==================================================================================== 見積り
def past_run_stats(run_id="pw-i3-20261215a"):
    """過去の同じモデル・同じ送信形の実送信（v5 の I′）の台帳の行から、実入力/上界の比・出力・時間を取る（読むだけ）。"""
    rp = real_ledger_path()
    rows = [json.loads(l) for l in open(rp, encoding="utf-8") if l.strip()] if rp and rp.exists() else []
    rows = [r for r in rows if r.get("run_id") == run_id and r.get("status") == "ok" and r.get("prompt_tokens")]
    if not rows:
        return None
    ratio = [r["prompt_tokens"] / r["est_input_tokens"] for r in rows if r.get("est_input_tokens")]
    ct = sorted(r["completion_tokens"] for r in rows)
    lat = sorted(r.get("latency_ms") or 0 for r in rows)
    q = lambda xs, p: xs[min(len(xs) - 1, int(math.ceil(p * len(xs))) - 1)]  # noqa: E731
    return {"run_id": run_id, "n_ok_rows": len(rows), "ratio_prompt_to_bound": {"mean": round(statistics.mean(ratio), 4), "max": round(max(ratio), 4)},
            "completion_tokens": {"mean": round(statistics.mean(ct), 1), "p95": q(ct, 0.95), "max": ct[-1]}, "latency_ms": {"mean": round(statistics.mean(lat)), "p95": q(lat, 0.95), "max": lat[-1]},
            "finish_length": sum(1 for r in rows if r.get("finish_reason") == "length")}


def cmd_estimate(a):
    t0 = time.time()
    inp, plan, hashes = load_inputs()
    calls = build_calls(inp, plan)
    n = len(calls)
    bounds = [c["input_bound"] for c in calls]
    st = past_run_stats()
    pc, ps = PRICES[MODEL_CFG["model"]], PRICE_STANDARD
    oc = MODEL_CFG["max_completion_tokens"]
    A = RETRY["max_attempts_per_call"]
    est = {"n_logical_calls": n, "max_attempts": A * n, "input_bound_tokens": {"sum": sum(bounds), "mean": round(statistics.mean(bounds)), "max": max(bounds)},
           "output_cap_per_call": oc, "model_cfg": MODEL_CFG, "past_run": st}
    if st:
        r_mean, r_max = st["ratio_prompt_to_bound"]["mean"], st["ratio_prompt_to_bound"]["max"]
        o_mean, o_p95 = st["completion_tokens"]["mean"], st["completion_tokens"]["p95"]
        ref = sum(b * r_mean for b in bounds) * ps["input"] / 1e6 + n * o_mean * ps["output"] / 1e6
        cons = (sum(b * r_max for b in bounds) * pc["input"] / 1e6 + n * o_p95 * pc["output"] / 1e6) * 1.2
        lat_mean, lat_p95 = st["latency_ms"]["mean"] / 1000, st["latency_ms"]["p95"] / 1000
        time_est = {"reference_sec": round(n * lat_mean), "conservative_sec": round(n * 1.2 * lat_p95), "max_attempts_sec": round(A * n * max(lat_p95, 60.0)),
                    "note": "逐次の送信。最大は全試行が 60 秒（送信口の既定のタイムアウト）か p95 の大きい方まで掛かった場合"}
    else:
        ref = cons = None
        time_est = None
    strict = sum(b * pc["input"] / 1e6 + oc * pc["output"] / 1e6 for b in bounds) * A
    est["cost_usd"] = {"reference": round(ref, 3) if ref is not None else None, "conservative": round(cons, 3) if cons is not None else None, "max_attempts_worst": round(strict, 3),
                       "definitions": {"reference": "過去の実送信の実入力/上界の比の平均×各本文の上界を標準の入力単価 $2.00、出力は過去の平均を $10.00。1 試行ずつ",
                                       "conservative": "比の最大×上界を保守的な入力単価 $2.50、出力は過去の p95 を $10.00、さらに再試行の余裕 20%",
                                       "max_attempts_worst": "全呼び出しが最大 2 試行、入力は本文の上界（UTF-8 バイト数＋余裕）全て、出力は上限 1,200 全てを保守的な単価で（予約の合計の最大）"}}
    rec_cap = math.ceil(max(cons or 0, 1.0) * 2 * 2) / 2 if cons else None
    est["stop_cap_proposal_usd"] = {"value": rec_cap, "rule": "保守の見積りの 2 倍を 0.5 ドル単位に切り上げ（最低 1 ドル）。予約は 1 試行ずつ（逐次）なので、上限が最大の総額より小さくても、実際の確定額が上限に近づくまで止まらない",
                                    "max_attempts_cap": A * n, "max_output_tokens_total": A * n * oc, "per_call_output_cap": oc, "billing_unknown_stop": MAX_BILLING_UNKNOWN,
                                    "status": "提案（未承認）。採否・額は利用者が決める"}
    est["time"] = time_est
    est["pricing"] = PRICING
    res = {"run_id": RUN_ID, "unit": "V15-4b_estimate", "kind": "estimate（送信 0 回）", "api_calls": 0, "saved_at": now(), "results": est, "sec": round(time.time() - t0, 1),
           "note": "実送信の結果ではない。過去の実送信（v5 の I′、同じモデル・同じ送信形）の台帳を読むだけで使い、台帳は変えない"}
    p, how = save_new(RUN15 / "v4/v4_estimate.json", res)
    progress_mark("V15-4b_estimate", res, [rel(p)])
    print(json.dumps(est["cost_usd"], ensure_ascii=False), json.dumps(est["stop_cap_proposal_usd"], ensure_ascii=False)[:300], json.dumps(time_est, ensure_ascii=False), rel(p), how)


def cmd_manifest(a):
    inp, plan, hashes = load_inputs()
    calls = build_calls(inp, plan)
    caps = caps_of(a.cap, len(calls))
    dsg = design(calls, hashes, caps)
    p, how = save_new(RUN15 / "send/design15.json", dsg)
    (p.parent / f"{p.stem}.sha256").write_text(f"{dsg['design_sha256']}  design_sha256 of {p.name}\n{file_sha(p)}  {p.name}\n", encoding="utf-8")
    print(rel(p), how, dsg["design_sha256"])


# ==================================================================================== 進捗（同じ鍵の進捗ファイルへ。評価側の情報は書かない）
def progress_mark(unit, res, outputs):
    import fcntl
    pp = RUN15 / "progress.json"
    with open(RUN15 / ".progress.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = json.loads(pp.read_text(encoding="utf-8"))
        u = d["units"].setdefault(unit, {"history": []})
        u["status"] = "done"
        u["history"].append({"at": now(), "status": "done"})
        u.update(updated_at=now(), outputs=[{"path": o} for o in outputs], api_calls=0, error=None, running=None,
                 criteria=({"n": len(res.get("criteria") or {}), "n_ok": sum(1 for v in (res.get("criteria") or {}).values() if v), "not_met": [k for k, v in (res.get("criteria") or {}).items() if not v]}
                           if res.get("criteria") else None), all_criteria_met=res.get("all_criteria_met"),
                 resume={"position": "完了。作り直す時はコマンドを実行する（出力は上書きせず *.rerunN.json）", "command": f"PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v15_send.py {unit.split('_')[-1] if unit != 'V15-4_send_fake' else 'fake'}"})
        tmp = pp.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(pp)
        fcntl.flock(lk, fcntl.LOCK_UN)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fake", "estimate", "manifest", "real"])
    ap.add_argument("--cap", type=float, default=8.0, help="偽の送信・設計の上限額（USD）。実送信の承認額ではない")
    ap.add_argument("--run-id", default=None, help="real のみ（pw-i15- で始める）")
    ap.add_argument("--approval", default=None, help="real のみ: 承認記録の JSON")
    a = ap.parse_args()
    {"fake": cmd_fake, "estimate": cmd_estimate, "manifest": cmd_manifest, "real": cmd_real}[a.cmd](a)


if __name__ == "__main__":
    main()
