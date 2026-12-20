"""個別に切り替える規則（pw-rules-v12、開発版・未採用）。v12 の規則を全て既定にすると v11 と同じ結果になる。

v12 で足す・広げる規則:
  add_place      … v11 の値に "cond_or_hold" を足す: 同じ文の「移すなら」の対象を特定できた時は、その対象を移動する候補だけに適用する。
                    対象を特定できない時は保留にして数えない（v11 の action_cond は、この時に無条件の追加の依頼として数えていた）。条件の語のない依頼は無条件
  cond_valid     … v11 の値に足す: "this_turn_explicit"＝条件付きの希望と移動先は述べた巡だけ。『今後も』『ずっと』など明示の継続の語があれば、
                    撤回・置き換え、対象の移動・撤去まで。"until_moved_chain"＝v11 の until_moved を、述べた時から今までの全ての案で対象の位置を見る形にしたもの
                    （動いた後に元の位置へ戻っても、撤去・再追加されても、再び有効にならない）
  object_items   … 新しい項目（木の新植・机の交流の場・舗装・動線）の希望・最低水準を、抽出出力 v12 の項目と原発話全文の規則から記録する
  nat_hold       … 間接的な比較・譲歩など、発話だけでは解釈が一つに決まらないものを、複数の解釈の保留として記録する（重みは変えない）
"""
from ..consensus_w11.rules11 import CHOICES as CHOICES11, RULES11_OFF, rules11 as _rules11
from . import RULES12_VERSION

RULES12_NEW = {"object_items": False, "nat_hold": False}
RULES12_OFF = dict(RULES11_OFF, **RULES12_NEW)
CHOICES = dict(CHOICES11, add_place=CHOICES11["add_place"] + ("cond_or_hold",), cond_valid=CHOICES11["cond_valid"] + ("this_turn_explicit", "until_moved_chain"),
               object_items=(False, True), nat_hold=(False, True))
V11_MAP = {"add_place": {"cond_or_hold": "action_cond"}, "cond_valid": {"this_turn_explicit": "v10", "until_moved_chain": "v10"}}


def rules12(**kw):
    r = dict(RULES12_OFF)
    for k, v in kw.items():
        if k not in r:
            raise KeyError(f"unknown rule {k}")
        r[k] = v
    for k, vs in CHOICES.items():
        if r[k] not in vs:
            raise ValueError(f"bad rule value {k}={r[k]!r}")
    _rules11(**v11_part(r))
    return r


def v11_part(rules):
    """v11 の処理（解釈・記録）に渡す規則。v12 で足した値は、v11 の近い値に写す（数え方は conditions12 が v12 の値で決める）。"""
    return {k: V11_MAP.get(k, {}).get(rules[k], rules[k]) for k in RULES11_OFF}


def is_v11_equivalent(rules):
    return all(rules[k] == v for k, v in RULES12_NEW.items()) and rules["add_place"] in CHOICES11["add_place"] and rules["cond_valid"] in CHOICES11["cond_valid"]


def describe(rules):
    return {"version": RULES12_VERSION, "rules": dict(rules), "changed_from_v6": sorted(k for k, v in rules.items() if RULES12_OFF[k] != v),
            "v11_equivalent": is_v11_equivalent(rules)}
