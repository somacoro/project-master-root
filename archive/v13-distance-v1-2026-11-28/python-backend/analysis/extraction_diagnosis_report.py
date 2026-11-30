"""診断A の集計と、その根拠・一時的フラグでの再生（APIを呼ばない）。ラベルは人手確認前の下書き（正解率等は出さない）。
使い方: python3 analysis/extraction_diagnosis_report.py --run diagA-sol-1
"""
import argparse
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dialogue_metrics import EPS_W, ambiguous_quality                                   # noqa: E402
from extraction_scoring import OUTCOMES, scope_result                                    # noqa: E402
from persona_reconstruct import Rebuilder, load_run, parse_evidence                     # noqa: E402
from plaza_backend.config import load_config                                            # noqa: E402
from plaza_backend.planner import site_diagonal                                         # noqa: E402
from state_formation_analysis import delegation, replay, user_relations                 # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "doc" / "research" / "state_formation"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    R = [json.loads(l) for l in open(D / a.run / "responses.jsonl", encoding="utf-8")]
    rows, flat = [], []
    for r in R:
        for x in r["score"]["expected"]:
            e = x["expected"]
            flat.append({"item_id": r["item_id"], "utterance": r["utterance"], "feature": e["feature_id"], "polarity": e["polarity"],
                         "extract_label": e["extract"], "retention_label": e["retention"], "outcome": x["outcome"],
                         "reasons": " ".join(x["reasons"]), "scope": x["scope"], "scope_result": x["scope_result"],
                         "temporary_flag": r.get("temporary_flag"), "label_status": r["label"]["label_status"]})
    with open(D / a.run / "expected_outcomes.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(flat[0]))
        w.writeheader()
        w.writerows(flat)
    req = [x for x in flat if x["extract_label"] == "required"]
    opt = [x for x in flat if x["extract_label"] == "optional"]
    none = [r for r in R if not r["score"]["expected"]]
    extras = [(r["item_id"], e) for r in R for e in r["score"]["extra"]]
    sens = {}
    for as_ in ("undecidable", "general", "task_policy", "this_op"):
        c = Counter()
        for x in req:
            ret = as_ if x["retention_label"] == "undecidable" else x["retention_label"]
            c[scope_result(ret, x["scope"]) if x["outcome"] == "kept" else "未抽出"] += 1
        sens[f"undecidable→{as_}"] = dict(c)
    sens_tp = Counter(scope_result("general" if x["retention_label"] == "task_policy" else x["retention_label"], x["scope"])
                      for x in req if x["outcome"] == "kept")
    flags = [r for r in R if r.get("temporary_flag")]
    # 過去との整合（過去の応答は復元できない。最終根拠の件数・種類との比較だけ）
    old_rows, by = load_run("eval-persona-sol-1")
    rb = Rebuilder()
    cfg = load_config()
    w_star = json.loads((ROOT / "python-backend/personas/personas_eval_v1.json").read_text(encoding="utf-8"))["w_star"]
    per = defaultdict(list)
    for r in R:
        per[r["dialog_id"]].append(r)
    agree, rel_same, rel_n, rel_diff, rep = [], 0, 0, [], []
    for did, rs in per.items():
        d = rb.dialog(did, by[did])
        turn = {t["turn"]: t for t in d["turns"]}
        now = Counter((e["feature_id"], e["polarity"], e["scope"]) for r in rs if r.get("recorded_by_session")
                      for e in r["evidence_after_validation"])
        past = Counter((f, p, s) for f, p, s, _ in parse_evidence(old_rows[did]["evidence"]))
        agree.append({"dialog": did, "now": str(dict(now)), "past": str(dict(past)), "same": now == past})
        for r in rs:
            t = turn[int(r["turn"])]
            if t["status"] == "proposed":
                rel_n += 1
                if r.get("edit") == t["relation"]:
                    rel_same += 1
                else:
                    rel_diff.append({"item": r["item_id"], "utterance": r["utterance"], "past": t["relation"], "now": r.get("edit") or r["status"]})
        # 再生: 根拠の組 × 一時的フラグの組
        amb, rels = delegation(d), user_relations(d)
        ep = {t["turn"]: t.get("episode_id") for t in d["turns"]}
        obs, hyp = [], []
        for r in rs:
            t = int(r["turn"])
            if not ep.get(t):
                continue
            for e in r["evidence_after_validation"]:
                obs.append((t, ep[t], e["feature_id"], e["polarity"], e["scope"]))
            for e in r["label"]["expected"]:
                if e["extract"] == "required":
                    hyp.append((t, ep[t], e["feature_id"], e["polarity"], "general" if e["retention"] == "general" else "uncertain"))
        tl = {ep[int(r["turn"])] for r in rs if r["label"]["temporary"] == "1" and ep.get(int(r["turn"]))}
        tf = {ep[int(r["turn"])] for r in rs if r.get("temporary_flag") and ep.get(int(r["turn"]))}
        for ename, evs in (("診断Aの出力", obs), ("仮定: 期待根拠が全て抽出", hyp)):
            for tname, temps in (("下書きラベルの一時的", tl), ("診断Aの一時的フラグ", tf)):
                for mname, lid in (("retained_v2", "explicit_retained_delta"), ("direct_state", "explicit_direct_state"),
                                   ("net_v2(補助)", "explicit_net_delta")):
                    row = {"dialog_id": did, "evidence": ename, "temporary": tname, "method": mname}
                    wf, tr = replay(d, evs, temps, rels, cfg, lid)
                    row["final_norm"] = round(math.sqrt(sum(v * v for v in wf.values())), 6)
                    row["excluded_temporary_accepts"] = sum(bool(x[1].get("excluded_temporary")) for x in tr)
                    if amb:
                        wa, _ = replay(d, evs, temps, rels, cfg, lid, until=amb["turn"])
                        ws = w_star[d["persona"]]
                        c = [{"candidate_id": k["candidate_id"], "features": k["features"]["values_by_id"], "moved_m": k["moved_m"]} for k in amb["cands"]]
                        pick = lambda w: rb.planner.rank(amb["cands"], w)[0]["candidate_id"]
                        g = lambda cid: ambiguous_quality(ws, c, cid, site_diagonal(d["initial_scene"]))["gap"]
                        row.update(state_at_delegation=int(math.sqrt(sum(v * v for v in wa.values())) >= EPS_W), gap=g(pick(wa)),
                                   gap_no_pref=g(pick({k: 0.0 for k in wa})))
                    rep.append(row)
    summ = []
    for k in dict.fromkeys((r["evidence"], r["temporary"], r["method"]) for r in rep):
        rs = [r for r in rep if (r["evidence"], r["temporary"], r["method"]) == k and "gap" in r]
        summ.append({"evidence": k[0], "temporary": k[1], "method": k[2], "delegations": len(rs),
                     "state_at_delegation": sum(r["state_at_delegation"] for r in rs), "mean_gap": round(sum(r["gap"] for r in rs) / len(rs), 4),
                     "mean_gap_no_pref": round(sum(r["gap_no_pref"] for r in rs) / len(rs), 4),
                     "worse": sum(r["gap"] > r["gap_no_pref"] + 1e-9 for r in rs),
                     "excluded_accepts": sum(r["excluded_temporary_accepts"] for r in rep if (r["evidence"], r["temporary"], r["method"]) == k)})
    with open(D / a.run / "replay.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["dialog_id", "evidence", "temporary", "method", "final_norm", "excluded_temporary_accepts",
                                          "state_at_delegation", "gap", "gap_no_pref"])
        w.writeheader()
        w.writerows(rep)
    out = {"note": "ラベルは人手確認前の下書き。件数は下書きとの対応であり、正解率・適合率・再現率ではない。",
           "utterances": len(R), "required_expected": len(req), "required_outcomes": {k: sum(x["outcome"] == k for x in req) for k in OUTCOMES},
           "required_by_retention": {ret: dict(Counter(x["outcome"] for x in req if x["retention_label"] == ret))
                                     for ret in dict.fromkeys(x["retention_label"] for x in req)},
           "optional_expected": len(opt), "optional_outcomes": dict(Counter(x["outcome"] for x in opt)),
           "utterances_without_expectation": len(none), "extra_evidence": len(extras),
           "raw_evidence_total": sum(len(r.get("raw_evidence_trace") or []) for r in R),
           "dropped_by_validation_total": sum(not t["valid"] for r in R for t in r.get("raw_evidence_trace") or []),
           "scope_of_kept_required": dict(Counter(x["scope_result"] for x in req if x["outcome"] == "kept")),
           "scope_sensitivity": sens, "scope_if_task_policy_is_general": dict(sens_tp),
           "temporary_flag_true": len(flags), "temporary_flag_vs_draft": dict(Counter((f"flag={bool(r.get('temporary_flag'))}", f"draft={r['label']['temporary']}").__str__() for r in R)),
           "not_emitted_with_temporary_flag": sum(x["outcome"] == "not_emitted" and bool(x["temporary_flag"]) for x in req),
           "flag_true_but_draft_0": [{"item": r["item_id"], "utterance": r["utterance"]} for r in flags if r["label"]["temporary"] == "0"],
           "status": dict(Counter(r["status"] for r in R)), "relation_same_as_recorded": f"{rel_same}/{rel_n}", "relation_differences": rel_diff,
           "evidence_set_same_as_past_final": f"{sum(x['same'] for x in agree)}/{len(agree)}", "evidence_agreement": agree, "replay": summ}
    (D / a.run / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in out.items():
        if k not in ("evidence_agreement", "replay"):
            print(k, json.dumps(v, ensure_ascii=False))
    for x in agree:
        if not x["same"]:
            print(x)
    for x in summ:
        print(json.dumps(x, ensure_ascii=False))


main()
