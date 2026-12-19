"""個別のベンチの移動と、操作間の優先（pw-move-relation-priority-v1、開発版・未採用）。公開の場面定義・公開の配置・公開発話に由来する記録だけを使う。

v7（move7・select7）は、移動の依頼を「対象を動かす編集があるか」だけで数え、移動先の場所と、増設と移動の優先は記録に留めていた。
v9 は、次の六つを別々の判定にする（まとめた合否は作らない。どれを選択の鍵に数えるかは options で一つずつ切り替える）:
  c1 対象の特定      … move7.resolve_object を包む（I′ の自由記述 object_id_text を、公開の目印と公開の配置に照合する。取得した経路は R2）
  c2 対象を動かす    … 候補の編集に、対象の ID の移動がある
  c3 移動先に近づく  … 対象が動き、参照案（発話の基準案）の芝生の指定した側の縁までの距離が CLOSER_EPS_M 以上縮む。
                        芝生の形だけが変わって距離が縮んだ場合（対象は動かない）は別に記録し、達成にしない
  c4 移動先の関係    … 「芝生の（西の）縁」: 対象が動き、候補の芝生の指定した側の縁から theta_m 以内・芝生の外・最も近い縁が指定した側・移動後に利用できる。
                        「（西側の）木の近く」: 移動後の対象が木の近く（既存の定義）で、指定した側の範囲にある
  c5 操作間の優先    … 増設より移動／ベンチを増設しない／総席数を増やさない／総席数を減らさない（I′ の出力に欄がないので、根拠部分の語から読む。R2）
  c6 他者の希望      … 各人の項目別の値・満足度・効用の変化と、東西の木の近くの席・対象を除く南の席（別々に記録。合否にしない）
通り道・芝生の周回の条件は未対応として残し、位置だけで達成にしない。
閾値（theta_m・CLOSER_EPS_M・EDGE_TIE_M）は研究者の設定で、本人の必須条件ではない。

重複除去とキャッシュ:
  candidates.physical_key は物体の ID を使わない。名指しされた対象 ID がある時だけ、鍵にその ID の位置を足す（identity_key）。他の物体は ID を区別しない。
  範囲つきの値のキャッシュ（geo.RegionalValues。物理配置の鍵）は ID に依らない値にだけ使い、ID に依る判定（対象の位置・利用可否・対象を除く席数）は候補自身の編集と状態から計算する。
  候補集合のキャッシュの鍵には、名指しの ID と基準案での位置を足す（cand_cache_key9）。

採点は、score7 の結果（効用・集約 F・編集費用 M・同点規則は変えない）に、鍵の 2 段目の未達数だけを足して並べ直す（rerank9）。
未達の数え方: per_wish（一つの発話の移動の希望は、有効な確認項目のどれかが未達なら 1 件）と per_check（確認項目ごと）を比べられる。
評価側の情報（私的条件・照合ラベル・理想図）は引数に取らない。
"""
import copy
import itertools
import math
import re
import time
import unicodedata

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w2.geo import point_in_scope
from ..consensus_w3 import boundary as B
from ..consensus_w3 import candgen3 as CG
from ..consensus_w7 import move7 as M7

MOVE9_VERSION = "pw-move-relation-priority-v1"
EDGE_THETA_M = 1.5            # 「縁」と読む距離の上限（研究者の設定。感度は 1.0・2.0）
EDGE_THETA_SENS = (1.0, 2.0)
CLOSER_EPS_M = 0.10           # 「近づいた」と読む最小の差（研究者の設定。段階B の改善判定と同じ値）
EDGE_TIE_M = 0.05             # 最も近い縁が指定した側かを見る時の許容
OPTIONS_OFF = {"moved": False, "dest": None, "priority": "off", "priority_strict": False, "count": "per_wish", "theta_m": EDGE_THETA_M}
CLASSES = ("現状維持", "移動だけ", "増設だけ", "移動と増設の併用", "その他")


def _nfkc(s):
    return unicodedata.normalize("NFKC", s or "")


# ------------------------------------------------------------------------------------ c1 対象の特定
def resolve_target(spec, state_json, object_id_text):
    """発話の物体の呼び名から対象のベンチを決める（move7.resolve_object）。取得した経路を付ける。"""
    r = M7.resolve_object(spec, state_json, object_id_text)
    return dict(r, acquired_by={"request": "R1（I′ の type=op_request と object_text）", "target_object": "R2（I′ の object_id_text の自由記述を、公開の目印と公開の配置に照合）"}, move9_version=MOVE9_VERSION)


def wish_from_move_event(ev):
    """v7 の移動の依頼（op_goal・goal_type=object_move）を、v9 の移動の希望 1 件にする。発話ID・人物・基準案・取得した経路を持つ。"""
    mv = ev.get("move") or {}
    dest = mv.get("destination") or {}
    relation = "lawn_edge" if dest.get("lawn_edge") else "near_tree" if dest.get("near_tree") else "direction" if dest.get("toward") else None
    return {"kind": "move_wish", "person": ev.get("person"), "utterance_id": ev.get("utterance_id"), "base_proposal_id": ev.get("base_proposal_id"), "ev_id": ev.get("ev_id"),
            "span": ev.get("span"), "target_id": (ev.get("target") or {}).get("object_id"), "target_text": (ev.get("target") or {}).get("object_id_text"),
            "resolution": mv.get("resolution"), "usable": bool(ev.get("usable")), "conditional": bool(mv.get("conditional")),
            "destination": {"relation": relation, "side": dest.get("side"), "toward": dest.get("toward"), "text": dest.get("text"), "reference_proposal_id": ev.get("base_proposal_id"),
                            "reference_edge": (f"参照案 {ev.get('base_proposal_id')} の時点の芝生の領域の、{dest.get('side')}側の辺" if relation == "lawn_edge" and dest.get("side") else None)},
            "unsupported": (["通り道・周回（位置だけで達成としない）"] if dest.get("passage_condition") else []),
            "valid": {"scope": "this_turn", "from_proposal": ev.get("base_proposal_id")},
            "acquired_by": {"request": "R1", "target_object": "R2", "destination": "R2（I′ の scope.text・span の語を規則で読む）"}, "move9_version": MOVE9_VERSION}


# ------------------------------------------------------------------------------------ 幾何（芝生の縁）
def _lawn_poly(state):
    r = M7._lawn_region(state)
    if r is None or SW.shape_area(r["shape"]) <= 0:
        return None
    return SW.shape_poly(r["shape"])


def _in_poly(x, z, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        x1, z1 = poly[i]
        x2, z2 = poly[(i + 1) % n]
        if (z1 > z) != (z2 > z) and x < (x2 - x1) * (z - z1) / (z2 - z1) + x1:
            inside = not inside
    return inside


def edge_relation(state, x, z, side):
    """点と、芝生（state の形）の side 側の縁の関係。戻り値: {d_side, d_any, inside, nearest_is_side}。芝生がなければ None。"""
    poly = _lawn_poly(state)
    if poly is None or side not in M7.DIR_AXIS:
        return None
    d_side = M7.lawn_edge_distance(state, x, z, side)
    d_any = round(min(M7._seg_dist(x, z, poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))), 3)
    if d_side is None:
        return None
    return {"d_side": d_side, "d_any": d_any, "inside": _in_poly(x, z, poly), "nearest_is_side": d_side <= d_any + EDGE_TIE_M}


def _target_pos(base_state, cand, target_id):
    b0 = base_state.objects.get(target_id)
    if b0 is None:
        return None, None, False
    mv = M7.moved_to(cand, target_id)
    removed = any(o["op"] == "remove_object" and o.get("id") == target_id for o in cand["ops"])
    if removed:
        return (b0["x"], b0["z"]), None, False
    if mv is None:
        return (b0["x"], b0["z"]), (b0["x"], b0["z"]), False
    return (b0["x"], b0["z"]), (mv["x"], mv["z"]), True


def move_checks(scene, ev, base_cand, cand, wish, theta_m=EDGE_THETA_M):
    """候補 1 件について、移動の希望 1 件の確認項目（c1〜c4）を別々に判定する。ev は支援側の評価器（公開の配置から値を数える）。"""
    tid = wish.get("target_id")
    out = {"utterance_id": wish.get("utterance_id"), "person": wish.get("person"), "target_id": tid, "acquired_by": wish.get("acquired_by"),
           "c1_target_resolved": bool(tid and (wish.get("resolution") or {}).get("unique")), "unsupported": list(wish.get("unsupported") or [])}
    if not out["c1_target_resolved"]:
        return dict(out, c2_moved=None, c3_closer=None, c4_relation=None, note="対象が一意に決まらない（確認項目は判定しない）")
    b_state = SW.State.from_json(base_cand["state"])
    c_state = SW.State.from_json(cand["state"])
    p0, p1, moved = _target_pos(b_state, cand, tid)
    dest = wish.get("destination") or {}
    side, rel = dest.get("side"), dest.get("relation")
    out.update(c2_moved=moved, from_xz=p0, to_xz=p1 if moved else None, removed=p1 is None,
               move_distance_m=round(math.hypot(p1[0] - p0[0], p1[1] - p0[1]), 3) if moved else 0.0, relation=rel, side=side, theta_m=theta_m)
    lawn_changed = any(o["op"] == "set_region_variant" for o in cand["ops"])
    out["lawn_changed"] = lawn_changed
    avail = (p1 is not None) and not any(k == tid for k in (cand["features"].get("benches_unavailable") or {}))
    out["target_available_after"] = avail
    if rel == "lawn_edge" and side and p0 is not None:
        r0 = edge_relation(b_state, p0[0], p0[1], side)                                   # 参照案の芝生・動く前
        r1 = edge_relation(b_state, p1[0], p1[1], side) if p1 is not None else None       # 参照案の芝生・動いた後
        rc = edge_relation(c_state, p1[0], p1[1], side) if p1 is not None else None       # 候補の芝生・動いた後
        d0, d1, dc = (r0 or {}).get("d_side"), (r1 or {}).get("d_side"), (rc or {}).get("d_side")
        closer_ref = bool(moved and d0 is not None and d1 is not None and d1 <= d0 - CLOSER_EPS_M)
        closer_lawn_only = bool((not moved) and d0 is not None and dc is not None and dc <= d0 - CLOSER_EPS_M)
        met_geom = bool(rc and dc is not None and dc <= theta_m + 1e-9 and not rc["inside"] and rc["nearest_is_side"] and avail)
        out.update(edge_distance_ref_before_m=d0, edge_distance_ref_after_m=d1, edge_distance_cand_after_m=dc,
                   c3_closer=closer_ref, closer_by_lawn_change_only=closer_lawn_only,
                   c4_relation=bool(moved and met_geom), relation_geometry_without_move=bool((not moved) and met_geom),
                   relation_detail=None if rc is None else {"within_theta": dc is not None and dc <= theta_m + 1e-9, "outside_lawn": not rc["inside"], "nearest_edge_is_side": rc["nearest_is_side"], "available": avail},
                   relation_by_theta={str(t): bool(moved and rc and dc is not None and dc <= t + 1e-9 and not rc["inside"] and rc["nearest_is_side"] and avail) for t in (theta_m,) + tuple(EDGE_THETA_SENS)})
    elif rel == "near_tree" and p0 is not None:
        trees = [o for o in c_state.objects.values() if o["type"] == "tree"]
        dist = scene.st["rest_tree_dist_m"]
        near = bool(p1 is not None and min((math.hypot(p1[0] - t["x"], p1[1] - t["z"]) for t in trees), default=float("inf")) <= dist)
        in_side = None
        if side and side in ev.rv.scopes and p1 is not None:
            in_side = point_in_scope(ev.rv.scopes[side], p1[0], p1[1], scene.W, scene.H) is True
        out.update(c3_closer=None, c4_relation=bool(moved and near and avail and (in_side is not False)),
                   relation_detail={"near_tree": near, "in_side_scope": in_side, "available": avail, "tree_dist_m": dist})
    elif rel == "direction" and dest.get("toward") and p0 is not None:
        ax, sg = M7.DIR_AXIS[dest["toward"]]
        delta = None if p1 is None else ((p1[0] - p0[0]) if ax == "x" else (p1[1] - p0[1]))
        ok = bool(moved and delta is not None and delta * sg >= CLOSER_EPS_M)
        out.update(c3_closer=ok, c4_relation=ok, relation_detail={"toward": dest["toward"], "delta_m": None if delta is None else round(delta, 3)})
    else:
        out.update(c3_closer=None, c4_relation=None, relation_detail={"note": "移動先の関係が読めない（確認項目 c3・c4 は判定しない）"})
    return out


def seat_keep_diagnostics(scene, ev, base_cand, cand, target_id):
    """c6 の診断（合否にしない）: 東西の木の近くの席と、対象を除く南の席。対象を除く席数は、候補自身の状態から数える（物理配置の鍵のキャッシュを使わない）。"""
    def south_others(c):
        st = SW.State.from_json(c["state"])
        un = set((c["features"].get("benches_unavailable") or {}))
        sc = ev.rv.scopes.get("南")
        tot = 0
        for oid, o in st.objects.items():
            if o["type"] != "bench" or oid == target_id or oid in un:
                continue
            if sc is not None and point_in_scope(sc, o["x"], o["z"], scene.W, scene.H) is True:
                tot += scene.st["seat_capacity"]["bench"]
        return tot
    rest = {lab: {"base": ev.value(base_cand, "rest_seats", {"kind": "geographic", "label": lab}), "cand": ev.value(cand, "rest_seats", {"kind": "geographic", "label": lab})} for lab in ("東", "西")}
    sb, sc_ = south_others(base_cand), south_others(cand)
    return {"rest_seats": rest, "rest_kept": all(v["cand"] is not None and v["cand"] >= v["base"] - 1e-9 for v in rest.values()),
            "south_seats_other_benches": {"base": sb, "cand": sc_}, "south_kept": sc_ >= sb, "id_safe": True}


def others_impact(row_base, row_cand, requester):
    """c6: 各人の項目別の満足度と効用の、基準案からの変化（改善・維持・悪化）。row は score7 の行。"""
    out = {}
    for p, v in row_cand["per_person"].items():
        b = row_base["per_person"][p]
        items = {}
        for k, s in v["s"].items():
            d = round(s - b["s"][k], 6)
            vals_c = [x.get("value") for x in v["detail"][k]]
            vals_b = [x.get("value") for x in b["detail"][k]]
            items[k] = {"s_base": b["s"][k], "s_cand": s, "delta_s": d, "values_base": vals_b, "values_cand": vals_c, "change": "改善" if d > 1e-9 else "悪化" if d < -1e-9 else "維持"}
        dU = round(v["U"] - b["U"], 9)
        out[p] = {"role": "依頼した本人" if p == requester else "他者", "U_base": b["U"], "U_cand": v["U"], "delta_U": dU, "change": "改善" if dU > 1e-9 else "悪化" if dU < -1e-9 else "維持", "items": items}
    return out


# ------------------------------------------------------------------------------------ c5 操作間の優先
ADD_W = r"(?:増や|追加|足(?:し|す|さ)|増設)"
MOVE_W = r"(?:移し|移す|移動|動かし|動かす)"
NEG_ADD = r"(?:増やさ(?:ず|ない|なく)|追加(?:せず|しない|しなく)|足さ(?:ず|ない|なく)|増設(?:せず|しない))"
NEG_DEC = r"(?:減らさ(?:ず|ない|なく)|減らしたくな)"
BENCH_SUBJ = r"(?:ベンチ|台数|台)"
SEAT_SUBJ = r"(?:席数|座席|席)"
RX_PREFER = re.compile(ADD_W + r"[^。]*?より[^。]*?" + MOVE_W)
RX_NO_ADD_BENCH = re.compile(BENCH_SUBJ + r"[はをも]?[^。、]{0,12}?" + NEG_ADD)
RX_NO_ADD_SEAT = re.compile(SEAT_SUBJ + r"[はをも]?[^。、]{0,12}?" + NEG_ADD)
RX_NO_DEC_SEAT = re.compile(SEAT_SUBJ + r"[はをも]?[^。、]{0,12}?" + NEG_DEC)
PRIORITY_KINDS = {"prefer_move_over_add": "増設より既存ベンチの移動を希望する", "no_add": "ベンチを増設しない", "no_seat_increase": "総席数を増やさない", "no_seat_decrease": "総席数を減らさない"}


def read_op_priority(span):
    """根拠部分（span）から、操作間の優先を語の類型で読む（R2）。戻り値: [{kind, matched}]。読めなければ空。個別の例文専用の分岐はない。"""
    out = []
    for sent in [s for s in re.split(r"[。\n]", _nfkc(span)) if s]:
        for kind, rx in (("prefer_move_over_add", RX_PREFER), ("no_add", RX_NO_ADD_BENCH), ("no_seat_increase", RX_NO_ADD_SEAT), ("no_seat_decrease", RX_NO_DEC_SEAT)):
            m = rx.search(sent)
            if m and not any(o["kind"] == kind for o in out):
                out.append({"kind": kind, "matched": m.group(0)})
    return out


def op_priority_records(person, utterance_id, base_proposal_id, evidence_items, target_ids=()):
    """I′ の証拠（保存した構造化出力の evidence）から、操作間の優先の記録を作る。出力仕様に欄がないので、依頼（op_request）の span を R2 の規則で読む。"""
    recs = []
    for i, it in enumerate(evidence_items or []):
        if not isinstance(it, dict) or it.get("type") != "op_request":
            continue
        for r in read_op_priority(it.get("span")):
            if any(x["priority"] == r["kind"] for x in recs):
                continue
            recs.append({"kind": "op_priority", "priority": r["kind"], "label": PRIORITY_KINDS[r["kind"]], "person": person, "utterance_id": utterance_id, "base_proposal_id": base_proposal_id,
                         "span": it.get("span"), "matched": r["matched"], "iprime_index": i, "target_ids": list(target_ids), "valid": {"scope": "this_turn", "from_proposal": base_proposal_id},
                         "acquired_by": "R2（I′ の op_request の span を語の類型で読む。I′ の構造化項目に操作間の優先の欄はない）",
                         "not_inferred": ["評価項目間の重要度（重みは変えない）", "次の巡以降の優先"], "move9_version": MOVE9_VERSION})
    return recs


def edit_profile(base_cand, cand, target_ids=()):
    ops = cand["ops"]
    n_add = sum(1 for o in ops if o["op"] == "add_object")
    n_rem = sum(1 for o in ops if o["op"] == "remove_object")
    moved = [o.get("id") for o in ops if o["op"] == "move_object"]
    n_var = sum(1 for o in ops if o["op"] == "set_region_variant")
    tm = any(t in moved for t in target_ids) if target_ids else bool(moved)
    return {"n_add": n_add, "n_remove": n_rem, "n_move": len(moved), "n_variant": n_var, "moved_ids": moved, "target_moved": tm,
            "seats_delta": cand["features"]["seats"] - base_cand["features"]["seats"]}


def edit_class(cand):
    ops = cand["ops"]
    kinds = {o["op"] for o in ops}
    if not ops:
        return "現状維持"
    if kinds == {"move_object"}:
        return "移動だけ"
    if kinds == {"add_object"}:
        return "増設だけ"
    if kinds == {"add_object", "move_object"}:
        return "移動と増設の併用"
    return "その他"


def priority_status(rec, base_cand, cand, strict=False):
    """操作間の優先 1 件を、候補が実際に含む編集から判定する（by_candidate_edits）。"""
    pf = edit_profile(base_cand, cand, rec.get("target_ids") or ())
    k = rec["priority"]
    if k == "prefer_move_over_add":
        tier = "move_without_add" if (pf["target_moved"] and pf["n_add"] == 0) else "add_with_move" if (pf["target_moved"] and pf["n_add"] > 0) else "add_without_move" if pf["n_add"] > 0 else "neither"
        met = (pf["n_add"] == 0) if strict else (tier != "add_without_move")
        return {"priority": k, "utterance_id": rec["utterance_id"], "person": rec["person"], "met": met, "tier": tier, "strict": bool(strict)}
    if k == "no_add":
        return {"priority": k, "utterance_id": rec["utterance_id"], "person": rec["person"], "met": pf["n_add"] == 0, "n_add": pf["n_add"]}
    if k == "no_seat_increase":
        return {"priority": k, "utterance_id": rec["utterance_id"], "person": rec["person"], "met": pf["seats_delta"] <= 0, "seats_delta": pf["seats_delta"]}
    if k == "no_seat_decrease":
        return {"priority": k, "utterance_id": rec["utterance_id"], "person": rec["person"], "met": pf["seats_delta"] >= 0, "seats_delta": pf["seats_delta"]}
    return {"priority": k, "utterance_id": rec["utterance_id"], "person": rec["person"], "skipped": "unknown priority"}


def is_add_goal(g):
    """使える増設の操作目標（座席・木の近くの席・台数を増やす向き、または数量の追加）。row['op_goals'] の 1 件。"""
    if "met" not in g or g.get("item") not in ("seats", "rest_seats", "bench_count"):
        return False
    return g.get("direction") == "+" or (g.get("goal_type") == "quantity" and g.get("mode") in ("delta", "total") and g.get("direction") != "-")


def both_goals_persons(op_goal_rows, wishes):
    """同じ人物に、その巡の使える増設の操作目標と、使える移動の依頼の両方がある人物。"""
    movers = {w["person"] for w in wishes if w.get("usable") and w.get("target_id")}
    adders = {g.get("person") for g in op_goal_rows if is_add_goal(g)}
    return sorted(movers & adders)


# ------------------------------------------------------------------------------------ 鍵（重複除去・キャッシュ）
def identity_key(state, named_ids=()):
    """物理配置の鍵に、名指しされた対象 ID の位置だけを足す。名指しがなければ physical_key と同じ。"""
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    pk = CA.physical_key(st)
    if not named_ids:
        return pk
    pos = sorted((oid, round(st.objects[oid]["x"], 3), round(st.objects[oid]["z"], 3)) if oid in st.objects else (oid, None, None) for oid in sorted(set(named_ids)))
    return pk + "|" + B.fingerprint(pos)[:16]


def cand_cache_key9(spec, lawn_partial, base_state, gen, next_id, base_id, named_ids=()):
    """候補集合のキャッシュの鍵（pipeline6 の鍵に、名指しの ID と基準案での位置を足す）。名指しがなければ pipeline6 と同じ内容になる。"""
    st = base_state if isinstance(base_state, SW.State) else SW.State.from_json(base_state)
    parts = [spec, lawn_partial, CA.physical_key(st), gen, next_id, base_id]
    if named_ids:
        parts.append({"named_ids": sorted((oid, round(st.objects[oid]["x"], 3), round(st.objects[oid]["z"], 3)) if oid in st.objects else (oid, None, None) for oid in sorted(set(named_ids)))})
    return B.fingerprint(parts)


def generate_named(scene, base_state, prefix, max_edits=None, budget=None, base_id=None, named_ids=()):
    """candgen3.generate と同じ列挙で、重複除去の鍵だけを identity_key にする（名指しの ID がある時だけ ID を区別）。旧版の関数は変えない。"""
    max_edits = scene.spec["edit_permission"]["per_proposal"]["max_edits"] if max_edits is None else max_edits
    bud = dict(CG.BUDGET_DEFAULT, **(budget or {}))
    t0 = time.time()
    singles = CA.single_ops(scene, base_state)
    out, seen, seen_phys = [], set(), set()
    excl = {"duplicate_identity": 0, "geometry": 0, "rejected": 0}
    n_combos, n_dup_phys_kept, truncated = 0, 0, None
    for n in range(0, max_edits + 1):
        for c in itertools.combinations(range(len(singles)), n):
            ops = [singles[i] for i in c]
            if any(CA._conflict(a, b) for a, b in itertools.combinations(ops, 2)):
                continue
            rv = [o for o in ops if o["op"] == "set_region_variant"]
            if len(rv) > 1 and len({o["id"] for o in rv}) < len(rv):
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
            pk = CA.physical_key(st)
            k = identity_key(st, named_ids)
            if k in seen:
                excl["duplicate_identity"] += 1
                continue
            seen.add(k)
            if scene.geometry_violations(st):
                excl["geometry"] += 1
                continue
            if pk in seen_phys:
                n_dup_phys_kept += 1
            seen_phys.add(pk)
            f = scene.features(st)
            f.pop("_masks", None)
            cand = {"cand_id": f"{prefix}{len(out):05d}", "order": len(out), "base_id": base_id, "ops": ops, "n_edits": len(ops), "state": st.to_json(), "physical_key": pk, "identity_key": k,
                    "features": f, "change": CG.change_amount(base_state, st)}
            cand["class"] = CG.classify(scene, cand)
            out.append(cand)
        if truncated:
            break
    meta = {"version": MOVE9_VERSION, "dedup": "identity_key（名指しの ID の位置を含む）" if named_ids else "physical_key（旧版と同じ）", "named_ids": sorted(set(named_ids)),
            "n_single_ops": len(singles), "n_combos_enumerated": n_combos, "excluded": excl, "n_valid": len(out), "n_physical_layouts": len({c["physical_key"] for c in out}),
            "n_kept_only_by_named_id": n_dup_phys_kept, "max_edits": max_edits, "budget": bud, "truncated": truncated, "elapsed_sec": round(time.time() - t0, 2)}
    return out, meta


# ------------------------------------------------------------------------------------ 採点の包み（score7 の結果を並べ直す）
def rerank9(r7, cands, base_cand, scene, ev, wishes=(), priorities=(), options=None, checks_cache=None):
    """score7 の結果 r7（use_moves=False で得たもの）に、移動の確認項目と操作間の優先の未達数を足して並べ直す。効用・F・M・同点規則は変えない。
    options: moved（c2 を数える）, dest（None／'closer'＝c3／'relation'＝c4）, priority（'off'／'both_goals_only'／'by_candidate_edits'）, priority_strict, count（'per_wish'／'per_check'）, theta_m。
    戻り値は score7 と同じ形に、行ごとの move9（確認項目・優先・数えた未達）を足したもの。"""
    opt = dict(OPTIONS_OFF, **(options or {}))
    by_c = {c["cand_id"]: c for c in cands}
    usable = [w for w in wishes if w.get("usable") and w.get("target_id")]
    cache = checks_cache if checks_cache is not None else {}
    rows = [dict(x) for x in r7["rows"]]
    base_row = next(x for x in rows if x["cand_id"] == base_cand["cand_id"])
    both = both_goals_persons(base_row.get("op_goals") or [], usable) if opt["priority"] == "both_goals_only" else []
    for row in rows:
        c = by_c[row["cand_id"]]
        units, detail, discount = {}, [], 0
        for w in wishes:
            ck = (row["cand_id"], w.get("utterance_id"), w.get("ev_id"), opt["theta_m"])
            if ck not in cache:
                cache[ck] = move_checks(scene, ev, base_cand, c, w, opt["theta_m"])
            st = cache[ck]
            enabled = []
            if w in usable:
                if opt["moved"]:
                    enabled.append(("c2_moved", st["c2_moved"]))
                if opt["dest"] == "closer" and st.get("c3_closer") is not None:
                    enabled.append(("c3_closer", st["c3_closer"]))
                if opt["dest"] == "relation" and st.get("c4_relation") is not None:
                    enabled.append(("c4_relation", st["c4_relation"]))
            detail.append({"wish": w.get("utterance_id"), "usable": w in usable, "conditional": w.get("conditional"), "checks": {k: st.get(k) for k in ("c1_target_resolved", "c2_moved", "c3_closer", "c4_relation")},
                           "enabled": [k for k, _ in enabled], "unmet": [k for k, v in enabled if not v]})
            if enabled:
                units.setdefault(w.get("utterance_id"), []).extend(not v for _, v in enabled)
        pstat = []
        if opt["priority"] == "by_candidate_edits":
            for rec in priorities:
                ps = priority_status(rec, base_cand, c, opt["priority_strict"])
                pstat.append(ps)
                if "met" in ps:
                    units.setdefault(rec.get("utterance_id"), []).append(not ps["met"])
        elif opt["priority"] == "both_goals_only" and both:
            # 適用: 両方の目標を持つ人物の移動の確認項目が全て満たされた候補では、その人の増設の操作目標の未達を数えない
            for p in both:
                ok = all(not any(units.get(w.get("utterance_id"), [True])) for w in usable if w["person"] == p)
                if ok:
                    discount += sum(1 for g in (row.get("op_goals") or []) if g.get("person") == p and is_add_goal(g) and not g["met"])
            pstat.append({"mode": "both_goals_only", "applied_to": both, "discounted_add_goal_unmet": discount})
        n_wish = sum(1 for v in units.values() if any(v))
        n_check = sum(sum(1 for x in v if x) for v in units.values())
        n9 = n_wish if opt["count"] == "per_wish" else n_check
        base_unmet = row.get("unmet_total", row["op_unmet"])
        row["move9"] = {"wishes": detail, "priorities": pstat, "unmet_per_wish": n_wish, "unmet_per_check": n_check, "counted": n9, "discount": discount}
        row["unmet9"] = base_unmet - discount + n9
    st_tie = (r7.get("settings") or {}).get("tie_rule")
    head = lambda x: (x["geom"] > 0, x["unmet9"], x["total"])  # noqa: E731
    idk = lambda x: by_c[x["cand_id"]].get("identity_key") or by_c[x["cand_id"]]["physical_key"]  # noqa: E731
    if st_tie == "tie-public-change-v1":
        use = sorted(rows, key=lambda x: head(x) + (x["n_edits"],) + tuple(x["tie_key"]) + (idk(x), x["order"]))
    else:
        use = sorted(rows, key=lambda x: head(x) + (x["n_edits"], x["order"]))
    for i, x in enumerate(use):
        x["rank"] = i + 1
    b = use[0]
    ties = [x["cand_id"] for x in use if head(x) == head(b)]
    nxt = next((x for x in use[1:] if head(x) != head(b)), None)
    if nxt is None:
        why = "全候補が同点（同点規則で決定）"
    elif b["unmet9"] != nxt["unmet9"]:
        why = f"未達数（{b['unmet9']} 対 次点 {nxt['unmet9']}）" + (f"、同点 {len(ties)} 件は同点規則" if len(ties) > 1 else "")
    else:
        why = f"F+M（{b['total']} 対 次点 {nxt['total']}）" + (f"、同点 {len(ties)} 件は同点規則" if len(ties) > 1 else "")
    return {"rows": use, "chosen": b["cand_id"], "ties": ties, "n_ties": len(ties), "by_id": {x["cand_id"]: x for x in use}, "rank": {x["cand_id"]: x["rank"] for x in use},
            "decided_by": why, "options": opt, "both_goals_persons": both, "move9_version": MOVE9_VERSION}


def extra_conditions9(scene, ev, base_cand, wishes=(), priorities=(), options=None, checks_cache=None):
    """select9.score9 の extra_conditions に渡す関数を作る（rerank9 と同じ判定を、conditions9 の条件の形で返す）。戻り値の関数は (row, cand) → 条件の一覧。
    同じ発話の移動の希望に属する確認項目と、同じ発話の操作間の優先は同じ鍵にする。conditions9.count_unmet の dedup が per_wish、each が per_check に当たる。
    both_goals_only は増設の操作目標の未達を差し引く処理で、条件の一覧では表せない（rerank9 を使う）。ここでは priority='by_candidate_edits' だけを条件にする。"""
    opt = dict(OPTIONS_OFF, **(options or {}))
    usable = [w for w in wishes if w.get("usable") and w.get("target_id")]
    cache = checks_cache if checks_cache is not None else {}

    def conds(row, cand):
        out = []
        for w in usable:
            ck = (cand["cand_id"], w.get("utterance_id"), w.get("ev_id"), opt["theta_m"])
            if ck not in cache:
                cache[ck] = move_checks(scene, ev, base_cand, cand, w, opt["theta_m"])
            st = cache[ck]
            enabled = []
            if opt["moved"]:
                enabled.append("c2_moved")
            if opt["dest"] == "closer" and st.get("c3_closer") is not None:
                enabled.append("c3_closer")
            if opt["dest"] == "relation" and st.get("c4_relation") is not None:
                enabled.append("c4_relation")
            for name in enabled:
                out.append({"source": "move9", "record_kind": name, "ev_id": w.get("ev_id"), "person": w.get("person"), "utterance_id": w.get("utterance_id"), "valid": "this_turn",
                            "item": None, "scope_key": None, "key": ("move_wish", w.get("person"), w.get("utterance_id")), "met": bool(st[name]), "skipped": None, "value": None,
                            "target_id": w.get("target_id"), "acquired_by": w.get("acquired_by"), "unsupported": list(w.get("unsupported") or [])})
        if opt["priority"] == "by_candidate_edits":
            for rec in priorities:
                ps = priority_status(rec, base_cand, cand, opt["priority_strict"])
                if "met" in ps:
                    out.append({"source": "move9", "record_kind": "op_priority:" + rec["priority"], "ev_id": None, "person": rec.get("person"), "utterance_id": rec.get("utterance_id"), "valid": "this_turn",
                                "item": None, "scope_key": None, "key": ("move_wish", rec.get("person"), rec.get("utterance_id")), "met": bool(ps["met"]), "skipped": None, "value": None,
                                "target_id": (rec.get("target_ids") or [None])[0], "acquired_by": rec.get("acquired_by"), "tier": ps.get("tier")})
        return out
    return conds


def options_label(opt):
    o = dict(OPTIONS_OFF, **(opt or {}))
    parts = []
    if o["moved"]:
        parts.append("対象を動かす")
    if o["dest"] == "closer":
        parts.append("縁に近づく")
    if o["dest"] == "relation":
        parts.append(f"移動先の関係（θ={o['theta_m']} m）")
    if o["priority"] != "off":
        parts.append({"both_goals_only": "操作間の優先（両方の目標がある時だけ）", "by_candidate_edits": "操作間の優先（候補の編集から判定" + ("・厳しい読み" if o["priority_strict"] else "") + "）"}[o["priority"]])
    return ("＋".join(parts) or "数えない（実行時と同じ）") + f"／{ {'per_wish': '希望ごと', 'per_check': '確認項目ごと'}[o['count']] }"


def clone_with_ids(cand, id_map):
    """検査用: 候補の物体 ID を入れ替えた写し（物理配置は同じ）。"""
    c = copy.deepcopy(cand)
    for o in c["state"]["objects"]:
        o["id"] = id_map.get(o["id"], o["id"])
    for o in c["ops"]:
        if o.get("id") in id_map:
            o["id"] = id_map[o["id"]]
    return c
