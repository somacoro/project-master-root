"""状態の提示だけを変える開発比較（A／B0／B1、固定履歴 28 事例 × 2 回）。版: nextver-presentation-compare-v1（2026-12-03 深夜）

- 入力は v15 開発診断（dev-diag-1）で保存した、各機会の共通入力（履歴・配置・参照木・候補の順と ID・提示案の距離・現在の要求）と
  B の状態（b-state-v1）をそのまま使う。解釈器・D の API 呼び出しはしない（再構成をやり直さない）。
- 条件: A（状態欄 null）／B0（同じ状態＋sel-ab-v2 の説明を reading_guide に移したもの）／B1（同じ観測事実の提示だけを変えたもの）。
  共通プロンプトは A を含めて sel-ab-v3（presentation.py）。モデル・生成設定・候補は同じ。
- 予定セル・完了セル・送受信の本文（認証ヘッダーなし）・全試行の生応答・費用を 1 件ずつ追記し、再開で完了セルを再課金しない。
- 開始の前に、本文の大きさと台帳の実測単価から費用・呼び出し・出力トークンを見積もり、承認の残りに収まらなければ始めない。
- 状態欄以外の入力に差があれば、その事例を実行せずに止める。
これは提示方法の開発比較で、有効性・通常の訂正からの学習・対話の負担の改善の根拠にはしない。
"""
import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import BACKEND_ROOT, ledger_path, load_config     # noqa: E402
from plaza_backend.llm_client import Ledger, estimate_tokens               # noqa: E402
from plaza_backend.nextver import presentation as PR                       # noqa: E402
from plaza_backend.nextver import selector as SEL                          # noqa: E402
from plaza_backend.nextver.session import apply_profile_v15                # noqa: E402
from plaza_backend.selectors import SelectorError                          # noqa: E402
import nextver_fixed_history as FH                                         # noqa: E402

VERSION = "nextver-presentation-compare-v1"
NV = BACKEND_ROOT.parent / "doc" / "research" / "nextver_v15"
SNAPS = NV / "dev-diag-1" / "snapshots.jsonl"
CASES = NV / "dev_cases_v1.json"
CONFIG = BACKEND_ROOT / "config" / "config_v15_dev.json"
A, B0, B1 = "llm_A_history", "llm_B0_state", "llm_B1_state"
CONDS = (A, B0, B1)
REPEATS = 2
FREEZE_FILES = ["plaza_backend/nextver/presentation.py", "plaza_backend/nextver/selector.py", "plaza_backend/llm_client.py",
                "analysis/nextver_presentation_compare.py", "analysis/nextver_fixed_history.py", "analysis/d_recorder.py",
                "config/config_v15_dev.json", "personas/personas_dist_eval_v1.json"]


def states_for(snap):
    st = snap["state"]
    return {A: None, B0: PR.present_b0(st), B1: PR.present_b1(st)}


def freeze_hashes():
    h = lambda b: hashlib.sha256(b).hexdigest()
    files = {f: h((BACKEND_ROOT / f).read_bytes()) for f in FREEZE_FILES}
    files["snapshots"] = h(SNAPS.read_bytes())
    files["cases"] = h(CASES.read_bytes())
    prompts = {PR.PROMPT_VERSION_V3: h(PR.SYSTEM_PROMPT_AB_V3.encode()), "b0_reading_guide": h(json.dumps(PR.B0_READING_GUIDE, ensure_ascii=False).encode()),
               "b1_reading_guide": h(json.dumps(PR.B1_READING_GUIDE, ensure_ascii=False).encode())}
    return files, prompts


def write_freeze(path):
    files, prompts = freeze_hashes()
    fid = "nv15pres-" + hashlib.sha256(json.dumps([files, prompts], sort_keys=True).encode()).hexdigest()[:12]
    Path(path).write_text(json.dumps({"freeze_id": fid, "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "files": files, "prompts": prompts,
                                      "conditions": list(CONDS), "repeats": REPEATS, "version": VERSION, "presentation": PR.VERSION},
                                     ensure_ascii=False, indent=1), encoding="utf-8")
    return fid


def check_freeze(path):
    fz = json.loads(Path(path).read_text(encoding="utf-8"))
    files, prompts = freeze_hashes()
    diff = [k for k in sorted(set(files) | set(fz["files"])) if files.get(k) != fz["files"].get(k)]
    diff += [f"prompt:{k}" for k in sorted(set(prompts) | set(fz["prompts"])) if prompts.get(k) != fz["prompts"].get(k)]
    return not diff, diff, fz["freeze_id"]


def estimate(cfg, snaps):
    """開始前の見積もり。本文の推定入力（台帳と同じ式）× 実測の比、出力は v15 開発診断の選択の実測の平均。"""
    led = Ledger(ledger_path(cfg), cfg["api"])
    recs = [r for r in led.records() if r.get("run_id") == "nv15-dev-diag-1" and r.get("purpose") == "ab_select" and r.get("status") == "ok"]
    ratio = sum(r["prompt_tokens"] for r in recs) / sum(r["est_input_tokens"] for r in recs)
    out_mean = sum(r["completion_tokens"] for r in recs) / len(recs)
    out_max = max(r["completion_tokens"] for r in recs)
    p = cfg["api"]["pricing_per_1m"][cfg["roles"]["ab_selector"]["model"]]
    sel = PR.ABSelectorV3.__new__(PR.ABSelectorV3)
    per = defaultdict(list)
    for s in snaps:
        for cond, stv in states_for(s).items():
            msgs = PR.ABSelectorV3.messages(sel, s["common"], stv)
            per[cond].append(estimate_tokens({"messages": msgs}, cfg["api"]["bytes_per_token_estimate"]) * ratio)
    exp = {c: sum(v) * REPEATS * p["input"] / 1e6 + len(v) * REPEATS * out_mean * p["output"] / 1e6 for c, v in per.items()}
    calls = sum(len(v) for v in per.values()) * REPEATS
    usd = sum(exp.values())
    worst_retry = 0.10 * usd
    return {"per_condition_usd": exp, "mean_input_tokens": {c: sum(v) / len(v) for c, v in per.items()}, "calls": calls,
            "expected_usd": usd, "conservative_usd": usd * 1.3 + worst_retry, "output_tokens_expected": calls * out_mean,
            "output_tokens_conservative": calls * 1.3 * out_max, "basis": {"ratio_actual_to_est": ratio, "out_mean": out_mean, "n": len(recs)}}


def _gate(a, base):
    if a.fake:
        return {"mode": "fake"}
    if os.environ.get("PLAZA_API_DISABLED"):
        sys.exit("PLAZA_API_DISABLED が設定されているため実APIを呼ばない")
    b = json.loads(Path(a.budget).read_text(encoding="utf-8"))
    ap = (b.get("approvals") or {}).get("presentation_compare") or {}
    if any(ap.get(k) is None for k in ("approved_usd", "ledger_at_approval_usd", "max_calls_total", "max_output_tokens_total")) or not ap["approved_usd"] > 0:
        sys.exit("提示の比較の承認（approvals.presentation_compare）が無い。実APIは呼ばない")
    rv = (b.get("reviews") or {}).get("presentation_compare_agent_review") or {}
    if not (rv.get("by") and rv.get("basis")):
        sys.exit("エージェントのレビューの記録（reviews.presentation_compare_agent_review）が無い。実APIは呼ばない")
    ok, diff, fid = check_freeze(a.freeze)
    if not ok:
        sys.exit(f"凍結と一致しない: {diff}")
    base["api"]["max_calls_total"] = int(ap["max_calls_total"])
    base["api"]["max_output_tokens_total"] = int(ap["max_output_tokens_total"])
    absolute = round(ap["ledger_at_approval_usd"] + ap["approved_usd"], 6)
    base["api"]["budget_usd_total"] = absolute
    base["api"]["phase_caps_usd"] = {}
    now = Ledger(ledger_path(base), base["api"]).totals()
    if now["cost_usd"] >= absolute:
        sys.exit(f"台帳 {now['cost_usd']:.6f} が絶対上限 {absolute} に達している")
    return {"mode": "real", "freeze_id": fid, "absolute_cap_usd": absolute, "ledger_at_approval_usd": ap["ledger_at_approval_usd"],
            "ledger_at_start": {"usd": round(now["cost_usd"], 6), "calls": now["calls"], "output_tokens": now["output_tokens"]},
            "approval_quote": ap.get("quote"), "review_by": rv.get("by")}


def b1_storage_hits(b1, d):
    """選んだ距離が、B1 の各保存の扱いの発言の範囲（点は ±0.5m）に入るか（同じ事実なので全条件で同じ基準）。"""
    out = Counter()
    if d is None or not b1:
        return {}
    for r in b1.get("user_statements") or []:
        inside = (r["range_m"][0] <= d <= r["range_m"][1]) if r.get("range_m") else (r.get("value_m") is not None and abs(d - r["value_m"]) <= 0.5)
        if inside:
            out[r["system_storage"]["status"]] += 1
    return {f"chosen_in_{k}": int(v > 0) for k, v in out.items()}


def run(a):
    snaps_all = {}
    for l in open(SNAPS, encoding="utf-8"):
        s = json.loads(l)
        snaps_all[s["case_id"]] = s
    cases = {c["case_id"]: c for c in json.loads(CASES.read_text(encoding="utf-8"))["cases"]}
    order = [c for c in cases if c in snaps_all]
    pick = set(a.only.split(",")) if a.only else None
    todo = [c for c in order if not pick or c in pick]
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
    info["generation"] = {k: cfg["roles"]["ab_selector"].get(k) for k in ("model", "max_completion_tokens", "reasoning_effort", "json_mode")}
    plan = {"conditions": list(CONDS), "repeats": REPEATS, "cases": order, "cells": [f"{c}|{cond}|r{r}" for c in order for cond in CONDS for r in range(REPEATS)]}
    pf = out / "plan.json"
    if pf.exists():
        if json.loads(pf.read_text(encoding="utf-8")) != plan:
            sys.exit("予定セルが既存の plan.json と違う（条件・試行数・事例を実行中に変えない）")
    else:
        pf.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    prog = {r["cell"]: r for r in FH._jsonl(out / "progress.jsonl")}
    done = {k for k, r in prog.items() if r["status"] in FH.TERMINAL or (r["status"] in FH.TECHNICAL and not a.retry_technical)}
    if info["mode"] == "real":
        est = estimate(cfg, [snaps_all[c] for c in order])
        remaining_cells = sum(1 for c in plan["cells"] if c not in done)
        scale = remaining_cells / len(plan["cells"])
        room = info["absolute_cap_usd"] - info["ledger_at_start"]["usd"]
        need = {"usd": est["conservative_usd"] * scale, "calls": math.ceil(est["calls"] * scale * 1.2),
                "output_tokens": est["output_tokens_conservative"] * scale}
        fits = {"usd": need["usd"] <= room, "calls": info["ledger_at_start"]["calls"] + need["calls"] <= cfg["api"]["max_calls_total"],
                "output_tokens": info["ledger_at_start"]["output_tokens"] + need["output_tokens"] <= cfg["api"]["max_output_tokens_total"]}
        FH._append(out / "estimates.jsonl", {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "estimate": est, "remaining_cells": remaining_cells,
                                             "need": need, "room_usd": room, "fits": fits})
        if not all(fits.values()):
            sys.exit(f"見積もりが上限に収まらないので始めない: {fits}")
        info["estimate_expected_usd"], info["estimate_conservative_usd"] = round(est["expected_usd"], 4), round(est["conservative_usd"], 4)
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
    FH._append(out / "runs.jsonl", {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "run_id": a.run_id, "only": a.only, "gate": info,
                                    "already_done_cells": len(done)})
    stop, n_new, t0 = None, 0, time.time()
    try:
        sel = PR.ABSelectorV3(cfg, api_key="fake-not-real" if a.fake else None)
        for cid in todo:
            s = snaps_all[cid]
            c = cases[cid]
            sts = states_for(s)
            pa = sel.api_payload(s["common"], None)
            checks = {k: SEL.payloads_differ_only_in_state(pa, sel.api_payload(s["common"], sts[k])) for k in (B0, B1)}
            if not all(v[0] for v in checks.values()):
                for cond in CONDS:
                    for r in range(REPEATS):
                        FH._append(out / "progress.jsonl", {"cell": f"{cid}|{cond}|r{r}", "status": "not_run_input_mismatch",
                                                            "diff": {k: v[1] for k, v in checks.items()}})
                stop = {"at": cid, "stage": "input_check", "reason": "状態欄以外の入力差"}
                break
            b1_facts = PR.b1_has_facts(sts[B1])
            for cond in CONDS:
                for r in range(REPEATS):
                    cell = f"{cid}|{cond}|r{r}"
                    if cell in done:
                        continue
                    sel.call_meta = {"case_id": cid, "repeat": r, "cell": cell, "experiment": "presentation_compare"}
                    d_recorder.REC.trial_ctx = {"cell": cell}
                    msgs = sel.messages(s["common"], sts[cond])
                    row = {"cell": cell, "case_id": cid, "category": c["category"], "persona": c["persona"], "task": c["task"], "group": c["group"],
                           "condition": cond, "repeat": r, "b0_state_class": s["state_class"], "b1_has_facts": int(b1_facts),
                           "held_items": sum(1 for x in s["state"]["uncertain"] if x["kind"] == "stated_scope_unknown"),
                           "estimate_status": (s["state"].get("estimated_boundaries") or {}).get("status"),
                           "payload_chars": len(json.dumps(msgs, ensure_ascii=False)), "common_sha": SEL.sha(SEL.normalized_without_state(pa)),
                           "state_sha": SEL.sha(sts[cond]) if sts[cond] is not None else None}
                    try:
                        x = sel.select(s["common"], sts[cond], cond)
                        sc = FH.score(c, s["common"], x["candidate_id"])
                        row.update(status="ok", candidate_id=x["candidate_id"], attempts=x["meta"]["attempts"], errors="|".join(x["meta"]["errors"]),
                                   call_ids="|".join(x["meta"]["call_ids"]), cost_usd=x["meta"]["cost_usd_all_attempts"],
                                   prompt_tokens=x["meta"]["usage"]["prompt_tokens"], completion_tokens=x["meta"]["usage"]["completion_tokens"],
                                   latency_ms=round(x["meta"]["latency_ms"], 1), reason=x["rationale"], **sc,
                                   **b1_storage_hits(sts[B1], sc["distance_m"]), attempt_log=x["meta"]["attempt_log"])
                    except SelectorError as ex:
                        row.update(status=f"selector_error:{ex.code}", errors="|".join(ex.meta.get("errors") or []), attempt_log=ex.meta.get("attempt_log"),
                                   cost_usd=round(sum(y.get("cost_usd") or 0 for y in ex.meta.get("attempt_log") or []), 6))
                        if ex.code in ("budget_exceeded", "call_limit"):
                            stop = {"at": cell, "stage": "selection", "reason": str(ex)[:300]}
                    FH._append(out / "selections.jsonl", row)
                    FH._append(out / "progress.jsonl", {"cell": cell, "status": row["status"]})
                    n_new += 1
                    if stop:
                        break
                if stop:
                    break
            if stop:
                break
    finally:
        llm_client.http_transport, llm_client.Ledger.append = orig_io
    prog = {r["cell"]: r for r in FH._jsonl(out / "progress.jsonl")}
    meta = {"version": VERSION, "presentation": PR.VERSION, "prompt": PR.PROMPT_VERSION_V3, "planned_cells": len(plan["cells"]),
            "terminal_cells": sum(1 for r in prog.values() if r["status"] in FH.TERMINAL), "new_cells_this_run": n_new, "stopped": stop,
            "complete": stop is None and all(cell in prog and prog[cell]["status"] in FH.TERMINAL for cell in plan["cells"]),
            "gate": info, "seconds_this_run": round(time.time() - t0, 1), "fake": bool(a.fake),
            "note": "状態の提示方法だけを変える開発比較（固定履歴・開発データ）。有効性・学習・対話の負担の改善の根拠にしない"}
    if fake:
        meta["fake_calls"] = dict(Counter(fake.calls))
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    FH._append(out / "runs.jsonl", {"ended": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "stopped": stop, "new_cells": n_new})
    return meta


def report(out_dir):
    out = Path(out_dir)
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    sel = {}
    for r in FH._jsonl(out / "selections.jsonl"):
        sel[r["cell"]] = r
    cells = plan["cells"]
    ok = lambda c: c in sel and sel[c]["status"] == "ok"
    rep = {"cells": {"planned": len(cells), "attempted": sum(1 for c in cells if c in sel), "not_run": sum(1 for c in cells if c not in sel),
                     "by_status": dict(Counter(sel[c]["status"] if c in sel else "not_run" for c in cells))}}
    by_cond = {}
    for cond in CONDS:
        rows = [sel[c] for c in cells if f"|{cond}|" in c and ok(c)]
        d = [r for r in rows if r["success"] != ""]
        by_cond[cond] = {"ok": len(rows), "ok_with_interval": len(d), "success": sum(1 for r in d if r["success"] == 1),
                         "misuse_proxy": sum(int(r["misuse_proxy"]) for r in rows),
                         "misuse_opportunities": sum(1 for r in rows if r["group"] in ("misuse_suppression", "undefined_interval")),
                         "mean_prompt_tokens": round(sum(r.get("prompt_tokens") or 0 for r in rows) / max(len(rows), 1), 1),
                         "mean_payload_chars": round(sum(r["payload_chars"] for r in rows) / max(len(rows), 1), 1),
                         "cost_usd": round(sum(float(sel[c].get("cost_usd") or 0) for c in cells if f"|{cond}|" in c and c in sel), 6),
                         "mean_latency_ms": round(sum(r.get("latency_ms") or 0 for r in rows) / max(len(rows), 1), 1),
                         "retried_cells": sum(1 for r in rows if (r.get("attempts") or 1) > 1),
                         "chosen_in": dict(Counter(k for r in rows for k in r if k.startswith("chosen_in_") and r[k]))}
    rep["by_condition"] = by_cond

    def pairs(x, y):
        res = Counter()
        for c in plan["cases"]:
            for r in range(plan["repeats"]):
                a_, b_ = sel.get(f"{c}|{x}|r{r}"), sel.get(f"{c}|{y}|r{r}")
                if not (a_ and b_ and a_["status"] == b_["status"] == "ok"):
                    res["incomplete"] += 1
                    continue
                if a_["success"] == "":
                    res["undefined"] += 1
                    continue
                res["better" if b_["success"] > a_["success"] else "worse" if b_["success"] < a_["success"] else "same"] += 1
        return dict(res)
    rep["pairs"] = {"B0_vs_A": pairs(A, B0), "B1_vs_A": pairs(A, B1), "B1_vs_B0": pairs(B0, B1),
                    "note": "同じ事例・反復の対。better は右の条件だけ成功。完全な対だけ。同じ対話由来の機会・反復は独立標本ではない"}
    cases, vary = [], Counter()
    for c in plan["cases"]:
        row = {"case_id": c}
        for cond in CONDS:
            rs = [sel.get(f"{c}|{cond}|r{r}") for r in range(plan["repeats"])]
            rs = [r for r in rs if r and r["status"] == "ok"]
            if not rs:
                continue
            row.update(category=rs[0]["category"], group=rs[0]["group"], b0_state_class=rs[0]["b0_state_class"], b1_has_facts=rs[0]["b1_has_facts"],
                       held_items=rs[0]["held_items"], estimate_status=rs[0]["estimate_status"])
            succ = [r["success"] for r in rs]
            row[f"{cond}_success"] = "" if "" in succ else sum(succ)
            row[f"{cond}_distances"] = [r["distance_m"] for r in rs]
            row[f"{cond}_misuse"] = sum(int(r["misuse_proxy"]) for r in rs)
            if len({r["candidate_id"] for r in rs}) > 1:
                vary[cond] += 1
        cases.append(row)
    rep["repeat_disagreement_cases"] = {"by_condition": dict(vary), "note": "同じ事例の 2 回で選んだ候補が違った事例の数"}

    def stype(r):
        if r.get("group") == "undefined_interval":
            return "区間未定義"
        if r.get("b0_state_class") == "correct_band_applied":
            return "明示帯（正しい帯が適用）"
        if r.get("held_items"):
            return "保留あり"
        if str(r.get("b0_state_class", "")).startswith("evaluation_estimate_only"):
            return "評価の推定だけ（" + str(r.get("estimate_status")) + "）"
        return "情報なし・その他"
    by_type, by_cat = defaultdict(Counter), defaultdict(Counter)
    for r in cases:
        if "category" not in r:            # まだ選択の無い事例（途中まで）
            continue
        for cond in CONDS:
            v = r.get(f"{cond}_success")
            if v not in (None, ""):
                by_type[stype(r)][cond] += v
                by_type[stype(r)][cond + "_n"] += 2
                by_cat[r["category"]][cond] += v
                by_cat[r["category"]][cond + "_n"] += 2
            by_cat[r.get("category")][cond + "_misuse"] += r.get(f"{cond}_misuse", 0)
    rep["by_state_type"] = {k: dict(v) for k, v in by_type.items()}
    rep["by_category"] = {k: dict(v) for k, v in sorted(by_cat.items())}
    nf = [r for r in cases if "category" in r and not r.get("b1_has_facts")]
    rep["b1_without_facts"] = {"cases": len(nf), "case_ids": [r["case_id"] for r in nf],
                               "note": "B1 が A に足す観測事実を持たない事例。その成績を状態による追加利益とは数えない"}
    rep["note"] = ("状態の提示方法だけを変える開発比較（固定履歴・開発データ 28 事例）。B1 が A と同等へ戻るだけなら『悪化の緩和』。"
                   "有効性・通常の訂正からの学習・対話の負担の改善はこの診断だけで主張しない")
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    import csv
    keys = list(dict.fromkeys(k for r in cases for k in r))
    with open(out / "cases.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in cases:
            w.writerow({k: (json.dumps(v) if isinstance(v, list) else v) for k, v in r.items()})
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s0 = sub.add_parser("freeze")
    s0.add_argument("--out", required=True)
    s1 = sub.add_parser("run")
    s1.add_argument("--out-dir", required=True)
    s1.add_argument("--run-id", default="nv15-present-fake")
    s1.add_argument("--fake", action="store_true")
    s1.add_argument("--only", default=None)
    s1.add_argument("--retry-technical", action="store_true")
    s1.add_argument("--freeze", default=str(NV / "freeze_present_v1.json"))
    s1.add_argument("--budget", default=str(NV / "budget_nextver.json"))
    s2 = sub.add_parser("report")
    s2.add_argument("--out-dir", required=True)
    s3 = sub.add_parser("estimate")
    a = ap.parse_args(argv)
    if a.cmd == "freeze":
        print(write_freeze(a.out))
    elif a.cmd == "run":
        m = run(a)
        print(json.dumps({k: m[k] for k in ("planned_cells", "terminal_cells", "new_cells_this_run", "stopped", "complete", "seconds_this_run")},
                         ensure_ascii=False))
    elif a.cmd == "estimate":
        cfg = apply_profile_v15(load_config(CONFIG), "evaluation_sol")
        snaps = [json.loads(l) for l in open(SNAPS, encoding="utf-8")]
        print(json.dumps(estimate(cfg, snaps), ensure_ascii=False, default=str))
    else:
        print(json.dumps(report(a.out_dir), ensure_ascii=False)[:4000])


if __name__ == "__main__":
    main()
