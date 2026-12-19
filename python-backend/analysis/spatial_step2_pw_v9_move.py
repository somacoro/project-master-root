"""pw-dev-v9（担当 M）: 個別のベンチの移動と操作間の優先の、無送信の実装確認と開発診断（新規の研究 API は使わない。送信 0 回）。

  run      … r2B の T1（round2。基準案 P002）と T2（round5。基準案 P005）で、六つの影響（対象の特定／対象を動かす／移動先に近づく／移動先の関係／操作間の優先／他者の希望）を
              一つずつ足して比べる。重複除去は旧版（physical_key）と、名指しの ID の位置を鍵に足す別条件（identity_key）の両方で行う。
              T2 の逆方向の移動の原因の小さな対照、人工の対照（芝生の形だけの変化・ID の違う同じ物理配置・キャッシュの鍵・両方の目標がある合成例）を含む。
  figures  … 代表例の配置図（同じ視点・縮尺）
条件は protocol/prereg_v9.json の D7_move と protocol/prereg_v9_move.json（計算の前に保存）。保存記録を使う分析は事後・探索的、人工の対照は機構の動作確認。
出力: doc/research/spatial_consensus/step2_v2/pref_weights/v9/runs/pw-v9-20261219a/move/。v8 以前の保存先には書かない。旧版のコードは変えない。
"""
import argparse
import copy
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.setdefault("PW_V7_SCRATCH", "/private/tmp/claude-501/s/285078672794/scratchpad/v8_work")
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw_v7 as V7  # noqa: E402  （R2 の保存記録・候補集合・文脈・v7 の状態の作り直しを再利用する。v7 の出力先には書かない）
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w7 import move7 as M7  # noqa: E402
from plaza_backend.consensus_w7 import select7 as S7  # noqa: E402
from plaza_backend.consensus_w9 import move9 as M9  # noqa: E402

sys.argv = _ARGV
R = V7.R
OUT9 = V7.PW.OUT / "v9"
RUN_ID = "pw-v9-20261219a"
RUN9 = OUT9 / "runs" / RUN_ID / "move"
FIG = OUT9 / "report" / "figures"
PERSONS = V7.PERSONS
jdump, load, sha_obj = V7.jdump, V7.load, V7.sha_obj
POINTS = [("T1", "r2B", 2, "P002 への反応と P002→P003 の選択"), ("T2", "r2B", 5, "P005 への反応と P005→P006 の選択")]
ops_text = lambda c: V7.P6.P3.ops_text(c["ops"]) if c["ops"] else "（変更なし）"  # noqa: E731

COND = [
    ("K0", "実行時（移動の依頼を数えない）", {}),
    ("K1", "対象を動かす（c2）だけ", {"moved": True}),
    ("K2", "動かし、縁に近づく（c2＋c3）", {"moved": True, "dest": "closer"}),
    ("K3", "動かし、移動先の関係を満たす（c2＋c4）", {"moved": True, "dest": "relation"}),
    ("P", "操作間の優先だけ（候補の編集から判定）", {"priority": "by_candidate_edits"}),
    ("K1Pb", "K1＋操作間の優先（両方の目標がある時だけ）", {"moved": True, "priority": "both_goals_only"}),
    ("K1P", "K1＋操作間の優先（候補の編集から判定）", {"moved": True, "priority": "by_candidate_edits"}),
    ("K3P", "K3＋操作間の優先（候補の編集から判定）", {"moved": True, "dest": "relation", "priority": "by_candidate_edits"}),
    ("K3Ps", "K3＋操作間の優先（厳しい読み: 追加を含めば未達）", {"moved": True, "dest": "relation", "priority": "by_candidate_edits", "priority_strict": True}),
    ("K2c", "K2 を確認項目ごとに数える", {"moved": True, "dest": "closer", "count": "per_check"}),
    ("K3c", "K3 を確認項目ごとに数える", {"moved": True, "dest": "relation", "count": "per_check"}),
    ("K3Pc", "K3P を確認項目ごとに数える", {"moved": True, "dest": "relation", "priority": "by_candidate_edits", "count": "per_check"}),
]


def prereg_sha():
    return {n: (OUT9 / "protocol" / f"{n}.sha256").read_text(encoding="utf-8").split()[0] for n in ("prereg_v9", "prereg_v9_move")}


def _person_detail(row):
    return {p: {"U": v["U"], "w": v["w"], "items": {k: {"s": v["s"][k], "values": [{kk: d.get(kk) for kk in ("scope_key", "value", "s", "suff_base") if d.get(kk) is not None} for d in v["detail"][k]]} for k in v["s"]}}
            for p, v in row["per_person"].items()}


def _row_view(r9, row, cand, base_row, base_cand, scene, ev, wishes, requester, target):
    out = {"cand_id": row["cand_id"], "rank": row["rank"], "class": M9.edit_class(cand), "ops_text": ops_text(cand), "n_edits": row["n_edits"], "physical_key": cand["physical_key"], "features": {f: cand["features"][f] for f in V7.FEATS},
           "F": row["F"], "M": row["M"], "total": row["total"], "op_unmet": row["op_unmet"], "unmet9": row["unmet9"], "move9": row["move9"], "persons": _person_detail(row),
           "op_goals": [{kk: g.get(kk) for kk in ("person", "item", "scope", "goal_type", "direction", "met", "skipped") if g.get(kk) is not None} for g in row.get("op_goals") or []],
           "edit_profile": M9.edit_profile(base_cand, cand, [target] if target else ()),
           "c6_others": M9.others_impact(base_row, row, requester)}
    if target:
        out["checks"] = [M9.move_checks(scene, ev, base_cand, cand, w) for w in wishes]
        out["c6_seat_diagnostics"] = M9.seat_keep_diagnostics(scene, ev, base_cand, cand, target)
    return out


def _why(x, top):
    """代表候補が、その条件の選択案と比べてどの鍵で下になったか（選択の鍵の順: 幾何の違反、未達数、F+M、同点規則）。"""
    if x["cand_id"] == top["cand_id"]:
        return "選択案"
    if (x["geom"] > 0) != (top["geom"] > 0):
        return "幾何の違反"
    if x["unmet9"] != top["unmet9"]:
        return f"未達数（{x['unmet9']} 対 選択案 {top['unmet9']}）"
    if x["total"] != top["total"]:
        return f"F+M（{x['total']} 対 選択案 {top['total']}）"
    return "同点規則（編集数・変化量・鍵の順）"


COUNT_PAIRS = (("K2", "K2c"), ("K3", "K3c"), ("K3P", "K3Pc"))


def _conditions(name, cands, r7, base_cand, scene, ev, wishes, priorities, requester, target, cache):
    by = {c["cand_id"]: c for c in cands}
    cls = {c["cand_id"]: M9.edit_class(c) for c in cands}
    out, keep = {}, {}
    for cid, label, opt in COND:
        r9 = M9.rerank9(r7, cands, base_cand, scene, ev, wishes, priorities, opt, cache)
        base_row = r9["by_id"][base_cand["cand_id"]]
        top = r9["rows"][0]
        reps = {}
        for cl in M9.CLASSES:
            x = next((x for x in r9["rows"] if cls[x["cand_id"]] == cl), None)
            reps[cl] = dict(_row_view(r9, x, by[x["cand_id"]], base_row, base_cand, scene, ev, wishes, requester, target), why=_why(x, top)) if x is not None else None
        out[cid] = {"label": label, "options": r9["options"], "options_label": M9.options_label(opt), "candidate_set": name, "chosen": _row_view(r9, top, by[top["cand_id"]], base_row, base_cand, scene, ev, wishes, requester, target),
                    "decided_by": r9["decided_by"], "n_ties": r9["n_ties"], "both_goals_persons": r9["both_goals_persons"], "representatives": reps,
                    "n_unmet9_zero": sum(1 for x in r9["rows"] if x["unmet9"] == 0), "rows_sha256": sha_obj([{"c": x["cand_id"], "r": x["rank"], "u": x["unmet9"], "t": x["total"]} for x in r9["rows"]])}
        keep[cid] = {"order": [x["cand_id"] for x in r9["rows"]], "rank": dict(r9["rank"]), "unmet": {x["cand_id"]: x["unmet9"] for x in r9["rows"]}}
    # 未達の数え方の比較（希望ごと 対 確認項目ごと）。選択と順位の違いを数える（条件書 counting.question）
    cnt = {}
    for a, b in COUNT_PAIRS:
        ka, kb = keep[a], keep[b]
        dist = lambda u: {str(v): sum(1 for x in u.values() if x == v) for v in sorted(set(u.values()))}  # noqa: E731
        cnt[f"{a}_vs_{b}"] = {"per_wish": a, "per_check": b, "n_candidates": len(cands), "same_choice": ka["order"][0] == kb["order"][0],
                              "n_rank_changed": sum(1 for c in ka["rank"] if ka["rank"][c] != kb["rank"][c]), "top10_same_order": ka["order"][:10] == kb["order"][:10],
                              "first_rank_that_differs": next((i + 1 for i, (x, y) in enumerate(zip(ka["order"], kb["order"])) if x != y), None),
                              "unmet_distribution": {"per_wish": dist(ka["unmet"]), "per_check": dist(kb["unmet"])}}
    return out, cnt


def _check_counts(cands, base_cand, scene, ev, wishes, cache):
    usable = [w for w in wishes if w.get("usable") and w.get("target_id")]
    out = {}
    for w in usable:
        st = []
        for c in cands:
            ck = (c["cand_id"], w.get("utterance_id"), w.get("ev_id"), M9.EDGE_THETA_M)
            if ck not in cache:
                cache[ck] = M9.move_checks(scene, ev, base_cand, c, w, M9.EDGE_THETA_M)
            st.append(cache[ck])
        out[w["utterance_id"]] = {"n_candidates": len(cands), "c2_moved": sum(1 for s in st if s["c2_moved"]), "c3_closer": sum(1 for s in st if s.get("c3_closer")),
                                  "c4_relation": {t: sum(1 for s in st if (s.get("relation_by_theta") or {}).get(t)) for t in (str(M9.EDGE_THETA_M),) + tuple(str(x) for x in M9.EDGE_THETA_SENS)},
                                  "closer_by_lawn_change_only": sum(1 for s in st if s.get("closer_by_lawn_change_only")), "relation_geometry_without_move": sum(1 for s in st if s.get("relation_geometry_without_move")),
                                  "relation_destinations": sorted({(s["to_xz"][0], s["to_xz"][1]) for s in st if s.get("c4_relation")})}
    return out


def _priorities_for_round(did, k, target):
    """その巡の発話の、保存した I′ の構造化出力から、操作間の優先を R2 の規則で読む。技術失敗の発話には作らない。"""
    dl = V7.dialogue(did)
    recs, rows = [], []
    for u in [x for x in dl["state"]["utterances"] if int(x["round"][5:]) == k]:
        out = V7.raw_output(did, u["utterance_id"])
        if out is None:
            rows.append({"utterance_id": u["utterance_id"], "person": u["person"], "raw_output": False, "note": "I′ の技術失敗（解釈なし）。操作間の優先も作らない"})
            continue
        rs = M9.op_priority_records(u["person"], u["utterance_id"], u["base_proposal_id"], out.get("evidence"), [target] if target else ())
        recs.extend(rs)
        rows.append({"utterance_id": u["utterance_id"], "person": u["person"], "raw_output": True, "R1_structured_fields_have_priority": False,
                     "op_request_spans": [it.get("span") for it in out.get("evidence", []) if it.get("type") == "op_request"], "R2_from_op_request_span": [{"priority": r["priority"], "matched": r["matched"]} for r in rs],
                     "R2_from_full_utterance（参考。選択には使わない）": M9.read_op_priority(u["text"])})
    return recs, rows


def priority_table(did="r2B"):
    """r2B の全ての巡の発話で、操作間の優先がどの経路で取得できるか（事後）。"""
    dl = V7.dialogue(did)
    rows = []
    for u in dl["state"]["utterances"]:
        out = V7.raw_output(did, u["utterance_id"])
        full = M9.read_op_priority(u["text"])
        if out is None:
            rows.append({"utterance_id": u["utterance_id"], "person": u["person"], "round": u["round"], "iprime": "technical_failure", "R1": None, "R2_op_request_span": None, "R2_full_text": [x["kind"] for x in full]})
            continue
        rs = M9.op_priority_records(u["person"], u["utterance_id"], u["base_proposal_id"], out.get("evidence"))
        any_span = []
        for it in out.get("evidence", []):
            for x in M9.read_op_priority(it.get("span")):
                any_span.append({"type": it.get("type"), "kind": x["kind"]})
        rows.append({"utterance_id": u["utterance_id"], "person": u["person"], "round": u["round"], "iprime": "ok", "R1": [], "R2_op_request_span": [r["priority"] for r in rs],
                     "R2_any_evidence_span": any_span, "R2_full_text": [x["kind"] for x in full], "matched": [r["matched"] for r in rs]})
    summ = {"n_utterances": len(rows), "n_with_priority_from_op_request_span": sum(1 for r in rows if r["R2_op_request_span"]), "n_with_priority_from_full_text": sum(1 for r in rows if r["R2_full_text"]),
            "by_kind_op_request_span": {k_: sum(1 for r in rows if k_ in (r["R2_op_request_span"] or [])) for k_ in M9.PRIORITY_KINDS},
            "by_kind_full_text": {k_: sum(1 for r in rows if k_ in (r["R2_full_text"] or [])) for k_ in M9.PRIORITY_KINDS}}
    return {"dialogue": did, "summary": summ, "rows": [r for r in rows if r["R2_op_request_span"] or r["R2_full_text"] or r["iprime"] != "ok"]}


def edge_slots(slots, base_state, wishes, within_m=5.0):
    """基準案の芝生の、依頼が指す側の縁から within_m 以内にあるベンチの置き場と、縁の関係の幾何（θ 以内・芝生の外・最も近い縁が指定した側）を満たすか。利用可否（正面の空き）は候補ごとの判定なので含めない。"""
    out = {}
    for w in wishes:
        side = w["destination"]["side"]
        occ = {(round(o["x"], 3), round(o["z"], 3)): oid for oid, o in base_state.objects.items() if o["type"] == "bench"}
        rows = []
        for s_ in slots:
            r = M9.edge_relation(base_state, s_["x"], s_["z"], side)
            if r is None or r["d_side"] > within_m:
                continue
            rows.append({"slot": s_["id"], "x": s_["x"], "z": s_["z"], "d_side_m": r["d_side"], "inside_lawn": r["inside"], "nearest_edge_is_side": r["nearest_is_side"], "occupied_by": occ.get((round(s_["x"], 3), round(s_["z"], 3))),
                         "geometry_ok_by_theta": {str(t): bool(r["d_side"] <= t + 1e-9 and not r["inside"] and r["nearest_is_side"]) for t in (M9.EDGE_THETA_M,) + tuple(M9.EDGE_THETA_SENS)}})
        rows.sort(key=lambda x: x["d_side_m"])
        out[w["utterance_id"]] = {"side": side, "n_slots_total": len(slots), "within_m": within_m, "slots": rows,
                                  "n_geometry_ok_by_theta": {str(t): sum(1 for x in rows if x["geometry_ok_by_theta"][str(t)]) for t in (M9.EDGE_THETA_M,) + tuple(M9.EDGE_THETA_SENS)}}
    return out


def point(name, did, k, label):
    t0 = time.time()
    e = R.env()
    dl = V7.dialogue(did)
    rr = dl["rounds"][f"round{k}"]
    base_id = rr["base"]
    cx = V7.context_at(did, k)
    scene, ev = cx["scene"], cx["ev"]
    gen = e["settings"]["gen"]
    tie = {"tie_rule": e["settings"]["tie_rule"]}
    base_state = SW.State.from_json(cx["props"][base_id]["state"])
    old = V7.get_set(did, k)                                    # 旧版の規則で作り直し、保存した集合ハッシュ・件数と照合（合わなければ停止する）
    out = {"timepoint": name, "label": label, "dialogue": did, "round": f"round{k}", "base": base_id, "next": rr["next"], "kind": "posthoc（保存記録の上の 1 巡の比較）"}
    # ---- K0 の照合（旧版の状態・旧版の候補集合・移動を数えない）
    store_old = V7.old_store(did, k)
    pms_old = {p: store_old.person_model(p, "B", base_id) for p in PERSONS}
    bc_old = next(c for c in old if c["n_edits"] == 0)
    r_old = S7.score7(ev, old, pms_old, store_old.op_goals_active(base_id), bc_old, tie, levels=(), moves=(), use_levels=False, use_moves=False)
    out["reproduction"] = {"set_hash_matches_saved": CA.candidate_set_hash(old) == rr["candidates"]["set_hash"], "n_candidates": len(old), "K0_choice_matches_saved": r_old["chosen"] == rr["selection"]["B"]["chosen"],
                           "saved_choice": rr["selection"]["B"]["chosen"], "total_matches_saved": r_old["by_id"][r_old["chosen"]]["total"] == rr["selection"]["B"]["total_chosen"]}
    # ---- 移動の依頼（v7 の move の規則だけで作り直した状態。他の規則は切る）
    store, _, info, _ = V7.build_state(did, k, V7.RULES_MOVE_ONLY, "rebuild")
    og = store.op_goals_active(base_id)
    pms = {p: store.person_model(p, "B", base_id) for p in PERSONS}
    out["person_models_same_as_old"] = all(pms[p]["weights"] == pms_old[p]["weights"] and pms[p]["suff"] == pms_old[p]["suff"] for p in PERSONS)
    wishes = [M9.wish_from_move_event(m) for m in store.moves_active(base_id)]
    usable = [w for w in wishes if w["usable"] and w["target_id"]]
    target = usable[0]["target_id"] if usable and len({w["target_id"] for w in usable}) == 1 else None
    requester = usable[0]["person"] if usable else None
    priorities, prio_rows = _priorities_for_round(did, k, target)
    out.update(move_wishes=wishes, target_object_id=target, requester=requester, op_priorities=priorities, op_priority_acquisition=prio_rows,
               op_goals_active=[{"person": g.get("person"), "item": g["target"]["item"], "scope": (g["target"].get("scope") or {}).get("label"), "goal_type": g.get("goal_type"), "direction": g.get("direction"), "usable": g.get("usable")} for g in og],
               weights_B={p: pms[p]["weights"] for p in PERSONS}, sufficiency={p: {f"{kk[0]}|{kk[1]}": v for kk, v in pms[p]["suff"].items()} for p in PERSONS})
    if target is None:
        out["note"] = "使える移動の依頼がない（対象が一意に決まらない）"
        return out, None
    # ---- 候補集合: 旧版の重複除去と、名指しの ID を鍵に足す別条件
    t1 = time.time()
    chk, meta0 = M9.generate_named(scene, base_state, f"{rr['next']}_", gen.get("max_edits"), gen.get("budget"), base_id, named_ids=())
    t_old = time.time() - t1
    t1 = time.time()
    named, meta1 = M9.generate_named(scene, base_state, f"{rr['next']}n_", gen.get("max_edits"), gen.get("budget"), base_id, named_ids=(target,))
    t_named = time.time() - t1
    out["candidate_sets"] = {"old": {"n": len(old), "set_hash": CA.candidate_set_hash(old), "dedup": "physical_key（旧版）", "generate_named_without_ids_reproduces_hash": CA.candidate_set_hash(chk) == rr["candidates"]["set_hash"],
                                     "excluded": meta0["excluded"], "n_combos_enumerated": meta0["n_combos_enumerated"], "generation_sec": round(t_old, 1)},
                             "named_id": {"n": len(named), "set_hash": CA.candidate_set_hash(named), "dedup": meta1["dedup"], "named_ids": meta1["named_ids"], "n_physical_layouts": meta1["n_physical_layouts"],
                                          "n_kept_only_by_named_id": meta1["n_kept_only_by_named_id"], "same_physical_layouts_as_old": {c["physical_key"] for c in named} == {c["physical_key"] for c in old},
                                          "excluded": meta1["excluded"], "truncated": meta1["truncated"], "generation_sec": round(t_named, 1)},
                             "moving_target": {"old": sum(1 for c in old if M7.moved_to(c, target)), "named_id": sum(1 for c in named if M7.moved_to(c, target))},
                             "class_counts": {nm: {cl: sum(1 for c in cs if M9.edit_class(c) == cl) for cl in M9.CLASSES} for nm, cs in (("old", old), ("named_id", named))}}
    out["edge_slots"] = edge_slots(e["spec"]["slots"], base_state, [w for w in usable if w["destination"]["relation"] == "lawn_edge"])
    res, counts, cnts, sets = {}, {}, {}, {"old": old, "named_id": named}
    for nm, cs in sets.items():
        bc = next(c for c in cs if c["n_edits"] == 0)
        r7 = S7.score7(ev, cs, pms, og, bc, tie, levels=(), moves=(), use_levels=False, use_moves=False)
        cache = {}
        counts[nm] = _check_counts(cs, bc, scene, ev, wishes, cache)
        res[nm], cnts[nm] = _conditions(nm, cs, r7, bc, scene, ev, wishes, priorities, requester, target, cache)
    out["check_counts"] = counts
    out["conditions"] = res
    out["counting_comparison"] = cnts
    # ---- 小さな対照（named_id の集合から、編集の書き方で 6 候補を取り出す）
    out["mini_control"] = mini_control(name, named, pms, og, tie, scene, ev, wishes, priorities, requester, target, rr)
    # ---- 評価側だけ: 各条件の選択案が満たす私的条件（処理には使わない）
    ev_only = {"timepoint": name, "private_conditions_met_by_chosen": {}}
    for nm, cs in sets.items():
        by = {c["cand_id"]: c for c in cs}
        for cid, _, _ in COND:
            ch = by[res[nm][cid]["chosen"]["cand_id"]]
            ev_only["private_conditions_met_by_chosen"][f"{nm}:{cid}"] = {p: {kk: (r_ := R.eval_conditions(p, ch, ev))[kk] for kk in ("n_met", "n", "all_met")} for p in PERSONS}
    out["sec"] = round(time.time() - t0, 1)
    states = {"base": cx["props"][base_id]["state"], "choices": {f"{nm}:{cid}": next(c for c in sets[nm] if c["cand_id"] == res[nm][cid]["chosen"]["cand_id"])["state"] for nm in sets for cid, _, _ in COND}}
    return out, {"ev_only": ev_only, "states": states}


def mini_control(name, named, pms, og, tie, scene, ev, wishes, priorities, requester, target, rr):
    """named_id の集合から、編集の書き方の違う少数の候補を取り出し、条件ごとの順位を示す（機構の確認。順位は取り出した候補の中での順位）。"""
    def find(pred):
        return next((c for c in named if pred(c)), None)

    def sig(c):
        return sorted((o["op"], o.get("id") if o["op"] != "add_object" else "new", o.get("slot")) for o in c["ops"])
    saved = rr["chosen"]["ops"]
    add_slots = [o["slot"] for o in saved if o["op"] == "add_object"]
    picks = {"X0 変更なし": find(lambda c: c["n_edits"] == 0),
             "X1 実行時の案（増設だけ）": find(lambda c: sig(c) == sorted(("add_object", "new", s) for s in add_slots))}
    k1 = None
    # v7 の「動かすだけ」で旧集合が選んだ形と、同じ物理配置で対象が別の置き場へ行く形
    old_form = {"T1": [("add_object", "new", "K_T6"), ("move_object", target, "K_T8")], "T2": [("add_object", "new", "K_T8"), ("move_object", target, "VB_siteS_120")]}[name]
    picks["X2 旧集合で「動かすだけ」の時に選ばれた形"] = find(lambda c: sig(c) == sorted(old_form))
    if picks["X2 旧集合で「動かすだけ」の時に選ばれた形"] is not None:
        pk = picks["X2 旧集合で「動かすだけ」の時に選ばれた形"]["physical_key"]
        k1 = find(lambda c: c["physical_key"] == pk and sig(c) != sorted(old_form) and M7.moved_to(c, target))
    picks["X3 X2 と同じ物理配置で、対象の行き先が違う形"] = k1
    picks["X4 対象だけを西の並木沿い（K_T8）へ"] = find(lambda c: sig(c) == [("move_object", target, "K_T8")])
    picks["X5 対象だけを縁の関係を満たす置き場（K_T2）へ"] = find(lambda c: sig(c) == [("move_object", target, "K_T2")])
    cs = [c for c in picks.values() if c is not None]
    bc = picks["X0 変更なし"]
    r7 = S7.score7(ev, cs, pms, og, bc, tie, levels=(), moves=(), use_levels=False, use_moves=False)
    rows = {}
    cache = {}
    for cid, label, opt in COND:
        r9 = M9.rerank9(r7, cs, bc, scene, ev, wishes, priorities, opt, cache)
        rows[cid] = {"label": label, "order": [next(k_ for k_, c in picks.items() if c is not None and c["cand_id"] == x["cand_id"]).split(" ")[0] for x in r9["rows"]],
                     "unmet9": {next(k_ for k_, c in picks.items() if c is not None and c["cand_id"] == x["cand_id"]).split(" ")[0]: x["unmet9"] for x in r9["rows"]}}
    base_row = r7["by_id"][bc["cand_id"]]
    desc = {}
    for k_, c in picks.items():
        if c is None:
            desc[k_] = None
            continue
        row = r7["by_id"][c["cand_id"]]
        chk = [M9.move_checks(scene, ev, bc, c, w) for w in wishes if w.get("usable")]
        desc[k_] = {"cand_id": c["cand_id"], "ops_text": ops_text(c), "class": M9.edit_class(c), "physical_key": c["physical_key"], "features": {f: c["features"][f] for f in V7.FEATS}, "total": row["total"], "F": row["F"], "M": row["M"],
                    "U": {p: v["U"] for p, v in row["per_person"].items()}, "tie_key": list(row["tie_key"][:3]),
                    "checks": [{kk: s.get(kk) for kk in ("c2_moved", "c3_closer", "c4_relation", "edge_distance_ref_before_m", "edge_distance_ref_after_m", "edge_distance_cand_after_m", "move_distance_m", "target_available_after")} for s in chk],
                    "priority": [M9.priority_status(r_, bc, c) for r_ in priorities], "c6_seat_diagnostics": M9.seat_keep_diagnostics(scene, ev, bc, c, target),
                    "delta_U": {p: round(v["U"] - base_row["per_person"][p]["U"], 9) for p, v in row["per_person"].items()}}
    return {"kind": "artificial（取り出した候補だけの小さな対照）", "candidates": desc, "ranking_by_condition": rows,
            "same_physical_X2_X3": bool(picks["X2 旧集合で「動かすだけ」の時に選ばれた形"] and k1 and picks["X2 旧集合で「動かすだけ」の時に選ばれた形"]["physical_key"] == k1["physical_key"])}


def artificial_controls():
    """機構の動作確認（保存した実抽出の経路・本人役の反応には入れない）。"""
    e = R.env()
    did, k = "r2B", 2
    rr = V7.dialogue(did)["rounds"][f"round{k}"]
    cx = V7.context_at(did, k)
    scene, ev = cx["scene"], cx["ev"]
    base_state = SW.State.from_json(cx["props"][rr["base"]]["state"])
    store, _, _, _ = V7.build_state(did, k, V7.RULES_MOVE_ONLY, "rebuild")
    wish = next(M9.wish_from_move_event(m) for m in store.moves_active(rr["base"]) if m.get("usable"))
    tgt = wish["target_id"]
    out = {"kind": "artificial（機構の動作確認）"}

    def mk(st0, ops, cid):
        st, log = SW.apply_edits(scene, st0, ops)
        f = scene.features(st)
        f.pop("_masks", None)
        return {"cand_id": cid, "order": 0, "ops": ops, "n_edits": len(ops), "state": st.to_json(), "physical_key": CA.physical_key(st), "features": f, "applied": all(l["result"] == "applied" for l in log)}
    # (a) 芝生の形だけが変わって、縁までの距離が縮む（対象は動かない）
    st_mid, _ = SW.apply_edits(scene, base_state, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "mid"}])
    base_mid = mk(st_mid, [], "A_base_mid")
    grow = mk(st_mid, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "large"}], "A_lawn_large")
    w_mid = dict(wish, base_proposal_id="A_base_mid")
    ca = M9.move_checks(scene, ev, base_mid, grow, w_mid)
    out["a_lawn_change_only"] = {"base": "P002 の配置で芝生を mid にしたもの", "candidate": "芝生を large に切り替えるだけ（対象は動かない）", "applied": grow["applied"],
                                 "checks": {kk: ca.get(kk) for kk in ("c2_moved", "c3_closer", "c4_relation", "closer_by_lawn_change_only", "relation_geometry_without_move", "edge_distance_ref_before_m", "edge_distance_cand_after_m", "lawn_changed")},
                                 "expected": "c2・c3・c4 は達成にならず、closer_by_lawn_change_only だけが真", "as_expected": (ca["c2_moved"] is False and ca["c3_closer"] is False and ca["c4_relation"] is False and ca["closer_by_lawn_change_only"] is True)}
    # (b) 同じ物理配置で、対象の ID の行き先が違う 2 候補
    slots = {s_["id"]: s_ for s_ in e["spec"]["slots"]}
    nid = CA._next_ids(base_state, 1)[0]

    def pair(ms, as_):
        a, b = slots[ms], slots[as_]
        return [{"op": "move_object", "id": tgt, "slot": a["id"], "x": a["x"], "z": a["z"], "yaw_deg": a["yaw_deg"]}, {"op": "add_object", "type": "bench", "id": nid, "slot": b["id"], "x": b["x"], "z": b["z"], "yaw_deg": b["yaw_deg"]}]
    A, Bc = mk(base_state, pair("K_T8", "K_T6"), "B_A"), mk(base_state, pair("K_T6", "K_T8"), "B_B")
    out["b_identity_key_pair"] = {"A": "対象を K_T8 へ、新しいベンチを K_T6 へ", "B": "対象を K_T6 へ、新しいベンチを K_T8 へ", "physical_key_equal": A["physical_key"] == Bc["physical_key"],
                                  "identity_key_without_named_equal": M9.identity_key(A["state"]) == M9.identity_key(Bc["state"]), "identity_key_with_named_equal": M9.identity_key(A["state"], [tgt]) == M9.identity_key(Bc["state"], [tgt]),
                                  "identity_key_with_other_id_named_equal": M9.identity_key(A["state"], ["bench#1"]) == M9.identity_key(Bc["state"], ["bench#1"]),
                                  "as_expected": A["physical_key"] == Bc["physical_key"] and M9.identity_key(A["state"], [tgt]) != M9.identity_key(Bc["state"], [tgt]) and M9.identity_key(A["state"], ["bench#1"]) == M9.identity_key(Bc["state"], ["bench#1"])}
    # (c) 同じ物理配置で ID の割り当てが違う基準案: 名指しがある時だけ候補集合のキャッシュの鍵が変わる
    swapped = SW.State.from_json(M9.clone_with_ids({"state": base_state.to_json(), "ops": []}, {"bench#2": "bench#3", "bench#3": "bench#2"})["state"])
    gen = e["settings"]["gen"]
    k_plain = (M9.cand_cache_key9(e["spec"], None, base_state, gen, rr["next"], rr["base"]), M9.cand_cache_key9(e["spec"], None, swapped, gen, rr["next"], rr["base"]))
    k_named = (M9.cand_cache_key9(e["spec"], None, base_state, gen, rr["next"], rr["base"], [tgt]), M9.cand_cache_key9(e["spec"], None, swapped, gen, rr["next"], rr["base"], [tgt]))
    out["c_cache_key"] = {"physical_key_equal": CA.physical_key(base_state) == CA.physical_key(swapped), "key_without_named_equal": k_plain[0] == k_plain[1], "key_with_named_equal": k_named[0] == k_named[1],
                          "as_expected": k_plain[0] == k_plain[1] and k_named[0] != k_named[1],
                          "value_cache_note": "範囲つきの値のキャッシュ（geo.RegionalValues）は物理配置の鍵で引く。ID に依らない値（席数・面積）にだけ使い、対象の位置・利用可否・対象を除く席数は候補自身の編集と状態から計算する（move_checks・seat_keep_diagnostics）"}
    # (c2) 値のキャッシュを通した時の取り違えの例（旧版の診断関数と、ID に依らない計算の比較）
    by_old = M7.diagnostics(scene, ev, mk(base_state, [], "C_base"), A, tgt, toward=None, edge_side="西", with_passage=False)
    by_old_B = M7.diagnostics(scene, ev, mk(base_state, [], "C_base2"), Bc, tgt, toward=None, edge_side="西", with_passage=False)
    safe_A, safe_B = M9.seat_keep_diagnostics(scene, ev, mk(base_state, [], "C_base3"), A, tgt), M9.seat_keep_diagnostics(scene, ev, mk(base_state, [], "C_base4"), Bc, tgt)
    out["c2_value_cache_id_mix"] = {"note": "A と B は物理配置が同じなので、物理配置の鍵のキャッシュは先に見た方の状態（物体の ID の割り当て）を返す。対象を除く南の席は ID に依るので、候補自身の状態から数える",
                                    "south_other_benches_via_physical_cache": {"A": by_old["south_seats_other_benches"], "B": by_old_B["south_seats_other_benches"]},
                                    "south_other_benches_id_safe": {"A": safe_A["south_seats_other_benches"], "B": safe_B["south_seats_other_benches"]}}
    # (c3) 追加（1 回目の出力を確認した後に足した動作確認。c2 の対は 2 か所とも南の範囲にあり、差が出ない例だったため。条件・閾値は変えていない）:
    #      南の範囲に対して非対称な対（対象を北西の K_T2 へ・新しいベンチを南の VB_siteS_120 へ／その逆）。物理配置は同じで、対象を除く南の席は 9 と 6 で違うはず
    A2, B2 = mk(base_state, pair("K_T2", "VB_siteS_120"), "D_A"), mk(base_state, pair("VB_siteS_120", "K_T2"), "D_B")
    via = {nm: M7.diagnostics(scene, ev, mk(base_state, [], f"D_base_{nm}"), c, tgt, toward=None, edge_side="西", with_passage=False)["south_seats_other_benches"] for nm, c in (("A", A2), ("B", B2))}
    safe = {nm: M9.seat_keep_diagnostics(scene, ev, mk(base_state, [], f"D_base_s{nm}"), c, tgt)["south_seats_other_benches"] for nm, c in (("A", A2), ("B", B2))}
    out["c3_value_cache_id_mix_asymmetric"] = {"added": "1 回目の出力の確認後に追加（c2 の対が南の範囲に対称で、取り違えが数値に出なかったため）。条件書の人工対照 4 件には含まれない追加の動作確認",
                                               "A": "対象を K_T2（北西）へ、新しいベンチを VB_siteS_120（南）へ", "B": "対象を VB_siteS_120（南）へ、新しいベンチを K_T2（北西）へ",
                                               "physical_key_equal": A2["physical_key"] == B2["physical_key"], "south_other_benches_via_physical_cache": via, "south_other_benches_id_safe": safe,
                                               "expected_id_safe": {"A": 9, "B": 6}, "id_safe_as_expected": safe["A"]["cand"] == 9 and safe["B"]["cand"] == 6,
                                               "physical_cache_mixes_ids": via["A"]["cand"] == via["B"]["cand"] and safe["A"]["cand"] != safe["B"]["cand"]}
    # (d) 同じ人物に増設の操作目標と移動の依頼の両方がある合成の例（R3）: both_goals_only が適用される
    cands = V7.get_set(did, k)
    bc = next(c for c in cands if c["n_edits"] == 0)
    og = store.op_goals_active(rr["base"])
    art_goal = {"kind": "op_goal", "ev_id": "ART:add", "person": wish["person"], "utterance_id": "ART", "base_proposal_id": rr["base"], "goal_type": "direction", "direction": "+", "usable": True,
                "target": {"item": "seats", "scope": None}, "valid": {"scope": "this_turn", "from_proposal": rr["base"]}, "acquired_by": "R3（人工。保存した実抽出の経路には入れない）"}
    pms = {p: store.person_model(p, "B", rr["base"]) for p in PERSONS}
    tie = {"tie_rule": e["settings"]["tie_rule"]}
    wishes = [wish]
    rows = {}
    by = {c["cand_id"]: c for c in cands}
    for nm, goals in (("移動の依頼だけ", og), ("移動の依頼＋人工の増設の操作目標", list(og) + [art_goal])):
        r7 = S7.score7(ev, cands, pms, goals, bc, tie, levels=(), moves=(), use_levels=False, use_moves=False)
        for cid, opt in (("K1", {"moved": True}), ("K1Pb", {"moved": True, "priority": "both_goals_only"}), ("K3", {"moved": True, "dest": "relation"}), ("K3Pb", {"moved": True, "dest": "relation", "priority": "both_goals_only"})):
            r9 = M9.rerank9(r7, cands, bc, scene, ev, wishes, (), opt, {})
            top = r9["rows"][0]
            rows[f"{nm}:{cid}"] = {"chosen": top["cand_id"], "ops_text": ops_text(by[top["cand_id"]]), "class": M9.edit_class(by[top["cand_id"]]), "seats": by[top["cand_id"]]["features"]["seats"], "unmet9": top["unmet9"], "op_unmet": top["op_unmet"],
                                   "discount": top["move9"]["discount"], "both_goals_persons": r9["both_goals_persons"], "n_ties": r9["n_ties"]}
    out["d_both_goals_synthetic"] = {"acquired_by": "R3（人工の操作目標）", "rows": rows,
                                     "reading": "増設の操作目標がない時は both_goals_only は何もしない。両方がある時は、移動の確認項目を満たす候補で、その人の増設の未達を数えない"}
    return out


def _usable_ids(p):
    """その時点で選択に数える移動の希望（使える依頼）の発話 ID。"""
    return [w["utterance_id"] for w in p["move_wishes"] if w.get("usable") and w.get("target_id")]


def cmd_run(a):
    t0 = time.time()
    pts, ev_only, states = [], [], {}
    for p in POINTS:
        out, extra = point(*p)
        pts.append(out)
        jdump(RUN9 / f"move_{out['timepoint']}.json", out)
        if extra:
            ev_only.append(extra["ev_only"])
            states[out["timepoint"]] = extra["states"]
        print(out["timepoint"], json.dumps({"reproduction": out["reproduction"], "sets": {k_: v.get("n") for k_, v in (out.get("candidate_sets") or {}).items() if isinstance(v, dict) and "n" in v}, "sec": out.get("sec")}, ensure_ascii=False), flush=True)
    art = artificial_controls()
    pt = priority_table()
    # T1 の全 ID の別条件（v7 の保存値との照合）
    e = R.env()
    rr = V7.dialogue("r2B")["rounds"]["round2"]
    cx = V7.context_at("r2B", 2)
    base_state = SW.State.from_json(cx["props"][rr["base"]]["state"])
    gen = e["settings"]["gen"]
    allid, _ = V7.generate_id_aware(cx["scene"], base_state, f"{rr['next']}i_", gen.get("max_edits"), gen.get("budget"), rr["base"])
    store, _, _, _ = V7.build_state("r2B", 2, V7.RULES_MOVE_ONLY, "rebuild")
    pms = {p: store.person_model(p, "B", rr["base"]) for p in PERSONS}
    bc = next(c for c in allid if c["n_edits"] == 0)
    wishes = [M9.wish_from_move_event(m) for m in store.moves_active(rr["base"])]
    r7 = S7.score7(cx["ev"], allid, pms, store.op_goals_active(rr["base"]), bc, {"tie_rule": e["settings"]["tie_rule"]}, levels=(), moves=(), use_levels=False, use_moves=False)
    r9 = M9.rerank9(r7, allid, bc, cx["scene"], cx["ev"], wishes, (), {"moved": True}, {})
    v7s = load(V7.RUN7 / "move" / "move_summary.json")["id_aware_condition_T1"]
    by = {c["cand_id"]: c for c in allid}
    chk = {"n_all_id": len(allid), "n_all_id_v7": v7s["n_id_aware"], "moving_target": sum(1 for c in allid if M7.moved_to(c, "bench#3")), "moving_target_v7": v7s["candidates_moving_target"]["id_aware"],
           "K1_choice_physical_key": by[r9["chosen"]]["physical_key"], "K1_choice_physical_key_v7": v7s["selection_with_move_goal_only"]["id_aware_set"]["physical_key"], "K1_ops_text": ops_text(by[r9["chosen"]]),
           "K1_n_ties": r9["n_ties"], "K1_n_ties_v7": v7s["selection_with_move_goal_only"]["id_aware_set"]["n_ties"]}
    chk["all_match_v7"] = chk["n_all_id"] == chk["n_all_id_v7"] and chk["moving_target"] == chk["moving_target_v7"] and chk["K1_choice_physical_key"] == chk["K1_choice_physical_key_v7"] and chk["K1_n_ties"] == chk["K1_n_ties_v7"]
    named_T1 = pts[0]["conditions"]["named_id"]["K1"]["chosen"]
    # 1 回目の出力ではこの欄が、全ての評価値の辞書と 5 項目の抜粋を比べていて常に false になっていた（比較の書き方の誤り）。物理配置の鍵と編集の内容で比べる
    chk["named_id_K1_same_physical_layout_as_all_id_K1"] = by[r9["chosen"]]["physical_key"] == named_T1["physical_key"] and ops_text(by[r9["chosen"]]) == named_T1["ops_text"]
    summ = {"version": "pw-v9-move-v1", "run_id": RUN_ID, "prereg_sha256": prereg_sha(), "api_calls": 0, "move9_version": M9.MOVE9_VERSION,
            "researcher_settings": {"edge_theta_m": M9.EDGE_THETA_M, "edge_theta_sensitivity_m": list(M9.EDGE_THETA_SENS), "closer_eps_m": M9.CLOSER_EPS_M, "edge_tie_m": M9.EDGE_TIE_M, "target_margin_m": M7.MARGIN_M, "target_near_max_m": M7.NEAR_MAX_M},
            "all_K0_reproduced": all(p["reproduction"]["K0_choice_matches_saved"] and p["reproduction"]["set_hash_matches_saved"] for p in pts),
            "T1_all_id_check_vs_v7": chk, "artificial_controls": art, "op_priority_acquisition_r2B": pt,
            "points": [{"timepoint": p["timepoint"], "base": p["base"], "target": p["target_object_id"], "requester": p.get("requester"), "sets": {k_: v.get("n") for k_, v in p["candidate_sets"].items() if isinstance(v, dict) and "n" in v},
                        "moving_target": p["candidate_sets"]["moving_target"], "check_counts": p["check_counts"], "edge_slots": {u: {"n_geometry_ok_by_theta": v["n_geometry_ok_by_theta"], "slots": [(x["slot"], x["d_side_m"], x["inside_lawn"], x["geometry_ok_by_theta"][str(M9.EDGE_THETA_M)]) for x in v["slots"]]} for u, v in p["edge_slots"].items()}, "priorities": [{"utterance_id": r_["utterance_id"], "priority": r_["priority"], "matched": r_["matched"]} for r_ in p["op_priorities"]],
                        "choices": {nm: {cid: {"cand_id": v["chosen"]["cand_id"], "class": v["chosen"]["class"], "ops_text": v["chosen"]["ops_text"], "seats": v["chosen"]["features"]["seats"], "total": v["chosen"]["total"], "unmet9": v["chosen"]["unmet9"],
                                               "U": {q: v["chosen"]["persons"][q]["U"] for q in PERSONS}, "n_ties": v["n_ties"], "decided_by": v["decided_by"],
                                               "target_checks": [{kk: s.get(kk) for kk in ("utterance_id", "c2_moved", "c3_closer", "c4_relation", "edge_distance_ref_before_m", "edge_distance_ref_after_m", "to_xz")}
                                                                 for s in v["chosen"].get("checks", []) if s.get("utterance_id") in _usable_ids(p)],
                                               "held_wish_checks（保留中の条件つきの希望。選択には数えない）": [{kk: s.get(kk) for kk in ("utterance_id", "relation", "c2_moved", "c4_relation", "relation_detail")}
                                                                                         for s in v["chosen"].get("checks", []) if s.get("utterance_id") not in _usable_ids(p)],
                                               "c6_others": {q: {"delta_U": x["delta_U"], "change": x["change"], "role": x["role"]} for q, x in v["chosen"]["c6_others"].items()},
                                               "c6_seat_diagnostics": v["chosen"].get("c6_seat_diagnostics")}
                                         for cid, v in p["conditions"][nm].items()} for nm in p["conditions"]},
                        "counting_comparison": p["counting_comparison"],
                        "mini_control": p["mini_control"]["ranking_by_condition"]} for p in pts if p.get("conditions")],
            "wall_sec": round(time.time() - t0, 1),
            "note": "各時点は、実際に提示した基準案からの 1 巡の比較。別の案が選ばれた後の本人役の反応は観測していない。候補ごとの全行はここに置かず、条件ごとの並びの要約値（rows_sha256）だけを残す"}
    jdump(RUN9 / "move_summary.json", summ)
    jdump(RUN9 / "evaluator_only" / "move_private_conditions.json", {"version": "pw-v9-move-evaluator-only-v1", "note": "評価側だけの照合。支援側の処理には使っていない", "rows": ev_only})
    work = Path(os.environ["PW_V7_SCRATCH"]) / "v9_move"
    work.mkdir(parents=True, exist_ok=True)
    (work / "states_for_figures.json").write_text(json.dumps(states, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"all_K0_reproduced": summ["all_K0_reproduced"], "T1_all_id_check_vs_v7": chk, "wall_sec": summ["wall_sec"]}, ensure_ascii=False))
    cmd_passage(a)


# ------------------------------------------------------------------------------------ 通り道の診断（達成判定にしない）
PASSAGE_WIDTHS = (1.0, 1.5, 2.0)


def cmd_passage(a):
    """条件書 six_checks.unsupported の診断: 各条件の選択案で、芝生の周りの通れる面（v7 の loop_clear。幅 1.0・1.5・2.0 m、帯 4.0 m）が基準案より減らないか。
    通り道・周回の希望の達成判定ではない（鍵にも入れない）。run が作業用に残した選択案の配置（公開の配置）だけから計算する。"""
    states = json.loads((Path(os.environ["PW_V7_SCRATCH"]) / "v9_move" / "states_for_figures.json").read_text(encoding="utf-8"))
    out = {"version": "pw-v9-move-passage-diagnostic-v1", "run_id": RUN_ID, "api_calls": 0, "kind": "診断（達成判定にしない。通り道・周回の希望は未対応のまま）",
           "method": "move7.loop_clear（芝生の外側 4.0 m の帯で、幅 w の正方形が通れる空きが一周つながるか）。幅と帯は v7 の診断と同じ研究者の設定", "widths_m": list(PASSAGE_WIDTHS), "points": {}}
    for tp, did, k, _ in POINTS:
        if tp not in states:
            continue
        scene = V7.context_at(did, k)["scene"]

        def diag(st_json):
            st = SW.State.from_json(st_json)
            return {str(w): (lambda r: None if r is None else {"clear": bool(r["clear"]), "n_walk_cells": int(r["n_walk_cells_in_band"])})(M7.loop_clear(scene, st, w)) for w in PASSAGE_WIDTHS}
        base = diag(states[tp]["base"])
        rows = {}
        for key, st_json in states[tp]["choices"].items():
            d = diag(st_json)
            rows[key] = {"by_width": d, "loop_clear_kept": {w: (None if d[w] is None or base[w] is None else (d[w]["clear"] or not base[w]["clear"])) for w in d},
                         "walk_cells_delta": {w: (None if d[w] is None or base[w] is None else d[w]["n_walk_cells"] - base[w]["n_walk_cells"]) for w in d}}
        out["points"][tp] = {"base": base, "chosen_by_condition": rows}
    jdump(RUN9 / "move_passage_diagnostic.json", out)
    print("passage", json.dumps({tp: {"base_clear": {w: (v["base"][w] or {}).get("clear") for w in v["base"]}, "n_not_kept": sum(1 for r in v["chosen_by_condition"].values() if any(x is False for x in r["loop_clear_kept"].values()))} for tp, v in out["points"].items()}, ensure_ascii=False))


# ------------------------------------------------------------------------------------ 図（同じ視点・縮尺）
def cmd_figures(a):
    import spatial_step2_pw_report as RP
    import spatial_step2_pw_v7_report as V7R
    plt = RP._plt()
    C = RP.C
    FIG.mkdir(parents=True, exist_ok=True)
    e = R.env()
    states = json.loads((Path(os.environ["PW_V7_SCRATCH"]) / "v9_move" / "states_for_figures.json").read_text(encoding="utf-8"))
    theta = M9.EDGE_THETA_M
    for tp in ("T1", "T2"):
        d = load(RUN9 / f"move_{tp}.json")
        tgt = d["target_object_id"]
        base = states[tp]["base"]
        b0 = next(o for o in base["objects"] if o["id"] == tgt)
        lawn = next(r_ for r_ in base["regions"] if r_["use"] == "lawn")["shape"]
        panels = [("基準案 " + d["base"] + "（提示済み）", base, None), ("実行時の選択（移動を数えない）", states[tp]["choices"]["old:K0"], d["conditions"]["old"]["K0"]),
                  ("対象を動かす（c2）だけ・旧版の重複除去", states[tp]["choices"]["old:K1"], d["conditions"]["old"]["K1"]),
                  ("対象を動かす（c2）だけ・名指しの ID を鍵に足す", states[tp]["choices"]["named_id:K1"], d["conditions"]["named_id"]["K1"]),
                  ("動かし、移動先の関係を満たす（c2＋c4）", states[tp]["choices"]["named_id:K3"], d["conditions"]["named_id"]["K3"]),
                  ("c2＋c4＋操作間の優先（候補の編集から判定）", states[tp]["choices"]["named_id:K3P"], d["conditions"]["named_id"]["K3P"])]
        fig, axs = plt.subplots(2, 3, figsize=(18.5, 13.2))
        for ax, (title, st, cond) in zip(axs.ravel(), panels):
            sub = ""
            if cond is not None:
                ch = cond["chosen"]
                ck = next((s for s in ch.get("checks", []) if s.get("utterance_id") in _usable_ids(d)), {})
                dd = ck.get("edge_distance_ref_after_m")
                sub = f"\n{ch['ops_text']}\n座席 {ch['features']['seats']}・G3 {ch['persons']['G3']['U']:.3f}・G4 {ch['persons']['G4']['U']:.3f}・縁まで {ck.get('edge_distance_ref_before_m')}→{dd if dd is not None else '—'} m"
            V7R._draw(ax, e["scene"], st, title + sub)
            x0, x1, z0, z1 = lawn["x0"], lawn["x1"], lawn["z0"], lawn["z1"]
            ax.plot([x0, x0], [z0, z1], color=C["magenta"], lw=2.6, zorder=15, solid_capstyle="butt")
            ax.fill_betweenx([z0, z1], x0 - theta, x0, color=C["magenta"], alpha=0.13, zorder=3, linewidth=0)
            ax.plot(b0["x"], b0["z"], "o", ms=15, mfc="none", mec=C["magenta"], mew=1.6, zorder=20, ls="")
            cur = next((o for o in st["objects"] if o["id"] == tgt), None)
            if cur and (abs(cur["x"] - b0["x"]) > 1e-6 or abs(cur["z"] - b0["z"]) > 1e-6):
                ax.annotate("", (cur["x"], cur["z"]), (b0["x"], b0["z"]), arrowprops=dict(arrowstyle="->", color=C["orange"], lw=2.2), zorder=22)
                ax.plot(cur["x"], cur["z"], "o", ms=15, mfc="none", mec=C["orange"], mew=2.0, zorder=21)
        fig.suptitle(f"r2B の {tp}（{d['label']}）: 個別のベンチの移動の確認項目を一つずつ足した時の選択。同じ視点・縮尺。桃色の線＝参照案の芝生の西の縁、帯＝縁から {theta} m（研究者の設定）。"
                     "桃色の丸＝対象（南西の階段そばのベンチ）の元の位置、橙の矢印＝対象の移動。\n保存した反応は、これらの案への反応ではない（未観測）。通り道・周回の条件は評価していない", fontsize=10, x=0.01, ha="left")
        fig.tight_layout(rect=(0, 0, 1, 0.95))
        fig.savefig(FIG / f"v9_move_{tp}.png", dpi=110)
        plt.close(fig)
    print(sorted(p.name for p in FIG.glob("v9_move_*.png")))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    sub.add_parser("figures")
    sub.add_parser("passage")
    a = ap.parse_args()
    {"run": cmd_run, "figures": cmd_figures, "passage": cmd_passage}[a.cmd](a)


if __name__ == "__main__":
    main()
