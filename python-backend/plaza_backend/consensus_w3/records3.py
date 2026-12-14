"""人物別の記録（pw-records-v3、開発版）。v2 の WishStore2（範囲つき希望・重み仮説・比較）を継承し、次を足す。

区別して保持するもの（どれも 人物・発話ID・原文・参照案ID・対象・適用条件・有効期間・変更前後・出所 を持つ）:
  希望（対象・項目・範囲・向き）／希望間の重要度（継続的な比較）／その場の優先（今回だけ）／現在の達成（案ごとに再計算）／十分性／
  今回の操作目標（向き・目標水準・数量）／明示された許容条件／条件付きの譲歩／特定の案への受容・修正要求・保留／未確定・未対応。
有効期間（valid.scope）: persistent（取り下げ・変更まで）／until_changed（十分性・許容条件。本人の後の発話で変わるまで）／
  this_turn（今回の次案の選択だけ）／this_proposal（その案だけ）／conditional（条件が成り立つ時だけ）。
矛盾する比較（変更の印のない逆向き）の扱いを三つに分けて記録する:
  flagged_internally … 内部で確認待ちと記録した（v0・v2 もここまで）
  weight_update_held … 実際に重み更新を保留した（contradiction_policy="hold_new_until_confirmed" の時だけ True。v0 の基準 keep_both_and_flag では False）
  question_asked     … 本人へ質問した（今回は対話をしていないので常に False。質問文の案だけ作る）
未確定の範囲（unresolved_policy）:
  site_fallback  … v2 の挙動（内訳が全て未確定なら敷地全体で代用）。比較のために残す
  hold_renorm    … 未確定の希望は保留。親項目に評価できる内訳がなければ、その項目を重みの分母から外す（評価できる項目で事後分布を作る。
                   比較は両方の項目が評価できる時だけ掛け、保留中は set_aside に残す）。範囲が確定したら通常の希望集合の変化として作り直す
  hold_keep_mass … 未確定の項目も分母に残し、その項目の満たされ方を全候補で 0 とする（他の項目の重みは動かない。対照）
重みの方式: A 等重み／B 継続的な比較による事後の期待重み／E 固定順位重み（比較と整合する順位の全ての並びで式9の重みを平均。学習しない）。
  十分性・操作目標・許容条件・範囲は方式によらず共通（同じ人物モデルで重みだけを置き換える）。
B+（開発用の対照。採用しない）: 条件付きの譲歩を、基準案ごとに1回だけ、弱い比較（β_plus）として事後分布に掛ける。その場の優先・受容・訂正の回数は使わない。
"""
import copy
import itertools

from ..consensus_w.weights import equal_weights, lik_issue_comparison, posterior
from ..consensus_w2 import wishset2 as W2
from . import RECORDS3_VERSION

SETTINGS3 = {"records_version": RECORDS3_VERSION, "contradiction_policy": "keep_both_and_flag", "unresolved_policy": "hold_renorm",
             "sufficiency_validity": "until_changed", "bplus_beta": 0.5, "bplus_once_per_base": True,
             "rechange_resolves_contradiction": True}   # 矛盾の後に変更の印つきで一方を言い直したら、逆向きの比較を置き換える（v0・v2 は反復扱いで矛盾が残る）
NEW_LISTS = ("restore", "reactions", "situational", "questions")


def rank_weights(items, comparisons):
    """E: 比較と整合する順位の並び（線形拡大）ごとに式9の重み (n−r+1)/Σ を当てて平均する。比較なし・矛盾で並びがなければ等重み。"""
    items = sorted(items)
    K = len(items)
    if K == 0:
        return {}
    rel = [(c["preferred"], c["over"]) for c in comparisons if c["preferred"] in items and c["over"] in items]
    tot = K * (K + 1) / 2.0
    acc, n = {it: 0.0 for it in items}, 0
    for perm in itertools.permutations(items):
        pos = {it: i for i, it in enumerate(perm)}
        if all(pos[a] < pos[b] for a, b in rel):
            n += 1
            for it in items:
                acc[it] += (K - pos[it]) / tot
    if n == 0:
        return equal_weights(items)
    return {it: round(v / n, 10) for it, v in acc.items()}


class RecordStore3(W2.WishStore2):
    version = RECORDS3_VERSION

    def __init__(self, persons, settings=None):
        s = dict(SETTINGS3, **(settings or {}))
        super().__init__(persons, {k: v for k, v in s.items() if k not in SETTINGS3 or k == "contradiction_policy"})
        self.s3 = s
        for ps in self.p.values():
            for k in NEW_LISTS:
                ps.lists[k] = []
        self.change_log = []

    # ------------------------------------------------------------ 参照
    def _sig(self, q):
        ps = self.p[q]
        return {"active_wish_keys": sorted(f"{w['item']}|{w['scope_key']}" for w in ps.active_wishes()),
                "held_wish_keys": sorted(f"{k[0]}|{k[1]}" for k, w in ps.wishes.items() if w["status"] == "held_needs_new_evaluation"),
                "comparisons": sorted(f"{c['preferred']}>{c['over']}:{c['status']}" for c in ps.comparisons),
                "weights_B": self.expected_weights(q),
                "sufficiency": sorted(f"{e['target']['item']}|{W2.scope_key(e['target'].get('scope'))}={e.get('base_value')}:{e.get('status', 'active')}"
                                      for e in ps.lists["sufficiency"]),
                "op_goals": sorted(f"{e['base_proposal_id']}:{e['target']['item']}:{e.get('goal_type', 'direction')}:{e.get('direction')}" for e in ps.lists["op_goals"] + ps.lists["restore"]),
                "reactions": [f"{e.get('base_proposal_id')}:{e.get('reaction') or e['kind']}" for e in ps.lists["reactions"] + ps.lists["acceptance"]],
                "n_questions": len(ps.lists["questions"])}

    def apply(self, ev):
        q = ev["person"]
        before = {p: self._sig(p) for p in self.p}
        r = self._apply3(ev)
        after = {p: self._sig(p) for p in self.p}
        ps = self.p[q]
        self.change_log.append({"person": q, "utterance_id": ev.get("utterance_id"), "span": ev.get("span"), "kind": ev["kind"], "class": r["class"],
                                "reference_proposal_id": ev.get("base_proposal_id"), "target": ev.get("target"), "valid": ev.get("valid"),
                                "rule": ev.get("rule"), "extractor": ev.get("extractor"), "ev_id": ps.evidence[-1].get("ev_id") if ps.evidence else None,
                                "changed": {k: {"before": before[q][k], "after": after[q][k]} for k in before[q] if before[q][k] != after[q][k]},
                                "others_changed": [p for p in self.p if p != q and before[p] != after[p]]})
        return r

    def _apply3(self, ev):
        q = ev["person"]
        ps = self.p[q]
        k = ev["kind"]
        if k == "importance_comparison" and self.s3["rechange_resolves_contradiction"] and ev.get("change_marker"):
            c = ev["comparison"]
            same = [x for x in ps.comparisons if x["status"] == "active" and (x["preferred"], x["over"]) == (c["preferred"], c["over"])]
            opp = [x for x in ps.comparisons if x["status"] in ("active", "pending_confirmation") and (x["preferred"], x["over"]) == (c["over"], c["preferred"])]
            if same and opp:
                ps.counter += 1
                ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
                ps.evidence.append(ev)
                for x in opp:
                    x["status"] = "superseded" if x["status"] == "active" else "dropped_after_change"
                    x["superseded_by"] = ev["ev_id"]
                ps.comparisons.append({"ev_id": ev["ev_id"], "preferred": c["preferred"], "over": c["over"], "utterance_id": ev.get("utterance_id"),
                                       "change_marker": True, "status": "repeat_not_counted", "resolves": [x["ev_id"] for x in opp]})
                for qd in ps.lists["questions"]:
                    qd["resolved_by"] = ev.get("utterance_id")
                return {"class": "priority_change_resolves_contradiction", "log": self._recompute(q, "priority_change", ev, {"resolved": [x["ev_id"] for x in opp]})}
        if k == "importance_comparison" and self.s3["contradiction_policy"] == "hold_new_until_confirmed":
            c = ev["comparison"]
            opp = [x for x in ps.comparisons if x["status"] == "active" and (x["preferred"], x["over"]) == (c["over"], c["preferred"])]
            if opp and not ev.get("change_marker"):
                ps.counter += 1
                ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
                ps.evidence.append(ev)
                ps.comparisons.append({"ev_id": ev["ev_id"], "preferred": c["preferred"], "over": c["over"], "utterance_id": ev.get("utterance_id"),
                                       "change_marker": False, "status": "pending_confirmation"})
                ps.lists["questions"].append(self._question(q, ev, opp[0]))
                ps.lists["clarification"].append(dict(ev, needs_clarification="変更の印のない逆向きの比較（重み更新を保留）"))
                return {"class": "contradiction_held", "flagged_internally": True, "weight_update_held": True, "question_asked": False,
                        "log": self._nolog(q, ev, "contradiction_held")}
        if k == "importance_comparison":
            r = super().apply(ev)
            if r["class"] == "contradiction":
                e2 = ps.evidence[-1]
                ps.lists["questions"].append(self._question(q, e2, None))
                r.update(flagged_internally=True, weight_update_held=False, question_asked=False)
            return r
        if k in ("situational_priority", "restore_request", "plan_reaction"):
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            ps.lists[{"situational_priority": "situational", "restore_request": "restore", "plan_reaction": "reactions"}[k]].append(ev)
            return {"class": k, "log": self._nolog(q, ev)}
        if k == "sufficiency":
            key = (ev["target"]["item"], W2.scope_key(ev["target"].get("scope")))
            for e in ps.lists["sufficiency"]:
                if (e["target"]["item"], W2.scope_key(e["target"].get("scope"))) == key and e.get("status", "active") == "active":
                    e["status"] = "superseded"
                    e["superseded_by"] = ev.get("utterance_id")
            ev = dict(ev, status="active")
            return super().apply(ev)
        if k in ("wish", "op_goal") and ev.get("direction") == "+":
            item = ev["target"]["item"]
            sk = W2.scope_key(ev["target"].get("scope"))
            strong = k == "op_goal" or ev.get("change_marker") or any(c in (ev.get("span") or "") for c in ("もっと", "さらに", "やっぱり"))
            if strong:      # 同じ人が同じ項目・範囲を増やすよう明示した → その人の十分性は置き換わる（本人の後の発話が優先）
                for e in ps.lists["sufficiency"]:
                    if e.get("status", "active") == "active" and e["target"]["item"] == item and W2.scope_key(e["target"].get("scope")) == sk:
                        e["status"] = "superseded"
                        e["superseded_by"] = ev.get("utterance_id")
        return super().apply(ev)

    def _question(self, q, ev, opp):
        c = ev["comparison"]
        return {"person": q, "about_ev_id": ev.get("ev_id"), "utterance_id": ev.get("utterance_id"), "asked": False,
                "text_draft": f"以前は『{c['over']} を {c['preferred']} より重視』と伺いました。今回は『{c['preferred']} を {c['over']} より重視』でしょうか。考えが変わりましたか。",
                "note": "質問文の案。今回は対話をしていないので送っていない"}

    def confirm(self, q, ev_id, keep):
        """保留中の比較の解消（本人の回答があった時）。keep='new' は新しい比較を有効にして古い逆向きを置き換え、'old' は新しい比較を捨てる。"""
        ps = self.p[q]
        new = next(c for c in ps.comparisons if c["ev_id"] == ev_id and c["status"] == "pending_confirmation")
        if keep == "new":
            for x in ps.comparisons:
                if x["status"] == "active" and (x["preferred"], x["over"]) == (new["over"], new["preferred"]):
                    x["status"] = "superseded"
            new["status"] = "active"
        else:
            new["status"] = "dropped_after_confirmation"
        return self._recompute(q, "confirmation_resolved", {"ev_id": ev_id, "utterance_id": new.get("utterance_id")}, {"keep": keep})

    # ------------------------------------------------------------ 人物モデル
    def _evaluable_subs(self, q):
        ps = self.p[q]
        subs, held = {}, []
        for wr in sorted(ps.active_wishes(), key=lambda r: (r["item"], r["scope_key"])):
            sc = wr["scope"]
            if sc and sc.get("kind") == "unresolved":
                held.append({"wish_id": wr["wish_id"], "item": wr["item"], "scope_key": wr["scope_key"], "reason": sc.get("reason"), "basis": sc.get("basis")})
                continue
            subs.setdefault(wr["item"], []).append({"wish_id": wr["wish_id"], "scope": sc, "scope_key": wr["scope_key"]})
        return subs, held

    def person_model(self, q, mode="B", base_id=None, policy=None):
        ps = self.p[q]
        policy = policy or self.s3["unresolved_policy"]
        if policy == "site_fallback":
            m = super().person_model(q, "A" if mode == "A" else "B", None)
            items_all = ps.active_items()
            subs, held = m["subs"], []
            items_eval = items_all
        else:
            subs, held = self._evaluable_subs(q)
            items_all = ps.active_items()
            items_eval = sorted(subs) if policy == "hold_renorm" else items_all
        comps = [{"ev_id": c["ev_id"], "preferred": c["preferred"], "over": c["over"]} for c in ps.active_comparisons()]
        situ = [{"ev_id": e["ev_id"], "preferred": e["comparison"]["preferred"], "over": e["comparison"]["over"]}
                for e in ps.lists["situational"] if base_id is not None and e.get("base_proposal_id") == base_id]
        if mode == "A":
            w = equal_weights(items_eval)
        elif mode == "E":
            w = rank_weights(items_eval, comps + situ)
        elif mode == "Bplus":
            w = self._bplus(q, items_eval, comps + situ)
        else:
            w = dict(posterior(items_eval, comps + situ, self.settings)["expected"])
        suff = {}
        for e in ps.lists["sufficiency"]:
            if e.get("status", "active") != "active" or e.get("base_value") is None:
                continue
            sc = e["target"].get("scope")
            if sc and sc.get("kind") == "unresolved":
                continue
            suff[(e["target"]["item"], W2.scope_key(sc))] = e["base_value"]
        return {"weights": w, "subs": subs, "suff": suff, "held": held, "items_all": items_all, "items_evaluable": items_eval,
                "zero_items": [it for it in items_all if it not in subs] if policy == "hold_keep_mass" else [],
                "policy": policy, "mode": mode, "comparisons_applied": [c["ev_id"] for c in comps if c["preferred"] in items_eval and c["over"] in items_eval],
                "comparisons_set_aside": [c["ev_id"] for c in comps if not (c["preferred"] in items_eval and c["over"] in items_eval)],
                "situational_applied": [c["ev_id"] for c in situ]}

    def _bplus(self, q, items, comps):
        """開発用の対照: 条件付きの譲歩を基準案ごとに1回、弱い比較（β_plus）として掛ける。"""
        ps = self.p[q]
        post = posterior(items, comps, self.settings)
        H, qd = post["H"], list(post["post"])
        if not H:
            return {}
        seen = set()
        for e in ps.lists["concessions"]:
            c = e.get("comparison") or {}
            key = (e.get("base_proposal_id"), c.get("preferred"), c.get("over"))
            if c.get("preferred") not in items or c.get("over") not in items or (self.s3["bplus_once_per_base"] and key in seen):
                continue
            seen.add(key)
            L = [lik_issue_comparison(h, c["preferred"], c["over"], self.s3["bplus_beta"]) for h in H]
            qd = [a * b for a, b in zip(qd, L)]
            z = sum(qd)
            qd = [a / z for a in qd]
        return {it: round(sum(a * h[it] for a, h in zip(qd, H)), 10) for it in sorted(items)}

    def op_goals_active(self, base_id):
        out = []
        for q, ps in self.p.items():
            for e in ps.lists["op_goals"] + ps.lists["restore"]:
                if e.get("base_proposal_id") != base_id:
                    continue
                sc = e["target"].get("scope")
                usable = e.get("usable", True) and not (sc and sc.get("kind") == "unresolved")
                if e.get("goal_type", "direction") == "direction":
                    usable = usable and e.get("direction") in ("+", "-", "maintain")
                out.append(dict(e, person=q, usable=usable))
        return out

    def tolerances_active(self, base_id):
        """今回だけの明示された許容（条件付きの譲歩に含まれるもの）。選択の制約にはせず、結果の記述に使う。"""
        out = []
        for q, ps in self.p.items():
            for e in ps.lists["concessions"]:
                if e.get("base_proposal_id") == base_id and e.get("explicit_tolerance"):
                    out.append(dict(e["explicit_tolerance"], person=q, ev_id=e.get("ev_id"), utterance_id=e.get("utterance_id")))
        return out

    def snapshot3(self, q):
        ps = self.p[q]
        d = self._sig(q)
        d["wishes"] = {f"{k[0]}|{k[1]}": {"status": w["status"], "direction": w["direction"], "scope": w["scope"], "utterance_ids": w["utterance_ids"],
                                           "relation": w.get("relation"), "evaluability": w.get("evaluability"), "base_proposal_id": w.get("base_proposal_id")}
                       for k, w in sorted(ps.wishes.items())}
        d["lists"] = {k: len(v) for k, v in sorted(ps.lists.items())}
        d["questions"] = copy.deepcopy(ps.lists["questions"])
        d["weights"] = {m: self.person_model(q, m)["weights"] for m in ("A", "B", "E")}
        return d
