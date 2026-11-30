"""対話1本の指標（採用・実更新・最終重み・最初の曖昧要求・訂正負担・最終配置を分けて数える）。

旧 dialogs_with_learning は learning_inputs>0、つまり「採用編集があった」だけを数えていた。ここでは別指標に分ける。
  adopted_edits           採用した編集の数
  numeric_updates         採用・根拠記録で重みが数値上変わった回数（|Δw|>0）
  effective_updates       |Δw|>=1e-3 の回数
  final_weight_norm / nonzero_final_weight  最終重みのノルム / 1e-3 以上か
  first_amb_*             最初の曖昧要求への最初の提案（その時点の重み、評価用の最良候補との差、順位、そのまま採用されたか）
  revise_before_amb / revise_after_amb / fail_after_amb  曖昧要求の前後の訂正負担
  u_before_amb, delta_u_after_amb  最初の曖昧要求の時点と、そこから最終配置までの変化
"""
import math

EPS_W = 1e-3
# 「任せる依頼」: 行き先を決めない要求。具体的な依頼が relocate_free と解釈された場合（解釈の失敗）と区別するため、発話で判定する
DELEGATE = ("いい感じ", "良い感じ", "任せ", "うまく配置")


def is_delegation(utterance):
    return any(m in (utterance or "") for m in DELEGATE)
LAMBDA_EVAL = 0.1


def u(w, f):
    return sum(w[k] * (f.get(k) or 0.0) for k in w)


def ambiguous_quality(w_star, cands, chosen_id, diag):
    """候補行 [{candidate_id, features, moved_m}] のうち、評価用効用 U*=w*·f−0.1·移動量/対角 での最良との差。"""
    s = {c["candidate_id"]: u(w_star, c["features"]) - LAMBDA_EVAL * c["moved_m"] / diag for c in cands}
    order = sorted(s, key=lambda k: -s[k])
    return {"gap": round(s[order[0]] - s[chosen_id], 6), "rank": order.index(chosen_id) + 1, "n": len(order),
            "gap_no_preference_reference": None, "spread": round(s[order[0]] - s[order[-1]], 6)}


def burden(turns, amb_turn, pid_of_amb):
    """turns: [{turn, decision, status, accepted_pid}]。曖昧要求の episode が閉じるまで（採用・却下・撤回・対話終了）を数える。"""
    out = {"revise_before_amb": 0, "revise_after_amb": 0, "fail_after_amb": 0, "clarification_after_amb": 0, "amb_outcome": "none", "amb_accepted_as_is": 0}
    if amb_turn is None:
        out["revise_before_amb"] = sum(1 for t in turns if t["decision"] == "revise")
        return out
    out["amb_outcome"] = "open"
    for t in turns:
        if t["turn"] < amb_turn:
            out["revise_before_amb"] += t["decision"] == "revise"
        elif t["turn"] > amb_turn and out["amb_outcome"] == "open":
            if t["decision"] == "revise":
                out["revise_after_amb"] += 1
                out["fail_after_amb"] += t["status"] in ("failed", "clarification_required")
                out["clarification_after_amb"] += t["status"] == "clarification_required"
                if t["status"] == "withdrawn":
                    out["amb_outcome"] = "withdrawn"
            elif t["decision"] == "accept" and t["status"] == "ok":
                out["amb_outcome"] = "accepted"
                out["amb_accepted_as_is"] = int(t.get("proposal_id") == pid_of_amb)
            elif t["decision"] == "reject":
                out["amb_outcome"] = "rejected"
    return out


def direction_mismatch(e):
    """近づける・離すの提案（確定配置に対する必須条件つき）が、説明と逆に動いていないか。"""
    it = e["intent"]
    if it.get("hold") is None or (it.get("reference") or {}).get("type_id") != "tree":
        return 0
    g = e["target_geometry"][it["resolved_target_ids"][0]]
    d = g["after_nearest_tree_m"] - g["before_nearest_tree_m"]
    return int(d >= -1e-6 if it["action"] == "approach" else d <= 1e-6)


def from_session(events, transcript, w_star, learner_id):
    """新しい run: events.jsonl と transcript から計算する（復元は不要）。"""
    turns = [{"turn": t["turn"], "decision": (t.get("persona_response") or {}).get("decision"),
              "status": (t.get("system") or {}).get("status"), "proposal_id": (t.get("system") or {}).get("proposal_id"),
              "utterance": (t.get("persona_response") or {}).get("utterance"),
              "relation": (t.get("system") or {}).get("relation"), "base_is_preview": (t.get("system") or {}).get("base_is_preview")}
             for t in transcript]
    audits = [e["audits"][learner_id] for e in events if e["event_type"] == "learning_updated"]
    audits += [e["audit"] for e in events if e["event_type"] == "state_updated_by_evidence" and e["learner_id"] == learner_id]
    dw = [max(abs(a["weights_after"][k] - a["weights_before"][k]) for k in a["weights_after"]) for a in audits]
    cand_ev = {e["proposal_id"]: e for e in events if e["event_type"] == "candidates_generated"}
    seq = [e for e in events if e["event_type"] in ("learning_updated", "state_updated_by_evidence")]
    final_w = {k: 0.0 for k in w_star}
    for e in seq:
        if e["event_type"] == "learning_updated":
            final_w = e["audits"][learner_id]["weights_after"]
        elif e["learner_id"] == learner_id:
            final_w = e["audit"]["weights_after"]
    reloc = [t for t in turns if t["status"] == "proposed" and t["relation"] == "relocate_free" and not t["base_is_preview"]]
    amb = next((t for t in reloc if is_delegation(t["utterance"])), None)
    norm = math.sqrt(sum(v * v for v in final_w.values()))
    out = {"reached_delegation": int(amb is not None), "adopted_edits": sum(1 for e in events if e["event_type"] == "scene_committed"),
           "numeric_updates": sum(1 for d in dw if d > 0), "effective_updates": sum(1 for d in dw if d >= EPS_W),
           "final_weight_norm": round(norm, 8), "nonzero_final_weight": int(norm >= EPS_W),
           "task_updates": sum(1 for e in events if e["event_type"] == "task_state_updated_by_evidence" and e["learner_id"] == learner_id)
           + sum(1 for e in events if e["event_type"] == "learning_updated" and (e.get("task_audits") or {}).get(learner_id, {}).get("updated")),
           "evaluation_updates": sum(1 for e in events if e["event_type"] == "learning_updated"
                                     and (e.get("evaluation_audits") or {}).get(learner_id, {}).get("updated")),
           "excluded_exception_accepts": sum(1 for e in events if e["event_type"] == "learning_updated"
                                             and e["audits"][learner_id].get("excluded_temporary")),
           "evidence_all": " ".join(f"{e['evidence']['feature_id']}{e['evidence']['polarity']:+d}:{e['evidence']['scope']}"
                                    for e in events if e["event_type"] == "evidence_recorded"),
           "direction_mismatch": sum(direction_mismatch(e) for e in events if e["event_type"] == "proposal_presented"),
           "relocate_free_not_delegated": sum(1 for t in reloc if not is_delegation(t["utterance"])),
           "temporary_episodes": sum(1 for e in events if e["event_type"] == "episode_marked_temporary"),
           **burden(turns, amb["turn"] if amb else None, amb["proposal_id"] if amb else None)}
    diag = math.hypot(20.0, 10.0)
    if amb:
        e = cand_ev[amb["proposal_id"]]
        q = ambiguous_quality(w_star, e["candidates"], e["selection"]["candidate_id"], diag)
        zero = e["comparison_selections"]["no_preference"]["candidate_id"]
        qz = ambiguous_quality(w_star, e["candidates"], zero, diag)
        sw = e["state_weights"][learner_id]
        arms = {}
        for k in ("both", "general_only", "task_only", "evaluation_only"):
            c = e["comparison_selections"].get(f"{learner_id}:{k}")
            if c:
                arms[f"first_amb_gap_{k}"] = ambiguous_quality(w_star, e["candidates"], c["candidate_id"], diag)["gap"]
        nrm = lambda w: round(math.sqrt(sum(v * v for v in (w or {}).values())), 8)
        out.update(arms, first_amb_general_norm=nrm((e.get("state_weights_general") or {}).get(learner_id)),
                   first_amb_task_norm=nrm((e.get("state_weights_task") or {}).get(learner_id)),
                   first_amb_evaluation_norm=nrm((e.get("state_weights_evaluation") or {}).get(learner_id)),
                   first_amb_active_evidence=" ".join(f"{x['feature_id']}{x['polarity']:+d}:{x['scope']}" for x in e.get("active_evidence") or []),
                   first_amb_turn=amb["turn"], first_amb_gap=q["gap"], first_amb_rank=q["rank"], first_amb_candidates=q["n"],
                   first_amb_gap_if_no_preference=qz["gap"],
                   first_amb_state_norm=round(math.sqrt(sum(v * v for v in sw.values())), 8),
                   first_amb_state_changes_choice=int(e["comparison_selections"]["explicit_state"]["candidate_id"] != zero),
                   u_before_amb=round(u(w_star, e["committed_features"]), 6))
        # 分岐後の gap は条件ごとに配置・候補集合が違う値なので、絶対効用・現在配置からの改善・余地・移動量を併記する
        sel = next(c for c in e["candidates"] if c["candidate_id"] == e["selection"]["candidate_id"])
        base = u(w_star, e["committed_features"])
        geo = next((x["target_geometry"] for x in events if x["event_type"] == "proposal_presented"
                    and x["proposal_id"] == amb["proposal_id"]), {})
        g = next(iter(geo.values()), {})
        out.update(first_amb_abs_u=round(u(w_star, sel["features"]), 6),
                   first_amb_improvement=round(u(w_star, sel["features"]) - base, 6),
                   first_amb_best_improvement=round(max(u(w_star, c["features"]) for c in e["candidates"]) - base, 6),
                   first_amb_moved_m=round(sel["moved_m"], 3), first_amb_candidate_set_id=e["candidate_set_id"],
                   first_amb_nearest_tree_change_m=(round(g["after_nearest_tree_m"] - g["before_nearest_tree_m"], 3)
                                                    if g.get("after_nearest_tree_m") is not None else None))
    return out
