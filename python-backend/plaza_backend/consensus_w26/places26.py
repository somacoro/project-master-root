"""公開の場所の語と、環境定義の対応（pw-places-v26、開発版・未採用）。公開の場面定義（建物の外形・方角）だけから決める。評価側の希望・理想図・評価の設定は使わない。

トイレ周辺: 用途 facility・ラベル『トイレ』の領域の外形の外接矩形から MARGIN_M 以内（敷地の中）。MARGIN_M は既存の『近く』の設定（木の近くの席の 3.5 m）を流用した研究者の設定で、発話が述べた幅ではない。
方角＋通路（『南側の通路』など）: その方角の範囲として扱い、coarse=True（通路の位置は特定していない）を付ける。公開の場面定義に、通路の独立の領域はない。
"""
import re
import unicodedata

from ..consensus_w import scene_w as SW

TOILET = "トイレ周辺"
MARGIN_M = 3.5
GEO = {"東": "東", "西": "西", "南": "南", "北": "北", "中央": "中央", "真ん中": "中央"}
RX_DIR = re.compile(r"^(?:公園|広場)?の?(東|西|南|北|中央|真ん中)側?(?:の?(通路|園路|道))?$")
RX_TOILET = re.compile(r"^(?:(?:北西|北東|南西|南東|東|西|南|北)側?の?)?トイレ(?:の?(?:周り|まわり|周辺|近く|そば|前))?$")
RX_JOIN = re.compile(r"(?:と|および|及び|・|、)")


def n(s):
    return unicodedata.normalize("NFKC", s or "").strip()


def scopes26(scopes, scene, rules=None):
    """公開の範囲の一覧に、トイレ周辺を足した写しを返す。規則が無効なら、渡されたものをそのまま返す（値も同一の実体）。"""
    if not (rules or {}).get("paving_places") or scopes is None or TOILET in scopes:
        return scopes
    t = [r for r in scene.spec["initial"]["regions"] if r["use"] == "facility" and "トイレ" in (r.get("labels") or [])]
    if len(t) != 1:
        return scopes
    pts = SW.shape_poly(t[0]["shape"])
    m = float((rules or {}).get("toilet_margin_m") or MARGIN_M)
    r = (max(0.0, min(p[0] for p in pts) - m), max(0.0, min(p[1] for p in pts) - m), min(scene.W, max(p[0] for p in pts) + m), min(scene.H, max(p[1] for p in pts) + m))
    return dict(scopes, **{TOILET: {"rect": r, "strict": None, "basis": f"公開の建物 {t[0]['id']}（トイレ）の外接矩形から {m} m 以内（研究者の設定・未採用）", "scope_id": f"geo:{TOILET}", "label": TOILET, "kind": "geographic"}})


def one_place(text):
    """場所の言い方 1 つ → {"label", "coarse", "read"}。決まらなければ None。"""
    t = n(text)
    if RX_TOILET.match(t):
        return {"label": "トイレ", "coarse": False, "read": t}
    m = RX_DIR.match(t)
    return {"label": GEO[m.group(1)], "coarse": bool(m.group(2)), "read": t} if m else None


def places_of(text):
    """場所の言い方（『トイレの周りと南側の通路』など）→ 場所の一覧。1 つでも決まらなければ None（敷地全体にしない）。"""
    got = [one_place(x) for x in RX_JOIN.split(n(text)) if x.strip()]
    return got if got and all(got) else None


BOTH, EITHER = re.compile(r"両側|両方|双方|それぞれ|どちらにも"), re.compile(r"どちらか|いずれか|片方|または|もしくは|どっちか")


def logic_of(span, labels):
    """並べた場所の結び方を、引用文の表記だけから読む。戻り値: (each／either／None, 根拠の文字列)。"""
    s = n(span)
    e = EITHER.search(s)
    if e:
        return "either", e.group(0)
    b = BOTH.search(s)
    if b:
        return "each", b.group(0)
    for a, c in ((x, y) for x in labels for y in labels if x != y):
        x, y = re.escape(n(a)), re.escape(n(c))
        m = re.search(rf"{x}(?:側)?か{y}", s)
        if m:
            return "either", m.group(0)
        m = re.search(rf"{x}{y}(?:側)?の", s) if len(labels) == 2 and {a, c} in ({"東", "西"}, {"南", "北"}) else None
        m = m or (re.search(rf"{x}(?:側)?(?:の[^、。とかや]{{0,6}})?と、?{y}", s) if len(labels) == 2 else None)
        if m:
            return "each", m.group(0)
    return None, None
