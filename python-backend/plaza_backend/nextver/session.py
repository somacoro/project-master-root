"""SessionServiceV15（次版 v15-dev）。v14 の SessionService を継承し、次を足す（v14 の動作・ファイルは変えない）。

- 条件 llm_A_history（状態欄 null）／llm_B_state（推定した状態）。同じ ABSelector・同じ共通入力で選ぶ。
  A の対話でも B の状態を毎回計算して記録する（状態の形成の診断用。A の入力には入れない）。
- 述べられた距離（stated.py）の記録。解釈器 v6 の検証済み出力から、_distance_inputs の後で記録する（配置・確定版は変えない）。
- 系列の確定後に、その要求の記録へ系列を入れる。課題の終了で、期間が一般でない言明を失効させる。状態は pref["stated"] に保存・復元。
- 解釈・参照の解決・確認（質問）の規則は v1.1 のまま（A・B で共通。B だけに質問や解釈を足さない）。
"""
import copy

from .. import distance_pref as DP
from ..config import apply_api_profile
from ..interpreter import MockInterpreter
from ..selectors import SelectorError
from ..session import SessionService
from . import NEXTVER_VERSION
from . import stated as SD
from .selector import CONDITIONS as AB_CONDS, ABSelector, candidate_descriptions_v2, make_common, presented_entry, resolve_reference


def make_interpreter_v15(config, transport=None, api_key=None):
    llm = config.get("llm") or {}
    if llm.get("provider") and llm.get("model"):
        from .interpreter import LLMInterpreterV6
        return LLMInterpreterV6(config, transport=transport, api_key=api_key)
    return MockInterpreter(config)


def apply_profile_v15(config, profile, run_id=None):
    """apply_api_profile に、A／B の候補選択（ab_selector）と解釈器 v6 の設定を足す。"""
    c = apply_api_profile(config, profile, run_id=run_id)
    prof = c["api_profiles"][profile]
    c["llm"]["prompt_version"] = "interp-prompt-v6"
    c["ab_selector"].update({"provider": "openai_chat", "model": prof["model"], "max_calls": c["api"]["max_calls_total"]})
    return c


class SessionServiceV15(SessionService):
    def __init__(self, config, data_dir=None, interpreter=None, history_selector=None, ab_selector=None, transport=None, api_key=None):
        super().__init__(config, data_dir=data_dir, interpreter=interpreter or make_interpreter_v15(config, transport, api_key),
                         history_selector=history_selector)
        self._ab = ab_selector
        self._transport, self._api_key = transport, api_key
        self.sd_cfg = SD.settings(config)

    def ab_selector(self):
        if self._ab is None:
            self._ab = ABSelector(self.config, transport=self._transport, api_key=self._api_key)     # 未設定なら SelectorError
        return self._ab

    def _versions(self):
        return {**super()._versions(), "nextver": NEXTVER_VERSION, "stated_version": SD.VERSION}

    def _initial_pref(self, learner_id, selection_condition="explicit_state"):
        ab = selection_condition in AB_CONDS
        pref = super()._initial_pref(learner_id, "no_preference" if ab else selection_condition)
        pref["selection_condition"] = selection_condition
        pref["stated"] = SD.new_state(self.sd_cfg)
        pref["nextver"] = {"version": NEXTVER_VERSION}
        return pref

    def create_session(self, raw_scene, session_id=None, request_id=None, learner_id=None, selection_condition=None, meta=None):
        if selection_condition in AB_CONDS:
            self.ab_selector()             # 未接続なら開始前に失敗させる（黙って別方式にしない）
        return super().create_session(raw_scene, session_id=session_id, request_id=request_id, learner_id=learner_id,
                                       selection_condition=selection_condition, meta=meta)

    # ------------------------------------------------------------ 述べられた距離
    def _distance_inputs(self, s, rid, req, interp, pending, utter):
        out = super()._distance_inputs(s, rid, req, interp, pending, utter)
        st = s.pref.get("stated")
        if st is None:
            return out
        task = s.pref["task"]["task_id"]
        turn = len(s.pref["dialogue"])
        validated = req.get("stated_distances") if req.get("stated_distances") is not None else interp.get("stated")
        rec, retracted = [], []
        fam = pending.get("request_family_id") if pending else None
        eref = ((interp.get("edit") or {}).get("reference") or {}).get("object_id")
        ref, how = resolve_reference(s.committed, None, eref, None)
        if validated:
            rec = SD.record(st, s.pref["distance"], DP.settings(self.config), validated, request_id=rid, turn=turn,
                            utterance=utter or "", task_id=task, family_id=fam, scene=s.committed,
                            selected_ids=req.get("selected_ids", []), reference_id=ref,
                            extractor=interp.get("interpreter_id") or self.interpreter.id)
        SD.record_drops(st, interp.get("stated_drops"), request_id=rid, turn=turn, task_id=task)
        if interp.get("stated_retract"):
            retracted = SD.retract(st, s.pref["distance"], interp["stated_retract"], rid)
        s._nv_ctx = {"rid": rid}
        if not (rec or retracted or interp.get("stated_drops")):
            return out
        s.log.emit("stated_distance_recorded", rid, s.revision, statement_ids=[x["statement_id"] for x in rec], retracted=retracted,
                   drops=interp.get("stated_drops") or [], reference_how=how)
        msg = ""
        if rec:
            msg = "述べられた距離を記録しました（" + "、".join(f"{SD.MEANING_JA[x['source_kind']]} {x['value_text']}" for x in rec) + "）。"
        if retracted:
            msg += "距離の好みを取り消しました。"
        if interp.get("stated_drops") and not rec:
            msg += "述べられた距離を確かめられなかったため、記録していません。"
        if out is None:
            return {"evidence": [], "question": None, "answered": None, "retracted": [], "skipped": [], "message": msg,
                    "stated": [x["statement_id"] for x in rec], "stated_retracted": retracted}
        if out.get("error") == "distance_evaluation_unresolved" and (rec or retracted):
            out = {k: v for k, v in out.items() if k != "error"}          # 言明は記録できた: 評価の結び付け失敗だけで要求全体を失敗にしない
        out["message"] = (out.get("message") or "") + (" " if out.get("message") and msg else "") + msg
        out["stated"], out["stated_retracted"] = [x["statement_id"] for x in rec], retracted
        return out

    def _propose(self, s, rid, req):
        s._nv_ctx = {"rid": rid}
        resp = super()._propose(s, rid, req)
        prop = resp.get("proposal") if isinstance(resp, dict) else None
        if prop and s.pref.get("stated") is not None:
            SD.patch_family(s.pref["stated"], s.pref["distance"], rid, prop.get("request_family_id"))
            act = [e for e in s.pref["distance"]["evidence"] if e["status"] == "active"]
            ref, _ = resolve_reference(prop["scene"], ((prop.get("intent") or {}).get("reference") or {}).get("object_id"), None,
                                       act[-1]["reference_object_id"] if act else None)
            s.pref.setdefault("nextver", {}).setdefault("presented", []).append(
                presented_entry(prop["scene"], prop["changed_object_ids"], ref, len(s.pref["dialogue"]),
                                (self.config.get("ab_selector") or {}).get("decimals", 2)))
            s.save()
        return resp

    def reset_task(self, session_id, request_id=None, reason="task_reset"):
        s = self.get(session_id)
        old = (s.pref.get("task") or {}).get("task_id")
        resp = super().reset_task(session_id, request_id=request_id, reason=reason)
        if resp.get("status") == "ok" and s.pref.get("stated") is not None and resp.get("ended_task_id") == old:
            ended = SD.end_task(s.pref["stated"], old, resp["request_id"])
            resp["stated_ended"] = ended
            s.log.emit("stated_task_ended", resp["request_id"], s.revision, task_id=old, ended=ended)
            s.save()
        return resp

    # ------------------------------------------------------------ A／B の候補選択
    def ab_context(self, s, edit, scene, dres, rid):
        tids = edit["resolved_target_ids"]
        act = [e for e in s.pref["distance"]["evidence"] if e["status"] == "active"]
        ref, how = resolve_reference(scene, (edit.get("reference") or {}).get("object_id"), None,
                                     act[-1]["reference_object_id"] if act else None)
        tid = tids[0] if len(tids) == 1 else None
        ttype = next((o["type_id"] for o in scene["objects"] if o["object_id"] == tid), "bench") if tid else "bench"
        return {"target_id": tid, "target_type": ttype, "reference_id": ref, "reference_how": how,
                "task_id": s.pref["task"]["task_id"], "family_id": (dres or {}).get("family_id"), "request_id": rid}

    def ab_inputs(self, s, edit, scene, cands, utterance, dres, rid):
        """A・B 共通の入力（common）と、B の状態（state）。固定履歴の診断も同じ関数で作る。"""
        ctx = self.ab_context(s, edit, scene, dres, rid)
        h = self.config.get("ab_selector") or {}
        dec = h.get("decimals", 2)
        cur = SD.current_request_info(s.pref["stated"], ctx) if ctx["target_id"] else {"operation_targets": [], "relative_wishes": []}
        structured = {"action": edit.get("action"), "target_ids": edit["resolved_target_ids"],
                      "reference_tree_id": ctx["reference_id"], **cur}
        common = make_common(s.pref["dialogue"], utterance or "", structured, scene,
                             candidate_descriptions_v2(cands, edit["resolved_target_ids"], ctx["reference_id"], dec),
                             ctx["reference_id"], h.get("history_max_turns", 80), dec,
                             presented=(s.pref.get("nextver") or {}).get("presented", []))
        if ctx["target_id"] is None:
            state = {"state_version": SD.STATE_VERSION, "unsupported": "対象が1つでない"}
        else:
            state = SD.selection_state(s.pref["stated"], s.pref["distance"], DP.settings(self.config), ctx)
        return common, state, ctx

    def _select(self, s, edit, scene, cands, utterance, dres=None):
        cond = s.pref["selection_condition"]
        if cond not in AB_CONDS:
            return super()._select(s, edit, scene, cands, utterance, dres)
        s.pref["selection_condition"] = "no_preference"          # 比較用の記録（API なし）だけを親で作る
        try:
            _, comparisons = super()._select(s, edit, scene, cands, utterance, dres)
        finally:
            s.pref["selection_condition"] = cond
        rid = (getattr(s, "_nv_ctx", None) or {}).get("rid")
        common, state, ctx = self.ab_inputs(s, edit, scene, cands, utterance, dres, rid)
        sel = self.ab_selector()
        sel.call_meta = {"session_id": s.session_id}
        selection = sel.select(common, state if AB_CONDS[cond] else None, cond)
        selection["meta"]["b_state_snapshot"] = copy.deepcopy(state)      # A でも記録する（入力には入れていない）
        selection["meta"]["ab_context"] = ctx
        return selection, comparisons
