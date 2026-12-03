"""次版 v15-dev の開発診断の原因別の整理（無料、実API の記録を読むだけ）。版: nextver-dev-analysis-v1

事例ごと・カテゴリごとに次を並べる。自動判定・代理はすべて人の確認前で、事例の意図ラベルは未確認（正解ラベルとして扱わない）。
- 利用できる情報が観測されていたか（代理: 開発用の正規表現分類器で、評価区間と同じ範囲の言明が機会の前にあったか、範囲の手掛かりつきか）
- 抽出: 解釈器 v6 が取り出した言明と、開発用分類器の範囲の言明の食い違い（取りこぼしの候補・誤抽出の候補）、検証で捨てた理由
- 状態: 正常な根拠不足／取りこぼし（代理）／誤った適用、範囲・期限・対象の判定（保留・適用しない理由）
- 記録の確認の再対応の不一致
- 正しい状態の後の選択（B）、A・B の改善・悪化・不変、D との差
- 数値の希望と、評価語だけの証拠の違い（カテゴリ K4a と、数値の帯の事例）
- 費用・遅延・失敗
同じ対話由来の機会・反復は独立標本ではない。開発診断で、有効性の確証・対話の負担の改善ではない。
"""
import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dist_stated_range_dev as SR                         # noqa: E402
import nextver_fixed_history as FH                         # noqa: E402

VERSION = "nextver-dev-analysis-v1"
A, B, D = FH.COND_A, FH.COND_B, FH.COND_D


def _jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


def analyze(out_dir, cases_path):
    out = Path(out_dir)
    cases = {c["case_id"]: c for c in json.loads(Path(cases_path).read_text(encoding="utf-8"))["cases"]}
    snaps = {r["case_id"]: r for r in _jsonl(out / "snapshots.jsonl")}
    sel = {}
    for r in _jsonl(out / "selections.jsonl"):
        sel[r["cell"]] = r
    logs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (out / "replay_logs").glob("*.json")}
    tr = FH.truth()
    rows = []
    for cid, c in cases.items():
        s = snaps.get(cid)
        if s is None:
            rows.append({"case_id": cid, "category": c["category"], "status": "no_snapshot"})
            continue
        log = logs.get(c["session_id"], {})
        utts = [u for u in log.get("utterances", []) if u["turn"] is not None and u["turn"] <= s["common"]["dialogue_history"][-1]["turn"]]
        iv = c["truth_interval"]
        # 抽出の突き合わせ（範囲の言明）。v6: 範囲の値（意味を問わず）、開発用分類器: 範囲の言明
        v6_ranges, dev_ranges, v6_kinds, drops = set(), set(), Counter(), Counter()
        for u in utts:
            for x in u.get("stated_full") or []:
                v = x["value"]
                v6_kinds[x["kind"]] += 1
                if v["type"] == "range":
                    v6_ranges.add((round(v["a_m"], 2), round(v["b_m"], 2)))
            for d in u.get("stated_drops_full") or []:
                for r in d.get("reasons") or []:
                    drops[r] += 1
            for sent in SR.sentences(u["utterance"]):
                for st in SR.classify_sentence(sent):
                    if st["a"] != "":
                        dev_ranges.add((round(float(st["a"]), 2), round(float(st["b"]), 2)))
        before = [u for u in utts if u["request_id"] != s["request_id"]]
        said_truth_range = bool(iv) and any(
            (round(float(st["a"]), 2), round(float(st["b"]), 2)) == (float(iv[0]), float(iv[1]))
            for u in before for sent in SR.sentences(u["utterance"]) for st in SR.classify_sentence(sent) if st["a"] != "")
        st_ = s["state"]
        held = [x for x in st_.get("uncertain") or [] if x.get("kind") == "stated_scope_unknown"]
        held_truth = any(x.get("range_m") and iv and tuple(x["range_m"]) == (float(iv[0]), float(iv[1])) for x in held)
        notap_truth = [x["reason"] for x in st_.get("not_applicable") or [] if x.get("range_m") and iv and tuple(x["range_m"]) == (float(iv[0]), float(iv[1]))]
        div = Counter(d["kind"] for d in log.get("divergences", []))
        row = {"case_id": cid, "category": c["category"], "persona": c["persona"], "task": c["task"], "group": c["group"],
               "truth_interval": json.dumps(iv), "truth_scope_b2": tr[c["persona"]]["b2_scope"], "source_condition": c["condition"],
               "utterances_until_opp": len(utts), "said_truth_range_before_proxy": int(said_truth_range),
               "v6_kinds": json.dumps(dict(v6_kinds), ensure_ascii=False), "v6_ranges": json.dumps(sorted(v6_ranges)),
               "dev_ranges": json.dumps(sorted(dev_ranges)), "dev_only_ranges": json.dumps(sorted(dev_ranges - v6_ranges)),
               "v6_only_ranges": json.dumps(sorted(v6_ranges - dev_ranges)), "drops": json.dumps(dict(drops)),
               "extraction_call_failures": len(log.get("failures") or []),
               "state_class": s["state_class"], "b_internal_misapplied": s["b_internal_misapplied"],
               "stated_applicable": json.dumps([x.get("range_m") or x.get("value") for x in st_.get("stated_by_user") or []], ensure_ascii=False),
               "held_scope_unknown": json.dumps([x.get("range_m") or x.get("value") for x in held], ensure_ascii=False),
               "truth_range_held_scope_unknown": int(held_truth), "truth_range_not_applicable_reasons": "|".join(notap_truth),
               "estimate_status": (st_.get("estimated_boundaries") or {}).get("status"),
               "estimate_constraints": (st_.get("estimated_boundaries") or {}).get("constraints", ""),
               "q_recorded_unmapped": div.get("recorded_question_unmapped", 0), "q_recorded_without_replay": div.get("recorded_question_without_replay_question", 0),
               "q_replay_not_in_record": div.get("replay_question_not_in_record", 0), "edit_action_differs": div.get("edit_action_differs", 0)}
        for cond, tag in ((A, "A"), (B, "B"), (D, "D")):
            rs = [sel.get(f"{cid}|{cond}|r{r}") for r in range(2)]
            ok = [r for r in rs if r and r["status"] == "ok"]
            row[f"{tag}_ok"] = len(ok)
            row[f"{tag}_success"] = sum(1 for r in ok if r["success"] == 1) if iv else ""
            row[f"{tag}_misuse_proxy"] = sum(int(r["misuse_proxy"]) for r in ok)
            row[f"{tag}_distances"] = json.dumps([r["distance_m"] for r in ok])
            row[f"{tag}_op_target"] = "|".join(sorted({str(r.get("op_target_status")) for r in ok}))
            row[f"{tag}_failures"] = "|".join(r["status"] for r in rs if r and r["status"] != "ok")
        row["B_nonapp_range_hit"] = sum(int((sel.get(f"{cid}|{B}|r{r}") or {}).get("nonapp_range_hit") or 0) for r in range(2))
        row["B_nonapp_number_in_reason"] = sum(int((sel.get(f"{cid}|{B}|r{r}") or {}).get("nonapp_number_in_reason") or 0) for r in range(2))
        if iv:
            pairs = [(sel.get(f"{cid}|{A}|r{r}"), sel.get(f"{cid}|{B}|r{r}")) for r in range(2)]
            pairs = [(a, b) for a, b in pairs if a and b and a["status"] == b["status"] == "ok"]
            row["pairs"] = len(pairs)
            row["B_better"] = sum(1 for a, b in pairs if b["success"] == 1 and a["success"] == 0)
            row["B_worse"] = sum(1 for a, b in pairs if a["success"] == 1 and b["success"] == 0)
            row["same"] = sum(1 for a, b in pairs if a["success"] == b["success"])
        rows.append(row)
    # 原因の区分（事例ごと、B について）。自動の規則で、人の確認前
    for r in rows:
        if r.get("status") == "no_snapshot":
            continue
        sc = r["state_class"]
        if r["group"] == "undefined_interval":
            cause = "undefined_interval（誤転用の代理だけ）"
        elif sc == "correct_band_applied":
            cause = "正しい帯を適用 → " + ("選択も成功" if r["B_success"] == 2 else "選択で一部失敗" if r["B_success"] == 1 else "選択で失敗")
        elif sc.startswith("wrong_info"):
            cause = "誤った情報の適用"
        elif r["truth_range_held_scope_unknown"]:
            cause = "真の範囲を述べたが範囲不明で保留（範囲の判定）"
        elif r["truth_range_not_applicable_reasons"]:
            cause = "真の範囲を述べたが適用しないと判定（" + r["truth_range_not_applicable_reasons"] + "）"
        elif r["said_truth_range_before_proxy"] and r["dev_only_ranges"] != "[]":
            cause = "真の範囲の言明を v6 が範囲として取れていない（抽出の取りこぼしの候補）"
        elif sc.startswith("evaluation_estimate_only"):
            cause = "評価語の推定だけ（" + sc.split(":")[1] + "）"
        elif r["said_truth_range_before_proxy"]:
            cause = "真の範囲は述べたが状態に無い（その他）"
        else:
            cause = "使える情報が観測されていない（正常な根拠不足の候補）"
        r["cause_B"] = cause
    cat = defaultdict(Counter)
    for r in rows:
        if r.get("status") == "no_snapshot":
            continue
        k = r["category"]
        for f in ("A_ok", "B_ok", "D_ok", "A_misuse_proxy", "B_misuse_proxy", "D_misuse_proxy", "B_better", "B_worse", "same", "pairs"):
            cat[k][f] += int(r.get(f) or 0)
        for f in ("A_success", "B_success", "D_success"):
            if r.get(f) != "":
                cat[k][f] += int(r[f])
                cat[k][f.replace("success", "defined")] += r[f.replace("success", "ok")]
    causes = Counter(r.get("cause_B") for r in rows if r.get("cause_B"))
    sel_rows = [x for x in sel.values()]
    costs = Counter()
    for x in sel_rows:
        costs[x["condition"]] += float(x.get("cost_usd") or 0)
    calls = _jsonl(out / "api_calls.jsonl")
    per_purpose = defaultdict(lambda: {"calls": 0, "usd": 0.0, "latency_ms": 0.0, "errors": 0, "completion_tokens": 0})
    for c_ in calls:
        l = c_["ledger"]
        k = l.get("purpose")
        per_purpose[k]["calls"] += 1
        per_purpose[k]["usd"] += (l.get("cost_usd") or 0) + (l.get("cost_reserved_usd") or 0)
        per_purpose[k]["latency_ms"] += l.get("latency_ms") or 0
        per_purpose[k]["errors"] += int(l.get("status") != "ok")
        per_purpose[k]["completion_tokens"] += l.get("completion_tokens") or 0
    for k, v in per_purpose.items():
        v["usd"] = round(v["usd"], 6)
        v["latency_ms_mean"] = round(v.pop("latency_ms") / max(v["calls"], 1), 1)
    summary = {"version": VERSION, "cases": len(rows), "causes_B": dict(causes), "by_category": {k: dict(v) for k, v in sorted(cat.items())},
               "api_by_purpose": dict(per_purpose), "api_total_usd": round(sum(v["usd"] for v in per_purpose.values()), 6),
               "api_total_calls": sum(v["calls"] for v in per_purpose.values()),
               "note": "開発診断。自動の区分・代理は人の確認前。同じ対話由来の機会・反復は独立標本ではない。有効性の確証・対話の負担の改善ではない"}
    (out / "analysis.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(out / "analysis_cases.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    return summary, rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--cases", required=True)
    a = ap.parse_args(argv)
    s, _ = analyze(a.out_dir, a.cases)
    print(json.dumps(s, ensure_ascii=False)[:3000])


if __name__ == "__main__":
    main()
