"""対象範囲つきの人物別希望と、証拠の種類ごとの保持（pw-wishset-scoped-v1、開発版）。

v0（consensus_w.wishset）との違い:
  - 希望の鍵 = （評価項目, 範囲の鍵）。同じ人の同じ項目でも、東と西、敷地全体と東は別の希望（例: 座席@敷地全体・座席@東）。
  - 重み仮説は人物内の親項目（v0 の4項目）の上に置く（v0 の weights.posterior をそのまま使う）。範囲ごとの評価は親項目の内訳で、
    親項目の満たされ方 s = 有効な内訳の s の平均（parent-mean-v1、暫定）。細分化しても重みの合計は増えない。
  - 向き（+ 増やす／− 減らす／maintain 保つ／unresolved）を持つ。+ 以外の希望は保持するが効用の評価に入れない（held_direction）。
  - 証拠の種類を別々のリストに保持する: observed（観測）・wishes（継続的な希望）・op_goals（今回の操作目標）・comparisons（重要度の比較）・
    sufficiency（現在の充足・十分性）・tolerance（明示された許容条件）・concessions（条件付き譲歩）・acceptance（当該案への受容）・
    conditional（条件付きの希望）・unsupported（未対応）・clarification（確認）。
区別すること（自動で同一視しない）: 未表明（記録なし）・重要度不明（希望はあるが比較なし）・不要の表明（not_required。反対ではない）・
  取り下げ（withdrawn）・条件付き許容（concession）。重み0や負の重みは作らない。他者の記録には触れない（その人物の記録だけ更新）。
再言及・範囲の追加・範囲の変更・取り下げ・取り下げ後の再追加・条件付き希望・矛盾を分類して返す。取り下げた範囲は、同じ範囲を
  明示して再び述べない限り有効に戻らない（範囲を述べない再追加は敷地全体の希望として作る）。
"""
import copy

from ..consensus_w.evidence import ITEMS
from ..consensus_w.weights import DEFAULTS, equal_weights, posterior
from . import WISH2_VERSION

LIST_OF_KIND = {"observed_relation": "observed", "op_goal": "op_goals", "sufficiency": "sufficiency", "tolerance": "tolerance",
                "conditional_concession": "concessions", "acceptance": "acceptance", "conditional_wish": "conditional",
                "unsupported": "unsupported", "clarification": "clarification"}


def scope_key(scope):
    if not scope or scope.get("kind") in (None, "site"):
        return "site"
    if scope["kind"] == "geographic":
        return f"geo:{scope['label']}"
    if scope["kind"] == "use_region":
        return "use:" + "+".join(sorted(scope["region_ids"]))
    return f"unresolved:{scope.get('label')}"


class Person2:
    def __init__(self, person):
        self.person = person
        self.wishes = {}            # (item, scope_key) -> record
        self.comparisons = []
        self.lists = {v: [] for v in set(LIST_OF_KIND.values())}
        self.evidence = []
        self.counter = 0

    def active_wishes(self):
        return [w for w in self.wishes.values() if w["status"] == "active" and w["direction"] == "+"]

    def active_items(self):
        return sorted({w["item"] for w in self.active_wishes()})

    def active_comparisons(self):
        return [c for c in self.comparisons if c["status"] == "active"]


class WishStore2:
    version = WISH2_VERSION

    def __init__(self, persons, settings=None):
        self.settings = dict(DEFAULTS, **(settings or {}))
        self.p = {q: Person2(q) for q in persons}
        self.post = {q: posterior([], [], self.settings) for q in persons}
        self.log = []

    # ------------------------------------------------------------ 参照
    def expected_weights(self, q):
        return dict(self.post[q]["expected"])

    def person_model(self, q, mode="B", base_id=None):
        """支援側の人物モデル: 親項目の重み（A 等重み・B 事後の期待重み）と、親項目ごとの評価の内訳（範囲）、十分性。"""
        ps = self.p[q]
        items = ps.active_items()
        w = equal_weights(items) if mode == "A" else self.expected_weights(q)
        subs = {}
        for wr in sorted(ps.active_wishes(), key=lambda r: (r["item"], r["scope_key"])):
            subs.setdefault(wr["item"], []).append({"wish_id": wr["wish_id"], "scope": wr["scope"], "scope_key": wr["scope_key"]})
        suff = {}
        for e in ps.lists["sufficiency"]:
            if base_id is None or e.get("base_proposal_id") == base_id:
                suff[(e["target"]["item"], scope_key(e["target"].get("scope")))] = e["base_value"]
        return {"weights": w, "subs": subs, "suff": suff}

    def op_goals_active(self, base_id):
        out = []
        for q, ps in self.p.items():
            for e in ps.lists["op_goals"]:
                if e.get("base_proposal_id") == base_id:
                    sc = e["target"].get("scope")
                    usable = not (sc and sc.get("kind") == "unresolved") and e.get("direction") in ("+", "-", "maintain")
                    out.append(dict(e, person=q, usable=usable))
        return out

    def snapshot(self, q):
        ps = self.p[q]
        return {"wishes": {f"{k[0]}|{k[1]}": {kk: copy.deepcopy(v) for kk, v in w.items() if kk != "history"} | {"n_history": len(w["history"])}
                           for k, w in sorted(ps.wishes.items())},
                "active_items": ps.active_items(), "active_wish_keys": sorted(f"{w['item']}|{w['scope_key']}" for w in ps.active_wishes()),
                "comparisons": sorted(f"{c['preferred']}>{c['over']}:{c['status']}" for c in ps.comparisons),
                "expected_weights": self.expected_weights(q), "lists": {k: len(v) for k, v in sorted(ps.lists.items())}}

    # ------------------------------------------------------------ 更新
    def _recompute(self, q, cause, ev, extra=None):
        ps = self.p[q]
        before = self.post[q]
        comps = [{"ev_id": c["ev_id"], "preferred": c["preferred"], "over": c["over"]} for c in ps.active_comparisons()]
        after = posterior(ps.active_items(), comps, self.settings)
        self.post[q] = after
        e = {"person": q, "cause": cause, "ev_id": ev.get("ev_id"), "utterance_id": ev.get("utterance_id"),
             "items_before": before["items"], "items_after": after["items"], "expected_before": before["expected"], "expected_after": after["expected"]}
        if extra:
            e.update(extra)
        self.log.append(e)
        return e

    def _nolog(self, q, ev, cause="no_weight_change", extra=None):
        e = {"person": q, "cause": cause, "ev_id": ev.get("ev_id"), "utterance_id": ev.get("utterance_id"), "kind": ev["kind"],
             "expected": self.post[q]["expected"]}
        if extra:
            e.update(extra)
        self.log.append(e)
        return e

    def _new_wish(self, ps, ev, item, sc, action, status="active", key_sk=None):
        sk = key_sk or scope_key(sc)
        rec = {"wish_id": f"{ps.person}:{item}@{sk}", "person": ps.person, "item": item, "label": ITEMS[item]["label"], "scope": sc,
               "scope_key": sk, "scope_basis": (sc or {}).get("basis", "範囲の言葉なし（敷地全体）"),
               "target_objects": ev.get("target", {}).get("objects") or ITEMS[item].get("objects"),
               "use": (sc or {}).get("use"), "relation": ev.get("target", {}).get("relation"),
               "direction": ev.get("direction", "+"), "condition": ev.get("condition"), "base_proposal_id": ev.get("base_proposal_id"),
               "utterance_ids": [ev.get("utterance_id")], "spans": [ev.get("span")], "status": status,
               "evaluability": ev.get("evaluability"), "history": [{"action": action, "ev_id": ev["ev_id"], "utterance_id": ev.get("utterance_id")}]}
        prior = ps.wishes.get((item, sk))
        if prior:       # 同じ鍵の古い記録の履歴を引き継ぐ（上書きで履歴を失わない）
            rec["history"] = prior["history"] + rec["history"]
            rec["utterance_ids"] = prior["utterance_ids"] + rec["utterance_ids"]
            rec["previous_status"] = prior["status"]
        ps.wishes[(item, sk)] = rec
        return rec

    def apply(self, ev):
        q = ev["person"]
        ps = self.p[q]
        ps.counter += 1
        ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
        ps.evidence.append(ev)
        k = ev["kind"]
        if k == "wish":
            it = ev["target"]["item"]
            sc = ev["target"].get("scope")
            sk = scope_key(sc)
            items_before = ps.active_items()
            w = ps.wishes.get((it, sk))
            direction = ev.get("direction", "+")
            cat = (ev.get("evaluability") or {}).get("category")
            rel = ev["target"].get("relation")
            if direction == "maintain" and w and w["status"] == "active" and w["direction"] == "+" and not rel:
                w["utterance_ids"].append(ev.get("utterance_id"))
                w["spans"].append(ev.get("span"))
                w["history"].append({"action": "restated_maintain", "ev_id": ev["ev_id"], "utterance_id": ev.get("utterance_id")})
                return {"class": "restated_maintain", "item": it, "scope_key": sk,
                        "log": self._nolog(q, ev, extra={"note": "保つ向きの再言及（増やす希望と両立。下限の記録で、効用は変えない）"})}
            if direction != "+" or cat == 4 or rel:
                # 効用に入れない希望（減らす・保つ・未確定の向き、関係、新しい評価方法が必要）。評価できる希望とは別の鍵で保持し、上書きしない
                tag = f"rel:{rel}" if rel else f"dir:{direction}"
                cls = "held_needs_new_evaluation"
                extra_log = {"evaluability": ev.get("evaluability"), "direction": direction}
                if direction == "-" and w and w["status"] == "active" and w["direction"] == "+":
                    if ev.get("change_marker"):
                        w["status"] = "superseded"
                        w["history"].append({"action": "superseded_by_direction_change", "ev_id": ev["ev_id"]})
                        cls = "direction_change_held"
                    else:
                        ps.lists["clarification"].append(dict(ev, needs_clarification="同じ範囲で逆向きの希望（変更の印なし）。既存の希望を残し確認する"))
                        cls = "contradiction_direction"
                rec = self._new_wish(ps, ev, it, sc, "created_held", status="held_needs_new_evaluation", key_sk=f"{sk}~{tag}")
                rec["note"] = (ev.get("evaluability") or {}).get("reason") or "効用に入れない希望"
                if cls == "direction_change_held" and it not in ps.active_items():
                    return {"class": cls, "item": it, "scope_key": sk, "log": self._recompute(q, "wishset_reinit", ev, {"change": f"-{it}@{sk}"})}
                return {"class": cls, "item": it, "scope_key": sk, "log": self._nolog(q, ev, extra=extra_log)}
            if w and w["status"] == "active":
                w["utterance_ids"].append(ev.get("utterance_id"))
                w["spans"].append(ev.get("span"))
                w["history"].append({"action": "restated", "ev_id": ev["ev_id"], "utterance_id": ev.get("utterance_id")})
                return {"class": "restated", "item": it, "scope_key": sk, "log": self._nolog(q, ev, extra={"note": "再言及"})}
            if w and w["status"] in ("withdrawn", "not_required", "superseded"):
                w["status"] = "active"
                w["direction"] = "+"
                w["utterance_ids"].append(ev.get("utterance_id"))
                w["history"].append({"action": "re_added", "ev_id": ev["ev_id"], "utterance_id": ev.get("utterance_id")})
                cls = "re_added"
            else:
                self._new_wish(ps, ev, it, sc, "created")
                cls = "new" if it not in items_before else "new_scope"
            if it not in items_before:
                return {"class": cls, "item": it, "scope_key": sk, "log": self._recompute(q, "wishset_reinit", ev, {"change": f"+{it}@{sk}"})}
            return {"class": cls, "item": it, "scope_key": sk,
                    "log": self._nolog(q, ev, "scope_added_no_reinit", {"note": "親項目は既に有効。重み仮説は作り直さない（内訳だけ追加）"})}
        if k == "wish_scope_change":
            it = ev["target"]["item"]
            fk, tk = scope_key(ev["target"]["from_scope"]), scope_key(ev["target"]["scope"])
            old = ps.wishes.get((it, fk))
            if old and old["status"] == "active":
                old["status"] = "superseded"
                old["history"].append({"action": "superseded_by_scope_change", "ev_id": ev["ev_id"], "to": tk})
            r = self.apply(dict(ev, kind="wish", ev_id=ev["ev_id"] + "+", target={"item": it, "scope": ev["target"]["scope"]}))
            return {"class": "scope_change", "item": it, "from": fk, "to": tk, "inner": r["class"], "log": r["log"]}
        if k == "withdrawal":
            it = ev["target"]["item"]
            sc = ev["target"].get("scope")
            keys = [(it, scope_key(sc))] if sc else [kk for kk in ps.wishes if kk[0] == it]
            hit = [ps.wishes[kk] for kk in keys if kk in ps.wishes and ps.wishes[kk]["status"] == "active"]
            if not hit:
                ps.lists["clarification"].append(dict(ev, note="取り下げる有効な希望がない"))
                return {"class": "withdrawal_without_active_wish", "item": it, "log": self._nolog(q, ev)}
            before = ps.active_items()
            for w in hit:
                w["status"] = "withdrawn"
                w["history"].append({"action": "withdrawn", "ev_id": ev["ev_id"], "utterance_id": ev.get("utterance_id")})
            if ps.active_items() != before:
                return {"class": "withdrawn", "item": it, "scopes": [w["scope_key"] for w in hit],
                        "log": self._recompute(q, "wishset_reinit", ev, {"change": f"-{it}"})}
            return {"class": "withdrawn_scope", "item": it, "scopes": [w["scope_key"] for w in hit],
                    "log": self._nolog(q, ev, "scope_removed_no_reinit")}
        if k == "not_required":
            it = ev["target"]["item"]
            if any(w["item"] == it for w in ps.active_wishes()):
                ps.lists["clarification"].append(dict(ev, needs_clarification="有効な希望があるのに不要の表明。取り下げか低い重要度かを確認する"))
                return {"class": "not_required_conflicts_with_wish", "item": it, "log": self._nolog(q, ev)}
            w = ps.wishes.get((it, "site"))
            if w is None:
                w = self._new_wish(ps, ev, it, None, "not_required", status="not_required")
                w["direction"] = None
            else:
                w["status"] = "not_required"
                w["history"].append({"action": "not_required", "ev_id": ev["ev_id"]})
            return {"class": "not_required", "item": it, "log": self._nolog(q, ev, extra={"note": "反対ではない。分母に入れない"})}
        if k == "importance_comparison":
            c = ev["comparison"]
            rec = {"ev_id": ev["ev_id"], "preferred": c["preferred"], "over": c["over"], "utterance_id": ev.get("utterance_id"),
                   "change_marker": bool(ev.get("change_marker")), "status": "active"}
            same = [x for x in ps.comparisons if x["status"] == "active" and (x["preferred"], x["over"]) == (c["preferred"], c["over"])]
            opp = [x for x in ps.comparisons if x["status"] == "active" and (x["preferred"], x["over"]) == (c["over"], c["preferred"])]
            if same and self.settings["repeat_policy"] == "count_once":
                rec["status"] = "repeat_not_counted"
                ps.comparisons.append(rec)
                return {"class": "repeat", "log": self._nolog(q, ev, "repeat_not_counted")}
            if opp and rec["change_marker"] and self.settings["change_policy"] == "supersede_opposite":
                for x in opp:
                    x["status"] = "superseded"
                ps.comparisons.append(rec)
                return {"class": "priority_change", "log": self._recompute(q, "priority_change", ev)}
            ps.comparisons.append(rec)
            if opp:
                ps.lists["clarification"].append(dict(ev, needs_clarification="変更の印のない逆向きの比較"))
                return {"class": "contradiction", "log": self._recompute(q, "contradiction_kept", ev)}
            return {"class": "priority", "log": self._recompute(q, "priority_update", ev)}
        lst = LIST_OF_KIND.get(k, "unsupported")
        ps.lists[lst].append(ev)
        return {"class": k, "log": self._nolog(q, ev)}
