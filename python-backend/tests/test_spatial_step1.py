"""空間的共有配置・ステップ1（plaza_backend/spatial）のテスト。API を使わない。

python -m unittest tests.test_spatial_step1 -v（python-backend で実行）
"""
import copy
import math
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from plaza_backend.geometry import world_footprint
from plaza_backend.spatial import evaluate as EV
from plaza_backend.spatial import extract as EX
from plaza_backend.spatial import geom
from plaza_backend.spatial import preference as PF
from plaza_backend.spatial import reconstruct as RC
from plaza_backend.spatial import relations as RL
from plaza_backend.spatial import render as RD
from plaza_backend.spatial import spec as SP

ANCH = [{"id": "T1", "type": "tree", "x": 6.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 14.0, "z": 5.0}]
FAST = {"starts": 16, "iters": 350}


def _spec(n=3):
    return SP.build_public_spec(ANCH, [{"type": "bench", "count": n, "interchangeable": True}])


def _truth():
    return [dict(a, role="anchor", yaw_deg=None) for a in ANCH] + [
        {"id": "b1", "type": "bench", "role": "movable", "x": 6.0, "z": 7.4, "yaw_deg": 180.0},
        {"id": "b2", "type": "bench", "role": "movable", "x": 11.3, "z": 2.6, "yaw_deg": 37.0},
        {"id": "b3", "type": "bench", "role": "movable", "x": 15.6, "z": 7.8, "yaw_deg": 110.0, "draw_front": False}]


class Conventions(unittest.TestCase):
    def test_yaw_and_bearing(self):
        fx, fz = geom.front_vec(90.0)
        self.assertAlmostEqual(fx, 1.0)
        self.assertAlmostEqual(fz, 0.0, places=9)
        self.assertAlmostEqual(float(geom.bearing_deg(1.0, 0.0)), 90.0)
        self.assertAlmostEqual(float(geom.bearing_deg(0.0, -1.0)), 180.0)
        self.assertEqual(geom.sector8(44.0), "北東")
        self.assertEqual(geom.local_sector8(90.0), "右")
        self.assertAlmostEqual(geom.yaw_facing(0, 0, 0, 5), 0.0)

    def test_footprint_matches_existing_geometry(self):
        dims = {"x": 2.0, "y": 1.0, "z": 0.8}
        o = {"position_m": {"x": 3.0, "z": 4.0}, "yaw_deg": 33.0, "footprint_local_xz": [[-1, -0.4], [1, -0.4], [1, 0.4], [-1, 0.4]]}
        a = world_footprint(o)
        b = geom.footprint(3.0, 4.0, 33.0, dims)
        for p, q in zip(a, b):
            self.assertAlmostEqual(p[0], q[0])
            self.assertAlmostEqual(p[1], q[1])


class ImagePath(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.spec = _spec()
        self.img = self.d / "x.png"
        RD.render_diagram(_truth(), self.spec, self.img)

    def tearDown(self):
        self.tmp.cleanup()

    def test_pixels_to_observation(self):
        obs = EX.extract(self.img, self.spec)
        self.assertEqual(obs["status"], "ok")
        self.assertEqual(obs["issues"], [])
        ev = EV.evaluate_extraction(obs, RL.build_relations(RL.grounded_from_observation(obs, self.spec), self.spec, {"kind": "image"}),
                                    _truth(), self.spec, {"issues": []})
        self.assertTrue(ev["pass"], ev["match"])
        self.assertLess(ev["max_pos_err_m"], 0.02)
        un = [d for d in obs["objects"] if d["metric"]["front_status"] == "unresolved"]
        self.assertEqual(len(un), 1)                         # 前面帯を描かなかった b3 だけ
        self.assertIsNone(un[0]["metric"]["yaw_deg"])        # 既定値で埋めない
        self.assertAlmostEqual(geom.ang_err(un[0]["metric"]["yaw_axis_deg"], 110.0, 180.0), 0.0, delta=1.0)

    def test_metadata_and_filename_are_ignored(self):
        info = PngInfo()
        info.add_text("scene", '{"b1": {"x": 1, "z": 1}}')
        other = self.d / "dev_basic_truth_like_name.png"
        Image.open(self.img).save(other, pnginfo=info)
        a, b = EX.extract(self.img, self.spec), EX.extract(other, self.spec)
        self.assertEqual([d["metric"] for d in a["objects"]], [d["metric"] for d in b["objects"]])

    def test_public_spec_guard(self):
        bad = dict(self.spec, objects=_truth())
        with self.assertRaises(ValueError):
            EX.extract(self.img, bad)

    def test_count_mismatch_is_reported_not_filled(self):
        spec4 = _spec(4)
        obs = EX.extract(self.img, spec4)
        self.assertIn("count_mismatch:bench:expected=4:detected=3", obs["issues"])
        rs = RL.build_relations(RL.grounded_from_observation(obs, spec4), spec4, {"kind": "image"})
        rc = RC.reconstruct(rs, spec4, "metric", FAST)
        self.assertEqual(rc["inventory_unplaced"], [{"type": "bench", "missing": 1, "reason": rc["inventory_unplaced"][0]["reason"]}])
        self.assertEqual(len(rc["objects"]), 3)


class RelationsAndText(unittest.TestCase):
    def setUp(self):
        self.spec = _spec()
        self.rs = RL.build_relations(RL.grounded_from_layout(_truth(), self.spec), self.spec, {"kind": "layout_json_aux"})

    def test_no_movable_coordinates_in_relset(self):
        for o in self.rs["objects"]:
            self.assertFalse(set(o) & RC.LEAK_KEYS)

    def test_measure_matches_record_values(self):
        P = RL.lookup_from_objects(_truth())
        for r in self.rs["relations"]:
            for k, v in RL.measure_batch(r, P).items():
                q = r["quantities"][k]
                d = geom.wrap_period(float(v) - q["value"], q["period"]) if q.get("period") else float(v) - q["value"]
                self.assertLess(abs(float(d)), 1e-3, (r["type"], k))

    def test_text_uses_only_record_values(self):
        t = RL.relation_text(self.rs)
        self.assertTrue(RL.check_text(self.rs, t)["ok"])
        bad = copy.deepcopy(t)
        bad["sentences"][0]["text"] += "希望は7.5m。"
        self.assertFalse(RL.check_text(self.rs, bad)["ok"])
        bad2 = copy.deepcopy(t)
        bad2["sentences"][0]["text"] = bad2["sentences"][0]["text"].replace("。", "、南西を向く。")
        self.assertFalse(RL.check_text(self.rs, bad2)["ok"])


class ReconstructionInput(unittest.TestCase):
    def setUp(self):
        self.spec = _spec()
        self.rs = RL.build_relations(RL.grounded_from_layout(_truth(), self.spec), self.spec, {"kind": "layout_json_aux"})

    def test_roundtrip_reproduces_layout(self):
        rc = RC.reconstruct(self.rs, self.spec, "metric", FAST)
        self.assertEqual(rc["status"], "satisfied")
        ev = EV.evaluate_reconstruction(rc, self.rs, _truth(), self.spec, {}, "metric")
        self.assertTrue(ev["pass"], ev)

    def test_leak_missing_nan_rejected(self):
        a = copy.deepcopy(self.rs)
        a["objects"][-1]["x"] = 1.0
        self.assertEqual(RC.reconstruct(a, self.spec, "metric", FAST)["status"], "invalid_input")
        b = copy.deepcopy(self.rs)
        del b["relations"][0]["quantities"]["distance_m"]["metric"]["halfwidth"]
        self.assertEqual(RC.reconstruct(b, self.spec, "metric", FAST)["status"], "invalid_input")
        c = copy.deepcopy(self.rs)
        c["relations"][0]["quantities"]["distance_m"]["metric"]["center"] = float("nan")
        self.assertEqual(RC.reconstruct(c, self.spec, "metric", FAST)["status"], "invalid_input")
        d = copy.deepcopy(self.rs)
        d["relations"][0]["subject"] = "bench#99"
        self.assertEqual(RC.reconstruct(d, self.spec, "metric", FAST)["status"], "invalid_input")

    def test_contradiction_is_not_success(self):
        a = copy.deepcopy(self.rs)
        dup = copy.deepcopy(a["relations"][0])
        dup["rid"] = "r999"
        for lvl in ("metric", "coarse"):
            dup["quantities"]["distance_m"][lvl]["center"] += 3.0
        a["relations"].append(dup)
        rc = RC.reconstruct(a, self.spec, "metric", FAST)
        self.assertEqual(rc["status"], "conflict")
        self.assertIn("conflict_duplicate", {i["code"] for i in rc["issues"]})

    def test_unconstrained_object_not_placed(self):
        a = copy.deepcopy(self.rs)
        a["relations"] = [r for r in a["relations"] if "b2" not in RL._ids_of(r)]
        rc = RC.reconstruct(a, self.spec, "metric", FAST)
        self.assertEqual([u["id"] for u in rc["unplaced"]], ["b2"])
        self.assertNotIn("b2", [o["id"] for o in rc["objects"]])

    def test_geometry_violation_detected(self):
        spec = self.spec
        objs = [dict(a, yaw_deg=0.0, role="anchor") for a in ANCH] + [
            {"id": "b1", "type": "bench", "x": 6.3, "z": 5.0, "yaw_deg": 0.0, "role": "movable"},
            {"id": "b2", "type": "bench", "x": 19.5, "z": 5.0, "yaw_deg": 0.0, "role": "movable"}]
        codes = {v["code"] for v in RC.geometry_violations(objs, spec)}
        self.assertEqual(codes, {"overlap", "outside_boundary"})


class Matching(unittest.TestCase):
    def test_interchangeable_one_to_one_and_named_fixed(self):
        spec = SP.build_public_spec(ANCH, [{"type": "bench", "count": 2, "interchangeable": True},
                                           {"type": "stall", "count": 1, "ids": ["S1"], "interchangeable": False}])
        truth = [{"id": "b1", "type": "bench", "x": 3, "z": 3, "yaw_deg": 10}, {"id": "b2", "type": "bench", "x": 9, "z": 3, "yaw_deg": 200},
                 {"id": "S1", "type": "stall", "x": 15, "z": 8, "yaw_deg": 90}]
        pred = [{"id": "bench#1", "type": "bench", "x": 9, "z": 3, "yaw_deg": 200}, {"id": "bench#2", "type": "bench", "x": 3, "z": 3, "yaw_deg": 10},
                {"id": "S1", "type": "stall", "x": 15.5, "z": 8, "yaw_deg": 90}]
        m = EV.match(truth, pred, spec)
        self.assertEqual(m["mapping"], {"S1": "S1", "bench#1": "b2", "bench#2": "b1"})
        self.assertTrue(all(r["pos_err_m"] == 0 for r in m["pairs"] if r["type"] == "bench"))

    def test_yaw_mod_180_for_unresolved_front(self):
        spec = _spec(1)
        truth = [{"id": "b1", "type": "bench", "x": 3, "z": 3, "yaw_deg": 250.0, "draw_front": False}]
        pred = [{"id": "bench#1", "type": "bench", "x": 3, "z": 3, "yaw_deg": None, "yaw_axis_deg": 70.0}]
        r = EV.match(truth, pred, spec)["pairs"][0]
        self.assertEqual(r["yaw_period"], 180.0)
        self.assertAlmostEqual(r["yaw_err_deg"], 0.0)


class Preference(unittest.TestCase):
    def test_candidates_are_unconfirmed_and_owner_only(self):
        spec = _spec()
        rs = RL.build_relations(RL.grounded_from_layout(_truth(), spec), spec, {"kind": "layout_json_aux"})
        c = PF.candidates_from_relset(rs, "P1", "img-1")
        self.assertTrue(all(x["status"] == "observed_unconfirmed" and x["tolerance"]["status"] == "unknown" for x in c))
        with self.assertRaises(ValueError):
            PF.revise(c[0], action="confirm", by="P2")
        ok = PF.revise(c[0], action="confirm", by="P1", utterance_id="u1", now="t")
        self.assertEqual(ok["status"], "confirmed")
        self.assertEqual(c[0]["status"], "observed_unconfirmed")      # 元の記録は変えない
        a = PF.acceptance_record("prop1", "P1", "accept")
        self.assertNotIn("status", a)


if __name__ == "__main__":
    unittest.main()
