"""人物別の記録（pw-records-v7、開発版）。v6 の RecordStore6 を継承し、水準（最低水準・現在量の維持の下限）と、個別の物体の移動の依頼を足す。

区別して保持するもの（v6 までに加えて）:
  最低水準（level_goal・bound=min）      … 「12 席以上ほしい」「東西それぞれ少なくとも 3 席」「440 m² 以上の芝生」。項目・範囲・数・単位・発話ID。
                                            達成したかを候補ごとに判定する。満たした後の追加の利益は変えない（十分性ではない）
  現在量の維持の下限（bound=floor_current）… 「今より減らしたくない」。発話時の基準案での値を下限にする
  移動の依頼（op_goal・goal_type=object_move）… 今回だけ。対象の物体（公開の配置から一意に決まったもの）と、述べた向き
同じ人物が同じ項目・範囲・種類（min／floor）の水準を後で述べたら、後の発話で置き換える（前のものは superseded。記録は消さない）。同じ値なら再言及。
十分性（12 席で十分）・今回の操作目標（12 席にしてほしい）・重要度（座席を重視する）は、v6 までの別の記録のまま（水準にしない）。
変えないもの: 重み仮説・尤度・一様事前分布・比較の反復／変更／矛盾の扱い・順位重み E・その場の優先の扱い（v6）。水準と移動は重みを変えない。
"""
from ..consensus_w2 import wishset2 as W2
from ..consensus_w6.records6 import RecordStore6
from . import RECORDS7_VERSION

NEW_LISTS7 = ("levels", "moves")


def level_key(e):
    t = e["target"]
    return (t["item"], W2.scope_key(t.get("scope")), "floor" if e["level"]["bound"] == "floor_current" else e["level"]["bound"])


class RecordStore7(RecordStore6):
    version = RECORDS7_VERSION

    def __init__(self, persons, settings=None):
        super().__init__(persons, settings)
        for ps in self.p.values():
            for k in NEW_LISTS7:
                ps.lists[k] = []

    def _sig(self, q):
        d = super()._sig(q)
        ps = self.p[q]
        d["levels"] = sorted(f"{k[0]}|{k[1]}:{k[2]}>={e['level']['value']}:{e.get('status', 'active')}" for e in ps.lists.get("levels", []) for k in [level_key(e)])
        d["moves"] = [f"{e.get('base_proposal_id')}:{(e.get('target') or {}).get('object_id')}:{((e.get('move') or {}).get('destination') or {}).get('toward')}:{'usable' if e.get('usable') else 'held'}"
                      for e in ps.lists.get("moves", [])]
        return d

    def _apply3(self, ev):
        q = ev["person"]
        ps = self.p[q]
        k = ev["kind"]
        if k == "level_goal":
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}", status="active")
            ps.evidence.append(ev)
            key = level_key(ev)
            same = [e for e in ps.lists["levels"] if e.get("status") == "active" and level_key(e) == key]
            cls = "level_new"
            for e in same:
                cls = "level_restated" if abs(e["level"]["value"] - ev["level"]["value"]) < 1e-9 else "level_updated"
                e["status"] = "superseded"
                e["superseded_by"] = ev.get("utterance_id")
            ps.lists["levels"].append(ev)
            return {"class": cls, "item": key[0], "scope_key": key[1], "log": self._nolog(q, ev, "level_recorded_no_weight_change")}
        if k == "op_goal" and ev.get("goal_type") == "object_move":
            ps.counter += 1
            ev = dict(ev, ev_id=ev.get("ev_id") or f"{q}:e{ps.counter:03d}")
            ps.evidence.append(ev)
            ps.lists["moves"].append(ev)
            return {"class": "object_move" if ev.get("usable") else "object_move_held", "log": self._nolog(q, ev, "move_request_no_weight_change")}
        return super()._apply3(ev)

    def levels_active(self):
        out = []
        for q, ps in self.p.items():
            for e in ps.lists["levels"]:
                if e.get("status") == "active":
                    out.append(dict(e, person=q))
        return out

    def moves_active(self, base_id):
        out = []
        for q, ps in self.p.items():
            for e in ps.lists["moves"]:
                if e.get("base_proposal_id") == base_id:
                    out.append(dict(e, person=q))
        return out
