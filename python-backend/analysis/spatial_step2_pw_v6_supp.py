"""pw-dev-v6 §2: v5 の保存応答による補足分析（事後・探索的。新規の送信・再採点はしない）。

目的: v5 の採点（spatial_step2_pw_v5.py の layout_compare）は、方式内で配置の選択が違った時だけ両経路の内訳を出した。
      ここでは、選択が同じ場合も含めて、指定 36 発話 × 主評価反復・確認反復 × 期待解釈の経路・実抽出の経路 について、
      A・B・E ごとの人物別の項目・重み・十分性・操作目標・推定効用・集約・編集費用・選択を保存する。
入力: v5 の保存応答（iprime3/runs/pw-i3-20261215a/support/outputs）、評価例と期待解釈（spatial_step2_pw_v5_cases.py・gold.json）、
      L字型・通常形の既存 340 候補（v3・v4・v5 と同じ生成。集合ハッシュを照合する）、v5 の処理（consensus_w5）。v5 の保存先には書かない。
出力: doc/.../pref_weights/v6/supp_v5/evaluator_only/（評価側。期待解釈を含むので支援側へ渡さない）。
共通の参照希望: 期待解釈の経路の記録から作った、両人の有効で評価できる希望（項目と範囲）と、場面の固定の尺度。
      実抽出の経路の案も同じ参照希望で測る（抽出漏れで採点対象が消えない）。
"""
import copy
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"

import spatial_step2_pw as PW  # noqa: E402
import spatial_step2_pw_v5 as V5  # noqa: E402
import spatial_step2_pw_v5_cases as CS  # noqa: E402
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w3 import pipeline3 as P3  # noqa: E402
from plaza_backend.consensus_w5 import select5 as S5  # noqa: E402

OUT6 = PW.OUT / "v6"
SUPP = OUT6 / "supp_v5" / "evaluator_only"
RUN5 = V5.D_RUNS / "pw-i3-20261215a"
MODES = V5.MODES
FEATS = V5.FEATS
SET_HASH = "0ac9662d5ea1cd3e"
PLANS3 = {"y": "P002_00128", "x": "P002_00108", "z": "P002_00131"}
REPRESENTATIVE = ("P01b", "P09b", "P20a", "P12a", "P12b", "P04b", "P05b")
CMP_T = ("importance_comparison", "situational_priority")
ITEM_JA = {"lawn_area": "芝生の広さ(m²)", "event_area": "イベントに使える広さ(m²)", "seats": "座席数", "rest_seats": "木の近くの座席数", "bench_count": "ベンチの台数"}


def jdump(path, obj):
    V5.jdump(path, obj)


def gold_of(case, interp):
    return case["gold"] if interp == "primary" else case["alts"][int(interp[3:]) - 1]["gold"]


def focus_of(gold):
    """期待解釈が示す重点項目。比較（継続・今回限り）の preferred。なければ重点不明。条件付きの譲歩は別の区分。"""
    cmp_ = [g for g in gold if g["type"] in CMP_T]
    if cmp_:
        c = cmp_[0]["comparison"]
        return {"status": "stated", "focus": c["preferred"], "over": c["over"], "type": cmp_[0]["type"], "persistence": "this_turn" if cmp_[0]["type"] == "situational_priority" else cmp_[0].get("persistence", "persistent")}
    con = [g for g in gold if g["type"] == "conditional_concession"]
    if con:
        return {"status": "concession_only", "focus": None, "note": "条件付きの譲歩だけ（比較としては使わない）。重点項目は定めない"}
    emp = [g for g in gold if g["type"] == "emphasis"]
    if emp:
        return {"status": "emphasis_without_comparator", "focus": None, "emphasized": emp[0].get("item"), "note": "比較の相手のない重視。記録だけで重みに使わない。重点項目は定めない"}
    return {"status": "unknown", "focus": None, "note": "期待解釈に優先関係の証拠がない（重点不明）"}


def word(v, vb):
    if v is None or vb is None:
        return "unevaluable"
    return "improved" if v > vb + 1e-9 else "worse" if v < vb - 1e-9 else "same"


def path_detail(case, evidence_output, source):
    """1 経路（期待解釈か実抽出）の、方式ごとの内訳。"""
    res = V5.run_case(case["ctx"], case["speaker"], case["text"], evidence_output, case["pre"], select=True, source=source)
    ctx = V5.contexts()[case["ctx"]]
    cx = ctx["cx"]
    sd, cands, base_cand, store = V5._score_detail(case["ctx"], res["event_log"])
    by = {c["cand_id"]: c for c in cands}
    og = store.op_goals_active(ctx["base"])
    o = res["outcome"]
    modes = {}
    for m in MODES:
        r, pms = sd[m]
        ch = r["by_id"][r["chosen"]]
        bs = r["by_id"][base_cand["cand_id"]]
        r_nog = S5.score5(cx["ev"], cands, pms, [], base_cand, {"tie_rule": ctx["settings"]["tie_rule"]}) if og else None
        modes[m] = {
            "chosen": r["chosen"], "chosen_matches_pipeline": r["chosen"] == o["chosen"][m], "physical_key": by[r["chosen"]]["physical_key"], "ops_text": P3.ops_text(by[r["chosen"]]["ops"]),
            "n_edits": ch["n_edits"], "features": {k: by[r["chosen"]]["features"][k] for k in FEATS}, "n_ties": r["n_ties"], "rank_of_base": r["rank"][base_cand["cand_id"]],
            "persons": {p: {"weights": pms[p]["weights"], "items_evaluable": pms[p]["items_evaluable"], "held": pms[p]["held"],
                            "subs": {k: [s["scope_key"] for s in v] for k, v in pms[p]["subs"].items()},
                            "sufficiency": {f"{k[0]}|{k[1]}": v for k, v in pms[p]["suff"].items()},
                            "comparisons_applied": pms[p]["comparisons_applied"], "situational_applied": pms[p]["situational_applied"],
                            "base": {"s": bs["per_person"][p]["s"], "detail": bs["per_person"][p]["detail"], "U": bs["per_person"][p]["U"]} if p in bs["per_person"] else None,
                            "chosen": {"s": ch["per_person"][p]["s"], "detail": ch["per_person"][p]["detail"], "U": ch["per_person"][p]["U"]} if p in ch["per_person"] else None}
                        for p in ctx["persons"]},
            "aggregate": {"base": {"F": bs["F"], "M": bs["M"], "F+M": bs["total"], "op_unmet": bs["op_unmet"]}, "chosen": {"F": ch["F"], "M": ch["M"], "F+M": ch["total"], "op_unmet": ch["op_unmet"]}},
            "op_goals_at_chosen": ch["op_goals"],
            "chosen_without_op_goals": None if r_nog is None else r_nog["chosen"],
        }
    return {"res": res, "outcome": o, "modes": modes, "cands": cands, "base_cand": base_cand, "store": store, "og": og, "sd": sd,
            "cand_check": {"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "matches_340_and_hash": len(cands) == 340 and CA.candidate_set_hash(cands) == SET_HASH,
                           "pipeline_reported": o.get("cands")}}


def reference_wishes(gpath, ctx):
    """共通の参照希望（期待解釈の経路の記録。両人の有効で評価できる希望の項目と範囲）と、保留中の希望。"""
    store = gpath["store"]
    ref, held = [], []
    for p in ctx["persons"]:
        m = store.person_model(p, "A", ctx["base"])
        for item, subs in sorted(m["subs"].items()):
            for sb in subs:
                ref.append({"person": p, "item": item, "scope_key": sb["scope_key"], "scope": sb["scope"]})
        for h in m["held"]:
            held.append({"person": p, "item": h["item"], "scope_key": h["scope_key"], "reason": h.get("reason")})
    return ref, held


def physical_on_reference(ref, ev, base_cand, cand):
    rows = []
    for w in ref:
        vb, vc = ev.value(base_cand, w["item"], w["scope"]), ev.value(cand, w["item"], w["scope"])
        rows.append({"person": w["person"], "item": w["item"], "scope_key": w["scope_key"], "base_P001": vb, "chosen": vc, "delta": None if vb is None or vc is None else round(vc - vb, 6),
                     "change": word(vc, vb), "s_base": None if vb is None else round(ev.s_of(vb, w["item"]), 6), "s_chosen": None if vc is None else round(ev.s_of(vc, w["item"]), 6)})
    return rows


def levels(case, focus, rows, speaker, n_improving, suff_items, og_rows):
    """L1〜L3（v4 の定義）と、適用できない時の区分。rows は共通の参照希望での物理量（1 経路・1 方式）。"""
    own = [r for r in rows if r["person"] == speaker]
    oth = [r for r in rows if r["person"] != speaker]
    out = {"own_other_wishes": None, "others_wishes": "judged" if oth else "no_evaluable_wish_of_other", "op_goals": {"met": sum(1 for g in og_rows if g.get("met") is True), "unmet": sum(1 for g in og_rows if g.get("met") is False),
                                                                                                                             "not_counted": sum(1 for g in og_rows if "met" not in g)}}
    if focus["status"] != "stated":
        out.update(category={"unknown": "重点不明", "concession_only": "重点不明（条件付きの譲歩だけ）", "emphasis_without_comparator": "重点不明（比較の相手のない重視）"}[focus["status"]], L1=None, L2=None, L3=None)
        out["own_changes"] = {f"{r['item']}|{r['scope_key']}": r["change"] for r in own}
        out["others_changes"] = {f"{r['person']}:{r['item']}|{r['scope_key']}": r["change"] for r in oth}
        return out
    f = [r for r in own if r["item"] == focus["focus"]]
    nf = [r for r in own if r["item"] != focus["focus"]]
    if not f:
        out.update(category="比較不能（重点項目が本人の評価できる参照希望にない）", L1=None, L2=None, L3=None)
        return out
    if any(r["change"] == "unevaluable" for r in f):
        out.update(category="未評価（範囲が未確定）", L1=None, L2=None, L3=None)
        return out
    L1 = all(r["change"] == "improved" for r in f)
    L2 = L1 and all(r["change"] in ("same", "improved") for r in oth)
    L3 = L2 and all(r["change"] in ("same", "improved") for r in nf)
    cat = "L1 成立" if L1 else ("既に十分（重点項目に十分性の記録がある）" if focus["focus"] in suff_items else "候補不足（重点項目を改善する候補が候補集合にない）" if n_improving == 0
                              else "改善する候補はあるが選ばれなかった")
    out.update(category=cat, L1=L1, L2=L2, L3=L3, focus_values=[{"scope_key": r["scope_key"], "base": r["base_P001"], "chosen": r["chosen"], "change": r["change"]} for r in f],
               n_candidates_improving_focus=n_improving, own_changes={f"{r['item']}|{r['scope_key']}": r["change"] for r in nf},
               others_changes={f"{r['person']}:{r['item']}|{r['scope_key']}": r["change"] for r in oth})
    return out


def compact_modes(pd):
    return {m: {k: v for k, v in d.items()} for m, d in pd["modes"].items()}


def run():
    t0 = time.time()
    ctx = V5.contexts()["LS1"]
    cx = ctx["cx"]
    ev = cx["ev"]
    saved = V5.load(RUN5 / "evaluator_only" / "score_by_call.json")
    cmap = V5.load(V5.D_EVAL / "call_map.json")
    by_case_rep = {(v["case"], v["rep"]): k for k, v in cmap.items()}
    cases = [c for c in CS.new_cases() if c.get("select")]
    assert len(cases) == 36 and all(c["ctx"] == "LS1" for c in cases)
    gold_cache = {}
    rows, details = [], {}
    for case in cases:
        for rep in (1, 2):
            cid = by_case_rep[(case["key"], rep)]
            out = V5.load(RUN5 / "support" / "outputs" / f"{cid}.json")
            srow = saved[f"{case['key']}#{rep}"]
            interp = srow["compared_gold_interpretation"]
            gk = (case["key"], interp)
            if gk not in gold_cache:
                gold_cache[gk] = path_detail(case, V5.gold_output(case, gold_of(case, interp)), "iprime_mock")
            gp = gold_cache[gk]
            lp = path_detail(case, out["output"], "iprime_llm")
            ref, held = reference_wishes(gp, ctx)
            focus = focus_of(gold_of(case, interp))
            base_c = gp["base_cand"]
            by = {c["cand_id"]: c for c in gp["cands"]}
            n_impr = None
            if focus["status"] == "stated":
                fw = [w for w in ref if w["person"] == case["speaker"] and w["item"] == focus["focus"]]
                n_impr = sum(1 for c in gp["cands"] if fw and all((ev.value(c, w["item"], w["scope"]) or -1e18) > ev.value(base_c, w["item"], w["scope"]) + 1e-9 for w in fw))
            per = {}
            for pname, pd in (("expected", gp), ("llm", lp)):
                suff_items = {k.split("|")[0] for k in pd["modes"]["B"]["persons"][case["speaker"]]["sufficiency"]}
                per[pname] = {}
                for m in MODES:
                    md = pd["modes"][m]
                    phys = physical_on_reference(ref, ev, base_c, by[md["chosen"]])
                    per[pname][m] = {"chosen": md["chosen"], "physical_key": md["physical_key"], "features": md["features"], "reference_wishes": phys,
                                     "levels": levels(case, focus, phys, case["speaker"], n_impr, suff_items, md["op_goals_at_chosen"]),
                                     "U_base": {p: (d["base"] or {}).get("U") for p, d in md["persons"].items()}, "U_chosen": {p: (d["chosen"] or {}).get("U") for p, d in md["persons"].items()},
                                     "weights": {p: d["weights"] for p, d in md["persons"].items()}, "F_base": md["aggregate"]["base"]["F"], "F_chosen": md["aggregate"]["chosen"]["F"],
                                     "M_chosen": md["aggregate"]["chosen"]["M"], "op_unmet_chosen": md["aggregate"]["chosen"]["op_unmet"], "layout_changed_from_base": md["chosen"] != base_c["cand_id"]}
            # 保存値との照合
            sel = srow.get("selection") or {}
            chk = {"candidate_set_340_and_hash": gp["cand_check"]["matches_340_and_hash"] and lp["cand_check"]["matches_340_and_hash"],
                   "llm_chosen_matches_saved": {m: lp["modes"][m]["chosen"] for m in MODES} == sel.get("llm_path"),
                   "expected_chosen_matches_saved": {m: gp["modes"][m]["chosen"] for m in MODES} == sel.get("gold_path"),
                   "llm_features_match_saved": {m: lp["modes"][m]["features"] for m in MODES} == sel.get("features_llm"),
                   "expected_features_match_saved": {m: gp["modes"][m]["features"] for m in MODES} == sel.get("features_gold"),
                   "llm_outcome_matches_saved": all(lp["outcome"].get(k) == srow["outcome"].get(k) for k in V5.ALL_CMP_KEYS),
                   "full_scoring_agrees_with_pipeline": all(lp["modes"][m]["chosen_matches_pipeline"] and gp["modes"][m]["chosen_matches_pipeline"] for m in MODES),
                   "physical_key_same_id_same_key": all(by[lp["modes"][m]["chosen"]]["physical_key"] == lp["modes"][m]["physical_key"] for m in MODES)}
            chk["all_ok"] = all(chk.values())
            diff_paths = {
                "records": V5._diff(lp["outcome"], gp["outcome"], V5.REC_KEYS), "weights": V5._diff(lp["outcome"], gp["outcome"], V5.W_KEYS), "goals": V5._diff(lp["outcome"], gp["outcome"], V5.GOAL_KEYS),
                "next_turn": V5._diff(lp["outcome"], gp["outcome"], V5.NEXT_KEYS),
                "chosen": [m for m in MODES if lp["modes"][m]["chosen"] != gp["modes"][m]["chosen"]],
                "U_chosen": {m: {p: (None if per["llm"][m]["U_chosen"][p] is None or per["expected"][m]["U_chosen"][p] is None else round(per["llm"][m]["U_chosen"][p] - per["expected"][m]["U_chosen"][p], 9))
                                 for p in ctx["persons"]} for m in MODES},
                "F_chosen": {m: round(per["llm"][m]["F_chosen"] - per["expected"][m]["F_chosen"], 9) for m in MODES}}
            diff_paths["any_internal_difference"] = bool(diff_paths["records"] or diff_paths["weights"] or diff_paths["goals"] or diff_paths["next_turn"] or diff_paths["chosen"]
                                                         or any(abs(v) > 1e-9 for m in MODES for v in diff_paths["U_chosen"][m].values() if v is not None))
            modes_cmp = {}
            for pname in ("expected", "llm"):
                A, Bm, E = (per[pname][m] for m in MODES)
                modes_cmp[pname] = {"A_vs_B_differ": A["chosen"] != Bm["chosen"], "B_vs_E_differ": Bm["chosen"] != E["chosen"], "A_vs_E_differ": A["chosen"] != E["chosen"],
                                    "pair_A_B": [A["chosen"], Bm["chosen"]],
                                    "B_minus_A_on_reference": [{"person": a["person"], "item": a["item"], "scope_key": a["scope_key"], "A": a["chosen"], "B": b["chosen"],
                                                                "delta": None if a["chosen"] is None or b["chosen"] is None else round(b["chosen"] - a["chosen"], 6)}
                                                               for a, b in zip(A["reference_wishes"], Bm["reference_wishes"])] if A["chosen"] != Bm["chosen"] else []}
            row = {"case": case["key"], "rep": rep, "rep_role": "主評価反復" if rep == 1 else "確認反復", "call_id": cid, "pair": case["pair"], "group": case["group"], "speaker": case["speaker"], "text": case["text"],
                   "expected_interpretation": interp, "focus": focus, "reference_held_wishes": held, "check_against_saved": chk, "expected_vs_llm": diff_paths, "mode_comparison": modes_cmp,
                   "paths": per, "evidence_acceptable": (srow.get("evidence_score") or {}).get("acceptable"), "state_ok": srow.get("state_ok")}
            rows.append(row)
            details[f"{case['key']}#{rep}"] = {"case": case["key"], "rep": rep, "call_id": cid, "utterance": case["text"], "speaker": case["speaker"], "pre": case["pre"],
                                               "llm_evidence": (out.get("output") or {}).get("evidence"), "expected_evidence": gold_of(case, interp),
                                               "llm_events": [{"kind": e["kind"], "target": e.get("target"), "direction": e.get("direction"), "comparison": e.get("comparison"), "valid": e.get("valid"),
                                                               "usable": e.get("usable"), "quantity": e.get("quantity"), "goal_type": e.get("goal_type")} for e in lp["res"]["events"]],
                                               "record_changes_llm": [{k: c.get(k) for k in ("kind", "class", "changed")} for c in lp["res"]["round"]["record_changes"] if c["utterance_id"] == "T1"],
                                               "expected": compact_modes(gp), "llm": compact_modes(lp), "outcome_expected": gp["outcome"], "outcome_llm": lp["outcome"]}
    # ---------------------------------------------------------------- 集計
    base_c = next(iter(gold_cache.values()))["base_cand"]
    by = {c["cand_id"]: c for c in next(iter(gold_cache.values()))["cands"]}

    def tally(rep):
        rr = [r for r in rows if r["rep"] == rep]
        t = {"n": len(rr), "all_checks_ok": sum(1 for r in rr if r["check_against_saved"]["all_ok"]),
             "expected_vs_llm": {"chosen_differs": sum(1 for r in rr if r["expected_vs_llm"]["chosen"]), "records_differ": sum(1 for r in rr if r["expected_vs_llm"]["records"]),
                                 "weights_differ": sum(1 for r in rr if r["expected_vs_llm"]["weights"]), "goals_differ": sum(1 for r in rr if r["expected_vs_llm"]["goals"]),
                                 "next_turn_differs": sum(1 for r in rr if r["expected_vs_llm"]["next_turn"]),
                                 "any_internal_difference": sum(1 for r in rr if r["expected_vs_llm"]["any_internal_difference"]),
                                 "same_layout_but_internal_difference": [r["case"] for r in rr if not r["expected_vs_llm"]["chosen"] and r["expected_vs_llm"]["any_internal_difference"]]}}
        for pname in ("expected", "llm"):
            ab = [r for r in rr if r["mode_comparison"][pname]["A_vs_B_differ"]]
            t[f"modes_{pname}"] = {"A_vs_B_differ": len(ab), "B_vs_E_differ": sum(1 for r in rr if r["mode_comparison"][pname]["B_vs_E_differ"]),
                                   "A_vs_B_cases": [r["case"] for r in ab], "distinct_layout_pairs_A_B": sorted({tuple(r["mode_comparison"][pname]["pair_A_B"]) for r in ab}),
                                   "layout_changed_from_base": {m: sum(1 for r in rr if r["paths"][pname][m]["layout_changed_from_base"]) for m in MODES}}
            lv = {}
            for m in MODES:
                cats = {}
                for r in rr:
                    c = r["paths"][pname][m]["levels"]["category"]
                    cats[c] = cats.get(c, 0) + 1
                st = [r for r in rr if r["focus"]["status"] == "stated"]
                lv[m] = {"category_counts": cats, "focus_stated": len(st), "L1": sum(1 for r in st if r["paths"][pname][m]["levels"]["L1"]), "L2": sum(1 for r in st if r["paths"][pname][m]["levels"]["L2"]),
                         "L3": sum(1 for r in st if r["paths"][pname][m]["levels"]["L3"]),
                         "changed_but_focus_not_improved": [{"case": r["case"], "chosen": r["paths"][pname][m]["chosen"], "focus": r["focus"]["focus"], "focus_values": r["paths"][pname][m]["levels"].get("focus_values")}
                                                            for r in st if r["paths"][pname][m]["layout_changed_from_base"] and r["paths"][pname][m]["levels"]["L1"] is False]}
            t[f"levels_{pname}"] = lv
        return t
    plans = {k: {"cand_id": v, "physical_key": by[v]["physical_key"], "ops_text": P3.ops_text(by[v]["ops"]), "features": {f: by[v]["features"][f] for f in FEATS},
                 "delta_vs_P001": {f: round(by[v]["features"][f] - base_c["features"][f], 6) for f in FEATS}} for k, v in PLANS3.items()}
    v4c = V5.load(PW.OUT / "v4" / "runs" / "pw-v4-20261214a" / "support" / "priority" / "case_LS_normal__U2_seats_first.json")
    v4k = {m: v4c["modes"][m]["applied_independently"]["physical_key_after"] for m in MODES}
    summary = {"version": "pw-v6-supp-v5-v1", "status": "事後的な補足分析（探索的）。v5 の事前指定・採点・原記録は変えていない。新規の送信・再採点なし",
               "source": {"run": "pw-i3-20261215a", "n_cases": 36, "reps": 2, "context": "L字型・通常形、基準 P001（LS1）", "candidate_set": {"n": 340, "set_hash": SET_HASH}},
               "base_P001": {"cand_id": base_c["cand_id"], "physical_key": base_c["physical_key"], "features": {f: base_c["features"][f] for f in FEATS}},
               "plans_xyz": dict(plans, note="x・y は v4 の座席優先で B・E と A が分かれた 2 案（v5 の A/B の差もこの 2 案）。z は v4 の事後照合で見つけた維持候補で、v5 §3 の別の機構確認（芝生を保つ操作目標）で選ばれた案。"
                                             "v5 の指定 36 発話の A/B の差に z は現れない"),
               "v4_saved_physical_keys_U2_seats_first": {"A": v4k["A"], "B": v4k["B"], "E": v4k["E"], "y_matches_A": v4k["A"] == plans["y"]["physical_key"], "x_matches_B": v4k["B"] == plans["x"]["physical_key"]},
               "checks": {"rows": len(rows), "all_checks_ok": sum(1 for r in rows if r["check_against_saved"]["all_ok"]),
                          "failed": [{"case": r["case"], "rep": r["rep"], "check": r["check_against_saved"]} for r in rows if not r["check_against_saved"]["all_ok"]]},
               "by_rep": {"rep1_main": tally(1), "rep2_confirm": tally(2)},
               "reading": {"A_vs_B": "A と B の選択差は、同じ候補集合の中の同じ 2 案（y→x）の切替の繰り返しで、独立した場面の数ではない",
                           "expected_vs_llm": "同じ配置でも、記録・重み・推定効用は経路で違うことがある（same_layout_but_internal_difference）",
                           "levels": "L1〜L3 は期待解釈に比較（継続・今回限り）がある発話だけに適用。重点不明・比較不能・未評価・候補不足・既に十分を区別した",
                           "not_claimed": "本人役・人の受容や満足は未評価。候補集合にないことは物理的な両立不能を意味しない"},
               "elapsed_sec": round(time.time() - t0, 1)}
    # ---------------------------------------------------------------- 代表例
    rep_out = {}
    for key in REPRESENTATIVE:
        for rep in (1, 2):
            r = next(x for x in rows if x["case"] == key and x["rep"] == rep)
            d = details[f"{key}#{rep}"]
            rep_out[f"{key}#{rep}"] = {
                "utterance": r["text"], "speaker": r["speaker"], "pre": d["pre"], "call_id": r["call_id"], "rep_role": r["rep_role"], "expected_interpretation": r["expected_interpretation"],
                "llm_evidence": [{k: e.get(k) for k in ("type", "span", "item", "direction", "quantity", "persistence", "comparison", "scope") if e.get(k) is not None} for e in d["llm_evidence"] or []],
                "expected_evidence": d["expected_evidence"], "llm_events": d["llm_events"], "record_changes_llm": d["record_changes_llm"], "focus": r["focus"],
                "weights": {p: {m: r["paths"][p][m]["weights"] for m in MODES} for p in ("expected", "llm")},
                "chosen": {p: {m: r["paths"][p][m]["chosen"] for m in MODES} for p in ("expected", "llm")},
                "features_chosen_llm": {m: r["paths"]["llm"][m]["features"] for m in MODES},
                "reference_wishes_llm": {m: r["paths"]["llm"][m]["reference_wishes"] for m in MODES},
                "U_llm": {m: {"base": r["paths"]["llm"][m]["U_base"], "chosen": r["paths"]["llm"][m]["U_chosen"], "F_base": r["paths"]["llm"][m]["F_base"], "F_chosen": r["paths"]["llm"][m]["F_chosen"],
                              "M_chosen": r["paths"]["llm"][m]["M_chosen"], "op_unmet_chosen": r["paths"]["llm"][m]["op_unmet_chosen"]} for m in MODES},
                "levels_llm": {m: r["paths"]["llm"][m]["levels"] for m in MODES}, "expected_vs_llm": r["expected_vs_llm"], "mode_comparison_llm": r["mode_comparison"]["llm"],
                "op_goals_at_chosen_llm": {m: d["llm"][m]["op_goals_at_chosen"] for m in MODES}, "chosen_without_op_goals_llm": {m: d["llm"][m]["chosen_without_op_goals"] for m in MODES}}
    # P12b: 候補集合の最大台数と、目標未達時の選択規則
    p12 = {}
    for key in ("P12a", "P12b"):
        gp = gold_cache[(key, "primary")] if (key, "primary") in gold_cache else next(v for (k, _), v in gold_cache.items() if k == key)
        cands = gp["cands"]
        bc = gp["base_cand"]["features"]["bench_count"]
        mx = max(c["features"]["bench_count"] for c in cands)
        r, pms = gp["sd"]["A"]
        og = gp["og"]
        n_met = sum(1 for x in r["rows"] if x["op_unmet"] == 0)
        chosen = {m: gp["modes"][m]["chosen"] for m in MODES}
        maxb = sorted((x for x in r["rows"] if by[x["cand_id"]]["features"]["bench_count"] == mx), key=lambda x: x["rank"])
        p12[key] = {"utterance": next(c["text"] for c in cases if c["key"] == key), "op_goals": [{k: g.get(k) for k in ("goal_type", "direction", "quantity", "usable")} | {"item": g["target"]["item"]} for g in og],
                    "bench_count_base_P001": bc, "bench_count_max_in_candidate_set": mx, "max_addition_possible_in_one_proposal": mx - bc, "per_proposal_max_edits": ctx["spec"]["edit_permission"]["per_proposal"]["max_edits"],
                    "n_candidates_meeting_goal": n_met, "n_candidates": len(cands), "chosen": chosen, "bench_count_chosen": {m: gp["modes"][m]["features"]["bench_count"] for m in MODES},
                    "chosen_without_op_goals": {m: gp["modes"][m]["chosen_without_op_goals"] for m in MODES}, "op_unmet_chosen": {m: gp["modes"][m]["aggregate"]["chosen"]["op_unmet"] for m in MODES},
                    "best_rank_of_max_bench_candidate_A": maxb[0]["rank"] if maxb else None, "best_max_bench_candidate_A": maxb[0]["cand_id"] if maxb else None,
                    "reading": "目標を満たす候補が 0 件の時、全候補の未達数が同じになり、選択の鍵は F+M に移る（目標に近い案＝台数が最大の案を優先する規則はない）。"
                               "候補集合の上限（1 回の提示で最大 2 編集）と、未達時の選択規則の二つが別々に効く" if n_met == 0 else "目標を満たす候補がある"}
    summary["P12_quantity_goal"] = p12
    jdump(SUPP / "supp_summary.json", summary)
    jdump(SUPP / "supp_rows.json", rows)
    jdump(SUPP / "supp_details_by_call.json", details)
    jdump(SUPP / "supp_representative.json", rep_out)
    print(json.dumps({k: summary[k] for k in ("checks", "plans_xyz", "base_P001", "v4_saved_physical_keys_U2_seats_first", "P12_quantity_goal", "elapsed_sec")}, ensure_ascii=False, indent=1, default=str))
    for k, t in summary["by_rep"].items():
        print(k, json.dumps({kk: vv for kk, vv in t.items()}, ensure_ascii=False, default=str)[:6000])
    return summary


if __name__ == "__main__":
    run()
