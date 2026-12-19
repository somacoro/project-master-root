"""人物別の記録（pw-records-v11、開発版・未採用）。v10 の RecordStore10 に、範囲への追加の依頼（place_goals）を足す。

place_goals … 操作（追加）・対象（ベンチ）・場所（範囲）を持つ今回の依頼。範囲内の席数の純増（結果）や全体の最低数量とは別の記録にする。
              条件の語と同じ文にあったか（cond.in_conditional_sentence）と、その対象の ID を保持する。重みは変えない。
条件付きの希望の有効期間と失効は、記録を書き換えずに、その巡の達成条件を作る時（conditions11）に判定する（記録は残す）。
v11 で足した一覧は、空の時は写しに出さない（規則を既定にした時に v10・v6 の保存値と同じ形で照合するため）。
"""
from ..consensus_w10.records10 import RecordStore10
from . import RECORDS11_VERSION


class RecordStore11(RecordStore10):
    version = RECORDS11_VERSION

    def __init__(self, persons, settings=None, compat_v6=False, cascade=False):
        super().__init__(persons, settings, compat_v6=compat_v6, cascade=cascade)
        for ps in self.p.values():
            ps.lists["place_goals"] = []

    def _sig(self, q):
        d = super()._sig(q)
        ps = self.p[q]
        if ps.lists["place_goals"]:
            d["place_goals"] = [f"{e.get('base_proposal_id')}:{e['action']}:{e['object']}@{e['scope_label']}:{'cond' if (e.get('cond') or {}).get('in_conditional_sentence') else 'plain'}" for e in ps.lists["place_goals"]]
        return d

    def snapshot3(self, q):
        d = super().snapshot3(q)
        d["lists"] = {k: v for k, v in d["lists"].items() if not (k == "place_goals" and v == 0)}
        return d

    def _apply3(self, ev):
        if ev.get("kind") == "place_goal":
            q = ev["person"]
            ps = self.p[q]
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            ps.lists["place_goals"].append(ev)
            return {"class": "place_goal", "log": self._nolog(q, ev, "place_goal_no_weight_change")}
        return super()._apply3(ev)

    def place_goals_active(self, base_id):
        return [dict(e, person=q) for q, ps in self.p.items() for e in ps.lists["place_goals"] if e.get("base_proposal_id") == base_id]

    def cond_moves_all(self):
        """移動する場合の移動先（条件付きの移動の記録）の全て。人物・対象ごとの最新のものを conditions11 が選ぶ。"""
        return [dict(e, person=q) for q, ps in self.p.items() for e in ps.lists["moves"] if (e.get("move") or {}).get("conditional")]
