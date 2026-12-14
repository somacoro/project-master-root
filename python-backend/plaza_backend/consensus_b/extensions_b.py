"""拡張の無料開発（ext-dev-v0、2026-12-08、開発版・未採用）。固定5場面の FH 実行（v2.7）の前提にしない。

1. 台数の差: 「今回1台足して」（一回の追加指示＝操作）・「ベンチは2台がいい」（台数の好み＝持続）・「中央を空けたい」（領域の希望）を
   別の種類として採点する。理想図の台数から本人の必須台数を推定しない。意図した台数差（理想の台数≠公開の台数）と、
   画像からの検出漏れ（理想の台数≠検出数）を別の欄にする。
2. 広場全体の使い方の尺度（研究者の採点基準。本人が述べた条件とは別）: 中央の円と物体の外形の重なり、周縁の区画の占有、
   座席どうしの近さ（最近傍距離・一定距離内の組・まとまりの大きさ）。分散と集合を1本の尺度の両端とは仮定しない。
   数値の閾値は、本人がその発話で述べた場合だけ本人の条件として採点する。
3. 木の移動: 台数・本数を固定し、公開IDの木1本だけを可動にする（固定物の一覧と可動物の一覧に二重に登録しない）。
   「ベンチを木へ」と「木をベンチへ」で操作対象を区別し、固定した広場座標で、移動後の関係・重なり・各人の条件を計算し直す。
"""
import copy
import math

from ..spatial import geom

VERSION = "ext-dev-v0"
CENTER_R_RESEARCHER_M = 2.0       # 研究者の尺度: 中央の円の半径（本人が半径を述べた場合はその値で本人の条件を採点）
EDGE_BAND_M = 2.0                 # 研究者の尺度: 周縁帯の幅（敷地の端からの距離）
NEAR_PAIR_M = 3.0                 # 研究者の尺度: 「近い組」の中心距離
GRID_M = 0.05                     # 面積の数値積分の格子
MOVE_EPS_M = 0.05
ROT_EPS_DEG = 1.0
CRITERIA = {"center_radius_m": CENTER_R_RESEARCHER_M, "edge_band_m": EDGE_BAND_M, "near_pair_m": NEAR_PAIR_M, "grid_m": GRID_M,
            "peripheral_zones": "8 zones of the edge band (N, NE, E, SE, S, SW, W, NW by the bearing from the plaza center)",
            "note": "researcher measures; not a person's stated condition. A person's numeric threshold is scored only when stated"}


# ---------------------------------------------------------------------------------------------------- 1. 台数・領域の希望の採点
def counts(layout, t="bench"):
    return sum(1 for o in layout or [] if o.get("type") == t)


def footprint_poly(o, spec):
    ty = spec["types"][o.get("type", "bench")]
    dims = ty.get("dims_m") or ty["dims"]
    return geom.footprint(float(o["x"]), float(o["z"]), float(o["yaw_deg"]), dims)


def _inside_poly(x, z, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        if (z1 > z) != (z2 > z):
            xi = x1 + (z - z1) * (x2 - x1) / (z2 - z1)
            if x < xi:
                inside = not inside
    return inside


def disk_overlap_area(o, spec, cx, cz, r):
    """物体の外形（矩形）と円の重なり面積[m²]（格子での数値積分）。"""
    poly = footprint_poly(o, spec)
    xs = [p[0] for p in poly]
    zs = [p[1] for p in poly]
    x0, x1 = max(min(xs), cx - r), min(max(xs), cx + r)
    z0, z1 = max(min(zs), cz - r), min(max(zs), cz + r)
    if x0 >= x1 or z0 >= z1:
        return 0.0
    a = 0.0
    nx, nz = int(math.ceil((x1 - x0) / GRID_M)), int(math.ceil((z1 - z0) / GRID_M))
    for i in range(nx):
        x = x0 + (i + 0.5) * (x1 - x0) / nx
        for j in range(nz):
            z = z0 + (j + 0.5) * (z1 - z0) / nz
            if (x - cx) ** 2 + (z - cz) ** 2 <= r * r and _inside_poly(x, z, poly):
                a += (x1 - x0) / nx * (z1 - z0) / nz
    return a


def eval_ext_unit(unit, layout, base_layout, spec, center=(10.0, 5.0)):
    """台数・領域の単位。kind: add_once（操作）・remove_once（操作）・count_pref（持続）・clear_region（持続、半径は述べた場合だけ）。"""
    if layout is None:
        return {"verdict": "no_layout"}
    k, a = unit["kind"], unit.get("args") or {}
    t = a.get("type", "bench")
    if k in ("add_once", "remove_once"):
        if base_layout is None:
            return {"verdict": "undeterminable", "note": "base layout not determined"}
        d = counts(layout, t) - counts(base_layout, t)
        want = a.get("n", 1) if k == "add_once" else -a.get("n", 1)
        ok = d >= want if k == "add_once" else d <= want
        return {"verdict": "satisfied" if ok else "unsatisfied", "count_base": counts(base_layout, t), "count": counts(layout, t), "change": d}
    if k == "count_pref":
        n = counts(layout, t)
        lo, hi = a.get("min"), a.get("max")
        ok = (lo is None or n >= lo) and (hi is None or n <= hi)
        return {"verdict": "satisfied" if ok else "unsatisfied", "count": n, "min": lo, "max": hi}
    if k == "clear_region":
        r = a.get("radius_m")
        rr = r if r is not None else CENTER_R_RESEARCHER_M
        areas = {o["id"]: round(disk_overlap_area(o, spec, center[0], center[1], rr), 4) for o in layout if o.get("type", "bench") in a.get("types", ["bench"])}
        tot = round(sum(areas.values()), 4)
        if r is None:
            return {"verdict": "undeterminable", "note": "the person did not state a size; researcher measure only",
                    "researcher_radius_m": rr, "overlap_area_m2": tot, "overlap_by_object": areas}
        return {"verdict": "satisfied" if tot <= 1e-9 else "unsatisfied", "stated_radius_m": r, "overlap_area_m2": tot,
                "overlap_by_object": areas, "rule": "no footprint area inside the stated circle (footprint, not center)"}
    raise ValueError(k)


def detection_table(person_rows):
    """person_rows: [{person, ideal_count(E のみ), detected_count(P 側の本文), public_count}] → 意図した台数差と検出漏れを分ける。"""
    out = []
    for r in person_rows:
        out.append(dict(r, intended_difference_vs_public=r["ideal_count"] - r["public_count"],
                        detection_missing=max(0, r["ideal_count"] - r["detected_count"]),
                        detection_extra=max(0, r["detected_count"] - r["ideal_count"]),
                        note="the ideal count is not used as the person's required count"))
    return out


# ---------------------------------------------------------------------------------------------------- 2. 広場全体の尺度（研究者）
def plaza_measures(layout, spec, center=(10.0, 5.0), t="bench"):
    objs = [o for o in layout or [] if o.get("type") == t]
    w, d = spec["plaza"]["width_m"], spec["plaza"]["depth_m"]
    c_area = {o["id"]: disk_overlap_area(o, spec, center[0], center[1], CENTER_R_RESEARCHER_M) for o in objs}
    zones = set()
    edge_objs = []
    for o in objs:
        x, z = float(o["x"]), float(o["z"])
        if min(x, w - x, z, d - z) <= EDGE_BAND_M:
            edge_objs.append(o["id"])
            b = float(geom.bearing_deg(x - center[0], z - center[1]))
            zones.add(geom.SECTORS[int(math.floor((b + 22.5) / 45.0)) % 8])
    nn = []
    pairs = 0
    for i, o in enumerate(objs):
        ds = [math.hypot(o["x"] - p["x"], o["z"] - p["z"]) for j, p in enumerate(objs) if j != i]
        if ds:
            nn.append(min(ds))
    for i in range(len(objs)):
        for j in range(i + 1, len(objs)):
            if math.hypot(objs[i]["x"] - objs[j]["x"], objs[i]["z"] - objs[j]["z"]) <= NEAR_PAIR_M:
                pairs += 1
    # まとまり: NEAR_PAIR_M 以内をつないだ連結成分の最大の大きさ
    parent = list(range(len(objs)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for i in range(len(objs)):
        for j in range(i + 1, len(objs)):
            if math.hypot(objs[i]["x"] - objs[j]["x"], objs[i]["z"] - objs[j]["z"]) <= NEAR_PAIR_M:
                parent[find(i)] = find(j)
    sizes = {}
    for i in range(len(objs)):
        sizes[find(i)] = sizes.get(find(i), 0) + 1
    return {"n": len(objs), "center_overlap_area_m2": round(sum(c_area.values()), 4),
            "center_overlap_objects": sorted(k for k, v in c_area.items() if v > 1e-9),
            "edge_band_objects": sorted(edge_objs), "peripheral_zones_occupied": sorted(zones), "n_peripheral_zones": len(zones),
            "nearest_neighbor_mean_m": round(sum(nn) / len(nn), 3) if nn else None, "near_pairs": pairs,
            "largest_cluster": max(sizes.values()) if sizes else 0, "criteria": CRITERIA}


# ---------------------------------------------------------------------------------------------------- 3. 木の移動
TREE_PERMISSION = {"permission_version": "tree-move-dev-v0", "movable_tree_ids": ["T1"], "fixed_anchor_ids": ["T2"],
                   "counts": "fixed (no add / remove of benches or trees)",
                   "registration": "T1 is listed once, as a movable object with its public ID; it is not in fixed_anchors"}


def tree_scene(base_scene_public, movable_tree="T1"):
    """公開の場面から、木1本だけを可動物にした場面を作る（同じ公開ID。固定物の一覧からは外す）。"""
    sp = copy.deepcopy(base_scene_public)
    anchors = sp["spec"]["fixed_anchors"]
    tree = next(a for a in anchors if a["id"] == movable_tree)
    sp["spec"]["fixed_anchors"] = [a for a in anchors if a["id"] != movable_tree]
    sp["initial_layout"] = sp["initial_layout"] + [{"id": movable_tree, "type": "tree", "x": tree["x"], "z": tree["z"], "yaw_deg": 0.0}]
    return sp


def check_registration(sp):
    ids_anchor = {a["id"] for a in sp["spec"]["fixed_anchors"]}
    ids_mov = [o["id"] for o in sp["initial_layout"]]
    return {"double_registered": sorted(ids_anchor & set(ids_mov)), "duplicate_movable_ids": sorted({i for i in ids_mov if ids_mov.count(i) > 1})}


def validate_move(base, new, op_target, permission=TREE_PERMISSION):
    """共通の編集権限: ID の集合・台数は変わらない、固定の木は動かない（固定物の一覧に無いので配置に現れたら拒否）、
    今回の操作の対象以外の可動物が動いたら記録する（拒否はしない。「木をベンチへ」でベンチが動いた等を区別して残す）。"""
    probs = []
    b = {o["id"]: o for o in base}
    n = {o["id"]: o for o in new}
    if set(b) != set(n):
        probs.append(f"id set changed: {sorted(set(b) ^ set(n))}")
    for fid in permission["fixed_anchor_ids"]:
        if fid in n:
            probs.append(f"fixed anchor {fid} appears in the layout")
    moved = []
    for i in sorted(set(b) & set(n)):
        dm = math.hypot(n[i]["x"] - b[i]["x"], n[i]["z"] - b[i]["z"])
        dy = float(geom.ang_err(n[i]["yaw_deg"], b[i]["yaw_deg"])) if b[i]["type"] != "tree" else 0.0
        if dm > MOVE_EPS_M or dy > ROT_EPS_DEG:
            moved.append({"id": i, "type": b[i]["type"], "moved_m": round(dm, 3), "rotated_deg": round(dy, 2)})
    non_target = [m for m in moved if m["id"] != op_target]
    trees_moved = [m["id"] for m in moved if m["type"] == "tree"]
    bad_tree = [t for t in trees_moved if t not in permission["movable_tree_ids"]]
    if bad_tree:
        probs.append(f"tree not movable: {bad_tree}")
    return {"ok": not probs, "problems": probs, "moved": moved, "op_target": op_target, "target_moved": any(m["id"] == op_target for m in moved),
            "non_target_moved": non_target}


def move_toward(layout, target, toward, stop_dist):
    """操作の実行（決定的）: target を toward の中心へ向けて直線で動かし、中心距離を stop_dist にする。向きは変えない。"""
    L = copy.deepcopy(layout)
    P = {o["id"]: o for o in L}
    t, r = P[target], P[toward]
    dx, dz = r["x"] - t["x"], r["z"] - t["z"]
    d = math.hypot(dx, dz)
    if d <= stop_dist:
        return L
    k = (d - stop_dist) / d
    t["x"] = round(t["x"] + dx * k, 4)
    t["z"] = round(t["z"] + dz * k, 4)
    return L


def relations_after(layout, anchors, pairs):
    """移動後の関係（中心距離・方位）を固定した広場座標で計算し直す。pairs: [(subject, reference)]。"""
    P = {a["id"]: (a["x"], a["z"]) for a in anchors}
    P.update({o["id"]: (o["x"], o["z"]) for o in layout})
    out = []
    for s, r in pairs:
        dx, dz = P[s][0] - P[r][0], P[s][1] - P[r][1]
        b = float(geom.bearing_deg(dx, dz))
        out.append({"subject": s, "reference": r, "dist_m": round(math.hypot(dx, dz), 3), "bearing_deg": round(b, 1),
                    "sector": geom.SECTORS[int(math.floor((b + 22.5) / 45.0)) % 8]})
    return out
