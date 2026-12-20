"""pw-dev-v13（前半）: 追加物体・候補生成・照合の作業単位（新規の研究 API は使わない。送信 0 回）。枠組みは spatial_step2_pw_v13.py と同じ。

  f_roof        … H1-F: 仮設屋根（被覆・支柱・規則）と、参照実装・高速版・評価器・FH 形式の検証の判定の一致
  g_stage       … H1-G: ステージと中央の利用空間（向き・分断・占有）
  h_setup       … H1-H: イベント時の設置可能空間（同じ面積でも収まる／収まらない）
  i_compute     … H1-I: 候補生成の記録（操作数・組合せ・除外・候補数・時間・メモリ）と、CS0・CS1 の共通候補の一致
  j_roof_social … H1-J: 屋根と交流の場（一巡で作れる配置と複数巡で到達できる配置、別の場所での成立と同じ場所での成立）
  u10・manifest … 情報境界の検査、開始時の記録との照合
"""
import ast
import copy
import itertools
import json
import math
import resource
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v13 as V  # noqa: E402

sys.argv = _ARGV
R, R13, G13, P13, M13, F13 = V.R, V.R13, V.G13, V.P13, V.M13, V.F13
SW, CA, B, E11, O12, G = V.SW, V.CA, V.B, V.E11, V.O12, V.G
env13, step, add, move, remove, variant, head, show, Unit, fixed_scopes, surface_model, base_spec = V.env13, V.step, V.add, V.move, V.remove, V.variant, V.head, V.show, V.Unit, V.fixed_scopes, V.surface_model, V.base_spec
FILES = (V.__file__, __file__)
IMPL = "python-backend/plaza_backend/consensus_w13/"


def put(st, objs):
    """人工の配置（置き場を通さずに物体を足した写し）。測定と幾何の判定の対照にだけ使う。"""
    return SW.State(list(st.objects.values()) + [dict(o) for o in objs], list(st.regions.values()))


def keys(d, ks):
    return {k: d[k] for k in ks}


# ==================================================================================== H1-F: 仮設屋根
RK = ("roof_count", "roof_cover_m2", "covered_seats", "covered_tables", "social_spots", "covered_social_spots")


def f_contrasts():
    spec, _, sc = env13("E13_base")
    ref = G13.RefScene13(spec)
    st0 = sc.initial_state()
    out, crit = {}, {}
    under = step(sc, st0, [add("VG_g3_1_185"), add("RF_VG_g3_1_185", "roof")])
    apart = step(sc, st0, [add("VG_g3_1_185"), add("RF_G036", "roof")])
    mu, ma = M13.roof_measures(sc, under), M13.roof_measures(sc, apart)
    fu, fa = sc.features(under), sc.features(apart)
    out["under"] = {"ops": "ベンチ VG_g3_1_185 ＋ 屋根 RF_VG_g3_1_185（同じ中心）", "measures": keys(mu, RK), "seats": fu["seats"], "covered": mu["_covered"]}
    out["apart"] = {"ops": "ベンチ VG_g3_1_185 ＋ 屋根 RF_G036（別の場所）", "measures": keys(ma, RK), "seats": fa["seats"], "covered": ma["_covered"]}
    crit["屋根の下に利用可能席がある（被覆 3 席）／屋根と席が別の場所（屋根 1・席 3・被覆 0 席）を区別"] = mu["covered_seats"] == 3 and mu["roof_count"] == 1 and ma["covered_seats"] == 0 and ma["roof_count"] == 1 and fu["seats"] == fa["seats"] == 3
    removed = step(sc, under, [remove("roof#1")])
    mr = M13.roof_measures(sc, removed)
    out["removed"] = {"ops": "屋根を撤去", "measures": keys(mr, RK), "seats": sc.features(removed)["seats"]}
    crit["屋根を撤去した後は被覆 0（席はそのまま）"] = mr["covered_seats"] == 0 and mr["roof_count"] == 0 and mr["roof_cover_m2"] == 0 and out["removed"]["seats"] == 3
    # 支柱がベンチの正面を塞ぐ（人工の配置）: 屋根 (17.5, 22.5) の北東の支柱 (19.75, 24.75) が、ベンチ (18.9, 24.05) の正面の余地に入る
    post = put(step(sc, st0, [add("RF_G036", "roof")]), [{"id": "bench#A", "type": "bench", "x": 18.9, "z": 24.05, "yaw_deg": 0.0, "slot": None}])
    ck = sc.object_checks(post)["bench#A"]
    mp = M13.roof_measures(sc, post)
    out["post_blocks_front"] = {"placement": "人工（置き場を通さない）", "bench_reasons": ck["reasons"], "measures": keys(mp, RK), "covered": mp["_covered"], "violations": sc.geometry_violations(post)}
    crit["支柱がベンチの正面を塞ぐと利用不可になり、被覆の席に数えない（被覆はされている）"] = ck["reasons"] == ["front_blocked_by:roof#1"] and mp["covered_seats"] == 0 and mp["_covered"]["benches_covered_but_unavailable"] == ["bench#A"] and not sc.geometry_violations(post)
    hit = put(step(sc, st0, [add("RF_G036", "roof")]), [{"id": "bench#A", "type": "bench", "x": 19.0, "z": 24.6, "yaw_deg": 0.0, "slot": None}])
    out["post_overlaps_bench"] = {"placement": "人工", "violations": sc.geometry_violations(hit)}
    crit["支柱とベンチの外形が重なると違反（overlap）"] = [v["kind"] for v in sc.geometry_violations(hit)] == ["overlap"]
    # 部分的な被覆は数えない（H1-B の人工の環境と同じ配置: 屋根 (27.5, 17.5) とベンチ (27, 15)）
    part = put(st0, [{"id": "roof#A", "type": "roof", "x": 27.5, "z": 17.5, "yaw_deg": 0.0, "slot": None}, {"id": "bench#A", "type": "bench", "x": 27.0, "z": 15.0, "yaw_deg": 270.0, "slot": None}])
    out["partial"] = {"placement": "人工", "measures": keys(M13.roof_measures(sc, part), RK)}
    crit["外形の一部だけが被覆の中のベンチは数えない"] = out["partial"]["measures"]["covered_seats"] == 0
    # 規則
    rules = {}
    r = P13.apply13(sc, st0, [add("RF_VG_g3_1_185", "roof"), add("RF_G012", "roof")])
    rules["roof_overlap_roof"] = {"ops": "屋根 RF_VG_g3_1_185 (21, 9)＋屋根 RF_G012 (17.5, 7.5)", "ok": r["ok"], "kinds": sorted({v["kind"] for v in r["detail"]}) if r["stage"] == "geometry" else r["detail"]}
    r2 = P13.apply13(sc, st0, [add("RF_G028", "roof"), add("RF_G029", "roof")])
    rules["roofs_touching_edges"] = {"ops": "隣り合う格子の屋根 RF_G028・RF_G029（縁で接する）", "ok": r2["ok"]}
    r3 = P13.apply13(sc, step(sc, st0, [variant("R_lawn_c", "small")]), [add("RF_G036", "roof")])
    rules["roof_on_lawn"] = {"ops": "芝生 small の上の屋根", "ok": r3["ok"], "kinds": sorted({v["kind"] for v in r3["detail"]}) if r3["stage"] == "geometry" else r3["detail"]}
    near_pt = min((s for s in spec["slots"] if s.get("for_type") == "tree"), key=lambda s: min(math.hypot(s["x"] - q["x"], s["z"] - q["z"]) for q in spec["slots"] if q.get("for_type") == "roof"))
    near_rf = min((q for q in spec["slots"] if q.get("for_type") == "roof"), key=lambda q: math.hypot(near_pt["x"] - q["x"], near_pt["z"] - q["z"]))
    r4 = P13.apply13(sc, st0, [add(near_pt["id"], "tree"), add(near_rf["id"], "roof")])
    rules["roof_over_planted_tree"] = {"ops": f"新植 {near_pt['id']}＋屋根 {near_rf['id']}（{round(math.hypot(near_pt['x'] - near_rf['x'], near_pt['z'] - near_rf['z']), 2)} m）", "ok": r4["ok"], "kinds": sorted({v["kind"] for v in r4["detail"]}) if r4["stage"] == "geometry" else r4["detail"]}
    ex_tree = put(st0, [{"id": "roof#A", "type": "roof", "x": 5.0, "z": 22.43, "yaw_deg": 0.0, "slot": None}])
    rules["roof_over_existing_tree"] = {"placement": "人工（置き場は静的な検査で除かれている）", "kinds": sorted({v["kind"] for v in sc.geometry_violations(ex_tree)})}
    r5 = P13.apply13(sc, st0, [add("ST_N04_in", "stage"), add("RF_G052", "roof")])
    rules["roof_over_stage"] = {"ops": "ステージ ST_N04_in＋屋根 RF_G052（被覆がステージにかかる）", "ok": r5["ok"], "kinds": sorted({v["kind"] for v in r5["detail"]}) if r5["stage"] == "geometry" else r5["detail"]}
    out["rules"] = rules
    crit["屋根どうしの重なり・芝生の上・新植の木・既存木・ステージの上を、それぞれの違反として返す。縁で接するだけの屋根は可"] = (
        rules["roof_overlap_roof"]["kinds"] == ["roof_overlap_roof"] and rules["roofs_touching_edges"]["ok"] and rules["roof_on_lawn"]["kinds"] == ["roof_on_lawn"] and "roof_over_tree" in rules["roof_over_planted_tree"]["kinds"]
        and "roof_over_tree" in rules["roof_over_existing_tree"]["kinds"] and "roof_over_disallowed" in rules["roof_over_stage"]["kinds"])
    # 重複の計上: 違反の配置（屋根 2 基が重なり、同じベンチにかかる）でも、席は一度、面積は和集合
    dbl = put(step(sc, st0, [add("VG_g3_1_185")]), [{"id": "roof#A", "type": "roof", "x": 21.0, "z": 9.0, "yaw_deg": 0.0, "slot": None}, {"id": "roof#B", "type": "roof", "x": 21.5, "z": 9.5, "yaw_deg": 0.0, "slot": None}])
    md = M13.roof_measures(sc, dbl)
    out["double"] = {"placement": "人工（重なる屋根 2 基。違反の配置）", "measures": keys(md, RK), "violations": sorted({v["kind"] for v in sc.geometry_violations(dbl)})}
    crit["複数の屋根が同じ席にかかっても席は一度だけ数え、面積は和集合"] = md["covered_seats"] == 3 and md["roof_count"] == 2 and md["roof_cover_m2"] < 50.0
    # 支柱の障害物としての扱い
    ev0, ev1 = sc.features(st0)["event_area"], sc.features(step(sc, st0, [add("RF_G036", "roof")]))["event_area"]
    rt0, rt1 = M13.routes13(sc, st0), M13.routes13(sc, step(sc, st0, [add("RF_G036", "roof")]))
    out["occupancy"] = {"event_area_before": ev0, "event_area_with_roof": ev1, "connect_before": rt0["connect"]["n_connected"], "connect_with_roof": rt1["connect"]["n_connected"]}
    crit["屋根（支柱と余白）でイベントに使える面積が減る。出入口の接続は記録する"] = ev1 < ev0
    scoped = M13.roof_measures(sc, under, fixed_scopes(), {"kind": "geographic", "label": "南"}), M13.roof_measures(sc, under, fixed_scopes(), {"kind": "geographic", "label": "北"})
    out["scoped"] = {"南": keys(scoped[0], RK), "北": keys(scoped[1], RK)}
    crit["範囲つき: 南の屋根・被覆の席は南で数え、北では 0"] = scoped[0]["covered_seats"] == 3 and scoped[1]["covered_seats"] == 0 and scoped[1]["roof_count"] == 0
    states = {"under": under, "apart": apart, "post": post, "hit": hit, "part": part, "ex_tree": ex_tree, "dbl": dbl}
    crit["対照の 7 配置で、参照実装と高速版の判定が一致"] = all(not G13.compare(ref, sc, s) for s in states.values())
    return out, crit


def _consistency_task(args):
    """列挙の全ての組合せ（幾何で無効なものを含む）で、参照実装・高速版・評価器・FH 形式の検証の判定を照合する。"""
    profile, mid_ops, part, nparts = args
    spec, _, sc = env13(profile)
    ref = G13.RefScene13(spec)
    st0 = sc.initial_state()
    for i in range(0, len(mid_ops), 2):
        st0 = step(sc, st0, mid_ops[i:i + 2])
    singles = P13.single_ops13(sc, st0)
    ev = M13.Evaluator13(None, sc, None, scopes=fixed_scopes())
    led = P13.IdLedger.from_history(spec, [st0])
    n = {"combos": 0, "permission_ok": 0, "geometry_ok": 0, "mismatch_ref_fast": 0, "mismatch_fh": 0, "mismatch_evaluator": 0, "with_roof": 0, "covered_seats_positive": 0}
    bad = []
    k = -1
    for m in range(0, 3):
        for combo in itertools.combinations(singles, m):
            k += 1
            if k % nparts != part:
                continue
            n["combos"] += 1
            r = P13.apply13(sc, st0, list(combo), ledger=led, check_geometry=False)
            if not r["ok"]:
                continue
            n["permission_ok"] += 1
            st = r["state"]
            d = G13.compare(ref, sc, st)
            if d:
                n["mismatch_ref_fast"] += 1
                if len(bad) < 5:
                    bad.append({"ops": r["ops"], "diff": d})
            vref = ref.geometry_violations(st)
            fh_ops = [{kk: o[kk] for kk in ("op", "type", "id", "slot", "variant") if kk in o and not (o["op"] == "add_object" and kk == "id")} for o in r["ops"]]
            fh = F13.validate_fh_ops(sc, st0, fh_ops, ledger=led)
            if fh["ok"] != (not vref) or (not fh["ok"] and B.canonical(fh["detail"]) != B.canonical(vref)):
                n["mismatch_fh"] += 1
            if not vref:
                n["geometry_ok"] += 1
                has_roof = any(o["type"] == "roof" for o in st.objects.values())
                n["with_roof"] += int(has_roof)
                if has_roof or any(o["type"] in ("table", "stage") for o in st.objects.values()):
                    cand = {"cand_id": f"X{k}", "state": st.to_json(), "physical_key": CA.physical_key(st), "identity_key": P13.identity13(sc, st), "env_key": ev.env_key}
                    mref = M13.roof_measures(ref, st)
                    sref = M13.stage_measures(ref, st)
                    vals = {it: ev.value(cand, it) for it in ("roof_count", "roof_cover_m2", "covered_seats", "covered_tables", "covered_social_spots", "stage_count", "stage_center_link")}
                    want = {**{it: float(mref[it]) for it in ("roof_count", "roof_cover_m2", "covered_seats", "covered_tables", "covered_social_spots")}, **{it: float(sref[it]) for it in ("stage_count", "stage_center_link")}}
                    if vals != want:
                        n["mismatch_evaluator"] += 1
                    n["covered_seats_positive"] += int(mref["covered_seats"] > 0)
    return n, bad


def cmd_f_roof(a):
    from multiprocessing import Pool
    with Unit("H1-F_roof", files=FILES, impl_files=[IMPL + "geometry13.py", IMPL + "measures13.py", IMPL + "registry13.py"], implemented="屋根の部品（被覆と四隅の支柱）、参照実装 RefScene13 と高速版 Scene13、屋根の規則、cover_map・cover_mask、roof_measures、屋根の置き場") as u:
        t0 = time.time()
        parts, crit = f_contrasts()
        mid_ops = [variant("R_lawn_c", "small"), add("VG_g3_1_185"), add("RF_VG_g3_1_185", "roof"), add("TB_K_T1", "table")]
        tasks = [("E13_base", [], i, a.procs) for i in range(a.procs)] + [("E13_base", mid_ops, i, a.procs) for i in range(a.procs)]
        with Pool(a.procs) as pool:
            res = pool.map(_consistency_task, tasks, chunksize=1)
        tot = {}
        for name, rs in (("初期配置", res[:a.procs]), ("途中状態（芝生 small・ベンチ・屋根・机）", res[a.procs:])):
            n = {k: sum(r[0][k] for r in rs) for k in rs[0][0]}
            n["examples_of_mismatch"] = [x for r in rs for x in r[1]][:5]
            tot[name] = n
        parts["consistency"] = tot
        crit["通常の幾何処理（参照実装）と高速処理の判定（違反・利用可能性・被覆・障害物の面）が、列挙の全ての組合せで一致"] = all(v["mismatch_ref_fast"] == 0 and v["permission_ok"] > 0 for v in tot.values())
        crit["FH 形式の編集の検証（高速版）の可否と違反が、参照実装の違反と全件一致"] = all(v["mismatch_fh"] == 0 for v in tot.values())
        crit["候補評価（評価器）の屋根・ステージの値が、参照実装の測定と全件一致"] = all(v["mismatch_evaluator"] == 0 for v in tot.values())
        spec, meta, sc = env13("E13_base")
        out = head("H1-F", "artificial", FILES, settings=R13.SET13["roof"], roof_slots=meta["roof"], contrasts=parts, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                   limits=["日射・実際の木陰・温熱環境・構造安全・設営の可否は見ない", "被覆は外形の全体が一つの屋根の中にある時だけ（隣り合う二つの屋根にまたがるベンチは数えない）", "屋根の置き場は 5 m の格子と、木から離れたベンチの置き場の中心だけ"])
        u.save("roof/f_roof.json", out)
        u.criteria = crit
        u.findings = [f"屋根の置き場は E13_base で {meta['roof']['n']}（{meta['roof']['by_family']}）。机の置き場 11 か所を中心とする屋根は、木から 2 m・除外用途の静的な検査で全て除かれた",
                      "列挙の全ての組合せ（初期配置 " + str(tot["初期配置"]["combos"]) + "、途中状態 " + str(tot["途中状態（芝生 small・ベンチ・屋根・机）"]["combos"]) + "）で、参照実装・高速版・評価器・FH 形式の検証の判定が一致"]
        u.unverified = ["屋根の寸法・木からの離れ 2 m・被覆の規則（全体が入る時だけ）の感度", "対話処理での屋根の希望の記録と選択（後半）"]
        u.handoff = ["屋根の下の席は covered_seats、屋根の数は roof_count。屋根があるだけでは covered_seats は増えない", "屋根は芝生の上に置けないので、芝生の形の切替と屋根の追加が競合する（配置ごとの違反 roof_on_lawn）"]
    show(crit)
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "examples_of_mismatch"} for k, v in tot.items()}, ensure_ascii=False))


# ==================================================================================== H1-G: ステージ
SK = ("stage_count", "stage_center_link", "stage_front_ratio", "central_use_m2", "center_usable")


def cmd_g_stage(a):
    with Unit("H1-G_stage", files=FILES, impl_files=[IMPL + "measures13.py", IMPL + "registry13.py", IMPL + "geometry13.py"], implemented="ステージ（向きつきの矩形）、置き場（固定の『中央』の各辺の外側、中央向き・外向き）、central_use_space、stage_measures、規則 stage_on_lawn") as u:
        spec, meta, sc = env13("E13_base")
        st0 = sc.initial_state()
        sm = surface_model(sc)
        f0, rt0 = sc.features(st0), M13.routes13(sc, st0)
        rows = []
        for s in [x for x in spec["slots"] if x.get("for_type") == "stage"]:
            st = step(sc, st0, [add(s["id"], "stage")])
            m = M13.stage_measures(sc, st)
            f, rt = sc.features(st), M13.routes13(sc, st)
            rows.append({"slot": s["id"], "side": s["side"], "family": s["family"], "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"], **keys(m, SK), "front_to_center_deg": m["_stages"][0]["front_to_center_deg"],
                         "event_area": f["event_area"], "event_area_delta": round(f["event_area"] - f0["event_area"], 2), "n_connected": rt["connect"]["n_connected"], "reach": rt["route_center_reach"],
                         "count_north": M13.stage_measures(sc, st, fixed_scopes(), {"kind": "geographic", "label": "北"})["stage_count"]})
        n_in, n_out = [r for r in rows if r["family"] == "stage_in"], [r for r in rows if r["family"] == "stage_out"]
        crit = {"北側にあるだけ（外向き）と、正面から中央の利用空間につながる（中央向き）を区別": all(r["stage_center_link"] == 0 for r in n_out) and any(r["stage_center_link"] == 1 for r in n_in)
                and all(r["count_north"] == 1 for r in rows if r["side"] == "N") and all(r["stage_count"] == 1 for r in rows),
                "同じ位置・外形でも、向きで判定が変わる（北の 2 か所）": all(next(q for q in rows if q["slot"] == r["slot"].replace("_in", "_out"))["stage_center_link"] == 0 and r["stage_center_link"] == 1 for r in n_in if r["side"] == "N"),
                "占有でイベントに使える面積が減る（全ての置き場）": all(r["event_area_delta"] < 0 for r in rows)}
        # 正面と中央の間の分断（人工の配置: 正面にベンチ 4 台を横一列）
        nst = step(sc, st0, [add("ST_N04_in", "stage")])
        wall = put(nst, [{"id": f"bench#W{i}", "type": "bench", "x": 17.0 + 2.0 * i, "z": 33.0, "yaw_deg": 0.0, "slot": None} for i in range(4)])
        mw = M13.stage_measures(sc, wall)
        # 中央のセルが使えない（人工の配置: 敷地の中心にベンチ）
        cen = put(nst, [{"id": "bench#C", "type": "bench", "x": sc.W / 2, "z": sc.H / 2, "yaw_deg": 0.0, "slot": None}])
        mc = M13.central_use_space(sc, cen)
        ms = M13.stage_measures(sc, cen)
        # 芝生は中央の利用空間に含む（イベントに使える面）。ステージは芝生の上に置けない
        lawn = step(sc, nst, [variant("R_lawn_c", "large")])
        ml = M13.stage_measures(sc, lawn)
        e11 = E11.center_space(sc, st0)["area_m2"], E11.center_space(sc, nst)["area_m2"], E11.center_space(sc, lawn)["area_m2"]
        own = M13.central_use_space(sc, st0)["area_m2"], M13.central_use_space(sc, nst)["area_m2"], M13.central_use_space(sc, lawn)["area_m2"]
        r_lawn = P13.apply13(sc, step(sc, st0, [variant("R_lawn_c", "large")]), [add("ST_N04_in", "stage")])
        gl = [x for x in E11.lawn_variants(E11.PublicEnv11(base_spec(), R.env()["settings"], name="R2"))[0]["R_lawn_c"].items()]
        parts = {"slots": rows, "baseline": {"event_area": f0["event_area"], "n_connected": rt0["connect"]["n_connected"], "central_use_m2": own[0]},
                 "wall": {"placement": "人工（ステージ ST_N04_in の正面 1.5 m にベンチ 4 台を横一列）", **keys(mw, SK)}, "center_blocked": {"placement": "人工（敷地の中心にベンチ 1 台）", "central_use": {k: v for k, v in mc.items() if k != "_mask"}, **keys(ms, SK)},
                 "with_large_lawn": {"ops": "芝生を最大の形に", **keys(ml, SK)}, "central_use_vs_v11_center_space": {"v13": own, "v11": e11}, "stage_slot_vs_base_lawns": {"ok": r_lawn["ok"]}}
        crit["正面と中央の間を障害物で分断すると、つながらない（ステージの数は 1 のまま）"] = mw["stage_center_link"] == 0 and mw["stage_count"] == 1 and mw["central_use_m2"] > 0
        crit["中央のセルが使えない時は、中央の利用空間は空で理由を返す（つながらない）"] = mc["center_usable"] is False and mc["area_m2"] == 0.0 and bool(mc.get("reason")) and ms["stage_center_link"] == 0
        crit["芝生は中央の利用空間に含まれる（芝生が最大の形でも、中央向きのステージはつながる）"] = ml["stage_center_link"] == 1
        crit["中央の利用空間の面積が、v11 の center_space と同じ値（3 配置）"] = own == e11
        crit["ステージの置き場は固定の『中央』の外なので、基準の芝生の形とは重ならない"] = r_lawn["ok"]
        # CS1 の芝生の形（中央の矩形の中）とも重ならないこと、規則 stage_on_lawn は人工の配置で確かめる
        on_lawn = put(step(sc, st0, [variant("R_lawn_c", "large")]), [{"id": "stage#A", "type": "stage", "x": 20.0, "z": 30.0, "yaw_deg": 180.0, "slot": None}])
        parts["stage_on_lawn"] = {"placement": "人工（芝生の上のステージ）", "violations": sorted({v["kind"] for v in sc.geometry_violations(on_lawn)})}
        crit["芝生の上のステージは違反（stage_on_lawn）"] = parts["stage_on_lawn"]["violations"] == ["stage_on_lawn"]
        out = head("H1-G", "artificial", FILES, settings=R13.SET13["stage"], stage_slots=meta["stage"], criteria=crit, all_criteria_met=all(crit.values()), **parts,
                   definition={"central_use_space": "イベントに使える面（障害物と余白を除く）に幅 6 m の正方形の開口を通した後の、敷地の中心のセルを含む連結成分", "link": "正面の帯（幅 6 m、障害物の余白 0.5 m の外側から奥行き 2 m）のセルの 0.8 以上が中央の利用空間に入る"},
                   limits=["催事の運営・観客収容・音響・視線は見ない", "敷地の中心のセルに物体があると、中央の利用空間は空になる（v11 の center_space と同じ性質。定義の弱点として引き継ぐ）", "置き場は各辺 1〜3 か所で、向きは中央向きと外向きだけ"])
        u.save("stage/g_stage.json", out)
        u.criteria = crit
        u.findings = [f"ステージの置き場 {len(rows)}（辺ごと {meta['stage']['by_side']}）。中央向き {len(n_in)} のうち正面から中央につながるのは {sum(r['stage_center_link'] for r in n_in)}、外向き {len(n_out)} は全てつながらない",
                      f"ステージ 1 基でイベントに使える面積は {min(r['event_area_delta'] for r in rows)}〜{max(r['event_area_delta'] for r in rows)} m² 変わる", "敷地の中心にベンチ 1 台があるだけで中央の利用空間は空になる（定義の弱点）"]
        u.unverified = ["正面の帯の奥行き 2 m・比 0.8・開口 6 m の感度", "『一体的に利用』の発話を stage_center_link に対応させる解釈（後半）"]
        u.handoff = ["北側にあるかは stage_count@北、中央と一体かは stage_center_link（別の項目）", "中央の利用空間が空（center_usable=False）の時は『判定不能』ではなく『つながらない』と返す。後半で希望の充足に使う時は、この場合を別に表示する"]
    show(crit)
    for r in rows:
        print("  ", r["slot"], r["stage_center_link"], r["stage_front_ratio"], r["event_area_delta"], r["n_connected"])


# ==================================================================================== H1-H: 設置可能空間
def _mini_scene(free_rects):
    """人工の小さな場面（12 × 12 m）。free_rects 以外を『敷地の外』の領域で埋める。"""
    b = base_spec()
    W = H = 12.0
    regs = [{"id": "R_ground", "use": "paving", "labels": ["人工の地面"], "shape": {"type": "rect", "x0": 0, "z0": 0, "x1": W, "z1": H}}]
    cells = []
    xs = sorted({0.0, W} | {v for r in free_rects for v in (r[0], r[2])})
    zs = sorted({0.0, H} | {v for r in free_rects for v in (r[1], r[3])})
    k = 0
    for i in range(len(xs) - 1):
        for j in range(len(zs) - 1):
            cx, cz = (xs[i] + xs[i + 1]) / 2, (zs[j] + zs[j + 1]) / 2
            if not any(r[0] <= cx <= r[2] and r[1] <= cz <= r[3] for r in free_rects):
                k += 1
                regs.append({"id": f"R_out{k}", "use": "outside", "labels": ["人工の敷地の外"], "shape": {"type": "rect", "x0": xs[i], "z0": zs[j], "x1": xs[i + 1], "z1": zs[j + 1]}})
            cells.append((cx, cz))
    spec = {"scene_id": "artificial_mini", "site": {"width_m": W, "depth_m": H, "entries": [], "landmarks": []}, "initial": {"objects": [], "regions": regs}, "slots": [], "edit_permission": copy.deepcopy(b["edit_permission"]), "settings": copy.deepcopy(b["settings"])}
    return G13.Scene13(spec)


def cmd_h_setup(a):
    with Unit("H1-H_setup", files=FILES, impl_files=[IMPL + "measures13.py"], implemented="setup_measures（範囲の中に所定の寸法の矩形が収まるか。詰めた数・単純な空き面積）") as u:
        crit, parts = {}, {}
        # 同じ空き面積（27 m²）で、収まる／収まらない。障害物の余白は 0（物体がない）
        A = _mini_scene([(1.0, 1.0, 10.0, 4.0)])                       # 9 × 3 m
        Bn = _mini_scene([(1.0, 1.0, 11.0, 3.0), (1.0, 5.0, 4.5, 7.0)])   # 10 × 2 m ＋ 3.5 × 2 m（幅 2 m で 3 m 角が入らない）
        ma, mb = M13.setup_measures(A, A.initial_state()), M13.setup_measures(Bn, Bn.initial_state())
        parts["same_area"] = {"A（9 × 3 m の空き）": keys(ma, ("setup_units", "setup_fit", "setup_free_m2")), "B（幅 2 m の空き 2 つ）": keys(mb, ("setup_units", "setup_fit", "setup_free_m2")), "unit_m": ma["unit_m"]}
        crit["同じ空き面積 27 m² でも、3 × 3 m が収まる配置（3 区画）と収まらない配置（0）を区別"] = ma["setup_free_m2"] == mb["setup_free_m2"] == 27.0 and ma["setup_units"] == 3 and mb["setup_units"] == 0 and ma["setup_fit"] and not mb["setup_fit"]
        m26 = M13.setup_measures(A, A.initial_state(), unit_m=(2.0, 6.0))
        parts["rotation"] = {"unit_m": [2.0, 6.0], "A": keys(m26, ("setup_units", "setup_fit"))}
        crit["縦横の入替え: 2 × 6 m は、9 × 3 m の空きに横向きで 1 区画だけ収まる"] = m26["setup_units"] == 1
        spec, _, sc = env13("E13_base")
        st0 = sc.initial_state()
        sco = fixed_scopes()
        tab = {}
        for name, st in (("初期配置（芝生なし）", st0), ("芝生 mid", step(sc, st0, [variant("R_lawn_c", "mid")])), ("芝生 large", step(sc, st0, [variant("R_lawn_c", "large")])),
                         ("芝生 mid＋屋根＋ステージ", step(sc, step(sc, st0, [variant("R_lawn_c", "mid")]), [add("RF_G012", "roof"), add("ST_E04_in", "stage")]))):
            row = {}
            for lab in (None, "東", "西", "北", "南", "中央", "外周"):
                sc_ = None if lab is None else {"kind": "geographic", "label": lab}
                m1 = M13.setup_measures(sc, st, sco, sc_)
                m2 = M13.setup_measures(sc, st, sco, sc_, ground="any")
                row[lab or "全域"] = {"not_lawn": keys(m1, ("setup_units", "setup_free_m2")), "any": keys(m2, ("setup_units", "setup_free_m2"))}
            row["roof_count"] = M13.roof_measures(sc, st)["roof_count"]
            row["stage_count"] = M13.stage_measures(sc, st)["stage_count"]
            tab[name] = row
        parts["e13_base"] = tab
        crit["範囲で切った判定ができる（東・西・北・南・中央・外周）"] = all(tab["初期配置（芝生なし）"][k]["not_lawn"]["setup_units"] > 0 for k in ("東", "西", "北", "南", "中央"))
        crit["芝生を数えない設定では、芝生を広げると区画が減る。数える設定では変わらない"] = (tab["芝生 large"]["全域"]["not_lawn"]["setup_units"] < tab["初期配置（芝生なし）"]["全域"]["not_lawn"]["setup_units"]
                                                                and tab["芝生 large"]["全域"]["any"]["setup_units"] == tab["初期配置（芝生なし）"]["全域"]["any"]["setup_units"])
        crit["物体の設置（屋根・ステージの数）とは別の項目: 屋根とステージを置くと、その数は増え、設置可能な区画は減る"] = (tab["芝生 mid＋屋根＋ステージ"]["roof_count"] == 1 and tab["芝生 mid＋屋根＋ステージ"]["stage_count"] == 1
                                                                                and tab["芝生 mid＋屋根＋ステージ"]["全域"]["not_lawn"]["setup_units"] < tab["芝生 mid"]["全域"]["not_lawn"]["setup_units"])
        crit["外周の単純な空き面積は大きいが、区画の数は面積÷9 より少ない（面積だけで判断しない）"] = tab["初期配置（芝生なし）"]["外周"]["not_lawn"]["setup_units"] < tab["初期配置（芝生なし）"]["外周"]["not_lawn"]["setup_free_m2"] / 9.0
        out = head("H1-H", "artificial", FILES, settings=R13.SET13["setup"], criteria=crit, all_criteria_met=all(crit.values()), **parts,
                   limits=["テント・屋台・車両そのものの配置、運転・旋回、搬入の経路は見ない", "数は南西から順に詰めた時の数で、最大数の下限", "矩形は軸に平行（斜めの配置は見ない）"])
        u.save("setup/h_setup.json", out)
        u.criteria = crit
        u.findings = ["同じ空き面積でも、所定の寸法が収まるかで判定が分かれることを人工の場面で確かめた", f"E13_base の初期配置: 全域 {tab['初期配置（芝生なし）']['全域']['not_lawn']['setup_units']} 区画、東 {tab['初期配置（芝生なし）']['東']['not_lawn']['setup_units']}、外周 {tab['初期配置（芝生なし）']['外周']['not_lawn']['setup_units']}"]
        u.unverified = ["単位の寸法 3 × 3 m と尺度の上限 6 区画の妥当性", "『テントを置ける場所がほしい』の発話の範囲（東側・周辺など）と項目への対応（後半）"]
        u.handoff = ["設置可能空間は setup_units（範囲つき）。物体を実際に置く希望（屋根・ステージの数）とは別の項目", "芝生の上を数えるかは ground（既定は数えない）。設定は発話から決めず、環境の設定として固定する"]
    show(crit)
    print(json.dumps({k: {kk: (vv["not_lawn"]["setup_units"] if isinstance(vv, dict) else vv) for kk, vv in v.items()} for k, v in tab.items()}, ensure_ascii=False))


# ==================================================================================== H1-I: 候補生成と計算量
def _rss_mb():
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(r / (1024 * 1024) if sys.platform == "darwin" else r / 1024, 1)


def _enum_task(args):
    name, profile, ops, cs = args
    cs_extra = _cs1_extra() if cs else None
    spec, meta, sc = env13(profile, cs_extra=cs_extra, key=f"{profile}+cs1" if cs else None)
    st = sc.initial_state()
    for i in range(0, len(ops), 2):
        st = step(sc, st, ops[i:i + 2])
    rss0 = _rss_mb()
    t0 = time.time()
    cands, stat = P13.enumerate13(sc, st, "P_", "BASE")
    t_enum = time.time() - t0
    t1 = time.time()
    c2, _ = P13.enumerate13(sc, st, "P_", "BASE", with_features=False)
    t_nofeat = time.time() - t1
    ev = M13.Evaluator13(None, sc, surface_model(sc), scopes=fixed_scopes())
    sample = cands[::max(1, len(cands) // 200)][:200]
    tm = {}
    for src in ("tree", "roof", "stage", "setup", "route"):
        t2 = time.time()
        for c in sample:
            ev.group(c, src)
        tm[src] = round((time.time() - t2) / len(sample) * 1000, 2)
    return name, {"profile": profile, "cs": "CS1" if cs else "CS0", "base_state": ops, "env_key": meta["env_key"], "n_slots": meta["n_slots"], "stat": stat, "set_hash": CA.candidate_set_hash(cands), "elapsed_with_features_sec": round(t_enum, 2), "elapsed_without_features_sec": round(t_nofeat, 2),
                  "measure_ms_per_candidate": tm, "measure_sample_n": len(sample), "est_all_measures_sec": round(sum(tm.values()) * len(cands) / 1000, 1), "peak_rss_mb": _rss_mb(), "rss_before_mb": rss0,
                  "bytes_per_candidate_json": round(len(json.dumps(cands[:200], ensure_ascii=False, default=B._default)) / max(1, len(cands[:200])))}, cands


MID = [variant("R_lawn_c", "mid"), add("K_T1"), add("K_T10"), add("K_T17"), add("K_T24"), add("VG_g3_1_185")]


def _cs1_extra():
    """候補集合 CS1 の追加分（v11 の規則）: 芝生の形 46 と、人工の途中状態から作るベンチの置き場。基準の R2 の場面から作る。"""
    if "cs1" not in V._CACHE:
        env11 = E11.PublicEnv11(base_spec(), R.env()["settings"], name="R2")
        gen, gm = E11.lawn_variants(env11)
        sc0 = V.F7.FastEnvScene(base_spec())
        st = sc0.initial_state()
        st, _ = SW.apply_edits(sc0, st, [dict(variant("R_lawn_c", "mid"))] + [dict(add(s), id=f"bench#{i + 1}", x=V.slot_of(base_spec(), s)["x"], z=V.slot_of(base_spec(), s)["z"], yaw_deg=V.slot_of(base_spec(), s)["yaw_deg"]) for i, s in enumerate(("K_T1", "K_T10", "K_T17", "K_T24"))])
        slots, sm = E11.gen_slots(sc0, st)
        V._CACHE["cs1"] = {"variants": gen, "slots": slots, "_meta": {"lawn": {k: gm[k] for k in ("n_generated", "sizes_m", "anchors")}, "slots": {k: sm[k] for k in ("n_added", "by_family", "rejected_reasons")}}}
    return {k: v for k, v in V._CACHE["cs1"].items() if not k.startswith("_")}


def i_cs0_cs1(c0, c1):
    spec0, meta0, sc0 = env13("E13_base")
    extra = _cs1_extra()
    spec1, meta1, sc1 = env13("E13_base", cs_extra=extra, key="E13_base+cs1")
    sig = lambda c: tuple(sorted((o["op"], str(o.get("type") if o["op"] == "add_object" else o.get("id")), str(o.get("slot")), str(o.get("variant"))) for o in c["ops"]))  # noqa: E731  置き場 ID を含む（同じ位置で向きだけ違うステージの置き場を区別する）
    by0 = {sig(c): c for c in c0}
    by1 = {sig(c): c for c in c1}
    assert len(by0) == len(c0) and len(by1) == len(c1)
    common = sorted(set(by0) & set(by1))
    same_phys = sum(1 for k in common if by0[k]["physical_key"] == by1[k]["physical_key"])
    same_feat = sum(1 for k in common if B.canonical(by0[k]["features"]) == B.canonical(by1[k]["features"]))
    ev0 = M13.Evaluator13(None, sc0, surface_model(sc0), scopes=fixed_scopes())
    ev1 = M13.Evaluator13(None, sc1, surface_model(sc1), scopes=fixed_scopes())
    sample = common[::max(1, len(common) // 400)][:400]
    items = [k for k in M13.ITEMS13]
    n_same_meas = 0
    for k in sample:
        a, b = by0[k], by1[k]
        if all(ev0.value(a, it) == ev1.value(b, it) for it in items) and all(ev0.value(a, it, {"kind": "geographic", "label": "中央"}) == ev1.value(b, it, {"kind": "geographic", "label": "中央"}) for it in ("covered_seats", "seats_near_any_tree", "setup_units", "stage_count")):
            n_same_meas += 1
    slot_key = lambda sp, fams: [{k: x.get(k) for k in ("id", "x", "z", "yaw_deg", "for_type", "family")} for x in sp["slots"] if x.get("for_type") in fams or x.get("family") == "facing"]  # noqa: E731
    sj = lambda d: {k: {kk: vv for kk, vv in v.items() if kk in ("rect", "perimeter_m", "strict", "label")} for k, v in d.items()}  # noqa: E731
    g0, g1 = G.geo_scopes(sc0), G.geo_scopes(sc1)
    # v12 の build_e12 を、CS1 を重ねた R2 の spec に当てた時の置き場（v12 では置き場が候補集合に依存する）
    r2cs1 = copy.deepcopy(base_spec())
    for r in r2cs1["initial"]["regions"]:
        if r["id"] in extra["variants"]:
            r["variants"].update(copy.deepcopy(extra["variants"][r["id"]]))
    r2cs1["slots"] = r2cs1["slots"] + copy.deepcopy(extra["slots"])
    e12_0, m12_0 = O12.build_e12(base_spec())
    e12_1, m12_1 = O12.build_e12(r2cs1)
    ids = lambda sp, t: sorted(x["id"] for x in sp["slots"] if x.get("for_type") == t)  # noqa: E731
    v12diff = {t: {"cs0": len(ids(e12_0, t)), "cs1": len(ids(e12_1, t)), "only_cs1": len(set(ids(e12_1, t)) - set(ids(e12_0, t))), "only_cs0": len(set(ids(e12_0, t)) - set(ids(e12_1, t)))} for t in ("tree", "table")}
    out = {"cs1_added": V._CACHE["cs1"]["_meta"], "n_cs0": len(c0), "n_cs1": len(c1), "n_common": len(common), "n_only_cs0": len(set(by0) - set(by1)), "n_only_cs1": len(set(by1) - set(by0)),
           "common_same_physical_key": same_phys, "common_same_features": same_feat, "measure_sample_n": len(sample), "measure_sample_same": n_same_meas, "measure_items": items,
           "common_slots_equal（木・机・向かい合うベンチ・屋根・ステージ）": slot_key(spec0, ("tree", "table", "roof", "stage")) == slot_key(spec1, ("tree", "table", "roof", "stage")),
           "scopes_recomputed_from_cs_specs_equal_fixed": sj(g0) == sj(g1) == sj(fixed_scopes()), "env_key": {"cs0": meta0["env_key"], "cs1": meta1["env_key"]},
           "rules_equal": B.canonical(spec0["rules13"]) == B.canonical(spec1["rules13"]), "settings_equal": B.canonical(spec0["settings"]) == B.canonical(spec1["settings"]), "v12_build_e12_on_cs1_spec": v12diff}
    crit = {"CS0 の候補は全て CS1 にもある（CS1 は CS0 を含む）": out["n_only_cs0"] == 0 and len(common) == len(c0),
            "共通候補の物理配置の鍵と特徴量が全件一致": same_phys == len(common) and same_feat == len(common), "共通候補の測定値（v13 の全項目と範囲つきの 4 項目）が抽出した 400 件で一致": n_same_meas == len(sample),
            "共通の置き場（木・机・向かい合うベンチ・屋根・ステージ）・権限・幾何の設定が CS0 と CS1 で同じ": out["common_slots_equal（木・机・向かい合うベンチ・屋根・ステージ）"] and out["rules_equal"] and out["settings_equal"],
            "範囲（東西南北・中央・外周）が CS0・CS1 のどちらの spec から作っても固定の範囲と同じ": out["scopes_recomputed_from_cs_specs_equal_fixed"], "env_key は CS0 と CS1 で違う（候補・測定の取り違えを防ぐ）": meta0["env_key"] != meta1["env_key"]}
    return out, crit


def cmd_i_compute(a):
    from multiprocessing import Pool
    with Unit("H1-I_generation_compute", files=FILES, impl_files=[IMPL + "permissions13.py"], implemented="enumerate13 の記録（単独の操作数・組合せ・除外の内訳・候補数・物理配置数・打ち切り・時間）") as u:
        t0 = time.time()
        tasks = [("E13_base・初期配置", "E13_base", [], False), ("E13_base・途中状態", "E13_base", MID, False), ("E13_base＋CS1・途中状態", "E13_base", MID, True), ("E13_transplant・初期配置", "E13_transplant", [], False),
                 ("E12_compat・初期配置（v12 相当）", "E12_compat", [], False), ("E13_ct・初期配置（拡張）", "E13_ct", [], False)]
        with Pool(min(a.procs, len(tasks))) as pool:
            res = pool.map(_enum_task, tasks, chunksize=1)
        runs = {n: r for n, r, _ in res}
        cands = {n: c for n, _, c in res}
        cs, crit = i_cs0_cs1(cands["E13_base・途中状態"], cands["E13_base＋CS1・途中状態"])
        crit["全ての列挙が打ち切りなし（全列挙）"] = all(r["stat"]["truncated"] is None for r in runs.values())
        crit["組合せ数＝1＋単独の操作数＋その 2 件の組（型を限った編集なし）"] = all(r["stat"]["n_combinations"] == 1 + r["stat"]["n_single_ops"] + r["stat"]["n_single_ops"] * (r["stat"]["n_single_ops"] - 1) // 2 for r in runs.values())
        crit["候補数＝組合せ − 置き場・対象の衝突 − 権限外 − 重複 − 幾何違反"] = all(r["stat"]["n_valid"] == r["stat"]["n_combinations"] - sum(r["stat"]["excluded"].values()) for r in runs.values())
        table = {n: {"n_slots_total": sum(r["n_slots"].values()), "n_single_ops": r["stat"]["n_single_ops"], "n_combinations": r["stat"]["n_combinations"], "excluded": r["stat"]["excluded"], "n_valid": r["stat"]["n_valid"], "n_physical": r["stat"]["n_physical_layouts"],
                     "sec_with_features": r["elapsed_with_features_sec"], "sec_without_features": r["elapsed_without_features_sec"], "est_all_measures_sec": r["est_all_measures_sec"], "peak_rss_mb": r["peak_rss_mb"]} for n, r in runs.items()}
        out = head("H1-I", "enumeration", FILES, runs=runs, summary_table=table, cs0_cs1=cs, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1), mid_state="芝生 mid＋ベンチ 4 台（K_T1・K_T10・K_T17・K_T24）＋ VG_g3_1_185",
                   notes=["全列挙を基準にした。抽出・打ち切りはしていない（v12 の W10 だけで抽出の妥当性が確かめられたとは扱わない）", "一般の 3 編集は列挙していない。型を限った複数編集はこの単位では使っていない",
                          "時間は 6 条件を並列に実行した時の値（単独ではこれより短い）。メモリは各プロセスの最大常駐量", "測定の時間は 200 件の抽出での 1 件あたりの値で、全件の見積りはその掛け算"])
        u.save("compute/i_generation_compute.json", out)
        u.criteria = crit
        u.findings = [f"{n}: 単独 {t['n_single_ops']}、組合せ {t['n_combinations']}、候補 {t['n_valid']}、{t['sec_with_features']} 秒" for n, t in table.items()] + \
                     [f"CS0 {cs['n_cs0']} 件は全て CS1（{cs['n_cs1']} 件）に含まれ、共通候補の配置・特徴量・測定値は一致", f"v12 の build_e12 を CS1 の spec に当てると、木の置き場 {cs['v12_build_e12_on_cs1_spec']['tree']}、机の置き場 {cs['v12_build_e12_on_cs1_spec']['table']} に変わる"]
        u.unverified = ["対話の途中の実際の基準案（ベンチ 8〜10 台・机・屋根あり）での候補数と時間", "型を限った複数編集を足した時の候補数", "候補の採点（重み・未達数）まで通した時間（後半）"]
        u.handoff = ["候補の測定は Evaluator13 が配置の鍵ごとに記憶する。巡ごとの全候補の測定の見積りは runs.*.est_all_measures_sec", "候補集合を広げる時は build_env13 の cs_extra に足す（共通の置き場・形は変わらない）"]
    show(crit)
    for n, t in table.items():
        print("  ", n, json.dumps(t, ensure_ascii=False))
    print(json.dumps({k: v for k, v in cs.items() if k not in ("measure_items", "cs1_added")}, ensure_ascii=False)[:900])


# ==================================================================================== H1-J: 屋根と交流の場
def _spot_plan(spec, sc, tb):
    """机の置き場 tb を中心とする交流の場（ベンチ・机・向かい合うベンチ）と、それを被覆する屋根の置き場。"""
    bs, fb = tb["paired_bench_slot"], "FB_" + tb["paired_bench_slot"]
    if not any(s["id"] == fb for s in spec["slots"]):
        return None
    probe = [{"id": "b1", "type": "bench", **{k: V.slot_of(spec, bs)[k] for k in ("x", "z", "yaw_deg")}}, {"id": "t1", "type": "table", **{k: tb[k] for k in ("x", "z", "yaw_deg")}}, {"id": "b2", "type": "bench", **{k: V.slot_of(spec, fb)[k] for k in ("x", "z", "yaw_deg")}}]
    roofs = [r["id"] for r in spec["slots"] if r.get("for_type") == "roof" and all(G13._covered_by(o, {"type": "roof", "x": r["x"], "z": r["z"], "yaw_deg": r.get("yaw_deg", 0.0)}, 1e-6) for o in probe)]
    return {"table": tb["id"], "bench": bs, "facing": fb, "roofs_covering_all": roofs}


def _rounds_for(sc, st0, adds, pred):
    n = len(adds)
    cuts = [c for m in range(1, n + 1) for c in itertools.product((1, 2), repeat=m) if sum(c) == n]
    best, n_ok = None, 0
    for perm in itertools.permutations(range(n)):
        for cut in cuts:
            st, ok, i = st0, True, 0
            led = P13.IdLedger.from_history(sc.spec, [st0])
            for k in cut:
                r = P13.apply13(sc, st, [adds[j] for j in perm[i:i + k]], ledger=led)
                if not r["ok"]:
                    ok = False
                    break
                st = r["state"]
                led = led.with_state(st)
                i += k
            if ok and pred(st):
                n_ok += 1
                best = len(cut) if best is None else min(best, len(cut))
    return best, n_ok


def j_profile(profile):
    spec, meta, sc = env13(profile)
    st0 = sc.initial_state()
    ev = M13.Evaluator13(None, sc, None, scopes=fixed_scopes())
    cands, stat = P13.enumerate13(sc, st0, "P001_", "P000", with_features=False)
    one = {"n_candidates": len(cands), "roof_count>0": 0, "covered_seats>0": 0, "table_count>0": 0, "social_spots>0": 0, "covered_social_spots>0": 0}
    for c in cands:
        if not any(o.get("type") in ("roof", "table") for o in c["ops"]):
            continue
        m = ev.group(c, "roof")
        for k in ("roof_count", "covered_seats", "table_count", "social_spots", "covered_social_spots"):
            one[f"{k}>0"] += int(m[k] > 0)
    plans = [p for p in (_spot_plan(spec, sc, tb) for tb in spec["slots"] if tb.get("for_type") == "table") if p]
    rows = []
    for p in plans:
        base_adds = [add(p["bench"]), add(p["table"], "table"), add(p["facing"])]
        r_spot, n_spot = _rounds_for(sc, st0, base_adds, lambda st: M13.roof_measures(sc, st)["social_spots"] >= 1)
        row = {**p, "min_rounds_social_spot": r_spot, "n_valid_orders_spot": n_spot, "min_rounds_covered_spot": None, "roof_used": None}
        for rf in p["roofs_covering_all"]:
            r_cov, n_cov = _rounds_for(sc, st0, base_adds + [add(rf, "roof")], lambda st: M13.roof_measures(sc, st)["covered_social_spots"] >= 1)
            if r_cov is not None and (row["min_rounds_covered_spot"] is None or r_cov < row["min_rounds_covered_spot"]):
                row.update(min_rounds_covered_spot=r_cov, roof_used=rf, n_valid_orders_covered=n_cov)
        rows.append(row)
    return spec, sc, meta, {"profile": profile, "n_slots": meta["n_slots"], "roof_by_family": meta.get("roof", {}).get("by_family"), "one_round_from_initial": one, "spots": rows,
                            "n_spots_possible": sum(1 for r in rows if r["min_rounds_social_spot"] is not None), "n_spots_with_covering_roof_slot": sum(1 for r in rows if r["roofs_covering_all"]),
                            "n_covered_spots_reachable": sum(1 for r in rows if r["min_rounds_covered_spot"] is not None), "min_rounds_covered_spot": min((r["min_rounds_covered_spot"] for r in rows if r["min_rounds_covered_spot"] is not None), default=None),
                            "min_rounds_social_spot": min((r["min_rounds_social_spot"] for r in rows if r["min_rounds_social_spot"] is not None), default=None)}


def cmd_j_roof_social(a):
    with Unit("H1-J_roof_social", files=FILES, impl_files=[IMPL + "registry13.py", IMPL + "measures13.py"], implemented="roof_measures の交流の場と被覆（対象 ID つき）、診断用の拡張の設定 E13_ct（中央のベンチの置き場にも机・向かい合うベンチ・屋根の置き場）") as u:
        t0 = time.time()
        spec_b, sc_b, meta_b, base = j_profile("E13_base")
        spec_c, sc_c, meta_c, ct = j_profile("E13_ct")
        crit = {"E13_base: 初期配置からの一巡（2 編集）で、屋根の下の席は作れるが、交流の場（3 編集が要る）は作れない": base["one_round_from_initial"]["covered_seats>0"] > 0 and base["one_round_from_initial"]["social_spots>0"] == 0,
                "E13_base: 交流の場は 2 巡で作れる": base["min_rounds_social_spot"] == 2,
                "E13_base: 屋根の下の交流の場は、何巡かけても作れない（机の置き場を被覆できる屋根の置き場がない＝候補不足）": base["n_spots_with_covering_roof_slot"] == 0 and base["n_covered_spots_reachable"] == 0}
        crit["E13_ct（拡張）: 屋根の下の交流の場は、初期配置からの一巡では作れず、2 巡（4 編集）で作れる"] = ct["one_round_from_initial"]["covered_social_spots>0"] == 0 and ct["min_rounds_covered_spot"] == 2 and ct["n_covered_spots_reachable"] > 0
        # 途中の状態から: 向かい合うベンチ 2 台が既にあれば、机＋屋根の一巡で作れる
        r0 = next(r for r in ct["spots"] if r["min_rounds_covered_spot"] == 2)
        two = step(sc_c, sc_c.initial_state(), [add(r0["bench"]), add(r0["facing"])])
        c2, _ = P13.enumerate13(sc_c, two, "P002_", "P001", with_features=False)
        ev = M13.Evaluator13(None, sc_c, None, scopes=fixed_scopes())
        n_cov = sum(1 for c in c2 if any(o.get("type") == "table" for o in c["ops"]) and any(o.get("type") == "roof" for o in c["ops"]) and ev.group(c, "roof")["covered_social_spots"] > 0)
        crit["E13_ct: 向かい合うベンチ 2 台がある案からは、机＋屋根の一巡で屋根の下の交流の場ができる"] = n_cov >= 1
        # 別の場所での成立と、同じ場所での成立
        same = step(sc_c, two, [add(r0["table"], "table"), add(r0["roof_used"], "roof")])
        other_roof = next(s["id"] for s in spec_c["slots"] if s.get("for_type") == "roof" and s["id"] not in r0["roofs_covering_all"] and P13.apply13(sc_c, two, [add(r0["table"], "table"), add(s["id"], "roof")])["ok"]
                          and M13.roof_measures(sc_c, P13.apply13(sc_c, two, [add(r0["table"], "table"), add(s["id"], "roof")])["state"])["covered_seats"] == 0)
        apart = step(sc_c, two, [add(r0["table"], "table"), add(other_roof, "roof")])
        apart2 = step(sc_c, apart, [add("VG_g1_2_190") if r0["bench"] != "VG_g1_2_190" else add("VG_g3_1_185"), move("roof#1", "RF_TB_VG_g1_2_190" if r0["bench"] != "VG_g1_2_190" else "RF_TB_VG_g3_1_185")])
        ms, ma, ma2 = M13.roof_measures(sc_c, same), M13.roof_measures(sc_c, apart), M13.roof_measures(sc_c, apart2)
        kk = ("roof_count", "covered_seats", "table_count", "social_spots", "covered_social_spots", "covered_social_seats")
        parts = {"E13_base": base, "E13_ct": ct, "one_round_from_two_facing_benches": {"spot": r0, "n_candidates": len(c2), "n_candidates_with_covered_spot": n_cov},
                 "same_place": {"ops": f"机 {r0['table']}＋屋根 {r0['roof_used']}", "measures": keys(ms, kk), "spots": ms["_spots"], "covered": ms["_covered"]},
                 "separate_places_roof_only": {"ops": f"机 {r0['table']}＋屋根 {other_roof}（別の場所）", "measures": keys(ma, kk), "spots": ma["_spots"], "covered": ma["_covered"]},
                 "separate_places_roof_over_another_bench": {"ops": "さらに別のベンチを足し、屋根をそのベンチの上へ移す", "measures": keys(ma2, kk), "spots": ma2["_spots"], "covered": ma2["_covered"]}}
        crit["屋根と交流の場が別の場所で個別に成立する案（屋根 1・交流の場 1・屋根の下の交流の場 0）と、同じ机・席が被覆されている案（1）を、対象 ID と幾何から区別"] = (
            keys(ma, ("roof_count", "social_spots", "covered_social_spots")) == {"roof_count": 1, "social_spots": 1, "covered_social_spots": 0} and keys(ms, ("roof_count", "social_spots", "covered_social_spots")) == {"roof_count": 1, "social_spots": 1, "covered_social_spots": 1}
            and ms["_spots"][0]["table_covered_by"] == "roof#1" and len(ms["_spots"][0]["benches_covered"]) == 2)
        crit["屋根の下の席（別のベンチ）と交流の場が別々に成立しても、屋根の下の交流の場には数えない"] = ma2["covered_seats"] == 3 and ma2["social_spots"] == 1 and ma2["covered_social_spots"] == 0
        crit["屋根の下の交流の場は独立した測定量で、他の項目の値に加点しない（同じ場所の案と別の場所の案で、屋根の数・交流の場の数は同じ）"] = ms["roof_count"] == ma["roof_count"] and ms["social_spots"] == ma["social_spots"] and ms["table_count"] == ma["table_count"]
        out = head("H1-J", "artificial", FILES, reference="2 班 × 3 班を参考にした人工例（屋根下の交流は研究者の仮説。班案から優先度や加点を設定していない）", criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1), **parts,
                   shortage_cause="E13_base の机の置き場 11 か所は、木のそば（ベンチの置き場 K_T*）か敷地の縁にある。屋根の置き場は、木から 2 m・除外用途の静的な検査で、これらの机の上には残らない。屋根の置き場 27 のうち机を被覆できるものは 0",
                   extension={"profile": "E13_ct", "what": "固定の範囲『中央』の中のベンチの置き場の正面にも机・向かい合うベンチの置き場を足し、その机の置き場を中心とする屋根の置き場を作る", "status": "診断用（未採用）。候補不足を確かめた後に足した（事後追加）",
                              "added": meta_c["table"].get("center_added"), "roof_by_family": meta_c["roof"]["by_family"]})
        u.save("roof_social/j_roof_social.json", out)
        u.criteria = crit
        u.findings = [f"E13_base: 初期配置からの一巡の候補 {base['one_round_from_initial']['n_candidates']} 件のうち、屋根の下の席あり {base['one_round_from_initial']['covered_seats>0']}、交流の場あり {base['one_round_from_initial']['social_spots>0']}、屋根の下の交流の場あり {base['one_round_from_initial']['covered_social_spots>0']}",
                      f"E13_base: 交流の場は {base['n_spots_possible']} か所で 2 巡。屋根の下の交流の場は 0 か所（候補不足）", f"E13_ct（拡張）: 屋根の下の交流の場は {ct['n_covered_spots_reachable']} か所で、最小 {ct['min_rounds_covered_spot']} 巡"]
        u.unverified = ["対話処理が実際に 2 巡かけて同じ場所へ組み立てるか（選択は重みと未達数に依る。後半）", "E13_ct を比較に使うか（未採用。使うなら確認用の結果を見る前に固定する）", "芝生の形と中央の机の置き場の競合の扱い（芝生の上のベンチは利用不可で、交流の場は成立しない）"]
        u.handoff = ["屋根の下の交流の場は、発話がある時だけ項目にする。屋根の希望と交流の場の希望が別々にあるだけでは covered_social_spots を条件にしない", "一巡で作れない構成（3〜4 編集）は、途中の案でも部分的な充足（席・机）が数えられる。未達数の扱いは後半で決める",
                     "E13_base のままでは 2 班 × 3 班型の『同じ場所での両立』は候補にない。開発用の場面に使うなら E13_ct 相当の置き場が要る"]
    show(crit)
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "spots"} for k, v in (("base", base), ("ct", ct))}, ensure_ascii=False))


# ==================================================================================== U10・終了時の照合
def cmd_u10(a):
    """v13 のコードと出力が、理想図・私的条件・評価側の出力を読んでいない・含んでいないことの検査。"""
    pk = HERE.parent / "plaza_backend" / "consensus_w13"
    files = sorted(pk.glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v13*.py")) + [HERE.parent / "tests" / "test_spatial_step2_pw_w13.py"]
    tok = ["ideal" + "_image", "evaluator" + "_only", "PERSONA" + "_SPEC", "conditions" + "_private", "group" + "1.json", "image" + ".png", ".en" + "v", "api" + "_key"]
    own = {"cmd_u10"}
    hits, r_attrs, imports = [], set(), set()
    for f in files:
        if not f.exists():
            continue
        tree = ast.parse(f.read_text(encoding="utf-8"))
        skip = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in own:
                skip |= {id(n) for n in ast.walk(node)}
        for node in ast.walk(tree):
            if id(node) in skip:
                continue
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for t in tok:
                    if t in node.value:
                        hits.append(f"{f.name}:{node.lineno}:{t}")
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "R":
                r_attrs.add(node.attr)
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for al in node.names:
                    imports.add((getattr(node, "module", None) or "") + ":" + al.name)
    bad_imports = sorted(x for x in imports if any(k in x for k in ("consensus_pub", "llm", "anthropic", "openai", "requests", "persona")))
    outs = sorted(x for x in V.RUN13.rglob("*.json"))
    markers = []
    for cid in ("G3-c", "G4-c", "G1-c", "G2-c", "G5-c"):
        markers.append(cid)
    out_hits = []
    for p in outs:
        s = p.read_text(encoding="utf-8")
        for m in markers + ["conditions_version", "concept_source", "模式図に描けなかった希望"]:
            if m in s:
                out_hits.append(f"{p.relative_to(V.RUN13)}:{m}")
    led = V.ROOT / "python-backend/data/api_ledger.jsonl"
    start = V.load(V.OUT13 / "protocol/start_state_pw_v13.json")
    crit = {"v13 のコード（実装・分析・テスト）に、理想図・私的条件・評価側の出力・鍵を指す文字列がない": not hits,
            "分析コードが旧スクリプト R（R2）から使うのは公開環境 env() だけ": r_attrs <= {"env"},
            "v13 のコードが、公開版の対話・LLM・通信のモジュールを読み込まない": not bad_imports,
            "v13 の出力に、ペルソナの私的条件の識別子・記述がない": not out_hits,
            "API の台帳が開始時と同じ（送信 0 回）": V.file_sha(led) == start["ledger"]["sha256"] and sum(1 for _ in open(led, "rb")) == start["ledger"]["rows"]}
    out = head("H1-K", "verification", FILES, files_scanned=[f.name for f in files if f.exists()], string_hits=hits, r_attributes=sorted(r_attrs), suspicious_imports=bad_imports, n_outputs_scanned=len(outs), output_hits=out_hits,
               criteria=crit, all_clear=all(crit.values()), note="班の資料（PNG・説明 JSON）は開発担当が設計のために読んだ。コードはそれらを読まず、置き場・閾値・生成規則に班案の座標を使っていない。人工の配置は公開の置き場と規則から作った")
    rel, how = V.save_result("verification/u10_check.json", out)
    print(rel, how)
    show(crit)
    return out


def cmd_manifest(a):
    start = V.load(V.OUT13 / "protocol/start_state_pw_v13.json")
    code_changed = [p for p, h in start["code_sha256"].items() if not (V.ROOT / p).exists() or V.file_sha(V.ROOT / p) != h]
    in_changed = [p for p, h in start["input_sha256"].items() if not (V.ROOT / p).exists() or V.file_sha(V.ROOT / p) != h]
    led = V.ROOT / "python-backend/data/api_ledger.jsonl"
    run = lambda *x: subprocess.run(x, cwd=V.ROOT, capture_output=True, text=True).stdout  # noqa: E731
    new_files = [V.ROOT / "python-backend/plaza_backend/consensus_w13", V.ROOT / "python-backend/analysis", V.ROOT / "python-backend/tests", V.OUT13]
    v13 = sorted(str(p.relative_to(V.ROOT)) for d in new_files for p in d.rglob("*") if p.is_file() and "__pycache__" not in str(p) and ("consensus_w13" in str(p) or "pw_v13" in str(p) or "pw_w13" in str(p) or "/v13/" in str(p)))
    ignored = [x for x in run("git", "check-ignore", *v13).split("\n") if x]
    tracked = [x for x in run("git", "ls-files", *v13).split("\n") if x]
    sizes = sorted(((V.ROOT / p).stat().st_size, p) for p in v13)[::-1][:8]
    status = [l for l in run("git", "status", "--porcelain").split("\n") if l]
    user_patch = (V.OUT13 / "protocol/uncommitted_at_start.patch").read_text(encoding="utf-8")
    plan_now = run("git", "diff", "HEAD", "--", "doc/research/spatial_consensus/research_plan.md")
    added_at_start = [l[1:] for l in user_patch.split("\n") if l.startswith("+") and not l.startswith("+++") and "research_plan" not in l]
    kept = all(l in (V.ROOT / "doc/research/spatial_consensus/research_plan.md").read_text(encoding="utf-8") for l in added_at_start if l.strip())
    d = V.progress_load()
    out = {"saved_at": V.now(), "run_id": V.RUN_ID, "git_head": run("git", "rev-parse", "HEAD").strip(), "git_head_at_start": start["git_head"], "old_code": {"n": len(start["code_sha256"]), "changed": code_changed},
           "old_inputs": {"n": len(start["input_sha256"]), "changed": in_changed}, "ledger": {"rows": sum(1 for _ in open(led, "rb")), "sha256": V.file_sha(led), "same_as_start": V.file_sha(led) == start["ledger"]["sha256"]},
           "v13_files": {"n": len(v13), "ignored": ignored, "tracked": tracked, "largest": [{"bytes": s, "path": p} for s, p in sizes], "has_env_dir": any("/env/" in p for p in v13)},
           "user_changes_at_start_kept": kept, "git_status": status, "units": {k: {"status": u.get("status"), "all_criteria_met": u.get("all_criteria_met"), "impl13": (u.get("version_key") or {}).get("impl13")} for k, u in d["units"].items()},
           "impl13_now": V._dir_sha(HERE.parent / "plaza_backend" / "consensus_w13"), "prereg_sha256": V.prereg_sha()}
    V.jdump(V.RUN13 / "manifest.json", out)
    print("old code", len(start["code_sha256"]), "changed", code_changed)
    print("old inputs", len(start["input_sha256"]), "changed", in_changed[:5], len(in_changed))
    print("ledger same", out["ledger"]["same_as_start"], out["ledger"]["rows"], "| v13 files", len(v13), "ignored", ignored, "tracked", len(tracked), "| user changes kept", kept)
    print("largest", out["v13_files"]["largest"][:3])
    for k, u in out["units"].items():
        print("  ", k, u["status"], u["all_criteria_met"], "版" + ("同" if u["impl13"] == out["impl13_now"] else ("違" if u["impl13"] else "-")))
    return out


COMMANDS = {"f_roof": cmd_f_roof, "g_stage": cmd_g_stage, "h_setup": cmd_h_setup, "i_compute": cmd_i_compute, "j_roof_social": cmd_j_roof_social, "u10": cmd_u10, "manifest": cmd_manifest}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    COMMANDS[a.command](a)


if __name__ == "__main__":
    main()
