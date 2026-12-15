"""人物別の記録（pw-records-v6、開発版。R2 の実験限定の規則）。v5 の RecordStore5 を継承し、その場の優先の重複だけを直す。

v5 までの挙動（確認した反例は analysis/spatial_step2_pw_v6.py local の ①）:
  その巡の重みは、継続的な比較（有効なもの）と、その場の優先（今回限りの優先・持続性が未確定の比較。基準案が同じもの）を、全て尤度として掛けていた。
  継続的な比較は「同じ向きの反復は数えない」（v0 の repeat_policy=count_once）だが、その場の優先には同じ扱いがなく、
    a. 同じ巡に同じ向きのその場の優先が2件（言い直し・I′ が1発話から2件出した・同じ内容の再送）
    b. 有効な継続的な比較と同じ向きの、その場の優先（「今回も座席を優先で」）
  で、同じ優先関係が独立の証拠として複数回掛かった（2項目・比較1件の B の重み 0.6333 が、2回で 0.70 になる）。
v6 の扱い（settings の situational_dedup=True。False で v5 と同じ挙動）:
  その巡で使うその場の優先を、人物モデルを作る時に次の順で決める（記録そのものは消さない。使わなかった理由を残す）。
    1. 変更の印（やっぱり等）のある優先は、同じ巡の、それより前の逆向きの優先を置き換える（superseded_same_turn）
    2. 同じ巡の同じ向きの2件目以降は数えない（repeat_same_turn）
    3. 有効な継続的な比較と同じ向きのものは数えない（covered_by_persistent。継続的な比較が既に同じ関係を表している）
  変更の印のない逆向き（継続的な比較と逆のその場の優先、同じ巡の逆向きの2件）は、v5 と同じく両方を掛ける（打ち消し合う）。
  これは尤度の扱いに関わるので今回は変えず、逆向きがあったことを印（conflicts）として残す（相談事項）。
当巡限定の比較は、基準案が同じ巡の選択にだけ使い、次の巡には持ち越さない（v3〜v5 と同じ。person_model の base_id で決まる）。
変えないもの: 尤度（Luce、β=1）・重み仮説（格子 0.1）・一様事前分布・継続的な比較の反復／変更／矛盾の扱い・順位重み E の式。
"""
from ..consensus_w5.records5 import RecordStore5
from . import RECORDS6_VERSION

SETTINGS6 = {"situational_dedup": True}


class RecordStore6(RecordStore5):
    version = RECORDS6_VERSION

    def __init__(self, persons, settings=None):
        s = dict(settings or {})
        self.s6 = {k: s.pop(k, v) for k, v in SETTINGS6.items()}
        super().__init__(persons, s)

    def situational_effective(self, q, base_id):
        """その巡（基準案 base_id）で使うその場の優先と、使わないものの理由。戻り値: (使う ev の列, [{ev_id, reason, ...}], 逆向きの印の列)。"""
        ps = self.p[q]
        entries = [e for e in ps.lists["situational"] if base_id is not None and e.get("base_proposal_id") == base_id]
        if not self.s6["situational_dedup"]:
            return entries, [], []
        key = lambda e: (e["comparison"]["preferred"], e["comparison"]["over"])  # noqa: E731
        aside, alive = [], []
        for e in entries:
            a, b = key(e)
            if e.get("change_marker"):
                for x in list(alive):
                    if key(x) == (b, a):
                        alive.remove(x)
                        aside.append({"ev_id": x.get("ev_id"), "reason": "superseded_same_turn", "by": e.get("ev_id")})
            if any(key(x) == (a, b) for x in alive):
                aside.append({"ev_id": e.get("ev_id"), "reason": "repeat_same_turn"})
                continue
            alive.append(e)
        active = {(c["preferred"], c["over"]) for c in ps.active_comparisons()}
        use, conflicts = [], []
        for e in alive:
            a, b = key(e)
            if (a, b) in active:
                aside.append({"ev_id": e.get("ev_id"), "reason": "covered_by_persistent"})
                continue
            if (b, a) in active:
                conflicts.append({"ev_id": e.get("ev_id"), "kind": "opposes_persistent_comparison"})
            if any(key(x) == (b, a) for x in use):
                conflicts.append({"ev_id": e.get("ev_id"), "kind": "opposes_same_turn_priority"})
            use.append(e)
        return use, aside, conflicts

    def person_model(self, q, mode="B", base_id=None, policy=None):
        ps = self.p[q]
        use, aside, conflicts = self.situational_effective(q, base_id)
        orig = ps.lists["situational"]
        ps.lists["situational"] = use
        try:
            m = super().person_model(q, mode, base_id, policy)
        finally:
            ps.lists["situational"] = orig
        m["situational_set_aside"] = aside
        m["situational_conflicts"] = conflicts
        return m

    def effective(self, q, base_id):
        d = super().effective(q, base_id)
        _, aside, conflicts = self.situational_effective(q, base_id)
        d["used_in_selection"]["situational_set_aside"] = aside
        d["used_in_selection"]["situational_conflicts"] = conflicts
        return d
