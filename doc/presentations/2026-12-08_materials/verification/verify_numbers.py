"""図表・原稿・台帳の数値を、元の記録から独立に計算し直して照合する（読み取りだけ。API・実験なし）。

実行（リポジトリの根から）: python3 doc/presentations/2026-12-08_materials/verification/verify_numbers.py
出力: verification_report.json・verification_report.md、integrity_after.json（台帳・凍結・元結果のハッシュを開始時と比較）
- 図の値（figures/data/*.json）は report.json 由来。ここでは selections.jsonl・台帳・保存した payload から計算し直して突き合わせる。
"""
import csv
import glob
import hashlib
import json
import os
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
M = ROOT / "doc/presentations/2026-12-08_materials"
NV = ROOT / "doc/research/nextver_v15"
S2 = NV / "compress_long_v1/stage2"
checks = []


def jl(p):
    return [json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()]


def jd(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def check(area, item, expected, actual, source, tol=None):
    if tol is not None and isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        ok = abs(expected - actual) <= tol
    else:
        ok = expected == actual
    checks.append({"area": area, "item": item, "expected": expected, "actual": actual, "ok": ok, "source": source})


# ------------------------------------------------------------------ 長系列（selections.jsonl から計算し直す）
sel = [r for r in jl(S2 / "nv15-cmplong-sel-1/selections.jsonl") if r["status"] == "ok"]
opps = {o["opp_id"]: o for o in jl(S2 / "opportunities.jsonl")}
src_sel = "doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl"
for c, exp in (("F", 12), ("R", 4), ("C", 10)):
    k = sum(1 for r in sel if r["cond"] == c and opps[r["opp_id"]].get("truth") and r["success"] == 1)
    check("長系列", f"{c} 区間内", exp, k, src_sel)
check("長系列", "区間ありのセル（各条件）", 12, sum(1 for r in sel if r["cond"] == "F" and opps[r["opp_id"]].get("truth")), src_sel)
check("長系列", "全選択（成功）", 48, len(sel), src_sel)
by = {(r["opp_id"], r["cond"], r["repeat"]): r for r in sel}


def pair(c1, c2):
    out = Counter()
    pts = Counter()
    for (oid, c, rp), r in by.items():
        if c != c1 or not opps[oid].get("truth"):
            continue
        a, b = r["success"], by[(oid, c2, rp)]["success"]
        k = "better" if b > a else "worse" if b < a else "same"
        out[k] += 1
        if k != "same":
            pts[(k, oid)] += 1
    return dict(out), sorted({f"{k}:{o}" for (k, o) in pts})


cf, cf_pts = pair("F", "C")
cr, cr_pts = pair("R", "C")
check("長系列", "C 対 F（悪化・不変）", {"worse": 2, "same": 10}, cf, src_sel)
check("長系列", "C 対 F の悪化の固有時点", ["worse:L3|E3"], cf_pts, src_sel)
check("長系列", "C 対 R（改善・不変）", {"better": 6, "same": 6}, cr, src_sel)
check("長系列", "C 対 R の改善の固有時点", ["better:L1|E1", "better:L1|E2", "better:L2|E1"], cr_pts, src_sel)
tok = {c: sum(r["prompt_tokens"] for r in sel if r["cond"] == c) for c in "FRC"}
check("長系列", "入力合計 F・R・C（prompt_tokens）", {"F": 93698, "R": 60758, "C": 66564}, tok, src_sel)
check("長系列", "C の入力合計の F 比削減（%）", 29.0, round(100 * (1 - tok["C"] / tok["F"]), 1), src_sel)
red, cmr = {}, {}
for oid in opps:
    t = {c: [r["prompt_tokens"] for r in sel if r["opp_id"] == oid and r["cond"] == c] for c in "FRC"}
    mean = {c: sum(v) / len(v) for c, v in t.items()}
    red[oid] = round(100 * (1 - mean["C"] / mean["F"]), 1)
    cmr[oid] = round(mean["C"] - mean["R"])
ge30 = sorted(o for o, v in red.items() if v >= 30)
check("長系列", "30% 以上の時点", ["L1|E3", "L2|E2", "L3|E2", "L3|E3"], ge30, src_sel)
check("長系列", "回復した 3 時点の削減（%）", {"L1|E1": 8.2, "L1|E2": 25.9, "L2|E1": 13.7}, {o: red[o] for o in ("L1|E1", "L1|E2", "L2|E1")}, src_sel)
nonnull = {o: v for o, v in cmr.items() if v != 0}
check("長系列", "メモリありの時点数・null の時点数", [6, 2], [len(nonnull), len(cmr) - len(nonnull)], src_sel)
check("長系列", "メモリの実増分 C−R の範囲（トークン）", [428, 594], [min(nonnull.values()), max(nonnull.values())], src_sel)
r_ok = {o: all(by[(o, "R", rp)]["success"] == 1 for rp in (0, 1)) for o in ("L1|E3", "L2|E2")}
check("長系列", "30% 以上でメモリありの成功 2 時点は R も成功", {"L1|E3": True, "L2|E2": True}, r_ok, src_sel)
d = {c: sorted({by[("L3|E3", c, rp)]["distance_m"] for rp in (0, 1)}) for c in "FRC"}
check("長系列", "L3・E3 の距離（m）", {"F": [2.94], "R": [3.54], "C": [3.54]}, d, src_sel)
check("長系列", "L3・E3 の C の区間外距離（m）", 0.04, round(d["C"][0] - opps["L3|E3"]["truth"][1], 2), src_sel)
cost = {c: round(sum(r["cost_usd"] for r in sel if r["cond"] == c), 6) for c in "FRC"}
check("長系列", "評価時点の選択費用（台帳推計）", {"F": 0.195926, "R": 0.129476, "C": 0.141268}, cost, src_sel)
check("長系列", "選択費用の C の F 比（%）", -27.9, round(100 * (cost["C"] / cost["F"] - 1), 1), src_sel)
chk = jd(S2 / "input_checks.json")
check("長系列", "restrictions_visible（全 8 時点）", [0] * 8, [p["memory_rec"]["restrictions_visible"] for p in chk["points"]], "stage2/input_checks.json")
check("長系列", "F の手番（L1・L2・L3）", [20, 44, 70, 29, 67, 31, 45, 66], [p["turns_F"] for p in chk["points"]], "stage2/input_checks.json")
check("長系列", "R・C の手番", [4] * 8, [p["turns_R"] for p in chk["points"]], "stage2/input_checks.json")
pres = []
for p in chk["points"]:
    w0 = p["window"]["window_start"]
    pres.append(sum(1 for q in opps[p["opp_id"]]["snapshot"]["common"].get("presented_proposals") or [] if q.get("description_turn", 0) >= w0))
check("長系列", "R・C の窓内の提示案の数", [1] * 8, pres, "stage2/opportunities.jsonl（presented_proposals × window_start）")
check("長系列", "構造の検査の合格", True, chk["summary"]["structural_pass"], "stage2/input_checks.json")
check("長系列", "実状態の要約と仮状態の差（時点数）", 0, len(chk["summary"]["interpretation_differences"]), "stage2/input_checks.json")

# ------------------------------------------------------------------ 台帳（実 API）
led = jl(ROOT / "python-backend/data/api_ledger.jsonl")
fr = [r for r in led if str(r.get("run_id", "")).startswith("nv15-cmplong")]
hist = [r for r in fr if r["run_id"] == "nv15-cmplong-hist-1"]
check("台帳", "第 2 段階の送信数", 164, len(fr), "python-backend/data/api_ledger.jsonl")
check("台帳", "第 2 段階の費用（予約込み）", 1.511558, round(sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in fr), 6), "api_ledger.jsonl")
check("台帳", "解釈の送信・失敗・費用・予約", [74, 1, 0.659146, 0.029872],
      [len(hist), sum(1 for r in hist if r.get("status") != "ok"), round(sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in hist), 6),
       round(sum(r.get("cost_reserved_usd") or 0 for r in hist), 6)], "api_ledger.jsonl")
check("台帳", "短系列の送信・費用", [42, 0.385742], [sum(1 for r in fr if r["run_id"] == "nv15-cmplong-short-1"),
                                            round(sum(r.get("cost_usd") or 0 for r in fr if r["run_id"] == "nv15-cmplong-short-1"), 6)], "api_ledger.jsonl")
check("台帳", "台帳全体（送信・費用・出力）", [7951, 59.74666, 1011227],
      [len(led), round(sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in led), 6),
       sum((r.get("completion_tokens") or 0) + (r.get("output_tokens_reserved") or 0) for r in led)], "api_ledger.jsonl")

# ------------------------------------------------------------------ 短系列
ssel = [r for r in jl(S2 / "nv15-cmplong-short-1/selections.jsonl") if r["status"] == "ok"]
sopps = {o["opp_id"]: o for o in jl(NV / "compress_v1/nv15-compress-hist-1/opportunities.jsonl")}
old = [r for r in jl(NV / "compress_v1/nv15-compress-sel-1/selections.jsonl") if r["status"] == "ok"]
newc = {r["cell"]: r for r in ssel if r["cond"] == "C"}
oldc = {r["cell"]: r for r in old if r["cond"] == "C" and r["opp_id"] in ("Q3|O2", "Q8|O1")}
c2 = sum(1 for cell, r in {**newc, **oldc}.items() if sopps[r["opp_id"]].get("truth") and r["success"] == 1)
check("短系列", "C v2 区間内（新規 28＋入力不変の旧 C 4）", 26, c2, "stage2/nv15-cmplong-short-1/selections.jsonl＋compress_v1 の旧 C")
for c, exp in (("F", 28), ("R", 2)):
    check("短系列", f"旧 {c} 区間内（再利用）", exp, sum(1 for r in old if r["cond"] == c and sopps[r["opp_id"]].get("truth") and r["success"] == 1),
          "compress_v1/nv15-compress-sel-1/selections.jsonl")
check("短系列", "参考 C v1 区間内（保持）", 25, sum(1 for r in old if r["cond"] == "C" and sopps[r["opp_id"]].get("truth") and r["success"] == 1),
      "compress_v1/nv15-compress-sel-1/selections.jsonl")
oldf = {r["cell"]: r for r in old if r["cond"] == "F"}
drift = [r for r in ssel if r["cond"] == "F"]
check("短系列", "F の時期差の確認（同じ候補）", 14, sum(1 for r in drift if oldf[r["cell"]]["candidate_id"] == r["candidate_id"]), "nv15-cmplong-short-1/selections.jsonl")
check("短系列", "旧 v1 の C の入力の F 比（実測、%）", -5.2,
      round(100 * (sum(r["prompt_tokens"] for r in old if r["cond"] == "C") / sum(r["prompt_tokens"] for r in old if r["cond"] == "F") - 1), 1),
      "compress_v1/nv15-compress-sel-1/selections.jsonl")
fsame = {r["opp_id"]: r["prompt_tokens"] for r in drift}
cmean = {o: sum(r["prompt_tokens"] for r in ssel if r["cond"] == "C" and r["opp_id"] == o) / 2 for o in fsame}
check("短系列", "C v2 の入力の F 比（同時期に取得した F・14 機会、実測、%）", -3.1, round(100 * (sum(cmean.values()) / sum(fsame.values()) - 1), 1),
      "nv15-cmplong-short-1/selections.jsonl（C 28・F 14）")
ft = [len(o["snapshot"]["common"]["dialogue_history"]) for o in sopps.values() if o.get("reached")]
check("短系列", "F の手番の範囲", [7, 25], [min(ft), max(ft)], "compress_v1/nv15-compress-hist-1/opportunities.jsonl")

# ------------------------------------------------------------------ 図の値（figures/data/*.json）と、上の計算の突き合わせ
F = M / "figures/data"
f3 = jd(F / "fig03_fit_short_long.json")["panels"]
long_p = next(v for k, v in f3.items() if k.startswith("長系列"))
short_p = next(v for k, v in f3.items() if k.startswith("短系列"))
check("図", "fig03 長系列の分子／分母", [[12, 12], [4, 12], [10, 12]], [[x["in_interval"], x["defined_cells"]] for x in long_p], "figures/data/fig03")
check("図", "fig03 短系列の分子／分母", [[28, 28], [2, 28], [26, 28]], [[x["in_interval"], x["defined_cells"]] for x in short_p], "figures/data/fig03")
f4 = jd(F / "fig04_l3e3_distance.json")
check("図", "fig04 距離と区間外", [[2.94, 2.94], [3.54, 3.54], [3.54, 3.54], 0.04, [2.5, 3.5]],
      [sorted(f4["distances"]["F"]), sorted(f4["distances"]["R"]), sorted(f4["distances"]["C"]), f4["C_outside_by_m"], f4["truth"]], "figures/data/fig04")
f5 = jd(F / "fig05_input_reduction.json")
check("図", "fig05 8 点の削減（%）", {o: red[o] for o in red}, {p["opp_id"]: round(100 * p["reduction_C_vs_F_measured"], 1) for p in f5["points"]}, "figures/data/fig05")
check("図", "fig05 分類", {"L1|E1": "recovered", "L1|E2": "recovered", "L2|E1": "recovered", "L1|E3": "both", "L2|E2": "both",
                         "L3|E1": "nomem", "L3|E2": "nomem", "L3|E3": "cfail"}, {p["opp_id"]: p["category"] for p in f5["points"]}, "figures/data/fig05")
check("図", "fig05 全体の削減", 0.2896, round(f5["overall_reduction_C_vs_F"], 4), "figures/data/fig05", tol=0.0001)
f6 = jd(F / "fig06_cost_measured_vs_model.json")
check("図", "fig06 選択費用", cost, f6["measured_selection_cost_usd"], "figures/data/fig06")
rng = f6["model_net_at_last_eval_point_usd"]
check("図", "fig06 モデル試算の範囲（共通・配分・全額）", [[0.0499, 0.0512], [-0.0213, -0.0173], [-0.1881, -0.1567]],
      [[round(rng[k]["min"], 4), round(rng[k]["max"], 4)] for k in ("shared_0", "allocated_increment", "full_interpreter")], "figures/data/fig06")
f10 = jd(F / "fig10_a26_short_v1_v2.json")["bars"]
check("図", "fig10 短系列 F・R・C v1・C v2", [[28, 28], [2, 28], [25, 28], [26, 28]], [[x["in_interval"], x["defined_cells"]] for x in f10], "figures/data/fig10")
f9 = jd(F / "fig09_a27_long_points.json")["rows"]
check("図", "fig09 C−R（実測）", [str(cmr[o]) if cmr[o] else "0（null）" for o in opps], [r["C − R（実測）"] for r in f9], "figures/data/fig09")

# ------------------------------------------------------------------ 台帳（実験一覧）のうち、保存記録から計算できるもの
D = ROOT / "doc/experiments"
R = ROOT / "doc/research"


def hist_range(path, roles):
    lens = []
    for r in jl(path):
        if (r.get("ledger") or {}).get("role") in roles:
            msgs = ((r.get("transport") or {}).get("request") or {}).get("messages") or []
            try:
                u = json.loads(msgs[-1]["content"])
            except Exception:
                continue
            for k in ("dialogue", "dialogue_history", "history"):
                if isinstance(u.get(k), list):
                    lens.append(len(u[k]))
                    break
    return [min(lens), max(lens)]


m4 = jd(D / "b_llm_comparison/eval-structured-evaluation/meta.json")
m5 = jd(D / "b_llm_comparison/eval-nl-evaluation/meta.json")
check("実験台帳", "E04 試行・API・費用", [64, 128, 1.094852], [m4["trials"], m4["api"]["calls"], m4["api"]["cost_usd"]], "b_llm_comparison/eval-structured-evaluation/meta.json")
check("実験台帳", "E05 試行・API・費用", [20, 96, 0.425672], [m5["trials"], m5["api"]["calls"], m5["api"]["cost_usd"]], "b_llm_comparison/eval-nl-evaluation/meta.json")
r4 = jd(D / "b_llm_comparison/eval-structured-evaluation/report.json")["pairs"]["history_llm_vs_no_preference"]
check("実験台帳", "E04 履歴LLM 対 なし（勝・分・負）", [8, 1, 3], [r4["win"], r4["tie"], jd(D / "b_llm_comparison/eval-structured-evaluation/report.json")["pairs"]["no_preference_vs_history_llm"]["win"]],
      "eval-structured-evaluation/report.json")
check("実験台帳", "E04・E05・E06 の生の API 本文の保存", [0, 0, 0],
      [len(glob.glob(str(D / d / "**/api_calls.jsonl"), recursive=True)) for d in ("b_llm_comparison/eval-structured-evaluation", "b_llm_comparison/eval-nl-evaluation",
                                                                              "persona_dialogue/eval-persona-sol-1")], "doc/experiments（api_calls.jsonl の有無）")
cfg7 = jd(ROOT / "python-backend/config/frozen/config_v7_2026-11-21.json")
hm = [v for k, v in cfg7.items() if isinstance(v, dict) and "history_max_turns" in v]
check("実験台帳", "凍結設定 v7 の履歴の上限", 30, hm[0]["history_max_turns"] if hm else None, "python-backend/config/frozen/config_v7_2026-11-21.json")
tr = jl(D / "D/D1-structured-1/trace/trials.jsonl")
lens = [len(json.loads(t["history_payload"]["messages"][-1]["content"]).get("dialogue", json.loads(t["history_payload"]["messages"][-1]["content"]).get("dialogue_history", [])))
        for t in tr]
check("実験台帳", "E11 履歴LLM の実入力の範囲", [0, 8], [min(lens), max(lens)], "D/D1-structured-1/trace/trials.jsonl")
check("実験台帳", "E12 履歴LLM の実入力の範囲", [1, 8], hist_range(D / "D/D1-nl-1/record/api_calls.jsonl", ("history_selector",)), "D/D1-nl-1/record/api_calls.jsonl")
check("実験台帳", "E12 送信数", 126, len(jl(D / "D/D1-nl-1/record/api_calls.jsonl")), "D/D1-nl-1/record/api_calls.jsonl")
check("実験台帳", "E13 送信数・実入力の範囲", [634, [1, 10]], [len(jl(D / "D/D2-t0/record/api_calls.jsonl")), hist_range(D / "D/D2-t0/record/api_calls.jsonl", ("history_selector",))],
      "D/D2-t0/record/api_calls.jsonl")
rep14 = jd(R / "distance_v1/sim-unseen-1/report/report.json")
check("実験台帳", "E14 系列数・各仮説の n", [2200, 1400, 1400, 1200, 50],
      [rep14["sequences"], rep14["hypotheses"]["H1_S_minus_F_in_interval"]["n"], rep14["hypotheses"]["H2a_S_minus_P_in_interval"]["n"],
       rep14["hypotheses"]["H2b_S_minus_P_in_interval_appropriate"]["n"], rep14["hypotheses"]["H3_S_minus_R_in_interval_continuation"]["n"]], "sim-unseen-1/report/report.json")
c23 = [hist_range(R / f"distance_v1/{d}/record/api_calls.jsonl", ("history_selector",)) for d in ("dist-C2-t0", "dist-C3-t1")]
check("実験台帳", "E16 H・M の選択入力の履歴の範囲", [[1, 24], [1, 24]], c23, "distance_v1/dist-C2-t0・dist-C3-t1/record/api_calls.jsonl")


def opp_range(p, key="snapshot"):
    ls = []
    for o in jl(p):
        sn = o.get(key) or {}
        c = (sn.get("common") if isinstance(sn, dict) else None) or o.get("common")
        if c:
            ls.append(len(c["dialogue_history"]))
    return [min(ls), max(ls)]


check("実験台帳", "E18 履歴の範囲", [4, 25], opp_range(NV / "dev-diag-1/snapshots.jsonl"), "nextver_v15/dev-diag-1/snapshots.jsonl")
check("実験台帳", "E20 履歴の範囲", [4, 25], opp_range(NV / "nv15-prelim-hist-1/opportunities.jsonl"), "nextver_v15/nv15-prelim-hist-1/opportunities.jsonl")
check("実験台帳", "E21 履歴の範囲", [9, 29], opp_range(NV / "seqdiag_v1/nv15-seqdiag-hist-1/opportunities.jsonl"), "seqdiag_v1/nv15-seqdiag-hist-1/opportunities.jsonl")
check("実験台帳", "E23 履歴の範囲（短・負荷）", [[9, 29], [59, 79]], [opp_range(NV / "seqdiag_v2/track2/replay_v2/opportunities_short.jsonl"),
                                                     opp_range(NV / "seqdiag_v2/track2/opportunities_load.jsonl")], "seqdiag_v2/track2")
check("実験台帳", "E09 未見の発話数（構成案の 42 を訂正）", 43, jd(R / "scope_v3/unseen-v4-1/summary.json")["utterances"], "scope_v3/unseen-v4-1/summary.json")
b = jd(NV / "budget_nextver.json")
check("実験台帳", "E18・E19・E20・E21・E23・E25 の送信数", [323, 179, 695, 153, 88, 160],
      [b["usage_dev_diagnosis"]["calls"], b["usage_presentation_compare"]["calls"], b["usage_independent_prelim"]["total_calls"], b["usage_gate_seqdiag"]["total_calls"],
       b["usage_tracks_2026_12_04"]["track2"]["calls"], b["usage_compress_2026_12_04"]["total_calls"]], "nextver_v15/budget_nextver.json")
check("実験台帳", "E18・E19・E20・E21・E23・E25 の費用", [3.311166, 2.242848, 6.582874, 1.590122, 1.654104, 1.399954],
      [b["usage_dev_diagnosis"]["cost_usd"], b["usage_presentation_compare"]["cost_usd"], b["usage_independent_prelim"]["total_usd"], b["usage_gate_seqdiag"]["total_usd"],
       b["usage_tracks_2026_12_04"]["track2"]["usd"], b["usage_compress_2026_12_04"]["total_usd"]], "nextver_v15/budget_nextver.json")
nd = list(csv.DictReader(open(D / "net_delta_comparison/judgements.csv", encoding="utf-8-sig")))
check("実験台帳", "E02 行数・固有記録・方式数", [200, 37, 5], [len(nd), len({r["record"] for r in nd}), len({r["variant"] for r in nd})], "net_delta_comparison/judgements.csv")

# ------------------------------------------------------------------ 整合（開始時と同じか）
before = jd(M / "verification/integrity_before.json")
after = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in before["files"]}
changed = [f for f in before["files"] if before["files"][f] != after[f]]
(M / "verification/integrity_after.json").write_text(json.dumps({"taken_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "files": after, "changed": changed},
                                                                ensure_ascii=False, indent=1), encoding="utf-8")
check("整合", "台帳・予算・凍結・元結果のハッシュが開始時と同じ（111 ファイル）", [], changed, "verification/integrity_before.json → integrity_after.json")

ok = sum(1 for c in checks if c["ok"])
(M / "verification/verification_report.json").write_text(json.dumps({"ok": ok, "total": len(checks), "checks": checks}, ensure_ascii=False, indent=1), encoding="utf-8")
lines = [f"# 数値照合の結果（{time.strftime('%Y-%m-%d %H:%M')}）", "", f"- 合計 {len(checks)} 項目、一致 {ok}、不一致 {len(checks) - ok}。",
         "- 期待値は原稿・図表・台帳に書いた値。実際値は元の記録（selections.jsonl・台帳・保存した payload・meta/report）から独立に計算し直した値。", "",
         "| 区分 | 項目 | 期待 | 実際 | 一致 | 出典 |", "|---|---|---|---|---|---|"]
for c in checks:
    lines.append(f"| {c['area']} | {c['item']} | {json.dumps(c['expected'], ensure_ascii=False)} | {json.dumps(c['actual'], ensure_ascii=False)} | {'○' if c['ok'] else '×'} | {c['source']} |")
(M / "verification/verification_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(ok, "/", len(checks))
for c in checks:
    if not c["ok"]:
        print("NG", c["area"], c["item"], c["expected"], c["actual"])
