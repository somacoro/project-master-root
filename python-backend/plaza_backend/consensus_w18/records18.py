"""人物別の記録（pw-records-v18、開発版・未採用）。RecordStore15 に、記録だけの種類を 2 つ足す（重み・達成条件・選択は変えない）。

  critique_target18   … 対象（項目・場所）を述べた案への不満・保留の、対象の記録（interpret18）。確認が要る記録として残す
  unmet_op_expired18  … 今回だけの操作の依頼（op_goal・this_turn）が、その巡に選んだ案で未達のまま次の案へ進んだ記録（pipeline18 が選択の後に書く）。
                        旧版では、基準案が変わると今回だけの依頼は黙って対象から外れる。依頼を自動で持ち越さず（継続の希望にしない）、未達で外れたことだけを残す
規則 withdraw_all_scopes18: 範囲を述べない撤回で、同じ項目の全ての範囲の「存在の既定の最低水準」を失効させる（旧版は同じ範囲の分だけ。希望は全ての範囲で撤回されるのに水準が残っていた）。
"""
from ..consensus_w2 import wishset2 as W2
from ..consensus_w13 import interpret13 as I13
from ..consensus_w15.records15 import RecordStore15

RECORDS18_VERSION = "pw-records-v18"
LISTS18 = ("critique_target18", "unmet_op_expired18")


class RecordStore18(RecordStore15):
    version = RECORDS18_VERSION

    def __init__(self, persons, settings=None, compat_v6=False, cascade=False, rules13=None, rules15r=None, rules18r=None):
        super().__init__(persons, settings, compat_v6=compat_v6, cascade=cascade, rules13=rules13, rules15r=rules15r)
        self.r18 = dict({"critique_target18": True, "unmet_op_expired18": True, "withdraw_all_scopes18": True}, **(rules18r or {}))
        for ps in self.p.values():
            for k in LISTS18:
                ps.lists.setdefault(k, [])

    def _apply3(self, ev):
        k, q = ev.get("kind"), ev.get("person")
        if k == "critique_target18":
            ps = self.p[q]
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            if self.r18["critique_target18"]:
                ps.lists[k].append(ev)
            return {"class": k, "log": self._nolog(q, ev, f"{k}_not_applied")}
        r = super()._apply3(ev)
        if k == "withdrawal" and self.r18["withdraw_all_scopes18"] and q in self.p and (ev.get("target") or {}).get("item"):
            # 範囲を述べない撤回は、希望を全ての範囲で撤回する（旧版）。存在の既定の最低水準は同じ範囲の分しか失効しなかったので、同じ項目の全ての範囲の分も失効させる（数量を述べた水準は残す）
            t = ev["target"]
            item = I13.ALIASES.get(t["item"], t["item"])
            if W2.scope_key(t.get("scope")) == "site":
                n = 0
                for e in self.p[q].lists.get("levels", []):
                    tt = e.get("target") or {}
                    if e.get("status", "active") == "active" and (e.get("level") or {}).get("source") == "existence_default" and tt.get("item") == item:
                        e["status"], e["superseded_by"] = "withdrawn_with_wish18", ev.get("utterance_id")
                        n += 1
                if n:
                    self.p[q].lists["derived_withdrawn15"].append({"utterance_id": ev.get("utterance_id"), "item": item, "scope_key": "site→all_scopes", "levels": n, "rule": "withdraw_all_scopes18"})
        return r

    def note_unmet_ops18(self, conditions, base_id, next_id, round_name):
        """選んだ案の達成条件のうち、今回だけの操作の依頼で未達のものを記録する。戻り値: 足した記録の数。"""
        if not self.r18["unmet_op_expired18"]:
            return 0
        n = 0
        for c in conditions or []:
            if c.get("source") == "op_goal" and c.get("valid") == "this_turn" and c.get("met") is False and c.get("person") in self.p:
                self.p[c["person"]].lists["unmet_op_expired18"].append({"utterance_id": c.get("utterance_id"), "item": c.get("item"), "scope_key": c.get("scope_key"), "record_kind": c.get("record_kind"), "value": c.get("value"),
                                                                         "from_proposal": base_id, "chosen_proposal": next_id, "round": round_name, "status": "expired_unmet",
                                                                         "note": "今回だけの依頼が未達のまま次の案へ進んだ。継続の希望にはしない。次の巡の達成条件からは外れる（確認が要る記録）"})
                n += 1
        return n

    def export_records(self, q):
        out = super().export_records(q)
        ps = self.p[q]
        for k in LISTS18:
            for e in ps.lists.get(k) or []:
                t = e.get("target") if isinstance(e.get("target"), dict) else {}
                out.append({"type": k, "person": q, "item": t.get("item") or e.get("item"), "status": e.get("status", "active"), "utterance_ids": [e.get("utterance_id")], "spans": [e.get("span")],
                            "base_proposal_id": e.get("base_proposal_id") or e.get("from_proposal"), "detail": {kk: e.get(kk) for kk in ("scope_key", "direction_stated", "reaction_type", "chosen_proposal", "unresolved18") if e.get(kk) is not None} or None})
        return out
