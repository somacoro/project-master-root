"""採点表（保存済み）から、ある希望を改善する候補の中で最も順位が高いものと、選ばれた案との差を書き出す（送信しない・再計算しない。評価側だけ）。

  python analysis/spatial_step2_pw_v31_whynot.py <run_dir> <対話名>
"""
import json
import lzma
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v31/runs/pw-v31-20261224a/evaluator_only/eval31"
OPS = {"set_region_variant": lambda o: f"{o['id']}→{o['variant']}", "add_object": lambda o: f"+{o['type']}@{o['slot']}"}


def ops_s(ops):
    return "、".join(OPS.get(o["op"], lambda o: json.dumps(o, ensure_ascii=False))(o) for o in ops) or "変更なし"


def main(run_dir, d, m="B"):
    run_dir, out = Path(run_dir), []
    tr = json.loads((EV / run_dir.name / f"trace_{d}.json").read_text(encoding="utf-8"))
    for s in tr["selections"]:
        b = run_dir / "tables29" / d / m / s["proposal_id"]
        z, j = np.load(f"{b}.npz"), json.load(lzma.open(f"{b}.json.xz"))
        i0, base = int(np.argmin(z["rank"])), j["ops"].index([])
        assert j["cand_id"][i0] == s["first"]["B+R"], (s["proposal_id"], j["cand_id"][i0], s["first"])
        scols = [k for k in z.files if k.startswith("s:")]
        for p, items in s["items"].items():
            for it in items:
                k = f"col:{it['item']}|{it['scope_key']}"
                if it["type"] != "increase" or k not in z.files or it["effect"] == "改善":
                    continue
                v = z[k]
                up = np.flatnonzero(v > np.nan_to_num(v[base]) + 1e-9)
                r = {"proposal_id": s["proposal_id"], "person": p, "item": it["item"], "scope_key": it["scope_key"], "n_improving": int(len(up)), "n": int(len(v))}
                if len(up):
                    i = int(up[np.argmin(z["rank"][up])])
                    r.update(rank=int(z["rank"][i]), ops=ops_s(j["ops"][i]), value=float(v[i]), base_value=float(v[base]), geom=[int(z["geom"][i]), int(z["geom"][i0])], total=[round(float(z["total"][i]), 4), round(float(z["total"][i0]), 4)],
                             F=[round(float(z["F"][i]), 4), round(float(z["F"][i0]), 4)], U={q: [round(float(z[f"U:{q}"][i]), 3), round(float(z[f"U:{q}"][i0]), 3)] for q in ("X", "Y")},
                             s_diff={c[2:]: [round(float(z[c][i]), 3), round(float(z[c][i0]), 3)] for c in scols if abs(z[c][i] - z[c][i0]) > 1e-6})
                out.append(r)
    f = EV / run_dir.name / f"whynot_{d}.json"
    f.write_text(json.dumps({"note": "値は [改善する候補の中で最上位のもの, 選ばれた案]。s は親項目の満足度", "rows": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in out:
        print(r["proposal_id"], r["person"], r["item"], r["scope_key"], f"改善 {r['n_improving']}/{r['n']}", *( [f"順位 {r['rank']}", r["ops"], f"値 {r['base_value']:g}→{r['value']:g}", "geom", r["geom"], "計", r["total"], "U", r["U"], "差", r["s_diff"]] if r["n_improving"] else []))


if __name__ == "__main__":
    main(*sys.argv[1:3])
