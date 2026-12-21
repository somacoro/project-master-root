"""pw-dev-v18（評価側）: 独立評価の未確認部分（依頼【3】）。研究 API を使わない。v14 以前のコード・保存結果は変えない（読むだけ）。

  c1    … V18-3a: C1 キャッシュありの測定と参照測定の全件照合（v14 は 15,368 件中 618 件の抜取）
  c6    … V18-3b: C6 変化例のなかった 4 項目の人工対照（追加・移動・撤去）
  focus … V18-3c: 公開原発話からの重点希望の独立判定と、本人・他者の結果の区分（方式に依らない評価処理）
"""
import hashlib
import json
import math
import os
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v14 as K14  # noqa: E402  v14 の固定入力・候補の再生成（読むだけ。v14 の run へは書かない）
import spatial_step2_pw_v18 as M  # noqa: E402

sys.argv = _ARGV

V, EV14, SW, CA = K14.V, K14.EV14, K14.SW, K14.CA
RUN18, EVAL_DIR, ROOT = M.RUN18, M.EVAL_DIR, M.ROOT
FILES_EV = M.FILES + (__file__,)
IMPL_EV = "python-backend/analysis/spatial_step2_pw_v18_ev.py"
RUN14 = M.PW / "v14/runs/pw-v14-20261221a"


def _digest(rows):
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


# ==================================================================================== V18-3a: C1 の全件照合
C1_COND = {
    "purpose": "v14 の C1（候補の測定でキャッシュありの値と参照測定の値が混ざらない）を、抜取 618 件から全 15,368 件に広げる",
    "same_condition_as_v14": ["v13 H2-7 の固定入力（提示案 3・評価側の条件 4 項目）", "候補は v14 の regen_candidates（v13 の provider13 と同じ設定）で作り直し、件数・set_hash を v13 の保存値と照合する",
                              "キャッシュありの測定は v14 と同じ順序（提示案 P000〜P003 → 時点 0・1・2 の候補を保存の順）で 1 つの Measurer を使う", "参照測定は Measurer.reference（毎回 Evaluator13 と地表モデルを作り直す）"],
    "denominator": {"candidates": 15368, "by_round": [8295, 4649, 2424], "values": 61472, "v14_sampled": 618, "v14_unsampled": 14750},
    "criteria": ["候補の件数・set_hash が v13 の保存値と同じ", "v14 の抜取の規則（25 件ごと＋選択案と同じ物理配置）で数えた件数が 618", "全 15,368 件 × 4 項目でキャッシュありの値と参照の値が一致（不一致 0）",
                 "キャッシュありの値の集合（時点ごと・項目ごとの異なる値）が v14 の保存値と同じ"],
    "on_mismatch": "件・項目・両方の値・差・原因・影響する保存結果を記録する。一致に数え直さない",
    "limit": "参照測定は同じ測定のコードをキャッシュなしで呼ぶ。キャッシュによる取り違えの検査で、測定の定義そのものの正しさは確かめない（定義は C6 と v13 の高速版・参照版の照合で別に確かめる）",
}


def cmd_c1(a):
    M.conditions("V18-3a_c1", C1_COND)
    with M.Unit("V18-3a_c1", files=FILES_EV, impl_files=(IMPL_EV,), implemented="C1 の全件照合（v14 の入力・候補の再生成・測定をそのまま使い、参照測定を全候補に広げる）") as u:
        t0 = time.time()
        props, conds, spec, sc, scopes, states, utts = K14.h7_inputs()
        sm = V.surface_model(sc)
        saved13 = V.load(K14.RUN13 / "h2/compare/h7_controlled_eval.rerun1.json")["results"]
        saved14 = V.load(RUN14 / "evaluator_only/v13_reeval/h7_reeval.json")["results"]
        items = [(c["item"], c.get("scope")) for c in conds]
        Mz = EV14.Measurer(sc, scopes, sm)
        for pid, st in states.items():                 # v14 と同じ順序: 先に提示案
            for it, lab in items:
                Mz.value(st, it, lab)
        crit, by_round, mism, n_sample, rows_c, rows_r = {}, {}, [], 0, [], []
        regen_ok = True
        sec = {"regen": 0.0, "cached": 0.0, "reference": 0.0}
        for k in range(len(props)):
            t = time.time()
            base_id, cands, stat = K14.regen_candidates(sc, props, states, k)
            sec["regen"] += time.time() - t
            v13 = saved13["history"]["cand_log"].get(base_id, {})
            same_set = stat["set_hash"] == v13.get("set_hash") and stat["n_valid"] == v13.get("n_valid")
            regen_ok &= same_set
            chosen_pk = CA.physical_key(SW.State.from_json(states[props[k]["proposal_id"]]))
            t = time.time()
            cached = [[Mz.value(c["state"], it, lab) for it, lab in items] for c in cands]
            sec["cached"] += time.time() - t
            t = time.time()
            n_m, n_s = 0, 0
            for j, c in enumerate(cands):
                ref = [Mz.reference(c["state"], it, lab) for it, lab in items]
                in_sample = (j % 25 == 0) or c["physical_key"] == chosen_pk
                n_s += in_sample
                rows_c.append([k, c["cand_id"], cached[j]])
                rows_r.append([k, c["cand_id"], ref])
                for (it, lab), vc, vr in zip(items, cached[j], ref):
                    if vc != vr:
                        n_m += 1
                        mism.append({"round": k, "cand_id": c["cand_id"], "item": f"{it}@{lab}", "cached": vc, "reference": vr, "in_v14_sample": bool(in_sample)})
            sec["reference"] += time.time() - t
            n_sample += n_s
            dist = {f"{it}@{lab}": sorted({r[i] for r in cached if r[i] is not None}) for i, (it, lab) in enumerate(items)}
            v14d = (saved14.get("candidate_measure") or {}).get("distinct_values", {}).get(str(k))
            by_round[k] = {"base_id": base_id, "n_candidates": len(cands), "set_hash": stat["set_hash"], "same_set_as_v13": same_set, "n_in_v14_sample": n_s, "n_values": len(cands) * len(items),
                           "n_mismatch": n_m, "distinct_values_same_as_v14": (dist == v14d) if v14d is not None else None, "distinct_values": dist}
        n_c = sum(r["n_candidates"] for r in by_round.values())
        crit["候補の件数・set_hash が v13 の保存値と同じ（3 時点）"] = regen_ok and [r["n_candidates"] for r in by_round.values()] == C1_COND["denominator"]["by_round"]
        crit["v14 の抜取の規則で数えた件数が 618（残り 14,750）"] = n_sample == 618 and n_c - n_sample == 14750
        crit["全 15,368 件 × 4 項目でキャッシュありの値と参照の値が一致（不一致 0）"] = n_c == 15368 and not mism
        crit["キャッシュありの値の集合（時点ごと・項目ごと）が v14 の保存値と同じ"] = all(r["distinct_values_same_as_v14"] for r in by_round.values())
        detail = {"items": [f"{it}@{lab}" for it, lab in items], "by_round": by_round, "mismatch": mism[:200], "n_mismatch": len(mism),
                  "digest_cached": _digest(rows_c), "digest_reference": _digest(rows_r), "measurer_stats": {"n_computed": Mz.n_computed, "n_reused": Mz.n_reused}}
        u.save_eval("c1/c1_full_detail.json", M.head("V18-3a", "c1_full_reference_check（評価側の条件の項目名・値を含む）", files=FILES_EV, results=detail))
        pub = {"n_candidates": n_c, "by_round": {k: {kk: r[kk] for kk in ("n_candidates", "set_hash", "same_set_as_v13", "n_in_v14_sample", "n_values", "n_mismatch", "distinct_values_same_as_v14")} for k, r in by_round.items()},
               "n_items": len(items), "n_values": n_c * len(items), "n_reference_checked": n_c, "n_v14_sampled": n_sample, "n_newly_checked": n_c - n_sample, "n_mismatch": len(mism),
               "digest_same": detail["digest_cached"] == detail["digest_reference"], "sec_by_part": {k: round(v, 1) for k, v in sec.items()}, "limit": C1_COND["limit"],
               "v14_result_kept": "v14 の保存結果（618 件の抜取、不一致 0）は変えていない"}
        u.save("v3/v3a_c1.json", M.head("V18-3a", "c1_full_reference_check（件数だけ。項目名と値は評価側）", files=FILES_EV, results=pub, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1)))
        u.criteria = crit
        u.findings = [f"候補 {n_c} 件 × {len(items)} 項目の全件で参照測定と照合: 不一致 {len(mism)}", f"v14 の抜取 {n_sample}・新しく照合 {n_c - n_sample}"]
        u.unverified = ["参照測定は同じ測定のコードをキャッシュなしで呼ぶもので、測定の定義そのものの検査ではない"]
    M.show(crit)
    print(json.dumps(pub, ensure_ascii=False)[:900])


COMMANDS = {"c1": cmd_c1}


# ==================================================================================== V18-3b: C6 の 4 項目の人工対照
C6_ITEMS = ("seats_near_planted", "covered_seats", "social_spots", "covered_social_spots")
C6_COND = {
    "purpose": "v14 の C6 で値の変化例がなかった 4 項目に、基準案（P000）から値が変わる小さな人工対照を足し、追加・移動・撤去で独立評価の測定が追従するかを確かめる",
    "items": list(C6_ITEMS),
    "construction": "E13_base の公開の操作（置き場 ID での追加・移動・撤去。fhops13.validate_fh_ops＝候補生成と同じ検証）を 1〜2 編集ずつ重ねて配置を作る。置き場は幾何の条件（距離・向き・被覆）から機械的に探し、最初に成立したものを使う（方式の結果は見ない）",
    "expected_values": {
        "rule": "期待の値は、配置の物体の座標・向き・寸法から、測定のコード（measures13）を呼ばずに定義どおりに計算する（この単位のスクリプトの中の別の計算）。ベンチの利用可否（重なり・前の空き）だけは場面の検査の結果を入力に使う",
        "seats_near_planted": "利用可能なベンチのうち、新植の木（初期配置にない木）の中心から 3.5 m 以内のものの数 × 3 席",
        "covered_seats": "利用可能なベンチのうち、外形の四隅と中心が 1 つの屋根の被覆の矩形（許容 cover_eps）に入るものの数 × 3 席",
        "social_spots": "机ごとに、机の中心から 1.2〜2.2 m にあり、正面が机の方向から 35 度以内の利用可能なベンチが 2 台以上・6 席以上なら 1 か所",
        "covered_social_spots": "交流の場のうち、机と、その机に向かうベンチ 2 台以上・6 席以上が屋根の被覆に入るもの",
    },
    "criteria": ["4 項目のそれぞれに、基準案から値が増える対照と、そこから値が減る対照が少なくとも 1 つずつある", "追加・移動・撤去の 3 種の操作がそれぞれ少なくとも 1 項目の値を変える",
                 "全ての対照の配置 × 4 項目で、キャッシュありの測定・参照測定・独立の計算（期待）の 3 つが一致する", "値が変わらないはずの対照（関係のない物体の追加）で 4 項目とも変わらない",
                 "E13_base の置き場で作れない項目があれば、作れないことと代わりの作り方（診断用の置き場・人工の配置）を記録する"],
    "denominator": "対照の配置の数 × 4 項目（配置の数は探索の結果で決まる。出力に記録する）",
}


def _half(o, R13):
    d = R13.TYPES13[o["type"]]["dims_m"]
    dx, dz = (d["x"], d["z"]) if isinstance(d, dict) else (d[0], d[1])
    yaw = round(float(o.get("yaw_deg", 0.0))) % 180
    if yaw not in (0, 90):
        raise ValueError("independent check supports axis-aligned yaw only")
    return (dx / 2, dz / 2) if yaw == 0 else (dz / 2, dx / 2)


def independent_values(sc, st, R13, O12):
    """測定のコードを呼ばない、定義どおりの計算。戻り値: 4 項目の値。"""
    objs = list(st.objects.values())
    chk = sc.object_checks(st)
    cap = sc.st["seat_capacity"]["bench"]
    init_ids = {o["id"] for o in sc.spec["initial"]["objects"]}
    benches = [o for o in objs if o["type"] == "bench" and (chk.get(o["id"]) or {}).get("available")]
    planted = [o for o in objs if o["type"] == "tree" and o["id"] not in init_ids]
    near = [b for b in benches if any(math.hypot(b["x"] - t["x"], b["z"] - t["z"]) <= 3.5 for t in planted)]
    eps = (sc.spec.get("rules13") or {}).get("roof", {}).get("cover_eps", None)
    if eps is None:
        from plaza_backend.consensus_w13 import geometry13 as G13_
        eps = G13_._settings(sc)["roof"]["cover_eps"]
    roofs = [o for o in objs if o["type"] == "roof"]

    def covered(o):
        hx, hz = _half(o, R13)
        for r in roofs:
            rx, rz = _half(r, R13)
            if abs(o["x"] - r["x"]) + hx <= rx + eps and abs(o["z"] - r["z"]) + hz <= rz + eps:
                return True
        return False
    tg = O12.SET["table"]
    spots, cspots = 0, 0
    for t in [o for o in objs if o["type"] == "table"]:
        facing = []
        for b in benches:
            dx, dz = t["x"] - b["x"], t["z"] - b["z"]
            d = math.hypot(dx, dz)
            if not (tg["facing_dist_m"][0] - 1e-9 <= d <= tg["facing_dist_m"][1] + 1e-9):
                continue
            fx, fz = O12.forward(b.get("yaw_deg", 0.0))
            if math.degrees(math.acos(max(-1.0, min(1.0, (fx * dx + fz * dz) / d)))) <= tg["facing_angle_deg"] + 1e-9:
                facing.append(b)
        is_spot = len(facing) >= 2 and cap * len(facing) >= 6
        spots += is_spot
        cb = [b for b in facing if covered(b)]
        cspots += bool(is_spot and covered(t) and len(cb) >= 2 and cap * len(cb) >= 6)
    return {"seats_near_planted": float(cap * len(near)), "covered_seats": float(cap * len([b for b in benches if covered(b)])), "social_spots": float(spots), "covered_social_spots": float(cspots)}


def cmd_c6(a):
    M.conditions("V18-3b_c6", C6_COND)
    with M.Unit("V18-3b_c6", files=FILES_EV, impl_files=(IMPL_EV,), implemented="C6 の 4 項目の人工対照（追加・移動・撤去）と、測定のコードを呼ばない独立の計算との照合") as u:
        t0 = time.time()
        props, conds, spec, sc, scopes, states, utts = K14.h7_inputs()
        P13, F13 = K14.P13, K14.F13
        from plaza_backend.consensus_w12 import objects12 as O12
        from plaza_backend.consensus_w13 import registry13 as R13
        sm = V.surface_model(sc)
        Mz = EV14.Measurer(sc, scopes, sm)
        st0 = sc.initial_state()
        slots = sc.spec["slots"]
        fam = lambda f: [s_ for s_ in slots if s_["family"] == f]  # noqa: E731
        bench_slots = [s_ for s_ in slots if s_["for_type"] == "bench"]

        def ap(st, ops):
            r = F13.validate_fh_ops(sc, st, ops)
            return r["state"] if r["ok"] else None

        def new_id(before, after, typ):
            return next(o["id"] for o in after.objects.values() if o["type"] == typ and o["id"] not in before.objects)
        cases, notes = [], {}

        def add_case(group, name, op_kind, st, parent, ops, expect_change):
            cases.append({"group": group, "name": name, "op_kind": op_kind, "state": st, "parent": parent, "ops": ops, "expect_change": expect_change})
        add_case("base", "P000", "none", st0, None, [], {})
        # --- 関係のない追加（4 項目とも変わらないはず）: 木から遠く・屋根も机もないベンチ
        far = next((b for b in bench_slots if b["family"] in ("B", "G") and all(math.hypot(b["x"] - t["x"], b["z"] - t["z"]) > 6.0 for t in fam("planting"))), None)
        if far is not None and ap(st0, [{"op": "add_object", "type": "bench", "slot": far["id"]}]) is not None:
            add_case("unrelated", "far_bench", "add", ap(st0, [{"op": "add_object", "type": "bench", "slot": far["id"]}]), "P000", [f"+bench@{far['id']}"], {})
        # --- seats_near_planted
        found = None
        for d, b, t in sorted((round(math.hypot(b["x"] - t["x"], b["z"] - t["z"]), 3), b["id"], t["id"]) for b in bench_slots for t in fam("planting") if 1.2 <= math.hypot(b["x"] - t["x"], b["z"] - t["z"]) <= 3.5):
            s1 = ap(st0, [{"op": "add_object", "type": "bench", "slot": b}])
            s2 = None if s1 is None else ap(s1, [{"op": "add_object", "type": "tree", "slot": t}])
            if s2 is not None and (sc.object_checks(s2).get(new_id(st0, s1, "bench")) or {}).get("available"):
                found = (b, t, d, s1, s2)
                break
        if found:
            b, t, d, s1, s2 = found
            bid, tid = new_id(st0, s1, "bench"), new_id(s1, s2, "tree")
            add_case("seats_near_planted", "S1_bench_only", "add", s1, "P000", [f"+bench@{b}"], {})
            add_case("seats_near_planted", "S2_add_tree_near", "add", s2, "S1_bench_only", [f"+tree@{t}（ベンチから {d} m）"], {"seats_near_planted": "+"})
            s3 = ap(s2, [{"op": "remove_object", "id": tid}])
            if s3 is not None:
                add_case("seats_near_planted", "S3_remove_tree", "remove", s3, "S2_add_tree_near", [f"-{tid}"], {"seats_near_planted": "-"})
            tx = next(x for x in fam("planting") if x["id"] == t)
            mv = next((x for x in bench_slots if x["id"] != b and math.hypot(x["x"] - tx["x"], x["z"] - tx["z"]) > 6.0 and ap(s2, [{"op": "move_object", "id": bid, "slot": x["id"]}]) is not None), None)
            if mv is not None:
                add_case("seats_near_planted", "S4_move_bench_away", "move", ap(s2, [{"op": "move_object", "id": bid, "slot": mv["id"]}]), "S2_add_tree_near", [f"{bid}→{mv['id']}"], {"seats_near_planted": "-"})
            b2 = next((x for x in bench_slots if x["id"] != b and math.hypot(x["x"] - tx["x"], x["z"] - tx["z"]) <= 3.5 and ap(s2, [{"op": "add_object", "type": "bench", "slot": x["id"]}]) is not None
                       and (sc.object_checks(ap(s2, [{"op": "add_object", "type": "bench", "slot": x["id"]}])).get(new_id(s2, ap(s2, [{"op": "add_object", "type": "bench", "slot": x["id"]}]), "bench")) or {}).get("available")), None)
            if b2 is not None:
                add_case("seats_near_planted", "S5_second_bench_near", "add", ap(s2, [{"op": "add_object", "type": "bench", "slot": b2["id"]}]), "S2_add_tree_near", [f"+bench@{b2['id']}"], {"seats_near_planted": "+"})
        else:
            notes["seats_near_planted"] = "E13_base の置き場で、新植の置き場から 1.2〜3.5 m の利用可能なベンチを作れなかった"
        # --- covered_seats
        found = None
        for rs in fam("roof_bench"):
            bs = rs["id"][3:]
            c1 = ap(st0, [{"op": "add_object", "type": "bench", "slot": bs}])
            c2 = None if c1 is None else ap(c1, [{"op": "add_object", "type": "roof", "slot": rs["id"]}])
            if c2 is not None:
                found = (rs["id"], bs, c1, c2)
                break
        if found:
            rs, bs, c1, c2 = found
            bid, rid = new_id(st0, c1, "bench"), new_id(c1, c2, "roof")
            add_case("covered_seats", "C1_bench_only", "add", c1, "P000", [f"+bench@{bs}"], {})
            add_case("covered_seats", "C2_add_roof", "add", c2, "C1_bench_only", [f"+roof@{rs}"], {"covered_seats": "+"})
            c3 = ap(c2, [{"op": "remove_object", "id": rid}])
            if c3 is not None:
                add_case("covered_seats", "C3_remove_roof", "remove", c3, "C2_add_roof", [f"-{rid}"], {"covered_seats": "-"})
            mv = next((x for x in bench_slots if x["family"] in ("B", "G", "existing") and x["id"] != bs and ap(c2, [{"op": "move_object", "id": bid, "slot": x["id"]}]) is not None), None)
            if mv is not None:
                c4 = ap(c2, [{"op": "move_object", "id": bid, "slot": mv["id"]}])
                add_case("covered_seats", "C4_move_bench_out", "move", c4, "C2_add_roof", [f"{bid}→{mv['id']}"], {"covered_seats": "-"})
                c5 = ap(c4, [{"op": "move_object", "id": bid, "slot": bs}])
                if c5 is not None:
                    add_case("covered_seats", "C5_move_bench_back_in", "move", c5, "C4_move_bench_out", [f"{bid}→{bs}"], {"covered_seats": "+"})
            c6 = ap(c2, [{"op": "remove_object", "id": bid}])
            if c6 is not None:
                add_case("covered_seats", "C6_remove_bench", "remove", c6, "C2_add_roof", [f"-{bid}"], {"covered_seats": "-"})
        else:
            notes["covered_seats"] = "E13_base の屋根つきベンチの置き場で配置を作れなかった"
        # --- social_spots
        found = None
        for ts in fam("table"):
            pb = ts.get("paired_bench_slot")
            t1 = ap(st0, [{"op": "add_object", "type": "table", "slot": ts["id"]}])
            t2 = None if t1 is None else ap(t1, [{"op": "add_object", "type": "bench", "slot": pb}])
            t3 = None if t2 is None else ap(t2, [{"op": "add_object", "type": "bench", "slot": "FB_" + pb}])
            if t3 is not None and all((sc.object_checks(t3).get(o["id"]) or {}).get("available") for o in t3.objects.values() if o["type"] == "bench"):
                found = (ts["id"], pb, t1, t2, t3)
                break
        spot = None
        if found:
            ts, pb, t1, t2, t3 = found
            tid, b1, b2 = new_id(st0, t1, "table"), new_id(t1, t2, "bench"), new_id(t2, t3, "bench")
            spot = (ts, pb, tid, b1, b2, t3)
            add_case("social_spots", "T1_table_only", "add", t1, "P000", [f"+table@{ts}"], {})
            add_case("social_spots", "T2_one_bench", "add", t2, "T1_table_only", [f"+bench@{pb}"], {})
            add_case("social_spots", "T3_second_bench", "add", t3, "T2_one_bench", [f"+bench@FB_{pb}"], {"social_spots": "+"})
            t4 = ap(t3, [{"op": "remove_object", "id": b2}])
            if t4 is not None:
                add_case("social_spots", "T4_remove_bench", "remove", t4, "T3_second_bench", [f"-{b2}"], {"social_spots": "-"})
            mv = next((x for x in bench_slots if x["family"] in ("B", "G") and ap(t3, [{"op": "move_object", "id": b2, "slot": x["id"]}]) is not None), None)
            if mv is not None:
                add_case("social_spots", "T5_move_bench_away", "move", ap(t3, [{"op": "move_object", "id": b2, "slot": mv["id"]}]), "T3_second_bench", [f"{b2}→{mv['id']}"], {"social_spots": "-"})
            t6 = ap(t3, [{"op": "remove_object", "id": tid}])
            if t6 is not None:
                add_case("social_spots", "T6_remove_table", "remove", t6, "T3_second_bench", [f"-{tid}"], {"social_spots": "-"})
        else:
            notes["social_spots"] = "E13_base の机と向かい合うベンチの置き場で配置を作れなかった"
        # --- covered_social_spots: 机と 2 台のベンチを覆う屋根の置き場を探す
        cfound = None
        tried = 0
        for ts in fam("table"):
            pb = ts.get("paired_bench_slot")
            s_ = ap(st0, [{"op": "add_object", "type": "table", "slot": ts["id"]}])
            s_ = None if s_ is None else ap(s_, [{"op": "add_object", "type": "bench", "slot": pb}])
            s_ = None if s_ is None else ap(s_, [{"op": "add_object", "type": "bench", "slot": "FB_" + pb}])
            if s_ is None:
                continue
            for rs in fam("roof_grid") + fam("roof_bench"):
                tried += 1
                r_ = ap(s_, [{"op": "add_object", "type": "roof", "slot": rs["id"]}])
                if r_ is not None and independent_values(sc, r_, R13, O12)["covered_social_spots"] >= 1:
                    cfound = (ts["id"], pb, rs["id"], s_, r_)
                    break
            if cfound:
                break
        if cfound:
            ts, pb, rs, s_, r_ = cfound
            rid = new_id(s_, r_, "roof")
            add_case("covered_social_spots", "R1_spot_no_roof", "add", s_, "P000", [f"+table@{ts}", f"+bench@{pb}", f"+bench@FB_{pb}"], {"social_spots": "+"})
            add_case("covered_social_spots", "R2_add_roof", "add", r_, "R1_spot_no_roof", [f"+roof@{rs}"], {"covered_social_spots": "+"})
            r3 = ap(r_, [{"op": "remove_object", "id": rid}])
            if r3 is not None:
                add_case("covered_social_spots", "R3_remove_roof", "remove", r3, "R2_add_roof", [f"-{rid}"], {"covered_social_spots": "-"})
        else:
            # E13_base の置き場では作れない → 人工の配置（置き場の規則を通さない。屋根を机の真上に直接置く）で測定の追従だけを確かめる
            notes["covered_social_spots"] = (f"E13_base の置き場（机 {len(fam('table'))} × 屋根 {len(fam('roof_grid')) + len(fam('roof_bench'))}、試した組 {tried}）では、机と向かい合う 2 台のベンチを 1 つの屋根が覆う配置を作れない。"
                                             "置き場の規則を通さない人工の配置（屋根を机の位置に直接置く）で測定の追従だけを確かめた。本比較の環境でこの項目を使うなら、屋根と机の置き場の組を別に用意する必要がある")
            if spot is not None:
                ts, pb, tid, b1, b2, t3 = spot
                js = t3.to_json()
                tb = t3.objects[tid]
                rdim = R13.TYPES13["roof"]["dims_m"]
                roof = {"id": "roof#a901", "type": "roof", "x": tb["x"], "z": tb["z"], "yaw_deg": 0.0, "slot": None}
                j2 = json.loads(json.dumps(js))
                j2["objects"] = j2["objects"] + [roof]
                r_art = SW.State.from_json(j2)
                add_case("covered_social_spots", "R1_spot_no_roof", "add", t3, "P000", ["（social_spots の T3 と同じ配置）"], {"social_spots": "+"})
                add_case("covered_social_spots", "R2_artificial_roof_over_table", "artificial_add", r_art, "R1_spot_no_roof", [f"+roof（人工。机 {tid} の位置に直接。寸法 {rdim}）"], {"covered_social_spots": "?"})
                j3 = json.loads(json.dumps(js))
                j3["objects"] = j3["objects"] + [dict(roof, x=tb["x"] + 12.0)]
                add_case("covered_social_spots", "R3_artificial_roof_moved_away", "artificial_move", SW.State.from_json(j3), "R2_artificial_roof_over_table", ["roof#a901 を 12 m 東へ（人工）"], {"covered_social_spots": "?"})
        # --- 測定と照合
        rows, mism = [], []
        byname = {}
        for c in cases:
            st = c["state"]
            val = {it: Mz.value(st, it, None) for it in C6_ITEMS}
            ref = {it: Mz.reference(st, it, None) for it in C6_ITEMS}
            ind = independent_values(sc, st, R13, O12)
            ok = all(val[it] == ref[it] == ind[it] for it in C6_ITEMS)
            if not ok:
                mism.append({"case": c["name"], "cached": val, "reference": ref, "independent": ind})
            par = byname.get(c["parent"])
            delta = {it: (None if par is None else round(val[it] - par["cached"][it], 6)) for it in C6_ITEMS}
            row = {"group": c["group"], "name": c["name"], "op_kind": c["op_kind"], "parent": c["parent"], "ops": c["ops"], "cached": val, "reference": ref, "independent": ind, "all_equal": ok, "delta_from_parent": delta,
                   "expect_change": c["expect_change"], "n_objects": len(st.objects), "state_key": EV14.state_key(st)}
            byname[c["name"]] = row
            rows.append(row)
        base = byname["P000"]["cached"]
        inc = {it: [r["name"] for r in rows if (r["delta_from_parent"][it] or 0) > 0] for it in C6_ITEMS}
        dec = {it: [r["name"] for r in rows if (r["delta_from_parent"][it] or 0) < 0] for it in C6_ITEMS}
        by_op = {k: sorted({it for r in rows if r["op_kind"].endswith(k) for it in C6_ITEMS if (r["delta_from_parent"][it] or 0) != 0}) for k in ("add", "move", "remove")}
        sign_ok = all(((r["delta_from_parent"][it] or 0) > 0) if sgn == "+" else ((r["delta_from_parent"][it] or 0) < 0) for r in rows for it, sgn in r["expect_change"].items() if sgn in ("+", "-"))
        unrel = [r for r in rows if r["group"] == "unrelated"]
        crit = {"4 項目のそれぞれに、基準案から値が増える対照と、そこから値が減る対照が少なくとも 1 つずつある": all(inc[it] and dec[it] for it in C6_ITEMS),
                "追加・移動・撤去の 3 種の操作がそれぞれ少なくとも 1 項目の値を変える": all(by_op[k] for k in by_op),
                "全ての対照の配置 × 4 項目で、キャッシュありの測定・参照測定・独立の計算（期待）の 3 つが一致する": not mism,
                "値が変わらないはずの対照（関係のない物体の追加）で 4 項目とも変わらない": bool(unrel) and all(all((r["delta_from_parent"][it] or 0) == 0 for it in C6_ITEMS) for r in unrel),
                "対照を作る時に書いた変化の向き（増える・減る）どおりに値が動く": sign_ok,
                "E13_base の置き場で作れない項目があれば、作れないことと代わりの作り方（診断用の置き場・人工の配置）を記録する": all(it in inc and (inc[it] or it in notes) for it in C6_ITEMS)}
        res = {"items": list(C6_ITEMS), "base_P000": base, "n_cases": len(rows), "n_values": len(rows) * len(C6_ITEMS), "cases": rows, "increase_cases": inc, "decrease_cases": dec, "changed_by_op_kind": by_op,
               "mismatch": mism, "notes": notes, "independent_rule": C6_COND["expected_values"],
               "limit": "独立の計算は軸に平行な向き（0・90・180・270 度）の物体だけを扱う。ベンチの利用可否は場面の検査の結果を使う（利用可否そのものは確かめていない）。人工の配置（artificial_*）は置き場の規則を通していない"}
        u.save("v3/v3b_c6.json", M.head("V18-3b", "c6_artificial_controls（4 項目の変化例。送信 0 回）", files=FILES_EV, results=res, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1)))
        u.criteria = crit
        u.findings = [f"対照の配置 {len(rows)} × 4 項目＝{len(rows) * 4} 値、3 つの計算の不一致 {len(mism)}", "増える対照: " + "・".join(f"{it}={len(inc[it])}" for it in C6_ITEMS), "減る対照: " + "・".join(f"{it}={len(dec[it])}" for it in C6_ITEMS)] + list(notes.values())
        u.unverified = ["人工の配置（置き場の規則を通さないもの）での確認は、本比較の環境でその項目が変化し得ることを意味しない"] if any(r["op_kind"].startswith("artificial") for r in rows) else []
    M.show(crit)
    for r in rows:
        print(f"{r['name']:32s} {r['op_kind']:16s} {r['cached']} eq={r['all_equal']}")
    print(notes)


COMMANDS["c6"] = cmd_c6


# ==================================================================================== V18-3c: 公開原発話からの重点希望の独立判定と、方式に依らない結果の区分
def _U(*rows):
    """(round, person, text) の並びを発話の一覧にする。"""
    return [{"utterance_id": f"{p}-{i}", "person": p, "round": f"round{r}", "text": t} for i, (r, p, t) in enumerate(rows)]


FOCUS_CONTROLS = [
    # (ID, 発話, 判定の時点, 期待)。期待は判定の欄の部分一致。重点不明を補わないことを含む
    ("F01_new_tree_unique", [(0, "X", "新しい木が一番大事です。")], 0, {"category": "explicit_unique", "item": "planted_trees", "direction": "+", "origin_class": "planted", "relation": False}),
    ("F02_existing_tree_maintain", [(0, "X", "今ある木を残すことが何より大切です。")], 0, {"category": "explicit_unique", "item": "trees_preserved", "direction": "maintain", "origin_class": "existing"}),
    ("F03_tree_ambiguous", [(0, "X", "木が一番大事です。")], 0, {"category": "ambiguous_target", "item": None}),
    ("F04_pair_persistent", [(0, "X", "芝生がほしいです。新しい木を植えたいです。"), (0, "X", "芝生より新しい木を優先してほしいです。今後もそうしてください。")], 1, {"category": "pair_complete", "item": "planted_trees", "validity": "persistent"}),
    ("F05_pair_three_wishes", [(0, "X", "芝生がほしいです。新しい木を植えたいです。座れる場所もほしいです。"), (0, "X", "芝生より新しい木を優先してほしいです。今後もそうしてください。")], 0, {"category": "focus_unknown", "item": None}),
    ("F06_pair_this_turn_past", [(0, "X", "芝生がほしいです。新しい木を植えたいです。"), (0, "X", "今回は芝生より新しい木を優先してほしいです。")], 1, {"category": "focus_unknown", "item": None}),
    ("F07_pair_unknown_persistence", [(0, "X", "芝生がほしいです。新しい木を植えたいです。"), (0, "X", "芝生より新しい木を優先してほしいです。")], 1, {"category": "unknown_persistence", "item": None}),
    ("F08_covered_seats_relation", [(0, "X", "屋根の下の席が一番ほしいです。")], 0, {"category": "explicit_unique", "item": "covered_seats", "relation": True}),
    ("F09_roof_count", [(0, "X", "屋根が一番ほしいです。")], 0, {"category": "explicit_unique", "item": "roof_count", "relation": False}),
    ("F10_seats_near_tree_relation", [(0, "X", "木の近くの席が特に大事です。")], 0, {"category": "explicit_unique", "item": "seats_near_any_tree", "relation": True}),
    ("F11_decrease", [(0, "X", "ベンチを減らすことが一番大事です。")], 0, {"category": "explicit_unique", "item": "seats", "direction": "-"}),
    ("F12_withdrawn", [(0, "X", "新しい木が一番大事です。"), (1, "X", "木はもういいです。")], 1, {"category": "focus_unknown", "item": None}),
    ("F13_not_required_keeps_focus", [(0, "X", "新しい木が一番大事です。これからもお願いします。"), (1, "X", "木は増やさなくていいです。")], 1, {"category": "explicit_unique", "item": "planted_trees", "has_conflict": True}),
    ("F14_multiple", [(0, "X", "新しい木が一番大事です。屋根も一番ほしいです。")], 0, {"category": "multiple_focus", "item": None}),
    ("F15_scope_west", [(0, "X", "西側に新しい木を植えることが一番大事です。")], 0, {"category": "explicit_unique", "item": "planted_trees", "scope": "西"}),
    ("F16_other_person_ignored", [(0, "Y", "屋根が一番ほしいです。"), (0, "X", "座れる場所がほしいです。")], 0, {"category": "focus_unknown", "item": None}),
    ("F17_existing_vs_new_pair", [(0, "X", "今ある木を残したいです。新しい木も植えたいです。"), (0, "X", "今ある木より新しい木を優先してほしいです。これからもです。")], 1, {"category": "pair_complete", "item": "planted_trees", "origin_class": "planted"}),
    ("F18_stage_link_relation", [(0, "X", "中央とつながるステージが一番ほしいです。")], 0, {"category": "explicit_unique", "item": "stage_center_link", "relation": True}),
    ("F19_stage_count", [(0, "X", "ステージが一番ほしいです。")], 0, {"category": "explicit_unique", "item": "stage_count", "relation": False}),
    ("F20_this_turn_unique_current", [(1, "X", "今回は屋根の下の席が一番ほしいです。")], 1, {"category": "explicit_unique", "item": "covered_seats", "validity": "this_turn"}),
    ("F21_this_turn_unique_past", [(0, "X", "今回は屋根の下の席が一番ほしいです。")], 1, {"category": "focus_unknown", "item": None}),
]
FOCUS_CONTROLS_POSTHOC = [
    ("F22_tree_resolved_by_single_wish", [(0, "X", "座れる場所を増やしてほしいです。西側に新しく木を植えたいです。"), (1, "X", "木より席を優先してほしいです。")], 1, {"category": "pair_complete", "item": "seats"}),
    ("F23_tree_unresolved_two_tree_wishes", [(0, "X", "今ある木を残したいです。新しい木も植えたいです。座れる場所もほしいです。"), (1, "X", "木より席を優先してほしいです。")], 1, {"category": "focus_unknown", "item": None}),
    ("F24_tree_unique_resolved", [(0, "X", "西側に新しく木を植えたいです。"), (1, "X", "木が一番大事です。")], 1, {"category": "explicit_unique", "item": "planted_trees"}),
]
WISH_CONTROLS = [("W1", "屋根は少なくとも1基はほしいです。", {"item": "roof_count", "direction": "+", "quantity": {"value": 1, "unit": "基", "bound": "min"}}),
                 ("W2", "ベンチは3台までにしてほしいです。", {"item": "seats", "quantity": {"value": 3, "unit": "台", "bound": "max"}}),
                 ("W3", "木は増やさなくていいです。", None), ("W4", "今ある木は切らないでください。", {"item": "trees_preserved", "direction": "maintain"}),
                 ("W5", "屋根の下で机を囲める場所がほしいです。", {"item": "covered_social_spots", "direction": "+"})]
FOCUS_COND = {
    "purpose": "公開原発話からの重点希望の独立判定（対象・向き・範囲・有効期間・根拠）と、本人・他者の結果の区分を、方式の名前に依らない 1 つの評価処理（evaluate18）にする",
    "focus_controls": [{"id": c[0], "utterances": c[1], "step_round": c[2], "expected": c[3]} for c in FOCUS_CONTROLS],
    "wish_controls": [{"id": c[0], "text": c[1], "expected": c[2]} for c in WISH_CONTROLS],
    "outcome_controls": {"O01": "本人の重点（新植・増やす）が改善し、他者の既充足条件（席 3 以上）を保つ → own_improved_others_kept", "O02": "本人が改善し、他者の既充足条件が失われる → own_improved_others_lost",
                         "O03": "本人が改善し、他者の既充足条件が 0 件 → own_improved_others_zero（維持成功に含めない）", "O04": "本人が改善し、他者の既充足条件が次案で測定不能 → own_improved_others_unmeasurable（維持成功に含めない）",
                         "O05": "次案が基準案と同じで、共通の候補に改善候補がある → own_unchanged_with_opportunity", "O06": "共通の候補に改善候補がない → no_improving_candidate",
                         "O07": "共通の候補が空 → candidate_shortage", "O08": "改善候補がなく探索が打ち切られた → search_truncated", "O09": "無効案 → invalid_proposal", "O10": "合意案なし → no_agreement",
                         "O11": "技術失敗 → technical_failure", "O12": "未実行 → not_run", "O13": "重点不明 → focus_unknown（私的条件で補わない）", "O14": "維持の重点（今ある木を残す）で次案が保つ → maintain_kept",
                         "O15": "維持の重点で既存の木が減る（人工の配置）→ maintain_worsened", "O16": "減らす重点（ベンチを減らす）で次案が減らす → 改善", "O17": "本人の重点が悪化（席の重点で席が減る）→ own_worsened_with_opportunity",
                         "O18": "双方の条件充足（本人と他者の評価側の条件が次案で全て充足）の欄が、改善の区分とは別に立つ"},
    "rules": ["重点不明を私的条件・支援側の推定重みで補わない（evaluate18 は支援側の記録・重みを引数に取らない）", "他者の既充足 0 件・測定不能を維持成功に含めない", "方式の名前・種類を引数に取らない（同じ入力なら同じ出力）",
              "改善の機会は共通の候補（同じ公開環境・編集権限で基準案から列挙）で数える"],
    "h7_reapply": "v13 H2-7 の固定入力（公開発話・B の提示案 3・模擬 FH の出力・評価側の条件）に evaluate18 を B と模擬 FH の両方へ同じ共通の候補で当て、v14 の再評価（S3）との違いと理由を記録する（v14 の値は変えない）",
    "criteria": ["重点の対照 21 件が期待どおり", "希望の語の対照 5 件が期待どおり", "結果の区分の対照 18 件が期待どおり", "分母の集計で、他者の既充足 0 件・測定不能が維持成功（own_improved_others_kept）に入らない",
                 "evaluate_step18・focus_public18 の引数に方式の名前・支援側の記録・重みがない", "同じ入力に方式の札（FH・A・B）を替えて当てた結果が同じ", "v13 H2-7 に B と模擬 FH の両方で同じ処理を当て、区分と分母を出す（v14 の S3 との差を記録）"],
}


class _StubMeasurer:
    """結果の区分の対照用: 配置の名前ごとの値の表を返す（測定不能は None）。"""

    def __init__(self, table):
        self.t = table

    def value(self, state, item, scope=None):
        if state is None:
            return None
        return self.t.get(state, {}).get((item, scope))


def outcome_controls(EV18):
    P, S, T = ("planted_trees", None), ("seats", None), ("trees_preserved", None)
    tab = {"B0": {P: 0.0, S: 3.0, T: 5.0}, "N_tree": {P: 1.0, S: 3.0, T: 5.0}, "N_tree_nobench": {P: 1.0, S: 0.0, T: 5.0}, "N_tree_unmeas": {P: 1.0, S: None, T: 5.0}, "N_cut": {P: 0.0, S: 3.0, T: 4.0},
           "N_nobench": {P: 0.0, S: 0.0, T: 5.0}, "N_morebench": {P: 0.0, S: 6.0, T: 5.0}}
    M_ = _StubMeasurer(tab)
    yc = [{"id": "Y-c", "person": "Y", "item": "seats", "scope": None, "op": ">=", "threshold": 3}]
    yc6 = [{"id": "Y-c", "person": "Y", "item": "seats", "scope": None, "op": ">=", "threshold": 6}]
    xc = [{"id": "X-c", "person": "X", "item": "planted_trees", "scope": None, "op": ">=", "threshold": 1}]
    fx = lambda text: {"X": EV18.focus_public18(_U((0, "X", text)), "X", 0)}  # noqa: E731
    f_new, f_keep, f_less, f_seat, f_none = fx("新しい木が一番大事です。"), fx("今ある木を残すことが何より大切です。"), fx("ベンチを減らすことが一番大事です。"), fx("座れる場所が一番ほしいです。"), fx("座れる場所がほしいです。")
    pr = lambda st: {"kind": "proposed", "state": st}  # noqa: E731
    C = ["B0", "N_tree", "N_tree_nobench"]
    return M_, [
        ("O01", yc, "B0", pr("N_tree"), C, f_new, None, "own_improved_others_kept"), ("O02", yc, "B0", pr("N_tree_nobench"), C, f_new, None, "own_improved_others_lost"),
        ("O03", yc6, "B0", pr("N_tree"), C, f_new, None, "own_improved_others_zero"), ("O04", yc, "B0", pr("N_tree_unmeas"), C, f_new, None, "own_improved_others_unmeasurable"),
        ("O05", yc, "B0", {"kind": "no_change", "state": "B0"}, C, f_new, None, "own_unchanged_with_opportunity"), ("O06", yc, "B0", {"kind": "no_change", "state": "B0"}, ["B0", "N_nobench"], f_new, None, "no_improving_candidate"),
        ("O07", yc, "B0", {"kind": "no_change", "state": "B0"}, [], f_new, None, "candidate_shortage"), ("O08", yc, "B0", {"kind": "no_change", "state": "B0"}, ["B0"], f_new, {"truncated": True}, "search_truncated"),
        ("O09", yc, "B0", {"kind": "invalid"}, C, f_new, None, "invalid_proposal"), ("O10", yc, "B0", {"kind": "no_agreement"}, C, f_new, None, "no_agreement"),
        ("O11", yc, "B0", {"kind": "technical_failure"}, C, f_new, None, "technical_failure"), ("O12", yc, "B0", {"kind": "not_run"}, C, f_new, None, "not_run"),
        ("O13", yc, "B0", pr("N_tree"), C, f_none, None, "focus_unknown"), ("O14", yc, "B0", pr("N_tree"), C, f_keep, None, "maintain_kept"), ("O15", yc, "B0", pr("N_cut"), C, f_keep, None, "maintain_worsened"),
        ("O16", [], "B0", pr("N_nobench"), ["B0", "N_nobench"], f_less, None, "own_improved_others_zero"), ("O17", yc, "B0", pr("N_nobench"), ["B0", "N_nobench", "N_morebench"], f_seat, None, "own_worsened_with_opportunity"),
        ("O18", yc + xc, "B0", pr("N_tree"), C, f_new, None, "own_improved_others_kept"),
    ]


def cmd_focus(a):
    import inspect
    from plaza_backend.consensus_w18 import evaluate18 as EV18
    M.conditions("V18-3c_focus", FOCUS_COND)
    with M.Unit("V18-3c_focus", files=FILES_EV, impl_files=(IMPL_EV, "python-backend/plaza_backend/consensus_w18/evaluate18.py"), implemented="evaluate18（重点希望の独立判定: 対象・向き・範囲・有効期間・根拠。方式に依らない結果の区分と分母）") as u:
        t0 = time.time()
        crit, out = {}, {}
        # --- 重点の対照
        fr = []
        for cid, rows, step, expd in FOCUS_CONTROLS:
            f = EV18.focus_public18(_U(*rows), "X", step)
            got = {k: (bool(f.get("conflicts")) if k == "has_conflict" else f.get(k)) for k in expd}
            fr.append({"id": cid, "utterances": [t for _, _, t in rows], "step_round": step, "expected": expd, "got": got, "ok": got == expd,
                       "judgment": {k: f.get(k) for k in ("category", "item", "direction", "scope", "validity", "origin_class", "relation", "quantity", "basis", "spans", "reason", "withdrawn")}, "notes": f.get("notes"), "conflicts": f.get("conflicts")})
        crit["重点の対照 21 件が期待どおり"] = len(fr) == 21 and all(x["ok"] for x in fr)
        wr = []
        for cid, text, expd in WISH_CONTROLS:
            w = EV18.wishes_of(text)
            got = None if not w else {k: w[0].get(k) for k in expd} if expd else w[0]
            wr.append({"id": cid, "text": text, "expected": expd, "got": got, "ok": got == expd})
        crit["希望の語の対照 5 件が期待どおり"] = all(x["ok"] for x in wr)
        fr2 = []
        for cid, rows, step, expd in FOCUS_CONTROLS_POSTHOC:
            f = EV18.focus_public18(_U(*rows), "X", step)
            got = {k: f.get(k) for k in expd}
            fr2.append({"id": cid, "utterances": [t for _, _, t in rows], "step_round": step, "expected": expd, "got": got, "ok": got == expd, "reason": f.get("reason")})
        out["focus_controls_posthoc"] = {"rows": fr2, "n_ok": sum(1 for x in fr2 if x["ok"]), "note": "PH18-3: v13 H2-7 への最初の適用を見た後に足した規則（本人の木の希望が 1 つだけなら『木』をそれと読む）の対照。事前の 21 件には数えない"}
        # --- 結果の区分の対照
        Ms, ocs = outcome_controls(EV18)
        orow, steps = [], []
        for cid, conds_, base, nxt, cands, foc, ci, expd in ocs:
            e = EV18.evaluate_step18(Ms, conds_, base, nxt, cands, foc, ci)
            steps.append(e)
            r = e["public"]["X"]
            orow.append({"id": cid, "expected": expd, "outcome": r["outcome"], "ok": r["outcome"] == expd, "focus": r.get("focus"), "focus_change": r.get("focus_change"), "n_opportunity_common": r.get("n_opportunity_common"),
                         "n_others_satisfied_at_base": r.get("n_others_satisfied_at_base"), "others_lost": r.get("others_lost"), "others_unmeasurable_next": r.get("others_unmeasurable_next"), "both_conditions_met": r.get("both_conditions_met")})
        by_o = {x["id"]: x for x in orow}
        crit["結果の区分の対照 18 件が期待どおり"] = len(orow) == 18 and all(x["ok"] for x in orow) and by_o["O18"]["both_conditions_met"] is True and by_o["O01"]["both_conditions_met"] is True and by_o["O02"]["both_conditions_met"] is False
        den = EV18.denominators18(steps, persons=("X",))            # 対照は X の重点だけを置く（PH18-3: 最初の実行は Y の未実行の行も数えていた）
        out["outcome_denominators"] = {k: v for k, v in den.items() if k != "rows"}
        crit["分母の集計で、他者の既充足 0 件・測定不能が維持成功（own_improved_others_kept）に入らない"] = den["own_improved_others_kept"] == sum(1 for x in orow if x["outcome"] == "own_improved_others_kept") == 2 \
            and den["own_improved_others_zero"] == 2 and den["own_improved_others_unmeasurable"] == 1 and den["planned"] == 18 and den["excluded"] == 5
        sig_e, sig_f = list(inspect.signature(EV18.evaluate_step18).parameters), list(inspect.signature(EV18.focus_public18).parameters)
        banned = ("method", "mode", "weights", "records", "store", "support", "pms")
        out["signatures"] = {"evaluate_step18": sig_e, "focus_public18": sig_f}
        crit["evaluate_step18・focus_public18 の引数に方式の名前・支援側の記録・重みがない"] = not any(b in x for x in sig_e + sig_f for b in banned)
        inv = []
        for cid, conds_, base, nxt, cands, foc, ci, expd in ocs[:6]:
            res = {m: json.dumps(EV18.evaluate_step18(Ms, conds_, base, dict(nxt, method_label=m), cands, foc, ci), ensure_ascii=False, sort_keys=True, default=str) for m in ("FH", "A", "B")}
            inv.append(len(set(res.values())) == 1)
        crit["同じ入力に方式の札（FH・A・B）を替えて当てた結果が同じ"] = all(inv)
        # --- v13 H2-7 への適用（B と模擬 FH に同じ処理・同じ共通の候補）
        props, conds, spec, sc, scopes, states, utts = K14.h7_inputs()
        Mz = EV14.Measurer(sc, scopes, V.surface_model(sc))
        h7, st_b, st_f = [], [], []
        for k, p_ in enumerate(props):
            base_id, cands, stat = K14.regen_candidates(sc, props, states, k)
            base_st = SW.State.from_json(states[base_id])
            cstates = [c["state"] for c in cands]
            seen = [x for x in utts if int(x["round"][5:]) <= k]
            foc18 = {q: EV18.focus_public18(utts, q, k) for q in ("X", "Y")}
            foc14 = {q: EV14.focus_public14(utts, q, k) for q in ("X", "Y")}
            fh_res, fh_ops = K14.fh_next(sc, base_st, base_id, seen, k)
            eb = EV18.evaluate_step18(Mz, conds, base_st, {"kind": "proposed", "state": states[p_["proposal_id"]]}, cstates, foc18, {"truncated": False, "shortage": False})
            ef = EV18.evaluate_step18(Mz, conds, base_st, fh_res, cstates, foc18, {"truncated": False, "shortage": False})
            st_b.append(eb)
            st_f.append(ef)
            h7.append({"round": k, "base": base_id, "n_common_candidates": len(cstates), "focus18": {q: {kk: foc18[q].get(kk) for kk in ("category", "item", "direction", "scope", "validity", "origin_class", "relation", "basis", "reason")} for q in foc18},
                       "focus14": {q: {kk: foc14[q].get(kk) for kk in ("category", "item", "scope", "persistence", "basis")} for q in foc14}, "FH_kind": fh_res["kind"],
                       "B": {q: {kk: eb["public"][q].get(kk) for kk in ("outcome", "focus_change", "n_opportunity_common", "n_joint_common", "n_others_satisfied_at_base", "others_lost", "both_conditions_met")} for q in eb["public"]},
                       "FH": {q: {kk: ef["public"][q].get(kk) for kk in ("outcome", "focus_change", "n_opportunity_common", "n_joint_common", "n_others_satisfied_at_base", "others_lost", "both_conditions_met")} for q in ef["public"]}})
        d_b, d_f = EV18.denominators18(st_b), EV18.denominators18(st_f)
        s14 = V.load(RUN14 / "evaluator_only/v13_reeval/h7_reeval.json")["results"]["stages"]["S3_public_focus"]
        out["h7_reapply"] = {"per_round": h7, "denominators18": {"B": {k: v for k, v in d_b.items() if k != "rows"}, "FH": {k: v for k, v in d_f.items() if k != "rows"}},
                             "v14_S3": {m: {k: s14[m].get(k) for k in ("planned", "excluded", "evaluable", "no_room_like", "with_opportunity", "focus_improved", "joint_selected")} for m in ("B", "FH")},
                             "focus_same_as_v14": [{q: (r["focus18"][q]["item"], r["focus14"][q]["item"]) for q in ("X", "Y")} for r in h7],
                             "note": "v14 は方式の候補集合（B）と共通の列挙（FH）で機会を数えた。v18 は両方に同じ共通の候補を使う。v14 の値は変えていない。人工の 2 人の開発例 1 対話で、方式の優劣の比較ではない"}
        crit["v13 H2-7 に B と模擬 FH の両方で同じ処理を当て、区分と分母を出す（v14 の S3 との差を記録）"] = d_b["planned"] == d_f["planned"] == 6
        out.update(focus_controls=fr, wish_controls=wr, outcome_controls=orow)
        u.save_eval("focus/f3_focus_detail.json", M.head("V18-3c", "focus_and_outcome_detail（評価側の条件・独立判定を含む）", files=FILES_EV, results=out))
        pub = {"focus_controls": {"n": len(fr), "n_ok": sum(1 for x in fr if x["ok"]), "not_ok": [x["id"] for x in fr if not x["ok"]], "by_category": dict(Counter(x["judgment"]["category"] for x in fr))},
               "wish_controls": {"n": len(wr), "n_ok": sum(1 for x in wr if x["ok"])}, "outcome_controls": {"n": len(orow), "n_ok": sum(1 for x in orow if x["ok"]), "by_outcome": dict(Counter(x["outcome"] for x in orow))},
               "outcome_denominators": out["outcome_denominators"], "signatures": out["signatures"],
               "h7_reapply": {"denominators18": {m: {k: out["h7_reapply"]["denominators18"][m][k] for k in ("planned", "excluded", "evaluable", "no_room_like", "with_opportunity", "own_improved", "own_improved_others_kept", "own_improved_others_zero", "by_outcome")}
                                               for m in ("B", "FH")}, "v14_S3": out["h7_reapply"]["v14_S3"], "note": out["h7_reapply"]["note"]},
               "limits": ["語の規則による判定で、言い換え・省略・複文には弱い（対照は AI が書いた 26 文）", "重点は『一番・特に』の表明か、2 項目だけの希望の中の継続の比較からだけ決める（それ以外は重点不明）",
                          "有効期間は『今回は』『今後も』などの語だけから読む"]}
        u.save("v3/v3c_focus.json", M.head("V18-3c", "focus_and_outcome（件数と区分。評価側の条件・独立判定の中身は評価側）", files=FILES_EV, results=pub, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1)))
        u.criteria = crit
        u.findings = [f"重点の対照 {pub['focus_controls']['n_ok']}/{len(fr)}・希望の語 {pub['wish_controls']['n_ok']}/{len(wr)}・結果の区分 {pub['outcome_controls']['n_ok']}/{len(orow)}",
                      f"H2-7: B 評価可能 {d_b['evaluable']}/{d_b['planned']}・FH {d_f['evaluable']}/{d_f['planned']}"]
        u.unverified = ["実対話の発話での重点の判定の妥当性（人の注釈との照合なし）", "A を含む実行の記録への適用は V18-4・V18-7 の偽通信の対話で行う"]
    M.show(crit)
    for x in fr:
        if not x["ok"]:
            print("NG", x["id"], x["expected"], x["got"], x["judgment"].get("reason"))
    for x in wr:
        if not x["ok"]:
            print("NG", x["id"], x["expected"], x["got"])
    for x in orow:
        if not x["ok"]:
            print("NG", x["id"], x["expected"], x["outcome"])
    print(json.dumps(pub["h7_reapply"], ensure_ascii=False)[:1500])
    print(json.dumps(out["h7_reapply"]["per_round"][0], ensure_ascii=False)[:1200])


COMMANDS["focus"] = cmd_focus


# ==================================================================================== V18-6 の評価側の部分: 班の資料（理想の説明）の一覧と、評価側の語の規則で読める項目
def group_materials_summary(measurer, st0):
    """班の資料（評価側と本人役だけが読む）から、出所の区別と、説明文に出る項目の数を出す。戻り値: (共通の記録に書ける数だけの表, 評価側の詳細, 資料の説明に AI 合成の記述があるか・画像が 7 件あるか)。
    説明文そのもの・概念の文は共通の記録に返さない。支援側の処理（候補生成・選択・送信本文）からは呼ばない。"""
    import re as _re
    from plaza_backend.consensus_w18 import evaluate18 as EV18
    gdir = ROOT / ("doc/ideal" + "_image/sakaiminami")
    readme = (gdir / "README.md").read_text(encoding="utf-8")
    pub, ev = {}, {}
    for g in range(1, 8):
        d = V.load(gdir / f"group{g}.json")
        sents = _re.split(r"[。\n]", d.get("description", ""))
        items = sorted({w["item"] for s_ in sents for w in EV18.wishes_of(s_ + "。")} | {t[0] for s_ in sents if (t := EV18.word_target(s_))})
        meas = [i for i in items if measurer.value(st0, i, None) is not None]
        pub[f"group{g}"] = {"source": "実資料由来（ワークショップ資料）" if g <= 4 else "AI 合成案", "n_items_by_word_rule": len(items), "n_items_measurable_in_E13": len(meas)}
        ev[f"group{g}"] = {"concept": d.get("concept"), "items_by_word_rule": items, "not_measurable": [i for i in items if i not in meas]}
    ok = ("AI" in readme or "合成" in readme) and all((gdir / f"group{g}.png").exists() for g in range(1, 8))
    return pub, ev, ok
