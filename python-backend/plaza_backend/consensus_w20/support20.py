"""支援処理（A・B・E）の呼び出し（pw-support-v20、開発版・未採用）。実 API は呼ばない。

analysis/spatial_step2_pw_v19_run.py の make_support19 からの差（依頼【2】）:
  1. 全ての発話（本文のない発話を含む）・全ての提案試行（配置のない試行を含む）・試行の記録（attempt_log）を受け取り、巡の計画（round_plan20）を作る。
     巡 j（0..k−1）は試行の記録の j 番目（有効なら follow、配置がなければ no_layout）、巡 k は今回の選択（試行 ID＝nid）。試行の記録の巡・番号・基準案が連続しなければ state_mismatch
  2. 発話ごとに、その時点の最新の有効案（runner の about）を base_proposal_id として渡し、pipeline20 で処理の基準案と同じかを確かめる（strict_base20）
  3. 本文のない発話（無発話・反応欄のみ）は I′ の入力にも支援処理の発話にも入れない（巡は計画に残す）。本文があるのに I′ の応答も失敗の記録もない発話は技術失敗として渡す（空の根拠にしない）
  4. 前の呼び出しの今回だけの依頼の未達の記録（carry20）を渡し、過去の巡の記録を失わない
  5. 戻り値に support_trace20（巡の計画・人物別記録・重み・未達の記録・巡の要約）を付ける（runner20 が試行ごとに保存する。本人役・FH の入力には入れない）
  6. 試験用の注入（inject。{試行 ID: no_candidates・base_only}）: 候補の提供者の出力を空にする／基準案と同じ候補だけにする。pipeline の経路はそのまま通る。注入したことを provenance に残す（本比較では使わない）
"""
import copy
import time

from ..consensus_w4 import roles as R4
from ..consensus_w13 import env13 as EN13
from ..consensus_w19 import config19 as C19
from . import SUPPORT20_VERSION
from . import pipeline20 as PL20


def round_plan20(attempt_log, k, nid):
    """巡の計画と、今回の選択の基準案。不連続なら PlanMismatch20。"""
    if len(attempt_log) != k:
        raise PL20.PlanMismatch20(f"試行の記録の数 {len(attempt_log)} が巡の番号 {k} と違う（1 巡に 1 試行のはず）")
    if nid != f"P{k + 1:03d}":
        raise PL20.PlanMismatch20(f"今回の試行 ID {nid} が巡 {k} の次の試行と違う")
    plan, lv = [], "P000"
    for j, a in enumerate(attempt_log):
        if a.get("round") != f"round{j}" or a.get("attempt_index") != j + 1 or a.get("proposal_id") != f"P{j + 1:03d}":
            raise PL20.PlanMismatch20(f"試行の記録の {j + 1} 番目が巡 {j} と対応しない（{a.get('round')}・{a.get('attempt_index')}・{a.get('proposal_id')}）")
        if (a.get("base") or "P000") != lv:
            raise PL20.PlanMismatch20(f"試行 {a['proposal_id']} の基準案 {a.get('base')} が、それまでの最新の有効案 {lv} と違う")
        plan.append({"round": f"round{j}", "attempt_id": a["proposal_id"], "kind": "follow" if a.get("valid") else "no_layout", "base_id": lv, "class": a.get("class")})
        if a.get("valid"):
            lv = a["proposal_id"]
    plan.append({"round": f"round{k}", "attempt_id": nid, "kind": "select", "base_id": lv, "class": None})
    return plan, lv


def make_support20(E, rules, cs_name="CS0", spec_cs=None, modes=("A", "B", "E"), iprime_version=None, origin="mock", keep=None, inject=None, provider=None):
    """E: 公開環境（spec・cfg）。rules: 解釈の規則（KB.INT12）。spec_cs: 候補集合の spec（None＝CS0）。provider: 候補の作り方（既定 EN13.provider13）。"""

    def f(utterances, outs, failures, attempts, attempt_log, k, method, nid, carry=None):
        t0 = time.time()
        com = {"proposal_id": nid, "provenance": {"support": SUPPORT20_VERSION, "pipeline": PL20.PIPELINE20_VERSION, "iprime": iprime_version, "output_origin": origin, "cs": cs_name, "injected": (inject or {}).get(nid)}}
        try:
            plan, base_pid = round_plan20(attempt_log, k, nid)
        except PL20.PlanMismatch20 as e:
            return dict(com, base_proposal_id=None, kind="state_mismatch", valid=False, has_layout=False, state=None, detail={"plan": str(e)[:300]})
        com["base_proposal_id"] = base_pid
        cfg = dict(E["cfg"], apply_mode=method, max_proposals=None)
        env = EN13.PublicEnv13(E["spec"], cfg, name="E13_base")
        log = {}
        sched = C19.ScheduledEnv19(env, cfg, [(0, cs_name, spec_cs, provider or EN13.provider13(log=log))])
        prov0 = sched.cand_provider()

        def prov(base_id, next_id, base_state, cx, named_ids=()):
            cands, meta = prov0(base_id, next_id, base_state, cx, named_ids)
            kind = (inject or {}).get(next_id)
            if kind == "no_candidates":
                return [], dict(meta, injected20="no_candidates", n_before_injection=len(cands))
            if kind == "base_only":
                return [c for c in cands if c["n_edits"] == 0], dict(meta, injected20="base_only", n_before_injection=len(cands))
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
            rec = PL20.run_support20(inp, rules=rules, raw_outputs=outs2, failures=fails, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=prov, modes=list(modes),
                                     select_rounds={k}, iprime_version=iprime_version, output_origin=origin, ignore_internal_termination=True, round_plan20=plan, strict_base20=True, carry20=copy.deepcopy(carry or {}))
        except PL20.PlanMismatch20 as e:
            return dict(com, kind="state_mismatch", valid=False, has_layout=False, state=None, detail={"plan": str(e)[:300]})
        sec = time.time() - t0
        if keep is not None:
            keep.append({"k": k, "method": method, "nid": nid, "sec": round(sec, 3), "cand_sec": round(sum(v.get("elapsed_sec") or 0 for v in log.values()), 3), "n_cands": [v.get("n_valid") for v in log.values()]})
        rr = rec["rounds"][-1]
        sel = rr.get("selection") or {}
        trace = {"plan": plan, "pipeline": rec["version"], "n_rounds": len(rec["rounds"]),
                 "rounds": [{"round": r["round"], "base": r["base"], "next": r.get("next"), "plan_kind": (r.get("round_plan20_row") or {}).get("kind"), "no_layout_attempt": r.get("no_layout_attempt20"),
                             "utterances": [u["utterance_id"] for u in r["utterances"]], "terminated": r.get("terminated"), "selection_skipped": r.get("selection_skipped")} for r in rec["rounds"]],
                 "interpretation": [{"utterance_id": x["utterance_id"], "round": x["round"], "how": x["how"]} for x in rec["interpretation"]],
                 "records_export": rec["records_export"], "weights": {m: sel[m].get("weights") for m in sel}, "weights_status": [w for w in rec.get("weights_status") or [] if w["round"] == f"round{k}"],
                 "chosen": {m: sel[m].get("chosen") for m in sel}, "selection_status": {m: sel[m].get("status") for m in sel},
                 "unmet_chosen": {m: (sel[m].get("unmet_chosen") or {}).get("used") for m in sel}, "conditions_at_choice": {m: sel[m].get("conditions_at_choice") for m in sel},
                 "unmet_expired": rec.get("unmet_expired20"), "effective_this_turn": rr.get("effective_this_turn"), "reactions_to_base": rr.get("reactions_to_base"),
                 "candidates": {q: (rr.get("candidates") or {}).get(q) for q in ("n", "set_hash")}, "injected": (inject or {}).get(nid)}
        com.update(internal_termination=rr.get("internal_termination18"), support_sec=round(sec, 3), support_trace20=trace)
        com["provenance"].update(iprime_failures=sorted(fails), n_structured=len(outs2), n_utterances_with_text=len(texts), n_utterances_without_text=len(utterances) - len(texts))
        if rr["round"] != f"round{k}" or (rr.get("round_plan20_row") or {}).get("attempt_id") != nid:
            return dict(com, kind="state_mismatch", valid=False, has_layout=False, state=None, detail={"plan": f"最後の巡 {rr['round']} が今回の巡・試行と違う"})
        if rr.get("next") != nid:
            reason = rr.get("terminated") or ("selection_skipped" if rr.get("selection_skipped") else "unknown")
            return dict(com, kind=reason, valid=False, has_layout=False, state=None, detail={"pipeline_terminated": rec["terminated"], "apply_check": rr.get("apply_check"), "candidates": trace["candidates"]})
        pl = rec["proposals"][-1]
        ch = sel[method]
        return dict(com, kind="proposed", valid=True, has_layout=True, state=pl["state"], state_key=pl["state_key14"], env_key=pl["env_key"], ops_text=ch.get("ops_text"), cand_id=ch.get("chosen"),
                    candidates=trace["candidates"], apply_check={q: (rr.get("apply_check") or {}).get(q) for q in ("ok", "apply_base", "state_key")})
    return f
