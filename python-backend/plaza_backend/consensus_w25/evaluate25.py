"""公開発話の希望の読み直しと、保存した配置の測定（pw-evaluate-v25、開発版・未採用。評価側だけで使う。支援側へは戻さない）。

直した変換（既存の evaluate18 の語の規則は、1 発話・1 項目につき希望を 1 つだけ残し、範囲は文の中の最初の方角の語を取っていた）:
  同じ項目でも、範囲・行為（追加・維持・不要など）が違えば別の希望として残す／『東西の』は東と西の両方／範囲は対象のすぐ前の語から取る（『中央の芝生と東西の…ベンチ』の芝生が『東』になっていた）
  『〜にこだわらず』は非必須（増やす希望にしない）／『ベンチの近くに高木を植え』のベンチは目印（ベンチの希望にしない）／『南側の通路はそのままに、トイレの周りにも舗装を』は、南の維持とトイレの周りの追加／『〜のはいいですね』『賛成です』の文は充足の言及（新しい希望にしない）
汎用の自動評価器ではない。読めない所は unresolved として残し、開発担当の読み（登録簿）と突き合わせて使う。登録簿も第三者の注釈ではない。
"""
import math
import re
import unicodedata

import numpy as np

from . import EVALUATE25_VERSION

ACTS = {"add": "追加", "maintain": "維持", "not_required": "非必須（こだわらない）", "sufficient": "十分", "unneeded": "不要・減らす", "withdraw": "希望の撤回", "withdraw_priority": "優先だけの撤回", "satisfied": "充足の言及", "unresolved": "未確定"}
REQUEST = ("add", "maintain", "not_required", "sufficient", "unneeded", "withdraw", "withdraw_priority")
SCOPE = re.compile(r"東西|武蔵野プレイス側|北西(?=の?トイレ)|(?:広場の)?真ん中|中央|東|西|南|北")
SC = {"東西": ["東", "西"], "武蔵野プレイス側": ["南"], "広場の真ん中": ["中央"], "真ん中": ["中央"], "北西": []}
TARGETS = [(re.compile(rx), it) for rx, it in [
    (r"ステージと(?:一緒|とも|中央の芝生を一緒|中央の広場を一緒)|ステージを使うイベント", "center_open_with_stage"), (r"にぎわいが広がる余地", "roadside_room"),
    (r"(?:ベンチ|机|テーブル)(?:や(?:ベンチ|机|テーブル))?の(?:近く|そば|脇|横)|木陰を増", None),                       # 目印・目的の説明
    (r"(?:木のそば|木の近く|木陰(?!を増))(?:で|に|の)?(?:も)?(?:ひと休みできるよう木のそばに|休憩できる|ひと休みでき|休める場所|休めて?|休み)?(?:ベンチ)?", "seats_near_any_tree"),
    (r"(?:今ある|既存の|元からある)木(?!の(?:そば|近く))|既存樹", "trees_preserved"), (r"新しい木|(?:新しく)?高木|木を植え|木が増え", "planted_trees"),
    (r"ベンチ(?:と|や)(?:机|テーブル)|(?:テーブル|机)を囲", "social_spots"), (r"舗装通路|舗装", "surf_paved"), (r"芝生", "lawn_area"), (r"屋根", "roof_count"), (r"机|テーブル", "table_count"), (r"ベンチ|座れる場所|席", "seats"), (r"木", "trees_ambiguous")]]
MARKS = [(re.compile(rx), a) for rx, a in [
    (r"優先(?:という話|の話)?(?:は|を)?(?:取り消|取り下げ|やめ)", "withdraw_priority"), (r"取り消|取り下げ", "withdraw"), (r"こだわら(?:ず|な)|なくて(?:も)?(?:いい|よい|大丈夫|かまわ)|必須では", "not_required"), (r"十分|足りて", "sufficient"),
    (r"減らさな|切らな|なくさな|残[しすせ]|活か|そのまま|このまま|この配置のまま|守[りるっ]|維持", "maintain"), (r"いりませ|いらな|不要|減ら[しす]|撤去|なくして", "unneeded"), (r"ほしい|欲しい|たい|増や|植え|置[いき]|加え|足[しす]|設け|つくり", "add")]]
EVAL_END = re.compile(r"(?:いいですね|よかったです|賛成です|使いやすそうです|できましたね|残っていますね|あります|残っています)$")
WANT = re.compile(r"ほしい|欲しい|たい(?:です)?|ください|取り消|取り下げ|こだわら|なくて(?:も)?|十分|いりませ|いらな")
UNMET = re.compile(r"まだ[^、。]*(?:ない|いない)(?:ので|です)?")
THIS, PERSIST, QTY = re.compile(r"今回(?:は|だけ|に限)"), re.compile(r"今後も|これからも|ずっと"), re.compile(r"(少なくとも|最低(?:でも)?|せめて|あと|合計(?:で)?)?\s*(\d+|[一二三四五六七八九十]+)\s*(台|本|基|席|か所)(くらい|ほど|程度|前後|以上|以下|まで)?(?:ずつ)?")
ARRANGE = re.compile(r"一列|並べ|向かい合|囲む(?:よう|形)|等間隔")
COUNT_UNIT = {"seats": "台", "table_count": "台", "planted_trees": "本", "seats_near_any_tree": "台"}      # この測定が数えている単位（ベンチは台。席数には読み替えない）
NUM = {c: i for i, c in enumerate("一二三四五六七八九", 1)}
norm = lambda s: unicodedata.normalize("NFKC", s or "")  # noqa: E731


def _scopes(sent, a, prev_end, clause0):
    """対象のすぐ前にある方角の語。別の対象をまたぐ時は、同じ節の中だけ。"""
    labs = [m for m in SCOPE.finditer(sent) if m.end() <= a and (m.start() >= clause0 or m.start() >= prev_end)]
    if not labs:
        return [None]
    return SC.get(labs[-1].group(0), [labs[-1].group(0)]) or [None]


def read25(text):
    """1 発話 → 希望・言及の一覧 [{item, scope, act, span, sentence, validity, quantity}]。同じ項目でも、範囲・行為が違えば別に残す。"""
    out, seen = [], set()
    for sent in [s for s in re.split(r"[。！!？?]", norm(text)) if s]:
        evaluative = bool(EVAL_END.search(sent)) and not WANT.search(sent)
        val = "this_turn" if THIS.search(sent) else "persistent" if PERSIST.search(sent) else "unknown"
        unmet = [m.span() for m in UNMET.finditer(sent)]
        hits, used = [], []
        for rx, it in TARGETS:
            for m in rx.finditer(sent):
                if not any(m.start() < b and a < m.end() for a, b in used):
                    used.append(m.span())
                    hits.append((m.start(), m.end(), it, m.group(0)))
        places = [(m.start(), m.end(), "トイレ") for m in re.finditer(r"トイレの?周り", sent)] + [(m.start(), m.end(), "通路") for m in re.finditer(r"(?<!舗装)通路", sent)]
        hits.sort()
        acts = sorted((m.start(), m.end(), a, m.group(0)) for rx, a in MARKS for m in rx.finditer(sent))
        acts = [x for i, x in enumerate(acts) if not any(y[0] <= x[0] and x[1] <= y[1] and y != x for y in acts)]

        def act_after(p):
            nx = [x for x in acts if x[0] >= p]
            wd = [x for x in nx if x[2] in ("withdraw", "withdraw_priority")]
            return (wd or nx)[0][2] if nx else None                          # 『増やす話は取り下げます』は、増やす希望ではなく撤回
        taken, prev_end = set(), 0
        recs = []
        for a, b, it, w in hits:
            if it is None:
                continue                                                     # 目印は、希望の対象にも、範囲の区切りにも数えない
            clause0 = max(sent.rfind("、", 0, a) + 1, 0)
            if any(x <= a < y for x, y in unmet):
                prev_end = b
                continue                                                     # 『まだ〜ない』は不足の説明。希望は後ろの節から取る
            if it == "surf_paved":
                ps = [q for q in places if q[0] < a and q not in taken] if w == "舗装" else []
                for q in ps:
                    taken.add(q)
                    sc = ["トイレ"] if q[2] == "トイレ" else _scopes(sent, q[0], prev_end, max(sent.rfind("、", 0, q[0]) + 1, 0))
                    own = [x for x in acts if q[1] <= x[0] < a and x[2] == "maintain"]                # 『南側の通路はそのままに、…』: 場所だけの節に維持の語がある
                    recs += [(it, s, "maintain" if own else act_after(b), sent[q[0]:b]) for s in sc]
                if not ps:
                    recs += [(it, s, act_after(b), w) for s in _scopes(sent, a, prev_end, clause0)]
            else:
                recs += [(it, s, act_after(a if it in ("planted_trees",) else b), w) for s in _scopes(sent, a, prev_end, clause0)]
            prev_end = b
        q = quantity25(sent)
        for it, s, act, w in recs:
            act = "satisfied" if evaluative else act or ("satisfied" if not WANT.search(sent) else "unresolved")
            if it == "center_open_with_stage":
                s = "中央"
            if it == "roadside_room":
                s = "西"                                                     # 公開の場面の説明: 道路（並木）は西
            if it == "seats" and any(x[1] == s and x[0] in ("seats_near_any_tree", "social_spots") for x in recs):
                continue                                                     # 木のそばのベンチ・ベンチとテーブルの、同じベンチを二重に数えない
            if (it, s, act) in seen:
                continue
            seen.add((it, s, act))
            out.append({"item": it, "scope": s, "act": act, "span": w, "sentence": sent, "validity": val, "quantity": q})
    return out


def quantity25(sent):
    """数量の条件。kind: min（少なくとも）・total（合計）・delta（あと）・about（くらい）・max・each（ずつ）・unspecified。並べ方などは unsupported に残す（数量が合っても、達成とは数えない）。"""
    m, un = QTY.search(sent), [x.group(0) for x in ARRANGE.finditer(sent)]
    if not m:
        return {"kind": None, "n": None, "unit": None, "span": None, "unsupported": un} if un else None
    pre, n, unit, suf = m.groups()
    kind = "each" if m.group(0).endswith("ずつ") else "about" if suf in ("くらい", "ほど", "程度", "前後") else "min" if suf == "以上" or (pre or "")[:2] in ("少な", "最低", "せめ") else "max" if suf in ("以下", "まで") else "delta" if pre == "あと" else "total" if (pre or "").startswith("合計") else "unspecified"
    return {"kind": kind, "n": int(n) if n.isdigit() else NUM.get(n), "unit": unit, "span": m.group(0), "unsupported": un}


def quantity_met25(q, item, base, now):
    """数量の条件の判定。数え方が決まる時だけ真偽、ほかは None（未確定）。"""
    if q["n"] is None or COUNT_UNIT.get(item) != q["unit"]:
        return None
    return {"min": now >= q["n"], "max": now <= q["n"], "total": now == q["n"], "delta": now - base >= q["n"]}.get(q["kind"])


MORE = re.compile(r"もっと|さらに|もう少し|増や|広げ")


def standing25(records, person, upto):
    """ref_round: 実現を比べる基準の巡（その希望を最初に述べた巡。『もっと』『増やして』などで言い直した時は、その巡）。呼ぶ側が、その巡に本人が見ていた配置を outcome25 の first に渡す。
    本人の公開の希望の現在の状態。records: [{utterance_id, person, round, item, scope, act, validity}]（巡の順）。今回限りは、その巡だけ。"""
    cur = {}
    for r in sorted((x for x in records if x["person"] == person and x["round"] <= upto), key=lambda x: x["round"]):
        k = (r["item"], r["scope"])
        same = [q for q in cur if q[0] == r["item"]]
        if r["scope"] is None and k not in cur and len(same) == 1:
            k = same[0]                                                      # 範囲を省いた言い直しは、同じ項目の希望が一つだけの時に限り、それを指すと読む
        if r["act"] in ("satisfied", "unresolved"):
            continue
        if r["act"] == "withdraw":
            for q in [q for q in cur if q[0] == r["item"] and r["scope"] in (None, q[1])]:
                del cur[q]
            continue
        if r["act"] == "withdraw_priority":                                  # 優先だけを取り消した時、希望は残る
            for q in [q for q in cur if q[0] == r["item"]]:
                cur[q] = dict(cur[q], priority="withdrawn")
            continue
        if r["validity"] == "this_turn" and r["round"] != upto:
            continue
        o = cur.get(k)
        ref = r["round"] if o is None or o["act"] != r["act"] or (r["act"] == "add" and MORE.search(r.get("span") or "")) else o["ref_round"]
        cur[k] = {"item": k[0], "scope": k[1], "act": r["act"], "ref_round": ref, "first": (o or r)["first"] if o else r["utterance_id"], "last": r["utterance_id"], "basis": ((o or {}).get("basis") or []) + [r["utterance_id"]], "validity": r["validity"], "quantity": r.get("quantity")}
    return list(cur.values())


# ------------------------------------------------------------------------------------ 配置の測定
NEAR_TREE_M, TOILET_BAND_M = 3.0, 3.0                                        # 評価側の設定（未採用の案）。木のそば＝3 m 以内、トイレの周り＝建物の外形から 3 m 以内


CELL = 0.1                                                                   # 面積の計算の升目（m）


def _inside(pts, X, Z):
    c = np.zeros(X.shape, bool)
    for (x1, z1), (x2, z2) in zip(pts, pts[1:] + pts[:1]):
        if z1 != z2:
            c ^= ((z1 > Z) != (z2 > Z)) & (X < (x2 - x1) * (Z - z1) / (z2 - z1) + x1)
    return c


def _dist(pts, X, Z):
    d = np.full(X.shape, np.inf)
    for (x1, z1), (x2, z2) in zip(pts, pts[1:] + pts[:1]):
        L = (x2 - x1) ** 2 + (z2 - z1) ** 2
        t = np.clip(((X - x1) * (x2 - x1) + (Z - z1) * (z2 - z1)) / L, 0, 1) if L else 0.0
        d = np.minimum(d, np.hypot(X - x1 - t * (x2 - x1), Z - z1 - t * (z2 - z1)))
    return d


def _pts(sh):
    return [(sh["x0"], sh["z0"]), (sh["x1"], sh["z0"]), (sh["x1"], sh["z1"]), (sh["x0"], sh["z1"])] if sh["type"] == "rect" else [tuple(p) for p in sh["pts"]]


def facts25(state, scopes):
    """配置データだけからの計算（公開の測定の関数は使わない）。scopes: 公開の方角の範囲（矩形）。戻り値は、（項目, 範囲）→ 値（個数・面積 ㎡・真偽）。"""
    ob, rg = state["objects"], {r["id"]: r for r in state["regions"]}
    W, H = max(v["rect"][2] for v in scopes.values() if v.get("rect")), max(v["rect"][3] for v in scopes.values() if v.get("rect"))
    X, Z = np.meshgrid(np.arange(CELL / 2, W, CELL), np.arange(CELL / 2, H, CELL))
    toilet = _pts(rg["R_toilet"]["shape"])
    rect = {k: scopes[k]["rect"] for k in ("東", "西", "南", "北", "中央")}
    zone = {k: (X >= r[0]) & (X < r[2]) & (Z >= r[1]) & (Z < r[3]) for k, r in rect.items()}
    zone["トイレ"] = (_dist(toilet, X, Z) <= TOILET_BAND_M) & ~_inside(toilet, X, Z)

    def inz(o, z):
        if z is None:
            return True
        if z == "トイレ":
            x, y = np.array([o["x"]]), np.array([o["z"]])
            return bool((_dist(toilet, x, y) <= TOILET_BAND_M)[0])
        r = rect[z]
        return r[0] <= o["x"] < r[2] and r[1] <= o["z"] < r[3]
    T, B, tb, st = ([o for o in ob if o["type"] == t] for t in ("tree", "bench", "table", "stage"))
    new, old = [t for t in T if t["id"].startswith("ntree")], [t for t in T if not t["id"].startswith("ntree")]
    near = [b for b in B if T and min(math.hypot(b["x"] - t["x"], b["z"] - t["z"]) for t in T) <= NEAR_TREE_M]
    msk = {it: _inside(_pts(rg[r]["shape"]), X, Z) if rg[r]["variant"] != "none" else np.zeros(X.shape, bool) for it, r in (("lawn_area", "R_lawn_c"), ("surf_paved", "R_pave"))}
    big, out = [o for o in ob if o["type"] != "tree"], {}
    for z in (None, *zone):
        for it, m in msk.items():
            out[(it, z)] = round(float((m & zone[z] if z else m).sum()) * CELL * CELL, 1)
        out[("trees_preserved", z)], out[("planted_trees", z)] = sum(inz(t, z) for t in old), sum(inz(t, z) for t in new)
        out[("seats_near_any_tree", z)], out[("seats", z)], out[("table_count", z)] = sum(inz(b, z) for b in near), sum(inz(b, z) for b in B), sum(inz(t, z) for t in tb)
        out[("social_spots", z)] = min(sum(inz(b, z) for b in B), sum(inz(t, z) for t in tb))      # ベンチと机がその範囲にそろっている組の数（向き・距離・席数の条件は見ない）
    out[("center_open_with_stage", "中央")] = int(bool(st) and all(inz(s, "北") for s in st) and not any(inz(o, "中央") for o in big))
    return out


def outcome25(first, base, now, w):
    """希望 1 つの、希望を述べた時に見ていた配置（first）・基準案・今回の配置との対応。値の水準の条件が述べられていない時は、存在・方向だけを見る（『十分か』は決めない）。"""
    k = (w["item"], w["scope"])
    if w["act"] in ("not_required", "sufficient"):
        return {"result": "対象外（実現を求めていない）", "values": [q.get(k) for q in (first, base, now)] if now else None}
    if k not in (now or base):
        return {"result": "測定不能", "why": "採用した測り方がない", "values": None}
    if now is None:
        return {"result": "配置なし", "values": [first[k], base[k], None]}
    a, b, c = first[k], base[k], now[k]
    if w["act"] == "maintain":
        r = "維持" if c >= b - 1e-9 and b > 0 else "悪化" if c < b - 1e-9 else "未達"
    elif w["act"] == "unneeded":
        r = "実現" if c < a - 1e-9 else "未達"
    else:
        r = "悪化" if c < b - 1e-9 else "実現" if c > a + 1e-9 else "未達"
    q = w.get("quantity")
    if q and r in ("実現", "維持"):                                          # 数量・並べ方の条件がある時は、増えただけで実現と数えない
        met = quantity_met25(q, w["item"], b, c) if q["kind"] else True
        r = "未達" if met is False else "未確定" if met is None else "未対応" if q["unsupported"] else r
        return {"result": r, "values": [a, b, c], "changed_now": c != b, "quantity": dict(q, met=met if q["kind"] else None)}
    return {"result": r, "values": [a, b, c], "changed_now": c != b}
