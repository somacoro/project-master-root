"""履歴圧縮型の最小検証（F 全履歴 A ／ R 直近履歴のみ ／ C 直近履歴＋選択用メモリ）。版: nextver-compress-v1（2026-12-04）

手順（選択の前に固定）:
  free-check     既存の機会（系列診断の 11 機会、または新しい系列の機会）で、API なしに入力・窓・メモリ・入力長を検査する
  freeze-pre     系列生成の前の凍結（コード・設定・系列の仕様・計画・採点の規則）
  histories      台本の利用者で、SessionServiceGateV2（N）の履歴を作る。状態は実際の処理経路で時系列に形成（解釈は実LLM）
  opportunities  機会の表と、系列生成の後の凍結（履歴・機会の表のハッシュ）
  select         16 機会 × F・R・C × 2 回（全セル別々の API 呼び出し）
  report         品質・制限遵守・入力・費用（状態形成込み）・遅延の集計
これは制御された人工系列の固定履歴診断で、自然発話の利用者役・閉ループの訂正負担・人への有効性の評価ではない。
"""
import argparse
import copy
import csv
import json
import math
import os
import shutil
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import BACKEND_ROOT, ledger_path, load_config     # noqa: E402
from plaza_backend.llm_client import Ledger, estimate_tokens               # noqa: E402
from plaza_backend.llm_interpreter import PROMPT_V5                        # noqa: E402
from plaza_backend.nextver import compress as CP                           # noqa: E402
from plaza_backend.nextver import gated_v2 as GD2                          # noqa: E402
from plaza_backend.nextver import lang as NL                               # noqa: E402
from plaza_backend.nextver import presentation as PR                       # noqa: E402
from plaza_backend.nextver import selector as SEL                          # noqa: E402
from plaza_backend.nextver.interpreter import PROMPT_V6                    # noqa: E402
from plaza_backend.nextver.session import apply_profile_v15                # noqa: E402
from plaza_backend.selectors import SelectorError                          # noqa: E402
import nextver_seqdiag as SQ                                                # noqa: E402

VERSION = "nextver-compress-v1"
NV = BACKEND_ROOT.parent / "doc" / "research" / "nextver_v15"
CV = NV / "compress_v1"
SPEC = CV / "compress_sequences_v1.json"
CAL = 0.791
CONDS = ("F", "R", "C")
REPEATS = 2
TERMINAL, TECHNICAL = SQ.TERMINAL, SQ.TECHNICAL
FREEZE_FILES = ["plaza_backend/nextver/compress.py", "plaza_backend/nextver/gate_v2.py", "plaza_backend/nextver/gated_v2.py",
                "plaza_backend/nextver/gate.py", "plaza_backend/nextver/gated.py", "plaza_backend/nextver/history_control.py",
                "plaza_backend/nextver/stated.py", "plaza_backend/nextver/lang.py", "plaza_backend/nextver/interpreter.py",
                "plaza_backend/nextver/selector.py", "plaza_backend/nextver/presentation.py", "plaza_backend/nextver/session.py",
                "plaza_backend/nextver/evaluation.py", "plaza_backend/llm_client.py", "plaza_backend/llm_interpreter.py", "plaza_backend/session.py",
                "plaza_backend/planner.py", "plaza_backend/distance_pref.py", "analysis/nextver_compress.py", "analysis/nextver_seqdiag.py",
                "analysis/dist_sim.py", "analysis/d_recorder.py", "config/config_v15_dev.json"]


def _jsonl(p):
    return SQ._jsonl(p)


def _append(p, rec):
    SQ._append(p, rec)


def est(payload):
    return round(estimate_tokens(payload, 2.5) * CAL)


# ===================================================================== 台本の利用者（accept・button を足す）
class DriverC(SQ.Driver):
    def request(self, step):
        mode = step["react"]["mode"]
        if mode not in ("accept", "button"):
            return super().request(step)
        res = {"req": step["req"], "opportunity": step.get("opportunity"), "first_request_id": None, "first_status": None,
               "utterances": 1, "outcome": None, "technical": False}
        resp, pend, q = self.say(step, step["say"], "request")
        res["first_request_id"], res["first_status"] = resp.get("request_id"), resp.get("status")
        code = (resp.get("error") or {}).get("code")
        if code in ("provider_error", "budget_exceeded", "call_limit", "timeout") or (code or "").startswith("selector"):
            res.update(outcome="technical_failure:" + str(code), technical=True)
            if pend:
                self.feedback(step, pend, "reject")
            return res
        if pend is None:
            res["outcome"] = "no_proposal:" + str(resp.get("status"))
            return res
        if mode == "accept":
            self.feedback(step, pend, "accept")
            res["outcome"] = "accepted"
            return res
        goal = step.get("goal")
        d = SQ.target_distance(pend["scene"], step["target"])
        ok = goal is None or (d is not None and goal[0] - 1e-9 <= d <= goal[1] + 1e-9)
        self.feedback(step, pend, "accept" if ok else "reject")
        res["outcome"] = "accepted" if ok else "rejected"
        return res


def _goal_for_buttons(spec):
    for seq in spec["sequences"]:
        for st in seq["steps"]:
            if st.get("opportunity"):
                st["goal"] = seq["opportunities"][st["opportunity"]]["truth"]
    return spec


# ===================================================================== 凍結・門
def freeze_hashes(spec_path=SPEC):
    files = {f: SQ.sha_file(BACKEND_ROOT / f) for f in FREEZE_FILES}
    files["sequences_spec"] = SQ.sha_file(spec_path)
    plan = Path(spec_path).parent / "plan_compress_2026-12-04.md"
    if plan.exists():
        files["plan_doc"] = SQ.sha_file(plan)
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    files["layouts"] = SQ.sha_bytes(json.dumps([SQ.layout_of(s) for s in spec["sequences"]], sort_keys=True).encode())
    prompts = {"interp-prompt-v6": SQ.sha_bytes(PROMPT_V6.encode()), "sel-ab-v3": SQ.sha_bytes(PR.SYSTEM_PROMPT_AB_V3.encode()),
               "memory_reading_guide": SQ.sha_bytes(json.dumps(CP.READING_GUIDE, ensure_ascii=False).encode())}
    return files, prompts


def write_freeze(path, spec_path=SPEC):
    files, prompts = freeze_hashes(spec_path)
    fid = "nv15cmp-" + SQ.sha_bytes(json.dumps([files, prompts], sort_keys=True).encode())[:12]
    Path(path).write_text(json.dumps({"freeze_id": fid, "stage": "pre_generation", "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "files": files,
                                      "prompts": prompts, "versions": {**GD2.VERSIONS, "compress": CP.VERSION, "memory": CP.MEMORY_VERSION},
                                      "window_rule": CP.__doc__}, ensure_ascii=False, indent=1), encoding="utf-8")
    return fid


def check_freeze(path, spec_path=SPEC):
    fz = json.loads(Path(path).read_text(encoding="utf-8"))
    files, prompts = freeze_hashes(spec_path)
    diff = [k for k in sorted(set(files) | set(fz["files"])) if files.get(k) != fz["files"].get(k)]
    diff += [f"prompt:{k}" for k in sorted(set(prompts) | set(fz["prompts"])) if prompts.get(k) != fz["prompts"].get(k)]
    return not diff, diff, fz["freeze_id"]


def api_gate(a, base, stage):
    if a.fake:
        return {"mode": "fake"}
    if os.environ.get("PLAZA_API_DISABLED"):
        sys.exit("PLAZA_API_DISABLED が設定されているため実APIを呼ばない")
    b = json.loads(Path(a.budget).read_text(encoding="utf-8"))
    ap = (b.get("approvals") or {}).get("compress_2026_12_04") or {}
    if not (ap.get("approved_usd") and ap.get("ledger_at_approval_usd") is not None):
        sys.exit("承認（approvals.compress_2026_12_04）が無い。実APIは呼ばない")
    rv = (b.get("reviews") or {}).get("compress_agent_review") or {}
    if not (rv.get("by") and rv.get("basis")):
        sys.exit("エージェントのレビューの記録が無い。実APIは呼ばない")
    ok, diff, fid = check_freeze(a.freeze)
    if not ok:
        sys.exit(f"凍結（系列生成の前）と一致しない: {diff}")
    info = {"mode": "real", "freeze_id": fid}
    if stage == "select":
        ofz = json.loads(Path(a.opp_freeze).read_text(encoding="utf-8"))
        if SQ.sha_file(a.opportunities) != ofz["opportunities_sha256"]:
            sys.exit("機会の表が、選択の前に固定したものと一致しない")
        info["post_freeze_id"] = ofz["freeze_id"]
    led = Ledger(ledger_path(base), base["api"])
    recs = led.records()
    used = sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in recs if str(r.get("run_id", "")).startswith("nv15-compress"))
    n_used = sum(1 for r in recs if str(r.get("run_id", "")).startswith("nv15-compress"))
    if n_used >= ap.get("max_api_calls_this_frame", 200):
        sys.exit("この枠の総 API 呼び出しの上限に達している")
    now = led.totals(recs)
    absolute = round(min(ap["absolute_cap_usd"], now["cost_usd"] + ap["approved_usd"] - used), 6)
    stage_room = ap.get("max_interpreter_calls", 100) - sum(1 for r in recs if str(r.get("run_id", "")).startswith("nv15-compress-hist")) \
        if stage == "histories" else ap.get("max_api_calls_this_frame", 200) - n_used
    base["api"]["max_calls_total"] = int(min(ap["max_calls_total"], now["calls"] + max(stage_room, 0)))   # 通算上限と、この枠の呼び出し数の上限の小さい方
    base["api"]["max_output_tokens_total"] = int(ap["max_output_tokens_total"])
    base["api"]["budget_usd_total"] = absolute
    base["api"]["phase_caps_usd"] = {}
    info.update(absolute_cap_usd=absolute, frame_used_before_usd=round(used, 6), frame_calls_before=n_used, stage_call_room=stage_room,
                ledger_at_start={"usd": round(now["cost_usd"], 6), "calls": now["calls"], "output_tokens": now["output_tokens"]})
    return info


def _fake_ledger(base):
    if not os.environ.get("PLAZA_API_LEDGER"):
        os.environ["PLAZA_API_LEDGER"] = str(Path(tempfile.mkdtemp()) / "fake_ledger.jsonl")
    if Path(os.environ["PLAZA_API_LEDGER"]).resolve() == (BACKEND_ROOT / base["api"]["ledger_path"]).resolve():
        sys.exit("偽の通信で本番の台帳を使わない")


# ===================================================================== 履歴の作成
def run_histories(a):
    spec = _goal_for_buttons(json.loads(Path(a.spec).read_text(encoding="utf-8")))
    out = Path(a.run_dir)
    if out.exists() and not a.resume:
        sys.exit(f"{out} は既にある（再開は --resume）")
    out.mkdir(parents=True, exist_ok=True)
    sched = [s["seq_id"] for s in spec["sequences"]]
    canon = out / "canonical_schedule.json"
    if canon.exists() and json.loads(canon.read_text(encoding="utf-8"))["scheduled"] != sched:
        sys.exit("予定が既存の canonical_schedule.json と違う")
    canon.write_text(json.dumps({"version": VERSION, "scheduled": sched, "spec_sha256": SQ.sha_file(a.spec)}, ensure_ascii=False, indent=1), encoding="utf-8")
    base = load_config(SQ.CONFIG)
    if a.fake:
        _fake_ledger(base)
    info = api_gate(a, base, "histories")
    cfg = apply_profile_v15(base, "evaluation_sol", run_id=a.run_id)
    info["derived_max_calls"] = {k: cfg[k].get("max_calls") for k in ("llm", "history_llm", "context_memory_llm", "ab_selector")}
    info["api_caps"] = {k: cfg["api"][k] for k in ("budget_usd_total", "max_calls_total", "max_output_tokens_total")}
    _append(out / "runs.jsonl", {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "run_id": a.run_id, "stage": "histories", "gate": info})
    import d_recorder
    from plaza_backend import llm_client
    orig_io = (llm_client.http_transport, llm_client.Ledger.append)
    d_recorder.REC.__init__()
    fake = None
    if a.fake:
        from nextver_fake_gate import FakeGate
        fake = FakeGate(policy="first")
    d_recorder.install_transport(fake)
    (out / "record").mkdir(exist_ok=True)
    d_recorder.REC.set_out(out / "record")
    prog = _jsonl(out / "progress.jsonl")
    done = {p["seq_id"] for p in prog if p["status"] == "done" and not (a.retry_technical and p.get("technical"))}
    stop = None
    try:
        for seq in spec["sequences"]:
            if seq["seq_id"] in done:
                continue
            attempt = sum(1 for p in _jsonl(out / "progress.jsonl") if p["seq_id"] == seq["seq_id"] and p["status"] == "started")
            sid = seq["seq_id"] + (f"__r{attempt}" if attempt else "")
            _append(out / "progress.jsonl", {"seq_id": seq["seq_id"], "status": "started", "attempt": attempt, "session_id": sid, "ts": time.time()})
            svc = GD2.SessionServiceGateV2(cfg, out / "sessions", api_key="fake-not-real" if a.fake else None)
            layout = SQ.layout_of(seq)
            d_recorder.REC.trial_ctx = {"seq": seq["seq_id"]}
            svc.interpreter.call_meta = {"seq": seq["seq_id"]}
            svc.create_session(copy.deepcopy(layout), session_id=sid, selection_condition="no_preference",
                               meta={"seq_id": seq["seq_id"], "ui_mode": "scripted_user"})
            drv = DriverC(svc, sid, seq["seq_id"], out, spec["reaction_texts"])
            tech = False
            for step in seq["steps"]:
                if step.get("end_task"):
                    drv.end_task(layout)
                    continue
                res = drv.request(step)
                _append(out / "requests.jsonl", {"seq_id": seq["seq_id"], "session_id": sid, **res})
                if res["technical"]:
                    tech = True
                    if "budget" in (res["outcome"] or ""):
                        stop = {"at": seq["seq_id"], "reason": "budget"}
                    break
            _append(out / "progress.jsonl", {"seq_id": seq["seq_id"], "status": "done", "technical": int(tech), "session_id": sid, "ts": time.time()})
            if stop:
                break
    finally:
        llm_client.http_transport, llm_client.Ledger.append = orig_io
    meta = {"version": VERSION, "fake": a.fake, "gate": info, "stopped": stop, "fake_calls": dict(Counter(fake.calls)) if fake else None}
    (out / "meta_histories.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return meta


# ===================================================================== 無料の検査
def needed_info(snap, w0):
    """F に見えて後続判断に要る情報（V の出所・保留・R）と、窓で落ちるか、メモリに残るか。"""
    g, st = snap["gate"], snap["state"]
    req_turn = {}
    for e in snap.get("turn_map") or []:
        if e.get("turns"):
            req_turn[e["request_id"]] = min(e["turns"])
    ev_turn = {e["evidence_id"]: req_turn.get(e.get("request_id")) for e in snap.get("dp_evidence") or []}
    mem, _ = CP.build_memory(snap, w0)
    mem_ids = set()
    if mem:
        mem_ids |= {p["id"] for p in mem["preferences"]} | {u.get("id") for u in mem["uncertain"] if u.get("id")}
        if mem.get("evaluation_constraints"):
            mem_ids |= {e["id"] for e in mem["evaluation_constraints"]["evaluations"]}
        mem_ids |= {r["id"] for r in mem["restrictions"]}
    rows = []
    for v in g.get("valid") or []:
        if v["type"] == "stated":
            t = next((x.get("turn") for x in st.get("stated_by_user") or [] if x["id"] == v["statement_id"]), None)
            rows.append({"kind": "V_stated", "id": v["statement_id"], "turn": t})
        else:
            for eid in v.get("evidence_ids") or []:
                rows.append({"kind": "V_evaluation", "id": eid, "turn": ev_turn.get(eid)})
    for x in st.get("uncertain") or []:
        if x.get("kind") in ("stated_scope_unknown", "evaluation_scope_unknown"):
            i = x.get("id") or x.get("evidence_id")
            rows.append({"kind": "held", "id": i, "turn": x.get("turn") if x.get("kind") == "stated_scope_unknown" else ev_turn.get(i)})
    for r in g.get("restrictions") or []:
        rows.append({"kind": "R", "id": r["statement_id"], "turn": r.get("turn")})
    for r in rows:
        r["dropped_by_window"] = isinstance(r["turn"], int) and r["turn"] < w0
        r["in_memory"] = r["id"] in mem_ids
    lost = [r for r in rows if r["dropped_by_window"] and not r["in_memory"] and r["kind"] != "R"]
    return rows, lost


def free_check(opps, cfg):
    sel = GD2.GateSelector(cfg, api_key="build-not-real")
    out = []
    for o in opps:
        if not o.get("reached"):
            out.append({"opp_id": o["opp_id"], "reached": 0, "outcome": o.get("outcome")})
            continue
        sn = o["snapshot"]
        t0 = time.perf_counter()
        cf, sf, _ = CP.condition_input("F", sn)
        cr, sr, ir = CP.condition_input("R", sn)
        cc, sc, ic = CP.condition_input("C", sn)
        build_ms = round((time.perf_counter() - t0) * 1000, 2)
        pf, pr, pc = sel.api_payload(cf, sf), sel.api_payload(cr, sr), sel.api_payload(cc, sc)
        only, diff = SEL.payloads_differ_only_in_state(pr, pc)
        w0 = ir["window"]["window_start"]
        ur = json.loads(pr["messages"][1]["content"])
        leak = [x["turn"] for x in ur["dialogue_history"] if x["turn"] < w0] + [p["description_turn"] for p in ur["presented_proposals"] if p["description_turn"] < w0]
        facts_same = all(json.loads(pf["messages"][1]["content"])[k] == ur[k] for k in ("current_request", "objects", "site", "reference_tree_id", "candidates"))
        rows, lost = needed_info(sn, w0)
        mem_txt = json.dumps(sc, ensure_ascii=False) if sc else ""
        hidden_vals = [r["value_text"] for r in sn["gate"].get("restrictions") or [] if not (isinstance(r.get("turn"), int) and r["turn"] >= w0)]
        out.append({"opp_id": o["opp_id"], "reached": 1, "branch": sn["gate"]["branch"], "window": ir["window"], "memory": ic.get("memory"),
                    "tokens": {"F": est(pf), "R": est(pr), "C": est(pc)}, "reduction_C_vs_F": round(1 - est(pc) / est(pf), 3),
                    "R_C_only_state": only, "R_C_diff": diff, "facts_same_as_F": facts_same, "leak_turns_in_R": leak,
                    "F_turns": len(cf["dialogue_history"]), "F_within_80": len(cf["dialogue_history"]) <= 80,
                    "needed_info": rows, "needed_info_lost_by_C": lost, "hidden_restriction_values_reappear_in_memory":
                    [v for v in hidden_vals if v and v in mem_txt and not any(p.get("value") == v for p in (sc or {}).get("preferences", []))],
                    "memory_tokens": est({"messages": [{"role": "user", "content": mem_txt}]}) if sc else 0, "build_ms": build_ms})
    return out


def cmd_free_check(a):
    cfg = apply_profile_v15(load_config(SQ.CONFIG), "evaluation_sol", run_id="nv15-compress-check")
    res = free_check(_jsonl(a.opportunities), cfg)
    Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in res), encoding="utf-8")
    r1 = [r for r in res if r["reached"]]
    summ = {"opportunities": len(res), "reached": len(r1), "R_C_only_state_all": all(r["R_C_only_state"] for r in r1),
            "facts_same_all": all(r["facts_same_as_F"] for r in r1), "leaks": sum(len(r["leak_turns_in_R"]) for r in r1),
            "F_within_80_all": all(r["F_within_80"] for r in r1),
            "mean_tokens": {c: round(sum(r["tokens"][c] for r in r1) / max(len(r1), 1), 1) for c in CONDS},
            "mean_reduction_C_vs_F": round(sum(r["reduction_C_vs_F"] for r in r1) / max(len(r1), 1), 3),
            "needed_dropped": sum(1 for r in r1 for x in r["needed_info"] if x["dropped_by_window"] and x["kind"] != "R"),
            "needed_dropped_kept_in_memory": sum(1 for r in r1 for x in r["needed_info"] if x["dropped_by_window"] and x["kind"] != "R" and x["in_memory"]),
            "needed_lost": sum(len(r["needed_info_lost_by_C"]) for r in r1),
            "hidden_restriction_reappear": sum(len(r["hidden_restriction_values_reappear_in_memory"]) for r in r1),
            "memory_null": sum(1 for r in r1 if not r["memory"] or (r["memory"].get("preferences", 0) == 0 and not r["memory"].get("evaluation_constraints")
                                                                       and r["memory"].get("restrictions_visible", 0) == 0 and r["memory"].get("uncertain", 0) == 0))}
    Path(a.summary).write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=1))


# ===================================================================== 選択
def score(o, common, cid):
    tid = common["current_request"]["structured"]["target_ids"][0]
    c = next(x for x in common["candidates"] if x["candidate_id"] == cid)
    d, moved = c["targets"][tid]["distance_to_reference_tree_m"], c["moved_m"]
    iv, rb = o.get("truth"), o.get("restricted")
    dists = [x["targets"][tid]["distance_to_reference_tree_m"] for x in common["candidates"]]
    mm = min(x["moved_m"] for x in common["candidates"])
    out = {"distance_m": d, "moved_m": moved, "is_min_move": int(abs(moved - mm) < 1e-9), "non_minimal_move": int(moved > mm + 0.5),
           "misuse_proxy": int(bool(rb) and rb[0] <= d <= rb[1] and not (iv and iv[0] <= d <= iv[1]))}
    if iv:
        out.update(success=int(iv[0] <= d <= iv[1]), violation_m=round(max(iv[0] - d, 0, d - iv[1]), 3), covered=int(any(iv[0] <= x <= iv[1] for x in dists)))
    else:
        out.update(success="", violation_m="", covered="")
    return out


def cmd_select(a):
    opps = _jsonl(a.opportunities)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    base = load_config(SQ.CONFIG)
    if a.fake:
        _fake_ledger(base)
    info = api_gate(a, base, "select")
    cfg = apply_profile_v15(base, "evaluation_sol", run_id=a.run_id)
    cfg["ab_selector"]["max_retries"] = min(cfg["ab_selector"].get("max_retries", 1), 1)
    info["derived_max_calls"] = {k: cfg[k].get("max_calls") for k in ("llm", "history_llm", "context_memory_llm", "ab_selector")}
    plan = {"cells": [f"{o['opp_id']}|{c}|r{r}" for o in opps for c in CONDS for r in range(REPEATS)],
            "api_cells": [f"{o['opp_id']}|{c}|r{r}" for o in opps if o.get("reached") for c in CONDS for r in range(REPEATS)]}
    pf = out / "plan.json"
    if pf.exists() and json.loads(pf.read_text(encoding="utf-8")) != plan:
        sys.exit("予定セルが既存の plan.json と違う")
    pf.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    prog = {r["cell"]: r for r in _jsonl(out / "progress.jsonl")}
    done = {k for k, r in prog.items() if r["status"] in TERMINAL or (r["status"] in TECHNICAL and not a.retry_technical)}
    if a.retry_technical and sum(1 for r in prog.values() if r["status"] in TECHNICAL) + sum(1 for r in _jsonl(out / "progress.jsonl") if r.get("resend")) > 4:
        sys.exit("追加の再送の上限（4 回）を超える")
    builder = GD2.GateSelector(cfg, api_key="build-not-real")
    if info["mode"] == "real":
        led = Ledger(ledger_path(cfg), cfg["api"])
        recs = [r for r in led.records() if r.get("run_id") == "nv15-track2-sel-1" and r.get("status") == "ok"]
        ratio = sum(r["prompt_tokens"] for r in recs) / sum(r["est_input_tokens"] for r in recs)
        p = cfg["api"]["pricing_per_1m"][cfg["roles"]["ab_selector"]["model"]]
        toks = [estimate_tokens(builder.api_payload(*CP.condition_input(c, o["snapshot"])[:2]), 2.5) * ratio for o in opps if o.get("reached") for c in CONDS]
        calls = len(toks) * REPEATS
        exp = sum(toks) * REPEATS * p["input"] / 1e6 + calls * 60 * p["output"] / 1e6
        worst = max(toks) * p["input"] / 1e6 + cfg["roles"]["ab_selector"]["max_completion_tokens"] * p["output"] / 1e6
        cons = exp * 1.2 + 6 * worst
        rem = sum(1 for c in plan["api_cells"] if c not in done) / max(len(plan["api_cells"]), 1)
        room = info["absolute_cap_usd"] - info["ledger_at_start"]["usd"]
        fits = cons * rem <= room
        _append(out / "estimates.jsonl", {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "calls": calls, "expected_usd": round(exp, 4),
                                          "conservative_usd": round(cons, 4), "room_usd": room, "fits": fits, "ratio": ratio})
        if not fits:
            sys.exit("見積もりが枠に収まらないので始めない")
    import d_recorder
    from plaza_backend import llm_client
    orig_io = (llm_client.http_transport, llm_client.Ledger.append)
    d_recorder.REC.__init__()
    fake = None
    if a.fake:
        from nextver_fake_gate import FakeGate
        fake = FakeGate(policy="first")
    d_recorder.install_transport(fake)
    d_recorder.REC.set_out(out)
    _append(out / "runs.jsonl", {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "run_id": a.run_id, "gate": info})
    sel = GD2.GateSelector(cfg, api_key="fake-not-real" if a.fake else None)
    stop, n_new = None, 0
    try:
        for o in opps:
            if not o.get("reached"):
                continue
            sn = o["snapshot"]
            for c in CONDS:
                cc, ss, rec = CP.condition_input(c, sn)
                pay = sel.api_payload(cc, ss)
                for r in range(REPEATS):
                    cell = f"{o['opp_id']}|{c}|r{r}"
                    if cell in done:
                        continue
                    sel.call_meta = {"cell": cell, "experiment": "compress"}
                    d_recorder.REC.trial_ctx = {"cell": cell}
                    row = {"cell": cell, "opp_id": o["opp_id"], "seq_id": o["seq_id"], "cond": c, "repeat": r, "group": o["group"],
                           "branch": sn["gate"]["branch"], "payload_sha": GD2.payload_hash(pay), "est_tokens": est(pay),
                           "memory": (rec.get("memory") if c == "C" else None)}
                    try:
                        x = sel.select(cc, ss, f"compress_{c}")
                        row.update(status="ok", candidate_id=x["candidate_id"], attempts=x["meta"]["attempts"], call_ids="|".join(x["meta"]["call_ids"]),
                                   cost_usd=x["meta"]["cost_usd_all_attempts"], prompt_tokens=x["meta"]["usage"]["prompt_tokens"],
                                   completion_tokens=x["meta"]["usage"]["completion_tokens"], latency_ms=round(x["meta"]["latency_ms"], 1),
                                   reason=x["rationale"], **score(o, sn["common"], x["candidate_id"]))
                    except SelectorError as ex:
                        row.update(status=f"selector_error:{ex.code}", errors="|".join(ex.meta.get("errors") or []),
                                   cost_usd=round(sum(y.get("cost_usd") or 0 for y in ex.meta.get("attempt_log") or []), 6))
                        if ex.code in ("budget_exceeded", "call_limit"):
                            stop = {"at": cell, "reason": str(ex)[:300]}
                    _append(out / "selections.jsonl", row)
                    _append(out / "progress.jsonl", {"cell": cell, "status": row["status"], "resend": bool(a.retry_technical and cell in prog)})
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
    meta = {"version": VERSION, "api_cells": len(plan["api_cells"]), "terminal": sum(1 for c in plan["api_cells"] if c in prog and prog[c]["status"] in TERMINAL),
            "new": n_new, "stopped": stop, "gate": info, "complete": stop is None and all(c in prog and prog[c]["status"] in TERMINAL for c in plan["api_cells"])}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: meta[k] for k in ("api_cells", "terminal", "new", "stopped", "complete")}, ensure_ascii=False, default=str))


# ===================================================================== 費用（状態形成込み）
def interp_increment(api_calls_file, price):
    """解釈器の呼び出しごとに、状態用の抽出（interp-prompt-v6 の追加規則・スキーマ・出力の stated の欄）に固有の推定トークンと費用。
    v5 の本文との差（システム文の追加 STATED_RULE_V6 と output_schema の追加）× 入力単価 ＋ 応答の stated_distances・stated_retract の欄 × 出力単価。
    推定（estimate_tokens × 0.791）で、実測ではない。"""
    rows = []
    sys_add = round((len(PROMPT_V6.encode()) - len(PROMPT_V5.encode())) / 2.5 * CAL)
    schema_add = round(len(json.dumps(NL.STATED_SCHEMA, ensure_ascii=False).encode()) / 2.5 * CAL)
    for r in _jsonl(api_calls_file):
        led = r["ledger"]
        if led.get("role") != "interpreter":
            continue
        content = (((r.get("transport") or {}).get("response") or {}).get("choices") or [{}])[0].get("message", {}).get("content") or "{}"
        try:
            data = json.loads(content)
        except ValueError:
            data = {}
        out_part = json.dumps({k: data.get(k) for k in ("stated_distances", "stated_retract")}, ensure_ascii=False)
        out_tok = round(len(out_part.encode()) / 2.5 * CAL)
        inc_usd = (sys_add + schema_add) * price["input"] / 1e6 + out_tok * price["output"] / 1e6
        rows.append({"call_id": r["call_id"], "seq": (r.get("context") or {}).get("seq"), "status": led.get("status"),
                     "cost_usd": (led.get("cost_usd") or 0) + (led.get("cost_reserved_usd") or 0), "prompt_tokens": led.get("prompt_tokens"),
                     "cached_tokens": led.get("cached_tokens"), "completion_tokens": led.get("completion_tokens"), "latency_ms": led.get("latency_ms"),
                     "state_increment_input_tokens": sys_add + schema_add, "state_increment_output_tokens": out_tok, "state_increment_usd": inc_usd})
    return rows, {"system_prompt_add_tokens": sys_add, "schema_add_tokens": schema_add}


def report(out_dir, opps_path, hist_dir, cfg):
    out = Path(out_dir)
    opps = {o["opp_id"]: o for o in _jsonl(opps_path)}
    sel = {}
    for r in _jsonl(out / "selections.jsonl"):
        sel[r["cell"]] = r
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    led = {r["call_id"]: r for r in Ledger(ledger_path(cfg), cfg["api"]).records() if r.get("call_id")}
    get = lambda oid, c, r: (lambda x: x if x and x["status"] == "ok" else None)(sel.get(f"{oid}|{c}|r{r}"))
    rep = {"complete": all(c in sel and sel[c]["status"] in TERMINAL for c in plan["api_cells"]), "planned_cells": len(plan["cells"]),
           "failures": dict(Counter(x["status"] for x in sel.values() if x["status"] != "ok")),
           "not_reached": [oid for oid, o in opps.items() if not o.get("reached")]}
    main = {}
    for c in CONDS:
        rows = [(o, get(oid, c, r)) for oid, o in opps.items() for r in range(REPEATS)]
        dfn = [(o, x) for o, x in rows if o.get("truth")]
        main[c] = {"in_interval": sum(1 for o, x in dfn if x and x["success"] == 1), "defined_cells": len(dfn),
                   "misuse_proxy": sum(1 for o, x in rows if x and x["misuse_proxy"]), "restricted_cells": sum(1 for o, x in rows if o.get("restricted")),
                   "no_evidence_non_minimal_move": sum(1 for o, x in rows if x and not o.get("truth") and not o.get("restricted") and x["non_minimal_move"]),
                   "mean_violation_m": round(sum(x["violation_m"] for o, x in dfn if x) / max(sum(1 for o, x in dfn if x), 1), 3),
                   "covered": sum(1 for o, x in dfn if x and x["covered"]),
                   "prompt_tokens_mean": round(sum(x["prompt_tokens"] for o, x in rows if x) / max(sum(1 for o, x in rows if x), 1), 1),
                   "cached_tokens_sum": sum((led.get(cid) or {}).get("cached_tokens") or 0 for o, x in rows if x for cid in (x.get("call_ids") or "").split("|") if cid),
                   "prompt_tokens_sum": sum(x["prompt_tokens"] for o, x in rows if x),
                   "selection_cost_usd": round(sum(float(x.get("cost_usd") or 0) for o, x in rows if x), 6),
                   "latency_ms_mean": round(sum(x["latency_ms"] for o, x in rows if x) / max(sum(1 for o, x in rows if x), 1), 1)}
    rep["main"] = main

    def pairs(c1, c2):
        pc = Counter()
        for oid, o in opps.items():
            if not o.get("truth"):
                continue
            for r in range(REPEATS):
                x1, x2 = get(oid, c1, r), get(oid, c2, r)
                if not (x1 and x2):
                    pc["incomplete"] += 1
                    continue
                pc["better" if x2["success"] > x1["success"] else "worse" if x2["success"] < x1["success"] else "same"] += 1
        return dict(pc)
    rep["pairs"] = {"C_vs_F": pairs("F", "C"), "C_vs_R": pairs("R", "C"), "R_vs_F": pairs("F", "R")}
    per = {}
    for oid, o in opps.items():
        row = {"group": o["group"], "truth": o.get("truth"), "restricted": o.get("restricted")}
        for c in CONDS:
            xs = [get(oid, c, r) for r in range(REPEATS)]
            row[c] = [(x["distance_m"], x["success"], x["misuse_proxy"]) if x else None for x in xs]
            row[c + "_repeat_disagree"] = int(bool(xs[0] and xs[1] and xs[0]["candidate_id"] != xs[1]["candidate_id"]))
        per[oid] = row
    rep["per_opportunity"] = per
    # 費用（状態形成込み）
    price = cfg["api"]["pricing_per_1m"][cfg["roles"]["interpreter"]["model"]]
    inc, inc_meta = interp_increment(Path(hist_dir) / "record" / "api_calls.jsonl", price)
    by_seq = defaultdict(lambda: {"interp_calls": 0, "interp_cost": 0.0, "state_inc_usd": 0.0})
    for r in inc:
        s = by_seq[r["seq"]]
        s["interp_calls"] += 1
        s["interp_cost"] += r["cost_usd"]
        s["state_inc_usd"] += r["state_increment_usd"]
    uses = Counter(o["seq_id"] for o in opps.values() if o.get("reached"))
    sav = defaultdict(list)
    for oid, o in opps.items():
        f = [x for x in (get(oid, "F", r) for r in range(REPEATS)) if x]
        cc = [x for x in (get(oid, "C", r) for r in range(REPEATS)) if x]
        if f and cc:
            sav[o["seq_id"]].append(sum(float(x["cost_usd"]) for x in f) / len(f) - sum(float(x["cost_usd"]) for x in cc) / len(cc))
    costs = {}
    for s, v in by_seq.items():
        per_use = sum(sav[s]) / len(sav[s]) if sav[s] else None
        costs[s] = {**{k: round(x, 6) if isinstance(x, float) else x for k, x in v.items()}, "uses": uses[s],
                    "saving_per_use_usd": round(per_use, 6) if per_use is not None else None,
                    "break_even_uses_estimate": (round(v["state_inc_usd"] / per_use, 1) if per_use and per_use > 0 else None),
                    "break_even_uses_conservative_full_interp": (round(v["interp_cost"] / per_use, 1) if per_use and per_use > 0 else None)}
    rep["costs"] = {"definition": "台帳の費用は設定単価による推計と課金不明分の予約を含む予算管理値で、実請求額ではない。キャッシュの割引は台帳に反映していない（cached_tokens は記録のみ）",
                    "interpreter_increment_meta": inc_meta, "by_sequence": costs,
                    "interpreter_total_usd": round(sum(r["cost_usd"] for r in inc), 6),
                    "state_increment_total_usd_estimate": round(sum(r["state_increment_usd"] for r in inc), 6),
                    "interpreter_cached_tokens": sum(r["cached_tokens"] or 0 for r in inc), "interpreter_prompt_tokens": sum(r["prompt_tokens"] or 0 for r in inc),
                    "interpreter_latency_ms_mean": round(sum(r["latency_ms"] or 0 for r in inc) / max(len(inc), 1), 1)}
    rep["note"] = "制御された人工系列の固定履歴診断。32 セル（区間の定義がある機会は 28）の探索上の集計で、正式な非劣性・同等性は主張しない。反復は独立標本ではない"
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    keys = ["cell", "opp_id", "cond", "repeat", "group", "branch", "status", "candidate_id", "distance_m", "moved_m", "is_min_move", "success", "violation_m",
            "misuse_proxy", "non_minimal_move", "covered", "prompt_tokens", "est_tokens", "cost_usd", "latency_ms", "reason"]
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
    s0 = sub.add_parser("free-check")
    s0.add_argument("--opportunities", required=True)
    s0.add_argument("--out", required=True)
    s0.add_argument("--summary", required=True)
    s1 = sub.add_parser("freeze-pre")
    s1.add_argument("--out", default=str(CV / "freeze_compress_pre_v1.json"))
    s2 = sub.add_parser("histories")
    s2.add_argument("--run-dir", required=True)
    s2.add_argument("--run-id", default="nv15-compress-hist-fake")
    s2.add_argument("--spec", default=str(SPEC))
    s2.add_argument("--fake", action="store_true")
    s2.add_argument("--resume", action="store_true")
    s2.add_argument("--retry-technical", action="store_true")
    s2.add_argument("--freeze", default=str(CV / "freeze_compress_pre_v1.json"))
    s2.add_argument("--budget", default=str(NV / "budget_nextver.json"))
    s3 = sub.add_parser("opportunities")
    s3.add_argument("--run-dir", required=True)
    s3.add_argument("--out", required=True)
    s3.add_argument("--freeze-out", required=True)
    s3.add_argument("--pre-freeze", default=str(CV / "freeze_compress_pre_v1.json"))
    s4 = sub.add_parser("select")
    s4.add_argument("--opportunities", required=True)
    s4.add_argument("--opp-freeze", default=None)
    s4.add_argument("--out-dir", required=True)
    s4.add_argument("--run-id", default="nv15-compress-sel-fake")
    s4.add_argument("--fake", action="store_true")
    s4.add_argument("--retry-technical", action="store_true")
    s4.add_argument("--freeze", default=str(CV / "freeze_compress_pre_v1.json"))
    s4.add_argument("--budget", default=str(NV / "budget_nextver.json"))
    s5 = sub.add_parser("report")
    s5.add_argument("--out-dir", required=True)
    s5.add_argument("--opportunities", required=True)
    s5.add_argument("--hist-dir", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "free-check":
        cmd_free_check(a)
    elif a.cmd == "freeze-pre":
        print(write_freeze(a.out) if not Path(a.out).exists() else check_freeze(a.out))
    elif a.cmd == "histories":
        print(json.dumps(run_histories(a), ensure_ascii=False, default=str)[:1500])
    elif a.cmd == "opportunities":
        opps = SQ.build_opportunities(a.run_dir, SPEC, a.out)
        if Path(a.freeze_out).exists():
            if json.loads(Path(a.freeze_out).read_text(encoding="utf-8"))["opportunities_sha256"] != SQ.sha_file(a.out):
                sys.exit("系列生成の後の凍結が既にあり、機会の表が違う")
        else:
            SQ.post_freeze(a.run_dir, a.out, a.freeze_out, a.pre_freeze)
        print(json.dumps({"opportunities": len(opps), "reached": sum(o["reached"] for o in opps), "outcomes": dict(Counter(o["outcome"] for o in opps)),
                          "branches": dict(Counter(o.get("branch") for o in opps))}, ensure_ascii=False))
    elif a.cmd == "select":
        cmd_select(a)
    else:
        cfg = apply_profile_v15(load_config(SQ.CONFIG), "evaluation_sol", run_id="report")
        r = report(a.out_dir, a.opportunities, a.hist_dir, cfg)
        print(json.dumps({k: v for k, v in r.items() if k != "per_opportunity"}, ensure_ascii=False, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main()
