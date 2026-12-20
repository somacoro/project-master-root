"""人物別の記録（pw-records-v14、開発版・未採用）。records13.RecordStore13 を包む。

足したこと:
  1. interpret14 の記録だけの種類（held_alias14＝保留と重なって適用しない読み、not_requested14＝増設を要求しない）を、重みも条件も変えずに記録する
  2. 撤回の連動を、records10 の連動（最低水準・十分性・条件付きの希望・十分性の測定量）と records13 の上限に加えて、今回だけの操作目標にも広げる。
     連動は同じ人物・項目・範囲の鍵だけ。別の範囲・別の発話に独立した根拠がある希望は残る
  3. 名指しの対象（物体 ID）が基準案にない時、その対象に依存する条件を target_missing として数えない（target_missing）
"""
from ..consensus_w2 import wishset2 as W2
from ..consensus_w13.records13 import RecordStore13, fast_weights

RECORDS14_VERSION = "pw-records-v14"
LISTS14 = ("held_alias14", "not_requested14", "target_missing14")


class RecordStore14(RecordStore13):
    version = RECORDS14_VERSION

    def __init__(self, persons, settings=None, compat_v6=False, cascade=False, rules13=None):
        super().__init__(persons, settings, compat_v6=compat_v6, cascade=cascade, rules13=rules13)
        for ps in self.p.values():
            for k in LISTS14:
                ps.lists[k] = []

    def _apply3(self, ev):
        k = ev.get("kind")
        q = ev.get("person")
        if k in ("held_alias14", "not_requested14"):
            ps = self.p[q]
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            ps.lists[k].append(ev)
            return {"class": k, "log": self._nolog(q, ev, f"{k}_not_applied")}
        r = super()._apply3(ev)
        if k == "withdrawal" and (ev.get("target") or {}).get("item") and q in self.p:
            t = ev["target"]
            sk = W2.scope_key(t.get("scope"))
            n = 0
            for e in self.p[q].lists.get("op_goals", []):
                tt = e.get("target") or {}
                if e.get("status", "active") == "active" and (tt.get("item"), W2.scope_key(tt.get("scope"))) == (t["item"], sk):
                    e["status"], e["superseded_by"] = "withdrawn_with_wish", ev.get("utterance_id")
                    n += 1
            if isinstance(r, dict):
                r = dict(r, cascade14_op_goals=n)
        return r

    def named_targets(self, base_id, base_state=None):
        """名指しの対象のうち、基準案にない ID は落として target_missing14 に記録する（基準案の配置が渡された時だけ照合する）。"""
        ids = super().named_targets(base_id)
        if base_state is None:
            return ids
        objs = base_state.objects if hasattr(base_state, "objects") else {o["id"]: o for o in base_state["objects"]}
        keep = [i for i in ids if i in objs]
        for i in ids:
            if i not in objs:
                for q, ps in self.p.items():
                    ps.lists["target_missing14"].append({"object_id": i, "base_proposal_id": base_id, "note": "名指しの対象が基準案にない（撤去・置換の後）。この対象に依存する条件は数えない"})
        return keep

    def export_records(self, q):
        """records10 の一覧に、最低水準の由来（existence_default・quantity 等）と、v12〜v14 の記録だけの種類（上限・保留・保留と重なる読み・要求しない・未対応・名指しの対象の消失）を足す。"""
        out = super().export_records(q)
        ps = self.p[q]
        lv = iter(ps.lists.get("levels", []))
        for r in out:
            if r["type"] == "level":
                e = next(lv, None)
                if e is not None:
                    r["source"] = (e.get("level") or {}).get("source")
                    r["level_origin14"] = e.get("level_origin14")
        for k in ("max_levels13", "held_interpretations", "held_alias13", "held_alias14", "not_requested14", "unsupported13", "op_priorities"):
            for e in ps.lists.get(k, []):
                t = e.get("target") if isinstance(e.get("target"), dict) else {}
                out.append({"type": k, "person": q, "item": t.get("item"), "scope_key": W2.scope_key(t.get("scope")) if t.get("item") else None, "status": e.get("status", "active"),
                            "level": e.get("level"), "reason": e.get("reason"), "pattern": e.get("pattern"), "utterance_ids": [e.get("utterance_id")], "spans": [e.get("span")],
                            "base_proposal_id": e.get("base_proposal_id"), "acquired_by": e.get("acquired_by"), "rule": e.get("rule")})
        for e in ps.lists.get("target_missing14", []):
            out.append(dict(e, type="target_missing14", person=q))
        return out

    def person_model(self, q, mode="B", base_id=None, policy=None):
        with fast_weights():
            return super().person_model(q, mode, base_id, policy)
