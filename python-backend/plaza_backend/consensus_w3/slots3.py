"""公開環境だけから置き場を作る規則（pw-slots-env-v2、開発版）。希望・模擬の正解・評価結果・班別の理想図を見ない。

既存の置き場（spec["slots"]）は残す。新しい候補位置を三つの族で作り、物理的に有効なものを、公開の属性の層ごとに間引いて足す。
  T 木の周り   : 各木の中心から ring_m（2.25 m）で東西南北の4点。向きは木と反対側。
  B 縁         : 敷地の外接矩形の4辺の内側 inset_m（0.9 m）、角から start_m（2.0 m）、spacing_m（4.0 m）おき、内向き。
                 除外領域・通路・植栽の多角形の各辺の外側 inset_m、辺に沿って spacing_m おき、領域と反対向き（非矩形の辺も同じ規則）。
  G 内部の格子 : 敷地の外接矩形に grid_m（6.0 m）の格子（原点から grid_m/2 ずらす）。向きは、置ける面の重心の方向に最も近い東西南北。
有効性（初期配置からベンチを全て除き、木は残し、芝生は最小の形の候補にした状態）:
  敷地内・他の物体と重ならない・正面の余地が空く・通路の上でない・最小の芝生の上でない・除外領域と外形も正面の余地も交差しない（厳密な判定）。
公開の属性（層）: 木の近く（最も近い木から rest_tree_dist_m 以内）× 東西（地理的範囲。未確定・境界上は「他」）× 中央の内外（中央の範囲が決まる場合）。
間引き: 層ごとに、既存の置き場と合わせて per_stratum 個になるまで足す。層の中では、生成順の最初の点から始め、既に選んだ点（既存を含む）からの
  最小距離が最大の点を順に選ぶ（遠い点から埋める。同点は生成順）。既存・先に選んだ置き場から dedupe_m（3.0 m）以内の点は候補にしない。
"""
import copy
import math

from ..consensus_w import scene_w as SW
from ..consensus_w2 import geo as G
from ..consensus_w2 import slots as SLT2
from . import SLOTS3_VERSION

RULE = {"version": SLOTS3_VERSION, "inset_m": 0.9, "start_m": 2.0, "spacing_m": 4.0, "ring_m": 2.25, "grid_m": 6.0, "dedupe_m": 3.0,
        "per_stratum": 3, "families": ["T_tree_ring", "B_boundary_and_excluded_edges", "G_interior_lattice"],
        "strata": "near_tree × east/west/other × center in/out/undefined",
        "thinning": "層ごとに既存と合わせて per_stratum まで。遠い点から選ぶ（farthest-point、同点は生成順）",
        "validity_state": "初期配置からベンチを全て除き、木は残し、芝生は最小の形の候補",
        "not_used": ["人物の希望", "評価側の採点", "班別の理想図", "模擬の真の選好"]}


def _yaw_of(nx, nz):
    return round(math.degrees(math.atan2(nx, nz)) % 360.0, 2)


def _edge_points(L, start, spacing):
    if L < 2 * start:
        return [round(L / 2.0, 3)] if L >= 2.0 else []
    pts, t = [], start
    while t <= L - start + 1e-9:
        pts.append(round(t, 3))
        t += spacing
    return pts


def raw_positions(scene, families=("T", "B", "G")):
    r = RULE
    W, H = scene.W, scene.H
    out = []
    init = scene.spec["initial"]
    if "T" in families:
        for t in sorted((o for o in init["objects"] if o["type"] == "tree"), key=lambda o: (len(o["id"]), o["id"])):
            for tag, dx, dz in (("E", 1, 0), ("W", -1, 0), ("N", 0, 1), ("S", 0, -1)):
                out.append(("T", f"{t['id']}{tag}", t["x"] + dx * r["ring_m"], t["z"] + dz * r["ring_m"], _yaw_of(dx, dz)))
    if "B" in families:
        for x in _edge_points(W, r["start_m"], r["spacing_m"]):
            out.append(("B", "siteS", x, r["inset_m"], 0.0))
        for x in _edge_points(W, r["start_m"], r["spacing_m"]):
            out.append(("B", "siteN", x, H - r["inset_m"], 180.0))
        for z in _edge_points(H, r["start_m"], r["spacing_m"]):
            out.append(("B", "siteW", r["inset_m"], z, 90.0))
        for z in _edge_points(H, r["start_m"], r["spacing_m"]):
            out.append(("B", "siteE", W - r["inset_m"], z, 270.0))
        uses = ("path", "planting") + tuple(getattr(scene, "excluded_uses", ()))
        for reg in sorted(init["regions"], key=lambda q: q["id"]):
            if reg["use"] not in uses:
                continue
            poly = SW.shape_poly(reg["shape"])
            n = len(poly)
            for i in range(n):
                (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
                L = math.hypot(x2 - x1, z2 - z1)
                if L < 1e-6:
                    continue
                ux, uz = (x2 - x1) / L, (z2 - z1) / L
                nx, nz = uz, -ux                                   # 右手側の法線。中点から少し出た点が領域の内側なら反対向きにする
                mx, mz = (x1 + x2) / 2 + nx * 0.05, (z1 + z2) / 2 + nz * 0.05
                if SW.point_in_poly(mx, mz, poly):
                    nx, nz = -nx, -nz
                for t in _edge_points(L, min(r["start_m"], L / 2), r["spacing_m"]):
                    out.append(("B", f"{reg['id']}e{i}", x1 + ux * t + nx * r["inset_m"], z1 + uz * t + nz * r["inset_m"], _yaw_of(nx, nz)))
    if "G" in families:
        pm = scene.placeable_mask() if hasattr(scene, "placeable_mask") else None
        if pm is not None and pm.any():
            cx, cz = float(scene.grid.X[pm].mean()), float(scene.grid.Z[pm].mean())
        else:
            cx, cz = W / 2, H / 2
        g = r["grid_m"]
        nxn, nzn = int(math.floor((W - g / 2) / g)) + 1, int(math.floor((H - g / 2) / g)) + 1
        for j in range(nzn):
            for i in range(nxn):
                x, z = g / 2 + i * g, g / 2 + j * g
                dx, dz = cx - x, cz - z
                if abs(dx) >= abs(dz):
                    nx, nz = (1, 0) if dx >= 0 else (-1, 0)
                else:
                    nx, nz = (0, 1) if dz >= 0 else (0, -1)
                out.append(("G", f"g{i}_{j}", x, z, _yaw_of(nx, nz)))
    return [(f, tag, round(x, 3), round(z, 3), yaw) for f, tag, x, z, yaw in out]


def slot_attributes(scene, x, z, geo=None):
    """置き場の公開の属性（層の鍵）。"""
    geo = geo or G.geo_scopes(scene)
    trees = [o for o in scene.spec["initial"]["objects"] if o["type"] == "tree"]
    dmin = min((math.hypot(x - t["x"], z - t["z"]) for t in trees), default=float("inf"))
    e, w = G.point_in_scope(geo["東"], x, z, scene.W, scene.H), G.point_in_scope(geo["西"], x, z, scene.W, scene.H)
    ew = "東" if e is True else "西" if w is True else "他"
    c = geo.get("中央") or {}
    cen = "undefined" if c.get("unresolved") or not c else ("in" if G.point_in_scope(c, x, z, scene.W, scene.H) is True else "out")
    ns = "北" if z > scene.H / 2 else "南"
    entries = scene.spec["site"].get("entries") or []
    dent = min((math.hypot(x - en["x"], z - en["z"]) for en in entries), default=None)
    return {"near_tree": dmin <= scene.st["rest_tree_dist_m"], "nearest_tree_m": round(dmin, 2), "ew": ew, "ns": ns, "center": cen,
            "nearest_entry_m": None if dent is None else round(dent, 2)}


def stratum(a):
    return (bool(a["near_tree"]), a["ew"], a["center"])


def _covered_by(scene, o):
    """この置き場のベンチ外形を覆う芝生の形の候補（公開の場面定義から）。"""
    out = []
    fp = SW.object_poly(o)[0]
    for reg in scene.spec["initial"]["regions"]:
        if reg["use"] != "lawn":
            continue
        for vname, shp in sorted((reg.get("variants") or {}).items()):
            if SW.shape_area(shp) <= 1e-9:
                continue
            from .env import polys_intersect_general
            if polys_intersect_general(fp, SW.shape_poly(shp)):
                out.append(f"{reg['id']}:{vname}")
    return out


def build(scene, families=("T", "B", "G"), per_stratum=None, keep_existing=True):
    """置き場の一覧（既存＋新規）と、棄却・間引きの記録を返す。"""
    r = RULE
    per = r["per_stratum"] if per_stratum is None else per_stratum
    st = SLT2.validity_state(scene)
    geo = G.geo_scopes(scene)
    existing = [dict(s) for s in (scene.spec.get("slots") or [])] if keep_existing else []
    for s in existing:
        s.setdefault("attrs", slot_attributes(scene, s["x"], s["z"], geo))
        s.setdefault("family", "existing")
    valid, rejected = [], []
    for i, (fam, tag, x, z, yaw) in enumerate(raw_positions(scene, families)):
        sid = f"V{fam}_{tag}_{i:03d}"
        probe = {"id": "probe", "type": "bench", "x": x, "z": z, "yaw_deg": yaw}
        tmp = SW.State(list(st.objects.values()) + [probe], list(st.regions.values()))
        chk = scene.object_checks(tmp)["probe"]
        reasons = list(chk["reasons"])
        if scene.geometry_violations(tmp):
            reasons.append("geometry_violation")
        if reasons:
            rejected.append({"id": sid, "family": fam, "x": x, "z": z, "yaw_deg": yaw, "reasons": sorted(set(reasons))})
            continue
        valid.append({"id": sid, "x": x, "z": z, "yaw_deg": yaw, "family": fam, "attrs": slot_attributes(scene, x, z, geo), "order": i})
    chosen = list(existing)
    thinned = []
    strata = {}
    for s in valid:
        strata.setdefault(stratum(s["attrs"]), []).append(s)
    log = {}
    for key in sorted(strata, key=lambda k: (not k[0], k[1], k[2])):
        pool = list(strata[key])
        have = [s for s in chosen if stratum(s["attrs"]) == key]
        n_new = max(0, per - len(have))
        picked = []
        while len(picked) < n_new:
            pool = [s for s in pool if all(math.hypot(s["x"] - q["x"], s["z"] - q["z"]) >= r["dedupe_m"] for q in chosen)]
            if not pool:
                break
            if not (have or picked):
                best = pool[0]
            else:
                ref = have + picked
                best = max(pool, key=lambda s: (round(min(math.hypot(s["x"] - q["x"], s["z"] - q["z"]) for q in ref), 6), -s["order"]))
            picked.append(best)
            chosen.append(best)
            pool = [s for s in pool if s is not best]
        log["|".join(map(str, key))] = {"valid": len(strata[key]), "existing": len(have), "added": len(picked)}
        thinned += [s["id"] for s in strata[key] if s not in picked]
    out = []
    for s in chosen:
        a = s["attrs"]
        probe = {"id": "p", "type": "bench", "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}
        out.append({"id": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"], "near_tree": bool(a["near_tree"]),
                    "note": s.get("note") or f"{s['family']}（{SLOTS3_VERSION}）", "family": s["family"], "attrs": a,
                    "covered_by_lawn_variants": _covered_by(scene, probe)})
    meta = {"rule": dict(r, per_stratum=per, families_used=list(families)), "n_existing": len(existing), "n_raw": len(raw_positions(scene, families)),
            "n_valid": len(valid), "n_rejected": len(rejected), "n_added": len(out) - len(existing), "n_total": len(out), "by_stratum": log,
            "rejected_reasons": _count([x["reasons"][0].split(":")[0] for x in rejected]),
            "by_family": _count([s["family"] for s in out]), "n_thinned": len(thinned)}
    return out, {"meta": meta, "rejected": rejected}


def _count(xs):
    d = {}
    for x in xs:
        d[x] = d.get(x, 0) + 1
    return d


def with_slots(spec, slots, meta=None):
    """置き場を差し替えた環境データ（公開）。slots の公開の属性は候補の分類に使うので残す。"""
    s = copy.deepcopy(spec)
    s["slots"] = [dict(x) for x in slots]
    if meta is not None:
        s["slots_rule"] = meta
    return s
