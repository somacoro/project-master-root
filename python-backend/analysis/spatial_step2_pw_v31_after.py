"""実対話の後の照合（送信しない）。台帳・上限・本文の対応・走査と、第 2 対話へ移る条件の判定（pw-dev-v31）。spatial_step2_pw_v29_after.py から analysis/spatial_step2_pw_v31_gen.py で機械的に作った（直接は編集しない。v29 は変えていない）。

差: 第 2 対話へ移る条件から、日時と速報の条件を除き、保存物の揃い方と、保存した採点・第一候補の再現を足した。受容・比較・重みの更新・配置の変化は条件に入れない
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_after.py account <d5|d3>      … 送信・応答・精算・実台帳の対応 → v5/account_<単位>.json
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_after.py transition            … 1 班×3 班へ移る条件 → v5/v5_d5.json（結果の良し悪しは条件に入れない）
"""
import hashlib
import json
import os
import sys
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import spatial_step2_pw_v31_compare as CM  # noqa: E402
import spatial_step2_pw_v31_integ as IG  # noqa: E402
import spatial_step2_pw_v31_lib as M  # noqa: E402
import spatial_step2_pw_v31_real as RE  # noqa: E402
import spatial_step2_pw_v31_sim as SM  # noqa: E402

sys.argv = _A
V, CT = M.V, SM.CT
NATURAL_ENDS = ("all_explicit_accept", "consecutive_no_layout_attempts", "max_proposals_after_final_reaction")


def core_sha(design):
    """設計のうち、第 1 対話の使用量に応じて変わる欄（通算の prior・残りの課金不明の件数）を除いた部分のハッシュ。第 2 対話の設計の本体のハッシュは、第 1 対話の後に必ず変わる。"""
    d = json.loads(json.dumps({k: v for k, v in design.items() if k not in ("conditions_sha256", "design_sha256")}, default=str))

    def strip(x):
        if isinstance(x, dict):
            return {k: strip(v) for k, v in x.items() if k not in ("prior", "max_billing_unknown")}
        return [strip(v) for v in x] if isinstance(x, list) else x
    return hashlib.sha256(json.dumps(strip(d), ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def accounting(unit):
    d, rid = RE.real_dir(unit), RE.RUN_IDS[unit]
    j, rp, raw = SM.rows(d / "ledgers/journal.jsonl"), SM.rows(d / "ledgers/responses.jsonl"), SM.rows(d / SM.CT24.RAW_REL24)
    led = [r for r in SM.rows(SM.REAL_LEDGER) if r.get("run_id") == rid]
    att, calls = {}, {}
    for r in j:
        if (r.get("attempt") or 0) >= 1:
            att.setdefault(f"{r['call_id']}:{r['attempt']}", {}).setdefault(r["status"], []).append(r)
        if r.get("status") == "send_begin":
            calls.setdefault(r["role"], set()).add(r["call_id"])
    sent, closed = {k for k, v in att.items() if "send_begin" in v}, {k for k, v in att.items() if "settled" in v or "billing_unknown" in v}
    ap, start, lim = V.load(RE.approval_path(unit)), SM.start_state(), CT.UNIT_LIMITS31[unit]
    use, st = CT.ledger_use31(SM.REAL_LEDGER, start["rows"]), SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9)
    spent = sum(float(r.get("cost_usd") or 0) + float(r.get("cost_reserved_usd") or 0) for r in led)
    settled = [r for v in att.values() for r in v.get("settled", [])]
    by_role = {}
    for r in settled:
        x = by_role.setdefault(r.get("role"), {"n": 0, "usd": 0.0, "in": 0, "cached": 0, "out": 0, "reasoning": 0, "max_out": 0})
        x["n"] += 1
        x["usd"] = round(x["usd"] + float(r.get("settled_usd") or 0), 8)
        for a, b in (("in", "prompt_tokens"), ("cached", "cached_tokens"), ("out", "completion_tokens"), ("reasoning", "reasoning_tokens")):
            x[a] += int(r.get(b) or 0)
        x["max_out"] = max(x["max_out"], int(r.get("completion_tokens") or 0))
    out = {"run_id": rid, "at": M.now(), "n_sent": len(sent), "n_closed": len(closed), "n_settled": sum(1 for v in att.values() if "settled" in v), "n_responses_saved": len(rp), "n_raw_saved": len(raw), "n_ledger_rows": len(led), "billing_unknown": sum(1 for v in att.values() if "billing_unknown" in v),
           "invalid_or_empty": sum(1 for v in att.values() for k in v if k in ("invalid_output", "no_output")), "sent_twice": sum(1 for v in att.values() if len(v.get("send_begin", [])) > 1), "retried_calls": len({k.split(":")[0] for k in sent if k.endswith(":2")}), "logical_calls": {r: len(x) for r, x in calls.items()}, "by_role": by_role,
           "unit_usd": round(spent, 8), "ledger_now": {"rows": st["rows"], "usd": st["usd"], "sha256": st["sha256"]}, "since_start": use, "rows_at_approval": ap["ledger_rows_at_approval"], "service_tiers": sorted({str(r.get("service_tier")) for r in settled}), "response_models": sorted({str(r.get("response_model")) for r in settled}),
           "bound_exceeded": sum(1 for r in settled if r.get("bound_exceeded")), "journal_status": {s: sum(1 for r in j if r.get("status") == s) for s in sorted({r.get("status") for r in j if r.get("status")})}}
    ck = {"sent_equals_closed": sent == closed, "ledger_one_to_one": sorted(r["attempt_id"] for r in led) == sorted(closed), "start_prefix_unchanged": SM.S17.prefix_state(SM.REAL_LEDGER, start["rows"])["sha256"] == start["sha256"], "only_this_request": set(use["runs"]) <= set(RE.RUN_IDS.values()),
          "within_unit_cap": spent <= lim["approved_usd"] + 1e-9 and len(sent) <= lim["max_attempts"] and all(len(x) <= lim["logical_calls"].get(r, 0) for r, x in calls.items()), "within_global": use["usd"] <= CT.GLOBAL31["cap_usd"] + 1e-9 and use["attempts"] <= CT.GLOBAL31["max_attempts"], "no_double_send": out["sent_twice"] == 0,
          "standard_tier": set(out["service_tiers"]) <= {"default"}, "bounds_kept": out["bound_exceeded"] == 0, "global_total_matches": abs(st["usd"] - start["usd"] - use["usd"]) < 1e-6}
    return dict(out, checks=ck, ok=all(ck.values()))


def transition():
    d = RE.real_dir("d5")
    name = RE.PLANS["d5"][0][0]
    st, res, ac = SM.state_of(d, name, "B"), V.load(d / "campaign_result.json"), accounting("d5")
    sc = RE.build("d5", V.load(RE.approval_path("d5"))).saved_scan()
    h = IG.histories(d, name)
    ready = V.load(M.latest(RE.READY["d5"]))
    s, rp = RE.build("d3"), CM.reproduce(d, name)
    ck = {"第 1 対話が決めた終わり方まで進み、停止の記録がない": (st["terminated"] or {}).get("reason") in NATURAL_ENDS and res.get("halted") is None and not res["not_started"] and not (d / "halt.json").exists(),
          "台帳・送信・精算の照合が全て合い、課金不明が 0": ac["ok"] and ac["billing_unknown"] == 0,
          "保存物の走査と、本文の公開履歴の照合が合格": sc["ok"] and not sc["priority_key_hits"] and h["P"][1] == h["I"][1] == h["priority_ok"][1] == 0,
          "全ての試行に、状態・採点表・配置図が揃う": rp["complete"],
          "保存した採点と第一候補を、保存物から再現できる": rp["ok"],
          "実装・設定が第 1 対話と同じ": ready["implementation_version"] == s.cond["identity"]["implementation_version"] and ready["design_core_sha256"]["d3"] == core_sha(s.design)}
    unit = max(ready["estimate"]["unit_usd"]["d3"], round(ac["unit_usd"] * 6 / max(1, len(st["proposals"])), 4))
    est = {"unit_usd": {"d5": ac["unit_usd"], "d3": unit}, "total_usd": round(ac["unit_usd"] + unit, 4), "rule": "開始前の見込みと、第 1 対話の 1 提案あたりの実績を 6 提案に伸ばした値の高い方"}
    ck["見込みが上限の中"] = unit <= 4.0 and est["total_usd"] < 30
    out = {"at": M.now(), "all_ok": all(ck.values()), "criteria": ck, "design_sha256": {"d3": s.design["design_sha256"]}, "official_checked_on": ready.get("official_checked_on"), "implementation_version": s.cond["identity"]["implementation_version"], "ledger": ac["ledger_now"], "estimate": est, "accounting": ac, "scan": {k: v for k, v in sc.items() if k != "unexplained"}, "histories": h,
           "terminated": st["terminated"], "reproduction": {k: rp[k] for k in ("complete", "ok", "n")}, "note": "受容・比較の有無・重みの更新・配置の変化は、移行の判定に使っていない"}
    p = M.save("v5/v5_d5.json", out)
    for k, v in ck.items():
        print("OK " if v else "NG ", k)
    print(p.name, out["all_ok"], json.dumps(est, ensure_ascii=False))


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "account" and a[1] in RE.RUN_IDS:
        r_ = accounting(a[1])
        M.save(f"v5/account_{a[1]}.json", r_)
        print(json.dumps({k: r_[k] for k in ("ok", "checks", "n_sent", "unit_usd", "billing_unknown", "invalid_or_empty", "retried_calls", "logical_calls", "by_role", "ledger_now", "service_tiers", "response_models", "journal_status")}, ensure_ascii=False, default=str))
    elif a == ["transition"]:
        transition()
    else:
        raise SystemExit(__doc__)
