"""復元の読み分けを扱う採点と、実効設定の記録（pw-select-restore-aspect-v1、開発版）。効用・集約・同点規則は v3 の score3 をそのまま使う。

復元の操作目標（goal_type=restore）の判定:
  level_met … 項目の値が基準案の水準に戻ったか（v3 と同じ。場所・形は問わない）
  shape_met … 基準案から形の変わった領域が、基準案での形の候補に戻ったか（特定できない時は None）
  数える方（counted）:
    restore_aspect=level                         → level
    restore_aspect=shape_location                → shape（特定できない時は数えずに保留＝skipped）
    restore_aspect=unspecified（「元に戻して」） → 設定 restore_reading で決める。"level"（既定。v3 と同じ）か "shape_if_identifiable"（特定できる時は形）
  どちらの読みでも level_met・shape_met の両方を記録する（数えなかった方も結果に残す）。
実効設定（effective_settings）: 各選択処理へ実際に渡った設定を戻り値に入れる（同点規則・集約・編集費用・丸め・操作目標の許容差・復元の読み・
  十分性の規則と γ・候補数・人物ごとの重みの方式と未確定の扱い）。事前に宣言した設定との一致は呼び出し側で照合する（check_declared）。
"""
from ..consensus_w.scene_w import State
from ..consensus_w3 import select3 as S3
from . import SELECT4_VERSION

SETTINGS4 = dict(S3.SETTINGS, select4_version=SELECT4_VERSION, restore_reading="level")
DECLARABLE = ("tie_rule", "restore_reading", "lambda_edit", "tie_round", "op_goal_eps", "parent_rule", "suff_rule", "suff_gamma")


def goal_status4(ev, g, cand, base, eps, restore_reading="level"):
    r = S3.goal_status(ev, g, cand, base, eps)
    if g.get("goal_type") != "restore":
        return r
    aspect = g.get("restore_aspect") or "unspecified"
    shape = None
    if g.get("shape_usable") and g.get("shape_target"):
        st = State.from_json(cand["state"])
        shape = all(st.regions[rid].get("variant") == v for rid, v in g["shape_target"].items() if rid in st.regions)
    r = dict(r, restore_aspect=aspect, restore_reading=restore_reading, level_met=r.get("met"), shape_met=shape, shape_target=g.get("shape_target"),
             shape_hold_reason=g.get("shape_hold_reason"))
    if aspect == "shape_location" or (aspect == "unspecified" and restore_reading == "shape_if_identifiable"):
        if shape is None:
            if aspect == "shape_location":
                r.pop("met", None)
                return dict(r, counted=None, skipped=f"形・場所の復元を特定できない（{g.get('shape_hold_reason')}）。保留")
            return dict(r, counted="level", note="形・場所の復元は特定できないので保留し、水準の復元だけを数えた")
        return dict(r, met=bool(shape), counted="shape")
    return dict(r, counted="level") if "met" in r else r


def score4(ev, cands, pms, op_goals=None, base=None, settings=None, gamma=0.0):
    st = dict(SETTINGS4, **(settings or {}))
    r = S3.score3(ev, cands, pms, None, base, {k: v for k, v in st.items() if k in S3.SETTINGS}, gamma)
    if not r["rows"]:
        return dict(r, effective_settings=effective(st, pms, 0, gamma, op_goals))
    by_c = {c["cand_id"]: c for c in cands}
    for row in r["rows"]:
        og = [goal_status4(ev, g, by_c[row["cand_id"]], base, st["op_goal_eps"], st["restore_reading"]) for g in (op_goals or [])]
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
            "effective_settings": effective(st, pms, len(cands), gamma, op_goals)}


def effective(st, pms, n_cands, gamma, op_goals=None):
    """この選択処理へ実際に渡った設定。"""
    return {"select_version": st.get("version"), "select4_version": st.get("select4_version"), "tie_rule": st.get("tie_rule"), "restore_reading": st.get("restore_reading"),
            "aggregation": st.get("aggregation"), "lambda_edit": st.get("lambda_edit"), "tie_round": st.get("tie_round"), "op_goal_eps": st.get("op_goal_eps"),
            "parent_rule": st.get("parent_rule"), "suff_rule": st.get("suff_rule"), "suff_gamma": gamma, "n_candidates": n_cands,
            "persons": {p: {"weight_mode": m.get("mode"), "unresolved_policy": m.get("policy"), "weights": dict(m.get("weights") or {})} for p, m in sorted(pms.items())},
            "n_op_goals": len(op_goals or [])}


def effective_from_score3(r, pms, n_cands, gamma=0.0, op_goals=None):
    """v3 の score3 の戻り値（settings を含む）から、同じ形の実効設定を作る（v3 の経路をそのまま使う比較のため）。"""
    return effective(dict(r["settings"], select4_version=None, restore_reading="level（v3 の判定）"), pms, n_cands, gamma, op_goals)


def check_declared(declared, eff):
    """事前に宣言した設定と、実際に渡った設定の照合。戻り値: 一致しない鍵 → (宣言, 実際)。"""
    return {k: {"declared": declared[k], "effective": eff.get(k)} for k in declared if k in DECLARABLE and eff.get(k) != declared[k]}
