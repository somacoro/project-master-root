"""新しい種類（木の新植・机）と舗装の形、置き場の生成、関係の測定量（pw-objects-v1、開発版・未採用）。公開の場面定義と公開の配置だけを使う。

公開環境 E12 … R2 の公開環境に、次を足したもの（固定の地理的範囲・尺度は R2 のまま。prereg_v12.json の researcher_settings.new_in_v12）
  木の新植  … 種類は既存の木と同じ tree（外形の直径 1.0 m）。ID は ntree#k。既存の木（T…）の撤去・移動はできない。置き場（for_type=tree）は
              2 m の格子のうち、固定の範囲『中央』の外、除外する用途の外、既存の木から 4 m 以上、出入口から 3 m 以上、ベンチの置き場から 1.5 m 以上のもの
  机        … 種類 table（1.2 × 0.8 m の矩形）。ID は table#k。置き場（for_type=table）は、ベンチの置き場の正面 1.6 m。
              向かい合うベンチの置き場（for_type=bench、family=facing）は、その正面 3.2 m で向きを 180° 回したもの
  舗装      … 領域 R_pave（用途 paving、地表 paved）の形の切替。形は出入口・トイレの領域・固定の範囲『中央』・敷地の中心から作る。
              芝生と重なる配置は違反（paving_lawn_overlap）
測定量（評価器 evaluator12 が使う）
  planted_trees       … 範囲の中の新植の木の本数（既存の木は数えない）
  seats_near_planted  … 新植の木の中心から 3.5 m 以内にある利用可能なベンチの席数（既存の木の近くの席とは別）
  shade_proxy_seats   … 木（既存・新植）の樹冠の半径 3.0 m 以内の利用可能な席数（日陰の近接による代理。日時・太陽の向き・樹冠の大きさは見ない）
  table_count・social_spots・social_seats … 机の数、交流の場の数（机に向かう利用可能なベンチ 2 台以上・6 席以上）、交流の場の席数
  route_connect・route_center・route_center_paved・loop … 出入口の接続、中央を通る動線、舗装の面だけでの中央を通る動線、芝生の周回（別々）
"""
import copy
import math

import numpy as np

from ..consensus_w import scene_w as SW
from ..consensus_w2.geo import point_in_scope
from ..consensus_w9 import surface9 as SF9
from ..consensus_w11 import paths11 as PA11

OBJECTS12_VERSION = "pw-objects-v1"
SET = {"planting": {"slot_grid_m": 2.0, "margin_m": 1.0, "min_dist_existing_tree_m": 4.0, "min_dist_entry_m": 3.0, "min_dist_bench_slot_m": 1.5, "dedupe_m": 2.0, "max_new_trees": 3,
                    "near_planted_dist_m": 3.5, "canopy_radius_m": 3.0},
       "table": {"dims_m": (1.2, 0.8), "offset_m": 1.6, "facing_angle_deg": 35.0, "facing_dist_m": (1.2, 2.2), "spot_min_benches": 2, "spot_min_seats": 6, "max_tables": 3},
       "paving": {"strip_w_m": 3.0, "plaza_side_m": 14.0, "toilet_margin_m": 2.0},
       "route": {"width_m": 1.5, "center_core_r_m": 3.0}}
TYPES12 = {"table": {"dims_m": {"x": 1.2, "z": 0.8}, "shape": "rect"}}


def register_types():
    """机の種類を寸法表に足す（既存の種類の寸法は変えない）。"""
    for k, v in TYPES12.items():
        SW.CATALOG_TYPES.setdefault(k, copy.deepcopy(v))


def is_planted(oid):
    return str(oid).startswith("ntree#")


def forward(yaw_deg):
    r = math.radians(yaw_deg)
    return math.sin(r), math.cos(r)


# ------------------------------------------------------------------------------------ E12 の公開環境
def _scopes_center_rect(spec):
    xs, zs = [], []
    for r in spec["initial"]["regions"]:
        if "中央" in (r.get("labels") or []):
            for v in list((r.get("variants") or {}).values()) + [r["shape"]]:
                for x, z in SW.shape_poly(v):
                    xs.append(x)
                    zs.append(z)
    return min(xs), min(zs), max(xs), max(zs)


def _excluded_polys(spec):
    excl = set(spec["settings"].get("excluded_uses") or ())
    return [SW.shape_poly(r["shape"]) for r in spec["initial"]["regions"] if r["use"] in excl]


def _lawn_variant_polys(spec):
    out = []
    for r in spec["initial"]["regions"]:
        if r["use"] == "lawn":
            for v in (r.get("variants") or {}).values():
                if SW.shape_area(v) > 0:
                    out.append(SW.shape_poly(v))
    return out


def _poly_hits_obj(poly, o):
    p, c = SW.object_poly(o)
    if c:
        return SW._poly_intersects_circle(poly, *c)
    return SW._polys_intersect(poly, p)


def planting_slots(spec, settings=None):
    g = dict(SET["planting"], **(settings or {}))
    W, H = spec["site"]["width_m"], spec["site"]["depth_m"]
    x0, z0, x1, z1 = _scopes_center_rect(spec)
    trees = [o for o in spec["initial"]["objects"] if o["type"] == "tree"]
    ents = spec["site"].get("entries") or []
    bslots = [s for s in spec.get("slots") or [] if s.get("for_type", "bench") == "bench"]
    excl = _excluded_polys(spec)
    out, rej = [], {}
    k = 0
    step = g["slot_grid_m"]
    xs = np.arange(g["margin_m"], W - g["margin_m"] + 1e-9, step)
    zs = np.arange(g["margin_m"], H - g["margin_m"] + 1e-9, step)
    for z in zs:
        for x in xs:
            x, z = round(float(x), 3), round(float(z), 3)
            probe = {"id": "probe", "type": "tree", "x": x, "z": z}
            why = None
            if x0 <= x <= x1 and z0 <= z <= z1:
                why = "inside_fixed_center"
            elif any(_poly_hits_obj(p, probe) for p in excl):
                why = "excluded_use"
            elif min((math.hypot(x - t["x"], z - t["z"]) for t in trees), default=99) < g["min_dist_existing_tree_m"]:
                why = "near_existing_tree"
            elif min((math.hypot(x - e["x"], z - e["z"]) for e in ents), default=99) < g["min_dist_entry_m"]:
                why = "near_entry"
            elif min((math.hypot(x - s["x"], z - s["z"]) for s in bslots), default=99) < g["min_dist_bench_slot_m"]:
                why = "near_bench_slot"
            elif any(math.hypot(x - q["x"], z - q["z"]) < g["dedupe_m"] for q in out):
                why = "dedupe"
            if why:
                rej[why] = rej.get(why, 0) + 1
                continue
            k += 1
            out.append({"id": f"PT_{k:03d}", "x": x, "z": z, "yaw_deg": 0.0, "for_type": "tree", "family": "planting", "near_tree": False,
                        "ew": "西" if x < W / 2 else "東", "ns": "南" if z < H / 2 else "北"})
    return out, {"n": len(out), "rejected": rej, "settings": g}


def table_slots(spec, settings=None):
    """ベンチの置き場（既存の置き場）ごとに、正面の机の置き場と、向かい合うベンチの置き場を作る。"""
    g = dict(SET["table"], **(settings or {}))
    W, H = spec["site"]["width_m"], spec["site"]["depth_m"]
    excl = _excluded_polys(spec)
    lawns = _lawn_variant_polys(spec)
    trees = [o for o in spec["initial"]["objects"] if o["type"] == "tree"]
    tables, facing, rej = [], [], {}
    for s in [s for s in spec.get("slots") or [] if s.get("for_type", "bench") == "bench" and s.get("family") != "facing"]:
        fx, fz = forward(s.get("yaw_deg", 0.0))
        tx, tz = round(s["x"] + g["offset_m"] * fx, 3), round(s["z"] + g["offset_m"] * fz, 3)
        bx, bz = round(s["x"] + 2 * g["offset_m"] * fx, 3), round(s["z"] + 2 * g["offset_m"] * fz, 3)
        t = {"id": "probe_t", "type": "table", "x": tx, "z": tz, "yaw_deg": s.get("yaw_deg", 0.0)}
        b = {"id": "probe_b", "type": "bench", "x": bx, "z": bz, "yaw_deg": (s.get("yaw_deg", 0.0) + 180.0) % 360}
        why = None
        for o in (t, b):
            if not SW.inside_site(o, W, H):
                why = "outside_site"
            elif any(_poly_hits_obj(p, o) for p in excl):
                why = "excluded_use"
            elif any(_poly_hits_obj(p, o) for p in lawns):
                why = "on_lawn_variant"
            elif any(SW.shapes_overlap(o, tr) for tr in trees):
                why = "overlap_tree"
            if why:
                break
        if why:
            rej[why] = rej.get(why, 0) + 1
            continue
        tables.append({"id": f"TB_{s['id']}", "x": tx, "z": tz, "yaw_deg": s.get("yaw_deg", 0.0), "for_type": "table", "family": "table", "paired_bench_slot": s["id"], "near_tree": False})
        facing.append({"id": f"FB_{s['id']}", "x": bx, "z": bz, "yaw_deg": round((s.get("yaw_deg", 0.0) + 180.0) % 360, 3), "for_type": "bench", "family": "facing", "paired_bench_slot": s["id"],
                       "near_tree": min((math.hypot(bx - tr["x"], bz - tr["z"]) for tr in trees), default=99) <= spec["settings"]["rest_tree_dist_m"]})
    return tables, facing, {"n_tables": len(tables), "n_facing": len(facing), "rejected": rej, "settings": g}


def paving_variants(spec, settings=None):
    g = dict(SET["paving"], **(settings or {}))
    W, H = spec["site"]["width_m"], spec["site"]["depth_m"]
    ents = {e["side"]: e for e in spec["site"].get("entries") or []}
    w = g["strip_w_m"] / 2.0
    cx, cz = W / 2.0, H / 2.0
    hs = g["plaza_side_m"] / 2.0
    v = {"none": {"type": "rect", "x0": cx, "z0": cz, "x1": cx, "z1": cz}}
    if "SW" in ents and "S" in ents:
        a, b = ents["SW"], ents["S"]
        v["south_path"] = {"type": "rect", "x0": round(min(a["x"], b["x"]) - w, 3), "z0": 0.0, "x1": round(max(a["x"], b["x"]) + w, 3), "z1": round(2 * w, 3)}
    toilet = next((r for r in spec["initial"]["regions"] if r["use"] == "facility"), None)
    if toilet:
        p = SW.shape_poly(toilet["shape"])
        m = g["toilet_margin_m"]
        v["toilet_surround"] = {"type": "rect", "x0": round(max(0, min(x for x, _ in p) - m), 3), "z0": round(max(0, min(z for _, z in p) - m), 3),
                                "x1": round(min(W, max(x for x, _ in p) + m), 3), "z1": round(min(H, max(z for _, z in p) + m), 3)}
    v["center_plaza"] = {"type": "rect", "x0": round(cx - hs, 3), "z0": round(cz - hs, 3), "x1": round(cx + hs, 3), "z1": round(cz + hs, 3)}
    if "S" in ents and "N" in ents:
        xm = (ents["S"]["x"] + ents["N"]["x"]) / 2.0
        v["center_ns"] = {"type": "rect", "x0": round(xm - w, 3), "z0": 0.0, "x1": round(xm + w, 3), "z1": H}
    if "W" in ents and "E" in ents:
        a, b = ents["W"], ents["E"]
        v["center_ew"] = {"type": "polygon", "pts": [[0.0, round(a["z"] - w, 3)], [W, round(b["z"] - w, 3)], [W, round(b["z"] + w, 3)], [0.0, round(a["z"] + w, 3)]]}
    return v


def build_e12(spec):
    """R2 の公開の場面定義から E12 を作る（写しを返す。元の spec は変えない）。"""
    register_types()
    s = copy.deepcopy(spec)
    s["scene_id"] = spec["scene_id"] + "+e12"
    s["slots"] = [dict(x, for_type=x.get("for_type", "bench")) for x in s.get("slots") or []]
    pts, pmeta = planting_slots(s)
    tbs, fcs, tmeta = table_slots(s)
    s["slots"] += pts + tbs + fcs
    n_trees = sum(1 for o in s["initial"]["objects"] if o["type"] == "tree")
    s["edit_permission"] = copy.deepcopy(s["edit_permission"])
    s["edit_permission"]["types"]["tree"] = {"add": True, "remove": False, "move": False, "min_count": 0, "max_count": n_trees + SET["planting"]["max_new_trees"],
                                             "note": "新植だけ（置き場 for_type=tree）。既存の木の撤去・移動はできない"}
    s["edit_permission"]["types"]["table"] = {"add": True, "remove": True, "move": False, "min_count": 0, "max_count": SET["table"]["max_tables"]}
    s["edit_permission"]["permission_version"] = "pw-edit-permission-e12-v1"
    s["settings"] = copy.deepcopy(s["settings"])
    s["settings"]["seat_capacity"] = dict(s["settings"]["seat_capacity"], table=0)
    s["initial"]["regions"].append({"id": "R_pave", "use": "paving", "surface": "paved", "labels": ["舗装（編集できる領域）"], "variant": "none",
                                    "shape": None, "variants": paving_variants(s)})
    s["initial"]["regions"][-1]["shape"] = copy.deepcopy(s["initial"]["regions"][-1]["variants"]["none"])
    meta = {"version": OBJECTS12_VERSION, "planting": pmeta, "table": tmeta, "paving_variants": sorted(s["initial"]["regions"][-1]["variants"]), "n_slots": {"bench_existing": len(spec.get("slots") or []), "tree": len(pts), "table": len(tbs), "bench_facing": len(fcs)}}
    return s, meta


# ------------------------------------------------------------------------------------ 幾何の違反（E12 で足すもの）
def violations12(scene, state):
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    v = list(scene.geometry_violations(st))
    lawn = [r for r in st.regions.values() if r["use"] == "lawn" and r.get("shape") and SW.shape_area(r["shape"]) > 0]
    pave = [r for r in st.regions.values() if r.get("surface") == "paved" and r.get("shape") and SW.shape_area(r["shape"]) > 0]
    if lawn and pave:
        g = scene.grid
        lm = np.zeros(g.X.shape, dtype=bool)
        for r in lawn:
            lm |= g.poly_mask(SW.shape_poly(r["shape"]))
        for r in pave:
            ov = float((g.poly_mask(SW.shape_poly(r["shape"])) & lm).sum()) * g.cell_area
            if ov > 0:
                v.append({"kind": "paving_lawn_overlap", "id": r["id"], "area_m2": round(ov, 2)})
    return v


# ------------------------------------------------------------------------------------ 測定量
def _in_scope(scene, sc, x, z):
    if sc is None or sc.get("kind") in (None, "site"):
        return True
    if sc.get("kind") != "geographic":
        return None
    return point_in_scope(sc, x, z, scene.W, scene.H) is True


def object_measures(scene, state, scopes=None, sc=None, checks=None):
    """範囲 sc（geographic・site）での新しい種類の測定量。範囲が評価できなければ None。"""
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    if sc is not None and sc.get("kind") not in (None, "site", "geographic"):
        return None
    if sc is not None and sc.get("kind") == "geographic" and scopes is not None:
        sc = scopes.get(sc["label"], sc)
    chk = checks if checks is not None else scene.object_checks(st)
    cap = scene.st["seat_capacity"]
    trees = [o for o in st.objects.values() if o["type"] == "tree"]
    planted = [o for o in trees if is_planted(o["id"])]
    benches = [o for o in st.objects.values() if o["type"] == "bench" and (chk.get(o["id"]) or {}).get("available")]
    g = SET["planting"]
    out = {"planted_trees": sum(1 for o in planted if _in_scope(scene, sc, o["x"], o["z"])),
           "seats_near_planted": sum(cap["bench"] for b in benches if _in_scope(scene, sc, b["x"], b["z"]) and any(math.hypot(b["x"] - t["x"], b["z"] - t["z"]) <= g["near_planted_dist_m"] for t in planted)),
           "shade_proxy_seats": sum(cap["bench"] for b in benches if _in_scope(scene, sc, b["x"], b["z"]) and any(math.hypot(b["x"] - t["x"], b["z"] - t["z"]) <= g["canopy_radius_m"] for t in trees))}
    tg = SET["table"]
    spots, seats_at, ntab = [], 0, 0
    for t in [o for o in st.objects.values() if o["type"] == "table"]:
        if not _in_scope(scene, sc, t["x"], t["z"]):
            continue
        ntab += 1
        facing = []
        for b in benches:
            fx, fz = forward(b.get("yaw_deg", 0.0))
            dx, dz = t["x"] - b["x"], t["z"] - b["z"]
            d = math.hypot(dx, dz)
            if not (tg["facing_dist_m"][0] - 1e-9 <= d <= tg["facing_dist_m"][1] + 1e-9):
                continue
            ang = math.degrees(math.acos(max(-1.0, min(1.0, (fx * dx + fz * dz) / d))))
            if ang <= tg["facing_angle_deg"] + 1e-9:
                facing.append(b["id"])
        seats = cap["bench"] * len(facing)
        if len(facing) >= tg["spot_min_benches"] and seats >= tg["spot_min_seats"]:
            spots.append({"table": t["id"], "benches": sorted(facing), "seats": seats})
            seats_at += seats
    out.update(table_count=ntab, social_spots=len(spots), social_seats=seats_at, _spots=spots)
    return out


def _core_mask(scene, r=None):
    rr = SET["route"]["center_core_r_m"] if r is None else r
    return scene.grid.disk_mask(scene.W / 2.0, scene.H / 2.0, rr)


def routes(scene, state, width_m=None, surface_model=None):
    """出入口の接続・中央を通る動線・舗装の面だけで中央を通る動線・周回を別々に返す。"""
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    w = SET["route"]["width_m"] if width_m is None else width_m
    g = scene.grid
    con = PA11.connect(scene, st, w)
    m = PA11.walk_mask(scene, st, w)
    lab, n = PA11.components(m)
    core = _core_mask(scene)
    core_comps = set(int(c) for c in np.unique(lab[core & (lab > 0)]))
    ent_comp = con["entries"]
    through = sorted({a for a, c in ent_comp.items() if c is not None and c in core_comps})
    out = {"width_m": w, "connect": {k: con[k] for k in ("n_connected", "n_pairs", "all_connected", "n_components", "entries_unreachable")},
           "route_center": len(through) >= 2, "entries_reaching_center": through}
    if surface_model is not None:
        smap = surface_model.surface_map(st)
        paved = smap == SF9.CODE["paved"]
        free = (scene.placeable_mask(st) | SW.Scene.use_mask(scene, st, ("path",))) & ~scene.obstacle_mask(st, 0.0) & paved
        pm = SW.opening_square(free, w, g.c)
        plab, _ = PA11.components(pm)
        pcore = set(int(c) for c in np.unique(plab[core & (plab > 0)]))
        reach = []
        for e in scene.spec["site"].get("entries") or []:
            d = np.hypot(g.X - e["x"], g.Z - e["z"])
            near = (d <= PA11.SETTINGS["entry_reach_m"] + 1e-9) & (plab > 0)
            if near.any() and set(int(c) for c in np.unique(plab[near])) & pcore:
                reach.append(e["name"])
        out.update(route_center_paved=len(reach) >= 2, entries_reaching_center_paved=sorted(reach), paved_walk_m2=round(float(pm.sum()) * g.cell_area, 2))
    lp = PA11.loop(scene, st, w)
    out["loop_clear"] = None if lp is None else bool(lp["clear"])
    return out
