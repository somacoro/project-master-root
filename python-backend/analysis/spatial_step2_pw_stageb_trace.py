"""段階B 主比較 RG の重要度の読み取り確認と b4_partial_initial__r1 の追跡（追補、2026-12-14）。保存結果を読むだけで、段階Bの原ログは変更しない。

確認: 終了8記録の希望の延べ件数・解釈器 I の出力の set_importance の件数・16案の生成入力の importance。
追跡: A-r1-1・B-r1-2 → P001→P002（原文・解釈・人物別記録の前後・生成器への入力・位置と向きの変化）。
反実仮想（探索的・無料・局所再計算）: 保存した P002 の生成入力の importance・希望だけを変えて同じ数値生成器で作り直す。
"""
import copy
import glob
import json
import os
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ.setdefault("PLAZA_API_DISABLED", "1")

from plaza_backend.consensus_b import pilot_b as PB  # noqa: E402

ROOT = HERE.parent.parent
G = ROOT / "doc/research/spatial_consensus/step2_v2/stage_b/main_real/s2B-main-20261208a/groups"
OUT = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/stageb_trace"


def main():
    counts = {"wishes_per_group": {}, "importance_nonempty_end": 0, "I_outputs": 0, "I_ops": Counter(), "G_inputs": 0, "G_importance_nonempty": 0}
    for f in sorted(glob.glob(str(G / "*/RG/support/support_record.json"))):
        g = Path(f).parts[-4]
        st = json.load(open(f))["store"]
        counts["wishes_per_group"][g] = len(st["wishes"])
        counts["importance_nonempty_end"] += bool(st["importance"])
    for f in sorted(glob.glob(str(G / "*/RG/support/role_io_I.jsonl"))):
        for line in open(f):
            r = json.loads(line)
            counts["I_outputs"] += 1
            for op in ((r.get("output") or {}).get("ops") or []):
                counts["I_ops"][op["op"]] += 1
    for f in sorted(glob.glob(str(G / "*/RG/support/role_io_G.jsonl"))):
        for line in open(f):
            r = json.loads(line)
            counts["G_inputs"] += 1
            counts["G_importance_nonempty"] += bool(r["input"]["state_view"]["importance"])
    counts["wishes_total"] = sum(counts["wishes_per_group"].values())
    counts["I_ops"] = dict(counts["I_ops"])
    counts["set_importance"] = counts["I_ops"].get("set_importance", 0)

    gdir = G / "b4_partial_initial__r1/RG/support"
    rec = json.load(open(gdir / "support_record.json"))
    gin = [json.loads(l) for l in open(gdir / "role_io_G.jsonl")]
    iio = [json.loads(l) for l in open(gdir / "role_io_I.jsonl")]
    want = ("A-r1-1", "B-r1-2")
    i_rows = [{"event_id": r["input"]["event"]["event_id"], "text": r["input"]["event"]["text"], "ops": (r.get("output") or {}).get("ops")}
              for r in iio if r["input"]["event"]["event_id"] in want]
    log = [e for e in rec["store"]["log"] if e["op"].get("event_id") in want or e["op"].get("utterance_id") in want]
    sv1, sv2 = gin[0]["input"]["state_view"], gin[1]["input"]["state_view"]
    props = {p["proposal_id"]: p for p in rec["proposals"]}

    def lay(pid):
        return {o["id"]: {"x": o["x"], "z": o["z"], "yaw_deg": o["yaw_deg"]} for o in props[pid]["layout"]}
    trace = {"utterances": i_rows, "store_log_entries": log,
             "store_before_P002": {"wishes": [w["wish_id"] for w in sv1["wishes"]], "accept_conds": [a["cond_id"] for a in sv1["accept_conds"]],
                                   "importance": sv1["importance"]},
             "store_at_P002_input": {"wishes": [w["wish_id"] for w in sv2["wishes"]], "accept_conds": [a["cond_id"] for a in sv2["accept_conds"]],
                                     "importance": sv2["importance"],
                                     "bench1_records": [{"id": w["wish_id"], "origin": w["origin"]["utterance_id"],
                                                         "bands": [c["bands"] for c in w["components"] if c["rel"]["subject"]["id"] == "bench#1"]}
                                                        for w in sv2["wishes"] if any(c["rel"]["subject"]["id"] == "bench#1" for c in w["components"])]},
             "P001": lay("P001"), "P002": lay("P002"), "moved_P001_to_P002": props["P002"]["moved_from_base"],
             "per_person": {pid: {p: {"D": props[pid]["per_person"][p]["dissatisfaction_D"], "met": props[pid]["per_person"][p]["met_wishes"],
                                      "unmet": [u["id"] for u in props[pid]["per_person"][p]["unmet_wishes"]]} for p in ("A", "B")}
                            for pid in ("P001", "P002")},
             "terms_P002": props["P002"]["search_state"]["terms"]}
    # 反実仮想（探索的）
    gi = gin[1]["input"]
    cf = {}

    def run(label, f):
        g = copy.deepcopy(gi)
        f(g)
        out = PB.numeric_generate_pilot(g)
        b1 = next(o for o in out["layout"] if o["id"] == "bench#1")
        pp = out["per_person"]
        cf[label] = {"bench1_yaw_deg": round(b1["yaw_deg"], 3), "A_met": pp["A"]["met_wishes"], "B_met": pp["B"]["met_wishes"],
                     "B_accept": [(a["id"], a["satisfied"]) for a in pp["B"]["accept_conds"]], "terms": out["search_state"]["terms"]}
    run("saved_input（保存した入力そのまま）", lambda g: None)
    run("B:w004 を low（ω=0.5）", lambda g: g["state_view"]["importance"].update({"B:w004": "low"}))
    run("B:w003・B:w004 を low", lambda g: g["state_view"]["importance"].update({"B:w004": "low", "B:w003": "low"}))
    run("A:w001 を high（ω=2）", lambda g: g["state_view"]["importance"].update({"A:w001": "high"}))
    run("B:w004 を除く", lambda g: g["state_view"].update(wishes=[w for w in g["state_view"]["wishes"] if w["wish_id"] != "B:w004"]))
    run("B:w003・B:w004 を除く", lambda g: g["state_view"].update(wishes=[w for w in g["state_view"]["wishes"] if w["wish_id"] not in ("B:w003", "B:w004")]))
    out = {"status": "addendum 2026-12-14 (reads saved stage-B records; counterfactuals are exploratory local recomputation, no API)",
           "counts": counts, "trace_b4_partial_initial__r1_RG": trace, "counterfactual_P002": cf,
           "regen_matches_saved": cf["saved_input（保存した入力そのまま）"]["bench1_yaw_deg"] == round(lay("P002")["bench#1"]["yaw_deg"], 3)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "stageb_importance_trace.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=list), encoding="utf-8")
    print(json.dumps({k: counts[k] for k in ("wishes_total", "importance_nonempty_end", "I_outputs", "set_importance", "G_inputs", "G_importance_nonempty")},
                     ensure_ascii=False), out["regen_matches_saved"])
    for k, v in cf.items():
        print(k, v["bench1_yaw_deg"], v["B_accept"])


if __name__ == "__main__":
    main()
