"""予備実験ログの集計。手順: doc/pilot/protocol.md

使い方:
  cd python-backend
  python3 analysis/pilot_analysis.py --data data/sessions --questionnaire ../doc/pilot/questionnaire_filled.csv --out ../doc/pilot/results
入力: セッションログ（参加者IDのメタ情報があるもの）、質問票CSV（任意）、pilot/tasks_eval.json（評価用の好み。編集システムは読まない）
出力: per_task.csv（参加者×課題）、by_condition.csv（条件別の平均と件数）、summary.md、questionnaire_by_condition.svg
練習課題（T0）は分析しない。technical_failure は質問票比較から除外して件数を報告。「判断できない」(NA)・空欄は欠損。
"""
import argparse
import csv
import json
import statistics
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
Q_ITEMS = ["Q1", "Q2", "Q3", "Q4"]
Q_LABEL = {"Q1": "指示反映", "Q2": "好み反映", "Q3": "満足", "Q4": "修正負担(高いほど負担)"}


def ts(e):
    return datetime.fromisoformat(e["timestamp"])


def read_session(d):
    ev = [json.loads(l) for l in open(d / "events.jsonl", encoding="utf-8")]
    start = next((e for e in ev if e["event_type"] == "session_started"), None)
    if start is None:
        return None
    meta = start.get("session_meta") or {}
    if not meta.get("participant_id"):
        return None
    return {"dir": d, "events": ev, "start": start, "meta": meta}


def metrics(sess, w_star_all, lam):
    ev, meta = sess["events"], sess["meta"]
    task = meta.get("task_id", "")
    first = ts(ev[0])
    last = ts(ev[-1])
    utt = [e for e in ev if e["event_type"] == "utterance_received" and e.get("utterance")]
    props = [e for e in ev if e["event_type"] == "proposal_presented"]
    fb = [e for e in ev if e["event_type"] == "feedback_received"]
    fails = [e for e in ev if e["event_type"] in ("failure", "clarification")]
    withdrawn = [e for e in ev if e["event_type"] == "proposal_withdrawn"]
    cands = {e["proposal_id"]: e for e in ev if e["event_type"] == "candidates_generated"}
    corrections = sum(1 for e in props if (e.get("intent") or {}).get("relative_to_preview"))
    ambiguous = [e for e in props if (e.get("intent") or {}).get("relation_id") == "relocate_free"]
    by_pid = {e["proposal_id"]: e for e in props}
    think = []
    for f in fb:
        p = by_pid.get(f.get("proposal_id"))
        if p:
            think.append((ts(f) - ts(p)).total_seconds())
    proc = [e.get("processing_ms") for e in props if e.get("processing_ms") is not None]
    learn = [e for e in ev if e["event_type"] == "learning_updated"]
    final_f = learn[-1]["learning_input"]["features_after"] if learn else None
    w_star = w_star_all.get(task)
    u_final = None
    if final_f is not None and w_star:
        u_final = sum(w_star[k] * (final_f.get(k) or 0.0) for k in w_star)
    accepted_amb = sum(1 for f in fb if f.get("decision") == "accept" and f.get("proposal_id") in {a["proposal_id"] for a in ambiguous})
    cond = sess["start"].get("selection_condition")
    mock = any(((c.get("selection") or {}).get("meta") or {}).get("mock") for c in cands.values())
    return {"participant_id": meta.get("participant_id"), "task_id": task, "condition_code": meta.get("condition_code", ""),
            "condition": cond, "learner_id": sess["start"].get("active_learner_id"), "ui_mode": meta.get("ui_mode", ""),
            "session_id": sess["start"]["session_id"], "history_llm_mock": mock,
            "n_utterances": len(utt), "n_proposals": len(props), "n_preview_corrections": corrections,
            "n_ambiguous_proposals": len(ambiguous), "accepted_ambiguous": accepted_amb,
            "n_accept": sum(1 for f in fb if f.get("decision") == "accept"),
            "n_reject": sum(1 for f in fb if f.get("decision") == "reject"), "n_withdraw": len(withdrawn),
            "n_fail_or_clarify": len(fails),
            "fail_codes": " ".join(sorted({str(e.get("code") or e.get("message", ""))[:30] for e in fails})),
            "task_time_s": round((last - first).total_seconds(), 1),
            "mean_think_time_s": round(statistics.mean(think), 2) if think else None,
            "mean_processing_ms": round(statistics.mean(proc), 1) if proc else None,
            "final_u_star_eval": round(u_final, 4) if u_final is not None else None}


def read_q(path):
    if not path or not Path(path).exists():
        return {}
    out = {}
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            out[(r["participant_id"], r["task_id"])] = r
    return out


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None      # NA・空欄は欠損


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data" / "sessions"))
    ap.add_argument("--questionnaire")
    ap.add_argument("--out", default=str(ROOT.parent / "doc" / "pilot" / "results"))
    a = ap.parse_args()
    ev_cfg = json.loads((ROOT / "pilot" / "tasks_eval.json").read_text(encoding="utf-8"))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sessions = [s for s in (read_session(d) for d in sorted(Path(a.data).iterdir()) if (d / "events.jsonl").exists()) if s]
    q = read_q(a.questionnaire)
    rows = []
    for s in sessions:
        m = metrics(s, ev_cfg["w_star"], ev_cfg["lambda_eval"])
        if m["task_id"] in ("T0", ""):
            continue
        qr = q.get((m["participant_id"], m["task_id"]), {})
        m["end_reason"] = qr.get("end_reason", "")
        for it in Q_ITEMS:
            m[it] = num(qr.get(it))
        m["excluded"] = m["end_reason"] == "technical_failure"
        rows.append(m)
    if not rows:
        print("参加者IDつきのセッションがありません", file=sys.stderr)
        sys.exit(1)
    keys = list(rows[0])
    with open(out / "per_task.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    agg = defaultdict(list)
    for r in rows:
        agg[r["condition"]].append(r)
    cond_rows = []
    for cond, rs in sorted(agg.items()):
        inc = [r for r in rs if not r["excluded"]]
        row = {"condition": cond, "n_tasks": len(rs), "n_excluded_technical": len(rs) - len(inc),
               "n_with_mock_history_llm": sum(1 for r in rs if r["history_llm_mock"])}
        for k in ("n_utterances", "n_preview_corrections", "n_reject", "n_withdraw", "n_fail_or_clarify",
                  "task_time_s", "mean_think_time_s", "mean_processing_ms", "final_u_star_eval"):
            vals = [r[k] for r in inc if r[k] is not None]
            row[f"mean_{k}"] = round(statistics.mean(vals), 3) if vals else None
        for it in Q_ITEMS:
            vals = [r[it] for r in inc if r[it] is not None]
            row[f"{it}_mean"] = round(statistics.mean(vals), 2) if vals else None
            row[f"{it}_n"] = len(vals)
        cond_rows.append(row)
    with open(out / "by_condition.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(cond_rows[0]))
        w.writeheader()
        w.writerows(cond_rows)
    lines = ["# 予備実験 集計（自動生成）", "",
             f"- セッション数（本課題）: {len(rows)}、参加者: {len({r['participant_id'] for r in rows})}",
             "- 件数が少ないため統計的な結論は出さない。平均は記述のみ。",
             "- 履歴LLMがモックのセッション（評価対象外）: " + str(sum(1 for r in rows if r['history_llm_mock'])), "",
             "| 条件 | 課題数 | 除外 | 発話 | 訂正 | 失敗・確認 | 課題時間s | " + " | ".join(Q_LABEL[i] for i in Q_ITEMS) + " |",
             "|---|---|---|---|---|---|---|" + "---|" * len(Q_ITEMS)]
    for r in cond_rows:
        lines.append(f"| {r['condition']} | {r['n_tasks']} | {r['n_excluded_technical']} | {r['mean_n_utterances']} | "
                     f"{r['mean_n_preview_corrections']} | {r['mean_n_fail_or_clarify']} | {r['mean_task_time_s']} | "
                     + " | ".join(f"{r[i + '_mean']} (n={r[i + '_n']})" for i in Q_ITEMS) + " |")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_svg(out, cond_rows)
    print(f"wrote {out}")


def write_svg(out, cond_rows):
    colors = {"no_preference": "#2a78d6", "history_llm": "#eb6834", "explicit_state": "#1baf7a"}
    labels = {"no_preference": "好み利用なし", "history_llm": "履歴LLM", "explicit_state": "明示的選好状態"}
    W, H, left, top, ph = 760, 340, 50, 60, 220
    gw = (W - left - 20) / len(Q_ITEMS)
    bw = (gw - 20) / max(1, len(cond_rows))
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Hiragino Sans, sans-serif">',
           '<style>.t{font-size:13px;fill:#1f1f1e;font-weight:600}.a{font-size:10px;fill:#6b6a63}.l{font-size:11px;fill:#3d3c37}</style>',
           f'<rect width="{W}" height="{H}" fill="#fcfcfb"/>', '<text x="10" y="20" class="t">質問票の平均（1〜7、記述のみ。n は各棒の title）</text>']
    lx = 10
    for c in cond_rows:
        col = colors.get(c["condition"], "#888")
        svg.append(f'<rect x="{lx}" y="32" width="12" height="12" rx="2" fill="{col}"/><text x="{lx + 16}" y="42" class="l">{labels.get(c["condition"], c["condition"])}</text>')
        lx += 140
    for t in range(1, 8):
        y = top + ph * (1 - (t - 1) / 6)
        svg.append(f'<line x1="{left}" x2="{W - 20}" y1="{y:.1f}" y2="{y:.1f}" stroke="#e4e3dd"/><text x="{left - 4}" y="{y + 4:.1f}" class="a" text-anchor="end">{t}</text>')
    for i, it in enumerate(Q_ITEMS):
        gx = left + i * gw + 10
        svg.append(f'<text x="{gx + (gw - 20) / 2:.1f}" y="{top + ph + 16}" class="a" text-anchor="middle">{Q_LABEL[it]}</text>')
        for j, c in enumerate(cond_rows):
            v = c.get(f"{it}_mean")
            if v is None:
                continue
            h = ph * (v - 1) / 6
            svg.append(f'<rect x="{gx + j * bw + 1:.1f}" y="{top + ph - h:.1f}" width="{bw - 2:.1f}" height="{max(h, 0.5):.1f}" rx="2" '
                       f'fill="{colors.get(c["condition"], "#888")}"><title>{labels.get(c["condition"])} {Q_LABEL[it]}: {v} (n={c[it + "_n"]})</title></rect>')
    svg.append("</svg>")
    (out / "questionnaire_by_condition.svg").write_text("\n".join(svg), encoding="utf-8")


if __name__ == "__main__":
    main()
