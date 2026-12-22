"""送信口（pw-realport-v24、開発版・未採用）。realport23 と同じ処理・同じ制限で、応答の処理区分（service_tier）も返す。既定では送れない。realport23 は変えない。"""
from ..consensus_w22 import transport22 as T22
from ..consensus_w23 import realport23 as RP23

OFFICIAL24, LOOPBACK_AUTH24 = RP23.OFFICIAL23, RP23.LOOPBACK_AUTH23


class RealPort24(RP23.RealPort23):
    def __init__(self, mode, run_id, **kw):
        self._tier = None
        super().__init__(mode, run_id, **kw)
        self.name = f"openai-chat-v24（{mode}）"

    def _post(self, url, headers, payload, timeout):
        self._tier = None
        res = super()._post(url, headers, payload, timeout)
        self._tier = res.get("service_tier") if isinstance(res, dict) else None
        return res

    def send(self, request):
        self._tier = None
        r = super().send(request)
        return dict(r, service_tier=self._tier)


class FakePort24(T22.ChatPort22):
    """関数だけの偽の HTTP（無送信の確認用）。応答の処理区分も返す。"""

    def send(self, request):
        fn, box = self.http_fn, {}

        def f(*a, **kw):
            res = fn(*a, **kw)
            box["tier"] = res.get("service_tier") if isinstance(res, dict) else None
            return res
        self.http_fn = f
        try:
            r = super().send(request)
        finally:
            self.http_fn = fn
        return dict(r, service_tier=box.get("tier"))
