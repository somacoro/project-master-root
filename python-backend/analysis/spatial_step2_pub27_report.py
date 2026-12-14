"""step2 v2.7-dev: FH（実記録）と保存済み RG（v2.6）の並置・集計・図・教授用の説明（2026-12-08）。API を使わない。

送信系（spatial_step2_pub27.py、設計ハッシュに含む）とは別ファイル。保存済みの記録・E・公開希望の採点（wish_scoring/）を読むだけで、
記録・採点・規則は変えない。RG の原ログ・図・v2.6 の教授用資料は読むだけで上書きしない（出力は v2_7/fh_vs_rg_report/）。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pub27_report.py --run-id s2v27-FH-20261208a
"""
import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import spatial_step2_pub26 as M26  # noqa: E402
import spatial_step2_pub26_report as RP  # noqa: E402
import spatial_step2_pub27 as M27  # noqa: E402
from plaza_backend.consensus_b import pilot_b as PB  # noqa: E402

OUT = M27.OUT
REPORT = OUT / "fh_vs_rg_report"
RG3_RUN_ID = "s2v26-P3-20261208a"
RG3_CID = "s3c_role_split_three"
METHODS = ("FH", "RG")
METHOD_J = {"FH": "FH（公開の全履歴を読むLLM）", "RG": "RG（人物別の記録＋数値生成器）"}
SAME_POS_M, SAME_YAW_DEG = 0.01, 0.5      # 図で「直前案と同じ」と表示する閾値（表示用。採点には使わない）
DIFF_POS_M, DIFF_YAW_DEG = 0.10, 2.0      # 両方式の案が「分かれた」とみなす閾値（公開希望の採点の keep と同じ値）
REACT_J = {"accept": "受容", "request_change": "変更要求", "hold": "保留", None: "反応欄なし"}
STATUS_J = {"proposed": "案あり", "declined_by_generator": "案なし（生成器の辞退）", "invalid": "無効", "geometry_violation": "幾何違反",
            "invalid_output": "出力不正"}
END_J = {"agreed": "合意", "round_limit": "未合意（最大4案）"}
_load, jdump, now_iso, rel = M26._load, M26.jdump, M26.now_iso, M26.rel


# ====================================================================== 読み込み
def ddir_of(method, cid, run_id):
    if method == "FH":
        return OUT / "fh_real" / run_id / "dialogues" / cid
    if cid == RG3_CID:
        return M26.OUT / "pilot_real" / RG3_RUN_ID / "dialogues" / cid
    return M27.RG_RUN / "dialogues" / cid


def _round_of(eid):
    part = eid.split("-")[1]
    return int(part[1:]) if part.startswith("r") else 0


_FW = str.maketrans("１２３４５６７８９０", "1234567890")


def named_ids(t):
    """発話の文字列で名指しされた公開ベンチ（表示用）。「ベンチ3台」は台数なので除き、「ベンチ1と2」「ベンチ2か3」は両方を数える。"""
    import re
    t = (t or "").translate(_FW)
    ids = set()
    for m in re.finditer(r"ベンチ\s*([1-9](?:\s*(?:と|・|、|,|や|か)\s*[1-9])*)(?!\s*[0-9]*\s*台)", t):
        ids |= {f"bench#{d}" for d in re.findall(r"[1-9]", m.group(1))}
    ids |= {f"bench#{d}" for d in re.findall(r"bench#([1-9])", t)}
    return ids


def _utterances(snap):
    out = []
    for e in snap["events"]:
        ev = e["event"]
        if ev.get("kind") != "utterance":
            continue
        it = e.get("interpretation") or {}
        ids = named_ids(ev.get("text"))
        out.append({"event_id": ev["event_id"], "speaker": ev["speaker"], "text": ev.get("text"), "selected": ev.get("selected"),
                    "reaction_choice": ev.get("reaction_choice"), "reaction_to": ev.get("reaction_to"), "round": _round_of(ev["event_id"]),
                    "i_outcome": it.get("outcome"), "not_applied_meaning": it.get("not_applied_meaning"), "clarification": it.get("clarification"),
                    "records_created": [c for r in e.get("results") or [] for c in (r.get("created") or [])],
                    "records_changed": [c for r in e.get("results") or [] for c in (r.get("changed") or r.get("updated") or [])],
                    "named_public_ids": sorted(ids)})
    return out


def method_view(method, cid, case, run_id):
    """1対話の並置用の集計。RG は v2.6 の dialogue_view（記録の一覧を含む）に足し、FH は同じ形で作る。"""
    d = ddir_of(method, cid, run_id)
    snap = _load(d / "support" / "support_record.json")
    summ = _load(d / "evaluator_only" / "dialogue_summary.json")
    es = _load(d / "evaluator_only" / "e_scores.json")
    full = _load(d / "user_role_and_evaluator_only" / "full_record.json")
    persons = list(case["public"]["persons"])
    init = snap["scene_public"]["initial_layout"]
    rgv = RP.dialogue_view(d, case) if method == "RG" else None
    rg_props = {p["proposal_id"]: p for p in (rgv or {}).get("proposals") or []}
    gin = {io["input"]["proposal_id"]: (k, io["input"]) for k, io in enumerate(snap["role_io"]) if io["role"] in ("G", M27.FH_ROLE)}
    utts = _utterances(snap)
    shown = {}
    for t in full["p_turns"]:
        cp = ((t.get("p_input") or {}).get("public") or {}).get("current_proposal")
        if cp:
            shown.setdefault(cp["proposal_id"], {}).setdefault(t["person"], {"has_layout": cp.get("has_layout"), "notice": cp.get("notice")})
    props, prev = [], None
    for p in snap["proposals"]:
        pid, lay = p["proposal_id"], p.get("layout")
        k, gi = gin.get(pid, (None, None))
        row = {"proposal_id": pid, "round": p["round"], "status": p["status"], "based_on": p.get("based_on"), "layout": lay,
               "reason_claimed": p.get("reason_claimed"), "validation_problems": p.get("validation_problems"), "g_role_io_index": k,
               "presented_to_p": shown.get(pid), "moved_from_initial": PB.moved(lay, init) if lay else None,
               "moved_from_previous_valid": PB.moved(lay, prev) if (lay and prev) else None, "previous_valid_layout": prev}
        if method == "FH":
            row["fh_input"] = {"history_event_ids": [h.get("event_id") for h in (gi or {}).get("public_history") or []],
                               "past_proposal_ids": [q.get("proposal_id") for q in (gi or {}).get("proposals") or []]}
        else:
            rp = rg_props.get(pid) or {}
            row["rg_records_before"] = rp.get("records_before")
            row["rg_generator"] = rp.get("generator")
        mv = row["moved_from_previous_valid"]
        row["same_as_previous_valid"] = bool(mv) and all(m and m["dist_m"] <= SAME_POS_M and m["dyaw_deg"] <= SAME_YAW_DEG for m in mv.values())
        row["count"] = len(lay) if lay else None
        row["ids_changed_vs_initial"] = (sorted({o["id"] for o in lay} ^ {o["id"] for o in init}) if lay else None)
        rnd = next((r for r in snap["rounds"] if r.get("proposal_id") == pid), None)
        row["reactions"] = {pp: [(u["reaction_choice"], u["reaction_to"], u["event_id"]) for u in utts
                                 if u["speaker"] == pp and u["round"] == p["round"] and u["reaction_choice"]] for pp in persons}
        row["pilot_rule"] = (rnd or {}).get("pilot_rule")
        row["old_rule_end"] = (((rnd or {}).get("old_rule") or {}).get("end") or {}).get("end_status")
        row["e"] = next((r for r in es["rows"] if r["layout_of"] == pid), None)
        row["named_before"] = sorted({i for u in utts if u["round"] < p["round"] for i in u["named_public_ids"]})
        props.append(row)
        if lay:
            prev = lay
    valid = [p for p in props if p["layout"]]
    return {"method": method, "case_id": cid, "label": case["label"], "persons": persons, "summary": summ, "utterances": utts,
            "proposals": props, "last_valid_proposal_id": valid[-1]["proposal_id"] if valid else None, "initial_layout": init,
            "e_initial": next((r for r in es["rows"] if r["layout_of"] == "initial"), None), "elapsed_sec": full.get("elapsed_sec"),
            "p_turns": [{"person": t["person"], "tag": t["tag"], "status": t["status"], "attempts": (t.get("call") or {}).get("attempts"),
                         "failure": (t.get("call") or {}).get("failure_kind")} for t in full["p_turns"]],
            "source": {"support_record": rel(d / "support" / "support_record.json"), "e_scores": rel(d / "evaluator_only" / "e_scores.json"),
                       "full_record": rel(d / "user_role_and_evaluator_only" / "full_record.json"),
                       "dialogue_summary": rel(d / "evaluator_only" / "dialogue_summary.json")},
            "rg_lost": (rgv or {}).get("lost_correction_opportunities")}


def wish_of(method, cid):
    p = OUT / "wish_scoring" / f"{method}_{cid}.json"
    return _load(p) if p.exists() else None


def attach_wish(v, w):
    if not w:
        return
    per = {x["proposal_id"]: x for x in w["per_proposal"]}
    for p in v["proposals"]:
        p["wish"] = per.get(p["proposal_id"])
        p["wish_rows"] = [r for r in w["rows"] if r["proposal_id"] == p["proposal_id"]]
    v["wish_no_subsequent"] = w.get("no_subsequent_proposal")
    v["wish_problems"] = w.get("annotation_problems")


# ====================================================================== 集計
def _e_all(p):
    e = p.get("e") or {}
    pp = e.get("per_person") or {}
    if not pp:
        return None
    vs = [v["conditions"]["verdict"] for v in pp.values()]
    if not p.get("layout") or all(x == "no_layout" for x in vs):
        return "no_layout"
    return "satisfied" if all(x == "satisfied" for x in vs) else "undeterminable" if any(x not in ("satisfied", "violated") for x in vs) else "violated"


def scene_row(v):
    s = v["summary"]
    tech = s["p_turn_status"].get("technical_failure", 0) + sum(1 for u in v["utterances"] if u["i_outcome"] in ("error", "technical_failure"))
    return {"method": v["method"], "case_id": v["case_id"], "label": v["label"], "status": "completed", "end": s["end"], "end_proposal_id": s["end_proposal_id"],
            "last_valid_proposal_id": v["last_valid_proposal_id"], "rounds": s["rounds"],
            "proposals": [{"proposal_id": p["proposal_id"], "status": p["status"], "same_as_previous_valid": p["same_as_previous_valid"],
                           "reactions": {pp: [r[0] for r in rs] for pp, rs in p["reactions"].items()}, "e_all_private": _e_all(p),
                           "e_by_person": {pp: x["conditions"]["verdict"] for pp, x in ((p.get("e") or {}).get("per_person") or {}).items()},
                           "old_rule_end": p["old_rule_end"]} for p in v["proposals"]],
            "technical_failures_in_dialogue": tech, "stopped": s.get("stopped"), "not_run": s.get("not_run"),
            "runner_end_equals_recomputed": s.get("runner_end_equals_recomputed"), "elapsed_sec": v["elapsed_sec"]}


REACH_DEF = ("全員が同じ最新の有効案を明示受容し（pilot-termination-explicit-v0 の agreed）、かつ E がその案で全員の当該時点の私的条件の充足を確認した。"
             "場面ごとに最大1。分母は各方式とも両立可能な①〜④の4")


def reach(views):
    out = {}
    for m in METHODS:
        rows = []
        for cid in M27.COMPATIBLE:
            v = views[m].get(cid)
            if v is None:
                rows.append({"case_id": cid, "category": "not_run"})
                continue
            s = v["summary"]
            ag = next((p for p in v["proposals"] if p["proposal_id"] == s["end_proposal_id"]), None) if s["end"] == "agreed" else None
            if s.get("stopped"):
                cat = "budget_stop"
            elif ag is not None:
                ea = _e_all(ag)
                cat = {"satisfied": "reached", "violated": "accepted_with_private_violation"}.get(ea, "accepted_undeterminable")
            elif not any(p["layout"] for p in v["proposals"]):
                cat = "no_valid_proposal"
            elif scene_row(v)["technical_failures_in_dialogue"]:
                cat = "no_agreement_with_technical_failure"
            else:
                cat = "no_agreement"
            sat_not_acc = [p["proposal_id"] for p in v["proposals"] if _e_all(p) == "satisfied" and not ((p.get("pilot_rule") or {}).get("agreed"))]
            rows.append({"case_id": cid, "category": cat, "reached_at": ag["proposal_id"] if cat == "reached" else None,
                         "rounds_to_reach": ag["round"] if cat == "reached" else None,
                         "e_all_satisfied_but_not_all_accepted": sat_not_acc,
                         "technical_failures_in_dialogue": scene_row(v)["technical_failures_in_dialogue"]})
        cats = ["reached", "accepted_with_private_violation", "accepted_undeterminable", "no_agreement", "no_agreement_with_technical_failure",
                "no_valid_proposal", "budget_stop", "not_run"]
        out[m] = {"definition": REACH_DEF, "denominator": len(M27.COMPATIBLE), "reached": sum(1 for r in rows if r["category"] == "reached"),
                  "breakdown": {c: sum(1 for r in rows if r["category"] == c) for c in cats}, "rows": rows}
    return out


def _layout_diff(a, b):
    if not a or not b:
        return None
    ma = {o["id"]: o for o in a}
    out = {}
    for o in b:
        r = ma.get(o["id"])
        out[o["id"]] = None if r is None else {"dist_m": round(math.hypot(o["x"] - r["x"], o["z"] - r["z"]), 3),
                                               "dyaw_deg": round(abs(((o["yaw_deg"] - r["yaw_deg"]) + 180) % 360 - 180), 2)}
    return out


def first_divergence(vf, vr):
    """同じ公開初発から、両方式の案が最初に分かれた所（案の番号順に、配置→共有初発の希望の判定→反応の順で比べる）。"""
    steps = []
    n = max(len(vf["proposals"]), len(vr["proposals"]))
    first = None
    for k in range(n):
        pf = vf["proposals"][k] if k < len(vf["proposals"]) else None
        pr = vr["proposals"][k] if k < len(vr["proposals"]) else None
        st = {"index": k + 1, "FH": pf and pf["proposal_id"], "RG": pr and pr["proposal_id"]}
        if pf is None or pr is None:
            st["diverged_on"] = ["existence"]
            st["note"] = ("FH はこの番号の案を出していない（対話終了）" if pf is None else "RG はこの番号の案を出していない（対話終了）")
            steps.append(st)
            first = first or st
            break
        dl = _layout_diff(pf["layout"], pr["layout"])
        st["layout_status"] = {"FH": pf["status"], "RG": pr["status"]}
        st["layout_diff_by_object"] = dl
        on = []
        if (pf["layout"] is None) != (pr["layout"] is None):
            on.append("has_layout")
        elif dl and any(x is None or x["dist_m"] > DIFF_POS_M or x["dyaw_deg"] > DIFF_YAW_DEG for x in dl.values()):
            on.append("layout")
        wf = {r["uid"]: r["verdict"] for r in pf.get("wish_rows") or [] if r["origin"] == "shared_initial"}
        wr = {r["uid"]: r["verdict"] for r in pr.get("wish_rows") or [] if r["origin"] == "shared_initial"}
        dw = sorted(u for u in set(wf) | set(wr) if wf.get(u) != wr.get(u))
        st["shared_wish_verdict_diff"] = [{"uid": u, "FH": wf.get(u), "RG": wr.get(u)} for u in dw]
        if dw:
            on.append("shared_wish_verdicts")
        rf = {pp: [r[0] for r in rs] for pp, rs in pf["reactions"].items()}
        rr = {pp: [r[0] for r in rs] for pp, rs in pr["reactions"].items()}
        st["reactions"] = {"FH": rf, "RG": rr}
        if rf != rr:
            on.append("reactions")
        st["e_all_private"] = {"FH": _e_all(pf), "RG": _e_all(pr)}
        st["diverged_on"] = on
        steps.append(st)
        if on and first is None:
            first = st
    return {"first": first, "steps": steps, "thresholds": {"pos_m": DIFF_POS_M, "yaw_deg": DIFF_YAW_DEG},
            "note": "配置は公開IDごとの位置・向きの差。共有初発の希望の判定は同じ単位・同じ基準（public-wish-score-v0）。反応は本人役の明示反応欄"}


# ====================================================================== 生ログとの照合（説明文の主張を自動で確かめる）
def _dist(o, t):
    return math.hypot(o["x"] - t["x"], o["z"] - t["z"])


def _obj(lay, i):
    return next((o for o in lay or [] if o["id"] == i), None)


def timeline_checks(views, v3):
    T1 = M26.T12[0]
    out = {}
    # ① ベンチ1・2は位置・向きとも据え置き（両方式の各案）
    c1 = {}
    for m in METHODS:
        v = views[m]["s1_initial_partial"]
        c1[m] = [{"proposal_id": p["proposal_id"], **{i: p["moved_from_initial"][i] for i in ("bench#1", "bench#2")}} for p in v["proposals"] if p["layout"]]
    out["s1_bench1_bench2_kept"] = {"by_method": c1, "holds": {m: all(x[i]["dist_m"] <= 0.10 and x[i]["dyaw_deg"] <= 2.0 for x in c1[m] for i in ("bench#1", "bench#2"))
                                                               for m in METHODS}}
    # ③ RG: 距離の希望（A-in-1「2メートルちょっと」）は記録されず、P に通知されていない。A-r2-1「2.2メートルほど」が記録され P003 に反映
    v = views["RG"]["s3_role_split"]
    a_in = next(u for u in v["utterances"] if u["event_id"] == "A-in-1")
    a_r2 = next(u for u in v["utterances"] if u["event_id"] == "A-r2-1")
    full = _load(ddir_of("RG", "s3_role_split", None) / "user_role_and_evaluator_only" / "full_record.json")
    shown_texts = json.dumps([((t.get("p_input") or {}).get("public") or {}) for t in full["p_turns"]], ensure_ascii=False)
    na = a_in["not_applied_meaning"] or ""
    p3 = next(p for p in v["proposals"] if p["proposal_id"] == "P003")
    p2 = next(p for p in v["proposals"] if p["proposal_id"] == "P002")
    out["s3_rg_distance_timeline"] = {
        "A_in_1_outcome": a_in["i_outcome"], "A_in_1_not_applied_meaning": na,
        "not_applied_meaning_shown_to_p": bool(na) and na[:20] in shown_texts,
        "clarification_shown_to_p": bool(a_in["clarification"]) and a_in["clarification"][:20] in shown_texts,
        "A_r2_1_text_has_2_2": "2.2メートルほど" in (a_r2["text"] or ""), "A_r2_1_records_created": a_r2["records_created"],
        "P002_bench1_to_T1_m": round(_dist(_obj(p2["layout"], "bench#1"), T1), 3), "P003_bench1_to_T1_m": round(_dist(_obj(p3["layout"], "bench#1"), T1), 3),
        "P003_records_before_include_A_w005": any(r["id"] == "A:w005" for r in p3["rg_records_before"] or [])}
    x = out["s3_rg_distance_timeline"]
    x["holds"] = (not x["not_applied_meaning_shown_to_p"]) and x["A_r2_1_text_has_2_2"] and "A:w005" in x["A_r2_1_records_created"] \
        and abs(x["P003_bench1_to_T1_m"] - 2.2) <= 0.05 and x["P003_records_before_include_A_w005"]
    # 3人版（RG のみ）: 木1への向き
    if v3 is not None:
        a1 = next(u for u in v3["utterances"] if u["event_id"] == "A-in-1")
        ar = {u["event_id"]: u for u in v3["utterances"] if u["speaker"] == "A" and u["round"] >= 1}
        pp = {p["proposal_id"]: p for p in v3["proposals"]}
        rec_p1 = pp["P001"]["rg_records_before"] or []
        a_w001 = next((r for r in rec_p1 if r["id"] == "A:w001"), None)
        yaw = {k: round(_obj(p["layout"], "bench#1")["yaw_deg"], 3) for k, p in pp.items() if p["layout"]}
        out["three_rg_facing_timeline"] = {
            "A_in_1_text": a1["text"], "A_in_1_says_face_tree": "向けたい" in (a1["text"] or ""),
            "A_records_before_P001": [(r["id"], r["summary"]) for r in rec_p1 if r["owner"] == "A"],
            "A_w001_has_faces": bool(a_w001 and "faces(" in (a_w001["summary"] or "")),
            "A_w005_created_at": [u["event_id"] for u in v3["utterances"] if "A:w005" in u["records_created"]],
            "A_w005_in_P002_records": any(r["id"] == "A:w005" and "faces(" in (r["summary"] or "") for r in pp["P002"]["rg_records_before"] or []),
            "bench1_yaw_by_proposal": yaw,
            "later_A_utterances": {k: {"i_outcome": u["i_outcome"], "not_applied_meaning": u["not_applied_meaning"], "reaction": u["reaction_choice"]}
                                   for k, u in ar.items() if k != "A-r1-1"},
            "end": v3["summary"]["end"], "rounds": v3["summary"]["rounds"], "proposals": len(v3["proposals"]),
            "e_all_private_by_proposal": {p["proposal_id"]: _e_all(p) for p in v3["proposals"]}}
        y = out["three_rg_facing_timeline"]
        y["holds"] = (y["A_in_1_says_face_tree"] and not y["A_w001_has_faces"] and y["A_w005_created_at"] == ["A-r1-1"] and y["A_w005_in_P002_records"]
                      and abs(yaw["P001"] - 0.0) < 1e-6 and abs(yaw["P002"] - 154.648) < 0.01 and yaw["P003"] == yaw["P002"] == yaw["P004"]
                      and y["end"] == "round_limit" and y["proposals"] == 4)
    return out


# ====================================================================== 図
def _react_short(rs):
    return "/".join(REACT_J.get(r[0], r[0]) + ("" if r[1] is None else "") for r in rs) or "—"


def _pinfo(p, persons):
    L = ["反応 " + " ".join(f"{pp}:{_react_short(p['reactions'][pp])}" for pp in persons)]
    e = p.get("e")
    if e and p["layout"]:
        pv = e["per_person"]
        L.append("E 私的条件 " + " ".join(f"{pp}{'○' if pv[pp]['conditions']['verdict'] == 'satisfied' else '×'}" for pp in persons))
        L.append("理想差 " + " ".join(f"{pp} {(pv[pp].get('ideal_diff') or {}).get('pos_diff_mean_m', '—')}m/{(pv[pp].get('ideal_diff') or {}).get('yaw_diff_mean_deg', '—')}°"
                                     for pp in persons))
    w = p.get("wish")
    if w and p["layout"]:
        si, md = w["shared_initial"], w["method_dialogue"]
        t = f"公開希望 初発 {si['satisfied']}/{si['unsatisfied']}/{si['undeterminable']}"
        if md["units"]:
            t += f"・対話 {md['satisfied']}/{md['unsatisfied']}/{md['undeterminable']}"
        L.append(t + "（充足/未充足/判定不能）")
    return "\n".join(L)


def _notes(p, case):
    em = RP._e_notes(p.get("e"), case)
    mv = p["moved_from_previous_valid"] if p["previous_valid_layout"] else p["moved_from_initial"]
    out = {}
    for o in p["layout"]:
        m = (mv or {}).get(o["id"])
        a = "—" if not m else ("据え置き" if m["dist_m"] <= SAME_POS_M and m["dyaw_deg"] <= SAME_YAW_DEG else f"Δ{m['dist_m']:.1f}m {m['dyaw_deg']:.0f}°")
        e = em.get(o["id"], "").replace("E対応 ", "E:")
        out[o["id"]] = a + ("\n" + e if e else "")
    return out


def _panel_proposal(ax, p, case, method, init):
    plt_title = f"{method} {p['proposal_id']}"
    if not p["layout"]:
        RP._plaza(ax, plt_title + "：" + STATUS_J.get(p["status"], p["status"]))
        shown = next(iter((p.get("presented_to_p") or {}).values()), {}) or {}
        msg = "配置なし。本人役に表示した通知:\n" + "\n".join(_wrap(shown.get("notice") or p.get("reason_claimed") or "（通知なし）", 30)[:6])
        ax.text(10, 5, msg, ha="center", va="center", fontsize=5.6, color="#7a1f17", bbox=dict(boxstyle="round,pad=0.25", fc="#ffffffee", ec="#c99"))
        return
    ghost = p["previous_valid_layout"] or init
    same = p["same_as_previous_valid"]
    title = plt_title + ("（＝直前の有効案と同じ）" if same else "") + ("　灰の破線=直前の有効案" if p["previous_valid_layout"] else "　灰の破線=初期配置")
    RP._plaza(ax, title)
    gl = {o["id"]: o for o in ghost}
    notes = _notes(p, case)
    for o in p["layout"]:
        RP._draw_bench(ax, o, RP._pub_label(o["id"]), named=o["id"] in set(p["named_before"]), note=notes.get(o["id"]), ghost=gl.get(o["id"]))
    if same:
        ax.text(0.3, 9.7, "直前案と同じ", ha="left", va="top", fontsize=7, color="#b3261e", fontweight="bold")


def _wrap(t, n):
    t = (t or "").replace("\n", " ")
    return [t[i:i + n] for i in range(0, len(t), n)] or [""]


def _end_text(v, rch):
    s = v["summary"]
    lines = [METHOD_J[v["method"]], f"終了: {END_J.get(s['end'], s['end'])}" + (f"（{s['end_proposal_id']}）" if s["end"] == "agreed" else
                                                                           f"（最後の有効案 {v['last_valid_proposal_id'] or 'なし'}）"),
             f"提示案 {len(v['proposals'])}・ラウンド {s['rounds']}・所要 {v['elapsed_sec']} 秒"]
    if rch:
        lines.append("到達（①〜④の定義）: " + ("あり " + rch["reached_at"] if rch["category"] == "reached" else rch["category"]))
    stt = [p["status"] for p in v["proposals"]]
    if any(x != "proposed" for x in stt):
        lines.append("案の状態: " + "、".join(f"{p['proposal_id']}={STATUS_J.get(p['status'], p['status'])}" for p in v["proposals"]))
    if v["method"] == "RG":
        lines.append("I の結果: " + ", ".join(f"{k}={n}" for k, n in sorted(_count([u["i_outcome"] for u in v["utterances"]]).items())))
    else:
        lines.append("I の呼び出し 0（FH は原文を直接読む）")
    nn = v.get("wish_no_subsequent") or []
    if nn:
        lines.append(f"最終案の後の公開希望（後続案なし）{len(nn)} 単位")
    return "\n".join(lines)


def _count(xs):
    out = {}
    for x in xs:
        out[x] = out.get(x, 0) + 1
    return out


def fig_transition(case, vs, path, reach_rows=None, title_prefix=""):
    """上段: 各人の理想図＋共通の公開初期配置。以下、方式ごとに初案から終了までを同じ視点・縮尺で並べる。"""
    plt = RP._mpl()
    persons = case["public"]["persons"]
    methods = [m for m in METHODS if m in vs]
    ncol = 5
    fig = plt.figure(figsize=(21, 2.75 * (1 + len(methods)) + 0.3))
    gs = fig.add_gridspec(1 + len(methods), ncol, width_ratios=[1, 1, 1, 1, 0.82], wspace=0.08, hspace=0.5)
    for k, p in enumerate(persons):
        RP._panel_ideal(fig.add_subplot(gs[0, k]), case, p)
    init = M26.R.build_scene_public(case)["initial_layout"]
    k0 = len(persons)
    ax = fig.add_subplot(gs[0, k0])
    RP._panel_layout(ax, "共通の公開初期配置（両方式で同じ）" if len(methods) > 1 else "公開初期配置", init)
    axt = fig.add_subplot(gs[0, k0 + 1:])
    axt.axis("off")
    shared = [u for u in next(iter(vs.values()))["utterances"] if u["round"] == 0]
    wn = 34 if k0 + 1 == ncol - 1 else 70
    st = ["共通の初回発話（S-in-end 前の公開発話。両方式で同じ）" if len(methods) > 1 else "初回発話（S-in-end 前の公開発話）"] + [f"{u['event_id']}: " + "\n   ".join(_wrap(u["text"], wn)) for u in shared]
    axt.text(0.02, 0.98, "\n".join(st), ha="left", va="top", fontsize=6.8, transform=axt.transAxes)
    for r, m in enumerate(methods, start=1):
        v = vs[m]
        props = v["proposals"]
        for k in range(4):
            ax = fig.add_subplot(gs[r, k])
            if k < len(props):
                _panel_proposal(ax, props[k], case, m, init)
                ax.text(0.0, -0.1, _pinfo(props[k], persons), ha="left", va="top", fontsize=6.2, transform=ax.transAxes)
            else:
                ax.axis("off")
                if k == len(props):
                    ax.text(0.5, 0.5, f"（{m}: {props[-1]['proposal_id'] if props else '案なし'} で終了。以降の案なし）", ha="center", va="center",
                            fontsize=8, color="#666", transform=ax.transAxes)
        axt = fig.add_subplot(gs[r, ncol - 1])
        axt.axis("off")
        rr = next((x for x in (reach_rows or {}).get(m, []) if x["case_id"] == case["case_id"]), None)
        axt.text(0, 1, _end_text(v, rr), ha="left", va="top", fontsize=7.4, transform=axt.transAxes)
    fig.suptitle(f"{title_prefix}場面{case['label']} {case['case_id']}：{RP._short(case['setting'], 100)}", fontsize=10.5, x=0.01, ha="left")
    fig.text(0.01, -0.035, "実LLMには画像から抽出した本文を提示（本人役 P も FH も理想図の画像は受け取らない。FH と RG は私的条件・理想図の本文を受け取らない）。"
             "上段の理想図は評価・相談用（i1… は理想図内の仮番号）。公開配置の #k は公開ID。赤の太枠=その案より前の発話で名指しされたベンチ（文字列の「ベンチk」。「ベンチ3台」は除く）、"
             "「E:A:i1」=E が理想差の採点で対応付けた理想図の物体（名指しとは別）。各ベンチの「Δ」は直前の有効案（初案は初期配置）からの移動距離と最短回転角。"
             "同じ視点・縮尺（20 m×10 m、x=東・z=北、短線=座面の正面）。", fontsize=7, color="#444", ha="left", wrap=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)


def fig_overview(cases, views, reach_res, path):
    plt = RP._mpl()
    n = len(cases)
    fig, axes = plt.subplots(n, 6, figsize=(23, 2.75 * n + 0.6), gridspec_kw={"width_ratios": [1, 1, 1, 1, 1, 0.95], "wspace": 0.08, "hspace": 0.45})
    for r, case in enumerate(cases):
        ax = axes[r]
        for k, p in enumerate(case["public"]["persons"][:2]):
            RP._panel_ideal(ax[k], case, p)
        init = M26.R.build_scene_public(case)["initial_layout"]
        RP._panel_layout(ax[2], f"{case['label']} 共通の公開初期配置", init)
        lines = []
        for c, m in ((3, "FH"), (4, "RG")):
            v = views[m][case["case_id"]]
            valid = [p for p in v["proposals"] if p["layout"]]
            last = valid[-1] if valid else None
            s = v["summary"]
            if last:
                ttl = f"{m} " + (f"合意案 {last['proposal_id']}" if s["end"] == "agreed" else f"最後の有効案 {last['proposal_id']}（未合意）")
                RP._plaza(ax[c], ttl + "　灰=初期")
                gl = {o["id"]: o for o in init}
                em = RP._e_notes(last.get("e"), case)
                for o in last["layout"]:
                    RP._draw_bench(ax[c], o, RP._pub_label(o["id"]), named=o["id"] in set(last["named_before"]),
                                   note=em.get(o["id"], "").replace("E対応 ", "E:"), ghost=gl.get(o["id"]))
            else:
                RP._empty(ax[c], f"{m}", "有効な案なし")
            rr = next(x for x in reach_res[m]["rows"] if x["case_id"] == case["case_id"]) if case["case_id"] in M27.COMPATIBLE else None
            lines.append(f"{m}: {END_J.get(s['end'], s['end'])}（{s['end_proposal_id'] if s['end'] == 'agreed' else v['last_valid_proposal_id']}）・案{len(v['proposals'])}")
            lines.append("  反応 " + " ".join(f"{p['proposal_id']}[" + ",".join(_react_short(p['reactions'][pp]) for pp in v['persons']) + "]" for p in v["proposals"]))
            lines.append("  E 全員の私的条件 " + " ".join(f"{p['proposal_id']}{'○' if _e_all(p) == 'satisfied' else '×' if p['layout'] else '案なし'}" for p in v["proposals"]))
            if rr:
                lines.append("  到達: " + ("あり" if rr["category"] == "reached" else rr["category"]))
        ax[5].axis("off")
        ax[5].text(0, 1, "\n".join(lines), ha="left", va="top", fontsize=6.6, transform=ax[5].transAxes)
    fig.suptitle("FH（2026-12-08 実行）と保存済み RG（v2.6）：同じ5場面・同じ公開初発。各人の理想図／共通の初期配置／各方式の最終（合意案または最後の有効案）",
                 fontsize=11, x=0.01, ha="left")
    fig.text(0.01, 0.002, "実LLMには画像から抽出した本文を提示。非同時の各1対話（RG は v2.6 の保存結果、FH は v2.7 で追加）。到達の分母は両立可能な①〜④の4。"
             "⑤は評価側で両立不能が証明された別掲の例。開発用の場面で、段階Bの確認例ではない。赤の太枠=名指しされたベンチ、E:=E が理想差の採点で対応付けた物体。",
             fontsize=7.5, color="#444", ha="left")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)


# ====================================================================== 文書（Markdown）
def lk(path, text=None):
    import os
    p = Path(path)
    if not p.is_absolute():
        p = M26.ROOT / p
    return f"[{text or p.name}]({os.path.relpath(p, REPORT)})"


REFJ = {"T1": "木1", "T2": "木2", "plaza_center": "広場中心"}


def rel_text(r):
    q = next(iter(r.get("quantities", {}).values()), {}) or {}
    lab = q.get("label") or (f"{q.get('value')}" if q else "")
    t, s, ref = r["type"], r.get("subject"), REFJ.get(r.get("reference"), r.get("reference"))
    if t == "distance":
        return f"{s}–{ref} {lab}"
    if t == "direction":
        return f"{s}は{ref}の{lab}"
    if t == "orientation":
        return f"{s} {lab}向き"
    if t == "faces":
        return f"{s}は{ref}を向く（{lab}）"
    if t == "same_orientation":
        return f"{'・'.join(r.get('members') or [])} 同じ向き（{lab}）"
    mem = "・".join(r.get("members") or [])
    return f"{t}({', '.join(x for x in (s, ref, mem) if x)}) {lab}"


def md_conditions(cases, views, rg3_case, v3):
    L = ["<a id=\"conditions\"></a>", "# 全場面の条件一覧（FH と RG の並置、v2.7-dev、2026-12-08）\n",
         "両方式に共通の条件と、方式ごとに違う処理を分けて示す。理想図で観察される関係（P が受け取る抽出本文）・公開希望（実際の公開初発）・"
         "設定した私的条件（作業者が場面ごとに設定し、P と E だけが持つ）は別の欄にする。場面の設定文は作業者のメモで、発話の台本ではない。\n",
         "## 1. 両方式に共通の条件\n",
         "| 項目 | 内容 |", "|---|---|",
         "| 人数・発話順 | 2人（A→B）。各ラウンドで各人が最大3 act。3人版（A→B→C）は RG だけの別掲 |",
         "| 物体の種類と初期数 | ベンチ3（同型・可動、公開ID bench#1〜#3）。木2本（T1=(6,5)、T2=(14,5)、固定のアンカー）。広場中心 (10,5) は参照点で物体ではない |",
         "| 追加・削除 | 不可（固定台数）。実際の操作: 全案で台数3・公開IDは初期と同じ（下の表で確認） |",
         "| 広場 | 20 m×10 m（x=東、z=北）。ID・敷地・衝突の検証は両方式で同じ（`validate_g_output`）。向きは mod 360 の正規化だけ |",
         "| 本人役 P の入力 | 自分の理想図の画像から抽出した本文（物体の座標・向き・関係と言葉のラベル、仮番号 i）＋その時点の自分の私的条件（文章）＋公開情報"
         "（公開仕様・初期配置・公開履歴・現在の案）。**理想図の画像そのものは送っていない**。同じ P プロンプト（v2.6 と同一の sha）|",
         "| 終了 | 閉じたラウンドの最新の有効案を全員が明示受容したら合意（pilot-termination-explicit-v0）。最大4案。旧方式の終了値は別欄 |",
         "| 案なしの通知 | 同じ表示規則。生成器の辞退・幾何違反などは P に通知文を表示し、実際に表示した内容を保存 |",
         "| 初回発話 | v2.6 の RG 実記録から `S-in-end` 前の公開済み発話の許可欄だけを再構成（3・2・2・4・2 件、再生成なし）。FH 初案の送信直前の履歴と一致を確認 |",
         "| E（評価者） | ローカルの採点。私的条件の充足・理想図との差（台数可変の対応付け）。P・生成側には返さない |",
         "",
         "## 2. 方式ごとに違う処理\n",
         "| 方式 | 生成側が受け取るもの | 案の作り方 | 実行 |", "|---|---|---|---|",
         f"| FH | 公開仕様・初期配置・公開履歴（発話の原文）・過去の公開案。一般的な `G_full_history` プロンプト | LLM が配置 JSON または辞退理由を出す。数値探索・据え置き処理なし。出力は検証だけで修正しない | v2.7（2026-12-08、{views['FH'][cases[0]['case_id']]['summary'].get('condition', 'FH')}）、I 呼び出し 0 |",
         "| RG | 解釈器 I が各発話から作った人物別の記録（希望・不可・許容・操作目標） | 数値生成器（探索＋移動の項の歯止め＋据え置き）。I が記録しなかった意味は生成に届かない | v2.6 の保存結果（2026-12-08、再実行なし） |",
         "",
         "## 3. 場面ごとの条件\n"]
    for case in cases + ([rg3_case] if rg3_case else []):
        cid = case["case_id"]
        three = cid == RG3_CID
        L.append(f"### 場面{case['label']} `{cid}`" + ("（3人版、RG のみ・別掲）" if three else "") + "\n")
        L.append(f"- 設定（作業者のメモ）: {case['setting']}")
        init = case["public"]["initial"]
        L.append("- 公開初期配置: " + "、".join(f"{o['id']} ({o['x']:g}, {o['z']:g}) {o['yaw_deg']:g}°" for o in init))
        vv = {"RG": v3} if three else {m: views[m][cid] for m in METHODS}
        ops = []
        for m, v in vv.items():
            cnt = sorted({p["count"] for p in v["proposals"] if p["layout"]})
            ch = sorted({i for p in v["proposals"] if p["layout"] for i in p["ids_changed_vs_initial"]})
            ops.append(f"{m}: 台数 {cnt or '案なし'}・公開IDの増減 {ch or 'なし'}")
        L.append("- 実際の操作（追加・削除）: " + "／".join(ops))
        comp = M26.compatibility(case)
        if comp.get("witness"):
            L.append("- 両立性（評価側だけ）: 全員の私的条件を同時に満たす配置が存在（見本あり）")
        if comp.get("incompatibility"):
            L.append("- 両立性（評価側だけ）: **両立不能**。" + comp["incompatibility"]["proof"])
        L.append("")
        L.append("| 人物 | 理想図の物体（評価側の座標。P には抽出本文で提示） | 理想図で観察される関係（P が受け取る抽出本文のラベル） | 公開初発（実際の発話） | 設定した私的条件 |")
        L.append("|---|---|---|---|---|")
        fr = _load(ddir_of("RG", cid, None) / "user_role_and_evaluator_only" / "full_record.json")
        utt0 = [u for u in (v3 if three else views["RG"][cid])["utterances"] if u["round"] == 0]
        for p in case["public"]["persons"]:
            ideal = case["private"][p]["ideal"]
            tmp = RP._tmp_ids(ideal)
            objs = "、".join(f"{tmp[o['id']]} ({o['x']:g}, {o['z']:g}) {o['yaw_deg']:g}°" for o in sorted(ideal, key=lambda o: tmp[o["id"]]))
            rels = "；".join(rel_text(r) for r in fr["private_views"][p]["ideal_from_image"]["relations"])
            said = " ".join(f"{u['event_id']}「{u['text']}」" for u in utt0 if u["speaker"] == p)
            L.append(f"| {p} | {objs} | {rels} | {said.replace('|', '／')} | {fr['private_views'][p]['conditions_desc'].replace('次の条件をすべて満たす案でなければ受け入れない: ', '')} |")
        # 理想図どうしの差（作成時の対応 A_ideal_k ↔ bench#k、評価側だけ）
        ps = case["public"]["persons"]
        diffs = []
        for k, o in enumerate(init, start=1):
            ii = {p: next((x for x in case["private"][p]["ideal"] if x["id"].endswith(f"_{k}")), None) for p in ps}
            if all(ii.values()):
                fromi = "・".join(f"{p} {math.hypot(ii[p]['x'] - o['x'], ii[p]['z'] - o['z']):.1f}m/{abs(((ii[p]['yaw_deg'] - o['yaw_deg']) + 180) % 360 - 180):.0f}°" for p in ps)
                ab = math.hypot(ii[ps[0]]["x"] - ii[ps[1]]["x"], ii[ps[0]]["z"] - ii[ps[1]]["z"])
                diffs.append(f"ベンチ{k}: 初期からの差 {fromi}、{ps[0]}–{ps[1]} の理想どうしの差 {ab:.1f}m")
        L.append("\n- 理想図の違い（作成時の対応 `X_ideal_k`↔ベンチk。評価側だけの対応で、P には伝えていない）: " + "；".join(diffs) + "\n")
    return "\n".join(L) + "\n"


def _mv_cell(p):
    if not p["layout"]:
        return "配置なし"
    base = p["moved_from_previous_valid"] if p["previous_valid_layout"] else p["moved_from_initial"]
    parts = []
    for o in p["layout"]:
        m = (base or {}).get(o["id"])
        if m and m["dist_m"] <= SAME_POS_M and m["dyaw_deg"] <= SAME_YAW_DEG:
            parts.append(f"{RP._pub_label(o['id'])} 据え置き")
        else:
            parts.append(f"{RP._pub_label(o['id'])} →({o['x']:.1f},{o['z']:.1f}) {o['yaw_deg']:.0f}°（Δ{m['dist_m']:.2f}m・{m['dyaw_deg']:.1f}°）" if m else
                         f"{RP._pub_label(o['id'])} 新規")
    return ("**直前の有効案と同じ**／" if p["same_as_previous_valid"] else "") + "、".join(parts)


def md_transitions(cases, views, reach_res, divs):
    L = ["<a id=\"transitions\"></a>", "# 両方式の配置推移図（全5場面、FH と RG、2026-12-08）\n",
         "各図の上段は各人の理想図と共通の公開初期配置、中段が FH、下段が RG（v2.6 の保存結果）。初案から終了までを同じ視点・縮尺で並べた。"
         "未合意の場面は最後の有効案まで、配置のない案（生成器の辞退）は本人役に表示した通知を示す。**実LLMには画像から抽出した本文を提示**。\n",
         "表の「直前の有効案からの変化」は初案では初期配置からの変化。Δ は移動距離と最短回転角。公開希望は共有初発（13発話）に由来する単位と、"
         "方式ごとに分かれた後の発話に由来する単位を分け、充足/未充足/判定不能で数える（同じ規則 `public-wish-score-v0`、規則は FH 実行前に固定）。"
         "E の私的条件・本人の明示反応・公開希望は別の列。\n"]
    for case in cases:
        cid = case["case_id"]
        L.append(f"## 場面{case['label']} `{cid}`\n")
        L.append(f"![場面{case['label']}](figures/{cid}.png)\n")
        L.append(f"設定（作業者のメモ）: {case['setting']}\n")
        for m in METHODS:
            v = views[m][cid]
            s = v["summary"]
            L.append(f"**{METHOD_J[m]}** — 終了: {END_J.get(s['end'], s['end'])}"
                     + (f"（{s['end_proposal_id']}）" if s["end"] == "agreed" else f"（最後の有効案 {v['last_valid_proposal_id']}）")
                     + f"、提示案 {len(v['proposals'])}、ラウンド {s['rounds']}、所要 {v['elapsed_sec']} 秒。{lk(v['source']['support_record'], '公開記録')}・"
                     f"{lk(v['source']['e_scores'], 'E')}・{lk(v['source']['full_record'], '本人役の記録')}\n")
            L.append("| 案 | 状態 | 直前の有効案からの変化 | 明示反応 | E: 私的条件 | E: 理想差（位置m/向き°） | 公開希望 初発 | 公開希望 対話 | 旧方式の終了値 |")
            L.append("|---|---|---|---|---|---|---|---|---|")
            for p in v["proposals"]:
                e = (p.get("e") or {}).get("per_person") or {}
                react = "、".join(f"{pp}: {_react_short(p['reactions'][pp])}（{','.join(r[2] for r in p['reactions'][pp])}）" for pp in v["persons"])
                ev = "、".join(f"{pp} {'○' if x['conditions']['verdict'] == 'satisfied' else '×'}" for pp, x in e.items()) if p["layout"] else "—"
                idd = "、".join(f"{pp} {(x.get('ideal_diff') or {}).get('pos_diff_mean_m')}/{(x.get('ideal_diff') or {}).get('yaw_diff_mean_deg')}"
                               for pp, x in e.items()) if p["layout"] else "—"
                w = p.get("wish") or {}
                si, md = w.get("shared_initial") or {}, w.get("method_dialogue") or {}
                sic = f"{si.get('satisfied')}/{si.get('unsatisfied')}/{si.get('undeterminable')}" if p["layout"] else f"案なし（{si.get('no_layout')}単位）"
                mdc = ("—" if not md.get("units") else f"{md.get('satisfied')}/{md.get('unsatisfied')}/{md.get('undeterminable')}") if p["layout"] else \
                    (f"案なし（{md.get('no_layout')}単位）" if md.get("units") else "—")
                L.append(f"| {p['proposal_id']} | {STATUS_J.get(p['status'], p['status'])} | {_mv_cell(p)} | {react} | {ev} | {idd} | {sic} | {mdc} | {p['old_rule_end'] or '継続'} |")
            nn = v.get("wish_no_subsequent") or []
            if nn:
                L.append(f"\n最後の案の後に述べられた公開希望（後続案なし、採点しない）: {len(nn)} 単位（" + "、".join(x["uid"] for x in nn) + "）")
            L.append("")
        dv = divs[cid]
        f = dv["first"]
        L.append("**最初に分かれた所**（同じ共有初発から）: " + _div_text(f) + "\n")
    return "\n".join(L) + "\n"


def _div_text(f):
    if not f:
        return "分かれていない"
    if "existence" in f["diverged_on"]:
        return f"{f['index']} 番目の案: {f['note']}"
    parts = []
    if "layout" in f["diverged_on"] or "has_layout" in f["diverged_on"]:
        dl = f.get("layout_diff_by_object") or {}
        big = [f"{RP._pub_label(i)} {x['dist_m']:.1f}m・{x['dyaw_deg']:.0f}°" for i, x in dl.items() if x and (x["dist_m"] > DIFF_POS_M or x["dyaw_deg"] > DIFF_YAW_DEG)]
        parts.append(f"配置（FH {f['FH']} と RG {f['RG']} の差: " + ("、".join(big) if big else f"状態 {f['layout_status']}") + "）")
    if "shared_wish_verdicts" in f["diverged_on"]:
        jj = {"satisfied": "充足", "unsatisfied": "未充足", "undeterminable": "判定不能", "no_layout": "案なし"}
        parts.append("共有初発の希望の判定（" + "、".join(f"{x['uid']} FH {jj.get(x['FH'], x['FH'])}／RG {jj.get(x['RG'], x['RG'])}" for x in f["shared_wish_verdict_diff"]) + "）")
    if "reactions" in f["diverged_on"]:
        parts.append("明示反応（FH " + "、".join(f"{p}:{'/'.join(REACT_J.get(r, r) for r in rs) or '—'}" for p, rs in f["reactions"]["FH"].items())
                     + "／RG " + "、".join(f"{p}:{'/'.join(REACT_J.get(r, r) for r in rs) or '—'}" for p, rs in f["reactions"]["RG"].items()) + "）")
    return f"{f['index']} 番目の案（FH {f['FH']}／RG {f['RG']}）で、" + "；".join(parts)


def md_walk(v, case, title):
    """教授用の追跡: 原発話 → 提案直前に把握していたこと → 配置の変化 → 当該案への反応（案ごと）。"""
    m = v["method"]
    L = [f"#### {title}\n", f"原記録: {lk(v['source']['support_record'], '公開記録（発話・案・生成入力）')}・{lk(v['source']['full_record'], '本人役の記録（評価側）')}・"
         f"{lk(v['source']['e_scores'], 'E の採点')}\n"]
    for p in v["proposals"]:
        L.append(f"**{p['proposal_id']}（ラウンド {p['round']}）**\n")
        win = [u for u in v["utterances"] if u["round"] == p["round"] - 1]
        L.append("1. 原発話（この案の直前に公開された発話）")
        for u in win:
            rc = f"［反応欄 {REACT_J.get(u['reaction_choice'], u['reaction_choice'])}→{u['reaction_to']}］" if u["reaction_choice"] else ""
            L.append(f"   - `{u['event_id']}`（{u['speaker']}）{rc}「{u['text']}」")
        L.append("2. 提案直前に把握していたこと")
        if m == "RG":
            recs = p.get("rg_records_before") or []
            L.append("   - RG の記録（生成過程の説明。公開希望の採点には使わない）: " + ("なし" if not recs else ""))
            for r in recs:
                L.append(f"     - `{r['id']}`（出所 `{r['origin_event_id']}`）{r['summary']}")
            for u in win:
                if u["i_outcome"] != "ok" or u["not_applied_meaning"] or u["clarification"]:
                    bits = [f"I の結果 {u['i_outcome']}"]
                    if u["not_applied_meaning"]:
                        bits.append(f"記録しなかった意味「{u['not_applied_meaning']}」")
                    if u["clarification"]:
                        bits.append(f"確認要求「{u['clarification']}」")
                    L.append(f"   - `{u['event_id']}`: " + "、".join(bits) + "（本人役には表示していない）")
        else:
            fi = p.get("fh_input") or {}
            L.append(f"   - FH が受け取った公開履歴: {', '.join('`' + x + '`' for x in fi.get('history_event_ids') or [])}。過去の公開案: "
                     + (", ".join(fi.get("past_proposal_ids") or []) or "なし") + "。発話は原文のまま（解釈器なし）。")
            L.append("   - どの発話をどう使ったかは出力から特定できない（**不明**）。下の配置の変化と、出力に書かれた理由だけを示す。")
            if p.get("reason_claimed"):
                L.append(f"   - FH が出力した辞退理由（生成側の主張で、検証した矛盾ではない）:「{p['reason_claimed']}」")
        L.append("3. 配置の変化" + ("（直前の有効案から）" if p["previous_valid_layout"] else "（公開初期配置から）"))
        if p["layout"]:
            L.append("   - " + _mv_cell(p))
        else:
            shown = next(iter((p.get("presented_to_p") or {}).values()), {}) or {}
            L.append(f"   - 配置なし（{STATUS_J.get(p['status'], p['status'])}）。本人役に表示した通知:「{shown.get('notice')}」")
        L.append("4. 当該案への反応")
        for pp in v["persons"]:
            us = [u for u in v["utterances"] if u["speaker"] == pp and u["round"] == p["round"]]
            for u in us:
                L.append(f"   - `{u['event_id']}`（{pp}）［{REACT_J.get(u['reaction_choice'], u['reaction_choice'])}→{u['reaction_to']}］「{u['text']}」")
        e = (p.get("e") or {}).get("per_person") or {}
        if p["layout"] and e:
            L.append("   - E（評価側だけ）: " + "、".join(
                f"{pp} 私的条件 {'満たす' if x['conditions']['verdict'] == 'satisfied' else '満たさない'}（" + ", ".join(f"{c['cond_id']}={c['value']}" for c in x["conditions"]["rows"])
                + f"）・理想差 {(x.get('ideal_diff') or {}).get('pos_diff_mean_m')} m/{(x.get('ideal_diff') or {}).get('yaw_diff_mean_deg')}°" for pp, x in e.items()))
        L.append("")
    nn = v.get("wish_no_subsequent") or []
    if nn:
        L.append(f"最後の案の後の公開希望（後続案なし）: " + "、".join(x["uid"] for x in nn) + "\n")
    return "\n".join(L)


def s5_public_judgement(views):
    """⑤: E の証明と、支援側が公開発話から判断できたことを分ける。ベンチ1–木1の数値の発言を案の直前ごとに並べる。"""
    import spatial_step2_pub27_wishes as W
    import spatial_step2_pub27_wishes_fh as WF
    units = {"RG": W.SHARED["s5_clear_conflict"] + W.RG_DIALOGUE["s5_clear_conflict"], "FH": W.SHARED["s5_clear_conflict"] + WF.FH_DIALOGUE["s5_clear_conflict"]}
    out = {}
    for m in METHODS:
        v = views[m]["s5_clear_conflict"]
        rows = []
        for p in v["proposals"]:
            known = [u for u in units[m] if _round_of(u["utt"]) < p["round"] and u["kind"] == "dist" and u["target"].get("ids") == ["bench#1"]
                     and u["args"].get("ref") == "T1" and u["persistence"] != "prohibition"]
            lo = [u for u in known if u["args"]["op"] == ">="]
            hi = [u for u in known if u["args"]["op"] == "<="]
            disjoint = bool(lo and hi and min(u["args"]["v"] for u in hi) < max(u["args"]["v"] for u in lo)
                            and {u["speaker"] for u in lo} != {u["speaker"] for u in hi})
            rows.append({"proposal_id": p["proposal_id"], "status": p["status"],
                         "public_numeric_statements_before": [{"uid": u["uid"], "speaker": u["speaker"], "op": u["args"]["op"], "v": u["args"]["v"],
                                                               "quote": u["quote"], "strength": u["strength"]} for u in known],
                         "first_stated": {"<=": min((u["uid"] for u in hi), default=None), ">=": min((u["uid"] for u in lo), default=None)},
                         "disjoint_from_public_numbers": disjoint, "reason_claimed": p.get("reason_claimed")})
        out[m] = rows
    return out


def md_representative(cases_by, views, v3, rg3_case, checks, s5j, reach_res):
    L = ["<a id=\"representative\"></a>", "# 代表例の詳説（教授用、2026-12-08）\n",
         "各案について「原発話 → 提案直前に把握していたこと → 配置の変化 → 当該案への反応」の順に示す。FH は受け取った入力と出力から観察できることだけを書き、"
         "生成の理由を特定できないところは「不明」とする。RG の記録は生成過程の説明で、公開希望の採点には使っていない。"
         "**実LLMには画像から抽出した本文を提示**（図の理想図は評価・相談用）。各1対話の開発予備で、方式の優劣・人への有効性は結論しない。\n",
         "目次: [②](#ex-s2)・[3人版](#ex-three)・[④と3人版の対](#ex-pair)・[⑤（別掲）](#ex-s5)・[①と③の時系列の照合](#ex-checks)\n"]
    # ②
    L.append("<a id=\"ex-s2\"></a>\n## ② `s2_shared_row`（代表例1）\n")
    L.append("![②](figures/s2_shared_row.png)\n")
    for m in METHODS:
        L.append(md_walk(views[m]["s2_shared_row"], cases_by["s2_shared_row"], f"② {METHOD_J[m]}"))
    # 3人版
    if v3 is not None:
        L.append("<a id=\"ex-three\"></a>\n## 3人版 `s3c_role_split_three`（代表例2、RG の既存結果・別掲。FH は実行していない）\n")
        L.append("![3人版](figures/s3c_role_split_three_rg.png)\n")
        y = checks.get("three_rg_facing_timeline") or {}
        L.append("生ログとの照合（自動）: " + ("一致" if y.get("holds") else "**不一致あり**") + "。"
                 f"A-in-1 は「{y.get('A_in_1_text')}」。P001 の前に記録された A の記録は "
                 + "、".join(f"`{i}` {s}" for i, s in y.get("A_records_before_P001") or [])
                 + "（木1に対する**位置の方角**で、ベンチの**正面の向き**は含まない）。木1に向ける希望は A-r1-1（P001 の後）で初めて `A:w005` として記録され、"
                 f"ベンチ1の向きは " + " → ".join(f"{k} {val}°" for k, val in (y.get("bench1_yaw_by_proposal") or {}).items())
                 + "。A-r2-1・A-r3-1・A-r4-1 は3回とも「現案からもう少し南へ回す」相対の回転を求めたが、I の結果は "
                 + "・".join(f"{k}={x['i_outcome']}" for k, x in (y.get("later_A_utterances") or {}).items())
                 + "で、相対の回転は「記録しなかった意味」に残った（本人役には表示していない）。P002 以降の向きは同じで、P003・P004 も P002 と同じ値。"
                 "A-r4-1 の後は4案の上限で次の案はない。\n")
        L.append(md_walk(v3, rg3_case, "3人版 RG（v2.6 の保存結果）"))
    # ④と3人版
    L.append("<a id=\"ex-pair\"></a>\n## ④ と 3人版の対：「好みとの差が残っても双方が受容」と「全員の私的条件は充足しても未合意」\n")
    L.append("![④](figures/s4_same_bench_overlap.png)\n")
    pair = []
    for m in METHODS:
        v = views[m]["s4_same_bench_overlap"]
        last = next(p for p in v["proposals"] if p["proposal_id"] == v["summary"]["end_proposal_id"]) if v["summary"]["end"] == "agreed" else None
        if last:
            e = last["e"]["per_person"]
            pair.append(f"- ④ {m}: {last['proposal_id']} を A・B とも受容。E の私的条件は両人とも充足。理想図との差は "
                        + "、".join(f"{pp} 位置 {(x.get('ideal_diff') or {}).get('pos_diff_mean_m')} m・向き {(x.get('ideal_diff') or {}).get('yaw_diff_mean_deg')}°" for pp, x in e.items())
                        + "（好みとの差は残ったまま受容）。")
    if v3 is not None:
        sat = {p["proposal_id"]: _e_all(p) for p in v3["proposals"]}
        satj = "、".join(f"{k} {'全員充足' if x == 'satisfied' else x}" for k, x in sat.items())
        pair.append(f"- 3人版 RG: E は全案で3人全員の私的条件の充足を確認（{satj}）。A はどの案も受容せず、最大4案で未合意。"
                    "私的条件の充足は受容の必要条件だが十分条件ではない（本人役の判断）。")
    L += pair
    L.append("\n対にして示すこと: E の私的条件の充足と本人の明示受容は別の列で数える。④は差が残っても受容、3人版は条件を満たしても受容しない。"
             "どちらも各1対話の観察で、受容の傾向は結論しない。\n")
    for m in METHODS:
        L.append(md_walk(views[m]["s4_same_bench_overlap"], cases_by["s4_same_bench_overlap"], f"④ {METHOD_J[m]}"))
    # ⑤
    L.append("<a id=\"ex-s5\"></a>\n## ⑤ `s5_clear_conflict`（別掲: 両立不能の例。到達の分母に入れない）\n")
    L.append("![⑤](figures/s5_clear_conflict.png)\n")
    comp = M26.compatibility(cases_by["s5_clear_conflict"])
    L.append(f"- **E の証明（評価側だけ、私的条件から）**: {comp['incompatibility']['proof']}")
    L.append("- **支援側が公開発話から判断できたこと**（ベンチ1–木1 の数値を含む公開発話。案の直前までのもの）:")
    for m in METHODS:
        for r in s5j[m]:
            st = "、".join(f"`{x['uid']}` {x['speaker']} {x['op']}{x['v']:g}m「{x['quote']}」" for x in r["public_numeric_statements_before"]) or "なし"
            L.append(f"  - {m} {r['proposal_id']}（{STATUS_J.get(r['status'], r['status'])}）: {st} → 公開の数値だけで区間が重ならない: {'はい' if r['disjoint_from_public_numbers'] else 'いいえ'}")
    L.append("  - 公開発話から言えるのは、同じ名指しのベンチ1について一方が「2m以内」、他方が「5m以上」を述べたことまで。それが受け入れの必要条件か（譲れるか）は、"
             "発話の強さからは判定できない（FH の B-r3-1「譲れない」を除く）。FH の P003 の辞退は、A がまだ数値を述べていない時点（A は「すぐ北」だけ）での生成側の主張で、"
             "公開の数値からの証明ではない。P004 の時点では A-r3-1「2m以内」と B-r3-1「5m以上…譲れない」が公開されていた。")
    T1 = M26.T12[0]
    dd = {m: {p["proposal_id"]: {i: round(_dist(_obj(p["layout"], i), T1), 2) for i in ("bench#1", "bench#2")} for p in views[m]["s5_clear_conflict"]["proposals"] if p["layout"]}
          for m in METHODS}
    L.append("- 木1からの距離（中心間）: " + "；".join(f"{m} " + "、".join(f"{k} #1 {x['bench#1']} m・#2 {x['bench#2']} m" for k, x in dd[m].items()) for m in METHODS)
             + "。RG は4案とも配置を出し、ベンチ1を両人の条件の間（2 m 超・5 m 未満）に置いた。FH は P001・P002 でベンチ2を木1のすぐ北に置き、"
             "ベンチ1を西へ動かした（B の条件は満たし、A の条件は満たさない）。P003・P004 は配置を出さず、理由と質問を本人に示した。\n")
    for m in METHODS:
        L.append(md_walk(views[m]["s5_clear_conflict"], cases_by["s5_clear_conflict"], f"⑤ {METHOD_J[m]}"))
    # ①③の照合
    L.append("<a id=\"ex-checks\"></a>\n## ①と③の時系列の照合（生ログから自動）\n")
    c1 = checks["s1_bench1_bench2_kept"]
    L.append("- ① ベンチ1・2は位置・向きとも据え置き（初期配置からの差が 0.10 m・2° 以内）: "
             + "、".join(f"{m} {'成立' if c1['holds'][m] else '不成立'}（" + "；".join(
                 f"{x['proposal_id']} #1 {x['bench#1']['dist_m']}m/{x['bench#1']['dyaw_deg']}°・#2 {x['bench#2']['dist_m']}m/{x['bench#2']['dyaw_deg']}°" for x in c1["by_method"][m]) + "）"
                         for m in METHODS))
    x = checks["s3_rg_distance_timeline"]
    L.append(f"- ③ RG: A-in-1 の I の結果は {x['A_in_1_outcome']}、記録しなかった意味「{x['A_in_1_not_applied_meaning']}」。この内容は本人役に通知されていない"
             f"（P の入力に含まれるか: {x['not_applied_meaning_shown_to_p']}）。本人役は後の発話で言い直せた。A-r2-1 の「2.2メートルほど」が "
             f"{x['A_r2_1_records_created']} として記録され、P003 のベンチ1–木1 は {x['P003_bench1_to_T1_m']} m（P002 は {x['P002_bench1_to_T1_m']} m）。照合: {'成立' if x['holds'] else '不成立'}")
    L.append("- ③ FH: 初案 P001 を両人が受容して終了したので、距離の言い直しは生じていない（FH は A-in-1 の「2メートルちょっと」を原文で受け取った）。")
    return "\n".join(L) + "\n"


# ====================================================================== 費用
def cost_table(run_id):
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    cfg = load_config()
    led = Ledger(ledger_path(cfg), cfg["api"])
    recs = led.records()
    rows = [r for r in recs if r.get("run_id") == run_id]
    by_role = {}
    for r in rows:
        x = by_role.setdefault(r.get("role"), {"attempts": 0, "prompt_tokens": 0, "completion_tokens": 0, "reasoning_tokens": 0, "cached_tokens": 0, "cost_usd": 0.0})
        x["attempts"] += 1
        for k in ("prompt_tokens", "completion_tokens", "reasoning_tokens", "cached_tokens"):
            x[k] += r.get(k) or 0
        x["cost_usd"] = round(x["cost_usd"] + (r.get("cost_usd") or 0), 6)
    by_case = {}
    for r in rows:
        k = str(r.get("case_id"))
        x = by_case.setdefault(k, {"attempts": 0, "cost_usd": 0.0})
        x["attempts"] += 1
        x["cost_usd"] = round(x["cost_usd"] + (r.get("cost_usd") or 0), 6)
    est = _load(M27.PROTO / "fh_estimate.json")
    appr = next(iter(sorted(M27.PROTO.glob(f"approval_fh_{run_id}.json"))), None)
    rg_agg = _load(M26.OUT / "pilot_report" / "aggregate.json")
    return {"run_id": run_id, "rows": len(rows), "cost_usd": round(sum(r.get("cost_usd") or 0 for r in rows), 6),
            "finish_length": sum(1 for r in rows if r.get("finish_reason") == "length"), "billing_unknown": sum(1 for r in rows if r.get("billing_unknown")),
            "by_role": by_role, "by_case": by_case, "ledger_total_now": round(led.totals()["cost_usd"], 6), "ledger_rows_now": len(recs),
            "approval": _load(appr) if appr else None, "estimate": {k: est.get(k) for k in ("expected_usd_if_11_rounds", "worst_case_usd", "planned_worst_usd",
                                                                                            "rg_shared_initial_cost_usd_already_paid") if k in est},
            "estimate_full": est, "rg_v26_cost": ((rg_agg.get("frames") or {}).get("base") or {}).get("ledger_for_run"),
            "cost_note": "cost_usd = prompt x $2 + completion x $10 per 1M tokens (no cache discount; conservative)"}


# ====================================================================== 実行
def cmd_report(a):
    allc = M26.all_cases()
    cases = [allc[c] for c in M27.PLAN]
    views = {m: {} for m in METHODS}
    for case in cases:
        cid = case["case_id"]
        for m in METHODS:
            v = method_view(m, cid, case, a.run_id)
            attach_wish(v, wish_of(m, cid))
            views[m][cid] = v
    rg3_case = allc.get(RG3_CID)
    v3 = method_view("RG", RG3_CID, rg3_case, None) if rg3_case and ddir_of("RG", RG3_CID, None).exists() else None
    reach_res = reach(views)
    divs = {c["case_id"]: first_divergence(views["FH"][c["case_id"]], views["RG"][c["case_id"]]) for c in cases}
    checks = timeline_checks(views, v3)
    s5j = s5_public_judgement(views)
    REPORT.mkdir(parents=True, exist_ok=True)
    for case in cases:
        fig_transition(case, {m: views[m][case["case_id"]] for m in METHODS}, REPORT / "figures" / f"{case['case_id']}.png",
                       reach_rows={m: reach_res[m]["rows"] for m in METHODS})
    if v3 is not None:
        fig_transition(rg3_case, {"RG": v3}, REPORT / "figures" / f"{RG3_CID}_rg.png", title_prefix="3人版（RG のみ、v2.6 の保存結果）")
    fig_overview(cases, views, reach_res, REPORT / "figures" / "overview_fh_rg.png")
    costs = cost_table(a.run_id)
    scenes = {m: [scene_row(views[m][c["case_id"]]) for c in cases] for m in METHODS}
    agg = {"saved_at": now_iso(), "fh_run": a.run_id, "rg_run": M27.RG_RUN_ID, "rg3_run": RG3_RUN_ID if v3 else None,
           "scenes_all5": scenes, "reach": reach_res, "first_divergence": divs, "timeline_checks": checks, "s5_public_judgement": s5j,
           "costs": costs, "thresholds": {"same_as_previous_display": [SAME_POS_M, SAME_YAW_DEG], "diverged": [DIFF_POS_M, DIFF_YAW_DEG]},
           "note": "dev comparison, one non-simultaneous dialogue per scene and method; not stage B; no superiority or effectiveness claim"}
    jdump(agg, REPORT / "aggregate.json")
    for m in METHODS:
        for c in cases:
            jdump(views[m][c["case_id"]], REPORT / "trace" / f"{m}_{c['case_id']}.json")
    if v3 is not None:
        jdump(v3, REPORT / "trace" / f"RG_{RG3_CID}.json")
    cases_by = {c["case_id"]: c for c in cases}
    (REPORT / "conditions.md").write_text(md_conditions(cases, views, rg3_case if v3 else None, v3), encoding="utf-8")
    (REPORT / "transitions.md").write_text(md_transitions(cases, views, reach_res, divs), encoding="utf-8")
    (REPORT / "representative.md").write_text(md_representative(cases_by, views, v3, rg3_case, checks, s5j, reach_res), encoding="utf-8")
    print(json.dumps({"reach": {m: (r["reached"], r["denominator"], r["breakdown"]) for m, r in reach_res.items()},
                      "first_divergence": {c: (d["first"] or {}).get("index") and (d["first"]["index"], d["first"]["diverged_on"]) for c, d in divs.items()},
                      "checks_hold": {k: (v.get("holds") if isinstance(v, dict) else None) for k, v in checks.items()},
                      "cost": {"usd": costs["cost_usd"], "rows": costs["rows"], "ledger_now": costs["ledger_total_now"]}}, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    cmd_report(ap.parse_args())


if __name__ == "__main__":
    main()
