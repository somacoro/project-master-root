"""境南ふれあい広場公園を参考にした近似の共通初期配置（pw-sakaiminami-approx-v1、公開情報だけ）。

出典と時点（混ぜない）:
  initial_state.png … 利用者がワークショップ当時（2024年）を推測して作った図（2026-12-14 補足）。測量値・市の確定した現況図ではない。
  市の募集チラシ（Yoryo.pdf、令和6年の参加募集）… 「芝生広場が現状は土の広場」と記述 → 中央の地表を『土の広場』とし、用途は paving（イベント利用可）で近似。
  市の旧整備計画図（1.pdf、当初の整備計画）… 既存高木・西側道路の並木・全方向からの出入りの記述。座標には使っていない。
  ワークショップの開催記録（第3回 2024-10-13）と後日の整備方針（芝生面積の縮小など）は、初期配置に入れない。
座標: initial_state.png の 5.0 m 目盛り ≈ 103 px から、敷地の内側の格子（x 292–1172 px, y 118–972 px）を 0–42.5 m × 0–41.5 m に写した近似。
       x 東・z 北（m）。木の幹の位置は図の樹冠の中心を目で読んだ近似（本数は主要なものに間引いた）。
近似の扱い:
  北西の斜めの縁・南東の斜めの縁の外側は用途 outside（イベントに数えない・置き場を作らない）。トイレは用途 facility（同上）。
  ベンチの現況は図に描かれていない（不明）→ 初期は 0 台。芝生の現況も図にない（募集チラシでは土の広場）→ 芝生領域は形の候補『none（面積0）』で始める。
  芝生の形の候補（none・small・mid・large・octagon）は研究者の一般的な設定で、どの班の図にも合わせていない。
  歩行・進入経路は目印（出入口の位置）として記録するだけで、通路の領域にはしていない（どこからでも出入りできる、と旧整備計画図にある）。
班の画像・説明JSON・構造化した私的希望・評価側の設定はここに入れない（sakaiminami_private.py に分ける）。
"""
import copy
import json
import math
from pathlib import Path

from ..consensus_w import scene_w as SW
from ..consensus_w import scenes_pw as SP
from . import SAKAI_VERSION
from . import slots as SLT

PX0, PY0, PXM = 292.0, 972.0, 103.0 / 5.0     # 図の原点（南西の内側の角）と 1 m あたりの px
W, H = 42.5, 41.5
EXCLUDED_USES = ("facility", "outside")


def px(x, y):
    return round((x - PX0) / PXM, 2), round((PY0 - y) / PXM, 2)


TREE_PX = [   # 図の樹冠の中心（px）。北西〜西の列、北、北東、東の大木、南西、南東
    (355, 240), (395, 325), (330, 370), (340, 440), (320, 510), (335, 610), (360, 660), (320, 715),
    (460, 140), (715, 165), (820, 145), (850, 205), (930, 150), (910, 220),
    (1085, 130), (1088, 328), (1085, 505), (1060, 697),
    (420, 810), (335, 880), (425, 930), (515, 880), (535, 940),
    (730, 920), (825, 890), (790, 945), (900, 900), (970, 830), (1000, 935),
]
TOILET_PX = [(480, 140), (625, 140), (640, 230), (545, 265), (500, 255), (475, 165)]
ENTRIES = [   # 出入口の目印（方向関係の近似。通路の領域にはしない）
    {"name": "北（アーケード側）", "x": 24.0, "z": 41.5, "side": "N"},
    {"name": "東（ロータリー側）", "x": 42.5, "z": 25.0, "side": "E"},
    {"name": "南（武蔵野プレイス側）", "x": 24.0, "z": 0.0, "side": "S"},
    {"name": "西（道路側）", "x": 0.0, "z": 20.0, "side": "W"},
    {"name": "南西の階段", "x": 2.0, "z": 0.0, "side": "SW"},
]


class SakaiScene(SW.Scene):
    """用途 facility・outside をイベント面・通路・植栽と同じく『イベントに数えない』扱いにする（場面固有の近似。consensus_w は変えない）。"""

    def use_mask(self, state, uses, scope=None):
        uses = tuple(uses)
        if "path" in uses and "planting" in uses:
            uses = uses + EXCLUDED_USES
        return super().use_mask(state, uses, scope)


def _oct(x0, z0, x1, z1, c):
    return {"type": "polygon", "pts": [[x0 + c, z0], [x1 - c, z0], [x1, z0 + c], [x1, z1 - c], [x1 - c, z1], [x0 + c, z1], [x0, z1 - c], [x0, z0 + c]]}


def spec():
    nw = [list(px(292, 270)), [0.0, H], list(px(440, 118))]
    nw[2][1] = H
    se_a, se_b = px(1172, 600), px(1040, 830)
    se = [[se_b[0], 0.0], [W, 0.0], [W, se_a[1]], [se_b[0], se_b[1]]]
    cx0, cz0, cx1, cz1 = 8.0, 7.0, 35.0, 34.0
    variants = {"none": SP._rect(21.5, 20.5, 21.5, 20.5), "small": SP._rect(15.0, 14.0, 28.0, 27.0), "mid": SP._rect(11.0, 10.0, 32.0, 31.0),
                "large": SP._rect(cx0, cz0, cx1, cz1), "octagon": _oct(cx0, cz0, cx1, cz1, 6.0)}
    regions = [{"id": "R_ground", "use": "paving", "labels": ["土の広場（近似）"], "shape": SP._rect(0, 0, W, H)},
               {"id": "R_out_nw", "use": "outside", "labels": ["北西の斜めの縁の外（近似）"], "shape": {"type": "polygon", "pts": nw}},
               {"id": "R_out_se", "use": "outside", "labels": ["南東の斜めの縁の外（近似）"], "shape": {"type": "polygon", "pts": se}},
               {"id": "R_toilet", "use": "facility", "labels": ["トイレ"], "shape": {"type": "polygon", "pts": [list(px(*p)) for p in TOILET_PX]}},
               SP._lawn("R_lawn_c", ["中央"], variants, "none")]
    trees = [SP._tree(i + 1, *px(*p)) for i, p in enumerate(TREE_PX)]
    s = {
        "scene_id": "sakaiminami_approx", "title": "境南ふれあい広場公園を参考にした近似の初期配置",
        "purpose": "2D の配置と幾何処理で、公開発話から共有案までを通す開発用の環境（境南の実寸・実配置ではない）",
        "source": {"kind": "researcher_approximation_from_user_sketch", "version": SAKAI_VERSION,
                   "note": "initial_state.png（利用者の推測図）の目盛りから近似。市の募集チラシの『土の広場』の記述を地表に使った。班の図は使っていない"},
        "site": {"width_m": W, "depth_m": H, "axes": "x 東・z 北（m）、yaw 0=北向き",
                 "landmarks": [{"name": "アーケード", "side": "N"}, {"name": "ロータリー", "side": "E/SE"}, {"name": "武蔵野プレイス", "side": "S"},
                               {"name": "道路（並木）", "side": "W"}, {"name": "トイレ", "side": "N（北西寄り）"}],
                 "entries": ENTRIES},
        "initial": {"regions": regions, "objects": trees},
        "slots": [],
        "edit_permission": copy.deepcopy(SP.PERMISSION_COMMON),
        "settings": copy.deepcopy(SP.SETTINGS_COMMON),
    }
    s["edit_permission"]["types"]["bench"]["min_count"] = 0
    s["edit_permission"]["types"]["bench"]["max_count"] = 10
    s["settings"]["_status_sakai"] = "境南の近似。座席の定員・利用可能性・木の近さの規則は既存の模式例と同じ研究者の設定"
    s["slots"] = rule_slots(s)
    return s


def rule_slots(s):
    """置き場の規則（研究者の一般的な設定。どの班の図にも合わせていない）:
    E2 木の周り: 各木の中心から 2.25 m、敷地の中心の方向に最も近い東西南北の1点（木の内側）。向きは木と反対側（中心向き）。
    有効性（ベンチなし・木あり・芝生なしの状態で敷地内・重ならない・正面が空く・outside/facility でない）と 3.0 m 以内の重複除去。"""
    scene = SakaiScene(dict(s, slots=[]))
    st = scene.initial_state()
    excl = scene.use_mask(st, EXCLUDED_USES)
    out = []
    cx, cz = W / 2, H / 2
    for t in sorted((o for o in s["initial"]["objects"] if o["type"] == "tree"), key=lambda o: int(o["id"][1:])):
        dx, dz = cx - t["x"], cz - t["z"]
        if abs(dx) >= abs(dz):
            ux, uz, yaw = (1, 0, 90.0) if dx > 0 else (-1, 0, 270.0)
        else:
            ux, uz, yaw = (0, 1, 0.0) if dz > 0 else (0, -1, 180.0)
        x, z = round(t["x"] + ux * SLT.RULE["ring_m"], 2), round(t["z"] + uz * SLT.RULE["ring_m"], 2)
        probe = {"id": "probe", "type": "bench", "x": x, "z": z, "yaw_deg": yaw}
        chk = scene.object_checks(SW.State(list(st.objects.values()) + [probe], list(st.regions.values())))["probe"]
        i, j = int(round(z / scene.grid.c)), int(round(x / scene.grid.c))
        bad = (not chk["available"]) or (0 <= i < excl.shape[0] and 0 <= j < excl.shape[1] and excl[i, j])
        if bad or any(math.hypot(q["x"] - x, q["z"] - z) < 3.0 for q in out):
            continue
        out.append({"id": f"K_{t['id']}", "x": x, "z": z, "yaw_deg": yaw, "near_tree": True, "note": f"{t['id']} の内側（規則 E2・中心向き）"})
    return out


def scene():
    return SakaiScene(spec())


# ------------------------------------------------------------------ 保存・読込・再設定（同じ初期状態を再現する）
def save_state(state, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps({"scene_id": "sakaiminami_approx", "version": SAKAI_VERSION, "state": state.to_json(),
                                      "physical_key": _key(state)}, ensure_ascii=False, indent=1), encoding="utf-8")


def load_state(path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    st = SW.State.from_json(d["state"])
    if _key(st) != d["physical_key"]:
        raise ValueError("保存時と配置が一致しない")
    return st


def reset():
    return scene().initial_state()


def _key(state):
    from ..consensus_w import candidates as CA
    return CA.physical_key(state)
