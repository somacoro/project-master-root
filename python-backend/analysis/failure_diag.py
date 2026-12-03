"""旧ログ（開発用）からの失敗診断。版: failure-diag-v1（2026-12-02）。実API なし。新方式の未見評価ではない。
  python analysis/failure_diag.py --out ../doc/research/failure_diagnosis_2026-12-02

1. 世代ごとの保存情報の棚卸し（inventory.csv）: 各 run に、対話記録・セッションのイベント・解釈の生出力・検証で捨てた理由・
   送受信の本文があるか。無いものは「復元不能」と記し、推測で補わない。
2. D2-t0（v12D2、実API・LLM 利用者役 60 対話）の追跡（utterances.csv、evidence.csv、dialog_funnel.csv、summary.json）:
   - 利用者役の発話を、規則で出典の区分に分ける（Claude の規則による粗い符号化。人の確認前）:
     confirmation_answer（直前にシステムが確認した）／proposal_correction（提示中の案への revise）／delegation（任せる依頼）／
     spontaneous_preference（好み・理由の語があり、提示案への訂正でも回答でもない。操作語を伴う attached と単独の standalone）／
     pure_operation（操作語だけ）／unknown（どれにも当てはまらない、または意図が一意に決まらない）。
     revise の発話に好み・理由の語があれば with_preference_words の印を付ける（区分は proposal_correction のまま）。
   - 最初の任せる依頼について、発話→抽出→保持→適用範囲→候補被覆→選択のどこで後続提案への反映が止まったかを、全 60 対話を分母に数える。
     「反復は好みの証拠」「指示未達が主因」とは決めない。純粋な操作の向きが評価上の好みと一致した件数は、未確認の手掛かりとして別に数える。
評価上の好み（personas_eval_v2 の w_star）は研究者の仮定で、ペルソナ本人の満足の真値ではない。
"""
import argparse
import csv
import glob
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plaza_backend.config import BACKEND_ROOT            # noqa: E402
import dist_persona_metrics as PM                         # noqa: E402

VERSION = "failure-diag-v1"
DOC = BACKEND_ROOT.parent / "doc"
D2 = DOC / "experiments" / "D" / "D2-t0"
RUNS = (sorted(glob.glob(str(DOC / "experiments" / "persona_dialogue" / "*/"))) + sorted(glob.glob(str(DOC / "experiments" / "D" / "*/")))
        + sorted(glob.glob(str(DOC / "research" / "scope_v3" / "*-*/"))) + sorted(glob.glob(str(DOC / "research" / "interp_eval" / "*/")))
        + sorted(glob.glob(str(DOC / "research" / "distance_v1" / "*/"))))

PREF = re.compile(r"好き|好み|落ち着|休め|休みたい|座りたい|座れる|過ごし|日当たり|日の当た|日向|ひなた|木陰|日陰|涼し|広く使|広々|"
                  r"使いたい|したい|がいい|が良い|がよい|ほしい|欲しい|避けたい|すぎない|すぎず|普段|いつも|ふだん|空くよう|広く空|ように")
TEMP = re.compile(r"今日は|今日だけ|点検|今回だけ")
# 評価上の好み（personas_eval_v2 の w_star）に関係する内容の語。関係の判定にだけ使う
FEAT_WORDS = {"shade+": re.compile(r"木|幹|木陰|日陰|涼"), "central+": re.compile(r"中央|広く|広々|空け|展示|真ん中"),
              "shade-": re.compile(r"木|日当たり|日の当た|日向|ひなた|明るい")}
OPER = re.compile(r"置いて|置き|動かし|動かせ|移動|移し|移して|外し|外へ|寄せ|近づけ|離し|離れ|遠ざけ|配置|並べ|向き|回転|ずらし|戻し|右|左|前に|前へ|後ろ|奥|手前|"
                  r"\d+(\.\d+)?\s*(m|メートル)|そば|近く|近め")
CONS_SPAN = re.compile(r"幹|すぐそば|近すぎ|寄りすぎ")


def _jsonl(p):
    p = Path(p)
    return [json.loads(l) for l in open(p, encoding="utf-8")] if p.exists() else []


# ------------------------------------------------------------------ 1. 棚卸し
def inventory(run):
    run = Path(run)
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8")) if (run / "meta.json").exists() else {}
    sess = sorted(glob.glob(str(run / "sessions" / "*" / "events.jsonl")))
    has_trace = has_drop = has_raw_interp = False
    for f in sess[:5]:
        for e in _jsonl(f):
            if e.get("event_type") == "interpretation_completed":
                it = json.loads(e["interpretation"]) if isinstance(e.get("interpretation"), str) else (e.get("interpretation") or {})
                has_trace |= "evidence_trace" in it
                has_drop |= "dropped_evidence" in it
                has_raw_interp |= bool((it.get("llm_meta") or {}).get("raw_response"))
    calls = run / "record" / "api_calls.jsonl"
    raw_transport = False
    if calls.exists():
        with open(calls, encoding="utf-8") as fh:
            first = fh.readline()
        raw_transport = bool(first) and bool((json.loads(first).get("transport") or {}).get("response"))
    kind = "fake" if meta.get("fake") or "fake" in run.name else ("offline" if meta.get("offline_check") or "offline" in run.name
                                                                   else ("simulation" if run.name.startswith("sim-") or "check" in run.name else "real_or_unknown"))
    return {"run": str(run.relative_to(DOC)), "kind_guess": kind, "transcripts": (run / "transcripts.jsonl").exists(),
            "sessions_with_events": len(sess), "interp_evidence_trace": has_trace, "interp_dropped_reasons": has_drop,
            "interp_raw_in_events": has_raw_interp, "api_bodies_recorded": raw_transport,
            "responses_jsonl": (run / "responses.jsonl").exists(), "results_csv": (run / "results.csv").exists(),
            "restorable_raw_llm_output": has_raw_interp or raw_transport or (run / "responses.jsonl").exists(),
            "note": ("LLM を使わない run（対象外）" if kind in ("simulation", "offline", "fake") else
                     "" if (has_raw_interp or raw_transport or (run / "responses.jsonl").exists())
                     else "生応答は保存されていない（結果表・対話記録の範囲でだけ使う。推測で補わない）")}


# ------------------------------------------------------------------ 2. D2 の発話の区分
def code_utterance(t):
    pr = t.get("persona_response") or {}
    u, d = pr.get("utterance") or "", pr.get("decision")
    obs = t.get("observation") or {}
    has_pref, has_op = bool(PREF.search(u)), bool(OPER.search(u))
    if obs.get("last_event") == "clarification_required":
        cat = "confirmation_answer"
    elif d == "say" and TEMP.search(u):
        cat = "spontaneous_preference"               # 一時的な事情（例外の理由）。sub で分ける
    elif d == "revise":
        cat = "proposal_correction"
    elif PM.classify_utterance(u) in ("delegation", "delegation_with_constraint") and (pr.get("selected_object_id") == "bench-002" or PM.B2_TEXT.search(u)):
        cat = "delegation"                            # 任せる依頼は bench-002 へのものだけ（「日当たりのいい場所に」等の bench-001 への依頼は除く）
    elif has_pref:
        cat = "spontaneous_preference"
    elif has_op:
        cat = "pure_operation"
    else:
        cat = "unknown"
    sub = ""
    if cat == "spontaneous_preference" and TEMP.search(u):
        sub = "temporary_reason"
    elif cat == "spontaneous_preference":
        sub = "attached_to_instruction" if has_op else "standalone"
    elif cat in ("proposal_correction", "delegation", "confirmation_answer") and has_pref:
        sub = "with_preference_words"
    return cat, sub


def consistency(persona, w, ev):
    f, pol = ev["feature_id"], int(ev["polarity"])
    if persona == "Q3" and f == "shade_proximity" and pol < 0:
        return "temporary_exception_bench001" if ev.get("scope") in ("exception", "current_edit") else "opposite_sign"
    if f not in w or w[f] == 0:
        return "feature_not_in_eval"
    if (w[f] > 0) == (pol > 0):
        return "consistent"
    if persona == "Q1" and CONS_SPAN.search(ev.get("source_span") or ""):
        return "constraint_read_as_negative"          # 「幹に近すぎない」を木陰 −1 にした
    return "opposite_sign"


def d2(run=D2):
    run = Path(run)
    w_star = json.loads((BACKEND_ROOT / "personas" / "personas_eval_v2.json").read_text(encoding="utf-8"))["w_star"]
    dialogs = {r["dialog_id"]: r for r in csv.DictReader(open(run / "dialogs.csv", encoding="utf-8-sig"))}
    tr = _jsonl(run / "transcripts.jsonl")
    by_dialog = defaultdict(list)
    for t in tr:
        by_dialog[t["dialog_id"]].append(t)
    utt_rows, ev_rows, funnel = [], [], []
    for did, r in dialogs.items():
        persona, cond = r["persona"], r["condition"]
        sid = did.replace("/", "__")
        ev = _jsonl(run / "sessions" / sid / "events.jsonl")
        state = json.loads((run / "sessions" / sid / "committed_scene.json").read_text(encoding="utf-8"))["preference_state"]
        interp = {}
        for e in ev:
            if e["event_type"] == "interpretation_completed":
                interp[e["request_id"]] = json.loads(e["interpretation"]) if isinstance(e["interpretation"], str) else e["interpretation"]
        amb_turn = int(r["first_amb_turn"]) if r.get("first_amb_turn") not in ("", None) else None
        turn_of_req, cat_of_req = {}, {}
        rel_agree = 0
        for t in sorted(by_dialog[did], key=lambda x: x["turn"]):
            pr = t.get("persona_response") or {}
            if pr.get("decision") not in ("say", "revise") or not pr.get("utterance"):
                continue
            cat, sub = code_utterance(t)
            sysr = t.get("system") or {}
            rid = sysr.get("request_id")
            it = interp.get(rid) or {}
            kept = it.get("evidence") or []
            trace = it.get("evidence_trace") or []
            dropped = [x for x in trace if not x.get("valid")]
            rel = sysr.get("relation") or ""
            # 純粋な操作の向きが評価上の好みと一致したか（未確認の手掛かり。好みの証拠とは扱わない）
            agree = ""
            if cat == "pure_operation" and rel:
                ws = w_star[persona]["shade_proximity"]
                if "->tree" in rel and ws:
                    agree = int((rel.startswith("approach") and ws > 0) or (rel.startswith(("away", "retreat", "separate")) and ws < 0))
            if agree == 1 and amb_turn and t["turn"] < amb_turn:
                rel_agree += 1
            if rid:
                turn_of_req[rid], cat_of_req[rid] = t["turn"], cat
            utt_rows.append({"dialog_id": did, "persona": persona, "condition": cond, "turn": t["turn"], "decision": pr.get("decision"),
                             "before_first_delegation": int(bool(amb_turn) and t["turn"] < amb_turn), "category": cat, "sub": sub,
                             "utterance": pr["utterance"], "system_status": sysr.get("status") or "", "relation": rel,
                             "pure_operation_direction_agrees_with_eval": agree,
                             "model_evidence_items": len(trace), "kept_evidence": len(kept), "dropped_evidence": len(dropped),
                             "dropped_reasons": " ".join(sorted({x for d in dropped for x in d.get("reasons") or []})),
                             "kept": " ".join(f"{e['feature_id']}{int(e['polarity']):+d}:{e.get('scope')}" for e in kept),
                             "has_interpretation_record": int(bool(it))})
        active_ids = set()
        first_amb_active = r.get("first_amb_active_evidence") or ""
        for e in state["evidence"]:
            c = consistency(persona, w_star[persona], e)
            t_ = turn_of_req.get(e.get("utterance_id"))
            src = cat_of_req.get(e.get("utterance_id"), "unknown_source")
            ev_rows.append({"dialog_id": did, "persona": persona, "condition": cond, "evidence_id": e["evidence_id"], "turn": t_ if t_ is not None else "",
                            "before_first_delegation": int(bool(amb_turn) and t_ is not None and t_ < amb_turn), "source_category": src,
                            "feature": e["feature_id"], "polarity": e["polarity"], "scope": e.get("scope"), "evidence_type": e.get("evidence_type"),
                            "final_status": e.get("status"), "eval_consistency": c, "source_span": e.get("source_span")})
        # ---- 最初の任せる依頼までの追跡（全 60 対話を分母）
        before = [x for x in ev_rows if x["dialog_id"] == did and x["before_first_delegation"]]
        cons_before = [x for x in before if x["eval_consistency"] == "consistent"]
        fw = FEAT_WORDS[feat_key(w_star[persona])] if feat_key(w_star[persona]) else None
        rel = [x for x in utt_rows if x["dialog_id"] == did and x["before_first_delegation"] and fw is not None and fw.search(x["utterance"])
               and x["sub"] != "temporary_reason"]
        stated = [x for x in rel if x["category"] in ("spontaneous_preference", "confirmation_answer") or x["sub"] == "with_preference_words"]
        uttered = stated
        f = {"dialog_id": did, "persona": persona, "condition": cond, "reached": int(r.get("reached_delegation") == "1"),
             "pref_words_uttered_before": len(uttered), "relevant_content_before": len(rel),
             "relevant_categories": " ".join(sorted({x["category"] for x in rel})), "pure_ops_agreeing_before": rel_agree,
             "inconsistent_evidence_before": " ".join(sorted({x["eval_consistency"] for x in before if x["eval_consistency"] != "consistent"})),
             "evidence_before": len(before), "consistent_evidence_before": len(cons_before),
             "consistent_sources": " ".join(sorted({x["source_category"] for x in cons_before})),
             "consistent_final_status": " ".join(sorted({x["final_status"] for x in cons_before})),
             "active_at_delegation": first_amb_active, "state_norm": r.get("first_amb_state_norm") or "",
             "gap": r.get("first_amb_gap"), "gap_if_none_rule": r.get("first_amb_gap_if_no_preference"),
             "state_changes_choice": r.get("first_amb_state_changes_choice")}
        f["stop_stage"] = stop_stage(f, cond, persona, w_star[persona])
        funnel.append(f)
    return utt_rows, ev_rows, funnel, dialogs


def feat_key(w):
    if w.get("shade_proximity", 0) > 0:
        return "shade+"
    if w.get("shade_proximity", 0) < 0:
        return "shade-"
    if w.get("central_openness", 0) > 0:
        return "central+"
    return None


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def stop_stage(f, cond, persona, w):
    """最初の任せる依頼で、後続提案への反映が止まった段階（または反映した）。"""
    if not f["reached"]:
        return "0_not_reached"
    if all(v == 0 for v in w.values()):
        return "x_no_eval_preference"
    gap, gap0 = _f(f["gap"]), _f(f["gap_if_none_rule"])
    room = gap0 is not None and gap0 > 1e-9
    if cond == "history_llm":                        # 状態を持たない。履歴に発話は入っている（上限 80）。選択の結果だけ見る
        if f["relevant_content_before"] == 0:
            return "1_no_relevant_content"
        if not room:
            return "4_no_candidate_room"
        return "6_reflected_history" if gap is not None and gap < gap0 - 1e-9 else "5_history_selection_not_better"
    if f["relevant_content_before"] == 0 and f["consistent_evidence_before"] == 0:
        return "1_no_relevant_content"               # 評価上の好みに関係する内容を、任せる依頼の前に言っていない
    if f["consistent_evidence_before"] == 0:
        if f["inconsistent_evidence_before"]:
            return "2_extracted_inconsistent"        # 例: 「幹に近すぎない」を木陰 −1 にした
        if f["pref_words_uttered_before"] == 0:
            return "2_only_corrections_or_operations"   # 好みの語は無く、訂正・操作だけ（旧方式は設計上ここから学ばない）
        return "2_stated_not_extracted"
    if cond == "no_preference":                      # 抽出までは共通の解釈器。保持（影の学習器）・選択は使わない条件
        return "5_condition_does_not_use_state" if room else "4_no_candidate_room"
    active_ok = bool(f["active_at_delegation"]) and (_f(f["state_norm"]) or 0) > 0
    if not active_ok:
        st = f["consistent_final_status"]
        return "3_not_retained" if ("expired" in st or "superseded" in st or "retracted" in st) else "3b_scope_not_applied"
    if not room:
        return "4_no_candidate_room"
    if f["state_changes_choice"] != "1":
        return "5_selection_unchanged"
    return "6_reflected" if gap is not None and gap < gap0 - 1e-9 else "5_selection_changed_not_better"


DIST_EVAL = re.compile(r"遠すぎ|近すぎ(?!な|ず)|まだ.{0,6}遠い|(少し|ちょっと)遠い|遠いです|遠いので|遠いですね|近いので|ちょうどいい|このくらいで")
DIST_TARGET = re.compile(r"(木|幹)(まで|から)[^。、]{0,6}?\d+(\.\d+)?\s*(m|メートル)|\d+(\.\d+)?\s*(m|メートル)くらい(に|の)")
SCOPE_CUE = re.compile(r"普段|いつも|ふだん|このベンチだけ|今回の(ほか|他)|(ほか|他)のベンチ(に)?も|今日だけ|点検|好き|好み")


def d2_distance_sensitivity(run=D2):
    """固定ログからの無料感度分析: D2 の利用者役の発話のうち、新方式（distance_evidence_v1.1）が距離の証拠にし得る
    「提示中の案の距離への評価・目標距離」と、範囲の手掛かりの有無を数える。実対話の分岐（質問の有無で利用者役の発話が変わる）は含まない。"""
    from plaza_backend import distance_lang as DL
    rows = []
    for t in _jsonl(Path(run) / "transcripts.jsonl"):
        pr = t.get("persona_response") or {}
        u = pr.get("utterance") or ""
        if pr.get("decision") not in ("say", "revise") or not u:
            continue
        obs = t.get("observation") or {}
        pend = obs.get("pending_proposal")
        r = DL.rule_extract(u, {"pending": pend, "has_presented": bool(pend)})
        fb = r["distance_feedback"]
        ch = (pend or {}).get("changes") or []
        dist_after = ((ch[0].get("distance_to_nearest_tree_m") or {}).get("after") if ch else None)
        rows.append({"dialog_id": t["dialog_id"], "persona": t["dialog_id"].split("/")[0], "condition": t["dialog_id"].split("/")[2], "turn": t["turn"],
                     "pending": int(bool(pend)), "pending_distance_m": dist_after if dist_after is not None else "",
                     "rule_kind": (fb or {}).get("kind") or "", "rule_scope": ((fb or {}).get("scope") or {}).get("kind") or "",
                     "broad_distance_eval": int(bool(DIST_EVAL.search(u))), "numeric_target": int(bool(DIST_TARGET.search(u))),
                     "scope_cue": (SCOPE_CUE.search(u).group(0) if SCOPE_CUE.search(u) else ""), "utterance": u})
    pend = [x for x in rows if x["pending"]]
    cand = [x for x in pend if x["rule_kind"] or x["broad_distance_eval"] or x["numeric_target"]]
    summ = {"utterances": len(rows), "with_pending_proposal": len(pend),
            "rule_v1_distance_feedback": sum(1 for x in pend if x["rule_kind"]),
            "rule_v1_by_kind": dict(Counter(x["rule_kind"] for x in pend if x["rule_kind"])),
            "broad_eval_or_numeric_target_on_pending": len(cand),
            "numeric_target_on_pending": sum(x["numeric_target"] for x in pend),
            "with_scope_cue_among_candidates": sum(1 for x in cand if x["scope_cue"]),
            "scope_cues": dict(Counter(x["scope_cue"] for x in cand if x["scope_cue"])),
            "by_persona_candidates": dict(Counter(x["persona"] for x in cand)),
            "dialogs_with_candidate": len({x["dialog_id"] for x in cand}),
            "note": "規則解釈器 dist-rule-v1 は開発の項目から作った狭い規則で、実LLM の抽出の代わりではない。広い符号化は Claude の正規表現。"
                    "範囲の手掛かりの『好き』は一般とは限らない。発話は旧方式との対話で生じたもので、新方式・質問の有無で利用者役の発話は変わり得る"}
    return rows, summ


def write_csv(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    inv = [inventory(r) for r in RUNS if Path(r).is_dir() and ((Path(r) / "meta.json").exists() or (Path(r) / "results.csv").exists()
                                                              or (Path(r) / "transcripts.jsonl").exists() or (Path(r) / "rows.csv").exists())]
    write_csv(out / "inventory.csv", inv)
    utt, evs, fun, dialogs = d2()
    write_csv(out / "d2_utterances.csv", utt)
    write_csv(out / "d2_evidence.csv", evs)
    write_csv(out / "d2_dialog_funnel.csv", fun)
    conds = sorted({f["condition"] for f in fun})
    cost = defaultdict(float)
    burden = defaultdict(lambda: Counter())
    for d in dialogs.values():
        cost[d["condition"]] += float(d.get("api_cost_usd") or 0)
        burden[d["condition"]]["revise"] += int(d.get("revise") or 0)
        burden[d["condition"]]["revise_after_amb"] += int(d.get("revise_after_amb") or 0)
        burden[d["condition"]]["revise_before_amb"] += int(d.get("revise_before_amb") or 0)
        burden[d["condition"]]["clarification"] += int(d.get("clarification") or 0)
        burden[d["condition"]]["max_turns"] += int(d.get("stop_reason") == "max_turns")
        burden[d["condition"]]["dialogs"] += 1
    summary = {
        "version": VERSION, "source": str(D2.relative_to(DOC)), "use": "開発用（新方式の未見評価ではない）",
        "utterances": {"total": len(utt), "by_category": dict(Counter(u["category"] for u in utt)),
                       "by_category_sub": dict(Counter(f"{u['category']}/{u['sub']}" for u in utt)),
                       "by_persona_category": {p: dict(Counter(u["category"] for u in utt if u["persona"] == p)) for p in sorted({u["persona"] for u in utt})},
                       "with_interpretation_record": sum(u["has_interpretation_record"] for u in utt),
                       "model_items": sum(u["model_evidence_items"] for u in utt), "kept": sum(u["kept_evidence"] for u in utt),
                       "dropped": sum(u["dropped_evidence"] for u in utt),
                       "dropped_reasons": dict(Counter(x for u in utt for x in (u["dropped_reasons"] or "").split() if x))},
        "evidence": {"total": len(evs), "by_source": dict(Counter(e["source_category"] for e in evs)),
                     "by_consistency": dict(Counter(e["eval_consistency"] for e in evs)),
                     "by_scope_status": dict(Counter(f"{e['scope']}:{e['final_status']}" for e in evs)),
                     "consistent_by_source_scope_status": dict(Counter(f"{e['source_category']}|{e['scope']}|{e['final_status']}" for e in evs
                                                                      if e["eval_consistency"] == "consistent")),
                     "from_confirmation_answer": sum(e["source_category"] == "confirmation_answer" for e in evs)},
        "funnel_by_condition": {c: dict(Counter(f["stop_stage"] for f in fun if f["condition"] == c)) for c in conds},
        "funnel_by_persona": {p: dict(Counter(f["stop_stage"] for f in fun if f["persona"] == p)) for p in sorted({f["persona"] for f in fun})},
        "pure_operations_agreeing_before_delegation": {"dialogs_with_any": sum(1 for f in fun if f["pure_ops_agreeing_before"] > 0),
                                                         "total": sum(f["pure_ops_agreeing_before"] for f in fun)},
        "burden_by_condition": {c: dict(v) for c, v in burden.items()},
        "cost_usd_by_condition": {c: round(v, 4) for c, v in cost.items()},
        "inventory_runs": len(inv), "inventory_not_restorable": [i["run"] for i in inv if not i["restorable_raw_llm_output"] and i["kind_guess"] == "real_or_unknown"],
        "note": "区分は Claude の規則による粗い符号化（人の確認前）。評価上の好みは研究者の仮定。各セル 1 対話。"}
    sens_rows, sens = d2_distance_sensitivity()
    write_csv(out / "d2_distance_sensitivity.csv", sens_rows)
    summary["distance_sensitivity_free"] = sens
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("funnel_by_condition", "evidence")}, ensure_ascii=False, indent=1))
    return summary


if __name__ == "__main__":
    main()
