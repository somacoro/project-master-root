"""本人役の指示文（pw-persona-v31、開発版・未採用）。persona29 の指示文の、優先順位の表明に関する箇所だけを替える（persona29 は変えない）。

  Q8 … 「無理に〜する必要はありません」の列挙から「優先順位を付けたり、」だけを除く。対立・譲歩・数量・同じ配置・追加の要望・受け入れを求めない条件は残す
  Q9 … その直後に、依頼■3 の文を 1 項目として足す（文は依頼の原文のまま。改行だけを詰めた）
私的資料・順位の欄・画像・出力の形・ほかの条件は persona29 と同じ。比較の表現・発話の形・順位の公開は求めない。
"""
from ..consensus_w29 import persona29 as P29
from . import PERSONA31_VERSION

EXPRESS_TEXT31 = ("複数の希望を一度に実現することが難しいと感じた場合や、何を重視しているかを伝えることが話し合いに役立つと思った場合は、より大切にしたいこと、変更してもよい範囲、その理由を、必要に応じて自分の言葉で伝えてください。"
                  "希望が両立している場合や、伝える必要を感じない場合には、新たな対立や譲歩を作る必要はありません。")
_TAIL = "他の参加者の発言を踏まえて考えを述べるのは自由です。\n"
REPLACEMENTS31 = (("Q8", "譲ったり、優先順位を付けたり、数を挙げたり、", "譲ったり、数を挙げたり、"),
                  ("Q9", _TAIL, _TAIL + "- " + EXPRESS_TEXT31 + "\n"))


def build_prompt31(base=None):
    s = base if base is not None else P29.PERSONA_PROMPT29
    for rid, old, new in REPLACEMENTS31:
        if s.count(old) != 1:
            raise ValueError(f"{rid}: 置き換え元が一度だけ現れない（{s.count(old)} 回）")
        s = s.replace(old, new)
    return s


PERSONA_PROMPT31 = build_prompt31()

__all__ = ["PERSONA31_VERSION", "PERSONA_PROMPT31", "EXPRESS_TEXT31", "REPLACEMENTS31", "build_prompt31"]
