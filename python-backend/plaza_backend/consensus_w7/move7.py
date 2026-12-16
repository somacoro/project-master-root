"""個別のベンチの特定と、移動の診断（pw-move-diagnostic-v1、開発版）。公開の場面定義と公開の配置だけを使う。

1. resolve_object … 発話の物体の呼び名（「南西の階段そばのベンチ」「ベンチ3」）から、対象のベンチを決める。
     番号つきの呼び名は、その番号のベンチ。目印（場面定義の出入口・階段の名前と座標）の近さで述べた呼び名は、目印から最も近いベンチ。
     2 番目に近いベンチとの距離の差が margin_m 未満なら一意としない（margin_m は研究者の設定で、本人の条件ではない）
2. destination_of  … 証拠の範囲の欄と span から、移動先の言い方（場所の語・向き・芝生の縁）を取り出す（記録用。向きだけを操作目標に使う）
3. diagnostics     … 候補 1 件について、対象が動いたか／述べた向きへ動いたか／芝生の西の縁に近づいたか／東西の木の近くの席／南の席／芝生の周りの空き を別々に判定する。
     芝生の周りの空きは「幅 w の正方形が通れるセルの帯が、芝生を一周してつながるか」で数える（w と帯の幅は研究者の設定）。
     場面に通路の領域がない時は「既存通路の保持」ではなく「周囲の空きの確認」であり、園路の生成はしない
"""
import math
import re
import unicodedata

import numpy as np

from ..consensus_w import scene_w as SW
from . import MOVE7_VERSION

MARGIN_M = 2.0
NEAR_MAX_M = 5.0          # 「そば」と読む距離の上限（研究者の設定。事前の検証条件にはなく、実装時に足した。r2B の対象は 0.9 m で、結果は変わらない）
REGION_NOUN = re.compile(r"芝生|縁|木|並木|入口|出入口|階段|トイレ|広場|ベンチ")
NEAR_WORDS = re.compile(r"そば|近く|脇|横|前|すぐ|付近|ところ|手前")
DIR_AXIS = {"西": ("x", -1), "東": ("x", 1), "南": ("z", -1), "北": ("z", 1)}


def _nfkc(s):
    return unicodedata.normalize("NFKC", s or "")


def landmarks(spec):
    """公開の場面定義にある、座標つきの目印（出入口・階段）。名前の括弧の中の語も鍵にする。"""
    out = []
    for e in spec["site"].get("entries") or []:
        name = e["name"]
        keys = []
        m = re.match(r"^(.*?)（(.*?)）$", name)
        if m:
            inner = re.sub(r"側$", "", m.group(2))
            if len(inner) >= 2:
                keys.append(inner)
        elif len(name) >= 3:
            keys.append(name)
        out.append({"name": name, "x": e["x"], "z": e["z"], "keys": keys})
    return out


def benches(state_json):
    return sorted(((o["id"], o["x"], o["z"]) for o in (state_json or {}).get("objects") or [] if o.get("type") == "bench"), key=lambda t: t[0])


def resolve_object(spec, state_json, object_id_text, margin_m=MARGIN_M, near_max_m=NEAR_MAX_M):
    text = _nfkc(object_id_text)
    bs = benches(state_json)
    if not text or not bs:
        return {"unique": False, "how": "no_text_or_no_bench", "version": MOVE7_VERSION}
    m = re.search(r"(?:ベンチ|bench)\s*#?\s*(\d+)|(\d+)\s*番(?:の|目の)?(?:ベンチ)", text, flags=re.I)
    if m:
        oid = f"bench#{int(m.group(1) or m.group(2))}"
        hit = next((b for b in bs if b[0] == oid), None)
        ok = hit is not None
        return {"unique": ok, "object_id": oid if ok else None, "position": {"x": hit[1], "z": hit[2]} if ok else None,
                "how": "numbered_label" if ok else "numbered_label_not_in_layout", "version": MOVE7_VERSION}
    hits = [lm for lm in landmarks(spec) if any(k and k in text for k in lm["keys"])]
    if len(hits) != 1 or not NEAR_WORDS.search(text):
        return {"unique": False, "how": "landmark_not_identified" if len(hits) != 1 else "no_proximity_word", "landmarks_matched": [h["name"] for h in hits], "version": MOVE7_VERSION}
    lm = hits[0]
    ds = sorted((round(math.hypot(x - lm["x"], z - lm["z"]), 3), oid) for oid, x, z in bs)
    d1, oid = ds[0]
    d2 = ds[1][0] if len(ds) > 1 else None
    if d1 > near_max_m:
        return {"unique": False, "how": "no_bench_near_landmark", "landmark": lm["name"], "nearest_m": d1, "near_max_m": near_max_m, "version": MOVE7_VERSION}
    unique = d2 is None or d2 - d1 >= margin_m - 1e-9
    pos = next({"x": x, "z": z} for o, x, z in bs if o == oid)
    return {"unique": unique, "object_id": oid if unique else None, "position": pos if unique else None, "how": "nearest_to_landmark", "landmark": lm["name"], "nearest_m": d1, "second_m": d2, "margin_m": margin_m,
            "margin_note": "2 番目との距離の差の下限は研究者の設定", "ranking": ds[:4], "version": MOVE7_VERSION}


def destination_of(it):
    sc = it.get("scope") or {}
    text = _nfkc(" ".join(str(x) for x in ([sc.get("text")] + list(sc.get("labels") or []) + [it.get("span")]) if x))
    span = _nfkc(it.get("span"))
    m = re.search(r"(?:を|は)[^。]*?((?:[東西南北]|芝生|木|並木)[^。]*?)(?:へ|に)(?:沿って)?(?:移|置|動|寄せ)", span)
    dest_text = sc.get("text") or (m.group(1) if m else None)        # I′ が取り出した場所の言い方を先に使う。なければ span から読む
    dt = _nfkc(dest_text)
    dirs = [d for d in "西東南北" if dt and d in dt]
    side = dirs[0] if len(dirs) == 1 else None
    is_region = bool(dt and REGION_NOUN.search(dt))
    # 「西へ」（向き）と「芝生の西の縁へ」（移動先の場所。西は場所の側で、動く向きではない）を分ける。向きとして鍵に使うのは前者だけ
    return {"scope_type": sc.get("type"), "labels": list(sc.get("labels") or []), "text": dest_text, "kind": "region" if is_region else "direction" if side else None, "side": side,
            "toward": side if (side and not is_region) else None,
            "lawn_edge": bool(dt and re.search(r"芝生の.*縁|縁", dt)), "near_tree": bool(dt and re.search(r"木", dt)),
            "passage_condition": bool(re.search(r"通り道|通路|一周", text))}


# ------------------------------------------------------------------ 幾何
def _lawn_region(state):
    regs = [r for r in state.regions.values() if r["use"] == "lawn"]
    return regs[0] if len(regs) == 1 else None


def _seg_dist(px, pz, a, b):
    ax, az, bx, bz = a[0], a[1], b[0], b[1]
    dx, dz = bx - ax, bz - az
    L2 = dx * dx + dz * dz
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / L2))
    return math.hypot(px - (ax + t * dx), pz - (az + t * dz))


def lawn_edge_distance(state, x, z, side="西"):
    """点から、芝生（現在の形）の side 側の縁までの距離。縁は、外接矩形の中心より side 側に中点がある辺。芝生がなければ None。"""
    r = _lawn_region(state)
    if r is None or SW.shape_area(r["shape"]) <= 0:
        return None
    poly = SW.shape_poly(r["shape"])
    xs, zs = [p[0] for p in poly], [p[1] for p in poly]
    cx, cz = (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2
    ax, sg = DIR_AXIS[side]
    segs = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        v = (mid[0] - cx) if ax == "x" else (mid[1] - cz)
        if v * sg > 1e-9:
            segs.append((a, b))
    if not segs:
        return None
    return round(min(_seg_dist(x, z, a, b) for a, b in segs), 3)


def _dilate(mask, n):
    out = mask.copy()
    for _ in range(n):
        m = out.copy()
        m[1:, :] |= out[:-1, :]
        m[:-1, :] |= out[1:, :]
        m[:, 1:] |= out[:, :-1]
        m[:, :-1] |= out[:, 1:]
        out = m
    return out


def loop_clear(scene, state, width_m, band_m=4.0):
    """芝生の周りを、幅 width_m の正方形が通れる空きが一周してつながるか。芝生がなければ None。戻り値: {clear, n_walk_cells, cut_cells}。
    空き＝物体を置ける面（敷地内で、除外する用途・通路・植栽でない）から、芝生と物体（余裕なしの外形）を除いたもの。
    帯（芝生の外側 band_m 以内）の中で、通れないセルが芝生の縁から帯の外側（または敷地の端）まで 8 近傍でつながれば、一周はできない。"""
    r = _lawn_region(state)
    if r is None or SW.shape_area(r["shape"]) <= 0:
        return None
    g = scene.grid
    lawn = scene.grid.poly_mask(SW.shape_poly(r["shape"]))
    if not lawn.any():
        return None
    free = scene.placeable_mask(state) & ~lawn & ~scene.obstacle_mask(state, 0.0)
    walk = SW.opening_square(free, width_m, g.c)
    n = max(int(round(band_m / g.c)), 1)
    band = _dilate(lawn, n) & ~lawn
    blocked = band & ~walk
    inner = _dilate(lawn, 1) & blocked
    outer_ring = _dilate(lawn | band, 1) & ~(lawn | band)
    nz, nx = lawn.shape
    seen = inner.copy()
    stack = list(zip(*np.nonzero(inner)))
    reached = False
    while stack:
        j, i = stack.pop()
        if j in (0, nz - 1) or i in (0, nx - 1):
            reached = True
            break
        for dj in (-1, 0, 1):
            for di in (-1, 0, 1):
                u, v = j + dj, i + di
                if (dj or di) and 0 <= u < nz and 0 <= v < nx:
                    if outer_ring[u, v] and not walk[u, v]:
                        reached = True
                    if blocked[u, v] and not seen[u, v]:
                        seen[u, v] = True
                        stack.append((u, v))
        if reached:
            break
    return {"clear": not reached, "width_m": width_m, "band_m": band_m, "n_walk_cells_in_band": int((walk & band).sum()), "n_blocked_cells_in_band": int(blocked.sum())}


def moved_to(cand, object_id):
    for o in cand["ops"]:
        if o["op"] == "move_object" and o.get("id") == object_id:
            return {"x": o["x"], "z": o["z"], "slot": o.get("slot")}
    return None


def diagnostics(scene, ev, base_cand, cand, object_id, toward="西", edge_side="西", widths=(1.0, 1.5, 2.0), band_m=4.0, with_passage=True):
    """候補 1 件の移動の診断。ev は評価器（範囲つきの値）。戻り値の各項目は別々の判定で、まとめた合否は作らない。"""
    b_state = SW.State.from_json(base_cand["state"])
    c_state = SW.State.from_json(cand["state"])
    b0 = b_state.objects.get(object_id)
    mv = moved_to(cand, object_id)
    out = {"object_id": object_id, "moved": mv is not None}
    if b0 is None:
        return dict(out, error="object_not_in_base")
    nx_, nz_ = (mv["x"], mv["z"]) if mv else (b0["x"], b0["z"])
    ax, sg = DIR_AXIS[toward] if toward else (None, 0)
    delta = ((nx_ - b0["x"]) if ax == "x" else (nz_ - b0["z"])) if ax else None
    d0 = lawn_edge_distance(c_state, b0["x"], b0["z"], edge_side)
    d1 = lawn_edge_distance(c_state, nx_, nz_, edge_side)
    rv = ev.rv
    south_b = sum(r["x"] is not None and (3 if r["counted"] else 0) for r in rv.seats_detail(base_cand, "南")[1] if r["id"] != object_id)
    south_c = sum(r["x"] is not None and (3 if r["counted"] else 0) for r in rv.seats_detail(cand, "南")[1] if r["id"] != object_id)
    rest = {lab: {"base": ev.value(base_cand, "rest_seats", {"kind": "geographic", "label": lab}), "cand": ev.value(cand, "rest_seats", {"kind": "geographic", "label": lab})} for lab in ("東", "西")}
    out.update({"to": mv, "from": {"x": b0["x"], "z": b0["z"], "slot": b0.get("slot")}, "move_distance_m": round(math.hypot(nx_ - b0["x"], nz_ - b0["z"]), 3),
                "toward": toward, "toward_delta_m": None if delta is None else round(delta, 3), "moved_toward": bool(mv is not None and delta is not None and delta * sg > 1e-9),
                "lawn_edge_side": edge_side, "lawn_edge_distance_before_m": d0, "lawn_edge_distance_after_m": d1,
                "closer_to_lawn_edge": bool(mv is not None and d0 is not None and d1 is not None and d1 < d0 - 1e-9),
                "rest_seats": rest, "rest_kept": all(v["cand"] is not None and v["cand"] >= v["base"] - 1e-9 for v in rest.values()),
                "south_seats_other_benches": {"base": south_b, "cand": south_c}, "south_kept": south_c >= south_b,
                "target_available_after": not any(k == object_id for k in (cand["features"].get("benches_unavailable") or {}))})
    if with_passage:
        out["passage"] = {str(w): loop_clear(scene, c_state, w, band_m) for w in widths}
        out["passage_base"] = {str(w): loop_clear(scene, b_state, w, band_m) for w in widths}
    return out
