"""個別に切り替える規則の一覧（pw-rules-v11、開発版・未採用）。v11 の規則を全て既定にすると v10 と同じ結果になる。

v11 で足す規則:
  add_place      … 範囲への追加の依頼（「南側にもベンチを足して」）の評価。"off"＝独立には評価しない（v10）、"action"＝候補がその範囲に 1 台以上追加することを今回の達成条件にする、
                    "action_cond"＝同じ条件を、同じ発話の「移すなら」の対象を移動する候補だけに適用する、"net"＝その範囲の席数の純増を達成条件にする（別の意味の読み）
  cond_valid     … 「移すなら」の条件と移動先の有効期間。"v10"＝条件は撤回まで・移動先はその巡だけ、"this_turn"＝どちらもその巡だけ、
                    "until_moved"＝どちらも、対象が実際に動くか、同じ人物の後の発話で置き換え・撤回されるまで
  cond_record    … 移動の読みが入っている時、条件付きの希望の適用条件を常に記録する（数えるかは cond_wish で切り替える。切と入で名指し・候補集合が変わらないようにする）
  surface_bind   … 地表の語のある希望に付く最低水準・維持の下限・十分性を、付け替え後の地表別の項目に対応付ける（surface が入の時だけ）
  path           … 通り道・周回の条件。"off"＝未対応のまま（v10）、"diag"＝候補ごとに判定して記録する（数えない）、"count"＝周回の達成を今回の達成条件にする
  expire_removed … 対象の物体が撤去された（または ID が後で別の物体に再利用された）時、その物体を指す条件付きの希望を失効させる
どの規則も正式には採用していない。
"""
from ..consensus_w10.rules10 import RULES10_OFF, rules10 as _rules10
from . import RULES11_VERSION

RULES11_NEW = {"add_place": "off", "cond_valid": "v10", "cond_record": False, "surface_bind": False, "path": "off", "expire_removed": False}
RULES11_OFF = dict(RULES10_OFF, **RULES11_NEW)
CHOICES = {"add_place": ("off", "action", "action_cond", "net"), "cond_valid": ("v10", "this_turn", "until_moved"), "cond_record": (False, True), "surface_bind": (False, True),
           "path": ("off", "diag", "count"), "expire_removed": (False, True)}


def rules11(**kw):
    r = dict(RULES11_OFF)
    for k, v in kw.items():
        if k not in r:
            raise KeyError(f"unknown rule {k}")
        r[k] = v
    _rules10(**{k: r[k] for k in RULES10_OFF})
    for k, vs in CHOICES.items():
        if r[k] not in vs:
            raise ValueError(f"bad rule value {k}={r[k]!r}")
    return r


def v10_part(rules):
    return {k: rules[k] for k in RULES10_OFF}


def is_v10_equivalent(rules):
    return all(rules[k] == v for k, v in RULES11_NEW.items())


def is_v6_equivalent(rules):
    return rules == RULES11_OFF


def describe(rules):
    return {"version": RULES11_VERSION, "rules": dict(rules), "changed_from_v6": sorted(k for k, v in rules.items() if RULES11_OFF[k] != v),
            "changed_from_v10_defaults": sorted(k for k, v in RULES11_NEW.items() if rules[k] != v)}
