"""測定量と項目表（pw-measures-v13、開発版・未採用）。公開の場面定義と公開の配置だけを使う。重み・解釈は扱わない（後半）。

  routes13        … 中央への到達（reach）と通過（through）を、通常の面と舗装の面で別々に判定する。v12 の判定（別々の連結成分の出入口を合算）も比較用に返す
  tree_measures   … 木の由来別（既存その場・移植・新植）の本数と、近くの席（項目ごとに同じベンチを一度だけ数える）。項目の間の重なりも返す
  roof_measures   … 屋根の数・被覆の面積（和集合）・被覆された利用可能席・机・交流の場（対象 ID つき）
  stage_measures  … ステージの数、正面から中央の利用空間につながるか、中央の利用空間の面積
  setup_measures  … 範囲の中に所定の寸法の矩形が収まるか（数は、南西から詰めた時の下限）と、同じ面の単純な空き面積
  ITEMS13         … 後半が使う項目の表（ID・ラベル・単位・尺度・適用範囲・定義・限界）
  Evaluator13     … 項目の値と満足度（既存の項目は包む前の評価器に渡す）。環境の鍵が違う候補は拒否する
"""
import math

import numpy as np

from ..consensus_w import scene_w as SW
from ..consensus_w2 import geo as G
from ..consensus_w9 import surface9 as SF9
from ..consensus_w11 import paths11 as PA11
from ..consensus_w12 import objects12 as O12
from . import MEASURES13_VERSION
from . import registry13 as R13


def _settings(scene):
    return ((scene.spec.get("rules13") or {}).get("settings")) or R13.SET13


def _st(state):
    return state if isinstance(state, SW.State) else SW.State.from_json(state)


# ------------------------------------------------------------------------------------ 連結成分（行ごとの区間を union-find でつなぐ。PA11.components と同じ分割を返す。番号の振り方は違ってよい）
def label_components(mask):
    nz, nx = mask.shape
    lab = np.zeros(mask.shape, dtype=np.int32)
    if not mask.any():
        return lab, 0
    pad = np.zeros((nz, nx + 2), dtype=np.int8)
    pad[:, 1:-1] = mask
    d = np.diff(pad, axis=1)
    rs, cs = np.nonzero(d == 1)
    _, ce = np.nonzero(d == -1)
    rows, starts, ends = rs.tolist(), cs.tolist(), ce.tolist()
    n = len(rows)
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
            if starts[i] < ends[j] and starts[j] < ends[i]:
                ra, rb = find(i), find(j)
                if ra != rb:
                    parent[max(ra, rb)] = min(ra, rb)
            if ends[i] <= ends[j]:
                i += 1
            else:
                j += 1
    ids = {}
    for i in range(n):
        r = find(i)
        k = ids.setdefault(r, len(ids) + 1)
        lab[rows[i], starts[i]:ends[i]] = k
    return lab, len(ids)


# ------------------------------------------------------------------------------------ 中央への到達と通過
def _entry_comp(lab, X, Z, entries, reach):
    out = {}
    for e in entries:
        d = np.hypot(X - e["x"], Z - e["z"])
        near = (d <= reach + 1e-9) & (lab > 0)
        if not near.any():
            out[e["name"]] = None
            continue
        jj, ii = np.nonzero(near)
        k = int(np.argmin(d[jj, ii]))
        out[e["name"]] = int(lab[jj[k], ii[k]])
    return out


def center_route_grid(walk, X, Z, entries, center, core_r, reach, min_angle_deg):
    """格子の上の判定（場面によらない部分）。walk＝幅の条件を通した後の通れるセル。戻り値: reach・through と内訳、v12 の判定。"""
    cx, cz = center
    core = (X - cx) ** 2 + (Z - cz) ** 2 <= core_r * core_r
    lab, n = label_components(walk)
    ecomp = _entry_comp(lab, X, Z, entries, reach)
    core_comps = sorted(int(c) for c in np.unique(lab[core & (lab > 0)]))
    by_comp = {}
    for name, c in ecomp.items():
        if c is not None and c in core_comps:
            by_comp.setdefault(c, []).append(name)
    reach_sets = [sorted(v) for v in by_comp.values() if len(v) >= 2]
    v12_through = sorted(a for a, c in ecomp.items() if c is not None and c in core_comps)             # v12: 中央に接する成分のどれかに入る出入口を合算する
    out = {"reach": bool(reach_sets), "reach_entries": sorted(reach_sets, key=lambda v: (-len(v), v))[0] if reach_sets else [], "n_components": int(n), "n_core_components": len(core_comps),
           "entries_reaching_core": {str(c): sorted(v) for c, v in sorted(by_comp.items())}, "v12_route_center": len(v12_through) >= 2, "v12_entries": v12_through,
           "through": False, "through_kind": None, "through_pairs": []}
    if not out["reach"]:
        return out
    ex = walk & ~core
    lab2, _ = label_components(ex)
    ecomp2 = _entry_comp(lab2, X, Z, entries, reach)
    inner = walk & core
    nb = np.zeros_like(inner)                         # 中央の円のセルに 4 近傍で接するセル
    nb[1:, :] |= inner[:-1, :]
    nb[:-1, :] |= inner[1:, :]
    nb[:, 1:] |= inner[:, :-1]
    nb[:, :-1] |= inner[:, 1:]
    gates = nb & ex
    gj, gi = np.nonzero(gates)
    gcomp = lab2[gj, gi]
    gang = np.degrees(np.arctan2(Z[gj, gi] - cz, X[gj, gi] - cx)) % 360.0
    comp_gates = {}
    for c, a in zip(gcomp.tolist(), gang.tolist()):
        comp_gates.setdefault(int(c), []).append(a)
    pairs = []
    for names in reach_sets:                          # 同じ成分で中央とつながる出入口の組だけを見る
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                ca, cb = ecomp2.get(a), ecomp2.get(b)
                if ca is None or cb is None or ca not in comp_gates or cb not in comp_gates:
                    continue
                if ca != cb:
                    pairs.append({"a": a, "b": b, "kind": "cut"})          # 円を除くと別々の成分: 円を通る以外に道がない
                else:
                    ang = sorted(comp_gates[ca])
                    gaps = [(ang[(k + 1) % len(ang)] - ang[k]) % 360.0 for k in range(len(ang))] if len(ang) > 1 else [360.0]
                    span = 360.0 - max(gaps)                                # 入口のセルが収まる最小の弧の角度
                    if span >= min_angle_deg - 1e-9:
                        pairs.append({"a": a, "b": b, "kind": "across", "gate_span_deg": round(span, 1)})
    if pairs:
        out.update(through=True, through_kind="cut" if any(p["kind"] == "cut" for p in pairs) else "across", through_pairs=pairs)
    out["gate_span_deg"] = {str(c): (round(360.0 - max([(sorted(a)[(k + 1) % len(a)] - sorted(a)[k]) % 360.0 for k in range(len(a))]), 1) if len(a) > 1 else 0.0) for c, a in sorted(comp_gates.items())}
    return out


def routes13(scene, state, width_m=None, surface_model=None):
    """出入口の接続・中央への到達と通過（通常の面／舗装の面）・周回を別々に返す。"""
    st = _st(state)
    g = _settings(scene)["route"]
    w = g["width_m"] if width_m is None else float(width_m)
    grid = scene.grid
    ents = scene.spec["site"].get("entries") or []
    center = (scene.W / 2.0, scene.H / 2.0)
    con = PA11.connect(scene, st, w)
    walk = PA11.walk_mask(scene, st, w)
    nrm = center_route_grid(walk, grid.X, grid.Z, ents, center, g["center_core_r_m"], g["entry_reach_m"], g["through_min_angle_deg"])
    out = {"version": MEASURES13_VERSION, "width_m": w, "connect": {k: con[k] for k in ("n_connected", "n_pairs", "all_connected", "n_components", "entries_unreachable")}, "normal": nrm,
           "route_center_reach": nrm["reach"], "route_center_through": nrm["through"]}
    if surface_model is not None:
        paved = surface_model.surface_map(st) == SF9.CODE["paved"]
        free = (scene.placeable_mask(st) | SW.Scene.use_mask(scene, st, ("path",))) & ~scene.obstacle_mask(st, 0.0) & paved
        pm = SW.opening_square(free, w, grid.c)
        pv = center_route_grid(pm, grid.X, grid.Z, ents, center, g["center_core_r_m"], g["entry_reach_m"], g["through_min_angle_deg"])
        pv["paved_walk_m2"] = round(float(pm.sum()) * grid.cell_area, 2)
        out.update(paved=pv, route_center_reach_paved=pv["reach"], route_center_through_paved=pv["through"])
    lp = PA11.loop(scene, st, w)
    out["loop_clear"] = None if lp is None else bool(lp["clear"])
    return out


# ------------------------------------------------------------------------------------ 範囲
def _scope_ok(sc):
    return sc is None or sc.get("kind") in (None, "site", "geographic")


def _in_scope(scene, sc, x, z):
    if sc is None or sc.get("kind") in (None, "site"):
        return True
    return G.point_in_scope(sc, x, z, scene.W, scene.H) is True


def _resolve(scopes, sc):
    if sc is not None and sc.get("kind") == "geographic" and scopes is not None:
        return scopes.get(sc["label"], sc)
    return sc


# ------------------------------------------------------------------------------------ 木
def tree_measures(scene, state, scopes=None, sc=None, checks=None):
    if not _scope_ok(sc):
        return None
    st = _st(state)
    sc = _resolve(scopes, sc)
    g = _settings(scene)["tree"]
    init = R13.initial_index(scene.spec)
    chk = checks if checks is not None else scene.object_checks(st)
    cap = scene.st["seat_capacity"]["bench"]
    cls = {"existing_in_place": [], "transplanted": [], "planted": []}
    for o in st.objects.values():
        if o["type"] == "tree":
            cls[R13.provenance(scene.spec, o, init)["class"]].append(o)
    init_trees = [o for o in scene.spec["initial"]["objects"] if o["type"] == "tree"]
    present = {o["id"] for o in st.objects.values() if o["type"] == "tree"}
    removed = [o for o in init_trees if o["id"] not in present]
    benches = [o for o in st.objects.values() if o["type"] == "bench" and (chk.get(o["id"]) or {}).get("available") and _in_scope(scene, sc, o["x"], o["z"])]

    def near(trees, d=None):
        d = g["near_dist_m"] if d is None else d
        return sorted(b["id"] for b in benches if any(math.hypot(b["x"] - t["x"], b["z"] - t["z"]) <= d for t in trees))
    n_ex, n_tr, n_pl = near(cls["existing_in_place"]), near(cls["transplanted"]), near(cls["planted"])
    n_init = sorted(set(n_ex) | set(n_tr))
    n_any = sorted(set(n_init) | set(n_pl))
    shade = near(cls["existing_in_place"] + cls["transplanted"] + cls["planted"], O12.SET["planting"]["canopy_radius_m"])
    rest_all = sorted(b["id"] for b in benches if (chk.get(b["id"]) or {}).get("near_tree"))
    return {"planted_trees": sum(1 for o in cls["planted"] if _in_scope(scene, sc, o["x"], o["z"])), "trees_transplanted": sum(1 for o in cls["transplanted"] if _in_scope(scene, sc, o["x"], o["z"])),
            "trees_preserved": sum(1 for o in cls["existing_in_place"] if _in_scope(scene, sc, o["x"], o["z"])), "trees_removed": sum(1 for o in removed if _in_scope(scene, sc, o["x"], o["z"])),
            "seats_near_existing_in_place": cap * len(n_ex), "seats_near_transplanted": cap * len(n_tr), "seats_near_existing": cap * len(n_init), "seats_near_planted": cap * len(n_pl), "seats_near_any_tree": cap * len(n_any),
            "shade_proxy_seats": cap * len(shade), "rest_seats_in_scope": cap * len(rest_all),
            "_benches": {"near_existing_in_place": n_ex, "near_transplanted": n_tr, "near_planted": n_pl, "near_any": n_any, "near_both_existing_and_planted": sorted(set(n_init) & set(n_pl))},
            "_overlap": {"seats_in_both_existing_and_planted": cap * len(set(n_init) & set(n_pl)), "seats_in_rest_seats_and_near_planted": cap * len(set(rest_all) & set(n_pl)),
                         "note": "一つの項目の中では同じベンチを一度だけ数える。項目の間（例: rest_seats と seats_near_planted）では、同じベンチが両方に入り得る"},
            "_trees": {"transplanted": sorted(o["id"] for o in cls["transplanted"]), "planted": sorted(o["id"] for o in cls["planted"]), "removed": sorted(o["id"] for o in removed)}}


def tree_status(scene, state, tree_id):
    """保存の希望の判定に使う、個体の状態: in_place／transplanted／removed／not_initial。"""
    st = _st(state)
    init = R13.initial_index(scene.spec)
    if tree_id not in init or init[tree_id]["type"] != "tree":
        return "not_initial"
    o = st.objects.get(tree_id)
    if o is None:
        return "removed"
    return "in_place" if R13.provenance(scene.spec, o, init)["in_place"] else "transplanted"


# ------------------------------------------------------------------------------------ 机と交流の場（v12 と同じ定義。対象 ID つき）
def social_spots(scene, state, checks=None):
    st = _st(state)
    chk = checks if checks is not None else scene.object_checks(st)
    tg = O12.SET["table"]
    cap = scene.st["seat_capacity"]["bench"]
    benches = [o for o in st.objects.values() if o["type"] == "bench" and (chk.get(o["id"]) or {}).get("available")]
    out = []
    for t in sorted((o for o in st.objects.values() if o["type"] == "table"), key=lambda o: o["id"]):
        facing = []
        for b in benches:
            fx, fz = O12.forward(b.get("yaw_deg", 0.0))
            dx, dz = t["x"] - b["x"], t["z"] - b["z"]
            d = math.hypot(dx, dz)
            if not (tg["facing_dist_m"][0] - 1e-9 <= d <= tg["facing_dist_m"][1] + 1e-9):
                continue
            ang = math.degrees(math.acos(max(-1.0, min(1.0, (fx * dx + fz * dz) / d))))
            if ang <= tg["facing_angle_deg"] + 1e-9:
                facing.append(b["id"])
        out.append({"table": t["id"], "x": t["x"], "z": t["z"], "benches": sorted(facing), "seats": cap * len(facing), "is_spot": len(facing) >= tg["spot_min_benches"] and cap * len(facing) >= tg["spot_min_seats"]})
    return out


# ------------------------------------------------------------------------------------ 屋根
def roof_measures(scene, state, scopes=None, sc=None, checks=None):
    if not _scope_ok(sc):
        return None
    st = _st(state)
    sc = _resolve(scopes, sc)
    chk = checks if checks is not None else scene.object_checks(st)
    cap = scene.st["seat_capacity"]["bench"]
    tg = O12.SET["table"]
    cov = scene.cover_map(st)
    roofs = [o for o in st.objects.values() if o["type"] == "roof" and _in_scope(scene, sc, o["x"], o["z"])]
    cm = scene.cover_mask(st)
    if sc is not None and sc.get("kind") == "geographic":
        cm = cm & G.scope_mask(scene, sc)
    seats = sorted(k for k, r in cov.items() if r and st.objects[k]["type"] == "bench" and (chk.get(k) or {}).get("available") and _in_scope(scene, sc, st.objects[k]["x"], st.objects[k]["z"]))
    blocked = sorted(k for k, r in cov.items() if r and st.objects[k]["type"] == "bench" and not (chk.get(k) or {}).get("available"))
    tables = sorted(k for k, r in cov.items() if r and st.objects[k]["type"] == "table" and _in_scope(scene, sc, st.objects[k]["x"], st.objects[k]["z"]))
    spots = []
    for s in social_spots(scene, st, chk):
        if not _in_scope(scene, sc, s["x"], s["z"]):
            continue
        cb = [b for b in s["benches"] if cov.get(b)]
        s = dict(s, table_covered_by=cov.get(s["table"]), benches_covered=cb, covered_seats=cap * len(cb),
                 is_covered_spot=bool(s["is_spot"] and cov.get(s["table"]) and len(cb) >= tg["spot_min_benches"] and cap * len(cb) >= tg["spot_min_seats"]))
        spots.append(s)
    return {"roof_count": len(roofs), "roof_cover_m2": round(float(cm.sum()) * scene.grid.cell_area, 2), "covered_seats": cap * len(seats), "covered_tables": len(tables),
            "table_count": sum(1 for s in spots), "social_spots": sum(1 for s in spots if s["is_spot"]), "social_seats": sum(s["seats"] for s in spots if s["is_spot"]),
            "covered_social_spots": sum(1 for s in spots if s["is_covered_spot"]), "covered_social_seats": sum(s["covered_seats"] for s in spots if s["is_covered_spot"]),
            "_covered": {"benches": {k: cov[k] for k in seats}, "benches_covered_but_unavailable": blocked, "tables": {k: cov[k] for k in tables}}, "_spots": spots}


# ------------------------------------------------------------------------------------ ステージと中央の利用空間
def central_use_space(scene, state, min_width_m=None):
    """イベントに使える面に幅の条件を通した後の、敷地の中心のセルを含む連結成分（マスクと面積）。中心のセルが使えなければ空。E11.center_space と同じ面積を返す。"""
    st = _st(state)
    g = scene.grid
    w = scene.st["event_min_width_m"] if min_width_m is None else float(min_width_m)
    usable = scene.use_mask(st, tuple(scene.st["event_uses"])) & ~scene.use_mask(st, ("path", "planting")) & ~scene.obstacle_mask(st, scene.st["obstacle_clearance_m"])
    opened = SW.opening_square(usable, w, g.c)
    j, i = int(np.argmin(np.abs(g.Z[:, 0] - scene.H / 2))), int(np.argmin(np.abs(g.X[0, :] - scene.W / 2)))
    if not opened[j, i]:
        return {"area_m2": 0.0, "center_usable": False, "min_width_m": w, "reason": "敷地の中心のセルが、幅の条件を通した利用可能な面にない", "_mask": np.zeros_like(opened)}
    lab, _ = label_components(opened)
    m = lab == lab[j, i]
    return {"area_m2": round(float(m.sum()) * g.cell_area, 4), "center_usable": True, "min_width_m": w, "_mask": m}


def stage_front_poly(o, clearance, depth):
    """ステージの正面の帯（幅＝ステージの幅。障害物の余白 clearance の外側から奥行き depth）。"""
    d = R13.TYPES13["stage"]["dims_m"]
    z0 = d["z"] / 2.0 + clearance
    pts = [(-d["x"] / 2.0, z0), (d["x"] / 2.0, z0), (d["x"] / 2.0, z0 + depth), (-d["x"] / 2.0, z0 + depth)]
    from ..spatial import geom
    return [geom.local_to_world(float(o["x"]), float(o["z"]), float(o.get("yaw_deg", 0.0)), lx, lz) for lx, lz in pts]


def stage_measures(scene, state, scopes=None, sc=None):
    if not _scope_ok(sc):
        return None
    st = _st(state)
    sc = _resolve(scopes, sc)
    g = _settings(scene)["stage"]
    cu = central_use_space(scene, st)
    stages = []
    cx, cz = scene.W / 2.0, scene.H / 2.0
    for o in sorted((o for o in st.objects.values() if o["type"] == "stage"), key=lambda o: o["id"]):
        fm = scene.grid.poly_mask(stage_front_poly(o, scene.st["obstacle_clearance_m"], g["front_depth_m"]))
        n = int(fm.sum())
        ratio = float((fm & cu["_mask"]).sum()) / n if n else 0.0
        fx, fz = O12.forward(o.get("yaw_deg", 0.0))
        dx, dz = cx - o["x"], cz - o["z"]
        dd = math.hypot(dx, dz)
        stages.append({"id": o["id"], "x": o["x"], "z": o["z"], "yaw_deg": o.get("yaw_deg", 0.0), "in_scope": _in_scope(scene, sc, o["x"], o["z"]), "front_ratio": round(ratio, 4), "linked": ratio >= g["link_min_ratio"] - 1e-9,
                       "front_to_center_deg": round(math.degrees(math.acos(max(-1.0, min(1.0, (fx * dx + fz * dz) / dd)))), 1) if dd > 0 else None})
    ins = [s for s in stages if s["in_scope"]]
    return {"stage_count": len(ins), "stage_center_link": sum(1 for s in ins if s["linked"]), "stage_front_ratio": max((s["front_ratio"] for s in ins), default=0.0), "central_use_m2": cu["area_m2"], "center_usable": cu["center_usable"],
            "_stages": stages}


# ------------------------------------------------------------------------------------ 設置可能空間
def setup_measures(scene, state, scopes=None, sc=None, unit_m=None, ground=None):
    """範囲の中に、所定の寸法の矩形（軸に平行。縦横の入替えも可）が収まるか。数は、南西から順に重ならないように詰めた時の数（最大数の下限）。"""
    if not _scope_ok(sc):
        return None
    st = _st(state)
    sc = _resolve(scopes, sc)
    gs = _settings(scene)["setup"]
    a, b = gs["unit_m"] if unit_m is None else unit_m
    ground = gs["ground"] if ground is None else ground
    g = scene.grid
    free = scene.use_mask(st, tuple(scene.st["event_uses"])) & ~scene.use_mask(st, ("path", "planting")) & ~scene.obstacle_mask(st, scene.st["obstacle_clearance_m"])
    if ground == "not_lawn":
        free = free & ~SW.Scene.use_mask(scene, st, ("lawn",))
    if sc is not None and sc.get("kind") == "geographic":
        free = free & G.scope_mask(scene, sc)
    ka, kb = max(int(round(a / g.c)), 1), max(int(round(b / g.c)), 1)
    occ = np.zeros_like(free)
    placed = []
    shapes = [(ka, kb)] if ka == kb else [(ka, kb), (kb, ka)]
    nz, nx = free.shape
    for j in range(nz):
        for i in range(nx):
            if not free[j, i] or occ[j, i]:
                continue
            for dj, di in [(kb_, ka_) for ka_, kb_ in shapes]:               # dj＝南北のセル数、di＝東西のセル数
                if j + dj <= nz and i + di <= nx and free[j:j + dj, i:i + di].all() and not occ[j:j + dj, i:i + di].any():
                    occ[j:j + dj, i:i + di] = True
                    placed.append({"x0": round(i * g.c, 3), "z0": round(j * g.c, 3), "x1": round((i + di) * g.c, 3), "z1": round((j + dj) * g.c, 3)})
                    break
    return {"setup_units": len(placed), "setup_fit": bool(placed), "setup_free_m2": round(float(free.sum()) * g.cell_area, 2), "unit_m": [a, b], "ground": ground, "_placed": placed}


# ------------------------------------------------------------------------------------ 項目表（後半への引継ぎ）
def _it(label, unit, hi, kind, source, scopes, definition, limits=None):
    return {"label": label, "unit": unit, "lo": 0.0, "hi": hi, "kind": kind, "source": source, "scopes": scopes, "definition": definition, "limits": limits}


SC_ALL = ("site", "geographic")
ITEMS13 = {
    # 木（由来別）
    "planted_trees": _it("新しく植えた木の本数", "本", 3.0, "count", "tree", SC_ALL, "由来が added の木の本数（範囲は木の中心）", "高木の種類・樹冠・木陰の実現は測らない"),
    "trees_preserved": _it("その場に残る既存木の本数", "本", "initial_tree_count", "count", "tree", SC_ALL, "初期配置の木のうち、位置が変わらず残っているもの", "個体を指す保存の希望は tree_status(ID) で判定する"),
    "seats_near_existing": _it("既存木（移植したものを含む）の近くの席", "席", 30.0, "count", "tree", SC_ALL, "利用可能なベンチのうち、初期配置にあった木の中心から 3.5 m 以内のものの席数"),
    "seats_near_planted": _it("新しく植えた木の近くの席", "席", 30.0, "count", "tree", SC_ALL, "利用可能なベンチのうち、新植の木の中心から 3.5 m 以内のものの席数"),
    "seats_near_any_tree": _it("いずれかの木の近くの席", "席", 30.0, "count", "tree", SC_ALL, "上の二つの和集合（同じベンチは一度）"),
    "shade_proxy_seats": _it("樹冠の近くの席（日陰の代理）", "席", 30.0, "count", "tree", SC_ALL, "木の中心から 3.0 m 以内の利用可能な席", "日時・太陽の向き・樹冠の大きさは見ない"),
    # 机と交流の場
    "table_count": _it("机の数", "台", 3.0, "count", "roof", SC_ALL, "机の数（範囲は机の中心）"),
    "social_spots": _it("机とベンチによる交流の場の数", "か所", 3.0, "count", "roof", SC_ALL, "机に向かう利用可能なベンチ 2 台以上・6 席以上"),
    "social_seats": _it("交流の場の席", "席", 30.0, "count", "roof", SC_ALL, "交流の場の席数"),
    # 屋根
    "roof_count": _it("仮設屋根の数", "基", 2.0, "count", "roof", SC_ALL, "屋根の数（範囲は屋根の中心）"),
    "roof_cover_m2": _it("屋根の被覆の面積", "m2", 50.0, "area", "roof", SC_ALL, "被覆の和集合の面積（格子）", "記録用。重複被覆は規則で禁じている"),
    "covered_seats": _it("屋根の下の席", "席", 30.0, "count", "roof", SC_ALL, "外形の四隅と中心が一つの屋根の被覆の中にある、利用可能なベンチの席（ベンチごとに一度）", "日射・雨の吹き込みは見ない"),
    "covered_tables": _it("屋根の下の机", "台", 3.0, "count", "roof", SC_ALL, "外形の四隅と中心が一つの屋根の被覆の中にある机"),
    "covered_social_spots": _it("屋根の下の交流の場", "か所", 3.0, "count", "roof", SC_ALL, "机と、その机に向かう利用可能なベンチ 2 台以上・6 席以上が被覆されている交流の場", "発話がなければ項目にしない（特別な加点はない）"),
    "covered_social_seats": _it("屋根の下の交流の場の席", "席", 30.0, "count", "roof", SC_ALL, "上の交流の場の、被覆された席"),
    # ステージ
    "stage_count": _it("ステージの数", "基", 1.0, "count", "stage", SC_ALL, "ステージの数（範囲はステージの中心）"),
    "stage_center_link": _it("正面から中央の利用空間につながるステージ", "基", 1.0, "count", "stage", SC_ALL, "正面の帯（幅＝ステージの幅、余白の外側から奥行き 2 m）のセルの 0.8 以上が、中央の利用空間（中心のセルを含む、幅 6 m の開口を通したイベント面の連結成分）に入る", "運営・収容・音響・視線は見ない"),
    # 設置可能空間
    "setup_units": _it("テント等を置ける区画の数", "区画", 6.0, "count", "setup", SC_ALL, "芝生以外の使える面に、3 × 3 m の矩形を重ならないように詰めた時の数（下限）", "物体そのものの配置・搬入は見ない"),
    # 動線
    "route_connect_all": _it("出入口の全ての組の接続", "0/1", 1.0, "binary", "route", ("site",), "幅 1.5 m の通れる面で、出入口の全ての組が同じ連結成分"),
    "route_center_reach": _it("中央への到達", "0/1", 1.0, "binary", "route", ("site",), "相異なる出入口 2 つ以上と中央の円（半径 3 m）が、通れる面の一つの連結成分にある", "到達だけ。通り抜けられるかは route_center_through"),
    "route_center_through": _it("中央の通過", "0/1", 1.0, "binary", "route", ("site",), "中央の円を除くと出入口が別の成分に分かれる（cut）か、円への入口が 90° 以上離れて相異なる出入口につながる（across）", "円より大きい袋状の広場は通過と判定され得る"),
    "route_center_reach_paved": _it("舗装の面だけでの中央への到達", "0/1", 1.0, "binary", "route", ("site",), "同じ判定を舗装の面だけで行う"),
    "route_center_through_paved": _it("舗装の面だけでの中央の通過", "0/1", 1.0, "binary", "route", ("site",), "同じ判定を舗装の面だけで行う"),
    "loop_clear": _it("芝生の周回", "0/1", 1.0, "binary", "route", ("site",), "芝生の外側 4 m の帯を幅 1.5 m で一周できる（v11 と同じ。芝生がなければ判定しない）"),
}
V12_ITEM_ALIASES = {"route_center": "route_center_reach", "route_center_paved": "route_center_reach_paved"}      # v12 の項目名は、直した定義（到達）に対応させる
ROUTE_ITEMS = tuple(k for k, v in ITEMS13.items() if v["source"] == "route")


class StaleCandidate(ValueError):
    pass


class Evaluator13:
    """項目の値と満足度。既存の項目（座席・芝生・イベント面積・地表別など）は包む前の評価器にそのまま渡す。候補の env_key が今の環境の鍵と違えば拒否する。"""

    def __init__(self, base_ev, scene, surface_model=None, scopes=None, strict_env=True):
        self._ev = base_ev
        self.scene13 = scene
        self.surface_model = surface_model
        self.scopes = scopes if scopes is not None else (base_ev.rv.scopes if base_ev is not None else G.geo_scopes(scene))
        self.env_key = R13.env_key13(scene.spec)
        self.strict_env = strict_env
        n_init = sum(1 for o in scene.spec["initial"]["objects"] if o["type"] == "tree")
        self.norm13 = {k: {"lo": 0.0, "hi": float(n_init) if v["hi"] == "initial_tree_count" else float(v["hi"]), "rule": "fixed (researcher setting)"} for k, v in ITEMS13.items()}
        self._c = {}

    def __getattr__(self, name):
        return getattr(self._ev, name)

    def _key(self, cand):
        if self.strict_env and cand.get("env_key") != self.env_key:
            raise StaleCandidate(f"候補の env_key {cand.get('env_key')} が、今の環境の鍵 {self.env_key} と違う（古い候補・別の設定の候補）")
        return cand.get("identity_key") or cand.get("physical_key") or cand["cand_id"]

    def _memo(self, cand, name, lab, fn):
        k = (self._key(cand), name, lab)
        if k not in self._c:
            self._c[k] = fn(SW.State.from_json(cand["state"]))
        return self._c[k]

    def group(self, cand, source, scope=None):
        if not _scope_ok(scope):
            return None
        lab = None if scope is None or scope.get("kind") in (None, "site") else scope.get("label")
        sc = scope if lab is None else self.scopes.get(lab, scope)
        if source == "route":
            return self._memo(cand, "route", None, lambda st: routes13(self.scene13, st, surface_model=self.surface_model))
        fn = {"tree": tree_measures, "roof": roof_measures, "stage": stage_measures, "setup": setup_measures}[source]
        return self._memo(cand, source, lab, lambda st: fn(self.scene13, st, self.scopes, sc))

    def value(self, cand, item, scope=None):
        item = V12_ITEM_ALIASES.get(item, item)
        if item in ITEMS13:
            if scope is not None and scope.get("kind") == "geographic" and "geographic" not in ITEMS13[item]["scopes"]:
                return None                                   # 全域だけで定義した項目（動線）に地理的範囲を付けた時は、数えない
            m = self.group(cand, ITEMS13[item]["source"], scope)
            if m is None:
                return None
            if item == "route_connect_all":
                return float(bool(m["connect"]["all_connected"]))
            v = m.get(item)
            return None if v is None else float(v)
        if self._ev is None:
            raise KeyError(item)
        self._key(cand)
        return self._ev.value(cand, item, scope)

    def s_of(self, v, item):
        item = V12_ITEM_ALIASES.get(item, item)
        if item in ITEMS13:
            n = self.norm13[item]
            return 0.0 if n["hi"] <= n["lo"] else float(min(1.0, max(0.0, (v - n["lo"]) / (n["hi"] - n["lo"]))))
        return self._ev.s_of(v, item)
