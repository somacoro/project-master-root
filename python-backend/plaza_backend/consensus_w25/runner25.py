"""対話の実行処理（pw-runner-v25、開発版・未採用）。runner24 を継承し、失敗の区分だけを差し替える（対話の順番・終了判定・提案・保存は runner24 のまま）。"""
from ..consensus_w24 import runner24 as RN24
from . import RUNNER25_VERSION
from . import failure25 as FL


class Runner25(RN24.Runner24):
    def __init__(self, cfg, transport):
        super().__init__(cfg, transport)
        if self.state.get("resumed", 0) == 0 and not self.state["utterances"]:
            self.state["version"] = RUNNER25_VERSION

    def failure_detail(self, call_id):
        """v24 までの kind（通信失敗・形式不正・混在）を、受信の有無と終了理由で分けた区分に替える。"""
        return FL.call_failure25(self.T.ledger.rows, call_id)
