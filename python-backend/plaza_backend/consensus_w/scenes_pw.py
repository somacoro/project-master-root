"""開発用・確認用の場面定義（研究者が作った模式。境南ふれあい広場公園の実寸・実配置ではない）。

公開情報だけ: 敷地・目印・領域（ID・形・用途・ラベル・形の候補）・物体・ベンチの置き場（slots）・編集権限・研究者の設定。
班の画像・説明JSON・他人の理想・未発話の希望・私的な優先順位・評価側の正解はここに入れない（U10）。
  dev_box            … 開発例（規則・計算の調整に使う。確認例の結果を見て直さない）
  sk_center_coexist  … 確認例: 中央にまとまった利用空間。周縁に置き場が多く、芝生・イベント・座席が両立しうる
  sk_center_limited  … 確認例: 中央にまとまった利用空間だが狭い。芝生の形を広げると舗装の置き場が芝生に覆われ、座席と競合する
  sk_split_path      … 確認例: 中央の南北通路で東西二つの広場に分かれ、木とベンチの位置も違う（同じ処理で扱えるかの確認）
"""
import copy

SETTINGS_COMMON = {
    "grid_m": 0.5,
    "obstacle_clearance_m": 0.5,
    "event_uses": ["lawn", "paving"],
    "event_min_width_m": 6.0,
    "front_clear_m": 0.6,
    "rest_tree_dist_m": 3.5,
    "seat_capacity": {"bench": 3},
    "bench_on_lawn_unavailable": True,
    "normalization": {"lawn_area": {"lo": 0.0, "hi": "max_lawn_variant_area"},
                      "event_area": {"lo": 0.0, "hi": "usable_area"},
                      "seats": {"lo": 0.0, "hi": "max_benches_x_capacity"},
                      "rest_seats": {"lo": 0.0, "hi": "rest_slots_x_capacity"}},
    "_status": "研究者の模擬設定（本人の条件ではない）。座席の定員3・舗装面以外のベンチは利用不可・正面0.6mの余地・木から3.5m以内を休める席とする",
}
PERMISSION_COMMON = {
    "permission_version": "pw-edit-permission-dev-v0",
    "types": {"bench": {"add": True, "remove": True, "move": True, "min_count": 1, "max_count": 8},
              "tree": {"add": False, "remove": False, "move": False, "min_count": 0, "max_count": 99}},
    "regions": {"edit_variant": True, "create": False, "delete": False},
    "per_proposal": {"max_edits": 2},
    "note": "木は対話中に動かさない（初期の木の位置を変えるのは場面定義の変更）。新しい種類（テーブル・ステージ等）はカタログ外で登録しない",
}


def _rect(x0, z0, x1, z1):
    return {"type": "rect", "x0": x0, "z0": z0, "x1": x1, "z1": z1}


def _tree(i, x, z):
    return {"id": f"T{i}", "type": "tree", "x": x, "z": z, "yaw_deg": 0.0}


def _bench(i, slot):
    return {"id": f"bench#{i}", "type": "bench", "x": slot["x"], "z": slot["z"], "yaw_deg": slot["yaw_deg"], "slot": slot["id"]}


def _slot(sid, x, z, yaw, near_tree=False, note=""):
    return {"id": sid, "x": x, "z": z, "yaw_deg": yaw, "near_tree": near_tree, "note": note}


def _lawn(rid, labels, variants, initial):
    return {"id": rid, "use": "lawn", "labels": labels, "variants": variants, "variant": initial, "shape": copy.deepcopy(variants[initial])}


def _scene(sid, title, W, H, regions, trees, slots, bench_slots, landmarks, purpose):
    sl = {s["id"]: s for s in slots}
    return {
        "scene_id": sid, "title": title, "purpose": purpose,
        "source": {"kind": "researcher_schematic",
                   "note": "研究者が作った開発用の模式。境南の班案の『中央の芝生・周縁の木とベンチ・イベント利用』という要素だけを参考にし、"
                           "実寸・実配置・班の画像の内容は使っていない"},
        "site": {"width_m": W, "depth_m": H, "landmarks": landmarks, "axes": "x 東・z 北（m）、yaw 0=北向き"},
        "initial": {"regions": regions, "objects": trees + [_bench(i + 1, sl[s]) for i, s in enumerate(bench_slots)]},
        "slots": slots,
        "edit_permission": copy.deepcopy(PERMISSION_COMMON),
        "settings": copy.deepcopy(SETTINGS_COMMON),
    }


def dev_box():
    W, H = 16.0, 12.0
    regions = [{"id": "R_pave", "use": "paving", "labels": [], "shape": _rect(0, 0, W, H)},
               _lawn("R_lawn", ["中央"], {"small": _rect(5, 4, 11, 8), "large": _rect(3, 2.5, 13, 9.5)}, "small")]
    trees = [_tree(1, 0.75, 3.0), _tree(2, 15.25, 9.0)]
    slots = [_slot("S_w", 2.5, 3.0, 90, True), _slot("S_e", 13.5, 9.0, 270, True), _slot("S_s", 8.0, 1.5, 0),
             _slot("S_n", 8.0, 10.6, 180), _slot("S_c", 8.0, 6.0, 0, note="芝生の内側")]
    return _scene("dev_box", "開発例（小さな箱型）", W, H, regions, trees, slots, ["S_w", "S_s"], [], "開発・単体確認用")


def sk_center_coexist():
    W, H = 40.0, 30.0
    regions = [{"id": "R_pave", "use": "paving", "labels": [], "shape": _rect(0, 0, W, H)},
               {"id": "R_plant_w", "use": "planting", "labels": ["西"], "shape": _rect(0, 0, 3, H)},
               {"id": "R_plant_e", "use": "planting", "labels": ["東"], "shape": _rect(37, 0, 40, H)},
               {"id": "R_walk_n", "use": "path", "labels": ["北"], "shape": _rect(3, 28, 37, 30)},
               _lawn("R_lawn_c", ["中央"], {"small": _rect(14, 10, 26, 20), "mid": _rect(11, 8, 29, 22), "large": _rect(8, 6, 32, 24)}, "mid")]
    trees = [_tree(i + 1, 1.5, z) for i, z in enumerate((6, 12, 18, 24))] + [_tree(i + 5, 38.5, z) for i, z in enumerate((6, 12, 18, 24))]
    slots = ([_slot(f"S_w{i + 1}", 4.5, z, 90, True, "西の木の列") for i, z in enumerate((6, 12, 18, 24))]
             + [_slot(f"S_e{i + 1}", 35.5, z, 270, True, "東の木の列") for i, z in enumerate((6, 12, 18, 24))]
             + [_slot(f"S_s{i + 1}", x, 3.0, 0, False, "南の縁") for i, x in enumerate((14, 20, 26))])
    landmarks = [{"name": "アーケード", "side": "N"}, {"name": "トイレ", "side": "NW"}, {"name": "ロータリー", "side": "E"},
                 {"name": "公共施設", "side": "S"}]
    return _scene("sk_center_coexist", "中央にまとまった広場（両立しうる）", W, H, regions, trees, slots, ["S_w1", "S_w3", "S_e2", "S_e4"],
                  landmarks, "確認例: 周縁に置き場が多く、芝生を広げても座席を減らさずに済む")


def sk_center_limited():
    W, H = 24.0, 16.0
    regions = [{"id": "R_pave", "use": "paving", "labels": [], "shape": _rect(0, 0, W, H)},
               _lawn("R_lawn_c", ["中央"], {"small": _rect(6, 4.5, 18, 11.5), "mid": _rect(4.5, 3, 19.5, 13), "large": _rect(1.8, 0.8, 22.2, 13.2)},
                     "mid")]
    trees = [_tree(1, 0.75, 4.0), _tree(2, 0.75, 12.0), _tree(3, 23.25, 4.0), _tree(4, 23.25, 12.0)]
    slots = [_slot("S_w1", 3.0, 4.0, 90, True, "西の木の脇"), _slot("S_w2", 3.0, 12.0, 90, True, "西の木の脇"),
             _slot("S_e1", 21.0, 4.0, 270, True, "東の木の脇"), _slot("S_e2", 21.0, 12.0, 270, True, "東の木の脇"),
             _slot("S_s1", 8.0, 1.6, 0, False, "南の縁"), _slot("S_s2", 16.0, 1.6, 0, False, "南の縁"),
             _slot("S_n1", 8.0, 14.4, 180, False, "北の縁"), _slot("S_n2", 16.0, 14.4, 180, False, "北の縁")]
    landmarks = [{"name": "アーケード", "side": "N"}, {"name": "ロータリー", "side": "E"}]
    return _scene("sk_center_limited", "中央にまとまった広場（狭い）", W, H, regions, trees, slots, ["S_w1", "S_e2", "S_s1"], landmarks,
                  "確認例: 芝生の形を広げると縁の舗装の置き場が芝生に覆われ、座席と競合する")


def sk_split_path():
    W, H = 36.0, 20.0
    regions = [{"id": "R_pave", "use": "paving", "labels": [], "shape": _rect(0, 0, W, H)},
               {"id": "R_path_c", "use": "path", "labels": ["中央通路"], "shape": _rect(16, 0, 20, H)},
               _lawn("R_lawn_w", ["西"], {"small": _rect(4, 5, 12, 15), "mid": _rect(3, 4, 13, 16), "large": _rect(1.5, 1.5, 14.5, 18.5)}, "mid"),
               _lawn("R_lawn_e", ["東"], {"small": _rect(24, 5, 32, 15), "mid": _rect(23, 4, 33, 16), "large": _rect(21.5, 1.5, 34.5, 18.5)},
                     "small")]
    trees = [_tree(i + 1, 15.0, z) for i, z in enumerate((4, 10, 16))] + [_tree(i + 4, 21.0, z) for i, z in enumerate((4, 10, 16))]
    slots = ([_slot(f"S_pw{i + 1}", 13.6, z, 270, True, "通路西の木の脇") for i, z in enumerate((7, 13))]
             + [_slot(f"S_pe{i + 1}", 22.4, z, 90, True, "通路東の木の脇") for i, z in enumerate((7, 13))]
             + [_slot("S_sw", 8.0, 0.9, 0, False, "西の南縁"), _slot("S_se", 28.0, 0.9, 0, False, "東の南縁"),
                _slot("S_nw", 8.0, 19.1, 180, False, "西の北縁"), _slot("S_ne", 28.0, 19.1, 180, False, "東の北縁")])
    landmarks = [{"name": "アーケード", "side": "N"}, {"name": "ロータリー", "side": "E"}]
    return _scene("sk_split_path", "中央通路で東西に分かれた二つの広場", W, H, regions, trees, slots, ["S_pw1", "S_pe2", "S_nw"], landmarks,
                  "確認例: 東西二広場・中央通路。木とベンチの位置が異なる初期状態")


ALL = {"dev_box": dev_box, "sk_center_coexist": sk_center_coexist, "sk_center_limited": sk_center_limited, "sk_split_path": sk_split_path}
