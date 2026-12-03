"""ゲート＋限定履歴制御の経路 nextver-gate-v2（2026-12-04）。gated.py（nextver-gate-v1、凍結に含まれる）は変えない。

v1 からの違い:
- R の判定を gate_v2（gate-vr-v2: 操作対象の指定と転用制限を区別）にした。
- eval_snapshot に、その時点の述べられた距離の記録（stated_items）・要求と手番の対応表（turn_map）・v1.1 の距離の証拠（dp_evidence）を残す。
  固定履歴の追加診断（短版・負荷版の入力の作り直し、例示状態の追加）で、同じ関数から V/R・制御後の入力を作り直すため。
条件・入力の作り方（condition_input）・選択器（GateSelector）・共通プロンプトは v1 と同じ。
"""
import copy

from . import gate_v2 as GT2
from . import gated as GD1
from . import history_control as HC
from .session import SessionServiceV15

VERSION = "nextver-gate-v2"
CONDITIONS = GD1.CONDITIONS
VERSIONS = {**GD1.VERSIONS, "gate_path": VERSION, "gate": GT2.VERSION}
condition_input = GD1.condition_input
GateSelector = GD1.GateSelector
payload_hash = GD1.payload_hash


def gate_pack(st, dp, state, ctx, common, turn_map=None):
    g = GT2.assess(st, state, ctx, dp)
    cc, cs, log = HC.control_view(common, state, g, st, turn_map) if g["R"] else (None, None, {"version": HC.VERSION, "restrictions": []})
    return {"gate": g, "control_common": cc, "control_state": cs, "control_log": log}


class SessionServiceGateV2(GD1.SessionServiceGate):
    def _versions(self):
        return {**super()._versions(), **VERSIONS}

    def _select(self, s, edit, scene, cands, utterance, dres=None):
        cond = s.pref["selection_condition"]
        rid = (getattr(s, "_nv_ctx", None) or {}).get("rid")
        if cond in CONDITIONS:
            s.pref["selection_condition"] = "no_preference"
            try:
                _, comparisons = SessionServiceV15.__mro__[1]._select(self, s, edit, scene, cands, utterance, dres)
            finally:
                s.pref["selection_condition"] = cond
            common, state, ctx = self.ab_inputs(s, edit, scene, cands, utterance, dres, rid)
        else:
            selection, comparisons = GD1.SessionServiceEval._select(self, s, edit, scene, cands, utterance, dres)
            snap0 = selection["meta"]["eval_snapshot"]
            common, state, ctx = snap0["common"], snap0["state"], snap0["ctx"]
        tm = (s.pref.get("nextver") or {}).get("turn_map")
        pack = gate_pack(s.pref.get("stated"), s.pref.get("distance"), state, ctx, common, tm)
        snap = {"common": copy.deepcopy(common), "state": copy.deepcopy(state), "ctx": ctx, "request_id": rid, "versions": dict(VERSIONS),
                **copy.deepcopy(pack),
                "stated_items": copy.deepcopy((s.pref.get("stated") or {}).get("items") or []),
                "turn_map": copy.deepcopy(tm or []),
                "dp_evidence": copy.deepcopy(((s.pref.get("distance") or {}).get("evidence")) or [])}
        if cond in CONDITIONS:
            cc, ss = condition_input(cond, snap)
            sel = self.ab_selector()
            sel.call_meta = {"session_id": s.session_id, "condition": cond, "branch": pack["gate"]["branch"]}
            selection = sel.select(cc, ss, cond)
        selection.setdefault("meta", {})
        selection["meta"]["eval_snapshot"] = snap
        selection["meta"]["gate_branch"] = pack["gate"]["branch"]
        return selection, comparisons
