"""ゲート＋限定した履歴制御の選択経路（nextver-gate-v1、2026-12-03）。v15 の既存ファイル（凍結済み）は変えない。

条件（同じ候補選択 LLM・共通プロンプト sel-ab-v3・同じ候補・同じ現在要求の解釈）:
- llm_A_history     A   ：生履歴＋状態欄 null
- llm_B_state       B15 ：生履歴＋現行 v15 の状態提示（B0）
- llm_G_gate        G   ：生履歴＋ゲートを適用した状態提示（診断用の対照。履歴制御なし）。V ありでは B15 と同じ状態提示、V なしでは null。
                          状態の内容は編集しない。
- llm_GH_gate_hist  GH  ：ゲート＋限定した履歴・選択入力の利用制御（運用する方式）
    V なし・R なし → A と同じ入力（生履歴、状態欄 null）
    V あり・R なし → 生履歴＋有効情報を持つ状態（B15 と同じ状態提示）
    V なし・R あり → 制御後の選択入力（history_control）、状態欄 null。生履歴へ無条件に戻さない
    V あり・R あり → 制御後の選択入力＋状態（R の言明に利用者の制限の注記）
GH の入力が履歴制御で変わることは検証する機構の一部で、従来の「状態欄だけが違う比較」とは別物として記録する。
固定履歴の診断も、対話の評価も、同じ condition_input で入力を作る（eval_snapshot に gate・制御後の入力を残す）。
"""
import copy
import json

from . import gate as GT
from . import history_control as HC
from . import presentation as PR
from . import selector as SEL
from .evaluation import VERSIONS as EVAL_VERSIONS, SessionServiceEval
from .session import SessionServiceV15

VERSION = "nextver-gate-v1"
CONDITIONS = {"llm_A_history": "A", "llm_B_state": "B15", "llm_G_gate": "G", "llm_GH_gate_hist": "GH"}
VERSIONS = {**EVAL_VERSIONS, "gate_path": VERSION, "gate": GT.VERSION, "history_control": HC.VERSION}


def gate_pack(st, dp, state, ctx, common, turn_map=None):
    """V/R の判定と、R があるときの制御後の入力（GH 用）。対話でも固定履歴でも同じ関数。"""
    g = GT.assess(st, state, ctx, dp)
    cc, cs, log = HC.control_view(common, state, g, st, turn_map) if g["R"] else (None, None, {"version": HC.VERSION, "restrictions": []})
    return {"gate": g, "control_common": cc, "control_state": cs, "control_log": log}


def condition_input(cond, snap):
    """snap: {"common", "state", "gate", "control_common", "control_state"}。戻り値 (common, 状態欄)。"""
    common, state, g = snap["common"], snap["state"], snap["gate"]
    if cond == "llm_A_history":
        return common, None
    if cond == "llm_B_state":
        return common, PR.present_b0(state)
    if cond == "llm_G_gate":
        return common, (PR.present_b0(state) if g["V"] else None)
    if cond == "llm_GH_gate_hist":
        if g["R"]:
            return snap["control_common"], (PR.present_b0(snap["control_state"]) if g["V"] else None)
        return common, (PR.present_b0(state) if g["V"] else None)
    raise ValueError(f"unknown condition {cond}")


def build_user(common, state):
    u = SEL.build_user(common, state)
    if common.get("input_control") is not None:
        u["input_control"] = common["input_control"]
    return u


class GateSelector(PR.ABSelectorV3):
    """共通プロンプト sel-ab-v3。A・B15・G の本文は ABSelectorV3 と同じ。GH で R があるときだけ input_control 欄が足される。"""

    def messages(self, common, state):
        return [{"role": "system", "content": PR.SYSTEM_PROMPT_AB_V3},
                {"role": "user", "content": json.dumps(build_user(common, state), ensure_ascii=False)}]


def payload_hash(payload):
    return SEL.sha(payload)


class SessionServiceGate(SessionServiceEval):
    def ab_selector(self):
        if self._ab is None:
            self._ab = GateSelector(self.config, transport=self._transport, api_key=self._api_key)
        return self._ab

    def _versions(self):
        return {**super()._versions(), **VERSIONS}

    def _initial_pref(self, learner_id, selection_condition="explicit_state"):
        if selection_condition in ("llm_G_gate", "llm_GH_gate_hist"):
            pref = super()._initial_pref(learner_id, "llm_A_history")
            pref["selection_condition"] = selection_condition
            return pref
        return super()._initial_pref(learner_id, selection_condition)

    def create_session(self, raw_scene, session_id=None, request_id=None, learner_id=None, selection_condition=None, meta=None):
        if selection_condition in CONDITIONS:
            self.ab_selector()
        return super().create_session(raw_scene, session_id=session_id, request_id=request_id, learner_id=learner_id,
                                      selection_condition=selection_condition, meta=meta)

    def _propose(self, s, rid, req):
        n0 = len(s.pref["dialogue"])
        resp = super()._propose(s, rid, req)
        prop = resp.get("proposal") if isinstance(resp, dict) else None
        s.pref.setdefault("nextver", {}).setdefault("turn_map", []).append(
            {"request_id": rid, "turns": [d.get("turn") for d in s.pref["dialogue"][n0:]], "family_id": (prop or {}).get("request_family_id"),
             "status": resp.get("status") if isinstance(resp, dict) else None})
        s.save()
        return resp

    def _select(self, s, edit, scene, cands, utterance, dres=None):
        cond = s.pref["selection_condition"]
        rid = (getattr(s, "_nv_ctx", None) or {}).get("rid")
        if cond in CONDITIONS:
            s.pref["selection_condition"] = "no_preference"          # 比較用の記録（API なし）だけを親で作る
            try:
                _, comparisons = SessionServiceV15.__mro__[1]._select(self, s, edit, scene, cands, utterance, dres)
            finally:
                s.pref["selection_condition"] = cond
            common, state, ctx = self.ab_inputs(s, edit, scene, cands, utterance, dres, rid)
        else:
            selection, comparisons = super()._select(s, edit, scene, cands, utterance, dres)
            snap = selection["meta"]["eval_snapshot"]
            common, state, ctx = snap["common"], snap["state"], snap["ctx"]
        tm = (s.pref.get("nextver") or {}).get("turn_map")
        pack = gate_pack(s.pref.get("stated"), s.pref.get("distance"), state, ctx, common, tm)
        snap = {"common": copy.deepcopy(common), "state": copy.deepcopy(state), "ctx": ctx, "request_id": rid, "versions": dict(VERSIONS),
                **copy.deepcopy(pack)}
        if cond in CONDITIONS:
            cc, ss = condition_input(cond, snap)
            sel = self.ab_selector()
            sel.call_meta = {"session_id": s.session_id, "condition": cond, "branch": pack["gate"]["branch"]}
            selection = sel.select(cc, ss, cond)
        selection.setdefault("meta", {})
        selection["meta"]["eval_snapshot"] = snap
        selection["meta"]["gate_branch"] = pack["gate"]["branch"]
        return selection, comparisons
