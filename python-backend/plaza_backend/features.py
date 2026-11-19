"""FeatureRegistry と特徴計算（05の暫定式）。

全特徴は [0,1]。値の大小は性質の強さで、好き嫌いは符号付き重みで表す。
配列の位置に意味を持たせず、feature_id をキーにする。
"""
import math
from functools import lru_cache

from .geometry import world_footprint


def _point_segment_distance(px, pz, ax, az, bx, bz):
    dx, dz = bx - ax, bz - az
    L2 = dx * dx + dz * dz
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / L2))
    cx, cz = ax + t * dx, az + t * dz
    return math.hypot(px - cx, pz - cz)


def _inside_convex(px, pz, poly):
    sign = 0
    n = len(poly)
    for i in range(n):
        (ax, az), (bx, bz) = poly[i], poly[(i + 1) % n]
        c = (bx - ax) * (pz - az) - (bz - az) * (px - ax)
        if abs(c) < 1e-12:
            continue
        s = 1 if c > 0 else -1
        if sign == 0:
            sign = s
        elif s != sign:
            return False
    return True


def point_polygon_distance(px, pz, poly):
    """凸多角形までの距離。内部は0。"""
    if _inside_convex(px, pz, poly):
        return 0.0
    n = len(poly)
    return min(_point_segment_distance(px, pz, *poly[i], *poly[(i + 1) % n]) for i in range(n))


# ---------------------------------------------------------------- calculators

def shade_proximity(scene, params):
    """各ベンチから最近傍樹木中心までの距離 d に exp(-(d-d0)^2/(2σ^2)) を平均。"""
    benches = [o for o in scene["objects"] if params["bench_role"] in o["roles"]]
    trees = [o for o in scene["objects"] if params["tree_role"] in o["roles"]]
    if not benches or not trees:
        return 0.0, {"empty": "no_bench" if not benches else "no_tree"}
    d0, sig = params["preferred_distance_m"], params["sigma_m"]
    per = {}
    for b in benches:
        bx, bz = b["position_m"]["x"], b["position_m"]["z"]
        d = min(math.hypot(bx - t["position_m"]["x"], bz - t["position_m"]["z"]) for t in trees)
        per[b["object_id"]] = {"nearest_tree_distance_m": round(d, 4),
                               "score": math.exp(-((d - d0) ** 2) / (2 * sig * sig))}
    return sum(v["score"] for v in per.values()) / len(per), {"per_bench": per}


@lru_cache(maxsize=4096)
def _object_distance_grid(poly, grid):
    return tuple(point_polygon_distance(x, z, poly) for x, z in grid)


@lru_cache(maxsize=64)
def _boundary_distance_grid(boundary, grid):
    n = len(boundary)
    return tuple(min(_point_segment_distance(x, z, *boundary[i], *boundary[(i + 1) % n]) for i in range(n))
                 for x, z in grid)


@lru_cache(maxsize=16)
def _grid(x0, x1, z0, z1, step):
    nx, nz = int(round((x1 - x0) / step)), int(round((z1 - z0) / step))
    return tuple((x0 + i * step, z0 + j * step) for i in range(nx + 1) for j in range(nz + 1))


def central_openness(scene, params):
    """中央評価領域に中心を持つ最大空虚円の半径 r を normalize_m で割って clip。

    物体ごとの格子距離をキャッシュするため、1物体だけ動かす候補の評価は差分計算に近い。
    """
    (x0, x1), (z0, z1) = params["region_x"], params["region_z"]
    grid = _grid(x0, x1, z0, z1, params["grid_step_m"])
    best = list(_boundary_distance_grid(tuple(tuple(p) for p in scene["boundary"]), grid))
    for o in scene["objects"]:
        poly = tuple((round(x, 9), round(z, 9)) for x, z in world_footprint(o))
        for i, d in enumerate(_object_distance_grid(poly, grid)):
            if d < best[i]:
                best[i] = d
    i_max = max(range(len(grid)), key=lambda i: (best[i], -i))
    r = best[i_max]
    return min(1.0, r / params["normalize_m"]), {"radius_m": round(r, 4),
                                                 "center_xz": list(grid[i_max]),
                                                 "objects_count": len(scene["objects"])}


CALCULATORS = {
    "shade_proximity_v1": shade_proximity,
    "central_openness_v1": central_openness,
}


class FeatureRegistry:
    """config["features"] に定義された feature_id → calculator。"""

    def __init__(self, config):
        fs = config["features"]
        self.feature_set_version = fs["feature_set_version"]
        self.definitions = {d["feature_id"]: d for d in fs["definitions"]}
        for d in self.definitions.values():
            if d["calculator_id"] not in CALCULATORS:
                raise ValueError(f"unknown calculator {d['calculator_id']}")

    @property
    def feature_ids(self):
        return list(self.definitions)

    def name(self, fid):
        return self.definitions[fid]["name"]

    def evaluate(self, scene):
        values, validity, diag = {}, {}, {}
        for fid, d in self.definitions.items():
            try:
                v, info = CALCULATORS[d["calculator_id"]](scene, d["parameters"])
                ok = isinstance(v, float) and math.isfinite(v) and 0.0 <= v <= 1.0
            except (KeyError, ValueError, ZeroDivisionError) as e:
                v, info, ok = None, {"error": repr(e)}, False
            values[fid], validity[fid], diag[fid] = (v if ok else None), ok, info
        return {"feature_set_version": self.feature_set_version, "values_by_id": values,
                "validity_by_id": validity, "diagnostics": diag}


def feature_delta(before, after):
    return {k: after["values_by_id"][k] - before["values_by_id"][k] for k in before["values_by_id"]
            if before["validity_by_id"][k] and after["validity_by_id"].get(k)}
