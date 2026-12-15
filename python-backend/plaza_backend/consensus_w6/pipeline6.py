"""確定イベントを再生する支援処理（pw-pipeline-replay-v3、開発版）。引数は公開の入力実体だけ（consensus_w4.roles.build_support_input4）。

v5（pipeline5.run_support5）との違い:
  1. 記録は RecordStore6（その場の優先の重複を数えない）。反応と終了判定は reactions6（反応を対象の案ごとに分ける）
  2. 候補が 0 件の時・評価できる希望を持つ人物がいない時を、例外にせず記録して止まる／進む
       候補 0 件                … その巡を no_candidates として記録し、有効な次案なしで終了（terminated.reason=no_valid_proposal）
       評価できる希望のない人物 … 集約に入らない（v3 の score3 と同じ）。persons_without_evaluable_wishes に残す。全員がそうなら、変更なしの案が選ばれる
  3. 方式ごとの内訳（人物別の項目の満たされ方・重み・推定効用、集約 F、編集費用 M、操作目標の未達数）を、選ばれた案と基準案について巡ごとに保存する。
     割当方式（apply_mode）以外の方式の案は「未提示」として配置・物理量・配置のハッシュを保存する（本人の受容は未観測）
  4. 既定で on_missing_events="error"（確定していない発話を規則の抽出器で読み直さない）
経路・式・同点規則・候補生成は v5 と同じ。
"""
import time

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w3 import boundary as B
from ..consensus_w3 import candgen3 as CG
from ..consensus_w3 import pipeline3 as P3
from ..consensus_w3 import select3 as S3
from ..consensus_w4 import roles as R
from ..consensus_w4 import select4 as S4
from ..consensus_w4.eventlog import EventLogError
from ..consensus_w5 import select5 as S5
from ..consensus_w5.eventlog5 import EventLog5
from ..consensus_w5.pipeline5 import ITEMS4, build_context
from . import PIPELINE6_VERSION
from . import reactions6 as RX6
from .records6 import RecordStore6


def _person_rows(row, persons):
    return {p: ({"U": row["per_person"][p]["U"], "s": row["per_person"][p]["s"], "w": row["per_person"][p]["w"],
                 "detail": {k: [{kk: d.get(kk) for kk in ("scope_key", "value", "s", "suff_base", "held", "unevaluable") if d.get(kk) is not None} for d in v] for k, v in row["per_person"][p]["detail"].items()}}
                if p in row["per_person"] else None) for p in persons}


def run_support6(inp, cand_cache=None, select=True):
    R.validate_support_input4(inp)
    t0 = time.time()
    cfg, spec = inp["settings_public"], inp["scene_public"]
    cx = build_context(spec, cfg)
    scene, ev, norm, props, prev, X, partial_info, f0 = cx["scene"], cx["ev"], cx["norm"], cx["props"], cx["prev"], cx["X"], cx["partial_info"], cx["f0"]
    persons = cfg.get("persons") or sorted({u["person"] for u in inp["utterances"]})
    store = RecordStore6(persons, cfg.get("store"))
    modes = cfg.get("modes") or ["A", "B", "E"]
    apply_mode = cfg.get("apply_mode", "B")
    gen = cfg.get("gen") or {}
    on_missing = cfg.get("on_missing_events", "error")
    max_proposals = cfg.get("max_proposals")
    sel_settings = {"tie_rule": cfg.get("tie_rule", S5.SETTINGS5["tie_rule"]), "restore_reading": cfg.get("restore_reading", S5.SETTINGS5["restore_reading"])}
    declared = dict(sel_settings, modes=list(modes), apply_mode=apply_mode, unresolved_policy=store.s3["unresolved_policy"], contradiction_policy=store.s3["contradiction_policy"],
                    unknown_persistence_policy=store.s5["unknown_persistence_policy"], situational_dedup=store.s6["situational_dedup"], gen=gen, on_missing_events=on_missing,
                    max_proposals=max_proposals)
    log = EventLog5.from_json(inp.get("confirmed_events"))
    n_confirmed_at_start = len(log.utterances)
    rounds, order = {}, []
    for u in inp["utterances"]:
        r = u.get("round") or "round0"
        if r not in rounds:
            rounds[r] = []
            order.append(r)
        rounds[r].append(u)
    rec = {"version": PIPELINE6_VERSION, "input_fingerprint": B.fingerprint(inp), "persons": persons, "norm": norm, "lawn_partial": partial_info,
           "declared_settings": declared, "initial": {"proposal_id": "P000", "features": P3._feat(f0), "physical_key": props["P000"]["physical_key"]},
           "rounds": [], "effective_settings_ledger": [], "terminated": None}
    given = {g["proposal_id"]: g for g in inp.get("proposals") or []}
    extra_rounds = cfg.get("empty_rounds") or []          # 全員が無回答・技術失敗だった巡（発話がない巡も 1 巡として進める）
    for rn in extra_rounds:
        if rn not in rounds:
            rounds[rn] = []
            order.append(rn)
    order.sort(key=lambda s: int(s[5:]))
    base_id = "P000"
    n_prop = 0
    for i, rname in enumerate(order):
        next_id = f"P{i + 1:03d}"
        n_log = len(store.change_log)
        ulog, by_person, cls_by_event, interp = [], {p: [] for p in persons}, {}, {p: {} for p in persons}
        for u in rounds[rname]:
            b = u.get("base_proposal_id") or base_id
            uu = {"utterance_id": u["utterance_id"], "person": u["person"], "text": u["text"], "base_proposal_id": b}
            if log.has(u["utterance_id"]):
                log.check_utterance(uu)
                rows = log.events_for(u["utterance_id"])
                how = "technical_failure_no_events" if log.status_of(u["utterance_id"])["status"] == "technical_failure" else "replayed_confirmed"
            elif on_missing == "error":
                raise EventLogError(f"{u['utterance_id']}: 確定イベントがない（on_missing_events=error。規則で読み直さない）")
            else:
                rows, _ = log.confirm5(uu, X.extract(u["text"], u["person"], u["utterance_id"], b), "rules", X.version, store.version)
                how = "extracted_by_rules_and_confirmed"
            cls = []
            for r in rows:
                c = store.apply_event(r)["class"]
                cls.append(c)
                cls_by_event[r["event_id"]] = c
            log.note_classes(u["utterance_id"], cls)
            by_person.setdefault(u["person"], []).extend(rows)
            interp.setdefault(u["person"], {})[u["utterance_id"]] = log.status_of(u["utterance_id"])
            ulog.append({"person": u["person"], "utterance_id": u["utterance_id"], "text": u["text"], "base_proposal_id": b, "how": how,
                         "source": log.utterances[u["utterance_id"]]["source"], "interpretation": log.status_of(u["utterance_id"]), "event_ids": [r["event_id"] for r in rows],
                         "classes": cls, "events": [P3._ev_brief(r["event"]) for r in rows]})
        statuses = {p: RX6.person_status6(by_person.get(p, []), cls_by_event, base_id, interp.get(p, {}), bool(interp.get(p))) for p in persons}
        term = RX6.decide6(base_id, statuses)
        head = {"round": rname, "base": base_id, "utterances": ulog, "record_changes": store.change_log[n_log:], "reactions_to_base": term["statuses"],
                "termination_basis": term, "all_explicit_accept_of_base": term["terminate"], "records_after": {p: store.snapshot3(p) for p in persons},
                "effective_this_turn": {p: store.effective(p, base_id) for p in persons}}
        if next_id in given:
            gst = SW.State.from_json(given[next_id]["state"])
            gf = scene.features(gst)
            gf.pop("_masks", None)
            props[next_id] = {"cand_id": next_id, "state": gst.to_json(), "features": gf, "physical_key": CA.physical_key(gst)}
            prev[next_id] = base_id
            rec["rounds"].append(dict(head, next=next_id, adopted_given_proposal=True, features_after=P3._feat(gf), state_after=gst.to_json(),
                                      physical_key_after=props[next_id]["physical_key"]))
            base_id = next_id
            n_prop += 1
            continue
        if term["terminate"]:
            rec["rounds"].append(dict(head, next=None, terminated="all_explicit_accept"))
            rec["terminated"] = {"reason": "all_explicit_accept", "proposal_id": base_id, "round": rname, "n_proposals": n_prop}
            break
        if max_proposals is not None and n_prop >= max_proposals:
            rec["rounds"].append(dict(head, next=None, terminated="max_proposals"))
            rec["terminated"] = {"reason": "max_proposals", "proposal_id": base_id, "round": rname, "n_proposals": n_prop}
            break
        if not select and i == len(order) - 1:
            rec["rounds"].append(dict(head, next=None, selection_skipped=True))
            break
        base_c = props[base_id]
        base_state = SW.State.from_json(base_c["state"])
        if partial_info:
            base_state = CG.add_variant_to_state(base_state, scene.spec, cfg["lawn_partial"].get("name", "large_slotsafe"))
        ckey = B.fingerprint([spec, cfg.get("lawn_partial"), base_c["physical_key"], gen, next_id, base_id])
        if cand_cache is not None and ckey in cand_cache:
            cands, meta = cand_cache[ckey]
        else:
            cands, meta = CG.generate(scene, base_state, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id)
            if cand_cache is not None:
                cand_cache[ckey] = (cands, meta)
        if cfg.get("_test_drop_all_candidates"):           # 無料確認用（候補 0 件の経路）。実行の設定では使わない
            cands = []
        if not cands:
            rec["rounds"].append(dict(head, next=None, terminated="no_valid_proposal", candidates={"n": 0, "meta": meta, "set_hash": None}, no_candidates=True))
            rec["terminated"] = {"reason": "no_valid_proposal", "proposal_id": base_id, "round": rname, "n_proposals": n_prop, "detail": "候補集合が 0 件（有効な次案なし）"}
            break
        og = store.op_goals_active(base_id)
        base_cand = next((c for c in cands if c["n_edits"] == 0), base_c)
        by = {c["cand_id"]: c for c in cands}
        results, sel, applied, state_by_mode = {}, {}, {}, {}
        no_wish = []
        for mode in modes:
            pms = {p: store.person_model(p, mode, base_id) for p in persons}
            no_wish = sorted(p for p in persons if not pms[p]["weights"])
            r = S5.score5(ev, cands, pms, og, base_cand, sel_settings)
            results[mode] = r
            eff = r["effective_settings"]
            rec["effective_settings_ledger"].append({"round": rname, "call": f"shared:{mode}", "effective": eff, "mismatch_with_declared": S4.check_declared(
                {k: v for k, v in declared.items() if k != "situational_dedup"}, eff)})
            c = by[r["chosen"]]
            st_m, alog = SW.apply_edits(scene, base_state, c["ops"])        # 同じ基準配置から、方式ごとに独立に適用する
            f_m = scene.features(st_m)
            f_m.pop("_masks", None)
            applied[mode] = {"cand_id": c["cand_id"], "ops": c["ops"], "ops_text": P3.ops_text(c["ops"]), "applied_all": all(l["result"] == "applied" for l in alog),
                             "features_after": P3._feat(f_m), "recomputed_matches_candidate": all(f_m[k] == c["features"][k] for k in ITEMS4),
                             "physical_key_after": CA.physical_key(st_m), "physical_key_matches_candidate": CA.physical_key(st_m) == c["physical_key"],
                             "geometry_violations": len(f_m.get("geometry_violations") or []), "presented": mode == apply_mode}
            state_by_mode[mode] = st_m.to_json()
            top = r["by_id"][r["chosen"]]
            bs = r["by_id"].get(base_cand["cand_id"])
            sel[mode] = {"chosen": r["chosen"], "chosen_legacy_order": r["chosen_legacy"], "chosen_tie_rule": r["chosen_tie_rule"], "n_ties": r["n_ties"], "ties": r["ties"][:12],
                         "decided_by": S3.decided_by(r), "top": [S3.brief(x) for x in r["rows"][:5]], "weights": {p: m["weights"] for p, m in pms.items()},
                         "held": {p: m["held"] for p, m in pms.items()}, "suff": {p: {f"{k[0]}|{k[1]}": v for k, v in m["suff"].items()} for p, m in pms.items()},
                         "comparisons_applied": {p: m["comparisons_applied"] for p, m in pms.items()}, "situational_applied": {p: m["situational_applied"] for p, m in pms.items()},
                         "situational_set_aside": {p: m.get("situational_set_aside") for p, m in pms.items()}, "situational_conflicts": {p: m.get("situational_conflicts") for p, m in pms.items()},
                         "U_chosen": {p: v["U"] for p, v in top["per_person"].items()}, "F_chosen": top["F"], "M_chosen": top["M"], "total_chosen": top["total"], "op_unmet_chosen": top["op_unmet"],
                         "op_goals_at_choice": top["op_goals"], "per_person_chosen": _person_rows(top, persons),
                         "base_row": None if bs is None else {"F": bs["F"], "M": bs["M"], "total": bs["total"], "op_unmet": bs["op_unmet"], "rank": bs["rank"], "per_person": _person_rows(bs, persons)},
                         "rank_of_other_modes_choice": {}}
        for mode in modes:
            sel[mode]["rank_of_other_modes_choice"] = {m2: results[mode]["rank"].get(sel[m2]["chosen"]) for m2 in modes if m2 != mode}
        ch = applied[apply_mode]
        props[next_id] = {"cand_id": next_id, "state": state_by_mode[apply_mode], "features": by[ch["cand_id"]]["features"], "physical_key": ch["physical_key_after"]}
        prev[next_id] = base_id
        rec["rounds"].append(dict(
            head, next=next_id, op_goals=[P3._ev_brief(g) | {"person": g["person"], "usable": g["usable"], "restore_aspect": g.get("restore_aspect"), "direction": g.get("direction"),
                                                             "goal_type": g.get("goal_type", "direction")} for g in og],
            candidates={"n": len(cands), "meta": meta, "set_hash": CA.candidate_set_hash(cands)}, selection=sel, persons_without_evaluable_wishes=no_wish,
            modes_agree=len({sel[m]["chosen"] for m in modes}) == 1, modes_agree_physical=len({applied[m]["physical_key_after"] for m in modes}) == 1,
            apply_mode=apply_mode, applied_by_mode=applied, unpresented_states={m: state_by_mode[m] for m in modes if m != apply_mode},
            chosen={"cand_id": ch["cand_id"], "ops": by[ch["cand_id"]]["ops"], "ops_text": ch["ops_text"]},
            features_before=P3._feat(base_c["features"]), features_after=ch["features_after"], state_after=state_by_mode[apply_mode], physical_key_after=ch["physical_key_after"]))
        base_id = next_id
        n_prop += 1
    led = rec["effective_settings_ledger"]
    rec["settings_check"] = {"n_selection_calls": len(led), "n_mismatch": sum(1 for x in led if x["mismatch_with_declared"]),
                             "tie_rules_effective": sorted({x["effective"]["tie_rule"] for x in led})}
    rec["event_log"] = log.to_json()
    rec["event_log_summary"] = {"n_utterances": len(log.utterances), "n_events": len(log.rows), "n_confirmed_at_start": n_confirmed_at_start,
                                "n_confirmed_this_run": len(log.utterances) - n_confirmed_at_start, "sources": sorted({h["source"] for h in log.utterances.values()}),
                                "statuses": {uid: (h.get("interpretation") or {}).get("status") for uid, h in log.utterances.items()},
                                "duplicate_applications_skipped": len(store.skipped), "fingerprint": log.fingerprint()}
    rec["final_proposal_id"] = base_id
    rec["elapsed_sec"] = round(time.time() - t0, 2)
    return rec
