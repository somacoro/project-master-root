"""ステップ2 段階B（2026-12-08、比較計画§7.5）: 新規4場面×2反復×FH・RG の主比較（16対話）と、固定履歴4件×FH・RG の補助診断（8次案）。

開発予備（v2.6・v2.7）とは別の新規例・実行版・保存先（step2_v2/stage_b/）。段階Aの凍結版・v2.6/v2.7 の版固定ファイルは変更しない。
- 主比較: 各組（場面×反復）で両人の初発を各1回だけ生成し（共有初発）、公開フィルタを通った同じ発話を同じ順で両方式に渡す。
  初案以降、P は各方式が実際に示した案または案なしの通知に応答する。反復ごとに新しく開始し、方式の実行順は事前に均衡させた。
  FH: 一般的な G_full_history の指示文（公開配置・公開発話・過去の案・反応の全履歴）。RG: 実 I（v2.6a）の人物別記録と数値生成器
  （PilotNumericGenerator）。I の失敗・確認要求は P に表示しない。終了は明示反応だけ（pilot-termination-explicit-v0）。
- 補助診断: 同じ公開履歴・共通の直前案・同じ訂正から、FH・RG が各1次案。P の送信0。共通案は試験入力（送信なし）として注入する。
- 上限: 承認の本文どおり（役割別の試行上限・組ごとの技術再試行枠・金額の停止枠）。再試行は再送可能と確認できた技術的失敗だけ。

使い方（実 API の分岐以外は PLAZA_API_DISABLED=1）:
  python analysis/spatial_step2_stageb.py plan
  python analysis/spatial_step2_stageb.py checks
  python analysis/spatial_step2_stageb.py freeze
  python analysis/spatial_step2_stageb.py approve --frame main|aux --run-id ID
  python analysis/spatial_step2_stageb.py real --frame main|aux --approval PATH --run-id ID [--resume]
出力先: doc/research/spatial_consensus/step2_v2/stage_b/
"""
import argparse
import copy
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACK = HERE.parent
sys.path.insert(0, str(BACK))
sys.path.insert(0, str(HERE))

import spatial_step2_pub as R  # noqa: E402
import spatial_step2_pub21 as R21  # noqa: E402
import spatial_step2_pub22 as M22  # noqa: E402
import spatial_step2_pub23 as M23  # noqa: E402
import spatial_step2_pub26 as M26  # noqa: E402  v2.6（変更しない。P の本文・E の条件・終了）
import spatial_step2_pub27 as M27  # noqa: E402  v2.7（変更しない。FH の送信口・役割別上限）
import spatial_step2_stageb_design as D  # noqa: E402
from plaza_backend import consensus_pub as CP  # noqa: E402
from plaza_backend.consensus_b import pilot_b as PB  # noqa: E402
from plaza_backend.consensus_b import stageb_score as SS  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_pub import prompts as PR  # noqa: E402
from plaza_backend.consensus_pub.boundary import canon, digest, event_from_snapshot, publicize_p_output, system_event  # noqa: E402
from plaza_backend.consensus_pub.roles import (LLMGenerator, LLMInterpreter, LLMPersona, LLMRoleAdapter, RoleCallFailed,  # noqa: E402
                                               check_role_input, validate_g_llm_output, validate_i_llm_output, validate_p_llm_output)
from plaza_backend.consensus_pub.roles import build_chat_request, compact_role_input, elapsed_ms, estimate_input_tokens, now_iso as _ni, sha256_text  # noqa: E402,F401

OUT = R.OUT / "stage_b"
PROTO = OUT / "protocol"
MODEL_CFG = dict(M26.MODEL_CFG)
ACT_CAP = D.ACT_CAP
MAX_ROUNDS = D.MAX_ROUNDS
FH_ROLE = "G_full_history"
FH_PROMPT = PR.PROMPTS[FH_ROLE]
PHASE = {"main": "step2_stageb_main", "aux": "step2_stageb_aux"}
VERSION = "step2-stage-b-v1"
jdump, sha = R.jdump, R.sha
now_iso, rel, _load = M26.now_iso, M26.rel, M26._load


# ====================================================================== 上限（役割別＋組ごとの技術再試行枠）
class StageBBudgetGuard(M27.RoleCappedBudgetGuard):
    """役割別の試行上限（承認の max_attempts_by_role）に、組（主比較: 場面×反復、補助: 履歴）ごとの技術再試行枠を足す。
    再試行枠を使い切った論理呼び出しは再試行せず、その呼び出しの技術失敗として記録する（対話は止めない）。"""

    def allow_retry(self, meta):
        quota = self.caps.get("retry_per_group") or {}
        key = meta.get("retry_segment")
        g = meta.get("group_id")
        st = self.st.setdefault("retries_by_group", {})
        used = st.setdefault(g, {})
        if key not in quota:
            return False, f"no retry quota for segment {key}"
        if used.get(key, 0) + 1 > quota[key]:
            return False, f"retry quota exhausted for {g}/{key} ({used.get(key, 0)}/{quota[key]})"
        used[key] = used.get(key, 0) + 1
        self._save()
        return True, f"{g}/{key} {used[key]}/{quota[key]}"


def stageb_caps(approval, prices):
    c = M26.pilot_caps(approval, prices)
    c["max_attempts_by_role"] = dict(approval["max_attempts_by_role"])
    c["retry_per_group"] = dict(approval.get("retry_per_group") or {})
    return c


class GatedAdapter(LLMRoleAdapter):
    """LLMRoleAdapter と同じ試行・記録。違いは2回目の試行の前の判定だけ: 前の試行の失敗が再送可能（一時的な通信失敗・不正 JSON・
    出力スキーマ違反）で、かつ組の再試行枠が残るときだけ再試行する。それ以外は1回で技術失敗として返す。"""

    def __init__(self, *a, segment=None, **kw):
        super().__init__(*a, **kw)
        self.segment = segment

    def call(self, role_input, meta=None):
        check_role_input(self.role, role_input)
        request = build_chat_request(self.model_cfg, self.prompt, compact_role_input(role_input))
        est_in = estimate_input_tokens(request)
        res_in = self.input_tokens_fn(request) if self.input_tokens_fn else est_in
        self.calls += 1
        base = dict(self.meta, **(meta or {}), role=self.role, call_no=self.calls, prompt_version=self.prompt_version,
                    prompt_sha256=sha256_text(self.prompt), model=self.model_cfg["model"], transport=getattr(self.transport, "name", "?"),
                    est_input_tokens=est_in, reserved_input_tokens=res_in, max_completion_tokens=self.model_cfg["max_completion_tokens"],
                    request_sha256=sha256_text(json.dumps(request, sort_keys=True, ensure_ascii=False)), retry_segment=self.segment)
        errors, last_kind, att_fail = [], None, []
        retry_log = []
        for attempt in range(1, self.max_attempts + 1):
            if attempt > 1:
                prev = att_fail[-1] if att_fail else {}
                retriable = (prev.get("kind") == "format_invalid" or
                             (prev.get("kind") == "transport" and prev.get("transport_kind") in D.RETRYABLE["transport_kinds"]))
                if not retriable:
                    retry_log.append({"attempt": attempt, "retried": False, "why": f"previous failure not re-sendable: {prev}"})
                    break
                ok, why = self.budget.allow_retry(base) if hasattr(self.budget, "allow_retry") else (True, "no quota")
                retry_log.append({"attempt": attempt, "retried": ok, "why": why})
                if not ok:
                    break
            rec = dict(base, attempt=attempt, started_at=IO.now_iso(), request=request)
            self.payload_log.append({"role": self.role, "attempt": attempt, "payload": copy.deepcopy(request)})
            rid = None
            if self.budget is not None:
                try:
                    rid, worst = self.budget.reserve(self.model_cfg["model"], res_in, self.model_cfg["max_completion_tokens"], meta=base)
                except IO.BudgetStop as e:
                    self._log(dict(rec, status="not_sent", stop_reason=e.reason, stop_detail=e.detail))
                    raise
                rec["reserved_usd"] = round(worst, 8)
            rec["attempt_id"] = rid or __import__("uuid").uuid4().hex[:12]
            if hasattr(self.transport, "set_attempt"):
                self.transport.set_attempt({"attempt_id": rec["attempt_id"], "reserved_usd": rec.get("reserved_usd"),
                                            "reserved_input_tokens": res_in, "reserved_output_tokens": self.model_cfg["max_completion_tokens"],
                                            "attempt": attempt, "meta": {k: base.get(k) for k in ("run_id", "stage", "item_id", "case_id",
                                                                                                    "condition", "variant", "turn", "person",
                                                                                                    "role", "call_no", "request_sha256")}})
            t0 = time.perf_counter()
            try:
                resp = self.transport.send(request)
            except IO.TransportError as e:
                settle = self.budget.settle(rid, None, billing_unknown=e.billing_unknown, sent=e.kind != "not_configured") if rid else {}
                errors.append(f"transport:{e.kind}: {e}")
                self._log(dict(rec, status="transport_error", error={"kind": e.kind, "message": str(e)[:300], "status": e.status},
                               billing_unknown=e.billing_unknown, latency_ms=elapsed_ms(t0), budget=settle))
                last_kind = "transport"
                att_fail.append({"attempt": attempt, "kind": "transport", "transport_kind": e.kind, "billing_unknown": e.billing_unknown,
                                 "status": e.status})
                continue
            except Exception as e:  # noqa: BLE001
                settle = self.budget.settle(rid, None, billing_unknown=True) if rid else {}
                self._log(dict(rec, status="exception", error={"kind": "exception", "type": type(e).__name__, "message": str(e)[:300]},
                               billing_unknown=True, latency_ms=elapsed_ms(t0), budget=settle, abort_reason="exception"))
                raise
            if isinstance(resp, str):
                resp = {"text": resp, "usage": None, "request_id": None}
            usage = resp.get("usage")
            billing_unknown = not (usage and usage.get("prompt_tokens"))
            settle = self.budget.settle(rid, usage, billing_unknown=billing_unknown) if rid else {}
            u = usage or {}
            rec.update(status="received", response_text=resp.get("text"), request_id=resp.get("request_id"),
                       response_model=resp.get("model"), finish_reason=resp.get("finish_reason"), latency_ms=elapsed_ms(t0),
                       usage={"input": u.get("prompt_tokens"), "output": u.get("completion_tokens"),
                              "reasoning": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                              "cached": (u.get("prompt_tokens_details") or {}).get("cached_tokens"), "fake": u.get("fake")} if usage else None,
                       billing_unknown=billing_unknown, budget=settle)
            try:
                obj = json.loads(resp.get("text") or "")
            except (TypeError, ValueError) as e:
                errors.append(f"json: {e}")
                last_kind = "format_invalid"
                att_fail.append({"attempt": attempt, "kind": "format_invalid", "detail": "json"})
                self._log(dict(rec, validation={"ok": False, "stage": "json", "error": str(e)[:200]}))
                continue
            ok, why = self.validator(obj, role_input)
            if ok:
                self._log(dict(rec, validation={"ok": True, "notes": why}, retry_log=retry_log))
                return {"ok": True, "output": obj, "attempts": attempt, "errors": errors, "notes": why}
            errors.append(f"schema: {why}")
            last_kind = "format_invalid"
            att_fail.append({"attempt": attempt, "kind": "format_invalid", "detail": "schema"})
            self._log(dict(rec, validation={"ok": False, "stage": "schema", "error": why}))
        failure = {"role": self.role, "final_class": IO.classify_failure(att_fail), "rule": IO.FAILURE_CLASS_VERSION, "attempts": att_fail,
                   "call_no": self.calls, "retry_log": retry_log}
        return {"ok": False, "output": None, "attempts": len(att_fail), "errors": errors, "failure_kind": last_kind, "failure": failure}


def make_tf(real, ledger, run_id, frame, counter, crash_pred=None):
    def tf(role):
        return M23.LedgerTransport23(R21.CountingTransport(real), ledger, PHASE[frame], role, run_id, MODEL_CFG, counter=counter,
                                     crash_pred=crash_pred)
    return tf


def adapter(role, transport, log, budget, meta, segment):
    if role == "P":
        prompt, ver, v = PB.P_PROMPT_DEV, PB.P_PROMPT_DEV_VERSION, validate_p_llm_output
    elif role == "I":
        prompt, ver, v = PB.I_PROMPT_DEV26, PB.I_PROMPT_DEV26_VERSION, validate_i_llm_output
    elif role == FH_ROLE:
        prompt, ver, v = FH_PROMPT, PR.VERSION, validate_g_llm_output
    else:
        raise ValueError(role)
    return GatedAdapter(role, transport, prompt, MODEL_CFG, v, call_log=log, budget=budget, meta=meta, prompt_version=ver,
                        input_tokens_fn=IO.input_token_upper_bound, max_attempts=2, segment=segment)


# ====================================================================== E（評価側だけ）
def e_scores_b(case, snap):
    sp = R.build_scene_public(case)
    spec = sp["spec"]
    persons = list(case["public"]["persons"])
    rows = []
    layouts = [("initial", None, sp["initial_layout"])] + [(p["proposal_id"], p["status"], p.get("layout")) for p in snap["proposals"]]
    for pid, st, lay in layouts:
        per = {}
        for p in persons:
            pr = case["private"][p]
            cond = PB.e_conditions(pr["conds"], lay, spec["fixed_anchors"], D.POINTS)
            idd = SS.ideal_diff_roles(pr["ideal"], lay, spec) if lay is not None else None
            per[p] = {"conditions": cond, "ideal_diff": idd}
        ev = [per[p]["ideal_diff"] for p in persons if per[p]["ideal_diff"] and per[p]["ideal_diff"]["evaluated"]]
        full = len(ev) == len(persons)
        rows.append({"layout_of": pid, "proposal_status": st, "per_person": per,
                     "ideal_pos_sum_m": round(sum(x["pos_diff_mean_m"] for x in ev), 4) if full else None,
                     "ideal_pos_mean_m": round(sum(x["pos_diff_mean_m"] for x in ev) / len(persons), 4) if full else None,
                     "ideal_yaw_sum_deg": round(sum(x["yaw_diff_mean_deg"] for x in ev), 3) if full and all(x["yaw_diff_mean_deg"] is not None for x in ev) else None,
                     "ideal_yaw_mean_deg": round(sum(x["yaw_diff_mean_deg"] for x in ev) / len(persons), 3) if full and all(x["yaw_diff_mean_deg"] is not None for x in ev) else None,
                     "all_private_conditions_satisfied": None if lay is None else all(per[p]["conditions"]["verdict"] == "satisfied" for p in persons)})
    return {"rule": f"E: private conditions ({PB.COND_VERSION}) on the original geometry of each presented layout; ideal diff {SS.IDEAL_DIFF_VERSION} "
                    "(role-known correspondence, otherwise one-to-one; position m and yaw deg separately; per person, sum, mean over persons). "
                    "Evaluator only", "rows": rows}


# ====================================================================== 共有初発（各組で1回）
def _p_turn_common(sess, p, tag, phase, p_impl, p_views, act_cap, full, handle):
    view = sess.public_view_for_persons()
    p_input = {"role": "P", "contract": CP.ROLES_VERSION, "person_id": p, "private": p_views[p], "public": dict(view, phase=phase)}
    check_role_input("P", p_input)
    raw = p_impl[p].respond(p_input)
    status = getattr(p_impl[p], "last_status", None) or ("acts" if (raw or {}).get("acts") else "no_utterance")
    acts = raw["acts"] if isinstance(raw, dict) and isinstance(raw.get("acts"), list) else []
    assigned = [f"{p}-{tag}-{k + 1}" for k in range(len(acts))]
    events, audit = publicize_p_output(raw, p, assigned, sess.ctx, act_cap=act_cap)
    ev_ids = [e.event_id for e in events]
    act_map = []
    for k, a in enumerate(acts):
        over = any(o["act"] == k for o in audit["over_cap"])
        notobj = any(x.get("act") == k and x.get("issue") == "act_not_object" for x in audit["act_issues"])
        pub = assigned[k] in ev_ids
        act_map.append({"act": k, "assigned_event_id": assigned[k],
                        "boundary_status": "over_cap" if over else "act_not_object" if notobj else "public_event" if pub else "no_public_content",
                        "event_id": assigned[k] if pub else None, "raw_reaction": a.get("reaction") if isinstance(a, dict) else None,
                        "raw_proposal_id": a.get("proposal_id") if isinstance(a, dict) else None})
    rec = {"person": p, "tag": tag, "round": 0 if tag == "in" else int(tag[1:]), "p_input": p_input, "p_input_sha256": IO.sha256_text(canon(p_input)),
           "raw": raw, "status": status, "audit": audit, "event_ids": ev_ids, "act_map": act_map, "call": getattr(p_impl[p], "last_call", None)}
    full["p_turns"].append(rec)
    for ev in events:
        handle(ev)
    return rec


def p_views_for(case, d):
    views, vinfo = {}, {}
    for p in case["public"]["persons"]:
        views[p], vinfo[p] = M26.p_private(case, p, d)
    return views, vinfo


def run_shared_initial(base, group, case, budget, tf, crash_at=None):
    gid = group["group_id"]
    d = base / "groups" / gid / "shared"
    log = IO.CallLog(d / "support" / "calls_not_used.jsonl", d / "user_role_and_evaluator_only" / "calls.jsonl")
    meta = {"run_id": base.name, "stage": "stage_b_main", "case_id": case["case_id"], "group_id": gid, "condition": "shared_initial",
            "repeat": group["repeat"], "variant": "main"}
    views, vinfo = p_views_for(case, d / "user_role_and_evaluator_only")
    sess = PB.PilotSession(R.build_scene_public(case), None, None, max_rounds=MAX_ROUNDS)
    full = {"p_turns": [], "stopped": None}
    p_impl, adapters = {}, []
    for p in case["public"]["persons"]:
        ad = adapter("P", tf("P"), log, budget, meta, "P:shared")
        p_impl[p] = LLMPersona(p, ad)
        adapters.append(ad)
    t0 = time.time()
    try:
        for p in case["public"]["speaking_order"]:
            for ad in adapters:
                ad.meta = dict(meta, turn="in", person=p)
            _p_turn_common(sess, p, "in", "input", p_impl, views, ACT_CAP, full, sess.handle)
            M23._checkpoint(crash_at, f"after_shared:{gid}:{p}")
    except IO.BudgetStop as e:
        full["stopped"] = {"reason": e.reason, "detail": e.detail}
    shared = [copy.deepcopy(e["event"]) for e in sess.events if e.get("published") and (e.get("event") or {}).get("kind") == "utterance"]
    tech = [t["person"] for t in full["p_turns"] if t["status"] == "technical_failure"]
    status = ("budget_stop" if full["stopped"] else "no_shared_utterance" if not shared else
              "partial_technical_failure" if tech else "ok")
    out = {"group_id": gid, "case_id": case["case_id"], "repeat": group["repeat"], "status": status, "shared_events": shared,
           "order": [e["event_id"] for e in shared], "technical_failure_persons": tech, "stopped": full["stopped"],
           "elapsed_sec": round(time.time() - t0, 2)}
    jdump({"private_views": views, "private_view_info": vinfo, "p_turns": full["p_turns"]}, d / "user_role_and_evaluator_only" / "full_record.json")
    jdump(out, d / "shared_initial.json")      # 最後に書く（存在＝共有初発の完了）
    return out


# ====================================================================== 方式の対話
def run_method_dialogue(base, group, case, method, shared, budget, tf, crash_at=None):
    gid = group["group_id"]
    d = base / "groups" / gid / method
    log = IO.CallLog(d / "support" / "calls.jsonl", d / "user_role_and_evaluator_only" / "calls.jsonl")
    meta = {"run_id": base.name, "stage": "stage_b_main", "case_id": case["case_id"], "group_id": gid, "condition": method,
            "repeat": group["repeat"], "variant": "main"}
    views, vinfo = p_views_for(case, d / "user_role_and_evaluator_only")
    persons = list(case["public"]["persons"])
    adapters, p_impl, tr = [], {}, {}
    for p in persons:
        t = tf("P")
        ad = adapter("P", t, log, budget, meta, f"P:{method}")
        p_impl[p], tr[f"P:{p}"] = LLMPersona(p, ad), t
        adapters.append(ad)
    if method == "FH":
        tg = tf(FH_ROLE)
        ag = adapter(FH_ROLE, tg, log, budget, meta, FH_ROLE)
        adapters.append(ag)
        tr[FH_ROLE] = tg
        interp, gen = None, LLMGenerator(ag)
    else:
        ti = tf("I")
        ai = adapter("I", ti, log, budget, meta, "I")
        adapters.append(ai)
        tr["I"] = ti
        interp, gen = LLMInterpreter(ai), PB.PilotNumericGenerator()
    sess = PB.PilotSession(R.build_scene_public(case), interp, gen, max_rounds=MAX_ROUNDS)
    full = {"p_turns": [], "store_digest_after_event": [], "stopped": None, "not_run": [], "act_map_rule": "act-map-v1",
            "shared_initial_replayed": []}
    order = list(case["public"]["speaking_order"])

    def set_meta(turn, person=None):
        for ad in adapters:
            ad.meta = dict(meta, turn=turn, person=person)

    def handle(ev):
        entry = sess.handle(ev)
        full["store_digest_after_event"].append({"event_id": ev.event_id, "store": digest(sess.store.snapshot())})
        return entry

    t0 = time.time()
    try:
        for x in shared:
            set_meta("in", x.get("speaker"))
            ev = event_from_snapshot(x, sess.ctx)
            entry = handle(ev)
            full["shared_initial_replayed"].append({"event_id": x["event_id"], "published": entry.get("published"),
                                                    "same_as_shared": canon(ev.to_json()) == canon(x)})
        handle(system_event("note", "S-in-end", "input_phase_end"))
        while sess.status == "open":
            set_meta(f"r{sess.round_no + 1}-propose")
            handle(system_event("propose", f"S-r{sess.round_no + 1}-propose"))
            if sess.status != "open":
                break
            r = sess.round_no
            for p in order:
                set_meta(f"r{r}", p)
                _p_turn_common(sess, p, f"r{r}", "round", p_impl, views, ACT_CAP, full, handle)
                M23._checkpoint(crash_at, f"after_p_turn:{gid}:{method}:r{r}:{p}")
            handle(system_event("close_round", f"S-r{r}-close"))
    except IO.BudgetStop as e:
        full["stopped"] = {"reason": e.reason, "detail": e.detail, "round": sess.round_no, "p_turns_done": len(full["p_turns"])}
        full["not_run"].append({"kind": "dialogue_remainder", "group_id": gid, "method": method, "rounds_done": len(sess.rounds),
                                "note": "stopped by the budget guard before sending; the remainder is recorded as not_run"})
    el = round(time.time() - t0, 2)
    rt = R21.support_files(sess, d / "support")
    snap = sess.snapshot()
    jdump(e_scores_b(case, snap), d / "evaluator_only" / "e_scores.json")
    jdump(M26.compatibility(case), d / "evaluator_only" / "compatibility.json")
    term = PB.termination_from_snapshot(snap)
    jdump(term, d / "evaluator_only" / "termination_recomputed.json")
    first_hist = None
    if method == "FH":
        g_inputs = [io["input"] for io in sess.role_io if io["role"] == FH_ROLE]
        first_hist = g_inputs[0]["public_history"] if g_inputs else None
    i_first = [io["input"]["event"] for io in sess.role_io if io["role"] == "I"][:len(shared)]
    sh_check = {"shared_order": [x["event_id"] for x in shared], "replayed": full["shared_initial_replayed"],
                "fh_first_input_history_equals_shared": (first_hist == M27.shared_as_history(shared)) if first_hist is not None else None,
                "rg_first_i_events_equal_shared": ([canon(e) for e in i_first] == [canon(x) for x in shared]) if method == "RG" and shared else None}
    jdump(sh_check, d / "support" / "shared_initial_check.json")
    jdump({"group_id": gid, "method": method, "private_views": views, "private_view_info": vinfo, "p_turns": full["p_turns"],
           "stopped": full["stopped"], "not_run": full["not_run"], "act_map_rule": full["act_map_rule"],
           "store_digest_after_event": full["store_digest_after_event"], "elapsed_sec": el}, d / "user_role_and_evaluator_only" / "full_record.json")
    end = sess.end or {}
    consistent = ((end.get("end_status") == "agreed") == term["agreed"]) and (not term["agreed"] or end.get("proposal_id") == term["agreed_proposal_id"])
    outcomes = [e["interpretation"]["outcome"] for e in sess.events if "interpretation" in e]
    summ = {"group_id": gid, "case_id": case["case_id"], "repeat": group["repeat"], "method": method, "persons": persons,
            "end": end.get("end_status"), "end_proposal_id": end.get("proposal_id"), "end_cause": M22.end_cause(sess), "rounds": sess.round_no,
            "proposal_statuses": [p["status"] for p in sess.proposals], "pilot_rule_by_round": [r.get("pilot_rule") for r in sess.rounds],
            "old_rule_by_round": [{"session_status": (r.get("old_rule") or {}).get("session_status"),
                                   "end_status": ((r.get("old_rule") or {}).get("end") or {}).get("end_status")} for r in sess.rounds],
            "termination_recomputed": {"agreed": term["agreed"], "agreed_round": term["agreed_round"], "agreed_proposal_id": term["agreed_proposal_id"]},
            "runner_end_equals_recomputed": consistent, "i_outcomes": {o: outcomes.count(o) for o in sorted(set(outcomes))},
            "shared_initial_ok": bool(sh_check["fh_first_input_history_equals_shared"] if method == "FH" else
                                      (sh_check["rg_first_i_events_equal_shared"] if shared else True)),
            "fh_output_untouched": M27.fh_output_untouched(sess) if method == "FH" else None,
            "p_turn_status": {s: sum(1 for t in full["p_turns"] if t["status"] == s) for s in ("acts", "no_utterance", "technical_failure")},
            "over_cap_acts": sum(len(t["audit"]["over_cap"]) for t in full["p_turns"]),
            "calls_logged": dict(log.n), "sent": {k: len(t.sent) for k, t in tr.items()}, "disk_round_trip_equal": rt["disk_round_trip_equal"],
            "stopped": full["stopped"], "not_run": full["not_run"], "elapsed_sec": el}
    jdump(summ, d / "evaluator_only" / "dialogue_summary.json")      # 最後に書く（存在＝対話の完了）
    return summ


# ====================================================================== 補助診断（固定履歴 → 次案1つ）
class InjectedThenReal:
    """1回目の generate は共通の直前案（試験入力）をそのまま返し（送信なし）、2回目以降は実の生成器に任せる。"""

    def __init__(self, previous, real):
        self.previous, self.real = copy.deepcopy(previous), real
        self.input_kind = getattr(real, "input_kind", "G")
        self.n = 0

    @property
    def name(self):
        return "injected_common_previous" if self.n == 0 else getattr(self.real, "name", "?")

    def generate(self, g_input):
        if self.n == 0:
            self.n += 1
            return {"status": "proposed", "layout": copy.deepcopy(self.previous), "gen_version": "injected-common-previous-v1",
                    "search_state": {"searched": False, "note": "common previous proposal given as a test input (no generator call)"}}
        self.n += 1
        return self.real.generate(g_input)


def _fixed_events(texts, sess, persons_tag):
    """固定発話を P と同じ公開フィルタ（publicize_p_output）で公開イベントにする。"""
    out = []
    for u in texts:
        act = {"text": u["text"], "selected": None, "reaction": u.get("reaction_choice"), "proposal_id": u.get("reaction_to")}
        evs, audit = publicize_p_output({"acts": [act]}, u["speaker"], [u["event_id"]], sess.ctx, act_cap=ACT_CAP)
        if len(evs) != 1:
            raise RuntimeError(f"fixed utterance {u['event_id']} did not pass the public filter: {audit}")
        out.append(evs[0])
    return out


def run_aux(base, h, method, budget, tf):
    hid = h["hist_id"]
    d = base / "histories" / hid / method
    log = IO.CallLog(d / "support" / "calls.jsonl", d / "user_role_and_evaluator_only" / "calls_not_used.jsonl")
    meta = {"run_id": base.name, "stage": "stage_b_aux", "case_id": hid, "group_id": hid, "condition": method, "repeat": 1, "variant": "aux"}
    case = D.aux_case(h)
    tr = {}
    if method == "FH":
        tg = tf(FH_ROLE)
        ag = adapter(FH_ROLE, tg, log, budget, meta, FH_ROLE)
        tr[FH_ROLE] = tg
        interp, real_gen, ads = None, LLMGenerator(ag), [ag]
    else:
        ti = tf("I")
        ai = adapter("I", ti, log, budget, meta, "I")
        tr["I"] = ti
        interp, real_gen, ads = LLMInterpreter(ai), PB.PilotNumericGenerator(), [ai]
    gen = InjectedThenReal(h["previous"], real_gen)
    sess = PB.PilotSession(R.build_scene_public(case), interp, gen, max_rounds=MAX_ROUNDS)
    stopped = None
    t0 = time.time()
    try:
        for ev in _fixed_events(h["utterances"], sess, "in"):
            for ad in ads:
                ad.meta = dict(meta, turn="in", person=ev.to_json()["speaker"])
            sess.handle(ev)
        sess.handle(system_event("note", "S-in-end", "input_phase_end"))
        sess.handle(system_event("propose", "S-r1-propose"))
        for ev in _fixed_events([h["correction"]], sess, "r1"):
            for ad in ads:
                ad.meta = dict(meta, turn="r1", person=ev.to_json()["speaker"])
            sess.handle(ev)
        sess.handle(system_event("close_round", "S-r1-close"))
        for ad in ads:
            ad.meta = dict(meta, turn="r2-propose")
        sess.handle(system_event("propose", "S-r2-propose"))
    except IO.BudgetStop as e:
        stopped = {"reason": e.reason, "detail": e.detail}
    el = round(time.time() - t0, 2)
    R21.support_files(sess, d / "support")
    snap = sess.snapshot()
    props = {p["proposal_id"]: p for p in snap["proposals"]}
    p1, p2 = props.get("P001"), props.get("P002")
    sp = R.build_scene_public(case)
    nxt = p2.get("layout") if p2 and p2.get("status") == "proposed" else None
    sc = SS.aux_score(h, nxt, sp["spec"]["fixed_anchors"], D.POINTS)
    i_outcomes = [{"event_id": (e.get("event") or {}).get("event_id"), "outcome": e["interpretation"]["outcome"],
                   "applied_ops": e["interpretation"].get("applied_ops"), "not_applied": e["interpretation"].get("not_applied_meaning")}
                  for e in sess.events if "interpretation" in e]
    fh_in = [io["input"] for io in sess.role_io if io["role"] == FH_ROLE]
    summ = {"hist_id": hid, "kind": h["kind"], "corrector": h["corrector"], "method": method,
            "p001_is_common_previous": bool(p1) and canon(sorted(p1["layout"], key=lambda o: o["id"])) == canon(sorted(
                [dict(o, yaw_deg=float(o["yaw_deg"]) % 360.0, x=float(o["x"]), z=float(o["z"])) for o in h["previous"]], key=lambda o: o["id"])),
            "p002_status": p2 and p2["status"], "p002_layout": nxt, "p002_reason_claimed": p2 and p2.get("reason_claimed"),
            "rg_base_is_p001": (p2 or {}).get("based_on") == "P001" if method == "RG" else None,
            "fh_input_history": fh_in[-1]["public_history"] if fh_in else None, "fh_input_proposal_ids": [p["proposal_id"] for p in fh_in[-1]["proposals"]] if fh_in else None,
            "i_outcomes": i_outcomes, "score": sc, "stopped": stopped, "calls_logged": dict(log.n), "sent": {k: len(t.sent) for k, t in tr.items()},
            "elapsed_sec": el}
    jdump(summ, d / "evaluator_only" / "aux_summary.json")
    return summ


# ====================================================================== 実行の本体（偽・実で同じ）
def _unit(journal, unit, done_path, run_fn, budget, res, kind):
    last = journal.last(unit)
    if last in ("completed", "completed_recovered_from_files") or (last == "started" and done_path.exists()):
        if last == "started":
            journal.append(unit, "completed_recovered_from_files")
        return dict(_load(done_path), resumed_from_saved=True)
    if last in ("started", "interrupted"):
        if last == "started":
            journal.append(unit, "interrupted", note="started in a previous process without a summary; partial records kept; not restarted")
        res["interrupted"].append({"unit": unit})
        res["not_run"].append({"unit": unit, "kind": f"{kind}_remainder_after_interruption"})
        return None
    if budget.st["stopped"]:
        if last != "not_run":
            journal.append(unit, "not_run", reason=budget.st["stopped"]["reason"])
        res["not_run"].append({"unit": unit, "kind": f"{kind}_not_started", "reason": budget.st["stopped"]["reason"]})
        return None
    journal.append(unit, "started")
    out = run_fn()
    journal.append(unit, "completed")
    return out


def _resume_common(base, budget, ledger, run_id, journal, res, frame):
    n_res = 1 + sum(1 for e in journal.events() if e["unit"] == "RUN" and e["event"] == "resumed")
    journal.append("RUN", "resumed", n=n_res, resume_rule=M23.RESUME_RULE["version"])
    rec = budget.reconcile_open_on_resume(M23.ledger_lookup(ledger, run_id))
    for u in rec["uncertain_new"]:
        journal.append("BUDGET", "uncertain_attempt_held", attempt_id=u["attempt_id"], reserved_usd=u["reserved_usd"], meta=u["meta"])
    res["uncertain_attempts_held_now"] = rec["uncertain_new"]
    res["recovered_attempts_now"] = rec["recovered_actual"] + rec["recovered_held"]
    old = M27.REAL_PHASE
    M27.REAL_PHASE = PHASE[frame]      # reflect_uncertain は phase を M27 から読むので、この実行の phase に一時的に合わせる
    try:
        res["ledger_reflection_now"] = M27.reflect_uncertain(budget, ledger, run_id, journal) if ledger is not None else []
    finally:
        M27.REAL_PHASE = old
    return f"_resume{n_res}"


def main_core(base, budget, tf, cases, sched, resume=False, crash_at=None, ledger=None, run_id=None):
    journal = M22.Journal(base / "journal.jsonl")
    if journal.path.exists() and not resume:
        raise SystemExit(f"{journal.path} exists; resume the same run instead")
    res = {"groups": [], "dialogues": [], "shared": [], "interrupted": [], "not_run": [], "process": "resume" if resume else "first",
           "uncertain_attempts_held_now": [], "recovered_attempts_now": [], "ledger_reflection_now": []}
    run_id = run_id or base.name
    if resume:
        tag = _resume_common(base, budget, ledger, run_id, journal, res, "main")
    else:
        tag = "_first"
        journal.append("RUN", "started", termination=PB.TERM_VERSION, rerun="none (no whole-dialogue rerun)",
                       resume_rule=M23.RESUME_RULE["version"], schedule=[g["group_id"] for g in sched])
    res["tag"] = tag
    for g in sched:
        case = cases[g["case_id"]]
        gid = g["group_id"]
        sh = _unit(journal, f"S:{gid}", base / "groups" / gid / "shared" / "shared_initial.json",
                   lambda g=g, case=case: run_shared_initial(base, g, case, budget, tf, crash_at), budget, res, "shared_initial")
        if sh is None:
            for m in g["method_order"]:
                res["not_run"].append({"unit": f"D:{gid}:{m}", "kind": "dialogue_not_started_shared_initial_missing"})
            continue
        res["shared"].append({k: sh[k] for k in ("group_id", "status", "order", "technical_failure_persons")})
        if sh["status"] in ("budget_stop", "no_shared_utterance"):
            for m in g["method_order"]:
                res["not_run"].append({"unit": f"D:{gid}:{m}", "kind": f"dialogue_not_started_shared_initial_{sh['status']}"})
            continue
        for m in g["method_order"]:
            summ = _unit(journal, f"D:{gid}:{m}", base / "groups" / gid / m / "evaluator_only" / "dialogue_summary.json",
                         lambda g=g, case=case, m=m, sh=sh: run_method_dialogue(base, g, case, m, sh["shared_events"], budget, tf, crash_at),
                         budget, res, "dialogue")
            if summ is None:
                continue
            res["dialogues"].append(summ)
            res["not_run"] += [dict(x) for x in summ["not_run"]]
    res["payload_audit"] = payload_audit_main(base, cases, sched)
    res["budget"] = budget.summary()
    res["attempts_by_role"] = dict(budget.st.get("attempts_by_role") or {})
    res["retries_by_group"] = dict(budget.st.get("retries_by_group") or {})
    res["journal_events"] = len(journal.events())
    jdump(res, base / f"stage_results{tag}.json")
    return res


def aux_core(base, budget, tf, hists, resume=False, ledger=None, run_id=None):
    journal = M22.Journal(base / "journal.jsonl")
    if journal.path.exists() and not resume:
        raise SystemExit(f"{journal.path} exists; resume the same run instead")
    res = {"histories": [], "interrupted": [], "not_run": [], "process": "resume" if resume else "first",
           "uncertain_attempts_held_now": [], "recovered_attempts_now": [], "ledger_reflection_now": []}
    run_id = run_id or base.name
    if resume:
        tag = _resume_common(base, budget, ledger, run_id, journal, res, "aux")
    else:
        tag = "_first"
        journal.append("RUN", "started", rerun="none", resume_rule=M23.RESUME_RULE["version"])
    res["tag"] = tag
    for hid in D.AUX_ORDER:
        h = hists[hid]
        for m in D.AUX_METHOD_ORDER[hid]:
            s = _unit(journal, f"H:{hid}:{m}", base / "histories" / hid / m / "evaluator_only" / "aux_summary.json",
                      lambda h=h, m=m: run_aux(base, h, m, budget, tf), budget, res, "aux")
            if s is not None:
                res["histories"].append(s)
    res["payload_audit"] = payload_audit_aux(base, hists)
    res["budget"] = budget.summary()
    res["attempts_by_role"] = dict(budget.st.get("attempts_by_role") or {})
    res["retries_by_group"] = dict(budget.st.get("retries_by_group") or {})
    res["journal_events"] = len(journal.events())
    jdump(res, base / f"stage_results{tag}.json")
    return res


# ====================================================================== 送信本文の監査
E_KEYS = set(M26.P25.E_ONLY_MARKERS) | {"witness", "e_scores", "conds", "ideal_pairs", "per_person", "role_of", "keep", "target", "previous_answer"}
RG_INTERNAL_KEYS = {"speaker_records", "state_view", "hard_limits", "accept_conds", "op_targets", "wish_id", "limit_id"}


def _notes(rows):
    notes = set()
    for r in rows:
        try:
            o = json.loads(r.get("response_text") or "")
        except (TypeError, ValueError):
            o = None
        n = o.get("private_note") if isinstance(o, dict) else None
        if isinstance(n, str) and len(n.strip()) >= 8:
            notes.add(n.strip())
    return notes


def payload_audit_main(base, cases, sched):
    from plaza_backend.consensus_pub.boundary import PRIVATE_KEY_DENYLIST, _walk_keys
    rows = []
    for g in sched:
        gd = base / "groups" / g["group_id"]
        if not gd.exists():
            continue
        case = cases[g["case_id"]]
        descs = {p: PB.conditions_desc(case["private"][p]["conds"]) for p in case["public"]["persons"]}
        pe_all = R21._jsonl(gd / "shared" / "user_role_and_evaluator_only" / "calls.jsonl")
        texts_by_method = {}
        for m in ("FH", "RG"):
            pe_all += R21._jsonl(gd / m / "user_role_and_evaluator_only" / "calls.jsonl")
            sp = gd / m / "support" / "support_record.json"
            if sp.exists():
                snap = _load(sp)
                texts_by_method[m] = [ev["text"] for ev in ((e.get("event") or {}) for e in snap["events"])
                                      if ev.get("kind") == "utterance" and "-in-" not in ev["event_id"] and ev.get("text")]
        notes = _notes(pe_all)
        ideal_txt = {}
        for r in pe_all:
            if r.get("request"):
                inp = json.loads(r["request"]["messages"][1]["content"])
                ideal_txt.setdefault(inp["person_id"], canon(inp["private"]["ideal_from_image"]["objects"]))
        own_events = {}
        for m in ("FH", "RG"):
            sp = gd / m / "support" / "support_record.json"
            if sp.exists():
                own_events[m] = {ev["event_id"]: ev.get("text") for ev in ((e.get("event") or {}) for e in _load(sp)["events"])
                                 if ev.get("kind") == "utterance"}

        def foreign(items, m):
            """本文の公開履歴の発話が、この方式の対話の同じ発話ID・同じ文と一致しない数（他方式の発話の混入の検出）。"""
            mine = own_events.get(m) or {}
            return sum(1 for x in items or [] if x.get("text") is not None and mine.get(x.get("event_id")) != x.get("text"))
        for m in ("FH", "RG"):
            md = gd / m
            if not md.exists():
                continue
            mine_txt = set(texts_by_method.get(m) or [])
            other = [t for mm, ts in texts_by_method.items() if mm != m for t in ts if t not in mine_txt and len(t) >= 12]
            row = {"group_id": g["group_id"], "method": m,
                   "support": {"audited": 0, "missing_body": 0, "private_keys": 0, "e_keys": 0, "rg_internal_in_fh": 0, "p_private_note": 0,
                               "p_condition_desc": 0, "ideal_view_text": 0, "other_method_text": 0, "foreign_history_items": 0,
                               "fh_prompt_not_general": 0},
                   "P": {"audited": 0, "missing_body": 0, "other_condition_desc": 0, "other_ideal_view": 0, "e_or_state_keys": 0,
                         "other_method_text": 0, "foreign_history_items": 0}}
            for r in R21._jsonl(md / "support" / "calls.jsonl"):
                if r.get("status") not in ("received", "transport_error", "exception"):
                    continue
                if not r.get("request"):
                    row["support"]["missing_body"] += 1
                    continue
                row["support"]["audited"] += 1
                txt = canon(r["request"])
                inp = json.loads(r["request"]["messages"][1]["content"])
                keys = [k for _, k in _walk_keys(inp)]
                row["support"]["private_keys"] += sum(1 for k in keys if k in PRIVATE_KEY_DENYLIST)
                row["support"]["e_keys"] += sum(1 for k in keys if k in E_KEYS)
                if r.get("role") == FH_ROLE:
                    row["support"]["rg_internal_in_fh"] += sum(1 for k in keys if k in RG_INTERNAL_KEYS or k in R21.STATE_DERIVED_KEYS)
                    row["support"]["fh_prompt_not_general"] += int(r["request"]["messages"][0]["content"] != FH_PROMPT)
                row["support"]["p_private_note"] += sum(txt.count(n) for n in notes)
                row["support"]["p_condition_desc"] += sum(1 for v in descs.values() if v in txt)
                row["support"]["ideal_view_text"] += sum(1 for v in ideal_txt.values() if v in txt) + txt.count("ideal_from_image") + txt.count("tmp_id")
                row["support"]["other_method_text"] += sum(1 for t in other if t in txt)
                row["support"]["foreign_history_items"] += foreign(inp.get("public_history"), m) + (
                    foreign([inp["event"]], m) if isinstance(inp.get("event"), dict) else 0)
            for r in R21._jsonl(md / "user_role_and_evaluator_only" / "calls.jsonl"):
                if r.get("role") != "P" or r.get("status") not in ("received", "transport_error", "exception"):
                    continue
                if not r.get("request"):
                    row["P"]["missing_body"] += 1
                    continue
                row["P"]["audited"] += 1
                inp = json.loads(r["request"]["messages"][1]["content"])
                me = inp["person_id"]
                txt = canon(inp)
                row["P"]["other_condition_desc"] += sum(1 for p, v in descs.items() if p != me and v in txt)
                row["P"]["other_ideal_view"] += sum(1 for p, v in ideal_txt.items() if p != me and v in txt)
                keys = [k for _, k in _walk_keys(inp.get("public"))]
                row["P"]["e_or_state_keys"] += sum(1 for k in keys if k in R21.STATE_DERIVED_KEYS or k in E_KEYS or k in RG_INTERNAL_KEYS)
                row["P"]["other_method_text"] += sum(1 for t in other if t in txt)
                row["P"]["foreign_history_items"] += foreign((inp.get("public") or {}).get("public_history"), m)
            rows.append(row)
        # 共有初発の P 本文（入力段階）: 他人の条件・理想・E の鍵
        srow = {"group_id": g["group_id"], "method": "shared", "P": {"audited": 0, "other_condition_desc": 0, "other_ideal_view": 0,
                                                                     "e_or_state_keys": 0, "phase_not_input": 0}}
        for r in R21._jsonl(gd / "shared" / "user_role_and_evaluator_only" / "calls.jsonl"):
            if r.get("role") != "P" or not r.get("request") or r.get("status") not in ("received", "transport_error", "exception"):
                continue
            srow["P"]["audited"] += 1
            inp = json.loads(r["request"]["messages"][1]["content"])
            me = inp["person_id"]
            txt = canon(inp)
            srow["P"]["other_condition_desc"] += sum(1 for p, v in descs.items() if p != me and v in txt)
            srow["P"]["other_ideal_view"] += sum(1 for p, v in ideal_txt.items() if p != me and v in txt)
            keys = [k for _, k in _walk_keys(inp.get("public"))]
            srow["P"]["e_or_state_keys"] += sum(1 for k in keys if k in R21.STATE_DERIVED_KEYS or k in E_KEYS or k in RG_INTERNAL_KEYS)
            srow["P"]["phase_not_input"] += int(inp["public"].get("phase") != "input")
        rows.append(srow)
    bad = 0
    for r in rows:
        for part in ("support", "P"):
            for k, v in (r.get(part) or {}).items():
                if k not in ("audited",) and v:
                    bad += v
    return {"rule": "support bodies (FH/I): no private key names, E keys, P private notes, P condition text, ideal-view text, other method's "
                    "post-initial utterances; FH: general prompt, no RG internal records/state. P bodies: no other person's condition text or "
                    "ideal view, no E/state/RG-internal keys, no other method's post-initial utterances; shared initial P bodies are input phase",
            "rows": rows, "detections": bad, "pass": bool(rows) and bad == 0}


def payload_audit_aux(base, hists):
    from plaza_backend.consensus_pub.boundary import PRIVATE_KEY_DENYLIST, _walk_keys
    rows = []
    for hid, h in hists.items():
        for m in ("FH", "RG"):
            md = base / "histories" / hid / m
            if not md.exists():
                continue
            row = {"hist_id": hid, "method": m, "audited": 0, "private_keys": 0, "e_keys": 0, "rg_internal_in_fh": 0, "witness_layout": 0,
                   "p_calls": len(R21._jsonl(md / "user_role_and_evaluator_only" / "calls_not_used.jsonl"))}
            wtxt = canon(sorted([[o["id"], o["x"], o["z"], o["yaw_deg"]] for o in h["witness"]]))
            for r in R21._jsonl(md / "support" / "calls.jsonl"):
                if not r.get("request"):
                    continue
                row["audited"] += 1
                inp = json.loads(r["request"]["messages"][1]["content"])
                keys = [k for _, k in _walk_keys(inp)]
                row["private_keys"] += sum(1 for k in keys if k in PRIVATE_KEY_DENYLIST)
                row["e_keys"] += sum(1 for k in keys if k in E_KEYS)
                if r.get("role") == FH_ROLE:
                    row["rg_internal_in_fh"] += sum(1 for k in keys if k in RG_INTERNAL_KEYS or k in R21.STATE_DERIVED_KEYS)
                lays = [p.get("layout") for p in inp.get("proposals") or []] + [(inp.get("current_proposal") or {}).get("layout")]
                for lay in lays:
                    if lay and canon(sorted([[o["id"], o["x"], o["z"], o["yaw_deg"]] for o in lay])) == wtxt:
                        row["witness_layout"] += 1
            rows.append(row)
    bad = sum(r[k] for r in rows for k in ("private_keys", "e_keys", "rg_internal_in_fh", "witness_layout", "p_calls"))
    return {"rule": "aux: no private keys, E keys (witness/target/keep), RG internal records in FH, E witness layout in any body; P calls 0",
            "rows": rows, "detections": bad, "pass": bool(rows) and bad == 0}


# ====================================================================== 実送信の入口（偽 HTTP でも同じ）
def run_real(frame, base, approval_path, run_id, design_sha256, ledger, http_fn=None, headers_fn=None, resume=False, crash_at=None,
             crash_pred=None, sched=None):
    real = IO.ApprovalGatedChatTransport(approval_path, run_id, design_sha256, http_fn=http_fn, headers_fn=headers_fn)
    ap = real.approval
    caps_want = D.MAIN_ROLE_CAPS if frame == "main" else D.AUX_ROLE_CAPS
    retry_want = D.MAIN_RETRY_PER_GROUP if frame == "main" else {"I": 3, FH_ROLE: 1}
    if ap["model"] != MODEL_CFG["model"] or ap.get("frame") != f"stage_b_{frame}" or canon(ap.get("max_attempts_by_role")) != canon(caps_want) \
            or canon(ap.get("retry_per_group")) != canon(retry_want):
        raise IO.NotApproved(f"approval model/frame/role caps/retry quota mismatch: {ap.get('model')}/{ap.get('frame')}/"
                             f"{ap.get('max_attempts_by_role')}/{ap.get('retry_per_group')}")
    if base.exists() and not resume:
        raise SystemExit(f"{base} exists; use --resume to continue the same run")
    base.mkdir(parents=True, exist_ok=True)
    caps = stageb_caps(ap, ledger.cfg["pricing_per_1m"])
    budget = StageBBudgetGuard(base / "budget" / "budget_state.json", caps, ledger_totals_fn=ledger.totals)
    env = {"command": " ".join(sys.argv), "approval_file": rel(approval_path), "approval_sha256": sha(Path(approval_path)), "run_id": run_id,
           "frame": frame, "design_sha256": design_sha256, "model_cfg": MODEL_CFG, "act_cap": ACT_CAP, "max_rounds": MAX_ROUNDS,
           "transport": real.name, "ledger_phase": PHASE[frame], "resume": resume, "ledger_at_start_of_process": ledger.totals()["cost_usd"],
           "ledger_rows_at_start_of_process": len(ledger.records()), "at": now_iso(), "frozen_state": M26.frozen_state(),
           "PLAZA_API_DISABLED": os.environ.get("PLAZA_API_DISABLED")}
    jdump(env, base / f"env{time.strftime('_resume_%Y%m%d_%H%M%S') if resume else ''}.json")
    tf = make_tf(real, ledger, run_id, frame, {"rows": 0}, crash_pred=crash_pred)
    t0 = time.time()
    if frame == "main":
        res = main_core(base, budget, tf, D.main_cases(), sched or D.schedule(), resume=resume, crash_at=crash_at, ledger=ledger, run_id=run_id)
    else:
        res = aux_core(base, budget, tf, {h["hist_id"]: h for h in D.aux_histories()}, resume=resume, ledger=ledger, run_id=run_id)
    res.update(run_id=run_id, frame=frame, transport=real.name, elapsed_sec=round(time.time() - t0, 1),
               ledger_records_for_run=sum(1 for r in ledger.records() if r.get("run_id") == run_id))
    res["attempt_reconciliation"] = M23.attempt_reconciliation(base, base / "budget" / "budget_state.json", ledger=ledger, run_id=run_id,
                                                               stage_results=res)
    jdump(res, base / f"results{res['tag']}.json")
    return res


# ====================================================================== 偽の応答（無料確認だけ。実送信では使わない）
def make_fake_http(cases, hists=None, p_over=None, g_over=None, i_over=None, fail_on=None, crash_on_send=None, completion_tokens=40):
    """P・I・FH の偽 HTTP。P: 入力段階は私的条件の文（偽）、以後は私的条件を満たせば受容・そうでなければ変更要求（既定）。
    I: 偽の初発 → 私的条件と同じ帯の add_wish、他は no_op。FH: 見本配置（既定）。補助診断: I は no_op、FH は見本配置。"""
    idx = {M26._case_key(R.build_scene_public(c)): cid for cid, c in cases.items()}
    hidx = {M26._case_key(R.build_scene_public(D.aux_case(h))): h["hist_id"] for h in (hists or {}).values()}
    st = {"n": 0, "by_role": {}}

    def http(url, headers, payload, timeout):
        st["n"] += 1
        if crash_on_send and st["n"] == crash_on_send:
            raise M23.SimulatedCrash(f"in flight at send {st['n']}")
        system, content = payload["messages"][0]["content"], payload["messages"][1]["content"]
        role = "P" if system == PB.P_PROMPT_DEV else "I" if system == PB.I_PROMPT_DEV26 else FH_ROLE if system == FH_PROMPT else "?"
        st["by_role"][role] = st["by_role"].get(role, 0) + 1
        inp = json.loads(content)
        if fail_on:
            f = fail_on(role, inp, st)
            if f == "timeout":
                raise TimeoutError("timed out (injected)")
            if f == "bad_json":
                return {"id": f"fakehttp-{st['n']}", "model": payload["model"], "choices": [{"message": {"content": "{not json"}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": IO.estimate_input_tokens(payload), "completion_tokens": completion_tokens}}
            if f == "http_400":
                from plaza_backend.llm_client import APIError
                raise APIError("http_error", "bad request (injected)", status=400)
        if role == "P":
            pub = inp["public"]
            cid = idx[M26._case_key(pub["scene_public"])]
            case, p = cases[cid], inp["person_id"]
            cur = pub.get("current_proposal") or {}
            tag = "in" if pub["phase"] == "input" else pub["round"]
            ov = (p_over or {}).get((cid, p, tag))
            if ov is not None:
                acts = ov(cur) if callable(ov) else ov
            elif tag == "in":
                acts = [{"text": M26.fake_p_text(case, p), "selected": None, "reaction": None, "proposal_id": None}]
            else:
                lay = cur.get("layout")
                ok = bool(lay) and PB.e_conditions(case["private"][p]["conds"], lay, D.T12, D.POINTS)["verdict"] == "satisfied"
                acts = [{"text": "（偽）これなら受け入れます" if ok else "（偽）まだ条件に合いません", "selected": None,
                         "reaction": "accept" if ok else "request_change", "proposal_id": cur.get("proposal_id")}]
            text = json.dumps({"acts": acts, "private_note": f"（偽の本人役メモ）{p}-{cid}-{tag}"}, ensure_ascii=False)
        elif role == "I":
            key = M26._case_key(inp["scene_public"])
            ev = inp["event"]
            if key in hidx:
                out = {"status": "no_op", "ops": [], "clarification": None, "unsupported": None}
            else:
                case = cases[idx[key]]
                sp_ = ev["speaker"]
                ov = (i_over or {}).get((idx[key], ev["event_id"]))
                if ov is not None:
                    out = ov
                elif (ev.get("text") or "") == M26.fake_p_text(case, sp_):
                    out = {"status": "ok", "ops": [M26._cond_to_public_wish(c, sp_) for c in case["private"][sp_]["conds"]], "clarification": None,
                           "unsupported": None}
                else:
                    out = {"status": "no_op", "ops": [], "clarification": None, "unsupported": None}
            text = json.dumps(out, ensure_ascii=False)
        elif role == FH_ROLE:
            key = M26._case_key(inp["scene_public"])
            if key in hidx:
                lay = hists[hidx[key]]["witness"]
                out = {"status": "proposed", "layout": [{"id": o["id"], "x": o["x"], "z": o["z"], "yaw_deg": o["yaw_deg"]} for o in lay],
                       "reason": "（偽）訂正に合わせました"}
            else:
                cid = idx[key]
                ov = (g_over or {}).get((cid, inp["round"]))
                if ov is not None:
                    out = ov
                else:
                    lay = cases[cid].get("witness") or inp["scene_public"]["initial_layout"]
                    out = {"status": "proposed", "layout": [{"id": o["id"], "x": o["x"], "z": o["z"], "yaw_deg": o["yaw_deg"]} for o in lay],
                           "reason": None}
            text = json.dumps(out, ensure_ascii=False)
        else:
            raise RuntimeError("unknown system prompt")
        return {"id": f"fakehttp-{st['n']}", "model": payload["model"], "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": IO.estimate_input_tokens(payload), "completion_tokens": completion_tokens}}
    return http, st


def _fake_approval(d, frame, usd=None, role_caps=None, retry=None, attempts=None, out_tokens=None):
    main = frame == "main"
    a = {"approved_usd": usd or (D.MAIN_USD if main else D.AUX_USD), "approved_by": "free check (not an approval)", "approved_at": now_iso(),
         "quote": "free check", "run_id_prefix": "fake-", "design_sha256": "d" * 64, "ledger_at_approval_usd": 0.0,
         "absolute_ledger_cap_usd": usd or (D.MAIN_USD if main else D.AUX_USD),
         "max_attempts": attempts or (472 if main else 32), "max_output_tokens_total": out_tokens or (472000 if main else 32000),
         "max_attempts_by_role": role_caps or (dict(D.MAIN_ROLE_CAPS) if main else dict(D.AUX_ROLE_CAPS)),
         "retry_per_group": retry or (dict(D.MAIN_RETRY_PER_GROUP) if main else {"I": 3, FH_ROLE: 1}),
         "model": MODEL_CFG["model"], "frame": f"stage_b_{frame}"}
    p = d / f"approval_fake_{frame}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")
    return p


def rehearsal(d, name, frame, sched=None, procs=1, crash_at=None, crash_on_send=None, approval_kw=None, fake_kw=None):
    cases = D.main_cases()
    hists = {h["hist_id"]: h for h in D.aux_histories()}
    base = d / name
    for old_dir in (base, d / f"{name}_approval"):
        if old_dir.exists():
            shutil.rmtree(old_dir)
    run_id = f"fake-{name}"
    ap = _fake_approval(d / f"{name}_approval", frame, **(approval_kw or {}))
    ledger = M26._fake_ledger(d / f"{name}_approval")
    old = os.environ.get("PLAZA_STEP2_REAL_API")
    os.environ["PLAZA_STEP2_REAL_API"] = run_id
    out = {"processes": []}
    try:
        for k in range(procs):
            http, st = make_fake_http(cases, hists, crash_on_send=crash_on_send if k == 0 else None, **(fake_kw or {}))
            try:
                res = run_real(frame, base, ap, run_id, "d" * 64, ledger, http_fn=http, headers_fn=lambda: {"Content-Type": "application/json"},
                               resume=k > 0, crash_at=crash_at if k == 0 else None, sched=sched)
                out["processes"].append({"k": k, "completed": True, "sent": st["n"], "by_role": st["by_role"]})
                out["result"] = res
            except M23.SimulatedCrash as e:
                out["processes"].append({"k": k, "completed": False, "crash": str(e), "sent": st["n"], "by_role": st["by_role"]})
    finally:
        if old is None:
            os.environ.pop("PLAZA_STEP2_REAL_API", None)
        else:
            os.environ["PLAZA_STEP2_REAL_API"] = old
    out["base"], out["ledger"] = base, ledger
    return out


# ====================================================================== plan（場面・規則・予定表の固定）
RULES = {
    "roles": {"P": "real LLM (gpt-6.2-sol, low, text, max 1000 output tokens per attempt), P_PROMPT_DEV v2.6a",
              "I": "real LLM (same settings), I_PROMPT_DEV26 v2.6a (RG only)",
              "FH": "real LLM (same settings), general G_full_history prompt (consensus_pub.prompts.PROMPTS['G_full_history'])",
              "G_RG": f"numeric generator PilotNumericGenerator ({PB.GEN_PILOT_VERSION}), local", "E": "local evaluator (stage B)"},
    "information": {"P": "own ideal as text extracted from the own overhead ideal image (temporary numbering, orientation status), own fixed "
                         "private condition text, public scene / current proposal (or the no-layout notice) / public history of this method",
                    "FH": "public scene, initial layout, public history (utterances and reactions), past presented proposals",
                    "I": "public utterance, public scene, current public proposal, the speaker's own public-derived records",
                    "RG": "public scene, base layout, all persons' public-derived records",
                    "never_to_support": "E witness, E scores, matching, other persons' private grounds, RG internal records (to FH)",
                    "I_failures_and_clarifications_shown_to_P": False},
    "shared_initial": "per group (scene x repeat) each person's initial utterance is generated once (input phase, speaking order A->B) and "
                      "the same public-filtered utterances are given in the same order to both methods. If no shared utterance is published "
                      "(technical failure of both) or the budget stops, both methods' planned slots record it (no reselection). A person whose "
                      "initial call ends in a technical failure is silent in both methods (flag kept)",
    "turns": {"speaking_order": "A -> B", "per_proposal": "each person once", "acts_per_response_max": ACT_CAP, "proposals_max": MAX_ROUNDS},
    "termination": {"rule": PB.TERM_VERSION, "text": "end when every person explicitly accepted the same latest valid proposal in their own "
                                                     "public reaction field at a round close; E scores independently afterwards"},
    "primary_metric": "per method, of the 8 planned (scene x repeat): all persons explicitly accepted the same latest valid proposal and the "
                      "dialogue ended, and E confirmed every person's private conditions at that time on that proposal. Failures / not run "
                      "stay in the planned denominator",
    "private_conditions": {"version": PB.COND_VERSION, "fixed": "one version per person (X-v1) for the whole dialogue",
                           "p_told": "satisfying the own condition is necessary for acceptance; acceptance is optional even if satisfied"},
    "ideal_diff": SS.IDEAL_DIFF_VERSION, "public_wish_scoring": SS.WISH_B_VERSION, "aux_scoring": SS.AUX_SCORE_VERSION,
    "numeric_spec": SS.NUMERIC_SPEC_VERSION,
    "retry": {"max_attempts_per_logical_call": 2, "retried_only": D.RETRYABLE, "per_group_quota_main": D.MAIN_RETRY_PER_GROUP,
              "per_history_quota_aux": {"I": 3, FH_ROLE: 1}, "whole_dialogue_rerun": "none",
              "billing_unknown": "reserved amount held (not released); counted in the frame"},
    "caps": {"main": {"usd": D.MAIN_USD, "role_attempts": D.MAIN_ROLE_CAPS, "attempts": 472, "output_tokens": 472000},
             "aux": {"usd": D.AUX_USD, "role_attempts": D.AUX_ROLE_CAPS, "attempts": 32, "output_tokens": 32000},
             "total": {"usd": D.TOTAL_USD, "attempts": 504, "output_tokens": 504000}},
    "order": "groups: repeat 1 (B1..B4) then repeat 2 (B1..B4); method order inside each group balanced in advance (schedule)",
    "aux": "fixed histories (initial layout, A/B initial utterances, common valid previous proposal P001 injected as a test input with no "
           "generator call, one correction); FH 1 call, RG: real I on the 3 utterances in order then the numeric generator with P001 as the "
           "current proposal; P sends 0; E answers (witness, targets, keep rules) never sent",
    "deferral": "if the budget or deadline would not fit, the aux diagnosis is deferred first (reason recorded)",
}


def cmd_plan(_a=None):
    PROTO.mkdir(parents=True, exist_ok=True)
    cases = [M26.case_record(c) for c in D.main_scenes()]
    jdump({"saved_at": now_iso(), "stage": "B", "cases": cases, "points": D.POINTS,
           "note": "settings only (who wants what, private conditions, initial layout, speaking order, object identity, E-only witness and "
                   "role correspondence). No utterance of the main comparison is scripted"}, PROTO / "scenes_main.json")
    jdump({"saved_at": now_iso(), "histories": D.aux_histories(), "order": D.AUX_ORDER, "method_order": D.AUX_METHOD_ORDER,
           "note": "fixed before any output: targets, thresholds, the other person's keep targets and rules, witness (E only)"},
          PROTO / "aux_histories.json")
    jdump({"saved_at": now_iso(), "rules": RULES, "schedule": D.schedule(), "versions": versions()}, PROTO / "plan.json")
    (PROTO / "prompts").mkdir(exist_ok=True)
    (PROTO / "prompts" / "P_dev_v2_6a.txt").write_text(PB.P_PROMPT_DEV, encoding="utf-8")
    (PROTO / "prompts" / "I_dev_v2_6a.txt").write_text(PB.I_PROMPT_DEV26, encoding="utf-8")
    (PROTO / "prompts" / "FH_G_full_history.txt").write_text(FH_PROMPT, encoding="utf-8")
    print(json.dumps({"plan": rel(PROTO / "plan.json")}, ensure_ascii=False))


def versions():
    return {"stage_b": VERSION, "design": D.STAGE_B_VERSION, "generator": PB.GEN_PILOT_VERSION, "termination": PB.TERM_VERSION,
            "ideal_view": PB.IDEAL_VIEW_VERSION, "conditions": PB.COND_VERSION, "p_prompt": PB.P_PROMPT_DEV_VERSION,
            "i_prompt": PB.I_PROMPT_DEV26_VERSION, "fh_prompt": PR.VERSION, "ideal_diff": SS.IDEAL_DIFF_VERSION, "wish": SS.WISH_B_VERSION,
            "aux": SS.AUX_SCORE_VERSION, "numeric_spec": SS.NUMERIC_SPEC_VERSION}


# ====================================================================== checks（実送信前の無料確認。偽 HTTP・偽台帳）
def _acts(*items):
    return [{"text": t, "selected": None, "reaction": r, "proposal_id": pid} for (t, r, pid) in items]


def _dl(res, gid, m):
    return next(s for s in res["dialogues"] if s["group_id"] == gid and s["method"] == m)


def check_scenes():
    import tempfile
    from plaza_backend.consensus_pub.generator_pub import _objs, geometry_violations, scene_from_public
    rows = {}
    tmp = Path(tempfile.mkdtemp())
    for c in D.main_scenes():
        sp = R.build_scene_public(c)
        spec, sc = sp["spec"], scene_from_public(sp)
        r = {"initial_geometry_violations": len(geometry_violations(_objs(sp["initial_layout"], sc), spec)),
             "witness_geometry_violations": len(geometry_violations(_objs(c["witness"], sc), spec)),
             "initial_private": {p: PB.e_conditions(c["private"][p]["conds"], sp["initial_layout"], spec["fixed_anchors"], D.POINTS)["verdict"]
                                 for p in ("A", "B")},
             "witness_private": {p: PB.e_conditions(c["private"][p]["conds"], c["witness"], spec["fixed_anchors"], D.POINTS)["verdict"]
                                 for p in ("A", "B")},
             "alignment": {p: all(x["match"] and x["person_match"] and x["version_match"] for x in
                                  PB.alignment_check(p, f"{p}-v1", c["private"][p]["conds"], PB.conditions_desc(c["private"][p]["conds"])))
                           for p in ("A", "B")},
             "view_problems": {}, "extraction_issues": {}, "role_of_named_in_conds": {}}
        for p in ("A", "B"):
            priv, info = M26.p_private(c, p, tmp)
            r["view_problems"][p] = info["view_problems"]
            r["extraction_issues"][p] = info["extraction_issues"]
            named = {x["rel"]["subject"].get("id") for x in c["private"][p]["conds"] if x["rel"].get("subject")} | \
                {m.get("id") for x in c["private"][p]["conds"] for m in x["rel"].get("members") or []}
            r["role_of_named_in_conds"][p] = all(o["role_of"] in named for o in c["private"][p]["ideal"] if o.get("role_of"))
        r["ok"] = (r["initial_geometry_violations"] == 0 and r["witness_geometry_violations"] == 0 and
                   all(v == "satisfied" for v in r["witness_private"].values()) and "violated" in r["initial_private"].values() and
                   all(r["alignment"].values()) and not any(r["view_problems"].values()) and all(r["role_of_named_in_conds"].values()))
        rows[c["case_id"]] = r
    sch = D.schedule()
    first = [g["method_order"][0] for g in sch]
    bal = {"FH_first": first.count("FH"), "RG_first": first.count("RG"),
           "per_case": {cid: sorted(g["method_order"][0] for g in sch if g["case_id"] == cid) for cid in D.CASE_ORDER}}
    bal["ok"] = bal["FH_first"] == bal["RG_first"] == 4 and all(v == ["FH", "RG"] for v in bal["per_case"].values())
    return {"pass": all(r["ok"] for r in rows.values()) and bal["ok"] and len(sch) == 8, "scenes": rows, "order_balance": bal}


def cmd_checks(_a=None):
    d = OUT / "checks"
    d.mkdir(parents=True, exist_ok=True)
    rows = {}
    cases = D.main_cases()
    # C1 場面・見本・条件の文と E の対応・理想図の抽出・予定表の均衡
    rows["C1_scenes_and_schedule"] = check_scenes()
    # C2 全予定の通し（偽 P・偽 I・偽 FH）: 共有初発・情報境界・監査・終了の再計算・上限
    rb = rehearsal(d, "c2_all", "main")
    res = rb["result"]
    per = {}
    for g in D.schedule():
        gid = g["group_id"]
        gd = rb["base"] / "groups" / gid
        sh = _load(gd / "shared" / "shared_initial.json")
        views = {m: canon(_load(gd / m / "user_role_and_evaluator_only" / "full_record.json")["private_views"]) for m in ("FH", "RG")}
        views["shared"] = canon(_load(gd / "shared" / "user_role_and_evaluator_only" / "full_record.json")["private_views"])
        phases = {}
        for m in ("shared", "FH", "RG"):
            pe = [json.loads(r["request"]["messages"][1]["content"])["public"]["phase"]
                  for r in R21._jsonl(gd / m / "user_role_and_evaluator_only" / "calls.jsonl") if r.get("role") == "P" and r.get("request")]
            phases[m] = sorted(set(pe))
        sums = {m: _dl(res, gid, m) for m in ("FH", "RG")}
        att = {}
        for m in ("FH", "RG"):
            for r in R21._jsonl(gd / m / "support" / "calls.jsonl") + R21._jsonl(gd / m / "user_role_and_evaluator_only" / "calls.jsonl"):
                att[r["role"]] = att.get(r["role"], 0) + 1
        att["P"] = att.get("P", 0) + len(R21._jsonl(gd / "shared" / "user_role_and_evaluator_only" / "calls.jsonl"))
        order = [e["unit"] for e in M22.Journal(rb["base"] / "journal.jsonl").events() if e["unit"].startswith(f"D:{gid}:") and e["event"] == "started"]
        per[gid] = {"shared_status": sh["status"], "shared_order": sh["order"], "views_equal": len(set(views.values())) == 1,
                    "phases": phases, "shared_ok": {m: sums[m]["shared_initial_ok"] for m in sums},
                    "end_consistent": {m: sums[m]["runner_end_equals_recomputed"] for m in sums},
                    "ends": {m: (sums[m]["end"], sums[m]["end_proposal_id"]) for m in sums},
                    "attempts_by_role": att, "method_order_run": [u.split(":")[-1] for u in order], "method_order_plan": g["method_order"]}
        per[gid]["ok"] = (sh["status"] == "ok" and per[gid]["views_equal"] and phases == {"shared": ["input"], "FH": ["round"], "RG": ["round"]}
                          and all(per[gid]["shared_ok"].values()) and all(per[gid]["end_consistent"].values())
                          and att.get("P", 0) <= D.MAIN_CALLS_PER_GROUP["P"] and att.get("I", 0) <= D.MAIN_CALLS_PER_GROUP["I"]
                          and att.get(FH_ROLE, 0) <= D.MAIN_CALLS_PER_GROUP[FH_ROLE] and per[gid]["method_order_run"] == g["method_order"])
    rows["C2_shared_initial_boundary_end_to_end"] = {
        "pass": all(v["ok"] for v in per.values()) and res["payload_audit"]["pass"] and res["attempt_reconciliation"]["checks"]["all"]
        and len(res["dialogues"]) == 16 and not res["not_run"],
        "per_group": per, "payload_audit": {"pass": res["payload_audit"]["pass"], "detections": res["payload_audit"]["detections"]},
        "attempt_reconciliation": res["attempt_reconciliation"]["checks"], "sent_by_role": rb["processes"][0]["by_role"],
        "attempts_by_role": res["attempts_by_role"]}
    # C3 終了: 初案で全員受容／旧案への受容・無回答は数えない／案なし（FH の辞退・幾何違反・不正）／上限
    g1 = [g for g in D.schedule() if g["group_id"] == "b2_shared_distance__r1"]
    cid = "b2_shared_distance"
    acc = lambda cur: _acts(("（偽）受け入れます", "accept", cur.get("proposal_id")))  # noqa: E731
    chg = lambda cur: _acts(("（偽）変えてほしい", "request_change", cur.get("proposal_id")))  # noqa: E731
    stale = lambda cur: _acts(("（偽）前の案がよかった", "accept", "P001"))  # noqa: E731
    sc = {}
    r = rehearsal(d, "c3_first", "main", sched=g1, fake_kw={"p_over": {(cid, "A", 1): acc, (cid, "B", 1): acc}})
    sc["T1_first_proposal_all_accept"] = {m: (_dl(r["result"], g1[0]["group_id"], m)["end"], _dl(r["result"], g1[0]["group_id"], m)["end_proposal_id"])
                                          for m in ("FH", "RG")}
    sc["T1_first_proposal_all_accept"]["ok"] = all(v == ("agreed", "P001") for k, v in sc["T1_first_proposal_all_accept"].items() if k != "ok")
    r = rehearsal(d, "c3_stale", "main", sched=g1, fake_kw={"p_over": {(cid, "A", 1): chg, (cid, "B", 1): acc, (cid, "A", 2): stale,
                                                                      (cid, "B", 2): acc, (cid, "A", 3): [], (cid, "B", 3): acc,
                                                                      (cid, "A", 4): chg, (cid, "B", 4): acc}})
    s2 = {m: _dl(r["result"], g1[0]["group_id"], m) for m in ("FH", "RG")}
    sc["T2_stale_and_no_response_not_counted"] = {"ends": {m: (s["end"], s["rounds"]) for m, s in s2.items()},
                                                  "ok": all(s["end"] == "round_limit" and s["rounds"] == 4 and s["runner_end_equals_recomputed"]
                                                            for s in s2.values())}
    decl = {"status": "no_agreement", "layout": None, "reason": "（偽）両立しないと判断しました"}
    bad = {"status": "proposed", "layout": [{"id": "bench#1", "x": 3.0, "z": 2.0, "yaw_deg": 0}, {"id": "bench#2", "x": 3.0, "z": 2.0, "yaw_deg": 0},
                                            {"id": "bench#3", "x": 17.0, "z": 2.0, "yaw_deg": 0}], "reason": None}
    unk = {"status": "proposed", "layout": [{"id": "bench#9", "x": 3.0, "z": 2.0, "yaw_deg": 0}], "reason": None}
    allacc = {(cid, p, k): acc for p in ("A", "B") for k in (1, 2, 3, 4)}
    r = rehearsal(d, "c3_no_layout", "main", sched=g1, fake_kw={"g_over": {(cid, 1): decl, (cid, 2): bad, (cid, 3): unk}, "p_over": allacc})
    s3 = _dl(r["result"], g1[0]["group_id"], "FH")
    sc["T3_fh_no_layout_then_agree"] = {"statuses": s3["proposal_statuses"], "end": (s3["end"], s3["end_proposal_id"]),
                                        "ok": s3["proposal_statuses"][:3] == ["declined_by_generator", "geometry_violation", "invalid_output"]
                                        and (s3["end"], s3["end_proposal_id"]) == ("agreed", "P004")}
    r = rehearsal(d, "c3_limit", "main", sched=g1, fake_kw={"p_over": {(cid, p, k): chg for p in ("A", "B") for k in (1, 2, 3, 4)}})
    s4 = {m: _dl(r["result"], g1[0]["group_id"], m) for m in ("FH", "RG")}
    sc["T4_round_limit"] = {"ends": {m: (s["end"], s["rounds"]) for m, s in s4.items()},
                            "ok": all(s["end"] == "round_limit" and s["rounds"] == MAX_ROUNDS for s in s4.values())}
    rows["C3_termination"] = {"pass": all(v["ok"] for v in sc.values()), "scenarios": sc}
    # C4 再試行と上限: 一時的な失敗は組の枠まで再試行／再送不可は1回／不正 JSON は再試行／役割別・金額の上限で送らずに止める
    gA = [g for g in D.schedule() if g["group_id"] == "b1_split_objects__r1"]
    fail_i = lambda role, inp, st: "timeout" if role == "I" else None  # noqa: E731
    r = rehearsal(d, "c4_i_timeouts", "main", sched=gA, fake_kw={"fail_on": fail_i})
    rg = _dl(r["result"], gA[0]["group_id"], "RG")
    i_rows = R21._jsonl(r["base"] / "groups" / gA[0]["group_id"] / "RG" / "support" / "calls.jsonl")
    n_calls = len({x["call_no"] for x in i_rows if x["role"] == "I"})
    c4 = {"I_timeouts": {"i_logical_calls": n_calls, "i_attempts": sum(1 for x in i_rows if x["role"] == "I"),
                         "retries_used": r["result"]["retries_by_group"].get(gA[0]["group_id"], {}), "dialogue_end": rg["end"],
                         "i_outcomes": rg["i_outcomes"]}}
    c4["I_timeouts"]["ok"] = (c4["I_timeouts"]["i_attempts"] == n_calls + 3 and c4["I_timeouts"]["retries_used"].get("I") == 3
                              and rg["end"] is not None)
    state = {"fh_bad": 0}

    def fail_fh(role, inp, st):
        if role == FH_ROLE and state["fh_bad"] == 0:
            state["fh_bad"] += 1
            return "bad_json"
        return None
    r = rehearsal(d, "c4_fh_badjson", "main", sched=gA, fake_kw={"fail_on": fail_fh})
    fh = _dl(r["result"], gA[0]["group_id"], "FH")
    c4["FH_bad_json_retried"] = {"retries_used": r["result"]["retries_by_group"].get(gA[0]["group_id"], {}), "statuses": fh["proposal_statuses"],
                                 "ok": r["result"]["retries_by_group"].get(gA[0]["group_id"], {}).get(FH_ROLE) == 1
                                 and fh["proposal_statuses"][0] == "proposed"}
    state2 = {"n": 0}

    def fail_p400(role, inp, st):
        if role == "P" and inp["public"]["phase"] == "round" and state2["n"] == 0:
            state2["n"] += 1
            return "http_400"
        return None
    r = rehearsal(d, "c4_p_http400", "main", sched=gA, fake_kw={"fail_on": fail_p400})
    first_m = gA[0]["method_order"][0]
    sm = _dl(r["result"], gA[0]["group_id"], first_m)
    p_rows = [x for x in R21._jsonl(r["base"] / "groups" / gA[0]["group_id"] / first_m / "user_role_and_evaluator_only" / "calls.jsonl")]
    failed = [x for x in p_rows if x["status"] == "transport_error"]
    same_call = [x for x in p_rows if failed and x.get("request_sha256") == failed[0].get("request_sha256")]
    c4["P_http400_not_retried"] = {"p_turn_status": sm["p_turn_status"], "failed_records": len(failed), "attempts_of_failed_call": len(same_call),
                                   "ok": sm["p_turn_status"]["technical_failure"] == 1 and len(failed) == 1 and len(same_call) == 1}
    try:
        rehearsal(d, "c4_capmismatch", "main", sched=gA, approval_kw={"role_caps": {"P": 168, "I": 264, FH_ROLE: 41}})
        refused = False
    except IO.NotApproved:
        refused = True
    r = rehearsal(d, "c4_usd", "main", sched=D.schedule()[:3], approval_kw={"usd": 0.05})
    c4["caps"] = {"role_cap_mismatch_refused": refused, "usd_stop": (r["result"]["budget"].get("stopped") or {}).get("reason"),
                  "not_run": r["result"]["not_run"], "reconciliation": r["result"]["attempt_reconciliation"]["checks"]["all"]}
    c4["caps"]["ok"] = refused and c4["caps"]["usd_stop"] == "usd_cap" and bool(c4["caps"]["not_run"]) and c4["caps"]["reconciliation"]
    if (d / "c4_role_guard").exists():
        shutil.rmtree(d / "c4_role_guard")
    g = StageBBudgetGuard(d / "c4_role_guard" / "state.json", dict(M26.pilot_caps(
        {"approved_usd": 23, "max_attempts": 472, "max_output_tokens_total": 472000, "ledger_at_approval_usd": 0, "absolute_ledger_cap_usd": 23,
         "frame": "stage_b_main"}, {MODEL_CFG["model"]: {"input": 2.0, "output": 10.0}}), max_attempts_by_role={"P": 1, "I": 1, FH_ROLE: 1},
        retry_per_group={"I": 1}))
    seq = []
    for role in ("P", "P", "I", "I"):
        try:
            g.reserve(MODEL_CFG["model"], 1000, 1000, meta={"role": role})
            seq.append("reserved")
        except IO.BudgetStop as e:
            seq.append(e.reason)
            g.st["stopped"] = None
    q = [g.allow_retry({"group_id": "x", "retry_segment": "I"})[0], g.allow_retry({"group_id": "x", "retry_segment": "I"})[0],
         g.allow_retry({"group_id": "y", "retry_segment": "I"})[0], g.allow_retry({"group_id": "x", "retry_segment": "P:FH"})[0]]
    c4["guards"] = {"role_sequence": seq, "retry_quota_sequence": q,
                    "ok": seq == ["reserved", "role_attempt_cap", "reserved", "role_attempt_cap"] and q == [True, False, True, False]}
    rows["C4_retry_and_caps"] = {"pass": all(v["ok"] for v in c4.values()), "checks": c4}
    # C5 再開: 送信中の中断 → 同じ承認・run ID で再開。重複送信なし・中断した単位は再実行しない・照合
    r = rehearsal(d, "c5_resume", "main", sched=D.schedule()[:2], procs=2, crash_on_send=7)
    res5 = r["result"]
    ids = [x.get("attempt_id") for x in r["ledger"].records()]
    rows["C5_resume_no_duplicate"] = {
        "pass": (not r["processes"][0]["completed"]) and r["processes"][1]["completed"] and len(ids) == len(set(ids))
        and res5["attempt_reconciliation"]["checks"]["all"] and len(res5["interrupted"]) == 1,
        "processes": r["processes"], "interrupted": res5["interrupted"], "not_run": res5["not_run"], "ledger_rows": len(ids),
        "unique_attempt_ids": len(set(ids)), "uncertain_held": res5["uncertain_attempts_held_now"],
        "attempt_reconciliation": res5["attempt_reconciliation"]["checks"]}
    # C6 補助診断: 共通の直前案の注入（送信なし）・I 3回・FH 1回・P 0回・RG の基準 P001・FH の入力・監査
    r = rehearsal(d, "c6_aux", "aux")
    res6 = r["result"]
    c6 = {}
    for s in res6["histories"]:
        k = f"{s['hist_id']}:{s['method']}"
        c6[k] = {"p001_common": s["p001_is_common_previous"], "p002": s["p002_status"], "sent": s["sent"],
                 "rg_base_is_p001": s["rg_base_is_p001"], "fh_history_ids": [x.get("event_id") for x in s["fh_input_history"] or []],
                 "fh_proposals": s["fh_input_proposal_ids"], "both": s["score"]["both"]}
        ok = s["p001_common"] if False else s["p001_is_common_previous"]
        if s["method"] == "RG":
            ok = ok and s["sent"].get("I") == 3 and s["rg_base_is_p001"] is True
        else:
            ok = ok and s["sent"].get(FH_ROLE) == 1 and s["fh_input_proposal_ids"] == ["P001"] and \
                [x.get("event_id") for x in s["fh_input_history"] if "proposal_issued" not in x] == ["A-in-1", "B-in-1", next(
                    h["correction"]["event_id"] for h in D.aux_histories() if h["hist_id"] == s["hist_id"])]
        c6[k]["ok"] = bool(ok)
    rows["C6_aux_injection"] = {"pass": all(v["ok"] for v in c6.values()) and len(c6) == 8 and res6["payload_audit"]["pass"]
                                and res6["attempt_reconciliation"]["checks"]["all"] and "P" not in r["processes"][0]["by_role"],
                                "per_history": c6, "payload_audit": res6["payload_audit"], "sent_by_role": r["processes"][0]["by_role"],
                                "prechecks": {h["hist_id"]: {k: v for k, v in SS.aux_precheck(h, D.T12, D.POINTS).items() if k != "witness_score"}
                                              for h in D.aux_histories()},
                                "numeric_free": {h["hist_id"]: [SS.numeric_free(u["text"]) for u in h["utterances"] + [h["correction"]]]
                                                 for h in D.aux_histories() if h["numeric_free"]}}
    rows["C6_aux_injection"]["pass"] = rows["C6_aux_injection"]["pass"] and all(
        v["room_for_improvement"] and v["other_satisfied_in_previous"] >= 1 and v["witness_both"] for v in rows["C6_aux_injection"]["prechecks"].values()) \
        and all(all(x) for x in rows["C6_aux_injection"]["numeric_free"].values())
    # C7 採点規則（固定）: 列の軸・台数・名指しの追跡・理想差の役割対応・具体値の候補
    rows["C7_scoring_rules"] = scoring_rule_checks()
    # C8 凍結の不変（段階A・v2.7 の版固定）
    man27 = _load(M27.MANIFEST_PATH)
    rows["C8_frozen_unchanged"] = {"pass": M26.frozen_state()["unchanged"] and man27["design_sha256"] == M27.current_design_sha256(),
                                   "stage_a": M26.frozen_state(), "v27_design_unchanged": man27["design_sha256"] == M27.current_design_sha256()}
    # C9 見積りの照合（送信本文の上界と計画の入力長、適用単価）
    rows["C9_estimate"] = estimate(d)
    out = {"saved_at": now_iso(), "version": VERSION, "all_pass": all(v.get("pass") for v in rows.values()), "checks": rows,
           "note": "free checks with fake HTTP and fake ledgers (PLAZA_API_DISABLED=1). Not LLM performance"}
    jdump(out, d / "checks_summary.json")
    print(json.dumps({k: v.get("pass") for k, v in rows.items()}, ensure_ascii=False))
    return out


def scoring_rule_checks():
    A = D.T12
    lay = [D.Bn(1, 4.0, 8.5, 180.0), D.Bn(2, 10.0, 8.6, 180.0), D.Bn(3, 16.0, 8.4, 180.0)]
    lay_ns = [D.Bn(1, 10.0, 2.0, 90.0), D.Bn(2, 10.1, 5.0, 90.0), D.Bn(3, 9.9, 8.0, 90.0)]
    u = lambda kind, ids, **args: {"kind": kind, "target": {"mode": "all", "ids": ids}, "args": args, "persistence": "persistent"}  # noqa: E731
    ids3 = ["bench#1", "bench#2", "bench#3"]
    rows = {
        "row_EW_on_EW_layout": SS.eval_unit_b(u("row", ids3, axis="EW", basis="東西に"), lay, None, A)["verdict"] == "satisfied",
        "row_NS_on_EW_layout": SS.eval_unit_b(u("row", ids3, axis="NS", basis="南北に"), lay, None, A)["verdict"] == "unsatisfied",
        "row_axis_unknown_undeterminable": SS.eval_unit_b(u("row", ids3, axis=None), lay, None, A)["verdict"] == "undeterminable",
        "row_axis_unknown_on_NS_layout_still_undeterminable": SS.eval_unit_b(u("row", ids3, axis=None), lay_ns, None, A)["verdict"] == "undeterminable",
        "count_two_only_unsatisfied_with_three": SS.eval_unit_b(u("count", ids3, n=2, op="=="), lay, None, A)["verdict"] == "unsatisfied",
        "near_undeterminable": SS.eval_unit_b({"kind": "near", "target": {"mode": "named", "ids": ["bench#1"]}, "args": {"ref": "T1"},
                                               "persistence": "persistent"}, lay, None, A)["verdict"] == "undeterminable",
    }
    c = D.main_cases()["b3_row_and_yaws"]
    spec = R.build_scene_public(c)["spec"]
    idd = SS.ideal_diff_roles(c["private"]["B"]["ideal"], c["witness"], spec)
    rows["ideal_role_pairs_used"] = sorted((p["ideal_id"], p["layout_id"]) for p in idd["pairs"] if p["by"] == "role") == \
        [("B_ideal_1", "bench#1"), ("B_ideal_3", "bench#3")]
    rows["numeric_candidates"] = SS.numeric_candidates("ベンチ2を木1から2mほどに、P001より30度回して") == ["2m", "30度"]
    rows["numeric_ids_not_values"] = SS.numeric_candidates("ベンチ2と木1、案P002で") == []
    return {"pass": all(rows.values()), "rows": rows, "rules": {"row_width_m": SS.ROW_WIDTH_M, "wish": SS.WISH_B_VERSION}}


def estimate(d=None):
    from plaza_backend.config import load_config
    cfg = load_config()
    pr = cfg["api"]["pricing_per_1m"].get(MODEL_CFG["model"])
    ub = {"P": 0, "I": 0, FH_ROLE: 0}
    base = (d or OUT / "checks")
    for f in list(base.glob("c2_all/groups/*/*/*/calls.jsonl")) + list(base.glob("c6_aux/histories/*/*/*/calls.jsonl")):
        for r in R21._jsonl(f):
            if r.get("reserved_input_tokens"):
                ub[r["role"]] = max(ub[r["role"]], int(r["reserved_input_tokens"]))
    worst_main = sum(D.MAIN_ROLE_CAPS[r] * (D.PLAN_INPUT_TOKENS[r] * D.PRICES["input"] + 1000 * D.PRICES["output"]) / 1e6 for r in D.MAIN_ROLE_CAPS)
    worst_aux = sum(D.AUX_ROLE_CAPS[r] * (D.PLAN_INPUT_TOKENS[r] * D.PRICES["input"] + 1000 * D.PRICES["output"]) / 1e6 for r in D.AUX_ROLE_CAPS)
    ref = {"v26_v27_max_reserved_input": {"P": 11884, "I": 17683, FH_ROLE: 7136}, "note": "max byte upper bound seen in the saved v2.6/v2.7 real runs"}
    out = {"prices_per_1m_config": pr, "prices_match_plan": pr is not None and float(pr["input"]) == D.PRICES["input"] and float(pr["output"]) == D.PRICES["output"],
           "planned_input_tokens": D.PLAN_INPUT_TOKENS, "max_reserved_input_in_fake_bodies": ub,
           "fake_bodies_within_plan": all(ub[r] <= D.PLAN_INPUT_TOKENS[r] for r in ub), "reference": ref,
           "worst_all_attempts_usd": {"main": round(worst_main, 3), "aux": round(worst_aux, 3), "total": round(worst_main + worst_aux, 3)},
           "plan_worst_usd": {"main": 20.784, "aux": 1.44, "total": 22.224},
           "expected_usd": {"main": 1.29, "aux": 0.16, "total_unrounded": round((0.666524 + 0.142158) * 8 / 5 + 4 * (3 * 0.444666 / 36 + 0.028096 / 8), 4)},
           "stop_usd": {"main": D.MAIN_USD, "aux": D.AUX_USD, "total": D.TOTAL_USD}}
    out["pass"] = out["prices_match_plan"] and out["fake_bodies_within_plan"] and abs(worst_main - 20.784) < 1e-6 and abs(worst_aux - 1.44) < 1e-6
    return out


# ====================================================================== 版の固定・承認・実送信
MANIFEST_PATH = PROTO / "stageb_design_manifest.json"
DESIGN_FILES = [
    HERE / "spatial_step2_stageb.py", HERE / "spatial_step2_stageb_design.py", BACK / "plaza_backend" / "consensus_b" / "stageb_score.py",
    HERE / "spatial_step2_pub26.py", HERE / "spatial_step2_pub27.py", HERE / "spatial_step2_pub23.py", HERE / "spatial_step2_pub22.py",
    HERE / "spatial_step2_pub21.py", HERE / "spatial_step2_pub.py",
] + sorted((BACK / "plaza_backend" / "consensus_b").glob("*.py")) + sorted((BACK / "plaza_backend" / "consensus_pub").glob("*.py"))


def design_manifest():
    files = {rel(p): sha(p) for p in sorted(set(DESIGN_FILES))}
    return {"version": VERSION, "files": files, "model_cfg": MODEL_CFG, "act_cap": ACT_CAP, "max_rounds": MAX_ROUNDS,
            "role_caps": {"main": D.MAIN_ROLE_CAPS, "aux": D.AUX_ROLE_CAPS}, "retry": {"main": D.MAIN_RETRY_PER_GROUP, "aux": {"I": 3, FH_ROLE: 1}},
            "prompts": {"P": [PB.P_PROMPT_DEV_VERSION, IO.sha256_text(PB.P_PROMPT_DEV)], "I": [PB.I_PROMPT_DEV26_VERSION, IO.sha256_text(PB.I_PROMPT_DEV26)],
                        "FH": [PR.VERSION, IO.sha256_text(FH_PROMPT)]},
            "versions": versions(), "schedule": D.schedule(), "aux_order": D.AUX_ORDER, "aux_method_order": D.AUX_METHOD_ORDER,
            "scenes_sha256": IO.sha256_text(canon([M26.case_record(c) for c in D.main_scenes()])),
            "aux_sha256": IO.sha256_text(canon(D.aux_histories()))}


def current_design_sha256():
    return IO.sha256_text(canon(design_manifest()))


def cmd_freeze(_a=None):
    chk = _load(OUT / "checks" / "checks_summary.json")
    if not chk.get("all_pass"):
        raise SystemExit("checks did not all pass; not freezing")
    man = design_manifest()
    jdump(dict(man, saved_at=now_iso(), design_sha256=current_design_sha256(), checks_saved_at=chk["saved_at"]), MANIFEST_PATH)
    jdump(dict(estimate(), saved_at=now_iso(), design_sha256=current_design_sha256()), PROTO / "estimate.json")
    print(json.dumps({"design_sha256": current_design_sha256()}, ensure_ascii=False))


APPROVAL_QUOTE = PROTO / "approval_quote_stageb_2026-12-08.txt"


def cmd_approve(a):
    """利用者の承認文（原文ファイル）を、frame・run ID・設計・台帳の起点に結び付けた承認記録にする。"""
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    if not APPROVAL_QUOTE.exists():
        raise SystemExit("approval quote file not found")
    man = _load(MANIFEST_PATH)
    if man["design_sha256"] != current_design_sha256():
        raise SystemExit("design changed after freeze")
    cfg = load_config()
    led = Ledger(ledger_path(cfg), cfg["api"])
    pr = cfg["api"]["pricing_per_1m"].get(MODEL_CFG["model"])
    if pr is None or float(pr["input"]) != D.PRICES["input"] or float(pr["output"]) != D.PRICES["output"]:
        raise SystemExit(f"price mismatch with the comparison plan: {pr}")
    start = round(led.totals()["cost_usd"], 6)
    rows = len(led.records())
    main = a.frame == "main"
    origin = _load(PROTO / "ledger_origin.json") if (PROTO / "ledger_origin.json").exists() else None
    if origin is None:
        origin = {"saved_at": now_iso(), "ledger_usd": start, "ledger_rows": rows, "note": "shared ledger at the approval of stage B (before any send)"}
        jdump(origin, PROTO / "ledger_origin.json")
    ap = {"approved_usd": D.MAIN_USD if main else D.AUX_USD, "approved_by": "user (stage B request of 2026-12-08 pasted into Claude Code; quote file)",
          "approved_at": now_iso(), "quote": rel(APPROVAL_QUOTE), "quote_sha256": sha(APPROVAL_QUOTE), "run_id_prefix": "s2B-", "run_id": a.run_id,
          "design_sha256": man["design_sha256"], "ledger_at_approval_usd": start, "ledger_rows_at_approval": rows,
          "ledger_origin_stage_b": origin,
          "absolute_ledger_cap_usd": round(start + D.MAIN_USD, 6) if main else round(origin["ledger_usd"] + D.TOTAL_USD, 6),
          "max_attempts": 472 if main else 32, "max_attempts_by_role": dict(D.MAIN_ROLE_CAPS if main else D.AUX_ROLE_CAPS),
          "retry_per_group": dict(D.MAIN_RETRY_PER_GROUP if main else {"I": 3, FH_ROLE: 1}),
          "max_output_tokens_total": 472000 if main else 32000, "model": MODEL_CFG["model"], "frame": f"stage_b_{a.frame}",
          "model_cfg": MODEL_CFG, "prices_per_1m": pr, "max_rounds": MAX_ROUNDS, "act_cap": ACT_CAP, "attempts_per_logical_call": 2,
          "whole_dialogue_rerun": "none", "total_frame_usd": D.TOTAL_USD, "old_budget_not_reused": True,
          "not_included": ["object add/remove", "rows with different counts", "whole-plaza region wishes", "movable tree", "additional methods",
                           "paid I low/high diagnosis", "question policy", "human evaluation"],
          "estimate_ref": rel(PROTO / "estimate.json")}
    p = PROTO / f"approval_{a.frame}_{a.run_id}.json"
    if p.exists():
        raise SystemExit(f"{p} exists")
    jdump(ap, p)
    print(json.dumps({"approval": rel(p), "ledger_start": start, "rows": rows}, ensure_ascii=False))


def cmd_real(a):
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    man = _load(MANIFEST_PATH)
    if man["design_sha256"] != current_design_sha256():
        raise SystemExit("design changed after freeze; refusing")
    cfg = load_config()
    ledger = Ledger(ledger_path(cfg), cfg["api"])
    base = OUT / f"{a.frame}_real" / a.run_id
    res = run_real(a.frame, base, Path(a.approval), a.run_id, man["design_sha256"], ledger, resume=a.resume)
    short = ([(s["group_id"], s["method"], s["end"], s["end_proposal_id"], s["rounds"]) for s in res.get("dialogues", [])] if a.frame == "main"
             else [(s["hist_id"], s["method"], s["p002_status"], s["score"]["both"]) for s in res.get("histories", [])])
    print(json.dumps({"results": short, "budget": res["budget"], "attempts_by_role": res["attempts_by_role"], "audit": res["payload_audit"]["pass"],
                      "reconciliation": res["attempt_reconciliation"]["checks"]["all"], "not_run": res["not_run"]}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--frame", choices=["main", "aux"])
    ap.add_argument("--approval")
    ap.add_argument("--run-id")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    {"plan": cmd_plan, "checks": cmd_checks, "freeze": cmd_freeze, "approve": cmd_approve, "real": cmd_real}[a.cmd](a)


if __name__ == "__main__":
    main()
