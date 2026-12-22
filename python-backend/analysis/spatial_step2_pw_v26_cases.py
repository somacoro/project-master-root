"""pw-dev-v26 V26-5: 代表例の 3 案（基準案・対象の希望を改善できる最上位の候補・実際の選択案）の比較、原因の区別、重みが選択に影響する余地、北側のステージの人工対照。無送信。"""
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spatial_step2_pw_v26 as M  # noqa: E402
import spatial_step2_pw_v26_lib as L  # noqa: E402
from plaza_backend.consensus_w5 import select5 as S5  # noqa: E402
from plaza_backend.consensus_w26 import cases26 as CS  # noqa: E402
from plaza_backend.consensus_w26 import paving26 as PV  # noqa: E402

UNIT = "V26-5_cases"
FILES_C = M.FILES + (L.__file__, __file__, CS.__file__, PV.__file__)
IMPL_C = ("python-backend/analysis/spatial_step2_pw_v26_cases.py", "python-backend/plaza_backend/consensus_w26/cases26.py")
Z_MID = 20.75
# (代表例, 時点, 人物, 根拠 [発話, 番号], 測定量のキーの頭)
CASES = [("K-stage", "r0", "Y", ["round0-Y", 3], ["stage_center_link@"]), ("K-pave-toilet", "r0", "X", ["round0-X", 6], ["surf_paved@"]), ("K-pave-toilet", "r1", "X", ["round1-X", 5], ["surf_paved@"]), ("K-pave-toilet", "r7", "X", ["round7-X", 4], ["surf_paved@"]),
         ("K-pave-south", "r0", "X", ["round0-X", 7], ["surf_paved@"]), ("K-pave-south", "r1", "X", ["round1-X", 5], ["surf_paved@"]), ("K-pave-keep", "r7", "X", ["round7-X", 3], ["surf_paved@"]), ("K-social", "r0", "Y", ["round0-Y", 5], ["social_spots@"]),
         ("K-lawn", "r0", "X", ["round0-X", 1], ["lawn_area@"]), ("K-treeseat", "r0", "Y", ["round0-Y", 4], ["rest_seats@"]), ("K-plant", "r0", "X", ["round0-X", 4], ["planted_trees@"])]
COND = {"request": "【6】", "prereg": "prereg_v26.json の representative_cases・cause_procedure・weight_room・artificial_controls", "cases": [[a, b, c, d] for a, b, c, d, _ in CASES],
        "detail": {"rows": "V26-1（規則なし）と V26-2（規則あり）の採点の全候補の行。同じ候補集合（番号・編集内容の一致を確かめる）", "K-stage_place": "引用文の『北側』は、I′ の仕様で場所の欄に入らない（stage_center_link には場所の語を付けない）。記録の欠落に数える",
                   "measure_blind": "改善候補の測定量が、基準案と同じ、または選択案と同じ（改善条件の違いを区別しない）時。どちらかを blind_to に記す", "treeseat_values": "規則なしの記録には Y の木の近くの席がないので、測定量は規則ありの行の同じ候補の値で読む",
                   "compared_plan": "原因の損失の分解は、未達数最小の中に改善候補があればその最上位、なければ全体の最上位の改善候補を使う"},
        "weight_room": {"persons": {"r0": ["X", "Y"], "r1": ["X"], "r7": ["X"]}, "variants": {"i": "現行", "ii": "未達数の段を外す（診断だけ）", "iii": "満足度を候補集合の中の範囲に直す（診断だけ）"}},
        "criteria": ["K1 全ての代表例 × 規則 2 組で 3 案を同じ候補集合・記録・重みで比べた（改善候補がなければ、ないと記録）", "K2 全ての代表例に原因が付いた（未確定を含む）", "K3 反映された例・差が出なかった例を残した", "K4 重みの格子の計算が、現在の重みで保存した選択を再現した", "K5 人工対照（北）は別の表で、同じ基準案・候補集合"]}
_P = {}


def pave_of(state, sc):
    k = tuple(next(r["variant"] for r in state["regions"] if r["id"] == i) for i in ("R_pave", "R_lawn_c"))
    if k not in _P:
        _P[k] = PV.measure(sc, state, routes=False)
    return _P[k]


def count(state, typ, south=False, north=False):
    return sum(1 for o in state["objects"] if o["type"] == typ and (not south or o["z"] < Z_MID) and (not north or o["z"] > Z_MID))


def val(r, p, key):
    return next((v for z in r["pp"].get(p, {}).get("detail", {}).values() for k, v, _ in z if k.split(":", 1)[1] == key), None)


def phys(r, sc):
    s = r["state"]
    m = pave_of(s, sc)
    return {"paving": m, "lawn_variant": next(x["variant"] for x in s["regions"] if x["id"] == "R_lawn_c"), "pave_variant": next(x["variant"] for x in s["regions"] if x["id"] == "R_pave"), "stages": [[round(o["x"], 2), round(o["z"], 2)] for o in s["objects"] if o["type"] == "stage"],
            "benches": count(s, "bench"), "tables": count(s, "table"), "benches_south": count(s, "bench", south=True), "tables_south": count(s, "table", south=True), "new_trees": sum(1 for o in s["objects"] if o["type"] == "tree" and o["id"].startswith("ntree"))}


def improver(case, base, sc, on_by):
    b = pave_of(base["state"], sc)
    ov = lambda r, k: val(on_by[r["cand_id"]], "Y", k)  # noqa: E731
    return {"K-stage": lambda r: count(r["state"], "stage", north=True) > 0 and (val(r, "Y", "stage_center_link@site") or 0) >= 1,
            "K-pave-toilet": lambda r: pave_of(r["state"], sc)["toilet_m2"] - b["toilet_m2"] >= 1.0,
            "K-pave-south": lambda r: pave_of(r["state"], sc)["south_cover"] - b["south_cover"] >= 0.05,
            "K-pave-keep": lambda r: pave_of(r["state"], sc)["south_cover"] >= b["south_cover"] - 1e-3 and pave_of(r["state"], sc)["toilet_m2"] - b["toilet_m2"] >= 1.0,
            "K-social": lambda r: (val(r, "Y", "social_spots@geo:南") or 0) >= 1,
            "K-lawn": lambda r: val(r, "X", "lawn_area@use:R_lawn_c") > val(base, "X", "lawn_area@use:R_lawn_c") + 1e-9,
            "K-treeseat": lambda r: all(ov(r, f"rest_seats@geo:{z}") > ov(base, f"rest_seats@geo:{z}") + 1e-9 for z in ("東", "西")),
            "K-plant": lambda r: val(r, "X", "planted_trees@geo:西") > val(base, "X", "planted_trees@geo:西") + 1e-9}[case]


def partial(case, base, on_by):
    ov = lambda r, k: val(on_by[r["cand_id"]], "Y", k)  # noqa: E731
    if case == "K-social":
        return {"south_table_added": lambda r: count(r["state"], "table", south=True) > count(base["state"], "table", south=True), "south_bench_added": lambda r: count(r["state"], "bench", south=True) > count(base["state"], "bench", south=True),
                "south_table_and_bench_added": lambda r: count(r["state"], "table", south=True) > count(base["state"], "table", south=True) and count(r["state"], "bench", south=True) > count(base["state"], "bench", south=True)}
    if case == "K-treeseat":
        return {f"{z}_only_or_both": (lambda r, z=z: ov(r, f"rest_seats@geo:{z}") > ov(base, f"rest_seats@geo:{z}") + 1e-9) for z in ("東", "西")}
    if case == "K-stage":
        return {"any_linked_stage": lambda r: (val(r, "Y", "stage_center_link@site") or 0) >= 1}
    return {}


def record_of(rows_, ref, keys, case):
    x = next(z for z in rows_ if [z["utterance_id"], z["n"]] == ref)
    lost = list(x["place_lost"]) + (["北（構造化応答に場所の欄がない）"] if case == "K-stage" else [])
    return {"state": x["state"], "place_lost": lost, "in_utility": bool(x["utility"]) and any((u.get("weight") or 0) > 0 for u in x["utility"]), "as_floor": bool(x["floor"]), "floor": x["floor"], "keys": keys, "record_keys": x["record_keys"]}


def work(tag):
    """1 つの時点の、規則 2 組の代表例と重みの格子。"""
    t0, sc = time.time(), L.env()["sc"]
    d = {s: L.load_rows(f"{tag}_{s}") for s in ("off", "on")}
    on_by = {r["cand_id"]: r for r in d["on"]["rows"]}
    same = len(on_by) == len(d["off"]["rows"]) and all(r["cand_id"] in on_by and r["ops"] == on_by[r["cand_id"]]["ops"] for r in d["off"]["rows"])
    for r in d["off"]["rows"]:
        r["tie_rank"] = on_by[r["cand_id"]]["tie_rank"]
    tr = {"off": M.V.load(M.latest(M.RUN26 / "v1/v1_repro.json"))["rows"], "on": M.V.load(M.latest(M.RUN26 / "v2/v2b_recheck.json"))["rows"]}
    st = dict(S5.SETTINGS5)
    agg, tr_ = st["aggregation"], st["tie_round"]
    out = {"same_candidates": same, "cases": [], "weight_room": {}, "tradeoff": {}}
    for s in ("off", "on"):
        rows_ = d[s]["rows"]
        base = next(r for r in rows_ if r["n_edits"] == 0)
        ch = next(r for r in rows_ if r["cand_id"] == d[s]["chosen"])
        for case, tg, p, ref, keys in CASES:
            if tg != tag:
                continue
            f = improver(case, base, sc, on_by)
            rec = record_of(tr[s], ref, keys, case)
            best, n, cause, det = CS.causes(rows_, ch, f, rec, p, base)
            comp = next((r for r in rows_ if r["cand_id"] == det.get("compared")), None)
            pt = {k: {"n": sum(1 for r in rows_ if r["geom"] == 0 and g(r)), "n_min_layer": sum(1 for r in rows_ if r["geom"] == 0 and r["unmet"] == n["min_unmet"] and g(r)), "chosen": bool(g(ch)), "best_rank": next((r["rank"] for r in rows_ if r["geom"] == 0 and g(r)), None)} for k, g in partial(case, base, on_by).items()}
            out["cases"].append({"case": case, "time": tag, "rules": s, "person": p, "evidence": ref, "record": rec, "n": n, "causes": cause, "detail": det, "partial": pt,
                                 "plans": {"base": CS.plan_of(base, {"physical": phys(base, sc)}), "improving_top": CS.plan_of(best, {"physical": phys(best, sc)}) if best else None, "improving_in_layer": CS.plan_of(comp, {"physical": phys(comp, sc)}) if comp and best and comp["cand_id"] != best["cand_id"] else None, "chosen": CS.plan_of(ch, {"physical": phys(ch, sc)})}})
        for p in ch["pp"]:
            if not ch["pp"][p]["s"]:
                continue
            w = {"i": CS.weight_room(rows_, p, agg, tr_), "ii": CS.weight_room(rows_, p, agg, tr_, layer=False), "iii": CS.weight_room(rows_, p, agg, tr_, rescale=True)}
            out["weight_room"][f"{tag}|{s}|{p}"] = dict(w, chosen=ch["cand_id"], reproduces=w["i"]["current"]["cand_id"] == ch["cand_id"])
            out["tradeoff"][f"{tag}|{s}|{p}"] = CS.tradeoff(rows_, p)
    if tag == "r0":
        nd = L.load_rows("r0_north")
        nb = next(r for r in nd["rows"] if r["n_edits"] == 0)
        nc = next(r for r in nd["rows"] if r["cand_id"] == nd["chosen"])
        f = improver("K-stage", nb, sc, {r["cand_id"]: r for r in nd["rows"]})
        g = lambda r: count(r["state"], "stage", north=True) > 0 and (val(r, "Y", "stage_center_link@geo:北") or 0) >= 1  # noqa: E731
        ch = next(r for r in d["on"]["rows"] if r["cand_id"] == d["on"]["chosen"])
        out["north_control"] = {"artificial": True, "same_candidates": {r["cand_id"] for r in nd["rows"]} == set(on_by), "chosen_without": CS.plan_of(ch, {"physical": phys(ch, sc)}), "chosen_with": CS.plan_of(nc, {"physical": phys(nc, sc)}), "north_linked_stage_in_chosen": bool(g(nc)), "n_improving": sum(1 for r in nd["rows"] if r["geom"] == 0 and g(r)),
                                "changed": nc["cand_id"] != ch["cand_id"]}
        del f
    out["sec"] = round(time.time() - t0, 1)
    return tag, out


def cmd_cases(a):
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES_C, impl_files=IMPL_C, implemented="代表例の 3 案の比較・原因の区別・重みの格子・北側のステージの人工対照") as u:
        L.run_jobs(["r0_on", "r1_on", "r7_on", "r0_north"], 3)
        with ProcessPoolExecutor(3) as ex:
            res = dict(ex.map(work, ["r0", "r7", "r1"]))
        cs = [x for t in ("r0", "r1", "r7") for x in res[t]["cases"]]
        wr = {k: v for t in res.values() for k, v in t["weight_room"].items()}
        nc = res["r0"]["north_control"]
        c = COND["criteria"]
        u.criteria = {c[0]: len(cs) == 2 * len(CASES) and all(t["same_candidates"] for t in res.values()), c[1]: all(x["causes"] for x in cs), c[2]: any("reflected" in x["causes"] for x in cs), c[3]: all(v["reproduces"] for v in wr.values()), c[4]: nc["artificial"] and nc["same_candidates"]}
        u.save("v5/v5_cases.json", M.head(UNIT, "posthoc_analysis_of_saved_rows", FILES_C, criteria=dict(u.criteria), cause_labels=CS.CAUSES, cases=cs, weight_room=wr, tradeoff={k: v for t in res.values() for k, v in t["tradeoff"].items()}, north_control=nc, sec={k: v["sec"] for k, v in res.items()},
                                          note="改善できる候補は事後に取り出した比較用の案で、本人役に提示した案ではない。重みの格子は人工の値。1 人だけの試算（round1-X・round7-X）から、他者を考慮した選択の妥当性は述べない"))
        u.findings = [f"{x['case']}｜{x['time']}｜規則 {x['rules']}: {'・'.join(x['causes'])}（改善候補 {x['n']['improving']}、未達数最小の中 {x['n']['improving_in_min_layer']}）" for x in cs]
    M.show(u.criteria)
    for x in u.findings:
        print(x)
    for k, v in wr.items():
        print(k, {q: (v[q]["n_choices"], v[q]["n_satisfaction_vectors"], v[q]["share_same_as_current"], v[q]["n_weights"]) for q in ("i", "ii", "iii")}, v["reproduces"], v["i"]["s_range_min_layer"])
    print(json.dumps(nc, ensure_ascii=False)[:1500])


COMMANDS = {"cases": cmd_cases}
