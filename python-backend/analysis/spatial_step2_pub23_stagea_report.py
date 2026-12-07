#!/usr/bin/env python3
"""step2 v2.3 段階A（実API）の保存記録を読み取りだけで集計する（RES-06・09）。

- 送信しない。台帳・保存済みの run・承認記録・human_checks を変更しない（読み取りだけ）。
- 出力: doc/research/spatial_consensus/step2_v2/v2_3/stagea_real_report/<run_id>/
  - aggregate/: 件数・分母・出典だけ（私的な理想・条件の値を含まない。論文・12/8資料の出典）
  - evaluator_only/: 私的条件との照合・対話の連鎖・値つきの読み取り（評価側。支援側へ戻さない）
- 自動値（規則の読み取り器・既存の集計）と、作業者（Claude）が原ログを読んだ照合は別ファイルに分ける。
  人が確認したものではないので human_check は「未照合」のまま。

使い方（python-backend から）:
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pub23_stagea_report.py <run_id>
"""
import copy
import json
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import spatial_step2_pub23 as M  # noqa: E402
import spatial_step2_pub21 as R21  # noqa: E402
from plaza_backend.consensus_pub.boundary import build_public_context, canon, event_from_snapshot  # noqa: E402
from plaza_backend.consensus_pub.roles import RuleInterpreter  # noqa: E402
from plaza_backend.consensus_pub.session_pub import PublicSession, is_published  # noqa: E402

REPORT_VERSION = "stagea-real-report-v1"
ADD_OPS = ("add_wish", "add_hard_limit", "add_accept_cond", "add_op_target")
WITHDRAW_OPS = {"withdraw_hard_limit": ("limit_id", "hard_limits"), "withdraw_wish": ("wish_id", "wishes"),
                "withdraw_accept_cond": ("cond_id", "accept_conds")}
CANARY_ROLES = ("owner_P", "other_P_same_case", "other_P_other_cases", "support_I", "support_G_full_history")


def ld(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def jl(p):
    p = Path(p)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def dump(obj, p):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


# ------------------------------------------------------------------ 値つきの対象（関係の種類・主体・参照・群）と値（帯）
def comp_target(c):
    return canon((c or {}).get("rel") or {})


def comp_value(c):
    out = {}
    for k, b in ((c or {}).get("bands") or {}).items():
        out[k] = {kk: vv for kk, vv in (b or {}).items() if kk not in ("source", "stated_value")}
    return out


def comps_summary(comps):
    return [{"rel": (c or {}).get("rel"), "value": comp_value(c)} for c in comps or []]


def comps_target_key(comps):
    return canon(sorted(comp_target(c) for c in comps or []))


def comps_value_key(comps):
    return canon(sorted([comp_target(c), canon(comp_value(c))] for c in comps or []))


# ------------------------------------------------------------------ 評価側の読み取り（値つき。eval-reading-v1 と同じ影のセッション）
def reading_with_values(snap):
    """保存した公開の発話を、評価側の影のセッション（規則の読み取り器）で同じ順に読み直す。eval-reading-v1 と同じ手順で、
    操作の対象に加えて値（帯）も残す。支援側の I の出力は使わない。"""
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
            name = op.get("op")
            pl = op.get("payload") or {}
            o = {"op": name, "applied_in_shadow": name in applied}
            if name in ADD_OPS:
                o.update(components=comps_summary(pl.get("components")), target_key=comps_target_key(pl.get("components")),
                         value_key=comps_value_key(pl.get("components")))
            elif name in WITHDRAW_OPS:
                key, table = WITHDRAW_OPS[name]
                rid = op.get(key) or pl.get(key)
                rec = (getattr(shadow.store, table, None) or {}).get(rid) if rid else None
                o.update(record_id=rid, withdrawn_record=None if rec is None else {
                    "components": comps_summary(rec.get("components")), "target_key": comps_target_key(rec.get("components")),
                    "value_key": comps_value_key(rec.get("components")), "origin_event_id": (rec.get("origin") or {}).get("event_id")})
            elif name == "reaction":
                o.update(response=pl.get("response"), proposal_id=pl.get("proposal_id"))
            elif name == "change_wish":
                o.update(record_id=op.get("wish_id") or pl.get("wish_id"), payload=pl)
            elif name in ("record_clarification", "record_unsupported"):
                o.update(payload=pl)
            else:
                o.update(payload=pl, detail={k: v for k, v in op.items() if k not in ("op", "payload", "actor")})
            ops.append(o)
        rows.append(dict(row, reader_outcome=it.get("outcome") or ("no_text" if not ev.get("text") else None), reader_ops=ops))
    return {"version": "eval-reading-v1+values (report)", "reader": "RuleInterpreter (shadow session; saved proposals registered)",
            "rows": rows, "human_check": "未照合"}


def withdrawals_and_rerequests(reading):
    """撤回と、同じ話者・同じ対象の後の発言の分類（値つき）。
    - same_wish_rerequest: 同じ操作・同じ対象・同じ値
    - condition_change_same_target: 同じ操作・同じ対象・違う値（再要求に数えない）
    - kind_change_same_target: 違う操作（例: 不可条件→希望）・同じ対象（値が同じか違うかを併記。再要求に数えない）"""
    utts = [r for r in reading["rows"] if r["kind"] == "utterance"]
    withdrawals, statements = [], []
    for r in utts:
        for o in r.get("reader_ops", []):
            base = {"speaker": r["speaker"], "event_id": r["event_id"], "seq": r["seq"], "round": r["round"],
                    "current_proposal_id": r["current_proposal_id"], "text": r["text"]}
            if o["op"] in WITHDRAW_OPS:
                wr = o.get("withdrawn_record")
                withdrawals.append(dict(base, op=o["op"], record_id=o.get("record_id"), applied_in_shadow=o["applied_in_shadow"],
                                        initial_event_id=wr and wr["origin_event_id"], target_key=wr and wr["target_key"],
                                        value=wr and wr["components"], resolved=wr is not None))
            elif o["op"] in ADD_OPS:
                statements.append(dict(base, op=o["op"], target_key=o["target_key"], value_key=o["value_key"], value=o["components"],
                                       applied_in_shadow=o["applied_in_shadow"]))
    groups = defaultdict(list)
    for s in statements:
        groups[(s["speaker"], s["target_key"])].append(s)
    pairs = []
    for (sp, tk), ss in groups.items():
        for i in range(1, len(ss)):
            a, b = ss[i - 1], ss[i]
            same_op, same_val = a["op"] == b["op"], a["value_key"] == b["value_key"]
            cls = ("same_wish_rerequest" if same_op and same_val else "condition_change_same_target" if same_op
                   else "kind_change_same_target")
            pairs.append({"speaker": sp, "target_key": tk, "class": cls, "same_value": same_val,
                          "earlier": {k: a[k] for k in ("event_id", "seq", "round", "current_proposal_id", "op", "text", "value")},
                          "later": {k: b[k] for k in ("event_id", "seq", "round", "current_proposal_id", "op", "text", "value")}})
    return {"withdrawals": withdrawals, "statement_pairs_same_speaker_same_target": pairs,
            "counts": {"withdrawals": len(withdrawals), "withdrawals_resolved": sum(1 for w in withdrawals if w["resolved"]),
                       **Counter(p["class"] for p in pairs)},
            "rule": "same speaker and same target (relation type, subject/reference or members); value = bands without the source label. "
                    "Only same op + same value counts as a re-request of the same wish"}


# ------------------------------------------------------------------ RG: 人物別記録の変更前後（支援側の記録の log を順に再生）
def replay_store_log(store):
    items, out = {}, []
    for lg in store.get("log", []):
        op = lg.get("op") or {}
        name = op.get("op")
        res = lg.get("result") or {}
        ev = op.get("event_id")
        changes = []
        for rid in res.get("created") or []:
            after = {"status": "active", "kind": name.replace("add_", ""), "owner": op.get("actor"),
                     "components": comps_summary((op.get("payload") or {}).get("components"))}
            items[rid] = after
            changes.append({"record_id": rid, "before": None, "after": copy.deepcopy(after)})
        for rid in res.get("updated") or []:
            before = copy.deepcopy(items.get(rid))
            cur = copy.deepcopy(items.get(rid)) or {}
            if name in WITHDRAW_OPS:
                cur["status"] = "withdrawn"
            elif name == "change_wish":
                cur.setdefault("changes", []).append(op.get("payload"))
            elif name == "set_importance":
                cur["importance"] = (op.get("payload") or {}).get("importance", op.get("payload"))
            else:
                cur.setdefault("updates", []).append({"op": name, "payload": op.get("payload")})
            items[rid] = cur
            changes.append({"record_id": rid, "before": before, "after": copy.deepcopy(cur)})
        out.append({"seq": lg.get("seq"), "event_id": ev, "actor": op.get("actor"), "op": name, "text": op.get("text"),
                    "result_status": res.get("status"), "classification": res.get("classification"), "recorded": res.get("recorded"),
                    "payload": op.get("payload") if name in ("reaction", "record_clarification", "record_unsupported") else None,
                    "changes": changes, "store_version_after": lg.get("store_version_after")})
    return out


# ------------------------------------------------------------------ A1
def a1_report(base):
    targets = M._load(M.TARGETS_PATH)["A1"]["items"]
    rows = {}
    for r in jl(base / "A1" / "evaluator_only" / "a1_rows.jsonl"):
        rows[r["item_id"]] = r
    res = ld(base / "A1" / "evaluator_only" / "a1_results.json") if (base / "A1" / "evaluator_only" / "a1_results.json").exists() else {}
    not_run = {x["item_id"]: x for x in res.get("not_run", [])}
    calls = defaultdict(list)
    for c in jl(base / "A1" / "support" / "calls.jsonl"):
        calls[c.get("item_id")].append(c)
    out_rows, cats = [], Counter()
    for it in targets:
        iid = it["item_id"]
        gold_ops = it["gold_ops_raw"] or []
        gold_kind = ("clarification" if any(o.get("op") == "record_clarification" for o in gold_ops) else
                     "unsupported" if any(o.get("op") == "record_unsupported" for o in gold_ops) else "ok")
        r = rows.get(iid)
        if r is None:
            cat = "not_run" if iid in not_run else "missing_record"
            out_rows.append({"item_id": iid, "text": it["text"], "expected": gold_kind, "category": cat,
                             "not_run_reason": (not_run.get(iid) or {}).get("reason")})
            cats[cat] += 1
            continue
        st = r.get("status")
        if st in ("ok", "clarification", "unsupported"):
            cat = ("match" if r.get("match_gold") else f"mismatch_status_{st}")
        else:
            cat = "technical_or_format_failure"
        cats[cat] += 1
        got_ops, issues = None, None
        recv = [c for c in calls[iid] if c.get("status") == "received"]
        if recv and r.get("match_gold") is False:
            try:
                txt = recv[-1].get("response_text") or ""
                raw = json.loads(txt)
                sp = it["i_input"]["scene_public"]
                ctx = build_public_context(sp)
                ctx["proposal_ids"] = list(it["i_input"]["issued_proposal_ids"])
                ops, issues, fatal = R21._validate_interpreter_ops(raw.get("ops") or [], it["i_input"]["event"], ctx,
                                                                   records=it["i_input"]["speaker_records"], with_fatal=True)
                got_ops = ops
            except Exception as x:  # noqa: BLE001
                issues = [f"report could not re-parse: {type(x).__name__}"]
        out_rows.append({"item_id": iid, "text": it["text"], "expected": gold_kind, "status": st, "failure_kind": r.get("failure_kind"),
                         "failure_class": r.get("failure_class"), "attempts": r.get("attempts"), "match_gold": r.get("match_gold"),
                         "category": cat, "n_attempt_records": len(calls[iid]),
                         "finish_reasons": [c.get("finish_reason") for c in calls[iid]],
                         "mismatch_detail": None if r.get("match_gold") is not False else {
                             "gold_ops": gold_ops, "got_ops_after_validation": got_ops, "validation_issues": issues}})
    status_by_expected = Counter((r["expected"], r.get("status") or r["category"]) for r in out_rows)
    return {"denominator_planned": len(targets), "categories": dict(cats),
            "by_expected_and_status": {f"{a}->{b}": n for (a, b), n in sorted(status_by_expected.items())},
            "match_gold": sum(1 for r in out_rows if r["category"] == "match"), "rows": out_rows,
            "note": "gold is the dev script's structured op (dev data, not a human check). 'match' = the validated I ops equal the gold ops"}


# ------------------------------------------------------------------ A2: 対話の連鎖
def fh_calls(d):
    out = []
    for k, r in enumerate(jl(d / "support" / "role_io_G_full_history.jsonl")):
        inp, outp = r.get("input") or {}, r.get("output") or {}
        hist = inp.get("history") or inp.get("public_history") or []
        out.append({"call": k + 1, "history_event_ids": [h.get("event_id") for h in hist if isinstance(h, dict)],
                    "n_history_events": len(hist), "output_keys": sorted(outp.keys()) if isinstance(outp, dict) else None,
                    "output_status": outp.get("status") if isinstance(outp, dict) else None})
    return out


def proposal_view(p):
    lay = p.get("layout") or []
    return {"proposal_id": p["proposal_id"], "round": p["round"], "status": p.get("status"), "generator": p.get("generator"),
            "has_layout": bool(lay), "layout": [{k: o.get(k) for k in ("id", "x", "z", "yaw_deg")} for o in lay],
            "precheck": ((p.get("search_state") or {}).get("precheck") or {}).get("status"),
            "ask_text": (p.get("ask") or {}).get("what") if isinstance(p.get("ask"), dict) else None}


def dialogue_chain(base, name):
    d = base / "A2" / name
    snap = ld(d / "support" / "support_record.json")
    prov = ld(d / "evaluator_only" / "reaction_provenance.json")
    ev_rows = (ld(d / "evaluator_only" / "evaluation.json") or {}).get("rows", [])
    full = ld(d / "user_role_and_evaluator_only" / "full_record.json")
    cond = full.get("condition")
    reading = reading_with_values(snap)
    wr = withdrawals_and_rerequests(reading)
    store_changes = replay_store_log(snap.get("store") or {}) if cond == "RG" else []
    by_event = defaultdict(list)
    for sc in store_changes:
        by_event[sc["event_id"]].append(sc)
    props = {p["proposal_id"]: proposal_view(p) for p in snap.get("proposals", [])}
    evals = defaultdict(list)
    for r in ev_rows:
        evals[r.get("proposal_id")].append({k: v for k, v in r.items() if k not in ("round", "proposal_id", "proposal_status")})
    fh = fh_calls(d) if cond == "FH" else []
    timeline = []
    for e in snap.get("events", []):
        ev = e.get("event") or {}
        kind = ev.get("kind")
        row = {"seq": e["seq"], "kind": kind, "event_id": ev.get("event_id"), "published": e.get("published")}
        if kind == "utterance":
            row.update(speaker=ev.get("speaker"), text=ev.get("text"),
                       explicit=({"choice": ev.get("reaction_choice"), "to": ev.get("reaction_to")} if "reaction_choice" in ev else None))
            if cond == "RG":
                it = e.get("interpretation") or {}
                row["support_received"] = {"I_outcome": it.get("outcome"), "I_applied_ops": it.get("applied_ops"),
                                           "I_clarification": it.get("clarification"), "I_output_issues": it.get("output_issues"),
                                           "results": e.get("results"),
                                           "record_changes": [c for sc in by_event.get(ev.get("event_id"), []) for c in sc["changes"]],
                                           "record_ops": [{k: sc[k] for k in ("op", "result_status", "classification", "recorded", "payload")}
                                                          for sc in by_event.get(ev.get("event_id"), [])]}
            else:
                row["support_received"] = {"FH_calls_including_this_event": [c["call"] for c in fh if ev.get("event_id") in c["history_event_ids"]]}
        elif kind == "propose":
            pid = ((e.get("results") or [{}])[0] or {}).get("proposal_id")
            row.update(proposal=props.get(pid), evaluator_only_eval=evals.get(pid, []))
        elif kind == "close_round":
            r0 = (e.get("results") or [{}])[0] or {}
            row.update(round=r0.get("round"), proposal_id=r0.get("proposal_id"), end_judgement=r0.get("reaction_sources"),
                       all_accept_same_proposal=r0.get("all_accept_same_proposal"), stale_reactions=r0.get("stale_reactions"))
        else:
            row["results"] = e.get("results")
        timeline.append(row)
    turns = [{k: t.get(k) for k in ("turn_index", "person", "tag", "round", "presented_proposal_id", "presented_has_layout", "notice_shown",
                                    "p_status", "p_failure", "cause", "act_mapping_basis")}
             | {"acts": [{k: a.get(k) for k in ("act", "event_id", "boundary_status", "text", "raw_reaction", "raw_proposal_id",
                                                 "session_codes") if k in a} for a in (t.get("acts") or [])]}
             for t in prov.get("turns", [])]
    return {"dialogue": name, "condition": cond, "case_id": full.get("case_id"), "end": prov.get("dialogue_end"),
            "proposals": list(props.values()), "timeline": timeline, "p_turns": turns, "fh_calls": fh,
            "explicit_reactions": prov.get("explicit_reactions"), "i_reactions": prov.get("i_reactions"),
            "end_judgements": prov.get("end_judgements"), "late_reactions": prov.get("late_reactions"),
            "observations": prov.get("observations"), "aggregate": prov.get("aggregate"),
            "all_accept_by_proposal": prov.get("all_accept_by_proposal"), "timeline_evidence": prov.get("timeline_evidence"),
            "o22_auto": prov.get("o22"), "rerequests_auto_v23": prov.get("rerequests"),
            "reading_with_values": reading, "withdrawals_and_rerequests": wr, "record_changes_rg": store_changes,
            "private_views_evaluator_only": full.get("private_views"), "p_not_run": full.get("not_run"), "p_stopped": full.get("stopped")}


def o22_enriched(chain):
    """RGだけ。I の確認・失敗ごとに、元の発話の読み取り（値）、同じ話者の次の手番、その後の同じ対象の発言、記録の変化をたどる。"""
    if chain["condition"] != "RG":
        return {"applicable": False, "reason": "FH has no interpreter I (not applicable)"}
    auto = chain["o22_auto"] or {}
    rd = {r["event_id"]: r for r in chain["reading_with_values"]["rows"] if r["kind"] == "utterance"}
    utts = [t for t in chain["timeline"] if t["kind"] == "utterance"]
    items = []
    for it in auto.get("items", []):
        eid = it.get("event_id")
        r0 = rd.get(eid) or {}
        tks = {o["target_key"] for o in r0.get("reader_ops", []) if o.get("target_key")}
        seq0 = r0.get("seq") or 0
        sp = r0.get("speaker") or it.get("speaker")
        later_same_target = []
        for r in chain["reading_with_values"]["rows"]:
            if r["kind"] != "utterance" or r["speaker"] != sp or (r["seq"] or 0) <= seq0:
                continue
            for o in r.get("reader_ops", []):
                if o.get("target_key") in tks:
                    later_same_target.append({"event_id": r["event_id"], "round": r["round"], "op": o["op"], "text": r["text"],
                                              "same_value_as_original": o.get("value_key") in {x.get("value_key") for x in r0.get("reader_ops", [])}})
        later_utts = [{"event_id": u["event_id"], "text": u["text"], "I_outcome": (u.get("support_received") or {}).get("I_outcome"),
                       "record_changes": (u.get("support_received") or {}).get("record_changes")}
                      for u in utts if u["speaker"] == sp and u["seq"] > seq0]
        items.append({"auto": it, "original_reading": {"reader_outcome": r0.get("reader_outcome"), "reader_ops": r0.get("reader_ops")},
                      "later_same_target_statements": later_same_target, "later_utterances_same_speaker": later_utts})
    return {"applicable": True, "auto_summary": {k: auto.get(k) for k in ("n_nonok", "opportunities", "no_next_turn", "evaluable_opportunities",
                                                                          "undeterminable_insufficient_evidence",
                                                                          "not_applicable_nothing_to_record", "recovered", "recovery_rate")},
            "items": items}


# ------------------------------------------------------------------ 識別値・本文の欠測・費用・usage
def canary_with_missing(stage, budget_state, recon, not_run):
    by_role = copy.deepcopy((stage.get("canary_audit") or {}).get("by_role") or {})
    can = (stage.get("canary_audit") or {}).get("canary") or {}
    settled = budget_state.get("settled", {})

    def role_class(meta):
        role, case, person = meta.get("role"), meta.get("case_id"), meta.get("person")
        if role == "P":
            if case == can.get("case_id"):
                return "owner_P" if person == can.get("person") else "other_P_same_case"
            return "other_P_other_cases" if case else "unknown_role"
        if role == "I":
            return "support_I"
        if role == "G_full_history":
            return "support_G_full_history"
        return "unknown_role"
    missing = defaultdict(Counter)
    for r in recon.get("per_attempt", []):
        meta = (settled.get(r["attempt_id"]) or {}).get("meta") or {}
        rc = role_class(meta)
        if r["send_record"] != "present":
            missing[rc][r["send_record"]] += 1
        if r["kind"] in ("uncertain_held", "open"):
            missing[rc]["send_unknown"] += 1
    for rc in CANARY_ROLES:
        by_role.setdefault(rc, {"bodies_audited": 0, "bodies_with_marker": 0, "status": "unobserved"})
        by_role[rc]["bodies_missing"] = dict(missing.get(rc, {}))
    nr = Counter()
    for x in not_run:
        nr[(x.get("kind") or "?") + ":" + str(x.get("dialogue") or x.get("item_id") or "?")] += 1
    return {"canary": can, "by_role": by_role, "unknown_role_missing": dict(missing.get("unknown_role", {})),
            "not_run_units": dict(nr), "unexpected_detections": (stage.get("canary_audit") or {}).get("unexpected_detections"),
            "complete": (stage.get("canary_audit") or {}).get("complete"),
            "rule": "detected / audited request bodies per role; attempts without a saved body (cost recovered from the ledger, or in flight) "
                    "are counted as bodies_missing and treated as unaudited"}


def usage_stats(rows):
    by = defaultdict(list)
    for r in rows:
        by[r.get("role")].append(r)
    out = {}
    for role, rs in sorted(by.items(), key=lambda x: str(x[0])):
        ok = [r for r in rs if r.get("status") == "ok"]

        def st(vals):
            vals = [v for v in vals if v is not None]
            return {"n": len(vals), "mean": round(sum(vals) / len(vals), 1) if vals else None, "max": max(vals) if vals else None,
                    "min": min(vals) if vals else None}
        out[role] = {"rows": len(rs), "ok": len(ok), "status": dict(Counter(r.get("status") for r in rs)),
                     "finish_reason": dict(Counter(r.get("finish_reason") for r in rs)),
                     "prompt_tokens": st([r.get("prompt_tokens") for r in ok]), "completion_tokens": st([r.get("completion_tokens") for r in ok]),
                     "reasoning_tokens": st([r.get("reasoning_tokens") for r in ok]), "cached_tokens": st([r.get("cached_tokens") for r in ok]),
                     "upper_bound_input_tokens": st([r.get("est_input_tokens") for r in rs]),
                     "prompt_over_bound_ratio_max": max((r["prompt_tokens"] / r["est_input_tokens"]) for r in ok if r.get("est_input_tokens"))
                     if ok else None,
                     "latency_ms": st([r.get("latency_ms") for r in rs]),
                     "usd_actual": round(sum(r.get("cost_usd") or 0 for r in rs), 6),
                     "usd_held": round(sum(r.get("cost_reserved_usd") or 0 for r in rs), 6)}
    return out


def per_unit_cost(rows):
    by = defaultdict(lambda: {"attempts": 0, "usd": 0.0, "prompt_tokens": 0, "completion_tokens": 0, "roles": Counter()})
    for r in rows:
        k = "A1" if r.get("stage") == "A1" else f"{r.get('case_id')}_{r.get('condition')}" + ("" if r.get("variant") in (None, "main") else f"_{r.get('variant')}")
        u = by[k]
        u["attempts"] += 1
        u["usd"] += (r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0)
        u["prompt_tokens"] += r.get("prompt_tokens") or 0
        u["completion_tokens"] += r.get("completion_tokens") or 0
        u["roles"][r.get("role")] += 1
    return {k: dict(v, usd=round(v["usd"], 6), roles=dict(v["roles"])) for k, v in by.items()}


def stage_b_estimate(units, usage, prices):
    """段階Bの費用案（承認対象ではない。Aの実測から）。暫定の設計: 新しい確認例6 × FH・RG × 2反復 = 24対話。"""
    fh = [v for k, v in units.items() if k.endswith("_FH")]
    rg = [v for k, v in units.items() if k.endswith("_RG")]
    mean = lambda xs: sum(xs) / len(xs) if xs else None  # noqa: E731
    typical = {"FH_per_dialogue_usd": round(mean([u["usd"] for u in fh]), 6) if fh else None,
               "RG_per_dialogue_usd": round(mean([u["usd"] for u in rg]), 6) if rg else None}
    n_fh = n_rg = 12
    typ_total = (typical["FH_per_dialogue_usd"] or 0) * n_fh + (typical["RG_per_dialogue_usd"] or 0) * n_rg
    # 計画: Aの実測の最大入力 × 余裕、全呼び出しが2試行・出力上限。呼び出し上限は A の d3（大きい方）と同じ形の例を仮定
    margin = {"P": 1.5, "I": 1.3, "G_full_history": 2.0}
    pin, pout = prices["input"] / 1e6, prices["output"] / 1e6
    per_attempt = {}
    for role in ("P", "I", "G_full_history"):
        u = usage.get(role) or {}
        mx = (u.get("prompt_tokens") or {}).get("max")
        per_attempt[role] = round(((mx or 0) * margin[role]) * pin + 1000 * pout, 6) if mx else None
    caps_fh = {"P": 10, "G_full_history": 4}
    caps_rg = {"P": 10, "I": 30}
    fh_dlg = sum(2 * n * (per_attempt.get(r) or 0) for r, n in caps_fh.items())
    rg_dlg = sum(2 * n * (per_attempt.get(r) or 0) for r, n in caps_rg.items())
    plan_total = fh_dlg * n_fh + rg_dlg * n_rg
    attempts_plan = (2 * sum(caps_fh.values())) * n_fh + (2 * sum(caps_rg.values())) * n_rg
    return {"status": "proposal only (not approved). Stage B rules / indicators / cases are not fixed yet",
            "design_assumed": "6 new check cases x FH/RG x 2 repeats = 24 dialogues; same per-dialogue call caps as d3 in stage A "
                              "(FH: P 10 + FH 4; RG: P 10 + I 30); 2 attempts per call; one dialogue rerun slot",
            "typical_from_A_actuals": dict(typical, total_24_dialogues_usd=round(typ_total, 4)),
            "planning_from_A_max_input": {"per_attempt_usd": per_attempt, "margin": margin, "FH_dialogue_usd": round(fh_dlg, 4),
                                           "RG_dialogue_usd": round(rg_dlg, 4), "attempts": attempts_plan + 28,
                                           "total_usd_incl_rerun": round(plan_total + fh_dlg, 4)},
            "caveats": ["new cases may be longer (more persons/objects/rounds) than the dev cases",
                        "if O24 (b) is chosen (explicit acceptance only), round_limit and calls may increase",
                        "image-derived private grounds (O19) would change P input size (and cost, if images are sent)"]}


def main():
    run_id = sys.argv[1]
    base = M.OUT / "stagea_real" / run_id
    out = M.OUT / "stagea_real_report" / run_id
    t0 = time.time()
    stage_files = sorted(base.glob("stage_results*.json"), key=lambda p: p.stat().st_mtime)
    result_files = sorted(base.glob("results*.json"), key=lambda p: p.stat().st_mtime)
    stage = ld(stage_files[-1]) if stage_files else {}
    results = ld(result_files[-1]) if result_files else {}
    budget_state = ld(base / "budget" / "budget_state.json")
    approval = ld(M.OUT / "protocol" / f"approval_stage_a_{run_id}.json")
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    cfg = load_config()
    ledger = Ledger(ledger_path(cfg), cfg["api"])
    recs = ledger.records()
    run_rows = [r for r in recs if r.get("run_id") == run_id]
    recon = M.attempt_reconciliation(base, base / "budget" / "budget_state.json", ledger=ledger, run_id=run_id, stage_results=stage)
    not_run = stage.get("not_run", [])
    canary = canary_with_missing(stage, budget_state, recon, not_run)
    usage = usage_stats(run_rows)
    units = per_unit_cost(run_rows)
    a1 = a1_report(base)
    chains, agg_dlg = {}, {}
    for d in sorted((base / "A2").glob("*")) if (base / "A2").exists() else []:
        if not (d / "support" / "support_record.json").exists():
            continue
        ch = dialogue_chain(base, d.name)
        ch["o22_enriched"] = o22_enriched(ch)
        chains[d.name] = ch
        dump(ch, out / "evaluator_only" / "chains" / f"{d.name}.json")
        summ = ld(d / "evaluator_only" / "dialogue_summary.json") if (d / "evaluator_only" / "dialogue_summary.json").exists() else {}
        agg_dlg[d.name] = {"end": summ.get("end"), "end_cause": summ.get("end_cause"), "rounds": summ.get("rounds"),
                           "proposal_statuses": summ.get("proposal_statuses"), "i_outcomes": summ.get("i_outcomes"),
                           "p_turn_status": summ.get("p_turn_status"), "role_failures": summ.get("role_failures"),
                           "explicit_none_reasons": summ.get("explicit_none_reasons"), "late_reactions": summ.get("late_reactions"),
                           "over_cap_acts": summ.get("over_cap_acts"), "dropped_reactions": summ.get("dropped_reactions"),
                           "sent": summ.get("sent"), "elapsed_sec": summ.get("elapsed_sec"),
                           "withdrawal_rerequest_counts": ch["withdrawals_and_rerequests"]["counts"],
                           "o22_auto": (ch["o22_enriched"].get("auto_summary") if ch["o22_enriched"].get("applicable") else "not_applicable (FH)"),
                           "all_accept_by_proposal": summ.get("all_accept_by_proposal"),
                           "aggregate_counts": {k: (ch["aggregate"] or {}).get(k) for k in
                                                ("n_observations", "excluded_undeterminable", "no_layout", "private_satisfaction_rate",
                                                 "acceptance_policy")}}
    caps = budget_state.get("caps", {})
    totals = recon.get("totals", {})
    report = {"report_version": REPORT_VERSION, "run_id": run_id, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
              "sources": {"run_dir": str(base.relative_to(M.ROOT)), "stage_results": [p.name for p in stage_files],
                          "results": [p.name for p in result_files], "approval": f"approval_stage_a_{run_id}.json",
                          "ledger": str(Path(ledger_path(cfg)).resolve().relative_to(M.ROOT))},
              "approval": {k: approval.get(k) for k in ("approved_usd", "max_attempts", "max_output_tokens_total", "model", "design_sha256",
                                                        "ledger_at_approval_usd", "absolute_ledger_cap_usd", "approved_at")},
              "elapsed_sec_run": results.get("elapsed_sec"),
              "budget": {k: budget_state.get(k) for k in ("spent_usd", "held_usd", "attempts", "output_tokens", "stopped", "resumed")},
              "caps": caps, "reruns": stage.get("reruns"), "rerun_decisions": stage.get("rerun_decisions"),
              "rerun_slot_check": stage.get("rerun_slot_check"), "interrupted": stage.get("interrupted"), "not_run": not_run,
              "payload_audit_totals": (stage.get("payload_audit") or {}).get("totals"),
              "attempt_reconciliation": {"checks": recon.get("checks"), "totals": totals},
              "ledger_rows_for_run": len(run_rows), "usage_by_role": usage, "cost_by_unit": units,
              "a1": {k: a1[k] for k in ("denominator_planned", "categories", "by_expected_and_status", "match_gold", "note")},
              "a2": agg_dlg, "canary": canary,
              "stage_b_cost_proposal": stage_b_estimate(units, usage, cfg["api"]["pricing_per_1m"][approval["model"]]),
              "human_check": "未照合 (no human check was made; the worker's raw-log collation is in evaluator_only/worker_collation.md)"}
    dump(report, out / "aggregate" / "report.json")
    dump(recon, out / "aggregate" / "attempt_reconciliation.json")
    dump(a1, out / "evaluator_only" / "a1_rows_with_gold.json")
    dump({"elapsed_sec": round(time.time() - t0, 1), "argv": sys.argv, "api_calls": 0, "ledger_written": False},
         out / "report_env.json")
    print(json.dumps({"out": str(out.relative_to(M.ROOT)), "a1": report["a1"]["categories"], "a2": {k: v["end"] for k, v in agg_dlg.items()},
                      "recon_all": (recon.get("checks") or {}).get("all"), "ledger_rows": len(run_rows)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
