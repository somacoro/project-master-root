"""境南の3班・4班の構造化（本人役・評価側だけ。支援側は読まない）と、4班の対応表、配置例（実現例）。pw-sakaiminami-approx-v1。

構造化は研究者の手作業（班の図と説明JSONを読んで書いた）。画像からの自動認識の性能として報告しない。
各班は市民ワークショップの班別計画案で、一人の個人の理想ではない。班を1ペルソナとして扱うと、班内の意見の違い・合意の過程・
図に描かれなかった論点が消える（限界）。
重み・許容条件は原資料に無いので確定しない。評価側の模擬設定（private_settings）は、診断のために研究者が置く別の仮定で、
二通り（PS_a・PS_b）を用意し、支援側の入力・状態・候補・選択が私的設定に依存しないことの確認だけに使う。
"""
import copy

from ..consensus_w import scene_w as SW
from . import SAKAI_VERSION

SOURCE_NOTE = {"workshop": "第3回 境南ふれあい広場公園ワークショップ（市の開催記録で 2024-10-13）の班別ゾーニング案",
               "json": "doc/ideal_image/sakaiminami/groupN.json（研究用に作成した説明文。参加者本人の発話ではない）",
               "image": "doc/ideal_image/sakaiminami/groupN.png（本人役・評価側だけ。image.png は全班併記なので本人役・支援側へ渡さない）"}

# ------------------------------------------------------------------ 4班の対応表（観測・説明・解釈・測れる・新しい表現・扱わない）
CORRESPONDENCE = {
    "group1": {
        "image_observed": ["中央の広い芝生（はらっぱ）", "周縁の既存樹木と新しい高木", "樹木の近くのベンチ（西に新しい高木とベンチ、東などに既存樹木とベンチ）", "トイレ周辺・南側通路の固い舗装"],
        "json_text": ["中央に歩く・遊ぶ・イベントに使える広い芝生", "既存樹木の活用と高木の新植", "木陰のベンチ", "トイレ周辺・南の通路に固い舗装"],
        "researcher_interpretation": ["芝生とイベント利用を同じ中央空間で両立させたい", "休憩は木の近くの座席として表せる"],
        "measurable_now": ["lawn_area（中央の芝生の連結面積）", "event_area（芝生を含むイベント面）", "rest_seats（木から 3.5 m 以内の利用可能席）", "seats"],
        "needs_new_representation": ["高木の新植（木の追加は権限外）", "舗装の種類（固い舗装と土の区別）", "通路の歩きやすさ"],
        "not_handled": ["遊びの種類", "木陰の量・日射", "原図の全座標・全台数"]},
    "group2": {
        "image_observed": ["中央の裸足で遊べる広場", "外周の樹木・緑地と起伏のある芝生", "ミスト・仮設屋根", "イベント車両の動線", "自転車の規制サイン"],
        "json_text": ["子どもが安心して過ごせる庭", "中央に裸足の広場", "外周に緑と起伏", "ミスト・仮設屋根", "車両動線", "自転車の規制"],
        "researcher_interpretation": ["安全（自転車との分離）が主な目的", "中央の広場の地表の種類が重要"],
        "measurable_now": ["event_area（中央の広場の面積の代理。地表の種類は区別しない）", "lawn_area（外周の芝生の面積だけ。起伏は表せない）"],
        "needs_new_representation": ["地表の種類（裸足で歩ける面）", "起伏", "車両の通行経路（連結した幅のある経路）", "自転車の通行規制（動線の分離）", "ミスト・仮設屋根（設備の種類と位置）"],
        "not_handled": ["安心・安全の感じ方", "暑さの緩和の量", "サインの内容"]},
    "group3": {
        "image_observed": ["中央の『賑わいの広場』（芝生でない）", "西と東の樹木の近くのベンチ（憩いの場）", "南のベンチとテーブル", "北のステージ", "西の『賑わいの広がり』の帯"],
        "json_text": ["中央にイベントなどに使える広い空間", "中央は必ずしも芝生である必要はない", "ベンチを増やす", "西と東の樹木の近くでベンチに座って休める場",
                      "南にベンチとテーブル", "北にステージ（中央と一体的に利用）", "西にも賑わいが広がる空間"],
        "researcher_interpretation": ["『芝生でなくてもよい』は芝生への反対ではない（not_required）", "休憩の場は東西の範囲つきの木の近くの席", "ステージと中央の一体利用は隣接・連結の関係"],
        "measurable_now": ["event_area（中央の範囲で切り出した M1 を含む）", "seats", "rest_seats", "東西の範囲つき rest_seats（v2 の地理的範囲）"],
        "needs_new_representation": ["テーブル（新しい種類）", "ステージ（新しい種類と中央との隣接・一体利用）", "西の帯の『賑わい』（用途の質）"],
        "not_handled": ["賑わいの程度", "交流の量", "原図の全座標・全台数"]},
    "group4": {
        "image_observed": ["中央の芝生（流動的な外形）", "芝生の縁の可動ベンチ", "散策できる通路", "周辺のイベント用テントのスペース", "東と西の自転車の経路"],
        "json_text": ["芝生を主役に", "中央に芝生広場、外形は流動的", "周囲に樹木・緑地と散策路", "可動式ベンチ", "周辺にテントのスペース", "東西に自転車の経路"],
        "researcher_interpretation": ["芝生の面積と形が主な関心", "ベンチは芝生の縁にあり、芝生の中心を占めない", "テントの場所は芝生の外のイベント面"],
        "measurable_now": ["lawn_area", "seats", "芝生の外のイベント面（event_area から芝生を除いた面積の代理。今回は記録だけ）"],
        "needs_new_representation": ["流動的な外形（曲線の形の候補）", "散策路（連結した通路の領域の追加）", "可動式（家具の属性）", "テント（新しい種類）", "自転車の経路（動線）",
                                     "『芝生の縁』という近接関係（区分4）"],
        "not_handled": ["緑の豊かさの感じ方", "重み・許容条件（原資料に無い）"]},
}

# ------------------------------------------------------------------ 3班・4班の構造化（本人役・評価側だけ）
def _w(wid, obj, region, use, relation=None, direction="+", condition=None, source=("json",), status="measurable_now", metric=None, note=None):
    return {"wish_id": wid, "object": obj, "region": region, "use": use, "relation": relation, "direction": direction, "condition": condition,
            "source": list(source), "evaluability": status, "metric": metric, "note": note}


STRUCTURED = {
    "group3": {
        "persona_limit": "班の合意案を1ペルソナとして扱う。班内の異なる意見・優先順位は分からない",
        "wishes": [
            _w("G3s1", "open_space", "中央", "event", source=("json", "image"), metric="event_area@geo:中央（M1）"),
            _w("G3s2", "lawn", "中央", "lawn", direction="not_required", source=("json",), status="measurable_now", metric=None,
               note="『必ずしも芝生である必要はない』＝不要（反対・減らす希望ではない）。効用に負の重みを置かない"),
            _w("G3s3", "bench", "site", "seating", source=("json",), metric="seats"),
            _w("G3s4", "bench", "西", "rest", relation="near:tree", source=("json", "image"), metric="rest_seats@geo:西"),
            _w("G3s5", "bench", "東", "rest", relation="near:tree", source=("json", "image"), metric="rest_seats@geo:東"),
            _w("G3s6", "bench+table", "南", "gathering", source=("json", "image"), status="needs_new_representation", metric="seats@geo:南（ベンチだけの代理。テーブルは未対応）"),
            _w("G3s7", "stage", "北", "event", relation="adjacent:中央の広場", source=("json", "image"), status="needs_new_representation"),
            _w("G3s8", "open_space", "西", "event", source=("json", "image"), status="needs_new_representation", note="『賑わいの広がり』。用途の質は表せない"),
        ]},
    "group4": {
        "persona_limit": "同上。重み・許容条件は原資料に無いので確定しない",
        "wishes": [
            _w("G4s1", "lawn", "中央", "lawn", source=("json", "image"), metric="lawn_area"),
            _w("G4s2", "lawn_shape", "中央", "lawn", relation="shape:fluid", source=("json", "image"), status="needs_new_representation",
               note="流動的な外形。形の候補 octagon は一般的な八角形で、流動的な外形の再現ではない"),
            _w("G4s3", "bench", "芝生の縁", "seating", relation="near:lawn_edge", source=("json", "image"), status="needs_new_representation",
               metric="seats（数だけの代理）", note="可動式の属性・芝生の縁の近接は未対応"),
            _w("G4s4", "path", "芝生の周囲", "walk", source=("json", "image"), status="needs_new_representation"),
            _w("G4s5", "tent_space", "周辺", "event", source=("json", "image"), status="needs_new_representation", note="芝生の外のイベント面の代理は記録だけ"),
            _w("G4s6", "bicycle_route", "東・西", "movement", source=("json", "image"), status="not_handled"),
        ]},
}

# ------------------------------------------------------------------ 評価側だけの模擬設定（二通り。支援側に渡さない）
PRIVATE_SETTINGS = {
    "PS_a": {"G3": {"weights": {"event_area": 0.4, "seats": 0.3, "rest_seats": 0.3},
                    "curves": {"event_area": {"type": "saturating", "target": 900.0}, "seats": {"type": "saturating", "target": 18},
                               "rest_seats": {"type": "saturating", "target": 12}}},
             "G4": {"weights": {"lawn_area": 0.7, "seats": 0.3},
                    "curves": {"lawn_area": {"type": "saturating", "target": 600.0}, "seats": {"type": "saturating", "target": 9}}}},
    "PS_b": {"G3": {"weights": {"event_area": 0.2, "seats": 0.6, "rest_seats": 0.2},
                    "curves": {"event_area": {"type": "saturating", "target": 600.0}, "seats": {"type": "saturating", "target": 27},
                               "rest_seats": {"type": "saturating", "target": 6}}},
             "G4": {"weights": {"lawn_area": 0.3, "seats": 0.7},
                    "curves": {"lawn_area": {"type": "saturating", "target": 300.0}, "seats": {"type": "saturating", "target": 21}}}},
    "_status": "研究者が置いた診断用の二通りの仮定。原資料の重み・許容条件ではない。支援側へは渡さない",
}


# ------------------------------------------------------------------ 実現例（構造化した希望 → 配置。生成・編集した範囲と手作業の範囲を分ける）
def realization(scene, group):
    """配置例を1つ作る。領域の形の切り替え＝編集操作（apply_edits）。ベンチの位置＝公開の置き場から規則で選ぶ（生成）か、研究者が手で置く（手作業）。"""
    st = scene.initial_state()
    ops, log = [], []
    hand = []
    slots = scene.spec["slots"]
    if group == "group3":
        ops.append({"op": "set_region_variant", "id": "R_lawn_c", "variant": "none"})   # 芝生なし（初期と同じ。不要＝芝生を足さない）
        west = sorted([s for s in slots if s["x"] < scene.W / 2 and 8.0 < s["z"] < 34.0], key=lambda s: s["z"])[:3]
        east = sorted([s for s in slots if s["x"] > scene.W / 2 and 8.0 < s["z"] < 34.0], key=lambda s: s["z"])[:3]
        for i, s in enumerate(west + east):
            ops.append({"op": "add_object", "type": "bench", "id": f"bench#{i + 1}", "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]})
        log.append({"wish": "G3s4・G3s5", "how": "generated", "rule": "公開の置き場（木の内側）から、西・東それぞれ中央の高さ帯（z 8〜34 m）の南から3つ"})
        hand += [{"id": "bench#7", "type": "bench", "x": 17.0, "z": 9.0, "yaw_deg": 0.0, "wish": "G3s6", "note": "南のベンチ（テーブルは未対応）。手作業"},
                 {"id": "bench#8", "type": "bench", "x": 25.0, "z": 9.0, "yaw_deg": 0.0, "wish": "G3s6", "note": "同上。手作業"}]
        unsupported = ["G3s6 のテーブル", "G3s7 ステージ（北・中央と一体）", "G3s8 西の賑わいの帯（用途の質）"]
    elif group == "group4":
        ops.append({"op": "set_region_variant", "id": "R_lawn_c", "variant": "octagon"})
        log.append({"wish": "G4s1・G4s2", "how": "edited", "rule": "形の候補 octagon（一般的な八角形。流動的な外形の再現ではない）"})
        hand += [{"id": f"bench#{i + 1}", "type": "bench", "x": x, "z": z, "yaw_deg": y, "wish": "G4s3", "note": "八角形の芝生の縁の外側に手作業で置いた"}
                 for i, (x, z, y) in enumerate(((21.5, 5.9, 180.0), (21.5, 35.1, 0.0), (6.9, 20.5, 270.0), (36.1, 20.5, 90.0)))]
        unsupported = ["G4s2 流動的な外形", "G4s3 可動式・芝生の縁の近接関係", "G4s4 散策路", "G4s5 テントのスペース", "G4s6 自転車の経路"]
    else:
        raise ValueError(group)
    st2, alog = SW.apply_edits(scene, st, ops)
    for h in hand:
        st2.objects[h["id"]] = {k: h[k] for k in ("id", "type", "x", "z", "yaw_deg")}
    f = scene.features(st2)
    f.pop("_masks", None)
    chk = scene.object_checks(st2)
    return {"group": group, "version": SAKAI_VERSION, "ops_generated_or_edited": ops, "apply_log": alog, "how": log, "hand_placed": hand,
            "unsupported": unsupported, "state": st2.to_json(),
            "features": {k: f[k] for k in ("lawn_area", "event_area", "seats", "rest_seats", "bench_count")},
            "benches": {k: {"available": c["available"], "near_tree": c["near_tree"], "reasons": c["reasons"]} for k, c in chk.items()},
            "geometry_violations": f["geometry_violations"]}


def structured_copy():
    return copy.deepcopy(STRUCTURED)
