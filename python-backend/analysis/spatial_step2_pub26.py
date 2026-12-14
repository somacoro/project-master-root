"""ステップ2 v2.6-dev（2026-12-08）: 配置品質の無料点検と、教授相談用の RG 予備対話（2人×5場面、任意の3人×1場面）。

開発専用。段階Bの新規確認例・比較成績には入れない。方式間の優劣・人数の効果・人への有効性は結論しない。
段階Aの凍結版（consensus_pub・設計 v3）・v2.5 までの開発版・保存結果は変更しない。新しいコードは consensus_b/pilot_b.py とこのランナー。

使い方（実 API の分岐以外は PLAZA_API_DISABLED=1 で実行する。実 API は承認記録・実行許可・版の固定ハッシュが揃わないと始まらない）:
  python analysis/spatial_step2_pub26.py quality      # 1. 配置品質の無料点検（v2.5 の台数固定 RG 例・段階A d3 RG。研究 API 無効）
  python analysis/spatial_step2_pub26.py plan         # 2. 場面・規則・予定表の固定（protocol/）
  python analysis/spatial_step2_pub26.py checks       # 2〜4. 実送信前の無料確認（P・I の本文、条件の対応、終了規則、3人版）
  python analysis/spatial_step2_pub26.py freeze       # 5. 版の固定（ハッシュ）と送信本文からの再見積り
  python analysis/spatial_step2_pub26.py real --frame base|three --approval PATH --run-id ID [--resume]
  python analysis/spatial_step2_pub26.py report --run-id ID [--run-id3 ID3]   # 6. 集計・図・報告
出力先: doc/research/spatial_consensus/step2_v2/v2_6/
"""
import argparse
import copy
import hashlib
import json
import math
import os
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACK = HERE.parent
ROOT = BACK.parent
sys.path.insert(0, str(BACK))
sys.path.insert(0, str(HERE))

import spatial_step2_pub as R  # noqa: E402  v2.0（変更しない）
import spatial_step2_pub21 as R21  # noqa: E402  v2.1（変更しない）
import spatial_step2_pub22 as M22  # noqa: E402  v2.2（変更しない）
import spatial_step2_pub23 as M23  # noqa: E402  v2.3（段階Aのランナー。変更しない。台帳の送信口・照合を再利用）
import spatial_step2_pub25 as P25  # noqa: E402  v2.5（変更しない。台数固定の RG 例の再現に使う）
from plaza_backend import consensus_b as CB  # noqa: E402
from plaza_backend import consensus_pub as CP  # noqa: E402
from plaza_backend.consensus_b import pilot_b as PB  # noqa: E402
from plaza_backend.consensus_b import prompts_i as PI  # noqa: E402
from plaza_backend.consensus_b import stageb_rules as SB  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_pub import prompts as PR  # noqa: E402
from plaza_backend.consensus_pub.boundary import canon, digest, publicize_p_output, system_event  # noqa: E402
from plaza_backend.consensus_pub.generator_pub import numeric_generate  # noqa: E402
from plaza_backend.consensus_pub.roles import (LLMInterpreter, LLMPersona, LLMRoleAdapter, check_role_input,  # noqa: E402
                                               validate_i_llm_output, validate_p_llm_output)
from plaza_backend.spatial import extract as EX  # noqa: E402
from plaza_backend.spatial import geom  # noqa: E402
from plaza_backend.spatial import relations as RL  # noqa: E402
from plaza_backend.spatial import render as RD  # noqa: E402

OUT = R.OUT / "v2_6"
D3_RG = R.OUT / "v2_3" / "stagea_real" / "s2v23-A-20261207a" / "A2" / "d3_partial_RG"
MODEL_CFG = dict(M23.MODEL_CFG)
ACT_CAP = 3
MAX_ROUNDS = 4
REAL_PHASE = "step2_v26_rg_pilot"
jdump, sha = R.jdump, R.sha


def _load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def now_iso():
    return IO.now_iso()


def sha_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def rel(p):
    try:
        return str(Path(p).relative_to(ROOT))
    except ValueError:
        return str(p)


def frozen_state():
    import spatial_step2_pub24 as M24
    return M24.frozen_state()


# ====================================================================== 1. 配置品質の無料点検
def _initial(snap_or_sp):
    sp = snap_or_sp.get("scene_public", snap_or_sp)
    return sp["initial_layout"]


def _pre_utterances(snap, pid):
    """案 pid の発行より前の公開発話（直前の案の発行の後から）。"""
    out, seen_prev = [], True
    prev_pids = [p["proposal_id"] for p in snap["proposals"]]
    k = prev_pids.index(pid)
    prev = prev_pids[k - 1] if k > 0 else None
    started = prev is None
    for e in snap["events"]:
        ev = e.get("event") or {}
        if ev.get("kind") == "propose":
            r = next((x.get("proposal_id") for x in e.get("results", []) if x.get("proposal_id")), None)
            if r == pid:
                break
            if r == prev:
                started = True
                continue
        if started and ev.get("kind") == "utterance" and e.get("published"):
            it = e.get("interpretation") or {}
            out.append({"event_id": ev["event_id"], "speaker": ev.get("speaker"), "text": ev.get("text"), "selected": ev.get("selected"),
                        "reaction_choice": ev.get("reaction_choice"), "reaction_to": ev.get("reaction_to"),
                        "i_outcome": it.get("outcome"), "i_applied_ops": it.get("applied_ops"), "i_clarification": it.get("clarification")})
    return out


def _post_reactions(snap, pid):
    out = []
    for r in snap["store"]["reactions"]:
        if r.get("proposal_id") == pid:
            out.append({"person": r["person_id"], "response": r["response"], "source": ("system" if r.get("recorded_by") == "system" else
                        "explicit" if r.get("parse_rule") == "explicit_choice" else "i_interpreted"), "event_id": r.get("event_id"),
                        "text": r.get("text")})
    return out


def _records_at(g_input):
    sv = g_input["state_view"]
    rows = []
    for cat, key in (("wishes", "wish_id"), ("hard_limits", "limit_id"), ("accept_conds", "cond_id"), ("op_targets", "target_id")):
        for r in sv.get(cat, []):
            rows.append({"category": cat, "id": r[key], "owner": r["owner"], "components": r["components"],
                         "origin_event_id": (r.get("origin") or {}).get("event_id"), "origin_text": (r.get("origin") or {}).get("text")})
    return rows


def trace_session(snap, label):
    """各案について、提案前の公開発話・当時の人物別記録・生成器に渡った希望・全可動物体の位置・向きと移動・提案後の反応。"""
    init = _initial(snap)
    g_by_pid = {io["input"]["proposal_id"]: io for io in snap["role_io"] if io["role"] == "G"}
    rows, prev_layout = [], None
    for p in snap["proposals"]:
        pid = p["proposal_id"]
        g = g_by_pid[pid]["input"]
        lay = p.get("layout")
        objs = []
        for o in lay or []:
            mi = PB.moved([o], init)[o["id"]]
            mp = PB.moved([o], prev_layout)[o["id"]] if prev_layout else None
            objs.append({"id": o["id"], "x": o["x"], "z": o["z"], "yaw_deg": o["yaw_deg"], "from_initial": mi, "from_previous_valid": mp})
        rows.append({"example": label, "proposal_id": pid, "round": p["round"], "based_on": p.get("based_on"), "status": p["status"],
                     "move_term_reference_frozen": p.get("based_on") or "none (round 1: move term not applied)",
                     "base_layout_given": g["base_layout"], "pre_proposal_utterances": _pre_utterances(snap, pid),
                     "records_given_to_generator": _records_at(g), "objects": objs,
                     "public_record_table_original_bands": PB.public_record_table(g, lay) if lay else None,
                     "post_proposal_reactions": _post_reactions(snap, pid)})
        if lay:
            prev_layout = lay
    return rows


def _row_eval(g, lay):
    t = PB.public_record_table(g, lay)
    return {"geometry_violations": t["geometry_violations"],
            "records": [{"id": r["id"], "owner": r["owner"], "category": r["category"], "satisfied": r["satisfied"],
                         "values": [{q: v["value"] for q, v in c.items()} for c in r["values"]]} for r in t["items"]],
            "all_public_records_satisfied": all(r["satisfied"] for r in t["items"]) and t["geometry_violations"] == 0}


def alternatives_for(g, frozen_layout, focus, label):
    """focus の物体について: 凍結版の出力・位置だけ据え置き・位置と向きを据え置き（その場で）・据え置いて再探索・開発版（移動の基準）・
    開発版（移動の基準＋戻し）。評価は公開由来の記録だけ（元の帯）。私的情報は使わない。"""
    base = {o["id"]: o for o in g["base_layout"]}
    out = []

    def add(name, lay, note, extra=None):
        r = {"example": label, "alternative": name, "note": note, "layout": lay,
             "moves_from_base": PB.moved(lay, g["base_layout"]) if lay else None}
        r.update(_row_eval(g, lay) if lay else {"all_public_records_satisfied": None})
        r.update(extra or {})
        out.append(r)
    add("frozen_output", frozen_layout, "保存された案（凍結版 compromise-v2.1）")
    lay = copy.deepcopy(frozen_layout)
    o = next(x for x in lay if x["id"] == focus)
    o["x"], o["z"] = base[focus]["x"], base[focus]["z"]
    add("keep_position_in_place", lay, f"{focus} の位置だけ基準配置へ戻す（向きは凍結版の出力のまま。他の物体は凍結版の出力のまま）")
    lay = copy.deepcopy(frozen_layout)
    o = next(x for x in lay if x["id"] == focus)
    o["x"], o["z"], o["yaw_deg"] = base[focus]["x"], base[focus]["z"], base[focus]["yaw_deg"]
    add("keep_position_and_yaw_in_place", lay, f"{focus} の位置と向きを基準配置へ戻す（他の物体は凍結版の出力のまま）")
    lay, info = PB.solve_with_pinned(g, [focus], move_ref_initial=False)
    add("keep_position_and_yaw_resolved", lay, f"{focus} を基準配置に固定し、残りを凍結版と同じ探索で解き直す", {"search": info})
    r1 = PB.numeric_generate_pilot(g, move_ref_initial=True, snapback=False, guard=False)
    add("dev_fix_move_reference", r1.get("layout"), "開発版 (a): 初案も公開初期配置に対して既存の移動の項を掛ける（再提案は従来どおり）",
        {"status": r1["status"]})
    r2 = PB.numeric_generate_pilot(g, move_ref_initial=True, snapback=True, guard=False)
    add("dev_fix_move_reference_and_snapback", r2.get("layout"), "開発版 (a)+(b): さらに、公開記録が悪化しない物体を基準配置へ戻す",
        {"status": r2["status"], "snapback": (r2.get("search_state") or {}).get("snapback")})
    r3 = PB.numeric_generate_pilot(g, move_ref_initial=True, snapback=True, guard=True)
    add("pilot_generator_a_c_b", r3.get("layout"), "予備対話で使う版 (a)+(c)+(b): 移動の項が、移動の項なしで満たせる公開記録を損なうなら移動の項なしの最良案を採り、その後に戻す",
        {"status": r3["status"], "snapback": (r3.get("search_state") or {}).get("snapback"),
         "move_guard": {k: v for k, v in ((r3.get("search_state") or {}).get("move_guard") or {}).items() if k != "with_move_best_layout"}})
    return out


def slot_variant(g, wish_id):
    """参考（仮定）: 名指しの希望を「どれか1台」と読んだ場合。実際の発話は名指しなので、成績には使わない。"""
    g2 = copy.deepcopy(g)
    for w in g2["state_view"]["wishes"]:
        if w["wish_id"] == wish_id:
            for c in w["components"]:
                if c["rel"].get("subject", {}).get("kind") == "object":
                    c["rel"]["subject"] = {"kind": "slot", "id": f"{w['owner']}:s1", "type": "bench"}
    r = PB.numeric_generate_pilot(g2, move_ref_initial=True, snapback=True)
    return {"assumption": f"{wish_id} の対象を『どれか1台のベンチ』と読んだ場合（仮定。実際の発話は名指し）", "status": r["status"],
            "layout": r.get("layout"), "moves_from_base": PB.moved(r.get("layout"), g["base_layout"]) if r.get("layout") else None,
            "binding": {p: t.get("bindings") for p, t in (r.get("per_person") or {}).items()}}


D3_TOPICS = [
    {"topic": "3台とも北向き（向き）", "spoken": ["A-in-1", "B-in-2"], "reading": "A-in-1「3台とも北向きにそろえたい」、B-in-2「3台とも北向きにするのは賛成」",
     "measure": {"kind": "yaw_band_all", "objects": ["bench#1", "bench#2", "bench#3"], "center": 0.0, "halfwidth": 22.5,
                 "note": "作業者の読み取り（北向き＝北±22.5°。I の word_sector と同じ幅）"}},
    {"topic": "ベンチ1を木1の北側（距離）", "spoken": ["A-in-1", "B-in-1"], "reading": "A-in-1「ベンチ1は木1のすぐ北側」、B-in-1「木1から2.9m以上」「真北でも3mくらいなら大丈夫」",
     "measure": None},
    {"topic": "ベンチ2・3をベンチ1の東に並べる（並び）", "spoken": ["A-in-1"], "reading": "A-in-1「そこから東にベンチ2とベンチ3を並べて」", "measure": None},
    {"topic": "ベンチ2を中央・ベンチ3を南西に分ける（配置）", "spoken": ["B-in-2"], "reading": "B-in-2「ベンチ2は広場の中央あたり、ベンチ3は南西寄り」", "measure": None},
]


def _yaw_band_all(layout, m):
    if not layout:
        return None
    d = {o["id"]: o for o in layout}
    vals = {i: round(abs(float(geom.wrap180(d[i]["yaw_deg"] - m["center"]))), 2) for i in m["objects"]}
    return {"satisfied": all(v <= m["halfwidth"] + 1e-9 for v in vals.values()), "offset_from_north_deg": vals}


def d3_topic_table(snap):
    """「発話済みだが未記録」「提案後に初めて記録」「提案前に記録済みだが配置に未反映」を、話題・案ごとに区別する。"""
    props = snap["proposals"]
    order = [e["event"]["event_id"] for e in snap["events"] if (e.get("event") or {}).get("event_id")]
    pos = {eid: k for k, eid in enumerate(order)}
    prop_pos = {}
    for e in snap["events"]:
        ev = e.get("event") or {}
        if ev.get("kind") == "propose":
            pid = next((r.get("proposal_id") for r in e.get("results", []) if r.get("proposal_id")), None)
            prop_pos[pid] = pos[ev["event_id"]]
    recs = list(snap["store"]["wishes"].values()) + list(snap["store"]["accept_conds"].values()) + list(snap["store"]["hard_limits"].values())

    def recs_for(topic):
        out = []
        for r in recs:
            types = {c["rel"]["type"] for c in r["components"]}
            subs = {(c["rel"].get("subject") or {}).get("id") for c in r["components"]}
            if topic.startswith("3台とも北向き") and "orientation" in types:
                out.append(r)
            elif topic.startswith("ベンチ1を木1") and ("distance" in types or "direction" in types) and "bench#1" in subs:
                out.append(r)
            elif topic.startswith("ベンチ2・3を") and "aligned" in types:
                out.append(r)
            elif topic.startswith("ベンチ2を中央") and ({"bench#2", "bench#3"} & subs):
                out.append(r)
        return out
    rows = []
    for t in D3_TOPICS:
        rs = recs_for(t["topic"])
        rec_info = [{"id": r.get("wish_id") or r.get("cond_id") or r.get("limit_id"), "owner": r["owner"], "origin_event_id": r["origin"]["event_id"],
                     "types": sorted({c["rel"]["type"] for c in r["components"]}),
                     "objects": sorted({(c["rel"].get("subject") or {}).get("id") for c in r["components"]} - {None}),
                     "orientation_objects": sorted({x for c in r["components"] if c["rel"]["type"] in ("orientation", "same_orientation")
                                                    for x in ([(c["rel"].get("subject") or {}).get("id")] +
                                                              [m.get("id") for m in c["rel"].get("members") or []]) if x})} for r in rs]
        need = set((t["measure"] or {}).get("objects") or [])
        per = []
        for p in props:
            pid = p["proposal_id"]
            spoken_before = [u for u in t["spoken"] if pos[u] < prop_pos[pid]]
            recorded_before = [ri for ri in rec_info if pos[ri["origin_event_id"]] < prop_pos[pid]]
            recorded_after = [ri for ri in rec_info if pos[ri["origin_event_id"]] > prop_pos[pid]]
            refl = _yaw_band_all(p.get("layout"), t["measure"]) if t["measure"] and t["measure"]["kind"] == "yaw_band_all" else None
            cover = set().union(*[set(r["orientation_objects"]) for r in recorded_before]) if recorded_before else set()
            if need and recorded_before and not need <= cover:
                cat = "spoken_partially_recorded" if spoken_before else "partially_recorded"
            elif spoken_before and not recorded_before:
                cat = "spoken_not_recorded"
            elif recorded_before and refl is not None and not refl["satisfied"]:
                cat = "recorded_before_not_reflected"
            elif recorded_before:
                cat = "recorded_before" + ("_reflected" if refl and refl["satisfied"] else "")
            else:
                cat = "not_spoken_yet"
            per.append({"proposal_id": pid, "category": cat, "spoken_before": spoken_before, "recorded_before": [r["id"] for r in recorded_before],
                        "first_recorded_after_this_proposal": [r["id"] for r in recorded_after if all(pos[r["origin_event_id"]] < prop_pos.get(q["proposal_id"], 1e9)
                                                                                                   or q["proposal_id"] == pid for q in props
                                                                                                   if prop_pos.get(q["proposal_id"], 0) > prop_pos[pid])],
                        "covered_objects_before": sorted(cover) if need else None, "layout_check": refl})
        rows.append({"topic": t["topic"], "spoken_utterances": t["spoken"], "worker_reading": t["reading"], "records": rec_info,
                     "measure_note": (t["measure"] or {}).get("note"), "by_proposal": per})
    # 記録の全体（話題に関係なく）: 記録 ID・出所の発話・その発話の後に最初に出た案
    first_after = []
    for r in rec_info_all(recs):
        nxt = next((p["proposal_id"] for p in props if prop_pos[p["proposal_id"]] > pos[r["origin_event_id"]]), None)
        first_after.append(dict(r, first_proposal_after_record=nxt))
    clar = [{"event_id": c["event_id"], "owner": c["owner"], "question": c.get("question"),
             "shown_to_P": False, "correction_opportunity": "none (I clarifications are not shown to P in this setting)"}
            for c in snap["store"].get("clarifications", [])]
    unsup = [{"event_id": u["event_id"], "owner": u["owner"], "meaning": u.get("meaning")} for u in snap["store"].get("unsupported", [])]
    return {"topics": rows, "all_records": first_after, "clarifications_not_shown": clar, "unsupported_meanings": unsup,
            "rule": "categories: spoken_not_recorded (spoken before the proposal, no matching record at proposal time) / first recorded after "
                    "the proposal (listed per proposal) / recorded_before_not_reflected (recorded before, layout does not meet it). "
                    "Topic reading and the yaw measure are the worker's reading, not a human check"}


def rec_info_all(recs):
    return [{"id": r.get("wish_id") or r.get("cond_id") or r.get("limit_id"), "owner": r["owner"], "origin_event_id": r["origin"]["event_id"],
             "origin_text": r["origin"].get("text"), "types": sorted({c["rel"]["type"] for c in r["components"]})} for r in recs]


def dev_regression(snaps):
    """開発版の生成器を保存済みの全 G 入力に適用し、凍結版の出力と比べる（公開記録の充足・移動・回転）。"""
    rows = []
    for label, snap in snaps.items():
        for io in snap["role_io"]:
            if io["role"] != "G":
                continue
            g = io["input"]
            fro = numeric_generate(g)
            dev = PB.numeric_generate_pilot(g, True, True, guard=True)
            dev_ng = PB.numeric_generate_pilot(g, True, True, guard=False)
            row = {"example": label, "proposal_id": g["proposal_id"], "based_on": g["based_on"], "frozen_status": fro["status"], "dev_status": dev["status"],
                   "move_guard_chosen": ((dev.get("search_state") or {}).get("move_guard") or {}).get("chosen"),
                   "records_lost_by_move_term": ((dev.get("search_state") or {}).get("move_guard") or {}).get("records_lost_by_move_term")}
            for k, r in (("frozen", fro), ("dev", dev), ("dev_without_guard", dev_ng)):
                lay = r.get("layout")
                if lay:
                    ev = _row_eval(g, lay)
                    mv = PB.moved(lay, g["base_layout"])
                    row[k] = {"public_records_satisfied": sum(1 for x in ev["records"] if x["satisfied"]), "public_records": len(ev["records"]),
                              "geometry_violations": ev["geometry_violations"], "sum_move_m": round(sum(v["dist_m"] for v in mv.values()), 3),
                              "sum_rot_deg": round(sum(v["dyaw_deg"] for v in mv.values()), 2), "moves": mv}
            row["no_record_lost"] = (row.get("dev") or {}).get("public_records_satisfied", 0) >= (row.get("frozen") or {}).get("public_records_satisfied", 0)
            rows.append(row)
    return rows


def cmd_quality(_a=None):
    assert os.environ.get("PLAZA_API_DISABLED") == "1", "run with PLAZA_API_DISABLED=1"
    q = OUT / "quality"
    q.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    # v2.5 の台数固定 RG 例（偽の応答で決定的に再現。保存済みの案と一致することを確かめる）
    run = P25.run_image_dialogue(P25.dev_case(), "RG", q / "_v25_rerun_images")
    s25 = run["sess"].snapshot()
    saved = _load(P25.OUT / "images" / "RG" / "support" / "session_public.json")
    same = [p["layout"] for p in s25["proposals"]] == [p["layout"] for p in saved["proposals"]]
    jdump(s25, q / "v25_rg_fixed_count_support_snapshot.json")
    d3 = _load(D3_RG / "support" / "support_record.json")
    tr = {"v25_rg_fixed_count": trace_session(s25, "v25_rg_fixed_count"), "stageA_d3_RG": trace_session(d3, "stageA_d3_RG")}
    jdump(tr, q / "trace_by_proposal.json")
    g25 = {io["input"]["proposal_id"]: io["input"] for io in s25["role_io"] if io["role"] == "G"}
    gd3 = {io["input"]["proposal_id"]: io["input"] for io in d3["role_io"] if io["role"] == "G"}
    p25 = {p["proposal_id"]: p for p in s25["proposals"]}
    pd3 = {p["proposal_id"]: p for p in d3["proposals"]}
    alts = {"v25_P001_bench2": alternatives_for(g25["P001"], p25["P001"]["layout"], "bench#2", "v25 P001（ベンチ2）"),
            "v25_P002_bench3_harm": alternatives_for(g25["P002"], p25["P002"]["layout"], "bench#3", "v25 P002（ベンチ3を P001 に据え置くと B:w002 を損なう）"),
            "d3_P001_bench1": alternatives_for(gd3["P001"], pd3["P001"]["layout"], "bench#1", "d3 P001（ベンチ1）"),
            "d3_P002_bench1_harm": alternatives_for(gd3["P002"], pd3["P002"]["layout"], "bench#1", "d3 P002（ベンチ1を P001 に据え置くと A:w001 を損なう）")}
    alts["v25_P001_bench2_slot_reading_reference"] = [slot_variant(g25["P001"], "A:w001")]
    jdump(alts, q / "alternatives.json")
    topics = d3_topic_table(d3)
    jdump(topics, q / "d3_topic_record_timing.json")
    reg = dev_regression({"v25_rg_fixed_count": s25, "stageA_d3_RG": d3,
                          "stageA_d4_RG": _load(D3_RG.parent / "d4_hard_withdraw_RG" / "support" / "support_record.json")})
    jdump(reg, q / "dev_generator_regression.json")
    cause = {"bench2_v25_P001": {
        "frozen_round1_move_term": "not applied (with_move=False when based_on is None)",
        "tie": "all geometry/hard-ok candidates reached the same rounded total (soft-term floor 0.05*log(2)=0.034657 with both persons' D=0); "
               "the tie rule then falls to the start index, so the lowest-numbered random start was chosen with arbitrary position/yaw",
        "start0": "start 0 (= base layout) stayed with bench#1 exactly at the plaza centre (zero finite-difference gradient of the distance at 0) "
                  "and did not satisfy B:w001",
        "solve_margin": "A:w001 hi=2.5 is shrunk to 2.45 only while solving; bench#2 at 2.500 m satisfies the original closed band",
        "fix": "dev (a) apply the existing move term in round 1 against the public initial layout (same weights); (c) if the with-move best loses a "
               "public record that the no-move best satisfies, take the no-move best; (b) restore an object to the base layout (fully, else as far as possible toward it) if no public record "
               "loses satisfaction or gains excess and no geometry violation appears"}}
    jdump(cause, q / "cause_bench2.json")
    summ = {"saved_at": now_iso(), "api_calls": 0, "v25_rerun_matches_saved_proposals": same, "elapsed_sec": round(time.time() - t0, 1),
            "frozen_state": frozen_state(), "versions": {"pilot": PB.PILOT_VERSION, "gen_pilot": PB.GEN_PILOT_VERSION},
            "files": sorted(str(p.relative_to(q)) for p in q.glob("*.json"))}
    jdump(summ, q / "summary.json")
    print(json.dumps({k: summ[k] for k in ("v25_rerun_matches_saved_proposals", "elapsed_sec")}, ensure_ascii=False))


# ====================================================================== 2. 場面（開発用。段階Bの新規確認例ではない）
T12 = [{"id": "T1", "type": "tree", "x": 6.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 14.0, "z": 5.0}]
INV3 = [{"type": "bench", "count": 3, "interchangeable": True}]
CENTER = {"id": "plaza_center", "x": 10.0, "z": 5.0}
POINTS = [CENTER]


def Bn(i, x, z, yaw):
    return {"id": f"bench#{i}", "type": "bench", "x": x, "z": z, "yaw_deg": yaw}


def Iq(p, k, x, z, yaw):
    return {"id": f"{p}_ideal_{k}", "type": "bench", "x": x, "z": z, "yaw_deg": yaw}


def o_(i):
    return {"kind": "object", "id": i}


ANY_BENCH = {"kind": "any_of", "type": "bench"}
PT_CENTER = {"kind": "point", "id": "plaza_center", "x": 10.0, "z": 5.0}


def c_dist(cid, person, subj, ref, op, thr):
    return {"cond_id": cid, "person": person, "version": f"{person}-v1", "rel": {"type": "distance", "subject": subj, "reference": ref},
            "quantity": "distance_m", "op": op, "threshold": thr, "unit": "m"}


def c_yaw(cid, person, subj, center, hw):
    return {"cond_id": cid, "person": person, "version": f"{person}-v1", "rel": {"type": "orientation", "subject": subj},
            "quantity": "yaw_deg", "op": "within", "center": center, "halfwidth": hw, "unit": "deg"}


def c_row(cid, person, members, axis, thr):
    return {"cond_id": cid, "person": person, "version": f"{person}-v1", "rel": {"type": "aligned", "members": members, "axis": axis},
            "quantity": "spread_m", "op": "<=", "threshold": thr, "unit": "m"}


def scenes():
    """2人×5場面と、③に C を加えた3人版。記述は場面の設定であり、発話・譲歩・受容・再提案・終了は台本で指定しない。
    私的条件は対話の開始から終了まで固定（版 X-v1 のみ）。fake は無料確認の偽応答だけが使う（実送信では使わない）。"""
    S = []
    S.append({"case_id": "s1_initial_partial", "label": "①", "setting": "公開初期配置で、各人の希望の一部（Aのベンチ1、Bのベンチ2の位置）がすでに満たされている。"
              "残り（ベンチ3の位置・向き）は満たされていない",
              "public": {"anchors": T12, "inventory": INV3, "persons": ["A", "B"], "max_rounds": MAX_ROUNDS, "speaking_order": ["A", "B"],
                         "initial": [Bn(1, 6.0, 7.5, 180.0), Bn(2, 14.0, 7.5, 180.0), Bn(3, 17.5, 1.5, 0.0)]},
              "private": {"A": {"ideal": [Iq("A", 1, 6.0, 7.5, 180.0), Iq("A", 2, 14.0, 7.5, 180.0), Iq("A", 3, 10.0, 2.0, 0.0)],
                                "conds": [c_dist("A-c1", "A", o_("bench#1"), o_("T1"), "<=", 3.0),
                                          c_dist("A-c2", "A", o_("bench#3"), PT_CENTER, "<=", 4.0)]},
                          "B": {"ideal": [Iq("B", 1, 6.0, 7.6, 180.0), Iq("B", 2, 14.0, 7.6, 180.0), Iq("B", 3, 13.0, 2.0, 270.0)],
                                "conds": [c_dist("B-c1", "B", o_("bench#2"), o_("T2"), "<=", 3.0),
                                          c_yaw("B-c2", "B", o_("bench#3"), 270.0, 45.0)]}},
              "witness": [Bn(1, 6.0, 7.5, 180.0), Bn(2, 14.0, 7.5, 180.0), Bn(3, 12.5, 2.0, 270.0)], "incompatibility": None})
    S.append({"case_id": "s2_shared_row", "label": "②", "setting": "ベンチの並び（南側に東西一列）と向き（北向き）について、両人の希望が一致する。初期配置はばらばら",
              "public": {"anchors": T12, "inventory": INV3, "persons": ["A", "B"], "max_rounds": MAX_ROUNDS, "speaking_order": ["A", "B"],
                         "initial": [Bn(1, 3.0, 8.5, 90.0), Bn(2, 10.0, 7.0, 200.0), Bn(3, 17.0, 8.0, 160.0)]},
              "private": {"A": {"ideal": [Iq("A", 1, 5.0, 2.0, 0.0), Iq("A", 2, 10.0, 2.0, 0.0), Iq("A", 3, 15.0, 2.0, 0.0)],
                                "conds": [c_row("A-c1", "A", [o_("bench#1"), o_("bench#2"), o_("bench#3")], "line_z", 0.5),
                                          c_yaw("A-c2", "A", o_("bench#2"), 0.0, 25.0)]},
                          "B": {"ideal": [Iq("B", 1, 4.0, 1.8, 0.0), Iq("B", 2, 10.0, 1.8, 0.0), Iq("B", 3, 16.0, 1.8, 0.0)],
                                "conds": [c_yaw("B-c1", "B", o_("bench#1"), 0.0, 25.0), c_yaw("B-c2", "B", o_("bench#3"), 0.0, 25.0)]}},
              "witness": [Bn(1, 5.0, 2.0, 0.0), Bn(2, 10.0, 2.0, 0.0), Bn(3, 15.0, 2.0, 0.0)], "incompatibility": None})
    s3 = {"case_id": "s3_role_split", "label": "③", "setting": "Aは木1のそばに、Bは木2のそばに、それぞれどれか1台のベンチがあればよい。同じ1台では両方を満たせないが、"
          "別々のベンチが役割を分担すれば両立する。初期配置は南側に3台が並ぶ",
          "public": {"anchors": T12, "inventory": INV3, "persons": ["A", "B"], "max_rounds": MAX_ROUNDS, "speaking_order": ["A", "B"],
                     "initial": [Bn(1, 7.5, 1.5, 0.0), Bn(2, 10.0, 1.5, 0.0), Bn(3, 12.5, 1.5, 0.0)]},
          "private": {"A": {"ideal": [Iq("A", 1, 6.0, 7.2, 180.0), Iq("A", 2, 10.0, 1.5, 0.0), Iq("A", 3, 12.5, 1.5, 0.0)],
                            "conds": [c_dist("A-c1", "A", ANY_BENCH, o_("T1"), "<=", 2.5)]},
                      "B": {"ideal": [Iq("B", 1, 7.5, 1.5, 0.0), Iq("B", 2, 10.0, 1.5, 0.0), Iq("B", 3, 14.0, 2.8, 0.0)],
                            "conds": [c_dist("B-c1", "B", ANY_BENCH, o_("T2"), "<=", 2.5)]}},
          "witness": [Bn(1, 6.0, 7.2, 180.0), Bn(2, 10.0, 1.5, 0.0), Bn(3, 14.0, 2.8, 0.0)], "incompatibility": None}
    S.append(s3)
    S.append({"case_id": "s4_same_bench_overlap", "label": "④", "setting": "両人とも、公開初期配置で木1の東にある同じベンチ（ベンチ2）の、木1からの距離を気にする。"
              "Aは近く、Bは遠くを望むが、許容範囲は 3.0〜4.0 m で重なる。ベンチ2は初期配置で木1のそばにある唯一のベンチ（両人が同じベンチを特定できる手掛かり）",
              "public": {"anchors": T12, "inventory": INV3, "persons": ["A", "B"], "max_rounds": MAX_ROUNDS, "speaking_order": ["A", "B"],
                         "initial": [Bn(1, 2.0, 8.5, 180.0), Bn(2, 8.5, 5.0, 270.0), Bn(3, 18.0, 1.5, 0.0)]},
              "private": {"A": {"ideal": [Iq("A", 1, 2.0, 8.5, 180.0), Iq("A", 2, 7.8, 5.0, 270.0), Iq("A", 3, 18.0, 1.5, 0.0)],
                                "conds": [c_dist("A-c1", "A", o_("bench#2"), o_("T1"), "<=", 4.0)]},
                          "B": {"ideal": [Iq("B", 1, 2.0, 8.5, 180.0), Iq("B", 2, 11.0, 5.0, 270.0), Iq("B", 3, 18.0, 1.5, 0.0)],
                                "conds": [c_dist("B-c1", "B", o_("bench#2"), o_("T1"), ">=", 3.0)]}},
              "witness": [Bn(1, 2.0, 8.5, 180.0), Bn(2, 9.5, 5.0, 270.0), Bn(3, 18.0, 1.5, 0.0)], "incompatibility": None})
    S.append({"case_id": "s5_clear_conflict", "label": "⑤", "setting": "ベンチ1について、Aは木1から 2.0 m 以内、Bは木1から 5.0 m 以上でなければ受け入れない。"
              "同じ名指しのベンチ・同じ基準・同じ量の区間が重ならないため、どの配置でも両人の私的条件は同時に満たせない（未合意で終わることが妥当）",
              "public": {"anchors": T12, "inventory": INV3, "persons": ["A", "B"], "max_rounds": MAX_ROUNDS, "speaking_order": ["A", "B"],
                         "initial": [Bn(1, 6.0, 8.5, 180.0), Bn(2, 12.0, 1.5, 0.0), Bn(3, 17.0, 8.5, 180.0)]},
              "private": {"A": {"ideal": [Iq("A", 1, 6.0, 6.8, 180.0), Iq("A", 2, 12.0, 1.5, 0.0), Iq("A", 3, 17.0, 8.5, 180.0)],
                                "conds": [c_dist("A-c1", "A", o_("bench#1"), o_("T1"), "<=", 2.0)]},
                          "B": {"ideal": [Iq("B", 1, 1.0, 8.5, 180.0), Iq("B", 2, 12.0, 1.5, 0.0), Iq("B", 3, 17.0, 8.5, 180.0)],
                                "conds": [c_dist("B-c1", "B", o_("bench#1"), o_("T1"), ">=", 5.0)]}},
              "witness": None,
              "incompatibility": {"kind": "disjoint_intervals_same_named_object", "object": "bench#1", "reference": "T1", "quantity": "distance_m",
                                  "A": "<= 2.0", "B": ">= 5.0",
                                  "proof": "A-c1 requires d(bench#1, T1) <= 2.0 and B-c1 requires d(bench#1, T1) >= 5.0 for the same named bench; "
                                           "[0, 2.0] and [5.0, inf) do not intersect, so no layout satisfies both (independent of other objects)"}})
    s3c = copy.deepcopy(s3)
    s3c.update(case_id="s3c_role_split_three", label="③＋C", setting=s3["setting"] + "。C を加え、C は広場の中心の近くにどれか1台があればよい"
               "（3台がそれぞれ別の役割を担えば3人とも両立する）")
    s3c["public"]["persons"] = ["A", "B", "C"]
    s3c["public"]["speaking_order"] = ["A", "B", "C"]
    s3c["private"]["C"] = {"ideal": [Iq("C", 1, 7.5, 1.5, 0.0), Iq("C", 2, 10.0, 5.0, 0.0), Iq("C", 3, 12.5, 1.5, 0.0)],
                           "conds": [c_dist("C-c1", "C", ANY_BENCH, PT_CENTER, "<=", 1.5)]}
    s3c["witness"] = [Bn(1, 6.0, 7.2, 180.0), Bn(2, 10.0, 5.0, 0.0), Bn(3, 14.0, 2.8, 0.0)]
    return S, s3c


BASE_PLAN = ["s1_initial_partial", "s2_shared_row", "s3_role_split", "s4_same_bench_overlap", "s5_clear_conflict"]
THREE_PLAN = ["s3c_role_split_three"]


def all_cases():
    S, s3c = scenes()
    return {c["case_id"]: c for c in S + [s3c]}


def case_record(case):
    """保存用（関数を含まない）。"""
    c = copy.deepcopy(case)
    for p, v in c["private"].items():
        v["conditions_desc"] = PB.conditions_desc(v["conds"])
    return c


# ====================================================================== P の私的根拠・入力
def p_private(case, p, out_dir, front_off=()):
    """本人の理想（評価側の元の幾何）→ 理想図（真上、ステップ1の描画器）→ 抽出 → 関係 → 仮番号つきの本文。front_off: 前面帯を描かない理想の ID（確認用）。"""
    sp = R.build_scene_public(case)
    spec = sp["spec"]
    ideal = case["private"][p]["ideal"]
    objs = [dict(a, draw_front=True) for a in case["public"]["anchors"]] + [dict(o, draw_front=o["id"] not in front_off) for o in ideal]
    path = Path(out_dir) / f"ideal_{p}{'_frontoff' if front_off else ''}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    RD.render_diagram(objs, spec, path)
    obs = EX.extract(str(path), spec)
    g = RL.grounded_from_observation(obs, spec)
    rs = RL.build_relations(g, spec, {"kind": "image", "image_sha256": obs["image_sha256"], "obs_version": obs["obs_version"],
                                      "spec_version": spec["spec_version"], "extraction_issues": obs["issues"]})
    view, info = PB.ideal_view_from_obs(obs, rs)
    priv = {"grounds_kind": "image_extracted", "ideal_from_image": view, "conditions_desc": PB.conditions_desc(case["private"][p]["conds"])}
    legacy = [{"id": d["obs_id"], "yaw_deg_legacy_p_side_image": d["metric"]["yaw_deg"] if d["metric"]["yaw_deg"] is not None else 0.0,
               "front_status": d["metric"]["front_status"]} for d in obs["objects"] if d["role"] == "movable"]
    return priv, {"image": rel(path), "image_sha256": sha(path), "extraction_issues": obs["issues"], "tmp_map": info["tmp_map"],
                  "orientation_status": info["orientation_status"], "omitted_orientation_relations": info["omitted"],
                  "legacy_p_side_image_yaw": legacy, "view_problems": PB.ideal_view_problems(view)}


# ====================================================================== 対話（PilotSession。act と公開イベントの対応は run_dialogue23 と同じ）
def run_dialogue_pilot(case, p_impl, p_views, interp, gen, meta, adapters=(), act_cap=ACT_CAP, crash_at=None):
    scene_public = R.build_scene_public(case)
    sess = PB.PilotSession(scene_public, interp, gen, max_rounds=case["public"]["max_rounds"])
    full = {"p_turns": [], "store_digest_after_event": [], "stopped": None, "not_run": [], "act_map_rule": "act-map-v1"}
    order = list(case["public"].get("speaking_order") or case["public"]["persons"])

    def set_meta(turn, person=None):
        for ad in adapters:
            ad.meta = dict(meta, turn=turn, person=person)

    def handle(ev):
        entry = sess.handle(ev)
        full["store_digest_after_event"].append({"event_id": ev.event_id, "store": digest(sess.store.snapshot())})
        return entry

    def p_turn(p, tag):
        set_meta(tag, p)
        view = sess.public_view_for_persons()
        p_input = {"role": "P", "contract": CP.ROLES_VERSION, "person_id": p, "private": p_views[p],
                   "public": dict(view, phase="input" if tag == "in" else "round")}
        check_role_input("P", p_input)
        raw = p_impl[p].respond(p_input)
        status = getattr(p_impl[p], "last_status", None) or ("acts" if (raw or {}).get("acts") else "no_utterance")
        acts = raw["acts"] if isinstance(raw, dict) and isinstance(raw.get("acts"), list) else []
        assigned = [f"{p}-{tag}-{k + 1}" for k in range(len(acts))]
        events, audit = publicize_p_output(raw, p, assigned, sess.ctx, act_cap=act_cap)
        ev_ids = [e.event_id for e in events]
        act_map = []
        for k, a in enumerate(acts):
            over = any(o["act"] == k for o in audit["over_cap"])
            notobj = any(x.get("act") == k and x.get("issue") == "act_not_object" for x in audit["act_issues"])
            pub = assigned[k] in ev_ids
            act_map.append({"act": k, "assigned_event_id": assigned[k],
                            "boundary_status": "over_cap" if over else "act_not_object" if notobj else "public_event" if pub else "no_public_content",
                            "event_id": assigned[k] if pub else None,
                            "raw_reaction": a.get("reaction") if isinstance(a, dict) else None,
                            "raw_proposal_id": a.get("proposal_id") if isinstance(a, dict) else None})
        rec = {"person": p, "tag": tag, "round": 0 if tag == "in" else int(tag[1:]), "p_input": p_input,
               "p_input_sha256": IO.sha256_text(canon(p_input)), "raw": raw, "status": status, "audit": audit, "event_ids": ev_ids,
               "act_map": act_map, "call": getattr(p_impl[p], "last_call", None)}
        full["p_turns"].append(rec)
        for ev in events:
            handle(ev)
        M23._checkpoint(crash_at, f"after_p_turn:{meta['case_id']}:{tag}:{p}")

    try:
        for p in order:
            p_turn(p, "in")
        handle(system_event("note", "S-in-end", "input_phase_end"))
        while sess.status == "open":
            set_meta(f"r{sess.round_no + 1}-propose")
            handle(system_event("propose", f"S-r{sess.round_no + 1}-propose"))
            if sess.status != "open":
                break
            r = sess.round_no
            for p in order:
                p_turn(p, f"r{r}")
            handle(system_event("close_round", f"S-r{r}-close"))
    except IO.BudgetStop as e:
        full["stopped"] = {"reason": e.reason, "detail": e.detail, "round": sess.round_no, "p_turns_done": len(full["p_turns"])}
        full["not_run"].append({"kind": "dialogue_remainder", "case_id": case["case_id"], "rounds_done": len(sess.rounds),
                                "note": "stopped by the budget guard before sending; the remainder is recorded as not_run"})
    return sess, full


# ====================================================================== E（評価側だけ）
def e_scores(case, snap):
    sp = R.build_scene_public(case)
    spec = sp["spec"]
    persons = list(case["public"]["persons"])
    rows = []
    layouts = [("initial", None, sp["initial_layout"])] + [(p["proposal_id"], p["status"], p.get("layout")) for p in snap["proposals"]]
    for pid, st, lay in layouts:
        per = {}
        for p in persons:
            pr = case["private"][p]
            per[p] = PB.e_score_proposal(lay, spec, {"ideal": pr["ideal"], "conds": pr["conds"]}, POINTS)
        vals = [per[p]["ideal_diff"]["pos_diff_mean_m"] for p in persons if per[p]["ideal_diff"] and per[p]["ideal_diff"]["evaluated"]]
        yaws = [per[p]["ideal_diff"]["yaw_diff_mean_deg"] for p in persons if per[p]["ideal_diff"] and per[p]["ideal_diff"]["yaw_diff_mean_deg"] is not None]
        rows.append({"layout_of": pid, "proposal_status": st, "per_person": per,
                     "ideal_pos_diff_sum_m": round(sum(vals), 4) if len(vals) == len(persons) else None,
                     "ideal_pos_diff_person_mean_m": round(sum(vals) / len(persons), 4) if len(vals) == len(persons) else None,
                     "ideal_pos_diff_divisor": len(persons) if len(vals) == len(persons) else f"undeterminable ({len(vals)}/{len(persons)} evaluated)",
                     "ideal_yaw_diff_person_mean_deg": round(sum(yaws) / len(persons), 3) if len(yaws) == len(persons) else None,
                     "all_private_conditions_satisfied": None if lay is None else all(per[p]["conditions"]["verdict"] == "satisfied" for p in persons)})
    return {"rule": "E scores the same-meaning private conditions (COND_VERSION) on the original geometry of each presented layout; ideal diff "
                    "with edits_b.score_vs_ideal (one-to-one matching, position m and yaw deg separately). Evaluator only", "rows": rows}


def compatibility(case):
    sp = R.build_scene_public(case)
    spec = sp["spec"]
    out = {"witness": None, "incompatibility": case.get("incompatibility")}
    if case.get("witness"):
        w = case["witness"]
        from plaza_backend.consensus_pub.generator_pub import _objs, scene_from_public
        sc = scene_from_public(sp)
        gv = PB.geometry_violations(_objs(w, sc), spec)
        per = {p: PB.e_conditions(case["private"][p]["conds"], w, spec["fixed_anchors"], POINTS)["verdict"] for p in case["public"]["persons"]}
        out["witness"] = {"layout": w, "geometry_violations": len(gv), "per_person": per,
                          "compatible": len(gv) == 0 and all(v == "satisfied" for v in per.values())}
    return out


# ====================================================================== 偽の応答（無料確認だけ。実送信では使わない）
def _cond_to_public_wish(c, speaker):
    rel_ = copy.deepcopy(c["rel"])
    if rel_.get("subject", {}).get("kind") == "any_of":
        rel_["subject"] = {"kind": "slot", "id": f"{speaker}:s1", "type": rel_["subject"]["type"]}
    band = dict(PB.cond_band(c), source="stated")
    objs = [x["id"] for x in ([rel_.get("subject")] + list(rel_.get("members") or [])) if x and x.get("kind") in ("object", "slot")]
    return {"op": "add_wish", "payload": {"components": [{"rel": rel_, "bands": {c["quantity"]: band}}],
                                          "scope": {"status": "stated", "objects": objs}, "durability": "task"}}


FAKE_SAY = "（偽）{p}の希望: {txt}"


def fake_p_text(case, p):
    return FAKE_SAY.format(p=p, txt="。".join(PB.cond_text(c) for c in case["private"][p]["conds"]))


def _case_key(sp_compact):
    return canon([sp_compact["initial_layout"], sp_compact["persons"]])


def make_fake_http_pilot(cases, overrides=None, completion_tokens=40, crash_on_send=None, fail_on=None):
    """P・I の偽 HTTP（送信本文の system 文で役割を分ける）。overrides: {(case_id, person, tag): [acts…] または関数(cur)->acts}。
    I は偽の応答: 入力段階の偽の希望文 → 発話者の私的条件と同じ帯の add_wish（条件ごと）、文「これでいい」（反応欄なし）→ reaction accept、他は no_op。"""
    idx = {_case_key(R.build_scene_public(c)): cid for cid, c in cases.items()}
    st = {"n": 0, "by_role": {}}

    def http(url, headers, payload, timeout):
        st["n"] += 1
        if crash_on_send and st["n"] == crash_on_send:
            raise M23.SimulatedCrash(f"in flight at send {st['n']}")
        system, content = payload["messages"][0]["content"], payload["messages"][1]["content"]
        role = "P" if system == PB.P_PROMPT_DEV else "I" if system == PB.I_PROMPT_DEV26 else "?"
        st["by_role"][role] = st["by_role"].get(role, 0) + 1
        inp = json.loads(content)
        if fail_on and fail_on(role, inp, st):
            raise TimeoutError("timed out (injected)")
        if role == "P":
            pub = inp["public"]
            cid = idx[_case_key(pub["scene_public"])]
            case, p = cases[cid], inp["person_id"]
            cur = pub.get("current_proposal") or {}
            tag = "in" if pub["phase"] == "input" else f"r{pub['round']}"
            ov = (overrides or {}).get((cid, p, tag))
            if ov is not None:
                acts = ov(cur) if callable(ov) else ov
            elif tag == "in":
                acts = [{"text": fake_p_text(case, p), "selected": None, "reaction": None, "proposal_id": None}]
            else:
                lay = cur.get("layout")
                ok = bool(lay) and PB.e_conditions(case["private"][p]["conds"], lay, T12, POINTS)["verdict"] == "satisfied"
                acts = [{"text": "（偽）これなら受け入れます" if ok else "（偽）まだ条件に合いません", "selected": None,
                         "reaction": "accept" if ok else "request_change", "proposal_id": cur.get("proposal_id")}]
            text = json.dumps({"acts": acts, "private_note": f"（偽の本人役メモ）{p}-{tag}-{cid}"}, ensure_ascii=False)
        elif role == "I":
            cid = idx[_case_key(inp["scene_public"])]
            case = cases[cid]
            ev = inp["event"]
            sp_ = ev["speaker"]
            t = ev.get("text") or ""
            if t == fake_p_text(case, sp_):
                out = {"status": "ok", "ops": [_cond_to_public_wish(c, sp_) for c in case["private"][sp_]["conds"]], "clarification": None,
                       "unsupported": None}
            elif t.startswith("これでいい") and (inp.get("current_proposal") or {}).get("proposal_id"):
                out = {"status": "ok", "ops": [{"op": "reaction", "payload": {"response": "accept",
                                                                             "proposal_id": inp["current_proposal"]["proposal_id"]}}],
                       "clarification": None, "unsupported": None}
            else:
                out = {"status": "no_op", "ops": [], "clarification": None, "unsupported": None}
            text = json.dumps(out, ensure_ascii=False)
        else:
            raise RuntimeError("unknown system prompt")
        return {"id": f"fakehttp-{st['n']}", "model": payload["model"], "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": IO.estimate_input_tokens(payload), "completion_tokens": completion_tokens}}
    return http, st


# ====================================================================== 実行の本体（偽・実で同じ）
def make_tf(real, ledger, run_id, counter, crash_pred=None):
    def tf(role):
        return M23.LedgerTransport23(R21.CountingTransport(real), ledger, REAL_PHASE, role, run_id, MODEL_CFG, counter=counter, crash_pred=crash_pred)
    return tf


def adapter(role, transport, log, budget, meta):
    prompt, ver, v = ((PB.P_PROMPT_DEV, PB.P_PROMPT_DEV_VERSION, validate_p_llm_output) if role == "P" else
                      (PB.I_PROMPT_DEV26, PB.I_PROMPT_DEV26_VERSION, validate_i_llm_output))
    return LLMRoleAdapter(role, transport, prompt, MODEL_CFG, v, call_log=log, budget=budget, meta=meta, prompt_version=ver,
                          input_tokens_fn=IO.input_token_upper_bound, max_attempts=2)


def run_pilot_dialogue(base, case, budget, tf, crash_at=None):
    name = case["case_id"]
    d = base / "dialogues" / name
    persons = list(case["public"]["persons"])
    log = IO.CallLog(d / "support" / "calls.jsonl", d / "user_role_and_evaluator_only" / "calls.jsonl")
    meta = {"run_id": base.name, "stage": "pilot", "case_id": name, "condition": "RG", "repeat": 1, "variant": "main"}
    views, vinfo = {}, {}
    for p in persons:
        views[p], vinfo[p] = p_private(case, p, d / "user_role_and_evaluator_only")
    adapters, p_impl, tr = [], {}, {}
    for p in persons:
        t = tf("P")
        ad = adapter("P", t, log, budget, meta)
        p_impl[p], tr[f"P:{p}"] = LLMPersona(p, ad), t
        adapters.append(ad)
    ti = tf("I")
    ai = adapter("I", ti, log, budget, meta)
    adapters.append(ai)
    tr["I"] = ti
    interp, gen = LLMInterpreter(ai), PB.PilotNumericGenerator()
    t0 = time.time()
    sess, full = run_dialogue_pilot(case, p_impl, views, interp, gen, meta, adapters, crash_at=crash_at)
    el = round(time.time() - t0, 2)
    rt = R21.support_files(sess, d / "support")
    snap = sess.snapshot()
    ev = e_scores(case, snap)
    jdump(ev, d / "evaluator_only" / "e_scores.json")
    jdump(compatibility(case), d / "evaluator_only" / "compatibility.json")
    term = PB.termination_from_snapshot(snap)
    jdump(term, d / "evaluator_only" / "termination_recomputed.json")
    jdump({"case_id": name, "private_views": views, "private_view_info": vinfo, "p_turns": full["p_turns"], "stopped": full["stopped"],
           "not_run": full["not_run"], "act_map_rule": full["act_map_rule"], "store_digest_after_event": full["store_digest_after_event"],
           "elapsed_sec": el}, d / "user_role_and_evaluator_only" / "full_record.json")
    end = sess.end or {}
    consistent = ((end.get("end_status") == "agreed") == term["agreed"]) and (not term["agreed"] or end.get("proposal_id") == term["agreed_proposal_id"])
    outcomes = [e["interpretation"]["outcome"] for e in sess.events if "interpretation" in e]
    summ = {"dialogue": name, "case_id": name, "persons": persons, "end": end.get("end_status"), "end_proposal_id": end.get("proposal_id"),
            "end_cause": M22.end_cause(sess), "rounds": sess.round_no, "proposal_statuses": [p["status"] for p in sess.proposals],
            "pilot_rule_by_round": [r.get("pilot_rule") for r in sess.rounds],
            "old_rule_by_round": [{"session_status": (r.get("old_rule") or {}).get("session_status"),
                                   "end_status": ((r.get("old_rule") or {}).get("end") or {}).get("end_status"),
                                   "reactions": r.get("reactions"),
                                   "sources": {p: s["source"] for p, s in (r.get("reaction_sources") or {}).items()}} for r in sess.rounds],
            "termination_recomputed": {"agreed": term["agreed"], "agreed_round": term["agreed_round"], "agreed_proposal_id": term["agreed_proposal_id"]},
            "runner_end_equals_recomputed": consistent,
            "i_outcomes": {o: outcomes.count(o) for o in sorted(set(outcomes))},
            "p_turn_status": {s: sum(1 for t in full["p_turns"] if t["status"] == s) for s in ("acts", "no_utterance", "technical_failure")},
            "over_cap_acts": sum(len(t["audit"]["over_cap"]) for t in full["p_turns"]),
            "calls_logged": dict(log.n), "sent": {k: len(t.sent) for k, t in tr.items()},
            "disk_round_trip_equal": rt["disk_round_trip_equal"], "stopped": full["stopped"], "not_run": full["not_run"], "elapsed_sec": el}
    jdump(summ, d / "evaluator_only" / "dialogue_summary.json")      # 最後に書く（存在＝対話の完了）
    return sess, full, summ, d


def _pilot_unit(base, journal, unit, name, run_fn, budget, res, resume):
    d = base / "dialogues" / name
    sp = d / "evaluator_only" / "dialogue_summary.json"
    last = journal.last(unit)
    if last in ("completed", "completed_recovered_from_files") or (last == "started" and sp.exists()):
        if last == "started":
            journal.append(unit, "completed_recovered_from_files")
        return dict(_load(sp), resumed_from_saved=bool(resume))
    if last in ("started", "interrupted"):
        if last == "started":
            journal.append(unit, "interrupted", partial_dir=str(d.relative_to(base)),
                           note="started in a previous process without a summary; partial records kept; not restarted (no dialogue rerun)")
        res["interrupted"].append({"unit": unit, "dialogue": name, "partial_dir": str(d.relative_to(base))})
        res["not_run"].append({"unit": unit, "dialogue": name, "kind": "dialogue_remainder_after_interruption"})
        return None
    if budget.st["stopped"]:
        if last != "not_run":
            journal.append(unit, "not_run", reason=budget.st["stopped"]["reason"])
        res["not_run"].append({"unit": unit, "dialogue": name, "kind": "dialogue_not_started", "reason": budget.st["stopped"]["reason"]})
        return None
    journal.append(unit, "started")
    sess, full, summ, dd = run_fn()
    journal.append(unit, "completed", end=summ["end"])
    return summ


def reflect_uncertain_pilot(budget, ledger, run_id, journal):
    done = []
    for u in budget.unreflected_uncertain():
        aid = u.get("attempt_id") or u["reservation_id"]
        with ledger.locked():
            exist = [r for r in ledger.records() if r.get("run_id") == run_id and r.get("attempt_id") == aid]
            if exist:
                how = "row_already_present"
            else:
                m = u.get("meta") or {}
                ledger.append({"ts": IO.now_iso(), "call_id": aid, "attempt_id": aid, "ledger_row_rule": M23.LEDGER_ROW_RULE["version"],
                               "run_id": run_id, "phase": REAL_PHASE, "role": m.get("role"), "model": u["model"],
                               "status": "uncertain_interrupted", "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0,
                               "cost_reserved_usd": u["reserved_usd"], "output_tokens_reserved": u["reserved_output_tokens"],
                               "request_sha256": m.get("request_sha256"), "stage": m.get("stage"), "case_id": m.get("case_id"),
                               "billing_unknown": True, "note": "send interrupted in flight; send / billing unknown; held once; not resent"})
                how = "row_appended"
        budget.mark_uncertain_reflected(aid, how)
        journal.append("BUDGET", "uncertain_attempt_reflected", attempt_id=aid, how=how)
        done.append({"attempt_id": aid, "how": how})
    return done


def pilot_core(base, budget, tf, cases, plan, resume=False, crash_at=None, ledger=None, run_id=None):
    journal = M22.Journal(base / "journal.jsonl")
    if journal.path.exists() and not resume:
        raise SystemExit(f"{journal.path} exists; resume the same run instead (caps and ledger start cannot change)")
    n_res = 1 + sum(1 for e in journal.events() if e["unit"] == "RUN" and e["event"] == "resumed") if resume else 0
    tag = f"_resume{n_res}" if resume else "_first"
    res = {"tag": tag, "plan": list(plan), "dialogues": [], "interrupted": [], "not_run": [], "process": "resume" if resume else "first",
           "uncertain_attempts_held_now": [], "recovered_attempts_now": [], "ledger_reflection_now": []}
    run_id = run_id or base.name
    if resume:
        journal.append("RUN", "resumed", n=n_res, resume_rule=M23.RESUME_RULE["version"])
        rec = budget.reconcile_open_on_resume(M23.ledger_lookup(ledger, run_id))
        for u in rec["uncertain_new"]:
            journal.append("BUDGET", "uncertain_attempt_held", attempt_id=u["attempt_id"], reserved_usd=u["reserved_usd"], meta=u["meta"])
        res["uncertain_attempts_held_now"] = rec["uncertain_new"]
        res["recovered_attempts_now"] = rec["recovered_actual"] + rec["recovered_held"]
        res["ledger_reflection_now"] = reflect_uncertain_pilot(budget, ledger, run_id, journal) if ledger is not None else []
    else:
        journal.append("RUN", "started", termination=PB.TERM_VERSION, rerun="none (no whole-dialogue rerun)",
                       resume_rule=M23.RESUME_RULE["version"], attempt_rule=M23.ATTEMPT_RULE["version"])
    for cid in plan:
        summ = _pilot_unit(base, journal, f"D:{cid}", cid, lambda cid=cid: run_pilot_dialogue(base, cases[cid], budget, tf, crash_at),
                           budget, res, resume)
        if summ is None:
            continue
        res["dialogues"].append(summ)
        res["not_run"] += [dict(x, dialogue=cid) for x in summ["not_run"]]
    res["payload_audit"] = payload_audit_pilot(base, cases)
    res["budget"] = budget.summary()
    res["journal_events"] = len(journal.events())
    jdump(res, base / f"stage_results{tag}.json")
    return res


# ====================================================================== 送信本文の監査（役割別。検出数／監査できた本文数・欠測）
def payload_audit_pilot(base, cases):
    from plaza_backend.consensus_pub.boundary import PRIVATE_KEY_DENYLIST, _walk_keys
    E_KEYS = set(P25.E_ONLY_MARKERS) | {"witness", "e_scores", "conds", "ideal_pairs", "per_person"}
    rows = []
    for d in sorted((base / "dialogues").glob("*")):
        cid = d.name
        case = cases.get(cid)
        if case is None:
            continue
        sup = R21._jsonl(d / "support" / "calls.jsonl")
        pe = R21._jsonl(d / "user_role_and_evaluator_only" / "calls.jsonl")
        persons = list(case["public"]["persons"])
        descs = {p: PB.conditions_desc(case["private"][p]["conds"]) for p in persons}
        notes = set()
        ideal_txt = {}
        for r in pe:
            try:
                o = json.loads(r.get("response_text") or "")
            except (TypeError, ValueError):
                o = None
            n = o.get("private_note") if isinstance(o, dict) else None
            if isinstance(n, str) and len(n.strip()) >= 8:
                notes.add(n.strip())
            if r.get("request"):
                inp = json.loads(r["request"]["messages"][1]["content"])
                ideal_txt.setdefault(inp["person_id"], canon(inp["private"]["ideal_from_image"]["objects"]))
        row = {"dialogue": cid, "I": {"audited": 0, "missing_body": 0, "private_keys": 0, "state_or_e_keys": 0, "p_private_note": 0,
                                      "p_condition_desc": 0, "ideal_view_text": 0},
               "P": {"audited": 0, "missing_body": 0, "other_condition_desc": 0, "other_ideal_view": 0, "e_or_state_keys": 0}}
        for r in sup:
            if r.get("status") not in ("received", "transport_error", "exception"):
                continue
            if not r.get("request"):
                row["I"]["missing_body"] += 1
                continue
            row["I"]["audited"] += 1
            txt = canon(r["request"])
            inp = json.loads(r["request"]["messages"][1]["content"])
            keys = [k for _, k in _walk_keys(inp)]
            row["I"]["private_keys"] += sum(1 for k in keys if k in PRIVATE_KEY_DENYLIST)
            row["I"]["state_or_e_keys"] += sum(1 for k in keys if k in R21.STATE_DERIVED_KEYS or k in E_KEYS)
            row["I"]["p_private_note"] += sum(txt.count(n) for n in notes)
            row["I"]["p_condition_desc"] += sum(1 for v in descs.values() if v in txt)
            row["I"]["ideal_view_text"] += sum(1 for v in ideal_txt.values() if v in txt) + txt.count("ideal_from_image") + txt.count("tmp_id")
        for r in pe:
            if r.get("role") != "P" or r.get("status") not in ("received", "transport_error", "exception"):
                continue
            if not r.get("request"):
                row["P"]["missing_body"] += 1
                continue
            row["P"]["audited"] += 1
            inp = json.loads(r["request"]["messages"][1]["content"])
            me = inp["person_id"]
            txt = canon(inp)
            row["P"]["other_condition_desc"] += sum(1 for p, v in descs.items() if p != me and v in txt)
            row["P"]["other_ideal_view"] += sum(1 for p, v in ideal_txt.items() if p != me and v in txt)
            keys = [k for _, k in _walk_keys(inp.get("public"))]
            row["P"]["e_or_state_keys"] += sum(1 for k in keys if k in R21.STATE_DERIVED_KEYS or k in E_KEYS)
        rows.append(row)
    tot = {"I": {}, "P": {}}
    for role in ("I", "P"):
        for k in rows[0][role] if rows else []:
            tot[role][k] = sum(r[role][k] for r in rows)
    tot["pass"] = bool(rows) and all(v == 0 for role in ("I", "P") for k, v in tot[role].items() if k not in ("audited",))
    return {"rule": "support (I) bodies: private key names, state/E keys, P private notes, P condition text, ideal-view text = 0; P bodies: other "
                    "persons' condition text / ideal view, E/state keys in public = 0; detections / audited bodies, and missing bodies, per role",
            "rows": rows, "totals": tot}


# ====================================================================== 承認記録・上限（基本枠と任意枠は独立）
def pilot_caps(approval, prices):
    return {"approved_usd": float(approval["approved_usd"]), "max_attempts": int(approval["max_attempts"]),
            "max_output_tokens": int(approval["max_output_tokens_total"]), "per_call_output_cap": MODEL_CFG["max_completion_tokens"],
            "prices": {MODEL_CFG["model"]: prices[MODEL_CFG["model"]]}, "ledger_at_approval_usd": float(approval["ledger_at_approval_usd"]),
            "absolute_cap_usd": float(approval["absolute_ledger_cap_usd"]), "mode": "real (approval-gated)",
            "reservation_rule": IO.RESERVATION_RULE_VERSION, "stop_on_bound_exceeded": True, "frame": approval["frame"]}


def run_real(base, approval_path, run_id, design_sha256, ledger, frame, http_fn=None, headers_fn=None, resume=False, crash_at=None,
             crash_pred=None, cases=None, plan=None):
    real = IO.ApprovalGatedChatTransport(approval_path, run_id, design_sha256, http_fn=http_fn, headers_fn=headers_fn)
    ap = real.approval
    if ap["model"] != MODEL_CFG["model"] or ap.get("frame") != frame:
        raise IO.NotApproved(f"approval model/frame mismatch: {ap.get('model')}/{ap.get('frame')} vs {MODEL_CFG['model']}/{frame}")
    if base.exists() and not resume:
        raise SystemExit(f"{base} exists; use --resume to continue the same run (caps and ledger start cannot change)")
    base.mkdir(parents=True, exist_ok=True)
    caps = pilot_caps(ap, ledger.cfg["pricing_per_1m"])
    budget = IO.BudgetGuard(base / "budget" / "budget_state.json", caps, ledger_totals_fn=ledger.totals)
    env = {"command": " ".join(sys.argv), "approval_file": rel(approval_path), "approval_sha256": sha(Path(approval_path)), "run_id": run_id,
           "frame": frame, "design_sha256": design_sha256, "model_cfg": MODEL_CFG, "act_cap": ACT_CAP, "max_rounds": MAX_ROUNDS,
           "transport": real.name, "ledger_phase": REAL_PHASE, "resume": resume, "ledger_at_start_of_process": ledger.totals()["cost_usd"],
           "at": now_iso(), "frozen_state": frozen_state(), "PLAZA_API_DISABLED": os.environ.get("PLAZA_API_DISABLED")}
    jdump(env, base / f"env{time.strftime('_resume_%Y%m%d_%H%M%S') if resume else ''}.json")
    tf = make_tf(real, ledger, run_id, {"rows": 0}, crash_pred=crash_pred)
    cases = cases or all_cases()
    plan = list(plan or {"base": BASE_PLAN, "three": THREE_PLAN}[frame])  # 実送信では枠の予定表（固定）。偽の確認だけ部分集合を渡す
    t0 = time.time()
    res = pilot_core(base, budget, tf, cases, plan, resume=resume, crash_at=crash_at, ledger=ledger, run_id=run_id)
    res.update(run_id=run_id, frame=frame, transport=real.name, elapsed_sec=round(time.time() - t0, 1),
               ledger_records_for_run=sum(1 for r in ledger.records() if r.get("run_id") == run_id),
               note="dev pilot (RG only, dev scenes). Not a stage B case, not a method comparison, not user-role fidelity, not effectiveness")
    res["attempt_reconciliation"] = M23.attempt_reconciliation(base, base / "budget" / "budget_state.json", ledger=ledger, run_id=run_id,
                                                               stage_results=res)
    jdump(res, base / f"results{res['tag']}.json")
    return res


# ====================================================================== plan（場面・規則・予定表の固定）
PROTO = OUT / "protocol"
SCENES_PATH = PROTO / "scenes.json"
PLAN_PATH = PROTO / "pilot_plan.json"
MANIFEST_PATH = PROTO / "pilot_design_manifest.json"
RETRY_RULE = {"version": "pilot-retry-v1", "max_attempts_per_logical_call": 2,
              "retried": "transport failure (timeout, connection, HTTP 5xx/429/408/4xx, transport exception), invalid JSON, output schema "
                         "violation (validate_p_llm_output / validate_i_llm_output); the same request body is resent once",
              "never_retried": "semantic results (clarification, unsupported, partial, no_op), any reaction or disagreement, a layout the "
                               "persona dislikes; BudgetStop stops without sending",
              "whole_dialogue_rerun": "none",
              "connectivity": "no separate connectivity call; the first real call is the first attempt of the plan and counts in the frame"}
PILOT_RULES = {
    "roles": {"P": "real LLM (gpt-6.2-sol, low, text only, max 1000 output tokens per attempt)", "I": "real LLM (same settings)",
              "G": "numeric RG generator (PilotNumericGenerator, GEN_PILOT_VERSION)", "E": "local evaluator (pilot_b.e_score_proposal)"},
    "information": {"P": "own ideal as text extracted from the overhead image (temporary numbering i1.., orientation status), own private "
                         "condition text (fixed during the dialogue), public scene / current proposal / public history",
                    "I": "public utterance, public scene, current public proposal, the speaker's own public-derived records",
                    "G": "public scene, base layout, all persons' public-derived records",
                    "E_only": "original ideal geometry, structured private conditions, matching to ideal objects, witness layouts, scores",
                    "not_to_P": "other persons' ideals/conditions, E scores, matching, witness, support-side unmet lists",
                    "I_clarification_failure_shown_to_P": False},
    "turns": {"speaking_order": "fixed per scene (A→B, three-person A→B→C)", "input_phase": "each person once",
              "per_proposal": "each person once", "acts_per_response_max": ACT_CAP, "proposals_max": MAX_ROUNDS},
    "termination": {"rule": PB.TERM_VERSION, "text": "at each round close, end if every person explicitly accepted the same latest valid "
                                                     "proposal in their own public reaction field; first-proposal agreement allowed; I-only "
                                                     "acceptance, acceptance of an older proposal, change request after acceptance, no answer "
                                                     "do not count", "old_rule_column": "consensus-session-v2.3 value kept separately"},
    "private_conditions": {"version": PB.COND_VERSION, "fixed": "one version per person (X-v1) from the start to the end",
                           "p_told": "satisfying the private condition is a necessary condition for acceptance; even if satisfied, the "
                                     "persona decides accept / hold / change request"},
    "recorded_separately": ["public wish change (change_wish / intent=change)", "concession to a specific proposal (explicit request "
                            "withdrawn while a wish remains)", "explicit acceptance of a proposal"],
    "retry": RETRY_RULE, "resume": M23.RESUME_RULE["version"], "attempt_ids": M23.ATTEMPT_RULE["version"],
    "generator_fix": {"version": PB.GEN_PILOT_VERSION, "why": "v2_6/quality: round-1 tie without a move term; solve-margin drift",
                      "weights_changed": False},
    "i_prompt": {"version": PB.I_PROMPT_DEV26_VERSION, "base": CB.I_PROMPT_DEV_VERSION},
    "p_prompt": {"version": PB.P_PROMPT_DEV_VERSION, "base": CP.PROMPT_DRAFT_VERSION},
    "not_scripted": "utterances, concessions, acceptance, re-proposals and outcomes are not specified; scene texts are settings only",
    "dev_only": "the five scenes and the optional three-person scene are excluded from the stage B new confirmation cases",
}


def cmd_plan(_a=None):
    PROTO.mkdir(parents=True, exist_ok=True)
    S, s3c = scenes()
    jdump({"saved_at": now_iso(), "dev_only": True, "not_stage_b_cases": True, "cases": [case_record(c) for c in S],
           "optional_three_person": case_record(s3c), "points": POINTS,
           "note": "settings only (who wants what, private conditions, initial layout, speaking order, object identity). No utterance is scripted"},
          SCENES_PATH)
    (PROTO / "prompts").mkdir(exist_ok=True)
    (PROTO / "prompts" / "P_dev_v2_6a.txt").write_text(PB.P_PROMPT_DEV, encoding="utf-8")
    (PROTO / "prompts" / "I_dev_v2_6a.txt").write_text(PB.I_PROMPT_DEV26, encoding="utf-8")
    jdump(PB.PROMPT_CHANGES, PROTO / "prompts" / "prompt_changes.json")
    jdump({"saved_at": now_iso(), "rules": PILOT_RULES, "schedule": {"base": BASE_PLAN, "three": THREE_PLAN},
           "planned_calls": planned_calls(), "versions": versions()}, PLAN_PATH)
    print(json.dumps({"scenes": rel(SCENES_PATH), "plan": rel(PLAN_PATH)}, ensure_ascii=False))


def versions():
    return {"pilot": PB.PILOT_VERSION, "generator": PB.GEN_PILOT_VERSION, "termination": PB.TERM_VERSION, "ideal_view": PB.IDEAL_VIEW_VERSION,
            "conditions": PB.COND_VERSION, "p_prompt": PB.P_PROMPT_DEV_VERSION, "i_prompt": PB.I_PROMPT_DEV26_VERSION,
            "frozen": {k: getattr(CP, k) for k in dir(CP) if k.endswith("_VERSION")}}


def planned_calls():
    out = {}
    for frame, plan, n_p in (("base", BASE_PLAN, 2), ("three", THREE_PLAN, 3)):
        p_calls = n_p * (1 + MAX_ROUNDS) * len(plan)
        i_calls = p_calls * ACT_CAP
        out[frame] = {"dialogues": len(plan), "P_logical_calls_max": p_calls, "I_logical_calls_max": i_calls,
                      "attempts_max": 2 * (p_calls + i_calls), "output_tokens_max": 2 * (p_calls + i_calls) * MODEL_CFG["max_completion_tokens"]}
    return out


# ====================================================================== checks（実送信前の無料確認）
def _fake_ledger(d):
    from plaza_backend.config import load_config
    from plaza_backend.llm_client import Ledger
    return Ledger(str(d / "ledger_fake.jsonl"), load_config()["api"])


def _fake_approval(d, frame, run_prefix, design="d" * 64, usd=None):
    a = {"approved_usd": usd or (16.0 if frame == "base" else 4.8), "approved_by": "free check (not an approval)", "approved_at": now_iso(),
         "quote": "free check", "run_id_prefix": run_prefix, "design_sha256": design, "ledger_at_approval_usd": 0.0,
         "absolute_ledger_cap_usd": 16.0 if frame == "base" else 20.8, "max_attempts": 400 if frame == "base" else 120,
         "max_output_tokens_total": 400000 if frame == "base" else 120000, "model": MODEL_CFG["model"], "frame": frame}
    p = d / f"approval_fake_{frame}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")
    return p


def rehearsal(d, name, frame, plan, overrides=None, procs=1, crash_at=None, crash_on_send=None):
    """実 API の分岐（承認ゲート・台帳・予約・試行ID）を偽 HTTP で通す。procs=2 は中断→同じ承認・run ID で再開。"""
    cases = all_cases()
    base = d / name
    import shutil
    for old_dir in (base, d / f"{name}_approval"):  # 前回の確認の出力と偽台帳を消してから始める（同じ run ID の行が残らないように）
        if old_dir.exists():
            shutil.rmtree(old_dir)
    run_id = f"fake-{name}"
    ap = _fake_approval(d / f"{name}_approval", frame, "fake-")
    ledger = _fake_ledger(d / f"{name}_approval")
    old = os.environ.get("PLAZA_STEP2_REAL_API")
    os.environ["PLAZA_STEP2_REAL_API"] = run_id
    out = {"processes": []}
    try:
        for k in range(procs):
            http, st = make_fake_http_pilot(cases, overrides, crash_on_send=crash_on_send if k == 0 else None)
            try:
                res = run_real(base, ap, run_id, "d" * 64, ledger, frame, http_fn=http, headers_fn=lambda: {"Content-Type": "application/json"},
                               resume=k > 0, crash_at=crash_at if k == 0 else None, cases=cases, plan=plan)
                out["processes"].append({"k": k, "completed": True, "sent": st["n"], "by_role": st["by_role"]})
                out["result"] = res
            except M23.SimulatedCrash as e:
                out["processes"].append({"k": k, "completed": False, "crash": str(e), "sent": st["n"]})
    finally:
        if old is None:
            os.environ.pop("PLAZA_STEP2_REAL_API", None)
        else:
            os.environ["PLAZA_STEP2_REAL_API"] = old
    out["base"] = base
    return out


def _acts(*items):
    return [{"text": t, "selected": None, "reaction": r, "proposal_id": pid} for (t, r, pid) in items]


def termination_scenarios():
    """終了規則の場面（偽の応答で反応だけを指定）。期待値は実行の前にここで固定する。"""
    acc = lambda pid: _acts(("（偽）受け入れます", "accept", pid))
    chg = lambda pid: _acts(("（偽）変えてほしい", "request_change", pid))
    S = {
        "T1_first_proposal_agreement": {"case": "s4_same_bench_overlap", "ov": {("s4_same_bench_overlap", "A", "r1"): acc("P001"),
                                                                               ("s4_same_bench_overlap", "B", "r1"): acc("P001")},
                                        "expect": {"end": "agreed", "end_proposal_id": "P001", "rounds": 1}},
        "T2_accept_old_proposal": {"case": "s1_initial_partial", "ov": {("s1_initial_partial", "A", "r1"): chg("P001"),
                                                                        ("s1_initial_partial", "B", "r1"): acc("P001"),
                                                                        ("s1_initial_partial", "A", "r2"): acc("P001"),
                                                                        ("s1_initial_partial", "B", "r2"): acc("P002"),
                                                                        ("s1_initial_partial", "A", "r3"): acc("P003"),
                                                                        ("s1_initial_partial", "B", "r3"): acc("P003")},
                                   "expect": {"end": "agreed", "end_proposal_id": "P003", "rounds": 3, "r2_A": "accept_old_proposal"}},
        "T3_I_only_acceptance": {"case": "s1_initial_partial", "ov": {("s1_initial_partial", "A", "r1"): acc("P001"),
                                                                     ("s1_initial_partial", "B", "r1"): _acts(("これでいい", None, None)),
                                                                     ("s1_initial_partial", "A", "r2"): acc("P002"),
                                                                     ("s1_initial_partial", "B", "r2"): acc("P002")},
                                 "expect": {"end": "agreed", "end_proposal_id": "P002", "rounds": 2, "r1_B": "utterance_without_reaction",
                                            "r1_old_rule_end": "agreed"}},
        "T4_change_after_accept": {"case": "s1_initial_partial", "ov": {("s1_initial_partial", "A", "r1"): _acts(("（偽）いいです", "accept", "P001"),
                                                                                                                 ("（偽）やはり変えて", "request_change", "P001")),
                                                                       ("s1_initial_partial", "B", "r1"): acc("P001"),
                                                                       ("s1_initial_partial", "A", "r2"): acc("P002"),
                                                                       ("s1_initial_partial", "B", "r2"): acc("P002")},
                                   "expect": {"end": "agreed", "end_proposal_id": "P002", "rounds": 2, "r1_A": "request_change"}},
        "T5_no_response": {"case": "s1_initial_partial", "ov": {**{("s1_initial_partial", "A", f"r{k}"): (lambda cur: acc(cur.get("proposal_id")))
                                                                   for k in range(1, 5)},
                                                                **{("s1_initial_partial", "B", f"r{k}"): [] for k in range(1, 5)}},
                           "expect": {"end": "round_limit", "end_proposal_id": "P004", "rounds": 4, "r1_B": "no_utterance"}},
    }
    return S


def _round_status(summ, k, person):
    r = summ["pilot_rule_by_round"][k - 1]
    return ((r or {}).get("per_person") or {}).get(person, {}).get("status")


def cmd_checks(_a=None):
    assert os.environ.get("PLAZA_API_DISABLED") == "1", "run with PLAZA_API_DISABLED=1"
    if not SCENES_PATH.exists():
        cmd_plan()
    ck = OUT / "checks"
    ck.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    cases = all_cases()
    out = {"saved_at": now_iso(), "api_calls": 0}
    # C1 P の私的根拠（仮番号・向き）
    c1 = []
    for cid, case in cases.items():
        for p in case["public"]["persons"]:
            priv, info = p_private(case, p, ck / "ideal_images" / cid)
            c1.append({"case_id": cid, "person": p, "view_problems": info["view_problems"], "extraction_issues": info["extraction_issues"],
                       "orientation_status": info["orientation_status"], "tmp_map": info["tmp_map"],
                       "n_relations": len(priv["ideal_from_image"]["relations"]), "omitted_orientation_relations": len(info["omitted_orientation_relations"])})
    case = cases["s1_initial_partial"]
    priv_off, info_off = p_private(case, "A", ck / "ideal_images" / "s1_frontoff", front_off={"A_ideal_3"})
    c1_off = {"case_id": "s1_initial_partial", "person": "A", "front_marker_removed_for": "A_ideal_3 (the ideal bench at x=10, z=2)",
              "objects": priv_off["ideal_from_image"]["objects"], "orientation_status": info_off["orientation_status"],
              "omitted_orientation_relations": info_off["omitted_orientation_relations"], "view_problems": info_off["view_problems"],
              "legacy_p_side_image_yaw": info_off["legacy_p_side_image_yaw"],
              "undetected_not_passed_as_north": all("yaw_deg" not in o["orientation"] for o in priv_off["ideal_from_image"]["objects"]
                                                    if o["orientation"]["status"] != "observed"),
              "legacy_would_pass_0deg": any(x["front_status"] != "resolved" and x["yaw_deg_legacy_p_side_image"] == 0.0
                                            for x in info_off["legacy_p_side_image_yaw"])}
    out["C1_ideal_view"] = {"rows": c1, "front_off_variant": c1_off,
                            "pass": all(not r["view_problems"] for r in c1) and not c1_off["view_problems"] and c1_off["undetected_not_passed_as_north"]}
    # C2 私的条件: P の文と E の条件の対応、境界値
    c2, c2b = [], []
    for cid, case in cases.items():
        sp = R.build_scene_public(case)
        for p in case["public"]["persons"]:
            conds = case["private"][p]["conds"]
            desc = PB.conditions_desc(conds)
            c2 += [dict(r, case_id=cid) for r in PB.alignment_check(p, f"{p}-v1", conds, desc)]
            for c in conds:
                for b in PB.boundary_layouts(c, case.get("witness") or sp["initial_layout"], T12, POINTS):
                    got = PB.e_condition(c, b["layout"], T12, POINTS)
                    c2b.append({"case_id": cid, "person": p, "cond_id": c["cond_id"], "delta": b["delta"], "expected": b["expected_satisfied"],
                                "got": got["satisfied"], "value": got["value"], "match": got["satisfied"] == b["expected_satisfied"]})
    out["C2_condition_alignment"] = {"rows": c2, "boundary": c2b, "pass": all(r["match"] and r["person_match"] and r["version_match"] for r in c2)
                                     and all(r["match"] for r in c2b)}
    # C3 両立の見本・非両立の根拠（評価側だけ）
    c3 = {cid: compatibility(c) for cid, c in cases.items()}
    out["C3_compatibility"] = {"rows": c3, "pass": all((v["witness"] or {}).get("compatible", False) if cases[k].get("witness") else
                                                       bool(v["incompatibility"]) for k, v in c3.items())}
    # C4 実 API の分岐（偽 HTTP）で5場面を通す（既定の偽の本人役: 自分の条件を満たせば受容）
    rb = rehearsal(ck / "rehearsal", "base_all", "base", BASE_PLAN)
    res = rb["result"]
    out["C4_base_rehearsal"] = {"dialogues": [{k: s[k] for k in ("case_id", "end", "end_proposal_id", "rounds", "runner_end_equals_recomputed",
                                                                  "i_outcomes", "p_turn_status", "calls_logged")} for s in res["dialogues"]],
                                "payload_audit": res["payload_audit"]["totals"], "attempt_reconciliation": res["attempt_reconciliation"]["checks"],
                                "budget": res["budget"], "processes": rb["processes"]}
    out["C4_base_rehearsal"]["pass"] = (len(res["dialogues"]) == 5 and all(s["runner_end_equals_recomputed"] for s in res["dialogues"])
                                        and res["payload_audit"]["totals"]["pass"] and res["attempt_reconciliation"]["checks"]["all"])
    # C5 P・I の送信直前の本文（無送信）: 仮番号と公開 ID の区別
    bodies = []
    for s in res["dialogues"]:
        dd = rb["base"] / "dialogues" / s["case_id"]
        for r in R21._jsonl(dd / "user_role_and_evaluator_only" / "calls.jsonl"):
            if r.get("role") == "P" and r.get("attempt") == 1:
                inp = json.loads(r["request"]["messages"][1]["content"])
                iv = inp["private"]["ideal_from_image"]
                bodies.append({"case_id": s["case_id"], "person": inp["person_id"], "turn": r.get("turn"),
                               "ideal_ids": [o["tmp_id"] for o in iv["objects"]], "ideal_problems": PB.ideal_view_problems(iv),
                               "public_ids": sorted({o["id"] for o in inp["public"]["scene_public"]["initial_layout"]}),
                               "has_conditions_desc": bool(inp["private"]["conditions_desc"]),
                               "system_prompt_sha256": sha_text(r["request"]["messages"][0]["content"])})
        for r in R21._jsonl(dd / "support" / "calls.jsonl"):
            if r.get("role") == "I" and r.get("attempt") == 1:
                txt = r["request"]["messages"][1]["content"]
                bodies.append({"case_id": s["case_id"], "role": "I", "turn": r.get("turn"), "tmp_ids_in_I": ("\"i1\"" in txt or "tmp_id" in txt),
                               "system_prompt_sha256": sha_text(r["request"]["messages"][0]["content"])})
    out["C5_bodies"] = {"rows": bodies, "pass": all(not b.get("ideal_problems") and not b.get("tmp_ids_in_I") for b in bodies)
                        and all(b["system_prompt_sha256"] == sha_text(PB.P_PROMPT_DEV if b.get("role") != "I" else PB.I_PROMPT_DEV26) for b in bodies)}
    # C6 終了規則の場面
    c6 = []
    for name, sc in termination_scenarios().items():
        r = rehearsal(ck / "termination", name, "base", [sc["case"]], overrides=sc["ov"])
        s = r["result"]["dialogues"][0]
        got = {"end": s["end"], "end_proposal_id": s["end_proposal_id"], "rounds": s["rounds"]}
        for k in sc["expect"]:
            if k.startswith("r") and "_" in k and k[1].isdigit():
                rk, who = k.split("_", 1)
                if who == "old_rule_end":
                    got[k] = s["old_rule_by_round"][int(rk[1:]) - 1]["end_status"]
                else:
                    got[k] = _round_status(s, int(rk[1:]), who)
        c6.append({"scenario": name, "case": sc["case"], "expect": sc["expect"], "got": got, "match": all(got.get(k) == v for k, v in sc["expect"].items()),
                   "runner_end_equals_recomputed": s["runner_end_equals_recomputed"], "old_rule_by_round": s["old_rule_by_round"]})
    out["C6_termination"] = {"rows": c6, "pass": all(x["match"] and x["runner_end_equals_recomputed"] for x in c6)}
    # C7 中断と再開（2つ目の対話の途中で落とし、同じ承認・run ID で再開。落ちた対話は再実行しない）
    ri = rehearsal(ck / "interruption", "interrupt_resume", "base", BASE_PLAN[:3], procs=2,
                   crash_at={"after_p_turn:s2_shared_row:r1:A"})
    rr = ri["result"]
    out["C7_interruption"] = {"processes": ri["processes"], "dialogues": [(s["case_id"], s["end"], s.get("resumed_from_saved")) for s in rr["dialogues"]],
                              "interrupted": rr["interrupted"], "not_run": rr["not_run"], "attempt_reconciliation": rr["attempt_reconciliation"]["checks"],
                              "pass": (not ri["processes"][0]["completed"] and ri["processes"][1]["completed"]
                                       and [x["dialogue"] for x in rr["interrupted"]] == ["s2_shared_row"]
                                       and [s["case_id"] for s in rr["dialogues"]] == ["s1_initial_partial", "s3_role_split"]
                                       and rr["attempt_reconciliation"]["checks"]["all"])}
    # C8 3人版（A・B 受容、C 無回答 → 全員受容で終わらない／所有者・境界・E の除数）
    ov3 = {**{("s3c_role_split_three", "A", f"r{k}"): (lambda cur: _acts(("（偽）受け入れます", "accept", cur.get("proposal_id")))) for k in range(1, 5)},
           **{("s3c_role_split_three", "B", f"r{k}"): (lambda cur: _acts(("（偽）受け入れます", "accept", cur.get("proposal_id")))) for k in range(1, 5)},
           **{("s3c_role_split_three", "C", f"r{k}"): [] for k in range(1, 5)}}
    r3 = rehearsal(ck / "three", "three_C_noresp", "three", THREE_PLAN, overrides=ov3)
    s3 = r3["result"]["dialogues"][0]
    d3 = r3["base"] / "dialogues" / "s3c_role_split_three"
    snap3 = _load(d3 / "support" / "support_record.json")
    e3 = _load(d3 / "evaluator_only" / "e_scores.json")
    owners = sorted({w["owner"] for w in snap3["store"]["wishes"].values()})
    r3n = rehearsal(ck / "three", "three_default", "three", THREE_PLAN)
    out["C8_three_person"] = {"C_no_response": {"end": s3["end"], "rounds": s3["rounds"], "per_round_C": [_round_status(s3, k, "C") for k in range(1, s3["rounds"] + 1)],
                                                "record_owners": owners, "payload_audit": r3["result"]["payload_audit"]["totals"],
                                                "e_divisors": [r["ideal_pos_diff_divisor"] for r in e3["rows"]],
                                                "e_persons": sorted(e3["rows"][0]["per_person"])},
                              "default_fake": {k: r3n["result"]["dialogues"][0][k] for k in ("end", "end_proposal_id", "rounds", "runner_end_equals_recomputed")}}
    out["C8_three_person"]["pass"] = (s3["end"] == "round_limit" and owners == ["A", "B", "C"] and r3["result"]["payload_audit"]["totals"]["pass"]
                                      and all(x == 3 for x in out["C8_three_person"]["C_no_response"]["e_divisors"] if not isinstance(x, str))
                                      and out["C8_three_person"]["C_no_response"]["e_persons"] == ["A", "B", "C"] and s3["runner_end_equals_recomputed"])
    # C9 生成器の歯止め (c) の理由と効果（予行の全 G 入力で、歯止めあり／なしを比べる。公開由来の記録だけ）
    c9 = []
    for cid in BASE_PLAN:
        snap = _load(rb["base"] / "dialogues" / cid / "support" / "support_record.json")
        for io in snap["role_io"]:
            if io["role"] != "G":
                continue
            g = io["input"]
            row = {"case_id": cid, "proposal_id": g["proposal_id"], "based_on": g["based_on"]}
            for k, gd in (("without_guard", False), ("with_guard", True)):
                r = PB.numeric_generate_pilot(g, True, True, guard=gd)
                lay = r.get("layout")
                if lay:
                    ev = _row_eval(g, lay)
                    mv = PB.moved(lay, g["base_layout"])
                    row[k] = {"public_records_satisfied": sum(1 for x in ev["records"] if x["satisfied"]), "public_records": len(ev["records"]),
                              "unsatisfied": [x["id"] for x in ev["records"] if not x["satisfied"]],
                              "sum_move_m": round(sum(v["dist_m"] for v in mv.values()), 3), "sum_rot_deg": round(sum(v["dyaw_deg"] for v in mv.values()), 2),
                              "move_guard": {kk: vv for kk, vv in ((r.get("search_state") or {}).get("move_guard") or {}).items() if kk != "with_move_best_layout"}}
            row["guard_never_fewer"] = (row.get("with_guard") or {}).get("public_records_satisfied", 0) >= (row.get("without_guard") or {}).get("public_records_satisfied", 0)
            c9.append(row)
    jdump({"saved_at": now_iso(), "api_calls": 0, "gen_version": PB.GEN_PILOT_VERSION, "source": "G inputs of the free base rehearsal (fake P/I)",
           "rows": c9}, OUT / "quality" / "move_guard_reason.json")
    out["C9_move_guard"] = {"rows": c9, "pass": all(r["guard_never_fewer"] for r in c9)}
    out["frozen_state"] = frozen_state()
    out["elapsed_sec"] = round(time.time() - t0, 1)
    out["all_pass"] = all(v.get("pass") for k, v in out.items() if isinstance(v, dict) and "pass" in v)
    jdump(out, ck / "checks_summary.json")
    print(json.dumps({k: (v.get("pass") if isinstance(v, dict) and "pass" in v else None) for k, v in out.items() if isinstance(v, dict)} |
                     {"all_pass": out["all_pass"], "elapsed_sec": out["elapsed_sec"]}, ensure_ascii=False))


# ====================================================================== freeze（版の固定と再見積り）
def design_manifest():
    srcs = [BACK / "plaza_backend" / "consensus_b" / n for n in ("__init__.py", "pilot_b.py", "prompts_i.py", "stageb_rules.py", "edits_b.py",
                                                                    "images_b.py")] + [HERE / "spatial_step2_pub26.py"]
    deps = sorted((BACK / "plaza_backend" / "consensus_pub").glob("*.py")) + sorted((BACK / "plaza_backend" / "consensus").glob("*.py"))
    deps += [HERE / n for n in ("spatial_step2_pub.py", "spatial_step2_pub21.py", "spatial_step2_pub22.py", "spatial_step2_pub23.py",
                                "spatial_step2_pub24.py", "spatial_step2_pub25.py", "spatial_step2_pub_cases.py", "spatial_step2.py",
                                "spatial_step2_cases.py")]
    from plaza_backend.consensus import compromise as V1
    return {"manifest_version": "rg-pilot-design-manifest-v1", "scenes_sha256": sha(SCENES_PATH), "plan_sha256": sha(PLAN_PATH),
            "prompts_sha256": {"P": sha_text(PB.P_PROMPT_DEV), "I": sha_text(PB.I_PROMPT_DEV26)}, "versions": versions(),
            "model_cfg": dict(MODEL_CFG), "act_cap": ACT_CAP, "max_rounds": MAX_ROUNDS, "retry_rule": RETRY_RULE,
            "resume_rule": M23.RESUME_RULE["version"], "attempt_rule": M23.ATTEMPT_RULE["version"], "ledger_row_rule": M23.LEDGER_ROW_RULE["version"],
            "reservation_rule": IO.RESERVATION_RULE_VERSION, "termination": PB.TERM_VERSION, "rerun": "none",
            "schedule": {"base": BASE_PLAN, "three": THREE_PLAN}, "planned_calls": planned_calls(), "ledger_phase": REAL_PHASE,
            "gen_params_hash": V1.params_hash(V1.PARAMS),
            "e_scoring": {"conditions": PB.COND_VERSION, "ideal_diff": "ideal-diff-variable-count-dev-v0 (edits_b.score_vs_ideal)"},
            "source_sha256": {str(p.relative_to(BACK)): sha(p) for p in srcs},
            "dependency_sha256": {str(p.relative_to(BACK)): sha(p) for p in deps},
            "tracked_dependency_sha256": {str(p.relative_to(ROOT)): sha(p) for p in R21.tracked_dependency_files()}}


def current_design_sha256():
    if not MANIFEST_PATH.exists():
        return None
    return sha(MANIFEST_PATH) if canon(_load(MANIFEST_PATH)) == canon(design_manifest()) else None


def stage_a_rg_calibration():
    """段階Aの RG 2対話の実 usage と送信本文の推定から、推定の補正係数と役割別の平均出力を出す（見積りの典型値だけに使う）。"""
    rows = {"P": [], "I": []}
    for name in ("d3_partial_RG", "d4_hard_withdraw_RG"):
        dd = D3_RG.parent / name
        for f in (dd / "support" / "calls.jsonl", dd / "user_role_and_evaluator_only" / "calls.jsonl"):
            for r in R21._jsonl(f):
                if r.get("role") in rows and r.get("status") == "received" and r.get("usage"):
                    rows[r["role"]].append((r["est_input_tokens"], r["usage"]["input"], r["usage"]["output"]))
    out = {}
    for k, v in rows.items():
        out[k] = {"n": len(v), "est_over_actual_input": round(sum(a for a, _, _ in v) / sum(b for _, b, _ in v), 4),
                  "mean_actual_input": round(sum(b for _, b, _ in v) / len(v), 1), "mean_output": round(sum(c for _, _, c in v) / len(v), 1)}
    return out


def cmd_freeze(_a=None):
    assert os.environ.get("PLAZA_API_DISABLED") == "1"
    summ = _load(OUT / "checks" / "checks_summary.json")
    if not summ.get("all_pass"):
        raise SystemExit("free checks did not all pass; not freezing")
    man = design_manifest()
    jdump(man, MANIFEST_PATH)
    cal = stage_a_rg_calibration()
    base = OUT / "checks" / "rehearsal" / "base_all"
    ub = {"P": [], "I": []}
    est = {"P": [], "I": []}
    for f in sorted(base.rglob("calls.jsonl")):
        for r in R21._jsonl(f):
            if r.get("role") in ub and r.get("attempt") == 1 and r.get("request"):
                ub[r["role"]].append(IO.input_token_upper_bound(r["request"]))
                est[r["role"]].append(IO.estimate_input_tokens(r["request"]))
    price = {"input": 2.0, "output": 10.0}
    pc = planned_calls()

    def cost(i, o):
        return (i * price["input"] + o * price["output"]) / 1e6
    typ = {}
    for frame in ("base", "three"):
        n_p = 2 if frame == "base" else 3
        nd = pc[frame]["dialogues"]
        sc = {}
        for rounds in (1, 2, 4):
            p_calls = n_p * (1 + rounds) * nd
            i_calls = round(p_calls * 1.2)
            p_in = (sum(est["P"]) / len(est["P"])) / cal["P"]["est_over_actual_input"] + 150 * rounds
            i_in = (sum(est["I"]) / len(est["I"])) / cal["I"]["est_over_actual_input"]
            sc[f"{rounds}_rounds"] = {"P_calls": p_calls, "I_calls": i_calls,
                                      "usd": round(p_calls * cost(p_in, cal["P"]["mean_output"]) + i_calls * cost(i_in, cal["I"]["mean_output"]), 4)}
        worst_attempt = {"P": cost(max(ub["P"]) + 2000, 1000), "I": cost(max(ub["I"]) + 1000, 1000)}
        upper = round(2 * pc[frame]["P_logical_calls_max"] * worst_attempt["P"] + 2 * pc[frame]["I_logical_calls_max"] * worst_attempt["I"], 2)
        typ[frame] = {"typical_by_rounds": sc, "upper_all_attempts_at_reservation_bound_usd": upper,
                      "attempts_max": pc[frame]["attempts_max"], "output_tokens_max": pc[frame]["output_tokens_max"]}
    estimate = {"saved_at": now_iso(), "design_sha256": sha(MANIFEST_PATH), "price_per_1m": price, "planned_calls": pc,
                "rehearsal_body_tokens": {k: {"upper_bound_max": max(v), "upper_bound_mean": round(sum(v) / len(v)), "estimate_mean": round(sum(est[k]) / len(est[k]))}
                                          for k, v in ub.items()},
                "stage_a_rg_calibration": cal, "by_frame": typ,
                "notes": ["typical: bodies of the free rehearsal (fake utterances are shorter than real ones; +150 tokens per round for P history) "
                          "calibrated by stage A RG actual usage; I calls = 1.2 x P calls (stage A RG ratio 11/10)",
                          "upper: every planned attempt at its reservation bound (UTF-8 bytes of the body + growth allowance) with 1000 output tokens; "
                          "this is above the approved stop caps, which stop sending before they are exceeded",
                          "reservation at run time uses the actual request body (bytes-upper-bound-v1); actual usage settles it"]}
    jdump(estimate, PROTO / "pilot_estimate.json")
    print(json.dumps({"design_sha256": sha(MANIFEST_PATH), "typical": {f: v["typical_by_rounds"] for f, v in typ.items()},
                      "bodies": estimate["rehearsal_body_tokens"]}, ensure_ascii=False))


# ====================================================================== real（承認済みの枠だけ）
def cmd_real(a):
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    design = current_design_sha256()
    if design is None:
        raise SystemExit("not approved: the pilot design manifest is missing or differs from the current files")
    cfg = load_config()
    ledger = Ledger(ledger_path(cfg), cfg["api"])
    try:
        res = run_real(OUT / "pilot_real" / a.run_id, a.approval, a.run_id, design, ledger, a.frame, resume=a.resume)
    except IO.NotApproved as e:
        raise SystemExit(f"not approved: {e}")
    print(json.dumps({k: res[k] for k in ("run_id", "frame", "ledger_records_for_run", "budget", "elapsed_sec")} |
                     {"ends": [(s["case_id"], s["end"], s["rounds"]) for s in res["dialogues"]], "not_run": res["not_run"],
                      "payload_audit_pass": res["payload_audit"]["totals"]["pass"]}, ensure_ascii=False))


# ====================================================================== main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--frame", default="base")
    ap.add_argument("--approval")
    ap.add_argument("--run-id")
    ap.add_argument("--run-id3")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    fn = {"quality": cmd_quality}.get(a.cmd) or globals().get("cmd_" + a.cmd)
    if fn is None:
        raise SystemExit(f"unknown command {a.cmd}")
    fn(a)


if __name__ == "__main__":
    main()
