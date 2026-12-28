"""送信処理（pw-dev-v29）。consensus_w28/transport28.py から analysis/spatial_step2_pw_v29_gen2.py で機械的に作った（直接は編集しない。旧版は変えていない）。

差: 通算上限の照合は control29。I′ の本文に、本人役の順位の欄の名前がないことを、送信の前に確かめる
"""
import json

from ..consensus_w13 import roles13 as RL13
from ..consensus_w14 import runner14 as RN
from ..consensus_w25 import transport25 as T25
from . import TRANSPORT29_VERSION  # noqa: F401
from . import control29 as CT
from .persona29 import PRIORITY_KEY


class Transport29(T25.Transport25):
    def _pre_send(self, tag, base, call_id, a, role, fr, wc, person, body):
        if role != "P" and PRIORITY_KEY in json.dumps([m for m in fr["request"]["messages"]], ensure_ascii=False):
            self._stop22(tag, call_id, a, role, "stopped_before_call", "private priority key in a support-side body", RL13.BoundaryStop(f"{role}: 本人役の順位の欄がある"), halt="boundary_stop", **base)
        super()._pre_send(tag, base, call_id, a, role, fr, wc, person, body)
        self._gate_sync()                                                  # 精算・留保の行を台帳へ入れてから数える
        why = CT.global_room29(self.gate.design, self.gate.ledger_path, self.open_reserved_usd(), wc)
        if why:
            self._stop22(tag, call_id, a, role, "budget_cap_reached", f"global: {why}", RN.StopRun("budget_cap_reached"), halt="budget_cap_reached", **base, by="global")
