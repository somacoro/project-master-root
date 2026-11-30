"""本比較D1: 共通入力・共通候補（分岐なし）。台本を1回だけ記録し、最後の任せる依頼の1つの候補集合から全条件が選ぶ。
  実行（承認後）: PLAZA_API_DISABLED を外し、master-moc 環境で
    python analysis/run_D1.py --track structured --run-id D1-structured-1 --approve-cost-usd 2.6
    python analysis/run_D1.py --track nl --run-id D1-nl-1 --approve-cost-usd 1.0
  オフライン確認（開発用 L1〜L5、履歴LLM は先頭候補のモック、評価対象外）: --offline-check
"""
import argparse
import copy
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D                                                                    # noqa: E402
from b_comparison import AMBIG, B1, B2, PROFILES, u_star                                 # noqa: E402
from b_llm_comparison import run_record, scenarios as base_scenarios, step               # noqa: E402
from plaza_backend.llm_interpreter import LLMInterpreter, ProviderError                  # noqa: E402
from plaza_backend.planner import PlanError, site_diagonal                               # noqa: E402
from plaza_backend.selectors import HistoryLLMSelector, SelectorError, select_by_weights  # noqa: E402
from plaza_backend.session import SessionService                                         # noqa: E402
from p3_metric import nearest_tree                                                       # noqa: E402

AP = {"action": "approach", "resolved_target_ids": B1, "reference_type_id": "tree"}
CC = {"action": "clear_center", "resolved_target_ids": B1}
EXTRA = {   # 課題方針の記憶・今回の評価（v12）。範囲は人手ラベル相当の構造化入力
    "shade": {"S_policy": [step("この広場では、ベンチは木の近くに置く方針です", evidence=[{"feature_id": "shade_proximity", "polarity": 1, "scope": "task_policy"}]),
                           step("このベンチを木へ近づけて", B1, AP, accept=True)],
              "S_eval": [step("この配置は木から遠すぎる", evidence=[{"feature_id": "shade_proximity", "polarity": 1, "scope": "current_edit"}]),
                         step("このベンチを木へ近づけて", B1, AP, accept=True)]},
    "center": {"S_policy": [step("イベントのために中央は空けておきたい", evidence=[{"feature_id": "central_openness", "polarity": 1, "scope": "task_policy"}]),
                            step("このベンチで中央を空けて", B1, CC, accept=True)],
               "S_eval": [step("この配置は中央が狭い", evidence=[{"feature_id": "central_openness", "polarity": 1, "scope": "current_edit"}]),
                          step("このベンチで中央を空けて", B1, CC, accept=True)]}}
LEARNERS = {"explicit_delta": "explicit_retained_delta", "explicit_direct": "explicit_direct_state", "explicit_net_aux": "explicit_net_delta"}
ARMS = {"all": (True, True, True), "general_only": (True, False, False), "task_only": (False, True, False), "evaluation_only": (False, False, True)}


def scenarios(profile):
    return {**base_scenarios(profile), **EXTRA.get(profile, {})}


def trial(base_cfg, lay, profile, scen, steps, track, repeats, steplog, interp, selector):
    tid = f"{lay['layout_id']}/{profile}/{scen}/{track}"
    ctx = {"trial": tid, "layout": lay["layout_id"], "profile": profile, "scenario": scen, "track": track}
    fail = lambda why, note="": [{**ctx, "condition": "ALL", "status": why, "note": str(note)[:200]}]
    with tempfile.TemporaryDirectory() as tmp:
        svc = SessionService(base_cfg, tmp, interpreter=interp)
        if interp is not None:
            interp.call_meta = {"trial": tid}
        # 記録は好みに依存しない条件で1回だけ作る（提案・採用が条件で変わらない）。全方式の状態は並行して更新される
        sid = svc.create_session(copy.deepcopy(lay["scene"]), selection_condition="no_preference")["session_id"]
        n0 = len(steplog)
        try:
            run_record(svc, sid, steps, track, steplog, ctx)
            st = svc.state(sid)
            scene = st["scene"]
            s = svc.get(sid)
            r = svc.interpreter.interpret(scene, AMBIG, B2, {"action": "relocate", "resolved_target_ids": B2} if track == "structured" else None)
        except ProviderError as e:
            return fail("provider_error", e)
        # 台本の中の失敗（実行不能など）は試行を捨てず、件数を残す
        ctx["steps_failed"] = sum(x["status"] == "failed" for x in steplog[n0:])
        ctx["adopted"] = len(st["preference_state"]["learning_inputs"])
        if r["status"] != "ok" or not r.get("edit"):
            return fail("ambiguous_interpretation_failed", r.get("message"))
        try:
            cands, _, stats = svc.planner.generate(scene, r["edit"], scene)
        except PlanError as e:
            return fail(f"plan_failed:{e.code}")
        diag, w_star = site_diagonal(scene), PROFILES[profile]
        us = {c["candidate_id"]: u_star(w_star, c["features"]["values_by_id"], c["moved_m"], diag) for c in cands}
        raw = lambda f: sum(w_star[k] * (f.get(k) or 0.0) for k in w_star)
        now = raw(svc.registry.evaluate(scene)["values_by_id"])
        order = sorted(us, key=lambda k: -us[k])
        by = {c["candidate_id"]: c for c in cands}
        base = {**ctx, "candidate_set_id": stats["candidate_set_id"], "n_candidates": len(cands), "u_now": round(now, 6),
                "best_improvement": round(max(raw(c["features"]["values_by_id"]) for c in cands) - now, 6)}

        def row(cond, cid, extra=None):
            c = by[cid]
            return {**base, "condition": cond, "status": "ok", "candidate_id": cid, "gap": round(us[order[0]] - us[cid], 6),
                    "rank": order.index(cid) + 1, "abs_u": round(raw(c["features"]["values_by_id"]), 6),
                    "improvement": round(raw(c["features"]["values_by_id"]) - now, 6), "moved_m": round(c["moved_m"], 3),
                    "nearest_tree_change_m": round(nearest_tree(c["scene"], B2[0]) - nearest_tree(scene, B2[0]), 3), **(extra or {})}
        zero = {k: 0.0 for k in svc.registry.feature_ids}
        rows = [row("no_preference", select_by_weights(svc.planner, cands, zero, "no_preference")["candidate_id"]), row("oracle", order[0])]
        for name, lid in LEARNERS.items():
            for arm, a in ARMS.items():
                w = svc.weights(s, lid, *a)
                rows.append(row(name if arm == "all" else f"{name}:{arm}", select_by_weights(svc.planner, cands, w, name)["candidate_id"],
                                {f"w_{k}": round(v, 6) for k, v in w.items()}))
        hist = list(st["preference_state"]["dialogue"])
        for rep in range(repeats):
            selector.call_meta = {"trial": tid, "repeat": rep}
            t0 = time.perf_counter()
            try:
                x = selector.select(hist, AMBIG, scene, cands, svc.registry, B2)
                rows.append(row("history_llm", x["candidate_id"], {"repeat": rep, "rationale": x["rationale"][:200], "mock": x["meta"].get("mock"),
                                                                  "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}))
            except SelectorError as e:
                rows.append({**base, "condition": "history_llm", "status": f"selector_error:{e.code}", "repeat": rep, "note": str(e)[:200]})
        return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--track", choices=["structured", "nl"], default="structured")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--approve-cost-usd", type=float)
    ap.add_argument("--offline-check", action="store_true")
    a = ap.parse_args()
    st = D.settings()["D1"]
    out = D.ROOT / "doc" / "experiments" / "D" / a.run_id
    if out.exists():
        sys.exit(f"{out} は既にある（既存結果を上書きしない）")
    if a.offline_check:
        cfg = D.mock_history_config(D.load_frozen_config())
        info, lays, selector, interp, reps = {"offline_check": True}, D.dev_layouts(), HistoryLLMSelector(cfg), None, 1
        if a.track == "nl":
            sys.exit("nl のオフライン確認はしない（解釈器は実LLM）")
    else:
        cfg, info = D.open_run("D1-" + a.track, a.run_id, a.approve_cost_usd)
        lays = D.eval_layouts(st["nl_layouts"] if a.track == "nl" else st["layouts"])
        selector, reps = HistoryLLMSelector(cfg), st["history_repeats_nl"] if a.track == "nl" else st["history_repeats"]
        interp = LLMInterpreter(cfg) if a.track == "nl" else None
    base_cfg = D.load_frozen_config()
    want = [tuple(x.split("/")) for x in st["nl_cells"]] if a.track == "nl" else None
    out.mkdir(parents=True)
    rows, steplog = [], []
    for lay in lays:
        for profile in PROFILES:
            for scen, steps in scenarios(profile).items():
                if want and (profile, scen) not in want:
                    continue
                rows += trial(base_cfg, lay, profile, scen, steps, a.track, reps, steplog, interp, selector)
                D.write_csv(out / "fixed_input.csv", rows)
    D.write_csv(out / "steps.csv", steplog)
    meta = {"run_id": a.run_id, "track": a.track, "trials": len({r["trial"] for r in rows}), "repeats": reps, "config_version": cfg["config_version"],
            "models": {k: v.get("model") for k, v in cfg["roles"].items()}, **info, "command": " ".join(sys.argv),
            "api": D.api_summary(cfg, a.run_id)}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    sets = {}
    for r in rows:
        if r["status"] == "ok":
            sets.setdefault(r["trial"], set()).add(r["candidate_set_id"])
    print(json.dumps({"trials": meta["trials"], "rows": len(rows), "not_ok": sum(r["status"] != "ok" for r in rows),
                      "one_candidate_set_per_trial": all(len(v) == 1 for v in sets.values()), "api": meta["api"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
