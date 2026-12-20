"""数量の単位と根拠（pw-units-v15、開発版・未採用）。

旧版（iprime3）は数量の単位を台・席・人に限り、新しい項目の「本」「基」等の数量を span の根拠として認めなかった（v14 で屋根 2 基・ステージ 1 基が検証で落ちる）。
一方、v12 の項目（新植など）の数量は検証を通らず、単位の不一致（木を 3 台）や案の番号の数（P002）も最低水準になっていた。
ここでは項目ごとの単位を公開の語彙（interpret13.ITEMS13_INTERP と旧版の項目）から引き、（数, 単位）の組が span にあることと、単位と項目の一致を検査する。
"""
import re

from ..consensus_w5 import iprime3 as I3
from ..consensus_w13 import interpret13 as I13

UNITS15_VERSION = "pw-units-v15"
OLD_UNITS = {"seats": ("席", "人"), "bench_count": ("台",), "rest_seats": ("席", "人")}
UNIT_ALIASES = {"ヶ所": "か所", "箇所": "か所", "カ所": "か所", "ヵ所": "か所"}
UNITS_ALL = ("本", "基", "台", "席", "人", "か所", "区画")
RX_NUM_UNIT15 = re.compile(r"(?<![0-9A-Za-zＡ-Ｚａ-ｚ#＃])(\d+)\s*(本|基|台|席|人|か所|ヶ所|箇所|カ所|ヵ所|区画)")
RX_KANJI = re.compile(r"([一二三四五六七八九十])(?=\s*(?:本|基|台|席|人|か所|ヶ所|箇所|カ所|ヵ所|区画))")


def units_of(item):
    """項目の単位（数量を持てない項目は空）。"""
    item = I13.ALIASES.get(item, item)
    if item in OLD_UNITS:
        return OLD_UNITS[item]
    d = I13.ITEMS13_INTERP.get(item)
    if not d:
        return ()
    if d.get("unit") == "席":
        return ("席", "人")
    if d.get("unit") and d.get("count"):
        return (d["unit"],)
    return ()


def _digits(s):
    s = re.sub(r"[０-９]", lambda m: str("０１２３４５６７８９".index(m.group(0))), s or "")
    return RX_KANJI.sub(lambda m: str(I3.KANJI_NUM[m.group(1)]), s)


def quantity_pairs15(span):
    """span の中の（数, 単位）の組。案の番号・物体の番号として現れる数字は除く（旧版の RX_ID_NUMBER を使う）。"""
    s = _digits(span)
    masked = I3.RX_ID_NUMBER.sub(lambda m: "＿" * len(m.group(0)), s)
    return {(int(m.group(1)), UNIT_ALIASES.get(m.group(2), m.group(2))) for m in RX_NUM_UNIT15.finditer(masked)}


def check_quantity(item, q, span):
    """戻り値: 誤りの一覧（空なら可）。"""
    errs = []
    if not isinstance(q, dict) or not isinstance(q.get("value"), int) or isinstance(q.get("value"), bool) or q["value"] <= 0:
        return ["E6: quantity.value は正の整数"]
    unit = UNIT_ALIASES.get(q.get("unit"), q.get("unit"))
    us = units_of(item)
    if not us:
        errs.append(f"E6: 項目 {item} は数量を持てない（単位の定義がない）")
    elif unit not in us:
        errs.append(f"E6: 単位「{unit}」と項目 {item} が合わない（{item} の単位は {'・'.join(us)}）")
    if (q["value"], unit) not in quantity_pairs15(span or ""):
        errs.append(f"E8: 数量 {q['value']}{unit} の組が span にない（発話の別の数字・案や物体の番号は数量の根拠にしない）")
    if q.get("mode") not in ("delta", "total", "per_scope_each", "unknown"):
        errs.append(f"E6: quantity.mode {q.get('mode')!r}")
    return errs
