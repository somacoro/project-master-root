"""共有案の生成 v2（compromise-v2）。目的関数・解法・重み・評価は compromise-v1（plaza_backend/consensus/compromise.py、変更なし）を再利用し、
入力を「公開由来の G 入力（辞書）」だけにして、結果の状態を次の5つに分ける（IMP-04 の最小修正）。

  proposed                … 幾何違反 0・不可条件の違反 0 の案を探索で見つけた。
  confirmed_contradiction … 不可条件どうしの矛盾を、探索なしに区間だけで確認できた（同じ物体・同じ基準・同じ量の区間が重ならない）。
                            どの条件・持ち主かを返し、案は出さない。
  proven_infeasible       … 公開の場面だけから不能を示せた（スロット数が同種物体の数を超える、敷地内の中心から届かない距離の下限）。
                            ここでの「証明」は、物体の中心が敷地内にあるという幾何モデルの下での単純な上界による。
  search_not_found        … 数値探索（多初期値）で条件を満たす案が見つからなかった。不能の証明ではない。最良の候補は探索状態に
                            診断として残すが、共有案としては出さない。
  geometry_violation      … 生成器の出力（将来の LLM 生成器を含む）が既存の幾何検証に通らなかった（validate_g_output）。案は出さない。
  declined_by_generator   … LLM 生成器が「両立しない」と主張して案を出さなかった（検証されていない主張として区別する）。
技術失敗（例外・故障の注入）は session_pub が technical_failure として記録する。
v1 の hard_limits_incompatible（不可条件だけの再探索で見つからないことを不能とした出力）は使わない。再探索の結果は
search_not_found の診断（hard_only_search_found）として残す。既存の幾何検証（spatial.reconstruct.geometry_violations）は無効化しない。
"""
import copy
import hashlib
import json
import math

import numpy as np

from ..consensus import compromise as V1
from ..consensus.model import SharedScene
from ..spatial import geom
from ..spatial.reconstruct import geometry_violations
from . import GEN_VERSION

STATUSES = ("proposed", "confirmed_contradiction", "proven_infeasible", "search_not_found", "geometry_violation",
            "declined_by_generator")
PRECHECK_TOL = 1e-9


def scene_from_public(scene_public):
    return SharedScene(scene_public["spec"], scene_public["initial_layout"])


def _objs(layout, scene):
    return [dict(o, role="movable") for o in layout] + \
        [{"id": i, "type": a["type"], "x": a["x"], "z": a["z"], "yaw_deg": a["yaw"], "role": "anchor"} for i, a in scene.anchors.items()]


# ------------------------------------------------------------------ 探索なしの確認
def precheck(scene, view):
    """不可条件の区間だけによる矛盾の確認と、公開の場面からの不能の確認。戻り値: None か {status, ...}。"""
    from ..consensus.prefs import item_slots
    # (1) スロット数 > 同種物体の数（人物ごと・項目ごと）
    for cat in ("wishes", "hard_limits", "accept_conds", "op_targets"):
        for rec in view[cat]:
            need = {}
            for s, t in item_slots(rec["components"]).items():
                need[t] = need.get(t, 0) + 1
            for t, n in need.items():
                have = len(scene.groups.get(t, []))
                if n > have:
                    rid = rec.get("wish_id") or rec.get("limit_id") or rec.get("cond_id") or rec.get("target_id")
                    return {"status": "proven_infeasible", "reason": "more_slots_than_objects",
                            "items": [{"id": rid, "owner": rec["owner"], "type": t, "slots": n, "objects": have}]}
    W, H = scene.spec["plaza"]["width_m"], scene.spec["plaza"]["depth_m"]
    corners = [(0.0, 0.0), (W, 0.0), (W, H), (0.0, H)]
    # (2) 敷地内の中心から届かない距離の下限（不可条件）
    groups = {}
    for h in view["hard_limits"]:
        for c in h["components"]:
            rel = c["rel"]
            if rel["type"] != "distance" or rel["subject"].get("kind") != "object":
                continue
            ref = rel["reference"]
            if ref.get("kind") == "object" and ref["id"] in scene.anchors:
                rx, rz = scene.anchors[ref["id"]]["x"], scene.anchors[ref["id"]]["z"]
            elif ref.get("kind") == "point":
                rx, rz = ref["x"], ref["z"]
            else:
                rx = rz = None
            b = c["bands"]["distance_m"]
            if rx is not None and b.get("lo") is not None:
                dmax = max(math.hypot(x - rx, z - rz) for x, z in corners)
                if b["lo"] > dmax + PRECHECK_TOL:
                    return {"status": "proven_infeasible", "reason": "distance_lower_bound_beyond_plaza",
                            "items": [{"id": h["limit_id"], "owner": h["owner"], "lo_m": b["lo"], "max_center_distance_m": round(dmax, 4)}]}
            key = ("distance", rel["subject"]["id"], ref.get("kind"), ref.get("id"))
            groups.setdefault(key, []).append({"id": h["limit_id"], "owner": h["owner"], "lo": b.get("lo"), "hi": b.get("hi")})
    # (3) 同じ物体・同じ基準の距離の不可条件の区間が重ならない
    for key, items in groups.items():
        los = [(it["lo"], it) for it in items if it["lo"] is not None]
        his = [(it["hi"], it) for it in items if it["hi"] is not None]
        if not los or not his:
            continue
        lo, it_lo = max(los, key=lambda x: x[0])
        hi, it_hi = min(his, key=lambda x: x[0])
        if lo > hi + PRECHECK_TOL:
            return {"status": "confirmed_contradiction", "reason": "hard_limit_intervals_disjoint",
                    "relation": {"type": key[0], "subject": key[1], "reference": key[3]},
                    "items": [dict(it_lo, binding="lower bound"), dict(it_hi, binding="upper bound")],
                    "ask": {"to": sorted({it_lo["owner"], it_hi["owner"]}),
                            "what": "これらの『絶対』の条件は同時には満たせません（区間が重なりません）。確認・変更してください。"}}
    return None


# ------------------------------------------------------------------ 出力の検証（どの生成器にも共通）
def validate_g_output(out, g_input, scene):
    """戻り値: (検証後の出力, 問題の list)。proposed の配置は公開 ID と完全一致し、既存の幾何検証に通る必要がある。"""
    probs = []
    if not isinstance(out, dict) or out.get("status") not in STATUSES:
        return {"status": "invalid_output", "layout": None}, ["status"]
    if out["status"] != "proposed":
        return dict(out, layout=None), probs
    lay = out.get("layout")
    want = {o["id"]: o["type"] for o in g_input["scene_public"]["initial_layout"]}
    if not isinstance(lay, list):
        return dict(out, status="invalid_output", layout=None), ["layout_not_list"]
    got = {}
    clean = []
    for o in lay:
        if not isinstance(o, dict) or o.get("id") not in want or o.get("id") in got:
            probs.append(f"bad or duplicate id {o.get('id') if isinstance(o, dict) else o}")
            continue
        try:
            x, z, y = float(o["x"]), float(o["z"]), float(o["yaw_deg"]) % 360.0
        except (KeyError, TypeError, ValueError):
            probs.append(f"non-numeric pose {o.get('id')}")
            continue
        if not all(map(math.isfinite, (x, z, y))):
            probs.append(f"non-finite pose {o.get('id')}")
            continue
        got[o["id"]] = True
        clean.append({"id": o["id"], "type": want[o["id"]], "x": x, "z": z, "yaw_deg": y})
    missing = sorted(set(want) - set(got))
    if missing:
        probs.append(f"missing ids {missing}")
    if probs:
        return dict(out, status="invalid_output", layout=None), probs
    clean.sort(key=lambda o: o["id"])
    gv = geometry_violations(_objs(clean, scene), scene.spec)
    if gv:
        return dict(out, status="geometry_violation", layout=None, geometry_violations=gv,
                    rejected_layout=clean), [f"geometry: {len(gv)}"]
    return dict(out, layout=clean, geometry_violations=[]), probs


# ------------------------------------------------------------------ 数値生成器（compromise-v1 の目的関数）
def numeric_generate(g_input):
    """G 入力（公開由来）だけから共有案を作る。戻り値は validate_g_output の前の出力。"""
    p = copy.deepcopy(V1.PARAMS)
    p.update(g_input.get("params") or {})
    scene = scene_from_public(g_input["scene_public"])
    view = g_input["state_view"]
    base_layout = g_input["base_layout"]
    based_on = g_input.get("based_on")
    rec = {"gen_version": GEN_VERSION, "objective": "compromise-v1 (F+T+H+A+G+M)", "params": p, "params_hash": V1.params_hash(p),
           "reasons": V1.REASONS, "move_reference": based_on}
    pre = precheck(scene, view)
    if pre is not None:
        rec.update(status=pre["status"], layout=None, search_state={"searched": False, "precheck": pre})
        if pre.get("ask"):
            rec["ask"] = pre["ask"]
        return rec
    prob = V1.Problem(scene, view, base_layout, p, with_move=based_on is not None)
    rec.update(variables=prob.var_ids, fixed=prob.fixed_ids)
    if not prob.var_ids:
        rec.update(status="proposed", layout=copy.deepcopy(base_layout), search_state={"searched": False, "note": "no movable referenced"},
                   per_person=V1._person_table(prob, base_layout, p))
        return rec
    X = V1._solve(prob, p)
    terms = prob.loss_terms(X)
    total = terms["F"] + terms["T"] + terms["H"] + terms["A"] + terms["G"] + terms["M"]
    Dall = prob.person_D(prob.lookup(X))
    cands = []
    for b in range(X.shape[0]):
        layout = V1.layout_from_row(prob, X[b])
        gv = geometry_violations(_objs(layout, scene), scene.spec)
        hard = V1.evaluate_items(scene, prob.items["hard"], layout, p["sat_tol"], p["slot_option_cap"])
        nh = sum(1 for rows in hard.values() for r in rows if not r["satisfied"])
        Dmax = max([float(np.broadcast_to(np.asarray(v), (X.shape[0],))[b]) for v in Dall.values()], default=0.0)
        cands.append({"b": b, "geom": len(gv), "hard": nh, "total": round(float(total[b]), 6), "Dmax": round(Dmax, 6),
                      "layout": layout, "gv": gv})
    cands.sort(key=lambda c: (c["geom"], c["hard"], c["total"], c["Dmax"], c["b"]))
    best = cands[0]
    ss = {"searched": True, "starts": p["starts"], "iters": p["iters"], "seed": p["seed"], "best_start": best["b"],
          "n_geometry_ok": sum(1 for c in cands if c["geom"] == 0),
          "n_geometry_and_hard_ok": sum(1 for c in cands if c["geom"] == 0 and c["hard"] == 0),
          "terms": {k: round(float(v[best["b"]]), 6) for k, v in terms.items()},
          "tie_rule": "sort by (geometry violations, hard-limit violations, total objective rounded 1e-6, max D, start index)",
          # v2.1: 内部の探索候補（全初期値の最終配置と評価）の要約ハッシュ。確認 A で基準配置・設定とは別に比較する
          "n_candidates": len(cands),
          "candidates_sha256": hashlib.sha256(json.dumps([[c["b"], c["geom"], c["hard"], c["total"], c["Dmax"], c["layout"]]
                                                          for c in sorted(cands, key=lambda c: c["b"])],
                                                         sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()}
    if best["geom"] > 0 or best["hard"] > 0:
        p2 = dict(p, seed=p["seed"] + 1)
        prob_h = V1.Problem(scene, view, base_layout, p2, with_soft=False, with_accept=False, with_move=False)
        found = None
        if prob_h.var_ids:
            Xh = V1._solve(prob_h, p2)
            found = False
            for b in range(Xh.shape[0]):
                lay = V1.layout_from_row(prob_h, Xh[b])
                gv = geometry_violations(_objs(lay, scene), scene.spec)
                hard = V1.evaluate_items(scene, prob_h.items["hard"], lay, p["sat_tol"], p["slot_option_cap"])
                if not gv and all(r["satisfied"] for rows in hard.values() for r in rows):
                    found = True
                    break
        ss.update(best_candidate={"layout": best["layout"], "geometry_violations": best["gv"], "hard_violations": best["hard"]},
                  hard_only_search_found=found,
                  note="numerical multi-start search did not find a layout meeting geometry and hard limits; this is not a proof "
                       "that none exists (hard_only_search_found is a diagnostic re-search with the soft terms removed)")
        rec.update(status="search_not_found", layout=None, search_state=ss,
                   ask={"to": sorted({h["owner"] for h in view["hard_limits"]}) or list(g_input["scene_public"]["persons"]),
                        "what": "条件を満たす案を探索で見つけられませんでした（不能とは限りません）。条件の確認か変更をお願いします。"})
        return rec
    rec.update(status="proposed", layout=best["layout"], search_state=ss, per_person=V1._person_table(prob, best["layout"], p))
    bl = {o["id"]: o for o in base_layout}
    rec["moved_from_base"] = {o["id"]: {"dist_m": round(math.hypot(o["x"] - bl[o["id"]]["x"], o["z"] - bl[o["id"]]["z"]), 3),
                                        "dyaw_deg": round(abs(float(geom.wrap180(o["yaw_deg"] - bl[o["id"]]["yaw_deg"]))), 2)}
                              for o in best["layout"]}
    return rec


def per_person_table(g_input, layout):
    """公開由来の希望・条件に対する各人の充足表（validate 後の配置で作り直す。生成器が LLM でも同じ定義）。"""
    p = copy.deepcopy(V1.PARAMS)
    p.update(g_input.get("params") or {})
    scene = scene_from_public(g_input["scene_public"])
    prob = V1.Problem(scene, g_input["state_view"], g_input["base_layout"], p, with_move=False)
    return V1._person_table(prob, layout, p)

