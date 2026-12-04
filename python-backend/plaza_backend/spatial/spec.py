"""公開条件（diagram-spec-v1）: 画像サイズ・視点・縮尺・原点・座標軸・凡例・寸法・固定基準物・在庫。

公開条件は画像抽出器・再構成器へ渡してよい情報だけを持つ。可動物体の座標・yaw・ケースIDは入れない。
固定基準物（アンカー）は位置が公開された物体（例: 既存の樹木）であり、統制した入力条件として明示する。
"""
import copy
import json

from ..config import BACKEND_ROOT
from . import SPEC_VERSION

PLAZA_W, PLAZA_H = 20.0, 10.0
RENDER = {"px_per_m": 80, "margin_px": 40, "supersample": 4, "boundary_width_px": 4, "outline_width_px": 1.5}

# 凡例の色（RGB）。物体の識別は「統制された配置図」の公開凡例による。
PALETTE = {
    "margin": (255, 255, 255),
    "ground": (233, 230, 223),
    "grid": (214, 210, 200),
    "boundary": (0, 0, 0),
    "outline": (80, 80, 80),
    "tree": (46, 139, 58),
    "bench": (200, 120, 42),
    "stall": (210, 60, 60),
    "front": (31, 63, 191),
}
OBJECT_COLORS = ("tree", "bench", "stall", "front")

LEGEND = {
    "tree": {"fill": PALETTE["tree"], "shape": "circle of diameter dims.x", "front_marker": None,
             "note": "回転対称の記号として描く（向きは描かない）"},
    "bench": {"fill": PALETTE["bench"], "shape": "rectangle dims.x × dims.z rotated by yaw",
              "front_marker": {"color": PALETTE["front"], "band_m": 0.16, "where": "ローカル +z 側（前面）の長辺に沿った帯"}},
    "stall": {"fill": PALETTE["stall"], "shape": "rectangle dims.x × dims.z rotated by yaw",
              "front_marker": {"color": PALETTE["front"], "band_m": 0.30, "where": "ローカル +z 側（前面＝売り場側）の辺に沿った帯"}},
    "outline": PALETTE["outline"], "boundary": PALETTE["boundary"], "ground": PALETTE["ground"], "grid": PALETTE["grid"],
}

CONVENTIONS = {
    "coordinate_system": "plaza plane x/z [m]; +x = east = image right; +z = north = image up; origin = plaza south-west corner",
    "bearing_def": "direction from reference to subject; 0 deg = north (+z), 90 deg = east (+x), clockwise seen from above; range [0,360)",
    "yaw_def": "object's own front (local +z) direction; yaw 0 = front faces +z (north), 90 = +x (east); same sense as bearing",
    "local_direction_def": "angle of subject seen from reference, measured clockwise from reference's front; 0 front, 90 right, 180 behind, 270 left",
    "distance_def": "center-to-center Euclidean distance on the x/z plane [m] (surface distance is not used in v1)",
    "front_marker_rule": "benches/stalls are drawn with a front band; an object drawn WITHOUT a band has an unknown front "
                         "(its yaw is only known modulo 180 deg and must stay unresolved)",
}


def catalog_types():
    cat = json.loads((BACKEND_ROOT / "config" / "catalog.json").read_text(encoding="utf-8"))
    return {t: {"display_name": v["display_name"], "dims_m": dict(v["dimensions_m"])} for t, v in cat["types"].items()}


def image_geometry(render=None):
    r = dict(RENDER, **(render or {}))
    s, m = r["px_per_m"], r["margin_px"]
    return {"width_px": int(PLAZA_W * s + 2 * m), "height_px": int(PLAZA_H * s + 2 * m), "px_per_m": s, "margin_px": m,
            "view": "orthographic top-down (fixed)",
            "origin_px": [m, int(PLAZA_H * s + m)],
            "pixel_convention": "pixel (i,j) covers continuous coords [i,i+1)x[j,j+1); u = margin + x*px_per_m, v = margin + (10 - z)*px_per_m",
            "axes_in_image": {"+x": "right", "+z": "up"}}


def build_public_spec(anchors, inventory, render=None):
    """anchors: [{id,type,x,z,yaw_deg}]（公開位置）、inventory: [{type,count,interchangeable,ids?}]。"""
    types = catalog_types()
    anchors = copy.deepcopy(anchors)
    axes = [{"id": "plaza_ns_center", "kind": "line_x", "value": PLAZA_W / 2, "label": "広場の南北中心線"},
            {"id": "plaza_ew_center", "kind": "line_z", "value": PLAZA_H / 2, "label": "広場の東西中心線"}]
    for a in anchors:
        axes.append({"id": f"{a['id']}_ns", "kind": "line_x", "value": a["x"], "label": f"{a['id']}を通る南北線"})
        axes.append({"id": f"{a['id']}_ew", "kind": "line_z", "value": a["z"], "label": f"{a['id']}を通る東西線"})
    points = [{"id": "plaza_center", "x": PLAZA_W / 2, "z": PLAZA_H / 2, "label": "広場中心"}]
    return {
        "spec_version": SPEC_VERSION,
        "image": image_geometry(render),
        "conventions": CONVENTIONS,
        "plaza": {"boundary": [[0, 0], [PLAZA_W, 0], [PLAZA_W, PLAZA_H], [0, PLAZA_H]], "width_m": PLAZA_W, "depth_m": PLAZA_H},
        "legend": LEGEND,
        "types": types,
        "fixed_anchors": anchors,
        "movable_inventory": copy.deepcopy(inventory),
        "public_axes": axes,
        "public_points": points,
    }


FORBIDDEN_PUBLIC_KEYS = {"objects", "truth", "layout", "case_id", "movables"}


def assert_public(spec):
    """公開条件に正解（可動物体の配置・ケースID）が混入していないことを確認する。"""
    bad = sorted(FORBIDDEN_PUBLIC_KEYS & set(spec))
    if bad:
        raise ValueError(f"public spec contains non-public keys: {bad}")
    for inv in spec.get("movable_inventory", []):
        if set(inv) & {"x", "z", "yaw_deg", "position_m", "positions"}:
            raise ValueError("movable_inventory must not contain coordinates")
    return True
