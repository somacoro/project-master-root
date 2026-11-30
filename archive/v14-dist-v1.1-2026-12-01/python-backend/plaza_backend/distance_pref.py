"""距離の受容証拠・適用範囲・要求系列と、撤回可能な推定（distance_evidence_v1）。
仕様: doc/research/distance_preference_spec_2026-11-28.md。暫定値の理由: doc/10_decisions_and_open_questions.md（2026-11-28）。

ベンチと「特定した木」の水平中心距離 d について、受容領域を区間 [L, U] と仮定する（モデル上の仮定）。
- too_close(d): d < L、too_far(d): U < d、acceptable(d): L <= d <= U。
- 区間モデルでは、有効な証拠はちょうど4つの値に集約される: L > a（近すぎの最大）、L <= b（受容の最小）、U >= c（受容の最大）、U < e（遠すぎの最小）。
  同じ制約を何回述べても値は変わらない（重複に対して不変）。
- 状態はこの制約・未同定の側・使った証拠IDを返す。候補の評価には、制約と整合する格子上の区間仮説 (L, U) に対する
  区間外距離 v(d) = max(L-d,0) + max(d-U,0) の平均を使う（均等の重みは計算上の仮定で、確率とは呼ばない）。
  片側の証拠しかない場合は、その側の項だけを使う（反対側の境界を作らない）。さらに、その側の仮説の範囲が証拠で
  区切られていない場合（例: 近すぎの証拠だけ）は、平均ではなく「確実に区間外」の距離だけを罰する（距離領域の上限を好みにしない）。
- 証拠が無い層は個人化しない（寄与 0）。整合する仮説がなければ conflict として保留する（古い証拠を黙って捨てない）。

LLM は評価の種類・対象・参照・範囲を構造化するだけで、距離は提示した配置から Python が計算する。
このモジュールはセッションから独立した純粋関数で、状態（dict）は pref["distance"] に保存される。
"""
import math

VERSION = "distance_evidence_v1.1"    # v1.1（2026-12-01）: 系列の事前判定・確認済み範囲の継承・確認の照合と計数・参照木IDの優先。v1 は archive/v13-distance-v1-2026-11-28
KINDS = ("too_close", "too_far", "acceptable")
NON_EVIDENCE = ("plain_accept", "plain_reject")
SCOPES = ("this_object", "task", "general", "exception", "unknown")
MODES = ("S", "P", "R", "F")      # 提案方式・範囲なし・反復の区別なし（episode を系列とみなす）・固定設定

DEFAULTS = {"version": VERSION, "d_min_m": 0.0, "d_max_m": 15.0, "grid_m": 0.25, "cost_scale_m": 1.0,
            "alpha_per_scale": 0.1, "fixed_interval_m": [2.0, 4.0], "ask_scope_when_unknown": True,
            "max_questions_per_evidence": 1, "max_questions_per_family": 1, "reference_policy": "fixed_id"}


def settings(config):
    return {**DEFAULTS, **((config or {}).get("distance_pref") or {})}


def new_state(cfg):
    return {"version": cfg["version"], "settings": dict(cfg), "evidence": [], "events": [], "families": [], "questions": [],
            "seq": {"evidence": 0, "family": 0, "question": 0, "event": 0}}


def _next(st, kind, prefix):
    st["seq"][kind] += 1
    return f"{prefix}{st['seq'][kind]:03d}"


def center_distance(scene, a_id, b_id):
    obj = {o["object_id"]: o for o in scene["objects"]}
    if a_id not in obj or b_id not in obj:
        return None
    a, b = obj[a_id]["position_m"], obj[b_id]["position_m"]
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def log(st, kind, **kw):
    e = {"event_id": _next(st, "event", "de"), "kind": kind, **kw}
    st["events"].append(e)
    return e


# ------------------------------------------------------------------ 要求系列
def resolve_family(st, target_id, task_id, continues, pending_family=None):
    """候補選択の前に、この要求が新しい要求か続きかを決める（状態は変えない）。戻り値 {"family_id", "link"}。
    - 提示中の案と同じ対象・同じ課題への訂正 → その案の系列（pending_correction）
    - 明示的な続き（「やっぱり」等）で、同じ対象・同じ課題の直近の系列がある → その系列（explicit_continuation）
    - それ以外 → 新しい要求（family_id は None。旧系列の局所・範囲不明の証拠は持ち越さない）"""
    if pending_family:
        f = next((x for x in st["families"] if x["family_id"] == pending_family), None)
        if f and f["target_id"] == target_id and f["task_id"] == task_id:
            return {"family_id": f["family_id"], "link": "pending_correction"}
    if continues:
        prev = [x for x in st["families"] if x["target_id"] == target_id and x["task_id"] == task_id and x["status"] == "open"]
        if prev:
            return {"family_id": prev[-1]["family_id"], "link": "explicit_continuation"}
        return {"family_id": None, "link": "new_continuation_unmatched"}     # 続きと言われても該当系列が無い: 新しい要求
    return {"family_id": None, "link": "new"}


def commit_family(st, res, target_id, reference_id, task_id, episode_id):
    """提案が成立した後に系列を確定する（失敗した要求で系列を開閉しない）。戻り値 (family_id, link)。"""
    if res["family_id"]:
        f = next(x for x in st["families"] if x["family_id"] == res["family_id"])
        f["episode_ids"] = sorted(set(f["episode_ids"]) | {episode_id})
        return f["family_id"], res["link"]
    for x in st["families"]:          # 新しい系列を開くと、同じ課題の他の系列は閉じる（同時に1つの未達要求）
        if x["status"] == "open" and x["task_id"] == task_id:
            x["status"], x["closed_reason"] = "closed", "new_request"
    fid = _next(st, "family", "rf")
    st["families"].append({"family_id": fid, "target_id": target_id, "reference_id": reference_id, "task_id": task_id,
                           "episode_ids": [episode_id], "status": "open", "confirmed_scope": None})
    return fid, res["link"]


def family_for(st, target_id, reference_id, task_id, episode_id, continues, pending_family=None):
    """v1 互換（resolve → commit を続けて行う）。"""
    return commit_family(st, resolve_family(st, target_id, task_id, continues, pending_family), target_id, reference_id, task_id, episode_id)


# ------------------------------------------------------------------ 証拠
def add_evaluation(st, *, kind, proposal, target_id, reference_id, request_id, source_span, task_id, scope=None,
                   extractor="structured", utterance_id=None, current_proposal_id=None):
    """提示した案（proposal）への明示的な距離評価を証拠にする。検証できない結び付けは推定へ入れず、理由を返す。"""
    if kind not in KINDS:
        return None, f"unknown_kind:{kind}"
    if proposal is None:
        return None, "no_evaluated_proposal"
    sc = proposal["scene"]
    if target_id not in proposal.get("changed_object_ids", []):
        return None, "target_not_in_proposal"
    ref = next((o for o in sc["objects"] if o["object_id"] == reference_id), None)
    if ref is None or ref["type_id"] != "tree":
        return None, "reference_not_a_tree"
    d = center_distance(sc, target_id, reference_id)
    dup = next((e for e in st["evidence"] if e["status"] == "active" and e["evaluated_proposal_id"] == proposal["proposal_id"]
                and e["feedback_kind"] == kind and e["target_object_id"] == target_id and e["reference_object_id"] == reference_id), None)
    scope = dict(scope or {"kind": "unknown"})
    if scope.get("kind") not in SCOPES:
        return None, f"unknown_scope:{scope.get('kind')}"
    fam = next((f for f in st["families"] if f["family_id"] == proposal.get("request_family_id")), None)
    conf = (fam or {}).get("confirmed_scope")
    inherited = None
    if conf and fam["target_id"] == target_id and fam.get("reference_id") in (None, reference_id):
        if scope["kind"] == "unknown" and conf.get("kind"):
            # 同じ要求系列（同じ対象・参照木）で確認済みの範囲を継承する。言い直した範囲があればそちらを使う
            scope = {"kind": conf["kind"], "confirmed_by": conf["question_id"], "source_span": None}
            inherited = conf["question_id"]
        elif scope["kind"] != "unknown" and conf.get("kind") and scope["kind"] != conf["kind"]:
            inherited = f"differs_from:{conf['question_id']}"
    target_type = next(o["type_id"] for o in sc["objects"] if o["object_id"] == target_id)
    eid = _next(st, "evidence", "dv")
    ev = {"evidence_id": eid, "request_id": request_id, "utterance_id": utterance_id or request_id, "source_span": source_span,
          "source_kind": "distance_evaluation", "extractor_version": extractor,
          "evaluated_proposal_id": proposal["proposal_id"], "evaluated_is_current": proposal["proposal_id"] == current_proposal_id,
          "scene_revision": proposal["base_scene_revision"], "target_object_id": target_id, "target_type": target_type,
          "reference_object_id": reference_id, "reference_policy": st["settings"]["reference_policy"], "distance_m": round(d, 4),
          "feedback_kind": kind, "explicit_distance_evaluation": True,
          "episode_id": proposal.get("episode_id"), "request_family_id": proposal.get("request_family_id"), "task_id": task_id,
          "scope": {"kind": scope["kind"], "object_id": target_id if scope["kind"] in ("this_object", "exception", "unknown") else None,
                    "object_type": target_type, "task_id": task_id, "confirmed_by": scope.get("confirmed_by"),
                    "source_span": scope.get("source_span")},
          "status": "active", "duplicate_of": dup["evidence_id"] if dup else None, "supersedes": None, "superseded_by": None,
          "retracted_by": None, "ended_reason": None, "scope_inherited": inherited}
    st["evidence"].append(ev)
    log(st, "evidence_added", evidence_id=eid, request_id=request_id, duplicate_of=ev["duplicate_of"])
    return ev, None


def record_plain(st, kind, proposal_id, request_id):
    """通常の採用・却下。配置の確定には使うが、距離の受容・不満の証拠は作らない（記録だけ）。"""
    assert kind in NON_EVIDENCE
    return log(st, kind, proposal_id=proposal_id, request_id=request_id, note="距離の証拠は作らない")


def retract(st, evidence_ids, request_id, reason="explicit_retraction"):
    done = []
    for e in st["evidence"]:
        if e["evidence_id"] in evidence_ids and e["status"] == "active":
            e["status"], e["retracted_by"] = "retracted", request_id
            done.append(e["evidence_id"])
    log(st, "retracted", evidence_ids=done, request_id=request_id, reason=reason)
    return done


def supersede(st, old_ids, new_id, request_id):
    for e in st["evidence"]:
        if e["evidence_id"] in old_ids and e["status"] == "active":
            e["status"], e["superseded_by"] = "superseded", new_id
    new = next(e for e in st["evidence"] if e["evidence_id"] == new_id)
    new["supersedes"] = list(old_ids)
    log(st, "superseded", old=list(old_ids), new=new_id, request_id=request_id)


def end_task(st, task_id, request_id):
    """課題終了: 課題範囲・対象限定・範囲未確定・例外の証拠と、その課題の系列・保留中の質問を失効させる。一般は残す。"""
    ended = []
    for e in st["evidence"]:
        if e["status"] == "active" and e["task_id"] == task_id and e["scope"]["kind"] != "general":
            e["status"], e["ended_reason"] = "task_ended", "task_end"
            ended.append(e["evidence_id"])
    for f in st["families"]:
        if f["task_id"] == task_id and f["status"] == "open":
            f["status"], f["closed_reason"] = "closed", "task_end"
    for q in st["questions"]:
        if q["task_id"] == task_id and q["status"] == "pending":
            q["status"] = "expired"
            log(st, "question_expired", question_id=q["question_id"])
    log(st, "task_ended", task_id=task_id, ended_evidence_ids=ended, request_id=request_id)
    return ended


# ------------------------------------------------------------------ 適用範囲の確認
SCOPE_QUESTION = "この距離感を、今回のほかのベンチにも使いますか。それとも、このベンチだけですか。普段の好みですか。"
ANSWERS = {"this_object": "このベンチだけ", "task": "今回のほかのベンチにも", "general": "普段の好み"}


def maybe_ask(st, ev, task_id):
    """範囲未確定の評価に確認を作る。戻り値 (question, "new"|"reshown"|None)。
    - 同じ証拠には1回まで。同じ要求系列には max_questions_per_family 回まで（「答えない」も1回と数え、再び聞かない）。
    - 保留中の確認に証拠をまとめるのは、対象・参照木・要求系列が一致する場合だけ（再表示として数える）。"""
    if not st["settings"]["ask_scope_when_unknown"] or ev["scope"]["kind"] != "unknown":
        return None, None
    if any(ev["evidence_id"] in q["evidence_ids"] for q in st["questions"]):
        return None, None
    key = (ev["target_object_id"], ev["reference_object_id"], ev["request_family_id"])
    same = [q for q in st["questions"] if (q["target_object_id"], q["reference_object_id"], q["request_family_id"]) == key]
    pending = next((q for q in same if q["status"] == "pending"), None)
    if pending:
        pending["evidence_ids"].append(ev["evidence_id"])
        log(st, "question_reshown", question_id=pending["question_id"], evidence_id=ev["evidence_id"])
        return pending, "reshown"
    if len(same) >= st["settings"].get("max_questions_per_family", 1):
        log(st, "question_not_asked", evidence_id=ev["evidence_id"], reason="family_limit", previous=[q["question_id"] for q in same])
        return None, None
    q = {"question_id": _next(st, "question", "dq"), "evidence_ids": [ev["evidence_id"]], "text": SCOPE_QUESTION,
         "options": dict(ANSWERS), "task_id": task_id, "request_family_id": ev["request_family_id"],
         "target_object_id": ev["target_object_id"], "reference_object_id": ev["reference_object_id"], "status": "pending", "answer": None}
    st["questions"].append(q)
    log(st, "question_asked", question_id=q["question_id"], evidence_ids=q["evidence_ids"])
    return q, "new"


def question_counts(st):
    """確認の新規発生・再表示・回答・取消・失効・保留中を別に数える。"""
    ev = [e["kind"] for e in st["events"]]
    return {"new": ev.count("question_asked"), "reshown": ev.count("question_reshown"),
            "answered": sum(q["status"] == "answered" for q in st["questions"]),
            "cancelled": sum(q["status"] == "cancelled" for q in st["questions"]),
            "expired": sum(q["status"] == "expired" for q in st["questions"]),
            "pending": sum(q["status"] == "pending" for q in st["questions"]),
            "not_asked_family_limit": ev.count("question_not_asked")}


def answer(st, question_id, ans, request_id):
    """回答を元の質問へ対応づける。cancel は範囲未確定のまま。回答は配置・確定版を変えない。"""
    q = next((x for x in st["questions"] if x["question_id"] == question_id), None)
    if q is None:
        return None, "unknown_question"
    if q["status"] != "pending":
        return q, f"question_{q['status']}"
    fam = next((f for f in st["families"] if f["family_id"] == q.get("request_family_id")), None)
    if ans == "cancel":
        q["status"], q["answer"] = "cancelled", None
        if fam is not None:
            fam["confirmed_scope"] = {"kind": None, "question_id": question_id, "declined": True}
    elif ans in ANSWERS:
        q["status"], q["answer"] = "answered", ans
        if fam is not None:
            fam["confirmed_scope"] = {"kind": ans, "question_id": question_id}
        for e in st["evidence"]:
            if e["evidence_id"] in q["evidence_ids"] and e["status"] == "active" and e["scope"]["kind"] == "unknown":
                e["scope"].update(kind=ans, confirmed_by=question_id, object_id=e["target_object_id"] if ans == "this_object" else None)
    else:
        return q, f"unknown_answer:{ans}"
    log(st, "question_answered", question_id=question_id, answer=ans, request_id=request_id)
    return q, None


# ------------------------------------------------------------------ 推定
def derive(evidence, cfg):
    """有効な証拠（重複・撤回済みを除いた入力）から推定を作る。同じ入力・設定から同じ結果（再構成可能）。"""
    used = [e for e in evidence if e["status"] == "active" and e["feedback_kind"] in KINDS]
    excluded = [{"evidence_id": e["evidence_id"], "reason": e["status"]} for e in evidence if e["status"] != "active"]
    if not used:
        return {"status": "no_evidence", "used_evidence_ids": [], "excluded": excluded, "constraints": None, "settings_version": cfg["version"]}
    refs = {(e["target_type"], e["reference_object_id"]) for e in used}
    tc = [e["distance_m"] for e in used if e["feedback_kind"] == "too_close"]
    tf = [e["distance_m"] for e in used if e["feedback_kind"] == "too_far"]
    ac = [e["distance_m"] for e in used if e["feedback_kind"] == "acceptable"]
    c = {"L_gt": max(tc) if tc else None, "L_le": min(ac) if ac else None, "U_ge": max(ac) if ac else None, "U_lt": min(tf) if tf else None}
    lower_side = bool(tc or ac)            # L について何か分かっている
    upper_side = bool(tf or ac)
    lo, hi, g = cfg["d_min_m"], cfg["d_max_m"], cfg["grid_m"]
    grid = [round(lo + i * g, 6) for i in range(int(round((hi - lo) / g)) + 1)]
    Ls = [x for x in grid if (c["L_gt"] is None or x > c["L_gt"]) and (c["L_le"] is None or x <= c["L_le"])]
    Us = [x for x in grid if (c["U_lt"] is None or x < c["U_lt"]) and (c["U_ge"] is None or x >= c["U_ge"])]
    hyps = [(L, U) for L in Ls for U in Us if L <= U]
    conflict = (c["L_gt"] is not None and c["L_le"] is not None and c["L_gt"] >= c["L_le"]) or \
               (c["U_ge"] is not None and c["U_lt"] is not None and c["U_ge"] >= c["U_lt"]) or \
               (c["L_gt"] is not None and c["U_lt"] is not None and c["L_gt"] >= c["U_lt"])
    if conflict or not hyps:
        return {"status": "conflict", "used_evidence_ids": [e["evidence_id"] for e in used], "excluded": excluded, "constraints": c,
                "conflict_reason": "整合する区間がない" if conflict else "格子上に整合する区間がない（距離領域・格子の設定）",
                "settings_version": cfg["version"], "reference": sorted(refs)}
    status = "identified_enough_for_ranking" if (lower_side and upper_side) else "partially_identified"
    # 仮説の平均を使うのは、その側の仮説の範囲が証拠で区切られている時だけ。区切られていない側（例: 近すぎの証拠だけ）で
    # 距離領域の上限まで平均すると「遠いほどよい」を作ってしまうので、確実に区間外と分かる距離だけを罰する
    l_avg = lower_side and (c["L_le"] is not None or c["U_lt"] is not None)
    u_avg = upper_side and (c["U_ge"] is not None or c["L_gt"] is not None)
    return {"status": status, "used_evidence_ids": [e["evidence_id"] for e in used], "excluded": excluded, "constraints": c,
            "lower_side_identified": lower_side, "upper_side_identified": upper_side, "n_hypotheses": len(hyps),
            "lower_cost": "mean_over_hypotheses" if l_avg else ("certain_violation_only" if lower_side else "unused"),
            "upper_cost": "mean_over_hypotheses" if u_avg else ("certain_violation_only" if upper_side else "unused"),
            "L_range": [min(h[0] for h in hyps), max(h[0] for h in hyps)], "U_range": [min(h[1] for h in hyps), max(h[1] for h in hyps)],
            "_hyps": hyps, "settings_version": cfg["version"], "reference": sorted(refs),
            "text": describe(c)}


def describe(c):
    """「1 < L <= 3 <= U < 5」の形。分からない側は書かない（最適値・全区間の受容とは書かない）。"""
    left = ([f"{c['L_gt']:g} < L"] if c["L_gt"] is not None else []) + ([f"L <= {c['L_le']:g}"] if c["L_le"] is not None else [])
    right = ([f"{c['U_ge']:g} <= U"] if c["U_ge"] is not None else []) + ([f"U < {c['U_lt']:g}"] if c["U_lt"] is not None else [])
    return "、".join(left + right) or "制約なし"


def cost(est, d, cfg):
    """候補距離 d の区間外距離の平均（m を cost_scale_m で正規化）。片側だけ同定された場合はその側の項だけ。"""
    if est["status"] not in ("identified_enough_for_ranking", "partially_identified"):
        return 0.0
    hy = est["_hyps"]
    lc, uc = est.get("lower_cost", "mean_over_hypotheses"), est.get("upper_cost", "mean_over_hypotheses")
    if lc == "mean_over_hypotheses":
        vl = sum(max(L - d, 0.0) for L, _ in hy) / len(hy)
    elif lc == "certain_violation_only":
        vl = max(min(L for L, _ in hy) - d, 0.0)
    else:
        vl = 0.0
    if uc == "mean_over_hypotheses":
        vu = sum(max(d - U, 0.0) for _, U in hy) / len(hy)
    elif uc == "certain_violation_only":
        vu = max(d - max(U for _, U in hy), 0.0)
    else:
        vu = 0.0
    return (vl + vu) / cfg["cost_scale_m"]


def fixed_estimate(cfg):
    """条件 F: 同じ距離評価の形式で、個別の証拠に依存しない固定区間（開発データだけで決めた値）。"""
    L, U = cfg["fixed_interval_m"]
    return {"status": "identified_enough_for_ranking", "used_evidence_ids": [], "excluded": [], "constraints": {"fixed": [L, U]},
            "lower_side_identified": True, "upper_side_identified": True, "_hyps": [(L, U)], "n_hypotheses": 1,
            "L_range": [L, L], "U_range": [U, U], "lower_cost": "mean_over_hypotheses", "upper_cost": "mean_over_hypotheses",
            "settings_version": cfg["version"], "text": f"固定区間 {L:g}〜{U:g} m"}


# ------------------------------------------------------------------ 層の選択
def applicable(st, mode, target_id, target_type, reference_id, task_id, family_id, episode_id):
    """後続の候補選択に使う証拠の層を選ぶ。戻り値 (layer, evidence, audit)。

    S: 対象限定（同じ物体・現在の系列。範囲未確定もここだけ）→ 課題（同じ課題・同じ種類）→ 一般（同じ種類）の順に、
       有効な証拠がある最初の層を使う。下位層は消さない。上位層の矛盾は下位へ切り替えて隠さない。
    R: S と同じ規則で、系列の代わりに技術上の episode を単位にする（採用後の続きは別の要求になる）。
    P: 範囲を区別せず、撤回・置換されていない証拠をすべて（課題終了・例外・他物体も）まとめる。
    例外の範囲の証拠は、同じ物体・同じ系列の中でしか使わない（S・R）。参照木が違う証拠は使わない。
    """
    ev = [e for e in st["evidence"] if e["reference_object_id"] == reference_id and e["target_type"] == target_type]
    if mode == "P":
        use = [e for e in ev if e["status"] in ("active", "task_ended")]
        use = [{**e, "status": "active"} for e in use]
        return "pooled", use, {"mode": "P", "note": "範囲・期限を区別しない"}
    act = [e for e in ev if e["status"] == "active"]
    unit = (lambda e: e["episode_id"] == episode_id) if mode == "R" else (lambda e: e["request_family_id"] == family_id)
    local = [e for e in act if e["target_object_id"] == target_id and unit(e) and e["scope"]["kind"] in ("this_object", "unknown", "exception")]
    task = [e for e in act if e["scope"]["kind"] == "task" and e["task_id"] == task_id]
    gen = [e for e in act if e["scope"]["kind"] == "general"]
    held = [e["evidence_id"] for e in act if e["scope"]["kind"] in ("unknown",) and e not in local]
    for name, layer in (("object", local), ("task", task), ("general", gen)):
        if layer:
            return name, layer, {"mode": mode, "held_unknown_scope": held, "lower_layers_unused": [x["evidence_id"] for n, lay in
                                 (("task", task), ("general", gen)) if n != name for x in lay]}
    return "none", [], {"mode": mode, "held_unknown_scope": held}


def estimate_for(st, mode, cfg, **kw):
    if mode == "F":
        return "fixed", fixed_estimate(cfg), {"mode": "F"}
    layer, evs, audit = applicable(st, mode, **kw)
    return layer, derive(evs, cfg), audit


def public(est):
    """保存・表示用（内部の仮説リストを除く）。"""
    return {k: v for k, v in est.items() if not k.startswith("_")}


def independent_support(st, mode="S"):
    """持続性の数え方（診断用）: 同じ証拠の繰り返し・再送は数えない。S は系列、R は episode を独立単位として数える。"""
    act = [e for e in st["evidence"] if e["status"] == "active" and not e["duplicate_of"]]
    key = "request_family_id" if mode == "S" else "episode_id"
    return {"evidence": len(act), "independent_units": len({e[key] for e in act})}
