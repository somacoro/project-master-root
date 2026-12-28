"""本人役の指示文と私的資料（pw-persona-v29、開発版・未採用）。persona21 に、私的な優先順位の欄 private.priority_order とその説明だけを足す（persona21 は変えない）。

順位の文はこのモジュールに置かない（本人役と評価側だけの保存先から読む）。順位の説明の文は著者の方針書 §7.1 の引用文のまま。比較・再要求・対立・譲歩・受容を勧める文も、抑える文も足さない。
"""
import copy

from ..consensus_w21 import persona21 as P21
from . import PERSONA29_VERSION

PRIORITY_KEY = "priority_order"
PRIORITY_TEXT29 = ("あなたが広場で大切にしたいことを、重視する順に示しています。この順序だけから新しい必須条件を作らず、もともと示された必要条件を守ってください。提示された配置とこれまでの話し合いを踏まえ、いま相手に伝えたいことを自分の言葉で述べてください。"
                   "受け入れられる点や、変えてほしい点があれば、配置に即して話してください。")
_ANCHOR = "figure_legend は画像1 の凡例です。他の参加者にも進行役にも見えていません。"
REPLACEMENTS29 = (("Q7", _ANCHOR, "figure_legend は画像1 の凡例です。他の参加者にも進行役にも見えていません。\n- private.priority_order: " + PRIORITY_TEXT29),)


def build_prompt29(base=None):
    s = base if base is not None else P21.PERSONA_PROMPT21
    for rid, old, new in REPLACEMENTS29:
        if s.count(old) != 1:
            raise ValueError(f"{rid}: 置き換え元が一度だけ現れない（{s.count(old)} 回）")
        s = s.replace(old, new)
    return s


PERSONA_PROMPT29 = build_prompt29()


def private29(private21, statements):
    """private21 の戻り値に、本人向けの短い希望文だけを重い順に入れる（最大 2 件。項目の名前・評価の ID・閾値は入れない）。"""
    if not 1 <= len(statements) <= 2 or not all(isinstance(x, str) and x.strip() for x in statements):
        raise ValueError("順位の文は 1〜2 件")
    if PRIORITY_KEY in private21:
        raise ValueError("順位の欄がすでにある")
    return dict(copy.deepcopy(private21), **{PRIORITY_KEY: list(statements)})


def markers29(statements):
    """ほかの人物・支援側の本文と保存物に入ってはいけない文字列（この人物の順位の文）。"""
    return list(statements)


__all__ = ["PERSONA29_VERSION", "PERSONA_PROMPT29", "PRIORITY_KEY", "PRIORITY_TEXT29", "REPLACEMENTS29", "build_prompt29", "private29", "markers29"]
