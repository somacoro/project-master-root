"""公開環境の定義と、探索に使う候補の分離（pw-env-candidates-v1、開発版・未採用）。v10 の surface10.PublicEnv を継承する。

公開環境から決めるもの（PublicEnv11。候補を足しても変えない）:
  site        … 敷地の外接矩形・出入口・目印・既存物体・編集権限（追加・移動・撤去できる種類、1 案の編集数の上限、台数の上限）
  fixed_scopes… 固定の地理的範囲（東・西・南・北・中央・外周）。基準の場面定義から一度だけ決める
  use_regions … 編集で形が変わる用途領域（芝生）と、変わらない領域（敷地の外・施設など）
  center_space… 「敷地の中心点を含む、イベントに使える面の連結成分」という測定量の定義。固定の『中央』とは別の量で、範囲で切らない
  surface     … 地表の種類（土・芝生・硬質舗装・不明）と層。編集操作にあるのは芝生の形の切替だけで、舗装を新設する編集はない
  scales      … 満足度の尺度（項目ごとの lo・hi）、単位、幾何条件（幅 6 m の開口、余白 0.5 m、木の近く 3.5 m、格子 0.5 m）
探索のために足すもの（CandidateSpace。公開の情報だけから作る）:
  variants    … 芝生の形の候補（既存の 5 形＋ lawn_variants で作る矩形）
  slots       … 物体の置き場（既存の 35＋ gen_slots で作る置き場）
  typed       … 型を限った複数編集（対象の移動 1＋増設 2 など。generate_typed）
理想図・私的条件・評価側の採点・成功例の座標は使わない。生成の設定値は条件書（prereg_v11.json の researcher_settings.new_in_v11）で先に固定した。
"""
import copy
import itertools
import math
import time

import numpy as np

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w2 import slots as SLT2
from ..consensus_w3 import boundary as B
from ..consensus_w3 import candgen3 as CG
from ..consensus_w3 import slots3 as SL3
from ..consensus_w7.fast7 import largest_component_fast
from ..consensus_w9 import move9 as MV9
from ..consensus_w10 import surface10 as SF10

ENV11_VERSION = "pw-env-candidates-v1"
GEN = {"slot_edge_offset_m": 0.75, "slot_edge_spacing_m": 3.0, "slot_edge_start_m": 1.5, "slot_neighbor_dist_m": 3.0, "slot_dedupe_m": 2.0, "slot_cap_per_family": 60,
       "lawn_sizes_m": (13.0, 21.0, 27.0), "lawn_anchors": ("W", "C", "E"), "typed_max_candidates": 60000}


# ------------------------------------------------------------------------------------ 測定量: 中心を含む連結空間
def center_space(scene, state, min_width_m=None):
    """敷地の中心点を含む、イベントに使える面（幅の条件を通した後）の連結成分の面積。中心のセルが使えない時は 0 とし、理由を返す。固定の『中央』で切らない。"""
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    g = scene.grid
    w = scene.st["event_min_width_m"] if min_width_m is None else float(min_width_m)
    usable = scene.use_mask(st, tuple(scene.st["event_uses"])) & ~scene.use_mask(st, ("path", "planting")) & ~scene.obstacle_mask(st, scene.st["obstacle_clearance_m"])
    opened = SW.opening_square(usable, w, g.c)
    j, i = int(np.argmin(np.abs(g.Z[:, 0] - scene.H / 2))), int(np.argmin(np.abs(g.X[0, :] - scene.W / 2)))
    n_big, _ = largest_component_fast(opened)
    if not opened[j, i]:
        return {"area_m2": 0.0, "center_usable": False, "largest_component_m2": round(n_big * g.cell_area, 4), "min_width_m": w, "reason": "敷地の中心のセルが、幅の条件を通した利用可能な面にない"}
    lab = np.zeros(opened.shape, dtype=bool)
    lab[j, i] = True
    stack = [(j, i)]
    nz, nx = opened.shape
    while stack:
        a, b = stack.pop()
        for u, v in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
            if 0 <= u < nz and 0 <= v < nx and opened[u, v] and not lab[u, v]:
                lab[u, v] = True
                stack.append((u, v))
    return {"area_m2": round(float(lab.sum()) * g.cell_area, 4), "center_usable": True, "largest_component_m2": round(n_big * g.cell_area, 4), "min_width_m": w,
            "is_largest_component": int(lab.sum()) == int(n_big)}


class PublicEnv11(SF10.PublicEnv):
    """公開環境の定義（v10 の PublicEnv に、層ごとの記述と、中心を含む連結空間の測定量を足す）。"""
    version11 = ENV11_VERSION

    def layers(self):
        sp = self.spec
        perm = sp["edit_permission"]
        return {
            "site": {"width_m": sp["site"]["width_m"], "depth_m": sp["site"]["depth_m"], "entries": copy.deepcopy(sp["site"].get("entries") or []), "landmarks": copy.deepcopy(sp["site"].get("landmarks") or []),
                     "existing_objects": {t: sum(1 for o in sp["initial"]["objects"] if o["type"] == t) for t in sorted({o["type"] for o in sp["initial"]["objects"]})},
                     "edit_permission": {"types": copy.deepcopy(perm["types"]), "regions": copy.deepcopy(perm.get("regions")), "max_edits_per_proposal": perm["per_proposal"]["max_edits"]}},
            "fixed_scopes": SF10._scopes_json(self.scopes),
            "use_regions": {"fixed": copy.deepcopy(self.fixed_regions), "variable": copy.deepcopy(self.editable_regions)},
            "center_space": {"definition": "敷地の中心点を含む、イベントに使える面（幅 event_min_width_m の開口を通した後）の 4 近傍の連結成分の面積。範囲で切らない",
                             "distinct_from": "event_area@中央（固定の地理的範囲『中央』で切ってから数える。上限は範囲の面積）", "center_point": [sp["site"]["width_m"] / 2, sp["site"]["depth_m"] / 2]},
            "surface": {"kinds": ["soil", "lawn", "paved", "unknown"], "layers": [{k: o.get(k) for k in ("id", "surface", "artificial", "basis")} for o in self.surface_layers],
                        "editable": "芝生の形の切替（set_region_variant）だけ。舗装を新設・撤去する編集操作はない。芝生を小さくすると、その下の地表（土、または層で指定した舗装）が露出する"},
            "scales": {"norm": copy.deepcopy(self.norm), "norm_source": self.norm_source, "units": {"lawn_area": "m2", "event_area": "m2", "seats": "席", "rest_seats": "席", "bench_count": "台"},
                       "geometry": {k: sp["settings"].get(k) for k in ("event_min_width_m", "obstacle_clearance_m", "front_clear_m", "rest_tree_dist_m", "seat_capacity", "grid_m")}},
            "exploration_candidates": {"note": "形の候補・置き場・型を限った編集は CandidateSpace が持つ。ここ（環境の定義）には入れない", "base": {"variants": {r["id"]: r["variants_in_base"] for r in self.editable_regions},
                                                                                                              "n_slots": len(sp.get("slots") or [])}},
            "fingerprint": self.fingerprint(), "version": ENV11_VERSION}

    def measures(self, scene, state):
        """固定の『中央』のイベント面積と、中心を含む連結空間を、別の量として返す（評価器を通さず、配置から直接数える）。"""
        return {"center_space": center_space(scene, state)}


# ------------------------------------------------------------------------------------ 探索候補: 置き場
def _edge_slots(scene, state, g):
    out = []
    for r in sorted(state.regions.values(), key=lambda r: r["id"]):
        if r["use"] != "lawn" or SW.shape_area(r["shape"]) <= 0:
            continue
        poly = SW.shape_poly(r["shape"])
        cx, cz = sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)
        for k in range(len(poly)):
            (x1, z1), (x2, z2) = poly[k], poly[(k + 1) % len(poly)]
            L = math.hypot(x2 - x1, z2 - z1)
            if L < 1e-9:
                continue
            tx, tz = (x2 - x1) / L, (z2 - z1) / L
            nx, nz = tz, -tx
            mx, mz = (x1 + x2) / 2, (z1 + z2) / 2
            if (mx - cx) * nx + (mz - cz) * nz < 0:
                nx, nz = -nx, -nz                                   # 外向きの法線
            t = g["slot_edge_start_m"]
            while t <= L - g["slot_edge_start_m"] + 1e-9:
                out.append(("E", f"{r['id']}e{k}", round(x1 + tx * t + nx * g["slot_edge_offset_m"], 3), round(z1 + tz * t + nz * g["slot_edge_offset_m"], 3), SL3._yaw_of(-nx, -nz)))
                t += g["slot_edge_spacing_m"]
    return out


def _neighbor_slots(state, g):
    out = []
    d = g["slot_neighbor_dist_m"]
    for oid in sorted(k for k, o in state.objects.items() if o["type"] == "bench"):
        o = state.objects[oid]
        for tag, (dx, dz) in (("E", (d, 0.0)), ("W", (-d, 0.0)), ("N", (0.0, d)), ("S", (0.0, -d))):
            out.append(("N", f"{oid}{tag}", round(o["x"] + dx, 3), round(o["z"] + dz, 3), o.get("yaw_deg", 0.0)))
    return out


def gen_slots(scene, base_state, families=("E", "N"), settings=None):
    """公開の配置（基準案）から置き場を作る。E＝芝生の各辺の外側、N＝各ベンチの東西南北。戻り値: (置き場の一覧, 記録)。
    有効性は既存の規則と同じ状態（ベンチを全て除き、木は残し、芝生は最小の形）で、基準案の芝生の形の上でないことも確かめる。"""
    g = dict(GEN, **(settings or {}))
    t0 = time.time()
    st = base_state if isinstance(base_state, SW.State) else SW.State.from_json(base_state)
    raw = (_edge_slots(scene, st, g) if "E" in families else []) + (_neighbor_slots(st, g) if "N" in families else [])
    vst = SLT2.validity_state(scene)
    lawn_now = [SW.shape_poly(r["shape"]) for r in st.regions.values() if r["use"] == "lawn" and SW.shape_area(r["shape"]) > 0]
    geo = scene_scopes(scene)
    existing = [dict(s) for s in (scene.spec.get("slots") or [])]
    chosen, rejected, n_fam = [], [], {"E": 0, "N": 0}
    from ..consensus_w3.env import polys_intersect_general
    for i, (fam, tag, x, z, yaw) in enumerate(raw):
        sid = f"G{fam}_{tag}_{i:03d}"
        probe = {"id": "probe", "type": "bench", "x": x, "z": z, "yaw_deg": yaw}
        reasons = []
        if not (0 < x < scene.W and 0 < z < scene.H):
            reasons.append("outside_site")
        else:
            tmp = SW.State(list(vst.objects.values()) + [probe], list(vst.regions.values()))
            reasons += list(scene.object_checks(tmp)["probe"]["reasons"])
            if scene.geometry_violations(tmp):
                reasons.append("geometry_violation")
            fp = SW.object_poly(probe)[0]
            if any(polys_intersect_general(fp, lp) for lp in lawn_now):
                reasons.append("on_current_lawn")
        if not reasons and any(math.hypot(x - q["x"], z - q["z"]) < g["slot_dedupe_m"] for q in existing + chosen):
            reasons.append("near_existing_or_chosen_slot")
        if not reasons and n_fam[fam] >= g["slot_cap_per_family"]:
            reasons.append("cap_per_family")
        if reasons:
            rejected.append({"id": sid, "family": fam, "x": x, "z": z, "reasons": sorted(set(reasons))})
            continue
        a = SL3.slot_attributes(scene, x, z, geo)
        n_fam[fam] += 1
        chosen.append({"id": sid, "x": x, "z": z, "yaw_deg": yaw, "near_tree": bool(a["near_tree"]), "note": f"生成（{ENV11_VERSION}。族 {fam}）", "family": f"gen_{fam}", "attrs": a,
                       "covered_by_lawn_variants": SL3._covered_by(scene, probe)})
    reasons = {}
    for x in rejected:
        reasons[x["reasons"][0].split(":")[0]] = reasons.get(x["reasons"][0].split(":")[0], 0) + 1
    return chosen, {"version": ENV11_VERSION, "settings": {k: g[k] for k in g if k.startswith("slot_")}, "families": list(families), "n_raw": len(raw), "n_added": len(chosen), "n_rejected": len(rejected),
                    "rejected_reasons": reasons, "by_family": dict(n_fam), "n_existing": len(existing), "elapsed_sec": round(time.time() - t0, 3),
                    "not_used": ["人物の理想図・私的条件", "評価側の採点", "過去の診断で条件を満たした候補の座標"]}


def scene_scopes(scene):
    from ..consensus_w2 import geo as G
    return G.geo_scopes(scene)


# ------------------------------------------------------------------------------------ 探索候補: 芝生の形
def lawn_variants(env, region_id=None, settings=None):
    """固定の範囲『中央』の矩形の中に、辺の長さ lawn_sizes_m の矩形を、東西 3 通り × 南北 3 通りに寄せて置いた形の候補。既存の形と同じものは作らない。"""
    g = dict(GEN, **(settings or {}))
    x0, z0, x1, z1 = env.scopes["中央"]["rect"]
    reg = next(r for r in env.spec["initial"]["regions"] if r.get("variants") and (region_id is None or r["id"] == region_id))
    have = {B.canonical(v) for v in reg["variants"].values()}
    out, skipped = {}, []
    for w, d in itertools.product(g["lawn_sizes_m"], repeat=2):
        if w > (x1 - x0) + 1e-9 or d > (z1 - z0) + 1e-9:
            continue
        for ax, az in itertools.product(g["lawn_anchors"], repeat=2):
            xa = {"W": x0, "C": (x0 + x1 - w) / 2, "E": x1 - w}[ax]
            za = {"W": z0, "C": (z0 + z1 - d) / 2, "E": z1 - d}[az]
            shp = {"type": "rect", "x0": round(xa, 3), "z0": round(za, 3), "x1": round(xa + w, 3), "z1": round(za + d, 3)}
            name = f"g{int(w)}x{int(d)}_{ax}{az}"
            if B.canonical(shp) in have:
                skipped.append(name)
                continue
            have.add(B.canonical(shp))
            out[name] = shp
    return {reg["id"]: out}, {"region": reg["id"], "n_generated": len(out), "skipped_same_as_existing_or_duplicate": skipped, "sizes_m": list(g["lawn_sizes_m"]), "anchors": list(g["lawn_anchors"]),
                              "within": [x0, z0, x1, z1], "note": "東西の寄せ W・C・E × 南北の寄せ（W＝南寄せ、C＝中央、E＝北寄せ）"}


# ------------------------------------------------------------------------------------ 探索候補: 型を限った複数編集
def generate_typed(scene, base_state, prefix, base_id, target_id, named_ids=(), seen_identity=(), start_order=0, max_candidates=None, with_variant=None, slot_filter=None):
    """型を限った 3 編集: 対象のベンチの移動 1 件＋増設 2 件（with_variant に形の名前の一覧を渡すと、芝生の形の切替 1 件＋対象の移動 1 件＋増設 1 件）。
    一般の 3 編集は列挙しない。重複除去は名指しの ID の位置を含む鍵。seen_identity は、既にある候補（CS0）の鍵。"""
    cap = GEN["typed_max_candidates"] if max_candidates is None else max_candidates
    t0 = time.time()
    singles = CA.single_ops(scene, base_state)
    if slot_filter is not None:                                   # 置き場を限る（例: 既存の置き場だけ）
        singles = [o for o in singles if not o.get("slot") or slot_filter(o["slot"])]
    moves = [o for o in singles if o["op"] == "move_object" and o.get("id") == target_id]
    adds = [o for o in singles if o["op"] == "add_object"]
    variants = [o for o in singles if o["op"] == "set_region_variant" and (with_variant is None or o["variant"] in with_variant)] if with_variant is not None else []
    seen = set(seen_identity)
    out, excl, n_enum, truncated = [], {"slot_conflict": 0, "rejected": 0, "duplicate_identity": 0, "geometry": 0}, 0, None
    if with_variant is None:
        combos = ((a, b, mv) for mv in moves for a, b in itertools.combinations(adds, 2))
        typ = "move_target+add+add"
    else:
        combos = ((v, a, mv) for v in variants for mv in moves for a in adds)
        typ = "variant+move_target+add"
    for ops in combos:
        slots = [o.get("slot") for o in ops if o.get("slot")]
        if len(set(slots)) < len(slots):
            excl["slot_conflict"] += 1
            continue
        n_enum += 1
        if len(out) >= cap:
            truncated = "max_candidates"
            break
        ops = [dict(o) for o in ops]
        ids = CA._next_ids(base_state, sum(1 for o in ops if o["op"] == "add_object"))
        for o in ops:
            if o["op"] == "add_object":
                o["id"] = ids.pop(0)
        st, log = SW.apply_edits(scene, base_state, ops)
        if any(l["result"] != "applied" for l in log):
            excl["rejected"] += 1
            continue
        k = MV9.identity_key(st, named_ids)
        if k in seen:
            excl["duplicate_identity"] += 1
            continue
        seen.add(k)
        if scene.geometry_violations(st):
            excl["geometry"] += 1
            continue
        f = scene.features(st)
        f.pop("_masks", None)
        cand = {"cand_id": f"{prefix}{start_order + len(out):05d}", "order": start_order + len(out), "base_id": base_id, "ops": ops, "n_edits": len(ops), "state": st.to_json(), "physical_key": CA.physical_key(st),
                "identity_key": k, "features": f, "change": CG.change_amount(base_state, st), "typed": typ}
        cand["class"] = CG.classify(scene, cand)
        out.append(cand)
    return out, {"version": ENV11_VERSION, "type": typ, "target_id": target_id, "n_moves_of_target": len(moves), "n_adds": len(adds), "n_variants": len(variants), "n_enumerated": n_enum, "excluded": excl,
                 "n_valid": len(out), "n_physical_layouts": len({c["physical_key"] for c in out}), "max_candidates": cap, "truncated": truncated, "elapsed_sec": round(time.time() - t0, 2)}


# ------------------------------------------------------------------------------------ 候補集合の照合
def ops_signature(cand):
    """編集の内容の鍵（追加は位置、移動・撤去は ID と行き先、形の切替は領域と形の名前）。新しく付いた ID は鍵に入れない。"""
    sig = []
    for o in cand["ops"]:
        if o["op"] == "add_object":
            sig.append(("add", o.get("type"), round(o["x"], 3), round(o["z"], 3)))
        elif o["op"] == "move_object":
            sig.append(("move", o["id"], round(o["x"], 3), round(o["z"], 3)))
        elif o["op"] == "remove_object":
            sig.append(("remove", o["id"]))
        else:
            sig.append((o["op"], o.get("id"), o.get("variant")))
    return tuple(sorted(sig))


def common_key(cand, named_ids=()):
    """共通候補の対応付けの鍵: 名指しの ID の位置を含む配置の鍵と、編集の内容。"""
    return (cand.get("identity_key") or MV9.identity_key(cand["state"], named_ids), ops_signature(cand))


carry_over = SF10.rebase_state
extend_candidates = SF10.extend_candidates
