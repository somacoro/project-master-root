"""発話の解釈の局所修正（pw-interpret-v23、開発版・未採用）。interpret21 は変えない（その結果の一部の事象だけを替える）。I′ の指示文・出力の形・検査は v16 のまま変えない（v17 の実抽出診断の対象と同じ）。

v22 までの問題（V22-5 の V4）: 「さっきの、屋根の下の席を優先という話は取り消します」は、I′ の種類に『優先だけの取り消し』がないので type=withdrawal になり、記録側で希望そのもの・その項目の数量の水準・関連する依頼まで失効していた。
v23 の変換（規則 priority_withdrawal23）:
  ・I′ の withdrawal の根拠の部分（span）が、公開発話の中の『優先（重視）＋取り消しの語』の節にある時、事象を priority_withdrawal23 に替える。希望・水準・依頼には触れない
  ・『希望を取り下げる』など、節に優先の語がない取り下げは、これまでどおり希望の取り下げのまま
  ・取り消した優先の節から、同じ優先を比較として抽出していた時は、新しい優先として適用せず、その優先の取り消しとして扱う（取り消しの文を、優先の表明と数えない）
    比較の根拠の部分が取り消しの節より広く、残りの部分にも優先の語がある時（『Aの優先は取り消して、Bを優先』）は、残りの部分の比較なので替えない
支援側の処理なので、評価側の規則（evaluate23）は読まない。語の規則は別に持つ。
"""
import copy
import re
import unicodedata

from ..consensus_w13 import interpret13 as I13
from ..consensus_w21 import interpret21 as I21
from . import INTERPRET23_VERSION

RULE_PW = "interpret23.priority_withdrawal"
CMP_KINDS = ("importance_comparison", "situational_priority")
_END = r"(?:取り消|取消|取り下げ|撤回|なしに|なしで|やめ|しなくて(?:も)?(?:いい|よい|大丈夫|かまわ))"
RX_PW = re.compile(r"(?:優先|重視)(?:順位|度)?(?:する|して(?:ほしい|もらう|ください)?|したい|の|で)?(?:と(?:いう|いった|言った|の))?(?:話|件|お願い|希望|依頼|こと|発言|表明)?(?:は|を|も)?、?(?:いったん|もう|一度|やはり|やっぱり)?" + _END
                   + r"|(?:取り消|取り下げ|撤回)(?:し|す|す?る|たい)[^。、]{0,8}?(?:優先|重視)")


def _n(s):
    return unicodedata.normalize("NFKC", s or "")


def priority_withdrawal_clauses(text):
    """公開発話の中の、優先だけを取り消す節（読点・句点で区切る）。"""
    out = []
    for sent in re.split(r"(?<=[。！!？?])", _n(text)):
        for m in RX_PW.finditer(sent):
            a = sent.rfind("、", 0, m.start()) + 1
            b = sent.find("、", m.end())
            out.append(sent[a:len(sent) if b < 0 else b].strip("、。 "))
    return out


def _inside(span, clauses, kind):
    s = _n(span).strip("、。 ")
    if kind in CMP_KINDS:
        return next((c for c in clauses if s and (s in c or (c in s and not re.search("優先|重視", s.replace(c, ""))))), None)
    return next((c for c in clauses if s and (s in c or c in s or RX_PW.search(s))), None)


def convert23(events, utterance):
    cl = priority_withdrawal_clauses(utterance.get("text"))
    if not cl:
        return events, []
    out, log = [], []
    for e in events:
        k, c = e.get("kind"), _inside(e.get("span"), cl, e.get("kind"))
        if c is None or k not in ("withdrawal",) + CMP_KINDS:
            out.append(e)
            continue
        cmp_ = copy.deepcopy(e.get("comparison")) if k in CMP_KINDS else None
        it = (cmp_ or {}).get("preferred") if cmp_ else (e.get("target") or {}).get("item")
        it = I13.ALIASES.get(it, it)
        n = {q: copy.deepcopy(v) for q, v in e.items() if q not in ("target", "direction", "comparison")}
        n.update(kind="priority_withdrawal23", target={"item": it, "scope": (e.get("target") or {}).get("scope")}, rule=RULE_PW, extractor=INTERPRET23_VERSION, clause23=c, note23="優先だけの取り消し。希望・水準・依頼は残す")
        if cmp_:
            n["comparison_not_applied23"] = cmp_                       # 取り消した優先の言い直しなので、新しい優先として使わない
        log.append({"utterance_id": utterance["utterance_id"], "from": k, "to": "priority_withdrawal23", "item": it, **({"comparison": cmp_} if cmp_ else {})})
        out.append(n)
    return out, log


def interpret23(output, utterance, X, vocab, order=(), rules23=None, **kw):
    r = I21.interpret21(output, utterance, X, vocab, order, **kw)
    if (rules23 or {}).get("priority_withdrawal", True) is False:
        return dict(r, converted23=[])
    ev, log = convert23(r["events"], utterance)
    return dict(r, events=ev, converted23=log)
