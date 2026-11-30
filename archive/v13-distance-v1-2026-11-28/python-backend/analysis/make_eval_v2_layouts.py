"""未見の評価用配置 E1〜E6 を固定 seed で作る（どの条件・方式も実行しない。幾何制約だけで採否を決める）。
出力: doc/research/eval_v2/layouts_eval_v2.json（既にあれば中止）。
"""
import copy
import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from b_comparison import EXAMPLE                                   # noqa: E402
from plaza_backend.config import load_catalog, load_config         # noqa: E402
from plaza_backend.geometry import validate_scene                  # noqa: E402
from plaza_backend.scene import normalize_scene                    # noqa: E402

SEED = 20261125
out = Path(__file__).resolve().parents[2] / "doc" / "research" / "eval_v2" / "layouts_eval_v2.json"
if out.exists():
    sys.exit("既にある（固定済み）")
base = json.loads(EXAMPLE.read_text(encoding="utf-8"))
cat = load_catalog(load_config())
rng = random.Random(SEED)
grid = lambda a, b: round(rng.uniform(a, b) * 2) / 2
tree = next(o for o in base["objects"] if o["object_id"] == "tree-001")
lays = []
tries = 0
while len(lays) < 6:
    tries += 1
    sc = copy.deepcopy(base)
    n_tree = 1 if len(lays) % 2 == 0 else 2        # 木1本と2本を交互
    if n_tree == 2:
        t = copy.deepcopy(tree)
        t["object_id"] = "tree-002"
        sc["objects"].append(t)
    for o in sc["objects"]:
        if o["object_id"] == "bench-001":           # 課題文「中央のベンチ」に合わせ、中央評価領域の内側
            o["position_m"]["x"], o["position_m"]["z"] = grid(7, 13), grid(3.5, 6.5)
        else:
            o["position_m"]["x"], o["position_m"]["z"] = grid(2, 18), grid(1.5, 8.5)
    if validate_scene(normalize_scene(copy.deepcopy(sc), cat)):
        continue
    lays.append({"layout_id": f"E{len(lays) + 1}", "split": "eval_v2", "scene": sc})
body = json.dumps(lays, ensure_ascii=False, sort_keys=True)
out.write_text(json.dumps({"version": "layouts-eval-v2", "seed": SEED, "tries": tries, "selection": "幾何制約のみ。好みの反映余地・結果では選んでいない",
                           "status": "固定。再比較まで、どの条件・方式でも実行しない", "sha256": hashlib.sha256(body.encode()).hexdigest(),
                           "layouts": lays}, ensure_ascii=False, indent=1), encoding="utf-8")
print(tries, hashlib.sha256(body.encode()).hexdigest()[:16])
for l in lays:
    print(l["layout_id"], [(o["object_id"], o["position_m"]["x"], o["position_m"]["z"]) for o in l["scene"]["objects"]])
