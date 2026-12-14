"""人物ごとの希望集合・根拠の記録と、重み推定の記録（pw-dev-v0）。

1人1項目1件: 同じ人が同じ評価項目を再び述べたら「再言及」として出所を足す（新しい希望を作らない）。
重み分母に入る項目 = 状態 active の希望の項目（取り下げ・条件外・未対応・不要の表明は入れない）。
記録の種類（weight_log の cause）を分ける:
  wishset_reinit      … 希望集合の変化（追加・取り下げ）による仮説空間の作り直し（有効な比較を掛け直す）
  priority_update     … 優先度の発話（論点比較）による更新
  priority_change     … 変更の印つきの逆向きの比較で旧い比較を置き換えた再計算
  repeat_not_counted  … 同じ比較の反復（再度掛けない）
  contradiction_kept  … 変更の印なしの逆向きの比較（両方を掛け、確認を記録）
  no_weight_change    … 重みに影響しない根拠（受容・操作目標・条件付き譲歩・未対応・確認・観測・許容条件）
"""
import copy

from . import PW_VERSION
from .evidence import ITEMS
from .weights import DEFAULTS, equal_weights, posterior


class PersonStore:
    def __init__(self, person):
        self.person = person
        self.wishes = {}        # item -> record
        self.evidence = []      # 全根拠（受理順）
        self.comparisons = []   # 論点比較の記録（status: active/superseded/repeat_not_counted/pending_item）
        self.other = []         # 重みに入らない根拠
        self.counter = 0

    def active_items(self):
        return sorted(k for k, w in self.wishes.items() if w["status"] == "active")

    def active_comparisons(self):
        return [c for c in self.comparisons if c["status"] == "active"]


class WishStore:
    def __init__(self, persons, settings=None):
        self.settings = dict(DEFAULTS, **(settings or {}))
        self.p = {q: PersonStore(q) for q in persons}
        self.weight_log = []
        self.seq = 0
        self.post = {q: posterior([], [], self.settings) for q in persons}

    # -------------------------------------------------- 参照
    def expected_weights(self, person):
        return dict(self.post[person]["expected"])

    def snapshot(self):
        return {q: {"wishes": copy.deepcopy(ps.wishes), "comparisons": copy.deepcopy(ps.comparisons),
                    "other": copy.deepcopy(ps.other), "active_items": ps.active_items(),
                    "expected_weights": self.expected_weights(q),
                    "equal_weights": equal_weights(ps.active_items())} for q, ps in self.p.items()}

    def posterior_detail(self, person):
        d = self.post[person]
        return {"items": d["items"], "n_hypotheses": len(d["H"]), "expected": d["expected"], "applied": d["applied"],
                "set_aside": d["set_aside"],
                "H": d["H"] if len(d["H"]) <= 40 else None, "post": d["post"] if len(d["H"]) <= 40 else None,
                "likelihood": {k: v for k, v in d["likelihood"].items()} if len(d["H"]) <= 40 else None}

    # -------------------------------------------------- 更新
    def _recompute(self, person, cause, ev, extra=None):
        before = self.post[person]
        ps = self.p[person]
        comps = [{"ev_id": c["ev_id"], "preferred": c["preferred"], "over": c["over"]} for c in ps.active_comparisons()]
        after = posterior(ps.active_items(), comps, self.settings)
        self.post[person] = after
        self.seq += 1
        entry = {"seq": self.seq, "person": person, "cause": cause, "utterance_id": ev.get("utterance_id"), "ev_id": ev.get("ev_id"),
                 "items_before": before["items"], "items_after": after["items"],
                 "expected_before": before["expected"], "expected_after": after["expected"],
                 "n_hypotheses_before": len(before["H"]), "n_hypotheses_after": len(after["H"]),
                 "comparisons_applied": after["applied"], "comparisons_set_aside": after["set_aside"]}
        if extra:
            entry.update(extra)
        self.weight_log.append(entry)
        return entry

    def _log_no_change(self, person, ev, cause="no_weight_change", extra=None):
        self.seq += 1
        e = {"seq": self.seq, "person": person, "cause": cause, "utterance_id": ev.get("utterance_id"), "ev_id": ev.get("ev_id"),
             "kind": ev["kind"], "expected": self.post[person]["expected"]}
        if extra:
            e.update(extra)
        self.weight_log.append(e)
        return e

    def apply(self, ev):
        """1件の根拠を受理する。戻り値は分類（store の変化）。"""
        q = ev["person"]
        ps = self.p[q]
        ps.counter += 1
        ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
        ps.evidence.append(ev)
        k = ev["kind"]
        prov = {"utterance_id": ev["utterance_id"], "span": ev["span"], "ev_id": ev["ev_id"], "base_proposal_id": ev.get("base_proposal_id")}
        if k == "wish":
            it = ev["target"]["item"]
            w = ps.wishes.get(it)
            if w and w["status"] == "active":
                w["provenance"].append(dict(prov, action="restated"))
                return {"class": "restated", "item": it, "log": self._log_no_change(q, ev, extra={"note": "再言及（新しい希望を作らない）"})}
            if w and w["status"] in ("withdrawn", "not_required"):
                w["status"] = "active"
                w["provenance"].append(dict(prov, action="re_added"))
                return {"class": "re_added", "item": it, "log": self._recompute(q, "wishset_reinit", ev, {"change": f"+{it}"})}
            ps.wishes[it] = {"wish_id": f"{q}:{it}", "item": it, "label": ITEMS[it]["label"], "direction": "+", "status": "active",
                             "region_ids": ev["target"].get("region_ids"), "surfaces": ev["target"].get("surfaces"),
                             "provenance": [dict(prov, action="created")]}
            return {"class": "new", "item": it, "log": self._recompute(q, "wishset_reinit", ev, {"change": f"+{it}"})}
        if k == "withdrawal":
            it = ev["target"]["item"]
            w = ps.wishes.get(it)
            if not w or w["status"] != "active":
                ps.other.append(ev)
                return {"class": "withdrawal_without_active_wish", "item": it, "log": self._log_no_change(q, ev)}
            w["status"] = "withdrawn"
            w["provenance"].append(dict(prov, action="withdrawn"))
            return {"class": "withdrawn", "item": it, "log": self._recompute(q, "wishset_reinit", ev, {"change": f"-{it}"})}
        if k == "not_required":
            it = ev["target"]["item"]
            w = ps.wishes.get(it)
            if w and w["status"] == "active":
                ps.other.append(dict(ev, needs_clarification="既に有効な希望がある。取り下げか、重要度が低いことかを確認する"))
                return {"class": "not_required_conflicts_with_wish", "item": it,
                        "log": self._log_no_change(q, ev, extra={"note": "確認待ち。自動で取り下げない"})}
            ps.wishes.setdefault(it, {"wish_id": f"{q}:{it}", "item": it, "label": ITEMS[it]["label"], "direction": None,
                                      "status": "not_required", "provenance": []})["provenance"].append(dict(prov, action="not_required"))
            return {"class": "not_required", "item": it, "log": self._log_no_change(q, ev, extra={"note": "反対ではない。分母に入れない"})}
        if k == "importance_comparison":
            c = ev["comparison"]
            act = ps.active_items()
            rec = {"ev_id": ev["ev_id"], "preferred": c["preferred"], "over": c["over"], "utterance_id": ev["utterance_id"],
                   "span": ev["span"], "change_marker": bool(ev.get("change_marker")), "status": "active"}
            same = [x for x in ps.comparisons if x["status"] == "active" and x["preferred"] == c["preferred"] and x["over"] == c["over"]]
            opp = [x for x in ps.comparisons if x["status"] == "active" and x["preferred"] == c["over"] and x["over"] == c["preferred"]]
            if same and self.settings["repeat_policy"] == "count_once":
                rec["status"] = "repeat_not_counted"
                rec["repeat_of"] = same[0]["ev_id"]
                ps.comparisons.append(rec)
                return {"class": "repeat", "log": self._log_no_change(q, ev, "repeat_not_counted", {"repeat_of": same[0]["ev_id"]})}
            if opp and rec["change_marker"] and self.settings["change_policy"] == "supersede_opposite":
                for x in opp:
                    x["status"] = "superseded"
                    x["superseded_by"] = ev["ev_id"]
                ps.comparisons.append(rec)
                return {"class": "priority_change", "log": self._recompute(q, "priority_change", ev,
                                                                            {"superseded": [x["ev_id"] for x in opp]})}
            ps.comparisons.append(rec)
            if not (c["preferred"] in act and c["over"] in act):
                rec["note"] = "比較の一方が有効な希望でない。項目を自動で追加せず、両方が有効になるまで掛けない"
            if opp:
                ps.other.append(dict(ev, needs_clarification="変更の印のない逆向きの比較。両方を残し確認する"))
                return {"class": "contradiction", "log": self._recompute(q, "contradiction_kept", ev, {"opposite": [x["ev_id"] for x in opp]})}
            return {"class": "priority", "log": self._recompute(q, "priority_update", ev)}
        # 重みに入らない根拠
        ps.other.append(ev)
        extra = {}
        if k == "conditional_concession":
            extra["note"] = "条件付き譲歩。重みは更新しない（量が未確定。全域の重みへ一般化しない）"
        elif k == "acceptance":
            extra["note"] = "この案の受容。以後の削減の許可に変換しない"
        elif k == "op_goal":
            extra["note"] = "今回の操作目標。量・目標面積・優先度は未確定"
        elif k == "conditional_wish":
            extra["note"] = "条件付きの希望。日常の配置評価では条件外（分母に入れない）"
        elif k == "unsupported":
            extra["note"] = "未対応の内容。評価項目を作らない"
        return {"class": k, "log": self._log_no_change(q, ev, extra=extra)}

    def integrity(self, scene_state=None):
        """参照の確認: 根拠・希望が指す領域・物体が現在の状態にあるか。物体の削除は希望の取り下げではない（target_missing を記録）。"""
        problems = []
        for q, ps in self.p.items():
            for it, w in ps.wishes.items():
                if it not in ITEMS:
                    problems.append({"person": q, "wish": w["wish_id"], "problem": "unknown_item"})
                for r in (w.get("region_ids") or []):
                    if scene_state is not None and r not in scene_state.regions:
                        problems.append({"person": q, "wish": w["wish_id"], "problem": "target_missing", "region": r,
                                         "note": "領域が無い。希望は取り下げとしない（確認が必要）"})
            for ev in ps.evidence:
                for oid in ((ev.get("target") or {}).get("object_ids") or []):
                    if scene_state is not None and oid not in scene_state.objects:
                        problems.append({"person": q, "ev": ev["ev_id"], "problem": "target_missing", "object": oid,
                                         "note": "物体が削除された。本人の取り下げではない"})
            for c in ps.comparisons:
                if c["status"] == "active" and not (c["preferred"] in ps.active_items() and c["over"] in ps.active_items()):
                    problems.append({"person": q, "ev": c["ev_id"], "problem": "comparison_item_inactive", "severity": "info",
                                     "note": "比較の一方が有効でないため掛けていない（記録は保持）"})
        return problems


VERSION = PW_VERSION
