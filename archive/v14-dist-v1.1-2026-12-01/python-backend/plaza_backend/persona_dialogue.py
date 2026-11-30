"""ペルソナLLM利用者と編集システムの対話を1本実行する。

編集側（SessionService：解釈器・選択条件・学習）と利用者役（PersonaAgent）は別の履歴を持つ。
編集側へ渡すのは 利用者の発話・選択（クリック相当）・採否 だけ。利用者役へ渡すのは build_observation() の観察情報と
中立のシステムメッセージだけ（条件名・重み・根拠の判定・未提示の候補は渡さない）。
評価用の真値 w* はこのモジュールの外（集計）でのみ使う。
"""
import copy
import math
import time
import uuid

from .llm_client import APIError, BudgetExceeded
from .llm_interpreter import ProviderError
from .persona import build_observation

NEUTRAL = {"knowledge_recorded": "承知しました。", "withdrawn": "案を取り消しました。配置は元のままです。"}


def neutral_system_message(resp):
    st = resp["status"]
    q = (resp.get("distance") or {}).get("question")       # 距離の範囲の確認は利用者役にも見える（全条件で同じ）
    if q and st in ("knowledge_recorded", "proposed"):
        base = "承知しました。" if st == "knowledge_recorded" else "案を表示しました: " + resp["proposal"]["description_neutral"]
        return base + " 確認させてください: " + q["text"]
    if st == "proposed":
        return "案を表示しました: " + resp["proposal"]["description_neutral"]
    if st in NEUTRAL:
        return NEUTRAL[st]
    if st == "clarification_required":
        return "確認させてください: " + (resp.get("message") or "")
    err = resp.get("error") or {}
    if err.get("code") in ("provider_error", "selector_error", "budget_exceeded", "timeout", "invalid_candidate_id",
                           "schema_invalid", "call_limit"):
        return "システムの処理に失敗しました。もう一度お願いします。"
    return "その依頼には対応できませんでした: " + (err.get("message") or "")[:300]


def run_dialogue(svc, scene, persona_id, agent, condition, learner_id, max_turns=10, max_consecutive_failures=3,
                 dialog_id=None, transcript=None, session_id=None, existing_session=False, first_message=None, turn_offset=0):
    """existing_session=True なら session_id の既存セッションで続ける（距離方式の2つ目の課題用。旧の呼び方の動作は不変）。"""
    dialog_id = dialog_id or f"d-{uuid.uuid4().hex[:8]}"
    if existing_session:
        sid = session_id
    else:
        sid = svc.create_session(copy.deepcopy(scene), session_id=session_id, learner_id=learner_id, selection_condition=condition,
                                 meta={"participant_id": persona_id, "task_id": dialog_id, "condition_code": "",
                                       "ui_mode": "persona_llm"})["session_id"]
    for obj in (svc.interpreter, svc._history_selector, getattr(svc, "_memory_selector", None), agent):
        if obj is not None:
            obj.call_meta = {"dialog": dialog_id}
    pending, system_msg, selected, last_event = None, first_message, None, "start"
    consec_fail, stop_reason = 0, "max_turns"
    counts = {"say": 0, "revise": 0, "accept": 0, "reject": 0, "finish": 0, "persona_invalid": 0,
              "system_failed": 0, "clarification": 0, "knowledge_recorded": 0, "withdrawn": 0, "proposals": 0,
              "ambiguous_requests": 0, "ambiguous_accepted": 0}
    turns = 0
    for turn in range(1 + turn_offset, max_turns + 1 + turn_offset):
        turns = turn - turn_offset
        committed = svc.state(sid)["scene"]
        obs = build_observation(committed, pending, system_msg, selected, turn, last_event)
        t0 = time.perf_counter()
        try:
            r, diag = agent.act(obs)
        except BudgetExceeded as e:
            stop_reason = "budget"
            _log(transcript, dialog_id, turn, obs, None, {"error": str(e)[:200]}, None)
            break
        except OSError as e:           # 通信断（名前解決・切断・タイムアウト）。課金不明分は台帳で予備計上し、対話は技術的失敗として止める
            stop_reason = "network"
            _log(transcript, dialog_id, turn, obs, None, {"error": repr(e)[:200]}, None)
            break
        except (APIError, ValueError) as e:
            counts["persona_invalid"] += 1
            consec_fail += 1
            _log(transcript, dialog_id, turn, obs, None, {"error": str(e)[:200]}, None)
            if consec_fail >= max_consecutive_failures:
                stop_reason = "consecutive_failures"
                break
            last_event = "persona_error"
            continue
        d = r["decision"]
        counts[d] += 1
        if r.get("selected_object_id"):
            selected = r["selected_object_id"]
        sys_resp = None
        if d == "finish":
            stop_reason = "finish"
            _log(transcript, dialog_id, turn, obs, r, diag, None)
            break
        if d in ("say", "revise"):
            rev = committed["scene_revision"]
            try:
                resp = svc.propose(sid, {"base_scene_revision": rev, "utterance": r["utterance"],
                                         "selected_ids": [selected] if selected else []})
            except (ProviderError, BudgetExceeded) as e:
                resp = {"status": "failed", "error": {"code": "budget_exceeded" if isinstance(e, BudgetExceeded)
                                                      else "provider_error", "message": str(e)[:200]}}
            st = resp["status"]
            # 研究者用の記録（利用者役の観察には渡さない）。解釈の全文はセッションの events.jsonl にも残る
            sys_resp = {"status": st, "code": (resp.get("error") or {}).get("code"), "request_id": resp.get("request_id"),
                        "session_id": sid, "scene_revision": rev,
                        "evidence_recorded": [{k: e[k] for k in ("evidence_id", "feature_id", "polarity", "scope", "source_span",
                                                                 "episode_id")} for e in resp.get("evidence_recorded") or
                                              (resp.get("error") or {}).get("evidence_recorded") or []],
                        "interpretation_notes": resp.get("interpretation_notes") or []}
            if st == "proposed":
                p = resp["proposal"]
                pending = {"proposal_id": p["proposal_id"], "scene": p["scene"], "description_neutral": p["description_neutral"]}
                counts["proposals"] += 1
                sys_resp.update(proposal_id=p["proposal_id"], relation=p["intent"]["relation_id"],
                                candidate_set_id=p["candidate_set_id"], selected_candidate=p["selection"]["candidate_id"],
                                base_is_preview=p["base_is_preview"], episode_id=p["episode_id"],
                                connection_kind=p.get("connection_kind"), user_relations=p.get("user_relations"),
                                temporary=p.get("temporary"))
                if p["intent"]["relation_id"] == "relocate_free" and not p["base_is_preview"]:
                    counts["ambiguous_requests"] += 1
                consec_fail = 0
            elif st == "failed":
                counts["system_failed"] += 1
                if sys_resp["code"] in ("provider_error", "selector_error", "budget_exceeded", "timeout",
                                        "invalid_candidate_id", "schema_invalid", "call_limit"):
                    consec_fail += 1
                if sys_resp["code"] == "budget_exceeded":
                    stop_reason = "budget"
                    _log(transcript, dialog_id, turn, obs, r, diag, sys_resp)
                    break
            else:
                counts["clarification" if st == "clarification_required" else st] = \
                    counts.get("clarification" if st == "clarification_required" else st, 0) + 1
                consec_fail = 0
                if st == "withdrawn":
                    pending = None
            system_msg = neutral_system_message(resp)
            last_event = st
        elif d in ("accept", "reject"):
            pid = pending["proposal_id"]
            fb = svc.feedback(sid, {"proposal_id": pid, "decision": d})
            audit = fb.get("learning_audit") or {}
            sys_resp = {"status": fb["status"], "decision": d, "proposal_id": pid, "session_id": sid,
                        "learning": {k: audit.get(k) for k in ("learner_id", "relation_id", "learning_relations", "raw_delta_f", "mask",
                                                               "weights_before", "weights_after", "updated", "excluded_temporary",
                                                               "evidence_decisions", "notes")} if audit else None}
            if d == "accept" and fb["status"] == "ok":
                p = svc.sessions[sid].proposals[pid]
                if p["intent"]["relation_id"] == "relocate_free":
                    counts["ambiguous_accepted"] += 1
            pending = None
            system_msg = "採用しました。" if d == "accept" else "却下しました。配置は元のままです。"
            last_event = d
            consec_fail = 0
        if consec_fail >= max_consecutive_failures:
            stop_reason = "consecutive_failures"
            _log(transcript, dialog_id, turn, obs, r, diag, sys_resp)
            break
        _log(transcript, dialog_id, turn, obs, r, diag, sys_resp, elapsed=time.perf_counter() - t0)
    final = svc.state(sid)
    return {"dialog_id": dialog_id, "session_id": sid, "persona_id": persona_id, "condition": condition,
            "learner_id": learner_id, "turns": turns, "stop_reason": stop_reason, **counts,
            "final_scene": final["scene"], "final_features": final["features"]["values_by_id"],
            "weights": final["preference_state"]["learners"][learner_id]["weights"],
            "evidence": [(e["feature_id"], e["polarity"], e["scope"], e["status"]) for e in final["preference_state"]["evidence"]],
            "learning_inputs": len(final["preference_state"]["learning_inputs"])}


def _log(transcript, dialog_id, turn, obs, resp, diag, sys_resp, elapsed=None):
    if transcript is None:
        return
    transcript.append({"dialog_id": dialog_id, "turn": turn, "observation": obs, "persona_response": resp,
                       "persona_diag": diag, "system": sys_resp, "elapsed_s": round(elapsed, 2) if elapsed else None})
