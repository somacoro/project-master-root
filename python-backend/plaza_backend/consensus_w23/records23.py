"""人物別の記録（pw-records-v23、開発版・未採用）。RecordStore19 に『優先だけの取り消し』を足す（重みの式・尤度・選択・ほかの記録の扱いは変えない）。

priority_withdrawal23 の適用: 同じ人物の、その項目を優先する側とする比較だけを無効にする。
  継続の比較（comparisons。保留中を含む） → status=priority_withdrawn23（記録は残す）。重みを、残った比較から作り直す
  今回限りの比較（situational）          → situational_withdrawn23 へ移す（記録は残す。その巡の重みに使わない）
  希望（wishes）・数量の水準（levels・max_levels13）・今回の依頼（op_goals）・十分性は変えない
項目が優先する側にない・有効な優先がない時は、何も変えず記録だけ残す（推し量って別の優先を消さない）。項目が決まらない時は、有効な優先が一つだけの場合に限り、それを指すと読む。
"""
from ..consensus_w19.records19 import RecordStore19
from . import RECORDS23_VERSION


class RecordStore23(RecordStore19):
    version = RECORDS23_VERSION

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for ps in self.p.values():
            ps.lists.setdefault("situational_withdrawn23", [])
            ps.lists.setdefault("priority_withdrawals23", [])

    def _apply3(self, ev):
        if ev.get("kind") != "priority_withdrawal23":
            return super()._apply3(ev)
        q = ev["person"]
        ps = self.p[q]
        ps.counter += 1
        ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
        ps.evidence.append(ev)
        it, base = (ev.get("target") or {}).get("item"), ev.get("base_proposal_id")
        comp = [c for c in ps.comparisons if c["status"] in ("active", "pending_confirmation")]
        situ = [e for e in ps.lists["situational"] if e.get("base_proposal_id") == base]
        pairs = {(c["preferred"], c["over"]) for c in comp} | {(e["comparison"]["preferred"], e["comparison"]["over"]) for e in situ}
        if it is None:
            it = next(iter(pairs))[0] if len(pairs) == 1 else None
        hc = [c for c in comp if c["preferred"] == it]
        hs = [e for e in situ if e["comparison"]["preferred"] == it]
        rec = {"utterance_id": ev.get("utterance_id"), "ev_id": ev["ev_id"], "span": ev.get("span"), "item": it, "base_proposal_id": base, "withdrawn_comparisons": [c["ev_id"] for c in hc], "withdrawn_situational": [e.get("ev_id") for e in hs],
               "status": "applied" if hc or hs else "no_active_priority_for_item" if it else "target_unresolved", "wishes_kept": sorted(f"{w['item']}|{w['scope_key']}" for w in ps.active_wishes())}
        ps.lists["priority_withdrawals23"].append(rec)
        for c in hc:
            c["status"], c["superseded_by"] = "priority_withdrawn23", ev["ev_id"]
        for e in hs:
            ps.lists["situational_withdrawn23"].append(dict(e, withdrawn_by=ev["ev_id"], withdrawn_utterance_id=ev.get("utterance_id")))
        ps.lists["situational"] = [e for e in ps.lists["situational"] if not any(e is x for x in hs)]
        log = self._recompute(q, "priority_withdrawal23", ev, {"withdrawn": rec["withdrawn_comparisons"]}) if any(c for c in hc) else self._nolog(q, ev, f"priority_withdrawal23_{rec['status']}")
        return {"class": "priority_withdrawal23" if hc or hs else f"priority_withdrawal23_{rec['status']}", "log": log}

    def export_records(self, q):
        out = super().export_records(q)
        for r in self.p[q].lists["priority_withdrawals23"]:
            out.append({"type": "priority_withdrawal23", "person": q, "item": r["item"], "status": r["status"], "utterance_ids": [r["utterance_id"]], "spans": [r["span"]], "base_proposal_id": r["base_proposal_id"], "detail": {k: r[k] for k in ("withdrawn_comparisons", "withdrawn_situational")}})
        return out
