"""反応の対象案と終了判定（pw-reactions-termination-v1、開発版）。

一人の、その巡の反応の状態（最新の有効案 latest に対して）:
  accept              … latest への無条件の明示受容だけがある
  conditional_accept  … 条件付きの受容（「〜なら」）
  hold                … 保留
  revise              … 対象を述べない修正要求・不満
  request             … 今回の操作・復元の依頼、または新しい希望・希望の変更・取り下げ（受容の表明がない）
  accept_with_request … 受容の表明と、依頼・新しい希望・保留・条件が同じ巡に併存（無条件の受容として数えない）
  accept_other_proposal … 受容の対象が latest でない（旧案の受容・名指しした別の案・対象が決まらない）
  interpretation_unresolved … 受容の表明はあるが、同じ巡のその人の発話に、検証で止まった出力・確認待ち・未対応がある
  technical_failure   … 通信・形式の失敗で解釈が得られなかった
  no_response         … 発話がない
  none                … 発話はあるが、反応・依頼に当たる根拠がない
合意による終了: latest が P000 でなく、全員の状態が accept（同じ latest への無条件の明示受容）の時だけ。
  無回答・解釈失敗・技術失敗・条件付き受容・旧案の受容・保留や修正要求との併存は受容に数えない。
  人が実際に受容したという意味ではなく、記録上の終了条件が成り立ったという判定。判定の根拠（イベントID・発話ID・妨げた理由）を返す。
"""
from . import REACTIONS5_VERSION

REQUEST_KINDS = ("op_goal", "restore_request")
WISH_CHANGE_CLASSES = ("new", "new_scope", "re_added", "scope_change", "withdrawn", "withdrawn_scope", "direction_change_held", "held_needs_new_evaluation", "contradiction_direction")
UNRESOLVED_FLAGS = ("validation_rejected", "pending_confirmation", "unsupported")


def person_status(rows, classes_by_event, latest, interp_by_utt, has_utterance):
    """rows: その巡・その人の確定イベントの行。classes_by_event: event_id → 記録への適用の分類。interp_by_utt: 発話ID → 解釈の状態。"""
    basis = {"latest": latest, "event_ids": [r["event_id"] for r in rows], "utterance_ids": sorted(interp_by_utt), "blocked_by": []}
    if not has_utterance:
        return "no_response", basis
    if any((s or {}).get("status") == "technical_failure" for s in interp_by_utt.values()):
        basis["blocked_by"].append("technical_failure")
        return "technical_failure", basis
    ev = [(r["event_id"], r["event"]) for r in rows]
    acc = [(i, e) for i, e in ev if e["kind"] == "acceptance"]
    acc_latest = [i for i, e in acc if (e.get("target") or {}).get("proposal_id") == latest]
    acc_other = [i for i, e in acc if (e.get("target") or {}).get("proposal_id") != latest]
    react = {i: e.get("reaction") for i, e in ev if e["kind"] == "plan_reaction"}
    cond = [i for i, v in react.items() if v == "conditional_accept"]
    hold = [i for i, v in react.items() if v == "hold"]
    revise = [i for i, v in react.items() if v == "revise"]
    req = [i for i, e in ev if e["kind"] in REQUEST_KINDS]
    wish_change = [i for i, e in ev if e["kind"] in ("wish", "wish_scope_change", "withdrawal") and classes_by_event.get(i) in WISH_CHANGE_CLASSES]
    unresolved = sorted({f for s in interp_by_utt.values() for f in (s or {}).get("flags", []) if f in UNRESOLVED_FLAGS})
    basis.update(acceptance_of_latest=acc_latest, acceptance_of_other=acc_other, conditional=cond, hold=hold, revise=revise, requests=req, wish_changes=wish_change,
                 unresolved_flags=unresolved)
    if acc_latest:
        block = [n for n, v in (("hold", hold), ("revise", revise), ("conditional", cond), ("request", req), ("wish_change", wish_change)) if v]
        if block:
            basis["blocked_by"] = block
            return "accept_with_request", basis
        if unresolved:
            basis["blocked_by"] = unresolved
            return "interpretation_unresolved", basis
        return "accept", basis
    if revise:
        return "revise", basis
    if cond:
        return "conditional_accept", basis
    if acc_other:
        basis["blocked_by"].append("acceptance_targets_other_proposal")
        return "accept_other_proposal", basis
    if hold:
        return "hold", basis
    if req or wish_change:
        return "request", basis
    return "none", basis


def decide(latest, statuses):
    """statuses: 人物 → (状態, 根拠)。戻り値: 終了判定とその根拠。"""
    ok = latest not in (None, "P000") and bool(statuses) and all(s == "accept" for s, _ in statuses.values())
    return {"version": REACTIONS5_VERSION, "latest_proposal_id": latest, "terminate": ok, "reason": "all_explicit_accept" if ok else None,
            "statuses": {p: s for p, (s, _) in statuses.items()}, "basis": {p: b for p, (_, b) in statuses.items()},
            "not_accepting": sorted(p for p, (s, _) in statuses.items() if s != "accept"),
            "note": "記録上の終了条件の判定。人が実際に受容したという意味ではない"}
