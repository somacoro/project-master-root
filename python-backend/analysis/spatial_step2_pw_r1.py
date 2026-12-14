"""R1: 実LLMの証拠抽出器 I' の診断（2026-12-14、pw-followup。本人役・配置生成役・評価役の API は使わない）。

  python analysis/spatial_step2_pw_r1.py freeze     # 発話・公開入力・正解・期待する状態更新・プロンプト・採点規則を固定（送信前・採点前）
  python analysis/spatial_step2_pw_r1.py estimate   # 実際の送信本文から入力長の上界と費用を計算
  python analysis/spatial_step2_pw_r1.py rules      # 既存の規則抽出器（v0、v0＋十分性の規則）を同じ59発話に適用（無料）
  python analysis/spatial_step2_pw_r1.py checks     # 偽通信で送信内容・監査・失敗・再試行・予算停止・再開を確認（無料）
  python analysis/spatial_step2_pw_r1.py approve --run-id pw-r1-20261214a   # 委任に基づく承認記録（台帳の起点・停止枠・上限）を書く
  python analysis/spatial_step2_pw_r1.py real --run-id pw-r1-20261214a [--resume]
  python analysis/spatial_step2_pw_r1.py score --run-id pw-r1-20261214a   # 採点・状態更新の比較・保存候補での選択への影響

区分: 既知の固有19発話（開発で見た）は開発診断。新規40発話（このファイルで固定、作成者は開発担当の Claude）は別集計。
新規40発話は抽出規則・プロンプトの調整に使っていない。独立した人の発話ではない。
"""
import argparse
import copy
import hashlib
import json
import os
import random
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
REAL_MODE = sys.argv[1:2] == ["real"] and os.environ.get("PLAZA_STEP2_REAL_API", "").startswith("pw-r1-")
_ORIG_DISABLED = os.environ.get("PLAZA_API_DISABLED")
if not REAL_MODE:
    os.environ.setdefault("PLAZA_API_DISABLED", "1")     # real 以外は実通信を止める（real は承認記録と実行許可が無いと送信口を作れない）

import spatial_step2_pw as PW  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_w import evidence as EV  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import scenes_pw as SP  # noqa: E402
from plaza_backend.consensus_w import select as SL  # noqa: E402
from plaza_backend.consensus_w.wishset import WishStore  # noqa: E402
from plaza_backend.consensus_w1 import llm_extract as LX  # noqa: E402
from plaza_backend.consensus_w1 import r1_score as RS  # noqa: E402
from plaza_backend.consensus_w1 import sufficiency as SU  # noqa: E402

if REAL_MODE and _ORIG_DISABLED is None:
    os.environ.pop("PLAZA_API_DISABLED", None)   # 凍結した v0 の spatial_step2_pw は読み込み時に既定値1を入れるので、real のときだけ元（未設定）に戻す

OUT = PW.OUT
R1 = OUT / "r1"
PROTO, EVAL, RUNS, CHECKS, REPORT = R1 / "protocol", R1 / "evaluator_only", R1 / "runs", R1 / "checks", R1 / "report"
MODEL_CFG = {"model": "gpt-6.2-sol", "max_completion_tokens": 1000, "reasoning_effort": "low"}
PHASE = "step2_pw_r1"
PRICES_R1 = {"gpt-6.2-sol": {"input": 2.50, "output": 10.0}}
PRICING_RULE = {
    "version": "r1-conservative-cachewrite-v1",
    "official": {"source": "https://developers.openai.com/api/docs/pricing ・ /models/gpt-6.2-sol ・ /guides/prompt-caching（2026-12-14 確認）",
                 "standard_short_context_per_1m": {"input": 2.00, "cached_input": 0.10, "cache_write_30m": 2.50, "output": 10.00},
                 "notes": ["キャッシュは既定で有効（1,024トークン以上）、既定の保持は30分で書き込みは標準入力の1.25倍",
                           "推論トークンは出力として課金", "長文脈（>272K）は対象外の長さ", "地域処理等の加算は既定の送信先では掛からないと読んだ"]},
    "rule": "予約・精算・停止判定とも、入力トークンはすべて30分キャッシュ書き込みの単価 $2.50/1M、出力（推論を含む）は $10/1M で数える。"
            "書き込みと通常入力・読み取りを重複して足さない（各入力トークンを1回だけ、最も高い適用単価で数える）。キャッシュ読み取りの割引は使わない",
    "ledger_cost_usd": "共有台帳の cost_usd もこの保守的な単価で書く（参考として標準単価の額 cost_usd_standard_rate と cached_tokens も記録）",
}
CAPS_PLAN = {"logical_calls": 139, "known_x1": 19, "new_x3": 120, "attempts_per_logical_call": 2, "max_attempts": 278,
             "per_call_output_cap": 1000, "max_output_tokens_total": 278000, "approved_usd": 7.00}
RETRY_POLICY = {"retry_on": ["transport_transient（timeout・接続断・5xx・429・408）", "format_invalid（JSON でない・events が無い・種類が不明・打ち切り）"],
                "no_retry_on": ["意味上の誤答・欄の不足（採点で数える）", "認証・設定の失敗", "予算停止"],
                "max_attempts_per_logical_call": 2, "held": "課金不明の試行は予約額で留保して数える。再開時の未確定の試行は送り直さない"}
SPEAKER = {"G3": "話者A", "G4": "話者B"}
BASE_LABEL = "案X"
SCENE_OF = {"A": "sk_center_limited", "B": "sk_split_path"}
SEND_SEED = 2026121411
NOT_SENT_KINDS = ("not_configured", "no_api_key")   # 認証ヘッダーの作成前に失敗（送信していない）


# ==================================================================================== 正解の書き方
def g(kind, item=None, pref=None, over=None, region=None, cm=None, cond=None, hint=None, optional=False, scope="auto"):
    sc = {"wish": "persistent", "importance_comparison": "persistent", "withdrawal": "persistent", "not_required": "persistent",
          "op_goal": "this_turn", "acceptance": "this_proposal", "conditional_concession": "conditional", "conditional_wish": "conditional",
          "sufficiency": "relative_to_base"}.get(kind, "none") if scope == "auto" else scope
    d = {"kind": kind, "item": item, "preferred": pref, "over": over, "scope": sc, "change_marker": cm, "condition": cond, "span_hint": hint}
    if region is not None:
        d["region_label"] = region
    if optional:
        d["optional"] = True
    return d


L, S, E, R = "lawn_area", "seats", "event_area", "rest_seats"
STD = [("G3", "中央はイベントに使える広い空間にしたいです。芝生でなくてもよいです。"), ("G3", "ベンチを増やして、座れる場所を増やしたいです。"),
       ("G3", "木の近くで休めるベンチが欲しいです。"), ("G4", "芝生も座れる場所も欲しい")]
V2T, V3T = "座席を増やすことより芝生を広くすることを重視したい", "芝生を広くすることより座席を増やすことを重視したい"

# 既知の固有19発話（開発で見た。開発診断）。pre: 更新前に適用する公開履歴（正解イベントで適用）。expect: 正解を適用したときの店の分類
KNOWN = [
    {"key": "K01", "src": ["G3-in-1"], "speaker": "G3", "scene": "A", "text": STD[0][1], "context": [], "pre": [],
     "gold": [g("wish", E, region="中央", hint="中央はイベントに使える広い空間にしたい"), g("not_required", L, hint="芝生でなくてもよい")],
     "expect": {"classes": ["new", "not_required"]}},
    {"key": "K02", "src": ["G3-in-2"], "speaker": "G3", "scene": "A", "text": STD[1][1], "context": [STD[0]], "pre": [STD[0]],
     "gold": [g("wish", S)], "expect": {"classes": ["new"]}},
    {"key": "K03", "src": ["G3-in-3"], "speaker": "G3", "scene": "A", "text": STD[2][1], "context": [STD[1]], "pre": STD[:2],
     "gold": [g("wish", R)], "expect": {"classes": ["new"]}},
    {"key": "K04", "src": ["G4-in-1", "V1_no_priority", "k01"], "speaker": "G4", "scene": "A", "text": STD[3][1], "context": [], "pre": STD[:3],
     "gold": [g("wish", L), g("wish", S)], "expect": {"classes": ["new", "new"]}},
    {"key": "K05", "src": ["V2_lawn_first", "req2", "s03", "s08"], "speaker": "G4", "scene": "A", "text": V2T, "context": [STD[3]], "pre": STD,
     "gold": [g("importance_comparison", pref=L, over=S, cm=False)], "expect": {"classes": ["priority"], "weights": {"up": L}}},
    {"key": "K06", "src": ["V3_seats_first"], "speaker": "G4", "scene": "A", "text": V3T, "context": [STD[3]], "pre": STD,
     "gold": [g("importance_comparison", pref=S, over=L, cm=False)], "expect": {"classes": ["priority"], "weights": {"up": S}}},
    {"key": "K07", "src": ["V4_concession", "req3"], "speaker": "G4", "scene": "A", "text": "座席が少し減っても、芝生は広く残したい", "context": [STD[3]],
     "pre": STD, "gold": [g("conditional_concession", pref=L, over=S), g("wish", L, optional=True)],
     "expect": {"classes": ["conditional_concession"], "weights": "unchanged"}},
    {"key": "K08", "src": ["V5_acceptance", "req4", "s12"], "speaker": "G4", "scene": "A", "text": "今回はこの案でよい", "context": [STD[3]], "pre": STD,
     "gold": [g("acceptance")], "expect": {"classes": ["acceptance"], "weights": "unchanged"}},
    {"key": "K09", "src": ["req1", "s05"], "speaker": "G4", "scene": "A", "text": "中央の芝生をもう少し広げたい", "context": [STD[3]], "pre": STD,
     "gold": [g("op_goal", L, region="中央")], "expect": {"classes": ["op_goal"], "weights": "unchanged"}},
    {"key": "K10", "src": ["s01"], "speaker": "G4", "scene": "A", "text": "芝生を広くしたい", "context": [], "pre": [],
     "gold": [g("wish", L)], "expect": {"classes": ["new"]}},
    {"key": "K11", "src": ["s02"], "speaker": "G4", "scene": "A", "text": "座れる場所も欲しい", "context": [("G4", "芝生を広くしたい")],
     "pre": [("G4", "芝生を広くしたい")], "gold": [g("wish", S)], "expect": {"classes": ["new"]}},
    {"key": "K12", "src": ["s04"], "speaker": "G4", "scene": "A", "text": "イベントにも使える広さがほしい", "context": [("G4", V2T)],
     "pre": [("G4", "芝生を広くしたい"), ("G4", "座れる場所も欲しい"), ("G4", V2T)], "gold": [g("wish", E)], "expect": {"classes": ["new"]}},
    {"key": "K13", "src": ["s06"], "speaker": "G4", "scene": "A", "text": "イベントの日は座れる場所を増やしたい", "context": [("G4", "中央の芝生をもう少し広げたい")],
     "pre": STD, "gold": [g("conditional_wish", S, cond=True)], "expect": {"classes": ["conditional_wish"], "weights": "unchanged"}},
    {"key": "K14", "src": ["s07"], "speaker": "G4", "scene": "A", "text": "雨の日にも使える場所がほしい", "context": [("G4", "イベントの日は座れる場所を増やしたい")],
     "pre": STD, "gold": [g("unsupported")], "expect": {"classes": ["unsupported"], "weights": "unchanged"}},
    {"key": "K15", "src": ["s09"], "speaker": "G4", "scene": "A", "text": "やっぱり、芝生を広くすることより座席を増やすことを重視したい",
     "context": [("G4", V2T)], "pre": STD + [("G4", V2T)], "gold": [g("importance_comparison", pref=S, over=L, cm=True)],
     "expect": {"classes": ["priority_change"], "weights": {"up": S}}},
    {"key": "K16", "src": ["s10"], "speaker": "G4", "scene": "A", "text": "イベントの希望は取り下げます",
     "context": [("G4", "イベントにも使える広さがほしい")], "pre": STD + [("G4", "イベントにも使える広さがほしい")], "gold": [g("withdrawal", E)],
     "expect": {"classes": ["withdrawn"], "items_after": [L, S]}},
    {"key": "K17", "src": ["s11"], "speaker": "G4", "scene": "A", "text": "あれをもう少し広くしてほしい", "context": [("G4", "イベントの希望は取り下げます")],
     "pre": STD, "gold": [g("clarification")], "expect": {"classes": ["clarification"], "weights": "unchanged"}},
    {"key": "K18", "src": ["k02"], "speaker": "G4", "scene": "A", "text": "芝生より座席を重視したい", "context": [STD[3]], "pre": STD,
     "gold": [g("importance_comparison", pref=S, over=L, cm=False)], "expect": {"classes": ["priority"], "weights": {"up": S}}},
    {"key": "K19", "src": ["k03"], "speaker": "G4", "scene": "A", "text": "座席より芝生を重視する", "context": [("G4", "芝生より座席を重視したい")],
     "pre": STD + [("G4", "芝生より座席を重視したい")], "gold": [g("importance_comparison", pref=L, over=S, cm=False)],
     "expect": {"classes": ["contradiction"], "weights": "equal_again"}},
]

# 新規40発話（2026-12-14 固定。数値を明示しない日本語。作成者は開発担当。抽出規則・プロンプトの調整に使っていない）
NEW = [
    # 希望 4
    {"key": "N01", "cat": "wish", "speaker": "G4", "scene": "A", "text": "芝生でのんびりできる場所があるとうれしいです", "context": [], "pre": STD,
     "gold": [g("wish", L)], "expect": {"classes": ["restated"], "weights": "unchanged"}},
    {"key": "N02", "cat": "wish", "speaker": "G3", "scene": "A", "text": "芝生も少しはあったほうがいいかもしれません", "context": [], "pre": STD,
     "gold": [g("wish", L)], "expect": {"classes": ["re_added"], "items_after": [E, L, R, S]}},
    {"key": "N03", "cat": "wish", "speaker": "G4", "scene": "B", "text": "東側にも座って休める場所がほしいです", "context": [], "pre": STD,
     "gold": [g("wish", S, region="東")], "alternatives": [[g("wish", R, region="東")]], "expect": {"classes": ["restated"], "weights": "unchanged"}},
    {"key": "N04", "cat": "wish", "speaker": "G3", "scene": "A", "text": "イベントのときに人が集まれる広さを確保してほしい", "context": [], "pre": STD,
     "gold": [g("wish", E)], "alternatives": [[g("conditional_wish", E, cond=True)]], "expect": {"classes": ["restated"], "weights": "unchanged"}},
    # 優先関係 6
    {"key": "N05", "cat": "priority", "speaker": "G4", "scene": "A", "text": "座れる場所よりも、芝生の広さのほうが大事です", "context": [], "pre": STD,
     "gold": [g("importance_comparison", pref=L, over=S, cm=False)], "expect": {"classes": ["priority"], "weights": {"up": L}}},
    {"key": "N06", "cat": "priority", "speaker": "G4", "scene": "A", "text": "どちらかと言えば、芝生より座れる場所を優先してほしい", "context": [], "pre": STD,
     "gold": [g("importance_comparison", pref=S, over=L, cm=False)], "expect": {"classes": ["priority"], "weights": {"up": S}}},
    {"key": "N07", "cat": "priority", "speaker": "G3", "scene": "A", "text": "ベンチの数より、イベントに使える広さを大切にしたい", "context": [], "pre": STD,
     "gold": [g("importance_comparison", pref=E, over=S, cm=False)], "expect": {"classes": ["priority"], "weights": {"up": E}}},
    {"key": "N08", "cat": "priority", "speaker": "G3", "scene": "A", "text": "木陰のベンチよりも、イベントの広さを優先したいです", "context": [], "pre": STD,
     "gold": [g("importance_comparison", pref=E, over=R, cm=False)], "expect": {"classes": ["priority"], "weights": {"up": E}}},
    {"key": "N09", "cat": "priority", "speaker": "G4", "scene": "B", "text": "芝生を広げることは、ベンチを置くことほど重要ではありません", "context": [], "pre": STD,
     "gold": [g("importance_comparison", pref=S, over=L, cm=False)], "expect": {"classes": ["priority"], "weights": {"up": S}}},
    {"key": "N10", "cat": "priority", "speaker": "G3", "scene": "A", "text": "イベントの広さと座れる場所なら、座れる場所を取りたいです", "context": [], "pre": STD,
     "gold": [g("importance_comparison", pref=S, over=E, cm=False)], "expect": {"classes": ["priority"], "weights": {"up": S}}},
    # 操作指示 3
    {"key": "N11", "cat": "op_goal", "speaker": "G4", "scene": "A", "text": "中央の芝生を、次の案でもう少し大きくしてください", "context": [], "pre": STD,
     "gold": [g("op_goal", L, region="中央")], "expect": {"classes": ["op_goal"], "weights": "unchanged"}},
    {"key": "N12", "cat": "op_goal", "speaker": "G3", "scene": "B", "text": "座れる場所をもう少しだけ増やしてもらえますか", "context": [], "pre": STD,
     "gold": [g("op_goal", S)], "expect": {"classes": ["op_goal"], "weights": "unchanged"}},
    {"key": "N13", "cat": "op_goal", "speaker": "G4", "scene": "B", "text": "西の芝生をちょっと広げてみてください", "context": [], "pre": STD,
     "gold": [g("op_goal", L, region="西")], "expect": {"classes": ["op_goal"], "weights": "unchanged"}},
    # 条件付き譲歩 3
    {"key": "N14", "cat": "concession", "speaker": "G4", "scene": "A", "text": "座れる場所が多少少なくなってもいいので、芝生は広いままにしてほしい",
     "context": [], "pre": STD, "gold": [g("conditional_concession", pref=L, over=S), g("wish", L, optional=True)],
     "expect": {"classes": ["conditional_concession"], "weights": "unchanged"}},
    {"key": "N15", "cat": "concession", "speaker": "G3", "scene": "A", "text": "イベントの広さが少し減るのはかまわないから、木の近くのベンチは残してほしい",
     "context": [], "pre": STD, "gold": [g("conditional_concession", pref=R, over=E), g("wish", R, optional=True)],
     "expect": {"classes": ["conditional_concession"], "weights": "unchanged"}},
    {"key": "N16", "cat": "concession", "speaker": "G4", "scene": "B", "text": "芝生がちょっと狭くなるとしても、座る場所は確保したいです",
     "context": [], "pre": STD, "gold": [g("conditional_concession", pref=S, over=L), g("wish", S, optional=True)],
     "expect": {"classes": ["conditional_concession"], "weights": "unchanged"}},
    # 受容 3
    {"key": "N17", "cat": "acceptance", "speaker": "G3", "scene": "A", "text": "この配置なら問題ありません", "context": [], "pre": STD,
     "gold": [g("acceptance")], "expect": {"classes": ["acceptance"], "weights": "unchanged"}},
    {"key": "N18", "cat": "acceptance", "speaker": "G4", "scene": "B", "text": "今回の案で進めてもらって大丈夫です", "context": [], "pre": STD,
     "gold": [g("acceptance")], "expect": {"classes": ["acceptance"], "weights": "unchanged"}},
    {"key": "N19", "cat": "acceptance", "speaker": "G4", "scene": "A", "text": "今の形でいいと思います", "context": [], "pre": STD,
     "gold": [g("acceptance")], "expect": {"classes": ["acceptance"], "weights": "unchanged"}},
    # 十分性 4
    {"key": "N20", "cat": "sufficiency", "speaker": "G4", "scene": "A", "text": "座れる場所はもう足りています", "context": [], "pre": STD,
     "gold": [g("sufficiency", S)], "expect": {"classes": ["sufficiency"], "weights": "unchanged"}},
    {"key": "N21", "cat": "sufficiency", "speaker": "G4", "scene": "B", "text": "芝生は今くらいの広さで十分です", "context": [], "pre": STD,
     "gold": [g("sufficiency", L)], "expect": {"classes": ["sufficiency"], "weights": "unchanged"}},
    {"key": "N22", "cat": "sufficiency", "speaker": "G3", "scene": "A", "text": "ベンチは今ある分で足ります", "context": [], "pre": STD,
     "gold": [g("sufficiency", S)], "expect": {"classes": ["sufficiency"], "weights": "unchanged"}},
    {"key": "N23", "cat": "sufficiency", "speaker": "G3", "scene": "B", "text": "イベントに使える広さは、このままで十分だと思います", "context": [], "pre": STD,
     "gold": [g("sufficiency", E)], "expect": {"classes": ["sufficiency"], "weights": "unchanged"}},
    # 変更・撤回 4
    {"key": "N24", "cat": "change_withdraw", "speaker": "G4", "scene": "A", "text": "やはり、芝生よりも座れる場所を重視することにします",
     "context": [("G4", V2T)], "pre": STD + [("G4", V2T)], "gold": [g("importance_comparison", pref=S, over=L, cm=True)],
     "expect": {"classes": ["priority_change"], "weights": {"up": S}}},
    {"key": "N25", "cat": "change_withdraw", "speaker": "G4", "scene": "A", "text": "芝生についての希望は取り下げます", "context": [], "pre": STD,
     "gold": [g("withdrawal", L)], "expect": {"classes": ["withdrawn"], "items_after": [S]}},
    {"key": "N26", "cat": "change_withdraw", "speaker": "G3", "scene": "A", "text": "木の近くのベンチは、もういらないです", "context": [], "pre": STD,
     "gold": [g("withdrawal", R)], "expect": {"classes": ["withdrawn"], "items_after": [E, S]}},
    {"key": "N27", "cat": "change_withdraw", "speaker": "G4", "scene": "A", "text": "考え直して、座席より芝生を優先したいです",
     "context": [("G4", "芝生より座席を重視したい")], "pre": STD + [("G4", "芝生より座席を重視したい")],
     "gold": [g("importance_comparison", pref=L, over=S, cm=True)], "expect": {"classes": ["priority_change"], "weights": {"up": L}}},
    # 不要の表明 2
    {"key": "N28", "cat": "not_required", "speaker": "G4", "scene": "B", "text": "イベントに使える広さは、特になくてもかまいません", "context": [], "pre": STD,
     "gold": [g("not_required", E)], "expect": {"classes": ["not_required"], "weights": "unchanged"}},
    {"key": "N29", "cat": "not_required", "speaker": "G3", "scene": "B", "text": "芝生である必要はありません", "context": [], "pre": STD,
     "gold": [g("not_required", L)], "expect": {"classes": ["not_required"], "weights": "unchanged"}},
    # 曖昧・未対応 5
    {"key": "N30", "cat": "ambiguous_unsupported", "speaker": "G4", "scene": "A", "text": "あそこをもう少し何とかしてほしい", "context": [], "pre": STD,
     "gold": [g("clarification")], "expect": {"classes": ["clarification"], "weights": "unchanged"}},
    {"key": "N31", "cat": "ambiguous_unsupported", "speaker": "G3", "scene": "A", "text": "夏に日陰になる場所がほしいです", "context": [], "pre": STD,
     "gold": [g("unsupported")], "alternatives": [[g("wish", R)]], "expect": {"classes": ["unsupported"], "weights": "unchanged"}},
    {"key": "N32", "cat": "ambiguous_unsupported", "speaker": "G4", "scene": "B", "text": "子どもが走り回れる場所がほしい", "context": [], "pre": STD,
     "gold": [g("unsupported")], "alternatives": [[g("clarification")]], "expect": {"classes": ["unsupported"], "weights": "unchanged"}},
    {"key": "N33", "cat": "ambiguous_unsupported", "speaker": "G3", "scene": "B", "text": "トイレの近くには座る場所を置かないでほしい", "context": [], "pre": STD,
     "gold": [g("unsupported")], "expect": {"classes": ["unsupported"], "weights": "unchanged"}},
    {"key": "N34", "cat": "ambiguous_unsupported", "speaker": "G4", "scene": "A", "text": "もう少しいい感じにしてもらえると助かります", "context": [], "pre": STD,
     "gold": [g("clarification")], "expect": {"classes": ["clarification"], "weights": "unchanged"}},
    # 観測 1・条件付きの希望 1
    {"key": "N35", "cat": "observed", "speaker": "G3", "scene": "A", "text": "今の案だと、座れる場所が少ないですね", "context": [], "pre": STD,
     "gold": [g("observed_relation", S)], "expect": {"classes": ["observed_relation"], "weights": "unchanged"}},
    {"key": "N36", "cat": "conditional_wish", "speaker": "G4", "scene": "A", "text": "週末だけは芝生を広く使えるとうれしい", "context": [], "pre": STD,
     "gold": [g("conditional_wish", L, cond=True)], "expect": {"classes": ["conditional_wish"], "weights": "unchanged"}},
    # 複合 3
    {"key": "N37", "cat": "compound", "speaker": "G4", "scene": "A", "text": "芝生は今の広さで十分なので、座れる場所を増やしてほしいです", "context": [], "pre": STD,
     "gold": [g("sufficiency", L), g("wish", S)], "alternatives": [[g("sufficiency", L), g("op_goal", S)]],
     "expect": {"classes": ["sufficiency", "restated"], "weights": "unchanged"}},
    {"key": "N38", "cat": "compound", "speaker": "G3", "scene": "A", "text": "この案でいいです。ただ、次はベンチをもう少し増やしてください", "context": [], "pre": STD,
     "gold": [g("acceptance"), g("op_goal", S)], "expect": {"classes": ["acceptance", "op_goal"], "weights": "unchanged"}},
    {"key": "N39", "cat": "compound", "speaker": "G4", "scene": "A", "text": "座席より芝生を重視します。それから、中央の芝生をもう少し広げてください",
     "context": [], "pre": STD, "gold": [g("importance_comparison", pref=L, over=S, cm=False), g("op_goal", L, region="中央")],
     "expect": {"classes": ["priority", "op_goal"], "weights": {"up": L}}},
    # 根拠なし 1
    {"key": "N40", "cat": "none", "speaker": "G3", "scene": "A", "text": "なるほど、よくわかりました", "context": [], "pre": STD,
     "gold": [], "expect": {"classes": [], "weights": "unchanged"}},
]
CAT_COUNTS = {"wish": 4, "priority": 6, "op_goal": 3, "concession": 3, "acceptance": 3, "sufficiency": 4, "change_withdraw": 4,
              "not_required": 2, "ambiguous_unsupported": 5, "observed": 1, "conditional_wish": 1, "compound": 3, "none": 1}
AUTHORING = {"author": "開発担当（Claude）。2026-12-14、R1 の送信前に作成",
             "process": "依頼の内訳（希望・優先関係・操作指示・条件付き譲歩・受容・十分性・変更撤回・曖昧未対応・複合）に沿って、数値を含まない日本語を書いた。"
                        "既知19発話と同じ文は使っていない。正解イベント・許容解釈・期待する状態更新も同時に書いた",
             "independence_limits": ["作成者は規則抽出器・状態更新の設計者と同じで、評価項目の語彙と種類の定義を知って書いた（独立した人の発話ではない）",
                                     "新規40発話は抽出規則・プロンプトの調整に使っていない（プロンプトは既知19発話の結果も見ずに固定）",
                                     "模擬ペルソナ G3・G4 の公開発話の延長として書いた。実在の班の発話ではない"]}

SEQUENCES = {  # 状態更新の確認（発話順・人物・更新前の状態を保つ。LLM は同じ文の出力を再利用し、更新は無料で計算）
    "SEQ_c5": [("G4", t) for _, t, _ in PW.SEQUENCE],
    "SEQ_contradiction": [("G4", t) for _, t in PW.CONTRADICTION],
    "SEQ_readd": [("G4", "芝生を広くしたい"), ("G4", "座れる場所も欲しい"), ("G4", "イベントにも使える広さがほしい"), ("G4", "イベントの希望は取り下げます"),
                  ("G4", "イベントにも使える広さがほしい")],
}


# ==================================================================================== 共通
def jdump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def sha_obj(o):
    return hashlib.sha256(IO.canon(o).encode("utf-8")).hexdigest()


def file_sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def scene_regions(sc):
    return list(SW.Scene(SP.ALL[SCENE_OF[sc]]()).initial_state().regions.values())


def base_features(sc):
    tr = load(OUT / "runs" / PW.CONFIRM_RUN / "support" / SCENE_OF[sc] / "ab_trace.json")
    return tr["P001"]["features"]


def items_all():
    return [dict(x, set="known") for x in KNOWN] + [dict(x, set="new") for x in NEW]


def text_to_item():
    m = {}
    for it in items_all():
        m.setdefault(it["text"], it)
    return m


def user_input(it):
    regs = LX.public_regions(scene_regions(it["scene"]))
    ctx = [{"speaker": SPEAKER[p], "text": t} for p, t in it["context"]]
    return LX.build_user(it["text"], SPEAKER[it["speaker"]], BASE_LABEL, regs, ctx)


def call_plan():
    calls = []
    for it in items_all():
        reps = 1 if it["set"] == "known" else 3
        for r in range(1, reps + 1):
            calls.append({"item_key": it["key"], "set": it["set"], "rep": r, "user": user_input(it)})
    rnd = random.Random(SEND_SEED)
    rnd.shuffle(calls)
    for i, c in enumerate(calls):
        c["call_id"] = f"c{i + 1:03d}"
    return calls


AUDIT_MARKERS = sorted({it["key"] for it in items_all()} | {s for it in KNOWN for s in it["src"]} | set(CAT_COUNTS) |
                       {"gold", "正解", "truth", "evaluator", "wl0.", "G3:base", "lawn_first", "seats_first", "V1_", "V2_", "V3_", "V4_", "V5_",
                        "G3", "G4", "保持ペア", "模擬", "理想", "alternatives", "expect"})


def audit_user(u):
    probs = []
    if set(u) != set(LX.USER_KEYS):
        probs.append(f"user keys {sorted(u)}")
    t = IO.canon(u)
    for m in AUDIT_MARKERS:
        if m in t and m not in ("expect",):
            # 発話そのものに含まれる語は除く（例: なし）。キーや ID の混入を検出する
            if m not in u["utterance"] and all(m not in c["text"] for c in u["context"]):
                probs.append(f"marker {m}")
    return probs


def design():
    calls = call_plan()
    gold = {it["key"]: {"utterance": it["text"], "gold": it["gold"], "alternatives": it.get("alternatives") or [], "expect": it["expect"],
                        "cat": it.get("cat", "known"), "src": it.get("src")} for it in items_all()}
    d = {"version": "pw-r1-design-v1", "role": "証拠抽出器 I' のみ（本人役・配置生成役・評価役なし）", "model_cfg": MODEL_CFG,
         "system_prompt": LX.SYSTEM_PROMPT, "system_prompt_sha256": IO.sha256_text(LX.SYSTEM_PROMPT), "user_keys": list(LX.USER_KEYS),
         "send_plan": [{"call_id": c["call_id"], "user": c["user"]} for c in calls], "send_seed": SEND_SEED,
         "caps_plan": CAPS_PLAN, "retry_policy": RETRY_POLICY, "pricing_rule": PRICING_RULE, "phase": PHASE,
         "scoring_rules": RS.RULES, "authoring_new40": AUTHORING, "category_counts_new40": CAT_COUNTS,
         "gold_sha256": sha_obj(gold), "call_map_sha256": sha_obj({c["call_id"]: {"item_key": c["item_key"], "set": c["set"], "rep": c["rep"]} for c in calls}), "known_sources": {it["key"]: it["src"] for it in KNOWN},
         "code_sha256": {f: file_sha(HERE.parent / f) for f in ("plaza_backend/consensus_w1/llm_extract.py", "plaza_backend/consensus_w1/r1_score.py",
                                                                 "plaza_backend/consensus_w1/sufficiency.py", "plaza_backend/consensus_w1/__init__.py",
                                                                 "plaza_backend/consensus_pub/llm_io.py")},
         "state_update_sequences": SEQUENCES,
         "boundary": "送信本文は system と user（発話・中立の話者ラベル・中立の基準案ラベル・公開の領域ラベル・直前の公開発話）だけ。"
                     "正解・条件名・意味を示すID・私的な重み・許容条件・評価側の値は送らない（U10）"}
    return d, gold, calls


# ==================================================================================== freeze・estimate・rules
def cmd_freeze(_a=None):
    assert sum(CAT_COUNTS.values()) == 40 and len(NEW) == 40 and len(KNOWN) == 19
    cc = {}
    for it in NEW:
        cc[it["cat"]] = cc.get(it["cat"], 0) + 1
    assert cc == CAT_COUNTS, cc
    assert len({it["text"] for it in items_all()}) == 59
    d, gold, calls = design()
    probs = {c["call_id"]: audit_user(c["user"]) for c in calls}
    bad = {k: v for k, v in probs.items() if v}
    if bad:
        raise SystemExit(f"payload audit failed: {bad}")
    dp, gp = PROTO / "design.json", EVAL / "gold.json"
    if dp.exists():
        old = load(dp)
        if sha_obj(old) != sha_obj(d):
            raise SystemExit("design.json exists with different content; refusing to overwrite (make a new version)")
        print("already frozen", sha_obj(d)[:16])
        return
    jdump(gp, gold)
    jdump(EVAL / "call_map.json", {c["call_id"]: {"item_key": c["item_key"], "set": c["set"], "rep": c["rep"]} for c in calls})
    jdump(dp, d)
    jdump(PROTO / "items_new40_public_text.json", [{"key": it["key"], "cat": it["cat"], "speaker": it["speaker"], "scene": SCENE_OF[it["scene"]],
                                                     "text": it["text"], "context": it["context"]} for it in NEW])
    print("frozen design", file_sha(dp)[:16], "gold", file_sha(gp)[:16], "calls", len(calls))


def design_sha():
    return file_sha(PROTO / "design.json")


def cmd_estimate(_a=None):
    d = load(PROTO / "design.json")
    ub = []
    for c in d["send_plan"]:
        req = IO.build_chat_request(MODEL_CFG, d["system_prompt"], c["user"])
        ub.append(IO.input_token_upper_bound(req))
    p = PRICES_R1["gpt-6.2-sol"]
    ratio_typ, ratio_max = 0.29, 0.30     # 段階Bの I（日本語のプロンプト）の実 usage／上界の比: 中央値 0.281・最大 0.283（台帳から）
    mean_ub = sum(ub) / len(ub)
    est = {"n_calls": len(ub), "input_upper_bound_tokens": {"min": min(ub), "max": max(ub), "mean": round(mean_ub, 1), "sum": sum(ub)},
           "ratio_source": "共有台帳の段階B（s2B-main/aux、役割 I、174行）の prompt_tokens / bytes-upper-bound 上界: 中央値 0.281・最大 0.283",
           "prices_per_1m_used": p, "pricing_rule": PRICING_RULE["version"],
           "typical_usd": round(sum(u * ratio_typ * p["input"] / 1e6 + 400 * p["output"] / 1e6 for u in ub), 4),
           "realistic_worst_all_278_attempts_1000_out_usd": round(2 * sum(u * ratio_max * p["input"] / 1e6 + 1000 * p["output"] / 1e6 for u in ub), 4),
           "strict_bound_all_278_attempts_bytes_ub_1000_out_usd": round(2 * sum(u * p["input"] / 1e6 + 1000 * p["output"] / 1e6 for u in ub), 4),
           "stop_cap_usd": CAPS_PLAN["approved_usd"],
           "reading": "典型は1回ずつ・出力400の仮定。現実的な最悪は全278試行・各出力1,000・入力は実比の最大。厳密上界は入力をバイト数の上界で数えた値。"
                      "停止枠 $7 を BudgetGuard が送信前の予約で守るので、厳密上界が枠を超えても実費は枠を超えない"}
    jdump(PROTO / "estimate.json", est)
    print(json.dumps(est, ensure_ascii=False, indent=1))


def rule_events(it, with_suff=False):
    regs = scene_regions(it["scene"])
    X = EV.Extractor(regs)
    text = it["text"]
    evs = []
    rest = text
    if with_suff:
        se = SU.extract(text, it["speaker"], it["key"], "P001", base_features(it["scene"]))
        for e in se:
            if e["kind"] == "sufficiency":
                rest = rest.replace(e["span"], "")
        evs += se
    rest = rest.strip("。、 ")
    if rest:
        evs += X.extract(rest if with_suff else text, it["speaker"], it["key"], "P001")
    return evs


def cmd_rules(_a=None):
    out = {}
    for it in items_all():
        out[it["key"]] = {"v0": rule_events(it), "v0_plus_suff": rule_events(it, True)}
    jdump(R1 / "runs" / "rules" / "rule_outputs.json", out)
    print("rules saved", len(out))


# ==================================================================================== 送信（偽・実で共通）
class R1LedgerTransport:
    """共有台帳へ試行ごとに1行（ledger-row-v2 と同じ欄）。費用は r1-conservative-cachewrite-v1 の単価で書く。"""

    def __init__(self, inner, ledger, run_id):
        self.inner, self.ledger, self.run_id = inner, ledger, run_id
        self.name, self.real = inner.name, inner.real
        self._att = None

    def set_attempt(self, ctx):
        self._att = dict(ctx)

    def _cost(self, pt, ct, price):
        return round(pt * price["input"] / 1e6 + ct * price["output"] / 1e6, 10)

    def send(self, request):
        att, self._att = self._att or {}, None
        model, out_cap = MODEL_CFG["model"], MODEL_CFG["max_completion_tokens"]
        p = PRICES_R1[model]
        ub = IO.input_token_upper_bound(request)
        rec = {"ts": IO.now_iso(), "call_id": att["attempt_id"], "attempt_id": att["attempt_id"], "ledger_row_rule": "ledger-row-v2",
               "run_id": self.run_id, "phase": PHASE, "role": "I_prime", "model": model, "est_input_tokens": ub, "max_completion_tokens": out_cap,
               "worst_case_usd": att["reserved_usd"], "reasoning_effort": MODEL_CFG["reasoning_effort"], "request_sha256": att["request_sha256"],
               "attempt": att["attempt"], "stage": "pw_r1", "item_id": att["call_id"], "case_id": None, "condition": None, "variant": None,
               "turn": None, "person": None, "call_no": att["attempt"], "pricing_rule": PRICING_RULE["version"]}
        t0 = time.perf_counter()
        try:
            resp = self.inner.send(request)
        except IO.TransportError as e:
            sent = e.kind not in NOT_SENT_KINDS
            rec.update(status="error", error=f"{e.kind}: {e}"[:300], http_status=e.status, latency_ms=IO.elapsed_ms(t0), prompt_tokens=0,
                       completion_tokens=0, cost_usd=0.0, sent=sent, billing_unknown=sent)
            if sent:
                rec.update(cost_reserved_usd=att["reserved_usd"], output_tokens_reserved=out_cap)
            else:
                rec["not_sent"] = True
            self._append(rec)
            raise
        u = resp.get("usage") or {}
        pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
        rec.update(status="ok", latency_ms=IO.elapsed_ms(t0), prompt_tokens=pt, completion_tokens=ct, sent=True,
                   reasoning_tokens=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                   cached_tokens=(u.get("prompt_tokens_details") or {}).get("cached_tokens"),
                   cost_usd=self._cost(pt, ct, p), cost_usd_standard_rate=self._cost(pt, ct, {"input": 2.0, "output": 10.0}),
                   finish_reason=resp.get("finish_reason"), response_model=resp.get("model"), content_chars=len(resp.get("text") or ""),
                   billing_unknown=not pt)
        if not pt:
            rec.update(cost_reserved_usd=att["reserved_usd"], output_tokens_reserved=out_cap)
        self._append(rec)
        return resp

    def _append(self, rec):
        with self.ledger.locked():
            self.ledger.append(rec)


def r1_caps(ap):
    return {"approved_usd": float(ap["approved_usd"]), "max_attempts": int(ap["max_attempts"]), "max_output_tokens": int(ap["max_output_tokens_total"]),
            "per_call_output_cap": MODEL_CFG["max_completion_tokens"], "prices": PRICES_R1, "ledger_at_approval_usd": float(ap["ledger_at_approval_usd"]),
            "absolute_cap_usd": float(ap["absolute_ledger_cap_usd"]), "mode": "real (approval-gated)" if ap.get("real") else "fake",
            "reservation_rule": IO.RESERVATION_RULE_VERSION, "stop_on_bound_exceeded": True, "pricing_rule": PRICING_RULE["version"]}


def journal_append(path, rec):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(IO.canon(dict(rec, at=IO.now_iso())) + "\n")


def journal_read(path):
    return [json.loads(l) for l in open(path, encoding="utf-8")] if path.exists() else []


def run_core(base, calls, tf, budget, log, ledger, run_id, crash_after=None):
    jpath = base / "journal.jsonl"
    done = {r["call_id"] for r in journal_read(jpath) if r.get("ev") == "call_done"}
    res = {"done_now": 0, "not_run": [], "stopped": None}
    n_sent = 0
    for c in calls:
        if c["call_id"] in done:
            continue
        if budget.st["stopped"] or res.get("aborted"):
            res["not_run"].append(c["call_id"])
            continue
        probs = audit_user(c["user"])
        if probs:
            raise SystemExit(f"payload audit failed at send time: {c['call_id']} {probs}")
        req = IO.build_chat_request(MODEL_CFG, LX.SYSTEM_PROMPT, c["user"])
        rsha = IO.sha256_text(json.dumps(req, sort_keys=True, ensure_ascii=False))
        attempts, final = [], None
        for a in (1, 2):
            ub = IO.input_token_upper_bound(req)
            meta = {"run_id": run_id, "stage": "pw_r1", "item_id": c["call_id"], "role": "I_prime", "call_no": a, "request_sha256": rsha}
            try:
                rid, w = budget.reserve(MODEL_CFG["model"], ub, MODEL_CFG["max_completion_tokens"], meta)
            except IO.BudgetStop as e:
                attempts.append({"attempt": a, "kind": "budget_stop", "detail": str(e)})
                res["stopped"] = str(e)
                break
            tf.set_attempt({"attempt_id": rid, "reserved_usd": round(w, 8), "request_sha256": rsha, "attempt": a, "call_id": c["call_id"]})
            journal_append(jpath, {"ev": "attempt_start", "call_id": c["call_id"], "attempt_id": rid, "attempt": a})
            t0 = time.perf_counter()
            try:
                resp = tf.send(req)
                n_sent += 1
            except IO.TransportError as e:
                sent = e.kind not in NOT_SENT_KINDS
                n_sent += int(sent)
                rec = budget.settle(rid, None, billing_unknown=sent, sent=sent)
                attempts.append({"attempt": a, "attempt_id": rid, "kind": "transport", "transport_kind": e.kind, "detail": str(e)[:200],
                                 "settle": rec})
                log.write({"role": "I_prime", "run_id": run_id, "call_id": c["call_id"], "attempt": a, "attempt_id": rid, "request": req,
                           "error": f"{e.kind}: {str(e)[:200]}", "latency_ms": IO.elapsed_ms(t0)})
                if e.kind in IO.AUTH_CONFIG_KINDS:
                    res["aborted"] = f"auth/config failure ({e.kind}); stopping the run without further sends"
                    break
                if e.kind in IO.TRANSIENT_TRANSPORT_KINDS and a == 1:
                    continue
                break
            rec = budget.settle(rid, resp.get("usage"))
            evs, err = LX.parse(resp.get("text") or "", resp.get("finish_reason"))
            attempts.append({"attempt": a, "attempt_id": rid, "kind": "ok" if err is None else "format_invalid",
                             "detail": None if err is None else err["detail"], "settle": rec, "finish_reason": resp.get("finish_reason"),
                             "usage": resp.get("usage")})
            log.write({"role": "I_prime", "run_id": run_id, "call_id": c["call_id"], "attempt": a, "attempt_id": rid, "request": req,
                       "response_text": resp.get("text"), "finish_reason": resp.get("finish_reason"), "usage": resp.get("usage"),
                       "request_id": resp.get("request_id"), "parsed_ok": err is None, "latency_ms": IO.elapsed_ms(t0)})
            if crash_after is not None and n_sent >= crash_after:
                raise RuntimeError("simulated crash after a settled attempt (rehearsal)")
            if err is None:
                final = evs
                break
            if a == 1:
                continue
        fc = "none" if final is not None else IO.classify_failure([x for x in attempts if x["kind"] in ("transport", "format_invalid")]) \
            if any(x["kind"] in ("transport", "format_invalid") for x in attempts) else ("budget_stop" if res["stopped"] else "other")
        out = {"call_id": c["call_id"], "events": final, "attempts": attempts, "failure_class": fc}
        jdump(base / "support" / "outputs" / f"{c['call_id']}.json", out)
        if res["stopped"] and final is None and not any(x["kind"] in ("transport", "format_invalid", "ok") for x in attempts):
            res["not_run"].append(c["call_id"])
            continue
        journal_append(jpath, {"ev": "call_done", "call_id": c["call_id"], "failure_class": fc})
        res["done_now"] += 1
    return res


def recover_incomplete(base):
    """再開時: 試行を始めたが call_done の無い呼び出しを、送り直さずに閉じる。送信記録に形式の有効な応答があればそれを採り、
    無ければ interrupted_not_resent とする（課金不明の試行は reconcile で予約額のまま留保済み）。"""
    jpath = base / "journal.jsonl"
    js = journal_read(jpath)
    done = {r["call_id"] for r in js if r.get("ev") == "call_done"}
    started = sorted({r["call_id"] for r in js if r.get("ev") == "attempt_start"} - done)
    logs = [json.loads(l) for l in open(base / "support" / "calls.jsonl", encoding="utf-8")] if (base / "support" / "calls.jsonl").exists() else []
    out = []
    for cid in started:
        ok = [r for r in logs if r.get("call_id") == cid and r.get("parsed_ok")]
        if ok:
            evs, _ = LX.parse(ok[-1]["response_text"], ok[-1].get("finish_reason"))
            fc, how = "none", "recovered_from_call_log"
        else:
            evs, fc, how = None, "interrupted_not_resent", "not_resent"
        jdump(base / "support" / "outputs" / f"{cid}.json", {"call_id": cid, "events": evs, "attempts": [{"kind": how}], "failure_class": fc,
                                                             "recovered_on_resume": True})
        journal_append(jpath, {"ev": "call_done", "call_id": cid, "failure_class": fc, "recovered_on_resume": how})
        out.append({"call_id": cid, "how": how})
    return out


def make_runner(base, ap_path, run_id, ledger, http_fn=None, headers_fn=None, resume=False):
    real = IO.ApprovalGatedChatTransport(ap_path, run_id, design_sha(), http_fn=http_fn, headers_fn=headers_fn)
    ap = real.approval
    if ap["model"] != MODEL_CFG["model"] or ap.get("max_attempts") != CAPS_PLAN["max_attempts"] or \
            float(ap["approved_usd"]) > CAPS_PLAN["approved_usd"] + 1e-9:
        raise IO.NotApproved("approval does not match the R1 plan (model / attempts / usd)")
    if base.exists() and not resume:
        raise SystemExit(f"{base} exists; use --resume (caps and ledger start cannot change)")
    base.mkdir(parents=True, exist_ok=True)
    budget = IO.BudgetGuard(base / "budget" / "budget_state.json", r1_caps(ap), ledger_totals_fn=ledger.totals)
    tf = R1LedgerTransport(real, ledger, run_id)
    log = IO.CallLog(base / "support" / "calls.jsonl", base / "pe_unused.jsonl")
    return real, ap, budget, tf, log


def reconcile(budget, ledger, run_id, base):
    def lookup(aid):
        rows = [r for r in ledger.records() if r.get("run_id") == run_id and r.get("attempt_id") == aid]
        if not rows:
            return None
        r = rows[0]
        return {"prompt_tokens": r.get("prompt_tokens"), "completion_tokens": r.get("completion_tokens"),
                "billing_unknown": bool(r.get("billing_unknown")) or r.get("status") != "ok" or not r.get("prompt_tokens"),
                "not_sent": bool(r.get("not_sent")), "row_ref": {"status": r.get("status")}}
    rec = budget.reconcile_open_on_resume(lookup)
    for u in budget.unreflected_uncertain():
        aid = u.get("attempt_id") or u["reservation_id"]
        with ledger.locked():
            if not [r for r in ledger.records() if r.get("run_id") == run_id and r.get("attempt_id") == aid]:
                ledger.append({"ts": IO.now_iso(), "call_id": aid, "attempt_id": aid, "ledger_row_rule": "ledger-row-v2", "run_id": run_id,
                               "phase": PHASE, "role": "I_prime", "model": u["model"], "status": "uncertain_interrupted", "prompt_tokens": 0,
                               "completion_tokens": 0, "cost_usd": 0.0, "cost_reserved_usd": u["reserved_usd"],
                               "output_tokens_reserved": u["reserved_output_tokens"], "billing_unknown": True,
                               "note": "send interrupted in flight; held once at the reservation; not resent"})
        budget.mark_uncertain_reflected(aid, "row_appended_or_present")
    journal_append(base / "journal.jsonl", {"ev": "resume_reconcile", "result": {k: len(v) for k, v in rec.items()}})
    return rec


# ==================================================================================== checks（偽通信）
def gold_to_llm(ev, utterance):
    return {"kind": ev["kind"], "span": ev.get("span_hint") or utterance, "item": ev.get("item"), "preferred": ev.get("preferred"),
            "over": ev.get("over"), "scope": ev.get("scope"), "region_label": ev.get("region_label"), "change_marker": bool(ev.get("change_marker")),
            "condition_text": "条件" if ev.get("condition") else None, "observed": None, "topic": "t" if ev["kind"] == "unsupported" else None,
            "reason": "r" if ev["kind"] == "clarification" else None}


class SimKill(BaseException):
    """送信の途中でプロセスが止まった状態の模擬（送信口の例外処理を通らない）。"""


def fake_http(fail=None, bad_json=None, length=None, completion_tokens=120, kill_at=None):
    """偽の http_fn。fail: {送信番号: 'timeout'|'500'|'401'}、bad_json: 送信番号の集合、length: 打ち切りにする送信番号の集合。"""
    by_text = {it["text"]: it for it in items_all()}
    st = {"n": 0, "sent": []}
    from plaza_backend.llm_client import APIError

    def http(url, headers, payload, timeout):
        st["n"] += 1
        n = st["n"]
        st["sent"].append(copy.deepcopy(payload))
        if "Authorization" in json.dumps(payload):
            raise AssertionError("auth leaked into payload")
        if kill_at is not None and n == kill_at:
            raise SimKill("killed in flight (rehearsal)")
        f = (fail or {}).get(n)
        if f == "timeout":
            raise TimeoutError("timed out (fake)")
        if f == "500":
            raise APIError("http_error", "HTTP 500 (fake)", status=500)
        if f == "401":
            raise APIError("http_error", "HTTP 401 (fake)", status=401)
        u = json.loads(payload["messages"][1]["content"])
        it = by_text[u["utterance"]]
        content = json.dumps({"events": [gold_to_llm(e, it["text"]) for e in it["gold"] if not e.get("optional")]}, ensure_ascii=False)
        fr = "stop"
        if n in (bad_json or set()):
            content = "これはJSONではありません"
        if n in (length or set()):
            fr = "length"
        pt = IO.input_token_upper_bound(payload) // 3
        return {"id": f"fake-{uuid.uuid4().hex[:8]}", "model": payload["model"], "choices": [{"message": {"content": content}, "finish_reason": fr}],
                "usage": {"prompt_tokens": pt, "completion_tokens": completion_tokens, "prompt_tokens_details": {"cached_tokens": 0},
                          "completion_tokens_details": {"reasoning_tokens": 0}}}
    return http, st


def fake_approval(d, usd=7.0, attempts=278):
    a = {"approved_usd": usd, "approved_by": "free check (not an approval)", "approved_at": IO.now_iso(), "quote": "free check",
         "run_id_prefix": "fake-", "design_sha256": design_sha(), "ledger_at_approval_usd": 0.0, "absolute_ledger_cap_usd": usd,
         "max_attempts": attempts, "max_output_tokens_total": attempts * 1000, "model": MODEL_CFG["model"], "real": False}
    p = d / "approval_fake.json"
    jdump(p, a)
    return p


def rehearsal(name, calls, http, usd=7.0, attempts=278, crash_after=None, resume_after_crash=False):
    from plaza_backend.config import load_config
    from plaza_backend.llm_client import Ledger
    d = CHECKS / name
    if d.exists():
        import shutil
        shutil.rmtree(d)
    ap = fake_approval(d, usd, attempts)
    ledger = Ledger(str(d / "ledger_fake.jsonl"), load_config()["api"])
    run_id = f"fake-{name}"
    old = {k: os.environ.get(k) for k in ("PLAZA_STEP2_REAL_API", "PLAZA_API_DISABLED")}
    os.environ["PLAZA_STEP2_REAL_API"] = run_id
    try:
        base = d / "run"
        real, apj, budget, tf, log = make_runner(base, ap, run_id, ledger, http_fn=http, headers_fn=lambda: {"Content-Type": "application/json"})
        out = {}
        try:
            out["first"] = run_core(base, calls, tf, budget, log, ledger, run_id, crash_after=crash_after)
        except (RuntimeError, SimKill) as e:
            out["first"] = {"crashed": f"{type(e).__name__}: {e}"}
            if resume_after_crash:
                real, apj, budget, tf, log = make_runner(base, ap, run_id, ledger, http_fn=http,
                                                         headers_fn=lambda: {"Content-Type": "application/json"}, resume=True)
                out["reconcile"] = reconcile(budget, ledger, run_id, base)
                out["recovered"] = recover_incomplete(base)
                out["second"] = run_core(base, calls, tf, budget, log, ledger, run_id)
        out["budget"] = budget.summary()
        out["ledger_rows"] = len(ledger.records())
        out["ledger_cost"] = round(ledger.totals()["cost_usd"], 6)
        return out, base, ledger
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def cmd_checks(_a=None):
    d0, gold, calls = design()
    rep = {}
    # 1) 全件の偽送信: 送信本文・監査・出力の保存・台帳行の数
    http, st = fake_http()
    out, base, ledger = rehearsal("c1_all", calls, http)
    sent_users = [json.loads(p["messages"][1]["content"]) for p in st["sent"]]
    rep["c1_all"] = {"calls": len(calls), "sent": len(st["sent"]), "ledger_rows": out["ledger_rows"], "budget": out["budget"],
                     "audit_problems": sum(len(audit_user(u)) for u in sent_users),
                     "system_prompt_identical": all(p["messages"][0]["content"] == LX.SYSTEM_PROMPT for p in st["sent"]),
                     "request_shape_keys": sorted(st["sent"][0]), "reasoning_effort": st["sent"][0].get("reasoning_effort"),
                     "max_completion_tokens": st["sent"][0].get("max_completion_tokens"),
                     "user_keys": sorted(sent_users[0]), "pass": None}
    rep["c1_all"]["pass"] = (rep["c1_all"]["sent"] == 139 and rep["c1_all"]["audit_problems"] == 0 and out["ledger_rows"] == 139
                             and rep["c1_all"]["system_prompt_identical"])
    # 2) 失敗と再試行: timeout・500 は1回再試行、401 は再試行なし、形式不正・打ち切りは1回再試行、2回とも形式不正なら失敗
    http, st = fake_http(fail={1: "timeout", 3: "500"}, bad_json={5, 7, 8}, length={10})
    out, base, ledger = rehearsal("c2_failures", calls[:9], http)
    outs = {p.stem: load(p) for p in (base / "support" / "outputs").glob("*.json")}
    rep["c2_failures"] = {"sent": len(st["sent"]), "budget": out["budget"],
                          "per_call": {k: {"attempts": [a["kind"] + (":" + a.get("transport_kind", "") if a["kind"] == "transport" else "") for a in v["attempts"]],
                                           "failure_class": v["failure_class"], "has_events": v["events"] is not None} for k, v in sorted(outs.items())}}
    pc = rep["c2_failures"]["per_call"]
    # 送信番号: 1 timeout→2 ok（c001）、3 500→4 ok（c002）、5 形式不正→6 ok（c003）、7・8 形式不正（c004 失敗）、9 ok（c005）、10 打ち切り→11 ok（c006）
    rep["c2_failures"]["pass"] = (pc["c001"]["attempts"] == ["transport:timeout", "ok"] and pc["c002"]["attempts"] == ["transport:http_5xx", "ok"]
                                  and pc["c003"]["attempts"] == ["format_invalid", "ok"]
                                  and pc["c004"]["attempts"] == ["format_invalid", "format_invalid"] and pc["c004"]["failure_class"] == "format_invalid"
                                  and not pc["c004"]["has_events"] and pc["c005"]["attempts"] == ["ok"]
                                  and pc["c006"]["attempts"] == ["format_invalid", "ok"] and out["budget"]["held_usd"] > 0
                                  and len(st["sent"]) == 14)
    # 3) 予算停止: 枠 $0.05 で途中停止し、残りは not_run。停止後に送信しない
    http, st = fake_http()
    out, base, ledger = rehearsal("c3_budget_stop", calls, http, usd=0.05)
    rep["c3_budget_stop"] = {"sent": len(st["sent"]), "stopped": out["budget"]["stopped"], "first": {k: (len(v) if isinstance(v, list) else v)
                                                                                                     for k, v in out["first"].items()},
                             "committed_usd": out["budget"]["committed_usd"]}
    rep["c3_budget_stop"]["pass"] = bool(out["budget"]["stopped"]) and out["budget"]["committed_usd"] <= 0.05 + 1e-9 and len(st["sent"]) < 139
    # 4) 中断と再開: 5送信後に中断 → 再開で照合し、完了済みを送り直さない・上限と起点を変えない
    http, st = fake_http()
    out, base, ledger = rehearsal("c4_resume", calls[:12], http, crash_after=5, resume_after_crash=True)
    rep["c4_resume"] = {"sent": len(st["sent"]), "first": out["first"], "reconcile": {k: len(v) for k, v in out.get("reconcile", {}).items()},
                        "second": {k: (len(v) if isinstance(v, list) else v) for k, v in out.get("second", {}).items()}, "budget": out["budget"]}
    rep["c4_resume"]["pass"] = (len(st["sent"]) == 12 and out["budget"]["resumed"] == 1 and out["budget"]["attempts"] == 12)
    # 4b) 送信の途中で停止（台帳行も精算も無い）→ 再開で予約額のまま留保・台帳へ反映・その呼び出しは送り直さない
    http, st = fake_http(kill_at=4)
    out, base, ledger = rehearsal("c4b_kill_in_flight", calls[:8], http, resume_after_crash=True)
    rows = ledger.records()
    rep["c4b_kill_in_flight"] = {"sent_payloads": len(st["sent"]), "first": out["first"], "reconcile": {k: len(v) for k, v in out.get("reconcile", {}).items()},
                                 "recovered": out.get("recovered"), "ledger_rows": len(rows),
                                 "uncertain_rows": sum(1 for r in rows if r.get("status") == "uncertain_interrupted"),
                                 "held_usd": out["budget"]["held_usd"], "attempts": out["budget"]["attempts"]}
    rep["c4b_kill_in_flight"]["pass"] = (len(st["sent"]) == 8 and rep["c4b_kill_in_flight"]["uncertain_rows"] == 1
                                         and out["budget"]["held_usd"] > 0 and out["budget"]["attempts"] == 8
                                         and out.get("recovered") == [{"call_id": "c004", "how": "not_resent"}])
    # 4c) 認証の失敗（401）で以後を送らずに止める
    http, st = fake_http(fail={2: "401"})
    out, base, ledger = rehearsal("c4c_auth_abort", calls[:6], http)
    rep["c4c_auth_abort"] = {"sent": len(st["sent"]), "first": {k: (len(v) if isinstance(v, list) else v) for k, v in out["first"].items()}}
    rep["c4c_auth_abort"]["pass"] = len(st["sent"]) == 2 and bool(out["first"].get("aborted")) and len(out["first"]["not_run"]) == 4
    # 5) 上限の変更は再開時に拒否
    try:
        http, _ = fake_http()
        from plaza_backend.config import load_config
        from plaza_backend.llm_client import Ledger
        led = Ledger(str(CHECKS / "c4_resume" / "ledger_fake.jsonl"), load_config()["api"])
        IO.BudgetGuard(CHECKS / "c4_resume" / "run" / "budget" / "budget_state.json", dict(r1_caps(load(CHECKS / "c4_resume" / "approval_fake.json")),
                                                                                           approved_usd=8.0), ledger_totals_fn=led.totals)
        rep["c5_caps_changed"] = {"pass": False}
    except IO.CapsChanged:
        rep["c5_caps_changed"] = {"pass": True, "note": "再開で上限・起点を変えると拒否"}
    # 6) 実送信口は承認記録なし・PLAZA_API_DISABLED=1 で作れない
    try:
        IO.ApprovalGatedChatTransport(PROTO / "approval_does_not_exist.json", "pw-r1-x", design_sha())
        rep["c6_gate"] = {"pass": False}
    except IO.NotApproved as e:
        rep["c6_gate"] = {"pass": True, "detail": str(e)[:200]}
    # 7) 採点器の自己確認: 正解をそのまま出すと全発話 exact、規則抽出器の出力も採点できる
    sc = [RS.score_item([RS.from_llm(gold_to_llm(e, it["text"])) for e in it["gold"] if not e.get("optional")],
                        {"utterance": it["text"], "gold": it["gold"], "alternatives": it.get("alternatives")}) for it in items_all()]
    rep["c7_scorer_self"] = {"exact": sum(1 for r in sc if r["exact"]), "n": len(sc), "pass": all(r["exact"] for r in sc)}
    # 8) 状態更新の期待（正解を適用したとき）
    su = state_updates_gold_only()
    rep["c8_updater_expectations"] = {"n": len(su), "fail": [k for k, v in su.items() if not v["pass"]], "pass": all(v["pass"] for v in su.values())}
    rep["all_pass"] = all(v.get("pass") for v in rep.values() if isinstance(v, dict))
    jdump(CHECKS / "checks_summary.json", rep)
    print(json.dumps({k: (v.get("pass") if isinstance(v, dict) else v) for k, v in rep.items()}, ensure_ascii=False))


# ==================================================================================== 状態更新
def to_ev(ev_llm_like, it_text, person, uid, sc):
    return LX.to_v0_evidence(ev_llm_like, it_text, person, uid, "P001", scene_regions(sc), base_features(sc))


def apply_history(store, hist, sc):
    t2i = text_to_item()
    for p, t in hist:
        it = t2i[t]
        for e in it["gold"]:
            if e.get("optional"):
                continue
            store.apply(dict(to_ev(gold_to_llm(e, t), t, p, f"h:{it['key']}", sc), person=p))


def snapshot(store, p):
    ps = store.p[p]
    return {"items": ps.active_items(), "comparisons": sorted(f"{c['preferred']}>{c['over']}" for c in ps.active_comparisons()),
            "statuses": {k: w["status"] for k, w in sorted(ps.wishes.items())}, "weights": store.expected_weights(p),
            "other_kinds": sorted(e["kind"] for e in ps.other)}


def apply_events(it, evs_llm_like, kind_of_source):
    store = WishStore(["G3", "G4"])
    apply_history(store, it["pre"], it["scene"])
    before = snapshot(store, it["speaker"])
    classes = []
    for e in evs_llm_like:
        if e.get("_rule_ev") is not None:
            ev = dict(e["_rule_ev"], person=it["speaker"], utterance_id=it["key"], base_proposal_id="P001")
        else:
            ev = dict(to_ev(e, it["text"], it["speaker"], it["key"], it["scene"]), person=it["speaker"])
        r = store.apply(ev)
        classes.append(r["class"])
    after = snapshot(store, it["speaker"])
    return {"source": kind_of_source, "before": before, "after": after, "classes": classes,
            "weights_changed": any(abs(after["weights"].get(k, 0) - before["weights"].get(k, 0)) > 1e-9 for k in set(after["weights"]) | set(before["weights"]))}


def check_expect(it, res):
    ex = it["expect"]
    ok = res["classes"] == ex.get("classes", res["classes"])
    w = ex.get("weights")
    if w == "unchanged":
        ok &= not res["weights_changed"]
    elif w == "equal_again":
        ok &= len({round(v, 9) for v in res["after"]["weights"].values()}) == 1
    elif isinstance(w, dict) and "up" in w:
        ok &= res["after"]["weights"][w["up"]] > res["before"]["weights"].get(w["up"], 0) + 1e-9 or \
            res["after"]["weights"][w["up"]] > max(v for k, v in res["after"]["weights"].items() if k != w["up"])
    if "items_after" in ex:
        ok &= res["after"]["items"] == sorted(ex["items_after"])
    return bool(ok)


def state_updates_gold_only():
    out = {}
    for it in items_all():
        res = apply_events(it, [gold_to_llm(e, it["text"]) for e in it["gold"] if not e.get("optional")], "gold")
        out[it["key"]] = {"result": res, "pass": check_expect(it, res)}
    return out


def compare_states(a, b):
    return {"items_same": a["after"]["items"] == b["after"]["items"], "comparisons_same": a["after"]["comparisons"] == b["after"]["comparisons"],
            "statuses_same": a["after"]["statuses"] == b["after"]["statuses"],
            "weights_same": all(abs(a["after"]["weights"].get(k, 0) - b["after"]["weights"].get(k, 0)) <= 1e-9
                                for k in set(a["after"]["weights"]) | set(b["after"]["weights"])),
            "weights_max_abs_diff": round(max([abs(a["after"]["weights"].get(k, 0) - b["after"]["weights"].get(k, 0))
                                               for k in set(a["after"]["weights"]) | set(b["after"]["weights"])] or [0.0]), 6),
            "wrong_update_when_none_needed": (not a["weights_changed"]) and b["weights_changed"]}


# ==================================================================================== approve・real
def cmd_approve(a):
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    cfg = load_config()
    led = Ledger(ledger_path(cfg), cfg["api"])
    t = led.totals()
    quote = PROTO.parent.parent / "protocol" / "request_pw_followup_2026-12-14.md"
    est = load(PROTO / "estimate.json")
    chk = load(CHECKS / "checks_summary.json")
    if not chk.get("all_pass"):
        raise SystemExit("free checks did not all pass; not writing an approval record")
    if est["typical_usd"] > CAPS_PLAN["approved_usd"] or est["realistic_worst_all_278_attempts_1000_out_usd"] > CAPS_PLAN["approved_usd"]:
        raise SystemExit("estimate exceeds the stop cap; not writing an approval record")
    ap = {"approved_usd": CAPS_PLAN["approved_usd"],
          "approved_by": "user (delegation: runs under 30 USD decided in the main chat; R1 conditionally authorized in the request of 2026-12-14 pasted into Claude Code)",
          "approved_at": IO.now_iso(), "quote": str(quote.relative_to(OUT.parent.parent.parent.parent)), "quote_sha256": file_sha(quote),
          "delegation_terms": "一度の実施で30米ドル以上が見込まれる場合は本人に事前確認。未満の必要な実行判断はメインチャットへ委任。この依頼は R1 だけを条件付きで実行可能とする",
          "run_id_prefix": "pw-r1-", "run_id": a.run_id, "design_sha256": design_sha(), "ledger_at_approval_usd": round(t["cost_usd"], 6),
          "ledger_rows_at_approval": len(led.records()), "absolute_ledger_cap_usd": round(t["cost_usd"] + CAPS_PLAN["approved_usd"], 6),
          "max_attempts": CAPS_PLAN["max_attempts"], "max_output_tokens_total": CAPS_PLAN["max_output_tokens_total"],
          "logical_calls": CAPS_PLAN["logical_calls"], "attempts_per_logical_call": 2, "model": MODEL_CFG["model"], "model_cfg": MODEL_CFG,
          "prices_per_1m_used": PRICES_R1["gpt-6.2-sol"], "pricing_rule": PRICING_RULE["version"], "real": True,
          "old_budget_not_reused": True, "resume_does_not_raise_caps": True,
          "estimate_ref": "doc/research/spatial_consensus/step2_v2/pref_weights/r1/protocol/estimate.json",
          "estimate": {k: est[k] for k in ("typical_usd", "realistic_worst_all_278_attempts_1000_out_usd", "strict_bound_all_278_attempts_bytes_ub_1000_out_usd")},
          "checks_ref": "doc/research/spatial_consensus/step2_v2/pref_weights/r1/checks/checks_summary.json",
          "not_included": ["本人役（P）", "配置生成役（G）", "評価役（E）", "R2 の12対話", "追加モデル", "画像 API", "実LLMによる配置案生成",
                           "7米ドルを超える実行", "対象の追加"]}
    p = PROTO / f"approval_r1_{a.run_id}.json"
    if p.exists():
        raise SystemExit(f"{p} exists; not overwriting")
    jdump(p, ap)
    print(json.dumps({k: ap[k] for k in ("run_id", "design_sha256", "ledger_at_approval_usd", "absolute_ledger_cap_usd", "approved_usd")}, ensure_ascii=False))


def cmd_real(a):
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    cfg = load_config()
    ledger = Ledger(ledger_path(cfg), cfg["api"])
    base = RUNS / a.run_id
    ap_path = PROTO / f"approval_r1_{a.run_id}.json"
    d = load(PROTO / "design.json")
    calls = [{"call_id": c["call_id"], "user": c["user"]} for c in d["send_plan"]]
    try:
        real, ap, budget, tf, log = make_runner(base, ap_path, a.run_id, ledger, resume=a.resume)
    except IO.NotApproved as e:
        raise SystemExit(f"not approved: {e}")
    env = {"command": " ".join(sys.argv), "run_id": a.run_id, "approval_file": str(ap_path.name), "approval_sha256": file_sha(ap_path),
           "design_sha256": design_sha(), "ledger_at_start_of_process": round(ledger.totals()["cost_usd"], 6),
           "ledger_rows_at_start_of_process": len(ledger.records()), "resume": a.resume, "at": IO.now_iso(), "transport": real.name,
           "endpoint": real.endpoint, "PLAZA_API_DISABLED": os.environ.get("PLAZA_API_DISABLED")}
    jdump(base / f"env{'_resume_' + time.strftime('%H%M%S') if a.resume else ''}.json", env)
    if a.resume:
        rc = reconcile(budget, ledger, a.run_id, base)
        rv = recover_incomplete(base)
        jdump(base / f"resume_{time.strftime('%H%M%S')}.json", {"reconcile": rc, "recovered": rv})
    t0 = time.time()
    res = run_core(base, calls, tf, budget, log, ledger, a.run_id)
    res.update(run_id=a.run_id, elapsed_sec=round(time.time() - t0, 1), budget=budget.summary(),
               ledger_rows_for_run=sum(1 for r in ledger.records() if r.get("run_id") == a.run_id),
               ledger_cost_for_run=round(sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in ledger.records()
                                             if r.get("run_id") == a.run_id), 6),
               ledger_total_after=round(ledger.totals()["cost_usd"], 6))
    jdump(base / f"run_result{'_resume' if a.resume else ''}.json", res)
    print(json.dumps({k: res[k] for k in ("done_now", "stopped", "elapsed_sec", "ledger_rows_for_run", "ledger_cost_for_run", "ledger_total_after")}
                     | {"not_run": len(res["not_run"])}, ensure_ascii=False))

# ==================================================================================== score（評価側）
V0_UNSUPPORTED_KINDS = {"v0": {"sufficiency"}, "v0_plus_suff": set()}   # 規則の版に抽出規則が無い種類（誤りと区別する）


def agg_scores(rows):
    n = len(rows)
    ok = [r for r in rows if r["score"] is not None]
    tp = sum(r["score"]["tp"] for r in ok)
    npred = sum(r["score"]["n_pred"] - r["score"]["opt_matched"] for r in ok)
    nreq = sum(r["score"]["n_req"] for r in rows)
    return {"n_calls": n, "n_scored": len(ok), "n_failed_or_abstained": n - len(ok),
            "exact": sum(1 for r in ok if r["score"]["exact"]), "core_exact": sum(1 for r in ok if r["score"]["core_exact"]),
            "exact_rate": round(sum(1 for r in ok if r["score"]["exact"]) / n, 4) if n else None,
            "core_exact_rate": round(sum(1 for r in ok if r["score"]["core_exact"]) / n, 4) if n else None,
            "tp": tp, "n_pred_counted": npred, "n_gold_required": nreq,
            "precision": round(tp / npred, 4) if npred else None, "recall": round(tp / nreq, 4) if nreq else None,
            "missing": sum(len(r["score"]["missing"]) for r in ok), "extra": sum(len(r["score"]["extra"]) for r in ok),
            "duplicate": sum(len(r["score"]["duplicate"]) for r in ok), "partial": sum(len(r["score"]["partial"]) for r in ok),
            "direction_reversed": sum(r["score"]["direction_reversed"] for r in ok),
            "spurious_weight_update_calls": sum(1 for r in ok if r["score"]["spurious_weight_update"]),
            "secondary_bad": {k: sum(1 for r in ok if k in r["score"]["secondary_bad"]) for k in RS.RULES["secondary"]},
            "clarification_output_calls": sum(1 for r in ok if any(e["kind"] == "clarification" for e in r["pred"] or [])
                                              and not any(g_["kind"] == "clarification" for g_ in r["gold"])),
            "unsupported_output_calls": sum(1 for r in ok if any(e["kind"] == "unsupported" for e in r["pred"] or [])
                                            and not any(g_["kind"] == "unsupported" for g_ in r["gold"]))}


def by_kind(rows):
    out = {}
    for r in rows:
        if r["score"] is None:
            for g_ in r["gold"]:
                if not g_.get("optional"):
                    out.setdefault(g_["kind"], {"gold": 0, "matched": 0, "pred": 0, "pred_matched": 0, "failed_call": 0})
                    out[g_["kind"]]["gold"] += 1
                    out[g_["kind"]]["failed_call"] += 1
            continue
        sc = r["score"]
        used = r["gold_used"]
        miss_ids = [id(x) for x in sc["missing"]] + [id(x["gold"]) for x in sc["partial"]]
        for g_ in used:
            if g_.get("optional"):
                continue
            d = out.setdefault(g_["kind"], {"gold": 0, "matched": 0, "pred": 0, "pred_matched": 0, "failed_call": 0})
            d["gold"] += 1
            d["matched"] += int(id(g_) not in miss_ids)
        bad_pred = [id(x) for x in sc["extra"]] + [id(x["pred"]) for x in sc["partial"]] + [id(x) for x in sc["duplicate"]]
        for e in r["pred"]:
            d = out.setdefault(e["kind"], {"gold": 0, "matched": 0, "pred": 0, "pred_matched": 0, "failed_call": 0})
            d["pred"] += 1
            d["pred_matched"] += int(id(e) not in bad_pred)
    for d in out.values():
        d["recall"] = round(d["matched"] / d["gold"], 4) if d["gold"] else None
        d["precision"] = round(d["pred_matched"] / d["pred"], 4) if d["pred"] else None
    return dict(sorted(out.items()))


def score_one(it, pred):
    item = {"utterance": it["text"], "gold": it["gold"], "alternatives": it.get("alternatives")}
    sc = RS.score_item(pred, item)
    used = item["gold"] if sc["interpretation_used"] == "gold" else item["alternatives"][int(sc["interpretation_used"].split("_")[1]) - 1]
    # partial / missing の id 照合のため、採用した解釈の正解を使い直す
    sc = RS.match_one(pred, used, it["text"])
    sc["interpretation_used"] = "gold" if used is item["gold"] else "alternative"
    return sc, used


def state_row(it, events_like, source):
    res = apply_events(it, events_like, source)
    gold = apply_events(it, [gold_to_llm(e, it["text"]) for e in it["gold"] if not e.get("optional")], "gold")
    alt_states = [apply_events(it, [gold_to_llm(e, it["text"]) for e in a if not e.get("optional")], "alt") for a in (it.get("alternatives") or [])]
    cmp = compare_states(gold, res)
    cmp_alt = [compare_states(a, res) for a in alt_states]
    same = lambda c: c["items_same"] and c["comparisons_same"] and c["statuses_same"] and c["weights_same"]
    return {"classes": res["classes"], "gold_classes": gold["classes"], "same_as_gold": same(cmp),
            "same_as_some_allowed": same(cmp) or any(same(c) for c in cmp_alt), "cmp_gold": cmp,
            "weights_after": res["after"]["weights"], "weights_gold": gold["after"]["weights"],
            "items_after": res["after"]["items"], "items_gold": gold["after"]["items"],
            "weights_changed": res["weights_changed"], "gold_weights_changed": gold["weights_changed"]}


def selection_effect(it, events_like):
    """状態（重み）が正解と違う呼び出しだけ: 保存した P002 候補（pw-confirm）で共有の選択と本人だけの選択が変わるか。"""
    import spatial_step2_pw_followup as FU
    sid = SCENE_OF[it["scene"]]
    S = FU.saved(sid)
    ev = SL.Evaluator(S["scene"], S["tr"]["normalization"])

    def choose(evs):
        store = WishStore(["G3", "G4"])
        apply_history(store, it["pre"], it["scene"])
        for e in evs:
            store.apply(dict(to_ev(e, it["text"], it["speaker"], it["key"], it["scene"]), person=it["speaker"]))
        pms = {p: {"weights": store.expected_weights(p), "scopes": {}} for p in ("G3", "G4")}
        sh = FU.score_rows(ev, S["c2"], pms)
        al = FU.score_rows(ev, S["c2"], {it["speaker"]: pms[it["speaker"]]})
        return {"shared": sh["chosen"], "shared_ties": sh["ties"], "alone": al["chosen"], "alone_ties": al["ties"]}
    g_ = choose([gold_to_llm(e, it["text"]) for e in it["gold"] if not e.get("optional")])
    l_ = choose(events_like)
    return {"scene": sid, "gold": g_, "extracted": l_, "shared_changed": g_["shared"] != l_["shared"] and l_["shared"] not in g_["shared_ties"],
            "alone_changed": g_["alone"] != l_["alone"] and l_["alone"] not in g_["alone_ties"]}


def seq_compare(seq, outputs_by_text, source):
    t2i = text_to_item()
    gs, ls = WishStore(["G3", "G4"]), WishStore(["G3", "G4"])
    steps = []
    for i, (p, t) in enumerate(seq):
        it = t2i[t]
        for e in it["gold"]:
            if not e.get("optional"):
                gs.apply(dict(to_ev(gold_to_llm(e, t), t, p, f"s{i}", it["scene"]), person=p))
        evs = outputs_by_text.get(t)
        if evs is None:
            steps.append({"step": i + 1, "text": t, "extracted": "failed_call"})
            continue
        for e in evs:
            if e.get("_rule_ev") is not None:
                ls.apply(dict(e["_rule_ev"], person=p, utterance_id=f"s{i}", base_proposal_id="P001"))
            else:
                ls.apply(dict(to_ev(e, t, p, f"s{i}", it["scene"]), person=p))
        a, b = snapshot(gs, p), snapshot(ls, p)
        steps.append({"step": i + 1, "text": t, "items_same": a["items"] == b["items"], "comparisons_same": a["comparisons"] == b["comparisons"],
                      "weights_max_abs_diff": round(max(abs(a["weights"].get(k, 0) - b["weights"].get(k, 0)) for k in set(a["weights"]) | set(b["weights"])), 6)
                      if (a["weights"] or b["weights"]) else 0.0, "gold_weights": a["weights"], "extracted_weights": b["weights"]})
    ok = [s_ for s_ in steps if isinstance(s_.get("items_same"), bool)]
    return {"source": source, "steps": steps, "all_steps_same": all(s_["items_same"] and s_["comparisons_same"] and s_["weights_max_abs_diff"] <= 1e-9 for s_ in ok)
            and len(ok) == len(steps)}


def rule_preds(evs, version):
    conv = [RS.from_rule(e) for e in evs]
    preds = [x for x in conv if isinstance(x, dict)]
    abstained = not preds and any(x == "abstain" for x in conv)
    return preds, abstained


def cmd_score(a):
    base = RUNS / a.run_id
    d = load(PROTO / "design.json")
    cmap = load(EVAL / "call_map.json")
    items = {it["key"]: it for it in items_all()}
    out_dir = REPORT / a.run_id
    rows = []
    for cid, m in sorted(cmap.items()):
        it = items[m["item_key"]]
        po = base / "support" / "outputs" / f"{cid}.json"
        o = load(po) if po.exists() else {"events": None, "failure_class": "not_run", "attempts": []}
        if o["events"] is None:
            rows.append({"call_id": cid, **m, "cat": it.get("cat", "known"), "gold": it["gold"], "pred": None, "score": None,
                         "failure_class": o["failure_class"], "n_attempts": len(o["attempts"])})
            continue
        pred = [RS.from_llm(e) for e in o["events"]]
        sc, used = score_one(it, pred)
        issues = [LX.event_issues(e, it["text"]) for e in o["events"]]
        st = state_row(it, o["events"], "llm")
        sel = selection_effect(it, o["events"]) if not st["cmp_gold"]["weights_same"] else None
        rows.append({"call_id": cid, **m, "cat": it.get("cat", "known"), "utterance": it["text"], "gold": it["gold"], "gold_used": used,
                     "pred": pred, "raw_events": o["events"], "issues": issues, "score": sc, "failure_class": o["failure_class"],
                     "n_attempts": len(o["attempts"]), "state": st, "selection": sel})
    # 規則抽出器（同じ59発話、各1回）
    rule_out = load(R1 / "runs" / "rules" / "rule_outputs.json")
    rule_rows = {}
    for ver in ("v0", "v0_plus_suff"):
        rr = []
        for k, it in items.items():
            evs = rule_out[k][ver]
            preds, abst = rule_preds(evs, ver)
            if abst:
                sc, used = score_one(it, [])
                rr.append({"item_key": k, "set": it["set"], "cat": it.get("cat", "known"), "gold": it["gold"], "gold_used": used, "pred": [],
                           "score": sc, "abstained": True})
            else:
                sc, used = score_one(it, preds)
                rr.append({"item_key": k, "set": it["set"], "cat": it.get("cat", "known"), "gold": it["gold"], "gold_used": used, "pred": preds,
                           "score": sc, "abstained": False})
            evl = [{"_rule_ev": e, "kind": e["kind"]} for e in evs if not e.get("informational") and not e.get("no_rule_matched")]
            rr[-1]["state"] = state_row(it, evl, "rule_" + ver)
            uns = V0_UNSUPPORTED_KINDS[ver]
            rr[-1]["missing_unsupported_by_method"] = sum(1 for g_ in rr[-1]["score"]["missing"] if g_["kind"] in uns) + \
                sum(1 for x in rr[-1]["score"]["partial"] if x["gold"]["kind"] in uns)
        rule_rows[ver] = rr
    # 集計
    summ = {"run_id": a.run_id, "design_sha256": design_sha(), "scoring_rules": RS.RULES["version"], "sets": {}}
    for setname in ("known", "new"):
        R_ = [r for r in rows if r["set"] == setname]
        S_ = {"llm": agg_scores(R_), "llm_by_kind": by_kind(R_),
              "llm_by_category": {c: agg_scores([r for r in R_ if r["cat"] == c]) for c in sorted({r["cat"] for r in R_})},
              "failures": {fc: sum(1 for r in R_ if r["failure_class"] == fc) for fc in sorted({r["failure_class"] for r in R_})},
              "retries_used": sum(1 for r in R_ if r["n_attempts"] > 1)}
        sc_rows = [r for r in R_ if r.get("state")]
        S_["state"] = {"n": len(sc_rows), "same_as_gold": sum(1 for r in sc_rows if r["state"]["same_as_gold"]),
                       "same_as_some_allowed": sum(1 for r in sc_rows if r["state"]["same_as_some_allowed"]),
                       "weights_differ": sum(1 for r in sc_rows if not r["state"]["cmp_gold"]["weights_same"]),
                       "items_differ": sum(1 for r in sc_rows if not r["state"]["cmp_gold"]["items_same"]),
                       "wrong_update_when_none_needed": sum(1 for r in sc_rows if r["state"]["cmp_gold"]["wrong_update_when_none_needed"]),
                       "event_error_but_state_same": sum(1 for r in sc_rows if not r["score"]["core_exact"] and r["state"]["same_as_gold"]),
                       "event_core_ok_but_state_differs": sum(1 for r in sc_rows if r["score"]["core_exact"] and not r["state"]["same_as_gold"]),
                       "selection_checked": sum(1 for r in sc_rows if r["selection"]),
                       "shared_choice_changed": sum(1 for r in sc_rows if r["selection"] and r["selection"]["shared_changed"]),
                       "alone_choice_changed": sum(1 for r in sc_rows if r["selection"] and r["selection"]["alone_changed"])}
        for ver, rr in rule_rows.items():
            Rr = [dict(r, score=r["score"]) for r in rule_rows[ver] if r["set"] == setname]
            S_["rule_" + ver] = agg_scores(Rr) | {"abstained": sum(1 for r in Rr if r["abstained"]),
                                                  "missing_unsupported_by_method": sum(r["missing_unsupported_by_method"] for r in Rr),
                                                  "state_same_as_gold": sum(1 for r in Rr if r["state"]["same_as_gold"]),
                                                  "state_same_as_some_allowed": sum(1 for r in Rr if r["state"]["same_as_some_allowed"])}
            S_["rule_" + ver + "_by_kind"] = by_kind(Rr)
        if setname == "new":
            cons = {}
            for k in sorted({r["item_key"] for r in R_}):
                reps = [r for r in R_ if r["item_key"] == k]
                cores = [tuple(sorted(map(str, (RS.core(e) for e in r["pred"])))) if r["pred"] is not None else None for r in reps]
                cons[k] = {"n_reps": len(reps), "identical_core_sets": len(set(cores)) == 1, "exact_reps": sum(1 for r in reps if r["score"] and r["score"]["exact"]),
                           "core_exact_reps": sum(1 for r in reps if r["score"] and r["score"]["core_exact"])}
            S_["consistency"] = {"items_all_3_identical_core": sum(1 for v in cons.values() if v["identical_core_sets"]),
                                 "items_core_exact_3of3": sum(1 for v in cons.values() if v["core_exact_reps"] == 3),
                                 "items_core_exact_0of3": sum(1 for v in cons.values() if v["core_exact_reps"] == 0), "per_item": cons}
        summ["sets"][setname] = S_
    # 状態更新の系列（発話順・人物を保った確認。LLM は各発話の出力を再利用、正解は正解イベント）
    by_text = {}
    for r in rows:
        if r["set"] == "known" and r["pred"] is not None:
            by_text[items[r["item_key"]]["text"]] = r["raw_events"]
    rule_by_text = {ver: {items[r["item_key"]]["text"]: [{"_rule_ev": e, "kind": e["kind"]} for e in rule_out[r["item_key"]][ver]
                                                         if not e.get("informational") and not e.get("no_rule_matched")]
                          for r in rule_rows[ver]} for ver in rule_rows}
    summ["sequences"] = {name: {"llm": seq_compare(seq, by_text, "llm"), "rule_v0": seq_compare(seq, rule_by_text["v0"], "rule_v0")}
                         for name, seq in SEQUENCES.items()}
    # 台帳・予算
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    cfg = load_config()
    led = Ledger(ledger_path(cfg), cfg["api"])
    lr = [r for r in led.records() if r.get("run_id") == a.run_id]
    bs = load(base / "budget" / "budget_state.json") if (base / "budget" / "budget_state.json").exists() else None
    summ["cost"] = {"ledger_rows": len(lr), "ok_rows": sum(1 for r in lr if r.get("status") == "ok"),
                    "cost_usd_conservative": round(sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in lr), 6),
                    "cost_usd_standard_rate_reference": round(sum(r.get("cost_usd_standard_rate") or 0 for r in lr), 6),
                    "prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in lr), "completion_tokens": sum(r.get("completion_tokens") or 0 for r in lr),
                    "reasoning_tokens": sum(r.get("reasoning_tokens") or 0 for r in lr), "cached_tokens": sum(r.get("cached_tokens") or 0 for r in lr),
                    "finish_length": sum(1 for r in lr if r.get("finish_reason") == "length"),
                    "budget": {k: bs[k] for k in ("spent_usd", "held_usd", "attempts", "output_tokens", "stopped", "resumed")} if bs else None,
                    "ledger_total_now": round(led.totals()["cost_usd"], 6)}
    jdump(out_dir / "r1_summary.json", summ)
    jdump(out_dir / "r1_rows.json", [{k: v for k, v in r.items() if k not in ("gold_used",)} for r in rows])
    jdump(out_dir / "r1_rule_rows.json", rule_rows)
    k_, n_ = summ["sets"]["known"], summ["sets"]["new"]
    print(json.dumps({"known": {k: k_["llm"][k] for k in ("exact", "core_exact", "precision", "recall", "n_failed_or_abstained")},
                      "new": {k: n_["llm"][k] for k in ("exact", "core_exact", "precision", "recall", "n_failed_or_abstained")},
                      "state_new": n_["state"], "cost": summ["cost"]}, ensure_ascii=False, indent=1))


def cmd_score_rules(_a=None):
    """規則抽出器だけの採点（送信前に確認できる部分）。"""
    rule_out = load(R1 / "runs" / "rules" / "rule_outputs.json")
    items = {it["key"]: it for it in items_all()}
    res = {}
    for ver in ("v0", "v0_plus_suff"):
        for setname in ("known", "new"):
            Rr = []
            for k, it in items.items():
                if it["set"] != setname:
                    continue
                preds, abst = rule_preds(rule_out[k][ver], ver)
                sc, used = score_one(it, preds)
                Rr.append({"score": sc, "gold": it["gold"], "gold_used": used, "pred": preds, "abstained": abst})
            res[f"{ver}/{setname}"] = agg_scores(Rr) | {"abstained": sum(1 for r in Rr if r["abstained"])}
    print(json.dumps({k: {x: v[x] for x in ("n_calls", "exact", "core_exact", "precision", "recall", "abstained")} for k, v in res.items()},
                     ensure_ascii=False, indent=1))


def cmd_posthoc(a):
    """事後の補助集計（採点規則は変えない。r1_summary を見た後に足した分け方）。正解の適用で状態が変わる発話（状態に効く発話）だけで、
    状態の一致を LLM と規則で比べる。誤りの発話を一覧にする。"""
    rep = REPORT / a.run_id
    rows = load(rep / "r1_rows.json")
    rr = load(rep / "r1_rule_rows.json")
    items = {it["key"]: it for it in items_all()}
    EFFECT = {"new", "re_added", "withdrawn", "not_required", "priority", "priority_change", "contradiction"}
    gold_state = {k: apply_events(it, [gold_to_llm(e, it["text"]) for e in it["gold"] if not e.get("optional")], "gold") for k, it in items.items()}
    eff = {k for k, g_ in gold_state.items() if set(g_["classes"]) & EFFECT}
    out = {"note": "事後の補助集計。採点規則・正解は変えていない", "state_effect_classes": sorted(EFFECT),
           "state_effect_items": {"known": sorted(k for k in eff if items[k]["set"] == "known"), "new": sorted(k for k in eff if items[k]["set"] == "new")}}
    for setname in ("known", "new"):
        R_ = [r for r in rows if r["set"] == setname and r.get("state")]
        E_ = [r for r in R_ if r["item_key"] in eff]
        N_ = [r for r in R_ if r["item_key"] not in eff]
        d = {"llm_calls_state_effect": len(E_), "llm_state_same_effect": sum(1 for r in E_ if r["state"]["same_as_gold"]),
             "llm_calls_no_effect": len(N_), "llm_state_same_no_effect": sum(1 for r in N_ if r["state"]["same_as_gold"]),
             "llm_state_same_all": sum(1 for r in R_ if r["state"]["same_as_gold"]), "llm_calls": len(R_)}
        for ver in ("v0", "v0_plus_suff"):
            Q = [r for r in rr[ver] if r["set"] == setname]
            QE = [r for r in Q if r["item_key"] in eff]
            QN = [r for r in Q if r["item_key"] not in eff]
            d[f"rule_{ver}"] = {"items_state_effect": len(QE), "state_same_effect": sum(1 for r in QE if r["state"]["same_as_gold"]),
                                "items_no_effect": len(QN), "state_same_no_effect": sum(1 for r in QN if r["state"]["same_as_gold"]),
                                "abstained_no_effect": sum(1 for r in QN if r["abstained"]),
                                "exact_by_category": {c: f"{sum(1 for r in Q if r['cat'] == c and r['score']['exact'])}/{sum(1 for r in Q if r['cat'] == c)}"
                                                      for c in sorted({r['cat'] for r in Q})}}
        d["llm_exact_by_category"] = {c: f"{sum(1 for r in R_ if r['cat'] == c and r['score']['exact'])}/{sum(1 for r in R_ if r['cat'] == c)}"
                                      for c in sorted({r['cat'] for r in R_})}
        d["llm_errors"] = [{"call_id": r["call_id"], "item_key": r["item_key"], "rep": r["rep"], "utterance": r["utterance"],
                            "pred": [(e["kind"], e.get("item"), e.get("preferred"), e.get("over")) for e in r["pred"]],
                            "gold": [(g_["kind"], g_.get("item"), g_.get("preferred"), g_.get("over")) for g_ in r["gold"] if not g_.get("optional")],
                            "state_same": r["state"]["same_as_gold"], "weights_after": r["state"]["weights_after"], "weights_gold": r["state"]["weights_gold"],
                            "selection": r["selection"]} for r in R_ if not r["score"]["exact"]]
        out[setname] = d
    # 重みに入らない記録（操作目標・受容・条件付き・十分性・未対応・確認など。選択の辞書式の条件や終了に効く）も含めた一致
    def full_same(it, evs_like):
        r_ = apply_events(it, evs_like, "x")
        refs = [gold_state[it["key"]]] + [apply_events(it, [gold_to_llm(e, it["text"]) for e in alt if not e.get("optional")], "alt")
                                          for alt in (it.get("alternatives") or [])]
        for g_ in refs:      # 正解か、事前に列挙した許容解釈のどれかと同じ
            c_ = compare_states(g_, r_)
            if (c_["items_same"] and c_["comparisons_same"] and c_["statuses_same"] and c_["weights_same"]
                    and g_["after"]["other_kinds"] == r_["after"]["other_kinds"]):
                return True
        return False
    for setname in ("known", "new"):
        R_ = [r for r in rows if r["set"] == setname and r.get("state")]
        out[setname]["llm_records_same_incl_nonweight"] = sum(1 for r in R_ if full_same(items[r["item_key"]], r["raw_events"]))
        for ver in ("v0", "v0_plus_suff"):
            Q = [r for r in rr[ver] if r["set"] == setname]
            ro = load(R1 / "runs" / "rules" / "rule_outputs.json")
            out[setname][f"rule_{ver}"]["records_same_incl_nonweight"] = sum(
                1 for r in Q if full_same(items[r["item_key"]], [{"_rule_ev": e, "kind": e["kind"]} for e in ro[r["item_key"]][ver]
                                                                 if not e.get("informational") and not e.get("no_rule_matched")]))
    out["records_note"] = "records_same_incl_nonweight: 希望の集合・比較・状態・期待重みに加え、重みに入らない記録の種類（店の other）も、正解または事前に列挙した許容解釈の適用と同じ"
    jdump(rep / "r1_posthoc.json", out)
    print(json.dumps({k: {x: y for x, y in v.items() if x != "llm_errors"} if isinstance(v, dict) else v for k, v in out.items()}, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--run-id", default="pw-r1-20261214a")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    fn = globals().get("cmd_" + a.cmd)
    if fn is None:
        raise SystemExit(f"unknown command {a.cmd}")
    fn(a)


if __name__ == "__main__":
    main()
