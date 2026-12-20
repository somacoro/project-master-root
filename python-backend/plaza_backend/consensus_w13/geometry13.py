"""部品（地上の占有・上部の被覆）つきの幾何（pw-geometry-v13、開発版・未採用）。公開の場面定義と公開の配置だけを使う。

  RefScene13 … 参照実装（記憶なし。EnvScene を継承し、物体の外形を registry13.ground_parts の部品で判定する）
  Scene13    … 高速版（FastEnvScene を継承し、種類・位置・向きを鍵に記憶した部品から同じ値を組み立てる）
既存の種類（木・ベンチ・机）だけの配置では、旧版（EnvScene／FastEnvScene）と同じ値を返す（回帰で照合する）。
足した違反の種類（配置ごとに判定。置き場の静的な検査とは別）
  on_excluded          … 屋根の被覆・支柱、ステージの外形が、除外する用途（敷地の外・施設）の領域と交わる（ベンチは旧版と同じ）
  paving_lawn_overlap  … 舗装の領域と芝生の領域が重なる（v12 と同じ。格子で数える）
  roof_over_tree       … 屋根の被覆が、木の中心から tree_clear_m の円と交わる
  roof_overlap_roof    … 屋根の被覆どうしが交わる（接するだけは可）
  roof_over_disallowed … 屋根の被覆が、下に置けない種類（allowed_under 以外。ステージなど）の外形と交わる
  roof_on_lawn・stage_on_lawn … 屋根の被覆・ステージの外形が、今の芝生の領域と交わる
被覆（cover_map）… ベンチ・机の外形の四隅と中心が、同じ一つの屋根の被覆の中（境界を含む）にある時だけ「被覆されている」。
"""
import math

import numpy as np

from ..consensus_w import scene_w as SW
from ..consensus_w3.env import EnvScene, polys_intersect_general
from ..consensus_w7 import fast7 as F7
from . import registry13 as R13

NEW_KINDS = ("paving_lawn_overlap", "roof_over_tree", "roof_overlap_roof", "roof_over_disallowed", "roof_on_lawn", "stage_on_lawn")


def _settings(scene):
    return ((scene.spec.get("rules13") or {}).get("settings")) or R13.SET13


def _inside_site(o, W, H):
    for k, v in R13.ground_parts(o):
        if k == "circle":
            if not (v[0] - v[2] >= 0 and v[0] + v[2] <= W and v[1] - v[2] >= 0 and v[1] + v[2] <= H):
                return False
        elif not all(0 <= x <= W and 0 <= z <= H for x, z in v):
            return False
    c = R13.cover_poly(o)
    return c is None or all(0 <= x <= W and 0 <= z <= H for x, z in c)


def _overlap(o, q):
    return any(R13.parts_intersect(a, b) for a in R13.ground_parts(o) for b in R13.ground_parts(q))


def _covered_by(o, roof, eps):
    out = R13.outline_poly(o)
    if out is None:
        return False
    cov = R13.cover_poly(roof)
    pts = list(out) + [(float(o["x"]), float(o["z"]))]
    return all(R13.point_in_rect_poly(p, cov, eps) for p in pts)


def _sorted_objs(state, t):
    return [state.objects[k] for k in sorted(state.objects) if state.objects[k]["type"] == t]


def _lawn_regions(state):
    return [r for r in sorted(state.regions.values(), key=lambda r: r["id"]) if r["use"] == "lawn" and r.get("shape") and SW.shape_area(r["shape"]) > 0]


def _paved_regions(state):
    return [r for r in sorted(state.regions.values(), key=lambda r: r["id"]) if r.get("surface") == "paved" and r.get("shape") and SW.shape_area(r["shape"]) > 0]


class RefScene13(EnvScene):
    """参照実装（記憶なし）。"""
    geometry_version = "ref"

    def obstacle_mask(self, state, clearance):
        m = np.zeros(self.grid.X.shape, dtype=bool)
        for o in state.objects.values():
            for k, v in R13.ground_parts(o, clearance):
                m |= self.grid.disk_mask(*v) if k == "circle" else self.grid.poly_mask(v)
        return m

    def object_checks(self, state):
        out = {}
        objs = list(state.objects.values())
        path = SW.Scene.use_mask(self, state, ("path",))
        lawn = SW.Scene.use_mask(self, state, ("lawn",))
        trees = [q for q in objs if q["type"] == "tree"]
        for o in objs:
            if o["type"] != "bench":
                continue
            reasons = []
            if not _inside_site(o, self.W, self.H):
                reasons.append("outside_site")
            if any(_overlap(o, q) for q in objs if q["id"] != o["id"]):
                reasons.append("overlap")
            fz = SW.front_zone_poly(o, self.st["front_clear_m"])
            if not all(0 <= x <= self.W and 0 <= z <= self.H for x, z in fz):
                reasons.append("front_outside_site")
            for q in objs:
                if q["id"] != o["id"] and any(R13.parts_intersect(("poly", fz), p) for p in R13.ground_parts(q)):
                    reasons.append(f"front_blocked_by:{q['id']}")
            fp = self.grid.poly_mask(R13.outline_poly(o))
            if path[fp].any():
                reasons.append("on_path")
            if self.st.get("bench_on_lawn_unavailable") and lawn[fp].any():
                reasons.append("on_lawn")
            dmin = min((math.hypot(o["x"] - t["x"], o["z"] - t["z"]) for t in trees), default=float("inf"))
            reasons += self._strict_reasons(o, state)
            out[o["id"]] = {"available": not reasons, "reasons": reasons, "capacity": self.st["seat_capacity"][o["type"]], "near_tree": bool(dmin <= self.st["rest_tree_dist_m"]), "nearest_tree_m": round(float(dmin), 3)}
        return out

    def rule_violations13(self, state):
        g = _settings(self)["roof"]
        v = []
        excl = sorted(self.excluded_regions(state), key=lambda r: r["id"])
        lawns = _lawn_regions(state)
        for t in ("roof", "stage"):
            for o in _sorted_objs(state, t):
                polys = [p for k, p in R13.ground_parts(o) if k == "poly"] + ([R13.cover_poly(o)] if R13.cover_poly(o) else [])
                for r in excl:
                    if any(polys_intersect_general(p, SW.shape_poly(r["shape"])) for p in polys):
                        v.append({"kind": "on_excluded", "id": o["id"], "region": r["id"]})
        if lawns:
            lm = np.zeros(self.grid.X.shape, dtype=bool)
            for r in lawns:
                lm |= self.grid.poly_mask(SW.shape_poly(r["shape"]))
            for r in _paved_regions(state):
                ov = float((self.grid.poly_mask(SW.shape_poly(r["shape"])) & lm).sum()) * self.grid.cell_area
                if ov > 0:
                    v.append({"kind": "paving_lawn_overlap", "id": r["id"], "area_m2": round(ov, 2)})
        roofs = _sorted_objs(state, "roof")
        trees = _sorted_objs(state, "tree")
        for i, r in enumerate(roofs):
            cov = R13.cover_poly(r)
            for t in trees:
                if SW._poly_intersects_circle(cov, t["x"], t["z"], g["tree_clear_m"]):
                    v.append({"kind": "roof_over_tree", "id": r["id"], "tree": t["id"]})
            for r2 in roofs[i + 1:]:
                if SW._polys_intersect(cov, R13.cover_poly(r2)):
                    v.append({"kind": "roof_overlap_roof", "ids": [r["id"], r2["id"]]})
            for q in [state.objects[k] for k in sorted(state.objects)]:
                if q["type"] in ("roof", "tree") or q["type"] in g["allowed_under"]:
                    continue
                if any(R13.parts_intersect(("poly", cov), p) for p in R13.ground_parts(q)):
                    v.append({"kind": "roof_over_disallowed", "id": r["id"], "object": q["id"], "type": q["type"]})
            for lr in lawns:
                if polys_intersect_general(cov, SW.shape_poly(lr["shape"])):
                    v.append({"kind": "roof_on_lawn", "id": r["id"], "region": lr["id"]})
        for s in _sorted_objs(state, "stage"):
            for lr in lawns:
                if polys_intersect_general(R13.outline_poly(s), SW.shape_poly(lr["shape"])):
                    v.append({"kind": "stage_on_lawn", "id": s["id"], "region": lr["id"]})
        return v

    def geometry_violations(self, state):
        v = []
        objs = list(state.objects.values())
        for i, o in enumerate(objs):
            if not _inside_site(o, self.W, self.H):
                v.append({"kind": "outside_site", "id": o["id"]})
            for q in objs[i + 1:]:
                if _overlap(o, q):
                    v.append({"kind": "overlap", "ids": [o["id"], q["id"]]})
        for o in objs:
            if o["type"] != "bench":
                continue
            for r in self.excluded_regions(state):
                if polys_intersect_general(R13.outline_poly(o), SW.shape_poly(r["shape"])):
                    v.append({"kind": "on_excluded", "id": o["id"], "region": r["id"]})
        return v + self.rule_violations13(state)

    def cover_map(self, state):
        """ベンチ・机ごとに、被覆している屋根の ID（なければ None）。"""
        eps = _settings(self)["roof"]["cover_eps"]
        roofs = _sorted_objs(state, "roof")
        return {k: next((r["id"] for r in roofs if _covered_by(o, r, eps)), None) for k, o in sorted(state.objects.items()) if o["type"] in ("bench", "table")}

    def cover_mask(self, state):
        m = np.zeros(self.grid.X.shape, dtype=bool)
        for r in _sorted_objs(state, "roof"):
            m |= self.grid.poly_mask(R13.cover_poly(r))
        return m


class Scene13(F7.FastEnvScene):
    """高速版。RefScene13 と同じ値を返す（H1-F で全候補を照合する）。記憶の鍵は種類・位置・向き（と相手・領域の形）で、物体 ID には結び付けない。"""
    geometry_version = "fast"

    def __init__(self, spec):
        super().__init__(spec)
        self._m13 = {"rule": {}, "cover": {}, "covmask": {}, "pave": {}}
        self._g13 = _settings(self)

    def obstacle_mask(self, state, clearance):
        m = np.zeros(self.grid.X.shape, dtype=bool)
        memo = self._m["obst"]
        for o in state.objects.values():
            key = (self._k(o), clearance)
            om = memo.get(key)
            if om is None:
                om = np.zeros(self.grid.X.shape, dtype=bool)
                for k, v in R13.ground_parts(o, clearance):
                    om |= self.grid.disk_mask(*v) if k == "circle" else self.grid.poly_mask(v)
                memo[key] = om
            m |= om
        return m

    def _inside(self, o, ko):
        v = self._m["inside"].get(ko)
        if v is None:
            v = self._m["inside"][ko] = _inside_site(o, self.W, self.H)
        return v

    def _overlap(self, o, ko, q, kq):
        v = self._m["overlap"].get((ko, kq))
        if v is None:
            v = self._m["overlap"][(ko, kq)] = _overlap(o, q)
        return v

    def object_checks(self, state):
        out = {}
        M = self._m
        objs = list(state.objects.values())
        keys = [self._k(o) for o in objs]
        path = self.use_mask(state, ("path",))
        lawn = self.use_mask(state, ("lawn",))
        trees = [q for q in objs if q["type"] == "tree"]
        excl = self.excluded_regions(state)
        excl_key = tuple((r["id"], F7._shape_key(r["shape"])) for r in excl)
        for o, ko in zip(objs, keys):
            if o["type"] != "bench":
                continue
            reasons = []
            if not self._inside(o, ko):
                reasons.append("outside_site")
            if any(self._overlap(o, ko, q, kq) for q, kq in zip(objs, keys) if q["id"] != o["id"]):
                reasons.append("overlap")
            fzd = M["fz"].get(ko)
            if fzd is None:
                fz = SW.front_zone_poly(o, self.st["front_clear_m"])
                fzd = M["fz"][ko] = (fz, all(0 <= x <= self.W and 0 <= z <= self.H for x, z in fz))
            fz, fz_in = fzd
            if not fz_in:
                reasons.append("front_outside_site")
            for q, kq in zip(objs, keys):
                if q["id"] == o["id"]:
                    continue
                blk = M["fblock"].get((ko, kq))
                if blk is None:
                    blk = M["fblock"][(ko, kq)] = any(R13.parts_intersect(("poly", fz), p) for p in R13.ground_parts(q))
                if blk:
                    reasons.append(f"front_blocked_by:{q['id']}")
            fp = M["fp"].get(ko)
            if fp is None:
                fp = M["fp"][ko] = self.grid.poly_mask(R13.outline_poly(o))
            if path[fp].any():
                reasons.append("on_path")
            if self.st.get("bench_on_lawn_unavailable") and lawn[fp].any():
                reasons.append("on_lawn")
            dmin = min((math.hypot(o["x"] - t["x"], o["z"] - t["z"]) for t in trees), default=float("inf"))
            sk = (ko, excl_key)
            extra = M["strict"].get(sk)
            if extra is None:
                extra = M["strict"][sk] = self._strict_reasons(o, state)
            reasons += list(extra)
            out[o["id"]] = {"available": not reasons, "reasons": reasons, "capacity": self.st["seat_capacity"][o["type"]], "near_tree": bool(dmin <= self.st["rest_tree_dist_m"]), "nearest_tree_m": round(float(dmin), 3)}
        return out

    def _memo(self, key, fn):
        v = self._m13["rule"].get(key)
        if v is None:
            v = self._m13["rule"][key] = bool(fn())
        return v

    def rule_violations13(self, state):
        g = self._g13["roof"]
        v = []
        excl = sorted(self.excluded_regions(state), key=lambda r: r["id"])
        lawns = _lawn_regions(state)
        roofs = _sorted_objs(state, "roof")
        stages = _sorted_objs(state, "stage")
        for o in roofs + stages:
            ko = self._k(o)
            for r in excl:
                def hit(o=o, r=r):
                    polys = [p for k, p in R13.ground_parts(o) if k == "poly"] + ([R13.cover_poly(o)] if R13.cover_poly(o) else [])
                    return any(polys_intersect_general(p, SW.shape_poly(r["shape"])) for p in polys)
                if self._memo(("excl", ko, r["id"], F7._shape_key(r["shape"])), hit):
                    v.append({"kind": "on_excluded", "id": o["id"], "region": r["id"]})
        paved = _paved_regions(state)
        if lawns and paved:
            for r in paved:
                pk = (tuple((lr["id"], F7._shape_key(lr["shape"])) for lr in lawns), r["id"], F7._shape_key(r["shape"]))
                ov = self._m13["pave"].get(pk)
                if ov is None:
                    lm = np.zeros(self.grid.X.shape, dtype=bool)
                    for lr in lawns:
                        lm |= self._region_mask(lr)
                    ov = self._m13["pave"][pk] = float((self._region_mask(r) & lm).sum()) * self.grid.cell_area
                if ov > 0:
                    v.append({"kind": "paving_lawn_overlap", "id": r["id"], "area_m2": round(ov, 2)})
        if roofs:
            trees = _sorted_objs(state, "tree")
            others = [state.objects[k] for k in sorted(state.objects) if state.objects[k]["type"] not in ("roof", "tree") and state.objects[k]["type"] not in g["allowed_under"]]
            for i, r in enumerate(roofs):
                kr = self._k(r)
                for t in trees:
                    if self._memo(("rt", kr, t["x"], t["z"]), lambda r=r, t=t: SW._poly_intersects_circle(R13.cover_poly(r), t["x"], t["z"], g["tree_clear_m"])):
                        v.append({"kind": "roof_over_tree", "id": r["id"], "tree": t["id"]})
                for r2 in roofs[i + 1:]:
                    if self._memo(("rr", kr, self._k(r2)), lambda r=r, r2=r2: SW._polys_intersect(R13.cover_poly(r), R13.cover_poly(r2))):
                        v.append({"kind": "roof_overlap_roof", "ids": [r["id"], r2["id"]]})
                for q in others:
                    if self._memo(("rd", kr, self._k(q)), lambda r=r, q=q: any(R13.parts_intersect(("poly", R13.cover_poly(r)), p) for p in R13.ground_parts(q))):
                        v.append({"kind": "roof_over_disallowed", "id": r["id"], "object": q["id"], "type": q["type"]})
                for lr in lawns:
                    if self._memo(("rl", kr, F7._shape_key(lr["shape"])), lambda r=r, lr=lr: polys_intersect_general(R13.cover_poly(r), SW.shape_poly(lr["shape"]))):
                        v.append({"kind": "roof_on_lawn", "id": r["id"], "region": lr["id"]})
        for s in stages:
            for lr in lawns:
                if self._memo(("sl", self._k(s), F7._shape_key(lr["shape"])), lambda s=s, lr=lr: polys_intersect_general(R13.outline_poly(s), SW.shape_poly(lr["shape"]))):
                    v.append({"kind": "stage_on_lawn", "id": s["id"], "region": lr["id"]})
        return v

    def geometry_violations(self, state):
        return super().geometry_violations(state) + self.rule_violations13(state)

    def cover_map(self, state):
        eps = self._g13["roof"]["cover_eps"]
        roofs = _sorted_objs(state, "roof")
        out = {}
        for k, o in sorted(state.objects.items()):
            if o["type"] not in ("bench", "table"):
                continue
            ko = self._k(o)
            hit = None
            for r in roofs:
                key = (self._k(r), ko)
                c = self._m13["cover"].get(key)
                if c is None:
                    c = self._m13["cover"][key] = _covered_by(o, r, eps)
                if c:
                    hit = r["id"]
                    break
            out[k] = hit
        return out

    def cover_mask(self, state):
        m = np.zeros(self.grid.X.shape, dtype=bool)
        for r in _sorted_objs(state, "roof"):
            kr = self._k(r)
            cm = self._m13["covmask"].get(kr)
            if cm is None:
                cm = self._m13["covmask"][kr] = self.grid.poly_mask(R13.cover_poly(r))
            m |= cm
        return m


def compare(ref, fast, state):
    """参照実装と高速版の判定の照合（違反・利用可能性・被覆・障害物の面）。一致しない項目の名前を返す。"""
    from ..consensus_w3 import boundary as B
    bad = []
    if B.canonical(ref.geometry_violations(state)) != B.canonical(fast.geometry_violations(state)):
        bad.append("geometry_violations")
    if B.canonical(ref.object_checks(state)) != B.canonical(fast.object_checks(state)):
        bad.append("object_checks")
    if ref.cover_map(state) != fast.cover_map(state):
        bad.append("cover_map")
    for c in (0.0, ref.st["obstacle_clearance_m"]):
        if not np.array_equal(ref.obstacle_mask(state, c), fast.obstacle_mask(state, c)):
            bad.append(f"obstacle_mask:{c}")
    if not np.array_equal(ref.cover_mask(state), fast.cover_mask(state)):
        bad.append("cover_mask")
    return bad
