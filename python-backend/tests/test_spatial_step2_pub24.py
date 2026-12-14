"""ステップ2 v2.4-dev（2026-12-07夜、段階Bの準備）のテスト。API を使わない（送信口を作らない）。

python -m unittest tests.test_spatial_step2_pub24 -v（python-backend で、PLAZA_API_DISABLED=1 で実行）

対象: 段階Aの凍結版が変わっていないこと、I の開発版プロンプト（上下限の帯の意味・整列軸の定義・例の重なり無し）、整列軸と不可条件の帯の
幾何、段階Bの判断案の候補（終了の区別・私的な鍵の拒否・分母・方針の観測・版の一致・初発の共有・元の幾何での採点）。
部品と規則の確認であり、実 LLM の解釈精度・段階Bの成績・方式の優劣は検証しない。
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import spatial_step2_pub24 as M  # noqa: E402
from plaza_backend.consensus_b import prompts_i as PI  # noqa: E402
from plaza_backend.consensus_b import stageb_rules as SB  # noqa: E402
from plaza_backend.consensus_pub import prompts as PR_A  # noqa: E402


class FrozenStageATest(unittest.TestCase):
    def test_stage_a_design_and_prompt_unchanged(self):
        st = M.frozen_state()
        self.assertTrue(st["unchanged"], st)
        self.assertTrue(st["frozen_I_prompt_matches_manifest"], st)

    def test_dev_package_outside_stage_a_glob(self):
        srcs = [str(p) for p in M.M23.untracked_source_files()]
        self.assertFalse(any("consensus_b" in s or "pub24" in s for s in srcs))


class DevPromptTest(unittest.TestCase):
    def test_built_from_frozen_with_local_changes(self):
        dev = PI.I_INTERPRETER_DEV
        self.assertNotIn(PI.OLD_NEG_RULE, dev)
        for part in (PI.NEW_NEG_RULE, PI.BAND_MEANING, PI.AXIS_DEFINITION, PI.DEV_EXAMPLES):
            self.assertIn(part, dev)
        # 置き換え・追記以外は凍結版と同じ（凍結版の行は、否定の規則の1行を除いてすべて残る）
        old_lines = [l for l in PR_A.I_INTERPRETER_V1.splitlines() if l != PI.OLD_NEG_RULE.strip()]
        dev_lines = dev.splitlines()
        self.assertTrue(all(l in dev_lines for l in old_lines))

    def test_examples_do_not_reuse_a1_or_contrast_texts(self):
        texts = [x["text"] for x in M.a1_targets().values()] + [c["text"] for c in M.contrast_items()]
        self.assertEqual([t for t in texts if t and t in PI.DEV_EXAMPLES], [])

    def test_contrast_requests_have_no_private_keys_and_schema_ok(self):
        cc = M.contrast_check()
        self.assertEqual(cc["summary"]["schema_ok"], cc["summary"]["n"])
        self.assertEqual(cc["summary"]["private_keys_in_requests"], 0)
        self.assertEqual(sorted(cc["summary"]["boundary_mismatch"]), ["CB04", "CB07"])


class GeometryTest(unittest.TestCase):
    def test_line_z_is_east_west_row_and_ignores_yaw(self):
        ew = M.ROW_LAYOUTS["east_west_row(z一定・3台とも東向き)"]
        ns = M.ROW_LAYOUTS["north_south_row(x一定・3台とも北向き)"]
        z = M._aligned(M.B3, "line_z")
        x = M._aligned(M.B3, "line_x")
        self.assertTrue(M._verdict(z, ew)["spread_m"]["in_band"])
        self.assertFalse(M._verdict(z, ns)["spread_m"]["in_band"])
        self.assertTrue(M._verdict(x, ns)["spread_m"]["in_band"])
        self.assertFalse(M._verdict(x, ew)["spread_m"]["in_band"])

    def test_hard_limit_band_is_the_range_to_keep(self):
        rows = {r["item"] + r["record"]: r for r in M.downstream()["rows"]}
        self.assertTrue(rows["d4_hard_withdraw/A-in-1expected(正しい向き)"]["meaning_satisfied"])
        self.assertFalse(rows["d4_hard_withdraw/A-in-1stage_A_output(逆向き)"]["meaning_satisfied"])
        self.assertTrue(rows["d3_partial/A-in-2expected(line_z)"]["is_east_west_row"])
        self.assertFalse(rows["d3_partial/A-in-2stage_A_output(line_x)"]["is_east_west_row"])

    def test_errors_arose_in_raw_i_output(self):
        loc = M.localize_errors()
        self.assertTrue(all(r["changed_by_boundary_or_schema"] in (False, None) for r in loc["items"]))
        self.assertFalse(loc["cause"]["frozen_prompt_has_band_meaning_for_hard_limit"])
        self.assertFalse(loc["cause"]["frozen_prompt_axis_definition_present"])


def _p(seq, pid, has_layout=True):
    return M._p(seq, pid, has_layout)


class TerminationTest(unittest.TestCase):
    def test_distinguishes_reaction_kinds(self):
        ev = [_p(1, "P001"), M._u(2, "A-r1-1", "A", "accept", "P001"), M._u(3, "B-r1-1", "B", "request_change", "P001"), M._c(4, 1),
              _p(5, "P002"), M._u(6, "A-r2-1", "A", "accept", "P002"), M._u(7, "B-r2-1", "B", "accept", "P001"), M._c(8, 2),
              _p(9, "P003"), M._u(10, "A-r3-1", "A", "accept", "P003"), M._u(11, "B-r3-1", "B", "accept", "P003"),
              M._u(12, "B-r3-2", "B", "request_change", "P003"), M._c(13, 3),
              _p(14, "P004"), M._u(15, "A-r4-1", "A", "accept", "P004"), M._u(16, "B-r4-1", "B"), M._c(17, 4),
              M._u(18, "B-r4-2", "B", "accept", "P004")]
        t = SB.termination_check(ev, ["A", "B"])
        st = [r["per_person"]["B"]["status"] for r in t["rounds"]]
        self.assertEqual(st, ["request_change", "accept_old_proposal", "request_change", "utterance_without_reaction"])
        self.assertIn("change_after_accept", t["rounds"][2]["per_person"]["B"]["flags"])
        self.assertTrue(any(f.startswith("late_after_close") for f in t["rounds"][3]["per_person"]["B"]["flags"]))
        self.assertFalse(t["agreed"])

    def test_agreement_needs_valid_latest_and_all_explicit(self):
        ok = [_p(1, "P001"), M._u(2, "A-r1-1", "A", "accept", "P001"), M._u(3, "B-r1-1", "B", "accept", "P001"), M._c(4, 1)]
        self.assertTrue(SB.termination_check(ok, ["A", "B"])["agreed"])
        bad = [_p(1, "P001", has_layout=False), M._u(2, "A-r1-1", "A", "accept", "P001"), M._u(3, "B-r1-1", "B", "accept", "P001"), M._c(4, 1)]
        self.assertFalse(SB.termination_check(bad, ["A", "B"])["agreed"])

    def test_private_scores_are_rejected(self):
        with self.assertRaises(ValueError):
            SB.termination_check([dict(_p(1, "P001"), e_score={"A": "satisfied"})], ["A", "B"])
        with self.assertRaises(ValueError):
            SB.termination_check([dict(_p(1, "P001"), witness_layout=[])], ["A", "B"])


class ScoringTest(unittest.TestCase):
    def setUp(self):
        self.cases = M.mock_cases()
        self.dlg = M.mock_dialogues()

    def test_primary_indicator_keeps_not_run_in_denominator(self):
        compat = {cid: SB.compatibility(c["timeline"], M.PERSONS, M.MOCK_ANCHORS, c["witnesses"], c["max_rounds"], c.get("proofs"))["status"]
                  for cid, c in self.cases.items()}
        self.assertEqual(compat, {"M1": "compatible", "M2": "compatible", "M3": "incompatible", "M4": "unknown"})
        plan = [{"case_id": cid, "rep": r, "method": m, "compatibility": compat[cid]}
                for cid in self.cases for r in ((1, 2) if cid in ("M1", "M2") else (1,)) for m in ("FH", "RG")]
        outs = [SB.dialogue_outcome(d, M.PERSONS, M.MOCK_ANCHORS, self.cases[d["case_id"]]["timeline"], self.cases[d["case_id"]]["wishes"])
                for d in self.dlg]
        ind = SB.primary_indicator(plan, outs)
        for m in ("FH", "RG"):
            self.assertEqual(ind["main"][m]["denominator"], 4)
            self.assertEqual(ind["main"][m]["breakdown"]["not_run"], 1)
            self.assertEqual(ind["main"][m]["breakdown"]["technical_failure"], 1)
        self.assertEqual(ind["main"]["RG"]["breakdown"]["agreed_violation"], 1)
        self.assertEqual({(s["case_id"], s["method"]) for s in ind["separate_non_compatible"]},
                         {("M3", "FH"), ("M3", "RG"), ("M4", "FH"), ("M4", "RG")})

    def test_versions_follow_time_and_alignment_detects_d4_type_gap(self):
        tl = self.cases["M2"]["timeline"]
        self.assertEqual(SB.version_at(tl, "B", 1)["version"], "B.v1")
        self.assertEqual(SB.version_at(tl, "B", 2)["version"], "B.v2")
        rows = SB.alignment_rows([{"person": "B", "round": r, "condition_version": "B.v2"} for r in (1, 2)],
                                 [{"person": "B", "round": r, "condition_version": SB.version_at(tl, "B", r)["version"]} for r in (1, 2)])
        self.assertEqual([r["match"] for r in rows], [False, True])

    def test_e_uses_original_geometry_and_undeterminable_without_rule(self):
        img = M.image_independence_demo(self.cases)
        self.assertEqual(img["e_on_original"]["verdict"], "satisfied")
        self.assertEqual(SB.e_score(M._b1(6.0, 7.0), M.MOCK_ANCHORS, self.cases["M4"]["timeline"]["B"][0])["verdict"], "undeterminable")
        self.assertEqual(SB.e_score(None, M.MOCK_ANCHORS, self.cases["M1"]["timeline"]["A"][0])["verdict"], "no_layout")

    def test_policy_categories_separate_satisfied_hold_and_unsatisfied_accept(self):
        cats = {r["category"] for d in self.dlg for r in SB.policy_observations(d, M.PERSONS, M.MOCK_ANCHORS, self.cases[d["case_id"]]["timeline"])}
        for c in ("satisfied_accept", "satisfied_hold_or_change", "unsatisfied_accept", "unsatisfied_change_or_hold", "undeterminable", "no_layout"):
            self.assertIn(c, cats)


class SharedOpeningTest(unittest.TestCase):
    def test_same_events_for_both_and_no_reselection(self):
        so = M.shared_opening_demo()
        self.assertTrue(so["ok_case"]["same_events_for_both"])
        first, second = so["ok_case"]["visible"]
        self.assertEqual(first["visible_event_ids"], [])
        self.assertEqual(len(second["visible_event_ids"]), 1)
        self.assertEqual(so["failure_case"]["status"], "technical_failure")
        self.assertEqual((so["failure_case"]["FH_start"], so["failure_case"]["RG_start"]), ("technical_failure", "technical_failure"))
        self.assertEqual(sum(1 for c in so["failure_case"]["calls"] if not c["ok"]), 2)

    def test_order_is_deterministic(self):
        self.assertEqual(SB.opening_order("X", 1, ["A", "B"]), SB.opening_order("X", 1, ["A", "B"]))


class EstimateTest(unittest.TestCase):
    def test_shared_opening_counts_once(self):
        rows, a1 = M.a_usage()
        p = M.estimate_params(rows, a1)
        a = M.estimate_b(p, 6, 2, shared_opening=True)
        b = M.estimate_b(p, 6, 2, shared_opening=False)
        la = next(l for l in a["typical"]["lines"] if l["component"].startswith("初発のP"))
        lb = next(l for l in b["typical"]["lines"] if l["component"].startswith("初発のP"))
        self.assertEqual(lb["calls"], 2 * la["calls"])
        self.assertLess(a["typical"]["total"]["usd"], b["typical"]["total"]["usd"])


if __name__ == "__main__":
    unittest.main()
