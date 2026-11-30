"""木陰近接度 v1（2.5mで最大の対称なガウス）と、発話・ペルソナ・評価の意味のずれを数える（APIを呼ばない、特徴は変更しない）。"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from persona_reconstruct import Rebuilder, load_run        # noqa: E402
from plaza_backend.planner import Planner                  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
f = lambda d: math.exp(-((d - 2.5) ** 2) / 2)


def main():
    rows, by = load_run("eval-persona-sol-1")
    rb = Rebuilder()
    acc, p3 = [], []
    for did, ts in by.items():
        d = rb.dialog(did, ts)
        for a in d["accepted"]:
            d0 = Planner.nearest_type_distance(a["before"], a["target"], "tree")
            d1 = Planner.nearest_type_distance(a["after"], a["target"], "tree")
            acc.append((did, a["final_relation_id"], d0, d1, a["delta_f"]["shade_proximity"]))
        if did.startswith("P3"):
            fin = {o["object_id"]: Planner.nearest_type_distance(d["final_scene"], o["object_id"], "tree")
                   for o in d["final_scene"]["objects"] if o["type_id"] == "bench"}
            ini = {o["object_id"]: Planner.nearest_type_distance(d["initial_scene"], o["object_id"], "tree")
                   for o in d["initial_scene"]["objects"] if o["type_id"] == "bench"}
            p3.append({"dialog_id": did, "mean_nearest_tree_initial": round(sum(ini.values()) / len(ini), 2),
                       "mean_nearest_tree_final": round(sum(fin.values()) / len(fin), 2),
                       "delta_u_star": float(rows[did]["delta_u_star"])})
    moved = [x for x in acc if abs(x[3] - x[2]) >= 0.3]
    flat = [x for x in moved if abs(x[4]) < 1e-3]
    opp = [x for x in moved if (x[3] - x[2]) * x[4] > 0 and abs(x[4]) >= 1e-3]
    out = {"f_by_distance": {f"{d:.1f}": round(f(d), 4) for d in (0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 7, 9.5)},
           "accepted_edits": len(acc), "distance_changed_ge_0.3m": len(moved),
           "of_which_abs_delta_f_lt_1e-3": len(flat),
           "of_which_feature_moves_opposite_to_closeness": len(opp),
           "opposite_examples": [{"dialog": x[0], "d_before": round(x[2], 2), "d_after": round(x[3], 2), "df": round(x[4], 4)} for x in opp],
           "flat_examples": [{"dialog": x[0], "d_before": round(x[2], 2), "d_after": round(x[3], 2), "df": f"{x[4]:.1e}"} for x in flat][:12],
           "P3": p3}
    (ROOT / "doc" / "research" / "state_formation" / "feature_mismatch.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


main()
