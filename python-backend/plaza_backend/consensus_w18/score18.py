"""採点の案（pw-score-v18、開発版・未採用）。v17 の採点（score17）は変えない。指示文（I′ v16）が値を決めていない欄を、採点から外した時の判定を出す。

外す欄（一般の規則。発話ごとの個別の対応ではない）:
  A1 unsupported の direction        … 指示文は未対応の内容の向きを定めていない（「ほしい＝+」の一般の規則と、未対応は item を作らない規則のどちらを優先するかが決まらない）
  A2 合計の数量（mode total）の direction … 指示文の数量の規則は「合計 n 台に」＝mode total で、向きを書かない。null と "+" のどちらも指示文に反しない
  A3 conditional_concession の item・direction … 求める側は comparison.preferred に書く。item が preferred と同じ・direction が "+" の付加は、意味を変えない
外し方: 根拠の該当の欄を、期待が取り得る値（null・"+"）に置き換えた写しを作り、元の根拠と写しのどれかが v17 の読みに合えば合格とする。ほかの欄・読みは v17 のまま。
この案での判定は参考値で、v17 の採点値を数え直すものではない。採否は未決。
"""
import copy
import itertools

from ..consensus_w17 import score17 as SC17
from . import SCORE18_VERSION

ALT_RULE = {"version": SCORE18_VERSION, "A1": "unsupported の direction を採点から外す", "A2": "合計の数量（mode total）の direction を採点から外す（null と + を同じに扱う）",
            "A3": "conditional_concession の item（comparison.preferred と同じ時）と direction（+ の時）を採点から外す",
            "basis": "I′ v16 の指示文がその欄の値を定めていない。期待（v17）の制約が指示文より狭い候補（v17 結果書 §8.8 の区分 A）"}


def _options(e):
    """根拠 1 件の、置き換えの候補（(欄, 値) の組の一覧の一覧）。先頭は置き換えなし。"""
    opts = [()]
    t = e.get("type")
    if t == "unsupported" and e.get("direction") is not None:
        opts.append((("direction", None, "A1"),))
    if isinstance(e.get("quantity"), dict) and e["quantity"].get("mode") == "total":
        if e.get("direction") is None:
            opts.append((("direction", "+", "A2"),))
        elif e.get("direction") == "+":
            opts.append((("direction", None, "A2"),))
    if t == "conditional_concession":
        ch = []
        pref = (e.get("comparison") or {}).get("preferred")
        if e.get("item") is not None and e.get("item") == pref:
            ch.append(("item", None, "A3"))
        if e.get("direction") == "+":
            ch.append(("direction", None, "A3"))
        if ch:
            opts.append(tuple(ch))
    return opts


def diagnose_l1_alt(evidence, readings):
    """戻り値: (合格か, 使った置き換えの一覧)。元の根拠で合格なら置き換えは空。"""
    ev = [e for e in (evidence or [])]
    per = [_options(e) if isinstance(e, dict) else [()] for e in ev]
    for combo in itertools.product(*per):
        ev2 = copy.deepcopy(ev)
        used = []
        for i, ch in enumerate(combo):
            for k, v, rule in ch:
                ev2[i][k] = v
                used.append({"index": i, "field": k, "to": v, "rule": rule})
        d, err = SC17.safe_call(SC17.diagnose_l1, ev2, readings)
        if d is not None and d.get("ok"):
            return True, used
    return False, []
