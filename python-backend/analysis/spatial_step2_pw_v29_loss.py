"""争点の希望を上げる最上位の候補が、各段階で第一候補に負けた理由を、人・項目ごとの「重み×満足度」の差に分けて残す（pw-dev-v29）。保存済みの測定だけを使う。無送信。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_loss.py <反復> <k>   → v3/loss_r<反復>_P00<k>.json
差の合計は、それぞれの人の効用の差と一致することを確かめる。規則・係数は変えない。
"""
import json
import os
import sys
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import numpy as np  # noqa: E402
import spatial_step2_pw_v29_replay as R  # noqa: E402

sys.argv = _A


def main(r, k):
    st, t = R.MS.state_of(r), R.table(r, k)
    out = {"tag": f"r{r}_P{k:03d}", "label": R.PRE["label"], "note": "差 = 争点の希望を上げる最上位の候補 − 第一候補。人ごとに、重み×満足度の差を親項目へ分けた", "systems": {}}
    worst = 0.0
    for system in ["RP", "MC"] + (["RP_Yretain"] if (r, k) == (1, 8) else []):
        m = R.model_at(r, st, k, system)
        out["systems"][system] = {}
        for stage in ("D1", "D2", "D3"):
            x = R.score(m, stage)
            i0 = x["order"][0]
            for p0, item, nm in R.FOCUS[r]:
                v = t.M[:, t.names[nm]]
                b = np.where((v > v[t.chosen] + R.CR.EPS) & (t.geom == 0))[0]
                if not len(b):
                    continue
                i = b[np.argmin(x["rank"][b])]
                e = {"candidate": t.ids[i], "ops": t.ops[i], "value": float(v[i]), "rank": int(x["rank"][i]), "first": t.ids[i0], "first_ops": t.ops[i0], "first_value": float(v[i0]), "F_M": [float(x["total"][i]), float(x["total"][i0])], "diff": {}}
                for p in R.PERSONS:
                    w, s = x["per"][p]["weights"]["w"], x["per"][p]["s"]
                    q = {a: [round(float(w[a]), 6), round(float(s[a][i]), 6), round(float(s[a][i0]), 6), round(float(w[a] * (s[a][i] - s[a][i0])), 6)] for a in s}
                    dU = float(x["per"][p]["U"][i] - x["per"][p]["U"][i0])
                    worst = max(worst, abs(sum(z[3] for z in q.values()) - dU))
                    e["diff"][p] = {"dU": round(dU, 6), "items": {a: z for a, z in sorted(q.items(), key=lambda y: y[1][3]) if z[3]}, "columns": ["重み", "満足度（候補）", "満足度（第一候補）", "重み×差"]}
                out["systems"][system][f"{stage}|{p0}|{nm}"] = e
    out["max_abs_residual"] = worst
    assert worst < 1e-5, worst
    R.save(f"loss_r{r}_P{k:03d}.json", out)
    for s, z in out["systems"].items():
        for a, e in z.items():
            print(s, a, e["candidate"], e["value"], "rank", e["rank"], "vs", e["first"], e["F_M"])
            print("    ops", e["ops"], "vs", e["first_ops"])
            for p, q in e["diff"].items():
                print("   ", p, q["dU"], {b: c for b, c in q["items"].items()})


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))
