"""公開環境・現在配置から編集候補を作る（pw-candgen-v3、開発版）。人物の正解・評価側の採点・班別の理想図を参照しない。

1. generate(): v0 と同じ規則・同じ順序（直前の公開配置から 0〜max_edits 個の編集。物理的に同じ配置は最初のものだけ残し、幾何違反を除く）。
   探索上限（候補数・時間）は実行前に決めた値を引数で受け取り、超えたら打ち切って記録する（未発見と、証明された両立不能を区別するため）。
   候補ごとに、編集の種類・加えた／動かした置き場の公開の属性・物理的な変更量を付ける。
2. partial_lawn_variants(): 芝生の最大の形（矩形）から、公開の置き場すべてのベンチ外形＋正面の余地＋余裕の外接矩形を切り欠いた形の候補を1つ足す
   （v2 の large_slotsafe と同じ規則。v2 の解析スクリプトの関数をこのパッケージに写した）。
3. constructive_add(): 「k 台追加」を一つの操作目標として、公開の属性の型（木の近く優先・木から離す・東西に分ける等）ごとに k 台を構成的に置く。
   1案最大2編集という既存の権限は変えず、複数編集の開発条件（別の権限オブジェクト）で適用する。意味上の操作数（1）と変更した実物体数（k）を分けて記録する。
"""
import copy
import itertools
import math
import time

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from . import CANDGEN3_VERSION

BUDGET_DEFAULT = {"max_candidates": 20000, "max_seconds": 600.0}


def change_amount(base_state, new_state):
    """物理的な変更量（公開情報だけ）。"""
    b, n = base_state.objects, new_state.objects
    added = sorted(k for k in n if k not in b)
    removed = sorted(k for k in b if k not in n)
    moved, dist = [], 0.0
    for k in sorted(set(b) & set(n)):
        d = math.hypot(n[k]["x"] - b[k]["x"], n[k]["z"] - b[k]["z"])
        rot = abs(((n[k].get("yaw_deg", 0.0) - b[k].get("yaw_deg", 0.0)) + 180) % 360 - 180)
        if d > 1e-9 or rot > 1e-9:
            moved.append(k)
            dist += d
    area = 0.0
    regs = []
    for rid in sorted(set(base_state.regions) | set(new_state.regions)):
        a0 = SW.shape_area(base_state.regions[rid]["shape"]) if rid in base_state.regions else 0.0
        a1 = SW.shape_area(new_state.regions[rid]["shape"]) if rid in new_state.regions else 0.0
        same = rid in base_state.regions and rid in new_state.regions and base_state.regions[rid]["shape"] == new_state.regions[rid]["shape"]
        if not same:
            regs.append(rid)
            area += abs(a1 - a0)
    return {"objects_added": len(added), "objects_removed": len(removed), "objects_moved": len(moved),
            "objects_changed": len(added) + len(removed) + len(moved), "move_distance_m": round(dist, 3),
            "regions_changed": len(regs), "region_area_change_m2": round(area, 3)}


def classify(scene, cand):
    """候補の種類（公開の属性）。"""
    slots = {s["id"]: s for s in scene.spec.get("slots") or []}
    kinds, attrs = [], []
    for o in cand["ops"]:
        kinds.append({"add_object": "add", "remove_object": "remove", "move_object": "move", "set_region_variant": "region"}[o["op"]])
        if o["op"] in ("add_object", "move_object"):
            s = slots.get(o.get("slot")) or {}
            a = s.get("attrs") or {}
            attrs.append({"slot": o.get("slot"), "near_tree": s.get("near_tree"), "ew": a.get("ew"), "center": a.get("center"), "family": s.get("family")})
    return {"edit_kinds": sorted(kinds) or ["none"], "slot_attrs": attrs}


def generate(scene, base_state, prefix, max_edits=None, budget=None, base_id=None):
    max_edits = scene.spec["edit_permission"]["per_proposal"]["max_edits"] if max_edits is None else max_edits
    bud = dict(BUDGET_DEFAULT, **(budget or {}))
    t0 = time.time()
    singles = CA.single_ops(scene, base_state)
    out, seen, excl = [], set(), {"duplicate": 0, "geometry": 0, "rejected": 0}
    n_combos, n_conf, truncated = 0, 0, None
    for n in range(0, max_edits + 1):
        for c in itertools.combinations(range(len(singles)), n):
            ops = [singles[i] for i in c]
            if any(CA._conflict(a, b) for a, b in itertools.combinations(ops, 2)):
                n_conf += 1
                continue
            rv = [o for o in ops if o["op"] == "set_region_variant"]
            if len(rv) > 1 and len({o["id"] for o in rv}) < len(rv):
                n_conf += 1
                continue
            n_combos += 1
            if len(out) >= bud["max_candidates"]:
                truncated = "max_candidates"
                break
            if time.time() - t0 > bud["max_seconds"]:
                truncated = "max_seconds"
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
            k = CA.physical_key(st)
            if k in seen:
                excl["duplicate"] += 1
                continue
            seen.add(k)
            if scene.geometry_violations(st):
                excl["geometry"] += 1
                continue
            f = scene.features(st)
            f.pop("_masks", None)
            cand = {"cand_id": f"{prefix}{len(out):05d}", "order": len(out), "base_id": base_id, "ops": ops, "n_edits": len(ops),
                    "state": st.to_json(), "physical_key": k, "features": f, "change": change_amount(base_state, st)}
            cand["class"] = classify(scene, cand)
            out.append(cand)
        if truncated:
            break
    feat_keys = {tuple(c["features"][k] for k in SW.FEATURES) for c in out}
    meta = {"version": CANDGEN3_VERSION, "n_single_ops": len(singles), "single_ops_by_kind": _count([o["op"] for o in singles]),
            "n_combos_enumerated": n_combos, "n_combo_conflicts": n_conf, "excluded": excl, "n_valid": len(out),
            "n_geometrically_distinct": len(out), "n_feature_distinct": len(feat_keys), "max_edits": max_edits, "budget": bud,
            "truncated": truncated, "elapsed_sec": round(time.time() - t0, 2),
            "search_note": "打ち切りなしの場合、最大編集数までの全組合せを列挙した（この範囲の未発見＝この候補集合に存在しない）。"
                           "打ち切りあり・最大編集数を超える編集・置き場以外の位置については、未発見であって両立不能の証明ではない"}
    return out, meta


def _count(xs):
    d = {}
    for x in xs:
        d[x] = d.get(x, 0) + 1
    return d


# ------------------------------------------------------------------ 芝生の部分形（v2 の規則を写したもの）
def notched_rect(rect, notches):
    """矩形から、辺に接する矩形の切り欠きを除いた多角形（辺に接しない切り欠き・角にかかる切り欠きは表せないので skipped に返す）。"""
    x0, z0, x1, z1 = rect
    side = {"S": [], "E": [], "N": [], "W": []}
    skipped = []
    for n in notches:
        a0, b0, a1, b1 = max(n[0], x0), max(n[1], z0), min(n[2], x1), min(n[3], z1)
        if a0 >= a1 or b0 >= b1:
            continue
        gaps = {"W": a0 - x0, "E": x1 - a1, "S": b0 - z0, "N": z1 - b1}
        if min(gaps.values()) > 1e-9:          # 辺から 1.0 m 以内の切り欠きは、その辺まで延ばす（細い芝生の帯を残さない一般規則）
            sd = min(gaps, key=gaps.get)
            if gaps[sd] <= 1.0:
                a0, a1, b0, b1 = (x0 if sd == "W" else a0), (x1 if sd == "E" else a1), (z0 if sd == "S" else b0), (z1 if sd == "N" else b1)
        t = [s for s, ok in (("S", b0 <= z0 + 1e-9), ("N", b1 >= z1 - 1e-9), ("W", a0 <= x0 + 1e-9), ("E", a1 >= x1 - 1e-9)) if ok]
        if len(t) != 1:
            skipped.append({"notch": [round(v, 3) for v in n], "touches": t})
            continue
        side[t[0]].append((a0, b0, a1, b1))
    for k in side:      # 同じ辺で重なる切り欠きは一つにまとめる
        merged = []
        key = (lambda n: n[0]) if k in ("S", "N") else (lambda n: n[1])
        for n in sorted(side[k], key=key):
            if merged and ((k in ("S", "N") and n[0] <= merged[-1][2] + 1e-9) or (k in ("E", "W") and n[1] <= merged[-1][3] + 1e-9)):
                m = merged[-1]
                merged[-1] = (min(m[0], n[0]), min(m[1], n[1]), max(m[2], n[2]), max(m[3], n[3]))
            else:
                merged.append(n)
        side[k] = merged
    pts = [(x0, z0)]
    for a0, b0, a1, b1 in sorted(side["S"]):
        pts += [(a0, z0), (a0, b1), (a1, b1), (a1, z0)]
    pts.append((x1, z0))
    for a0, b0, a1, b1 in sorted(side["E"], key=lambda n: n[1]):
        pts += [(x1, b0), (a0, b0), (a0, b1), (x1, b1)]
    pts.append((x1, z1))
    for a0, b0, a1, b1 in sorted(side["N"], key=lambda n: -n[0]):
        pts += [(a1, z1), (a1, b0), (a0, b0), (a0, z1)]
    pts.append((x0, z1))
    for a0, b0, a1, b1 in sorted(side["W"], key=lambda n: -n[1]):
        pts += [(x0, b1), (a1, b1), (a1, b0), (x0, b0)]
    dedup = []
    for p in pts:
        p = (round(p[0], 3), round(p[1], 3))
        if not dedup or dedup[-1] != p:
            dedup.append(p)
    if len(dedup) > 1 and dedup[0] == dedup[-1]:
        dedup.pop()
    return {"type": "polygon", "pts": [[x, z] for x, z in dedup]}, skipped


def partial_lawn_variants(spec, source_variant="large", name="large_slotsafe"):
    """各芝生領域の source_variant（矩形）から、公開の置き場を避ける形の候補を1つ加えた環境データを返す（P001・希望・評価結果を見ない）。"""
    spec = copy.deepcopy(spec)
    st = spec["settings"]
    pad = st["obstacle_clearance_m"]
    info = []
    for r in spec["initial"]["regions"]:
        if r["use"] != "lawn" or source_variant not in (r.get("variants") or {}):
            continue
        lg = r["variants"][source_variant]
        if lg["type"] != "rect":
            info.append({"region": r["id"], "skipped": "source variant is not a rectangle"})
            continue
        notches = []
        for s in spec["slots"]:
            o = {"id": "p", "type": "bench", "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}
            poly = SW.object_poly(o, pad)[0] + SW.front_zone_poly(o, st["front_clear_m"] + pad)
            xs, zs = [p[0] for p in poly], [p[1] for p in poly]
            notches.append((min(xs), min(zs), max(xs), max(zs)))
        shp, skipped = notched_rect((lg["x0"], lg["z0"], lg["x1"], lg["z1"]), notches)
        r["variants"][name] = shp
        info.append({"region": r["id"], "area_source": SW.shape_area(lg), "area_new": round(SW.shape_area(shp), 3), "n_vertices": len(shp["pts"]),
                     "skipped_notches": skipped,
                     "note": "辺に接しない切り欠き（内側の置き場）は表せないので除いていない" if skipped else None})
    return spec, info


def add_variant_to_state(state, spec, name="large_slotsafe"):
    """基準案の領域にも同じ形の候補を加える（現在の形は変えない）。"""
    st = SW.State(list(state.objects.values()), list(state.regions.values()))
    for r in spec["initial"]["regions"]:
        if name in (r.get("variants") or {}) and r["id"] in st.regions:
            st.regions[r["id"]].setdefault("variants", {})[name] = copy.deepcopy(r["variants"][name])
    return st


# ------------------------------------------------------------------ 複数台の構成的な追加（一つの操作目標）
TEMPLATES = {
    "near_tree_first": "木の近くの置き場を先に使う",
    "away_from_tree_first": "木から離れた置き場を先に使う",
    "west_first": "西側の置き場を先に使う",
    "east_first": "東側の置き場を先に使う",
    "split_east_west": "東西に同数ずつ分ける（k が奇数なら西を1台多く）",
    "center_preserving": "中央の範囲の外の置き場を先に使う（中央の範囲が未定義なら生成しない）",
    "center_using": "中央の範囲の内の置き場を先に使う（同上）",
}


def multi_permission(scene, k_add):
    """複数編集の開発条件（別の権限オブジェクト。環境データの権限は変えない）。"""
    perm = copy.deepcopy(scene.spec["edit_permission"])
    perm["permission_version"] = perm.get("permission_version", "") + "+multi-dev"
    perm["per_proposal"] = {"max_edits": k_add, "note": "複数台の追加を一つの操作目標として扱う開発条件。既存の1案最大2編集とは別"}
    return perm


def constructive_add(scene, base_state, k, per_scope=None, prefix="M_", max_count_override=None):
    """k 台の追加を型ごとに構成する。per_scope={'東': a, '西': b} の指定があれば、その台数を各範囲に置く型だけ作る。
    置き場の順は、型の優先 → 既に選んだ台・既存の台からの最小距離が大きい順（同点は置き場の並び順）。1台ずつ置いて利用可能性を確かめる。"""
    perm = multi_permission(scene, k)
    cur = sum(1 for o in base_state.objects.values() if o["type"] == "bench")
    if max_count_override is not None:
        perm["types"]["bench"]["max_count"] = max_count_override
    cap = perm["types"]["bench"]["max_count"]
    occupied = {o.get("slot") for o in base_state.objects.values() if o.get("slot")}
    free = [s for s in scene.spec["slots"] if s["id"] not in occupied]
    idx = {s["id"]: i for i, s in enumerate(scene.spec["slots"])}

    def pref(name, s):
        a = s.get("attrs") or {}
        return {"near_tree_first": 0 if s.get("near_tree") else 1, "away_from_tree_first": 1 if s.get("near_tree") else 0,
                "west_first": 0 if a.get("ew") == "西" else 1, "east_first": 0 if a.get("ew") == "東" else 1,
                "center_preserving": 0 if a.get("center") == "out" else 1, "center_using": 0 if a.get("center") == "in" else 1}.get(name, 0)

    def place(order_fn, quota=None):
        st = SW.State(list(base_state.objects.values()), list(base_state.regions.values()))
        ops, used, skipped = [], [], []
        ids = CA._next_ids(base_state, k)
        remain = dict(quota) if quota else None
        pool = list(free)
        while len(ops) < k and pool:
            benches = [o for o in st.objects.values() if o["type"] == "bench"]
            def dmin(s):
                return min((math.hypot(s["x"] - b["x"], s["z"] - b["z"]) for b in benches), default=1e9)
            cands = pool if remain is None else [s for s in pool if remain.get((s.get("attrs") or {}).get("ew"), 0) > 0]
            if not cands:
                break
            s = min(cands, key=lambda s: (order_fn(s), -round(dmin(s), 6), idx[s["id"]]))
            pool = [q for q in pool if q is not s]
            op = {"op": "add_object", "type": "bench", "id": ids[len(ops)], "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}
            st2, log = SW.apply_edits(scene, st, [op], permission=perm)
            if log[0]["result"] != "applied":
                skipped.append({"slot": s["id"], "reason": log[0].get("reason")})
                if log[0].get("reason") == "max_count":
                    break
                continue
            before, chk = scene.object_checks(st), scene.object_checks(st2)
            blocks = [b for b, c in before.items() if c["available"] and not chk[b]["available"]]
            if scene.geometry_violations(st2) or not chk[op["id"]]["available"] or blocks:
                skipped.append({"slot": s["id"], "reason": "unavailable_or_blocks_existing", "detail": chk[op["id"]]["reasons"][:2] + blocks[:2]})
                continue
            st = st2
            ops.append(op)
            used.append(s["id"])
            if remain is not None:
                remain[(s.get("attrs") or {}).get("ew")] -= 1
        return st, ops, used, skipped

    out = []
    geo_center_defined = any((s.get("attrs") or {}).get("center") in ("in", "out") for s in scene.spec["slots"])
    if per_scope:
        plans = [("per_scope_near_tree_first", lambda s: pref("near_tree_first", s), dict(per_scope)),
                 ("per_scope_away_from_tree_first", lambda s: pref("away_from_tree_first", s), dict(per_scope))]
    else:
        plans = []
        for name in TEMPLATES:
            if name in ("center_preserving", "center_using") and not geo_center_defined:
                continue
            if name == "split_east_west":
                plans.append((name, lambda s: 0, {"西": (k + 1) // 2, "東": k // 2}))
            else:
                plans.append((name, (lambda nm: (lambda s: pref(nm, s)))(name), None))
    seen = set()
    for name, fn, quota in plans:
        st, ops, used, skipped = place(fn, quota)
        key = CA.physical_key(st)
        f = scene.features(st)
        f.pop("_masks", None)
        rec = {"cand_id": f"{prefix}{name}", "order": len(out), "template": name, "ops": ops, "n_edits": len(ops), "semantic_ops": 1,
               "semantic": {"op": "add_benches", "k_requested": k, "per_scope": per_scope, "template": name},
               "k_placed": len(ops), "complete": len(ops) == k, "slots_used": used, "skipped": skipped, "state": st.to_json(), "physical_key": key,
               "features": f, "change": change_amount(base_state, st), "duplicate_of": None,
               "permission": {"version": perm["permission_version"], "max_edits": k, "bench_max_count": cap, "benches_before": cur}}
        if key in seen:
            rec["duplicate_of"] = next(o["cand_id"] for o in out if o["physical_key"] == key)
        seen.add(key)
        rec["class"] = classify(scene, rec)
        out.append(rec)
    return out, {"version": CANDGEN3_VERSION, "k": k, "per_scope": per_scope, "n_templates": len(plans), "n_complete": sum(1 for o in out if o["complete"]),
                 "n_distinct_layouts": len({o["physical_key"] for o in out}), "n_free_slots": len(free), "bench_max_count": cap,
                 "note": "型は公開の属性だけで決める。人物の希望に合う型を選ぶのは採点（select3）で、生成では選ばない"}
