"""地理的な評価範囲と、範囲内の評価値（pw-geo-scopes-v1、開発版）。

二つを分ける:
  地理的な評価範囲（geographic scope）… 東側・西側・中央・北・南・外周・中央通路。公開初期配置と敷地の形から一度だけ決め、編集
      （芝生の形の切り替え・ベンチの移動）では変えない。物体は中心点、面積は格子のセル中心で範囲に入るかを判定する。
  用途領域（use region）… 芝生・舗装・通路・植栽の領域。形は編集で変わり、障害物・座席の利用可能性と一緒に編集後に再計算する。
「東側の芝生を広げたい」のように、ラベルの付いた可変の用途領域そのものを指す場合は、その参照（領域ID）に従う（use_region）。
「東側に座席がほしい」は地理的な東側にある利用可能な座席（geographic）。どちらにも決められなければ未確定（unresolved）として残す。

範囲の規則（RULES）:
  中央通路がある場面: 初期配置の用途 path・ラベルに「中央」を含み、敷地の南北いっぱいに延びる領域の x0・x1 を境にする。
      東 = 中心 x > x1、西 = 中心 x < x0、中央通路 = x0 ≤ x ≤ x1。「中央」は通路そのものしか指せないので未確定（ambiguous）。
  それ以外: 東 = x > W/2、西 = x < W/2、北 = z > H/2、南 = z < H/2。
      中央 = 初期配置で「中央」ラベルを持つ（通路以外の）領域の、初期の形と形の候補をすべて含む外接矩形（公開の場面定義で固定）。
  外周 = 敷地の縁から perimeter_m（4.0 m、研究者の設定）以内。
  境界: 物体の中心が境界線上（等号）なら、東西どちらにも数えない（on_boundary に記録）。セルは中心で判定。
イベント空間の数え方（中央などの範囲つき）:
  M1（v2 の評価に使う）: 使える面（用途 event_uses から通路・植栽・障害物を除く）を先に範囲で切り出し、その中で幅 event_min_width_m の
      正方形が入る部分（オープニング）の最大連結成分の面積。
  M0（従来。記録だけ）: 敷地全体で最大連結成分を先に求め、その成分のうち範囲に入るセルの面積（12/14 追加確認の代理指標と同じ）。
"""
import numpy as np

from ..consensus_w import scene_w as SW
from . import GEO_VERSION

RULES = {
    "version": GEO_VERSION,
    "central_path": "初期配置の用途 path・ラベルに『中央』を含み z が 0〜H をすべて覆う領域。東 = 中心 x > x1、西 = 中心 x < x0、中央通路 = x0 ≤ x ≤ x1",
    "halves": "中央通路がない場面: 東 x > W/2、西 x < W/2、北 z > H/2、南 z < H/2",
    "center": "『中央』ラベルを持つ通路以外の領域の、初期の形と全ての形の候補の外接矩形（公開の場面定義から固定）。無ければ未確定",
    "perimeter_m": 4.0,
    "boundary": "物体は中心点で判定し、境界線上（等号）はどちらにも数えない。セルはセル中心で判定",
    "event_in_scope": {"M1_clip_then_largest": "範囲で切り出してから幅の条件と最大連結成分（v2 の評価）",
                       "M0_largest_then_clip": "敷地全体の最大連結成分を先に求め、範囲に入る部分の面積（従来の代理。記録だけ）"},
    "scale": "範囲つきの s は親項目と同じ固定の正規化（lo・hi）で計算する（1席・1m² の価値を範囲で変えない）",
}
LABEL_ALIASES = {"東": "東", "東側": "東", "東の": "東", "西": "西", "西側": "西", "西の": "西", "北": "北", "北側": "北", "北の": "北",
                 "南": "南", "南側": "南", "南の": "南", "中央": "中央", "真ん中": "中央", "外周": "外周", "周り": "外周", "周辺": "外周",
                 "中央通路": "中央通路"}


def norm_label(label):
    if label is None:
        return None
    label = str(label).strip()
    if label in LABEL_ALIASES:
        return LABEL_ALIASES[label]
    for k in sorted(LABEL_ALIASES, key=len, reverse=True):
        if k in label:
            return LABEL_ALIASES[k]
    return None


def _bbox(shapes):
    pts = [p for s in shapes for p in SW.shape_poly(s)]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def geo_scopes(scene):
    """公開初期配置から地理的な評価範囲を一度だけ決める。値は {scope_id: {label, kind, rect or band, basis}}。"""
    W, H = scene.W, scene.H
    init = scene.spec["initial"]["regions"]
    cpath = [r for r in init if r["use"] == "path" and any("中央" in lab for lab in (r.get("labels") or []))
             and SW.shape_poly(r["shape"]) and _bbox([r["shape"]])[1] <= 0 + 1e-9 and _bbox([r["shape"]])[3] >= H - 1e-9]
    out = {}
    if cpath:
        x0, _, x1, _ = _bbox([cpath[0]["shape"]])
        out["東"] = {"rect": (x1, 0.0, W, H), "strict": ("x", ">", x1), "basis": f"中央通路 {cpath[0]['id']} の東端 x={x1}（公開初期配置）"}
        out["西"] = {"rect": (0.0, 0.0, x0, H), "strict": ("x", "<", x0), "basis": f"中央通路 {cpath[0]['id']} の西端 x={x0}（公開初期配置）"}
        out["中央通路"] = {"rect": (x0, 0.0, x1, H), "strict": None, "basis": f"中央通路 {cpath[0]['id']} の帯 {x0}≤x≤{x1}"}
        out["中央"] = {"unresolved": "ambiguous", "basis": "『中央』のラベルは通路にしかない（二つの広場に分かれる）。中央通路を指すのか、"
                                                         "敷地の中央付近を指すのかを確認する"}
    else:
        out["東"] = {"rect": (W / 2, 0.0, W, H), "strict": ("x", ">", W / 2), "basis": f"敷地の東西の中線 x={W / 2}"}
        out["西"] = {"rect": (0.0, 0.0, W / 2, H), "strict": ("x", "<", W / 2), "basis": f"敷地の東西の中線 x={W / 2}"}
        cen = [r for r in init if r["use"] != "path" and "中央" in (r.get("labels") or [])]
        if cen:
            shapes = []
            for r in cen:
                shapes.append(r["shape"])
                shapes.extend((r.get("variants") or {}).values())
            bb = _bbox(shapes)
            out["中央"] = {"rect": bb, "strict": None, "basis": f"『中央』ラベルの領域 {[r['id'] for r in cen]} の初期の形と形の候補の外接矩形（公開の場面定義）"}
        else:
            out["中央"] = {"unresolved": "not_found", "basis": "『中央』ラベルの領域がない"}
    out["北"] = {"rect": (0.0, H / 2, W, H), "strict": ("z", ">", H / 2), "basis": f"敷地の南北の中線 z={H / 2}"}
    out["南"] = {"rect": (0.0, 0.0, W, H / 2), "strict": ("z", "<", H / 2), "basis": f"敷地の南北の中線 z={H / 2}"}
    out["外周"] = {"perimeter_m": RULES["perimeter_m"], "strict": None, "basis": f"敷地の縁から {RULES['perimeter_m']} m 以内（研究者の設定）"}
    for k, v in out.items():
        v["scope_id"] = f"geo:{k}"
        v["label"] = k
        v["kind"] = "geographic" if "unresolved" not in v else "unresolved"
    return out


def point_in_scope(sc, x, z, W=None, H=None):
    """物体の中心点が範囲に入るか。境界線上は 'boundary'。"""
    if sc.get("unresolved"):
        return None
    if "perimeter_m" in sc:
        d = min(x, z, W - x, H - z)
        return d <= sc["perimeter_m"]
    st = sc.get("strict")
    if st:
        ax, op, v = st
        val = x if ax == "x" else z
        if abs(val - v) < 1e-9:
            return "boundary"
        return val > v if op == ">" else val < v
    x0, z0, x1, z1 = sc["rect"]
    return x0 <= x <= x1 and z0 <= z <= z1


def scope_mask(scene, sc):
    g = scene.grid
    if sc.get("unresolved"):
        return None
    if "perimeter_m" in sc:
        d = np.minimum(np.minimum(g.X, g.Z), np.minimum(scene.W - g.X, scene.H - g.Z))
        return d <= sc["perimeter_m"]
    st = sc.get("strict")
    if st:
        ax, op, v = st
        arr = g.X if ax == "x" else g.Z
        return arr > v if op == ">" else arr < v
    x0, z0, x1, z1 = sc["rect"]
    return (g.X >= x0) & (g.X <= x1) & (g.Z >= z0) & (g.Z <= z1)


class RegionalValues:
    """候補の配置ごとに、範囲つきの評価値を数える（キャッシュつき）。配置は保存済みの state をそのまま使う。"""

    def __init__(self, scene):
        self.scene = scene
        self.scopes = geo_scopes(scene)
        self._chk = {}
        self._val = {}
        self._masks = {}

    def _state(self, cand):
        return SW.State.from_json(cand["state"])

    def checks(self, cand):
        k = cand.get("physical_key") or cand["cand_id"]
        if k not in self._chk:
            st = self._state(cand)
            self._chk[k] = (st, self.scene.object_checks(st))
        return self._chk[k]

    def _smask(self, sid):
        if sid not in self._masks:
            self._masks[sid] = scope_mask(self.scene, self.scopes[sid])
        return self._masks[sid]

    def seats_detail(self, cand, label, near_tree=False):
        st, chk = self.checks(cand)
        sc = self.scopes[label]
        rows, total = [], 0
        for oid, c in sorted(chk.items()):
            o = st.objects[oid]
            inside = point_in_scope(sc, o["x"], o["z"], self.scene.W, self.scene.H)
            counted = bool(c["available"] and inside is True and (c["near_tree"] or not near_tree))
            total += c["capacity"] if counted else 0
            rows.append({"id": oid, "x": o["x"], "z": o["z"], "slot": o.get("slot"), "available": c["available"], "near_tree": c["near_tree"],
                         "in_scope": inside, "counted": counted, "reasons": c["reasons"]})
        return total, rows

    def value(self, cand, item, scope):
        """scope: None（敷地全体）| {"kind": "geographic", "label"} | {"kind": "use_region", "region_ids"} | {"kind": "unresolved"}。"""
        if scope is None or scope.get("kind") in (None, "site"):
            return cand["features"][item]
        kind = scope["kind"]
        key = (cand.get("physical_key") or cand["cand_id"], item, kind, tuple(sorted(scope.get("region_ids") or [])), scope.get("label"))
        if key in self._val:
            return self._val[key]
        if kind == "unresolved":
            v = None
        elif kind == "use_region":
            if item != "lawn_area":
                v = None
            else:
                st = self._state(cand)
                v = self.scene.features(st, lawn_scope=set(scope["region_ids"]))["lawn_area"]
        elif kind == "geographic":
            lab = scope["label"]
            if self.scopes[lab].get("unresolved"):
                v = None
            elif item in ("seats", "rest_seats"):
                v = self.seats_detail(cand, lab, near_tree=(item == "rest_seats"))[0]
            elif item == "lawn_area":
                v = self.lawn_in_scope(cand, lab)
            elif item == "event_area":
                v = self.event_in_scope(cand, lab)["M1"]
            else:
                v = None
        else:
            v = None
        self._val[key] = v
        return v

    def lawn_in_scope(self, cand, label):
        st = self._state(cand)
        s = self.scene
        obst = s.obstacle_mask(st, s.st["obstacle_clearance_m"])
        m = s.use_mask(st, ("lawn",)) & ~obst & self._smask(label)
        n, _ = SW.largest_component(m)
        return round(n * s.grid.cell_area, 4)

    def event_in_scope(self, cand, label):
        st = self._state(cand)
        s = self.scene
        obst = s.obstacle_mask(st, s.st["obstacle_clearance_m"])
        usable = s.use_mask(st, tuple(s.st["event_uses"])) & ~s.use_mask(st, ("path", "planting")) & ~obst
        sm = self._smask(label)
        ev1 = SW.opening_square(usable & sm, s.st["event_min_width_m"], s.grid.c)
        n1, cc1 = SW.largest_component(ev1)
        ev0 = SW.opening_square(usable, s.st["event_min_width_m"], s.grid.c)
        n0, cc0 = SW.largest_component(ev0)
        m0 = float((cc0 & sm).sum()) * s.grid.cell_area
        return {"M1": round(n1 * s.grid.cell_area, 4), "M0": round(m0, 4), "site_largest": round(n0 * s.grid.cell_area, 4),
                "_cc1": cc1, "_cc0": cc0}
