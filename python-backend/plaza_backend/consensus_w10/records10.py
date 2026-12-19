"""人物別の記録（pw-records-v10、開発版・未採用）。v9 の RecordStore9 を継承し、地表別の項目（surface9 の混ぜ込み）と、次の記録を足す。

  op_priorities   … 操作間の優先（今回だけ）。種類（増設より移動／増設しない／席を増やさない／席を減らさない）、増設の側に述べられた範囲、対象の ID、発話 ID、根拠、取得経路
  cond_conditions … 条件付きの希望の適用条件。項目・範囲・向き・保つ量（席数／まとまり／面積）・適用条件（対象を移動する時）・対象の ID・発話 ID・基準案・根拠。
                    有効期間は「条件が成り立つ候補に限り、同じ鍵の後の発話か撤回まで」。条件が成り立たない候補では、達成・未達のどちらにも数えない。
                    無条件の希望（wishes）・移動の依頼（moves）には変換しない。同じ人物・項目・範囲の無条件の希望との異同は cond_vs_unconditional で見る
  suff_measures   … 十分性が、どの測定量（席数／まとまり／面積／未確定）についてのものか。項目・範囲・基準案・発話 ID
  held_records    … 公開の原発話全文の追加解釈（③）で読めたが、適用しなかった記録（理由つき）
区別して保持するもの（どの一覧に入るか）:
  存在・増加・まとまり・最低条件・維持の別 → meanings（v9）    明示された最低水準・現在量の維持の下限 → levels（v7）    十分性 → sufficiency（v3）＋ suff_measures
  今回の操作目標 → op_goals・restore（v3）・moves（v7）       条件付きの希望・譲歩 → conditional・concessions（v2）＋ cond_conditions
  撤回・変更 → 各記録の status と history                        項目間の優先 → comparisons・situational（v3・v5・v6）    特定の案への受容 → acceptance・reactions
重要度（項目間の重み）と満足度（項目内の範囲別の値）は別に持つ: 重みは comparisons から A・B・E で計算し、満足度は select10 が候補ごとに計算する。
  意味・水準・十分性・操作目標・条件付きの希望・受容は重みを変えない。不満・再要求・反復だけでは重みを上げない（v6 までのまま）。
撤回時の連動（cascade=True。規則 withdraw_cascade）: 希望を撤回した時、同じ人物・項目・範囲の最低水準・維持の下限・十分性・条件付きの希望を withdrawn_with_wish にする。
  別人・別の項目・別の範囲の記録、今回だけの操作目標（その巡で失効する）、項目間の比較は変えない。切（既定）なら v9 と同じ（希望と意味だけが無効になる）。
v10 で足した一覧は、空の時は写し（_sig・snapshot3）に出さない（規則を切った時に v9・v6 の保存値と同じ形で照合するため）。
"""
import copy

from ..consensus_w2 import wishset2 as W2
from ..consensus_w9 import surface9 as SF9
from ..consensus_w9.records9 import RecordStore9
from . import RECORDS10_VERSION
from . import interpret10 as I10

NEW_LISTS10 = ("op_priorities", "cond_conditions", "suff_measures", "held_records")


def cond_key(rec):
    aw = rec.get("applies_when") or {}
    return (rec["item"], rec["scope_key"], rec.get("direction"), rec.get("measure"), aw.get("type"), aw.get("object_id"))


class RecordStore10(SF9.SurfaceItemsMixin, RecordStore9):
    version = RECORDS10_VERSION
    surface_version = SF9.SURFACE9_VERSION

    def __init__(self, persons, settings=None, compat_v6=False, cascade=False):
        super().__init__(persons, settings, compat_v6=compat_v6)
        self.cascade = bool(cascade)
        for ps in self.p.values():
            for k in NEW_LISTS10:
                ps.lists[k] = []

    # ------------------------------------------------------------ 写し
    def _sig(self, q):
        d = super()._sig(q)
        ps = self.p[q]
        if ps.lists["op_priorities"]:
            d["op_priorities"] = [f"{e.get('base_proposal_id')}:{e['priority']}:{(e.get('add_scope') or {}).get('label') or 'any'}" for e in ps.lists["op_priorities"]]
        if ps.lists["cond_conditions"]:
            d["cond_conditions"] = sorted(f"{r['item']}|{r['scope_key']}:{r.get('direction')}:{r.get('measure')}:{(r.get('applies_when') or {}).get('type')}:{(r.get('applies_when') or {}).get('object_id')}:{r['status']}"
                                          for r in ps.lists["cond_conditions"])
        if ps.lists["suff_measures"]:
            d["suff_measures"] = sorted(f"{r['item']}|{r['scope_key']}:{r['measure']}:{r['status']}" for r in ps.lists["suff_measures"])
        if ps.lists["held_records"]:
            d["held_records"] = len(ps.lists["held_records"])
        return d

    def snapshot3(self, q):
        d = super().snapshot3(q)
        d["lists"] = {k: v for k, v in d["lists"].items() if not (k in NEW_LISTS10 and v == 0)}
        return d

    # ------------------------------------------------------------ 適用
    def _apply3(self, ev):
        q = ev["person"]
        ps = self.p[q]
        k = ev["kind"]
        t = ev.get("target") or {}
        if k == "op_priority":
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            ps.lists["op_priorities"].append(ev)
            return {"class": "op_priority", "log": self._nolog(q, ev, "op_priority_no_weight_change")}
        if k == "held_record":
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            ps.lists["held_records"].append(ev)
            return {"class": "held_record", "log": self._nolog(q, ev, "held_not_applied")}
        r = super()._apply3(ev)
        if k == "conditional_wish" and ev.get("applies_when") and t.get("item"):
            c = self._set_cond(q, ev)
            r = dict(r, cond_condition=c["class"])
        if k == "sufficiency" and ev.get("suff_measure") and t.get("item"):
            self._set_suff_measure(q, ev)
        if k == "withdrawal" and t.get("item") and self.cascade:
            r = dict(r, cascade=self._cascade(q, t["item"], W2.scope_key(t.get("scope")), ev.get("utterance_id")))
        self._sync_suff_measures(q, ev.get("utterance_id"))
        return r

    def _sync_suff_measures(self, q, uid):
        """十分性が置き換え・失効した時（後の十分性、同じ項目・範囲を増やす明示など。v3 の規則）、その測定量の記録も有効でなくする（記録は残す）。"""
        ps = self.p[q]
        active = {((e.get("target") or {}).get("item"), W2.scope_key((e.get("target") or {}).get("scope")), e.get("utterance_id")) for e in ps.lists["sufficiency"] if e.get("status", "active") == "active"}
        for x in ps.lists["suff_measures"]:
            if x["status"] == "active" and (x["item"], x["scope_key"], x["utterance_id"]) not in active:
                x["status"] = "inactive_with_sufficiency"
                x["superseded_by"] = uid

    def _set_cond(self, q, ev):
        ps = self.p[q]
        t = ev["target"]
        rec = {"person": q, "item": t["item"], "scope": t.get("scope"), "scope_key": W2.scope_key(t.get("scope")), "direction": ev.get("direction"), "measure": ev.get("cond_measure"),
               "applies_when": ev["applies_when"], "utterance_ids": [ev.get("utterance_id")], "spans": [ev.get("span")], "base_proposal_id": ev.get("base_proposal_id"),
               "valid": {"scope": "conditional", "from_proposal": ev.get("base_proposal_id"), "until": "same_key_restated_or_withdrawn"}, "status": "active",
               "acquired_by": ev.get("acquired_by") or "R1_structured", "ev_id": ps.evidence[-1].get("ev_id") if ps.evidence else None,
               "history": [{"action": "created", "utterance_id": ev.get("utterance_id"), "base_proposal_id": ev.get("base_proposal_id")}]}
        key = cond_key(rec)
        cur = next((x for x in ps.lists["cond_conditions"] if x["status"] == "active" and cond_key(x) == key), None)
        if cur is not None:
            cur["utterance_ids"].append(ev.get("utterance_id"))
            cur["spans"].append(ev.get("span"))
            cur["base_proposal_id"] = ev.get("base_proposal_id")
            cur["history"].append({"action": "restated", "utterance_id": ev.get("utterance_id"), "base_proposal_id": ev.get("base_proposal_id")})
            return {"class": "cond_restated"}
        for x in ps.lists["cond_conditions"]:          # 同じ項目・範囲・適用条件で、向きや保つ量が変わった時は前の記録を置き換える（消さない）
            if x["status"] == "active" and (x["item"], x["scope_key"], (x.get("applies_when") or {}).get("type"), (x.get("applies_when") or {}).get("object_id")) == \
                    (rec["item"], rec["scope_key"], rec["applies_when"].get("type"), rec["applies_when"].get("object_id")):
                x["status"] = "superseded"
                x["superseded_by"] = ev.get("utterance_id")
                rec["history"].insert(0, {"action": "supersedes", "utterance_ids": list(x["utterance_ids"])})
        ps.lists["cond_conditions"].append(rec)
        return {"class": "cond_new"}

    def _set_suff_measure(self, q, ev):
        ps = self.p[q]
        t = ev["target"]
        key = (t["item"], W2.scope_key(t.get("scope")))
        for x in ps.lists["suff_measures"]:
            if x["status"] == "active" and (x["item"], x["scope_key"]) == key:
                x["status"] = "superseded"
                x["superseded_by"] = ev.get("utterance_id")
        m = ev["suff_measure"]
        ps.lists["suff_measures"].append({"person": q, "item": key[0], "scope": t.get("scope"), "scope_key": key[1], "measure": m["measure"], "markers": m.get("markers"), "reason": m.get("reason"),
                                          "acquired_by": m.get("acquired_by"), "utterance_id": ev.get("utterance_id"), "base_proposal_id": ev.get("base_proposal_id"), "span": ev.get("span"),
                                          "base_value": ev.get("base_value"), "status": "active"})

    def _cascade(self, q, item, sk, uid):
        ps = self.p[q]
        done = {"levels": 0, "sufficiency": 0, "cond_conditions": 0, "suff_measures": 0}
        for e in ps.lists["levels"]:
            tt = e.get("target") or {}
            if e.get("status") == "active" and (tt.get("item"), W2.scope_key(tt.get("scope"))) == (item, sk):
                e["status"], e["superseded_by"] = "withdrawn_with_wish", uid
                done["levels"] += 1
        for e in ps.lists["sufficiency"]:
            tt = e.get("target") or {}
            if e.get("status", "active") == "active" and (tt.get("item"), W2.scope_key(tt.get("scope"))) == (item, sk):
                e["status"], e["superseded_by"] = "withdrawn_with_wish", uid
                done["sufficiency"] += 1
        for name in ("cond_conditions", "suff_measures"):
            for x in ps.lists[name]:
                if x["status"] == "active" and (x["item"], x["scope_key"]) == (item, sk):
                    x["status"], x["superseded_by"] = "withdrawn_with_wish", uid
                    done[name] += 1
        return done

    # ------------------------------------------------------------ 参照
    def op_priorities_active(self, base_id):
        return [dict(e, person=q) for q, ps in self.p.items() for e in ps.lists["op_priorities"] if e.get("base_proposal_id") == base_id]

    def cond_conditions_active(self):
        return [dict(copy.deepcopy(r), person=q) for q, ps in self.p.items() for r in ps.lists["cond_conditions"] if r["status"] == "active"]

    def named_targets(self, base_id):
        """その巡で名指しされた、公開の配置から一意に決まった物体の ID（移動の依頼・移動する場合の条件・条件付きの希望の適用条件）。"""
        ids = set()
        for m in self.moves_active(base_id):
            oid = (m.get("target") or {}).get("object_id")
            if oid and ((m.get("move") or {}).get("resolution") or {}).get("unique"):
                ids.add(oid)
        for r in self.cond_conditions_active():
            aw = r.get("applies_when") or {}
            if aw.get("type") == "target_moved" and aw.get("object_id") and r.get("base_proposal_id") == base_id:
                ids.add(aw["object_id"])
        return sorted(ids)

    def suff_measure_of(self, q, item, scope_key):
        return next((x for x in self.p[q].lists["suff_measures"] if x["status"] == "active" and (x["item"], x["scope_key"]) == (item, scope_key)), None)

    def person_model(self, q, mode="B", base_id=None, policy=None):
        m = super().person_model(q, mode, base_id, policy)
        sm = {}
        for key in m.get("suff") or {}:
            rec = self.suff_measure_of(q, key[0], key[1])
            if rec is not None:
                sm[key] = {"measure": rec["measure"], "base_proposal_id": rec["base_proposal_id"], "utterance_id": rec["utterance_id"], "scope": rec["scope"], "acquired_by": rec["acquired_by"], "read_at": "interpretation"}
                continue
            e = next((x for x in self.p[q].lists["sufficiency"] if x.get("status", "active") == "active" and x.get("base_value") is not None
                      and ((x.get("target") or {}).get("item"), W2.scope_key((x.get("target") or {}).get("scope"))) == key), None)
            if e is not None:      # 確定イベントをそのまま再生した十分性（測定量の印がない）は、同じ規則で根拠部分を読む
                r = I10.suff_measure_of(e.get("span"), key[0], has_quantity=bool(e.get("quantity") or e.get("quantity_stated")))
                sm[key] = {"measure": r["measure"], "base_proposal_id": e.get("base_proposal_id"), "utterance_id": e.get("utterance_id"), "scope": (e.get("target") or {}).get("scope"), "acquired_by": r["acquired_by"],
                           "read_at": "model_time", "reason": r.get("reason")}
        m["suff_measure"] = sm
        return m

    def cond_vs_unconditional(self, q):
        """条件付きの希望ごとに、同じ人物・項目・範囲の無条件の記録（希望・最低水準・維持の下限）との異同を並べる（統合しない。照合のための写し）。"""
        ps = self.p[q]
        out = []
        for r in ps.lists["cond_conditions"]:
            w = ps.wishes.get((r["item"], r["scope_key"]))
            mean = self.meaning_of(q, r["item"], r["scope_key"])
            lv = [{"bound": e["level"]["bound"], "value": e["level"]["value"], "utterance_id": e.get("utterance_id")} for e in ps.lists["levels"]
                  if e.get("status") == "active" and ((e.get("target") or {}).get("item"), W2.scope_key((e.get("target") or {}).get("scope"))) == (r["item"], r["scope_key"])]
            unc = None if w is None else {"status": w["status"], "direction": w["direction"], "utterance_ids": list(w["utterance_ids"]), "meaning": None if mean is None else mean["mode"]}
            diff = []
            if unc is not None:
                if unc["direction"] != r["direction"]:
                    diff.append(f"向き（無条件 {unc['direction']}／条件付き {r['direction']}）")
                diff.append("適用条件（無条件は全ての候補／条件付きは対象を移動する候補だけ）")
                diff.append("参照（無条件の増加は尺度上の量／条件付きの維持は移動前の基準案の値）")
            out.append({"conditional": {"item": r["item"], "scope_key": r["scope_key"], "direction": r["direction"], "measure": r["measure"], "applies_when": r["applies_when"].get("type"),
                                        "object_id": r["applies_when"].get("object_id"), "utterance_ids": list(r["utterance_ids"]), "status": r["status"]},
                        "unconditional_wish": unc, "unconditional_levels": lv, "same_condition": False, "differences": diff,
                        "note": "条件付きの希望は、無条件の希望・水準と同じ達成条件には数えない（適用条件が違う）。無条件の記録はそのまま有効"})
        return out

    def export_records(self, q):
        """将来の転用に備えた、人物別の記録の一覧（発話 ID・根拠・参照案・対象・範囲・有効期間・状態・変更履歴）。別対話への転用そのものは実装していない。"""
        ps = self.p[q]
        out = []
        for (it, sk), w in sorted(ps.wishes.items()):
            mean = self.meaning_of(q, it, sk)
            out.append({"type": "wish", "person": q, "item": it, "scope_key": sk, "scope": w.get("scope"), "direction": w.get("direction"), "status": w["status"], "utterance_ids": list(w.get("utterance_ids") or []),
                        "spans": list(w.get("spans") or []), "base_proposal_id": w.get("base_proposal_id"), "valid": "persistent", "meaning": None if mean is None else {"mode": mean["mode"], "acquired_by": mean["acquired_by"]},
                        "history": list(w.get("history") or [])})
        for m in ps.lists.get("meanings", []):
            out.append({"type": "meaning", "person": q, "item": m["item"], "scope_key": m["scope_key"], "mode": m["mode"], "acquired_by": m["acquired_by"], "status": m["status"], "utterance_ids": list(m["utterance_ids"]),
                        "base_proposal_id": m.get("base_proposal_id"), "previous_mode": m.get("previous_mode"), "superseded_by": m.get("superseded_by")})
        for e in ps.lists.get("levels", []):
            t = e.get("target") or {}
            out.append({"type": "level", "person": q, "item": t.get("item"), "scope_key": W2.scope_key(t.get("scope")), "scope": t.get("scope"), "bound": e["level"]["bound"], "value": e["level"]["value"], "unit": e["level"].get("unit"),
                        "status": e.get("status"), "utterance_ids": [e.get("utterance_id")], "spans": [e.get("span")], "base_proposal_id": e.get("base_proposal_id"), "valid": "persistent", "superseded_by": e.get("superseded_by"),
                        "acquired_by": e.get("acquired_by")})
        for e in ps.lists.get("sufficiency", []):
            t = e.get("target") or {}
            sm = next((x for x in ps.lists["suff_measures"] if x["utterance_id"] == e.get("utterance_id") and (x["item"], x["scope_key"]) == (t.get("item"), W2.scope_key(t.get("scope")))), None)
            out.append({"type": "sufficiency", "person": q, "item": t.get("item"), "scope_key": W2.scope_key(t.get("scope")), "scope": t.get("scope"), "base_value": e.get("base_value"), "measure": None if sm is None else sm["measure"],
                        "status": e.get("status", "active"), "utterance_ids": [e.get("utterance_id")], "spans": [e.get("span")], "base_proposal_id": e.get("base_proposal_id"), "valid": "until_changed", "superseded_by": e.get("superseded_by")})
        for e in ps.lists.get("op_goals", []) + ps.lists.get("restore", []) + ps.lists.get("moves", []):
            t = e.get("target") or {}
            out.append({"type": "op_goal", "person": q, "goal_type": e.get("goal_type", "direction"), "item": t.get("item"), "scope_key": W2.scope_key(t.get("scope")) if t.get("item") else None, "object_id": t.get("object_id"),
                        "direction": e.get("direction"), "quantity": e.get("quantity"), "usable": e.get("usable", True), "conditional": bool((e.get("move") or {}).get("conditional")),
                        "utterance_ids": [e.get("utterance_id")], "spans": [e.get("span")], "base_proposal_id": e.get("base_proposal_id"), "valid": "this_turn", "acquired_by": e.get("acquired_by")})
        for e in ps.lists["op_priorities"]:
            out.append({"type": "op_priority", "person": q, "priority": e["priority"], "add_scope": (e.get("add_scope") or {}).get("label"), "target_ids": list(e.get("target_ids") or []), "utterance_ids": [e.get("utterance_id")],
                        "spans": [e.get("span")], "base_proposal_id": e.get("base_proposal_id"), "valid": "this_turn", "acquired_by": e.get("acquired_by")})
        for r in ps.lists["cond_conditions"]:
            out.append({"type": "conditional_condition", "person": q, "item": r["item"], "scope_key": r["scope_key"], "scope": r["scope"], "direction": r["direction"], "measure": r["measure"], "applies_when": r["applies_when"],
                        "status": r["status"], "utterance_ids": list(r["utterance_ids"]), "spans": list(r["spans"]), "base_proposal_id": r["base_proposal_id"], "valid": r["valid"], "history": list(r["history"])})
        for e in ps.lists.get("acceptance", []) + ps.lists.get("reactions", []):
            out.append({"type": "reaction", "person": q, "reaction": e.get("reaction") or e["kind"], "utterance_ids": [e.get("utterance_id")], "base_proposal_id": e.get("base_proposal_id"), "valid": "this_proposal"})
        for c in ps.comparisons:
            out.append({"type": "comparison", "person": q, "preferred": c["preferred"], "over": c["over"], "status": c["status"], "utterance_ids": [c.get("utterance_id")]})
        for e in ps.lists["held_records"]:
            out.append({"type": "held", "person": q, "held_kind": e.get("held_kind"), "reason": e.get("reason"), "utterance_ids": [e.get("utterance_id")], "spans": [e.get("span")], "base_proposal_id": e.get("base_proposal_id")})
        return out
