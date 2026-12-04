"""改修前（before）と改修後（after）の従来表示の比較（表示専用の改修で、従来表示が基準から変わらないことの確認）。

入力: Unity の一時プロジェクトで PlazaVisualBaselineCapture が書いた
  <tag>_classic_state_{topdown,oblique}.txt（カメラ・ライト・描画設定・有効な Renderer・Collider・ルート・Collect の JSON）
  <tag>_classic_{topdown,oblique}[_selected].png（同じ配置・同じ視点のカメラ画像、UI なし）
出力: JSON（状態の差分・予期した追加・画素の差）。
使い方: python compare_classic.py <dir> <out.json>   （PIL が必要）
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops

EXPECTED_ADDED = ("root PlazaPrimitiveVisuals ", "child ")      # 表示専用の追加（管理用の GameObject と、各ルート直下の PrimitiveVisual）


def lines(p):
    return [l for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def main(d, out):
    d = Path(d)
    res = {"state": {}, "images": {}}
    for view in ("topdown", "oblique"):
        b, a = lines(d / f"before_classic_state_{view}.txt"), lines(d / f"after_classic_state_{view}.txt")
        only_b = [l for l in b if l not in a]
        only_a = [l for l in a if l not in b]
        expected = [l for l in only_a if l.startswith("root PlazaPrimitiveVisuals ") or (l.startswith("child ") and l.endswith("/PrimitiveVisual"))]
        unexpected = [l for l in only_a if l not in expected]
        res["state"][view] = {"lines_before": len(b), "lines_after": len(a), "removed": only_b, "added_expected": expected,
                              "added_unexpected": unexpected, "identical_except_expected": not only_b and not unexpected}
    for name in ("classic_topdown", "classic_oblique", "classic_topdown_selected", "classic_oblique_selected"):
        pb, pa = d / f"before_{name}.png", d / f"after_{name}.png"
        if not (pb.exists() and pa.exists()):
            res["images"][name] = {"missing": [str(p.name) for p in (pb, pa) if not p.exists()]}
            continue
        ib, ia = Image.open(pb).convert("RGB"), Image.open(pa).convert("RGB")
        diff = ImageChops.difference(ib, ia)
        bbox = diff.getbbox()
        px = sum(1 for v in diff.getdata() if v != (0, 0, 0))
        res["images"][name] = {"size": ib.size, "identical": bbox is None, "diff_pixels": px, "diff_bbox": bbox,
                               "max_channel_diff": max(diff.getextrema()[c][1] for c in range(3))}
    res["all_identical"] = all(v["identical_except_expected"] for v in res["state"].values()) and \
        all(v.get("identical") for v in res["images"].values())
    Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"all_identical": res["all_identical"],
                      "state": {k: (v["identical_except_expected"], len(v["added_expected"]), v["removed"][:3], v["added_unexpected"][:3]) for k, v in res["state"].items()},
                      "images": {k: (v.get("identical"), v.get("diff_pixels")) for k, v in res["images"].items()}}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
