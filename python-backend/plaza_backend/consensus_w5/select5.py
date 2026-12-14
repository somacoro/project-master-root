"""削減の数量つき操作目標を扱う採点（pw-select-quantity-direction-v1、開発版）。効用・集約・同点規則・復元の読み分けは v3・v4 のまま。

v3・v4 の数量つきの操作目標は追加だけを判定していた（delta: 値の増分 ≥ n）。v5 は向きを持つ:
  delta・+ … 値の増分 ≥ n（v3 と同じ）      delta・− … 値の減少分 ≥ n
  total     … 台数は一致、席・人は「n 以上」（v3 と同じ）。向きが − の席・人は「n 以下」
  total・維持（「今の n のまま」）… 値が n ちょうど（単位によらない）
  範囲ごと（per_scope_each）は追加だけ（v3 と同じ。削減は変換の段で保留にしている）
"""
from ..consensus_w3 import select3 as S3
from ..consensus_w4 import select4 as S4
from . import SELECT5_VERSION

SETTINGS5 = dict(S4.SETTINGS4, select5_version=SELECT5_VERSION)


def goal_status5(ev, g, cand, base, eps, restore_reading="level"):
    q = g.get("quantity") or {}
    d = g.get("direction")
    if g.get("goal_type") == "quantity" and g.get("usable", True) and ((d == "-" and q.get("mode") in ("delta", "total")) or (d == "maintain" and q.get("mode") == "total")):
        t = g["target"]
        it, sc = t["item"], t.get("scope")
        rec = {"ev_id": g.get("ev_id"), "person": g.get("person"), "item": it, "scope": (sc or {}).get("label") or (sc or {}).get("region_ids"), "goal_type": "quantity", "direction": d}
        vc, vb = ev.value(cand, it, sc), ev.value(base, it, sc)
        if vc is None or vb is None:
            return dict(rec, skipped="scope unresolved")
        n = q["value"]
        if d == "maintain":
            met = abs(vc - n) <= eps
        else:
            met = (vb - vc >= n - eps) if q["mode"] == "delta" else ((abs(vc - n) <= eps) if q["unit"] == "台" else (vc <= n + eps))
        return dict(rec, mode=q["mode"], quantity=n, unit=q["unit"], value=vc, base_value=vb, met=met)
    return S4.goal_status4(ev, g, cand, base, eps, restore_reading)


def score5(ev, cands, pms, op_goals=None, base=None, settings=None, gamma=0.0):
    st = dict(SETTINGS5, **(settings or {}))
    r = S3.score3(ev, cands, pms, None, base, {k: v for k, v in st.items() if k in S3.SETTINGS}, gamma)
    if not r["rows"]:
        return dict(r, effective_settings=dict(S4.effective(st, pms, 0, gamma, op_goals), select5_version=SELECT5_VERSION))
    by_c = {c["cand_id"]: c for c in cands}
    for row in r["rows"]:
        og = [goal_status5(ev, g, by_c[row["cand_id"]], base, st["op_goal_eps"], st["restore_reading"]) for g in (op_goals or [])]
        row["op_goals"] = og
        row["op_unmet"] = sum(1 for g in og if "met" in g and not g["met"])
    rows = r["rows"]
    head = lambda x: (x["geom"] > 0, x["op_unmet"], x["total"])  # noqa: E731
    legacy = sorted(rows, key=lambda x: head(x) + (x["n_edits"], x["order"]))
    ruled = sorted(rows, key=lambda x: head(x) + (x["n_edits"],) + x["tie_key"])
    use = ruled if st.get("tie_rule") == "tie-public-change-v1" else legacy
    for i, x in enumerate(use):
        x["rank"] = i + 1
    b = use[0]
    ties = [x["cand_id"] for x in use if head(x) == head(b)]
    return {"rows": use, "chosen": b["cand_id"], "chosen_legacy": legacy[0]["cand_id"], "chosen_tie_rule": ruled[0]["cand_id"], "ties": ties, "n_ties": len(ties),
            "tie_rule_changed_choice": legacy[0]["cand_id"] != ruled[0]["cand_id"], "by_id": {x["cand_id"]: x for x in use},
            "rank": {x["cand_id"]: x["rank"] for x in use}, "persons": r["persons"], "settings": st,
            "effective_settings": dict(S4.effective(st, pms, len(cands), gamma, op_goals), select5_version=SELECT5_VERSION)}
