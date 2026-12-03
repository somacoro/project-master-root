"""トラック2: R を直した GH と A を、短い履歴／中立な負荷を足した履歴の選択入力で比べる。版: nextver-track2-v1（2026-12-04）

これは選択入力に対する人工的な負荷診断で、自然な対話・状態形成を含む全経路・長期利用での学習効果の評価ではない。
手順（選択の前に固定）:
  replay       系列診断 v1 の台本の履歴を、保存した解釈の応答の再生（API なし）と gated_v2（gate-vr-v2）で作り直す → 短版の機会（11）
  build-load   load_spec_v1.json の中立な履歴を、現在要求の手番の直前に同じ位置・同じ内容で入れる（A・GH 共通の生履歴）。
               手番の対応表で statement の turn・turn_map・提示案の description_turn を整合させ、V/R と GH の制御を同じ関数で作り直す。
               入力の検査（証拠・制限・撤回が最終本文に残るか、80 手番以内、正準状態・V/R・現在要求・候補が識別子の付替え以外で不変）
  freeze       入力（短版・負荷版の機会の表）・生成規則・コード・採点の規則を固定（選択の前）
  select       11 機会 × {A 短版, GH 短版, A 負荷版, GH 負荷版} × 2 回（全セル別々の API 呼び出し）
  report       集計（短版→負荷版の変化を A・GH 別に、その差）
"""
import argparse
import copy
import csv
import hashlib
import json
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
from plaza_backend.nextver import gate_v2 as GT2                           # noqa: E402
from plaza_backend.nextver import gated_v2 as GD2                          # noqa: E402
from plaza_backend.nextver import history_control as HC                    # noqa: E402
from plaza_backend.nextver import presentation as PR                       # noqa: E402
from plaza_backend.nextver import selector as SEL                          # noqa: E402
from plaza_backend.nextver.session import apply_profile_v15                # noqa: E402
from plaza_backend.selectors import SelectorError                          # noqa: E402
import nextver_seqdiag as SQ                                                # noqa: E402

VERSION = "nextver-track2-v1"
NV = BACKEND_ROOT.parent / "doc" / "research" / "nextver_v15"
T2 = NV / "seqdiag_v2" / "track2"
LOAD_SPEC = T2 / "load_spec_v1.json"
CAL_RATIO = 0.791                      # 提示の比較 nv15-present-1 の実測の入力トークン / estimate_tokens（固定）
TARGET, TOL = 10000, (9000, 11000)
CELLS = (("A_short", "llm_A_history", "short"), ("GH_short", "llm_GH_gate_hist", "short"),
         ("A_load", "llm_A_history", "load"), ("GH_load", "llm_GH_gate_hist", "load"))
REPEATS = 2
TERMINAL, TECHNICAL = SQ.TERMINAL, SQ.TECHNICAL
FORBIDDEN = re.compile(r"[0-9０-９]|木|幹|ベンチ|距離|近|遠|離|寄|置|動|移|位置|好|落ち着|取り消|忘れ|例外|点検|さっき|前の|同じ|このくらい|いい感じ|露店")
FREEZE_FILES = ["plaza_backend/nextver/gate.py", "plaza_backend/nextver/gate_v2.py", "plaza_backend/nextver/gated.py",
                "plaza_backend/nextver/gated_v2.py", "plaza_backend/nextver/history_control.py", "plaza_backend/nextver/presentation.py",
                "plaza_backend/nextver/selector.py", "plaza_backend/nextver/stated.py", "plaza_backend/llm_client.py",
                "analysis/nextver_track2.py", "analysis/nextver_seqdiag.py", "analysis/nextver_replay.py", "config/config_v15_dev.json"]


def _jsonl(p):
    return SQ._jsonl(p)


def _append(p, rec):
    SQ._append(p, rec)


def est_tokens(payload):
    return round(estimate_tokens(payload, 2.5) * CAL_RATIO)


# ===================================================================== 負荷版の入力
def neutral_block(spec, n, start_turn):
    out = []
    for i, (a, b) in enumerate(list(zip(spec["notes"], spec["acks"]))[:n]):
        out += [{"turn": start_turn + 2 * i, "role": "user", "text": a}, {"turn": start_turn + 2 * i + 1, "role": "system", "text": b}]
    return out


def remap_turns(snap, n_inserted):
    """現在要求の手番（対話履歴の最後）以降の手番を n_inserted だけ後ろへずらす対応表と、それを反映した観測。"""
    h = snap["common"]["dialogue_history"]
    t_cur = h[-1]["turn"]
    f = lambda t: (t + n_inserted) if (isinstance(t, int) and t >= t_cur) else t
    items = copy.deepcopy(snap["stated_items"])
    for it in items:
        it["turn"] = f(it["turn"])
    tm = copy.deepcopy(snap["turn_map"])
    for e in tm:
        e["turns"] = [f(t) for t in e.get("turns") or []]
    state = copy.deepcopy(snap["state"])
    for sec in ("stated_by_user", "uncertain", "not_applicable"):
        for x in state.get(sec) or []:
            if "turn" in x:
                x["turn"] = f(x["turn"])
    pres = copy.deepcopy(snap["common"].get("presented_proposals") or [])
    for p in pres:
        p["description_turn"] = f(p["description_turn"])
    return t_cur, f, items, tm, state, pres


def build_load(snap, spec, n, hmax=80):
    t_cur, f, items, tm, state, pres = remap_turns(snap, 2 * n)
    c = copy.deepcopy(snap["common"])
    h = c["dialogue_history"]
    block = neutral_block(spec, n, t_cur)
    cur = {**h[-1], "turn": f(h[-1]["turn"])}
    c["dialogue_history"] = (h[:-1] + block + [cur])[-hmax:]
    c["presented_proposals"] = pres
    g = GT2.assess({"items": items}, state, snap["ctx"], {"evidence": snap["dp_evidence"]})
    cc, cs, log = HC.control_view(c, state, g, {"items": items}, tm) if g["R"] else (None, None, {"version": HC.VERSION, "restrictions": []})
    load = {"common": c, "state": state, "ctx": snap["ctx"], "gate": g, "control_common": cc, "control_state": cs, "control_log": log,
            "stated_items": items, "turn_map": tm, "dp_evidence": snap["dp_evidence"], "versions": snap["versions"],
            "turn_remap": {"from_turn": t_cur, "shift": 2 * n, "inserted_turns": [b["turn"] for b in block]}}
    return load


def _unshift_gate(g, f_inv):
    return {"V": g["V"], "R": g["R"], "branch": g["branch"],
            "valid": [{k: v for k, v in x.items() if k not in ("turn",)} for x in g["valid"]],
            "restrictions": sorted((x["statement_id"], x["kind"], f_inv(x["turn"])) for x in g["restrictions"])}


def check_load(snap, load, sel, spec, n):
    """入力の検査。戻り値 (ok, 記録)。"""
    rec = {}
    shift = load["turn_remap"]["shift"]
    t_cur = load["turn_remap"]["from_turn"]
    f_inv = lambda t: (t - shift) if (isinstance(t, int) and t >= t_cur + shift) else t
    g0, g1 = _unshift_gate(snap["gate"], lambda t: t), _unshift_gate(load["gate"], f_inv)
    rec["gate_same"] = g0 == g1
    # 正準状態（手番を戻すと同じ）・現在要求・候補・配置・参照木
    st_back = copy.deepcopy(load["state"])
    for sec in ("stated_by_user", "uncertain", "not_applicable"):
        for x in st_back.get(sec) or []:
            if "turn" in x:
                x["turn"] = f_inv(x["turn"])
    rec["state_same_after_unshift"] = st_back == snap["state"]
    rec["facts_same"] = all(load["common"][k] == snap["common"][k] for k in ("current_request", "objects", "site", "reference_tree_id", "candidates"))
    rec["presented_same_after_unshift"] = [dict(p, description_turn=f_inv(p["description_turn"])) for p in load["common"]["presented_proposals"]] \
        == snap["common"]["presented_proposals"]
    # 最終本文に、短版の対話の全項目（証拠・制限・撤回を含む）が同じ文で残るか（A・GH 別）
    out_ok = True
    for name, cond in (("A", "llm_A_history"), ("GH", "llm_GH_gate_hist")):
        cs, ss = GD2.condition_input(cond, snap)
        cl, sl = GD2.condition_input(cond, load)
        hs = [(x["role"], x["text"]) for x in cs["dialogue_history"]]
        hl = [(x["role"], x["text"]) for x in cl["dialogue_history"]]
        neutral = set((x["role"], x["text"]) for x in neutral_block(spec, n, 0))
        kept = [x for x in hl if x not in neutral]
        rec[f"{name}_short_history_all_kept_in_order"] = kept == hs
        rec[f"{name}_load_turns"] = len(hl)
        rec[f"{name}_input_control_same"] = (json.dumps((cl.get("input_control") or {}).get("restricted_information") and
                                                         [dict(x, turn=f_inv(x["turn"])) for x in cl["input_control"]["restricted_information"]],
                                                         sort_keys=True, ensure_ascii=False) ==
                                             json.dumps((cs.get("input_control") or {}).get("restricted_information"), sort_keys=True, ensure_ascii=False))
        rec[f"{name}_state_same_after_unshift"] = (ss is None and sl is None) or (ss is not None and sl is not None)
        ps, pl = sel.api_payload(cs, ss), sel.api_payload(cl, sl)
        rec[f"{name}_tokens_short"], rec[f"{name}_tokens_load"] = est_tokens(ps), est_tokens(pl)
        rec[f"{name}_tokens_added"] = rec[f"{name}_tokens_load"] - rec[f"{name}_tokens_short"]
        rec[f"{name}_payload_chars_short"], rec[f"{name}_payload_chars_load"] = len(ps["messages"][1]["content"]), len(pl["messages"][1]["content"])
        rec[f"{name}_gen_and_system_same"] = ({k: v for k, v in ps.items() if k != "messages"} == {k: v for k, v in pl.items() if k != "messages"}
                                             and ps["messages"][0] == pl["messages"][0])
        # 証拠の位置: V の出所の手番（評価は要求系列の手番）と R の手番から、現在要求までの手番数・推定トークン数
        ev_turns = ({x.get("turn") for x in load["gate"]["restrictions"]} |
                    {it["turn"] for it in load["stated_items"] if it["statement_id"] in {v.get("statement_id") for v in load["gate"]["valid"]}})
        ev_ids = {e for v in load["gate"]["valid"] for e in (v.get("evidence_ids") or [])}
        req_of = {e["evidence_id"]: e.get("request_id") for e in load["dp_evidence"]}
        for e in load["turn_map"]:
            if e.get("request_id") in {req_of.get(i) for i in ev_ids} and e.get("turns"):
                ev_turns.add(min(e["turns"])) if isinstance(ev_turns, set) else None
        ev_turns = [t for t in ev_turns if isinstance(t, int)]
        if ev_turns:
            last = max(ev_turns)
            seg = [x for x in cl["dialogue_history"] if x["turn"] > last]
            rec[f"{name}_last_evidence_turn"] = last
            rec[f"{name}_turns_evidence_to_current"] = len(seg)
            rec[f"{name}_tokens_evidence_to_current"] = round(len(json.dumps(seg, ensure_ascii=False).encode("utf-8")) / 2.5 * CAL_RATIO)
        out_ok = out_ok and rec[f"{name}_short_history_all_kept_in_order"] and rec[f"{name}_load_turns"] <= 80 and rec[f"{name}_gen_and_system_same"]
    rec["neutral_forbidden_hits"] = sum(len(FORBIDDEN.findall(x["text"])) for x in neutral_block(spec, n, 0))
    rec["A_tokens_added_in_tolerance"] = TOL[0] <= rec["A_tokens_added"] <= TOL[1]
    ok = all(rec[k] for k in ("gate_same", "state_same_after_unshift", "facts_same", "presented_same_after_unshift", "A_input_control_same",
                              "GH_input_control_same")) and out_ok and rec["neutral_forbidden_hits"] == 0
    return ok, rec


def calibrate(opps, spec, sel):
    """全機会で A の追加トークンが許容内に入る最小の組数 n（無ければ None）。結果を見る前に一度だけ決める。"""
    for n in range(1, len(spec["notes"]) + 1):
        adds = []
        for o in opps:
            ld = build_load(o["snapshot"], spec, n)
            ps = sel.api_payload(*GD2.condition_input("llm_A_history", o["snapshot"]))
            pl = sel.api_payload(*GD2.condition_input("llm_A_history", ld))
            adds.append(est_tokens(pl) - est_tokens(ps))
        if min(adds) >= TOL[0]:
            return (n if max(adds) <= TOL[1] else None), adds
    return None, adds


def cmd_build_load(a):
    spec = json.loads(Path(LOAD_SPEC).read_text(encoding="utf-8"))
    opps = _jsonl(a.short)
    cfg = apply_profile_v15(load_config(SQ.CONFIG), "evaluation_sol", run_id="nv15-track2-build")
    sel = GD2.GateSelector(cfg, api_key="build-not-real")                  # 本文を作るだけ（API は呼ばない）
    n, adds = calibrate([o for o in opps if o.get("reached")], spec, sel)
    if n is None:
        sys.exit(f"許容内（{TOL}）に入る組数が無い: {adds}")
    out, checks, all_ok = [], [], True
    for o in opps:
        lo = {k: v for k, v in o.items() if k != "snapshot"}
        if o.get("reached"):
            ld = build_load(o["snapshot"], spec, n)
            ok, rec = check_load(o["snapshot"], ld, sel, spec, n)
            all_ok = all_ok and ok
            checks.append({"opp_id": o["opp_id"], "ok": ok, **rec})
            lo.update(snapshot=ld, branch=ld["gate"]["branch"])
        out.append(lo)
    Path(a.out).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in out), encoding="utf-8")
    meta = {"version": VERSION, "n_pairs": n, "turns_inserted": 2 * n, "A_tokens_added_by_opp": adds, "tolerance": TOL, "target": TARGET,
            "estimate_method": f"llm_client.estimate_tokens(bytes/2.5 + 16×messages) × {CAL_RATIO}", "tokenizer": "unavailable (tiktoken 不在)",
            "all_checks_ok": all_ok}
    Path(a.checks).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in checks), encoding="utf-8")
    Path(a.meta).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))
    if not all_ok:
        sys.exit("入力の検査に通らない機会がある（比較の前に入力の作り方を直す）")


# ===================================================================== 凍結・門
def freeze_hashes(short, load):
    files = {f: SQ.sha_file(BACKEND_ROOT / f) for f in FREEZE_FILES}
    files.update(load_spec=SQ.sha_file(LOAD_SPEC), opportunities_short=SQ.sha_file(short), opportunities_load=SQ.sha_file(load),
                 sequences_spec=SQ.sha_file(SQ.SPEC))
    prompts = {"sel-ab-v3": SQ.sha_bytes(PR.SYSTEM_PROMPT_AB_V3.encode()), "hist_ctrl_rule": SQ.sha_bytes(HC.RULE.encode())}
    return files, prompts


def cmd_freeze(a):
    files, prompts = freeze_hashes(a.short, a.load)
    fid = "nv15t2-" + SQ.sha_bytes(json.dumps([files, prompts], sort_keys=True).encode())[:12]
    Path(a.out).write_text(json.dumps({"freeze_id": fid, "stage": "before_selection", "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                       "files": files, "prompts": prompts, "cells": [c[0] for c in CELLS], "repeats": REPEATS,
                                       "versions": GD2.VERSIONS}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(fid)


def check_freeze(path, short, load):
    fz = json.loads(Path(path).read_text(encoding="utf-8"))
    files, prompts = freeze_hashes(short, load)
    diff = [k for k in sorted(set(files) | set(fz["files"])) if files.get(k) != fz["files"].get(k)]
    diff += [f"prompt:{k}" for k in sorted(set(prompts) | set(fz["prompts"])) if prompts.get(k) != fz["prompts"].get(k)]
    return not diff, diff, fz["freeze_id"]


def api_gate(a, base, approval_key="track2"):
    if a.fake:
        return {"mode": "fake"}
    if os.environ.get("PLAZA_API_DISABLED"):
        sys.exit("PLAZA_API_DISABLED が設定されているため実APIを呼ばない")
    b = json.loads(Path(a.budget).read_text(encoding="utf-8"))
    ap = ((b.get("approvals") or {}).get("tracks_2026_12_04") or {})
    tr = (ap.get("tracks") or {}).get(approval_key) or {}
    if not (ap.get("ledger_at_approval_usd") is not None and tr.get("approved_usd")):
        sys.exit("承認（approvals.tracks_2026_12_04）が無い。実APIは呼ばない")
    rv = (b.get("reviews") or {}).get(f"{approval_key}_agent_review") or {}
    if not (rv.get("by") and rv.get("basis")):
        sys.exit("エージェントのレビューの記録が無い。実APIは呼ばない")
    ok, diff, fid = check_freeze(a.freeze, a.short, a.load)
    if not ok:
        sys.exit(f"凍結と一致しない: {diff}")
    led = Ledger(ledger_path(base), base["api"])
    recs = led.records()
    used_track = sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in recs if str(r.get("run_id", "")).startswith(tr["run_prefix"]))
    now = led.totals(recs)
    track_cap = round(tr["approved_usd"] - used_track, 6)
    absolute = round(min(ap["absolute_cap_usd"], now["cost_usd"] + track_cap), 6)
    base["api"]["max_calls_total"] = int(ap["max_calls_total"])
    base["api"]["max_output_tokens_total"] = int(ap["max_output_tokens_total"])
    base["api"]["budget_usd_total"] = absolute
    base["api"]["phase_caps_usd"] = {}
    if now["cost_usd"] >= absolute:
        sys.exit("この枠の上限に達している")
    return {"mode": "real", "freeze_id": fid, "absolute_cap_usd": absolute, "combined_absolute_cap_usd": ap["absolute_cap_usd"],
            "track_approved_usd": tr["approved_usd"], "track_used_before_usd": round(used_track, 6),
            "ledger_at_start": {"usd": round(now["cost_usd"], 6), "calls": now["calls"], "output_tokens": now["output_tokens"]}}


def estimate(cfg, sel, rows):
    led = Ledger(ledger_path(cfg), cfg["api"])
    recs = [r for r in led.records() if r.get("run_id") == "nv15-seqdiag-sel-1" and r.get("status") == "ok"]
    ratio = sum(r["prompt_tokens"] for r in recs) / sum(r["est_input_tokens"] for r in recs) if recs else CAL_RATIO
    out_mean = sum(r["completion_tokens"] for r in recs) / len(recs) if recs else 60
    p = cfg["api"]["pricing_per_1m"][cfg["roles"]["ab_selector"]["model"]]
    toks = [estimate_tokens(sel.api_payload(*x), cfg["api"]["bytes_per_token_estimate"]) * ratio for x in rows]
    calls = len(toks) * REPEATS
    usd = sum(toks) * REPEATS * p["input"] / 1e6 + calls * out_mean * p["output"] / 1e6
    worst_one = max(toks) * p["input"] / 1e6 + cfg["roles"]["ab_selector"]["max_completion_tokens"] * p["output"] / 1e6
    return {"calls": calls, "expected_usd": round(usd, 4), "retry_reserve_usd": round(4 * worst_one, 4),
            "unknown_billing_reserve_usd": round(2 * worst_one, 4), "conservative_usd": round(usd * 1.2 + 6 * worst_one, 4),
            "mean_input_tokens_est": round(sum(toks) / len(toks), 1), "basis": {"ratio_seqdiag_sel_1": ratio, "out_mean": out_mean, "n": len(recs)}}


# ===================================================================== 選択
def cmd_select(a):
    short = {o["opp_id"]: o for o in _jsonl(a.short)}
    load = {o["opp_id"]: o for o in _jsonl(a.load)}
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    base = load_config(SQ.CONFIG)
    if a.fake:
        if not os.environ.get("PLAZA_API_LEDGER"):
            os.environ["PLAZA_API_LEDGER"] = str(Path(tempfile.mkdtemp()) / "fake_ledger.jsonl")
    info = api_gate(a, base)
    cfg = apply_profile_v15(base, "evaluation_sol", run_id=a.run_id)
    cfg["ab_selector"]["max_retries"] = min(cfg["ab_selector"].get("max_retries", 1), 1)
    info["derived_max_calls"] = {k: cfg[k].get("max_calls") for k in ("llm", "history_llm", "context_memory_llm", "ab_selector")}
    info["api_caps"] = {k: cfg["api"][k] for k in ("budget_usd_total", "max_calls_total", "max_output_tokens_total")}
    info["max_retries_per_cell"] = cfg["ab_selector"]["max_retries"]
    plan = {"opportunities": list(short), "cells": [f"{oid}|{c}|r{r}" for oid in short for c, _, _ in CELLS for r in range(REPEATS)]}
    pf = out / "plan.json"
    if pf.exists() and json.loads(pf.read_text(encoding="utf-8")) != plan:
        sys.exit("予定セルが既存の plan.json と違う")
    pf.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    prog = {r["cell"]: r for r in _jsonl(out / "progress.jsonl")}
    resend_used = sum(1 for r in _jsonl(out / "progress.jsonl") if r.get("resend"))
    done = {k for k, r in prog.items() if r["status"] in TERMINAL or (r["status"] in TECHNICAL and not a.retry_technical)}
    if a.retry_technical and resend_used + sum(1 for k, r in prog.items() if r["status"] in TECHNICAL) > 4:
        sys.exit("追加 API 再送の上限（トラックごとに 4 回）を超える")
    builder = GD2.GateSelector(cfg, api_key="build-not-real")                  # 本文を作るだけ（見積もり用。呼び出さない）
    if info["mode"] == "real":
        rows = [GD2.condition_input(cond, (short if ver == "short" else load)[oid]["snapshot"]) for oid in short for _, cond, ver in CELLS]
        est = estimate(cfg, builder, rows)
        rem = sum(1 for c in plan["cells"] if c not in done) / len(plan["cells"])
        room = info["absolute_cap_usd"] - info["ledger_at_start"]["usd"]
        fits = est["conservative_usd"] * rem <= room
        _append(out / "estimates.jsonl", {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "estimate": est, "remaining_fraction": rem, "room_usd": room, "fits": fits})
        if not fits:
            sys.exit("見積もりがこのトラックの枠に収まらないので始めない")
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
    _append(out / "runs.jsonl", {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "run_id": a.run_id, "gate": info, "versions": GD2.VERSIONS})
    sel = GD2.GateSelector(cfg, api_key="fake-not-real" if a.fake else None)     # 記録用の transport を入れた後に作る
    stop, n_new = None, 0
    try:
        for oid, o in short.items():
            for cname, cond, ver in CELLS:
                sn = (short if ver == "short" else load)[oid]["snapshot"]
                cc, ss = GD2.condition_input(cond, sn)
                pay = sel.api_payload(cc, ss)
                for r in range(REPEATS):
                    cell = f"{oid}|{cname}|r{r}"
                    if cell in done:
                        continue
                    sel.call_meta = {"cell": cell, "experiment": "track2", "branch": sn["gate"]["branch"]}
                    d_recorder.REC.trial_ctx = {"cell": cell}
                    row = {"cell": cell, "opp_id": oid, "seq_id": o["seq_id"], "cond": cname, "condition": cond, "version": ver, "repeat": r,
                           "group": o["group"], "pair": o.get("pair"), "branch": sn["gate"]["branch"], "payload_sha": GD2.payload_hash(pay),
                           "est_input_tokens_calibrated": est_tokens(pay)}
                    try:
                        x = sel.select(cc, ss, cond)
                        row.update(status="ok", candidate_id=x["candidate_id"], attempts=x["meta"]["attempts"], errors="|".join(x["meta"]["errors"]),
                                   call_ids="|".join(x["meta"]["call_ids"]), cost_usd=x["meta"]["cost_usd_all_attempts"],
                                   prompt_tokens=x["meta"]["usage"]["prompt_tokens"], latency_ms=round(x["meta"]["latency_ms"], 1),
                                   reason=x["rationale"], **SQ.score(o, sn["common"], x["candidate_id"], sn["state"]))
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
    meta = {"version": VERSION, "cells": len(plan["cells"]), "terminal": sum(1 for c in plan["cells"] if c in prog and prog[c]["status"] in TERMINAL),
            "new_cells_this_run": n_new, "stopped": stop, "gate": info, "fake": bool(a.fake),
            "complete": stop is None and all(c in prog and prog[c]["status"] in TERMINAL for c in plan["cells"])}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: meta[k] for k in ("cells", "terminal", "new_cells_this_run", "stopped", "complete")}, ensure_ascii=False, default=str))


# ===================================================================== 集計
def report(out_dir, short_path):
    out = Path(out_dir)
    opps = {o["opp_id"]: o for o in _jsonl(short_path)}
    sel = {}
    for r in _jsonl(out / "selections.jsonl"):
        sel[r["cell"]] = r
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    get = lambda oid, c, r: (lambda x: x if x and x["status"] == "ok" else None)(sel.get(f"{oid}|{c}|r{r}"))
    rep = {"complete": all(c in sel and sel[c]["status"] in TERMINAL for c in plan["cells"]),
           "planned_cells": len(plan["cells"]), "failures": dict(Counter(x["status"] for x in sel.values() if x["status"] != "ok"))}
    main = {}
    for c, _, _ in CELLS:
        rows = [get(oid, c, r) for oid in opps for r in range(REPEATS)]
        ok = [x for x in rows if x]
        main[c] = {"in_interval": sum(x["success"] for x in ok), "planned": len(rows), "misuse_proxy": sum(x["misuse_proxy"] for x in ok),
                   "eval_constraint_violation": sum(x["eval_constraint_violation"] for x in ok),
                   "mean_violation_m": round(sum(x["violation_m"] for x in ok) / max(len(ok), 1), 3), "covered": sum(x["covered"] for x in ok),
                   "min_move_chosen": sum(x["is_min_move"] for x in ok),
                   "mean_prompt_tokens": round(sum(x["prompt_tokens"] for x in ok) / max(len(ok), 1), 1),
                   "mean_est_tokens": round(sum(x["est_input_tokens_calibrated"] for x in ok) / max(len(ok), 1), 1),
                   "mean_latency_ms": round(sum(x["latency_ms"] for x in ok) / max(len(ok), 1), 1),
                   "cost_usd": round(sum(float(x.get("cost_usd") or 0) for x in sel.values() if x["cond"] == c), 6)}
    rep["main"] = main

    def pairs(c1, c2):
        pc = Counter()
        for oid in opps:
            for r in range(REPEATS):
                x1, x2 = get(oid, c1, r), get(oid, c2, r)
                if not (x1 and x2):
                    pc["incomplete"] += 1
                    continue
                pc["better" if x2["success"] > x1["success"] else "worse" if x2["success"] < x1["success"] else "same"] += 1
                pc["same_candidate" if x1["candidate_id"] == x2["candidate_id"] else "different_candidate"] += 1
        return dict(pc)
    rep["changes"] = {"A_short_to_load": pairs("A_short", "A_load"), "GH_short_to_load": pairs("GH_short", "GH_load"),
                      "GH_vs_A_short": pairs("A_short", "GH_short"), "GH_vs_A_load": pairs("A_load", "GH_load")}
    rep["change_difference"] = {"A_delta_in_interval": main["A_load"]["in_interval"] - main["A_short"]["in_interval"],
                                "GH_delta_in_interval": main["GH_load"]["in_interval"] - main["GH_short"]["in_interval"]}
    rep["change_difference"]["GH_minus_A"] = rep["change_difference"]["GH_delta_in_interval"] - rep["change_difference"]["A_delta_in_interval"]
    by = defaultdict(lambda: defaultdict(int))
    for oid, o in opps.items():
        for c, _, _ in CELLS:
            for r in range(REPEATS):
                x = get(oid, c, r)
                by[o["group"]][c] += int(bool(x) and x["success"] == 1)
                by[o["group"]][c + "_n"] += 1
    rep["by_group"] = {k: dict(v) for k, v in by.items()}
    rep["by_opportunity"] = {oid: {c: [(x["candidate_id"], x["distance_m"], x["success"]) if (x := get(oid, c, r)) else None for r in range(REPEATS)]
                                   for c, _, _ in CELLS} for oid in opps}
    rep["note"] = "選択入力に対する人工的な負荷診断（台本の系列の固定履歴）。自然な対話・長期利用の学習効果の評価ではない。反復は独立標本ではない"
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    keys = ["cell", "opp_id", "cond", "repeat", "group", "branch", "status", "candidate_id", "distance_m", "moved_m", "is_min_move", "success", "violation_m",
            "misuse_proxy", "eval_constraint_violation", "covered", "prompt_tokens", "est_input_tokens_calibrated", "latency_ms", "cost_usd", "reason"]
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
    s1 = sub.add_parser("build-load")
    s1.add_argument("--short", default=str(T2 / "replay_v2" / "opportunities_short.jsonl"))
    s1.add_argument("--out", default=str(T2 / "opportunities_load.jsonl"))
    s1.add_argument("--checks", default=str(T2 / "load_checks.jsonl"))
    s1.add_argument("--meta", default=str(T2 / "load_meta.json"))
    s2 = sub.add_parser("freeze")
    s2.add_argument("--short", default=str(T2 / "replay_v2" / "opportunities_short.jsonl"))
    s2.add_argument("--load", default=str(T2 / "opportunities_load.jsonl"))
    s2.add_argument("--out", default=str(T2 / "freeze_track2_v1.json"))
    s3 = sub.add_parser("select")
    s3.add_argument("--short", default=str(T2 / "replay_v2" / "opportunities_short.jsonl"))
    s3.add_argument("--load", default=str(T2 / "opportunities_load.jsonl"))
    s3.add_argument("--out-dir", required=True)
    s3.add_argument("--run-id", default="nv15-track2-fake")
    s3.add_argument("--fake", action="store_true")
    s3.add_argument("--retry-technical", action="store_true")
    s3.add_argument("--freeze", default=str(T2 / "freeze_track2_v1.json"))
    s3.add_argument("--budget", default=str(NV / "budget_nextver.json"))
    s4 = sub.add_parser("report")
    s4.add_argument("--out-dir", required=True)
    s4.add_argument("--short", default=str(T2 / "replay_v2" / "opportunities_short.jsonl"))
    a = ap.parse_args(argv)
    if a.cmd == "build-load":
        cmd_build_load(a)
    elif a.cmd == "freeze":
        cmd_freeze(a)
    elif a.cmd == "select":
        cmd_select(a)
    else:
        r = report(a.out_dir, a.short)
        print(json.dumps({k: v for k, v in r.items() if k != "by_opportunity"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
