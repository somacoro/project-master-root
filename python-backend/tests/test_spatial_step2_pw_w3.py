"""pw-dev-v3（consensus_w3）の単体テスト。API 0。v0・v2 のコードと保存結果は読むだけ。"""
import copy
import inspect
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "analysis"))

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import scenes_pw as SP  # noqa: E402
from plaza_backend.consensus_w2 import geo as G  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w3 import envs as ENVS  # noqa: E402
from plaza_backend.consensus_w3 import pipeline3 as P3  # noqa: E402
from plaza_backend.consensus_w3 import select3 as S3  # noqa: E402
from plaza_backend.consensus_w3 import slots3 as SL3  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene, polys_intersect_general  # noqa: E402
from plaza_backend.consensus_w3.extract3 import Extractor3  # noqa: E402
from plaza_backend.consensus_w3.records3 import RecordStore3, rank_weights  # noqa: E402


def _x(scene):
    return Extractor3(scene, G.geo_scopes(scene))


def _utt(rows, rname="round0"):
    return [{"person": p, "utterance_id": u, "text": t, "round": rname} for p, u, t in rows]


class BoundaryTest(unittest.TestCase):
    def test_allow_list_and_forbidden_keys(self):
        spec = SP.dev_box()
        ok = B.build_support_input(spec, _utt([("G3", "u1", "座れる場所がほしい")]))
        self.assertTrue(B.validate_support_input(ok))
        with self.assertRaises(B.BoundaryError):
            B.build_support_input(spec, [{"person": "G3", "utterance_id": "u", "text": "t", "private_weights": {}}])
        bad = copy.deepcopy(ok)
        bad["settings_public"]["truth_G3"] = 1
        with self.assertRaises(B.BoundaryError):
            P3.run_support(bad)
        bad = copy.deepcopy(ok)
        bad["evaluator_only"] = {}
        with self.assertRaises(B.BoundaryError):
            B.validate_support_input(bad)

    def test_run_support_has_only_public_input_parameter(self):
        self.assertEqual(list(inspect.signature(P3.run_support).parameters), ["inp"])
        pkg = HERE.parent / "plaza_backend" / "consensus_w3"
        for f in pkg.glob("*.py"):
            for ln in f.read_text(encoding="utf-8").splitlines():
                if ln.strip().startswith(("import ", "from ")):
                    self.assertNotIn("sakaiminami_private", ln, f.name)
                    self.assertNotIn("evaluate_w", ln, f.name)

    def test_private_swap_does_not_change_support_input_or_outputs(self):
        spec = SP.dev_box()
        fps, ins = [], []
        for priv in ({"w": 0.1, "tag": "CANARY-A"}, {"w": 0.9, "tag": "CANARY-B"}):
            ses = B.Session(spec, {"persons": ["G3", "G4"], "modes": ["A", "B"], "apply_mode": "B"})
            ses.add_utterance("G3", "u1", "座れる場所がほしい", None, "round0")
            ses.add_utterance("G4", "u2", "芝生を広くしたいです", None, "round0")
            ses.set_private("evaluator", priv)
            inp = ses.support_view()
            ins.append(B.fingerprint(inp))
            rec = P3.run_support(inp)
            self.assertEqual(B.scan_markers(inp, ["CANARY-A", "CANARY-B"]), [])
            self.assertEqual(B.scan_markers(rec, ["CANARY-A", "CANARY-B"]), [])
            fps.append(P3.fingerprint_outputs(rec)["all"])
            self.assertEqual(ses.evaluator_view()["private"], priv)          # 評価側では違いが見える（正の対照）
        self.assertEqual(ins[0], ins[1])
        self.assertEqual(fps[0], fps[1])

    def test_save_load_guards(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(B.BoundaryError):
                B.save_support(Path(d) / "a.json", {"private_setting": 1})
            B.save_support(Path(d) / "b.json", {"value": 0.41739217})
            with self.assertRaises(B.BoundaryError):
                B.load_support(Path(d) / "b.json", markers=[repr(0.41739217)])
            self.assertEqual(B.load_support(Path(d) / "b.json")["value"], 0.41739217)
            c = B.SupportCache(Path(d) / "cache")
            self.assertEqual(c.key(scene={"a": 1}, gen={"m": 2}), c.key(gen={"m": 2}, scene={"a": 1}))


class EnvGeometryTest(unittest.TestCase):
    def _spec(self):
        s = SP.dev_box()
        s["settings"]["excluded_uses"] = ["outside", "facility"]
        s["initial"]["regions"].append({"id": "R_tri", "use": "facility", "labels": [], "shape": {"type": "polygon", "pts": [[6.0, 9.0], [10.0, 9.0], [8.0, 11.9]]}})
        return s

    def test_strict_check_catches_footprint_intrusion_missed_by_center_cell(self):
        sc = EnvScene(self._spec())
        st = sc.initial_state()
        probe = {"id": "probe", "type": "bench", "x": 8.0, "z": 8.7, "yaw_deg": 0.0}      # 中心は三角形の外、外形の北側 0.1 m が三角形に入る
        tmp = SW.State(list(st.objects.values()) + [probe], list(st.regions.values()))
        self.assertFalse(sc.center_only_check(probe, tmp))
        chk = sc.object_checks(tmp)["probe"]
        self.assertFalse(chk["available"])
        self.assertTrue(any(r.startswith("on_excluded") for r in chk["reasons"]))
        self.assertTrue(any(v["kind"] == "on_excluded" for v in sc.geometry_violations(tmp)))

    def test_general_polygon_intersection(self):
        sq = [(0, 0), (2, 0), (2, 2), (0, 2)]
        self.assertTrue(polys_intersect_general(sq, [(1, 1), (3, 1), (3, 3), (1, 3)]))
        self.assertFalse(polys_intersect_general(sq, [(2, 0), (4, 0), (4, 2), (2, 2)]))       # 辺で接するだけ
        self.assertTrue(polys_intersect_general(sq, [(0.5, 0.5), (1.5, 0.5), (1.5, 1.5), (0.5, 1.5)]))   # 内包
        ell = [(0, 0), (4, 0), (4, 1), (1, 1), (1, 4), (0, 4)]                                   # 凸でない
        self.assertFalse(polys_intersect_general([(2, 2), (3, 2), (3, 3), (2, 3)], ell))
        self.assertTrue(polys_intersect_general([(0.5, 2), (1.5, 2), (1.5, 3), (0.5, 3)], ell))

    def test_slots_are_valid_and_strata_budget_holds(self):
        spec, info = ENVS.lsite_with_slots(("T", "B", "G"), per_stratum=2)
        sc = EnvScene(spec)
        st = SL3.SLT2.validity_state(sc)
        seen = {}
        for s in spec["slots"]:
            probe = {"id": "probe", "type": "bench", "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}
            tmp = SW.State(list(st.objects.values()) + [probe], list(st.regions.values()))
            self.assertTrue(sc.object_checks(tmp)["probe"]["available"], s["id"])
            self.assertEqual(sc.geometry_violations(tmp), [])
            k = SL3.stratum(s["attrs"])
            seen[k] = seen.get(k, 0) + 1
        self.assertTrue(all(v <= 2 for v in seen.values()))
        spec2, _ = ENVS.lsite_with_slots(("T", "B", "G"), per_stratum=2)
        self.assertEqual([s["id"] for s in spec["slots"]], [s["id"] for s in spec2["slots"]])
        self.assertEqual(spec["edit_permission"], ENVS.lsite()["edit_permission"])


class CandgenTest(unittest.TestCase):
    def test_generate_matches_v0_on_dev_scene(self):
        sc = SW.Scene(SP.dev_box())
        st = sc.initial_state()
        old, _ = CA.generate(sc, st, "P000", "C_")
        new, meta = CG.generate(sc, st, "N_")
        self.assertEqual([c["physical_key"] for c in old], [c["physical_key"] for c in new])
        self.assertIsNone(meta["truncated"])
        self.assertEqual(meta["n_valid"], len(old))

    def test_budget_truncation_is_recorded(self):
        sc = SW.Scene(SP.dev_box())
        new, meta = CG.generate(sc, sc.initial_state(), "N_", budget={"max_candidates": 5})
        self.assertEqual(len(new), 5)
        self.assertEqual(meta["truncated"], "max_candidates")

    def test_constructive_add_is_one_semantic_op_and_keeps_permission(self):
        spec, _ = ENVS.lsite_with_slots(("T", "B", "G"))
        before = copy.deepcopy(spec["edit_permission"])
        sc = EnvScene(spec)
        out, meta = CG.constructive_add(sc, sc.initial_state(), 4)
        self.assertEqual(spec["edit_permission"], before)
        done = [c for c in out if c["complete"]]
        self.assertTrue(done)
        for c in done:
            self.assertEqual(c["semantic_ops"], 1)
            self.assertEqual(c["change"]["objects_added"], 4)
            self.assertEqual(c["features"]["bench_count"], 6)
            self.assertEqual(c["features"]["geometry_violations"], [])
        split = next(c for c in out if c["template"] == "split_east_west")
        ews = [a["ew"] for a in split["class"]["slot_attrs"]]
        self.assertEqual(sorted(ews), ["東", "東", "西", "西"])

    def test_partial_lawn_variant_excludes_slot_boxes(self):
        spec, info = CG.partial_lawn_variants(SP.sk_center_limited())
        r = next(x for x in spec["initial"]["regions"] if x["id"] == "R_lawn_c")
        self.assertIn("large_slotsafe", r["variants"])
        self.assertLess(info[0]["area_new"], info[0]["area_source"])
        self.assertAlmostEqual(info[0]["area_new"], 208.2, places=1)          # v2 の保存値と同じ


class ExtractRecordsTest(unittest.TestCase):
    def setUp(self):
        self.sc = SW.Scene(SP.sk_split_path())
        self.X = _x(self.sc)

    def k(self, t, base="P001"):
        return self.X.extract(t, "G4", "u", base)

    def test_reaction_kinds(self):
        self.assertEqual([e["kind"] for e in self.k("次の案では座れる場所を増やしてください")], ["op_goal"])
        self.assertEqual([e["kind"] for e in self.k("芝生を元に戻してほしい")], ["restore_request"])
        self.assertEqual([e["kind"] for e in self.k("ベンチを少し減らしてでも芝生を元に戻してほしい")], ["conditional_concession", "restore_request"])
        self.assertEqual([e["kind"] for e in self.k("今回は座席より芝生を優先してほしい")], ["situational_priority"])
        e = self.k("今後も座席数より芝生の広さを重視したい")[0]
        self.assertEqual((e["kind"], e["comparison"]["preferred"], e["persistence_marker"]), ("importance_comparison", "lawn_area", True))
        self.assertEqual([e["kind"] for e in self.k("今回はこの案でよい")], ["acceptance"])
        self.assertEqual(self.k("まだ決められません")[0]["reaction"], "hold")

    def test_quantity_units_and_modes(self):
        q = self.k("ベンチを8台追加してほしい")[0]["quantity"]
        self.assertEqual((q["item"], q["mode"], q["value"], q["usable"]), ("bench_count", "delta", 8, True))
        q = self.k("合計8台にしてほしい")[0]["quantity"]
        self.assertEqual((q["item"], q["mode"]), ("bench_count", "total"))
        q = self.k("8人分の席がほしい")[0]["quantity"]
        self.assertEqual((q["item"], q["unit"], q["usable"]), ("seats", "人", False))
        q = self.k("東西に4台ずつ追加してほしい")[0]["quantity"]
        self.assertEqual((q["mode"], q["per_scope"], q["usable"]), ("per_scope_each", {"東": 4, "西": 4}, True))
        self.assertFalse(self.k("東西に4台ずつほしい")[0]["quantity"]["usable"])

    def test_multi_scope_and_undefined_place_are_not_site_wishes(self):
        ev = self.k("東西両方に座席がほしい")
        self.assertEqual([e["target"]["scope"]["label"] for e in ev], ["東", "西"])
        self.assertEqual(self.k("東西に均等に座席がほしい")[0]["evaluability"]["category"], 4)
        self.assertEqual(self.k("東か西のどちらかに座席がほしい")[0]["evaluability"]["category"], 4)
        self.assertEqual(self.k("池のそばに座席がほしい")[0]["target"]["scope"]["kind"], "unresolved")
        self.assertEqual(self.k("中央にも座席がほしい")[0]["target"]["scope"]["kind"], "unresolved")

    def _store(self, texts, **settings):
        st = RecordStore3(["G4"], settings or None)
        cls = []
        for i, t in enumerate(texts):
            for e in self.X.extract(t, "G4", f"u{i}", "P001"):
                cls.append(st.apply(dict(e, person="G4"))["class"])
        return st, cls

    def test_sufficiency_keeps_weights_and_is_superseded_by_own_request(self):
        base, _ = self._store(["芝生も座れる場所も欲しい"])
        X = Extractor3(self.sc, G.geo_scopes(self.sc), value_fn=lambda pid, item, sc: 15)
        st = RecordStore3(["G4"])
        for i, t in enumerate(["芝生も座れる場所も欲しい", "座席は今の数で十分です"]):
            for e in X.extract(t, "G4", f"u{i}", "P001"):
                st.apply(dict(e, person="G4"))
        m = st.person_model("G4", "B", "P001")
        self.assertEqual(m["weights"], base.person_model("G4", "B", "P001")["weights"])
        self.assertEqual(m["suff"], {("seats", "site"): 15})
        for e in X.extract("次の案では座れる場所を増やしてください", "G4", "u9", "P001"):
            st.apply(dict(e, person="G4"))
        self.assertEqual(st.person_model("G4", "B", "P001")["suff"], {})
        self.assertEqual(len(st.op_goals_active("P001")), 1)
        self.assertEqual(st.op_goals_active("P002"), [])               # 操作目標は今回だけ

    def test_contradiction_policies_and_rechange(self):
        seq = ["芝生も座れる場所も欲しい", "座席より芝生を重視したい", "芝生より座席を重視したい"]
        a, ca = self._store(seq)
        self.assertEqual(ca[-1], "contradiction")
        self.assertAlmostEqual(a.person_model("G4", "B")["weights"]["lawn_area"], 0.5, places=6)
        h, ch = self._store(seq, contradiction_policy="hold_new_until_confirmed")
        self.assertEqual(ch[-1], "contradiction_held")
        self.assertAlmostEqual(h.person_model("G4", "B")["weights"]["lawn_area"], 0.6333333333, places=6)
        self.assertEqual(len(h.p["G4"].lists["questions"]), 1)
        self.assertFalse(h.p["G4"].lists["questions"][0]["asked"])
        r, cr = self._store(seq + ["やっぱり座席より芝生を重視したい"])
        self.assertEqual(cr[-1], "priority_change_resolves_contradiction")
        self.assertAlmostEqual(r.person_model("G4", "B")["weights"]["lawn_area"], 0.6333333333, places=6)
        old, co = self._store(seq + ["やっぱり座席より芝生を重視したい"], rechange_resolves_contradiction=False)
        self.assertEqual(co[-1], "repeat")                                # v0・v2 の基準では矛盾が残る
        self.assertAlmostEqual(old.person_model("G4", "B")["weights"]["lawn_area"], 0.5, places=6)

    def test_unresolved_wish_is_held_and_known_weights_do_not_change(self):
        st, _ = self._store(["芝生も座れる場所も欲しい"])
        w0 = st.person_model("G4", "B")["weights"]
        st2, _ = self._store(["芝生も座れる場所も欲しい", "中央にイベントに使える広い場所がほしい", "芝生よりイベントに使える広さを重視したい"])
        m = st2.person_model("G4", "B")
        self.assertEqual(m["weights"], w0)
        self.assertEqual([h["scope_key"] for h in m["held"]], ["unresolved:中央"])
        self.assertEqual(len(m["comparisons_set_aside"]), 1)
        fb = st2.person_model("G4", "B", policy="site_fallback")
        self.assertIn("event_area", fb["weights"])                        # v2 の挙動（敷地全体で代用）は比較用に残す

    def test_situational_priority_is_this_turn_only_and_rank_weights(self):
        st, _ = self._store(["芝生も座れる場所も欲しい", "今回は座席より芝生を優先してほしい"])
        self.assertAlmostEqual(st.person_model("G4", "B", "P001")["weights"]["lawn_area"], 0.6333333333, places=6)
        self.assertAlmostEqual(st.person_model("G4", "B", "P002")["weights"]["lawn_area"], 0.5, places=6)
        w = rank_weights(["lawn_area", "seats"], [{"preferred": "lawn_area", "over": "seats"}])
        self.assertAlmostEqual(w["lawn_area"], 2 / 3, places=6)
        self.assertEqual(rank_weights(["a", "b"], []), {"a": 0.5, "b": 0.5})


class SelectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import spatial_step2_pw_v3 as V3
        cls.V3 = V3

    def test_sufficiency_and_op_goal_in_same_scoring(self):
        V3 = self.V3
        S, scene, ev, props, X = V3.ctx_for("sk_split_path")
        store = RecordStore3(["G3", "G4"])
        V3.feed(store, X, ev, props, V3.input_phase())
        V3.feed(store, X, ev, props, [{"person": p, "uid": f"x{i}", "text": t, "base": "P001"} for i, (p, t) in enumerate(V3.SUFF_CASES["C6_both_suff_G3_op_goal_east"])])
        og = store.op_goals_active("P001")
        pms = {p: store.person_model(p, "B", "P001") for p in ("G3", "G4")}
        self.assertEqual({k: v for p in pms for k, v in pms[p]["suff"].items()}, {("seats", "site"): 15})
        r = S3.score3(ev, S["c2"], pms, og, props["P001"], {"tie_rule": "candidate_order"})
        row = r["by_id"][r["chosen"]]
        self.assertEqual(row["op_unmet"], 0)
        self.assertTrue(any("suff_base" in d for ds in row["per_person"]["G4"]["detail"].values() for d in ds))
        east = {"kind": "geographic", "label": "東"}
        self.assertGreater(ev.value(S["by_id"][r["chosen"]], "seats", east), ev.value(props["P001"], "seats", east))

    def test_tie_rule_is_order_independent(self):
        sc = SW.Scene(SP.dev_box())
        st = sc.initial_state()
        cands, _ = CG.generate(sc, st, "N_")
        ev = S3.Evaluator3(sc, sc.normalization())
        pms = {"G4": {"weights": {"seats": 1.0}}}
        base = cands[0]
        keys = set()
        for seed in (None, 1, 2, 3):
            cs = [dict(c) for c in cands]
            if seed is not None:
                random.Random(seed).shuffle(cs)
                for i, c in enumerate(cs):
                    c["order"] = i
            r = S3.score3(ev, cs, pms, None, base)
            keys.add({c["cand_id"]: c for c in cs}[r["chosen"]]["physical_key"])
        self.assertEqual(len(keys), 1)

    def test_goal_status_types(self):
        sc = SW.Scene(SP.dev_box())
        st = sc.initial_state()
        cands, _ = CG.generate(sc, st, "N_")
        ev = S3.Evaluator3(sc, sc.normalization())
        base = cands[0]
        add1 = next(c for c in cands if c["features"]["bench_count"] == base["features"]["bench_count"] + 1)
        g_delta = {"target": {"item": "bench_count", "scope": None}, "goal_type": "quantity", "quantity": {"value": 1, "unit": "台", "mode": "delta"}, "usable": True}
        g_total = {"target": {"item": "bench_count", "scope": None}, "goal_type": "quantity", "quantity": {"value": 2, "unit": "台", "mode": "total"}, "usable": True}
        g_rest = {"target": {"item": "lawn_area", "scope": None}, "goal_type": "restore", "target_value": base["features"]["lawn_area"], "usable": True}
        g_bad = {"target": {"item": "seats", "scope": None}, "goal_type": "quantity", "quantity": {"value": 8, "unit": "人", "mode": "capacity_unresolved"}, "usable": False}
        self.assertTrue(S3.goal_status(ev, g_delta, add1, base, 1e-6)["met"])
        self.assertFalse(S3.goal_status(ev, g_delta, base, base, 1e-6)["met"])
        self.assertTrue(S3.goal_status(ev, g_total, base, base, 1e-6)["met"])
        self.assertTrue(S3.goal_status(ev, g_rest, base, base, 1e-6)["met"])
        self.assertNotIn("met", S3.goal_status(ev, g_bad, base, base, 1e-6))


class PipelineSakaiTest(unittest.TestCase):
    def test_v2_reproduction_settings_keep_v2_facts(self):
        import spatial_step2_pw_v3 as V3
        base = ENVS.sakai_base()
        norm = EnvScene(base).normalization()
        inp = B.build_support_input(base, V3.sakai_utterances(), settings_public=V3.sakai_settings(norm, tie_rule="candidate_order", policy="site_fallback"))
        rec = P3.run_support(inp)
        r1, r2 = rec["rounds"]
        self.assertEqual(r1["chosen"]["ops_text"], "R_lawn_c→large、+bench#1@K_T1")
        self.assertEqual(r2["chosen"]["ops_text"], "+bench#2@K_T2、+bench#3@K_T3")
        self.assertEqual([r2["regional_before"]["西"]["rest_seats"], r2["regional_after"]["西"]["rest_seats"]], [3, 9])
        self.assertEqual([r2["regional_before"]["東"]["rest_seats"], r2["regional_after"]["東"]["rest_seats"]], [0, 0])
        self.assertEqual(r2["regional_after"]["中央"]["event_M1"], 726.25)
        self.assertTrue(all(r["selection"]["A"]["chosen"] == r["selection"]["B"]["chosen"] for r in rec["rounds"]))


if __name__ == "__main__":
    unittest.main()
