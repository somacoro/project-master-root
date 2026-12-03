"""解釈器 interp-prompt-v6 の追加規則と、述べられた距離（stated_distances）の検証（次版 v15-dev）。

- v6 = v5（本文は不変）＋ STATED_RULE_V6。距離の評価（distance_feedback）・確認への回答などは v5 のまま。
- 検証（validate_stated）は意味の理解をしない。LLM が返した構造を、原文・数値・単位・値の型・範囲と照合し、
  合わないものを理由つきで捨てる（stated_drops）。正規表現の分類器（analysis/dist_stated_range_dev.py）は使わない。
"""
import re
import unicodedata

from .stated import DIRECTIONS, DURATIONS, KINDS, OBJECTS, VALUE_TYPES

PROMPT_VERSION = "interp-prompt-v6"
VALIDATOR_VERSION = "stated-validate-v1"

STATED_RULE_V6 = """
【述べられた距離（stated_distances、interp-prompt-v6）】ベンチと木の距離について、発話が数値・範囲・相対的な量で述べたものを、意味ごとに分けて列挙する。1つの発話に複数の意味があれば別の項目にする。無ければ []。
- kind:
  operation_target = 今回の操作で実現してほしい距離（「このベンチを木から3〜4m離して」「4mくらいにして」「5m以上にしてください」）。
  preferred_band = 好み・方針として述べた距離（「普段は3〜4mくらいが好き」「今回の展示だけ、もう一つのベンチも5〜6m」「3〜4mくらいだと落ち着く」）。
  acceptance_statement = その範囲なら受け入れるという言明（「3〜4mならどこでもいい」）。範囲の外が嫌だという意味にはしない。
  relative_wish = 今の位置・案からの相対的な希望（「もう少し近づけて」「あと1mほど寄せて」）。
  no_preference = 距離にこだわりが無いという明言（「距離は特にこだわりません」）。
  提示中の案への「近すぎる／遠すぎる／このくらいがよい」は distance_feedback に出し、ここには出さない。今の距離の説明（「今は8.4mも離れている」）は出さない。
- value: {"type": "range|point|at_least|at_most|delta|none", "a": 数|null, "b": 数|null, "unit": "m|cm", "direction": "closer|farther|null"}。
  数は発話に書かれた数字をそのまま写す（換算・丸め・補完をしない）。range は a〜b、point は a、at_least は a 以上、at_most は b 以下。
  relative_wish は type=delta、direction は木に近づけるなら closer・離すなら farther、量が言われていれば a。no_preference は type=none。
- source_span: その項目の根拠を発話から一字一句抜き出す（数値を含む部分）。
- target_ids: その項目が指す物体の object_id（「このベンチ」なら selected_ids、言われていなければ []）。reference_id: 木のIDが言われたときだけ。
- scope: {"objects": "this_object|all_benches|unknown", "duration": "this_request|this_task|lasting|unknown", "exception": bool, "source_span": "範囲の根拠の抜き出し|null"}。
  objects: 「このベンチだけ」→this_object、「ほかのベンチも」「どのベンチも」→all_benches。duration: 「今回だけ・この展示の間」→this_task、「普段・いつも」→lasting。
  「今日は点検なので」のような一時的な事情なら exception=true。言われていない軸は unknown。「好き」「落ち着く」の語だけでは lasting にしない。推測で広げない。
  operation_target の duration は this_request。
- stated_retract: 以前に述べた距離の好み・方針・受容の言明を取り消す発話なら {"kind": "preferred_band|acceptance_statement|no_preference|any", "source_span": "..."}。無ければ null。"""

STATED_SCHEMA = {"stated_distances": [{"kind": "|".join(KINDS),
                                       "value": {"type": "range|point|at_least|at_most|delta|none", "a": "number|null", "b": "number|null",
                                                 "unit": "m|cm", "direction": "closer|farther|null"},
                                       "source_span": "発話の抜き出し", "target_ids": ["id"], "reference_id": "木のID|null",
                                       "scope": {"objects": "|".join(OBJECTS), "duration": "|".join(DURATIONS), "exception": "bool",
                                                 "source_span": "str|null"}}],
                 "stated_retract": {"kind": "preferred_band|acceptance_statement|no_preference|any", "source_span": "str"}}

NUM = re.compile(r"\d+(?:\.\d+)?")
CM = re.compile(r"cm|センチ")
METER = re.compile(r"(?<!c)m|メートル|ｍ")


def _norm(s):
    return unicodedata.normalize("NFKC", s or "")


def numbers_in(span):
    return [float(x) for x in NUM.findall(_norm(span))]


def _num(x):
    if isinstance(x, bool) or x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    try:
        return float(_norm(str(x)).strip())
    except ValueError:
        return "invalid"


def validate_stated(data, utterance, scene, selected_ids=None, domain=(0.0, 30.0)):
    """戻り値 {"stated": [...], "stated_drops": [...], "stated_retract": {...}|None, "stated_notes": [...]}。"""
    out = {"stated": [], "stated_drops": [], "stated_retract": None, "stated_notes": []}
    u = utterance or ""
    objs = {o["object_id"]: o for o in scene["objects"]}
    trees = {k for k, o in objs.items() if o["type_id"] == "tree"}
    items = data.get("stated_distances") if isinstance(data, dict) else None
    if items not in (None, []) and not isinstance(items, list):
        out["stated_drops"].append({"raw": items, "reasons": ["not_a_list"]})
        items = []
    seen = set()
    for raw in items or []:
        why, notes = [], []
        if not isinstance(raw, dict):
            out["stated_drops"].append({"raw": raw, "reasons": ["not_object"]})
            continue
        kind = raw.get("kind")
        if kind not in KINDS:
            why.append("unknown_kind")
        span = str(raw.get("source_span") or "")
        if not span:
            why.append("empty_span")
        elif span not in u:
            why.append("span_not_in_utterance")
        val = raw.get("value") if isinstance(raw.get("value"), dict) else {}
        vt = val.get("type")
        if kind in KINDS and vt not in VALUE_TYPES[kind]:
            why.append(f"value_type_mismatch:{vt}")
        a, b = _num(val.get("a")), _num(val.get("b"))
        if "invalid" in (a, b):
            why.append("value_not_a_number")
        unit = val.get("unit") or "m"
        if unit not in ("m", "cm"):
            why.append(f"unknown_unit:{unit}")
        direction = val.get("direction") if val.get("direction") not in (None, "null") else None
        if not why:
            # 数値と原文の対応: 書かれた数がそのまま根拠の抜き出しにあること（換算・補完は検証で落とす）
            nums = numbers_in(span)
            for x in (a, b):
                if x is not None and not any(abs(x - n) < 1e-9 for n in nums):
                    why.append("value_not_in_span")
                    break
            if unit == "cm" and not CM.search(span):
                why.append("unit_not_in_span")
            if unit == "m" and CM.search(span) and not METER.search(CM.sub("", span)):
                why.append("unit_mismatch")
            need = {"range": (True, True), "point": (True, False), "at_least": (True, False), "at_most": (False, True),
                    "delta": (False, False), "none": (False, False)}.get(vt, (False, False))
            if need[0] and a is None:
                why.append("missing_a")
            if need[1] and b is None:
                if vt == "at_most" and a is not None:
                    b, a = a, None            # 「2m以下」を a に入れた場合（意味は同じ）
                    notes.append("at_most の値を b に移した")
                else:
                    why.append("missing_b")
            if vt == "delta" and direction not in DIRECTIONS:
                why.append("delta_without_direction")
            if vt == "none" and (a is not None or b is not None):
                why.append("none_with_value")
        if not why:
            f = 0.01 if unit == "cm" else 1.0
            am, bm = (a * f if a is not None else None), (b * f if b is not None else None)
            if vt == "range" and am is not None and bm is not None and am > bm:
                am, bm = bm, am
                notes.append("範囲の両端を入れ替えた")
            lo, hi = domain
            if any(x is not None and not (lo <= x <= hi) for x in (am, bm)):
                why.append("out_of_domain")
        if why:
            out["stated_drops"].append({"raw": raw, "reasons": why})
            continue
        sc = raw.get("scope") if isinstance(raw.get("scope"), dict) else {}
        objs_ax = sc.get("objects") if sc.get("objects") in OBJECTS else "unknown"
        dur_ax = sc.get("duration") if sc.get("duration") in DURATIONS else "unknown"
        exc = sc.get("exception") is True
        sspan = str(sc.get("source_span") or "")
        if (objs_ax != "unknown" or dur_ax not in ("unknown", "this_request") or exc) and (not sspan or sspan not in u):
            notes.append("範囲の根拠の抜き出しが発話に無いため、範囲は不明とする")
            objs_ax, dur_ax, exc, sspan = "unknown", "unknown", False, ""
        if kind == "operation_target":
            if dur_ax not in ("this_request", "unknown"):
                notes.append(f"操作目標の期間 {dur_ax} は this_request として扱う")
            dur_ax = "this_request"
        tids = [t for t in (raw.get("target_ids") or []) if isinstance(t, str)]
        bad = [t for t in tids if t not in objs]
        if bad:
            notes.append(f"存在しない物体ID {bad} を対象から外した")
            tids = [t for t in tids if t in objs]
        ref = raw.get("reference_id")
        if ref in (None, "null", ""):
            ref = None
        elif ref not in trees:
            notes.append(f"参照 {ref} は木ではないため使わない")
            ref = None
        key = (kind, vt, a, b, unit, direction, objs_ax, dur_ax, exc)
        if key in seen:
            notes.append("同じ発話の重複項目を1つにまとめた")
            out["stated_notes"] += notes
            continue
        seen.add(key)
        out["stated"].append({"kind": kind, "source_span": span,
                              "value": {"type": vt, "a": a, "b": b, "unit": unit, "direction": direction, "a_m": am, "b_m": bm},
                              "target_ids": tids, "target_cue": "named" if tids else "unknown", "reference_id": ref,
                              "scope": {"objects": objs_ax, "duration": dur_ax, "exception": exc, "source_span": sspan or None},
                              "notes": notes})
        out["stated_notes"] += notes
    rt = data.get("stated_retract") if isinstance(data, dict) else None
    if isinstance(rt, dict) and rt.get("kind") not in (None, "null"):
        sp = str(rt.get("source_span") or "")
        if rt.get("kind") in ("preferred_band", "acceptance_statement", "no_preference", "any") and sp and sp in u:
            out["stated_retract"] = {"kind": rt["kind"], "source_span": sp}
        else:
            out["stated_drops"].append({"raw": rt, "reasons": ["retract_invalid_or_span_not_in_utterance"]})
    return out


def has_stated(d):
    return bool(d.get("stated") or d.get("stated_retract"))
