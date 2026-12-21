"""I′ v18 の指示文の案（pw-iprime-v18、開発版・未採用。実LLM では未検証）。iprime16 を土台に、v17 の実抽出で区別が決まりきらなかった箇所の一般の規則だけを足す（iprime16 は変えない）。

足す規則（どれも一般の欄の定義。診断の 60 発話の原文・期待・評価側の情報は入れない）:
  1. 数量の条件（quantity.bound）: 数値（value）・基準（mode＝追加か合計か）とは別に、以上・以下・ちょうどを書く欄。「少なくとも n」は mode total・bound min
  2. 合計を述べた数量の向き: 増やす・減らすを述べていなければ direction は null（合計だけから向きを補わない）
  3. 対象を述べた不満: 対象（項目・場所）を述べた不満は revise_request にせず、その項目の wish（向きが読める時）にする。revise_request・hold は item・scope を持たない
  4. 持続する希望と一回の操作: 時点を限る語（今回は・次の案では・この案では）がある依頼だけ op_request。限らない依頼・設置の希望は wish
  5. 条件つきの譲歩の欄: 求める側は comparison.preferred に書き、item・direction は null。今回の増減の依頼を別に述べていれば、別の evidence（op_request）にする
  6. 未対応（unsupported）の欄: direction・quantity は null（向きや数を補わない）
この案での実LLM の抽出性能は確かめていない。v17 の 60 発話とは別の発話で確かめる必要がある。
"""
from ..consensus_w15 import iprime15 as IP15
from ..consensus_w16 import iprime16 as IP16
from . import IPRIME18_VERSION

_Q16 = ("- quantity: null か {\"value\": 正の整数, \"unit\": その item の available_items の unit の一つ（文字列）, \"mode\": \"delta\"|\"total\"|\"per_scope_each\"|\"unknown\"}。"
        "value は span にある数字そのもの（delta は増減の数、total は合計の数、per_scope_each は 1 か所あたりの数で、場所の数を掛けない）。数字がなければ quantity は null。\n")
_Q18 = ("- quantity: null か {\"value\": 正の整数, \"unit\": その item の available_items の unit の一つ（文字列）, \"mode\": \"delta\"|\"total\"|\"per_scope_each\"|\"unknown\", \"bound\": \"min\"|\"max\"|\"exact\"|null}。"
        "value は span にある数字そのもの（delta は増減の数、total は合計の数、per_scope_each は 1 か所あたりの数で、場所の数を掛けない）。数字がなければ quantity は null。"
        "bound は数の条件で、mode（追加か合計か）とは別に書く: 「少なくとも」「以上」「最低」＝\"min\"、「まで」「以下」「最大」＝\"max\"、「ちょうど」「ぴったり」＝\"exact\"、条件の語がなければ null（合計を述べただけで \"exact\" や \"min\" にしない）。"
        "「少なくとも n」「n 以上」は mode \"total\"・bound \"min\"。\n")
_D16 = "- direction: \"+\"|\"-\"|\"maintain\"|null。\n"
_D18 = ("- direction: \"+\"|\"-\"|\"maintain\"|null。合計の数量（mode \"total\"）だけを述べ、増やす・減らすを述べていない時は null（合計から向きを補わない）。"
        "unsupported の direction・quantity は null（向きや数を補わない）。conditional_concession の item・direction は null（求める側は comparison.preferred に書く）。\n")
_T16 = "- type: 上の種類の名前（文字列）。span: 文字列。item: available_items の key（文字列）か null。object_text・object_id_text・condition_text・topic: 文字列か null。\n"
_T18 = (_T16 +
        "- 種類の境目: 対象（項目・場所）を述べた不満（「中央が狭い」「ベンチが足りない」）は revise_request にせず、その項目の wish にする（増やす・減らすが読める時だけ direction を書く。読めなければ null）。"
        "revise_request・hold は対象を述べない反応で、item は null・scope は none。"
        "op_request は時点を限る語（「今回は」「次の案では」「この案では」）がある依頼だけ。時点を限らない依頼・設置の希望（「〜を置いてほしい」「〜がほしい」）は wish（persistent）。"
        "条件つきの譲歩と一緒に今回の増減の依頼を述べていれば、依頼は別の evidence（op_request）にする。\n")

PROMPT18_EDITS = [
    (_Q16, _Q18, "数量の条件（以上・以下・ちょうど）を、数値・基準とは別の欄にする（v17: 「少なくとも 1 基」が mode unknown になり、下限の水準が作られなかった）"),
    (_D16, _D18, "合計の数量・未対応・条件つきの譲歩の向きの欄（v17: 期待と出力で欄の値が割れた。指示文が決めていなかった）"),
    (_T16, _T18, "対象を述べた不満・持続する希望と一回の操作・譲歩と依頼の境目（v17: 種類の区別が発話と指示文で決まりきらなかった）"),
]

SYSTEM_PROMPT18 = IP16._apply_edits(IP16.SYSTEM_PROMPT16, PROMPT18_EDITS)
build_user_payload18 = IP15.build_user_payload15
check_payload18 = IP15.check_payload15
parse18 = IP15.parse15


def prompt_diff18():
    """v16 → v18 の指示文の差（追加した文と理由）。"""
    return [{"why": why, "removed_chars": len(old), "added_chars": len(new), "added_text": new.replace(old, "") if old in new else new} for old, new, why in PROMPT18_EDITS]
