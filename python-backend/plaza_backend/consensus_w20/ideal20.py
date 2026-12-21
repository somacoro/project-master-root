"""理想配置との差の補助指標（pw-ideal-v20、開発版・未採用。評価側だけで使う）。支援側（pipeline20・support20・runner20）からは読まない。

既存の定義（consensus_pub.evaluate_pub、段階 A・物体数固定）: 同種の物体をハンガリアン法で対応付けた位置の差（平均・最大 m）。本人別。
ここでは、段階 B（物体の追加・撤去、領域の形の変更）にも出せるよう、単位の違う量を合算せず、次の 4 つを別々に出す:
  D1 同種の物体の位置の差（m）: 種類ごとに、ID を無視して位置の差の合計が最小になる対応（consensus.assign._solve_rect。既存と同じ解法）
  D2 対応しない物体の数（個、種類別）: 参照にだけある／配置にだけある
  D3 領域の面積と重なり（m2・比、用途別）: 参照の面積・配置の面積・共通部分・IoU（0.1 m の格子で数える。面積は多角形の式）
  D4 関係（項目ごと）: 測定器の関係の項目の、参照と配置の値と一致
合計の距離・対応しない物体への罰則・異なる単位の合算・主指標は置かない（判断事項）。
参照（ref）は評価側の理想配置（本人の理想図を評価側で配置に表したもの）。今回は班の資料に物体・座標の配置がなく、作らない（新しい理想図の生成に当たる）。
"""
import math

import numpy as np

from ..consensus.assign import _solve_rect
from ..consensus_w import scene_w as SW

CELL = 0.1
SITE = (0.0, 0.0, 42.5, 41.5)
REL_ITEMS20 = (("seats_near_any_tree", None), ("covered_seats", None), ("stage_center_link", "北"), ("route_center_through", None))


def _regions(state, use):
    rs = state.get("regions") or []
    if use == "lawn":
        sel = [r for r in rs if r.get("use") == "lawn"]
    elif use == "paved":
        sel = [r for r in rs if r.get("surface") == "paved"]
    else:
        raise ValueError(use)
    return [r for r in sel if r.get("shape") and SW.shape_area(r["shape"]) > 0]


def _grid():
    x0, z0, x1, z1 = SITE
    xs = np.arange(x0 + CELL / 2, x1, CELL)
    zs = np.arange(z0 + CELL / 2, z1, CELL)
    return np.meshgrid(xs, zs)


def _mask(poly, X, Z):
    m = np.zeros(X.shape, dtype=bool)
    n = len(poly)
    for i in range(n):
        (xa, za), (xb, zb) = poly[i], poly[(i + 1) % n]
        cond = (za > Z) != (zb > Z)
        with np.errstate(divide="ignore", invalid="ignore"):
            xin = (xb - xa) * (Z - za) / (zb - za) + xa
        m ^= cond & (X < xin)
    return m


def region_overlap(ref, lay, use):
    X, Z = _grid()
    def mk(st):  # noqa: E306
        m = np.zeros(X.shape, dtype=bool)
        for r in _regions(st, use):
            m |= _mask(SW.shape_poly(r["shape"]), X, Z)
        return m
    a, b = mk(ref), mk(lay)
    ca = CELL * CELL
    inter, union = float((a & b).sum() * ca), float((a | b).sum() * ca)
    return {"use": use, "area_ref_m2": round(sum(SW.shape_area(r["shape"]) for r in _regions(ref, use)), 3), "area_layout_m2": round(sum(SW.shape_area(r["shape"]) for r in _regions(lay, use)), 3),
            "area_ref_grid_m2": round(float(a.sum() * ca), 3), "area_layout_grid_m2": round(float(b.sum() * ca), 3), "intersection_grid_m2": round(inter, 3),
            "iou": None if union == 0 else round(inter / union, 4), "cell_m": CELL}


def object_diff(ref, lay):
    types = sorted({o["type"] for o in ref["objects"]} | {o["type"] for o in lay["objects"]})
    out = {}
    for t in types:
        T = [o for o in ref["objects"] if o["type"] == t]
        P = [o for o in lay["objects"] if o["type"] == t]
        C = [[math.hypot(a["x"] - b["x"], a["z"] - b["z"]) for b in P] for a in T]
        sol, tot = _solve_rect(C) if T and P else ([], 0.0)
        errs = [C[i][j] for i, j in sol]
        out[t] = {"n_ref": len(T), "n_layout": len(P), "n_matched": len(sol), "pos_err_mean_m": round(sum(errs) / len(errs), 4) if errs else None, "pos_err_max_m": round(max(errs), 4) if errs else None,
                  "ref_only": len(T) - len(sol), "layout_only": len(P) - len(sol), "pairs": [[T[i]["id"], P[j]["id"], round(C[i][j], 4)] for i, j in sol]}
    return out


def relations(measurer, ref, lay, strip=None):
    out = []
    for it, sc in REL_ITEMS20:
        def val(st):  # noqa: E306
            try:
                return measurer.value(strip(st) if strip else st, it, sc)
            except Exception as e:  # noqa: BLE001
                return f"unmeasurable:{type(e).__name__}"
        a, b = val(ref), val(lay)
        num = all(isinstance(v, (int, float)) for v in (a, b))
        out.append({"item": it, "scope": sc, "ref": a, "layout": b, "same": (abs(a - b) <= 1e-9) if num else None})
    return out


def ideal_diff20(ref, lay, measurer=None, strip=None):
    """参照（評価側の理想配置）と配置の差の 4 つの欄。合算しない。"""
    out = {"D1_D2_objects": object_diff(ref, lay), "D3_regions": [region_overlap(ref, lay, u) for u in ("lawn", "paved")],
           "not_combined": "m・m2・個数・関係を合算しない。対応しない物体への罰則を置かない"}
    if measurer is not None:
        out["D4_relations"] = relations(measurer, ref, lay, strip)
    return out


IDEAL20_VERSION = "pw-ideal-v20"
