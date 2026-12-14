"""ステップ2 v2.6-dev（2026-12-08、教授相談用の RG 予備対話の開発版）のテスト。API を使わない（通信しない偽の送信口だけ）。

python -m unittest tests.test_spatial_step2_pub26 -v（python-backend で、PLAZA_API_DISABLED=1 で実行）

対象: 段階Aの凍結版が変わっていないこと、生成器の局所修正（移動の基準・歯止め・戻し）、P の私的根拠（理想図の仮番号・向きの状態）、
私的条件の文と E の採点の対応、終了規則（明示反応だけ・旧方式の列）、3人版の所有者と除数。
部品と経路の確認であり、実 LLM の能力・段階Bの成績・方式の優劣は検証しない。
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import spatial_step2_pub26 as M  # noqa: E402
from plaza_backend.consensus_b import pilot_b as PB  # noqa: E402


def _g_inputs(rehearsal_base, cid):
    snap = M._load(rehearsal_base / "dialogues" / cid / "support" / "support_record.json")
    return [io["input"] for io in snap["role_io"] if io["role"] == "G"]


class FrozenTest(unittest.TestCase):
    def test_stage_a_unchanged(self):
        st = M.frozen_state()
        self.assertTrue(st["unchanged"], st)

    def test_prompt_changes_are_local(self):
        self.assertIn(PB.NEW_P_POLICY.strip(), PB.P_PROMPT_DEV)
        self.assertNotIn(PB.OLD_P_POLICY.strip(), PB.P_PROMPT_DEV)
        self.assertIn(PB.NEW_I_CLAR.strip(), PB.I_PROMPT_DEV26)


class GeneratorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = M.P25.run_image_dialogue(M.P25.dev_case(), "RG", Path(tempfile.mkdtemp()) / "img")
        cls.s25 = run["sess"].snapshot()
        cls.g25 = {io["input"]["proposal_id"]: io["input"] for io in cls.s25["role_io"] if io["role"] == "G"}

    def test_v25_bench2_not_moved_and_all_public_records_kept(self):
        g = self.g25["P001"]
        r = PB.numeric_generate_pilot(g)
        self.assertEqual(r["status"], "proposed")
        self.assertEqual(r["moved_from_base"]["bench#2"], {"dist_m": 0.0, "dyaw_deg": 0.0})
        t = PB.public_record_table(g, r["layout"])
        self.assertEqual(t["geometry_violations"], 0)
        self.assertTrue(all(x["satisfied"] for x in t["items"]))

    def test_harm_example_keeping_bench3_violates(self):
        g = self.g25["P002"]
        alts = {a["alternative"]: a for a in M.alternatives_for(g, next(p for p in self.s25["proposals"] if p["proposal_id"] == "P002")["layout"],
                                                                 "bench#3", "t")}
        self.assertFalse(alts["keep_position_and_yaw_in_place"]["all_public_records_satisfied"])
        self.assertTrue(alts["pilot_generator_a_c_b"]["all_public_records_satisfied"])


class RehearsalTest(unittest.TestCase):
    """偽の P・I で実送信の分岐（承認ゲート・台帳・試行ID）を通す。"""

    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        cls.rb = M.rehearsal(cls.d, "t_s1_s5", "base", ["s1_initial_partial", "s5_clear_conflict"])

    def test_runner_end_matches_recomputed_and_audit(self):
        res = self.rb["result"]
        self.assertEqual([s["case_id"] for s in res["dialogues"]], ["s1_initial_partial", "s5_clear_conflict"])
        self.assertTrue(all(s["runner_end_equals_recomputed"] for s in res["dialogues"]))
        self.assertTrue(res["payload_audit"]["totals"]["pass"])
        self.assertTrue(res["attempt_reconciliation"]["checks"]["all"])

    def test_move_guard_keeps_public_record(self):
        g = _g_inputs(self.rb["base"], "s1_initial_partial")[0]
        with_guard = PB.numeric_generate_pilot(g, guard=True)
        without = PB.numeric_generate_pilot(g, guard=False)
        sat = lambda r: sum(1 for x in PB.public_record_table(g, r["layout"])["items"] if x["satisfied"])  # noqa: E731
        self.assertGreaterEqual(sat(with_guard), sat(without))
        self.assertEqual(sat(with_guard), len(PB.public_record_table(g, with_guard["layout"])["items"]))

    def test_s5_has_no_witness_and_proof(self):
        c = M.compatibility(M.all_cases()["s5_clear_conflict"])
        self.assertIsNone(c["witness"])
        self.assertEqual(c["incompatibility"]["kind"], "disjoint_intervals_same_named_object")


class IdealViewTest(unittest.TestCase):
    def test_tmp_ids_and_unobserved_yaw_not_zero(self):
        case = M.all_cases()["s1_initial_partial"]
        priv, info = M.p_private(case, "A", Path(tempfile.mkdtemp()), front_off={"A_ideal_3"})
        objs = priv["ideal_from_image"]["objects"]
        self.assertEqual([o["tmp_id"] for o in objs], ["i1", "i2", "i3"])
        unobs = [o for o in objs if o["orientation"]["status"] != "observed"]
        self.assertTrue(unobs)
        self.assertTrue(all("yaw_deg" not in o["orientation"] for o in unobs))
        self.assertEqual(PB.ideal_view_problems(priv["ideal_from_image"]), [])
        self.assertTrue(any(x["yaw_deg_legacy_p_side_image"] == 0.0 and x["front_status"] != "resolved" for x in info["legacy_p_side_image_yaw"]))


class ConditionTest(unittest.TestCase):
    def test_alignment_and_boundaries(self):
        for cid, case in M.all_cases().items():
            for p in case["public"]["persons"]:
                conds = case["private"][p]["conds"]
                rows = PB.alignment_check(p, f"{p}-v1", conds, PB.conditions_desc(conds))
                self.assertTrue(all(r["match"] for r in rows), (cid, p, rows))
                for c in conds:
                    for b in PB.boundary_layouts(c, case.get("witness") or M.R.build_scene_public(case)["initial_layout"], M.T12, M.POINTS):
                        self.assertEqual(PB.e_condition(c, b["layout"], M.T12, M.POINTS)["satisfied"], b["expected_satisfied"], (cid, c["cond_id"], b["delta"]))


class TerminationTest(unittest.TestCase):
    def _run(self, name):
        sc = M.termination_scenarios()[name]
        r = M.rehearsal(Path(tempfile.mkdtemp()), name, "base", [sc["case"]], overrides=sc["ov"])
        return sc, r["result"]["dialogues"][0]

    def test_first_proposal_agreement(self):
        sc, s = self._run("T1_first_proposal_agreement")
        self.assertEqual((s["end"], s["end_proposal_id"], s["rounds"]), ("agreed", "P001", 1))

    def test_i_only_acceptance_not_counted(self):
        sc, s = self._run("T3_I_only_acceptance")
        self.assertEqual(s["old_rule_by_round"][0]["end_status"], "agreed")
        self.assertEqual((s["end"], s["end_proposal_id"]), ("agreed", "P002"))
        self.assertTrue(s["runner_end_equals_recomputed"])


class ThreePersonTest(unittest.TestCase):
    def test_c_no_response_does_not_end(self):
        acc = lambda cur: M._acts(("（偽）受け入れます", "accept", cur.get("proposal_id")))  # noqa: E731
        ov = {**{("s3c_role_split_three", p, f"r{k}"): acc for p in ("A", "B") for k in range(1, 5)},
              **{("s3c_role_split_three", "C", f"r{k}"): [] for k in range(1, 5)}}
        r = M.rehearsal(Path(tempfile.mkdtemp()), "t3", "three", M.THREE_PLAN, overrides=ov)
        s = r["result"]["dialogues"][0]
        self.assertEqual(s["end"], "round_limit")
        e = M._load(r["base"] / "dialogues" / "s3c_role_split_three" / "evaluator_only" / "e_scores.json")
        self.assertTrue(all(row["ideal_pos_diff_divisor"] == 3 for row in e["rows"]))


if __name__ == "__main__":
    unittest.main()
