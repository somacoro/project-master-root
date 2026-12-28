"""実対話で使う経路（pipeline29・live29）と、保存した測定の表からの再生比較（replay）が、同じ入力で同じ値を出すかの照合。無送信。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_livecheck.py <反復> <k> [並列数] [段階]
入力は、公開発話に基づいて直した応答（MC）と、再生比較が復元した過去の改善機会。候補ごとの満足度・効用・F+M・順位と、選んだ候補・再要求の判定を比べる。
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import numpy as np  # noqa: E402
import spatial_step2_pw_v29_lib as M  # noqa: E402
import spatial_step2_pw_v29_replay as RP  # noqa: E402
from plaza_backend.consensus_w29 import downstream29 as DS  # noqa: E402

sys.argv = _A


def main(r, k, n_proc=4, stage="D3"):
    t0, st, box = time.time(), RP.MS.state_of(r), {}
    outs, _ = RP.fix_outputs(RP.MS.outs_of(st, k), r)
    m = RP.model_at(r, st, k, "MC")
    res = RP.score(m, stage)
    t = m["src"].t
    rec = DS.run_downstream29(RP.SM.EN.env21("CS2"), RP.SM.EN.KB.INT12, st, outs, upto=k - 1, select=True, rules26=RP.SM.RULES26, rules28=RP.SM.RULES28, selection_rule="2", stage29=stage, lam29=.25, n_proc29=n_proc, sink29=box.update, carry20={"opps29": m["opps"]})
    v = next(x for x in _find(rec, "v29") if x.get("next_id") == f"P{k:03d}")
    at = {c: i for i, c in enumerate(t.ids)}
    ix = np.array([at[c] for c in box["cand_id"]])
    out = {"tag": f"r{r}_P{k:03d}", "stage": stage, "n": len(ix), "same_candidates": sorted(box["cand_id"]) == sorted(t.ids), "chosen": {"live": v["chosen"], "replay": None if res["chosen"] is None else t.ids[res["chosen"]]},
           "max_abs_diff": {"F_plus_M": float(np.max(np.abs(box["total"] - res["total"][ix]))), **{f"U_{p}": float(np.max(np.abs(box["U"][p] - res["per"][p]["U"][ix]))) for p in RP.PERSONS}}, "n_rank_different": int((box["rank"] != res["rank"][ix]).sum()),
           "items_same": {p: sorted(x.split("|", 1)[1] for x in box["s"] if x.startswith(p + "|")) == sorted(str(q) for q in res["per"][p]["s"]) for p in RP.PERSONS}, "r_same": {p: v["persons"][p]["r"] == RP.LV.person_view(p, m["built"][p], m["ops"][p], m["rr"][p], res, res["first_by_key"], m["src"], m["comps"][p])["r"] for p in RP.PERSONS},
           "named_conditions_live": v.get("named_conditions"), "n_columns": v["n_columns"], "measure_mode": v["measure_mode"], "sec": round(time.time() - t0, 1)}
    out["same"] = out["same_candidates"] and out["chosen"]["live"] == out["chosen"]["replay"] and max(out["max_abs_diff"].values()) < 1e-9 and out["n_rank_different"] == 0 and all(out["r_same"].values())
    print(json.dumps(out, ensure_ascii=False, default=str))
    M.save(f"v2/livecheck_r{r}_P{k:03d}_{stage}.json", out)


def _find(o, key):
    if isinstance(o, dict):
        for a, b in o.items():
            if a == key and isinstance(b, dict):
                yield b
            else:
                yield from _find(b, key)
    elif isinstance(o, list):
        for b in o:
            yield from _find(b, key)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(int(a[0]), int(a[1]), int(a[2]) if len(a) > 2 else 4, a[3] if len(a) > 3 else "D3")
