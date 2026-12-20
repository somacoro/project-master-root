"""独立評価（pw-evaluate-v13、開発版・未採用）。評価側だけが使う。結果を支援側の選択へ戻さない（支援側のモジュールはこのモジュールを読み込まない）。

第一候補（RQ2）: 本人・時点ごとの重点希望について、基準案からの改善と、他者の既充足の維持。
  重点希望の出所は二つを区別する: (a) 公開原発話からの独立した判定（このモジュールの語の規則。方式の推定重み・方式の解釈を使わない）、(b) 評価側の事前設定の条件（focus=True）
  各条件について、基準案と次案の物理量・充足（met）・改善／維持／悪化を残す。操作要求・最低条件・十分性の別は条件の kind に持たせる
副指標（v12 の案）: 誰かの私的な未達条件が改善し、誰の既充足も失われない
分母（条件書 prereg_v13_second_half.json の H2-7）: planned → evaluable → with_opportunity → joint_available → joint_selected。除いた数は理由ごとに残す
"""
import re
import unicodedata

from ..consensus_w import scene_w as SW
from . import measures13 as M13

EVALUATE13_VERSION = "pw-evaluate-v13"
FOCUS_RX = re.compile(r"(?P<w>[^、。]{1,12}?)(?:が|を|は)?(?:一番|いちばん|何より|特に|最も)(?:大事|大切|ほしい|欲しい|重要|優先)|(?:一番|特に|何より)(?P<w2>[^、。]{1,12}?)(?:が|を)(?:ほしい|欲しい|大事|大切)")
EVAL_WORDS = [("屋根", "covered_seats"), ("ステージ", "stage_center_link"), ("舗装", "surf_paved"), ("机", "social_spots"), ("テーブル", "social_spots"), ("木", "planted_trees"),
              ("芝生", "lawn_area"), ("芝", "lawn_area"), ("席", "seats"), ("ベンチ", "seats"), ("イベント", "event_area"), ("出店", "setup_units"), ("テント", "setup_units")]


def _n(s):
    return unicodedata.normalize("NFKC", s or "")


def focus_from_public(utterances, person):
    """公開原発話からの独立した重点の判定（評価側の規則）。戻り値: (項目 or None, 区分, 根拠)。区分: explicit／single_wish_words／unknown／multiple"""
    found = []
    for u in utterances:
        if u["person"] != person:
            continue
        m = FOCUS_RX.search(_n(u["text"]))
        if m:
            w = m.group("w") or m.group("w2") or ""
            it = next((i for k, i in EVAL_WORDS if k in w), None)
            if it:
                found.append((it, u["utterance_id"]))
    its = sorted({i for i, _ in found})
    if len(its) == 1:
        return its[0], "explicit", [x for _, x in found]
    if len(its) > 1:
        return None, "multiple", [x for _, x in found]
    return None, "unknown", []


def measure(ev, scene, state, item, scope_label=None):
    st = state if isinstance(state, SW.State) else SW.State.from_json(state)
    sc = None if scope_label is None else {"kind": "geographic", "label": scope_label}
    if item in M13.ITEMS13 or item in M13.V12_ITEM_ALIASES:
        return ev.value({"cand_id": "EVAL", "state": st.to_json()}, item, sc)
    if item in ("seats", "rest_seats", "lawn_area", "event_area", "bench_count"):
        if sc is None:
            return float(scene.features(st)[item])
        from ..consensus_w2.geo import RegionalValues
        rv = RegionalValues(scene)
        return rv.value({"cand_id": "EVAL", "state": st.to_json(), "physical_key": None}, item, ev.scopes.get(scope_label))
    if item == "surf_paved":
        from ..consensus_w9 import surface9 as SF9
        a = SF9.SurfaceModel(scene, annotations=None, overlays=[], scopes=ev.scopes).area(st, ("paved",), scope_label)
        return None if a is None else a["usable"]
    return None


def cond_status(v, c):
    if v is None:
        return None
    th = c["threshold"]
    return {">=": v >= th - 1e-9, "<=": v <= th + 1e-9, ">": v > th + 1e-9}[c["op"]]


def evaluate_step(scene, conditions, base_state, next_state, cand_states=(), focus_by_person=None, scopes=None):
    """一つの時点（基準案 → 次案）の評価。conditions: [{id, person, item, scope, op, threshold, kind, focus}]（評価側の条件）。cand_states: 基準案からの候補の配置（改善の機会と両立候補の有無に使う）。"""
    ev = M13.Evaluator13(None, scene, None, scopes=scopes, strict_env=False)
    rows = []
    for c in conditions:
        vb, vn = measure(ev, scene, base_state, c["item"], c.get("scope")), measure(ev, scene, next_state, c["item"], c.get("scope"))
        mb, mn = cond_status(vb, c), cond_status(vn, c)
        d = None if vb is None or vn is None else round(vn - vb, 4)
        sign = 1 if c["op"] in (">=", ">") else -1
        change = None if d is None else ("improved" if sign * d > 1e-9 else ("worsened" if sign * d < -1e-9 else "unchanged"))
        rows.append(dict(c, value_base=vb, value_next=vn, delta=d, met_base=mb, met_next=mn, change=change, lost_satisfied=bool(mb and mn is False)))
    persons = sorted({c["person"] for c in conditions})
    out = {"version": EVALUATE13_VERSION, "rows": rows, "persons": {}}
    cs_eval = []
    for st in cand_states:
        vals = {c["id"]: measure(ev, scene, st, c["item"], c.get("scope")) for c in conditions}
        cs_eval.append(vals)
    for p in persons:
        focus = [r for r in rows if r["person"] == p and r.get("focus")]
        if focus_by_person and p in focus_by_person:
            item, kind, basis = focus_by_person[p]
            if item:
                focus = [r for r in rows if r["person"] == p and r["item"] == item] or focus
        if not focus:
            out["persons"][p] = {"category": "focus_unknown"}
            continue
        if len(focus) > 1:
            out["persons"][p] = {"category": "multiple_focus", "focus": [f["id"] for f in focus]}
            continue
        f = focus[0]
        if f["value_base"] is None:
            out["persons"][p] = {"category": "unevaluable", "focus": f["id"]}
            continue
        others_sat = [r for r in rows if r["person"] != p and r["met_base"]]
        sign = 1 if f["op"] in (">=", ">") else -1
        opp = [i for i, vals in enumerate(cs_eval) if vals[f["id"]] is not None and sign * (vals[f["id"]] - f["value_base"]) > 1e-9]
        joint = [i for i in opp if all(cond_status(cs_eval[i][o["id"]], o) for o in others_sat)]
        selected_joint = f["change"] == "improved" and not any(o["lost_satisfied"] for o in others_sat)
        cat = "evaluable"
        if not cand_states:
            cat = "no_candidate"
        elif not opp:
            cat = "no_room"
        out["persons"][p] = {"category": cat, "focus": f["id"], "focus_change": f["change"], "focus_delta": f["delta"], "n_others_satisfied": len(others_sat), "others_lost": [o["id"] for o in others_sat if o["lost_satisfied"]],
                             "n_candidates": len(cand_states), "n_opportunity": len(opp), "n_joint": len(joint), "selected_joint": selected_joint, "no_satisfied_conditions_of_others": not others_sat}
    sec_impr = [r["id"] for r in rows if r["met_base"] is False and r["change"] == "improved"]
    sec_lost = [r["id"] for r in rows if r["lost_satisfied"]]
    out["secondary"] = {"someone_unmet_improved": bool(sec_impr), "nobody_lost_satisfied": not sec_lost, "improved": sec_impr, "lost": sec_lost, "pass": bool(sec_impr) and not sec_lost}
    return out


def denominators(steps):
    """steps: evaluate_step の出力の一覧（人物 × 時点）。分母と理由ごとの除外。"""
    d = {"planned": 0, "excluded": {}, "evaluable": 0, "no_room": 0, "with_opportunity": 0, "joint_available": 0, "joint_selected": 0, "focus_improved": 0, "others_lost_any": 0}
    for s in steps:
        for p, r in s["persons"].items():
            d["planned"] += 1
            c = r["category"]
            if c in ("focus_unknown", "multiple_focus", "unevaluable", "unsupported", "technical_failure", "no_candidate", "search_truncated"):
                d["excluded"][c] = d["excluded"].get(c, 0) + 1
                continue
            d["evaluable"] += 1
            if c == "no_room":
                d["no_room"] += 1
                continue
            d["with_opportunity"] += 1
            d["focus_improved"] += int(r["focus_change"] == "improved")
            d["others_lost_any"] += int(bool(r["others_lost"]))
            if r["n_joint"] > 0:
                d["joint_available"] += 1
                d["joint_selected"] += int(r["selected_joint"])
    return d
