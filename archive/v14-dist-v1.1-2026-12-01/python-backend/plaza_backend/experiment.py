"""共通記録による学習方式の比較（A評価: 同じ採用記録を各学習器へ再生）。

1. 各（初期配置 × シナリオ）を、使用中の学習器 no_update のセッションで1回だけ実行して記録する。
   no_update は重み0なので提案は学習方式に依存せず、全方式に同一の採用記録を与えられる。
2. 記録された learning_inputs を4方式に再生する:
   no_update / no_separation / explicit_retained_delta（direction_guard=true, 既定）/
   explicit_guard_off（direction_guard=false。別設定、既定は変更しない）
3. CSV と SVG 図を出力する。

「理想」ラベルは設計者が付けた評価用の人手ラベル。利用者の真の選好を観測したものではない。
後続提案への反映（B評価）はこの比較に含まない（採用記録を固定しているため）。

使い方: python3 -m plaza_backend.experiment --out ../doc/experiments/learner_comparison
"""
import argparse
import copy
import csv
import json
import tempfile
from pathlib import Path

from .config import BACKEND_ROOT, load_config
from .learners import replay
from .session import SessionService

EXAMPLE = BACKEND_ROOT.parent / "doc" / "examples" / "scene.example.json"


def _layouts():
    base = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def variant(name, note, moves, extra=()):
        sc = copy.deepcopy(base)
        for o in sc["objects"]:
            if o["object_id"] in moves:
                o["position_m"]["x"], o["position_m"]["z"] = moves[o["object_id"]]
        for e in extra:
            sc["objects"].append(e)
        return {"layout_id": name, "note": note, "scene": sc}

    tree2 = copy.deepcopy(next(o for o in base["objects"] if o["object_id"] == "tree-001"))
    tree2.update(object_id="tree-002")
    tree2["position_m"] = {"x": 16.0, "y": 0, "z": 8.5}
    return [
        variant("L1_example", "examples の初期配置。bench-001 は木から4m", {}),
        variant("L2_near", "bench-001 が木から1.5m（木陰近接度の最大2.5mより近い）", {"bench-001": (6.5, 5.0),
                                                                                     "bench-002": (12.0, 8.0)}),
        variant("L3_two_trees", "樹木2本。bench-002 は tree-002 に近い", {"bench-002": (12.0, 8.0)}, [tree2]),
    ]


B1, B2 = ["bench-001"], ["bench-002"]
SCENARIOS = [
    {"id": "S1", "title": "明示的好み＋関連編集", "feature": "shade_proximity", "ideal": [("+", "木陰が好きと明言")],
     "steps": [("say", "木陰が好き", []), ("say", "このベンチを木へ近づけて", B1), ("accept",),
               ("say", "このベンチを木へ近づけて", B2), ("accept",)]},
    {"id": "S2", "title": "好みなしの局所編集", "feature": "shade_proximity", "ideal": [("0", "好みの言及なし")],
     "steps": [("say", "このベンチを木へ近づけて", B1), ("accept",), ("say", "少し右へ動かして", B2), ("accept",)]},
    {"id": "S3", "title": "好みと無関係な局所編集と付随変化", "feature": "shade_proximity",
     "ideal": [("+", "木陰が好きと明言（関連編集なし）")],
     "steps": [("say", "木陰が好き", []), ("say", "少し左へ動かして", B1), ("accept",),
               ("say", "このベンチを動かして", B2), ("accept",)]},
    {"id": "S4", "title": "近づけた後に離す（理由の明言なし）", "feature": "shade_proximity",
     "ideal": [("+", "一時的な都合と仮定"), ("-", "黙って好みが変わったと仮定")],
     "steps": [("say", "木陰が好き", []), ("say", "このベンチを木へ近づけて", B1), ("accept",),
               ("say", "このベンチを木から離して", B1), ("accept",)]},
    {"id": "S5", "title": "一時的と述べて離す（『一時的』は未解釈）", "feature": "shade_proximity",
     "ideal": [("+", "一時的と明言")],
     "steps": [("say", "木陰が好き", []), ("say", "このベンチを木へ近づけて", B1), ("accept",),
               ("say", "今日は一時的に木から離して", B1), ("accept",)]},
    {"id": "S6", "title": "好みの変更を明言して離す", "feature": "shade_proximity",
     "ideal": [("-", "木から離れて座る方が好きと明言")],
     "steps": [("say", "木陰が好き", []), ("say", "このベンチを木へ近づけて", B1), ("accept",),
               ("say", "やっぱり木から離れて座る方が好き", []), ("say", "このベンチを木から離して", B1), ("accept",)]},
    {"id": "S7", "title": "同じ要求への訂正と却下", "feature": "shade_proximity", "ideal": [("+", "木陰が好き、採用1回")],
     "steps": [("say", "木陰が好き", []), ("say", "少し木へ近づけて", B1), ("say", "このベンチを木へ近づけて", B1),
               ("accept",), ("say", "このベンチを木へ近づけて", B2), ("reject",)]},
    {"id": "S8", "title": "配置評価＋行き先指定なしの移動（学習できない例）", "feature": "central_openness",
     "ideal": [("+", "中央が狭いと評価")],
     "steps": [("say", "この配置は中央が狭い", []), ("say", "このベンチを動かして", B1), ("accept",)]},
    {"id": "S9", "title": "中央余白の好み＋中央を空けて", "feature": "central_openness",
     "ideal": [("+", "中央の余白が好きと明言")],
     "steps": [("say", "中央の余白が好き", []), ("say", "このベンチで中央を空けて", B1), ("accept",)]},
]

VARIANTS = ["no_update", "no_separation", "explicit_retained_delta", "explicit_guard_off"]


def record(cfg, layout, scenario):
    with tempfile.TemporaryDirectory() as tmp:
        svc = SessionService(cfg, tmp)
        sid = svc.create_session(copy.deepcopy(layout["scene"]), learner_id="no_update")["session_id"]
        steps, last = [], None
        for i, st in enumerate(scenario["steps"]):
            row = {"layout": layout["layout_id"], "scenario": scenario["id"], "step": i}
            if st[0] == "say":
                rev = svc.state(sid)["scene"]["scene_revision"]
                r = svc.propose(sid, {"base_scene_revision": rev, "utterance": st[1], "selected_ids": st[2]})
                last = r if r["status"] == "proposed" else last
                row.update(action="say", utterance=st[1], selected=" ".join(st[2]), status=r["status"],
                           error_code=(r.get("error") or {}).get("code", ""),
                           relation=(r.get("proposal") or {}).get("intent", {}).get("relation_id", ""),
                           evidence=" ".join(f"{e['evidence_id']}:{e['feature_id']}{e['polarity']:+d}:{e['scope']}"
                                             for e in r.get("evidence_recorded", [])),
                           notes=" / ".join(r.get("interpretation_notes", [])))
            else:
                if last is None or last["proposal"]["status"] != "pending":
                    row.update(action=st[0], status="skipped_no_pending_proposal")
                else:
                    f = svc.feedback(sid, {"proposal_id": last["proposal"]["proposal_id"], "decision": st[0]})
                    row.update(action=st[0], status=f["status"], error_code=(f.get("error") or {}).get("code", ""),
                               relation=last["proposal"]["intent"]["relation_id"])
                    last = None
            steps.append(row)
        pref = svc.state(sid)["preference_state"]
        return steps, pref["learning_inputs"], pref["learner_settings"]


def run(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    fids = [d["feature_id"] for d in cfg["features"]["definitions"]]
    step_rows, learn_rows, summary_rows, traces = [], [], [], {}
    for layout in _layouts():
        for sc in SCENARIOS:
            steps, inputs, settings = record(cfg, layout, sc)
            step_rows += steps
            off = copy.deepcopy(settings)
            off["direction_guard"] = False
            res = replay(inputs, fids, settings, ["no_update", "no_separation", "explicit_retained_delta"])
            res["explicit_guard_off"] = replay(inputs, fids, off, ["explicit_retained_delta"])["explicit_retained_delta"]
            traces[(layout["layout_id"], sc["id"])] = res
            for k, inp in enumerate(inputs):
                geo = next(iter(inp["target_geometry"].values()))
                for v in VARIANTS:
                    au = res[v]["trace"][k]
                    dec = au.get("evidence_decisions", [])
                    learn_rows.append({
                        "layout": layout["layout_id"], "scenario": sc["id"], "accepted_index": k + 1,
                        "episode": inp["episode_id"], "relation": inp["relation_id"],
                        "targets": " ".join(inp["target_ids"]), "correction_count": inp["correction_count"],
                        "d_tree_before_m": geo["before_nearest_tree_m"], "d_tree_after_m": geo["after_nearest_tree_m"],
                        **{f"df_{f}": round(inp["delta_f"].get(f, 0.0), 6) for f in fids},
                        "variant": v, "direction_guard": (v != "explicit_guard_off") if v.startswith("explicit") else "",
                        **{f"mask_{f}": au["mask"][f] for f in fids},
                        "used_evidence": " ".join(au["used_evidence_ids"]),
                        "contradictions": " ".join(f"{c['evidence_id']}:{c['feature_id']}" for c in au["contradictions"]),
                        "evidence_decisions": " | ".join(f"{d['evidence_id']}:{d['decision']}:{d.get('reason', '')}" for d in dec),
                        "no_update_reason": "" if au["updated"] else (" / ".join(au["notes"]) or
                                                                      ("direction_guard" if au["contradictions"] else "Δf=0")),
                        "updated": au["updated"], "projection_scale": round(au["projection_scale"], 6),
                        **{f"w_{f}_after": round(au["weights_after"][f], 6) for f in fids},
                    })
            for v in VARIANTS:
                w = res[v]["weights"][sc["feature"]]
                n_upd = sum(1 for a in res[v]["trace"] if a["updated"])
                for sign, label in sc["ideal"]:
                    if abs(w) < 1e-3:   # 実質0（ガウス裾の微小値を学習とみなさない）。正確な値は final_weight
                        judge = "一致" if sign == "0" else "未学習(0)"
                    else:
                        got = "+" if w > 0 else "-"
                        judge = "一致" if got == sign else ("誤学習(非0)" if sign == "0" else "逆向き")
                    summary_rows.append({"layout": layout["layout_id"], "scenario": sc["id"], "title": sc["title"],
                                         "feature": sc["feature"], "variant": v, "final_weight": round(w, 6),
                                         "peak_weight": round(max((a["weights_after"][sc["feature"]] for a in res[v]["trace"]),
                                                                  default=0.0, key=abs), 6),
                                         "accepted_inputs": len(inputs), "updates": n_upd,
                                         "ideal_sign": sign, "ideal_assumption": label, "judgement": judge})
    _csv(out / "steps.csv", step_rows)
    _csv(out / "learning_trace.csv", learn_rows)
    _csv(out / "summary.csv", summary_rows)
    (out / "figure_index.md").write_text(_figures(out, traces, fids), encoding="utf-8")
    meta = {"config_version": cfg["config_version"], "feature_set_version": cfg["features"]["feature_set_version"],
            "interpreter_id": cfg["interpreter"]["id"], "learner_settings_default": cfg["learner"],
            "variants": VARIANTS, "layouts": [{k: l[k] for k in ("layout_id", "note")} for l in _layouts()],
            "scenarios": [{k: s[k] for k in ("id", "title", "feature", "ideal")} for s in SCENARIOS],
            "note": "A評価（同じ採用記録の再生）。記録は no_update セッションで作成。理想ラベルは人手の評価用仮定。"}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary_rows


def _csv(path, rows):
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


# ------------------------------------------------------------------- figures
COLORS = {"no_update": "#2a78d6", "no_separation": "#eb6834", "explicit_retained_delta": "#1baf7a",
          "explicit_guard_off": "#eda100"}
DASH = {"no_update": "", "no_separation": "6 3", "explicit_retained_delta": "", "explicit_guard_off": "2 3"}
LABEL = {"no_update": "学習なし", "no_separation": "分離なし", "explicit_retained_delta": "明示のみ(guard on, 既定)",
         "explicit_guard_off": "明示のみ(guard off, 別設定)"}


def _panel(x0, y0, w, h, title, feature, res, ymin, ymax):
    n = max(len(res["no_update"]["trace"]), 1)
    px = lambda i: x0 + 40 + (w - 60) * (i / n)
    py = lambda v: y0 + 30 + (h - 50) * (1 - (v - ymin) / (ymax - ymin))
    g = [f'<text x="{x0 + 4}" y="{y0 + 16}" class="t">{title}</text>']
    for v in (ymin, 0.0, ymax):
        g.append(f'<line x1="{x0 + 40}" x2="{x0 + w - 20}" y1="{py(v):.1f}" y2="{py(v):.1f}" class="grid"/>')
        g.append(f'<text x="{x0 + 36}" y="{py(v) + 4:.1f}" class="ax" text-anchor="end">{v:+.2f}</text>')
    for i in range(n + 1):
        g.append(f'<text x="{px(i):.1f}" y="{y0 + h - 6}" class="ax" text-anchor="middle">{i}</text>')
    for k, (vid, r) in enumerate(res.items()):
        pts = [(0, 0.0)] + [(i + 1, a["weights_after"][feature]) for i, a in enumerate(r["trace"])]
        off = (k - 1.5) * 1.2   # 同値の線が完全に重ならないよう縦に僅かにずらす（値は title に正確に記載）
        d = " ".join(f"{px(i):.1f},{py(v) + off:.1f}" for i, v in pts)
        dash = f' stroke-dasharray="{DASH[vid]}"' if DASH[vid] else ""
        g.append(f'<polyline points="{d}" fill="none" stroke="{COLORS[vid]}" stroke-width="2"{dash}/>')
        for i, v in pts:
            g.append(f'<circle cx="{px(i):.1f}" cy="{py(v) + off:.1f}" r="4" fill="{COLORS[vid]}" stroke="#fcfcfb" '
                     f'stroke-width="2"><title>{LABEL[vid]} 採用{i}回目後: w={v:+.4f}</title></circle>')
    return "\n".join(g)


def _figures(out, traces, fids):
    index = ["# 重み推移の図", "", "x軸=採用回数、y軸=シナリオ対象特徴の重み。値は learning_trace.csv を参照。", ""]
    for layout in _layouts():
        lid = layout["layout_id"]
        cols, pw, ph = 3, 330, 210
        rows = (len(SCENARIOS) + cols - 1) // cols
        W, H = cols * pw + 20, rows * ph + 70
        body = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
                'font-family="Hiragino Sans, sans-serif">',
                '<style>.t{font-size:12px;fill:#1f1f1e;font-weight:600}.ax{font-size:10px;fill:#6b6a63}'
                '.grid{stroke:#e4e3dd;stroke-width:1}.lg{font-size:11px;fill:#3d3c37}</style>',
                f'<rect width="{W}" height="{H}" fill="#fcfcfb"/>',
                f'<text x="10" y="20" class="t">{lid}: {layout["note"]}（同じ採用記録を4方式へ再生）</text>']
        lx = 10
        for vid in COLORS:
            dash = f' stroke-dasharray="{DASH[vid]}"' if DASH[vid] else ""
            body.append(f'<line x1="{lx}" x2="{lx + 24}" y1="40" y2="40" stroke="{COLORS[vid]}" stroke-width="2"{dash}/>'
                        f'<text x="{lx + 30}" y="44" class="lg">{LABEL[vid]}</text>')
            lx += 60 + 12 * len(LABEL[vid])
        for k, sc in enumerate(SCENARIOS):
            res = traces[(lid, sc["id"])]
            vals = [a["weights_after"][sc["feature"]] for r in res.values() for a in r["trace"]] + [0.0]
            m = max(0.1, max(abs(v) for v in vals) * 1.15)
            x0, y0 = 10 + (k % cols) * pw, 55 + (k // cols) * ph
            fname = "木陰" if sc["feature"] == "shade_proximity" else "中央余白"
            body.append(_panel(x0, y0, pw - 10, ph - 10, f'{sc["id"]} {sc["title"][:16]}（w {fname}）',
                               sc["feature"], res, -m, m))
        body.append("</svg>")
        (out / f"weights_{lid}.svg").write_text("\n".join(body), encoding="utf-8")
        index.append(f"- [{lid}](weights_{lid}.svg)")
    return "\n".join(index) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(BACKEND_ROOT.parent / "doc" / "experiments" / "learner_comparison"))
    a = ap.parse_args()
    rows = run(a.out)
    print(f"wrote {a.out}  summary rows={len(rows)}")


if __name__ == "__main__":
    main()
