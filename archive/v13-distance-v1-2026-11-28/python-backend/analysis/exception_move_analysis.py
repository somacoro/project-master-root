"""例外操作で大きく動いた案の分析（APIを呼ばない、規則は変えない）。
1) 手順確認で出た案（L3、直接方式、「木陰が好き」→「今日は一時的に木から離して」）の候補集合・条件・寄与・選択理由
2) 同じ型を L1〜L5 × 好み（同じ特徴で相反／別の特徴／両方）× 操作（離す・少し離す）で数え、修正案を机上で比べる
"""
import copy
import csv
import json
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from b_comparison import layouts                                             # noqa: E402
from plaza_backend.config import load_config                                 # noqa: E402
from plaza_backend.planner import Planner, PlanError, utility                # noqa: E402
from plaza_backend.session import SessionService                             # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "doc" / "research" / "pre_D"
B1 = ["bench-001"]
S, C = "shade_proximity", "central_openness"
LAM = 0.1


def cands_for(svc, scene, small):
    it = svc.interpreter.interpret(scene, None, [], {"action": "retreat", "reference_type_id": "tree", "resolved_target_ids": B1, "small": small})
    e = dict(it["edit"])
    e["hold"] = "committed"                      # v10 の最初の要求と同じ必須条件
    cands, f0, st = svc.planner.generate(scene, e, scene)
    return e, cands, f0, st


def rows_of(svc, scene, e, cands, st, w):
    ref = st["reference_id"]
    out = []
    for c in cands:
        t = next(o for o in c["scene"]["objects"] if o["object_id"] == "bench-001")["position_m"]
        r = next(o for o in c["scene"]["objects"] if o["object_id"] == ref)["position_m"]
        dref = ((t["x"] - r["x"]) ** 2 + (t["z"] - r["z"]) ** 2) ** 0.5
        f = c["features"]["values_by_id"]
        out.append({"candidate_id": c["candidate_id"], "x": round(t["x"], 2), "z": round(t["z"], 2), "moved_m": round(c["moved_m"], 2),
                    "dist_reference_m": round(dref, 2), "dist_nearest_tree_m": round(Planner.nearest_type_distance(c["scene"], "bench-001", "tree"), 2),
                    "f_shade": round(f[S], 4), "f_central": round(f[C], 4), "contrib_shade": round(w[S] * f[S], 4),
                    "contrib_central": round(w[C] * f[C], 4), "cost": round(LAM * c["change_cost"], 4),
                    "score": round(utility(w, f) - LAM * c["change_cost"], 4)})
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    lays = {l["layout_id"]: l["scene"] for l in layouts()}
    # ---- 1) 実際の経路（規則解釈・直接方式）
    with tempfile.TemporaryDirectory() as tmp:
        svc = SessionService(copy.deepcopy(cfg), tmp)
        sid = svc.create_session(copy.deepcopy(lays["L3_two_trees"]), learner_id="explicit_direct_state")["session_id"]
        svc.propose(sid, {"base_scene_revision": 0, "utterance": "木陰が好き", "selected_ids": []})
        p = svc.propose(sid, {"base_scene_revision": 0, "utterance": "今日は一時的に木から離して", "selected_ids": B1})["proposal"]
        scene = svc.state(sid)["scene"]
        e, cands, f0, st = cands_for(svc, scene, False)
        assert [c["candidate_id"] for c in cands] == p["candidate_ids"], "候補集合が実際の提案と一致しない"
        w = p["weights_used"]
        rs = rows_of(svc, scene, e, cands, st, w)
        rk = sorted(rs, key=lambda r: -r["score"])
        chosen = next(r for r in rs if r["candidate_id"] == p["selection"]["candidate_id"])
        zero = next(r for r in rs if r["candidate_id"] == svc.planner.rank(cands, {S: 0.0, C: 0.0})[0]["candidate_id"])
        d0 = Planner.nearest_type_distance(scene, "bench-001", "tree")
        detail = {"weights": w, "quantity_word": e.get("amount_word") or p["intent"].get("amount_word"), "amount": e["amount"], "reference_id": st["reference_id"],
                  "d_reference_before": st["d_old_m"], "required_reference_range_m": st["required_d_range_m"],
                  "nearest_before_m": round(d0, 2), "nearest_bound_m": st["nearest_bound_m"], "n_candidates": len(cands),
                  "generated": st["generated"], "rejected_instruction": st["rejected_instruction"], "rejected_geometry": st["rejected_geometry"],
                  "committed_features": {k: round(v, 4) for k, v in f0["values_by_id"].items()}, "chosen": chosen, "min_change": zero,
                  "chosen_rank": rk.index(chosen) + 1, "top5": rk[:5],
                  "reference_increase_chosen_m": round(chosen["dist_reference_m"] - st["d_old_m"], 2),
                  "nearest_increase_chosen_m": round(chosen["dist_nearest_tree_m"] - d0, 2),
                  "candidates_meeting_min_increase_on_nearest": sum(r["dist_nearest_tree_m"] >= d0 + e["amount"]["min_increase_m"] - 1e-6 for r in rs)}
        with open(OUT / "exception_candidates_L3.csv", "w", encoding="utf-8-sig", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=list(rk[0]))
            wr.writeheader()
            wr.writerows(rk)
        print(json.dumps(detail, ensure_ascii=False, indent=1))
    # ---- 2) 型ごとの集計と机上の修正案
    prefs = {"相反（木陰+0.3）": {S: 0.3, C: 0.0}, "別の特徴（中央+0.3）": {S: 0.0, C: 0.3}, "両方": {S: 0.3, C: 0.3}, "同じ向き（木陰−0.3）": {S: -0.3, C: 0.0}}
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        svc = SessionService(copy.deepcopy(cfg), tmp)
        for lid, raw in lays.items():
            sid = svc.create_session(copy.deepcopy(raw), session_id=lid)["session_id"]
            scene = svc.state(sid)["scene"]
            d0 = Planner.nearest_type_distance(scene, "bench-001", "tree")
            for small in (False, True):
                try:
                    e, cands, f0, st = cands_for(svc, scene, small)
                except PlanError as err:
                    out.append({"layout": lid, "op": "少し離す" if small else "離す", "status": f"not_run:{err.code}"})
                    continue
                near = {c["candidate_id"]: Planner.nearest_type_distance(c["scene"], "bench-001", "tree") for c in cands}
                q = [c for c in cands if near[c["candidate_id"]] >= d0 + e["amount"]["min_increase_m"] - 1e-6
                     and (not small or near[c["candidate_id"]] <= d0 + e["amount"]["max_increase_m"] + 1e-6)]
                z = svc.planner.rank(cands, {S: 0.0, C: 0.0})[0]
                for pn, w in prefs.items():
                    conf = {S: 0.0 if w[S] > 0 else w[S], C: w[C]}          # 指示（離す=木陰を下げる）と逆の極性の特徴だけ外す
                    for rn, (pool, ww) in {"現行": (cands, w), "R0 全重み0（一律）": (cands, {S: 0.0, C: 0.0}),
                                           "R1 量条件を最寄りで": (q, w), "R2 競合する特徴だけ外す": (cands, conf), "R1+R2": (q, conf),
                                           "R3 少し=移動量も1.5m以内": ([c for c in cands if not small or c["moved_m"] <= e["amount"]["max_increase_m"] + 1e-6], w),
                                           "R1+R3": ([c for c in q if not small or c["moved_m"] <= e["amount"]["max_increase_m"] + 1e-6], w)}.items():
                        if not pool:
                            out.append({"layout": lid, "op": "少し離す" if small else "離す", "pref": pn, "rule": rn, "status": "no_candidate"})
                            continue
                        b = svc.planner.rank(pool, ww)[0]
                        n = near[b["candidate_id"]]
                        out.append({"layout": lid, "op": "少し離す" if small else "離す", "pref": pn, "rule": rn, "status": "ok",
                                    "moved_m": round(b["moved_m"], 2), "extra_move_m": round(b["moved_m"] - z["moved_m"], 2),
                                    "nearest_increase_m": round(n - d0, 2),
                                    "quantity_ok_nearest": int(n >= d0 + e["amount"]["min_increase_m"] - 1e-6),
                                    "over_move": int(b["moved_m"] > 2 * z["moved_m"] + 1e-6 and b["moved_m"] - z["moved_m"] >= 1.0),
                                    "central_gain": round(b["features"]["values_by_id"][C] - z["features"]["values_by_id"][C], 4)})
    keys = []
    for r in out:
        keys += [k for k in r if k not in keys]
    with open(OUT / "exception_rules_compare.csv", "w", encoding="utf-8-sig", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=keys)
        wr.writeheader()
        wr.writerows(out)
    ag = defaultdict(list)
    for r in out:
        if r["status"] == "ok":
            ag[(r["op"], r["pref"], r["rule"])].append(r)
    for k, v in ag.items():
        print(k, f"n{len(v)} 移動 {sum(r['moved_m'] for r in v) / len(v):.2f}m 過剰 {sum(r['over_move'] for r in v)} 量条件(最寄り) {sum(r['quantity_ok_nearest'] for r in v)}/{len(v)} 中央の利得 {sum(r['central_gain'] for r in v) / len(v):+.3f}")
    print([r for r in out if r["status"] != "ok"])
    (OUT / "exception_detail_L3.json").write_text(json.dumps(detail, ensure_ascii=False, indent=1), encoding="utf-8")


main()
