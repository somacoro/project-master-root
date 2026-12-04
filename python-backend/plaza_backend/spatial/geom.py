"""座標・角度の共通定義（既存 geometry.py・04_data_contracts と同じ規約）。

- 平面 x/z [m]。+x = 東（俯瞰図の右）、+z = 北（俯瞰図の上）。
- 方位（bearing）: 参照点から対象点への方向。0° = 北(+z)、90° = 東(+x)、時計回り（上から見て）。0〜360。
- yaw: 物体自身の前面（ローカル +z）の向き。yaw=0 で前面が +z、yaw=90 で +x。方位と同じ回り方。
- ローカル方向: 参照物の前面から時計回りに測った角度。0 = 前、90 = 右、180 = 後ろ、270 = 左。
位置の相対方向（方位）と、物体自身の向き（yaw）は別の量として扱う。
"""
import math

import numpy as np

SECTORS = ["北", "北東", "東", "南東", "南", "南西", "西", "北西"]
LOCAL_SECTORS = ["前", "右前", "右", "右後ろ", "後ろ", "左後ろ", "左", "左前"]


def wrap180(a):
    """角度差を [-180, 180) へ。numpy 配列も可。"""
    return (a + 180.0) % 360.0 - 180.0


def wrap_period(a, period):
    """周期 period の角度差を [-period/2, period/2) へ（period=180 は前後未確定の軸）。"""
    h = period / 2.0
    return (a + h) % period - h


def ang_err(a, b, period=360.0):
    return abs(float(wrap_period(a - b, period)))


def bearing_deg(dx, dz):
    """方向ベクトル (dx, dz) の方位。numpy 配列も可。"""
    return np.degrees(np.arctan2(dx, dz)) % 360.0


def front_vec(yaw_deg):
    r = math.radians(yaw_deg)
    return math.sin(r), math.cos(r)


def sector8(b):
    return SECTORS[int(math.floor(((b % 360.0) + 22.5) / 45.0)) % 8]


def sector8_center(b):
    return (int(math.floor(((b % 360.0) + 22.5) / 45.0)) % 8) * 45.0


def local_sector8(a):
    return LOCAL_SECTORS[int(math.floor(((a % 360.0) + 22.5) / 45.0)) % 8]


def footprint(x, z, yaw_deg, dims):
    """世界座標の矩形 footprint（geometry.world_footprint と同じ: local +x -> (c,-s)、local +z -> (s,c)）。"""
    r = math.radians(yaw_deg)
    c, s = math.cos(r), math.sin(r)
    hx, hz = dims["x"] / 2.0, dims["z"] / 2.0
    return [(x + lx * c + lz * s, z - lx * s + lz * c) for lx, lz in ((-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz))]


def local_to_world(x, z, yaw_deg, lx, lz):
    r = math.radians(yaw_deg)
    c, s = math.cos(r), math.sin(r)
    return x + lx * c + lz * s, z - lx * s + lz * c


def yaw_facing(x, z, tx, tz):
    """(x,z) にある物体が (tx,tz) を向くときの yaw。"""
    return float(bearing_deg(tx - x, tz - z))
