"""CandidateGenerator + CandidateRanker（05の暫定方針）。

1. 操作ごとに有限候補を生成（テンプレート／リング／格子、seed付き間引き）
2. 幾何制約 → 必須指示の順にfilter（効用で必須条件を犠牲にしない）
3. 残りを U_w(X) - λ·変更コスト で順位付け。同点は変更コスト小 → 生成順
"""
import copy
import math
import random
import time

from .geometry import validate_scene
from .scene import find_object


class PlanError(Exception):
    def __init__(self, code, message, **extra):
        super().__init__(message)
        self.code, self.extra = code, extra


def utility(weights, values):
    return sum(w * (values.get(k) or 0.0) for k, w in weights.items())


def site_diagonal(scene):
    xs = [p[0] for p in scene["boundary"]]
    zs = [p[1] for p in scene["boundary"]]
    return math.hypot(max(xs) - min(xs), max(zs) - min(zs))


class Planner:
    def __init__(self, config, registry):
        self.cfg = config["planner"]
        self.registry = registry

    # ------------------------------------------------------------- generation
    def _positions(self, scene, edit):
        """[(label, x, z)] と、指示判定関数を返す。"""
        if len(edit["resolved_target_ids"]) != 1 and edit["action"] != "move_delta":
            raise PlanError("unsupported", "MVPでは近づける・動かすは単一対象のみ対応")
        tid = edit["resolved_target_ids"][0]
        t = find_object(scene, tid)
        x0, z0 = t["position_m"]["x"], t["position_m"]["z"]

        if edit["action"] == "move_delta":
            d = edit["delta_m"]
            return [("delta", x0 + d["x"], z0 + d["z"])], (lambda c: True), {}

        if edit["action"] == "approach":
            rtype = edit["reference"]["type_id"]
            trees = [o for o in scene["objects"] if o["type_id"] == rtype and o["object_id"] != tid]
            if not trees:
                raise PlanError("reference_not_found",
                                f"近づける先（{rtype}）がシーンにありません（対象自身を除く）")
            ref = min(trees, key=lambda o: (math.hypot(o["position_m"]["x"] - x0, o["position_m"]["z"] - z0), o["object_id"]))
            rx, rz = ref["position_m"]["x"], ref["position_m"]["z"]
            d_old = math.hypot(x0 - rx, z0 - rz)
            amt = edit["amount"]
            d_max = d_old - amt["min_decrease_m"]
            d_min = max(edit.get("min_center_distance_m", 1.0),
                        d_old - amt["max_decrease_m"] if amt.get("max_decrease_m") else 0.0)
            ring = self.cfg["approach_ring"]
            base_angle = math.atan2(z0 - rz, x0 - rx)   # 角度0 = 現在位置への方向（直線的に近づける案）
            out = []
            r = d_max
            while r >= d_min - 1e-9:
                for k in range(ring["angles"]):
                    a = base_angle + 2 * math.pi * k / ring["angles"]
                    out.append((f"r{r:.2f}_a{k}", rx + r * math.cos(a), rz + r * math.sin(a)))
                r -= ring["radius_step_m"]
            info = {"reference_id": ref["object_id"], "d_old_m": round(d_old, 4),
                    "required_d_range_m": [round(d_min, 4), round(d_max, 4)]}

            def ok(c):
                o = find_object(c, tid)
                d = math.hypot(o["position_m"]["x"] - rx, o["position_m"]["z"] - rz)
                return d_min - 1e-6 <= d <= d_max + 1e-6
            return out, ok, info

        # relocate: 行き先が指示されない移動。格子候補
        g = self.cfg["relocate_grid"]
        xs = [p[0] for p in scene["boundary"]]
        zs = [p[1] for p in scene["boundary"]]
        out = []
        x = min(xs) + g["offset_m"]
        while x <= max(xs) - g["offset_m"] + 1e-9:
            z = min(zs) + g["offset_m"]
            while z <= max(zs) - g["offset_m"] + 1e-9:
                out.append((f"g{x:.1f}_{z:.1f}", x, z))
                z += g["step_m"]
            x += g["step_m"]
        mm = edit["min_move_m"]

        def ok_reloc(c):
            o = find_object(c, tid)
            return math.hypot(o["position_m"]["x"] - x0, o["position_m"]["z"] - z0) >= mm - 1e-9
        return out, ok_reloc, {"min_move_m": mm}

    # ---------------------------------------------------------------- ranking
    def plan(self, scene, edit, weights):
        t0 = time.perf_counter()
        positions, instruction_ok, info = self._positions(scene, edit)
        limit = self.cfg["candidate_limit"]
        sampled = False
        if len(positions) > limit:
            rng = random.Random(self.cfg["seed"])
            keep = sorted(rng.sample(range(len(positions)), limit))
            if 0 not in keep:          # 直線的な最小案は常に残す
                keep = [0] + keep[1:]
            positions = [positions[i] for i in keep]
            sampled = True
        lam = self.cfg["change_cost_weight"]
        diag = site_diagonal(scene)
        f_before = self.registry.evaluate(scene)
        targets = edit["resolved_target_ids"]
        evaluated, rejected_geom, rejected_instr = [], 0, 0
        for idx, (label, x, z) in enumerate(positions):
            cand = copy.deepcopy(scene)
            moved = 0.0
            for tid in targets:
                o = find_object(cand, tid)
                if edit["action"] == "move_delta":
                    nx, nz = o["position_m"]["x"] + edit["delta_m"]["x"], o["position_m"]["z"] + edit["delta_m"]["z"]
                else:
                    nx, nz = x, z
                moved += math.hypot(nx - o["position_m"]["x"], nz - o["position_m"]["z"])
                o["position_m"]["x"], o["position_m"]["z"] = nx, nz
            violations = validate_scene(cand, check_ids=targets)
            if violations:
                rejected_geom += 1
                if len(positions) == 1:
                    raise PlanError("infeasible", "幾何制約違反のため提案できません", violations=violations)
                continue
            if not instruction_ok(cand):
                rejected_instr += 1
                continue
            feats = self.registry.evaluate(cand)
            if not all(feats["validity_by_id"].values()):
                rejected_geom += 1
                continue
            u = utility(weights, feats["values_by_id"])
            cost = moved / diag
            evaluated.append({"candidate_index": idx, "label": label, "scene": cand, "features": feats,
                              "utility": u, "change_cost": cost, "score": u - lam * cost,
                              "moved_m": moved})
        elapsed = (time.perf_counter() - t0) * 1000
        stats = {"generated": len(positions), "sampled_from_more": sampled,
                 "rejected_geometry": rejected_geom, "rejected_instruction": rejected_instr,
                 "feasible": len(evaluated), "planning_ms": elapsed, "lambda": lam,
                 "seed": self.cfg["seed"], **info}
        if not evaluated:
            raise PlanError("infeasible", "指示と幾何制約を満たす候補がありません", stats=stats)
        evaluated.sort(key=lambda c: (-round(c["score"], 12), round(c["change_cost"], 12), c["candidate_index"]))
        return evaluated, f_before, stats


def summarize(c):
    return {"label": c["label"], "score": round(c["score"], 6), "utility": round(c["utility"], 6),
            "change_cost": round(c["change_cost"], 6), "moved_m": round(c["moved_m"], 3),
            "features": {k: (round(v, 6) if v is not None else None)
                         for k, v in c["features"]["values_by_id"].items()}}
