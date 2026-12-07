"""ステップ2 v2 の無料開発例（2026-12-06）。公開欄と私的欄を分けて持つ。

  public  … 支援側へ渡す: 固定木・在庫（可動ベンチの台数）・共有 ID の公開初期配置・人物一覧・ラウンド上限。
            公開仕様（spec）はこの欄だけから作る（私的理想の件数・座標・ID から補完しない）。
  private[p] … 利用者役 P_p と評価者 E だけ: 理想配置 JSON（理想図の生成元）、私的条件（desc と判定関数）、
            入力段階の台本（script）とラウンドの反応規則（policy）、診断用の構造化操作（gold）。
規模は確認前の推奨案（研究計画 next-implementation）に合わせ、2人・可動ベンチ2〜3台・固定木2本・追加削除なし。研究全体の上限ではない。
v1（spatial_step2_cases.py、12/5 の旧情報条件）の例を新条件へ移したもので、露店は使わず、競合はベンチ1（共有 ID）で作った。
これらは開発例で、比較の未見評価には使わない。台本の利用者役は自然な利用者の模擬ではない。
"""
import copy
import math

from plaza_backend.spatial import geom

import spatial_step2_cases as V1C   # gold を作る補助（obj・slot・lin・ang・dist_comps・wish・g_*）を再利用（v1 は変更しない）

T12 = [{"id": "T1", "type": "tree", "x": 6.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 14.0, "z": 5.0}]
obj, slot, lin, ang, dist_comps, wish = V1C.obj, V1C.slot, V1C.lin, V1C.ang, V1C.dist_comps, V1C.wish
RESP_WORDS = {"これでいい": "accept", "保留": "hold", "考えさせて": "hold"}


def reaction(actor, response):
    return {"op": "reaction", "actor": actor, "payload": {"proposal_id": "{current}", "response": response}}


def _P(layout, anchors):
    P = {a["id"]: {"x": a["x"], "z": a["z"], "yaw": a.get("yaw_deg") or 0.0} for a in anchors}
    for o in layout:
        P[o["id"]] = {"x": o["x"], "z": o["z"], "yaw": o["yaw_deg"]}
    return P


def _d(P, a, b):
    return math.hypot(P[a]["x"] - P[b]["x"], P[a]["z"] - P[b]["z"])


def priv_bench1_near(lim):
    def f(layout, anchors):
        return _d(_P(layout, anchors), "bench#1", "T1") <= lim
    f.__name__ = f"bench1_T1_le_{lim}"
    return f


def priv_bench1_far(lim):
    def f(layout, anchors):
        return _d(_P(layout, anchors), "bench#1", "T1") >= lim
    f.__name__ = f"bench1_T1_ge_{lim}"
    return f


def priv_any(layout, anchors):
    return True


def select_fn(sel, layout, anchors):
    kind, arg = sel
    if kind == "nearest_bench":
        return V1C.nearest_bench(layout, arg, anchors)
    raise ValueError(kind)


def g_dist_step_obj(actor, layout, target, ref_id, sign, pid):
    return V1C.g_dist_step(actor, layout, target, ref_id, T12, sign, pid)


def cases():
    C = []
    # ---- d1 一致
    C.append({
        "case_id": "d1_agree", "kind": "一致", "purpose": "数値（約2.5m／2〜3m）と定性（向かい合わせ）の公開発話から、初案で両者が受容",
        "public": {"anchors": T12, "inventory": [{"type": "bench", "count": 2, "interchangeable": True}],
                   "initial": [{"id": "bench#1", "type": "bench", "x": 3.0, "z": 8.5, "yaw_deg": 180.0},
                               {"id": "bench#2", "type": "bench", "x": 17.0, "z": 1.5, "yaw_deg": 0.0}],
                   "persons": ["A", "B"], "max_rounds": 3},
        "private": {
            "A": {"ideal": [{"id": "b1", "type": "bench", "x": 6.0, "z": 7.5, "yaw_deg": 180.0},
                            {"id": "b2", "type": "bench", "x": 6.0, "z": 2.5, "yaw_deg": 0.0}],
                  "conditions": {"desc": "どちらのベンチも木1から1.9〜3.2m、互いに±20°以内で向き合う", "fn": V1C.priv_agree},
                  "script": [{"say": "どのベンチも木1から2.5mくらいがいい",
                              "gold": lambda c: [wish("A", dist_comps([obj("bench#1"), obj("bench#2")], obj("T1"),
                                                                    lin(2.25, 2.75, source="stated_value_with_system_criterion", stated_value=2.5)))]},
                             {"say": "ベンチを向かい合わせたい", "gold": lambda c: [V1C.g_facing("A", [obj("bench#1"), obj("bench#2")])]}],
                  "policy": [{"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}]},
            "B": {"ideal": [{"id": "b1", "type": "bench", "x": 3.6, "z": 5.0, "yaw_deg": 90.0},
                            {"id": "b2", "type": "bench", "x": 8.4, "z": 5.0, "yaw_deg": 270.0}],
                  "conditions": {"desc": "同上（木1から1.9〜3.2m、向き合う）", "fn": V1C.priv_agree},
                  "script": [{"say": "どのベンチも木1から2〜3mにしたい",
                              "gold": lambda c: [wish("B", dist_comps([obj("bench#1"), obj("bench#2")], obj("T1"), lin(2.0, 3.0)))]},
                             {"say": "ベンチを向かい合わせたい", "gold": lambda c: [V1C.g_facing("B", [obj("bench#1"), obj("bench#2")])]}],
                  "policy": [{"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}]}},
    })
    # ---- d2 両立する違い（群の対称・存在量化のスロット・選択・定性・相対訂正）
    C.append({
        "case_id": "d2_compatible", "kind": "両立する違い",
        "purpose": "A の左右対称（3台の群）と B の木2付近の1台（スロット）は両立。B の選択・南向き・もう少し右を経て再提案",
        "public": {"anchors": T12, "inventory": [{"type": "bench", "count": 3, "interchangeable": True}],
                   "initial": [{"id": "bench#1", "type": "bench", "x": 2.5, "z": 8.5, "yaw_deg": 180.0},
                               {"id": "bench#2", "type": "bench", "x": 10.0, "z": 1.5, "yaw_deg": 0.0},
                               {"id": "bench#3", "type": "bench", "x": 17.5, "z": 8.5, "yaw_deg": 180.0}],
                   "persons": ["A", "B"], "max_rounds": 4},
        "private": {
            "A": {"ideal": [{"id": "b1", "type": "bench", "x": 6.5, "z": 7.5, "yaw_deg": 180.0},
                            {"id": "b2", "type": "bench", "x": 13.5, "z": 7.5, "yaw_deg": 180.0},
                            {"id": "b3", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
                  "conditions": {"desc": "3台がほぼ左右対称（位置0.4m・向き15°）", "fn": V1C.priv_sym},
                  "script": [{"say": "ベンチを左右対称にしたい",
                              "gold": lambda c: [V1C.g_mirror("A", [obj("bench#1"), obj("bench#2"), obj("bench#3")])]}],
                  "policy": [{"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}]},
            "B": {"ideal": [{"id": "b1", "type": "bench", "x": 15.0, "z": 7.3, "yaw_deg": 180.0},
                            {"id": "b2", "type": "bench", "x": 3.0, "z": 2.0, "yaw_deg": 30.0},
                            {"id": "b3", "type": "bench", "x": 9.0, "z": 8.6, "yaw_deg": 200.0}],
                  "conditions": {"desc": "どれか1台が木2から1.4〜3.3mで南向き（±25°）", "fn": V1C.priv_near_t2_south},
                  "script": [{"say": "ベンチ1台を木2から1.5〜3mにしたい",
                              "gold": lambda c: [wish("B", dist_comps([slot("B", "u", 1)], obj("T2"), lin(1.5, 3.0)))]}],
                  "policy": [{"round": 1, "select": ("nearest_bench", "T2"), "say": "このベンチは南向きがいい",
                              "gold": lambda c: [V1C.g_orient("B", [obj(c["selected"])], 180.0), reaction("B", "request_change")]},
                             {"round": 2, "select": ("nearest_bench", "T2"), "say": "もう少し右",
                              "gold": lambda c: [V1C.g_shift("B", c["layout"], c["selected"], "x", +1, c["pid"]),
                                                 reaction("B", "request_change")]},
                             {"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}]}},
    })
    # ---- d3 一部競合（ベンチ1の距離で対立。群の一列・三者関係・曖昧・未対応・相対訂正）
    C.append({
        "case_id": "d3_partial", "kind": "一部競合",
        "purpose": "ベンチ1の木1からの距離が対立（A 2.5m以内／B 5m以上）。妥協案→A の相対訂正→再提案。曖昧・未対応・三者関係・群を含む",
        "public": {"anchors": T12, "inventory": [{"type": "bench", "count": 3, "interchangeable": True}],
                   "initial": [{"id": "bench#1", "type": "bench", "x": 10.0, "z": 8.5, "yaw_deg": 180.0},
                               {"id": "bench#2", "type": "bench", "x": 4.0, "z": 1.5, "yaw_deg": 0.0},
                               {"id": "bench#3", "type": "bench", "x": 16.0, "z": 1.5, "yaw_deg": 0.0}],
                   "persons": ["A", "B"], "max_rounds": 4},
        "private": {
            "A": {"ideal": [{"id": "b1", "type": "bench", "x": 6.0, "z": 7.3, "yaw_deg": 0.0},
                            {"id": "b2", "type": "bench", "x": 9.0, "z": 7.3, "yaw_deg": 0.0},
                            {"id": "b3", "type": "bench", "x": 12.0, "z": 7.3, "yaw_deg": 0.0}],
                  "conditions": {"desc": "ベンチ1が木1から3.6m以内なら受け入れる", "fn": priv_bench1_near(3.6)},
                  "script": [{"say": "ベンチ1は木1から2.5m以内がいい",
                              "gold": lambda c: [wish("A", dist_comps([obj("bench#1")], obj("T1"), lin(hi=2.5)))]},
                             {"say": "ベンチを東西に一列に並べたい",
                              "gold": lambda c: [V1C.g_aligned("A", [obj("bench#1"), obj("bench#2"), obj("bench#3")], "line_z")]}],
                  "policy": [{"if_private": True, "say": "これでいい"},
                             {"else": True, "say": "ベンチ1を木1にもう少し近づけて",
                              "gold": lambda c: [g_dist_step_obj("A", c["layout"], "bench#1", "T1", -1, c["pid"]),
                                                 reaction("A", "request_change")]}]},
            "B": {"ideal": [{"id": "b1", "type": "bench", "x": 12.5, "z": 8.0, "yaw_deg": 0.0},
                            {"id": "b2", "type": "bench", "x": 10.0, "z": 5.5, "yaw_deg": 0.0},
                            {"id": "b3", "type": "bench", "x": 3.0, "z": 2.0, "yaw_deg": 0.0}],
                  "conditions": {"desc": "ベンチ1が木1から2.9m以上なら受け入れる", "fn": priv_bench1_far(2.9)},
                  "script": [{"say": "ベンチ1を木1から5m以上離したい",
                              "gold": lambda c: [wish("B", dist_comps([obj("bench#1")], obj("T1"), lin(lo=5.0)))]},
                             {"say": "ベンチは北向きがいい",
                              "gold": lambda c: [{"op": "record_clarification", "actor": "B", "payload": {"reason": "ambiguous_bench"}}]},
                             {"say": "どのベンチも北向きがいい",
                              "gold": lambda c: [V1C.g_orient("B", [obj("bench#1"), obj("bench#2"), obj("bench#3")], 0.0)]},
                             {"say": "ベンチ2を木1と木2の間に置きたい",
                              "gold": lambda c: [V1C.g_between("B", [obj("bench#2")], obj("T1"), obj("T2"))]},
                             {"say": "ベンチの並びは不規則がよい",
                              "gold": lambda c: [{"op": "record_unsupported", "actor": "B", "payload": {}}]}],
                  "policy": [{"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}]}},
    })
    # ---- d4 不可条件の矛盾 → 撤回 → 再提案
    hardA = lambda c: [{"op": "add_hard_limit", "actor": "A", "payload": {"components": dist_comps([obj("bench#1")], obj("T1"), lin(hi=2.0))}}]
    hardB = lambda c: [{"op": "add_hard_limit", "actor": "B", "payload": {"components": dist_comps([obj("bench#1")], obj("T1"), lin(lo=5.0))}}]
    C.append({
        "case_id": "d4_hard_withdraw", "kind": "不可条件の矛盾（撤回あり）",
        "purpose": "A『2m以上は絶対に離さないで』と B『5m未満は絶対に嫌』は区間が重ならない（確認できた矛盾）→ 案なし → B が撤回し希望へ → 再提案",
        "public": {"anchors": T12, "inventory": [{"type": "bench", "count": 2, "interchangeable": True}],
                   "initial": [{"id": "bench#1", "type": "bench", "x": 10.0, "z": 8.0, "yaw_deg": 180.0},
                               {"id": "bench#2", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
                   "persons": ["A", "B"], "max_rounds": 3},
        "private": {
            "A": {"ideal": [{"id": "b1", "type": "bench", "x": 6.0, "z": 6.8, "yaw_deg": 180.0},
                            {"id": "b2", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
                  "conditions": {"desc": "ベンチ1は木1から2.0m以内", "fn": priv_bench1_near(2.0)},
                  "script": [{"say": "ベンチ1を木1から2m以上は絶対に離さないで", "gold": hardA}],
                  "policy": [{"if_no_layout": True, "say": "考えさせて"}, {"if_private": True, "say": "これでいい"}, {"else": True, "say": "保留"}]},
            "B": {"ideal": [{"id": "b1", "type": "bench", "x": 12.5, "z": 8.0, "yaw_deg": 180.0},
                            {"id": "b2", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
                  "conditions": {"desc": "（撤回後）どこでも受け入れる", "fn": priv_any},
                  "script": [{"say": "ベンチ1が木1から5m未満なのは絶対に嫌", "gold": hardB}],
                  "policy": [{"round": 1, "say": "さっきの絶対の条件は取り消します",
                              "gold": lambda c: [{"op": "withdraw_hard_limit", "actor": "B", "limit_id": "B:h001"}, reaction("B", "request_change")]},
                             {"round": 1, "say": "ベンチ1は木1から5m以上がいい",
                              "gold": lambda c: [wish("B", dist_comps([obj("bench#1")], obj("T1"), lin(lo=5.0))), reaction("B", "request_change")]},
                             {"if_private": True, "say": "これでいい"}]}},
    })
    # ---- d5 不可条件の矛盾のまま上限
    C.append({
        "case_id": "d5_hard_keep", "kind": "不可条件の矛盾（上限で終了）",
        "purpose": "不可条件を変えない → 確認できた矛盾として案を出さず、上限で終了（不能の断定は区間の矛盾に限る）",
        "public": {"anchors": T12, "inventory": [{"type": "bench", "count": 2, "interchangeable": True}],
                   "initial": [{"id": "bench#1", "type": "bench", "x": 10.0, "z": 8.0, "yaw_deg": 180.0},
                               {"id": "bench#2", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
                   "persons": ["A", "B"], "max_rounds": 2},
        "private": {
            "A": {"ideal": [{"id": "b1", "type": "bench", "x": 6.0, "z": 6.8, "yaw_deg": 180.0},
                            {"id": "b2", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
                  "conditions": {"desc": "ベンチ1は木1から2.0m以内", "fn": priv_bench1_near(2.0)},
                  "script": [{"say": "ベンチ1を木1から2m以上は絶対に離さないで", "gold": hardA}],
                  "policy": [{"if_no_layout": True, "say": "考えさせて"}]},
            "B": {"ideal": [{"id": "b1", "type": "bench", "x": 12.5, "z": 8.0, "yaw_deg": 180.0},
                            {"id": "b2", "type": "bench", "x": 10.0, "z": 2.0, "yaw_deg": 0.0}],
                  "conditions": {"desc": "ベンチ1は木1から5.0m以上", "fn": priv_bench1_far(5.0)},
                  "script": [{"say": "ベンチ1が木1から5m未満なのは絶対に嫌", "gold": hardB}],
                  "policy": [{"if_no_layout": True, "say": None}]}},
    })
    return C


# ------------------------------------------------------------------ 確認用の私的情報の差し替え（公開欄は変えない）
def mirror_ideal(ideal, width=20.0):
    return [dict(o, x=round(width - o["x"], 4), yaw_deg=round(float(geom.wrap180(-o["yaw_deg"])) % 360.0, 4)) for o in ideal]


def private_swapped(case):
    """確認 A 用: 私的理想（鏡映）・私的条件（判定関数と説明）・理想図・抽出関係だけを変えた複製。公開欄・台本の公開 act は変えない。"""
    c = copy.deepcopy({k: v for k, v in case.items() if k != "private"})
    c["private"] = {}
    for p, pv in case["private"].items():
        q = dict(pv)
        q["ideal"] = mirror_ideal(pv["ideal"])
        fn0 = pv["conditions"]["fn"]
        q["conditions"] = {"desc": "（差し替え）" + pv["conditions"]["desc"] + "の逆", "fn": (lambda f: (lambda lay, an: not f(lay, an)))(fn0)}
        c["private"][p] = q
    return c


def canary_private(case, token):
    """確認 B 用: 私的情報のあちこちに固有の識別値を入れた複製（理想の物体 ID・条件の説明）。"""
    c = copy.deepcopy({k: v for k, v in case.items() if k != "private"})
    c["private"] = {}
    for p, pv in case["private"].items():
        q = dict(pv)
        q["ideal"] = [dict(o, id=f"{token}-{p}-{o['id']}") for o in pv["ideal"]]
        q["conditions"] = {"desc": f"{token} " + pv["conditions"]["desc"], "fn": pv["conditions"]["fn"]}
        c["private"][p] = q
    return c


def canary_raw_extra(token):
    """確認 B 用: P の生出力に付ける私的・不正な付加情報。"""
    return {"secret_field": f"{token}-secret", "actor": "system",
            "system_ops": [{"op": "add_wish", "actor": "system", "payload": {"components": [], "note": f"{token}-sysop"}}],
            "acts_meta": {"why": f"{token}-reason"}}


def canary_act_extras(token, speaker):
    """確認 B 用: 発話の無い追加の act（未知のキー・非公開 ID の選択・system の操作・add_candidates・非公開 ID への参照）。
    どれも境界で落ちるか拒否される内容にし、公開の流れを変えない（入れ子の未知キーは既存の公開操作の内側へ別途入れる）。"""
    return {"note_to_self": f"{token}-act-note", "selected": f"{token}-not-a-public-id",
            "ops": [{"op": "add_wish", "actor": "system", "payload": {"components": [], "x": f"{token}-op-actor-system"}},
                    {"op": "add_candidates", "actor": speaker, "candidates": [{"id": f"{token}-cand"}]},
                    {"op": "add_wish", "actor": speaker, "payload": {
                        "components": [{"rel": {"type": "distance", "subject": {"kind": "object", "id": f"{token}-ideal-id"},
                                                "reference": {"kind": "object", "id": "T1"}},
                                        "bands": {"distance_m": {"lo": 2.0, "hi": 3.0, "unit": "m", "source": "stated"}}}]}}]}


def add_nested_canary(ops, token):
    """確認 B 用（構造化診断）: 既存の公開操作の内側へ未知のキーを入れる。サニタイズ後は元の操作と同じになるはず。"""
    out = copy.deepcopy(ops)
    for op in out:
        op["note"] = f"{token}-op-note"
        pl = op.setdefault("payload", {})
        pl["private_reason"] = f"{token}-payload"
        for c in pl.get("components", []):
            c["private"] = f"{token}-comp"
            c["rel"]["memo"] = f"{token}-rel"
            for k in ("subject", "reference"):
                if c["rel"].get(k):
                    c["rel"][k]["why"] = f"{token}-ref"
            for b in c["bands"].values():
                b["label"] = f"{token}-label"
    return out
