"""3役割（発話解釈・履歴候補選択・ペルソナ利用者）共通の OpenAI Chat Completions クライアントと費用台帳。

- 認証: 既存の .env を python-dotenv の load_dotenv(override=True) で読み、os.environ["OPENAI_API_KEY"] を使う。
  キーや .env の内容はログ・応答・台帳に出さない。
- 費用管理: 全役割・再試行・再起動をまたいで1つの台帳（JSONL, ファイルロック）に usage と推定費用を記録する。
  呼び出し前に「推定入力トークン×入力単価 ＋ 出力上限×出力単価」（最悪値）を足しても上限を超えないことを確認し、
  超える見込みなら呼ばない（BudgetExceeded）。費用のほか、呼び出し回数・出力トークン合計にも上限を設ける。
  推定費用は公式単価（config.api.pricing_per_1m）による概算で、請求額そのものではない。
  推論トークンは completion_tokens に含まれるものとして出力単価で数え、キャッシュ割引は考慮しない（保守的）。
"""
import fcntl
import json
import math
import os
import time
import urllib.error
import urllib.request
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import ledger_path


class BudgetExceeded(RuntimeError):
    pass


class APIError(RuntimeError):
    def __init__(self, code, message, status=None):
        super().__init__(message)
        self.code, self.status = code, status


_ENV_LOADED = False


def load_env():
    """利用者指定の方法で .env を読み込む（全起動経路で共通）。"""
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    try:
        from dotenv import load_dotenv
    except ImportError as e:      # 黙ってほかの方法に切り替えない
        raise APIError("env_unavailable", "python-dotenv が必要です（conda env master-moc で実行）") from e
    load_dotenv(override=True)
    _ENV_LOADED = True


def http_transport(url, headers, payload, timeout):
    if os.environ.get("PLAZA_API_DISABLED"):        # 無課金の作業中に実通信を止める（偽transportのテストには影響しない）
        raise APIError("not_configured", "PLAZA_API_DISABLED が設定されているため実APIを呼ばない")
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        raise APIError("http_error", f"HTTP {e.code}: {body}", status=e.code) from None


class Ledger:
    """プロセス間で共有する費用台帳（JSONL＋ファイルロック）。"""

    def __init__(self, path, api_cfg):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg = api_cfg

    @contextmanager
    def locked(self):
        lock = self.path.with_suffix(".lock")
        with open(lock, "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def records(self):
        if not self.path.exists():
            return []
        return [json.loads(l) for l in open(self.path, encoding="utf-8") if l.strip()]

    def totals(self, recs=None):
        recs = self.records() if recs is None else recs
        t = {"cost_usd": 0.0, "calls": 0, "output_tokens": 0, "by_phase": {}, "by_role": {}, "by_model": {}}
        for r in recs:
            # 課金の有無が不明な失敗は、呼び出し前の最悪値を cost_reserved_usd として総額に含める
            c = (r.get("cost_usd") or 0.0) + (r.get("cost_reserved_usd") or 0.0)
            t["cost_usd"] += c
            t["calls"] += 1
            t["output_tokens"] += (r.get("completion_tokens") or 0) + (r.get("output_tokens_reserved") or 0)
            for k, key in (("by_phase", "phase"), ("by_role", "role"), ("by_model", "model")):
                t[k][r.get(key)] = t[k].get(r.get(key), 0.0) + c
        return t

    def price(self, model):
        p = self.cfg["pricing_per_1m"].get(model)
        if p is None:
            raise BudgetExceeded(f"モデル {model} の単価が config.api.pricing_per_1m に無いため呼ばない")
        return p

    def estimate_cost(self, model, prompt_tokens, completion_tokens):
        p = self.price(model)
        return prompt_tokens * p["input"] / 1e6 + completion_tokens * p["output"] / 1e6

    def check(self, model, phase, est_input_tokens, max_output_tokens):
        """呼び出し前の上限確認（最悪値）。超える見込みなら BudgetExceeded。"""
        recs = self.records()
        t = self.totals(recs)
        worst = self.estimate_cost(model, est_input_tokens, max_output_tokens)
        lim = self.cfg
        if t["cost_usd"] + worst > lim["budget_usd_total"]:
            raise BudgetExceeded(f"総予算 {lim['budget_usd_total']} USD を超える見込み（使用 {t['cost_usd']:.4f} + 最悪 {worst:.4f}）")
        cap = lim.get("phase_caps_usd", {}).get(phase)
        if cap is not None and t["by_phase"].get(phase, 0.0) + worst > cap:
            raise BudgetExceeded(f"フェーズ {phase} の上限 {cap} USD を超える見込み")
        if t["calls"] + 1 > lim["max_calls_total"]:
            raise BudgetExceeded(f"呼び出し回数上限 {lim['max_calls_total']} に到達")
        if t["output_tokens"] + max_output_tokens > lim["max_output_tokens_total"]:
            raise BudgetExceeded(f"出力トークン合計上限 {lim['max_output_tokens_total']} を超える見込み")
        return worst

    def append(self, rec):
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def estimate_tokens(payload, bytes_per_token):
    """入力トークンの保守的な推定（UTF-8 バイト数 / bytes_per_token、メッセージごとの余裕を加算）。"""
    text = json.dumps(payload["messages"], ensure_ascii=False)
    return math.ceil(len(text.encode("utf-8")) / bytes_per_token) + 16 * len(payload["messages"])


class LLMClient:
    """役割ごとの設定（model, max_completion_tokens, reasoning_effort 等）で呼ぶ。phase は connectivity / evaluation 等。"""

    def __init__(self, config, role, transport=None, ledger=None, api_key=None, phase=None, model=None):
        self.api = config["api"]
        self.role = role
        self.rcfg = config["roles"][role]
        self.model = model or self.rcfg["model"]
        if not self.model:
            raise APIError("not_configured", f"役割 {role} のモデルが未設定（api_profiles を適用する）")
        self.phase = phase or self.api.get("phase", "unspecified")
        self.ledger = ledger or Ledger(ledger_path(config), self.api)
        self.transport = transport or http_transport
        self._api_key = api_key
        self.run_id = self.api.get("run_id") or "default"

    def _key(self):
        if self._api_key:
            return self._api_key
        load_env()
        key = os.environ.get(self.api.get("api_key_env", "OPENAI_API_KEY"))
        if not key:
            raise APIError("no_api_key", "OPENAI_API_KEY が設定されていません（.env を確認）")
        return key

    def build(self, messages):
        payload = {"model": self.model, "messages": messages,
                   "max_completion_tokens": self.rcfg["max_completion_tokens"]}
        if self.rcfg.get("json_mode", True):
            payload["response_format"] = {"type": "json_object"}
        if self.rcfg.get("reasoning_effort"):
            payload["reasoning_effort"] = self.rcfg["reasoning_effort"]
        if self.rcfg.get("temperature") is not None:
            payload["temperature"] = self.rcfg["temperature"]
        return payload

    def chat(self, messages, meta=None):
        """1回の呼び出し（再試行は呼び出し側）。戻り値 (content, usage_record)。"""
        payload = self.build(messages)
        est_in = estimate_tokens(payload, self.api["bytes_per_token_estimate"])
        with self.ledger.locked():
            worst = self.ledger.check(self.model, self.phase, est_in, self.rcfg["max_completion_tokens"])
        headers = {"Content-Type": "application/json", "Authorization": "Bearer " + self._key()}
        t0 = time.perf_counter()
        rec = {"ts": datetime.now(timezone.utc).isoformat(), "call_id": uuid.uuid4().hex[:12], "run_id": self.run_id,
               "phase": self.phase, "role": self.role, "model": self.model, "est_input_tokens": est_in,
               "max_completion_tokens": self.rcfg["max_completion_tokens"], "worst_case_usd": round(worst, 6),
               "reasoning_effort": self.rcfg.get("reasoning_effort"), **(meta or {})}
        try:
            res = self.transport(self.api["endpoint"], headers, payload, self.rcfg.get("timeout_seconds", 60))
        except APIError as e:
            rec.update(status="error", error=str(e)[:300], latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                       prompt_tokens=0, completion_tokens=0, cost_usd=0.0)
            if e.status is not None and e.status >= 500:
                rec.update(cost_reserved_usd=round(worst, 6), output_tokens_reserved=self.rcfg["max_completion_tokens"])
            with self.ledger.locked():
                self.ledger.append(rec)
            raise
        except Exception as e:
            rec.update(status="error", error=repr(e)[:300], latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                       prompt_tokens=0, completion_tokens=0, cost_usd=0.0, cost_reserved_usd=round(worst, 6),
                       output_tokens_reserved=self.rcfg["max_completion_tokens"])
            with self.ledger.locked():
                self.ledger.append(rec)
            raise
        u = res.get("usage") or {}
        pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
        details = u.get("completion_tokens_details") or {}
        content = ((res.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        finish = (res.get("choices") or [{}])[0].get("finish_reason")
        rec.update(status="ok", latency_ms=round((time.perf_counter() - t0) * 1000, 1), prompt_tokens=pt,
                   completion_tokens=ct, reasoning_tokens=details.get("reasoning_tokens"),
                   cached_tokens=(u.get("prompt_tokens_details") or {}).get("cached_tokens"),
                   cost_usd=round(self.ledger.estimate_cost(self.model, pt, ct), 6), finish_reason=finish,
                   response_model=res.get("model"), content_chars=len(content))
        if not pt:          # usage が返らない応答は実額が分からない
            rec.update(cost_reserved_usd=round(worst, 6), output_tokens_reserved=self.rcfg["max_completion_tokens"])
        with self.ledger.locked():
            self.ledger.append(rec)
        return content, rec
