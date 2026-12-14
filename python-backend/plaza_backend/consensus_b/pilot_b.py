"""教授相談用の RG 予備対話の開発版（rg-pilot-dev-v0、v2.6-dev、2026-12-08）。開発専用・段階Bへの採否は未決。

段階Aの凍結版（consensus_pub、設計 v3）と v2.5 までの開発版は変更しない。ここに置くのは次の6つ。

1. 生成器の局所修正（GEN_PILOT_VERSION）: 配置品質の無料点検（v2_6/quality）で特定した2つの原因への最小の修正。重み・帯・初期値は変えない。
   (a) 初案に移動の項が無い（凍結版は based_on が無い初案で with_move=False）。目的関数が同点の多数の候補から、乱数の初期値の番号が
       最小のものが選ばれ、希望の無い物体の位置・向きまで任意に変わっていた。→ 初案も、既存の移動の項（同じ重み）を公開初期配置に
       対して掛ける（再提案の基準は従来どおり直前の有効案）。
   (b) 探索だけ帯を内側へ 0.05 m 狭めるため、初期配置で元の帯の端（閉区間）を満たしていた物体も 0.05 m 動いた。→ 選んだ案の各物体を、
       基準配置（初案は公開初期配置、再提案は直前の有効案）へ戻しても、幾何違反が増えず、全員の公開記録（希望・不可条件・許容条件・
       今回の操作目標）のどれも元の帯で充足を失わず、はみ出しも増えないなら戻す（物体 ID の順。位置と向き→向きだけ→位置だけ）。
       全部は戻せない物体は、基準配置へ向けて戻せるところまで戻す（同じ判定に加え、探索用に狭めた帯でのはみ出しも増やさない＝
       帯の端ちょうどまでは寄せない。二分探索）。戻しの判定は丸めない値で、E と同じく はみ出し≤1e-9 を充足とする。
   (c) (a) の副作用への歯止め: 移動の項は、元の帯で記録を満たすことと引き換えにしてはならない（凍結版の理由欄でも移動の項は
       「小さな変更への同点の扱い」）。同じ入力で移動の項なしの探索（凍結版と同じ）も行い、移動の項ありの最良案が、移動の項なしの
       最良案で満たされる公開記録のどれかを満たさないときは、移動の項なしの最良案を採る（その後に (b) で戻す）。無料の予行の s1 P001 で、
       (a) だけではベンチ3と広場中心の距離が 4.0047 m（帯の上限 4.0 m）になったのが理由（v2_6/quality/move_guard_reason.json）。
   私的な理想・許容条件はこの判定に使わない（公開由来の記録だけ）。
2. 終了規則（TERM_VERSION）: 各ラウンドを閉じた時点で、本人全員が同じ最新の有効案を公開の明示反応（反応欄）で受容していれば終了。
   I だけが推定した受容・旧案への受容・受容後の変更要求・無回答は数えない。判定は公開イベントだけから stageb_rules.termination_check で行い、
   旧方式（consensus-session-v2.3: I の解釈した反応も数える）の終了値は別列（old_rule）に残す。
3. 本人役 P の私的根拠（IDEAL_VIEW_VERSION）: 理想図（真上の画像）から抽出した配置・関係の本文。理想図の物体は画像内の座標順の
   仮番号（i1, i2, …）にし、公開のベンチID（bench#k）と区別する。向きは observed／axis_only（前後不明）／unknown を区別し、
   未検出を北 0° として渡さない。向きが観測できない物体を含む向きの関係は載せない。
4. 私的許容条件（COND_VERSION）: 1つの構造化した記述から、P に示す文と E の採点成分を作る（人物・版・対象・閾値・単位・不等号を共有）。
   「どれか1台」（any_of）は E では該当する全物体の最小のはみ出しで採点する。対話の間は版を変えない。
5. E の採点（評価側だけ）: 私的条件（元の幾何・提示案）と、理想との差（edits_b.score_vs_ideal、位置 m と向き deg を別に）。
6. プロンプトの開発版: P は凍結版 P_PERSONA_V1 から、I は v2.4 の開発版（prompts_i）から、決まった箇所だけを置き換えて作る。
"""
import copy
import json
import math
import re

import numpy as np

from ..consensus import compromise as V1
from ..consensus.relations2 import excess as band_excess
from ..consensus.relations2 import measure
from ..consensus_pub import prompts as PR_A
from ..consensus_pub.generator_pub import _objs, geometry_violations, precheck, scene_from_public
from ..consensus_pub.roles import NumericGenerator, check_role_input
from ..consensus_pub.session_pub import PublicSession
from ..spatial import geom
from . import prompts_i as PI
from . import stageb_rules as SB
from .edits_b import score_vs_ideal

PILOT_VERSION = "rg-pilot-dev-v0"
GEN_PILOT_VERSION = "compromise-v2.1+pilot-moveref-guard-snapback-dev-v1"
TERM_VERSION = "pilot-termination-explicit-v0"
IDEAL_VIEW_VERSION = "p-ideal-text-from-image-dev-v1"
COND_VERSION = "private-cond-spec-dev-v0"
P_PROMPT_DEV_VERSION = "llm-role-prompts-p-dev-v2.6a"
I_PROMPT_DEV26_VERSION = "llm-role-prompts-i-dev-v2.6a"
YAW_REL_TYPES = ("orientation", "faces", "facing_pair", "same_orientation", "direction_local")


# ====================================================================== 1. 生成器の局所修正
def _items_on_solve_bands(items):
    out = {}
    for person, its in items.items():
        out[person] = [dict(it, components=it.get("solve_components") or V1._solve_components(it["components"], {"m": 0.05, "deg": 1.0, "frac": 0.02}))
                       for it in its]
    return out


EXACT_TOL = 1e-9  # 戻しの判定は丸めない値で行い、E（閉区間・1e-9）と同じ基準で充足を数える


def _eval_items_exact(scene, items_by_person, layout, cap=720):
    """compromise.evaluate_items と同じ対応付け（スロットは不満最小の単射）で、はみ出しを丸めずに返す。"""
    P = scene.layout_lookup(layout)
    out = {}
    for person, its in items_by_person.items():
        rows = []
        for g in V1._groups(its):
            slots = {}
            for i in g:
                slots.update(its[i]["slots"])
            best = None
            for opt in V1.slot_options(slots, scene.groups, cap=cap):
                Q = dict(P)
                for sl, sid in opt.items():
                    Q[sl] = P[sid]
                c = 0.0
                for i in g:
                    c += its[i]["weight"] * sum(V1.component_cost(comp, Q)[0] for comp in its[i]["components"]) / len(its[i]["components"])
                if best is None or c < best[0] - 1e-12:
                    best = (c, opt)
            Q = dict(P)
            for sl, sid in best[1].items():
                Q[sl] = P[sid]
            for i in g:
                ex, un = [], []
                for comp in its[i]["components"]:
                    _, e = V1.component_cost(comp, Q)
                    for qn, (_val, eq) in e.items():
                        ex.append(float(eq))
                        un.append(comp["bands"][qn]["unit"])
                rows.append((its[i]["id"], ex, un))
        out[person] = rows
    return out


def _items_on_solve_bands(items, margin):
    return {person: [dict(it, components=it.get("solve_components") or V1._solve_components(it["components"], margin)) for it in its]
            for person, its in items.items()}


def _layout_eval(scene, prob, layout, p, solve_bands=False):
    """公開由来の全記録（soft・op・hard・accept）を元の帯（solve_bands=True なら探索用に狭めた帯）で、丸めない値で評価する。
    戻り値: (幾何違反の数, {(区分, 記録ID): (充足＝はみ出し≤1e-9, [はみ出し], [単位])})。"""
    gv = geometry_violations(_objs(layout, scene), scene.spec)
    rows = {}
    for cat in ("soft", "op", "hard", "accept"):
        items = _items_on_solve_bands(prob.items[cat], p["solve_margin"]) if solve_bands else prob.items[cat]
        for person, rs in _eval_items_exact(scene, items, layout, p["slot_option_cap"]).items():
            for rid, ex, un in rs:
                rows[(cat, rid)] = (all(e <= EXACT_TOL for e in ex), ex, un)
    return len(gv), rows


def _no_worse(new, old, sat_tol=None):
    """幾何違反が増えない・充足を失わない・はみ出しが増えない（丸めない値、許容 1e-9）。sat_tol は互換のため受けるが使わない。"""
    if new[0] > old[0]:
        return False
    for k, (s_old, ex_old, units) in old[1].items():
        s_new, ex_new, _ = new[1][k]
        if s_old and not s_new:
            return False
        for a, b, u in zip(ex_new, ex_old, units):
            if a > b + EXACT_TOL:
                return False
    return True


def snap_back(prob, scene, layout, base_layout, p):
    """選んだ案の各物体を基準配置へ戻せるか（公開記録の充足・はみ出し・幾何が悪化しないか）を物体 ID の順に試す。"""
    base = {o["id"]: o for o in base_layout}
    cur = copy.deepcopy(layout)
    cur_eval = _layout_eval(scene, prob, cur, p)
    log = []
    for oid in sorted(prob.var_ids):
        o = next(x for x in cur if x["id"] == oid)
        b = base[oid]
        same_pos = abs(o["x"] - b["x"]) < 1e-9 and abs(o["z"] - b["z"]) < 1e-9
        same_yaw = abs(float(geom.wrap180(o["yaw_deg"] - b["yaw_deg"]))) < 1e-9
        if same_pos and same_yaw:
            log.append({"object": oid, "restored": "already_at_base"})
            continue
        done = None
        for mode in ("position_and_yaw", "yaw_only", "position_only"):
            if (mode == "yaw_only" and same_yaw) or (mode == "position_only" and same_pos):
                continue
            cand = copy.deepcopy(cur)
            c = next(x for x in cand if x["id"] == oid)
            if mode in ("position_and_yaw", "position_only"):
                c["x"], c["z"] = b["x"], b["z"]
            if mode in ("position_and_yaw", "yaw_only"):
                c["yaw_deg"] = b["yaw_deg"]
            ce = _layout_eval(scene, prob, cand, p)
            if ce[0] == 0 and _no_worse(ce, cur_eval, p["sat_tol"]):
                done = {"object": oid, "restored": mode, "from": {k: o[k] for k in ("x", "z", "yaw_deg")},
                        "to": {k: c[k] for k in ("x", "z", "yaw_deg")}}
                cur, cur_eval = cand, ce
                break
        log.append(done or {"object": oid, "restored": None, "note": "restoring would lose satisfaction or increase an excess/geometry"})
    # 部分的な戻し: 全部は戻せなかった物体を、基準配置へ向けて戻せるところまで戻す（位置と向き→向きだけ→位置だけ。二分探索）。
    # 判定: 幾何違反なし・元の帯での充足を失わない・元の帯のはみ出しを増やさない・探索用に狭めた帯でのはみ出しも増やさない
    # （帯の端ちょうどまでは寄せず、探索と同じ余裕を残す）。値は丸めない。
    for oid in sorted(prob.var_ids):
        if any(x.get("object") == oid and x.get("restored") in ("position_and_yaw", "already_at_base") for x in log):
            continue
        for mode in ("position_and_yaw", "yaw_only", "position_only"):
            o = next(x for x in cur if x["id"] == oid)
            b = base[oid]
            dyaw = float(geom.wrap180(b["yaw_deg"] - o["yaw_deg"]))
            dx, dz = b["x"] - o["x"], b["z"] - o["z"]
            if (mode != "position_only" and abs(dyaw) < 1e-9 and mode == "yaw_only") or (mode == "position_only" and math.hypot(dx, dz) < 1e-9):
                continue
            if mode == "position_and_yaw" and (abs(dyaw) < 1e-9 or math.hypot(dx, dz) < 1e-9):
                continue
            ev0 = _layout_eval(scene, prob, cur, p)
            ev0s = _layout_eval(scene, prob, cur, p, solve_bands=True)

            def at(t):
                cand = copy.deepcopy(cur)
                c = next(x for x in cand if x["id"] == oid)
                if mode in ("position_and_yaw", "position_only"):
                    c["x"], c["z"] = round(o["x"] + t * dx, 4), round(o["z"] + t * dz, 4)
                if mode in ("position_and_yaw", "yaw_only"):
                    c["yaw_deg"] = round((o["yaw_deg"] + t * dyaw) % 360.0, 3)
                return cand

            def ok(cand):
                ce = _layout_eval(scene, prob, cand, p)
                if ce[0] != 0 or not _no_worse(ce, ev0):
                    return False
                return _no_worse(_layout_eval(scene, prob, cand, p, solve_bands=True), ev0s)
            lo, hi = 0.0, 1.0
            for _ in range(24):
                mid = 0.5 * (lo + hi)
                if ok(at(mid)):
                    lo = mid
                else:
                    hi = mid
            if lo > 1e-3 and ok(at(lo)):
                new = at(lo)
                c = next(x for x in new if x["id"] == oid)
                log.append({"object": oid, "restored": f"partial_{mode}", "t": round(lo, 4), "from": {k: o[k] for k in ("x", "z", "yaw_deg")},
                            "to": {k: c[k] for k in ("x", "z", "yaw_deg")}})
                cur = new
    return cur, log


def moved(layout, ref_layout):
    ref = {o["id"]: o for o in ref_layout or []}
    out = {}
    for o in layout or []:
        r = ref.get(o["id"])
        if r is None:
            out[o["id"]] = None
            continue
        out[o["id"]] = {"dist_m": round(math.hypot(o["x"] - r["x"], o["z"] - r["z"]), 3),
                        "dyaw_deg": round(abs(float(geom.wrap180(o["yaw_deg"] - r["yaw_deg"]))), 2)}
    return out


def _candidates(prob, scene, X, p):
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
    return cands, terms


def _satisfied_set(scene, prob, layout, p):
    return {k for k, (ok, _, _) in _layout_eval(scene, prob, layout, p)[1].items() if ok}


def numeric_generate_pilot(g_input, move_ref_initial=True, snapback=True, guard=True):
    """generator_pub.numeric_generate と同じ探索・同じ重み。違いは (a) 初案の移動の項の基準（公開初期配置）、(c) 移動の項が記録の充足を
    損なわない歯止め、(b) 戻しの後処理だけ。"""
    p = copy.deepcopy(V1.PARAMS)
    p.update(g_input.get("params") or {})
    scene = scene_from_public(g_input["scene_public"])
    view = g_input["state_view"]
    base_layout = g_input["base_layout"]
    based_on = g_input.get("based_on")
    with_move = True if move_ref_initial else based_on is not None
    rec = {"gen_version": GEN_PILOT_VERSION, "objective": "compromise-v1 (F+T+H+A+G+M)", "params": p, "params_hash": V1.params_hash(p),
           "reasons": V1.REASONS, "move_reference": based_on or ("initial_layout" if with_move else None),
           "pilot_fix": {"move_ref_initial": move_ref_initial, "snapback": snapback, "with_move": with_move, "move_guard": guard}}
    pre = precheck(scene, view)
    if pre is not None:
        rec.update(status=pre["status"], layout=None, search_state={"searched": False, "precheck": pre})
        if pre.get("ask"):
            rec["ask"] = pre["ask"]
        return rec
    prob = V1.Problem(scene, view, base_layout, p, with_move=with_move)
    rec.update(variables=prob.var_ids, fixed=prob.fixed_ids)
    if not prob.var_ids:
        rec.update(status="proposed", layout=copy.deepcopy(base_layout), search_state={"searched": False, "note": "no movable referenced"},
                   per_person=V1._person_table(prob, base_layout, p), moved_from_base=moved(base_layout, base_layout))
        return rec
    X = V1._solve(prob, p)
    cands, terms = _candidates(prob, scene, X, p)
    best = cands[0]
    guard_log = None
    if guard and with_move:
        prob0 = V1.Problem(scene, view, base_layout, p, with_move=False)
        cands0, terms0 = _candidates(prob0, scene, V1._solve(prob0, p), p)
        best0 = cands0[0]
        ok_m = best["geom"] == 0 and best["hard"] == 0
        ok_0 = best0["geom"] == 0 and best0["hard"] == 0
        lost = []
        if ok_m and ok_0:
            sat0 = _satisfied_set(scene, prob, best0["layout"], p)
            satm = _satisfied_set(scene, prob, best["layout"], p)
            lost = sorted(f"{c}:{i}" for c, i in sat0 - satm)
        use0 = (ok_0 and not ok_m) or bool(lost)
        guard_log = {"rule": "move term may not cost a public record that the no-move search satisfies (original bands, sat_tol)",
                     "with_move_best_start": best["b"], "no_move_best_start": best0["b"], "with_move_ok": ok_m, "no_move_ok": ok_0,
                     "records_lost_by_move_term": lost, "chosen": "no_move_best" if use0 else "with_move_best",
                     "with_move_best_layout": best["layout"]}
        if use0:
            best, cands, terms, prob = best0, cands0, terms0, prob0
    ss = {"searched": True, "starts": p["starts"], "iters": p["iters"], "seed": p["seed"], "best_start": best["b"],
          "n_geometry_ok": sum(1 for c in cands if c["geom"] == 0),
          "n_geometry_and_hard_ok": sum(1 for c in cands if c["geom"] == 0 and c["hard"] == 0),
          "terms": {k: round(float(v[best["b"]]), 6) for k, v in terms.items()},
          "tie_rule": "sort by (geometry violations, hard-limit violations, total objective rounded 1e-6, max D, start index)",
          "n_candidates": len(cands),
          "n_tied_at_best_total": sum(1 for c in cands if c["geom"] == best["geom"] and c["hard"] == best["hard"] and c["total"] == best["total"]),
          "move_guard": guard_log}
    if best["geom"] > 0 or best["hard"] > 0:
        rec.update(status="search_not_found", layout=None, search_state=dict(
            ss, best_candidate={"layout": best["layout"], "geometry_violations": best["gv"], "hard_violations": best["hard"]},
            note="numerical multi-start search did not find a layout meeting geometry and hard limits; this is not a proof that none exists"),
            ask={"to": sorted({h["owner"] for h in view["hard_limits"]}) or list(g_input["scene_public"]["persons"]),
                 "what": "条件を満たす案を探索で見つけられませんでした（不能とは限りません）。条件の確認か変更をお願いします。"})
        return rec
    layout = best["layout"]
    if snapback:
        layout, log = snap_back(prob, scene, layout, base_layout, p)
        ss["snapback"] = log
    rec.update(status="proposed", layout=layout, search_state=ss, per_person=V1._person_table(prob, layout, p),
               moved_from_base=moved(layout, base_layout), selected_before_snapback=best["layout"] if snapback else None)
    return rec


class PilotNumericGenerator(NumericGenerator):
    name = "numeric_compromise_pilot"
    version = GEN_PILOT_VERSION

    def __init__(self, params=None, move_ref_initial=True, snapback=True):
        super().__init__(params)
        self.move_ref_initial, self.snapback = move_ref_initial, snapback

    def generate(self, g_input):
        check_role_input("G", g_input)
        return numeric_generate_pilot(g_input, self.move_ref_initial, self.snapback)


def solve_with_pinned(g_input, pinned, move_ref_initial=True, params=None):
    """点検用: pinned の物体を基準配置の位置・向きに固定し、残りを同じ探索で解く（公開由来の記録だけ）。戻り値: (配置|None, 候補の要約)。"""
    p = copy.deepcopy(V1.PARAMS)
    p.update(params or g_input.get("params") or {})
    scene = scene_from_public(g_input["scene_public"])
    based_on = g_input.get("based_on")
    with_move = True if move_ref_initial else based_on is not None
    prob = V1.Problem(scene, g_input["state_view"], g_input["base_layout"], p, with_move=with_move)
    prob.var_ids = [i for i in prob.var_ids if i not in pinned]
    prob.fixed_ids = sorted(set(prob.fixed_ids) | set(pinned))
    if not prob.var_ids:
        lay = copy.deepcopy(g_input["base_layout"])
        return lay, {"note": "all referenced objects pinned"}
    X = V1._solve(prob, p)
    terms = prob.loss_terms(X)
    total = terms["F"] + terms["T"] + terms["H"] + terms["A"] + terms["G"] + terms["M"]
    best = None
    for b in range(X.shape[0]):
        lay = V1.layout_from_row(prob, X[b])
        gv = len(geometry_violations(_objs(lay, scene), scene.spec))
        hard = V1.evaluate_items(scene, prob.items["hard"], lay, p["sat_tol"], p["slot_option_cap"])
        nh = sum(1 for rows in hard.values() for r in rows if not r["satisfied"])
        key = (gv, nh, round(float(total[b]), 6), b)
        if best is None or key < best[0]:
            best = (key, lay)
    return best[1], {"geometry_violations": best[0][0], "hard_violations": best[0][1], "total": best[0][2], "start": best[0][3]}


def public_record_table(g_input, layout, params=None):
    """公開由来の記録を元の帯で評価した表（点検用）。私的情報は使わない。"""
    p = copy.deepcopy(V1.PARAMS)
    p.update(params or g_input.get("params") or {})
    scene = scene_from_public(g_input["scene_public"])
    prob = V1.Problem(scene, g_input["state_view"], g_input["base_layout"], p, with_move=False)
    gv = geometry_violations(_objs(layout, scene), scene.spec)
    out = {"geometry_violations": len(gv), "items": []}
    for cat in ("soft", "op", "hard", "accept"):
        for person, rs in V1.evaluate_items(scene, prob.items[cat], layout, p["sat_tol"], p["slot_option_cap"]).items():
            for r in rs:
                out["items"].append({"category": cat, "owner": person, "id": r["id"], "satisfied": bool(r["satisfied"]),
                                     "values": [{q: {"value": v["value"], "excess": v["excess"], "unit": v["unit"],
                                                     "band": v["band"], "solve_band": V1.shrink_band(v["band"], p["solve_margin"])}
                                                 for q, v in comp.items()} for comp in r["components"]],
                                     "binding": r["binding"]})
    return out


# ====================================================================== 2. 終了規則（公開イベントだけ）
def public_events(events, proposals):
    """支援側の保存イベントから、終了判定に使う公開イベント列を作る（公開されたものだけ。I の解釈・私的情報は含めない）。"""
    props = {p["proposal_id"]: p for p in proposals}
    out = []
    for e in events:
        if not e.get("published"):
            continue
        ev = e.get("event") or {}
        k = ev.get("kind")
        if k == "propose":
            pid = next((r.get("proposal_id") for r in e.get("results", []) if r.get("proposal_id")), None)
            pr = props.get(pid) or {}
            out.append({"kind": "propose", "event_id": ev.get("event_id"), "proposal_id": pid,
                        "has_layout": bool(pr.get("layout")) and pr.get("status") == "proposed"})
        elif k == "utterance":
            out.append({"kind": "utterance", "event_id": ev.get("event_id"), "speaker": ev.get("speaker"),
                        "reaction_choice": ev.get("reaction_choice"), "reaction_to": ev.get("reaction_to")})
        elif k == "close_round":
            out.append({"kind": "close_round", "event_id": ev.get("event_id")})
    return out


def termination_from_snapshot(snap):
    """保存記録からの終了判定（集計用。実行時と同じ関数）。"""
    return SB.termination_check(public_events(snap["events"], snap["proposals"]), list(snap["persons"]))


class PilotSession(PublicSession):
    """終了だけを予備用の規則に替えたセッション。状態・解釈・生成・公開履歴は PublicSession と同じ。"""

    def _close_round(self):
        res = super()._close_round()
        if res.get("status") == "rejected":
            return res
        old = {"rule": "consensus-session-v2.3 (latest reaction per person from explicit choice or I interpretation)",
               "session_status": self.status, "end": copy.deepcopy(self.end)}
        self.status, self.end = "open", None
        tc = SB.termination_check(public_events(self.events, self.proposals), self.persons)
        cur = tc["rounds"][-1] if tc["rounds"] else None
        pid = self.current["proposal_id"]
        agreed = bool(cur and cur["agreed"] and cur["latest_proposal_id"] == pid)
        self.rounds[-1]["old_rule"] = old
        self.rounds[-1]["pilot_rule"] = {"rule": TERM_VERSION, "agreed": agreed, "latest_proposal_id": cur and cur["latest_proposal_id"],
                                         "latest_valid": cur and cur["latest_valid"], "per_person": cur and cur["per_person"]}
        if agreed:
            self._finish("agreed", {"proposal_id": pid, "rule": TERM_VERSION})
        elif self.round_no >= self.max_rounds:
            self._finish("round_limit", {"proposal_id": pid, "last_proposal_status": self.current.get("status"), "rule": TERM_VERSION})
        return dict(res, session_status=self.status, pilot_agreed=agreed, old_rule_status=old["session_status"],
                    old_rule_end=(old["end"] or {}).get("end_status"))


# ====================================================================== 3. P の私的根拠（理想図から抽出した本文）
def _compact_quantities(r):
    return {k: {"value": round(float(v["value"]), 2), "label": (v.get("coarse") or {}).get("label")} for k, v in r["quantities"].items()}


def _ref_ids(item):
    out = []
    for k in ("subject", "reference"):
        if item.get(k) is not None:
            out.append(item[k])
    for k in ("members", "ends"):
        if isinstance(item.get(k), list):
            out += item[k]
    return out


def ideal_view_from_obs(obs, relations):
    """抽出（extract.extract の出力）と関係（relations.build_relations の出力）から、P に渡す理想の本文を作る。
    仮番号: 可動物を (x, z) の座標順（抽出器の番号付けと同じ規則）に並べて i1, i2, …。公開のベンチ ID は含めない。"""
    movs = [d for d in obs["objects"] if d["role"] == "movable"]
    movs = sorted(movs, key=lambda d: (round(d["metric"]["x"], 1), round(d["metric"]["z"], 1)))
    tmap = {d["obs_id"]: f"i{k}" for k, d in enumerate(movs, 1)}
    objs, ori_status = [], {}
    for d in movs:
        m = d["metric"]
        if m.get("yaw_deg") is not None:
            ori = {"status": "observed", "yaw_deg": round(float(m["yaw_deg"]) % 360.0, 1)}
        elif m.get("yaw_axis_deg") is not None:
            a = round(float(m["yaw_axis_deg"]) % 180.0, 1)
            ori = {"status": "axis_only", "candidates_deg": [a, round((a + 180.0) % 360.0, 1)]}
        else:
            ori = {"status": "unknown"}
        ori_status[tmap[d["obs_id"]]] = ori["status"]
        objs.append({"tmp_id": tmap[d["obs_id"]], "type": d["type"], "x": round(float(m["x"]), 2), "z": round(float(m["z"]), 2),
                     "orientation": ori})
    rels, omitted = [], []
    for r in relations["relations"]:
        item = {"type": r["type"], "subject": r.get("subject"), "quantities": _compact_quantities(r)}
        for k in ("reference", "members", "ends"):
            if r.get(k) is not None:
                v = r[k]
                item[k] = v.get("id") if isinstance(v, dict) else [x.get("id") if isinstance(x, dict) else x for x in v]
        if isinstance(item.get("subject"), dict):
            item["subject"] = item["subject"].get("id")

        def tm(x):
            return tmap.get(x, x) if isinstance(x, str) else x
        for k in ("subject", "reference"):
            if k in item and item[k] is not None:
                item[k] = tm(item[k])
        for k in ("members", "ends"):
            if isinstance(item.get(k), list):
                item[k] = [tm(x) for x in item[k]]
        involved = [x for x in _ref_ids(item) if isinstance(x, str) and x in ori_status]
        if r["type"] in YAW_REL_TYPES and any(ori_status[x] != "observed" for x in involved):
            omitted.append({"type": r["type"], "objects": involved, "why": "orientation not observed for an involved object"})
            continue
        rels.append(item)
    view = {"numbering": "tmp_id は理想図の画像内の座標順（x の小さい順、同じなら z の小さい順）の仮番号。公開のベンチID（bench#k）とは無関係",
            "objects": objs, "relations": rels, "omitted_orientation_relations": len(omitted)}
    return view, {"tmp_map": tmap, "omitted": omitted, "orientation_status": ori_status}


def ideal_view_problems(view):
    """仮番号と公開 ID の混同・向きの扱いの検査（無送信の確認で使う）。"""
    probs = []
    txt = json.dumps(view, ensure_ascii=False)
    if re.search(r"bench#\d", txt) or re.search(r"ベンチ\d", txt):
        probs.append("public bench id appears in the ideal view")
    for o in view["objects"]:
        st = o["orientation"]["status"]
        if st != "observed" and "yaw_deg" in o["orientation"]:
            probs.append(f"{o['tmp_id']}: yaw_deg given although orientation is {st}")
        if st == "observed" and "yaw_deg" not in o["orientation"]:
            probs.append(f"{o['tmp_id']}: observed without yaw_deg")
    ids = {o["tmp_id"] for o in view["objects"]}
    for r in view["relations"]:
        for x in _ref_ids(r):
            if isinstance(x, str) and not (x in ids or re.fullmatch(r"T\d", x) or x == "plaza_center"):
                probs.append(f"relation refers to an unknown id {x}")
    return probs


# ====================================================================== 4. 私的許容条件（P の文と E の採点を1つの記述から）
NAME = {"T1": "木1", "T2": "木2", "plaza_center": "広場の中心（x=10, z=5）"}
OP_JA = {"<=": "以下", ">=": "以上"}


def _obj_name(ref):
    if ref.get("kind") == "any_of":
        return f"どれか1台の{ {'bench': 'ベンチ'}[ref['type']] }"
    i = ref["id"]
    if i.startswith("bench#"):
        return "ベンチ" + i.split("#")[1]
    return NAME.get(i, i)


def cond_text(c):
    """1つの条件の文（P に示す）。閾値・単位・不等号・端を含むことを必ず書く。"""
    q = c["quantity"]
    if c["rel"]["type"] == "distance":
        a, b = _obj_name(c["rel"]["subject"]), _obj_name(c["rel"]["reference"])
        return f"{a}の中心と{b}の中心の距離が {c['threshold']:.1f} m {OP_JA[c['op']]}（{c['threshold']:.1f} m ちょうどを含む）"
    if c["rel"]["type"] == "orientation" and q == "yaw_deg":
        a = _obj_name(c["rel"]["subject"])
        return (f"{a}の向きが {c['center']:.0f}°（北=0°・時計回り）から左右 {c['halfwidth']:.0f}° 以内"
                f"（{c['halfwidth']:.0f}° ちょうどを含む）")
    if c["rel"]["type"] == "aligned":
        names = "・".join(_obj_name(m) for m in c["rel"]["members"])
        axis = {"line_z": "南北位置（z）", "line_x": "東西位置（x）"}[c["rel"]["axis"]]
        return f"{names}の中心の{axis}の、平均からの最大のずれが {c['threshold']:.1f} m {OP_JA[c['op']]}（{c['threshold']:.1f} m ちょうどを含む）"
    raise ValueError(c)


def conditions_desc(conds):
    lines = [f"({k}) {cond_text(c)}" for k, c in enumerate(conds, 1)]
    return "次の条件をすべて満たす案でなければ受け入れない: " + " ".join(lines)


def cond_band(c):
    u = c["unit"]
    if c["quantity"] == "yaw_deg":
        return {"center": c["center"], "halfwidth": c["halfwidth"], "period": 360.0, "unit": u}
    return {"lo": c["threshold"] if c["op"] == ">=" else None, "hi": c["threshold"] if c["op"] == "<=" else None, "unit": u}


def _positions(layout, anchors, points=()):
    P = {a["id"]: {"x": a["x"], "z": a["z"], "yaw": a.get("yaw_deg") or 0.0} for a in anchors}
    for pt in points:
        P[pt["id"]] = {"x": pt["x"], "z": pt["z"], "yaw": 0.0}
    for o in layout or []:
        P[o["id"]] = {"x": o["x"], "z": o["z"], "yaw": o["yaw_deg"]}
    return P


def _ref_for_measure(ref):
    return {"kind": "object", "id": ref["id"]} if ref.get("kind") in ("object", "point") else ref


def e_condition(c, layout, anchors, points=()):
    """E: 1つの条件を案の元の座標で採点。any_of は該当型の全物体のうち、はみ出しが最小のもの（どれか1台で満たせばよい）。"""
    P = _positions(layout, anchors, points)
    band = cond_band(c)
    rel = copy.deepcopy(c["rel"])
    for k in ("reference",):
        if k in rel:
            rel[k] = _ref_for_measure(rel[k])
    if "members" in rel:
        rel["members"] = [_ref_for_measure(m) for m in rel["members"]]
    subj = rel.get("subject")
    cands = [subj["id"]] if subj and subj.get("kind") != "any_of" else [o["id"] for o in layout or [] if o["type"] == subj["type"]] if subj else [None]
    best = None
    for cid in cands:
        r2 = dict(rel, subject={"kind": "object", "id": cid}) if cid else rel
        m = measure(r2, P)
        val = float(m[c["quantity"]])
        ex = float(band_excess(m[c["quantity"]], band))
        if best is None or ex < best["excess"] - 1e-12:
            best = {"value": round(val, 4), "excess": round(ex, 6), "binding": cid}
    return dict(best, cond_id=c["cond_id"], satisfied=best["excess"] <= 1e-9)


def e_conditions(conds, layout, anchors, points=()):
    if layout is None:
        return {"verdict": "no_layout", "rows": []}
    rows = [e_condition(c, layout, anchors, points) for c in conds]
    return {"verdict": "satisfied" if all(r["satisfied"] for r in rows) else "violated", "rows": rows}


_NUM = r"([0-9]+(?:\.[0-9]+)?)"


def parse_cond_line(line):
    """P に示した文の1行を、生成コードとは別の規則で読み戻す（対応の確認用）。"""
    m = re.search(r"(ベンチ\d|どれか1台のベンチ)の中心と(木\d|広場の中心（x=10, z=5）)の中心の距離が " + _NUM + r" m (以下|以上)（" + _NUM + r" m ちょうどを含む）", line)
    if m:
        return {"kind": "distance", "subject": m.group(1), "reference": m.group(2), "threshold": float(m.group(3)), "unit": "m",
                "op": {"以下": "<=", "以上": ">="}[m.group(4)], "closed": float(m.group(5)) == float(m.group(3))}
    m = re.search(r"(ベンチ\d)の向きが " + _NUM + r"°（北=0°・時計回り）から左右 " + _NUM + r"° 以内（" + _NUM + r"° ちょうどを含む）", line)
    if m:
        return {"kind": "orientation", "subject": m.group(1), "center": float(m.group(2)), "halfwidth": float(m.group(3)), "unit": "deg",
                "op": "within", "closed": float(m.group(4)) == float(m.group(3))}
    m = re.search(r"((?:ベンチ\d・)+ベンチ\d)の中心の(南北位置（z）|東西位置（x）)の、平均からの最大のずれが " + _NUM + r" m (以下|以上)", line)
    if m:
        return {"kind": "aligned", "members": m.group(1).split("・"), "axis": {"南北位置（z）": "line_z", "東西位置（x）": "line_x"}[m.group(2)],
                "threshold": float(m.group(3)), "unit": "m", "op": {"以下": "<=", "以上": ">="}[m.group(4)]}
    return None


def alignment_check(person, version, conds, desc):
    """P の文（desc）と E の条件（conds）が人物・版・対象・閾値・単位・不等号で対応するか。"""
    lines = re.split(r"\(\d+\) ", desc)[1:]
    rows = []
    for k, c in enumerate(conds):
        got = parse_cond_line(lines[k]) if k < len(lines) else None
        exp = {"kind": c["rel"]["type"], "unit": c["unit"]}
        if c["rel"]["type"] == "distance":
            exp.update(subject=_obj_name(c["rel"]["subject"]), reference=_obj_name(c["rel"]["reference"]), threshold=c["threshold"], op=c["op"],
                       closed=True)
        elif c["rel"]["type"] == "orientation":
            exp.update(subject=_obj_name(c["rel"]["subject"]), center=c["center"], halfwidth=c["halfwidth"], op="within", closed=True)
        else:
            exp.update(members=[_obj_name(m) for m in c["rel"]["members"]], axis=c["rel"]["axis"], threshold=c["threshold"], op=c["op"])
        ok = got is not None and all(got.get(k2) == v for k2, v in exp.items())
        rows.append({"person": person, "condition_version": version, "cond_id": c["cond_id"], "expected": exp, "parsed_from_p_text": got,
                     "match": ok, "person_match": c["person"] == person, "version_match": c["version"] == version})
    return rows


def boundary_layouts(c, layout, anchors, points=()):
    """境界値の確認用: 対象（any_of は1台目）を閾値ちょうど・内側・外側へ動かした配置と、E の期待判定。"""
    out = []
    if c["rel"]["type"] == "distance":
        ref = c["rel"]["reference"]
        P = _positions(layout, anchors, points)
        rx, rz = P[ref["id"]]["x"], P[ref["id"]]["z"]
        subj = c["rel"]["subject"]
        sid = subj["id"] if subj.get("kind") != "any_of" else None
        for delta, exp in ((0.0, True), (-0.01, c["op"] == "<="), (0.01, c["op"] == ">=")):
            lay = copy.deepcopy(layout)
            if sid is None:      # any_of: 全台を外側（遠い／近い側）へ置き、1台だけを境界へ
                far = c["threshold"] + 3.0 if c["op"] == "<=" else max(c["threshold"] - 3.0, 0.0)
                for k, o in enumerate(lay):
                    if o["type"] == subj["type"]:
                        o["x"], o["z"] = rx + far * math.cos(0.7 * k + 0.3), rz + far * math.sin(0.7 * k + 0.3)
                tgt = next(o for o in lay if o["type"] == subj["type"])
            else:
                tgt = next(o for o in lay if o["id"] == sid)
            d = c["threshold"] + delta
            tgt["x"], tgt["z"] = rx + d, rz
            out.append({"delta": delta, "expected_satisfied": exp, "layout": lay})
    elif c["rel"]["type"] == "orientation":
        sid = c["rel"]["subject"]["id"]
        for delta, exp in ((0.0, True), (-0.5, True), (0.5, False)):
            lay = copy.deepcopy(layout)
            tgt = next(o for o in lay if o["id"] == sid)
            tgt["yaw_deg"] = (c["center"] + c["halfwidth"] + delta) % 360.0
            out.append({"delta": delta, "expected_satisfied": exp, "layout": lay})
    elif c["rel"]["type"] == "aligned":
        ids = [m["id"] for m in c["rel"]["members"]]
        k = 1 if c["rel"]["axis"] == "line_z" else 0
        for delta, exp in ((0.0, True), (-0.01, c["op"] == "<="), (0.01, c["op"] == ">=")):
            lay = copy.deepcopy(layout)
            ms = [o for o in lay if o["id"] in ids]
            base = 5.0
            # 平均からの最大のずれ = threshold+delta になるよう、1台を +s、1台を -s、他を 0 に置く（3台以上）
            s = c["threshold"] + delta
            for j, o in enumerate(ms):
                v = base + (s if j == 0 else -s if j == 1 else 0.0)
                if k == 1:
                    o["z"] = v
                else:
                    o["x"] = v
            out.append({"delta": delta, "expected_satisfied": exp, "layout": lay})
    return out


# ====================================================================== 5. E の採点（評価側だけ）
def e_score_proposal(layout, spec, priv, points=()):
    """1人・1案。priv: {"ideal": 元の理想（評価側だけ）, "conds": 構造化した私的条件}。"""
    anchors = spec["fixed_anchors"]
    cond = e_conditions(priv["conds"], layout, anchors, points)
    if layout is None:
        return {"conditions": cond, "ideal_diff": None}
    sv = score_vs_ideal(priv["ideal"], layout, spec)
    return {"conditions": cond, "ideal_diff": {k: sv[k] for k in ("rule", "matched", "shortage", "surplus", "pos_diff_mean_m",
                                                                  "yaw_diff_mean_deg", "evaluated")},
            "ideal_pairs": [{"ideal_id": r.get("truth_id"), "layout_id": r.get("pred_id"),
                             "pos_err_m": r.get("pos_err_m"), "yaw_err_deg": r.get("yaw_err_deg")} for r in sv["pairs"]]}


# ====================================================================== 6. プロンプトの開発版
OLD_P_GROUNDS = ("入力 private はあなただけが知っている情報です。grounds_kind が ideal_json なら ideal_layout（理想の配置）、image_extracted なら "
                 "あなたの理想図から読み取った配置（ideal_layout_from_image）と物体の関係（ideal_relations_from_image）が、あなたの理想の根拠です。"
                 "conditions_desc は、あなたが案を受け入れられる条件です。public は全員が見ている情報（場面・現在の案・これまでの公開の発言）です。\n")
NEW_P_GROUNDS = (
    "入力 private はあなただけが知っている情報です（他の参加者には見えません。あなたにも他の参加者の private は見えません）。\n"
    "- ideal_from_image は、あなたの理想図（広場を真上から見た図）から読み取った配置（objects）と物体の関係（relations）で、あなたの理想の根拠です。"
    "objects の tmp_id（i1, i2, …）は、理想図の中の物体に画像内の座標順（x の小さい順、同じなら z の小さい順）で付けた仮番号です。"
    "広場の共有ID（bench#k＝ベンチk）とは関係がなく、i1 が公開のベンチ1に当たるわけではありません。relations の subject・reference・members も、"
    "同じ仮番号と固定物（T1＝木1、T2＝木2）で書いてあります。\n"
    "- objects の orientation: status=observed なら yaw_deg が理想図で読み取れた向き（北=0°・時計回り。座面の正面が向く方位）。"
    "status=axis_only なら長軸の向きだけが分かり、前後は分かりません（candidates_deg のどちらか）。status=unknown なら向きは読み取れていません。"
    "axis_only・unknown の物体の向きを北（0°）とみなさないでください。\n"
    "- conditions_desc は、あなたが案を受け入れるための条件（私的な許容条件）です。対話の間は変わりません。\n"
    "public は全員が見ている情報（場面・現在の案・これまでの公開の発言）です。公開の配置の物体は共有ID（bench#k＝ベンチk）で示されます。\n")
OLD_P_POLICY = ("受け入れの方針: conditions_desc を満たさない案は受け入れない（accept しない）。満たしている案を受け入れるかはあなたが決めてよく、"
                "さらに希望を伝えてもよい。\n")
NEW_P_POLICY = ("受け入れの方針: conditions_desc を満たすことは、受け入れ（accept）の必要条件です。満たさない案は受け入れないでください。"
                "満たしていても、受け入れる（accept）・保留する（hold）・変更を求める（request_change）は、あなたが判断してください。\n")

OLD_I_CLAR = "- 人物・対象・基準が一つに決まらないときは推測せず、status=clarification とし clarification に短い問いを書く（ops は空）。\n"
NEW_I_CLAR = (OLD_I_CLAR + "- ただし、発言の一部だけが一つに決まらないときは、決まる部分を ops にして status=partial とし、決まらなかった部分を "
              "unsupported に書く（一部が曖昧でも、はっきり述べられた希望を捨てない）。\n")


def _replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f"base prompt changed: expected exactly one occurrence of {old[:40]!r}")
    return text.replace(old, new)


def build_p_prompt_dev():
    return _replace_once(_replace_once(PR_A.P_PERSONA_V1, OLD_P_GROUNDS, NEW_P_GROUNDS), OLD_P_POLICY, NEW_P_POLICY)


def build_i_prompt_dev26():
    return _replace_once(PI.I_INTERPRETER_DEV, OLD_I_CLAR, NEW_I_CLAR)


P_PROMPT_DEV = build_p_prompt_dev()
I_PROMPT_DEV26 = build_i_prompt_dev26()
PROMPT_CHANGES = [
    {"role": "P", "base": "consensus_pub.prompts.P_PERSONA_V1 (stage A frozen)", "kind": "replace", "old": OLD_P_GROUNDS.strip(),
     "new": NEW_P_GROUNDS.strip(), "why": "image-extracted grounds with temporary numbering and orientation status"},
    {"role": "P", "base": "consensus_pub.prompts.P_PERSONA_V1 (stage A frozen)", "kind": "replace", "old": OLD_P_POLICY.strip(),
     "new": NEW_P_POLICY.strip(), "why": "the private condition is a necessary condition; acceptance/hold/change is the role's own judgement"},
    {"role": "I", "base": "consensus_b.prompts_i.I_INTERPRETER_DEV (v2.4a)", "kind": "append_after", "old": OLD_I_CLAR.strip(),
     "new": NEW_I_CLAR.strip(), "why": "stage A d3 RG: A-in-1 and B-in-2 returned clarification with no ops; the clearly stated parts "
                                      "(e.g. all three benches facing north) were not recorded (v2_6/quality)"},
]
