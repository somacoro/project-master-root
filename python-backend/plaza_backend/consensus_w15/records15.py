"""人物別の記録（pw-records-v15、開発版・未採用）。records14 を継承し、v14 の人工対照で再現した不整合だけを直す（records14 以前は変えない）。

  alias_order15     … 同じ発話から同じ目的群（interpret13.GROUP_OF）の別の項目が二つ以上記録された時、v14 は「最初の一つだけ」を重みの対象にしていた（入力の順序で重みの項目が変わる）。
                      v15 は、公開の語彙の定義順（interpret13.ITEMS13_INTERP の順。発話・結果を見る前に決まっている）で代表を一つ決め、残りを alias にする（順序に依らない）。
                      達成条件（最低水準）は v14 と同じく両方を残す。重みの対象を両方にするか一つにするかは研究上の判断（rules15 alias_mode="both" は局所確認用）
  withdraw_derived15 … 希望の撤回時に、その希望から派生した存在の既定の最低水準（level source=existence_default、同じ項目・範囲）を失効させる。
                      v14 は撤回後も存在の既定の最低水準が残っていた（withdraw_cascade=切の基本方針のため）。本人が述べた数量の最低水準は基本方針どおり残す（判断事項）
  conflict15        … 「要求しない」（not_requested14）が同じ項目の有効な + の希望と重なる時、希望を黙って失効させず、矛盾の記録（conflicts15）を残す
  conditional_protect15 … 守りたい対象・見送る操作の記録（記録だけ。重み・条件にしない）
"""
from ..consensus_w2 import wishset2 as W2
from ..consensus_w13 import interpret13 as I13
from ..consensus_w14.records14 import RecordStore14

RECORDS15_VERSION = "pw-records-v15"
LISTS15 = ("conditional_protect15", "conflicts15", "alias15_log", "derived_withdrawn15")
RULES15R_DEFAULT = {"alias_order15": True, "alias_mode": "one_by_vocab_order", "withdraw_derived15": True, "conflict15": True}
VOCAB_RANK = {k: i for i, k in enumerate(I13.ITEMS13_INTERP)}


def _rank(w):
    return (VOCAB_RANK.get(w["item"], 10 ** 6), w["item"], w.get("scope_key") or "")


class RecordStore15(RecordStore14):
    version = RECORDS15_VERSION

    def __init__(self, persons, settings=None, compat_v6=False, cascade=False, rules13=None, rules15r=None):
        self.r15 = dict(RULES15R_DEFAULT, **(rules15r or {}))
        r13 = dict(rules13 or {})
        if self.r15["alias_order15"]:
            r13["same_purpose_alias"] = False          # v14 の「最初の一つ」を止め、下の _new_wish で順序に依らない代表を決める
        super().__init__(persons, settings, compat_v6=compat_v6, cascade=cascade, rules13=r13)
        for ps in self.p.values():
            for k in LISTS15:
                ps.lists.setdefault(k, [])

    # ------------------------------------------------------------ 同じ目的群
    def _new_wish(self, ps, ev, item, sc, action, status="active", key_sk=None):
        rec = super()._new_wish(ps, ev, item, sc, action, status, key_sk)
        if not self.r15["alias_order15"] or rec.get("direction") != "+" or rec.get("status") not in ("active", "alias"):
            return rec
        g = I13.GROUP_OF.get(item)
        uid = ev.get("utterance_id")
        if g is None:
            return rec
        grp = [w for w in ps.wishes.values() if w.get("status") in ("active", "alias") and w.get("direction") == "+" and I13.GROUP_OF.get(w["item"]) == g
               and uid in (w.get("utterance_ids") or []) and (w.get("status") == "active" or w.get("alias_rule15"))]
        if len({w["item"] for w in grp}) < 2:
            return rec
        if self.r15["alias_mode"] == "both":
            for w in grp:
                if w.get("alias_rule15"):
                    w["status"] = "active"
                    w.pop("alias_of", None)
            ps.lists["alias15_log"].append({"utterance_id": uid, "group": g, "mode": "both", "items": sorted(w["item"] for w in grp)})
            return rec
        rep = min(grp, key=_rank)
        for w in grp:
            if w is rep:
                if w.get("alias_rule15"):
                    w["status"] = "active"
                    w.pop("alias_of", None)
                    w.pop("alias_rule15", None)
                continue
            w["status"], w["alias_of"], w["alias_rule15"] = "alias", rep["wish_id"], True
            w["alias_note"] = "同じ発話から同じ目的群の項目が記録された。公開の語彙の定義順で代表を一つ決め、残りは重みの対象にしない（alias_order15。達成条件は残す）"
        ps.lists["held_alias13"] = [x for x in ps.lists["held_alias13"] if not (x.get("utterance_id") == uid and x.get("group") == g and x.get("rule15"))]
        for w in sorted((w for w in grp if w is not rep), key=_rank):
            ps.lists["held_alias13"].append({"wish_id": w["wish_id"], "alias_of": rep["wish_id"], "utterance_id": uid, "group": g, "rule15": "alias_order15"})
        return rec

    # ------------------------------------------------------------ 適用
    def _apply3(self, ev):
        k = ev.get("kind")
        q = ev.get("person")
        if k == "conditional_protect15":
            ps = self.p[q]
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            ps.lists[k].append(ev)
            return {"class": k, "log": self._nolog(q, ev, f"{k}_not_applied")}
        if k == "not_requested14" and self.r15["conflict15"] and q in self.p:
            t = ev.get("target") or {}
            item = t.get("item")
            sk = W2.scope_key(t.get("scope"))
            act = [w for w in self.p[q].wishes.values() if w.get("item") == item and w.get("status") == "active" and w.get("direction") == "+" and (sk == "site" or w.get("scope_key") == sk)]
            if act:
                self.p[q].lists["conflicts15"].append({"utterance_id": ev.get("utterance_id"), "item": item, "scope_key": sk, "active_wishes": sorted(w["wish_id"] for w in act),
                                                        "status": "held_conflict", "note": "要求しない（なくていい）と有効な + の希望が重なる。希望は黙って失効させず、確認が要る記録として残す"})
        r = super()._apply3(ev)
        if k == "withdrawal" and self.r15["withdraw_derived15"] and (ev.get("target") or {}).get("item") and q in self.p:
            t = ev["target"]
            item = I13.ALIASES.get(t["item"], t["item"])
            sk = W2.scope_key(t.get("scope"))
            n = 0
            for e in self.p[q].lists.get("levels", []):
                tt = e.get("target") or {}
                if e.get("status", "active") == "active" and (e.get("level") or {}).get("source") == "existence_default" and (tt.get("item"), W2.scope_key(tt.get("scope"))) == (item, sk):
                    e["status"], e["superseded_by"] = "withdrawn_with_wish15", ev.get("utterance_id")
                    n += 1
            if n:
                self.p[q].lists["derived_withdrawn15"].append({"utterance_id": ev.get("utterance_id"), "item": item, "scope_key": sk, "levels": n})
            if isinstance(r, dict):
                r = dict(r, derived_withdrawn15=n)
        return r

    def export_records(self, q):
        """records14 の行の一覧（list）に、v15 の記録だけの種類を同じ行の形で足す（type に一覧の名前）。"""
        out = super().export_records(q)
        ps = self.p[q]
        for k in LISTS15:
            for e in ps.lists.get(k) or []:
                t = e.get("target") if isinstance(e.get("target"), dict) else {}
                out.append({"type": k, "person": q, "item": t.get("item") or e.get("item"), "status": e.get("status", "active"), "utterance_ids": [e.get("utterance_id")], "spans": [e.get("span")],
                            "base_proposal_id": e.get("base_proposal_id"), "protect": e.get("protect"), "forgone_op": e.get("forgone_op"), "condition": e.get("condition"), "reason": e.get("reason"),
                            "detail": {kk: e.get(kk) for kk in ("scope_key", "levels", "members", "representative", "wish_key") if e.get(kk) is not None} or None})
        return out
