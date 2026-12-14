"""pw-dev-v5: I′ 診断の事後の探索的な集計（python analysis/spatial_step2_pw_v5_posthoc.py）。（事前固定の採点規則にない数え方）と、使用量・費用・台帳の照合。保存済みの応答と台帳を読むだけ（送信しない）。
出力: v5/iprime3/runs/<run>/evaluator_only/posthoc_extras.json, v5/iprime3/runs/<run>/usage_and_ledger.json
"""
import json
import os
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.chdir(HERE.parent)
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
sys.argv = ["x"]
import spatial_step2_pw_v5 as V5  # noqa: E402
import spatial_step2_pw_v5_cases as CS  # noqa: E402

RUN = "pw-i3-20261215a"
base = V5.D_RUNS / RUN
by = V5.load(base / "evaluator_only" / "score_by_call.json")
cases = {c["key"]: c for c in CS.all_cases()}
gp = V5.load(V5.D_EVAL / "gold_path_check.json")["by_case"]
first = {k[:-2]: r for k, r in by.items() if k.endswith("#1")}
second = {k[:-2]: r for k, r in by.items() if k.endswith("#2")}


def active(cmp_list):
    return sorted(c for c in (cmp_list or []) if c.endswith(":active"))


# 1) 継続的な重み更新: 使うべきでない発話で使ったか・使うべき発話で落としたか
persist = {"no_persistent_expected": [], "wrongly_persisted": [], "persistent_expected": [], "missed_persistent": [], "reversed_persistent": []}
for k, r in first.items():
    c = cases[k]
    if "cmp" not in c["expect"] or r["status"] == "not_run":
        continue
    g = active(gp[k]["primary"]["outcome"]["cmp"])
    exp = active(c["expect"]["cmp"])
    got = active(r["outcome"]["cmp"])
    alt_ok = r["state_ok"] not in (None, "primary")
    if c.get("ctx") == "LS2" and c["speaker"] == "PA":
        new_exp, new_got = sorted(set(exp) - {"lawn_area>seats:active"}), sorted(set(got) - {"lawn_area>seats:active"})
    else:
        new_exp, new_got = exp, got
    if not new_exp:
        persist["no_persistent_expected"].append(k)
        if new_got and not alt_ok:
            persist["wrongly_persisted"].append({"case": k, "got": new_got, "form": c.get("form")})
    else:
        persist["persistent_expected"].append(k)
        if not new_got and not alt_ok:
            persist["missed_persistent"].append({"case": k, "expected": new_exp})
        elif new_got and new_got != new_exp:
            persist["reversed_persistent"].append({"case": k, "expected": new_exp, "got": new_got})
persist_sum = {k: (len(v) if k.endswith("expected") else v) for k, v in persist.items()}

# 2) 保留すべき発話の扱い（未確定・未対応を実行に変えたか／実行できる依頼を過剰に保留したか）
hold = {"should_hold": [], "correct_hold": [], "executed_instead": [], "dropped_silently": [], "should_execute": [], "executed": [], "over_held": [], "not_extracted": []}
for k, r in first.items():
    c, e = cases[k], cases[k]["expect"]
    if r["status"] == "not_run":
        continue
    o = r["outcome"]
    sh = e.get("n_goals_held") == 1 or e.get("d_unsup") == 1 or e.get("d_clar") == 1 or bool(e.get("held")) or any("unresolved:*" in w for w in e.get("wishes", []) if w not in (CS.W_PB2,)) and c["ctx"] != "LS2"
    if sh:
        hold["should_hold"].append(k)
        executed = bool(o.get("goals_now")) and not e.get("goals_now")
        kept = bool(o.get("n_goals_held") or o.get("d_unsup") or o.get("d_clar") or o.get("held") or any("unresolved:*" in w for w in o.get("wishes", [])))
        (hold["executed_instead"] if executed else hold["correct_hold"] if kept else hold["dropped_silently"]).append(k)
    elif e.get("goals_now"):
        hold["should_execute"].append(k)
        if o.get("goals_now") == e["goals_now"]:
            hold["executed"].append(k)
        elif o.get("n_goals_held") or o.get("d_clar") or o.get("d_unsup"):
            hold["over_held"].append(k)
        else:
            hold["not_extracted"].append(k)
hold_sum = {k: (len(v) if k in ("should_hold", "should_execute") else v) for k, v in hold.items()}

# 3) 反復: 1回目と2回目の両方で同じ誤り・片方だけの誤り
rep = {"both_acceptable": 0, "both_not_acceptable": [], "only_first_not": [], "only_second_not": [], "both_state_ok": 0, "both_state_not_ok": [], "only_first_state_not": [], "only_second_state_not": []}
for k, r1 in first.items():
    r2 = second.get(k)
    if r2 is None or r1["status"] != "ok" or r2["status"] != "ok":
        continue
    a1, a2 = r1["evidence_score"]["acceptable"], r2["evidence_score"]["acceptable"]
    s1, s2 = bool(r1["state_ok"]), bool(r2["state_ok"])
    if a1 and a2:
        rep["both_acceptable"] += 1
    elif not a1 and not a2:
        rep["both_not_acceptable"].append(k)
    elif not a1:
        rep["only_first_not"].append(k)
    else:
        rep["only_second_not"].append(k)
    if s1 and s2:
        rep["both_state_ok"] += 1
    elif not s1 and not s2:
        rep["both_state_not_ok"].append(k)
    elif not s1:
        rep["only_first_state_not"].append(k)
    else:
        rep["only_second_state_not"].append(k)

# 4) 不一致の一覧（1回目）: 証拠・状態・段
rows = []
for k, r in sorted(first.items()):
    if r["status"] != "ok":
        rows.append({"case": k, "status": r["status"], "error_stage": r.get("error_stage")})
        continue
    es = r["evidence_score"]
    if es["acceptable"] and r["state_ok"]:
        continue
    rows.append({"case": k, "set": r["set"], "group": r.get("group"), "text": cases[k]["text"], "error_stage": r["error_stage"], "evidence_acceptable": es["acceptable"], "interpretation": es["interpretation"],
                 "missing": es["n_missing"], "extra_types": es["extra_types"], "forbidden_types": es["forbidden_types"], "type_errors": es["type_errors"], "field_errors": es["field_errors"],
                 "validation_errors": r["validation"]["errors"], "state_ok": r["state_ok"], "state_mismatch": r["state_mismatch_vs_primary"], "differs": {a: b for a, b in r["differs"].items() if b},
                 "pred": [{kk: e.get(kk) for kk in ("type", "item", "direction", "persistence", "comparison", "quantity", "proposal_ref", "object_id_text") if e.get(kk) is not None} | {"scope": (e.get("scope") or {}).get("type")}
                          for e in r["evidence"] if isinstance(e, dict)]})
extras = {"note": "事後の探索的な集計。事前固定の採点規則（design.json の scoring_rules）にない数え方で、結果を見た後に定義した。新規発話は1回目、既存30発話は各1回",
          "persistent_weight_update": persist_sum, "hold_handling": hold_sum, "repeat_error_pattern": rep, "not_ok_rows_first": rows,
          "n_types_extracted_first": {}, "optional_extracted_first": {k: r["evidence_score"]["optional_types"] for k, r in first.items() if r["status"] == "ok" and r["evidence_score"]["optional_types"]}}
tc = {}
for r in first.values():
    for e in r.get("evidence") or []:
        if isinstance(e, dict):
            tc[e.get("type")] = tc.get(e.get("type"), 0) + 1
extras["n_types_extracted_first"] = dict(sorted(tc.items(), key=lambda x: -x[1]))
V5.jdump(base / "evaluator_only" / "posthoc_extras.json", extras)

# 5) 使用量・費用・台帳
from plaza_backend.config import ledger_path, load_config  # noqa: E402
from plaza_backend.llm_client import Ledger  # noqa: E402
cfg = load_config()
led = Ledger(ledger_path(cfg), cfg["api"])
recs = led.records()
mine = [r for r in recs if r.get("run_id") == RUN]
ap = V5.load(V5.D_PROTO / f"approval_i3_{RUN}.json")
bud = V5.load(base / "budget" / "budget_state.json")
rr = V5.load(base / "run_result.json")
logs = [json.loads(l) for l in open(base / "support" / "calls.jsonl", encoding="utf-8")]
pt = [r.get("prompt_tokens") or 0 for r in mine]
ct = [r.get("completion_tokens") or 0 for r in mine]
rt = [r.get("reasoning_tokens") or 0 for r in mine]
cached = [r.get("cached_tokens") or 0 for r in mine]
lat = [r.get("latency_ms") or 0 for r in mine]
ub = [r.get("est_input_tokens") or 0 for r in mine]
cost = round(sum((r.get("cost_usd") or 0) for r in mine), 6)
cost_std = round(sum((r.get("cost_usd_standard_rate") or 0) for r in mine), 6)
cached_cost = round(sum(((r.get("prompt_tokens") or 0) - (r.get("cached_tokens") or 0)) * 2.0 / 1e6 + (r.get("cached_tokens") or 0) * 0.10 / 1e6 + (r.get("completion_tokens") or 0) * 10 / 1e6 for r in mine), 6)
ts = sorted(r["ts"] for r in mine)
outs = sorted((base / "support" / "outputs").glob("*.json"))
fc = {}
for f in outs:
    o = V5.load(f)
    fc[o["failure_class"]] = fc.get(o["failure_class"], 0) + 1
usage = {"run_id": RUN, "logical_calls": len(outs), "attempts": len(mine), "retries": len(mine) - len(outs), "failure_classes": fc, "statuses": {s: sum(1 for r in mine if r.get("status") == s) for s in sorted({r.get("status") for r in mine})},
         "finish_reasons": {s: sum(1 for r in mine if r.get("finish_reason") == s) for s in sorted({str(r.get("finish_reason")) for r in mine})}, "response_models": sorted({str(r.get("response_model")) for r in mine}),
         "prompt_tokens": {"sum": sum(pt), "mean": round(statistics.mean(pt), 1), "min": min(pt), "max": max(pt)}, "completion_tokens": {"sum": sum(ct), "mean": round(statistics.mean(ct), 1), "min": min(ct), "max": max(ct)},
         "reasoning_tokens": {"sum": sum(rt), "mean": round(statistics.mean(rt), 1), "max": max(rt)}, "cached_tokens": {"sum": sum(cached), "n_calls_with_cache_read": sum(1 for x in cached if x)},
         "prompt_over_upper_bound_ratio": {"median": round(statistics.median(p / u for p, u in zip(pt, ub) if u), 4), "max": round(max(p / u for p, u in zip(pt, ub) if u), 4)},
         "latency_ms": {"median": round(statistics.median(lat)), "max": round(max(lat))}, "first_ts": ts[0], "last_ts": ts[-1], "elapsed_sec_run_core": rr.get("elapsed_sec"),
         "cost_usd_conservative_rule": cost, "cost_usd_standard_rate_no_cache_discount": cost_std, "cost_usd_if_cache_read_discount_applied": cached_cost,
         "cost_note": "台帳と停止判定は、入力を全て 30 分キャッシュ書き込み単価 $2.50/1M で数える保守的な額。実請求は、標準入力 $2.00・キャッシュ読み取り $0.10 の適用で、これ以下になる見込み（実請求の明細は確認していない）",
         "held_usd": bud["held_usd"], "budget_spent_usd": round(bud["spent_usd"], 6), "budget_attempts": bud["attempts"], "budget_output_tokens": bud["output_tokens"], "stopped": bud["stopped"],
         "caps": {"approved_usd": ap["approved_usd"], "max_attempts": ap["max_attempts"], "max_output_tokens_total": ap["max_output_tokens_total"]},
         "ledger": {"at_approval_usd": ap["ledger_at_approval_usd"], "rows_at_approval": ap["ledger_rows_at_approval"], "total_after_usd": round(led.totals()["cost_usd"], 6), "rows_after": len(recs),
                    "rows_for_run": len(mine), "diff_usd": round(led.totals()["cost_usd"] - ap["ledger_at_approval_usd"], 6), "diff_rows": len(recs) - ap["ledger_rows_at_approval"],
                    "other_runs_added_since_approval": sorted({str(r.get("run_id")) for r in recs[ap["ledger_rows_at_approval"]:]} - {RUN})},
         "reconciliation": {"ledger_rows_equal_attempts": len(mine) == bud["attempts"] == len(logs), "ledger_cost_equals_budget_spent": abs(cost - bud["spent_usd"]) < 1e-6,
                            "ledger_diff_equals_run_cost": abs((led.totals()["cost_usd"] - ap["ledger_at_approval_usd"]) - cost) < 1e-6, "unique_attempt_ids": len({r["attempt_id"] for r in mine}) == len(mine),
                            "unique_request_per_logical_call": len({(r["item_id"], r["attempt"]) for r in mine}) == len(mine), "no_open_reservations": not bud["open"],
                            "within_caps": cost <= ap["approved_usd"] and bud["attempts"] <= ap["max_attempts"] and bud["output_tokens"] <= ap["max_output_tokens_total"]},
         "payload_audit_of_sent_requests": {"n": len(logs), "problems": sum(len(V5.audit_user(json.loads(l["request"]["messages"][1]["content"]))) for l in logs),
                                            "system_prompt_identical": all(l["request"]["messages"][0]["content"] == V5.I3.SYSTEM_PROMPT for l in logs),
                                            "models": sorted({l["request"]["model"] for l in logs}), "reasoning_effort": sorted({l["request"].get("reasoning_effort") for l in logs}),
                                            "max_completion_tokens": sorted({l["request"].get("max_completion_tokens") for l in logs}), "n_messages": sorted({len(l["request"]["messages"]) for l in logs}),
                                            "secret_like_strings": sum(1 for l in logs if "sk-" in json.dumps(l) or "Bearer " in json.dumps(l))}}
V5.jdump(base / "usage_and_ledger.json", usage)
print(json.dumps({k: usage[k] for k in ("logical_calls", "attempts", "retries", "failure_classes", "prompt_tokens", "completion_tokens", "reasoning_tokens", "cached_tokens", "cost_usd_conservative_rule",
                                         "cost_usd_standard_rate_no_cache_discount", "cost_usd_if_cache_read_discount_applied", "latency_ms", "elapsed_sec_run_core", "ledger", "reconciliation", "payload_audit_of_sent_requests")}, ensure_ascii=False, indent=1))
print(json.dumps({"persist": persist_sum, "hold": hold_sum, "rep": rep, "types": extras["n_types_extracted_first"]}, ensure_ascii=False, indent=1))
