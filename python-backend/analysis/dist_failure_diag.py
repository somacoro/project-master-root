"""新方式のペルソナ評価（実API）の記録からの失敗診断。版: dist-failure-diag-v1（2026-12-02、評価の後の分析。凍結の対象外）。
  python analysis/dist_failure_diag.py <run_dir> [<run_dir> ...] --out <出力先>

- 予定された全機会（dist_persona_report の採用規則・課題単位）を分母にする。未実行・未到達・失敗を残す。
- 利用者役の発話を、解釈結果（距離の評価・範囲の回答）と語で分ける（Claude の規則。人の確認前）:
  explicit_distance_eval（解釈器が提示案への距離の評価として構造化した）／explicit_distance_eval_unextracted（評価語があるが証拠にならなかった。
  抽出器の不具合とは限らない: 提示案が無い・検証で捨てた等）／confirmation_answer（範囲の確認への回答として構造化）／
  confirmation_reply_unparsed（確認の直後の発話だが回答として構造化されなかった）／spontaneous_preference（好み・範囲・事情の語）／
  delegation（bench-002 を任せる依頼）／instruction_correction（そのほかの普通の指示・訂正。提示中の案への revise は correction）。
- 機会ごとに、発話→抽出→保持→適用範囲→候補被覆→選択のどこで止まったかを決める。
  「希望を満たす候補がない」（評価区間に入る候補が無い）と「N より良い候補がない」（N の選択より区間外距離が小さい候補が無い）を分ける。
  好みが観察できない（言われない）機会を、抽出器の不具合とは扱わない。
- 回答由来証拠の寄与分析: S が使った証拠の範囲がすべて確認への回答（confirmed_by）または回答の継承（scope_inherited）による場合、
  それが無ければ S に当てはまる証拠は無く、選択は同じ候補集合での N の選択と同じとみなす。固定した履歴・配置・候補の下での感度分析で、
  質問なしの実対話や、訂正・質問の負担の評価を代替しない。
- S 自身の規則違反と、評価上の意味に反する誤転用は別に数える（dist_persona_metrics の列）。
"""
import argparse
import csv
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plaza_backend.config import BACKEND_ROOT            # noqa: E402
import dist_persona_metrics as PM                         # noqa: E402
import dist_persona_report as REP                         # noqa: E402

VERSION = "dist-failure-diag-v1"
B2 = "bench-002"
EVAL_WORDS = re.compile(r"近すぎ(?!な|ず)|遠すぎ(?!な|ず)|まだ.{0,6}遠い|(少し|ちょっと)遠い|遠いです|遠いので|遠いかな|近いです|近いので|"
                        r"ちょうどいい|このくらい(が|で)|この距離(が|で|なら)|離れすぎ|寄りすぎ")
PREF_WORDS = re.compile(r"好き|好み|普段|いつも|ふだん|落ち着|がいい|が良い|がよい|ほしい|欲しい|したい|今日は|今日だけ|点検|今回|だけ|このベンチは|"
                        r"根に|背もたれ|展示|通路")
QUESTION_TEXT = "普段の好みですか"


def _jsonl(p):
    p = Path(p)
    return [json.loads(l) for l in open(p, encoding="utf-8")] if p.exists() else []


def _interp(e):
    it = e.get("interpretation")
    return json.loads(it) if isinstance(it, str) else (it or {})


def code_turn(t, interp, answered_req):
    pr = t.get("persona_response") or {}
    u, d = pr.get("utterance") or "", pr.get("decision")
    obs = t.get("observation") or {}
    rid = (t.get("system") or {}).get("request_id")
    it = interp.get(rid) or {}
    if it.get("scope_answer") or rid in answered_req:
        return "confirmation_answer"
    if QUESTION_TEXT in (obs.get("system_message") or ""):
        return "confirmation_reply_unparsed"
    if it.get("distance_feedback"):
        return "explicit_distance_eval"
    if EVAL_WORDS.search(u):
        return "explicit_distance_eval_unextracted"
    sel = pr.get("selected_object_id")
    if PM.classify_utterance(u) in ("delegation", "delegation_with_constraint") and (sel == B2 or PM.B2_TEXT.search(u)):
        return "delegation"
    if PREF_WORDS.search(u):
        return "spontaneous_preference"
    return "correction" if d == "revise" else "instruction"


def tree_pos(scene):
    o = next(o for o in scene["objects"] if o["type_id"] == "tree")
    return o["object_id"], o["position_m"]


def opp_candidates(events, pid):
    cg = next((e for e in events if e["event_type"] == "candidates_generated" and e.get("proposal_id") == pid), None)
    pp = next((e for e in events if e["event_type"] == "proposal_presented" and e.get("proposal_id") == pid), None)
    return cg, pp


def violation(d, iv):
    return max(iv[0] - d, 0.0, d - iv[1])


def analyze(runs):
    truth = json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]
    sched, rows, prog = REP.load(runs)
    adopted, status = REP.adopt(sched, rows)
    ops = REP.opportunities(sched, adopted, {p: t["groups"] for p, t in truth.items()})
    utt_rows, opp_rows = [], []
    cache = {}
    for o in ops:
        did, tag = o["dialog_id"], o["task"]
        r = adopted.get(did)
        base = {k: o.get(k) for k in ("dialog_id", "persona", "layout", "condition", "trial", "task", "group", "defined", "outcome", "success")}
        if r is None:
            opp_rows.append({**base, "stage": "0_not_run"})
            continue
        run = Path(r["_run"])
        sid = r["session_id"]
        if sid not in cache:
            ev = _jsonl(run / "sessions" / sid / "events.jsonl")
            st = json.loads((run / "sessions" / sid / "committed_scene.json").read_text(encoding="utf-8"))["preference_state"]["distance"]
            tr = [t for t in _jsonl(run / "transcripts.jsonl") if t["dialog_id"].startswith(did + "/")]
            cache[sid] = (ev, st, tr)
        ev, st, tr = cache[sid]
        interp = {e["request_id"]: _interp(e) for e in ev if e["event_type"] == "interpretation_completed"}
        answered_req = {x.get("request_id") for x in st["events"] if x.get("kind") == "question_answered"}
        ev_by_req = defaultdict(list)
        for e in st["evidence"]:
            ev_by_req[e["request_id"]].append(e)
        # 発話の区分（課題ごとに一度だけ出力）
        mine = [t for t in tr if t["dialog_id"].endswith("/" + tag)]
        opp_turn = int(r.get(f"{tag}_opportunity_turn") or 0) or None
        for t in mine:
            pr = t.get("persona_response") or {}
            if pr.get("decision") not in ("say", "revise") or not pr.get("utterance"):
                continue
            rid = (t.get("system") or {}).get("request_id")
            evs = ev_by_req.get(rid, [])
            utt_rows.append({**{k: base[k] for k in ("dialog_id", "persona", "condition", "trial", "task", "group")}, "turn": t["turn"],
                             "before_opportunity": int(bool(opp_turn) and t["turn"] < opp_turn), "decision": pr.get("decision"),
                             "category": code_turn(t, interp, answered_req), "utterance": pr["utterance"],
                             "evidence": " ".join(f"{e['evidence_id']}:{e['feedback_kind']}@{e['distance_m']:.2f}m:{e['scope']['kind']}"
                                                 f"{'(answer)' if e['scope'].get('confirmed_by') or e.get('scope_inherited') else ''}:{e['status']}"
                                                 for e in evs),
                             "interp_notes": " / ".join((interp.get(rid) or {}).get("distance_notes") or [])})
        # 機会の段階
        if o["outcome"] != "ok":
            opp_rows.append({**base, "stage": f"0_not_reached:{o['outcome']}", "opportunity_utterance": r.get(f"{tag}_opportunity_utterance", "")})
            continue
        iv = truth[o["persona"]][f"b2_{tag}"]
        pid = r.get(f"{tag}_first_delegation_proposal_id")
        cg, pp = opp_candidates(ev, pid)
        scene = pp["proposed_scene"]
        tree, tp = tree_pos(scene)
        dists = {c["candidate_id"]: math.hypot(c["target_positions"][B2][0] - tp["x"], c["target_positions"][B2][1] - tp["z"]) for c in cg["candidates"]}
        n_pick = cg["comparison_selections"]["no_preference"]["candidate_id"]
        da = (cg["comparison_selections"].get("_distance") or {}).get("modes", {}).get("distance_S", {})
        used = (da.get("estimate") or {}).get("used_evidence_ids") or []
        ev_all = {e["evidence_id"]: e for e in st["evidence"]}
        before_ids = PM._evidence_before(ev, pid)
        applicable = [e for e in st["evidence"] if e["evidence_id"] in before_ids and PM._truth_applicable(truth[o["persona"]], e, f"t{1 if tag == 'task1' else 2:03d}")
                      and e["reference_object_id"] == tree]
        row = {**base, "opportunity_utterance": r.get(f"{tag}_opportunity_utterance", ""), "s_layer": da.get("layer", ""),
               "s_estimate": (da.get("estimate") or {}).get("status", ""), "s_constraints": json.dumps((da.get("estimate") or {}).get("constraints"), ensure_ascii=False),
               "used_evidence": " ".join(used), "used_answer_derived": sum(1 for u in used if (ev_all.get(u, {}).get("scope") or {}).get("confirmed_by")
                                                                         or ev_all.get(u, {}).get("scope_inherited")),
               "evidence_before": len(before_ids), "truth_applicable_before": len(applicable),
               "held_unknown_scope": " ".join((da.get("audit") or {}).get("held_unknown_scope") or []),
               "s_rule_violation": r.get(f"{tag}_s_rule_violation", ""), "semantic_misuse": r.get(f"{tag}_misuse", ""),
               "picked_distance_m": r.get(f"{tag}_first_delegation_distance_m", ""), "n_pick_distance_m": round(dists[n_pick], 3)}
        if iv is None:
            row["stage"] = "x_undefined_interval"
            opp_rows.append(row)
            continue
        covered = any(iv[0] <= d <= iv[1] for d in dists.values())
        better_than_n = any(violation(d, iv) < violation(dists[n_pick], iv) - 1e-9 for d in dists.values())
        row.update(covered=int(covered), better_than_N_exists=int(better_than_n), n_pick_in_interval=int(iv[0] <= dists[n_pick] <= iv[1]))
        if o["success"]:
            row["stage"] = "6_success"
            if o["condition"] == "distance_S":
                # 回答由来証拠の寄与分析（固定履歴・配置・候補の下での感度分析）
                dep = bool(used) and row["used_answer_derived"] == len(used)
                row["answer_dependent"] = int(dep)
                row["success_without_answer_derived_sensitivity"] = int(not dep or row["n_pick_in_interval"])
        elif not covered:
            row["stage"] = "4a_no_candidate_satisfies"
        elif o["condition"] != "distance_S":
            row["stage"] = "5_condition_selection" if better_than_n or o["condition"] == "no_preference" else "4b_no_candidate_better_than_N"
        elif used:
            row["stage"] = "5_estimate_or_selection"           # 証拠は使ったが区間外（推定・α と変更コストの釣り合い・解釈の誤り）
        elif applicable:
            sts = Counter(e["status"] for e in applicable)
            scopes = Counter(e["scope"]["kind"] for e in applicable)
            row["applicable_status"] = json.dumps(dict(sts), ensure_ascii=False)
            row["applicable_scope"] = json.dumps(dict(scopes), ensure_ascii=False)
            row["stage"] = "3_scope_not_applied" if scopes.get("unknown") or scopes.get("this_object") else "3_not_retained"
        else:
            cats = Counter(u["category"] for u in utt_rows if u["dialog_id"] == did and (u["task"] == "task1" or (u["task"] == tag and u["before_opportunity"])))
            row["utterance_categories_before"] = json.dumps(dict(cats), ensure_ascii=False)
            if cats.get("explicit_distance_eval_unextracted") or cats.get("confirmation_reply_unparsed"):
                row["stage"] = "2_evaluation_words_not_extracted"
            elif cats.get("explicit_distance_eval"):
                row["stage"] = "2_extracted_but_not_truth_applicable"   # 評価上は別の物体・課題・参照木の証拠
            elif cats.get("spontaneous_preference"):
                row["stage"] = "1_preference_words_without_distance_evaluation"
            elif cats.get("instruction") or cats.get("correction"):
                row["stage"] = "1_only_instructions_corrections"
            else:
                row["stage"] = "1_no_preference_observed"
        opp_rows.append(row)
    return ops, opp_rows, utt_rows, status


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    ops, opp_rows, utt_rows, status = analyze([Path(x) for x in a.runs])
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, rs in (("opportunity_stages.csv", opp_rows), ("utterances.csv", utt_rows)):
        keys = list(dict.fromkeys(k for r in rs for k in r))
        with open(out / name, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rs)
    conds = sorted({r["condition"] for r in opp_rows})
    S = [r for r in opp_rows if r["condition"] == "distance_S" and r["stage"] == "6_success"]
    summ = {"version": VERSION, "runs": [str(x) for x in a.runs], "attempt_status": dict(status), "opportunities": len(opp_rows),
            "stages_by_condition": {c: dict(Counter(r["stage"] for r in opp_rows if r["condition"] == c)) for c in conds},
            "stages_by_condition_group": {f"{c}/{g}": dict(Counter(r["stage"] for r in opp_rows if r["condition"] == c and r["group"] == g))
                                          for c in conds for g in sorted({r["group"] for r in opp_rows})},
            "utterance_categories_by_condition": {c: dict(Counter(u["category"] for u in utt_rows if u["condition"] == c)) for c in conds},
            "utterance_categories_by_persona": {p: dict(Counter(u["category"] for u in utt_rows if u["persona"] == p)) for p in sorted({u["persona"] for u in utt_rows})},
            "answer_derived_contribution_S": {"S_success": len(S), "answer_dependent": sum(int(r.get("answer_dependent", 0)) for r in S),
                                              "success_without_answer_derived_sensitivity": sum(int(r.get("success_without_answer_derived_sensitivity", 0)) for r in S),
                                              "note": "回答由来証拠の寄与分析。固定した履歴・配置・候補の下での感度分析で、質問なしの実対話・負担の評価を代替しない"},
            "note": "区分は Claude の規則（人の確認前）。好みが観察できない機会を抽出器の不具合とは扱わない。S は数式選択、H・M は LLM 選択"}
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: summ[k] for k in ("stages_by_condition", "answer_derived_contribution_S")}, ensure_ascii=False))
    return summ


if __name__ == "__main__":
    main()
