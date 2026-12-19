"""幅を持つ出入口間の接続と、芝生の周回の判定（pw-paths-v1、開発版・未採用）。公開の場面定義と公開の配置だけを使う。

二つを別の評価にする。
  接続（connect）… 出入口 a・b の間を、幅 w の正方形が通れる面の上でつなげるか。
      通れる面＝敷地内で、除外する用途（敷地の外・施設）・植栽でなく、物体の外形（余白 0）でもないセル。通路の用途の領域は通れる。
      芝生は、主条件では通れない面（lawn_walkable=False）、対照では通れる面とする。
      幅 w の正方形の開口（scene_w.opening_square）を通した後の面で、4 近傍の連結成分を取り、出入口の点から entry_reach_m 以内の成分に出入口を割り当てる。
  周回（loop）  … 芝生の周りを幅 w で一周できるか（consensus_w7.move7.loop_clear。帯は芝生の外側 band_m）。
近似と限界: 0.5 m の格子でセル中心を判定する。斜めの狭い隙間は正方形の開口で近似するので、実際より通りにくく判定されることがある。出入口は場面定義の点で、開口の幅は持たない。
  高低差・階段・舗装の種類・人の流れは見ない。芝生がない配置では周回は判定しない（None）。
基準案との比較（status_vs_base）: 達成／改善（つながる出入口の組が増えた）／変化なし（未達のまま）／悪化。基準案で未達の時、悪化させなかったことを達成に数えない。
"""
import itertools
import math

import numpy as np

from ..consensus_w import scene_w as SW
from ..consensus_w7 import move7 as M7

PATHS11_VERSION = "pw-paths-v1"
SETTINGS = {"width_m": 1.5, "width_sensitivity_m": (1.0, 2.0), "band_m": 4.0, "entry_reach_m": 2.0, "note": "研究者の設定。幅は v9・v10 の診断の中央値"}


def walk_mask(scene, state, width_m, lawn_walkable=False):
    """幅 width_m の正方形が通れるセル。"""
    g = scene.grid
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    inside = scene.placeable_mask(st) | SW.Scene.use_mask(scene, st, ("path",))
    free = inside & ~scene.obstacle_mask(st, 0.0)
    if not lawn_walkable:
        for r in st.regions.values():
            if r["use"] == "lawn" and SW.shape_area(r["shape"]) > 0:
                free = free & ~g.poly_mask(SW.shape_poly(r["shape"]))
    return SW.opening_square(free, width_m, g.c)


def components(mask):
    """4 近傍の連結成分のラベル（0＝通れない）。"""
    lab = np.zeros(mask.shape, dtype=np.int32)
    n = 0
    nz, nx = mask.shape
    for j0, i0 in zip(*np.nonzero(mask)):
        if lab[j0, i0]:
            continue
        n += 1
        lab[j0, i0] = n
        stack = [(j0, i0)]
        while stack:
            j, i = stack.pop()
            for u, v in ((j + 1, i), (j - 1, i), (j, i + 1), (j, i - 1)):
                if 0 <= u < nz and 0 <= v < nx and mask[u, v] and not lab[u, v]:
                    lab[u, v] = n
                    stack.append((u, v))
    return lab, n


def connect_grid(free, X, Z, cell_m, entries, width_m, entry_reach_m):
    """格子の上の接続の判定（場面によらない部分）。free＝通れるセル（幅の条件を通す前）、X・Z＝セル中心の座標、entries＝[{name, x, z}]。"""
    m = SW.opening_square(free, width_m, cell_m)
    lab, n = components(m)
    comp = {}
    for e in entries:
        d = np.hypot(X - e["x"], Z - e["z"])
        near = (d <= entry_reach_m + 1e-9) & (lab > 0)
        if not near.any():
            comp[e["name"]] = None
            continue
        jj, ii = np.nonzero(near)
        comp[e["name"]] = int(lab[jj[int(np.argmin(d[jj, ii]))], ii[int(np.argmin(d[jj, ii]))]])
    pairs = {f"{a}|{b}": comp[a] is not None and comp[a] == comp[b] for a, b in itertools.combinations([e["name"] for e in entries], 2)}
    nc = sum(1 for v in pairs.values() if v)
    return {"width_m": float(width_m), "entries": comp, "pairs": pairs, "n_pairs": len(pairs), "n_connected": nc, "all_connected": bool(pairs) and nc == len(pairs), "n_components": int(n),
            "entries_unreachable": sorted(k for k, v in comp.items() if v is None), "walk_cells": int(m.sum())}


def connect(scene, state, width_m=None, lawn_walkable=False, entries=None, entry_reach_m=None):
    """出入口の組ごとの接続。戻り値: {entries: {名前: 成分 or None}, pairs: {"a|b": bool}, n_pairs, n_connected, all_connected, n_components}。"""
    w = SETTINGS["width_m"] if width_m is None else float(width_m)
    reach = SETTINGS["entry_reach_m"] if entry_reach_m is None else float(entry_reach_m)
    ents = entries if entries is not None else (scene.spec["site"].get("entries") or [])
    m = walk_mask(scene, state, w, lawn_walkable)
    lab, n = components(m)
    g = scene.grid
    comp = {}
    for e in ents:
        d = np.hypot(g.X - e["x"], g.Z - e["z"])
        near = (d <= reach + 1e-9) & (lab > 0)
        if not near.any():
            comp[e["name"]] = None
            continue
        jj, ii = np.nonzero(near)
        k = int(np.argmin(d[jj, ii]))
        comp[e["name"]] = int(lab[jj[k], ii[k]])
    pairs = {}
    for a, b in itertools.combinations([e["name"] for e in ents], 2):
        pairs[f"{a}|{b}"] = comp[a] is not None and comp[a] == comp[b]
    nc = sum(1 for v in pairs.values() if v)
    return {"width_m": w, "lawn_walkable": bool(lawn_walkable), "entries": comp, "pairs": pairs, "n_pairs": len(pairs), "n_connected": nc, "all_connected": bool(pairs) and nc == len(pairs),
            "n_components": int(n), "entries_unreachable": sorted(k for k, v in comp.items() if v is None), "walk_area_m2": round(float(m.sum()) * g.cell_area, 2)}


def loop(scene, state, width_m=None, band_m=None):
    """芝生の周りを一周できるか（芝生がなければ None）。"""
    w = SETTINGS["width_m"] if width_m is None else float(width_m)
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    r = M7.loop_clear(scene, st, w, SETTINGS["band_m"] if band_m is None else band_m)
    return None if r is None else dict(r, width_m=w)


def evaluate(scene, state, width_m=None, lawn_walkable=False):
    c = connect(scene, state, width_m, lawn_walkable)
    lp = loop(scene, state, width_m)
    return {"connect": c, "loop": lp, "loop_clear": None if lp is None else bool(lp["clear"]), "version": PATHS11_VERSION}


def status_vs_base(base, cand):
    """基準案と候補の比較（接続と周回を別々に）。"""
    def conn(b, c):
        if c["all_connected"]:
            return "achieved" if not b["all_connected"] else "kept_achieved"
        if c["n_connected"] > b["n_connected"]:
            return "improved_not_achieved"
        if c["n_connected"] < b["n_connected"]:
            return "worsened"
        return "unchanged_unmet"

    def lp(b, c):
        if c is None:
            return "not_applicable_no_lawn"
        if c:
            return "achieved" if not b else "kept_achieved"
        return "worsened" if b else "unchanged_unmet"
    return {"connect": conn(base["connect"], cand["connect"]), "loop": lp(base["loop_clear"], cand["loop_clear"]),
            "note": "unchanged_unmet は、基準案で未達のものが未達のままであること。達成には数えない"}
