"""SceneState の正規化。Unityから来る最小情報をカタログで補う。"""
import copy
import math

from . import SCHEMA_VERSION

DEFAULT_BOUNDARY = [[0, 0], [20, 0], [20, 10], [0, 10]]


class SceneError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _finite(v, name):
    if not isinstance(v, (int, float)) or not math.isfinite(v):
        raise SceneError("schema_invalid", f"{name} must be a finite number")
    return float(v)


def rect_footprint(dims):
    hx, hz = dims["x"] / 2.0, dims["z"] / 2.0
    return [[-hx, -hz], [hx, -hz], [hx, hz], [-hx, hz]]


def normalize_scene(raw, catalog):
    scene = copy.deepcopy(raw)
    scene.setdefault("schema_version", SCHEMA_VERSION)
    scene.setdefault("boundary", DEFAULT_BOUNDARY)
    scene.setdefault("entrances", [])
    scene.setdefault("forbidden_regions", [])
    scene["catalog_version"] = catalog["catalog_version"]
    seen = set()
    objs = []
    for o in scene.get("objects", []):
        oid, tid = o.get("object_id"), o.get("type_id")
        if not oid or oid in seen:
            raise SceneError("schema_invalid", f"missing or duplicate object_id: {oid}")
        if tid not in catalog["types"]:
            raise SceneError("schema_invalid", f"unknown type_id: {tid}")
        seen.add(oid)
        spec = catalog["types"][tid]
        pos = o.get("position_m", {})
        dims = o.get("dimensions_m") or spec["dimensions_m"]
        obj = {
            "object_id": oid,
            "type_id": tid,
            "position_m": {k: _finite(pos.get(k, 0.0), f"{oid}.position_m.{k}") for k in ("x", "y", "z")},
            "yaw_deg": _finite(o.get("yaw_deg", 0.0), f"{oid}.yaw_deg"),
            "dimensions_m": {k: _finite(dims[k], f"{oid}.dimensions_m.{k}") for k in ("x", "y", "z")},
            "attributes": o.get("attributes") or {},
            "roles": o.get("roles") or list(spec["roles"]),
        }
        obj["footprint_local_xz"] = o.get("footprint_local_xz") or rect_footprint(obj["dimensions_m"])
        objs.append(obj)
    scene["objects"] = objs
    return scene


def find_object(scene, oid):
    for o in scene["objects"]:
        if o["object_id"] == oid:
            return o
    return None
