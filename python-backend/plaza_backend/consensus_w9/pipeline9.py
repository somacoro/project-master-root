"""対話の支援処理（pw-pipeline-switchable-v1、開発版・未採用）。引数は公開の入力実体だけ（consensus_w4.roles.build_support_input4）。

v6 の支援処理（pipeline6.run_support6）と同じ流れに、個別に切り替える規則（rules9）をつなぐ。規則を全て切ると v6 と同じ記録になる。
  発話の解釈   … 確定イベントを再生する（event_source="confirmed"）か、I′ の応答（raw_outputs）を interpret9 で検証・変換して v9 のログに確定する
                  （"reinterpret"＝全ての発話、"reinterpret_round"＝指定した巡の発話だけ）。v6 のログは読むだけで、上書きしない。同じ発話を二重に適用しない
  記録         … RecordStore9（v7 の最低水準・維持の下限、v9 の希望の意味）
  反応と終了   … accept="V0" は v6（reactions6）、"V1"・"V1s" は v7 の別版（reactions7。既出希望の再言及を先行発話と照合）
  採点と選択   … select9.score9（未達の数え方、希望の意味の代理評価）
提示済みの案（inp["proposals"]）がある巡は、その案を採って進む（実際の提示案列を固定した再生）。その時も、cand_provider があれば「この処理なら何を選ぶか」を
  計算して selection に残す（保存した履歴の上での局所診断。別の案への本人の反応は観測していない）。
  終了条件を満たした後も、提示済みの案が続く間は進み、after_first_termination の印を付ける（規則の変更後には既に終了しているはずの巡）。
提示済みの案がない巡は、選んだ案を適用して次の基準案にする（対話の実行）。
人工のイベント（artificial_events）と意味の指定（meaning_overrides）は、取得した経路 R3 の人工対照だけに使う。実抽出のログには入れず、別に記録する。
suff_overrides（{人物: {(項目, 範囲の鍵): 基準量}}）は、十分性の基準量の診断条件（v8 の S-first）。その人物・項目・範囲の十分性が記録にある時だけ、基準量を指定した値に替える。
row_hook(mode, 採点結果, 候補, 基準の候補, 評価器, 文脈) は、診断用の集計を selection[mode]["diagnostic"] に残すための関数（採点・選択は変えない）。
"""
import copy
import time

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w3 import boundary as B
from ..consensus_w3 import candgen3 as CG
from ..consensus_w3 import pipeline3 as P3
from ..consensus_w4 import roles as R4
from ..consensus_w4.eventlog import EventLogError
from ..consensus_w5 import iprime3 as I3
from ..consensus_w5.eventlog5 import EventLog5
from ..consensus_w6 import reactions6 as RX6
from ..consensus_w7 import context7 as CX7
from ..consensus_w7 import reactions7 as RX7
from . import PIPELINE9_VERSION
from . import interpret9 as I9
from . import select9 as S9
from .records9 import RecordStore9
from .rules9 import describe, is_v6_equivalent, rules9

EVENT_SOURCES = ("confirmed", "reinterpret", "reinterpret_round")


def _person_rows(row, persons):
    out = {}
    for p in persons:
        v = row["per_person"].get(p)
        if v is None:
            out[p] = None
            continue
        out[p] = {"U": v["U"], "s": v["s"], "w": v["w"],
                  "detail": {k: [{kk: d.get(kk) for kk in ("scope_key", "value", "s", "suff_base", "held", "unevaluable", "meaning_mode", "meaning_acquired_by", "proxy", "beyond_min_capped_at") if d.get(kk) is not None}
                                 for d in ds] for k, ds in v["detail"].items()}}
    return out


def _raw_rejected(output, event):
    """検証で止まった証拠の種類と根拠部分（受容の判定で使う）。v9 の解釈なら確認待ちのイベントに入っている。v6 のイベントなら I′ の応答から引く。"""
    if event.get("rejected_raw") is not None:
        return [{"type": x.get("type"), "span": x.get("span"), "direction": x.get("direction")} for x in event["rejected_raw"]]
    res = []
    evid = (output or {}).get("evidence", []) if isinstance(output, dict) else []
    for x in event.get("rejected") or []:
        raw = evid[x["index"]] if isinstance(x.get("index"), int) and x["index"] < len(evid) and isinstance(evid[x["index"]], dict) else {}
        res.append({"type": raw.get("type"), "span": raw.get("span"), "direction": raw.get("direction")})
    return res


def _row_brief(x):
    return {"rank": x["rank"], "cand_id": x["cand_id"], "geom": x["geom"], "op_unmet": x["op_unmet"], "level_unmet": x.get("level_unmet", 0), "unmet_each": x.get("unmet_each"),
            "unmet_dedup": x.get("unmet_dedup"), "unmet_total": x.get("unmet_total"), "total": x["total"], "F": x["F"], "M": x["M"], "n_edits": x["n_edits"],
            "U": {p: v["U"] for p, v in x["per_person"].items()}}


def run_support9(inp, rules=None, raw_outputs=None, event_source="confirmed", reinterpret_round=None, cand_provider=None, select=True, fast=True,
                 meaning_settings=None, artificial_events=None, meaning_overrides=None, extra_conditions=None, modes=None, context_provider=None, select_rounds=None,
                 suff_overrides=None, row_hook=None):
    R4.validate_support_input4(inp)
    if event_source not in EVENT_SOURCES:
        raise ValueError(event_source)
    rules = rules9(**(rules or {}))
    t0 = time.time()
    cfg, spec = inp["settings_public"], inp["scene_public"]
    persons = cfg.get("persons") or sorted({u["person"] for u in inp["utterances"]})
    compat = is_v6_equivalent(rules) and not artificial_events and not meaning_overrides
    store = RecordStore9(persons, cfg.get("store"), compat_v6=compat)
    modes = list(modes or cfg.get("modes") or ["A", "B", "E"])
    apply_mode = cfg.get("apply_mode", "B")
    gen = cfg.get("gen") or {}
    max_proposals = cfg.get("max_proposals")
    sel_settings = {"tie_rule": cfg.get("tie_rule", "tie-public-change-v1"), "restore_reading": cfg.get("restore_reading", "level")}
    old = EventLog5.from_json(inp.get("confirmed_events"))
    log = EventLog5()                                   # v9 のログ（v6 のログは読むだけ）
    raw_outputs = raw_outputs or {}
    rounds, order = {}, []
    for u in inp["utterances"]:
        rn = u.get("round") or "round0"
        if rn not in rounds:
            rounds[rn] = []
            order.append(rn)
        rounds[rn].append(u)
    for rn in cfg.get("empty_rounds") or []:
        if rn not in rounds:
            rounds[rn] = []
            order.append(rn)
    order.sort(key=lambda s: int(s[5:]))
    given = {g["proposal_id"]: g for g in inp.get("proposals") or []}
    plist = []                                          # 提示済みの案（公開）。文脈の作成に使う
    rec = {"version": PIPELINE9_VERSION, "rules": describe(rules), "event_source": event_source, "reinterpret_round": reinterpret_round, "input_fingerprint": B.fingerprint(inp),
           "persons": persons, "apply_mode": apply_mode, "rounds": [], "terminated": None, "first_termination": None, "artificial": {"events": [], "meanings": []},
           "interpretation": [], "v6_equivalent_rules": compat}
    texts_by_person = {p: [] for p in persons}
    base_id, n_prop, first_term = "P000", 0, None
    for i, rname in enumerate(order):
        k = int(rname[5:])
        next_id = f"P{i + 1:03d}"
        cx = context_provider(plist) if context_provider is not None else CX7.build_context7(spec, cfg, plist, fast=fast)
        ev, props = cx["ev"], cx["props"]
        n_log = len(store.change_log)
        ulog, by_person, cls_by_event, interp = [], {p: [] for p in persons}, {}, {p: {} for p in persons}
        texts_round, rawrej = {p: {} for p in persons}, {p: {} for p in persons}
        for u in rounds[rname]:
            uid, p = u["utterance_id"], u["person"]
            b = u.get("base_proposal_id") or base_id
            uu = {"utterance_id": uid, "person": p, "text": u["text"], "base_proposal_id": b}
            redo = event_source == "reinterpret" or (event_source == "reinterpret_round" and k == reinterpret_round)
            out = raw_outputs.get(uid) if redo else None
            if redo and out is not None:
                res = I9.interpret9(out, uu, cx["X"], cx["vocab"], cx["order"], source_label=f"{I3.IPRIME3_VERSION}(iprime_llm)", rules=rules, scene_spec=spec)
                rows, _ = log.confirm5(uu, res["events"], "iprime_llm", I3.IPRIME3_VERSION, store.version, res["validation"])
                how = "reinterpreted_from_saved_output"
                rec["interpretation"].append({"utterance_id": uid, "round": rname, "how": how, "n_events": len(res["events"]), "n_rejected": len(res["validation"]["rejected"]),
                                              "restored": res["validation"].get("restored") or [], "n_events_v6": len(old.events_for(uid)) if old.has(uid) else None,
                                              "levels": [{"item": e["target"]["item"], "scope": (e["target"].get("scope") or {}).get("label") or "site", "bound": e["level"]["bound"], "value": e["level"]["value"],
                                                          "route": I9.route_of(e)} for e in res["events"] if e["kind"] == "level_goal"],
                                              "meanings": [{"item": e["target"]["item"], "scope": (e["target"].get("scope") or {}).get("label") or "site", "mode": e["meaning"]["mode"],
                                                            "markers": e["meaning"]["markers"], "undetermined_reason": e["meaning"]["undetermined_reason"]} for e in res["events"] if e.get("meaning")]})
            elif old.has(uid):
                old.check_utterance(uu)
                log.utterances[uid] = copy.deepcopy(old.utterances[uid])
                rows = old.events_for(uid)
                log.rows.extend(copy.deepcopy(rows))
                failed = old.status_of(uid)["status"] == "technical_failure"
                how = "technical_failure_no_events" if failed else ("technical_failure_no_saved_output" if redo else "replayed_confirmed")
                if redo:
                    rec["interpretation"].append({"utterance_id": uid, "round": rname, "how": how})
            else:
                raise EventLogError(f"{uid}: 確定イベントも I′ の応答もない（規則で読み直さない）")
            cls = []
            for r in rows:
                c = store.apply_event(r)["class"]
                cls.append(c)
                cls_by_event[r["event_id"]] = c
            log.note_classes(uid, cls)
            for j, a_ev in enumerate((artificial_events or {}).get(uid) or []):      # R3: 人工のイベント（実抽出のログには入れない）
                arow = {"event_id": f"{uid}#R3-{j + 1}", "utterance_id": uid, "person": a_ev.get("person", p), "base_proposal_id": b, "seq": 1000 + j, "source": "manual",
                        "extractor_version": "artificial", "records_version": store.version, "event": dict(copy.deepcopy(a_ev), acquired_by=I9.R3)}
                ac = store.apply_event(arow)["class"]
                rec["artificial"]["events"].append({"event_id": arow["event_id"], "round": rname, "person": arow["person"], "kind": a_ev.get("kind"), "class": ac, "acquired_by": I9.R3})
                if a_ev.get("kind") in ("acceptance", "plan_reaction", "op_goal", "restore_request"):
                    by_person.setdefault(arow["person"], []).append(arow)
                    cls_by_event[arow["event_id"]] = ac
            by_person.setdefault(p, []).extend(rows)
            interp.setdefault(p, {})[uid] = log.status_of(uid)
            texts_round[p][uid] = u["text"]
            rj = [x for r in rows if r["event"].get("validation_rejected") for x in _raw_rejected(raw_outputs.get(uid), r["event"])]
            if any(r["event"].get("validation_rejected") for r in rows):
                rawrej[p][uid] = rj
            ulog.append({"person": p, "utterance_id": uid, "text": u["text"], "base_proposal_id": b, "how": how, "source": log.utterances[uid]["source"],
                         "interpretation": log.status_of(uid), "event_ids": [r["event_id"] for r in rows], "classes": cls, "events": [P3._ev_brief(r["event"]) for r in rows]})
        for mo in meaning_overrides or []:               # R3: 希望の意味を人工に与える
            if mo.get("at_round", 0) == k:
                c = store.set_meaning(mo["person"], mo["item"], mo["scope_key"], mo["mode"], I9.R3, note=mo.get("note"))
                rec["artificial"]["meanings"].append(dict(mo, round=rname, **c))
        if rules["accept"] == "V0":
            statuses = {p: RX6.person_status6(by_person.get(p, []), cls_by_event, base_id, interp.get(p, {}), bool(interp.get(p))) for p in persons}
            term = RX6.decide6(base_id, statuses)
        else:
            statuses = {p: RX7.person_status7(by_person.get(p, []), cls_by_event, base_id, interp.get(p, {}), bool(interp.get(p)), texts_round[p], "".join(texts_by_person[p]),
                                              rawrej[p] or None) for p in persons}
            term = RX7.decide7(base_id, statuses, rules["accept"])
        for p in persons:
            texts_by_person[p].extend(texts_round[p].values())
        head = {"round": rname, "base": base_id, "utterances": ulog, "record_changes": store.change_log[n_log:], "reactions_to_base": term["statuses"],
                "termination_basis": term, "all_explicit_accept_of_base": term["terminate"], "records_after": {p: store.snapshot3(p) for p in persons},
                "effective_this_turn": {p: store.effective(p, base_id) for p in persons}}
        if term["terminate"] and first_term is None:
            first_term = {"proposal_id": base_id, "round": rname, "variant": rules["accept"]}
            rec["first_termination"] = first_term
        after_term = first_term is not None
        follow = next_id in given
        stop = None
        if term["terminate"] and not follow:
            stop = "all_explicit_accept"
        elif max_proposals is not None and n_prop >= max_proposals and not follow:
            stop = "max_proposals"
        if stop:
            rec["rounds"].append(dict(head, next=None, terminated=stop, after_first_termination=after_term))
            rec["terminated"] = {"reason": stop, "proposal_id": base_id, "round": rname, "n_proposals": n_prop}
            break
        sel, cands, meta, results = None, None, None, {}
        want_select = select and (cand_provider is not None or not follow) and not (max_proposals is not None and n_prop >= max_proposals)
        if select_rounds is not None and k not in select_rounds:      # 診断で、選択を計算する巡を絞る（提示済みの案がない巡では、そこで止まる）
            want_select = False
        if want_select:
            base_c = props[base_id]
            base_state = SW.State.from_json(base_c["state"])
            if cx.get("partial_info"):
                base_state = CG.add_variant_to_state(base_state, cx["scene"].spec, cfg["lawn_partial"].get("name", "large_slotsafe"))
            if cand_provider is not None:
                cands, meta = cand_provider(base_id, next_id, base_state, cx)
            else:
                cands, meta = CG.generate(cx["scene"], base_state, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id)
            if cands:
                og = store.op_goals_active(base_id)
                levels = store.levels_active()
                base_cand = next((c for c in cands if c["n_edits"] == 0), base_c)
                by = {c["cand_id"]: c for c in cands}
                given_key = CA.physical_key(SW.State.from_json(given[next_id]["state"])) if follow else None
                sel = {}
                for mode in modes:
                    pms = {p: store.person_model(p, mode, base_id) for p in persons}
                    suff_applied = {}
                    for p, d in (suff_overrides or {}).items():
                        for key, val in d.items():
                            if key in pms[p]["suff"]:
                                suff_applied[f"{p}:{key[0]}|{key[1]}"] = {"from": pms[p]["suff"][key], "to": val}
                                pms[p]["suff"][key] = val
                    r = S9.score9(ev, cands, pms, og, base_cand, sel_settings, levels=levels, rules=rules, base_id=base_id, meaning_settings=meaning_settings, extra_conditions=extra_conditions)
                    results[mode] = r
                    top, bs = r["by_id"][r["chosen"]], r["by_id"].get(base_cand["cand_id"])
                    c = by[r["chosen"]]
                    presented = next((x for x in r["rows"] if by[x["cand_id"]]["physical_key"] == given_key), None) if follow else None
                    sel[mode] = {"chosen": r["chosen"], "chosen_physical_key": c["physical_key"], "ops": c["ops"], "ops_text": P3.ops_text(c["ops"]) if c["ops"] else "",
                                 "features": P3._feat(c["features"]), "n_ties": r["n_ties"], "ties": r["ties"][:12], "decided_by": S9.decided_by9(r), "top": [_row_brief(x) for x in r["rows"][:5]],
                                 "weights": {p: m["weights"] for p, m in pms.items()}, "suff": {p: {f"{kk[0]}|{kk[1]}": v for kk, v in m["suff"].items()} for p, m in pms.items()},
                                 "meaning": {p: {f"{kk[0]}|{kk[1]}": v for kk, v in (m.get("meaning") or {}).items()} for p, m in pms.items()},
                                 "U_chosen": {p: v["U"] for p, v in top["per_person"].items()}, "F_chosen": top["F"], "M_chosen": top["M"], "total_chosen": top["total"],
                                 "op_unmet_chosen": top["op_unmet"], "level_unmet_chosen": top.get("level_unmet", 0), "unmet_chosen": {"each": top["unmet_each"], "dedup": top["unmet_dedup"], "used": top["unmet_total"]},
                                 "conditions_at_choice": top["conditions"], "per_person_chosen": _person_rows(top, persons),
                                 "base_row": None if bs is None else dict(_row_brief(bs), conditions=bs["conditions"], per_person=_person_rows(bs, persons)),
                                 "same_as_presented": (c["physical_key"] == given_key) if follow else None,
                                 "presented_row": None if presented is None else dict(_row_brief(presented), cand_id=presented["cand_id"], per_person=_person_rows(presented, persons), conditions=presented["conditions"]),
                                 "suff_overrides_applied": suff_applied or None}
                    if row_hook is not None:
                        dg = row_hook(mode, r, cands, base_cand, ev, {"base_id": base_id, "next_id": next_id, "round": rname, "persons": persons, "given_key": given_key})
                        if dg is not None:
                            sel[mode]["diagnostic"] = dg
        common = {"after_first_termination": after_term, "local_diagnosis_on_saved_history": bool(follow and after_term)}
        if follow:
            g = given[next_id]
            plist.append({"proposal_id": next_id, "state": g["state"], "base_proposal_id": g.get("base_proposal_id") or base_id})
            rec["rounds"].append(dict(head, next=next_id, adopted_given_proposal=True, candidates=None if cands is None else {"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "meta": meta},
                                      selection=sel, modes_agree=None if sel is None else len({sel[m]["chosen"] for m in modes}) == 1, **common))
            base_id = next_id
            n_prop += 1
            continue
        if not want_select:
            rec["rounds"].append(dict(head, next=None, selection_skipped=True, **common))
            break
        if not cands:
            rec["rounds"].append(dict(head, next=None, terminated="no_valid_proposal", no_candidates=True, **common))
            rec["terminated"] = {"reason": "no_valid_proposal", "proposal_id": base_id, "round": rname, "n_proposals": n_prop}
            break
        ch = sel[apply_mode]
        st_m, alog = SW.apply_edits(cx["scene"], SW.State.from_json(props[base_id]["state"]), ch["ops"])
        plist.append({"proposal_id": next_id, "state": st_m.to_json(), "base_proposal_id": base_id})
        rec["rounds"].append(dict(head, next=next_id, adopted_given_proposal=False, candidates={"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "meta": meta}, selection=sel,
                                  modes_agree=len({sel[m]["chosen"] for m in modes}) == 1, applied_all=all(l["result"] == "applied" for l in alog),
                                  chosen={"cand_id": ch["chosen"], "ops": ch["ops"], "ops_text": ch["ops_text"]}, state_after=st_m.to_json(), physical_key_after=CA.physical_key(st_m), **common))
        base_id = next_id
        n_prop += 1
    rec["event_log"] = log.to_json()
    rec["event_log_summary"] = {"n_utterances": len(log.utterances), "n_events": len(log.rows), "fingerprint": log.fingerprint(), "duplicate_applications_skipped": len(store.skipped),
                                "v6_log_fingerprint": old.fingerprint(), "same_as_v6_log": log.fingerprint() == old.fingerprint(),
                                "event_bodies_same_as_v6": [(r["utterance_id"], r["event_sha"]) for r in log.rows] == [(r["utterance_id"], r["event_sha"]) for r in old.rows if r["utterance_id"] in log.utterances],
                                "note": "same_as_v6_log はログ全体の指紋（記録の版の名前を含む）。event_bodies_same_as_v6 は発話ごとのイベント本体のハッシュの列の一致"}
    rec["final_proposal_id"] = base_id
    rec["proposals"] = plist
    rec["elapsed_sec"] = round(time.time() - t0, 2)
    return rec
