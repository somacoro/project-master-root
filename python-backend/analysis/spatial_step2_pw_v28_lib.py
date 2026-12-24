"""pw-dev-v28 の共通の部品: 環境、人工の発話を解釈と人物別記録に通す、保存応答での採点（1 条件 = 1 プロセス）。無送信。"""
import copy
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v28 as M  # noqa: E402
import spatial_step2_pw_v25_sim as SM  # noqa: E402  読むだけ（環境・旧い対話の状態の読み込み）
import spatial_step2_pw_v26_lib as L26  # noqa: E402  読むだけ（保存応答・欄を絞る関数）

sys.argv = _ARGV
from plaza_backend.consensus_w2.wishset2 import scope_key  # noqa: E402
from plaza_backend.consensus_w26 import interpret26 as I26  # noqa: E402
from plaza_backend.consensus_w28 import downstream28 as DS28  # noqa: E402
from plaza_backend.consensus_w28 import interpret28 as I28  # noqa: E402
from plaza_backend.consensus_w28 import origin28 as OR  # noqa: E402

V, PERSONS, KB = M.V, SM.PERSONS, SM.EN.KB
RULES26, RULES28 = dict(I26.RULES26_ON), dict(I28.RULES28_ON)
RULES28_ORIGIN_ONLY = {k: k == "origin" for k in I28.RULES28_KEYS}                     # 受け側の修正なし（v26・v27 と同じ解釈）で、由来の分類だけを付ける
env = L26.env
TX = lambda t="none", s=None: {"type": t, "labels": [], "logic": None, "text": s}  # noqa: E731
LB = lambda *a, logic=None: {"type": "label" if len(a) == 1 else "multi", "labels": list(a), "logic": logic, "text": None}  # noqa: E731
Q = lambda v, u, mode="total", bound=None: dict({"value": v, "unit": u, "mode": mode}, **({"bound": bound} if bound else {}))  # noqa: E731


def ev(t, item, span, d=None, p="persistent", scope=None, **k):
    return dict({"type": t, "span": span, "item": item, "scope": scope or TX(), "direction": d, "persistence": p, "change_marker": False, "understanding": "full"}, **k)


W = lambda item, span, d="+", **k: ev("wish", item, span, d, **k)  # noqa: E731


def dialogue(turns, rules28=None, rules26=None, rule="2", select=False, row_hook=None):
    """turns: [(人物, 巡, 発話, 根拠)]。巡 k の発話は、保存済みの FH の案 Pk を見た後に置く。戻り値: 処理の記録。"""
    src = SM.source_state()
    us = [{"utterance_id": f"round{k}-{p}", "person": p, "round": k, "text": text, "about": f"P{k:03d}" if k else "P000"} for p, k, text, _ in turns]
    st = {"utterances": us, "proposals": src["proposals"]}
    return DS28.run_downstream28(env(), KB.INT12, st, {f"round{k}-{p}": json.dumps({"evidence": e}, ensure_ascii=False) for p, k, _, e in turns}, select=select, origin="mock", row_hook=row_hook, rules26=dict(RULES26 if rules26 is None else rules26), rules28=dict(rules28 or RULES28), selection_rule=rule)


def events(rec, uid=None):
    return [x["event"] for x in rec["event_log"]["events"] if uid is None or x["event"].get("utterance_id") == uid]


def view(rec, person="X"):
    """最後の巡の後の、有効な希望・下限・上限・記録の短い一覧。"""
    d = rec["rounds"][-1]["records_after"][person]
    ex = rec["records_export"][person]
    return {"weights": d.get("weights_B"), "active": sorted(d.get("active_wish_keys") or []),
            "levels": sorted([r["item"], (r.get("detail") or {}).get("scope_key") or r.get("scope_key"), r.get("value") if r.get("value") is not None else (r.get("detail") or {}).get("value"), (r.get("origin28") or {}).get("cls"), r["status"]] for r in ex if r["type"] == "level"),
            "types": sorted({r["type"] for r in ex})}


def receiver(rec, uid):
    return next(x["receiver28"] for x in rec["interpretation"] if x["utterance_id"] == uid)
