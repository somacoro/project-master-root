"""ステップ1の評価の次版（step1-eval-v2）。旧 spatial/evaluate.py（step1-eval-v1、凍結対象）は変更しない。

変更点は「同種で交換可能な物体の対応」を全順列（match）から割当問題（assign.match_hungarian）へ置き換えることだけ。
費用定義・許容誤差・合否規則・関係の採点は旧版の関数をそのまま呼ぶ（ここで定義を変えない）。
"""
from ..spatial import evaluate as ev1
from ..spatial.relations import evaluate_relations
from . import EVAL2_VERSION
from .assign import match_hungarian

PROTOCOL = dict(ev1.PROTOCOL, eval_version=EVAL2_VERSION,
                matching=dict(ev1.PROTOCOL["matching"],
                              interchangeable="per type, minimum-cost one-to-one assignment solved as a rectangular assignment problem "
                                              "(Hungarian method); same cost as v1: center distance [m] + 0.01 * yaw error [deg]; "
                                              "ties (equal-cost alternatives) are reported as tie_swaps"))


def evaluate_extraction(obs, relset, truth, spec, expected, matcher=match_hungarian):
    pred = [{"id": d["obs_id"], "type": d["type"], "x": d["metric"]["x"], "z": d["metric"]["z"], "yaw_deg": d["metric"]["yaw_deg"],
             "yaw_axis_deg": d["metric"]["yaw_axis_deg"], "flags": d["flags"], "role": d["role"]} for d in obs["objects"]]
    mt = matcher(truth, pred, spec)
    tol = PROTOCOL["tolerances"]["extraction"]
    pos_ok = all(r["pos_err_m"] <= tol["pos_m"] for r in mt["pairs"])
    yaw_rows = [r for r in mt["pairs"] if r["type"] != "tree"]
    yaw_ok = all(r["yaw_err_deg"] is not None and r["yaw_err_deg"] <= tol["yaw_deg"] for r in yaw_rows)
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
    rel_err = ev1.relation_errors(relset, truth, mt["mapping"], spec)
    rel_ok = all(r["status"] in ("within", "not_evaluable") for r in rel_err)
    anchors_ok = all(a["id"] in mt["mapping"].values() for a in spec["fixed_anchors"])
    passed = (not mt["missed"] and not mt["spurious"] and anchors_ok and pos_ok and yaw_ok and front_ok and not other_flags
              and issues_ok and rel_ok)
    return {"eval_version": EVAL2_VERSION, "match": mt, "position_ok": pos_ok, "yaw_ok": yaw_ok, "front_flags_ok": front_ok,
            "unexpected_flags": other_flags, "issues_expected": sorted(exp_issues), "issues_got": sorted(got_issues), "issues_ok": issues_ok,
            "anchors_ok": anchors_ok, "relations_ok": rel_ok,
            "n_relations": len(rel_err), "n_relations_within": sum(1 for r in rel_err if r["status"] == "within"),
            "max_pos_err_m": max([r["pos_err_m"] for r in mt["pairs"]], default=None),
            "max_yaw_err_deg": max([r["yaw_err_deg"] for r in yaw_rows if r["yaw_err_deg"] is not None], default=None),
            "pass": bool(passed)}


def evaluate_reconstruction(recon, relset, truth, spec, expected, level, matcher=match_hungarian):
    if recon["status"] in ("invalid_input", "nothing_to_place"):
        return {"eval_version": EVAL2_VERSION, "status": recon["status"], "pass": False, "note": "not solved"}
    sat = evaluate_relations(relset, recon["objects"] + recon.get("anchors", []), level=level)
    n_sat = sum(1 for e in sat if e["status"] == "satisfied")
    n_eval = sum(1 for e in sat if e["status"] != "not_evaluable")
    truth_mov = [o for o in truth if o.get("role") == "movable"]
    mt = matcher(truth_mov, recon["objects"], spec)
    tol = PROTOCOL["tolerances"]["reconstruction_metric"]
    exp_unplaced = expected.get("inventory_unplaced", {})
    got_unplaced = {u["type"]: u["missing"] for u in recon.get("inventory_unplaced", [])}
    unplaced_ok = got_unplaced == exp_unplaced and not recon.get("unplaced")
    out = {"eval_version": EVAL2_VERSION, "status": recon["status"], "relations_satisfied": n_sat, "relations_evaluable": n_eval,
           "n_geometry_violations": len(recon.get("geometry_violations", [])), "match": mt,
           "max_pos_err_m": max([r["pos_err_m"] for r in mt["pairs"]], default=None),
           "max_yaw_err_deg": max([r["yaw_err_deg"] for r in mt["pairs"] if r["yaw_err_deg"] is not None], default=None),
           "unplaced_ok": unplaced_ok}
    geom_ok = not recon.get("geometry_violations")
    if level == "metric":
        within = all(r["pos_err_m"] <= tol["pos_m"] and (r["yaw_err_deg"] is None or r["yaw_err_deg"] <= tol["yaw_deg"]) for r in mt["pairs"])
        out["pass"] = bool(recon["status"] == "satisfied" and geom_ok and within and not mt["missed"] and not mt["spurious"] and unplaced_ok)
    else:
        out["pass"] = bool(recon["status"] == "satisfied" and geom_ok)
    return out
