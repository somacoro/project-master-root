"""編集の検証・適用・列挙・公開操作仕様（pw-permission-v13、開発版・未採用）。候補生成・編集の適用・FH 形式の編集の検証が、同じ関数（check13／apply13）を通る。

規則の出所は公開の場面定義の rules13（registry13.build_env13 が作る）。種類単位の権限に、個体別の制限（初期の物体と追加した物体の別、列挙、保護）と、数の上限・下限を足す。
  理由の区別   … type_not_registered（未登録）／type_unavailable_in_env（この環境で利用不可）／op_not_permitted（権限外）／instance_protected・instance_not_listed（個体別の制限）／
                 count_limit（数の上限・下限）／no_public_slot・slot_type_mismatch・coordinates_differ_from_slot・yaw_differs_from_slot・slot_occupied・slot_used_twice（置き場）／
                 no_such_object・same_object_twice・id_exists・id_retired（対象と ID）／too_many_edits_or_not_a_permitted_type（1 案の編集数）
                 候補不足（権限はあるが、置き場・幾何で候補が 0）は列挙の記録（explain_type）で別に返す
  数の判定     … 編集を全て当てた後の配置で数える（編集の並び順によらない。v12 は並び順に数えたので、上限の時の「追加＋撤去」を拒否した）
  置き場       … 基準案で空いている置き場だけ（同じ案の中で空けた置き場は使わない。v12 と同じ）。位置と向きは置き場の値を使う（自由座標・自由な向きは使わない）
  ID と由来    … IdLedger が、初期配置と提示済みの全ての案に現れた ID を使用済みとして持つ。撤去した ID は再発行しない。由来は registry13.provenance（初期配置との照合）
  配置の同一性 … identity13 = 物理配置の鍵＋名指しの対象の位置＋（初期の物体を動かせる・撤去できる種類がある時だけ）由来で区別する種類の（位置・由来・初期 ID）
"""
import copy
import itertools
import time

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w3 import boundary as B
from ..consensus_w3 import candgen3 as CG
from ..consensus_w9 import move9 as MV9
from . import PERMISSION13_VERSION
from . import registry13 as R13

OPS = ("add_object", "move_object", "remove_object", "set_region_variant")


def rules_of(scene):
    r = scene.spec.get("rules13")
    if r is None:
        raise ValueError("この場面定義には rules13 がない（registry13.build_env13 で作る）")
    return r


# ------------------------------------------------------------------------------------ ID の台帳
class IdLedger:
    """使用済みの ID。初期配置と、提示済みの全ての案に現れた ID を持つ。発行は種類ごとの接頭辞＋（使用済みの最大の番号＋1）。"""

    def __init__(self, used=()):
        self.used = set(used)

    @classmethod
    def from_history(cls, spec, states=()):
        used = {o["id"] for o in spec["initial"]["objects"]}
        for st in states:
            objs = st.objects.values() if isinstance(st, SW.State) else st["objects"]
            used |= {o["id"] for o in objs}
        return cls(used)

    def with_state(self, state):
        return IdLedger(self.used | set(state.objects if isinstance(state, SW.State) else [o["id"] for o in state["objects"]]))

    def issue(self, t, taken=()):
        pre = R13.TYPES13[t]["id_prefix"]
        mx = 0
        for k in list(self.used) + list(taken):
            if str(k).startswith(pre):
                try:
                    mx = max(mx, int(str(k)[len(pre):]))
                except ValueError:
                    pass
        return f"{pre}{mx + 1}"

    def to_json(self):
        return {"version": PERMISSION13_VERSION, "used": sorted(self.used), "next": {t: self.issue(t) for t in R13.TYPE_ORDER}}

    @classmethod
    def from_json(cls, d):
        return cls(d["used"])


def _ledger(scene, state, ledger):
    return ledger if ledger is not None else IdLedger.from_history(scene.spec, [state])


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


def signature(ops, state, named=()):
    return tuple(sorted(op_class(o, state, named) for o in ops))


def _origin(init, obj):
    b = init.get(obj["id"])
    return "initial" if b is not None and b["type"] == obj["type"] else "added"


def type_status(rules, t):
    if t not in R13.TYPES13:
        return "type_not_registered"
    tr = (rules.get("types") or {}).get(t)
    if tr is None or not tr["available"]:
        return "type_unavailable_in_env"
    return "ok"


def instance_reason(rules, init, kind, obj):
    """個体に対する移動・撤去の可否。できる時は None、できない時は理由。"""
    t = obj["type"]
    s = type_status(rules, t)
    if s != "ok":
        return f"{s}:{t}"
    tr = rules["types"][t]
    if _origin(init, obj) == "initial":
        if obj["id"] in tr["protected_ids"]:
            return f"instance_protected:{obj['id']}"
        mode = tr[kind]["initial"]
        if mode == "none":
            return f"op_not_permitted:{kind}_object:{t}"
        if mode == "listed" and obj["id"] not in tr[f"listed_{kind}_ids"]:
            return f"instance_not_listed:{obj['id']}"
        return None
    return None if tr[kind]["added"] else f"op_not_permitted:{kind}_object:{t}"


def normalize(scene, state, ops, ledger=None):
    """置き場の位置・向きで欄を埋め、追加する物体に ID を振る（書かれている欄は変えない。検証が置き場の値と照合する）。"""
    led = _ledger(scene, state, ledger)
    slots = {s["id"]: s for s in scene.spec.get("slots") or []}
    out, taken = [], []
    for o in ops:
        o = dict(o)
        if o.get("op") in ("add_object", "move_object"):
            s = slots.get(o.get("slot"))
            if s is not None:
                o.setdefault("x", s["x"])
                o.setdefault("z", s["z"])
                o.setdefault("yaw_deg", s.get("yaw_deg", 0.0))
        if o.get("op") == "add_object" and not o.get("id") and o.get("type") in R13.TYPES13:
            o["id"] = led.issue(o["type"], taken)
            taken.append(o["id"])
        out.append(o)
    return out


def check13(scene, state, ops, named=(), ledger=None):
    """編集の組合せが権限の中か。戻り値: {ok, reasons, typed, n_edits}。幾何の判定は別（apply13）。"""
    rules = rules_of(scene)
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    init = R13.initial_index(scene.spec)
    led = _ledger(scene, st, ledger)
    slots = {s["id"]: s for s in scene.spec.get("slots") or []}
    occupied = {o.get("slot") for o in st.objects.values() if o.get("slot")}
    reasons, used, new_ids = [], set(), set()
    delta_total, delta_added = {}, {}

    def slot_check(o, t, obj=None):
        s = slots.get(o.get("slot"))
        if s is None:
            reasons.append(f"no_public_slot:{o.get('slot')}")
        elif s.get("for_type", "bench") != R13.TYPES13[t]["slot_type"]:
            reasons.append(f"slot_type_mismatch:{o.get('slot')}")
        elif abs(s["x"] - o.get("x", s["x"])) > 1e-6 or abs(s["z"] - o.get("z", s["z"])) > 1e-6:
            reasons.append(f"coordinates_differ_from_slot:{o.get('slot')}")
        elif abs(((s.get("yaw_deg", 0.0) - o.get("yaw_deg", s.get("yaw_deg", 0.0))) + 180) % 360 - 180) > 1e-6:
            reasons.append(f"yaw_differs_from_slot:{o.get('slot')}")
        elif o.get("slot") in occupied and not (obj is not None and obj.get("slot") == o.get("slot")):
            reasons.append(f"slot_occupied:{o.get('slot')}")
        if o.get("slot") in used:
            reasons.append(f"slot_used_twice:{o.get('slot')}")
        used.add(o.get("slot"))

    for o in ops:
        k = o.get("op")
        if k == "add_object":
            t = o.get("type")
            s = type_status(rules, t)
            if s != "ok":
                reasons.append(f"{s}:{t}")
                continue
            if not rules["types"][t]["add"]:
                reasons.append(f"op_not_permitted:add_object:{t}")
            slot_check(o, t)
            oid = o.get("id")
            if oid:
                if oid in st.objects or oid in new_ids:
                    reasons.append(f"id_exists:{oid}")
                elif oid in led.used:
                    reasons.append(f"id_retired:{oid}")
                new_ids.add(oid)
            delta_total[t] = delta_total.get(t, 0) + 1
            delta_added[t] = delta_added.get(t, 0) + 1
        elif k in ("move_object", "remove_object"):
            obj = st.objects.get(o.get("id"))
            if obj is None:
                reasons.append(f"no_such_object:{o.get('id')}")
                continue
            why = instance_reason(rules, init, "move" if k == "move_object" else "remove", obj)
            if why:
                reasons.append(why)
            if k == "move_object":
                if obj["type"] in R13.TYPES13:
                    slot_check(o, obj["type"], obj)
            else:
                t = obj["type"]
                delta_total[t] = delta_total.get(t, 0) - 1
                if _origin(init, obj) == "added":
                    delta_added[t] = delta_added.get(t, 0) - 1
        elif k == "set_region_variant":
            r = st.regions.get(o.get("id"))
            if r is None or o.get("variant") not in (r.get("variants") or {}):
                reasons.append(f"no_such_region_or_variant:{o.get('id')}:{o.get('variant')}")
            elif not (rules.get("regions") or {}).get(o["id"], {}).get("edit_variant"):
                reasons.append(f"op_not_permitted:set_region_variant:{o['id']}")
        else:
            reasons.append(f"unknown_op:{k}")
    ids = [o.get("id") for o in ops if o.get("id") and o.get("op") in ("move_object", "remove_object")]
    if len(ids) != len(set(ids)):
        reasons.append("same_object_twice")
    rids = [o.get("id") for o in ops if o.get("op") == "set_region_variant"]
    if len(rids) != len(set(rids)):
        reasons.append("same_region_twice")
    for t in sorted(set(delta_total) | set(delta_added)):                       # 数の上限・下限は、編集を全て当てた後の配置で数える
        tr = (rules.get("types") or {}).get(t)
        if tr is None:
            continue
        objs = [o for o in st.objects.values() if o["type"] == t]
        n_total = len(objs) + delta_total.get(t, 0)
        n_added = sum(1 for o in objs if _origin(init, o) == "added") + delta_added.get(t, 0)
        if tr["max_total"] is not None and n_total > tr["max_total"] and delta_total.get(t, 0) > 0:
            reasons.append(f"count_limit:{t}:max_total")
        if tr["max_added"] is not None and n_added > tr["max_added"] and delta_added.get(t, 0) > 0:
            reasons.append(f"count_limit:{t}:max_added")
        if n_total < tr["min_total"]:
            reasons.append(f"count_limit:{t}:min_total")
    typed = None
    pp = rules["per_proposal"]
    if len(ops) > pp["normal_max_edits"]:
        sig = signature(ops, st, named)
        typed = next((k for k, pat in (pp.get("typed") or {}).items() if tuple(sorted(pat)) == sig), None)
        if typed is None:
            reasons.append(f"too_many_edits_or_not_a_permitted_type:{len(ops)}")
    return {"ok": not reasons, "reasons": reasons, "typed": typed, "n_edits": len(ops)}


def _mutate(state, ops):
    new = SW.State(list(state.objects.values()), list(state.regions.values()))
    for o in ops:
        k = o["op"]
        if k == "add_object":
            new.objects[o["id"]] = {"id": o["id"], "type": o["type"], "x": o["x"], "z": o["z"], "yaw_deg": o.get("yaw_deg", 0.0), "slot": o.get("slot")}
        elif k == "remove_object":
            del new.objects[o["id"]]
        elif k == "move_object":
            b = new.objects[o["id"]]
            b.update(x=o["x"], z=o["z"], yaw_deg=o.get("yaw_deg", b.get("yaw_deg", 0.0)), slot=o.get("slot"))
        elif k == "set_region_variant":
            r = new.regions[o["id"]]
            r["shape"] = copy.deepcopy(r["variants"][o["variant"]])
            r["variant"] = o["variant"]
    return new


def apply13(scene, state, ops, named=(), ledger=None, check_geometry=True):
    """編集の検証と適用。戻り値: {ok, stage, failure, detail, state, ops, typed}。ok でなければ state は元の配置のまま。
    stage: permission（権限・置き場・ID・数で無効）／geometry（幾何の違反）／None（適用した）。"""
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    led = _ledger(scene, st, ledger)
    ops2 = normalize(scene, st, ops, led)
    chk = check13(scene, st, ops2, named, led)
    if not chk["ok"]:
        return {"ok": False, "stage": "permission", "failure": "edit_invalid", "detail": chk["reasons"], "state": st, "ops": ops2, "typed": None}
    new = _mutate(st, ops2)
    if check_geometry:
        v = scene.geometry_violations(new)
        if v:
            return {"ok": False, "stage": "geometry", "failure": "geometry_violation", "detail": v, "state": st, "ops": ops2, "typed": chk["typed"], "tentative": new}
    return {"ok": True, "stage": None, "failure": None, "detail": None, "state": new, "ops": ops2, "typed": chk["typed"]}


def identity13(scene, state, named=()):
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    k = MV9.identity_key(st, named)
    rules = rules_of(scene)
    sens = [t for t, tr in rules["types"].items() if R13.TYPES13[t].get("identity_by_origin") and (tr["move"]["initial"] != "none" or tr["remove"]["initial"] != "none")]
    if not sens:
        return k
    init = R13.initial_index(scene.spec)
    prov = sorted((o["type"], round(o["x"], 3), round(o["z"], 3), o["id"] if _origin(init, o) == "initial" else "added") for o in st.objects.values() if o["type"] in sens)
    return k + "|prov:" + B.fingerprint(prov)[:16]


# ------------------------------------------------------------------------------------ 単独の操作と列挙
def single_ops13(scene, state, named=()):
    """権限の中の単独の操作（置き場は公開の場面定義の slots、形は領域の variants）。並びは v12 と同じ（形の切替 → 追加 → 物体ごとの撤去・移動）。"""
    rules = rules_of(scene)
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    init = R13.initial_index(scene.spec)
    ops = []
    for rid in sorted(st.regions):
        r = st.regions[rid]
        if not (rules.get("regions") or {}).get(rid, {}).get("edit_variant"):
            continue
        for v in sorted(r.get("variants") or {}):
            if v != r.get("variant"):
                ops.append({"op": "set_region_variant", "id": rid, "variant": v})
    occupied = {o.get("slot") for o in st.objects.values() if o.get("slot")}
    free = [s for s in scene.spec.get("slots") or [] if s["id"] not in occupied]
    for t in R13.TYPE_ORDER:
        tr = rules["types"].get(t)
        if tr is None or not tr["available"] or not tr["add"]:
            continue
        for s in free:
            if s.get("for_type", "bench") == R13.TYPES13[t]["slot_type"]:
                ops.append({"op": "add_object", "type": t, "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s.get("yaw_deg", 0.0)})
    for oid in sorted(st.objects):
        o = st.objects[oid]
        if o["type"] not in R13.TYPES13:
            continue
        if instance_reason(rules, init, "remove", o) is None:
            ops.append({"op": "remove_object", "id": oid})
        if instance_reason(rules, init, "move", o) is None:
            for s in free:
                if s.get("for_type", "bench") == R13.TYPES13[o["type"]]["slot_type"]:
                    ops.append({"op": "move_object", "id": oid, "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s.get("yaw_deg", 0.0)})
    return ops


def _classify(scene, cand):
    slots = {s["id"]: s for s in scene.spec.get("slots") or []}
    kinds = []
    for o in cand["ops"]:
        kinds.append({"add_object": "add", "remove_object": "remove", "move_object": "move", "set_region_variant": "region"}[o["op"]] + (f":{o.get('type')}" if o["op"] == "add_object" and o.get("type") != "bench" else ""))
    return {"edit_kinds": sorted(kinds) or ["none"], "slot_attrs": [{"slot": o.get("slot"), "family": (slots.get(o.get("slot")) or {}).get("family")} for o in cand["ops"] if o.get("slot")]}


def enumerate13(scene, base_state, prefix, base_id, named=(), ledger=None, budget=None, typed_only=None, seen_identity=(), start_order=0, include_base=True, op_filter=None, with_features=True):
    """権限の中の組合せを全て列挙し、検証・適用・重複除去・幾何の判定をして候補を作る。記録に、単独の操作数（類ごと）・組合せ数・除外の内訳・候補数・物理配置数・打ち切り・時間を残す。"""
    rules = rules_of(scene)
    pp = rules["per_proposal"]
    bud = dict({"max_candidates": 200000, "max_seconds": 3600.0}, **(budget or {}))
    t0 = time.time()
    st0 = base_state if isinstance(base_state, SW.State) else SW.State.from_json(base_state)
    led = _ledger(scene, st0, ledger)
    singles = single_ops13(scene, st0, named)
    if op_filter is not None:
        singles = [o for o in singles if op_filter(o)]
    by_class = {}
    for o in singles:
        c = op_class(o, st0, named)
        by_class[c] = by_class.get(c, 0) + 1
    seen = set(seen_identity)
    out = []
    ekey = R13.env_key13(scene.spec)
    stat = {"n_single_ops": len(singles), "single_ops_by_class": by_class, "n_combinations": 0, "n_enumerated": 0,
            "excluded": {"slot_or_object_conflict": 0, "not_permitted": 0, "duplicate_identity": 0, "geometry": 0}, "not_permitted_by_reason": {}, "geometry_by_kind": {}, "truncated": None}

    def combos():
        if typed_only is None:
            for n in range(0 if include_base else 1, pp["normal_max_edits"] + 1):
                yield from itertools.combinations(singles, n)
        for name, pat in (pp.get("typed") or {}).items():
            if typed_only is not None and name not in typed_only:
                continue
            pools = [[o for o in singles if op_class(o, st0, named) == cls] for cls in pat]
            yield from itertools.product(*pools)

    for combo in combos():
        stat["n_combinations"] += 1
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
        res = apply13(scene, st0, ops, named, led, check_geometry=False)
        if not res["ok"]:
            stat["excluded"]["not_permitted"] += 1
            for r in res["detail"]:
                c = ":".join(r.split(":")[:3]) if r.startswith("count_limit") else r.split(":")[0]
                stat["not_permitted_by_reason"][c] = stat["not_permitted_by_reason"].get(c, 0) + 1
            continue
        st = res["state"]
        k = identity13(scene, st, named)
        if k in seen:
            stat["excluded"]["duplicate_identity"] += 1
            continue
        seen.add(k)
        v = scene.geometry_violations(st)
        if v:
            stat["excluded"]["geometry"] += 1
            for kind in sorted({x["kind"] for x in v}):
                stat["geometry_by_kind"][kind] = stat["geometry_by_kind"].get(kind, 0) + 1
            continue
        cand = {"cand_id": f"{prefix}{start_order + len(out):05d}", "order": start_order + len(out), "base_id": base_id, "ops": res["ops"], "n_edits": len(ops), "state": st.to_json(),
                "physical_key": CA.physical_key(st), "identity_key": k, "change": CG.change_amount(st0, st), "typed": res["typed"], "env_key": ekey}
        if with_features:
            f = scene.features(st)
            f.pop("_masks", None)
            cand["features"] = f
        cand["class"] = _classify(scene, cand)
        out.append(cand)
    stat.update(n_valid=len(out), n_physical_layouts=len({c["physical_key"] for c in out}), elapsed_sec=round(time.time() - t0, 2), profile=rules.get("profile"), named=list(named), version=PERMISSION13_VERSION, env_key=ekey)
    return out, stat


# ------------------------------------------------------------------------------------ 公開操作仕様（提案方式と FH に共通）
GEOMETRY_RULES_PUBLIC = [
    "物体は敷地の中に置く。物体どうし（屋根は支柱）は重ねない。除外する用途（敷地の外・施設）の上には置かない",
    "屋根の下に置けるのはベンチと机だけ。屋根どうしは重ねない。屋根は木の中心から 2 m 以内にかけない。屋根・ステージは芝生の上に置かない",
    "舗装の領域と芝生の領域は重ねない",
    "位置と向きは置き場の値を使う（自由座標・自由な向きは使わない）。置き場は基準案で空いているものだけ",
    "数の上限・下限は、編集を全て当てた後の配置で数える",
]


def public_op_spec(scene, state=None):
    """公開操作仕様。rules13 と registry13 の表から作る（手書きの別表を持たない）。state を渡すと、今の配置で移動・撤去できる物体 ID と空いている置き場を足す。"""
    rules = rules_of(scene)
    st = scene.initial_state() if state is None else (state if isinstance(state, SW.State) else SW.State.from_json(state))
    init = R13.initial_index(scene.spec)
    occupied = {o.get("slot") for o in st.objects.values() if o.get("slot")}
    types = {}
    for t in R13.TYPE_ORDER:
        s = type_status(rules, t)
        d = R13.TYPES13[t]
        if s != "ok":
            types[t] = {"status": s}
            continue
        tr = rules["types"][t]
        objs = [o for o in st.objects.values() if o["type"] == t]
        types[t] = {"status": "ok", "label": d["label"], "shape": d["shape"], "dims_m": d["dims_m"], "add": tr["add"], "move": tr["move"], "remove": tr["remove"],
                    "movable_ids": sorted(o["id"] for o in objs if instance_reason(rules, init, "move", o) is None), "removable_ids": sorted(o["id"] for o in objs if instance_reason(rules, init, "remove", o) is None),
                    "count_now": len(objs), "count_added_now": sum(1 for o in objs if _origin(init, o) == "added"), "max_total": tr["max_total"], "max_added": tr["max_added"], "min_total": tr["min_total"],
                    "slot_type": d["slot_type"], "free_slots": [x["id"] for x in scene.spec.get("slots") or [] if x.get("for_type", "bench") == d["slot_type"] and x["id"] not in occupied] if tr["add"] or tr["move"]["initial"] != "none" or tr["move"]["added"] else []}
    regions = {rid: {"edit_variant": bool((rules.get("regions") or {}).get(rid, {}).get("edit_variant")), "current_variant": st.regions[rid].get("variant"), "variants": sorted(st.regions[rid].get("variants") or {})}
               for rid in sorted(st.regions) if st.regions[rid].get("variants")}
    return {"version": PERMISSION13_VERSION, "profile": rules.get("profile"), "env_key": R13.env_key13(scene.spec), "operations": list(OPS),
            "op_format": {"add_object": {"type": "種類", "slot": "置き場 ID"}, "move_object": {"id": "物体 ID", "slot": "置き場 ID"}, "remove_object": {"id": "物体 ID"}, "set_region_variant": {"id": "領域 ID", "variant": "形の名前"}},
            "normal_max_edits": rules["per_proposal"]["normal_max_edits"], "typed": sorted(rules["per_proposal"].get("typed") or {}), "types": types, "regions": regions, "geometry_rules": list(GEOMETRY_RULES_PUBLIC),
            "not_registered": dict(R13.NOT_IMPLEMENTED)}


def explain_type(scene, state, t, named=()):
    """ある種類について、未登録・利用不可・権限外・候補不足・候補あり を区別して返す（希望の記録や説明に使う）。"""
    rules = rules_of(scene)
    s = type_status(rules, t)
    if s != "ok":
        return {"type": t, "status": s, "wishable": s != "type_not_registered", "measurable": s != "type_not_registered", "n_single_ops": 0, "n_valid_single": 0}
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    singles = [o for o in single_ops13(scene, st, named) if (o.get("type") == t if o["op"] == "add_object" else (st.objects.get(o.get("id")) or {}).get("type") == t)]
    if not singles:
        tr = rules["types"][t]
        can = tr["add"] or tr["move"]["initial"] != "none" or tr["move"]["added"] or tr["remove"]["initial"] != "none" or tr["remove"]["added"]
        return {"type": t, "status": "candidate_shortage" if can else "op_not_permitted", "wishable": True, "measurable": True, "n_single_ops": 0, "n_valid_single": 0}
    n_ok, why = 0, {}
    for o in singles:
        r = apply13(scene, st, [o], named)
        if r["ok"]:
            n_ok += 1
        else:
            for x in (r["detail"] if r["stage"] == "permission" else sorted({v["kind"] for v in r["detail"]})):
                c = x.split(":")[0]
                why[c] = why.get(c, 0) + 1
    return {"type": t, "status": "ok" if n_ok else "candidate_shortage", "wishable": True, "measurable": True, "n_single_ops": len(singles), "n_valid_single": n_ok, "rejected_by": why}
