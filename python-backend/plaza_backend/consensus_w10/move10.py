"""個別の移動・操作間の優先・移動する場合の条件付きの希望を、候補ごとの達成条件にする（pw-move-connected-v1、開発版・未採用）。

判定そのものは v9 の move9（対象の特定 c1・対象を動かす c2・移動先に近づく c3・移動先の関係 c4・操作間の優先 c5）を使う。v10 が足すのは次の三つ。
  1. 対話処理への接続: 人物別の記録（RecordStore10）の移動の依頼・操作間の優先・条件付きの希望から、その巡の達成条件を作る（conditions10 の条件の形）。
  2. 操作間の優先の範囲: 「南側に席を追加するより」のように増設の側に範囲が述べられていれば、その範囲に置いた増設だけを見る（全域の増設禁止に読み替えない）。
       判定は候補が実際に含む編集から行う（増設の操作目標の有無に依存しない）。区分: 移動だけ／増設だけ／併用／どちらもなし。
       "edits"（併用を許す読み）: 対象を動かさずに増設する候補だけを未達とする。"edits_strict"（厳しい読み）: 増設を含めば未達。どちらも本人の真の意図とは確定しない。
       増設禁止（no_add）・増席禁止（no_seat_increase）・減席禁止（no_seat_decrease）は別の種類として判定する。
  3. 移動する場合の条件付きの希望（cond_wish="on"）: 対象を移動する候補に限り、評価できる条件を達成条件にする。
       保つ量がまとまり（gathering）… 範囲の最大のまとまりの席数が、基準案の値以上（cond_gather="keep_base"）／研究者設定の席数以上（"threshold"）。両方の値を記録する
       保つ量が席数（count）      … 範囲の席数が基準案の値以上
       移動先（木の近く・芝生の縁）… 移動後の対象が、その関係を満たす（move9 の c4）
       対象を移動しない候補では適用対象外（applies=False、met=None）。達成にも未達にも数えない。適用条件・対象が未確定なら保留（skipped）。通り道・周回は未対応のまま（未評価）
数え方（move_count）: "per_wish"＝一つの発話の移動の依頼と、同じ発話の操作間の優先は、どれかが未達なら 1 件。"per_check"＝確認項目ごとに 1 件。
ID の取り違えを避ける（担当 M が追加）: 範囲つきの値のキャッシュ（geo.RegionalValues.checks）は物理配置の鍵で引くので、同じ物理配置で ID の割り当てが違う候補では、
  先に見た候補の ID の割り当てを返すことがある。席数・最大のまとまりの席数のように ID に依らない量はそのまま使えるが、まとまりを構成するベンチの ID は取り違える。
  条件付きの希望の判定（cond_status）は、まとまりを候補自身の状態と利用可否から数える（cluster_id_safe）。量（席数）は meaning9.cluster_seats と同じになる。
評価側の情報（私的条件・照合ラベル・理想図）は引数に取らない。
"""
import math

from ..consensus_w import scene_w as SW
from ..consensus_w2.geo import point_in_scope
from ..consensus_w7 import move7 as M7
from ..consensus_w9 import meaning9 as M9
from ..consensus_w9 import move9 as MV9

MOVE10_VERSION = "pw-move-connected-v1"          # 担当 M の追加（cluster_id_safe・group_kept）を含む
DEST_OF_RULE = {"off": None, "moved": None, "closer": "closer", "relation": "relation"}
CLASSES = MV9.CLASSES
generate_named = MV9.generate_named
identity_key = MV9.identity_key
cand_cache_key = MV9.cand_cache_key9
edit_class = MV9.edit_class


def wishes_from_store(store, base_id):
    """その巡の移動の依頼（使えるもの）と、移動する場合の条件（conditional）を、move9 の移動の希望の形にする。"""
    return [MV9.wish_from_move_event(m) for m in store.moves_active(base_id)]


def adds_in_scope(scene, scopes, cand, label):
    """候補の増設のうち、範囲 label に置いたものの数（範囲が未確定なら None）。"""
    sc = (scopes or {}).get(label)
    if sc is None or sc.get("unresolved"):
        return None
    return sum(1 for o in cand["ops"] if o["op"] == "add_object" and point_in_scope(sc, o["x"], o["z"], scene.W, scene.H) is True)


def priority_status10(rec, base_cand, cand, scene, scopes, strict=False):
    """操作間の優先 1 件を、候補が実際に含む編集から判定する。増設の側の範囲があれば、その範囲の増設だけを見る。"""
    pf = MV9.edit_profile(base_cand, cand, rec.get("target_ids") or ())
    k = rec["priority"]
    base = {"priority": k, "utterance_id": rec.get("utterance_id"), "person": rec.get("person"), "n_add_all": pf["n_add"], "target_moved": pf["target_moved"], "edit_class": MV9.edit_class(cand)}
    if k == "prefer_move_over_add":
        lab = (rec.get("add_scope") or {}).get("label")
        n_add = pf["n_add"]
        if lab:
            n_in = adds_in_scope(scene, scopes, cand, lab)
            if n_in is None:
                return dict(base, skipped=f"増設の側の範囲『{lab}』が未確定", add_scope=lab)
            n_add = n_in
        tier = "move_without_add" if (pf["target_moved"] and n_add == 0) else "add_with_move" if (pf["target_moved"] and n_add > 0) else "add_without_move" if n_add > 0 else "neither"
        met = (n_add == 0) if strict else (tier != "add_without_move")
        return dict(base, met=met, tier=tier, strict=bool(strict), add_scope=lab, n_add_counted=n_add)
    ps = MV9.priority_status(rec, base_cand, cand, strict)
    return dict(base, **{kk: v for kk, v in ps.items() if kk not in base})


def cluster_id_safe(scene, ev, cand, scope, dist_m):
    """対象範囲の利用可能なベンチのまとまり（meaning9.cluster_seats と同じ定義: 中心間の距離が dist_m 以内なら連結）を、候補自身の状態（ID つき）と利用可否から数える。
    戻り値: {max_seats, groups: [{ids, seats, positions}], n_benches, total_seats, dist_m}。範囲が判定できなければ None。"""
    kind = (scope or {}).get("kind")
    if scope and kind not in (None, "site", "geographic"):
        return None
    label = scope.get("label") if (scope and kind == "geographic") else None
    if label is not None and (label not in ev.rv.scopes or ev.rv.scopes[label].get("unresolved")):
        return None
    st = SW.State.from_json(cand["state"])
    un = set(cand["features"].get("benches_unavailable") or {})
    cap = scene.st["seat_capacity"]["bench"]
    rows = []
    for oid in sorted(st.objects):
        o = st.objects[oid]
        if o.get("type") != "bench" or oid in un:
            continue
        if label is not None and point_in_scope(ev.rv.scopes[label], o["x"], o["z"], scene.W, scene.H) is not True:
            continue
        rows.append({"id": oid, "x": o["x"], "z": o["z"], "capacity": cap})
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            if math.hypot(rows[i]["x"] - rows[j]["x"], rows[i]["z"] - rows[j]["z"]) <= dist_m + 1e-9:
                parent[find(i)] = find(j)
    groups = {}
    for i, r in enumerate(rows):
        groups.setdefault(find(i), []).append(r)
    gl = sorted(({"ids": sorted(x["id"] for x in g), "seats": sum(x["capacity"] for x in g), "positions": {x["id"]: [x["x"], x["z"]] for x in sorted(g, key=lambda t: t["id"])}} for g in groups.values()),
                key=lambda g: (-g["seats"], g["ids"]))
    return {"max_seats": gl[0]["seats"] if gl else 0, "groups": gl, "n_benches": len(rows), "total_seats": sum(r["capacity"] for r in rows), "dist_m": dist_m, "id_safe": True}


def group_kept(base_cluster, cand_cluster, target_id=None):
    """基準案の最大のまとまりのベンチが、候補でも一つのまとまりに残るか。対象のベンチがその一員なら、対象を除いた残りについても見る。"""
    base_ids = list(base_cluster["groups"][0]["ids"]) if base_cluster and base_cluster["groups"] else []
    if not base_ids:
        return {"base_group_ids": [], "all_in_one_group": None, "target_in_base_group": None, "others_in_one_group": None}
    groups = [set(g["ids"]) for g in (cand_cluster or {}).get("groups") or []]
    others = [i for i in base_ids if i != target_id]
    return {"base_group_ids": base_ids, "all_in_one_group": any(set(base_ids) <= g for g in groups), "target_in_base_group": (target_id in base_ids) if target_id else None,
            "others_in_one_group": (any(set(others) <= g for g in groups) if others else None)}


def cond_status(rec, scene, ev, base_cand, cand, rules, meaning_settings=None):
    """条件付きの希望 1 件（適用条件つき）を、候補 1 件で判定する。対象を移動しない候補は適用対象外。"""
    aw = rec.get("applies_when") or {}
    out = {"person": rec.get("person"), "item": rec["item"], "scope_key": rec["scope_key"], "measure": rec.get("measure"), "direction": rec.get("direction"), "utterance_ids": list(rec.get("utterance_ids") or []),
           "applies_when": aw.get("type"), "object_id": aw.get("object_id")}
    if aw.get("type") != "target_moved" or not aw.get("object_id"):
        return dict(out, applies=None, skipped="適用条件・対象が未確定（保留）")
    if M7.moved_to(cand, aw["object_id"]) is None:
        return dict(out, applies=False, met=None)
    if rec.get("direction") != "maintain":
        return dict(out, applies=True, skipped="維持以外の向きの条件付きの希望は、今回の対象外（未評価）")
    sc = rec.get("scope")
    if rec.get("measure") == "gathering":
        st = dict(M9.SETTINGS, **(meaning_settings or {}))
        cb, cc = cluster_id_safe(scene, ev, base_cand, sc, st["cluster_dist_m"]), cluster_id_safe(scene, ev, cand, sc, st["cluster_dist_m"])
        if cb is None or cc is None:
            return dict(out, applies=True, skipped="範囲が、まとまりの代理評価の対象外")
        gk = group_kept(cb, cc, aw["object_id"])
        keep = cc["max_seats"] >= cb["max_seats"]
        th = cc["max_seats"] >= st["cluster_min_seats"]
        met = keep if rules["cond_gather"] == "keep_base" else th
        return dict(out, applies=True, met=bool(met), value=cc["max_seats"], base_value=cb["max_seats"], met_keep_base=bool(keep), met_threshold=bool(th), threshold=st["cluster_min_seats"],
                    dist_m=st["cluster_dist_m"], base_group_ids=gk["base_group_ids"], same_benches_still_one_group=gk["all_in_one_group"], target_in_base_group=gk["target_in_base_group"],
                    others_still_one_group=gk["others_in_one_group"], largest_group_ids=cc["groups"][0]["ids"] if cc["groups"] else [], used=rules["cond_gather"], researcher_setting=True, id_safe=True)
    vb, vc = ev.value(base_cand, rec["item"], sc), ev.value(cand, rec["item"], sc)
    if vb is None or vc is None:
        return dict(out, applies=True, skipped="範囲が未確定")
    return dict(out, applies=True, met=bool(vc >= vb - 1e-9), value=vc, base_value=vb, used="keep_base")


def conditions10(scene, ev, base_cand, store, base_id, rules, cache=None, meaning_settings=None, theta_m=MV9.EDGE_THETA_M):
    """select10.score10 の extra_conditions に渡す関数を作る。戻り値: (関数 (row, cand) → 条件の一覧, 要約)。要約は、その巡の移動の希望・優先・条件付きの希望。"""
    wishes = wishes_from_store(store, base_id)
    usable = [w for w in wishes if w.get("usable") and w.get("target_id")]
    cond_moves = [w for w in wishes if w.get("conditional") and w.get("target_id")]
    prios = store.op_priorities_active(base_id) if rules["op_priority"] != "off" else []
    conds_rec = store.cond_conditions_active() if rules["cond_wish"] != "off" else []
    count_move = rules["move"] != "off"
    dest = DEST_OF_RULE[rules["move"]]
    strict = rules["op_priority"] == "edits_strict"
    cache = cache if cache is not None else {}
    scopes = ev.rv.scopes
    summary = {"move_wishes": wishes, "n_usable": len(usable), "n_conditional_moves": len(cond_moves), "op_priorities": prios, "cond_conditions": conds_rec,
               "counted": {"move": rules["move"], "move_count": rules["move_count"], "op_priority": rules["op_priority"], "cond_wish": rules["cond_wish"], "cond_gather": rules["cond_gather"]},
               "unsupported": sorted({u for w in wishes for u in (w.get("unsupported") or [])})}

    def checks_of(cand, w):
        ck = (cand.get("identity_key") or cand["cand_id"], cand["cand_id"], w.get("utterance_id"), w.get("ev_id"), theta_m)
        if ck not in cache:
            cache[ck] = MV9.move_checks(scene, ev, base_cand, cand, w, theta_m)
        return cache[ck]

    def conds(row, cand):
        out = []
        units = {}
        if count_move:
            for w in usable:
                st = checks_of(cand, w)
                en = [("c2_moved", st["c2_moved"])]
                if dest == "closer" and st.get("c3_closer") is not None:
                    en.append(("c3_closer", st["c3_closer"]))
                if dest == "relation" and st.get("c4_relation") is not None:
                    en.append(("c4_relation", st["c4_relation"]))
                units.setdefault((w.get("person"), w.get("utterance_id")), {"wish": w, "checks": [], "priority": []})["checks"].extend(en)
        for rec in prios:
            ps = priority_status10(rec, base_cand, cand, scene, scopes, strict)
            u = units.setdefault((rec.get("person"), rec.get("utterance_id")), {"wish": None, "checks": [], "priority": []})
            u["priority"].append((rec, ps))
        for (p, uid), u in units.items():
            w = u["wish"]
            tid = (w or {}).get("target_id") or next((r.get("target_ids") or [None] for r, _ in u["priority"]), [None])[0]
            if rules["move_count"] == "per_wish":
                parts = [{"check": k, "met": bool(v)} for k, v in u["checks"]] + [{"check": "op_priority:" + r["priority"], "met": ps.get("met"), "tier": ps.get("tier"), "skipped": ps.get("skipped")} for r, ps in u["priority"]]
                judged = [x for x in parts if x["met"] is not None]
                if not judged:
                    continue
                out.append({"source": "move10", "record_kind": "move_request_unit", "ev_id": (w or {}).get("ev_id"), "person": p, "utterance_id": uid, "valid": "this_turn", "item": None, "scope_key": None,
                            "key": ("move_unit", p, uid), "key9": ("move_wish", p, uid), "met": all(x["met"] for x in judged), "skipped": None, "value": None, "target_id": tid, "parts": parts,
                            "unsupported": list((w or {}).get("unsupported") or [])})
            else:
                for k, v in u["checks"]:
                    out.append({"source": "move10", "record_kind": k, "ev_id": w.get("ev_id"), "person": p, "utterance_id": uid, "valid": "this_turn", "item": None, "scope_key": None, "key": None, "key9": None,
                                "met": bool(v), "skipped": None, "value": None, "target_id": tid})
                for r, ps in u["priority"]:
                    out.append({"source": "move10", "record_kind": "op_priority:" + r["priority"], "ev_id": r.get("ev_id"), "person": p, "utterance_id": uid, "valid": "this_turn", "item": None, "scope_key": None,
                                "key": None, "key9": None, "met": ps.get("met"), "skipped": ps.get("skipped"), "value": None, "target_id": tid, "tier": ps.get("tier"), "add_scope": ps.get("add_scope")})
        if rules["cond_wish"] != "off":
            for rec in conds_rec:
                cs = cond_status(rec, scene, ev, base_cand, cand, rules, meaning_settings)
                aw = (cs.get("applies_when"), cs.get("object_id"))
                key = None if cs.get("met") is None else ("ge", rec["person"], rec.get("measure"), rec["item"], rec["scope_key"], None, cs.get("base_value") if cs.get("used") == "keep_base" else cs.get("threshold"),
                                                            base_id if cs.get("used") == "keep_base" else None, aw)
                out.append({"source": "cond10", "record_kind": "cond_keep_" + str(rec.get("measure")), "ev_id": rec.get("ev_id"), "person": rec["person"], "utterance_id": (rec.get("utterance_ids") or [None])[-1],
                            "valid": "conditional", "item": rec["item"], "scope_key": rec["scope_key"], "key": key, "key9": key, "met": cs.get("met"), "applies": cs.get("applies"), "skipped": cs.get("skipped"),
                            "value": cs.get("value"), "detail": cs})
            for w in cond_moves:
                tid = w["target_id"]
                if M7.moved_to(cand, tid) is None:
                    out.append({"source": "cond10", "record_kind": "cond_destination", "ev_id": w.get("ev_id"), "person": w.get("person"), "utterance_id": w.get("utterance_id"), "valid": "conditional", "item": None,
                                "scope_key": None, "key": None, "key9": None, "met": None, "applies": False, "skipped": None, "value": None, "target_id": tid})
                    continue
                st = checks_of(cand, dict(w, usable=True))
                rel = (w.get("destination") or {}).get("relation")
                if rel not in ("near_tree", "lawn_edge") or st.get("c4_relation") is None:
                    out.append({"source": "cond10", "record_kind": "cond_destination", "ev_id": w.get("ev_id"), "person": w.get("person"), "utterance_id": w.get("utterance_id"), "valid": "conditional", "item": None,
                                "scope_key": None, "key": None, "key9": None, "met": None, "applies": True, "skipped": "移動先の関係が評価できない（向きだけ・未対応の条件）", "value": None, "target_id": tid})
                    continue
                out.append({"source": "cond10", "record_kind": "cond_destination:" + rel, "ev_id": w.get("ev_id"), "person": w.get("person"), "utterance_id": w.get("utterance_id"), "valid": "conditional", "item": None,
                            "scope_key": None, "key": ("cond_dest", w.get("person"), tid, rel, (w.get("destination") or {}).get("side")), "key9": None, "met": bool(st["c4_relation"]), "applies": True, "skipped": None,
                            "value": None, "target_id": tid, "detail": {"relation": rel, "side": (w.get("destination") or {}).get("side"), "relation_detail": st.get("relation_detail"), "to_xz": st.get("to_xz")},
                            "unsupported": list(w.get("unsupported") or [])})
        return out
    return conds, summary


def class_of(base_cand, cand, target_ids=()):
    """候補の区分（現状維持／移動だけ／増設だけ／併用／その他）と、対象を動かしたか。"""
    pf = MV9.edit_profile(base_cand, cand, target_ids)
    return {"class": MV9.edit_class(cand), "target_moved": pf["target_moved"] if target_ids else None, "n_add": pf["n_add"], "n_move": pf["n_move"], "seats_delta": pf["seats_delta"]}


def state_of(cand):
    return SW.State.from_json(cand["state"])
