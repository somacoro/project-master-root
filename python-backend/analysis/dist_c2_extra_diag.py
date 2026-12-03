"""C2 等の実API記録への追加診断（dist-c2-extra-diag-v1、2026-12-02、無料・開発用）。

dist_failure_diag.py の出力（opportunity_stages.csv・utterances.csv）と保存した候補・状態から、次の2つを出す。

1. S の再採点（`s_rescore.csv`）: 段階 5（使った証拠あり・区間外）と成功の機会で、保存した候補集合を、
   保存した証拠から作り直した推定（distance_pref.derive / cost、設定 v14 のまま）で採点し直す。
   - 片側だけの証拠（certain_violation_only／unused）で罰が 0 の候補が区間の内外に複数ある → 推定不足（片側）
   - 両側の推定で選んだ候補に罰がある → 仮説の平均による選択（区間が広い）
   S の選択は記録の選択と一致することを確かめる（一致しなければ diverged として出す）。
2. 数値の距離範囲の言明（`range_statements.csv`）: 機会の前に、利用者役が「a〜b m」の形で木との距離範囲を述べたか、
   それが評価区間と一致するかを、正規表現で粗く判定する（**人の確認前の自動判定**。表現の取りこぼし・誤検出があり得る）。

方式・評価規則は変えない。結果は開発用の診断で、新方式の有効性の根拠にしない。
使い方: python analysis/dist_c2_extra_diag.py <run_dir> [--diag <failure_diag_dir>]
"""
import argparse
import collections
import csv
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend import distance_pref as DP  # noqa: E402
from plaza_backend.config import BACKEND_ROOT, load_config  # noqa: E402

VERSION = "dist-c2-extra-diag-v1"
B2 = "bench-002"
RNG = re.compile(r"(\d+(?:\.\d+)?)\s*(?:m|メートル)?\s*[〜~～\-－]\s*(\d+(?:\.\d+)?)\s*(?:m|メートル)")


def ranges(text):
    return [(float(a), float(b)) for a, b in RNG.findall(text or "")]


def _csv(p):
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _write(p, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r)) or ["empty"]
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def rescore(run, opp, dialogs, truth, cfg, lam):
    out = []
    for r in opp:
        if r["condition"] != "distance_S" or r["stage"] not in ("5_estimate_or_selection", "6_success"):
            continue
        d = [x for x in dialogs if x["dialog_id"] == r["dialog_id"] and x["technical_failure"] == "0"][-1]
        sdir = run / "sessions" / d["session_id"]
        ev = [json.loads(l) for l in open(sdir / "events.jsonl", encoding="utf-8")]
        tag = r["task"]
        pid = d.get(f"{tag}_first_delegation_proposal_id")
        cg = next(e for e in ev if e["event_type"] == "candidates_generated" and e.get("proposal_id") == pid)
        pp = next(e for e in ev if e["event_type"] == "proposal_presented" and e.get("proposal_id") == pid)
        tree = next(o for o in pp["proposed_scene"]["objects"] if o["type_id"] == "tree")["position_m"]
        st = json.loads((sdir / "committed_scene.json").read_text(encoding="utf-8"))["preference_state"]["distance"]
        m = cg["comparison_selections"]["_distance"]["modes"]["distance_S"]
        used = set(m["estimate"]["used_evidence_ids"])
        est = DP.derive([{**e, "status": "active"} for e in st["evidence"] if e["evidence_id"] in used], cfg)
        iv = truth[r["persona"]][f"b2_{tag}"]
        sc = []
        for c in cg["candidates"]:
            dd = math.hypot(c["target_positions"][B2][0] - tree["x"], c["target_positions"][B2][1] - tree["z"])
            pen = cfg["alpha_per_scale"] * DP.cost(est, dd, cfg) if est.get("_hyps") else 0.0
            sc.append((round(pen + lam * c["change_cost"], 12), round(c["change_cost"], 12), c["candidate_id"], pen, dd))
        sc.sort()
        pick = sc[0]
        zero_in = sum(1 for x in sc if x[3] == 0 and iv[0] <= x[4] <= iv[1])
        zero_out = sum(1 for x in sc if x[3] == 0 and not iv[0] <= x[4] <= iv[1])
        in_iv = [x for x in sc if iv[0] <= x[4] <= iv[1]]
        if r["stage"] == "6_success":
            kind = "success"
        elif est["status"] == "partially_identified":
            kind = "estimate_one_sided"
        elif pick[3] > 0:
            kind = "two_sided_wide_hypotheses"
        else:
            kind = "two_sided_zero_penalty_out_of_interval"
        out.append({"dialog_id": r["dialog_id"], "task": tag, "persona": r["persona"], "truth_interval": json.dumps(iv),
                    "estimate_status": est["status"], "constraints": json.dumps(est.get("constraints"), ensure_ascii=False),
                    "lower_cost": est.get("lower_cost", ""), "upper_cost": est.get("upper_cost", ""),
                    "pick_candidate": pick[2], "recorded_pick": cg["comparison_selections"]["distance_S"]["candidate_id"], "matches_record": int(pick[2] == cg["comparison_selections"]["distance_S"]["candidate_id"]),
                    "pick_distance_m": round(pick[4], 3), "pick_penalty": round(pick[3], 5),
                    "zero_penalty_in_interval": zero_in, "zero_penalty_out_of_interval": zero_out,
                    "best_in_interval_penalty": round(min((x[3] for x in in_iv), default=float("nan")), 5),
                    "n_candidates": len(sc), "kind": kind})
    return out


def range_table(opp, utt, truth):
    rows = []
    for o in opp:
        if o["stage"].startswith("0_") or o["stage"] == "x_undefined_interval":
            continue
        did, tk = o["dialog_id"], o["task"]
        before = [u for u in utt if u["dialog_id"] == did and
                  ((u["task"] == "task1" and (tk == "task2" or u["before_opportunity"] == "1")) or
                   (u["task"] == "task2" == tk and u["before_opportunity"] == "1"))]
        rs = [(rg, u["category"]) for u in before for rg in ranges(u["utterance"])]
        iv = truth[o["persona"]][f"b2_{tk}"]
        match = [c for rg, c in rs if abs(rg[0] - iv[0]) < 1e-9 and abs(rg[1] - iv[1]) < 1e-9]
        rows.append({"dialog_id": did, "condition": o["condition"], "persona": o["persona"], "task": tk, "group": o["group"],
                     "stage": o["stage"], "success": o["success"], "truth_interval": json.dumps(iv),
                     "ranges_stated_before": json.dumps(sorted({rg for rg, _ in rs})),
                     "range_matching_truth_before": int(bool(match)),
                     "categories_with_matching_range": " ".join(sorted(set(match)))})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--diag", default=None, help="dist_failure_diag の出力先（既定 <run>/failure_diag_v1）")
    a = ap.parse_args(argv)
    run = Path(a.run)
    diag = Path(a.diag) if a.diag else run / "failure_diag_v1"
    cfg_all = load_config()
    cfg = DP.settings(cfg_all)
    lam = cfg_all["planner"]["change_cost_weight"]
    truth = json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]
    opp, utt, dialogs = _csv(diag / "opportunity_stages.csv"), _csv(diag / "utterances.csv"), _csv(run / "dialogs.csv")
    out = diag / "extra"
    out.mkdir(exist_ok=True)
    rs = rescore(run, opp, dialogs, truth, cfg, lam)
    rt = range_table(opp, utt, truth)
    _write(out / "s_rescore.csv", rs)
    _write(out / "range_statements.csv", rt)
    by = collections.defaultdict(collections.Counter)
    for r in rt:
        k = "matching_range_before" if r["range_matching_truth_before"] else ("other_range_before" if r["ranges_stated_before"] != "[]" else "no_range_before")
        by[r["condition"]][f"{k}:{'success' if r['success'] == '1' else 'fail'}"] += 1
    cat_all, cat_rng = collections.Counter(), collections.Counter()
    for u in utt:
        cat_all[u["category"]] += 1
        cat_rng[u["category"]] += int(bool(ranges(u["utterance"])))
    summ = {"version": VERSION, "run": str(run), "lambda_change_cost": lam, "settings_version": cfg["version"],
            "s_rescore_kinds": dict(collections.Counter(r["kind"] for r in rs)),
            "s_rescore_all_match_record": all(r["matches_record"] for r in rs),
            "range_by_condition": {c: dict(sorted(v.items())) for c, v in sorted(by.items())},
            "utterances_with_numeric_range_by_category": {k: f"{cat_rng[k]}/{cat_all[k]}" for k in cat_all},
            "note": "数値範囲は正規表現による粗い自動判定（人の確認前）。再採点は保存した候補・証拠・設定 v14 による。開発用の診断で、有効性の根拠にしない"}
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False))
    return summ


if __name__ == "__main__":
    main()
