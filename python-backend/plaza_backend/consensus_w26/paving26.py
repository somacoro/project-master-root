"""舗装の測定の区別（pw-paving-v26、分析・評価側だけ。支援の効用・選択・本人役の表示には使わない。未採用）。

面積（数え方が違う 3 つ）
  total    … 敷地の中で地表が舗装のセルの面積（物の下も数える）
  free     … total から、物と、その周りの余地を除いた面積
  usable   … free のうち、幅 6 m の正方形が入る所だけを残し、続いている最大の部分（支援側の surf_paved と同じ測り方）
場所
  south_cover … 南側の帯のうち、舗装の割合。帯は公開の編集語彙にある形 south_path の矩形（通路の独立の領域は公開の場面定義にない。代理）
  toilet_m2   … トイレの建物の外形から TOILET_BAND_M（評価側の既存の設定 3 m）以内で、建物の外の、舗装の面積
経路（面積とは別。面積から歩行可能性や接続を導かない）
  paved_pairs … 舗装の面だけを幅 1.5 m で歩いて互いに行ける出入口の組の数
  toilet_link … トイレの周り（上の範囲）の舗装に、舗装の面だけで、いずれかの出入口から届くか
"""
import numpy as np

from ..consensus_w import scene_w as SW
from ..consensus_w9 import surface9 as SF9
from ..consensus_w13 import measures13 as M13

TOILET_BAND_M, ROUTE_W = 3.0, 1.5
_BAND = {}


def _dist(pts, X, Z):
    d = np.full(X.shape, np.inf)
    for (x1, z1), (x2, z2) in zip(pts, pts[1:] + pts[:1]):
        L = (x2 - x1) ** 2 + (z2 - z1) ** 2
        t = np.clip(((X - x1) * (x2 - x1) + (Z - z1) * (z2 - z1)) / L, 0, 1) if L else 0.0
        d = np.minimum(d, np.hypot(X - x1 - t * (x2 - x1), Z - z1 - t * (z2 - z1)))
    return d


def zones(scene):
    """(南側の帯, トイレの周り)。公開の場面定義から一度だけ決める。敷地の外（用途 outside）は除く。"""
    k = id(scene)
    if k not in _BAND:
        g, init = scene.grid, scene.spec["initial"]["regions"]
        outside = np.zeros(g.X.shape, bool)
        for r in init:
            if r["use"] == "outside":
                outside |= g.poly_mask(SW.shape_poly(r["shape"]))
        pv = next(r for r in init if r["id"] == "R_pave")["variants"]["south_path"]
        strip = g.poly_mask(SW.shape_poly(pv)) & ~outside
        tp = [tuple(p) for p in SW.shape_poly(next(r for r in init if r["use"] == "facility" and "トイレ" in (r.get("labels") or []))["shape"])]
        band = (_dist(tp, g.X, g.Z) <= TOILET_BAND_M) & ~g.poly_mask(tp) & ~outside
        _BAND[k] = (strip, band)
    return _BAND[k]


def _st(state):
    return state if isinstance(state, SW.State) else SW.State.from_json(state)


def measure(scene, state, model=None, routes=True):
    st, g = _st(state), scene.grid
    model = model or SF9.SurfaceModel(scene, annotations=None)
    paved = model.surface_map(st) == SF9.CODE["paved"]
    a = model.area(st, ("paved",))
    strip, band = zones(scene)
    out = {"total": round(a["raw_total"], 2), "free": round(a["free_total"], 2), "usable": round(a["usable"], 2), "south_cover": round(float((paved & strip).sum()) / max(1, int(strip.sum())), 4), "south_m2": round(float((paved & strip).sum()) * g.cell_area, 2),
           "toilet_m2": round(float((paved & band).sum()) * g.cell_area, 2), "toilet_share": round(float((paved & band).sum()) / max(1, int(band.sum())), 4)}
    if routes:
        free = (scene.placeable_mask(st) | SW.Scene.use_mask(scene, st, ("path",))) & ~scene.obstacle_mask(st, 0.0) & paved
        pm = SW.opening_square(free, ROUTE_W, g.c)
        lab, _ = M13.label_components(pm)
        reach = float(M13._settings(scene)["route"]["entry_reach_m"])
        ents = scene.spec["site"].get("entries") or []
        comp = []
        for e in ents:
            near = pm & (np.hypot(g.X - e["x"], g.Z - e["z"]) <= reach)
            comp.append(set(np.unique(lab[near]).tolist()) if near.any() else set())
        tb = set(np.unique(lab[pm & band]).tolist()) if (pm & band).any() else set()
        out["paved_pairs"] = sum(1 for i in range(len(comp)) for j in range(i + 1, len(comp)) if comp[i] & comp[j])
        out["toilet_link"] = bool(tb and any(tb & c for c in comp))
        out["n_entries_on_paving"] = sum(1 for c in comp if c)
    return out
