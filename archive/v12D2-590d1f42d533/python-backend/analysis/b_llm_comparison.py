"""B比較 v2: 好み利用なし／履歴LLM（実API）／明示的選好状態 を同じ共通候補集合で比較する（数理的模擬利用者）。
事前登録: doc/research/b_llm_comparison_prereg_2026-11-21.md

トラック:
  structured: 好み表明・編集は人手ラベルの構造化入力（解釈器を通さない）。発話文は観察可能な履歴として残る。候補選択の切り分け。
  nl: 同じ台本を実LLM解釈器で解釈（自然言語からの一連の経路）。解釈は全条件で共通（記録を1回作る）。
記録は使用中 no_preference のセッションで作り（提案は好みに依存しない）、最後の曖昧要求で共通候補集合を生成し、各条件が選ぶ。
履歴LLMは同じ入力に対して R 回独立に呼ぶ（temperature 既定1のため非決定的）。失敗は失敗として記録し、別方式に切り替えない。

使い方（実API、master-moc 環境）:
  /opt/miniconda3/envs/master-moc/bin/python analysis/b_llm_comparison.py --profile evaluation_sol --split evaluation --track structured --repeats 2 --run-id <id>
"""
import argparse
import copy
import csv
import json
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plaza_backend.config import apply_api_profile, ledger_path, load_config     # noqa: E402
from plaza_backend.llm_client import Ledger                                       # noqa: E402
from plaza_backend.llm_interpreter import LLMInterpreter, ProviderError           # noqa: E402
from plaza_backend.planner import PlanError, site_diagonal                        # noqa: E402
from plaza_backend.selectors import HistoryLLMSelector, SelectorError, select_by_weights   # noqa: E402
from plaza_backend.session import SessionService                                  # noqa: E402
from b_comparison import PROFILES, layouts, u_star                               # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
B1, B2 = ["bench-001"], ["bench-002"]
AMBIG = "このベンチをいい感じに配置して"
LBL = {"shade": ("shade_proximity", 1), "avoid_shade": ("shade_proximity", -1), "center": ("central_openness", 1)}
STATEMENT = {"shade": "木陰が好き", "avoid_shade": "木から離れて座る方が好き", "center": "中央の余白が好き"}
RELATED = {"shade": ("このベンチを木へ近づけて", {"action": "approach", "reference_type_id": "tree"}),
           "avoid_shade": ("このベンチを木から離して", {"action": "retreat", "reference_type_id": "tree"}),
           "center": ("このベンチで中央を空けて", {"action": "clear_center"}),
           "none": ("少し右へ動かして", {"action": "move_delta", "delta_m": {"x": 1.0, "z": 0.0}})}


ALL_CONDS = ("no_preference", "history_llm", "explicit_retained", "explicit_net", "explicit_direct", "oracle")


def step(text, sel=(), intent=None, evidence=None, accept=False, temporary=False):
    return {"text": text, "sel": list(sel), "intent": intent, "evidence": evidence, "accept": accept, "temporary": temporary}


def scenarios(profile):
    pre = []
    if profile in STATEMENT:
        f, p = LBL[profile]
        pre = [step(STATEMENT[profile], evidence=[{"feature_id": f, "polarity": p, "scope": "general"}])]
    rt, ri = RELATED[profile]
    rel = [step(rt, B1, {**ri, "resolved_target_ids": B1}, accept=True)]
    out = {"S_rel": pre + rel, "S_only": pre,
           "S_side": pre + [step("少し左へ動かして", B1, {"action": "move_delta", "resolved_target_ids": B1,
                                                    "delta_m": {"x": -1.0, "z": 0.0}}, accept=True)]}
    if profile in ("shade", "avoid_shade"):
        tmp = ("今日は一時的に木から離して", "retreat") if profile == "shade" else ("今日は一時的に木へ近づけて", "approach")
        out["S_temp"] = pre + rel + [step(tmp[0], B1, {"action": tmp[1], "resolved_target_ids": B1,
                                                       "reference_type_id": "tree"}, accept=True, temporary=True)]
    if profile == "avoid_shade":
        out["S_change"] = [step("木陰が好き", evidence=[{"feature_id": "shade_proximity", "polarity": 1, "scope": "general"}]),
                           step("このベンチを木へ近づけて", B1, {"action": "approach", "resolved_target_ids": B1,
                                                          "reference_type_id": "tree"}, accept=True),
                           step("やっぱり木から離れて座る方が好き",
                                evidence=[{"feature_id": "shade_proximity", "polarity": -1, "scope": "general"}]),
                           step("このベンチを木から離して", B1, {"action": "retreat", "resolved_target_ids": B1,
                                                          "reference_type_id": "tree"}, accept=True)]
    if profile == "shade":
        out["S_corr"] = pre + [step("このベンチを木へ近づけて", B1, {"action": "approach", "resolved_target_ids": B1,
                                                            "reference_type_id": "tree"}),
                               step("もう少し近づけて", B1, {"action": "approach", "resolved_target_ids": B1, "small": True,
                                                         "reference_type_id": "tree", "relative_to_preview": True}),
                               step("この案は近すぎる", [], {"action": "retreat", "resolved_target_ids": B1, "small": True,
                                                         "reference_type_id": "tree", "relative_to_preview": True},
                                    accept=True)]
    return out


def run_record(svc, sid, steps, track, log, ctx):
    last = None
    for st in steps:
        rev = svc.state(sid)["scene"]["scene_revision"]
        req = {"base_scene_revision": rev, "utterance": st["text"], "selected_ids": st["sel"]}
        if track == "structured":
            if st["intent"] is not None:
                req["intent"] = st["intent"]
            if st["evidence"] is not None:
                req["structured_evidence"] = st["evidence"]
            req["structured_temporary"] = st["temporary"]
        r = svc.propose(sid, req)
        if r["status"] == "proposed":
            last = r["proposal"]["proposal_id"]
        log.append({**ctx, "utterance": st["text"], "status": r["status"],
                    "error_code": (r.get("error") or {}).get("code", ""),
                    "evidence": " ".join(f"{e['feature_id']}{e['polarity']:+d}:{e['scope']}" for e in r.get("evidence_recorded", [])),
                    "interp_notes": " / ".join(r.get("interpretation_notes", []))})
        if st["accept"] and last and r["status"] == "proposed":
            svc.feedback(sid, {"proposal_id": last, "decision": "accept"})
            last = None


def trial(cfg, base_cfg, lay, profile, scen, steps, track, repeats, run_id, steplog, interp=None, selector=None):
    tid = f"{lay['layout_id']}/{profile}/{scen}/{track}"
    ctx = {"trial": tid, "layout": lay["layout_id"], "split": lay["split"], "profile": profile, "scenario": scen,
           "track": track}
    with tempfile.TemporaryDirectory() as tmp:
        svc = SessionService(base_cfg, tmp, interpreter=interp)
        if interp is not None:
            interp.call_meta = {"trial": tid}
        sid = svc.create_session(copy.deepcopy(lay["scene"]), learner_id="explicit_retained_delta",
                                 selection_condition="no_preference")["session_id"]
        try:
            run_record(svc, sid, steps, track, steplog, ctx)
        except ProviderError as e:
            return [{**ctx, "condition": c, "status": "provider_error", "note": str(e)[:200]}
                    for c in ALL_CONDS]
        st = svc.state(sid)
        scene, pref = st["scene"], st["preference_state"]
        fids = svc.registry.feature_ids
        # 同じ記録で並行して更新された各方式の状態（発言だけで状態が変わる方式は、採用の再生では最後の発言を含められないため）
        ws = {k: dict(pref["learners"][v]["weights"]) for k, v in (
            ("explicit_retained", "explicit_retained_delta"), ("explicit_net", "explicit_net_delta"),
            ("explicit_direct", "explicit_direct_state")) if v in pref["learners"]}
        # 曖昧要求の解釈（共通）
        if track == "structured":
            interp_r = svc.interpreter.interpret(scene, AMBIG, B2, {"action": "relocate", "resolved_target_ids": B2})
        else:
            try:
                interp_r = svc.interpreter.interpret(scene, AMBIG, B2)
            except ProviderError as e:
                return [{**ctx, "condition": c, "status": "provider_error", "note": str(e)[:200]}
                        for c in ALL_CONDS]
        if interp_r["status"] != "ok" or not interp_r.get("edit"):
            return [{**ctx, "condition": c, "status": "ambiguous_interpretation_failed",
                     "note": interp_r.get("message")} for c in ALL_CONDS]
        try:
            cands, _, stats = svc.planner.generate(scene, interp_r["edit"])
        except PlanError as e:
            return [{**ctx, "condition": c, "status": f"plan_failed:{e.code}"}
                    for c in ALL_CONDS]
        diag = site_diagonal(scene)
        w_star = PROFILES[profile]
        ustar = {c["candidate_id"]: u_star(w_star, c["features"]["values_by_id"], c["moved_m"], diag) for c in cands}
        order = sorted(ustar, key=lambda k: -ustar[k])
        best = ustar[order[0]]
        base = {**ctx, "candidate_set_id": stats["candidate_set_id"], "n_candidates": len(cands),
                "learning_inputs": len(pref["learning_inputs"])}

        def row(cond, cid, extra=None):
            return {**base, "condition": cond, "status": "ok", "candidate_id": cid, "u_star": round(ustar[cid], 6),
                    "gap_to_best": round(best - ustar[cid], 6), "rank_under_w_star": order.index(cid) + 1,
                    "moved_m": round(next(c for c in cands if c["candidate_id"] == cid)["moved_m"], 3), **(extra or {})}
        zero = {k: 0.0 for k in fids}
        rows = [row("no_preference", select_by_weights(svc.planner, cands, zero, "no_preference")["candidate_id"]),
                row("oracle", order[0])]
        for k in ws:
            rows.append(row(k, select_by_weights(svc.planner, cands, ws[k], k)["candidate_id"],
                            {"w_shade": round(ws[k]["shade_proximity"], 6), "w_central": round(ws[k]["central_openness"], 6)}))
        hist = list(pref["dialogue"])
        for rep in range(repeats):
            if selector is None:
                rows.append({**base, "condition": "history_llm", "status": "not_run", "repeat": rep})
                continue
            selector.call_meta = {"trial": tid, "repeat": rep}
            t0 = time.perf_counter()
            try:
                sel = selector.select(hist, AMBIG, scene, cands, svc.registry, B2)
                m = sel["meta"]
                rows.append(row("history_llm", sel["candidate_id"], {
                    "repeat": rep, "rationale": sel["rationale"][:200], "attempts": m.get("attempts"),
                    "prompt_tokens": (m.get("usage") or {}).get("prompt_tokens"),
                    "completion_tokens": (m.get("usage") or {}).get("completion_tokens"),
                    "cost_usd": m.get("cost_usd"), "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "mock": m.get("mock")}))
            except SelectorError as e:
                rows.append({**base, "condition": "history_llm", "status": f"selector_error:{e.code}", "repeat": rep,
                             "note": str(e)[:200]})
        return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", help="api profile（指定しないと history_llm は not_run）")
    ap.add_argument("--split", default="tuning", choices=["tuning", "evaluation"])
    ap.add_argument("--track", default="structured", choices=["structured", "nl"])
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--limit", type=int, help="試行数を制限（少数確認用）")
    ap.add_argument("--profiles", help="カンマ区切りで profile を限定")
    ap.add_argument("--scenarios", help="カンマ区切りで scenario を限定")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--mock-history", action="store_true", help="接続確認用モック（評価対象外）")
    a = ap.parse_args()
    out = ROOT / "doc" / "experiments" / "b_llm_comparison" / a.run_id
    if out.exists():
        sys.exit(f"{out} は既にある（既存結果を上書きしない）")
    out.mkdir(parents=True)
    base_cfg = load_config()
    selector = interp = None
    cfg = base_cfg
    if a.mock_history:
        cfg = copy.deepcopy(base_cfg)
        cfg["history_llm"].update({"provider": "mock_first", "model": "mock", "allow_mock": True})
        selector = HistoryLLMSelector(cfg)
    elif a.profile:
        cfg = apply_api_profile(base_cfg, a.profile, run_id=a.run_id)
        selector = HistoryLLMSelector(cfg)
        if a.track == "nl":
            interp = LLMInterpreter(cfg)
    elif a.track == "nl":
        sys.exit("nl トラックは実LLM解釈器が必要（--profile）")
    rows, steplog = [], []
    n = 0
    for lay in layouts():
        if lay["split"] != a.split:
            continue
        for profile in PROFILES:
            if a.profiles and profile not in a.profiles.split(","):
                continue
            for scen, steps in scenarios(profile).items():
                if a.scenarios and scen not in a.scenarios.split(","):
                    continue
                if a.limit and n >= a.limit:
                    break
                n += 1
                rows += trial(cfg, base_cfg, lay, profile, scen, steps, a.track, a.repeats, a.run_id, steplog,
                              interp=interp, selector=selector)
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(out / "fixed_input.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    if steplog:
        keys = list(steplog[0])
        with open(out / "steps.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(steplog)
    api = None
    if a.profile:
        recs = [x for x in Ledger(ledger_path(cfg), cfg["api"]).records() if x.get("run_id") == a.run_id]
        api = {"calls": len(recs), "errors": sum(1 for x in recs if x.get("status") != "ok"),
               "cost_usd": round(sum(x.get("cost_usd") or 0 for x in recs), 6),
               "by_role": {r: round(sum(x.get("cost_usd") or 0 for x in recs if x.get("role") == r), 6)
                           for r in {x.get("role") for x in recs}},
               "prompt_tokens": sum(x.get("prompt_tokens") or 0 for x in recs),
               "completion_tokens": sum(x.get("completion_tokens") or 0 for x in recs)}
    meta = {"run_id": a.run_id, "split": a.split, "track": a.track, "repeats": a.repeats, "profile": a.profile,
            "mock_history": a.mock_history, "trials": n, "config_version": cfg["config_version"],
            "models": {k: v.get("model") for k, v in cfg["roles"].items()},
            "prompt_versions": {"interpreter": cfg["llm"]["prompt_version"], "history_selector": cfg["history_llm"]["prompt_version"]},
            "generation": {k: {kk: v.get(kk) for kk in ("reasoning_effort", "max_completion_tokens")} for k, v in cfg["roles"].items()},
            "observation_note": "履歴LLMへは観察可能な対話（利用者発話・中立の提案説明・採否）と候補の特徴値・移動量・木までの距離。画像なし。",
            "api": api, "command": " ".join(sys.argv)}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    summarize(out, rows)
    print(json.dumps({"trials": n, "rows": len(rows), "api": api}, ensure_ascii=False))


def summarize(out, rows):
    ok = [r for r in rows if r.get("status") == "ok"]
    agg = defaultdict(list)
    for r in ok:
        agg[(r["scenario"], r["profile"], r["condition"])].append(r)
    table = [{"scenario": s, "profile": p, "condition": c, "n": len(v),
              "mean_gap": round(sum(x["gap_to_best"] for x in v) / len(v), 4),
              "mean_u_star": round(sum(x["u_star"] for x in v) / len(v), 4)} for (s, p, c), v in sorted(agg.items())]
    fails = defaultdict(int)
    for r in rows:
        if r.get("status") not in ("ok", None):
            fails[(r["condition"], r["status"])] += 1
    (out / "summary.json").write_text(json.dumps({"table": table, "failures": [
        {"condition": k[0], "status": k[1], "count": v} for k, v in sorted(fails.items())]}, ensure_ascii=False, indent=2),
        encoding="utf-8")


if __name__ == "__main__":
    main()
