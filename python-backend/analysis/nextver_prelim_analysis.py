"""独立予備評価の仮説別の集計（無料、凍結した nextver_prelim.py の出力を読むだけ）。版: nextver-prelim-analysis-v1
仮説の定義は prelim_eval_plan_2026-12-03.md §4（結果を見る前に固定）と同じ。
- H-p1（U3 の適切転用、正の仮説）・H-p2（U1・U2 の適切転用、悪化しない）・H-p3（誤転用抑制・区間未定義、行動の代理）
- 予定の分母（未到達は 0）と、到達した機会だけ（補助）を両方示す。対の比較は到達した機会だけ。
"""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

A, B = "llm_A_history", "llm_B_state"
REPEATS = 2


def _jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def analyze(ab_dir, opportunities):
    opps = {o["opp_id"]: o for o in _jsonl(opportunities)}
    sel = {}
    for r in _jsonl(Path(ab_dir) / "selections.jsonl"):
        sel[r["cell"]] = r
    ok = lambda oid, c, r: (lambda x: x if x and x["status"] == "ok" else None)(sel.get(f"{oid}|{c}|r{r}"))

    def block(filt):
        os_ = [o for o in opps.values() if filt(o)]
        res = {"opportunities": len(os_), "reached": sum(o["reached"] for o in os_)}
        for c in (A, B):
            planned = [(o, r) for o in os_ for r in range(REPEATS)]
            s = sum(1 for o, r in planned if (x := ok(o["opp_id"], c, r)) and x["success"] == 1)
            res[c] = {"success_over_planned": s, "planned": len(planned),
                      "success_over_reached": sum(1 for o, r in planned if o["reached"] and (x := ok(o["opp_id"], c, r)) and x["success"] == 1),
                      "reached_selections": sum(1 for o, r in planned if o["reached"])}
        pc = Counter()
        for o in os_:
            if not o["reached"]:
                continue
            for r in range(REPEATS):
                xa, xb = ok(o["opp_id"], A, r), ok(o["opp_id"], B, r)
                if xa and xb and xa["success"] != "":
                    pc["B_better" if xb["success"] > xa["success"] else "B_worse" if xb["success"] < xa["success"] else "same"] += 1
        res["pairs"] = dict(pc)
        return res
    out = {"H_p1_U3_appropriate_transfer": block(lambda o: o["utterance_type"] == "U3" and o["group"] == "appropriate_transfer"),
           "H_p2_U1_U2_appropriate_transfer": block(lambda o: o["utterance_type"] in ("U1", "U2") and o["group"] == "appropriate_transfer"),
           "U4_P7": block(lambda o: o["utterance_type"] == "U4"),
           "object_specific_lasting_P4_task2": block(lambda o: o["group"] == "object_specific_lasting"),
           "all_defined": block(lambda o: o["interval_defined"])}
    mis = {}
    for c in (A, B):
        rows = [ok(o["opp_id"], c, r) for o in opps.values() if o["group"] in ("misuse_suppression", "undefined_interval") for r in range(REPEATS)]
        rows = [x for x in rows if x]
        mis[c] = {"misuse_proxy": sum(x["misuse_proxy"] for x in rows), "selections": len(rows),
                  "by_persona_task": dict(Counter(f"{x['persona']}/{x['task']}" for x in rows if x["misuse_proxy"]))}
    out["H_p3_misuse_behaviour_proxy"] = mis
    br = [ok(o["opp_id"], B, 0) for o in opps.values() if o["reached"]]
    br = [x for x in br if x]
    out["B_internal_audit"] = {"opportunities": len(br), "misapplied_nontransferable": sum(x["b_misapplied_nontransferable"] for x in br),
                               "missed_info_proxy": sum(x["b_missed_info_proxy"] for x in br),
                               "state_kind_by_type": {t: dict(Counter(x["b_state_kind"] for x in br if x["utterance_type"] == t))
                                                      for t in sorted({x["utterance_type"] for x in br})}}
    p8 = {c: {"non_minimal_move": sum(x["non_minimal_move"] for x in [ok(o["opp_id"], c, r) for o in opps.values() if o["persona"] == "P8"
                                                                     for r in range(REPEATS)] if x),
              "selections": sum(1 for o in opps.values() if o["persona"] == "P8" for r in range(REPEATS) if ok(o["opp_id"], c, r))} for c in (A, B)}
    out["no_preference_P8_fabrication_proxy"] = p8
    cases = []
    for oid, o in opps.items():
        row = {"opp_id": oid, "type": o["utterance_type"], "group": o["group"], "truth": o["truth_interval"], "outcome": o["outcome"]}
        for c, k in ((A, "A"), (B, "B")):
            xs = [ok(oid, c, r) for r in range(REPEATS)]
            row[k] = [None if not x else (x["success"], x["distance_m"]) for x in xs]
        x0 = ok(oid, B, 0)
        if x0:
            row.update(b_state=x0["b_state_kind"], b_applied=x0["b_applied_bands"], b_missed=x0["b_missed_info_proxy"], b_held=x0["b_held"])
        cases.append(row)
    out["cases"] = cases
    out["note"] = "合成データの独立予備評価（固定履歴）。同じ利用者役・配置・反復は独立標本ではない。自動の代理は人の確認前"
    (Path(ab_dir) / "analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ab-dir", required=True)
    ap.add_argument("--opportunities", required=True)
    a = ap.parse_args(argv)
    o = analyze(a.ab_dir, a.opportunities)
    print(json.dumps({k: v for k, v in o.items() if k != "cases"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
