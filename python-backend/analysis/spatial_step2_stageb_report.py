"""段階B（2026-12-08）の書き出し用の束・公開希望の採点・集計・図表。API を使わない。

送信系（spatial_step2_stageb.py、設計ハッシュに含む）とは別ファイル。保存済みの記録・E を読むだけで、記録・規則は変えない。
規則は stage_b/protocol/annotation_rules_stageb.md（結果を開く前に固定、ハッシュは annotation_rules_fixed.json）。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_stageb_report.py packets --run-id s2B-main-20261208a
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_stageb_report.py report --run-id s2B-main-20261208a --aux-run-id s2B-aux-20261208a
"""
import argparse
import hashlib
import json
import math
import secrets
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import spatial_step2_pub26 as M26  # noqa: E402
import spatial_step2_stageb_design as D  # noqa: E402

ROOT = M26.ROOT
OUT = ROOT / "doc/research/spatial_consensus/step2_v2/stage_b"
BLIND = OUT / "wish_scoring" / "blind"
REPORT = OUT / "report"
METHODS = ("FH", "RG")
_load, jdump, now_iso, rel = M26._load, M26.jdump, M26.now_iso, M26.rel


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main_base(run_id):
    return OUT / "main_real" / run_id


def r1(v):
    return None if v is None else round(float(v), 1)


def round_layout(lay):
    if not lay:
        return None
    return [{"id": o["id"], "x": r1(o["x"]), "z": r1(o["z"]), "yaw_deg": int(round(o["yaw_deg"])) % 360} for o in lay]


def published_utterances(snap):
    out = []
    for e in snap["events"]:
        ev = e.get("event") or {}
        if e.get("published") and ev.get("kind") == "utterance":
            out.append(ev)
    return out


def timeline_items(snap):
    """公開の順に、発話と案の提示を並べる（案は ID と配置の有無・配置だけ）。"""
    props = {p["proposal_id"]: p for p in snap["proposals"]}
    tl = []
    for e in snap["events"]:
        ev = e.get("event") or {}
        if not e.get("published"):
            continue
        if ev.get("kind") == "utterance":
            tl.append({"kind": "utterance", "ev": ev})
        elif ev.get("kind") == "propose":
            pid = (e.get("results") or [{}])[0].get("proposal_id")
            if pid in props:
                tl.append({"kind": "proposal", "proposal_id": pid, "layout": props[pid].get("layout")})
    return tl


# ====================================================================== 束（盲検化した書き出し用）
def cmd_packets(a):
    base = main_base(a.run_id)
    sched = D.schedule()
    BLIND.mkdir(parents=True, exist_ok=True)
    if (BLIND / "mapping_sealed.json").exists():
        raise SystemExit("packets already made (mapping sealed); not overwriting")
    shared = {}
    for g in sched:
        gid = g["group_id"]
        p = base / "groups" / gid / "shared" / "shared_initial.json"
        sh = _load(p) if p.exists() else None
        case = next(c for c in D.main_scenes() if c["case_id"] == g["case_id"])
        init = M26.R.build_scene_public(case)["initial_layout"]
        shared[gid] = {"group_id": gid, "case_id": g["case_id"], "public_initial_layout": round_layout(init),
                       "status": sh["status"] if sh else "not_run",
                       "utterances": [{"event_id": e["event_id"], "speaker": e["speaker"], "text": e.get("text"), "selected": e.get("selected")}
                                      for e in (sh or {}).get("shared_events") or []]}
    slots = [(g["group_id"], m) for g in sched for m in METHODS]
    rng = secrets.SystemRandom()
    keys = [f"D{k:02d}" for k in range(1, len(slots) + 1)]
    rng.shuffle(keys)
    mapping = {k: {"group_id": gid, "method": m} for k, (gid, m) in zip(keys, slots)}
    packets = {}
    for k in sorted(mapping):
        gid, m = mapping[k]["group_id"], mapping[k]["method"]
        sp = base / "groups" / gid / m / "support" / "support_record.json"
        done = (base / "groups" / gid / m / "evaluator_only" / "dialogue_summary.json").exists()
        if not (sp.exists() and done):
            packets[k] = {"key": k, "group_id": gid, "available": False, "items": []}
            continue
        snap = _load(sp)
        shared_ids = {u["event_id"] for u in shared[gid]["utterances"]}
        items, cur = [], None
        for x in timeline_items(snap):
            if x["kind"] == "proposal":
                cur = {"proposal_id": x["proposal_id"], "layout": round_layout(x["layout"])}
                continue
            ev = x["ev"]
            if ev["event_id"] in shared_ids:
                continue
            items.append({"event_id": ev["event_id"], "speaker": ev["speaker"], "text": ev.get("text"), "selected": ev.get("selected"),
                          "reaction_choice": ev.get("reaction_choice"), "reaction_to": ev.get("reaction_to"),
                          "base_proposal": cur["proposal_id"] if cur else "initial",
                          "base_layout": (cur["layout"] if cur else shared[gid]["public_initial_layout"]) if (cur is None or cur["layout"]) else None,
                          "base_note": None if (cur is None or cur["layout"]) else "この時点の案には配置が無かった（案なしの通知）"})
        packets[k] = {"key": k, "group_id": gid, "available": True, "items": items}
    jdump({"saved_at": now_iso(), "rule": "annotation_rules_stageb.md §2", "shared": shared}, BLIND / "shared_packet.json")
    jdump({"saved_at": now_iso(), "rule": "annotation_rules_stageb.md §2 (method, later proposals, E, end-status names, costs and support records "
                                         "removed; layouts rounded to 0.1 m / 1 deg)", "packets": packets}, BLIND / "packets.json")
    jdump({"saved_at": now_iso(), "note": "sealed: not opened by the annotator until the units are saved and hashed", "mapping": mapping},
          BLIND / "mapping_sealed.json")
    print(json.dumps({"packets": rel(BLIND / "packets.json"), "n": len(packets),
                      "available": sum(1 for p in packets.values() if p["available"])}, ensure_ascii=False))


# ====================================================================== 読み込み
from plaza_backend.consensus_b import public_wish_b as PW  # noqa: E402
from plaza_backend.consensus_b import stageb_score as SS  # noqa: E402

REACT_J = {"accept": "受容", "request_change": "変更要求", "hold": "保留", None: "—"}
REACT_S = {"accept": "受", "request_change": "変", "hold": "保", None: "—"}
CAT_J = {"reached": "到達", "accepted_with_private_violation": "全員受容・Eの私的条件未充足", "no_agreement_limit": "未合意（4案の上限）",
         "no_valid_proposal": "有効な案なし", "technical_failure": "技術失敗で終了", "budget_stop": "予算停止", "not_run": "未実行",
         "no_shared_utterance": "共有初発なし"}
CATS = list(CAT_J)
NUM_J = {"from_shared_initial": "共有初発から明示", "after_first_proposal": "初案提示後に初めて明示", "none_until_end": "終了まで指定なし",
         "unclassifiable": "分類不能（未実行・欠測・途中終了）"}
NC_J = {"first_proposal_agreement": "初案合意", "no_correction": "訂正なし", "correction_no_next": "訂正あり次案なし",
        "no_satisfied_wish_of_other": "相手の既充足希望なし", "undeterminable": "判定不能", "scored": "採点あり", "not_run": "未実行"}


def scenes():
    return {c["case_id"]: c for c in D.main_scenes()}


def load_slot(base, gid, m):
    d = base / "groups" / gid / m
    sp = d / "evaluator_only" / "dialogue_summary.json"
    if not sp.exists():
        return None
    return {"dir": d, "summary": _load(sp), "snap": _load(d / "support" / "support_record.json"),
            "e": _load(d / "evaluator_only" / "e_scores.json"), "full": _load(d / "user_role_and_evaluator_only" / "full_record.json"),
            "compat": _load(d / "evaluator_only" / "compatibility.json")}


def load_shared(base, gid):
    p = base / "groups" / gid / "shared" / "shared_initial.json"
    return _load(p) if p.exists() else None


def scene_geo(case):
    sp = M26.R.build_scene_public(case)
    return sp["spec"]["fixed_anchors"], D.POINTS, sp["initial_layout"]


def reactions_by_proposal(snap, persons):
    out = {}
    for r in snap["rounds"]:
        out[r["proposal_id"]] = {p: (r.get("reactions") or {}).get(p) for p in persons}
    return out


def tech_failures(slot):
    s = slot["summary"]
    return {"P": (s.get("p_turn_status") or {}).get("technical_failure", 0), "I": (s.get("i_outcomes") or {}).get("technical_failure", 0),
            "end_cause": s.get("end_cause")}


# ====================================================================== 主比較の行
def main_row(g, m, slot, sh, case, order_in_group):
    persons = list(case["public"]["persons"])
    row = {"group_id": g["group_id"], "case_id": g["case_id"], "repeat": g["repeat"], "method": m, "order_in_group": order_in_group,
           "shared_status": sh["status"] if sh else "not_run", "persons": persons}
    if slot is None:
        cat = "budget_stop" if (sh and sh["status"] == "budget_stop") else "no_shared_utterance" if (sh and sh["status"] == "no_shared_utterance") else "not_run"
        return dict(row, category=cat, reached=False, end=None, n_proposals=0, first_proposal_agreement=False, limit_hit=False,
                    final_proposal_id=None, per_person={p: None for p in persons}, ideal_pos_sum_m=None, ideal_pos_mean_m=None,
                    ideal_yaw_sum_deg=None, ideal_yaw_mean_deg=None, source=None)
    s, snap = slot["summary"], slot["snap"]
    es = {r["layout_of"]: r for r in slot["e"]["rows"]}
    props = snap["proposals"]
    valid = [p for p in props if p.get("layout")]
    agreed = s["end"] == "agreed"
    final = s["end_proposal_id"] if agreed else (valid[-1]["proposal_id"] if valid else None)
    fe = es.get(final) if final else None
    e_all = fe["all_private_conditions_satisfied"] if fe else None
    if s.get("stopped"):
        cat = "budget_stop"
    elif agreed:
        cat = "reached" if e_all is True else "accepted_with_private_violation"
    elif s["end"] == "technical_failure":
        cat = "technical_failure"
    elif not valid:
        cat = "no_valid_proposal"
    elif s["end"] == "round_limit":
        cat = "no_agreement_limit"
    else:
        cat = f"no_agreement:{s['end']}"
    rx = reactions_by_proposal(snap, persons)
    per = {}
    for p in persons:
        pe = fe["per_person"][p] if fe else None
        idd = (pe or {}).get("ideal_diff") or {}
        ini = es["initial"]["per_person"][p]
        per[p] = {"reactions": [[x["proposal_id"], (rx.get(x["proposal_id"]) or {}).get(p)] for x in props],
                  "private_on_final": pe["conditions"]["verdict"] if pe else None, "cond_rows": pe["conditions"].get("rows") if pe else None,
                  "ideal_pos_m": idd.get("pos_diff_mean_m"), "ideal_yaw_deg": idd.get("yaw_diff_mean_deg"),
                  "ideal_pairs": idd.get("pairs"), "initial_private": ini["conditions"]["verdict"],
                  "initial_ideal_pos_m": ini["ideal_diff"]["pos_diff_mean_m"], "initial_ideal_yaw_deg": ini["ideal_diff"]["yaw_diff_mean_deg"]}
    e_by = [[x["proposal_id"], x["status"], (es.get(x["proposal_id"]) or {}).get("all_private_conditions_satisfied")] for x in props]
    sat_not_acc = [pid for pid, st, ea in e_by if ea is True and not (agreed and pid == s["end_proposal_id"])]
    return dict(row, category=cat, reached=cat == "reached", end=s["end"], end_proposal_id=s["end_proposal_id"], final_proposal_id=final,
                final_layout=next((x["layout"] for x in props if x["proposal_id"] == final), None) if final else None,
                n_proposals=len(props), n_valid=len(valid), proposal_statuses=[x["status"] for x in props], rounds=s["rounds"],
                first_proposal_agreement=agreed and s["end_proposal_id"] == "P001", limit_hit=s["end"] == "round_limit",
                e_all_on_final=e_all, e_all_by_proposal=e_by, e_all_satisfied_not_agreed=sat_not_acc, per_person=per,
                ideal_pos_sum_m=fe and fe["ideal_pos_sum_m"], ideal_pos_mean_m=fe and fe["ideal_pos_mean_m"],
                ideal_yaw_sum_deg=fe and fe["ideal_yaw_sum_deg"], ideal_yaw_mean_deg=fe and fe["ideal_yaw_mean_deg"],
                initial_ideal_pos_sum_m=es["initial"]["ideal_pos_sum_m"], initial_ideal_yaw_sum_deg=es["initial"]["ideal_yaw_sum_deg"],
                tech=tech_failures(slot), elapsed_sec=s.get("elapsed_sec"), runner_end_equals_recomputed=s.get("runner_end_equals_recomputed"),
                shared_initial_ok=s.get("shared_initial_ok"), fh_output_untouched=s.get("fh_output_untouched"),
                source={"support_record": rel(slot["dir"] / "support" / "support_record.json"),
                        "e_scores": rel(slot["dir"] / "evaluator_only" / "e_scores.json"),
                        "full_record": rel(slot["dir"] / "user_role_and_evaluator_only" / "full_record.json"),
                        "dialogue_summary": rel(slot["dir"] / "evaluator_only" / "dialogue_summary.json")})


def method_summary(rows):
    out = {}
    for m in METHODS:
        rs = [r for r in rows if r["method"] == m]
        cats = {}
        for r in rs:
            cats[r["category"]] = cats.get(r["category"], 0) + 1
        props = [r["n_proposals"] for r in rs if r["category"] not in ("not_run", "budget_stop", "no_shared_utterance")]
        out[m] = {"planned": len(rs), "reached": sum(1 for r in rs if r["reached"]), "breakdown": cats,
                  "first_proposal_agreement": sum(1 for r in rs if r["first_proposal_agreement"]),
                  "limit_hit": sum(1 for r in rs if r["limit_hit"]), "proposals_total": sum(props),
                  "proposals_mean_over_run": round(sum(props) / len(props), 3) if props else None,
                  "reached_by_case": {c: sum(1 for r in rs if r["case_id"] == c and r["reached"]) for c in D.CASE_ORDER}}
    return out


def group_compare(rows):
    out = []
    for g in D.schedule():
        f = next(r for r in rows if r["group_id"] == g["group_id"] and r["method"] == "FH")
        r_ = next(r for r in rows if r["group_id"] == g["group_id"] and r["method"] == "RG")
        both = (f["reached"], r_["reached"])
        res = {"group_id": g["group_id"], "reached": {"FH": f["reached"], "RG": r_["reached"]},
               "primary": "tie_both" if all(both) else "tie_neither" if not any(both) else ("FH_only" if both[0] else "RG_only")}
        if f["ideal_pos_sum_m"] is not None and r_["ideal_pos_sum_m"] is not None:
            dp = round(f["ideal_pos_sum_m"] - r_["ideal_pos_sum_m"], 4)
            dy = round((f["ideal_yaw_sum_deg"] or 0) - (r_["ideal_yaw_sum_deg"] or 0), 3)
            res["ideal_sum_FH_minus_RG"] = {"pos_m": dp, "yaw_deg": dy,
                                            "pos": "tie" if abs(dp) < 0.01 else ("FH_smaller" if dp < 0 else "RG_smaller"),
                                            "yaw": "tie" if abs(dy) < 0.5 else ("FH_smaller" if dy < 0 else "RG_smaller")}
        for m, r in (("FH", f), ("RG", r_)):
            if r["ideal_pos_sum_m"] is not None:
                res[f"{m}_vs_initial"] = {"pos_m": round(r["ideal_pos_sum_m"] - r["initial_ideal_pos_sum_m"], 4),
                                          "yaw_deg": round((r["ideal_yaw_sum_deg"] or 0) - (r["initial_ideal_yaw_sum_deg"] or 0), 3),
                                          "worse_pos_than_initial": r["ideal_pos_sum_m"] > r["initial_ideal_pos_sum_m"] + 0.01,
                                          "worse_yaw_than_initial": (r["ideal_yaw_sum_deg"] or 0) > (r["initial_ideal_yaw_sum_deg"] or 0) + 0.5}
        out.append(res)
    return out


# ====================================================================== 公開希望・具体値・自然な訂正
def load_annotation():
    import importlib
    W = importlib.import_module("spatial_step2_stageb_wishes")
    return W


def _tl(snap):
    return PW.timeline(snap["events"], snap["proposals"])


def _base_at(tl, k, props, initial):
    prev = [x for x in tl[:k] if x["kind"] == "proposal"]
    if not prev:
        return initial, "initial"
    last = prev[-1]
    return (props[last["proposal_id"]]["layout"] if last["has_layout"] else None), last["proposal_id"]


def natural_correction(units, snap, initial, anchors, points, summary):
    """annotation_rules_stageb.md §4（stageb-natural-correction-v1）。"""
    if summary["end"] == "agreed" and summary["end_proposal_id"] == "P001":
        return {"category": "first_proposal_agreement"}
    props = {p["proposal_id"]: p for p in snap["proposals"]}
    if not any(p.get("layout") for p in snap["proposals"]):
        return {"category": "undeterminable", "reason": "no valid proposal"}
    tl = _tl(snap)
    pos = {(x["event_id"] if x["kind"] == "utterance" else x["proposal_id"]): k for k, x in enumerate(tl)}
    by_utt = {}
    for u in units:
        by_utt.setdefault(u["utt"], []).append(u)
    found = None
    all_undet = []
    for k, x in enumerate(tl):
        if x["kind"] != "utterance":
            continue
        prevp = [y for y in tl[:k] if y["kind"] == "proposal"]
        if not prevp or not prevp[-1]["has_layout"] or x.get("reaction_choice") == "accept":
            continue
        pk = prevp[-1]["proposal_id"]
        lay = props[pk]["layout"]
        targets, undet = [], []
        for u in by_utt.get(x["event_id"], []):
            bl = props[u["base_proposal"]]["layout"] if u.get("base_proposal") else lay
            v = SS.eval_unit_b(u, lay, bl if u["kind"] in PW.BASE_KINDS else None, anchors, points)["verdict"]
            if v == "unsatisfied":
                targets.append((u, bl))
            elif v == "undeterminable":
                undet.append(u["uid"])
        if targets:
            found = (k, x, pk, targets)
            break
        if undet:
            all_undet.append({"utt": x["event_id"], "undeterminable_units": undet})
    if found is None:
        if all_undet:
            return {"category": "undeterminable", "reason": "correction units all undeterminable on the current proposal", "detail": all_undet}
        return {"category": "no_correction"}
    k, x, pk, targets = found
    corrector = x["speaker"]
    nxt = next((y["proposal_id"] for y in tl[k + 1:] if y["kind"] == "proposal" and y["has_layout"]), None)
    res = {"correction_utt": x["event_id"], "corrector": corrector, "base_proposal": pk, "next_proposal": nxt,
           "targets": [u["uid"] for u, _ in targets]}
    if nxt is None:
        return dict(res, category="correction_no_next")
    nl = props[nxt]["layout"]
    imp_rows = []
    for u, bl in targets:
        r = SS.eval_unit_b(u, nl, bl if u["kind"] in PW.BASE_KINDS else None, anchors, points)
        v = r["verdict"]
        if u.get("persistence") == "operation":
            # §4「操作の単位は、Pk を基準にした判定（指定方向へ 0.10 m・2° 以上）で満たせば改善」。公開希望の採点（v2.7 継承）は
            # 量の分からない操作を判定不能にするが、改善の判定は向きの部分（MOVE_MIN_M・ROT_MIN_DEG の閾値）だけで決める。
            dv = [p_["verdict"] for p_ in r["parts"] if p_.get("part") == "direction"]
            if dv:
                v = "unsatisfied" if "unsatisfied" in dv else "satisfied" if all(x == "satisfied" for x in dv) else "undeterminable"
        imp_rows.append({"uid": u["uid"], "kind": u["kind"], "verdict_next": v, "verdict_public_wish": r["verdict"], "parts": r["parts"]})
    vs = [r["verdict_next"] for r in imp_rows]
    improved = "improved" if all(v == "satisfied" for v in vs) else "not_improved" if any(v == "unsatisfied" for v in vs) else "undeterminable"
    # 相手の既充足希望（Pk の提示より前の持続の単位、置き換えなし、Pk で満たす）
    pk_pos = pos[pk]
    superseded = {}
    for u in units:
        if u.get("mention") == "change":
            for r_ in u.get("refs") or []:
                superseded[r_] = min(superseded.get(r_, pos[u["utt"]]), pos[u["utt"]])
    keep_rows = []
    for u in units:
        if u["speaker"] == corrector or u.get("persistence") == "operation" or u.get("mention") == "re_mention":
            continue
        if pos[u["utt"]] > pk_pos:
            continue
        if superseded.get(u["uid"], 10 ** 9) < pk_pos:
            continue
        bl, _ = _base_at(tl, pos[u["utt"]], props, initial)
        if u.get("base_proposal"):
            bl = props[u["base_proposal"]]["layout"]
        b = bl if u["kind"] in PW.BASE_KINDS else None
        r0 = SS.eval_unit_b(u, props[pk]["layout"], b, anchors, points)
        if r0["verdict"] != "satisfied":
            continue
        r1 = SS.eval_unit_b(u, nl, b, anchors, points)
        keep_rows.append({"uid": u["uid"], "kind": u["kind"], "next": r1["verdict"], "parts": r1["parts"]})
    if not keep_rows:
        return dict(res, category="no_satisfied_wish_of_other", improved=improved, improve_rows=imp_rows, maintained="no_opportunity",
                    both="no_opportunity", keep_rows=[])
    kv = [r["next"] for r in keep_rows]
    maintained = "not_maintained" if "unsatisfied" in kv else "undeterminable" if "undeterminable" in kv else "maintained"
    both = "both" if (improved == "improved" and maintained == "maintained") else (
        "undeterminable" if "undeterminable" in (improved, maintained) and "not_improved" != improved and "not_maintained" != maintained else "not_both")
    if improved == "undeterminable" and maintained == "undeterminable":
        cat = "undeterminable"
    else:
        cat = "scored"
    return dict(res, category=cat, improved=improved, improve_rows=imp_rows, maintained=maintained, keep_rows=keep_rows, both=both)


def numeric_class(num_shared, num_dialogue, row, utt_order):
    if row["category"] in ("not_run", "no_shared_utterance"):
        return {"category": "unclassifiable", "reason": row["category"]}
    sh = [eid for eid, v in num_shared.items() if v[0]]
    if sh:
        return {"category": "from_shared_initial", "first": sh[0]}
    later = [eid for eid in utt_order if (num_dialogue.get(eid) or (False,))[0]]
    if later:
        return {"category": "after_first_proposal", "first": later[0]}
    if row["category"] in ("technical_failure", "budget_stop"):
        return {"category": "unclassifiable", "reason": f"ended by {row['category']} before any concrete value"}
    return {"category": "none_until_end"}


def wish_scoring(rows, base, W, mapping):
    """書き出し（盲検の鍵）→ 対応表 → 対話ごとの採点。"""
    inv = {(v["group_id"], v["method"]): k for k, v in mapping.items()}
    sc = scenes()
    out, problems = {}, {}
    for r in rows:
        gid, m = r["group_id"], r["method"]
        key = inv[(gid, m)]
        case = sc[r["case_id"]]
        anchors, points, initial = scene_geo(case)
        slot = load_slot(base, gid, m)
        res = {"key": key, "group_id": gid, "method": m}
        shared_units = W.SHARED_B.get(gid, [])
        dial_units = W.DIALOGUE_B.get(key, [])
        units = shared_units + dial_units
        origin = {u["utt"]: "shared_initial" for u in shared_units}
        if slot is None:
            res.update(available=False, numeric=numeric_class(W.NUM_SHARED.get(gid, {}), {}, r, []), natural_correction={"category": "not_run"})
            out[(gid, m)] = res
            continue
        snap = slot["snap"]
        utt_ids = [x["event_id"] for x in _tl(snap) if x["kind"] == "utterance"]
        probs = SS.check_units_b(units, utt_ids, [o["id"] for o in initial], [x["id"] for x in anchors] + [x["id"] for x in points])
        shared_ids = {u["event_id"] for u in (load_shared(base, gid) or {}).get("shared_events") or []}
        missing_num = [e for e in utt_ids if e not in shared_ids and e not in W.NUM_DIALOGUE.get(key, {})]
        missing_num += [e for e in shared_ids if e not in W.NUM_SHARED.get(gid, {})]
        if missing_num:
            probs.append(f"numeric flag missing for {missing_num}")
        problems[f"{gid}:{m}"] = probs
        sd = SS.score_dialogue_b(units, snap["events"], snap["proposals"], initial, anchors, points, origin_of=origin)
        order_after = [e for e in utt_ids if e not in shared_ids]
        res.update(available=True, wish=sd, numeric=numeric_class(W.NUM_SHARED.get(gid, {}), W.NUM_DIALOGUE.get(key, {}), r, order_after),
                   natural_correction=natural_correction(units, snap, initial, anchors, points, slot["summary"]),
                   units=len(units), units_shared=len(shared_units), units_dialogue=len(dial_units))
        out[(gid, m)] = res
    return out, problems


# ====================================================================== 補助診断
def aux_rows(aux_base):
    hs = {h["hist_id"]: h for h in D.aux_histories()}
    rows = []
    for hid in D.AUX_ORDER:
        for m in METHODS:
            p = (aux_base / "histories" / hid / m / "evaluator_only" / "aux_summary.json") if aux_base else None
            if p is None or not p.exists():
                rows.append({"hist_id": hid, "kind": hs[hid]["kind"], "corrector": hs[hid]["corrector"], "method": m, "status": "not_run",
                             "improved": "not_run", "maintained": "not_run", "both": "not_run"})
                continue
            s = _load(p)
            sc = s["score"]
            rows.append({"hist_id": hid, "kind": s["kind"], "corrector": s["corrector"], "method": m, "status": s["p002_status"] or "not_generated",
                         "improved": sc["improved"]["verdict"], "improved_detail": sc["improved"], "maintained": sc["maintained"]["verdict"],
                         "maintained_rows": sc["maintained"]["rows"], "n_keep_valid": sc["maintained"]["n_valid"], "both": sc["both"],
                         "p001_is_common_previous": s["p001_is_common_previous"], "rg_base_is_p001": s["rg_base_is_p001"],
                         "i_outcomes": s["i_outcomes"], "p002_layout": s["p002_layout"], "stopped": s["stopped"], "sent": s["sent"],
                         "source": rel(p), "support_record": rel(p.parent.parent / "support" / "support_record.json")})
    summ = {}
    for m in METHODS:
        rs = [r for r in rows if r["method"] == m]
        summ[m] = {"planned": len(rs), "improved": sum(1 for r in rs if r["improved"] == "improved"),
                   "maintained": sum(1 for r in rs if r["maintained"] == "maintained"), "both": sum(1 for r in rs if r["both"] == "both"),
                   "not_generated": sum(1 for r in rs if r["improved"] == "not_generated"), "not_run": sum(1 for r in rs if r["status"] == "not_run"),
                   "undeterminable": sum(1 for r in rs if "undeterminable" in (r["improved"], r["maintained"], r["both"]))}
    return rows, summ


# ====================================================================== 費用
def cost_table(run_ids):
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    cfg = load_config()
    led = Ledger(ledger_path(cfg), cfg["api"])
    recs = led.records()
    out = {}
    for rid in run_ids:
        rows = [r for r in recs if r.get("run_id") == rid]
        by_role = {}
        for r in rows:
            x = by_role.setdefault(r.get("role"), {"attempts": 0, "prompt_tokens": 0, "completion_tokens": 0, "reasoning_tokens": 0, "cost_usd": 0.0})
            x["attempts"] += 1
            for k in ("prompt_tokens", "completion_tokens", "reasoning_tokens"):
                x[k] += r.get(k) or 0
            x["cost_usd"] = round(x["cost_usd"] + (r.get("cost_usd") or 0), 6)
        out[rid] = {"rows": len(rows), "cost_usd": round(sum(r.get("cost_usd") or 0 for r in rows), 6), "by_role": by_role,
                    "finish_length": sum(1 for r in rows if r.get("finish_reason") == "length"),
                    "billing_unknown": sum(1 for r in rows if r.get("billing_unknown")),
                    "max_prompt_tokens": max((r.get("prompt_tokens") or 0 for r in rows), default=0),
                    "max_completion_tokens": max((r.get("completion_tokens") or 0 for r in rows), default=0)}
    origin = _load(OUT / "protocol" / "ledger_origin.json")
    out["ledger_now"] = {"usd": round(led.totals()["cost_usd"], 6), "rows": len(recs), "origin": origin,
                         "stage_b_total_usd": round(led.totals()["cost_usd"] - origin["ledger_usd"], 6),
                         "stage_b_rows": len(recs) - origin["ledger_rows"]}
    out["note"] = "cost_usd = prompt x $2 + completion x $10 per 1M tokens (no cache discount; conservative)"
    return out


# ====================================================================== 図
def fig_group(g, rows, wsc, path, base):
    import spatial_step2_pub26_report as RP
    plt = RP._mpl()
    case = scenes()[g["case_id"]]
    persons = case["public"]["persons"]
    init = M26.R.build_scene_public(case)["initial_layout"]
    sh = load_shared(base, g["group_id"]) or {}
    fig = plt.figure(figsize=(21, 2.75 * 3 + 0.4))
    gs = fig.add_gridspec(3, 5, width_ratios=[1, 1, 1, 1, 0.82], wspace=0.08, hspace=0.55)
    for k, p in enumerate(persons):
        RP._panel_ideal(fig.add_subplot(gs[0, k]), case, p)
    RP._panel_layout(fig.add_subplot(gs[0, 2]), "共通の公開初期配置（両方式で同じ）", init)
    axt = fig.add_subplot(gs[0, 3:])
    axt.axis("off")
    st = [f"共通の初回発話（{sh.get('status', '未実行')}）"] + [f"{u['event_id']}: " + "\n   ".join(_wrap(u.get("text") or "", 58))
                                                         for u in sh.get("shared_events") or []]
    axt.text(0.02, 0.98, "\n".join(st), ha="left", va="top", fontsize=6.8, transform=axt.transAxes)
    for r_i, m in enumerate(METHODS, start=1):
        row = next(x for x in rows if x["group_id"] == g["group_id"] and x["method"] == m)
        slot = load_slot(base, g["group_id"], m)
        props = slot["snap"]["proposals"] if slot else []
        es = {x["layout_of"]: x for x in slot["e"]["rows"]} if slot else {}
        prev = init
        for k in range(4):
            ax = fig.add_subplot(gs[r_i, k])
            if k < len(props):
                p = props[k]
                lay = p.get("layout")
                ttl = f"{m} {p['proposal_id']}"
                if lay:
                    e = es.get(p["proposal_id"]) or {}
                    rx = " ".join(f"{pp}:{REACT_S.get(v)}" for pp, v in (reactions_by_proposal(slot["snap"], persons).get(p["proposal_id"]) or {}).items())
                    RP._panel_layout(ax, f"{ttl}［{rx}］", lay, ghost_lay=prev)
                    pp_ = e.get("per_person") or {}
                    txt = "E私的 " + " ".join(f"{q}:{'○' if pp_[q]['conditions']['verdict'] == 'satisfied' else '×'}" for q in persons if q in pp_)
                    txt += f"  理想差 和 {e.get('ideal_pos_sum_m')} m / {e.get('ideal_yaw_sum_deg')}°"
                    ax.text(0.0, -0.1, txt, ha="left", va="top", fontsize=6.2, transform=ax.transAxes)
                    prev = lay
                else:
                    RP._empty(ax, ttl, f"配置なし（{p['status']}）")
            else:
                ax.axis("off")
                if k == len(props):
                    ax.text(0.5, 0.5, f"（{m}: 以降の案なし）", ha="center", va="center", fontsize=8, color="#666", transform=ax.transAxes)
        axt = fig.add_subplot(gs[r_i, 4])
        axt.axis("off")
        lines = [f"{m}: {CAT_J.get(row['category'], row['category'])}", f"終了 {row['end']}・案 {row['n_proposals']}・最終 {row['final_proposal_id']}"]
        if row.get("ideal_pos_sum_m") is not None:
            lines.append(f"最終の理想差 和 {row['ideal_pos_sum_m']} m・{row['ideal_yaw_sum_deg']}°")
        for p in persons:
            pp = row["per_person"].get(p) or {}
            if pp:
                lines.append(f"{p}: 私的 {pp.get('private_on_final')}・理想差 {pp.get('ideal_pos_m')} m / {pp.get('ideal_yaw_deg')}°")
        w = wsc.get((g["group_id"], m)) if wsc else None
        if w and w.get("available"):
            lines.append(f"具体値: {NUM_J[w['numeric']['category']]}")
            lines.append(f"最初の訂正: {NC_J.get(w['natural_correction']['category'])}")
        axt.text(0, 1, "\n".join(lines), ha="left", va="top", fontsize=7.2, transform=axt.transAxes)
    fig.suptitle(f"段階B 主比較 {g['group_id']}（{case.get('label', '')}）：{RP._short(case.get('setting', ''), 100)}", fontsize=10.5, x=0.01, ha="left")
    fig.text(0.01, -0.02, "実LLMには理想図から抽出した本文を提示（P も FH も画像は受け取らない）。上段の理想図は評価側の図（i は理想図内の仮番号）。"
             "灰の破線=直前の有効案（初案は初期配置）。［A:受 B:変］=各人の公開の反応欄。E私的=評価側の私的条件の判定。同じ視野・縮尺（20 m×10 m、x=東・z=北、短線=座面の正面）。",
             fontsize=7, color="#444", ha="left", wrap=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)


def _wrap(t, n):
    return [t[i:i + n] for i in range(0, len(t), n)] or [""]


# ====================================================================== 文書
def lk(path, text):
    import os
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    return f"[{text}]({os.path.relpath(p, REPORT)})"


def _f(v, nd=2):
    return "—" if v is None else (f"{v:.{nd}f}" if isinstance(v, (int, float)) else str(v))


def md_main(rows, msum, comp, wsc, costs, aux_rows_, aux_summ):
    L = ['<a id="stageb-main-tables"></a>', "# 段階B 主比較・補助診断の表（自動生成）", "",
         "`analysis/spatial_step2_stageb_report.py report` が保存済みの記録・E・書き出しから作る。結果の読み方と限界は結果書を参照。", "",
         '<a id="primary"></a>', "## 1. 主指標（方式別、予定8件）", "",
         "主指標＝全員が同じ最新の有効案を明示受容して終了し、E もその案で全員の私的条件の充足を確認した件数。失敗・未実行も分母に残す。", "",
         "| 方式 | 到達/予定 | 初案合意 | 4案の上限 | 提示案数（合計・平均） | 内訳 |", "|---|---|---|---|---|---|"]
    for m in METHODS:
        s = msum[m]
        L.append(f"| {m} | {s['reached']}/{s['planned']} | {s['first_proposal_agreement']} | {s['limit_hit']} | {s['proposals_total']}・{_f(s['proposals_mean_over_run'])} | "
                 + "・".join(f"{CAT_J.get(k, k)} {v}" for k, v in s["breakdown"].items()) + " |")
    L += ["", "場面別の到達（各場面2反復）:", "", "| 場面 | FH | RG |", "|---|---|---|"]
    for c in D.CASE_ORDER:
        L.append(f"| {c} | {msum['FH']['reached_by_case'][c]}/2 | {msum['RG']['reached_by_case'][c]}/2 |")
    L += ["", '<a id="per-dialogue"></a>', "## 2. 対話ごと（予定16件）", "",
          "反応は案ごとに A/B の公開の反応欄（受＝受容、変＝変更要求、保＝保留）。未合意は最後の有効案、有効な案なしは値なし。理想差は各人の平均（m・°）と二人の和・平均。", "",
          "| 組 | 方式 | 実行順 | 結果 | 案数 | 反応（案ごと A/B） | 最終案 | E 私的条件 A・B | 理想差 A（m/°） | 理想差 B（m/°） | 和（m/°） | 平均（m/°） | 原記録 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["source"] is None:
            L.append(f"| {r['group_id']} | {r['method']} | {r['order_in_group']} | {CAT_J.get(r['category'], r['category'])} | 0 | — | — | — | — | — | — | — | — |")
            continue
        pa, pb = (r["per_person"][p] for p in r["persons"][:2])
        rx = " ".join(f"{pid}:{REACT_S.get(dict(pa['reactions']).get(pid))}/{REACT_S.get(dict(pb['reactions']).get(pid))}" for pid, _, _ in r["e_all_by_proposal"])
        L.append(f"| {r['group_id']} | {r['method']} | {r['order_in_group']} | {CAT_J.get(r['category'], r['category'])} | {r['n_proposals']} | {rx} | "
                 f"{r['final_proposal_id'] or '—'} | {pa['private_on_final'] or '—'}・{pb['private_on_final'] or '—'} | "
                 f"{_f(pa['ideal_pos_m'])}/{_f(pa['ideal_yaw_deg'], 1)} | {_f(pb['ideal_pos_m'])}/{_f(pb['ideal_yaw_deg'], 1)} | "
                 f"{_f(r['ideal_pos_sum_m'])}/{_f(r['ideal_yaw_sum_deg'], 1)} | {_f(r['ideal_pos_mean_m'])}/{_f(r['ideal_yaw_mean_deg'], 1)} | "
                 f"{lk(r['source']['support_record'], '公開')}・{lk(r['source']['e_scores'], 'E')} |")
    L += ["", "E が全員の私的条件の充足を確認したが、全員の受容で終わらなかった案（機会があったのに合意しなかった例）:", ""]
    for r in rows:
        if r.get("e_all_satisfied_not_agreed"):
            L.append(f"- {r['group_id']} {r['method']}: {', '.join(r['e_all_satisfied_not_agreed'])}")
    L += ["", '<a id="group-compare"></a>', "## 3. 組ごとの対照（同点・悪化）", "",
          "| 組 | 主指標 | 理想差の和 FH−RG（m・°） | FH 初期比（m・°） | RG 初期比（m・°） |", "|---|---|---|---|---|"]
    PJ = {"tie_both": "同点（両方到達）", "tie_neither": "同点（両方未到達）", "FH_only": "FHのみ到達", "RG_only": "RGのみ到達"}
    for c in comp:
        d = c.get("ideal_sum_FH_minus_RG")
        fv, rv = c.get("FH_vs_initial"), c.get("RG_vs_initial")
        L.append(f"| {c['group_id']} | {PJ[c['primary']]} | {(_f(d['pos_m']) + '・' + _f(d['yaw_deg'], 1)) if d else '—'} | "
                 f"{(_f(fv['pos_m']) + '・' + _f(fv['yaw_deg'], 1) + ('（位置悪化）' if fv['worse_pos_than_initial'] else '') + ('（向き悪化）' if fv['worse_yaw_than_initial'] else '')) if fv else '—'} | "
                 f"{(_f(rv['pos_m']) + '・' + _f(rv['yaw_deg'], 1) + ('（位置悪化）' if rv['worse_pos_than_initial'] else '') + ('（向き悪化）' if rv['worse_yaw_than_initial'] else '')) if rv else '—'} |")
    L += ["", "初期比は最終（合意案または最後の有効案）の理想差の和 − 公開初期配置の理想差の和。正の値は理想から遠ざかった（悪化。位置 0.01 m・向き 0.5° を超えるもの）。", ""]
    if wsc:
        L += md_wish(rows, wsc)
    L += ['<a id="aux"></a>', "## 7. 補助診断（固定履歴4件×2方式、予定4件／方式）", "",
          "固定した公開履歴・共通の直前案 P001・訂正1件から、各方式が次案 P002 を1つ作る。①訂正の対象が希望した方向に改善（研究者基準）、②相手の有効な既充足希望をすべて維持、③同じ次案で両方。本人役の受容とは別（P の送信なし）。", "",
          "| 方式 | ①改善 | ②維持 | ③両方 | 未生成 | 判定不能を含む | 未実行 |", "|---|---|---|---|---|---|---|"]
    for m in METHODS:
        s = aux_summ[m]
        L.append(f"| {m} | {s['improved']}/{s['planned']} | {s['maintained']}/{s['planned']} | {s['both']}/{s['planned']} | {s['not_generated']} | {s['undeterminable']} | {s['not_run']} |")
    L += ["", "| 履歴 | 種類 | 訂正者 | 方式 | P002 | 測った変化 | ①改善 | ②維持（有効な維持対象数） | ③両方 | 記録 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in aux_rows_:
        d = r.get("improved_detail") or {}
        ch = ("距離 " + _f(d.get("prev_m")) + "→" + _f(d.get("next_m")) + " m" if "prev_m" in d else
              "正面の向きの差 " + _f(d.get("prev_off_deg"), 1) + "→" + _f(d.get("next_off_deg"), 1) + "°" if "prev_off_deg" in d else
              "列の幅 " + _f(d.get("prev_width_m")) + "→" + _f(d.get("next_width_m")) + " m" if "prev_width_m" in d else
              "指定方向への移動 " + _f(d.get("moved_along_m")) + " m" if "moved_along_m" in d else "—")
        L.append(f"| {r['hist_id']} | {r['kind']} | {r['corrector']} | {r['method']} | {r['status']} | {ch} | {r['improved']} | {r['maintained']}（{r.get('n_keep_valid', '—')}） | "
                 f"{r['both']} | {lk(r['source'], '採点') if r.get('source') else '—'} |")
    L += ["", '<a id="costs"></a>', "## 8. 費用・試行（共有台帳の run ID 別）", "", "| run | 行（試行） | 費用 USD | 役割別（試行・USD） | 出力上限到達 | 課金不明 |", "|---|---|---|---|---|---|"]
    for rid, c in costs.items():
        if rid in ("ledger_now", "note"):
            continue
        L.append(f"| {rid} | {c['rows']} | {c['cost_usd']:.6f} | " + "・".join(f"{k} {v['attempts']}・{v['cost_usd']:.4f}" for k, v in c["by_role"].items())
                 + f" | {c['finish_length']} | {c['billing_unknown']} |")
    ln = costs["ledger_now"]
    L += ["", f"共有台帳: 段階B開始時 {ln['origin']['ledger_usd']:.6f} USD・{ln['origin']['ledger_rows']} 行 → 現在 {ln['usd']:.6f} USD・{ln['rows']} 行"
              f"（差 {ln['stage_b_total_usd']:.6f} USD・{ln['stage_b_rows']} 行。並行作業があればその分も含む）。{costs['note']}", ""]
    return L


def md_wish(rows, wsc):
    L = ['<a id="numeric"></a>', "## 4. 具体値が初めて指定された時点（stageb-numeric-spec-v1）", "",
         "両人の公開発話を合わせ、希望として距離・角度・座標・移動量の具体値が初めて指定された時点。自然に生じた言い方の記述で、因果ではない。初発は方式間で共通で、その後に具体化する機会は対話の長さで変わる。", "",
         "| 方式 | " + " | ".join(NUM_J.values()) + " |", "|---|" + "---|" * len(NUM_J)]
    for m in METHODS:
        cells = []
        for c in NUM_J:
            rs = [r for r in rows if r["method"] == m and wsc[(r["group_id"], m)]["numeric"]["category"] == c]
            cells.append(f"{len(rs)}（到達 {sum(1 for r in rs if r['reached'])}）")
        L.append(f"| {m} | " + " | ".join(cells) + " |")
    L += ["", "| 組 | 方式 | 分類 | 最初の発話 |", "|---|---|---|---|"]
    for r in rows:
        n = wsc[(r["group_id"], r["method"])]["numeric"]
        L.append(f"| {r['group_id']} | {r['method']} | {NUM_J[n['category']]} | {n.get('first') or n.get('reason') or '—'} |")
    L += ["", '<a id="public-wish"></a>', "## 5. 公開希望の採点（public-wish-score-b-v1、最終案）", "",
          "最終案（合意案または最後の有効案）で、その案より前に述べられた公開希望の単位を採点した数。出所は共有初発／方式の対話。研究者の採点基準で、本人の受容とは別。", "",
          "| 組 | 方式 | 最終案 | 共有初発 満/未/不能 | 方式の対話 満/未/不能 | 列（row）の単位 | 台数（count）の単位 | 後続案なしの単位 |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        w = wsc[(r["group_id"], r["method"])]
        if not w.get("available") or not r["final_proposal_id"]:
            L.append(f"| {r['group_id']} | {r['method']} | — | — | — | — | — | — |")
            continue
        pp = next((x for x in w["wish"]["per_proposal"] if x["proposal_id"] == r["final_proposal_id"]), None)
        rr = [x for x in w["wish"]["rows"] if x["proposal_id"] == r["final_proposal_id"]]
        def _row_txt(x):
            m = ((x["parts"] or [{}])[0].get("measured") or {})
            ax = m.get("axis")
            w_ = m.get("z_width_m") if ax == "EW" else m.get("x_width_m") if ax == "NS" else None
            return f"{x['uid']}:{x['verdict']}（軸 {ax or '未特定'}" + (f"・列の幅 {w_:.2f} m）" if w_ is not None else "）")
        rows_row = [_row_txt(x) for x in rr if x["kind"] == "row"]
        rows_cnt = [f"{x['uid']}:{x['verdict']}" for x in rr if x["kind"] == "count"]
        s1, s2 = (pp or {}).get("shared_initial") or {}, (pp or {}).get("method_dialogue") or {}
        L.append(f"| {r['group_id']} | {r['method']} | {r['final_proposal_id']} | {s1.get('satisfied', 0)}/{s1.get('unsatisfied', 0)}/{s1.get('undeterminable', 0)} | "
                 f"{s2.get('satisfied', 0)}/{s2.get('unsatisfied', 0)}/{s2.get('undeterminable', 0)} | {'、'.join(rows_row) or '—'} | {'、'.join(rows_cnt) or '—'} | "
                 f"{len(w['wish']['no_subsequent_proposal'])} |")
    L += ["", '<a id="natural-correction"></a>', "## 6. 自然対話の最初の訂正（stageb-natural-correction-v1）", "",
          "固定履歴での改善（§7）とは別の表。本人役がその案を受容したかは §1・§2。", "",
          "| 方式 | " + " | ".join(NC_J[c] for c in ("first_proposal_agreement", "no_correction", "correction_no_next", "no_satisfied_wish_of_other", "undeterminable", "scored", "not_run")) + " | 採点ありのうち ①改善・②維持・③両方 |",
          "|---|---|---|---|---|---|---|---|---|"]
    for m in METHODS:
        ws = [wsc[(r["group_id"], m)]["natural_correction"] for r in rows if r["method"] == m]
        cnt = [sum(1 for w in ws if w["category"] == c) for c in ("first_proposal_agreement", "no_correction", "correction_no_next", "no_satisfied_wish_of_other", "undeterminable", "scored", "not_run")]
        sc = [w for w in ws if w["category"] == "scored"]
        L.append(f"| {m} | " + " | ".join(str(x) for x in cnt) + f" | {sum(1 for w in sc if w['improved'] == 'improved')}・{sum(1 for w in sc if w['maintained'] == 'maintained')}・{sum(1 for w in sc if w['both'] == 'both')} |")
    L += ["", "| 組 | 方式 | 分類 | 訂正の発話（訂正者） | 基準案→次案 | 訂正の対象 | ①改善 | ②維持（対象数） | ③両方 |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        w = wsc[(r["group_id"], r["method"])]["natural_correction"]
        L.append(f"| {r['group_id']} | {r['method']} | {NC_J.get(w['category'], w['category'])} | {w.get('correction_utt', '—')}（{w.get('corrector', '—')}） | "
                 f"{w.get('base_proposal', '—')}→{w.get('next_proposal') or '—'} | {'、'.join(w.get('targets') or []) or '—'} | {w.get('improved', '—')} | "
                 f"{w.get('maintained', '—')}（{len(w.get('keep_rows') or [])}） | {w.get('both', '—')} |")
    L.append("")
    return L


# ====================================================================== 実行
def cmd_report(a):
    base = main_base(a.run_id)
    aux_base = OUT / "aux_real" / a.aux_run_id if a.aux_run_id else None
    sc = scenes()
    rows = []
    for g in D.schedule():
        sh = load_shared(base, g["group_id"])
        for k, m in enumerate(g["method_order"], start=1):
            rows.append(main_row(g, m, load_slot(base, g["group_id"], m), sh, sc[g["case_id"]], k))
    rows.sort(key=lambda r: ([x["group_id"] for x in D.schedule()].index(r["group_id"]), METHODS.index(r["method"])))
    msum = method_summary(rows)
    comp = group_compare(rows)
    wsc, problems, annot = None, None, None
    if (BLIND / "mapping_sealed.json").exists() and (HERE / "spatial_step2_stageb_wishes.py").exists():
        W = load_annotation()
        annot = _load(OUT / "wish_scoring" / "annotation_fixed.json") if (OUT / "wish_scoring" / "annotation_fixed.json").exists() else None
        if annot is None:
            raise SystemExit("annotation not fixed (hash) yet; run fix-annotation first")
        mapping = _load(BLIND / "mapping_sealed.json")["mapping"]
        wsc, problems = wish_scoring(rows, base, W, mapping)
    ar, asum = aux_rows(aux_base)
    costs = cost_table([a.run_id] + ([a.aux_run_id] if a.aux_run_id else []))
    REPORT.mkdir(parents=True, exist_ok=True)
    for g in D.schedule():
        fig_group(g, rows, wsc, REPORT / "figures" / f"{g['group_id']}.png", base)
    agg = {"saved_at": now_iso(), "main_run": a.run_id, "aux_run": a.aux_run_id, "rows": rows, "method_summary": msum, "group_compare": comp,
           "wish": {f"{k[0]}:{k[1]}": v for k, v in (wsc or {}).items()}, "annotation_problems": problems, "annotation_fixed": annot,
           "aux_rows": ar, "aux_summary": asum, "costs": costs,
           "note": "stage B; 4 new scenes x 2 repeats x FH/RG; P/I/FH real LLM; E local. No human evaluation."}
    jdump(agg, REPORT / "aggregate.json")
    (REPORT / "tables.md").write_text("\n".join(md_main(rows, msum, comp, wsc, costs, ar, asum)) + "\n", encoding="utf-8")
    print(json.dumps({"reached": {m: (msum[m]["reached"], msum[m]["planned"], msum[m]["breakdown"]) for m in METHODS},
                      "aux": asum, "annotation_problems": {k: v for k, v in (problems or {}).items() if v},
                      "cost": {k: (v["rows"], v["cost_usd"]) for k, v in costs.items() if k not in ("ledger_now", "note")},
                      "ledger_now": costs["ledger_now"]}, ensure_ascii=False, indent=1))


def cmd_fix_annotation(a):
    """書き出し（spatial_step2_stageb_wishes.py）を、対応表を開く前に固定する（SHA-256 と時刻）。"""
    p = HERE / "spatial_step2_stageb_wishes.py"
    out = OUT / "wish_scoring" / "annotation_fixed.json"
    if out.exists():
        raise SystemExit("annotation already fixed")
    jdump({"saved_at": now_iso(), "file": rel(p), "sha256": sha(p), "packets_sha256": sha(BLIND / "packets.json"),
           "shared_packet_sha256": sha(BLIND / "shared_packet.json"), "mapping_opened": False,
           "rules": rel(OUT / "protocol" / "annotation_rules_stageb.md")}, out)
    print(json.dumps({"fixed": rel(out)}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--run-id")
    ap.add_argument("--aux-run-id")
    a = ap.parse_args()
    {"packets": cmd_packets, "fix-annotation": cmd_fix_annotation, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
