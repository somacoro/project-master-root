"""再構成器（recon-opt-v1）: 関係JSONと公開条件だけから配置を求める。

設計の参考（一部再実装、公開実装は使っていない）:
- LayoutVLM (CVPR 2025): 空間関係ごとの微分可能な目的関数と、物理的制約（重なり）を同時に最適化する。
- Holodeck (CVPR 2024): 敷地外・衝突は満たさなければ置かない硬い制約、関係は満たすべき制約として扱う。
ここでは numpy だけで、関係の目的関数（measure_batch を共有）＋敷地・重なりの罰則を、
多数の初期値から数値勾配の Adam で最小化する。元配置・観測座標は受け取らない（初期値は乱数）。

level="metric": 関係の測定値への重み付き最小二乗（元配置の再現を狙う）。
level="coarse": 短文と同じ粗い区間を満たすかだけ（ヒンジ）。同じ関係を満たす別配置と、その自由度を調べる。
入力は既存の正規化処理へ渡す前にここで検証し、欠損・矛盾・漏洩を 0 や既定値で埋めない。
"""
import copy
import itertools
import json
import math

import numpy as np

from ..config import BACKEND_ROOT
from ..geometry import validate_scene
from ..scene import normalize_scene
from . import REL_VERSION, RECON_VERSION, geom
from .relations import _ids_of, evaluate_relations, measure_batch

PARAMS = {"starts": 48, "iters": 700, "lr_pos": 0.08, "lr_yaw": 4.0, "lr_final_frac": 0.03, "seed": 0,
          "fd_eps_pos": 1e-3, "fd_eps_yaw": 0.03, "geom_scale_m": 0.02, "clearance_m": 0.01,
          "ls_floor": {"m": 0.02, "deg": 0.5}, "hinge_scale": {"m": 0.10, "deg": 3.0}, "coarse_margin_frac": 0.15,
          "near_opt_delta": 1.0, "dof_pos_m": 0.5, "dof_yaw_deg": 15.0, "alt_min_sep_m": 0.5, "max_alternatives": 3}

POSITIONAL = {"distance", "direction", "direction_local", "aligned", "mirror_symmetric", "point_symmetric"}
LEAK_KEYS = {"x", "z", "yaw_deg", "position_m", "position", "pose", "coords"}


class ReconInputError(ValueError):
    pass


# ---------------------------------------------------------------- 入力の検証
def validate_relset(relset, spec):
    """戻り値: issues（severity: invalid / conflict / unresolved）。invalid があれば解かない。"""
    issues = []
    if relset.get("rel_version") != REL_VERSION:
        issues.append({"severity": "invalid", "code": "version_mismatch", "detail": relset.get("rel_version")})
    anchors = {a["id"]: a for a in spec["fixed_anchors"]}
    objs = {}
    for o in relset.get("objects", []):
        leak = sorted(LEAK_KEYS & set(o))
        if leak and o.get("role") == "movable":
            issues.append({"severity": "invalid", "code": "leak_coordinates", "detail": f"{o.get('id')}: {leak}"})
        if not o.get("id") or o.get("type") not in spec["types"] or o.get("role") not in ("anchor", "movable"):
            issues.append({"severity": "invalid", "code": "bad_object", "detail": str({k: o.get(k) for k in ('id', 'type', 'role')})})
            continue
        if o["role"] == "anchor" and o["id"] not in anchors:
            issues.append({"severity": "invalid", "code": "unknown_anchor", "detail": o["id"]})
        objs[o["id"]] = o
    known = {"distance", "direction", "direction_local", "orientation", "faces", "aligned", "same_orientation",
             "mirror_symmetric", "point_symmetric"}
    seen = {}
    for r in relset.get("relations", []):
        rid = r.get("rid", "?")
        if r.get("type") not in known:
            issues.append({"severity": "invalid", "code": "unknown_relation_type", "detail": f"{rid}:{r.get('type')}"})
            continue
        for i in _ids_of(r):
            if i not in objs:
                issues.append({"severity": "invalid", "code": "unknown_reference", "detail": f"{rid}:{i}"})
        ref = r.get("reference")
        if ref and ref.get("kind") == "point" and not all(isinstance(ref.get(k), (int, float)) for k in ("x", "z")):
            issues.append({"severity": "invalid", "code": "missing_value", "detail": f"{rid}: point reference without coordinates"})
        qs = r.get("quantities") or {}
        if not qs:
            issues.append({"severity": "invalid", "code": "missing_value", "detail": f"{rid}: no quantities"})
        for k, q in qs.items():
            ok = isinstance(q, dict) and q.get("unit") in ("m", "deg")
            for lvl in ("metric", "coarse"):
                iv = q.get(lvl) if isinstance(q, dict) else None
                ok = ok and isinstance(iv, dict) and all(isinstance(iv.get(f), (int, float)) and math.isfinite(iv.get(f))
                                                         for f in ("center", "halfwidth")) and iv["halfwidth"] >= 0
            if ok and q["unit"] == "deg" and q.get("period") not in (180.0, 360.0, 180, 360):
                ok = False
            if not ok:
                issues.append({"severity": "invalid", "code": "missing_value", "detail": f"{rid}.{k}: value/unit/interval missing or not finite"})
            else:
                key = (r["type"], json.dumps(r.get("subject")), json.dumps(r.get("reference"), sort_keys=True),
                       json.dumps(sorted(r.get("members") or [])), json.dumps(r.get("axis"), sort_keys=True),
                       json.dumps(r.get("center"), sort_keys=True), k)
                if key in seen:
                    q0 = seen[key][1]
                    for lvl in ("metric",):
                        a, b = q0[lvl], q[lvl]
                        gap = abs(float(geom.wrap_period(a["center"] - b["center"], q["period"]) if q.get("period") else a["center"] - b["center"]))
                        if gap > a["halfwidth"] + b["halfwidth"] + 1e-9:
                            issues.append({"severity": "conflict", "code": "conflict_duplicate",
                                           "detail": f"{seen[key][0]} vs {rid} ({k}): intervals do not overlap"})
                else:
                    seen[key] = (rid, q)
    if any(i["severity"] == "invalid" for i in issues):
        return issues
    issues += _triangle_conflicts(relset, spec)
    for u in relset.get("unresolved", []):
        issues.append({"severity": "unresolved", "code": "unresolved", "detail": f"{u.get('id')}: {u.get('what')}"})
    return issues


def _triangle_conflicts(relset, spec):
    """距離の三角不等式（アンカー間の公開距離も使う）。区間で判定する。"""
    D = {}
    for r in relset["relations"]:
        if r["type"] == "distance" and r["reference"]["kind"] == "object":
            q = r["quantities"]["distance_m"]["metric"]
            key = tuple(sorted((r["subject"], r["reference"]["id"])))
            D[key] = (q["center"] - q["halfwidth"], q["center"] + q["halfwidth"], r["rid"])
    for a, b in itertools.combinations(spec["fixed_anchors"], 2):
        d = math.hypot(a["x"] - b["x"], a["z"] - b["z"])
        D[tuple(sorted((a["id"], b["id"])))] = (d, d, "public")
    nodes = sorted({i for k in D for i in k})
    out = []
    for a, b, c in itertools.combinations(nodes, 3):
        ks = [tuple(sorted(p)) for p in ((a, b), (b, c), (a, c))]
        if not all(k in D for k in ks):
            continue
        for i in range(3):
            lo_i = D[ks[i]][0]
            hi_sum = D[ks[(i + 1) % 3]][1] + D[ks[(i + 2) % 3]][1]
            if lo_i > hi_sum + 1e-9:
                out.append({"severity": "conflict", "code": "conflict_triangle",
                            "detail": f"{ks[i]} >= {lo_i:.2f} but other two sides sum <= {hi_sum:.2f} "
                                      f"({D[ks[0]][2]},{D[ks[1]][2]},{D[ks[2]][2]})"})
    return out


# ---------------------------------------------------------------- 目的関数
def _rect_axes(yaw_deg):
    r = np.radians(yaw_deg)
    c, s = np.cos(r), np.sin(r)
    return (c, -s), (s, c)


def _penetration(x1, z1, y1, h1, x2, z2, y2, h2):
    """回転矩形どうしの SAT 侵入深さ（>0 で重なり）。"""
    u1, v1 = _rect_axes(y1)
    u2, v2 = _rect_axes(y2)
    dx, dz = x2 - x1, z2 - z1
    pen = None
    for n in (u1, v1, u2, v2):
        r1 = h1[0] * np.abs(u1[0] * n[0] + u1[1] * n[1]) + h1[1] * np.abs(v1[0] * n[0] + v1[1] * n[1])
        r2 = h2[0] * np.abs(u2[0] * n[0] + u2[1] * n[1]) + h2[1] * np.abs(v2[0] * n[0] + v2[1] * n[1])
        o = r1 + r2 - np.abs(dx * n[0] + dz * n[1])
        pen = o if pen is None else np.minimum(pen, o)
    return pen


class Problem:
    def __init__(self, relset, spec, level, params):
        self.relset, self.spec, self.level, self.p = relset, spec, level, params
        self.anchors = {a["id"]: a for a in spec["fixed_anchors"]}
        movs = [o for o in relset["objects"] if o["role"] == "movable"]
        constrained = set()
        for r in relset["relations"]:
            if r["type"] in POSITIONAL:
                constrained.update(i for i in _ids_of(r) if i not in self.anchors)
        self.var_ids = [o["id"] for o in movs if o["id"] in constrained]
        self.unplaced = [o["id"] for o in movs if o["id"] not in constrained]
        self.types = {o["id"]: o["type"] for o in relset["objects"]}
        self.rels = [r for r in relset["relations"] if all(i in self.var_ids or i in self.anchors for i in _ids_of(r))]
        self.skipped = [r["rid"] for r in relset["relations"] if r not in self.rels]
        self.W = spec["plaza"]["width_m"]
        self.H = spec["plaza"]["depth_m"]

    def half(self, i):
        d = self.spec["types"][self.types[i]]["dims_m"]
        return (d["x"] / 2.0, d["z"] / 2.0)

    def lookup(self, X):
        P = {}
        for j, i in enumerate(self.var_ids):
            P[i] = {"x": X[:, j, 0], "z": X[:, j, 1], "yaw": X[:, j, 2]}
        for i, a in self.anchors.items():
            P[i] = {"x": a["x"], "z": a["z"], "yaw": a.get("yaw_deg") or 0.0}
        return P

    def relation_loss(self, X):
        P = self.lookup(X)
        L = np.zeros(X.shape[0])
        for r in self.rels:
            vals = measure_batch(r, P)
            for k, v in vals.items():
                q = r["quantities"][k]
                if self.level == "metric":
                    iv = q["metric"]
                    diff = geom.wrap_period(v - iv["center"], q["period"]) if q.get("period") else v - iv["center"]
                    sig = max(iv["halfwidth"], self.p["ls_floor"][q["unit"]])
                    L = L + (diff / sig) ** 2
                else:
                    # 区間の縁で止まらないよう、解くときだけ区間を少し狭める（評価は元の区間）
                    iv = q["coarse"]
                    diff = geom.wrap_period(v - iv["center"], q["period"]) if q.get("period") else v - iv["center"]
                    ex = np.maximum(np.abs(diff) - iv["halfwidth"] * (1.0 - self.p["coarse_margin_frac"]), 0.0)
                    L = L + (ex / self.p["hinge_scale"][q["unit"]]) ** 2
        return L

    def geom_loss(self, X):
        L = np.zeros(X.shape[0])
        sc, cl = self.p["geom_scale_m"], self.p["clearance_m"]
        for j, i in enumerate(self.var_ids):
            hx, hz = self.half(i)
            x, z, y = X[:, j, 0], X[:, j, 1], X[:, j, 2]
            u, v = _rect_axes(y)
            for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                cx = x + sx * hx * u[0] + sz * hz * v[0]
                cz = z + sx * hx * u[1] + sz * hz * v[1]
                ex = np.maximum(-cx, 0) + np.maximum(cx - self.W, 0) + np.maximum(-cz, 0) + np.maximum(cz - self.H, 0)
                L = L + (ex / sc) ** 2
        others = [(k, None) for k in range(len(self.var_ids))] + [(None, a) for a in self.anchors.values()]
        for j, i in enumerate(self.var_ids):
            for k, a in others:
                if k is not None and k <= j:
                    continue
                if k is not None:
                    pen = _penetration(X[:, j, 0], X[:, j, 1], X[:, j, 2], self.half(i),
                                       X[:, k, 0], X[:, k, 1], X[:, k, 2], self.half(self.var_ids[k]))
                else:
                    d = self.spec["types"][a["type"]]["dims_m"]
                    pen = _penetration(X[:, j, 0], X[:, j, 1], X[:, j, 2], self.half(i),
                                       a["x"], a["z"], a.get("yaw_deg") or 0.0, (d["x"] / 2, d["z"] / 2))
                L = L + (np.maximum(pen + cl, 0) / sc) ** 2
        return L

    def loss(self, X):
        return self.relation_loss(X) + self.geom_loss(X)


def _fd_grad(prob, X, eps):
    B, n, _ = X.shape
    V = n * 3
    Xp = np.repeat(X[:, None], 2 * V, axis=1)          # (B, 2V, n, 3)
    for k in range(V):
        j, c = divmod(k, 3)
        Xp[:, 2 * k, j, c] += eps[c]
        Xp[:, 2 * k + 1, j, c] -= eps[c]
    Lp = prob.loss(Xp.reshape(B * 2 * V, n, 3)).reshape(B, V, 2)
    g = (Lp[:, :, 0] - Lp[:, :, 1]) / (2 * np.tile(eps, n)[None, :])
    return g.reshape(B, n, 3)


def _scene_objects(prob, x_row):
    out = []
    for i, a in prob.anchors.items():
        out.append({"id": i, "type": a["type"], "x": a["x"], "z": a["z"], "yaw_deg": a.get("yaw_deg") or 0.0, "role": "anchor"})
    for j, i in enumerate(prob.var_ids):
        out.append({"id": i, "type": prob.types[i], "x": float(x_row[j, 0]), "z": float(x_row[j, 1]),
                    "yaw_deg": float(x_row[j, 2] % 360.0), "role": "movable"})
    return out


def to_scene_json(objs, spec):
    """既存の配置JSON（04_data_contracts の SceneState 相当）へ変換する。"""
    return {"boundary": spec["plaza"]["boundary"],
            "objects": [{"object_id": o["id"], "type_id": o["type"], "position_m": {"x": o["x"], "y": 0.0, "z": o["z"]},
                         "yaw_deg": o.get("yaw_deg") or 0.0, "dimensions_m": dict(spec["types"][o["type"]]["dims_m"])} for o in objs]}


_CATALOG = None


def geometry_violations(objs, spec):
    """既存の正規化・幾何検証（scene.normalize_scene / geometry.validate_scene）を再利用する。"""
    global _CATALOG
    if _CATALOG is None:
        _CATALOG = json.loads((BACKEND_ROOT / "config" / "catalog.json").read_text(encoding="utf-8"))
    sc = normalize_scene(to_scene_json(objs, spec), _CATALOG)
    ids = [o["id"] for o in objs if o.get("role") == "movable"]
    v = validate_scene(sc, check_ids=ids)
    seen, out = set(), []
    for x in v:
        k = (x["code"], tuple(sorted((x["object_id"], x.get("other_id") or ""))))
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


# ---------------------------------------------------------------- 解く
def reconstruct(relset, spec, level="metric", params=None):
    p = dict(PARAMS, **(params or {}))
    issues = validate_relset(relset, spec)
    res = {"recon_version": RECON_VERSION, "level": level, "params": p, "input_rel_version": relset.get("rel_version"),
           "issues": issues, "objects": [], "unplaced": [], "status": None}
    if any(i["severity"] == "invalid" for i in issues):
        res["status"] = "invalid_input"
        return res
    prob = Problem(relset, spec, level, p)
    res["unplaced"] = [{"id": i, "reason": "no positional relation (position not determined by the input); not filled with defaults"}
                       for i in prob.unplaced]
    inv = {t["type"]: t["count"] for t in spec["movable_inventory"]}
    have = {}
    for o in relset["objects"]:
        if o["role"] == "movable":
            have[o["type"]] = have.get(o["type"], 0) + 1
    res["inventory_unplaced"] = [{"type": t, "missing": c - have.get(t, 0),
                                  "reason": "inventory count exceeds objects in the relation set; not placed"}
                                 for t, c in inv.items() if c - have.get(t, 0) > 0]
    res["skipped_relations"] = prob.skipped
    n = len(prob.var_ids)
    if n == 0:
        res["status"] = "nothing_to_place"
        return res
    rng = np.random.default_rng(p["seed"])
    B = p["starts"]
    X = np.zeros((B, n, 3))
    X[:, :, 0] = rng.uniform(1.0, prob.W - 1.0, (B, n))
    X[:, :, 1] = rng.uniform(1.0, prob.H - 1.0, (B, n))
    X[:, :, 2] = rng.uniform(0.0, 360.0, (B, n))
    eps = np.array([p["fd_eps_pos"], p["fd_eps_pos"], p["fd_eps_yaw"]])
    lr0 = np.array([p["lr_pos"], p["lr_pos"], p["lr_yaw"]])
    m = np.zeros_like(X)
    v = np.zeros_like(X)
    b1, b2 = 0.9, 0.999
    T = p["iters"]
    for t in range(1, T + 1):
        g = _fd_grad(prob, X, eps)
        m = b1 * m + (1 - b1) * g
        v = b2 * v + (1 - b2) * g * g
        mh, vh = m / (1 - b1 ** t), v / (1 - b2 ** t)
        frac = p["lr_final_frac"] + (1 - p["lr_final_frac"]) * 0.5 * (1 + math.cos(math.pi * t / T))
        X = X - (lr0 * frac) * mh / (np.sqrt(vh) + 1e-12)
        X[:, :, 2] %= 360.0
    Lrel = prob.relation_loss(X)
    Lgeo = prob.geom_loss(X)
    cands = []
    for b in range(B):
        objs = _scene_objects(prob, X[b])
        gv = geometry_violations(objs, spec)
        ev = evaluate_relations({"relations": prob.rels}, objs, level=level)
        nviol = sum(1 for e in ev if e["status"] == "violated")
        cands.append({"b": b, "geom": len(gv), "viol": nviol, "loss": float(Lrel[b] + Lgeo[b]), "objs": objs, "gv": gv, "ev": ev})
    cands.sort(key=lambda c: (c["geom"], c["viol"], c["loss"]))
    best = cands[0]
    feasible = [c for c in cands if c["geom"] == 0 and c["viol"] == 0]
    if level == "metric":
        near = [c for c in feasible if c["loss"] <= best["loss"] + p["near_opt_delta"]]
    else:
        near = feasible
    res["objects"] = [dict(o, yaw_status=_yaw_status(o, relset)) for o in best["objs"] if o["role"] == "movable"]
    res["anchors"] = [o for o in best["objs"] if o["role"] == "anchor"]
    res["relation_check"] = best["ev"]
    res["geometry_violations"] = best["gv"]
    res["solver"] = {"starts": B, "iters": T, "best_loss": round(best["loss"], 6), "n_feasible": len(feasible),
                     "n_near_optimal": len(near), "best_start": best["b"],
                     "loss_terms": {"relation": round(float(Lrel[best["b"]]), 6), "geometry": round(float(Lgeo[best["b"]]), 6)}}
    res["dof"] = _dof(prob, near, relset, p)
    res["alternatives"] = _alternatives(near, p)
    for alt in res["alternatives"]:
        for o in alt["objects"]:
            o["yaw_status"] = _yaw_status(o, relset)
    conflicts = [i for i in issues if i["severity"] == "conflict"]
    if best["geom"] > 0:
        res["status"] = "geometry_violation"
    elif best["viol"] > 0:
        res["status"] = "unsatisfied_relations" if not conflicts else "conflict"
    elif conflicts:
        res["status"] = "conflict"
    else:
        res["status"] = "satisfied"
    res["unresolved"] = [i for i in issues if i["severity"] == "unresolved"] + \
        [{"severity": "unresolved", "code": "underdetermined", "detail": f"{k}: {d['note']}"} for k, d in res["dof"].items() if d["underdetermined"]]
    return res


def _yaw_status(o, relset):
    per = None
    for r in relset["relations"]:
        if r["type"] == "orientation" and r["subject"] == o["id"]:
            per = r["quantities"]["yaw_deg"]["period"]
    if o["type"] == "tree":
        return "not_applicable"
    if per == 360.0:
        return "resolved"
    if per == 180.0:
        return "axis_only"
    return "not_constrained"


def _dof(prob, near, relset, p):
    out = {}
    for j, i in enumerate(prob.var_ids):
        kinds = sorted({r["type"] for r in prob.rels if i in _ids_of(r)})
        if not near:
            out[i] = {"pos_spread_m": None, "yaw_spread_deg": None, "underdetermined": False, "note": "no feasible solution", "constraints": kinds}
            continue
        pts = [(c["objs"][len(prob.anchors) + j]["x"], c["objs"][len(prob.anchors) + j]["z"]) for c in near]
        ys = [c["objs"][len(prob.anchors) + j]["yaw_deg"] for c in near]
        ps = max((math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in itertools.combinations(pts, 2)), default=0.0)
        st = _yaw_status({"id": i, "type": prob.types[i]}, relset)
        per = 180.0 if st == "axis_only" else 360.0
        yspread = max((geom.ang_err(a, b, per) for a, b in itertools.combinations(ys, 2)), default=0.0)
        flip = any(geom.ang_err(a, b, 360.0) > 150 for a, b in itertools.combinations(ys, 2)) if st == "axis_only" else False
        under = ps > p["dof_pos_m"] or (st in ("resolved",) and yspread > p["dof_yaw_deg"]) or st == "not_constrained" and prob.types[i] != "tree"
        notes = []
        if ps > p["dof_pos_m"]:
            notes.append(f"position varies up to {ps:.2f} m among {len(near)} near-optimal solutions")
        if st == "axis_only":
            notes.append("front unresolved: yaw only modulo 180" + (" (both directions found)" if flip else ""))
        if st == "not_constrained" and prob.types[i] != "tree":
            notes.append("own yaw not constrained by the input")
        out[i] = {"pos_spread_m": round(ps, 3), "yaw_spread_deg": round(yspread, 2), "yaw_status": st,
                  "underdetermined": bool(under), "note": "; ".join(notes) or "determined within sampled solutions",
                  "constraints": kinds, "n_solutions": len(near)}
    return out


def _alternatives(near, p):
    if not near:
        return []
    chosen = [near[0]]

    def dist(a, b):
        return max(math.hypot(x["x"] - y["x"], x["z"] - y["z"]) for x, y in zip(a["objs"], b["objs"]))
    while len(chosen) < p["max_alternatives"]:
        rest = [c for c in near if c not in chosen]
        if not rest:
            break
        c = max(rest, key=lambda c: min(dist(c, s) for s in chosen))
        if min(dist(c, s) for s in chosen) < p["alt_min_sep_m"]:
            break
        chosen.append(c)
    return [{"start": c["b"], "loss": round(c["loss"], 6),
             "objects": [copy.deepcopy(o) for o in c["objs"] if o["role"] == "movable"]} for c in chosen]
