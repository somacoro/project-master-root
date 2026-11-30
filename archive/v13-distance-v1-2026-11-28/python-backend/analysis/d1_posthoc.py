"""D1 構造化の事後の記述分析（結果を見た後に作った。判定には使わない・追加APIなし）。python analysis/d1_posthoc.py <run_id>"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D                              # noqa: E402
from summarize_D import TIE, load, num            # noqa: E402

run = sys.argv[1]
base = D.ROOT / "doc" / "experiments" / "D" / run
out = base / "posthoc"
out.mkdir()
tr = [json.loads(l) for l in open(base / "trace" / "trials.jsonl", encoding="utf-8")]
rows = load([run], "fixed_input.csv")
cfg = D.load_frozen_config()
lam = cfg["planner"]["change_cost_weight"]
R, by = {}, {(r["trial"], r["condition"]): r for r in rows if r["condition"] != "history_llm"}
h = defaultdict(list)
for r in rows:
    if r["condition"] == "history_llm":
        h[r["trial"]].append(num(r["gap"]))
gap = lambda t, c: sum(h[t]) / len(h[t]) if c == "history_llm" else num(by[(t, c)]["gap"])

# 1 状態の大きさ（方式×台本）: 0でない試行数と絶対値の範囲
st = []
cells = list(dict.fromkeys(tuple(x["trial"].split("/")[1:3]) for x in tr))
for p, s in cells:
    for lid in ("explicit_retained_delta", "explicit_direct_state"):
        for part in ("weights", "task_weights", "evaluation_weights"):
            v = [max(x["learners"][lid][part].values(), key=abs) for x in tr if x["trial"].split("/")[1:3] == [p, s]]
            nz = sorted(abs(x) for x in v if abs(x) > 1e-12)
            if nz:
                st.append({"profile": p, "scenario": s, "learner": lid, "part": part, "trials": len(v), "nonzero": len(nz), "min_abs": round(nz[0], 6),
                           "median_abs": round(nz[len(nz) // 2], 6), "max_abs": round(nz[-1], 6), "signs": " ".join(sorted({"+" if x > 0 else "-" for x in v if abs(x) > 1e-12}))})
D.write_csv(out / "state_magnitude.csv", st)

# 2 独立性: 候補の中身（bench-002 の位置の集合）が同じ試行
sets = defaultdict(list)
for x in tr:
    sets[json.dumps([(c["candidate_id"], c["target_positions"]) for c in x["candidates"]], sort_keys=True)].append(x["trial"])
# 3 判定の内訳: 直接−履歴
def pr(a, b, ts):
    d = [gap(t, b) - gap(t, a) for t in ts]
    w, l = sum(x >= TIE for x in d), sum(x <= -TIE for x in d)
    return {"a": a, "b": b, "n": len(d), "mean_gap_reduction": round(sum(d) / len(d), 4), "win": w, "tie": len(d) - w - l, "loss": l}
T = [x["trial"] for x in tr]
P = lambda t: t.split("/")[1]
S = lambda t: t.split("/")[2]
sens = []
for a, b in (("explicit_direct", "history_llm"), ("explicit_delta", "no_preference"), ("explicit_direct", "no_preference"), ("history_llm", "no_preference")):
    for name, f in (("全体", lambda t: True), ("shade/S_corr を除く", lambda t: (P(t), S(t)) != ("shade", "S_corr")),
                    ("P3型と shade/S_corr を除く", lambda t: P(t) != "avoid_shade" and (P(t), S(t)) != ("shade", "S_corr")),
                    ("好みなし(none)を除く", lambda t: P(t) != "none"), ("評価の台本(S_eval)だけ", lambda t: S(t) == "S_eval"),
                    ("改善余地が0.01未満の試行を除く", lambda t: num(by[(t, "oracle")]["gap"]) is not None and gap(t, "no_preference") >= TIE)):
        sens.append({"group": name, **pr(a, b, [t for t in T if f(t)])})
D.write_csv(out / "sensitivity.csv", sens)
# 4 選択がどれだけ違うか
sel = lambda t, c: by[(t, c)]["candidate_id"]
diff = {c: sum(sel(t, c) != sel(t, "no_preference") for t in T) for c in ("explicit_delta", "explicit_direct", "explicit_net_aux", "explicit_delta:general_only", "explicit_delta:task_only", "explicit_delta:evaluation_only")}
uniq = {c: len({(tuple(sorted((k, json.dumps(v)) for k, v in next(y for y in x["candidates"] if y["candidate_id"] == sel(x["trial"], c))["target_positions"].items())), x["trial"].split("/")[0]) for x in tr}) for c in ("no_preference", "explicit_delta", "explicit_direct")}
# 5 評価の成立
ev = [{"trial": x["trial"], "evidence_status": " ".join(f"{e['scope']}:{e['status']}" for e in x["evidence"]), "steps": " ".join(f"{q['status']}{('('+q['error_code']+')') if q['error_code'] else ''}" for q in x["steps"]),
       "delta_w_eval": max(x["learners"]["explicit_retained_delta"]["evaluation_weights"].values(), key=abs), "direct_w_eval": max(x["learners"]["explicit_direct_state"]["evaluation_weights"].values(), key=abs),
       "gap_none": round(gap(x["trial"], "no_preference"), 4), "gap_delta": round(gap(x["trial"], "explicit_delta"), 4), "gap_direct": round(gap(x["trial"], "explicit_direct"), 4), "gap_history": round(gap(x["trial"], "history_llm"), 4)}
      for x in tr if S(x["trial"]) == "S_eval"]
D.write_csv(out / "evaluation_trials.csv", ev)
# 6 差分の重みを何倍したら選択が変わるか（最初に変わる倍率。更新式の提案ではなく、効かなかった理由の記述）
from plaza_backend.features import FeatureRegistry            # noqa: E402
need = []
util = lambda x, c, w, l: sum(w[k] * (c["features"].get(k) or 0.0) for k in w) - l * c["moved_m"] / math.hypot(20, 10)
for x in tr:
    r = by[(x["trial"], "explicit_delta")]
    w = {k[2:]: num(v) or 0.0 for k, v in r.items() if k and k.startswith("w_") and v not in ("", None)}
    if all(abs(v) < 1e-12 for v in w.values()):
        continue
    pick = lambda m: max(x["candidates"], key=lambda c: (util(x, c, {k: v * m for k, v in w.items()}, lam), -c["moved_m"]))["candidate_id"]
    p0 = pick(0)
    k = next((m for m in [1, 1.5, 2, 3, 5, 10, 20, 50, 100, 300, 1000] if pick(m) != p0), None)
    need.append({"trial": x["trial"], "w_max_abs": round(max(map(abs, w.values())), 6), "first_multiplier_that_changes_choice": k, "reproduces_frozen_choice_at_1": pick(1) == r["candidate_id"]})
D.write_csv(out / "delta_multiplier.csv", need)
c = defaultdict(int)
for n in need:
    c[str(n["first_multiplier_that_changes_choice"])] += 1
res = {"note": "結果を見た後の記述分析。判定には使わない", "lambda": lam, "distinct_candidate_geometry_sets": len(sets), "trials": len(tr),
       "distinct_selected_positions": uniq, "choices_different_from_no_preference": diff, "delta_nonzero_trials": len(need), "delta_multiplier_hist": dict(c),
       "reproduction_ok": sum(n["reproduces_frozen_choice_at_1"] for n in need)}
(out / "posthoc.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=1))
