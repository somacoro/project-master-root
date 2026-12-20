"""公開環境の編集権限（pw-permission-v12、開発版・未採用）。生成器と検証（候補・FH の提案の両方）が同じ定義を使う。

操作の類（op class）
  add_object:<type>        … 置き場（slot。for_type が type と同じもの）へ追加。自由座標は使わない
  move_object:<type>[:named] … 物体を空いた置き場へ移す。名指しの対象（公開の記録の移動の依頼の対象 ID）なら :named を付ける
  remove_object:<type>     … 撤去
  set_region_variant:<領域 ID> … 形の切替
プロファイル
  normal_max_edits 以下の任意の組合せと、typed（型を限った組合せ。類の多重集合で一致を見る）だけを許す。
  型を限った組合せの名指しの対象は、記録から決める（開発例の bench#3 を固定しない）。名指しがなければ型を限った組合せは作らない。
"""
import itertools
import time

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w3 import candgen3 as CG
from ..consensus_w9 import move9 as MV9

PERMISSION12_VERSION = "pw-permission-v12"
BASE_OPS = ("add_object:bench", "move_object:bench", "move_object:bench:named", "remove_object:bench", "set_region_variant:R_lawn_c")
PROFILES = {
    "P2": {"normal_max_edits": 2, "ops": BASE_OPS, "typed": {}},
    "P2+T3mva": {"normal_max_edits": 2, "ops": BASE_OPS, "typed": {"T3_move_add_add": ("move_object:bench:named", "add_object:bench", "add_object:bench")}},
    "P2+T3vma": {"normal_max_edits": 2, "ops": BASE_OPS, "typed": {"T3_variant_move_add": ("set_region_variant:R_lawn_c", "move_object:bench:named", "add_object:bench")}},
    "E12": {"normal_max_edits": 2, "ops": BASE_OPS + ("add_object:tree", "add_object:table", "remove_object:table", "set_region_variant:R_pave"), "typed": {}},
}


def profile(name_or_dict):
    return dict(PROFILES[name_or_dict], name=name_or_dict) if isinstance(name_or_dict, str) else dict(name_or_dict)


def op_class(op, state, named=()):
    k = op["op"]
    if k == "add_object":
        return f"add_object:{op.get('type')}"
    if k in ("move_object", "remove_object"):
        o = state.objects.get(op.get("id")) if state is not None else None
        t = (o or {}).get("type", op.get("type", "?"))
        if k == "move_object" and op.get("id") in set(named):
            return f"move_object:{t}:named"
        return f"{k}:{t}"
    if k == "set_region_variant":
        return f"set_region_variant:{op.get('id')}"
    return f"unknown:{k}"


def _allowed_single(cls, prof):
    if cls in prof["ops"]:
        return True
    if cls.endswith(":named") and cls[:-6] in prof["ops"]:
        return True
    return False


def signature(ops, state, named=()):
    return tuple(sorted(op_class(o, state, named) for o in ops))


def check(scene, state, ops, prof, named=()):
    """編集の組合せが権限の中か。戻り値: {ok, reasons, typed}。適用（apply_edits）と幾何の判定は別に行う。"""
    prof = profile(prof)
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    reasons = []
    slots = {s["id"]: s for s in scene.spec.get("slots") or []}
    occupied = {o.get("slot") for o in st.objects.values() if o.get("slot")}
    used = set()
    for o in ops:
        cls = op_class(o, st, named)
        if o["op"] in ("add_object", "move_object"):
            s = slots.get(o.get("slot"))
            t = o.get("type") if o["op"] == "add_object" else (st.objects.get(o.get("id")) or {}).get("type")
            if s is None:
                reasons.append(f"no_public_slot:{o.get('slot')}")
            elif s.get("for_type", "bench") != t:
                reasons.append(f"slot_type_mismatch:{o.get('slot')}")
            elif abs(s["x"] - o.get("x", s["x"])) > 1e-6 or abs(s["z"] - o.get("z", s["z"])) > 1e-6:
                reasons.append(f"coordinates_differ_from_slot:{o.get('slot')}")
            elif o.get("slot") in occupied and not (o["op"] == "move_object" and (st.objects.get(o.get("id")) or {}).get("slot") == o.get("slot")):
                reasons.append(f"slot_occupied:{o.get('slot')}")
            if o.get("slot") in used:
                reasons.append(f"slot_used_twice:{o.get('slot')}")
            used.add(o.get("slot"))
        if o["op"] in ("move_object", "remove_object") and o.get("id") not in st.objects:
            reasons.append(f"no_such_object:{o.get('id')}")
        if not _allowed_single(cls, prof):
            reasons.append(f"op_not_permitted:{cls}")
    ids = [o.get("id") for o in ops if o.get("id") and o["op"] in ("move_object", "remove_object")]
    if len(ids) != len(set(ids)):
        reasons.append("same_object_twice")
    typed = None
    if len(ops) > prof["normal_max_edits"]:
        sig = signature(ops, st, named)
        typed = next((k for k, pat in prof["typed"].items() if tuple(sorted(pat)) == sig), None)
        if typed is None:
            reasons.append(f"too_many_edits_or_not_a_permitted_type:{len(ops)}")
    return {"ok": not reasons, "reasons": reasons, "typed": typed, "n_edits": len(ops)}


def single_ops12(scene, state, prof, named=()):
    """権限の中の単独の操作（置き場は公開の場面定義の slots、形は領域の variants）。"""
    prof = profile(prof)
    st = state
    ops = []
    for rid in sorted(st.regions):
        r = st.regions[rid]
        if not _allowed_single(f"set_region_variant:{rid}", prof):
            continue
        for v in sorted(r.get("variants") or {}):
            if v != r.get("variant"):
                ops.append({"op": "set_region_variant", "id": rid, "variant": v})
    occupied = {o.get("slot") for o in st.objects.values() if o.get("slot")}
    free = [s for s in scene.spec.get("slots") or [] if s["id"] not in occupied]
    for t in ("bench", "tree", "table"):
        if _allowed_single(f"add_object:{t}", prof):
            for s in free:
                if s.get("for_type", "bench") == t:
                    ops.append({"op": "add_object", "type": t, "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s.get("yaw_deg", 0.0)})
    for oid in sorted(st.objects):
        o = st.objects[oid]
        if _allowed_single(f"remove_object:{o['type']}", prof):
            ops.append({"op": "remove_object", "id": oid})
        cls = f"move_object:{o['type']}" + (":named" if oid in set(named) else "")
        if _allowed_single(cls, prof):
            for s in free:
                if s.get("for_type", "bench") == o["type"]:
                    ops.append({"op": "move_object", "id": oid, "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s.get("yaw_deg", 0.0)})
    return ops


def _next_id(state, t, taken):
    pre = {"bench": "bench#", "tree": "ntree#", "table": "table#"}[t]
    mx = 0
    for k in list(state.objects) + list(taken):
        if str(k).startswith(pre):
            try:
                mx = max(mx, int(str(k)[len(pre):]))
            except ValueError:
                pass
    return f"{pre}{mx + 1}"


def assign_ids(state, ops):
    out, taken = [], []
    for o in ops:
        o = dict(o)
        if o["op"] == "add_object" and not o.get("id"):
            o["id"] = _next_id(state, o["type"], taken)
            taken.append(o["id"])
        out.append(o)
    return out


def enumerate12(scene, base_state, prof, prefix, base_id, named=(), budget=None, violations=None, typed_only=None, seen_identity=(), start_order=0, include_base=True, op_filter=None):
    """権限の中の組合せを列挙し、適用・幾何の判定・重複除去をして候補を作る。typed_only に型の名前を渡すと、その型だけを列挙する。"""
    prof = profile(prof)
    bud = dict({"max_candidates": 200000, "max_seconds": 3600.0}, **(budget or {}))
    t0 = time.time()
    st0 = base_state if isinstance(base_state, SW.State) else SW.State.from_json(base_state)
    singles = single_ops12(scene, st0, prof, named)
    if op_filter is not None:                                     # 例: 形の切替を新規の形だけに限る
        singles = [o for o in singles if op_filter(o)]
    viol = violations or (lambda sc, s: sc.geometry_violations(s))
    seen = set(seen_identity)
    out = []
    stat = {"n_single_ops": len(singles), "n_enumerated": 0, "excluded": {"slot_or_object_conflict": 0, "not_permitted": 0, "rejected": 0, "duplicate_identity": 0, "geometry": 0},
            "truncated": None}

    def combos():
        if typed_only is None:
            for n in range(0 if include_base else 1, prof["normal_max_edits"] + 1):
                yield from itertools.combinations(singles, n)
        for name, pat in prof["typed"].items():
            if typed_only is not None and name not in typed_only:
                continue
            pools = [[o for o in singles if op_class(o, st0, named) == cls] for cls in pat]
            for combo in itertools.product(*pools):
                yield combo

    for combo in combos():
        ops = list(combo)
        ids = [o.get("id") for o in ops if o["op"] in ("move_object", "remove_object")]
        slots = [o.get("slot") for o in ops if o.get("slot")]
        if len(set(ids)) < len(ids) or len(set(slots)) < len(slots):
            stat["excluded"]["slot_or_object_conflict"] += 1
            continue
        stat["n_enumerated"] += 1
        if len(out) >= bud["max_candidates"] or time.time() - t0 > bud["max_seconds"]:
            stat["truncated"] = "max_candidates" if len(out) >= bud["max_candidates"] else "max_seconds"
            break
        ops = assign_ids(st0, ops)
        chk = check(scene, st0, ops, prof, named)
        if not chk["ok"]:
            stat["excluded"]["not_permitted"] += 1
            continue
        st, log = SW.apply_edits(scene, st0, ops)
        if any(l["result"] != "applied" for l in log):
            stat["excluded"]["rejected"] += 1
            continue
        k = MV9.identity_key(st, named)
        if k in seen:
            stat["excluded"]["duplicate_identity"] += 1
            continue
        seen.add(k)
        v = viol(scene, st)
        if v:
            stat["excluded"]["geometry"] += 1
            continue
        f = scene.features(st)
        f.pop("_masks", None)
        cand = {"cand_id": f"{prefix}{start_order + len(out):05d}", "order": start_order + len(out), "base_id": base_id, "ops": ops, "n_edits": len(ops), "state": st.to_json(),
                "physical_key": CA.physical_key(st), "identity_key": k, "features": f, "change": CG.change_amount(st0, st), "typed": chk["typed"]}
        cand["class"] = _classify(scene, cand)
        out.append(cand)
    stat.update(n_valid=len(out), n_physical_layouts=len({c["physical_key"] for c in out}), elapsed_sec=round(time.time() - t0, 2), profile=prof.get("name"), named=list(named), version=PERMISSION12_VERSION)
    return out, stat


def _classify(scene, cand):
    slots = {s["id"]: s for s in scene.spec.get("slots") or []}
    kinds = []
    for o in cand["ops"]:
        kinds.append({"add_object": "add", "remove_object": "remove", "move_object": "move", "set_region_variant": "region"}[o["op"]] + (f":{o.get('type')}" if o["op"] == "add_object" and o.get("type") != "bench" else ""))
    return {"edit_kinds": sorted(kinds) or ["none"], "slot_attrs": [{"slot": o.get("slot"), "family": (slots.get(o.get("slot")) or {}).get("family")} for o in cand["ops"] if o.get("slot")]}


def targets_from_records(store, base_id):
    """型を限った組合せの名指しの対象: 公開の記録の、使える移動の依頼の対象 ID（記録がなければ空）。"""
    from ..consensus_w10 import move10 as MV10
    return sorted({w["target_id"] for w in MV10.wishes_from_store(store, base_id) if w.get("usable") and w.get("target_id")})
