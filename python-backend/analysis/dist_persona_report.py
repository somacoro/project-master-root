"""距離方式のペルソナ評価の集計。版: dist-persona-report-v3（2026-12-02、実行前に固定・凍結の対象）。計画 api_plan_2026-12-02.md §3〜§5
  v3（v2 からの変更。方式・主指標・基準値は同じ）: 採点の単位を課題とし、採用規則を課題単位で具体化した（TASK_RULE）。
  S 自身の規則違反（s_rule_violations）と評価上の意味に反する誤転用（s_semantic_misuse）を別の列・別の項目で出す（後者は門にしない）。
  実行の停止（meta.json の stop）を報告に含める。
  python analysis/dist_persona_report.py <run_dir> [<run_dir> ...]     # 試行ごとの run をまとめて集計できる

- 予定された対話（meta.json の scheduled）を単位にし、試行の採用規則を固定: 完了した試行のうち最後のもの（技術的失敗の後に1回だけやり直す）。
  良い結果を選ぶ規則は無い。完了した試行が無い対話は not_run（中断のまま・予算停止を含む）。
- 主指標: 予定された評価機会（区間が定義された課題）のうち、最初の委任要求が正しく処理され、提示案が評価区間に入った割合。
  未実行・未到達・初回失敗は成功 0 として分母に残す。到達・解釈・選択を合わせた指標で、距離の選択だけの性能ではない。
- 未実行・やり直し待ちの技術的失敗がある評価は complete=false とし、判定（S 対 N の基準）を出さない。
- H・M は強い比較対象として同じ表に並べる（全条件への勝利は進行条件にしない）。H・M の内部監査は not_auditable で、誤転用 0 とは数えない。
- 各セル 1〜2 対話の記述統計。有意差・一般的な優位・人への有効性は言わない。
v3.1（2026-12-03、集計の入力の検証だけの修正。採用規則・主指標・基準は v3 と同じ。追補 freeze_addendum_2026-12-03.md）:
- run ごとに正規予定（canonical_schedule.json）があればそれを予定とする（meta.json の scheduled は実行の履歴）。
  行の dialog_id が正規予定に無い、または行の trial 列が dialog_id の試行と違う行は除外し、除外表に残す（原記録は消さない）。
- 送信前の開始不能（start_blocked_pre_send: 全役割で外部送信 0・応答 0）は試行に数えない（開始の履歴として別表に残す）。
- 同じ予定・同じ対話の行が複数の run にある場合は、無言で採用・上書きせず中止する。
"""
import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

VERSION = "dist-persona-report-v3.1"
CANON = "canonical_schedule.json"
TASKS = ("task1", "task2")
CONDS = ("no_preference", "distance_S", "history_llm", "context_memory_llm")
GROUPS = ("appropriate_transfer", "misuse_suppression", "object_specific_lasting", "no_evidence_expected", "undefined_interval")
MAX_ATTEMPTS = 2
TECH_STOPS = {"budget", "network", "consecutive_failures"}
UNOBSERVED = {"not_run", "not_reached_technical", "technical_failure"}
TASK_RULE = ("採点の単位は課題（予定された対話×課題1・2）。予定された対話ごとに最後に完了した試行だけを採用し、その試行で観測された"
             "課題の結果を残す。技術的な理由で観測できなかった課題（not_reached_technical・technical_failure）と未実行（not_run）は"
             "成功 0 として分母に残す。初回と再試行の課題を組み合わせない（再試行の課題1が初回より悪くても再試行を採る）。"
             "最初の委任の結果が技術的な停止の前に決まっていた課題は観測済みとし、負担（訂正・確認）は打ち切りの印を付けて含める")
# 運用上の暫定基準（api_plan_2026-12-02.md §4。実証済みの基準ではない）
CRIT = {"main_min_gain": 0.10, "reach_max_drop": 0.05, "turnlimit_max_rise": 0.05, "corrections_max_rise": 0.5, "questions_max_rise": 0.5}


def run_view(run):
    """1つの run の予定と、採点に使う行・除外した行・開始不能の行（v3.1）。原記録は変えない。"""
    run = Path(run)
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
    canon = json.loads((run / CANON).read_text(encoding="utf-8")) if (run / CANON).exists() else None
    sched = list(canon["scheduled"]) if canon else list(dict.fromkeys(meta.get("scheduled") or []))
    ss = set(sched)
    legacy = {(x["dialog_id"], str(x["attempt"])) for x in (canon or {}).get("start_blocked_pre_send", [])}
    raw = list(csv.DictReader(open(run / "dialogs.csv", encoding="utf-8-sig"))) if (run / "dialogs.csv").exists() else []
    rows, excluded, blocked = [], [], []
    for r in raw:
        did = r["dialog_id"]
        key = {"run": str(run), "dialog_id": did, "attempt": r.get("attempt", ""), "session_id": r.get("session_id", ""), "trial": r.get("trial", ""),
               "technical_failure": r.get("technical_failure", ""), "api_calls_attempt": r.get("api_calls_attempt", "")}
        if did not in ss or f"t{r.get('trial')}" != did.rsplit("/", 1)[-1]:
            excluded.append({**key, "reason": "not_in_canonical_schedule" if did not in ss else "trial_column_mismatch"})
            continue
        if str(r.get("start_blocked_pre_send", "0")) == "1" or (did, str(r.get("attempt", "0"))) in legacy:
            blocked.append({**key, "reason": "start_blocked_pre_send（全役割で外部送信0・応答0。試行に数えない）"})
            continue
        rows.append({**r, "_run": str(run)})
    return {"run": str(run), "meta": meta, "canonical": bool(canon), "scheduled": sched, "rows": rows, "excluded_rows": excluded,
            "start_blocked": blocked}


def load(runs, info=None):
    sched, rows, prog = [], [], []
    owner_s, owner_r = {}, {}
    for run in runs:
        v = run_view(run)
        for did in v["scheduled"]:
            if owner_s.setdefault(did, v["run"]) != v["run"]:
                raise SystemExit(f"同じ予定 {did} が複数の run（{owner_s[did]}・{v['run']}）にある。無言で採用・上書きしない（正規予定を確認する）")
        for r in v["rows"]:
            if owner_r.setdefault(r["dialog_id"], v["run"]) != v["run"]:
                raise SystemExit(f"同じ対話 {r['dialog_id']} の行が複数の run にある。無言で採用・上書きしない")
        sched += v["scheduled"]
        rows += v["rows"]
        meta = v["meta"]
        for st in meta.get("stops_history") or ([meta["stop"]] if meta.get("stop") else []):
            prog.append({"status": "run_stopped_meta", "run": v["run"], **st})
        if (Path(run) / "progress.jsonl").exists():
            prog += [json.loads(l) for l in open(Path(run) / "progress.jsonl", encoding="utf-8")]
        if info is not None:
            info.setdefault("runs", []).append({"run": v["run"], "canonical_schedule": v["canonical"], "scheduled": len(v["scheduled"]),
                                                "rows_used": len(v["rows"])})
            info.setdefault("excluded_rows", []).extend(v["excluded_rows"])
            info.setdefault("start_blocked_pre_send", []).extend(v["start_blocked"])
    return list(dict.fromkeys(sched)), rows, prog


def adopt(sched, rows):
    """予定ごとに採用する試行（最後に完了した試行）。戻り値 {dialog_id: row or None}, 状態の数。"""
    by = defaultdict(list)
    for r in rows:
        by[r["dialog_id"]].append(r)
    out, status = {}, Counter()
    for did in sched:
        att = sorted(by.get(did, []), key=lambda r: int(r.get("attempt") or 0))
        if not att:
            out[did] = None
            status["not_run"] += 1
            continue
        last = att[-1]
        out[did] = last
        if last["technical_failure"] == "1":
            status["technical_final" if len(att) >= MAX_ATTEMPTS else "technical_retry_pending"] += 1
        else:
            status["completed"] += 1
        if len(att) > 1:
            status["retried"] += 1
    return out, status


def opportunities(sched, adopted, truth_groups):
    """課題ごとの評価機会（予定 × 2 課題）。未実行は outcome=not_run。"""
    ops = []
    for did in sched:
        pid, lay, cond, trial = did.split("/")
        r = adopted[did]
        for t in TASKS:
            g = truth_groups[pid][t]
            o = {"dialog_id": did, "persona": pid, "layout": lay, "condition": cond, "trial": trial, "task": t, "group": g,
                 "defined": int(g != "undefined_interval")}
            if r is None:
                o.update(outcome="not_run", success=0, reached=0, observed=0, truncated_by_technical=0, adopted_attempt="")
            else:
                g_ = lambda k, d=None: r.get(f"{t}_{k}", d)
                o.update(outcome=g_("outcome") or "not_reached_technical", success=int(g_("success") or 0) if o["defined"] else "",
                         reached=int(g_("outcome") == "ok"), requested=int(bool(g_("opportunity_request_id"))),
                         turn_limit=int(g_("turn_limit") or 0), corrections=float(g_("corrections") or 0),
                         q_new=float(g_("questions_new") or 0), q_reshown=float(g_("questions_reshown") or 0), q_answered=float(g_("questions_answered") or 0),
                         in_interval=g_("in_interval", ""), violation_m=g_("violation_m", ""), accepted_as_is=g_("first_delegation_accepted_as_is", ""),
                         covered=g_("covered", ""), constraint_violations=int(g_("constraint_violations") or 0),
                         s_rule_violation=g_("s_rule_violation", ""), misuse=g_("misuse", ""), missed=g_("missed_applicable", ""), audit=g_("audit", ""),
                         evidence_before=int(g_("evidence_before_opportunity") or 0), stop=g_("stop", ""),
                         cost=float(r.get("api_cost_usd") or 0) / 2, ambiguous=g_("ambiguous_b2_utterances", ""),
                         opportunity_class=g_("opportunity_class", ""), adopted_attempt=r.get("attempt", ""))
                o["observed"] = int(o["outcome"] not in UNOBSERVED)
                o["truncated_by_technical"] = int(o["observed"] and (g_("stop") in TECH_STOPS or g_("stop") == "not_started"))
                if not o["defined"]:
                    o["success"] = ""
            ops.append(o)
    return ops


def _rate(xs):
    return round(sum(xs) / len(xs), 4) if xs else None


def _mean(xs):
    xs = [float(x) for x in xs if x not in ("", None)]
    return round(sum(xs) / len(xs), 4) if xs else None


def summarize(ops):
    allr = ops
    dfn = [o for o in ops if o["defined"]]
    reached_def = [o for o in dfn if o["reached"]]
    req = [o for o in ops if o.get("requested")]
    return {"opportunities": len(allr), "defined": len(dfn), "not_run": sum(o["outcome"] == "not_run" for o in allr),
            "main_success": sum(o["success"] for o in dfn), "main_rate": _rate([o["success"] for o in dfn]),
            "reach_rate": _rate([o["reached"] for o in allr]),
            "interpretation_success_rate": _rate([o["reached"] for o in req]), "requested": len(req),
            "in_interval_when_reached": _rate([int(o["in_interval"]) for o in reached_def if o["in_interval"] != ""]),
            "turn_limit_rate": _rate([o.get("turn_limit", 0) for o in allr]),
            "corrections_mean": _mean([o.get("corrections", "") for o in allr if o["outcome"] != "not_run"]),
            "questions_new_plus_reshown_mean": _mean([o.get("q_new", 0) + o.get("q_reshown", 0) for o in allr if o["outcome"] != "not_run"]),
            "questions_new_mean": _mean([o.get("q_new", "") for o in allr if o["outcome"] != "not_run"]),
            "questions_reshown_mean": _mean([o.get("q_reshown", "") for o in allr if o["outcome"] != "not_run"]),
            "questions_answered_mean": _mean([o.get("q_answered", "") for o in allr if o["outcome"] != "not_run"]),
            "constraint_violations": sum(o.get("constraint_violations", 0) for o in allr),
            "s_rule_violations": sum(int(o["s_rule_violation"]) for o in allr if o.get("s_rule_violation") not in ("", None)),
            # 評価上の意味に反する誤転用（S だけ監査可能。解釈の誤りでも起こり得るので門にしない）。規則違反 0 から誤転用 0 を言わない
            "s_audited_tasks": sum(1 for o in allr if o.get("audit") == "auditable"),
            "s_semantic_misuse": sum(int(o["misuse"]) for o in allr if o.get("audit") == "auditable" and o.get("misuse") not in ("", None)),
            "s_missed_applicable": sum(int(o["missed"]) for o in allr if o.get("audit") == "auditable" and o.get("missed") not in ("", None)),
            "unobserved_tasks": sum(1 for o in allr if not o.get("observed", 1)),
            "truncated_by_technical_tasks": sum(int(o.get("truncated_by_technical", 0)) for o in allr),
            "aux_violation_m_when_reached": _mean([o["violation_m"] for o in reached_def]),
            "aux_accepted_as_is_when_reached": _mean([o["accepted_as_is"] for o in reached_def]),
            "aux_covered_when_reached": _mean([o["covered"] for o in reached_def]),
            "aux_cost_usd": round(sum(o.get("cost", 0) for o in allr), 4),
            "outcomes": dict(Counter(o["outcome"] for o in allr))}


def audit_table(ops):
    out = []
    for c in CONDS:
        v = [o for o in ops if o["condition"] == c and o["reached"]]
        a = Counter(o["audit"] for o in v)
        row = {"condition": c, "reached": len(v), "auditable": a.get("auditable", 0), "not_auditable": a.get("not_auditable", 0),
               "no_learning": a.get("no_learning", 0)}
        if a.get("auditable"):
            aud = [o for o in v if o["audit"] == "auditable"]
            row.update(misuse=sum(int(o["misuse"] or 0) for o in aud), missed_applicable=sum(int(o["missed"] or 0) for o in aud),
                       s_rule_violation=sum(int(o["s_rule_violation"] or 0) for o in aud))
        else:
            row.update(misuse="", missed_applicable="", s_rule_violation="",
                       note="内部状態を監査できない（誤転用 0 ではない）" if c in ("history_llm", "context_memory_llm") else "")
        out.append(row)
    return out


def criteria(by_cond, complete):
    """S 対 N の運用上の暫定基準。未完了なら判定しない。"""
    S, N = by_cond.get("distance_S"), by_cond.get("no_preference")
    if not complete or not S or not N:
        return {"judged": False, "reason": "未実行・やり直し待ちがある、または S／N が無い"}
    n_def, n_all = S["defined"], S["opportunities"]
    need = math.ceil(round(CRIT["main_min_gain"] * n_def, 9))
    res = {"judged": True, "n_defined_per_condition": n_def, "n_tasks_per_condition": n_all,
           "main": {"S_minus_N": round(S["main_rate"] - N["main_rate"], 4), "success_diff": S["main_success"] - N["main_success"],
                    "required_success_diff": need, "pass": S["main_success"] - N["main_success"] >= need},
           "reach": {"N_minus_S": round(N["reach_rate"] - S["reach_rate"], 4), "pass": N["reach_rate"] - S["reach_rate"] <= CRIT["reach_max_drop"] + 1e-12},
           "turn_limit": {"S_minus_N": round(S["turn_limit_rate"] - N["turn_limit_rate"], 4),
                          "pass": S["turn_limit_rate"] - N["turn_limit_rate"] <= CRIT["turnlimit_max_rise"] + 1e-12},
           "corrections": {"S_minus_N": round(S["corrections_mean"] - N["corrections_mean"], 4),
                           "pass": S["corrections_mean"] - N["corrections_mean"] <= CRIT["corrections_max_rise"] + 1e-12},
           "questions": {"S_minus_N": round(S["questions_new_plus_reshown_mean"] - N["questions_new_plus_reshown_mean"], 4),
                         "pass": S["questions_new_plus_reshown_mean"] - N["questions_new_plus_reshown_mean"] <= CRIT["questions_max_rise"] + 1e-12},
           "constraint_violations_S": {"value": S["constraint_violations"], "pass": S["constraint_violations"] == 0},
           "s_rule_violations": {"value": S["s_rule_violations"], "pass": S["s_rule_violations"] == 0}}
    res["all_pass"] = all(v["pass"] for k, v in res.items() if isinstance(v, dict))
    res["reported_not_gated"] = {"s_semantic_misuse": S.get("s_semantic_misuse"), "s_missed_applicable": S.get("s_missed_applicable"),
                                 "s_audited_tasks": S.get("s_audited_tasks"),
                                 "note": "規則違反 0 は S が自分の規則どおりに証拠を使ったことだけを示す。評価上の意味に反する誤転用（解釈の誤りによるものを含む）は別に数え、0 でなくても門にしない。到達しなかった課題は監査されていない"}
    res["note"] = "運用上の暫定基準（実証済みの基準ではない）。合格でも人への有効性・修論の十分性は示さない。不合格も保存して原因を切り分ける"
    return res


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    runs = [Path(x) for x in argv]
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from plaza_backend.config import BACKEND_ROOT
    truth = json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]
    linfo = {}
    sched, rows, prog = load(runs, linfo)
    adopted, status = adopt(sched, rows)
    ops = opportunities(sched, adopted, {p: t["groups"] for p, t in truth.items()})
    complete = status.get("not_run", 0) == 0 and status.get("technical_retry_pending", 0) == 0
    by_cond = {c: summarize([o for o in ops if o["condition"] == c]) for c in CONDS if any(o["condition"] == c for o in ops)}
    tables = {"by_condition": by_cond,
              "by_condition_task": {f"{c}/{t}": summarize([o for o in ops if o["condition"] == c and o["task"] == t]) for c in by_cond for t in TASKS},
              "by_condition_group": {f"{c}/{g}": summarize([o for o in ops if o["condition"] == c and o["group"] == g]) for c in by_cond for g in GROUPS
                                     if any(o["group"] == g for o in ops)},
              "by_condition_persona": {f"{c}/{p}": summarize([o for o in ops if o["condition"] == c and o["persona"] == p]) for c in by_cond
                                       for p in sorted({o["persona"] for o in ops})},
              # 補助（因果の比較に使わない）: 機会の前に距離の評価が記録された課題だけ
              "aux_evidence_spoken_only": {c: summarize([o for o in ops if o["condition"] == c and o.get("evidence_before", 0) > 0]) for c in by_cond}}
    vs = {}
    for ref in ("no_preference", "history_llm", "context_memory_llm"):
        if "distance_S" in by_cond and ref in by_cond:
            S, X = by_cond["distance_S"], by_cond[ref]
            vs[f"S_minus_{ref}"] = {k: (round(S[k] - X[k], 4) if isinstance(S[k], (int, float)) and isinstance(X[k], (int, float)) else None)
                                    for k in ("main_rate", "reach_rate", "interpretation_success_rate", "in_interval_when_reached", "turn_limit_rate",
                                              "corrections_mean", "questions_new_plus_reshown_mean")}
    r2 = [o for o in ops if o["group"] == "undefined_interval"]
    stops = [p for p in prog if p.get("status") in ("run_stopped", "run_stopped_meta")]
    rep = {"version": VERSION, "runs": [str(r) for r in runs], "scheduled_dialogs": len(sched), "attempt_status": dict(status), "complete": complete,
           "scoring_unit": "task", "task_rule": TASK_RULE, "run_stops": stops, "inputs": linfo.get("runs", []),
           "excluded_rows": linfo.get("excluded_rows", []), "start_blocked_pre_send": linfo.get("start_blocked_pre_send", []),
           **tables, "differences": vs, "audit": audit_table(ops), "criteria_S_vs_N": criteria(by_cond, complete),
           "undefined_interval_R2_task2": {"tasks": len(r2), "outcomes": dict(Counter(o["outcome"] for o in r2)),
                                           "accepted_as_is_when_reached": _mean([o["accepted_as_is"] for o in r2 if o["reached"]]),
                                           "S_misuse_task_scope_after_expiry": sum(int(o.get("misuse") or 0) for o in r2 if o.get("audit") == "auditable")},
           "note": "各セルは 1〜2 対話。有意差・一般的な優位・人への有効性・修論の十分性は言わない。区間外距離・採否・被覆・費用は補助"}
    out = runs[0] / ("report_v3" if len(runs) == 1 else "report_v3_combined")
    out.mkdir(exist_ok=True)
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    keys = list(dict.fromkeys(k for o in ops for k in o))
    with open(out / "opportunities.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(ops)
    # 曖昧な発話の裁定用（条件を伏せる）。裁定結果は感度分析にだけ使い、主指標を置き換えない
    amb = [o for o in ops if o.get("ambiguous")]
    with open(out / "adjudication_blind.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item", "task", "utterances", "adjudication(delegation/concrete/other)"])
        for o in amb:
            w.writerow([hashlib.sha256((o["dialog_id"] + o["task"]).encode()).hexdigest()[:10], o["task"], o["ambiguous"], ""])
    with open(out / "adjudication_key.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item", "dialog_id", "task"])
        for o in amb:
            w.writerow([hashlib.sha256((o["dialog_id"] + o["task"]).encode()).hexdigest()[:10], o["dialog_id"], o["task"]])
    print(json.dumps({"complete": complete, "attempt_status": dict(status), "criteria": rep["criteria_S_vs_N"].get("all_pass")}, ensure_ascii=False))
    return rep


if __name__ == "__main__":
    main()
