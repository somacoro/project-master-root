"""pw-dev-v6 R2 の評価側の処理（送信しない）。実送信の前にコードを固定する（design.json の code_sha256）。

  packets … 原発話の独立した照合のための、公開の記録だけの束を作る（I′ の出力・記録・選択・終了判定・私的条件・方式名を入れない）
  score   … 対話ごと・方式ごとの集計。①原発話の照合による明示反応 ②I′ とシステムの反応状態・終了判定 ③評価側の私的条件の充足 を別々の欄にする。
            同じ時点の A・B・E、選好の証拠の連鎖、第4案と終了時、同じ反復の A・B の最初の分岐
評価側の値は、本人役の受容判断・支援側の生成へ戻さない（この処理は実行の後にだけ動かし、実行の状態を書き換えない）。
"""
import argparse
import copy
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"

import spatial_step2_pw_v6_r2 as R  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w3 import select3 as S3  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402

jdump, load = R.jdump, R.load
PERSONS = R.PERSONS
ACCEPT_LABELS = ("accept_unconditional", "accept_with_restatement_only")
CMP_KINDS = ("importance_comparison", "situational_priority")
ITEM_JA = {"lawn_area": "芝生の広さ", "event_area": "イベントに使える広さ", "seats": "座席数", "rest_seats": "木の近くの座席数", "bench_count": "ベンチの台数"}


def dialogue_ids(plan=None):
    return [(pl["rep"], m, f"r{pl['rep']}{m}", pl["order"]) for pl in (plan or R.PLAN) for m in sorted(pl["methods"])]


def neutral_code(run_id, did):
    """照合者に見せる中立の対話符号（方式名を含まない。対応表は評価側だけに保存する）。"""
    return "D" + hashlib.sha256(f"{run_id}:{did}".encode()).hexdigest()[:6]


def load_dialogue(base, did):
    d = Path(base) / "dialogues" / did
    if not (d / "state.json").exists():
        return None
    st = load(d / "state.json")
    rounds = {p.stem: load(p)["round"] for p in sorted((d / "support" / "rounds").glob("round*.json"))}
    pv = d / "user_role_and_evaluator_only" / "private_state.json"
    return {"did": did, "state": st, "rounds": rounds, "private": load(pv) if pv.exists() else {"stances": {}}}


# ==================================================================================== 照合用の束（公開の記録だけ）
def _base(a):
    return Path(a.base) if getattr(a, "base", None) else R.RUNS / a.run_id


def cmd_packets(a):
    base = _base(a)
    e = R.env()
    out_dir = base / "evaluator_only" / "collation"
    scene_txt = R4.public_scene_for_persona(e["spec"])
    cmap, packets = {}, []
    for rep, m, did, order in dialogue_ids():
        dl = load_dialogue(base, did)
        if dl is None:
            continue
        st = dl["state"]
        code = neutral_code(base.name if getattr(a, "base", None) else a.run_id, did)
        cmap[code] = {"dialogue": did, "rep": rep}
        desc = {d["proposal_id"]: d for d in R4.describe_proposals(e["spec"], st["proposals"], e["norm"])}
        tl = []
        for u in [x for x in st["utterances"] if x["round"] == "round0"]:
            tl.append({"type": "utterance", "utterance_id": u["utterance_id"], "person": u["person"], "about_proposal": None, "text": u["text"], "shared_opening_of_repetition": rep})
        for pr in st["presented"]:
            dd = desc[pr["proposal_id"]]
            tl.append({"type": "proposal", "proposal_id": pr["proposal_id"], "proposal_index": pr["k"], "changes_from_previous": dd["changes_text"], "public_quantities": dd["public_quantities"]})
            for u in [x for x in st["utterances"] if x["round"] == f"round{pr['k']}"]:
                tl.append({"type": "utterance", "utterance_id": u["utterance_id"], "person": u["person"], "about_proposal": pr["proposal_id"], "text": u["text"]})
            for p in order:
                if pr["reactions"].get(p, {}).get("status") not in (None, "utterance"):
                    tl.append({"type": "no_utterance", "person": p, "about_proposal": pr["proposal_id"]})
        pk = {"dialogue_code": code, "persons": PERSONS, "speaking_order": order, "timeline": tl}
        jdump(out_dir / "packets" / f"{code}.json", pk)
        packets.append(code)
    jdump(out_dir / "public_scene.json", {"scene": scene_txt, "items": ITEM_JA, "note": "公開の場面の説明。数量は配置から数えた公開の値"})
    jdump(out_dir / "standard.json", R.COLLATION_STANDARD)
    jdump(base / "evaluator_only" / "collation_code_map.json", {"note": "照合者に見せない対応表（評価側だけ）", "map": cmap})
    blob = "".join((out_dir / "packets" / f"{c}.json").read_text(encoding="utf-8") for c in packets) + (out_dir / "public_scene.json").read_text(encoding="utf-8")
    leak = B.scan_markers(blob, R.INTERNAL_MARKERS + [d for _, _, d, _ in dialogue_ids()] + [a.run_id, "stance", "accept_with_request", "interpretation", "conditions_now", "event_id"])
    print(json.dumps({"packets": packets, "dir": R.rel(out_dir), "leak_scan": leak}, ensure_ascii=False))
    if leak:
        raise SystemExit(f"collation packets contain internal markers: {leak}")


# ==================================================================================== 採点
def _conds(ev, scene, state_json, pid):
    c = R.cand_of(scene, state_json, pid)
    return {p: R.eval_conditions(p, c, ev) for p in PERSONS}, c


def _ref_values(ev, cand, wishes):
    return {k: ev.value(cand, w["item"], w["scope"]) for k, w in wishes.items()}


def _active_wishes(round_rec):
    """その巡の記録から、両人の有効で評価できる希望（項目|範囲 → 範囲つきの定義）。"""
    out = {}
    for p in PERSONS:
        for key, w in (round_rec["records_after"][p].get("wishes") or {}).items():
            if w["status"] == "active" and not ((w.get("scope") or {}).get("kind") == "unresolved"):
                item = key.split("|")[0]
                out[f"{p}:{key}"] = {"person": p, "item": item, "scope": w.get("scope")}
    return out


def score_dialogue(base, rep, m, did, order, labels, ev, scene):
    dl = load_dialogue(base, did)
    if dl is None:
        return {"dialogue": did, "rep": rep, "method": m, "status": "not_run"}
    st, rounds, priv = dl["state"], dl["rounds"], dl["private"]
    code = neutral_code(Path(base).name, did)
    lab = {x["utterance_id"]: x for x in (labels.get(code) or {}).get("labels", [])}
    props = {p["proposal_id"]: p for p in st["proposals"]}
    rows, prop_rows = [], []
    for pr in st["presented"]:
        pid, k = pr["proposal_id"], pr["k"]
        cond, cand = _conds(ev, scene, props[pid]["state"], pid)
        sysr = pr.get("system") or {}
        per = {}
        for p in PERSONS:
            rx = pr["reactions"].get(p) or {}
            uid = rx.get("utterance_id")
            L = lab.get(uid) if uid else None
            coll_accept = None if L is None or L.get("reaction") == "undeterminable" else (L.get("reaction") in ACCEPT_LABELS and L.get("target_proposal") == "latest")
            sys_status = (sysr.get("reaction_status") or {}).get(p)
            i_fail = bool(rx.get("interpretation_failed"))
            determinable = uid is not None and not i_fail and coll_accept is not None and sys_status is not None
            per[p] = {"reaction_obtained": rx.get("status"), "utterance_id": uid, "text": next((u["text"] for u in st["utterances"] if u["utterance_id"] == uid), None),
                      "collation": None if L is None else {k2: L.get(k2) for k2 in ("reaction", "target_proposal", "old_proposal_reaction", "priority_evidence", "priority_items", "priority_persistence", "cocreation", "ambiguous", "other_reading")},
                      "collation_accepts_latest": coll_accept, "system_status": sys_status, "system_blocked_by": (sysr.get("blocked_by") or {}).get(p), "iprime_status": (sysr.get("interpretation") or {}).get(uid),
                      "iprime_technical_failure": i_fail, "persona_stance_self_report": priv["stances"].get(f"{pid}:{p}"), "private_conditions": cond[p],
                      "determinable": determinable, "false_detection": bool(determinable and sys_status == "accept" and not coll_accept), "miss": bool(determinable and coll_accept and sys_status != "accept")}
            rows.append(dict(per[p], dialogue=did, method=m, rep=rep, k=k, proposal_id=pid, person=p))
        coll_all = None if any(per[p]["collation_accepts_latest"] is None and per[p]["reaction_obtained"] == "utterance" for p in PERSONS) else all(per[p]["collation_accepts_latest"] is True for p in PERSONS)
        prop_rows.append({"k": k, "proposal_id": pid, "ops_text": pr["ops_text"], "features": pr["features"], "physical_key": pr["physical_key"], "image_sha256": (pr.get("image") or {}).get("sha256"),
                          "system_all_explicit_accept": sysr.get("all_explicit_accept"), "collation_all_accept": coll_all, "private_all_met": all(cond[p]["all_met"] for p in PERSONS),
                          "private_met": {p: cond[p]["all_met"] for p in PERSONS}, "private_n_met": {p: f"{cond[p]['n_met']}/{cond[p]['n']}" for p in PERSONS}, "per_person": per,
                          "unpresented": {mm: dict(v, private_conditions_evaluator_only=None) for mm, v in (pr.get("unpresented") or {}).items()}})
    # 同じ時点の A・B・E（各巡の保存記録）
    abe = []
    for tr in st["selection_trace"]:
        rr = rounds.get(tr["round"])
        row = {"round": tr["round"], "base": tr["base"], "next": tr["next"], "n_candidates": tr["n_candidates"], "candidate_set_hash": tr["candidate_set_hash"], "truncated": tr.get("truncated"),
               "chosen": tr["chosen"], "physical_key": tr["physical_key"], "features": tr["features"], "weights": tr["weights"], "U_chosen": tr["U_chosen"], "F_chosen": tr["F_chosen"], "M_chosen": tr["M_chosen"],
               "op_unmet_chosen": tr["op_unmet_chosen"], "A_vs_B_layout_differs": tr["physical_key"]["A"] != tr["physical_key"]["B"], "B_vs_E_layout_differs": tr["physical_key"]["B"] != tr["physical_key"]["E"],
               "weights_B_differ_from_A": {p: tr["weights"]["B"].get(p) != tr["weights"]["A"].get(p) for p in PERSONS},
               "comparisons_applied_B": tr["comparisons_applied"]["B"], "situational_applied_B": tr["situational_applied"]["B"]}
        if rr and rr.get("selection"):
            wishes = _active_wishes(rr)
            base_c = R.cand_of(scene, props[tr["base"]]["state"], tr["base"]) if tr["base"] != "P000" else R.cand_of(scene, scene.initial_state().to_json(), "P000")
            vb = _ref_values(ev, base_c, wishes)
            states = {tr["presented_mode"]: rr["state_after"], **(rr.get("unpresented_states") or {})}
            row["reference_wishes"] = {}
            for mm, sj in states.items():
                cm = R.cand_of(scene, sj, f"{tr['next']}:{mm}")
                vm = _ref_values(ev, cm, wishes)
                row["reference_wishes"][mm] = {k2: {"base": vb[k2], "chosen": vm[k2], "delta": None if vb[k2] is None or vm[k2] is None else round(vm[k2] - vb[k2], 6)} for k2 in wishes}
                row.setdefault("private_conditions_by_mode_evaluator_only", {})[mm] = {p: R.eval_conditions(p, cm, ev)["all_met"] for p in PERSONS}
            row["selection_detail"] = {mm: {"decided_by": v["decided_by"], "n_ties": v["n_ties"], "rank_of_other_modes_choice": v["rank_of_other_modes_choice"], "total_chosen": v["total_chosen"]} for mm, v in rr["selection"].items()}
        abe.append(row)
    term = st["terminated"]
    last = prop_rows[-1] if prop_rows else None
    p4 = next((x for x in prop_rows if x["k"] == R.CAPS_PLAN["checkpoint"]), None)
    after4 = None
    if p4 and last and last["k"] > p4["k"]:
        after4 = {"features_at_4": p4["features"], "features_at_end": last["features"], "private_met_at_4": p4["private_met"], "private_met_at_end": last["private_met"],
                  "delta": {k2: round(last["features"][k2] - p4["features"][k2], 6) for k2 in p4["features"] if isinstance(p4["features"][k2], (int, float))},
                  "system_all_accept_at_4": p4["system_all_explicit_accept"], "system_all_accept_at_end": last["system_all_explicit_accept"]}
    tech = sum(1 for r in rows if r["reaction_obtained"] == "technical_failure" or r["iprime_technical_failure"])
    out = {"dialogue": did, "rep": rep, "method": m, "order": order, "status": "terminated" if term else "incomplete", "terminated": term, "n_presented": len(prop_rows),
           "outcome": {"system_consensus_termination": bool(term and term["reason"] == "all_explicit_accept"), "collation_all_accept_of_final": None if last is None else last["collation_all_accept"],
                       "private_met_final": None if last is None else last["private_met"], "private_all_met_final": None if last is None else last["private_all_met"],
                       "collation_all_accept_and_private_all_met": None if last is None or last["collation_all_accept"] is None else bool(last["collation_all_accept"] and last["private_all_met"]),
                       "reached_cap": bool(term and term["reason"] == "max_proposals"), "no_valid_proposal": bool(term and term["reason"] == "no_valid_proposal"), "n_technical_failures": tech,
                       "final_proposal": None if last is None else last["proposal_id"]},
           "fourth_proposal": {"presented": p4 is not None, "state": "not_reached" if p4 is None else "presented", "reactions_obtained": None if p4 is None else {p: p4["per_person"][p]["reaction_obtained"] for p in PERSONS},
                               "system_all_accept": None if p4 is None else p4["system_all_explicit_accept"], "private_met": None if p4 is None else p4["private_met"], "after_fourth": after4},
           "proposals": prop_rows, "person_rows": rows, "abe_by_round": abe, "initial_conditions": None}
    return out


def first_divergence(base, rep):
    """同じ反復の A・B の対話を先頭から比べ、最初に違った段を返す。"""
    a, b = load_dialogue(base, f"r{rep}A"), load_dialogue(base, f"r{rep}B")
    if a is None or b is None:
        return {"rep": rep, "status": "one_or_both_not_run"}
    sa, sb = a["state"], b["state"]
    steps = [{"round": "round0", "stage": "opening", "same_utterances": [u for u in sa["utterances"] if u["round"] == "round0"] == [u for u in sb["utterances"] if u["round"] == "round0"],
              "same_opening_fingerprint": sa["opening_fingerprint"] == sb["opening_fingerprint"]}]
    first = None
    n = max(len(sa["selection_trace"]), len(sb["selection_trace"]))
    for i in range(n):
        ta = sa["selection_trace"][i] if i < len(sa["selection_trace"]) else None
        tb = sb["selection_trace"][i] if i < len(sb["selection_trace"]) else None
        if ta is None or tb is None:
            steps.append({"round": (ta or tb)["round"], "only_in": "A" if ta else "B"})
            first = first or {"round": (ta or tb)["round"], "stage": "one_dialogue_ended"}
            break
        rn = ta["round"]
        ua = [(u["person"], u["text"]) for u in sa["utterances"] if u["round"] == rn]
        ub = [(u["person"], u["text"]) for u in sb["utterances"] if u["round"] == rn]
        ra, rb = a["rounds"].get(rn) or {}, b["rounds"].get(rn) or {}
        ea = [(u["person"], [x["kind"] for x in u["events"]]) for u in ra.get("utterances", [])]
        eb = [(u["person"], [x["kind"] for x in u["events"]]) for u in rb.get("utterances", [])]
        chk = [("public_utterances", ua == ub), ("interpretation", ea == eb), ("records_weights", ta["weights"] == tb["weights"]), ("candidate_set", ta["candidate_set_hash"] == tb["candidate_set_hash"]),
               ("selection_of_assigned_mode", ta["physical_key"]["A"] == tb["physical_key"]["B"]),
               ("presented_image", (sa["presented"][i].get("image") or {}).get("sha256") == (sb["presented"][i].get("image") or {}).get("sha256") if i < len(sa["presented"]) and i < len(sb["presented"]) else None)]
        d = next((nm for nm, ok in chk if ok is False), None)
        steps.append({"round": rn, **{nm: ok for nm, ok in chk}, "first_difference_in_round": d,
                      "within_A_dialogue_A_vs_B_same_state": ta["physical_key"]["A"] == ta["physical_key"]["B"], "within_B_dialogue_A_vs_B_same_state": tb["physical_key"]["A"] == tb["physical_key"]["B"]})
        if d and first is None:
            first = {"round": rn, "stage": d, "A_dialogue_presented": ta["next"], "physical_A": ta["physical_key"]["A"], "physical_B": tb["physical_key"]["B"]}
    return {"rep": rep, "first_divergence": first, "steps": steps,
            "reading": "public_utterances での分岐は、本人役の応答が対話ごとに新しく生成されることによる（方式の効果ではない）。方式による差は within_*_dialogue_A_vs_B_same_state（同じ状態からの A と B の選択）で見る"}


def cmd_score(a):
    base = _base(a)
    e = R.env()
    scene = e["scene"]
    ev = S3.Evaluator3(scene, e["norm"])
    lab_dir = base / "evaluator_only" / "collation" / "labels"
    labels = {p.stem: load(p) for p in sorted(lab_dir.glob("*.json"))} if lab_dir.exists() else {}
    ds = [score_dialogue(base, rep, m, did, order, labels, ev, scene) for rep, m, did, order in dialogue_ids()]
    run_result = sorted(base.glob("run_result*.json"))
    rr = load(run_result[-1]) if run_result else {}
    c0 = R.cand_of(scene, scene.initial_state().to_json(), "P000")
    summary = {"version": "pw-v6-r2-score-v1", "run_id": a.run_id, "collation_available": bool(labels), "collation_packets_labelled": sorted(labels),
               "initial_P000": {"features": {k: c0["features"][k] for k in ("lawn_area", "event_area", "seats", "rest_seats", "bench_count")}, "private_conditions": {p: R.eval_conditions(p, c0, ev) for p in PERSONS}},
               "by_method": {}, "first_divergence": [first_divergence(base, pl["rep"]) for pl in R.PLAN], "run_stopped": rr.get("stopped"), "not_run": rr.get("not_run")}
    for m in ("A", "B"):
        dm = [d for d in ds if d["method"] == m]
        done = [d for d in dm if d["status"] == "terminated"]
        pr = [r for d in done for r in d["person_rows"]]
        det = [r for r in pr if r["determinable"]]
        summary["by_method"][m] = {
            "planned": 3, "not_run": sum(1 for d in dm if d["status"] == "not_run"), "incomplete": sum(1 for d in dm if d["status"] == "incomplete"), "terminated": len(done),
            "system_consensus_termination": sum(1 for d in done if d["outcome"]["system_consensus_termination"]), "reached_cap_without_consensus": sum(1 for d in done if d["outcome"]["reached_cap"]),
            "no_valid_proposal": sum(1 for d in done if d["outcome"]["no_valid_proposal"]),
            "collation_all_accept_of_final": sum(1 for d in done if d["outcome"]["collation_all_accept_of_final"] is True), "collation_final_undetermined": sum(1 for d in done if d["outcome"]["collation_all_accept_of_final"] is None),
            "private_all_met_final": sum(1 for d in done if d["outcome"]["private_all_met_final"]), "private_met_final_by_person": {p: sum(1 for d in done if (d["outcome"]["private_met_final"] or {}).get(p)) for p in PERSONS},
            "collation_all_accept_and_private_all_met": sum(1 for d in done if d["outcome"]["collation_all_accept_and_private_all_met"] is True),
            "system_consensus_and_private_all_met": sum(1 for d in done if d["outcome"]["system_consensus_termination"] and d["outcome"]["private_all_met_final"]),
            "n_proposals": [d["n_presented"] for d in dm if d["status"] != "not_run"], "fourth_presented": sum(1 for d in done if d["fourth_proposal"]["presented"]),
            "person_proposal_units": len(pr), "reaction_obtained": {k: sum(1 for r in pr if r["reaction_obtained"] == k) for k in ("utterance", "no_response", "technical_failure")},
            "iprime_technical_failure": sum(1 for r in pr if r["iprime_technical_failure"]), "collation_undeterminable_or_missing": sum(1 for r in pr if r["reaction_obtained"] == "utterance" and r["collation_accepts_latest"] is None),
            "determinable": len(det), "false_detection": sum(1 for r in det if r["false_detection"]), "miss": sum(1 for r in det if r["miss"]),
            "system_accept": sum(1 for r in det if r["system_status"] == "accept"), "collation_accept": sum(1 for r in det if r["collation_accepts_latest"]),
            "rounds_with_selection": sum(len(d["abe_by_round"]) for d in done), "rounds_B_weights_differ_from_A": sum(1 for d in done for x in d["abe_by_round"] if any(x["weights_B_differ_from_A"].values())),
            "rounds_A_vs_B_layout_differs": sum(1 for d in done for x in d["abe_by_round"] if x["A_vs_B_layout_differs"]), "rounds_B_vs_E_layout_differs": sum(1 for d in done for x in d["abe_by_round"] if x["B_vs_E_layout_differs"]),
            "rounds_truncated_candidates": sum(1 for d in done for x in d["abe_by_round"] if x.get("truncated"))}
    jdump(base / "evaluator_only" / "score_summary.json", summary)
    jdump(base / "evaluator_only" / "score_by_dialogue.json", ds)
    print(json.dumps({"collation": summary["collation_available"], "by_method": summary["by_method"], "first_divergence": [(x.get("rep"), x.get("first_divergence")) for x in summary["first_divergence"]]}, ensure_ascii=False, indent=1))
    return summary, ds


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["packets", "score"])
    ap.add_argument("--run-id", default="pw-r2-20261215a")
    ap.add_argument("--base", default=None, help="無料確認の保存先を直接指定する時だけ（実行の保存先は --run-id）")
    a = ap.parse_args()
    {"packets": cmd_packets, "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    main()
