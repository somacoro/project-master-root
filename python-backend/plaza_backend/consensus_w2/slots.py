"""ベンチの置き場の拡張（pw-slots-expand-v1、開発版）。希望・模擬の正解・評価結果を見ずに、公開の場面定義だけから再現可能な規則で決める。

既存の置き場（scene.spec["slots"]）はそのまま残し、次の三つの規則で候補位置を作ってから、物理的に有効なものだけを足す。
  E1 敷地の縁: 4辺それぞれ、縁から inset_m（ベンチの奥行きの半分 0.4 + 余裕 0.5 = 0.9 m）内側、角から start_m（2.0 m）から spacing_m（4.0 m）おき。
     向きは敷地の内側（南辺 yaw 0・北辺 180・西辺 90・東辺 270）。
  E2 木の周り: 各木の中心から ring_m（2.25 m、既存の木の脇の置き場と同じ距離）で東西南北の4点。向きは木と反対側（外向き）。
  E3 通路・植栽の縁: 用途 path・planting の矩形の各辺の外側 inset_m、辺に沿って spacing_m おき。向きは領域と反対側。
有効性（場面の初期配置からベンチをすべて除き、木は残し、芝生は最小の形の候補にした状態で判定）:
  ベンチと正面の余地（0.6 m）が敷地内・木と重ならない・正面が木で塞がれない・通路や植栽の上でない・最小の芝生の上でない。
重複: 既存の置き場、または先に作った新しい置き場から dedupe_m（1.5 m）以内の点は捨てる（生成順は E1 南北西東 → E2 木のID順・東西北南 → E3 領域ID順）。
木の近く（near_tree）は既存と同じ規則（最も近い木の中心から rest_tree_dist_m 以内）。独立した回転・芝生の部分的な形は足さない。
"""
import copy
import math

from ..consensus_w import scene_w as SW
from . import SLOTS_VERSION

RULE = {"version": SLOTS_VERSION, "inset_m": 0.9, "start_m": 2.0, "spacing_m": 4.0, "ring_m": 2.25, "dedupe_m": 1.5,
        "families": ["E1_site_edge", "E2_tree_ring", "E3_path_planting_edge"],
        "validity_state": "初期配置からベンチを全て除き、木は残し、芝生は最小の形の候補",
        "not_added": ["独立した回転（向きは規則で決める）", "芝生の部分的な形", "木の移動・新しい種類"]}


def _edge_points(L, start, spacing):
    pts, t = [], start
    while t <= L - start + 1e-9:
        pts.append(round(t, 3))
        t += spacing
    return pts


def raw_positions(scene):
    W, H = scene.W, scene.H
    r = RULE
    out = []
    for x in _edge_points(W, r["start_m"], r["spacing_m"]):
        out.append(("E1", "S", x, r["inset_m"], 0.0))
    for x in _edge_points(W, r["start_m"], r["spacing_m"]):
        out.append(("E1", "N", x, H - r["inset_m"], 180.0))
    for z in _edge_points(H, r["start_m"], r["spacing_m"]):
        out.append(("E1", "W", r["inset_m"], z, 90.0))
    for z in _edge_points(H, r["start_m"], r["spacing_m"]):
        out.append(("E1", "E", W - r["inset_m"], z, 270.0))
    trees = sorted((o for o in scene.spec["initial"]["objects"] if o["type"] == "tree"), key=lambda o: o["id"])
    for t in trees:
        for tag, dx, dz, yaw in (("E", 1, 0, 90.0), ("W", -1, 0, 270.0), ("N", 0, 1, 0.0), ("S", 0, -1, 180.0)):
            out.append(("E2", f"{t['id']}{tag}", t["x"] + dx * r["ring_m"], t["z"] + dz * r["ring_m"], yaw))
    for reg in sorted(scene.spec["initial"]["regions"], key=lambda q: q["id"]):
        if reg["use"] not in ("path", "planting") or reg["shape"]["type"] != "rect":
            continue
        s = reg["shape"]
        x0, z0, x1, z1 = s["x0"], s["z0"], s["x1"], s["z1"]
        for x in _edge_points(x1 - x0, min(r["start_m"], (x1 - x0) / 2), r["spacing_m"]):
            out.append(("E3", f"{reg['id']}S", x0 + x, z0 - r["inset_m"], 180.0))
            out.append(("E3", f"{reg['id']}N", x0 + x, z1 + r["inset_m"], 0.0))
        for z in _edge_points(z1 - z0, min(r["start_m"], (z1 - z0) / 2), r["spacing_m"]):
            out.append(("E3", f"{reg['id']}W", x0 - r["inset_m"], z0 + z, 270.0))
            out.append(("E3", f"{reg['id']}E", x1 + r["inset_m"], z0 + z, 90.0))
    return out


def validity_state(scene):
    regs = []
    for reg in scene.spec["initial"]["regions"]:
        reg = copy.deepcopy(reg)
        if reg.get("variants"):
            smallest = min(reg["variants"], key=lambda k: SW.shape_area(reg["variants"][k]))
            reg["shape"] = copy.deepcopy(reg["variants"][smallest])
            reg["variant"] = smallest
        regs.append(reg)
    objs = [o for o in scene.spec["initial"]["objects"] if o["type"] != "bench"]
    return SW.State(objs, regs)


def expand(scene):
    st = validity_state(scene)
    existing = list(scene.spec["slots"])
    kept, rejected = [], []
    trees = [o for o in st.objects.values() if o["type"] == "tree"]
    for i, (fam, tag, x, z, yaw) in enumerate(raw_positions(scene)):
        sid = f"X{fam[1]}_{tag}_{i:03d}"
        probe = {"id": "probe", "type": "bench", "x": round(x, 3), "z": round(z, 3), "yaw_deg": yaw}
        tmp = SW.State(list(st.objects.values()) + [probe], list(st.regions.values()))
        chk = scene.object_checks(tmp)["probe"]
        reasons = list(chk["reasons"])
        near = [q for q in existing + kept if math.hypot(q["x"] - probe["x"], q["z"] - probe["z"]) < RULE["dedupe_m"]]
        if near:
            reasons.append(f"near_existing_or_earlier:{near[0]['id']}")
        if reasons:
            rejected.append({"id": sid, "family": fam, "x": probe["x"], "z": probe["z"], "yaw_deg": yaw, "reasons": reasons})
            continue
        dmin = min((math.hypot(probe["x"] - t["x"], probe["z"] - t["z"]) for t in trees), default=float("inf"))
        kept.append({"id": sid, "x": probe["x"], "z": probe["z"], "yaw_deg": yaw, "near_tree": dmin <= scene.st["rest_tree_dist_m"],
                     "note": f"{fam} {tag}（{SLOTS_VERSION}）", "family": fam})
    return kept, rejected


def expanded_spec(scene):
    kept, rejected = expand(scene)
    spec = copy.deepcopy(scene.spec)
    spec["slots"] = list(scene.spec["slots"]) + [{k: v for k, v in s.items() if k != "family"} for s in kept]
    spec["slots_expansion"] = {"rule": RULE, "n_existing": len(scene.spec["slots"]), "n_added": len(kept), "n_rejected": len(rejected)}
    return spec, kept, rejected
