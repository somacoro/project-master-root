"""pw-dev-v7（consensus_w7）の単体テスト。発話は開発用の例だけ（R2 の対話・v5 の評価例の発話は使わない）。API・通信は使わない。"""
import os
import sys
import unittest
from pathlib import Path

import numpy as np

os.environ.setdefault("PLAZA_API_DISABLED", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w3 import envs as ENVS  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w5 import select5 as S5  # noqa: E402
from plaza_backend.consensus_w6 import convert6 as C6  # noqa: E402
from plaza_backend.consensus_w6.records6 import RecordStore6  # noqa: E402
from plaza_backend.consensus_w7 import context7 as CX7  # noqa: E402
from plaza_backend.consensus_w7 import fast7 as F7  # noqa: E402
from plaza_backend.consensus_w7 import interpret7 as I7  # noqa: E402
from plaza_backend.consensus_w7 import move7 as M7  # noqa: E402
from plaza_backend.consensus_w7 import reactions7 as RX7  # noqa: E402
from plaza_backend.consensus_w7 import select7 as S7  # noqa: E402
from plaza_backend.consensus_w7.records7 import RecordStore7  # noqa: E402

STORE = {"unresolved_policy": "hold_renorm", "contradiction_policy": "keep_both_and_flag"}
SETTINGS = {"persons": ["G3", "G4"], "store": STORE, "tie_rule": "tie-public-change-v1"}
NONE_SCOPE = {"type": "none", "labels": [], "logic": None, "text": None}


def E(type_, span, **kw):
    d = {"type": type_, "span": span, "item": None, "object_text": None, "object_id_text": None, "scope": dict(NONE_SCOPE), "direction": None, "quantity": None, "persistence": "persistent",
         "comparison": None, "restore": None, "concession": None, "proposal_ref": None, "condition_text": None, "change_marker": False, "understanding": "full", "unresolved": [], "topic": None}
    d.update(kw)
    return d


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec, _ = ENVS.sakai_v3()
        cls.spec = spec
        cls.cx_old = CX7.build_context7(spec, SETTINGS, [], fast=False)
        cls.cx = CX7.build_context7(spec, SETTINGS, [], fast=True)
        scene = cls.cx["scene"]
        st0 = scene.initial_state()
        slots = {s["id"]: s for s in spec["slots"]}
        ops = [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "large"}] + [
            {"op": "add_object", "type": "bench", "id": f"bench#{i + 1}", "slot": sid, "x": slots[sid]["x"], "z": slots[sid]["z"], "yaw_deg": slots[sid]["yaw_deg"]} for i, sid in enumerate(("K_T29", "K_T20", "VB_siteS_116"))]
        st1, log = SW.apply_edits(scene, st0, ops[:2])
        st1, log2 = SW.apply_edits(scene, st1, ops[2:])
        assert all(l["result"] == "applied" for l in log + log2)
        cls.p1 = [{"proposal_id": "P001", "state": st1.to_json(), "ops": ops, "base_proposal_id": "P000"}]
        cls.cx1 = CX7.build_context7(spec, SETTINGS, cls.p1, fast=True)
        cls.state1 = st1

    def utt(self, text, person="G3", uid="U1", base="P001"):
        return {"utterance_id": uid, "person": person, "text": text, "base_proposal_id": base}


class TestFast(Base):
    def test_largest_component_equals_old(self):
        rng = np.random.default_rng(3)
        for shape in ((83, 85), (9, 11), (1, 5)):
            for p in (0.0, 0.2, 0.55, 0.9, 1.0):
                for _ in range(6):
                    m = rng.random(shape) < p
                    a, b = SW.largest_component(m), F7.largest_component_fast(m)
                    self.assertEqual(a[0], b[0])
                    self.assertTrue(np.array_equal(a[1], b[1]))

    def test_tie_picks_first_component_in_scan_order(self):
        m = np.zeros((5, 8), bool)
        m[0, 5:7] = True
        m[2, 0:2] = True
        a, b = SW.largest_component(m), F7.largest_component_fast(m)
        self.assertEqual(a[0], 2)
        self.assertTrue(np.array_equal(a[1], b[1]))
        self.assertTrue(b[1][0, 5])

    def test_features_and_scoped_lawn_equal_old(self):
        old, new = self.cx_old["scene"], self.cx["scene"]
        for st in (old.initial_state(), self.state1):
            fo, fn = old.features(st), new.features(st)
            for k in ("lawn_area", "lawn_total_m2", "event_area", "seats", "rest_seats", "bench_count", "benches_unavailable", "geometry_violations"):
                self.assertEqual(fo[k], fn[k])
            self.assertTrue(np.array_equal(fo["_masks"]["event_cc"], fn["_masks"]["event_cc"]))
            self.assertEqual(old.features(st, lawn_scope={"R_lawn_c"})["lawn_area"], new.lawn_area_scoped(st, {"R_lawn_c"}))

    def test_candidate_set_and_scores_equal_old(self):
        gen = lambda cx: CG.generate(cx["scene"], cx["scene"].initial_state(), "P001_", 1, None, "P000")[0]  # noqa: E731
        co, cn = gen(self.cx_old), gen(self.cx)
        self.assertEqual(CA.candidate_set_hash(co), CA.candidate_set_hash(cn))
        pms = {"G4": {"weights": {"lawn_area": 1.0}, "subs": {"lawn_area": [{"wish_id": "w", "scope": {"kind": "use_region", "region_ids": ["R_lawn_c"], "label": "中央"}, "scope_key": "use:R_lawn_c"}]}, "suff": {}},
               "G3": {"weights": {"seats": 0.5, "rest_seats": 0.5}, "subs": {"seats": [{"wish_id": "a", "scope": None, "scope_key": "site"}],
                                                                            "rest_seats": [{"wish_id": "b", "scope": {"kind": "geographic", "label": "東"}, "scope_key": "geo:東"}]}, "suff": {}}}
        ro = S5.score5(self.cx_old["ev"], co, pms, [], co[0], {"tie_rule": "tie-public-change-v1"})
        rn = S5.score5(self.cx["ev"], cn, pms, [], cn[0], {"tie_rule": "tie-public-change-v1"})
        self.assertEqual(ro["chosen"], rn["chosen"])
        self.assertEqual([(x["cand_id"], x["total"], x["per_person"]["G3"]["U"], x["per_person"]["G4"]["U"]) for x in ro["rows"]],
                         [(x["cand_id"], x["total"], x["per_person"]["G3"]["U"], x["per_person"]["G4"]["U"]) for x in rn["rows"]])


class TestInterpret(Base):
    def out_rest(self, unit="席"):
        return {"evidence": [E("wish", "東と西の木の近くにそれぞれ少なくとも3席ほしい", item="rest_seats", direction="+", scope={"type": "multi", "labels": ["東", "西"], "logic": "each", "text": None},
                               quantity={"value": 3, "unit": unit, "mode": "per_scope_each"})]}

    def test_unit_seat_accepted_for_rest_seats_only_with_rule(self):
        text = "東と西の木の近くにそれぞれ少なくとも3席ほしいです"
        cx = self.cx1
        v6 = I7.validate7(self.out_rest(), text, cx["vocab"], I7.RULES_V6)
        self.assertEqual(len(v6["rejected"]), 1)
        v7 = I7.validate7(self.out_rest(), text, cx["vocab"], I7.RULES_V7)
        self.assertEqual((len(v7["rejected"]), len(v7["items"]), v7["restored"][0]["rule"]), (0, 1, "unit_seat_accepted_for_rest_seats"))
        self.assertEqual(v7["items"][0]["item"], "rest_seats")

    def test_unit_dai_is_not_converted_to_seats(self):
        text = "東と西の木の近くにそれぞれ少なくとも3台ほしいです"
        o = {"evidence": [dict(self.out_rest("台")["evidence"][0], span="東と西の木の近くにそれぞれ少なくとも3台ほしい")]}
        v7 = I7.validate7(o, text, self.cx1["vocab"], I7.RULES_V7)
        self.assertEqual((len(v7["rejected"]), len(v7["items"])), (1, 0))

    def test_min_level_per_scope_and_not_sufficiency(self):
        text = "東と西の木の近くにそれぞれ少なくとも3席ほしいです"
        cx = self.cx1
        r = I7.interpret7(self.out_rest(), self.utt(text), cx["X"], cx["vocab"], cx["order"], rules=I7.RULES_V7, scene_spec=self.spec)
        kinds = [(e["kind"], (e["target"].get("scope") or {}).get("label")) for e in r["events"]]
        self.assertEqual(sorted(kinds), [("level_goal", "東"), ("level_goal", "西"), ("wish", "東"), ("wish", "西")])
        self.assertTrue(all(e["level"] == {"bound": "min", "value": 3, "unit": "席", "source": "quantity_with_min_word"} for e in r["events"] if e["kind"] == "level_goal"))
        self.assertFalse(any(e["kind"] == "sufficiency" for e in r["events"]))

    def test_number_without_min_word_is_not_a_level(self):
        o = {"evidence": [E("wish", "広場全体で12席ほしい", item="seats", direction="+", quantity={"value": 12, "unit": "席", "mode": "total"})]}
        cx = self.cx1
        r = I7.interpret7(o, self.utt("広場全体で12席ほしいです"), cx["X"], cx["vocab"], cx["order"], rules=I7.RULES_V7, scene_spec=self.spec)
        self.assertEqual([e["kind"] for e in r["events"]], ["wish"])
        self.assertIn("数量つきの希望の目標水準", r["events"][0]["needs_clarification"])

    def test_area_minimum_read_from_span_and_maintain_floor(self):
        o = {"evidence": [E("wish", "中央に440 m²以上の芝生を設けて", item="lawn_area", direction="+", scope={"type": "label", "labels": ["中央"], "logic": None, "text": None}),
                          E("wish", "座席は今より減らしたくない", item="seats", direction="maintain")]}
        cx = self.cx1
        r = I7.interpret7(o, self.utt("中央に440 m²以上の芝生を設けて、座席は今より減らしたくないです"), cx["X"], cx["vocab"], cx["order"], rules=I7.RULES_V7, scene_spec=self.spec)
        lv = [e for e in r["events"] if e["kind"] == "level_goal"]
        self.assertEqual([(e["target"]["item"], e["level"]["bound"], e["level"]["value"]) for e in lv], [("lawn_area", "min", 440.0), ("seats", "floor_current", 9)])

    def test_either_scope_makes_no_level(self):
        o = {"evidence": [E("wish", "東か西のどちらかに少なくとも3席ほしい", item="seats", direction="+", scope={"type": "multi", "labels": ["東", "西"], "logic": "either", "text": None},
                            quantity={"value": 3, "unit": "席", "mode": "total"})]}
        cx = self.cx1
        r = I7.interpret7(o, self.utt("東か西のどちらかに少なくとも3席ほしいです"), cx["X"], cx["vocab"], cx["order"], rules=I7.RULES_V7, scene_spec=self.spec)
        self.assertFalse(any(e["kind"] == "level_goal" for e in r["events"]))

    def test_rules_off_equals_v6_conversion(self):
        o = {"evidence": [self.out_rest()["evidence"][0], E("wish", "広場全体で12席以上を確保し", item="seats", direction="+", quantity={"value": 12, "unit": "席", "mode": "total"}),
                          E("acceptance", "この案を受け入れます", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})]}
        text = "東と西の木の近くにそれぞれ少なくとも3席ほしいです。広場全体で12席以上を確保し、この案を受け入れます"
        cx = self.cx1
        a = I7.interpret7(o, self.utt(text), cx["X"], cx["vocab"], cx["order"], rules=I7.RULES_V6, scene_spec=self.spec)
        b = C6.interpret6(o, self.utt(text), cx["X"], cx["vocab"], cx["order"])
        self.assertEqual(a["events"], b["events"])

    def test_move_request_resolved_and_conditional_held(self):
        cx = self.cx1
        sc = {"type": "undefined_place", "labels": [], "logic": None, "text": "西側の芝生の縁"}
        o = {"evidence": [E("op_request", "南西の階段そばのベンチを西側の芝生の縁へ移してほしい", item=None, object_text="ベンチ", object_id_text="南西の階段そばのベンチ", scope=sc, persistence="this_turn")]}
        text = "南西の階段そばのベンチを西側の芝生の縁へ移してほしいです"
        self.assertEqual(len(I7.validate7(o, text, cx["vocab"], I7.RULES_V6)["rejected"]), 1)
        r = I7.interpret7(o, self.utt(text, "G4"), cx["X"], cx["vocab"], cx["order"], rules=I7.RULES_V7, scene_spec=self.spec)
        ev = r["events"][0]
        self.assertEqual((ev["goal_type"], ev["usable"], ev["target"]["object_id"], ev["move"]["destination"]["kind"], ev["move"]["destination"]["toward"]), ("object_move", True, "bench#3", "region", None))
        o2 = {"evidence": [E("op_request", "南西の階段そばのベンチを移すなら、西側の木の近くがいい", item="rest_seats", object_text="ベンチ", object_id_text="南西の階段そばのベンチ",
                             scope={"type": "relation", "labels": [], "logic": None, "text": "西側の木の近く"}, persistence="this_turn")]}
        r2 = I7.interpret7(o2, self.utt("南西の階段そばのベンチを移すなら、西側の木の近くがいいと思います"), cx["X"], cx["vocab"], cx["order"], rules=I7.RULES_V7, scene_spec=self.spec)
        self.assertEqual((r2["events"][0]["usable"], r2["events"][0]["move"]["conditional"]), (False, True))


class TestRecordsAndSelect(Base):
    def store(self):
        st = RecordStore7(["G3", "G4"], dict(STORE))
        for p, item in (("G3", "seats"), ("G4", "lawn_area")):
            st.apply({"kind": "wish", "person": p, "utterance_id": f"s-{p}", "span": "x", "base_proposal_id": "P000", "target": {"item": item, "scope": None}, "direction": "+"})
        return st

    def level(self, person, item, value, bound="min", uid="u1"):
        return {"kind": "level_goal", "person": person, "utterance_id": uid, "span": "x", "base_proposal_id": "P000", "target": {"item": item, "scope": None}, "level": {"bound": bound, "value": value, "unit": "席"}}

    def test_level_is_recorded_updated_and_does_not_change_weights(self):
        st = self.store()
        w0 = st.person_model("G3", "B", "P000")["weights"]
        self.assertEqual(st.apply(self.level("G3", "seats", 12))["class"], "level_new")
        self.assertEqual(st.apply(self.level("G3", "seats", 12, uid="u2"))["class"], "level_restated")
        self.assertEqual(st.apply(self.level("G3", "seats", 15, uid="u3"))["class"], "level_updated")
        self.assertEqual([e["level"]["value"] for e in st.levels_active()], [15])
        self.assertEqual(st.person_model("G3", "B", "P000")["weights"], w0)
        self.assertEqual(st.person_model("G3", "B", "P000")["suff"], {})

    def test_score7_without_levels_equals_score5_and_levels_reorder(self):
        cx = self.cx
        cands = CG.generate(cx["scene"], cx["scene"].initial_state(), "P001_", 1, None, "P000")[0]
        st = self.store()
        pms = {p: st.person_model(p, "A", "P000") for p in ("G3", "G4")}
        r5 = S5.score5(cx["ev"], cands, pms, [], cands[0], {"tie_rule": "tie-public-change-v1"})
        r7 = S7.score7(cx["ev"], cands, pms, [], cands[0], {"tie_rule": "tie-public-change-v1"}, levels=[], use_levels=True)
        self.assertEqual((r5["chosen"], r5["ties"], [x["cand_id"] for x in r5["rows"]]), (r7["chosen"], r7["ties"], [x["cand_id"] for x in r7["rows"]]))
        st.apply(self.level("G3", "seats", 3))
        st.apply(self.level("G3", "seats", 99, bound="min", uid="u9") | {"target": {"item": "bench_count", "scope": None}})
        r = S7.score7(cx["ev"], cands, pms, [], cands[0], {"tie_rule": "tie-public-change-v1"}, levels=st.levels_active(), use_levels=True)
        top = r["by_id"][r["chosen"]]
        by = {c["cand_id"]: c for c in cands}
        self.assertGreaterEqual(by[r["chosen"]]["features"]["seats"], 3)
        self.assertEqual(len(r["levels_unmet_by_all_candidates"]), 1)          # 全候補で未達の水準（99 台）は順位を変えない
        self.assertEqual(top["level_unmet"], 1)
        off = S7.score7(cx["ev"], cands, pms, [], cands[0], {"tie_rule": "tie-public-change-v1"}, levels=st.levels_active(), use_levels=False)
        self.assertEqual(off["chosen"], r5["chosen"])

    def test_move_goal_counts_only_candidates_moving_the_target(self):
        cx = self.cx1
        cands = CG.generate(cx["scene"], self.state1, "P002_", 1, None, "P001")[0]
        st = RecordStore7(["G3", "G4"], dict(STORE))
        st.apply({"kind": "wish", "person": "G3", "utterance_id": "s", "span": "x", "base_proposal_id": "P000", "target": {"item": "seats", "scope": None}, "direction": "+"})
        res = M7.resolve_object(self.spec, self.state1.to_json(), "南西の階段そばのベンチ")
        st.apply({"kind": "op_goal", "goal_type": "object_move", "person": "G4", "utterance_id": "m", "span": "x", "base_proposal_id": "P001", "usable": True,
                  "target": {"item": None, "scope": None, "object_id": res["object_id"]}, "move": {"resolution": res, "destination": {"toward": None}, "conditional": False}})
        pms = {p: st.person_model(p, "A", "P001") for p in ("G3", "G4")}
        r = S7.score7(cx["ev"], cands, pms, [], cands[0], {"tie_rule": "tie-public-change-v1"}, moves=st.moves_active("P001"), use_moves=True)
        by = {c["cand_id"]: c for c in cands}
        self.assertTrue(any(o["op"] == "move_object" and o["id"] == "bench#3" for o in by[r["chosen"]]["ops"]))
        r0 = S7.score7(cx["ev"], cands, pms, [], cands[0], {"tie_rule": "tie-public-change-v1"}, moves=st.moves_active("P001"), use_moves=False)
        self.assertFalse(any(o["op"] == "move_object" for o in by[r0["chosen"]]["ops"]))
        self.assertEqual(type(st).__mro__[1], RecordStore6)


class TestMove(Base):
    def test_resolve_unique_ambiguous_far_and_numbered(self):
        sj = self.state1.to_json()
        r = M7.resolve_object(self.spec, sj, "南西の階段そばのベンチ")
        self.assertEqual((r["unique"], r["object_id"], r["nearest_m"]), (True, "bench#3", 0.9))
        two = dict(sj, objects=sj["objects"] + [{"id": "bench#9", "type": "bench", "x": 3.0, "z": 0.9, "yaw_deg": 0.0}])
        self.assertFalse(M7.resolve_object(self.spec, two, "南西の階段そばのベンチ")["unique"])
        far = dict(sj, objects=[o for o in sj["objects"] if o["id"] not in ("bench#3", "bench#2")])
        self.assertEqual(M7.resolve_object(self.spec, far, "南西の階段そばのベンチ")["how"], "no_bench_near_landmark")
        self.assertEqual(M7.resolve_object(self.spec, sj, "ベンチ2")["object_id"], "bench#2")
        self.assertFalse(M7.resolve_object(self.spec, sj, "あのベンチ")["unique"])

    def test_destination_region_is_not_a_direction(self):
        d = M7.destination_of({"scope": {"type": "undefined_place", "text": "芝生の西の縁", "labels": []}, "span": "そのベンチを芝生の西の縁へ移してほしい"})
        self.assertEqual((d["kind"], d["side"], d["toward"], d["lawn_edge"]), ("region", "西", None, True))
        d2 = M7.destination_of({"scope": {"type": "none", "text": None, "labels": []}, "span": "ベンチ3を西へ移してほしい"})
        self.assertEqual((d2["kind"], d2["toward"]), ("direction", "西"))

    def test_lawn_edge_distance_and_loop_clear(self):
        scene = self.cx1["scene"]
        self.assertAlmostEqual(M7.lawn_edge_distance(self.state1, 2.0, 0.9, "西"), 8.556, places=2)
        self.assertIsNone(M7.loop_clear(scene, scene.initial_state(), 1.0))            # 芝生がない時は判定しない
        self.assertFalse(M7.loop_clear(scene, self.state1, 1.0)["clear"])              # 芝生が大きい形の時は、北側の施設（トイレ）が縁に接していて一周できない（ベンチに依らない）
        mid, _ = SW.apply_edits(scene, self.state1, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "mid"}])
        self.assertTrue(M7.loop_clear(scene, mid, 1.0)["clear"])
        slots = {s["id"]: s for s in self.spec["slots"]}
        s = slots["K_T2"]
        st2, _ = SW.apply_edits(scene, self.state1, [{"op": "move_object", "id": "bench#3", "slot": "K_T2", "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}])
        self.assertLess(M7.lawn_edge_distance(st2, s["x"], s["z"], "西"), 1.0)


class TestReactions(unittest.TestCase):
    PRIOR = "芝生の周りをぐるっと歩ける通り道は空けておきたいです。ベンチは動かせるようにしたいです。"

    def run_case(self, evs, text, interp=None, raw=None, latest="P003"):
        rows = [{"event_id": f"U#e{i + 1}", "utterance_id": "U", "event": e} for i, e in enumerate(evs)]
        return RX7.person_status7(rows, {}, latest, interp or {"U": {"status": "ok", "flags": ["ok"]}}, True, {"U": text}, self.PRIOR, raw)[0]

    @staticmethod
    def acc(pid="P003"):
        return {"kind": "acceptance", "target": {"proposal_id": pid}, "span": "この案を受け入れます"}

    @staticmethod
    def uns(span):
        return {"kind": "unsupported", "span": span, "usable": False}

    def test_restatement_new_place_negation_hypothetical(self):
        self.assertEqual(self.run_case([self.acc()], "この案を受け入れます。"), "accept")
        self.assertEqual(self.run_case([self.acc(), self.uns("芝生の周りを歩ける通り道は空けておきたいです。")], "この案を受け入れます。芝生の周りを歩ける通り道は空けておきたいです。"), "accept_restated")
        self.assertEqual(self.run_case([self.acc(), self.uns("南西の階段まわりの通り道は空けておきたいです。")], "この案を受け入れます。南西の階段まわりの通り道は空けておきたいです。"), "accept_with_unmatched_content")
        self.assertEqual(self.run_case([self.acc(), self.uns("通り道は空けなくてもいいです。")], "この案を受け入れます。通り道は空けなくてもいいです。"), "accept_with_unmatched_content")
        self.assertEqual(self.run_case([self.acc(), self.uns("通り道は空けておきたいです。")], "この案を受け入れます。ベンチを足すなら、通り道は空けておきたいです。"), "accept_with_hypothetical")

    def test_requests_reactions_failures(self):
        req = {"kind": "op_goal", "span": "ベンチを増やしてほしいです。", "usable": True, "direction": "+", "goal_type": "direction"}
        self.assertEqual(self.run_case([self.acc(), req], "この案を受け入れます。ベンチを増やしてほしいです。"), "accept_with_new_request")
        self.assertEqual(self.run_case([self.acc("P002")], "前の案は受け入れます。"), "accept_other_proposal")
        self.assertEqual(self.run_case([], "…", interp={"U": {"status": "technical_failure", "flags": ["technical_failure"]}}), "technical_failure")
        rej = {"kind": "clarification", "validation_rejected": True, "span": "x", "rejected": [{"index": 1, "errors": ["E10"]}]}
        self.assertEqual(self.run_case([self.acc(), rej], "この案を受け入れます。ただ少し考えたいです。", raw={"U": [{"type": "hold", "span": "ただ少し考えたいです。", "direction": None}]}), "reaction_target_unresolved")
        self.assertEqual(self.run_case([self.acc(), rej], "この案を受け入れます。"), "accept_with_unmatched_content")            # 止まった証拠の中身が分からない時は受容に数えない
        hold = {"kind": "plan_reaction", "reaction": "hold", "target": {"proposal_id": "P003"}, "span": "少し保留"}
        self.assertEqual(self.run_case([self.acc(), hold], "受け入れます。少し保留。"), "accept_with_request")
        self.assertEqual(self.run_case([self.acc(), {"kind": "sufficiency", "span": "座席は十分です"}], "この案を受け入れます。座席は十分です。"), "accept")

    def test_decide_variants(self):
        st = {"A": ("accept", {}), "B": ("accept_with_hypothetical", {})}
        self.assertTrue(RX7.decide7("P003", st, "V1")["terminate"])
        self.assertFalse(RX7.decide7("P003", st, "V1s")["terminate"])
        self.assertFalse(RX7.decide7("P000", {"A": ("accept", {})}, "V1")["terminate"])
        self.assertFalse(RX7.decide7("P003", {"A": ("accept", {}), "B": ("accept_with_unmatched_content", {})}, "V1")["terminate"])


if __name__ == "__main__":
    unittest.main()
