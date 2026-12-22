"""発話の解釈の局所修正（pw-interpret-v24、開発版・未採用）。interpret21・interpret23 は変えない。I′ の指示文・出力の形・検査は v16 のまま変えない。

v23 の問題: 優先だけの取り消しの事象が、優先する側の項目だけを持ち、記録側が『その項目を優先する比較』を全て無効にしていた。
  例: 『芝生より屋根の下の席を優先』『木より屋根の下の席を優先』の後の『芝生より屋根の下の席を優先という話は取り消します』で、木との比較まで消えていた。
v24 の変換（規則 priority_withdrawal24）: 取り消しの節から、対象を特定するための情報を取り出して事象に付ける。どの比較を消すかは記録側（records24）が、有効な比較と照合して決める。
  pair_iprime24 … I′ が取り消しの節から比較として返した対（優先する側・される側）
  words24       … 節の中の『BよりAを優先』『AをBより優先』の語（原文のまま）と、支援側の語彙で項目に直したもの。節の前の読点の前が『…より』で終わる時は、そこまで含めて読む
  validity24    … 取り消す優先の有効期間を述べた語。this_turn（『今回だけの優先』『今回は…優先という話』）・persistent（『今後も…優先という話』）・
                  withdraw_this_time（『今回は、…の優先を取り消す』。取り消し自体が今回だけと読める。対象の期間は決まらない）・None（述べていない）
  all24         … 『全部』『どれも』など、全ての優先を取り消すと明示した時だけ真。『…という話は全部取り消します』も優先だけの取り消しとして読む（v23 は希望の取り下げと読んでいた）
  一つの節から取り消しと比較の両方が抽出された時は、一つの取り消しにまとめる（二つ目の取り消しが、残した別の比較を消さないように）
支援側の処理なので、評価側の規則（evaluate24）は読まない。
"""
import copy
import re

from ..consensus_w13 import interpret13 as I13
from ..consensus_w21 import interpret21 as I21
from ..consensus_w23 import interpret23 as I23
from . import INTERPRET24_VERSION

RULE_PW24 = "interpret24.priority_withdrawal"
KIND24 = "priority_withdrawal24"
RX_PAIR_BA = re.compile(r"(?P<b>[^、。]{1,18}?)より(?:も)?、?(?P<a>[^、。]{1,18}?)(?:を|の方を|のほうを|が)?(?:優先|重視)")
RX_PAIR_AB = re.compile(r"(?P<a>[^、。]{1,18}?)(?:を|の方を|のほうを|が)(?P<b>[^、。]{1,18}?)より(?:も)?(?:優先|重視)")
RX_NOW = r"(?:今回|今|この案)"
RX_THIS_ADN = re.compile(RX_NOW + r"(?:だけ|限り)の[^、。]{0,24}?(?:優先|重視)|" + RX_NOW + r"(?:だけ|限り|は|では)[^、。]*?(?:優先|重視)[^、。]{0,8}?と(?:いう|いった|言った)")
RX_THIS_ANY = re.compile(RX_NOW + r"(?:だけ|限り|は|では)")
RX_PERSIST_ADN = re.compile(r"(?:今後も|これからも|今後ずっと|ずっと|いつも(?:の)?|引き続き|基本的に|継続(?:の|して)|次からも)[^、。]*?(?:優先|重視)")
_ALLW = r"(?:全部|すべて|全て|どれも|いずれも|どちらも|両方(?:とも)?)"
# v23 の節の型（I23.RX_PW）に、『…という話は全部取り消します』のように全てを表す語をはさむ言い方を足す。v23 はこれを希望の取り下げと読み、希望まで消していた
RX_PW24 = re.compile(I23.RX_PW.pattern + r"|(?:優先|重視)(?:順位|度)?(?:する|して(?:ほしい|もらう|ください)?|したい|の|で)?(?:と(?:いう|いった|言った|の))?(?:話|件|お願い|希望|依頼|こと|発言|表明)?(?:は|を|も)?、?" + _ALLW + r"、?" + I23._END)
RX_ALL = re.compile(r"全部|すべて|全て|どれも|どちらも|いずれも|両方とも|両方")
RX_LEAD = re.compile(r"^(?:さっきの|先ほどの|前の|前に言った|先に言った|以前の|やはり|やっぱり|では|それでは|あと|今回だけの|今回限りの|今だけの|今後もずっと|今後も|これからも|ずっと|いつもの|いつも|引き続き|基本的に|今回だけ|今回限り|今回は|この案では|今は)+")


def _w(s):
    """節の中の語から、時期・前置きの語を外す（項目の語だけにする）。"""
    return RX_LEAD.sub("", I23._n(s).strip("、。 「」『』"))


def withdrawal_clauses24(text):
    """優先だけを取り消す節と、対象を特定する語。戻り値: [{clause（v23 と同じ範囲）, full（『…より、』まで戻した範囲）, words24, validity24, all24}]"""
    out = []
    for sent in re.split(r"(?<=[。！!？?])", I23._n(text)):
        for m in RX_PW24.finditer(sent):
            a = sent.rfind("、", 0, m.start()) + 1
            b = sent.find("、", m.end())
            b = len(sent) if b < 0 else b
            a2 = a
            while a2 > 0 and re.search(r"より(?:も)?$", sent[:a2 - 1]):
                a2 = sent.rfind("、", 0, a2 - 1) + 1
            full = sent[a2:b]
            pr = RX_PAIR_BA.search(full) or RX_PAIR_AB.search(full)
            words = None
            if pr:
                wa, wb = _w(pr.group("a")), _w(pr.group("b"))
                words = {"preferred": wa, "over": wb, "preferred_item": I13._word_item(wa), "over_item": I13._word_item(wb)}
            v = "this_turn" if RX_THIS_ADN.search(full) else "persistent" if RX_PERSIST_ADN.search(full) else "withdraw_this_time" if RX_THIS_ANY.search(sent[:b]) else None
            single = None if pr else I13._word_item(_w(full.split("優先")[0].split("重視")[0]))
            out.append({"clause": sent[a:b].strip("、。 "), "full": full.strip("、。 "), "words24": words, "single_word_item": single, "validity24": v, "all24": bool(RX_ALL.search(full))})
    return out


def convert24(events, utterance):
    cl = withdrawal_clauses24(utterance.get("text"))
    if not cl:
        return events, []
    by = {}
    for c in cl:
        by.setdefault(c["clause"], c)
    out, log, made = [], [], {}
    for e in events:
        k, c = e.get("kind"), I23._inside(e.get("span"), list(by), e.get("kind"))
        if c is None and k in ("withdrawal",) + I23.CMP_KINDS:                       # I′ の根拠の部分が『…より、』から始まる時は、広い範囲の節とも比べる
            s = I23._n(e.get("span")).strip("、。 ")
            c = next((q["clause"] for q in cl if s and s == q["full"]), None)
        if c is None or k not in ("withdrawal",) + I23.CMP_KINDS:
            out.append(e)
            continue
        info = by[c]
        cmp_ = copy.deepcopy(e.get("comparison")) if k in I23.CMP_KINDS else None
        al = lambda x: I13.ALIASES.get(x, x)  # noqa: E731
        it = al((cmp_ or {}).get("preferred") if cmp_ else (e.get("target") or {}).get("item"))
        pair = [al(cmp_["preferred"]), al(cmp_["over"])] if cmp_ else None
        if c in made:                                                                # 同じ節の二つ目の事象: まとめる（別の取り消しとして数えない）
            n = made[c]
            if pair and not n["pair_iprime24"]:
                n["pair_iprime24"], n["target"]["item"], n["comparison_not_applied24"] = pair, pair[0], cmp_
            log.append({"utterance_id": utterance["utterance_id"], "from": k, "to": "merged_into_same_clause", "item": it, **({"comparison": cmp_} if cmp_ else {})})
            continue
        n = {q: copy.deepcopy(v) for q, v in e.items() if q not in ("target", "direction", "comparison")}
        n.update(kind=KIND24, target={"item": it if it is not None else info["single_word_item"], "scope": (e.get("target") or {}).get("scope")}, rule=RULE_PW24, extractor=INTERPRET24_VERSION, clause=info["full"],
                 pair_iprime24=pair, words24=info["words24"], validity24=info["validity24"], all24=info["all24"], note24="優先だけの取り消し。希望・水準・依頼は残す。対象の比較は記録側で照合する")
        if cmp_:
            n["comparison_not_applied24"] = cmp_                                      # 取り消した優先の言い直しなので、新しい優先として使わない
        log.append({"utterance_id": utterance["utterance_id"], "from": k, "to": KIND24, "item": n["target"]["item"], **({"comparison": cmp_} if cmp_ else {})})
        made[c] = n
        out.append(n)
    return out, log


def interpret24(output, utterance, X, vocab, order=(), rules23=None, **kw):
    r = I21.interpret21(output, utterance, X, vocab, order, **kw)
    if (rules23 or {}).get("priority_withdrawal", True) is False:
        return dict(r, converted23=[])
    ev, log = convert24(r["events"], utterance)
    return dict(r, events=ev, converted23=log)
