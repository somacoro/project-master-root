"""B比較（後続の曖昧要求への提案）。事前登録: doc/research/b_comparison_prereg_2026-11-21.md

使い方: cd python-backend && python3 analysis/b_comparison.py [--split tuning|evaluation|all]
出力: doc/experiments/b_comparison/<split>/
"""
import argparse
import copy
import csv
import json
import math
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import load_config                        # noqa: E402
from plaza_backend.geometry import validate_scene                    # noqa: E402
from plaza_backend.learners import replay                            # noqa: E402
from plaza_backend.planner import PlanError, site_diagonal           # noqa: E402
from plaza_backend.selectors import select_by_weights                # noqa: E402
from plaza_backend.session import SessionService                     # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "doc" / "examples" / "scene.example.json"
AMBIG = "このベンチをいい感じに配置して"
LAMBDA_EVAL = 0.1
PROFILES = {"shade": {"shade_proximity": 1.0, "central_openness": 0.0},
            "avoid_shade": {"shade_proximity": -1.0, "central_openness": 0.0},
            "center": {"shade_proximity": 0.0, "central_openness": 1.0},
            "none": {"shade_proximity": 0.0, "central_openness": 0.0}}
STATEMENTS = {"shade": ["木陰が好き", "木の近くが好き", "木のそばに座りたい"],
              "avoid_shade": ["木から離れて座る方が好き", "木陰は好きじゃない", "木の近くは嫌だ"],
              "center": ["中央の余白が好き", "中央は広い方がいい", "真ん中は空けておきたい"],
              "none": [None, None, None]}
CHANGE = ["やっぱり木から離れて座る方が好き", "やっぱり木の近くは嫌だ", "やっぱり木陰は好きじゃない"]
RELATED = {"shade": "このベンチを木へ近づけて", "avoid_shade": "このベンチを木から離して",
           "center": "このベンチで中央を空けて", "none": "少し右へ動かして"}
TEMP = {"shade": "今日は一時的に木から離して", "avoid_shade": "今日は一時的に木へ近づけて"}
B1, B2 = ["bench-001"], ["bench-002"]
CONDS = ["no_preference", "explicit_retained", "explicit_net", "history_llm", "oracle"]


def layouts():
    base = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    tree = next(o for o in base["objects"] if o["object_id"] == "tree-001")

    def mk(name, split, pos, extra_trees=()):
        sc = copy.deepcopy(base)
        for o in sc["objects"]:
            if o["object_id"] in pos:
                o["position_m"]["x"], o["position_m"]["z"] = pos[o["object_id"]]
        for i, (x, z) in enumerate(extra_trees):
            t = copy.deepcopy(tree)
            t["object_id"] = f"tree-{i + 2:03d}"
            t["position_m"] = {"x": x, "y": 0, "z": z}
            sc["objects"].append(t)
        return {"layout_id": name, "split": split, "scene": sc}
    return [
        mk("L1_example", "tuning", {}),
        mk("L2_near", "evaluation", {"bench-001": (6.5, 5.0), "bench-002": (12.0, 8.0)}),
        mk("L3_two_trees", "evaluation", {"bench-002": (12.0, 8.0)}, [(16.0, 8.5)]),
        mk("L4_tree_east", "evaluation", {"tree-001": (14.0, 6.0), "bench-001": (8.0, 5.0), "bench-002": (5.0, 3.0),
                                          "stall-001": (3.0, 8.0)}),
        mk("L5_two_trees_diag", "evaluation", {"tree-001": (4.0, 8.0), "bench-001": (10.0, 5.0),
                                               "bench-002": (13.0, 8.0), "stall-001": (6.0, 2.0)}, [(16.0, 2.0)]),
    ]


def scenarios(profile, v):
    st = STATEMENTS[profile][v]
    pre = [("say", st, [])] if st else []
    rel = [("say", RELATED[profile], B1), ("accept",)]
    out = {"S_rel": pre + rel, "S_only": pre, "S_side": pre + [("say", "少し左へ動かして", B1), ("accept",)]}
    if profile in TEMP:
        out["S_temp"] = pre + rel + [("say", TEMP[profile], B1), ("accept",)]
    if profile == "avoid_shade":
        out["S_change"] = [("say", STATEMENTS["shade"][0], []), ("say", RELATED["shade"], B1), ("accept",),
                           ("say", CHANGE[v], []), ("say", RELATED["avoid_shade"], B1), ("accept",)]
    if profile == "shade":
        out["S_corr"] = pre + [("say", RELATED["shade"], B1), ("say", "もう少し近づけて", B1),
                               ("say", "もう少し近づけて", B1), ("say", "この案は近すぎる", []), ("accept",)]
    return out


def u_star(w, feats, moved, diag):
    return sum(w[k] * (feats[k] or 0.0) for k in w) - LAMBDA_EVAL * moved / diag


def run_steps(svc, sid, steps, log, ctx):
    last = None
    for st in steps:
        if st[0] == "say":
            rev = svc.state(sid)["scene"]["scene_revision"]
            r = svc.propose(sid, {"base_scene_revision": rev, "utterance": st[1], "selected_ids": st[2]})
            if r["status"] == "proposed":
                last = r
            log.append({**ctx, "utterance": st[1], "status": r["status"],
                        "error_code": (r.get("error") or {}).get("code", ""),
                        "evidence": " ".join(f"{e['feature_id']}{e['polarity']:+d}:{e['scope']}"
                                             for e in r.get("evidence_recorded", []))})
        elif last is not None and last["proposal"]["status"] == "pending":
            svc.feedback(sid, {"proposal_id": last["proposal"]["proposal_id"], "decision": st[0]})
            log.append({**ctx, "utterance": f"<{st[0]}>", "status": "ok", "error_code": "", "evidence": ""})
            last = None


def fixed_input_trial(cfg, layout, profile, scen, steps, variant, steplog):
    ctx = {"layout": layout["layout_id"], "split": layout["split"], "profile": profile, "scenario": scen,
           "phrasing": variant}
    with tempfile.TemporaryDirectory() as tmp:
        svc = SessionService(cfg, tmp)
        sid = svc.create_session(copy.deepcopy(layout["scene"]), learner_id="explicit_retained_delta",
                                 selection_condition="no_preference")["session_id"]
        run_steps(svc, sid, steps, steplog, ctx)
        st = svc.state(sid)
        scene, pref = st["scene"], st["preference_state"]
        fids = svc.registry.feature_ids
        ws = {"explicit_retained": replay(pref["learning_inputs"], fids, pref["learner_settings"],
                                          ["explicit_retained_delta"])["explicit_retained_delta"]["weights"],
              "explicit_net": replay(pref["learning_inputs"], fids, pref["learner_settings"],
                                     ["explicit_net_delta"])["explicit_net_delta"]["weights"]}
        live = pref["learners"]["explicit_retained_delta"]["weights"]
        assert all(abs(live[k] - ws["explicit_retained"][k]) < 1e-12 for k in fids)   # 再生と一致
        interp = svc.interpreter.interpret(scene, AMBIG, B2)
        rows = []
        if interp["status"] != "ok" or interp["edit"] is None:
            return [{**ctx, "condition": c, "status": "interpretation_failed"} for c in CONDS]
        t0 = time.perf_counter()
        try:
            cands, _, stats = svc.planner.generate(scene, interp["edit"])
        except PlanError as e:
            return [{**ctx, "condition": c, "status": f"plan_failed:{e.code}"} for c in CONDS]
        gen_ms = (time.perf_counter() - t0) * 1000
        diag = site_diagonal(scene)
        w_star = PROFILES[profile]
        ustar = {c["candidate_id"]: u_star(w_star, c["features"]["values_by_id"], c["moved_m"], diag) for c in cands}
        order = sorted(ustar, key=lambda k: -ustar[k])
        best = max(ustar.values())
        by = {c["candidate_id"]: c for c in cands}
        zero = {k: 0.0 for k in fids}
        picks = {}
        for cond in ("no_preference", "explicit_retained", "explicit_net"):
            t1 = time.perf_counter()
            sel = select_by_weights(svc.planner, cands, zero if cond == "no_preference" else ws[cond], cond)
            picks[cond] = (sel["candidate_id"], (time.perf_counter() - t1) * 1000)
        picks["oracle"] = (order[0], 0.0)
        for cond in CONDS:
            base = {**ctx, "condition": cond, "candidate_set_id": stats["candidate_set_id"], "n_candidates": len(cands),
                    "w_shade": round((ws.get(cond) or zero)["shade_proximity"], 6),
                    "w_central": round((ws.get(cond) or zero)["central_openness"], 6),
                    "learning_inputs": len(pref["learning_inputs"]), "generation_ms": round(gen_ms, 2)}
            if cond == "history_llm":
                rows.append({**base, "status": "not_run", "note": "history_llm 実API未設定"})
                continue
            cid, ms = picks[cond]
            c = by[cid]
            ok_geom = not validate_scene(c["scene"], check_ids=B2)
            rows.append({**base, "status": "ok", "candidate_id": cid, "u_star": round(ustar[cid], 6),
                         "gap_to_best": round(best - ustar[cid], 6), "rank_under_w_star": order.index(cid) + 1,
                         "moved_m": round(c["moved_m"], 3), "instruction_satisfied": c["instruction_satisfied"],
                         "geometry_valid": ok_geom, "selection_ms": round(ms, 3), "api_calls": 0})
        return rows


def dialog_trial(cfg, layout, profile, steps, cond):
    """分岐対話: 条件ごとに実セッション。曖昧要求2回（bench-002 → bench-001）を模擬利用者が規則で採否。"""
    w_star = PROFILES[profile]
    with tempfile.TemporaryDirectory() as tmp:
        svc = SessionService(cfg, tmp)
        learner = {"explicit_retained": "explicit_retained_delta", "explicit_net": "explicit_net_delta"}.get(
            cond, "explicit_retained_delta")
        sc = "explicit_state" if cond.startswith("explicit") else cond
        sid = svc.create_session(copy.deepcopy(layout["scene"]), learner_id=learner, selection_condition=sc)["session_id"]
        run_steps(svc, sid, steps, [], {})
        diag = site_diagonal(layout["scene"])
        accepted = 0
        for target in (B2, B1):
            st = svc.state(sid)
            rev = st["scene"]["scene_revision"]
            cur = u_star(w_star, st["features"]["values_by_id"], 0.0, diag)
            r = svc.propose(sid, {"base_scene_revision": rev, "utterance": AMBIG, "selected_ids": target})
            if r["status"] != "proposed":
                continue
            p = r["proposal"]
            prop = u_star(w_star, p["features_after"]["values_by_id"], p["selected"]["moved_m"], diag)
            decision = "accept" if prop > cur + 1e-12 else "reject"
            accepted += decision == "accept"
            svc.feedback(sid, {"proposal_id": p["proposal_id"], "decision": decision})
        final = svc.state(sid)["features"]["values_by_id"]
        return {"layout": layout["layout_id"], "split": layout["split"], "profile": profile, "condition": cond,
                "accepted_ambiguous": accepted, "final_w_star_dot_f": round(sum(w_star[k] * final[k] for k in w_star), 6)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="all", choices=["tuning", "evaluation", "all"])
    a = ap.parse_args()
    cfg = load_config()
    out = ROOT / "doc" / "experiments" / "b_comparison" / a.split
    out.mkdir(parents=True, exist_ok=True)
    fixed, steplog, dialog = [], [], []
    for lay in layouts():
        if a.split != "all" and lay["split"] != a.split:
            continue
        for profile in PROFILES:
            for v in (0, 1, 2):
                if profile == "none" and v > 0:
                    continue
                for scen, steps in scenarios(profile, v).items():
                    for r in fixed_input_trial(cfg, lay, profile, scen, steps, v, steplog):
                        fixed.append({**r, "phrasing_kind": "canonical" if v == 0 else "variant"})
            for cond in ("no_preference", "explicit_retained", "explicit_net"):
                dialog.append(dialog_trial(cfg, lay, profile, scenarios(profile, 0)["S_rel"], cond))
    for name, rows in (("fixed_input.csv", fixed), ("steps.csv", steplog), ("dialog.csv", dialog)):
        keys = []
        for r in rows:
            keys += [k for k in r if k not in keys]
        with open(out / name, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
    summary = summarize(fixed, steplog, dialog)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "meta.json").write_text(json.dumps({
        "config_version": cfg["config_version"], "interpreter_id": cfg["interpreter"]["id"],
        "feature_set_version": cfg["features"]["feature_set_version"], "lambda_eval": LAMBDA_EVAL,
        "profiles": PROFILES, "ambiguous_request": AMBIG, "split": a.split,
        "command": f"cd python-backend && python3 analysis/b_comparison.py --split {a.split}",
        "prereg": "doc/research/b_comparison_prereg_2026-11-21.md"}, ensure_ascii=False, indent=2), encoding="utf-8")
    write_figure(out, fixed)
    print(json.dumps(summary.get("criteria", {}), ensure_ascii=False, indent=1))


def summarize(fixed, steplog, dialog):
    ok = [r for r in fixed if r.get("status") == "ok"]
    agg = defaultdict(list)
    for r in ok:
        agg[(r["split"], r["phrasing_kind"], r["scenario"], r["profile"], r["condition"])].append(r)
    table = []
    for (split, kind, scen, prof, cond), rows in sorted(agg.items()):
        table.append({"split": split, "phrasing": kind, "scenario": scen, "profile": prof, "condition": cond,
                      "n": len(rows), "mean_u_star": round(sum(r["u_star"] for r in rows) / len(rows), 4),
                      "mean_gap": round(sum(r["gap_to_best"] for r in rows) / len(rows), 4),
                      "instruction_ok": sum(1 for r in rows if r["instruction_satisfied"]),
                      "geometry_ok": sum(1 for r in rows if r["geometry_valid"])})
    # 事前登録 7 の判定（評価用・canonical）
    ev = [r for r in ok if r["split"] == "evaluation" and r["phrasing_kind"] == "canonical"]
    key = lambda r: (r["layout"], r["profile"], r["scenario"], r["phrasing"])
    pairs = defaultdict(dict)
    for r in ev:
        pairs[key(r)][r["condition"]] = r
    rel = [p for k, p in pairs.items() if k[2] == "S_rel" and k[1] != "none"
           and "explicit_retained" in p and "no_preference" in p]
    g = lambda ps, c: sum(p[c]["gap_to_best"] for p in ps) / len(ps) if ps else None
    worse = [k for k, p in pairs.items() if k[2] == "S_rel" and k[1] != "none" and "explicit_retained" in p
             and p["explicit_retained"]["gap_to_best"] > p["no_preference"]["gap_to_best"] + 1e-12]
    none = [p for k, p in pairs.items() if k[1] == "none" and "explicit_retained" in p]
    u = lambda ps, c: sum(p[c]["u_star"] for p in ps) / len(ps) if ps else None
    instr = all(p[c]["instruction_satisfied"] and p[c]["geometry_valid"] for p in pairs.values()
                for c in ("explicit_retained", "no_preference") if c in p)
    crit = {
        "C1_mean_gap_S_rel": {"explicit_retained": g(rel, "explicit_retained"), "no_preference": g(rel, "no_preference"),
                              "n": len(rel), "pass": bool(rel) and g(rel, "explicit_retained") < g(rel, "no_preference")},
        "C2_worse_trials_S_rel": {"worse": [list(k) for k in worse], "n": len(rel),
                                  "pass": bool(rel) and len(worse) <= 0.1 * len(rel)},
        "C3_none_profile_not_lower": {"explicit_retained": u(none, "explicit_retained"),
                                      "no_preference": u(none, "no_preference"), "n": len(none),
                                      "pass": bool(none) and u(none, "explicit_retained") >= u(none, "no_preference") - 0.01},
        "C4_instruction_geometry": {"pass": instr},
    }
    crit["all_pass"] = all(v["pass"] for v in crit.values())
    fails = defaultdict(int)
    for s in steplog:
        if s["status"] in ("failed", "clarification_required"):
            fails[(s["utterance"], s["error_code"])] += 1
    return {"criteria": crit, "table": table, "failures": [{"utterance": k[0], "code": k[1], "count": v}
                                                         for k, v in sorted(fails.items())],
            "history_llm": "not_run（実API未設定）", "dialog": dialog}


def write_figure(out, fixed):
    """平均 gap（小さいほど良い）をシナリオ×条件で。評価用・canonical。値は summary.json / CSV。"""
    rows = [r for r in fixed if r.get("status") == "ok" and r["split"] in ("evaluation", "tuning")
            and r["phrasing_kind"] == "canonical" and r["profile"] != "none"]
    if not rows:
        return
    split = "evaluation" if any(r["split"] == "evaluation" for r in rows) else "tuning"
    rows = [r for r in rows if r["split"] == split]
    scens = ["S_rel", "S_only", "S_side", "S_temp", "S_change", "S_corr"]
    conds = ["no_preference", "explicit_retained", "explicit_net", "oracle"]
    colors = {"no_preference": "#2a78d6", "explicit_retained": "#1baf7a", "explicit_net": "#eda100", "oracle": "#8a8a85"}
    labels = {"no_preference": "好み利用なし", "explicit_retained": "明示的選好状態(既定)",
              "explicit_net": "明示的選好状態(案A)", "oracle": "参照: 最良"}
    vals = {}
    for s in scens:
        for c in conds:
            xs = [r["gap_to_best"] for r in rows if r["scenario"] == s and r["condition"] == c]
            if xs:
                vals[(s, c)] = (sum(xs) / len(xs), len(xs))
    ymax = max([v[0] for v in vals.values()] + [0.1]) * 1.15
    W, H, left, top, ph = 900, 380, 60, 60, 260
    gw = (W - left - 20) / len(scens)
    bw = (gw - 16) / len(conds)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Hiragino Sans, sans-serif">',
           '<style>.t{font-size:13px;fill:#1f1f1e;font-weight:600}.a{font-size:10px;fill:#6b6a63}.l{font-size:11px;fill:#3d3c37}</style>',
           f'<rect width="{W}" height="{H}" fill="#fcfcfb"/>',
           f'<text x="10" y="20" class="t">曖昧要求での最良候補との差 gap（小さいほど評価用の模擬選好に近い。{split}・canonical・profile≠none）</text>']
    lx = 10
    for c in conds:
        svg.append(f'<rect x="{lx}" y="32" width="12" height="12" rx="2" fill="{colors[c]}"/><text x="{lx + 16}" y="42" class="l">{labels[c]}</text>')
        lx += 30 + 13 * len(labels[c])
    for t in range(5):
        y = top + ph * (1 - t / 4)
        svg.append(f'<line x1="{left}" x2="{W - 20}" y1="{y:.1f}" y2="{y:.1f}" stroke="#e4e3dd"/>'
                   f'<text x="{left - 4}" y="{y + 4:.1f}" class="a" text-anchor="end">{ymax * t / 4:.2f}</text>')
    for i, s in enumerate(scens):
        gx = left + i * gw + 8
        svg.append(f'<text x="{gx + (gw - 16) / 2:.1f}" y="{top + ph + 16}" class="a" text-anchor="middle">{s}</text>')
        for j, c in enumerate(conds):
            if (s, c) not in vals:
                continue
            v, n = vals[(s, c)]
            h = ph * v / ymax
            x = gx + j * bw
            svg.append(f'<rect x="{x + 1:.1f}" y="{top + ph - h:.1f}" width="{bw - 2:.1f}" height="{max(h, 0.5):.1f}" rx="2" '
                       f'fill="{colors[c]}"><title>{s} {labels[c]}: 平均gap {v:.3f} (n={n})</title></rect>')
    svg.append("</svg>")
    (out / "gap_by_scenario.svg").write_text("\n".join(svg), encoding="utf-8")


if __name__ == "__main__":
    main()
