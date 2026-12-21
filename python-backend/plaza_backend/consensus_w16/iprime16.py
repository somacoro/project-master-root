"""I′ v16（pw-iprime-v16、開発版・未採用。実LLM の抽出性能は未確認）。iprime15 を土台に、実際に送る指示文だけを直す（iprime15 は変えない）。

v15 の指示文（SYSTEM_PROMPT15）は出力の形を JSON の例 1 行で示すだけで、次の欄の型と意味を本文で定めていなかった（コードの OUTPUT_SCHEMA15 にはあるが、送信本文には入らない）:
  change_marker（真偽値の意味）・quantity の value（何の数か）・proposal_ref と restore の欄の中身（反応の対象の案のラベル）・concession の欄・scope の labels の型
また「1つの発話に受容と修正の依頼…は別々の evidence」という規則だけでは、案の一部だけをよいと述べた表明を案全体の受容（acceptance）にしてよいかが決まらなかった。

  PROMPT16_EDITS … 置き換えの表（一般の欄の定義だけ。診断の 60 発話の原文・期待・評価側の情報は入れない）
  SYSTEM_PROMPT16 … SYSTEM_PROMPT15 に PROMPT16_EDITS を当てた指示文
入力（payload）の作り方・検査・解析・解釈は iprime15 のまま（build_user_payload15・check_payload15・parse15・interpret_utterance15）。
"""
from ..consensus_w15 import iprime15 as IP15

IPRIME16_VERSION = "pw-iprime-v16"

FIELD_BLOCK16 = (
    "欄の型と意味（出力の各欄。値はこの型だけ）:\n"
    "- type: 上の種類の名前（文字列）。span: 文字列。item: available_items の key（文字列）か null。object_text・object_id_text・condition_text・topic: 文字列か null。\n"
    "- scope: {\"type\": \"none\"|\"site\"|\"label\"|\"multi\"|\"undefined_place\"|\"relation\", \"labels\": place_labels の語の一覧（label・multi の時。ほかは []）, "
    "\"logic\": \"each\"|\"either\"|\"equal\"|null（multi の時だけ）, \"text\": 原文の場所の言い方（undefined_place・relation の時）か null}。\n"
    "- direction: \"+\"|\"-\"|\"maintain\"|null。\n"
    "- quantity: null か {\"value\": 正の整数, \"unit\": その item の available_items の unit の一つ（文字列）, \"mode\": \"delta\"|\"total\"|\"per_scope_each\"|\"unknown\"}。"
    "value は span にある数字そのもの（delta は増減の数、total は合計の数、per_scope_each は 1 か所あたりの数で、場所の数を掛けない）。数字がなければ quantity は null。\n"
    "- persistence: \"persistent\"|\"this_turn\"|\"this_proposal\"|\"until_changed\"|\"conditional\"|\"unknown\"。\n"
    "- comparison: null か {\"preferred\": item, \"over\": item, \"form\": \"explicit\"|\"indirect\"}。concession: null か {\"decrease_of\": item か null, \"magnitude_word\": 「少し」などの語か null}。\n"
    "- restore: null か {\"aspect\": \"level\"|\"shape_location\"|\"unspecified\", \"reference\": \"previous\"|\"initial\"|\"named\"|\"unknown\", "
    "\"reference_proposal\": named の時は proposal_labels のラベル、ほかは null}。戻す対象の項目が分かれば item に書く。\n"
    "- proposal_ref（反応が向けられた案）: null か {\"reference\": \"current\"|\"previous\"|\"named\"|\"unknown\", \"label\": named の時は proposal_labels のラベル、ほかは null}。"
    "acceptance・conditional_acceptance・hold・revise_request の時に付ける。\n"
    "- change_marker: 真偽値（true か false）。話者が自分の以前の考え・希望を変えると示す語（「やっぱり」「考えが変わって」など）がある時だけ true。"
    "新しい希望を足すだけ、案どうしを比べるだけの時は false。\n"
    "- understanding: \"full\"|\"partial\"|\"none\"。unresolved: 決まらなかった欄の名前の一覧（文字列の一覧）。\n\n"
)

PROMPT16_EDITS = [
    ("- 1つの発話に受容と、修正の依頼・保留・条件が一緒にあれば、別々の evidence にする（まとめて acceptance にしない）。受容はその案についてだけの表明で、今後の好み（wish・比較）の根拠にしない。",
     "- 1つの発話に受容と、修正の依頼・保留・条件が一緒にあれば、別々の evidence にする（まとめて acceptance にしない）。受容はその案についてだけの表明で、今後の好み（wish・比較）の根拠にしない。\n"
     "- acceptance・conditional_acceptance は案の全体を受け入れる表明だけに使う。案の一部（特定の物・場所・項目）だけをよいと述べた表明は案全体の受容にしない"
     "（その部分を今のまま保ちたいと読めて available_items の項目で表せれば wish の direction \"maintain\"、表せなければ evidence にしない）。",
     "反応の対象: 案の一部の評価と案全体の受容の区別（D15-46〜49 の指摘。一般の規則）"),
    ("\n出力は次の形の JSON だけ:\n",
     "\n" + FIELD_BLOCK16 + "出力は次の形の JSON だけ:\n",
     "出力の欄の型と意味を指示文の本文で定める（change_marker・quantity.value・unit・scope・proposal_ref・restore。D15-35 等の指摘）"),
]


def _apply_edits(text, edits):
    for old, new, why in edits:
        n = text.count(old)
        if n != 1:
            raise ValueError(f"I′ v16 の指示の置き換え元が {n} 回現れる: {why}")
        text = text.replace(old, new)
    return text


SYSTEM_PROMPT16 = _apply_edits(IP15.SYSTEM_PROMPT15, PROMPT16_EDITS)

build_user_payload16 = IP15.build_user_payload15
check_payload16 = IP15.check_payload15
parse16 = IP15.parse15
interpret_utterance16 = IP15.interpret_utterance15
mock_output = IP15.mock_output


def prompt_diff16():
    """v15 → v16 の指示文の差（追加した文と理由）。結果書・設計に保存する。"""
    return [{"why": why, "removed_chars": len(old), "added_chars": len(new), "added_text": new.replace(old, "") if old in new else new} for old, new, why in PROMPT16_EDITS]
