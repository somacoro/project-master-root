"""限定した日本語表現 → 構造化イベント（ja-rules-v1、規則による解釈）。

これは対応表現を限定した規則で、自由な日本語の理解ではない。構造化入力・台本での成功を自然対話の性能と報告しない。
対応する表現（RULES に ID を付けて列挙。どの規則で解釈したかを各操作に残す）:
  希望（数値）: 「Xを木1から2〜4mにしたい」「Xは木1から2m以内がいい」「Xを木1から5m以上離したい」「Xは木1から3mくらいがいい」
               「Xを木1から3mにしたい」（値だけ: 述べた値±0.25 m をシステムの充足判定に使い、述べた値は別に残す）
  不可条件   : 「Xが木1から5m未満なのは絶対に嫌」「Xを木1から2m以上は絶対に離さないで」
  許容条件   : 「Xは木1から4mまでなら受け入れられる」「Xは木1から3m以上なら受け入れられる」
  希望（定性）: 「ベンチを左右対称にしたい」「ベンチを向かい合わせたい」「ベンチを東西に一列に並べたい」「Xは南向きがいい」
               「Xを木1と木2の間に置きたい」（三者関係の代表例）
  相対訂正   : 「もう少し右」「(Xを)もう少し北へ」「木からもう少し離して」「木1にもう少し近づけて」→ 今回の操作目標（持続的な希望にしない）
  反応       : 「これでいい」「賛成」→ 受容、「保留」「考えさせて」→ 保留、訂正を含む → 修正要求
  その他     : 「さっきの希望は一番大事」→ 重要度、「さっきの…は取り消します」→ 撤回、「不規則がよい」「もう少し右に向けて」→ 未対応として記録
曖昧なとき（対象のベンチ・木が決まらない、基準の案が無い）は状態を更新せず、確認の問いを返す。
否定の言い方（「…は嫌」「…しないで」「…じゃなくていい」、明示の不可条件 H1/H2 を除く）は補集合へ読み替えず、確認の問いを返す。
未指定の移動量はシステムの規則 relative-step-v1（位置・距離 0.25〜1.0 m）で決め、本人が述べた距離・許容範囲としては保存しない。
向きの相対訂正（「もう少し右に向けて」等）は ja-rules-v1 では未対応として記録し（U2）、移動に読み替えない。
"""
import math
import re
import unicodedata

from ..spatial import geom
from . import PARSE_VERSION

NUM = r"(\d+(?:\.\d+)?)"
STEP_RULE = {"id": "relative-step-v1", "position_m": [0.25, 1.0], "distance_m": [0.25, 1.0],
             "note": "unspecified amount for 'もう少し'; system choice, not the person's stated distance or tolerance"}
VIEW_FRAME = "shared top-down view, north up: 右=東(+x)、左=西(-x)、上=北(+z)、下=南(-z)"
SYSTEM_CRITERIA = {
    "facing_deg": 15.0, "align_m": 0.25, "sym_pos_m": 0.30, "sym_yaw_deg": 10.0, "sector_halfwidth_deg": 22.5,
    "between_lateral_m": 1.0, "between_t": [0.2, 0.8], "approx_m": 0.25,
    "note": "satisfaction criteria for qualitative words (same granularity as the short text rel-policy-v1 coarse); "
            "system criteria, not the person's tolerance",
}
NEG_RX = re.compile(r"ないで|嫌|いやだ|やめ|じゃな|ではな|でなく|たくない|避け|ないほう|ない方|なくて|られない|できない|よくない|いけない|ダメ|だめ")
SPATIAL_RULES = ("A1", "A2", "W0", "W1", "W2", "W3", "W4", "W5", "Q1", "Q2", "Q3", "Q4", "Q5", "D1", "D2", "P1", "X1", "I1", "I2", "R1")
DIRS = {"北": 0.0, "北東": 45.0, "東": 90.0, "南東": 135.0, "南": 180.0, "南西": 225.0, "西": 270.0, "北西": 315.0}
SHIFT = {"右": ("x", +1), "東": ("x", +1), "左": ("x", -1), "西": ("x", -1), "上": ("z", +1), "北": ("z", +1), "下": ("z", -1), "南": ("z", -1)}


def normalize(text):
    t = unicodedata.normalize("NFKC", text)
    t = t.replace("~", "〜").replace("～", "〜").replace("ｍ", "m").replace("メートル", "m")
    t = re.sub(r"(\d)\s*-\s*(\d)", r"\1〜\2", t)
    return t.strip()


class Clarify(Exception):
    def __init__(self, reason, question):
        super().__init__(reason)
        self.reason, self.question = reason, question


# ---------------------------------------------------------------- 物体の参照
def _trees(scene):
    return sorted(i for i, a in scene.anchors.items() if a["type"] == "tree")


def resolve_tree(phrase, scene, ctx, target=None, allow_nearest=False):
    m = re.search(r"(?:木|樹木)\s*(\d+)|T(\d+)", phrase)
    if m:
        i = f"T{m.group(1) or m.group(2)}"
        if i in scene.anchors:
            return scene.obj(i), None
        raise Clarify("unknown_tree", f"「{phrase}」の木が見つかりません。どの木ですか？")
    trees = _trees(scene)
    if len(trees) == 1:
        return scene.obj(trees[0]), "only one tree"
    if allow_nearest and target is not None and ctx.get("proposal_layout"):
        P = scene.layout_lookup(ctx["proposal_layout"])
        if target["id"] in P:
            d = sorted((math.hypot(P[target["id"]]["x"] - scene.anchors[t]["x"], P[target["id"]]["z"] - scene.anchors[t]["z"]), t) for t in trees)
            if len(d) == 1 or d[1][0] - d[0][0] >= 1.0:
                return scene.obj(d[0][1]), f"nearest tree to {target['id']} in the base proposal (unique by >= 1.0 m)"
    raise Clarify("ambiguous_tree", "どの木ですか？（木1・木2 のように番号で指定してください）")


def resolve_movables(phrase, scene, ctx, group_relation=False, need=None):
    """戻り値: (参照の list, 規則の注記)。"""
    sel = ctx.get("selected")
    if re.search(r"この(ベンチ|露店)|選(んだ|択した|択中の)(ベンチ|露店)", phrase):
        if sel and sel in scene.movables:
            return [scene.obj(sel)], "selected object"
        raise Clarify("no_selection", "どのベンチですか？画面で選択してください。")
    m = re.search(r"露店\s*(S\d+)?", phrase)
    if m:
        stalls = sorted(i for i, t in scene.movables.items() if t == "stall")
        if m.group(1) and m.group(1) in scene.movables:
            return [scene.obj(m.group(1))], "named stall"
        if len(stalls) == 1:
            return [scene.obj(stalls[0])], "the only stall"
        raise Clarify("ambiguous_stall", "どの露店ですか？")
    benches = scene.groups.get("bench", [])
    m = re.search(r"ベンチ\s*(\d+)(?!\s*台)", phrase)
    if m and f"bench#{m.group(1)}" in scene.movables:
        return [scene.obj(f"bench#{m.group(1)}")], "shared bench by number"
    if re.search(r"どのベンチ|全部のベンチ|ベンチ(は|を)?全部|すべてのベンチ|全てのベンチ|ベンチ全部", phrase):
        return [scene.obj(b) for b in benches], "all benches (stated)"
    m = re.search(r"ベンチ\s*(\d+)\s*台|(\d+)\s*台のベンチ", phrase)
    if m:
        n = int(m.group(1) or m.group(2))
        if n > len(benches):
            raise Clarify("too_many", f"ベンチは{len(benches)}台です。")
        if n == len(benches):
            return [scene.obj(b) for b in benches], f"{n} benches = all benches"
        uid = ctx.get("utterance_id") or "u"
        return [{"kind": "slot", "id": f"{ctx['speaker']}:{uid}:s{k + 1}", "type": "bench"} for k in range(n)], \
            f"{n} of the benches (any; existential slots for this wish)"
    if "ベンチ" in phrase:
        if len(benches) == 1:
            return [scene.obj(benches[0])], "the only bench"
        if group_relation:
            if need and need < len(benches):
                uid = ctx.get("utterance_id") or "u"
                return [{"kind": "slot", "id": f"{ctx['speaker']}:{uid}:s{k + 1}", "type": "bench"} for k in range(need)], \
                    f"bare 'ベンチ' with a {need}-object relation: {need} of the benches (any)"
            return [scene.obj(b) for b in benches], "bare 'ベンチ' with a group relation: all benches"
        if sel and sel in scene.movables and scene.movables[sel] == "bench":
            return [scene.obj(sel)], "bare 'ベンチ' + selected bench"
        raise Clarify("ambiguous_bench", "どのベンチですか？（選択するか、ベンチ1・どのベンチも・ベンチ1台 のように指定してください）")
    if sel and sel in scene.movables and not phrase.strip():
        return [scene.obj(sel)], "selected object (no explicit subject)"
    raise Clarify("no_subject", "どの物体についての話ですか？")


def resolve_reference(phrase, scene, ctx, target=None, allow_nearest=False):
    if re.search(r"広場の(中心|中央)|中央", phrase):
        return scene.point("plaza_center"), "plaza center (public point)"
    if re.search(r"木|樹木|T\d", phrase):
        return resolve_tree(phrase, scene, ctx, target, allow_nearest)
    refs, note = resolve_movables(phrase, scene, ctx)
    if len(refs) != 1:
        raise Clarify("ambiguous_reference", f"「{phrase}」はどれか1つを指してください。")
    return refs[0], note


# ---------------------------------------------------------------- 帯
def _lin(lo=None, hi=None, source="stated"):
    return {"lo": lo, "hi": hi, "unit": "m", "source": source}


def _ang(center, hw, source):
    return {"center": center, "halfwidth": hw, "period": 360.0, "unit": "deg", "source": source}


def _dist_comps(subjs, ref, band):
    return [{"rel": {"type": "distance", "subject": s, "reference": ref}, "bands": {"distance_m": dict(band)}} for s in subjs]


def _scope(subjs, note):
    return {"status": "stated", "objects": [s["id"] for s in subjs], "rule_note": note}


# ---------------------------------------------------------------- 規則
RULES = [
    ("H1", "hard: Xが<ref>からa m未満なのは絶対に嫌", r"^(?P<s>.+?)(?:が|は|も)(?P<r>.+?)からNUMm未満(?:なのは|は|に(?:なる|する)のは)?絶対(?:に)?(?:嫌|いや|だめ|ダメ)"),
    ("H2", "hard: Xを<ref>からa m以上は絶対に離さないで", r"^(?P<s>.+?)(?:を|は|も)(?P<r>.+?)からNUMm(?:以上|より)(?:は)?絶対(?:に)?離さないで"),
    ("A1", "accept: Xは<ref>からa mまでなら受け入れられる", r"^(?P<s>.+?)(?:が|は|も)(?P<r>.+?)からNUMmまでなら(?:受け入れ|許せ|大丈夫|いい|OK)"),
    ("A2", "accept: Xは<ref>からa m以上なら受け入れられる", r"^(?P<s>.+?)(?:が|は|も)(?P<r>.+?)からNUMm以上なら(?:受け入れ|許せ|大丈夫|いい|OK)"),
    ("W1", "wish band: Xを<ref>からa〜b mにしたい", r"^(?P<s>.+?)(?:を|は|も)(?P<r>.+?)からNUM(?:m)?〜NUMm"),
    ("W2", "wish max: Xは<ref>からa m以内がいい", r"^(?P<s>.+?)(?:を|は|も)(?P<r>.+?)からNUMm以内"),
    ("W3", "wish min: Xを<ref>からa m以上離したい", r"^(?P<s>.+?)(?:を|は|も)(?P<r>.+?)からNUMm以上"),
    ("W4", "wish approx: Xは<ref>からa mくらいがいい", r"^(?P<s>.+?)(?:を|は|も)(?P<r>.+?)からNUMm(?:くらい|ほど|ぐらい)"),
    ("W5", "wish value: Xを<ref>からa mにしたい", r"^(?P<s>.+?)(?:を|は|も)(?P<r>.+?)からNUMm(?:に|の(?:距離|位置)に)?(?:したい|がいい|置きたい|して)"),
    ("W0", "number with a reference but no subject", r"^(?P<r>[^をはもが、]+?)からNUM"),
    ("Q1", "symmetric (left-right / north-south)", r"^(?P<s>.*?)(?:を|は|も)?(?P<k>左右|上下|南北|東西)対称"),
    ("Q2", "face each other", r"^(?P<s>.*?)(?:を|は|も)?(?:向かい合わせ|向かい合)"),
    ("Q3", "in a row", r"^(?P<s>.*?)(?:を|は|も)?(?:(?P<k>東西|南北)(?:方向)?に)?一列"),
    ("Q4", "orientation word", r"^(?P<s>.+?)(?:を|は|も)(?P<k>北東|北西|南東|南西|北|南|東|西)向き"),
    ("Q5", "between (triadic)", r"^(?P<s>.+?)(?:を|は|も)(?P<a>.+?)と(?P<b>.+?)の間"),
    ("D1", "relative: <ref>からもう少し離して", r"(?:(?P<s>.+?)(?:を|は|も))?(?P<r>[^をは]+?)から(?:もう少し|もうちょっと|少し|ちょっと)離"),
    ("D2", "relative: <ref>にもう少し近づけて", r"(?:(?P<s>.+?)(?:を|は|も))?(?P<r>[^をは]+?)に(?:もう少し|もうちょっと|少し|ちょっと)近づけ"),
    ("P1", "relative: もう少し右/左/上/下/東西南北", r"(?:(?P<s>.+?)(?:を|は|も))?(?:もう少し|もうちょっと|少し|ちょっと)(?P<k>右|左|上|下|北|南|東|西)"),
    ("U1", "unsupported: irregular", r"不規則|バラバラ|ばらばら|ランダム|規則的でない"),
    ("U2", "unsupported: relative rotation", r"(?:もう少し|もうちょっと|少し|ちょっと)(?:右|左|上|下|北|南|東|西)(?:に|へ|を)?向"),
    ("I1", "importance high", r"(?:一番|いちばん)大事|最優先"),
    ("I2", "importance low", r"(?:そこまで|あまり)こだわらない|どちらでもいい"),
    ("X1", "withdraw", r"(?:さっき|前|先ほど)の(?P<k>.*?)(?:は)?(?:取り消|撤回)"),
    ("R1", "accept", r"これでいい|それでいい|これで(?:大丈夫|OK|いいです)|賛成|受け入れます|この案でいい"),
    ("R2", "hold", r"保留|考えさせて|ちょっと考えたい|まだ決められない"),
]
RULES = [(i, d, re.compile(p.replace("NUM", NUM))) for i, d, p in RULES]


def parse(text, speaker, scene, store, ctx):
    """ctx: {utterance_id, event_id, selected, proposal_id, proposal_layout}。
    戻り値: {status, ops, rules, notes, reaction}。status: ok / clarification / unsupported / no_match。"""
    t = normalize(text)
    ctx = dict(ctx, speaker=speaker)
    base = {"actor": speaker, "utterance_id": ctx.get("utterance_id"), "event_id": ctx.get("event_id"), "text": text}
    out = {"parse_version": PARSE_VERSION, "text": text, "normalized": t, "ops": [], "rules": [], "notes": [], "status": "ok"}

    def op(kind, payload=None, rule=None, **kw):
        d = dict(base, op=kind, payload=payload or {}, parse_rule=f"{PARSE_VERSION}:{rule}", **kw)
        out["ops"].append(d)
        out["rules"].append(rule)

    hit = {i: rx.search(t) for i, _, rx in RULES}
    is_change = False
    try:
        # 否定の言い方は補集合へ読み替えない（「3m以上は嫌」を「3m未満の希望」や不可条件と決めない）。
        # 明示の不可条件 H1/H2（「…未満なのは絶対に嫌」「…以上は絶対に離さないで」）は否定を規則として持つので除く。
        # 保留だけの発言（「まだ決められない」）も除く。
        neg = NEG_RX.search(t)
        hold_only = hit["R2"] and not any(hit[k] for k in SPATIAL_RULES)
        if neg and not (hit["H1"] or hit["H2"]) and not hold_only and not hit["U1"]:
            raise Clarify("negation_not_supported",
                          "否定の言い方（〜は嫌・〜しないで・〜じゃなくていい）は、この規則では範囲や関係に変換しません。"
                          "望む範囲・配置で言い換えてください（例:「ベンチ1は木1から3m以内がいい」）。"
                          "絶対に避けたい条件なら「…が木1から3m未満なのは絶対に嫌」の形で言ってください。")
        if hit["U1"]:
            op("record_unsupported", {"meaning": "irregular / non-patterned arrangement of the benches",
                                      "needed": "a group-level regularity measure (alignment, symmetry, equal spacing) with a "
                                                "preferred direction (less regular), or explicit negation of specific relations; "
                                                "not converted into negated distance or symmetry"}, "U1")
            out["status"] = "unsupported"
            return out
        if hit["U2"]:
            op("record_unsupported", {"meaning": "relative rotation of an object (turn it a little toward a side/direction)",
                                      "needed": "an orientation operation target (yaw band from the base proposal with a system step rule) "
                                                "and a rule for which way 'right' turns in the shared view; not converted into a move"}, "U2")
            out["status"] = "unsupported"
            return out
        if hit["X1"]:
            kind_txt = hit["X1"].group("k") or ""
            table, opname, key = ("hard_limits", "withdraw_hard_limit", "limit_id") if "絶対" in kind_txt or "絶対" in t else \
                                 ("accept_conds", "withdraw_accept_cond", "cond_id") if "まで" in kind_txt else ("wishes", "withdraw_wish", "wish_id")
            rec = store.last_of(speaker, table)
            if rec is None:
                raise Clarify("nothing_to_withdraw", "取り消す対象が見つかりません。どの希望ですか？")
            op(opname, rule="X1", **{key: rec[key]})
            out["notes"].append(f"withdraw the speaker's most recent active {table} item ({rec[key]})")
        elif hit["I1"] or hit["I2"]:
            rec = store.last_of(speaker, "wishes")
            if rec is None:
                raise Clarify("no_wish", "どの希望の重要度ですか？")
            op("set_importance", {"level": "high" if hit["I1"] else "low"}, "I1" if hit["I1"] else "I2", wish_id=rec["wish_id"])
            out["notes"].append(f"importance of the speaker's most recent wish ({rec['wish_id']})")
        elif hit["H1"] or hit["H2"]:
            m = hit["H1"] or hit["H2"]
            subjs, n1 = resolve_movables(m.group("s"), scene, ctx)
            ref, n2 = resolve_reference(m.group("r"), scene, ctx)
            a = float(m.group(3))
            band = _lin(lo=a, source="stated") if hit["H1"] else _lin(hi=a, source="stated")
            op("add_hard_limit", {"components": _dist_comps(subjs, ref, band)}, "H1" if hit["H1"] else "H2")
            out["notes"] += [n1, n2]
        elif hit["A1"] or hit["A2"]:
            m = hit["A1"] or hit["A2"]
            subjs, n1 = resolve_movables(m.group("s"), scene, ctx)
            ref, n2 = resolve_reference(m.group("r"), scene, ctx)
            a = float(m.group(3))
            band = _lin(hi=a) if hit["A1"] else _lin(lo=a)
            op("add_accept_cond", {"components": _dist_comps(subjs, ref, band)}, "A1" if hit["A1"] else "A2")
            out["notes"] += [n1, n2]
        elif hit["W1"] or hit["W2"] or hit["W3"] or hit["W4"] or hit["W5"]:
            rid = "W1" if hit["W1"] else "W2" if hit["W2"] else "W3" if hit["W3"] else "W4" if hit["W4"] else "W5"
            m = hit[rid]
            subjs, n1 = resolve_movables(m.group("s"), scene, ctx)
            ref, n2 = resolve_reference(m.group("r"), scene, ctx)
            if rid == "W1":
                a, b = float(m.group(3)), float(m.group(4))
                band = _lin(lo=min(a, b), hi=max(a, b))
            elif rid == "W2":
                band = _lin(hi=float(m.group(3)))
            elif rid == "W3":
                band = _lin(lo=float(m.group(3)))
            else:
                a = float(m.group(3))
                band = {"lo": a - SYSTEM_CRITERIA["approx_m"], "hi": a + SYSTEM_CRITERIA["approx_m"], "unit": "m",
                        "source": "stated_value_with_system_criterion", "stated_value": a}
            op("add_wish", {"components": _dist_comps(subjs, ref, band), "scope": _scope(subjs, n1), "durability": "task"}, rid)
            out["notes"] += [n1, n2, "wish band: not a prohibition outside the band, not acceptance of every layout inside it"]
        elif hit["W0"]:
            raise Clarify("no_subject", "どの物体についての希望ですか？（例: ベンチ1を…、どのベンチも…）")
        elif hit["Q1"]:
            m = hit["Q1"]
            subjs, n1 = resolve_movables(m.group("s") or "ベンチ", scene, ctx, group_relation=True)
            kind = "line_x" if m.group("k") in ("左右", "東西") else "line_z"   # 左右・東西対称 = 南北線についての鏡映
            comp = {"rel": {"type": "mirror_group", "members": subjs, "axis": {"kind": kind, "value": None, "id": None}},
                    "bands": {"pos_residual_m": _lin(hi=SYSTEM_CRITERIA["sym_pos_m"], source="system_criterion"),
                              "yaw_residual_deg": _ang(0.0, SYSTEM_CRITERIA["sym_yaw_deg"], "system_criterion")}}
            op("add_wish", {"components": [comp], "scope": _scope(subjs, n1), "durability": "task"}, "Q1")
            out["notes"] += [n1, f"axis {kind} (左右=mirror across a north-south line in the top-down view); axis position not stated -> free",
                             "satisfaction criterion: system (short-text granularity)"]
        elif hit["Q2"]:
            m = hit["Q2"]
            subjs, n1 = resolve_movables(m.group("s") or "ベンチ", scene, ctx, group_relation=True, need=2)
            if len(subjs) != 2:
                raise Clarify("facing_needs_two", "向かい合わせるのはどの2台ですか？")
            comp = {"rel": {"type": "facing_pair", "members": subjs},
                    "bands": {"offset_ab_deg": _ang(0.0, SYSTEM_CRITERIA["facing_deg"], "system_criterion"),
                              "offset_ba_deg": _ang(0.0, SYSTEM_CRITERIA["facing_deg"], "system_criterion")}}
            op("add_wish", {"components": [comp], "scope": _scope(subjs, n1), "durability": "task"}, "Q2")
            out["notes"] += [n1]
        elif hit["Q3"]:
            m = hit["Q3"]
            subjs, n1 = resolve_movables(m.group("s") or "ベンチ", scene, ctx, group_relation=True)
            axis = {"東西": "line_z", "南北": "line_x"}.get(m.group("k"))
            comp = {"rel": {"type": "aligned", "members": subjs, "axis": axis},
                    "bands": {"spread_m": _lin(hi=SYSTEM_CRITERIA["align_m"], source="system_criterion")}}
            op("add_wish", {"components": [comp], "scope": _scope(subjs, n1), "durability": "task"}, "Q3")
            out["notes"] += [n1, "row direction not stated: either east-west or north-south" if axis is None else f"axis {axis}"]
        elif hit["Q4"]:
            m = hit["Q4"]
            subjs, n1 = resolve_movables(m.group("s"), scene, ctx)
            c = DIRS[m.group("k")]
            comps = [{"rel": {"type": "orientation", "subject": s},
                      "bands": {"yaw_deg": _ang(c, SYSTEM_CRITERIA["sector_halfwidth_deg"], "word_sector")}} for s in subjs]
            op("add_wish", {"components": comps, "scope": _scope(subjs, n1), "durability": "task"}, "Q4")
            out["notes"] += [n1, "orientation word = 8-sector (±22.5°)"]
        elif hit["Q5"]:
            m = hit["Q5"]
            subjs, n1 = resolve_movables(m.group("s"), scene, ctx)
            a, na = resolve_reference(m.group("a"), scene, ctx)
            b, nb = resolve_reference(m.group("b"), scene, ctx)
            lo_t, hi_t = SYSTEM_CRITERIA["between_t"]
            comps = [{"rel": {"type": "between", "subject": s, "ends": [a, b]},
                      "bands": {"lateral_m": _lin(hi=SYSTEM_CRITERIA["between_lateral_m"], source="system_criterion"),
                                "t_frac": {"lo": lo_t, "hi": hi_t, "unit": "frac", "source": "system_criterion"}}} for s in subjs]
            op("add_wish", {"components": comps, "scope": _scope(subjs, n1), "durability": "task"}, "Q5")
            out["notes"] += [n1, na, nb]
        elif hit["D1"] or hit["D2"] or hit["P1"]:
            if not ctx.get("proposal_id") or not ctx.get("proposal_layout"):
                raise Clarify("no_base", "どの案に対する訂正ですか？")
            rid = "D1" if hit["D1"] else "D2" if hit["D2"] else "P1"
            m = hit[rid]
            sphrase = (m.group("s") or "").strip()
            if sphrase:
                subjs, n1 = resolve_movables(sphrase, scene, ctx)
            elif ctx.get("selected") in scene.movables:
                subjs, n1 = [scene.obj(ctx["selected"])], "selected object"
            else:
                raise Clarify("no_target", "どの物体を動かしますか？画面で選択してください。")
            if len(subjs) != 1 or subjs[0]["kind"] != "object":
                raise Clarify("one_target", "相対訂正は1つの物体を選んでください。")
            tgt = subjs[0]
            P = scene.layout_lookup(ctx["proposal_layout"])
            lo_s, hi_s = STEP_RULE["position_m"]
            if rid == "P1":
                axis, sign = SHIFT[m.group("k")]
                v0 = P[tgt["id"]][axis]
                band = _lin(lo=round(v0 + lo_s, 4), hi=round(v0 + hi_s, 4), source="system_step_rule") if sign > 0 else \
                    _lin(lo=round(v0 - hi_s, 4), hi=round(v0 - lo_s, 4), source="system_step_rule")
                comps = [{"rel": {"type": "coord", "subject": tgt, "axis": axis}, "bands": {f"{axis}_m": band}}]
                direction = {"word": m.group("k"), "axis": axis, "sign": sign, "frame": VIEW_FRAME}
                base_val = {f"{axis}_m": v0}
            else:
                ref, n2 = resolve_reference(m.group("r"), scene, ctx, target=tgt, allow_nearest=True)
                out["notes"].append(n2)
                r = P[ref["id"]] if ref["kind"] == "object" else {"x": ref["x"], "z": ref["z"]}
                d0 = math.hypot(P[tgt["id"]]["x"] - r["x"], P[tgt["id"]]["z"] - r["z"])
                band = _lin(lo=round(d0 + lo_s, 4), hi=round(d0 + hi_s, 4), source="system_step_rule") if rid == "D1" else \
                    _lin(lo=round(max(d0 - hi_s, 0.0), 4), hi=round(d0 - lo_s, 4), source="system_step_rule")
                comps = [{"rel": {"type": "distance", "subject": tgt, "reference": ref}, "bands": {"distance_m": band}}]
                direction = {"word": "離す" if rid == "D1" else "近づける", "quantity": "distance_m", "sign": +1 if rid == "D1" else -1}
                base_val = {"distance_m": round(d0, 4)}
            op("add_op_target", {"components": comps, "base": {"proposal_id": ctx["proposal_id"], "values": base_val},
                                 "direction": direction, "magnitude": {"status": "unspecified", "system_rule": STEP_RULE}}, rid)
            out["notes"] += [n1, "operation target for the next proposal only (not a lasting wish)"]
            is_change = True
        if any(o["op"] in ("add_wish", "add_hard_limit", "add_op_target", "withdraw_wish",
                           "withdraw_hard_limit", "withdraw_accept_cond") for o in out["ops"]):
            is_change = True   # 重要度・許容条件の表明だけでは修正要求としない
        if ctx.get("proposal_id"):
            if is_change:
                op("reaction", {"proposal_id": ctx["proposal_id"], "response": "request_change"}, "R-change")
            elif hit["R1"]:
                op("reaction", {"proposal_id": ctx["proposal_id"], "response": "accept"}, "R1")
            elif hit["R2"]:
                op("reaction", {"proposal_id": ctx["proposal_id"], "response": "hold"}, "R2")
        if not out["ops"]:
            out["status"] = "no_match"
            out["notes"].append("no ja-rules-v1 pattern matched; state not updated")
    except Clarify as c:
        out["ops"] = []
        out["rules"] = []
        out["status"] = "clarification"
        out["clarification"] = {"reason": c.reason, "question": c.question}
        out["ops"].append(dict(base, op="record_clarification", payload={"reason": c.reason, "question": c.question},
                               parse_rule=f"{PARSE_VERSION}:clarify"))
    out["notes"] = [n for n in out["notes"] if n]
    return out
