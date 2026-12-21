"""公開配置図（pw-render-v18、開発版・未採用）。render14 の 2D 俯瞰図に、識別のための表示を足す。render14 は変えない。

render14 からの差:
  ・舗装の領域を描く（render14 の土台の図は舗装の領域を塗らない）
  ・物体 ID を図の上に書く（ベンチ・机・屋根・ステージ・新植の木。初期の木は数が多いので ID を書かず、凡例に本数を書く）。本人役の入力の物体の一覧（ID・種類・位置の言い方）と同じ ID。
    近い物体の札が重なる時は、札を上下・左右へずらして引き出し線を付ける（v18b）
  ・屋根は被覆の破線と支柱、机・ステージは外形（render14 と同じ）
  ・公開の数量の行（座席・屋根の下の席・机・屋根・ステージ・新植・芝生・舗装）は public_quantities（公開の測定）と同じ値
画像の記録は、配置データ（state_key・physical_key・env_key）と、提示の条件（視点 view・描画の版 render_version・画像のハッシュ）を別の欄に分ける。
同じ配置に別の視点（例: 後から足す 3D）の画像を足せるよう、image_id は（配置の鍵・視点・描画の版）で作る。
"""
import copy
import hashlib
import math
from pathlib import Path

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w13 import registry13 as R13
from ..consensus_w14.keys14 import state_key
from ..consensus_w14.render14 import _FullStateScene

RENDER18_VERSION = "pw-render-v18b"          # v18b: 物体 ID の札の重なりを避ける（V18-6 で、机と向かい合うベンチの札が重なって読めないことを見つけた。PH18-9）
VIEW_2D = {"view_id": "top2d", "kind": "俯瞰（真上）・2D", "figsize_in": [6.4, 6.4], "dpi": 128, "format": "PNG", "slots_drawn": False, "object_ids_drawn": True, "paving_drawn": True}
V13_TYPES = ("roof", "table", "stage")
TYPE_LABEL = {"bench": "ベンチ", "tree": "木", "table": "机", "roof": "屋根", "stage": "ステージ"}
QUANTITY_ITEMS = (("seats", "座席", "席"), ("covered_seats", "屋根の下の席", "席"), ("table_count", "机", "台"), ("roof_count", "屋根", "基"), ("stage_count", "ステージ", "基"),
                  ("planted_trees", "新しい木", "本"), ("lawn_area", "芝生", "㎡"), ("surf_paved", "舗装", "㎡"))


def public_objects(scene, state):
    """本人役・FH に見せる物体の一覧（ID・種類・位置）。初期の木はまとめて本数だけ。"""
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    init = R13.initial_index(scene.spec)
    rows, n_init_trees = [], 0
    for o in sorted(st.objects.values(), key=lambda o: o["id"]):
        if o["type"] == "tree" and R13.provenance(scene.spec, o, init)["origin"] == "initial":
            n_init_trees += 1
            continue
        rows.append({"id": o["id"], "type": o["type"], "label": ("新しい木" if o["type"] == "tree" else TYPE_LABEL.get(o["type"], o["type"])), "x": round(float(o["x"]), 1), "z": round(float(o["z"]), 1)})
    return {"objects": rows, "initial_trees": n_init_trees, "note": "初期の木は ID を省き本数だけ（図では緑の丸）。位置は西端・南端からの m"}


def public_quantities(evaluator, cand):
    """公開の数量（配置から数えた値）。evaluator は公開の測定（measures13 の Evaluator13）。測定できない項目は入れない。"""
    out = {}
    for item, label, unit in QUANTITY_ITEMS:
        try:
            v = evaluator.value(cand, item, None)
        except Exception:  # noqa: BLE001
            v = None
        if v is not None:
            out[item] = {"label": label, "value": round(float(v), 1), "unit": unit}
    return out


def _overlay(ax, scene, st):
    import matplotlib.patches as mp
    for r in st.regions.values():
        # 編集できる舗装の領域（形の候補を持つ領域）で、今の形が「なし」でないものだけを描く（敷地の地面そのものは塗らない）
        if r.get("use") == "paving" and r.get("variants") and r.get("variant") not in (None, "none") and r.get("shape"):
            ax.add_patch(mp.Polygon(SW.shape_poly(r["shape"]), closed=True, fc="#e3d9c6", ec="#9c8a63", lw=1.0, hatch="..", alpha=0.6, zorder=1.5))
            poly = SW.shape_poly(r["shape"])
            ax.text(sum(x for x, _ in poly) / len(poly), sum(z for _, z in poly) / len(poly), "舗装", fontsize=6, ha="center", va="center", color="#6b5d3f", zorder=2)
    init = R13.initial_index(scene.spec)
    placed = []
    for o in sorted(st.objects.values(), key=lambda o: (o["type"] == "roof", o["id"])):
        t = o["type"]
        if t == "roof":
            ax.add_patch(mp.Polygon(R13.cover_poly(o), closed=True, fill=False, ls="--", ec="#1f77b4", lw=1.0, zorder=6))
            for _, p in R13.ground_parts(o):
                ax.add_patch(mp.Polygon(p, closed=True, fc="#1f77b4", ec="none", zorder=7))
        elif t in ("table", "stage"):
            fc = {"table": "#a0522d", "stage": "#8c564b"}[t]
            ax.add_patch(mp.Polygon(R13.outline_poly(o), closed=True, fc=fc, ec="none", alpha=0.9, zorder=5))
            if t == "stage":
                yaw = math.radians(o.get("yaw_deg", 0.0))
                fx, fz = math.sin(yaw), math.cos(yaw)
                ax.annotate("", xy=(o["x"] + 3.0 * fx, o["z"] + 3.0 * fz), xytext=(o["x"], o["z"]), arrowprops=dict(arrowstyle="->", color=fc, lw=1.0), zorder=6)
        if t == "tree" and R13.provenance(scene.spec, o, init)["origin"] == "initial":
            continue
        if t == "roof":                                           # 屋根の ID は被覆の右下の外に書く（下のベンチ・机の ID と重ねない）
            cp = R13.cover_poly(o)
            cands = [(max(x for x, _ in cp) - 1.2, min(z for _, z in cp) - 0.8), (min(x for x, _ in cp) + 1.2, max(z for _, z in cp) + 0.8)]
        else:
            cands = [(o["x"], o["z"] + 1.3), (o["x"], o["z"] - 1.3), (o["x"], o["z"] + 2.3), (o["x"], o["z"] - 2.3), (o["x"] + 2.8, o["z"]), (o["x"] - 2.8, o["z"]), (o["x"], o["z"] + 3.3), (o["x"], o["z"] - 3.3)]
        lx, lz = next(((x, z) for x, z in cands if all(abs(x - px) >= 2.9 or abs(z - pz) >= 0.95 for px, pz in placed)), cands[0])
        placed.append((lx, lz))
        if (lx, lz) != cands[0] or t != "roof":
            ax.plot([o["x"], lx], [o["z"], lz], color="#888888", lw=0.4, zorder=8)
        ax.text(lx, lz, o["id"], fontsize=5.5, ha="center", va="center", color="#111111", zorder=9, bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="#1f77b4" if t == "roof" else "#888888", lw=0.4, alpha=0.95))


def image_row(scene, st, b, path, w, h, quantities=None):
    sk = state_key(st)
    return {"render_version": RENDER18_VERSION, "view": dict(VIEW_2D), "image_id": f"{sk[:12]}:{VIEW_2D['view_id']}:{RENDER18_VERSION}",
            "layout_ref": {"state_key": sk, "physical_key": CA.physical_key(st), "env_key": R13.env_key13(scene.spec)},
            "state_key": sk, "env_key": R13.env_key13(scene.spec), "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "width_px": w, "height_px": h, "path": str(path),
            "objects": sorted((o["id"], o["type"]) for o in st.objects.values()), "ids_drawn": sorted(x["id"] for x in public_objects(scene, st)["objects"]), "quantities_line": quantities}


def render_public18(scene, state, path, title, draw_env, plt, env_scene_cls, quantities=None):
    """公開配置図を描いて保存する。draw_env・plt・env_scene_cls は既存の図の部品を渡す（render14 と同じ）。quantities は public_quantities の値（図の下の行に書く）。"""
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    scene_ns = env_scene_cls(dict(copy.deepcopy(scene.spec), slots=[]))
    view = _FullStateScene(scene_ns, st)
    base_objs = [o for o in st.objects.values() if o["type"] not in V13_TYPES]
    state_ns = SW.State(base_objs, [{k: v for k, v in r.items() if k != "variants"} for r in st.regions.values()])
    fig, ax = plt.subplots(1, 1, figsize=tuple(VIEW_2D["figsize_in"]))
    draw_env(ax, view, state_ns, title, slots=None)
    _overlay(ax, scene, st)
    if quantities:
        line = "・".join(f"{q['label']} {q['value']:g}{q['unit']}" for q in quantities.values())
        fig.tight_layout(rect=(0, 0.035, 1, 1))
        fig.text(0.12, 0.012, line, fontsize=6.5, color="#333333", va="bottom", ha="left")
    else:
        fig.tight_layout()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=VIEW_2D["dpi"], metadata={"Software": None})
    plt.close(fig)
    b = path.read_bytes()
    from PIL import Image
    with Image.open(path) as im:
        w, h = im.size
    return image_row(scene, st, b, path, w, h, quantities)


def check_image18(row, state, scene, image_bytes):
    """提示の時点で、画像の記録が今の確定配置・環境・描画の版・画像の中身と一致するか。"""
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    return {"same_state_key": row["layout_ref"]["state_key"] == state_key(st), "same_env_key": row["layout_ref"]["env_key"] == R13.env_key13(scene.spec), "same_render_version": row["render_version"] == RENDER18_VERSION,
            "same_bytes": hashlib.sha256(image_bytes).hexdigest() == row["sha256"], "ids_match_objects": row["ids_drawn"] == sorted(x["id"] for x in public_objects(scene, st)["objects"])}
