"""達成条件の正規化と、未達の数え方（pw-conditions-v1、開発版・未採用）。

選択の鍵の 2 段目は未達の達成条件の数である。v7 は、今回の操作目標と、継続的な水準（最低水準・維持の下限）を記録ごとに独立に数えた（each）。
同じ人物の同じ要求が、継続的な最低水準と今回の操作目標の両方に記録されると（「全体で 12 席以上」）、1 つの要求が 2 件の未達になる。
dedup は、同じ人物・同じ評価時点で、意味上同等の達成条件を 1 つとして数える。同等とするのは、正規化した鍵
    （比較演算子, 人物, 項目, 範囲の鍵, 閾値, 参照案）
が一致する条件だけである。記録の種類・出所・有効期間は記録に残す（消さない・統合しない）。数え方だけが変わる。
統合しないもの: 別人の条件、対象や範囲の違う条件、包含関係にあるだけの条件（全域と南など）、参照案の違う相対的な条件、
    鍵を作らない条件（個別の物体の依頼、復元、範囲ごとの数量など。独立した操作要件として 1 件ずつ数える）。
"""
from ..consensus_w2 import wishset2 as W2

CONDITIONS9_VERSION = "pw-conditions-v1"
EPS = 1e-9


def _num(v):
    return None if v is None else round(float(v), 6)


def goal_key(goal, status, base_id):
    """今回の操作目標 1 件の鍵。作れない時は None。goal は記録（target・goal_type・direction・quantity）、status は候補での判定（base_value を含む）。"""
    if "met" not in status:
        return None
    t = goal.get("target") or {}
    item, sk, p = t.get("item"), W2.scope_key(t.get("scope")), goal.get("person")
    gt, d = goal.get("goal_type", "direction"), goal.get("direction")
    if gt == "quantity":
        q = goal.get("quantity") or {}
        n, unit, mode = q.get("value"), q.get("unit"), q.get("mode")
        if mode == "total":
            if d == "maintain" or unit == "台":
                return ("eq", p, item, sk, _num(n), None)
            return ("le" if d == "-" else "ge", p, item, sk, _num(n), None)
        if mode == "delta" and status.get("base_value") is not None:
            b = status["base_value"]
            return ("le", p, item, sk, _num(b - n), base_id) if d == "-" else ("ge", p, item, sk, _num(b + n), base_id)
        return None
    if gt == "direction" and status.get("base_value") is not None:
        b = status["base_value"]
        op = {"+": "gt", "-": "lt"}.get(d, "ge")
        return (op, p, item, sk, _num(b), base_id)
    return None


def level_key(level):
    t = level.get("target") or {}
    lv = level.get("level") or {}
    ref = lv.get("base_proposal_id") if lv.get("bound") == "floor_current" else None
    return ("ge", level.get("person"), t.get("item"), W2.scope_key(t.get("scope")), _num(lv.get("value")), ref)


def conditions_of(row, op_goals, levels, base_id, extra=()):
    """採点の 1 行（候補）について、達成条件の一覧を作る。row は score7 の行（op_goals・levels の判定つき）。extra は他のモジュールの条件（鍵・判定つき）。"""
    out = []
    for g, s in zip(op_goals or [], row.get("op_goals") or []):
        out.append({"source": "op_goal", "record_kind": g.get("goal_type", "direction"), "ev_id": g.get("ev_id"), "person": g.get("person"), "utterance_id": g.get("utterance_id"),
                    "valid": "this_turn", "item": (g.get("target") or {}).get("item"), "scope_key": W2.scope_key((g.get("target") or {}).get("scope")),
                    "key": goal_key(g, s, base_id), "met": s.get("met"), "skipped": s.get("skipped"), "value": s.get("value")})
    for lv, s in zip(levels or [], row.get("levels") or []):
        out.append({"source": "level", "record_kind": (lv.get("level") or {}).get("bound"), "ev_id": lv.get("ev_id"), "person": lv.get("person"), "utterance_id": lv.get("utterance_id"),
                    "valid": "persistent", "item": (lv.get("target") or {}).get("item"), "scope_key": W2.scope_key((lv.get("target") or {}).get("scope")),
                    "key": level_key(lv) if "met" in s else None, "met": s.get("met"), "skipped": s.get("skipped"), "value": s.get("value"),
                    "shortage": (max(0.0, (lv["level"]["value"] - s["value"])) if s.get("value") is not None else None)})
    out.extend(extra or [])
    return out


def count_unmet(conds):
    """未達の数え方の両方を返す。each＝未達の条件の数。dedup＝鍵のある未達は鍵ごとに 1 つ、鍵のない未達は 1 件ずつ。"""
    unmet = [c for c in conds if c.get("met") is False]
    keyed = {}
    for c in unmet:
        if c.get("key") is not None:
            keyed.setdefault(tuple(c["key"]), []).append(c)
    n_nokey = sum(1 for c in unmet if c.get("key") is None)
    dups = [{"key": list(k), "n_records": len(v), "sources": [f"{c['source']}:{c.get('ev_id')}" for c in v], "utterance_ids": sorted({c.get("utterance_id") for c in v if c.get("utterance_id")})}
            for k, v in keyed.items() if len(v) > 1]
    return {"each": len(unmet), "dedup": len(keyed) + n_nokey, "duplicates": dups}
