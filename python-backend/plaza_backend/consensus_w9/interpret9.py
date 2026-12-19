"""I′ の出力の検証と変換（pw-interpret-meaning-v1、開発版・未採用）。I′ の指示文・出力仕様（pw-iprime-v3）は変えない。保存した応答をそのまま読める。

  1. v7 の検証と変換（単位・最低水準・維持）を、規則ごとに切り替えて呼ぶ（個別の物体の移動は move9 が別に扱う）
  2. meaning_rule が入の時、希望の根拠部分（span）を追加の解釈規則で読み、希望の意味を証拠に付ける（取得した経路 R2）
規則を全て切ると、v6 の変換（convert6.interpret6）と同じイベントになる（照合は analysis と tests）。
取得した経路（route_of）: R1＝既存の構造化された抽出結果、R2＝公開の原発話や根拠部分を追加の解釈規則で読んだ、R3＝人工のイベント・研究者の補足。
"""
from ..consensus_w5 import iprime3 as I3
from ..consensus_w7 import interpret7 as I7
from . import INTERPRET9_VERSION
from . import meaning9 as M9
from .rules9 import interpret7_rules, rules9

R1, R2, R3 = "R1_structured", "R2_added_rule", "R3_artificial"


def interpret9(output, utterance, X, vocab, order=(), source_label=I3.IPRIME3_VERSION, rules=None, scene_spec=None):
    rules = rules9(**(rules or {}))
    r = I7.interpret7(output, utterance, X, vocab, order, source_label, rules=interpret7_rules(rules), scene_spec=scene_spec)
    evs = r["events"]
    if rules["meaning_rule"]:
        for e in evs:
            t = e.get("target") or {}
            if e["kind"] in ("wish", "conditional_wish") and t.get("item"):
                m = M9.classify_meaning(e.get("span"), t.get("item"), e.get("direction"), has_quantity=bool(e.get("quantity_stated")))
                e["meaning"] = dict(m, acquired_by=R2, source_text="span")
    return {"validation": r["validation"], "events": evs, "rules": rules, "version": INTERPRET9_VERSION, "interpret7_version": r["version"]}


def route_of(event):
    """イベントの主な内容を取得した経路。"""
    if event.get("acquired_by"):
        return event["acquired_by"]
    if event.get("kind") == "level_goal":
        src = (event.get("level") or {}).get("source")
        return R1 if src == "value_at_base_proposal" else R2          # 「以上」「少なくとも」や面積の数を span から読むのは追加の解釈
    return R1


def routes_of(event):
    """イベントの各部分の取得した経路（主な内容と、希望の意味）。"""
    d = {"content": route_of(event)}
    if event.get("meaning"):
        d["meaning"] = event["meaning"].get("acquired_by")
    return d
