"""公開希望の代理評価の補足（pw-evaluate-v26、評価側だけ・未採用。支援側へは戻さない）。evaluate25 の測定・読みはそのまま使い、時点と行為の区別だけを足す。

  時点     … 初期配置・発話時に見ていた案（seen）・直前の有効案（prev）・今回の案（now）の値を並べる。維持は seen からの増減で決める（prev だけと比べると、一度悪化した後の横ばいを『維持』と数える）
  不要     … 『なくていい・いらない』（求めていない）と『減らして・撤去して』（減らす要求）を分ける。求めていないものが減っても、実現と数えない
  交流     … 同じ範囲に机とベンチがある・机の近くにベンチがある・既存の交流場所の指標（向かい合うベンチ 2 台以上・6 席以上）を別の欄にする
値の水準（十分か）は決めない。
"""
import math
import re

REDUCE = re.compile(r"減ら|なくして|なくしたい|撤去|取り除|外して|狭く")
NEAR_TABLE_M = 3.5                                                           # 評価側の設定（未採用）。既存の『近く』の設定と同じ値
SEATS_PER_BENCH = 3


def act26(act, span):
    """unneeded（v25 では『不要・減らす』が 1 つ）を分ける。"""
    return act if act != "unneeded" else "reduce" if REDUCE.search(span or "") else "not_required"


def outcome26(v, act):
    """v: {initial, seen, prev, now}（同じ測り方の値）。now がなければ配置なし。"""
    ch = {k: None if v.get("now") is None or v.get(k) is None else round(v["now"] - v[k], 6) for k in ("initial", "seen", "prev")}
    if act in ("not_required", "sufficient"):
        return {"result": "対象外（実現を求めていない）", "change": ch}
    if v.get("now") is None:
        return {"result": "配置なし", "change": ch}
    n, s, p = v["now"], v["seen"], v["prev"]
    if act == "maintain":
        r = "基準の値が 0（維持を確かめられない）" if s <= 0 else "維持" if n >= s - 1e-9 else "悪化（今回）" if n < p - 1e-9 else "悪化のまま（横ばい）" if abs(n - p) <= 1e-9 else "悪化のまま（一部回復）"
    elif act == "reduce":
        r = "実現" if n < s - 1e-9 else "未達"
    else:
        r = ("実現" if n >= p - 1e-9 else "実現（今回は減った）") if n > s + 1e-9 else "悪化（今回）" if n < p - 1e-9 else "未達"
    return {"result": r, "change": ch}


def social26(state, rect):
    """範囲（矩形）の中の机とベンチ。既存の指標は公開の測定の値を呼ぶ側が渡す。"""
    ins = lambda o: rect[0] <= o["x"] < rect[2] and rect[1] <= o["z"] < rect[3]  # noqa: E731
    tb, bn = [o for o in state["objects"] if o["type"] == "table" and ins(o)], [o for o in state["objects"] if o["type"] == "bench" and ins(o)]
    near = [sum(1 for b in bn if math.hypot(b["x"] - t["x"], b["z"] - t["z"]) <= NEAR_TABLE_M) for t in tb]
    return {"tables": len(tb), "benches": len(bn), "seats": SEATS_PER_BENCH * len(bn), "both_in_range": bool(tb and bn), "benches_near_each_table": near, "table_with_2_benches_near": sum(1 for x in near if x >= 2)}
