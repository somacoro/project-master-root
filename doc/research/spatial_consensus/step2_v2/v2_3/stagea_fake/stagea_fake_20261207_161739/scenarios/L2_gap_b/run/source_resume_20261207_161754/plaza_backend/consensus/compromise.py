"""共有案（妥協案）の生成（compromise-v1）。観測の再構成器 spatial/reconstruct.py とは別の処理。

再構成器は「1枚の図の関係をすべて満たす配置」を探し、重ならない精密区間を conflict として返す（観測の矛盾検出、保持）。
ここでは複数人の希望が両立しなくても物理的に有効な案を返し、各人の希望からのずれを記録する。区別するもの:
  物理的に配置できるか（敷地・重なり。既存 scene.normalize_scene / geometry.validate_scene で最終判定）
  各人の希望からどれだけ外れるか（per_person の未充足と、はみ出し量）
  本人がその案を受容したか（session.py の反応。ここでは扱わない）

目的関数（すべての項と重みを params に記録）:
  d_i  = 希望 i の構成要素ごとの平均[ 量ごとの平均 (はみ出し / 尺度)^2 ]   尺度 NORM: 0.5 m・15°・0.25（システム側の正規化）
  D_p  = Σ_g min_{スロットの対応} Σ_{i∈g} ω_i d_i  /  Σ_i ω_i          （人物 p の希望の重み付き平均）
         ω_i: 本人が述べた重要度の写像（high 2・normal 1・low 0.5）、述べていなければ unknown → 1.0（システムの既定）。
  F    = mean_p D_p + smoothmax_p D_p                                      （平均と最大の和。人数で割るので人物の重みは等しい）
  T    = W_op Σ_t d_t                         （今回の操作目標＝相対訂正。希望の平均には入れない。下の注を参照）
  H    = W_hard Σ_p Σ_l min_{対応} d_l        （本人が明示した不可条件。満たせなければ案を出さず「未合意・条件の確認」）
  A    = W_acc  Σ_p Σ_a min_{対応} d_a        （本人が明示した許容条件。希望帯とは別の項）
  G    = 敷地外・重なり（回転矩形の SAT 侵入深さ）の二乗罰則（再構成器と同じ形）
  M    = λ_pos Σ_j |p_j - p_j^base|^2 + λ_yaw Σ_j (Δyaw_j / 90°)^2  （移動ペナルティ。基準＝直前の共有案。初回は無し）
  最小化: F + T + H + A + G + M を、基準配置＋乱数の多初期値から数値勾配の Adam で（再構成器と同じ数値解法）。
操作目標の扱い（compromise-v1 の開発中に変更、dev_changes.md）: 当初は ω_op=2 で本人の希望の平均に入れたが、
  平均に項目を足すと本人の D が薄まり、平均＋最大の均衡で他者の同程度の不満と打ち消し合って、訂正の方向へ動かなかった
  （s2_partial の開発実行で露店が逆に 3.75→3.91 m）。今回の明示的な指示として、物理・不可条件を守る範囲で次の案に反映し、
  その結果の他者の不満は表に示して他者の反応に委ねる（交互の調整）。希望の平均には入れない。
集計の注意: 人物ごとに希望の重み付き平均を取るため、関係や冗長な希望を多く述べた人ほど有利になることはない。
  群関係（例: 3台の整列）を内部で量に分けても希望は1件として数える。逆に、重要な希望1つと些細な希望多数を述べると
  前者が薄まるので、重要度の発言はそのまま ω に反映する（この集計が最適な合意方式とは主張しない）。
"""
import copy
import hashlib
import json
import math

import numpy as np

from ..spatial import geom
from ..spatial.reconstruct import _penetration, _rect_axes, geometry_violations
from . import GEN_VERSION
from .prefs import item_slots
from .relations2 import NORM, component_cost, slot_options

PARAMS = {
    "starts": 32, "iters": 500, "lr_pos": 0.08, "lr_yaw": 4.0, "lr_final_frac": 0.03, "seed": 0,
    "fd_eps_pos": 1e-3, "fd_eps_yaw": 0.03,
    "importance_weight": {"high": 2.0, "normal": 1.0, "low": 0.5, "unknown": 1.0},
    "op_target_weight": 50.0,
    "aggregation": {"mean_weight": 1.0, "max_weight": 1.0, "softmax_tau": 0.05},
    "hard_weight": 200.0, "accept_weight": 5.0,
    "geom_scale_m": 0.02, "clearance_m": 0.01,
    "move": {"lambda_pos_per_m2": 0.02, "lambda_yaw_per_90deg2": 0.02, "reference": "previous proposal (none in round 1)"},
    "sat_tol": {"m": 1e-3, "deg": 0.05, "frac": 1e-3},
    "solve_margin": {"m": 0.05, "deg": 1.0, "frac": 0.02,
                     "note": "bands are shrunk by this margin only while solving (penalty methods stop slightly outside a band edge); "
                             "satisfaction is always judged on the original bands"},
    "slot_option_cap": 720,
    "unconstrained_objects": "kept at the base layout (initial layout in round 1)",
}
REASONS = {
    "aggregation": "Bakker et al. 2022 (NeurIPS) select among candidates by a welfare function of per-person predicted agreement "
                   "(utilitarian..Rawlsian); they report no reliable difference between welfare functions. Here: mean + smooth max "
                   "of per-person dissatisfaction so that one person is not sacrificed entirely; not claimed optimal.",
    "per_person_mean": "each person's dissatisfaction is a weighted mean over their own wishes, so stating more or redundant relations "
                       "does not increase that person's influence",
    "importance_unknown": "unknown importance uses a system default weight 1.0 recorded here; it is not written into the person's record",
    "move": "squared L2 from the previous proposal, small weight: tie-breaking toward small changes between rounds so that "
            "people can see what changed; separate from fit to ideals; not applied in round 1",
    "hard": "explicit 'never' statements are constraints; if they cannot be met together, no proposal is issued and the "
            "conflicting conditions are returned for confirmation",
    "norm": "NORM (0.5 m, 15 deg, 0.25) only puts metres and degrees on one scale; it is not anyone's tolerance",
    "op_target": "a relative correction is the person's explicit instruction for the next proposal: a separate strong term "
                 "(not averaged into the person's wishes, which would dilute it), applied within physical and hard-limit constraints; "
                 "others' resulting dissatisfaction is shown so that they can respond in the next round",
}


def shrink_band(band, margin):
    b = dict(band)
    m = margin[band["unit"]]
    if band.get("period"):
        b["halfwidth"] = max(band["halfwidth"] - m, 0.0)
        return b
    lo, hi = band.get("lo"), band.get("hi")
    if lo is not None and hi is not None and hi - lo < 2 * m:
        mid = (lo + hi) / 2
        b["lo"], b["hi"] = mid, mid
        return b
    if lo is not None:
        b["lo"] = lo + m
    if hi is not None:
        b["hi"] = hi - m
    return b


def _solve_components(comps, margin):
    return [{"rel": c["rel"], "bands": {q: shrink_band(b, margin) for q, b in c["bands"].items()}} for c in comps]


def params_hash(p):
    return hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()[:12]


# ------------------------------------------------------------------ 問題の組み立て
def _groups(items):
    """スロットを共有する項目をまとめる（共有しなければ単独）。"""
    parent = list(range(len(items)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    owner_of = {}
    for i, it in enumerate(items):
        for s in it["slots"]:
            if s in owner_of:
                parent[find(i)] = find(owner_of[s])
            else:
                owner_of[s] = i
    out = {}
    for i in range(len(items)):
        out.setdefault(find(i), []).append(i)
    return list(out.values())


class Problem:
    def __init__(self, scene, view, base_layout, params, with_soft=True, with_accept=True, with_move=True):
        self.scene, self.p = scene, params
        self.base = {o["id"]: o for o in base_layout}
        self.persons = sorted({w["owner"] for w in view["wishes"]} | {t["owner"] for t in view["op_targets"]}
                              | {h["owner"] for h in view["hard_limits"]} | {a["owner"] for a in view["accept_conds"]})
        iw = params["importance_weight"]
        self.items = {"soft": {}, "hard": {}, "accept": {}, "op": {}}
        for w in (view["wishes"] if with_soft else []):
            lvl = view["importance"].get(w["wish_id"], "unknown")
            self.items["soft"].setdefault(w["owner"], []).append(
                {"id": w["wish_id"], "kind": "wish", "weight": iw[lvl], "importance": lvl, "components": w["components"],
                 "slots": item_slots(w["components"])})
        self.items["op"] = {}
        for t in (view["op_targets"] if with_soft else []):
            self.items["op"].setdefault(t["owner"], []).append(
                {"id": t["target_id"], "kind": "op_target", "weight": 1.0, "components": t["components"],
                 "slots": item_slots(t["components"])})
        for h in view["hard_limits"]:
            self.items["hard"].setdefault(h["owner"], []).append(
                {"id": h["limit_id"], "kind": "hard", "weight": 1.0, "components": h["components"], "slots": item_slots(h["components"])})
        for a in (view["accept_conds"] if with_accept else []):
            self.items["accept"].setdefault(a["owner"], []).append(
                {"id": a["cond_id"], "kind": "accept", "weight": 1.0, "components": a["components"], "slots": item_slots(a["components"])})
        # 変数: 参照される可動物体（スロットの型に属する物体はすべて）
        ref_obj, ref_types = set(), set()
        for cat in self.items.values():
            for its in cat.values():
                for it in its:
                    ref_types.update(it["slots"].values())
                    for c in it["components"]:
                        from .relations2 import ref_ids
                        ref_obj.update(i for i in ref_ids(c["rel"]) if i in scene.movables)
        for t in ref_types:
            ref_obj.update(scene.groups.get(t, []))
        self.var_ids = sorted(ref_obj)
        self.fixed_ids = sorted(i for i in scene.movables if i not in ref_obj)
        self.groups = {}
        for cat, per in self.items.items():
            for person, its in per.items():
                for g in _groups(its):
                    slots = {}
                    for i in g:
                        slots.update(its[i]["slots"])
                    opts = slot_options(slots, scene.groups, cap=params["slot_option_cap"])
                    if not opts:
                        raise ValueError(f"{person}: more slots than objects of that type in {[its[i]['id'] for i in g]}")
                    self.groups.setdefault(cat, {}).setdefault(person, []).append({"items": [its[i] for i in g], "options": opts})
        for cat in self.items.values():
            for its in cat.values():
                for it in its:
                    it["solve_components"] = _solve_components(it["components"], params["solve_margin"])
        self.with_move = with_move
        self.W = scene.spec["plaza"]["width_m"]
        self.H = scene.spec["plaza"]["depth_m"]

    def half(self, t):
        d = self.scene.dims(t)
        return d["x"] / 2.0, d["z"] / 2.0

    def lookup(self, X):
        P = {i: {"x": a["x"], "z": a["z"], "yaw": a["yaw"]} for i, a in self.scene.anchors.items()}
        for i in self.fixed_ids:
            o = self.base[i]
            P[i] = {"x": o["x"], "z": o["z"], "yaw": o["yaw_deg"]}
        for j, i in enumerate(self.var_ids):
            P[i] = {"x": X[:, j, 0], "z": X[:, j, 1], "yaw": X[:, j, 2]}
        return P

    def _group_cost(self, grp, P, weighted=True):
        best = None
        for opt in grp["options"]:
            Q = dict(P)
            for s, sid in opt.items():
                Q[s] = P[sid]
            c = 0.0
            for it in grp["items"]:
                ci = sum(component_cost(comp, Q)[0] for comp in it["solve_components"]) / len(it["solve_components"])
                c = c + (it["weight"] if weighted else 1.0) * ci
            best = c if best is None else np.minimum(best, c)
        return best

    def person_D(self, P):
        D = {}
        for person, grps in self.groups.get("soft", {}).items():
            wsum = sum(it["weight"] for g in grps for it in g["items"])
            D[person] = sum(self._group_cost(g, P) for g in grps) / wsum
        return D

    def soft_term(self, P):
        D = self.person_D(P)
        if not D:
            return 0.0, D
        ag = self.p["aggregation"]
        vals = list(D.values())
        mean = sum(vals) / len(vals)
        tau = ag["softmax_tau"]
        m = vals[0]
        for v in vals[1:]:
            m = np.maximum(m, v)
        lse = m + tau * np.log(sum(np.exp((v - m) / tau) for v in vals))
        return ag["mean_weight"] * mean + ag["max_weight"] * lse, D

    def cat_term(self, P, cat):
        out = 0.0
        for person, grps in self.groups.get(cat, {}).items():
            for g in grps:
                out = out + self._group_cost(g, P, weighted=False)
        return out

    def geom_loss(self, X):
        L = np.zeros(X.shape[0])
        sc, cl = self.p["geom_scale_m"], self.p["clearance_m"]
        types = self.scene.movables
        for j, i in enumerate(self.var_ids):
            hx, hz = self.half(types[i])
            x, z, y = X[:, j, 0], X[:, j, 1], X[:, j, 2]
            u, v = _rect_axes(y)
            for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                cx = x + sx * hx * u[0] + sz * hz * v[0]
                cz = z + sx * hx * u[1] + sz * hz * v[1]
                ex = np.maximum(-cx, 0) + np.maximum(cx - self.W, 0) + np.maximum(-cz, 0) + np.maximum(cz - self.H, 0)
                L = L + (ex / sc) ** 2
        statics = [(a["x"], a["z"], a["yaw"], self.half(a["type"])) for a in self.scene.anchors.values()] + \
                  [(self.base[i]["x"], self.base[i]["z"], self.base[i]["yaw_deg"], self.half(types[i])) for i in self.fixed_ids]
        for j, i in enumerate(self.var_ids):
            hj = self.half(types[i])
            for k in range(j + 1, len(self.var_ids)):
                pen = _penetration(X[:, j, 0], X[:, j, 1], X[:, j, 2], hj, X[:, k, 0], X[:, k, 1], X[:, k, 2], self.half(types[self.var_ids[k]]))
                L = L + (np.maximum(pen + cl, 0) / sc) ** 2
            for (sx, sz, sy, hs) in statics:
                pen = _penetration(X[:, j, 0], X[:, j, 1], X[:, j, 2], hj, sx, sz, sy, hs)
                L = L + (np.maximum(pen + cl, 0) / sc) ** 2
        return L

    def move_term(self, X):
        if not self.with_move:
            return np.zeros(X.shape[0])
        mv = self.p["move"]
        L = np.zeros(X.shape[0])
        for j, i in enumerate(self.var_ids):
            b = self.base[i]
            L = L + mv["lambda_pos_per_m2"] * ((X[:, j, 0] - b["x"]) ** 2 + (X[:, j, 1] - b["z"]) ** 2)
            L = L + mv["lambda_yaw_per_90deg2"] * (geom.wrap180(X[:, j, 2] - b["yaw_deg"]) / 90.0) ** 2
        return L

    def loss_terms(self, X):
        P = self.lookup(X)
        F, _ = self.soft_term(P)
        Tt = self.p["op_target_weight"] * self.cat_term(P, "op")
        Hh = self.p["hard_weight"] * self.cat_term(P, "hard")
        A = self.p["accept_weight"] * self.cat_term(P, "accept")
        G = self.geom_loss(X)
        M = self.move_term(X)
        z = np.zeros(X.shape[0])
        return {"F": z + F, "T": z + Tt, "H": z + Hh, "A": z + A, "G": G, "M": M}

    def loss(self, X):
        t = self.loss_terms(X)
        return t["F"] + t["T"] + t["H"] + t["A"] + t["G"] + t["M"]


def _fd_grad(prob, X, eps):
    B, n, _ = X.shape
    V = n * 3
    Xp = np.repeat(X[:, None], 2 * V, axis=1)
    for k in range(V):
        j, c = divmod(k, 3)
        Xp[:, 2 * k, j, c] += eps[c]
        Xp[:, 2 * k + 1, j, c] -= eps[c]
    Lp = prob.loss(Xp.reshape(B * 2 * V, n, 3)).reshape(B, V, 2)
    g = (Lp[:, :, 0] - Lp[:, :, 1]) / (2 * np.tile(eps, n)[None, :])
    return g.reshape(B, n, 3)


def _solve(prob, p):
    n = len(prob.var_ids)
    rng = np.random.default_rng(p["seed"])
    B = p["starts"]
    X = np.zeros((B, n, 3))
    X[:, :, 0] = rng.uniform(1.0, prob.W - 1.0, (B, n))
    X[:, :, 1] = rng.uniform(1.0, prob.H - 1.0, (B, n))
    X[:, :, 2] = rng.uniform(0.0, 360.0, (B, n))
    for j, i in enumerate(prob.var_ids):        # 初期値 0 = 基準配置
        b = prob.base[i]
        X[0, j] = (b["x"], b["z"], b["yaw_deg"])
    eps = np.array([p["fd_eps_pos"], p["fd_eps_pos"], p["fd_eps_yaw"]])
    lr0 = np.array([p["lr_pos"], p["lr_pos"], p["lr_yaw"]])
    m = np.zeros_like(X)
    v = np.zeros_like(X)
    T = p["iters"]
    for t in range(1, T + 1):
        g = _fd_grad(prob, X, eps)
        m = 0.9 * m + 0.1 * g
        v = 0.999 * v + 0.001 * g * g
        mh, vh = m / (1 - 0.9 ** t), v / (1 - 0.999 ** t)
        frac = p["lr_final_frac"] + (1 - p["lr_final_frac"]) * 0.5 * (1 + math.cos(math.pi * t / T))
        X = X - (lr0 * frac) * mh / (np.sqrt(vh) + 1e-12)
        X[:, :, 2] %= 360.0
    return X


# ------------------------------------------------------------------ 評価（生成と同じ定義）
def layout_from_row(prob, row):
    out = []
    for i in sorted(prob.scene.movables):
        if i in prob.var_ids:
            j = prob.var_ids.index(i)
            out.append({"id": i, "type": prob.scene.movables[i], "x": round(float(row[j, 0]), 4), "z": round(float(row[j, 1]), 4),
                        "yaw_deg": round(float(row[j, 2]) % 360.0, 3)})
        else:
            b = prob.base[i]
            out.append({"id": i, "type": b["type"], "x": b["x"], "z": b["z"], "yaw_deg": b["yaw_deg"]})
    return out


def item_status(it, P, opt, sat_tol):
    Q = dict(P)
    for s, sid in opt.items():
        Q[s] = P[sid]
    comps, ok = [], True
    for comp in it["components"]:
        _, ex = component_cost(comp, Q)
        qs = {}
        for qn, (val, e) in ex.items():
            unit = comp["bands"][qn]["unit"]
            within = float(e) <= sat_tol[unit]
            ok = ok and within
            qs[qn] = {"value": round(float(val), 4), "excess": round(float(e), 4), "unit": unit, "band": comp["bands"][qn]}
        comps.append(qs)
    return ok, comps


def evaluate_items(scene, items_by_person, layout, sat_tol, cap=720):
    """人物ごとに、各項目の充足とスロットの対応（不満最小の単射）を求める。"""
    P = scene.layout_lookup(layout)
    out = {}
    for person, its in items_by_person.items():
        rows = []
        for g in _groups(its):
            slots = {}
            for i in g:
                slots.update(its[i]["slots"])
            opts = slot_options(slots, scene.groups, cap=cap)
            best = None
            for opt in opts:
                Q = dict(P)
                for s, sid in opt.items():
                    Q[s] = P[sid]
                c = 0.0
                for i in g:
                    c += its[i]["weight"] * sum(component_cost(comp, Q)[0] for comp in its[i]["components"]) / len(its[i]["components"])
                if best is None or c < best[0] - 1e-12:
                    best = (c, opt)
            for i in g:
                ok, comps = item_status(its[i], P, best[1], sat_tol)
                rows.append({"id": its[i]["id"], "kind": its[i]["kind"], "satisfied": ok, "components": comps,
                             "binding": {s: best[1][s] for s in its[i]["slots"]}, "weight": its[i]["weight"]})
        out[person] = rows
    return out


def _person_table(prob, layout, p):
    soft = evaluate_items(prob.scene, prob.items["soft"], layout, p["sat_tol"], p["slot_option_cap"])
    opt = evaluate_items(prob.scene, prob.items["op"], layout, p["sat_tol"], p["slot_option_cap"])
    hard = evaluate_items(prob.scene, prob.items["hard"], layout, p["sat_tol"], p["slot_option_cap"])
    acc = evaluate_items(prob.scene, prob.items["accept"], layout, p["sat_tol"], p["slot_option_cap"])
    X = np.array([[[o["x"], o["z"], o["yaw_deg"]] for o in layout if o["id"] in prob.var_ids]]) if prob.var_ids else None
    D = prob.person_D(prob.lookup(X)) if X is not None else {}
    tab = {}
    for person in sorted(set(soft) | set(hard) | set(acc) | set(opt) | set(prob.persons)):
        s = soft.get(person, [])
        wishes = [r for r in s if r["kind"] == "wish"]
        ops = opt.get(person, [])
        tab[person] = {"dissatisfaction_D": None if person not in D else round(float(np.asarray(D[person]).ravel()[0]), 6),
                       "wishes_satisfied": sum(r["satisfied"] for r in wishes), "wishes_active": len(wishes),
                       "unmet_wishes": [r for r in wishes if not r["satisfied"]],
                       "met_wishes": [r["id"] for r in wishes if r["satisfied"]],
                       "op_targets": ops, "hard_limits": hard.get(person, []), "accept_conds": acc.get(person, []),
                       "bindings": {k: v for r in s for k, v in r["binding"].items()}}
    return tab


def generate(scene, store, base_layout, proposal_id, round_no, based_on=None, params=None, fail_inject=None):
    """戻り値: 共有案（proposal）。物理的に配置できない・不可条件が両立しない場合は status で返す（例外にしない）。"""
    if fail_inject:
        raise RuntimeError(f"injected technical failure: {fail_inject}")
    p = copy.deepcopy(PARAMS)
    p.update(params or {})
    view = store.active()
    with_move = based_on is not None
    prob = Problem(scene, view, base_layout, p, with_move=with_move)
    rec = {"proposal_id": proposal_id, "round": round_no, "based_on": based_on, "gen_version": GEN_VERSION,
           "params": p, "params_hash": params_hash(p), "reasons": REASONS, "versions": store.versions(),
           "op_targets_used": sorted(t["target_id"] for t in view["op_targets"]),
           "variables": prob.var_ids, "fixed": prob.fixed_ids, "move_reference": based_on}
    if not prob.var_ids:
        rec.update(status="proposed", layout=copy.deepcopy(base_layout), note="no wishes reference movable objects; base layout kept",
                   per_person=_person_table(prob, base_layout, p), solver=None)
        return rec
    X = _solve(prob, p)
    terms = prob.loss_terms(X)
    total = terms["F"] + terms["T"] + terms["H"] + terms["A"] + terms["G"] + terms["M"]
    Dall = prob.person_D(prob.lookup(X))
    cands = []
    for b in range(X.shape[0]):
        layout = layout_from_row(prob, X[b])
        objs = [dict(o, role="movable") for o in layout] + \
               [{"id": i, "type": a["type"], "x": a["x"], "z": a["z"], "yaw_deg": a["yaw"], "role": "anchor"} for i, a in scene.anchors.items()]
        gv = geometry_violations(objs, scene.spec)
        hard = evaluate_items(scene, prob.items["hard"], layout, p["sat_tol"], p["slot_option_cap"])
        nh = sum(1 for rows in hard.values() for r in rows if not r["satisfied"])
        Dmax = max([float(np.broadcast_to(np.asarray(v), (X.shape[0],))[b]) for v in Dall.values()], default=0.0)
        cands.append({"b": b, "geom": len(gv), "hard": nh, "total": round(float(total[b]), 6), "Dmax": round(Dmax, 6),
                      "layout": layout, "gv": gv})
    cands.sort(key=lambda c: (c["geom"], c["hard"], c["total"], c["Dmax"], c["b"]))
    best = cands[0]
    rec["solver"] = {"starts": p["starts"], "iters": p["iters"], "best_start": best["b"],
                     "n_geometry_ok": sum(1 for c in cands if c["geom"] == 0),
                     "n_geometry_and_hard_ok": sum(1 for c in cands if c["geom"] == 0 and c["hard"] == 0),
                     "terms": {k: round(float(v[best["b"]]), 6) for k, v in terms.items()},
                     "tie_rule": "sort by (geometry violations, hard-limit violations, total objective rounded 1e-6, max D, start index)"}
    if best["geom"] > 0 or best["hard"] > 0:
        # 不可条件だけ（＋物理）で満たせるかを確かめ、両立しないなら案を出さない
        p2 = dict(p, seed=p["seed"] + 1)
        prob_h = Problem(scene, view, base_layout, p2, with_soft=False, with_accept=False, with_move=False)
        diag = {"hard_only_feasible": None}
        if prob_h.var_ids:
            Xh = _solve(prob_h, p2)
            ok_any = False
            worst = None
            for b in range(Xh.shape[0]):
                lay = layout_from_row(prob_h, Xh[b])
                objs = [dict(o, role="movable") for o in lay] + \
                       [{"id": i, "type": a["type"], "x": a["x"], "z": a["z"], "yaw_deg": a["yaw"], "role": "anchor"} for i, a in scene.anchors.items()]
                gv = geometry_violations(objs, scene.spec)
                hard = evaluate_items(scene, prob_h.items["hard"], lay, p["sat_tol"], p["slot_option_cap"])
                viol = [(person, r) for person, rows in hard.items() for r in rows if not r["satisfied"]]
                if not gv and not viol:
                    ok_any = True
                    break
                if worst is None or len(viol) + len(gv) < worst[0]:
                    worst = (len(viol) + len(gv), viol, gv)
            diag["hard_only_feasible"] = ok_any
            if not ok_any:
                diag["violated_in_best_hard_only_layout"] = [{"owner": person, "limit_id": r["id"], "components": r["components"]}
                                                             for person, r in worst[1]]
                diag["geometry_in_best_hard_only_layout"] = worst[2]
        rec["hard_limit_check"] = diag
        if diag["hard_only_feasible"] is False:
            owners = sorted({v["owner"] for v in diag["violated_in_best_hard_only_layout"]} |
                            {h["owner"] for h in view["hard_limits"]})
            rec.update(status="no_agreement", reason="hard_limits_incompatible", layout=None,
                       ask={"to": owners, "what": "the stated 'never' conditions cannot all be met together (with the plaza and "
                                                  "overlap constraints); please confirm or change them"},
                       per_person=None)
            return rec
        rec.update(status="no_feasible_layout" if best["geom"] > 0 else "hard_limit_not_met_by_solver",
                   reason="solver did not find a layout meeting physical constraints / hard limits although the hard-only check "
                          "did not prove incompatibility", layout=best["layout"], per_person=_person_table(prob, best["layout"], p),
                   geometry_violations=best["gv"])
        return rec
    layout = best["layout"]
    rec["status"] = "proposed"
    rec["layout"] = layout
    rec["geometry_violations"] = []
    rec["per_person"] = _person_table(prob, layout, p)
    bl = {o["id"]: o for o in base_layout}
    rec["moved_from_base"] = {o["id"]: {"dist_m": round(math.hypot(o["x"] - bl[o["id"]]["x"], o["z"] - bl[o["id"]]["z"]), 3),
                                        "dyaw_deg": round(abs(float(geom.wrap180(o["yaw_deg"] - bl[o["id"]]["yaw_deg"]))), 2)}
                              for o in layout}
    return rec
