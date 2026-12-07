"""ステップ2の小例（二人・ベンチ 1〜3 台＋名前付きの露店）。初期確認の規模であり、研究全体の制限ではない。

各例が持つもの（どこへ渡すかを分ける）:
  public        … 支援側へ渡す: 公開条件（アンカー・在庫）、共有の初期配置（共有 ID）、各人の理想図の画像（画像だけ。JSON は渡さない）
  persons[p].ideal   … 利用者役・評価者だけ: 理想配置 JSON（画像の生成元）
  persons[p].private … 利用者役・評価者だけ: 評価用の非公開の許容条件（支援側へ渡さない）
  persons[p].policy  … 利用者役の反応の規則（台本。自然な利用者の行動の模擬ではない）
発話ごとに「構造化イベント（gold）」を併記し、構造化モードは gold を、日本語モードは発話を規則解釈して使う。
これらの例はステップ2の開発・初期確認に使う（比較評価には新しい例を作る）。ステップ1の確認例は使っていない。
"""
import math

from plaza_backend.spatial import geom

T12 = [{"id": "T1", "type": "tree", "x": 6.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 14.0, "z": 5.0}]


def _face(x, z, tx, tz):
    return round(geom.yaw_facing(x, z, tx, tz), 4)


# ------------------------------------------------------------------ gold（構造化イベント）を作る補助
def obj(i):
    return {"kind": "object", "id": i}


def slot(owner, uid, k):
    return {"kind": "slot", "id": f"{owner}:{uid}:s{k}", "type": "bench"}


def lin(lo=None, hi=None, source="stated", **kw):
    return dict({"lo": lo, "hi": hi, "unit": "m", "source": source}, **kw)


def ang(c, hw, source):
    return {"center": c, "halfwidth": hw, "period": 360.0, "unit": "deg", "source": source}


def dist_comps(subjs, ref, band):
    return [{"rel": {"type": "distance", "subject": s, "reference": ref}, "bands": {"distance_m": dict(band)}} for s in subjs]


def wish(actor, comps):
    return {"op": "add_wish", "actor": actor, "payload": {"components": comps}}


def g_facing(actor, members):
    return wish(actor, [{"rel": {"type": "facing_pair", "members": members},
                         "bands": {"offset_ab_deg": ang(0.0, 15.0, "system_criterion"), "offset_ba_deg": ang(0.0, 15.0, "system_criterion")}}])


def g_mirror(actor, members, kind="line_x"):
    return wish(actor, [{"rel": {"type": "mirror_group", "members": members, "axis": {"kind": kind, "value": None, "id": None}},
                         "bands": {"pos_residual_m": lin(hi=0.30, source="system_criterion"),
                                   "yaw_residual_deg": ang(0.0, 10.0, "system_criterion")}}])


def g_aligned(actor, members, axis):
    return wish(actor, [{"rel": {"type": "aligned", "members": members, "axis": axis},
                         "bands": {"spread_m": lin(hi=0.25, source="system_criterion")}}])


def g_orient(actor, subjs, c):
    return wish(actor, [{"rel": {"type": "orientation", "subject": s}, "bands": {"yaw_deg": ang(c, 22.5, "word_sector")}} for s in subjs])


def g_between(actor, subjs, a, b):
    return wish(actor, [{"rel": {"type": "between", "subject": s, "ends": [a, b]},
                         "bands": {"lateral_m": lin(hi=1.0, source="system_criterion"),
                                   "t_frac": {"lo": 0.2, "hi": 0.8, "unit": "frac", "source": "system_criterion"}}} for s in subjs])


def reaction(actor, response, pid="{current}"):
    return {"op": "reaction", "actor": actor, "payload": {"proposal_id": pid, "response": response}}


def g_shift(actor, layout, target, axis, sign, pid):
    v0 = {o["id"]: o for o in layout}[target][axis]
    band = lin(lo=round(v0 + 0.25, 4), hi=round(v0 + 1.0, 4), source="system_step_rule") if sign > 0 else \
        lin(lo=round(v0 - 1.0, 4), hi=round(v0 - 0.25, 4), source="system_step_rule")
    return {"op": "add_op_target", "actor": actor,
            "payload": {"components": [{"rel": {"type": "coord", "subject": obj(target), "axis": axis}, "bands": {f"{axis}_m": band}}],
                        "base": {"proposal_id": pid, "values": {f"{axis}_m": v0}}}}


def g_dist_step(actor, layout, target, ref_id, anchors, sign, pid):
    o = {o["id"]: o for o in layout}[target]
    a = {a["id"]: a for a in anchors}[ref_id]
    d0 = math.hypot(o["x"] - a["x"], o["z"] - a["z"])
    band = lin(lo=round(d0 + 0.25, 4), hi=round(d0 + 1.0, 4), source="system_step_rule") if sign > 0 else \
        lin(lo=round(max(d0 - 1.0, 0.0), 4), hi=round(d0 - 0.25, 4), source="system_step_rule")
    return {"op": "add_op_target", "actor": actor,
            "payload": {"components": [{"rel": {"type": "distance", "subject": obj(target), "reference": obj(ref_id)},
                                        "bands": {"distance_m": band}}],
                        "base": {"proposal_id": pid, "values": {"distance_m": round(d0, 4)}}}}


# ------------------------------------------------------------------ 非公開の許容条件（評価者・利用者役だけ）
def _P(layout, anchors):
    P = {a["id"]: {"x": a["x"], "z": a["z"], "yaw": a.get("yaw_deg") or 0.0} for a in anchors}
    for o in layout:
        P[o["id"]] = {"x": o["x"], "z": o["z"], "yaw": o["yaw_deg"]}
    return P


def _d(P, a, b):
    return math.hypot(P[a]["x"] - P[b]["x"], P[a]["z"] - P[b]["z"])


def _benches(layout):
    return [o["id"] for o in layout if o["type"] == "bench"]


def _facing_ok(P, a, b, tol=20.0):
    oa = abs(float(geom.wrap180(P[a]["yaw"] - geom.bearing_deg(P[b]["x"] - P[a]["x"], P[b]["z"] - P[a]["z"]))))
    ob = abs(float(geom.wrap180(P[b]["yaw"] - geom.bearing_deg(P[a]["x"] - P[b]["x"], P[a]["z"] - P[b]["z"]))))
    return oa <= tol and ob <= tol


def priv_agree(layout, anchors):
    P = _P(layout, anchors)
    bs = _benches(layout)
    return all(1.9 <= _d(P, b, "T1") <= 3.2 for b in bs) and _facing_ok(P, bs[0], bs[1])


def priv_sym(layout, anchors):
    """A（S2）: 3台がほぼ左右対称（どこかの南北線について、位置 0.4 m・向き 15° 以内）。"""
    P = _P(layout, anchors)
    bs = _benches(layout)
    for single in bs:
        a, b = [x for x in bs if x != single]
        c = (P[a]["x"] + P[b]["x"] + 2 * P[single]["x"]) / 4
        pos = max(math.hypot(P[a]["x"] + P[b]["x"] - 2 * c, P[a]["z"] - P[b]["z"]), abs(P[single]["x"] - c))
        yaw = max(abs(float(geom.wrap180(P[a]["yaw"] + P[b]["yaw"]))), abs(float(geom.wrap180(2 * P[single]["yaw"]))) / 2)
        if pos <= 0.4 and yaw <= 15.0:
            return True
    return False


def priv_near_t2_south(layout, anchors):
    P = _P(layout, anchors)
    return any(1.4 <= _d(P, b, "T2") <= 3.3 and abs(float(geom.wrap180(P[b]["yaw"] - 180.0))) <= 25.0 for b in _benches(layout))


def priv_stall_near(lim):
    def f(layout, anchors):
        return _d(_P(layout, anchors), "S1", "T1") <= lim
    return f


def priv_stall_far(lim):
    def f(layout, anchors):
        return _d(_P(layout, anchors), "S1", "T1") >= lim
    return f


def nearest_bench(layout, anchor, anchors):
    P = _P(layout, anchors)
    return min(_benches(layout), key=lambda b: (_d(P, b, anchor), b))


# ------------------------------------------------------------------ 例
def cases():
    C = []
    # ---- S1 一致: 二人とも「木1の両側で向かい合う2台」
    C.append({
        "case_id": "s2_agree", "kind": "一致",
        "purpose": "二人の希望が一致（木1から2〜3m・向かい合わせ）。初案で両者が受容することを確認",
        "anchors": T12, "inventory": [{"type": "bench", "count": 2, "interchangeable": True}],
        "initial": [{"id": "bench#1", "type": "bench", "x": 3.0, "z": 8.5, "yaw_deg": 180.0},
                    {"id": "bench#2", "type": "bench", "x": 17.0, "z": 1.5, "yaw_deg": 0.0}],
        "persons": {
            "A": {"ideal": [{"id": "b1", "type": "bench", "x": 6.0, "z": 7.5, "yaw_deg": 180.0},
                            {"id": "b2", "type": "bench", "x": 6.0, "z": 2.5, "yaw_deg": 0.0}],
                  "private": {"desc": "どちらのベンチも木1から1.9〜3.2m、互いに±20°以内で向き合う", "fn": priv_agree}},
            "B": {"ideal": [{"id": "b1", "type": "bench", "x": 3.6, "z": 5.0, "yaw_deg": 90.0},
                            {"id": "b2", "type": "bench", "x": 8.4, "z": 5.0, "yaw_deg": 270.0}],
                  "private": {"desc": "同上", "fn": priv_agree}},
        },
        "script": [
            {"phase": "input", "speaker": "A", "kind": "confirm", "match": {"type": "distance", "reference": "T1"},
             "note": "A は自分の理想図の候補のうち、木1との距離の2件を『希望どおり』と確認（画面操作）"},
            {"phase": "input", "speaker": "A", "text": "ベンチを向かい合わせたい", "uid": "uA1",
             "gold": lambda ctx: [g_facing("A", [obj("bench#1"), obj("bench#2")])]},
            {"phase": "input", "speaker": "B", "text": "どのベンチも木1から2〜3mにしたい", "uid": "uB1",
             "gold": lambda ctx: [wish("B", dist_comps([obj("bench#1"), obj("bench#2")], obj("T1"), lin(2.0, 3.0)))]},
            {"phase": "input", "speaker": "B", "text": "ベンチを向かい合わせたい", "uid": "uB2",
             "gold": lambda ctx: [g_facing("B", [obj("bench#1"), obj("bench#2")])]},
        ],
        "policy": {"A": [{"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}],
                   "B": [{"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}]},
        "max_rounds": 3,
    })
    # ---- S2 両立する違い: A は左右対称、B は木2のそばで南向きの1台
    C.append({
        "case_id": "s2_compatible", "kind": "両立する違い",
        "purpose": "A の対称（3台の群関係）と B の木2付近の1台は両立。B の選択・定性・相対訂正（もう少し右）を経て再提案",
        "anchors": T12, "inventory": [{"type": "bench", "count": 3, "interchangeable": True}],
        "initial": [{"id": "bench#1", "type": "bench", "x": 2.5, "z": 8.5, "yaw_deg": 180.0},
                    {"id": "bench#2", "type": "bench", "x": 10.0, "z": 1.5, "yaw_deg": 0.0},
                    {"id": "bench#3", "type": "bench", "x": 17.5, "z": 8.5, "yaw_deg": 180.0}],
        "persons": {
            "A": {"ideal": [{"id": "b1", "type": "bench", "x": 6.5, "z": 7.5, "yaw_deg": 180.0},
                            {"id": "b2", "type": "bench", "x": 13.5, "z": 7.5, "yaw_deg": 180.0},
                            {"id": "b3", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
                  "private": {"desc": "3台がほぼ左右対称（位置0.4m・向き15°）", "fn": priv_sym}},
            "B": {"ideal": [{"id": "b1", "type": "bench", "x": 15.0, "z": 7.3, "yaw_deg": 180.0},
                            {"id": "b2", "type": "bench", "x": 3.0, "z": 2.0, "yaw_deg": 30.0},
                            {"id": "b3", "type": "bench", "x": 9.0, "z": 8.6, "yaw_deg": 200.0}],
                  "private": {"desc": "どれか1台が木2から1.4〜3.3mで南向き（±25°）", "fn": priv_near_t2_south}},
        },
        "script": [
            {"phase": "input", "speaker": "A", "text": "ベンチを左右対称にしたい", "uid": "uA1",
             "gold": lambda ctx: [g_mirror("A", [obj("bench#1"), obj("bench#2"), obj("bench#3")])]},
            {"phase": "input", "speaker": "B", "text": "ベンチ1台を木2から1.5〜3mにしたい", "uid": "uB1",
             "gold": lambda ctx: [wish("B", dist_comps([slot("B", "uB1", 1)], obj("T2"), lin(1.5, 3.0)))]},
        ],
        "policy": {
            "A": [{"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}],
            "B": [{"round": 1, "select": ("nearest_bench", "T2"), "say": "このベンチは南向きがいい", "uid": "uB2",
                   "gold": lambda ctx: [g_orient("B", [obj(ctx["selected"])], 180.0), reaction("B", "request_change")]},
                  {"round": 2, "select": ("nearest_bench", "T2"), "say": "もう少し右", "uid": "uB3",
                   "gold": lambda ctx: [g_shift("B", ctx["layout"], ctx["selected"], "x", +1, ctx["pid"]), reaction("B", "request_change")]},
                  {"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}],
        },
        "max_rounds": 4,
    })
    # ---- S3 一部競合: 露店 S1 の木1からの距離で対立。ベンチの希望は両立。曖昧な発話・未対応の表現も含む
    C.append({
        "case_id": "s2_partial", "kind": "一部競合",
        "purpose": "露店S1の距離が対立（A 2.5m以内／B 5m以上）。妥協案→A の相対訂正→再提案→両者が受容（希望は変えない）",
        "anchors": T12, "inventory": [{"type": "bench", "count": 2, "interchangeable": True},
                                      {"type": "stall", "count": 1, "interchangeable": False, "ids": ["S1"]}],
        "initial": [{"id": "S1", "type": "stall", "x": 10.0, "z": 8.0, "yaw_deg": 180.0},
                    {"id": "bench#1", "type": "bench", "x": 4.0, "z": 1.5, "yaw_deg": 0.0},
                    {"id": "bench#2", "type": "bench", "x": 16.0, "z": 1.5, "yaw_deg": 0.0}],
        "persons": {
            "A": {"ideal": [{"id": "S1", "type": "stall", "x": 6.0, "z": 7.4, "yaw_deg": 180.0},
                            {"id": "b1", "type": "bench", "x": 9.0, "z": 2.0, "yaw_deg": 0.0},
                            {"id": "b2", "type": "bench", "x": 12.0, "z": 2.0, "yaw_deg": 0.0}],
                  "private": {"desc": "露店は木1から3.6m以内なら受け入れる", "fn": priv_stall_near(3.6)}},
            "B": {"ideal": [{"id": "S1", "type": "stall", "x": 12.0, "z": 8.0, "yaw_deg": 180.0},
                            {"id": "b1", "type": "bench", "x": 3.0, "z": 2.5, "yaw_deg": 0.0},
                            {"id": "b2", "type": "bench", "x": 17.0, "z": 2.0, "yaw_deg": 0.0}],
                  "private": {"desc": "露店は木1から2.9m以上なら受け入れる", "fn": priv_stall_far(2.9)}},
        },
        "script": [
            {"phase": "input", "speaker": "A", "text": "露店は木1から2.5m以内がいい", "uid": "uA1",
             "gold": lambda ctx: [wish("A", dist_comps([obj("S1")], obj("T1"), lin(hi=2.5)))]},
            {"phase": "input", "speaker": "A", "text": "ベンチを東西に一列に並べたい", "uid": "uA2",
             "gold": lambda ctx: [g_aligned("A", [obj("bench#1"), obj("bench#2")], "line_z")]},
            {"phase": "input", "speaker": "B", "text": "露店を木1から5m以上離したい", "uid": "uB1",
             "gold": lambda ctx: [wish("B", dist_comps([obj("S1")], obj("T1"), lin(lo=5.0)))]},
            {"phase": "input", "speaker": "B", "text": "ベンチは北向きがいい", "uid": "uB2", "expect": "clarification",
             "gold": lambda ctx: [{"op": "record_clarification", "actor": "B", "payload": {"reason": "ambiguous_bench"}}]},
            {"phase": "input", "speaker": "B", "text": "どのベンチも北向きがいい", "uid": "uB3",
             "gold": lambda ctx: [g_orient("B", [obj("bench#1"), obj("bench#2")], 0.0)]},
            {"phase": "input", "speaker": "B", "text": "ベンチの並びは不規則がよい", "uid": "uB4", "expect": "unsupported",
             "gold": lambda ctx: [{"op": "record_unsupported", "actor": "B", "payload": {}}]},
        ],
        "policy": {
            "A": [{"if_private": True, "say": "これでいい"},
                  {"else": True, "say": "露店を木1にもう少し近づけて", "uid": "uA{r}",
                   "gold": lambda ctx: [g_dist_step("A", ctx["layout"], "S1", "T1", T12, -1, ctx["pid"]), reaction("A", "request_change")]}],
            "B": [{"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}],
        },
        "max_rounds": 4,
    })
    # ---- S4 不可条件が両立しない → 未合意・条件の確認 → B が不可条件を取り消し → 再提案
    C.append({
        "case_id": "s2_hard_withdraw", "kind": "不可条件の両立不能（取り消しあり）",
        "purpose": "A『2m以上は絶対に離さないで』と B『5m未満は絶対に嫌』は両立しない → 案を出さず条件の確認 → B が取り消して希望帯へ → 再提案",
        "anchors": T12, "inventory": [{"type": "bench", "count": 1, "interchangeable": True},
                                      {"type": "stall", "count": 1, "interchangeable": False, "ids": ["S1"]}],
        "initial": [{"id": "S1", "type": "stall", "x": 10.0, "z": 8.0, "yaw_deg": 180.0},
                    {"id": "bench#1", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
        "persons": {
            "A": {"ideal": [{"id": "S1", "type": "stall", "x": 6.0, "z": 6.8, "yaw_deg": 180.0},
                            {"id": "b1", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
                  "private": {"desc": "露店は木1から2.0m以内", "fn": priv_stall_near(2.0)}},
            "B": {"ideal": [{"id": "S1", "type": "stall", "x": 12.5, "z": 8.0, "yaw_deg": 180.0},
                            {"id": "b1", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
                  "private": {"desc": "（取り消し後）どこでも受け入れる", "fn": lambda layout, anchors: True}},
        },
        "script": [
            {"phase": "input", "speaker": "A", "text": "露店を木1から2m以上は絶対に離さないで", "uid": "uA1",
             "gold": lambda ctx: [{"op": "add_hard_limit", "actor": "A", "payload": {"components": dist_comps([obj("S1")], obj("T1"), lin(hi=2.0))}}]},
            {"phase": "input", "speaker": "B", "text": "露店が木1から5m未満なのは絶対に嫌", "uid": "uB1",
             "gold": lambda ctx: [{"op": "add_hard_limit", "actor": "B", "payload": {"components": dist_comps([obj("S1")], obj("T1"), lin(lo=5.0))}}]},
        ],
        "policy": {
            "A": [{"if_no_layout": True, "say": "考えさせて"}, {"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}],
            "B": [{"round": 1, "say": "さっきの絶対の条件は取り消します", "uid": "uB2",
                   "gold": lambda ctx: [{"op": "withdraw_hard_limit", "actor": "B", "limit_id": "B:h001"}, reaction("B", "request_change")]},
                  {"round": 1, "say": "露店は木1から5m以上がいい", "uid": "uB3",
                   "gold": lambda ctx: [wish("B", dist_comps([obj("S1")], obj("T1"), lin(lo=5.0))), reaction("B", "request_change")]},
                  {"if_private": True, "say": "これでいい"}],
        },
        "max_rounds": 3,
    })
    # ---- S5 不可条件が両立しないまま上限
    C.append({
        "case_id": "s2_hard_keep", "kind": "不可条件の両立不能（上限で終了）",
        "purpose": "両者が不可条件を変えない → 案を出せないまま上限で終了（未合意の理由を記録）",
        "anchors": T12, "inventory": [{"type": "bench", "count": 1, "interchangeable": True},
                                      {"type": "stall", "count": 1, "interchangeable": False, "ids": ["S1"]}],
        "initial": [{"id": "S1", "type": "stall", "x": 10.0, "z": 8.0, "yaw_deg": 180.0},
                    {"id": "bench#1", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
        "persons": {
            "A": {"ideal": [{"id": "S1", "type": "stall", "x": 6.0, "z": 6.8, "yaw_deg": 180.0},
                            {"id": "b1", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
                  "private": {"desc": "露店は木1から2.0m以内", "fn": priv_stall_near(2.0)}},
            "B": {"ideal": [{"id": "S1", "type": "stall", "x": 12.5, "z": 8.0, "yaw_deg": 180.0},
                            {"id": "b1", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
                  "private": {"desc": "露店は木1から5.0m以上", "fn": priv_stall_far(5.0)}},
        },
        "script": [
            {"phase": "input", "speaker": "A", "text": "露店を木1から2m以上は絶対に離さないで", "uid": "uA1",
             "gold": lambda ctx: [{"op": "add_hard_limit", "actor": "A", "payload": {"components": dist_comps([obj("S1")], obj("T1"), lin(hi=2.0))}}]},
            {"phase": "input", "speaker": "B", "text": "露店が木1から5m未満なのは絶対に嫌", "uid": "uB1",
             "gold": lambda ctx: [{"op": "add_hard_limit", "actor": "B", "payload": {"components": dist_comps([obj("S1")], obj("T1"), lin(lo=5.0))}}]},
        ],
        "policy": {"A": [{"if_no_layout": True, "say": "考えさせて"}], "B": [{"if_no_layout": True, "say": None}]},
        "max_rounds": 2,
    })
    return C


# 曖昧・三者関係・相対訂正の単発の解釈例（セッションとは別に、規則解釈の入出力を保存する）
PARSE_EXAMPLES = [
    {"id": "px_between", "speaker": "A", "text": "ベンチ1台を木1と木2の間に置きたい", "selected": None, "expect": "ok",
     "note": "三者関係の代表例（between）"},
    {"id": "px_tree_ambiguous", "speaker": "A", "text": "ベンチを木から3mにしたい", "selected": None, "expect": "clarification",
     "note": "木が2本・ベンチが複数で、どちらも決まらない"},
    {"id": "px_rel_far_nearest", "speaker": "B", "text": "木からもう少し離して", "selected": "bench#1", "expect": "ok",
     "note": "選択中のベンチの基準案で最寄りの木が1.0m以上の差で一意 → その木（規則を記録）"},
    {"id": "px_rel_no_target", "speaker": "B", "text": "もう少し右", "selected": None, "expect": "clarification",
     "note": "対象が選ばれていない"},
    {"id": "px_rel_left", "speaker": "A", "text": "ベンチ2をもう少し左へ", "selected": None, "expect": "ok", "note": "番号で指定"},
    {"id": "px_importance", "speaker": "A", "text": "さっきの希望が一番大事", "selected": None, "expect": "ok", "note": "直前の希望の重要度"},
    {"id": "px_accept_cond", "speaker": "B", "text": "露店は木1から4mまでなら受け入れられる", "selected": None, "expect": "ok",
     "note": "許容条件（希望帯とは別の記録）"},
    {"id": "px_unknown", "speaker": "A", "text": "なんかいい感じにして", "selected": None, "expect": "no_match", "note": "対応外 → 状態を更新しない"},
    # 2026-12-05 追加（開発中の解釈の誤りを見つけて直した表現。dev_changes.md の C7・C8）
    {"id": "px_negation_band", "speaker": "B", "text": "露店は木1から2m以内は嫌", "selected": None, "expect": "clarification",
     "note": "否定 → 補集合（2m超）や不可条件へ読み替えず確認（修正前は「2m以内の希望」と逆に解釈していた）"},
    {"id": "px_negation_symmetry", "speaker": "A", "text": "ベンチは左右対称じゃなくていい", "selected": None, "expect": "clarification",
     "note": "否定 → 確認（修正前は「左右対称の希望」と逆に解釈していた）"},
    {"id": "px_rotate_relative", "speaker": "A", "text": "ベンチ1をもう少し右に向けて", "selected": None, "expect": "unsupported",
     "note": "向きの相対訂正は未対応として記録し、移動に読み替えない（修正前は +x の移動と解釈していた）"},
]
