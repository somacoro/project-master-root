"""対話の支援処理（pw-pipeline-integrated-v1、開発版・未採用）。引数は公開の入力実体だけ（consensus_w4.roles.build_support_input4）。

v9 の支援処理（pipeline9.run_support9）と同じ流れに、v10 の規則（rules10）をつなぐ。v10 の規則を全て既定にすると v9 と、全ての規則を切ると v6 と同じ記録になる。
  発話の解釈   … 確定イベントを再生する（event_source="confirmed"）か、I′ の保存応答を interpret10 で検証・変換して v10 のログに確定する（"reinterpret"・"reinterpret_round"）。
                  v6 のログは読むだけで上書きしない。同じ発話を二重に適用しない。技術失敗の発話は technical_failure のまま保持する
                  fulltext_fill が入の時だけ、読み直す範囲の技術失敗の発話を、公開の原発話全文の追加解釈（③）で補う。補った記録は確定イベントのログに入れず、別に記録する
  記録         … RecordStore10（v7 の水準・移動、v9 の意味、v10 の操作間の優先・条件付きの希望の適用条件・十分性の測定量・地表別の項目）
  反応と終了   … v9 と同じ（accept="V0" は v6、"V1"・"V1s" は v7 の別版）
  候補         … 名指しの ID がある巡で dedup="named_id" なら、その ID の位置を重複除去の鍵に足して作る（move9.generate_named）。cand_provider には名指しの ID を渡す
  採点と選択   … select10.score10。個別の移動・操作間の優先・移動する場合の条件付きの希望は、move10.conditions10 が達成条件にして渡す。
                  surface が入の時は、地表別の評価器（surface9.SurfaceEvaluator）で既存の評価器を包む。地表の層（舗装など）は公開の環境定義として引数 surface で渡す
  提示済みの案との照合 … 物理配置の一致と、名指しの ID の位置まで含めた一致を別々に記録する（同じ物理配置で対象の ID の位置が違う案を取り違えない）
提示済みの案（inp["proposals"]）がある巡は、その案を採って進む（実際の提示案列を固定した再生）。ない巡は、選んだ案を適用して次の基準案にする（対話の実行）。
人工のイベント（artificial_events）と意味の指定（meaning_overrides）は、取得経路 ④（R3）の人工対照だけに使う。実抽出のログ・③の記録とは別に記録する。
"""
import copy
import inspect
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
from ..consensus_w9 import meaning9 as M9
from ..consensus_w9 import surface9 as SF9
from ..consensus_w9.pipeline9 import _raw_rejected
from . import PIPELINE10_VERSION
from . import fulltext10 as FT
from . import interpret10 as I10
from . import move10 as MV10
from . import select10 as S10
from .records10 import RecordStore10
from .rules10 import describe, is_v6_equivalent, is_v9_equivalent, rules10

EVENT_SOURCES = ("confirmed", "reinterpret", "reinterpret_round")
DETAIL_KEYS = ("scope_key", "value", "s", "suff_base", "held", "unevaluable", "meaning_mode", "meaning_acquired_by", "proxy", "beyond_min_capped_at", "suff_measure", "suff_unapplied", "suff_gathering_base")
COND_KEYS = ("source", "record_kind", "person", "item", "scope_key", "key", "met", "applies", "skipped", "value", "shortage", "valid", "utterance_id", "target_id", "parts", "tier", "add_scope", "detail")


def _person_rows(row, persons):
    out = {}
    for p in persons:
        v = row["per_person"].get(p)
        if v is None:
            out[p] = None
            continue
        out[p] = {"U": v["U"], "s": v["s"], "w": v["w"], "detail": {k: [{kk: d.get(kk) for kk in DETAIL_KEYS if d.get(kk) is not None} for d in ds] for k, ds in v["detail"].items()}}
    return out


def _conds_view(conds):
    return [{kk: c.get(kk) for kk in COND_KEYS if c.get(kk) is not None} for c in conds]


def _row_brief(x):
    return {"rank": x["rank"], "cand_id": x["cand_id"], "geom": x["geom"], "op_unmet": x["op_unmet"], "level_unmet": x.get("level_unmet", 0), "unmet_each": x.get("unmet_each"),
            "unmet_dedup": x.get("unmet_dedup"), "unmet_total": x.get("unmet_total"), "total": x["total"], "F": x["F"], "M": x["M"], "n_edits": x["n_edits"],
            "U": {p: v["U"] for p, v in x["per_person"].items()}}


def _call_provider(provider, base_id, next_id, base_state, cx, named):
    if "named_ids" in inspect.signature(provider).parameters:
        return provider(base_id, next_id, base_state, cx, named_ids=named)
    if named:
        raise ValueError("名指しの ID を区別する重複除去には、named_ids を受け取る cand_provider が要る")
    return provider(base_id, next_id, base_state, cx)


def surface_evaluator(ev, scene, surface=None):
    """地表別の評価器。surface は公開の環境定義の一部（地表の層 overlays・注記 annotations・尺度の上限 norm_hi）。研究者が置いた舗装の層は artificial=True で区別する。"""
    sf = surface or {}
    model = SF9.SurfaceModel(scene, annotations=sf.get("annotations"), overlays=sf.get("overlays"), min_width_m=sf.get("min_width_m"))
    return SF9.SurfaceEvaluator(ev, model, norm_hi=sf.get("norm_hi"))


def suff_context(ev, props, pms, persons, meaning_settings=None):
    """まとまりについての十分性の基準量（述べた時の基準案での、範囲の最大のまとまりの席数）。{(人物, 項目, 範囲の鍵): 席数 or None}。"""
    out = {}
    dist = dict(M9.SETTINGS, **(meaning_settings or {}))["cluster_dist_m"]
    for p in persons:
        for key, m in (pms[p].get("suff_measure") or {}).items():
            if m["measure"] == "gathering" and m.get("base_proposal_id") in props:
                cs = M9.cluster_seats(ev, props[m["base_proposal_id"]], m.get("scope"), dist)
                out[(p, key[0], key[1])] = None if cs is None else cs["max_seats"]
    return out


def run_support10(inp, rules=None, raw_outputs=None, event_source="confirmed", reinterpret_round=None, cand_provider=None, select=True, fast=True,
                  meaning_settings=None, artificial_events=None, meaning_overrides=None, extra_conditions=None, modes=None, context_provider=None, select_rounds=None,
                  suff_overrides=None, row_hook=None, select_settings=None, surface=None):
    R4.validate_support_input4(inp)
    if event_source not in EVENT_SOURCES:
        raise ValueError(event_source)
    rules = rules10(**(rules or {}))
    t0 = time.time()
    cfg, spec = inp["settings_public"], inp["scene_public"]
    persons = cfg.get("persons") or sorted({u["person"] for u in inp["utterances"]})
    compat = is_v6_equivalent(rules) and not artificial_events and not meaning_overrides
    store = RecordStore10(persons, cfg.get("store"), compat_v6=compat, cascade=rules["withdraw_cascade"])
    modes = list(modes or cfg.get("modes") or ["A", "B", "E"])
    apply_mode = cfg.get("apply_mode", "B")
    gen = cfg.get("gen") or {}
    max_proposals = cfg.get("max_proposals")
    sel_settings = dict({"tie_rule": cfg.get("tie_rule", "tie-public-change-v1"), "restore_reading": cfg.get("restore_reading", "level")}, **(select_settings or {}))
    old = EventLog5.from_json(inp.get("confirmed_events"))
    log = EventLog5()                                   # v10 のログ（v6 のログは読むだけ）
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
    plist = []
    rec = {"version": PIPELINE10_VERSION, "rules": describe(rules), "event_source": event_source, "reinterpret_round": reinterpret_round, "input_fingerprint": B.fingerprint(inp),
           "persons": persons, "apply_mode": apply_mode, "rounds": [], "terminated": None, "first_termination": None, "artificial": {"events": [], "meanings": []}, "fulltext": [],
           "interpretation": [], "v6_equivalent_rules": compat, "v9_equivalent_rules": is_v9_equivalent(rules), "select_settings": dict(select_settings or {}),
           "surface": None if not rules["surface"] else {"overlays": [{k: o.get(k) for k in ("id", "surface", "artificial", "basis")} for o in (surface or {}).get("overlays") or []],
                                                         "norm_hi": (surface or {}).get("norm_hi")}}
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
                res = I10.interpret10(out, uu, cx["X"], cx["vocab"], cx["order"], source_label=f"{I3.IPRIME3_VERSION}(iprime_llm)", rules=rules, scene_spec=spec)
                rows, _ = log.confirm5(uu, res["events"], "iprime_llm", I3.IPRIME3_VERSION, store.version, res["validation"])
                how = "reinterpreted_from_saved_output"
                rec["interpretation"].append({"utterance_id": uid, "round": rname, "how": how, "n_events": len(res["events"]), "n_rejected": len(res["validation"]["rejected"]),
                                              "restored": res["validation"].get("restored") or [], "n_events_v6": len(old.events_for(uid)) if old.has(uid) else None,
                                              "levels": [{"item": e["target"]["item"], "scope": (e["target"].get("scope") or {}).get("label") or "site", "bound": e["level"]["bound"], "value": e["level"]["value"],
                                                          "route": I10.route_of(e)} for e in res["events"] if e["kind"] == "level_goal"],
                                              "meanings": [{"item": e["target"]["item"], "scope": (e["target"].get("scope") or {}).get("label") or "site", "mode": e["meaning"]["mode"],
                                                            "markers": e["meaning"]["markers"], "undetermined_reason": e["meaning"]["undetermined_reason"], "acquired_by": e["meaning"]["acquired_by"]}
                                                           for e in res["events"] if e.get("meaning")],
                                              "moves": [{"object_id": (e.get("target") or {}).get("object_id"), "usable": e.get("usable"), "conditional": (e.get("move") or {}).get("conditional"),
                                                         "destination": {kk: ((e.get("move") or {}).get("destination") or {}).get(kk) for kk in ("text", "side", "toward", "lawn_edge", "near_tree", "passage_condition")}}
                                                        for e in res["events"] if e.get("kind") == "op_goal" and e.get("goal_type") == "object_move"],
                                              "added": res["added"]})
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
            if redo and out is None and rules["fulltext_fill"] and old.has(uid) and old.status_of(uid)["status"] == "technical_failure":      # ③: 技術失敗の発話を公開の原発話全文から補う
                st_json = props[b]["state"] if b in props else None
                rd = FT.read_utterance(u["text"], p, uid, b, cx["X"], spec, st_json)
                pol = FT.apply_policy(store, p, rd["events"])
                frow = {"utterance_id": uid, "round": rname, "person": p, "status_kept": "technical_failure", "conditional": rd["conditional"], "skipped": rd["skipped"], "events": []}
                for j, x in enumerate(pol):
                    e = copy.deepcopy(x["event"])
                    body = e if x["action"] != "hold" else {"kind": "held_record", "held_kind": e["kind"], "span": e.get("span"), "reason": x["reason"], "held_event": e, "acquired_by": FT.R2F,
                                                            "valid": e.get("valid")}
                    arow = {"event_id": f"{uid}#FT-{j + 1}", "utterance_id": uid, "person": p, "base_proposal_id": b, "seq": 2000 + j, "source": "manual", "extractor_version": FT.FULLTEXT_VERSION,
                            "records_version": store.version, "event": body}
                    ac = store.apply_event(arow)["class"]
                    t = e.get("target") or {}
                    frow["events"].append({"event_id": arow["event_id"], "kind": e["kind"], "goal_type": e.get("goal_type"), "item": t.get("item"), "scope": (t.get("scope") or {}).get("label") or ("site" if t.get("item") else None),
                                           "level": e.get("level"), "quantity": ({kk: e["quantity"].get(kk) for kk in ("value", "unit", "mode")} if e.get("quantity") else None), "span": e.get("span"),
                                           "action": x["action"], "reason": x["reason"], "class": ac, "established": x.get("established"), "other_scope": x.get("other_scope"),
                                           "fulltext": e.get("fulltext"), "object_id": t.get("object_id"), "acquired_by": FT.R2F})
                rec["fulltext"].append(frow)
            for j, a_ev in enumerate((artificial_events or {}).get(uid) or []):      # ④: 人工のイベント（実抽出のログには入れない）
                arow = {"event_id": f"{uid}#R3-{j + 1}", "utterance_id": uid, "person": a_ev.get("person", p), "base_proposal_id": b, "seq": 1000 + j, "source": "manual",
                        "extractor_version": "artificial", "records_version": store.version, "event": dict(copy.deepcopy(a_ev), acquired_by=I10.R3)}
                ac = store.apply_event(arow)["class"]
                rec["artificial"]["events"].append({"event_id": arow["event_id"], "round": rname, "person": arow["person"], "kind": a_ev.get("kind"), "class": ac, "acquired_by": I10.R3})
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
        for mo in meaning_overrides or []:
            if mo.get("at_round", 0) == k:
                c = store.set_meaning(mo["person"], mo["item"], mo["scope_key"], mo["mode"], I10.R3, note=mo.get("note"))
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
        sel, cands, meta, results, move_summary, named = None, None, None, {}, None, []
        want_select = select and (cand_provider is not None or not follow) and not (max_proposals is not None and n_prop >= max_proposals)
        if select_rounds is not None and k not in select_rounds:
            want_select = False
        if want_select:
            base_c = props[base_id]
            base_state = SW.State.from_json(base_c["state"])
            if cx.get("partial_info"):
                base_state = CG.add_variant_to_state(base_state, cx["scene"].spec, cfg["lawn_partial"].get("name", "large_slotsafe"))
            named = store.named_targets(base_id) if rules["dedup"] == "named_id" else []
            if cand_provider is not None:
                cands, meta = _call_provider(cand_provider, base_id, next_id, base_state, cx, named)
            elif named:
                cands, meta = MV10.generate_named(cx["scene"], base_state, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id, named)
            else:
                cands, meta = CG.generate(cx["scene"], base_state, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id)
            if cands:
                sf_used = (cx.get("surface") or surface) if rules["surface"] else None
                ev_use = surface_evaluator(ev, cx["scene"], sf_used) if rules["surface"] else ev
                if rules["surface"] and rec["surface"] is not None and not rec["surface"].get("used"):      # 実際に使った地表の定義（文脈から渡された場合を含む）を記録する
                    rec["surface"]["used"] = {"source": "context" if cx.get("surface") else "argument", "overlays": [{k_: o.get(k_) for k_ in ("id", "surface", "artificial", "basis")} for o in (sf_used or {}).get("overlays") or []],
                                              "norm_hi": (sf_used or {}).get("norm_hi")}
                og = store.op_goals_active(base_id)
                levels = store.levels_active()
                base_cand = next((c for c in cands if c["n_edits"] == 0), base_c)
                by = {c["cand_id"]: c for c in cands}
                extra, move_summary = None, None
                if rules["move"] != "off" or rules["op_priority"] != "off" or rules["cond_wish"] != "off":
                    mv_fn, move_summary = MV10.conditions10(cx["scene"], ev_use, base_cand, store, base_id, rules, {}, meaning_settings)
                    extra = mv_fn if extra_conditions is None else (lambda row, c, _a=mv_fn, _b=extra_conditions: list(_a(row, c)) + list(_b(row, c)))
                elif extra_conditions is not None:
                    extra = extra_conditions
                gstate = SW.State.from_json(given[next_id]["state"]) if follow else None
                given_key = CA.physical_key(gstate) if follow else None
                given_idk = MV10.identity_key(gstate, named) if (follow and named) else None
                sel = {}
                for mode in modes:
                    pms = {p: store.person_model(p, mode, base_id) for p in persons}
                    suff_applied = {}
                    for p, d in (suff_overrides or {}).items():
                        for key, val in d.items():
                            if key in pms[p]["suff"]:
                                suff_applied[f"{p}:{key[0]}|{key[1]}"] = {"from": pms[p]["suff"][key], "to": val}
                                pms[p]["suff"][key] = val
                    suff_ctx = suff_context(ev_use, props, pms, persons, meaning_settings) if rules["suff_map"] == "matched" else {}
                    r = S10.score10(ev_use, cands, pms, og, base_cand, sel_settings, levels=levels, rules=rules, base_id=base_id, meaning_settings=meaning_settings, extra_conditions=extra,
                                    named_ids=named, suff_ctx=suff_ctx)
                    results[mode] = r
                    top, bs = r["by_id"][r["chosen"]], r["by_id"].get(base_cand["cand_id"])
                    c = by[r["chosen"]]
                    same_phys = [x for x in r["rows"] if by[x["cand_id"]]["physical_key"] == given_key] if follow else []
                    presented = next((x for x in same_phys if (not named) or by[x["cand_id"]].get("identity_key") == given_idk), None) if follow else None
                    sel[mode] = {"chosen": r["chosen"], "chosen_physical_key": c["physical_key"], "chosen_identity_key": c.get("identity_key"), "ops": c["ops"], "ops_text": P3.ops_text(c["ops"]) if c["ops"] else "",
                                 "edit_class": MV10.class_of(base_cand, c, named), "features": P3._feat(c["features"]), "n_ties": r["n_ties"], "ties": r["ties"][:12], "decided_by": S10.decided_by10(r),
                                 "top": [_row_brief(x) for x in r["rows"][:5]],
                                 "weights": {p: m["weights"] for p, m in pms.items()}, "suff": {p: {f"{kk[0]}|{kk[1]}": v for kk, v in m["suff"].items()} for p, m in pms.items()},
                                 "suff_measure": {p: {f"{kk[0]}|{kk[1]}": v["measure"] for kk, v in (m.get("suff_measure") or {}).items()} for p, m in pms.items()},
                                 "suff_gathering_base": {f"{kk[0]}:{kk[1]}|{kk[2]}": v for kk, v in suff_ctx.items()} or None,
                                 "meaning": {p: {f"{kk[0]}|{kk[1]}": v for kk, v in (m.get("meaning") or {}).items()} for p, m in pms.items()},
                                 "U_chosen": {p: v["U"] for p, v in top["per_person"].items()}, "F_chosen": top["F"], "M_chosen": top["M"], "total_chosen": top["total"],
                                 "op_unmet_chosen": top["op_unmet"], "level_unmet_chosen": top.get("level_unmet", 0),
                                 "unmet_chosen": {"each": top["unmet_each"], "dedup": top["unmet_dedup"], "dedup_v9_key": top["unmet_dedup_v9_key"], "used": top["unmet_total"], "not_applicable": top["n_not_applicable"]},
                                 "conditions_at_choice": _conds_view(top["conditions"]), "per_person_chosen": _person_rows(top, persons),
                                 "base_row": None if bs is None else dict(_row_brief(bs), conditions=_conds_view(bs["conditions"]), per_person=_person_rows(bs, persons)),
                                 "same_as_presented": (c["physical_key"] == given_key) if follow else None,
                                 "same_identity_as_presented": (c.get("identity_key") == given_idk) if (follow and named) else None,
                                 "n_candidates_with_presented_physical_layout": len(same_phys) if follow else None,
                                 "presented_row": None if presented is None else dict(_row_brief(presented), cand_id=presented["cand_id"], per_person=_person_rows(presented, persons), conditions=_conds_view(presented["conditions"])),
                                 "suff_overrides_applied": suff_applied or None}
                    if row_hook is not None:
                        dg = row_hook(mode, r, cands, base_cand, ev_use, {"base_id": base_id, "next_id": next_id, "round": rname, "persons": persons, "given_key": given_key, "given_identity_key": given_idk,
                                                                           "named_ids": named, "store": store, "scene": cx["scene"], "pms": pms, "op_goals": og, "levels": levels})
                        if dg is not None:
                            sel[mode]["diagnostic"] = dg
        common = {"after_first_termination": after_term, "local_diagnosis_on_saved_history": bool(follow and after_term), "named_ids": named,
                  "move": None if move_summary is None else {"n_move_wishes": len(move_summary["move_wishes"]), "n_usable": move_summary["n_usable"], "n_conditional_moves": move_summary["n_conditional_moves"],
                                                             "targets": sorted({w.get("target_id") for w in move_summary["move_wishes"] if w.get("target_id")}),
                                                             "op_priorities": [{"person": x.get("person"), "priority": x["priority"], "add_scope": (x.get("add_scope") or {}).get("label"), "acquired_by": x.get("acquired_by"),
                                                                                "utterance_id": x.get("utterance_id")} for x in move_summary["op_priorities"]],
                                                             "cond_conditions": [{"person": x.get("person"), "item": x["item"], "scope_key": x["scope_key"], "measure": x.get("measure"), "applies_when": (x.get("applies_when") or {}).get("type"),
                                                                                  "object_id": (x.get("applies_when") or {}).get("object_id"), "utterance_ids": x.get("utterance_ids")} for x in move_summary["cond_conditions"]],
                                                             "counted": move_summary["counted"], "unsupported": move_summary["unsupported"]}}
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
                                  chosen={"cand_id": ch["chosen"], "ops": ch["ops"], "ops_text": ch["ops_text"]}, state_after=st_m.to_json(), physical_key_after=CA.physical_key(st_m),
                                  identity_key_after=MV10.identity_key(st_m, named) if named else None, **common))
        base_id = next_id
        n_prop += 1
    rec["event_log"] = log.to_json()
    rec["event_log_summary"] = {"n_utterances": len(log.utterances), "n_events": len(log.rows), "fingerprint": log.fingerprint(), "duplicate_applications_skipped": len(store.skipped),
                                "v6_log_fingerprint": old.fingerprint(), "same_as_v6_log": log.fingerprint() == old.fingerprint(),
                                "event_bodies_same_as_v6": [(r["utterance_id"], r["event_sha"]) for r in log.rows] == [(r["utterance_id"], r["event_sha"]) for r in old.rows if r["utterance_id"] in log.utterances],
                                "technical_failures_kept": sorted(uid for uid, h in log.utterances.items() if (h.get("interpretation") or {}).get("status") == "technical_failure"),
                                "note": "same_as_v6_log はログ全体の指紋（記録の版の名前を含む）。event_bodies_same_as_v6 は発話ごとのイベント本体のハッシュの列の一致。③と④の記録はこのログに入れていない"}
    rec["final_proposal_id"] = base_id
    rec["proposals"] = plist
    rec["records_export"] = {p: store.export_records(p) for p in persons}
    rec["cond_vs_unconditional"] = {p: store.cond_vs_unconditional(p) for p in persons}
    rec["elapsed_sec"] = round(time.time() - t0, 2)
    return rec
