"""一時的な標識が根拠の span に及ぶ範囲の判定（clause_v2）。仕様: doc/research/extraction_diagnosis_spec_2026-11-25.md §3

span の中の標識だけを見ると、「今日は木陰がいい」から span「木陰がいい」だけが抜き出されたとき見落とす。
発話全体の中での位置を使い、次の3通りに分ける（一律に除外・昇格しない）。
  temporary … 標識が span に及ぶ（今回だけの評価）
  unclear   … 一時的な発話だが、標識が span に及ぶか決められない
  keep      … 及ばない（一般的好みのまま）
限界: 標識語と句読点・接続表現による近似。標識のない一時的事情は検出できない。
"""
import re

VERSION = "clause_v2"
SENTENCE_END = re.compile(r"[。.!！?？\n]")
CLAUSE_END = re.compile(r"[、,]")
CONTRAST = re.compile(r"(だが|ですが|ますが|けれども|けれど|けど|しかし|ただし|が)$")


def _segments(text):
    """[(文番号, 節の開始, 節の終了)]。節は読点・文末で区切る（読点のない対比は節内で分ける）。"""
    out, sent, start = [], 0, 0
    for i, ch in enumerate(text):
        if SENTENCE_END.match(ch) or CLAUSE_END.match(ch):
            if i > start:
                out.append((sent, start, i))
            start = i + 1
            if SENTENCE_END.match(ch):
                sent += 1
    if start < len(text):
        out.append((sent, start, len(text)))
    split = []
    for s, a, b in out:
        m = re.search(r"(だが|ですが|ますが|けれども|けれど|けど)(?=.)", text[a:b])
        split += [(s, a, a + m.end()), (s, a + m.end(), b)] if m else [(s, a, b)]
    return split


def judge(utterance, span, cfg, temporary_flag=False):
    """戻り値 (判定, 理由)。cfg は config["interpreter"]（temporary_markers, habitual_markers）。"""
    text = utterance or ""
    marks, habit = cfg.get("temporary_markers", []), cfg.get("habitual_markers", [])
    pos = text.find(span) if span else -1
    if pos < 0:
        return ("unclear", "span が発話中に見つからない") if temporary_flag else ("keep", "一時的な標識なし")
    segs = _segments(text)
    idx = next((i for i, (_, a, b) in enumerate(segs) if a <= pos < b), None)
    last = next((i for i, (_, a, b) in reversed(list(enumerate(segs))) if a < pos + len(span) <= b), idx)
    if idx is None:
        return "unclear", "span の節を特定できない"
    body = "".join(text[a:b] for _, a, b in segs[idx:last + 1])
    has = lambda t, ws: next((w for w in ws if w in t), None)
    h, m = has(body, habit), has(body, marks)
    if m and not h:
        return "temporary", f"同じ節に標識「{m}」"
    if m and h:
        return "unclear", f"同じ節に標識「{m}」と継続の語「{h}」"
    if h:
        return "keep", f"継続の語「{h}」のある節"
    sent = segs[idx][0]
    # 同じ文の前の節から、標識の効力をたどる（継続の語・対比で切れる）
    for i in range(idx - 1, -1, -1):
        s, a, b = segs[i]
        if s != sent:
            break
        t = text[a:b]
        if has(t, habit):
            break
        m = has(t, marks)
        if m:
            if CONTRAST.search(t):
                return "unclear", f"前の節の標識「{m}」と対比でつながる"
            return "temporary", f"同じ文の前の節の標識「{m}」が及ぶ"
        if CONTRAST.search(t):
            break
    # 「木陰がいいな、今日は」: 後ろの節が標識だけ
    if last + 1 < len(segs) and segs[last + 1][0] == sent:
        t = text[segs[last + 1][1]:segs[last + 1][2]].strip()
        m = has(t, marks)
        if m and len(t) <= len(m) + 2:
            return "temporary", f"後置の標識「{m}」"
    if CONTRAST.search(text[segs[last][1]:segs[last][2]].strip()):
        return "keep", "対比の前の節（標識は後ろの節）"
    anywhere = has(text, marks)
    if anywhere and any(s == sent and has(text[a:b], marks) for s, a, b in segs):
        return "unclear", f"同じ文に標識「{anywhere}」があるが、及ぶか決められない"
    if anywhere or not temporary_flag:
        return "keep", "標識は別の文" if anywhere else "一時的な標識なし"
    return "unclear", "解釈器は一時的としたが、標識がない"
