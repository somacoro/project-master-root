"""公開入力だけを受け取る支援処理（pw-pipeline-public-v1、開発版）。

run_support(inp) の引数は boundary.build_support_input() で作った入力実体だけ（私的設定・評価側の値を受け取る引数がない）。
経路: 公開発話 → 抽出（extract3）→ 人物別の記録（records3）→ 公開環境と現在配置からの候補生成（candgen3）→ 採点・選択（select3）
      → 選んだ編集を環境に適用 → 編集後の配置で再測定 → 次の巡へ。
settings_public（公開の設定）:
  persons / norm（固定の尺度。無ければ環境データの規則で計算）/ store（記録の設定）/ gen（max_edits・budget）/ modes / apply_mode /
  tie_rule / constructive（数量つきの操作目標がある時に、複数台の構成的な候補を足す開発条件）/ lawn_partial（芝生の部分形の候補を足す）/
  manual_events（発話IDごとの手入力イベント。抽出器の代わりに使う機構確認用。公開発話の解釈で、私的情報ではない）
"""
import copy
import time

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from . import PIPELINE3_VERSION
from . import boundary as B
from . import candgen3 as CG
from . import select3 as S3
from .env import EnvScene
from .extract3 import Extractor3
from .records3 import RecordStore3

ITEMS4 = SW.FEATURES


def _feat(f):
    return {k: f[k] for k in ITEMS4 + ("bench_count",)}


def _ev_brief(e):
    t = e.get("target") or {}
    return {"kind": e["kind"], "item": t.get("item"), "items": t.get("items"), "scope": t.get("scope"), "relation": t.get("relation"),
            "direction": e.get("direction"), "goal_type": e.get("goal_type"), "quantity": e.get("quantity"), "target_value": e.get("target_value"),
            "reference_proposal_id": e.get("reference_proposal_id"), "comparison": e.get("comparison"), "reaction": e.get("reaction"),
            "base_value": e.get("base_value"), "usable": e.get("usable"), "valid": e.get("valid"), "rule": e.get("rule"),
            "evaluability": e.get("evaluability"), "needs_clarification": e.get("needs_clarification"), "group": t.get("group")}


def regional(ev, cand):
    out = {}
    for lab, sc in ev.rv.scopes.items():
        if sc.get("unresolved") or lab in ("外周", "中央通路"):
            continue
        g = {"kind": "geographic", "label": lab}
        out[lab] = {"seats": ev.value(cand, "seats", g), "rest_seats": ev.value(cand, "rest_seats", g), "bench_count": ev.value(cand, "bench_count", g)}
        if lab == "中央":
            out[lab]["event_M1"] = ev.value(cand, "event_area", g)
    return out


def achievements(store, ev, cand, base, persons, base_id):
    out = {}
    for q in persons:
        m = store.person_model(q, "B", base_id)
        rows = []
        for k, subs in m["subs"].items():
            for sb in subs:
                v, vb = ev.value(cand, k, sb["scope"]), ev.value(base, k, sb["scope"])
                sf = m["suff"].get((k, sb["scope_key"]))
                rows.append({"wish_id": sb["wish_id"], "item": k, "scope_key": sb["scope_key"], "value": v, "base_value": vb,
                             "s": None if v is None else round(ev.s_of(v, k), 6),
                             "change": None if v is None or vb is None else ("improve" if v > vb + 1e-9 else "worsen" if v < vb - 1e-9 else "maintain"),
                             "sufficiency_base": sf, "below_sufficiency_base": None if sf is None or v is None else v < sf - 1e-9})
        out[q] = {"wishes": rows, "held": m["held"]}
    return out


def wish_table(store, persons, base_id):
    """有効で評価できる希望の一覧（人物・項目・範囲）。"""
    out = []
    for q in persons:
        m = store.person_model(q, "B", base_id)
        for k, subs in m["subs"].items():
            for sb in subs:
                out.append({"person": q, "item": k, "scope": sb["scope"], "scope_key": sb["scope_key"], "wish_id": sb["wish_id"]})
    return out


def focus_tally(ev, cands, base_c, wishes, results):
    """希望ごとに: その希望の値が基準案より増える候補（改善）のうち、他の全ての有効な希望（全人物）の値が基準案以上の候補（同時成立）を数え、
    選択の後に、実際に選ばれた案がそこに入るかを照合する。従来の指標と同じく必須制約ではない。"""
    vals = {c["cand_id"]: [ev.value(c, w["item"], w["scope"]) for w in wishes] for c in cands}
    b = [ev.value(base_c, w["item"], w["scope"]) for w in wishes]
    out = []
    for i, w in enumerate(wishes):
        imp = [cid for cid, v in vals.items() if v[i] is not None and v[i] > b[i] + 1e-9]
        sim = [cid for cid in imp if all(vals[cid][j] is not None and vals[cid][j] >= b[j] - 1e-9 for j in range(len(wishes)) if j != i)]
        own = [cid for cid in imp if all(vals[cid][j] >= b[j] - 1e-9 for j in range(len(wishes)) if j != i and wishes[j]["person"] == w["person"])]
        st = {}
        for mode, r in results.items():
            ch = r["chosen"]
            st[mode] = {"chosen": ch, "chosen_improves_focus": ch in imp, "chosen_is_simultaneous": ch in sim,
                        "status": "no_candidate_improves_focus" if not imp else "no_simultaneous_candidate" if not sim else
                                  "simultaneous_chosen" if ch in sim else "simultaneous_exists_not_chosen",
                        "simultaneous_in_ties": len(set(sim) & set(r["ties"])),
                        "best_simultaneous_rank": min((r["rank"][c] for c in sim), default=None)}
        out.append({"focus": {"person": w["person"], "item": w["item"], "scope_key": w["scope_key"]}, "base_value": b[i],
                    "n_improve_focus": len(imp), "n_and_own_other_wishes_maintained": len(own), "n_simultaneous_all_wishes_maintained": len(sim),
                    "by_mode": st})
    return out


def weight_sweep(store, ev, cands, og, base_c, persons, base_id, spec, sel_settings):
    """指定した人物の二つの項目の重みの比を掃引し、本人単独と共有の第一候補が変わるかを分類する（人工的な掃引。本人の推定値ではない）。"""
    q, (a, b_) = spec["person"], spec["items"]
    pms0 = {p: store.person_model(p, "B", base_id) for p in persons}
    if a not in pms0[q]["weights"] or b_ not in pms0[q]["weights"]:
        return {"skipped": f"{q} の評価できる項目に {a}・{b_} がそろっていない"}
    mass = pms0[q]["weights"][a] + pms0[q]["weights"][b_]
    rows = []
    for t in spec.get("grid") or [round(0.05 * i, 2) for i in range(1, 20)]:
        pms = {p: dict(m) for p, m in pms0.items()}
        w = dict(pms0[q]["weights"])
        w[a], w[b_] = mass * t, mass * (1 - t)
        pms[q] = dict(pms0[q], weights=w)
        sh = S3.score3(ev, cands, pms, og, base_c, sel_settings)
        al = S3.score3(ev, cands, {q: pms[q]}, [g for g in og if g["person"] == q], base_c, sel_settings)
        rows.append({"share_of_" + a: t, "shared": sh["chosen"], "alone": al["chosen"], "shared_n_ties": sh["n_ties"], "alone_n_ties": al["n_ties"]})
    al_set, sh_set = sorted({r["alone"] for r in rows}), sorted({r["shared"] for r in rows})
    cat = "a_invariant" if len(al_set) == 1 and len(sh_set) == 1 else "c_shared_changes" if len(sh_set) > 1 else "d_alone_only"
    return {"person": q, "items": [a, b_], "pair_mass": round(mass, 10), "rows": rows, "alone_choices": al_set, "shared_choices": sh_set, "category": cat,
            "categories": {"a_invariant": "どの比でも本人単独・共有とも同じ案", "c_shared_changes": "共有案も比で変わる", "d_alone_only": "本人単独は変わるが共有案は変わらない"},
            "first_switch_shared": next(({"from": rows[i - 1]["share_of_" + a], "to": rows[i]["share_of_" + a], "cand": rows[i]["shared"]}
                                         for i in range(1, len(rows)) if rows[i]["shared"] != rows[i - 1]["shared"]), None)}


def run_support(inp):
    """支援処理。引数は公開の入力実体だけ。"""
    B.validate_support_input(inp)
    t0 = time.time()
    cfg = inp["settings_public"]
    spec = inp["scene_public"]
    scene = EnvScene(spec)
    partial_info = None
    if cfg.get("lawn_partial"):
        spec2, partial_info = CG.partial_lawn_variants(spec, **cfg["lawn_partial"])
        scene = EnvScene(spec2)
    norm = cfg.get("norm") or scene.normalization()
    ev = S3.Evaluator3(scene, norm)
    persons = cfg.get("persons") or sorted({u["person"] for u in inp["utterances"]})
    store = RecordStore3(persons, cfg.get("store"))
    modes = cfg.get("modes") or ["A", "B", "E"]
    apply_mode = cfg.get("apply_mode", "B")
    sel_settings = {"tie_rule": cfg.get("tie_rule", S3.SETTINGS["tie_rule"])}
    gen = cfg.get("gen") or {}
    manual = cfg.get("manual_events") or {}
    state = scene.initial_state()
    f0 = scene.features(state)
    f0.pop("_masks", None)
    props = {"P000": {"cand_id": "P000", "state": state.to_json(), "features": f0, "physical_key": CA.physical_key(state)}}
    prev = {"P000": None}
    X = Extractor3(scene, ev.rv.scopes, value_fn=lambda pid, item, sc: ev.value(props[pid], item, sc) if pid in props else None,
                   prev_of=lambda pid: prev.get(pid))
    rounds, order = {}, []
    for u in inp["utterances"]:
        r = u.get("round") or "round0"
        if r not in rounds:
            rounds[r] = []
            order.append(r)
        rounds[r].append(u)
    rec = {"version": PIPELINE3_VERSION, "input_fingerprint": B.fingerprint(inp), "persons": persons, "norm": norm, "norm_source": "settings_public.norm" if cfg.get("norm") else "scene.normalization()",
           "lawn_partial": partial_info, "geo_scopes": {k: {kk: vv for kk, vv in v.items()} for k, v in ev.rv.scopes.items()},
           "initial": {"proposal_id": "P000", "features": _feat(f0), "physical_key": props["P000"]["physical_key"]}, "rounds": []}
    base_id = "P000"
    given = {g["proposal_id"]: g for g in inp.get("proposals") or []}      # 既に提示された公開の案（この巡は候補を作らず、その案を採用する）
    for i, rname in enumerate(order):
        next_id = f"P{i + 1:03d}"
        n_log = len(store.change_log)
        if next_id in given:
            ulog = []
            for u in rounds[rname]:
                b = u.get("base_proposal_id") or base_id
                evs = X.extract(u["text"], u["person"], u["utterance_id"], b)
                cls = [store.apply(dict(e, person=u["person"]))["class"] for e in evs]
                ulog.append({"person": u["person"], "utterance_id": u["utterance_id"], "text": u["text"], "base_proposal_id": b, "source": "rules", "classes": cls,
                             "events": [_ev_brief(e) for e in evs]})
            gst = SW.State.from_json(given[next_id]["state"])
            gf = scene.features(gst)
            gf.pop("_masks", None)
            props[next_id] = {"cand_id": next_id, "state": gst.to_json(), "features": gf, "physical_key": CA.physical_key(gst)}
            prev[next_id] = base_id
            rec["rounds"].append({"round": rname, "base": base_id, "next": next_id, "adopted_given_proposal": True, "utterances": ulog,
                                  "record_changes": store.change_log[n_log:], "features_after": _feat(gf), "state_after": gst.to_json(),
                                  "physical_key_after": props[next_id]["physical_key"], "regional_after": regional(ev, props[next_id])})
            base_id = next_id
            continue
        ulog = []
        for u in rounds[rname]:
            b = u.get("base_proposal_id") or base_id
            if u["utterance_id"] in manual:
                evs = [dict(copy.deepcopy(e), person=u["person"], utterance_id=u["utterance_id"], base_proposal_id=b, span=e.get("span") or u["text"],
                            rule="MANUAL", extractor="manual_events") for e in manual[u["utterance_id"]]]
                for e in evs:
                    e.setdefault("valid", {"scope": "manual", "from_proposal": b})
                    if e["kind"] == "sufficiency" and e.get("base_value") is None:
                        e["base_value"] = ev.value(props[b], e["target"]["item"], e["target"].get("scope"))
            else:
                evs = X.extract(u["text"], u["person"], u["utterance_id"], b)
            cls = [store.apply(dict(e, person=u["person"]))["class"] for e in evs]
            ulog.append({"person": u["person"], "utterance_id": u["utterance_id"], "text": u["text"], "base_proposal_id": b,
                         "source": "manual_events" if u["utterance_id"] in manual else "rules", "classes": cls, "events": [_ev_brief(e) for e in evs]})
        base_c = props[base_id]
        base_state = SW.State.from_json(base_c["state"])
        if partial_info:
            base_state = CG.add_variant_to_state(base_state, scene.spec, cfg["lawn_partial"].get("name", "large_slotsafe"))
        cands, meta = CG.generate(scene, base_state, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id)
        og = store.op_goals_active(base_id)
        cons_meta = None
        if cfg.get("constructive"):
            for g in og:
                q = g.get("quantity") or {}
                if g.get("goal_type") == "quantity" and g.get("usable") and q.get("item") == "bench_count" and q.get("mode") in ("delta", "per_scope_each"):
                    k = q["value"] * (len(q["per_scope"]) if q["mode"] == "per_scope_each" else 1)
                    extra, cons_meta = CG.constructive_add(scene, base_state, k, q.get("per_scope") if q["mode"] == "per_scope_each" else None,
                                                           prefix=f"{next_id}_M_", max_count_override=cfg["constructive"].get("bench_max_count"))
                    keys = {c["physical_key"] for c in cands}
                    for c in extra:
                        if c["physical_key"] not in keys and not c["features"].get("geometry_violations"):
                            c["order"] = len(cands)
                            cands.append(c)
                            keys.add(c["physical_key"])
                    break
        base_cand = next((c for c in cands if c["n_edits"] == 0), base_c)
        sel = {}
        results = {}
        for mode in modes:
            pms = {p: store.person_model(p, mode, base_id) for p in persons}
            r = S3.score3(ev, cands, pms, og, base_cand, sel_settings)
            results[mode] = r
            alone = {}
            for p in persons:
                if pms[p]["weights"]:
                    ra = S3.score3(ev, cands, {p: pms[p]}, [g for g in og if g["person"] == p], base_cand, sel_settings)
                    alone[p] = {"chosen": ra["chosen"], "n_ties": ra["n_ties"], "rank_of_shared_choice": ra["rank"].get(r["chosen"]),
                                "shared_rank_of_alone_choice": r["rank"].get(ra["chosen"])}
            sel[mode] = {"chosen": r["chosen"], "chosen_legacy_order": r.get("chosen_legacy"), "tie_rule_changed_choice": r.get("tie_rule_changed_choice"),
                         "n_ties": r.get("n_ties"), "ties": r["ties"][:12], "decided_by": S3.decided_by(r), "top": [S3.brief(x) for x in r["rows"][:5]],
                         "weights": {p: m["weights"] for p, m in pms.items()}, "held": {p: m["held"] for p, m in pms.items()},
                         "suff": {p: {f"{k[0]}|{k[1]}": v for k, v in m["suff"].items()} for p, m in pms.items()},
                         "comparisons_set_aside": {p: m["comparisons_set_aside"] for p, m in pms.items()},
                         "op_goals_at_choice": r["by_id"][r["chosen"]]["op_goals"] if r["chosen"] else None, "alone": alone}
        by = {c["cand_id"]: c for c in cands}
        wishes = wish_table(store, persons, base_id)
        tally = focus_tally(ev, cands, base_cand, wishes, results) if cfg.get("focus_tally", True) else None
        sweep = None
        if cfg.get("sweep") and any(c["status"] == "active" for c in store.p[cfg["sweep"]["person"]].comparisons):
            sweep = weight_sweep(store, ev, cands, og, base_cand, persons, base_id, cfg["sweep"], sel_settings)
        ch = by[results[apply_mode]["chosen"]]
        perm = CG.multi_permission(scene, ch["n_edits"]) if ch.get("semantic_ops") else None
        if perm and cfg.get("constructive", {}).get("bench_max_count"):
            perm["types"]["bench"]["max_count"] = cfg["constructive"]["bench_max_count"]
        new_state, alog = SW.apply_edits(scene, base_state, ch["ops"], permission=perm)
        f = scene.features(new_state)
        f.pop("_masks", None)
        applied_c = {"cand_id": next_id, "state": new_state.to_json(), "features": f, "physical_key": CA.physical_key(new_state)}
        tie_ids = results[apply_mode]["ties"]
        rec["rounds"].append({
            "round": rname, "base": base_id, "next": next_id, "utterances": ulog,
            "record_changes": store.change_log[n_log:], "records_after": {p: store.snapshot3(p) for p in persons},
            "op_goals": [_ev_brief(g) | {"person": g["person"], "ev_id": g.get("ev_id")} for g in og], "tolerances_this_turn": store.tolerances_active(base_id),
            "candidates": {"n": len(cands), "meta": meta, "constructive": cons_meta, "set_hash": CA.candidate_set_hash(cands),
                           "by_edit_kinds": _count(["+".join(c["class"]["edit_kinds"]) for c in cands])},
            "selection": sel, "modes_agree": len({sel[m]["chosen"] for m in modes}) == 1, "apply_mode": apply_mode,
            "chosen_by_mode": {m: {"cand_id": sel[m]["chosen"], "ops_text": ops_text(by[sel[m]["chosen"]]["ops"]),
                                   "features": {k: by[sel[m]["chosen"]]["features"][k] for k in ITEMS4}, "class": by[sel[m]["chosen"]]["class"],
                                   "regional": regional(ev, by[sel[m]["chosen"]]),
                                   "U_by_model": {mm: {p: v["U"] for p, v in results[mm]["by_id"][sel[m]["chosen"]]["per_person"].items()} for mm in modes},
                                   "rank_by_model": {mm: results[mm]["rank"][sel[m]["chosen"]] for mm in modes}} for m in modes},
            "U_base_by_model": {mm: {p: v["U"] for p, v in results[mm]["by_id"][base_cand["cand_id"]]["per_person"].items()} for mm in modes} if base_cand["cand_id"] in by else None,
            "wishes_evaluable": wishes, "focus_tally": tally, "weight_sweep": sweep,
            "chosen": {"cand_id": ch["cand_id"], "ops": ch["ops"], "ops_text": ops_text(ch["ops"]), "class": ch["class"], "change": ch["change"],
                       "semantic_ops": ch.get("semantic_ops", ch["n_edits"]), "objects_changed": ch["change"]["objects_changed"]},
            "tie_alternatives": [{"cand_id": t, "ops_text": ops_text(by[t]["ops"]), "class": by[t]["class"], "features": {k: by[t]["features"][k] for k in ITEMS4}}
                                 for t in tie_ids[:8] if t != ch["cand_id"]],
            "apply_log": [{"op": l["op"].get("op"), "result": l["result"], "reason": l.get("reason")} for l in alog],
            "applied_all": all(l["result"] == "applied" for l in alog),
            "features_before": _feat(base_c["features"]), "features_after": _feat(f),
            "recomputed_matches_candidate": all(f[k] == ch["features"][k] for k in ITEMS4),
            "regional_before": regional(ev, base_c), "regional_after": regional(ev, applied_c),
            "achievements": achievements(store, ev, applied_c, base_c, persons, base_id),
            "state_after": new_state.to_json(), "physical_key_after": applied_c["physical_key"]})
        props[next_id] = applied_c
        prev[next_id] = base_id
        base_id = next_id
    rec["clipped_above_norm_hi"] = dict(ev.clipped)
    rec["elapsed_sec"] = round(time.time() - t0, 2)
    return rec


def ops_text(ops):
    t = []
    for o in ops:
        if o["op"] == "set_region_variant":
            t.append(f"{o['id']}→{o['variant']}")
        elif o["op"] == "add_object":
            t.append(f"+{o['id']}@{o.get('slot')}")
        elif o["op"] == "remove_object":
            t.append(f"-{o['id']}")
        elif o["op"] == "move_object":
            t.append(f"{o['id']}→{o.get('slot')}")
    return "、".join(t) or "編集なし"


def _count(xs):
    d = {}
    for x in xs:
        d[x] = d.get(x, 0) + 1
    return d


def fingerprint_outputs(rec):
    """支援側の出力の指紋（状態・候補・選択・適用後の配置）。時間は除く。"""
    keep = [{"utterances": r["utterances"], "records": r.get("records_after"), "cands": (r.get("candidates") or {}).get("set_hash"),
             "sel": {m: v["chosen"] for m, v in (r.get("selection") or {}).items()}, "ops": (r.get("chosen") or {}).get("ops"), "state": r["state_after"]} for r in rec["rounds"]]
    return {"input": rec["input_fingerprint"], "state_and_records": B.fingerprint([k["records"] for k in keep]),
            "candidates": B.fingerprint([k["cands"] for k in keep]), "selection": B.fingerprint([k["sel"] for k in keep]),
            "applied_layout": B.fingerprint([k["state"] for k in keep]), "all": B.fingerprint(keep)}
