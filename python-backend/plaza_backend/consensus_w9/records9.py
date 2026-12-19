"""人物別の記録（pw-records-v9、開発版・未採用）。v7 の RecordStore7 を継承し、希望の意味と、その取得した経路・変更の履歴を足す。

希望の意味（meanings）: 人物・項目・範囲ごとに、mode（increase・existence・gathering・maintain・undetermined）、取得した経路（R1・R2・R3）、根拠の発話 ID、参照案 ID、根拠の語を持つ。
  後の発話や人工の指定で同じ鍵の意味が変わったら、前の記録は superseded にして残す（消さない）。
  意味は重みを変えない（評価項目の追加・取り下げによる重みの再正規化と、項目間の比較による重みの更新は v6 までのまま）。
  意味が評価に使われるのは、規則 meaning_eval が入の時だけ（select9）。
compat_v6=True の時、空の v7・v9 の一覧を写しから外す（規則を全て切った時に、v6 の保存値と同じ形で照合するため）。
"""
from ..consensus_w2 import wishset2 as W2
from ..consensus_w7.records7 import RecordStore7
from . import RECORDS9_VERSION

NEW_LISTS9 = ("meanings",)
EXTRA_KEYS = ("levels", "moves", "meanings")


class RecordStore9(RecordStore7):
    version = RECORDS9_VERSION

    def __init__(self, persons, settings=None, compat_v6=False):
        super().__init__(persons, settings)
        self.compat_v6 = bool(compat_v6)
        for ps in self.p.values():
            for k in NEW_LISTS9:
                ps.lists[k] = []

    def _sig(self, q):
        d = super()._sig(q)
        ps = self.p[q]
        d["meanings"] = sorted(f"{m['item']}|{m['scope_key']}:{m['mode']}:{m['acquired_by']}:{m['status']}" for m in ps.lists.get("meanings", []))
        if self.compat_v6:
            for k in EXTRA_KEYS:
                if not d.get(k):
                    d.pop(k, None)
        return d

    def snapshot3(self, q):
        d = super().snapshot3(q)
        if self.compat_v6:
            d["lists"] = {k: v for k, v in d["lists"].items() if not (k in EXTRA_KEYS and v == 0)}
        return d

    def _apply3(self, ev):
        r = super()._apply3(ev)
        t = ev.get("target") or {}
        if ev.get("kind") == "wish" and ev.get("meaning") and t.get("item"):
            m = ev["meaning"]
            self.set_meaning(ev["person"], t["item"], W2.scope_key(t.get("scope")), m["mode"], m.get("acquired_by"), utterance_id=ev.get("utterance_id"),
                             base_proposal_id=ev.get("base_proposal_id"), markers=m.get("markers"), also=m.get("also"), rule=m.get("rule"), undetermined_reason=m.get("undetermined_reason"))
        if ev.get("kind") == "withdrawal" and t.get("item"):      # 希望を取り下げたら、その希望の意味も無効にする（記録は残す）
            for m in self.p[ev["person"]].lists["meanings"]:
                if m["status"] == "active" and (m["item"], m["scope_key"]) == (t["item"], W2.scope_key(t.get("scope"))):
                    m["status"] = "withdrawn_with_wish"
                    m["superseded_by"] = ev.get("utterance_id")
        return r

    def set_meaning(self, q, item, scope_key, mode, acquired_by, utterance_id=None, base_proposal_id=None, markers=None, also=None, rule=None, undetermined_reason=None, note=None):
        """希望の意味を記録する。同じ鍵の有効な記録があれば、同じ mode なら再言及として発話 ID だけ足し、違えば前の記録を superseded にして新しい記録を足す。"""
        ps = self.p[q]
        cur = next((m for m in ps.lists["meanings"] if m["status"] == "active" and (m["item"], m["scope_key"]) == (item, scope_key)), None)
        if cur is not None and cur["mode"] == mode and cur["acquired_by"] == acquired_by:
            if utterance_id and utterance_id not in cur["utterance_ids"]:
                cur["utterance_ids"].append(utterance_id)
            return {"class": "meaning_restated"}
        if cur is not None:
            cur["status"] = "superseded"
            cur["superseded_by"] = utterance_id or acquired_by
        ps.lists["meanings"].append({"person": q, "item": item, "scope_key": scope_key, "mode": mode, "acquired_by": acquired_by, "utterance_ids": [utterance_id] if utterance_id else [],
                                     "base_proposal_id": base_proposal_id, "markers": markers or {}, "also": list(also or []), "rule": rule, "undetermined_reason": undetermined_reason,
                                     "note": note, "status": "active", "previous_mode": cur["mode"] if cur else None})
        return {"class": "meaning_new" if cur is None else "meaning_changed"}

    def meaning_of(self, q, item, scope_key):
        return next((m for m in self.p[q].lists["meanings"] if m["status"] == "active" and (m["item"], m["scope_key"]) == (item, scope_key)), None)

    def person_model(self, q, mode="B", base_id=None, policy=None):
        m = super().person_model(q, mode, base_id, policy)
        mean = {}
        for it, subs in (m.get("subs") or {}).items():
            for sb in subs:
                rec = self.meaning_of(q, it, sb["scope_key"])
                if rec is not None:
                    mean[(it, sb["scope_key"])] = {"mode": rec["mode"], "also": rec["also"], "acquired_by": rec["acquired_by"], "utterance_ids": list(rec["utterance_ids"])}
        m["meaning"] = mean
        return m
