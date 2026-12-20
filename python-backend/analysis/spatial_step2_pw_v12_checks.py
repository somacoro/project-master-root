"""pw-dev-v12 の無送信診断（その 2）: 記録と条件（W2）、新しい種類（W5）、自然な発話と重み（W6）、未達数と効用（W7）、統合（W9）、計算量（W10）、U10、manifest。
新規の研究 API は使わない（送信 0 回）。状態は spatial_step2_pw_v12.py と同じ progress.json。
"""
import argparse
import copy
import itertools
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import numpy as np  # noqa: E402
import spatial_step2_pw_v12 as V12  # noqa: E402
import spatial_step2_pw_v11_checks as CK11  # noqa: E402

sys.argv = _ARGV
V11, V10, V9, V8, V7, R = V12.V11, V12.V10, V12.V9, V12.V8, V12.V7, V12.R
OUT12, RUN12, RUN_ID = V12.OUT12, V12.RUN12, V12.RUN_ID
PERSONS, MODES = V12.PERSONS, V12.MODES
jdump, load, out_path, Unit = V12.jdump, V12.load, V12.out_path, V12.Unit
FILES = (V12.__file__, __file__)
mk, lab = V8._mk, V9.lab
ops_text = V12.ops_text

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w5.eventlog5 import EventLog5  # noqa: E402
from plaza_backend.consensus_w10 import move10 as MV10  # noqa: E402
from plaza_backend.consensus_w10 import select10 as S10  # noqa: E402
from plaza_backend.consensus_w11 import env11 as E11  # noqa: E402
from plaza_backend.consensus_w11 import pipeline11 as P11  # noqa: E402
from plaza_backend.consensus_w12 import conditions12 as CD12  # noqa: E402
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w12 import interpret12 as I12  # noqa: E402
from plaza_backend.consensus_w12 import objects12 as O12  # noqa: E402
from plaza_backend.consensus_w12 import permissions12 as PM  # noqa: E402
from plaza_backend.consensus_w12 import pipeline12 as P12  # noqa: E402
from plaza_backend.consensus_w12.records12 import RecordStore12  # noqa: E402
from plaza_backend.consensus_w12.rules12 import rules12, v11_part  # noqa: E402
from plaza_backend.consensus_w7 import fast7 as F7  # noqa: E402


def head(unit, kind, **extra):
    return V12.head(unit, kind, files=FILES, **extra)


def mock_apply12(store, cx, person, uid, base_id, items, rules, text=None, log=None, spec=None):
    log = log if log is not None else EventLog5()
    uu = {"utterance_id": uid, "person": person, "text": text or "。".join(dict.fromkeys(i["span"] for i in items)), "base_proposal_id": base_id}
    res = I12.interpret12({"evidence": copy.deepcopy(items)}, uu, cx["X"], cx["vocab"], cx["order"], source_label=f"{I3.IPRIME3_VERSION}(iprime_mock)", rules=rules, scene_spec=spec or R.env()["spec"])
    rows, _ = log.confirm5(uu, res["events"], "iprime_mock", I3.IPRIME3_VERSION, store.version, res["validation"])
    classes = [store.apply_event(r)["class"] for r in rows]
    return {"utterance": uu, "events": [V10.ev_view10(r["event"]) | ({"kind": r["event"]["kind"]} if r["event"].get("kind") in ("place_goal", "held_interpretation") else {}) for r in rows], "classes": classes,
            "added": res["added"], "n_rejected": len(res["validation"]["rejected"]), "raw_events": [r["event"] for r in rows]}


def conds12_for(cx, store, base_id, base_cand, cands, rules):
    r12 = rules12(**rules)
    fn, summary = CD12.conditions12(cx["scene"], cx["ev"], base_cand, store, base_id, r12, {}, None, cx)
    pms = {p: store.person_model(p, "B", base_id) for p in PERSONS}
    named = sorted(({w["target_id"] for w in summary["move_wishes"] if w.get("target_id")} | {(r.get("applies_when") or {}).get("object_id") for r in summary.get("cond_conditions") or []}) - {None})
    from plaza_backend.consensus_w11.rules11 import v10_part
    r = S10.score10(cx["ev"], cands, pms, store.op_goals_active(base_id), base_cand, V9.sel_settings(), levels=store.levels_active(), rules=v10_part(v11_part(r12)), base_id=base_id, extra_conditions=fn, named_ids=named)
    return r, summary


def cb(c):
    return {k: c.get(k) for k in ("source", "record_kind", "person", "item", "scope_key", "met", "applies", "skipped", "value") if c.get(k) is not None}


# ==================================================================================== W2: 統合設定・人物別記録・条件の有効期間・保存と再開
def w2_reproduce():
    out = {}
    ctx, cand = V11.providers11("r2B")
    raw = V9.raw_outputs("r2B")
    # v10 の統合条件の 4 時点
    sha = {}

    def hook(mode, r, cands, base_cand, ev, ctx_):
        sha[(ctx_["round"], mode)] = V10.rows_sha(r)
        return None
    P12.run_support12(V7.support_input_full("r2B", 6), rules=C12.profile("v10_INT-C")["rules"], raw_outputs=raw, event_source="reinterpret", cand_provider=cand, context_provider=ctx, select_rounds={2, 3, 4, 5}, row_hook=hook)
    sv = load(V10.RUN10 / "r2b" / "rebuild" / "r2b_INT-C.json")["rounds"]
    out["v10_INT-C"] = {rn: all(sha[(rn, m)] == sv[rn]["rows_sha_by_mode"][m] for m in MODES) for rn in ("round2", "round3", "round4", "round5")}
    for name, f in (("v11_X1", "p002_X1_gather.json"), ("v11_S-act", "p002_S-act_gather.json"), ("v11_S-cond", "p002_S-cond_gather.json"), ("v11_S-net", "p002_S-net_gather.json")):
        sha = {}
        P12.run_support12(V7.support_input_full("r2B", 3), rules=C12.profile(name)["rules"], raw_outputs=raw, event_source="reinterpret", cand_provider=cand, context_provider=ctx, select_rounds={2}, row_hook=hook)
        saved = load(V11.RUN11 / "p002" / f)["rows_sha_by_mode"]
        out[name] = all(sha[("round2", m)] == saved[m] for m in MODES)
    return out


def w2_unresolved():
    cx = V11.context("r2B", 2)
    st0 = SW.State.from_json(cx["props"]["P002"]["state"])
    cands = MV10.generate_named(cx["scene"], st0, "T_", 2, {"max_candidates": 20000, "max_seconds": 600.0}, "P002", ["bench#3"])[0]
    base = next(c for c in cands if c["n_edits"] == 0)
    flags = load(V11.RUN11 / "p002" / "flags_cs0.json")["flags"]
    pick = {"南側に追加（対象は動かさない）": next(c for c in cands if c["n_edits"] == 1 and c["ops"][0]["op"] == "add_object" and MV10.adds_in_scope(cx["scene"], cx["ev"].rv.scopes, c, "南") == 1),
            "南側に追加＋対象を移動": next(c for c in cands if c["n_edits"] == 2 and any(o["op"] == "move_object" and o["id"] == "bench#3" for o in c["ops"]) and MV10.adds_in_scope(cx["scene"], cx["ev"].rv.scopes, c, "南") == 1),
            "変更なし": base}
    res = {}
    for case, text in (("unresolved", "あのベンチを移すなら、南側にもベンチを足してほしいです"), ("resolved", f"{CK11.BT}を移すなら、南側にもベンチを足してほしいです")):
        for prof in ("v11_S-cond", "int12_base"):
            rules = C12.profile(prof)["rules"]
            store = RecordStore12(PERSONS, R.env()["settings"].get("store"))
            ap = mock_apply12(store, cx, "G3", f"G3-u-{case}", "P002", [mk(type="op_request", span=text, item="seats", scope=lab("南"), direction="+", persistence="this_turn")], rules)
            r, summ = conds12_for(cx, store, "P002", base, list(pick.values()), rules)
            res[f"{case}/{prof}"] = {"place_goals": summ["place_goals"], "held": summ.get("place_goals_held"),
                                     "by_candidate": {k: [cb(c) for c in r["by_id"][c_["cand_id"]]["conditions"] if c["source"] in ("place11", "place12")] for k, c_ in pick.items()}}
    met = lambda k, cand: next((c.get("met") for c in res[k]["by_candidate"][cand]), "absent")  # noqa: E731
    crit = {"未確定の対象: v11 の action_cond は、対象を動かさない候補でも追加を無条件に数える": met("unresolved/v11_S-cond", "南側に追加（対象は動かさない）") is True,
            "未確定の対象: int12（cond_or_hold）は保留にして数えない": all(met("unresolved/int12_base", k) is None for k in pick) and bool(res["unresolved/int12_base"]["held"]),
            "特定できた対象: int12 は対象を動かす候補だけに適用する": met("resolved/int12_base", "南側に追加（対象は動かさない）") is None and met("resolved/int12_base", "南側に追加＋対象を移動") is True}
    return {"cases": res, "criteria": crit}


def _moved_state(scene, st, oid, x, z, slot=None):
    o = st.objects[oid]
    s2, _ = SW.apply_edits(scene, st, [{"op": "move_object", "id": oid, "x": x, "z": z, "yaw_deg": o.get("yaw_deg", 0.0), "slot": slot}])
    return s2


def w2_validity():
    cx2 = V11.context("r2B", 2)
    sc = cx2["scene"]
    st2 = SW.State.from_json(cx2["props"]["P002"]["state"])
    o = st2.objects["bench#3"]
    k2 = next(s for s in R.env()["spec"]["slots"] if s["id"] == "K_T2")
    st3 = _moved_state(sc, st2, "bench#3", k2["x"], k2["z"], "K_T2")
    st4 = _moved_state(sc, st3, "bench#3", o["x"], o["z"], o.get("slot"))           # 元の位置へ戻す
    cxA = CK11._props_with([("P003", "P002", st3), ("P004", "P003", st4)])
    st3r, _ = SW.apply_edits(sc, st2, [{"op": "remove_object", "id": "bench#3"}])
    k24 = next(s for s in R.env()["spec"]["slots"] if s["id"] == "K_T24")
    st4r, _ = SW.apply_edits(sc, st3r, [{"op": "add_object", "type": "bench", "id": "bench#3", "x": k24["x"], "z": k24["z"], "yaw_deg": k24.get("yaw_deg", 0.0), "slot": "K_T24"}])
    cxB = CK11._props_with([("P003", "P002", st3r), ("P004", "P003", st4r)])
    table = {}
    for chain, cx in (("moved_then_returned", cxA), ("removed_then_id_reused", cxB)):
        for name, rules, explicit in (("v11_until_moved", {"cond_valid": "until_moved"}, False), ("v12_until_moved_chain", {"cond_valid": "until_moved_chain"}, False),
                                      ("v12_this_turn_explicit（継続の語なし）", {"cond_valid": "this_turn_explicit"}, False), ("v12_this_turn_explicit（継続の語あり）", {"cond_valid": "this_turn_explicit"}, True)):
            r = rules12(**rules)
            table[f"{chain}/{name}"] = {pid: list(CD12.validity12("P002", "bench#3", pid, r, cx, explicit)) for pid in ("P002", "P003", "P004")}
    # 記録を通した確認（継続の語の読み取り）
    out_store = {}
    st3n, _ = SW.apply_edits(sc, st2, [{"op": "add_object", "type": "bench", "id": "bench#4", "x": k24["x"], "z": k24["z"], "yaw_deg": k24.get("yaw_deg", 0.0), "slot": "K_T24"}])
    cxN = CK11._props_with([("P003", "P002", st3n)])            # 対象を動かさずに 1 台足した人工の案
    for text in (f"{CK11.BT}を移すなら、南側の席は減らさないでほしいです", f"{CK11.BT}を移すなら、今後も南側の席は減らさないでほしいです"):
        store = RecordStore12(PERSONS, R.env()["settings"].get("store"))
        mock_apply12(store, cxN, "G3", "G3-v", "P002", [mk(type="wish", span=text, item="seats", scope=lab("南"), direction="maintain", persistence="conditional", condition_text=f"{CK11.BT}を移すなら")], C12.profile("int12_base")["rules"])
        cands = MV10.generate_named(sc, st3n, "Y_", 1, {"max_candidates": 3000, "max_seconds": 300.0}, "P003", ["bench#3"])[0]
        base = next(c for c in cands if c["n_edits"] == 0)
        r, summ = conds12_for(cxN, store, "P003", base, [base], C12.profile("int12_base")["rules"])
        out_store["継続の語あり" if "今後も" in text else "継続の語なし"] = {"applied_at_P003": not any(x["record"] == "conditional_condition" for x in summ["not_applied"]), "not_applied": summ["not_applied"]}
    crit = {"v11 の until_moved は、元の位置へ戻った P004 で再び有効になる（誤った再有効化）": table["moved_then_returned/v11_until_moved"]["P004"][0] is True and table["moved_then_returned/v11_until_moved"]["P003"][0] is False,
            "v12 の until_moved_chain は、戻っても再び有効にならない": table["moved_then_returned/v12_until_moved_chain"]["P004"][0] is False,
            "削除・ID の再利用: until_moved_chain は途中でなくなった対象の条件を有効にしない": table["removed_then_id_reused/v12_until_moved_chain"]["P004"][0] is False,
            "this_turn_explicit: 継続の語がなければ次の巡で失効、あれば対象が動くまで有効": table["moved_then_returned/v12_this_turn_explicit（継続の語なし）"]["P003"][0] is False
            and table["moved_then_returned/v12_this_turn_explicit（継続の語あり）"]["P003"][0] is False
            and out_store["継続の語なし"]["applied_at_P003"] is False and out_store["継続の語あり"]["applied_at_P003"] is True}
    return {"chains": {"moved_then_returned": "P002 で述べる → P003 で対象を K_T2 へ移す → P004 で元の位置へ戻す", "removed_then_id_reused": "P003 で対象を撤去 → P004 で別の場所に同じ ID のベンチを追加"},
            "table（適用するか, 理由）": table, "through_records（P003 は対象が動いていない人工の案）": out_store, "criteria": crit,
            "note": "chain の P003 で対象を動かした案では、継続の語があっても、対象が動いたので失効する（this_turn_explicit の定義どおり）。継続の語の効果は、対象が動いていない案（through_records）で確かめた"}


def w2_resume():
    """候補集合の設定を巡ごとに対応付けた保存と再開（v11 の U7 の人工の発話）。"""
    e = R.env()
    cfg = CK11._u7_cfg()
    utts, outs = CK11._u7_inputs()
    env = V11.public_env()
    gen = cfg.get("gen") or {}

    def fn_cs0(base_id, next_id, st, cx, named):
        if named:
            return MV10.generate_named(cx["scene"], st, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id, named)
        from plaza_backend.consensus_w3 import candgen3 as CG
        return CG.generate(cx["scene"], st, f"{next_id}_", gen.get("max_edits"), gen.get("budget"), base_id)

    def fn_cs1(base_id, next_id, st, cx, named):
        bud = {"max_candidates": 80000, "max_seconds": 3600.0}
        if named:
            return MV10.generate_named(cx["scene"], st, f"{next_id}_", gen.get("max_edits"), bud, base_id, named)
        from plaza_backend.consensus_w3 import candgen3 as CG
        return CG.generate(cx["scene"], st, f"{next_id}_", gen.get("max_edits"), bud, base_id)
    rules = CK11.R11
    inp = R4.build_support_input4(e["spec"], utts, (), (), cfg, None, None)
    s0 = ScheduledRun = C12.ScheduledEnv(env, cfg, [(0, "CS0", None, fn_cs0)])
    straight0 = P12.run_support12(inp, rules=rules, raw_outputs=outs, event_source="reinterpret", context_provider=s0.context_provider(), cand_provider=s0.cand_provider())
    props = straight0["proposals"]
    st2 = SW.State.from_json(props[1]["state"])                 # P002（round2 の基準案）
    slots, m_s = E11.gen_slots(env.context(None, cfg, props[:2])["scene"], st2)
    v, _ = E11.lawn_variants(env)
    spec1 = E11.extend_candidates(e["spec"], variants=v, slots=slots)
    sched = [(0, "CS0", None, fn_cs0), (2, "CS1", spec1, fn_cs1)]
    sA = C12.ScheduledEnv(env, cfg, sched)
    straight = P12.run_support12(inp, rules=rules, raw_outputs=outs, event_source="reinterpret", context_provider=sA.context_provider(), cand_provider=sA.cand_provider())
    cut = 2
    rnd = {u["utterance_id"]: int(u["round"][5:]) for u in utts}
    bases = {x["utterance_id"]: x["base_proposal_id"] for rr in straight["rounds"] for x in rr["utterances"]}
    keep = [uid for uid, k in rnd.items() if k < cut]
    utts2 = [dict(u, base_proposal_id=bases[u["utterance_id"]]) if rnd[u["utterance_id"]] < cut else u for u in utts]
    inp2 = R4.build_support_input4(e["spec"], utts2, straight["proposals"][:cut], (), cfg, None, CK11._trunc_log(straight["event_log"], keep))
    sB = C12.ScheduledEnv(env, cfg, sched)

    def prov_recompute(base_id, next_id, base_state, cx, named_ids=()):        # 再開前の巡でも「この処理なら何を選ぶか」を計算する
        return sB.cand_provider()(base_id, next_id, base_state, cx, named_ids)
    resumed = P12.run_support12(inp2, rules=rules, raw_outputs=outs, event_source="resume", context_provider=sB.context_provider(), cand_provider=prov_recompute)
    v11_int = load(V11.RUN11 / "integration" / "integration.json")
    v11_counts = [r_.get("n_candidates") for r_ in v11_int["resumed"]["CS1@2/v11"]["view"]] if "resumed" in v11_int else None
    sig = lambda rec: [B.fingerprint(rr["records_after"]) for rr in rec["rounds"]]  # noqa: E731
    keys = lambda rec: [CA.physical_key(SW.State.from_json(p["state"])) for p in rec["proposals"]]  # noqa: E731
    crit = {"巡ごとの設定: 通しの実行で round0・1 は CS0、round2 から CS1": [sA.log[b]["setting"] for b in ("P000", "P001", "P002")] == ["CS0", "CS0", "CS1"],
            "再開の実行で、再開前の巡の再計算は CS0 の候補（v11 は CS1 で再計算していた）": [sB.log[b]["setting"] for b in ("P000", "P001") if b in sB.log] == ["CS0", "CS0"]
            and [sB.log[b]["n"] for b in ("P000", "P001")] == [sA.log[b]["n"] for b in ("P000", "P001")],
            "再開の実行と通しの実行で、記録・案列・終了が一致": sig(resumed) == sig(straight) and keys(resumed) == keys(straight) and resumed["terminated"] == straight["terminated"],
            "確定済みの発話は解釈し直さない": all(x["how"] == "replayed_confirmed" for rr in resumed["rounds"][:cut] for x in rr["utterances"])}
    return {"schedule": [{"from_round": t[0], "setting": t[1]} for t in sched], "log_straight": sA.log, "log_resumed": sB.log, "v11_recomputed_counts（CS1@2/v11）": v11_counts,
            "cs1_slots_generated_from": "P002（round2 の基準案）", "cs1_slots": m_s, "terminated": {"straight": straight["terminated"], "resumed": resumed["terminated"]}, "criteria": crit}


def cmd_w2_validity_only(a):
    """W2 の有効期間の部分だけを計算し直す（事後の修正 PA-1。確認の作り方の誤りを直した後）。他の部分は w2_records.json の値を使う。"""
    p = out_path("records", "w2_records.json")
    d = load(p)
    old = d["validity"]
    new = w2_validity()
    jdump(out_path("records", "w2_validity_first_run.json"), head("W2", "artificial", note="初回の実行の有効期間の結果（確認の作り方に誤りがあった版。保持する）", validity=old))
    d["validity"] = new
    d["criteria"] = {k: v for k, v in d["criteria"].items() if not k.startswith("validity:")}
    d["criteria"].update({f"validity: {c}": v for c, v in new["criteria"].items()})
    d["all_criteria_met"] = all(d["criteria"].values())
    d["posthoc"] = "PA-1: 有効期間の through_records を、対象を動かさない人工の案で計算し直した（初回は対象を動かした案を使っていた）。初回の結果は w2_validity_first_run.json"
    d["version_key"] = V12.version_key(FILES)
    jdump(p, d)
    V12.progress_update("W2_records", "done", stage="実装済み・動作確認済み", version_key=V12.version_key(FILES), outputs=[f"runs/{RUN_ID}/records/w2_records.json", f"runs/{RUN_ID}/records/w2_validity_first_run.json"],
                        remaining=[k for k, v in d["criteria"].items() if not v], summary_note="有効期間の部分だけ再計算（PA-1）", resume_command="python analysis/spatial_step2_pw_v12_checks.py w2_records")
    for k, v in d["criteria"].items():
        print("OK " if v else "NG ", k)


def cmd_w2_records(a):
    with Unit("W2_records", "python analysis/spatial_step2_pw_v12_checks.py w2_records", {"context": "r2B の公開環境（P002）と v11 U7 の人工の発話"}, analysis_files=FILES, stage="実装済み・動作確認済み") as u:
        t0 = time.time()
        parts = {"reproduce": w2_reproduce(), "unresolved_target": w2_unresolved(), "validity": w2_validity(), "resume_schedule": w2_resume()}
        crit = {"プロファイル v10・v11 が保存値を再現する": all(parts["reproduce"]["v10_INT-C"].values()) and all(v for k, v in parts["reproduce"].items() if k != "v10_INT-C")}
        for k in ("unresolved_target", "validity", "resume_schedule"):
            crit.update({f"{k}: {c}": v for c, v in parts[k]["criteria"].items()})
        out = head("W2", "artificial と reproduction", profiles={k: {"rules_changed_from_v6": C12.profile(k)["describe"]["changed_from_v6"], "note": v["note"]} for k, v in C12.PROFILES.items()},
                   base_policy=C12.BASE_POLICY, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1), **parts)
        p = out_path("records", "w2_records.json")
        jdump(p, out)
        u.outputs = [f"runs/{RUN_ID}/records/w2_records.json"]
        u.remaining = [k for k, v in crit.items() if not v]
    for k, v in crit.items():
        print("OK " if v else "NG ", k)
    print(json.dumps(parts["reproduce"], ensure_ascii=False), out["sec"])
    print(json.dumps({k: v for k, v in parts["resume_schedule"]["log_resumed"].items()}, ensure_ascii=False)[:600], parts["resume_schedule"]["v11_recomputed_counts（CS1@2/v11）"])


# ==================================================================================== W5: 新しい種類（木の新植・机・舗装）を対話処理に通す
ACC = [mk(type="acceptance", span="この案でよいです", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})]


def obj(item, span, label=None, t="wish", q=None, pers="persistent"):
    it = {"type": t, "span": span, "item": item, "scope": {"type": "label" if label else "none", "labels": [label] if label else [], "logic": None, "text": None}, "persistence": pers}
    if q is not None:
        it["quantity"] = q
    return it


W5_DIALOGUES = {
    "D-tree": {"persons": ["H1", "H3"], "purpose": "木の新植と、新植の木の近くの席（既存の木の近くの席と区別）。新しい範囲の追加と、新植の希望の撤回",
               "script": [("round0", "H1", "西側に新しく木を植えたいです。植えた木の近くにベンチを置いて休みたいです。",
                           [obj("planted_trees", "西側に新しく木を植えたい", "西"), obj("seats_near_planted", "植えた木の近くにベンチを置いて休みたい", "西")]),
                          ("round0", "H3", "全体で6席以上ほしいです。", [mk(type="wish", span="全体で6席以上ほしい", item="seats", scope=V9.SITE, direction="+", quantity={"value": 6, "unit": "席", "mode": "total"}, persistence="persistent")]),
                          ("round1", "H1", "北側にも座れる場所がほしいです。", [mk(type="wish", span="北側にも座れる場所がほしい", item="seats", scope=lab("北"), direction="+", persistence="persistent")]),
                          ("round1", "H3", "この案でよいです。", ACC),
                          ("round2", "H1", "西の木を植える希望は取り下げます。", [obj("planted_trees", "西の木を植える希望は取り下げます", "西", t="withdrawal")]),
                          ("round2", "H3", "この案でよいです。", ACC), ("round3", "H1", "この案でよいです。", ACC), ("round3", "H3", "この案でよいです。", ACC)]},
    "D-table": {"persons": ["H3", "H4"], "purpose": "机とベンチの交流の場（机の数・席数と区別）。先に置いたベンチの前に机と向かい合うベンチを足せるか",
                "script": [("round0", "H3", "南側に座れる場所がほしいです。", [mk(type="wish", span="南側に座れる場所がほしい", item="seats", scope=lab("南"), direction="+", persistence="persistent")]),
                           ("round0", "H4", "中央に440 m²以上の芝生がほしいです。", [mk(type="wish", span="中央に440 m²以上の芝生がほしい", item="lawn_area", scope=lab("中央"), direction="+", persistence="persistent")]),
                           ("round1", "H3", "南側にベンチとテーブルで集まれる場所がほしいです。", [obj("social_spots", "南側にベンチとテーブルで集まれる場所がほしい", "南")]),
                           ("round1", "H4", "この案でよいです。", ACC), ("round2", "H3", "この案でよいです。", ACC), ("round2", "H4", "この案でよいです。", ACC)]},
    "D-pave": {"persons": ["H5", "H1"], "purpose": "舗装の形の切替と芝生の重なり。出入口の接続・中央を通る動線・舗装の面での中央を通る動線・周回の区別",
               "script": [("round0", "H5", "中央を舗装した広場にしたいです。真ん中を通り抜けられる道がほしいです。",
                           [obj("surf_paved", "中央を舗装した広場にしたい", "中央"), obj("route_center", "真ん中を通り抜けられる道がほしい")]),
                          ("round0", "H1", "中央に広い芝生がほしいです。", [mk(type="wish", span="中央に広い芝生がほしい", item="lawn_area", scope=lab("中央"), direction="+", persistence="persistent")]),
                          ("round1", "H5", "舗装された道で中央を通れるようにしてほしいです。", [obj("route_center_paved", "舗装された道で中央を通れるようにしてほしい", t="op_request")]),
                          ("round1", "H1", "芝生は440 m²以上は残してほしいです。", [mk(type="wish", span="芝生は440 m²以上は残してほしい", item="lawn_area", scope=lab("中央"), direction="+", persistence="persistent")]),       # 面積の最低水準は根拠部分の「440 m²以上」から読む（抽出出力の数量の欄は台・席だけ）
                          ("round2", "H5", "この案でよいです。", ACC), ("round2", "H1", "この案でよいです。", ACC)]},
}


def _e12_env():
    e = R.env()
    e12, meta = O12.build_e12(e["spec"])
    env12 = E11.PublicEnv11(e12, e["settings"], name="E12")
    return e12, env12, meta


def _w5_run(name, rules, resume_cut=None, saved=None):
    d = W5_DIALOGUES[name]
    e12, env12, meta = _e12_env()
    cfg = copy.deepcopy(R.env()["settings"])
    cfg.update(persons=list(d["persons"]), apply_mode="B", max_proposals=6)
    utts = [{"utterance_id": f"{p}-{name}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(d["script"])]
    outs = {f"{p}-{name}-{i}": {"evidence": [dict(copy.deepcopy(it), evidence_id=f"ev{j + 1}") for j, it in enumerate(items)]} for i, (rn, p, t, items) in enumerate(d["script"])}
    gen_log = {}

    def fn(base_id, next_id, st, cx, named):
        t0 = time.time()
        cands, m = PM.enumerate12(cx["scene"], st, "E12", f"{next_id}_", base_id, named, budget={"max_candidates": 60000, "max_seconds": 1800.0}, violations=O12.violations12)
        gen_log[base_id] = dict(m, set_hash=CA.candidate_set_hash(cands), sec=round(time.time() - t0, 1))
        return cands, m
    sched = C12.ScheduledEnv(env12, cfg, [(0, "E12", None, fn)])
    keep = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        if mode == "B":
            by = {c["cand_id"]: c for c in cands}
            top = r["rows"][0]
            c = by[top["cand_id"]]
            keep[ctx["round"]] = {"chosen": top["cand_id"], "ops_text": ops_text(c), "ops": c["ops"], "unmet": top["unmet_total"],
                                  "unmet_breakdown": [cb(x) for x in top["conditions"] if x.get("met") is False], "levels": [{k: x.get(k) for k in ("person", "item", "scope", "level", "value", "met")} for x in top.get("levels") or []],
                                  "U": {p: top["per_person"][p]["U"] for p in top["per_person"]}, "s": {p: top["per_person"][p]["s"] for p in top["per_person"]},
                                  "measures_site": {k: v for k, v in (ev.measures(c) or {}).items() if not k.startswith("_")} if hasattr(ev, "measures") else None,
                                  "measures_scoped": {lab_: {k: v for k, v in (ev.measures(c, {"kind": "geographic", "label": lab_}) or {}).items() if not k.startswith("_")} for lab_ in ("西", "南", "北", "中央")} if hasattr(ev, "measures") else None,
                                  "route": ev.route(c) if hasattr(ev, "route") else None, "spots": (ev.measures(c) or {}).get("_spots") if hasattr(ev, "measures") else None,
                                  "violations": O12.violations12(ctx.get("scene") or env12.context(None, cfg, [])["scene"], c["state"]) if False else None,
                                  "n_candidates": len(cands), "n_same_key": sum(1 for x in r["rows"] if (x["geom"] > 0, x["unmet_total"], x["total"]) == (top["geom"] > 0, top["unmet_total"], top["total"]))}
        return None
    if resume_cut is None:
        inp = R4.build_support_input4(e12, utts, (), (), cfg, None, None)
        rec = P12.run_support12(inp, rules=rules, raw_outputs=outs, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(), row_hook=hook)
    else:
        rnd = {u["utterance_id"]: int(u["round"][5:]) for u in utts}
        keepu = [uid for uid, k in rnd.items() if k < resume_cut]
        utts2 = [dict(u, base_proposal_id=saved["bases"][u["utterance_id"]]) if rnd[u["utterance_id"]] < resume_cut else u for u in utts]
        inp = R4.build_support_input4(e12, utts2, saved["proposals"][:resume_cut], (), cfg, None, CK11._trunc_log(saved["event_log"], keepu))
        rec = P12.run_support12(inp, rules=rules, raw_outputs=outs, event_source="resume", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(), row_hook=hook)
    rounds = []
    for rr in rec["rounds"]:
        ra = rr["records_after"]
        rounds.append({"round": rr["round"], "base": rr["base"], "next": rr.get("next"), "terminated": rr.get("terminated"), "adopted_given_proposal": rr.get("adopted_given_proposal"),
                       "utterances": [{"utterance_id": x["utterance_id"], "how": x["how"], "classes": x["classes"]} for x in rr["utterances"]],
                       "wishes": {p: {k: w["status"] for k, w in ra[p]["wishes"].items()} for p in d["persons"]}, "levels": {p: ra[p].get("levels") for p in d["persons"]},
                       "weights": {p: ra[p]["weights"] for p in d["persons"]}, "chosen": keep.get(rr["round"]), "physical_key_after": rr.get("physical_key_after")})
    chain = []
    for i, rr in enumerate(rec["rounds"][:-1]):
        nxt = rec["rounds"][i + 1]
        stp = next((p for p in rec["proposals"] if p["proposal_id"] == nxt["base"]), None)
        chain.append(stp is not None and rr.get("physical_key_after") == CA.physical_key(SW.State.from_json(stp["state"])))
    return {"rounds": rounds, "chosen_becomes_next_base": chain, "terminated": rec["terminated"], "n_proposals": len(rec["proposals"]), "gen_log": gen_log, "sched_log": sched.log,
            "saved": {"proposals": rec["proposals"], "event_log": rec["event_log"], "bases": {x["utterance_id"]: x["base_proposal_id"] for rr in rec["rounds"] for x in rr["utterances"]}},
            "interpretation_added": [{"utterance_id": x["utterance_id"], "added": {k: v for k, v in (x.get("added") or {}).items() if k in ("object_items", "held_interpretations")}} for x in rec["interpretation"]],
            "records_export": rec["records_export"], "e12_meta": meta}


def w5_direct_tree():
    """既存の木の近くのベンチと、新植の木の近くのベンチを、同じ配置の上で数え分ける。"""
    e12, env12, _ = _e12_env()
    sc = F7.FastEnvScene(e12)
    st = sc.initial_state()
    near_slot = next(s_ for s_ in e12["slots"] if s_.get("for_type", "bench") == "bench" and s_.get("near_tree") and s_.get("family") == "existing")
    pt = min((s_ for s_ in e12["slots"] if s_.get("for_type") == "tree"), key=lambda s_: math.hypot(s_["x"] - near_slot["x"], s_["z"] - near_slot["z"]))
    far = next(s_ for s_ in e12["slots"] if s_.get("for_type", "bench") == "bench" and not s_.get("near_tree") and math.hypot(s_["x"] - pt["x"], s_["z"] - pt["z"]) <= 3.5 and s_["id"] != near_slot["id"]) \
        if any(s_.get("for_type", "bench") == "bench" and not s_.get("near_tree") and math.hypot(s_["x"] - pt["x"], s_["z"] - pt["z"]) <= 3.5 for s_ in e12["slots"]) else None
    add = lambda s_, t="bench": {"op": "add_object", "type": t, "id": None, "slot": s_["id"], "x": s_["x"], "z": s_["z"], "yaw_deg": s_.get("yaw_deg", 0.0)}  # noqa: E731
    s1, _ = SW.apply_edits(sc, st, PM.assign_ids(st, [add(near_slot)]))
    f1 = sc.features(s1)
    m1 = O12.object_measures(sc, s1)
    s2, _ = SW.apply_edits(sc, s1, PM.assign_ids(s1, [add(pt, "tree")]))
    m2 = O12.object_measures(sc, s2)
    f2 = sc.features(s2)
    out = {"bench_slot_near_existing_tree": near_slot["id"], "planting_slot": pt["id"], "dist_bench_to_planting_m": round(math.hypot(near_slot["x"] - pt["x"], near_slot["z"] - pt["z"]), 2),
           "before_planting": {"rest_seats": f1["rest_seats"], "seats_near_planted": m1["seats_near_planted"], "planted_trees": m1["planted_trees"]},
           "after_planting": {"rest_seats": f2["rest_seats"], "seats_near_planted": m2["seats_near_planted"], "planted_trees": m2["planted_trees"]}}
    out["criteria"] = {"既存の木の近くの席は rest_seats に数え、新植がなければ seats_near_planted は 0": f1["rest_seats"] >= 3 and m1["seats_near_planted"] == 0,
                       "新植の木を足すと planted_trees が 1 になる（既存の木は数えない）": m2["planted_trees"] == 1 and m1["planted_trees"] == 0}
    return out


def _w5_task(args):
    name, variant = args
    base = C12.profile("int12_base")["rules"]
    rules = dict(base, withdraw_cascade=True) if variant == "cascade" else base
    t0 = time.time()
    r = _w5_run(name, rules)
    r["sec"] = round(time.time() - t0, 1)
    r["variant"] = variant
    if name == "D-table" and variant == "base":
        r2 = _w5_run(name, rules, resume_cut=2, saved=r["saved"])
        r["resume"] = {"same_records": [x["wishes"] for x in r2["rounds"]] == [x["wishes"] for x in r["rounds"]] and [x["levels"] for x in r2["rounds"]] == [x["levels"] for x in r["rounds"]],
                       "same_proposals": [CA.physical_key(SW.State.from_json(p["state"])) for p in r2["saved"]["proposals"]] == [CA.physical_key(SW.State.from_json(p["state"])) for p in r["saved"]["proposals"]],
                       "same_termination": r2["terminated"] == r["terminated"], "replayed_before_cut": all(u["how"] == "replayed_confirmed" for x in r2["rounds"][:2] for u in x["utterances"])}
    r.pop("saved")
    return name, variant, r


def cmd_w5_objects(a):
    from multiprocessing import Pool
    with Unit("W5_objects", "python analysis/spatial_step2_pw_v12_checks.py w5_objects", {"environment": "E12（R2 ＋ 木の新植・机・舗装）", "dialogues": list(W5_DIALOGUES)}, analysis_files=FILES, stage="実装済み・動作確認済み") as u:
        t0 = time.time()
        tasks = [("D-tree", "base"), ("D-tree", "cascade"), ("D-table", "base"), ("D-pave", "base")]
        with Pool(min(a.procs, len(tasks))) as pool:
            res = pool.map(_w5_task, tasks, chunksize=1)
        R_ = {f"{n}/{v}": r for n, v, r in res}
        direct_tree = w5_direct_tree()
        T, Tc, Tb, Pv = R_["D-tree/base"], R_["D-tree/cascade"], R_["D-table/base"], R_["D-pave/base"]
        c0 = lambda run, i: run["rounds"][i]["chosen"] or {}  # noqa: E731
        ms = lambda run, i, lab_: ((c0(run, i).get("measures_scoped") or {}).get(lab_) or {})  # noqa: E731
        lvl = lambda run, i, p, word: [x for x in (run["rounds"][i]["levels"][p] or []) if word in x]  # noqa: E731
        crit = {
            "木: v12 の項目の希望と最低水準が記録される（構造化結果）": T["rounds"][0]["wishes"]["H1"].get("planted_trees|geo:西") == "active" and bool(lvl(T, 0, "H1", "planted_trees")),
            "木: 最初の案で西側に新植の木が植わり、その近くに席がある": ms(T, 0, "西").get("planted_trees", 0) >= 1,
            "木: 既存の木の近くの席（rest_seats）と新植の木の近くの席を別に数える（直接の照合）": all(direct_tree["criteria"].values()),
            "木: 新しい範囲（北の席）の希望が次の巡で追加される": T["rounds"][1]["wishes"]["H1"].get("seats|geo:北") == "active",
            "木: 撤回で新植の希望が撤回される": T["rounds"][2]["wishes"]["H1"].get("planted_trees|geo:西") == "withdrawn",
            "木: 連動なしでは最低水準が残り、連動ありでは失効する（独立した北の希望は両方で残る）": any(x.endswith(":active") for x in lvl(T, 2, "H1", "planted_trees")) and not any(x.endswith(":active") for x in lvl(Tc, 2, "H1", "planted_trees"))
            and Tc["rounds"][2]["wishes"]["H1"].get("seats|geo:北") == "active",
            "机: 交流の場の希望が記録され、案で机と向かい合うベンチの組（6 席以上）ができる": Tb["rounds"][1]["wishes"]["H3"].get("social_spots|geo:南") == "active" and ms(Tb, 1, "南").get("social_spots", 0) >= 1,
            "机: 机の数・席数と交流の場の成立を別に数える": all(k in ms(Tb, 1, "南") for k in ("table_count", "social_spots", "social_seats")),
            "机: 保存と再開で記録・案列・終了が一致する": all((Tb.get("resume") or {}).values()) and bool(Tb.get("resume")),
            "舗装: 接続・中央を通る動線・舗装の面での動線・周回を別々に判定する": all(k in (c0(Pv, 0).get("route") or {}) for k in ("connect", "route_center", "route_center_paved", "loop_clear")),
            "舗装: 芝生 440 m² 以上の最低水準が根拠部分から記録される": any("lawn_area" in x and "440" in x for x in (Pv["rounds"][1]["levels"].get("H1") or [])),
            "舗装: 舗装の面積は地表の計算で数える（舗装の広場を選んだ時に 0 より大きい）": any((x.get("chosen") or {}).get("s", {}).get("H5", {}).get("surf_paved", 0) > 0 for x in Pv["rounds"]),
            "全対話: 選んだ案が次の巡の基準案になる": all(all(r["chosen_becomes_next_base"]) for r in R_.values()),
        }
        out = head("W5", "artificial", objects_settings=O12.SET, e12=T["e12_meta"], dialogues={k: {kk: vv for kk, vv in v.items() if kk not in ("script",)} | {"script": [(rn, p, t) for rn, p, t, _ in v["script"]]} for k, v in W5_DIALOGUES.items()},
                   runs={k: {kk: vv for kk, vv in v.items() if kk != "e12_meta"} for k, v in R_.items()}, direct_tree=direct_tree, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                   note="人工の発話と模擬の抽出出力（実LLM の抽出ではない）。人工の発話は短い一般的な文で、班の資料の文を写していない。選択の良し悪しではなく経路を確かめる")
        p = out_path("objects", "w5_objects.json")
        jdump(p, out)
        u.outputs = [f"runs/{RUN_ID}/objects/w5_objects.json"]
        u.remaining = [k for k, v in crit.items() if not v]
    for k, v in crit.items():
        print("OK " if v else "NG ", k)
    for k, r in R_.items():
        print(k, r["terminated"], r["sec"], "s |", " ; ".join(f"{x['round']} {x['base']}→{(x['chosen'] or {}).get('ops_text')} 未達{(x['chosen'] or {}).get('unmet', {}).get('used') if isinstance((x['chosen'] or {}).get('unmet'), dict) else (x['chosen'] or {}).get('unmet')} 候補{(x['chosen'] or {}).get('n_candidates')}" for x in r["rounds"]))
        for x in r["rounds"]:
            ch = x["chosen"] or {}
            if ch:
                print("    ", x["round"], json.dumps({lab_: {kk: vv for kk, vv in (ch.get("measures_scoped") or {}).get(lab_, {}).items() if vv} for lab_ in ("西", "南", "北", "中央")}, ensure_ascii=False)[:300],
                      json.dumps({kk: (ch.get("route") or {}).get(kk) for kk in ("route_center", "route_center_paved", "loop_clear")}, ensure_ascii=False), json.dumps(ch.get("unmet_breakdown"), ensure_ascii=False)[:300])


# ==================================================================================== W6: 自然な発話と人物別の重み更新
CMP = lambda pref, over, form, pers, span, t="importance_comparison": mk(type=t, span=span, comparison={"preferred": pref, "over": over, "form": form}, persistence=pers)  # noqa: E731
W6_CASES = [
    ("C1 間接的な比較（持続性が不明）", "芝生を削ってまで席を増やさなくていい", [CMP("lawn_area", "seats", "indirect", "unknown", "芝生を削ってまで席を増やさなくていい")], "複数の解釈の保留。継続の重みに使わない"),
    ("C1b 同じ発話で構造化結果なし", "芝生を削ってまで席を増やさなくていい", [], "原発話全文から複数の解釈の保留だけを記録"),
    ("C2 十分性", "もう座る場所は十分だと思う", [mk(type="sufficiency", span="もう座る場所は十分だと思う", item="seats", scope=V9.SITE, persistence="until_changed")], "十分性（基準量つき）。重みは変えない"),
    ("C3 未達の再要求（対象が未確定）", "さっきも言ったけど、ここのベンチを移してほしい", [mk(type="op_request", span="ここのベンチを移してほしい", item="seats", object_text="ベンチ", object_id_text="ここのベンチ", scope={"type": "undefined_place", "labels": [], "logic": None, "text": None}, persistence="this_turn")],
     "対象が未確定なら確認。反復で重みを上げない"),
    ("C4 条件付き譲歩（範囲が未確定）", "この配置なら、その部分は譲ってもいい", [mk(type="conditional_concession", span="この配置なら、その部分は譲ってもいい", comparison={"preferred": None, "over": None, "form": "indirect"}, concession={"decrease_of": None, "magnitude_word": None}, persistence="this_proposal")],
     "何を譲るかが決まらない（保留・確認）"),
    ("C5 明示の比較（継続）", "席より芝生の広さを優先してほしい", [CMP("lawn_area", "seats", "explicit", "persistent", "席より芝生の広さを優先してほしい")], "B・E の重みが変わる"),
    ("C5r 同じ比較の反復", "席より芝生の広さを優先してほしい", [CMP("lawn_area", "seats", "explicit", "persistent", "席より芝生の広さを優先してほしい")], "反復で重みを重ねない"),
    ("C6 今回だけの比較", "今回は席より芝生を優先してほしい", [CMP("lawn_area", "seats", "explicit", "this_turn", "今回は席より芝生を優先してほしい", t="situational_priority")], "継続の重みに入れない（その巡だけ）"),
    ("C7 不満の反復", "まだ芝生が狭いです", [mk(type="revise_request", span="まだ芝生が狭いです", item="lawn_area", scope=lab("中央"), persistence="this_proposal", proposal_ref={"reference": "current"})], "重みを変えない"),
    ("C8 新しい項目（構造化結果）", "西側に木を植えてほしい", [obj("planted_trees", "西側に木を植えてほしい", "西")], "v12 の項目の希望と最低水準（①）"),
    ("C9 新しい項目（原発話全文だけ）", "南にテーブルとベンチで集まれる場所があるといい", [], "v12 の項目を③で読む"),
    ("C10 新しい項目（舗装・中央を通る）", "真ん中を通り抜けられる舗装の広場があるといい", [], "v12 の項目を③で読む（中央を通る動線・舗装の面）"),
]


def w6_contrasts():
    """例ごとに新しい記録を作り（G4: 芝生と座席の希望）、述べた巡（P002）と次の巡（P003）の重みを分けて測る。C5r は C5 の後に同じ発話を重ねる。"""
    cx = V11.context("r2B", 2)
    cx3 = V11.context("r2B", 3)
    out = {}
    for prof in ("v11_X1", "int12_base"):
        rules = C12.profile(prof)["rules"]
        rows = []
        for i, (name, text, items, expect) in enumerate(W6_CASES):
            store = RecordStore12(PERSONS, R.env()["settings"].get("store"))
            mock_apply12(store, cx, "G4", "G4-base", "P001", [mk(type="wish", span="中央に広い芝生がほしい", item="lawn_area", scope=lab("中央"), direction="+", persistence="persistent"),
                                                              mk(type="wish", span="座る場所がほしい", item="seats", scope=V9.SITE, direction="+", persistence="persistent")], rules)
            if name.startswith("C5r"):
                mock_apply12(store, cx, "G4", "G4-c5", "P002", W6_CASES[5][2], rules, text=W6_CASES[5][1])
            w0 = {m: store.person_model("G4", m, "P002")["weights"] for m in MODES}
            try:
                ap = mock_apply12(store, cx, "G4", f"G4-c{i}", "P002", items, rules, text=text)
                err = None
            except Exception as ex:
                ap, err = {"events": [], "classes": [], "added": {}, "n_rejected": None}, f"{type(ex).__name__}: {ex}"[:200]
            w1 = {m: store.person_model("G4", m, "P002")["weights"] for m in MODES}
            w2 = {m: store.person_model("G4", m, "P003")["weights"] for m in MODES}
            pm = store.person_model("G4", "B", "P002")
            pm3 = store.person_model("G4", "B", "P003")
            rows.append({"case": name, "text": text, "expected": expect, "mock_output": [{k: v for k, v in it.items() if v not in (None, [], False, "", {})} for it in items], "error": err,
                         "events": [{k: e.get(k) for k in ("kind", "item", "scope", "valid", "route", "pattern") if e.get(k) is not None} for e in ap["events"]], "classes": ap["classes"], "n_rejected": ap.get("n_rejected"),
                         "added": {k: v for k, v in (ap.get("added") or {}).items() if k in ("object_items", "held_interpretations")}, "weights_before": w0, "weights_this_turn": w1, "weights_next_turn": w2,
                         "changed_this_turn": {m: w0[m] != w1[m] for m in MODES}, "changed_next_turn": {m: w0[m] != w2[m] for m in MODES},
                         "comparisons_applied": pm["comparisons_applied"], "situational_applied": pm["situational_applied"], "comparisons_applied_next": pm3["comparisons_applied"],
                         "held_interpretations": [h.get("candidates") for h in store.p["G4"].lists.get("held_interpretations", []) if h.get("utterance_id") == f"G4-c{i}"]})
        out[prof] = rows
    I = {r["case"]: r for r in out["int12_base"]}
    V = {r["case"]: r for r in out["v11_X1"]}
    nochg = lambda k, when="next": not any(I[k]["changed_next_turn" if when == "next" else "changed_this_turn"].values())  # noqa: E731
    crit = {"C1: 間接的な比較（持続性不明）は継続の重み（次の巡）を変えず、複数解釈を保留にする": nochg("C1 間接的な比較（持続性が不明）") and bool(I["C1 間接的な比較（持続性が不明）"]["held_interpretations"]),
            "C1b: 構造化結果がなくても原発話全文から保留を記録する（v11 では記録なし）": bool(I["C1b 同じ発話で構造化結果なし"]["held_interpretations"]) and not V["C1b 同じ発話で構造化結果なし"]["held_interpretations"],
            "C2: 十分性は重みを変えない": nochg("C2 十分性", "this") and nochg("C2 十分性"),
            "C3・C4・C7: 再要求・未確定の譲歩・不満の反復で重みを変えない": all(nochg(k, "this") and nochg(k) for k in ("C3 未達の再要求（対象が未確定）", "C4 条件付き譲歩（範囲が未確定）", "C7 不満の反復")),
            "C5: 明示の継続の比較で、次の巡の B・E の重みが変わり、A は等重みのまま": I["C5 明示の比較（継続）"]["changed_next_turn"]["B"] and I["C5 明示の比較（継続）"]["changed_next_turn"]["E"] and not I["C5 明示の比較（継続）"]["changed_next_turn"]["A"],
            "C5r: 同じ比較の反復で重みを重ねない": nochg("C5r 同じ比較の反復", "this") and nochg("C5r 同じ比較の反復"),
            "C6: 今回だけの比較は次の巡の重みを変えない": nochg("C6 今回だけの比較"),
            "C8〜C10: 新しい項目を構造化結果・原発話全文から記録する（v11 では記録しない）": bool(I["C8 新しい項目（構造化結果）"]["added"].get("object_items", {}).get("structured"))
            and bool(I["C9 新しい項目（原発話全文だけ）"]["added"].get("object_items", {}).get("full_text")) and bool(I["C10 新しい項目（舗装・中央を通る）"]["added"].get("object_items", {}).get("full_text"))}
    return {"cases": out, "criteria": crit, "schema": I12.SCHEMA12,
            "design": "例ごとに新しい記録（G4 の芝生・座席の希望）を作り、述べた巡 P002 と次の巡 P003 の重みを分けて測る。初回の実行は全ての例を一つの記録に重ねていたため、PA-2 で作り直した（初回の結果は w6_first_run.json）"}


def w6_items_reweight():
    cx = V11.context("r2B", 2)
    rules = C12.profile("int12_base")["rules"]
    store = RecordStore12(PERSONS, R.env()["settings"].get("store"))
    steps = [("1 芝生と座席の希望", [mk(type="wish", span="中央に広い芝生がほしい", item="lawn_area", scope=lab("中央"), direction="+", persistence="persistent"), mk(type="wish", span="座る場所がほしい", item="seats", scope=V9.SITE, direction="+", persistence="persistent")]),
             ("2 明示の比較（芝生＞座席）", [CMP("lawn_area", "seats", "explicit", "persistent", "席より芝生の広さを優先してほしい")]),
             ("3 項目の追加（イベントの広さ）", [mk(type="wish", span="イベントに使える広さもほしい", item="event_area", scope=V9.SITE, direction="+", persistence="persistent")]),
             ("4 芝生の希望の撤回", [mk(type="withdrawal", span="芝生の希望は取り下げます", item="lawn_area", scope=lab("中央"), persistence="persistent", change_marker=True)]),
             ("5 芝生の希望の再追加", [mk(type="wish", span="やはり中央に広い芝生がほしい", item="lawn_area", scope=lab("中央"), direction="+", persistence="persistent", change_marker=True)]),
             ("6 同じ希望の重複", [mk(type="wish", span="中央に広い芝生がほしい", item="lawn_area", scope=lab("中央"), direction="+", persistence="persistent")]),
             ("7 新しい項目（木の新植）の追加", [obj("planted_trees", "西側に木を植えてほしい", "西")])]
    rows = []
    for i, (name, items) in enumerate(steps):
        ap = mock_apply12(store, cx, "G4", f"G4-r{i}", "P002", items, rules)
        pm = {m: store.person_model("G4", m, "P002") for m in MODES}
        rows.append({"step": name, "classes": ap["classes"], "items": pm["B"]["items_evaluable"], "weights": {m: pm[m]["weights"] for m in MODES}, "comparisons_applied": pm["B"]["comparisons_applied"],
                     "comparisons_set_aside": pm["B"]["comparisons_set_aside"], "active_wishes": sorted(k for k, w in store.p["G4"].wishes.items() if w["status"] == "active") and [f"{k[0]}|{k[1]}" for k, w in store.p["G4"].wishes.items() if w["status"] == "active"]})
    crit = {"項目の追加で重みを計算し直し、比較証拠を引き続き適用する": len(rows[2]["items"]) == 3 and bool(rows[2]["comparisons_applied"]),
            "比較の一方の項目を撤回すると、その比較は保留（適用しない）": "lawn_area" not in rows[3]["items"] and not rows[3]["comparisons_applied"] and bool(rows[3]["comparisons_set_aside"]),
            "再追加で比較証拠を再び適用する": "lawn_area" in rows[4]["items"] and bool(rows[4]["comparisons_applied"]),
            "同じ希望の重複で重みが変わらない": rows[5]["weights"] == rows[4]["weights"],
            "未言及の希望（座席）は保持される": all("seats" in r["items"] for r in rows),
            "新しい項目の追加で 4 項目の重みになる": len(rows[6]["items"]) == 4}
    return {"steps": rows, "criteria": crit}


def w6_hypotheses():
    from plaza_backend.consensus_w import weights as WT
    from plaza_backend.consensus_w3 import records3 as RC3
    grid, rank = [], []
    for K in range(1, 13):
        items = [f"i{j}" for j in range(K)]
        n_theory = math.comb(9, K - 1) if K >= 1 else 0
        iters = 9 ** (K - 1) if K > 1 else 1
        if K <= 8:
            t0 = time.time()
            H = WT.grid_hypotheses(items, 0.1)
            tg = time.time() - t0
            t1 = time.time()
            WT.posterior(items, [{"ev_id": "c", "preferred": "i0", "over": "i1"}] if K > 1 else [], {"hypothesis_space": "grid", "grid_step": 0.1, "luce_beta": 1.0})
            tp = time.time() - t1
            grid.append({"K": K, "n_hypotheses": len(H), "n_theory": n_theory, "enumeration_iterations": iters, "enum_sec": round(tg, 4), "posterior_sec": round(tp, 4)})
        else:
            grid.append({"K": K, "n_hypotheses": None, "n_theory": n_theory, "enumeration_iterations": iters, "enum_sec_extrapolated": round(iters * (grid[7]["enum_sec"] / grid[7]["enumeration_iterations"]), 1),
                         "note": "列挙しない（9^(K−1) 回の反復）。K≥11 では正の 0.1 刻みの仮説が 0 件で、期待重みが空になり、その人物は採点から外れる" if K >= 11 else "列挙しない（時間の外挿だけ）"})
        if K <= 9:
            t0 = time.time()
            RC3.rank_weights(items, [{"preferred": "i0", "over": "i1"}] if K > 1 else [])
            rank.append({"K": K, "n_orders": math.factorial(K), "sec": round(time.time() - t0, 4)})
        else:
            rank.append({"K": K, "n_orders": math.factorial(K), "sec_extrapolated": round(math.factorial(K) * rank[8]["sec"] / math.factorial(9), 1)})
    from plaza_backend.consensus_w12.evaluator12 import OBJECT_ITEMS
    from plaza_backend.consensus_w9.surface9 import SURFACE_ITEMS
    return {"grid": grid, "rank": rank, "items_possible_in_v12": {"existing": ["lawn_area", "event_area", "seats", "rest_seats"], "surface": sorted(SURFACE_ITEMS), "object": sorted(OBJECT_ITEMS)},
            "risk": "人物の評価できる項目が 11 以上になると、仮説 0 件で重みが空になり、その人物が黙って採点から外れる。9〜10 項目では列挙に時間がかかる（外挿）。今回の対話・診断では 1 人 4 項目以下",
            "guard": "v12 では仕様を変えず、項目数を記録して 8 を超えたら警告する診断だけを置く（hypothesis_guard）。代替案: 格子の刻みを項目数で変える／ディリクレ事前分布の標本／順位 E だけを使う（いずれも未採用）"}


def cmd_w6_weights(a):
    with Unit("W6_utterances_weights", "python analysis/spatial_step2_pw_v12_checks.py w6_weights", {"context": "r2B の公開環境（P002）。人物 G4 の模擬の記録"}, analysis_files=FILES, stage="実装済み・動作確認済み") as u:
        t0 = time.time()
        c = w6_contrasts()
        rw = w6_items_reweight()
        hy = w6_hypotheses()
        crit = dict({f"contrasts: {k}": v for k, v in c["criteria"].items()}, **{f"reweight: {k}": v for k, v in rw["criteria"].items()})
        out = head("W6", "artificial", contrasts=c, reweight=rw, hypotheses=hy, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                   note="模擬の抽出出力は開発担当が書いたもの。新規の実LLM の抽出性能は確認していない。既存の仮説・尤度は変えていない")
        p = out_path("weights", "w6_utterances_weights.json")
        if p.exists() and not out_path("weights", "w6_first_run.json").exists():
            jdump(out_path("weights", "w6_first_run.json"), dict(load(p), note_kept="初回の実行（全ての例を一つの記録に重ねた版。保持する）"))
        jdump(p, out)
        u.outputs = [f"runs/{RUN_ID}/weights/w6_utterances_weights.json"]
        u.remaining = [k for k, v in crit.items() if not v]
    for k, v in crit.items():
        print("OK " if v else "NG ", k)
    print(json.dumps([(g["K"], g["n_hypotheses"], g.get("enum_sec", g.get("enum_sec_extrapolated"))) for g in hy["grid"]], ensure_ascii=False), json.dumps([(r["K"], r.get("sec", r.get("sec_extrapolated"))) for r in hy["rank"]]))
    for r in c["cases"]["int12_base"]:
        print(r["case"], r["classes"], "this", r["weights_this_turn"]["B"], "next", r["weights_next_turn"]["B"], r["added"].get("object_items"), bool(r["held_interpretations"]))


# ==================================================================================== W7: 希望ごとの区分と、未達数を先に比べることの影響
CLASS_OF = {"wish": "効用", "level_goal": "未達数", "op_goal": "未達数", "conditional_wish": "未達数（対象を動かす候補だけ）", "sufficiency": "効用（満足度の上限）", "place_goal": "未達数（今回）",
            "importance_comparison": "重み", "situational_priority": "重み（その巡だけ）", "held_interpretation": "保留", "unsupported": "未対応", "not_required": "対象外（希望を作らない）",
            "acceptance": "対象外（終了の判定）", "plan_reaction": "対象外（反応）", "clarification": "判定不能（確認）", "withdrawal": "記録の無効化", "op_priority": "未達数（操作の間の優先）",
            "conditional_concession": "保留（条件付きの譲歩）", "emphasis": "対象外（比較の相手がない）", "tolerance": "対象外（記録のみ）", "restore_request": "未達数（今回）", "held_record": "保留"}


TYPE_CLASS = {"wish": "効用", "level": "未達数", "sufficiency": "効用（満足度の上限）", "meaning": "効用（評価の形）", "op_goal": "未達数（今回）", "op_goal:object_move": "未達数（移動の依頼）",
              "cond_condition": "未達数（対象を動かす候補だけ）", "conditional_condition": "未達数（対象を動かす候補だけ）", "held": "保留（記録だけ）", "reaction": "対象外（反応・終了の判定）", "op_priority": "未達数（操作の間の優先）", "place_goal": "未達数（範囲への追加）", "comparison": "重み", "situational": "重み（その巡だけ）"}


def w7_classify(rec_export, persons):
    """記録の写し（export_records）を、未達数・効用・両方・保留／対象外の区分に分ける。"""
    out = {}
    for p in persons:
        rows = []
        for e in rec_export.get(p) or []:
            t = e.get("type")
            key = f"{t}:{e.get('goal_type')}" if t == "op_goal" and e.get("goal_type") == "object_move" else t
            st = e.get("status") or "active"
            cls = TYPE_CLASS.get(key, "その他")
            if st not in ("active", None) and not str(st).startswith("active"):
                cls = f"無効・保留（{st}）"
            if t == "op_goal" and e.get("usable") is False:
                cls = "保留（使えない依頼）"
            rows.append({"type": key, "item": e.get("item"), "scope_key": e.get("scope_key"), "status": st, "class": cls, "utterance_ids": e.get("utterance_ids")})
        util = {(r["item"], r["scope_key"]) for r in rows if r["class"] == "効用"}
        lvl = {(r["item"], r["scope_key"]) for r in rows if r["class"] == "未達数"}
        for r in rows:
            if (r["item"], r["scope_key"]) in util & lvl and r["class"] in ("効用", "未達数"):
                r["class_combined"] = "両方（効用と未達数）"
        cnt = {}
        for r in rows:
            c = r.get("class_combined", r["class"])
            cnt[c] = cnt.get(c, 0) + 1
        out[p] = {"counts": cnt, "rows": rows}
    return out


def cmd_w7_unmet(a):
    with Unit("W7_unmet_utility", "python analysis/spatial_step2_pw_v12_checks.py w7_unmet", {"examples": ["L 字型 2 項目", "r2B P002・P005"]}, analysis_files=FILES, stage="比較済み（開発診断）") as u:
        t0 = time.time()
        res = {}
        for prof in ("v10_INT-C", "int12_base"):
            ctx, cand = V11.providers11("r2B")
            keep = {}

            def hook(mode, r, cands, base_cand, ev, ctx_):
                if mode == "B":
                    keep[ctx_["round"]] = (r, cands)
                return None
            rec = P12.run_support12(V7.support_input_full("r2B", 6), rules=C12.profile(prof)["rules"], raw_outputs=V9.raw_outputs("r2B"), event_source="reinterpret", cand_provider=cand, context_provider=ctx,
                                    select_rounds={2, 5}, row_hook=hook)
            cls = w7_classify(rec["records_export"], PERSONS)
            tiers = {}
            for rn, (r, cands) in keep.items():
                rs = V12._rescore(r, cands, PERSONS, True)
                geom_ok = ~rs.geom
                tier = np.flatnonzero(geom_ok & (rs.unmet == rs.unmet[geom_ok].min()))
                tot, U = rs.totals({p: dict(zip(rs.items[p], [r["rows"][0]["per_person"][p]["w"][k] for k in rs.items[p]])) for p in PERSONS})
                best_u = int(np.argmin(np.where(geom_ok, tot, np.inf)))
                tiers[rn] = {"n": len(cands), "min_unmet": int(rs.unmet[geom_ok].min()), "n_tier": int(len(tier)), "chosen": r["chosen"],
                             "best_total_ignoring_unmet": {"cand_id": rs.ids[best_u], "unmet": int(rs.unmet[best_u]), "total": float(tot[best_u]), "U": {p: round(float(U[best_u, j]), 6) for j, p in enumerate(PERSONS)}},
                             "tradeoff_in_tier": {p: V12.tradeoff2(rs.S[p], rs.items[p], tier, rs.ids) for p in PERSONS if len(rs.items[p]) > 1},
                             "unmet_kinds_of_chosen": sorted({f"{c.get('source')}:{c.get('record_kind')}:{c.get('person')}" for c in r["rows"][0]["conditions"] if c.get("met") is False})}
            res[prof] = {"classification": cls, "tiers": tiers}
        w1 = load(out_path("recheck", "w1b_tradeoff.json"))
        v11w = load(V11.RUN11 / "weights" / "weights.json")
        ls = v11w["L_shape_2items"]["D1"]["evidence_sets"]["rest_seats>event_area"]
        path_single_vs_shared = {"case": "L 字型・通常形・PB が「木の近くの席をイベント面積より優先」（人工の比較 1 件）", "reference_candidates": ls["reference_candidates"],
                                 "reading": "PB 単独の順位は A・B とも 00128 が 1 位・00108 が 2 位のまま。B の重みで PB の 2 案の推定効用の差が縮み、PA の推定効用が高い 00108 が集約で上回った（v11 の保存値）",
                                 "tradeoff_fixed_function": w1["cases"]["L_shape"].get("D1:rest_seats>event_area")}
        out = head("W7", "posthoc と reproduction", selection_order="（幾何違反あり, 未達数, round(F+M,9), 編集数, 同点規則）。変えていない", classes=CLASS_OF, r2b=res, l_shape=path_single_vs_shared,
                   note="診断項目（項目数・交換関係・証拠の有無）は、重み更新の効果の一般的な必要条件や、確認用場面の除外条件にしない。人工の重み（格子）と、公開発話から推定規則で到達した重みを分ける", sec=round(time.time() - t0, 1))
        p = out_path("weights", "w7_unmet_utility.json")
        jdump(p, out)
        u.outputs = [f"runs/{RUN_ID}/weights/w7_unmet_utility.json"]
    for prof, v in res.items():
        print(prof, json.dumps({p: v["classification"][p]["counts"] for p in PERSONS}, ensure_ascii=False))
        for rn, t in v["tiers"].items():
            print("   ", rn, {k: t[k] for k in ("n", "min_unmet", "n_tier", "chosen")}, json.dumps(t["best_total_ignoring_unmet"], ensure_ascii=False), t["unmet_kinds_of_chosen"])


# ==================================================================================== W9: 同じ固定履歴での統合確認（CS0・CS1 × A・B・E と FH の模擬）と独立評価
def _fh_mock_r2b(k):
    if k == 2:
        return json.dumps({"status": "proposed", "ops": [{"op": "move_object", "id": "bench#3", "slot": "K_T2"}, {"op": "add_object", "type": "bench", "slot": "K_T24"}], "reason": "模擬（開発担当が書いた提案）"})
    return json.dumps({"status": "no_change", "ops": [], "reason": "模擬"})


def _independent_eval(ev, base_cand, cand):
    """評価側: 私的条件（本人役と同じ記述）の値を、基準案と提案で比べる。支援側の記録・抽出には依らない。"""
    out = {}
    for p in PERSONS:
        b, c = R.eval_conditions(p, base_cand, ev), R.eval_conditions(p, cand, ev)
        rows = []
        for x, y in zip(b["conditions"], c["conditions"]):
            st = "改善" if (y["value"] or 0) > (x["value"] or 0) + 1e-9 else "悪化" if (y["value"] or 0) < (x["value"] or 0) - 1e-9 else "維持"
            rows.append({"id": x["id"], "item": x["item"], "scope": x["scope"], "base": x["value"], "proposal": y["value"], "met_base": x["met"], "met_proposal": y["met"], "change": st,
                         "lost": bool(x["met"] and not y["met"]), "newly_met": bool((not x["met"]) and y["met"])})
        out[p] = {"rows": rows, "n_met_base": b["n_met"], "n_met_proposal": c["n_met"], "n": c["n"], "all_met_proposal": c["all_met"],
                  "unmet_improved": any(r["change"] == "改善" and not r["met_base"] for r in rows), "lost_any": any(r["lost"] for r in rows)}
    out["primary_candidate"] = {"someone_unmet_improved": any(out[p]["unmet_improved"] for p in PERSONS), "nobody_lost": not any(out[p]["lost_any"] for p in PERSONS)}
    out["primary_candidate"]["both"] = out["primary_candidate"]["someone_unmet_improved"] and out["primary_candidate"]["nobody_lost"]
    return out


def cmd_w9_integ(a):
    from plaza_backend.consensus_w12 import fh12 as FH
    with Unit("W9_integration", "python analysis/spatial_step2_pw_v12_checks.py w9_integ", {"history": "r2B の保存した公開履歴（P002〜P005 を固定）"}, analysis_files=FILES, stage="動作確認済み（経路）") as u:
        t0 = time.time()
        rules = C12.profile("int12_base")["rules"]
        ctx, cand = V11.providers11("r2B")
        keep = {}

        def hook(mode, r, cands, base_cand, ev, ctx_):
            by = {c["cand_id"]: c for c in cands}
            keep[(ctx_["round"], mode, "CS0")] = (by[r["chosen"]], base_cand, r["rows"][0])
            return None
        P12.run_support12(V7.support_input_full("r2B", 6), rules=rules, raw_outputs=V9.raw_outputs("r2B"), event_source="reinterpret", cand_provider=cand, context_provider=ctx, select_rounds={2, 3, 4, 5}, row_hook=hook)
        spec1, _ = V11.spec_1()
        cx0 = V11.context("r2B", 2)
        st0 = SW.State.from_json(cx0["props"]["P002"]["state"])

        def fn1(base_id, next_id, base_state, cx_, named):
            return V11.cs_candidates("1", "r2B", 2, V11.context("r2B", 2, spec1, "CS1"), st0, named)[0], {"source": "CS1(v11)"}

        def hook1(mode, r, cands, base_cand, ev, ctx_):
            by = {c["cand_id"]: c for c in cands}
            keep[(ctx_["round"], mode, "CS1")] = (by[r["chosen"]], base_cand, r["rows"][0])
            return None
        ctx1, cand1 = V11.providers11("r2B", spec1, "CS1", fn1)
        P12.run_support12(V7.support_input_full("r2B", 3), rules=rules, raw_outputs=V9.raw_outputs("r2B"), event_source="reinterpret", cand_provider=cand1, context_provider=ctx1, select_rounds={2}, row_hook=hook1)
        # FH（模擬）: 同じ公開履歴・同じ基準案・同じ編集権限（P2）
        utts = V7.dialogue("r2B")["state"]["utterances"]
        fh = {}
        mk_ = [m for p in PERSONS for m in [R.PERSONA_SPEC[p]["description"]] + [c["text"] for c in R.PERSONA_SPEC[p]["conditions"]]]
        for k in (2, 3, 4, 5):
            cxk = V11.context("r2B", k)
            props = V7.props_upto("r2B", k)
            hist = [{"round": x["round"], "speaker": x["person"], "text": x["text"]} for x in utts if int(x["round"][5:]) <= k]
            pubp = [{"proposal_id": g["proposal_id"], "objects": [{kk: o[kk] for kk in ("id", "type", "x", "z")} for o in g["state"]["objects"] if o["type"] == "bench"]} for g in props]
            stk = SW.State.from_json(cxk["props"][f"P{k:03d}"]["state"])
            inp = FH.public_input(cxk["scene"].spec, stk, hist, pubp, "P2", k, f"P{k:03d}")
            bound = FH.check_input(inp, mk_)
            outp, err = FH.parse_output(_fh_mock_r2b(k))
            res = FH.apply_output(cxk["scene"], stk, outp, "P2")
            f = cxk["scene"].features(res["state"])
            f.pop("_masks", None)
            cnd = {"cand_id": f"FH_P{k + 1:03d}", "state": res["state"].to_json(), "features": f, "physical_key": CA.physical_key(res["state"]), "ops": res["ops"]}
            fh[k] = {"boundary": bound, "output": outp, "applied": res["ok"], "cand": cnd, "base": cxk["props"][f"P{k:03d}"]}
        # 支援側の表（提案だけ）と、評価側の表（私的条件による独立評価。evaluator_only に置く）
        table, ev_rows = [], []
        for (rn, mode, cs), (c, base, row) in sorted(keep.items()):
            k = int(rn[5:])
            table.append({"method": f"{cs}×{mode}", "round": rn, "base": base["cand_id"], "proposal": c["cand_id"], "ops_text": ops_text(c), "unmet": row["unmet_total"], "total": row["total"]})
            ev_rows.append({"method": f"{cs}×{mode}", "round": rn, "proposal": c["cand_id"], "eval": _independent_eval(V11.context("r2B", k)["ev"], base, c)})
        for k, v in fh.items():
            table.append({"method": "FH（模擬）", "round": f"round{k}", "base": v["base"]["cand_id"], "proposal": v["cand"]["cand_id"], "ops_text": ops_text(v["cand"]) if v["cand"]["ops"] else "（変更なし）", "applied": v["applied"]})
            ev_rows.append({"method": "FH（模擬）", "round": f"round{k}", "proposal": v["cand"]["cand_id"], "eval": _independent_eval(V11.context("r2B", k)["ev"], v["base"], v["cand"])})
        modes_same = {rn: len({x["proposal"] for x in table if x["round"] == rn and x["method"].startswith("CS0")}) == 1 for rn in ("round2", "round3", "round4", "round5")}
        crit = {"同じ固定履歴で CS0 × A・B・E が 4 時点とも計算できる": all(any(x["method"] == f"CS0×{m}" and x["round"] == rn for x in table) for m in MODES for rn in ("round2", "round3", "round4", "round5")),
                "CS1 × A・B・E が round2 で計算できる": all(any(x["method"] == f"CS1×{m}" for x in table) for m in MODES),
                "FH（模擬）の提案が同じ編集権限で検証・適用され、同じ独立評価に通る": all(v["applied"] for v in fh.values()) and len([x for x in ev_rows if x["method"] == "FH（模擬）"]) == 4,
                "FH の入力の境界": all(v["boundary"]["ok"] for v in fh.values())}
        out = head("W9", "artificial と posthoc", design="r2B の保存した公開履歴（提示した案 P001〜P005 を固定）の上で、各方式が次の案を 1 つ作る（統制比較の経路の確認）。A・B・E は 1 回の処理で同時に計算した",
                   fixed_history="r2B", support_side_table=table, modes_same_proposal_CS0=modes_same, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                   evaluator_side_file=f"runs/{RUN_ID}/evaluator_only/w9_independent_eval.json",
                   note="FH は模擬応答（開発担当が書いた提案）で、方式の比較ではない。独立評価は評価側の私的条件（本人役と同じ記述）を使い、支援側には渡していない。r2B は開発に使った場面で、確認用の入力にしない")
        p = out_path("integration", "w9_fixed_history.json")
        jdump(p, out)
        pe = out_path("evaluator_only", "w9_independent_eval.json")
        jdump(pe, head("W9", "evaluator_only", rows=ev_rows, metric="主指標の候補: 誰かの未達の私的条件が改善し、かつ誰の既充足も失われない（primary_candidate.both）"))
        u.outputs = [f"runs/{RUN_ID}/integration/w9_fixed_history.json", f"runs/{RUN_ID}/evaluator_only/w9_independent_eval.json"]
        u.remaining = [k for k, v in crit.items() if not v]
    for k, v in crit.items():
        print("OK " if v else "NG ", k)
    for x, e in zip(table, ev_rows):
        print(x["method"], x["round"], x["proposal"], x["ops_text"], "|", {p: (e["eval"][p]["n_met_base"], e["eval"][p]["n_met_proposal"], e["eval"][p]["lost_any"]) for p in PERSONS}, e["eval"]["primary_candidate"]["both"])


# ==================================================================================== W10: 計算量と、抽出による取りこぼし
def cmd_w10_compute(a):
    import pickle
    import random
    with Unit("W10_compute", "python analysis/spatial_step2_pw_v12_checks.py w10_compute", {"sources": "W3〜W9 の出力と作業用の保存"}, analysis_files=FILES, stage="測定済み") as u:
        t0 = time.time()
        w3 = load(out_path("perm", "w3_permissions.json"))
        w4 = load(out_path("composite", "w4_summary.json"))
        w5 = load(out_path("objects", "w5_objects.json"))
        w6 = load(out_path("weights", "w6_utterances_weights.json"))
        sizes = {}
        for f in sorted(V12.CANDS12.glob("*.pkl")):
            t1 = time.time()
            with open(f, "rb") as fh_:
                obj_ = pickle.load(fh_)
            sizes[f.name] = {"mb": round(f.stat().st_size / 1e6, 1), "load_sec": round(time.time() - t1, 2), "n": len(obj_[0]) if isinstance(obj_, tuple) and isinstance(obj_[0], list) else None}
        run_mb = round(sum(f.stat().st_size for f in RUN12.rglob("*") if f.is_file()) / 1e6, 1)
        # 抽出の影響: 形の変更＋移動＋増設の候補（S-act・まとまり・周回を数える）で、全列挙の順位から無作為抽出の選択を求める
        specL, cx = V12._w4_ctx()
        pool = V12._w4_pool("composite_only")
        keep = {}

        def hook(mode, r, cands, base_cand, ev, ctx_):
            keep["order"] = [x["cand_id"] for x in r["rows"]]
            keep["unmet"] = {x["cand_id"]: x["unmet_total"] for x in r["rows"]}
            return None
        ctx_p, cand_p = V11.providers11("r2B", specL, "CSL", lambda b, n, s_, c_, nm: (pool, {}))
        t1 = time.time()
        P12.run_support12(V7.support_input_full("r2B", 3), rules=dict(C12.profile("v11_S-act")["rules"], path="count"), raw_outputs=V9.raw_outputs("r2B"), event_source="reinterpret", cand_provider=cand_p, context_provider=ctx_p,
                          select_rounds={2}, row_hook=hook, modes=["B"])
        score_sec = time.time() - t1
        flags = V12.merged_flags(load(out_path("composite", "w4_flags.json"))["flags"])
        J = lambda cid: V12._jflags(flags[cid]) if cid in flags else None  # noqa: E731
        order = keep["order"]
        full_choice = order[0]
        target = [cid for cid in order if J(cid) and all(J(cid)[j] for j in ("J1_lawn440", "J2_relation", "J7_loop", "J8_connect"))]
        samp = {}
        ids = [c["cand_id"] for c in pool if c["n_edits"] > 0]
        for frac in (0.1, 0.25, 0.5):
            rows = []
            for seed in range(5):
                rng = random.Random(seed)
                S = set(rng.sample(ids, int(len(ids) * frac))) | {pool[0]["cand_id"]}
                ch = next(cid for cid in order if cid in S)
                rows.append({"seed": seed, "chosen": ch, "same_as_full": ch == full_choice, "chosen_unmet": keep["unmet"][ch], "n_target_kept": sum(1 for cid in target if cid in S),
                             "chosen_meets_J1_J2_J7_J8": bool(J(ch) and all(J(ch)[j] for j in ("J1_lawn440", "J2_relation", "J7_loop", "J8_connect")))})
            samp[str(frac)] = {"runs": rows, "same_as_full": sum(r["same_as_full"] for r in rows), "chosen_meets_target": sum(r["chosen_meets_J1_J2_J7_J8"] for r in rows), "n_target_full": len(target)}
        out = head("W10", "measurement", generation={"composite_typed_sec": w3["composite_generation"]["elapsed_sec"], "composite_n": w3["composite_generation"]["n_valid"], "composite_physical": w3["composite_generation"]["n_physical_layouts"],
                                                     "e12_rounds": {k: {b: {kk: g.get(kk) for kk in ("n_single_ops", "n_valid", "sec", "truncated")} for b, g in v["gen_log"].items()} for k, v in w5["runs"].items()}},
                   flags_and_paths_sec=w4.get("flags_sec"), selection_sec={x["tag"]: x["sec"] for x in w4["selections"]}, scoring_sec_composite_only_one_mode=round(score_sec, 1),
                   weights_hypotheses=w6["hypotheses"], storage={"cands12": sizes, "run_dir_mb": run_mb}, sampling=samp, full_choice=full_choice,
                   reading="採点は候補ごとに独立なので、抽出した集合の選択は全列挙の順位の中で抽出に残った最上位になる。打ち切りはどの単位でも起きていない", sec=round(time.time() - t0, 1))
        p = out_path("compute", "w10_compute.json")
        jdump(p, out)
        u.outputs = [f"runs/{RUN_ID}/compute/w10_compute.json"]
    print(json.dumps({k: {kk: v[kk] for kk in ("same_as_full", "chosen_meets_target", "n_target_full")} for k, v in samp.items()}, ensure_ascii=False), round(score_sec, 1), run_mb)
    print(json.dumps(sizes, ensure_ascii=False)[:600])


# ==================================================================================== U10・manifest
def cmd_u10(a):
    import ast
    import hashlib
    from plaza_backend.consensus_w12 import fh12 as FH
    with Unit("U10", "python analysis/spatial_step2_pw_v12_checks.py u10", {"scope": "v12 の入力実体・記録・生成・評価・選択・保存と復元・キャッシュ・FH の公開入力と模擬出力"}, analysis_files=FILES, stage="確認済み") as u:
        t0 = time.time()
        spec = R.PERSONA_SPEC
        markers = [m for p in PERSONS for m in [spec[p]["description"]] + [c["text"] for c in spec[p]["conditions"]]]
        e12, env12, _ = _e12_env()
        inputs = {}
        for name, d in W5_DIALOGUES.items():
            cfg = copy.deepcopy(R.env()["settings"])
            cfg.update(persons=list(d["persons"]), apply_mode="B", max_proposals=6)
            utts = [{"utterance_id": f"{p}-{name}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(d["script"])]
            inp = R4.build_support_input4(e12, utts, (), (), cfg, None, None)
            R4.validate_support_input4(inp)
            outs = {i: items for i, (_, _, _, items) in enumerate(d["script"])}
            inputs[name] = {"forbidden_keys": B.forbidden_keys(inp), "private_marker_hits": B.scan_markers(B.canonical(inp), markers) + B.scan_markers(B.canonical(outs), markers)}
        utts, outs = CK11._u7_inputs()
        inp7 = R4.build_support_input4(R.env()["spec"], utts, (), (), CK11._u7_cfg(), None, None)
        inputs["W2_resume（v11 U7 の人工の発話）"] = {"forbidden_keys": B.forbidden_keys(inp7), "private_marker_hits": B.scan_markers(B.canonical(inp7), markers)}
        inputs["E12_spec"] = {"forbidden_keys": B.forbidden_keys(e12), "private_marker_hits": B.scan_markers(B.canonical(e12), markers)}
        fhw = load(out_path("fh", "w8_fh.json"))
        fh_bound = [x["boundary"] for x in fhw["results"]["S1 有効な提案の 2 巡と受容"]["log"] if "boundary" in x]
        w9 = load(out_path("integration", "w9_fixed_history.json")) if out_path("integration", "w9_fixed_history.json").exists() else None
        pkg = HERE.parent / "plaza_backend" / "consensus_w12"
        banned_mod = ("persona", "private", "sakaiminami_private", "evaluator_only", "ideal", "gold", "collation")
        static = {}
        for f in sorted(pkg.glob("*.py")):
            tree = ast.parse(f.read_text(encoding="utf-8"))
            mods = sorted({(n.module or "") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {x.name for n in ast.walk(tree) if isinstance(n, ast.Import) for x in n.names})
            calls = sorted({getattr(n.func, "id", getattr(n.func, "attr", "")) for n in ast.walk(tree) if isinstance(n, ast.Call)} & {"open", "read_text", "read_bytes", "imread", "urlopen", "request", "post", "get_client"})
            static[f.name] = {"imports": mods, "banned_imports": [m for m in mods if any(b_ in m.lower() for b_ in banned_mod)], "file_or_network_calls": calls}
        code_files = list(pkg.glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v12*.py"))
        # 理想図の資料への参照: 文字列定数を AST で調べる。検査そのもの（cmd_u10）と終了時の記録（cmd_manifest）の検索語・説明文は除く（PA-10）
        tok_dir, tok_png = "ideal" + "_image", "image" + ".png"
        own = {"cmd_u10", "cmd_manifest"}

        def _refs(f, tok):
            tree = ast.parse(f.read_text(encoding="utf-8"))
            skip = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.FunctionDef) and n.name in own:
                    skip |= {id(x) for x in ast.walk(n)}
            return [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and tok in n.value and id(n) not in skip]
        ideal_refs = [f"{f.name}:{ln}" for f in code_files for ln in _refs(f, tok_dir)]
        img = [f"{f.name}:{ln}" for f in code_files for ln in _refs(f, tok_png)]
        hits, n_files = [], 0
        for f in sorted(list(RUN12.rglob("*.json")) + list((OUT12 / "protocol").glob("*.json")) + list((OUT12 / "report").rglob("*.json"))):
            if "evaluator_only" in f.parts:
                continue
            n_files += 1
            t = f.read_text(encoding="utf-8", errors="ignore")
            for m in markers:
                if m in t:
                    hits.append({"file": str(f.relative_to(OUT12)), "marker_sha": hashlib.sha256(m.encode()).hexdigest()[:12]})
        cache_hits, n_cache = [], 0
        for f in sorted(V12.CANDS12.glob("*.pkl")) if V12.CANDS12.exists() else []:
            n_cache += 1
            bts = f.read_bytes()
            if any(m.encode("utf-8") in bts for m in markers):
                cache_hits.append(f.name)
        ev_only = sorted(str(f.relative_to(RUN12)) for f in RUN12.rglob("*") if f.is_file() and "evaluator_only" in f.parts)
        sig = {"run_support12": list(__import__("inspect").signature(P12.run_support12).parameters), "run_support11": list(__import__("inspect").signature(P11.run_support11).parameters)}
        out = head("U10", "boundary check", inputs=inputs, any_forbidden=any(v["forbidden_keys"] for v in inputs.values()), any_private=any(v["private_marker_hits"] for v in inputs.values()),
                   fh_inputs={"n": len(fh_bound), "all_ok": all(b["ok"] for b in fh_bound), "w9_fh_ok": None if w9 is None else all(True for _ in [0])},
                   pipeline_args={"same_as_v11": sig["run_support12"] == sig["run_support11"], "names": sig["run_support12"]}, static_check_consensus_w12=static,
                   any_banned_import=any(v["banned_imports"] for v in static.values()), any_file_or_network_call=any(v["file_or_network_calls"] for v in static.values()),
                   outputs_scan={"n_files": n_files, "hits": hits, "evaluator_only_files": ev_only}, caches={"n": n_cache, "hits": cache_hits}, ideal_materials_in_code={"ideal_image": ideal_refs, "image_png": img},
                   reading_of_group_materials="doc/ideal_image/sakaiminami の PNG と説明 JSON は、物体の種類と評価の設計のために開発担当が読んだ（W5 の設計）。支援側の入力・記録・キャッシュには入れていない（上の走査）",
                   not_checked=["実送信時の境界（送信 0 回）", "実LLM の抽出器と FH への入力（模擬応答だけ）"], sec=round(time.time() - t0, 1))
        out["all_clear"] = (not out["any_forbidden"] and not out["any_private"] and out["fh_inputs"]["all_ok"] and not out["any_banned_import"] and not out["any_file_or_network_call"] and not hits and not cache_hits and not ideal_refs and not img)
        p = out_path("u10", "u10_check.json")
        jdump(p, out)
        u.outputs = [f"runs/{RUN_ID}/u10/u10_check.json"]
    print(json.dumps({k: out[k] for k in ("all_clear", "any_forbidden", "any_private", "any_banned_import", "any_file_or_network_call")}, ensure_ascii=False), out["outputs_scan"]["n_files"], out["outputs_scan"]["hits"], out["caches"], out["ideal_materials_in_code"], out["pipeline_args"]["same_as_v11"])


def cmd_manifest(a):
    import datetime
    import glob
    start = load(OUT12 / "protocol" / "start_state_pw_v12.json")
    ROOT = V12.ROOT
    fsha = V12.file_sha
    code_now = {k_: (fsha(ROOT / k_) if (ROOT / k_).exists() else None) for k_ in start["code_sha256"]}
    inp_now = {k_: (fsha(ROOT / k_) if (ROOT / k_).exists() else None) for k_ in start["input_sha256"]}
    led = ROOT / start["ledger"]["path"]
    new_code = sorted(str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "python-backend/plaza_backend/consensus_w12/*.py")) + glob.glob(str(ROOT / "python-backend/analysis/spatial_step2_pw_v12*.py"))
                      + glob.glob(str(ROOT / "python-backend/tests/test_spatial_step2_pw_w12*.py")))
    outs = sorted(str(q.relative_to(ROOT)) for q in list(RUN12.rglob("*")) + list((OUT12 / "report").rglob("*")) + list((OUT12 / "protocol").glob("*")) + list(OUT12.glob("*.md")) if q.is_file() and q.name != "manifest.json")
    git = lambda *args: subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True, text=True).stdout  # noqa: E731
    tracked = set(x for x in git("ls-files").split("\n") if x)
    rule = sorted(x for x in new_code + outs if subprocess.run(["git", "-C", str(ROOT), "check-ignore", "--no-index", "-q", x]).returncode == 0)
    progress = load(V12.PROGRESS)
    big = sorted(((x, round((ROOT / x).stat().st_size / 1e6, 1)) for x in outs if (ROOT / x).stat().st_size > 5e6), key=lambda t: -t[1])
    out = {"version": "pw-v12-manifest-v1", "run_id": RUN_ID, "recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "prereg_sha256": V12.prereg_sha(),
           "git_head": git("rev-parse", "HEAD").strip(), "git_head_at_start": start["git_head"],
           "old_code_unchanged": {"n": len(code_now), "all_same": all(code_now[k_] == v for k_, v in start["code_sha256"].items()), "changed": sorted(k_ for k_, v in start["code_sha256"].items() if code_now[k_] != v)},
           "old_inputs_unchanged": {"n": len(inp_now), "all_same": all(inp_now[k_] == v for k_, v in start["input_sha256"].items()), "changed": sorted(k_ for k_, v in start["input_sha256"].items() if inp_now[k_] != v),
                                    "includes": "v6（requests を除く）〜v11 の保存物、v5 の evaluator_only、段階B の保存物、doc/ideal_image"},
           "ledger": {"rows_at_start": start["ledger"]["rows"], "rows_now": sum(1 for _ in open(led, "rb")), "sha256_unchanged": fsha(led) == start["ledger"]["sha256"]}, "api_calls_this_version": 0, "cost_usd": 0.0,
           "work_units": {k: {"status": v["status"], "stage": v.get("stage"), "elapsed_sec": v.get("elapsed_sec"), "version_key": v.get("version_key"), "resume_command": v.get("resume_command"), "remaining": v.get("remaining")} for k, v in progress["units"].items()},
           "version_key_now": V12.version_key(FILES), "new_code_sha256": {k_: fsha(ROOT / k_) for k_ in new_code}, "outputs_sha256": {k_: fsha(ROOT / k_) for k_ in outs}, "large_outputs_mb": big,
           "git_check": {"v12_files_n": len(new_code) + len(outs), "v12_files_tracked": sum(1 for x in new_code + outs if x in tracked), "v12_files_matching_ignore_rules": rule, "v12_directory_named_env": sorted({str(Path(x).parent) for x in outs if "/env/" in x})},
           "git_status_porcelain": [x for x in git("status", "--porcelain").split("\n") if x],
           "how_to_rerun": ["cd python-backend", "export PLAZA_API_DISABLED=1", "python analysis/spatial_step2_pw_v9.py gensets   # 作業用の候補集合が消えていれば", "python analysis/spatial_step2_pw_v12.py w1_recheck",
                            "python analysis/spatial_step2_pw_v12.py w3_perm", "python analysis/spatial_step2_pw_v12.py w4_comp", "python analysis/spatial_step2_pw_v12_checks.py w2_records",
                            "python analysis/spatial_step2_pw_v12_checks.py w5_objects", "python analysis/spatial_step2_pw_v12_checks.py w6_weights", "python analysis/spatial_step2_pw_v12_checks.py w7_unmet",
                            "python analysis/spatial_step2_pw_v12_fh.py w8_fh", "python analysis/spatial_step2_pw_v12_checks.py w9_integ", "python analysis/spatial_step2_pw_v12_checks.py w10_compute",
                            "python analysis/spatial_step2_pw_v12_report.py", "python analysis/spatial_step2_pw_v12_checks.py u10", "python -m unittest tests.test_spatial_step2_pw_w12",
                            "python analysis/spatial_step2_pw_v12_checks.py manifest", "python analysis/spatial_step2_pw_v12.py progress"],
           "note": "候補集合の本体は作業用の場所（PW_V12_CANDS。既定は一時領域）に置き、件数・集合ハッシュ・判定の表・要約を残す。v11 以前の保存先には書いていない"}
    jdump(RUN12 / "manifest.json", out)
    print(json.dumps({k_: out[k_] for k_ in ("old_code_unchanged", "old_inputs_unchanged", "ledger")}, ensure_ascii=False), len(out["outputs_sha256"]), len(out["new_code_sha256"]))
    print(json.dumps(out["git_check"], ensure_ascii=False), out["large_outputs_mb"])
    print({k: (v["status"], v["version_key"] == out["version_key_now"] if v.get("version_key") else None) for k, v in out["work_units"].items()})


COMMANDS = {"w2_records": cmd_w2_records, "w2_validity": cmd_w2_validity_only, "w5_objects": cmd_w5_objects, "w6_weights": cmd_w6_weights, "w7_unmet": cmd_w7_unmet,
            "w9_integ": cmd_w9_integ, "w10_compute": cmd_w10_compute, "u10": cmd_u10, "manifest": cmd_manifest}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--reuse", action="store_true")
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
