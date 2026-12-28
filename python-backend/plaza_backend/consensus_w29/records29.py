"""人物別の記録（pw-records-v29）。RecordStore28 に、部分維持（retain_part29）と肯定（affirm29）の記録を足す。どちらも希望・下限・重みを作らない。評価の一覧は criteria29 が証拠の列から作る。"""
from ..consensus_w28.records28 import RecordStore28
from . import RECORDS29_VERSION
from . import criteria29 as CR


class RecordStore29(RecordStore28):
    version = RECORDS29_VERSION

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for ps in self.p.values():
            ps.lists.setdefault("retain_part29", [])
            ps.lists.setdefault("affirm29", [])

    def _apply3(self, ev):
        k, q = ev.get("kind"), ev.get("person")
        if k in ("retain_part29", "affirm29") and q in self.p:
            ps = self.p[q]
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            ps.lists[k].append(ev)
            return {"class": k, "log": self._nolog(q, ev, f"{k}_recorded_no_weight_change")}
        return super()._apply3(ev)

    def export_records(self, q):
        out = super().export_records(q)
        for k in ("retain_part29", "affirm29"):
            for e in self.p[q].lists[k]:
                t = e.get("target") or {}
                out.append({"type": k, "person": q, "item": t.get("item"), "status": "active", "utterance_ids": [e.get("utterance_id")], "spans": [e.get("span")], "base_proposal_id": e.get("base_proposal_id"),
                            "detail": {"scope_key": CR.skey(t.get("scope")), "base_value": e.get("base_value"), "quantity": e.get("quantity29"), "evidence_ref26": e.get("evidence_ref26")}})
        return out


def build_all29(store, persons, base_id, val_at, texts=None):
    """全員の評価の一覧。store は RecordStore28 以後（旧抽出の再生では 28 をそのまま渡せる）。"""
    out = {}
    for p in persons:
        ps = store.p[p]
        lv = {e.get("ev_id"): e.get("status") for lst in ("levels", "max_levels13") for e in ps.lists.get(lst, [])}
        out[p] = CR.build29(p, ps.evidence, base_id, val_at, texts=texts, wish_state=lambda it, sk, _w=ps.wishes: (_w.get((it, sk)) or {}).get("status"), level_state=lv.get)
    return out


def comparisons29(store, p, base_id):
    """重みの更新に使う比較（継続の比較と、今の基準案での優先）。v28 の人物モデルが使ったものと同じ。"""
    ps, pm = store.p[p], store.person_model(p, "B", base_id)
    on = set(pm.get("comparisons_applied") or []) | set(pm.get("comparisons_set_aside") or []) | set(pm.get("situational_applied") or [])
    src = [{"ev_id": c["ev_id"], "preferred": CR.parent_of(c["preferred"]), "over": CR.parent_of(c["over"]), "utterance_id": c.get("utterance_id")} for c in ps.active_comparisons()]
    src += [{"ev_id": e["ev_id"], "preferred": CR.parent_of(e["comparison"]["preferred"]), "over": CR.parent_of(e["comparison"]["over"]), "utterance_id": e.get("utterance_id"), "situational": True} for e in ps.lists["situational"] if e.get("base_proposal_id") == base_id]
    return [c for c in src if c["ev_id"] in on and c["preferred"] != c["over"]], pm
