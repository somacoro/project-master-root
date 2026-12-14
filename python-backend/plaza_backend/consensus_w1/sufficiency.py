"""明示された十分性の保持と暫定の満足度規則（pw-suff-v1-dev、研究者が設定した暫定仮説。採用していない）。

意味の区別（依頼 §5）:
  「座席を重視する」               … 本人内の優先関係（importance_comparison。consensus_w の重み仮説を更新する）
  「今の座席数で十分」             … 基準案の現在量に対する十分性の証拠（sufficiency。ここで扱う）
  「座席を減らしても芝生を残したい」… 条件付きの譲歩（conditional_concession。重みにしない）
  「今回はこの案でよい」           … その案への受容（acceptance）

十分性の記録: 人物・対象の評価項目・基準案ID・基準案での公開の特徴量の値（base_value）・原文の根拠の範囲・適用範囲。
推定しないこと: 基準量未満でも受容する／その項目は永久に不要／絶対的な上限／正確な満足曲線。いずれも記録に書かない。

暫定の満足度規則 suff-cap-v1（重要度を下げる処理とは別）:
  s'_k(x) = s_k(min(f_k(x), b_k)) + γ · (s_k(f_k(x)) − s_k(min(f_k(x), b_k)))     b_k = 基準案での値、γ = 0（既定）
  - 基準量までは元の正規化 s_k と同じ（基準量を下回る案は従来どおり不利。「未満でも受容」を仮定しない）
  - 基準量を超える分の追加利益だけを γ 倍に弱める（γ=0 で頭打ち）。重み w_k は変えない
対照（採用しない）: 重要度を下げる処理 suff-as-weight-drop … w_k を ρ 倍（ρ=0.5）にして再正規化。基準量未満の減少の不利も弱まる点が違う。
評価側の非公開の飽和点は使わない（b_k は支援側が見られる基準案の公開の特徴量だけ）。
"""
import re

from . import SUFF_VERSION
from ..consensus_w import evidence as EV

SETTINGS = {"version": SUFF_VERSION, "rule": "suff-cap-v1", "gamma": 0.0, "contrast_rule": "suff-as-weight-drop", "contrast_rho": 0.5,
            "status": "研究者が設定した暫定仮説（未採用）。v0 の比較結果・確認条件は変えない"}
PATTERNS = [
    ("S1", r"(?P<T>[^、。]+?)(?:は|が|も)?(?:今の|現在の|この案の|いまの)(?:数|量|広さ|まま|ぐらい|くらい)?で(?:もう)?(?:十分|足り)"),
    ("S2", r"(?P<T>[^、。]+?)(?:は|が|も)?もう(?:十分|足りて)"),
]
NOT_INFERRED = ["acceptable_below_base", "permanently_unneeded", "absolute_upper_limit", "exact_satisfaction_curve"]


def extract(text, person, utterance_id, base_proposal_id, base_features):
    """十分性の発話だけを取り出す（限定日本語の規則。consensus_w の抽出器とは別の小規模な規則）。"""
    out = []
    for s in [x for x in re.split(r"(?<=。)", text) if x.strip()]:
        for rule, rx in PATTERNS:
            m = re.search(rx, s)
            if not m:
                continue
            its = sorted({h["item"] for h in EV.find_items(m.group("T"))})
            if len(its) != 1:
                out.append({"kind": "clarification", "span": s.strip("。 "), "rule": rule + "-unresolved", "person": person,
                            "utterance_id": utterance_id, "base_proposal_id": base_proposal_id,
                            "reason": "十分性の対象を評価項目に一意に対応づけられない", "candidates": its})
                break
            it = its[0]
            out.append({"kind": "sufficiency", "span": s.strip("。 "), "rule": rule, "person": person, "utterance_id": utterance_id,
                        "target": {"item": it}, "base_proposal_id": base_proposal_id, "base_value": base_features[it],
                        "scope": "relative_to_base_proposal", "not_inferred": list(NOT_INFERRED), "extractor": SUFF_VERSION,
                        "note": "基準案の現在量で足りているという表明。未満でも受容・永久に不要・絶対上限・正確な満足曲線は推定しない"})
            break
    return out


def s_capped(s_fn, value, base_value, gamma):
    """s_fn: 物理量 → 元の s（clip つき正規化）。基準量までは元の s、超える分は γ 倍。"""
    lo_part = s_fn(min(value, base_value))
    return lo_part + gamma * (s_fn(value) - lo_part)


def weight_drop(weights, item, rho):
    """対照: 重要度を下げる処理（採用しない）。w_item を ρ 倍して再正規化。"""
    w = dict(weights)
    if item in w:
        w[item] *= rho
    z = sum(w.values())
    return {k: v / z for k, v in w.items()}
