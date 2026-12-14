"""人物別の記録（pw-records-v4、開発版）。v3 の RecordStore3 を継承し、次の二点だけを足す。

1. イベントIDごとに一度だけ適用する（apply_event）。同じイベントIDの再適用は何もせず、skipped に残す（重複適用の防止）。
   変更履歴の各行に イベントID・抽出元・抽出器の版 を付ける（発話ID・人物ID・基準案IDは v3 から持っている）。
2. 使えない操作目標（usable=False。範囲・対象・追加か合計かが未確定）は記録するだけにする。
   v3 は「同じ人が同じ項目・範囲を増やすよう明示した操作目標」で、その人の十分性を置き換える。使えない操作目標でもこの置き換えが起きていた
   （例: 「座席は今の数で十分です」の後の「8人分の席がほしい」で、十分性が消える一方、操作目標は数えられない）。
   v4 では、使えない操作目標は十分性・希望を変えず、確認待ち（clarification）に「十分性との関係を確認する」と記録する。
"""
import copy

from ..consensus_w2 import wishset2 as W2
from ..consensus_w3.records3 import RecordStore3
from . import RECORDS4_VERSION


class RecordStore4(RecordStore3):
    version = RECORDS4_VERSION

    def __init__(self, persons, settings=None):
        super().__init__(persons, settings)
        self.applied_event_ids = {}
        self.skipped = []

    def apply_event(self, row):
        """確定イベントの1行（eventlog の行）を一度だけ適用する。"""
        eid = row["event_id"]
        if eid in self.applied_event_ids:
            self.skipped.append({"event_id": eid, "reason": "duplicate_application_skipped"})
            return {"class": "duplicate_skipped", "event_id": eid}
        ev = dict(copy.deepcopy(row["event"]), person=row["person"], utterance_id=row["utterance_id"], base_proposal_id=row["base_proposal_id"])
        r = self.apply(ev)
        self.applied_event_ids[eid] = r["class"]
        self.change_log[-1].update(event_id=eid, source=row["source"], extractor_version=row["extractor_version"], records_version=self.version)
        return dict(r, event_id=eid)

    def _apply3(self, ev):
        if ev["kind"] == "op_goal" and not ev.get("usable", True):
            q = ev["person"]
            ps = self.p[q]
            item = (ev.get("target") or {}).get("item")
            active = [e for e in ps.lists["sufficiency"] if e.get("status", "active") == "active" and e["target"]["item"] == item]
            r = W2.WishStore2.apply(self, ev)        # v3 の「十分性の置き換え」を通らない（記録だけ）
            if active:
                ps.lists["clarification"].append(dict(ev, needs_clarification="使えない操作目標と、有効な十分性が同じ項目にある。十分性は保持し、本人に確認する"))
            return dict(r, held_unusable=True, sufficiency_kept=[e.get("utterance_id") for e in active])
        return super()._apply3(ev)
