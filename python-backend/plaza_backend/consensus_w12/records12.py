"""人物別の記録（pw-records-v12、開発版・未採用）。v11 の RecordStore11 に、新しい項目の希望と、複数解釈の保留を足す。

  新しい項目（evaluator12.OBJECT_ITEMS）の希望 … 既存の希望と同じ記録の形で保持する（項目の名前の表に載っていないので、ここで記録を作る）
  held_interpretations … 発話だけでは一つに決まらない解釈の候補（間接的な比較・操作の条件・十分性など）。重みも達成条件も変えない
v12 で足した一覧は、空の時は写しに出さない（v11 の保存値と同じ形で照合するため）。
"""
from ..consensus_w11.records11 import RecordStore11
from . import RECORDS12_VERSION
from .evaluator12 import OBJECT_ITEMS


class RecordStore12(RecordStore11):
    version = RECORDS12_VERSION

    def __init__(self, persons, settings=None, compat_v6=False, cascade=False):
        super().__init__(persons, settings, compat_v6=compat_v6, cascade=cascade)
        for ps in self.p.values():
            ps.lists["held_interpretations"] = []

    def _new_wish(self, ps, ev, item, sc, action, status="active", key_sk=None):
        if item not in OBJECT_ITEMS:
            return super()._new_wish(ps, ev, item, sc, action, status, key_sk)
        from ..consensus_w2.wishset2 import scope_key
        sk = key_sk or scope_key(sc)
        rec = {"wish_id": f"{ps.person}:{item}@{sk}", "person": ps.person, "item": item, "label": OBJECT_ITEMS[item]["label"], "scope": sc, "scope_key": sk,
               "scope_basis": (sc or {}).get("basis", "範囲の言葉なし（敷地全体）"), "target_objects": (ev.get("target") or {}).get("objects"), "use": (sc or {}).get("use"),
               "relation": (ev.get("target") or {}).get("relation"), "direction": ev.get("direction", "+"), "condition": ev.get("condition"), "base_proposal_id": ev.get("base_proposal_id"),
               "utterance_ids": [ev.get("utterance_id")], "spans": [ev.get("span")], "status": status, "evaluability": ev.get("evaluability"), "acquired_by": ev.get("acquired_by"),
               "history": [{"action": action, "ev_id": ev["ev_id"], "utterance_id": ev.get("utterance_id")}]}
        prior = ps.wishes.get((item, sk))
        if prior:
            rec["history"] = prior["history"] + rec["history"]
            rec["utterance_ids"] = prior["utterance_ids"] + rec["utterance_ids"]
            rec["previous_status"] = prior["status"]
        ps.wishes[(item, sk)] = rec
        return rec

    def _sig(self, q):
        d = super()._sig(q)
        ps = self.p[q]
        if ps.lists["held_interpretations"]:
            d["held_interpretations"] = [f"{e.get('base_proposal_id')}:{e.get('pattern')}:{len(e.get('candidates') or [])}" for e in ps.lists["held_interpretations"]]
        return d

    def snapshot3(self, q):
        d = super().snapshot3(q)
        d["lists"] = {k: v for k, v in d["lists"].items() if not (k == "held_interpretations" and v == 0)}
        return d

    def _apply3(self, ev):
        if ev.get("kind") == "held_interpretation":
            q = ev["person"]
            ps = self.p[q]
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            ps.lists["held_interpretations"].append(ev)
            return {"class": "held_interpretation", "log": self._nolog(q, ev, "held_interpretation_no_weight_change")}
        return super()._apply3(ev)
