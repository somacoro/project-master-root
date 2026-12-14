"""領域・物体つきの場面と特徴量（pw-scene-regions-v0、開発版）。

区別するもの:
  公開の初期配置（scene["initial"]）・システムの初案・各時点の直前の案（proposals）。
  初期の木の位置の変更（場面定義の initial を変える）と、対話中の木の移動（編集。既定の権限では不可）。
  物体の追加・削除・移動、新しい種類の登録（カタログ外。今回は登録せず必要な情報を返す）、領域の作成・編集。
  ベンチの台数と座席数（定員・利用可能の換算は研究者の模擬設定）。
領域はデータ（ID・形・用途・ラベル）。「中央に広場が一つ」を前提にしない（東西二広場・中央通路の場面も同じ処理）。
座標: x 東・z 北（m）、yaw 0=北向き・90=東向き（spatial.geom と同じ）。面積は格子（既定0.5m）のセル中心で数える。
"""
import copy
import hashlib
import json
import math
from collections import deque

import numpy as np

from ..spatial import geom
from . import SCENE_VERSION

CATALOG_TYPES = {"tree": {"dims_m": {"x": 1.0, "z": 1.0}, "shape": "circle"},
                 "bench": {"dims_m": {"x": 2.0, "z": 0.8}, "shape": "rect"}}   # config/catalog.json（basic-three-v1）と同じ寸法
FEATURES = ("lawn_area", "event_area", "seats", "rest_seats")
FEATURE_INFO = {
    "lawn_area": {"unit": "m2", "label": "連結した利用可能な芝生の面積",
                  "def": "用途 lawn の領域（範囲指定があればその領域）から障害物（物体の外形＋余裕）を除いたセルの、最大連結成分の面積"},
    "event_area": {"unit": "m2", "label": "イベントに使える面積（障害物を除く）",
                   "def": "用途 event_uses（既定 lawn・paving）のセルから障害物を除き、幅 event_min_width_m の正方形が入る部分"
                          "（形態学的オープニング）の最大連結成分の面積。芝生と重なってよい"},
    "seats": {"unit": "seat", "label": "利用可能な座席数",
              "def": "Σ 種類ごとの定員 × 利用可能（敷地内・他の物体と重ならない・正面の余地 front_clear_m に木や他の物体がない）"},
    "rest_seats": {"unit": "seat", "label": "木の近くで休める座席数",
                   "def": "利用可能な座席のうち、物体の中心が最も近い木の中心から rest_tree_dist_m 以内のもの"},
}


def sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


# ------------------------------------------------------------------ 幾何（格子）
def point_in_poly(x, z, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        if (z1 > z) != (z2 > z):
            xi = x1 + (z - z1) * (x2 - x1) / (z2 - z1)
            if x < xi:
                inside = not inside
    return inside


class Grid:
    def __init__(self, width, depth, cell):
        self.W, self.H, self.c = float(width), float(depth), float(cell)
        self.nx, self.nz = int(round(self.W / self.c)), int(round(self.H / self.c))
        xs = (np.arange(self.nx) + 0.5) * self.c
        zs = (np.arange(self.nz) + 0.5) * self.c
        self.X, self.Z = np.meshgrid(xs, zs, indexing="xy")   # 形 (nz, nx)
        self.cell_area = self.c * self.c

    def poly_mask(self, poly):
        xs = [p[0] for p in poly]
        zs = [p[1] for p in poly]
        m = np.zeros(self.X.shape, dtype=bool)
        i0, i1 = max(int(math.floor(min(xs) / self.c)) - 1, 0), min(int(math.ceil(max(xs) / self.c)) + 1, self.nx)
        j0, j1 = max(int(math.floor(min(zs) / self.c)) - 1, 0), min(int(math.ceil(max(zs) / self.c)) + 1, self.nz)
        for j in range(j0, j1):
            for i in range(i0, i1):
                if point_in_poly(self.X[j, i], self.Z[j, i], poly):
                    m[j, i] = True
        return m

    def disk_mask(self, cx, cz, r):
        return (self.X - cx) ** 2 + (self.Z - cz) ** 2 <= r * r


def shape_poly(shape):
    if shape["type"] == "rect":
        x0, z0, x1, z1 = shape["x0"], shape["z0"], shape["x1"], shape["z1"]
        return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
    if shape["type"] == "polygon":
        return [tuple(p) for p in shape["pts"]]
    raise ValueError(f"unknown shape type {shape['type']}")


def shape_area(shape):
    p = shape_poly(shape)
    return abs(sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))) / 2.0


def largest_component(mask):
    """4近傍の最大連結成分（セル数, マスク）。"""
    nz, nx = mask.shape
    seen = np.zeros_like(mask)
    best, best_cells = 0, None
    for j in range(nz):
        for i in range(nx):
            if mask[j, i] and not seen[j, i]:
                q = deque([(j, i)])
                seen[j, i] = True
                cells = []
                while q:
                    a, b = q.popleft()
                    cells.append((a, b))
                    for da, db in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        u, v = a + da, b + db
                        if 0 <= u < nz and 0 <= v < nx and mask[u, v] and not seen[u, v]:
                            seen[u, v] = True
                            q.append((u, v))
                if len(cells) > best:
                    best, best_cells = len(cells), cells
    out = np.zeros_like(mask)
    if best_cells:
        jj, ii = zip(*best_cells)
        out[list(jj), list(ii)] = True
    return best, out


def _shift_and(mask, offsets):
    nz, nx = mask.shape
    out = mask.copy()
    for dj, di in offsets:
        sh = np.zeros_like(mask)
        js, je = max(0, -dj), min(nz, nz - dj)
        is_, ie = max(0, -di), min(nx, nx - di)
        sh[js:je, is_:ie] = mask[js + dj:je + dj, is_ + di:ie + di]
        out &= sh
    return out


def _shift_or(mask, offsets):
    nz, nx = mask.shape
    out = mask.copy()
    for dj, di in offsets:
        sh = np.zeros_like(mask)
        js, je = max(0, dj), min(nz, nz + dj)
        is_, ie = max(0, di), min(nx, nx + di)
        sh[js:je, is_:ie] = mask[js - dj:je - dj, is_ - di:ie - di]
        out |= sh
    return out


def opening_square(mask, width_m, cell):
    """幅 width_m の正方形の構造要素によるオープニング（その正方形が入る部分だけを残す）。"""
    k = max(int(round(width_m / cell)), 1)
    offs = [(dj, di) for dj in range(k) for di in range(k)]
    er = _shift_and(mask, offs)                 # 左下の角を基準に正方形全体が mask 内
    return _shift_or(er, offs) & mask


# ------------------------------------------------------------------ 場面
def object_poly(o, clearance=0.0):
    t = CATALOG_TYPES[o["type"]]
    d = t["dims_m"]
    if t["shape"] == "circle":
        r = d["x"] / 2.0 + clearance
        return None, (float(o["x"]), float(o["z"]), r)
    dims = {"x": d["x"] + 2 * clearance, "z": d["z"] + 2 * clearance}
    return geom.footprint(float(o["x"]), float(o["z"]), float(o.get("yaw_deg", 0.0)), dims), None


def front_zone_poly(o, depth):
    """ベンチの正面側の余地（幅は物体と同じ、奥行き depth）。"""
    d = CATALOG_TYPES[o["type"]]["dims_m"]
    lz0, lz1 = d["z"] / 2.0, d["z"] / 2.0 + depth
    pts = [(-d["x"] / 2.0, lz0), (d["x"] / 2.0, lz0), (d["x"] / 2.0, lz1), (-d["x"] / 2.0, lz1)]
    return [geom.local_to_world(float(o["x"]), float(o["z"]), float(o.get("yaw_deg", 0.0)), lx, lz) for lx, lz in pts]


def _poly_intersects_circle(poly, cx, cz, r):
    if point_in_poly(cx, cz, poly):
        return True
    for i in range(len(poly)):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % len(poly)]
        dx, dz = x2 - x1, z2 - z1
        t = max(0.0, min(1.0, ((cx - x1) * dx + (cz - z1) * dz) / (dx * dx + dz * dz)))
        if (x1 + t * dx - cx) ** 2 + (z1 + t * dz - cz) ** 2 <= r * r:
            return True
    return False


def _polys_intersect(a, b):
    """凸多角形の SAT。"""
    for poly in (a, b):
        for i in range(len(poly)):
            (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % len(poly)]
            nx_, nz_ = -(z2 - z1), x2 - x1
            pa = [p[0] * nx_ + p[1] * nz_ for p in a]
            pb = [p[0] * nx_ + p[1] * nz_ for p in b]
            if max(pa) <= min(pb) + 1e-9 or max(pb) <= min(pa) + 1e-9:
                return False
    return True


def shapes_overlap(o1, o2):
    p1, c1 = object_poly(o1)
    p2, c2 = object_poly(o2)
    if c1 and c2:
        return (c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2 < (c1[2] + c2[2]) ** 2
    if c1:
        return _poly_intersects_circle(p2, *c1)
    if c2:
        return _poly_intersects_circle(p1, *c2)
    return _polys_intersect(p1, p2)


def inside_site(o, W, H):
    p, c = object_poly(o)
    if c:
        return c[0] - c[2] >= 0 and c[0] + c[2] <= W and c[1] - c[2] >= 0 and c[1] + c[2] <= H
    return all(0 <= x <= W and 0 <= z <= H for x, z in p)


class State:
    """ある時点の配置（物体と領域）。公開情報だけ。"""

    def __init__(self, objects, regions):
        self.objects = {o["id"]: copy.deepcopy(o) for o in objects}
        self.regions = {r["id"]: copy.deepcopy(r) for r in regions}

    def to_json(self):
        return {"objects": [self.objects[k] for k in sorted(self.objects)], "regions": [self.regions[k] for k in sorted(self.regions)]}

    @classmethod
    def from_json(cls, d):
        return cls(d["objects"], d["regions"])

    def key(self):
        return sha(self.to_json())


class Scene:
    """場面定義（公開）。initial は公開の初期配置。settings は研究者の模擬設定（本人の条件ではない）。"""

    def __init__(self, spec):
        self.spec = copy.deepcopy(spec)
        self.id = spec["scene_id"]
        self.W, self.H = spec["site"]["width_m"], spec["site"]["depth_m"]
        self.st = spec["settings"]
        self.grid = Grid(self.W, self.H, self.st["grid_m"])
        self._mask_cache = {}

    # 初期化・保存
    def initial_state(self):
        return State(self.spec["initial"]["objects"], self.spec["initial"]["regions"])

    def spec_hash(self):
        return sha(self.spec)

    def public_view(self):
        """支援側へ渡す公開情報（場面定義そのもの。私的な設定はここに入れない）。"""
        return copy.deepcopy(self.spec)

    def region_poly(self, region):
        return shape_poly(region["shape"])

    def _region_mask(self, region):
        k = sha(region["shape"])
        if k not in self._mask_cache:
            self._mask_cache[k] = self.grid.poly_mask(shape_poly(region["shape"]))
        return self._mask_cache[k]

    def obstacle_mask(self, state, clearance):
        m = np.zeros(self.grid.X.shape, dtype=bool)
        for o in state.objects.values():
            p, c = object_poly(o, clearance)
            if c:
                m |= self.grid.disk_mask(*c)
            else:
                m |= self.grid.poly_mask(p)
        return m

    def use_mask(self, state, uses, scope=None):
        m = np.zeros(self.grid.X.shape, dtype=bool)
        for r in state.regions.values():
            if r["use"] in uses and (scope is None or r["id"] in scope):
                m |= self._region_mask(r)
        return m

    # 物体ごとの利用可能性
    def object_checks(self, state):
        out = {}
        objs = list(state.objects.values())
        path = self.use_mask(state, ("path",))
        lawn = self.use_mask(state, ("lawn",))
        for o in objs:
            if o["type"] != "bench":
                continue
            reasons = []
            if not inside_site(o, self.W, self.H):
                reasons.append("outside_site")
            if any(shapes_overlap(o, q) for q in objs if q["id"] != o["id"]):
                reasons.append("overlap")
            fz = front_zone_poly(o, self.st["front_clear_m"])
            if not all(0 <= x <= self.W and 0 <= z <= self.H for x, z in fz):
                reasons.append("front_outside_site")
            for q in objs:
                if q["id"] == o["id"]:
                    continue
                p2, c2 = object_poly(q)
                if (c2 and _poly_intersects_circle(fz, *c2)) or (p2 and _polys_intersect(fz, p2)):
                    reasons.append(f"front_blocked_by:{q['id']}")
            fp = self.grid.poly_mask(object_poly(o)[0])
            if path[fp].any():
                reasons.append("on_path")
            if self.st.get("bench_on_lawn_unavailable") and lawn[fp].any():
                reasons.append("on_lawn")
            trees = [q for q in objs if q["type"] == "tree"]
            dmin = min((math.hypot(o["x"] - t["x"], o["z"] - t["z"]) for t in trees), default=float("inf"))
            out[o["id"]] = {"available": not reasons, "reasons": reasons,
                            "capacity": self.st["seat_capacity"][o["type"]], "near_tree": dmin <= self.st["rest_tree_dist_m"],
                            "nearest_tree_m": round(dmin, 3)}
        return out

    def geometry_violations(self, state):
        v = []
        objs = list(state.objects.values())
        for i, o in enumerate(objs):
            if not inside_site(o, self.W, self.H):
                v.append({"kind": "outside_site", "id": o["id"]})
            for q in objs[i + 1:]:
                if shapes_overlap(o, q):
                    v.append({"kind": "overlap", "ids": [o["id"], q["id"]]})
        return v

    # 特徴量
    def features(self, state, lawn_scope=None):
        st = self.st
        g = self.grid
        obst = self.obstacle_mask(state, st["obstacle_clearance_m"])
        lawn = self.use_mask(state, ("lawn",), lawn_scope) & ~obst
        n_lawn, lawn_cc = largest_component(lawn)
        usable = self.use_mask(state, tuple(st["event_uses"])) & ~self.use_mask(state, ("path", "planting")) & ~obst
        ev = opening_square(usable, st["event_min_width_m"], g.c)
        n_ev, ev_cc = largest_component(ev)
        chk = self.object_checks(state)
        seats = sum(c["capacity"] for c in chk.values() if c["available"])
        rest = sum(c["capacity"] for c in chk.values() if c["available"] and c["near_tree"])
        return {
            "lawn_area": round(n_lawn * g.cell_area, 4),
            "lawn_total_m2": round(float(self.use_mask(state, ("lawn",), lawn_scope).sum()) * g.cell_area, 4),
            "event_area": round(n_ev * g.cell_area, 4),
            "seats": int(seats), "rest_seats": int(rest),
            "bench_count": sum(1 for o in state.objects.values() if o["type"] == "bench"),
            "benches_unavailable": {k: c["reasons"] for k, c in chk.items() if not c["available"]},
            "geometry_violations": self.geometry_violations(state),
            "_masks": {"lawn_cc": lawn_cc, "event_cc": ev_cc},
        }

    def normalization(self):
        """s_k = clip((f_k - lo)/(hi - lo), 0, 1)。lo・hi は公開の場面定義から決める研究者の設定（本人の目標ではない）。"""
        st = self.st
        n = st["normalization"]
        out = {}
        for k in FEATURES:
            rule = n[k]
            if rule["hi"] == "max_lawn_variant_area":
                hi = 0.0
                for r in self.spec["initial"]["regions"]:
                    if r["use"] == "lawn":
                        vs = [shape_area(v) for v in (r.get("variants") or {}).values()] or [shape_area(r["shape"])]
                        hi += max(vs)
            elif rule["hi"] == "usable_area":
                # 用途 event_uses の和集合から通路・植栽を除いた面積（物体なし）。芝生は形の候補の最大で数える（重なりは二重に数えない）
                tmp = self.initial_state()
                m = np.zeros(self.grid.X.shape, dtype=bool)
                for r in tmp.regions.values():
                    if r["use"] in st["event_uses"]:
                        for v in ((r.get("variants") or {}).values() or [r["shape"]]):
                            m |= self.grid.poly_mask(shape_poly(v))
                        m |= self._region_mask(r)
                m &= ~self.use_mask(tmp, ("path", "planting"))
                hi = float(m.sum()) * self.grid.cell_area
            elif rule["hi"] == "max_benches_x_capacity":
                hi = float(self.spec["edit_permission"]["types"]["bench"]["max_count"] * st["seat_capacity"]["bench"])
            elif rule["hi"] == "rest_slots_x_capacity":
                hi = float(sum(1 for s in self.spec["slots"] if s.get("near_tree")) * st["seat_capacity"]["bench"])
                hi = max(hi, float(st["seat_capacity"]["bench"]))
            else:
                hi = float(rule["hi"])
            out[k] = {"lo": float(rule.get("lo", 0.0)), "hi": round(hi, 4), "rule": rule["hi"]}
        return out


def satisfaction(feats, norm, items, lawn_scope_feats=None):
    """各評価項目の満たされ方 s ∈ [0,1]（方向: 多いほどよい）。"""
    s = {}
    for k in items:
        f = feats[k] if not (k == "lawn_area" and lawn_scope_feats is not None) else lawn_scope_feats
        lo, hi = norm[k]["lo"], norm[k]["hi"]
        s[k] = 0.0 if hi <= lo else float(min(1.0, max(0.0, (f - lo) / (hi - lo))))
    return s


# ------------------------------------------------------------------ 編集
def apply_edits(scene, state, ops, permission=None):
    """編集を順に適用した新しい State と、各操作の結果を返す。元の state は変えない。"""
    perm = permission or scene.spec["edit_permission"]
    new = State(list(state.objects.values()), list(state.regions.values()))
    log = []
    for op in ops:
        k = op["op"]
        if k == "add_object":
            t = op["type"]
            if t not in perm["types"]:
                log.append({"op": op, "result": "rejected", "reason": "type_not_permitted_or_not_in_catalog",
                            "needs": "カタログへの種類登録（寸法・定員・利用可能の条件・描画）と編集権限の追加"})
                continue
            if not perm["types"][t].get("add"):
                log.append({"op": op, "result": "rejected", "reason": "add_not_permitted"})
                continue
            cnt = sum(1 for o in new.objects.values() if o["type"] == t)
            if cnt + 1 > perm["types"][t]["max_count"]:
                log.append({"op": op, "result": "rejected", "reason": "max_count"})
                continue
            if op["id"] in new.objects:
                log.append({"op": op, "result": "rejected", "reason": "id_exists"})
                continue
            new.objects[op["id"]] = {"id": op["id"], "type": t, "x": op["x"], "z": op["z"], "yaw_deg": op.get("yaw_deg", 0.0),
                                     "slot": op.get("slot")}
            log.append({"op": op, "result": "applied"})
        elif k == "remove_object":
            o = new.objects.get(op["id"])
            if o is None:
                log.append({"op": op, "result": "rejected", "reason": "no_such_object"})
                continue
            tp = perm["types"].get(o["type"]) or {}
            if not tp.get("remove"):
                log.append({"op": op, "result": "rejected", "reason": "remove_not_permitted"})
                continue
            cnt = sum(1 for q in new.objects.values() if q["type"] == o["type"])
            if cnt - 1 < tp["min_count"]:
                log.append({"op": op, "result": "rejected", "reason": "min_count"})
                continue
            del new.objects[op["id"]]
            log.append({"op": op, "result": "applied"})
        elif k == "move_object":
            o = new.objects.get(op["id"])
            if o is None:
                log.append({"op": op, "result": "rejected", "reason": "no_such_object"})
                continue
            tp = perm["types"].get(o["type"]) or {}
            if not tp.get("move"):
                log.append({"op": op, "result": "rejected", "reason": "move_not_permitted",
                            "note": "対話中の移動は不可（初期の位置を変えるのは場面定義の変更で、編集ではない）"})
                continue
            o.update(x=op["x"], z=op["z"], yaw_deg=op.get("yaw_deg", o.get("yaw_deg", 0.0)), slot=op.get("slot"))
            log.append({"op": op, "result": "applied"})
        elif k == "set_region_variant":
            r = new.regions.get(op["id"])
            if r is None or op["variant"] not in (r.get("variants") or {}):
                log.append({"op": op, "result": "rejected", "reason": "no_such_region_or_variant"})
                continue
            if not perm.get("regions", {}).get("edit_variant"):
                log.append({"op": op, "result": "rejected", "reason": "region_edit_not_permitted"})
                continue
            r["shape"] = copy.deepcopy(r["variants"][op["variant"]])
            r["variant"] = op["variant"]
            log.append({"op": op, "result": "applied"})
        elif k == "create_region":
            if not perm.get("regions", {}).get("create"):
                log.append({"op": op, "result": "rejected", "reason": "region_create_not_permitted"})
                continue
            if op["id"] in new.regions:
                log.append({"op": op, "result": "rejected", "reason": "id_exists"})
                continue
            new.regions[op["id"]] = {"id": op["id"], "use": op["use"], "shape": copy.deepcopy(op["shape"]), "labels": op.get("labels", [])}
            log.append({"op": op, "result": "applied"})
        elif k == "delete_region":
            if op["id"] not in new.regions:
                log.append({"op": op, "result": "rejected", "reason": "no_such_region"})
                continue
            if not perm.get("regions", {}).get("delete"):
                log.append({"op": op, "result": "rejected", "reason": "region_delete_not_permitted"})
                continue
            del new.regions[op["id"]]
            log.append({"op": op, "result": "applied"})
        else:
            log.append({"op": op, "result": "rejected", "reason": "unknown_op"})
    return new, log


def region_by_label(state, label, use=None):
    return sorted(r["id"] for r in state.regions.values() if label in (r.get("labels") or []) and (use is None or r["use"] == use))
