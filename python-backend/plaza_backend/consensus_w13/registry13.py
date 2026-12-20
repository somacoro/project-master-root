"""物体の種類の共通定義・環境ごとの利用可否と編集権限・置き場の生成（pw-registry-v13、開発版・未採用）。公開の場面定義だけを使う。

区別するもの（種類ごと。type_table で一覧にする）
  登録済みか（TYPES13 にあるか）／この環境で利用できるか（rules13.types[t].available）／初期配置にあるか／新しく追加できるか／移動・撤去できるか（初期の物体と追加した物体で別。個体の列挙・保護）
  寸法・形・上限・置き場の種類／希望として記録できるか（wish_items）／測定できるか（measure_items）／編集候補を作れるか（権限と置き場から決まる）
置き場は、基準の公開環境（固定の範囲『中央』・除外する用途・既存の木・出入口・基準のベンチの置き場）だけから作る。候補集合 CS1 で足した芝生の形・ベンチの置き場は、
build_env13 の cs_extra として後から重ねる（共通の置き場・形・範囲・尺度は変わらない）。
新しい種類を足す時は、TYPES13 に定義を足し、ground_parts／cover_poly に形を足し、measures13 に測定量を足す。未知の種類や評価関数の自動生成はしない。
"""
import copy
import math

from ..consensus_w import scene_w as SW
from ..consensus_w2 import geo as G
from ..consensus_w3 import boundary as B
from ..consensus_w3.env import polys_intersect_general
from ..consensus_w7 import fast7 as F7
from ..consensus_w12 import objects12 as O12
from ..spatial import geom
from . import GEOMETRY13_VERSION, MEASURES13_VERSION, PERMISSION13_VERSION, REGISTRY13_VERSION

# ------------------------------------------------------------------------------------ 研究者の設定（prereg_v13_first_half.json の researcher_settings と同じ値）
SET13 = {
    "roof": {"dims_m": (5.0, 5.0), "post_m": 0.2, "post_inset_m": 0.25, "max_roofs": 2, "allowed_under": ("bench", "table"), "tree_clear_m": 2.0, "cover_eps": 1e-6,
             "slot_grid_m": 5.0, "slot_dedupe_m": 2.0},
    "stage": {"dims_m": (6.0, 4.0), "max_stages": 1, "front_depth_m": 2.0, "link_min_ratio": 0.8, "slot_gap_m": 0.5, "slot_step_m": 3.0},
    "setup": {"unit_m": (3.0, 3.0), "ground": "not_lawn"},
    "route": {"width_m": 1.5, "center_core_r_m": 3.0, "entry_reach_m": 2.0, "through_min_angle_deg": 90.0},
    "tree": {"near_dist_m": 3.5, "max_new_trees": 3, "transplant_rule": "nearest_to_site_center", "transplant_n": 2},
}

# ------------------------------------------------------------------------------------ 種類の定義（登録）
TYPES13 = {
    "tree": {"label": "木", "shape": "circle", "dims_m": {"x": 1.0, "z": 1.0}, "id_prefix": "ntree#", "slot_type": "tree", "oriented": False, "cover": False, "seat_capacity": 0, "identity_by_origin": True,
             "wish_items": ("planted_trees", "seats_near_planted", "seats_near_existing", "seats_near_any_tree", "trees_preserved", "rest_seats"),
             "measure_items": ("planted_trees", "seats_near_planted", "seats_near_existing", "seats_near_transplanted", "seats_near_any_tree", "trees_preserved", "trees_transplanted", "trees_removed", "shade_proxy_seats", "rest_seats"),
             "limits": "本数と近さだけ。高木の種類・樹冠・木陰の実現は測らない"},
    "bench": {"label": "ベンチ", "shape": "rect", "dims_m": {"x": 2.0, "z": 0.8}, "id_prefix": "bench#", "slot_type": "bench", "oriented": True, "cover": False, "seat_capacity": 3, "identity_by_origin": False,
              "wish_items": ("seats", "rest_seats", "bench_count"), "measure_items": ("seats", "rest_seats", "bench_count", "covered_seats"), "limits": "固定寸法。可動式（利用時の再配置）は表さない"},
    "table": {"label": "机", "shape": "rect", "dims_m": {"x": 1.2, "z": 0.8}, "id_prefix": "table#", "slot_type": "table", "oriented": True, "cover": False, "seat_capacity": 0, "identity_by_origin": False,
              "wish_items": ("table_count", "social_spots", "social_seats"), "measure_items": ("table_count", "social_spots", "social_seats", "covered_tables", "covered_social_spots", "covered_social_seats"), "limits": "固定寸法"},
    "roof": {"label": "仮設屋根", "shape": "roof", "dims_m": {"x": SET13["roof"]["dims_m"][0], "z": SET13["roof"]["dims_m"][1]}, "id_prefix": "roof#", "slot_type": "roof", "oriented": False, "cover": True, "seat_capacity": 0,
             "identity_by_origin": False, "wish_items": ("roof_count", "covered_seats", "covered_tables", "covered_social_spots"),
             "measure_items": ("roof_count", "roof_cover_m2", "covered_seats", "covered_tables", "covered_social_spots", "covered_social_seats"), "limits": "固定寸法の被覆と四隅の支柱。日射・木陰・温熱・構造安全は見ない"},
    "stage": {"label": "ステージ", "shape": "rect", "dims_m": {"x": SET13["stage"]["dims_m"][0], "z": SET13["stage"]["dims_m"][1]}, "id_prefix": "stage#", "slot_type": "stage", "oriented": True, "cover": False, "seat_capacity": 0,
              "identity_by_origin": False, "wish_items": ("stage_count", "stage_center_link"), "measure_items": ("stage_count", "stage_center_link", "stage_front_ratio", "central_use_m2"), "limits": "固定寸法・向きつきの矩形。運営・収容・音響は見ない"},
}
TYPE_ORDER = ("bench", "tree", "table", "roof", "stage")
NOT_IMPLEMENTED = {"mist": "ミスト（温熱環境。保留）", "terrain": "芝の起伏（保留）", "vehicle_route": "イベント用の車両動線（保留）", "bicycle_sign": "自転車の規制（保留）", "tent": "テント・屋台・車両そのものの配置（保留。設置可能空間の測定だけ）",
                   "barefoot_surface": "裸足で歩ける地表（地表の種類だけから安全性・適性を推定しない。必要な属性は未定義）"}


def register_catalog():
    """SW の寸法表に、単一の外形で表せる種類（机・ステージ）を足す（既存の種類は変えない）。屋根は部品つきなので足さない（旧版の幾何に屋根を渡すと KeyError で止まる）。"""
    for t in ("table", "stage"):
        SW.CATALOG_TYPES.setdefault(t, {"dims_m": copy.deepcopy(TYPES13[t]["dims_m"]), "shape": TYPES13[t]["shape"]})


register_catalog()


# ------------------------------------------------------------------------------------ 部品（地上の占有・上部の被覆）
def ground_parts(o, clearance=0.0):
    """地上を占有する部品の一覧。要素は ("circle", (cx, cz, r)) か ("poly", [(x, z), …])。屋根は四隅の支柱だけ。"""
    t = TYPES13[o["type"]]
    x, z, yaw = float(o["x"]), float(o["z"]), float(o.get("yaw_deg", 0.0))
    if t["shape"] == "circle":
        return [("circle", (x, z, t["dims_m"]["x"] / 2.0 + clearance))]
    if t["shape"] == "rect":
        d = t["dims_m"]
        return [("poly", geom.footprint(x, z, yaw, {"x": d["x"] + 2 * clearance, "z": d["z"] + 2 * clearance}))]
    if t["shape"] == "roof":
        g = SET13["roof"]
        hx, hz = t["dims_m"]["x"] / 2.0 - g["post_inset_m"], t["dims_m"]["z"] / 2.0 - g["post_inset_m"]
        out = []
        for lx, lz in ((-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)):
            px, pz = geom.local_to_world(x, z, yaw, lx, lz)
            out.append(("poly", geom.footprint(px, pz, yaw, {"x": g["post_m"] + 2 * clearance, "z": g["post_m"] + 2 * clearance})))
        return out
    raise ValueError(f"unknown shape {t['shape']}")


def cover_poly(o):
    """上部の被覆の矩形（屋根だけ）。なければ None。"""
    t = TYPES13[o["type"]]
    if not t.get("cover"):
        return None
    return geom.footprint(float(o["x"]), float(o["z"]), float(o.get("yaw_deg", 0.0)), t["dims_m"])


def outline_poly(o):
    """ベンチ・机などの外形（被覆の判定に使う四隅）。円は None。"""
    t = TYPES13[o["type"]]
    if t["shape"] != "rect":
        return None
    return geom.footprint(float(o["x"]), float(o["z"]), float(o.get("yaw_deg", 0.0)), t["dims_m"])


def parts_intersect(a, b):
    """部品どうしの交差（境界で接するだけは交差としない。旧版の shapes_overlap と同じ規則）。"""
    (ka, va), (kb, vb) = a, b
    if ka == "circle" and kb == "circle":
        return (va[0] - vb[0]) ** 2 + (va[1] - vb[1]) ** 2 < (va[2] + vb[2]) ** 2
    if ka == "circle":
        return SW._poly_intersects_circle(vb, *va)
    if kb == "circle":
        return SW._poly_intersects_circle(va, *vb)
    return SW._polys_intersect(va, vb)


def point_in_rect_poly(p, poly, eps):
    """凸多角形（矩形）の内側か（境界を含む。誤差 eps）。"""
    n = len(poly)
    sign = 0
    for i in range(n):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        cr = (x2 - x1) * (p[1] - z1) - (z2 - z1) * (p[0] - x1)
        if abs(cr) <= eps * max(1.0, math.hypot(x2 - x1, z2 - z1)):
            continue
        s = 1 if cr > 0 else -1
        if sign == 0:
            sign = s
        elif s != sign:
            return False
    return True


# ------------------------------------------------------------------------------------ 環境ごとの設定（公開）
def _mv(initial="none", added=False):
    return {"initial": initial, "added": bool(added)}


ENV_PROFILES = {
    # v12 の回帰用（P2: ベンチと芝生の形だけ。E12: 木の新植・机・舗装）
    "P2_compat": {"note": "v12 の P2（ベンチの追加・移動・撤去、芝生の形の切替）の回帰用", "types": {"bench": {"available": True, "add": True, "move": _mv("all", True), "remove": _mv("all", True), "max_total": 10},
                                                                              "tree": {"available": True, "add": False, "move": _mv(), "remove": _mv(), "max_total": None}},
                  "paving_region": False, "slots": ("bench",)},
    "E12_compat": {"note": "v12 の E12（P2 ＋ 木の新植・机の追加と撤去・舗装の形の切替）の回帰用", "types": {"bench": {"available": True, "add": True, "move": _mv("all", True), "remove": _mv("all", True), "max_total": 10},
                                                                                         "tree": {"available": True, "add": True, "move": _mv(), "remove": _mv(), "max_added": SET13["tree"]["max_new_trees"]},
                                                                                         "table": {"available": True, "add": True, "move": _mv(), "remove": _mv("all", True), "max_total": O12.SET["table"]["max_tables"]}},
                   "paving_region": True, "slots": ("bench", "tree", "table", "facing")},
    # 境南の基本設定（既存の木は保存）。屋根・ステージを利用できる
    "E13_base": {"note": "境南の基本設定。既存の木は保存（移動・撤去できない）。新植・机・屋根・ステージ・舗装の形を扱う",
                 "types": {"bench": {"available": True, "add": True, "move": _mv("all", True), "remove": _mv("all", True), "max_total": 10},
                           "tree": {"available": True, "add": True, "move": _mv(), "remove": _mv("none", True), "max_added": SET13["tree"]["max_new_trees"], "protect_initial": True},      # 新植の取り消し（追加した木の撤去）はできる
                           "table": {"available": True, "add": True, "move": _mv(), "remove": _mv("all", True), "max_total": O12.SET["table"]["max_tables"]},
                           "roof": {"available": True, "add": True, "move": _mv("all", True), "remove": _mv("all", True), "max_total": SET13["roof"]["max_roofs"]},
                           "stage": {"available": True, "add": True, "move": _mv("all", True), "remove": _mv("all", True), "max_total": SET13["stage"]["max_stages"]}},
                 "paving_region": True, "slots": ("bench", "tree", "table", "facing", "roof", "stage")},
}
ENV_PROFILES["E13_no_roof"] = copy.deepcopy(ENV_PROFILES["E13_base"])
ENV_PROFILES["E13_no_roof"]["note"] = "E13_base から屋根を利用不可にした対照（登録はあるが、この環境では使えない）"
ENV_PROFILES["E13_no_roof"]["types"]["roof"] = {"available": False, "add": False, "move": _mv(), "remove": _mv(), "max_total": 0}
ENV_PROFILES["E13_transplant"] = copy.deepcopy(ENV_PROFILES["E13_base"])
ENV_PROFILES["E13_transplant"]["note"] = "人工の別設定。列挙した既存木だけ移植・撤去できる（実際の移植可能性・費用とは無関係の研究上の仮定）"
ENV_PROFILES["E13_transplant"]["types"]["tree"] = {"available": True, "add": True, "move": _mv("listed", False), "remove": _mv("listed", True), "max_added": SET13["tree"]["max_new_trees"], "protect_initial": False,
                                                   "listed_rule": {"rule": SET13["tree"]["transplant_rule"], "n": SET13["tree"]["transplant_n"]}}


ENV_PROFILES["E13_ct"] = copy.deepcopy(ENV_PROFILES["E13_base"])
ENV_PROFILES["E13_ct"]["note"] = ("E13_base に、固定の範囲『中央』の中のベンチの置き場の正面にも机・向かい合うベンチの置き場を足した診断用の拡張（H1-J で候補不足を確かめた後に足した。未採用）。"
                                  "芝生との重なりは配置ごとに判定する（芝生の上のベンチは利用不可）")
ENV_PROFILES["E13_ct"]["table_center"] = True


def env_profile(name_or_dict):
    if isinstance(name_or_dict, str):
        p = copy.deepcopy(ENV_PROFILES[name_or_dict])
        p["name"] = name_or_dict
        return p
    p = copy.deepcopy(name_or_dict)
    p.setdefault("name", "custom")
    return p


def _type_rule(t, raw, spec):
    """設定の 1 種類分を、既定値で埋めた規則にする。"""
    n_init = sum(1 for o in spec["initial"]["objects"] if o["type"] == t)
    r = {"registered": t in TYPES13, "available": bool(raw.get("available", False)), "initial_count": n_init, "add": bool(raw.get("add", False)),
         "move": dict(_mv(), **(raw.get("move") or {})), "remove": dict(_mv(), **(raw.get("remove") or {})),
         "listed_move_ids": sorted(raw.get("listed_move_ids") or []), "listed_remove_ids": sorted(raw.get("listed_remove_ids") or []), "protected_ids": sorted(raw.get("protected_ids") or []),
         "max_total": raw.get("max_total"), "max_added": raw.get("max_added"), "min_total": int(raw.get("min_total", 0))}
    if raw.get("protect_initial"):
        r["protected_ids"] = sorted(set(r["protected_ids"]) | {o["id"] for o in spec["initial"]["objects"] if o["type"] == t})
    lr = raw.get("listed_rule")
    if lr:
        ids = listed_by_rule(spec, t, lr)
        r["listed_rule"] = dict(lr, ids=ids)
        r["listed_move_ids"] = sorted(set(r["listed_move_ids"]) | set(ids))
        r["listed_remove_ids"] = sorted(set(r["listed_remove_ids"]) | set(ids))
    if not r["available"]:
        r.update(add=False, move=_mv(), remove=_mv())
    return r


def listed_by_rule(spec, t, rule):
    """個体の列挙を、公開の初期配置だけから規則で決める（人工の設定。結果を見て選ばない）。"""
    if rule["rule"] == "nearest_to_site_center":
        cx, cz = spec["site"]["width_m"] / 2.0, spec["site"]["depth_m"] / 2.0
        objs = sorted((o for o in spec["initial"]["objects"] if o["type"] == t), key=lambda o: (round(math.hypot(o["x"] - cx, o["z"] - cz), 6), o["id"]))
        return [o["id"] for o in objs[:int(rule["n"])]]
    raise ValueError(f"unknown listed_rule {rule}")


# ------------------------------------------------------------------------------------ 置き場（固定の公開環境から作る）
def fixed_center_rect(base_spec):
    sc = G.geo_scopes(F7.FastEnvScene(base_spec)).get("中央") or {}
    return tuple(sc["rect"]) if sc.get("rect") else None


def _excluded_polys(spec):
    excl = set(spec["settings"].get("excluded_uses") or ("outside", "facility"))
    return [SW.shape_poly(r["shape"]) for r in spec["initial"]["regions"] if r["use"] in excl]


def _static_reject(o, spec, trees, excl, tree_clear=None):
    """置き場の静的な検査（配置によらないもの）。戻り値は理由（なければ None）。"""
    W, H = spec["site"]["width_m"], spec["site"]["depth_m"]
    cov = cover_poly(o)
    polys = [v for k, v in ground_parts(o) if k == "poly"] + ([cov] if cov else [])
    if not all(0 <= x <= W and 0 <= z <= H for p in polys for x, z in p):
        return "outside_site"
    if any(polys_intersect_general(p, e) for p in polys for e in excl):
        return "excluded_use"
    if cov is not None and tree_clear is not None:
        if any(SW._poly_intersects_circle(cov, t["x"], t["z"], tree_clear) for t in trees):
            return "near_existing_tree"
    elif any(parts_intersect(a, ("circle", (t["x"], t["z"], TYPES13["tree"]["dims_m"]["x"] / 2.0))) for a in ground_parts(o) for t in trees):
        return "overlap_existing_tree"
    return None


def roof_slots(base_spec, table_slots, bench_slots):
    g = SET13["roof"]
    W, H = base_spec["site"]["width_m"], base_spec["site"]["depth_m"]
    trees = [o for o in base_spec["initial"]["objects"] if o["type"] == "tree"]
    excl = _excluded_polys(base_spec)
    raw = [("roof_table", f"RF_{s['id']}", s["x"], s["z"]) for s in table_slots] + [("roof_bench", f"RF_{s['id']}", s["x"], s["z"]) for s in bench_slots]
    step, half = g["slot_grid_m"], g["dims_m"][0] / 2.0
    k = 0
    z = half
    while z <= H - half + 1e-9:
        x = half
        while x <= W - half + 1e-9:
            k += 1
            raw.append(("roof_grid", f"RF_G{k:03d}", round(x, 3), round(z, 3)))
            x += step
        z += step
    out, rej = [], {}
    for fam, sid, x, z in raw:
        o = {"id": "probe", "type": "roof", "x": x, "z": z, "yaw_deg": 0.0}
        why = _static_reject(o, base_spec, trees, excl, tree_clear=g["tree_clear_m"])
        if why is None and any(math.hypot(x - q["x"], z - q["z"]) < g["slot_dedupe_m"] for q in out):
            why = "dedupe"
        if why:
            rej[f"{fam}:{why}"] = rej.get(f"{fam}:{why}", 0) + 1
            continue
        out.append({"id": sid, "x": x, "z": z, "yaw_deg": 0.0, "for_type": "roof", "family": fam, "near_tree": False})
    by = {}
    for s in out:
        by[s["family"]] = by.get(s["family"], 0) + 1
    return out, {"n": len(out), "by_family": by, "n_raw": len(raw), "rejected": rej, "settings": {k_: g[k_] for k_ in ("dims_m", "post_m", "post_inset_m", "tree_clear_m", "slot_grid_m", "slot_dedupe_m")}}


def stage_slots(base_spec, center_rect):
    g = SET13["stage"]
    if center_rect is None:
        return [], {"n": 0, "reason": "固定の範囲『中央』が決まらない"}
    x0, z0, x1, z1 = center_rect
    w, d = g["dims_m"]
    trees = [o for o in base_spec["initial"]["objects"] if o["type"] == "tree"]
    excl = _excluded_polys(base_spec)
    off = g["slot_gap_m"] + d / 2.0
    sides = {"N": ("x", z1 + off, 180.0), "S": ("x", z0 - off, 0.0), "E": ("z", x1 + off, 270.0), "W": ("z", x0 - off, 90.0)}       # yaw は中央向き（正面が中央の側）
    out, rej = [], {}
    for side, (axis, c, yaw_in) in sides.items():
        lo, hi = (x0, x1) if axis == "x" else (z0, z1)
        t = lo + w / 2.0
        k = 0
        while t <= hi - w / 2.0 + 1e-9:
            k += 1
            x, z = (round(t, 3), round(c, 3)) if axis == "x" else (round(c, 3), round(t, 3))
            probe = {"id": "probe", "type": "stage", "x": x, "z": z, "yaw_deg": yaw_in}
            why = _static_reject(probe, base_spec, trees, excl)
            if why:
                rej[f"{side}:{why}"] = rej.get(f"{side}:{why}", 0) + 1
            else:
                for tag, yaw in (("in", yaw_in), ("out", (yaw_in + 180.0) % 360.0)):
                    out.append({"id": f"ST_{side}{k:02d}_{tag}", "x": x, "z": z, "yaw_deg": yaw, "for_type": "stage", "family": f"stage_{tag}", "side": side, "near_tree": False})
            t += g["slot_step_m"]
    by = {}
    for s in out:
        by[s["side"]] = by.get(s["side"], 0) + 1
    return out, {"n": len(out), "by_side": by, "rejected": rej, "settings": {k_: g[k_] for k_ in ("dims_m", "slot_gap_m", "slot_step_m")}, "center_rect": list(center_rect)}


# ------------------------------------------------------------------------------------ 環境の組み立て
def build_env13(base_spec, profile="E13_base", cs_extra=None):
    """基準の公開の場面定義（CS0）から、v13 の公開環境の spec を作る（写しを返す）。
    cs_extra = {"variants": {領域 ID: {名前: 形}}, "slots": [ベンチの置き場…]} は候補集合 CS1 の追加分で、共通の置き場・形を作った後に重ねる。"""
    prof = env_profile(profile)
    register_catalog()
    O12.register_types()
    s = copy.deepcopy(base_spec)
    s["scene_id"] = base_spec["scene_id"] + "+" + prof["name"]
    crect = fixed_center_rect(base_spec)
    base_bench = [dict(x, for_type=x.get("for_type", "bench")) for x in base_spec.get("slots") or []]
    slots = list(base_bench)
    meta = {"version": REGISTRY13_VERSION, "profile": prof["name"], "center_rect": list(crect) if crect else None, "n_slots": {"bench_base": len(base_bench)}}
    want = set(prof.get("slots") or ())
    tbs, fcs = [], []
    if "tree" in want:
        pts, pm = O12.planting_slots(base_spec)                # 基準の spec だけから作る（v12 と同じ規則）
        slots += pts
        meta["planting"] = pm
        meta["n_slots"]["tree"] = len(pts)
    if "table" in want or "facing" in want:
        tbs, fcs, tm = O12.table_slots(dict(base_spec, slots=base_bench))
        if prof.get("table_center"):                           # 拡張: 芝生の形の候補の上かどうかを静的に見ない版を作り、基準にない分だけ足す（族の名前を分ける）
            nolawn = copy.deepcopy(base_spec)
            for r in nolawn["initial"]["regions"]:
                if r["use"] == "lawn":
                    r["variants"] = {}
            tb2, fc2, tm2 = O12.table_slots(dict(nolawn, slots=base_bench))
            have = {x["id"] for x in tbs + fcs}
            add_t = [dict(x, family="table_center") for x in tb2 if x["id"] not in have]
            add_f = [dict(x, family="facing_center") for x in fc2 if x["id"] not in have]
            add_f = [x for x in add_f if all(math.hypot(x["x"] - q["x"], x["z"] - q["z"]) > 1e-6 for q in base_bench)]
            keep = {x["paired_bench_slot"] for x in add_f}
            add_t = [x for x in add_t if x["paired_bench_slot"] in keep]
            tbs, fcs = tbs + add_t, fcs + add_f
            tm = dict(tm, center_added={"n_tables": len(add_t), "n_facing": len(add_f), "rejected": tm2["rejected"]})
        slots += (tbs if "table" in want else []) + (fcs if "facing" in want else [])
        meta["table"] = tm
        meta["n_slots"].update(table=len(tbs), bench_facing=len(fcs))
    if "roof" in want and (prof["types"].get("roof") or {}).get("available"):
        rfs, rm = roof_slots(base_spec, tbs, [x for x in base_bench if x.get("for_type") == "bench"])
        slots += rfs
        meta["roof"] = rm
        meta["n_slots"]["roof"] = len(rfs)
    if "stage" in want and (prof["types"].get("stage") or {}).get("available"):
        sts, sm = stage_slots(base_spec, crect)
        slots += sts
        meta["stage"] = sm
        meta["n_slots"]["stage"] = len(sts)
    s["slots"] = slots
    if prof.get("paving_region"):
        s["initial"]["regions"].append({"id": "R_pave", "use": "paving", "surface": "paved", "labels": ["舗装（編集できる領域）"], "variant": "none", "shape": None, "variants": O12.paving_variants(base_spec)})
        s["initial"]["regions"][-1]["shape"] = copy.deepcopy(s["initial"]["regions"][-1]["variants"]["none"])
    types = {}
    for t in TYPE_ORDER:
        raw = prof["types"].get(t)
        if raw is None and not any(o["type"] == t for o in base_spec["initial"]["objects"]):
            continue
        types[t] = _type_rule(t, raw or {"available": True}, base_spec)       # 設定にないが初期配置にある種類は、編集できないが測定できる種類として残す
    regions = {r["id"]: {"edit_variant": bool(r.get("variants")) and bool(base_spec["edit_permission"].get("regions", {}).get("edit_variant", True))} for r in s["initial"]["regions"] if r.get("variants")}
    s["rules13"] = {"version": PERMISSION13_VERSION, "registry_version": REGISTRY13_VERSION, "geometry_version": GEOMETRY13_VERSION, "measures_version": MEASURES13_VERSION, "profile": prof["name"], "note": prof.get("note"),
                    "types": types, "regions": regions, "per_proposal": {"normal_max_edits": int(base_spec["edit_permission"]["per_proposal"]["max_edits"]), "typed": copy.deepcopy(prof.get("typed") or {})},
                    "settings": copy.deepcopy(SET13), "v12_settings": copy.deepcopy(O12.SET)}
    # 旧版の読み手のための欄（種類単位の権限。個体別の制限は rules13 にだけある。v13 の編集の適用は permissions13.apply13 を通す）
    ep = copy.deepcopy(base_spec["edit_permission"])
    for t, r in types.items():
        mx = r["max_total"] if r["max_total"] is not None else (r["initial_count"] + r["max_added"] if r["max_added"] is not None else 99)
        ep["types"][t] = {"add": r["add"], "remove": r["remove"]["initial"] != "none" or r["remove"]["added"], "move": r["move"]["initial"] != "none" or r["move"]["added"], "min_count": r["min_total"], "max_count": mx,
                          "note": "種類単位の要約。個体別の制限は rules13"}
    ep["permission_version"] = "pw-edit-permission-e13-v1"
    s["edit_permission"] = ep
    s["settings"] = copy.deepcopy(s["settings"])
    s["settings"]["seat_capacity"] = dict(s["settings"]["seat_capacity"], **{t: TYPES13[t]["seat_capacity"] for t in types if t != "bench"})
    if cs_extra:
        add_v = cs_extra.get("variants") or {}
        for r in s["initial"]["regions"]:
            for name, shp in (add_v.get(r["id"]) or {}).items():
                if name in (r.get("variants") or {}):
                    raise ValueError(f"候補集合の追加の形が、基準の形と同じ名前: {r['id']}.{name}")
                r["variants"][name] = copy.deepcopy(shp)
        have = {x["id"] for x in s["slots"]}
        for x in cs_extra.get("slots") or []:
            if x["id"] in have:
                raise ValueError(f"候補集合の追加の置き場が、共通の置き場と同じ ID: {x['id']}")
            s["slots"].append(dict(x, for_type=x.get("for_type", "bench")))
        meta["cs_extra"] = {"variants": {k: sorted(v) for k, v in add_v.items()}, "n_slots": len(cs_extra.get("slots") or [])}
    meta["env_key"] = env_key13(s)
    return s, meta


def env_key13(spec):
    """環境・権限・寸法・置き場・形・評価規則の版の鍵。どれかが変われば変わる。候補・測定・キャッシュはこの鍵で照合する。"""
    env = copy.deepcopy(spec)
    slots = [{k: x.get(k) for k in ("id", "x", "z", "yaw_deg", "for_type", "family")} for x in env.pop("slots", None) or []]
    env.pop("slots_rule", None)
    return B.fingerprint({"env": env, "slots": slots, "types": {t: {k: v for k, v in d.items() if k not in ("label", "limits")} for t, d in TYPES13.items()},
                          "versions": [REGISTRY13_VERSION, GEOMETRY13_VERSION, PERMISSION13_VERSION, MEASURES13_VERSION]})[:16]


# ------------------------------------------------------------------------------------ 由来
def initial_index(spec):
    return {o["id"]: o for o in spec["initial"]["objects"]}


def provenance(spec, o, init=None):
    """物体の由来: origin（initial／added）と、初期の物体がその場にあるか（in_place）。ID の接頭辞ではなく、公開の初期配置との照合で決める。"""
    init = initial_index(spec) if init is None else init
    b = init.get(o["id"])
    if b is None or b["type"] != o["type"]:
        return {"origin": "added", "in_place": None, "class": "planted" if o["type"] == "tree" else "added"}
    same = abs(b["x"] - o["x"]) < 1e-6 and abs(b["z"] - o["z"]) < 1e-6 and abs(((b.get("yaw_deg", 0.0) - o.get("yaw_deg", 0.0)) + 180) % 360 - 180) < 1e-6
    return {"origin": "initial", "in_place": same, "class": ("existing_in_place" if same else "transplanted") if o["type"] == "tree" else ("initial_in_place" if same else "initial_moved")}


# ------------------------------------------------------------------------------------ 一覧（種類ごとの区別を一つの表にする）
def type_table(spec):
    """種類ごとに、登録・利用可否・初期配置・追加・移動・撤去・個体別の制限・寸法と形・上限・置き場・希望・測定・候補生成 を並べる。"""
    rules = spec.get("rules13") or {}
    slots = spec.get("slots") or []
    out = {}
    for t in list(TYPE_ORDER) + sorted(NOT_IMPLEMENTED):
        d = TYPES13.get(t)
        r = (rules.get("types") or {}).get(t)
        if d is None:
            out[t] = {"registered": False, "status": "type_not_registered", "note": NOT_IMPLEMENTED[t], "wishable": False, "measurable": False, "generates_candidates": False}
            continue
        n_slot = sum(1 for x in slots if x.get("for_type", "bench") == d["slot_type"])
        if r is None:
            out[t] = {"registered": True, "available": False, "status": "type_unavailable_in_env", "initial_count": 0, "wishable": True, "measurable": True, "generates_candidates": False, "dims_m": d["dims_m"], "shape": d["shape"]}
            continue
        can_edit = r["add"] or r["move"]["initial"] != "none" or r["move"]["added"] or r["remove"]["initial"] != "none" or r["remove"]["added"]
        out[t] = {"registered": True, "available": r["available"], "status": "ok" if r["available"] else "type_unavailable_in_env", "initial_count": r["initial_count"], "add": r["add"], "move": r["move"], "remove": r["remove"],
                  "listed_move_ids": r["listed_move_ids"], "listed_remove_ids": r["listed_remove_ids"], "n_protected": len(r["protected_ids"]), "max_total": r["max_total"], "max_added": r["max_added"], "min_total": r["min_total"],
                  "dims_m": d["dims_m"], "shape": d["shape"], "cover": d["cover"], "oriented": d["oriented"], "slot_type": d["slot_type"], "n_slots": n_slot, "id_prefix": d["id_prefix"],
                  "wishable": True, "wish_items": list(d["wish_items"]), "measurable": True, "measure_items": list(d["measure_items"]),
                  "generates_candidates": bool(can_edit and (n_slot > 0 or r["remove"]["initial"] != "none" or r["remove"]["added"])), "limits": d["limits"]}
    return out


HANDOFF = {
    "items": "measures13.ITEMS13（項目 ID・ラベル・単位・尺度・適用範囲・定義・限界）", "evaluator": "measures13.Evaluator13.value(cand, item, scope)・s_of(v, item)（既存の項目は包む前の評価器に渡す）",
    "ops": "permissions13.public_op_spec(scene, state)（FH と提案方式に共通の公開操作仕様）", "validate_apply": "permissions13.apply13(scene, state, ops, named, ledger)（候補生成・適用・FH の検証が同じ関数）",
    "ids": "permissions13.IdLedger（to_json／from_history。提示済みの案から作り直して照合する）", "candidate_format": "cand_id・order・base_id・ops・n_edits・state・physical_key・identity_key・features・change・typed・class・env_key",
    "env": "registry13.build_env13(base_spec, profile, cs_extra)・env_key13(spec)・type_table(spec)", "not_done": "新規項目の解釈（発話→項目）・重み更新・FH の終了判定・比較実行・偽通信は後半",
}
