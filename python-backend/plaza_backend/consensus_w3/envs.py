"""環境データ（公開）。共通処理（env.EnvScene・slots3・candgen3・select3）は環境ごとの分岐を持たない。

  sakai_base()   … 境南ふれあい広場公園を参考にした近似の初期配置。v2（consensus_w2.sakaiminami.spec）の敷地・木・設備・芝生の形の候補・
                   編集権限・設定・置き場23か所をそのまま使い、除外する用途の設定だけを環境データとして足す（v2 のファイルは変えない）。
  sakai_v3()     … 上に、slots3 の規則で作った置き場を足したもの（既存の23か所は残す）。
  lsite()        … 開発に使っていない人工環境（L字型の敷地）。北東の角を敷地外（用途 outside）として切り欠く。建物（用途 facility）が北西にある。
                   『中央』のラベルを持つ領域がないので、「中央」は未確定のまま扱われる。境南・既存の3場面の形・寸法・置き場は使っていない。
具体的な設置位置・最終配置・妥協案を、人物別の私的理想から設定していない（班の図・説明・構造化した希望・評価側の設定はここに入れない）。
"""
import copy

from ..consensus_w import scenes_pw as SP
from ..consensus_w2 import sakaiminami as SK
from . import ENV_VERSION
from . import slots3 as SL3
from .env import DEFAULT_EXCLUDED, EnvScene


def sakai_base():
    s = SK.spec()
    s["settings"]["excluded_uses"] = list(DEFAULT_EXCLUDED)
    s["env_version"] = ENV_VERSION
    s["env_note"] = "v2 の近似初期配置（公開）に、除外する用途の設定を環境データとして足したもの。敷地・木・設備・芝生の形の候補・権限・置き場は v2 と同じ"
    return s


def sakai_v3(per_stratum=None):
    base = sakai_base()
    slots, info = SL3.build(EnvScene(base), per_stratum=per_stratum)
    return SL3.with_slots(base, slots, info["meta"]), info


def lsite():
    W, H = 32.0, 26.0
    regions = [
        {"id": "R_ground", "use": "paving", "labels": [], "shape": SP._rect(0, 0, W, H)},
        {"id": "R_out_ne", "use": "outside", "labels": ["北東の敷地外"], "shape": SP._rect(20.0, 14.0, W, H)},
        {"id": "R_kiosk", "use": "facility", "labels": ["売店"], "shape": SP._rect(1.5, 20.0, 6.5, 24.5)},
        SP._lawn("R_lawn_s", ["南"], {"small": SP._rect(8.0, 3.0, 24.0, 10.0), "mid": SP._rect(6.0, 2.5, 27.0, 11.5), "large": SP._rect(3.0, 1.5, 30.0, 12.5)}, "small"),
    ]
    trees = [SP._tree(i + 1, x, z) for i, (x, z) in enumerate(((1.2, 4.0), (1.2, 10.0), (1.2, 16.0), (18.5, 17.0), (18.5, 23.0),
                                                              (30.8, 3.0), (30.8, 11.0), (12.0, 0.9), (22.0, 0.9), (10.0, 24.8)))]
    benches = [{"id": "bench#1", "type": "bench", "x": 3.45, "z": 10.0, "yaw_deg": 90.0, "slot": None},
               {"id": "bench#2", "type": "bench", "x": 14.0, "z": 20.0, "yaw_deg": 180.0, "slot": None}]
    s = {
        "scene_id": "lsite_dev", "title": "L字型の人工環境（開発に使っていない確認用）",
        "purpose": "環境データを差し替えた時に、同じ共通処理で範囲の決定・候補生成・採点・適用・再測定ができるかの確認",
        "source": {"kind": "researcher_artificial", "version": ENV_VERSION, "note": "研究者が作った人工の敷地。実在の場所・班の図・既存の場面の寸法は使っていない"},
        "site": {"width_m": W, "depth_m": H, "axes": "x 東・z 北（m）、yaw 0=北向き", "shape": "L（北東の 12 m × 12 m を敷地外として切り欠く）",
                 "landmarks": [{"name": "駅前通り", "side": "S"}, {"name": "図書館", "side": "N"}, {"name": "駐輪場", "side": "E"}],
                 "entries": [{"name": "北（図書館側）", "x": 12.0, "z": 26.0, "side": "N"}, {"name": "東（駐輪場側）", "x": 32.0, "z": 7.0, "side": "E"},
                             {"name": "南西の角", "x": 0.0, "z": 0.0, "side": "SW"}]},
        "initial": {"regions": regions, "objects": trees + benches},
        "slots": [],
        "edit_permission": copy.deepcopy(SP.PERMISSION_COMMON),
        "settings": copy.deepcopy(SP.SETTINGS_COMMON),
    }
    s["edit_permission"]["types"]["bench"]["min_count"] = 0
    s["settings"]["excluded_uses"] = list(DEFAULT_EXCLUDED)
    s["settings"]["normalization"]["rest_seats"] = {"lo": 0.0, "hi": "max_benches_x_capacity"}     # 置き場の数に依存しない上限（座席と同じ）
    s["settings"]["_status_lsite"] = "座席の定員・利用可能性・木の近さの規則は既存の模式例と同じ研究者の設定。木の近くの席の上限は置き場の数に依存させない"
    s["env_version"] = ENV_VERSION
    return s


def lsite_with_slots(families=("T", "B", "G"), per_stratum=None):
    base = lsite()
    slots, info = SL3.build(EnvScene(base), families=families, per_stratum=per_stratum)
    return SL3.with_slots(base, slots, info["meta"]), info
