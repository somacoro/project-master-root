"""CandidateGenerator + CandidateRanker（05の暫定方針）。

1. 操作ごとに有限候補を生成（テンプレート／リング／格子、seed付き間引き）
2. 幾何制約 → 必須指示の順にfilter（効用で必須条件を犠牲にしない）
3. 残りを U_w(X) - λ·変更コスト で順位付け。同点は変更コスト小 → 生成順
"""
import copy
import hashlib
import json
import math
import random
import time

from .geometry import convex_overlap, validate_scene, world_footprint
from .scene import find_object


# 近づける・離すの量を、説明と同じ距離（種類指定ならいちばん近い物体まで、ID 指定ならその物体まで）で判定する版
# （config planner.amount_version、仕様: doc/research/scope_v4/spec_2026-11-26.md §3）。
# 無い旧設定（v7〜v10）は、操作前にいちばん近かった参照物1つへの距離で判定する従来の規則のまま。
AMOUNT_NEAREST = "nearest_reference_v2"
TYPE_WORDS = {"tree": "木", "bench": "ベンチ", "stall": "露店"}


def ref_key(edit):
    """参照の見分け。ID 指定ならその ID、種類指定なら種類。参照のない操作は None。"""
    r = edit.get("reference") or {}
    return r.get("object_id") or r.get("type_id")


def ref_label(edit):
    """利用者用の（参照の呼び名, 距離の基準の呼び名）。"""
    r = edit["reference"]
    if r.get("object_id"):
        return r["object_id"], r["object_id"]
    w = TYPE_WORDS.get(r["type_id"], r["type_id"])
    return w, "いちばん近い" + w


def ref_distance(scene, tid, edit):
    """対象から参照までの中心距離。ID 指定はその物体、種類指定はその配置でいちばん近い物体（対象自身を除く）。"""
    r = edit["reference"]
    t = find_object(scene, tid)["position_m"]
    ds = [math.hypot(o["position_m"]["x"] - t["x"], o["position_m"]["z"] - t["z"]) for o in scene["objects"]
          if o["object_id"] != tid and (o["object_id"] == r["object_id"] if r.get("object_id") else o["type_id"] == r["type_id"])]
    return min(ds) if ds else None


class PlanError(Exception):
    def __init__(self, code, message, **extra):
        super().__init__(message)
        self.code, self.extra = code, extra


def utility(weights, values):
    return sum(w * (values.get(k) or 0.0) for k, w in weights.items())


def site_diagonal(scene):
    xs = [p[0] for p in scene["boundary"]]
    zs = [p[1] for p in scene["boundary"]]
    return math.hypot(max(xs) - min(xs), max(zs) - min(zs))


class Planner:
    def __init__(self, config, registry):
        self.cfg = config["planner"]
        self.registry = registry

    # ------------------------------------------------------------- generation
    @staticmethod
    def nearest_type_distance(scene, tid, type_id):
        """対象から、参照種類のうち最寄りの物体までの中心距離（対象自身を除く）。"""
        t = find_object(scene, tid)
        ds = [math.hypot(o["position_m"]["x"] - t["position_m"]["x"], o["position_m"]["z"] - t["position_m"]["z"])
              for o in scene["objects"] if o["type_id"] == type_id and o["object_id"] != tid]
        return min(ds) if ds else None

    def _reference_constraint(self, scene, edit, committed):
        """訂正 v2: 確定配置（追加された関係では直前の案も）に対して、述べた向きに最寄り距離が変わること。"""
        hold = edit.get("hold")
        if not hold or committed is None or edit["action"] not in ("approach", "retreat"):
            return None, {}
        tid = edit["resolved_target_ids"][0]
        base = [ref_distance(committed, tid, edit)]
        if edit.get("preview_scene") is not None:
            base.append(ref_distance(edit["preview_scene"], tid, edit))
        eps = self.cfg["hold_eps_m"]
        if edit["action"] == "approach":
            bound = min(base) - eps
            ok = lambda c: ref_distance(c, tid, edit) <= bound + 1e-9
        else:
            bound = max(base) + eps
            ok = lambda c: ref_distance(c, tid, edit) >= bound - 1e-9
        return ok, {"nearest_bound_m": round(bound, 4), "nearest_committed_m": round(base[0], 4), "hold": hold}

    def _positions(self, scene, edit, committed=None):
        """[(label, x, z)] と、指示判定関数を返す。"""
        if len(edit["resolved_target_ids"]) != 1 and edit["action"] != "move_delta":
            raise PlanError("unsupported", "MVPでは近づける・動かすは単一対象のみ対応")
        tid = edit["resolved_target_ids"][0]
        t = find_object(scene, tid)
        x0, z0 = t["position_m"]["x"], t["position_m"]["z"]

        if edit["action"] == "move_delta":
            d = edit["delta_m"]
            return [("delta", x0 + d["x"], z0 + d["z"])], (lambda c: True), {}

        if edit["action"] in ("approach", "retreat") and self.cfg.get("amount_version") == AMOUNT_NEAREST:
            return self._nearest_positions(scene, edit, tid)

        if edit["action"] in ("approach", "retreat"):
            rtype = edit["reference"]["type_id"]
            trees = [o for o in scene["objects"] if o["type_id"] == rtype and o["object_id"] != tid]
            if not trees:
                raise PlanError("reference_not_found",
                                f"近づける先（{rtype}）がシーンにありません（対象自身を除く）")
            ref = min(trees, key=lambda o: (math.hypot(o["position_m"]["x"] - x0, o["position_m"]["z"] - z0), o["object_id"]))
            rx, rz = ref["position_m"]["x"], ref["position_m"]["z"]
            d_old = math.hypot(x0 - rx, z0 - rz)
            amt = edit["amount"]
            d_ref = d_old
            if edit.get("preview_scene") is not None:      # 曖昧な案へ追加された関係: 確定配置と直前の案の両方より
                near = [self.nearest_type_distance(x, tid, rtype) for x in (scene, edit["preview_scene"])]
                d_ref = min(near) if edit["action"] == "approach" else max(near)
            if edit["action"] == "approach":
                d_max = d_ref - amt["min_decrease_m"]
                d_min = max(edit.get("min_center_distance_m", 1.0),
                            d_ref - amt["max_decrease_m"] if amt.get("max_decrease_m") else 0.0)
            else:   # retreat: 中心距離を min_increase〜max_increase 増やす
                d_min = d_ref + amt["min_increase_m"]
                d_max = d_ref + amt["max_increase_m"]
            ring = self.cfg["approach_ring"]
            base_angle = math.atan2(z0 - rz, x0 - rx)   # 角度0 = 現在位置への方向（直線的に近づける案）
            out = []
            r = d_max
            while r >= d_min - 1e-9:
                for k in range(ring["angles"]):
                    a = base_angle + 2 * math.pi * k / ring["angles"]
                    out.append((f"r{r:.2f}_a{k}", rx + r * math.cos(a), rz + r * math.sin(a)))
                r -= ring["radius_step_m"]
            info = {"reference_id": ref["object_id"], "d_old_m": round(d_old, 4),
                    "required_d_range_m": [round(d_min, 4), round(d_max, 4)]}

            def ok(c):
                o = find_object(c, tid)
                d = math.hypot(o["position_m"]["x"] - rx, o["position_m"]["z"] - rz)
                return d_min - 1e-6 <= d <= d_max + 1e-6
            return out, ok, info

        # relocate / clear_center: 格子候補
        g = self.cfg["relocate_grid"]
        xs = [p[0] for p in scene["boundary"]]
        zs = [p[1] for p in scene["boundary"]]
        out = []
        x = min(xs) + g["offset_m"]
        while x <= max(xs) - g["offset_m"] + 1e-9:
            z = min(zs) + g["offset_m"]
            while z <= max(zs) - g["offset_m"] + 1e-9:
                out.append((f"g{x:.1f}_{z:.1f}", x, z))
                z += g["step_m"]
            x += g["step_m"]
        if edit["action"] == "clear_center":
            prm = self.registry.definitions["central_openness"]["parameters"]
            (rx0, rx1), (rz0, rz1) = prm["region_x"], prm["region_z"]
            region = [(rx0, rz0), (rx1, rz0), (rx1, rz1), (rx0, rz1)]

            def ok_clear(c):
                # 達成判定: 対象footprintが中央評価領域と重ならない（接触は可）。移動方向・特徴値では判定しない
                return not convex_overlap(world_footprint(find_object(c, tid)), region)
            if edit.get("clear_min_move_m") is not None:     # 曖昧な案へ追加された「中央を空けて」
                mv = edit["clear_min_move_m"]

                def ok_added(c):
                    o = find_object(c, tid)
                    return ok_clear(c) and math.hypot(o["position_m"]["x"] - x0, o["position_m"]["z"] - z0) >= mv - 1e-9
                return out, ok_added, {"region_x": [rx0, rx1], "region_z": [rz0, rz1], "min_move_m": mv}
            if ok_clear(scene):
                raise PlanError("already_satisfied", f"{tid} は既に中央評価領域の外にあります")
            return out, ok_clear, {"region_x": [rx0, rx1], "region_z": [rz0, rz1]}
        mm = edit["min_move_m"]

        def ok_reloc(c):
            o = find_object(c, tid)
            return math.hypot(o["position_m"]["x"] - x0, o["position_m"]["z"] - z0) >= mm - 1e-9
        return out, ok_reloc, {"min_move_m": mm}

    def _nearest_positions(self, scene, edit, tid):
        """量の判定 v2。距離は ref_distance（説明と同じ値）。距離の変化と移動量は同じ基準配置から測る。

        基準は計画の元の配置（新規の操作は確定配置、量の訂正は直前の案）。任せた案へ初めて述べた関係では、
        確定配置と直前の案のうち、述べた向きに進んでいる方（従来の訂正 v2 の規則）。
        """
        rtype, oid, amt = edit["reference"]["type_id"], edit["reference"].get("object_id"), edit["amount"]
        base, d_old, basis = scene, ref_distance(scene, tid, edit), "preview" if edit.get("cost_basis") == "preview" else "committed"
        if d_old is None:
            raise PlanError("reference_not_found", f"近づける先（{oid or rtype}）がシーンにありません（対象自身を除く）")
        if edit.get("preview_scene") is not None:
            d_pre = ref_distance(edit["preview_scene"], tid, edit)
            if (d_pre < d_old) if edit["action"] == "approach" else (d_pre > d_old):
                base, d_old, basis = edit["preview_scene"], d_pre, "preview"
        t = find_object(base, tid)
        x0, z0 = t["position_m"]["x"], t["position_m"]["z"]
        ref = find_object(base, oid) if oid else \
            min((o for o in base["objects"] if o["type_id"] == rtype and o["object_id"] != tid),
                key=lambda o: (math.hypot(o["position_m"]["x"] - x0, o["position_m"]["z"] - z0), o["object_id"]))
        rx, rz = ref["position_m"]["x"], ref["position_m"]["z"]
        if edit["action"] == "approach":
            d_max = d_old - amt["min_decrease_m"]
            d_min = max(edit.get("min_center_distance_m", 1.0),
                        d_old - amt["max_decrease_m"] if amt.get("max_decrease_m") else 0.0)
        else:
            d_min, d_max = d_old + amt["min_increase_m"], d_old + amt["max_increase_m"]
        ring, disp = self.cfg["approach_ring"], amt.get("max_displacement_m")
        n, step = ring["angles"], ring["radius_step_m"]
        a0 = math.atan2(z0 - rz, x0 - rx)
        out, r = [], d_max
        while r >= d_min - 1e-9:                        # 参照物のまわり（従来と同じ）
            out += [(f"r{r:.2f}_a{k}", rx + r * math.cos(a0 + 2 * math.pi * k / n), rz + r * math.sin(a0 + 2 * math.pi * k / n))
                    for k in range(n)]
            r -= step
        # 基準位置のまわり（角度0 = まっすぐ近づく／離れる向き）。移動量の条件や、別の物体が最寄りになる配置でも候補を調べる
        reach = disp or amt.get("max_increase_m") or max(0.0, d_old - d_min)
        a1 = a0 + math.pi if edit["action"] == "approach" else a0
        r = step
        while r <= reach + 1e-9:
            out += [(f"m{r:.2f}_a{k}", x0 + r * math.cos(a1 + 2 * math.pi * k / n), z0 + r * math.sin(a1 + 2 * math.pi * k / n))
                    for k in range(n)]
            r += step
        info = {"reference_id": ref["object_id"], "reference_rule": "specified_object" if oid else "nearest_of_type",
                "reference_label": ref_label(edit)[1], "d_old_m": round(d_old, 4),
                "required_d_range_m": [round(d_min, 4), round(d_max, 4)], "max_displacement_m": disp,
                "amount_basis": basis, "amount_basis_xz": [round(x0, 4), round(z0, 4)], "amount_version": AMOUNT_NEAREST}

        def ok(c):
            d = ref_distance(c, tid, edit)
            if not d_min - 1e-6 <= d <= d_max + 1e-6:
                return False
            o = find_object(c, tid)
            return not disp or math.hypot(o["position_m"]["x"] - x0, o["position_m"]["z"] - z0) <= disp + 1e-6
        return out, ok, info

    # ---------------------------------------------------------------- generate
    def generate(self, scene, edit, committed=None):
        """共通候補集合を生成する（選択方式に依存しない）。戻り値 (candidates, f_before, stats)。

        各候補に candidate_id（生成順の安定ID）を付け、集合全体に candidate_set_id（内容のハッシュ）を付ける。
        """
        t0 = time.perf_counter()
        positions, instruction_ok, info = self._positions(scene, edit, committed)
        ref_ok, ref_info = self._reference_constraint(scene, edit, committed)
        info = {**info, **ref_info}
        limit = self.cfg["candidate_limit"]
        sampled = False
        pre_geom = pre_instr = 0
        n_generated = len(positions)
        if info.get("amount_version") == AMOUNT_NEAREST:
            # 条件で絞ってから上限へ間引く（先に間引くと、調べた中に満たす位置があるのに「ない」と返すことがある）
            positions, pre_geom, pre_instr, n_generated = self._prefilter(scene, edit, positions, instruction_ok, ref_ok)
        if len(positions) > limit:
            rng = random.Random(self.cfg["seed"])
            keep = sorted(rng.sample(range(len(positions)), limit))
            if 0 not in keep:          # 直線的な最小案は常に残す
                keep = [0] + keep[1:]
            positions = [positions[i] for i in keep]
            sampled = True
        diag = site_diagonal(scene)
        f_before = self.registry.evaluate(scene)
        targets = edit["resolved_target_ids"]
        cands, rejected_geom, rejected_instr = [], 0, 0
        for idx, (label, x, z) in enumerate(positions):
            cand = copy.deepcopy(scene)
            moved = cost_moved = 0.0
            for tid in targets:
                o = find_object(cand, tid)
                if edit["action"] == "move_delta":
                    nx, nz = o["position_m"]["x"] + edit["delta_m"]["x"], o["position_m"]["z"] + edit["delta_m"]["z"]
                else:
                    nx, nz = x, z
                org = find_object(committed, tid) if committed is not None else o     # v2 は確定配置からの移動量
                step = math.hypot(nx - o["position_m"]["x"], nz - o["position_m"]["z"])
                moved += math.hypot(nx - org["position_m"]["x"], nz - org["position_m"]["z"])
                # 量の訂正の変更コストは直前の案から測る（確定配置から測ると「近すぎる」が元の位置まで戻る: 仕様修正 A1）
                cost_moved += step if edit.get("cost_basis") == "preview" else \
                    math.hypot(nx - org["position_m"]["x"], nz - org["position_m"]["z"])
                o["position_m"]["x"], o["position_m"]["z"] = nx, nz
            violations = validate_scene(cand, check_ids=targets)
            if violations:
                rejected_geom += 1
                if len(positions) == 1:
                    raise PlanError("infeasible", "幾何制約違反のため提案できません", violations=violations)
                continue
            if not instruction_ok(cand) or (ref_ok is not None and not ref_ok(cand)):
                rejected_instr += 1
                continue
            feats = self.registry.evaluate(cand)
            if not all(feats["validity_by_id"].values()):
                rejected_geom += 1
                continue
            cands.append({"candidate_index": idx, "label": label, "scene": cand, "features": feats,
                          "change_cost": cost_moved / diag, "moved_m": moved,
                          "instruction_satisfied": True, "geometry_valid": True,
                          "target_positions": {tid: [round(find_object(cand, tid)["position_m"]["x"], 4),
                                                     round(find_object(cand, tid)["position_m"]["z"], 4)]
                                               for tid in targets}})
        for c in cands:
            c["candidate_id"] = f"c{c['candidate_index']:03d}"
        sig = json.dumps([(c["candidate_id"], c["target_positions"]) for c in cands], sort_keys=True)
        set_id = hashlib.sha1((json.dumps(edit.get("relation_id")) + sig).encode("utf-8")).hexdigest()[:12]
        elapsed = (time.perf_counter() - t0) * 1000
        stats = {"generated": n_generated, "sampled_from_more": sampled,
                 "rejected_geometry": rejected_geom + pre_geom, "rejected_instruction": rejected_instr + pre_instr,
                 "feasible": len(cands), "planning_ms": elapsed, "lambda": self.cfg["change_cost_weight"],
                 "seed": self.cfg["seed"], "candidate_set_id": set_id, **info}
        if not cands:
            raise PlanError("infeasible", self._infeasible_message(stats), stats=stats)
        return cands, f_before, stats

    @staticmethod
    def _infeasible_message(stats):
        """条件を緩めずに返す理由（条件名・重み・特徴名を含まない。不可能と証明したとは言わない）。"""
        if stats.get("amount_version") != AMOUNT_NEAREST:
            return "指示と幾何制約を満たす候補がありません"
        lo, hi = stats["required_d_range_m"]
        want = f"{stats['reference_label']}まで {stats['d_old_m']:.1f}m から {lo:.1f}〜{hi:.1f}m へ" if lo <= hi + 1e-9 else \
            f"{stats['reference_label']}まで {stats['d_old_m']:.1f}m から {hi:.1f}m 以下（ただし中心どうし {lo:.1f}m 以上）へ"
        move = f"、動かすのは {stats['max_displacement_m']:.1f}m 以内" if stats.get("max_displacement_m") else ""
        return (f"今回の探索では、条件を満たす案が見つかりませんでした（条件: {want}{move}）。調べた {stats['generated']} か所の内訳: "
                f"敷地の外・ほかの物との重なり {stats['rejected_geometry']}、距離や移動量が合わない {stats['rejected_instruction']}。"
                "条件は変えていません。別の場所を含めて不可能と確かめたわけではありません。")

    @staticmethod
    def _prefilter(scene, edit, positions, instruction_ok, ref_ok):
        """(残す候補位置, 幾何で除外, 指示で除外, 調べた数)。同じ位置は1つにする（先に生成したもの）。"""
        tid = edit["resolved_target_ids"][0]
        keep, seen, geom, instr = [], set(), 0, 0
        for p in positions:
            key = (round(p[1], 4), round(p[2], 4))
            if key in seen:
                continue
            seen.add(key)
            cand = copy.deepcopy(scene)
            o = find_object(cand, tid)
            o["position_m"]["x"], o["position_m"]["z"] = p[1], p[2]
            if validate_scene(cand, check_ids=[tid]):
                geom += 1
            elif not instruction_ok(cand) or (ref_ok is not None and not ref_ok(cand)):
                instr += 1
            else:
                keep.append(p)
        if keep:      # 間引きで必ず残す先頭を、計画の元の配置からの移動が最小の案にする
            t = find_object(scene, tid)["position_m"]
            first = min(range(len(keep)), key=lambda i: (round(math.hypot(keep[i][1] - t["x"], keep[i][2] - t["z"]), 6), i))
            keep.insert(0, keep.pop(first))
        return keep, geom, instr, len(seen)

    def rank(self, cands, weights):
        """U_w − λ·変更コスト で順位付けした新しいリスト（各要素に utility/score を付けた複製）。"""
        lam = self.cfg["change_cost_weight"]
        out = []
        for c in cands:
            u = utility(weights, c["features"]["values_by_id"])
            out.append({**c, "utility": u, "score": u - lam * c["change_cost"]})
        out.sort(key=lambda c: (-round(c["score"], 12), round(c["change_cost"], 12), c["candidate_index"]))
        return out

    def plan(self, scene, edit, weights):
        """後方互換: generate → rank。"""
        cands, f_before, stats = self.generate(scene, edit)
        return self.rank(cands, weights), f_before, stats


def summarize(c):
    return {"label": c["label"], "score": round(c["score"], 6), "utility": round(c["utility"], 6),
            "change_cost": round(c["change_cost"], 6), "moved_m": round(c["moved_m"], 3),
            "features": {k: (round(v, 6) if v is not None else None)
                         for k, v in c["features"]["values_by_id"].items()}}
