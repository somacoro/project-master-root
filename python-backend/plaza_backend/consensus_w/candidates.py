"""公開情報だけからの共通候補の生成（pw-dev-v0）。

A（人物内等重み）と B（公開発話で更新した重み）で同じ候補を再評価するため、候補は重みを使わずに一度だけ作り、
配置・ID・順序・特徴量・ハッシュを保存して固定する（同じ乱数種だけでは同一性の証明にならないので、内容のハッシュで確かめる）。
生成の規則: 直前の案の公開配置から、編集権限の範囲で 0〜max_edits 個の編集（領域の形の候補の切り替え・ベンチの追加・削除・移動）を
組み合わせ、物理的に同じ配置は最初のもの（編集の少ないもの・生成順の先）だけを残し、幾何の違反（敷地外・重なり）を除く。
"""
import itertools

from .scene_w import State, apply_edits, sha


def _slot(scene, sid):
    return next(s for s in scene.spec["slots"] if s["id"] == sid)


def single_ops(scene, state):
    perm = scene.spec["edit_permission"]
    ops = []
    if perm.get("regions", {}).get("edit_variant"):
        for rid in sorted(state.regions):
            r = state.regions[rid]
            for v in sorted(r.get("variants") or {}):
                if v != r.get("variant"):
                    ops.append({"op": "set_region_variant", "id": rid, "variant": v})
    occupied = {o.get("slot") for o in state.objects.values() if o.get("slot")}
    free = [s for s in scene.spec["slots"] if s["id"] not in occupied]
    benches = sorted(k for k, o in state.objects.items() if o["type"] == "bench")
    bp = perm["types"].get("bench", {})
    if bp.get("add"):
        for s in free:
            ops.append({"op": "add_object", "type": "bench", "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]})
    if bp.get("remove"):
        for b in benches:
            ops.append({"op": "remove_object", "id": b})
    if bp.get("move"):
        for b in benches:
            for s in free:
                ops.append({"op": "move_object", "id": b, "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]})
    return ops


def _conflict(a, b):
    ida, idb = a.get("id"), b.get("id")
    if ida and idb and ida == idb:
        return True
    sa, sb = a.get("slot"), b.get("slot")
    if sa and sb and sa == sb:
        return True
    return False


def physical_key(state):
    objs = sorted((o["type"], round(o["x"], 3), round(o["z"], 3), round(o.get("yaw_deg", 0.0) % 360, 2)) for o in state.objects.values())
    regs = sorted((r["id"], r["use"], sha(r["shape"])) for r in state.regions.values())
    return sha({"o": objs, "r": regs})


def _next_ids(state, n):
    mx = 0
    for k in state.objects:
        if k.startswith("bench#"):
            mx = max(mx, int(k.split("#")[1]))
    return [f"bench#{mx + i + 1}" for i in range(n)]


def generate(scene, base_state, base_id, prefix, max_edits=None):
    max_edits = scene.spec["edit_permission"]["per_proposal"]["max_edits"] if max_edits is None else max_edits
    singles = single_ops(scene, base_state)
    combos = [()]
    for n in range(1, max_edits + 1):
        for c in itertools.combinations(range(len(singles)), n):
            ops = [singles[i] for i in c]
            if any(_conflict(a, b) for a, b in itertools.combinations(ops, 2)):
                continue
            if sum(1 for o in ops if o["op"] == "set_region_variant") > 1 and len({o["id"] for o in ops if o["op"] == "set_region_variant"}) < \
                    sum(1 for o in ops if o["op"] == "set_region_variant"):
                continue
            combos.append(tuple(c))
    out, seen, excluded = [], {}, {"duplicate": 0, "geometry": 0, "rejected": 0}
    for c in combos:
        ops = [dict(singles[i]) for i in c]
        ids = _next_ids(base_state, sum(1 for o in ops if o["op"] == "add_object"))
        for o in ops:
            if o["op"] == "add_object":
                o["id"] = ids.pop(0)
        st, log = apply_edits(scene, base_state, ops)
        if any(l["result"] != "applied" for l in log):
            excluded["rejected"] += 1
            continue
        k = physical_key(st)
        if k in seen:
            excluded["duplicate"] += 1
            continue
        if scene.geometry_violations(st):
            excluded["geometry"] += 1
            seen[k] = None
            continue
        seen[k] = len(out)
        out.append({"ops": ops, "state": st, "key": k})
    cands = []
    for i, c in enumerate(out):
        f = scene.features(c["state"])
        masks = f.pop("_masks")
        cands.append({"cand_id": f"{prefix}{i:03d}", "order": i, "base_id": base_id, "ops": c["ops"], "n_edits": len(c["ops"]),
                      "state": c["state"].to_json(), "physical_key": c["key"], "features": f, "_masks": masks})
    meta = {"base_id": base_id, "base_key": physical_key(base_state), "n_single_ops": len(singles), "n_combos": len(combos),
            "n_candidates": len(cands), "excluded": excluded, "max_edits": max_edits,
            "rule": "0..max_edits edits from the previous public layout; dedupe by physical layout (first kept); drop geometry violations"}
    meta["set_hash"] = candidate_set_hash(cands)
    return cands, meta


def candidate_set_hash(cands):
    return sha([{"cand_id": c["cand_id"], "order": c["order"], "ops": c["ops"], "state": c["state"],
                 "features": {k: v for k, v in c["features"].items()}} for c in cands])


def strip(c):
    return {k: v for k, v in c.items() if not k.startswith("_")}


def state_of(c):
    return State.from_json(c["state"])
