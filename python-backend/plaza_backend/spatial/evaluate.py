"""評価器（step1-eval-v1）: 元配置（正解）と各出力を読み、次の3つを分けて採点する。

① 画像から抽出した物体・関係と、正解の幾何との差
② 復元配置が、入力された関係（metric または coarse の区間）を満たしたか ＋ 幾何違反
③ 復元配置と元配置との差（位置・円周上の角度差・関係の保存）
交換可能な同種物体は出力ごとに一対一の最小費用対応を1回だけ求め、位置・向き・関係の採点で同じ対応を使う。
公開IDを持つ物体（アンカー、在庫で名前付きの物体）は ID で固定対応し、交換しない。
"""
import itertools
import math

from . import EVAL_VERSION, geom
from .relations import build_relations, evaluate_relations, grounded_from_layout, measure_batch

PROTOCOL = {
    "eval_version": EVAL_VERSION,
    "matching": {
        "anchors": "fixed by public id",
        "named_movables": "fixed by public id when the inventory names a unique object (e.g. stall S1)",
        "interchangeable": "per type, minimum-cost one-to-one assignment (exhaustive); cost = center distance [m] + 0.01 * yaw error [deg] "
                           "(yaw error modulo 180 when either side has an unresolved front; 0 for trees). One assignment per output, "
                           "reused for position, yaw and relation scoring.",
    },
    "tolerances": {
        "extraction": {"pos_m": 0.10, "yaw_deg": 3.0,
                       "relation": "extracted value within the relation's metric halfwidth of the value measured on the truth layout "
                                   "(distance 0.10 m; bearing max(1 deg, atan(0.10 m / d)); own yaw 3 deg; local direction / faces 3 deg + bearing term; "
                                   "aligned spread 0.10 m; symmetry residual 0.15 m / 5 deg)"},
        "reconstruction_metric": {"pos_m": 0.15, "yaw_deg": 5.0},
        "reconstruction_coarse": {"note": "position/yaw versus the original are reported but not judged: coarse relations admit other layouts"},
    },
    "rationale": "Image: 80 px/m (1 px = 0.0125 m). Downstream use: relations shared between people at about 0.5 m / 45 deg granularity "
                 "(short text uses 0.5 m and 8 sectors). Extraction tolerance 0.10 m = 8 px = 1/5 of the 0.5 m text step; 3 deg moves the "
                 "end of a 2 m bench by 0.05 m. Reconstruction tolerance adds relation rounding/solver error: 0.15 m, 5 deg. "
                 "Fixed before any confirmation case was run; not relaxed after results.",
    "pass_rules": {
        "complete": "every stage produced its output without an exception (separate from quality)",
        "extraction_pass": "no missed / spurious drawn objects; all public anchors matched; all expected issues/flags reported and no "
                           "unexpected front_unresolved / merge / count flags; all matched position errors <= pos_m; yaw errors <= yaw_deg "
                           "(modulo 180 for objects drawn without a front band, which must be flagged unresolved); every evaluable "
                           "extracted relation within tolerance",
        "recon_metric_pass": "status 'satisfied' (all input relations at metric level) and no geometry violation; every drawn movable placed "
                             "and matched; position <= 0.15 m and yaw <= 5 deg (modulo 180 for unresolved fronts); unplaced/inventory gaps only "
                             "as pre-registered",
        "recon_coarse_feasible": "status 'satisfied' at coarse level and no geometry violation (difference from the original is reported)",
    },
    "failure_handling": "exceptions -> status 'error' with the message, counted as failures (never dropped); stages not executed -> 'not_run'; "
                        "missing objects are counted as missed; unresolved values are flagged, never filled with 0 or defaults",
    "primary_vs_secondary": "primary = image path, clean rendering, confirmation split. secondary = degraded rendering (blur+noise+JPEG). "
                            "JSON auxiliary path (relations computed from the truth JSON) is aggregated separately and is not image-path evidence.",
}


def _yaw_of(o):
    if o.get("yaw_deg") is not None:
        return o["yaw_deg"], 360.0
    if o.get("yaw_axis_deg") is not None:
        return o["yaw_axis_deg"], 180.0
    return None, None


def _pair_cost(t, p):
    d = math.hypot(t["x"] - p["x"], t["z"] - p["z"])
    if t["type"] == "tree":
        return d, d, 0.0, None
    py, pper = _yaw_of(p)
    ty = t["yaw_deg"]
    per = 180.0 if (pper == 180.0 or p.get("yaw_status") == "axis_only" or not t.get("draw_front", True)) else 360.0
    if py is None:
        return d + 0.01 * 180.0, d, None, per
    ye = geom.ang_err(ty, py, per)
    return d + 0.01 * ye, d, ye, per


def match(truth, pred, spec):
    """truth/pred: [{id,type,x,z,yaw_deg,...}]。戻り値: {pairs:[...], missed:[truth ids], spurious:[pred ids], mapping: pred->truth}。"""
    anchors = {a["id"] for a in spec["fixed_anchors"]}
    named = set()
    for inv in spec["movable_inventory"]:
        if inv.get("ids") and inv["count"] == 1:
            named.update(inv["ids"])
    tmap = {o["id"]: o for o in truth}
    pairs, used_t, used_p = [], set(), set()
    for p in pred:
        if p["id"] in anchors or p["id"] in named:
            if p["id"] in tmap:
                pairs.append((tmap[p["id"]], p))
                used_t.add(p["id"])
                used_p.add(p["id"])
    types = sorted({o["type"] for o in truth} | {o["type"] for o in pred})
    for t in types:
        T = [o for o in truth if o["type"] == t and o["id"] not in used_t and o["id"] not in anchors and o["id"] not in named]
        Pp = [o for o in pred if o["type"] == t and o["id"] not in used_p]
        if not T or not Pp:
            continue
        best = None
        if len(T) <= len(Pp):
            for perm in itertools.permutations(range(len(Pp)), len(T)):
                c = sum(_pair_cost(T[i], Pp[j])[0] for i, j in enumerate(perm))
                if best is None or c < best[0] - 1e-12:
                    best = (c, [(i, j) for i, j in enumerate(perm)])
        else:
            for perm in itertools.permutations(range(len(T)), len(Pp)):
                c = sum(_pair_cost(T[i], Pp[j])[0] for j, i in enumerate(perm))
                if best is None or c < best[0] - 1e-12:
                    best = (c, [(i, j) for j, i in enumerate(perm)])
        for i, j in best[1]:
            pairs.append((T[i], Pp[j]))
            used_t.add(T[i]["id"])
            used_p.add(Pp[j]["id"])
    rows = []
    for t, p in pairs:
        _, d, ye, per = _pair_cost(t, p)
        rows.append({"truth_id": t["id"], "pred_id": p["id"], "type": t["type"], "pos_err_m": round(d, 4),
                     "yaw_err_deg": None if ye is None else round(ye, 3), "yaw_period": per,
                     "is_anchor": t["id"] in anchors})
    return {"pairs": rows, "missed": [o["id"] for o in truth if o["id"] not in used_t],
            "spurious": [o["id"] for o in pred if o["id"] not in used_p],
            "mapping": {r["pred_id"]: r["truth_id"] for r in rows}}


def _truth_lookup_for_pred_ids(truth, mapping, spec):
    tm = {o["id"]: o for o in truth}
    P = {}
    for pid, tid in mapping.items():
        o = tm[tid]
        P[pid] = {"x": o["x"], "z": o["z"], "yaw": o.get("yaw_deg") or 0.0}
    for a in spec["fixed_anchors"]:
        P.setdefault(a["id"], {"x": a["x"], "z": a["z"], "yaw": a.get("yaw_deg") or 0.0})
    return P


def _ids(r):
    ids = [r["subject"]] if r.get("subject") else []
    if r.get("reference", {}).get("kind") == "object":
        ids.append(r["reference"]["id"])
    return ids + list(r.get("members") or [])


def relation_errors(relset, truth, mapping, spec):
    """① 抽出した各関係の値と、同じ関係を正解配置で測った値との差。"""
    P = _truth_lookup_for_pred_ids(truth, mapping, spec)
    out = []
    for r in relset["relations"]:
        if any(i not in P for i in _ids(r)):
            out.append({"rid": r["rid"], "type": r["type"], "status": "not_evaluable"})
            continue
        tv = measure_batch(r, P)
        qs, ok = {}, True
        for k, v in tv.items():
            q = r["quantities"][k]
            per = q.get("period")
            diff = float(geom.wrap_period(q["value"] - float(v), per)) if per else q["value"] - float(v)
            within = abs(diff) <= q["metric"]["halfwidth"] + 1e-9
            ok = ok and within
            qs[k] = {"extracted": q["value"], "truth": round(float(v), 4), "error": round(diff, 4), "tolerance": q["metric"]["halfwidth"], "within": within}
        out.append({"rid": r["rid"], "type": r["type"], "status": "within" if ok else "outside", "quantities": qs})
    return out


def _key(r, idmap):
    def m(i):
        return idmap.get(i, i)
    ref = r.get("reference") or {}
    refk = m(ref["id"]) if ref.get("kind") == "object" else ref.get("id")
    mem = tuple(sorted(m(i) for i in (r.get("members") or [])))
    ax = r.get("axis")
    extra = ax if isinstance(ax, str) else (ax or {}).get("id") or (r.get("center") or {}).get("id")
    return (r["type"], m(r["subject"]) if r.get("subject") else None, refk, mem, extra)


def relation_set_agreement(relset_pred, relset_truth, mapping):
    """抽出した関係集合と、正解から同じ規則で作った関係集合の一致（キーの比較）。"""
    kp = {_key(r, mapping): r["rid"] for r in relset_pred["relations"]}
    kt = {_key(r, {}): r["rid"] for r in relset_truth["relations"]}
    only_t = sorted(set(kt) - set(kp), key=str)
    only_p = sorted(set(kp) - set(kt), key=str)
    return {"n_pred": len(kp), "n_truth": len(kt), "n_common": len(set(kp) & set(kt)),
            "only_in_truth": [{"key": list(map(str, k)), "rid": kt[k]} for k in only_t],
            "only_in_pred": [{"key": list(map(str, k)), "rid": kp[k]} for k in only_p]}


def truth_relset(truth, spec):
    return build_relations(grounded_from_layout(truth, spec, source="truth_layout"), spec, {"kind": "truth_layout"})


def preservation(relset_truth, recon_objs, mapping, level):
    """③ 正解の関係（同じ規則）を、復元配置が保っているか。復元IDを正解IDへ写して測る。"""
    objs = []
    for o in recon_objs:
        tid = mapping.get(o["id"])
        if tid is not None:
            objs.append(dict(o, id=tid))
    ev = evaluate_relations(relset_truth, objs, level=level)
    n_eval = sum(1 for e in ev if e["status"] != "not_evaluable")
    n_ok = sum(1 for e in ev if e["status"] == "satisfied")
    return {"n_relations": len(ev), "n_evaluable": n_eval, "n_preserved": n_ok, "details": ev}


def evaluate_extraction(obs, relset, truth, spec, expected):
    pred = [{"id": d["obs_id"], "type": d["type"], "x": d["metric"]["x"], "z": d["metric"]["z"], "yaw_deg": d["metric"]["yaw_deg"],
             "yaw_axis_deg": d["metric"]["yaw_axis_deg"], "flags": d["flags"], "role": d["role"]} for d in obs["objects"]]
    mt = match(truth, pred, spec)
    tol = PROTOCOL["tolerances"]["extraction"]
    pos_ok = all(r["pos_err_m"] <= tol["pos_m"] for r in mt["pairs"])
    yaw_rows = [r for r in mt["pairs"] if r["type"] != "tree"]
    yaw_ok = all(r["yaw_err_deg"] is not None and r["yaw_err_deg"] <= tol["yaw_deg"] for r in yaw_rows)
    # 前面の未確定は「前面帯を描かなかった物体」だけに出るべき
    tm = {o["id"]: o for o in truth}
    flag_rows = []
    for d in pred:
        tid = mt["mapping"].get(d["id"])
        exp_unres = tid is not None and tm[tid]["type"] != "tree" and not tm[tid].get("draw_front", True)
        got_unres = "front_unresolved" in d["flags"]
        flag_rows.append({"pred_id": d["id"], "truth_id": tid, "expected_front_unresolved": exp_unres, "got_front_unresolved": got_unres,
                          "other_flags": [f for f in d["flags"] if f != "front_unresolved"]})
    front_ok = all(r["expected_front_unresolved"] == r["got_front_unresolved"] for r in flag_rows if r["truth_id"])
    other_flags = [r for r in flag_rows if r["other_flags"]]
    exp_issues = set(expected.get("issues", []))
    got_issues = set(obs["issues"])
    issues_ok = exp_issues <= got_issues and not (got_issues - exp_issues)
    rel_err = relation_errors(relset, truth, mt["mapping"], spec)
    rel_ok = all(r["status"] in ("within", "not_evaluable") for r in rel_err)
    tr = truth_relset(truth, spec)
    agree = relation_set_agreement(relset, tr, mt["mapping"])
    anchors_ok = all(r["truth_id"] in mt["mapping"].values() for r in [{"truth_id": a["id"]} for a in spec["fixed_anchors"]])
    passed = (not mt["missed"] and not mt["spurious"] and anchors_ok and pos_ok and yaw_ok and front_ok and not other_flags
              and issues_ok and rel_ok)
    return {"match": mt, "position_ok": pos_ok, "yaw_ok": yaw_ok, "front_flags": flag_rows, "front_flags_ok": front_ok,
            "unexpected_flags": other_flags, "issues_expected": sorted(exp_issues), "issues_got": sorted(got_issues), "issues_ok": issues_ok,
            "anchors_ok": anchors_ok, "relation_errors": rel_err, "relations_ok": rel_ok, "relation_set_agreement": agree,
            "max_pos_err_m": max([r["pos_err_m"] for r in mt["pairs"]], default=None),
            "max_yaw_err_deg": max([r["yaw_err_deg"] for r in yaw_rows if r["yaw_err_deg"] is not None], default=None),
            "pass": bool(passed)}


def evaluate_reconstruction(recon, relset, truth, spec, expected, level):
    if recon["status"] in ("invalid_input", "nothing_to_place"):
        return {"status": recon["status"], "pass": False, "note": "not solved"}
    sat = evaluate_relations(relset, recon["objects"] + recon.get("anchors", []), level=level)
    n_sat = sum(1 for e in sat if e["status"] == "satisfied")
    n_eval = sum(1 for e in sat if e["status"] != "not_evaluable")
    truth_mov = [o for o in truth if o.get("role") == "movable"]
    mt = match(truth_mov, recon["objects"], spec)
    tol = PROTOCOL["tolerances"]["reconstruction_metric"]
    tr = truth_relset(truth, spec)
    pres = preservation(tr, recon["objects"] + recon.get("anchors", []), dict(mt["mapping"], **{a["id"]: a["id"] for a in spec["fixed_anchors"]}),
                        level)
    exp_unplaced = expected.get("inventory_unplaced", {})
    got_unplaced = {u["type"]: u["missing"] for u in recon.get("inventory_unplaced", [])}
    unplaced_ok = got_unplaced == exp_unplaced and not recon.get("unplaced")
    out = {"status": recon["status"], "relations_satisfied": n_sat, "relations_evaluable": n_eval,
           "geometry_violations": recon.get("geometry_violations", []), "match": mt,
           "max_pos_err_m": max([r["pos_err_m"] for r in mt["pairs"]], default=None),
           "max_yaw_err_deg": max([r["yaw_err_deg"] for r in mt["pairs"] if r["yaw_err_deg"] is not None], default=None),
           "mean_pos_err_m": round(sum(r["pos_err_m"] for r in mt["pairs"]) / len(mt["pairs"]), 4) if mt["pairs"] else None,
           "preservation": {k: v for k, v in pres.items() if k != "details"},
           "preservation_violations": [d for d in pres["details"] if d["status"] == "violated"],
           "unplaced_ok": unplaced_ok, "inventory_unplaced": got_unplaced, "dof": recon.get("dof"),
           "n_alternatives": len(recon.get("alternatives", []))}
    geom_ok = not recon.get("geometry_violations")
    if level == "metric":
        within = all(r["pos_err_m"] <= tol["pos_m"] and (r["yaw_err_deg"] is None or r["yaw_err_deg"] <= tol["yaw_deg"]) for r in mt["pairs"])
        out["pass"] = bool(recon["status"] == "satisfied" and geom_ok and within and not mt["missed"] and not mt["spurious"] and unplaced_ok)
    else:
        out["pass"] = bool(recon["status"] == "satisfied" and geom_ok)
    return out

