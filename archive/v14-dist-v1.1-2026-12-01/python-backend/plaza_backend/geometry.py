"""平面footprintの幾何判定。座標は x,z [m]、yaw=0 が +z、yaw=90 が +x（04の規約）。"""
import math

EPS = 1e-9


def world_footprint(obj):
    """物体ローカルのfootprintをyaw回転・平行移動して世界座標の多角形にする。"""
    yaw = math.radians(obj["yaw_deg"])
    c, s = math.cos(yaw), math.sin(yaw)
    px, pz = obj["position_m"]["x"], obj["position_m"]["z"]
    # local +z(前面) -> (sin, cos), local +x -> (cos, -sin)
    return [(px + lx * c + lz * s, pz - lx * s + lz * c) for lx, lz in obj["footprint_local_xz"]]


def point_in_polygon(pt, poly):
    """境界上も内側とみなす。"""
    x, z = pt
    n = len(poly)
    for i in range(n):  # on-edge check
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        cross = (x2 - x1) * (z - z1) - (z2 - z1) * (x - x1)
        if abs(cross) < 1e-7 and min(x1, x2) - 1e-7 <= x <= max(x1, x2) + 1e-7 and min(z1, z2) - 1e-7 <= z <= max(z1, z2) + 1e-7:
            return True
    inside = False
    for i in range(n):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        if (z1 > z) != (z2 > z):
            xi = x1 + (z - z1) * (x2 - x1) / (z2 - z1)
            if x < xi:
                inside = not inside
    return inside


def polygon_inside(poly, boundary):
    return all(point_in_polygon(p, boundary) for p in poly)


def _axes(poly):
    n = len(poly)
    for i in range(n):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        yield (-(z2 - z1), x2 - x1)


def convex_overlap(a, b):
    """凸多角形の内部同士が重なるか（接触のみは重なりとしない）。SAT。"""
    for ax in list(_axes(a)) + list(_axes(b)):
        pa = [p[0] * ax[0] + p[1] * ax[1] for p in a]
        pb = [p[0] * ax[0] + p[1] * ax[1] for p in b]
        if max(pa) <= min(pb) + EPS or max(pb) <= min(pa) + EPS:
            return False
    return True


def validate_scene(scene, check_ids=None):
    """check_ids の物体について、敷地内・他物体非重複を判定。違反リストを返す。"""
    boundary = [tuple(p) for p in scene["boundary"]]
    objs = scene["objects"]
    polys = {o["object_id"]: world_footprint(o) for o in objs}
    ids = check_ids if check_ids is not None else list(polys)
    violations = []
    for oid in ids:
        if not polygon_inside(polys[oid], boundary):
            violations.append({"code": "outside_boundary", "object_id": oid})
        for fr in scene.get("forbidden_regions", []):
            if convex_overlap(polys[oid], [tuple(p) for p in fr["polygon"]]):
                violations.append({"code": "forbidden_region", "object_id": oid, "region_id": fr.get("id")})
        for other, poly in polys.items():
            if other != oid and convex_overlap(polys[oid], poly):
                violations.append({"code": "overlap", "object_id": oid, "other_id": other})
    return violations
