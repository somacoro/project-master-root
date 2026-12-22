"""送信口（pw-realport-v23、開発版・未採用）。HTTP の送信・認証ヘッダー・失敗の分類を持つ。既定では送れない。

mode="real"     … 公式の送信先だけ。実の承認記録の照合（control23.approval_problems23）が全て合い、PLAZA_STEP2_REAL_API が実行 ID と一致し、PLAZA_API_DISABLED が未設定の時だけ作れる。送信のたびに環境と送信先をもう一度確かめる
mode="loopback" … 127.0.0.1 の試験用の受け手だけ。実際と同じ HTTP の処理（要求の符号化・ヘッダー・応答の復号・失敗の分類・タイムアウト）を、認証情報を読まずに確かめる。固定の試験用の値を認証の欄に入れる
SDK は使わない（暗黙の再試行がない）。転送（リダイレクト）は追わない（認証の欄を別の送信先へ渡さない・二重に送らない）。認証キーは送信の直前に環境から読み、保持・記録しない。
"""
import json
import os
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from ..consensus_pub import llm_io as IO
from ..consensus_w22 import transport22 as T22
from ..llm_client import APIError

OFFICIAL23 = "https://api.openai.com/v1/chat/completions"
LOOPBACK_AUTH23 = "Bearer loopback-check-only"
TIMEOUT23 = 180


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


def _error_fields(body):
    """4xx の応答から、原因の区分だけを取り出す（文章は残さない。認証の失敗の文には鍵の一部が入ることがある）。"""
    try:
        e = (json.loads(body) or {}).get("error") or {}
        return {k: (str(e.get(k))[:60] if e.get(k) is not None else None) for k in ("type", "code", "param")}
    except Exception:  # noqa: BLE001
        return {}


class RealPort23(T22.ChatPort22):
    def __init__(self, mode, run_id, endpoint=None, timeout=TIMEOUT23, check=None):
        if mode not in ("real", "loopback"):
            raise T22.NotConnected22(f"unknown port mode {mode}")
        self.mode, self.run_id, self.timeout, self.check = mode, run_id, timeout, check
        self.endpoint = OFFICIAL23 if mode == "real" else endpoint
        self.real = mode == "real"
        self.name = f"openai-chat-v23（{mode}）"
        self.http_fn, self.headers_fn, self.last_error, self.n_http = self._post, (self._real_headers if self.real else self._loop_headers), None, 0
        p = self._problems()
        if self.real:
            if check is None:
                p.append("承認の照合の関数がない")
            else:
                p += list(check())
        if p:
            raise T22.NotConnected22("; ".join(p[:6]))

    def _problems(self):
        if self.real:
            out = [] if self.endpoint == OFFICIAL23 else ["endpoint is not the official one"]
            if os.environ.get("PLAZA_STEP2_REAL_API") != self.run_id:
                out.append("PLAZA_STEP2_REAL_API is not set to this run_id")
            if os.environ.get("PLAZA_API_DISABLED"):
                out.append("PLAZA_API_DISABLED is set")
            return out
        u = urlparse(self.endpoint or "")
        return [] if u.scheme == "http" and u.hostname == "127.0.0.1" and u.port else ["loopback endpoint must be http://127.0.0.1:<port>"]

    @staticmethod
    def _loop_headers():
        return {"Content-Type": "application/json", "Authorization": LOOPBACK_AUTH23}

    @staticmethod
    def _real_headers():
        return IO.ApprovalGatedChatTransport._headers(None)

    def _post(self, url, headers, payload, timeout):
        bad = self._problems()                                      # 鍵の読み込み（.env）が環境を変えた時も含め、送る直前にもう一度確かめる
        if bad or url != self.endpoint or (not self.real and headers.get("Authorization") != LOOPBACK_AUTH23):
            raise APIError("not_configured", "; ".join(bad) or "endpoint or headers differ")
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        hs = [_NoRedirect()] + ([] if self.real else [urllib.request.ProxyHandler({})])
        self.last_error, self.n_http = None, self.n_http + 1
        try:
            with urllib.request.build_opener(*hs).open(req, timeout=timeout) as res:
                return json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            self.last_error = dict(_error_fields(e.read().decode("utf-8", "replace")), status=e.code)
            raise APIError("http_error", f"HTTP {e.code}", status=e.code) from None

    def send(self, request):
        t0 = time.time()
        r = super().send(request)
        return dict(r, latency_ms=round((time.time() - t0) * 1000, 1))
