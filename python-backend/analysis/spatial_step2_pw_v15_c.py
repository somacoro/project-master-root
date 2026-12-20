"""pw-dev-v15（無送信）の V15-3: 約 60 発話の診断条件・期待・採点の固定と、採点器・変換器の無送信の確認。共通部分は spatial_step2_pw_v15.py（入口は同じファイル）。"""
import copy
import json
import time
import unicodedata
from multiprocessing import Pool
from pathlib import Path

import spatial_step2_pw_v15 as K
import spatial_step2_pw_v15_diag as DG
from spatial_step2_pw_v15 import IMPL, KB, V, W, lab  # noqa: F401

from plaza_backend.consensus_w10 import interpret10 as I10
from plaza_backend.consensus_w13 import geometry13 as G13
from plaza_backend.consensus_w13 import interpret13 as I13
from plaza_backend.consensus_w15 import interpret15 as I15
from plaza_backend.consensus_w15 import iprime15 as IP15
from plaza_backend.consensus_w15 import records15 as RC15
from plaza_backend.consensus_w15 import score15 as SC

FILES = (K.__file__, __file__, DG.__file__)
PROT = K.OUT15 / "protocol"
EVAL_PROT = PROT / "evaluator_only"


def write_once(p, obj):
    """条件の固定ファイルは一度だけ書く（内容が同じなら何もしない。違えば止まる）。"""
    body = json.dumps(obj, ensure_ascii=False, indent=1) + "\n"
    if p.exists():
        if p.read_text(encoding="utf-8") == body:
            return "same"
        raise SystemExit(f"{p} は既にあり内容が違う（条件の固定ファイルは上書きしない。版を分けること）")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")
    return "new"


def base_states(spec):
    sc = G13.Scene13(spec)
    s0 = sc.initial_state()
    s1 = V.step(sc, s0, [V.add("PT_004", "tree"), V.add("PT_005", "tree")])
    s2 = V.step(sc, s1, [V.add("VG_g1_2_190", "bench"), V.add("VG_g4_2_193", "bench")])
    return {"P000": s0.to_json(), "P001": s1.to_json(), "P002": s2.to_json()}


def _norm(s):
    return "".join(ch for ch in unicodedata.normalize("NFKC", s or "") if ch not in "。、，．,. 　!！?？")


def sent_texts():
    """送信済みの発話（v5 の I′ 実送信・r1）。新規の表現と重なっていないかを確かめる。"""
    out = set()
    for p in ("doc/research/spatial_consensus/step2_v2/pref_weights/v5/iprime3/protocol/design.json", "doc/research/spatial_consensus/step2_v2/pref_weights/r1/protocol/design.json"):
        d = V.load(V.ROOT / p)
        for c in d.get("send_plan") or []:
            u = c.get("user")
            if isinstance(u, dict) and u.get("utterance"):
                out.add(_norm(u["utterance"]))
    return out


def l3_view(results, base, next_base="P_NEXT"):
    st = RC15.RecordStore15(["Z"])
    K.apply_store(st, results, base)
    ps = st.p["Z"]
    m = st.person_model("Z", "B", base)
    m2 = st.person_model("Z", "B", next_base)
    lv = lambda e: e.get("level") or {}  # noqa: E731
    return {"items": sorted(m.get("items_evaluable") or []),
            "levels": [{"kind": "level_goal", "item": e["target"]["item"], "bound": lv(e).get("bound"), "value": lv(e).get("value"), "source": lv(e).get("source"), "status": e.get("status", "active")} for e in ps.lists.get("levels", [])],
            "max_levels": [{"item": e["target"]["item"], "value": lv(e).get("value"), "source": lv(e).get("source"), "negation_class15": e.get("negation_class15")} for e in ps.lists.get("max_levels13", [])],
            "comparisons": [{"preferred": c.get("preferred"), "over": c.get("over"), "status": c.get("status")} for c in ps.comparisons],
            "lists": {k: len(ps.lists.get(k) or []) for k in ("not_requested14", "conditional_protect15", "sufficiency", "unsupported13", "concessions", "conflicts15")},
            "next_round": {"items": sorted(m2.get("items_evaluable") or []), "op_goals": [g for g in st.op_goals_active(next_base) if g.get("person") == "Z"]}}


MUTATIONS = ("flip_direction", "swap_comparison", "drop_condition", "wrong_persistence", "add_quantity", "change_item", "empty_evidence", "drop_decrease_null")
ITEM_SWAP = {"planted_trees": "trees_preserved", "lawn_area": "event_area", "seats": "rest_seats", "covered_seats": "roof_count", "roof_count": "covered_seats", "stage_count": "stage_center_link",
             "stage_center_link": "stage_count", "bench_count": "seats", "rest_seats": "seats", "event_area": "lawn_area", "seats_near_any_tree": "planted_trees"}


def mutate(gold, kind):
    g = copy.deepcopy(gold)
    if not g:
        return None
    e = g[0]
    if kind == "flip_direction":
        if e.get("direction") not in ("+", "-", "maintain"):
            return None
        e["direction"] = {"+": "-", "-": "+", "maintain": "-"}[e["direction"]]
    elif kind == "swap_comparison":
        c = e.get("comparison")
        if not c or not c.get("preferred"):
            return None
        e["comparison"] = dict(c, preferred=c["over"], over=c["preferred"])
    elif kind == "drop_condition":
        if not e.get("condition_text"):
            return None
        e["condition_text"] = None
        if e["persistence"] == "conditional":
            e["persistence"] = "persistent"
    elif kind == "wrong_persistence":
        e["persistence"] = {"persistent": "this_turn", "this_turn": "persistent", "conditional": "persistent", "until_changed": "this_turn", "this_proposal": "persistent", "unknown": "this_turn"}[e["persistence"]]
    elif kind == "add_quantity":
        if e.get("quantity") is not None or e["type"] not in ("wish", "op_request"):
            return None
        e["quantity"] = {"value": 9, "unit": "本", "mode": "total"}
    elif kind == "change_item":
        if e.get("item") not in ITEM_SWAP:
            return None
        e["item"] = ITEM_SWAP[e["item"]]
    elif kind == "empty_evidence":
        return []
    elif kind == "drop_decrease_null":
        if e["type"] != "conditional_concession" or (e.get("concession") or {}).get("decrease_of") is not None:
            return None
        e["concession"] = dict(e["concession"], decrease_of=e["comparison"]["preferred"])
    return g


def _l4_variant(gold, variant):
    if variant == "gold":
        return copy.deepcopy(gold)
    if variant == "empty":
        return []
    m = mutate(gold, "swap_comparison")             # PH15-9: 比較の反転、比較がなければ向きの反転
    return m if m is not None else mutate(gold, "flip_direction")


def _l4_task(args):
    did, variant = args
    it = next(x for x in DG.ITEMS if x["id"] == did)
    hist = [("round0", "Z", "中央に広い芝生がほしいです。", [W("lawn_area", "中央に広い芝生がほしい", lab("中央"))]),
            ("round0", "Z", "座れる場所を増やしてほしいです。", [W("seats", "座れる場所を増やしてほしい")]),
            ("round0", "Z", "西側に新しく木を植えたいです。", [W("planted_trees", "西側に新しく木を植えたい", lab("西"))])]
    out = _l4_variant(it["gold"], variant)
    script = hist + [("round1", "Z", it["text"], out)]
    t0 = time.time()
    rec, log, spec, env = K.run_dialogue15(script, ["Z"], max_proposals=3, modes=("B",), output_origin="artificial")
    br = [K.H.brief_round(rr) for rr in rec["rounds"]]
    r1 = br[1] if len(br) > 1 else {}
    return did, variant, {"B_ops_round1": (r1.get("modes", {}).get("B") or {}).get("ops"), "B_weights_round1": ((r1.get("modes", {}).get("B") or {}).get("weights") or {}).get("Z"),
                          "terminated": rec["terminated"], "sec": round(time.time() - t0, 1)}


def cmd_v3(a):
    with K.Unit("V15-3_diag_conditions", files=FILES, impl_files=(IMPL + "score15.py", "python-backend/analysis/spatial_step2_pw_v15_diag.py"),
                implemented="score15（L1〜L3 の採点・対の集計・意味の鍵）・diag15（60 発話の条件・期待・計画）") as u:
        t0 = time.time()
        crit, out = {}, {}
        spec, cx = KB.ctx()
        states = base_states(spec)
        sc = G13.Scene13(spec)
        voc = IP15.vocab15(sc, cx["X"].geo)
        objs = {pid: IP15.objects15(st, cx["X"].geo, spec) for pid, st in states.items()}
        # --- 出所の確認（送信済みの発話との重なり）
        sent = sent_texts()
        overlap = {x["id"]: x["source"] for x in DG.ITEMS if _norm(x["text"]) in sent}
        new_overlap = [i for i, s in overlap.items() if s == DG.NEW]
        crit["新規の表現として印を付けた発話が、送信済みの発話（v5 の I′ 実送信・r1）と一致しない"] = not new_overlap
        # --- 公開の入力（送信本文の材料）
        items_pub, payload_sha = [], {}
        for x in DG.ITEMS:
            labels = ["P000"] if x["base"] == "P000" else ["P000", "P001"] if x["base"] == "P001" else ["P000", "P001", "P002"]
            ctx = [{"person": c["speaker"], "text": c["text"], "base_proposal_id": c["about"]} for c in DG.CTX[x["ctx"]]]
            c15, trunc = IP15.context15(ctx)
            pay = IP15.build_user_payload15(x["text"], x["speaker"], x["base"], voc, labels, c15, objs[x["base"]])
            IP15.check_payload15(pay)
            items_pub.append({"id": x["id"], "utterance": x["text"], "speaker": x["speaker"], "base_proposal": x["base"], "proposal_labels": labels, "context": c15, "object_labels": objs[x["base"]]})
            payload_sha[x["id"]] = DG.sha(pay)
        pub = {"version": DG.DIAG15_VERSION, "iprime_version": IP15.IPRIME15_VERSION, "n": len(items_pub), "items": items_pub,
               "vocab": voc, "payload_sha256": payload_sha,
               "note": "公開の入力だけ（発話・話者・基準案・案のラベル・公開履歴・公開の物体・語彙）。期待・系統・対は評価側の保存先にある"}
        mk_ = K.markers()
        from plaza_backend.consensus_w15 import u10_15 as U10
        crit["公開の入力に U10 の目印（期待の識別子・評価用の条件 ID など）がない"] = not U10.scan_text(json.dumps(pub, ensure_ascii=False), mk_)
        crit["公開の入力に期待・系統・対の欄がない"] = not any(k in json.dumps(pub, ensure_ascii=False) for k in ("readings", "gold", "\"family\"", "should_change", "should_keep", "expect_id"))
        exp = {"version": DG.DIAG15_VERSION, "author": "Claude（AI）", "checker": "Claude による自己点検（同じ AI）", "independent_human_annotation": "なし",
               "basis": "原発話と I′ v15 の仕様（iprime15 の指示・出力の形・interpret15 の規則）から書いた。抽出器・変換器の出力からは作っていない",
               "references": ["CheckList（Ribeiro et al., ACL 2020, §2.2）: MFT・INV・DIR", "v5 の意味の対照（pref_weights/v5/iprime3。送信済みの発話は既存の開発例）"],
               "items": [{k: x[k] for k in ("id", "expect_id", "family", "source", "text", "base", "ctx", "gold", "readings", "l2", "l3", "l4", "note")} for x in DG.ITEMS], "pairs": DG.PAIRS,
               "sent_overlap": overlap}
        st_pub = write_once(PROT / "diag15_inputs.json", pub)
        st_exp = write_once(EVAL_PROT / "diag15_expected.json", exp)
        h_pub, h_exp = V.file_sha(PROT / "diag15_inputs.json"), V.file_sha(EVAL_PROT / "diag15_expected.json")
        from collections import Counter
        plan = {"version": DG.DIAG15_VERSION, "fixed_before_send": True, "n_items": len(DG.ITEMS), "ids": [x["id"] for x in DG.ITEMS], "order_seed": DG.SEED, "order": DG.order(),
                "by_family": dict(Counter(x["family"] for x in DG.ITEMS)), "by_source": dict(Counter(x["source"] for x in DG.ITEMS)), "n_pairs": len(DG.PAIRS),
                "pairs_by_relation": dict(Counter(p["relation"] for p in DG.PAIRS)), "n_l3": sum(1 for x in DG.ITEMS if x["l3"]), "n_l4": sum(1 for x in DG.ITEMS if x["l4"]),
                "scoring": DG.SCORING, "versions": {"iprime": IP15.IPRIME15_VERSION, "system_prompt15_sha256": DG.sha(IP15.SYSTEM_PROMPT15.encode("utf-8")), "output_schema15_sha256": DG.sha(IP15.OUTPUT_SCHEMA15),
                                                    "interpret": I15.INTERPRET15_VERSION, "records": RC15.RECORDS15_VERSION, "score": SC.SCORE15_VERSION, "diag": DG.DIAG15_VERSION},
                "files": {"diag15_inputs.json": h_pub, "evaluator_only/diag15_expected.json": h_exp}, "reserved_not_used": "本比較用の場面（1×3・1×5 の班の資料・ペルソナ・理想図）の発話・条件は使っていない",
                "authoring": {"author": "Claude（AI）", "checker": "Claude による自己点検", "independent_human_annotation": "なし"}}
        st_plan = write_once(PROT / "diag15_plan.json", plan)
        (PROT / "diag15.sha256").write_text("".join(f"{V.file_sha(PROT / n)}  {n}\n" for n in ("diag15_inputs.json", "diag15_plan.json", "evaluator_only/diag15_expected.json")), encoding="utf-8")
        out["files"] = {"inputs": st_pub, "expected": st_exp, "plan": st_plan, "sha_inputs": h_pub[:16], "sha_expected": h_exp[:16]}
        out["composition"] = {k: plan[k] for k in ("n_items", "by_family", "by_source", "n_pairs", "pairs_by_relation", "n_l3", "n_l4")}
        crit["約 60 発話（55〜65）で、依頼の観点（12 系統）を含む"] = 55 <= len(DG.ITEMS) <= 65 and len(plan["by_family"]) >= 12
        # --- 採点器の確認: 正解の出力は L1 を満たし、変異は検出される
        gold_l1 = {x["id"]: SC.score_l1(x["gold"], x["readings"])["ok"] for x in DG.ITEMS}
        crit["正解の構造化出力は全発話で L1 の許容される読みに合う"] = all(gold_l1.values())
        mut = {}
        for kind in MUTATIONS:
            app, det = 0, 0
            for x in DG.ITEMS:
                m = mutate(x["gold"], kind)
                if m is None:
                    continue
                app += 1
                det += 0 if SC.score_l1(m, x["readings"])["ok"] else 1
            mut[kind] = {"applicable": app, "detected": det}
        out["mutation"] = mut
        crit["変異（向き・比較・条件・持続性・数量・項目・空・譲歩の向き）を採点器が検出する（許容の読みに入るものを除き、各変異で 1 件以上・空の根拠は全件）"] = all(v["detected"] > 0 for v in mut.values() if v["applicable"]) \
            and mut["empty_evidence"]["detected"] == sum(1 for x in DG.ITEMS if any(r.get("required") for r in x["readings"]) and all(r.get("required") for r in x["readings"]))
        # --- 正解の経路の変換（interpret15・records15）: 無送信で変換器を確かめる（LLM の性能ではない）
        per, gp = {}, {"L2": [0, 0], "L3": [0, 0]}
        for x in DG.ITEMS:
            utt = {"utterance_id": "u", "person": "Z", "text": x["text"], "base_proposal_id": x["base"]}
            bv = I13.BaseValues(spec, cx["X"].geo, states)
            r = I15.interpret15({"evidence": copy.deepcopy(x["gold"])}, utt, cx["X"], cx["vocab"], cx["order"], rules=KB.INT12, scene_spec=spec, base_values=bv, iprime_version=IP15.IPRIME15_VERSION,
                                output_origin="artificial")
            s2 = SC.score_l2(r["events"], x["l2"]) if x["l2"] else None
            s3 = SC.score_l3(l3_view([r], x["base"]), x["l3"]) if x["l3"] else None
            per[x["id"]] = {"L1": {"ok": gold_l1[x["id"]]}, "L2": s2, "L3": s3, "key": SC.meaning_key(x["gold"])}
            if s2:
                gp["L2"][1] += 1
                gp["L2"][0] += int(s2["ok"])
            if s3:
                gp["L3"][1] += 1
                gp["L3"][0] += int(s3["ok"])
        out["gold_path"] = {"L2": {"n_ok": gp["L2"][0], "n": gp["L2"][1]}, "L3": {"n_ok": gp["L3"][0], "n": gp["L3"][1]},
                            "fails": {i: {"L2": (v["L2"] or {}).get("detail"), "L3": (v["L3"] or {}).get("fails")} for i, v in per.items() if (v["L2"] and not v["L2"]["ok"]) or (v["L3"] and not v["L3"]["ok"])}}
        pairs = SC.aggregate_pairs(DG.PAIRS, per)
        out["pairs_gold"] = pairs
        crit["対の集計（正解の出力）: should_keep は意味の鍵が同じ、should_change は違う（L2 の対は両方の正しさ）"] = pairs["n_ok"] == pairs["n"]
        # --- L4（代表例）: 正解の経路と、空の出力の対照で選択が比べられること
        tasks = [(x["id"], v) for x in DG.ITEMS if x["l4"] for v in ("gold", "empty")]
        _l4_task(tasks[0])
        with Pool(a.procs) as pool:
            res = pool.map(_l4_task, tasks, chunksize=1)
        l4 = {}
        for did, variant, r in res:
            l4.setdefault(did, {})[variant] = r
        for did, v in l4.items():
            v["same_choice"] = v["gold"]["B_ops_round1"] == v["empty"]["B_ops_round1"]
            v["same_weights"] = v["gold"]["B_weights_round1"] == v["empty"]["B_weights_round1"]
        out["l4_gold_vs_empty"] = l4
        crit["L4: 代表例で正解の経路と対照の経路の選択・重みを同じ方式・履歴・候補集合で比べられる（両方が巡 1 の選択を持つ）"] = all(v["gold"]["B_ops_round1"] is not None and v["empty"]["B_ops_round1"] is not None for v in l4.values())
        # --- 事後追加（PH15-9）: L4 の変異の経路・L2 の空のイベント
        mt = [(x["id"], "mutated") for x in DG.ITEMS if x["l4"] and _l4_variant(x["gold"], "mutated") is not None]
        with Pool(a.procs) as pool:
            resm = pool.map(_l4_task, mt, chunksize=1)
        for did, variant, r in resm:
            l4[did]["mutated"] = r
            l4[did]["mutated_same_choice_as_gold"] = r["B_ops_round1"] == l4[did]["gold"]["B_ops_round1"]
            l4[did]["mutated_same_weights_as_gold"] = r["B_weights_round1"] == l4[did]["gold"]["B_weights_round1"]
        out["posthoc_PH15_9"] = {"l4_mutated_differs": {d: not (v.get("mutated_same_choice_as_gold", True) and v.get("mutated_same_weights_as_gold", True)) for d, v in l4.items() if "mutated" in v},
                                 "l2_empty_events_fail": {x["id"]: not SC.score_l2([], x["l2"])["ok"] for x in DG.ITEMS if x["l2"].get("require") or any(al.get("require") for al in x["l2"].get("alternatives") or [])}}
        crit["事後追加 PH15-9: L4 の変異の経路（比較・向きの反転）で、代表例の少なくとも 1 件は正解の経路と選択または重みが違う（L4 が差を示せる）"] = any(out["posthoc_PH15_9"]["l4_mutated_differs"].values())
        crit["事後追加 PH15-9: L2 は require を持つ全発話で空のイベントを不合格にする"] = all(out["posthoc_PH15_9"]["l2_empty_events_fail"].values())
        res_ = K.head("V15-3", "diagnostic_conditions（条件の固定と無送信の確認。実LLM の出力ではない）", files=FILES, results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                      note="正解の経路の L2・L3 は変換器の確認（正しい構造化出力を与えた時）で、LLM の抽出性能ではない。期待と変換器が食い違った発話は fails に残し、期待は直していない")
        u.save("v3/v3_diag_conditions.json", res_)
        u.save_eval("v3/v3_gold_path_detail.json", {"per_item": per})
        u.criteria = crit
        u.findings = [f"診断 {len(DG.ITEMS)} 発話（新規 {plan['by_source'].get(DG.NEW, 0)}・既存の開発例 {plan['by_source'].get(DG.DEV, 0)}）・対 {len(DG.PAIRS)}・L3 {plan['n_l3']}・L4 {plan['n_l4']}",
                      f"正解の経路: L2 {gp['L2'][0]}/{gp['L2'][1]}・L3 {gp['L3'][0]}/{gp['L3'][1]}（変換器の確認）", "変異の検出: " + json.dumps({k: str(v["detected"]) + "/" + str(v["applicable"]) for k, v in mut.items()}, ensure_ascii=False)]
        u.unverified = ["実LLM の構造化出力（未送信）", "期待の独立した人による注釈（なし）"]
    K.show(crit)
    print(json.dumps(out["gold_path"], ensure_ascii=False, indent=0)[:3000])


COMMANDS = {"v3": cmd_v3}


# ==================================================================================== PH15-10: 回帰で v14 と重みが違った 2 件の原因の確認（withdraw_derived15 を切る）
def _abl_task(args):
    pi, variant, wd = args
    pair = K.KB.PAIRS14[pi]
    t0 = time.time()
    rec, log, spec, env = K.run_dialogue15(K.KB.pair_script14(pair, variant), ["Z"], max_proposals=4, rules13={"existence_level": False}, rules15r={"withdraw_derived15": wd})
    br = [K.H.brief_round(rr) for rr in rec["rounds"]]
    wB = [((b["modes"].get("B") or {}).get("weights") or {}).get("Z") for b in br]
    return pi, variant, wd, {"pair": "|".join(pair[:2]), "B_weights": wB, "B_ops": [(b["modes"].get("B") or {}).get("ops") for b in br], "sec": round(time.time() - t0, 1)}


def cmd_v1abl(a):
    with K.Unit("V15-1b_ablation_PH15_10", files=FILES, impl_files=(), implemented="PH15-10: 回帰で v14 と重みが違った 2 件を withdraw_derived15 の入・切で再計算") as u:
        t0 = time.time()
        reg = V.load(K.RUN15 / "v1/v1reg_weights.json")["results"]["weights_table"]
        diff = [(x["pair"], x["variant"]) for x in reg if not x["same_B_weights_as_v14"]]
        old = {(x["pair"], x["variant"]): x for x in V.load(K.OUT14 / "runs/pw-v14-20261221a/iprime/k4_iprime14.json")["results"]["weights_table"]}
        idx = {"|".join(p[:2]): i for i, p in enumerate(K.KB.PAIRS14)}
        tasks = [(idx[p], v, wd) for p, v in diff for wd in (True, False)]
        with Pool(min(a.procs, len(tasks))) as pool:
            res = pool.map(_abl_task, tasks, chunksize=1)
        rows = []
        for pi, v, wd, r in res:
            o = old[(r["pair"], v)]
            ic = 2 if v == "correction" else 1
            rows.append({"pair": r["pair"], "variant": v, "withdraw_derived15": wd, "B_comparison_round": r["B_weights"][ic], "B_next_round": r["B_weights"][ic + 1] if len(r["B_weights"]) > ic + 1 else None,
                         "v14_B_comparison_round": o["B_comparison_round"], "v14_B_next_round": o["B_next_round_no_new_evidence"],
                         "same_as_v14": r["B_weights"][ic] == o["B_comparison_round"] and (r["B_weights"][ic + 1] if len(r["B_weights"]) > ic + 1 else None) == o["B_next_round_no_new_evidence"],
                         "same_ops_as_v14": r["B_ops"] == o["B_ops"], "sec": r["sec"]})
        crit = {"事後追加 PH15-10: withdraw_derived15 を切ると、違った 2 件の B の重みが v14 の保存値と同じになる": all(x["same_as_v14"] for x in rows if not x["withdraw_derived15"]),
                "事後追加 PH15-10: withdraw_derived15 が入りの時は v14 と違う（最初の回帰の結果を再現）": all(not x["same_as_v14"] for x in rows if x["withdraw_derived15"])}
        res_ = K.head("V15-1b", "regression_ablation（PH15-10）", files=FILES, results={"cells": diff, "rows": rows}, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                      note="最初の回帰（v1/v1reg_weights.json）の事前の判定『v14 と同じ B の重み』は不合格のまま残す。この確認は違いの原因の切り分けだけ")
        u.save("v1/v1reg_ablation_ph15_10.json", res_)
        u.criteria = crit
        u.findings = [f"違った {len(diff)} 件: withdraw_derived15 切で v14 と同じ {sum(1 for x in rows if not x['withdraw_derived15'] and x['same_as_v14'])}/{len(diff)}"]
    K.show(crit)


COMMANDS["v1abl"] = cmd_v1abl


# ==================================================================================== V15-4c: 偽の送信の出力を評価側で読み、分類・採点・分母・除外の流れを確かめる（内容の性能ではない）
def cmd_v4score(a):
    with K.Unit("V15-4c_fake_scoring", files=FILES, impl_files=(), implemented="偽の送信の出力 → 分類（support15・route15）→ L1・L2 の採点・分母・技術失敗の除外・対の集計") as u:
        t0 = time.time()
        sds = sorted((K.RUN15 / "send_fake").glob("S1_mixed*"), key=lambda q: (len(q.name), q.name))
        sd = sds[-1]                                                            # 最新の場面（*.rerunN）。古い場面は残す
        rows = {r["call_key"]: r for r in (json.loads(l) for l in open(sd / "outputs.jsonl", encoding="utf-8") if l.strip())}
        exp = V.load(EVAL_PROT / "diag15_expected.json")
        spec, cx = KB.ctx()
        states = base_states(spec)
        from collections import Counter
        from plaza_backend.consensus_w15 import support15 as S15
        per, cls, routes, tech = {}, Counter(), Counter(), []
        for x in exp["items"]:
            r = rows.get(x["id"])
            fin = (r or {}).get("final") or {}
            entry = None if r is None else ({"raw": fin.get("raw"), "error": fin.get("error")} if fin.get("raw") is not None else {"raw": None, "error": fin.get("error") or {"kind": fin.get("failure_class")}})
            kind, parsed, _ = S15.classify_entry(entry)
            if r is not None and fin.get("classification") in ("technical_failure", "no_response", "format_invalid", "not_attempted"):
                kind = fin["classification"] if kind in ("structured", "empty_evidence") else kind
            cls[kind] += 1
            if kind in ("technical_failure", "no_response", "format_invalid", "not_attempted"):
                tech.append(x["id"])
                per[x["id"]] = {"excluded": True, "kind": kind}
                continue
            utt = {"utterance_id": "u", "person": "Z", "text": x["text"], "base_proposal_id": x["base"]}
            bv = I13.BaseValues(spec, cx["X"].geo, states)
            evs, rt, interp = IP15.interpret_utterance15(fin["raw"], utt, cx["X"], cx["vocab"], cx["order"], spec, bv, (r or {}).get("output_origin", "fake_transport"), rules=KB.INT12)
            routes[rt["route"]] += 1
            ev = parsed.get("evidence") or []
            evs_r1 = [e for e in evs if I10.route_of(e) == I10.R1]                     # PH15-12: L2 を構造化出力の由来だけでも採点（規則の補いの寄与を分ける）
            per[x["id"]] = {"kind": kind, "route": rt["route"], "counted_as_llm_success": rt["counted_as_llm_success"], "L1": SC.score_l1(ev, x["readings"]),
                            "L2": SC.score_l2(evs, x["l2"]) if x["l2"] else None, "L2_R1_only": SC.score_l2(evs_r1, x["l2"]) if x["l2"] else None, "key": SC.meaning_key(ev),
                            "field_gaps": S15.field_gaps(fin.get("raw"))}
        scored = [i for i, v in per.items() if not v.get("excluded")]
        l1_ok = sum(1 for i in scored if per[i]["L1"]["ok"])
        l2n = [i for i in scored if per[i]["L2"] is not None]
        l2_ok = sum(1 for i in l2n if per[i]["L2"]["ok"])
        pairs = SC.aggregate_pairs(exp["pairs"], per)
        l2r1_ok = sum(1 for i in l2n if per[i]["L2_R1_only"]["ok"])
        n_gap = sum(1 for i in scored if ((per[i].get("field_gaps") or {}).get("n_items_with_gaps") or 0) > 0)
        summ = {"source_dir": str(sd.relative_to(K.RUN15)), "L2_R1_only": {"n_ok": l2r1_ok, "denominator_excl_technical": len(l2n), "note": "事後追加 PH15-12。構造化出力の由来（R1）のイベントだけで L2 を採点。規則の補い（R2・R2F）を含む L2 との差が補いの寄与"},
                "n_field_gaps": n_gap, "n_items": len(exp["items"]), "classification": dict(cls), "routes": dict(routes), "n_technical_excluded": len(tech), "technical_excluded_ids": tech,
                "L1": {"n_ok": l1_ok, "denominator_excl_technical": len(scored), "itt_denominator": len(exp["items"])}, "L2": {"n_ok": l2_ok, "denominator_excl_technical": len(l2n)},
                "pairs": {"n": pairs["n"], "n_ok": pairs["n_ok"], "excluded": sum(1 for r_ in pairs["rows"] if r_.get("status") == "excluded")},
                "counted_as_llm_success": sum(1 for v in per.values() if v.get("counted_as_llm_success"))}
        crit = {"偽の出力 60 件全てを分類し、技術失敗（形式不正など）は採点の分母から除いて別に数え、失敗を不正解に数える分母（60）も併記する": sum(cls.values()) == 60 and len(scored) + len(tech) == 60 and len(tech) >= 1,
                "一部欠落の応答は、送信の段では構造化として受け、解釈の段で structured_partial_missing など別の経路として記録する": routes.get("structured_partial_missing", 0) > 0 or routes.get("structured", 0) > 0,
                "偽の出力は実LLM の成功に数えない（0 件）": summ["counted_as_llm_success"] == 0,
                "事後追加 PH15-12: 欄の欠けた根拠（一部欠落）を経路の分類とは別に数える（1 件以上）": n_gap > 0,
                "事後追加 PH15-12: L2 を構造化出力の由来だけでも採点し、全体の L2 と並べる": len(l2n) > 0,
                "対の集計は、技術失敗を含む対を除外として数える": pairs["n"] + summ["pairs"]["excluded"] == len(exp["pairs"]),
                "偽の出力（送信本文だけから作った保留・空）は L1 の多くで不合格になる（採点が入力から独立に作った応答を合格にしない）": l1_ok < len(scored) // 2}
        res_ = K.head("V15-4c", "fake_scoring（偽の送信の出力の採点の流れ。実LLM の出力ではない）", files=FILES, results=summ, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                      note="偽の送信口の応答は送信本文だけから作った模擬で、抽出性能の値ではない。流れ（分類・除外・分母・対）の確認だけ")
        u.save("v4/v4_fake_scoring.json", res_)
        u.save_eval("v4/v4_fake_scoring_detail.json", {"per_item": per, "pairs": pairs})
        u.criteria = crit
        u.findings = [f"分類 {dict(cls)}・技術失敗の除外 {len(tech)}・L1 {l1_ok}/{len(scored)}（ITT 分母 60）・L2 {l2_ok}/{len(l2n)}"]
    K.show(crit)
    print(json.dumps(summ, ensure_ascii=False)[:1500])


COMMANDS["v4score"] = cmd_v4score


# ==================================================================================== V15-5: 終了時の照合（開始時の状態・台帳・v14 の manifest・v15 の manifest・リンク・git の除外）
DOCS15 = ("doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/research_plan.md", "doc/research/spatial_consensus/decisions_and_open_questions.md",
          "doc/research/spatial_consensus/experiments.md", "doc/thesis_draft/README.md", "doc/thesis_draft/sc_ch4_method_boundary.md", "doc/thesis_draft/sc_ch5_evaluation_method.md",
          "doc/thesis_draft/sc_ch6_discussion.md", "doc/research/spatial_consensus/step2_v2/pref_weights/v15/results_v15_2026-12-21.md")


def _links(md_path):
    import re
    p = V.ROOT / md_path
    if not p.exists():
        return {"missing_doc": True}
    txt = p.read_text(encoding="utf-8")
    bad = []
    for m in re.finditer(r"\]\(([^)\s]+)\)", txt):
        tgt = m.group(1)
        if tgt.startswith(("http://", "https://", "mailto:")):
            continue
        path, _, anchor = tgt.partition("#")
        f = (p.parent / path).resolve() if path else p
        if not f.exists():
            bad.append(tgt)
            continue
        if anchor and f.suffix == ".md":
            t2 = f.read_text(encoding="utf-8")
            has_id = f'id="{anchor}"' in t2 or f"id='{anchor}'" in t2
            if not has_id and not re.search(r"^#+\s.*$", t2, re.M):
                bad.append(tgt)
            elif not has_id:
                import unicodedata
                heads = {re.sub(r"[^\w\- ]", "", unicodedata.normalize("NFKC", h).lower()).strip().replace(" ", "-") for h in re.findall(r"^#+\s+(.*)$", t2, re.M)}
                if anchor.lower() not in heads:
                    bad.append(tgt)
    return {"n_links": len(re.findall(r"\]\(([^)\s]+)\)", txt)), "broken": bad}


def cmd_endcheck(a):
    import subprocess
    with K.Unit("V15-5_verify", files=FILES, impl_files=(), implemented="終了時の照合（開始時のコード・入力・台帳・v14 の manifest、v15 の manifest、リンク、git の除外）") as u:
        t0 = time.time()
        ss = V.load(PROT / "start_state_pw_v15.json")
        sha = lambda rel_: V.file_sha(V.ROOT / rel_) if (V.ROOT / rel_).exists() else None  # noqa: E731
        code_changed = [p for p, h in ss["code_sha256"].items() if sha(p) != h]
        input_changed = [p for p, h in ss["input_sha256"].items() if sha(p) != h]
        docs_changed = [p for p, h in ss["docs_at_start"].items() if sha(p) != (h.get("sha256") if isinstance(h, dict) else h)]
        lp = Path(ss["ledger"]["path"])
        lp = lp if lp.is_absolute() else V.ROOT / lp
        led = {"rows_start": ss["ledger"]["rows"], "rows_now": sum(1 for _ in open(lp, encoding="utf-8")), "sha_start": ss["ledger"]["sha256"][:16], "sha_now": V.file_sha(lp)[:16]}
        led["unchanged"] = led["rows_start"] == led["rows_now"] and V.file_sha(lp) == ss["ledger"]["sha256"]
        import gzip
        import hashlib
        m14 = V.load(K.OUT14 / "runs/pw-v14-20261221a/manifest.json")
        gz = hashlib.sha256(gzip.decompress((K.OUT14 / "protocol/results_v14_at_close.md.gz").read_bytes())).hexdigest()
        v14ok = ss["v14_manifest_vs_results"]["manifest_sha256"] == V.file_sha(K.OUT14 / "runs/pw-v14-20261221a/manifest.json") and gz == ss["v14_manifest_vs_results"]["at_close_gz_expanded_sha256"]
        # v15 の manifest（新しく作ったコード・条件・出力。評価側の保存先は件数とハッシュだけ）
        roots = [V.ROOT / "python-backend/plaza_backend/consensus_w15", K.OUT15]
        files = sorted([p for r in roots for p in r.rglob("*") if p.is_file() and p.name not in ("manifest.json", ".progress.lock") and "__pycache__" not in p.parts]
                       + [V.ROOT / f"python-backend/analysis/spatial_step2_pw_v15{s}.py" for s in ("", "_b", "_c", "_diag", "_gen", "_send")] + [V.ROOT / "python-backend/tests/test_spatial_step2_pw_w15.py"])
        man = {"run_id": K.RUN_ID, "created_at": K.now(), "api_calls": 0, "n_files": len(files), "files": [{"path": str(p.relative_to(V.ROOT)), "sha256": V.file_sha(p), "bytes": p.stat().st_size} for p in files]}
        mrel, mhow = K.save_result("manifest.json", man)
        mp = K.RUN15 / mrel
        links = {d: _links(d) for d in DOCS15}
        broken = {d: v["broken"] for d, v in links.items() if v.get("broken")}
        rels = [str(p.relative_to(V.ROOT)) for p in files]
        ign = subprocess.run(["git", "check-ignore", "--stdin"], input="\n".join(rels), capture_output=True, text=True, cwd=V.ROOT).stdout.split()
        big = [r for r, p in zip(rels, files) if p.stat().st_size > 5_000_000]
        crit = {"開始時にあった v14 以前のコード（324 ファイル）が変わっていない": not code_changed,
                "開始時にあった v14 以前の run・条件書・結果・凍結（入力 3,750 ファイル）が変わっていない": not input_changed,
                "実際の API 台帳が開始時と同じ（行数・ハッシュ）": led["unchanged"],
                "v14 の manifest が開始時と同じで、終了時原文（gz）と対応したまま": v14ok,
                "編集した文書のリンク先が存在する": not broken}
        res_ = K.head("V15-5", "endcheck（終了時の照合）", files=FILES, results={"code_changed": code_changed, "input_changed": input_changed, "docs_changed_since_start": docs_changed, "ledger": led,
                                                                         "v14_manifest_ok": v14ok, "v15_manifest": {"path": str(mp.relative_to(V.ROOT)) if mp else None, "how": mhow, "n_files": len(files)},
                                                                         "links": {d: {"n_links": v.get("n_links"), "n_broken": len(v.get("broken") or [])} for d, v in links.items()}, "broken_links": broken,
                                                                         "git_ignored_new_files": ign, "large_files_over_5MB": big},
                      criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                      note="docs_changed_since_start は今回の編集とメインチャットの並行の編集を含む（不正な変更として扱わない）")
        u.save("verification/endcheck_v15.json", res_)
        u.criteria = crit
        u.findings = [f"コードの変更 {len(code_changed)}・入力の変更 {len(input_changed)}・台帳の変更なし {led['unchanged']}・v14 manifest {v14ok}・壊れたリンク {sum(len(v) for v in broken.values())}・git の除外 {len(ign)}"]
    K.show(crit)
    print(json.dumps({"docs_changed": docs_changed, "broken": broken, "ignored": ign, "big": big}, ensure_ascii=False)[:2000])


COMMANDS["endcheck"] = cmd_endcheck
