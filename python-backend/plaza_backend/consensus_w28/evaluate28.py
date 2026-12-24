"""初発の希望の一覧（方式の結果を見る前に固定）と、初期配置・最終有効案での達成状態（pw-evaluate-v28、開発版・未採用。評価側だけで使う。支援側へは戻さない）。

測り方は 2 つを並べる: public（支援側と同じ公開の測定）と independent（評価側の別の計算: evaluate25.facts25・paving26・evaluate26.social26）。向き・状態が食い違えば『未確定』にする。値の水準（十分か）は決めない。
この一覧は Claude（AI）の読みで、第三者の注釈ではない。
"""
from ..consensus_w25 import evaluate25 as E25
from ..consensus_w26 import evaluate26 as E26
from . import EVALUATE28_VERSION

DIRECTIONS = ("+", "-", "maintain", "relation", "none")                        # relation: 成り立つかどうかだけを見る関係。none: 向きを読めない・求めていない
KINDS = ("操作", "維持", "条件", "数量", "非必須")
HOWS = ("直接", "代理", "測定不能", "非該当")
STATES = ("達成", "未達", "測定不能", "未確定", "非該当", "欠測")
CHANGES = ("改善", "維持（成り立ったまま）", "維持（未達のまま）", "悪化", "測定不能", "未確定", "非該当", "欠測")
AREA = ("lawn_area", "surf_paved", "surf_paved_total", "event_area", "total", "free", "usable", "south_m2", "toilet_m2")
EPS = 1e-9


def step_of(name):
    """向きの変化と数える最小の差: 面積は 0.1 ㎡、個数・席・区画は 1。"""
    return 0.1 if name in AREA else 1.0


def list_problems28(lst, openings, public_items, scopes):
    """固定する一覧の形の検査。openings: {(対話, 人物): 初発の発話}。戻り値: 問題の一覧。"""
    out, seen, cover = [], set(), {}
    for w in lst["wishes"]:
        k = (w.get("dialogue"), w.get("person"))
        t = openings.get(k)
        if w.get("id") in seen:
            out.append(f"{w.get('id')}: 番号の重複")
        seen.add(w.get("id"))
        if t is None:
            out.append(f"{w.get('id')}: 発話がない")
            continue
        for s in w.get("spans") or [None]:
            if not s or s not in t:
                out.append(f"{w['id']}: 該当箇所が原文にない")
            else:
                i = t.index(s)
                cover.setdefault(k, []).append((i, i + len(s)))
        if w.get("direction") not in DIRECTIONS or w.get("kind") not in KINDS or w.get("how") not in HOWS:
            out.append(f"{w['id']}: 向き・種類・測り方の値")
        pb, ind = w.get("public"), w.get("independent")
        if w["how"] in ("直接", "代理"):
            if not pb and not ind:
                out.append(f"{w['id']}: 測る項目がない")
            if pb and (pb[0] not in public_items or pb[1] not in (None, *scopes)):
                out.append(f"{w['id']}: 公開の測定の項目・場所")
            if ind and ind[0] not in ("facts25", "paving26", "social26"):
                out.append(f"{w['id']}: 独立の計算の種類")
        elif pb or ind:
            out.append(f"{w['id']}: 測らない項目に測定がある")
        q = w.get("quantity")
        if q and (q.get("bound") not in ("min", "max", "total") or not isinstance(q.get("value"), (int, float)) or not q.get("unit")):
            out.append(f"{w['id']}: 数量")
    for x in lst.get("not_counted") or []:
        t = openings.get((x.get("dialogue"), x.get("person"))) or ""
        if x.get("span") not in t or not x.get("why"):
            out.append(f"not_counted: {x.get('span')}")
        else:
            i = t.index(x["span"])
            cover.setdefault((x["dialogue"], x["person"]), []).append((i, i + len(x["span"])))
    for k, t in openings.items():                                             # 一覧にも『数えない』にも入っていない文を残さない
        pos = 0
        for s in [z for z in t.replace("！", "。").replace("？", "。").split("。") if z.strip()]:
            a = t.index(s, pos)
            pos = a + len(s)
            if not any(x < pos and a < y for x, y in cover.get(k, [])):
                out.append(f"{k[0]}|{k[1]}: 一覧にも除外にもない文『{s[:24]}』")
    return out


def _one(w, v0, v, name):
    """1 つの測り方での状態と変化。v0: 初期配置の値、v: 今の値。戻り値: (初期の状態, 今の状態, 変化)。"""
    d, st, q = w["direction"], step_of(name), w.get("quantity")
    if v0 is None or v is None:
        return ("測定不能",) * 3
    v0, v = float(v0), float(v)
    ok = lambda b: "達成" if b else "未達"  # noqa: E731
    if q:
        met = {"min": lambda x: x >= q["value"] - EPS, "max": lambda x: x <= q["value"] + EPS, "total": lambda x: abs(x - q["value"]) < EPS}[q["bound"]]
        a, b = met(v0), met(v)
        up = v > v0 + EPS if q["bound"] == "min" else v < v0 - EPS if q["bound"] == "max" else abs(v - q["value"]) < abs(v0 - q["value"]) - EPS
        dn = v < v0 - EPS if q["bound"] == "min" else v > v0 + EPS if q["bound"] == "max" else abs(v - q["value"]) > abs(v0 - q["value"]) + EPS
        return ok(a), ok(b), "悪化" if a and not b else "改善" if up else "悪化" if dn else "維持（成り立ったまま）" if a else "維持（未達のまま）"
    if d == "maintain":
        return "達成", ok(v >= v0 - EPS), "悪化" if v < v0 - EPS else "維持（成り立ったまま）"
    if d == "relation":
        a, b = v0 >= 1 - EPS, v >= 1 - EPS
        return ok(a), ok(b), "改善" if b and not a else "悪化" if a and not b else "維持（成り立ったまま）" if a else "維持（未達のまま）"
    s = 1 if d == "+" else -1
    g = s * (v - v0)
    return "未達", ok(g >= st - EPS), "改善" if g >= st - EPS else "悪化" if g <= -st + EPS else "維持（未達のまま）"


def state_rows28(w, public_value, independent_value, missing=None):
    """希望 1 つの、初期配置と最終有効案の状態・変化。public_value・independent_value: (初期の値, 最終の値) か None。missing: 最終の配置がない理由（欠測）。"""
    base = {"version": EVALUATE28_VERSION, "id": w["id"], "person": w["person"], "label": w["label"], "scope": w.get("scope"), "direction": w["direction"], "kind": w["kind"], "how": w["how"], "quantity": w.get("quantity")}
    if w["how"] == "非該当" or w["direction"] == "none":
        return dict(base, state_initial="非該当", state_final="非該当", change="非該当")
    if w["how"] == "測定不能":
        return dict(base, state_initial="測定不能", state_final="測定不能", change="測定不能", why=w.get("note"))
    if missing:
        return dict(base, state_initial=None, state_final="欠測", change="欠測", why=missing)
    got = {}
    for k, val, name in (("public", public_value, (w.get("public") or [None])[0]), ("independent", independent_value, (w.get("independent") or [None, None])[1])):
        if val is not None:
            got[k] = dict(zip(("state_initial", "state_final", "change"), _one(w, val[0], val[1], name)), values=[val[0], val[1]])
    use = [g for g in got.values() if g["state_final"] != "測定不能"]
    if not use:
        return dict(base, state_initial="測定不能", state_final="測定不能", change="測定不能", by_measure=got)
    same = all((g["state_initial"], g["state_final"], g["change"]) == (use[0]["state_initial"], use[0]["state_final"], use[0]["change"]) for g in use)
    r = dict(base, by_measure=got, n_measures=len(use), measures_agree=same if len(use) > 1 else None)
    return dict(r, **({k: use[0][k] for k in ("state_initial", "state_final", "change")} if same else {"state_initial": "未確定", "state_final": "未確定", "change": "未確定"}))


def independent28(E, state, how, paving=None, facts=None):
    """評価側の独立した計算の値 1 つ。how: ["facts25", 項目, 場所] / ["paving26", 欄] / ["social26", 欄, 場所]。"""
    if how[0] == "facts25":
        return (facts or E25.facts25(state, E["scopes"])).get((how[1], how[2] if len(how) > 2 else None))
    if how[0] == "paving26":
        return paving[how[1]]
    r = E26.social26(state, E["scopes"][how[2]]["rect"])[how[1]]
    return int(r) if isinstance(r, bool) else r


def tally28(rows):
    """状態・変化の件数（分母つき）。項目をまたぐ点数は作らない。"""
    n = {"all": len(rows)}
    for k, vs in (("state_final", STATES), ("change", CHANGES)):
        n[k] = {v: sum(1 for r in rows if r[k] == v) for v in vs if any(r[k] == v for r in rows)}
    n["evaluable"] = sum(1 for r in rows if r["change"] in CHANGES[:4])
    return n


REF_CHANGE = {"direction": ("improved", "unchanged", "worsened")}


def reference_two28(rows):
    """人物別の参考項目（D3・D4）の、初期配置と最終有効案の対比。rows: reference_eval21 の戻り値（base＝初期配置、final＝最終有効案）。existence・relation は初期の成否も並べる。"""
    out = []
    for r in rows:
        x = dict(r)
        if r["result"] != "not_evaluated":
            a, b, k = r["value_base"], r["value_final"], r["kind"]
            if k in ("existence", "relation"):
                x["held_initially"] = a >= 1 - EPS
                x["change"] = "得た" if b >= 1 - EPS > a else "失った" if a >= 1 - EPS > b else "成り立ったまま" if a >= 1 - EPS else "ないまま"
            elif k == "maintain":
                x["change"] = "減った" if b < a - EPS else "減っていない"
            else:
                x["change"] = {"improved": "求める向きに変化", "worsened": "反対の向きに変化", "unchanged": "変化なし"}[r["result"]]
        out.append(x)
    return out
