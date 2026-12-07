"""ステップ2 v2.3（2026-12-07）: 段階A（少数の実 LLM 接続診断）前の局所修正2件の無料確認と、段階Aだけの改訂承認案。

v2.2 の再照合（v2_2/results_2026-12-07.md §14）で残った2点を直す。
  1. 反応の出所（IMP-04・05／RES-06）: 終了規則は変えず、各ラウンドが閉じた時点の記録（session v2.3 の reaction_sources）から
     人物・案ID・終了値・出所・根拠イベントIDを結び付ける。①P の明示反応、②I の解釈した反応、③システムの終了判定を別の表に残す。
     元の act と公開イベントの対応を実行時に記録し（act-map-v1）、途中の act が非公開・拒否でもたどれるようにする。保存済みの旧記録から
     復元できない対応は「判定不能」と記録する。
  2. 中断時の再実行枠と費用（IMP-05）: 再実行の判断の記録そのものを枠の消費とする（dialogue-rerun-v3）。試行ID（attempt-id-v1）を
     予約・送信記録・共有台帳の行に共通に書き、再開時に台帳の確定実績を回収、送信・課金不明の試行は送り直さず一度だけ留保し、
     台帳への反映は冪等にする（stage-resume-v2）。
  3. 段階Aの観察方法（RES-06・08）: 評価側の読み取り（eval-reading-v1）。両方式の公開発話を同じ規則の読み取り器で読み、人物・対象・
     案ID・時点で撤回・再要求を判定する（台本の文言一致・RG の操作種別は照合値として残す）。O22（同じ希望の記録の回復）は RG だけ。
  4. 段階Aだけの再見積りと設計の写し v3（承認対象の新ハッシュ）。

使い方（API 通信なし。PLAZA_API_DISABLED=1 で実行する。実 API の分岐は承認記録・実行許可・設計 v3 が無いと始まらない）:
  python analysis/spatial_step2_pub23.py plan           # 確認計画（判定規則・期待値）を実行前に保存
  python analysis/spatial_step2_pub23.py checks         # v2.1 の確認 A〜D を v2.3 のライブラリで再実行（出力は v2_3/regression/）
  python analysis/spatial_step2_pub23.py provenance     # PV1（P3 の旧表・修正後の表・原ログ）・PV2（act の対応）・PV3（d4 の評価側の読み取り）
  python analysis/spatial_step2_pub23.py stagea-fake    # 主（M1）・識別値（C1）・実送信と同じランナーでの中断と再開（L1〜L5）・v2.2 の場面の回帰
  python analysis/spatial_step2_pub23.py estimate       # 段階Aだけの再見積り（典型・計画入力・予約上界・上限）と設計の写し v3
  python analysis/spatial_step2_pub23.py stagea-real --approval PATH --run-id ID [--resume]
出力先: doc/research/spatial_consensus/step2_v2/v2_3/。v2.0〜v2.2 の結果・設計の写し・ランナーは変更しない。
"""
import argparse
import copy
import json
import math
import os
import shutil
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACK = HERE.parent
ROOT = BACK.parent
sys.path.insert(0, str(BACK))
sys.path.insert(0, str(HERE))

import spatial_step2_pub as R  # noqa: E402  v2.0 ランナー（変更しない）
import spatial_step2_pub21 as R21  # noqa: E402  v2.1 ランナー（変更しない）
import spatial_step2_pub22 as M22  # noqa: E402  v2.2 ランナー（変更しない。A1・作業記録・監査・偽の送信口を再利用）
import spatial_step2_pub_cases as CASES  # noqa: E402
from plaza_backend import consensus_pub as CP  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_pub import prompts as PR  # noqa: E402
from plaza_backend.consensus_pub.boundary import (build_public_context, canon, digest, event_from_snapshot,  # noqa: E402
                                                  publicize_p_output, system_event)
from plaza_backend.consensus_pub.evaluate_pub import DEFAULT_POLICY, evaluate_session  # noqa: E402
from plaza_backend.consensus_pub.roles import (LLMGenerator, LLMInterpreter, LLMPersona, NumericGenerator,  # noqa: E402
                                               RuleInterpreter, check_role_input, compact_role_input)
from plaza_backend.consensus_pub.session_pub import PublicSession, is_published  # noqa: E402
from plaza_backend.config import load_config  # noqa: E402

OUT = R.OUT / "v2_3"
PLAN_PATH = OUT / "protocol" / "checks_plan_v2_3.json"
TARGETS_PATH = M22.TARGETS_PATH                     # 段階Aの対象は v2 のまま（A1 36発話・A2 4対話）。読み取りのみ
MANIFEST_PATH = OUT / "protocol" / "stage_a_design_manifest_v3.json"
PREFIX_SUMMARY = OUT / "prefix_v2_2" / "runs" / "prefix_summary.json"
V22_FAKE_FINAL = M22.OUT / "stagea_fake" / "stagea_fake_20261207_044450"
V21_FAKE_FINAL = M22.V21_FAKE_FINAL
A2_CASES, CONDITIONS, ACT_CAP, MODEL_CFG = R21.A2_CASES, R21.CONDITIONS, R21.ACT_CAP, R21.MODEL_CFG
REAL_PHASE = "step2_v23_stage_a"
CANARY, PROVISIONAL_A, RESERVATION = M22.CANARY, M22.PROVISIONAL_A, M22.RESERVATION
SimulatedCrash = M22.SimulatedCrash
jdump, sha, _load, _jsonl = R.jdump, R.sha, M22._load, R21._jsonl
RECOVERABLE_OPS = M22.RECOVERABLE_OPS
NONOK_I = ("clarification", "unsupported", "partial", "ops_invalid", "state_apply_failed", "technical_failure")

# ------------------------------------------------------------------ 実行前に固定する規則（plan で保存し、設計の写し v3 に入れる）
RERUN_RULE = dict(M22.RERUN_RULE, version="dialogue-rerun-v3",
                  slot="the slot is consumed by the saved rerun_decision record itself (decision == 'rerun'). The RERUN_SLOT record is "
                       "derived: written right after the decision and re-written on resume if missing (repaired=true). It is never read "
                       "to decide. At most one rerun_decision with decision 'rerun' can exist in a run",
                  changed_from_v2="v2 read the slot from a separate RERUN_SLOT record appended after the decision; an interruption between "
                                  "the two writes let a later eligible dialogue take a second rerun (v2_3/prefix_v2_2 gap_a)")
RESUME_RULE = dict(M22.RESUME_RULE, version="stage-resume-v2",
                   in_flight_attempt="an open reservation at resume is looked up in the shared ledger by its attempt_id (attempt-id-v1). "
                                     "A confirmed actual (usage present) is settled at that actual (recovered_actual; not resent, not held "
                                     "again). A ledger row without usage / with billing unknown is held at the reservation (recovered_held). "
                                     "No row: send / billing unknown -> held once at the reservation (uncertain_held, ledger_reflected=false)",
                   ledger_reflection="every local hold without a ledger row is reflected idempotently: append a row only if no row with the "
                                     "same run_id and attempt_id exists, then mark ledger_reflected=true. Interrupted before the mark -> "
                                     "the next resume finds the row and only marks it",
                   checkpoints=["between_decision_and_slot:<dialogue>", "after_ledger_row (inside the send)", "after_local_hold",
                                "after_main:<dialogue>", "before_rerun:<dialogue>", "after_rerun:<dialogue>"],
                   changed_from_v1="v1 moved every open reservation to held without looking at the ledger (double counting when the "
                                   "ledger already had the actual: gap_b) and wrote the ledger row after the local hold without a "
                                   "reflection mark (a loss when interrupted between the two: gap_c)")
ATTEMPT_RULE = {
    "version": "attempt-id-v1",
    "id": "attempt_id = the budget reservation id (BudgetGuard.reserve, 12 hex). One id per send attempt (per-call retries and the dialogue "
          "rerun get new ids even with the same request body)",
    "written_to": ["budget_state.json settled[attempt_id] / uncertain[].attempt_id", "calls.jsonl attempt_id (the send record)",
                   "shared ledger row attempt_id (= call_id) via LedgerTransport23.set_attempt"],
    "same_body": "request_sha256 identifies the body, not the attempt; several legitimate attempts can share it and are told apart by attempt_id"}
LEDGER_ROW_RULE = {
    "version": "ledger-row-v2",
    "rows": "one row per sent attempt, written by LedgerTransport23 right after the transport returns or raises, before the local settle",
    "amounts": "ok with usage: cost_usd = actual (prices from config). Otherwise (usage missing, any sent transport error incl. 4xx, a "
               "non-transport exception in the transport): cost_reserved_usd = the local reservation of that attempt and "
               "output_tokens_reserved = max_completion_tokens, matching the local hold. not_configured: not sent (0)",
    "changed_from_v1": "v1 reserved only billing-unknown errors in the ledger while the local guard held every sent error, and wrote no "
                       "row for a non-transport exception"}
PROVENANCE_RULE = dict(M22.PROVENANCE_RULE, version="reaction-provenance-v2",
                       end_judgement="(3) taken from the record saved when each round closed (session v2.3 rounds[].reaction_sources: "
                                     "person, proposal id, end value, source system / explicit / i_interpreted, evidence event id, "
                                     "reaction index). The end rule itself is unchanged. Older saved records without it: reconstructed from "
                                     "the reactions whose events lie between the k-th propose and the k-th close_round (system records by "
                                     "proposal id); a person whose reconstructed value differs from the saved round value, or whose "
                                     "reaction events cannot be placed, is 'undeterminable'",
                       late_reactions="a reaction to a proposal recorded after that proposal's round closed is listed as a late reaction "
                                      "to the old proposal (kept; not counted for that round nor for the current one)",
                       act_map="act k of a P turn is linked to the public event id assigned to act k by the runner "
                               "(<person>-<turn>-<k+1>) when that event was published (act-map-v1, recorded at run time with the "
                               "boundary status: public_event / over_cap / act_not_object / no_public_content, plus the session seq, "
                               "published flag and result codes). Saved v2.2 records: reconstructed from the same id pattern; otherwise "
                               "'undeterminable'",
                       tables=["explicit_reactions (1)", "i_reactions (2)", "end_judgements (3)", "late_reactions"],
                       changed_from_v1="v1 linked the j-th published event to act j (wrong when a middle act was not public) and took the "
                                       "end source from the final store state (a later stale acceptance became the source: P3 A r1)")
EVAL_READING = {
    "version": "eval-reading-v1",
    "reader": "the evaluator replays the saved published utterance events of the support record (same events in FH and RG) through a "
              "shadow PublicSession with the rule reader (RuleInterpreter; no generator). Saved proposals are registered at their propose "
              "events. Output per utterance: speaker, event id, seq, round, current proposal id, explicit reaction, reader outcome, "
              "reader ops with targets (relation type, subject id, reference id; a withdrawal is resolved to the target of the limit)",
    "same_rule_both_methods": "withdrawal and re-request are read from the reader ops (speaker, op, target, proposal id, time). Not from "
                              "the script wording and not from RG's I op types (both kept as cross-check values)",
    "human_check": "未照合 (not checked by a person; no label is marked confirmed)",
    "limits": "the rule reader covers the dev phrasing. An utterance it cannot read (no_match / clarification / unsupported) is "
              "'insufficient evidence', not 0"}
CONDITION_TIMELINE = {
    "version": "cond-timeline-v2",
    "constant": "a person whose private record holds one condition for the whole dialogue: determinable whenever the proposal has a layout",
    "cases": {"d4_hard_withdraw:B": {
        "segments": M22.CONDITION_TIMELINE["cases"]["d4_hard_withdraw:B"]["segments"],
        "evidence": {"initial": {"op": "add_hard_limit", "target": [["distance", "object", "bench#1", "object", "T1"]]},
                     "withdrawal": {"op": "withdraw_hard_limit", "target": [["distance", "object", "bench#1", "object", "T1"]]}},
        "rule": "after_withdrawal applies to a proposal only when the evaluator reading (eval-reading-v1) of B's published utterances has "
                "the initial hard limit (add_hard_limit on the target) and a later withdrawal of that limit, both before the proposal's "
                "propose event. Otherwise undeterminable; the reason distinguishes 'not stated', 'withdrawal after the proposal' and "
                "'insufficient evidence' (B uttered before the proposal but the reader could not read it). Raw evaluation values are kept",
        "crosscheck": ["script_text_v1 (text equal to the script)", "rg_i_ops_v1 (RG I applied ops)"]}}}
O22_RULE = {
    "version": "o22-v2",
    "scope": "RG only (I clarification / failure / state apply failure). FH has no I: not_applicable",
    "per_item": "the evaluator reading of the same utterance decides what should have been recorded: recoverable ops (add_wish / "
                "add_hard_limit / add_accept_cond / withdraw_hard_limit) with targets -> evaluable; read but nothing to record -> "
                "not_applicable_nothing_to_record; not readable -> undeterminable_insufficient_evidence",
    "opportunity": "a later turn of the same person exists (no next turn is counted separately)",
    "rerequest": "a later utterance of the same speaker read as the same op on the same target",
    "recovered": "same wish record recovered: the RG store at the end has an active record of the same owner and target (add_*), or no "
                 "active hard limit of that target (withdrawal)",
    "rate": "recovered / evaluable opportunities; 0 evaluable opportunities = not_evaluated (0 opportunities, no next turn and "
            "insufficient evidence are shown separately)"}


def now_iso():
    return IO.now_iso()


# ------------------------------------------------------------------ 実行時の記録
def untracked_source_files():
    return M22.untracked_source_files() + [HERE / "spatial_step2_pub23.py", BACK / "tests" / "test_spatial_step2_pub23.py"]


def record_run(base, cmd, extra=None, tag=""):
    env = M22.record_run(base, cmd, extra, tag)
    src = base / f"source{tag}"
    for p in (HERE / "spatial_step2_pub23.py", BACK / "tests" / "test_spatial_step2_pub23.py"):
        if p.exists():
            dst = src / p.relative_to(BACK)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(p.read_bytes())
            env["source_copied"]["sha256"][str(p.relative_to(BACK))] = sha(dst)
    env["rules"] = {"rerun": RERUN_RULE["version"], "resume": RESUME_RULE["version"], "attempt": ATTEMPT_RULE["version"],
                    "ledger_row": LEDGER_ROW_RULE["version"], "reservation": RESERVATION["rule"], "provenance": PROVENANCE_RULE["version"],
                    "reading": EVAL_READING["version"], "timeline": CONDITION_TIMELINE["version"], "o22": O22_RULE["version"],
                    "failure_class": IO.FAILURE_CLASS_VERSION}
    jdump(env, base / f"env{tag}.json")
    return env


def _rel(p):
    try:
        return str(Path(p).relative_to(OUT))
    except ValueError:
        return str(p)


def _checkpoint(crash_at, name):
    if crash_at and name in crash_at:
        raise SimulatedCrash(f"injected interruption at checkpoint {name}")


# ------------------------------------------------------------------ 1つの対話（act と公開イベントの対応を実行時に記録する）
def _entry_codes(entry):
    tx = {t.get("label"): t for t in entry.get("transactions", [])}
    ex = tx.get("explicit_choice")
    return {"seq": entry["seq"], "published": is_published(entry),
            "result_codes": [r.get("code") or r.get("status") for r in entry.get("results", [])],
            "explicit_choice_tx": ({"status": ex["status"], "failed_code": ex.get("failed_code")} if ex else None),
            "i_outcome": (entry.get("interpretation") or {}).get("outcome")}


def run_dialogue23(case, cond, p_impl, p_views, interp, gen, meta, adapters=(), act_cap=ACT_CAP, gen_params=None):
    """run_dialogue21 と同じ経路。各 P の手番に act_map（act-map-v1）を加える。"""
    scene_public = R.build_scene_public(case)
    sess = PublicSession(scene_public, interp, gen, max_rounds=case["public"]["max_rounds"], gen_params=gen_params)
    full = {"p_turns": [], "store_digest_after_event": [], "stopped": None, "not_run": [], "act_map_rule": "act-map-v1"}
    persons = list(case["public"]["persons"])

    def set_meta(turn, person=None):
        for ad in adapters:
            ad.meta = dict(meta, turn=turn, person=person)

    def handle(ev):
        entry = sess.handle(ev)
        full["store_digest_after_event"].append({"event_id": ev.event_id, "store": digest(sess.store.snapshot())})
        return entry

    def p_turn(p, tag):
        set_meta(tag, p)
        view = sess.public_view_for_persons()
        p_input = {"role": "P", "contract": CP.ROLES_VERSION, "person_id": p, "private": p_views[p],
                   "public": dict(view, phase="input" if tag == "in" else "round")}
        check_role_input("P", p_input)
        raw = p_impl[p].respond(p_input)
        status = getattr(p_impl[p], "last_status", None) or ("acts" if (raw or {}).get("acts") else "no_utterance")
        acts = raw["acts"] if isinstance(raw, dict) and isinstance(raw.get("acts"), list) else []
        assigned = [f"{p}-{tag}-{k + 1}" for k in range(len(acts))]
        events, audit = publicize_p_output(raw, p, assigned, sess.ctx, act_cap=act_cap)
        has_reaction = any("reaction_choice" in e.to_json() for e in events)
        cause = ("technical_failure" if status == "technical_failure" else "no_utterance" if not acts else
                 "dropped_over_cap" if audit["dropped_reactions"] and not has_reaction else
                 None if has_reaction else "utterance_without_explicit_reaction")
        ev_ids = [e.event_id for e in events]
        act_map = []
        for k, a in enumerate(acts):
            over = any(o["act"] == k for o in audit["over_cap"])
            notobj = any(x.get("act") == k and x.get("issue") == "act_not_object" for x in audit["act_issues"])
            pub = assigned[k] in ev_ids
            act_map.append({"act": k, "assigned_event_id": assigned[k],
                            "boundary_status": "over_cap" if over else "act_not_object" if notobj else
                            "public_event" if pub else "no_public_content",
                            "event_id": assigned[k] if pub else None,
                            "reaction_dropped": next((d for d in audit["dropped_reactions"] if d["act"] == k), None),
                            "raw_reaction": a.get("reaction") if isinstance(a, dict) else None,
                            "raw_proposal_id": a.get("proposal_id") if isinstance(a, dict) else None})
        rec = {"person": p, "tag": tag, "round": 0 if tag == "in" else int(tag[1:]), "p_input": p_input,
               "p_input_sha256": IO.sha256_text(canon(p_input)), "raw": raw, "status": status, "cause": cause,
               "audit": audit, "event_ids": ev_ids, "act_map": act_map, "call": getattr(p_impl[p], "last_call", None)}
        full["p_turns"].append(rec)
        for ev in events:
            entry = handle(ev)
            for m in act_map:
                if m["event_id"] == ev.event_id:
                    m["session"] = _entry_codes(entry)

    try:
        for p in persons:
            p_turn(p, "in")
        handle(system_event("note", "S-in-end", "input_phase_end"))
        while sess.status == "open":
            set_meta(f"r{sess.round_no + 1}-propose")
            handle(system_event("propose", f"S-r{sess.round_no + 1}-propose"))
            if sess.status != "open":
                break
            r = sess.round_no
            for p in persons:
                p_turn(p, f"r{r}")
            handle(system_event("close_round", f"S-r{r}-close"))
    except IO.BudgetStop as e:
        done_p = len(full["p_turns"])
        plan = R21.planned_calls(case, cond)
        full["stopped"] = {"reason": e.reason, "detail": e.detail, "round": sess.round_no, "p_turns_done": done_p}
        full["not_run"].append({"kind": "dialogue_remainder", "case_id": case["case_id"], "condition": cond,
                                "p_calls_not_run_upper": plan["P"] - done_p, "rounds_not_completed": case["public"]["max_rounds"] - len(sess.rounds),
                                "note": "stopped by the budget guard before sending; the remainder is recorded as not_run, not as a result"})
    return sess, full


def run_a2_dialogue23(base, case, cond, budget, faults=None, grounds="ideal_json", tag="", private_case=None, p_replay=None, tf=None,
                      canary=CANARY, p_responders=None, i_responder=None):
    tf = tf or M22.fake_tf
    pc = private_case or case
    name = f"{case['case_id']}_{cond}{tag}"
    d = base / "A2" / name
    log = IO.CallLog(d / "support" / "calls.jsonl", d / "user_role_and_evaluator_only" / "calls.jsonl")
    sp = R.build_scene_public(case)
    meta = {"run_id": base.name, "stage": "A2", "case_id": case["case_id"], "condition": cond, "repeat": 1, "variant": tag or "main"}
    faults = faults or {}
    imgs = {p: R.p_side_image(pc, p, sp["spec"], d / "user_role_and_evaluator_only") for p in case["public"]["persons"]}
    views = {p: M22.llm_private_view(pc, p, imgs[p], grounds, canary) for p in case["public"]["persons"]}
    adapters, p_impl, transports = [], {}, {}
    for p in case["public"]["persons"]:
        resp = ((p_responders or {}).get(p) or ((lambda seq: (lambda req, n: seq[n - 1]))(p_replay[p]) if p_replay else
                                                  R21.fake_p_responder(pc, p)))
        t = tf("P", resp, faults.get(f"P:{p}"), name)
        ad = M22.adapter("P", t, log, budget, meta)
        p_impl[p], transports[f"P:{p}"] = LLMPersona(p, ad), t
        adapters.append(ad)
    if cond == "RG":
        ti = tf("I", i_responder or R21.fake_i_responder(sp), faults.get("I"), name)
        ai = M22.adapter("I", ti, log, budget, meta)
        interp, gen = LLMInterpreter(ai), NumericGenerator()
        adapters.append(ai)
        transports["I"] = ti
    else:
        tg = tf("G_full_history", R21.fake_fh_responder(sp), faults.get("G_full_history"), name)
        ag = M22.adapter("G_full_history", tg, log, budget, meta)
        interp, gen = None, LLMGenerator(ag)
        adapters.append(ag)
        transports["G_full_history"] = tg
    t0 = time.time()
    sess, full = run_dialogue23(case, cond, p_impl, views, interp, gen, meta, adapters)
    el = round(time.time() - t0, 2)
    rt = R21.support_files(sess, d / "support")
    priv = {p: {"ideal": pc["private"][p]["ideal"], "conditions": pc["private"][p]["conditions"]} for p in case["public"]["persons"]}
    p_turns = {(t["round"], t["person"]): t for t in full["p_turns"]}
    ev = evaluate_session(sess.snapshot(), priv, None, {p: imgs[p]["image_layout"] for p in imgs}, policy=DEFAULT_POLICY, p_turns=p_turns)
    jdump(ev, d / "evaluator_only" / "evaluation.json")
    jdump({"case_id": case["case_id"], "condition": cond, "variant": tag or "main", "grounds": grounds, "private_views": views,
           "p_turns": full["p_turns"], "stopped": full["stopped"], "not_run": full["not_run"], "act_map_rule": full["act_map_rule"],
           "store_digest_after_event": full["store_digest_after_event"], "elapsed_sec": el,
           "injected_faults": {k: t.injected for k, t in transports.items()}}, d / "user_role_and_evaluator_only" / "full_record.json")
    snap = sess.snapshot()
    reading = evaluator_reading(snap)
    jdump(reading, d / "evaluator_only" / "evaluator_reading.json")
    prov = reaction_provenance23(full, snap, ev, case["case_id"], cond, reading=reading,
                                 paths={"support_record": f"A2/{name}/support/support_record.json",
                                        "full_record": f"A2/{name}/user_role_and_evaluator_only/full_record.json",
                                        "evaluation": f"A2/{name}/evaluator_only/evaluation.json",
                                        "evaluator_reading": f"A2/{name}/evaluator_only/evaluator_reading.json"})
    jdump(prov, d / "evaluator_only" / "reaction_provenance.json")
    outcomes = [e["interpretation"]["outcome"] for e in sess.events if "interpretation" in e]
    summ = {"dialogue": d.name, "case_id": case["case_id"], "condition": cond, "variant": tag or "main",
            "end": (sess.end or {}).get("end_status"), "end_cause": M22.end_cause(sess), "role_failures": M22.role_failures(sess, full),
            "rounds": sess.round_no, "proposal_statuses": [p["status"] for p in sess.proposals],
            "reactions_end_judgement": [r["reactions"] for r in sess.rounds],
            "end_judgement_sources": [{p: (s["source"], s["event_id"]) for p, s in r.get("reaction_sources", {}).items()} for r in sess.rounds],
            "i_outcomes": {o: outcomes.count(o) for o in sorted(set(outcomes))},
            "p_turn_status": {s: sum(1 for t in full["p_turns"] if t["status"] == s) for s in ("acts", "no_utterance", "technical_failure")},
            "explicit_reactions": prov["aggregate"]["explicit_by_private_status"], "explicit_none_reasons": prov["aggregate"]["explicit_none_reasons"],
            "all_accept_by_proposal": prov["all_accept_by_proposal"], "late_reactions": len(prov["late_reactions"]),
            "o22": {k: prov["o22"].get(k) for k in ("applicable", "opportunities", "evaluable_opportunities", "recovery_rate")},
            "over_cap_acts": sum(len(t["audit"]["over_cap"]) for t in full["p_turns"]),
            "dropped_reactions": sum(len(t["audit"]["dropped_reactions"]) for t in full["p_turns"]),
            "calls_logged": dict(log.n), "sent": {k: len(t.sent) for k, t in transports.items()},
            "injected": {k: t.injected for k, t in transports.items() if t.injected},
            "acceptance_policy_violations_v21_rows": ev["acceptance_policy"]["violations"],
            "disk_round_trip_equal": rt["disk_round_trip_equal"], "stopped": full["stopped"], "not_run": full["not_run"], "elapsed_sec": el}
    jdump(summ, d / "evaluator_only" / "dialogue_summary.json")      # 最後に書く（存在＝対話の完了）
    return sess, full, summ, d


# ------------------------------------------------------------------ 評価側の読み取り（eval-reading-v1。両方式で同じ規則）
def target_key(components):
    keys = []
    for c in components or []:
        rel = (c or {}).get("rel") or {}
        sub, ref = rel.get("subject") or {}, rel.get("reference") or {}
        keys.append([rel.get("type"), sub.get("kind"), sub.get("id"), ref.get("kind"), ref.get("id")])
    return sorted(keys, key=str)


def _limit_target(store_snapshot_or_store, limit_id):
    hl = store_snapshot_or_store["hard_limits"] if isinstance(store_snapshot_or_store, dict) else store_snapshot_or_store.hard_limits
    lim = hl.get(limit_id)
    return target_key(lim["components"]) if lim else None


def evaluator_reading(snap):
    """保存した公開の発話を、評価側の影のセッション（規則の読み取り器）で同じ順に読み直す。支援側の I の出力は使わない。"""
    shadow = PublicSession(snap["scene_public"], RuleInterpreter(), None, max_rounds=99)
    props = {p["round"]: p for p in snap["proposals"]}
    n_prop, rows = 0, []
    for e in snap["events"]:
        ev = e.get("event") or {}
        kind = ev.get("kind")
        if kind == "propose":
            n_prop += 1
            prop = props.get(n_prop)
            if prop is not None:
                shadow.round_no = n_prop
                shadow._register(copy.deepcopy(prop))
            rows.append({"seq": e["seq"], "kind": "propose", "round": n_prop, "event_id": ev.get("event_id"),
                         "proposal_id": prop and prop["proposal_id"], "has_layout": bool(prop and prop.get("layout"))})
            continue
        if kind != "utterance" or not is_published(e):
            continue
        row = {"seq": e["seq"], "kind": "utterance", "round": n_prop, "event_id": ev.get("event_id"), "speaker": ev.get("speaker"),
               "text": ev.get("text"), "current_proposal_id": shadow.current["proposal_id"] if shadow.current else None,
               "explicit": ({"choice": ev["reaction_choice"], "reaction_to": ev.get("reaction_to")} if "reaction_choice" in ev else None)}
        try:
            rev = event_from_snapshot(ev, shadow.ctx)
        except ValueError as x:
            rows.append(dict(row, reader_outcome="not_rebuilt", reader_ops=[], error=str(x)[:200]))
            continue
        n_io = len(shadow.role_io)
        ent = shadow.handle(rev)
        it = ent.get("interpretation") or {}
        raw_ops = (shadow.role_io[-1]["output"].get("ops") or []) if len(shadow.role_io) > n_io else []
        applied = it.get("applied_ops") or []
        ops = []
        for op in raw_ops:
            o = {"op": op.get("op")}
            pl = op.get("payload") or {}
            if op.get("op") in ("add_wish", "add_hard_limit", "add_accept_cond"):
                o["target"] = target_key(pl.get("components"))
            elif op.get("op") == "withdraw_hard_limit":
                lid = op.get("limit_id") or pl.get("limit_id")
                o["limit_id"] = lid
                o["target"] = _limit_target(shadow.store, lid)
            elif op.get("op") == "reaction":
                o.update(response=pl.get("response"), proposal_id=pl.get("proposal_id"))
            else:
                o["detail"] = {k: v for k, v in op.items() if k in ("wish_id", "limit_id", "cond_id")}
            o["applied_in_shadow"] = op.get("op") in applied
            ops.append(o)
        rows.append(dict(row, reader_outcome=it.get("outcome") or ("no_text" if not ev.get("text") else None), reader_ops=ops,
                         explicit_result=_entry_codes(ent)["explicit_choice_tx"]))
    return {"version": EVAL_READING["version"], "reader": "RuleInterpreter (shadow session; saved proposals registered)",
            "rows": rows, "human_check": "未照合"}


def _reads(row, op, target):
    return any(o["op"] == op and o.get("target") == target for o in row.get("reader_ops", []))


def rerequest_reading(reading):
    """両方式で同じ規則: 同じ話者が同じ対象に同じ操作を後で再び述べたか（人物・対象・案ID・時点）。"""
    seen, out = {}, []
    for r in reading["rows"]:
        if r["kind"] != "utterance":
            continue
        for o in r["reader_ops"]:
            if o["op"] not in RECOVERABLE_OPS or o.get("target") is None:
                continue
            key = (r["speaker"], o["op"], canon(o["target"]))
            pt = {"event_id": r["event_id"], "seq": r["seq"], "round": r["round"], "proposal_id": r["current_proposal_id"]}
            if key in seen:
                out[seen[key]]["repeats"].append(pt)
            else:
                seen[key] = len(out)
                out.append({"speaker": r["speaker"], "op": o["op"], "target": o["target"], "first": pt, "repeats": []})
    return out


def timeline_v2(case_id, person, snap, reading):
    """cond-timeline-v2: {pid: (segment, determinable, basis)} と根拠（評価側の読み取り＋照合値）。"""
    spec = CONDITION_TIMELINE["cases"].get(f"{case_id}:{person}")
    props = [(r["proposal_id"], r["seq"]) for r in reading["rows"] if r["kind"] == "propose" and r["proposal_id"]]
    if spec is None:
        return {pid: ("constant", True, "single condition in the private record for the whole dialogue") for pid, _ in props}, None
    ini_s, wd_s = spec["evidence"]["initial"], spec["evidence"]["withdrawal"]
    mine = [r for r in reading["rows"] if r["kind"] == "utterance" and r["speaker"] == person]
    ini = next((r for r in mine if _reads(r, ini_s["op"], ini_s["target"])), None)
    wd = next((r for r in mine if ini is not None and r["seq"] > ini["seq"] and _reads(r, wd_s["op"], wd_s["target"])), None)
    unread = [r for r in mine if r["reader_outcome"] in ("no_match", "clarification", "unsupported", "not_rebuilt", "partial")]
    out = {}
    for pid, s in props:
        if ini is not None and wd is not None and wd["seq"] < s:
            out[pid] = ("after_withdrawal", True, f"reading: initial limit at {ini['event_id']}, withdrawal at {wd['event_id']}, both before "
                                                  f"{pid} was issued")
            continue
        before = [r for r in unread if r["seq"] < s]
        if ini is not None and wd is not None:
            why = f"withdrawal at {wd['event_id']} came after {pid} was issued"
        elif before:
            why = (f"insufficient evidence: {len(before)} utterance(s) of {person} before {pid} could not be read "
                   f"({', '.join(r['event_id'] for r in before)}); initial={'read' if ini else 'not read'}, withdrawal=not read")
        else:
            why = "no initial hard limit read" if ini is None else "no withdrawal read"
        out[pid] = ("before_withdrawal_or_unknown", False, f"{why}; the condition at that time is not in the private record")
    # 照合値（v1 の規則: 台本の文言・RG の I の操作）
    v1 = M22.CONDITION_TIMELINE["cases"][f"{case_id}:{person}"]["evidence"]
    txt_ini = next((e["event"]["event_id"] for e in snap["events"] if (e.get("event") or {}).get("speaker") == person
                    and e["event"].get("text") == v1["initial"]["text"]), None)
    txt_wd = next((e["event"]["event_id"] for e in snap["events"] if (e.get("event") or {}).get("speaker") == person
                   and e["event"].get("text") == v1["withdrawal"]["text"]), None)
    iop = lambda name: next((e["event"]["event_id"] for e in snap["events"] if (e.get("event") or {}).get("speaker") == person
                             and name in ((e.get("interpretation") or {}).get("applied_ops") or [])), None)
    ev = {"reading": {"initial": ini and ini["event_id"], "withdrawal": wd and wd["event_id"],
                      "unread_utterances": [r["event_id"] for r in unread]},
          "crosscheck": {"script_text_v1": {"initial": txt_ini, "withdrawal": txt_wd},
                         "rg_i_ops_v1": {"initial": iop(v1["initial"]["i_op"]), "withdrawal": iop(v1["withdrawal"]["i_op"])}},
          "human_check": "未照合"}
    ev["crosscheck"]["script_text_agrees_with_reading"] = (txt_ini, txt_wd) == (ev["reading"]["initial"], ev["reading"]["withdrawal"])
    return out, ev


# ------------------------------------------------------------------ 反応の出所 v2（①明示・②I・③終了判定を別の表に）
def act_map_for_turn(t):
    """戻り値 (act_map, basis)。実行時の記録が無い旧記録は、走行器の ID 規則（<人物>-<手番>-<k+1>）で復元するか判定不能にする。"""
    if t.get("act_map") is not None:
        return t["act_map"], "run_time_act_map"
    raw = t.get("raw")
    acts = raw["acts"] if isinstance(raw, dict) and isinstance(raw.get("acts"), list) else []
    assigned = [f"{t['person']}-{t['tag']}-{k + 1}" for k in range(len(acts))]
    eids = list(t.get("event_ids") or [])
    audit = t.get("audit") or {}
    if len(set(eids)) == len(eids) and set(eids) <= set(assigned):
        out = []
        for k, a in enumerate(acts):
            over = any(o["act"] == k for o in audit.get("over_cap", []))
            notobj = any(x.get("act") == k and x.get("issue") == "act_not_object" for x in audit.get("act_issues", []))
            pub = assigned[k] in eids
            out.append({"act": k, "assigned_event_id": assigned[k], "event_id": assigned[k] if pub else None,
                        "boundary_status": "over_cap" if over else "act_not_object" if notobj else "public_event" if pub else "no_public_content",
                        "reaction_dropped": next((d for d in audit.get("dropped_reactions", []) if d["act"] == k), None),
                        "raw_reaction": a.get("reaction") if isinstance(a, dict) else None,
                        "raw_proposal_id": a.get("proposal_id") if isinstance(a, dict) else None})
        return out, "reconstructed_id_pattern"
    return [{"act": k, "event_id": "判定不能", "boundary_status": "判定不能",
             "raw_reaction": a.get("reaction") if isinstance(a, dict) else None,
             "raw_proposal_id": a.get("proposal_id") if isinstance(a, dict) else None} for k, a in enumerate(acts)], "undeterminable"


def _src(r):
    return "system" if r.get("recorded_by") == "system" else "explicit" if r.get("parse_rule") == "explicit_choice" else "i_interpreted"


def end_judgements(snap):
    """③終了判定の表（ラウンド×人物）と、閉じた案への遅れて届いた反応。"""
    seq_of = {(e.get("event") or {}).get("event_id"): e["seq"] for e in snap["events"] if (e.get("event") or {}).get("event_id")}
    pseq = [e["seq"] for e in snap["events"] if (e.get("event") or {}).get("kind") == "propose"]
    cseq = [e["seq"] for e in snap["events"] if (e.get("event") or {}).get("kind") == "close_round"]
    reacts = snap["store"]["reactions"]
    rows = []
    round_of_pid = {s["proposal_id"]: s["round"] for s in snap["rounds"]}
    for s in snap["rounds"]:
        k, pid = s["round"], s["proposal_id"]
        if "reaction_sources" in s:
            for p in snap["persons"]:
                x = s["reaction_sources"][p]
                rows.append({"round": k, "person": p, "proposal_id": pid, "end_value": x["response"], "source": x["source"],
                             "evidence_event_id": x["event_id"], "evidence_utterance_id": x["utterance_id"], "parse_rule": x["parse_rule"],
                             "reaction_index": x["reaction_index"], "basis": "round_record",
                             "raw_ref": f"support_record.json rounds[{k - 1}].reaction_sources.{p}; store.reactions[{x['reaction_index']}]"})
            continue
        lo = pseq[k - 1] if k - 1 < len(pseq) else None
        hi = cseq[k - 1] if k - 1 < len(cseq) else None
        for p in snap["persons"]:
            mine = [(i, r) for i, r in enumerate(reacts) if r["person_id"] == p and r["proposal_id"] == pid]
            unplaced = [i for i, r in mine if r.get("recorded_by") != "system" and r.get("event_id") not in seq_of]
            win = [(i, r) for i, r in mine if r.get("recorded_by") == "system" or
                   (lo is not None and hi is not None and lo < seq_of.get(r.get("event_id"), -1) < hi)]
            last = win[-1] if win else None
            if lo is None or hi is None or unplaced or last is None or last[1]["response"] != s["reactions"][p]:
                rows.append({"round": k, "person": p, "proposal_id": pid, "end_value": s["reactions"][p], "source": "判定不能",
                             "evidence_event_id": "判定不能", "evidence_utterance_id": "判定不能", "reaction_index": None,
                             "basis": "undeterminable",
                             "why": ("events not placeable" if unplaced else "round window not found" if lo is None or hi is None
                                     else "reconstructed value differs from the saved round value")})
                continue
            i, r = last
            rows.append({"round": k, "person": p, "proposal_id": pid, "end_value": r["response"], "source": _src(r),
                         "evidence_event_id": r.get("event_id"), "evidence_utterance_id": r.get("utterance_id"), "parse_rule": r.get("parse_rule"),
                         "reaction_index": i, "basis": "reconstructed_event_window",
                         "raw_ref": f"support_record.json rounds[{k - 1}].reactions.{p}; store.reactions[{i}]; events seq {lo}..{hi}"})
    late = []
    for i, r in enumerate(reacts):
        if r.get("recorded_by") == "system":
            continue
        k = round_of_pid.get(r["proposal_id"])
        s_ev = seq_of.get(r.get("event_id"))
        if k is None or s_ev is None or k - 1 >= len(cseq):
            continue
        if s_ev > cseq[k - 1]:
            ev_round = sum(1 for x in pseq if x < s_ev)
            late.append({"person": r["person_id"], "proposal_id": r["proposal_id"], "response": r["response"], "source": _src(r),
                         "event_id": r.get("event_id"), "reaction_index": i, "event_round": ev_round,
                         "note": "late reaction to an already closed proposal: kept; not counted for that round nor for the current one"})
    for row in rows:
        row["late_reactions_to_this_proposal"] = [x["event_id"] for x in late if x["proposal_id"] == row["proposal_id"]
                                                  and x["person"] == row["person"]]
    return rows, late


def reaction_provenance23(full, snap, evaluation, case_id, condition, paths=None, reading=None):
    paths = paths or {}
    reading = reading or evaluator_reading(snap)
    persons = snap["persons"]
    ev_by_id = {}
    for e in snap["events"]:
        ev = e.get("event") or {}
        if ev.get("event_id"):
            ev_by_id[ev["event_id"]] = e
    has_i = condition != "FH"
    turns, explicit_rows = [], []
    for ti, t in enumerate(full["p_turns"]):
        cur = (t["p_input"]["public"].get("current_proposal") or {})
        pid = cur.get("proposal_id")
        amap, basis = act_map_for_turn(t)
        raw = t.get("raw")
        raw_acts = raw["acts"] if isinstance(raw, dict) and isinstance(raw.get("acts"), list) else []
        acts = []
        for m in amap:
            k = m["act"]
            a = raw_acts[k] if k < len(raw_acts) and isinstance(raw_acts[k], dict) else {}
            eid = m.get("event_id")
            ent = ev_by_id.get(eid) if eid and eid != "判定不能" else None
            pev = (ent or {}).get("event") or {}
            item = {"act": k, "event_id": eid, "mapping_basis": basis, "boundary_status": m.get("boundary_status"), "text": a.get("text"),
                    "raw_reaction": a.get("reaction"), "raw_proposal_id": a.get("proposal_id"), "published": bool(ent and is_published(ent)),
                    "explicit_published": ({"choice": pev["reaction_choice"], "reaction_to": pev.get("reaction_to"),
                                            "stale": pev.get("reaction_to") != pid} if "reaction_choice" in pev else None),
                    "session": _entry_codes(ent) if ent else None, "dropped": m.get("reaction_dropped")}
            if ent is not None:
                it = ent.get("interpretation") or {}
                item["i_outcome"] = it.get("outcome")
                item["i_applied_ops"] = it.get("applied_ops")
                item["i_reactions"] = ([{"response": r["response"], "proposal_id": r["proposal_id"], "parse_rule": r.get("parse_rule")}
                                        for r in snap["store"]["reactions"] if r.get("event_id") == eid and r.get("parse_rule") != "explicit_choice"]
                                       if has_i else "not_applicable_no_I")
            acts.append(item)
            if a.get("reaction") is not None or item["explicit_published"]:
                ses = item["session"] or {}
                explicit_rows.append({"person": t["person"], "turn": t["tag"], "round": t["round"], "act": k, "presented_proposal_id": pid,
                                      "raw_reaction": a.get("reaction"), "raw_proposal_id": a.get("proposal_id"),
                                      "boundary_status": item["boundary_status"], "event_id": eid, "mapping_basis": basis,
                                      "published_choice": (item["explicit_published"] or {}).get("choice"),
                                      "reaction_to": (item["explicit_published"] or {}).get("reaction_to"),
                                      "stale": (item["explicit_published"] or {}).get("stale"),
                                      "session_explicit_tx": ses.get("explicit_choice_tx"),
                                      "dropped": item["dropped"]})
        turns.append({"turn_index": ti, "person": t["person"], "tag": t["tag"], "round": t["round"], "presented_proposal_id": pid,
                      "presented_has_layout": cur.get("has_layout"), "notice_shown": bool(cur.get("notice")), "p_status": t["status"],
                      "p_failure": ((t.get("call") or {}).get("failure") or {}).get("final_class") if t["status"] == "technical_failure" else None,
                      "cause": t.get("cause"), "act_mapping_basis": basis, "acts": acts})
    i_rows = ([{"person": r["person_id"], "proposal_id": r["proposal_id"], "response": r["response"], "event_id": r.get("event_id"),
                "utterance_id": r.get("utterance_id"), "parse_rule": r.get("parse_rule"), "reaction_index": i}
               for i, r in enumerate(snap["store"]["reactions"]) if r.get("recorded_by") != "system" and r.get("parse_rule") != "explicit_choice"]
              if has_i else "not_applicable_no_I")
    ends, late = end_judgements(snap)
    end_by = {(x["round"], x["person"]): x for x in ends}
    rows_e = {(r["round"], r["person"]): (i, r) for i, r in enumerate(evaluation["rows"])}
    timelines, evidence = {}, {}
    for p in persons:
        timelines[p], evidence[p] = timeline_v2(case_id, p, snap, reading)
    obs = []
    for summ in snap["rounds"]:
        pid, k = summ["proposal_id"], summ["round"]
        prop = next(x for x in snap["proposals"] if x["proposal_id"] == pid)
        lay = bool(prop.get("layout"))
        for p in persons:
            tt = next((t for t in turns if t["person"] == p and t["round"] == k), None)
            exp = [a["explicit_published"] for a in (tt["acts"] if tt else []) if a.get("explicit_published")]
            cur_exp = [x for x in exp if not x["stale"]]
            if cur_exp:
                cat, reason = cur_exp[-1]["choice"], None
            else:
                cat = "none"
                if tt is None:
                    reason = "no_turn"
                elif tt["p_status"] == "technical_failure":
                    reason = "p_technical_failure"
                elif tt["p_status"] == "no_utterance":
                    reason = "no_utterance"
                elif any((a.get("dropped") or {}).get("why") == "invalid_reaction_or_target" for a in tt["acts"]):
                    reason = "dropped_invalid"
                elif any(a.get("dropped") for a in tt["acts"]):
                    reason = "dropped_over_cap"
                elif exp:
                    reason = "stale_only"
                else:
                    reason = "no_reaction_field"
            interp = ("not_applicable_no_I" if not has_i else
                      [r for a in (tt["acts"] if tt else []) for r in (a.get("i_reactions") or []) if r["proposal_id"] == pid])
            e3 = end_by.get((k, p), {})
            seg, det, basis = timelines[p].get(pid, ("unknown", False, "proposal not found"))
            ei, er = rows_e.get((k, p), (None, {}))
            raw_fn = er.get("private_condition_ok")
            pstat = "no_layout" if not lay else "undeterminable" if not det else "satisfied" if raw_fn else "unsatisfied"
            obs.append({"person": p, "round": k, "turn": f"r{k}", "proposal_id": pid, "proposal_status": prop["status"], "has_layout": lay,
                        "explicit": cat, "explicit_none_reason": reason,
                        "explicit_event_ids": [a["event_id"] for a in (tt["acts"] if tt else []) if a.get("explicit_published")],
                        "interpreted": interp, "end_judgement": e3.get("end_value", summ["reactions"].get(p)),
                        "end_judgement_source": e3.get("source"), "end_judgement_event_id": e3.get("evidence_event_id"),
                        "end_judgement_basis": e3.get("basis"),
                        "private": {"status": pstat, "segment": seg, "determinable": det if lay else None, "basis": basis,
                                    "evaluation_fn_raw": raw_fn, "evaluation_row": ei},
                        "policy_violation": (pstat == "unsatisfied" and cat == "accept") if pstat in ("satisfied", "unsatisfied") else None,
                        "dialogue_end": (snap.get("end") or {}).get("end_status")})
    agg = M22.aggregate_observations(obs)
    agg["end_judgement_sources"] = {}
    for x in ends:
        agg["end_judgement_sources"][x["source"]] = agg["end_judgement_sources"].get(x["source"], 0) + 1
    explicit_all = {}
    for summ in snap["rounds"]:
        pid = summ["proposal_id"]
        o = [x for x in obs if x["proposal_id"] == pid]
        explicit_all[pid] = {"explicit_accept_all_same_pid": bool(o) and all(x["explicit"] == "accept" for x in o),
                             "end_judgement_all_accept": summ.get("all_accept_same_proposal")}
    o22 = o22_v2(full, snap, turns, condition, case_id, reading)
    return {"version": PROVENANCE_RULE["version"], "case_id": case_id, "condition": condition, "paths": paths, "turns": turns,
            "explicit_reactions": explicit_rows, "i_reactions": i_rows, "end_judgements": ends, "late_reactions": late,
            "observations": obs, "aggregate": agg, "all_accept_by_proposal": explicit_all,
            "dialogue_end": snap.get("end"), "timeline_evidence": evidence, "o22": o22, "rerequests": rerequest_reading(reading),
            "not_evaluated": {"p_represents_wishes_and_concessions_faithfully": "not evaluated automatically (separate from the policy check)"}}


def _same_record_recovered(store, person, op, target):
    if op == "withdraw_hard_limit":
        return not any(r["owner"] == person and r["status"] == "active" and target_key(r["components"]) == target
                       for r in store["hard_limits"].values())
    table = {"add_wish": "wishes", "add_hard_limit": "hard_limits", "add_accept_cond": "accept_conds"}[op]
    return any(r["owner"] == person and r["status"] == "active" and target_key(r["components"]) == target for r in store[table].values())


def o22_v2(full, snap, turns, condition, case_id, reading):
    if condition == "FH":
        return {"version": O22_RULE["version"], "applicable": False, "status": "not_applicable",
                "reason": "FH has no I; same-wish-record recovery is evaluated only for RG", "items": [], "n_nonok": 0, "opportunities": 0,
                "evaluable_opportunities": 0, "no_next_turn": 0, "recovery_rate": "not_applicable"}
    rd = {r["event_id"]: r for r in reading["rows"] if r["kind"] == "utterance"}
    gold = M22._gold_by_text(case_id)
    items = []
    for e in snap["events"]:
        ev = e.get("event") or {}
        it = e.get("interpretation") or {}
        if it.get("outcome") not in NONOK_I:
            continue
        p, eid = ev.get("speaker"), ev.get("event_id")
        ti = next((t for t in turns if any(a.get("event_id") == eid for a in t["acts"])), None)
        later = [t for t in turns if t["person"] == p and ti is not None and t["turn_index"] > ti["turn_index"]]
        msg = it.get("clarification") if it.get("outcome") == "clarification" else it.get("not_applied_meaning")
        shown = any(bool(msg and msg in canon(full["p_turns"][t["turn_index"]]["p_input"]["public"])) or
                    '"outcome"' in canon(full["p_turns"][t["turn_index"]]["p_input"]["public"]) for t in later)
        r0 = rd.get(eid) or {"reader_outcome": "not_read", "reader_ops": []}
        rec_ops = [o for o in r0["reader_ops"] if o["op"] in RECOVERABLE_OPS and o.get("target") is not None]
        if rec_ops:
            evidence = "evaluable"
        elif r0["reader_outcome"] in ("ok", "no_text"):          # 読めたが記録すべき内容が無い（反応だけ等）
            evidence = "not_applicable_nothing_to_record"
        else:                                                     # 確認・未対応・照合なし・再構成不可: 意味を確定できない
            evidence = "undeterminable_insufficient_evidence"
        later_rows = [r for r in reading["rows"] if r["kind"] == "utterance" and r["speaker"] == p and r["seq"] > r0.get("seq", 10 ** 9)]
        if not later:
            rereq = recov = "no_next_turn"
        elif evidence != "evaluable":
            rereq = recov = evidence
        else:
            rereq = any(_reads(r, o["op"], o["target"]) for r in later_rows for o in rec_ops)
            recov = all(_same_record_recovered(snap["store"], p, o["op"], o["target"]) for o in rec_ops)
        g = gold.get((p, ev.get("text")))
        gold_ops = [o["op"] for o in g if o["op"] in RECOVERABLE_OPS] if g else None
        items.append({"event_id": eid, "person": p, "text": ev.get("text"), "i_outcome": it.get("outcome"),
                      "failure_class": (it.get("failure") or {}).get("final_class"), "i_message": msg, "shown_to_p": shown,
                      "next_turn": later[0]["tag"] if later else None, "opportunity": bool(later),
                      "reader_outcome": r0["reader_outcome"], "reader_recoverable_ops": rec_ops, "evidence": evidence,
                      "later_utterances": [{"event_id": r["event_id"], "text": r["text"], "reader_ops": r["reader_ops"]} for r in later_rows],
                      "spontaneous_rerequest": rereq, "record_recovered": recov,
                      "crosscheck_gold_v1": {"gold_ops": gold_ops, "note": "v2.2 rule (gold of the script text); kept as a cross-check"},
                      "human_check": "未照合"})
    wd = {}
    for key, spec in CONDITION_TIMELINE["cases"].items():
        cid, person = key.split(":")
        if cid != case_id:
            continue
        w = spec["evidence"]["withdrawal"]
        rows = [r for r in reading["rows"] if r["kind"] == "utterance" and r["speaker"] == person and _reads(r, w["op"], w["target"])]
        if not rows:
            wd[person] = {"occurred_in_reading": False, "note": "no withdrawal read in the published utterances; its recovery is not observable (not 0)"}
        else:
            e = next(x for x in snap["events"] if (x.get("event") or {}).get("event_id") == rows[0]["event_id"])
            it = e.get("interpretation") or {}
            wd[person] = {"occurred_in_reading": True, "event_id": rows[0]["event_id"], "i_outcome": it.get("outcome"),
                          "recorded_by_i": w["op"] in (it.get("applied_ops") or []),
                          "same_record_state_at_end": "withdrawn" if _same_record_recovered(snap["store"], person, w["op"], w["target"]) else "active"}
    opp = [x for x in items if x["opportunity"]]
    ev_opp = [x for x in opp if x["evidence"] == "evaluable"]
    rec = [x for x in ev_opp if x["record_recovered"] is True]
    return {"version": O22_RULE["version"], "applicable": True, "items": items, "n_nonok": len(items), "opportunities": len(opp),
            "no_next_turn": len(items) - len(opp), "evaluable_opportunities": len(ev_opp),
            "undeterminable_insufficient_evidence": sum(1 for x in opp if x["evidence"] == "undeterminable_insufficient_evidence"),
            "not_applicable_nothing_to_record": sum(1 for x in opp if x["evidence"] == "not_applicable_nothing_to_record"),
            "withdrawal": wd, "recovery_rate": (f"{len(rec)}/{len(ev_opp)}" if ev_opp else "not_evaluated"),
            "zero_opportunities": not opp,
            "note": "I output is not shown to P in either condition (provisional setting). Same-wish-record recovery: RG only"}


# ------------------------------------------------------------------ 共有台帳の行（試行ID つき）と再開時の照合・反映
class LedgerTransport23:
    """共有台帳（llm_client.Ledger）へ試行ごとに1行。試行ID（予約ID）を call_id・attempt_id に書く。送信したのに実績の無い試行
    （usage 無し・通信失敗（4xx を含む）・送信口の一般例外）は、その試行の予約額を cost_reserved_usd として記録し、手元の留保と一致させる。"""

    def __init__(self, inner, ledger, phase, role, run_id, model_cfg, counter=None, crash_at=None, crash_pred=None):
        self.inner, self.ledger, self.phase, self.role, self.run_id, self.cfg = inner, ledger, phase, role, run_id, model_cfg
        self.name, self.real = getattr(inner, "name", "?"), getattr(inner, "real", False)
        self.sent, self.injected = inner.sent, inner.injected
        self.counter = counter if counter is not None else {"rows": 0}
        self.crash_at, self.crash_pred = crash_at, crash_pred
        self._att = None

    def set_attempt(self, ctx):
        self._att = dict(ctx)

    def _append(self, rec):
        with self.ledger.locked():
            self.ledger.append(rec)
        self.counter["rows"] += 1
        _checkpoint(self.crash_at, f"after_ledger_row:{self.counter['rows']}")
        if self.crash_pred and self.crash_pred(rec):
            raise SimulatedCrash(f"injected interruption after the ledger row of attempt {rec['attempt_id']} (before the local settle)")

    def send(self, request):
        att, self._att = self._att or {}, None
        model, out_cap = self.cfg["model"], self.cfg["max_completion_tokens"]
        ub = IO.input_token_upper_bound(request)
        reserved = att.get("reserved_usd")
        if reserved is None:
            reserved = round(self.ledger.estimate_cost(model, ub, out_cap), 8)
        aid = att.get("attempt_id") or uuid.uuid4().hex[:12]
        m = att.get("meta") or {}
        rec = {"ts": IO.now_iso(), "call_id": aid, "attempt_id": aid, "ledger_row_rule": LEDGER_ROW_RULE["version"], "run_id": self.run_id,
               "phase": self.phase, "role": self.role, "model": model, "est_input_tokens": ub, "max_completion_tokens": out_cap,
               "worst_case_usd": reserved, "reasoning_effort": self.cfg.get("reasoning_effort"),
               "request_sha256": m.get("request_sha256") or IO.sha256_text(json.dumps(request, sort_keys=True, ensure_ascii=False)),
               "attempt": att.get("attempt"), "stage": m.get("stage"), "item_id": m.get("item_id"), "case_id": m.get("case_id"),
               "condition": m.get("condition"), "variant": m.get("variant"), "turn": m.get("turn"), "person": m.get("person"),
               "call_no": m.get("call_no")}
        t0 = time.perf_counter()
        try:
            resp = self.inner.send(request)
        except IO.TransportError as e:
            sent = e.kind != "not_configured"
            rec.update(status="error", error=f"{e.kind}: {e}"[:300], http_status=e.status, latency_ms=IO.elapsed_ms(t0), prompt_tokens=0,
                       completion_tokens=0, cost_usd=0.0, sent=sent, billing_unknown=sent)
            if sent:
                rec.update(cost_reserved_usd=reserved, output_tokens_reserved=out_cap)
            else:
                rec["not_sent"] = True
            self._append(rec)
            raise
        except Exception as e:      # noqa: BLE001  送信口の想定外の例外: 手元と同じく予約額で留保
            rec.update(status="exception", error=f"{type(e).__name__}: {e}"[:300], latency_ms=IO.elapsed_ms(t0), prompt_tokens=0,
                       completion_tokens=0, cost_usd=0.0, sent=True, billing_unknown=True, cost_reserved_usd=reserved,
                       output_tokens_reserved=out_cap)
            self._append(rec)
            raise
        u = resp.get("usage") or {}
        pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
        rec.update(status="ok", latency_ms=IO.elapsed_ms(t0), prompt_tokens=pt, completion_tokens=ct, sent=True,
                   reasoning_tokens=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                   cached_tokens=(u.get("prompt_tokens_details") or {}).get("cached_tokens"),
                   cost_usd=round(self.ledger.estimate_cost(model, pt, ct), 10), finish_reason=resp.get("finish_reason"),
                   response_model=resp.get("model"), content_chars=len(resp.get("text") or ""), billing_unknown=not pt)
        if not pt:
            rec.update(cost_reserved_usd=reserved, output_tokens_reserved=out_cap)
        self._append(rec)
        return resp


def ledger_lookup(ledger, run_id):
    def lookup(aid):
        if ledger is None:
            return None
        rows = [(i, r) for i, r in enumerate(ledger.records()) if r.get("run_id") == run_id and r.get("attempt_id") == aid]
        if not rows:
            return None
        i, r = rows[0]
        return {"prompt_tokens": r.get("prompt_tokens"), "completion_tokens": r.get("completion_tokens"),
                "billing_unknown": bool(r.get("billing_unknown")) or r.get("status") != "ok" or not r.get("prompt_tokens"),
                "not_sent": bool(r.get("not_sent")), "row_ref": {"line": i + 1, "status": r.get("status"), "n_rows_for_attempt": len(rows)}}
    return lookup


def reflect_uncertain(budget, ledger, run_id, journal, crash_at=None):
    done = []
    for u in budget.unreflected_uncertain():
        aid = u.get("attempt_id") or u["reservation_id"]
        if ledger is None:
            budget.mark_uncertain_reflected(aid, "not_applicable_no_shared_ledger")
            done.append({"attempt_id": aid, "how": "not_applicable_no_shared_ledger"})
            continue
        with ledger.locked():
            exist = [r for r in ledger.records() if r.get("run_id") == run_id and r.get("attempt_id") == aid]
            if exist:
                how = "row_already_present"
            else:
                m = u.get("meta") or {}
                ledger.append({"ts": IO.now_iso(), "call_id": aid, "attempt_id": aid, "ledger_row_rule": LEDGER_ROW_RULE["version"],
                               "run_id": run_id, "phase": REAL_PHASE, "role": m.get("role"), "model": u["model"],
                               "status": "uncertain_interrupted", "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0,
                               "cost_reserved_usd": u["reserved_usd"], "output_tokens_reserved": u["reserved_output_tokens"],
                               "request_sha256": m.get("request_sha256"), "stage": m.get("stage"), "case_id": m.get("case_id"),
                               "condition": m.get("condition"), "variant": m.get("variant"), "item_id": m.get("item_id"),
                               "billing_unknown": True,
                               "note": "send interrupted in flight; send / billing unknown; held once at the reservation; not resent"})
                how = "row_appended"
        _checkpoint(crash_at, "after_ledger_reflection_before_mark")
        budget.mark_uncertain_reflected(aid, how)
        journal.append("BUDGET", "uncertain_attempt_reflected", attempt_id=aid, how=how)
        done.append({"attempt_id": aid, "how": how})
    return done


# ------------------------------------------------------------------ 段階Aの本体 v2.3
def stage_a_core23(base, budget, tf, targets, cases, a2_plan=None, resume=False, keep=None, ledger_hook=None, crash_at=None, canary=CANARY,
                   ledger=None, run_id=None):
    """v2.2 と同じ流れ（A1 → A2 予定順、再実行は一時的な通信失敗で終わった対話だけ全体で最大1回）。v2.3: 枠は判断の記録そのもの、
    再開時は試行IDで共有台帳を照合（確定実績は回収・不明は一度だけ留保）、留保の台帳反映は冪等。ledger_hook は互換のため受けるが使わない。"""
    journal = M22.Journal(base / "stage_journal.jsonl")
    if journal.path.exists() and not resume:
        raise SystemExit(f"{journal.path} exists; resume the same run instead (caps and ledger start cannot change)")
    n_res = 1 + sum(1 for e in journal.events() if e["unit"] == "RUN" and e["event"] == "resumed") if resume else 0
    tag = f"_resume{n_res}" if resume else ""
    res = {"tag": tag, "A1": None, "A2": [], "reruns": [], "rerun_decisions": [], "interrupted": [], "not_run": [],
           "uncertain_attempts_held_now": [], "recovered_attempts_now": [], "ledger_reflection_now": [], "_keep": {},
           "process": "resume" if resume else "first"}
    run_id = run_id or base.name
    if resume:
        journal.append("RUN", "resumed", n=n_res, resume_rule=RESUME_RULE["version"])
        rec = budget.reconcile_open_on_resume(ledger_lookup(ledger, run_id))
        for x in rec["recovered_actual"]:
            journal.append("BUDGET", "attempt_recovered_actual", attempt_id=x["attempt_id"], cost_usd=x.get("cost_usd"),
                           source_row=x.get("source_row"))
        for x in rec["recovered_held"]:
            journal.append("BUDGET", "attempt_recovered_held", attempt_id=x["attempt_id"], held_usd=x.get("held_usd"),
                           source_row=x.get("source_row"))
        for u in rec["uncertain_new"]:
            journal.append("BUDGET", "uncertain_attempt_held", attempt_id=u["attempt_id"], reserved_usd=u["reserved_usd"], meta=u["meta"])
        res["uncertain_attempts_held_now"] = rec["uncertain_new"]
        res["recovered_attempts_now"] = rec["recovered_actual"] + rec["recovered_held"]
        _checkpoint(crash_at, "after_local_hold")
        res["ledger_reflection_now"] = reflect_uncertain(budget, ledger, run_id, journal, crash_at)
    else:
        journal.append("RUN", "started", rerun_rule=RERUN_RULE["version"], resume_rule=RESUME_RULE["version"], attempt_rule=ATTEMPT_RULE["version"])
    res["A1"] = M22.a1_run22(base, budget, tf, targets, journal, resume, res)
    plan = a2_plan if a2_plan is not None else [(c, k) for c in A2_CASES for k in CONDITIONS]
    for cid, cond in plan:
        name = f"{cid}_{cond}"
        unit = f"A2:{name}"
        summ = M22._dialogue_unit(base, journal, unit, name,
                                  lambda: run_a2_dialogue23(base, cases[cid], cond, budget, tf=tf, canary=canary), budget, res, resume, "dialogue")
        if summ is None:
            continue
        res["A2"].append(summ)
        res["not_run"] += [dict(x, stage="A2", dialogue=name) for x in summ["not_run"]]
        _checkpoint(crash_at, f"after_main:{name}")
        decs = [e for e in journal.events() if e["unit"] == unit and e["event"] == "rerun_decision"]
        if not decs:
            used = [e for e in journal.events() if e["event"] == "rerun_decision" and e.get("decision") == "rerun"]
            elig = M22.rerun_eligible(summ)
            decision = "rerun" if elig and not used else "eligible_but_slot_used" if elig else "not_eligible"
            journal.append(unit, "rerun_decision", decision=decision, final_class=(summ["end_cause"] or {}).get("final_class"),
                           end=summ["end"], slot_rule=RERUN_RULE["version"], slot_consumed_by=used[0]["unit"][3:] if used else None)
            decs = [e for e in journal.events() if e["unit"] == unit and e["event"] == "rerun_decision"]
        dec = decs[-1]
        res["rerun_decisions"].append({"dialogue": name, "decision": dec["decision"], "final_class": dec.get("final_class"), "end": dec.get("end"),
                                       "slot_consumed_by": dec.get("slot_consumed_by")})
        if dec["decision"] != "rerun":
            continue
        _checkpoint(crash_at, f"between_decision_and_slot:{name}")
        if not any(e["unit"] == "RERUN_SLOT" and e["event"] == "consumed" and e.get("for_dialogue") == name for e in journal.events()):
            journal.append("RERUN_SLOT", "consumed", for_dialogue=name, derived_from="rerun_decision",
                           repaired=any(e["unit"] == "RUN" and e["event"] == "resumed" for e in journal.events()) and resume)
        _checkpoint(crash_at, f"before_rerun:{name}")
        rr = M22._dialogue_unit(base, journal, f"{unit}_rerun1", name + "_rerun1",
                                lambda: run_a2_dialogue23(base, cases[cid], cond, budget, tf=tf, tag="_rerun1", canary=canary),
                                budget, res, resume, "rerun")
        if rr is not None:
            rr["rerun_of"] = name
            res["reruns"].append(rr)
            res["not_run"] += [dict(x, stage="A2_rerun", dialogue=name + "_rerun1") for x in rr["not_run"]]
            _checkpoint(crash_at, f"after_rerun:{name}")
    if keep is not None:
        keep.update({k: v for k, v in res["_keep"].items()})
    res.pop("_keep")
    res["rerun_slot_check"] = {"rerun_decisions_with_rerun": sum(1 for e in journal.events() if e["event"] == "rerun_decision"
                                                                 and e.get("decision") == "rerun"),
                               "rerun_units_started": sorted({e["unit"] for e in journal.events() if e["event"] == "started"
                                                              and e["unit"].endswith("_rerun1")})}
    res["payload_audit"] = R21.payload_audit(base)
    res["canary_audit"] = M22.canary_audit(base, canary)
    res["reaction_aggregate"] = M22.reaction_aggregate(base, [s["dialogue"] for s in res["A2"]])
    res["budget"] = budget.summary()
    res["journal_events"] = len(journal.events())
    jdump(res, base / f"stage_results{tag or '_first'}.json")
    return res


# ------------------------------------------------------------------ 試行単位の照合（予約・送信記録・共有台帳）
ACTUAL_KINDS = ("actual", "recovered_actual")
HELD_KINDS = ("held", "recovered_held", "uncertain_held")


def attempt_reconciliation(base, budget_state_path, ledger=None, run_id=None, stage_results=None):
    st = _load(budget_state_path)
    settled = st.get("settled", {})
    unc = {u.get("attempt_id") or u["reservation_id"]: u for u in st.get("uncertain", [])}
    calls = {}
    for f in sorted(base.rglob("calls.jsonl")):
        for r in _jsonl(f):
            if r.get("status") in ("received", "transport_error", "exception") and r.get("attempt_id"):
                calls.setdefault(r["attempt_id"], []).append({"file": str(f.relative_to(base)), "status": r["status"], "attempt": r.get("attempt"),
                                                              "request_sha256": r.get("request_sha256")})
    lrows = {}
    if ledger is not None:
        for i, r in enumerate(ledger.records()):
            if r.get("run_id") == run_id:
                lrows.setdefault(r.get("attempt_id"), []).append(dict(r, _line=i + 1))
    per = []
    for aid in sorted(set(settled) | set(unc) | set(st["open"])):
        s = settled.get(aid) or {}
        kind = s.get("kind") or ("open" if aid in st["open"] else "uncertain_held")
        if kind in ("released_not_sent", "recovered_not_sent"):
            continue
        local_usd = (s.get("cost_usd") or 0.0) + (s.get("held_usd") or 0.0)
        local_out = (s.get("completion_tokens") or 0) if kind in ACTUAL_KINDS else (s.get("reserved_output_tokens") or 0) if kind in HELD_KINDS else 0
        lr = lrows.get(aid, [])
        cr = calls.get(aid, [])
        row = {"attempt_id": aid, "kind": kind, "role": (s.get("meta") or {}).get("role"), "stage": (s.get("meta") or {}).get("stage"),
               "dialogue": "_".join(str(x) for x in ((s.get("meta") or {}).get("case_id"), (s.get("meta") or {}).get("condition"))
                                    if x) + ("" if (s.get("meta") or {}).get("variant") in (None, "main") else (s.get("meta") or {}).get("variant")),
               "request_sha256": (s.get("meta") or {}).get("request_sha256"), "local_usd": round(local_usd, 10), "local_output_tokens": local_out,
               "n_send_records": len(cr), "send_record": ("present" if len(cr) == 1 else "duplicate" if len(cr) > 1 else
                                                          "missing_recovered_from_ledger" if kind == "recovered_actual" or kind == "recovered_held"
                                                          else "missing_in_flight" if kind == "uncertain_held" else "missing")}
        if ledger is not None:
            lu = sum((r.get("cost_usd") or 0.0) + (r.get("cost_reserved_usd") or 0.0) for r in lr)
            lo = sum((r.get("completion_tokens") or 0) + (r.get("output_tokens_reserved") or 0) for r in lr)
            row.update(n_ledger_rows=len(lr), ledger_lines=[r["_line"] for r in lr], ledger_status=[r.get("status") for r in lr],
                       ledger_usd=round(lu, 10), ledger_output_tokens=lo, usd_match=abs(lu - local_usd) < 1e-8, output_match=lo == local_out)
        per.append(row)
    groups = {}
    for r in per:
        groups.setdefault(r["request_sha256"], []).append(r["attempt_id"])
    same_body = [{"request_sha256": k, "attempt_ids": v, "distinct": len(set(v)) == len(v),
                  "each_has_one_ledger_row": all(next(x for x in per if x["attempt_id"] == a).get("n_ledger_rows", 1) == 1 for a in v)}
                 for k, v in groups.items() if len(v) > 1]
    caps = st["caps"]
    committed = st["spent_usd"] + st["held_usd"] + sum(o["usd"] for o in st["open"].values())
    tot = {"local": {"attempts": st["attempts"], "spent_usd": round(st["spent_usd"], 10), "held_usd": round(st["held_usd"], 10),
                     "usd": round(st["spent_usd"] + st["held_usd"], 10), "output_tokens": st["output_tokens"], "open": len(st["open"]),
                     "uncertain": len(unc), "by_kind": {}},
           "remaining_caps": {"usd": round(caps["approved_usd"] - committed, 8), "attempts": caps["max_attempts"] - st["attempts"],
                              "output_tokens": caps["max_output_tokens"] - st["output_tokens"]}}
    for r in per:
        tot["local"]["by_kind"][r["kind"]] = tot["local"]["by_kind"].get(r["kind"], 0) + 1
    checks = {"attempt_rows_equal_budget_attempts": len(per) == st["attempts"],
              "sum_local_usd_equals_budget": abs(sum(r["local_usd"] for r in per) - (st["spent_usd"] + st["held_usd"])) < 1e-8,
              "sum_local_output_equals_budget": sum(r["local_output_tokens"] for r in per) == st["output_tokens"],
              "no_duplicate_send_records": all(r["n_send_records"] <= 1 for r in per),
              "send_record_missing_only_for_recovered_or_in_flight": all(r["send_record"] in ("present", "missing_recovered_from_ledger",
                                                                                              "missing_in_flight") for r in per),
              "no_open_reservations": not st["open"]}
    if ledger is not None:
        all_rows = [r for v in lrows.values() for r in v]
        tot["ledger"] = {"rows": len(all_rows), "rows_without_attempt_id": len(lrows.get(None, [])),
                         "cost_usd": round(sum(r.get("cost_usd") or 0.0 for r in all_rows), 10),
                         "reserved_usd": round(sum(r.get("cost_reserved_usd") or 0.0 for r in all_rows), 10),
                         "usd": round(sum((r.get("cost_usd") or 0.0) + (r.get("cost_reserved_usd") or 0.0) for r in all_rows), 10),
                         "output_tokens": sum((r.get("completion_tokens") or 0) + (r.get("output_tokens_reserved") or 0) for r in all_rows),
                         "by_status": {}}
        for r in all_rows:
            tot["ledger"]["by_status"][r.get("status")] = tot["ledger"]["by_status"].get(r.get("status"), 0) + 1
        sent_rows = [r for r in all_rows if not r.get("not_sent")]
        checks.update(each_attempt_exactly_one_ledger_row=all(r["n_ledger_rows"] == 1 for r in per),
                      no_ledger_row_without_local_attempt=set(k for k, v in lrows.items() if any(not x.get("not_sent") for x in v))
                      <= {r["attempt_id"] for r in per},
                      per_attempt_usd_and_output_match=all(r["usd_match"] and r["output_match"] for r in per),
                      totals_attempts_equal=len(sent_rows) == st["attempts"],
                      totals_usd_equal=abs(tot["ledger"]["usd"] - (st["spent_usd"] + st["held_usd"])) < 1e-8,
                      totals_output_equal=tot["ledger"]["output_tokens"] == st["output_tokens"])
    if stage_results is not None:
        tot["not_run"] = {"n": len(stage_results.get("not_run", [])),
                          "by_kind": {}}
        for x in stage_results.get("not_run", []):
            tot["not_run"]["by_kind"][x.get("kind")] = tot["not_run"]["by_kind"].get(x.get("kind"), 0) + 1
    checks["all"] = all(v for k, v in checks.items())
    return {"rule": ATTEMPT_RULE["version"], "per_attempt": per, "same_body_groups": same_body, "totals": tot, "checks": checks}


# ------------------------------------------------------------------ 実 API の分岐（承認記録・実行許可・設計 v3 が揃わないと始まらない）
def real_caps(approval, prices):
    return M22.real_caps(approval, prices)


def run_stage_a_real23(base, approval_path, run_id, design_sha256, ledger, http_fn=None, headers_fn=None, targets=None, a2_plan=None,
                       resume=False, crash_at=None, crash_pred=None):
    real = IO.ApprovalGatedChatTransport(approval_path, run_id, design_sha256, http_fn=http_fn, headers_fn=headers_fn)
    ap = real.approval
    if ap["model"] != MODEL_CFG["model"]:
        raise IO.NotApproved(f"approved model {ap['model']} differs from the runner model {MODEL_CFG['model']}")
    if base.exists() and not resume:
        raise SystemExit(f"{base} exists; use --resume to continue the same run (caps and ledger start cannot change)")
    base.mkdir(parents=True, exist_ok=True)
    caps = real_caps(ap, ledger.cfg["pricing_per_1m"])
    budget = IO.BudgetGuard(base / "budget" / "budget_state.json", caps, ledger_totals_fn=ledger.totals)
    record_run(base, " ".join(sys.argv), {"approval_sha256": sha(Path(approval_path)), "approval_file": str(approval_path), "run_id": run_id,
                                         "design_sha256": design_sha256, "targets_sha256": sha(TARGETS_PATH), "model_cfg": MODEL_CFG,
                                         "act_cap": ACT_CAP, "transport": real.name, "ledger_phase": REAL_PHASE, "resume": resume,
                                         "api_calls_real": None, "ledger_at_start": ledger.totals()["cost_usd"]},
               tag=time.strftime("_resume_%Y%m%d_%H%M%S") if resume else "")
    counter = {"rows": 0}

    def tf(role, responder, faults, label=None):
        assert not faults, "no fault injection on the real branch"
        return LedgerTransport23(R21.CountingTransport(real), ledger, REAL_PHASE, role, run_id, MODEL_CFG, counter=counter, crash_at=crash_at,
                                 crash_pred=crash_pred)

    t_all = time.time()
    targets = targets if targets is not None else _load(TARGETS_PATH)["A1"]["items"]
    cases = {c["case_id"]: c for c in CASES.cases()}
    res = stage_a_core23(base, budget, tf, targets, cases, a2_plan=a2_plan, resume=resume, crash_at=crash_at, ledger=ledger, run_id=run_id)
    res.update(run_id=run_id, transport=real.name, ledger_records_for_run=sum(1 for r in ledger.records() if r.get("run_id") == run_id),
               elapsed_sec=round(time.time() - t_all, 1),
               note="stage A is a connection diagnostic (dev utterances / cases). Not the main comparison, not user-role fidelity, not effectiveness")
    jdump(res, base / f"results{res['tag'] or '_first'}.json")
    return res


def design_manifest():
    srcs = [p for p in untracked_source_files() if not p.name.startswith("test_")]
    return {"manifest_version": "stage-a-design-manifest-v3", "plan_sha256": sha(PLAN_PATH), "targets_sha256": sha(TARGETS_PATH),
            "targets_path": str(TARGETS_PATH.relative_to(ROOT)),
            "prompts_sha256": {k: IO.sha256_text(v) for k, v in PR.PROMPTS.items()}, "prompt_version": CP.PROMPT_DRAFT_VERSION,
            "versions": {k: getattr(CP, k) for k in dir(CP) if k.endswith("_VERSION")}, "model_cfg": copy.deepcopy(MODEL_CFG), "act_cap": ACT_CAP,
            "max_attempts_per_call": 2, "rerun_rule": RERUN_RULE, "resume_rule": RESUME_RULE, "attempt_rule": ATTEMPT_RULE,
            "ledger_row_rule": LEDGER_ROW_RULE, "reservation": RESERVATION, "provenance_rule": PROVENANCE_RULE, "eval_reading": EVAL_READING,
            "condition_timeline": CONDITION_TIMELINE, "o22_rule": O22_RULE, "canary": CANARY, "provisional": PROVISIONAL_A,
            "a2": {"cases": list(A2_CASES), "conditions": list(CONDITIONS), "repeats": 1, "plan_order": [f"{c}_{k}" for c in A2_CASES for k in CONDITIONS]},
            "a1": {"n_items": 36, "repeats": 1}, "ledger_phase": REAL_PHASE, "evaluation_policy": dict(DEFAULT_POLICY),
            "stage": "A only (stage B rules, indicators and cases are fixed with the user after A; B's cost is a separate approval)",
            "source_sha256": {str(p.relative_to(BACK)): sha(p) for p in srcs},
            "tracked_dependency_sha256": {str(p.relative_to(ROOT)): sha(p) for p in R21.tracked_dependency_files()}}


def current_design_sha256():
    if not MANIFEST_PATH.exists():
        return None
    saved = _load(MANIFEST_PATH)
    return sha(MANIFEST_PATH) if canon(saved) == canon(design_manifest()) else None


def cmd_stagea_real(args):
    from plaza_backend.config import ledger_path
    from plaza_backend.llm_client import Ledger
    design = current_design_sha256()
    if design is None:
        raise SystemExit("not approved: the stage A design manifest v3 is missing or differs from the current files; re-run `estimate` "
                         "and get a new approval")
    cfg = load_config()
    ledger = Ledger(ledger_path(cfg), cfg["api"])
    try:
        res = run_stage_a_real23(OUT / "stagea_real" / args.run_id, args.approval, args.run_id, design, ledger, resume=args.resume)
    except IO.NotApproved as e:
        raise SystemExit(f"not approved: {e}")
    print(json.dumps({k: res[k] for k in ("run_id", "ledger_records_for_run", "budget")}, ensure_ascii=False))


# ------------------------------------------------------------------ 偽 HTTP（実送信と同じ分岐を通すため。実 API 0）
def _scene_index():
    """送信形（compact）の場面 → 公開の場面全体。A1 の各発話の場面と A2 の開発例。"""
    idx = {}
    cands = [R.build_scene_public(c) for c in CASES.cases()]
    if TARGETS_PATH.exists():
        cands += [it["i_input"]["scene_public"] for it in _load(TARGETS_PATH)["A1"]["items"]]
    for sp in cands:
        idx.setdefault(canon(compact_role_input({"scene_public": sp})["scene_public"]), sp)
    return idx


def make_fake_http(fail_g=(), crash_on_send=None, g_invalid_first=(), completion_tokens=40):
    """prefix_v2_2/prefix_demo.py と同じ偽 HTTP（P・FH）に I（規則の読み取り器）を加えたもの。g_invalid_first: その例の FH の最初の
    応答だけ不正 JSON（同じ本文の再試行を起こす）。"""
    cases = {c["case_id"]: c for c in CASES.cases()}
    sp = {k: R.build_scene_public(cases[k]) for k in A2_CASES}
    r_g = {k: R21.fake_fh_responder(v) for k, v in sp.items()}
    r_p = {(k, p): R21.fake_p_responder(cases[k], p) for k in sp for p in cases[k]["public"]["persons"]}
    sidx = _scene_index()
    st = {"n": 0, "g_fail": {k: 0 for k in sp}, "g_invalid": {k: 0 for k in sp}, "by_role": {}}

    def http(url, headers, payload, timeout):
        st["n"] += 1
        system, content = payload["messages"][0]["content"], payload["messages"][1]["content"]
        role = next(k for k, v in PR.PROMPTS.items() if v == system)
        st["by_role"][role] = st["by_role"].get(role, 0) + 1
        case = "d3_partial" if "bench#3" in content else "d4_hard_withdraw"
        if crash_on_send and st["n"] == crash_on_send:
            raise SimulatedCrash(f"in flight at send {st['n']} (before any ledger write)")
        if role == "G_full_history" and case in fail_g and st["g_fail"][case] < 2:
            st["g_fail"][case] += 1
            raise TimeoutError("timed out (injected)")
        if role == "G_full_history" and case in g_invalid_first and st["g_invalid"][case] < 1:
            st["g_invalid"][case] += 1
            text = "{not json"
        elif role == "P":
            text = r_p[(case, json.loads(content)["person_id"])](payload, st["n"])
        elif role == "G_full_history":
            text = r_g[case](payload, st["n"])
        else:
            inp = json.loads(content)
            full_sp = sidx.get(canon(inp["scene_public"])) or sp[case]
            text = R21.fake_i_responder(full_sp)(payload, st["n"])
        return {"id": f"fakehttp-{st['n']}", "model": payload["model"], "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": IO.estimate_input_tokens(payload), "completion_tokens": completion_tokens}}
    return http, st


def fake_approval(d, run_prefix, design="d" * 64):
    a = {"approved_usd": 10.0, "approved_by": "fake-check (not an approval)", "approved_at": "2026-12-07", "quote": "fake run for the v2.3 check",
         "run_id_prefix": run_prefix, "design_sha256": design, "ledger_at_approval_usd": 0.0, "max_attempts": 294,
         "max_output_tokens_total": 294000, "model": MODEL_CFG["model"]}
    p = d / "approval_fake.json"
    p.write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")
    return p


def _totals(base, ledger, rid):
    """prefix_demo.totals と同じ形（修正前後で同じ列を比べる）。"""
    st = _load(base / "budget" / "budget_state.json")
    rows = [r for r in ledger.records() if r.get("run_id") == rid]
    j = _jsonl(base / "stage_journal.jsonl")
    return {"local": {"attempts": st["attempts"], "spent_usd": round(st["spent_usd"], 6), "held_usd": round(st["held_usd"], 6),
                      "output_tokens": st["output_tokens"], "open": len(st["open"]), "uncertain": len(st.get("uncertain", []))},
            "ledger": {"rows": len(rows), "cost_usd": round(sum(r.get("cost_usd") or 0 for r in rows), 6),
                       "reserved_usd": round(sum(r.get("cost_reserved_usd") or 0 for r in rows), 6),
                       "output_tokens": sum((r.get("completion_tokens") or 0) + (r.get("output_tokens_reserved") or 0) for r in rows),
                       "by_status": {s: sum(1 for r in rows if r.get("status") == s) for s in sorted({r.get("status") for r in rows})}},
            "reruns_in_journal": [e["unit"] for e in j if e["event"] == "started" and e["unit"].endswith("_rerun1")],
            "rerun_decisions": [(e["unit"], e["decision"]) for e in j if e["event"] == "rerun_decision"],
            "slot_records": sum(1 for e in j if e["unit"] == "RERUN_SLOT")}


def real_branch_scenario(d, name, procs, plan, targets=None):
    """procs: [(label, {"http": kwargs for make_fake_http, "crash_at": set, "crash_pred": fn})]。各プロセスは run_stage_a_real23 を
    一時台帳で呼ぶ（2番目以後は再開）。戻り値に各プロセス後の合計・試行単位の照合を残す。"""
    from plaza_backend.llm_client import Ledger
    dd = d / name
    if dd.exists():
        shutil.rmtree(dd)
    dd.mkdir(parents=True)
    ledger = Ledger(dd / "ledger_temp.jsonl", load_config()["api"])
    rid = f"s2v23-fake-{name}"
    ap = fake_approval(dd, "s2v23-fake-")
    base = dd / "run"
    log = []
    old_env = os.environ.get("PLAZA_STEP2_REAL_API")
    os.environ["PLAZA_STEP2_REAL_API"] = rid
    try:
        for k, (label, spec) in enumerate(procs):
            http, hst = make_fake_http(**spec.get("http", {}))
            t0 = time.time()
            res = None
            try:
                res = run_stage_a_real23(base, ap, rid, "d" * 64, ledger, http_fn=http, headers_fn=lambda: {"Content-Type": "application/json"},
                                         targets=targets if targets is not None else [], a2_plan=plan, resume=k > 0,
                                         crash_at=spec.get("crash_at"), crash_pred=spec.get("crash_pred"))
                out = "completed"
            except SimulatedCrash as e:
                out = f"crashed: {e}"
            rec = attempt_reconciliation(base, base / "budget" / "budget_state.json", ledger, rid, stage_results=res)
            log.append({"process": k + 1, "label": label, "outcome": out, "http_sends": hst["n"], "sends_by_role": hst["by_role"],
                        "elapsed_sec": round(time.time() - t0, 2), "after": _totals(base, ledger, rid),
                        "reconciliation_checks": rec["checks"], "reconciliation_totals": rec["totals"],
                        "recovered_now": (res or {}).get("recovered_attempts_now"), "uncertain_now": (res or {}).get("uncertain_attempts_held_now"),
                        "ledger_reflection_now": (res or {}).get("ledger_reflection_now"), "interrupted": (res or {}).get("interrupted"),
                        "not_run": (res or {}).get("not_run"), "rerun_slot_check": (res or {}).get("rerun_slot_check")})
            jdump(rec, dd / f"attempt_reconciliation_after_process{k + 1}.json")
    finally:
        if old_env is None:
            os.environ.pop("PLAZA_STEP2_REAL_API", None)
        else:
            os.environ["PLAZA_STEP2_REAL_API"] = old_env
    out = {"scenario": name, "plan": plan, "processes": log, "dir": _rel(dd), "abs_dir": str(dd), "run_id": rid,
           "note": "real-branch runner (run_stage_a_real23 + LedgerTransport23) with a fake HTTP function and a temporary ledger; no real API"}
    jdump(out, dd / "scenario_result.json")
    return out


# ------------------------------------------------------------------ plan（実行前に保存）
def cmd_plan(args):
    if PLAN_PATH.exists() and not args.force:
        raise SystemExit(f"{PLAN_PATH} exists (frozen before the runs); use --force only for a new version")
    pre = _load(PREFIX_SUMMARY) if PREFIX_SUMMARY.exists() else None
    plan = {
        "version": "checks-plan-v2.3", "saved_at": now_iso(), "status": "saved before the v2.3 runs (expected values fixed here)",
        "scope": "free checks only (fake transport / fake HTTP, temporary ledgers, PLAZA_API_DISABLED=1). Not LLM performance, user-role "
                 "fidelity, or FH vs RG",
        "targets": {"path": str(TARGETS_PATH.relative_to(ROOT)), "sha256": sha(TARGETS_PATH), "note": "unchanged from v2.2 (A1 36 + A2 4)"},
        "rules": {"rerun": RERUN_RULE, "resume": RESUME_RULE, "attempt": ATTEMPT_RULE, "ledger_row": LEDGER_ROW_RULE, "reservation": RESERVATION,
                  "provenance": PROVENANCE_RULE, "eval_reading": EVAL_READING, "condition_timeline": CONDITION_TIMELINE, "o22": O22_RULE,
                  "canary": CANARY, "provisional_stage_a": PROVISIONAL_A},
        "pre_fix_evidence": {"path": str(PREFIX_SUMMARY.relative_to(ROOT)) if pre else None, "sha256": sha(PREFIX_SUMMARY) if pre else None,
                             "note": "v2.2 code (snapshot hashes checked), fake HTTP, temporary ledger"},
        "checks": [
            {"id": "PV1", "what": "P3 (d3 RG scenario of v2.2): old v2.2 table vs new table on the saved v2.2 raw records vs new table on a fresh "
                                  "v2.3 run, aligned by (person, round, proposal) with raw references",
             "expect": {"A_r1_P001_old": "end no_response, source explicit, evidence A-r2-1 (the error)",
                        "A_r1_P001_new_saved": "end no_response, source system, evidence event empty (basis reconstructed_event_window)",
                        "A_r1_P001_new_fresh": "end no_response, source system, evidence empty (basis round_record)",
                        "late": "A-r2-1 listed as a late acceptance of P001 (round 2 event), counted for neither round",
                        "explicit_none_reasons": "unchanged from v2.2 (A r1 dropped_over_cap, A r2 stale_only, B r1 dropped_invalid, ...)",
                        "other_rows": "new saved == new fresh for every (person, round) on value and source"}},
            {"id": "PV2", "what": "act map with a non-public middle act: d4 RG round 1 person A acts = [text '考えさせて', reaction 'maybe' only "
                                  "(no text), 'これでいい' + accept P001 (no layout)]",
             "expect": {"new": "act0 -> A-r1-1 public; act1 -> none (no_public_content, reaction dropped invalid); act2 -> A-r1-3 public, "
                               "explicit choice rolled back nothing_to_accept",
                        "old_rule": "act1 -> A-r1-3 (wrong), act2 -> none",
                        "reconstruction_from_saved": "the same as new (id pattern); a turn whose ids do not follow the pattern -> 判定不能"}},
            {"id": "PV3", "what": "evaluator reading on the saved v2.1 d4 dialogues (FH, RG, RG faults) and B time segments; variants of the "
                                  "saved RG record: B's initial and withdrawal utterances replaced by unrelated wishes; replaced by "
                                  "unreadable text",
             "expect": {"saved": "initial and withdrawal read for B in all three; P001 (no layout) no_layout; P002 after_withdrawal "
                                 "determinable; reading agrees with the script-text cross-check",
                        "replaced": "every B observation with a layout undeterminable (no initial hard limit read)",
                        "unreadable": "undeterminable with reason 'insufficient evidence'",
                        "o22": "FH not_applicable; RG faults: items with evidence classes; recovery evaluated only on evaluable opportunities"}},
            {"id": "M1", "what": "main stage A fake (A1 36 + A2 4, fake transport) via stage_a_core23",
             "expect": "36 rows; 4 dialogues; no rerun; payload audit pass; not_run 0; end_judgement sources from round records"},
            {"id": "C1", "what": "canary per role (own P, same-case other P, other-case P, support I, support FH)",
             "expect": "own P detected >= 1 of its bodies; others 0 detected; complete"},
            {"id": "M2", "what": "real-branch runner (run_stage_a_real23 + LedgerTransport23) with fake HTTP and a temporary ledger, A1 36 + A2 4",
             "expect": "attempt reconciliation all true: one ledger row per attempt with the same attempt_id, per-attempt and total USD / "
                       "output tokens equal, no open reservation"},
            {"id": "L1", "what": "gap a: interruption between the rerun decision save and the slot record (d3 FH and d4 FH both G transient; "
                                 "same procedure as prefix gap_a), then resume",
             "expect": "1 rerun in total (d3 FH); d4 FH eligible_but_slot_used; RERUN_SLOT written once on resume (repaired); local == ledger",
             "pre_fix": "2 reruns (d3 and d4), 1 slot record"},
            {"id": "L2", "what": "gap b: interruption after the shared-ledger row of send 5, before the local settle; resume",
             "expect": "attempt recovered from the ledger at its actual (no uncertain row); local attempts == ledger rows; local USD == ledger "
                       "USD; output tokens equal",
             "pre_fix": "local 13 attempts held $0.020074 vs ledger 14 rows ($0.112864 + reserved $0.020074): double count"},
            {"id": "L3", "what": "gap c: interruption in flight at send 5 (no ledger row); resume interrupted after the local hold, before the "
                                 "ledger reflection; resume again; resume a third time (no-op). L3b: interruption after the reflection row "
                                 "and before the mark",
             "expect": "exactly one uncertain hold and one ledger row for that attempt; local == ledger; the no-op resume sends 0 and changes "
                       "no total; L3b: row_already_present, no duplicate row",
             "pre_fix": "local held $0.020074 / 1480 out vs ledger reserved 0 / 480 out: loss"},
            {"id": "L4", "what": "two eligible dialogues (d3 FH, d4 FH) with repeated resumes: P1 interrupted between decision and slot; P2 "
                                 "rerun interrupted after a ledger row; P3 completes; P4 no-op",
             "expect": "1 rerun decision 'rerun' and 1 rerun unit started in total; the rerun's interrupted attempt recovered at its actual; "
                       "d4 eligible_but_slot_used; reconciliation all true after every process; P4 sends 0"},
            {"id": "L5", "what": "same request body, separate legitimate attempts: d4 FH generator answers invalid JSON first, retried with "
                                 "the same body; interruption after the second attempt's ledger row; resume",
             "expect": "2 attempts share request_sha256 with distinct attempt_ids; the first settled actual from its own send, the second "
                       "recovered actual from its own ledger row; no hold; reconciliation all true"},
            {"id": "REG", "what": "v2.2 scenarios (R1 causes, R2 two eligible, S1-S4 interruptions, B1 caps, B2 holds, P3) on core23",
             "expect": "the v2.2 ok flags and decisions unchanged"},
            {"id": "CHK", "what": "v2.1 checks A-D with the v2.3 library", "expect": "same pass/fail as v2.1/v2.2"},
            {"id": "E", "what": "stage-A-only re-estimate (typical / planning-input trial / reservation-bound trial / caps) and manifest v3",
             "expect": "planned counts per dialogue with 2 attempts per call and one whole-stage FH rerun; caps from the reservation-bound "
                       "trial; v2.2 caps ($10 / 294 / 294,000) are not approved and not reused"},
            {"id": "RR", "what": "stagea-real refusal without approval (v2.3) and the v2.2 runner against manifest v2",
             "expect": "NotApproved / manifest mismatch; 0 sends; real ledger unchanged"}],
        "not_done": ["real API", "approval record", "human_checks changes", "real ledger writes", "FH vs RG", "human evaluation",
                     "new comparison conditions", "F8 / scale", "recruitment", "commit / push / publish"]}
    jdump(plan, PLAN_PATH)
    print(PLAN_PATH.relative_to(ROOT), sha(PLAN_PATH))


# ------------------------------------------------------------------ checks（v2.1 の確認 A〜D を v2.3 のライブラリで再実行）
def cmd_checks(args):
    old = R21.OUT
    R21.OUT = OUT / "regression"
    try:
        R21.cmd_checks(args)
    finally:
        R21.OUT = old
    work = sorted((OUT / "regression" / "checks").glob("checks_*"))[-1]
    record_run(work, " ".join(sys.argv), {"plan_sha256": sha(R21.PLAN_PATH), "note": "v2.1 checks re-run with the v2.3 library"})


# ------------------------------------------------------------------ provenance（PV1・PV2・PV3）
def _p3_responders(case):
    base_p = {p: R21.fake_p_responder(case, p) for p in case["public"]["persons"]}

    def p_resp(person):
        def r(request, n):
            inp = R21.decode_input(request)
            pub = inp["public"]
            if pub.get("phase") == "input":
                return base_p[person](request, n)
            k, pid = pub.get("round"), (pub.get("current_proposal") or {}).get("proposal_id")
            if person == "A":
                acts = {1: [{"text": "えっと"}, {"text": "うーん"}, {"text": "そうですね"}, {"text": "これでいい", "reaction": "accept", "proposal_id": pid}],
                        2: [{"text": "前の案がよかった", "reaction": "accept", "proposal_id": "P001"}],
                        4: [{"text": "これでいい", "reaction": "accept", "proposal_id": pid}]}.get(k, [{"text": "えっと"}])
            else:
                acts = {1: [{"text": "保留", "reaction": "maybe", "proposal_id": pid}], 2: [],
                        4: [{"text": "えっと"}]}.get(k, [{"text": "えっと"}])
            return json.dumps({"acts": acts, "private_note": "[private] scenario P3"}, ensure_ascii=False)
        return r
    fi = R21.fake_i_responder(R.build_scene_public(case))

    def i_resp(request, n):
        if R21.decode_input(request)["event"]["event_id"] == "B-r4-1":
            return "{not json"
        return fi(request, n)
    return {"A": p_resp("A"), "B": p_resp("B")}, i_resp


def run_p3_fresh(sdir, cases):
    """v2.2 の P3（reaction_kinds_scenario）と同じ利用者役・故障で、v2.3 のランナーを通す。"""
    case = cases["d3_partial"]
    pr, ir = _p3_responders(case)
    g = IO.BudgetGuard(sdir / "budget" / "budget_state.json", M22.fake_caps())
    faults = {"P:A": {4: "timeout", 5: "timeout"}, "P:B": {4: "timeout", 5: "timeout"}}
    return run_a2_dialogue23(sdir, case, "RG", g, faults=faults, p_responders=pr, i_responder=ir)


def pv1(out, cases):
    old_dir = V22_FAKE_FINAL / "scenarios" / "P3" / "A2" / "d3_partial_RG"
    old = _load(old_dir / "evaluator_only" / "reaction_provenance.json")
    full_o = _load(old_dir / "user_role_and_evaluator_only" / "full_record.json")
    snap_o = _load(old_dir / "support" / "support_record.json")
    ev_o = _load(old_dir / "evaluator_only" / "evaluation.json")
    new_saved = reaction_provenance23(full_o, snap_o, ev_o, "d3_partial", "RG",
                                      paths={"support_record": str((old_dir / "support" / "support_record.json").relative_to(ROOT))})
    jdump(new_saved, out / "PV1_new_on_saved_v2_2_raw.json")
    sess, full, summ, d = run_p3_fresh(out / "PV1_fresh_v2_3", cases)
    fresh = _load(d / "evaluator_only" / "reaction_provenance.json")
    snap_f = _load(d / "support" / "support_record.json")
    rows = []
    for o in old["observations"]:
        key = (o["person"], o["round"])
        ns = next(x for x in new_saved["observations"] if (x["person"], x["round"]) == key)
        nf = next(x for x in fresh["observations"] if (x["person"], x["round"]) == key)
        es = next(x for x in new_saved["end_judgements"] if (x["person"], x["round"]) == key)
        ef = next(x for x in fresh["end_judgements"] if (x["person"], x["round"]) == key)
        k = o["round"]
        rows.append({"person": o["person"], "round": k, "proposal_id": o["proposal_id"],
                     "old_v2_2": {"end": o["end_judgement"], "source": o["end_judgement_source"], "evidence": o["end_judgement_event_id"],
                                  "explicit": o["explicit"], "none_reason": o["explicit_none_reason"]},
                     "new_on_saved": {"end": ns["end_judgement"], "source": ns["end_judgement_source"], "evidence": ns["end_judgement_event_id"],
                                      "basis": ns["end_judgement_basis"], "explicit": ns["explicit"], "none_reason": ns["explicit_none_reason"],
                                      "late": es["late_reactions_to_this_proposal"]},
                     "new_fresh": {"end": nf["end_judgement"], "source": nf["end_judgement_source"], "evidence": nf["end_judgement_event_id"],
                                   "basis": nf["end_judgement_basis"], "explicit": nf["explicit"], "none_reason": nf["explicit_none_reason"],
                                   "late": ef["late_reactions_to_this_proposal"]},
                     "raw": {"saved_round_value": snap_o["rounds"][k - 1]["reactions"][o["person"]],
                             "saved_store_index": es.get("reaction_index"),
                             "saved_store_row": (snap_o["store"]["reactions"][es["reaction_index"]] if es.get("reaction_index") is not None else None),
                             "fresh_round_record": snap_f["rounds"][k - 1].get("reaction_sources", {}).get(o["person"]),
                             "refs": {"old_table": str((old_dir / "evaluator_only" / "reaction_provenance.json").relative_to(ROOT)),
                                      "saved_raw": str((old_dir / "support" / "support_record.json").relative_to(ROOT)),
                                      "fresh_raw": str((d / "support" / "support_record.json").relative_to(ROOT))}}})
    a1 = next(r for r in rows if r["person"] == "A" and r["round"] == 1)
    ok = {"A_r1_old_is_error": (a1["old_v2_2"]["source"], a1["old_v2_2"]["evidence"]) == ("explicit", "A-r2-1"),
          "A_r1_new_saved": (a1["new_on_saved"]["end"], a1["new_on_saved"]["source"], a1["new_on_saved"]["evidence"]) == ("no_response", "system", None),
          "A_r1_new_fresh": (a1["new_fresh"]["end"], a1["new_fresh"]["source"], a1["new_fresh"]["evidence"],
                             a1["new_fresh"]["basis"]) == ("no_response", "system", None, "round_record"),
          "late_A_r2_1": a1["new_on_saved"]["late"] == ["A-r2-1"] and a1["new_fresh"]["late"] == ["A-r2-1"],
          "none_reasons_unchanged": all(r["old_v2_2"]["none_reason"] == r["new_on_saved"]["none_reason"] == r["new_fresh"]["none_reason"] for r in rows),
          "saved_equals_fresh": all((r["new_on_saved"]["end"], r["new_on_saved"]["source"], r["new_on_saved"]["evidence"]) ==
                                    (r["new_fresh"]["end"], r["new_fresh"]["source"], r["new_fresh"]["evidence"]) for r in rows),
          "rows_where_old_differs": [f"{r['person']}-r{r['round']}" for r in rows
                                     if (r["old_v2_2"]["source"].replace("system_no_response", "system"), r["old_v2_2"]["evidence"]) !=
                                     (r["new_on_saved"]["source"], r["new_on_saved"]["evidence"])]}
    ok["ok"] = all(v for k2, v in ok.items() if k2 != "rows_where_old_differs") and ok["rows_where_old_differs"] == ["A-r1"]
    res = {"rows": rows, "late_reactions_saved": new_saved["late_reactions"], "late_reactions_fresh": fresh["late_reactions"],
           "explicit_reactions_fresh": fresh["explicit_reactions"], "i_reactions_fresh": fresh["i_reactions"], "checks": ok,
           "fresh_dir": _rel(d)}
    jdump(res, out / "PV1_p3_old_vs_new.json")
    return res


def pv2(out, cases):
    case = cases["d4_hard_withdraw"]
    base_a = R21.fake_p_responder(case, "A")

    def ra(request, n):
        inp = R21.decode_input(request)
        pub = inp["public"]
        if pub.get("phase") == "round" and pub.get("round") == 1:
            pid = (pub.get("current_proposal") or {}).get("proposal_id")
            return json.dumps({"acts": [{"text": "考えさせて"}, {"reaction": "maybe", "proposal_id": pid},
                                        {"text": "これでいい", "reaction": "accept", "proposal_id": pid}], "private_note": "[private] PV2"},
                              ensure_ascii=False)
        return base_a(request, n)
    g = IO.BudgetGuard(out / "PV2_act_map" / "budget" / "budget_state.json", M22.fake_caps())
    sess, full, summ, d = run_a2_dialogue23(out / "PV2_act_map", case, "RG", g, p_responders={"A": ra})
    t = next(x for x in full["p_turns"] if x["person"] == "A" and x["tag"] == "r1")
    new = [{k: m.get(k) for k in ("act", "boundary_status", "event_id", "reaction_dropped", "session")} for m in t["act_map"]]
    eids = t["event_ids"]
    old_rule = [{"act": j, "event_id": eids[j] if j < len(eids) else None} for j in range(len(t["raw"]["acts"]))]
    legacy = {k: v for k, v in t.items() if k != "act_map"}
    recon, basis = act_map_for_turn(legacy)
    broken = dict(legacy, event_ids=["X-1", "X-2"])
    _, basis_broken = act_map_for_turn(broken)
    prop1 = sess.proposals[0]
    prov = _load(d / "evaluator_only" / "reaction_provenance.json")
    exp_rows = [r for r in prov["explicit_reactions"] if r["person"] == "A" and r["round"] == 1]
    checks = {"p001_has_no_layout": not prop1.get("layout"),
              "new_act1_not_public": new[1]["event_id"] is None and new[1]["boundary_status"] == "no_public_content",
              "new_act2_is_A_r1_3": new[2]["event_id"] == "A-r1-3" and new[2]["boundary_status"] == "public_event",
              "act2_explicit_rolled_back_nothing_to_accept": ((new[2]["session"] or {}).get("explicit_choice_tx") or {}).get("failed_code") == "nothing_to_accept",
              "old_rule_maps_act1_to_A_r1_3": old_rule[1]["event_id"] == "A-r1-3" and old_rule[2]["event_id"] is None,
              "reconstruction_equals_new": basis == "reconstructed_id_pattern" and [m["event_id"] for m in recon] == [m["event_id"] for m in new],
              "broken_ids_undeterminable": basis_broken == "undeterminable"}
    checks["ok"] = all(checks.values())
    res = {"raw_acts": t["raw"]["acts"], "published_event_ids": eids, "new_act_map": new, "old_rule_mapping": old_rule,
           "reconstructed_from_legacy_record": {"basis": basis, "map": [{k: m.get(k) for k in ("act", "event_id", "boundary_status")} for m in recon]},
           "broken_id_pattern_basis": basis_broken, "explicit_reactions_rows": exp_rows, "checks": checks, "dir": _rel(d)}
    jdump(res, out / "PV2_act_map.json")
    return res


def _variant(snap, person, repl):
    s = copy.deepcopy(snap)
    for e in s["events"]:
        ev = e.get("event") or {}
        if ev.get("speaker") == person and ev.get("text") in repl:
            ev["text"] = repl[ev["text"]]
    return s


def _b_table(prov):
    obs = [o for o in prov["observations"] if o["person"] == "B"]
    agg = M22.aggregate_observations(obs)
    return {"observations": [{"round": o["round"], "proposal_id": o["proposal_id"], "status": o["private"]["status"],
                              "segment": o["private"]["segment"], "basis": o["private"]["basis"], "raw_evaluation_value": o["private"]["evaluation_fn_raw"],
                              "explicit": o["explicit"], "explicit_none_reason": o["explicit_none_reason"], "end_judgement": o["end_judgement"],
                              "end_source": o["end_judgement_source"], "dialogue_end": o["dialogue_end"]} for o in obs],
            "n": len(obs), "undeterminable": agg["excluded_undeterminable"], "no_layout": agg["no_layout"],
            "satisfaction_rate": agg["private_satisfaction_rate"], "policy": agg["acceptance_policy"]}


def pv3(out):
    res = {}
    v1_text = M22.CONDITION_TIMELINE["cases"]["d4_hard_withdraw:B"]["evidence"]
    for name, cond in (("d4_hard_withdraw_FH", "FH"), ("d4_hard_withdraw_RG", "RG"), ("d4_hard_withdraw_RG_faults", "RG")):
        dd = V21_FAKE_FINAL / "A2" / name
        if not dd.exists():
            dd = V21_FAKE_FINAL / "main" / "A2" / name
        if not dd.exists():
            res[name] = {"missing": str(dd.relative_to(ROOT))}
            continue
        full = _load(dd / "user_role_and_evaluator_only" / "full_record.json")
        snap = _load(dd / "support" / "support_record.json")
        ev = _load(dd / "evaluator_only" / "evaluation.json")
        variants = {"saved": snap}
        if name == "d4_hard_withdraw_RG":
            variants["replaced_no_withdrawal"] = _variant(snap, "B", {v1_text["initial"]["text"]: "どのベンチも北向きがいい",
                                                                     v1_text["withdrawal"]["text"]: "ベンチを東西に一列に並べたい"})
            variants["unreadable"] = _variant(snap, "B", {v1_text["initial"]["text"]: "あれがちょっと気になる",
                                                         v1_text["withdrawal"]["text"]: "さっきのはもういいです"})
        for vname, sv in variants.items():
            reading = evaluator_reading(sv)
            prov = reaction_provenance23(full, sv, ev, "d4_hard_withdraw", cond, reading=reading,
                                         paths={"support_record": str((dd / "support" / "support_record.json").relative_to(ROOT)),
                                                "variant": vname})
            key = f"{name}:{vname}"
            jdump({"reading": reading, "provenance": prov}, out / "PV3" / f"{key.replace(':', '__')}.json")
            res[key] = {"timeline_evidence_B": prov["timeline_evidence"]["B"], "B_table": _b_table(prov),
                        "rerequests": prov["rerequests"], "o22": {k: prov["o22"].get(k) for k in ("applicable", "n_nonok", "opportunities",
                                                                                                    "evaluable_opportunities", "no_next_turn",
                                                                                                    "undeterminable_insufficient_evidence",
                                                                                                    "not_applicable_nothing_to_record",
                                                                                                    "recovery_rate", "withdrawal")},
                        "o22_items": [{k: x[k] for k in ("event_id", "person", "text", "i_outcome", "evidence", "next_turn", "spontaneous_rerequest",
                                                          "record_recovered")} for x in prov["o22"]["items"]],
                        "end_judgement_sources": prov["aggregate"]["end_judgement_sources"],
                        "variant_note": None if vname == "saved" else "a modified copy of the saved RG record (B's two utterances replaced); "
                                                                       "not an additional dialogue"}
    chk = {}
    for name in ("d4_hard_withdraw_FH", "d4_hard_withdraw_RG", "d4_hard_withdraw_RG_faults"):
        x = res.get(f"{name}:saved")
        if x:
            st = {o["proposal_id"]: o["status"] for o in x["B_table"]["observations"]}
            chk[name] = {"initial_and_withdrawal_read": bool(x["timeline_evidence_B"]["reading"]["initial"] and x["timeline_evidence_B"]["reading"]["withdrawal"]),
                         "agrees_with_script_text": x["timeline_evidence_B"]["crosscheck"]["script_text_agrees_with_reading"],
                         "statuses": st}
    rep = res.get("d4_hard_withdraw_RG:replaced_no_withdrawal")
    unr = res.get("d4_hard_withdraw_RG:unreadable")
    chk["replaced_all_with_layout_undeterminable"] = bool(rep) and all(o["status"] in ("undeterminable", "no_layout") for o in rep["B_table"]["observations"])
    chk["replaced_reason_not_stated"] = bool(rep) and all("no initial hard limit read" in o["basis"] for o in rep["B_table"]["observations"]
                                                          if o["status"] == "undeterminable") and any(o["status"] == "undeterminable"
                                                                                                      for o in rep["B_table"]["observations"])
    chk["unreadable_reason_insufficient_evidence"] = bool(unr) and all("insufficient evidence" in o["basis"] for o in unr["B_table"]["observations"]
                                                                      if o["status"] == "undeterminable") and any(o["status"] == "undeterminable"
                                                                                                                  for o in unr["B_table"]["observations"])
    res["checks"] = chk
    jdump(res, out / "PV3_d4_reading.json")
    return res


def cmd_provenance(args):
    out = OUT / "provenance"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    record_run(out, " ".join(sys.argv), {"sources_read_only": [str(V22_FAKE_FINAL.relative_to(ROOT)), str(V21_FAKE_FINAL.relative_to(ROOT))]})
    cases = {c["case_id"]: c for c in CASES.cases()}
    t0 = time.time()
    r1 = pv1(out, cases)
    print("PV1", json.dumps(r1["checks"], ensure_ascii=False))
    r2 = pv2(out, cases)
    print("PV2", json.dumps(r2["checks"], ensure_ascii=False))
    r3 = pv3(out)
    print("PV3", json.dumps(r3["checks"], ensure_ascii=False))
    jdump({"PV1": r1["checks"], "PV2": r2["checks"], "PV3": r3["checks"], "elapsed_sec": round(time.time() - t0, 1)}, out / "provenance_summary.json")


# ------------------------------------------------------------------ stagea-fake
def _compat_core(*a, **kw):
    return stage_a_core23(*a, **kw)


def regression_v22_scenarios(sdir, cases, targets):
    """v2.2 の場面関数（M22）を、core と対話の本体だけ v2.3 に差し替えて再実行する（期待値は v2.2 の ok 判定のまま）。"""
    saved = (M22.stage_a_core22, M22.run_a2_dialogue22)
    M22.stage_a_core22, M22.run_a2_dialogue22 = _compat_core, run_a2_dialogue23
    try:
        out = {"S_interrupt_resume": M22.interruption_scenarios(sdir / "S", cases, targets),
               "B1_budget_stop_resume": M22.budget_stop_scenario(sdir / "B1", cases, targets),
               "B2_holds_and_bound": M22.holds_scenario(sdir / "B2", cases, targets),
               "P3_reaction_kinds": M22.reaction_kinds_scenario(sdir / "P3", cases)}
    finally:
        M22.stage_a_core22, M22.run_a2_dialogue22 = saved
    return out


def r1_r2(base, cases):
    r1 = {}
    d4fh = [("d4_hard_withdraw", "FH")]
    cells = {"transient": {1: "timeout", 2: "http_5xx"}, "transient_429": {1: "http_429", 2: "timeout"}, "mixed": {1: "timeout", 2: "json"},
             "format": {1: "json", 2: "schema"}, "auth": {1: "http_401", 2: "http_401"}, "exception": {1: "exception"}}
    for cname, f in cells.items():
        sb = base / "R1" / cname
        b = IO.BudgetGuard(sb / "budget" / "budget_state.json", M22.fake_caps())
        c = stage_a_core23(sb, b, M22.tf_by_label({("d4_hard_withdraw_FH", "G_full_history"): f}), [], cases, a2_plan=d4fh)
        r1[cname] = {"end": c["A2"][0]["end"], "final_class": (c["A2"][0]["end_cause"] or {}).get("final_class"),
                     "decision": c["rerun_decisions"][0]["decision"], "reruns": [(x["dialogue"], x["end"]) for x in c["reruns"]]}
    sb = base / "R1" / "budget_stop"
    b = IO.BudgetGuard(sb / "budget" / "budget_state.json", M22.fake_caps(max_attempts=5))
    c = stage_a_core23(sb, b, M22.fake_tf, [], cases, a2_plan=d4fh)
    r1["budget_stop"] = {"end": c["A2"][0]["end"], "decision": c["rerun_decisions"][0]["decision"], "reruns": len(c["reruns"]),
                         "not_run": len(c["not_run"])}
    sb = base / "R1" / "round_limit"
    b = IO.BudgetGuard(sb / "budget" / "budget_state.json", M22.fake_caps())
    c = stage_a_core23(sb, b, M22.tf_by_label({("d4_hard_withdraw_RG", "I"): {4: "out_of_range_change", 5: "out_of_range_change"}}), [], cases,
                       a2_plan=[("d4_hard_withdraw", "RG")])
    r1["round_limit"] = {"end": c["A2"][0]["end"], "decision": c["rerun_decisions"][0]["decision"], "reruns": len(c["reruns"])}
    sb = base / "R1" / "p_failure"
    b = IO.BudgetGuard(sb / "budget" / "budget_state.json", M22.fake_caps())
    c = stage_a_core23(sb, b, M22.tf_p({("d3_partial_FH", "P1"): {2: "timeout", 3: "timeout"}}), [], cases, a2_plan=[("d3_partial", "FH")])
    r1["p_failure"] = {"end": c["A2"][0]["end"], "decision": c["rerun_decisions"][0]["decision"], "role_failures": c["A2"][0]["role_failures"],
                       "reruns": len(c["reruns"])}
    sb = base / "R1" / "i_failure"
    b = IO.BudgetGuard(sb / "budget" / "budget_state.json", M22.fake_caps())
    c = stage_a_core23(sb, b, M22.tf_by_label({("d3_partial_RG", "I"): {1: "timeout", 2: "timeout"}}), [], cases, a2_plan=[("d3_partial", "RG")])
    r1["i_failure"] = {"end": c["A2"][0]["end"], "decision": c["rerun_decisions"][0]["decision"], "role_failures": c["A2"][0]["role_failures"],
                       "reruns": len(c["reruns"])}
    exp = {"transient": "rerun", "transient_429": "rerun", "mixed": "not_eligible", "format": "not_eligible", "auth": "not_eligible",
           "exception": "not_eligible", "budget_stop": "not_eligible", "round_limit": "not_eligible", "p_failure": "not_eligible",
           "i_failure": "not_eligible"}
    r1["ok"] = all(r1[k]["decision"] == v for k, v in exp.items())
    sb = base / "R2_two_eligible"
    b = IO.BudgetGuard(sb / "budget" / "budget_state.json", M22.fake_caps())
    tr = {("d3_partial_FH", "G_full_history"): {1: "timeout", 2: "http_5xx"}, ("d4_hard_withdraw_FH", "G_full_history"): {1: "timeout", 2: "timeout"}}
    c = stage_a_core23(sb, b, M22.tf_by_label(tr), [], cases, a2_plan=[("d3_partial", "FH"), ("d4_hard_withdraw", "FH")])
    r2 = {"decisions": c["rerun_decisions"], "reruns": [(x["dialogue"], x["rerun_of"], x["end"]) for x in c["reruns"]],
          "consistency": M22.consistency(sb, sb / "budget" / "budget_state.json")}
    r2["ok"] = [x["decision"] for x in c["rerun_decisions"]] == ["rerun", "eligible_but_slot_used"] and len(c["reruns"]) == 1
    return r1, r2


def _proc(label, **spec):
    return (label, spec)


def interruption_real_branch(sdir):
    plan2 = [("d3_partial", "FH"), ("d4_hard_withdraw", "FH")]
    both = {"fail_g": ("d3_partial", "d4_hard_withdraw")}
    out = {}
    out["L1_gap_a"] = real_branch_scenario(sdir, "L1_gap_a", [
        _proc("P1: crash between the rerun decision save and the slot record (d3 FH)", http=both,
              crash_at={"between_decision_and_slot:d3_partial_FH"}),
        _proc("P2: resume", http=both),
        _proc("P3: resume again (no-op)", http=both)], plan2)
    out["L2_gap_b"] = real_branch_scenario(sdir, "L2_gap_b", [
        _proc("P1: crash after the shared ledger row of send 5, before the local settle", crash_at={"after_ledger_row:5"}),
        _proc("P2: resume"),
        _proc("P3: resume again (no-op)")], plan2)
    out["L3_gap_c"] = real_branch_scenario(sdir, "L3_gap_c", [
        _proc("P1: crash in flight at send 5 (no ledger row)", http={"crash_on_send": 5}),
        _proc("P2: resume; crash after the local hold, before the ledger reflection", crash_at={"after_local_hold"}),
        _proc("P3: resume again (reflection)"),
        _proc("P4: resume a third time (no-op)")], plan2)
    out["L3b_reflection_before_mark"] = real_branch_scenario(sdir, "L3b_reflection_before_mark", [
        _proc("P1: crash in flight at send 5 (no ledger row)", http={"crash_on_send": 5}),
        _proc("P2: resume; crash after the reflection row, before the mark", crash_at={"after_ledger_reflection_before_mark"}),
        _proc("P3: resume again"),
        _proc("P4: resume a third time (no-op)")], plan2)
    # L4: 2つの対象対話と繰り返しの再開
    rr_pred_state = {"n": 0}

    def pred_rerun_third_row(rec):
        if rec.get("variant") == "_rerun1":
            rr_pred_state["n"] += 1
            return rr_pred_state["n"] == 3
        return False
    out["L4_two_eligible_repeated"] = real_branch_scenario(sdir, "L4_two_eligible_repeated", [
        _proc("P1: d3 FH ends transient; crash between decision and slot", http=both, crash_at={"between_decision_and_slot:d3_partial_FH"}),
        _proc("P2: resume; the d3 rerun is interrupted after its 3rd ledger row (before the local settle)", http={"fail_g": ("d4_hard_withdraw",)},
              crash_pred=pred_rerun_third_row),
        _proc("P3: resume (d4 FH runs, ends transient)", http={"fail_g": ("d4_hard_withdraw",)}),
        _proc("P4: resume again (no-op)", http={"fail_g": ("d4_hard_withdraw",)})], plan2)
    # L5: 同じ本文の別の正規試行
    st5 = {"g": 0}

    def pred_second_g_attempt(rec):
        if rec.get("role") == "G_full_history" and rec.get("case_id") == "d4_hard_withdraw":
            st5["g"] += 1
            return st5["g"] == 2
        return False
    out["L5_same_body_attempts"] = real_branch_scenario(sdir, "L5_same_body_attempts", [
        _proc("P1: d4 FH generator answers invalid JSON, retried with the same body; crash after the 2nd attempt's ledger row",
              http={"g_invalid_first": ("d4_hard_withdraw",)}, crash_pred=pred_second_g_attempt),
        _proc("P2: resume"),
        _proc("P3: resume again (no-op)")], [("d4_hard_withdraw", "FH")])
    return out


def _judge_interruptions(L, prefix):
    j = {}
    last = lambda s: s["processes"][-1]
    a = L["L1_gap_a"]
    la = last(a)["after"]
    j["L1_gap_a"] = {"reruns_started": la["reruns_in_journal"], "decisions": la["rerun_decisions"], "slot_records": la["slot_records"],
                     "reconciliation_all": all(p["reconciliation_checks"]["all"] for p in a["processes"][1:]),
                     "noop_sends": last(a)["http_sends"]}
    j["L1_gap_a"]["ok"] = (la["reruns_in_journal"] == ["A2:d3_partial_FH_rerun1"]
                           and [d for _, d in la["rerun_decisions"]] == ["rerun", "eligible_but_slot_used"] and la["slot_records"] == 1
                           and j["L1_gap_a"]["reconciliation_all"] and last(a)["http_sends"] == 0)
    b = L["L2_gap_b"]
    p2 = b["processes"][1]
    j["L2_gap_b"] = {"recovered": p2["recovered_now"], "uncertain": p2["uncertain_now"], "totals": p2["after"],
                     "reconciliation": p2["reconciliation_checks"], "noop_sends": last(b)["http_sends"]}
    j["L2_gap_b"]["ok"] = (len(p2["recovered_now"] or []) == 1 and not p2["uncertain_now"] and p2["reconciliation_checks"]["all"]
                           and last(b)["http_sends"] == 0 and last(b)["after"] == p2["after"])
    c = L["L3_gap_c"]
    p3, p4 = c["processes"][2], c["processes"][3]
    j["L3_gap_c"] = {"p2_outcome": c["processes"][1]["outcome"], "p3_reflection": p3["ledger_reflection_now"], "totals": p3["after"],
                     "reconciliation": p3["reconciliation_checks"], "noop_unchanged": p4["after"] == p3["after"], "noop_sends": p4["http_sends"]}
    j["L3_gap_c"]["ok"] = (c["processes"][1]["outcome"].startswith("crashed") and [x["how"] for x in p3["ledger_reflection_now"] or []] == ["row_appended"]
                           and p3["reconciliation_checks"]["all"] and p4["after"] == p3["after"] and p4["http_sends"] == 0
                           and p3["after"]["local"]["uncertain"] == 1 and p3["after"]["ledger"]["by_status"].get("uncertain_interrupted") == 1)
    cb = L["L3b_reflection_before_mark"]
    q3 = cb["processes"][2]
    j["L3b_reflection_before_mark"] = {"p3_reflection": q3["ledger_reflection_now"], "ledger_uncertain_rows": q3["after"]["ledger"]["by_status"].get("uncertain_interrupted"),
                                       "reconciliation": q3["reconciliation_checks"]}
    j["L3b_reflection_before_mark"]["ok"] = ([x["how"] for x in q3["ledger_reflection_now"] or []] == ["row_already_present"]
                                             and q3["after"]["ledger"]["by_status"].get("uncertain_interrupted") == 1 and q3["reconciliation_checks"]["all"]
                                             and cb["processes"][3]["http_sends"] == 0)
    d = L["L4_two_eligible_repeated"]
    ld = last(d)["after"]
    j["L4_two_eligible_repeated"] = {"processes": [(p["label"], p["outcome"][:60], p["http_sends"], p["reconciliation_checks"]["all"],
                                                    (p.get("rerun_slot_check") or {})) for p in d["processes"]],
                                     "reruns_started": ld["reruns_in_journal"], "decisions": ld["rerun_decisions"],
                                     "recovered_in_p3": d["processes"][2]["recovered_now"], "final_totals": ld}
    j["L4_two_eligible_repeated"]["ok"] = (ld["reruns_in_journal"] == ["A2:d3_partial_FH_rerun1"]
                                           and [x for _, x in ld["rerun_decisions"]] == ["rerun", "eligible_but_slot_used"]
                                           and len(d["processes"][2]["recovered_now"] or []) == 1
                                           and all(p["reconciliation_checks"]["all"] for p in d["processes"] if p["outcome"] == "completed")
                                           and last(d)["http_sends"] == 0
                                           and last(d)["after"] == d["processes"][2]["after"])
    e = L["L5_same_body_attempts"]
    rec5 = _load(Path(e["abs_dir"]) / "attempt_reconciliation_after_process2.json")
    grp = [g for g in rec5["same_body_groups"]]
    j["L5_same_body_attempts"] = {"same_body_groups": grp, "kinds": {r["attempt_id"]: r["kind"] for g in grp for r in rec5["per_attempt"]
                                                                     if r["attempt_id"] in g["attempt_ids"]},
                                  "reconciliation": rec5["checks"]}
    kinds = sorted(j["L5_same_body_attempts"]["kinds"].values())
    j["L5_same_body_attempts"]["ok"] = (any(len(g["attempt_ids"]) == 2 and g["distinct"] and g["each_has_one_ledger_row"] for g in grp)
                                        and kinds == ["actual", "recovered_actual"] and rec5["checks"]["all"]
                                        and e["processes"][-1]["http_sends"] == 0)
    # 修正前後の比較（同じ手順・同じ列）
    pre = {s["scenario"]: s for s in prefix["scenarios"]} if prefix else {}
    j["pre_post"] = {}
    for gap, nm in (("gap_a_decision_slot", "L1_gap_a"), ("gap_b_ledger_settle", "L2_gap_b"), ("gap_c_hold_ledger", "L3_gap_c")):
        if gap not in pre:
            continue
        before = pre[gap]["processes"][-1]["after"]
        after = L[nm]["processes"][len(pre[gap]["processes"]) - 1]["after"]
        j["pre_post"][gap] = {"before_v2_2": before, "after_v2_3": after,
                              "local_vs_ledger_before": {"attempts": (before["local"]["attempts"], before["ledger"]["rows"]),
                                                         "usd": (round(before["local"]["spent_usd"] + before["local"]["held_usd"], 6),
                                                                 round(before["ledger"]["cost_usd"] + before["ledger"]["reserved_usd"], 6)),
                                                         "output_tokens": (before["local"]["output_tokens"], before["ledger"]["output_tokens"]),
                                                         "reruns": before["reruns_in_journal"]},
                              "local_vs_ledger_after": {"attempts": (after["local"]["attempts"], after["ledger"]["rows"]),
                                                        "usd": (round(after["local"]["spent_usd"] + after["local"]["held_usd"], 6),
                                                                round(after["ledger"]["cost_usd"] + after["ledger"]["reserved_usd"], 6)),
                                                        "output_tokens": (after["local"]["output_tokens"], after["ledger"]["output_tokens"]),
                                                        "reruns": after["reruns_in_journal"]}}
    return j


def cmd_stagea_fake(args):
    if not PLAN_PATH.exists():
        raise SystemExit("run `plan` first")
    rid = time.strftime("stagea_fake_%Y%m%d_%H%M%S")
    base = OUT / "stagea_fake" / rid
    base.mkdir(parents=True, exist_ok=True)
    record_run(base, " ".join(sys.argv), {"targets_sha256": sha(TARGETS_PATH), "plan_sha256": sha(PLAN_PATH), "model_cfg": MODEL_CFG,
                                         "act_cap": ACT_CAP, "transport": "PlanTransport22 (fake) / fake HTTP + temporary ledger (real branch)"})
    targets = _load(TARGETS_PATH)["A1"]["items"]
    cases = {c["case_id"]: c for c in CASES.cases()}
    res, t_all = {"run_id": rid, "api_calls_real": 0, "scenarios": {}, "timing_sec": {}}, time.time()
    # M1・C1
    t0 = time.time()
    mb = base / "main"
    budget = IO.BudgetGuard(mb / "budget" / "budget_state.json", M22.fake_caps())
    core = stage_a_core23(mb, budget, M22.fake_tf, targets, cases)
    res["main"] = {"A1": core["A1"], "A2": [{k: s[k] for k in ("dialogue", "end", "end_cause", "role_failures", "rounds", "proposal_statuses",
                                                                "reactions_end_judgement", "end_judgement_sources", "explicit_none_reasons",
                                                                "all_accept_by_proposal", "late_reactions", "i_outcomes", "sent", "o22",
                                                                "disk_round_trip_equal")} for s in core["A2"]],
                   "reruns": core["reruns"], "rerun_decisions": core["rerun_decisions"], "not_run": core["not_run"],
                   "interrupted": core["interrupted"], "payload_audit": core["payload_audit"]["totals"], "canary_audit": core["canary_audit"],
                   "reaction_aggregate": core["reaction_aggregate"], "budget": core["budget"],
                   "consistency": M22.consistency(mb, mb / "budget" / "budget_state.json"),
                   "attempt_reconciliation": attempt_reconciliation(mb, mb / "budget" / "budget_state.json")["checks"]}
    res["timing_sec"]["M1"] = round(time.time() - t0, 1)
    d4 = {}
    for s in core["A2"]:
        pr = _load(mb / "A2" / s["dialogue"] / "evaluator_only" / "reaction_provenance.json")
        d4[s["dialogue"]] = {"B_table": _b_table(pr) if s["case_id"] == "d4_hard_withdraw" else None,
                             "timeline_evidence": pr["timeline_evidence"], "o22": {k: pr["o22"].get(k) for k in
                                                                                   ("applicable", "n_nonok", "opportunities", "evaluable_opportunities",
                                                                                    "no_next_turn", "undeterminable_insufficient_evidence",
                                                                                    "recovery_rate", "withdrawal")},
                             "rerequests": pr["rerequests"], "end_judgement_sources": pr["aggregate"]["end_judgement_sources"],
                             "all_accept_by_proposal": pr["all_accept_by_proposal"]}
    res["main"]["per_dialogue_reading"] = d4
    print("M1", json.dumps({k: res["main"][k] for k in ("A1", "rerun_decisions", "payload_audit", "consistency", "attempt_reconciliation")},
                           ensure_ascii=False)[:1500])
    print("C1", json.dumps(core["canary_audit"]["by_role"], ensure_ascii=False), core["canary_audit"]["complete"])
    # M2: 実送信と同じランナー（偽 HTTP・一時台帳）で A1 36 + A2 4
    t0 = time.time()
    m2 = real_branch_scenario(base / "scenarios", "M2_real_branch_full", [_proc("P1: full stage A")],
                              [(c, k) for c in A2_CASES for k in CONDITIONS], targets=targets)
    res["scenarios"]["M2_real_branch_full"] = {"process": m2["processes"][0], "ok": m2["processes"][0]["reconciliation_checks"]["all"]
                                               and m2["processes"][0]["outcome"] == "completed"}
    res["timing_sec"]["M2"] = round(time.time() - t0, 1)
    print("M2", res["scenarios"]["M2_real_branch_full"]["ok"], json.dumps(m2["processes"][0]["after"], ensure_ascii=False)[:600])
    # L1〜L5
    t0 = time.time()
    L = interruption_real_branch(base / "scenarios")
    prefix = _load(PREFIX_SUMMARY) if PREFIX_SUMMARY.exists() else None
    res["scenarios"]["L"] = {k: v for k, v in L.items()}
    res["scenarios"]["L_judgement"] = _judge_interruptions(L, prefix)
    res["timing_sec"]["L"] = round(time.time() - t0, 1)
    for k, v in res["scenarios"]["L_judgement"].items():
        if k != "pre_post":
            print(k, v["ok"])
    print("pre_post", json.dumps({k: (v["local_vs_ledger_before"], v["local_vs_ledger_after"]) for k, v in res["scenarios"]["L_judgement"]["pre_post"].items()},
                                 ensure_ascii=False))
    # 回帰（v2.2 の場面）
    t0 = time.time()
    r1, r2 = r1_r2(base / "scenarios" / "REG", cases)
    reg = regression_v22_scenarios(base / "scenarios" / "REG", cases, targets)
    res["scenarios"]["REG"] = {"R1_rerun_by_cause": r1, "R2_two_eligible": r2, **reg}
    res["timing_sec"]["REG"] = round(time.time() - t0, 1)
    print("REG", r1["ok"], r2["ok"], {k: (v.get("ok") if "ok" in v else {kk: vv.get("ok") for kk, vv in v.items()}) for k, v in reg.items()})
    res["elapsed_sec"] = round(time.time() - t_all, 1)
    jdump(res, base / "results.json")
    write_summary(base, res)
    print(base.relative_to(ROOT))


def write_summary(base, res):
    m = res["main"]
    L = [f"# v2.3 段階Aランナーの無料確認（{res['run_id']}、実 API 呼び出し 0）", "",
         "偽の応答（規則・台本）と偽の送信口・偽 HTTP・一時台帳による経路・記録・上限・再開の確認。LLM の性能・利用者役の忠実度・"
         "FH と RG の優劣ではない。", "",
         "## M1 主（A1 36件 → A2 4対話、偽の送信口）", "",
         f"- A1: {m['A1']}", f"- 再実行の判断: {m['rerun_decisions']}", f"- not_run: {m['not_run']}・中断: {m['interrupted']}",
         f"- 送信本文の監査: {m['payload_audit']}", f"- 整合: {m['consistency']}", f"- 試行単位の照合: {m['attempt_reconciliation']}", "",
         "| 対話 | 終了 | 案 | ③終了判定（値） | ③の出所・根拠 | ①明示なしの理由 | 同じ案IDの全員受容（①／③） | 遅れた反応 | O22 |",
         "|---|---|---|---|---|---|---|---|---|"]
    for s in m["A2"]:
        L.append(f"| {s['dialogue']} | {s['end']} | {s['proposal_statuses']} | {s['reactions_end_judgement']} | {s['end_judgement_sources']} | "
                 f"{s['explicit_none_reasons']} | {s['all_accept_by_proposal']} | {s['late_reactions']} | {s['o22']} |")
    ca = m["canary_audit"]
    L += ["", "## C1 識別値の役割別監査（検出した本文／監査した本文）", "", "| 区分 | 検出／監査 | 状態 |", "|---|---|---|"]
    L += [f"| {k} | {v['bodies_with_marker']}/{v['bodies_audited']} | {v['status']} |" for k, v in ca["by_role"].items()]
    L += ["", f"完了条件: {ca['complete']}・想定外の検出: {ca['unexpected_detections']}", ""]
    L += ["## d4 人物B（評価側の読み取りによる時点別の判定）", ""]
    for k, v in m["per_dialogue_reading"].items():
        if v["B_table"]:
            L.append(f"- {k}: n={v['B_table']['n']}・判定不能={v['B_table']['undeterminable']}・配置無し={v['B_table']['no_layout']}・"
                     f"充足率={v['B_table']['satisfaction_rate']}・方針={v['B_table']['policy']['value']}")
            for o in v["B_table"]["observations"]:
                L.append(f"  - r{o['round']} {o['proposal_id']}: {o['status']}（{o['segment']}）生の評価値={o['raw_evaluation_value']}・"
                         f"①={o['explicit']}({o['explicit_none_reason']})・③={o['end_judgement']}({o['end_source']})・終了={o['dialogue_end']}")
    sc = res["scenarios"]
    L += ["", f"## M2 実送信と同じランナー（偽 HTTP・一時台帳）: ok={sc['M2_real_branch_full']['ok']}", "", "```json",
          json.dumps(sc["M2_real_branch_full"]["process"]["after"], ensure_ascii=False, indent=1), "```", "", "## L 中断と再開（実送信と同じランナー）", ""]
    for k, v in sc["L_judgement"].items():
        if k == "pre_post":
            continue
        L.append(f"- {k}: ok={v['ok']}")
    L += ["", "| 間隙 | 修正前（v2.2）手元 vs 台帳 | 修正後（v2.3）手元 vs 台帳 |", "|---|---|---|"]
    for k, v in sc["L_judgement"]["pre_post"].items():
        L.append(f"| {k} | {v['local_vs_ledger_before']} | {v['local_vs_ledger_after']} |")
    for name, s in sc["L"].items():
        L += ["", f"### {name}", "", "| プロセス | 結果 | 送信 | 手元（試行・実額・留保・出力） | 台帳（行・実額・予約・出力） | 照合 |", "|---|---|---|---|---|---|"]
        for p in s["processes"]:
            a = p["after"]
            L.append(f"| {p['label']} | {p['outcome'][:70]} | {p['http_sends']} | {a['local']['attempts']}・{a['local']['spent_usd']}・"
                     f"{a['local']['held_usd']}・{a['local']['output_tokens']} | {a['ledger']['rows']}・{a['ledger']['cost_usd']}・"
                     f"{a['ledger']['reserved_usd']}・{a['ledger']['output_tokens']} | {p['reconciliation_checks']['all']} |")
    reg = sc["REG"]
    L += ["", "## 回帰（v2.2 の場面を v2.3 の本体で）", "", f"- R1: ok={reg['R1_rerun_by_cause']['ok']}・R2: ok={reg['R2_two_eligible']['ok']}"]
    L += [f"- {k}: ok={v['ok']}" for k, v in reg["S_interrupt_resume"].items()]
    L += [f"- B1: ok={reg['B1_budget_stop_resume']['ok']}・B2: ok={reg['B2_holds_and_bound']['ok']}・P3: ok={reg['P3_reaction_kinds']['ok']}",
          "", f"時間: {res['elapsed_sec']} 秒（{res['timing_sec']}）"]
    (base / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ estimate（段階Aだけ）
def cmd_estimate(args):
    runs = sorted((OUT / "stagea_fake").glob("stagea_fake_*"))
    if not runs:
        raise SystemExit("run `stagea-fake` first")
    base = runs[-1] / "main"
    price = load_config()["api"]["pricing_per_1m"][MODEL_CFG["model"]]
    rows = []
    for p in sorted(base.rglob("calls.jsonl")):
        rel = p.relative_to(base)
        if rel.parts[0] not in ("A1", "A2"):
            continue
        for r in _jsonl(p):
            if r.get("status") == "not_sent":
                continue
            rows.append({"stage": rel.parts[0], "dialogue": rel.parts[1] if rel.parts[0] == "A2" else None, "role": r["role"],
                         "est": r["est_input_tokens"], "bound": r["reserved_input_tokens"], "attempt": r["attempt"]})
    by = {}
    for r in rows:
        by.setdefault(r["role"], {"est": [], "bound": []})
        by[r["role"]]["est"].append(r["est"])
        by[r["role"]]["bound"].append(r["bound"])
    stat = {k: {m: {"n": len(v[m]), "max": max(v[m]), "mean": round(sum(v[m]) / len(v[m]))} for m in ("est", "bound")} for k, v in by.items()}
    margin = {"P": 1.5, "I": 1.3, "G_full_history": 2.0}
    out_cap = MODEL_CFG["max_completion_tokens"]
    per = lambda tin: round(tin * price["input"] / 1e6 + out_cap * price["output"] / 1e6, 6)
    plan_est = {k: int(math.ceil(stat[k]["est"]["max"] * margin[k] / 100.0) * 100) for k in stat}
    plan_bound = {k: int(math.ceil(stat[k]["bound"]["max"] * margin[k] / 100.0) * 100) for k in stat}
    cases = {c["case_id"]: c for c in CASES.cases()}
    n_a1 = len(_load(TARGETS_PATH)["A1"]["items"])

    def totals(plan_in):
        w = {k: per(v) for k, v in plan_in.items()}
        dlg = {}
        for cid in A2_CASES:
            for cond in CONDITIONS:
                pc = R21.planned_calls(cases[cid], cond)
                att = {k: 2 * v for k, v in pc.items() if v}
                dlg[f"{cid}_{cond}"] = {"planned_calls": pc, "attempts_max_2_per_call": att, "attempts_max": sum(att.values()),
                                        "usd": round(sum(att[k] * w[k] for k in att), 4)}
        a1 = {"planned_calls": n_a1, "attempts_max": 2 * n_a1, "usd": round(2 * n_a1 * w["I"], 4)}
        a2 = {"attempts_max": sum(v["attempts_max"] for v in dlg.values()), "usd": round(sum(v["usd"] for v in dlg.values()), 4)}
        elig = {k: v for k, v in dlg.items() if k.endswith("_FH")}
        rk = max(elig, key=lambda k: elig[k]["usd"])
        rr = elig[rk]
        return {"per_attempt_usd": w, "per_dialogue": dlg, "A1": a1, "A2": a2,
                "rerun_allowance": {"dialogue": rk, "attempts": rr["attempts_max"], "usd": rr["usd"],
                                    "note": "only FH dialogues can end by a generator transport failure (RG uses the numeric generator); "
                                            "max 1 rerun in the whole stage A (dialogue-rerun-v3); the largest FH dialogue is reserved"},
                "total": {"attempts": a1["attempts_max"] + a2["attempts_max"] + rr["attempts_max"], "usd": round(a1["usd"] + a2["usd"] + rr["usd"], 4)}}
    t_est, t_bound = totals(plan_est), totals(plan_bound)
    exp_out = {"P": 250, "I": 350, "G_full_history": 400}
    obs_calls = {}
    for r in rows:
        if r["attempt"] == 1:
            obs_calls[r["role"]] = obs_calls.get(r["role"], 0) + 1
    typical = round(sum(n * (stat[k]["est"]["mean"] * price["input"] / 1e6 + exp_out[k] * price["output"] / 1e6) for k, n in obs_calls.items()), 4)
    caps_usd = float(math.ceil(t_bound["total"]["usd"] * 2) / 2)
    # 送信本文が v2.2 と同じか（主の A2 の本文ハッシュの一致。同じ偽応答なら同じ本文になる）
    v22_main = V22_FAKE_FINAL / "main"
    same_body = {}
    for p in sorted((base / "A2").glob("*/support/calls.jsonl")):
        q = v22_main / p.relative_to(base)
        a = [r.get("request_sha256") for r in _jsonl(p)]
        b = [r.get("request_sha256") for r in _jsonl(q)] if q.exists() else None
        same_body[str(p.relative_to(base).parts[1])] = (a == b) if b is not None else None
    est = {
        "status": "revised proposal for stage A only (not approved, not executed). Built from the v2.3 send format measured in the fake run",
        "source_run": str(base.relative_to(ROOT)), "model": MODEL_CFG, "price_per_1M": price,
        "price_source": "config/default_config.json api.pricing_per_1m (checked against the official page on 12/6; re-check at approval)",
        "measured_tokens": stat, "margin": margin, "support_bodies_equal_to_v2_2_main": same_body,
        "planned_counts": {"A1": {"items": n_a1, "calls": n_a1, "attempts_max": 2 * n_a1},
                           "A2": {k: {"planned_calls": v["planned_calls"], "attempts_max": v["attempts_max"]} for k, v in t_bound["per_dialogue"].items()},
                           "per_call_attempts": 2, "rerun": "1 dialogue in the whole stage A (the largest FH dialogue reserved)"},
        "four_figures": {
            "typical": {"usd": typical, "rule": "fake-run first-attempt call counts x mean estimated input (bytes/2.5) + assumed outputs "
                                                "(P 250 / I 350 / FH 400 incl. reasoning). Not a bound", "calls": obs_calls},
            "planning_input_trial": dict(t_est["total"], rule="max estimated input (bytes/2.5) x margin; every call uses 2 attempts and the "
                                                              "full output cap; plus one FH rerun. NOT a guaranteed bound"),
            "reservation_bound_trial": dict(t_bound["total"], rule="max measured byte upper bound (bytes + 16/message + 64) x margin; every "
                                                                   "call uses 2 attempts and the full output cap; plus one FH rerun. Each "
                                                                   "send also reserves its own byte bound before sending"),
            "stop_caps": {"usd": caps_usd, "attempts": t_bound["total"]["attempts"], "output_tokens": t_bound["total"]["attempts"] * out_cap,
                          "per_call_output_tokens": out_cap, "reservation_rule": IO.RESERVATION_RULE_VERSION, "stop_on_bound_exceeded": True}},
        "planning_input_trial_detail": dict(t_est, planning_input_tokens=plan_est),
        "reservation_bound_detail": dict(t_bound, planning_input_tokens=plan_bound),
        "guarantee": {"stop_condition": "before every send: settled actual cost + held (usage missing / billing unknown / interrupted) + this "
                                        "send's byte-bound reservation <= approved USD, attempts <= cap, output tokens (actual + reserved) <= cap, and "
                                        "ledger total + reservation <= ledger_at_approval + approved USD. Otherwise nothing is sent and the remainder "
                                        "is not_run",
                      "real_bill_le_cap_if": RESERVATION["assumptions"],
                      "resume": "an interrupted attempt is recovered from the ledger by attempt_id or held once; never resent (stage-resume-v2)",
                      "remaining_uncertainty": ["provider-side hidden tokens above the allowance (detected after the fact: bound_exceeded stops the "
                                                "run; the overshoot is limited to that one send)", "price changes after 12/6",
                                                "billing of failed / interrupted requests beyond their reservation",
                                                "a second process writing to the ledger at the same time (not planned)",
                                                "real LLM outputs longer than the fake ones (more rounds / acts) stop earlier (not_run), not overspend"],
                      "completion": "not guaranteed: larger real requests stop the run earlier (not_run)"},
        "v2_2_caps_not_approved": {"usd": 10.0, "attempts": 294, "output_tokens": 294000, "note": "v2.2 proposal; not approved; not reused"},
        "ledger_start": "read again at approval time and fixed in the approval record (ledger_at_approval_usd). The value at estimate time "
                        "is not the start and is not saved as one",
        "at": now_iso()}
    man = design_manifest()
    jdump(man, MANIFEST_PATH)
    est["design_manifest"] = {"path": str(MANIFEST_PATH.relative_to(ROOT)), "design_sha256_for_approval": sha(MANIFEST_PATH),
                              "previous_manifests_kept": [str(R21.MANIFEST_PATH.relative_to(ROOT)), str(M22.MANIFEST_PATH.relative_to(ROOT))]}
    p = OUT / "estimate" / "stage_a_estimate_v2_3.json"
    jdump(est, p)
    print(json.dumps({k: est[k] for k in ("measured_tokens", "four_figures", "design_manifest", "support_bodies_equal_to_v2_2_main")},
                     ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("plan")
    pp.add_argument("--force", action="store_true")
    for name in ("checks", "provenance", "stagea-fake", "estimate"):
        sub.add_parser(name)
    pr = sub.add_parser("stagea-real")
    pr.add_argument("--approval", required=True)
    pr.add_argument("--run-id", default="s2v23-A-unapproved")
    pr.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    if args.cmd != "stagea-real" and os.environ.get("PLAZA_API_DISABLED") != "1":
        raise SystemExit("set PLAZA_API_DISABLED=1 (these commands never call a paid API)")
    {"plan": cmd_plan, "checks": cmd_checks, "provenance": cmd_provenance, "stagea-fake": cmd_stagea_fake, "estimate": cmd_estimate,
     "stagea-real": cmd_stagea_real}[args.cmd](args)


if __name__ == "__main__":
    main()
