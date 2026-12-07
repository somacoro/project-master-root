"""希望・条件の関係（pref-rel-v1）の測定と、帯からのはみ出し。

量の定義はステップ1（spatial/relations.measure_batch、spatial-rel-v1）と同じ規約に合わせる:
距離は中心間、方位は参照から見た対象の方向（北 0°・時計回り）、yaw は自身の前面の向き。
ステップ1の関係を人物の希望として使うときに、意味（どう測るか）が変わらないことをテストで照合する。

追加したもの（観測側の rel-policy-v1 には無い群・三者関係）:
- facing_pair: 2物体が互いを向く（offset_ab, offset_ba）。「向かい合わせ」の表現。
- aligned（axis=None）: 東西・南北のどちらかに一列（軸を言わない「一列」）。3台以上の群関係。
- mirror_group: 群の鏡映対称。対の組み方は最良のものを選び、奇数なら1台は軸上で自己対称。軸の位置は指定または自由。
- between: 対象が参照 a と b の「間」にある（三者関係の代表例。線分への横ずれと、線分上の位置の割合 t）。
- coord: x または z の座標（相対訂正「もう少し右」の今回の操作目標だけに使う）。
群関係を内部で量に分けても、希望は1件のまま（compromise の集計で希望ごとに平均する）。
"""
import itertools

import numpy as np

from ..spatial import geom

TYPES = ("distance", "direction", "direction_local", "orientation", "faces", "facing_pair", "aligned", "same_orientation",
         "mirror_group", "point_symmetric", "between", "coord")
NORM = {"m": 0.5, "deg": 15.0, "frac": 0.25}   # 正規化の尺度（システム側の設定。本人の許容範囲ではない）

QUANTITIES = {
    "distance": {"distance_m": "m"},
    "direction": {"bearing_deg": "deg"},
    "direction_local": {"local_deg": "deg"},
    "same_orientation": {"diff_deg": "deg"},
    "point_symmetric": {"pos_residual_m": "m", "yaw_residual_deg": "deg"},
    "orientation": {"yaw_deg": "deg"},
    "faces": {"offset_deg": "deg"},
    "facing_pair": {"offset_ab_deg": "deg", "offset_ba_deg": "deg"},
    "aligned": {"spread_m": "m"},
    "mirror_group": {"pos_residual_m": "m", "yaw_residual_deg": "deg"},
    "between": {"lateral_m": "m", "t_frac": "frac"},
    "coord": {"x_m": "m", "z_m": "m"},
}


def ref_ids(rel):
    """関係が参照する物体・スロットの ID（点は除く）。"""
    out = []
    for k in ("subject",):
        r = rel.get(k)
        if r and r.get("kind") in ("object", "slot"):
            out.append(r["id"])
    r = rel.get("reference")
    if r and r.get("kind") in ("object", "slot"):
        out.append(r["id"])
    for r in rel.get("members") or []:
        if r.get("kind") in ("object", "slot"):
            out.append(r["id"])
    for r in rel.get("ends") or []:
        if r.get("kind") in ("object", "slot"):
            out.append(r["id"])
    return out


def _xz(P, ref):
    if ref["kind"] == "point":
        return ref["x"], ref["z"]
    o = P[ref["id"]]
    return o["x"], o["z"]


def _yaw(P, ref):
    return P[ref["id"]]["yaw"]


def _perfect_matchings(items):
    if not items:
        yield []
        return
    a = items[0]
    for j in range(1, len(items)):
        rem = items[1:j] + items[j + 1:]
        for m in _perfect_matchings(rem):
            yield [(a, items[j])] + m


def _pairings(k):
    """k 個の添字の対の組み方。奇数なら1つを軸上の単独物体にする。戻り値: (対の list, 単独 or None)。"""
    idx = list(range(k))
    if k % 2 == 0:
        for m in _perfect_matchings(idx):
            yield m, None
    else:
        for s in idx:
            for m in _perfect_matchings([i for i in idx if i != s]):
                yield m, s


def measure(rel, P):
    """P: id -> {"x","z","yaw"}（float または numpy 配列）。戻り値: 量の名前 -> 値。"""
    t = rel["type"]
    if t in ("distance", "direction"):
        xs, zs = _xz(P, rel["subject"])
        xr, zr = _xz(P, rel["reference"])
        if t == "distance":
            return {"distance_m": np.hypot(xs - xr, zs - zr)}
        return {"bearing_deg": geom.bearing_deg(xs - xr, zs - zr)}
    if t == "direction_local":
        xs, zs = _xz(P, rel["subject"])
        xr, zr = _xz(P, rel["reference"])
        return {"local_deg": (geom.bearing_deg(xs - xr, zs - zr) - _yaw(P, rel["reference"])) % 360.0}
    if t == "orientation":
        return {"yaw_deg": _yaw(P, rel["subject"]) % 360.0}
    if t == "same_orientation":
        a, b = rel["members"]
        return {"diff_deg": geom.wrap180(_yaw(P, a) - _yaw(P, b))}
    if t == "point_symmetric":
        a, b = rel["members"]
        c = rel["center"]
        (xa, za), (xb, zb) = _xz(P, a), _xz(P, b)
        return {"pos_residual_m": np.hypot(xa + xb - 2 * c["x"], za + zb - 2 * c["z"]),
                "yaw_residual_deg": geom.wrap180(_yaw(P, b) - _yaw(P, a) - 180.0)}
    if t == "faces":
        xs, zs = _xz(P, rel["subject"])
        xt, zt = _xz(P, rel["reference"])
        return {"offset_deg": geom.wrap180(_yaw(P, rel["subject"]) - geom.bearing_deg(xt - xs, zt - zs))}
    if t == "facing_pair":
        a, b = rel["members"]
        xa, za = _xz(P, a)
        xb, zb = _xz(P, b)
        return {"offset_ab_deg": geom.wrap180(_yaw(P, a) - geom.bearing_deg(xb - xa, zb - za)),
                "offset_ba_deg": geom.wrap180(_yaw(P, b) - geom.bearing_deg(xa - xb, za - zb))}
    if t == "aligned":
        def spread(k):
            vals = [_xz(P, m)[0 if k == "x" else 1] for m in rel["members"]]
            mean = sum(vals) / len(vals)
            out = np.abs(vals[0] - mean)
            for v in vals[1:]:
                out = np.maximum(out, np.abs(v - mean))
            return out
        ax = rel.get("axis")
        if ax == "line_x":
            return {"spread_m": spread("x")}
        if ax == "line_z":
            return {"spread_m": spread("z")}
        return {"spread_m": np.minimum(spread("x"), spread("z"))}
    if t == "mirror_group":
        return _mirror_group(rel, P)
    if t == "between":
        xs, zs = _xz(P, rel["subject"])
        (xa, za), (xb, zb) = _xz(P, rel["ends"][0]), _xz(P, rel["ends"][1])
        dx, dz = xb - xa, zb - za
        L2 = dx * dx + dz * dz
        tt = ((xs - xa) * dx + (zs - za) * dz) / L2
        lat = np.abs((xs - xa) * dz - (zs - za) * dx) / np.sqrt(L2)
        return {"lateral_m": lat, "t_frac": tt}
    if t == "coord":
        xs, zs = _xz(P, rel["subject"])
        return {"x_m": xs} if rel["axis"] == "x" else {"z_m": zs}
    raise ValueError(f"unknown relation type {t}")


def _mirror_group(rel, P):
    ax = rel["axis"]
    mem = rel["members"]
    k = len(mem)
    X = [_xz(P, m) for m in mem]
    Y = [_yaw(P, m) for m in mem]
    best = None
    for pairs, single in _pairings(k):
        # 軸の位置: 指定がなければ、対の中点（と単独物体）の平均（自由な軸）
        if ax["kind"] == "line_x":
            cs = [(X[a][0] + X[b][0]) / 2 for a, b in pairs] + ([X[single][0]] if single is not None else [])
        else:
            cs = [(X[a][1] + X[b][1]) / 2 for a, b in pairs] + ([X[single][1]] if single is not None else [])
        c = ax["value"] if ax.get("value") is not None else sum(cs) / len(cs)
        pos, yaw = None, None
        for a, b in pairs:
            if ax["kind"] == "line_x":
                pr = np.hypot(X[a][0] + X[b][0] - 2 * c, X[a][1] - X[b][1])
                yr = np.abs(geom.wrap180(Y[a] + Y[b]))
            else:
                pr = np.hypot(X[a][0] - X[b][0], X[a][1] + X[b][1] - 2 * c)
                yr = np.abs(geom.wrap180(Y[a] + Y[b] - 180.0))
            pos = pr if pos is None else np.maximum(pos, pr)
            yaw = yr if yaw is None else np.maximum(yaw, yr)
        if single is not None:
            if ax["kind"] == "line_x":
                pr = np.abs(X[single][0] - c)
                yr = np.abs(geom.wrap180(2 * Y[single])) / 2.0
            else:
                pr = np.abs(X[single][1] - c)
                yr = np.abs(geom.wrap180(2 * Y[single] - 180.0)) / 2.0
            pos = pr if pos is None else np.maximum(pos, pr)
            yaw = yr if yaw is None else np.maximum(yaw, yr)
        score = (pos / NORM["m"]) ** 2 + (yaw / NORM["deg"]) ** 2
        if best is None:
            best = (score, pos, yaw)
        else:
            m = score < best[0]
            best = (np.where(m, score, best[0]), np.where(m, pos, best[1]), np.where(m, yaw, best[2]))
    return {"pos_residual_m": best[1], "yaw_residual_deg": best[2]}


def excess(value, band):
    """帯からのはみ出し量（0 なら帯の中）。band: {lo, hi} または {center, halfwidth, period}。"""
    if band.get("period"):
        d = geom.wrap_period(value - band["center"], band["period"])
        return np.maximum(np.abs(d) - band["halfwidth"], 0.0)
    out = 0.0
    if band.get("lo") is not None:
        out = out + np.maximum(band["lo"] - value, 0.0)
    if band.get("hi") is not None:
        out = out + np.maximum(value - band["hi"], 0.0)
    return out


def component_cost(comp, P):
    """1つの関係（希望の構成要素）: 量ごとの (はみ出し/尺度)^2 の平均と、量ごとのはみ出し。"""
    vals = measure(comp["rel"], P)
    tot, n, ex = 0.0, 0, {}
    for q, band in comp["bands"].items():
        e = excess(vals[q], band)
        ex[q] = (vals[q], e)
        tot = tot + (e / NORM[band["unit"]]) ** 2
        n += 1
    return tot / max(n, 1), ex


def slot_options(slots, groups, cap=720):
    """スロット（人物ごとの「どれか1台」）→ 共有 ID の単射の候補。戻り値: [ {slot: shared_id} ]。"""
    by_type = {}
    for s, t in slots.items():
        by_type.setdefault(t, []).append(s)
    per_type = []
    for t, ss in sorted(by_type.items()):
        cands = groups.get(t, [])
        if len(ss) > len(cands):
            return []
        opts = list(itertools.permutations(cands, len(ss)))
        per_type.append([dict(zip(ss, o)) for o in opts])
    out = [{}]
    for opts in per_type:
        out = [dict(a, **b) for a in out for b in opts]
        if len(out) > cap:
            raise ValueError(f"too many slot assignments ({len(out)} > {cap}); not supported in compromise-v1")
    return out
