"""支援処理（B）の呼び出し（pw-dev-v29）。consensus_w28/support28.py から analysis/spatial_step2_pw_v29_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。

差: 解釈に interpret29、人物別記録に RecordStore29、採点と選択に live29（stage29・lam29 は呼ぶ側が必ず渡す）。再要求の判定に使う改善機会は carry20["opps29"] で受け取り、選択の記録に残す。
"""
import copy
import time

from ..consensus_w4 import roles as R4
from ..consensus_w13 import env13 as EN13
from ..consensus_w19 import config19 as C19
from ..consensus_w20 import pipeline20 as PL20
from ..consensus_w20 import support20 as SP20
from ..consensus_w24 import SUPPORT24_VERSION
from ..consensus_w26.support26 import SUPPORT26_VERSION
from ..consensus_w28.support28 import SUPPORT28_VERSION
from . import pipeline29 as PL29

SUPPORT29_VERSION = "pw-support-v29"


def _tt_rows(store_view):
    """pipeline の effective_this_turn（人物ごと）から、今回限りの項目の要約を作る。"""
    out = []
    for p, eff in (store_view or {}).items():
        if not isinstance(eff, dict):
            continue
        for part, keys in (("used_in_selection", ("op_goals_usable", "situational_applied")), ("stored_not_used", ("op_goals_unusable", "op_goals_other_proposals", "situational_other_proposals")),
                           ("used_in_selection", ("situational_set_aside", "situational_conflicts"))):
            for k in keys:
                for x in (eff.get(part) or {}).get(k) or []:
                    out.append({"person": p, "used": part == "used_in_selection" and k in ("op_goals_usable", "situational_applied"), "kind": k, "what": x if isinstance(x, str) else str(x)})
    return out


def this_turn_timeline21(rec):
    """巡ごとに、処理の基準案と、その基準案で有効だった今回限りの項目。発話の時点は事象の記録から取る。"""
    stated = []
    for row in (rec.get("event_log") or {}).get("events") or []:
        e = row.get("event") or {}
        v = e.get("valid") or {}
        if v.get("scope") == "this_turn" and e.get("kind") in ("op_goal", "situational_priority", "importance_comparison", "conditional_concession", "concession_request18"):
            t = e.get("target") or {}
            stated.append({"event_id": row.get("event_id"), "utterance_id": row.get("utterance_id"), "person": row.get("person"), "kind": e.get("kind"), "goal_type": e.get("goal_type"),
                           "item": t.get("item") or (e.get("comparison") or {}).get("preferred"), "over": (e.get("comparison") or {}).get("over"), "direction": e.get("direction"),
                           "stated_at_base": v.get("from_proposal") or row.get("base_proposal_id"), "rule": e.get("rule")})
    rounds = [{"round": r["round"], "base": r["base"], "plan_kind": (r.get("round_plan20_row") or {}).get("kind"), "next": r.get("next"), "effective": _tt_rows(r.get("effective_this_turn"))} for r in rec.get("rounds") or []]
    for s in stated:
        s["applicable_rounds"] = [r["round"] for r in rounds if r["base"] == s["stated_at_base"] and int(r["round"][5:]) >= int(str(s["utterance_id"]).split("-")[0][5:])]
        s["expired_from_round"] = next((r["round"] for r in rounds if int(r["round"][5:]) > int(str(s["utterance_id"]).split("-")[0][5:]) and r["base"] != s["stated_at_base"]), None)
    return {"rule": "発話の時点の基準案が処理の基準案である間だけ有効（次の有効案まで。配置のない試行をまたぐ）", "stated": stated, "rounds": rounds}


NO_LAYOUT29 = ("no_valid_candidate", "hard_not_satisfiable_in_set", "hard_unmeasurable")


def kind_of29(reason):
    """配置を出さない理由のうち、この版で足したものは、共通の区分『候補なし』（配置のない試行として続ける）に渡す。元の理由は detail と selection29 に残る。"""
    return "no_valid_proposal" if reason in NO_LAYOUT29 else reason


def make_support29(E, rules, *, cs_name, spec_cs, modes, iprime_version, origin, rules26, rules28, selection_rule, stage29, lam29, n_proc29=1, sink29=None, keep=None, inject=None, provider=None, rules21=None, row_hook=None):
    """E: 公開環境（spec・cfg）。rules: 解釈の規則（KB.INT12）。spec_cs: 候補集合の spec（None＝CS0）。provider: 候補の作り方（既定 EN13.provider13）。"""

    def f(utterances, outs, failures, attempts, attempt_log, k, method, nid, carry=None):
        t0 = time.time()
        com = {"proposal_id": nid, "provenance": {"support": SUPPORT29_VERSION, "support_base28": SUPPORT28_VERSION, "stage29": stage29, "lambda29": lam29, "support_base": SUPPORT26_VERSION, "support_base24": SUPPORT24_VERSION, "pipeline": PL29.PIPELINE29_VERSION, "rules26": dict(rules26), "rules28": dict(rules28), "selection_rule": selection_rule, "modes": list(modes), "spec_cs": "environment" if spec_cs is None else "given", "iprime": iprime_version, "output_origin": origin, "cs": cs_name, "injected": (inject or {}).get(nid)}}
        try:
            plan, base_pid = SP20.round_plan20(attempt_log, k, nid)
        except PL20.PlanMismatch20 as e:
            return dict(com, base_proposal_id=None, kind="state_mismatch", valid=False, has_layout=False, state=None, detail={"plan": str(e)[:300]})
        com["base_proposal_id"] = base_pid
        cfg = dict(E["cfg"], apply_mode=method, max_proposals=None)
        env = EN13.PublicEnv13(E["spec"], cfg, name="E13_base")
        log = {}
        sched = C19.ScheduledEnv19(env, cfg, [(0, cs_name, spec_cs, provider or EN13.provider13(log=log))])
        prov0 = sched.cand_provider()
        seen = {}

        def prov(base_id, next_id, base_state, cx, named_ids=()):
            cands, meta = prov0(base_id, next_id, base_state, cx, named_ids)
            seen[next_id] = {"base_id": base_id, "named_ids": sorted(named_ids or []), "n": len(cands)}
            kind = (inject or {}).get(next_id)
            if kind == "no_candidates":
                return [], dict(meta, injected20="no_candidates", n_before_injection=len(cands))
            if kind == "base_only":
                return [c for c in cands if c["n_edits"] == 0], dict(meta, injected20="base_only", n_before_injection=len(cands))
            if isinstance(kind, dict) and kind.get("keep_variant_prefix"):       # 試験用: 指定の接頭辞の形への切替を含む候補だけを残す（追加した形の適用の機構の確認。自然な選択ではない）
                pre = kind["keep_variant_prefix"]
                kept = [c for c in cands if any(str(o.get("variant") or "").startswith(pre) for o in c["ops"])]
                return kept, dict(meta, injected20=f"keep_variant_prefix:{pre}", n_before_injection=len(cands))
            return cands, meta
        texts = [u for u in utterances if u.get("text")]
        us = [{"utterance_id": u["utterance_id"], "person": u["person"], "round": f"round{u['round']}", "text": u["text"], "base_proposal_id": u.get("about") or "P000"} for u in texts]
        outs2 = {u["utterance_id"]: outs[u["utterance_id"]] for u in texts if u["utterance_id"] in outs}
        fails = {u["utterance_id"]: failures[u["utterance_id"]] for u in texts if u["utterance_id"] in failures}
        missing = [u["utterance_id"] for u in texts if u["utterance_id"] not in outs2 and u["utterance_id"] not in fails]
        for uid in missing:
            fails[uid] = {"kind": "technical_failure", "detail": "missing_output（応答も失敗の記録もない発話を、空の根拠にせず技術失敗として渡す）"}
        gp = [{"proposal_id": p["proposal_id"], "state": p["state"], "base_proposal_id": p.get("base_proposal_id") or "P000"} for p in attempts if p.get("valid")]
        inp = R4.build_support_input4(E["spec"], us, gp, (), cfg, None, None)
        try:
            rec = PL29.run_support29(inp, rules=rules, rules26=rules26, rules28=rules28, selection_rule=selection_rule, stage29=stage29, lam29=lam29, n_proc29=n_proc29, sink29=sink29, raw_outputs=outs2, failures=fails, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=prov, modes=list(modes),
                                     select_rounds={k}, iprime_version=iprime_version, output_origin=origin, ignore_internal_termination=True, round_plan20=plan, strict_base20=True, carry20=copy.deepcopy(carry or {}), rules21=rules21, row_hook=row_hook)
        except (PL29.PlanMismatch20, PL20.PlanMismatch20) as e:
            return dict(com, kind="state_mismatch", valid=False, has_layout=False, state=None, detail={"plan": str(e)[:300]})
        sec = time.time() - t0
        if keep is not None:
            keep.append({"k": k, "method": method, "nid": nid, "sec": round(sec, 3), "cand_sec": round(sum(v.get("elapsed_sec") or 0 for v in log.values()), 3), "n_cands": [v.get("n_valid") for v in log.values()]})
        rr = rec["rounds"][-1]
        sel = rr.get("selection") or {}
        trace = {"plan": plan, "pipeline": rec["version"], "n_rounds": len(rec["rounds"]),
                 "rounds": [{"round": r["round"], "base": r["base"], "next": r.get("next"), "plan_kind": (r.get("round_plan20_row") or {}).get("kind"), "no_layout_attempt": r.get("no_layout_attempt20"),
                             "utterances": [u["utterance_id"] for u in r["utterances"]], "terminated": r.get("terminated"), "selection_skipped": r.get("selection_skipped")} for r in rec["rounds"]],
                 "interpretation": [{"utterance_id": x["utterance_id"], "round": x["round"], "how": x["how"], "n_events": x.get("n_events"), "n_rejected": x.get("n_rejected"), "added21": x.get("added21") or [], "converted23": x.get("converted23") or [], "normalized26": x.get("normalized26") or [], "receiver28": x.get("receiver28"), "receiver29": x.get("receiver29")} for x in rec["interpretation"]],
                 "records_export": rec["records_export"], "weights": {m: sel[m].get("weights") for m in sel}, "weights_status": [w for w in rec.get("weights_status") or [] if w["round"] == f"round{k}"],
                 "chosen": {m: sel[m].get("chosen") for m in sel}, "selection29": {m: dict({q: sel[m].get(q) for q in ("selection_rule", "status29", "decided_by", "n_ties")}, **(sel[m].get("v29") or {})) for m in sel}, "records_detail": rr.get("records_detail26"), "selection_status": {m: sel[m].get("status") for m in sel},
                 "unmet_chosen": {m: (sel[m].get("unmet_chosen") or {}).get("used") for m in sel}, "conditions_at_choice": {m: sel[m].get("conditions_at_choice") for m in sel},
                 "unmet_expired": rec.get("unmet_expired20"), "effective_this_turn": rr.get("effective_this_turn"), "reactions_to_base": rr.get("reactions_to_base"),
                 "candidates": {q: (rr.get("candidates") or {}).get(q) for q in ("n", "set_hash")}, "candidate_set": dict({"cs": cs_name}, **(seen.get(nid) or {})), "injected": (inject or {}).get(nid),
                 "this_turn_timeline21": this_turn_timeline21(rec)}
        com.update(internal_termination=rr.get("internal_termination18"), support_sec=round(sec, 3), support_trace20=trace)
        com["provenance"].update(iprime_failures=sorted(fails), n_structured=len(outs2), n_utterances_with_text=len(texts), n_utterances_without_text=len(utterances) - len(texts))
        if rr["round"] != f"round{k}" or (rr.get("round_plan20_row") or {}).get("attempt_id") != nid:
            return dict(com, kind="state_mismatch", valid=False, has_layout=False, state=None, detail={"plan": f"最後の巡 {rr['round']} が今回の巡・試行と違う"})
        if rr.get("next") != nid:
            reason = rr.get("terminated") or ("selection_skipped" if rr.get("selection_skipped") else "unknown")
            return dict(com, kind=kind_of29(reason), valid=False, has_layout=False, state=None, detail={"pipeline_terminated": rec["terminated"], "apply_check": rr.get("apply_check"), "candidates": trace["candidates"]})
        pl = rec["proposals"][-1]
        ch = sel[method]
        return dict(com, kind="proposed", valid=True, has_layout=True, state=pl["state"], state_key=pl["state_key14"], env_key=pl["env_key"], ops_text=ch.get("ops_text"), cand_id=ch.get("chosen"),
                    candidates=trace["candidates"], apply_check={q: (rr.get("apply_check") or {}).get(q) for q in ("ok", "apply_base", "state_key")})
    return f
