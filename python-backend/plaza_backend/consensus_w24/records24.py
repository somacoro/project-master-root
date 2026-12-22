"""人物別の記録（pw-records-v24、開発版・未採用）。RecordStore19 に『優先だけの取り消し』を足す（重みの式・尤度・選択・ほかの記録の扱いは変えない）。records23 は変えない。

priority_withdrawal24 の適用: 取り消しの対象の比較を、有効な比較（継続・今回限り）と照合し、一つに決まる時だけ、その比較を無効にする。
  対の決め方（どれも公開発話か、その発話から取得した情報）
    1. I′ が取り消しの節から比較として返した対  2. 取り消しの節の『BよりA』の語が、有効な比較の根拠の発話の部分にそのまま現れる  3. 語を支援側の語彙で項目に直した対
    得られた答えが食い違う時・有効な比較に対応がない時は、対象未確定として何も消さない
  対を述べていない時: その項目を優先する有効な比較が一つの対だけなら、それを指すと読む。二つ以上の対があれば対象未確定
  有効期間: 述べた期間と同じ種類の比較だけを消す。同じ対が継続と今回限りの両方にあり、期間を述べていない時と、『今回は、…の優先を取り消す』のように取り消し自体が今回だけと読める時は、期間未確定
  『全部』などで全ての優先の取り消しを明示した時だけ、該当する比較を全て消す
未確定の取り消しは、状態・候補・理由を記録し（確認が要る記録）、重みは変えない。希望（wishes）・数量の水準（levels・max_levels13）・今回の依頼（op_goals）・十分性は、どの場合も変えない。
"""
from ..consensus_w19.records19 import RecordStore19
from . import RECORDS24_VERSION
from .interpret24 import KIND24

APPLIED = "applied"
STATUS24 = {APPLIED: "対象の比較だけを取り消した", "no_active_priority": "有効な優先がない（何も変えない）", "no_active_priority_for_item": "その項目を優先する有効な比較がない（何も変えない）", "pair_not_active": "述べた対の優先が、有効な比較にない（何も変えない。別の比較を消さない）",
            "target_unresolved": "対象の比較が一つに決まらない（何も消さない。確認が要る）", "period_unresolved": "取り消す優先の有効期間が決まらない（何も消さない。確認が要る）", "period_not_active": "述べた有効期間の優先が、有効な比較にない（何も変えない）"}
UNRESOLVED24 = ("target_unresolved", "period_unresolved")


def select_targets24(cands, item, pair_iprime, words, validity, all_):
    """cands: [{"pair": (優先, 対する側), "kind": "persistent"|"this_turn"|"unknown", "span": 根拠の文, "ref": 記録}]。戻り値: (状態, 消す候補, 決め方)。"""
    if not cands:
        return "no_active_priority", [], None
    basis, pool = None, cands
    if pair_iprime or words:
        found = {}
        if pair_iprime:
            found["iprime_pair"] = {c["pair"] for c in cands if c["pair"] == tuple(pair_iprime)}
        if words:
            lit = [f"{words['over']}{y}{words['preferred']}" for y in ("より", "よりも")]
            found["same_words_in_source"] = {c["pair"] for c in cands if any(x in (c.get("span") or "") for x in lit)}
            if words.get("preferred_item") and words.get("over_item") and words["preferred_item"] != words["over_item"]:
                found["word_items"] = {c["pair"] for c in cands if c["pair"] == (words["preferred_item"], words["over_item"])}
        keys = set().union(*found.values())
        if len(keys) != 1:
            named = {p for p in ([pair_iprime[0]] if pair_iprime else []) + ([words["preferred_item"]] if words and words.get("preferred_item") else []) + ([item] if item else [])}
            both_known = bool(pair_iprime) or bool(words and words.get("preferred_item") and words.get("over_item"))
            if not keys and both_known:
                return ("pair_not_active" if any(c["pair"][0] in named for c in cands) else "no_active_priority_for_item"), [], "pair"
            return "target_unresolved", [], "pair"
        key = next(iter(keys))
        if item is not None and item not in key:                              # I′ の対象の項目が、公開の語の対のどちらでもない
            return "target_unresolved", [], "pair_and_item_conflict"
        pool, basis = [c for c in cands if c["pair"] == key], "+".join(k for k, v in found.items() if v)
    elif item is not None:
        pool, basis = [c for c in cands if c["pair"][0] == item], "item"
        if not pool:
            return "no_active_priority_for_item", [], basis
    else:
        basis = "only_one_active" if not all_ else "all"
    if len({c["pair"] for c in pool}) > 1 and not all_:
        return "target_unresolved", [], basis
    kinds = {"persistent" if c["kind"] == "persistent" else "this_turn" for c in pool}
    if validity in ("this_turn", "persistent"):
        pool = [c for c in pool if (c["kind"] == "persistent") == (validity == "persistent")]
        if not pool:
            return "period_not_active", [], basis
    elif validity == "withdraw_this_time" and "persistent" in kinds:
        return "period_unresolved", [], basis
    elif len(kinds) > 1 and not all_:
        return "period_unresolved", [], basis
    return APPLIED, pool, basis + ("+all" if all_ else "")


class RecordStore24(RecordStore19):
    version = RECORDS24_VERSION

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for ps in self.p.values():
            ps.lists.setdefault("situational_withdrawn24", [])
            ps.lists.setdefault("priority_withdrawals24", [])

    def _candidates24(self, q, base):
        ps = self.p[q]
        src = {e.get("ev_id"): e.get("span") for e in ps.evidence}
        out = [{"pair": (c["preferred"], c["over"]), "kind": "persistent", "span": src.get(c["ev_id"]), "ref": c, "ev_id": c["ev_id"]} for c in ps.comparisons if c["status"] in ("active", "pending_confirmation")]
        gone = {x["ev_id"] for x in self.situational_effective(q, base)[1] if x["reason"] == "superseded_same_turn"}
        for e in ps.lists["situational"]:
            if e.get("base_proposal_id") == base and e.get("ev_id") not in gone:
                out.append({"pair": (e["comparison"]["preferred"], e["comparison"]["over"]), "kind": "unknown" if e.get("persistence_unresolved") else "this_turn", "span": e.get("span"), "ref": e, "ev_id": e.get("ev_id")})
        return out

    def _apply3(self, ev):
        if ev.get("kind") != KIND24:
            return super()._apply3(ev)
        q = ev["person"]
        ps = self.p[q]
        base = ev.get("base_proposal_id")
        cands = self._candidates24(q, base)
        ps.counter += 1
        ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
        ps.evidence.append(ev)
        st, hit, basis = select_targets24(cands, (ev.get("target") or {}).get("item"), ev.get("pair_iprime24"), ev.get("words24"), ev.get("validity24"), ev.get("all24"))
        hc, hs = [c for c in hit if c["kind"] == "persistent"], [c for c in hit if c["kind"] != "persistent"]
        brief = lambda xs: [{"ev_id": c["ev_id"], "preferred": c["pair"][0], "over": c["pair"][1], "kind": c["kind"]} for c in xs]  # noqa: E731
        rec = {"utterance_id": ev.get("utterance_id"), "ev_id": ev["ev_id"], "span": ev.get("span"), "item": (ev.get("target") or {}).get("item"), "clause": ev.get("clause"), "words": ev.get("words24"), "pair_iprime": ev.get("pair_iprime24"), "period_stated": ev.get("validity24"), "all_stated": ev.get("all24"),
               "base_proposal_id": base, "status": st, "status_text": STATUS24[st], "resolved_by": basis, "needs_confirmation": st in UNRESOLVED24, "active_before": brief(cands), "withdrawn_comparisons": [c["ev_id"] for c in hc], "withdrawn_situational": [c["ev_id"] for c in hs],
               "kept_comparisons": brief([c for c in cands if not any(c is x for x in hit)]), "wishes_kept": sorted(f"{w['item']}|{w['scope_key']}" for w in ps.active_wishes())}
        ps.lists["priority_withdrawals24"].append(rec)
        for c in hc:
            c["ref"]["status"], c["ref"]["superseded_by"] = "priority_withdrawn24", ev["ev_id"]
        for c in hs:
            ps.lists["situational_withdrawn24"].append(dict(c["ref"], withdrawn_by=ev["ev_id"], withdrawn_utterance_id=ev.get("utterance_id")))
        ps.lists["situational"] = [e for e in ps.lists["situational"] if not any(e is c["ref"] for c in hs)]
        log = self._recompute(q, KIND24, ev, {"withdrawn": rec["withdrawn_comparisons"]}) if hc else self._nolog(q, ev, f"{KIND24}_{st}")
        return {"class": KIND24 if hit else f"{KIND24}_{st}", "log": log}

    def export_records(self, q):
        out = super().export_records(q)
        for r in self.p[q].lists["priority_withdrawals24"]:
            out.append({"type": KIND24, "person": q, "item": r["item"], "status": r["status"], "utterance_ids": [r["utterance_id"]], "spans": [r["span"]], "base_proposal_id": r["base_proposal_id"],
                        "detail": {k: r[k] for k in ("resolved_by", "needs_confirmation", "period_stated", "active_before", "withdrawn_comparisons", "withdrawn_situational", "kept_comparisons")}})
        return out
