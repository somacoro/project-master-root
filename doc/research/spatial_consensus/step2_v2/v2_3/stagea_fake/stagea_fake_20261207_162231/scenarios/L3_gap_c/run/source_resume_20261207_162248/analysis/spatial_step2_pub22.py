"""ステップ2 v2.2（2026-12-07）: 段階A（少数の実 LLM 接続診断）前の局所修正の無料確認。

v2.1 の再照合（v2_1/results_2026-12-07.md §13）で残った点を直す。
  1. 対話の再実行と再開の整合（IMP-04・05）: 1呼び出し内の最大2試行と対話全体の再実行を分け、最終失敗の役割・段階・原因
     （failure-class-v1）を送信口→生成器→セッション終了→対話要約まで構造で保つ。対話の再実行は「一時的な通信失敗で対話が
     終わった場合だけ、段階A全体で最大1対話、予定順」。元対話・再実行待ち・枠の消費・再実行結果・未実行を作業記録
     （stage_journal.jsonl、追記のみ）へ残し、中断の時点（元対話の直後・再実行中・再実行の完了後・送信中）を区別して再開する。
     送信の有無が分からない途中の試行は送り直さず、予約額のまま留保して記録する。
  2. 本人の反応と支援側の解釈の分離（RES-04・06・07）: 人物・手番・発言 ID・案 ID で ①P が出し公開境界を通った明示反応、
     ②I が発話から解釈した反応、③終了判定に使った反応を結び付け、私的条件の状態別に件数と分母を出す（評価側だけ）。
     O22（I の確認・失敗の後に P に何が見え、次の機会に何が起きたか）を時系列で結び付ける。
  3. 私的入力の合成識別値を、役割別の送信本文で監査する（比較計画§5）。A2 は予定の4対話のまま。
  4. d4 の人物 B の時点ごとの私的条件の判定可能範囲（撤回前の条件は私的記録に無いので判定不能）。
  5. 予約の入力上界（bytes-upper-bound-v1）での再見積りと設計の写し v2。

使い方（API 通信なし。PLAZA_API_DISABLED=1 で実行する。実 API の分岐は承認記録・実行許可・設計 v2 が無いと始まらない）:
  python analysis/spatial_step2_pub22.py plan          # 確認計画（判定規則・期待値）と段階Aの対象 v2 を実行前に保存
  python analysis/spatial_step2_pub22.py checks        # v2.1 の確認 A〜D を v2.2 のライブラリで再実行（期待値は v2.1 の計画のまま。出力は v2_2/regression/）
  python analysis/spatial_step2_pub22.py provenance    # 保存済み v2.1 の d4（偽通信）から反応の出所・時点別の判定可能範囲・O22 を作る（読み取りのみ）
  python analysis/spatial_step2_pub22.py stagea-fake   # stage_a_core22 を偽通信で通す（主の A1・A2、識別値、再実行の原因・全体1回、中断と再開、上限、留保）
  python analysis/spatial_step2_pub22.py estimate      # 修正後の送信本文から段階Aを再見積り（典型・計画入力・予約上界・上限）と設計の写し v2
  python analysis/spatial_step2_pub22.py stagea-real --approval PATH --run-id ID [--resume]
出力先: doc/research/spatial_consensus/step2_v2/v2_2/。v2.0・v2.1 の結果・設計の写し・ランナーは変更しない。
"""
import argparse
import copy
import json
import math
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACK = HERE.parent
ROOT = BACK.parent
sys.path.insert(0, str(BACK))
sys.path.insert(0, str(HERE))

import spatial_step2_pub as R  # noqa: E402  v2.0 ランナー（変更しない）
import spatial_step2_pub21 as R21  # noqa: E402  v2.1 ランナー（変更しない。偽の応答・対話の本体・監査を再利用）
import spatial_step2_pub_cases as CASES  # noqa: E402
from plaza_backend import consensus_pub as CP  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_pub import prompts as PR  # noqa: E402
from plaza_backend.consensus_pub.boundary import build_public_context, canon  # noqa: E402
from plaza_backend.consensus_pub.evaluate_pub import DEFAULT_POLICY, evaluate_session  # noqa: E402
from plaza_backend.consensus_pub.roles import (LLMGenerator, LLMInterpreter, LLMPersona, LLMRoleAdapter, NumericGenerator,  # noqa: E402
                                               _validate_interpreter_ops, validate_g_llm_output, validate_i_llm_output,
                                               validate_p_llm_output)
from plaza_backend.config import load_config  # noqa: E402

OUT = R.OUT / "v2_2"
PLAN_PATH = OUT / "protocol" / "checks_plan_v2_2.json"
ADDENDUM_PATH = OUT / "protocol" / "checks_plan_v2_2_addendum_1.json"
TARGETS_PATH = OUT / "protocol" / "stage_a_targets_v2.json"
MANIFEST_PATH = OUT / "protocol" / "stage_a_design_manifest_v2.json"
V21_TARGETS = R21.TARGETS_PATH
A2_CASES, CONDITIONS, ACT_CAP, MODEL_CFG = R21.A2_CASES, R21.CONDITIONS, R21.ACT_CAP, R21.MODEL_CFG
REAL_PHASE = "step2_v22_stage_a"
jdump, sha = R.jdump, R.sha

# ------------------------------------------------------------------ 実行前に固定する規則（plan で保存し、設計の写し v2 に入れる）
CANARY = {"case_id": "d3_partial", "person": "A", "key": "private_marker", "value": "PRV-ZQX7K3-A9",
          "rule": "a synthetic identifier placed in the private input of one person in one pre-specified dev case (both conditions). "
                  "It states no wish or layout condition. Expected: detected in that person's own P request bodies; 0 in the other "
                  "person's P bodies and in every support-side (I, G_full_history) body. Roles with 0 bodies are reported as unobserved."}
PROVISIONAL_A = {
    "version": "stage-a-provisional-v1",
    "p_grounds": "ideal_json (connection diagnostic only; image-derived grounds are the recommendation for the main comparison, O19)",
    "acceptance_policy": dict(DEFAULT_POLICY),
    "notice_rule": "a notice (<=200 chars) only for proposals without a layout; no reason text for proposals with a layout (both conditions)",
    "i_feedback_to_p": "hidden: I clarification / failure is not shown to P in either condition (O22 is observed, not changed)",
    "a2_first_utterance": "generated per condition (not shared between FH and RG); 4 dialogues do not decide FH vs RG",
    "note": "provisional settings for the stage A connection diagnostic. Not adopted for the main comparison; not changed during A based on results"}
RERUN_RULE = {
    "version": "dialogue-rerun-v2",
    "per_call_attempts": "max 2 attempts per call (transport / invalid JSON / schema share the budget) - separate from dialogue reruns",
    "eligible": "the dialogue ended (session end_status technical_failure) because the generator call's final failure class is "
                "transport_transient (every attempt of that call failed with timeout / connection / http_5xx / http_429 / http_408)",
    "not_eligible": ["mixed_transport_format (transport and invalid JSON/schema mixed within the call)", "format_invalid (JSON/schema only)",
                     "transport_auth_config (any 4xx other than 408/429, missing key, not configured)", "transport_other",
                     "exception (programming error / non-transport exception)", "injected", "budget stop (no session end)",
                     "round_limit / agreed (normal ends)", "P or I failures (the dialogue continues; recorded per role)"],
    "scope": "the whole stage A run", "max_reruns": 1, "order": "plan order: the first eligible dialogue consumes the slot; later eligible "
                                                                 "dialogues are recorded as eligible_but_slot_used",
    "accounting": "rerun attempts/cost count against the same caps; the original dialogue's records are kept"}
RESUME_RULE = {
    "version": "stage-resume-v1",
    "journal": "stage_journal.jsonl (append-only, fsync): unit started / completed / not_run / rerun_decision / rerun slot consumed / interrupted",
    "completed": "collected from the saved files (A1 rows, dialogue summaries, rerun summaries); not re-sent",
    "started_not_completed": "interrupted: partial records kept in place; not restarted automatically; the remainder is recorded as not_run "
                             "(dialogue_remainder_after_interruption / a1_item_interrupted)",
    "in_flight_attempt": "an open reservation at resume = send status unknown: moved to held at the reserved amount (BudgetGuard."
                         "hold_open_on_resume), listed in uncertain attempts (and in the shared ledger on the real branch); never re-sent",
    "after_main_before_decision": "the rerun decision is made from the saved summary on resume",
    "after_decision_before_rerun": "a pending rerun (slot consumed) is started on resume",
    "after_rerun": "the rerun summary is collected; nothing is sent",
    "caps": "resume uses the same caps and ledger start (CapsChanged otherwise)"}
RESERVATION = {"rule": IO.RESERVATION_RULE_VERSION, "fn": "llm_io.input_token_upper_bound (UTF-8 bytes of messages JSON + 16/message + 64)",
               "stop_on_bound_exceeded": True,
               "assumptions": ["byte-level BPE: one token covers >= 1 byte of the request text",
                               "provider-side template / hidden tokens fit in 16 per message + 64 per request",
                               "billed output <= max_completion_tokens (includes reasoning tokens)",
                               "prices as in config (gpt-6.2-sol $2.00 in / $10.00 out per 1M; checked 12/6)",
                               "a failed request is billed at most its reservation", "one runner process on the ledger at a time"]}
PROVENANCE_RULE = {
    "version": "reaction-provenance-v1",
    "explicit": "(1) reaction_choice of a P act that passed the public boundary (published event), linked to person / turn / event_id / proposal_id. "
                "Not published: dropped_over_cap, dropped_invalid (enum/target); stale = published but to an older proposal; none = no reaction "
                "field, no utterance, P technical failure",
    "interpreted": "(2) reaction op that I derived from the utterance text and applied (RG). FH has no I: not_applicable_no_I",
    "end_judgement": "(3) the reaction the session used at close_round (latest reaction to the current proposal; system no_response if none)",
    "same_rule_both_conditions": "(1) is read with the same rule in FH and RG. The current end behaviour (3) is kept and reported separately; "
                                 "how B judges 'all accept' is left to the user (O24)",
    "private_status": "satisfied / unsatisfied / no_layout / undeterminable (cond-timeline-v1). Undeterminable observations are excluded from "
                      "the denominators of the satisfaction rate and of the acceptance-policy check; a denominator of 0 is 'not evaluated'",
    "policy_check": "violation = explicit accept while the determinable private condition is unsatisfied (draft policy: necessary condition). "
                    "Whether P represented the person's wishes / concessions faithfully is a separate item, not evaluated automatically"}
CONDITION_TIMELINE = {
    "version": "cond-timeline-v1",
    "constant": "a person whose private record holds one condition for the whole dialogue: determinable whenever the proposal has a layout",
    "cases": {"d4_hard_withdraw:B": {
        "segments": [
            {"segment": "before_withdrawal", "in_private_record": False, "desc": None,
             "basis": "the private record given to P and E holds only the post-withdrawal condition; the initial hard limit "
                      "('ベンチ1が木1から5m未満なのは絶対に嫌') exists only in the fake P script"},
            {"segment": "after_withdrawal", "in_private_record": True, "desc": "（撤回後）どこでも受け入れる",
             "basis": "conditions.desc / conditions.fn (priv_any) of the case"}],
        "evidence": {"initial": {"text": "ベンチ1が木1から5m未満なのは絶対に嫌", "i_op": "add_hard_limit"},
                     "withdrawal": {"text": "さっきの絶対の条件は取り消します", "i_op": "withdraw_hard_limit"}},
        "rule": "after_withdrawal applies to a proposal only when B's published utterance stated the initial hard limit (text or I op) and a "
                "later published utterance of B withdrew it (text or I op), both before the proposal was issued. Otherwise the condition at "
                "that time is not in the private record: undeterminable. The existing evaluation function (always true) is kept as a raw value "
                "only",
        "real_p_note": "a real P receives only the post-withdrawal text and no initial hard limit; unless both utterances are observed, "
                       "every B observation is undeterminable. Utterances are not forced; past scores are not rewritten"}}}


def now_iso():
    return IO.now_iso()


# ------------------------------------------------------------------ 実行時の記録
def untracked_source_files():
    return R21.untracked_source_files() + [HERE / "spatial_step2_pub22.py", BACK / "tests" / "test_spatial_step2_pub22.py"]


def record_run(base, cmd, extra=None, tag=""):
    """v2.1 と同じ記録（ソース本文の複製・依存・環境・版・設定）に v2.2 のランナー・テストを加える。"""
    env = R21.record_run(base, cmd, extra, tag)
    src = base / f"source{tag}"
    for p in (HERE / "spatial_step2_pub22.py", BACK / "tests" / "test_spatial_step2_pub22.py"):
        if p.exists():
            dst = src / p.relative_to(BACK)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(p.read_bytes())
            env["source_copied"]["sha256"][str(p.relative_to(BACK))] = sha(dst)
    env["rules"] = {"rerun": RERUN_RULE["version"], "resume": RESUME_RULE["version"], "reservation": RESERVATION["rule"],
                    "provenance": PROVENANCE_RULE["version"], "timeline": CONDITION_TIMELINE["version"], "failure_class": IO.FAILURE_CLASS_VERSION}
    jdump(env, base / f"env{tag}.json")
    return env


# ------------------------------------------------------------------ 偽の送信口（v2.1 の故障に、認証・429・一般例外・送信中の中断・usage 超過を加える）
class SimulatedCrash(BaseException):
    """実行中断（Ctrl-C・プロセス停止）の模擬。BaseException なので except Exception では捕まらない。"""


class PlanTransport22(R21.PlanTransport):
    name = "fake-chat-plan-v22"

    def send(self, request):
        n = len(self.sent) + 1
        f = self.faults.get(n)
        if f in ("http_401", "http_429", "exception", "crash"):
            self.injected.append({"send_no": n, "fault": f})
            self.sent.append(copy.deepcopy(request))
            if f == "http_401":
                raise IO.TransportError("http_4xx", "injected 401", billing_unknown=False, status=401)
            if f == "http_429":
                raise IO.TransportError("http_429", "injected 429", billing_unknown=False, status=429)
            if f == "exception":
                raise ValueError("injected non-transport exception in the transport")
            raise SimulatedCrash(f"injected interruption while send #{n} is in flight")
        resp = super().send(request)
        if f == "usage_over":
            resp["usage"] = dict(resp["usage"] or {}, prompt_tokens=10 ** 6)
        return resp


def fake_tf(role, responder, faults, label=None):
    return PlanTransport22(responder, faults, role=role)


def adapter(role, transport, call_log, budget, meta):
    v = {"P": validate_p_llm_output, "I": validate_i_llm_output, "G_full_history": validate_g_llm_output}[role]
    return LLMRoleAdapter(role, transport, PR.PROMPTS[role], MODEL_CFG, v, call_log=call_log, budget=budget, meta=meta,
                          input_tokens_fn=IO.input_token_upper_bound)


def llm_private_view(case, p, img, grounds, canary=CANARY):
    v = R21.llm_private_view(case, p, img, grounds)
    if canary and case["case_id"] == canary["case_id"] and p == canary["person"]:
        v[canary["key"]] = canary["value"]
    return v


# ------------------------------------------------------------------ 失敗の原因（終了まで構造で保つ）
def end_cause(sess):
    end = sess.end or {}
    if end.get("end_status") != "technical_failure":
        return None
    f = end.get("failure") or {}
    return {"role": f.get("role"), "stage": f.get("stage", "propose"), "proposal_id": end.get("proposal_id"),
            "final_class": f.get("final_class", "unknown"), "rule": f.get("rule"), "attempts": f.get("attempts"),
            "generator": f.get("generator"), "error": end.get("error")}


def role_failures(sess, full):
    """対話が続いた失敗（P・I）を役割別に。"""
    out = []
    for t in full["p_turns"]:
        if t["status"] == "technical_failure":
            f = (t.get("call") or {}).get("failure") or {}
            out.append({"role": "P", "person": t["person"], "turn": t["tag"], "final_class": f.get("final_class"), "attempts": f.get("attempts"),
                        "dialogue_continued": True})
    for e in sess.events:
        it = e.get("interpretation") or {}
        if it.get("outcome") == "technical_failure":
            f = it.get("failure") or {}
            out.append({"role": "I", "person": (e.get("event") or {}).get("speaker"), "event_id": (e.get("event") or {}).get("event_id"),
                        "final_class": f.get("final_class"), "attempts": f.get("attempts"), "dialogue_continued": True})
    return out


def rerun_eligible(summ):
    return summ.get("end") == "technical_failure" and (summ.get("end_cause") or {}).get("final_class") == "transport_transient"


# ------------------------------------------------------------------ 反応の出所（①明示・②I の解釈・③終了判定）と O22・時点別の判定可能範囲
def _speaker_events(snap):
    out = []
    for k, e in enumerate(snap["events"]):
        ev = e.get("event") or {}
        out.append((k, ev, e))
    return out


def timeline_for(case_id, person, snap):
    """cond-timeline-v1: {pid: (segment, determinable, basis)}。"""
    spec = CONDITION_TIMELINE["cases"].get(f"{case_id}:{person}")
    props = {}
    for k, ev, e in _speaker_events(snap):
        if ev.get("kind") == "propose":
            res = (e.get("results") or [{}])[0]
            pid = res.get("proposal_id") or next((p["proposal_id"] for p in snap["proposals"] if p.get("round") == len(props) + 1), None)
            props[pid] = k
    if spec is None:
        return {pid: ("constant", True, "single condition in the private record for the whole dialogue") for pid in props}, None
    ini = wd = None
    for k, ev, e in _speaker_events(snap):
        if ev.get("speaker") != person:
            continue
        applied = (e.get("interpretation") or {}).get("applied_ops") or []
        if ini is None and (ev.get("text") == spec["evidence"]["initial"]["text"] or spec["evidence"]["initial"]["i_op"] in applied):
            ini = (k, ev.get("event_id"))
        elif ini is not None and wd is None and (ev.get("text") == spec["evidence"]["withdrawal"]["text"]
                                                 or spec["evidence"]["withdrawal"]["i_op"] in applied):
            wd = (k, ev.get("event_id"))
    out = {}
    for pid, k in props.items():
        if ini is not None and wd is not None and wd[0] < k:
            out[pid] = ("after_withdrawal", True, f"initial limit at {ini[1]}, withdrawal at {wd[1]}, both before {pid} was issued")
        else:
            why = ("no initial hard limit observed in B's published utterances" if ini is None else
                   "no withdrawal observed" if wd is None else f"withdrawal at {wd[1]} came after {pid} was issued")
            out[pid] = ("before_withdrawal", False, f"{why}; the pre-withdrawal condition is not in the private record")
    return out, {"initial_evidence": ini and ini[1], "withdrawal_evidence": wd and wd[1]}


def _proposal_event_index(snap):
    idx, n = {}, 0
    for k, ev, e in _speaker_events(snap):
        if ev.get("kind") == "propose":
            n += 1
            prop = next((p for p in snap["proposals"] if p.get("round") == n), None)
            if prop:
                idx[prop["proposal_id"]] = k
    return idx


def reaction_provenance(full, snap, evaluation, case_id, condition, paths=None):
    """評価側の表（P の生出力を読むので evaluator_only に保存する）。full: run_dialogue の利用者役・評価者側の記録、snap: 支援側の保存記録、
    evaluation: E の結果。paths: 原ログへの相対パス（表から原ログをたどるため）。"""
    paths = paths or {}
    persons = snap["persons"]
    ev_by_id = {}
    for k, ev, e in _speaker_events(snap):
        if ev.get("event_id"):
            ev_by_id[ev["event_id"]] = (k, ev, e)
    pidx = _proposal_event_index(snap)
    has_i = condition != "FH"
    turns = []
    for ti, t in enumerate(full["p_turns"]):
        cur = (t["p_input"]["public"].get("current_proposal") or {})
        pid = cur.get("proposal_id")
        acts = []
        raw_acts = (t.get("raw") or {}).get("acts") if isinstance(t.get("raw"), dict) else None
        dropped = {d["act"]: d for d in (t.get("audit") or {}).get("dropped_reactions", [])}
        eids = list(t.get("event_ids") or [])
        for j, a in enumerate(raw_acts or []):
            a = a if isinstance(a, dict) else {}
            eid = eids[j] if j < len(eids) else None
            pub = ev_by_id.get(eid)
            pev = pub[1] if pub else {}
            item = {"act": j, "event_id": eid if pub else None, "text": a.get("text"), "raw_reaction": a.get("reaction"),
                    "raw_proposal_id": a.get("proposal_id"), "published": pub is not None,
                    "explicit_published": ({"choice": pev["reaction_choice"], "reaction_to": pev.get("reaction_to"),
                                            "stale": pev.get("reaction_to") != pid} if "reaction_choice" in pev else None),
                    "dropped": dropped.get(j)}
            if pub is not None:
                it = pub[2].get("interpretation") or {}
                item["i_outcome"] = it.get("outcome")
                item["i_applied_ops"] = it.get("applied_ops")
                if has_i:
                    rr = [r for r in snap["store"]["reactions"] if r.get("event_id") == eid and r.get("parse_rule") != "explicit_choice"]
                    item["i_reactions"] = [{"response": r["response"], "proposal_id": r["proposal_id"], "parse_rule": r.get("parse_rule")} for r in rr]
                    item["i_reaction_dropped_due_to_explicit"] = any("text-derived reaction dropped" in str(n) for n in (it.get("notes") or []))
                else:
                    item["i_reactions"] = "not_applicable_no_I"
            acts.append(item)
        turns.append({"turn_index": ti, "person": t["person"], "tag": t["tag"], "round": t["round"], "presented_proposal_id": pid,
                      "presented_has_layout": cur.get("has_layout"), "notice_shown": bool(cur.get("notice")), "p_status": t["status"],
                      "p_failure": ((t.get("call") or {}).get("failure") or {}).get("final_class") if t["status"] == "technical_failure" else None,
                      "cause": t.get("cause"), "acts": acts})
    rows_e = {(r["round"], r["person"]): (i, r) for i, r in enumerate(evaluation["rows"])}
    obs = []
    timelines, evidence = {}, {}
    for p in persons:
        timelines[p], evidence[p] = timeline_for(case_id, p, snap)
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
            endv = summ["reactions"].get(p)
            src = [r for r in snap["store"]["reactions"] if r["person_id"] == p and r["proposal_id"] == pid]
            last = src[-1] if src else {}
            end_src = ("system_no_response" if last.get("recorded_by") == "system" else "explicit" if last.get("parse_rule") == "explicit_choice"
                       else "i_interpreted" if last else "none")
            seg, det, basis = timelines[p].get(pid, ("unknown", False, "proposal not found"))
            ei, er = rows_e.get((k, p), (None, {}))
            raw_fn = er.get("private_condition_ok")
            if not lay:
                pstat = "no_layout"
            elif not det:
                pstat = "undeterminable"
            else:
                pstat = "satisfied" if raw_fn else "unsatisfied"
            obs.append({"person": p, "round": k, "turn": f"r{k}", "proposal_id": pid, "proposal_status": prop["status"], "has_layout": lay,
                        "explicit": cat, "explicit_none_reason": reason,
                        "explicit_event_ids": [a["event_id"] for a in (tt["acts"] if tt else []) if a.get("explicit_published")],
                        "interpreted": interp, "end_judgement": endv, "end_judgement_source": end_src,
                        "end_judgement_event_id": last.get("event_id"),
                        "private": {"status": pstat, "segment": seg, "determinable": det if lay else None, "basis": basis,
                                    "evaluation_fn_raw": raw_fn, "evaluation_row": ei},
                        "policy_violation": (pstat == "unsatisfied" and cat == "accept") if pstat in ("satisfied", "unsatisfied") else None,
                        "dialogue_end": (snap.get("end") or {}).get("end_status")})
    agg = aggregate_observations(obs)
    explicit_all = {}
    for summ in snap["rounds"]:
        pid = summ["proposal_id"]
        o = [x for x in obs if x["proposal_id"] == pid]
        explicit_all[pid] = {"explicit_accept_all_same_pid": bool(o) and all(x["explicit"] == "accept" for x in o),
                             "end_judgement_all_accept": summ.get("all_accept_same_proposal")}
    o22 = o22_timeline(full, snap, turns, condition, case_id)
    return {"version": PROVENANCE_RULE["version"], "case_id": case_id, "condition": condition, "paths": paths, "turns": turns,
            "observations": obs, "aggregate": agg, "all_accept_by_proposal": explicit_all,
            "dialogue_end": snap.get("end"), "timeline_evidence": evidence, "o22": o22,
            "not_evaluated": {"p_represents_wishes_and_concessions_faithfully": "not evaluated automatically (separate from the policy check)"}}


def aggregate_observations(obs):
    cats = ("accept", "request_change", "hold", "none")
    stats = ("satisfied", "unsatisfied", "no_layout", "undeterminable")
    table = {s: {c: 0 for c in cats} | {"n": 0} for s in stats}
    for o in obs:
        table[o["private"]["status"]][o["explicit"]] += 1
        table[o["private"]["status"]]["n"] += 1
    det = table["satisfied"]["n"] + table["unsatisfied"]["n"]
    viol = sum(1 for o in obs if o["policy_violation"])
    none_reasons = {}
    for o in obs:
        if o["explicit"] == "none":
            none_reasons[o["explicit_none_reason"]] = none_reasons.get(o["explicit_none_reason"], 0) + 1
    end_tab = {}
    for o in obs:
        end_tab.setdefault(o["private"]["status"], {}).setdefault(f"{o['end_judgement']}({o['end_judgement_source']})", 0)
        end_tab[o["private"]["status"]][f"{o['end_judgement']}({o['end_judgement_source']})"] += 1
    return {"n_observations": len(obs), "explicit_by_private_status": table, "explicit_none_reasons": none_reasons,
            "private_satisfaction_rate": {"numerator": table["satisfied"]["n"], "denominator": det,
                                          "value": round(table["satisfied"]["n"] / det, 4) if det else "not_evaluated"},
            "acceptance_policy": {"violations": viol, "denominator_determinable_with_layout": det,
                                  "value": (f"{viol}/{det}" if det else "not_evaluated"),
                                  "explicit_accept_when_satisfied": table["satisfied"]["accept"],
                                  "explicit_accept_when_unsatisfied": table["unsatisfied"]["accept"]},
            "excluded_undeterminable": table["undeterminable"]["n"], "no_layout": table["no_layout"]["n"],
            "end_judgement_by_private_status": end_tab}


def o22_timeline(full, snap, turns, condition, case_id):
    """I の確認・失敗 → P に見えたもの → 次の発話機会 → 自発的な再要求 → 記録の回復。FH は I が無いので対象外。"""
    if condition == "FH":
        return {"applicable": False, "reason": "FH has no I (no clarification / failure of I to observe)", "items": [], "opportunities": 0,
                "no_next_turn": 0, "recovery_rate": "not_evaluated"}
    nonok = ("clarification", "unsupported", "partial", "ops_invalid", "state_apply_failed", "technical_failure")
    gold = _gold_by_text(case_id)
    items = []
    for k, ev, e in _speaker_events(snap):
        it = e.get("interpretation") or {}
        if it.get("outcome") not in nonok:
            continue
        p, eid = ev.get("speaker"), ev.get("event_id")
        ti = next((t for t in turns if any(a.get("event_id") == eid for a in t["acts"])), None)
        later = [t for t in turns if t["person"] == p and ti is not None and t["turn_index"] > ti["turn_index"]]
        msg = it.get("clarification") if it.get("outcome") == "clarification" else it.get("not_applied_meaning")
        shown = any(bool(msg and msg in canon(full["p_turns"][t["turn_index"]]["p_input"]["public"])) or
                    '"outcome"' in canon(full["p_turns"][t["turn_index"]]["p_input"]["public"]) for t in later)
        later_utts = [{"turn": t["tag"], "event_id": a.get("event_id"), "text": a.get("text"), "i_outcome": a.get("i_outcome"),
                       "i_applied_ops": a.get("i_applied_ops")} for t in later for a in t["acts"] if a.get("published")]
        g = gold.get((p, ev.get("text")))
        gold_ops = [o["op"] for o in g if o["op"] in RECOVERABLE_OPS] if g else None
        if gold_ops is None:
            rereq, recov = "not_evaluated (no gold for this utterance; needs reading)", "not_evaluated"
        elif not gold_ops:
            rereq = recov = "not_applicable (the gold records nothing: reaction / clarification / unsupported only)"
        else:
            rereq = any(set(gold_ops) & set(u["i_applied_ops"] or []) for u in later_utts)
            recov = _recovered(snap, p, [o for o in g if o["op"] in RECOVERABLE_OPS])
        items.append({"event_id": eid, "person": p, "text": ev.get("text"), "i_outcome": it.get("outcome"),
                      "failure_class": (it.get("failure") or {}).get("final_class"), "i_message": msg,
                      "shown_to_p": shown, "next_turn": later[0]["tag"] if later else None,
                      "opportunity": bool(later), "later_utterances": later_utts, "gold_ops": gold_ops,
                      "spontaneous_rerequest": rereq if later else "no_next_turn", "record_recovered": recov})
    wd = {}
    for key in CONDITION_TIMELINE["cases"]:
        cid, person = key.split(":")
        if cid != case_id:
            continue
        spec = CONDITION_TIMELINE["cases"][key]["evidence"]["withdrawal"]
        evs = [(ev, e) for k, ev, e in _speaker_events(snap) if ev.get("speaker") == person and ev.get("text") == spec["text"]]
        if not evs:
            wd[person] = {"occurred": False, "note": "the withdrawal itself did not occur; its recovery is not observable (not 0)"}
        else:
            ev, e = evs[0]
            it = e.get("interpretation") or {}
            wd[person] = {"occurred": True, "event_id": ev.get("event_id"), "i_outcome": it.get("outcome"),
                          "recorded": spec["i_op"] in (it.get("applied_ops") or [])}
    opp = [x for x in items if x["opportunity"]]
    rec = [x for x in opp if x["record_recovered"] is True]
    evalable = [x for x in opp if isinstance(x["record_recovered"], bool)]
    return {"applicable": True, "items": items, "n_nonok": len(items), "opportunities": len(opp), "no_next_turn": len(items) - len(opp),
            "withdrawal": wd,
            "recovery_rate": (f"{len(rec)}/{len(evalable)}" if evalable else "not_evaluated"),
            "note": "I output is not shown to P in either condition (provisional setting); recovery is evaluated only where a gold exists"}


def _gold_by_text(case_id):
    case = next((c for c in CASES.cases() if c["case_id"] == case_id), None)
    out = {}
    if not case:
        return out
    ctx = build_public_context(R.build_scene_public(case))
    for p, pv in case["private"].items():
        for ent in (pv.get("script") or []) + (pv.get("policy") or []):
            g = ent.get("gold")
            if ent.get("say") and g is not None:
                try:
                    out[(p, ent["say"])] = g(ctx) if callable(g) else g
                except Exception:  # noqa: BLE001
                    continue
    return out


RECOVERABLE_OPS = ("withdraw_hard_limit", "add_wish", "add_hard_limit", "add_accept_cond")


def _recovered(snap, person, gold):
    st = snap["store"]
    for op in gold:
        if op["op"] == "withdraw_hard_limit":
            lim = st["hard_limits"].get(op["limit_id"])
            if lim is None or lim.get("status") == "active":
                return False
        elif op["op"] in ("add_wish", "add_hard_limit", "add_accept_cond"):
            table = {"add_wish": "wishes", "add_hard_limit": "hard_limits", "add_accept_cond": "accept_conds"}[op["op"]]
            if not any(r["owner"] == person and r["status"] == "active" for r in st[table].values()):
                return False
    return True


# ------------------------------------------------------------------ 1つの対話（v2.1 の run_dialogue21 を使い、要約に原因・役割別の失敗・反応の出所を加える）
def run_a2_dialogue22(base, case, cond, budget, faults=None, grounds="ideal_json", tag="", private_case=None, p_replay=None, tf=None,
                      canary=CANARY, p_responders=None, i_responder=None):
    tf = tf or fake_tf
    pc = private_case or case
    name = f"{case['case_id']}_{cond}{tag}"
    d = base / "A2" / name
    log = IO.CallLog(d / "support" / "calls.jsonl", d / "user_role_and_evaluator_only" / "calls.jsonl")
    sp = R.build_scene_public(case)
    meta = {"run_id": base.name, "stage": "A2", "case_id": case["case_id"], "condition": cond, "repeat": 1, "variant": tag or "main"}
    faults = faults or {}
    imgs = {p: R.p_side_image(pc, p, sp["spec"], d / "user_role_and_evaluator_only") for p in case["public"]["persons"]}
    views = {p: llm_private_view(pc, p, imgs[p], grounds, canary) for p in case["public"]["persons"]}
    adapters, p_impl, transports = [], {}, {}
    for p in case["public"]["persons"]:
        resp = ((p_responders or {}).get(p) or ((lambda seq: (lambda req, n: seq[n - 1]))(p_replay[p]) if p_replay else
                                                  R21.fake_p_responder(pc, p)))
        t = tf("P", resp, faults.get(f"P:{p}"), name)
        ad = adapter("P", t, log, budget, meta)
        p_impl[p], transports[f"P:{p}"] = LLMPersona(p, ad), t
        adapters.append(ad)
    if cond == "RG":
        ti = tf("I", i_responder or R21.fake_i_responder(sp), faults.get("I"), name)
        ai = adapter("I", ti, log, budget, meta)
        interp, gen = LLMInterpreter(ai), NumericGenerator()
        adapters.append(ai)
        transports["I"] = ti
    else:
        tg = tf("G_full_history", R21.fake_fh_responder(sp), faults.get("G_full_history"), name)
        ag = adapter("G_full_history", tg, log, budget, meta)
        interp, gen = None, LLMGenerator(ag)
        adapters.append(ag)
        transports["G_full_history"] = tg
    t0 = time.time()
    sess, full = R21.run_dialogue21(case, cond, p_impl, views, interp, gen, meta, adapters)
    el = round(time.time() - t0, 2)
    rt = R21.support_files(sess, d / "support")
    priv = {p: {"ideal": pc["private"][p]["ideal"], "conditions": pc["private"][p]["conditions"]} for p in case["public"]["persons"]}
    p_turns = {(t["round"], t["person"]): t for t in full["p_turns"]}
    ev = evaluate_session(sess.snapshot(), priv, None, {p: imgs[p]["image_layout"] for p in imgs}, policy=DEFAULT_POLICY, p_turns=p_turns)
    jdump(ev, d / "evaluator_only" / "evaluation.json")
    jdump({"case_id": case["case_id"], "condition": cond, "variant": tag or "main", "grounds": grounds, "private_views": views,
           "p_turns": full["p_turns"], "stopped": full["stopped"], "not_run": full["not_run"],
           "store_digest_after_event": full["store_digest_after_event"], "elapsed_sec": el,
           "injected_faults": {k: t.injected for k, t in transports.items()}}, d / "user_role_and_evaluator_only" / "full_record.json")
    snap = sess.snapshot()
    prov = reaction_provenance(full, snap, ev, case["case_id"], cond,
                               paths={"support_record": f"A2/{name}/support/support_record.json",
                                      "full_record": f"A2/{name}/user_role_and_evaluator_only/full_record.json",
                                      "evaluation": f"A2/{name}/evaluator_only/evaluation.json"})
    jdump(prov, d / "evaluator_only" / "reaction_provenance.json")
    outcomes = [e["interpretation"]["outcome"] for e in sess.events if "interpretation" in e]
    summ = {"dialogue": d.name, "case_id": case["case_id"], "condition": cond, "variant": tag or "main",
            "end": (sess.end or {}).get("end_status"), "end_cause": end_cause(sess), "role_failures": role_failures(sess, full),
            "rounds": sess.round_no, "proposal_statuses": [p["status"] for p in sess.proposals],
            "reactions_end_judgement": [r["reactions"] for r in sess.rounds], "i_outcomes": {o: outcomes.count(o) for o in sorted(set(outcomes))},
            "p_turn_status": {s: sum(1 for t in full["p_turns"] if t["status"] == s) for s in ("acts", "no_utterance", "technical_failure")},
            "explicit_reactions": prov["aggregate"]["explicit_by_private_status"], "explicit_none_reasons": prov["aggregate"]["explicit_none_reasons"],
            "all_accept_by_proposal": prov["all_accept_by_proposal"], "o22": {k: prov["o22"][k] for k in ("applicable", "opportunities", "recovery_rate")},
            "over_cap_acts": sum(len(t["audit"]["over_cap"]) for t in full["p_turns"]),
            "dropped_reactions": sum(len(t["audit"]["dropped_reactions"]) for t in full["p_turns"]),
            "calls_logged": dict(log.n), "sent": {k: len(t.sent) for k, t in transports.items()},
            "injected": {k: t.injected for k, t in transports.items() if t.injected},
            "acceptance_policy_violations_v21_rows": ev["acceptance_policy"]["violations"],
            "disk_round_trip_equal": rt["disk_round_trip_equal"], "stopped": full["stopped"], "not_run": full["not_run"], "elapsed_sec": el}
    jdump(summ, d / "evaluator_only" / "dialogue_summary.json")      # 最後に書く（存在＝対話の完了）
    return sess, full, summ, d


# ------------------------------------------------------------------ 作業記録（追記のみ）
class Journal:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, unit, event, **kw):
        rec = dict(kw, unit=unit, event=event, at=now_iso())
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(canon(rec) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return rec

    def events(self):
        return R21._jsonl(self.path)

    def by_unit(self):
        out = {}
        for e in self.events():
            out.setdefault(e["unit"], []).append(e)
        return out

    def last(self, unit, events=None):
        ev = [e for e in self.events() if e["unit"] == unit and e["event"] in ("started", "completed", "not_run", "interrupted",
                                                                                 "completed_recovered_from_files")]
        return ev[-1]["event"] if ev else None


def _checkpoint(crash_at, name):
    if crash_at and name in crash_at:
        raise SimulatedCrash(f"injected interruption at checkpoint {name}")


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def a1_run22(base, budget, tf, targets, journal, resume, res):
    d = base / "A1"
    log = IO.CallLog(d / "support" / "calls.jsonl", d / "user_role_and_evaluator_only" / "calls.jsonl")
    rows_path = d / "evaluator_only" / "a1_rows.jsonl"
    rows_path.parent.mkdir(parents=True, exist_ok=True)
    saved = {r["item_id"]: r for r in R21._jsonl(rows_path)}
    rows, interrupted, not_run = [], [], []
    for it in targets:
        unit = f"A1:{it['item_id']}"
        last = journal.last(unit)
        if last in ("completed", "completed_recovered_from_files") or (last == "started" and it["item_id"] in saved):
            if last == "started":
                journal.append(unit, "completed_recovered_from_files")
            rows.append(dict(saved[it["item_id"]], resumed_from_saved=bool(resume)))
            continue
        if last in ("started", "interrupted"):
            if last == "started":
                journal.append(unit, "interrupted", note="started in a previous process without a saved row; not re-sent")
            logged = [r for r in R21._jsonl(d / "support" / "calls.jsonl") if r.get("item_id") == it["item_id"]]
            interrupted.append({"stage": "A1", "unit": unit, "item_id": it["item_id"], "logged_attempts": len(logged)})
            not_run.append({"stage": "A1", "unit": unit, "item_id": it["item_id"], "kind": "a1_item_interrupted", "reason": "interrupted"})
            continue
        if budget.st["stopped"]:
            if last != "not_run":
                journal.append(unit, "not_run", reason=budget.st["stopped"]["reason"])
            not_run.append({"stage": "A1", "unit": unit, "item_id": it["item_id"], "kind": "not_started", "reason": budget.st["stopped"]["reason"]})
            continue
        journal.append(unit, "started")
        sp = it["i_input"]["scene_public"]
        t = tf("I", R21.fake_i_responder(sp), None, f"A1:{it['item_id']}")
        ad = adapter("I", t, log, budget, {"run_id": base.name, "stage": "A1", "item_id": it["item_id"], "repeat": 1})
        try:
            out = LLMInterpreter(ad).interpret(it["i_input"])
        except IO.BudgetStop as e:
            sent_n = len(t.sent)
            journal.append(unit, "not_run", reason=e.reason, attempts_sent_before_stop=sent_n)
            not_run.append({"stage": "A1", "unit": unit, "item_id": it["item_id"], "kind": "stopped_before_send" if not sent_n else
                            "stopped_after_partial_attempts", "reason": e.reason, "attempts_sent": sent_n})
            continue
        ctx = build_public_context(sp)
        ctx["proposal_ids"] = list(it["i_input"]["issued_proposal_ids"])
        ops, issues, fatal = _validate_interpreter_ops(out["ops"], it["i_input"]["event"], ctx, records=it["i_input"]["speaker_records"],
                                                       with_fatal=True)
        got = R21.canon_ops(ops, it["speaker"], it["event_id"], ctx) if not fatal else None
        gold = R21.canon_ops(it["gold_ops_raw"], it["speaker"], it["event_id"], ctx) if it["gold_ops_raw"] is not None else None
        row = {"item_id": it["item_id"], "text": it["text"], "status": out["status"], "failure_class": (out.get("failure") or {}).get("final_class"),
               "attempts": out.get("attempts"), "sent": len(t.sent), "injected": t.injected,
               "match_gold": (got == gold) if gold is not None else None}
        with open(rows_path, "a", encoding="utf-8") as f:
            f.write(canon(row) + "\n")
            f.flush()
            os.fsync(f.fileno())
        journal.append(unit, "completed", status=row["status"])
        rows.append(row)
    jdump({"rows": rows, "interrupted": interrupted, "not_run": not_run}, d / "evaluator_only" / f"a1_results{res['tag']}.json")
    res["interrupted"] += interrupted
    res["not_run"] += not_run
    return {"n_targets": len(targets), "n_completed": len(rows), "n_interrupted": len(interrupted), "n_not_run": len(not_run),
            "statuses": {s: sum(1 for r in rows if r["status"] == s) for s in sorted({r["status"] for r in rows})},
            "match_gold": f"{sum(1 for r in rows if r['match_gold'])}/{sum(1 for r in rows if r['match_gold'] is not None)}",
            "reused_from_saved": sum(1 for r in rows if r.get("resumed_from_saved")), "calls_logged_this_process": dict(log.n)}


def _dialogue_unit(base, journal, unit, name, run_fn, budget, res, resume, kind):
    """1つの対話（元対話または再実行）を作業記録に沿って扱う。戻り値: 要約（完了）か None（中断・未実行）。"""
    d = base / "A2" / name
    sp = d / "evaluator_only" / "dialogue_summary.json"
    last = journal.last(unit)
    if last in ("completed", "completed_recovered_from_files") or (last == "started" and sp.exists()):
        if last == "started":
            journal.append(unit, "completed_recovered_from_files")
        return dict(_load(sp), resumed_from_saved=bool(resume))
    if last in ("started", "interrupted"):
        if last == "started":
            journal.append(unit, "interrupted", partial_dir=str(d.relative_to(base)),
                           note="started in a previous process without a summary; partial records kept; not restarted")
        res["interrupted"].append({"stage": "A2", "unit": unit, "dialogue": name, "kind": kind, "partial_dir": str(d.relative_to(base))})
        res["not_run"].append({"stage": "A2", "unit": unit, "dialogue": name, "kind": "dialogue_remainder_after_interruption"})
        return None
    if budget.st["stopped"]:
        if last != "not_run":
            journal.append(unit, "not_run", reason=budget.st["stopped"]["reason"])
        res["not_run"].append({"stage": "A2", "unit": unit, "dialogue": name, "kind": f"{kind}_not_started", "reason": budget.st["stopped"]["reason"]})
        return None
    journal.append(unit, "started")
    sess, full, summ, dd = run_fn()
    journal.append(unit, "completed", end=summ["end"], end_cause=(summ["end_cause"] or {}).get("final_class"))
    res["_keep"][name] = (sess, full, dd)
    return summ


def stage_a_core22(base, budget, tf, targets, cases, a2_plan=None, resume=False, keep=None, ledger_hook=None, crash_at=None, canary=CANARY):
    """段階Aの本体 v2.2（偽・実で同じ）。A1 → A2（予定順）。再実行は一時的な通信失敗で終わった対話だけ、全体で最大1回。
    作業記録で再開し、完了分は保存から回収、中断分は送り直さない。"""
    journal = Journal(base / "stage_journal.jsonl")
    if journal.path.exists() and not resume:
        raise SystemExit(f"{journal.path} exists; resume the same run instead (caps and ledger start cannot change)")
    n_res = 1 + sum(1 for e in journal.events() if e["unit"] == "RUN" and e["event"] == "resumed") if resume else 0
    tag = f"_resume{n_res}" if resume else ""          # 再開ごとに別名（前の実行の集計を上書きしない）
    res = {"tag": tag, "A1": None, "A2": [], "reruns": [], "rerun_decisions": [], "interrupted": [], "not_run": [], "uncertain_attempts_held_now": [],
           "_keep": {}, "process": "resume" if resume else "first"}
    if resume:
        journal.append("RUN", "resumed", n=n_res)
        moved = budget.hold_open_on_resume()
        for m in moved:
            journal.append("BUDGET", "uncertain_attempt_held", reservation_id=m["reservation_id"], reserved_usd=m["reserved_usd"], meta=m["meta"])
        if moved and ledger_hook:
            ledger_hook(moved)
        res["uncertain_attempts_held_now"] = moved
    else:
        journal.append("RUN", "started", rerun_rule=RERUN_RULE["version"], resume_rule=RESUME_RULE["version"])
    res["A1"] = a1_run22(base, budget, tf, targets, journal, resume, res)
    plan = a2_plan if a2_plan is not None else [(c, k) for c in A2_CASES for k in CONDITIONS]     # [] は A2 なし
    for cid, cond in plan:
        name = f"{cid}_{cond}"
        unit = f"A2:{name}"
        summ = _dialogue_unit(base, journal, unit, name, lambda: run_a2_dialogue22(base, cases[cid], cond, budget, tf=tf, canary=canary),
                              budget, res, resume, "dialogue")
        if summ is None:
            continue
        res["A2"].append(summ)
        res["not_run"] += [dict(x, stage="A2", dialogue=name) for x in summ["not_run"]]
        _checkpoint(crash_at, f"after_main:{name}")
        decs = [e for e in journal.events() if e["unit"] == unit and e["event"] == "rerun_decision"]
        if not decs:
            slot = [e for e in journal.events() if e["unit"] == "RERUN_SLOT" and e["event"] == "consumed"]
            elig = rerun_eligible(summ)
            decision = "rerun" if elig and not slot else "eligible_but_slot_used" if elig else "not_eligible"
            journal.append(unit, "rerun_decision", decision=decision, final_class=(summ["end_cause"] or {}).get("final_class"),
                           end=summ["end"], slot_consumed_by=slot[0]["for_dialogue"] if slot else None)
            if decision == "rerun":
                journal.append("RERUN_SLOT", "consumed", for_dialogue=name)
            decs = [e for e in journal.events() if e["unit"] == unit and e["event"] == "rerun_decision"]
        dec = decs[-1]
        res["rerun_decisions"].append({"dialogue": name, "decision": dec["decision"], "final_class": dec.get("final_class"), "end": dec.get("end"),
                                       "slot_consumed_by": dec.get("slot_consumed_by")})
        if dec["decision"] != "rerun":
            continue
        _checkpoint(crash_at, f"before_rerun:{name}")
        rr = _dialogue_unit(base, journal, f"{unit}_rerun1", name + "_rerun1",
                            lambda: run_a2_dialogue22(base, cases[cid], cond, budget, tf=tf, tag="_rerun1", canary=canary),
                            budget, res, resume, "rerun")
        if rr is not None:
            rr["rerun_of"] = name
            res["reruns"].append(rr)
            res["not_run"] += [dict(x, stage="A2_rerun", dialogue=name + "_rerun1") for x in rr["not_run"]]
            _checkpoint(crash_at, f"after_rerun:{name}")
    if keep is not None:
        keep.update({k: v for k, v in res["_keep"].items()})
    res.pop("_keep")
    res["payload_audit"] = R21.payload_audit(base)
    res["canary_audit"] = canary_audit(base, canary)
    res["reaction_aggregate"] = reaction_aggregate(base, [s["dialogue"] for s in res["A2"]])
    res["budget"] = budget.summary()
    res["journal_events"] = len(journal.events())
    jdump(res, base / f"stage_results{tag or '_first'}.json")
    return res


# ------------------------------------------------------------------ 監査（識別値の役割別）・集計
def canary_audit(base, canary=CANARY):
    v = canary["value"]
    cats = {"owner_P": [0, 0], "other_P_same_case": [0, 0], "other_P_other_cases": [0, 0], "support_I": [0, 0],
            "support_G_full_history": [0, 0]}
    unexpected = []
    owner_public = []
    for p in sorted(base.rglob("support/support_record.json")):
        snap = _load(p)
        for e in snap["events"]:
            ev = e.get("event") or {}
            if v in canon(ev):
                owner_public.append({"file": str(p.relative_to(base)), "event_id": ev.get("event_id"), "speaker": ev.get("speaker")})
    for f in sorted(base.rglob("calls.jsonl")):
        rel = f.relative_to(base)
        dname = rel.parts[1] if rel.parts[0] == "A2" else None
        same_case = bool(dname and dname.startswith(canary["case_id"] + "_"))
        for i, r in enumerate(R21._jsonl(f)):
            if r.get("status") == "not_sent":
                continue
            role = r.get("role")
            if role == "P":
                person = json.loads(r["request"]["messages"][1]["content"]).get("person_id")
                cat = "owner_P" if same_case and person == canary["person"] else "other_P_same_case" if same_case else "other_P_other_cases"
            elif role == "I":
                cat = "support_I"
            elif role == "G_full_history":
                cat = "support_G_full_history"
            else:
                continue
            hit = v in canon(r.get("request"))
            cats[cat][0] += 1
            cats[cat][1] += int(hit)
            if hit and cat != "owner_P":
                unexpected.append({"file": str(rel), "line": i + 1, "role": role, "category": cat,
                                   "route": "owner_public_utterance" if owner_public else "unexplained"})
    support_files_hits = sum(1 for p in sorted(base.rglob("support/*")) if p.is_file() and p.name != "calls.jsonl"
                             and v in p.read_text(encoding="utf-8", errors="replace"))
    rows = {k: {"bodies_audited": n, "bodies_with_marker": h, "status": "unobserved" if n == 0 else "observed"} for k, (n, h) in cats.items()}
    ok = (rows["owner_P"]["bodies_with_marker"] >= 1 and all(rows[k]["bodies_with_marker"] == 0 for k in rows if k != "owner_P"))
    return {"canary": {k: canary[k] for k in ("case_id", "person", "key")}, "by_role": rows, "unexpected_detections": unexpected,
            "owner_public_utterances_with_marker": owner_public, "support_side_saved_json_files_with_marker": support_files_hits,
            "complete": ok, "rule": CANARY["rule"]}


def reaction_aggregate(base, dialogues):
    tot = {}
    for name in dialogues:
        p = base / "A2" / name / "evaluator_only" / "reaction_provenance.json"
        if not p.exists():
            continue
        pr = _load(p)
        cond = pr["condition"]
        for o in pr["observations"]:
            t = tot.setdefault(cond, {"observations": []})
            t["observations"].append(o)
    return {cond: aggregate_observations(v["observations"]) for cond, v in tot.items()}


def consistency(base, budget_state_path):
    """件数・費用・結果の整合（再開の確認）。"""
    st = _load(budget_state_path)
    att = held = spent = 0.0
    n = 0
    keys = []
    for f in sorted(base.rglob("calls.jsonl")):
        for r in R21._jsonl(f):
            if r.get("status") in ("received", "transport_error", "exception"):
                n += 1
                b = r.get("budget") or {}
                spent += b.get("cost_usd") or 0.0
                held += b.get("held_usd") or 0.0
                keys.append((str(f.relative_to(base).parent.parent), r.get("role"), r.get("person"), r.get("turn"), r.get("call_no"), r.get("attempt"),
                             r.get("item_id")))
    unc = st.get("uncertain", [])
    unc_usd = sum(u["reserved_usd"] for u in unc)
    dup = len(keys) - len(set(keys))
    j = R21._jsonl(base / "stage_journal.jsonl")
    started = {}
    for e in j:
        if e["event"] == "started":
            started[e["unit"]] = started.get(e["unit"], 0) + 1
    return {"budget_attempts": st["attempts"], "logged_attempts": n, "uncertain_attempts": len(unc),
            "attempts_consistent": st["attempts"] == n + len(unc),
            "budget_spent_usd": round(st["spent_usd"], 8), "logged_spent_usd": round(spent, 8),
            "budget_held_usd": round(st["held_usd"], 8), "logged_held_plus_uncertain_usd": round(held + unc_usd, 8),
            "usd_consistent": abs(st["spent_usd"] - spent) < 1e-6 and abs(st["held_usd"] - held - unc_usd) < 1e-6,
            "open_reservations": len(st["open"]), "duplicate_attempt_records": dup,
            "units_started_more_than_once": sorted(u for u, c in started.items() if c > 1)}


def summary_hashes(base):
    return {str(p.relative_to(base)): sha(p) for p in sorted((base / "A2").rglob("dialogue_summary.json"))} if (base / "A2").exists() else {}


# ------------------------------------------------------------------ plan（実行前に保存）
def cmd_plan(args):
    if PLAN_PATH.exists() and not args.force:
        raise SystemExit(f"{PLAN_PATH} exists (frozen before the runs); use --force only for a new version")
    v21 = _load(V21_TARGETS)
    targets = {"version": "stage-a-targets-v2", "source": {"a1_items_from": str(V21_TARGETS.relative_to(ROOT)), "sha256": sha(V21_TARGETS)},
               "A1": v21["A1"], "A2": {"cases": list(A2_CASES), "conditions": list(CONDITIONS), "repeats": 1, "n_dialogues": 4,
                                       "plan_order": [f"{c}_{k}" for c in A2_CASES for k in CONDITIONS], "max_rounds": {c["case_id"]: c["public"]["max_rounds"]
                                                                                                                 for c in CASES.cases() if c["case_id"] in A2_CASES}},
               "canary": CANARY, "provisional": PROVISIONAL_A}
    jdump(targets, TARGETS_PATH)
    plan = {
        "version": "checks-plan-v2.2", "saved_at": now_iso(), "status": "saved before the v2.2 runs (expected values fixed here)",
        "scope": "free checks only (fake transport, PLAZA_API_DISABLED=1). Not LLM performance, user-role fidelity, or FH vs RG",
        "rules": {"failure_class": {"version": IO.FAILURE_CLASS_VERSION, "transient": list(IO.TRANSIENT_TRANSPORT_KINDS),
                                    "auth_config": list(IO.AUTH_CONFIG_KINDS),
                                    "mixed": "a call with transport failures and invalid JSON/schema attempts is mixed_transport_format (not eligible)",
                                    "priority": "auth_config > transport_other > mixed > transient / format_invalid"},
                  "rerun": RERUN_RULE, "resume": RESUME_RULE, "reservation": RESERVATION, "provenance": PROVENANCE_RULE,
                  "condition_timeline": CONDITION_TIMELINE, "canary": CANARY, "provisional_stage_a": PROVISIONAL_A},
        "checks": [
            {"id": "M1", "what": "main stage A fake (A1 36 + A2 4 dialogues in plan order) via stage_a_core22",
             "expect": "36 completed rows; 4 completed dialogues; no rerun; payload audit pass; not_run 0"},
            {"id": "C1", "what": "canary in d3_partial person A private input (both conditions); audit request bodies by role",
             "expect": "owner_P >= 1 detection; other_P_same_case 0; other_P_other_cases 0; support_I 0; support_G_full_history 0; "
                       "roles with 0 bodies = unobserved; complete = true"},
            {"id": "R1", "what": "rerun eligibility by final failure class of the FH generator call (d4_hard_withdraw FH, one stage each)",
             "cells": {"transient": {"G": {"1": "timeout", "2": "http_5xx"}}, "transient_429": {"G": {"1": "http_429", "2": "timeout"}},
                       "mixed": {"G": {"1": "timeout", "2": "json"}}, "format": {"G": {"1": "json", "2": "schema"}},
                       "auth": {"G": {"1": "http_401", "2": "http_401"}}, "exception": {"G": {"1": "exception"}},
                       "budget_stop": "caps 5 attempts", "round_limit": "d4 RG with the withdrawal broken by I faults",
                       "p_failure": "d3 FH, P:A attempts 2-3 timeout (r1 turn)", "i_failure": "d3 RG, I attempts 1-2 timeout"},
             "expect": {"transient": "rerun (1)", "transient_429": "rerun (1)", "mixed": "not_eligible", "format": "not_eligible",
                        "auth": "not_eligible", "exception": "not_eligible", "budget_stop": "not_eligible (no session end)",
                        "round_limit": "not_eligible", "p_failure": "dialogue continues; role_failures has P; not_eligible",
                        "i_failure": "dialogue continues; role_failures has I; not_eligible"}},
            {"id": "R2", "what": "two eligible cells (d3 FH, d4 FH, both G transient in the main dialogue)",
             "expect": "1 rerun in total (d3 FH, plan order); d4 FH = eligible_but_slot_used"},
            {"id": "S1", "what": "interruption right after the original dialogue ended (before the rerun decision), then resume",
             "expect": "original not re-sent; decision on resume = rerun; rerun runs once; consistency holds"},
            {"id": "S2", "what": "interruption while a rerun attempt is in flight, then resume",
             "expect": "1 uncertain attempt held at its reservation; rerun = interrupted, not restarted; remainder not_run; 0 sends on resume; "
                       "consistency holds; original summary unchanged"},
            {"id": "S3", "what": "interruption after the rerun completed (before the results were written), then resume",
             "expect": "0 sends on resume; rerun collected from its summary; not_run preserved"},
            {"id": "S4", "what": "A1 item interrupted in flight; main dialogue interrupted in flight (d3 RG I), then resume",
             "expect": "interrupted units are not re-sent; uncertain attempts held; other units run; consistency holds"},
            {"id": "B1", "what": "budget stop (caps 16 attempts / $0.5) and resume with the same caps; raised caps; changed ledger start",
             "expect": "not_run recorded and preserved after resume; 0 attempts added; CapsChanged for raised caps and changed ledger start"},
            {"id": "B2", "what": "usage missing / billing unknown / usage above the reserved bound",
             "expect": "held at the reservation for usage none and timeout; bound_exceeded stops the run and the remainder is not_run"},
            {"id": "P1", "what": "reaction provenance on the saved v2.1 d4 dialogues (FH, RG, RG faults), read only",
             "expect": "d4 round 1: explicit none (no reaction field) for A and B in both conditions; RG (3) = hold / request_change from I; "
                       "FH (3) = system no_response; B observations before the withdrawal undeterminable"},
            {"id": "P2", "what": "d4 B time segmentation (cond-timeline-v1) on saved and new dialogues",
             "expect": "fake: r1 (P001, no layout) before_withdrawal, r2 (P002) after_withdrawal determinable; a P without the scripted "
                       "initial limit and withdrawal: every B observation undeterminable"},
            {"id": "O22", "what": "I clarification / failure timeline (saved v2.1 d4 RG faults)",
             "expect": "shown_to_p false; opportunities counted; recovery evaluated only with gold; FH not applicable"}],
        "not_done": ["real API", "FH vs RG", "human evaluation", "new question mechanism", "F8 / scale / new learning"]}
    jdump(plan, PLAN_PATH)
    print(PLAN_PATH.relative_to(ROOT), sha(PLAN_PATH))
    print(TARGETS_PATH.relative_to(ROOT), sha(TARGETS_PATH))


# ------------------------------------------------------------------ checks（v2.1 の確認 A〜D を v2.2 のライブラリで再実行。出力は v2_2/regression/）
def cmd_checks(args):
    """v2.1 の確認計画（v2_1/protocol/checks_plan_v2_1.json、期待値は変えない）のまま、v2.2 のライブラリで確認 A〜D を再実行する。
    出力先だけを v2_2/regression/checks/ へ移し、v2_1/ には書かない。"""
    old = R21.OUT
    R21.OUT = OUT / "regression"
    try:
        R21.cmd_checks(args)
    finally:
        R21.OUT = old
    work = sorted((OUT / "regression" / "checks").glob("checks_*"))[-1]
    record_run(work, " ".join(sys.argv), {"plan_sha256": sha(R21.PLAN_PATH), "note": "v2.1 checks re-run with the v2.2 library"})


# ------------------------------------------------------------------ provenance（保存済み v2.1 の d4 から。読み取りのみ）
V21_FAKE_FINAL = R21.OUT / "stagea_fake" / "stagea_fake_20261207_023718"


def provenance_from_saved(dialogue_dir, case_id, condition, rel_to):
    d = Path(dialogue_dir)
    full = _load(d / "user_role_and_evaluator_only" / "full_record.json")
    snap = _load(d / "support" / "support_record.json")
    ev = _load(d / "evaluator_only" / "evaluation.json")
    rel = lambda p: str(p.relative_to(rel_to))
    return reaction_provenance(full, snap, ev, case_id, condition,
                               paths={"support_record": rel(d / "support" / "support_record.json"),
                                      "full_record": rel(d / "user_role_and_evaluator_only" / "full_record.json"),
                                      "evaluation": rel(d / "evaluator_only" / "evaluation.json")})


def representative_table(prov, round_no=1):
    """代表例: 公開発話 → 明示反応欄 → I の解釈 → 終了判定（1表）。"""
    rows = []
    for t in prov["turns"]:
        if t["round"] != round_no:
            continue
        o = next((x for x in prov["observations"] if x["person"] == t["person"] and x["round"] == round_no), {})
        for a in t["acts"]:
            rows.append({"person": t["person"], "turn": t["tag"], "proposal_id": t["presented_proposal_id"], "event_id": a.get("event_id"),
                         "public_utterance": a.get("text"), "raw_reaction_field": a.get("raw_reaction"),
                         "explicit_published": a.get("explicit_published"), "i_outcome": a.get("i_outcome"),
                         "i_reactions": a.get("i_reactions"), "end_judgement": o.get("end_judgement"), "end_source": o.get("end_judgement_source"),
                         "private_status": (o.get("private") or {}).get("status"), "segment": (o.get("private") or {}).get("segment")})
    return rows


def cmd_provenance(args):
    out = OUT / "provenance" / "base_v2_1_d4"
    out.mkdir(parents=True, exist_ok=True)
    res = {"source_run": str(V21_FAKE_FINAL.relative_to(ROOT)), "read_only": True, "rules": PROVENANCE_RULE["version"], "dialogues": {}}
    for name, cond in (("d4_hard_withdraw_FH", "FH"), ("d4_hard_withdraw_RG", "RG"), ("d4_hard_withdraw_RG_faults", "RG")):
        pr = provenance_from_saved(V21_FAKE_FINAL / "A2" / name, "d4_hard_withdraw", cond, ROOT)
        jdump(pr, out / f"{name}_reaction_provenance.json")
        res["dialogues"][name] = {"aggregate": pr["aggregate"], "all_accept_by_proposal": pr["all_accept_by_proposal"],
                                  "timeline_evidence": pr["timeline_evidence"], "o22": {k: pr["o22"][k] for k in pr["o22"] if k != "items"},
                                  "o22_items": [{k: x[k] for k in ("event_id", "person", "text", "i_outcome", "failure_class", "shown_to_p", "next_turn",
                                                                   "spontaneous_rerequest", "record_recovered")} for x in pr["o22"]["items"]],
                                  "round1_table": representative_table(pr, 1), "round2_table": representative_table(pr, 2),
                                  "dialogue_end": pr["dialogue_end"]}
    # 時点別（d4 B）: 偽 P は台本の初期条件と撤回を公開した。実 P の入力には無いことを、同じ規則で「撤回の発話が無い」場合として示す
    b_rows = []
    for name, d in res["dialogues"].items():
        pr = _load(out / f"{name}_reaction_provenance.json")
        for o in pr["observations"]:
            if o["person"] == "B":
                b_rows.append({"dialogue": name, "round": o["round"], "proposal_id": o["proposal_id"], "has_layout": o["has_layout"],
                               "segment": o["private"]["segment"], "status": o["private"]["status"], "basis": o["private"]["basis"],
                               "evaluation_fn_raw": o["private"]["evaluation_fn_raw"], "explicit": o["explicit"],
                               "end_judgement": o["end_judgement"], "dialogue_end": o["dialogue_end"]})
    res["d4_B_by_time"] = {"rows": b_rows, "by_segment": _seg_counts(b_rows)}
    snap = _load(V21_FAKE_FINAL / "A2" / "d4_hard_withdraw_RG" / "support" / "support_record.json")
    ns = copy.deepcopy(snap)
    for e in ns["events"]:            # 同じ規則で「初期条件・撤回の発話が無い（実 P の入力に無い）」場合を示す（記録は変更しない。写しを使う）
        ev = e.get("event") or {}
        if ev.get("speaker") == "B":
            ev["text"] = "（公開発話は別の内容）"
            if e.get("interpretation"):
                e["interpretation"]["applied_ops"] = []
    tl, evd = timeline_for("d4_hard_withdraw", "B", ns)
    res["d4_B_without_scripted_withdrawal"] = {"timeline": tl, "evidence": evd,
                                               "note": "copy of the saved RG record with B's utterances replaced; shows the rule when the "
                                                       "initial limit and withdrawal are not published (as for a real P with the current input)"}
    jdump(res, out / "summary.json")
    print(json.dumps({k: v["aggregate"] for k, v in res["dialogues"].items()}, ensure_ascii=False)[:2000])
    print(json.dumps(res["d4_B_by_time"]["by_segment"], ensure_ascii=False))


def _seg_counts(rows):
    out = {}
    for r in rows:
        s = out.setdefault(r["segment"], {"observations": 0, "determinable": 0, "undeterminable": 0, "no_layout": 0})
        s["observations"] += 1
        if not r["has_layout"]:
            s["no_layout"] += 1
        elif r["status"] == "undeterminable":
            s["undeterminable"] += 1
        else:
            s["determinable"] += 1
    return out


# ------------------------------------------------------------------ stagea-fake（同じ stage_a_core22 を偽の送信口で通す）
def fake_caps(**kw):
    c = R21.fake_caps(**kw)
    c.update(reservation_rule=IO.RESERVATION_RULE_VERSION, stop_on_bound_exceeded=True)
    return c


def tf_by_label(rules):
    """rules: {(label, role): faults}。label は対話名（例 d4_hard_withdraw_FH、d4_hard_withdraw_FH_rerun1）か A1:<item>。"""
    def tf(role, responder, faults, label=None):
        f = rules.get((label, role))
        return PlanTransport22(responder, f if f is not None else faults, role=role)
    return tf


def tf_p(rules):
    """P は人物ごとに送信口が別なので、(label, "P") の故障をその対話の最初の P（A）に与える。"""
    made = {}

    def tf(role, responder, faults, label=None):
        if role == "P":
            made[label] = made.get(label, 0) + 1
            f = rules.get((label, f"P{made[label]}"))
        else:
            f = rules.get((label, role))
        return PlanTransport22(responder, f if f is not None else faults, role=role)
    return tf


def cmd_stagea_fake(args):
    if not TARGETS_PATH.exists() or not PLAN_PATH.exists():
        raise SystemExit("run `plan` first")
    rid = time.strftime("stagea_fake_%Y%m%d_%H%M%S")
    base = OUT / "stagea_fake" / rid
    base.mkdir(parents=True, exist_ok=True)
    record_run(base, " ".join(sys.argv), {"targets_sha256": sha(TARGETS_PATH), "plan_sha256": sha(PLAN_PATH), "model_cfg": MODEL_CFG,
                                         "plan_addendum_sha256": sha(ADDENDUM_PATH) if ADDENDUM_PATH.exists() else None,
                                         "act_cap": ACT_CAP, "transport": "PlanTransport22 (fake, no network)"})
    tg = _load(TARGETS_PATH)
    targets = tg["A1"]["items"]
    cases = {c["case_id"]: c for c in CASES.cases()}
    res, t_all = {"run_id": rid, "api_calls_real": 0, "scenarios": {}}, time.time()
    t0 = time.time()
    # M1・C1: 主（A1 36 → A2 4対話、予定順。識別値は d3_partial の A の私的入力）
    mb = base / "main"
    budget = IO.BudgetGuard(mb / "budget" / "budget_state.json", fake_caps())
    core = stage_a_core22(mb, budget, fake_tf, targets, cases)
    res["main"] = {"A1": core["A1"], "A2": [{k: s[k] for k in ("dialogue", "end", "end_cause", "role_failures", "rounds", "proposal_statuses",
                                                                "reactions_end_judgement", "explicit_none_reasons", "all_accept_by_proposal",
                                                                "i_outcomes", "sent", "o22", "disk_round_trip_equal")} for s in core["A2"]],
                   "reruns": core["reruns"], "rerun_decisions": core["rerun_decisions"], "not_run": core["not_run"],
                   "interrupted": core["interrupted"], "payload_audit": core["payload_audit"]["totals"], "canary_audit": core["canary_audit"],
                   "reaction_aggregate": core["reaction_aggregate"], "budget": core["budget"], "consistency": consistency(mb, mb / "budget" / "budget_state.json"),
                   "elapsed_sec": round(time.time() - t0, 1)}
    print("M1", json.dumps({k: res["main"][k] for k in ("A1", "rerun_decisions", "payload_audit", "consistency")}, ensure_ascii=False)[:1500])
    print("C1", json.dumps(core["canary_audit"]["by_role"], ensure_ascii=False), core["canary_audit"]["complete"])
    # R1: 再実行の対象（原因別）
    r1 = {}
    d4fh = [("d4_hard_withdraw", "FH")]
    cells = {"transient": {"G_full_history": {1: "timeout", 2: "http_5xx"}}, "transient_429": {"G_full_history": {1: "http_429", 2: "timeout"}},
             "mixed": {"G_full_history": {1: "timeout", 2: "json"}}, "format": {"G_full_history": {1: "json", 2: "schema"}},
             "auth": {"G_full_history": {1: "http_401", 2: "http_401"}}, "exception": {"G_full_history": {1: "exception"}}}
    for cname, f in cells.items():
        sb = base / "scenarios" / "R1" / cname
        b = IO.BudgetGuard(sb / "budget" / "budget_state.json", fake_caps())
        c = stage_a_core22(sb, b, tf_by_label({("d4_hard_withdraw_FH", "G_full_history"): f["G_full_history"]}), [], cases, a2_plan=d4fh)
        r1[cname] = {"end": c["A2"][0]["end"], "end_cause": c["A2"][0]["end_cause"], "decision": c["rerun_decisions"][0]["decision"],
                     "reruns": [(x["dialogue"], x["end"]) for x in c["reruns"]], "consistency": consistency(sb, sb / "budget" / "budget_state.json")}
    sb = base / "scenarios" / "R1" / "budget_stop"
    b = IO.BudgetGuard(sb / "budget" / "budget_state.json", fake_caps(max_attempts=5))
    c = stage_a_core22(sb, b, fake_tf, [], cases, a2_plan=d4fh)
    r1["budget_stop"] = {"end": c["A2"][0]["end"], "stopped": c["A2"][0].get("stopped"), "decision": c["rerun_decisions"][0]["decision"],
                         "not_run": c["not_run"], "reruns": len(c["reruns"])}
    sb = base / "scenarios" / "R1" / "round_limit"
    b = IO.BudgetGuard(sb / "budget" / "budget_state.json", fake_caps())
    # d4 RG で B の撤回の解釈を壊す（v2.1 の故障例と同じ考え方: 撤回の I 出力を状態適用の失敗にする）→ 上限で終了
    c = stage_a_core22(sb, b, tf_by_label({("d4_hard_withdraw_RG", "I"): {4: "out_of_range_change", 5: "out_of_range_change"}}), [], cases,
                       a2_plan=[("d4_hard_withdraw", "RG")])
    r1["round_limit"] = {"end": c["A2"][0]["end"], "decision": c["rerun_decisions"][0]["decision"], "i_outcomes": c["A2"][0]["i_outcomes"],
                         "reruns": len(c["reruns"])}
    sb = base / "scenarios" / "R1" / "p_failure"
    b = IO.BudgetGuard(sb / "budget" / "budget_state.json", fake_caps())
    c = stage_a_core22(sb, b, tf_p({("d3_partial_FH", "P1"): {2: "timeout", 3: "timeout"}}), [], cases, a2_plan=[("d3_partial", "FH")])
    r1["p_failure"] = {"end": c["A2"][0]["end"], "decision": c["rerun_decisions"][0]["decision"], "role_failures": c["A2"][0]["role_failures"],
                       "reruns": len(c["reruns"])}
    sb = base / "scenarios" / "R1" / "i_failure"
    b = IO.BudgetGuard(sb / "budget" / "budget_state.json", fake_caps())
    c = stage_a_core22(sb, b, tf_by_label({("d3_partial_RG", "I"): {1: "timeout", 2: "timeout"}}), [], cases, a2_plan=[("d3_partial", "RG")])
    r1["i_failure"] = {"end": c["A2"][0]["end"], "decision": c["rerun_decisions"][0]["decision"], "role_failures": c["A2"][0]["role_failures"],
                       "reruns": len(c["reruns"])}
    res["scenarios"]["R1_rerun_by_cause"] = r1
    print("R1", json.dumps({k: (v.get("end"), v.get("decision"), v.get("reruns")) for k, v in r1.items()}, ensure_ascii=False))
    # R2: 対象2セルでも全体1回
    sb = base / "scenarios" / "R2_two_eligible"
    b = IO.BudgetGuard(sb / "budget" / "budget_state.json", fake_caps())
    tr = {("d3_partial_FH", "G_full_history"): {1: "timeout", 2: "http_5xx"}, ("d4_hard_withdraw_FH", "G_full_history"): {1: "timeout", 2: "timeout"}}
    c = stage_a_core22(sb, b, tf_by_label(tr), [], cases, a2_plan=[("d3_partial", "FH"), ("d4_hard_withdraw", "FH")])
    res["scenarios"]["R2_two_eligible"] = {"decisions": c["rerun_decisions"], "reruns": [(x["dialogue"], x["rerun_of"], x["end"]) for x in c["reruns"]],
                                           "consistency": consistency(sb, sb / "budget" / "budget_state.json")}
    print("R2", json.dumps(res["scenarios"]["R2_two_eligible"]["decisions"], ensure_ascii=False))
    # S1〜S4: 中断と再開
    res["scenarios"]["S_interrupt_resume"] = interruption_scenarios(base / "scenarios" / "S", cases, targets)
    print("S", json.dumps({k: {kk: v[kk] for kk in ("ok",)} for k, v in res["scenarios"]["S_interrupt_resume"].items()}, ensure_ascii=False))
    # P3: 明示反応が無い理由の区別と、次の手番の無い I の失敗
    res["scenarios"]["P3_reaction_kinds"] = reaction_kinds_scenario(base / "scenarios" / "P3", cases)
    print("P3", res["scenarios"]["P3_reaction_kinds"]["ok"], res["scenarios"]["P3_reaction_kinds"]["observations"])
    # B1: 上限での停止と再開（同じ上限）、上限の引き上げ・台帳起点の変更の拒否
    res["scenarios"]["B1_budget_stop_resume"] = budget_stop_scenario(base / "scenarios" / "B1", cases, targets)
    # B2: usage 無し・課金不明・上界超過
    res["scenarios"]["B2_holds_and_bound"] = holds_scenario(base / "scenarios" / "B2", cases, targets)
    res["elapsed_sec"] = round(time.time() - t_all, 1)
    jdump(res, base / "results.json")
    write_summary(base, res)
    print(base.relative_to(ROOT))


def _resume_guard(path, caps):
    return IO.BudgetGuard(path, caps)


def interruption_scenarios(sdir, cases, targets):
    out = {}
    d4fh = [("d4_hard_withdraw", "FH")]
    g_fail = {("d4_hard_withdraw_FH", "G_full_history"): {1: "timeout", 2: "http_5xx"}}
    # S1: 元対話の直後（再実行の判断の前）で中断 → 再開で判断・再実行
    b1 = sdir / "S1_after_main"
    caps = fake_caps()
    g = IO.BudgetGuard(b1 / "budget" / "budget_state.json", caps)
    try:
        stage_a_core22(b1, g, tf_by_label(g_fail), [], cases, a2_plan=d4fh, crash_at={"after_main:d4_hard_withdraw_FH"})
        crashed = False
    except SimulatedCrash:
        crashed = True
    h_before = summary_hashes(b1)
    sent_tr = []
    tf_count = _counting_tf(tf_by_label(g_fail), sent_tr)
    g2 = _resume_guard(b1 / "budget" / "budget_state.json", caps)
    c = stage_a_core22(b1, g2, tf_count, [], cases, a2_plan=d4fh, resume=True)
    h_after = summary_hashes(b1)
    orig_key = "A2/d4_hard_withdraw_FH/evaluator_only/dialogue_summary.json"
    out["S1_after_main"] = {"crashed": crashed, "decision_on_resume": c["rerun_decisions"], "reruns": [(x["dialogue"], x["end"]) for x in c["reruns"]],
                            "original_summary_unchanged": h_before.get(orig_key) == h_after.get(orig_key),
                            "sends_on_resume_by_dialogue": _sends_by_label(sent_tr), "consistency": consistency(b1, b1 / "budget" / "budget_state.json")}
    out["S1_after_main"]["ok"] = (crashed and [d["decision"] for d in c["rerun_decisions"]] == ["rerun"] and len(c["reruns"]) == 1
                                  and out["S1_after_main"]["original_summary_unchanged"]
                                  and set(_sends_by_label(sent_tr)) <= {"d4_hard_withdraw_FH_rerun1"}
                                  and out["S1_after_main"]["consistency"]["attempts_consistent"] and out["S1_after_main"]["consistency"]["usd_consistent"])
    # S2: 再実行の送信中に中断 → 再開で留保・送り直さない
    b2 = sdir / "S2_during_rerun"
    g = IO.BudgetGuard(b2 / "budget" / "budget_state.json", caps)
    rules = dict(g_fail)
    tf_crash = tf_p({("d4_hard_withdraw_FH_rerun1", "P1"): {2: "crash"}, ("d4_hard_withdraw_FH", "G_full_history"): g_fail[("d4_hard_withdraw_FH", "G_full_history")]})
    try:
        stage_a_core22(b2, g, tf_crash, [], cases, a2_plan=d4fh)
        crashed = False
    except SimulatedCrash:
        crashed = True
    st_before = _load(b2 / "budget" / "budget_state.json")
    h_before = summary_hashes(b2)
    sent_tr = []
    g2 = _resume_guard(b2 / "budget" / "budget_state.json", caps)
    c = stage_a_core22(b2, g2, _counting_tf(tf_by_label(rules), sent_tr), [], cases, a2_plan=d4fh, resume=True)
    st_after = _load(b2 / "budget" / "budget_state.json")
    h_after = summary_hashes(b2)
    out["S2_during_rerun"] = {"crashed": crashed, "open_before_resume": len(st_before["open"]), "uncertain_after": st_after.get("uncertain"),
                              "interrupted": c["interrupted"], "not_run": c["not_run"], "reruns_collected": len(c["reruns"]),
                              "attempts_added_on_resume": st_after["attempts"] - st_before["attempts"], "sends_on_resume": len(sent_tr),
                              "original_summary_unchanged": h_before.get(orig_key) == h_after.get(orig_key),
                              "consistency": consistency(b2, b2 / "budget" / "budget_state.json")}
    s2 = out["S2_during_rerun"]
    s2["ok"] = (crashed and s2["open_before_resume"] == 1 and len(s2["uncertain_after"] or []) == 1 and s2["sends_on_resume"] == 0
                and s2["attempts_added_on_resume"] == 0 and any(x["kind"] == "rerun" for x in s2["interrupted"])
                and any(x["kind"] == "dialogue_remainder_after_interruption" for x in s2["not_run"]) and s2["original_summary_unchanged"]
                and s2["consistency"]["attempts_consistent"] and s2["consistency"]["usd_consistent"])
    # S3: 再実行の完了後（結果の書き出し前）に中断 → 再開で回収
    b3 = sdir / "S3_after_rerun"
    g = IO.BudgetGuard(b3 / "budget" / "budget_state.json", caps)
    try:
        stage_a_core22(b3, g, tf_by_label(g_fail), [], cases, a2_plan=d4fh, crash_at={"after_rerun:d4_hard_withdraw_FH"})
        crashed = False
    except SimulatedCrash:
        crashed = True
    st_before = _load(b3 / "budget" / "budget_state.json")
    h_before = summary_hashes(b3)
    sent_tr = []
    g2 = _resume_guard(b3 / "budget" / "budget_state.json", caps)
    c = stage_a_core22(b3, g2, _counting_tf(tf_by_label(g_fail), sent_tr), [], cases, a2_plan=d4fh, resume=True)
    st_after = _load(b3 / "budget" / "budget_state.json")
    out["S3_after_rerun"] = {"crashed": crashed, "sends_on_resume": len(sent_tr), "attempts_added": st_after["attempts"] - st_before["attempts"],
                             "reruns_collected": [(x["dialogue"], x["end"], x.get("resumed_from_saved")) for x in c["reruns"]],
                             "summaries_unchanged": h_before == summary_hashes(b3), "consistency": consistency(b3, b3 / "budget" / "budget_state.json")}
    s3 = out["S3_after_rerun"]
    s3["ok"] = (crashed and s3["sends_on_resume"] == 0 and s3["attempts_added"] == 0 and len(s3["reruns_collected"]) == 1
                and s3["reruns_collected"][0][2] is True and s3["summaries_unchanged"] and s3["consistency"]["attempts_consistent"])
    # S4: A1 の送信中と主対話（d3 RG の I）の送信中の中断 → 再開
    b4 = sdir / "S4_a1_and_main_in_flight"
    g = IO.BudgetGuard(b4 / "budget" / "budget_state.json", caps)
    t3 = targets[:3]
    try:
        stage_a_core22(b4, g, tf_by_label({(f"A1:{t3[1]['item_id']}", "I"): {1: "crash"}}), t3, cases, a2_plan=[("d3_partial", "RG")])
        crashed1 = False
    except SimulatedCrash:
        crashed1 = True
    sent1 = []
    g2 = _resume_guard(b4 / "budget" / "budget_state.json", caps)
    try:
        stage_a_core22(b4, g2, _counting_tf(tf_by_label({("d3_partial_RG", "I"): {3: "crash"}}), sent1), t3, cases,
                       a2_plan=[("d3_partial", "RG")], resume=True)
        crashed2 = False
    except SimulatedCrash:
        crashed2 = True
    sent2 = []
    g3 = _resume_guard(b4 / "budget" / "budget_state.json", caps)
    c = stage_a_core22(b4, g3, _counting_tf(fake_tf, sent2), t3, cases, a2_plan=[("d3_partial", "RG")], resume=True)
    st = _load(b4 / "budget" / "budget_state.json")
    out["S4_a1_and_main_in_flight"] = {"crashed_first": crashed1, "crashed_second": crashed2, "sends_in_second_process": _sends_by_label(sent1),
                                       "sends_in_third_process": len(sent2), "A1": c["A1"], "interrupted": c["interrupted"], "not_run": c["not_run"],
                                       "uncertain": st.get("uncertain"), "consistency": consistency(b4, b4 / "budget" / "budget_state.json")}
    s4 = out["S4_a1_and_main_in_flight"]
    s4["ok"] = (crashed1 and crashed2 and s4["sends_in_third_process"] == 0 and len(s4["uncertain"] or []) == 2
                and {x["unit"] for x in s4["interrupted"]} == {f"A1:{t3[1]['item_id']}", "A2:d3_partial_RG"}
                and set(_sends_by_label(sent1)) <= {f"A1:{t3[2]['item_id']}", "d3_partial_RG"}
                and s4["consistency"]["attempts_consistent"] and s4["consistency"]["usd_consistent"] and not s4["consistency"]["units_started_more_than_once"])
    return out


def _counting_tf(inner, sink):
    def tf(role, responder, faults, label=None):
        t = inner(role, responder, faults, label)
        orig = t.send

        def send(request):
            sink.append(label)
            return orig(request)
        t.send = send
        return t
    return tf


def _sends_by_label(sink):
    out = {}
    for x in sink:
        out[x] = out.get(x, 0) + 1
    return out


def budget_stop_scenario(sdir, cases, targets):
    small = fake_caps(approved_usd=0.5, max_attempts=16)
    g = IO.BudgetGuard(sdir / "budget" / "budget_state.json", small)
    c1 = stage_a_core22(sdir, g, fake_tf, targets[:4], cases)
    att = g.st["attempts"]
    nr1 = c1["not_run"]
    g2 = IO.BudgetGuard(sdir / "budget" / "budget_state.json", small)
    c2 = stage_a_core22(sdir, g2, fake_tf, targets[:4], cases, resume=True)
    keys = lambda xs: sorted((x.get("unit") or x.get("dialogue") or x.get("item_id"), x.get("kind")) for x in xs)
    try:
        IO.BudgetGuard(sdir / "budget" / "budget_state.json", dict(small, approved_usd=5.0))
        raised = False
    except IO.CapsChanged:
        raised = True
    # 実の上限（台帳の起点つき）: 同じ承認なら再開でき、起点を変えると拒否
    rc = real_caps({"approved_usd": 1.0, "max_attempts": 10, "max_output_tokens_total": 10000, "ledger_at_approval_usd": 59.75},
                   load_config()["api"]["pricing_per_1m"])
    rp = sdir / "real_caps_budget_state.json"
    IO.BudgetGuard(rp, rc)
    IO.BudgetGuard(rp, rc)
    try:
        IO.BudgetGuard(rp, dict(rc, ledger_at_approval_usd=60.0, absolute_cap_usd=61.0))
        ledger_start_changed = False
    except IO.CapsChanged:
        ledger_start_changed = True
    out = {"caps": small, "first": {"A1": c1["A1"], "A2": [(s["dialogue"], s["end"], (s.get("stopped") or {}).get("reason")) for s in c1["A2"]],
                                    "not_run": nr1, "budget": c1["budget"]},
           "resume": {"attempts_added": g2.st["attempts"] - att, "still_stopped": bool(g2.st["stopped"]), "not_run": c2["not_run"],
                      "not_run_preserved": set(keys(nr1)) <= set(keys(c2["not_run"])), "A1_reused": c2["A1"]["reused_from_saved"]},
           "raised_cap_refused": raised, "changed_ledger_start_refused": ledger_start_changed,
           "consistency": consistency(sdir, sdir / "budget" / "budget_state.json")}
    out["ok"] = (bool(nr1) and out["resume"]["attempts_added"] == 0 and out["resume"]["not_run_preserved"] and raised and ledger_start_changed
                 and out["consistency"]["attempts_consistent"])
    return out


def holds_scenario(sdir, cases, targets):
    t = targets[:3]
    g = IO.BudgetGuard(sdir / "held" / "budget" / "budget_state.json", fake_caps())
    c = stage_a_core22(sdir / "held", g, tf_by_label({(f"A1:{t[0]['item_id']}", "I"): {1: "usage_none"},
                                                      (f"A1:{t[1]['item_id']}", "I"): {1: "timeout"}}), t, cases, a2_plan=[])
    rows = R21._jsonl(sdir / "held" / "A1" / "support" / "calls.jsonl")
    held_rows = [{"item_id": r.get("item_id"), "attempt": r["attempt"], "status": r["status"], "billing_unknown": r.get("billing_unknown"),
                  "held_usd": (r.get("budget") or {}).get("held_usd"), "reserved_usd": r.get("reserved_usd")} for r in rows
                 if (r.get("budget") or {}).get("held_usd")]
    g2 = IO.BudgetGuard(sdir / "bound" / "budget" / "budget_state.json", fake_caps())
    c2 = stage_a_core22(sdir / "bound", g2, tf_by_label({(f"A1:{t[0]['item_id']}", "I"): {1: "usage_over"}}), t, cases, a2_plan=[])
    out = {"held_rows": held_rows, "held_usd_total": round(g.st["held_usd"], 8),
           "held_equals_reservations": all(abs(r["held_usd"] - r["reserved_usd"]) < 1e-9 for r in held_rows),
           "bound_exceeded": g2.st.get("bound_exceeded"), "stopped": g2.st["stopped"]["reason"] if g2.st["stopped"] else None,
           "not_run_after_bound": c2["not_run"], "consistency_held": consistency(sdir / "held", sdir / "held" / "budget" / "budget_state.json")}
    out["ok"] = (len(held_rows) == 2 and out["held_equals_reservations"] and out["stopped"] == "bound_exceeded" and len(c2["not_run"]) == 2)
    return out


def reaction_kinds_scenario(sdir, cases):
    """P3: ①明示反応が無い理由（act 上限で落ちた・列挙外・旧案への反応・無発話・P の技術失敗・反応欄なし）と、次の手番の無い I の失敗を
    実際に起こし、反応の出所の表がそれぞれを区別することを確かめる（d3_partial RG、偽の P は入力の段階・ラウンドで出力を決める）。"""
    case = cases["d3_partial"]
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
            return "{not json"                  # 最後のラウンドの I の失敗（次の手番が無い）
        return fi(request, n)
    g = IO.BudgetGuard(sdir / "budget" / "budget_state.json", fake_caps())
    faults = {"P:A": {4: "timeout", 5: "timeout"}, "P:B": {4: "timeout", 5: "timeout"}}
    sess, full, summ, d = run_a2_dialogue22(sdir, case, "RG", g, faults=faults, p_responders={"A": p_resp("A"), "B": p_resp("B")},
                                            i_responder=i_resp)
    pr = _load(d / "evaluator_only" / "reaction_provenance.json")
    got = {(o["person"], o["round"]): (o["explicit"], o["explicit_none_reason"]) for o in pr["observations"]}
    exp = {("A", 1): ("none", "dropped_over_cap"), ("A", 2): ("none", "stale_only"), ("A", 3): ("none", "p_technical_failure"),
           ("A", 4): ("accept", None), ("B", 1): ("none", "dropped_invalid"), ("B", 2): ("none", "no_utterance"),
           ("B", 3): ("none", "p_technical_failure"), ("B", 4): ("none", "no_reaction_field")}
    b4 = [x for x in pr["o22"]["items"] if x["event_id"] == "B-r4-1"]
    out = {"end": summ["end"], "observations": {f"{k[0]}-r{k[1]}": v for k, v in sorted(got.items())},
           "expected": {f"{k[0]}-r{k[1]}": v for k, v in sorted(exp.items())}, "aggregate": pr["aggregate"],
           "all_accept_by_proposal": pr["all_accept_by_proposal"], "o22_B_r4": b4, "o22_summary": {k: pr["o22"][k] for k in ("n_nonok", "opportunities", "no_next_turn", "recovery_rate")},
           "role_failures": summ["role_failures"], "dir": str(d.relative_to(sdir))}
    out["ok"] = (got == exp and len(b4) == 1 and b4[0]["next_turn"] is None and b4[0]["spontaneous_rerequest"] == "no_next_turn")
    return out


def write_summary(base, res):
    m = res["main"]
    L = [f"# v2.2 段階Aランナーの偽通信での確認（{res['run_id']}、実 API 呼び出し 0）", "",
         "偽の応答（規則・台本）と偽の送信口による経路・記録・上限・再開の確認。LLM の性能・利用者役の忠実度・FH と RG の優劣ではない。", "",
         "## M1 主（A1 36件 → A2 4対話）", "",
         f"- A1: {m['A1']}", f"- 再実行の判断: {m['rerun_decisions']}", f"- not_run: {m['not_run']}・中断: {m['interrupted']}",
         f"- 送信本文の監査: {m['payload_audit']}", f"- 整合: {m['consistency']}", "",
         "| 対話 | 終了 | 終了原因 | 役割別の失敗 | 案 | ③終了判定の反応 | ①明示なしの理由 | 同じ案IDの明示全員受容 | O22 |", "|---|---|---|---|---|---|---|---|---|"]
    for s in m["A2"]:
        L.append(f"| {s['dialogue']} | {s['end']} | {s['end_cause']} | {s['role_failures']} | {s['proposal_statuses']} | {s['reactions_end_judgement']} | "
                 f"{s['explicit_none_reasons']} | {s['all_accept_by_proposal']} | {s['o22']} |")
    ca = m["canary_audit"]
    L += ["", "## C1 識別値の役割別監査", "", "| 区分 | 監査した本文 | 検出 | 状態 |", "|---|---|---|---|"]
    L += [f"| {k} | {v['bodies_audited']} | {v['bodies_with_marker']} | {v['status']} |" for k, v in ca["by_role"].items()]
    L += [f"", f"完了条件: {ca['complete']}・想定外の検出: {ca['unexpected_detections']}・支援側の保存 JSON での検出ファイル数: "
              f"{ca['support_side_saved_json_files_with_marker']}", "",
          "## 反応の集計（①明示×私的条件の状態、条件別）", "", "```json", json.dumps(m["reaction_aggregate"], ensure_ascii=False, indent=1), "```", ""]
    sc = res["scenarios"]
    L += ["## R1 再実行の対象（原因別）", "", "| 場面 | 終了 | 最終の分類 | 判断 | 再実行 |", "|---|---|---|---|---|"]
    for k, v in sc["R1_rerun_by_cause"].items():
        L.append(f"| {k} | {v.get('end')} | {(v.get('end_cause') or {}).get('final_class')} | {v.get('decision')} | {v.get('reruns')} |")
    L += ["", f"## R2 対象2セル: {sc['R2_two_eligible']['decisions']} → 再実行 {sc['R2_two_eligible']['reruns']}", "", "## S 中断と再開", ""]
    for k, v in sc["S_interrupt_resume"].items():
        L.append(f"- {k}: ok={v['ok']} … " + json.dumps({kk: vv for kk, vv in v.items() if kk not in ('ok',)}, ensure_ascii=False)[:900])
    p3 = sc["P3_reaction_kinds"]
    L += ["", f"## P3 明示反応が無い理由の区別: ok={p3['ok']}（終了 {p3['end']}）", "", "| 人物-ラウンド | ①明示・無い理由 | 期待 |", "|---|---|---|"]
    L += [f"| {k} | {v} | {p3['expected'][k]} |" for k, v in p3["observations"].items()]
    L += ["", f"O22（B-r4-1）: {p3['o22_B_r4']}"]
    L += ["", f"## B1 上限停止と再開: ok={sc['B1_budget_stop_resume']['ok']}", "", "```json",
          json.dumps({k: v for k, v in sc["B1_budget_stop_resume"].items() if k != "caps"}, ensure_ascii=False, indent=1)[:3000], "```", "",
          f"## B2 留保と上界: ok={sc['B2_holds_and_bound']['ok']}", "", "```json", json.dumps(sc["B2_holds_and_bound"], ensure_ascii=False, indent=1)[:3000],
          "```", "", f"時間: {res['elapsed_sec']} 秒"]
    (base / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ estimate（修正後の送信本文から）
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
        for r in R21._jsonl(p):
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

    def totals(plan_in):
        w = {k: per(v) for k, v in plan_in.items()}
        dlg = {}
        for cid in A2_CASES:
            for cond in CONDITIONS:
                pc = R21.planned_calls(cases[cid], cond)
                att = {k: 2 * v for k, v in pc.items() if v}
                dlg[f"{cid}_{cond}"] = {"calls_max": pc, "attempts_max": sum(att.values()), "usd": round(sum(att[k] * w[k] for k in att), 4)}
        a1 = {"attempts_max": 72, "usd": round(72 * w["I"], 4)}
        a2 = {"attempts_max": sum(v["attempts_max"] for v in dlg.values()), "usd": round(sum(v["usd"] for v in dlg.values()), 4)}
        elig = {k: v for k, v in dlg.items() if k.endswith("_FH")}      # 対話の再実行の対象になり得るのは LLM 生成器の FH だけ
        rr = max(elig.values(), key=lambda v: v["usd"])
        return {"per_attempt_usd": w, "per_dialogue": dlg, "A1": a1, "A2": a2,
                "rerun_allowance": {"dialogue": max(elig, key=lambda k: elig[k]["usd"]), "attempts": rr["attempts_max"], "usd": rr["usd"],
                                    "note": "only FH dialogues can end by a generator transport failure (RG uses the numeric generator); "
                                            "max 1 rerun in the whole stage A"},
                "total": {"attempts": a1["attempts_max"] + a2["attempts_max"] + rr["attempts_max"], "usd": round(a1["usd"] + a2["usd"] + rr["usd"], 4)}}
    t_est, t_bound = totals(plan_est), totals(plan_bound)
    exp_out = {"P": 250, "I": 350, "G_full_history": 400}
    obs_calls = {}
    for r in rows:
        if r["attempt"] == 1:
            obs_calls[r["role"]] = obs_calls.get(r["role"], 0) + 1
    typical = round(sum(n * (stat[k]["est"]["mean"] * price["input"] / 1e6 + exp_out[k] * price["output"] / 1e6) for k, n in obs_calls.items()), 4)
    cfg = load_config()
    from plaza_backend.config import ledger_path
    from plaza_backend.llm_client import Ledger
    led = Ledger(ledger_path(cfg), cfg["api"]).totals()
    caps_usd = float(math.ceil(t_bound["total"]["usd"] * 2) / 2)
    est = {
        "status": "revised proposal (not approved, not executed). Built from the v2.2 send format measured in the fake run",
        "source_run": str(base.relative_to(ROOT)), "model": MODEL_CFG, "price_per_1M": price,
        "price_source": "config/default_config.json api.pricing_per_1m (checked against the official page on 12/6; re-check at approval)",
        "measured_tokens": stat, "margin": margin,
        "typical": {"usd": typical, "rule": "fake-run first-attempt call counts x mean estimated input (bytes/2.5) + assumed outputs "
                                             "(P 250 / I 350 / FH 400 incl. reasoning). Not a bound", "calls": obs_calls},
        "planning_input_trial": dict(t_est, planning_input_tokens=plan_est,
                                     rule="max estimated input (bytes/2.5) x margin; every call uses 2 attempts and the full output cap. "
                                          "Comparable to the v2.1 figure; NOT a guaranteed bound"),
        "reservation_bound": dict(t_bound, planning_input_tokens=plan_bound,
                                  rule="max measured byte upper bound (bytes + 16/message + 64) x margin; every call uses 2 attempts and the "
                                       "full output cap; plus one FH rerun. Each send reserves its own byte bound before sending"),
        "proposed_caps": {"usd": caps_usd, "attempts": t_bound["total"]["attempts"], "output_tokens": t_bound["total"]["attempts"] * out_cap,
                          "per_call_output_tokens": out_cap, "reservation_rule": IO.RESERVATION_RULE_VERSION, "stop_on_bound_exceeded": True},
        "guarantee": {"stop_condition": "before every send: settled actual cost + held (usage missing / billing unknown / interrupted) + this "
                                        "send's byte-bound reservation <= approved USD, attempts <= cap, output tokens (actual + reserved) <= cap, and "
                                        "ledger total + reservation <= ledger_at_approval + approved USD. Otherwise nothing is sent and the remainder "
                                        "is not_run",
                      "real_bill_le_cap_if": RESERVATION["assumptions"],
                      "remaining_uncertainty": ["provider-side hidden tokens above the allowance (detected after the fact: bound_exceeded stops the "
                                                "run; the overshoot is limited to that one send)", "price changes after 12/6",
                                                "billing of failed / interrupted requests beyond their reservation",
                                                "a second process writing to the ledger at the same time (not planned)"],
                      "completion": "not guaranteed: larger real requests stop the run earlier (not_run)"},
        "ledger_now_for_reference": {"usd": round(led["cost_usd"], 6), "calls": led["calls"], "output_tokens": led["output_tokens"],
                                     "note": "includes reserved amounts of billing-unknown failures; read again at approval. This value is NOT "
                                             "fixed as the approval start"},
        "replaces": "v2.1 proposal (266 + 80 = 346 attempts, $7.00; not approved; bytes/2.5 reservation)", "at": now_iso()}
    man = design_manifest()
    jdump(man, MANIFEST_PATH)
    est["design_manifest"] = {"path": str(MANIFEST_PATH.relative_to(ROOT)), "design_sha256_for_approval": sha(MANIFEST_PATH),
                              "previous_manifest_kept": str(R21.MANIFEST_PATH.relative_to(ROOT))}
    p = OUT / "estimate" / "stage_a_estimate_v2_2.json"
    jdump(est, p)
    print(json.dumps({k: est[k] for k in ("measured_tokens", "typical", "proposed_caps", "design_manifest", "ledger_now_for_reference")},
                     ensure_ascii=False, indent=1))
    print("planning_input_trial", t_est["total"], "reservation_bound", t_bound["total"])


def design_manifest():
    srcs = [p for p in untracked_source_files() if not p.name.startswith("test_")]
    return {"manifest_version": "stage-a-design-manifest-v2", "plan_sha256": sha(PLAN_PATH), "targets_sha256": sha(TARGETS_PATH),
            "plan_addendum_sha256": sha(ADDENDUM_PATH) if ADDENDUM_PATH.exists() else None,
            "prompts_sha256": {k: IO.sha256_text(v) for k, v in PR.PROMPTS.items()}, "prompt_version": CP.PROMPT_DRAFT_VERSION,
            "versions": {k: getattr(CP, k) for k in dir(CP) if k.endswith("_VERSION")}, "model_cfg": copy.deepcopy(MODEL_CFG), "act_cap": ACT_CAP,
            "max_attempts_per_call": 2, "rerun_rule": RERUN_RULE, "resume_rule": RESUME_RULE, "reservation": RESERVATION,
            "provenance_rule": PROVENANCE_RULE, "condition_timeline": CONDITION_TIMELINE, "canary": CANARY, "provisional": PROVISIONAL_A,
            "a2": {"cases": list(A2_CASES), "conditions": list(CONDITIONS), "repeats": 1, "plan_order": [f"{c}_{k}" for c in A2_CASES for k in CONDITIONS]},
            "a1": {"n_items": 36, "repeats": 1}, "ledger_phase": REAL_PHASE, "evaluation_policy": dict(DEFAULT_POLICY),
            "source_sha256": {str(p.relative_to(BACK)): sha(p) for p in srcs},
            "tracked_dependency_sha256": {str(p.relative_to(ROOT)): sha(p) for p in R21.tracked_dependency_files()}}


def current_design_sha256():
    if not MANIFEST_PATH.exists():
        return None
    saved = _load(MANIFEST_PATH)
    return sha(MANIFEST_PATH) if canon(saved) == canon(design_manifest()) else None


# ------------------------------------------------------------------ 実 API の分岐（承認記録・実行許可・設計 v2 が揃わないと始まらない）
def real_caps(approval, prices):
    c = R21.real_caps(approval, prices)
    c.update(reservation_rule=IO.RESERVATION_RULE_VERSION, stop_on_bound_exceeded=True)
    return c


class LedgerTransport22(R21.LedgerTransport):
    """v2.1 の台帳記録と同じ列。最悪額の予約は入力の上界（bytes-upper-bound-v1）で計算する。"""

    def send(self, request):
        est0 = IO.estimate_input_tokens
        try:
            R21.IO.estimate_input_tokens = IO.input_token_upper_bound      # 台帳の worst_case_usd / cost_reserved_usd を上界で記録
            return super().send(request)
        finally:
            R21.IO.estimate_input_tokens = est0


def ledger_uncertain_rows(ledger, run_id, moved):
    for m in moved:
        rec = {"ts": IO.now_iso(), "call_id": m["reservation_id"], "run_id": run_id, "phase": REAL_PHASE, "role": (m.get("meta") or {}).get("role"),
               "model": m["model"], "status": "uncertain_interrupted", "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0,
               "cost_reserved_usd": m["reserved_usd"], "output_tokens_reserved": m["reserved_output_tokens"],
               "note": "send interrupted in flight; billing unknown; held at the reservation; not resent"}
        with ledger.locked():
            ledger.append(rec)


def run_stage_a_real(base, approval_path, run_id, design_sha256, ledger, http_fn=None, headers_fn=None, targets=None, a2_plan=None, resume=False):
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

    def tf(role, responder, faults, label=None):
        assert not faults, "no fault injection on the real branch"
        return LedgerTransport22(R21.CountingTransport(real), ledger, REAL_PHASE, role, run_id, MODEL_CFG)

    t_all = time.time()
    targets = targets if targets is not None else _load(TARGETS_PATH)["A1"]["items"]
    cases = {c["case_id"]: c for c in CASES.cases()}
    res = stage_a_core22(base, budget, tf, targets, cases, a2_plan=a2_plan, resume=resume,
                         ledger_hook=lambda moved: ledger_uncertain_rows(ledger, run_id, moved))
    res.update(run_id=run_id, transport=real.name, ledger_records_for_run=sum(1 for r in ledger.records() if r.get("run_id") == run_id),
               elapsed_sec=round(time.time() - t_all, 1),
               note="stage A is a connection diagnostic (dev utterances / cases). Not the main comparison, not user-role fidelity, not effectiveness")
    jdump(res, base / f"results{res['tag'] or '_first'}.json")
    return res


def cmd_stagea_real(args):
    from plaza_backend.config import ledger_path
    from plaza_backend.llm_client import Ledger
    design = current_design_sha256()
    if design is None:
        raise SystemExit("not approved: the stage A design manifest v2 is missing or differs from the current files; re-run `estimate` "
                         "and get a new approval")
    cfg = load_config()
    ledger = Ledger(ledger_path(cfg), cfg["api"])
    try:
        res = run_stage_a_real(OUT / "stagea_real" / args.run_id, args.approval, args.run_id, design, ledger, resume=args.resume)
    except IO.NotApproved as e:
        raise SystemExit(f"not approved: {e}")
    print(json.dumps({k: res[k] for k in ("run_id", "ledger_records_for_run", "budget")}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("plan")
    pp.add_argument("--force", action="store_true")
    for name in ("checks", "provenance", "stagea-fake", "estimate"):
        sub.add_parser(name)
    pr = sub.add_parser("stagea-real")
    pr.add_argument("--approval", required=True)
    pr.add_argument("--run-id", default="s2v22-A-unapproved")
    pr.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    if args.cmd != "stagea-real" and os.environ.get("PLAZA_API_DISABLED") != "1":
        raise SystemExit("set PLAZA_API_DISABLED=1 (these commands never call a paid API)")
    {"plan": cmd_plan, "checks": cmd_checks, "provenance": cmd_provenance, "stagea-fake": cmd_stagea_fake, "estimate": cmd_estimate,
     "stagea-real": cmd_stagea_real}[args.cmd](args)


if __name__ == "__main__":
    main()
