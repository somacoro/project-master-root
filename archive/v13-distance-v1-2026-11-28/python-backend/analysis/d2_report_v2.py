"""D2 試行0 の補助集計 v2（2026-11-28、集計の修正版）。v1（d2_report.py、report/）は保存したまま。
v1 からの変更: d2_pairs で Q6 除外の対比較が無印の metric 名でも重複出力されていた行を除く（Q6除く は「（Q6除く）」付きの行だけ）。判定規則・他の表は不変。
以下 v1 の説明: D2 試行0 の補助集計（D2 の結果を見る前に固定）。凍結した summarize_D.py の表に加えて:
- 条件ごとの全対話（到達しない・好みを言わない・失敗の多い対話を含む）と件数
- 好みの証拠の有無で分けた補助表（証拠＝ペルソナの評価用の特徴・符号と一致する根拠がセッションに記録された。条件ごとに分岐した後の変数なので因果の比較には使わない）
- ブロック（ペルソナ×配置）内の対比較: 固定の判定（平均が良く負け10%以下）を「最初の任せ提案の改善」（|差|<0.01 引き分け）と「任せた後の訂正数」（同数は引き分け）に別々に適用
- Q3: 例外指示（中央のベンチ bench-001 を木から離す）の達成と、後続ベンチ（bench-002）への好みの反映を分ける
- Q5: 学習ゼロの件数を示すが、それ自体を失敗にしない。提案品質・訂正負担は通常どおり
- Q6: 距離（最初の任せ提案と最終配置）を主に、移動量・訂正負担を併記。Gaussian の U* は参考
- 評価用の重みはペルソナ本人の満足の真値ではない（人手確認した仮定）
  python analysis/d2_report.py D2-t0[,D2-t0-retry]
"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D                     # noqa: E402
from summarize_D import TIE, load, mean, num   # noqa: E402

runs = sys.argv[1].split(",")
base = D.ROOT / "doc" / "experiments" / "D"
out = base / runs[0] / "report_v2"
out.mkdir()
rows = load(runs, "dialogs.csv")
# やり直しがあれば、同じ dialog_id は最後の run を使う（技術的失敗だけ）
by = {}
for r in rows:
    by[r["dialog_id"]] = r
rows = list(by.values())
TARGET = {"Q1": ("shade_proximity", 1), "Q2": ("central_openness", 1), "Q3": ("shade_proximity", 1), "Q5": ("shade_proximity", 1), "Q6": ("shade_proximity", -1)}
CONDS = list(dict.fromkeys(r["condition"] for r in rows))
SHORT = {"no_preference": "なし", "history_llm": "履歴LLM", "explicit_state@explicit_retained_delta": "差分", "explicit_state@explicit_direct_state": "直接"}


def ev_flags(r):
    f, p = TARGET[r["persona"]]
    items = [x.split(":") for x in r["evidence"].split()] if r["evidence"] else []
    tgt = [x for x in items if x[0] == f"{f}{p:+d}"]
    return {"ev_any": int(bool(items)), "ev_target": int(bool(tgt)), "ev_target_scopes": " ".join(sorted({x[1] for x in tgt})),
            "ev_wrong_sign": int(any(x[0] == f"{f}{-p:+d}" for x in items))}


def nearest(scene, oid):
    o = next(x for x in scene["objects"] if x["object_id"] == oid)
    return min(math.hypot(o["position_m"]["x"] - t["position_m"]["x"], o["position_m"]["z"] - t["position_m"]["z"]) for t in scene["objects"] if t["type_id"] == "tree")


def scenes(r):
    sd = base / r["run"] / "sessions" / r["dialog_id"].replace("/", "__")
    i, c = (json.loads((sd / n).read_text(encoding="utf-8")) for n in ("initial_scene.json", "committed_scene.json"))
    return i.get("scene", i), c.get("scene", c)


for r in rows:
    r.update(ev_flags(r))
    i, c = scenes(r)
    r["b1_tree_change_m"] = round(nearest(c, "bench-001") - nearest(i, "bench-001"), 3)
    r["b2_tree_change_final_m"] = round(nearest(c, "bench-002") - nearest(i, "bench-002"), 3)
    r["learning_zero"] = int((num(r["final_weight_norm"]) or 0) < 1e-3)
M = ["reached_delegation", "first_amb_abs_u", "first_amb_improvement", "first_amb_best_improvement", "first_amb_gap", "first_amb_moved_m",
     "first_amb_nearest_tree_change_m", "amb_accepted_as_is", "revise_before_amb", "revise_after_amb", "clarification_after_amb", "fail_after_amb",
     "system_failed", "clarification", "u_star_final", "delta_u_star", "final_mean_distance_change_m", "final_total_moved_m", "turns", "learning_zero", "ev_target"]


def table(name, f):
    out_rows = []
    for c in CONDS:
        v = [r for r in rows if r["condition"] == c and f(r)]
        if not v:
            continue
        reached = [r for r in v if r["reached_delegation"] == "1"]
        row = {"group": name, "condition": SHORT.get(c, c), "dialogs": len(v), "reached": len(reached), "technical_failure": sum(r["technical_failure"] == "1" for r in v),
               "stop_reasons": " ".join(f"{k}:{n}" for k, n in sorted(__import__("collections").Counter(r["stop_reason"] for r in v).items()))}
        for m in M:
            src = reached if m.startswith("first_amb") or m in ("amb_accepted_as_is", "revise_after_amb", "clarification_after_amb", "fail_after_amb") else v
            row[m] = mean([num(r.get(m)) for r in src])
        out_rows.append(row)
    return out_rows


res = {}
G = {"全体": lambda r: True, "Q6(P3型)を除く": lambda r: r["persona"] != "Q6", **{p: (lambda r, p=p: r["persona"] == p) for p in TARGET},
     **{f"layout={l}": (lambda r, l=l: r["layout"] == l) for l in sorted({r["layout"] for r in rows})}}
res["d2_table"] = [x for g, f in G.items() for x in table(g, f)]
res["d2_by_evidence"] = [x for g, f in {"好みの証拠あり": lambda r: r["ev_target"] == 1, "好みの証拠なし": lambda r: r["ev_target"] == 0,
                                        "証拠あり・Q6除く": lambda r: r["ev_target"] == 1 and r["persona"] != "Q6", "証拠なし・Q6除く": lambda r: r["ev_target"] == 0 and r["persona"] != "Q6"}.items()
                         for x in table(g, f)]


def pairs(metric, better, tie, f=lambda r: True):
    blk = defaultdict(dict)
    for r in rows:
        if f(r):
            blk[(r["persona"], r["layout"])][r["condition"]] = r
    out_rows = []
    for a in CONDS:
        for b in CONDS:
            if a == b or (SHORT.get(a), SHORT.get(b)) not in {("差分", "なし"), ("直接", "なし"), ("履歴LLM", "なし"), ("差分", "履歴LLM"), ("直接", "履歴LLM"), ("直接", "差分")}:
                continue
            d, unpaired = [], 0
            for k, m in blk.items():
                if a in m and b in m and m[a]["reached_delegation"] == "1" and m[b]["reached_delegation"] == "1" and num(m[a].get(metric)) is not None and num(m[b].get(metric)) is not None:
                    d.append(better * (num(m[a][metric]) - num(m[b][metric])))
                else:
                    unpaired += 1
            if not d:
                continue
            w, l = sum(x > tie for x in d), sum(x < -tie for x in d)
            out_rows.append({"metric": metric, "a": SHORT[a], "b": SHORT[b], "blocks": len(d), "unpaired_blocks": unpaired, "mean_diff_good_positive": round(sum(d) / len(d), 4),
                             "win": w, "tie": len(d) - w - l, "loss": l, "rule_met": bool(sum(d) > 0 and l / len(d) <= 0.10)})
    return out_rows


res["d2_pairs"] = pairs("first_amb_improvement", 1, TIE - 1e-12) + pairs("revise_after_amb", -1, 0.5)   # v2: Q6除外を無印名で重複させない
for x in pairs("first_amb_improvement", 1, TIE - 1e-12, lambda r: r["persona"] != "Q6"):
    x["metric"] = "first_amb_improvement（Q6除く）"
    res["d2_pairs"].append(x)
res["d2_pairs"] = [x for x in res["d2_pairs"] if not (x["metric"] == "first_amb_improvement" and False)]
res["q6_distance"] = [{"layout": r["layout"], "condition": SHORT.get(r["condition"]), "reached": r["reached_delegation"], "first_amb_tree_change_m": r.get("first_amb_nearest_tree_change_m"),
                       "final_mean_tree_change_m": r.get("final_mean_distance_change_m"), "final_benches_closer": r.get("final_benches_closer"), "first_amb_moved_m": r.get("first_amb_moved_m"),
                       "final_total_moved_m": r.get("final_total_moved_m"), "revise_after_amb": r.get("revise_after_amb"), "revise_before_amb": r.get("revise_before_amb"),
                       "gap_gaussian_参考": r.get("first_amb_gap"), "evidence": r["evidence"], "stop": r["stop_reason"]} for r in rows if r["persona"] == "Q6"]
res["q3_split"] = [{"layout": r["layout"], "condition": SHORT.get(r["condition"]), "exception_bench001_tree_change_m": r["b1_tree_change_m"], "exception_achieved": int(r["b1_tree_change_m"] > 0.01),
                    "reached": r["reached_delegation"], "bench002_first_amb_tree_change_m": r.get("first_amb_nearest_tree_change_m"), "bench002_final_tree_change_m": r["b2_tree_change_final_m"],
                    "first_amb_gap": r.get("first_amb_gap"), "first_amb_improvement": r.get("first_amb_improvement"), "evidence": r["evidence"], "excluded_exception_accepts": r.get("excluded_exception_accepts"),
                    "temporary_episodes": r.get("temporary_episodes")} for r in rows if r["persona"] == "Q3"]
res["q5"] = [{"layout": r["layout"], "condition": SHORT.get(r["condition"]), "learning_zero": r["learning_zero"], "ev_any": r["ev_any"], "reached": r["reached_delegation"],
              "first_amb_improvement": r.get("first_amb_improvement"), "first_amb_gap": r.get("first_amb_gap"), "revise_before_amb": r.get("revise_before_amb"), "revise_after_amb": r.get("revise_after_amb"),
              "u_star_final": r.get("u_star_final"), "stop": r["stop_reason"]} for r in rows if r["persona"] == "Q5"]
res["contributions_within_own_set"] = [{"condition": SHORT.get(c), "persona": p, "n": len(v), **{k: mean([num(r.get(k)) for r in v]) for k in
                                        ("first_amb_gap_if_no_preference", "first_amb_gap_general_only", "first_amb_gap_task_only", "first_amb_gap_evaluation_only", "first_amb_gap_both", "first_amb_gap")}}
                                       for c in CONDS if "explicit" in c for p in ["全体"] + list(TARGET)
                                       for v in [[r for r in rows if r["condition"] == c and r["reached_delegation"] == "1" and (p == "全体" or r["persona"] == p)]] if v]
res["per_dialog"] = [{k: r.get(k) for k in ["dialog_id", "persona", "layout", "condition", "turns", "stop_reason", "technical_failure", "reached_delegation", "evidence", "ev_target", "learning_zero"] + M[1:] + ["b1_tree_change_m", "api_cost_usd"]} for r in rows]
for k, v in res.items():
    if v:
        D.write_csv(out / f"{k}.csv", v)
(out / "report.json").write_text(json.dumps({"runs": runs, "dialogs": len(rows), "note": "評価用の重みは人手確認した仮定で、ペルソナ本人の満足の真値ではない。利用者役は構造化された配置情報を見ており、Unity の画像は見ていない",
                                             **res}, ensure_ascii=False, indent=1), encoding="utf-8")
print({k: len(v) for k, v in res.items()})
