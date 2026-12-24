"""送信処理（pw-transport-v28、開発版）。transport25 を継承し、送信の直前に今回全体の通算上限の照合だけを足す。順番・予約・精算・停止・再試行・境界の検査は transport25 と同じ。"""
from ..consensus_w14 import runner14 as RN
from ..consensus_w25 import transport25 as T25
from . import TRANSPORT28_VERSION  # noqa: F401
from . import control28 as CT


class Transport28(T25.Transport25):
    def _pre_send(self, tag, base, call_id, a, role, fr, wc, person, body):
        super()._pre_send(tag, base, call_id, a, role, fr, wc, person, body)
        self._gate_sync()                                                  # 精算・留保の行を台帳へ入れてから数える
        why = CT.global_room28(self.gate.design, self.gate.ledger_path, self.open_reserved_usd(), wc)
        if why:
            self._stop22(tag, call_id, a, role, "budget_cap_reached", f"global: {why}", RN.StopRun("budget_cap_reached"), halt="budget_cap_reached", **base, by="global")
