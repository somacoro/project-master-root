"""ペルソナ対話実験の集計（APIを呼ばない）。事前登録: doc/research/persona_experiment_prereg_2026-11-21.md
使い方: python3 analysis/persona_report.py --run eval-persona-sol-1
出力: report.json、by_condition.csv、representative_dialogs.md、delta_u_by_persona.svg
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONDS = ["no_preference", "history_llm", "explicit_state"]
LABEL = {"no_preference": "好み利用なし", "history_llm": "履歴LLM", "explicit_state": "明示的選好状態"}
COLORS = {"no_preference": "#2a78d6", "history_llm": "#eb6834", "explicit_state": "#1baf7a"}
TIE = 0.01


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    d = ROOT / "doc" / "experiments" / "persona_dialogue" / a.run
    rows = list(csv.DictReader(open(d / "dialogs.csv", encoding="utf-8-sig")))
    tr = [json.loads(l) for l in open(d / "transcripts.jsonl", encoding="utf-8")]
    for r in rows:
        for k in ("delta_u_star", "api_cost_usd"):
            r[k] = float(r[k])
        for k in ("turns", "accept", "reject", "revise", "say", "ambiguous_requests", "ambiguous_accepted",
                  "system_failed", "clarification", "persona_invalid", "learning_inputs"):
            r[k] = int(r[k])
    groups = defaultdict(dict)
    for r in rows:
        groups[(r["persona"], r["layout"], r["trial"])][r["condition"]] = r
    complete = {k: v for k, v in groups.items() if all(c in v for c in CONDS)}
    pairs = {}
    for x in CONDS:
        for y in CONDS:
            if x == y:
                continue
            w = t_ = l = 0
            for g in complete.values():
                dx, dy = g[x]["delta_u_star"], g[y]["delta_u_star"]
                w, t_, l = (w + 1, t_, l) if dx > dy + TIE else ((w, t_, l + 1) if dx < dy - TIE else (w, t_ + 1, l))
            n = len(complete)
            mx = sum(g[x]["delta_u_star"] for g in complete.values()) / max(1, n)
            my = sum(g[y]["delta_u_star"] for g in complete.values()) / max(1, n)
            pairs[f"{x}_vs_{y}"] = {"n_groups": n, "win": w, "tie": t_, "loss": l, "mean_dU_x": round(mx, 4),
                                    "mean_dU_y": round(my, 4), "prereg_improves": bool(n) and mx > my and l <= 0.1 * n}
    by_cond = []
    for c in CONDS:
        rs = [r for r in rows if r["condition"] == c]
        if not rs:
            continue
        n = len(rs)
        by_cond.append({"condition": c, "dialogs": n,
                        "mean_delta_u_star": round(sum(r["delta_u_star"] for r in rs) / n, 4),
                        "finish": sum(1 for r in rs if r["stop_reason"] == "finish"),
                        "max_turns": sum(1 for r in rs if r["stop_reason"] == "max_turns"),
                        "mean_turns": round(sum(r["turns"] for r in rs) / n, 2),
                        "mean_revise": round(sum(r["revise"] for r in rs) / n, 2),
                        "mean_reject": round(sum(r["reject"] for r in rs) / n, 2),
                        "ambiguous_requests": sum(r["ambiguous_requests"] for r in rs),
                        "ambiguous_accepted": sum(r["ambiguous_accepted"] for r in rs),
                        "system_failed": sum(r["system_failed"] for r in rs),
                        "clarifications": sum(r["clarification"] for r in rs),
                        "persona_invalid": sum(r["persona_invalid"] for r in rs),
                        # 旧名 dialogs_with_learning は採用編集の有無だけを数えていた（学習の有無ではない）
                        "dialogs_with_adopted_edit": sum(1 for r in rs if r["learning_inputs"] > 0),
                        **({"dialogs_with_effective_update": sum(1 for r in rs if int(r["effective_updates"]) > 0),
                            "dialogs_with_nonzero_final_weight": sum(int(r["nonzero_final_weight"]) for r in rs),
                            "dialogs_state_before_first_amb": sum(1 for r in rs if float(r.get("first_amb_state_norm") or 0) >= 1e-3),
                            "mean_revise_before_amb": round(sum(int(r["revise_before_amb"]) for r in rs) / n, 2),
                            "mean_revise_after_amb": round(sum(int(r["revise_after_amb"]) for r in rs) / n, 2),
                            "mean_first_amb_gap": round(sum(float(r["first_amb_gap"]) for r in rs if r.get("first_amb_gap")) /
                                                        max(1, sum(1 for r in rs if r.get("first_amb_gap"))), 4)}
                           if "effective_updates" in rs[0] else {}),
                        "cost_usd": round(sum(r["api_cost_usd"] for r in rs), 4)})
    with open(d / "by_condition.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(by_cond[0]))
        w.writeheader()
        w.writerows(by_cond)
    by_persona = defaultdict(dict)
    for (p, lay, t), g in complete.items():
        for c in CONDS:
            by_persona[p].setdefault(c, []).append(g[c]["delta_u_star"])
    by_persona = {p: {c: round(sum(v) / len(v), 4) for c, v in cs.items()} for p, cs in by_persona.items()}
    diag = defaultdict(int)
    for r in rows:
        for x in (r["diagnostics"] or "").split():
            diag[x.split("(")[0].split(":")[0]] += 1
    # 好み表明が失敗した手番（共通処理の不具合の検出用）
    pref_fail = [t for t in tr if (t.get("persona_response") or {}).get("decision") == "say" and (t.get("system") or {}).get("status") == "failed"
                 and any(k in (t["persona_response"].get("utterance") or "") for k in ("好き", "嫌", "いい", "空けて"))]
    rep = {"run": a.run, "n_dialogs": len(rows), "complete_groups": len(complete), "pairs": pairs,
           "by_condition": by_cond, "mean_delta_u_by_persona": by_persona, "diagnostics_counts": dict(diag),
           "preference_turns_failed": [{"dialog": t["dialog_id"], "turn": t["turn"], "utterance": t["persona_response"]["utterance"],
                                        "code": t["system"].get("code")} for t in pref_fail]}
    (d / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    write_examples(d, rows, tr)
    svg(d, by_persona)
    print(json.dumps({k: v for k, v in rep.items() if k in ("n_dialogs", "complete_groups", "pairs", "by_condition",
                                                          "mean_delta_u_by_persona", "diagnostics_counts")},
                     ensure_ascii=False, indent=1))
    print("preference turns failed:", len(pref_fail))


def write_examples(d, rows, tr):
    """代表例: 各条件で ΔU* 最大・最小の対話と、失敗・診断のある対話。"""
    pick = []
    for c in CONDS:
        rs = sorted([r for r in rows if r["condition"] == c], key=lambda r: r["delta_u_star"])
        if rs:
            pick += [(f"{LABEL[c]}: ΔU* 最小", rs[0]), (f"{LABEL[c]}: ΔU* 最大", rs[-1])]
    flagged = [r for r in rows if "accepted_against_own_pref" in (r["diagnostics"] or "") or r["system_failed"] > 1]
    pick += [("診断・失敗あり", r) for r in flagged[:3]]
    lines = ["# 代表的な対話（評価用の記録。利用者役の非公開理由を含む）", ""]
    by = defaultdict(list)
    for t in tr:
        by[t["dialog_id"]].append(t)
    for title, r in pick:
        lines += [f"## {title}: {r['dialog_id']}", f"ΔU*={r['delta_u_star']}、停止={r['stop_reason']}、診断={r['diagnostics']}", ""]
        for t in by[r["dialog_id"]]:
            pr = t.get("persona_response") or {}
            sysr = t.get("system") or {}
            lines.append(f"- T{t['turn']} 利用者: {pr.get('decision')} 「{pr.get('utterance') or ''}」 "
                         f"（非公開理由: {(pr.get('private_reason') or '')[:60]}）")
            if sysr:
                lines.append(f"  - システム: {sysr.get('status')} {sysr.get('code') or ''} {sysr.get('relation') or ''}")
        lines.append("")
    (d / "representative_dialogs.md").write_text("\n".join(lines), encoding="utf-8")


def svg(d, by_persona):
    ps = sorted(by_persona)
    vals = [v for p in ps for v in by_persona[p].values()]
    lo, hi = min(vals + [0]) * 1.15, max(vals + [0.1]) * 1.15
    W, H, left, top, ph = 900, 380, 60, 60, 260
    gw = (W - left - 20) / len(ps)
    bw = (gw - 16) / len(CONDS)
    y = lambda v: top + ph * (hi - v) / (hi - lo)
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Hiragino Sans, sans-serif">',
         '<style>.t{font-size:13px;fill:#1f1f1e;font-weight:600}.a{font-size:10px;fill:#6b6a63}.l{font-size:11px;fill:#3d3c37}</style>',
         f'<rect width="{W}" height="{H}" fill="#fcfcfb"/>',
         '<text x="10" y="20" class="t">ペルソナ対話: 評価用効用の変化 ΔU*（大きいほど模擬選好に近づいた。配置3つの平均、1試行）</text>']
    lx = 10
    for c in CONDS:
        p.append(f'<rect x="{lx}" y="32" width="12" height="12" rx="2" fill="{COLORS[c]}"/><text x="{lx + 16}" y="42" class="l">{LABEL[c]}</text>')
        lx += 150
    for i in range(5):
        v = lo + (hi - lo) * i / 4
        p.append(f'<line x1="{left}" x2="{W - 20}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#e4e3dd"/><text x="{left - 4}" y="{y(v) + 4:.1f}" class="a" text-anchor="end">{v:+.2f}</text>')
    p.append(f'<line x1="{left}" x2="{W - 20}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="#9a9a94"/>')
    for i, pid in enumerate(ps):
        gx = left + i * gw + 8
        p.append(f'<text x="{gx + (gw - 16) / 2:.1f}" y="{top + ph + 16}" class="a" text-anchor="middle">{pid}</text>')
        for j, c in enumerate(CONDS):
            v = by_persona[pid].get(c)
            if v is None:
                continue
            y0, y1 = sorted((y(0), y(v)))
            p.append(f'<rect x="{gx + j * bw + 1:.1f}" y="{y0:.1f}" width="{bw - 2:.1f}" height="{max(y1 - y0, 0.5):.1f}" rx="2" fill="{COLORS[c]}"><title>{pid} {LABEL[c]}: {v:+.4f}</title></rect>')
    p.append("</svg>")
    (d / "delta_u_by_persona.svg").write_text("\n".join(p), encoding="utf-8")


if __name__ == "__main__":
    main()
