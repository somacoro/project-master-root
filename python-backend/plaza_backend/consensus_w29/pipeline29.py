"""対話処理（pw-dev-v29）。consensus_w28/pipeline28.py から analysis/spatial_step2_pw_v29_gen.py で機械的に作った（直接は編集しない。旧版は変えていない）。

差: 解釈に interpret29、人物別記録に RecordStore29、採点と選択に live29（stage29・lam29 は呼ぶ側が必ず渡す）。再要求の判定に使う改善機会は carry20["opps29"] で受け取り、選択の記録に残す。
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
from ..consensus_w9 import surface9 as SF9
from ..consensus_w9.pipeline9 import _raw_rejected
from ..consensus_w10 import fulltext10 as FT
from ..consensus_w10 import interpret10 as I10
from ..consensus_w10 import move10 as MV10
from ..consensus_w10 import select10 as S10
from ..consensus_w10.pipeline10 import _call_provider, _conds_view, _person_rows, _row_brief, suff_context, surface_evaluator
from ..consensus_w10.rules10 import is_v9_equivalent
from ..consensus_w11.rules11 import is_v10_equivalent, v10_part
from ..consensus_w12 import PIPELINE12_VERSION
from ..consensus_w13 import conditions13 as CD13
from ..consensus_w13 import interpret13 as I13
from ..consensus_w13 import measures13 as M13
from ..consensus_w12 import interpret12 as I12
from ..consensus_w14 import apply14 as A14
from ..consensus_w14 import interpret14 as I14
from ..consensus_w15 import interpret15 as I15
from ..consensus_w18 import interpret18 as I18
from ..consensus_w19 import apply19 as A19
from ..consensus_w19 import interpret19 as I19
from ..consensus_w21 import interpret21 as I21  # noqa: F401
from ..consensus_w24 import interpret24 as I24  # noqa: F401
from ..consensus_w26 import interpret26 as I26
from ..consensus_w28 import interpret28 as I28
from ..consensus_w28 import select28 as SL28
from . import interpret29 as I29
from . import live29 as LV29
from .records29 import RecordStore29
from ..consensus_w19.records19 import RecordStore19
from ..consensus_w12 import conditions12 as CD12  # noqa: F401
from ..consensus_w12.rules12 import describe, is_v11_equivalent, rules12, v11_part
from ..consensus_w11.rules11 import is_v6_equivalent as _is_v6_11

PIPELINE26_VERSION = "pw-pipeline-v26"
PIPELINE28_VERSION = "pw-pipeline-v28"
PIPELINE29_VERSION = "pw-pipeline-v29"
PIPELINE24_VERSION = "pw-pipeline-v24"
PIPELINE21_VERSION = "pw-pipeline-v21"
PIPELINE20_VERSION = "pw-pipeline-v20"
PIPELINE19_VERSION = "pw-pipeline-v19"


class PlanMismatch20(EventLogError):
    """巡の計画・基準案・発話の参照の案の不一致（状態不一致として止める。黙って読み替えない）。"""
PIPELINE18_VERSION = "pw-pipeline-v18"
PIPELINE15_VERSION = "pw-pipeline-v15"
PIPELINE14_VERSION = "pw-pipeline-v14"
LOG_SOURCE15 = {"real_llm": "iprime_llm", "saved_real_llm": "iprime_llm", "mock": "iprime_mock", "saved_mock": "iprime_mock", "artificial": "structured_input"}
PIPELINE13_VERSION = "pw-pipeline-v13"


def by_cond18(r):
    """選んだ候補の達成条件（person・valid・met つき）。"""
    return r["by_id"][r["chosen"]].get("conditions") or []


class _Eval13(M13.Evaluator13):
    """候補に env_key があれば今の環境の鍵と照合し、違えば拒否する。env_key のない旧来の案（提示済みの案の写しなど）は、測定だけ行う。"""

    def __init__(self, base_ev, scene, surface_model=None, scopes=None):
        super().__init__(base_ev, scene, surface_model, scopes=scopes, strict_env=True)

    def _key(self, cand):
        if cand.get("env_key") is not None and cand["env_key"] != self.env_key:
            raise M13.StaleCandidate(f"候補の env_key {cand['env_key']} が、今の環境の鍵 {self.env_key} と違う")
        return cand.get("identity_key") or cand.get("physical_key") or cand["cand_id"]

    def value(self, cand, item, scope=None):
        """地表別の項目（surf_*）は、包む前の評価器が SurfaceEvaluator でなければ、ここで地表の計算から数える（evaluator12 と同じ扱い）。"""
        if item in SF9.SURFACE_ITEMS and not isinstance(self._ev, SF9.SurfaceEvaluator) and self.surface_model is not None:
            if scope is not None and scope.get("kind") not in (None, "site", "geographic"):
                return None
            self._key(cand)
            st = SW.State.from_json(cand["state"])
            lab = None if scope is None or scope.get("kind") in (None, "site") else scope["label"]
            a = self.surface_model.area(st, SF9.SURFACE_ITEMS[item], lab)
            return None if a is None else a["usable"]
        return super().value(cand, item, scope)

    def s_of(self, v, item):
        if item in SF9.SURFACE_ITEMS and not isinstance(self._ev, SF9.SurfaceEvaluator):
            hi = float(self._ev.norm["event_area"]["hi"])
            return float(min(1.0, max(0.0, v / hi))) if hi > 0 else 0.0
        return super().s_of(v, item)


EVENT_SOURCES = ("confirmed", "reinterpret", "reinterpret_round", "resume")


def is_v6_equivalent(rules):
    from ..consensus_w12.rules12 import RULES12_NEW
    return all(rules[k] == v for k, v in RULES12_NEW.items()) and _is_v6_11(v11_part(rules))


def run_support29(inp, rules=None, raw_outputs=None, event_source="confirmed", reinterpret_round=None, cand_provider=None, select=True, fast=True,
                  meaning_settings=None, artificial_events=None, meaning_overrides=None, extra_conditions=None, modes=None, context_provider=None, select_rounds=None,
                  suff_overrides=None, row_hook=None, select_settings=None, surface=None, rules13=None, rules14=None, rules15=None, rules15r=None, failures=None, iprime_version=None, output_origin="saved_real_llm", rules18=None, rules18r=None, origin_by_utterance=None, ignore_internal_termination=False, rules19=None, apply_probe19=False, rules19r=None, round_plan20=None, strict_base20=False, carry20=None, rules21=None, rules23=None, rules26=None, rules28=None, selection_rule=None, stage29=None, lam29=None, n_proc29=1, sink29=None):
    R4.validate_support_input4(inp)
    if rules26 is None or selection_rule not in SL28.RULES:
        raise ValueError("rules26・selection_rule を明示する")
    I28.rules_of28(rules28)
    if stage29 not in LV29.SL.STAGES or lam29 is None:
        raise ValueError("stage29・lam29 を明示する")
    if event_source not in EVENT_SOURCES:
        raise ValueError(event_source)
    rules = rules12(**(rules or {}))
    t0 = time.time()
    cfg, spec = inp["settings_public"], inp["scene_public"]
    persons = cfg.get("persons") or sorted({u["person"] for u in inp["utterances"]})
    compat = is_v6_equivalent(rules) and not artificial_events and not meaning_overrides
    store = RecordStore29(persons, cfg.get("store"), compat_v6=compat, cascade=rules["withdraw_cascade"], rules13=rules13, rules15r=rules15r, rules18r=rules18r, rules19r=rules19r)
    origin_by_utterance = origin_by_utterance or {}
    for o18 in origin_by_utterance.values():
        if o18 not in LOG_SOURCE15:
            raise ValueError(f"origin_by_utterance {o18!r}")
    if output_origin not in LOG_SOURCE15:
        raise ValueError(f"output_origin {output_origin!r}")
    failures = failures or {}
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
    plan20 = None
    if round_plan20 is not None:                          # v20: 巡の計画（巡 → 提案試行の ID・区分・基準案）
        plan20 = {x["round"]: x for x in round_plan20}
        if len(plan20) != len(round_plan20):
            raise PlanMismatch20("round_plan20: 同じ巡が 2 回ある")
        for rn in plan20:
            if rn not in rounds:
                rounds[rn] = []
                order.append(rn)
        order.sort(key=lambda s: int(s[5:]))
        if [rn for rn in order if rn not in plan20]:
            raise PlanMismatch20(f"round_plan20: 計画にない巡の発話がある {[rn for rn in order if rn not in plan20]}")
        if [int(rn[5:]) for rn in order] != list(range(len(order))):
            raise PlanMismatch20(f"round_plan20: 巡が 0 から連続していない {order}")
        kinds20 = [plan20[rn]["kind"] for rn in order]
        if any(x not in ("follow", "no_layout", "select") for x in kinds20) or kinds20.count("select") > 1 or ("select" in kinds20 and kinds20[-1] != "select"):
            raise PlanMismatch20(f"round_plan20: 区分の並びが不正 {kinds20}")
        for rn in order:
            x = plan20[rn]
            if x["kind"] == "follow" and x["attempt_id"] not in given:
                raise PlanMismatch20(f"round_plan20: {rn} の有効案 {x['attempt_id']} が提示済みの案にない")
            if x["kind"] != "follow" and x["attempt_id"] in given:
                raise PlanMismatch20(f"round_plan20: {rn} の試行 {x['attempt_id']} は配置のない試行・今回の選択なのに、提示済みの有効案にある")
        if sorted(given) != sorted(plan20[rn]["attempt_id"] for rn in order if plan20[rn]["kind"] == "follow"):
            raise PlanMismatch20("round_plan20: 提示済みの有効案と、計画の follow の試行が一対一に対応しない")
    carry_unmet20 = (carry20 or {}).get("unmet_expired") or {}
    plist = []
    rec = {"version": PIPELINE29_VERSION, "pipeline28_version": PIPELINE28_VERSION, "stage29": stage29, "lambda29": lam29, "pipeline26_version": PIPELINE26_VERSION, "rules28": I28.rules_of28(rules28), "selection_rule": selection_rule, "pipeline24_version": PIPELINE24_VERSION, "rules26": I26.rules_of(rules26), "pipeline21_version": PIPELINE21_VERSION, "pipeline20_version": PIPELINE20_VERSION, "rules21": dict(rules21 or {}), "pipeline19_version": PIPELINE19_VERSION, "round_plan20": round_plan20, "strict_base20": strict_base20, "pipeline18_version": PIPELINE18_VERSION, "rules19": dict(I19.RULES19_DEFAULT, **(rules19 or {})), "rules19r": dict(store.r19), "apply_version": A19.APPLY19_VERSION, "pipeline15_version": PIPELINE15_VERSION, "rules18": dict(I18.RULES18_DEFAULT, **{k: (sorted(v) if isinstance(v, (set, frozenset)) else v) for k, v in (rules18 or {}).items()}), "rules18r": dict(store.r18), "origin_by_utterance": dict(origin_by_utterance), "pipeline14_version": PIPELINE14_VERSION, "rules15": dict(I15.RULES15_DEFAULT, **(rules15 or {})), "rules15r": dict(store.r15), "iprime_version": iprime_version, "output_origin": output_origin, "failures_given": sorted(failures), "pipeline13_version": PIPELINE13_VERSION, "rules14": dict(I14.RULES14_DEFAULT, **(rules14 or {})), "pipeline12_version": PIPELINE12_VERSION, "rules": describe(rules), "event_source": event_source, "reinterpret_round": reinterpret_round, "input_fingerprint": B.fingerprint(inp),
           "persons": persons, "apply_mode": apply_mode, "rounds": [], "terminated": None, "first_termination": None, "artificial": {"events": [], "meanings": []}, "fulltext": [],
           "interpretation": [], "v6_equivalent_rules": compat, "v9_equivalent_rules": is_v9_equivalent(v10_part(v11_part(rules))), "v10_equivalent_rules": is_v10_equivalent(v11_part(rules)), "v11_equivalent_rules": is_v11_equivalent(rules), "select_settings": dict(select_settings or {}),
           "surface": None if not rules["surface"] else {"overlays": [{k: o.get(k) for k in ("id", "surface", "artificial", "basis")} for o in (surface or {}).get("overlays") or []],
                                                         "norm_hi": (surface or {}).get("norm_hi")}}
    texts_by_person = {p: [] for p in persons}
    base_id, n_prop, first_term = "P000", 0, None
    for i, rname in enumerate(order):
        k = int(rname[5:])
        next_id = plan20[rname]["attempt_id"] if plan20 is not None else f"P{i + 1:03d}"
        if plan20 is not None and plan20[rname].get("base_id") not in (None, base_id):
            raise PlanMismatch20(f"{rname}: 計画の基準案 {plan20[rname].get('base_id')} と、処理の基準案 {base_id} が違う")
        if strict_base20:
            bad20 = [u["utterance_id"] for u in rounds[rname] if u.get("base_proposal_id") != base_id]
            if bad20:
                raise PlanMismatch20(f"{rname}: 発話の参照の案が処理の基準案 {base_id} と違う {bad20}")
        cx = context_provider(plist) if context_provider is not None else CX7.build_context7(spec, cfg, plist, fast=fast)
        ev, props = cx["ev"], cx["props"]
        n_log = len(store.change_log)
        ulog, by_person, cls_by_event, interp = [], {p: [] for p in persons}, {}, {p: {} for p in persons}
        texts_round, rawrej = {p: {} for p in persons}, {p: {} for p in persons}
        for u in rounds[rname]:
            uid, p = u["utterance_id"], u["person"]
            b = u.get("base_proposal_id") or base_id
            uu = {"utterance_id": uid, "person": p, "text": u["text"], "base_proposal_id": b}
            resumed = event_source == "resume" and old.has(uid)        # 保存と再開: 確定済みの発話は解釈し直さない（技術失敗の発話の原発話全文の補いは、再生のたびに同じ規則で作り直す）
            redo = event_source in ("reinterpret", "resume") or (event_source == "reinterpret_round" and k == reinterpret_round)
            out = raw_outputs.get(uid) if (redo and not resumed) else None
            fail15 = failures.get(uid) if (redo and not resumed) else None
            if fail15 is not None:
                if out is not None:
                    raise EventLogError(f"{uid}: 技術失敗と応答の両方が渡された")
                log.fail(uu, "iprime_llm" if output_origin in ("real_llm", "saved_real_llm") else "iprime_mock", fail15.get("kind") or "technical_failure", fail15.get("detail"))
                rows = []
                how = "technical_failure_v15"
                rec["interpretation"].append({"utterance_id": uid, "round": rname, "how": how, "failure": {kk: fail15.get(kk) for kk in ("kind", "detail", "status")}, "counted_as_llm_success": False})
            elif redo and out is not None:
                res = I29.interpret29(out, uu, cx["X"], cx["vocab"], cx["order"], rules28=rules28, rules26=rules26, rules23=rules23, rules21=rules21, source_label=f"{iprime_version or I3.IPRIME3_VERSION}(iprime_llm)", rules=rules, scene_spec=cx["scene"].spec, rules13=rules13, rules14=rules14,
                                      rules15=rules15, rules18=rules18, rules19=rules19, iprime_version=iprime_version, output_origin=origin_by_utterance.get(uid, output_origin),
                                      base_values=I13.BaseValues(cx["scene"].spec, cx["X"].geo, {pid_: pr_["state"] for pid_, pr_ in props.items()}))
                rows, _ = log.confirm5(uu, res["events"], LOG_SOURCE15[origin_by_utterance.get(uid, output_origin)], iprime_version or I3.IPRIME3_VERSION, store.version, res["validation"])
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
                                              "added": res["added"], "added21": res.get("added21") or [], "converted23": res.get("converted23") or [], "normalized26": res.get("normalized26") or [], "receiver28": res.get("receiver28"), "receiver29": res.get("receiver29")})
            elif old.has(uid):
                old.check_utterance(uu)
                log.utterances[uid] = copy.deepcopy(old.utterances[uid])
                rows = old.events_for(uid)
                log.rows.extend(copy.deepcopy(rows))
                failed = old.status_of(uid)["status"] == "technical_failure"
                how = "technical_failure_no_events" if failed else ("technical_failure_no_saved_output" if (redo and not resumed) else "replayed_confirmed")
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
            if redo and out is None and rules["fulltext_fill"] and (fail15 is not None or (old.has(uid) and old.status_of(uid)["status"] == "technical_failure")):      # ③: 技術失敗の発話を公開の原発話全文から補う
                st_json = props[b]["state"] if b in props else None
                rd = FT.read_utterance(u["text"], p, uid, b, cx["X"], spec, st_json)
                pol = FT.apply_policy(store, p, rd["events"])
                frow = {"utterance_id": uid, "round": rname, "person": p, "status_kept": "technical_failure", "counted_as_llm_success": False, "failure_v15": fail15 is not None, "conditional": rd["conditional"], "skipped": rd["skipped"], "events": []}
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
                if rules["add_place"] != "off":                          # ③: 範囲への追加の依頼も原発話全文から読む（別の記録）
                    for j2, pe in enumerate(I12.place_goal_events([u["text"]], uu, cx["X"], I10.R2F, spec, st_json)):
                        prow = {"event_id": f"{uid}#FTP-{j2 + 1}", "utterance_id": uid, "person": p, "base_proposal_id": b, "seq": 2500 + j2, "source": "manual", "extractor_version": I12.INTERPRET12_VERSION,
                                "records_version": store.version, "event": pe}
                        pc = store.apply_event(prow)["class"]
                        frow["events"].append({"event_id": prow["event_id"], "kind": "place_goal", "item": "seats", "scope": pe["scope_label"], "span": pe["span"], "action": "apply", "class": pc, "cond": pe["cond"], "acquired_by": I10.R2F,
                                               "reason": "範囲への追加の依頼（操作）。条件の語と同じ文にあるかは cond に記録し、評価の読みは規則 add_place で切り替える"})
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
                "termination_basis": term, "records_detail26": {p: I26.store_copy(store, p) for p in persons}, "all_explicit_accept_of_base": term["terminate"], "records_after": {p: store.snapshot3(p) for p in persons},
                "effective_this_turn": {p: store.effective(p, base_id) for p in persons}, "round_plan20_row": None if plan20 is None else dict(plan20[rname])}
        if term["terminate"] and first_term is None:
            first_term = {"proposal_id": base_id, "round": rname, "variant": rules["accept"]}
            rec["first_termination"] = first_term
        after_term = first_term is not None
        follow = next_id in given
        stop = None
        if term["terminate"] and not follow and ignore_internal_termination:
            head["internal_termination18"] = {"would_terminate": True, "reason": "all_explicit_accept", "ignored": True, "statuses": term["statuses"],
                                              "note": "I′ の解釈に基づく内部の終了判定。共通の終了基準（公開の明示反応）を使う実行では、この判定だけで止めない（記録だけ）"}
        elif not follow:
            head["internal_termination18"] = {"would_terminate": bool(term["terminate"]), "ignored": False, "statuses": term["statuses"]}
        if plan20 is not None and plan20[rname]["kind"] == "no_layout":          # v20: 配置のない試行の巡（記録だけ。基準案は変えない）
            rec["rounds"].append(dict(head, next=None, no_layout_attempt20=next_id, after_first_termination=after_term))
            continue
        if term["terminate"] and not follow and not ignore_internal_termination:
            stop = "all_explicit_accept"
        elif max_proposals is not None and n_prop >= max_proposals and not follow:
            stop = "max_proposals"
        if stop:
            rec["rounds"].append(dict(head, next=None, terminated=stop, after_first_termination=after_term))
            rec["terminated"] = {"reason": stop, "proposal_id": base_id, "round": rname, "n_proposals": n_prop}
            break
        sel, cands, meta, results, move_summary, named = None, None, None, {}, None, []
        enum_base19 = None
        want_select = select and (cand_provider is not None or not follow) and not (max_proposals is not None and n_prop >= max_proposals)
        if select_rounds is not None and k not in select_rounds:
            want_select = False
        if want_select:
            base_c = props[base_id]
            base_state = SW.State.from_json(base_c["state"])
            if cx.get("partial_info"):
                base_state = CG.add_variant_to_state(base_state, cx["scene"].spec, cfg["lawn_partial"].get("name", "large_slotsafe"))
            named = store.named_targets(base_id, base_state) if rules["dedup"] == "named_id" else []
            if cand_provider is not None:
                cands, meta = _call_provider(cand_provider, base_id, next_id, base_state, cx, named)
                enum_base19 = meta.pop("enum_base_state19", None) if isinstance(meta, dict) else None
            elif named:
                cands, meta = MV10.generate_named(cx["scene"], base_state, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id, named)
            else:
                cands, meta = CG.generate(cx["scene"], base_state, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id)
            if cands:
                sf_used = (cx.get("surface") or surface) if rules["surface"] else None
                ev_use = surface_evaluator(ev, cx["scene"], sf_used) if rules["surface"] else ev
                if rules["object_items"]:                              # v12: 新しい項目の値を数える評価器で包む（既存の項目の値は変えない）
                    ev_use = _Eval13(ev_use, cx["scene"], SF9.SurfaceModel(cx["scene"], annotations=(sf_used or {}).get("annotations"), overlays=(sf_used or {}).get("overlays"), scopes=I26.scopes26(ev.rv.scopes, cx["scene"], rules26)), scopes=I26.scopes26(ev.rv.scopes, cx["scene"], rules26))
                if rules["surface"] and rec["surface"] is not None and not rec["surface"].get("used"):      # 実際に使った地表の定義（文脈から渡された場合を含む）を記録する
                    rec["surface"]["used"] = {"source": "context" if cx.get("surface") else "argument", "overlays": [{k_: o.get(k_) for k_ in ("id", "surface", "artificial", "basis")} for o in (sf_used or {}).get("overlays") or []],
                                              "norm_hi": (sf_used or {}).get("norm_hi")}
                og = store.op_goals_active(base_id)
                levels = store.levels_active()
                base_cand = next((c for c in cands if c["n_edits"] == 0), base_c)
                by = {c["cand_id"]: c for c in cands}
                extra, move_summary = None, None
                if rules["move"] != "off" or rules["op_priority"] != "off" or rules["cond_wish"] != "off" or rules["add_place"] != "off" or rules["path"] != "off":
                    mv_fn, move_summary = CD13.conditions13(cx["scene"], ev_use, base_cand, store, base_id, rules, {}, meaning_settings, cx)
                    extra = mv_fn if extra_conditions is None else (lambda row, c, _a=mv_fn, _b=extra_conditions: list(_a(row, c)) + list(_b(row, c)))
                elif extra_conditions is not None:
                    extra = extra_conditions
                gstate = SW.State.from_json(given[next_id]["state"]) if follow else None
                given_key = CA.physical_key(gstate) if follow else None
                given_idk = MV10.identity_key(gstate, named) if (follow and named) else None
                sel = {}
                for mode in modes:
                    pms = {p: store.person_model(p, mode, base_id) for p in persons}
                    rec.setdefault("weights_status", []).append({"round": rname, "base": base_id, "mode": mode, "status": {p: pms[p].get("weights_status") for p in persons}, "K": {p: (pms[p].get("budget") or {}).get("K") for p in persons},
                                                                 "grid_hypotheses": {p: (pms[p].get("budget") or {}).get("grid_hypotheses") for p in persons}})
                    na14 = [p for p in persons if mode in ("B", "Bplus") and pms[p].get("weights_status") == "no_hypothesis"]
                    suff_applied = {}
                    for p, d in (suff_overrides or {}).items():
                        for key, val in d.items():
                            if key in pms[p]["suff"]:
                                suff_applied[f"{p}:{key[0]}|{key[1]}"] = {"from": pms[p]["suff"][key], "to": val}
                                pms[p]["suff"][key] = val
                    suff_ctx = suff_context(ev_use, props, pms, persons, meaning_settings) if rules["suff_map"] == "matched" else {}
                    r = LV29.choose29(ev_use, cands, pms, og, base_cand, sel_settings, store=store, persons=persons, base_id=base_id, next_id=next_id, props=props, texts={u_["utterance_id"]: u_["text"] for u_ in inp["utterances"]}, extra=extra,
                                    named_ids=named, opps=(carry20 or {}).get("opps29") or {}, stage=stage29, lam=lam29, meaning_settings=meaning_settings, n_proc=n_proc29, sink=sink29)
                    results[mode] = r
                    top, bs = r["by_id"][r["chosen"]], r["by_id"].get(base_cand["cand_id"])
                    c = by[r["chosen"]]
                    same_phys = [x for x in r["rows"] if by[x["cand_id"]]["physical_key"] == given_key] if follow else []
                    presented = next((x for x in same_phys if (not named) or by[x["cand_id"]].get("identity_key") == given_idk), None) if follow else None
                    sel[mode] = {"chosen": r["chosen"], "selection_rule": r["selection_rule"], "v29": r["v29"], "chosen_physical_key": c["physical_key"], "chosen_identity_key": c.get("identity_key"), "ops": c["ops"], "ops_text": P3.ops_text(c["ops"]) if c["ops"] else "",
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
                    if r["status29"] not in ("ok", "method_not_applicable"):
                        sel[mode].update(status29=r["status29"])
                    if na14 or r["status29"] == "method_not_applicable":
                        sel[mode].update(status="not_applicable", not_applicable_persons=sorted(set(na14) | set(r["v29"]["not_applicable_persons"])) if r["status29"] == "method_not_applicable" else [], not_applicable_note="格子の仮説が 0 の人物（K≥11）。その人物の効用は全候補で 0 になるので、通常の比較に数えない")
                    if row_hook is not None:
                        dg = row_hook(mode, r, cands, base_cand, ev_use, {"base_id": base_id, "next_id": next_id, "round": rname, "persons": persons, "given_key": given_key, "given_identity_key": given_idk,
                                                                           "named_ids": named, "store": store, "scene": cx["scene"], "pms": pms, "op_goals": og, "levels": levels})
                        if dg is not None:
                            sel[mode]["diagnostic"] = dg
        if apply_probe19 and sel:
            for mode in modes:
                _st19, _al19, _chk19 = A19.apply_chosen19(cx["scene"], props[base_id]["state"], by[sel[mode]["chosen"]], [p_["state"] for p_ in props.values()], named, enum_base=enum_base19)
                sel[mode]["apply_probe19"] = dict(_chk19, n_ops=len(by[sel[mode]["chosen"]]["ops"]), applied_all=bool(_st19 is not None and all(l["result"] == "applied" for l in _al19)))
        common = {"after_first_termination": after_term, "local_diagnosis_on_saved_history": bool(follow and after_term), "named_ids": named,
                  "move": None if move_summary is None else {"n_move_wishes": len(move_summary["move_wishes"]), "n_usable": move_summary["n_usable"], "n_conditional_moves": move_summary["n_conditional_moves"],
                                                             "targets": sorted({w.get("target_id") for w in move_summary["move_wishes"] if w.get("target_id")}),
                                                             "op_priorities": [{"person": x.get("person"), "priority": x["priority"], "add_scope": (x.get("add_scope") or {}).get("label"), "acquired_by": x.get("acquired_by"),
                                                                                "utterance_id": x.get("utterance_id")} for x in move_summary["op_priorities"]],
                                                             "cond_conditions": [{"person": x.get("person"), "item": x["item"], "scope_key": x["scope_key"], "measure": x.get("measure"), "applies_when": (x.get("applies_when") or {}).get("type"),
                                                                                  "object_id": (x.get("applies_when") or {}).get("object_id"), "utterance_ids": x.get("utterance_ids")} for x in move_summary["cond_conditions"]],
                                                             "counted": move_summary["counted"], "unsupported": move_summary["unsupported"], "place_goals": move_summary.get("place_goals"), "not_applied": move_summary.get("not_applied"),
                                                             "counted11": move_summary.get("counted11") or move_summary.get("counted12"), "place_goals_held": move_summary.get("place_goals_held"), "path_base": move_summary.get("path_base")}}
        if follow:
            g = given[next_id]
            for e20 in carry_unmet20.get(next_id) or []:              # v20: 前の呼び出しで書いた、今回だけの依頼の未達の記録を戻す
                if e20.get("person") in store.p:
                    store.p[e20["person"]].lists["unmet_op_expired18"].append({k_: v_ for k_, v_ in e20.items() if k_ != "person"})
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
        if ch.get("status") == "not_applicable":
            rec["rounds"].append(dict(head, next=None, terminated="method_not_applicable", selection=sel, candidates={"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "meta": meta}, **common))
            rec["terminated"] = {"reason": "method_not_applicable", "proposal_id": base_id, "round": rname, "n_proposals": n_prop, "persons": ch.get("not_applicable_persons")}
            break
        if ch.get("status29"):                                       # v29: 幾何を守る候補がない・明示必須を満たす候補がない・必須を測れない時は、配置を出さない（妥協案は記録の試算だけ）
            rec["rounds"].append(dict(head, next=None, terminated=ch["status29"], selection=sel, candidates={"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "meta": meta}, **common))
            rec["terminated"] = {"reason": ch["status29"], "proposal_id": base_id, "round": rname, "n_proposals": n_prop}
            break
        st_m, alog, apply_check = A19.apply_chosen19(cx["scene"], props[base_id]["state"], by[ch["chosen"]], [p_["state"] for p_ in props.values()], named, enum_base=enum_base19)
        if st_m is None:
            rec["rounds"].append(dict(head, next=None, terminated="apply_failed", apply_check=apply_check, selection=sel, candidates={"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "meta": meta},
                                      chosen={"cand_id": ch["chosen"], "ops": ch["ops"], "ops_text": ch["ops_text"]}, apply_log=alog, **common))
            rec["terminated"] = {"reason": "apply_failed", "proposal_id": base_id, "round": rname, "n_proposals": n_prop, "detail": apply_check}
            break
        n_log20 = {p_: len(store.p[p_].lists["unmet_op_expired18"]) for p_ in persons}
        n_exp18 = store.note_unmet_ops18(by_cond18(results[apply_mode]), base_id, next_id, rname) if apply_mode in results else 0     # v20: 新しい案を実際に適用した時だけ
        rec["unmet_expired20"] = {"attempt_id": next_id, "n": n_exp18, "rows": [dict(e_, person=p_) for p_ in persons for e_ in store.p[p_].lists["unmet_op_expired18"][n_log20[p_]:]]}
        plist.append({"proposal_id": next_id, "state": st_m.to_json(), "base_proposal_id": base_id, "env_key": apply_check.get("env_key"), "state_key14": apply_check.get("state_key")})
        rec["rounds"].append(dict(head, next=next_id, adopted_given_proposal=False, candidates={"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "meta": meta}, selection=sel,
                                  modes_agree=len({sel[m]["chosen"] for m in modes}) == 1, applied_all=all(l["result"] == "applied" for l in alog), apply_check=apply_check,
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
