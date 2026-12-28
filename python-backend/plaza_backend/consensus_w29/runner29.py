"""対話の実行処理（pw-dev-v29）。consensus_w28/runner28.py から analysis/spatial_step2_pw_v29_gen2.py で機械的に作った（直接は編集しない。旧版は変えていない）。

差: 有効な提案の改善機会の記録（opps29）を、次の巡の支援処理に渡す。対話の順番・終了判定・提案・保存は runner24 のまま
"""
from ..consensus_w25 import runner25 as RN25
from . import RUNNER29_VERSION


class Runner29(RN25.Runner25):
    def __init__(self, cfg, transport):
        super().__init__(cfg, transport)
        if self.state.get("resumed", 0) == 0 and not self.state["utterances"]:
            self.state["version"] = RUNNER29_VERSION

    def support_carry(self):
        s = self.state
        ok = {p["proposal_id"] for p in s["proposals"] if p.get("valid")}
        opps = {a: ((tr.get("selection29") or {}).get(s["method"]) or {}).get("opportunities") or {} for a, tr in s["support_trace"].items() if a in ok}
        return dict(super().support_carry(), opps29=opps)
