"""結果を変えない高速化（pw-fast-equal-v1、開発版）。旧版のコードは変えず、同じ値を返す別の実装を、場面と評価器の派生クラスとして足す。

旧版で時間がかかっていた箇所（analysis/spatial_step2_pw_v7.py timing で計測）:
  1. scene_w.largest_component … マスクの全セルを Python の幅優先探索でたどる。候補 1 件の特徴量（芝生の最大のまとまり・イベントに使えるまとまり）に 2 回呼ばれる
  2. geo.RegionalValues.value の use_region（ラベルつきの芝生領域）… 範囲つきの芝生の広さを 1 つ数えるために、特徴量全体（イベント面積・物体の利用可能性・幾何違反）を作り直す。
     評価器は支援処理の呼び出しごとに作られるので、同じ候補集合を再利用した巡でも、候補ごとに毎回計算していた
  3. 物体の外形から決まる計算（外形のマスク・敷地内か・対ごとの重なり・正面の余地・除外領域との交差）… 木 29 本と置き場のベンチの同じ組合せを、候補ごとに計算し直していた
ここでの置き換え:
  largest_component_fast … 行ごとの連続区間（run）を union-find でつなぐ。戻り値（セル数, 最大成分のマスク）は旧版と同じ。
      同じ大きさの成分が複数ある時は、旧版と同じく、行→列の順で最初に現れる成分を選ぶ
  FastEnvScene.features  … 旧版の Scene.features と同じ式。最大連結成分だけ上の関数を使う
  FastEnvScene.obstacle_mask・object_checks・geometry_violations … 旧版と同じ判定を、物体の種類・位置・向きを鍵に記憶した部品（マスク・真偽）から組み立てる。
      理由と違反の文字列・並び順（物体IDを含む）は旧版と同じ順で作る。記憶するのは外形だけで決まる値で、物体IDには結び付けない
  FastEnvScene.lawn_area_scoped … features(state, lawn_scope)["lawn_area"] と同じ値を、芝生の部分だけ計算して返す
  FastRegionalValues     … 範囲つきの値の計算で上の二つを使う。値・キャッシュの鍵は旧版と同じ
同じ値になることは、候補集合のハッシュ（配置・特徴量を含む）と、採点の全行（s・U・F・順位）で照合する（spatial_step2_pw_v7.py timing）。一致しなければ使わない。
物体の ID・操作の履歴・敷地の設定・基準配置・範囲・十分性・操作目標・同点規則には触れない（数え方を変えていない）。
"""
import math

import numpy as np

from ..consensus_w import scene_w as SW
from ..consensus_w2.geo import RegionalValues
from ..consensus_w3 import select3 as S3
from ..consensus_w3.env import EnvScene, polys_intersect_general
from . import FAST7_VERSION


def largest_component_fast(mask):
    """4 近傍の最大連結成分（セル数, マスク）。scene_w.largest_component と同じ戻り値。"""
    nz, nx = mask.shape
    out = np.zeros_like(mask)
    if not mask.any():
        return 0, out
    pad = np.zeros((nz, nx + 2), dtype=np.int8)
    pad[:, 1:-1] = mask
    d = np.diff(pad, axis=1)
    rs, cs = np.nonzero(d == 1)          # 区間の開始（行→列の順）
    re_, ce = np.nonzero(d == -1)        # 区間の終了（排他的）
    n = len(rs)
    rows, starts, ends = rs.tolist(), cs.tolist(), ce.tolist()
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    first = {}
    for i, r in enumerate(rows):
        first.setdefault(r, i)
    bounds = sorted(first.items())
    span = {r: (i, bounds[k + 1][1] if k + 1 < len(bounds) else n) for k, (r, i) in enumerate(bounds)}
    for r, (a0, a1) in span.items():
        if r + 1 not in span:
            continue
        b0, b1 = span[r + 1]
        i, j = a0, b0
        while i < a1 and j < b1:
            if starts[i] < ends[j] and starts[j] < ends[i]:      # 列の区間が重なる＝上下に隣り合うセルがある
                ra, rb = find(i), find(j)
                if ra != rb:
                    if ra < rb:
                        parent[rb] = ra
                    else:
                        parent[ra] = rb
            if ends[i] <= ends[j]:
                i += 1
            else:
                j += 1
    size, head = {}, {}
    for i in range(n):
        r = find(i)
        size[r] = size.get(r, 0) + ends[i] - starts[i]
        if r not in head:
            head[r] = i                   # 行→列の順で最初の区間（＝旧版が最初に出会うセルを含む区間）
    best = min(size, key=lambda r: (-size[r], head[r]))
    for i in range(n):
        if find(i) == best:
            out[rows[i], starts[i]:ends[i]] = True
    return size[best], out


def _shape_key(shape):
    if shape["type"] == "rect":
        return ("rect", shape["x0"], shape["z0"], shape["x1"], shape["z1"])
    return (shape["type"], tuple(tuple(p) for p in shape["pts"]))


class FastEnvScene(EnvScene):
    """EnvScene と同じ値を返す場面クラス。物体の外形から決まる計算（外形のマスク・敷地内か・対ごとの重なり・正面の余地・除外領域との交差）を、
    物体の種類・位置・向きを鍵に記憶して再利用する。判定の式と、理由・違反の並び順（物体の並び順・ID を含む文字列）は旧版と同じ。"""
    fast_version = FAST7_VERSION

    def __init__(self, spec):
        super().__init__(spec)
        self._m = {"obst": {}, "inside": {}, "overlap": {}, "fz": {}, "fblock": {}, "fp": {}, "strict": {}, "onexcl": {}, "region": {}}

    @staticmethod
    def _k(o):
        return (o["type"], float(o["x"]), float(o["z"]), float(o.get("yaw_deg", 0.0)))

    def _region_mask(self, region):
        k = _shape_key(region["shape"])
        m = self._m["region"].get(k)
        if m is None:
            m = self._m["region"][k] = self.grid.poly_mask(SW.shape_poly(region["shape"]))
        return m

    def obstacle_mask(self, state, clearance):
        m = np.zeros(self.grid.X.shape, dtype=bool)
        memo = self._m["obst"]
        for o in state.objects.values():
            key = (self._k(o), clearance)
            om = memo.get(key)
            if om is None:
                p, c = SW.object_poly(o, clearance)
                om = memo[key] = self.grid.disk_mask(*c) if c else self.grid.poly_mask(p)
            m |= om
        return m

    def _inside(self, o, ko):
        v = self._m["inside"].get(ko)
        if v is None:
            v = self._m["inside"][ko] = SW.inside_site(o, self.W, self.H)
        return v

    def _overlap(self, o, ko, q, kq):
        v = self._m["overlap"].get((ko, kq))
        if v is None:
            v = self._m["overlap"][(ko, kq)] = SW.shapes_overlap(o, q)
        return v

    def object_checks(self, state):
        out = {}
        M = self._m
        objs = list(state.objects.values())
        keys = [self._k(o) for o in objs]
        path = self.use_mask(state, ("path",))
        lawn = self.use_mask(state, ("lawn",))
        trees = [q for q in objs if q["type"] == "tree"]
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
                    p2, c2 = SW.object_poly(q)
                    blk = M["fblock"][(ko, kq)] = bool((c2 and SW._poly_intersects_circle(fz, *c2)) or (p2 and SW._polys_intersect(fz, p2)))
                if blk:
                    reasons.append(f"front_blocked_by:{q['id']}")
            fp = M["fp"].get(ko)
            if fp is None:
                fp = M["fp"][ko] = self.grid.poly_mask(SW.object_poly(o)[0])
            if path[fp].any():
                reasons.append("on_path")
            if self.st.get("bench_on_lawn_unavailable") and lawn[fp].any():
                reasons.append("on_lawn")
            dmin = min((math.hypot(o["x"] - t["x"], o["z"] - t["z"]) for t in trees), default=float("inf"))
            out[o["id"]] = {"available": not reasons, "reasons": reasons, "capacity": self.st["seat_capacity"][o["type"]], "near_tree": dmin <= self.st["rest_tree_dist_m"],
                            "nearest_tree_m": round(dmin, 3)}
        excl = self.excluded_regions(state)
        excl_key = tuple((r["id"], _shape_key(r["shape"])) for r in excl)
        for oid, c in out.items():           # EnvScene.object_checks の追加分（除外する用途の領域との厳密な判定）
            o = state.objects[oid]
            sk = (self._k(o), excl_key)
            extra = M["strict"].get(sk)
            if extra is None:
                extra = M["strict"][sk] = self._strict_reasons(o, state)
            if extra:
                c["reasons"] = list(c["reasons"]) + list(extra)
                c["available"] = False
        return out

    def geometry_violations(self, state):
        v = []
        M = self._m
        objs = list(state.objects.values())
        keys = [self._k(o) for o in objs]
        for i, (o, ko) in enumerate(zip(objs, keys)):
            if not self._inside(o, ko):
                v.append({"kind": "outside_site", "id": o["id"]})
            for q, kq in zip(objs[i + 1:], keys[i + 1:]):
                if self._overlap(o, ko, q, kq):
                    v.append({"kind": "overlap", "ids": [o["id"], q["id"]]})
        excl = self.excluded_regions(state)
        for o in state.objects.values():      # EnvScene.geometry_violations の追加分
            if o["type"] != "bench":
                continue
            ko = self._k(o)
            for r in excl:
                rk = (ko, r["id"], _shape_key(r["shape"]))
                hit = M["onexcl"].get(rk)
                if hit is None:
                    hit = M["onexcl"][rk] = polys_intersect_general(SW.object_poly(o)[0], SW.shape_poly(r["shape"]))
                if hit:
                    v.append({"kind": "on_excluded", "id": o["id"], "region": r["id"]})
        return v

    def features(self, state, lawn_scope=None):
        st = self.st
        g = self.grid
        obst = self.obstacle_mask(state, st["obstacle_clearance_m"])
        lawn = self.use_mask(state, ("lawn",), lawn_scope) & ~obst
        n_lawn, lawn_cc = largest_component_fast(lawn)
        usable = self.use_mask(state, tuple(st["event_uses"])) & ~self.use_mask(state, ("path", "planting")) & ~obst
        ev = SW.opening_square(usable, st["event_min_width_m"], g.c)
        n_ev, ev_cc = largest_component_fast(ev)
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

    def lawn_area_scoped(self, state, lawn_scope):
        """features(state, lawn_scope)["lawn_area"] と同じ値（芝生の部分だけ計算する）。"""
        obst = self.obstacle_mask(state, self.st["obstacle_clearance_m"])
        lawn = self.use_mask(state, ("lawn",), lawn_scope) & ~obst
        n_lawn, _ = largest_component_fast(lawn)
        return round(n_lawn * self.grid.cell_area, 4)


class FastRegionalValues(RegionalValues):
    def value(self, cand, item, scope):
        if scope is not None and scope.get("kind") == "use_region" and item == "lawn_area":
            key = (cand.get("physical_key") or cand["cand_id"], item, "use_region", tuple(sorted(scope.get("region_ids") or [])), scope.get("label"))
            if key not in self._val:
                self._val[key] = self.scene.lawn_area_scoped(self._state(cand), set(scope["region_ids"]))
            return self._val[key]
        return super().value(cand, item, scope)

    def lawn_in_scope(self, cand, label):
        st = self._state(cand)
        s = self.scene
        obst = s.obstacle_mask(st, s.st["obstacle_clearance_m"])
        m = s.use_mask(st, ("lawn",)) & ~obst & self._smask(label)
        n, _ = largest_component_fast(m)
        return round(n * s.grid.cell_area, 4)

    def event_in_scope(self, cand, label):
        st = self._state(cand)
        s = self.scene
        obst = s.obstacle_mask(st, s.st["obstacle_clearance_m"])
        usable = s.use_mask(st, tuple(s.st["event_uses"])) & ~s.use_mask(st, ("path", "planting")) & ~obst
        sm = self._smask(label)
        ev1 = SW.opening_square(usable & sm, s.st["event_min_width_m"], s.grid.c)
        n1, cc1 = largest_component_fast(ev1)
        ev0 = SW.opening_square(usable, s.st["event_min_width_m"], s.grid.c)
        n0, cc0 = largest_component_fast(ev0)
        m0 = float((cc0 & sm).sum()) * s.grid.cell_area
        return {"M1": round(n1 * s.grid.cell_area, 4), "M0": round(m0, 4), "site_largest": round(n0 * s.grid.cell_area, 4), "_cc1": cc1, "_cc0": cc0}


def fast_evaluator(scene, norm):
    """Evaluator3 と同じ評価器。範囲つきの値の計算だけ FastRegionalValues に替える（scene は FastEnvScene）。"""
    ev = S3.Evaluator3(scene, norm)
    ev.rv = FastRegionalValues(scene)
    return ev
