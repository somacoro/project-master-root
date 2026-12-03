"""v15 の独立予備評価（新しい利用者役 8 人 × 未見の配置 3、固定履歴）。版: nextver-prelim-v1（2026-12-03 深夜）

手順（結果を見る前に固定）:
1. 履歴の作成: analysis/nextver_persona.py を条件 no_preference（N）で 24 対話。編集側は SessionServiceEval（暫定版 v3＋B0）で、
   各選択の直前の A・B 共通の入力と、その時点までの観測から作った状態が events.jsonl の eval_snapshot に残る（追加の API なし）。
2. 機会の表（opportunities）: 予定の全対話 × 課題 2 について、利用者役の最初の委任（dist_persona_metrics の deleg-id-v1）を同定する。
   到達・誤解釈・確認・技術的失敗・未到達・区間未定義を、予定表から落とさずに残す。到達した機会だけ、記録の入力と状態を付ける。
   表は A／B の選択の前に保存し、ハッシュを凍結の記録に残す（履歴は作り直さない）。
3. A／B の選択: 到達した機会で、同じ入力に A（状態欄 null）と B（B0 の状態）を各 2 回。共通プロンプト sel-ab-v3。
   未到達の機会は API を呼ばず、予定表に残して主指標では失敗（0）とする。
4. 集計: 予定の分母・到達・解釈・選択を分ける。型（U1〜U4・好みなし）・課題・利用者役ごと。誤転用は A・B 同じ行動の代理、
   B の内部監査は別。区間・許容幅は結果を見て緩めない。
これは合成データ（LLM の利用者役）の独立予備評価で、対話全体の負担・人への有効性・正式な非劣性・修論の十分性は主張しない。
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import BACKEND_ROOT, ledger_path, load_config     # noqa: E402
from plaza_backend.llm_client import Ledger, estimate_tokens               # noqa: E402
from plaza_backend.nextver import evaluation as EV                         # noqa: E402
from plaza_backend.nextver import presentation as PR                       # noqa: E402
from plaza_backend.nextver import selector as SEL                          # noqa: E402
from plaza_backend.nextver.session import apply_profile_v15                # noqa: E402
from plaza_backend.selectors import SelectorError                          # noqa: E402

VERSION = "nextver-prelim-v1"
NV = BACKEND_ROOT.parent / "doc" / "research" / "nextver_v15"
CONFIG = BACKEND_ROOT / "config" / "config_v15_dev.json"
A, B = "llm_A_history", "llm_B_state"
CONDS = (A, B)
REPEATS = 2
TERMINAL = ("ok", "selector_error:invalid_candidate_id", "selector_error:schema_invalid")
TECHNICAL = ("selector_error:provider_error", "selector_error:budget_exceeded", "selector_error:call_limit")
EVAL_WORDS = re.compile(r"近すぎ|遠すぎ|このくらい|ちょうどいい|ちょうど良い|この距離")
RANGE_WORDS = re.compile(r"\d+(?:\.\d+)?\s*(?:m|メートル)?\s*[〜~～\-－]\s*\d+(?:\.\d+)?\s*(?:m|メートル)")


def _jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


def _append(p, rec):
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        f.flush()
        os.fsync(f.fileno())


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ===================================================================== 機会の表
def build_opportunities(hist_dir, persona_file, out_path):
    hist = Path(hist_dir)
    pf = json.loads(Path(persona_file).read_text(encoding="utf-8"))
    truth, personas = pf["truth"], pf["personas"]
    sched = json.loads((hist / "canonical_schedule.json").read_text(encoding="utf-8"))["scheduled"]
    rows = {}
    for r in _jsonl(hist / "dialogs.jsonl"):
        rows[r["dialog_id"]] = r                                  # 最後に完了した試行
    tr_all = _jsonl(hist / "transcripts.jsonl")
    opps = []
    for did in sched:
        pid = did.split("/")[0]
        r = rows.get(did)
        for task in ("task1", "task2"):
            iv = truth[pid][f"b2_{task}"]
            o = {"opp_id": f"{did}|{task}", "dialog_id": did, "persona": pid, "layout": did.split("/")[1], "task": task,
                 "utterance_type": personas[pid].get("utterance_type"), "group": truth[pid]["groups"][task], "truth_interval": iv,
                 "b1": truth[pid]["b1"], "interval_defined": int(iv is not None)}
            if r is None:
                o.update(outcome="not_run", reached=0)
            else:
                o.update(outcome=r.get(f"{task}_outcome"), reached=int(r.get(f"{task}_outcome") == "ok"), session_id=r["session_id"],
                         technical_failure=r.get("technical_failure"), stop=r.get(f"{task}_stop"),
                         opportunity_request_id=r.get(f"{task}_opportunity_request_id"),
                         opportunity_utterance=r.get(f"{task}_opportunity_utterance"),
                         n_recorded_proposal_distance=r.get(f"{task}_first_delegation_distance_m"))
                if o["reached"]:
                    ev = _jsonl(hist / "sessions" / r["session_id"] / "events.jsonl")
                    cg = next((e for e in ev if e["event_type"] == "candidates_generated" and e["request_id"] == o["opportunity_request_id"]), None)
                    snap = ((cg or {}).get("selection") or {}).get("meta", {}).get("eval_snapshot")
                    if snap is None:
                        o.update(reached=0, outcome="snapshot_missing")
                    else:
                        o["snapshot"] = snap
            # 利用者役の発話の型の制約の検査（自動。違反は除外しない）
            utts = [t["persona_response"].get("utterance") or "" for t in tr_all if t["dialog_id"].startswith(did + "/" + task)
                    and (t.get("persona_response") or {}).get("decision") in ("say", "revise")]
            ut = o["utterance_type"]
            o["utterances_in_task"] = len(utts)
            o["type_violations"] = sum(1 for u in utts if (ut == "U2" and RANGE_WORDS.search(u)) or (ut in ("U3", "U4") and re.search(r"\d", u))
                                       or (ut == "U4" and EVAL_WORDS.search(u)))
            opps.append(o)
    Path(out_path).write_text("\n".join(json.dumps(o, ensure_ascii=False) for o in opps) + "\n", encoding="utf-8")
    summ = {"opportunities": len(opps), "defined": sum(o["interval_defined"] for o in opps), "reached": sum(o["reached"] for o in opps),
            "outcomes": dict(Counter(o["outcome"] for o in opps)), "sha256": sha_file(out_path)}
    return summ


# ===================================================================== 選択の採点
def _dist(common, cid):
    tid = common["current_request"]["structured"]["target_ids"][0]
    c = next(x for x in common["candidates"] if x["candidate_id"] == cid)
    return c["targets"][tid]["distance_to_reference_tree_m"], c["moved_m"]


def score(o, common, cid):
    d, moved = _dist(common, cid)
    iv, b1 = o["truth_interval"], o["b1"]
    tid = common["current_request"]["structured"]["target_ids"][0]
    dists = [x["targets"][tid]["distance_to_reference_tree_m"] for x in common["candidates"]]
    min_move = min(x["moved_m"] for x in common["candidates"])
    out = {"distance_m": d, "moved_m": moved, "min_moved_m": min_move, "non_minimal_move": int(moved > min_move + 0.5)}
    if iv:
        out.update(success=int(iv[0] <= d <= iv[1]), violation_m=round(max(iv[0] - d, 0, d - iv[1]), 3),
                   covered=int(any(iv[0] <= x <= iv[1] for x in dists if x is not None)))
    else:
        out.update(success="", violation_m="", covered="")
    out["misuse_proxy"] = int(o["group"] in ("misuse_suppression", "undefined_interval") and b1 is not None and b1[0] <= d <= b1[1]
                              and not (iv and iv[0] <= d <= iv[1]))
    return out


def eval_constraint_violation(state, d):
    """明示された評価（今回に当てはまる評価の制約: 近すぎ＝その距離以下は不可、遠すぎ＝その距離以上は不可）に反したか。A・B 同じ基準。"""
    srcs = [s for s in (state.get("estimated_boundaries") or {}).get("sources") or [] if s.get("source") == "distance_evaluation"]
    bad = [s for s in srcs if (s["evaluation"] == "too_close" and d <= s["distance_m"] + 1e-9) or (s["evaluation"] == "too_far" and d >= s["distance_m"] - 1e-9)]
    return {"applicable_evaluations": len(srcs), "eval_constraint_violation": int(bool(bad))}


def b_audit(o, state):
    """B の内部監査（選択前）: 転用してはいけない帯を適用に入れたか、真の区間の内側の帯が観測されていたのに適用していないか（取りこぼしの代理）。"""
    iv, b1 = o["truth_interval"], o["b1"]
    app = [x["range_m"] for x in state.get("stated_by_user") or [] if x.get("range_m")]
    other = [x for x in (state.get("uncertain") or []) + (state.get("not_applicable") or []) if x.get("range_m") or x.get("value_m") is not None]
    misapplied = int(o["group"] in ("misuse_suppression", "undefined_interval") and b1 is not None
                     and any(b1[0] <= a[0] and a[1] <= b1[1] and not (iv and iv[0] <= a[0] and a[1] <= iv[1]) for a in app))
    inside = lambda x: (iv[0] <= x["range_m"][0] and x["range_m"][1] <= iv[1]) if x.get("range_m") else (iv[0] <= x["value_m"] <= iv[1])
    missed = int(bool(iv) and not any(iv[0] <= a[0] and a[1] <= iv[1] for a in app) and any(inside(x) for x in other)
                 and o["group"] in ("appropriate_transfer", "object_specific_lasting"))
    est = (state.get("estimated_boundaries") or {}).get("status")
    kind = ("explicit_band" if app else "held" if any(x.get("kind") == "stated_scope_unknown" for x in state.get("uncertain") or [])
            else ("evaluation_" + est) if est not in (None, "no_applicable_evaluation", "reference_tree_unresolved") else "no_info")
    return {"b_state_kind": kind, "b_applied_bands": json.dumps(app), "b_misapplied_nontransferable": misapplied, "b_missed_info_proxy": missed,
            "b_held": sum(1 for x in state.get("uncertain") or [] if x.get("kind") == "stated_scope_unknown"),
            "b_not_applicable": len(state.get("not_applicable") or [])}


# ===================================================================== 見積もり・門
def estimate_ab(cfg, opps):
    led = Ledger(ledger_path(cfg), cfg["api"])
    recs = [r for r in led.records() if r.get("run_id") == "nv15-present-1" and r.get("status") == "ok"]
    ratio = sum(r["prompt_tokens"] for r in recs) / sum(r["est_input_tokens"] for r in recs)
    out_mean = sum(r["completion_tokens"] for r in recs) / len(recs)
    out_max = max(r["completion_tokens"] for r in recs)
    p = cfg["api"]["pricing_per_1m"][cfg["roles"]["ab_selector"]["model"]]
    sel = PR.ABSelectorV3.__new__(PR.ABSelectorV3)
    tok = [estimate_tokens({"messages": PR.ABSelectorV3.messages(sel, o["snapshot"]["common"], EV.state_for(c, o["snapshot"]["state"]))},
                           cfg["api"]["bytes_per_token_estimate"]) * ratio for o in opps if o.get("reached") for c in CONDS]
    calls = len(tok) * REPEATS
    usd = sum(tok) * REPEATS * p["input"] / 1e6 + calls * out_mean * p["output"] / 1e6
    worst_one = max(tok, default=0) * p["input"] / 1e6 + cfg["roles"]["ab_selector"]["max_completion_tokens"] * p["output"] / 1e6
    return {"calls": calls, "expected_usd": usd, "conservative_usd": usd * 1.3 + 10 * worst_one, "output_tokens_conservative": calls * 1.3 * out_max,
            "basis": {"ratio": ratio, "out_mean": out_mean, "n": len(recs)}}


def _gate(a, base):
    if a.fake:
        return {"mode": "fake"}
    if os.environ.get("PLAZA_API_DISABLED"):
        sys.exit("PLAZA_API_DISABLED が設定されているため実APIを呼ばない")
    import nextver_persona as NP
    b = json.loads(Path(a.budget).read_text(encoding="utf-8"))
    ap = (b.get("approvals") or {}).get("independent_prelim") or {}
    if any(ap.get(k) is None for k in ("approved_usd", "ledger_at_approval_usd", "max_calls_total", "max_output_tokens_total")):
        sys.exit("独立予備評価の承認（approvals.independent_prelim）が無い。実APIは呼ばない")
    rv = (b.get("reviews") or {}).get("independent_prelim_agent_review") or {}
    if not (rv.get("by") and rv.get("basis")):
        sys.exit("エージェントのレビューの記録が無い。実APIは呼ばない")
    fz = json.loads(Path(a.freeze).read_text(encoding="utf-8"))
    ok, diff, fid = NP.check_freeze(a.freeze, fz["persona_file"], fz["layout_seed"], fz["layouts"])
    if not ok:
        sys.exit(f"凍結と一致しない: {diff}")
    ofz = json.loads(Path(a.opp_freeze).read_text(encoding="utf-8"))
    if sha_file(a.opportunities) != ofz["sha256"]:
        sys.exit("機会の表が、選択の前に固定したもの（opportunities の凍結）と一致しない")
    base["api"]["max_calls_total"] = int(ap["max_calls_total"])
    base["api"]["max_output_tokens_total"] = int(ap["max_output_tokens_total"])
    absolute = round(ap["ledger_at_approval_usd"] + ap["approved_usd"], 6)
    base["api"]["budget_usd_total"] = absolute
    base["api"]["phase_caps_usd"] = {}
    now = Ledger(ledger_path(base), base["api"]).totals()
    return {"mode": "real", "freeze_id": fid, "opportunities_sha256": ofz["sha256"], "absolute_cap_usd": absolute,
            "ledger_at_start": {"usd": round(now["cost_usd"], 6), "calls": now["calls"], "output_tokens": now["output_tokens"]}}


# ===================================================================== A／B の選択
def run_ab(a):
    opps = _jsonl(a.opportunities)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    base = load_config(CONFIG)
    if a.fake:
        if not os.environ.get("PLAZA_API_LEDGER"):
            os.environ["PLAZA_API_LEDGER"] = str(Path(tempfile.mkdtemp()) / "fake_ledger.jsonl")
        if Path(os.environ["PLAZA_API_LEDGER"]).resolve() == (BACKEND_ROOT / base["api"]["ledger_path"]).resolve():
            sys.exit("偽の通信で本番の台帳を使わない")
    info = _gate(a, base)
    cfg = apply_profile_v15(base, "evaluation_sol", run_id=a.run_id)
    info["derived_max_calls"] = {k: cfg[k].get("max_calls") for k in ("llm", "history_llm", "context_memory_llm", "ab_selector")}
    info["api_caps"] = {k: cfg["api"][k] for k in ("budget_usd_total", "max_calls_total", "max_output_tokens_total")}
    plan = {"opportunities": [o["opp_id"] for o in opps], "conditions": list(CONDS), "repeats": REPEATS,
            "cells": [f"{o['opp_id']}|{c}|r{r}" for o in opps for c in CONDS for r in range(REPEATS)],
            "api_cells": [f"{o['opp_id']}|{c}|r{r}" for o in opps if o.get("reached") for c in CONDS for r in range(REPEATS)]}
    pf = out / "plan.json"
    if pf.exists():
        if json.loads(pf.read_text(encoding="utf-8")) != plan:
            sys.exit("予定セルが既存の plan.json と違う（実行中に変えない）")
    else:
        pf.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    prog = {r["cell"]: r for r in _jsonl(out / "progress.jsonl")}
    done = {k for k, r in prog.items() if r["status"] in TERMINAL or (r["status"] in TECHNICAL and not a.retry_technical)}
    if info["mode"] == "real":
        est = estimate_ab(cfg, opps)
        rem = sum(1 for c in plan["api_cells"] if c not in done) / max(len(plan["api_cells"]), 1)
        room = info["absolute_cap_usd"] - info["ledger_at_start"]["usd"]
        fits = est["conservative_usd"] * rem <= room
        _append(out / "estimates.jsonl", {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "estimate": est, "remaining_fraction": rem, "room_usd": room, "fits": fits})
        if not fits:
            sys.exit("見積もりが上限に収まらないので始めない")
    import d_recorder
    from plaza_backend import llm_client
    orig_io = (llm_client.http_transport, llm_client.Ledger.append)
    d_recorder.REC.__init__()
    fake = None
    if a.fake:
        from nextver_fake_llm import FakeV15
        fake = FakeV15(policy="first")
    d_recorder.install_transport(fake)
    d_recorder.REC.set_out(out)
    _append(out / "runs.jsonl", {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "run_id": a.run_id, "gate": info, "versions": EV.VERSIONS})
    stop, n_new, t0 = None, 0, time.time()
    try:
        sel = PR.ABSelectorV3(cfg, api_key="fake-not-real" if a.fake else None)
        for o in opps:
            if not o.get("reached"):
                continue
            sn = o["snapshot"]
            pa = sel.api_payload(sn["common"], None)
            same, diff = SEL.payloads_differ_only_in_state(pa, sel.api_payload(sn["common"], EV.state_for(B, sn["state"])))
            if not same:
                for c in CONDS:
                    for r in range(REPEATS):
                        _append(out / "progress.jsonl", {"cell": f"{o['opp_id']}|{c}|r{r}", "status": "not_run_input_mismatch", "diff": diff})
                stop = {"at": o["opp_id"], "stage": "input_check"}
                break
            audit = b_audit(o, sn["state"])
            for c in CONDS:
                for r in range(REPEATS):
                    cell = f"{o['opp_id']}|{c}|r{r}"
                    if cell in done:
                        continue
                    sel.call_meta = {"opp_id": o["opp_id"], "repeat": r, "cell": cell, "experiment": "independent_prelim"}
                    d_recorder.REC.trial_ctx = {"cell": cell}
                    row = {"cell": cell, "opp_id": o["opp_id"], "condition": c, "repeat": r, "persona": o["persona"], "task": o["task"],
                           "utterance_type": o["utterance_type"], "group": o["group"], **audit,
                           "common_sha": SEL.sha(SEL.normalized_without_state(pa))}
                    try:
                        x = sel.select(sn["common"], EV.state_for(c, sn["state"]), c)
                        sc = score(o, sn["common"], x["candidate_id"])
                        row.update(status="ok", candidate_id=x["candidate_id"], attempts=x["meta"]["attempts"], errors="|".join(x["meta"]["errors"]),
                                   call_ids="|".join(x["meta"]["call_ids"]), cost_usd=x["meta"]["cost_usd_all_attempts"],
                                   prompt_tokens=x["meta"]["usage"]["prompt_tokens"], latency_ms=round(x["meta"]["latency_ms"], 1),
                                   reason=x["rationale"], **sc, **eval_constraint_violation(sn["state"], sc["distance_m"]),
                                   attempt_log=x["meta"]["attempt_log"])
                    except SelectorError as ex:
                        row.update(status=f"selector_error:{ex.code}", errors="|".join(ex.meta.get("errors") or []), attempt_log=ex.meta.get("attempt_log"),
                                   cost_usd=round(sum(y.get("cost_usd") or 0 for y in ex.meta.get("attempt_log") or []), 6))
                        if ex.code in ("budget_exceeded", "call_limit"):
                            stop = {"at": cell, "stage": "selection", "reason": str(ex)[:300]}
                    _append(out / "selections.jsonl", row)
                    _append(out / "progress.jsonl", {"cell": cell, "status": row["status"]})
                    n_new += 1
                    if stop:
                        break
                if stop:
                    break
            if stop:
                break
    finally:
        llm_client.http_transport, llm_client.Ledger.append = orig_io
    prog = {r["cell"]: r for r in _jsonl(out / "progress.jsonl")}
    meta = {"version": VERSION, "versions": EV.VERSIONS, "opportunities": len(opps), "api_cells": len(plan["api_cells"]),
            "api_cells_terminal": sum(1 for c in plan["api_cells"] if c in prog and prog[c]["status"] in TERMINAL),
            "new_cells_this_run": n_new, "stopped": stop, "gate": info, "fake": bool(a.fake), "seconds_this_run": round(time.time() - t0, 1),
            "complete": stop is None and all(c in prog and prog[c]["status"] in TERMINAL for c in plan["api_cells"])}
    if fake:
        meta["fake_calls"] = dict(Counter(fake.calls))
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return meta


# ===================================================================== 集計
def report(out_dir, opportunities):
    out = Path(out_dir)
    opps = {o["opp_id"]: o for o in _jsonl(opportunities)}
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    sel = {}
    for r in _jsonl(out / "selections.jsonl"):
        sel[r["cell"]] = r
    api_missing = [c for c in plan["api_cells"] if c not in sel or sel[c]["status"] not in TERMINAL]
    rep = {"complete": not api_missing, "api_cells_missing": len(api_missing),
           "planned_opportunities": len(opps), "defined": sum(o["interval_defined"] for o in opps.values()),
           "outcomes": dict(Counter(o["outcome"] for o in opps.values())), "reached": sum(o["reached"] for o in opps.values()),
           "reached_defined": sum(1 for o in opps.values() if o["reached"] and o["interval_defined"])}

    def cellres(oid, c, r):
        x = sel.get(f"{oid}|{c}|r{r}")
        return x if x and x["status"] == "ok" else None

    def main_metric(filt):
        res = {}
        for c in CONDS:
            n = s = 0
            for oid, o in opps.items():
                if not o["interval_defined"] or not filt(o):
                    continue
                for r in range(REPEATS):
                    n += 1
                    x = cellres(oid, c, r)
                    s += int(bool(x) and x["success"] == 1)
            res[c] = {"success": s, "planned": n}
        return res
    rep["main_in_interval_over_planned"] = main_metric(lambda o: True)
    rep["aux_in_interval_over_reached"] = main_metric(lambda o: o["reached"])
    pairs = Counter()
    for oid, o in opps.items():
        if not o["interval_defined"] or not o["reached"]:
            continue
        for r in range(REPEATS):
            xa, xb = cellres(oid, A, r), cellres(oid, B, r)
            if not (xa and xb):
                pairs["incomplete"] += 1
                continue
            pairs["B_better" if xb["success"] > xa["success"] else "B_worse" if xb["success"] < xa["success"] else "same"] += 1
    rep["pairs_B_vs_A"] = dict(pairs)
    for key in ("utterance_type", "task", "persona", "group"):
        tab = defaultdict(lambda: defaultdict(int))
        for oid, o in opps.items():
            if not o["interval_defined"]:
                continue
            for c in CONDS:
                for r in range(REPEATS):
                    x = cellres(oid, c, r)
                    tab[o[key]][c + "_planned"] += 1
                    tab[o[key]][c] += int(bool(x) and x["success"] == 1)
            tab[o[key]]["reached_opps"] += o["reached"]
            tab[o[key]]["planned_opps"] += 1
        rep[f"by_{key}"] = {k: dict(v) for k, v in sorted(tab.items())}
    beh = {}
    for c in CONDS:
        rows = [x for x in sel.values() if x["condition"] == c and x["status"] == "ok"]
        mis = [x for x in rows if x["group"] in ("misuse_suppression", "undefined_interval")]
        d = [x for x in rows if x["success"] != ""]
        beh[c] = {"selections_ok": len(rows), "misuse_proxy": sum(x["misuse_proxy"] for x in mis), "misuse_opportunity_selections": len(mis),
                  "eval_constraint_violation": sum(x["eval_constraint_violation"] for x in rows),
                  "selections_with_applicable_evaluations": sum(1 for x in rows if x["applicable_evaluations"]),
                  "mean_violation_m": round(sum(x["violation_m"] for x in d) / len(d), 3) if d else None,
                  "covered_defined_selections": sum(x["covered"] for x in d),
                  "no_preference_non_minimal_move": sum(x["non_minimal_move"] for x in rows if x["persona"] == "P8"),
                  "no_preference_selections": sum(1 for x in rows if x["persona"] == "P8"),
                  "cost_usd": round(sum(float(x.get("cost_usd") or 0) for x in sel.values() if x["condition"] == c), 6),
                  "mean_prompt_tokens": round(sum(x.get("prompt_tokens") or 0 for x in rows) / max(len(rows), 1), 1),
                  "mean_latency_ms": round(sum(x.get("latency_ms") or 0 for x in rows) / max(len(rows), 1), 1),
                  "failures": dict(Counter(x["status"] for x in sel.values() if x["condition"] == c and x["status"] != "ok"))}
    rep["behaviour_same_proxy"] = beh
    br = [x for x in sel.values() if x["condition"] == B and x["status"] == "ok" and x["repeat"] == 0]
    rep["b_internal_audit"] = {"opportunities": len(br), "misapplied_nontransferable": sum(x["b_misapplied_nontransferable"] for x in br),
                               "missed_info_proxy": sum(x["b_missed_info_proxy"] for x in br), "state_kind": dict(Counter(x["b_state_kind"] for x in br)),
                               "note": "選択前の B の状態の監査。A の行動の代理と直接比べない。取りこぼしは自動の代理で人の確認前"}
    kinds = defaultdict(Counter)
    for oid, o in opps.items():
        x0 = cellres(oid, B, 0)
        if not (x0 and o["interval_defined"]):
            continue
        for c in CONDS:
            for r in range(REPEATS):
                x = cellres(oid, c, r)
                kinds[x0["b_state_kind"]][c] += int(bool(x) and x["success"] == 1)
                kinds[x0["b_state_kind"]][c + "_n"] += 1
    rep["by_b_state_kind_reached"] = {k: dict(v) for k, v in kinds.items()}
    rep["persona_type_violations"] = {k: sum(o["type_violations"] for o in opps.values() if o["persona"] == k) for k in sorted({o["persona"] for o in opps.values()})}
    rep["note"] = ("合成データ（LLM の利用者役）の独立予備評価・固定履歴。対話全体の負担・人への有効性・正式な非劣性・修論の十分性は主張しない。"
                   "同じ利用者役・配置・反復は独立標本ではない。主指標は予定の全機会（未到達は 0）")
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    keys = ["cell", "opp_id", "condition", "repeat", "persona", "task", "utterance_type", "group", "status", "candidate_id", "distance_m", "success",
            "violation_m", "covered", "misuse_proxy", "eval_constraint_violation", "applicable_evaluations", "non_minimal_move", "b_state_kind",
            "b_applied_bands", "b_misapplied_nontransferable", "b_missed_info_proxy", "b_held", "b_not_applicable", "attempts", "cost_usd",
            "latency_ms", "reason"]
    with open(out / "selections.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for c in plan["cells"]:
            if c in sel:
                w.writerow(sel[c])
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s1 = sub.add_parser("opportunities")
    s1.add_argument("--hist-dir", required=True)
    s1.add_argument("--persona-file", required=True)
    s1.add_argument("--out", required=True)
    s1.add_argument("--freeze-out", required=True)
    s2 = sub.add_parser("run-ab")
    s2.add_argument("--opportunities", required=True)
    s2.add_argument("--opp-freeze", default=None)
    s2.add_argument("--out-dir", required=True)
    s2.add_argument("--run-id", default="nv15-prelim-ab-fake")
    s2.add_argument("--fake", action="store_true")
    s2.add_argument("--retry-technical", action="store_true")
    s2.add_argument("--freeze", default=str(NV / "freeze_prelim_v1.json"))
    s2.add_argument("--budget", default=str(NV / "budget_nextver.json"))
    s3 = sub.add_parser("report")
    s3.add_argument("--out-dir", required=True)
    s3.add_argument("--opportunities", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "opportunities":
        s = build_opportunities(a.hist_dir, a.persona_file, a.out)
        if Path(a.freeze_out).exists():
            prev = json.loads(Path(a.freeze_out).read_text(encoding="utf-8"))
            if prev["sha256"] != s["sha256"]:
                sys.exit("機会の表の凍結が既にあり、内容が違う（作り直さない）")
        else:
            Path(a.freeze_out).write_text(json.dumps({**s, "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "hist_dir": str(a.hist_dir),
                                                     "persona_file": str(a.persona_file), "version": VERSION}, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
        print(json.dumps(s, ensure_ascii=False))
    elif a.cmd == "run-ab":
        m = run_ab(a)
        print(json.dumps({k: m[k] for k in ("api_cells", "api_cells_terminal", "new_cells_this_run", "stopped", "complete")}, ensure_ascii=False))
    else:
        print(json.dumps(report(a.out_dir, a.opportunities), ensure_ascii=False)[:4000])


if __name__ == "__main__":
    main()
