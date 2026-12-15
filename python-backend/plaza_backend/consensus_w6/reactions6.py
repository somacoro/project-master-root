"""反応を対象の案ごとに分ける終了判定（pw-reactions-termination-v2、開発版。R2 の実験限定の規則 O-pw31）。

v5（reactions5）の反例（analysis/spatial_step2_pw_v6.py local の ③）:
  受容は対象の案（最新の案かどうか）を見ていたが、保留・修正要求・条件付き受容は対象の案を見ずに数えていた。
  「前の案は決めかねていましたが、この案は受け入れます」（旧案への保留＋最新案への受容）が、受容と保留の併存として無条件の受容に数えられなかった。
v6 の扱い（最新の有効案 latest について）:
  反応（受容・条件付き受容・保留・修正要求）を、対象の案が latest／別の案／未確定 の三つに分ける。
    latest への受容だけがあり、latest への保留・修正要求・条件・今回の依頼・新しい希望（希望の変更）がない … accept
    latest への受容と、latest への保留・修正要求・条件・依頼・新しい希望が併存                    … accept_with_request
    latest への受容と、対象が未確定の保留・修正要求・条件が併存                                  … reaction_target_unresolved（判定不能。受容に数えない）
    別の案（旧案）への保留・修正要求・条件付き受容・受容                                        … 記録するだけ（latest の判定に使わない）
    latest への受容がなく、旧案・別の案への受容だけ                                              … accept_other_proposal
    受容の対象が未確定で、他に latest への反応がない                                            … accept_target_unresolved
  既にある希望の単なる再言及は受容を妨げない（v5 と同じ。記録への適用の分類が new・変更・取り下げの時だけ妨げる）。
  無回答・技術失敗・解釈の保留（検証で止まった出力・確認待ち・未対応が同じ巡の発話にある）は、v5 と同じく受容に数えない。
合意による終了: latest が P000 でなく、全員の状態が accept の時だけ（v5 と同じ）。記録上の終了条件の判定で、人が実際に受容したという意味ではない。
"""
from ..consensus_w5.reactions5 import REQUEST_KINDS, UNRESOLVED_FLAGS, WISH_CHANGE_CLASSES
from . import REACTIONS6_VERSION

ACCEPT_STATES = ("accept",)


def _tgt(e):
    return (e.get("target") or {}).get("proposal_id")


def person_status6(rows, classes_by_event, latest, interp_by_utt, has_utterance):
    basis = {"latest": latest, "event_ids": [r["event_id"] for r in rows], "utterance_ids": sorted(interp_by_utt), "blocked_by": []}
    if not has_utterance:
        return "no_response", basis
    if any((s or {}).get("status") == "technical_failure" for s in interp_by_utt.values()):
        basis["blocked_by"].append("technical_failure")
        return "technical_failure", basis
    ev = [(r["event_id"], r["event"]) for r in rows]
    acc = [(i, e) for i, e in ev if e["kind"] == "acceptance"]
    react = [(i, e) for i, e in ev if e["kind"] == "plan_reaction"]

    def split(pairs):
        on = [i for i, e in pairs if _tgt(e) == latest]
        unk = [i for i, e in pairs if _tgt(e) is None]
        oth = [i for i, e in pairs if _tgt(e) not in (latest, None)]
        return on, oth, unk
    acc_on, acc_oth, acc_unk = split(acc)
    by_kind = {k: split([(i, e) for i, e in react if e.get("reaction") == k]) for k in ("conditional_accept", "hold", "revise")}
    req = [i for i, e in ev if e["kind"] in REQUEST_KINDS]
    wish_change = [i for i, e in ev if e["kind"] in ("wish", "wish_scope_change", "withdrawal") and classes_by_event.get(i) in WISH_CHANGE_CLASSES]
    unresolved = sorted({f for s in interp_by_utt.values() for f in (s or {}).get("flags", []) if f in UNRESOLVED_FLAGS})
    on = {k: v[0] for k, v in by_kind.items()}
    oth = {k: v[1] for k, v in by_kind.items()}
    unk = {k: v[2] for k, v in by_kind.items()}
    basis.update(acceptance_of_latest=acc_on, acceptance_of_other=acc_oth, acceptance_target_unresolved=acc_unk,
                 on_latest={k: v for k, v in on.items() if v}, on_other_proposals={k: v for k, v in oth.items() if v}, target_unresolved={k: v for k, v in unk.items() if v},
                 requests=req, wish_changes=wish_change, unresolved_flags=unresolved)
    if acc_on:
        block = [n for n, v in (("hold", on["hold"]), ("revise", on["revise"]), ("conditional", on["conditional_accept"]), ("request", req), ("wish_change", wish_change)) if v]
        if block:
            basis["blocked_by"] = block
            return "accept_with_request", basis
        if any(unk.values()):
            basis["blocked_by"] = ["reaction_target_unresolved"]
            return "reaction_target_unresolved", basis
        if unresolved:
            basis["blocked_by"] = unresolved
            return "interpretation_unresolved", basis
        return "accept", basis
    if on["revise"]:
        return "revise", basis
    if on["conditional_accept"]:
        return "conditional_accept", basis
    if on["hold"]:
        return "hold", basis
    if any(unk.values()):       # 対象が決まらない保留・修正要求・条件: 最新案への反応とは断定しない
        basis["blocked_by"].append("reaction_target_unresolved")
        return "reaction_target_unresolved", basis
    if acc_unk:
        basis["blocked_by"].append("acceptance_target_unresolved")
        return "accept_target_unresolved", basis
    if req or wish_change:
        return "request", basis
    if acc_oth:
        basis["blocked_by"].append("acceptance_targets_other_proposal")
        return "accept_other_proposal", basis
    if any(oth.values()):
        return "reaction_to_other_proposal_only", basis
    return "none", basis


def decide6(latest, statuses):
    ok = latest not in (None, "P000") and bool(statuses) and all(s == "accept" for s, _ in statuses.values())
    return {"version": REACTIONS6_VERSION, "latest_proposal_id": latest, "terminate": ok, "reason": "all_explicit_accept" if ok else None,
            "statuses": {p: s for p, (s, _) in statuses.items()}, "basis": {p: b for p, (_, b) in statuses.items()},
            "not_accepting": sorted(p for p, (s, _) in statuses.items() if s != "accept"),
            "note": "記録上の終了条件の判定。人が実際に受容したという意味ではない"}
