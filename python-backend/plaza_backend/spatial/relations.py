"""関係レコード（spatial-rel-v1）・関係を選ぶ規則（rel-policy-v1）・短い関係文（rel-text-v1）。

- 関係の意味（どう測るか）は measure_batch に一本化し、抽出・再構成・評価で共有する。
- 各量は metric（測定・表現の許容幅つきの値）と coarse（短文と同じ粗さ：8方位・0.5m刻み等）の二つの区間を持つ。
  許容幅は「画像の測定・表現の誤差の幅」であり、本人の許容範囲（どこまでなら受け入れるか）ではない。
- 短文は同じレコードの coarse 欄だけから作る（JSONにない値・向き・希望を補わない）。check_text で照合する。
- 関係JSONの objects には可動物体の座標を入れない（再構成器が関係表現を迂回しないため）。
"""
import itertools
import math
import re

import numpy as np

from . import REL_POLICY, REL_VERSION, TEXT_VERSION, geom

POLICY = {
    "version": REL_POLICY,
    "anchor_relation": "nearest fixed anchor (center distance; tie -> smaller id): distance + direction",
    "pair_max_dist_m": 6.0,
    "faces_max_deg": 15.0, "faces_max_dist_m": 8.0,
    "align_tol_m": 0.10, "same_orient_tol_deg": 3.0,
    "sym_pos_tol_m": 0.15, "sym_yaw_tol_deg": 5.0,
    "metric": {"distance_m": 0.10, "lateral_m": 0.10, "min_bearing_deg": 1.0, "yaw_deg": 3.0,
               "align_m": 0.10, "same_orient_deg": 3.0, "sym_pos_m": 0.15, "sym_yaw_deg": 5.0},
    "coarse": {"distance_step_m": 0.5, "sector_halfwidth_deg": 22.5, "faces_halfwidth_deg": 15.0,
               "align_m": 0.25, "same_orient_deg": 10.0, "sym_pos_m": 0.30, "sym_yaw_deg": 10.0},
    "tolerance_kind": "measurement/representation tolerance of the observed relation; NOT a person's acceptance range",
}

TYPE_JA = {"tree": "樹木", "bench": "ベンチ", "stall": "露店"}


# ---------------------------------------------------------------- 接地済み物体
def grounded_from_observation(obs, spec):
    """画像の観測 → 接地済み物体。アンカーは公開位置を使い、検出残差は出所に残す。"""
    pub = {a["id"]: a for a in spec["fixed_anchors"]}
    out = []
    for d in obs["objects"]:
        m = d["metric"]
        if d.get("role") == "anchor":
            a = pub[d["obs_id"]]
            out.append({"id": a["id"], "type": a["type"], "role": "anchor", "x": a["x"], "z": a["z"],
                        "yaw_deg": a.get("yaw_deg"), "yaw_axis_deg": None if a.get("yaw_deg") is None else a["yaw_deg"] % 180,
                        "front_status": "public" if a.get("yaw_deg") is not None else "not_applicable",
                        "pos_unc": 0.0, "provenance": {"source": "public_anchor", "detected_residual_m": d.get("anchor_residual_m")}})
        elif d.get("role") == "movable":
            out.append({"id": d["obs_id"], "type": d["type"], "role": "movable", "x": m["x"], "z": m["z"],
                        "yaw_deg": m["yaw_deg"], "yaw_axis_deg": m["yaw_axis_deg"], "front_status": m["front_status"],
                        "pos_unc": d["uncertainty"]["pos_m"],
                        "provenance": {"source": "image", "obs_id": d["obs_id"], "centroid_uv": d["pixel"]["centroid_uv"],
                                       "front_centroid_uv": d["pixel"].get("front_centroid_uv"), "flags": d["flags"]}})
    # 検出されなかった公開アンカーも公開位置として参照可能（検出失敗は観測の issues に残る）
    have = {g["id"] for g in out}
    for a in spec["fixed_anchors"]:
        if a["id"] not in have:
            out.append({"id": a["id"], "type": a["type"], "role": "anchor", "x": a["x"], "z": a["z"], "yaw_deg": a.get("yaw_deg"),
                        "yaw_axis_deg": None, "front_status": "not_applicable", "pos_unc": 0.0,
                        "provenance": {"source": "public_anchor", "detected_residual_m": None, "note": "not detected in image"}})
    return out


def grounded_from_layout(objects, spec, source="layout_json_aux"):
    """補助経路: 配置JSON（正解）から直接（画像を通さない）。front を描かない物体も yaw を持つ点が画像経路と違う。"""
    pub = {a["id"] for a in spec["fixed_anchors"]}
    out = []
    for o in objects:
        yaw = o.get("yaw_deg") if o["type"] != "tree" else None
        out.append({"id": o["id"], "type": o["type"], "role": "anchor" if o["id"] in pub else "movable", "x": o["x"], "z": o["z"],
                    "yaw_deg": yaw, "yaw_axis_deg": None if yaw is None else yaw % 180,
                    "front_status": "not_applicable" if yaw is None else "resolved", "pos_unc": 0.0, "provenance": {"source": source}})
    return out


# ---------------------------------------------------------------- 量の測定（共通）
def _xz(P, ref):
    if isinstance(ref, str):
        o = P[ref]
        return o["x"], o["z"]
    if ref["kind"] == "object":
        o = P[ref["id"]]
        return o["x"], o["z"]
    if ref["kind"] == "point":
        return ref["x"], ref["z"]
    raise ValueError(f"bad reference {ref}")


def measure_batch(rel, P):
    """P: id -> {"x","z","yaw"}（float または numpy 配列）。戻り値: 量の名前 -> 値。"""
    t = rel["type"]
    if t in ("distance", "direction", "direction_local"):
        xs, zs = _xz(P, rel["subject"])
        xr, zr = _xz(P, rel["reference"])
        if t == "distance":
            return {"distance_m": np.hypot(xs - xr, zs - zr)}
        b = geom.bearing_deg(xs - xr, zs - zr)
        if t == "direction":
            return {"bearing_deg": b}
        return {"local_deg": (b - P[rel["reference"]["id"]]["yaw"]) % 360.0}
    if t == "orientation":
        per = rel["quantities"]["yaw_deg"]["period"]
        return {"yaw_deg": P[rel["subject"]]["yaw"] % per}
    if t == "faces":
        xs, zs = _xz(P, rel["subject"])
        xt, zt = _xz(P, rel["reference"])
        return {"offset_deg": geom.wrap180(P[rel["subject"]]["yaw"] - geom.bearing_deg(xt - xs, zt - zs))}
    if t == "aligned":
        k = "x" if rel["axis"] == "line_x" else "z"
        vals = [P[m][k] for m in rel["members"]]
        mean = sum(vals) / len(vals)
        dev = [np.abs(v - mean) for v in vals]
        out = dev[0]
        for d in dev[1:]:
            out = np.maximum(out, d)
        return {"spread_m": out}
    if t == "same_orientation":
        a, b = rel["members"]
        per = rel["quantities"]["diff_deg"]["period"]
        return {"diff_deg": geom.wrap_period(P[a]["yaw"] - P[b]["yaw"], per)}
    if t == "mirror_symmetric":
        a, b = rel["members"]
        ax = rel["axis"]
        per = rel["quantities"]["yaw_residual_deg"]["period"]
        if ax["kind"] == "line_x":
            pr = np.hypot(P[a]["x"] + P[b]["x"] - 2 * ax["value"], P[a]["z"] - P[b]["z"])
            yr = geom.wrap_period(P[a]["yaw"] + P[b]["yaw"], per)
        else:
            pr = np.hypot(P[a]["x"] - P[b]["x"], P[a]["z"] + P[b]["z"] - 2 * ax["value"])
            yr = geom.wrap_period(P[a]["yaw"] + P[b]["yaw"] - 180.0, per)
        return {"pos_residual_m": pr, "yaw_residual_deg": yr}
    if t == "point_symmetric":
        a, b = rel["members"]
        c = rel["center"]
        per = rel["quantities"]["yaw_residual_deg"]["period"]
        pr = np.hypot(P[a]["x"] + P[b]["x"] - 2 * c["x"], P[a]["z"] + P[b]["z"] - 2 * c["z"])
        yr = geom.wrap_period(P[b]["yaw"] - P[a]["yaw"] - 180.0, per)
        return {"pos_residual_m": pr, "yaw_residual_deg": yr}
    raise ValueError(f"unknown relation type {t}")


def quantity_excess(value, q, level="metric"):
    """区間からのはみ出し量（0 なら満たす）。角度は周期で折り返す。numpy 配列も可。"""
    iv = q[level]
    if q.get("period"):
        diff = geom.wrap_period(value - iv["center"], q["period"])
    else:
        diff = value - iv["center"]
    return np.maximum(np.abs(diff) - iv["halfwidth"], 0.0)


def lookup_from_objects(objs):
    """[{id,x,z,yaw_deg or yaw}] -> P。yaw が無い（樹木）物体は 0。"""
    P = {}
    for o in objs:
        y = o.get("yaw_deg", o.get("yaw"))
        if y is None:
            y = o.get("yaw_axis_deg") or 0.0
        P[o["id"]] = {"x": float(o["x"]), "z": float(o["z"]), "yaw": float(y)}
    return P


def evaluate_relations(relset, objs, level="metric"):
    """配置 objs が関係集合を満たすか（関係ごと）。次段階で人物別の希望の充足判定にも使える。"""
    P = lookup_from_objects(objs)
    out = []
    for r in relset["relations"]:
        need = _ids_of(r)
        if any(i not in P for i in need):
            out.append({"rid": r["rid"], "type": r["type"], "status": "not_evaluable", "missing": [i for i in need if i not in P]})
            continue
        vals = measure_batch(r, P)
        qs = {}
        ok = True
        for k, v in vals.items():
            ex = float(quantity_excess(float(v), r["quantities"][k], level))
            qs[k] = {"value": round(float(v), 4), "excess": round(ex, 4)}
            ok = ok and ex <= 1e-6
        out.append({"rid": r["rid"], "type": r["type"], "status": "satisfied" if ok else "violated", "quantities": qs})
    return out


def _ids_of(r):
    ids = []
    for k in ("subject",):
        if r.get(k):
            ids.append(r[k])
    ref = r.get("reference")
    if ref and ref.get("kind") == "object":
        ids.append(ref["id"])
    ids += r.get("members") or []
    return ids


# ---------------------------------------------------------------- 関係の生成（rel-policy-v1）
def _q(value, unit, m_center, m_hw, c_center, c_hw, c_label, period=None):
    return {"value": round(float(value), 4), "unit": unit, "period": period,
            "metric": {"center": round(float(m_center), 4), "halfwidth": round(float(m_hw), 4)},
            "coarse": {"center": round(float(c_center), 4), "halfwidth": round(float(c_hw), 4), "label": c_label}}


def _bearing_hw(d, pol):
    return max(pol["metric"]["min_bearing_deg"], math.degrees(math.atan2(pol["metric"]["lateral_m"], max(d, 1e-6))))


def build_relations(grounded, spec, source, policy=None):
    pol = policy or POLICY
    G = {g["id"]: g for g in grounded}
    P = lookup_from_objects([dict(g, yaw_deg=g["yaw_deg"] if g["yaw_deg"] is not None else g.get("yaw_axis_deg")) for g in grounded])
    anchors = sorted([g for g in grounded if g["role"] == "anchor"], key=lambda g: g["id"])
    movs = sorted([g for g in grounded if g["role"] == "movable"], key=lambda g: g["id"])
    rels = []

    def add(r, derived):
        r["rid"] = f"r{len(rels) + 1:03d}"
        unc = max([G[i]["pos_unc"] for i in derived if i in G] + [0.0])
        r["provenance"] = {"source": source["kind"], "derived_from": derived, "method": "geometry on grounded objects",
                           "pos_unc_m": round(unc, 4)}
        r["status"] = "observed"
        rels.append(r)

    def obj(i):
        return {"kind": "object", "id": i}

    def dist_dir(s, r):
        d = math.hypot(s["x"] - r["x"], s["z"] - r["z"])
        b = float(geom.bearing_deg(s["x"] - r["x"], s["z"] - r["z"]))
        step = pol["coarse"]["distance_step_m"]
        dc = round(d / step) * step
        add({"type": "distance", "subject": s["id"], "reference": obj(r["id"]), "definition": "center_to_center",
             "quantities": {"distance_m": _q(d, "m", d, pol["metric"]["distance_m"], dc, step / 2, f"約{dc:.1f}m")}},
            [s["id"], r["id"]])
        add({"type": "direction", "subject": s["id"], "reference": obj(r["id"]), "definition": "bearing of subject seen from reference (world frame)",
             "quantities": {"bearing_deg": _q(b, "deg", b, _bearing_hw(d, pol), geom.sector8_center(b),
                                              pol["coarse"]["sector_halfwidth_deg"], geom.sector8(b), period=360.0)}},
            [s["id"], r["id"]])
        return d

    # 1) 可動物体 → 最寄りの固定アンカー
    for m in movs:
        if not anchors:
            break
        a = min(anchors, key=lambda a: (math.hypot(m["x"] - a["x"], m["z"] - a["z"]), a["id"]))
        dist_dir(m, a)
    # 2) 可動物体どうし（近い組）
    pairs = []
    for a, b in itertools.combinations(movs, 2):
        d = math.hypot(a["x"] - b["x"], a["z"] - b["z"])
        if d <= pol["pair_max_dist_m"]:
            dist_dir(b, a)
            pairs.append((a, b, d))
    # 3) 自身の向き
    for m in movs:
        if m["type"] == "tree":
            continue
        if m["yaw_deg"] is not None:
            y = m["yaw_deg"] % 360
            add({"type": "orientation", "subject": m["id"], "definition": "own yaw (front = local +z)",
                 "quantities": {"yaw_deg": _q(y, "deg", y, pol["metric"]["yaw_deg"], geom.sector8_center(y),
                                              pol["coarse"]["sector_halfwidth_deg"], geom.sector8(y), period=360.0)}}, [m["id"]])
        elif m.get("yaw_axis_deg") is not None:
            y = m["yaw_axis_deg"] % 180
            lab = f"{geom.sector8(y)}–{geom.sector8(y + 180)}"
            add({"type": "orientation", "subject": m["id"], "definition": "own front-back axis only (front unresolved)",
                 "quantities": {"yaw_deg": _q(y, "deg", y, pol["metric"]["yaw_deg"], geom.sector8_center(y) % 180,
                                              pol["coarse"]["sector_halfwidth_deg"], lab, period=180.0)}}, [m["id"]])
            rels[-1]["status"] = "unresolved_front"
    # 4) 参照物の前面から見た相対方向（前面が確定している参照のみ）
    for a, b, d in pairs:
        for r, s in ((a, b), (b, a)):
            if r["type"] == "tree" or r["yaw_deg"] is None:
                continue
            loc = (float(geom.bearing_deg(s["x"] - r["x"], s["z"] - r["z"])) - r["yaw_deg"]) % 360
            hw = pol["metric"]["yaw_deg"] + _bearing_hw(d, pol)
            add({"type": "direction_local", "subject": s["id"], "reference": obj(r["id"]),
                 "definition": "subject seen from reference, clockwise from reference's front",
                 "quantities": {"local_deg": _q(loc, "deg", loc, hw, geom.sector8_center(loc), pol["coarse"]["sector_halfwidth_deg"],
                                                geom.local_sector8(loc), period=360.0)}}, [s["id"], r["id"]])
    # 5) 前面が向く対象（最もずれの小さい対象を1つ）
    targets = [(g["id"], obj(g["id"]), g["x"], g["z"]) for g in grounded] + \
              [(p["id"], {"kind": "point", "id": p["id"], "x": p["x"], "z": p["z"], "label": p["label"]}, p["x"], p["z"])
               for p in spec["public_points"]]
    for m in movs:
        if m["yaw_deg"] is None or m["type"] == "tree":
            continue
        best = None
        for tid, ref, tx, tz in targets:
            if tid == m["id"]:
                continue
            dd = math.hypot(tx - m["x"], tz - m["z"])
            if dd < 1e-6 or dd > pol["faces_max_dist_m"]:
                continue
            off = float(geom.wrap180(m["yaw_deg"] - geom.bearing_deg(tx - m["x"], tz - m["z"])))
            if abs(off) <= pol["faces_max_deg"] and (best is None or abs(off) < abs(best[0])):
                best = (off, ref, dd, tid)
        if best:
            off, ref, dd, tid = best
            hw = pol["metric"]["yaw_deg"] + _bearing_hw(dd, pol)
            add({"type": "faces", "subject": m["id"], "reference": ref, "definition": "subject's front points toward reference",
                 "quantities": {"offset_deg": _q(off, "deg", off, hw, 0.0, pol["coarse"]["faces_halfwidth_deg"],
                                                 f"{pol['coarse']['faces_halfwidth_deg']:.0f}°以内", period=360.0)}},
                [m["id"]] + ([tid] if ref["kind"] == "object" else []))
    # 6) 整列（同じ種類で x または z がほぼ同じ）
    for axis, k in (("line_x", "x"), ("line_z", "z")):
        by_t = {}
        for m in movs:
            by_t.setdefault(m["type"], []).append(m)
        for t, lst in by_t.items():
            lst = sorted(lst, key=lambda g: g[k])
            groups, cur = [], [lst[0]] if lst else []
            for g in lst[1:]:
                if g[k] - cur[-1][k] <= pol["align_tol_m"]:
                    cur.append(g)
                else:
                    groups.append(cur)
                    cur = [g]
            if cur:
                groups.append(cur)
            for grp in groups:
                if len(grp) < 2:
                    continue
                vals = [g[k] for g in grp]
                mean = sum(vals) / len(vals)
                spread = max(abs(v - mean) for v in vals)
                if spread > pol["align_tol_m"]:
                    continue
                add({"type": "aligned", "members": sorted(g["id"] for g in grp), "axis": axis,
                     "definition": "members share the same x (line_x: north-south line) or z (line_z: east-west line)",
                     "quantities": {"spread_m": _q(spread, "m", 0.0, pol["metric"]["align_m"], 0.0, pol["coarse"]["align_m"],
                                                   f"{pol['coarse']['align_m']:.2f}m以内")}}, sorted(g["id"] for g in grp))
    # 7) 同じ向き
    for a, b in itertools.combinations(movs, 2):
        if a["type"] != b["type"] or a["yaw_deg"] is None or b["yaw_deg"] is None or a["type"] == "tree":
            continue
        dy = float(geom.wrap180(a["yaw_deg"] - b["yaw_deg"]))
        if abs(dy) <= pol["same_orient_tol_deg"]:
            add({"type": "same_orientation", "members": [a["id"], b["id"]], "definition": "same own yaw",
                 "quantities": {"diff_deg": _q(dy, "deg", 0.0, pol["metric"]["same_orient_deg"], 0.0, pol["coarse"]["same_orient_deg"],
                                               f"{pol['coarse']['same_orient_deg']:.0f}°以内", period=360.0)}}, [a["id"], b["id"]])
    # 8) 対称（公開軸・公開点について、同じ種類の2物体）
    axes = list(spec["public_axes"])
    centers = [dict(p, kind="point") for p in spec["public_points"]] + \
              [{"kind": "point", "id": a["id"], "x": a["x"], "z": a["z"], "label": a["id"]} for a in spec["fixed_anchors"]]
    for a, b in itertools.combinations(movs, 2):
        if a["type"] != b["type"]:
            continue
        resolved = a["yaw_deg"] is not None and b["yaw_deg"] is not None
        per = 360.0 if resolved else 180.0
        ya = a["yaw_deg"] if a["yaw_deg"] is not None else a.get("yaw_axis_deg") or 0.0
        yb = b["yaw_deg"] if b["yaw_deg"] is not None else b.get("yaw_axis_deg") or 0.0
        if a["type"] == "tree":
            ya = yb = 0.0
        seen_vals = set()
        for ax in axes:
            key = (ax["kind"], round(ax["value"], 2))
            if key in seen_vals:
                continue
            Pab = {a["id"]: {"x": a["x"], "z": a["z"], "yaw": ya}, b["id"]: {"x": b["x"], "z": b["z"], "yaw": yb}}
            tmp = {"type": "mirror_symmetric", "members": [a["id"], b["id"]], "axis": ax,
                   "quantities": {"yaw_residual_deg": {"period": per}}}
            v = measure_batch(tmp, Pab)
            yr = 0.0 if a["type"] == "tree" else abs(float(v["yaw_residual_deg"]))
            if float(v["pos_residual_m"]) <= pol["sym_pos_tol_m"] and yr <= pol["sym_yaw_tol_deg"]:
                seen_vals.add(key)
                add({"type": "mirror_symmetric", "members": [a["id"], b["id"]],
                     "axis": {"kind": ax["kind"], "value": ax["value"], "id": ax["id"], "label": ax["label"]},
                     "definition": "b = mirror image of a across the public axis line (position and own yaw)",
                     "quantities": {"pos_residual_m": _q(v["pos_residual_m"], "m", 0.0, pol["metric"]["sym_pos_m"], 0.0, pol["coarse"]["sym_pos_m"],
                                                         f"{pol['coarse']['sym_pos_m']:.2f}m以内"),
                                    "yaw_residual_deg": _q(v["yaw_residual_deg"], "deg", 0.0, pol["metric"]["sym_yaw_deg"], 0.0,
                                                           pol["coarse"]["sym_yaw_deg"], f"{pol['coarse']['sym_yaw_deg']:.0f}°以内", period=per)}},
                    [a["id"], b["id"]])
        seen_c = set()
        for c in centers:
            key = (round(c["x"], 2), round(c["z"], 2))
            if key in seen_c:
                continue
            Pab = {a["id"]: {"x": a["x"], "z": a["z"], "yaw": ya}, b["id"]: {"x": b["x"], "z": b["z"], "yaw": yb}}
            tmp = {"type": "point_symmetric", "members": [a["id"], b["id"]], "center": c,
                   "quantities": {"yaw_residual_deg": {"period": per}}}
            v = measure_batch(tmp, Pab)
            yr = 0.0 if a["type"] == "tree" else abs(float(v["yaw_residual_deg"]))
            if float(v["pos_residual_m"]) <= pol["sym_pos_tol_m"] and yr <= pol["sym_yaw_tol_deg"]:
                seen_c.add(key)
                add({"type": "point_symmetric", "members": [a["id"], b["id"]],
                     "center": {"kind": "point", "id": c["id"], "x": c["x"], "z": c["z"], "label": c.get("label", c["id"])},
                     "definition": "b = a rotated 180 deg about the public center point (position and own yaw)",
                     "quantities": {"pos_residual_m": _q(v["pos_residual_m"], "m", 0.0, pol["metric"]["sym_pos_m"], 0.0, pol["coarse"]["sym_pos_m"],
                                                         f"{pol['coarse']['sym_pos_m']:.2f}m以内"),
                                    "yaw_residual_deg": _q(v["yaw_residual_deg"], "deg", 0.0, pol["metric"]["sym_yaw_deg"], 0.0,
                                                           pol["coarse"]["sym_yaw_deg"], f"{pol['coarse']['sym_yaw_deg']:.0f}°以内", period=per)}},
                    [a["id"], b["id"]])
    objects = [{"id": g["id"], "type": g["type"], "role": g["role"], "dims_m": spec["types"][g["type"]]["dims_m"],
                "front_status": g["front_status"]} for g in sorted(grounded, key=lambda g: (g["role"] != "anchor", g["id"]))]
    unresolved = [{"id": g["id"], "what": "front (yaw known only modulo 180 deg)"} for g in movs if g["front_status"] == "unresolved"]
    return {"rel_version": REL_VERSION, "policy": pol, "frame": spec["conventions"], "source": source, "objects": objects,
            "relations": rels, "unresolved": unresolved + list(source.get("unresolved_extra", [])),
            "notes": ["tolerances are measurement/representation tolerances, not acceptance ranges",
                      "movable coordinates are intentionally not included; anchors are public (see public spec)"]}


# ---------------------------------------------------------------- 短い関係文（rel-text-v1）
def display_name(i, objects_by_id):
    o = objects_by_id.get(i)
    if o is None:
        return i
    t = TYPE_JA.get(o["type"], o["type"])
    if "#" in i:
        return f"{t}{i[i.index('#'):]}"
    return f"{t}{i}"


def _ref_name(ref, ob):
    if ref["kind"] == "object":
        return display_name(ref["id"], ob)
    return ref.get("label", ref["id"])


def relation_text(relset):
    """関係レコードの coarse 欄だけから文を作る。戻り値: [{sid, text, rids}]。"""
    ob = {o["id"]: o for o in relset["objects"]}
    rels = relset["relations"]
    used = set()
    out = []

    def emit(text, rids):
        out.append({"sid": f"s{len(out) + 1:03d}", "text": text, "rids": rids})
        used.update(rids)
    by_key = {}
    for r in rels:
        if r["type"] in ("distance", "direction"):
            by_key.setdefault((r["subject"], r["reference"]["id"]), {})[r["type"]] = r
    for r in rels:
        if r["rid"] in used:
            continue
        t = r["type"]
        if t in ("distance", "direction"):
            grp = by_key[(r["subject"], r["reference"]["id"])]
            S, R = display_name(r["subject"], ob), _ref_name(r["reference"], ob)
            if "distance" in grp and "direction" in grp:
                d, b = grp["distance"], grp["direction"]
                emit(f"{S}は{R}から見て{b['quantities']['bearing_deg']['coarse']['label']}、"
                     f"中心間で{d['quantities']['distance_m']['coarse']['label']}の位置にある。", [d["rid"], b["rid"]])
            elif t == "distance":
                emit(f"{S}と{R}の中心間は{r['quantities']['distance_m']['coarse']['label']}。", [r["rid"]])
            else:
                emit(f"{S}は{R}から見て{r['quantities']['bearing_deg']['coarse']['label']}にある。", [r["rid"]])
        elif t == "orientation":
            q = r["quantities"]["yaw_deg"]
            S = display_name(r["subject"], ob)
            if q["period"] == 180.0:
                emit(f"{S}の前面は図から判別できない（前後の軸は{q['coarse']['label']}方向）。", [r["rid"]])
            else:
                emit(f"{S}は{q['coarse']['label']}を向く。", [r["rid"]])
        elif t == "direction_local":
            emit(f"{display_name(r['subject'], ob)}は{_ref_name(r['reference'], ob)}の{r['quantities']['local_deg']['coarse']['label']}にある。", [r["rid"]])
        elif t == "faces":
            emit(f"{display_name(r['subject'], ob)}の前面は{_ref_name(r['reference'], ob)}の方を向く"
                 f"（ずれ{r['quantities']['offset_deg']['coarse']['label']}）。", [r["rid"]])
        elif t == "aligned":
            names = "・".join(display_name(m, ob) for m in r["members"])
            if r["axis"] == "line_x":
                emit(f"{names}は南北方向にほぼ一列に並ぶ（東西のずれ{r['quantities']['spread_m']['coarse']['label']}）。", [r["rid"]])
            else:
                emit(f"{names}は東西方向にほぼ一列に並ぶ（南北のずれ{r['quantities']['spread_m']['coarse']['label']}）。", [r["rid"]])
        elif t == "same_orientation":
            a, b = r["members"]
            emit(f"{display_name(a, ob)}と{display_name(b, ob)}は同じ向き（差{r['quantities']['diff_deg']['coarse']['label']}）。", [r["rid"]])
        elif t in ("mirror_symmetric", "point_symmetric"):
            a, b = r["members"]
            pq, yq = r["quantities"]["pos_residual_m"], r["quantities"]["yaw_residual_deg"]
            ylab = "" if ob.get(a, {}).get("type") == "tree" else f"・向き{yq['coarse']['label']}"
            if t == "mirror_symmetric":
                ax = r["axis"]
                coord = "x" if ax["kind"] == "line_x" else "z"
                where = f"{ax['label']}（{coord}={ax['value']:.1f}m）"
                emit(f"{display_name(a, ob)}と{display_name(b, ob)}は{where}について鏡映対称（位置{pq['coarse']['label']}{ylab}）。", [r["rid"]])
            else:
                emit(f"{display_name(a, ob)}と{display_name(b, ob)}は{r['center'].get('label', r['center']['id'])}について点対称"
                     f"（位置{pq['coarse']['label']}{ylab}）。", [r["rid"]])
    return {"text_version": TEXT_VERSION, "sentences": out}


_NUM = re.compile(r"\d+(?:\.\d+)?")
TEMPLATE_WORDS = ("前面", "前後の軸", "南北方向", "東西方向", "東西のずれ", "南北のずれ")


def check_text(relset, text):
    """文中の数値・方位語が、参照するレコードの coarse 欄（または公開軸の値）に存在するか。"""
    ob = {o["id"]: o for o in relset["objects"]}
    R = {r["rid"]: r for r in relset["relations"]}
    problems = []
    covered = set()
    for s in text["sentences"]:
        allowed_nums, allowed_labels, names = set(), set(), set()
        for rid in s["rids"]:
            r = R.get(rid)
            if r is None:
                problems.append({"sid": s["sid"], "problem": f"unknown rid {rid}"})
                continue
            covered.add(rid)
            for q in r["quantities"].values():
                c = q["coarse"]
                allowed_labels.add(c["label"])
                allowed_nums.update(_NUM.findall(c["label"]))
            if isinstance(r.get("axis"), dict):
                allowed_nums.add(f"{r['axis']['value']:.1f}")
            for i in _ids_of(r):
                names.add(display_name(i, ob))
            for k in ("reference", "center"):
                if r.get(k) and r[k].get("kind") == "point":
                    names.add(r[k].get("label", r[k]["id"]))
        t = s["text"]
        for n in sorted(names, key=len, reverse=True):
            t = t.replace(n, "")
        for num in _NUM.findall(t):
            if num not in allowed_nums:
                problems.append({"sid": s["sid"], "problem": f"number {num} not in referenced records"})
        # 方位語: 参照レコードのラベルと、テンプレートの固定語（前面・南北方向など）を除いた残りに方位語が無いこと
        for lab in sorted(allowed_labels, key=len, reverse=True):
            t = t.replace(lab, "")
        for r_ in s["rids"]:
            ax = R.get(r_, {}).get("axis")
            if isinstance(ax, dict):
                t = t.replace(ax["label"], "")
        for w in TEMPLATE_WORDS:
            t = t.replace(w, "")
        for lab in geom.SECTORS + geom.LOCAL_SECTORS:
            if lab in t:
                problems.append({"sid": s["sid"], "problem": f"direction word {lab} not in referenced records"})
    missing = [rid for rid in R if rid not in covered]
    return {"ok": not problems and not missing, "problems": problems, "relations_without_sentence": missing}
