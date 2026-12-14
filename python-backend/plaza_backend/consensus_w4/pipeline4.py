"""確定イベントを再生する支援処理（pw-pipeline-replay-v1、開発版）。引数は公開の入力実体だけ（roles.build_support_input4）。

v3（pipeline3.run_support）との違い:
  1. 発話の解釈を確定イベントとして持ち、既に確定した発話は同じイベントを再生する（規則で読み直さない）。提示済みの案がある巡も同じ経路。
     確定イベントのない発話は、設定 on_missing_events が "rules" なら規則抽出器（extract4）で抽出してその場で確定し、"error" なら例外にする
     （実LLMの I′ を使う実行で、規則の解釈が黙って混ざるのを防ぐ）。戻り値の event_log を保存して次回の入力に入れると、再開できる。
  2. 記録への適用はイベントIDごとに一度だけ（records4.apply_event）。
  3. 各選択処理へ実際に渡った設定（実効設定）を ledger に残し、宣言した設定（declared）との一致を照合する。
  4. 方式ごとに選んだ案を、同じ基準配置から独立に適用し、候補の採点時の特徴量・配置の指紋・幾何違反と照合する（apply_mode の案だけでなく全方式）。
  5. 終了: その巡で全員が同じ最新の有効案（基準案）を明示受容し、同じ巡に修正の依頼がなければ、次の案を作らずに終了する。
     最大案数（max_proposals）に達した時も、最後の案への反応を記録して終了する。
経路: 公開発話 → 確定イベント（再生／抽出して確定）→ 人物別の記録 → 候補生成 → 採点・選択（select4）→ 方式ごとの独立適用と照合 → 次の巡。
"""
import time

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w3 import boundary as B
from ..consensus_w3 import candgen3 as CG
from ..consensus_w3 import pipeline3 as P3
from ..consensus_w3 import select3 as S3
from ..consensus_w3.env import EnvScene
from . import PIPELINE4_VERSION
from . import roles as R
from . import select4 as S4
from .eventlog import EventLog, EventLogError
from .extract4 import Extractor4
from .records4 import RecordStore4

ITEMS4 = SW.FEATURES
REQUEST_KINDS = ("op_goal", "restore_request", "wish", "wish_scope_change", "withdrawal", "importance_comparison", "situational_priority",
                 "conditional_concession", "sufficiency", "not_required")


def reaction_of(rows):
    """その巡の一人の確定イベントから、基準案への反応を一語にまとめる（accept／revise／hold／request／none）。"""
    kinds = [r["event"]["kind"] for r in rows]
    reacts = [r["event"].get("reaction") for r in rows if r["event"]["kind"] == "plan_reaction"]
    if "revise" in reacts:
        return "revise"
    if any(k in ("op_goal", "restore_request") for k in kinds):
        return "request"
    if "acceptance" in kinds:
        return "accept"
    if "hold" in reacts:
        return "hold"
    if any(k in REQUEST_KINDS for k in kinds):
        return "request"
    return "none"


def run_support4(inp):
    R.validate_support_input4(inp)
    t0 = time.time()
    cfg, spec = inp["settings_public"], inp["scene_public"]
    scene = EnvScene(spec)
    partial_info = None
    if cfg.get("lawn_partial"):
        spec2, partial_info = CG.partial_lawn_variants(spec, **cfg["lawn_partial"])
        scene = EnvScene(spec2)
    norm = cfg.get("norm") or scene.normalization()
    ev = S3.Evaluator3(scene, norm)
    persons = cfg.get("persons") or sorted({u["person"] for u in inp["utterances"]})
    store = RecordStore4(persons, cfg.get("store"))
    modes = cfg.get("modes") or ["A", "B", "E"]
    apply_mode = cfg.get("apply_mode", "B")
    gen = cfg.get("gen") or {}
    on_missing = cfg.get("on_missing_events", "rules")
    max_proposals = cfg.get("max_proposals")
    sel_settings = {"tie_rule": cfg.get("tie_rule", S4.SETTINGS4["tie_rule"]), "restore_reading": cfg.get("restore_reading", S4.SETTINGS4["restore_reading"])}
    declared = dict(sel_settings, modes=list(modes), apply_mode=apply_mode, unresolved_policy=store.s3["unresolved_policy"],
                    contradiction_policy=store.s3["contradiction_policy"], gen=gen, on_missing_events=on_missing, max_proposals=max_proposals)
    log = EventLog.from_json(inp.get("confirmed_events"))
    n_confirmed_at_start = len(log.utterances)
    state = scene.initial_state()
    f0 = scene.features(state)
    f0.pop("_masks", None)
    props = {"P000": {"cand_id": "P000", "state": state.to_json(), "features": f0, "physical_key": CA.physical_key(state)}}
    prev = {"P000": None}
    X = Extractor4(scene, ev.rv.scopes, value_fn=lambda pid, item, sc: ev.value(props[pid], item, sc) if pid in props else None,
                   prev_of=lambda pid: prev.get(pid), state_fn=lambda pid: props[pid]["state"] if pid in props else None)
    rounds, order = {}, []
    for u in inp["utterances"]:
        r = u.get("round") or "round0"
        if r not in rounds:
            rounds[r] = []
            order.append(r)
        rounds[r].append(u)
    rec = {"version": PIPELINE4_VERSION, "input_fingerprint": B.fingerprint(inp), "persons": persons, "norm": norm, "lawn_partial": partial_info,
           "declared_settings": declared, "initial": {"proposal_id": "P000", "features": P3._feat(f0), "physical_key": props["P000"]["physical_key"]},
           "rounds": [], "effective_settings_ledger": [], "terminated": None}
    given = {g["proposal_id"]: g for g in inp.get("proposals") or []}
    base_id = "P000"
    n_prop = 0
    for i, rname in enumerate(order):
        next_id = f"P{i + 1:03d}"
        n_log = len(store.change_log)
        ulog, by_person = [], {p: [] for p in persons}
        for u in rounds[rname]:
            b = u.get("base_proposal_id") or base_id
            uu = {"utterance_id": u["utterance_id"], "person": u["person"], "text": u["text"], "base_proposal_id": b}
            if log.has(u["utterance_id"]):
                log.check_utterance(uu)
                rows, how = log.events_for(u["utterance_id"]), "replayed_confirmed"
            elif on_missing == "error":
                raise EventLogError(f"{u['utterance_id']}: 確定イベントがない（on_missing_events=error。規則で読み直さない）")
            else:
                rows, _ = log.confirm(uu, X.extract(u["text"], u["person"], u["utterance_id"], b), "rules", X.version, store.version)
                how = "extracted_by_rules_and_confirmed"
            cls = [store.apply_event(r)["class"] for r in rows]
            by_person.setdefault(u["person"], []).extend(rows)
            ulog.append({"person": u["person"], "utterance_id": u["utterance_id"], "text": u["text"], "base_proposal_id": b, "how": how,
                         "source": rows[0]["source"] if rows else log.utterances[u["utterance_id"]]["source"], "event_ids": [r["event_id"] for r in rows],
                         "classes": cls, "events": [P3._ev_brief(r["event"]) for r in rows]})
        reactions = {p: reaction_of([r for r in rows if r["base_proposal_id"] == base_id]) for p, rows in by_person.items()}
        all_accept = base_id != "P000" and bool(persons) and all(reactions.get(p) == "accept" for p in persons)
        head = {"round": rname, "base": base_id, "utterances": ulog, "record_changes": store.change_log[n_log:], "reactions_to_base": reactions,
                "all_explicit_accept_of_base": all_accept, "records_after": {p: store.snapshot3(p) for p in persons}}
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
        if all_accept:
            rec["rounds"].append(dict(head, next=None, terminated="all_explicit_accept"))
            rec["terminated"] = {"reason": "all_explicit_accept", "proposal_id": base_id, "round": rname, "n_proposals": n_prop}
            break
        if max_proposals is not None and n_prop >= max_proposals:
            rec["rounds"].append(dict(head, next=None, terminated="max_proposals"))
            rec["terminated"] = {"reason": "max_proposals", "proposal_id": base_id, "round": rname, "n_proposals": n_prop}
            break
        base_c = props[base_id]
        base_state = SW.State.from_json(base_c["state"])
        if partial_info:
            base_state = CG.add_variant_to_state(base_state, scene.spec, cfg["lawn_partial"].get("name", "large_slotsafe"))
        cands, meta = CG.generate(scene, base_state, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id)
        og = store.op_goals_active(base_id)
        base_cand = next((c for c in cands if c["n_edits"] == 0), base_c)
        by = {c["cand_id"]: c for c in cands}
        results, sel, applied = {}, {}, {}
        for mode in modes:
            pms = {p: store.person_model(p, mode, base_id) for p in persons}
            r = S4.score4(ev, cands, pms, og, base_cand, sel_settings)
            results[mode] = r
            eff = r["effective_settings"]
            rec["effective_settings_ledger"].append({"round": rname, "call": f"shared:{mode}", "effective": eff, "mismatch_with_declared": S4.check_declared(declared, eff)})
            alone = {}
            for p in persons:
                if pms[p]["weights"]:
                    ra = S4.score4(ev, cands, {p: pms[p]}, [g for g in og if g["person"] == p], base_cand, sel_settings)
                    rec["effective_settings_ledger"].append({"round": rname, "call": f"alone:{mode}:{p}", "effective": ra["effective_settings"],
                                                             "mismatch_with_declared": S4.check_declared(declared, ra["effective_settings"])})
                    alone[p] = {"chosen": ra["chosen"], "n_ties": ra["n_ties"], "rank_of_shared_choice": ra["rank"].get(r["chosen"]),
                                "shared_rank_of_alone_choice": r["rank"].get(ra["chosen"])}
            c = by[r["chosen"]]
            st_m, alog = SW.apply_edits(scene, base_state, c["ops"])        # 同じ基準配置から、方式ごとに独立に適用する
            f_m = scene.features(st_m)
            f_m.pop("_masks", None)
            applied[mode] = {"cand_id": c["cand_id"], "ops_text": P3.ops_text(c["ops"]), "applied_all": all(l["result"] == "applied" for l in alog),
                             "features_after": P3._feat(f_m), "recomputed_matches_candidate": all(f_m[k] == c["features"][k] for k in ITEMS4),
                             "physical_key_after": CA.physical_key(st_m), "physical_key_matches_candidate": CA.physical_key(st_m) == c["physical_key"],
                             "geometry_violations": len(f_m.get("geometry_violations") or []), "state_after": st_m.to_json()}
            sel[mode] = {"chosen": r["chosen"], "chosen_legacy_order": r["chosen_legacy"], "chosen_tie_rule": r["chosen_tie_rule"], "n_ties": r["n_ties"], "ties": r["ties"][:12],
                         "decided_by": S3.decided_by(r), "top": [S3.brief(x) for x in r["rows"][:5]], "weights": {p: m["weights"] for p, m in pms.items()},
                         "held": {p: m["held"] for p, m in pms.items()}, "suff": {p: {f"{k[0]}|{k[1]}": v for k, v in m["suff"].items()} for p, m in pms.items()},
                         "op_goals_at_choice": r["by_id"][r["chosen"]]["op_goals"], "alone": alone}
        ch = applied[apply_mode]
        props[next_id] = {"cand_id": next_id, "state": ch["state_after"], "features": by[ch["cand_id"]]["features"], "physical_key": ch["physical_key_after"]}
        prev[next_id] = base_id
        rec["rounds"].append(dict(
            head, next=next_id, op_goals=[P3._ev_brief(g) | {"person": g["person"], "usable": g["usable"], "restore_aspect": g.get("restore_aspect")} for g in og],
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
                                "duplicate_applications_skipped": len(store.skipped), "fingerprint": log.fingerprint()}
    rec["final_proposal_id"] = base_id
    rec["elapsed_sec"] = round(time.time() - t0, 2)
    return rec


def fingerprint_outputs4(rec):
    """再開の前後の照合用（記録・有効な希望・重み・候補・選択・配置）。時間と、確定の仕方（再生か抽出か）は除く。"""
    keep = []
    for r in rec["rounds"]:
        ra = r.get("records_after") or {}
        keep.append({"events": [(u["utterance_id"], u["event_ids"], u["classes"], u["events"]) for u in r["utterances"]],
                     "records": {p: {k: v for k, v in s.items()} for p, s in ra.items()},
                     "active_wishes": {p: s.get("active_wish_keys") for p, s in ra.items()}, "weights": {p: s.get("weights") for p, s in ra.items()},
                     "cands": (r.get("candidates") or {}).get("set_hash"), "sel": {m: v["chosen"] for m, v in (r.get("selection") or {}).items()},
                     "state": r.get("state_after"), "reactions": r.get("reactions_to_base"), "terminated": r.get("terminated")})
    fp = B.fingerprint
    return {"events": fp([k["events"] for k in keep]), "records": fp([k["records"] for k in keep]), "active_wishes": fp([k["active_wishes"] for k in keep]),
            "weights": fp([k["weights"] for k in keep]), "candidates": fp([k["cands"] for k in keep]), "selection": fp([k["sel"] for k in keep]),
            "applied_layout": fp([k["state"] for k in keep]), "all": fp(keep)}
