"""確定イベントを再生する支援処理（pw-pipeline-replay-v2、開発版）。引数は公開の入力実体だけ（consensus_w4.roles.build_support_input4）。

v4（pipeline4.run_support4）との違い:
  1. 記録は RecordStore5、確定イベントは EventLog5（発話ごとの解釈の状態つき）。技術失敗で解釈のない発話は、規則で読み直さずにそのまま進む（受容に数えない）
  2. 採点は select5.score5（削減の数量つき操作目標）
  3. 終了判定は reactions5（最新の同じ有効案への、全員の無条件の明示受容だけ）。判定の根拠を巡ごとに保存する
  4. 候補集合の再利用: 同じ公開の基準配置・同じ生成設定なら、呼び出し側が渡した cand_cache から候補を引ける（生成の結果は同じ。計算の省略だけ）
経路: 公開発話 → 確定イベント（再生／規則で抽出して確定）→ 人物別の記録 → 反応の状態と終了判定 → 候補生成 → 採点・選択 → 方式ごとの独立適用と照合 → 次の巡。
"""
import time

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w3 import boundary as B
from ..consensus_w3 import candgen3 as CG
from ..consensus_w3 import pipeline3 as P3
from ..consensus_w3 import select3 as S3
from ..consensus_w3.env import EnvScene
from ..consensus_w4 import roles as R
from ..consensus_w4 import select4 as S4
from ..consensus_w4.eventlog import EventLogError
from ..consensus_w4.extract4 import Extractor4
from . import PIPELINE5_VERSION
from . import reactions5 as RX
from . import select5 as S5
from .eventlog5 import EventLog5
from .records5 import RecordStore5

ITEMS4 = SW.FEATURES


def build_context(scene_public, settings_public, proposals=()):
    """公開の場面・設定・提示済みの案から、評価器・抽出の文脈（公開の案の値と配置を引く関数）を作る。"""
    cfg = settings_public
    scene = EnvScene(scene_public)
    partial_info = None
    if cfg.get("lawn_partial"):
        spec2, partial_info = CG.partial_lawn_variants(scene_public, **cfg["lawn_partial"])
        scene = EnvScene(spec2)
    norm = cfg.get("norm") or scene.normalization()
    ev = S3.Evaluator3(scene, norm)
    state = scene.initial_state()
    f0 = scene.features(state)
    f0.pop("_masks", None)
    props = {"P000": {"cand_id": "P000", "state": state.to_json(), "features": f0, "physical_key": CA.physical_key(state)}}
    prev = {"P000": None}
    last = "P000"
    for g in proposals or []:
        gst = SW.State.from_json(g["state"])
        gf = scene.features(gst)
        gf.pop("_masks", None)
        props[g["proposal_id"]] = {"cand_id": g["proposal_id"], "state": gst.to_json(), "features": gf, "physical_key": CA.physical_key(gst)}
        prev[g["proposal_id"]] = g.get("base_proposal_id") or last
        last = g["proposal_id"]
    X = Extractor4(scene, ev.rv.scopes, value_fn=lambda pid, item, sc: ev.value(props[pid], item, sc) if pid in props else None,
                   prev_of=lambda pid: prev.get(pid), state_fn=lambda pid: props[pid]["state"] if pid in props else None)
    return {"scene": scene, "ev": ev, "norm": norm, "props": props, "prev": prev, "X": X, "partial_info": partial_info, "f0": f0, "initial_state": state}


def run_support5(inp, cand_cache=None, select=True):
    """select=False: 最後の巡で記録・反応・終了判定までを行い、候補生成と選択を省く（記録だけを照合する時の計算の省略。入力には含めない）。"""
    R.validate_support_input4(inp)
    t0 = time.time()
    cfg, spec = inp["settings_public"], inp["scene_public"]
    cx = build_context(spec, cfg)
    scene, ev, norm, props, prev, X, partial_info, f0 = cx["scene"], cx["ev"], cx["norm"], cx["props"], cx["prev"], cx["X"], cx["partial_info"], cx["f0"]
    persons = cfg.get("persons") or sorted({u["person"] for u in inp["utterances"]})
    store = RecordStore5(persons, cfg.get("store"))
    modes = cfg.get("modes") or ["A", "B", "E"]
    apply_mode = cfg.get("apply_mode", "B")
    gen = cfg.get("gen") or {}
    on_missing = cfg.get("on_missing_events", "rules")
    max_proposals = cfg.get("max_proposals")
    sel_settings = {"tie_rule": cfg.get("tie_rule", S5.SETTINGS5["tie_rule"]), "restore_reading": cfg.get("restore_reading", S5.SETTINGS5["restore_reading"])}
    declared = dict(sel_settings, modes=list(modes), apply_mode=apply_mode, unresolved_policy=store.s3["unresolved_policy"], contradiction_policy=store.s3["contradiction_policy"],
                    unknown_persistence_policy=store.s5["unknown_persistence_policy"], gen=gen, on_missing_events=on_missing, max_proposals=max_proposals)
    log = EventLog5.from_json(inp.get("confirmed_events"))
    n_confirmed_at_start = len(log.utterances)
    rounds, order = {}, []
    for u in inp["utterances"]:
        r = u.get("round") or "round0"
        if r not in rounds:
            rounds[r] = []
            order.append(r)
        rounds[r].append(u)
    rec = {"version": PIPELINE5_VERSION, "input_fingerprint": B.fingerprint(inp), "persons": persons, "norm": norm, "lawn_partial": partial_info,
           "declared_settings": declared, "initial": {"proposal_id": "P000", "features": P3._feat(f0), "physical_key": props["P000"]["physical_key"]},
           "rounds": [], "effective_settings_ledger": [], "terminated": None}
    given = {g["proposal_id"]: g for g in inp.get("proposals") or []}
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
        statuses = {p: RX.person_status(by_person.get(p, []), cls_by_event, base_id, interp.get(p, {}), bool(interp.get(p))) for p in persons}
        term = RX.decide(base_id, statuses)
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
        og = store.op_goals_active(base_id)
        base_cand = next((c for c in cands if c["n_edits"] == 0), base_c)
        by = {c["cand_id"]: c for c in cands}
        results, sel, applied = {}, {}, {}
        for mode in modes:
            pms = {p: store.person_model(p, mode, base_id) for p in persons}
            r = S5.score5(ev, cands, pms, og, base_cand, sel_settings)
            results[mode] = r
            eff = r["effective_settings"]
            rec["effective_settings_ledger"].append({"round": rname, "call": f"shared:{mode}", "effective": eff, "mismatch_with_declared": S4.check_declared(declared, eff)})
            alone = {}
            for p in persons:
                if pms[p]["weights"]:
                    ra = S5.score5(ev, cands, {p: pms[p]}, [g for g in og if g["person"] == p], base_cand, sel_settings)
                    alone[p] = {"chosen": ra["chosen"], "n_ties": ra["n_ties"], "rank_of_shared_choice": ra["rank"].get(r["chosen"]), "shared_rank_of_alone_choice": r["rank"].get(ra["chosen"])}
            c = by[r["chosen"]]
            st_m, alog = SW.apply_edits(scene, base_state, c["ops"])        # 同じ基準配置から、方式ごとに独立に適用する
            f_m = scene.features(st_m)
            f_m.pop("_masks", None)
            applied[mode] = {"cand_id": c["cand_id"], "ops_text": P3.ops_text(c["ops"]), "applied_all": all(l["result"] == "applied" for l in alog),
                             "features_after": P3._feat(f_m), "recomputed_matches_candidate": all(f_m[k] == c["features"][k] for k in ITEMS4),
                             "physical_key_after": CA.physical_key(st_m), "physical_key_matches_candidate": CA.physical_key(st_m) == c["physical_key"],
                             "geometry_violations": len(f_m.get("geometry_violations") or []), "state_after": st_m.to_json()}
            top = r["by_id"][r["chosen"]]
            sel[mode] = {"chosen": r["chosen"], "chosen_legacy_order": r["chosen_legacy"], "chosen_tie_rule": r["chosen_tie_rule"], "n_ties": r["n_ties"], "ties": r["ties"][:12],
                         "decided_by": S3.decided_by(r), "top": [S3.brief(x) for x in r["rows"][:5]], "weights": {p: m["weights"] for p, m in pms.items()},
                         "held": {p: m["held"] for p, m in pms.items()}, "suff": {p: {f"{k[0]}|{k[1]}": v for k, v in m["suff"].items()} for p, m in pms.items()},
                         "situational_applied": {p: m["situational_applied"] for p, m in pms.items()},
                         "U_chosen": {p: v["U"] for p, v in top["per_person"].items()}, "F_chosen": top["F"], "M_chosen": top["M"], "op_unmet_chosen": top["op_unmet"],
                         "op_goals_at_choice": top["op_goals"], "alone": alone}
        ch = applied[apply_mode]
        props[next_id] = {"cand_id": next_id, "state": ch["state_after"], "features": by[ch["cand_id"]]["features"], "physical_key": ch["physical_key_after"]}
        prev[next_id] = base_id
        rec["rounds"].append(dict(
            head, next=next_id, op_goals=[P3._ev_brief(g) | {"person": g["person"], "usable": g["usable"], "restore_aspect": g.get("restore_aspect"), "direction": g.get("direction"),
                                                             "goal_type": g.get("goal_type", "direction")} for g in og],
            candidates={"n": len(cands), "meta": meta, "set_hash": CA.candidate_set_hash(cands)}, selection=sel,
            modes_agree=len({sel[m]["chosen"] for m in modes}) == 1, apply_mode=apply_mode, applied_by_mode={m: {k: v for k, v in a.items() if k != "state_after"} for m, a in applied.items()},
            chosen={"cand_id": ch["cand_id"], "ops": by[ch["cand_id"]]["ops"], "ops_text": ch["ops_text"]},
            features_before=P3._feat(base_c["features"]), features_after=ch["features_after"], state_after=ch["state_after"], physical_key_after=ch["physical_key_after"]))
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
