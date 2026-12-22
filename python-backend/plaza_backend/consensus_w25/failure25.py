"""試行ごとの結果の区分（pw-failure-v25、開発版・未採用）。runner20.failure_detail は変えない。

v24 まで: 本文のない応答（no_output）を全て communication_failure としていた。応答を受信し、使用量も精算した「出力上限による打切り（推論だけで上限に達し、本文が空）」も通信失敗になっていた。
v25: 試行の記録の行（精算・留保・結果）だけから、受信したか・終了理由・本文の有無・検証の結果で分ける。記録の行の status は変えず、区分（failure_class）を足す。
  正常な空の抽出（構造化応答は有効で、根拠が 0 件）は失敗ではない（normal_empty）。意味の誤りはここでは判定せず、再試行の理由にもしない
"""
from . import FAILURE25_VERSION

# 区分: (説明, 応答を受信したか, 同じ論理呼び出しの中で送り直してよいか)
CLASSES25 = {
    "truncated_empty": ("出力上限による打切り（本文なし。推論が上限を使い切った場合を含む）", True, True),
    "truncated_partial": ("出力上限による打切り（本文が途中まで）", True, True),
    "empty_response": ("応答は受信したが本文が空（打切りではない）", True, True),
    "abnormal_finish": ("応答は受信したが、終了理由が通常（stop）でも打切り（length）でもない", True, True),
    "invalid_format": ("形式不正（JSON として読めない・決められた構造と違う）", True, True),
    "communication_failure": ("送信を始めた後の通信の失敗（応答なし。課金不明として留保し、送り直さない）", False, False),
    "rate_limited": ("429（課金不明として留保し、送り直さない）", False, False),
    "billing_unknown": ("応答は受信したが、使用量の欠落・矛盾で費用を確定できない（留保し、送り直さない）", True, False),
    "interrupted_unknown": ("送信を始めた後に中断し、応答が残っていない（留保し、送り直さない）", False, False),
    "auth_config": ("認証・設定・処理区分の異常（停止）", None, False),
    "approval_or_state": ("承認・条件・版・台帳の不一致（停止）", None, False),
    "budget_or_cap": ("費用・試行・入力の上界の停止", None, False),
    "boundary": ("情報境界の停止（送信前）", None, False),
    "internal_exception": ("内部処理の予期しない例外（停止）", None, False),
}
OK25 = ("ok", "normal_empty", "replayed")
HALT_CLASS25 = {"boundary_stop": "boundary", "approval_stop": "approval_or_state", "ledger_mismatch": "approval_or_state", "condition_mismatch": "approval_or_state", "cap_reached": "budget_or_cap", "budget_cap_reached": "budget_or_cap",
                "bound_exceeded": "budget_or_cap", "billing_unknown_limit": "billing_unknown", "transport_auth_config": "auth_config", "internal_exception": "internal_exception", "unhandled_exception": "internal_exception", "implementation_error": "internal_exception"}


def outcome_class25(status, error=None, why=None, http_status=None, halt=None):
    """一つの行の区分。区分できない時は None（黙って近い区分に入れない）。"""
    e, w = str(error or ""), str(why or "")
    if status == "no_output":
        return "truncated_empty" if e.endswith("finish_reason=length") else "empty_response"
    if status == "invalid_output":
        if e.startswith("finish_reason:"):
            return "truncated_partial" if e == "finish_reason:length" else "abnormal_finish"
        return "invalid_format"
    if status == "billing_unknown":
        if halt == "transport_auth_config":
            return "auth_config"
        if w == "send_begun_without_saved_response":
            return "interrupted_unknown"
        if w.startswith("transport:"):
            return "rate_limited" if http_status == 429 else "communication_failure"
        return "billing_unknown"
    if status == "internal_fault":
        return "internal_exception"
    return HALT_CLASS25.get(halt)


def attempts25(rows, call_id):
    """その論理呼び出しの試行ごとの記録（受信・終了理由・トークン・精算か留保・区分）。rows は試行の記録の行（v24 以前の記録も読める）。"""
    by = {}
    for r in rows:
        if r.get("call_id") == call_id and (r.get("attempt") or 0) >= 1:
            by.setdefault(r["attempt"], {}).setdefault(r.get("status"), r)
    out = []
    for a, v in sorted(by.items()):
        if "reserved" not in v and not any(s in v for s in ("no_output", "invalid_output", "ok", "internal_fault")):
            continue                                                     # 送信に至らなかった行（上限の停止・区切りの行）は試行に数えない
        acc = v.get("settled") or v.get("billing_unknown") or {}
        res = next((v[s] for s in ("ok", "internal_fault", "invalid_output", "no_output") if s in v), None)
        bu = v.get("billing_unknown")
        cls = None
        if bu is not None:
            cls = outcome_class25("billing_unknown", why=bu.get("why"), http_status=bu.get("http_status"), halt=bu.get("halt"))
        if res is not None and res["status"] != "ok" and (cls is None or cls == "billing_unknown"):
            c2 = outcome_class25(res["status"], error=res.get("error"), halt=res.get("halt"))
            cls = c2 if cls is None else cls                             # 課金不明の試行は、応答の形より留保を優先する（形は outcome に残る）
        elif cls is None and res is not None:
            cls = "ok"
        if acc.get("bound_exceeded") and cls != "auth_config":
            cls = "budget_or_cap"                                        # 使用量が送信前の上界を超えた試行（停止）
        out.append({"attempt": a, "failure_class": cls, "received": bool(acc.get("finish_reason") or res is not None), "finish_reason": acc.get("finish_reason"), "prompt_tokens": acc.get("prompt_tokens"), "completion_tokens": acc.get("completion_tokens"),
                    "reasoning_tokens": acc.get("reasoning_tokens"), "accounting": "settled" if "settled" in v else "held" if bu is not None else "released_not_sent" if "released_not_sent" in v else "open", "settled_usd": (v.get("settled") or {}).get("settled_usd"),
                    "held_usd": (bu or {}).get("held_usd"), "outcome": (res or {}).get("status"), "error": (res or {}).get("error") or (bu or {}).get("why")})
    return out


def call_failure25(rows, call_id):
    """論理呼び出しの失敗のまとめ。kind は、試行の区分が一つならその区分、違えば mixed（内訳は kinds）。応答を受信していれば communication_failure にはならない。"""
    at = attempts25(rows, call_id)
    ks = [x["failure_class"] for x in at if x["failure_class"] not in OK25 and x["accounting"] != "released_not_sent"]
    uniq = list(dict.fromkeys(ks))
    kind = "unknown" if not uniq or None in uniq else uniq[0] if len(uniq) == 1 else "mixed"
    return {"version": FAILURE25_VERSION, "kind": kind, "kinds": ks, "n_received": sum(1 for x in at if x["received"]), "attempts": at}


def evidence_class25(call_status, parsed, parse_error):
    """I′ の応答の区分: 失敗・正常な空・根拠あり。"""
    if call_status == "technical_failure" or parse_error or parsed is None:
        return "technical_failure"
    return "normal_empty" if len(parsed.get("evidence") or []) == 0 else "evidence"
