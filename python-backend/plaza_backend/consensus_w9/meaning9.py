"""希望の意味の追加解釈と、存在・まとまりの代理評価（pw-meaning-v1、開発版・未採用）。

希望の意味（wish の mode）:
  increase  … 量を増やしたい（「増やしたい」「もっと」）。既存の評価（尺度の上限まで線形）のまま。どこまで増やせば足りるかは述べていない
  existence … 対象が「ある」ことを求める（「ほしい」「あるといい」「つくりたい」）。数量は述べていない
  gathering … 席のまとまり（「集まって座れる」）。総席数とは別の量
  maintain  … 今あるものを残したい（対象と基準案を持つ）
  min_condition … 数量と最低の語（以上・少なくとも・最低）を伴う希望（「12席以上ほしい」）。最低条件は最低水準の記録（規則 level）が別に持つ。
                  ここでは存在の希望とは読まない（条件書: 存在の語は、数量と最低の語がない時だけ）。評価は既存のまま（超過分の便益は確定しない）
  undetermined … 類型に当たらない・複数に当たって決められない（既存の評価のままにして印を付ける）
追加の解釈規則（classify_meaning）は、公開の原発話の根拠部分（span）の語の類型だけを見る。発話 ID・人物・人工例の識別子は見ない。個別の例文専用の分岐は置かない。
代理評価の閾値は研究者の設定で、本人が指定した必須条件ではない:
  存在   … 対象範囲の利用可能な席が exist_min_seats 以上あれば達成。満足度 = min(1, 席数 / exist_min_seats)
  まとまり … 対象範囲の利用可能なベンチを、中心間の距離が cluster_dist_m 以内なら連結し、連結した群の席数の最大値を取る。満足度 = min(1, 最大値 / cluster_min_seats)
"""
import math
import re
import unicodedata

from ..consensus_w2.geo import point_in_scope

MEANING_VERSION = "pw-meaning-lex-v1"
SETTINGS = {"exist_min_seats": 3, "cluster_dist_m": 3.5, "cluster_min_seats": 6,
            "note": "研究者の設定。exist_min_seats はベンチ 1 台分、cluster_dist_m は既存の「木の近く」の閾値と同じ値、cluster_min_seats はベンチ 2 台分"}
SEAT_ITEMS = ("seats", "rest_seats")
LEX = {
    "increase": re.compile(r"増や|ふや|もっと|多く|追加|足し"),
    "existence": re.compile(r"ほしい|欲しい|あるとい|あれば|つくり|作り|造り|つくって|作って|設け|置いて|確保"),
    "gathering": re.compile(r"集ま|まとま|みんなで|輪にな|向かい合|囲"),
    "maintain": re.compile(r"残し|残す|残せ|そのまま|減らさ|保ち|保つ|維持"),
}
RX_MIN = re.compile(r"以上|少なくとも|最低")
MODES = ("increase", "existence", "gathering", "maintain", "min_condition", "undetermined")


def _nfkc(s):
    return unicodedata.normalize("NFKC", s or "")


def classify_meaning(span, item=None, direction=None, has_quantity=False):
    """根拠部分の語の類型から希望の意味を読む（取得した経路 R2）。戻り値: {mode, also, markers, min_word, rule, undetermined_reason}。
    優先の決め方: maintain が他の類型と併存すれば未確定。increase と existence が併存すれば increase。gathering は existence・increase と併存してよい（also に入れる）。
    どの類型にも当たらなければ未確定。数量と最低の語（以上・少なくとも・最低）があれば min_word=True とし、存在の語は類型に数えない（最低条件は別の記録）。
    その時、他の類型の語がなければ min_condition。"""
    t = _nfkc(span)
    hit = {k: sorted(set(rx.findall(t))) for k, rx in LEX.items()}
    hit = {k: v for k, v in hit.items() if v}
    min_word = bool(has_quantity and RX_MIN.search(t))
    out = {"rule": MEANING_VERSION, "markers": hit, "min_word": min_word, "also": [], "undetermined_reason": None}
    if min_word:                                   # 条件書: 存在の語は、数量と最低の語がない時だけ類型に数える
        hit = {k: v for k, v in hit.items() if k != "existence"}
        if not hit:
            return dict(out, mode="min_condition")
    if not hit:
        return dict(out, mode="undetermined", undetermined_reason="語の類型に当たらない")
    if "maintain" in hit and len(hit) > 1:
        return dict(out, mode="undetermined", undetermined_reason="維持の語と、他の類型の語が併存する")
    if "maintain" in hit:
        return dict(out, mode="maintain")
    if "gathering" in hit:
        return dict(out, mode="gathering", also=sorted(k for k in hit if k != "gathering"))
    if "increase" in hit:
        return dict(out, mode="increase", also=sorted(k for k in hit if k != "increase"))
    return dict(out, mode="existence")


def _benches_in_scope(ev, cand, scope):
    st, chk = ev.rv.checks(cand)
    label = (scope or {}).get("label") if (scope or {}).get("kind") == "geographic" else None
    if scope and scope.get("kind") not in (None, "site", "geographic"):
        return None                               # 用途領域・未確定の範囲は、この代理評価の対象外（判定不能）
    if label is not None and (label not in ev.rv.scopes or ev.rv.scopes[label].get("unresolved")):
        return None
    rows = []
    for oid, c in sorted(chk.items()):
        o = st.objects[oid]
        if o.get("type") != "bench" or not c["available"]:
            continue
        if label is not None and point_in_scope(ev.rv.scopes[label], o["x"], o["z"], ev.scene.W, ev.scene.H) is not True:
            continue
        rows.append({"id": oid, "x": o["x"], "z": o["z"], "capacity": c["capacity"]})
    return rows


def cluster_seats(ev, cand, scope, dist_m):
    """対象範囲の利用可能なベンチを、中心間の距離が dist_m 以内なら連結した時の、連結した群の席数の最大値と群の一覧。範囲が判定できなければ None。"""
    rows = _benches_in_scope(ev, cand, scope)
    if rows is None:
        return None
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            if math.hypot(rows[i]["x"] - rows[j]["x"], rows[i]["z"] - rows[j]["z"]) <= dist_m + 1e-9:
                parent[find(i)] = find(j)
    groups = {}
    for i, r in enumerate(rows):
        groups.setdefault(find(i), []).append(r)
    gl = sorted(({"ids": sorted(x["id"] for x in g), "seats": sum(x["capacity"] for x in g)} for g in groups.values()), key=lambda g: (-g["seats"], g["ids"]))
    return {"max_seats": gl[0]["seats"] if gl else 0, "groups": gl, "n_benches": len(rows), "total_seats": sum(r["capacity"] for r in rows), "dist_m": dist_m}


def proxy_satisfaction(ev, cand, item, scope, mode, value, settings=None):
    """希望の意味に対応する代理評価。戻り値: None（既存の評価を使う）か {s, proxy, quantity, threshold, ...}。value は既存の評価器が数えた項目の値（範囲つき）。"""
    st = dict(SETTINGS, **(settings or {}))
    if item not in SEAT_ITEMS or value is None:
        return None
    if mode == "existence":
        th = st["exist_min_seats"]
        return {"proxy": "existence", "quantity": value, "threshold": th, "s": min(1.0, value / th), "met": value >= th, "researcher_setting": True}
    if mode == "gathering":
        if item != "seats":
            return None
        c = cluster_seats(ev, cand, scope, st["cluster_dist_m"])
        if c is None:
            return {"proxy": "gathering", "unevaluable": "scope not supported by the cluster proxy"}
        th = st["cluster_min_seats"]
        return {"proxy": "gathering", "quantity": c["max_seats"], "threshold": th, "s": min(1.0, c["max_seats"] / th), "met": c["max_seats"] >= th, "total_seats_in_scope": c["total_seats"],
                "n_groups": len(c["groups"]), "dist_m": c["dist_m"], "researcher_setting": True}
    return None
