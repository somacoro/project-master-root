"""公開配置図（pw-render-v14、開発版・未採用）。配置の計算・選択・評価とは分け、実際に適用した確定配置だけから描く。

既存の本人役への公開図（v4 の _render → v3 の draw_env → draw_state。同じ視点・縮尺・地物）をそのまま使い、
v13 で足した種類（仮設屋根・机・ステージ）だけを描き分けて重ねる（既存の図は屋根・机・ステージを同じ濃い多角形で描き、屋根の下のベンチや支柱・向きが区別できなかった）。
  仮設屋根 … 被覆の範囲を破線の輪郭（下のベンチ・机が見える）、支柱を塗りつぶし
  机       … 茶色の矩形
  ステージ … 茶色の矩形と正面の向きの矢印
評価側の範囲（中央の円など）・評価結果・方式名・達成判定は描かない。図の文字は呼び出し側が渡す題（公開の案のラベル）と、既存の図の公開の測定値の行だけ。
3D 描画・Unity は扱わない。

記録（image_row）: 配置の内容の鍵（物体 ID を含む）・物理配置の鍵・環境の鍵・描画の版・画像の条件（大きさ・解像度）・画像のハッシュ。
"""
import copy
import hashlib
import math
from pathlib import Path

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w13 import registry13 as R13
from .keys14 import state_key

RENDER14_VERSION = "pw-render-v14"
IMAGE_CONDITION14 = {"figsize_in": [6.0, 6.0], "dpi": 128, "format": "PNG", "base": "v4._render（v3 draw_env）＋v13 の種類の重ね描き", "view": "俯瞰（真上）", "slots_drawn": False}
V13_TYPES = ("roof", "table", "stage")


def _overlay(ax, state):
    import matplotlib.patches as mp
    for o in state.objects.values():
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


class _FullStateScene:
    """既存の図の部品に、v13 の種類を除いた配置を描かせつつ、公開の測定値の行と物体の利用可否は確定配置の全体で数える。"""

    def __init__(self, sc, full):
        self._sc, self._full = sc, full

    def __getattr__(self, k):
        return getattr(self._sc, k)

    def features(self, state):
        return self._sc.features(self._full)

    def object_checks(self, state):
        return self._sc.object_checks(self._full)


def render_public(scene, state, path, title, draw_env, plt, env_scene_cls):
    """公開配置図を描いて保存する。draw_env・plt・env_scene_cls は既存の図の部品（analysis の v3 draw_env と同じもの）を渡す。"""
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    scene_ns = env_scene_cls(dict(copy.deepcopy(scene.spec), slots=[]))
    view = _FullStateScene(scene_ns, st)
    base_objs = [o for o in st.objects.values() if o["type"] not in V13_TYPES]
    state_ns = SW.State(base_objs, [{k: v for k, v in r.items() if k != "variants"} for r in st.regions.values()])
    fig, ax = plt.subplots(1, 1, figsize=tuple(IMAGE_CONDITION14["figsize_in"]))
    draw_env(ax, view, state_ns, title, slots=None)
    _overlay(ax, st)
    fig.tight_layout()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=IMAGE_CONDITION14["dpi"], metadata={"Software": None})
    plt.close(fig)
    b = path.read_bytes()
    from PIL import Image
    with Image.open(path) as im:
        w, h = im.size
    return image_row(scene, st, b, path, w, h)


def image_row(scene, st, b, path, w, h):
    return {"render_version": RENDER14_VERSION, "image_condition": IMAGE_CONDITION14, "state_key": state_key(st), "physical_key": CA.physical_key(st), "env_key": R13.env_key13(scene.spec),
            "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "width_px": w, "height_px": h, "path": str(path),
            "objects": sorted((o["id"], o["type"]) for o in st.objects.values())}


def check_image(row, state, scene):
    """提示の時点で、画像の記録が今の確定配置・環境と一致するか。"""
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    return {"same_state_key": row["state_key"] == state_key(st), "same_env_key": row["env_key"] == R13.env_key13(scene.spec), "same_render_version": row["render_version"] == RENDER14_VERSION,
            "same_bytes": hashlib.sha256(Path(row["path"]).read_bytes()).hexdigest() == row["sha256"] if Path(row["path"]).exists() else False}
