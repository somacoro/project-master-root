"""b_llm_comparison の結果から、事前登録の比較（試行単位の勝ち・引き分け・負け）と図を作る（APIを呼ばない）。
使い方: python3 analysis/b_llm_report.py --run eval-structured-evaluation [--run eval-nl-evaluation]
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONDS = ["no_preference", "history_llm", "explicit_retained", "explicit_net"]
EXTRA = "explicit_direct"          # 2026-11-25 以降の run にだけある（旧 run の集計は変わらない）
LABEL = {"no_preference": "好み利用なし", "history_llm": "履歴LLM", "explicit_retained": "明示的選好状態(主)",
         "explicit_net": "明示的選好状態(案A)", "explicit_direct": "明示的選好状態(直接)", "oracle": "参照:最良"}
COLORS = {"no_preference": "#2a78d6", "history_llm": "#eb6834", "explicit_retained": "#1baf7a", "explicit_net": "#eda100", "explicit_direct": "#8f5fbf"}
SCENS = ["S_rel", "S_only", "S_side", "S_temp", "S_change", "S_corr"]


def load(run):
    d = ROOT / "doc" / "experiments" / "b_llm_comparison" / run
    rows = list(csv.DictReader(open(d / "fixed_input.csv", encoding="utf-8-sig")))
    T = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r["status"] == "ok":
            T[r["trial"]][r["condition"]].append(float(r["gap_to_best"]))
    return d, rows, {t: {c: sum(v) / len(v) for c, v in cs.items()} for t, cs in T.items()}


def wtl(T, a, b, trials):
    w = t_ = l = 0
    for t in trials:
        if a not in T[t] or b not in T[t]:
            continue
        x, y = T[t][a], T[t][b]
        w, t_, l = (w + 1, t_, l) if x < y - 1e-9 else ((w, t_, l + 1) if x > y + 1e-9 else (w, t_ + 1, l))
    return w, t_, l


def report(run):
    global CONDS
    d, rows, T = load(run)
    present = {r["condition"] for r in rows if r["status"] == "ok"}
    CONDS = [c for c in ["no_preference", "history_llm", "explicit_retained", "explicit_net", EXTRA] if c in present]
    out = {"run": run, "pairs": {}, "by_scenario": {}}
    srel = [t for t in T if "/S_rel/" in t and "/none/" not in t]
    for a in CONDS:
        for b in CONDS:
            if a >= b:
                continue
            for x, y in ((a, b), (b, a)):
                w, t_, l = wtl(T, x, y, srel)
                n = w + t_ + l
                mx = sum(T[t][x] for t in srel if x in T[t]) / max(1, sum(1 for t in srel if x in T[t]))
                my = sum(T[t][y] for t in srel if y in T[t]) / max(1, sum(1 for t in srel if y in T[t]))
                out["pairs"][f"{x}_vs_{y}"] = {"n": n, "win": w, "tie": t_, "loss": l, "mean_gap_x": round(mx, 4),
                                                "mean_gap_y": round(my, 4),
                                                "prereg_improves": bool(n) and mx < my and l <= 0.1 * n}
    for sc in SCENS + ["none"]:
        ts = [t for t in T if (f"/{sc}/" in t and "/none/" not in t) or (sc == "none" and "/none/" in t)]
        if ts:
            out["by_scenario"][sc] = {"n": len(ts), **{c: round(sum(T[t][c] for t in ts if c in T[t]) /
                                                              max(1, sum(1 for t in ts if c in T[t])), 4) for c in CONDS}}
    hist = defaultdict(list)
    for r in rows:
        if r["condition"] == "history_llm" and r["status"] == "ok":
            hist[r["trial"]].append(r["candidate_id"])
    multi = [v for v in hist.values() if len(v) > 1]
    out["history_repeat_agreement"] = f"{sum(1 for v in multi if len(set(v)) == 1)}/{len(multi)}" if multi else "n/a"
    (d / "report.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    svg(d, out)
    return out


def svg(d, out):
    data = out["by_scenario"]
    scens = [s for s in SCENS if s in data]
    ymax = max([data[s][c] for s in scens for c in CONDS] + [0.1]) * 1.15
    W, H, left, top, ph = 900, 380, 60, 60, 260
    gw = (W - left - 20) / len(scens)
    bw = (gw - 16) / len(CONDS)
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Hiragino Sans, sans-serif">',
         '<style>.t{font-size:13px;fill:#1f1f1e;font-weight:600}.a{font-size:10px;fill:#6b6a63}.l{font-size:11px;fill:#3d3c37}</style>',
         f'<rect width="{W}" height="{H}" fill="#fcfcfb"/>',
         f'<text x="10" y="20" class="t">曖昧要求での最良候補との差 gap（小さいほど模擬選好に近い）{out["run"]}・profile≠none</text>']
    lx = 10
    for c in CONDS:
        p.append(f'<rect x="{lx}" y="32" width="12" height="12" rx="2" fill="{COLORS[c]}"/><text x="{lx + 16}" y="42" class="l">{LABEL[c]}</text>')
        lx += 30 + 13 * len(LABEL[c])
    for t in range(5):
        y = top + ph * (1 - t / 4)
        p.append(f'<line x1="{left}" x2="{W - 20}" y1="{y:.1f}" y2="{y:.1f}" stroke="#e4e3dd"/><text x="{left - 4}" y="{y + 4:.1f}" class="a" text-anchor="end">{ymax * t / 4:.2f}</text>')
    for i, s in enumerate(scens):
        gx = left + i * gw + 8
        p.append(f'<text x="{gx + (gw - 16) / 2:.1f}" y="{top + ph + 16}" class="a" text-anchor="middle">{s} (n={data[s]["n"]})</text>')
        for j, c in enumerate(CONDS):
            v = data[s][c]
            h = ph * v / ymax
            p.append(f'<rect x="{gx + j * bw + 1:.1f}" y="{top + ph - h:.1f}" width="{bw - 2:.1f}" height="{max(h, 0.5):.1f}" rx="2" fill="{COLORS[c]}"><title>{s} {LABEL[c]}: {v:.4f}</title></rect>')
    p.append("</svg>")
    (d / "gap_by_scenario.svg").write_text("\n".join(p), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="append", required=True)
    for run in ap.parse_args().run:
        o = report(run)
        print(run, json.dumps({k: v for k, v in o["pairs"].items() if v["prereg_improves"]}, ensure_ascii=False),
              "history agreement", o["history_repeat_agreement"])
