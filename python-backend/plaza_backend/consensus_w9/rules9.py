"""個別に切り替える規則の一覧（pw-rules-v9、開発版・未採用）。全て既定は「切」で、その時 v6（R2 の実行経路）と同じ結果になる。

  unit          … 木の近くの席に単位「席」「人」を認める（台は換算しない）。v7 の unit
  level         … 明示された最低水準を保持し、未達を数える。v7 の level
  maintain      … 維持の希望の下限（数つきなら最低水準、数がなければ発話時の基準案の値）。v7 の maintain
  accept        … 受容の判定。"V0"＝実行時（v6）、"V1"＝既出希望の再言及と今後の変更についての条件を受容に数える、"V1s"＝再言及だけ
  unmet_count   … 未達の数え方。"each"＝記録ごと（v7）、"dedup"＝同じ人物・同じ評価時点で意味上同等の達成条件は 1 つ
  meaning_rule  … 希望の根拠部分を追加の解釈規則で読み、希望の意味（増加・存在・まとまり・維持）を記録する（取得した経路 R2）
  meaning_eval  … 記録にある希望の意味に対応する代理評価を使う（存在・まとまり）。切なら既存の線形の評価
  beyond_min    … 最低条件を超える分の便益。"linear"＝既存（尺度の上限まで線形。参照条件）、"cap"＝最低条件で頭打ち（診断条件）。どちらも確定ではない
どの規則も正式には採用していない。優先順位・下限・条件付き受容の扱いは判断待ち（決定記録 O-pw35〜37・42〜44・47・48）。
"""
from . import RULES9_VERSION

RULES9_OFF = {"unit": False, "level": False, "maintain": False, "accept": "V0", "unmet_count": "each", "meaning_rule": False, "meaning_eval": False, "beyond_min": "linear"}
ACCEPT_VARIANTS = ("V0", "V1", "V1s")
COUNT_MODES = ("each", "dedup")
BEYOND_MIN = ("linear", "cap")


def rules9(**kw):
    """既定（全て切）に、指定した規則だけを重ねる。知らない名前・値は例外にする。"""
    r = dict(RULES9_OFF)
    for k, v in kw.items():
        if k not in r:
            raise KeyError(f"unknown rule {k}")
        r[k] = v
    if r["accept"] not in ACCEPT_VARIANTS or r["unmet_count"] not in COUNT_MODES or r["beyond_min"] not in BEYOND_MIN:
        raise ValueError(f"bad rule value {r}")
    return r


def interpret7_rules(rules):
    """v7 の解釈（interpret7）へ渡す規則。個別の物体の移動（move）は move9 が別に扱うので、ここでは切る。"""
    return {"unit": bool(rules["unit"]), "level": bool(rules["level"]), "maintain": bool(rules["maintain"]), "move": False}


def is_v6_equivalent(rules):
    return rules == RULES9_OFF


def describe(rules):
    return {"version": RULES9_VERSION, "rules": dict(rules), "changed_from_v6": sorted(k for k, v in rules.items() if RULES9_OFF[k] != v)}
