"""画像抽出器（統制された俯瞰配置図用）: 画像の実画素と公開条件だけから観測を作る。

入力は (画像ファイル, 公開条件) のみ。画像のメタデータ・ファイル名・ケースID・元配置JSONは読まない。
処理:
  1. 画素を公開凡例の色へ分類（最も近い凡例色、距離の上限つき）
  2. 広場の境界線（黒）を画素から検出し、公開寸法 20m×10m との対応で縮尺・原点を求める（公開縮尺と照合）
  3. 物体色の連結成分 → 中心（モーメント）、主軸、前面帯の位置 → yaw、寸法の照合
  4. 樹木等を公開アンカーの位置と照合して ID を付け、アンカー残差を測定誤差の目安にする
  5. 可動物体は種類ごとに観測IDを付け（座標順）、公開在庫の数と照合する
VLM を使わない決定的な計測。任意の自然画像・手描き図の理解ではない（公開凡例に従う統制図に限る）。
"""
import hashlib
import math
from collections import deque

import numpy as np
from PIL import Image

from . import OBS_VERSION, geom
from .spec import OBJECT_COLORS, PALETTE, PLAZA_H, PLAZA_W, assert_public

CLASS_MAX_DIST = 60.0          # 凡例色への最大距離（RGB、0〜441）
MIN_AREA_FRAC = 0.25           # 期待面積に対する最小比（これ未満の成分はノイズとして数える）
DIM_TOL_FRAC = 0.15            # 寸法照合の許容比
ANCHOR_MATCH_M = 0.5           # 公開アンカーとの照合距離
FRONT_MIN_FRAC = 0.30          # 前面帯の期待面積に対する最小比（未満なら前面未確定）
FRONT_ATTACH_PX = 4            # 前面帯を本体へ割り当てる近傍（画素）
CLOSE_PX = 2                   # 本体＋前面帯の閉処理の半径（幅4画素までの隙間を埋める）


def _classify(rgb, names, cols):
    H, W, _ = rgb.shape
    lab = np.full((H, W), -1, dtype=np.int16)
    mind = np.zeros((H, W), dtype=np.float32)
    for r0 in range(0, H, 64):
        blk = rgb[r0:r0 + 64].astype(np.float32)
        d = ((blk[:, :, None, :] - cols[None, None, :, :]) ** 2).sum(-1)
        idx = d.argmin(-1)
        md = np.sqrt(d.min(-1))
        lab[r0:r0 + 64] = np.where(md <= CLASS_MAX_DIST, idx, -1)
        mind[r0:r0 + 64] = md
    return lab, mind


def _legend_palette(spec):
    """公開凡例の色（spec.legend）から分類用の色表を作る。余白の白は凡例外の背景として加える。"""
    lg = spec["legend"]
    pal = {"margin": PALETTE["margin"], "ground": lg["ground"], "grid": lg["grid"], "boundary": lg["boundary"], "outline": lg["outline"],
           "tree": lg["tree"]["fill"], "bench": lg["bench"]["fill"], "stall": lg["stall"]["fill"], "front": lg["bench"]["front_marker"]["color"]}
    names = list(pal)
    return names, np.array([pal[n] for n in names], dtype=np.float32)


def _clusters(idx_counts, thr):
    """閾値を超える連続インデックスの塊（重み付き中心、+0.5 で画素中心）。"""
    out, cur = [], []
    for i, c in enumerate(idx_counts):
        if c >= thr:
            cur.append((i, c))
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    res = []
    for cl in out:
        w = sum(c for _, c in cl)
        res.append({"center": sum((i + 0.5) * c for i, c in cl) / w, "lo": cl[0][0], "hi": cl[-1][0], "weight": int(w)})
    return res


def register(lab, names, spec):
    """境界線（黒）の画素から広場の四辺を求める。公開縮尺は照合に使う（測定値を優先）。"""
    b = lab == names.index("boundary")
    rows, cols = b.sum(1), b.sum(0)
    issues = []
    rc = _clusters(rows, 0.5 * rows.max()) if rows.max() > 0 else []
    cc = _clusters(cols, 0.5 * cols.max()) if cols.max() > 0 else []
    if len(rc) < 2 or len(cc) < 2:
        return None, ["boundary_not_found"]
    v_top, v_bot = rc[0]["center"], rc[-1]["center"]
    u_left, u_right = cc[0]["center"], cc[-1]["center"]
    sx = (u_right - u_left) / PLAZA_W
    sz = (v_bot - v_top) / PLAZA_H
    g = spec["image"]
    exp = g["px_per_m"]
    rel = max(abs(sx - exp), abs(sz - exp)) / exp
    origin_err = math.hypot(u_left - g["origin_px"][0], v_bot - g["origin_px"][1])
    if rel > 0.01:
        issues.append(f"scale_mismatch:{rel:.4f}")
    if origin_err > 2.0:
        issues.append(f"origin_mismatch_px:{origin_err:.2f}")
    return {"u_left": u_left, "u_right": u_right, "v_top": v_top, "v_bottom": v_bot, "px_per_m_x": sx, "px_per_m_z": sz,
            "scale_rel_diff_vs_public": rel, "origin_diff_px_vs_public": origin_err}, issues


def _components(mask):
    """4連結成分。戻り値: [ndarray (N,2) of (row, col)]。"""
    H, W = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    comps = []
    ys, xs = np.nonzero(mask)
    for y0, x0 in zip(ys.tolist(), xs.tolist()):
        if seen[y0, x0]:
            continue
        q = deque([(y0, x0)])
        seen[y0, x0] = True
        pix = []
        while q:
            y, x = q.popleft()
            pix.append((y, x))
            for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= yy < H and 0 <= xx < W and mask[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    q.append((yy, xx))
        comps.append(np.array(pix, dtype=np.int32))
    return comps


def _close(mask, r=1):
    """(2r+1)x(2r+1) の閉処理（幅 2r 以下の隙間を埋める。外形はほぼ変えない）。"""
    p = np.pad(mask, r)
    dil = np.zeros_like(p)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            dil |= np.roll(np.roll(p, dy, 0), dx, 1)
    ero = np.ones_like(p)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            ero &= np.roll(np.roll(dil, dy, 0), dx, 1)
    return ero[r:-r, r:-r] | mask


def _moments(pts):
    """pts: (N,2) of (u, v) 連続座標。中心・共分散の固有値・主軸（画像座標）。"""
    c = pts.mean(0)
    d = pts - c
    cov = d.T @ d / len(pts)
    w, V = np.linalg.eigh(cov)
    return c, w[::-1], V[:, ::-1]


def extract(image_path, spec):
    """画像と公開条件だけから観測（diagram-obs-v1）を作る。"""
    assert_public(spec)
    with open(image_path, "rb") as f:
        raw = f.read()
    img = Image.open(image_path)
    img.load()
    rgb = np.asarray(img.convert("RGB"))       # img.info（メタデータ）は使わない
    names, cols = _legend_palette(spec)
    lab, _ = _classify(rgb, names, cols)
    obs = {"obs_version": OBS_VERSION, "spec_version": spec["spec_version"], "image_sha256": hashlib.sha256(raw).hexdigest(),
           "image_size": [int(rgb.shape[1]), int(rgb.shape[0])], "method": "legend-color segmentation + moments + front band (deterministic)",
           "params": {"class_max_dist": CLASS_MAX_DIST, "min_area_frac": MIN_AREA_FRAC, "dim_tol_frac": DIM_TOL_FRAC,
                      "anchor_match_m": ANCHOR_MATCH_M, "front_min_frac": FRONT_MIN_FRAC,
                      "front_attach_px": FRONT_ATTACH_PX, "close_px": CLOSE_PX},
           "registration": None, "objects": [], "noise_components": 0, "issues": [], "status": "ok"}
    reg, issues = register(lab, names, spec)
    obs["issues"] += issues
    if reg is None:
        obs["status"] = "failed"
        return obs
    obs["registration"] = reg

    def to_world(u, v):
        return (u - reg["u_left"]) / reg["px_per_m_x"], (reg["v_bottom"] - v) / reg["px_per_m_z"]
    s_mean = (reg["px_per_m_x"] + reg["px_per_m_z"]) / 2.0
    H, W = lab.shape
    inner = np.zeros((H, W), dtype=bool)
    m = 4
    inner[int(reg["v_top"]) + m:int(reg["v_bottom"]) - m, int(reg["u_left"]) + m:int(reg["u_right"]) - m] = True
    cls = {n: (lab == names.index(n)) & inner for n in OBJECT_COLORS}
    types = spec["types"]
    dets = []
    # 樹木
    tree_area = math.pi * (types["tree"]["dims_m"]["x"] / 2) ** 2 * s_mean ** 2
    for comp in _components(cls["tree"]):
        if len(comp) < MIN_AREA_FRAC * tree_area:
            obs["noise_components"] += 1
            continue
        dets.append(_analyze_tree(comp, lab.shape, to_world, s_mean, types))
    # ベンチ・露店: 本体色の成分を種にし、前面帯の成分を隣接する本体へ割り当てる
    # （劣化画像では本体と前面帯の境界の混色画素がどちらにも分類されず、帯が別成分になるため。dev で確認した修正）
    body_mask = cls["bench"] | cls["stall"]
    bcomps = _components(body_mask)
    Lb = np.full((H, W), -1, dtype=np.int32)
    for k, c in enumerate(bcomps):
        Lb[c[:, 0], c[:, 1]] = k
    attached = {k: [] for k in range(len(bcomps))}
    R = FRONT_ATTACH_PX
    for fc in _components(cls["front"]):
        votes = {}
        for dy in range(-R, R + 1):
            for dx in range(-R, R + 1):
                yy = np.clip(fc[:, 0] + dy, 0, H - 1)
                xx = np.clip(fc[:, 1] + dx, 0, W - 1)
                labs = Lb[yy, xx]
                for k, n in zip(*np.unique(labs[labs >= 0], return_counts=True)):
                    votes[int(k)] = votes.get(int(k), 0) + int(n)
        if not votes:
            obs["noise_components"] += 1
            continue
        attached[max(votes, key=votes.get)].append(fc)
    for k, bc in enumerate(bcomps):
        ys, xs = bc[:, 0], bc[:, 1]
        nb, ns = int(cls["bench"][ys, xs].sum()), int(cls["stall"][ys, xs].sum())
        t = "bench" if nb >= ns else "stall"
        dm = types[t]["dims_m"]
        exp_area = dm["x"] * dm["z"] * s_mean ** 2
        comp = np.concatenate([bc] + attached[k], 0) if attached[k] else bc
        if len(comp) < MIN_AREA_FRAC * exp_area:
            obs["noise_components"] += 1 + len(attached[k])
            continue
        dets.append(_analyze_rect(comp, cls, t, to_world, s_mean, spec))
    _assign_ids(dets, spec, obs)
    obs["objects"] = dets
    return obs


def _analyze_tree(comp, shape, to_world, s, types):
    y0, x0 = comp.min(0)
    y1, x1 = comp.max(0)
    crop = np.zeros((y1 - y0 + 1, x1 - x0 + 1), dtype=bool)
    crop[comp[:, 0] - y0, comp[:, 1] - x0] = True
    crop = _close(crop)
    yy, xx = np.nonzero(crop)
    pts = np.stack([xx + x0 + 0.5, yy + y0 + 0.5], 1).astype(np.float64)
    c, _, _ = _moments(pts)
    x, z = to_world(*c)
    diam = 2 * math.sqrt(len(pts) / math.pi) / s
    flags = []
    if abs(diam - types["tree"]["dims_m"]["x"]) > DIM_TOL_FRAC * types["tree"]["dims_m"]["x"] + 0.03:
        flags.append("dims_mismatch")
    return {"type": "tree", "pixel": {"centroid_uv": [round(float(c[0]), 3), round(float(c[1]), 3)], "area_px": int(len(pts))},
            "metric": {"x": x, "z": z, "yaw_deg": None, "yaw_axis_deg": None, "front_status": "not_applicable", "diameter_m": round(diam, 4)},
            "flags": flags}


def _analyze_rect(comp, cls, t, to_world, s, spec):
    y0, x0 = comp.min(0)
    y1, x1 = comp.max(0)
    crop = np.zeros((y1 - y0 + 1, x1 - x0 + 1), dtype=bool)
    crop[comp[:, 0] - y0, comp[:, 1] - x0] = True
    crop = _close(np.pad(crop, CLOSE_PX), CLOSE_PX)[CLOSE_PX:-CLOSE_PX, CLOSE_PX:-CLOSE_PX]
    yy, xx = np.nonzero(crop)
    pts = np.stack([xx + x0 + 0.5, yy + y0 + 0.5], 1).astype(np.float64)
    c, lam, V = _moments(pts)
    fy, fx = comp[:, 0], comp[:, 1]
    fmask = cls["front"][fy, fx]
    fpts = np.stack([fx[fmask] + 0.5, fy[fmask] + 0.5], 1).astype(np.float64)
    dm = spec["types"][t]["dims_m"]
    band = spec["legend"][t]["front_marker"]["band_m"]
    exp_front = dm["x"] * band * s * s
    length = math.sqrt(12 * lam[0]) / s
    width = math.sqrt(12 * lam[1]) / s
    flags = []
    x, z = to_world(*c)
    # 寸法の照合（ベンチ: 長辺・短辺。露店: 正方形で主軸が定まらないので面積で照合）
    if t == "bench":
        if abs(length - dm["x"]) > DIM_TOL_FRAC * dm["x"] or abs(width - dm["z"]) > DIM_TOL_FRAC * dm["z"]:
            flags.append("dims_mismatch")
    area_m2 = len(pts) / (s * s)
    if abs(area_m2 - dm["x"] * dm["z"]) > 2 * DIM_TOL_FRAC * dm["x"] * dm["z"]:
        flags.append("area_mismatch")
        if area_m2 > 1.6 * dm["x"] * dm["z"]:
            flags.append("possible_merged_objects")
    front_ok = len(fpts) >= FRONT_MIN_FRAC * exp_front
    fc = fpts.mean(0) if len(fpts) else None
    yaw = axis = None
    if t == "bench":
        # 主軸（長辺）に垂直な方向が前後軸。画像の (du, dv) -> 世界 (dx, dz) = (du, -dv)
        lu, lv = V[0, 0], V[1, 0]
        nx, nz = lv, lu              # 長辺（世界で (lu, -lv)）に垂直な方向。前後どちらかは前面帯で決める
        axis = float(geom.bearing_deg(nx, nz)) % 180.0
        if front_ok:
            dx, dz = (fc[0] - c[0]), -(fc[1] - c[1])
            if nx * dx + nz * dz < 0:
                nx, nz = -nx, -nz
            yaw = float(geom.bearing_deg(nx, nz))
            # 前面帯の方向と主軸の整合
            if abs(geom.wrap180(float(geom.bearing_deg(dx, dz)) - yaw)) > 20:
                flags.append("front_band_inconsistent")
    else:
        if front_ok:
            dx, dz = (fc[0] - c[0]), -(fc[1] - c[1])
            yaw = float(geom.bearing_deg(dx, dz))
            axis = yaw % 180.0
    status = "resolved" if yaw is not None else "unresolved"
    if not front_ok:
        flags.append("front_unresolved")
    return {"type": t, "pixel": {"centroid_uv": [round(float(c[0]), 3), round(float(c[1]), 3)], "area_px": int(len(pts)),
                                 "front_centroid_uv": None if fc is None else [round(float(fc[0]), 3), round(float(fc[1]), 3)],
                                 "front_area_px": int(len(fpts))},
            "metric": {"x": x, "z": z, "yaw_deg": yaw, "yaw_axis_deg": axis, "front_status": status,
                       "length_m": round(length, 4), "width_m": round(width, 4), "area_m2": round(area_m2, 4)},
            "flags": flags}


def _assign_ids(dets, spec, obs):
    """公開アンカーとの照合（ID付与）、在庫との照合、可動物体の観測ID。正解は読まない。"""
    anchors = spec["fixed_anchors"]
    used = set()
    residuals = []
    for a in anchors:
        best, bd = None, None
        for i, dd in enumerate(dets):
            if i in used or dd["type"] != a["type"]:
                continue
            d = math.hypot(dd["metric"]["x"] - a["x"], dd["metric"]["z"] - a["z"])
            if d <= ANCHOR_MATCH_M and (bd is None or d < bd):
                best, bd = i, d
        if best is None:
            obs["issues"].append(f"anchor_not_found:{a['id']}")
            continue
        used.add(best)
        dd = dets[best]
        dd.update({"obs_id": a["id"], "role": "anchor", "anchor_residual_m": round(bd, 4)})
        residuals.append(bd)
    rms = math.sqrt(sum(r * r for r in residuals) / len(residuals)) if residuals else None
    obs["anchor_residual_rms_m"] = None if rms is None else round(rms, 4)
    px = 1.0 / spec["image"]["px_per_m"]
    pos_unc = max(rms or 0.0, 0.5 * px)
    inv = {i["type"]: i for i in spec["movable_inventory"]}
    by_type = {}
    for i, dd in enumerate(dets):
        if i in used:
            continue
        by_type.setdefault(dd["type"], []).append(dd)
    for t, lst in by_type.items():
        lst.sort(key=lambda d: (round(d["metric"]["x"], 1), round(d["metric"]["z"], 1)))
        it = inv.get(t)
        if it is None:
            obs["issues"].append(f"unexpected_type:{t}:{len(lst)}")
            for k, dd in enumerate(lst, 1):
                dd.update({"obs_id": f"unexpected_{t}#{k}", "role": "unexpected"})
            continue
        if len(lst) != it["count"]:
            obs["issues"].append(f"count_mismatch:{t}:expected={it['count']}:detected={len(lst)}")
        ids = it.get("ids") or []
        for k, dd in enumerate(lst, 1):
            oid = ids[0] if (len(ids) == 1 and len(lst) == 1) else f"{t}#{k}"
            dd.update({"obs_id": oid, "role": "movable"})
    for t, it in inv.items():
        if t not in by_type and it["count"] > 0:
            obs["issues"].append(f"count_mismatch:{t}:expected={it['count']}:detected=0")
    for dd in dets:
        L = max(dd["metric"].get("length_m") or 0.0, 0.5)
        dd["uncertainty"] = {"pos_m": round(pos_unc, 4),
                             "yaw_deg": None if dd["metric"]["yaw_deg"] is None and dd["metric"]["yaw_axis_deg"] is None
                             else round(math.degrees(math.atan2(1.0 * px * 1.0, L / 2)), 3)}
        for k in ("x", "z", "yaw_deg", "yaw_axis_deg"):
            if dd["metric"].get(k) is not None:
                dd["metric"][k] = round(float(dd["metric"][k]), 4)
    dets.sort(key=lambda d: (d["role"] != "anchor", d["obs_id"]))
