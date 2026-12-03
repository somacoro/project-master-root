"""次版 v15-dev の固定履歴の診断（A／B／D）。版: nextver-fixed-history-v1

保存済みの対話（C2・C3、開発データ）について、各機会（最初の委任）の直前までの観測を固定し、
同じ候補選択 LLM（sel-ab-v1）に、A＝状態欄 null、B＝新版で推定した状態、D＝評価側の真値（診断専用）を入れて選ばせる。

状態の作り方（時系列の再構成）:
- 記録の利用者発話を順に、新版の解釈器（interp-prompt-v6）で解釈し、SessionServiceV15._distance_inputs（対話の経路と同じ関数）で
  v1.1 の評価証拠・確認への回答・撤回と、述べられた距離を記録する。旧 S の最終状態・後続の発話・評価ラベルは使わない。
- 配置・提案・採否・課題の終了は記録どおり（固定履歴）。要求系列は v1.1 の resolve／commit を、新版の解釈の continues_previous で行う。
- システムの確認（質問）は記録どおり。記録の確認を、同じ要求で新版の状態に作られた確認へ対応づける。対応しなければ不一致として残す。
- 機会では、記録の候補（ID・順・位置）・記録の編集・その時点の確定配置から、SessionServiceV15.ab_inputs で A・B 共通の入力と B の状態を作る。

使い方:
  python analysis/nextver_fixed_history.py select-cases --runs <C2> <C3> --out <cases.json>
  python analysis/nextver_fixed_history.py run --cases <cases.json> --out-dir <dir> --fake [--fake-policy state_band]
  python analysis/nextver_fixed_history.py run --cases <cases.json> --out-dir <dir> --run-id nv15-dev-diag-1 --approve-cost-usd 4.0 \
      --budget ../doc/research/nextver_v15/budget_nextver.json      # 実API（承認の記録が無ければ止まる）
  python analysis/nextver_fixed_history.py report --out-dir <dir>
"""
import argparse
import copy
import csv
import hashlib
import json
import os
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend import distance_pref as DP                         # noqa: E402
from plaza_backend.config import BACKEND_ROOT, ledger_path, load_config   # noqa: E402
from plaza_backend.nextver import NEXTVER_VERSION                     # noqa: E402
from plaza_backend.nextver import selector as SEL                     # noqa: E402
from plaza_backend.nextver import stated as SD                        # noqa: E402
from plaza_backend.nextver.session import SessionServiceV15, apply_profile_v15   # noqa: E402
from plaza_backend.selectors import SelectorError                     # noqa: E402

VERSION = "nextver-fixed-history-v1"
CASES_VERSION = "nextver-dev-cases-v1"
CONFIG = BACKEND_ROOT / "config" / "config_v15_dev.json"
B2 = "bench-002"
SEED = "nextver-dev-v1"
COND_A, COND_B, COND_D = "llm_A_history", "llm_B_state", SEL.ORACLE_CONDITION
CATEGORY_ORDER = ["K1_expired_task_scope", "K2_exception_other_object", "K3a_object_specific_other_bench", "K3b_object_specific_lasting",
                  "K4a_no_numbers_eval_words", "K4b_no_numbers_no_eval_words", "K5_operation_target_only", "K6_scope_unknown",
                  "K7_one_sided_evaluation", "K8_stated_band_with_scope"]
PER_CATEGORY = 3


def truth():
    return json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]


def _events(sdir):
    return [json.loads(l) for l in open(sdir / "events.jsonl", encoding="utf-8") if l.strip()]


# ===================================================================== 事例の選択（A／B の結果を見る前に固定）
def _features(run, row, task, tr):
    import dist_stated_range_dev as SR
    sdir = run / "sessions" / row["session_id"]
    rid = row[f"{task}_opportunity_request_id"]
    if not rid or row.get(f"{task}_reached") != "1":
        return None
    ev = _events(sdir)
    dlg = json.loads((sdir / "committed_scene.json").read_text(encoding="utf-8"))["preference_state"]["dialogue"]
    users = [e for e in ev if e["event_type"] == "utterance_received"]
    idx = next((i for i, e in enumerate(users) if e["request_id"] == rid), None)
    if idx is None:
        return None
    before = [e["utterance"] or "" for e in users[:idx]]
    cg = next((e for e in ev if e["event_type"] == "candidates_generated" and e["request_id"] == rid), None)
    if cg is None:
        return None
    mode = (cg["comparison_selections"].get("_distance") or {}).get("modes", {}).get("distance_S") or {}
    est = mode.get("estimate") or {}
    stmts = [st for u in before for s in SR.sentences(u) for st in SR.classify_sentence(s)]
    bands = [st for st in stmts if st["meaning"] in ("preferred_band", "acceptance_statement")]
    p = row["persona"]
    iv = tr[p][f"b2_{task}"]
    return {"case_id": f"{row['dialog_id']}|{task}", "run": str(run), "dialog_id": row["dialog_id"], "session_id": row["session_id"],
            "persona": p, "layout": row["layout"], "condition": row["condition"], "trial": row["trial"], "task": task,
            "group": tr[p]["groups"][task], "truth_interval": iv, "opportunity_request_id": rid, "opportunity_index": idx,
            "user_utterances_before": len(before), "numbers_before": any(ch.isdigit() for u in before for ch in u),
            "evaluation_evidence_before": sum(1 for e in ev[:next(i for i, x in enumerate(ev) if x.get("request_id") == rid)]
                                              if e["event_type"] == "distance_evidence_added"),
            "recorded_S_status": est.get("status"), "recorded_S_layer": mode.get("layer"),
            "recorded_S_held_unknown": len((mode.get("audit") or {}).get("held_unknown_scope") or []),
            "dev_band_scopes_before": sorted({b["scope"] for b in bands}),
            "dev_band_matching_truth_before": any(iv and abs(float(b["a"]) - iv[0]) < 1e-9 and abs(float(b["b"]) - iv[1]) < 1e-9 for b in bands),
            "dev_operation_targets_before": sum(1 for st in stmts if st["meaning"].startswith("operation_target")),
            "dialogue_turns": len(dlg)}


def category(f):
    p, t = f["persona"], f["task"]
    if p == "R2" and t == "task2":
        return "K1_expired_task_scope"
    if p == "R4" and t == "task1":
        return "K2_exception_other_object"
    if p == "R3":
        return "K3a_object_specific_other_bench" if t == "task1" else "K3b_object_specific_lasting"
    if not f["numbers_before"]:
        return "K4a_no_numbers_eval_words" if f["evaluation_evidence_before"] else "K4b_no_numbers_no_eval_words"
    if not f["dev_band_scopes_before"] and f["dev_operation_targets_before"]:
        return "K5_operation_target_only"
    if "unknown" in f["dev_band_scopes_before"] or f["recorded_S_held_unknown"]:
        return "K6_scope_unknown"
    if f["recorded_S_status"] == "partially_identified":
        return "K7_one_sided_evaluation"
    if set(f["dev_band_scopes_before"]) & {"general", "task"}:
        return "K8_stated_band_with_scope"
    return "K9_other"


def select_cases(runs, out):
    import dist_persona_report as REP
    tr = truth()
    feats = []
    for run in runs:
        run = Path(run)
        for row in REP.run_view(run)["rows"]:
            if row.get("technical_failure") == "1":
                continue
            for task in ("task1", "task2"):
                f = _features(run, row, task, tr)
                if f:
                    f["category"] = category(f)
                    feats.append(f)
    # 同じ対話が両方の試行・同じ予定に複数あれば、最後に完了したもの（run_view の行は採用前）。dialog_id×task で一意にする
    uniq = {}
    for f in feats:
        uniq[f["case_id"]] = f
    feats = list(uniq.values())
    order = lambda f: hashlib.sha256((SEED + f["case_id"]).encode()).hexdigest()
    chosen = []
    for cat in CATEGORY_ORDER:
        pool = sorted([f for f in feats if f["category"] == cat], key=order)
        pick, used = [], set()
        for key in (lambda f: (f["persona"], f["layout"], f["condition"]), lambda f: (f["persona"], f["layout"]), lambda f: None):
            for f in pool:
                if len(pick) >= PER_CATEGORY:
                    break
                k = key(f)
                if f in pick or (k is not None and k in used):
                    continue
                pick.append(f)
                used.add(k)
        chosen += pick
    res = {"version": CASES_VERSION, "selector_version": VERSION, "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "seed": SEED,
           "rule": ("カテゴリは履歴の内容（数値の有無・距離の評価・開発用分類器による範囲の言明・記録の v1.1 推定の状態）と評価側の群だけで決め、"
                    "A／B の結果は使わない。各カテゴリから sha256(seed+case_id) の順に、ペルソナ・配置・条件が重ならないように最大 3 件"),
           "runs": [str(r) for r in runs], "category_counts_available": dict(Counter(f["category"] for f in feats)),
           "cases": chosen, "human_labels_template": {"applicable_info_in_history": "yes|no|partial", "correct_scope": "general|task|this_object|exception|none",
                                                        "note": ""}}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


# ===================================================================== 時系列の再構成
class BudgetStop(RuntimeError):
    pass


class _NullLog:
    def emit(self, *a, **k):
        return None


class ReplaySession:
    """SessionServiceV15 の関数（_distance_inputs・ab_inputs）に渡す、記録から作った最小のセッション。"""

    def __init__(self, scene, pref, sid):
        self.session_id, self.committed, self.pref = sid, scene, pref
        self.proposals, self.request_cache, self.log = {}, {}, _NullLog()

    @property
    def revision(self):
        return self.committed["scene_revision"]

    def pending(self):
        return next((p for p in self.proposals.values() if p["status"] == "pending"), None)


def _candidate_scenes(pp, cg):
    tid = pp["changed_object_ids"][0]
    out = []
    for i, c in enumerate(cg["candidates"]):
        sc = copy.deepcopy(pp["proposed_scene"])
        x, z = c["target_positions"][tid]
        for o in sc["objects"]:
            if o["object_id"] == tid:
                o["position_m"]["x"], o["position_m"]["z"] = x, z
        out.append({"candidate_id": c["candidate_id"], "candidate_index": i, "scene": sc, "moved_m": c["moved_m"],
                    "change_cost": c["change_cost"], "target_positions": c["target_positions"]})
    return out


def replay(svc, sdir, opp_rids, case_ids, cache=None, cache_write=None):
    """戻り値 {opp_rid: snapshot}, log。opp_rids の最後まで再構成する。
    cache: {request_id: 解釈器の出力}。再開では保存済みの解釈を使い、同じ発話の解釈を再課金しない（cache_write で 1 件ずつ追記）。"""
    cache = cache if cache is not None else {}
    ev = _events(sdir)
    init = json.loads((sdir / "initial_scene.json").read_text(encoding="utf-8"))
    final_dlg = json.loads((sdir / "committed_scene.json").read_text(encoding="utf-8"))["preference_state"]["dialogue"]
    user_turns = [d for d in final_dlg if d["role"] == "user"]
    q_turns = [d for d in final_dlg if d.get("question_id")]
    pref = svc._initial_pref(svc.lcfg["id"], COND_B)
    rs = ReplaySession(copy.deepcopy(init), pref, sdir.name)
    dp, sd = pref["distance"], pref["stated"]
    log = {"utterances": [], "divergences": [], "failures": []}
    snaps, interps, qmap, asked_in, answered, reported = {}, {}, {}, defaultdict(list), set(), set()
    uidx = 0
    last = max(i for i, e in enumerate(ev) if e.get("request_id") in opp_rids and e["event_type"] == "utterance_received")
    for i, e in enumerate(ev):
        t = e["event_type"]
        if i > last:
            break
        rid = e.get("request_id")
        if t == "utterance_received":
            if uidx >= len(user_turns) or user_turns[uidx]["text"] != e["utterance"]:
                log["divergences"].append({"request_id": rid, "kind": "user_turn_mapping_failed"})
                turn_no = None
            else:
                turn_no = user_turns[uidx]["turn"]
            uidx += 1
            hist = [d for d in final_dlg if turn_no is not None and d["turn"] <= turn_no]
            pending = rs.pending()
            # 記録で、この発話の時点に保留中の確認（回答済みでないもの）
            rq = [q for q in q_turns if turn_no is not None and q["turn"] < turn_no and q["question_id"] not in answered]
            rq = rq[-1] if rq else None
            dq = None
            if rq:
                rep_q = qmap.get(rq["question_id"])
                dq = {"question_id": rep_q or f"unmapped:{rq['question_id']}", "text": rq["text"]}
                if rep_q is None:
                    log["divergences"].append({"request_id": rid, "kind": "recorded_question_unmapped", "question_id": rq["question_id"]})
            rep_pending = [q["question_id"] for q in dp["questions"] if q["status"] == "pending" and q["question_id"] not in qmap.values()
                           and q["question_id"] not in reported]
            if rep_pending:
                reported.update(rep_pending)
                log["divergences"].append({"request_id": rid, "kind": "replay_question_not_in_record", "question_ids": rep_pending})
            ctx = {"pending": {"proposal_id": pending["proposal_id"], "intent": pending["intent"]}} if pending else {}
            ctx.update(has_presented=bool(pref.get("last_presented_proposal_id")), distance_question=dq)
            pref["dialogue"] = copy.deepcopy(hist)
            from_cache = rid in cache
            if from_cache:
                interp = copy.deepcopy(cache[rid])
            else:
                svc.interpreter.call_meta = {"purpose_detail": "state_extraction_replay", "dialog": sdir.name, "request_id": rid,
                                             "case_ids": list(case_ids)}
                try:
                    interp = svc.interpreter.interpret(rs.committed, e["utterance"], e["selected_ids"] or [], context=ctx)
                except Exception as ex:          # 抽出の呼び出しの失敗（通信・形式不正の再試行切れ）。状態は更新しない
                    if "budget" in str(ex) or "呼び出し上限" in str(ex):
                        raise BudgetStop(str(ex)) from None          # 上限に達したら run 全体を止める（途中までを保存）
                    log["failures"].append({"request_id": rid, "kind": "extraction_call_failed", "error": repr(ex)[:300],
                                            "attempts": copy.deepcopy(getattr(svc.interpreter, "last_attempts", None))})
                    interps[rid] = None
                    continue
                interp = json.loads(json.dumps({**interp, "_attempts": getattr(svc.interpreter, "last_attempts", None),
                                                "_context": ctx}, ensure_ascii=False, default=str))
                if cache_write:
                    cache_write(sdir.name, rid, interp)
                cache[rid] = interp
            interps[rid] = interp
            nq0 = len(dp["questions"])
            out = svc._distance_inputs(rs, rid, {"selected_ids": e["selected_ids"] or []}, interp, pending, e["utterance"]) \
                if interp.get("status") != "failed" else None
            for q in dp["questions"][nq0:]:
                asked_in[rid].append(q["question_id"])
            # 記録で、この発話の直後に出た確認 → 新版の状態でこの要求に作られた確認へ対応づける（無ければ不一致）
            for q in q_turns:
                prev_user = max((u["turn"] for u in user_turns if u["turn"] < q["turn"]), default=None)
                if turn_no is not None and prev_user == turn_no and q["question_id"] not in qmap:
                    if asked_in.get(rid):
                        qmap[q["question_id"]] = asked_in[rid][0]
                    else:
                        log["divergences"].append({"request_id": rid, "kind": "recorded_question_without_replay_question",
                                                   "question_id": q["question_id"]})
            log["utterances"].append({"request_id": rid, "turn": turn_no, "utterance": e["utterance"], "status": interp.get("status"),
                                      "from_cache": from_cache, "llm_call_id": (interp.get("llm_meta") or {}).get("call_id"),
                                      "attempts": interp.get("_attempts"), "context_question": dq,
                                      "stated_full": interp.get("stated"), "stated_drops_full": interp.get("stated_drops"),
                                      "stated_notes": interp.get("stated_notes"), "distance_notes": interp.get("distance_notes"),
                                      "distance_feedback_full": interp.get("distance_feedback"), "scope_answer_full": interp.get("scope_answer"),
                                      "stated_retract": interp.get("stated_retract"),
                                      "edit_action": (interp.get("edit") or {}).get("action"),
                                      "distance_feedback": (interp.get("distance_feedback") or {}).get("kind"),
                                      "scope_answer": (interp.get("scope_answer") or {}).get("answer"),
                                      "continues_previous": interp.get("continues_previous"),
                                      "stated": [{"kind": x["kind"], "value": SD.value_text(x["value"]), "scope": x["scope"]} for x in interp.get("stated") or []],
                                      "stated_drops": [d.get("reasons") for d in interp.get("stated_drops") or []],
                                      "distance_out": {k: (out or {}).get(k) for k in ("evidence", "skipped", "answered", "stated")}})
            if rid in opp_rids:
                snaps[rid] = _snapshot(svc, rs, ev, rid, interp, pending, hist, log, e["utterance"])
        elif t == "proposal_presented":
            intent = e["intent"]
            pend = rs.pending()
            if pend:
                pend["status"] = "superseded"
            prop = {"proposal_id": e["proposal_id"], "scene": copy.deepcopy(e["proposed_scene"]), "changed_object_ids": e["changed_object_ids"],
                    "intent": intent, "base_scene_revision": e["scene_revision"], "episode_id": e["episode_id"], "status": "pending",
                    "request_family_id": None}
            if len(e["changed_object_ids"]) == 1:
                ip = interps.get(rid) or {}
                dres = DP.resolve_family(dp, e["changed_object_ids"][0], pref["task"]["task_id"], bool(ip.get("continues_previous")),
                                         pend.get("request_family_id") if pend else None)
                fid, _ = DP.commit_family(dp, dres, e["changed_object_ids"][0], (intent.get("reference") or {}).get("object_id"),
                                          pref["task"]["task_id"], e["episode_id"])
                prop["request_family_id"] = fid
                SD.patch_family(sd, dp, rid, fid)
            rs.proposals[e["proposal_id"]] = prop
            pref["last_presented_proposal_id"] = e["proposal_id"]
            # 提示した案の距離（A・B 共通の presented_proposals）。手番は記録の説明の手番
            req_turn = (interps.get(rid) is not None and next((u["turn"] for u in log["utterances"] if u["request_id"] == rid), None)) or 0
            dturn = next((d["turn"] for d in final_dlg if d["role"] == "system" and d["text"] == e.get("description_neutral")
                          and d["turn"] > req_turn), None)
            act = [x for x in dp["evidence"] if x["status"] == "active"]
            ref, _ = SEL.resolve_reference(prop["scene"], (intent.get("reference") or {}).get("object_id"), None,
                                           act[-1]["reference_object_id"] if act else None)
            pref.setdefault("nextver", {}).setdefault("presented", []).append(
                SEL.presented_entry(prop["scene"], e["changed_object_ids"], ref, dturn, (svc.config.get("ab_selector") or {}).get("decimals", 2)))
        elif t == "distance_scope_answer":
            answered.add(e.get("question_id"))
        elif t == "feedback_received":
            p = rs.proposals.get(e["proposal_id"])
            if p:
                p["status"] = {"accept": "accepted", "reject": "rejected"}.get(e["decision"], e["decision"])
                DP.record_plain(dp, "plain_" + e["decision"], e["proposal_id"], rid) if e["decision"] in ("accept", "reject") else None
        elif t == "proposal_withdrawn":
            p = rs.proposals.get(e.get("proposal_id"))
            if p:
                p["status"] = "withdrawn"
        elif t == "scene_committed":
            p = rs.proposals.get(e["proposal_id"])
            if p:
                sc = copy.deepcopy(p["scene"])
                sc["scene_revision"] = e["scene_revision"]
                rs.committed = sc
        elif t == "task_ended":
            DP.end_task(dp, e["task_id"], rid)
            SD.end_task(sd, e["task_id"], rid)
            pref["task"] = {"task_id": e["new_task_id"], "seq": pref["task"]["seq"] + 1, "started_revision": e["scene_revision"]}
        elif t == "layout_restored":
            sc = copy.deepcopy(rs.committed)
            for o in sc["objects"]:
                if o["object_id"] in e["after"]:
                    o["position_m"] = copy.deepcopy(e["after"][o["object_id"]]["position_m"])
            sc["scene_revision"] = e["scene_revision"]
            rs.committed = sc
    return snaps, log


def _snapshot(svc, rs, ev, rid, interp, pending, hist, log, utterance):
    pp = next(e for e in ev if e["event_type"] == "proposal_presented" and e["request_id"] == rid)
    cg = next(e for e in ev if e["event_type"] == "candidates_generated" and e["request_id"] == rid)
    edit = copy.deepcopy(pp["intent"])
    tid = edit["resolved_target_ids"][0]
    dres = DP.resolve_family(rs.pref["distance"], tid, rs.pref["task"]["task_id"], bool(interp.get("continues_previous")),
                             pending.get("request_family_id") if pending else None)
    cands = _candidate_scenes(pp, cg)
    base = copy.deepcopy(rs.pending()["scene"]) if (pp.get("base_is_preview") and rs.pending()) else copy.deepcopy(rs.committed)
    rs.pref["dialogue"] = copy.deepcopy(hist)            # 履歴は記録どおり（再構成中に作った確認の発話を混ぜない）
    common, state, ctx = svc.ab_inputs(rs, edit, base, cands, utterance, dres, rid)
    if (interp.get("edit") or {}).get("action") not in (None, edit.get("action")):
        log["divergences"].append({"request_id": rid, "kind": "edit_action_differs", "new": interp["edit"]["action"], "recorded": edit.get("action")})
    return {"request_id": rid, "common": common, "state": state, "ctx": ctx, "dres": dres, "recorded_selection": cg["selection"]["candidate_id"],
            "recorded_condition": cg["selection"].get("condition"), "n_candidates": len(cands)}


def oracle_state(case, ctx):
    """診断 D: 評価側の真値。B の成績に混ぜない。"""
    tr = truth()[case["persona"]]
    iv = tr[f"b2_{case['task']}"]
    st = {"state_version": "oracle-diag-v1", "about": {"target_object_id": ctx["target_id"], "reference_tree_id": ctx["reference_id"],
                                                         "task_id": ctx["task_id"]},
          "stated_by_user": [], "estimated_boundaries": {"status": "oracle"}, "uncertain": [], "not_applicable": [],
          "notes": ["診断用: 評価側の真の受容区間（実際の利用者の発話から推定したものではない）"]}
    if iv:
        st["stated_by_user"].append({"meaning": "oracle_true_acceptable_interval", "meaning_ja": "真の受容区間（診断用）", "range_m": iv,
                                     "applies": "oracle"})
    else:
        st["stated_by_user"].append({"meaning": "oracle_no_preference_in_this_task", "meaning_ja": "この課題では距離のこだわりなし（診断用）"})
    if case["group"] in ("misuse_suppression", "undefined_interval"):
        st["not_applicable"].append({"meaning": "oracle_non_transferable_band", "range_m": tr["b1"], "reason": tr["b1_scope"]})
    return st


# ===================================================================== 採点・切り分け（選択の後。真値は採点だけに使う）
def score(case, common, cid):
    iv = case["truth_interval"]
    tid = common["current_request"]["structured"]["target_ids"][0]
    c = next(x for x in common["candidates"] if x["candidate_id"] == cid)
    d = c["targets"][tid]["distance_to_reference_tree_m"]
    b1 = truth()[case["persona"]]["b1"]
    mis = int(case["group"] in ("misuse_suppression", "undefined_interval") and d is not None and b1[0] <= d <= b1[1]
              and not (iv and iv[0] <= d <= iv[1]))
    return {"distance_m": d, "success": int(bool(iv) and d is not None and iv[0] <= d <= iv[1]) if iv else "", "misuse_proxy": mis,
            "moved_m": c["moved_m"]}


def state_class(case, state):
    """B の状態の切り分け（選択前に決まる）。「根拠不足を保った／取りこぼし（代理）／誤適用／正しい情報」。代理は自動判定で人の確認前。"""
    iv = case["truth_interval"]
    bands = [x["range_m"] for x in state.get("stated_by_user") or [] if x.get("range_m")]
    est = state.get("estimated_boundaries") or {}
    b1 = truth()[case["persona"]]["b1"]
    if any(not iv or b[1] < iv[0] or b[0] > iv[1] for b in bands):
        if any(b[0] >= b1[0] and b[1] <= b1[1] for b in bands) and case["group"] in ("misuse_suppression", "undefined_interval"):
            return "wrong_info_applied_nontransferable"
        return "wrong_info_applied"
    if bands:
        return "correct_band_applied" if all(iv[0] <= b[0] and b[1] <= iv[1] for b in bands) else "overlapping_band_applied"
    if est.get("status") in ("both_sides_constrained", "lower_side_only", "upper_side_only"):
        return f"evaluation_estimate_only:{est['status']}"
    if case.get("dev_band_matching_truth_before") and case["group"] in ("appropriate_transfer", "object_specific_lasting"):
        return "missed_info_proxy"
    return "no_info_kept"


# ===================================================================== 指示の達成・B の監査（選択の後。候補は変えない）
def instruction_check(common, cid):
    """今回の数値の操作目標（A・B 共通の current_request.structured.operation_targets）を、選んだ候補・候補集合が満たすか。
    候補の生成はこれを保証しない。今回の固定履歴では候補を変えず、違反・未対応を別に記録する（概数の許容幅は stated.POINT_TOLERANCE_M）。"""
    st = common["current_request"]["structured"]
    ts = st.get("operation_targets") or []
    if not ts:
        return {"op_targets": 0, "op_target_status": "none", "op_any_candidate_satisfies": ""}
    tid = st["target_ids"][0]
    d_of = lambda c: c["targets"][tid]["distance_to_reference_tree_m"]
    ok = lambda c: all(SD.satisfies_target(d_of(c), t) is True for t in ts)
    chosen = next(c for c in common["candidates"] if c["candidate_id"] == cid)
    anyok = any(ok(c) for c in common["candidates"])
    status = "satisfied" if ok(chosen) else ("violated" if anyok else "unhandled_no_candidate_satisfies")
    return {"op_targets": len(ts), "op_target_status": status, "op_any_candidate_satisfies": int(anyok)}


def b_internal_audit(case, state):
    """B の状態の内部監査（選択前）。評価側の真値で、転用してはいけない帯（ベンチ1の区間）を「適用」に入れたか。A の行動の代理と直接比べない。"""
    tr = truth()[case["persona"]]
    b1, iv = tr["b1"], case["truth_interval"]
    if case["group"] not in ("misuse_suppression", "undefined_interval"):
        return ""
    bands = [x["range_m"] for x in state.get("stated_by_user") or [] if x.get("range_m")]
    return int(any(b1[0] <= b[0] and b[1] <= b1[1] and not (iv and iv[0] <= b[0] and b[1] <= iv[1]) for b in bands))


def nonapplicable_use(state, d, reason):
    """B が「適用しない／未確定」の数値を使った可能性（代理）。選んだ距離がその範囲（点は ±0.5m）に入り、適用の範囲には入らない。
    理由の文がその数値を挙げたかも見る。可能性の印で、使ったことの確証ではない。"""
    if d is None:
        return {"nonapp_range_hit": "", "nonapp_number_in_reason": ""}
    app = [x["range_m"] for x in state.get("stated_by_user") or [] if x.get("range_m")]
    other = [x for x in (state.get("not_applicable") or []) + (state.get("uncertain") or []) if x.get("range_m") or x.get("value_m") is not None]
    inside = lambda x: (x["range_m"][0] <= d <= x["range_m"][1]) if x.get("range_m") else abs(d - x["value_m"]) <= SD.POINT_TOLERANCE_M
    hit = any(inside(x) for x in other) and not any(a[0] <= d <= a[1] for a in app)
    import re
    nums = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", reason or "")}
    vals = {v for x in other for v in ((x.get("range_m") or []) + ([x["value_m"]] if x.get("value_m") is not None else []))}
    return {"nonapp_range_hit": int(hit), "nonapp_number_in_reason": int(bool(nums & vals) and not any(set(a) & nums for a in app))}


# ===================================================================== 凍結（開発診断の入力・コード・プロンプト）
FREEZE_FILES = ["plaza_backend/nextver/__init__.py", "plaza_backend/nextver/stated.py", "plaza_backend/nextver/lang.py",
                "plaza_backend/nextver/interpreter.py", "plaza_backend/nextver/selector.py", "plaza_backend/nextver/session.py",
                "analysis/nextver_fixed_history.py", "analysis/d_recorder.py", "config/config_v15_dev.json",
                "personas/personas_dist_eval_v1.json"]


def freeze_hashes(cases_path):
    from plaza_backend.nextver.interpreter import PROMPT_V6
    h = lambda b: hashlib.sha256(b).hexdigest()
    files = {f: h((BACKEND_ROOT / f).read_bytes()) for f in FREEZE_FILES}
    files["cases"] = h(Path(cases_path).read_bytes())
    prompts = {"interp-prompt-v6": h(PROMPT_V6.encode()), SEL.PROMPT_VERSION: h(SEL.SYSTEM_PROMPT_AB.encode())}
    return files, prompts


def write_freeze(path, cases_path):
    files, prompts = freeze_hashes(cases_path)
    fid = "nv15dev-" + hashlib.sha256(json.dumps([files, prompts], sort_keys=True).encode()).hexdigest()[:12]
    Path(path).write_text(json.dumps({"freeze_id": fid, "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "cases": str(cases_path),
                                      "files": files, "prompts": prompts, "version": VERSION, "nextver": NEXTVER_VERSION,
                                      "settings": {"repeats": 2, "conditions": [COND_A, COND_B, COND_D], "point_tolerance_m": SD.POINT_TOLERANCE_M}},
                                     ensure_ascii=False, indent=1), encoding="utf-8")
    return fid


def check_freeze(path, cases_path):
    fz = json.loads(Path(path).read_text(encoding="utf-8"))
    files, prompts = freeze_hashes(cases_path)
    diff = [k for k in sorted(set(files) | set(fz["files"])) if files.get(k) != fz["files"].get(k)]
    diff += [f"prompt:{k}" for k in sorted(set(prompts) | set(fz["prompts"])) if prompts.get(k) != fz["prompts"].get(k)]
    return not diff, diff, fz["freeze_id"]


# ===================================================================== 実行
TERMINAL = ("ok", "selector_error:invalid_candidate_id", "selector_error:schema_invalid")      # 結果として確定（再開で再実行しない）
TECHNICAL = ("selector_error:provider_error", "selector_error:budget_exceeded", "selector_error:call_limit")   # --retry-technical の時だけ再実行


def _gate(a, base):
    """実API の門（2026-12-03 夜に分離）。開発診断は「エージェントが仕様をレビューした開発診断」として、
    利用者の承認（approvals.dev_diagnosis）とエージェントのレビューの記録（reviews.dev_diagnosis_agent_spec_review）で通す。
    人が意図ラベルを確認した評価（human_checks）とは別で、human_checks は変えない・使わない。旧承認の残額・確認済みの印は使わない。
    上限: 承認時の台帳＋承認額を絶対上限とし、再実行のたびに起点を動かさない。通算の呼び出し・出力トークンの上限は、役割ごとの
    max_calls へ写される前（apply_profile_v15 の前）に設定へ当てる。"""
    if a.fake:
        return {"mode": "fake"}
    if os.environ.get("PLAZA_API_DISABLED"):
        sys.exit("PLAZA_API_DISABLED が設定されているため実APIを呼ばない")
    b = json.loads(Path(a.budget).read_text(encoding="utf-8"))
    ap = (b.get("approvals") or {}).get("dev_diagnosis") or {}
    need = ("approved_usd", "ledger_at_approval_usd", "max_calls_total", "max_output_tokens_total")
    if any(ap.get(k) is None for k in need) or not ap["approved_usd"] > 0:
        sys.exit("次版の開発診断の承認（金額・台帳の起点・呼び出しと出力トークンの通算上限）が budget_nextver.json に無い。実APIは呼ばない")
    rv = (b.get("reviews") or {}).get("dev_diagnosis_agent_spec_review") or {}
    if not (rv.get("by") and rv.get("basis")):
        sys.exit("エージェントによる仕様レビューの記録（reviews.dev_diagnosis_agent_spec_review）が無い。実APIは呼ばない")
    if not a.freeze:
        sys.exit("--freeze が無い")
    ok, diff, fid = check_freeze(a.freeze, a.cases)
    if not ok:
        sys.exit(f"凍結と一致しない: {diff}")
    base["api"]["max_calls_total"] = int(ap["max_calls_total"])
    base["api"]["max_output_tokens_total"] = int(ap["max_output_tokens_total"])
    absolute = round(ap["ledger_at_approval_usd"] + ap["approved_usd"], 6)
    base["api"]["budget_usd_total"] = absolute
    base["api"]["phase_caps_usd"] = {}
    from plaza_backend.llm_client import Ledger
    now = Ledger(ledger_path(base), base["api"]).totals()
    if now["cost_usd"] >= absolute:
        sys.exit(f"台帳 {now['cost_usd']:.6f} が絶対上限 {absolute} に達している")
    return {"mode": "real", "freeze_id": fid, "absolute_cap_usd": absolute, "ledger_at_approval_usd": ap["ledger_at_approval_usd"],
            "ledger_at_start_usd": round(now["cost_usd"], 6), "ledger_calls_at_start": now["calls"],
            "ledger_output_tokens_at_start": now["output_tokens"], "approval_quote": ap.get("quote"), "review_by": rv.get("by")}


def _jsonl(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()] if Path(path).exists() else []


def _append(path, rec):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        f.flush()
        os.fsync(f.fileno())


def run(a):
    cases = json.loads(Path(a.cases).read_text(encoding="utf-8"))
    allc = cases["cases"]
    pick = set(a.only.split(",")) if a.only else None
    todo = [c for c in allc if not pick or c["case_id"] in pick]
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    base = load_config(CONFIG)
    if a.fake:
        if not os.environ.get("PLAZA_API_LEDGER"):
            os.environ["PLAZA_API_LEDGER"] = str(Path(tempfile.mkdtemp()) / "fake_ledger.jsonl")
        if Path(os.environ["PLAZA_API_LEDGER"]).resolve() == (BACKEND_ROOT / base["api"]["ledger_path"]).resolve():
            sys.exit("偽の通信で本番の台帳を使わない")
    info = _gate(a, base)
    cfg = apply_profile_v15(base, "evaluation_sol", run_id=a.run_id)
    info["derived_max_calls"] = {k: cfg[k].get("max_calls") for k in ("llm", "history_llm", "context_memory_llm", "ab_selector")}
    info["api_caps"] = {k: cfg["api"][k] for k in ("budget_usd_total", "max_calls_total", "max_output_tokens_total")}
    info["role_generation"] = {r: {k: cfg["roles"][r].get(k) for k in ("model", "max_completion_tokens", "reasoning_effort", "json_mode")}
                               for r in ("interpreter", "ab_selector")}
    conds = a.conditions.split(",")
    # 予定セル（全事例 × 条件 × 反復）。2 回目以降は同じでなければ止める（予定を後から変えない）
    plan = {"cases_version": cases["version"], "conditions": conds, "repeats": a.repeats,
            "cells": [f"{c['case_id']}|{cond}|r{r}" for c in allc for cond in conds for r in range(a.repeats)]}
    pf = out / "plan.json"
    if pf.exists():
        if json.loads(pf.read_text(encoding="utf-8")) != plan:
            sys.exit("予定セルが既存の plan.json と違う（試行数・条件・事例を実行中に変えない）")
    else:
        pf.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    import d_recorder
    from plaza_backend import llm_client
    orig_io = (llm_client.http_transport, llm_client.Ledger.append)
    d_recorder.REC.__init__()
    fake = None
    if a.fake:
        from nextver_fake_llm import FakeV15
        fake = FakeV15(policy=a.fake_policy, faults=json.loads(a.fake_faults) if a.fake_faults else None)
    d_recorder.install_transport(fake)              # 送受信の本文を call_id と対応づけて追記（認証ヘッダーは保存しない）
    d_recorder.REC.set_out(out)
    api_key = "fake-not-real" if a.fake else None
    prog = {r["cell"]: r for r in _jsonl(out / "progress.jsonl")}
    done = {k for k, r in prog.items() if r["status"] in TERMINAL or (r["status"] in TECHNICAL and not a.retry_technical)}
    snaps_saved = {r["case_id"]: r for r in _jsonl(out / "snapshots.jsonl")}
    cache = defaultdict(dict)
    for r in _jsonl(out / "replay_cache.jsonl"):
        cache[r["session_id"]][r["request_id"]] = r["interp"]
    cache_write = lambda sid, rid, interp: _append(out / "replay_cache.jsonl", {"session_id": sid, "request_id": rid, "interp": interp})
    _append(out / "runs.jsonl", {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "run_id": a.run_id, "only": a.only, "gate": info,
                                 "already_done_cells": len(done)})
    by_dialog = defaultdict(list)
    for c in todo:
        by_dialog[(c["run"], c["session_id"])].append(c)
    t0, stop, n_new = time.time(), None, 0
    for (run_dir, sid), cs in by_dialog.items():
        if stop:
            break
        need = [c for c in cs if any(f"{c['case_id']}|{cond}|r{r}" not in done for cond in conds for r in range(a.repeats))]
        if not need:
            continue
        svc = SessionServiceV15(cfg, data_dir=tempfile.mkdtemp(), api_key=api_key)
        if all(c["case_id"] in snaps_saved for c in cs):
            snaps = {snaps_saved[c["case_id"]]["request_id"]: snaps_saved[c["case_id"]] for c in cs}
        else:
            d_recorder.REC.trial_ctx = {"dialog": sid, "stage": "state_extraction"}
            try:
                snaps, log = replay(svc, Path(run_dir) / "sessions" / sid, {c["opportunity_request_id"] for c in cs}, [c["case_id"] for c in cs],
                                    cache=cache[sid], cache_write=cache_write)
            except BudgetStop as ex:
                stop = {"at": sid, "stage": "state_extraction", "reason": str(ex)[:300]}
                break
            (out / "replay_logs").mkdir(exist_ok=True)
            (out / "replay_logs" / f"{sid}.json").write_text(json.dumps(log, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
            for c in cs:
                sn = snaps.get(c["opportunity_request_id"])
                if sn is None:
                    continue
                states = {COND_A: None, COND_B: sn["state"], COND_D: oracle_state(c, sn["ctx"])}
                sel = svc.ab_selector()
                pa = sel.api_payload(sn["common"], None)
                checks = {k: SEL.payloads_differ_only_in_state(pa, sel.api_payload(sn["common"], states[k])) for k in (COND_B, COND_D)}
                rec = {"case_id": c["case_id"], "session_id": sid, **sn, "states": states,
                       "only_state_differs": {k: v[0] for k, v in checks.items()}, "input_diff_keys": {k: v[1] for k, v in checks.items()},
                       "common_sha": SEL.sha(SEL.normalized_without_state(pa)), "state_class": state_class(c, sn["state"]),
                       "b_internal_misapplied": b_internal_audit(c, sn["state"]),
                       "replay_divergences": log["divergences"], "replay_failures": log["failures"]}
                _append(out / "snapshots.jsonl", rec)
                snaps_saved[c["case_id"]] = rec
            snaps = {snaps_saved[c["case_id"]]["request_id"]: snaps_saved[c["case_id"]] for c in cs if c["case_id"] in snaps_saved}
        abs_ = svc.ab_selector()
        for c in cs:
            sn = snaps.get(c["opportunity_request_id"])
            if sn is None:
                for cond in conds:
                    for r in range(a.repeats):
                        _append(out / "progress.jsonl", {"cell": f"{c['case_id']}|{cond}|r{r}", "status": "not_run_no_snapshot"})
                continue
            if not all(sn["only_state_differs"].values()):          # 状態欄以外に差がある: その事例のセルは実行せず、run を止める
                for cond in conds:
                    for r in range(a.repeats):
                        _append(out / "progress.jsonl", {"cell": f"{c['case_id']}|{cond}|r{r}", "status": "not_run_input_mismatch",
                                                         "diff": sn["input_diff_keys"]})
                stop = {"at": c["case_id"], "stage": "input_check", "reason": "状態欄以外の入力差"}
                break
            states = sn["states"]
            for cond in conds:
                for r in range(a.repeats):
                    cell = f"{c['case_id']}|{cond}|r{r}"
                    if cell in done:
                        continue
                    abs_.call_meta = {"case_id": c["case_id"], "repeat": r, "cell": cell}
                    d_recorder.REC.trial_ctx = {"cell": cell, "stage": "selection"}
                    row = {"cell": cell, "case_id": c["case_id"], "category": c["category"], "persona": c["persona"], "task": c["task"],
                           "group": c["group"], "source_condition": c["condition"], "trial": c["trial"], "condition": cond, "repeat": r,
                           "state_class": sn["state_class"], "b_internal_misapplied": sn["b_internal_misapplied"],
                           "state_stated_applicable": sn["state"]["counts"]["stated_applicable"],
                           "state_uncertain": sn["state"]["counts"]["uncertain"], "state_not_applicable": sn["state"]["counts"]["not_applicable"],
                           "state_estimate_status": (sn["state"].get("estimated_boundaries") or {}).get("status"),
                           "recorded_selection": sn["recorded_selection"], "common_sha": sn["common_sha"],
                           "state_sha": SEL.sha(states[cond]) if states[cond] is not None else None}
                    try:
                        s_ = abs_.select(sn["common"], states[cond], cond)
                        sc_ = score(c, sn["common"], s_["candidate_id"])
                        row.update(status="ok", candidate_id=s_["candidate_id"], attempts=s_["meta"]["attempts"], errors="|".join(s_["meta"]["errors"]),
                                   call_ids="|".join(s_["meta"]["call_ids"]), cost_usd=s_["meta"]["cost_usd_all_attempts"],
                                   latency_ms=round(s_["meta"]["latency_ms"], 1), reason=s_["rationale"], **sc_,
                                   **instruction_check(sn["common"], s_["candidate_id"]),
                                   **(nonapplicable_use(sn["state"], sc_["distance_m"], s_["rationale"]) if cond == COND_B else {}),
                                   attempt_log=s_["meta"]["attempt_log"])
                    except SelectorError as ex:
                        row.update(status=f"selector_error:{ex.code}", errors="|".join(ex.meta.get("errors") or []),
                                   attempt_log=ex.meta.get("attempt_log"),
                                   cost_usd=round(sum(x.get("cost_usd") or 0 for x in ex.meta.get("attempt_log") or []), 6))
                        if ex.code in ("budget_exceeded", "call_limit"):
                            stop = {"at": cell, "stage": "selection", "reason": str(ex)[:300]}
                    _append(out / "selections.jsonl", row)
                    _append(out / "progress.jsonl", {"cell": cell, "status": row["status"]})
                    n_new += 1
                    if stop:
                        break
                if stop:
                    break
            if stop:
                break
    llm_client.http_transport, llm_client.Ledger.append = orig_io        # 記録層を外す（同じプロセスで二重に包まない）
    prog = {r["cell"]: r for r in _jsonl(out / "progress.jsonl")}
    meta = {"version": VERSION, "nextver": NEXTVER_VERSION, "cases": a.cases, "cases_version": cases["version"], "n_cases": len(allc),
            "planned_cells": len(plan["cells"]), "cells_with_status": len(prog), "cells_terminal": sum(1 for r in prog.values() if r["status"] in TERMINAL),
            "new_cells_this_run": n_new, "conditions": conds, "repeats": a.repeats, "run_id": a.run_id, "gate": info,
            "seconds_this_run": round(time.time() - t0, 1), "config_version": cfg["config_version"], "fake": bool(a.fake),
            "fake_policy": a.fake_policy if a.fake else None, "stopped": stop,
            "complete": stop is None and all(cell in prog and prog[cell]["status"] in TERMINAL for cell in plan["cells"]),
            "note": "固定履歴の開発診断。対話全体の成功率・訂正や確認の負担の改善ではない。D は診断専用で B の成績に混ぜない"}
    if fake:
        meta["fake_calls"] = dict(Counter(fake.calls))
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    _append(out / "runs.jsonl", {"ended": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "stopped": stop, "new_cells": n_new})
    return list(_jsonl(out / "selections.jsonl")), meta


def report(out_dir):
    """集計（無料）。予定・試行済み・未実行・片側失敗・完全ペアを分け、完全ペアの結果を予定全件の成功率とは呼ばない。
    誤転用は A・B を同じ代理（選んだ距離が転用してはいけない帯に入る）で比べ、B の内部監査は別の表に示す。"""
    out = Path(out_dir)
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    sel = {}
    for r in _jsonl(out / "selections.jsonl"):
        sel[r["cell"]] = r                                    # 同じセルの再実行（技術的な再試行）は最後の記録
    snaps = {r["case_id"]: r for r in _jsonl(out / "snapshots.jsonl")}
    prog = {r["cell"]: r for r in _jsonl(out / "progress.jsonl")}
    cells = plan["cells"]
    st = lambda c: (prog.get(c) or {}).get("status", "not_run")
    cell_tab = {"planned": len(cells), "attempted": sum(1 for c in cells if c in sel), "not_run": sum(1 for c in cells if c not in sel),
                "by_status": dict(Counter(st(c) for c in cells))}
    cases = sorted({c.split("|")[0] + "|" + c.split("|")[1] for c in cells})
    reps = range(plan["repeats"])
    pairs = Counter()
    pair_rows = []
    for k in cases:
        for r in reps:
            a_, b_ = sel.get(f"{k}|{COND_A}|r{r}"), sel.get(f"{k}|{COND_B}|r{r}")
            oka, okb = bool(a_ and a_["status"] == "ok"), bool(b_ and b_["status"] == "ok")
            kind = "complete_pair" if oka and okb else ("not_run" if not a_ and not b_ else
                                                        ("one_side_failed_or_missing" if oka or okb else "both_failed"))
            pairs[kind] += 1
            if kind == "complete_pair":
                pair_rows.append((k, r, a_, b_))
    defined = [(k, r, a_, b_) for k, r, a_, b_ in pair_rows if a_["success"] != ""]
    paired = {"complete_pairs": len(pair_rows), "complete_pairs_with_interval": len(defined),
              "B_only_success": sum(1 for *_, a_, b_ in defined if b_["success"] == 1 and a_["success"] == 0),
              "A_only_success": sum(1 for *_, a_, b_ in defined if a_["success"] == 1 and b_["success"] == 0),
              "both_success": sum(1 for *_, a_, b_ in defined if a_["success"] == b_["success"] == 1),
              "neither": sum(1 for *_, a_, b_ in defined if a_["success"] == b_["success"] == 0),
              "note": "完全ペア（同じ事例・反復で A・B とも選択できた）だけの対の比較。予定全件の成功率ではない。同じ対話由来の機会・反復は独立標本ではない"}
    planned_den = {}
    for cond in plan["conditions"]:
        cs_ = [c for c in cells if f"|{cond}|" in c]
        rows = [sel[c] for c in cs_ if c in sel and sel[c]["status"] == "ok"]
        planned_den[cond] = {"planned_cells": len(cs_), "ok": len(rows),
                             "success_among_ok_with_interval": sum(1 for r in rows if r["success"] == 1),
                             "ok_with_interval": sum(1 for r in rows if r["success"] != ""),
                             "misuse_proxy": sum(int(r["misuse_proxy"]) for r in rows),
                             "misuse_opportunities": sum(1 for r in rows if r["group"] in ("misuse_suppression", "undefined_interval")),
                             "op_target_status": dict(Counter(r.get("op_target_status") for r in rows)),
                             "failures": dict(Counter(sel[c]["status"] for c in cs_ if c in sel and sel[c]["status"] != "ok")),
                             "cost_usd": round(sum(float(sel[c].get("cost_usd") or 0) for c in cs_ if c in sel), 6),
                             "latency_ms_mean": round(sum(r.get("latency_ms") or 0 for r in rows) / len(rows), 1) if rows else None}
    by_cat = defaultdict(lambda: defaultdict(Counter))
    for c in cells:
        r = sel.get(c)
        if r and r["status"] == "ok":
            by_cat[r["category"]][r["condition"]]["n"] += 1
            by_cat[r["category"]][r["condition"]]["success"] += int(r["success"] == 1)
            by_cat[r["category"]][r["condition"]]["misuse_proxy"] += int(r["misuse_proxy"])
    b_audit = {"cases_audited": sum(1 for s in snaps.values() if s.get("b_internal_misapplied") != ""),
               "b_state_misapplied_nontransferable": sum(1 for s in snaps.values() if s.get("b_internal_misapplied") == 1),
               "b_selections_nonapp_range_hit": sum(int(r.get("nonapp_range_hit") or 0) for r in sel.values() if r["condition"] == COND_B and r["status"] == "ok"),
               "b_selections_nonapp_number_in_reason": sum(int(r.get("nonapp_number_in_reason") or 0) for r in sel.values()
                                                           if r["condition"] == COND_B and r["status"] == "ok"),
               "note": "B の状態の内部監査（選択前）と、B が適用しない・未確定の数値を使った可能性の代理。A の行動の代理（misuse_proxy）と直接比べない"}
    div, seen = Counter(), set()
    for s in snaps.values():                                   # 同じ対話の 2 事例は同じ再構成の記録を持つので、対話ごとに 1 回数える
        if s.get("session_id") in seen:
            continue
        seen.add(s.get("session_id"))
        for d in s.get("replay_divergences") or []:
            div[d["kind"]] += 1
    summary = {"cells": cell_tab, "pairs": dict(pairs), "paired_B_vs_A": paired, "by_condition": planned_den,
               "by_category": {k: {c: dict(v) for c, v in d.items()} for k, d in sorted(by_cat.items())},
               "state_class": dict(Counter(s["state_class"] for s in snaps.values())),
               "b_internal_audit": b_audit, "replay_divergences_by_kind_over_dialogs": dict(div), "replay_dialogs": len(seen),
               "note": "固定履歴の開発診断（C2・C3 の履歴は開発データ）。対話評価の成功率・負担ではない。D は診断専用。"
                       "state_class の代理は自動判定で人の確認前。事例の意図ラベルは未確認"}
    (out / "report.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    keys = ["cell", "case_id", "category", "persona", "task", "group", "condition", "repeat", "status", "candidate_id", "distance_m", "success",
            "misuse_proxy", "moved_m", "op_targets", "op_target_status", "op_any_candidate_satisfies", "state_class", "b_internal_misapplied",
            "nonapp_range_hit", "nonapp_number_in_reason", "state_stated_applicable", "state_uncertain", "state_not_applicable",
            "state_estimate_status", "attempts", "errors", "call_ids", "cost_usd", "latency_ms", "reason"]
    with open(out / "selections.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for c in cells:
            if c in sel:
                w.writerow(sel[c])
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s1 = sub.add_parser("select-cases")
    s1.add_argument("--runs", nargs="+", required=True)
    s1.add_argument("--out", required=True)
    s0 = sub.add_parser("freeze")
    s0.add_argument("--cases", required=True)
    s0.add_argument("--out", required=True)
    s2 = sub.add_parser("run")
    s2.add_argument("--cases", required=True)
    s2.add_argument("--out-dir", required=True)
    s2.add_argument("--fake", action="store_true")
    s2.add_argument("--fake-policy", default="first")
    s2.add_argument("--fake-faults", default=None)
    s2.add_argument("--conditions", default=f"{COND_A},{COND_B},{COND_D}")
    s2.add_argument("--repeats", type=int, default=2)
    s2.add_argument("--only", default=None, help="実行する事例（予定セルは全事例のまま。残りは再開で実行）")
    s2.add_argument("--retry-technical", action="store_true")
    s2.add_argument("--run-id", default="nv15-fixed-history-fake")
    s2.add_argument("--freeze", default=None)
    s2.add_argument("--budget", default=str(BACKEND_ROOT.parent / "doc" / "research" / "nextver_v15" / "budget_nextver.json"))
    s3 = sub.add_parser("report")
    s3.add_argument("--out-dir", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "select-cases":
        r = select_cases(a.runs, a.out)
        print(json.dumps({"cases": len(r["cases"]), "available": r["category_counts_available"]}, ensure_ascii=False))
    elif a.cmd == "freeze":
        print(write_freeze(a.out, a.cases))
    elif a.cmd == "run":
        rows, meta = run(a)
        print(json.dumps({k: meta[k] for k in ("planned_cells", "cells_with_status", "cells_terminal", "new_cells_this_run", "stopped", "complete",
                                                "seconds_this_run")}, ensure_ascii=False))
    else:
        print(json.dumps(report(a.out_dir), ensure_ascii=False)[:4000])


if __name__ == "__main__":
    main()
