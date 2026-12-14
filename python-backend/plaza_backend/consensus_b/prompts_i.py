"""解釈器 I のプロンプトの局所修正（llm-role-prompts-i-dev-v2.4a、2026-12-07）。未送信・未採用。

段階Aの凍結版 consensus_pub.prompts.I_INTERPRETER_V1（設計 v3 の prompts_sha256["I"]）は変更しない。この版は、その本文から
決まった3か所だけを置き換えて作る（置き換え元が見つからなければ例外。凍結版が変わったら気づけるようにする）。

確認したことと原因候補（段階A A1 の保存応答とプロンプト本文の照合。v2_4 結果 §4.1〜4.2。2026-12-08 に説明だけ訂正）:
  生の応答ですでに誤りを確認した（境界・スキーマ検証・記録は該当値を変えていない）。以下の指示文の定義不足は原因候補で、
  この修正版の実LLMでの効果は未検証である（送信していない）。
  1. 上下限の向き（3項目・2種類の発話）: 帯の意味（その記録が満たされる範囲）が I への説明に無い。add_hard_limit では、発話が述べる
     「嫌な範囲」の外側を帯にする必要があるのに、規則「否定の言い方を補集合の範囲へ読み替えない」は、絶対の否定にもそのまま掛かるように
     読める。保存応答（d4 B-in-1、未対応）の理由文は、I が帯を「禁止する範囲」と読んでいたことと整合する。
  2. 整列の軸（1項目）: aligned の axis="line_x"|"line_z" が、どちらの座標がそろうかの説明なしに並んでいるだけ。座標の説明
     （x=東）と並べると「東西の列＝x 方向の線＝line_x」と読める。コード（relations2.measure）では line_x は x のばらつき＝x 一定＝南北の列。

修正（最小。スキーマ・検証・幾何・状態の規則は変えない）:
  (a) 否定の規則を、絶対の無い否定（希望・不可条件へ読み替えない。従来どおり）と、絶対の否定（add_hard_limit。帯は守るべき範囲）に分ける。
  (b) 帯の意味を1行で定める。
  (c) aligned・mirror_group の axis の定義（どちらの座標がそろうか、列の方向と物体の向きは別）を足す。
  (d) 例を3つ足す。段階Aの A1 の発話・v2.4 の対照表現（contrast_items）と同じ言い回しは使わない。
"""
from ..consensus_pub import prompts as PR_A
from . import I_PROMPT_DEV_VERSION

OLD_NEG_RULE = "- 否定の言い方（〜は嫌、〜しないで）を補集合の範囲へ読み替えない。明示の「絶対に〜は嫌」だけを add_hard_limit にする。\n"
NEW_NEG_RULE = (
    "- 「絶対」の無い否定の言い方（〜は嫌、〜しないで）を、補集合の範囲の希望（add_wish）や不可条件へ読み替えない。\n"
    "- 明示の「絶対に〜は嫌」「絶対に〜しないで」だけを add_hard_limit にする。その帯には、本人が嫌と言った範囲ではなく、その外側"
    "（守らなければならない範囲）を書く。境界の値は帯の端に書く（帯は端の値を含む。「未満」と「以下」のような端を含むかどうかの違いは帯では"
    "表せない）。\n"
)

BAND_MEANING = (
    "帯の意味: 帯は、その記録が満たされる値の範囲。add_wish は望む範囲、add_accept_cond は受け入れられる範囲、add_hard_limit は"
    "守らなければならない範囲（嫌と言われた範囲の外側）。"
)
AXIS_DEFINITION = (
    "整列 aligned の axis: line_x は x 座標がそろう（x がほぼ一定）＝南北に伸びる列（縦の列）。line_z は z 座標がそろう（z がほぼ一定）"
    "＝東西に伸びる列（横の列）。null はどちらの向きでもよい一列。列の方向と物体の向き（yaw）は別で、向きは orientation・"
    "same_orientation で表す。spread_m は、そろえる座標のばらつき。\n"
    "鏡映 mirror_group の axis: line_x は南北の線（x=value）について東西（左右）対称、line_z は東西の線（z=value）について南北（上下）対称。"
)

DEV_EXAMPLES = (
    "例6 発言「ベンチ3と木2の距離が6mを超えるのは絶対に嫌」→ {\"status\":\"ok\",\"ops\":[{\"op\":\"add_hard_limit\",\"payload\":{\"components\":"
    "[{\"rel\":{\"type\":\"distance\",\"subject\":{\"kind\":\"object\",\"id\":\"bench#3\"},\"reference\":{\"kind\":\"object\",\"id\":\"T2\"}},"
    "\"bands\":{\"distance_m\":{\"lo\":null,\"hi\":6,\"unit\":\"m\",\"source\":\"stated\"}}}],\"scope\":{\"status\":\"stated\","
    "\"objects\":[\"bench#3\"]},\"durability\":\"task\"}}],\"clarification\":null,\"unsupported\":null}（嫌なのは6m超なので、守る範囲は6m以下）\n"
    "例7 発言「ベンチ2を木1に1.5mより近づけるのは絶対にやめて」→ add_hard_limit で distance_m は {\"lo\":1.5,\"hi\":null}"
    "（嫌なのは1.5m未満なので、守る範囲は1.5m以上）\n"
    "例8 発言「ベンチ1とベンチ3を南北にまっすぐ並べたい」→ add_wish で {\"rel\":{\"type\":\"aligned\",\"members\":[{\"kind\":\"object\","
    "\"id\":\"bench#1\"},{\"kind\":\"object\",\"id\":\"bench#3\"}],\"axis\":\"line_x\"},\"bands\":{\"spread_m\":{\"lo\":null,\"hi\":0.25,"
    "\"unit\":\"m\",\"source\":\"system_criterion\"}}}（南北の列は x がそろうので line_x）"
)


def _replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f"frozen stage A prompt changed: expected exactly one occurrence of {old[:40]!r}")
    return text.replace(old, new)


def build_i_prompt_dev():
    """凍結版 I_INTERPRETER_V1 から、否定の規則の置き換えと、スキーマ説明・例の後への追記だけで作る。"""
    base = PR_A.I_INTERPRETER_V1
    out = _replace_once(base, OLD_NEG_RULE, NEW_NEG_RULE)
    anchor = PR_A.I_EXAMPLES + "\n"
    out = _replace_once(out, anchor, anchor + DEV_EXAMPLES + "\n" + BAND_MEANING + "\n" + AXIS_DEFINITION + "\n")
    return out


I_INTERPRETER_DEV = build_i_prompt_dev()
PROMPTS_DEV = {"I": I_INTERPRETER_DEV}
VERSION = I_PROMPT_DEV_VERSION
CHANGES = [
    {"where": "規則（否定）", "kind": "replace", "old": OLD_NEG_RULE.strip(), "new": NEW_NEG_RULE.strip(), "cause": "bound_inversion"},
    {"where": "スキーマ説明の後", "kind": "append", "text": BAND_MEANING, "cause": "bound_inversion"},
    {"where": "スキーマ説明の後", "kind": "append", "text": AXIS_DEFINITION, "cause": "axis_confusion"},
    {"where": "例の後", "kind": "append", "text": DEV_EXAMPLES, "cause": "both"},
]
