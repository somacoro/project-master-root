"""研究用ゾーニング図（pw-zoning-v21、開発版・未採用）。本人役の画像 1 に使う、原資料に近い抽象度の図を、公開の配置図と同じ下図（敷地・施設・初期の木・出入口・目印）の上に描く。

  ・ゾーン（楕円・多角形）と動線・関係の矢印だけを描く。ベンチ・机などの物の記号や数は描かない（物の数・正確な位置を決めない）
  ・表示の規則と凡例は全ての班で共通（CATEGORIES21）。図に入れる文字は、仕様のゾーンのラベルと共通の凡例・注記だけ
  ・ゾーンの形・ラベルは仕様のファイル（本人役と評価側の保存先）から受け取る。このモジュールは班の資料の文を持たない
  ・下図の公開の測定値の行（現在の配置の数量）は消す（この図は現在の配置ではない）
"""
import copy
import hashlib
import math
from pathlib import Path

from ..consensus_w import scene_w as SW

ZONING21_VERSION = "pw-zoning-v21"
VIEW21 = {"view_id": "zoning2d", "kind": "俯瞰（真上）・2D・ゾーニング", "figsize_in": [6.4, 6.4], "dpi": 128, "format": "PNG"}
TITLE21 = "計画案のゾーニング図（研究用に描き直した図）"
NOTE21 = "ゾーンの位置と広がりはおおよそ。物の数や正確な位置は決めていない。"
CATEGORIES21 = {
    "open_lawn": {"label": "草地・芝生の広場", "fc": "#a9d18e", "ec": "#2e6b2e", "ls": "--", "lw": 2.0, "alpha": 0.50, "hatch": None},
    "open_plaza": {"label": "にぎわい・イベントの広場", "fc": "#f8cf9c", "ec": "#d9772b", "ls": "--", "lw": 2.0, "alpha": 0.50, "hatch": None},
    "open_plaza_paved": {"label": "にぎわい・イベントの広場（舗装）", "fc": "#f8cf9c", "ec": "#d9772b", "ls": "--", "lw": 2.0, "alpha": 0.50, "hatch": ".."},
    "spread": {"label": "にぎわいの広がり", "fc": "#fbe3c4", "ec": "#d9772b", "ls": ":", "lw": 1.6, "alpha": 0.45, "hatch": None},
    "rest": {"label": "休憩・憩いの場（木のそばのベンチなど）", "fc": "#d6eccb", "ec": "#4f8f3a", "ls": "-", "lw": 1.2, "alpha": 0.55, "hatch": None},
    "gather": {"label": "集いの場（ベンチとテーブルなど）", "fc": "#d6eccb", "ec": "#4f8f3a", "ls": "-", "lw": 1.2, "alpha": 0.55, "hatch": "//"},
    "hard_paving": {"label": "固い舗装（通路・施設まわり）", "fc": "#d8c7a0", "ec": "#9c8a63", "ls": "-", "lw": 1.0, "alpha": 0.55, "hatch": ".."},
    "stage": {"label": "ステージ", "fc": "#8c564b", "ec": "#5d3a32", "ls": "-", "lw": 1.0, "alpha": 0.75, "hatch": None},
    "market": {"label": "出店・展示などに使うゾーン", "fc": "#f4b9a7", "ec": "#d4523a", "ls": "--", "lw": 1.6, "alpha": 0.50, "hatch": None},
    "main_route": {"label": "主な動線（矢印）", "ec": "#f08a24"},
    "link": {"label": "一体的に使う関係（両矢印）", "ec": "#5d3a32"},
}
CATEGORY_LABELS21 = {k: v["label"] for k, v in CATEGORIES21.items()}


def zone_poly21(shape, n=72):
    if shape["type"] == "ellipse":
        return [(shape["cx"] + shape["rx"] * math.cos(2 * math.pi * i / n), shape["cz"] + shape["rz"] * math.sin(2 * math.pi * i / n)) for i in range(n)]
    if shape["type"] == "rect":
        return [(shape["x0"], shape["z0"]), (shape["x1"], shape["z0"]), (shape["x1"], shape["z1"]), (shape["x0"], shape["z1"])]
    if shape["type"] == "polygon":
        return [tuple(p) for p in shape["pts"]]
    raise ValueError(shape["type"])


def render_zoning21(scene, zoning, path, draw_env, plt, env_scene_cls):
    """zoning: {zones: [{id, category, label, shape, label_at?, label_rotation?}], routes: [{category, pts}], links: [{category, pts}]}。戻り値: 画像の記録（ハッシュ・大きさ・描いた ID）。"""
    import matplotlib.patches as mp
    st = scene.initial_state()
    trees = [o for o in st.objects.values() if o["type"] == "tree"]
    state_ns = SW.State(trees, [{k: v for k, v in r.items() if k != "variants"} for r in st.regions.values()])
    scene_ns = env_scene_cls(dict(copy.deepcopy(scene.spec), slots=[]))
    fig, ax = plt.subplots(1, 1, figsize=tuple(VIEW21["figsize_in"]))
    draw_env(ax, scene_ns, state_ns, TITLE21, slots=None)
    for t in list(ax.texts):                                         # 現在の配置の数量の行を消す
        if t.get_text().startswith("芝生(連結)"):
            t.remove()
    used = []
    for z in zoning.get("zones") or []:
        c = CATEGORIES21[z["category"]]
        poly = zone_poly21(z["shape"])
        ax.add_patch(mp.Polygon(poly, closed=True, fc=c["fc"], ec=c["ec"], ls=c["ls"], lw=c["lw"], alpha=c["alpha"], hatch=c["hatch"], zorder=1.5))
        ax.add_patch(mp.Polygon(poly, closed=True, fill=False, ec=c["ec"], ls=c["ls"], lw=c["lw"], zorder=1.6))
        lx, lz = z.get("label_at") or (sum(x for x, _ in poly) / len(poly), sum(v for _, v in poly) / len(poly))
        ax.text(lx, lz, z["label"], fontsize=z.get("fontsize", 6.5), ha="center", va="center", color="#111111", rotation=z.get("label_rotation", 0), zorder=4, linespacing=1.25,
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.72))
        used.append(z["category"])
    for r in zoning.get("routes") or []:
        c = CATEGORIES21[r["category"]]
        (x0, z0), (x1, z1) = r["pts"][0], r["pts"][-1]
        ax.annotate("", xy=(x1, z1), xytext=(x0, z0), arrowprops=dict(arrowstyle="<|-|>" if r.get("both", True) else "-|>", color=c["ec"], lw=2.2, ls="--", mutation_scale=14), zorder=3)
        used.append(r["category"])
    for r in zoning.get("links") or []:
        c = CATEGORIES21[r["category"]]
        (x0, z0), (x1, z1) = r["pts"][0], r["pts"][-1]
        ax.annotate("", xy=(x1, z1), xytext=(x0, z0), arrowprops=dict(arrowstyle="<->", color=c["ec"], lw=1.4, mutation_scale=10), zorder=3)
        used.append(r["category"])
    handles = []
    for k, c in CATEGORIES21.items():                                # 凡例は全ての班で同じ（使っていない区分も載せる）
        if "fc" in c:
            handles.append(mp.Patch(fc=c["fc"], ec=c["ec"], ls=c["ls"], lw=1.0, alpha=min(1.0, c["alpha"] + 0.2), hatch=c["hatch"], label=c["label"]))
        else:
            from matplotlib.lines import Line2D
            handles.append(Line2D([0], [0], color=c["ec"], lw=1.8, ls="--" if k == "main_route" else "-", label=c["label"]))
    fig.tight_layout(rect=(0, 0.115, 1, 1))
    fig.legend(handles=handles, loc="lower center", ncol=3, fontsize=5.6, frameon=False, bbox_to_anchor=(0.5, 0.028), handlelength=2.2, columnspacing=1.2)
    fig.text(0.5, 0.012, NOTE21, fontsize=6.2, color="#333333", va="bottom", ha="center")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=VIEW21["dpi"], metadata={"Software": None})
    plt.close(fig)
    b = path.read_bytes()
    from PIL import Image
    with Image.open(path) as im:
        w, h = im.size
    return {"render_version": ZONING21_VERSION, "view": dict(VIEW21), "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "width_px": w, "height_px": h, "path": str(path),
            "zones_drawn": [z["id"] for z in zoning.get("zones") or []], "categories_used": sorted(set(used)), "n_routes": len(zoning.get("routes") or []), "n_links": len(zoning.get("links") or []),
            "legend_categories": list(CATEGORIES21), "objects_drawn": {"bench": 0, "table": 0, "roof": 0, "stage_object": 0, "initial_trees": len(trees)}}
