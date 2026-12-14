"""ステップ2 v2.7-dev（2026-12-08）: 固定台数・2人の既存5場面に FH（全履歴LLM）を各1対話追加し、保存済み RG（v2.6）と並べる。

教授相談用の開発比較（既存の開発例・各1対話・非同時）。段階Bではない。方式の優劣・人への有効性は結論しない。
- 共有初発: v2.6 の RG 実記録（run s2v26-P2-20261208a）の S-in-end より前に公開フィルタを通った発話の許可欄（3・2・2・4・2件）を、
  同じ公開フィルタで作り直して FH の対話に入れる。初発は再生成しない（P の入力段階の送信は0回）。
- FH: 既存の一般的な G_full_history の指示文（consensus_pub.prompts.PROMPTS["G_full_history"]）。入力は公開仕様・初期配置・
  この対話の公開履歴・過去の公開案だけ。解釈器 I は使わない（呼び出し0回）。出力には RG の数値探索・据え置きを掛けず、
  共通の検証（公開ID・敷地・重なり）だけを掛ける。
- P: v2.6 と同じ本人役（P_PROMPT_DEV v2.6a、画像から抽出した本文、固定の私的条件の文）。第1案以降は FH の案と、この対話の公開履歴を見て応答する。
- 終了: v2.6 と同じ（pilot-termination-explicit-v0。旧方式の終了値は別の列）。最大4案、1応答最大3 act。
- 公開希望の共通採点: plaza_backend/consensus_b/public_wish_b.py と、書き出し spatial_step2_pub27_wishes.py（FH の実行前に固定）。

使い方（実 API の分岐以外は PLAZA_API_DISABLED=1）:
  python analysis/spatial_step2_pub27.py checks         # 無料確認（共有初発・入力・終了・再開・上限・検証・採点）
  python analysis/spatial_step2_pub27.py freeze         # 版の固定（ハッシュ）と送信本文からの見積り
  python analysis/spatial_step2_pub27.py approve --run-id ID   # 利用者の承認文（原文ファイル）を承認記録にする。台帳の起点を固定
  python analysis/spatial_step2_pub27.py real --approval PATH --run-id ID [--resume]
  python analysis/spatial_step2_pub27.py score [--run-id ID]  # 公開希望の共通採点（RG は保存結果、FH は実行結果）
出力先: doc/research/spatial_consensus/step2_v2/v2_7/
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
import spatial_step2_pub26 as M26  # noqa: E402  v2.6（変更しない。場面・P の本文・E・終了・RG の保存結果）
import spatial_step2_pub27_wishes as W  # noqa: E402
from plaza_backend import consensus_pub as CP  # noqa: E402
from plaza_backend.consensus_b import pilot_b as PB  # noqa: E402
from plaza_backend.consensus_b import public_wish_b as PW  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_pub import prompts as PR  # noqa: E402
from plaza_backend.consensus_pub.boundary import canon, digest, event_from_snapshot, publicize_p_output, system_event  # noqa: E402
from plaza_backend.consensus_pub.roles import (LLMGenerator, LLMPersona, LLMRoleAdapter, check_role_input,  # noqa: E402
                                               validate_g_llm_output, validate_p_llm_output)

OUT = R.OUT / "v2_7"
PROTO = OUT / "protocol"
RG_RUN_ID = "s2v26-P2-20261208a"
RG_RUN = M26.OUT / "pilot_real" / RG_RUN_ID
PLAN = list(M26.BASE_PLAN)
EXPECTED_SHARED = {"s1_initial_partial": 3, "s2_shared_row": 2, "s3_role_split": 2, "s4_same_bench_overlap": 4, "s5_clear_conflict": 2}
COMPATIBLE = ["s1_initial_partial", "s2_shared_row", "s3_role_split", "s4_same_bench_overlap"]
MODEL_CFG = dict(M26.MODEL_CFG)
ACT_CAP = M26.ACT_CAP
MAX_ROUNDS = M26.MAX_ROUNDS
REAL_PHASE = "step2_v27_fh_pilot"
FH_ROLE = "G_full_history"
FH_PROMPT = PR.PROMPTS[FH_ROLE]
FH_PROMPT_VERSION = PR.VERSION
ROLE_CAPS = {"P": 80, FH_ROLE: 40}
FRAME = "fh"
VERSION = "step2-v2.7-fh-dev"
jdump, sha = R.jdump, R.sha
now_iso, rel, _load = M26.now_iso, M26.rel, M26._load


# ====================================================================== 共有初発（RG 実記録から許可欄だけ）
def shared_initial(cid, run_dir=RG_RUN):
    snap = _load(run_dir / "dialogues" / cid / "support" / "support_record.json")
    out, end_seq = [], None
    for e in snap["events"]:
        ev = e.get("event") or {}
        if ev.get("kind") == "note" and ev.get("event_id") == "S-in-end":
            end_seq = e["seq"]
            break
    if end_seq is None:
        raise ValueError(f"{cid}: S-in-end not found")
    for e in snap["events"]:
        ev = e.get("event") or {}
        if e["seq"] < end_seq and ev.get("kind") == "utterance" and e.get("published"):
            out.append({k: copy.deepcopy(ev[k]) for k in ev})
    return out, {"source": rel(run_dir / "dialogues" / cid / "support" / "support_record.json"), "s_in_end_seq": end_seq, "n": len(out),
                 "order": [x["event_id"] for x in out], "fields": sorted({k for x in out for k in x})}


HIST_KEYS = ("event_id", "speaker", "text", "selected", "reaction_choice", "reaction_to")


def shared_as_history(shared):
    return [{k: x[k] for k in HIST_KEYS if k in x} for x in shared]


def rg_private_views(cid):
    fr = _load(RG_RUN / "dialogues" / cid / "user_role_and_evaluator_only" / "full_record.json")
    return fr["private_views"]


def rg_post_initial_texts(cid):
    snap = _load(RG_RUN / "dialogues" / cid / "support" / "support_record.json")
    return [ev["text"] for ev in ((e.get("event") or {}) for e in snap["events"])
            if ev.get("kind") == "utterance" and "-in-" not in ev["event_id"] and ev.get("text")]


# ====================================================================== 上限（役割別の試行の上限を足す）
class RoleCappedBudgetGuard(IO.BudgetGuard):
    """BudgetGuard に役割別の試行上限（caps['max_attempts_by_role']）を足す。上限に達したら送らずに止める。"""

    def reserve(self, model, est_in, out_cap, meta=None):
        role = (meta or {}).get("role")
        caps = self.caps.get("max_attempts_by_role") or {}
        n = self.st.setdefault("attempts_by_role", {})
        if not self.st["stopped"] and role in caps and n.get(role, 0) + 1 > caps[role]:
            self.st["stopped"] = {"reason": "role_attempt_cap", "detail": f"{role}: {n.get(role, 0)} + 1 > {caps[role]}", "at": now_iso(),
                                  "meta": {k: (meta or {}).get(k) for k in ("case_id", "turn", "person", "role")}}
            self._save()
            raise IO.BudgetStop("role_attempt_cap", self.st["stopped"]["detail"])
        rid, w = super().reserve(model, est_in, out_cap, meta)
        n[role] = n.get(role, 0) + 1
        self._save()
        return rid, w


def fh_caps(approval, prices):
    c = M26.pilot_caps(approval, prices)
    c["max_attempts_by_role"] = dict(approval["max_attempts_by_role"])
    return c


# ====================================================================== 役割の送信口
def make_tf(real, ledger, run_id, counter, crash_pred=None):
    def tf(role):
        return M23.LedgerTransport23(R21.CountingTransport(real), ledger, REAL_PHASE, role, run_id, MODEL_CFG, counter=counter, crash_pred=crash_pred)
    return tf


def adapter(role, transport, log, budget, meta):
    if role == "P":
        return LLMRoleAdapter("P", transport, PB.P_PROMPT_DEV, MODEL_CFG, validate_p_llm_output, call_log=log, budget=budget, meta=meta,
                              prompt_version=PB.P_PROMPT_DEV_VERSION, input_tokens_fn=IO.input_token_upper_bound, max_attempts=2)
    if role == FH_ROLE:
        return LLMRoleAdapter(FH_ROLE, transport, FH_PROMPT, MODEL_CFG, validate_g_llm_output, call_log=log, budget=budget, meta=meta,
                              prompt_version=FH_PROMPT_VERSION, input_tokens_fn=IO.input_token_upper_bound, max_attempts=2)
    raise ValueError(role)


# ====================================================================== 対話（初発は保存済みの公開イベントを作り直して入れる）
def run_dialogue_fh(case, p_impl, p_views, gen, meta, shared, adapters=(), act_cap=ACT_CAP, crash_at=None):
    scene_public = R.build_scene_public(case)
    sess = PB.PilotSession(scene_public, None, gen, max_rounds=case["public"]["max_rounds"])
    full = {"p_turns": [], "store_digest_after_event": [], "stopped": None, "not_run": [], "act_map_rule": "act-map-v1",
            "shared_initial_replayed": []}
    order = list(case["public"].get("speaking_order") or case["public"]["persons"])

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
        p_input = {"role": "P", "contract": CP.ROLES_VERSION, "person_id": p, "private": p_views[p], "public": dict(view, phase="round")}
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
                            "event_id": assigned[k] if pub else None,
                            "raw_reaction": a.get("reaction") if isinstance(a, dict) else None,
                            "raw_proposal_id": a.get("proposal_id") if isinstance(a, dict) else None})
        rec = {"person": p, "tag": tag, "round": int(tag[1:]), "p_input": p_input, "p_input_sha256": IO.sha256_text(canon(p_input)), "raw": raw,
               "status": status, "audit": audit, "event_ids": ev_ids, "act_map": act_map, "call": getattr(p_impl[p], "last_call", None)}
        full["p_turns"].append(rec)
        for ev in events:
            handle(ev)
        M23._checkpoint(crash_at, f"after_p_turn:{meta['case_id']}:{tag}:{p}")

    try:
        for d in shared:      # 共有初発: 保存した公開イベントを同じ許可欄の検証で作り直す（P の入力段階は送らない）
            ev = event_from_snapshot(d, sess.ctx)
            entry = handle(ev)
            full["shared_initial_replayed"].append({"event_id": d["event_id"], "published": entry.get("published"),
                                                    "same_as_saved": canon(ev.to_json()) == canon(d)})
        handle(system_event("note", "S-in-end", "input_phase_end"))
        while sess.status == "open":
            set_meta(f"r{sess.round_no + 1}-propose")
            handle(system_event("propose", f"S-r{sess.round_no + 1}-propose"))
            if sess.status != "open":
                break
            r = sess.round_no
            for p in order:
                p_turn(p, f"r{r}")
            handle(system_event("close_round", f"S-r{r}-close"))
    except IO.BudgetStop as e:
        full["stopped"] = {"reason": e.reason, "detail": e.detail, "round": sess.round_no, "p_turns_done": len(full["p_turns"])}
        full["not_run"].append({"kind": "dialogue_remainder", "case_id": case["case_id"], "rounds_done": len(sess.rounds),
                                "note": "stopped by the budget guard before sending; the remainder is recorded as not_run"})
    return sess, full


def fh_output_untouched(sess):
    """FH の出力（role_io）と提示した案の配置が、検証での並べ替え・yaw の 0〜360 化を除いて同じであること（RG 固有の処理を掛けていない）。"""
    rows = []
    for io, prop in zip([x for x in sess.role_io if x["role"] == FH_ROLE], sess.proposals):
        raw = (io.get("output") or {}).get("layout")
        lay = prop.get("layout")
        if raw is None or lay is None:
            rows.append({"proposal_id": prop["proposal_id"], "status": prop["status"], "compared": False})
            continue
        r = {o["id"]: (float(o["x"]), float(o["z"]), float(o["yaw_deg"]) % 360.0) for o in raw}
        l_ = {o["id"]: (o["x"], o["z"], o["yaw_deg"]) for o in lay}
        rows.append({"proposal_id": prop["proposal_id"], "status": prop["status"], "compared": True,
                     "equal": set(r) == set(l_) and all(abs(r[i][k] - l_[i][k]) < 1e-12 for i in r for k in range(3))})
    return rows


def run_fh_dialogue(base, case, budget, tf, crash_at=None):
    name = case["case_id"]
    d = base / "dialogues" / name
    persons = list(case["public"]["persons"])
    log = IO.CallLog(d / "support" / "calls.jsonl", d / "user_role_and_evaluator_only" / "calls.jsonl")
    meta = {"run_id": base.name, "stage": "fh_dev_pilot", "case_id": name, "condition": "FH", "repeat": 1, "variant": "main"}
    views, vinfo = {}, {}
    rg_views = rg_private_views(name)
    for p in persons:
        views[p], vinfo[p] = M26.p_private(case, p, d / "user_role_and_evaluator_only")
        if canon(views[p]) != canon(rg_views[p]):      # 送る前に止める（P の私的本文が RG と違えば比較の前提が崩れる）
            raise RuntimeError(f"{name}/{p}: private view differs from the saved RG view; nothing sent")
    shared, sinfo = shared_initial(name)
    if len(shared) != EXPECTED_SHARED[name]:
        raise RuntimeError(f"{name}: shared initial count {len(shared)} != {EXPECTED_SHARED[name]}; nothing sent")
    adapters, p_impl, tr = [], {}, {}
    for p in persons:
        t = tf("P")
        ad = adapter("P", t, log, budget, meta)
        p_impl[p], tr[f"P:{p}"] = LLMPersona(p, ad), t
        adapters.append(ad)
    tg = tf(FH_ROLE)
    ag = adapter(FH_ROLE, tg, log, budget, meta)
    adapters.append(ag)
    tr[FH_ROLE] = tg
    gen = LLMGenerator(ag)
    t0 = time.time()
    sess, full = run_dialogue_fh(case, p_impl, views, gen, meta, shared, adapters, crash_at=crash_at)
    el = round(time.time() - t0, 2)
    rt = R21.support_files(sess, d / "support")
    snap = sess.snapshot()
    jdump(M26.e_scores(case, snap), d / "evaluator_only" / "e_scores.json")
    jdump(M26.compatibility(case), d / "evaluator_only" / "compatibility.json")
    term = PB.termination_from_snapshot(snap)
    jdump(term, d / "evaluator_only" / "termination_recomputed.json")
    g_inputs = [io["input"] for io in sess.role_io if io["role"] == FH_ROLE]
    first_hist = g_inputs[0]["public_history"] if g_inputs else None
    sh_check = {"shared_info": sinfo, "replayed": full["shared_initial_replayed"],
                "first_fh_input_history_equals_shared": first_hist == shared_as_history(shared) if first_hist is not None else None,
                "first_fh_input_history_len": len(first_hist) if first_hist is not None else None}
    jdump(sh_check, d / "support" / "shared_initial_check.json")
    jdump({"case_id": name, "private_views": views, "private_view_info": vinfo, "private_views_equal_rg": True, "p_turns": full["p_turns"],
           "stopped": full["stopped"], "not_run": full["not_run"], "act_map_rule": full["act_map_rule"],
           "store_digest_after_event": full["store_digest_after_event"], "elapsed_sec": el}, d / "user_role_and_evaluator_only" / "full_record.json")
    end = sess.end or {}
    consistent = ((end.get("end_status") == "agreed") == term["agreed"]) and (not term["agreed"] or end.get("proposal_id") == term["agreed_proposal_id"])
    summ = {"dialogue": name, "case_id": name, "condition": "FH", "persons": persons, "end": end.get("end_status"),
            "end_proposal_id": end.get("proposal_id"), "end_cause": M22.end_cause(sess), "rounds": sess.round_no,
            "proposal_statuses": [p["status"] for p in sess.proposals],
            "pilot_rule_by_round": [r.get("pilot_rule") for r in sess.rounds],
            "old_rule_by_round": [{"session_status": (r.get("old_rule") or {}).get("session_status"),
                                   "end_status": ((r.get("old_rule") or {}).get("end") or {}).get("end_status"),
                                   "reactions": r.get("reactions"),
                                   "sources": {p: s["source"] for p, s in (r.get("reaction_sources") or {}).items()}} for r in sess.rounds],
            "termination_recomputed": {"agreed": term["agreed"], "agreed_round": term["agreed_round"], "agreed_proposal_id": term["agreed_proposal_id"]},
            "runner_end_equals_recomputed": consistent,
            "i_calls": sum(1 for io in sess.role_io if io["role"] == "I"),
            "interpretation_outcomes": sorted({(e.get("interpretation") or {}).get("outcome") for e in sess.events if "interpretation" in e}),
            "fh_output_untouched": fh_output_untouched(sess),
            "shared_initial_ok": bool(sh_check["first_fh_input_history_equals_shared"]),
            "p_turn_status": {s: sum(1 for t in full["p_turns"] if t["status"] == s) for s in ("acts", "no_utterance", "technical_failure")},
            "over_cap_acts": sum(len(t["audit"]["over_cap"]) for t in full["p_turns"]),
            "calls_logged": dict(log.n), "sent": {k: len(t.sent) for k, t in tr.items()},
            "disk_round_trip_equal": rt["disk_round_trip_equal"], "stopped": full["stopped"], "not_run": full["not_run"], "elapsed_sec": el}
    jdump(summ, d / "evaluator_only" / "dialogue_summary.json")      # 最後に書く（存在＝対話の完了）
    return sess, full, summ, d


def reflect_uncertain(budget, ledger, run_id, journal):
    done = []
    for u in budget.unreflected_uncertain():
        aid = u.get("attempt_id") or u["reservation_id"]
        with ledger.locked():
            exist = [r for r in ledger.records() if r.get("run_id") == run_id and r.get("attempt_id") == aid]
            if exist:
                how = "row_already_present"
            else:
                m = u.get("meta") or {}
                ledger.append({"ts": IO.now_iso(), "call_id": aid, "attempt_id": aid, "ledger_row_rule": M23.LEDGER_ROW_RULE["version"],
                               "run_id": run_id, "phase": REAL_PHASE, "role": m.get("role"), "model": u["model"],
                               "status": "uncertain_interrupted", "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0,
                               "cost_reserved_usd": u["reserved_usd"], "output_tokens_reserved": u["reserved_output_tokens"],
                               "request_sha256": m.get("request_sha256"), "stage": m.get("stage"), "case_id": m.get("case_id"),
                               "billing_unknown": True, "note": "send interrupted in flight; send / billing unknown; held once; not resent"})
                how = "row_appended"
        budget.mark_uncertain_reflected(aid, how)
        journal.append("BUDGET", "uncertain_attempt_reflected", attempt_id=aid, how=how)
        done.append({"attempt_id": aid, "how": how})
    return done


def fh_core(base, budget, tf, cases, plan, resume=False, crash_at=None, ledger=None, run_id=None):
    journal = M22.Journal(base / "journal.jsonl")
    if journal.path.exists() and not resume:
        raise SystemExit(f"{journal.path} exists; resume the same run instead (caps and ledger start cannot change)")
    n_res = 1 + sum(1 for e in journal.events() if e["unit"] == "RUN" and e["event"] == "resumed") if resume else 0
    tag = f"_resume{n_res}" if resume else "_first"
    res = {"tag": tag, "plan": list(plan), "dialogues": [], "interrupted": [], "not_run": [], "process": "resume" if resume else "first",
           "uncertain_attempts_held_now": [], "recovered_attempts_now": [], "ledger_reflection_now": []}
    run_id = run_id or base.name
    if resume:
        journal.append("RUN", "resumed", n=n_res, resume_rule=M23.RESUME_RULE["version"])
        rec = budget.reconcile_open_on_resume(M23.ledger_lookup(ledger, run_id))
        for u in rec["uncertain_new"]:
            journal.append("BUDGET", "uncertain_attempt_held", attempt_id=u["attempt_id"], reserved_usd=u["reserved_usd"], meta=u["meta"])
        res["uncertain_attempts_held_now"] = rec["uncertain_new"]
        res["recovered_attempts_now"] = rec["recovered_actual"] + rec["recovered_held"]
        res["ledger_reflection_now"] = reflect_uncertain(budget, ledger, run_id, journal) if ledger is not None else []
    else:
        journal.append("RUN", "started", termination=PB.TERM_VERSION, rerun="none (no whole-dialogue rerun)",
                       resume_rule=M23.RESUME_RULE["version"], attempt_rule=M23.ATTEMPT_RULE["version"], condition="FH")
    for cid in plan:
        summ = M26._pilot_unit(base, journal, f"D:{cid}", cid, lambda cid=cid: run_fh_dialogue(base, cases[cid], budget, tf, crash_at),
                               budget, res, resume)
        if summ is None:
            continue
        res["dialogues"].append(summ)
        res["not_run"] += [dict(x, dialogue=cid) for x in summ["not_run"]]
    res["payload_audit"] = payload_audit_fh(base, cases)
    res["budget"] = budget.summary()
    res["attempts_by_role"] = dict(budget.st.get("attempts_by_role") or {})
    res["journal_events"] = len(journal.events())
    jdump(res, base / f"stage_results{tag}.json")
    return res


# ====================================================================== 送信本文の監査
def payload_audit_fh(base, cases):
    from plaza_backend.consensus_pub.boundary import PRIVATE_KEY_DENYLIST, _walk_keys
    E_KEYS = set(M26.P25.E_ONLY_MARKERS) | {"witness", "e_scores", "conds", "ideal_pairs", "per_person"}
    rows = []
    for d in sorted((base / "dialogues").glob("*")):
        cid = d.name
        case = cases.get(cid)
        if case is None:
            continue
        sup = R21._jsonl(d / "support" / "calls.jsonl")
        pe = R21._jsonl(d / "user_role_and_evaluator_only" / "calls.jsonl")
        persons = list(case["public"]["persons"])
        descs = {p: PB.conditions_desc(case["private"][p]["conds"]) for p in persons}
        rg_views = rg_private_views(cid)
        ideal_txt = {p: canon(v["ideal_from_image"]["objects"]) for p, v in rg_views.items()}
        rg_texts = rg_post_initial_texts(cid)
        notes = set()
        for r in pe:
            try:
                o = json.loads(r.get("response_text") or "")
            except (TypeError, ValueError):
                o = None
            n = o.get("private_note") if isinstance(o, dict) else None
            if isinstance(n, str) and len(n.strip()) >= 8:
                notes.add(n.strip())
        row = {"dialogue": cid,
               "FH": {"audited": 0, "missing_body": 0, "private_keys": 0, "state_or_e_keys": 0, "p_private_note": 0, "p_condition_desc": 0,
                      "ideal_view_text": 0, "rg_post_initial_text": 0, "prompt_not_general_fh": 0},
               "P": {"audited": 0, "missing_body": 0, "other_condition_desc": 0, "other_ideal_view": 0, "e_or_state_keys": 0,
                     "rg_post_initial_text": 0, "own_view_differs_from_rg": 0}}
        for r in sup:
            if r.get("status") not in ("received", "transport_error", "exception"):
                continue
            if not r.get("request"):
                row["FH"]["missing_body"] += 1
                continue
            row["FH"]["audited"] += 1
            txt = canon(r["request"])
            if r["request"]["messages"][0]["content"] != FH_PROMPT:
                row["FH"]["prompt_not_general_fh"] += 1
            inp = json.loads(r["request"]["messages"][1]["content"])
            keys = [k for _, k in _walk_keys(inp)]
            row["FH"]["private_keys"] += sum(1 for k in keys if k in PRIVATE_KEY_DENYLIST)
            row["FH"]["state_or_e_keys"] += sum(1 for k in keys if k in R21.STATE_DERIVED_KEYS or k in E_KEYS)
            row["FH"]["p_private_note"] += sum(txt.count(n) for n in notes)
            row["FH"]["p_condition_desc"] += sum(1 for v in descs.values() if v in txt)
            row["FH"]["ideal_view_text"] += sum(1 for v in ideal_txt.values() if v in txt) + txt.count("ideal_from_image") + txt.count("tmp_id")
            row["FH"]["rg_post_initial_text"] += sum(1 for t in rg_texts if t in txt)
        for r in pe:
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
            row["P"]["e_or_state_keys"] += sum(1 for k in keys if k in R21.STATE_DERIVED_KEYS or k in E_KEYS)
            row["P"]["rg_post_initial_text"] += sum(1 for t in rg_texts if t in txt)
            row["P"]["own_view_differs_from_rg"] += int(canon(inp["private"]) != canon(rg_views[me]))
        rows.append(row)
    tot = {"FH": {}, "P": {}}
    for role in ("FH", "P"):
        for k in rows[0][role] if rows else []:
            tot[role][k] = sum(r[role][k] for r in rows)
    tot["pass"] = bool(rows) and all(v == 0 for role in ("FH", "P") for k, v in tot[role].items() if k != "audited")
    return {"rule": "FH bodies: general G_full_history prompt; no private key names, state/E keys, P private notes, P condition text, ideal-view "
                    "text, RG post-initial utterance text. P bodies: own view equal to the saved RG view; no other persons' condition text / "
                    "ideal view, E/state keys, RG post-initial utterance text. detections / audited bodies, and missing bodies, per role",
            "rows": rows, "totals": tot}


# ====================================================================== 実送信の入口（偽 HTTP でも同じ）
def run_real(base, approval_path, run_id, design_sha256, ledger, http_fn=None, headers_fn=None, resume=False, crash_at=None, crash_pred=None,
             cases=None, plan=None):
    real = IO.ApprovalGatedChatTransport(approval_path, run_id, design_sha256, http_fn=http_fn, headers_fn=headers_fn)
    ap = real.approval
    if ap["model"] != MODEL_CFG["model"] or ap.get("frame") != FRAME or canon(ap.get("max_attempts_by_role")) != canon(ROLE_CAPS):
        raise IO.NotApproved(f"approval model/frame/role caps mismatch: {ap.get('model')}/{ap.get('frame')}/{ap.get('max_attempts_by_role')}")
    if base.exists() and not resume:
        raise SystemExit(f"{base} exists; use --resume to continue the same run (caps and ledger start cannot change)")
    base.mkdir(parents=True, exist_ok=True)
    caps = fh_caps(ap, ledger.cfg["pricing_per_1m"])
    budget = RoleCappedBudgetGuard(base / "budget" / "budget_state.json", caps, ledger_totals_fn=ledger.totals)
    env = {"command": " ".join(sys.argv), "approval_file": rel(approval_path), "approval_sha256": sha(Path(approval_path)), "run_id": run_id,
           "frame": FRAME, "design_sha256": design_sha256, "model_cfg": MODEL_CFG, "act_cap": ACT_CAP, "max_rounds": MAX_ROUNDS,
           "transport": real.name, "ledger_phase": REAL_PHASE, "resume": resume, "ledger_at_start_of_process": ledger.totals()["cost_usd"],
           "at": now_iso(), "frozen_state": M26.frozen_state(), "PLAZA_API_DISABLED": os.environ.get("PLAZA_API_DISABLED"),
           "rg_source_run": RG_RUN_ID, "i_calls_planned": 0, "initial_utterance_sends_planned": 0}
    jdump(env, base / f"env{time.strftime('_resume_%Y%m%d_%H%M%S') if resume else ''}.json")
    tf = make_tf(real, ledger, run_id, {"rows": 0}, crash_pred=crash_pred)
    cases = cases or M26.all_cases()
    plan = list(plan or PLAN)
    t0 = time.time()
    res = fh_core(base, budget, tf, cases, plan, resume=resume, crash_at=crash_at, ledger=ledger, run_id=run_id)
    res.update(run_id=run_id, frame=FRAME, transport=real.name, elapsed_sec=round(time.time() - t0, 1),
               ledger_records_for_run=sum(1 for r in ledger.records() if r.get("run_id") == run_id),
               note="dev comparison: FH added to the saved RG of v2.6 (same five dev scenes, one dialogue each, not simultaneous). "
                    "Not stage B, not a method-superiority claim, not user-role fidelity, not effectiveness for people")
    res["attempt_reconciliation"] = M23.attempt_reconciliation(base, base / "budget" / "budget_state.json", ledger=ledger, run_id=run_id,
                                                               stage_results=res)
    jdump(res, base / f"results{res['tag']}.json")
    return res


# ====================================================================== 偽の応答（無料確認だけ）
def make_fake_http_fh(cases, p_over=None, g_over=None, completion_tokens=40, crash_on_send=None):
    """P と FH の偽 HTTP。P は私的条件を満たせば受容、そうでなければ変更要求（既定）。FH は見本配置（両立可能な場面）か初期配置（既定）。
    p_over: {(case_id, person, round): acts か 関数(cur)->acts}、g_over: {(case_id, round): 出力 dict}。"""
    idx = {M26._case_key(R.build_scene_public(c)): cid for cid, c in cases.items()}
    st = {"n": 0, "by_role": {}}

    def http(url, headers, payload, timeout):
        st["n"] += 1
        if crash_on_send and st["n"] == crash_on_send:
            raise M23.SimulatedCrash(f"in flight at send {st['n']}")
        system, content = payload["messages"][0]["content"], payload["messages"][1]["content"]
        role = "P" if system == PB.P_PROMPT_DEV else FH_ROLE if system == FH_PROMPT else "?"
        st["by_role"][role] = st["by_role"].get(role, 0) + 1
        inp = json.loads(content)
        if role == "P":
            pub = inp["public"]
            cid = idx[M26._case_key(pub["scene_public"])]
            case, p = cases[cid], inp["person_id"]
            cur = pub.get("current_proposal") or {}
            ov = (p_over or {}).get((cid, p, pub["round"]))
            if ov is not None:
                acts = ov(cur) if callable(ov) else ov
            else:
                lay = cur.get("layout")
                ok = bool(lay) and PB.e_conditions(case["private"][p]["conds"], lay, M26.T12, M26.POINTS)["verdict"] == "satisfied"
                acts = [{"text": "（偽）これなら受け入れます" if ok else "（偽）まだ条件に合いません", "selected": None,
                         "reaction": "accept" if ok else "request_change", "proposal_id": cur.get("proposal_id")}]
            text = json.dumps({"acts": acts, "private_note": f"（偽の本人役メモ）{p}-{cid}-r{pub['round']}"}, ensure_ascii=False)
        elif role == FH_ROLE:
            cid = idx[M26._case_key(inp["scene_public"])]
            case = cases[cid]
            ov = (g_over or {}).get((cid, inp["round"]))
            if ov is not None:
                out = ov
            else:
                lay = case.get("witness") or inp["scene_public"]["initial_layout"]
                out = {"status": "proposed", "layout": [{"id": o["id"], "x": o["x"], "z": o["z"], "yaw_deg": o["yaw_deg"]} for o in lay], "reason": None}
            text = json.dumps(out, ensure_ascii=False)
        else:
            raise RuntimeError("unknown system prompt")
        return {"id": f"fakehttp-{st['n']}", "model": payload["model"], "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": IO.estimate_input_tokens(payload), "completion_tokens": completion_tokens}}
    return http, st


def _fake_approval(d, run_prefix, design="d" * 64, usd=4.5, role_caps=None, attempts=120, out_tokens=120000):
    a = {"approved_usd": usd, "approved_by": "free check (not an approval)", "approved_at": now_iso(), "quote": "free check",
         "run_id_prefix": run_prefix, "design_sha256": design, "ledger_at_approval_usd": 0.0, "absolute_ledger_cap_usd": usd,
         "max_attempts": attempts, "max_attempts_by_role": role_caps or dict(ROLE_CAPS), "max_output_tokens_total": out_tokens,
         "model": MODEL_CFG["model"], "frame": FRAME}
    p = d / "approval_fake_fh.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")
    return p


def rehearsal(d, name, plan, p_over=None, g_over=None, procs=1, crash_at=None, crash_on_send=None, approval_kw=None, run_kw=None):
    cases = M26.all_cases()
    base = d / name
    for old_dir in (base, d / f"{name}_approval"):
        if old_dir.exists():
            shutil.rmtree(old_dir)
    run_id = f"fake-{name}"
    ap = _fake_approval(d / f"{name}_approval", "fake-", **(approval_kw or {}))
    ledger = M26._fake_ledger(d / f"{name}_approval")
    old = os.environ.get("PLAZA_STEP2_REAL_API")
    os.environ["PLAZA_STEP2_REAL_API"] = run_id
    out = {"processes": []}
    try:
        for k in range(procs):
            http, st = make_fake_http_fh(cases, p_over, g_over, crash_on_send=crash_on_send if k == 0 else None)
            try:
                res = run_real(base, ap, run_id, "d" * 64, ledger, http_fn=http, headers_fn=lambda: {"Content-Type": "application/json"},
                               resume=k > 0, crash_at=crash_at if k == 0 else None, cases=cases, plan=plan, **(run_kw or {}))
                out["processes"].append({"k": k, "completed": True, "sent": st["n"], "by_role": st["by_role"]})
                out["result"] = res
            except M23.SimulatedCrash as e:
                out["processes"].append({"k": k, "completed": False, "crash": str(e), "sent": st["n"], "by_role": st["by_role"]})
    finally:
        if old is None:
            os.environ.pop("PLAZA_STEP2_REAL_API", None)
        else:
            os.environ["PLAZA_STEP2_REAL_API"] = old
    out["base"] = base
    out["ledger"] = ledger
    return out


# ====================================================================== 公開希望の共通採点
def units_for(cid, method):
    """この対話で採点する単位（共有初発＋方式の対話）。FH の書き出しは実行後に別ファイル（同じ規則）。"""
    if method == "RG":
        return W.SHARED[cid] + W.RG_DIALOGUE[cid]
    try:
        import spatial_step2_pub27_wishes_fh as WF
    except ImportError:
        return None
    return W.SHARED[cid] + WF.FH_DIALOGUE[cid]


def score_snapshot(cid, snap, method):
    units = units_for(cid, method)
    if units is None:
        return None
    utts = [ev["event_id"] for ev in ((e.get("event") or {}) for e in snap["events"]) if ev.get("kind") == "utterance"]
    probs = PW.check_units(units, set(utts), {o["id"] for o in snap["scene_public"]["initial_layout"]}, {"T1", "T2", "plaza_center"})
    origin = {u: ("shared_initial" if "-in-" in u else "method_dialogue") for u in utts}
    sc = PW.score_dialogue(units, snap["events"], snap["proposals"], snap["scene_public"]["initial_layout"], M26.T12, M26.POINTS, origin)
    sc.update(case_id=cid, method=method, annotation_problems=probs, n_units=len(units),
              n_shared_units=len(W.SHARED[cid]), n_method_units=len(units) - len(W.SHARED[cid]))
    return sc


def cmd_score(a):
    out = OUT / "wish_scoring"
    out.mkdir(parents=True, exist_ok=True)
    res = {"saved_at": now_iso(), "rules": PW.VERSION, "annotation": PW.ANNOT_VERSION, "researcher_criteria": PW.RESEARCHER_CRITERIA,
           "rg_run": RG_RUN_ID, "fh_run": getattr(a, "run_id", None), "dialogues": {}}
    for cid in PLAN:
        snap = _load(RG_RUN / "dialogues" / cid / "support" / "support_record.json")
        sc = score_snapshot(cid, snap, "RG")
        jdump(sc, out / f"RG_{cid}.json")
        res["dialogues"][f"RG:{cid}"] = {"problems": sc["annotation_problems"], "per_proposal": sc["per_proposal"]}
        if getattr(a, "run_id", None):
            p = OUT / "fh_real" / a.run_id / "dialogues" / cid / "support" / "support_record.json"
            if p.exists():
                sf = score_snapshot(cid, _load(p), "FH")
                if sf is not None:
                    jdump(sf, out / f"FH_{cid}.json")
                    res["dialogues"][f"FH:{cid}"] = {"problems": sf["annotation_problems"], "per_proposal": sf["per_proposal"]}
    jdump(res, out / "summary.json")
    print(json.dumps({k: v["problems"] for k, v in res["dialogues"].items()}, ensure_ascii=False))


# ====================================================================== checks（実送信前の無料確認）
def _acts(*items):
    return [{"text": t, "selected": None, "reaction": r, "proposal_id": pid} for (t, r, pid) in items]


def _summ(r, cid):
    return next(s for s in r["result"]["dialogues"] if s["case_id"] == cid)


def cmd_checks(_a=None):
    d = OUT / "checks"
    d.mkdir(parents=True, exist_ok=True)
    rows = {}
    cases = M26.all_cases()
    # C1 共有初発
    c1 = {}
    for cid in PLAN:
        sh, info = shared_initial(cid)
        ctx_ok = True
        try:
            sp = R.build_scene_public(cases[cid])
            sess = PB.PilotSession(sp, None, None)
            for x in sh:
                ev = event_from_snapshot(x, sess.ctx)
                if canon(ev.to_json()) != canon(x):
                    ctx_ok = False
        except ValueError:
            ctx_ok = False
        c1[cid] = dict(info, expected=EXPECTED_SHARED[cid], ok=len(sh) == EXPECTED_SHARED[cid] and ctx_ok, refilter_equal=ctx_ok,
                       history=shared_as_history(sh))
    rows["C1_shared_initial"] = {"pass": all(v["ok"] for v in c1.values()), "total": sum(v["n"] for v in c1.values()), "per_scene": c1}
    # C2 全5場面の通し（偽 P・偽 FH）: FH 初案の送信直前の本文と共有初発、P の本文、監査、終了の再計算、FH 出力の非加工
    rb = rehearsal(d, "c2_all", PLAN)
    res = rb["result"]
    c2 = {}
    for cid in PLAN:
        dd = rb["base"] / "dialogues" / cid
        sup = R21._jsonl(dd / "support" / "calls.jsonl")
        first = next(r for r in sup if r.get("role") == FH_ROLE and r.get("request"))
        body = json.loads(first["request"]["messages"][1]["content"])
        hist = body["public_history"]
        pe = [r for r in R21._jsonl(dd / "user_role_and_evaluator_only" / "calls.jsonl") if r.get("role") == "P" and r.get("request")]
        p_phases = sorted({json.loads(r["request"]["messages"][1]["content"])["public"]["phase"] for r in pe})
        s = _summ(rb, cid)
        c2[cid] = {"first_fh_body_history_equals_shared": hist == c1[cid]["history"], "first_fh_body_proposals": body["proposals"],
                   "fh_prompt_is_general": first["request"]["messages"][0]["content"] == FH_PROMPT,
                   "p_bodies": len(pe), "p_phases": p_phases, "p_prompt_sha_equals_rg": None,
                   "runner_end_equals_recomputed": s["runner_end_equals_recomputed"], "end": s["end"], "end_proposal_id": s["end_proposal_id"],
                   "i_calls": s["i_calls"], "fh_output_untouched": all(x.get("equal", True) for x in s["fh_output_untouched"])}
        rg_calls = R21._jsonl(RG_RUN / "dialogues" / cid / "user_role_and_evaluator_only" / "calls.jsonl")
        rg_sha = {r.get("prompt_sha256") for r in rg_calls if r.get("role") == "P" and r.get("prompt_sha256")}
        fh_sha = {r.get("prompt_sha256") for r in pe if r.get("prompt_sha256")}
        c2[cid]["p_prompt_sha_equals_rg"] = bool(rg_sha) and fh_sha == rg_sha
    rows["C2_inputs_end_to_end"] = {
        "pass": all(v["first_fh_body_history_equals_shared"] and v["fh_prompt_is_general"] and v["p_prompt_sha_equals_rg"] and v["p_phases"] == ["round"]
                    and v["runner_end_equals_recomputed"] and v["i_calls"] == 0 and v["fh_output_untouched"] for v in c2.values())
        and res["payload_audit"]["totals"]["pass"] and res["attempt_reconciliation"]["checks"]["all"],
        "per_scene": c2, "payload_audit": res["payload_audit"]["totals"], "attempt_reconciliation": res["attempt_reconciliation"]["checks"],
        "sent_by_role": rb["processes"][0]["by_role"], "attempts_by_role": res["attempts_by_role"]}
    # C3 終了: 最新有効案への全員明示受容／旧案への反応・無回答／案なし（FH の辞退・検証失敗）／上限
    cid = "s2_shared_row"
    acc = lambda cur: _acts(("（偽）受け入れます", "accept", cur.get("proposal_id")))  # noqa: E731
    chg = lambda cur: _acts(("（偽）変えてほしい", "request_change", cur.get("proposal_id")))  # noqa: E731
    sc = {}
    r = rehearsal(d, "c3_first_agree", [cid], p_over={(cid, "A", 1): acc, (cid, "B", 1): acc})
    s = _summ(r, cid)
    sc["T1_first_proposal_all_accept"] = {"end": s["end"], "pid": s["end_proposal_id"], "ok": (s["end"], s["end_proposal_id"]) == ("agreed", "P001")}
    stale = lambda cur: _acts(("（偽）前の案がよかった", "accept", "P001"))  # noqa: E731
    r = rehearsal(d, "c3_stale_noresp", [cid], p_over={(cid, "A", 1): chg, (cid, "B", 1): acc, (cid, "A", 2): stale, (cid, "B", 2): acc,
                                                       (cid, "A", 3): [], (cid, "B", 3): acc, (cid, "A", 4): chg, (cid, "B", 4): acc})
    s = _summ(r, cid)
    sc["T2_stale_and_no_response_not_counted"] = {"end": s["end"], "pid": s["end_proposal_id"], "rounds": s["rounds"],
                                                  "ok": s["end"] == "round_limit" and s["rounds"] == 4 and s["runner_end_equals_recomputed"]}
    decl = {"status": "no_agreement", "layout": None, "reason": "（偽）両立しないと判断しました"}
    bad = {"status": "proposed", "layout": [{"id": "bench#1", "x": 3.0, "z": 2.0, "yaw_deg": 0}, {"id": "bench#2", "x": 3.0, "z": 2.0, "yaw_deg": 0},
                                            {"id": "bench#3", "x": 17.0, "z": 2.0, "yaw_deg": 0}], "reason": None}
    unk = {"status": "proposed", "layout": [{"id": "bench#9", "x": 3.0, "z": 2.0, "yaw_deg": 0}], "reason": None}
    r = rehearsal(d, "c3_no_layout", [cid], g_over={(cid, 1): decl, (cid, 2): bad, (cid, 3): unk},
                  p_over={(cid, "A", 1): acc, (cid, "B", 1): acc, (cid, "A", 2): acc, (cid, "B", 2): acc, (cid, "A", 3): acc, (cid, "B", 3): acc,
                          (cid, "A", 4): acc, (cid, "B", 4): acc})
    s = _summ(r, cid)
    snap = _load(r["base"] / "dialogues" / cid / "support" / "support_record.json")
    pe = [json.loads(x["request"]["messages"][1]["content"]) for x in R21._jsonl(r["base"] / "dialogues" / cid / "user_role_and_evaluator_only" / "calls.jsonl")
          if x.get("role") == "P" and x.get("request")]
    notices = [((p["public"].get("current_proposal") or {}).get("notice")) for p in pe]
    sc["T3_no_layout_then_agree"] = {"statuses": s["proposal_statuses"], "end": s["end"], "pid": s["end_proposal_id"],
                                     "notices_seen_by_P": notices[:6],
                                     "rejected_accepts": sum(1 for e in snap["events"] for x in e.get("results", []) if x.get("code") == "nothing_to_accept"),
                                     "ok": s["proposal_statuses"][:3] == ["declined_by_generator", "geometry_violation", "invalid_output"]
                                     and (s["end"], s["end_proposal_id"]) == ("agreed", "P004") and all(n for n in notices[:6])}
    r = rehearsal(d, "c3_limit", ["s5_clear_conflict"])
    s = _summ(r, "s5_clear_conflict")
    sc["T4_round_limit"] = {"end": s["end"], "rounds": s["rounds"], "ok": s["end"] == "round_limit" and s["rounds"] == MAX_ROUNDS}
    rows["C3_termination"] = {"pass": all(v["ok"] for v in sc.values()), "scenarios": sc}
    # C4 再開: 送信中の中断 → 同じ承認・run ID で再開。重複送信なし・不確定の留保は1回・照合
    r = rehearsal(d, "c4_resume", ["s1_initial_partial", "s2_shared_row"], procs=2, crash_on_send=4)
    res4 = r["result"]
    ids = [x.get("attempt_id") for x in r["ledger"].records()]
    rows["C4_resume_no_duplicate"] = {
        "pass": (not r["processes"][0]["completed"]) and r["processes"][1]["completed"] and len(ids) == len(set(ids))
        and res4["attempt_reconciliation"]["checks"]["all"] and len(res4["interrupted"]) == 1,
        "processes": r["processes"], "interrupted": res4["interrupted"], "not_run": res4["not_run"],
        "uncertain_held": res4["uncertain_attempts_held_now"], "ledger_rows": len(ids), "unique_attempt_ids": len(set(ids)),
        "attempt_reconciliation": res4["attempt_reconciliation"]["checks"]}
    # C5 上限: 役割別の試行上限（FH 2）と金額の上限で送らずに止め、残りを未実行に残す
    try:
        rehearsal(d, "c5_role_cap", ["s5_clear_conflict"], approval_kw={"role_caps": {"P": 80, FH_ROLE: 2}})
        refused = False
    except IO.NotApproved:
        refused = True
    rows["C5_caps_stop_before_send"] = {"note": "role caps are checked against the approval; a mismatching approval is refused before sending",
                                        "role_cap_mismatch_refused": refused}
    r = rehearsal(d, "c5_usd_cap", PLAN, approval_kw={"usd": 0.05})
    res5 = r["result"]
    rows["C5_caps_stop_before_send"].update(
        usd_cap_stop=res5["budget"].get("stopped"), not_run=res5["not_run"], completed=[s["case_id"] for s in res5["dialogues"]],
        reconciliation=res5["attempt_reconciliation"]["checks"]["all"])
    if (d / "c5_role_guard").exists():
        shutil.rmtree(d / "c5_role_guard")
    g = RoleCappedBudgetGuard(d / "c5_role_guard" / "state.json", dict(M26.pilot_caps({"approved_usd": 4.5, "max_attempts": 120, "max_output_tokens_total": 120000,
                                                                                       "ledger_at_approval_usd": 0, "absolute_ledger_cap_usd": 4.5, "frame": FRAME},
                                                                                      {MODEL_CFG["model"]: {"input": 2.0, "output": 10.0}}),
                                                                       max_attempts_by_role={"P": 1, FH_ROLE: 1}))
    stops = []
    for role in ("P", "P", FH_ROLE, FH_ROLE):
        try:
            g.reserve(MODEL_CFG["model"], 1000, 1000, meta={"role": role})
            stops.append("reserved")
        except IO.BudgetStop as e:
            stops.append(e.reason)
            g.st["stopped"] = None
    rows["C5_caps_stop_before_send"]["role_guard_sequence"] = stops
    rows["C5_caps_stop_before_send"]["pass"] = (rows["C5_caps_stop_before_send"]["role_cap_mismatch_refused"]
                                                and (res5["budget"].get("stopped") or {}).get("reason") == "usd_cap"
                                                and bool(res5["not_run"]) and stops == ["reserved", "role_attempt_cap", "reserved", "role_attempt_cap"]
                                                and res5["attempt_reconciliation"]["checks"]["all"])
    # C6 公開希望の共通採点（FH の実行前に固定）: 書き出しの形と RG の採点
    c6 = {}
    for cid in PLAN:
        snap = _load(RG_RUN / "dialogues" / cid / "support" / "support_record.json")
        sc6 = score_snapshot(cid, snap, "RG")
        c6[cid] = {"problems": sc6["annotation_problems"], "shared_units": sc6["n_shared_units"], "rg_dialogue_units": sc6["n_method_units"],
                   "shared_utterances_annotated": sorted({u["utt"] for u in W.SHARED[cid]}),
                   "per_proposal": [{k: v for k, v in pp.items() if k in ("proposal_id", "shared_initial", "method_dialogue")} for pp in sc6["per_proposal"]]}
        c6[cid]["shared_utterances_match"] = c6[cid]["shared_utterances_annotated"] == sorted(c1[cid]["order"])
    rows["C6_public_wish_scoring_fixed"] = {"pass": all(not v["problems"] and v["shared_utterances_match"] for v in c6.values()),
                                            "rules": PW.VERSION, "criteria": PW.RESEARCHER_CRITERIA, "per_scene": c6}
    # C7 凍結の不変
    rows["C7_frozen_unchanged"] = {"pass": M26.frozen_state()["unchanged"], "state": M26.frozen_state()}
    out = {"saved_at": now_iso(), "version": VERSION, "all_pass": all(v.get("pass") for v in rows.values()), "checks": rows,
           "note": "free checks with fake HTTP and fake ledgers (PLAZA_API_DISABLED=1). Not LLM performance"}
    jdump(out, d / "checks_summary.json")
    print(json.dumps({k: v.get("pass") for k, v in rows.items()}, ensure_ascii=False))
    return out


# ====================================================================== 版の固定・見積り・承認・実送信
MANIFEST_PATH = PROTO / "fh_design_manifest.json"
DESIGN_FILES = [
    BACK / "analysis" / "spatial_step2_pub27.py", BACK / "analysis" / "spatial_step2_pub27_wishes.py", BACK / "analysis" / "spatial_step2_pub26.py",
    BACK / "plaza_backend" / "consensus_b" / "public_wish_b.py", BACK / "plaza_backend" / "consensus_b" / "pilot_b.py",
    BACK / "plaza_backend" / "consensus_b" / "__init__.py", BACK / "plaza_backend" / "consensus_b" / "prompts_i.py",
    BACK / "plaza_backend" / "consensus_b" / "stageb_rules.py", BACK / "plaza_backend" / "consensus_b" / "edits_b.py",
] + sorted((BACK / "plaza_backend" / "consensus_pub").glob("*.py"))


def design_manifest():
    files = {rel(p): sha(p) for p in DESIGN_FILES}
    for cid in PLAN:
        p = RG_RUN / "dialogues" / cid / "support" / "support_record.json"
        files[rel(p)] = sha(p)
    files[rel(M26.SCENES_PATH)] = sha(M26.SCENES_PATH)
    return {"version": VERSION, "files": files, "model_cfg": MODEL_CFG, "act_cap": ACT_CAP, "max_rounds": MAX_ROUNDS, "role_caps": ROLE_CAPS,
            "fh_prompt_version": FH_PROMPT_VERSION, "fh_prompt_sha256": IO.sha256_text(FH_PROMPT),
            "p_prompt_version": PB.P_PROMPT_DEV_VERSION, "p_prompt_sha256": IO.sha256_text(PB.P_PROMPT_DEV),
            "termination": PB.TERM_VERSION, "public_wish_rules": PW.VERSION, "annotation": PW.ANNOT_VERSION,
            "researcher_criteria": PW.RESEARCHER_CRITERIA, "rg_source_run": RG_RUN_ID, "plan": PLAN, "compatible_denominator": COMPATIBLE}


def current_design_sha256():
    return IO.sha256_text(canon(design_manifest()))


def estimate():
    """計画値（§7.4.4）と、無料確認の送信本文からの上界の確認。"""
    pr = {"input": 2.0, "output": 10.0}
    plan_in = {"P": 14000, FH_ROLE: 10000}
    worst = sum(ROLE_CAPS[r] * (plan_in[r] * pr["input"] + MODEL_CFG["max_completion_tokens"] * pr["output"]) / 1e6 for r in ROLE_CAPS)
    ub = {"P": 0, FH_ROLE: 0}
    base = OUT / "checks" / "c2_all" / "dialogues"
    for dd in base.glob("*"):
        for f, role in ((dd / "support" / "calls.jsonl", FH_ROLE), (dd / "user_role_and_evaluator_only" / "calls.jsonl", "P")):
            for r in R21._jsonl(f):
                if r.get("role") == role and r.get("reserved_input_tokens"):
                    ub[role] = max(ub[role], int(r["reserved_input_tokens"]))
    return {"prices_per_1m": pr, "planned_input_upper_tokens": plan_in, "max_output_per_attempt": MODEL_CFG["max_completion_tokens"],
            "role_caps": ROLE_CAPS, "max_attempts": sum(ROLE_CAPS.values()), "max_output_tokens_total": sum(ROLE_CAPS.values()) * 1000,
            "worst_all_attempts_usd": round(worst, 4), "stop_usd": 4.50,
            "max_reserved_input_tokens_seen_in_fake_runs": ub,
            "fake_bodies_within_plan": all(ub[r] <= plan_in[r] for r in ub),
            "expected_usd_if_11_rounds": 0.20, "expected_basis": "comparison plan §7.4.4 (RG P actual usage after the first turn, FH from stage A ratio)",
            "rg_shared_initial_cost_usd_already_paid": rg_initial_cost()}


def rg_initial_cost():
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    cfg = load_config()
    led = Ledger(ledger_path(cfg), cfg["api"])
    rows = [r for r in led.records() if r.get("run_id") == RG_RUN_ID and r.get("role") == "P" and str(r.get("turn") or "") == "in"]
    return {"rows": len(rows), "cost_usd": round(sum(r.get("cost_usd") or 0 for r in rows), 6),
            "note": "RG P input-phase calls of v2.6 (shared initial utterances); already paid; shown as a shared cost, not added to this frame"}


def cmd_freeze(_a=None):
    chk = _load(OUT / "checks" / "checks_summary.json")
    if not chk.get("all_pass"):
        raise SystemExit("checks did not all pass; not freezing")
    man = design_manifest()
    PROTO.mkdir(parents=True, exist_ok=True)
    jdump(dict(man, saved_at=now_iso(), design_sha256=current_design_sha256()), MANIFEST_PATH)
    jdump(dict(estimate(), saved_at=now_iso(), design_sha256=current_design_sha256()), PROTO / "fh_estimate.json")
    jdump({"saved_at": now_iso(), "shared": W.SHARED, "shared_remarks": W.SHARED_REMARKS, "rg_dialogue": W.RG_DIALOGUE, "rg_remarks": W.RG_REMARKS,
           "rules": PW.VERSION, "criteria": PW.RESEARCHER_CRITERIA,
           "note": "fixed before the FH run; FH post-initial utterances are written out after the run with the same rules"},
          PROTO / "public_wish_annotations_pre_fh.json")
    print(json.dumps({"design_sha256": current_design_sha256(), "estimate": estimate()}, ensure_ascii=False))


def cmd_approve(a):
    """利用者の承認文（protocol/approval_quote_fh_2026-12-08.txt）を、run ID・設計・台帳の起点に結び付けた承認記録にする。"""
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    q = PROTO / "approval_quote_fh_2026-12-08.txt"
    if not q.exists():
        raise SystemExit("approval quote file not found")
    man = _load(MANIFEST_PATH)
    if man["design_sha256"] != current_design_sha256():
        raise SystemExit("design changed after freeze")
    est = _load(PROTO / "fh_estimate.json")
    cfg = load_config()
    led = Ledger(ledger_path(cfg), cfg["api"])
    pr = cfg["api"]["pricing_per_1m"].get(MODEL_CFG["model"])
    if pr is None or float(pr["input"]) != 2.0 or float(pr["output"]) != 10.0:
        raise SystemExit(f"price mismatch with the comparison plan: {pr}")
    start = round(led.totals()["cost_usd"], 6)
    ap = {"approved_usd": 4.5, "approved_by": "user (message of 2026-12-08 pasted into Claude Code; quote file)", "approved_at": now_iso(),
          "quote": rel(q), "quote_sha256": sha(q), "run_id_prefix": "s2v27-FH-", "run_id": a.run_id, "design_sha256": man["design_sha256"],
          "ledger_at_approval_usd": start, "absolute_ledger_cap_usd": round(start + 4.5, 6), "max_attempts": 120,
          "max_attempts_by_role": dict(ROLE_CAPS), "max_output_tokens_total": 120000, "model": MODEL_CFG["model"], "frame": FRAME,
          "model_cfg": MODEL_CFG, "prices_per_1m": pr, "max_rounds": MAX_ROUNDS, "act_cap": ACT_CAP, "attempts_per_logical_call": 2,
          "whole_dialogue_rerun": "none", "i_calls": 0, "initial_utterance_sends": 0, "rg": f"saved results of {RG_RUN_ID} (not rerun)",
          "not_included": ["FH for the three-person scene", "real LLM for the extension examples", "paid I low/high diagnosis", "stage B"],
          "estimate_ref": rel(PROTO / "fh_estimate.json"), "expected_usd": est["expected_usd_if_11_rounds"], "worst_plan_usd": est["worst_all_attempts_usd"]}
    p = PROTO / f"approval_fh_{a.run_id}.json"
    if p.exists():
        raise SystemExit(f"{p} exists")
    jdump(ap, p)
    print(json.dumps({"approval": rel(p), "ledger_start": start}, ensure_ascii=False))


def cmd_real(a):
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    man = _load(MANIFEST_PATH)
    if man["design_sha256"] != current_design_sha256():
        raise SystemExit("design changed after freeze; refusing")
    cfg = load_config()
    ledger = Ledger(ledger_path(cfg), cfg["api"])
    base = OUT / "fh_real" / a.run_id
    res = run_real(base, Path(a.approval), a.run_id, man["design_sha256"], ledger, resume=a.resume)
    print(json.dumps({"dialogues": [(s["case_id"], s["end"], s["end_proposal_id"], s["rounds"]) for s in res["dialogues"]],
                      "budget": res["budget"], "attempts_by_role": res["attempts_by_role"], "audit": res["payload_audit"]["totals"]["pass"],
                      "reconciliation": res["attempt_reconciliation"]["checks"]["all"], "not_run": res["not_run"]}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--approval")
    ap.add_argument("--run-id")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    {"checks": cmd_checks, "freeze": cmd_freeze, "approve": cmd_approve, "real": cmd_real, "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    main()
