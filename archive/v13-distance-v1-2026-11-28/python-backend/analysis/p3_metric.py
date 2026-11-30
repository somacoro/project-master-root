"""P3 型（木から離れたい）の別指標。定義: doc/research/eval_v2/p3_metric_2026-11-25.md（候補選択には使わない）"""
import math


def nearest_tree(scene, oid):
    o = next(x for x in scene["objects"] if x["object_id"] == oid)
    ds = [math.hypot(o["position_m"]["x"] - t["position_m"]["x"], o["position_m"]["z"] - t["position_m"]["z"])
          for t in scene["objects"] if t["type_id"] == "tree" and t["object_id"] != oid]
    return min(ds) if ds else None


def proposal_distance_change(committed, proposed, target):
    """最初の任せ提案での、対象の最寄りの木までの距離の変化（m）。"""
    return nearest_tree(proposed, target) - nearest_tree(committed, target)


def final_summary(initial, final):
    b = [o["object_id"] for o in initial["objects"] if o["type_id"] == "bench"]
    ch = [nearest_tree(final, i) - nearest_tree(initial, i) for i in b]
    mv = []
    for i in b:
        p, q = (next(o for o in s["objects"] if o["object_id"] == i)["position_m"] for s in (initial, final))
        mv.append(math.hypot(p["x"] - q["x"], p["z"] - q["z"]))
    return {"mean_distance_change_m": sum(ch) / len(ch), "benches_closer": sum(c < -1e-6 for c in ch), "total_moved_m": sum(mv)}
