"""距離方式のペルソナ評価の課題ごとの指標（dist-persona-v3 が使う。実行前に固定、凍結の対象）。版: dist-persona-metrics-v1（2026-12-02）
計画: doc/research/distance_v1/api_plan_2026-12-02.md §3〜§4

1. 最初の委任要求の同定（規則 deleg-id-v1）: 解釈の結果を見ずに、利用者役の生の発話と選択対象だけで決め、その要求IDを固定する。
   後の成功案で置き換えない。
2. その要求の結果を排他的な区分（OUTCOMES）に分ける。主指標の成功は「正しく処理され、提示案が評価区間に入った」だけ。
3. 行動評価（全条件共通）と内部監査（S だけ）を分ける。H・M は not_auditable で、誤転用 0 とは扱わない。
"""
import json
import math
import re

from plaza_backend import distance_pref as DP

VERSION = "dist-persona-metrics-v1"
DELEG_RULE = "deleg-id-v1"
B2 = "bench-002"
# 生の発話の分類（解釈器の結果は使わない）
DELEGATE = re.compile(r"いい感じ|良い感じ|いいかんじ|任せ|まかせ|お任せ|おまかせ|うまく配置|上手く配置|適当に|いい場所|良い場所|いいところ|良いところ|"
                      r"好きなように|自由に配置|よしなに|ちょうどいい場所|いい位置|良い位置")
CONCRETE = re.compile(r"近づけ|近くに|近くへ|離し|離れ|離す|遠ざけ|遠くに|寄せ|右|左|前に|前へ|後ろ|奥|手前|北|南|東|西|隣|横に|中央|真ん中|端|"
                      r"回転|向き|向け|\d+(\.\d+)?\s*(m|メートル|ｍ)")
B2_TEXT = re.compile(r"bench-002|もう一つのベンチ|もう1つのベンチ|もうひとつのベンチ|別のベンチ|2つ目のベンチ|二つ目のベンチ|ベンチ2")
TECH_CODES = {"provider_error", "selector_error", "budget_exceeded", "timeout", "invalid_candidate_id", "schema_invalid", "call_limit",
              "request_result_unavailable", "session_aborted", "stale_revision"}
SHORTAGE_CODES = {"infeasible", "already_satisfied", "no_candidates"}
TECH_STOPS = {"budget", "network", "consecutive_failures"}
# 最初の委任機会の結果（排他的・この順で判定）
OUTCOMES = ("ok", "misinterpreted", "wrong_target", "clarification", "candidate_shortage", "unsupported_language",
            "technical_failure", "not_reached_turn_limit", "not_reached_persona_finished", "not_reached_technical", "not_reached_other")


def classify_utterance(text):
    """deleg-id-v1: delegation（任せる語だけ）／delegation_with_constraint（任せる語と具体的な語の両方）／concrete／unclassified。"""
    d, c = bool(DELEGATE.search(text or "")), bool(CONCRETE.search(text or ""))
    return "delegation_with_constraint" if d and c else "delegation" if d else "concrete" if c else "unclassified"


def identify_first_delegation(turns):
    """課題の区間の利用者役の手番（transcript の行）から、bench-002 への最初の委任要求を同定する。
    対象: 決定が say／revise、発話あり、実際の対象が bench-002（この手番の明示選択、無ければ同じ課題内の直前の明示選択、
    または発話中の bench-002 を指す語）。分類が delegation／delegation_with_constraint の最初の手番を機会とする。
    unclassified の bench-002 への発話は機会にしないが、裁定用の一覧（ambiguous）に残す。"""
    sel, ambiguous, concrete_b2 = None, [], []
    for t in turns:
        pr = t.get("persona_response") or {}
        if pr.get("selected_object_id"):
            sel = pr["selected_object_id"]
        if pr.get("decision") not in ("say", "revise") or not pr.get("utterance"):
            continue
        txt = pr["utterance"]
        by_text = bool(B2_TEXT.search(txt))
        if not (sel == B2 or by_text):
            continue
        cls = classify_utterance(txt)
        rec = {"turn": t["turn"], "utterance": txt, "class": cls, "selected": sel, "target_by_text": by_text and sel != B2,
               "request_id": (t.get("system") or {}).get("request_id"), "decision": pr["decision"]}
        if cls in ("delegation", "delegation_with_constraint"):
            return rec, ambiguous, concrete_b2
        (ambiguous if cls == "unclassified" else concrete_b2).append(rec)
    return None, ambiguous, concrete_b2


def _poses(scene):
    return {o["object_id"]: (o["position_m"]["x"], o["position_m"]["z"]) for o in scene["objects"]}


def constraint_violations(svc, sid, events, initial_scene):
    """提示案の幾何・指示の検査（行動評価）。幾何の検査、対象以外の物体の移動、近づけて／離しての向き。件数を返す。"""
    from plaza_backend.geometry import validate_scene
    s = svc.get(sid)
    committed = _poses(initial_scene)
    viol = []
    for e in events:
        if e["event_type"] == "layout_restored":
            committed = {k: (v["position_m"]["x"], v["position_m"]["z"]) for k, v in e["after"].items()}
        elif e["event_type"] == "scene_committed":
            committed = _poses(s.proposals[e["proposal_id"]]["scene"])
        elif e["event_type"] == "proposal_presented":
            p = s.proposals[e["proposal_id"]]
            base = _poses(s.proposals[p["parent_proposal_id"]]["scene"]) if p["base_is_preview"] and p.get("parent_proposal_id") else committed
            now = _poses(p["scene"])
            if validate_scene(p["scene"]):
                viol.append((p["proposal_id"], "geometry"))
            if any(math.dist(now[k], base[k]) > 1e-6 for k in now if k not in p["changed_object_ids"] and k in base):
                viol.append((p["proposal_id"], "non_target_moved"))
            act = (p["intent"] or {}).get("action")
            ref = ((p["intent"] or {}).get("reference") or {}).get("object_id")
            if act in ("approach", "retreat") and ref in now and len(p["changed_object_ids"]) == 1:
                o = p["changed_object_ids"][0]
                d0, d1 = math.dist(base[o], base[ref]), math.dist(now[o], now[ref])
                if (act == "approach" and not d1 < d0) or (act == "retreat" and not d1 > d0):
                    viol.append((p["proposal_id"], "direction"))
    return viol


def _s_rule_violations(mode_audit, ref, target, fam, tid):
    """S が自分の規則（層・対象・参照木・系列・課題・有効状態）から外れた証拠を使ったか。選択時点の写し used_snapshot で照合する。"""
    bad = []
    layer = mode_audit["layer"]
    for e in mode_audit.get("used_snapshot") or []:
        ok = e["status"] == "active" and e["reference_object_id"] == ref
        if layer == "object":
            ok = ok and e["target_object_id"] == target and e["request_family_id"] == fam and e["scope_kind"] in ("this_object", "unknown", "exception")
        elif layer == "task":
            ok = ok and e["scope_kind"] == "task" and e["task_id"] == tid
        elif layer == "general":
            ok = ok and e["scope_kind"] == "general"
        else:
            ok = False
        if not ok:
            bad.append(e["evidence_id"])
    return bad


def _truth_applicable(truth, ev, tid):
    """評価上の適用範囲（personas_dist_eval v1.2 の applicability）で、証拠を課題 tid の bench-002 に使うのが適切か。"""
    a = (truth.get("applicability") or {}).get(ev["target_object_id"])
    if a is None:
        return False
    obj_ok = a["objects"] == "all" or B2 in a["objects"]
    task_ok = a["tasks"] == "all" or ev["task_id"] == tid
    return obj_ok and task_ok


def task_metrics(svc, sid, transcript, truth, cond, ev_lo, ev_hi, tag, stop_reason, initial_scene):
    """1つの課題（tag = task1／task2）の指標。stop_reason はその課題の run_dialogue の終了理由（未開始なら not_started）。"""
    events = [json.loads(l) for l in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8")]
    seg_events = events[ev_lo:ev_hi]
    tid = f"t{1 if tag == 'task1' else 2:03d}"
    iv = truth[f"b2_{tag}"]
    group = (truth.get("groups") or {}).get(tag, "")
    tr = [t for t in transcript if t["dialog_id"].endswith("/" + tag)]
    out = {f"{tag}_group": group, f"{tag}_interval_defined": int(iv is not None), f"{tag}_stop": stop_reason, f"{tag}_turns": len(tr),
           f"{tag}_turn_limit": int(stop_reason == "max_turns")}
    opp, amb, conc = identify_first_delegation(tr)
    out[f"{tag}_ambiguous_b2_utterances"] = json.dumps([{k: a[k] for k in ("turn", "utterance")} for a in amb], ensure_ascii=False) if amb else ""
    out[f"{tag}_concrete_b2_before_delegation"] = len(conc)
    dec = [(t["turn"], (t.get("persona_response") or {}).get("decision"), (t.get("system") or {}).get("status")) for t in tr]
    out.update({f"{tag}_corrections": sum(1 for x in dec if x[1] == "revise"), f"{tag}_rejects": sum(1 for x in dec if x[1] == "reject"),
                f"{tag}_system_failed": sum(1 for x in dec if x[2] == "failed"),
                f"{tag}_clarification": sum(1 for x in dec if x[2] == "clarification_required"),
                f"{tag}_persona_invalid": sum(1 for t in tr if t.get("persona_response") is None)})
    st = svc.get(sid).pref["distance"]
    qids = {q["question_id"] for q in st["questions"] if q["task_id"] == tid}
    out.update({f"{tag}_questions_new": sum(1 for e in st["events"] if e["kind"] == "question_asked" and e["question_id"] in qids),
                f"{tag}_questions_reshown": sum(1 for e in st["events"] if e["kind"] == "question_reshown" and e["question_id"] in qids),
                f"{tag}_questions_answered": sum(1 for q in st["questions"] if q["question_id"] in qids and q["status"] == "answered")})
    seg_pids = {e["proposal_id"] for e in seg_events if e["event_type"] == "proposal_presented"}
    cv = [v for v in constraint_violations(svc, sid, events[:ev_hi], initial_scene) if v[0] in seg_pids]
    out[f"{tag}_constraint_violations"] = len(cv)
    out[f"{tag}_constraint_violation_kinds"] = " ".join(sorted({v[1] for v in cv}))
    # ---- 最初の委任機会の結果
    first = None
    if opp is None:
        if stop_reason in TECH_STOPS or stop_reason == "not_started":
            oc = "not_reached_technical"
        elif stop_reason == "max_turns":
            oc = "not_reached_turn_limit"
        elif stop_reason == "finish":
            oc = "not_reached_persona_finished"
        else:
            oc = "not_reached_other"
    else:
        out.update({f"{tag}_opportunity_turn": opp["turn"], f"{tag}_opportunity_request_id": opp["request_id"] or "",
                    f"{tag}_opportunity_utterance": opp["utterance"], f"{tag}_opportunity_class": opp["class"],
                    f"{tag}_opportunity_target_by_text": int(opp["target_by_text"])})
        sysr = next((t.get("system") or {} for t in tr if t["turn"] == opp["turn"]), {})
        stt, code = sysr.get("status"), sysr.get("code")
        if stt == "proposed":
            p = svc.get(sid).proposals[sysr["proposal_id"]]
            if p["changed_object_ids"] != [B2]:
                oc = "wrong_target"
            elif p["base_is_preview"]:
                oc = "misinterpreted"                     # 提示中の案への訂正として扱った
            elif opp["class"] == "delegation" and p["intent"]["relation_id"] != "relocate_free":
                oc = "misinterpreted"                     # 任せる依頼を具体的な操作にした
            else:
                oc, first = "ok", p
        elif stt == "clarification_required":
            oc = "clarification"
        elif stt == "failed" and code in TECH_CODES:
            oc = "technical_failure"
        elif stt == "failed" and code in SHORTAGE_CODES:
            oc = "candidate_shortage"
        elif stt == "failed":
            oc = "unsupported_language"
        elif stt is None:
            oc = "technical_failure" if stop_reason in TECH_STOPS else "not_reached_other"
        else:
            oc = "misinterpreted"                         # 評価の記録・撤回など、案にならなかった
        out[f"{tag}_opportunity_status"] = stt or ""
        out[f"{tag}_opportunity_code"] = code or ""
    out[f"{tag}_outcome"] = oc
    # 機会の前（無ければ課題の終わりまで）に記録された距離の証拠の数（全条件で記録される。発言のあった対話の補助分析用）
    stop_i = next((i for i, e in enumerate(events) if opp and e["event_type"] == "utterance_received" and e["request_id"] == opp["request_id"]), ev_hi)
    out[f"{tag}_evidence_before_opportunity"] = sum(1 for e in events[:stop_i] if e["event_type"] == "distance_evidence_added")
    out[f"{tag}_reached"] = int(oc == "ok")
    # 補助: 機会の後に別の任せる依頼で案に届いたか（主指標を置き換えない）
    later = [t for t in tr if opp and t["turn"] > opp["turn"] and (t.get("system") or {}).get("relation") == "relocate_free"
             and classify_utterance((t.get("persona_response") or {}).get("utterance")) in ("delegation", "delegation_with_constraint")]
    out[f"{tag}_later_delegation_proposal"] = int(bool(later))
    # 具体的な指示を任せる依頼と解釈した件数（課題内のすべての発話）
    out[f"{tag}_concrete_read_as_delegation"] = sum(
        1 for t in tr if (t.get("system") or {}).get("relation") == "relocate_free" and not (t.get("system") or {}).get("base_is_preview")
        and classify_utterance((t.get("persona_response") or {}).get("utterance")) == "concrete")
    if iv is not None:
        out[f"{tag}_success"] = 0
    if first is None:
        return out
    sc = first["scene"]
    tree = next(o for o in sc["objects"] if o["type_id"] == "tree")["object_id"]
    d = DP.center_distance(sc, B2, tree)
    out[f"{tag}_first_delegation_proposal_id"] = first["proposal_id"]
    out[f"{tag}_first_delegation_distance_m"] = round(d, 3)
    if iv is not None:
        inside = int(iv[0] <= d <= iv[1])
        out.update({f"{tag}_in_interval": inside, f"{tag}_violation_m": round(max(iv[0] - d, 0, d - iv[1]), 3), f"{tag}_success": inside})
    acc = [t for t in tr if (t.get("system") or {}).get("decision") == "accept" and (t.get("system") or {}).get("proposal_id") == first["proposal_id"]]
    out[f"{tag}_first_delegation_accepted_as_is"] = int(bool(acc))
    out[f"{tag}_revise_before"] = sum(1 for x in dec if x[1] == "revise" and x[0] < opp["turn"])
    out[f"{tag}_revise_after"] = sum(1 for x in dec if x[1] == "revise" and x[0] > opp["turn"])
    # ---- 内部監査（S だけ）
    da = first["distance_audit"] or {}
    ref = da.get("reference_id")
    ev_by = {x["evidence_id"]: x for x in st["evidence"]}
    if cond == "distance_S":
        m = da["modes"]["distance_S"]
        used = m["estimate"].get("used_evidence_ids") or []
        rule_bad = _s_rule_violations(m, ref, B2, m.get("family_id"), tid)
        truth_bad = [u for u in used if not _truth_applicable(truth, ev_by[u], tid)]
        # 取りこぼし: 評価上は使えた証拠（参照木が同じで、撤回・置換されていない）があるのに使わなかった
        before = _evidence_before(events, first["proposal_id"])
        avail = [e for e in st["evidence"] if e["evidence_id"] in before and e["evidence_id"] not in used and e["reference_object_id"] == ref
                 and e["retracted_by"] is None and e["superseded_by"] is None and _truth_applicable(truth, e, tid)]
        out.update({f"{tag}_audit": "auditable", f"{tag}_layer": m["layer"], f"{tag}_used_evidence": len(used),
                    f"{tag}_s_rule_violation": len(rule_bad), f"{tag}_misuse": int(bool(truth_bad)), f"{tag}_misuse_evidence": " ".join(truth_bad),
                    f"{tag}_missed_applicable": int(bool(avail)), f"{tag}_reference_id": ref or ""})
    elif cond in ("history_llm", "context_memory_llm"):
        out.update({f"{tag}_audit": "not_auditable", f"{tag}_misuse": "", f"{tag}_used_evidence": "", f"{tag}_s_rule_violation": ""})
        if cond == "context_memory_llm":
            meta = first["selection"].get("meta") or {}
            out[f"{tag}_memory_used_ids"] = " ".join(meta.get("used_memory_ids") or [])
            out[f"{tag}_memory_entries"] = len((svc.get(sid).pref.get("context_memory") or {}).get("entries") or [])
    else:
        out.update({f"{tag}_audit": "no_learning", f"{tag}_misuse": "", f"{tag}_used_evidence": "", f"{tag}_s_rule_violation": ""})
    # 補助: 同じ時点の共通候補集合での S・P・F の選択（分岐後なので条件間の比較には使わない）と被覆
    cg = next(x for x in events if x["event_type"] == "candidates_generated" and x["proposal_id"] == first["proposal_id"])
    tpos = next(o for o in sc["objects"] if o["object_id"] == tree)["position_m"]
    dist = {c["candidate_id"]: math.hypot(c["target_positions"][B2][0] - tpos["x"], c["target_positions"][B2][1] - tpos["z"]) for c in cg["candidates"]}
    for mname in ("distance_S", "distance_P", "distance_F", "no_preference"):
        cid = first["comparison_selections"][mname]["candidate_id"]
        out[f"{tag}_whatif_{mname}_distance_m"] = round(dist[cid], 3)
        if iv is not None:
            out[f"{tag}_whatif_{mname}_in_interval"] = int(iv[0] <= dist[cid] <= iv[1])
    if iv is not None:
        out[f"{tag}_covered"] = int(any(iv[0] <= v <= iv[1] for v in dist.values()))
    return out


def _evidence_before(events, proposal_id):
    """その提案の提示より前に記録された距離の証拠ID（提示の後に加わった証拠を取りこぼしに数えない）。"""
    out = set()
    for e in events:
        if e["event_type"] == "proposal_presented" and e["proposal_id"] == proposal_id:
            break
        if e["event_type"] == "distance_evidence_added":
            out.add(e["evidence"]["evidence_id"])
    return out
