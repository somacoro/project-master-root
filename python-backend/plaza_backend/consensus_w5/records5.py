"""人物別の記録（pw-records-v5、開発版）。v4 の RecordStore4 を継承し、継続的な重み更新に使わずに保持するものを足す。

  持続性が未確定の比較（importance_comparison で persistence_unresolved）
      … 継続的な比較（comparisons）に入れない。設定 unknown_persistence_policy で分ける:
          "this_turn_only"（既定）: 確定している部分（向き・今の発話であること）だけを使い、その巡の選択にだけその場の優先として掛ける。次の巡には持ち越さない
          "hold"                : その巡にも使わない（確認待ちだけ）
        どちらでも、今後も続くかを本人に確認する質問の案を残す（今回は送らない）
  比較の相手のない重視（emphasis）… 記録するだけ（重みは変えない）。何と比べてかを確認する質問の案を残す
  下限の表明（wish で direction=maintain・floor_statement）… v2 の扱い（増やす希望があれば再言及、なければ保留）に加えて floor の一覧に残す。
        今の採点には「減らさない」を保証する項がないので、選択には使わない（未対応として記録する）
変えないもの: ベイズ更新の規則・尤度・重みの初期分布・人物間の集約。単なる言及・不満・希望の再要求・反復で重みを上げない（v0〜v4 と同じ）。
  受容・条件付き受容・保留・修正要求は、その案への反応として記録するだけで、希望・比較・重みを変えない。
"""
from ..consensus_w4.records4 import RecordStore4
from . import RECORDS5_VERSION

NEW_LISTS5 = ("emphasis", "floor", "pending_persistence")
SETTINGS5 = {"unknown_persistence_policy": "this_turn_only"}


class RecordStore5(RecordStore4):
    version = RECORDS5_VERSION

    def __init__(self, persons, settings=None):
        s = dict(settings or {})
        self.s5 = {k: s.pop(k, v) for k, v in SETTINGS5.items()}
        super().__init__(persons, s)
        for ps in self.p.values():
            for k in NEW_LISTS5:
                ps.lists[k] = []

    def _sig(self, q):
        d = super()._sig(q)
        ps = self.p[q]
        d["situational"] = [f"{e.get('base_proposal_id')}:{e['comparison']['preferred']}>{e['comparison']['over']}" + (":unknown_persistence" if e.get("persistence_unresolved") else "")
                            for e in ps.lists["situational"]]
        d["pending_persistence"] = [f"{e.get('base_proposal_id')}:{e['comparison']['preferred']}>{e['comparison']['over']}" for e in ps.lists.get("pending_persistence", [])]
        d["emphasis"] = [f"{e['target']['item']}" for e in ps.lists.get("emphasis", [])]
        d["floor"] = [f"{e['target']['item']}" for e in ps.lists.get("floor", [])]
        d["tolerance"] = [f"{e['target']['item']}:{e.get('direction')}:{(e.get('valid') or {}).get('scope')}:{e.get('base_proposal_id')}" for e in ps.lists["tolerance"]]
        d["concessions"] = [f"{e.get('base_proposal_id')}:{e['comparison']['preferred']}>{e['comparison']['over']}" for e in ps.lists["concessions"]]
        return d

    def _apply3(self, ev):
        q = ev["person"]
        ps = self.p[q]
        k = ev["kind"]
        if k == "importance_comparison" and ev.get("persistence_unresolved"):
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            ps.lists["pending_persistence"].append(ev)
            c = ev["comparison"]
            ps.lists["questions"].append({"person": q, "about_ev_id": ev["ev_id"], "utterance_id": ev.get("utterance_id"), "asked": False,
                                          "text_draft": f"『{c['preferred']} を {c['over']} より重視』は、今回の案についてだけでしょうか。今後の案でも同じでしょうか。",
                                          "note": "質問文の案。今回は対話をしていないので送っていない"})
            if self.s5["unknown_persistence_policy"] == "this_turn_only":
                ps.lists["situational"].append(ev)
                return {"class": "priority_direction_this_turn_only", "weight_update_persistent": False, "log": self._nolog(q, ev, "persistence_unknown_this_turn_only")}
            return {"class": "priority_held_persistence_unknown", "weight_update_persistent": False, "log": self._nolog(q, ev, "persistence_unknown_held")}
        if k == "emphasis":
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            ps.lists["emphasis"].append(ev)
            ps.lists["questions"].append({"person": q, "about_ev_id": ev["ev_id"], "utterance_id": ev.get("utterance_id"), "asked": False,
                                          "text_draft": f"『{ev['target']['item']}』を、何と比べて重視しますか。", "note": "質問文の案。今回は送っていない"})
            return {"class": "emphasis_no_comparator", "weight_update_persistent": False, "log": self._nolog(q, ev, "emphasis_recorded_only")}
        r = super()._apply3(ev)
        if k == "wish" and ev.get("floor_statement"):
            ps.lists["floor"].append(dict(ev, ev_id=ps.evidence[-1].get("ev_id"), used_in_selection=False,
                                          note="今の量を保ちたいという表明。今の採点に下限の項がないので選択には使わない（未対応）"))
            r = dict(r, floor_recorded=True)
        return r

    # ------------------------------------------------------------ その巡で有効な情報（履歴に残っているだけの情報と分ける）
    def effective(self, q, base_id):
        """base_id の案に対する次案の選択で、人物 q について実際に使われる情報と、保存されているだけの情報。"""
        ps = self.p[q]
        pm = {m: self.person_model(q, m, base_id) for m in ("A", "B", "E")}
        og = [g for g in self.op_goals_active(base_id) if g["person"] == q]
        return {"base_proposal_id": base_id,
                "used_in_selection": {
                    "weights": {m: pm[m]["weights"] for m in pm}, "active_wishes": sorted(f"{w['item']}|{w['scope_key']}" for w in ps.active_wishes()),
                    "comparisons_applied": pm["B"]["comparisons_applied"], "situational_applied": pm["B"]["situational_applied"],
                    "sufficiency": {f"{k[0]}|{k[1]}": v for k, v in sorted(pm["B"]["suff"].items())},
                    "op_goals_usable": sorted(f"{g['target']['item']}:{g.get('goal_type', 'direction')}:{g.get('direction')}" for g in og if g["usable"])},
                "stored_not_used": {
                    "op_goals_unusable": sorted(f"{g['target']['item']}:{g.get('goal_type', 'direction')}:{g.get('direction')}" for g in og if not g["usable"]),
                    "op_goals_other_proposals": sorted(f"{e['base_proposal_id']}:{e['target']['item']}" for e in ps.lists["op_goals"] + ps.lists["restore"] if e.get("base_proposal_id") != base_id),
                    "situational_other_proposals": [s for s in self._sig(q)["situational"] if not s.startswith(f"{base_id}:")],
                    "held_wishes": pm["B"]["held"], "tolerance": self._sig(q)["tolerance"], "concessions": self._sig(q)["concessions"], "floor": self._sig(q)["floor"],
                    "emphasis": self._sig(q)["emphasis"], "pending_persistence": self._sig(q)["pending_persistence"],
                    "reactions": self._sig(q)["reactions"], "n_clarification": len(ps.lists["clarification"]), "n_unsupported": len(ps.lists["unsupported"]),
                    "n_questions": len(ps.lists["questions"])}}
