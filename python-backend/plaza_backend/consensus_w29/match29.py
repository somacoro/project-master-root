"""採点に使った値の保存（pw-match-v29）。対話・方式・提案ごとに、候補ごとの生の量・満足度・効用・F+M・順位・操作を残す。候補の選択には影響しない。同じ試行の再計算では同じ内容だけを許す。"""
import json
import lzma
from pathlib import Path

import numpy as np

MATCH29_VERSION = "pw-match-v29"


def paths29(run_dir, d, m, nid):
    p = Path(run_dir) / "tables29" / d / m
    return p / f"{nid}.npz", p / f"{nid}.json.xz"


def make_sink29(run_dir, d, m):
    def sink(x):
        a, b = paths29(run_dir, d, m, x["next_id"])
        arr = {"total": x["total"], "F": x["F"], "rank": x["rank"], "geom": x["geom"], "n_edits": x["n_edits"], "tie_rank": x["tie_rank"]}
        arr.update({f"col:{k}": v for k, v in x["columns"].items()})
        arr.update({f"U:{p}": v for p, v in x["U"].items()})
        arr.update({f"s:{k}": v for k, v in x["s"].items()})
        meta = {"version": MATCH29_VERSION, "dialogue": d, "method": m, "next_id": x["next_id"], "base_id": x["base_id"], "cand_id": x["cand_id"], "ops": x["ops"]}
        if a.exists() or b.exists():
            old, om = load29(run_dir, d, m, x["next_id"])
            if om != json.loads(json.dumps(meta)) or sorted(old) != sorted(arr) or any(not np.array_equal(old[k], arr[k], equal_nan=True) for k in arr):
                raise RuntimeError("採点の保存先に、違う内容がある")
            return
        a.parent.mkdir(parents=True, exist_ok=True)
        with lzma.open(b.with_suffix(".tmp"), "wt", encoding="utf-8", preset=1) as f:
            json.dump(meta, f, ensure_ascii=False)
        t = a.with_name(a.stem + ".tmp.npz")
        np.savez_compressed(t, **arr)
        b.with_suffix(".tmp").replace(b)
        t.replace(a)
    return sink


def load29(run_dir, d, m, nid):
    a, b = paths29(run_dir, d, m, nid)
    with np.load(a) as z:
        arr = {k: z[k] for k in z.files}
    with lzma.open(b, "rt", encoding="utf-8") as f:
        return arr, json.load(f)
