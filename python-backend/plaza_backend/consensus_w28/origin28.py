"""最低水準（level_goal）の由来の分類（pw-origin-v28）。選択規則②は、この分類が auto_existence の水準だけを、順位用の未達数から除く。

3 つの根拠を合わせて決める（値が 1 であること・数量の欄の有無・由来の欄の文字列だけでは決めない）:
  発話   … 根拠の引用文と、それが含まれる節。同じ節の中の必須の語・数量の語
  構造化 … I′ の根拠の種類・向き・数量・有効期間（全文の規則が作ったものは、規則の根拠の形）
  経路   … イベントを作った処理（converter・rule・acquired_by）と、水準の由来の欄（level.source・level_origin14）
分類:
  explicit_quantity  … 数量が発話の引用文と構造化根拠の両方にある
  maintain           … 維持の表明から、基準案の値で作った
  explicit_necessity … 経路は存在下限だが、同じ項目を述べた節に明確な必須の語が掛かっている
  auto_existence     … 増加の希望（数量なし）から自動で作った存在下限で、同じ節に必須の語がない
  undetermined       … 3 つの根拠が揃わない・食い違う（除かない）
必須と読まないもの: 『どうしても』『ぜひ』『一番』『大事』など強さの語、別の節の必須の語、二つ以上の項目のどれに掛かるか決まらない語、否定・条件つきの『必要』。ambiguous に残し、必須性を補わない。
"""
import re
import unicodedata

from . import ORIGIN28_VERSION

AUTO, QUANTITY, MAINTAIN, NECESSITY, UNDETERMINED = "auto_existence", "explicit_quantity", "maintain", "explicit_necessity", "undetermined"
CLASSES28 = {AUTO: "一般の希望から自動で作った存在下限（順位用の未達数から除く。記録には残す）", QUANTITY: "本人が述べた数量の水準", MAINTAIN: "維持の表明の水準", NECESSITY: "数量のない明確な必須の表明の下限", UNDETERMINED: "由来を決められない水準（除かない）"}
RANKED = (QUANTITY, MAINTAIN, NECESSITY, UNDETERMINED)
SPLIT = re.compile(r"[、。！!？?\n]|(?<=です)が|(?<=ます)が|(?<=ない)が|けれども?|けど|ので|(?<=です)し|(?<=ます)し|(?<=たい)し|(?<=しい)し|(?<=ない)し")
NOT_NEED = re.compile(r"必ずしも|必要(?:は|が|も)?(?:ない|ありません|なく|無)|必要(?:なら|であれば|に応じて|があれば|以上|かどうか|性)|必須(?:で|では|じゃ)(?:は)?(?:ない|ありません|なく)|絶対(?:に|的)?(?:では|じゃ|という)[^、。]{0,6}(?:ない|ありません)|(?:必要|必須)(?:です|でしょう)?か(?![らな])")
FRONT = re.compile(r"必ず|絶対(?:に)?(?!的)|最低限|最低でも|少なくとも")                                             # 後ろの述語に掛かる語
PRED = re.compile(r"必須|不可欠|(?:欠か|かか)せ(?:ない|ません)|必要(?:だ|で(?!はな|もな|あれば)|があ|不可欠|と(?:思|考)|$)|(?:が|は|も)必要|(?:なければ|なくては|ないと|なきゃ)(?:なら|いけ|だめ|ダメ)|譲れ(?:ない|ません)|外せ(?:ない|ません)")
STRONG = re.compile(r"どうしても|ぜひ|是非|一番|最も|何より|大事|大切|重視|重要|強く|(?:ない|なけれ)[^、。]{0,3}と?困")
MENTION = re.compile(r"(?:[A-Z]さん|他の(?:方|人)|ほかの(?:方|人)|相手(?:の方)?|皆さん|みなさん)(?:の|が|も|は)[^、。]{0,28}?(?:希望|意見|考え|話|要望|言う|言って|言われ|おっしゃ)")


def n(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))


def clauses(text):
    """発話を節に分ける。[(開始, 終了, 文)]。"""
    t, out, a = n(text), [], 0
    for m in SPLIT.finditer(t):
        if m.end() > a:
            out.append((a, m.end(), t[a:m.end()]))
        a = m.end()
    if a < len(t):
        out.append((a, len(t), t[a:]))
    return out


COORD = re.compile(r"(?:と|や|も|・|、|および|及び|とか|に)*")


def attaches(mark, own, others, t):
    """必須の語の位置 mark が、項目の引用文 own に掛かるか。True / False（別の項目の語）/ None（決まらない）。"""
    (ms, me), (a, b) = mark, own
    if a <= ms and me <= b:
        return False if any(a <= p and q <= b and p <= ms and me <= q for p, q in others) else True
    if any(p <= ms and me <= q for p, q in others):
        return False
    if ms >= b:                                                          # 後ろの述語（『机と屋根は必要です』）
        mid = [(p, q) for p, q in others if b <= p and q <= ms]
        return True if not mid or COORD.fullmatch(t[b:min(p for p, _ in mid)]) else None
    mid = [(p, q) for p, q in others if me <= p and q <= a]                # 前の副詞（『必ず机と屋根を置いて』）
    return True if not mid or COORD.fullmatch(t[max(q for _, q in mid):a]) else None


def necessity(text, span, spans_of_others=()):
    """span の項目に、明確な必須の語が掛かっているか。戻り値: {"stated": 真偽, "word", "clause", "ambiguous": [理由]}。
    spans_of_others: 同じ発話の、ほかの項目の根拠の引用文（同じ節に別の項目がある時の判定に使う）。"""
    t, sp = n(text), n(span)
    a = t.find(sp) if sp else -1
    out = {"stated": False, "word": None, "clause": None, "ambiguous": []}
    if a < 0:
        out["ambiguous"].append("引用文が発話の中に見つからない")
        return out
    b, cl = a + len(sp), clauses(text)
    own = [i for i, (x, y, _) in enumerate(cl) if x < b and a < y]
    if own and own[0] > 0 and FRONT.fullmatch(cl[own[0] - 1][2].rstrip("、")):                       # 『必ず、木を…』: 副詞だけの節は次の節に付ける
        own = [own[0] - 1] + own
    marks = []
    for i, (x, y, c) in enumerate(cl):
        neg = [m.span() for m in NOT_NEED.finditer(c)]
        for kind, rx in (("front", FRONT), ("pred", PRED)):
            for m in rx.finditer(c):
                if not any(p < m.end() and m.start() < q for p, q in neg):
                    marks.append((i, x + m.start(), x + m.end(), m.group(0), kind))
    mine = [m for m in marks if m[0] in own]
    for m in marks:
        if m[0] not in own:
            out["ambiguous"].append(f"必須の語『{m[3]}』は別の節にある")
    st = STRONG.search("".join(cl[i][2] for i in own))
    if st:
        out["ambiguous"].append(f"強さの語『{st.group(0)}』は必須と読まない")
    if not mine:
        return out
    m = mine[0]
    c = cl[m[0]][2]
    out["clause"] = c
    if MENTION.search(c):
        out["ambiguous"].append(f"『{m[3]}』は他者の希望への言及の節にある")
        return out
    others = []
    for o in spans_of_others:
        o = n(o)
        p = t.find(o) if o else -1
        if p >= 0 and p < cl[m[0]][1] and cl[m[0]][0] < p + len(o) and (p, p + len(o)) != (a, b):         # 同じ節に掛かる、別の項目の根拠
            others.append((p, p + len(o)))
    ok = attaches((m[1], m[2]), (a, b), others, t)
    if ok is not True:
        out["ambiguous"].append(f"『{m[3]}』が、同じ節の二つ以上の項目のどれに掛かるか決まらない" if ok is None else f"『{m[3]}』は、同じ節の別の項目の引用文の中にある")
        return out
    out.update(stated=True, word=m[3])
    return out


def classify(ev, evidence, text, others=()):
    """ev: level_goal のイベント。evidence: 対応する I′ の根拠（全文の規則が作った時は None）。戻り値: 分類と、3 つの根拠。"""
    lv = ev.get("level") or {}
    src, org, bound = lv.get("source"), ev.get("level_origin14"), lv.get("bound")
    route = {"acquired_by": ev.get("acquired_by"), "converter": ev.get("converter"), "rule": ev.get("rule"), "source": src, "level_origin14": org, "bound": bound}
    q, d, t = (evidence or {}).get("quantity"), (evidence or {}).get("direction"), (evidence or {}).get("type") or ev.get("iprime_type")
    st = {"type": t, "direction": d if evidence else None, "quantity": q, "persistence": (evidence or {}).get("persistence"), "from": "iprime" if evidence else "full_text_rule"}
    num = re.search(r"\d+|[一二三四五六七八九十]+(?=台|本|席|人|基|か所|つ)", n(ev.get("span")))
    nec = necessity(text, ev.get("span"), others)
    out = {"version": ORIGIN28_VERSION, "route": route, "structured": st, "necessity": nec, "why": None}

    def r(c, why):
        return dict(out, cls=c, ranking=c != AUTO, why=why)
    by_maintain = src == "maintain_base_value" or bound == "floor_current" or str(src or "").startswith("maintain")
    by_default = src == "existence_default"
    if by_maintain:
        return r(MAINTAIN, "維持の表明から基準案の値で作った") if (d == "maintain" or t == "maintain") else r(UNDETERMINED, "経路は維持だが、構造化根拠の向きが維持でない")
    if by_default:
        if q is not None:
            return r(UNDETERMINED, "経路は存在下限だが、構造化根拠に数量がある")
        if evidence is not None and not (t == "wish" and d in ("+", None)):
            return r(UNDETERMINED, "経路は存在下限だが、構造化根拠が増加の希望でない")
        if "引用文が発話の中に見つからない" in nec["ambiguous"]:
            return r(UNDETERMINED, "引用文を発話に対応づけられない")
        if nec["stated"]:
            return r(NECESSITY, f"同じ節に必須の語『{nec['word']}』")
        return r(AUTO, "数量のない増加の希望から自動で作った存在下限。同じ節に必須の語がない" + ("（根拠は全文の規則）" if evidence is None else ""))
    if num and (q is not None or evidence is None or "area" in str(src) or "quantity" in str(src)):
        return r(QUANTITY, "数量が引用文と、構造化根拠または水準の読みの両方にある")
    return r(UNDETERMINED, "数量・維持・存在下限のどれとも対応づけられない")
