"""案A（explicit_net_delta）と既存方式の共通記録比較。事前登録: doc/research/net_delta_spec_and_prereg_2026-11-21.md

記録は使用中 no_update のセッションで1回作成（提案は学習方式に依存しない）→ 各方式へ再生。
後続評価（B）: 各記録の最終確定配置で bench-002「このベンチを動かして」の候補を各方式の重みで順位付けし、
選択案・評価用効用 U*=w*·f（w* は人手の理想ラベル）・候補集合内の順位と最良との差を出す。
「候補集合内の差」は全配置空間の regret ではない。

使い方: cd python-backend && python3 analysis/compare_net_delta.py
"""
import copy
import csv
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plaza_backend.config import load_config                       # noqa: E402
from plaza_backend.experiment import SCENARIOS, _layouts            # noqa: E402
from plaza_backend.features import FeatureRegistry                  # noqa: E402
from plaza_backend.interpreter import MockInterpreter               # noqa: E402
from plaza_backend.learners import replay                           # noqa: E402
from plaza_backend.planner import Planner                           # noqa: E402
from plaza_backend.session import SessionService                    # noqa: E402
from repro_learning_issues import APPROACH, RECORDS, RETREAT, nearest_tree   # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "doc" / "experiments" / "net_delta_comparison"
VARIANTS = ["no_update", "no_separation", "explicit_retained_delta", "explicit_guard_off", "explicit_net_delta"]
EPS = 1e-3


def all_records():
    recs = []
    for lay in _layouts():
        for sc in SCENARIOS:
            steps = []
            for st in sc["steps"]:
                steps.append(st if st[0] in ("accept", "reject") else ("say", st[1], st[2]))
            recs.append({"id": f"{lay['layout_id']}/{sc['id']}", "group": "S", "scene": lay["scene"], "steps": steps,
                         "feature": sc["feature"], "ideal": sc["ideal"], "title": sc["title"]})
    l1 = _layouts()[0]["scene"]
    ideals = {"R1": [("+", "木陰が好き（好み不変）")], "R2": [("+", "一時的と明言")],
              "R3": [("+", "木陰が好き（望ましい距離2.0mは w* で表せない）")], "R4": [("-", "離れる方が好きと明言")]}
    for r in RECORDS:
        steps = []
        for text, sel in r["steps"]:
            steps.append(("say", text, sel))
            if sel:
                steps.append(("accept",))
        recs.append({"id": f"L1_example/{r['id']}", "group": "R", "scene": l1, "steps": steps,
                     "feature": "shade_proximity", "ideal": ideals[r["id"]], "title": r["title"]})
    for n in range(0, 6):
        steps = [("say", "木陰が好き", []), ("say", *APPROACH), ("accept",)]
        for _ in range(n):
            steps += [("say", *RETREAT), ("accept",), ("say", *APPROACH), ("accept",)]
        recs.append({"id": f"L1_example/RT{n}", "group": "RT", "scene": l1, "steps": steps, "n": n,
                     "feature": "shade_proximity", "ideal": [("+", "木陰が好き（往復は一時的）")],
                     "title": f"往復 N={n}"})
    return recs


def record(cfg, rec):
    with tempfile.TemporaryDirectory() as tmp:
        svc = SessionService(cfg, tmp)
        sid = svc.create_session(copy.deepcopy(rec["scene"]), learner_id="no_update")["session_id"]
        last, log = None, []
        for st in rec["steps"]:
            if st[0] == "say":
                rev = svc.state(sid)["scene"]["scene_revision"]
                r = svc.propose(sid, {"base_scene_revision": rev, "utterance": st[1], "selected_ids": st[2]})
                last = r if r["status"] == "proposed" else last
                log.append(f"{st[1]}→{r['status']}")
            elif last is not None and last["proposal"]["status"] == "pending":
                svc.feedback(sid, {"proposal_id": last["proposal"]["proposal_id"], "decision": st[0]})
                log.append(st[0])
                last = None
        s = svc.state(sid)
        return s["preference_state"], s["scene"], log


def judge(w, sign):
    if abs(w) < EPS:
        return "一致" if sign == "0" else "未学習(0)"
    got = "+" if w > 0 else "-"
    return "一致" if got == sign else ("誤学習(非0)" if sign == "0" else "逆向き")


def followup(cfg, planner, interp, scene, weights, wstar):
    edit = interp.interpret(scene, "このベンチを動かして", ["bench-002"])["edit"]
    ranked, _, _ = planner.plan(scene, edit, weights)
    ustar = [sum(wstar[k] * (c["features"]["values_by_id"][k] or 0) for k in wstar) for c in ranked]
    chosen = ranked[0]
    best = max(ustar)
    rank_star = 1 + sum(1 for u in ustar if u > ustar[0] + 1e-12)
    return {"chosen": chosen["label"], "chosen_d_tree_m": round(nearest_tree(chosen["scene"], "bench-002"), 3),
            "chosen_moved_m": round(chosen["moved_m"], 3), "u_star_chosen": round(ustar[0], 6),
            "u_star_best_in_set": round(best, 6), "gap_to_best_in_set": round(best - ustar[0], 6),
            "rank_of_chosen_under_w_star": rank_star, "n_candidates": len(ranked)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    reg = FeatureRegistry(cfg)
    planner, interp = Planner(cfg, reg), MockInterpreter(cfg)
    fids = reg.feature_ids
    weight_rows, follow_rows, judge_rows = [], [], []
    finals = {}
    for rec in all_records():
        pref, final_scene, log = record(cfg, rec)
        inputs, settings = pref["learning_inputs"], pref["learner_settings"]
        off = copy.deepcopy(settings)
        off["direction_guard"] = False
        res = replay(inputs, fids, settings, ["no_update", "no_separation", "explicit_retained_delta", "explicit_net_delta"])
        res["explicit_guard_off"] = replay(inputs, fids, off, ["explicit_retained_delta"])["explicit_retained_delta"]
        for v in VARIANTS:
            for i, a in enumerate(res[v]["trace"]):
                weight_rows.append({"record": rec["id"], "variant": v, "accepted_index": i + 1,
                                    "relation": a["relation_id"], "df_shade": round(a["raw_delta_f"]["shade_proximity"], 6),
                                    "df_central": round(a["raw_delta_f"]["central_openness"], 6),
                                    "w_shade": round(a["weights_after"]["shade_proximity"], 6),
                                    "w_central": round(a["weights_after"]["central_openness"], 6),
                                    "projection_scale": round(a["projection_scale"], 6),
                                    "decisions": " | ".join(f"{d['evidence_id']}:{d['decision']}"
                                                            for d in a.get("evidence_decisions", []))})
            w = res[v]["weights"]
            finals[(rec["id"], v)] = w
            for sign, label in rec["ideal"]:
                judge_rows.append({"record": rec["id"], "group": rec["group"], "title": rec["title"], "variant": v,
                                   "feature": rec["feature"], "final_weight": round(w[rec["feature"]], 6),
                                   "ideal_sign": sign, "ideal_assumption": label,
                                   "judgement": judge(w[rec["feature"]], sign)})
                wstar = {k: 0.0 for k in fids}
                wstar[rec["feature"]] = {"+": 1.0, "-": -1.0, "0": 0.0}[sign]
                follow_rows.append({"record": rec["id"], "variant": v, "ideal_sign": sign,
                                    "w_shade": round(w["shade_proximity"], 6), "w_central": round(w["central_openness"], 6),
                                    **followup(cfg, planner, interp, final_scene, w, wstar)})
    for name, rows in (("weights_trace.csv", weight_rows), ("judgements.csv", judge_rows), ("followup.csv", follow_rows)):
        with open(OUT / name, "w", encoding="utf-8-sig", newline="") as f:
            wr = csv.DictWriter(f, fieldnames=list(rows[0]))
            wr.writeheader()
            wr.writerows(rows)

    # ---- 事前登録の判定（基準は事前登録文書のまま）
    checks = {}
    rt = [finals[(f"L1_example/RT{n}", v)]["shade_proximity"] for v in ("explicit_net_delta", "explicit_retained_delta")
          for n in range(6)]
    net_rt, old_rt = rt[:6], rt[6:]
    checks["P1_round_trip_invariance"] = {
        "net_max_abs_change": max(abs(x - net_rt[0]) for x in net_rt),
        "existing_max_abs_change": max(abs(x - old_rt[0]) for x in old_rt),
        "net_by_N": [round(x, 6) for x in net_rt], "existing_by_N": [round(x, 6) for x in old_rt]}
    checks["P1_round_trip_invariance"]["pass"] = checks["P1_round_trip_invariance"]["net_max_abs_change"] < 1e-9
    p2 = {r: (abs(finals[(f"L1_example/{r}", "explicit_net_delta")]["shade_proximity"]),
              abs(finals[(f"L1_example/{r}", "explicit_retained_delta")]["shade_proximity"])) for r in ("R1", "R2", "R4")}
    checks["P2_amplification"] = {"net_vs_existing_abs_w": p2, "pass": all(a <= b + 1e-12 for a, b in p2.values())}
    n1 = []
    for lay in _layouts():
        for sid in ("S1", "S2", "S3", "S7", "S8", "S9"):
            a, b = finals[(f"{lay['layout_id']}/{sid}", "explicit_net_delta")], finals[(f"{lay['layout_id']}/{sid}", "explicit_retained_delta")]
            n1.append((f"{lay['layout_id']}/{sid}", max(abs(a[k] - b[k]) for k in fids)))
    checks["N1_single_direction_equal"] = {"max_diff": max(d for _, d in n1), "pass": all(d < 1e-9 for _, d in n1)}
    n2 = {rid: finals[(rid, "explicit_net_delta")]["shade_proximity"] for rid in
          [f"{l['layout_id']}/{s}" for l in _layouts() for s in ("S2", "S3")]}
    checks["N2_no_learning_from_unrelated"] = {"w_shade": n2, "pass": all(abs(x) < EPS for x in n2.values())}
    bad = ("逆向き", "誤学習(非0)")
    sj = [r for r in judge_rows if r["group"] == "S"]
    cnt = {v: sum(1 for r in sj if r["variant"] == v and r["judgement"] in bad) for v in VARIANTS}
    checks["N3_no_more_misjudgements_S1_S9"] = {"counts": cnt,
                                                "pass": cnt["explicit_net_delta"] <= cnt["explicit_retained_delta"]}
    worse = []
    by = {(r["record"], r["variant"], r["ideal_sign"]): r for r in follow_rows}
    for (rid, v, sign), r in by.items():
        if v == "explicit_net_delta":
            o = by[(rid, "explicit_retained_delta", sign)]
            if r["u_star_chosen"] < o["u_star_chosen"] - 1e-12:
                worse.append((rid, sign, r["u_star_chosen"], o["u_star_chosen"]))
    diff_choice = sorted({rid for (rid, v, sign), r in by.items() if v == "explicit_net_delta"
                          and r["chosen"] != by[(rid, "explicit_retained_delta", sign)]["chosen"]})
    checks["N4_followup_eval_utility_not_lower"] = {"records_lower": worse, "pass": not worse,
                                                    "records_with_different_choice": diff_choice}
    tradeoff = {rid: {v: next(r["judgement"] for r in judge_rows if r["record"] == rid and r["variant"] == v
                              and r["ideal_sign"] == sign) for v in ("explicit_retained_delta", "explicit_net_delta")}
                for rid in [f"{l['layout_id']}/{s}" for l in _layouts() for s in ("S4", "S5")] for sign in ["+"]}
    checks["tradeoff_2_3_S4_S5_plus_label"] = tradeoff
    (OUT / "prereg_checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
    counts = {v: {} for v in VARIANTS}
    for r in sj:
        counts[r["variant"]][r["judgement"]] = counts[r["variant"]].get(r["judgement"], 0) + 1
    (OUT / "judgement_counts_S.json").write_text(json.dumps(counts, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: (v["pass"] if isinstance(v, dict) and "pass" in v else "-") for k, v in checks.items()},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
