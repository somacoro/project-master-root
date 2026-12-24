"""pw-dev-v28 V28-5・V28-6: 予備（B 単独）の判定と、本比較（FH・B）の実行の記録。送信しない・認証情報を読まない。

  pilot    … 予備の終了後に、M1〜M8 を機械の照合と読み合わせの記録（protocol/evaluator_only/pilot_reading_v28.json）から判定し、本比較へ進めるかを残す。実の本比較の承認記録は、この記録が全て満たされた時だけ作れる
  mainrec  … 本比較の終了後（停止・未実行を含む）に、予定した 8 対話の実行・台帳・境界の記録を残す。方式の良し悪しは見ない
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v28 as M  # noqa: E402
import spatial_step2_pw_v28_eval as EV  # noqa: E402
import spatial_step2_pw_v28_ready as RD  # noqa: E402
import spatial_step2_pw_v28_real as RE  # noqa: E402
import spatial_step2_pw_v28_sim as SM  # noqa: E402

sys.argv = _ARGV
CT, V, PERSONS = SM.CT, M.V, SM.PERSONS
FILES = M.FILES + (__file__, RE.__file__, SM.__file__, EV.__file__)
reading_path = lambda unit: M.EVAL_PROT / f"{unit}_reading_v28.json"  # noqa: E731
COND_P = {"request": "■7", "prereg": "prereg_v28.json の pilot（M1〜M8）", "reading_format": {"persona": [{"utterance_id": "", "role_ok": True, "against_own_material": False, "note": ""}], "iprime": [{"utterance_id": "", "major": "なし か a・b・c", "minor": ["軽い読み落とし"], "note": ""}], "reader": "Claude（AI）"},
          "rule": "M3・M4 は、全ての発話の読み合わせの記録がなければ合格にしない。軽い読み落としは件数と影響を残し、合否に使わない。予備をやり直さない"}
COND_M = {"request": "■8", "prereg": "prereg_v28.json の main", "criteria": ["予定した 8 対話の全てに、完遂・技術的未完了・未実行のどれかが付く", "送信した試行・応答・精算・実台帳の行が 1 対 1 で、単位別と全体の上限の中にある", "保存物の走査に、説明できない一致がない", "実行した対話の順序が事前条件と同じ", "渡した本人役の図・説明が条件と同じ"], "not_criteria": "合意・改善・重みの変化・優先比較"}


def accounting(unit):
    """送信・応答・精算・実台帳の対応と費用。"""
    d, rid = RE.real_dir(unit), RE.RUN_IDS[unit]
    j, rp, raw = SM.rows(d / "ledgers/journal.jsonl"), SM.rows(d / "ledgers/responses.jsonl"), SM.rows(d / SM.CT24.RAW_REL24)
    led = [r for r in SM.rows(SM.REAL_LEDGER) if r.get("run_id") == rid]
    att = {}
    for r in j:
        if (r.get("attempt") or 0) >= 1:
            att.setdefault(f"{r['call_id']}:{r['attempt']}", {}).setdefault(r["status"], []).append(r)
    sent = {k for k, v in att.items() if "send_begin" in v}
    closed = {k for k, v in att.items() if "settled" in v or "billing_unknown" in v}
    ap = V.load(RE.approval_path(unit))
    start = SM.start_state()
    use, st = CT.ledger_use28(SM.REAL_LEDGER, start["rows"]), SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9)
    spent = sum(float(r.get("cost_usd") or 0) + float(r.get("cost_reserved_usd") or 0) for r in led)
    calls = {}
    for r in j:
        if r.get("status") == "send_begin":
            calls.setdefault(r["role"], set()).add(r["call_id"])
    lim = CT.UNIT_LIMITS28[unit]
    out = {"run_id": rid, "n_sent": len(sent), "n_closed": len(closed), "n_settled": sum(1 for v in att.values() if "settled" in v), "n_responses_saved": len(rp), "n_raw_saved": len(raw), "n_ledger_rows": len(led), "billing_unknown": sum(1 for v in att.values() if "billing_unknown" in v),
           "invalid_or_empty": sum(1 for v in att.values() for k in v if k in ("invalid_output", "no_output")), "sent_twice": sum(1 for v in att.values() if len(v.get("send_begin", [])) > 1), "retried_calls": sorted({k.split(":")[0] for k in sent if k.endswith(":2")}).__len__(), "logical_calls": {r: len(x) for r, x in calls.items()},
           "unit_usd": round(spent, 8), "ledger_now": {"rows": st["rows"], "usd": st["usd"], "sha256": st["sha256"]}, "since_start": {k: v for k, v in use.items()}, "rows_at_approval": ap["ledger_rows_at_approval"], "usd_at_approval": ap["ledger_at_approval_usd"], "service_tiers": sorted({str(r.get("service_tier")) for v in att.values() for r in v.get("settled", [])}),
           "response_models": sorted({str(r.get("response_model")) for v in att.values() for r in v.get("settled", [])}), "bound_exceeded": sum(1 for v in att.values() for r in v.get("settled", []) if r.get("bound_exceeded"))}
    ck = {"sent_equals_closed": sent == closed, "ledger_one_to_one": sorted(r["attempt_id"] for r in led) == sorted(closed), "start_prefix_unchanged": SM.S17.prefix_state(SM.REAL_LEDGER, start["rows"])["sha256"] == start["sha256"], "only_this_request": set(use["runs"]) <= set(RE.RUN_IDS.values()),
          "within_unit_cap": spent <= lim["approved_usd"] + 1e-9 and len(sent) <= lim["max_attempts"] and all(len(x) <= lim["logical_calls"].get(r, 0) for r, x in calls.items()), "within_global": use["usd"] <= CT.GLOBAL28["cap_usd"] + 1e-9 and use["attempts"] <= CT.GLOBAL28["max_attempts"], "no_double_send": out["sent_twice"] == 0,
          "standard_tier": set(out["service_tiers"]) <= {"default"}, "bounds_kept": out["bound_exceeded"] == 0, "global_total_matches": abs(st["usd"] - start["usd"] - use["usd"]) < 1e-6}
    return dict(out, checks=ck, ok=all(ck.values()))


def persona_inputs(unit):
    """本人役の全ての本文で、自分の図が条件と同じか、公開の配置図が 1 枚付くか、本文の人物が合うか。"""
    d, bad, n = RE.real_dir(unit), [], 0
    cond = V.load(d / "run_conditions.json")
    dl = cond.get("dialogues") or cond["conditions"]["dialogues"]
    for name, ms in RE.PLANS[unit]:
        for m in ms:
            if not (d / "states" / f"{name}_{m}_state.json").exists():
                continue
            for k, b in SM.persona_bodies28(d, name, m).items():
                p, n = k.split("-")[1], n + 1
                if b["own_figure_sha"] != dl[name]["persons"][p]["figure_sha256"] or b["n_images"] != 2 or b["persona_id"] != p:
                    bad.append([name, m, k])
    s = RE.build(unit)
    same = {x: {p: SM.CT22.persona_row22(dl[x]["persons"][p]["group"], s.mat[x][0][p]) == dl[x]["persons"][p] for p in PERSONS} for x, _ in s.plan}
    return {"n_bodies": n, "mismatch": bad, "materials_same_as_condition": same, "ok": n > 0 and not bad and all(v for x in same.values() for v in x.values())}


def main_estimate(pilot_usd, n_attempts):
    """予備の実績を入れた本比較の見込み。1 試行あたりの費用は巡が進むほど増えるので、10 試行の見込み（条件の見積り）と、予備の実績を 10 試行に伸ばした値の高い方を使う。"""
    r = V.load(M.latest(RE.READY["pilot"]))["estimate"]
    per10 = max(RD.PRIOR["B_10_attempts_usd"], pilot_usd * (10 / max(1, n_attempts)) ** 1.0)
    main = round(max(r["unit_usd"]["main"], 4 * (per10 + RD.PRIOR["FH_pair_extra_usd"])), 4)
    return {"unit_usd": {"pilot": round(pilot_usd, 6), "main": main}, "total_usd": round(pilot_usd + main, 4), "b_10_attempts_usd": round(per10, 4), "rule": "条件の見積りと、予備の 1 試行あたりの実績を 10 試行に伸ばした値の高い方＋FH の追加分、× 4 組"}


def cmd_pilot(a):
    M.conditions("V28-5_pilot", COND_P)
    d = RE.real_dir("pilot")
    res, ac = V.load(d / "campaign_result.json"), accounting("pilot")
    ev_p = M.latest(M.RUN28 / "v5" / "pilot_eval.json")
    ev = V.load(ev_p) if ev_p else None
    rd = V.load(reading_path("pilot")) if reading_path("pilot").exists() else None
    if ev is None or rd is None:
        raise SystemExit("evalfix → evaluate --unit pilot と、読み合わせの記録がまだない")
    import spatial_step2_pw_v28_end as EN_
    with M.Unit("V28-5_pilot", files=FILES, impl_files=("python-backend/analysis/spatial_step2_pw_v28_after.py",), implemented="予備の判定（台帳・本人役の入力・読み合わせ・評価の接続）と、本比較の見込み") as u:
        name = "N1x3_p1|B"
        x, st = ev["dialogues"][name], SM.state_of(d, "N1x3_p1", "B")
        uids = {q["utterance_id"] for q in st["utterances"] if q.get("text")}
        ats = [y for y in ev["attempts"] if y["dialogue"] == name]
        val = [y for y in ats if y["valid"]]
        inp, scan, sc = persona_inputs("pilot"), RE.build("pilot", V.load(RE.approval_path("pilot"))).saved_scan(), EN_.final_scan("pilot")
        est = main_estimate(ac["unit_usd"], len(ats))
        reacted = [y for y in val if (y["match"]["presented"], y["match"]["reaction"]) == (EV.MT.OK, EV.MT.OK)] if val else []
        full_p, full_i = {r["utterance_id"] for r in rd["persona"]} >= uids, {r["utterance_id"] for r in rd["iprime"]} >= uids
        m = {"M1": res.get("halted") is None and not res["not_started"] and (st.get("terminated") or {}).get("reason") in EV.OK_ENDS and x["termination_consistent"] and x["status"] == "技術的に完遂",
             "M2": bool(val) and all((y["match"] or {}).get("overall") != EV.MT.NG for y in ats) and bool(reacted), "M3": inp["ok"] and full_p and all(r["role_ok"] and not r["against_own_material"] for r in rd["persona"]),
             "M4": full_i and all(r["major"] in (None, "なし") for r in rd["iprime"]) and not x["seen_mismatches"], "M5": all(ev["checks"].values()) and bool(ev["opening_wishes"]), "M6": scan["ok"] and scan["n_unexplained"] == 0 and sc["ok"],
             "M7": ac["ok"] and ac["billing_unknown"] == 0, "M8": est["unit_usd"]["main"] <= 24.0 and est["total_usd"] < 30.0}
        P = V.load(M.PROT / "prereg_v28.json")["pilot"]["pass_criteria"]
        crit = {f"{k}: {t}": bool(m[k.split(" ")[0]]) for k, t in P.items()}
        s = RE.build("main")
        out = {"all_ok": all(m.values()) and len(m) == 8, "design_sha256": {"main": s.design["design_sha256"]}, "implementation_version": s.cond["identity"]["implementation_version"], "ledger": ac["ledger_now"], "estimate": est, "accounting": ac, "persona_inputs": inp,
               "scan": {k: v for k, v in scan.items() if k != "unexplained"}, "u10": {k: sc[k] for k in ("v28_out", "v28_code", "n_unknown", "ok")}, "terminated": st["terminated"], "n_attempts": len(ats), "n_valid": len(val), "n_valid_with_reaction": len(reacted), "reading_counts": {"n_utterances": len(uids), "persona_problems": sum(1 for r in rd["persona"] if not r["role_ok"] or r["against_own_material"]), "major": sum(1 for r in rd["iprime"] if r["major"] not in (None, "なし")), "minor": sum(len(r.get("minor") or []) for r in rd["iprime"])},
               "reading_file_sha16": M.file_sha16(reading_path("pilot")), "evaluation_checks": ev["checks"], "evaluation_file": {"name": ev_p.name, "sha16": M.file_sha16(ev_p)}, "cost_time": ev.get("cost_time"), "transition": "本比較へ進む" if all(m.values()) else "本比較に進まない"}
        u.criteria = crit
        u.save("v5/v5_pilot.json", M.head("V28-5_pilot", "pilot_and_transition", FILES, criteria=crit, **out))
        u.findings = [f"終了 {st['terminated']}、試行 {len(ats)}、有効案 {len(val)}、費用 {ac['unit_usd']:.4f} 米ドル、軽い読み落とし {out['reading_counts']['minor']} 件", f"本比較の見込み {est['unit_usd']['main']} 米ドル、判定: {out['transition']}"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("transition", "estimate", "accounting", "persona_inputs", "scan", "u10")}, ensure_ascii=False, default=str)[:4000])


def cmd_mainrec(a):
    M.conditions("V28-6_main", COND_M)
    d, plan = RE.real_dir("main"), RE.PLANS["main"]
    res, ac = V.load(d / "campaign_result.json"), accounting("main")
    with M.Unit("V28-6_main", files=FILES, impl_files=("python-backend/analysis/spatial_step2_pw_v28_after.py",), implemented="本比較 8 対話の実行・台帳・境界の記録") as u:
        names = [f"{x}|{m}" for x, ms in plan for m in ms]
        fr = {}
        for n in names:
            x, m = n.split("|")
            st = SM.state_of(d, x, m)
            c = None if st is None else EV.EV.completion23(st, PERSONS)
            fr[n] = {"status": "未実行" if st is None else "技術的に完遂" if c["technical_completion"] else "技術的に未完了", "terminated": None if st is None else st.get("terminated"), "n_attempts": 0 if st is None else len(st["attempt_log"]), "n_valid": 0 if st is None else sum(1 for y in st["attempt_log"] if y["valid"]), "completion": c}
        scan, inp = RE.build("main", V.load(RE.approval_path("main"))).saved_scan(), persona_inputs("main")
        first = []
        for r in SM.rows(d / "ledgers/journal.jsonl"):
            if r.get("status") == "send_begin":
                k = f"{r['dialogue']}|{r['method']}"
                if k not in first and r["method"] != "shared":
                    first.append(k)
        c = COND_M["criteria"]
        crit = {c[0]: len(fr) == 8 and all(v["status"] for v in fr.values()), c[1]: ac["ok"], c[2]: scan["ok"] and scan["n_unexplained"] == 0, c[3]: first == [n for n in names if n in first], c[4]: inp["ok"]}
        u.criteria = crit
        u.save("v6/v6_main.json", M.head("V28-6_main", "main_run_record", FILES, criteria=crit, frames=fr, campaign={k: res.get(k) for k in ("halted", "not_started", "opened", "stage", "totals", "recover")}, accounting=ac, persona_inputs=inp, scan={k: v for k, v in scan.items() if k != "unexplained"}, cost_time=EV.cost_time(d, plan), run_time=SM.rows(d / "run_time.jsonl")))
        n = {s: sum(1 for v in fr.values() if v["status"] == s) for s in ("技術的に完遂", "技術的に未完了", "未実行")}
        u.findings = [f"予定 8 対話: {n}。費用 {ac['unit_usd']:.4f} 米ドル、課金不明 {ac['billing_unknown']} 件"]
    M.show(crit)
    print(json.dumps({"frames": {k: [v["status"], (v["terminated"] or {}).get("reason"), v["n_attempts"]] for k, v in fr.items()}, "accounting": ac}, ensure_ascii=False, default=str)[:3500])


COMMANDS = {"pilot": cmd_pilot, "mainrec": cmd_mainrec}
