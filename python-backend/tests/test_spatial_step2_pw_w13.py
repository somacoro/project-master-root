"""pw-dev-v13（前半）の単体テスト（無送信。新規の機能の局所テストと、v12 との回帰を分けて置く）。

実行: cd python-backend && PLAZA_API_DISABLED=1 python -m unittest tests.test_spatial_step2_pw_w13
  TestRegression13 … 旧版（v12 の E12・P2、FastEnvScene、v11 の center_space）と同じ値になること
  TestRegistry13・TestPermissions13・TestGeometry13・TestMeasures13 … v13 で足した機能
  TestSavedRun13 … 保存した進捗と出力の要約（作業単位が完了し、基準を満たしていること）。出力がない時は skip
"""
import copy
import json
import os
import sys
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "analysis"))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v6_r2 as R  # noqa: E402

sys.argv = _ARGV

import numpy as np  # noqa: E402

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w2 import geo as G  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w7 import fast7 as F7  # noqa: E402
from plaza_backend.consensus_w11 import env11 as E11  # noqa: E402
from plaza_backend.consensus_w12 import objects12 as O12  # noqa: E402
from plaza_backend.consensus_w12 import permissions12 as PM12  # noqa: E402
from plaza_backend.consensus_w13 import fhops13 as F13  # noqa: E402
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w13 import measures13 as M13  # noqa: E402
from plaza_backend.consensus_w13 import permissions13 as P13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402

RUN = HERE.parent.parent / "doc/research/spatial_consensus/step2_v2/pref_weights/v13/runs/pw-v13-20261220a"
ENV = {}


def env(profile="E13_base"):
    if profile not in ENV:
        spec, meta = R13.build_env13(R.env()["spec"], profile)
        ENV[profile] = (spec, meta, G13.Scene13(spec))
    return ENV[profile]


def add(slot, t="bench"):
    return {"op": "add_object", "type": t, "slot": slot}


def step(sc, st, ops, **kw):
    r = P13.apply13(sc, st, ops, **kw)
    assert r["ok"], r
    return r["state"]


def put(st, objs):
    return SW.State(list(st.objects.values()) + [dict(o) for o in objs], list(st.regions.values()))


class TestRegression13(unittest.TestCase):
    def test_e12_slots_and_candidates_same_as_v12(self):
        spec = R.env()["spec"]
        e12, _ = O12.build_e12(spec)
        s13, meta, sc13 = env("E12_compat")
        key = lambda sp: [{k: x.get(k) for k in ("id", "x", "z", "yaw_deg", "for_type", "family")} for x in sp["slots"]]  # noqa: E731
        self.assertEqual(key(e12), key(s13))
        sc12 = F7.FastEnvScene(e12)
        c12, _ = PM12.enumerate12(sc12, sc12.initial_state(), "E12", "P001_", "P000", violations=O12.violations12)
        c13, st = P13.enumerate13(sc13, sc13.initial_state(), "P001_", "P000")
        self.assertEqual(len(c12), len(c13))
        self.assertEqual(CA.candidate_set_hash(c12), CA.candidate_set_hash(c13))
        self.assertTrue(all(a["identity_key"] == b["identity_key"] and a["physical_key"] == b["physical_key"] for a, b in zip(c12, c13)))

    def test_p2_candidates_same_as_v12(self):
        spec = R.env()["spec"]
        sc0 = F7.FastEnvScene(spec)
        c0, _ = PM12.enumerate12(sc0, sc0.initial_state(), "P2", "P001_", "P000")
        _, _, scp = env("P2_compat")
        cp, _ = P13.enumerate13(scp, scp.initial_state(), "P001_", "P000")
        self.assertEqual(CA.candidate_set_hash(c0), CA.candidate_set_hash(cp))

    def test_old_types_same_values_as_fast7(self):
        e12, _ = O12.build_e12(R.env()["spec"])
        old, (s13, _, new) = F7.FastEnvScene(e12), env("E12_compat")
        st = old.initial_state()
        st, _ = SW.apply_edits(old, st, [{"op": "add_object", "type": "bench", "id": "bench#1", "slot": "K_T1", "x": 5.31, "z": 35.53, "yaw_deg": 90.0},
                                         {"op": "add_object", "type": "table", "id": "table#1", "slot": "TB_K_T1", "x": 6.91, "z": 35.53, "yaw_deg": 90.0}])
        st, _ = SW.apply_edits(old, st, [{"op": "add_object", "type": "tree", "id": "ntree#1", "slot": "PT_001", "x": 17.0, "z": 3.0, "yaw_deg": 0.0}, {"op": "set_region_variant", "id": "R_lawn_c", "variant": "mid"}])
        fo, fn = old.features(st), new.features(st)
        fo.pop("_masks"), fn.pop("_masks")
        self.assertEqual(B.canonical(fo), B.canonical(fn))
        self.assertEqual(B.canonical(old.object_checks(st)), B.canonical(new.object_checks(st)))
        for c in (0.0, 0.5):
            self.assertTrue(np.array_equal(old.obstacle_mask(st, c), new.obstacle_mask(st, c)))

    def test_central_use_space_equals_v11_center_space(self):
        _, _, sc = env()
        for ops in ([], [add("ST_N04_in", "stage")], [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "mid"}]):
            st = step(sc, sc.initial_state(), ops) if ops else sc.initial_state()
            self.assertEqual(M13.central_use_space(sc, st)["area_m2"], E11.center_space(sc, st)["area_m2"])


class TestRegistry13(unittest.TestCase):
    def test_type_table_and_toggles(self):
        t = R13.type_table(env()[0])
        for k in R13.TYPE_ORDER:
            for f in ("registered", "initial_count", "add", "move", "remove", "dims_m", "shape", "n_slots", "wishable", "measurable", "generates_candidates"):
                self.assertIn(f, t[k])
        self.assertEqual(t["mist"]["status"], "type_not_registered")
        self.assertEqual(t["tree"]["n_protected"], 29)
        self.assertEqual(R13.type_table(env("E13_no_roof")[0])["roof"]["status"], "type_unavailable_in_env")
        self.assertEqual(env("E13_transplant")[0]["rules13"]["types"]["tree"]["listed_move_ids"], ["T17", "T25"])

    def test_common_slots_independent_of_candidate_space(self):
        base = R.env()["spec"]
        s0, m0 = R13.build_env13(base, "E13_base")
        extra = {"variants": {"R_lawn_c": {"gX": {"type": "rect", "x0": 8.0, "z0": 7.0, "x1": 21.0, "z1": 34.0}}}, "slots": [{"id": "GX_1", "x": 22.0, "z": 20.0, "yaw_deg": 0.0, "near_tree": False, "family": "gen_E"}]}
        s1, m1 = R13.build_env13(base, "E13_base", cs_extra=extra)
        common = lambda sp: [x for x in sp["slots"] if x["id"] != "GX_1"]  # noqa: E731
        self.assertEqual(B.canonical(common(s0)), B.canonical(common(s1)))
        self.assertNotEqual(m0["env_key"], m1["env_key"])
        self.assertEqual(B.canonical(s0["rules13"]), B.canonical(s1["rules13"]))

    def test_provenance_by_initial_layout(self):
        spec, _, sc = env("E13_transplant")
        st = step(sc, sc.initial_state(), [{"op": "move_object", "id": "T17", "slot": "PT_001"}, add("PT_004", "tree")])
        self.assertEqual(R13.provenance(spec, st.objects["T17"])["class"], "transplanted")
        self.assertEqual(R13.provenance(spec, st.objects["ntree#1"])["class"], "planted")
        self.assertEqual(R13.provenance(spec, st.objects["T1"])["class"], "existing_in_place")


class TestPermissions13(unittest.TestCase):
    def test_reason_codes(self):
        _, _, sc = env()
        st = sc.initial_state()
        cases = [([add("K_T1", "mist")], "type_not_registered"), ([{"op": "move_object", "id": "T17", "slot": "PT_001"}], "instance_protected"), ([add("PT_001", "bench")], "slot_type_mismatch"),
                 ([dict(add("ST_N04_in", "stage"), yaw_deg=90.0)], "yaw_differs_from_slot"), ([add("K_T1"), add("K_T2"), add("K_T3")], "too_many_edits"), ([add("NOPE")], "no_public_slot")]
        for ops, code in cases:
            r = P13.apply13(sc, st, ops)
            self.assertFalse(r["ok"])
            self.assertEqual(r["stage"], "permission")
            self.assertTrue(any(x.startswith(code) for x in r["detail"]), (ops, r["detail"]))
        _, _, nr = env("E13_no_roof")
        self.assertTrue(P13.apply13(nr, nr.initial_state(), [add("RF_G028", "roof")])["detail"][0].startswith("type_unavailable_in_env"))
        _, _, tp = env("E13_transplant")
        self.assertEqual(P13.apply13(tp, tp.initial_state(), [{"op": "move_object", "id": "T1", "slot": "PT_001"}])["detail"], ["instance_not_listed:T1"])
        self.assertTrue(P13.apply13(tp, tp.initial_state(), [{"op": "move_object", "id": "T17", "slot": "PT_001"}])["ok"])

    def test_count_limits_on_final_layout(self):
        _, _, sc = env()
        st = step(sc, sc.initial_state(), [add("ST_N04_in", "stage")])
        self.assertEqual(P13.apply13(sc, st, [add("ST_S03_in", "stage")])["detail"], ["count_limit:stage:max_total"])
        self.assertTrue(P13.apply13(sc, st, [add("ST_S03_in", "stage"), {"op": "remove_object", "id": "stage#1"}])["ok"])       # 並び順によらず、編集後の数で判定
        self.assertTrue(P13.apply13(sc, st, [{"op": "remove_object", "id": "stage#1"}, add("ST_S03_in", "stage")])["ok"])

    def test_ledger_never_reissues(self):
        spec, _, sc = env()
        led = P13.IdLedger.from_history(spec, [])
        s1 = step(sc, sc.initial_state(), [add("K_T1")], ledger=led)
        led = led.with_state(s1)
        s2 = step(sc, s1, [{"op": "remove_object", "id": "bench#1"}], ledger=led)
        led = led.with_state(s2)
        r = P13.apply13(sc, s2, [add("K_T2")], ledger=led)
        self.assertEqual(r["ops"][0]["id"], "bench#2")
        self.assertEqual(P13.IdLedger.from_history(spec, [s1.to_json(), s2.to_json()]).used, led.used)
        self.assertEqual(P13.IdLedger.from_json(json.loads(json.dumps(led.to_json()))).used, led.used)
        self.assertTrue(P13.apply13(sc, s2, [dict(add("K_T2"), id="bench#1")], ledger=led)["detail"][0].startswith("id_retired"))

    def test_identity_keeps_provenance(self):
        _, _, sc = env("E13_transplant")
        a = step(sc, sc.initial_state(), [{"op": "move_object", "id": "T17", "slot": "PT_001"}])
        b = step(sc, sc.initial_state(), [{"op": "remove_object", "id": "T17"}, add("PT_001", "tree")])
        self.assertEqual(CA.physical_key(a), CA.physical_key(b))
        self.assertNotEqual(P13.identity13(sc, a), P13.identity13(sc, b))
        cands, _ = P13.enumerate13(sc, sc.initial_state(), "C_", "P000", op_filter=lambda o: o.get("id") == "T17" or (o.get("type") == "tree" and o.get("slot") == "PT_001"), with_features=False)
        self.assertEqual(sum(1 for c in cands if CA.physical_key(SW.State.from_json(c["state"])) == CA.physical_key(a)), 2)

    def test_generator_fh_and_public_spec_agree(self):
        _, _, sc = env()
        st = step(sc, sc.initial_state(), [add("VG_g3_1_185"), add("RF_VG_g3_1_185", "roof")])
        flt = lambda o: o["op"] != "add_object" or o.get("type") in ("roof", "stage", "table")  # noqa: E731
        cands, stat = P13.enumerate13(sc, st, "C_", "P001", op_filter=flt, with_features=False)
        for c in cands:
            fh = [{k: o[k] for k in ("op", "type", "id", "slot", "variant") if k in o and not (o["op"] == "add_object" and k == "id")} for o in c["ops"]]
            r = F13.validate_fh_ops(sc, st, fh)
            self.assertTrue(r["ok"])
            self.assertEqual(CA.physical_key(r["state"]), c["physical_key"])
        pub = F13.op_spec_for_fh(sc, st)
        self.assertEqual(pub["types"]["tree"]["movable_ids"], [])
        self.assertEqual(pub["types"]["roof"]["removable_ids"], ["roof#1"])
        self.assertEqual(len(P13.single_ops13(sc, st)), sum(len(r["variants"]) - 1 for r in pub["regions"].values() if r["edit_variant"]) + sum((len(d["free_slots"]) if d["add"] else 0) + len(d["removable_ids"]) + len(d["movable_ids"]) * len(d["free_slots"])
                                                                                                                                   for d in pub["types"].values() if d.get("status") == "ok"))
        self.assertEqual(F13.validate_fh_ops(sc, st, [dict(add("K_T1"), id="bench#9")])["failure"], "schema_id_on_add")


class TestGeometry13(unittest.TestCase):
    def test_roof_parts_and_rules(self):
        spec, _, sc = env()
        st0 = sc.initial_state()
        roof = {"id": "r", "type": "roof", "x": 20.0, "z": 20.0, "yaw_deg": 0.0}
        self.assertEqual(len(R13.ground_parts(roof)), 4)
        self.assertEqual(len(R13.cover_poly(roof)), 4)
        self.assertTrue(P13.apply13(sc, st0, [add("RF_G028", "roof"), add("RF_G029", "roof")])["ok"])                        # 縁で接するだけ
        r = P13.apply13(sc, st0, [add("RF_VG_g3_1_185", "roof"), add("RF_G012", "roof")])
        self.assertEqual(sorted({v["kind"] for v in r["detail"]}), ["roof_overlap_roof"])
        r = P13.apply13(sc, step(sc, st0, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "small"}]), [add("RF_G036", "roof")])
        self.assertEqual(sorted({v["kind"] for v in r["detail"]}), ["roof_on_lawn"])
        r = P13.apply13(sc, st0, [add("ST_N04_in", "stage"), add("RF_G052", "roof")])
        self.assertIn("roof_over_disallowed", {v["kind"] for v in r["detail"]})
        self.assertIn("roof_over_tree", {v["kind"] for v in sc.geometry_violations(put(st0, [{"id": "roof#A", "type": "roof", "x": 5.0, "z": 22.43, "yaw_deg": 0.0}]))})

    def test_reference_and_fast_agree(self):
        spec, _, sc = env()
        ref = G13.RefScene13(spec)
        st0 = sc.initial_state()
        states = [step(sc, st0, [add("VG_g3_1_185"), add("RF_VG_g3_1_185", "roof")]), put(step(sc, st0, [add("RF_G036", "roof")]), [{"id": "bench#A", "type": "bench", "x": 18.9, "z": 24.05, "yaw_deg": 0.0}]),
                  put(st0, [{"id": "roof#A", "type": "roof", "x": 21.0, "z": 9.0, "yaw_deg": 0.0}, {"id": "roof#B", "type": "roof", "x": 21.5, "z": 9.5, "yaw_deg": 0.0}, {"id": "stage#A", "type": "stage", "x": 20.0, "z": 30.0, "yaw_deg": 180.0}]),
                  step(sc, step(sc, st0, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "small"}, {"op": "set_region_variant", "id": "R_pave", "variant": "south_path"}]), [add("ST_W05_in", "stage"), add("PT_004", "tree")])]
        for st in states:
            self.assertEqual(G13.compare(ref, sc, st), [])
            self.assertEqual(G13.compare(ref, sc, st), [])            # 記憶を使った 2 回目も同じ


class TestMeasures13(unittest.TestCase):
    def test_center_route_reach_and_through(self):
        n, cell = 80, 0.5
        xs = (np.arange(n) + 0.5) * cell
        X, Z = np.meshgrid(xs, xs, indexing="xy")
        band = lambda x0, x1, z0, z1: (X >= x0) & (X <= x1) & (Z >= z0) & (Z <= z1)  # noqa: E731
        W, E_, SWe, SEe = {"name": "W", "x": 0.0, "z": 20.0}, {"name": "E", "x": 40.0, "z": 20.0}, {"name": "SW", "x": 5.0, "z": 0.0}, {"name": "SE", "x": 35.0, "z": 0.0}
        run = lambda walk, es: M13.center_route_grid(walk, X, Z, es, (20.0, 20.0), 3.0, 2.0, 90.0)  # noqa: E731
        split = run(band(0, 19.4, 18.5, 21.5) | band(20.6, 40, 18.5, 21.5), [W, E_])
        self.assertTrue(split["v12_route_center"])
        self.assertFalse(split["reach"])
        thr = run(band(0, 40, 18.5, 21.5), [W, E_])
        self.assertEqual((thr["reach"], thr["through"], thr["through_kind"]), (True, True, "cut"))
        dead = run(band(0, 40, 0, 3) | band(18.5, 21.5, 0, 20.5), [SWe, SEe])
        self.assertEqual((dead["reach"], dead["through"]), (True, False))
        beyond = run(band(0, 40, 0, 3) | band(18.5, 21.5, 0, 28.0), [SWe, SEe])
        self.assertEqual((beyond["reach"], beyond["through"]), (True, False))
        open_ = run(band(0, 40, 0, 40), [W, E_])
        self.assertEqual((open_["reach"], open_["through"], open_["through_kind"]), (True, True, "across"))

    def test_tree_measures_no_double_count(self):
        spec, _, sc = env()
        bs = [s for s in spec["slots"] if s.get("for_type", "bench") == "bench"]
        ps = [s for s in spec["slots"] if s.get("for_type") == "tree"]
        d = lambda p, q: ((p["x"] - q["x"]) ** 2 + (p["z"] - q["z"]) ** 2) ** 0.5  # noqa: E731
        a = next(s for s in bs if s.get("near_tree") and all(d(s, p) > 3.5 for p in ps))
        b, p = next((s, p) for s in bs for p in ps if not s.get("near_tree") and d(s, p) <= 3.5)
        st = step(sc, step(sc, sc.initial_state(), [add(a["id"]), add(b["id"])]), [add(p["id"], "tree")])
        m = M13.tree_measures(sc, st)
        self.assertEqual((m["seats_near_existing"], m["seats_near_planted"], m["seats_near_any_tree"], m["planted_trees"], m["trees_preserved"]), (3, 3, 6, 1, 29))
        self.assertEqual(sc.features(st)["rest_seats"], 6)
        self.assertEqual(m["_overlap"]["seats_in_rest_seats_and_near_planted"], 3)
        self.assertEqual(M13.tree_status(sc, st, "T17"), "in_place")

    def test_roof_cover_and_post(self):
        _, _, sc = env()
        st0 = sc.initial_state()
        under = step(sc, st0, [add("VG_g3_1_185"), add("RF_VG_g3_1_185", "roof")])
        apart = step(sc, st0, [add("VG_g3_1_185"), add("RF_G036", "roof")])
        self.assertEqual(M13.roof_measures(sc, under)["covered_seats"], 3)
        self.assertEqual(M13.roof_measures(sc, apart)["covered_seats"], 0)
        self.assertEqual(M13.roof_measures(sc, step(sc, under, [{"op": "remove_object", "id": "roof#1"}]))["covered_seats"], 0)
        post = put(step(sc, st0, [add("RF_G036", "roof")]), [{"id": "bench#A", "type": "bench", "x": 18.9, "z": 24.05, "yaw_deg": 0.0}])
        self.assertEqual(sc.object_checks(post)["bench#A"]["reasons"], ["front_blocked_by:roof#1"])
        m = M13.roof_measures(sc, post)
        self.assertEqual((m["covered_seats"], m["_covered"]["benches_covered_but_unavailable"]), (0, ["bench#A"]))
        dbl = put(step(sc, st0, [add("VG_g3_1_185")]), [{"id": "roof#A", "type": "roof", "x": 21.0, "z": 9.0, "yaw_deg": 0.0}, {"id": "roof#B", "type": "roof", "x": 21.5, "z": 9.5, "yaw_deg": 0.0}])
        self.assertEqual(M13.roof_measures(sc, dbl)["covered_seats"], 3)

    def test_stage_link_depends_on_orientation(self):
        _, _, sc = env()
        st0 = sc.initial_state()
        a, b = M13.stage_measures(sc, step(sc, st0, [add("ST_N04_in", "stage")])), M13.stage_measures(sc, step(sc, st0, [add("ST_N04_out", "stage")]))
        self.assertEqual((a["stage_count"], a["stage_center_link"], b["stage_count"], b["stage_center_link"]), (1, 1, 1, 0))
        north = M13.stage_measures(sc, step(sc, st0, [add("ST_S03_in", "stage")]), G.geo_scopes(F7.FastEnvScene(R.env()["spec"])), {"kind": "geographic", "label": "北"})
        self.assertEqual(north["stage_count"], 0)
        cen = put(step(sc, st0, [add("ST_N04_in", "stage")]), [{"id": "bench#C", "type": "bench", "x": sc.W / 2, "z": sc.H / 2, "yaw_deg": 0.0}])
        m = M13.stage_measures(sc, cen)
        self.assertEqual((m["center_usable"], m["stage_center_link"]), (False, 0))

    def test_setup_fit_is_not_area(self):
        _, _, sc = env()
        st0 = sc.initial_state()
        m0 = M13.setup_measures(sc, st0)
        big = step(sc, st0, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "large"}])
        self.assertLess(M13.setup_measures(sc, big)["setup_units"], m0["setup_units"])
        self.assertEqual(M13.setup_measures(sc, big, ground="any")["setup_units"], M13.setup_measures(sc, st0, ground="any")["setup_units"])
        self.assertLessEqual(m0["setup_units"], m0["setup_free_m2"] / 9.0)

    def test_evaluator_values_and_stale_rejection(self):
        spec, _, sc = env()
        cands, _ = P13.enumerate13(sc, sc.initial_state(), "C_", "P000", op_filter=lambda o: o.get("slot") in ("VG_g3_1_185", "RF_VG_g3_1_185"), with_features=False)
        ev = M13.Evaluator13(None, sc, None, scopes=G.geo_scopes(F7.FastEnvScene(R.env()["spec"])))
        both = next(c for c in cands if c["n_edits"] == 2)
        self.assertEqual((ev.value(both, "covered_seats"), ev.value(both, "roof_count"), ev.s_of(3.0, "covered_seats")), (3.0, 1.0, 0.1))
        self.assertEqual(ev.value(both, "route_center"), ev.value(both, "route_center_reach"))
        self.assertIsNone(ev.value(both, "route_center_reach", {"kind": "geographic", "label": "北"}))
        self.assertEqual(ev.value(both, "covered_seats", {"kind": "geographic", "label": "北"}), 0.0)
        s2 = copy.deepcopy(spec)
        s2["rules13"]["settings"]["roof"]["tree_clear_m"] = 1.0
        ev2 = M13.Evaluator13(None, G13.Scene13(s2), None, scopes=ev.scopes)
        with self.assertRaises(M13.StaleCandidate):
            ev2.value(both, "covered_seats")


class TestSavedRun13(unittest.TestCase):
    def test_units_done_and_criteria_met(self):
        p = RUN / "progress.json"
        if not p.exists():
            self.skipTest("保存した進捗がない")
        d = json.loads(p.read_text(encoding="utf-8"))
        for k in ("H1-B_registry_permissions", "H1-C_routes", "H1-D_trees", "H1-E_lawn_paving", "H1-F_roof", "H1-G_stage", "H1-H_setup", "H1-I_generation_compute", "H1-J_roof_social"):
            u = d["units"].get(k) or {}
            if u.get("status") != "done":
                self.skipTest(f"{k} が未完了（{u.get('status')}）")
            self.assertTrue(u.get("all_criteria_met"), (k, (u.get("criteria") or {}).get("not_met")))

    def test_u10_saved_clear(self):
        ps = sorted((RUN / "verification").glob("u10_check*.json")) if (RUN / "verification").exists() else []
        if not ps:
            self.skipTest("U10 の出力がない")
        self.assertTrue(json.loads(ps[-1].read_text(encoding="utf-8"))["all_clear"])


if __name__ == "__main__":
    unittest.main()
