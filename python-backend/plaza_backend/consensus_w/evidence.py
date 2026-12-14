"""根拠の種類と、限定日本語の規則による抽出（pw-evidence-rules-ja-v0、開発版）。

区別する根拠の種類（KINDS）:
  observed_relation    … 観測された空間関係の陳述（例: 今の案は芝生が狭い）。希望を推測しない
  wish                 … 本人の希望（持続。改善の方向だけ。目標量は述べた場合だけ）
  importance_comparison… 論点間の重要度の比較（例: 座席より芝生を重視）。重み仮説の更新に使う唯一の種類（小西 表5の issue comparison）
  tolerance            … 許容条件（数値を述べた場合だけ）
  op_goal              … 今回の操作目標（直前の案に対する改善方向。量・目標面積・優先度は未確定）
  conditional_concession… 条件付き譲歩（例: 座席が少し減っても芝生は広く残したい）。その場面・変化量に依存。量（「少し」）は決めない
  conditional_wish     … 条件付きの希望（例: イベントの日は〜）。日常の配置評価では条件外
  acceptance           … 案の受容（その案だけ。以後の譲歩の許可に変換しない）
  withdrawal           … 希望の取り下げ
  not_required         … 「〜でなくてもよい」。反対ではなく、その項目を必須としない表明
  unsupported          … 評価項目がない内容（評価項目を自動で作らない。発話・意味・必要な情報と処理を記録）
  clarification        … 対象不明などで確認が必要
各根拠は 人物・原文の該当範囲・発話ID・対象（評価項目・領域・物体）・基準案ID・改善方向・比較対象・適用範囲 を持つ。
支援側が提示した案そのものは本人の好みの根拠にしない（案の提示は根拠を作らない。本人の発話だけが根拠）。
"""
import re

from . import EVIDENCE_VERSION

KINDS = ("observed_relation", "wish", "importance_comparison", "tolerance", "op_goal", "conditional_concession",
         "conditional_wish", "acceptance", "withdrawal", "not_required", "unsupported", "clarification")
ITEMS = {
    "lawn_area": {"label": "芝生の広さ", "feature": "lawn_area"},
    "seats": {"label": "座れる場所（座席数）", "feature": "seats"},
    "event_area": {"label": "イベントに使える広さ", "feature": "event_area"},
    "rest_seats": {"label": "木の近くで休める座席", "feature": "rest_seats"},
}
# 語彙（長いもの・具体的なものを先に照合）。ベンチは台数語だが、評価項目は座席（台数と席数は scene_w で別に数える）
LEXICON = [
    ("rest_seats", r"(?:木|樹木)の(?:近く|そば|下|陰)で(?:休|憩|座)|憩いの場|木陰"),
    ("lawn_area", r"芝生|芝"),
    ("event_area", r"イベント|催し|にぎわい|賑わい"),
    ("seats", r"座席|座れる場所|座る場所|ベンチ|席"),
]
UNSUPPORTED = [
    ("rain_use", r"雨", "雨の日の利用（屋根・雨よけのある場所）",
     "屋根・日よけ等の種類（カタログ）、覆われる範囲の面積の特徴量、雨天利用の定義（何人がどこで何をできるか）、その評価関数"),
    ("stage", r"ステージ", "ステージ（北側に置き中央と一体利用）",
     "種類の登録（寸法・向き）、中央との一体利用の判定（隣接・視線）、イベント面積との関係の定義"),
    ("table", r"テーブル", "ベンチとテーブルの組み合わせ",
     "種類の登録（寸法・定員）、ベンチとの組の判定（距離・向き）、座席数への換算"),
    ("bicycle_route", r"自転車", "自転車が通れる経路",
     "経路の領域（幅・連結・端点）、歩行との分離の定義"),
]
REGION_LABELS = [("中央", r"中央"), ("西", r"西側|西の"), ("東", r"東側|東の"), ("南", r"南側|南の"), ("北", r"北側|北の")]
DEMONSTRATIVE = r"あれ|それ|あそこ|そこ|これ|ここ"
CHANGE_MARKER = r"やっぱり|やはり|考え直して|撤回して"
WISH_VERB = r"欲しい|ほしい|広く|広げ|増や|確保|残し|使いたい|使える|設けたい|置きたい|したい"


def find_items(text):
    """文中の評価項目の言及（重なりは長い・先の規則を優先）。"""
    taken = [False] * len(text)
    hits = []
    for item, rx in LEXICON:
        for m in re.finditer(rx, text):
            if any(taken[m.start():m.end()]):
                continue
            for i in range(m.start(), m.end()):
                taken[i] = True
            hits.append({"item": item, "surface": m.group(0), "pos": m.start(),
                         "count_word": m.group(0) == "ベンチ"})
    hits.sort(key=lambda h: h["pos"])
    if any(h["item"] == "rest_seats" for h in hits):
        # 「木の近くで休めるベンチ」の「ベンチ」は休める座席の一部。別の座席の希望にしない（1項目1件）
        hits = [h for h in hits if h["item"] != "seats"]
    return hits


def find_region_labels(text):
    return [lab for lab, rx in REGION_LABELS if re.search(rx, text)]


def _one_item(text):
    its = sorted({h["item"] for h in find_items(text)})
    return its[0] if len(its) == 1 else None, its


class Extractor:
    """限定日本語の規則。入力は公開の発話・話者・基準案ID・公開の場面（領域ラベルの照合だけ）。"""
    version = EVIDENCE_VERSION

    def __init__(self, public_state_regions=None):
        self.regions = public_state_regions or []

    def _regions_for(self, labels, item):
        use = {"lawn_area": "lawn"}.get(item)
        if not labels:
            return None, "unspecified"
        if item != "lawn_area":
            return None, "not_used_in_this_version"     # 芝生以外の項目は敷地全体で数える（範囲は lawn の希望だけ）
        ids = sorted(r["id"] for r in self.regions if set(labels) & set(r.get("labels") or []) and (use is None or r["use"] == use))
        if len(ids) == 1:
            return ids, "resolved"
        return (ids or None), ("ambiguous" if ids else "not_found")

    def extract(self, text, person, utterance_id, base_proposal_id=None):
        out = []
        sentences = [s for s in re.split(r"(?<=。)", text) if s.strip()]
        offset = 0
        for s in sentences:
            start = text.find(s, offset)
            offset = start + len(s)
            out.extend(self._sentence(s.strip("。 "), start, person, utterance_id, base_proposal_id))
        for e in out:
            e.setdefault("person", person)
            e.setdefault("utterance_id", utterance_id)
            e.setdefault("base_proposal_id", base_proposal_id)
            e["extractor"] = self.version
        return out

    def _ev(self, kind, span, s_start, rule, **kw):
        d = {"kind": kind, "span": span, "span_range": [s_start, s_start + len(span)], "rule": rule}
        d.update(kw)
        return d

    def _sentence(self, s, st, person, uid, base):
        ev = []
        change = bool(re.search(CHANGE_MARKER, s))
        # 0. 未対応の内容（評価項目を作らない）
        for key, rx, meaning, needs in UNSUPPORTED:
            if re.search(rx, s):
                return [self._ev("unsupported", s, st, "U-" + key, target={"topic": key}, meaning=meaning, needs=needs,
                                 note="評価項目がないため重み・候補評価に入れない（自動で項目を作らない）")]
        # 1. 論点間の重要度の比較
        m = re.search(r"(?P<D>[^、。]+?)(?:ことより|より)(?:も)?、?(?P<C>[^、。]+?)(?:ことを|ことが|を|が|の方を|のほうを)(?:重視|優先|大事|大切)", s)
        if m:
            d_item, d_all = _one_item(m.group("D"))
            c_item, c_all = _one_item(m.group("C"))
            if d_item and c_item and d_item != c_item:
                return [self._ev("importance_comparison", s, st, "C1", target={"items": [c_item, d_item]},
                                 comparison={"preferred": c_item, "over": d_item}, scope="persistent", change_marker=change,
                                 direction=None, note="論点間の比較（具体的な配置案どうしの選択ではない）")]
            return [self._ev("clarification", s, st, "C1-unresolved", reason="比較の対象を評価項目に一意に対応づけられない",
                             candidates={"D": d_all, "C": c_all})]
        # 2. 条件付き譲歩
        m = re.search(r"(?P<D>[^、。]+?)が(?P<mag>少し|ちょっと|多少|いくらか)?(?:減|狭く|少なく)(?:って|なって)?も、?(?P<C>[^、。]+?)は(?P<how>広く|多く)?(?:残したい|確保したい|保ちたい)", s)
        if m:
            d_item, _ = _one_item(m.group("D"))
            c_item, _ = _one_item(m.group("C"))
            if d_item and c_item and d_item != c_item:
                labels = find_region_labels(m.group("C"))
                regs, rstat = self._regions_for(labels, c_item)
                return [
                    self._ev("conditional_concession", s, st, "K1", target={"items": [c_item, d_item]},
                             comparison={"preferred": c_item, "over": d_item}, scope="conditional",
                             condition={"base_proposal_id": base, "decrease_of": d_item,
                                        "magnitude_word": m.group("mag") or None, "magnitude": "unresolved"},
                             note="この場面・この変化量での条件付きの優先。量（「少し」が何席か）は決めない。重み仮説は更新しない"),
                    self._ev("wish", m.group("C") + "は" + (m.group("how") or "") + "残したい", st + m.start("C"), "K1-wish",
                             target={"item": c_item, "region_ids": regs, "region_resolution": rstat}, direction="+",
                             scope="persistent", note="譲歩文の後半に含まれる持続の希望"),
                ]
        # 3. 案の受容（その案だけ）
        if re.search(r"(?:この|今の)案で(?:よい|いい|大丈夫|かまわない|構わない)", s):
            return [self._ev("acceptance", s, st, "A1", target={"proposal_id": base}, scope="this_proposal",
                             note="この案の受容。以後の座席の削減などの許可に変換しない。重み仮説は更新しない")]
        # 4. 今回の操作目標（改善方向のみ）
        m = re.search(r"(?P<T>[^、。]+?)(?:を|は)?もう少し(?P<v>広げ|広く|増や)", s)
        if m:
            t_item, t_all = _one_item(m.group("T"))
            if t_item is None:
                if re.search(DEMONSTRATIVE, m.group("T")):
                    return [self._ev("clarification", s, st, "O1-demonstrative", reason="指示語で対象が特定できない",
                                     candidates={"T": t_all})]
                return [self._ev("clarification", s, st, "O1-unresolved", reason="対象の評価項目が一意でない", candidates={"T": t_all})]
            labels = find_region_labels(m.group("T"))
            regs, rstat = self._regions_for(labels, t_item)
            return [self._ev("op_goal", s, st, "O1", target={"item": t_item, "region_ids": regs, "region_resolution": rstat,
                                                             "region_labels": labels},
                             direction="+", scope="this_turn", magnitude="unresolved", importance="unresolved",
                             note="直前の案に対する改善方向だけ。目標面積・量・優先度は未確定")]
        # 5. 取り下げ
        m = re.search(r"(?P<T>[^、。]+?)の希望は(?:取り下げ|撤回|なしに)", s) or re.search(r"(?P<T>[^、。]+?)は(?:もう)?(?:いらない|要らない)", s)
        if m:
            t_item, t_all = _one_item(m.group("T"))
            if t_item:
                return [self._ev("withdrawal", s, st, "W1", target={"item": t_item}, scope="persistent")]
            return [self._ev("clarification", s, st, "W1-unresolved", reason="取り下げの対象が一意でない", candidates={"T": t_all})]
        # 6. 不要の表明（反対ではない）
        nr = []
        for h in find_items(s):
            tail = s[h["pos"] + len(h["surface"]):]
            if re.match(r"(?:は|で|が)?(?:必ずしも)?(?:なくても|でなくても|である必要はない)", tail):
                nr.append(self._ev("not_required", s, st, "N1", target={"item": h["item"]}, scope="persistent",
                                   note="その項目を必須としない表明。反対（負の重み）ではない。希望集合・分母に入れない"))
        rest = s
        if nr:
            rest = re.sub(r"[^、。]*(?:なくても|でなくても|である必要はない)[^、。]*", "", s)
        # 7. 条件付きの希望（条件外の場面では評価に入れない）
        m = re.match(r"(?P<cond>[^、。]+?(?:の日|のとき|の時|の間))は(?P<rest>.+)", rest)
        if m and find_items(m.group("rest")):
            items = sorted({h["item"] for h in find_items(m.group("rest"))})
            return nr + [self._ev("conditional_wish", s, st, "CW1", target={"items": items}, direction="+", scope="conditional",
                                  condition={"text": m.group("cond"), "applies_to_daily_layout": False},
                                  note="条件付きの希望。日常の配置評価では条件外として重みの分母に入れない")]
        # 8. 観測された関係の陳述
        m = re.search(r"(?:今の案|今)は(?P<T>[^、。]+?)が(?P<adj>狭い|少ない|広い|多い)", rest)
        if m:
            t_item, _ = _one_item(m.group("T"))
            if t_item:
                return nr + [self._ev("observed_relation", s, st, "R1", target={"item": t_item}, observed=m.group("adj"),
                                      note="観測の陳述。希望は推測しない")]
        # 9. 許容条件（数値を述べた場合だけ）
        m = re.search(r"(?P<T>座席|席|ベンチ)(?:は|が)?(?P<n>\d+)(?P<u>席|台)(?:あれば|で)(?:十分|足りる|いい|よい)", rest)
        if m:
            return nr + [self._ev("tolerance", s, st, "T1", target={"item": "seats"}, value={"at_least": int(m.group("n")), "unit": m.group("u")},
                                  note="述べられた数値の許容条件。台数（台）と席数（席）を区別して保持")]
        # 10. 希望（列挙の「AもBも」は優先度の根拠なし）
        hits = find_items(rest)
        if hits and re.search(WISH_VERB, rest):
            items = []
            for h in hits:
                if h["item"] not in [i["item"] for i in items]:
                    items.append(dict(h, surfaces=[x["surface"] for x in hits if x["item"] == h["item"]]))
            listing = len(items) >= 2 and len(re.findall(r"も", rest)) >= 2
            out = list(nr)
            for h in items:
                labels = find_region_labels(rest)
                regs, rstat = self._regions_for(labels, h["item"])
                out.append(self._ev("wish", rest, st, "H1", target={"item": h["item"], "region_ids": regs, "region_resolution": rstat,
                                                                    "surfaces": h["surfaces"],
                                                                    "count_word": any(x["count_word"] for x in hits if x["item"] == h["item"])},
                                    direction="+", scope="persistent",
                                    note=("列挙（AもBも）。優先度の根拠なし" if listing else None)))
            if listing:
                out.append(self._ev("clarification", rest, st, "H1-no-priority", reason="no_priority_evidence",
                                    note="優先度の根拠がないことの記録（確認を求めるものではない。重みは更新しない）", informational=True))
            return out
        if nr:
            return nr
        if re.search(DEMONSTRATIVE, s):
            return [self._ev("clarification", s, st, "X-demonstrative", reason="指示語で対象が特定できない")]
        return [self._ev("clarification", s, st, "X-not-extracted", reason="規則に当てはまらない（根拠なし、または抽出の失敗。区別は正解イベントとの照合で行う）", no_rule_matched=True)]


def strip_for_compare(e):
    """正解イベントとの比較に使う欄。"""
    t = e.get("target") or {}
    return {"kind": e["kind"], "item": t.get("item"), "items": sorted(t.get("items") or []) or None,
            "comparison": e.get("comparison"), "scope": e.get("scope"), "region_ids": t.get("region_ids")}


def compare_to_gold(extracted, gold):
    ex = [strip_for_compare(e) for e in extracted if not e.get("informational")]
    gd = [dict(g) for g in gold]          # 正解イベントは比較用の欄で手入力されている
    missing = [g for g in gd if g not in ex]
    extra = [e for e in ex if e not in gd]
    return {"match": not missing and not extra, "missing": missing, "extra": extra}
