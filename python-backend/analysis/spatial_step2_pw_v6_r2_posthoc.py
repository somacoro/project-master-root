"""pw-dev-v6 R2 の実行後の照合と、事後の補足（送信しない）。事前固定の採点（spatial_step2_pw_v6_r2_eval.py）とは別で、事後に書いた処理である。

  usage          … 使用量・費用・試行・失敗の集計と、共有台帳・予算の記録・送信記録・journal の照合、送信本文の事後監査
  counterfactual … 代表例の無送信確認: ある発話の新しい優先証拠（比較）だけを外し、同じ候補集合・同じ他の記録で B の選択を計算し直す
  chain          … 選好の証拠の連鎖（照合で比較があった発話 → I′ の抽出 → 記録への適用 → 重みの変化 → 選択の変化）と、共創の観察項目の集計
"""
import argparse
import copy
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"

import spatial_step2_pw_v6_r2 as R  # noqa: E402
import spatial_step2_pw_v6_r2_eval as EV  # noqa: E402
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w5 import ingest as ING  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w5 import select5 as S5  # noqa: E402
from plaza_backend.consensus_w5.eventlog5 import EventLog5  # noqa: E402
from plaza_backend.consensus_w6 import persona6 as PS  # noqa: E402
from plaza_backend.consensus_w6.records6 import RecordStore6  # noqa: E402

jdump, load = R.jdump, R.load
PERSONS = R.PERSONS
CMP_KINDS = ("importance_comparison", "situational_priority")


def _jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


# ==================================================================================== 使用量・費用・台帳の照合
def cmd_usage(a):
    from plaza_backend.config import ledger_path, load_config
    base = R.RUNS / a.run_id
    led = _jsonl(ledger_path(load_config()))
    rows = [r for r in led if r.get("run_id") == a.run_id]
    ap = load(R.PROTO / f"approval_r2_{a.run_id}.json")
    bud = load(base / "budget" / "budget_state.json")
    jr = _jsonl(base / "journal.jsonl")
    logs = {"P": _jsonl(base / "user_role_and_evaluator_only" / "calls.jsonl"), "I": _jsonl(base / "support" / "calls.jsonl")}
    by_role = {}
    for role, name in (("P", "P_persona_r2"), ("I", "I_prime3")):
        rr = [r for r in rows if r.get("role") == name]
        ok = [r for r in rr if r.get("status") == "ok"]
        done = [r for r in jr if r.get("ev") == "call_done" and r.get("role") == role]
        by_role[role] = {"ledger_rows": len(rr), "ok": len(ok), "errors": len(rr) - len(ok), "logical_calls_done": len(done), "logical_calls_failed": sum(1 for r in done if r.get("failure_class") != "none"),
                         "second_attempts": sum(1 for r in rr if r.get("attempt") == 2), "prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in ok), "completion_tokens": sum(r.get("completion_tokens") or 0 for r in ok),
                         "cached_tokens": sum(r.get("cached_tokens") or 0 for r in ok), "reasoning_tokens": sum(r.get("reasoning_tokens") or 0 for r in ok),
                         "prompt_tokens_mean_min_max": None if not ok else [round(sum(r["prompt_tokens"] for r in ok) / len(ok), 1), min(r["prompt_tokens"] for r in ok), max(r["prompt_tokens"] for r in ok)],
                         "completion_tokens_mean_max": None if not ok else [round(sum(r["completion_tokens"] for r in ok) / len(ok), 1), max(r["completion_tokens"] for r in ok)],
                         "max_completion_vs_cap": None if not ok else [max(r["completion_tokens"] for r in ok), R.CAPS_PLAN["per_call_output_cap"][role]],
                         "finish_reasons": sorted({str(r.get("finish_reason")) for r in ok}), "cost_usd_conservative": round(sum(r.get("cost_usd") or 0 for r in rr), 6),
                         "cost_usd_standard_rate_no_cache_discount": round(sum(r.get("cost_usd_standard_rate") or 0 for r in ok), 6), "cost_reserved_usd": round(sum(r.get("cost_reserved_usd") or 0 for r in rr), 6),
                         "latency_ms_mean": None if not ok else round(sum(r.get("latency_ms") or 0 for r in ok) / len(ok), 1),
                         "bound_ratio_max": None if not ok else round(max(r["prompt_tokens"] / r["est_input_tokens"] for r in ok), 4)}
    # 画像の入力トークンの実測（本人役の本文のバイト数からの推定との差）
    img = []
    reqs = {load(p)["call_key"]: load(p) for p in sorted((base / "user_role_and_evaluator_only" / "requests").glob("*.json"))}
    for r in rows:
        if r.get("role") == "P_persona_r2" and r.get("status") == "ok" and r.get("item_id") in reqs:
            img.append({"call_key": r["item_id"], "prompt_tokens": r["prompt_tokens"], "text_bytes": reqs[r["item_id"]]["text_bytes"]})
    total_cost = round(sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in rows), 6)
    led_before = [r for r in led if r.get("run_id") != a.run_id]
    tot_all = round(sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in led), 6)
    # 送信本文の事後監査（保存した本文から。送信時の監査とは別に、全件を読み直す）
    spec = R.PERSONA_SPEC
    private = {p: [spec[p]["description"]] + [c["text"] for c in spec[p]["conditions"]] for p in PERSONS}
    dids = sorted(p.name for p in (base / "dialogues").glob("*")) + [f"r{pl['rep']}-open" for pl in R.PLAN]
    aud = {"P": {"n": 0, "problems": []}, "I": {"n": 0, "problems": []}}
    for rec in logs["P"]:
        if rec.get("not_sent"):
            continue
        aud["P"]["n"] += 1
        pi = json.loads(rec["request"]["messages"][1]["content"][0]["text"])
        text = B.canonical(pi)
        other = [q for q in PERSONS if q != pi["person"]][0]
        probs = []
        if B.scan_markers(text, private[other]):
            probs.append("other persona private strings")
        if B.scan_markers(text, R.INTERNAL_MARKERS + dids + [a.run_id]) or R.RX_CAND_ID.search(text):
            probs.append("internal markers")
        if B.fingerprint(pi["own_private"]) != B.fingerprint(R.own_private(pi["person"])):
            probs.append("own_private differs")
        n_img = sum(1 for p in rec["request"]["messages"][1]["content"] if p.get("type") == "image_url")
        if n_img != 2:
            probs.append(f"{n_img} images")
        if rec["request"]["model"] != "gpt-6.2-sol" or rec["request"].get("reasoning_effort") != "low" or rec["request"]["max_completion_tokens"] != 1000 or rec["request"].get("response_format") != {"type": "json_object"}:
            probs.append("model settings")
        if probs:
            aud["P"]["problems"].append({"call_key": rec["call_key"], "problems": probs})
    for rec in logs["I"]:
        if rec.get("not_sent"):
            continue
        aud["I"]["n"] += 1
        u = json.loads(rec["request"]["messages"][1]["content"])
        text = B.canonical(u)
        probs = []
        if set(u) != set(I3.USER_KEYS):
            probs.append("payload keys")
        if B.scan_markers(text, private["G3"] + private["G4"] + R.INTERNAL_MARKERS + dids + [a.run_id]) or R.RX_CAND_ID.search(text):
            probs.append("private or internal markers")
        if rec["request"]["messages"][0]["content"] != I3.SYSTEM_PROMPT:
            probs.append("system prompt")
        if rec["request"]["model"] != "gpt-6.2-sol" or rec["request"].get("reasoning_effort") != "low" or rec["request"]["max_completion_tokens"] != 1200:
            probs.append("model settings")
        if probs:
            aud["I"]["problems"].append({"call_key": rec["call_key"], "problems": probs})
    # 画像の照合（送信した本文の 2 枚目の画像が、その対話のその案の台帳の画像か）
    reg = {(r["dialogue"], r["class"], r["owner"], r["proposal_id"]): r for r in _jsonl(base / "images.jsonl")}
    img_chk = {"n": 0, "own_ok": 0, "public_ok": 0, "layout_ok": 0}
    for key, rq in reqs.items():
        pi = json.loads(rq["request"]["messages"][1]["content"][0]["text"])
        pid = pi["public"]["current_proposal_id"] or "P000"
        row = reg.get((rq["dialogue"], "public_layout", None, pid))
        own = reg.get((None, "private_ideal_schematic", rq["person"], None))
        img_chk["n"] += 1
        img_chk["own_ok"] += int(bool(own) and rq["images"][0]["sha256"] == own["sha256"])
        img_chk["public_ok"] += int(bool(row) and rq["images"][1]["sha256"] == row["sha256"])
        if rq["dialogue"].endswith("-open"):
            img_chk["layout_ok"] += int(bool(row))
        else:
            st = load(base / "dialogues" / rq["dialogue"] / "state.json")
            pk = next((p["physical_key"] for p in st["presented"] if p["proposal_id"] == pid), None)
            img_chk["layout_ok"] += int(bool(row) and row["physical_key"] == pk)
    settled = bud.get("settled", {})
    out = {"run_id": a.run_id, "approval": {"file": f"approval_r2_{a.run_id}.json", "design_sha256": ap["design_sha256"], "ledger_at_approval_usd": ap["ledger_at_approval_usd"], "ledger_rows_at_approval": ap["ledger_rows_at_approval"],
                                            "approved_usd": ap["approved_usd"], "absolute_ledger_cap_usd": ap["absolute_ledger_cap_usd"]},
           "by_role": by_role, "attempts_total": len(rows), "logical_calls_total": sum(v["logical_calls_done"] for v in by_role.values()), "caps": R.CAPS_PLAN,
           "output_tokens_total": sum(v["completion_tokens"] for v in by_role.values()), "cost_usd_conservative_total": total_cost,
           "cost_usd_standard_rate_no_cache_discount_total": round(sum(v["cost_usd_standard_rate_no_cache_discount"] for v in by_role.values()), 6),
           "cost_usd_if_cache_read_discount": round(sum(((r.get("prompt_tokens") or 0) - (r.get("cached_tokens") or 0)) * 2.0 / 1e6 + (r.get("cached_tokens") or 0) * 0.10 / 1e6 + (r.get("completion_tokens") or 0) * 10.0 / 1e6
                                                        for r in rows if r.get("status") == "ok"), 6),
           "ledger": {"rows_before_run": len(led_before), "rows_for_run": len(rows), "rows_total": len(led), "total_usd_after": tot_all, "total_usd_before": round(tot_all - total_cost, 6)},
           "budget_state": {k: bud.get(k) for k in ("spent_usd", "held_usd", "attempts", "output_tokens", "stopped", "resumed")}, "open_reservations": len(bud.get("open", {})),
           "image_tokens_observed": {"n": len(img), "note": "本人役の prompt_tokens から、本文の推定（バイト数×0.30）を引いた値の 1 枚あたり（概算。画像だけの実測ではない）",
                                     "per_image_estimate_mean": None if not img else round(sum((x["prompt_tokens"] - x["text_bytes"] * 0.30) / 2 for x in img) / len(img), 1)},
           "reconciliation": {"ledger_rows_equal_budget_attempts": len([r for r in rows if not r.get("not_sent")]) == bud["attempts"], "ledger_cost_equals_budget_spent_plus_held": abs(total_cost - bud["spent_usd"] - bud["held_usd"]) < 1e-6,
                              "attempt_ids_unique": len({r["attempt_id"] for r in rows}) == len(rows), "every_ledger_attempt_settled_in_budget": all(r["attempt_id"] in settled for r in rows if not r.get("not_sent")),
                              "call_log_rows": {k: len(v) for k, v in logs.items()}, "call_logs_equal_ledger_rows": len(logs["P"]) + len(logs["I"]) == len(rows),
                              "within_caps": len(rows) <= R.CAPS_PLAN["max_attempts"] and total_cost <= R.CAPS_PLAN["approved_usd"] and by_role["P"]["logical_calls_done"] <= 126 and by_role["I"]["logical_calls_done"] <= 126,
                              "ledger_total_within_absolute_cap": tot_all <= ap["absolute_ledger_cap_usd"] + 1e-9},
           "payload_audit_posthoc": {"P": {"audited": aud["P"]["n"], "problems": aud["P"]["problems"]}, "I": {"audited": aud["I"]["n"], "problems": aud["I"]["problems"]}, "not_audited": 0},
           "image_check": img_chk}
    out["reconciliation"]["all_true"] = all(v for k, v in out["reconciliation"].items() if isinstance(v, bool))
    jdump(base / "usage_and_ledger.json", out)
    print(json.dumps({k: out[k] for k in ("by_role", "attempts_total", "cost_usd_conservative_total", "cost_usd_standard_rate_no_cache_discount_total", "cost_usd_if_cache_read_discount", "ledger", "budget_state",
                                          "image_tokens_observed", "reconciliation", "image_check")} | {"audit": {k: (v["n"], len(v["problems"])) for k, v in aud.items()}}, ensure_ascii=False, indent=1))
    return out


# ==================================================================================== 代表例の無送信確認（新しい優先証拠だけを外す）
def counterfactual(base, did, round_name, drop_utterance_ids, cache=None):
    """round_name の選択（その巡の発話まで適用した後の次案の選択）を、指定の発話の比較イベントだけを外して計算し直す。候補集合は同じ生成で作り、保存した集合ハッシュと照合する。"""
    e = R.env()
    st = load(Path(base) / "dialogues" / did / "state.json")
    rr = load(Path(base) / "dialogues" / did / "support" / "rounds" / f"{round_name}.json")["round"]
    k = int(round_name[5:])
    base_id, next_id = rr["base"], rr["next"]
    props = [p for p in st["proposals"] if int(p["proposal_id"][1:]) <= k]
    cx = ING.public_context(e["spec"], e["settings"], props)
    scene, ev = cx["scene"], cx["ev"]
    log = EventLog5.from_json(st["event_log"])
    rounds_upto = {u["utterance_id"] for u in st["utterances"] if int(u["round"][5:]) <= k}

    def models(drop):
        store = RecordStore6(PERSONS, e["settings"].get("store"))
        dropped = []
        for row in log.rows:
            if row["utterance_id"] not in rounds_upto:
                continue
            if row["utterance_id"] in drop and row["event"]["kind"] in CMP_KINDS:
                dropped.append({"event_id": row["event_id"], "kind": row["event"]["kind"], "comparison": row["event"].get("comparison")})
                continue
            store.apply_event(row)
        return store, dropped
    base_c = cx["props"][base_id]
    base_state = SW.State.from_json(base_c["state"])
    gen = e["settings"]["gen"]
    ckey = (did, round_name)
    if cache is not None and ckey in cache:
        cands = cache[ckey]
    else:
        cands, meta = CG.generate(scene, base_state, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id)
        if cache is not None:
            cache[ckey] = cands
    set_hash = CA.candidate_set_hash(cands)
    base_cand = next((c for c in cands if c["n_edits"] == 0), base_c)
    by = {c["cand_id"]: c for c in cands}
    out = {"dialogue": did, "round": round_name, "base": base_id, "next": next_id, "dropped_from": sorted(drop_utterance_ids), "candidate_set_hash": set_hash,
           "candidate_set_matches_saved": set_hash == rr["candidates"]["set_hash"] and len(cands) == rr["candidates"]["n"]}
    for name, drop in (("as_run", set()), ("without_new_priority_evidence", set(drop_utterance_ids))):
        store, dropped = models(drop)
        og = store.op_goals_active(base_id)
        res = {}
        for m in ("A", "B", "E"):
            pms = {p: store.person_model(p, m, base_id) for p in PERSONS}
            r = S5.score5(ev, cands, pms, og, base_cand, {"tie_rule": e["settings"]["tie_rule"]})
            c = by[r["chosen"]]
            res[m] = {"chosen": r["chosen"], "physical_key": c["physical_key"], "features": {kk: c["features"][kk] for kk in ("lawn_area", "event_area", "seats", "rest_seats", "bench_count")},
                      "weights": {p: pms[p]["weights"] for p in PERSONS}, "U": {p: v["U"] for p, v in r["by_id"][r["chosen"]]["per_person"].items()}, "F": r["by_id"][r["chosen"]]["F"]}
        out[name] = {"dropped_events": dropped, "modes": res}
    out["as_run_matches_saved_selection"] = all(out["as_run"]["modes"][m]["chosen"] == rr["selection"][m]["chosen"] for m in ("A", "B", "E"))
    out["B_choice_changed_by_removing_evidence"] = out["as_run"]["modes"]["B"]["physical_key"] != out["without_new_priority_evidence"]["modes"]["B"]["physical_key"]
    out["B_weights_changed_by_removing_evidence"] = out["as_run"]["modes"]["B"]["weights"] != out["without_new_priority_evidence"]["modes"]["B"]["weights"]
    return out


# ==================================================================================== 選好の証拠の連鎖・抽出の状態・共創の観察項目（事後の集計）
def cmd_chain(a):
    base = Path(a.base) if a.base else R.RUNS / a.run_id
    code_seed = base.name
    ds = load(base / "evaluator_only" / "score_by_dialogue.json")
    lab_dir = base / "evaluator_only" / "collation" / "labels"
    labels = {p_.stem: {x["utterance_id"]: x for x in load(p_)["labels"]} for p_ in sorted(lab_dir.glob("*.json"))} if lab_dir.exists() else {}
    utt_rows, seen_open = [], set()
    per_dialogue = {}
    for rep, m, did, order in EV.dialogue_ids():
        dl = EV.load_dialogue(base, did)
        if dl is None:
            continue
        st, rounds = dl["state"], dl["rounds"]
        code = EV.neutral_code(code_seed, did)
        lab = labels.get(code, {})
        ev_by_utt = {}
        for row in st["event_log"]["events"]:
            ev_by_utt.setdefault(row["utterance_id"], []).append(row["event"])
        interp = {uid: (h.get("interpretation") or {}) for uid, h in st["event_log"]["utterances"].items()}
        trace = {x["round"]: x for x in st["selection_trace"]}
        cls_by_utt = {}
        for rn, rr in rounds.items():
            for u in rr.get("utterances", []):
                cls_by_utt[u["utterance_id"]] = u.get("classes")
        dd = EV_by = next(d for d in ds if d["dialogue"] == did)
        first_all = next((pr["k"] for pr in dd["proposals"] if pr["collation_all_accept"] is True), None)
        first_priv = next((pr["k"] for pr in dd["proposals"] if pr["private_all_met"]), None)
        per_dialogue[did] = {"method": m, "rep": rep, "n_presented": dd["n_presented"], "terminated": (dd.get("terminated") or {}).get("reason"),
                             "first_proposal_all_accept_by_collation": first_all, "first_proposal_private_all_met": first_priv,
                             "proposals_presented_after_first_collation_all_accept": None if first_all is None else dd["n_presented"] - first_all,
                             "features_at_first_collation_all_accept": None if first_all is None else dd["proposals"][first_all - 1]["features"], "features_at_end": dd["proposals"][-1]["features"] if dd["proposals"] else None,
                             "system_all_accept_by_proposal": [pr["system_all_explicit_accept"] for pr in dd["proposals"]], "collation_all_accept_by_proposal": [pr["collation_all_accept"] for pr in dd["proposals"]],
                             "private_all_met_by_proposal": [pr["private_all_met"] for pr in dd["proposals"]]}
        for u in st["utterances"]:
            shared = u["round"] == "round0"
            key = (rep, u["utterance_id"]) if shared else (did, u["utterance_id"])
            if shared and key in seen_open:
                continue
            seen_open.add(key)
            evs = ev_by_utt.get(u["utterance_id"], [])
            L = lab.get(u["utterance_id"]) or {}
            tr = trace.get(u["round"]) or {}
            p_ = u["person"]
            wB, wA = (tr.get("weights") or {}).get("B", {}).get(p_), (tr.get("weights") or {}).get("A", {}).get(p_)
            utt_rows.append({
                "unit": f"r{rep}-open" if shared else did, "shared_opening": shared, "method": None if shared else m, "rep": rep, "utterance_id": u["utterance_id"], "person": p_, "round": u["round"], "about": u.get("base_proposal_id"),
                "text": u["text"], "collation": {k: L.get(k) for k in ("reaction", "target_proposal", "priority_evidence", "priority_items", "priority_persistence", "cocreation", "ambiguous")} if L else None,
                "iprime_status": interp.get(u["utterance_id"], {}).get("status"), "iprime_flags": interp.get(u["utterance_id"], {}).get("flags"),
                "event_kinds": [e["kind"] for e in evs], "event_items": [((e.get("target") or {}).get("item"), ((e.get("target") or {}).get("scope") or {}).get("label")) for e in evs if e["kind"] in ("wish", "op_goal", "sufficiency", "conditional_wish")],
                "record_classes": cls_by_utt.get(u["utterance_id"]), "comparisons_extracted": [e.get("comparison") for e in evs if e["kind"] in CMP_KINDS],
                "held_reasons": sorted({str(e.get("needs_clarification"))[:60] for e in evs if e.get("needs_clarification")}), "quantity_stated": sum(1 for e in evs if e.get("quantity_stated")),
                "unsupported_labels": [e.get("label") for e in evs if e["kind"] == "unsupported"],
                "weights_B_differ_from_A_at_this_round": None if wB is None else wB != wA, "A_vs_B_layout_differs_at_this_round": None if not tr else tr["physical_key"]["A"] != tr["physical_key"]["B"]})
    n = len(utt_rows)
    with_lab = [r for r in utt_rows if r["collation"]]
    pe = [r for r in with_lab if r["collation"]["priority_evidence"] in ("explicit", "indirect")]
    ex = [r for r in utt_rows if r["comparisons_extracted"]]
    kinds = {}
    for r in utt_rows:
        for k in r["event_kinds"]:
            kinds[k] = kinds.get(k, 0) + 1
    stat = {}
    for r in utt_rows:
        stat[r["iprime_status"]] = stat.get(r["iprime_status"], 0) + 1
    cc = {k: sum(1 for r in with_lab if (r["collation"]["cocreation"] or {}).get(k)) for k in ("mentions_other", "changes_own_or_concedes", "combines_wishes", "own_alternative")}
    out = {"version": "pw-v6-r2-chain-v1", "status": "事後の集計（実行の後に書いた処理）。照合の基準と、対話ごと・方式ごとの採点は事前固定のまま",
           "units": {"utterances_total_counting_shared_opening_once": n, "shared_opening_utterances": sum(1 for r in utt_rows if r["shared_opening"]), "reaction_utterances": sum(1 for r in utt_rows if not r["shared_opening"]),
                     "with_collation_label": len(with_lab)},
           "priority_chain": {"collation_priority_evidence": {k: sum(1 for r in with_lab if r["collation"]["priority_evidence"] == k) for k in ("explicit", "indirect", "insufficient", "none", "undeterminable")},
                              "utterances_with_evidence_by_collation": len(pe), "of_which_iprime_extracted_a_comparison": sum(1 for r in pe if r["comparisons_extracted"]),
                              "iprime_extracted_comparison_total": len(ex), "of_which_collation_says_no_comparison": sum(1 for r in ex if r["collation"] and r["collation"]["priority_evidence"] not in ("explicit", "indirect")),
                              "rounds_with_B_weights_differing_from_A": sum(1 for d in ds if d["status"] != "not_run" for x in d["abe_by_round"] if any(x["weights_B_differ_from_A"].values())),
                              "rounds_with_A_vs_B_layout_difference": sum(1 for d in ds if d["status"] != "not_run" for x in d["abe_by_round"] if x["A_vs_B_layout_differs"]),
                              "rounds_total": sum(len(d["abe_by_round"]) for d in ds if d["status"] != "not_run"),
                              "examples_with_evidence": [{k: r[k] for k in ("unit", "utterance_id", "person", "text", "comparisons_extracted", "weights_B_differ_from_A_at_this_round")} | {"collation": r["collation"]} for r in pe][:20]},
           "iprime": {"status_counts": stat, "event_kind_counts": kinds, "utterances_with_quantity_stated_wish": sum(1 for r in utt_rows if r["quantity_stated"]), "utterances_with_unsupported": sum(1 for r in utt_rows if r["unsupported_labels"]),
                      "unsupported_labels": sorted({str(l) for r in utt_rows for l in r["unsupported_labels"]}), "held_reasons": sorted({h for r in utt_rows for h in r["held_reasons"]})},
           "cocreation": {"counts": cc, "denominator_utterances_with_label": len(with_lab), "reaction_utterances_with_label": sum(1 for r in with_lab if not r["shared_opening"]),
                          "examples": [{k: r[k] for k in ("unit", "utterance_id", "person", "about", "text")} | {"cocreation": r["collation"]["cocreation"]} for r in with_lab if any((r["collation"]["cocreation"] or {}).values())][:30]},
           "per_dialogue": per_dialogue}
    # ---- 事後の感度: 終了判定の線引きを変えた場合に、全員受容が成り立つ最初の案（保存した判定の根拠から計算。実行時の判定は変えない）
    sens, rec_final, rej = {}, {}, {"by_code": {}, "examples": []}
    for rep, m, did, order in EV.dialogue_ids():
        dl = EV.load_dialogue(base, did)
        if dl is None:
            continue
        st, rounds = dl["state"], dl["rounds"]
        firsts = {"as_run": None, "unsupported_does_not_block": None, "no_interpretation_flag_blocks": None}
        for pr in st["presented"]:
            rr = rounds.get(f"round{pr['k']}")
            if not rr or rr["base"] != pr["proposal_id"]:
                continue
            basis = rr["termination_basis"]["basis"]
            stt = rr["termination_basis"]["statuses"]

            def ok(p_, ignore):
                b = basis[p_]
                if stt[p_] == "accept":
                    return True
                if stt[p_] != "interpretation_unresolved":
                    return False
                return all(f in ignore for f in (b.get("unresolved_flags") or []))
            for name, ign in (("as_run", ()), ("unsupported_does_not_block", ("unsupported",)), ("no_interpretation_flag_blocks", ("unsupported", "validation_rejected", "pending_confirmation"))):
                if firsts[name] is None and all(ok(p_, ign) for p_ in PERSONS):
                    firsts[name] = pr["k"]
        sens[did] = dict(firsts, n_presented=len(st["presented"]), first_by_collation=per_dialogue[did]["first_proposal_all_accept_by_collation"], first_private_all_met=per_dialogue[did]["first_proposal_private_all_met"])
        last = rounds[sorted(rounds, key=lambda x: int(x[5:]))[-1]]
        rec_final[did] = {p_: {"active_wishes": last["records_after"][p_]["active_wish_keys"], "held_wishes": last["records_after"][p_]["held_wish_keys"], "comparisons": last["records_after"][p_]["comparisons"],
                               "sufficiency": last["records_after"][p_]["sufficiency"], "floor": last["records_after"][p_].get("floor"), "emphasis": last["records_after"][p_].get("emphasis"),
                               "tolerance": last["records_after"][p_].get("tolerance"), "weights": last["records_after"][p_]["weights"], "lists": last["records_after"][p_]["lists"]} for p_ in PERSONS}
        for row in st["event_log"]["events"]:
            e = row["event"]
            if e.get("validation_rejected"):
                for r_ in e.get("rejected") or []:
                    for er in r_["errors"]:
                        code = er.split(":")[0]
                        rej["by_code"][code] = rej["by_code"].get(code, 0) + 1
                        if len(rej["examples"]) < 40:
                            rej["examples"].append({"dialogue": did, "utterance_id": row["utterance_id"], "error": er[:120]})
    out["termination_rule_sensitivity_posthoc"] = {"note": "事後の試算。実行時の規則（as_run）は、受容と同じ巡の発話に未対応・検証で止まった出力・確認待ちがあれば受容に数えない。"
                                                           "他の 2 つは、その印の一部または全部を無視した場合に、記録上の全員受容が成り立つ最初の案。実行時の判定・対話は変えていない", "by_dialogue": sens}
    out["records_at_end"] = rec_final
    out["validation_rejections"] = rej
    jdump(base / "evaluator_only" / "chain_summary.json", out)
    jdump(base / "evaluator_only" / "utterance_rows.json", utt_rows)
    print(json.dumps({k: out[k] for k in ("units", "iprime", "per_dialogue")} | {"priority_chain": {k: v for k, v in out["priority_chain"].items() if k != "examples_with_evidence"}, "cocreation": out["cocreation"]["counts"]}, ensure_ascii=False, indent=1))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["usage", "chain"])
    ap.add_argument("--run-id", default="pw-r2-20261215b")
    ap.add_argument("--base", default=None, help="無料確認の保存先で試す時だけ")
    a = ap.parse_args()
    {"usage": cmd_usage, "chain": cmd_chain}[a.cmd](a)


if __name__ == "__main__":
    main()


# ==================================================================================== 事後の確認: 本人役が述べた「個別のベンチの移動」が、その時点の候補集合にあったか・何位だったか（評価側だけ）
def requested_move_check(base, did, round_name, bench_id, west_only=True):
    """round_name の選択（その巡の発話の後の次案）で、bench_id を別の置き場へ移す 1 編集の候補と、それを含む 2 編集の候補の順位を調べる。
    候補集合は同じ生成で作り直し、保存した集合ハッシュと照合する。記録・重み・操作目標は実行時と同じ（確定イベントを再生）。"""
    e = R.env()
    st = load(Path(base) / "dialogues" / did / "state.json")
    rr = load(Path(base) / "dialogues" / did / "support" / "rounds" / f"{round_name}.json")["round"]
    k = int(round_name[5:])
    base_id, next_id = rr["base"], rr["next"]
    props = [p for p in st["proposals"] if int(p["proposal_id"][1:]) <= k]
    cx = ING.public_context(e["spec"], e["settings"], props)
    scene, ev = cx["scene"], cx["ev"]
    log = EventLog5.from_json(st["event_log"])
    upto = {u["utterance_id"] for u in st["utterances"] if int(u["round"][5:]) <= k}
    store = RecordStore6(PERSONS, e["settings"].get("store"))
    for row in log.rows:
        if row["utterance_id"] in upto:
            store.apply_event(row)
    base_state = SW.State.from_json(cx["props"][base_id]["state"])
    gen = e["settings"]["gen"]
    cands, meta = CG.generate(scene, base_state, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id)
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    og = store.op_goals_active(base_id)
    pms = {p: store.person_model(p, "A", base_id) for p in PERSONS}
    r = S5.score5(ev, cands, pms, og, base_cand, {"tie_rule": e["settings"]["tie_rule"]})
    slots = {s["id"]: s for s in e["spec"]["slots"]}
    W = scene.W
    b0 = base_state.objects[bench_id]

    def is_move(c, only=False):
        mv = [o for o in c["ops"] if o["op"] == "move_object" and o["id"] == bench_id and (not west_only or o["x"] < W / 2)]
        return bool(mv) and (len(c["ops"]) == 1 if only else True)
    single = sorted((x for x in r["rows"] if is_move(next(c for c in cands if c["cand_id"] == x["cand_id"]), True)), key=lambda x: x["rank"])
    by = {c["cand_id"]: c for c in cands}
    anymv = sorted((x for x in r["rows"] if is_move(by[x["cand_id"]])), key=lambda x: x["rank"])
    best = anymv[0] if anymv else None
    chosen = r["by_id"][r["chosen"]]
    out = {"dialogue": did, "round": round_name, "base": base_id, "next": next_id, "bench": {"id": bench_id, "x": b0["x"], "z": b0["z"], "slot": b0.get("slot")},
           "candidate_set": {"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "matches_saved": CA.candidate_set_hash(cands) == rr["candidates"]["set_hash"]},
           "chosen_as_run": {"cand_id": r["chosen"], "matches_saved": r["chosen"] == rr["selection"]["A"]["chosen"], "ops_text": rr["applied_by_mode"]["A"]["ops_text"], "F+M": chosen["total"], "U": {p: v["U"] for p, v in chosen["per_person"].items()}},
           "n_candidates_moving_this_bench_to_west": len(anymv), "n_single_edit_moves": len(single),
           "best_candidate_with_the_move": None if best is None else {"cand_id": best["cand_id"], "rank": best["rank"], "ops": [f"{o['op']}:{o.get('id')}→{o.get('slot')}" for o in by[best["cand_id"]]["ops"]], "F+M": best["total"],
                                                                      "U": {p: v["U"] for p, v in best["per_person"].items()}, "features": {kk: by[best["cand_id"]]["features"][kk] for kk in ("lawn_area", "event_area", "seats", "rest_seats", "bench_count")}},
           "best_single_edit_move": None if not single else {"cand_id": single[0]["cand_id"], "rank": single[0]["rank"], "to_slot": by[single[0]["cand_id"]]["ops"][0].get("slot"), "F+M": single[0]["total"],
                                                              "features": {kk: by[single[0]["cand_id"]]["features"][kk] for kk in ("lawn_area", "event_area", "seats", "rest_seats", "bench_count")}},
           "weights_A": {p: pms[p]["weights"] for p in PERSONS}, "op_goals_usable": [f"{g['person']}:{g['target']['item']}:{g.get('direction')}" for g in og if g["usable"]],
           "op_goals_unusable": [f"{g['person']}:{g['target'].get('item')}:{g.get('goal_type')}" for g in og if not g["usable"]],
           "reading": "移動の候補は候補集合にあるが、個別の物体を指した依頼は操作目標として使えない（保留）ので、選択の鍵に入らない。採点は、記録された評価できる希望（座席など）の満たされ方だけで決まる"}
    return out
