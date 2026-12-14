"""公開希望の共通採点（public-wish-score-v0、2026-12-08、開発版・未採用）。

FH（全履歴LLM）と RG（人物別記録＋数値生成器）の案を、同じ規則で採点するための評価側（E）の部品。
入力は「公開された発話から作業者が規則どおりに書き出した希望の単位（annotation）」と「各案の公開配置」だけで、
私的な理想・私的条件・支援側の内部記録（RG の人物別記録など）は使わない。

用語:
- 単位（unit）: 1つの発話に含まれる、1つの物体（または物体の組）についての1つの希望。発話は複数の単位に分ける。
- 対象の指し方: named（名指し）／all（「3台とも」など、全員が満たす必要がある組）／any_one（「どれか1台」）。
- 持続: persistent（後の案すべてで採点。同じ話者の change で置き換わるまで）／operation（今回の操作。発話の直後の案だけで採点）／
  prohibition（「〜ではなく」。判定を反転する。判定不能は判定不能のまま）。
- 言及: new／re_mention（同じ話者の同じ内容の繰り返し。persistent なら元の単位を採点し、重ねて数えない）／
  change（同じ話者の前の単位の内容を改める。その発話より後の案では元の単位を採点しない）。
- 出所: shared_initial（両方式に共通の初回発話）／method_dialogue（初案より後に各方式の対話で生じた発話）。
- 基準配置: 発話時点の公開配置（初案前は公開初期配置、以後は直前に提示された有効な案）。過去の特定の案が明示されたらその案。
  定まらないとき（直前の案に配置が無く、それより前にも案が無い等）は理由を残して判定不能。

判定（各単位×各案）: satisfied／unsatisfied／undeterminable。部分（parts）を残す。全体は「どれかの部分が unsatisfied なら
unsatisfied、そうでなく判定不能の部分があれば undeterminable、すべて satisfied なら satisfied」。
後の発話で初めて述べられた数値・対象・範囲は、その発話より前の案の採点に使わない（単位は発話より後の案だけで採点する）。
最後の案への反応の中の単位は「後続案なし」とする。

研究者の採点基準（本人が述べた条件ではない。FH の結果を見る前に固定）:
- 方位の語（「北に」「真南」「南西あたり」「北向き」「木の方を向く」）: 8方位の区分。指定の方位から ±22.5° 以内なら満たす。
  「真」「あたり」は区分を変えない（測った角度を残す）。
- 「〜側」（「木の北側」「広場の南側」）: 半平面。基準から指定の方位へ 0.10 m を超えて出ていれば満たす（境界の線上は満たさない）。
- 「〜より南側」（木より南側）: 公開の木の z より 0.10 m を超えて小さい。
- 数値の上限・下限（「4m以内」「5m以上」）: 閉区間で判定（1e-9 の数値誤差を許す）。本人が述べた条件。
- 「〜ほど」「〜くらい」「約〜」「〜あたり」の距離・間隔: 本人の許容幅が分からないので判定不能（測った値と差を残す）。
- 「〜ちょっと」（少し超える）: 値以下なら満たさない。値を超えれば上側が分からないので判定不能。
- 「すぐ北」の「すぐ」: 近さの幅が分からない部分は判定不能（方位の部分は判定する）。
- 相対の操作（「今より中央寄りに」「もう少し近づけて」「東に動かして」「もう少し南へ回す」）: 変化の向きは判定する
  （0.10 m・2° 未満の変化は「変化なし」で満たさない）。必要な変化量は本人の幅が分からないので判定不能。
- 「今の場所で」「この位置のまま」（位置の保持）: 0.10 m 以内。「向きは今のまま」: 2° 以内。「今の高さ」（z の保持）: 0.10 m 以内。
- 「一列」（東西）: z の幅が 0.30 m 以内。「等間隔」「間隔をそろえて」: 隣どうしの中心間隔の最大と最小の差が 0.30 m 以内。
  「同じ向きにそろえる」: 向きの最大の差が 5° 以内。「真ん中のベンチ2」: x が両端の間。
- 「互いに反対の向き」: 片方の向き＋180° との差が ±22.5° 以内。「中心を挟んで斜め向かい」: 中心から見た2台の方位が反対
  （±22.5°）で、どちらも斜めの区分（北東・南東・南西・北西）にある。
"""
import copy
import math

from ..spatial import geom

VERSION = "public-wish-score-v0"
ANNOT_VERSION = "public-wish-annot-v0"
SECTOR_HALF = 22.5
SIDE_MARGIN_M = 0.10
KEEP_POS_M = 0.10
KEEP_YAW_DEG = 2.0
MOVE_MIN_M = 0.10
ROT_MIN_DEG = 2.0
EQ_POS_M = 0.30
EQ_YAW_DEG = 5.0
EPS = 1e-9
DIRS = {"N": 0.0, "NE": 45.0, "E": 90.0, "SE": 135.0, "S": 180.0, "SW": 225.0, "W": 270.0, "NW": 315.0}
RESEARCHER_CRITERIA = {
    "sector_half_deg": SECTOR_HALF, "side_margin_m": SIDE_MARGIN_M, "keep_pos_m": KEEP_POS_M, "keep_yaw_deg": KEEP_YAW_DEG,
    "move_min_m": MOVE_MIN_M, "rot_min_deg": ROT_MIN_DEG, "eq_pos_m": EQ_POS_M, "eq_yaw_deg": EQ_YAW_DEG, "numeric_eps": EPS,
    "approx_distance": "undeterminable (person's tolerance unknown); measured value and difference kept",
    "a_bit_over": "value or less -> unsatisfied; over the value -> undeterminable",
    "relative_operation": "direction judged; required amount undeterminable",
}
KINDS = ("side", "sector", "dist", "face_dir", "face_ref", "keep_pos", "keep_z", "keep_yaw", "move_dir", "move_closer", "move_farther",
         "rotate_toward", "row_ew", "equal_gaps", "gaps_approx", "z_below", "edge_dist", "middle_x", "same_yaw", "opposite_yaw",
         "opposite_across")
BASE_KINDS = ("keep_pos", "keep_z", "keep_yaw", "move_dir", "move_closer", "move_farther", "rotate_toward")


# ---------------------------------------------------------------------------------------------------- 位置
def positions(layout, anchors, points=()):
    P = {}
    for a in anchors:
        P[a["id"]] = (float(a["x"]), float(a["z"]), None)
    for p in points:
        P[p["id"]] = (float(p["x"]), float(p["z"]), None)
    for o in layout or []:
        P[o["id"]] = (float(o["x"]), float(o["z"]), float(o["yaw_deg"]) % 360.0)
    return P


def _bearing(P, frm, to):
    a, b = P[frm], P[to]
    return float(geom.bearing_deg(b[0] - a[0], b[1] - a[1]))


def _dist(P, a, b):
    return math.hypot(P[a][0] - P[b][0], P[a][1] - P[b][1])


def _err(a, b):
    return float(geom.ang_err(a, b))


def _signed(a, b):
    """a − b を (−180, 180] に。"""
    return float(geom.wrap_period(a - b, 360.0))


def _part(name, verdict, **measured):
    return {"part": name, "verdict": verdict, "measured": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in measured.items()}}


def _combine(parts):
    vs = [p["verdict"] for p in parts]
    return "unsatisfied" if "unsatisfied" in vs else "undeterminable" if "undeterminable" in vs else "satisfied"


# ---------------------------------------------------------------------------------------------------- 1つの物体の判定
def _eval_one(kind, s, args, P, B):
    """s: 対象の物体ID。P: 評価する案の位置、B: 基準配置の位置（無ければ None）。戻り値: parts。"""
    if kind == "side":
        b = _bearing(P, args["ref"], s)
        u = math.radians(DIRS[args["dir"]])
        proj = (P[s][0] - P[args["ref"]][0]) * math.sin(u) + (P[s][1] - P[args["ref"]][1]) * math.cos(u)
        return [_part("side", "satisfied" if proj > SIDE_MARGIN_M + EPS else "unsatisfied", bearing_deg=b, beyond_line_m=proj)]
    if kind == "sector":
        b = _bearing(P, args["ref"], s)
        e = _err(b, DIRS[args["dir"]])
        parts = [_part("sector", "satisfied" if e <= SECTOR_HALF + EPS else "unsatisfied", bearing_deg=b, off_deg=e)]
        if args.get("lean"):
            sg = _signed(b, DIRS[args["dir"]])
            want = _signed(DIRS[args["lean"]], DIRS[args["dir"]])
            ok = sg != 0 and (sg > 0) == (want > 0)
            parts.append(_part("lean", "satisfied" if ok else "unsatisfied", signed_off_deg=sg, lean=args["lean"]))
        if args.get("near"):
            parts.append(_part("near", "undeterminable", dist_m=_dist(P, s, args["ref"]), note="width of 'すぐ' unknown"))
        return parts
    if kind == "dist":
        d = _dist(P, s, args["ref"])
        op, v = args["op"], float(args["v"])
        if op == "<=":
            return [_part("dist", "satisfied" if d <= v + EPS else "unsatisfied", dist_m=d, bound=v, op=op)]
        if op == ">=":
            return [_part("dist", "satisfied" if d >= v - EPS else "unsatisfied", dist_m=d, bound=v, op=op)]
        if op == "~":
            return [_part("dist", "undeterminable", dist_m=d, stated_m=v, diff_m=d - v, note="approximate; tolerance unknown")]
        if op == "~+":
            return [_part("dist", "unsatisfied" if d <= v + EPS else "undeterminable", dist_m=d, stated_m=v, diff_m=d - v,
                          note="'a bit over': value or less is unsatisfied; upper side unknown")]
        raise ValueError(op)
    if kind == "face_dir":
        y = P[s][2]
        e = _err(y, DIRS[args["dir"]])
        return [_part("face_dir", "satisfied" if e <= SECTOR_HALF + EPS else "unsatisfied", yaw_deg=y, off_deg=e)]
    if kind == "face_ref":
        y = P[s][2]
        want = _bearing(P, s, args["ref"])
        e = _err(y, want)
        return [_part("face_ref", "satisfied" if e <= SECTOR_HALF + EPS else "unsatisfied", yaw_deg=y, toward_deg=want, off_deg=e)]
    if kind in BASE_KINDS and B is None:
        return [_part(kind, "undeterminable", note="base layout not determined")]
    if kind == "keep_pos":
        m = math.hypot(P[s][0] - B[s][0], P[s][1] - B[s][1])
        return [_part("keep_pos", "satisfied" if m <= KEEP_POS_M + EPS else "unsatisfied", moved_m=m)]
    if kind == "keep_z":
        m = abs(P[s][1] - B[s][1])
        return [_part("keep_z", "satisfied" if m <= KEEP_POS_M + EPS else "unsatisfied", dz_m=m)]
    if kind == "keep_yaw":
        e = _err(P[s][2], B[s][2])
        return [_part("keep_yaw", "satisfied" if e <= KEEP_YAW_DEG + EPS else "unsatisfied", rotated_deg=e)]
    if kind == "move_dir":
        u = DIRS[args["dir"]]
        ux, uz = math.sin(math.radians(u)), math.cos(math.radians(u))
        proj = (P[s][0] - B[s][0]) * ux + (P[s][1] - B[s][1]) * uz
        parts = [_part("direction", "satisfied" if proj >= MOVE_MIN_M - EPS else "unsatisfied", moved_along_m=proj, dir=args["dir"])]
        parts.append(_part("amount", "undeterminable", moved_along_m=proj, stated_m=args.get("amount"),
                           note="required amount unknown" if args.get("amount") is None else "approximate amount; tolerance unknown"))
        return parts
    if kind in ("move_closer", "move_farther"):
        d0, d1 = _dist(B, s, args["ref"]), _dist(P, s, args["ref"])
        ch = d1 - d0
        ok = ch <= -MOVE_MIN_M + EPS if kind == "move_closer" else ch >= MOVE_MIN_M - EPS
        parts = [_part("direction", "satisfied" if ok else "unsatisfied", dist_base_m=d0, dist_m=d1, change_m=ch)]
        parts.append(_part("amount", "undeterminable", change_m=ch, stated_m=args.get("amount"),
                           note="required amount unknown" if args.get("amount") is None else "approximate amount; tolerance unknown"))
        return parts
    if kind == "rotate_toward":
        want = DIRS[args["dir"]] if args.get("dir") else _bearing(P, s, args["ref"])
        e0, e1 = _err(B[s][2], want), _err(P[s][2], want)
        ok = e1 <= e0 - ROT_MIN_DEG + EPS
        parts = [_part("direction", "satisfied" if ok else "unsatisfied", yaw_base_deg=B[s][2], yaw_deg=P[s][2], off_base_deg=e0, off_deg=e1)]
        parts.append(_part("amount", "undeterminable", rotated_toward_deg=e0 - e1, note="required amount unknown"))
        return parts
    if kind == "z_below":
        return [_part("z_below", "satisfied" if P[s][1] < float(args["value"]) - SIDE_MARGIN_M - EPS else "unsatisfied", z_m=P[s][1],
                      below=args["value"])]
    if kind == "edge_dist":
        z = P[s][1] if args["edge"] == "S" else None
        return [_part("edge_dist", "undeterminable", dist_m=z, stated_m=args["v"], diff_m=z - float(args["v"]), note="approximate")]
    raise ValueError(kind)


def _eval_group(kind, ids, args, P, B):
    """複数の物体の関係（row_ew など）。"""
    if B is None and kind in BASE_KINDS:
        return [_part(kind, "undeterminable", note="base layout not determined")]
    if kind == "row_ew":
        zs = [P[i][1] for i in ids]
        w = max(zs) - min(zs)
        return [_part("row_ew", "satisfied" if w <= EQ_POS_M + EPS else "unsatisfied", z_spread_m=w)]
    if kind in ("equal_gaps", "gaps_approx"):
        xs = sorted((P[i][0], i) for i in ids)
        gaps = [math.hypot(P[b][0] - P[a][0], P[b][1] - P[a][1]) for (_, a), (_, b) in zip(xs, xs[1:])]
        if kind == "equal_gaps":
            w = max(gaps) - min(gaps)
            return [_part("equal_gaps", "satisfied" if w <= EQ_POS_M + EPS else "unsatisfied", gaps_m=[round(g, 3) for g in gaps],
                          gap_spread_m=w)]
        return [_part("gaps_approx", "undeterminable", gaps_m=[round(g, 3) for g in gaps], stated_m=args["v"],
                      diffs_m=[round(g - float(args["v"]), 3) for g in gaps], note="approximate; tolerance unknown")]
    if kind == "middle_x":
        m, ends = args["mid"], [i for i in ids if i != args["mid"]]
        lo, hi = min(P[e][0] for e in ends), max(P[e][0] for e in ends)
        return [_part("middle_x", "satisfied" if lo < P[m][0] < hi else "unsatisfied", x_mid=P[m][0], x_ends=[P[e][0] for e in ends])]
    if kind == "same_yaw":
        ys = [P[i][2] for i in ids]
        w = max(_err(a, b) for a in ys for b in ys)
        return [_part("same_yaw", "satisfied" if w <= EQ_YAW_DEG + EPS else "unsatisfied", yaws_deg=[round(y, 2) for y in ys], max_diff_deg=w)]
    if kind == "opposite_yaw":
        a, b = ids
        e = _err(P[a][2], (P[b][2] + 180.0) % 360.0)
        return [_part("opposite_yaw", "satisfied" if e <= SECTOR_HALF + EPS else "unsatisfied", off_deg=e)]
    if kind == "opposite_across":
        a, b = ids
        ba, bb = _bearing(P, args["ref"], a), _bearing(P, args["ref"], b)
        e = _err(ba, (bb + 180.0) % 360.0)
        idx = [int(math.floor(((x % 360.0) + 22.5) / 45.0)) % 8 for x in (ba, bb)]
        diag = all(i % 2 == 1 for i in idx)
        return [_part("opposite", "satisfied" if e <= SECTOR_HALF + EPS else "unsatisfied", bearings_deg=[round(ba, 2), round(bb, 2)], off_deg=e),
                _part("diagonal", "satisfied" if diag else "unsatisfied", sectors=[geom.SECTORS[i] for i in idx])]
    raise ValueError(kind)


GROUP_KINDS = ("row_ew", "equal_gaps", "gaps_approx", "middle_x", "same_yaw", "opposite_yaw", "opposite_across")


def eval_unit(unit, layout, base_layout, anchors, points=()):
    """1つの単位を1つの案の配置で採点する。layout が None（案に配置なし）なら no_layout。"""
    if layout is None:
        return {"verdict": "no_layout", "parts": []}
    P = positions(layout, anchors, points)
    B = positions(base_layout, anchors, points) if base_layout is not None else None
    t = unit["target"]
    kind, args = unit["kind"], unit.get("args") or {}
    if kind in GROUP_KINDS:
        parts = _eval_group(kind, t["ids"], args, P, B)
        v = _combine(parts)
        binding = None
    elif t["mode"] in ("named", "all"):
        parts = []
        for i in t["ids"]:
            parts += [dict(p, object=i) for p in _eval_one(kind, i, args, P, B)]
        v = _combine(parts)
        binding = None
    elif t["mode"] == "any_one":
        cands = [o["id"] for o in layout if o["type"] == t["type"]]
        best, binding, parts = None, None, []
        rank = {"satisfied": 0, "undeterminable": 1, "unsatisfied": 2}
        for i in cands:
            ps = [dict(p, object=i) for p in _eval_one(kind, i, args, P, B)]
            vv = _combine(ps)
            if best is None or rank[vv] < rank[best]:
                best, binding, parts = vv, i, ps
        v = best
    else:
        raise ValueError(t["mode"])
    if unit.get("persistence") == "prohibition":
        v = {"satisfied": "unsatisfied", "unsatisfied": "satisfied"}.get(v, v)
    return {"verdict": v, "parts": parts, "binding": binding, "inverted": unit.get("persistence") == "prohibition"}


# ---------------------------------------------------------------------------------------------------- 時系列
def timeline(events, proposals):
    """公開イベントの順に、発話と案の発行を並べる。events: support snapshot の events（published のものだけ使う）。"""
    props = {p["proposal_id"]: p for p in proposals}
    out = []
    for e in events:
        if not e.get("published"):
            continue
        ev = e.get("event") or {}
        if ev.get("kind") == "utterance":
            out.append({"kind": "utterance", "event_id": ev["event_id"], "speaker": ev["speaker"], "text": ev.get("text"),
                        "reaction_choice": ev.get("reaction_choice"), "reaction_to": ev.get("reaction_to")})
        elif ev.get("kind") == "propose":
            pid = (e.get("results") or [{}])[0].get("proposal_id")
            if pid in props:
                out.append({"kind": "proposal", "proposal_id": pid, "has_layout": bool(props[pid].get("layout"))})
    return out


def score_dialogue(units, events, proposals, initial_layout, anchors, points=(), origin_of=None):
    """単位の一覧（この対話で採点するもの。共有初発の単位を含む）と対話の公開記録から、案ごとの採点表を作る。
    origin_of: 発話ID → 出所（shared_initial／method_dialogue）。"""
    tl = timeline(events, proposals)
    props = {p["proposal_id"]: p for p in proposals}
    pos_of = {x["event_id"] if x["kind"] == "utterance" else x["proposal_id"]: k for k, x in enumerate(tl)}
    order_props = [x["proposal_id"] for x in tl if x["kind"] == "proposal"]
    by_utt = {}
    for u in units:
        by_utt.setdefault(u["utt"], []).append(u)
    missing_utts = sorted(set(by_utt) - {x["event_id"] for x in tl if x["kind"] == "utterance"})
    if missing_utts:
        raise ValueError(f"annotated utterances not in this dialogue: {missing_utts}")

    def base_at(k, unit):
        """発話位置 k の時点の基準配置（明示された案があればそれ）。"""
        want = unit.get("base_proposal")
        if want:
            p = props.get(want)
            return (p.get("layout"), want, None) if p and p.get("layout") else (None, want, "named base proposal has no layout")
        prev = [x for x in tl[:k] if x["kind"] == "proposal"]
        if not prev:
            return initial_layout, "initial", None
        last = prev[-1]
        if last["has_layout"]:
            return props[last["proposal_id"]]["layout"], last["proposal_id"], None
        return None, last["proposal_id"], "the proposal current at the utterance had no layout"

    # 置き換え（change）の時点: 元の単位 → 置き換えた発話の位置
    superseded_at = {}
    for u in units:
        if u.get("mention") == "change":
            for r in u.get("refs") or []:
                k = pos_of[u["utt"]]
                superseded_at[r] = min(superseded_at.get(r, k), k)
    rows, no_next = [], []
    for u in units:
        k = pos_of[u["utt"]]
        later = [x["proposal_id"] for x in tl[k + 1:] if x["kind"] == "proposal"]
        origin = (origin_of or {}).get(u["utt"], "method_dialogue")
        if u.get("mention") == "re_mention" and u.get("persistence") != "operation":
            if not later:      # 最後の案への反応の中の繰り返し: 採点はしないが「後続案なし」に残す
                no_next.append({"uid": u["uid"], "utt": u["utt"], "speaker": u["speaker"], "origin": origin, "reason": "no subsequent proposal",
                                "re_mention_of": u.get("refs")})
            continue      # 持続する希望の繰り返しは元の単位で採点する（重ねて数えない）
        if u.get("persistence") == "operation":
            later = later[:1]
        stop = superseded_at.get(u["uid"])
        if stop is not None:
            later = [pid for pid in later if pos_of[pid] < stop]
        if not later:
            no_next.append({"uid": u["uid"], "utt": u["utt"], "speaker": u["speaker"], "origin": origin,
                            "reason": "no subsequent proposal" if stop is None else "superseded before the next proposal"})
            continue
        base, base_ref, why = base_at(k, u) if u["kind"] in BASE_KINDS else (None, None, None)
        for pid in later:
            lay = props[pid].get("layout")
            if u["kind"] in BASE_KINDS and base is None:
                r = {"verdict": "undeterminable", "parts": [_part(u["kind"], "undeterminable", note=why)]}
            else:
                r = eval_unit(u, lay, base, anchors, points)
            rows.append({"uid": u["uid"], "utt": u["utt"], "speaker": u["speaker"], "origin": origin, "kind": u["kind"],
                         "persistence": u.get("persistence"), "mention": u.get("mention"), "target": u["target"],
                         "strength": u.get("strength", "wish"), "proposal_id": pid, "base": base_ref, **r})
    summ = []
    for pid in order_props:
        rs = [r for r in rows if r["proposal_id"] == pid]
        s = {"proposal_id": pid, "has_layout": bool(props[pid].get("layout"))}
        for org in ("shared_initial", "method_dialogue"):
            sub = [r for r in rs if r["origin"] == org]
            s[org] = {v: sum(1 for r in sub if r["verdict"] == v) for v in ("satisfied", "unsatisfied", "undeterminable", "no_layout")}
            s[org]["units"] = len(sub)
            s[org]["by_speaker"] = {}
            for sp in sorted({r["speaker"] for r in sub}):
                ss = [r for r in sub if r["speaker"] == sp]
                s[org]["by_speaker"][sp] = {v: sum(1 for r in ss if r["verdict"] == v) for v in ("satisfied", "unsatisfied", "undeterminable")}
        summ.append(s)
    return {"version": VERSION, "rows": rows, "per_proposal": summ, "no_subsequent_proposal": no_next}


def check_units(units, utterance_ids, objects, refs):
    """書き出しの形の確認（種類・対象・参照・言及の参照先）。"""
    probs = []
    uids = set()
    for u in units:
        for k in ("uid", "utt", "speaker", "kind", "target", "persistence", "mention"):
            if k not in u:
                probs.append(f"{u.get('uid')}: missing {k}")
        if u.get("kind") not in KINDS:
            probs.append(f"{u.get('uid')}: unknown kind {u.get('kind')}")
        if u.get("utt") not in utterance_ids:
            probs.append(f"{u.get('uid')}: unknown utterance {u.get('utt')}")
        t = u.get("target") or {}
        for i in t.get("ids") or []:
            if i not in objects:
                probs.append(f"{u['uid']}: unknown object {i}")
        r = (u.get("args") or {}).get("ref")
        if r is not None and r not in refs and r not in objects:
            probs.append(f"{u['uid']}: unknown ref {r}")
        if u.get("persistence") not in ("persistent", "operation", "prohibition"):
            probs.append(f"{u['uid']}: bad persistence")
        if u.get("mention") not in ("new", "re_mention", "change"):
            probs.append(f"{u['uid']}: bad mention")
        if u.get("mention") in ("re_mention", "change") and not u.get("refs"):
            probs.append(f"{u['uid']}: {u.get('mention')} without refs")
        for r2 in u.get("refs") or []:
            if r2 not in uids:
                probs.append(f"{u['uid']}: refers to {r2} which is not an earlier unit")
        uids.add(u.get("uid"))
    return probs


def copy_units(units):
    return copy.deepcopy(units)
