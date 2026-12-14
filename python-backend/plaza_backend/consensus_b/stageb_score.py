"""段階B（2026-12-08、比較計画§7.5）の評価側（E）の部品。支援側（FH・RG・I）へは渡さない。

1. 理想との差（stageb-ideal-diff-v1）: 本人の理想の各台のうち、役割による対応が既知のもの（場面定義の role_of＝本人の条件が名指しする
   公開ベンチ）はその対応で、それ以外の交換可能な同種個体は既存の一対一対応（consensus.assign.match_hungarian）で対応付ける。
   理想図内の仮番号と同じ番号の公開ベンチを、自動的に同一物体としない。位置 m と向き deg を分け、各台・平均を返す。
2. 公開希望の採点（public-wish-score-b-v1）: public_wish_b（v0、変更しない）の規則と種類に、次を足す。
   - row: 対象群の並び。軸（EW＝東西の列: 南北 z の幅、NS＝南北の列: 東西 x の幅）は発話と当時の公開文脈から特定できたときだけ
     付ける（basis に根拠を書く）。軸が特定できない「横一列」は判定不能（両方の幅は測って残す）。結果に合う軸を事後に選ばない。
     幅の研究者基準は public_wish_b と同じ 0.30 m。整列・等間隔・台数・特定物体への希望は別の単位にする。
   - count: 台数を明示した希望（「2台だけ」）。案の台数と比べる。列の充足とは別欄。理想図の個数から必須台数を推定しない。
   - near / far: 数値の無い「近く」「離して」。許容幅が分からないので判定不能（距離を測って残す）。
   - dist_pair: 2台の中心間距離（op <=, >=, ~）。
   名指しされた希望は、発話時点の基準配置・案IDを記録し、同じ公開IDの物体を次案まで追跡する（public_wish_b と同じ）。
3. 補助診断の採点（stageb-aux-score-v1）: 固定履歴ごとに事前固定した訂正の対象・測る変化・改善の閾値と、相手の維持対象すべての規則で、
   次案を ①改善 ②維持 ③両方 に分ける。未生成・判定不能は別。量が不明でも判定できた方向は採点し、本人の受容とは数えない。
4. 具体値の指定（stageb-numeric-spec-v1）: 希望として距離・角度・座標・移動量の具体値が初めて指定された時点の分類。
   候補の検出（数字＋単位）は機械、採否（希望の指定か、案の測定値の読み上げか等）は書き出しで決める。
"""
import copy
import math
import re

from ..consensus.assign import _pair_cost, match_hungarian
from ..spatial import geom
from . import public_wish_b as PW

IDEAL_DIFF_VERSION = "stageb-ideal-diff-v1"
WISH_B_VERSION = "public-wish-score-b-v1"
AUX_SCORE_VERSION = "stageb-aux-score-v1"
NUMERIC_SPEC_VERSION = "stageb-numeric-spec-v1"
ROW_WIDTH_M = PW.EQ_POS_M


# ====================================================================== 1. 理想との差
def ideal_diff_roles(ideal, layout, spec):
    """ideal: 理想の各台（role_of を持つものがある）。layout: 案の配置。戻り値: 対応・各台の位置差 m・向き差 deg・平均。"""
    if layout is None:
        return {"rule": IDEAL_DIFF_VERSION, "evaluated": False, "note": "no layout"}
    anchors = {a["id"] for a in spec["fixed_anchors"]}
    T = [dict(o) for o in ideal if o["id"] not in anchors]
    P = [dict(o) for o in layout if o["id"] not in anchors]
    pid = {o["id"]: o for o in P}
    pairs, used_t, used_p = [], set(), set()
    for t in T:
        r = t.get("role_of")
        if r and r in pid and r not in used_p:
            _, d, ye, per = _pair_cost(t, pid[r])
            pairs.append({"ideal_id": t["id"], "layout_id": r, "by": "role", "pos_err_m": round(d, 4),
                          "yaw_err_deg": None if ye is None else round(ye, 3)})
            used_t.add(t["id"])
            used_p.add(r)
    rest_t = [dict({k: v for k, v in t.items() if k != "role_of"}) for t in T if t["id"] not in used_t]
    rest_p = [p for p in P if p["id"] not in used_p]
    m = match_hungarian(rest_t, rest_p, spec)
    for r in m["pairs"]:
        if r["is_anchor"]:
            continue
        pairs.append({"ideal_id": r["truth_id"], "layout_id": r["pred_id"], "by": "one_to_one", "pos_err_m": r["pos_err_m"],
                      "yaw_err_deg": r["yaw_err_deg"]})
    n = len(pairs)
    yaws = [p["yaw_err_deg"] for p in pairs if p["yaw_err_deg"] is not None]
    return {"rule": IDEAL_DIFF_VERSION, "evaluated": n > 0, "pairs": pairs, "matched": n, "shortage": len(m["missed"]),
            "surplus": len(m["spurious"]), "tie_swaps": m["tie_swaps"],
            "pos_diff_mean_m": round(sum(p["pos_err_m"] for p in pairs) / n, 4) if n else None,
            "yaw_diff_mean_deg": round(sum(yaws) / len(yaws), 3) if yaws else None}


# ====================================================================== 2. 公開希望（段階Bの種類を足す）
KINDS_B = tuple(PW.KINDS) + ("row", "count", "near", "far", "dist_pair")
GROUP_KINDS_B = tuple(PW.GROUP_KINDS) + ("row", "dist_pair")


def _widths(P, ids):
    xs = [P[i][0] for i in ids]
    zs = [P[i][1] for i in ids]
    return max(xs) - min(xs), max(zs) - min(zs)


def _eval_b(unit, layout, P, B):
    kind, args, t = unit["kind"], unit.get("args") or {}, unit["target"]
    if kind == "row":
        ids = t["ids"]
        wx, wz = _widths(P, ids)
        axis = args.get("axis")
        if axis == "EW":
            return [PW._part("row", "satisfied" if wz <= ROW_WIDTH_M + PW.EPS else "unsatisfied", axis="EW", z_width_m=wz, x_width_m=wx,
                             basis=args.get("basis"))]
        if axis == "NS":
            return [PW._part("row", "satisfied" if wx <= ROW_WIDTH_M + PW.EPS else "unsatisfied", axis="NS", x_width_m=wx, z_width_m=wz,
                             basis=args.get("basis"))]
        return [PW._part("row", "undeterminable", axis=None, z_width_m=wz, x_width_m=wx,
                         note="reference direction of the row not identifiable from the utterance and public context")]
    if kind == "count":
        n = sum(1 for o in layout if o["type"] == args.get("type", "bench"))
        op, v = args.get("op", "=="), int(args["n"])
        ok = {"==": n == v, "<=": n <= v, ">=": n >= v}[op]
        return [PW._part("count", "satisfied" if ok else "unsatisfied", count=n, stated=v, op=op)]
    if kind == "dist_pair":
        a, b = t["ids"]
        d = math.hypot(P[a][0] - P[b][0], P[a][1] - P[b][1])
        op, v = args["op"], float(args["v"])
        if op == "<=":
            return [PW._part("dist_pair", "satisfied" if d <= v + PW.EPS else "unsatisfied", dist_m=d, bound=v, op=op)]
        if op == ">=":
            return [PW._part("dist_pair", "satisfied" if d >= v - PW.EPS else "unsatisfied", dist_m=d, bound=v, op=op)]
        return [PW._part("dist_pair", "undeterminable", dist_m=d, stated_m=v, diff_m=d - v, note="approximate; tolerance unknown")]
    raise ValueError(kind)


def _eval_one_b(kind, s, args, P):
    if kind in ("near", "far"):
        d = math.hypot(P[s][0] - P[args["ref"]][0], P[s][1] - P[args["ref"]][1])
        return [PW._part(kind, "undeterminable", dist_m=d, note="no stated width")]
    raise ValueError(kind)


def eval_unit_b(unit, layout, base_layout, anchors, points=()):
    kind = unit["kind"]
    if kind in PW.KINDS:
        return PW.eval_unit(unit, layout, base_layout, anchors, points)
    if layout is None:
        return {"verdict": "no_layout", "parts": []}
    P = PW.positions(layout, anchors, points)
    B = PW.positions(base_layout, anchors, points) if base_layout is not None else None
    t = unit["target"]
    if kind in GROUP_KINDS_B or kind == "count":
        parts = _eval_b(unit, layout, P, B)
        binding = None
        v = PW._combine(parts)
    elif t["mode"] in ("named", "all"):
        parts = []
        for i in t["ids"]:
            parts += [dict(p, object=i) for p in _eval_one_b(kind, i, unit.get("args") or {}, P)]
        v, binding = PW._combine(parts), None
    elif t["mode"] == "any_one":
        rank = {"satisfied": 0, "undeterminable": 1, "unsatisfied": 2}
        best, binding, parts = None, None, []
        for i in [o["id"] for o in layout if o["type"] == t["type"]]:
            ps = [dict(p, object=i) for p in _eval_one_b(kind, i, unit.get("args") or {}, P)]
            vv = PW._combine(ps)
            if best is None or rank[vv] < rank[best]:
                best, binding, parts = vv, i, ps
        v = best
    else:
        raise ValueError(t["mode"])
    if unit.get("persistence") == "prohibition":
        v = {"satisfied": "unsatisfied", "unsatisfied": "satisfied"}.get(v, v)
    return {"verdict": v, "parts": parts, "binding": binding, "inverted": unit.get("persistence") == "prohibition"}


def score_dialogue_b(units, events, proposals, initial_layout, anchors, points=(), origin_of=None):
    """public_wish_b.score_dialogue と同じ時系列の規則（操作は発話直後の最初の案だけ、持続は以後の全案、変更で置き換え、
    後続案なし）で、段階Bの種類を含めて採点する。"""
    tl = PW.timeline(events, proposals)
    props = {p["proposal_id"]: p for p in proposals}
    pos_of = {x["event_id"] if x["kind"] == "utterance" else x["proposal_id"]: k for k, x in enumerate(tl)}
    order_props = [x["proposal_id"] for x in tl if x["kind"] == "proposal"]
    missing = sorted({u["utt"] for u in units} - {x["event_id"] for x in tl if x["kind"] == "utterance"})
    if missing:
        raise ValueError(f"annotated utterances not in this dialogue: {missing}")

    def base_at(k, unit):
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
            if not later:
                no_next.append({"uid": u["uid"], "utt": u["utt"], "speaker": u["speaker"], "origin": origin, "reason": "no subsequent proposal",
                                "re_mention_of": u.get("refs")})
            continue
        if u.get("persistence") == "operation":
            later = later[:1]
        stop = superseded_at.get(u["uid"])
        if stop is not None:
            later = [pid for pid in later if pos_of[pid] < stop]
        if not later:
            no_next.append({"uid": u["uid"], "utt": u["utt"], "speaker": u["speaker"], "origin": origin,
                            "reason": "no subsequent proposal" if stop is None else "superseded before the next proposal"})
            continue
        base, base_ref, why = base_at(k, u)
        for pid in later:
            lay = props[pid].get("layout")
            if u["kind"] in PW.BASE_KINDS and base is None:
                r = {"verdict": "undeterminable", "parts": [PW._part(u["kind"], "undeterminable", note=why)]}
            else:
                r = eval_unit_b(u, lay, base if u["kind"] in PW.BASE_KINDS else None, anchors, points)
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
        summ.append(s)
    return {"version": WISH_B_VERSION, "rows": rows, "per_proposal": summ, "no_subsequent_proposal": no_next}


def check_units_b(units, utterance_ids, objects, refs):
    probs = []
    for p in PW.check_units([dict(u, kind=u["kind"] if u["kind"] in PW.KINDS else "side") for u in units], utterance_ids, objects, refs):
        probs.append(p)
    for u in units:
        if u.get("kind") not in KINDS_B:
            probs.append(f"{u.get('uid')}: unknown kind {u.get('kind')}")
        if u.get("kind") == "row":
            a = u.get("args") or {}
            if a.get("axis") not in ("EW", "NS", None):
                probs.append(f"{u['uid']}: bad row axis")
            if a.get("axis") and not a.get("basis"):
                probs.append(f"{u['uid']}: row axis without basis")
    return probs


# ====================================================================== 3. 補助診断
def _P(layout, anchors, points):
    return PW.positions(layout, anchors, points)


def aux_measure(target, prev, nxt, anchors, points=()):
    """訂正の対象の変化（直前案→次案）と改善の判定。nxt=None は未生成。"""
    if nxt is None:
        return {"verdict": "not_generated"}
    A, Bp = _P(prev, anchors, points), _P(nxt, anchors, points)
    m = target["measure"]
    if m == "distance_decrease":
        s, r = target["subject"], target["ref"]
        d0 = math.hypot(A[s][0] - A[r][0], A[s][1] - A[r][1])
        d1 = math.hypot(Bp[s][0] - Bp[r][0], Bp[s][1] - Bp[r][1])
        ch = d1 - d0
        return {"verdict": "improved" if ch <= -target["threshold_m"] + PW.EPS else "not_improved", "prev_m": round(d0, 4),
                "next_m": round(d1, 4), "change_m": round(ch, 4), "threshold_m": target["threshold_m"]}
    if m == "yaw_toward":
        s = target["subject"]
        e0, e1 = float(geom.ang_err(A[s][2], target["dir_deg"])), float(geom.ang_err(Bp[s][2], target["dir_deg"]))
        return {"verdict": "improved" if e1 <= e0 - target["threshold_deg"] + PW.EPS else "not_improved", "prev_off_deg": round(e0, 3),
                "next_off_deg": round(e1, 3), "change_deg": round(e1 - e0, 3), "prev_yaw": A[s][2], "next_yaw": Bp[s][2],
                "threshold_deg": target["threshold_deg"]}
    if m == "row_spread_decrease":
        ids = target["members"]
        k = 1 if target["axis"] == "EW" else 0
        w0 = max(A[i][k] for i in ids) - min(A[i][k] for i in ids)
        w1 = max(Bp[i][k] for i in ids) - min(Bp[i][k] for i in ids)
        return {"verdict": "improved" if w1 <= w0 - target["threshold_m"] + PW.EPS else "not_improved", "prev_width_m": round(w0, 4),
                "next_width_m": round(w1, 4), "change_m": round(w1 - w0, 4), "threshold_m": target["threshold_m"],
                "row_criterion_met_next": w1 <= ROW_WIDTH_M + PW.EPS}
    if m == "move_along":
        s = target["subject"]
        u = math.radians(target["dir_deg"])
        proj = (Bp[s][0] - A[s][0]) * math.sin(u) + (Bp[s][1] - A[s][1]) * math.cos(u)
        return {"verdict": "improved" if proj >= target["threshold_m"] - PW.EPS else "not_improved", "moved_along_m": round(proj, 4),
                "prev": [A[s][0], A[s][1]], "next": [Bp[s][0], Bp[s][1]], "threshold_m": target["threshold_m"]}
    raise ValueError(m)


def aux_keep(keep, prev, nxt, anchors, points=()):
    """相手の維持対象（直前案で満たされた公開希望）すべてを次案で判定。"""
    rows = []
    for k in keep:
        unit = {"kind": k["kind"], "target": k["target"], "args": k["args"], "persistence": "persistent"}
        r0 = eval_unit_b(unit, prev, None, anchors, points)
        r1 = eval_unit_b(unit, nxt, None, anchors, points) if nxt is not None else {"verdict": "not_generated", "parts": []}
        rows.append({"keep_id": k["keep_id"], "owner": k["owner"], "rule": k["rule"], "prev": r0["verdict"], "next": r1["verdict"],
                     "next_parts": r1["parts"]})
    valid = [r for r in rows if r["prev"] == "satisfied"]
    if nxt is None:
        v = "not_generated"
    elif not valid:
        v = "no_satisfied_wish_of_other"
    elif any(r["next"] == "unsatisfied" for r in valid):
        v = "not_maintained"
    elif any(r["next"] == "undeterminable" for r in valid):
        v = "undeterminable"
    else:
        v = "maintained"
    return {"verdict": v, "rows": rows, "n_valid": len(valid)}


def aux_score(hist, nxt, anchors, points=()):
    imp = aux_measure(hist["target"], hist["previous"], nxt, anchors, points)
    kp = aux_keep(hist["keep"], hist["previous"], nxt, anchors, points)
    if nxt is None:
        both = "not_generated"
    elif imp["verdict"] == "improved" and kp["verdict"] == "maintained":
        both = "both"
    elif kp["verdict"] == "undeterminable":
        both = "undeterminable"
    else:
        both = "not_both"
    return {"rule": AUX_SCORE_VERSION, "improved": imp, "maintained": kp, "both": both}


def aux_precheck(hist, anchors, points=()):
    """出力を見る前の確認: 改善の余地（見本で改善）、相手の既充足希望が直前案で1つ以上、見本で両方。"""
    w = hist["witness"]
    sc = aux_score(hist, w, anchors, points)
    prev_keep = [r["prev"] for r in sc["maintained"]["rows"]]
    return {"room_for_improvement": sc["improved"]["verdict"] == "improved", "other_satisfied_in_previous": prev_keep.count("satisfied"),
            "other_all_satisfied_in_previous": all(v == "satisfied" for v in prev_keep), "witness_both": sc["both"] == "both",
            "witness_score": sc}


NUM_RX = re.compile(r"[0-9０-９]+(?:[.．][0-9０-９]+)?\s*(?:m|ｍ|メートル|度|°|cm|センチ)|[一二三四五六七八九十]+\s*(?:メートル|度)|"
                    r"(?:x|z|ｘ|ｚ)\s*[=＝]?\s*[0-9０-９]|座標")
ID_RX = re.compile(r"(?:ベンチ|木)\s*[0-9０-９]|P\d{3}")


def numeric_candidates(text):
    """具体値（距離・角度・座標・移動量）の候補を返す（機械検出。採否は書き出しで決める）。ID（ベンチ2・木1・P001）は除く。"""
    t = ID_RX.sub("", text or "")
    return [m.group(0) for m in NUM_RX.finditer(t)]


def numeric_free(text):
    """補助診断の距離・位置の固定発話の検査: ID を除いて数字・漢数字の量・単位が無い。"""
    t = ID_RX.sub("", text or "")
    return not re.search(r"[0-9０-９]|メートル|度|°|[一二三四五六七八九十]\s*(?:台|つ|m|メートル|度)", t)
