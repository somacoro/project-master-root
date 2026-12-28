"""pw-dev-v31 の台本（無送信の確認だけに使う人工の発話と、I′ の応答の模擬）。v29 の台本に、比較・当巡の優先・条件つきの譲歩・再要求・名指しの操作・明示の必須を 1 つの対話に含む compare を足す。
実対話の発話・班の資料の文は使わない。I′ の実の抽出の精度は、この台本では確かめられない。"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import spatial_step2_pw_v29_script as S29  # noqa: E402  読むだけ

T, ACC, ACCEPT, ev, LB, N, Q, C, mk = S29.T, S29.ACC, S29.ACCEPT, S29.ev, S29.LB, S29.N, S29.Q, S29.C, S29.R18.mk


def cmp_(t, span, a, b, p, form="explicit", **k):
    return mk(type=t, span=span, item=None, scope=N, persistence=p, comparison={"preferred": a, "over": b, "form": form}, **k)


X0 = T("中央は広い芝生にしてほしいです。席もほしいです。", [ev("wish", "lawn_area", "中央は広い芝生にしてほしい", "+", C), ev("wish", "seats", "席もほしい", "+")])
Y0 = T("中央は広い舗装にしてほしいです。机もほしいです。", [ev("wish", "surf_paved", "中央は広い舗装にしてほしい", "+", C), ev("wish", "table_count", "机もほしい", "+")])
# 継続の比較と、比較で劣る側の再要求が同じ発話にある（補正の除外の規則が働く形）
X1 = T("芝生より席を重視したいです。ただ、中央の芝生もまだ足りないので、もっと広げてほしいです。", [cmp_("importance_comparison", "芝生より席を重視したい", "seats", "lawn_area", "persistent"), ev("wish", "lawn_area", "中央の芝生もまだ足りないので、もっと広げて", "+", C)], "request_change")
# 明示の必須・条件つきの譲歩（評価の緩和は 4 条件で同じ）・相手側の継続の比較
Y1 = T("机は必ず1台は必要です。席が増えるなら舗装は少し減ってもいいです。舗装より机を重視したいです。", [ev("wish", "table_count", "机は必ず1台は必要です", "+", None, "persistent", Q(1, "台")),
    cmp_("conditional_concession", "席が増えるなら舗装は少し減ってもいい", "seats", "surf_paved", "conditional", "indirect", concession={"decrease_of": "surf_paved", "magnitude_word": "少し"}, condition_text="席が増えるなら"),
    cmp_("importance_comparison", "舗装より机を重視したい", "table_count", "surf_paved", "persistent")], "request_change")
# 当巡だけの優先（継続の比較と逆向き）と、名指しの移動
X2 = T("今回は席より芝生を優先してほしいです。ベンチ1を、西側へ移してほしいです。", [cmp_("situational_priority", "今回は席より芝生を優先してほしい", "lawn_area", "seats", "this_turn"),
    ev("op_request", "seats", "ベンチ1を、西側へ移してほしい", None, LB("西"), "this_turn", object_text="ベンチ", object_id_text="ベンチ1")], "request_change")
# 譲歩の後の言い直し（F1 との処理差の確認用）と、比較の相手が評価の項目にない比較（保留）
Y2 = T("やっぱり中央の舗装はこのまま残したいです。ステージより机を重視したいです。", [ev("wish", "surf_paved", "やっぱり中央の舗装はこのまま残したい", "maintain", C, change_marker=True),
    cmp_("importance_comparison", "ステージより机を重視したい", "table_count", "stage_count", "persistent")], "hold")
SCRIPTS = dict(S29.SCRIPTS, compare={"X": [X0, X1, X2, ACCEPT], "Y": [Y0, Y1, Y2, ACCEPT]})


def textmap():
    return {t["text"]: t["evidence"] for sc in SCRIPTS.values() for ts in sc.values() for t in ts if t.get("text")}
