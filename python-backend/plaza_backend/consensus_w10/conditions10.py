"""達成条件の正規化と、未達の数え方（pw-conditions-v2、開発版・未採用）。v9 の conditions9 の鍵に、単位・測定量・適用条件を足す。

選択の鍵の 2 段目は未達の達成条件の数である。each は記録ごとに数え（v7・v9 と同じ）、dedup は、同じ人物・同じ評価時点で意味上同等の達成条件を 1 件に数える。
同等とするのは、正規化した鍵が全て一致する条件だけである:
    （比較演算子, 人物, 測定量, 項目, 範囲の鍵, 単位の類, 閾値, 参照案, 適用条件）
  測定量   … count（席・台の数）／area（面積）／gathering（最大のまとまりの席数）
  単位の類 … 席・人は seat（座席は 1 人 1 席で数えている）、台は bench、m² は m2
  適用条件 … None（全ての候補）／("target_moved", 物体 ID)（対象を移動する候補だけ）
元の記録（種類・出所・発話 ID・有効期間）は残す。変わるのは数え方だけで、条件の一覧（conditions）には全ての記録が載る。
統合しないもの: 別人の条件、別の対象・項目、別の範囲（全域と南、中央と全域）、単なる包含関係（12 席以上と 9 席以上）、参照案の違う相対的な条件、単位の類が違う条件、
    適用条件の違う条件（無条件の希望と「移すなら」の条件付きの希望）、鍵を作らない条件（個別の物体の依頼など。1 件ずつ数える）。
v9 の鍵（6 要素）で同等だった条件は、v10 の鍵でも同等になる（測定量・単位の類・適用条件は、v9 が扱った条件では同じ値になる）。
"""
from ..consensus_w2 import wishset2 as W2
from ..consensus_w9 import conditions9 as CD9

CONDITIONS10_VERSION = "pw-conditions-v2"
UNIT_CLASS = {"席": "seat", "人": "seat", "台": "bench", "m2": "m2", "m²": "m2", "㎡": "m2"}
ITEM_UNIT = {"seats": "seat", "rest_seats": "seat", "bench_count": "bench", "lawn_area": "m2", "event_area": "m2"}
ITEM_MEASURE = {"seats": "count", "rest_seats": "count", "bench_count": "count", "lawn_area": "area", "event_area": "area"}


def _unit_class(item, unit=None):
    if unit in UNIT_CLASS:
        return UNIT_CLASS[unit]
    if item and item.startswith("surf_"):
        return "m2"
    return ITEM_UNIT.get(item)


def _measure(item):
    if item and item.startswith("surf_"):
        return "area"
    return ITEM_MEASURE.get(item, "count")


def key10(key9, item, unit=None, measure=None, applies_when=None):
    """v9 の鍵（演算子, 人物, 項目, 範囲の鍵, 閾値, 参照案）を、v10 の鍵にする。"""
    if key9 is None:
        return None
    op, p, it, sk, th, ref = key9
    return (op, p, measure or _measure(item), it, sk, _unit_class(item, unit), th, ref, applies_when)


def conditions_of(row, op_goals, levels, base_id, extra=()):
    """採点の 1 行（候補）について、達成条件の一覧を作る（v9 と同じ一覧に、v10 の鍵 key10 を足す）。"""
    out = CD9.conditions_of(row, op_goals, levels, base_id, ())
    n_og = len(op_goals or [])
    for i, c in enumerate(out):
        if i < n_og:
            g = op_goals[i]
            unit = (g.get("quantity") or {}).get("unit")
        else:
            lv = levels[i - n_og]
            unit = (lv.get("level") or {}).get("unit")
        c["key9"] = c["key"]
        c["key"] = key10(c["key9"], c.get("item"), unit)
    out.extend(extra or [])
    return out


def count_unmet(conds):
    """未達の数え方（each／dedup）と、v9 の鍵で数えた時の値（照合用）。met が False の条件だけを数える。適用対象外（met=None）と判定不能（skipped）は数えない。"""
    unmet = [c for c in conds if c.get("met") is False]
    keyed, keyed9 = {}, {}
    for c in unmet:
        if c.get("key") is not None:
            keyed.setdefault(tuple(c["key"]), []).append(c)
        k9 = c.get("key9", c.get("key"))
        if k9 is not None:
            keyed9.setdefault(tuple(k9), []).append(c)
    n_nokey = sum(1 for c in unmet if c.get("key") is None)
    n_nokey9 = sum(1 for c in unmet if c.get("key9", c.get("key")) is None)
    dups = [{"key": [list(x) if isinstance(x, tuple) else x for x in k], "n_records": len(v), "sources": [f"{c['source']}:{c.get('ev_id')}" for c in v],
             "utterance_ids": sorted({c.get("utterance_id") for c in v if c.get("utterance_id")})} for k, v in keyed.items() if len(v) > 1]
    return {"each": len(unmet), "dedup": len(keyed) + n_nokey, "dedup_v9_key": len(keyed9) + n_nokey9, "duplicates": dups,
            "n_not_applicable": sum(1 for c in conds if c.get("applies") is False), "n_skipped": sum(1 for c in conds if c.get("skipped"))}
