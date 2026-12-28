"""I′ の指示文と公開語彙（pw-iprime-v29、開発版・未採用）。iprime16 を土台に、置き換えの表を 1 回ずつ当てる（iprime16 は変えない）。

足した区別（一般の規則だけ。対話の実例・班の希望・評価側の情報は入れない）:
  1. retain_part（一部を残したい）と、維持・減少の希望・許容の区別
  2. affirmation（案の一部をよいと述べただけ）と、維持の希望・案全体の受容の区別
  3. 面積の数量（㎡）。芝生・硬い舗装・催しに使える面。増減・合計・上限・ゼロの扱い
  4. 並べただけの場所の結び方（どちらか・均等の語がなければ each）と、語彙にない場所を含む時の分け方
入力の作り方・検査・解析は iprime15 のまま。語彙は面積の 3 項目だけ、単位 ㎡・数量あり に替える。
"""
import copy

from ..consensus_w16 import iprime16 as IP16
from . import IPRIME29_VERSION
from .interpret29 import AREA_ITEMS

PROMPT_EDITS29 = [
    ("「減らしたくない」「これ以上狭くしないで」のように今の量を保ちたい希望は direction=\"maintain\"\n",
     "「減らしたくない」「これ以上狭くしないで」「このまま残して」のように今の量を保ちたい希望は direction=\"maintain\"\n"
     "retain_part=全部でなく一部を残したいという表明（「一部は残しつつ」「少しは残して」「半分くらいは残したい」など。until_changed。direction は null。「200㎡以上残したい」のように残す量を述べていれば quantity に入れる）\n",
     "部分維持の専用の種類"),
    ("いずれも this_proposal。proposal_ref に対象の案）\n",
     "いずれも this_proposal。proposal_ref に対象の案）\n"
     "affirmation=いまの案の一部（特定の物・場所・項目）をよい・うれしいと述べただけの表明（this_proposal。direction は null）\n",
     "部分の肯定の専用の種類"),
    ("案の一部（特定の物・場所・項目）だけをよいと述べた表明は案全体の受容にしない（その部分を今のまま保ちたいと読めて available_items の項目で表せれば wish の direction \"maintain\"、表せなければ evidence にしない）。",
     "案の一部（特定の物・場所・項目）だけをよいと述べた表明は案全体の受容にしない。「増えたのはいいですね」「残っているのはうれしい」のように、よいと述べただけなら affirmation で、wish の maintain にしない。"
     "「このまま残したい」「保ってほしい」のように今後も保つよう求めていれば wish の direction \"maintain\"。1 つの発話に両方があれば、それぞれの部分を別の evidence にする。available_items の項目で表せなければ evidence にしない。\n"
     "- 残し方を次のように区別する: 「このまま」「減らさないで」＝wish の maintain／「一部は残しつつ」「少しは残して」＝retain_part（全部の維持にも、減らしたいという希望にもしない）／「減ってもいい」「狭くなってもかまわない」＝tolerance／"
     "「減らして」「なくして」＝direction \"-\"。「Ａを一部残しつつＢを増やして」は、Ａの retain_part と、Ｂの wish か op_request の 2 つにする。ＢをＡより重視するという比較や、Ａを減らしたいという希望を作らない。",
     "肯定・維持・部分維持・許容・減少の区別"),
    ("「両方に」「それぞれに」＝logic=\"each\"、「どちらかに」＝\"either\"、「均等に」「同じくらいに」＝\"equal\"。",
     "「両方に」「それぞれに」＝logic=\"each\"、「どちらかに」＝\"either\"、「均等に」「同じくらいに」＝\"equal\"。「東側と南側に」「東側や南側に」のように並べただけの時も \"each\"（multi の logic を null にしない）。"
     "語彙にある場所と、語彙にない場所や物との近さを並べた時は、場所ごとに別の evidence に分ける。",
     "並べた場所の結び方"),
    ("quantity が false の項目や、単位が項目と合わない数量は作らない。",
     "quantity が false の項目や、単位が項目と合わない数量は作らない。面積の項目（unit が ㎡）は、「300㎡にして」＝mode \"total\"、「100㎡増やして」＝direction \"+\"・mode \"delta\"、「100㎡減らして」＝direction \"-\"・mode \"delta\"、「300㎡までに」＝direction \"-\"・mode \"total\"。"
     "「半分」「広く」などの語を面積の数字に直さない。",
     "面積の数量"),
    ("- quantity: null か {\"value\": 正の整数, ",
     "- quantity: null か {\"value\": 正の整数（面積の項目で「0㎡にして」と数字で述べた時だけ 0。「なくして」だけなら quantity は null で direction \"-\"）, ",
     "ゼロの数量"),
]


def build_prompt29(base=None):
    return IP16._apply_edits(base if base is not None else IP16.SYSTEM_PROMPT16, PROMPT_EDITS29)


SYSTEM_PROMPT29 = build_prompt29()


def vocab29(vocab15):
    """面積の 3 項目の行を、単位 ㎡・数量あり に替えた公開語彙（受け側 interpret29 の型の検査と同じ）。"""
    v = copy.deepcopy(vocab15)
    n = 0
    for r in v["available_items"]:
        if r["key"] in AREA_ITEMS:
            r.update(unit="㎡", quantity=True)
            n += 1
    if n != sum(1 for r in vocab15["available_items"] if r["key"] in AREA_ITEMS) or n == 0:
        raise ValueError("面積の項目の行が見つからない")
    return dict(v, vocab29_version=IPRIME29_VERSION)


def prompt_diff29():
    return [{"why": why, "added_chars": len(new) - len(old), "old": old, "new": new} for old, new, why in PROMPT_EDITS29]
