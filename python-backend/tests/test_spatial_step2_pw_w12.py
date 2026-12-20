"""pw-dev-v12 の単体テスト（送信なし。PLAZA_API_DISABLED=1）。

  規則と統合設定（既定は v11 と同じ、プロファイル）、編集権限（生成器と検証の一致、権限外の拒否、名指しの対象）、
  新しい種類（E12 の置き場、固定範囲・尺度の不変、交流の場・新植の近くの席・動線の判定、舗装と芝生の重なり）、
  解釈（新しい項目、間接的な比較の保留、「移すなら」の対象が未確定の時の保留）、有効期間（移動して戻る・削除と再追加）、
  FH（入力の境界、出力の検証、適用、保存と再開）、交換関係の判定の分離、保存した診断の要約の照合。
候補集合（作業用の場所）には依存しない。保存した要約がない時は、その照合だけを飛ばす。
"""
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
import spatial_step2_pw_v12 as V12  # noqa: E402
import spatial_step2_pw_v12_checks as CK  # noqa: E402

sys.argv = _ARGV
import numpy as np  # noqa: E402

from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w7 import fast7 as F7  # noqa: E402
from plaza_backend.consensus_w11 import env11 as E11  # noqa: E402
from plaza_backend.consensus_w11 import pipeline11 as P11  # noqa: E402
from plaza_backend.consensus_w11.rules11 import RULES11_OFF  # noqa: E402
from plaza_backend.consensus_w12 import conditions12 as CD12  # noqa: E402
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w12 import fh12 as FH  # noqa: E402
from plaza_backend.consensus_w12 import interpret12 as I12  # noqa: E402
from plaza_backend.consensus_w12 import objects12 as O12  # noqa: E402
from plaza_backend.consensus_w12 import permissions12 as PM  # noqa: E402
from plaza_backend.consensus_w12 import pipeline12 as P12  # noqa: E402
from plaza_backend.consensus_w12.rules12 import RULES12_NEW, RULES12_OFF, is_v11_equivalent, rules12, v11_part  # noqa: E402

R, V7, V9, V11 = V12.R, V12.V7, V12.V9, V12.V11
_C = {}


def e12():
    if "e12" not in _C:
        spec, meta = O12.build_e12(R.env()["spec"])
        _C["e12"] = (spec, meta, F7.FastEnvScene(spec))
    return _C["e12"]


def slot(spec, for_type, family=None, i=0):
    return [s for s in spec["slots"] if s.get("for_type", "bench") == for_type and (family is None or s.get("family") == family)][i]


def add(s, t):
    return {"op": "add_object", "type": t, "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s.get("yaw_deg", 0.0)}


class Rules(unittest.TestCase):
    def test_defaults_equal_v11(self):
        r = rules12()
        self.assertTrue(is_v11_equivalent(r))
        self.assertEqual(v11_part(r), RULES11_OFF)
        self.assertEqual({k: r[k] for k in RULES12_NEW}, RULES12_NEW)

    def test_new_values_map_to_v11(self):
        r = rules12(add_place="cond_or_hold", cond_valid="until_moved_chain")
        self.assertEqual((v11_part(r)["add_place"], v11_part(r)["cond_valid"]), ("action_cond", "v10"))
        self.assertFalse(is_v11_equivalent(r))
        with self.assertRaises(ValueError):
            rules12(add_place="everywhere")

    def test_profiles_are_valid_and_describe_changes(self):
        for name in C12.PROFILES:
            p = C12.profile(name)
            self.assertIn("changed_from_v6", p["describe"])
        self.assertIn("object_items", C12.profile("int12_base")["describe"]["changed_from_v6"])


class Permissions(unittest.TestCase):
    def test_generator_outputs_pass_validator(self):
        spec, meta, sc = e12()
        st = sc.initial_state()
        cands, m = PM.enumerate12(sc, st, "E12", "T_", "P000", budget={"max_candidates": 400})
        self.assertEqual(m["excluded"]["not_permitted"], 0)
        for c in cands:
            self.assertTrue(PM.check(sc, st, c["ops"], "E12")["ok"])

    def test_rejections(self):
        spec, meta, sc = e12()
        st = sc.initial_state()
        bs = [s for s in spec["slots"] if s.get("for_type", "bench") == "bench"][:3]
        tree0 = next(o for o in st.objects.values() if o["type"] == "tree")
        self.assertFalse(PM.check(sc, st, [add(b, "bench") for b in bs], "E12")["ok"])
        self.assertFalse(PM.check(sc, st, [{"op": "remove_object", "id": tree0["id"]}], "E12")["ok"])
        self.assertFalse(PM.check(sc, st, [add(bs[0], "tree")], "E12")["ok"])
        self.assertFalse(PM.check(sc, st, [{"op": "add_object", "type": "bench", "x": 1.0, "z": 1.0}], "E12")["ok"])
        self.assertFalse(PM.check(sc, st, [add(slot(spec, "table"), "table")], "P2")["ok"])
        self.assertTrue(PM.check(sc, st, [add(slot(spec, "tree"), "tree")], "E12")["ok"])

    def test_typed_exception_requires_named_target(self):
        spec, meta, sc = e12()
        st = sc.initial_state()
        b = [s for s in spec["slots"] if s.get("for_type", "bench") == "bench"]
        s1, _ = SW.apply_edits(sc, st, PM.assign_ids(st, [add(b[0], "bench")]))
        ops = [{"op": "move_object", "id": "bench#1", "slot": b[1]["id"], "x": b[1]["x"], "z": b[1]["z"], "yaw_deg": b[1]["yaw_deg"]}, add(b[2], "bench"), add(b[3], "bench")]
        self.assertTrue(PM.check(sc, s1, PM.assign_ids(s1, ops), "P2+T3mva", named=["bench#1"])["ok"])
        self.assertFalse(PM.check(sc, s1, PM.assign_ids(s1, ops), "P2+T3mva", named=[])["ok"])


class Objects(unittest.TestCase):
    def test_e12_keeps_fixed_scopes_and_norm(self):
        spec, meta, sc = e12()
        env_r2 = V11.public_env()
        env12 = E11.PublicEnv11(spec, R.env()["settings"], name="E12")
        self.assertEqual(B.canonical(E11.SF10._scopes_json(env_r2.scopes)), B.canonical(E11.SF10._scopes_json(env12.scopes)))
        self.assertEqual(env_r2.norm, env12.norm)
        self.assertGreater(meta["n_slots"]["tree"], 0)
        self.assertGreater(meta["n_slots"]["table"], 0)

    def test_planting_slots_respect_rules(self):
        spec, meta, sc = e12()
        x0, z0, x1, z1 = O12._scopes_center_rect(spec)
        trees = [o for o in spec["initial"]["objects"] if o["type"] == "tree"]
        for s in [s for s in spec["slots"] if s.get("for_type") == "tree"]:
            self.assertFalse(x0 <= s["x"] <= x1 and z0 <= s["z"] <= z1)
            self.assertGreaterEqual(min(np.hypot(s["x"] - t["x"], s["z"] - t["z"]) for t in trees), O12.SET["planting"]["min_dist_existing_tree_m"] - 1e-9)

    def test_social_spot_needs_two_facing_benches(self):
        spec, meta, sc = e12()
        st = sc.initial_state()
        t = slot(spec, "table")
        base = next(s for s in spec["slots"] if s["id"] == t["paired_bench_slot"])
        face = next(s for s in spec["slots"] if s["id"] == "FB_" + base["id"])
        s1, _ = SW.apply_edits(sc, st, PM.assign_ids(st, [add(base, "bench"), add(t, "table")]))
        self.assertEqual(O12.object_measures(sc, s1)["social_spots"], 0)
        self.assertEqual(O12.object_measures(sc, s1)["table_count"], 1)
        s2, _ = SW.apply_edits(sc, s1, PM.assign_ids(s1, [add(face, "bench")]))
        m = O12.object_measures(sc, s2)
        self.assertEqual((m["social_spots"], m["social_seats"]), (1, 6))

    def test_paving_overlap_and_routes(self):
        spec, meta, sc = e12()
        st = sc.initial_state()
        s1, _ = SW.apply_edits(sc, st, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "large"}, {"op": "set_region_variant", "id": "R_pave", "variant": "center_ns"}])
        self.assertTrue(any(v["kind"] == "paving_lawn_overlap" for v in O12.violations12(sc, s1)))
        s2, _ = SW.apply_edits(sc, st, [{"op": "set_region_variant", "id": "R_pave", "variant": "center_ns"}])
        self.assertFalse(O12.violations12(sc, s2))
        from plaza_backend.consensus_w9 import surface9 as SF9
        r = O12.routes(sc, s2, surface_model=SF9.SurfaceModel(sc))
        self.assertTrue(r["route_center"] and r["route_center_paved"])
        s3, _ = SW.apply_edits(sc, st, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "large"}])
        r3 = O12.routes(sc, s3, surface_model=SF9.SurfaceModel(sc))
        self.assertFalse(r3["route_center"])
        self.assertTrue(r3["connect"]["all_connected"])

    def test_planted_vs_existing_tree_seats(self):
        d = CK.w5_direct_tree()
        self.assertTrue(all(d["criteria"].values()))


class Interpretation(unittest.TestCase):
    def test_object_items_and_fulltext(self):
        r = I12.read_objects_fulltext("南にテーブルとベンチで集まれる場所があるといい。真ん中を通り抜けられる道がほしい。")
        self.assertEqual(sorted(x["item"] for x in r), ["route_center", "social_spots"])
        self.assertEqual(I12.read_objects_fulltext("ベンチを東へ移してほしい"), [])

    def test_indirect_is_held(self):
        h = I12.read_indirect("芝生を削ってまで席を増やさなくていい")
        self.assertEqual(len(h), 1)
        self.assertEqual((h[0]["a"], h[0]["b"]), ("lawn_area", "seats"))
        self.assertEqual(len(h[0]["candidates"]), 3)

    def test_unresolved_cond_target_is_held(self):
        res = CK.w2_unresolved()
        self.assertTrue(all(res["criteria"].values()))


class Validity(unittest.TestCase):
    def test_chain_rules(self):
        props = {"P002": {"state": {"objects": [{"id": "b", "x": 1.0, "z": 1.0}]}}, "P003": {"state": {"objects": [{"id": "b", "x": 5.0, "z": 1.0}]}},
                 "P004": {"state": {"objects": [{"id": "b", "x": 1.0, "z": 1.0}]}}, "P005": {"state": {"objects": []}}, "P006": {"state": {"objects": [{"id": "b", "x": 9.0, "z": 9.0}]}}}
        cx = {"props": props, "order": ["P001", "P002", "P003", "P004", "P005", "P006"]}
        um = rules12(cond_valid="until_moved")
        umc = rules12(cond_valid="until_moved_chain")
        self.assertTrue(CD12.validity12("P002", "b", "P004", um, cx)[0])               # v11: 戻ると再び有効（誤り）
        self.assertFalse(CD12.validity12("P002", "b", "P004", umc, cx)[0])             # v12: 一度動いたら有効にしない
        self.assertFalse(CD12.validity12("P002", "b", "P006", umc, cx)[0])             # 途中でなくなった
        te = rules12(cond_valid="this_turn_explicit")
        self.assertFalse(CD12.validity12("P002", "b", "P003", te, cx, explicit=False)[0])
        props2 = dict(props, P003={"state": {"objects": [{"id": "b", "x": 1.0, "z": 1.0}]}})
        self.assertTrue(CD12.validity12("P002", "b", "P003", te, dict(cx, props=props2), explicit=True)[0])


class FHTests(unittest.TestCase):
    def test_parse_and_apply(self):
        sc = F7.FastEnvScene(R.env()["spec"])
        st = sc.initial_state()
        out, err = FH.parse_output(json.dumps({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "K_T25"}]}))
        self.assertIsNone(err)
        r = FH.apply_output(sc, st, out, "P2")
        self.assertTrue(r["ok"])
        self.assertEqual(sum(1 for o in r["state"].objects.values() if o["type"] == "bench"), 1)
        self.assertEqual(FH.parse_output("{bad")[1], "invalid_json")
        bad, _ = FH.parse_output(json.dumps({"status": "proposed", "ops": [{"op": "remove_object", "id": "T1"}]}))
        self.assertFalse(FH.apply_output(sc, st, bad, "P2")["ok"])

    def test_input_boundary(self):
        sc = F7.FastEnvScene(R.env()["spec"])
        inp = FH.public_input(sc.spec, sc.initial_state(), [], [], "P2", 0, "P000")
        self.assertTrue(FH.check_input(inp)["ok"])
        self.assertFalse(FH.check_input(dict(inp, weights={"a": 1}))["ok"])
        self.assertFalse(FH.check_input(dict(inp, history=[{"private_note": "x"}]))["ok"])


class Tradeoff(unittest.TestCase):
    def test_opposite_and_joint_max_are_separate(self):
        S = np.array([[1.0, 1.0], [0.9, 0.5], [0.5, 0.9]])
        t = V12.tradeoff2(S, ["a", "b"], np.arange(3), ["x", "y", "z"])[0]
        self.assertTrue(t["opposite_exists"])
        self.assertTrue(t["joint_max_exists"])
        S2 = np.array([[1.0, 0.5], [0.5, 1.0]])
        t2 = V12.tradeoff2(S2, ["a", "b"], np.arange(2), ["x", "y"])[0]
        self.assertTrue(t2["opposite_exists"] and not t2["joint_max_exists"])
        S3 = np.array([[1.0, 1.0], [0.5, 0.5]])
        self.assertFalse(V12.tradeoff2(S3, ["a", "b"], np.arange(2), ["x", "y"])[0]["opposite_exists"])


class Pipeline(unittest.TestCase):
    def test_default_rules_same_as_v11(self):
        inp = V7.support_input_full("r2B", 3)
        a = P12.run_support12(inp, rules={}, raw_outputs=V9.raw_outputs("r2B"), event_source="reinterpret", select=False)
        b = P11.run_support11(inp, rules={}, raw_outputs=V9.raw_outputs("r2B"), event_source="reinterpret", select=False)
        for x, y in zip(a["rounds"], b["rounds"]):
            self.assertEqual(B.canonical(x["records_after"]), B.canonical(y["records_after"]))


class SavedSummaries(unittest.TestCase):
    def _load(self, *parts):
        p = V12.RUN12.joinpath(*parts)
        if not p.exists():
            self.skipTest(f"{p.name} がない")
        return V12.load(p)

    def test_w1(self):
        d = self._load("recheck", "w1_summary.json")
        self.assertTrue(d["a"]["all_13_columns_equal"] and d["a"]["derived_same"] and d["a"]["base_path"]["same"])
        self.assertTrue(all(d["c"].values()))
        t5 = d["b"]["round5"]["tradeoff_in_tier"]["G4"][0]
        self.assertTrue(t5["opposite_exists"] and t5["joint_max_exists"])

    def test_criteria_units(self):
        for parts in (("perm", "w3_permissions.json"), ("records", "w2_records.json"), ("objects", "w5_objects.json"), ("weights", "w6_utterances_weights.json"), ("fh", "w8_fh.json"), ("integration", "w9_fixed_history.json")):
            d = self._load(*parts)
            self.assertTrue(d["all_criteria_met"], parts)

    def test_w4_composite(self):
        d = self._load("composite", "w4_summary.json")
        self.assertEqual(d["pools"]["composite"], 42780)
        self.assertGreater(d["joint"]["composite_only"]["combos"]["J1&J2&J7&J8"], 0)

    def test_u10(self):
        self.assertTrue(self._load("u10", "u10_check.json")["all_clear"])


if __name__ == "__main__":
    unittest.main()
