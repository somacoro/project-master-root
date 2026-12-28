"""D0〜D3 の保存結果（v3/replay_*.json）を短く表示する（読むだけ）。

  python analysis/spatial_step2_pw_v29_show.py [replay_のタグ …]
"""
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "doc/research/spatial_consensus/step2_v2/pref_weights/v29/runs/pw-v29-20261224a/v3"


def show(tag):
    d = json.loads((OUT / f"replay_{tag}.json").read_text(encoding="utf-8"))
    print("=====", tag, "n", d["n_candidates"], "D0", d["D0"]["chosen"], d["D0"]["check"], d["sec"], "s")
    for f in d["D0"]["focus"]:
        print("  D0 focus", {k: v for k, v in f.items() if k not in ("best_ops",)})
    for s, S in d["systems"].items():
        print("---", s, "status", S["status"], "chosen", S["chosen"], "rank_of_D0", S["rank_of_D0"], "D0rank", S["rank_in_D0_of"])
        for p, v in S["persons"].items():
            print("  ", p, "K", v["K"], "(v28", v["K_wishes_v28"], ") r", v["r"], "w", {k: round(x, 3) for k, x in v["w"].items()}, "conflict", v["original_conflict"], "dropped", v["dropped"], "comp", len(v["comparisons"]))
            for x in v["items"]:
                print("      ", x["parent"], x["scope_key"], x["type"], "q", x["q"], "a", x["a"], "base", x["base_value"], "D3", x["value"], "s", x["s"], x["formula"], x["flag"] or "")
            print("       rereq", [(e["parent"], e["scope_key"], e["proposal_id"], e["unresolved"]) for e in v["rerequest"]["evidence"]], "rejected", [(e["parent"], e["scope_key"], e["proposal_id"], e["reason"]) for e in v["rerequest"]["rejected"]], "lapsed", [(e["parent"], e["scope_key"], e["lapsed"]) for e in v["rerequest"]["lapsed"]])
            print("       held", v["held"], "ops", [(o.get("item"), o.get("scope_key"), o.get("use")) for o in v["ops"]])
        print("   hards", S["hards"], "held", S["held_in_scoring"]["D2"])
        for q, L in S["layouts"].items():
            print("   ", q, L["cand_id"], "ed", L["n_edits"], [str(o)[:110] for o in L["ops"]], {k: (v["F_plus_M"], v["rank"], v["U"]) for k, v in L["by_scale"].items()})
        for f in S["focus"]:
            print("   focus", f["person"], f["measure"], "n_better", f["n_better"], "chosen", f["chosen_value"], {k: (b["rank"], b["value"], b["why_not_first"], round(b["total"], 4), round(b["total_of_first"], 4)) for k, b in f["best"].items()})
        print("   same D2/D3 formula", S["formula_same_D2_D3"], "same items D1/D2", S["same_items_D1_D2"], "ties", S["n_ties_first"])


if __name__ == "__main__":
    for t in sys.argv[1:] or [p.name[7:-5] for p in sorted(OUT.glob("replay_r?_P00?.json"))]:
        show(t)
