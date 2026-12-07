"""LLM 役割の送信・記録・上限（llm-io-v1、2026-12-07、v2.1 で追加）。今回は実 API を承認していない。

- 送信形: build_chat_request が実 API（Chat Completions）へ送る本文そのものを作る（system ＝役割のプロンプト、user ＝
  compact_role_input の JSON）。偽の送信口もこの本文を受け取り、記録する。費用の見積りはこの本文から行う（実際の送信形）。
- 送信口: NoNetworkTransport（送信しない）、FakeChatTransport（通信しない。応答・usage・失敗を決めて返す）、
  ApprovalGatedChatTransport（実 API。承認記録・実行の許可がそろわないと作れない。作れても PLAZA_API_DISABLED=1 では既存の
  http_transport が送信を拒む）。認証ヘッダーは送信の直前に作って捨て、記録へ入れない。
- 呼び出しの記録（CallLog）: 試行ごとに役割・各 ID・送った本文・応答・検証・誤り・request ID・時刻・usage・費用の推定・
  課金不明・再試行／中止／停止の理由を保存する。P の記録は利用者役・評価者側のファイルだけへ書き、支援側（I・G）の
  ファイルへは書かない。秘密情報らしい欄・値は書く前に拒否する。
- 上限（BudgetGuard）: 送信前に「推定入力×入力単価＋出力上限×出力単価」を予約し、上限（金額・試行数・出力トークン）を超えるなら
  送らない（BudgetStop）。応答の usage で精算し、usage が無い・課金不明の失敗は予約額を留保（使ったものとして数える）。状態は
  ファイルに保存し、再開しても上限・起点を変えない（変えようとすると CapsChanged）。対話全体の再実行も同じ状態で数える。

v2.2（2026-12-07、llm-io-v1.1。v1 の本文は step2_v2/v2_2/source_snapshot_v2_1/）:
- 失敗の分類（failure-class-v1、確認の前に固定）: 1呼び出しの全試行の失敗の種類から最終の分類を決める（classify_failure）。
  一時的な通信失敗（timeout・接続断・5xx・429・408）だけの呼び出しを transport_transient とし、認証・設定の不備（4xx・キー無し・
  未設定）が1つでもあれば transport_auth_config、通信と形式不正（不正 JSON・スキーマ違反）の混在は mixed_transport_format、
  形式不正だけは format_invalid、その他の送信口の例外は transport_other。対話全体の再実行の対象は transport_transient だけ。
- 予約の上界（bytes-upper-bound-v1）: input_token_upper_bound は送信本文の UTF-8 バイト数（バイト単位 BPE では1トークンが
  1バイト以上）＋メッセージごとに 16＋1送信 64 を入力トークンの上界とする。実 usage が予約を超えたら bound_exceeded で止める
  （caps の stop_on_bound_exceeded）。既定の推定（バイト/2.5）は見積りの典型値としてだけ使い、保証上界と呼ばない。
- 再開時の未確定の試行: hold_open_on_resume が、前の実行が送信の途中で終わった予約（送信の有無が分からない）を留保へ移し、
  一覧を返す（自動で送り直さない。呼び出し側が記録する）。
"""
import copy
import hashlib
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

LLM_IO_VERSION = "llm-io-v1.2"      # v1.2（12/7 v2.3）: 試行ID・試行ごとの精算記録・再開時の台帳照合（v1.1: 失敗の分類・予約の上界・再開時の未確定の試行）
FAILURE_CLASS_VERSION = "failure-class-v1"
RESERVATION_RULE_VERSION = "bytes-upper-bound-v1"
TRANSIENT_TRANSPORT_KINDS = ("timeout", "connection", "http_5xx", "http_429", "http_408")
AUTH_CONFIG_KINDS = ("http_4xx", "no_api_key", "not_configured", "env_unavailable", "auth")
SECRET_KEYS = ("authorization", "api_key", "apikey", "headers", "bearer", "openai_api_key", "x-api-key")


class TransportError(RuntimeError):
    """通信の失敗。billing_unknown=True は課金の有無が分からない失敗（タイムアウト・5xx・接続断）。"""

    def __init__(self, kind, message, billing_unknown=False, status=None, request_id=None):
        super().__init__(message)
        self.kind, self.billing_unknown, self.status, self.request_id = kind, billing_unknown, status, request_id


class BudgetStop(RuntimeError):
    def __init__(self, reason, detail):
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail = reason, detail


class CapsChanged(RuntimeError):
    pass


class NotApproved(RuntimeError):
    pass


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def build_chat_request(model_cfg, system_prompt, compact_input):
    """実 API へ送る本文（Chat Completions）。user は compact_role_input の JSON（キー順を固定）。"""
    req = {"model": model_cfg["model"],
           "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": canon(compact_input)}],
           "max_completion_tokens": int(model_cfg["max_completion_tokens"]), "response_format": {"type": "json_object"}}
    if model_cfg.get("reasoning_effort"):
        req["reasoning_effort"] = model_cfg["reasoning_effort"]
    return req


def estimate_input_tokens(request, bytes_per_token=2.5):
    """既存の保守的な推定（llm_client.estimate_tokens と同じ式: UTF-8 バイト数/2.5 ＋メッセージごとに 16）。"""
    import math
    text = json.dumps(request["messages"], ensure_ascii=False)
    return math.ceil(len(text.encode("utf-8")) / bytes_per_token) + 16 * len(request["messages"])


def input_token_upper_bound(request, per_message=16, per_request=64):
    """入力トークンの上界（bytes-upper-bound-v1）。バイト単位の BPE では各トークンが1バイト以上に対応するので、本文のトークン数は
    送信する messages の JSON（UTF-8）のバイト数を超えない。チャット形式の区切り（公開資料では1メッセージ数トークン）と見えない
    付加の余裕として、メッセージごとに 16、1送信に 64 を足す。この余裕を超える提供側の付加は残る不確実性として扱い、実 usage が
    上界を超えたら BudgetGuard が bound_exceeded で止める。"""
    text = json.dumps(request["messages"], ensure_ascii=False)
    return len(text.encode("utf-8")) + per_message * len(request["messages"]) + per_request


def classify_failure(attempts):
    """1呼び出しの全試行の失敗（[{"kind": "transport"|"format_invalid"|..., "transport_kind": ...}]）→ 最終の分類（failure-class-v1）。
    優先: transport_auth_config ＞ transport_other ＞ mixed_transport_format ＞ transport_transient／format_invalid。"""
    if not attempts:
        return "none"
    tk = [a.get("transport_kind") for a in attempts if a.get("kind") == "transport"]
    fmt = [a for a in attempts if a.get("kind") == "format_invalid"]
    if any(k in AUTH_CONFIG_KINDS for k in tk):
        return "transport_auth_config"
    if any(k not in TRANSIENT_TRANSPORT_KINDS for k in tk):
        return "transport_other"
    if tk and fmt:
        return "mixed_transport_format"
    if tk and len(tk) == len(attempts):
        return "transport_transient"
    if fmt and len(fmt) == len(attempts):
        return "format_invalid"
    return "other"


def _check_no_secrets(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in SECRET_KEYS:
                raise ValueError(f"secret-like key in call log: {path}.{k}")
            _check_no_secrets(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _check_no_secrets(v, f"{path}[{i}]")
    elif isinstance(obj, str) and (obj.startswith("Bearer ") or obj.startswith("sk-")):
        raise ValueError(f"secret-like value in call log at {path}")


# ------------------------------------------------------------------ 送信口
class NoNetworkTransport:
    name = "no-network"
    real = False

    def send(self, request):
        raise TransportError("not_configured", "LLM API calls are not approved in this phase; no transport is configured")


class FakeChatTransport:
    """通信しない送信口（無料確認用）。responder(request, n) が応答文を返すか TransportError を送出する。
    usage は送られた本文の推定入力と応答文の長さから作る（fake=True。実トークンではない）。usage_none=True で usage 無しの応答。"""
    name = "fake-chat"
    real = False

    def __init__(self, responder, usage_none=False):
        self.responder, self.usage_none = responder, usage_none
        self.sent = []

    def send(self, request):
        self.sent.append(copy.deepcopy(request))
        text = self.responder(request, len(self.sent))
        usage = None if self.usage_none else {"prompt_tokens": estimate_input_tokens(request), "completion_tokens": max(1, len(text) // 2),
                                               "completion_tokens_details": {"reasoning_tokens": 0},
                                               "prompt_tokens_details": {"cached_tokens": 0}, "fake": True}
        return {"text": text, "usage": usage, "request_id": f"fake-{uuid.uuid4().hex[:10]}", "model": request["model"],
                "finish_reason": "stop"}


def load_approval(path):
    p = Path(path)
    if not p.exists():
        raise NotApproved(f"approval record not found: {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def check_approval(approval, run_id, design_sha256):
    """実行の承認記録の検証。approved_usd・承認者・承認日・引用・run_id の接頭辞・設計の固定ハッシュ・台帳の起点がそろうこと。"""
    probs = []
    for k in ("approved_usd", "approved_by", "approved_at", "quote", "run_id_prefix", "design_sha256", "ledger_at_approval_usd",
              "max_attempts", "max_output_tokens_total", "model"):
        if approval.get(k) in (None, ""):
            probs.append(f"missing {k}")
    if not probs:
        if not str(run_id).startswith(approval["run_id_prefix"]):
            probs.append("run_id does not match the approved prefix")
        if approval["design_sha256"] != design_sha256:
            probs.append("design hash differs from the approved one")
    return probs


class ApprovalGatedChatTransport:
    """実 API の送信口。承認記録（approval_path）と実行の許可（環境変数 PLAZA_STEP2_REAL_API が run_id と一致）がそろわないと
    作れない（NotApproved）。既定の http_fn（llm_client.http_transport）は PLAZA_API_DISABLED=1 でも送信を拒む。
    認証キーは送信のたびに環境から読み、ヘッダーは記録しない。今回は承認記録が無いので作れない。"""
    name = "openai-chat-gated"
    real = True

    def __init__(self, approval_path, run_id, design_sha256, endpoint="https://api.openai.com/v1/chat/completions", http_fn=None,
                 timeout=60, headers_fn=None):
        from ..llm_client import http_transport
        self.approval = load_approval(approval_path)
        probs = check_approval(self.approval, run_id, design_sha256)
        if os.environ.get("PLAZA_STEP2_REAL_API") != run_id:
            probs.append("PLAZA_STEP2_REAL_API is not set to this run_id")
        self.http_fn = http_fn or http_transport
        if self.http_fn is http_transport and os.environ.get("PLAZA_API_DISABLED") == "1":
            probs.append("PLAZA_API_DISABLED=1")
        if probs:
            raise NotApproved("; ".join(probs))
        self.endpoint, self.timeout, self.run_id = endpoint, timeout, run_id
        self.headers_fn = headers_fn or self._headers       # 試験では .env を読まない headers_fn を渡す

    def _headers(self):
        from ..llm_client import load_env
        load_env()
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise TransportError("no_api_key", "OPENAI_API_KEY is not set", billing_unknown=False)
        return {"Content-Type": "application/json", "Authorization": "Bearer " + key}

    def send(self, request):
        from ..llm_client import APIError
        try:
            res = self.http_fn(self.endpoint, self.headers_fn(), request, self.timeout)
        except APIError as e:
            st = e.status
            kind = ("http_5xx" if st and st >= 500 else "http_429" if st == 429 else "http_408" if st == 408 else "http_4xx" if st
                    else e.code)
            raise TransportError(kind, str(e)[:300], billing_unknown=bool(st and (st >= 500 or st == 408)), status=st) from None
        except TransportError:
            raise
        except (TimeoutError, OSError) as e:     # タイムアウト・接続断（urllib.error.URLError は OSError）。課金の有無は不明として留保
            kind = "timeout" if isinstance(e, TimeoutError) or "timed out" in str(e) else "connection"
            raise TransportError(kind, f"{type(e).__name__}: {e}"[:300], billing_unknown=True) from None
        except Exception as e:      # noqa: BLE001  その他（応答の復号の失敗等）。課金不明として留保し、一時的な通信失敗には数えない
            raise TransportError("transport_exception", f"{type(e).__name__}: {e}"[:300], billing_unknown=True) from None
        ch = (res.get("choices") or [{}])[0]
        return {"text": (ch.get("message") or {}).get("content") or "", "usage": res.get("usage"), "request_id": res.get("id"),
                "model": res.get("model"), "finish_reason": ch.get("finish_reason")}


# ------------------------------------------------------------------ 呼び出しの記録
class CallLog:
    """試行ごとの記録。P と E の記録は pe_path、I・G の記録は support_path（P の本文・私的メモを支援側へ書かない）。"""
    PE_ROLES = ("P", "E")

    def __init__(self, support_path, pe_path):
        self.paths = {"support": Path(support_path), "pe": Path(pe_path)}
        for p in self.paths.values():
            p.parent.mkdir(parents=True, exist_ok=True)
        self.n = {"support": 0, "pe": 0}

    def write(self, rec):
        side = "pe" if rec.get("role") in self.PE_ROLES else "support"
        rec = dict(rec, log_version=LLM_IO_VERSION, side=side)
        _check_no_secrets(rec)
        with open(self.paths[side], "a", encoding="utf-8") as f:
            f.write(canon(rec) + "\n")
        self.n[side] += 1
        return side


# ------------------------------------------------------------------ 上限
class BudgetGuard:
    """送信前の予約・usage での精算・課金不明の留保・停止・再開（状態はファイル）。

    caps: approved_usd（この枠の上限）、max_attempts（全役割・全再試行・対話の再実行を含む送信の試行数）、
          max_output_tokens（出力上限の予約と実出力の合計）、per_call_output_cap、prices {model: {input, output}}、
          real_mode の場合は ledger_at_approval_usd（承認時の台帳の額。再開で動かさない）と absolute_cap_usd。"""

    def __init__(self, state_path, caps, ledger_totals_fn=None):
        self.path = Path(state_path)
        self.caps = copy.deepcopy(caps)
        self.ledger_totals_fn = ledger_totals_fn
        if self.path.exists():
            st = json.loads(self.path.read_text(encoding="utf-8"))
            if canon(st["caps"]) != canon(self.caps):
                raise CapsChanged("resume must use the same caps and ledger start; refusing to change them")
            self.st = st
            self.st["resumed"] = self.st.get("resumed", 0) + 1
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.st = {"budget_version": "budget-guard-v1", "caps": self.caps, "spent_usd": 0.0, "held_usd": 0.0, "attempts": 0,
                       "output_tokens": 0, "open": {}, "stopped": None, "resumed": 0, "events": 0, "created_at": now_iso()}
        self._save()

    def _save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.st, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def price(self, model):
        p = self.caps["prices"].get(model)
        if p is None:
            raise BudgetStop("no_price", f"no price for model {model}")
        return p

    def worst(self, model, est_in, out_cap):
        p = self.price(model)
        return est_in * p["input"] / 1e6 + out_cap * p["output"] / 1e6

    def committed_usd(self):
        return self.st["spent_usd"] + self.st["held_usd"] + sum(o["usd"] for o in self.st["open"].values())

    def reserve(self, model, est_in, out_cap, meta=None):
        c = self.caps
        if self.st["stopped"]:
            raise BudgetStop("already_stopped", self.st["stopped"])
        if out_cap > c["per_call_output_cap"]:
            raise BudgetStop("output_cap_too_large", f"{out_cap} > {c['per_call_output_cap']}")
        w = self.worst(model, est_in, out_cap)
        open_out = sum(o["out"] for o in self.st["open"].values())
        reason = None
        if self.committed_usd() + w > c["approved_usd"] + 1e-12:
            reason = ("usd_cap", f"committed {self.committed_usd():.6f} + worst {w:.6f} > {c['approved_usd']}")
        elif self.st["attempts"] + 1 > c["max_attempts"]:
            reason = ("attempt_cap", f"{self.st['attempts']} + 1 > {c['max_attempts']}")
        elif self.st["output_tokens"] + open_out + out_cap > c["max_output_tokens"]:
            reason = ("output_token_cap", f"{self.st['output_tokens']} + {open_out} + {out_cap} > {c['max_output_tokens']}")
        elif self.ledger_totals_fn is not None:
            t = self.ledger_totals_fn()
            if t["cost_usd"] + w > c["absolute_cap_usd"] + 1e-12:
                reason = ("ledger_absolute_cap", f"ledger {t['cost_usd']:.6f} + worst {w:.6f} > {c['absolute_cap_usd']}")
        if reason:
            self.st["stopped"] = {"reason": reason[0], "detail": reason[1], "at": now_iso(), "meta": meta}
            self._save()
            raise BudgetStop(*reason)
        rid = uuid.uuid4().hex[:12]
        keep = ("run_id", "stage", "item_id", "case_id", "condition", "variant", "turn", "person", "role", "call_no", "request_sha256")
        self.st["open"][rid] = {"usd": round(w, 8), "out": out_cap, "model": model, "in": est_in, "at": now_iso(),
                                "meta": {k: (meta or {}).get(k) for k in keep if (meta or {}).get(k) is not None}}
        self.st["attempts"] += 1
        self.st["events"] += 1
        self._save()
        return rid, w

    def settle(self, rid, usage=None, billing_unknown=False, sent=True, settle_kind=None):
        """精算。usage があれば実額（キャッシュ割引は使わない保守的な額）、無い・課金不明なら予約額を留保。未送信なら解放。"""
        o = self.st["open"].pop(rid)
        p = self.price(o["model"])
        rec = {"reserved_usd": o["usd"]}
        kind = None
        if not sent:
            self.st["attempts"] -= 1        # 送らなかった試行は数えない（送信前の例外）
            rec.update(cost_usd=0.0, held_usd=0.0)
            kind = "released_not_sent"
        elif usage and usage.get("prompt_tokens") and not billing_unknown:
            pt, ct = usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
            cost = pt * p["input"] / 1e6 + ct * p["output"] / 1e6
            self.st["spent_usd"] += cost
            self.st["output_tokens"] += ct
            rec.update(cost_usd=round(cost, 8), held_usd=0.0, prompt_tokens=pt, completion_tokens=ct)
            kind = "actual"
            if self.caps.get("stop_on_bound_exceeded") and (("in" in o and pt > o["in"]) or ct > o["out"]):
                ex = {"reserved_input_tokens": o.get("in"), "prompt_tokens": pt, "reserved_output_tokens": o["out"],
                      "completion_tokens": ct, "at": now_iso()}
                self.st.setdefault("bound_exceeded", []).append(ex)
                self.st["stopped"] = {"reason": "bound_exceeded", "detail": ex, "at": now_iso(), "meta": o.get("meta")}
                rec["bound_exceeded"] = ex
        else:
            self.st["held_usd"] += o["usd"]
            self.st["output_tokens"] += o["out"]
            rec.update(cost_usd=None, held_usd=o["usd"], billing_unknown=True)
            kind = "held"
        # v2.3: 試行ごとの精算の記録（試行ID＝予約ID）。再開時の照合と、送信記録・共有台帳との試行単位の突き合わせに使う
        self.st.setdefault("settled", {})[rid] = dict(rec, kind=settle_kind or kind, reserved_output_tokens=o["out"],
                                                      reserved_input_tokens=o.get("in"), model=o["model"], meta=o.get("meta"),
                                                      settled_at=now_iso())
        self.st["events"] += 1
        self._save()
        return rec

    def hold_open_on_resume(self):
        """再開時: 前の実行で予約したまま精算されなかった試行（送信の途中で終わった。送信・課金の有無が分からない）を、予約額のまま
        留保へ移し、出力上限も使ったものとして数える。送り直しはしない。戻り値は移した試行の一覧（呼び出し側が記録する）。"""
        moved = []
        for rid in sorted(self.st["open"]):
            o = self.st["open"].pop(rid)
            self.st["held_usd"] += o["usd"]
            self.st["output_tokens"] += o["out"]
            ent = {"reservation_id": rid, "reserved_usd": o["usd"], "reserved_output_tokens": o["out"], "reserved_input_tokens": o.get("in"),
                   "model": o["model"], "reserved_at": o.get("at"), "meta": o.get("meta"), "held_at": now_iso(),
                   "status": "uncertain_send_held", "note": "interrupted in flight; not resent automatically; held at the reserved amount"}
            self.st.setdefault("uncertain", []).append(ent)
            moved.append(ent)
        if moved:
            self.st["events"] += 1
            self._save()
        return moved

    def reconcile_open_on_resume(self, lookup):
        """v2.3 再開時の照合。前の実行で予約したまま精算されなかった試行（試行ID＝予約ID）ごとに、共有台帳などの外部記録を
        lookup(attempt_id) で引く（戻り値: 確定した記録の辞書か None）。
          - 実績（usage あり）があれば、その実績で精算する（kind=recovered_actual。送り直さない・予約額で二重に留保しない）
          - 課金不明の記録（usage 無し・通信失敗の留保）があれば、予約額で留保として精算する（kind=recovered_held）
          - 記録が無ければ、送信・課金の有無が分からないので予約額のまま留保し、未確定として残す（kind=uncertain_held。
            共有台帳への反映は呼び出し側が行い mark_uncertain_reflected で印を付ける。反映の前に中断しても、印の無い留保を
            次の再開で反映し直す）
        戻り値: {"recovered_actual": [...], "recovered_held": [...], "uncertain_new": [...]}"""
        out = {"recovered_actual": [], "recovered_held": [], "uncertain_new": []}
        for rid in sorted(self.st["open"]):
            row = lookup(rid)
            o = self.st["open"][rid]
            if row is not None and (row.get("prompt_tokens") or 0) > 0 and not row.get("billing_unknown"):
                rec = self.settle(rid, {"prompt_tokens": row["prompt_tokens"], "completion_tokens": row.get("completion_tokens") or 0},
                                  settle_kind="recovered_actual")
                out["recovered_actual"].append(dict(rec, attempt_id=rid, source_row=row.get("row_ref")))
            elif row is not None and row.get("not_sent"):
                rec = self.settle(rid, None, sent=False, settle_kind="recovered_not_sent")
                out["recovered_held"].append(dict(rec, attempt_id=rid, source_row=row.get("row_ref")))
            elif row is not None:
                rec = self.settle(rid, None, billing_unknown=True, settle_kind="recovered_held")
                out["recovered_held"].append(dict(rec, attempt_id=rid, source_row=row.get("row_ref")))
            else:
                self.st["open"].pop(rid)
                self.st["held_usd"] += o["usd"]
                self.st["output_tokens"] += o["out"]
                ent = {"reservation_id": rid, "attempt_id": rid, "reserved_usd": o["usd"], "reserved_output_tokens": o["out"],
                       "reserved_input_tokens": o.get("in"), "model": o["model"], "reserved_at": o.get("at"), "meta": o.get("meta"),
                       "held_at": now_iso(), "status": "uncertain_send_held", "ledger_reflected": False,
                       "note": "interrupted in flight and no external record found; not resent automatically; held at the reserved amount"}
                self.st.setdefault("uncertain", []).append(ent)
                self.st.setdefault("settled", {})[rid] = {"kind": "uncertain_held", "reserved_usd": o["usd"], "held_usd": o["usd"],
                                                          "cost_usd": None, "billing_unknown": True, "reserved_output_tokens": o["out"],
                                                          "reserved_input_tokens": o.get("in"), "model": o["model"], "meta": o.get("meta"),
                                                          "settled_at": now_iso()}
                out["uncertain_new"].append(ent)
        if out["uncertain_new"]:
            self.st["events"] += 1
            self._save()
        return out

    def unreflected_uncertain(self):
        return [u for u in self.st.get("uncertain", []) if u.get("ledger_reflected") is False]

    def mark_uncertain_reflected(self, rid, how):
        for u in self.st.get("uncertain", []):
            if u.get("attempt_id", u.get("reservation_id")) == rid:
                u["ledger_reflected"] = True
                u["ledger_reflection"] = how
        self.st["events"] += 1
        self._save()

    def summary(self):
        return {k: (round(v, 6) if isinstance(v, float) else copy.deepcopy(v)) for k, v in self.st.items() if k not in ("open", "settled")} | \
            {"open_reservations": len(self.st["open"]), "committed_usd": round(self.committed_usd(), 6),
             "settled_attempts": len(self.st.get("settled", {}))}


def sha256_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def elapsed_ms(t0):
    return round((time.perf_counter() - t0) * 1000, 1)
