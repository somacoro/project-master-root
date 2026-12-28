"""pw-dev-v29 の台本（無送信の統合確認だけに使う人工の発話と、I′ の応答の模擬）。実対話の発話・班の資料の文は使わない。"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v18_run as R18  # noqa: E402  読むだけ（台本の形・模擬の応答）

sys.argv = _ARGV
T, ACCEPT, ACC = R18.T, R18.ACCEPT, R18.ACC
N = {"type": "none", "labels": [], "logic": None, "text": None}
LB = lambda *a, logic=None: {"type": "label" if len(a) == 1 else "multi", "labels": list(a), "logic": logic, "text": None}  # noqa: E731
RL = lambda s: {"type": "relation", "labels": [], "logic": None, "text": s}  # noqa: E731
Q = lambda v, u, mode="total": {"value": v, "unit": u, "mode": mode}  # noqa: E731


def ev(t, item, span, d=None, scope=None, p="persistent", q=None, **k):
    return R18.mk(type=t, span=span, item=item, scope=scope or N, direction=d, persistence=p, quantity=q, **k)


C = LB("中央")
X0 = T("中央は広い芝生にしてほしいです。", [ev("wish", "lawn_area", "中央は広い芝生にしてほしい", "+", C)])
Y0 = T("中央は広い舗装にしてほしいです。", [ev("wish", "surf_paved", "中央は広い舗装にしてほしい", "+", C)])
X1 = T("中央に芝生が入ったのはいいですね。まだ足りないので中央の芝生をもっと広げて、西側に木を植えてほしいです。", [ev("affirmation", "lawn_area", "中央に芝生が入ったのはいいですね", None, C, "this_proposal"),
    ev("wish", "lawn_area", "まだ足りないので中央の芝生をもっと広げて", "+", C), ev("wish", "planted_trees", "西側に木を植えてほしい", "+", LB("西"))], "hold")
Y1 = T("中央の舗装がまだ足りません。芝生を一部残しつつ、中央に舗装を広げてほしいです。", [ev("retain_part", "lawn_area", "芝生を一部残しつつ", None, C, "until_changed"), ev("wish", "surf_paved", "中央に舗装を広げてほしい", "+", C)], "request_change")
X2 = T("中央の芝生は300㎡以上は残したいです。東側と西側に席がほしいです。", [ev("retain_part", "lawn_area", "中央の芝生は300㎡以上は残したい", None, C, "until_changed", Q(300, "㎡")), ev("wish", "seats", "東側と西側に席がほしい", "+", LB("東", "西"))], "hold")
Y2 = T("南側とトイレ周りにも舗装を入れてください。机は合計2台にしてほしいです。", [ev("op_request", "surf_paved", "南側とトイレ周りにも舗装を入れてください", "+", LB("南"), "this_turn"), ev("op_request", "surf_paved", "トイレ周りにも舗装を入れてください", "+", RL("トイレ周り"), "this_turn"),
                                                                             ev("wish", "table_count", "机は合計2台にしてほしい", "+", None, "persistent", Q(2, "台"))], "request_change")
X_TOL = T("今回は芝生が減ってもいいので、席を増やしてほしいです。", [ev("tolerance", "lawn_area", "今回は芝生が減ってもいい", "-", None, "this_turn"), ev("wish", "seats", "席を増やしてほしい", "+")], "hold")
Y_HARD = T("机は必ず1台は必要です。", [ev("wish", "table_count", "机は必ず1台は必要です", "+", None, "persistent", Q(1, "台"))], "request_change")
Y_IMPOSSIBLE = T("机は必ず9台は必要です。", [ev("wish", "table_count", "机は必ず9台は必要です", "+", None, "persistent", Q(9, "台"))])
Y_CMP = T("舗装より席を重視したいです。", [R18.mk(type="importance_comparison", span="舗装より席を重視したい", item=None, scope=N, persistence="persistent", comparison={"preferred": "seats", "over": "surf_paved", "form": "explicit"})], "hold")
SCRIPTS = {
    "flow": {"X": [X0, X1, X2, ACCEPT], "Y": [Y0, Y1, Y2, ACCEPT]},
    "hard": {"X": [X0, X_TOL, X1, ACCEPT], "Y": [Y0, Y_HARD, Y_CMP, ACCEPT]},
    "impossible": {"X": [X0, X1], "Y": [Y_IMPOSSIBLE, Y1]},
    "never": {"X": [X0, X1, X2, X1, X2, X1, X2], "Y": [Y0, Y1, Y2, Y1, Y2, Y1, Y2]},
    "short": {"X": [X0, ACCEPT], "Y": [Y0, ACCEPT]},
}


def textmap():
    return {t["text"]: t["evidence"] for sc in SCRIPTS.values() for ts in sc.values() for t in ts if t.get("text")}
