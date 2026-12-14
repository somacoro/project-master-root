"""環境データと共通処理の分離（pw-env-data-v1、開発版）。

環境データ（spec、公開）に置くもの:
  敷地の外接矩形（site）・敷地の外（用途 outside の領域で非矩形の敷地を表す）・建物や設備（用途 facility）・通路・植栽・編集で形が変わる領域（芝生）・
  木とベンチ（initial.objects）・出入口と周辺の目印（site.entries / landmarks）・物体の種類と定員（settings.seat_capacity）・編集権限（edit_permission）・
  置き場（slots。slots3 の規則で公開環境から作る）・基本設定（settings。除外する用途 excluded_uses を含む）。
共通処理（EnvScene）は、環境ごとの分岐を持たない。境南の近似と L 字型の人工環境は同じクラスで扱う。
具体的な設置位置・最終配置・妥協案を人物別の私的理想から設定しない（spec に入るのは公開情報だけ）。

v0 の Scene（consensus_w.scene_w）との違い（v0 のコードは変えない。継承して足す）:
  1. settings.excluded_uses（既定 outside・facility）は、通路・植栽と同じく「イベントに数えない」。
  2. ベンチの利用可能性と幾何違反に、除外領域（非矩形を含む）との厳密な交差判定を足す。ベンチの外形（長方形）と正面の余地（長方形）を、
     除外領域の多角形と「辺どうしの交差・頂点の包含」で判定する（中心点・格子のセル中心だけに頼らない）。
"""
import copy
import math

from ..consensus_w import scene_w as SW
from . import ENV_VERSION

DEFAULT_EXCLUDED = ("outside", "facility")


def _seg_intersect(p1, p2, q1, q2, eps=1e-9):
    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2, d3, d4 = orient(q1, q2, p1), orient(q1, q2, p2), orient(p1, p2, q1), orient(p1, p2, q2)
    return ((d1 > eps and d2 < -eps) or (d1 < -eps and d2 > eps)) and ((d3 > eps and d4 < -eps) or (d3 < -eps and d4 > eps))


def polys_intersect_general(a, b):
    """単純多角形どうし（凸でなくてよい）の交差: 辺が交わる、または一方の頂点が他方の内側にある。境界で接するだけは交差としない。"""
    na, nb = len(a), len(b)
    for i in range(na):
        for j in range(nb):
            if _seg_intersect(a[i], a[(i + 1) % na], b[j], b[(j + 1) % nb]):
                return True
    ca = (sum(p[0] for p in a) / na, sum(p[1] for p in a) / na)
    if SW.point_in_poly(ca[0], ca[1], b) or any(_strict_inside(p, b) for p in a):
        return True
    return any(_strict_inside(p, a) for p in b)


def _strict_inside(p, poly, eps=1e-6):
    if not SW.point_in_poly(p[0], p[1], poly):
        return False
    n = len(poly)
    for i in range(n):       # 境界上（距離 eps 以内）は内側としない
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        dx, dz = x2 - x1, z2 - z1
        L2 = dx * dx + dz * dz
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - x1) * dx + (p[1] - z1) * dz) / L2))
        if math.hypot(x1 + t * dx - p[0], z1 + t * dz - p[1]) <= eps:
            return False
    return True


def poly_area(poly):
    return abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))) / 2.0


class EnvScene(SW.Scene):
    """環境データから作る場面（公開）。除外する用途と厳密な幾何判定を、環境ごとの分岐なしで扱う。"""
    version = ENV_VERSION

    def __init__(self, spec):
        super().__init__(spec)
        self.excluded_uses = tuple(self.st.get("excluded_uses") or DEFAULT_EXCLUDED)

    def use_mask(self, state, uses, scope=None):
        uses = tuple(uses)
        if "path" in uses and "planting" in uses:           # イベントに数えない面: 通路・植栽に、除外する用途を足す
            uses = uses + tuple(u for u in self.excluded_uses if u not in uses)
        return super().use_mask(state, uses, scope)

    def excluded_regions(self, state):
        return [r for r in state.regions.values() if r["use"] in self.excluded_uses]

    def _strict_reasons(self, o, state):
        fp = SW.object_poly(o)[0]
        fz = SW.front_zone_poly(o, self.st["front_clear_m"])
        out = []
        for r in self.excluded_regions(state):
            poly = SW.shape_poly(r["shape"])
            if polys_intersect_general(fp, poly):
                out.append(f"on_excluded:{r['id']}")
            elif polys_intersect_general(fz, poly):
                out.append(f"front_on_excluded:{r['id']}")
        return out

    def object_checks(self, state):
        out = super().object_checks(state)
        for oid, c in out.items():
            extra = self._strict_reasons(state.objects[oid], state)
            if extra:
                c["reasons"] = list(c["reasons"]) + extra
                c["available"] = False
        return out

    def geometry_violations(self, state):
        v = super().geometry_violations(state)
        for o in state.objects.values():
            if o["type"] != "bench":
                continue
            fp = SW.object_poly(o)[0]
            for r in self.excluded_regions(state):
                if polys_intersect_general(fp, SW.shape_poly(r["shape"])):
                    v.append({"kind": "on_excluded", "id": o["id"], "region": r["id"]})
        return v

    def center_only_check(self, o, state):
        """比較用: v2 の境南の置き場規則と同じ「中心のセルだけ」の判定（外形の侵入を見逃すかの点検に使う）。"""
        excl = super().use_mask(state, self.excluded_uses)
        i, j = int(round(o["z"] / self.grid.c)), int(round(o["x"] / self.grid.c))
        return bool(0 <= i < excl.shape[0] and 0 <= j < excl.shape[1] and excl[i, j])

    def placeable_mask(self, state=None):
        """物体を置ける面（敷地内で、除外する用途・通路・植栽でない）。置き場の規則と図に使う。"""
        st = state or self.initial_state()
        m = super().use_mask(st, tuple(self.st["event_uses"]))
        return m & ~super().use_mask(st, ("path", "planting") + self.excluded_uses)


def env_summary(scene):
    """環境データの要約（公開）。"""
    spec = scene.spec
    st = scene.initial_state()
    uses = {}
    for r in st.regions.values():
        uses[r["use"]] = uses.get(r["use"], 0) + 1
    return {"scene_id": spec["scene_id"], "site": {k: spec["site"][k] for k in ("width_m", "depth_m")},
            "placeable_area_m2": round(float(scene.placeable_mask().sum()) * scene.grid.cell_area, 2),
            "regions_by_use": uses, "n_trees": sum(1 for o in st.objects.values() if o["type"] == "tree"),
            "n_benches_initial": sum(1 for o in st.objects.values() if o["type"] == "bench"), "n_slots": len(spec.get("slots") or []),
            "entries": spec["site"].get("entries") or [], "landmarks": spec["site"].get("landmarks") or [],
            "excluded_uses": list(scene.excluded_uses), "edit_permission": copy.deepcopy(spec["edit_permission"])}
