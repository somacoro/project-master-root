"""V/R ゲート（gate-vr-v1、2026-12-03）。不要な状態の追加を避け、利用を制御すべき情報を明示するための判定。

V と R を別々に判定する（固定コード。LLM に判定式を作らせない）。
- V: 今回の選択へ追加すべき、有効な選好情報があるか。
  含める: 今回に適用できる希望帯・受容の言明・明示的な「距離にこだわらない」（b-state の stated_by_user）、
          今回に適用できる距離の評価からの片側・両側の境界（estimated_boundaries の lower_side_only／upper_side_only／both_sides_constrained）。
  欄の見出しだけで空と扱わない。V が無い場合も、理由を分ける:
          no_evidence（何も無い）／held_scope_unknown（範囲不明で保留）／conflict（評価どうしの矛盾）／
          reference_unresolved（参照木が決まらない）／extraction_failed（抽出・検証で捨てた）／system_policy_only（前の要求の操作目標など、方針で持ち越さないものだけ）。
- R: 今回の選好判断で利用を制御すべき、利用者が明示した情報があるか。
  含める（今回の対象・課題・時点との対応を確かめたものだけ）:
    user_retraction   利用者が取り消した言明（以後どの対象・課題でも）
    user_replacement  利用者が言い直した古い言明
    user_exception    利用者が一時的な例外と言った言明で、今回が別の物体・別の課題、またはその課題が終わったもの
    user_object_limit 利用者が「このベンチだけ」等と言った言明で、今回が別の物体
    user_task_limit   利用者が「今回だけ・この展示の間」等と言った言明で、今回が別の課題
    same_family_restatement 上の制限付きの言明と同じ要求系列・同じ値の言い直し（出所: 要求系列 ID）
  含めない: 範囲 unknown、前の要求の操作目標（システムの方針）、期限が言われていない記録の課題終了での失効、
            not_applicable という区分そのもの。これらは R にせず、生の履歴のまま（A と同じ扱い）に任せる。
- 分岐: none（V なし・R なし）／V_only／R_only／V_and_R。入力の作り方は gated.condition_input。
判定理由・使った証拠 ID・対象・参照木・課題・要求系列・期限を記録する。
"""
import copy

from . import stated as SD

VERSION = "gate-vr-v1"
VALID_EVAL_STATUS = ("lower_side_only", "upper_side_only", "both_sides_constrained")
R_KIND_JA = {"user_retraction": "利用者が取り消した", "user_replacement": "利用者が後で言い直した",
             "user_exception": "利用者が一時的な例外と言った", "user_object_limit": "利用者が対象を限定した",
             "user_task_limit": "利用者が今回の課題に限ると言った", "same_family_restatement": "制限付きの指定と同じ要求の言い直し"}


def _user_scope(it):
    return bool((it.get("scope") or {}).get("source_span"))


def _other_tree(it, ctx):
    return bool(it.get("reference_object_id") and ctx.get("reference_id") and it["reference_object_id"] != ctx["reference_id"])


def _r_kind(it, ctx):
    """利用者が明示した制限で、今回の対象・課題・時点を外れるものなら、その種類（無ければ None と方針上の理由）。"""
    sc = it.get("scope") or {}
    if it["status"] == "retracted":
        return "user_retraction", "retracted_by_user"
    if it["status"] == "superseded":
        return "user_replacement", "superseded_by_user"
    if sc.get("exception"):
        if it.get("target_object_id") != ctx.get("target_id"):
            return "user_exception", "exception_other_object"
        if it.get("task_id") != ctx.get("task_id") or it["status"] == "task_ended":
            return "user_exception", "exception_task_over"
        return None, "exception_same_object_task_other_request"       # 同じ物体・同じ課題の例外は今も続く（R にしない）
    if _user_scope(it) and sc.get("objects") == "this_object" and it.get("target_object_id") and it["target_object_id"] != ctx.get("target_id"):
        return "user_object_limit", "object_limit_other_object"
    if _user_scope(it) and sc.get("duration") == "this_task" and it.get("task_id") != ctx.get("task_id"):
        return "user_task_limit", "task_limit_other_task"
    return None, None


def _prov(it, kind, why, ctx):
    return {"statement_id": it["statement_id"], "observation_id": it.get("observation_id"), "request_id": it["request_id"],
            "turn": it["turn"], "source_span": it["source_span"], "scope_span": (it.get("scope") or {}).get("source_span"),
            "meaning": it["source_kind"], "value_text": it["value_text"], "value": copy.deepcopy(it["value"]),
            "about_object": it.get("target_object_id"), "reference_tree": it.get("reference_object_id"), "task": it.get("task_id"),
            "request_family": it.get("request_family_id"), "status": it["status"], "kind": kind, "kind_ja": R_KIND_JA[kind],
            "retracted_by_request": it.get("retracted_by"), "superseded_by_statement": it.get("superseded_by"),
            "why_now": why, "now": {"target": ctx.get("target_id"), "task": ctx.get("task_id"), "request": ctx.get("request_id")}}


def restrictions(st, ctx):
    """R の候補（出所つき）と、R にしなかった不適用の記録（方針上の理由つき）。"""
    out, nonr = [], []
    if st is None:
        return out, nonr
    for it in st["items"]:
        if _other_tree(it, ctx):
            nonr.append({"statement_id": it["statement_id"], "why": "other_reference_tree"})
            continue
        cls, why = SD.applicability(it, ctx)
        if cls == "applicable" and it["status"] == "active":
            continue
        kind, rwhy = _r_kind(it, ctx)
        if kind:
            out.append(_prov(it, kind, rwhy, ctx))
        else:
            nonr.append({"statement_id": it["statement_id"], "why": rwhy or why, "status": it["status"], "meaning": it["source_kind"],
                         "class": "held" if cls == "held" else "system_policy_or_other"})
    # 同じ要求系列・同じ値の言い直し（制限付きの指定を訂正の中で言い直したもの）。出所は要求系列 ID で追える範囲だけ
    base = [r for r in out if r["kind"] in ("user_exception", "user_object_limit", "user_task_limit") and r["request_family"]]
    have = {r["statement_id"] for r in out}
    for it in st["items"]:
        if it["statement_id"] in have:
            continue
        for r in base:
            if it.get("request_family_id") == r["request_family"] and it["value_text"] == r["value_text"] and it["statement_id"] != r["statement_id"]:
                cls, _ = SD.applicability(it, ctx)
                if cls == "applicable" and it["status"] == "active":
                    continue
                p = _prov(it, "same_family_restatement", f"restates {r['statement_id']}", ctx)
                p["restates"] = r["statement_id"]
                out.append(p)
                have.add(it["statement_id"])
                nonr[:] = [x for x in nonr if x["statement_id"] != it["statement_id"]]
                break
    return out, nonr


def assess(st, state, ctx, dp=None):
    """V/R の判定。state は stated.selection_state の結果（b-state-v1）、st は stated の状態、ctx は ab_context、dp は v1.1 の距離の状態。"""
    valid, absent = [], []
    if state is None or state.get("unsupported"):
        return {"version": VERSION, "V": False, "R": False, "branch": "none", "valid": [], "V_absent_reasons": ["unsupported"],
                "V_notes": [], "restrictions": [], "not_restricted": [], "uncontrolled": [], "ctx": dict(ctx)}
    for x in state.get("stated_by_user") or []:
        valid.append({"type": "stated", "statement_id": x["id"], "meaning": x["meaning"], "value": x["value"], "applies": x.get("applies"),
                      "about_object": x.get("about_object"), "task": x.get("task"), "scope": x.get("scope")})
    eb = state.get("estimated_boundaries") or {}
    if eb.get("status") in VALID_EVAL_STATUS:
        valid.append({"type": "evaluation_boundary", "status": eb["status"], "layer": eb.get("layer"),
                      "evidence_ids": [s["evidence_id"] for s in eb.get("sources") or []],
                      "sources": [{k: s.get(k) for k in ("evidence_id", "source", "evaluation", "distance_m", "scope", "about_object")}
                                  for s in eb.get("sources") or []]})
    unc = state.get("uncertain") or []
    if not ctx.get("reference_id") or eb.get("status") == "reference_tree_unresolved":
        absent.append("reference_unresolved")
    if eb.get("status") == "conflict":
        absent.append("conflict")
    if any(x.get("kind") in ("stated_scope_unknown", "evaluation_scope_unknown") for x in unc):
        absent.append("held_scope_unknown")
    if any(x.get("kind") == "extraction_dropped" for x in unc):
        absent.append("extraction_failed")
    R, nonr = restrictions(st, ctx)
    if any(x.get("class") == "system_policy_or_other" for x in nonr):
        absent.append("system_policy_not_carried")
    if not absent:
        absent.append("no_evidence")
    # v1.1 の評価の証拠を利用者が取り消したもの（推定からは除かれている）。今回の履歴制御は文の出所（手番）を持たないので未対応として記録する
    uncontrolled = [{"evidence_id": e["evidence_id"], "request_id": e.get("request_id"), "source_span": e.get("source_span"),
                     "why": "evaluation_retraction_turn_not_traced"}
                    for e in ((dp or {}).get("evidence") or []) if e.get("status") == "retracted"]
    V = bool(valid)
    branch = ("V_and_R" if R else "V_only") if V else ("R_only" if R else "none")
    return {"version": VERSION, "V": V, "R": bool(R), "branch": branch, "valid": valid,
            "V_absent_reasons": [] if V else absent, "V_notes": absent if V else [],
            "restrictions": R, "not_restricted": nonr, "uncontrolled": uncontrolled, "ctx": dict(ctx)}
