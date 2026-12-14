"""推定から独立した評価（pw-eval-v0、評価側だけ）。支援側（evidence・wishset・weights・select・candidates）はこのモジュールを読まない。

① 選好推定: 更新に使っていない保持ペアで、模擬ペルソナが選ぶ側を予測する。模擬の真の選好（重みと本人の満足曲線）は事前に固定し、
   推定と独立に置く。結果は 正解・誤り・同点・保留・評価不能 の5区分。推定効用が高いことだけを成功としない。
② 共有配置への効果: 本人が優先した特徴量の物理的な変化、他者の満たされていた公開希望の維持、両者が同じ次案で成り立つか。
   推定効用・独立評価（模擬の真の効用）・実際の幾何（特徴量）を別の欄にする。
③ 自然対話と受容（将来の実LLM）: ここでは欄の定義だけ（明示反応・私的条件の充足・達成・残る希望・理想差・ラウンド）。
"""
from . import EVAL_VERSION

RULES = {
    "version": EVAL_VERSION,
    "prediction": "予測 = 期待重みでの効用差 ΔÛ の符号（|ΔÛ| ≤ 1e-9 は同点）。順序だけの方式は順序と整合する全仮説で符号が同じときだけ決め、"
                  "それ以外は保留",
    "truth": "真の選択 = 模擬の真の効用差 ΔU* の符号。|ΔU*| < truth_margin（0.005）の組は評価不能（真の差が小さい）",
    "truth_margin": 0.005,
    "pred_eps": 1e-9,
    "outcomes": ["correct", "wrong", "tie", "hold", "unevaluable"],
    "layout_effect": "改善 = 特徴量の値が直前の案より大きい（格子1セル 0.25 m² / 座席は1席を最小単位）。維持 = 直前の案の値を下回らない",
    "dialogue_fields_future": ["explicit_reactions", "private_conditions_met", "achievement", "remaining_wishes", "ideal_difference", "rounds"],
}


def true_curve(v, spec):
    if spec["type"] == "saturating":
        return min(1.0, max(0.0, v / spec["target"]))
    if spec["type"] == "linear":
        return min(1.0, max(0.0, (v - spec["lo"]) / (spec["hi"] - spec["lo"])))
    raise ValueError(spec)


def true_utility(features, truth):
    return sum(w * true_curve(features[k], truth["curves"][k]) for k, w in truth["weights"].items())


def classify(pred_d, true_d, margin=RULES["truth_margin"], eps=RULES["pred_eps"], hold=False):
    if abs(true_d) < margin:
        return "unevaluable"
    if hold:
        return "hold"
    if abs(pred_d) <= eps:
        return "tie"
    return "correct" if (pred_d > 0) == (true_d > 0) else "wrong"


def layout_effect(prev_feats, next_feats, prioritized_item, other_items):
    """本人が優先した特徴量の変化と、他者の公開希望の項目の維持（直前の案に対して）。"""
    d = next_feats[prioritized_item] - prev_feats[prioritized_item]
    keep = {k: next_feats[k] >= prev_feats[k] for k in other_items}
    return {"prioritized_item": prioritized_item, "prev": prev_feats[prioritized_item], "next": next_feats[prioritized_item],
            "delta": round(d, 4), "improved": d > 0, "others_maintained": keep, "all_others_maintained": all(keep.values()),
            "both_in_same_proposal": d > 0 and all(keep.values())}


def audit_text(text, markers):
    return sorted({m for m in markers if m and m in text})
