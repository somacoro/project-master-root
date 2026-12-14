"""ステップ2 v2.5-dev（2026-12-08、段階Bの条件を決めるための無料の開発確認）のテスト。API を使わない（通信しない偽の送信口だけ）。

python -m unittest tests.test_spatial_step2_pub25 -v（python-backend で、PLAZA_API_DISABLED=1 で実行）

対象: 段階Aの凍結版が変わっていないこと、ベンチの追加・削除の開発版（共通の検証・編集つきの RG 生成器・参照の基準の更新・
削除された物体を参照する記録・追加が許されるときの不足判定・理想との差・証拠配置）、画像提示の開発版（固定斜め画像の写り込み・
画像つき本文の組み立て・本文の照合・支援側に画像が無いこと）、修正版 I の low/high 診断の無送信本文と分類器。
部品と経路の確認であり、実 LLM の能力・P の画像理解・段階Bの成績・方式の優劣は検証しない。
"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import spatial_step2_pub25 as M  # noqa: E402
from plaza_backend.consensus_b import edits_b as EB  # noqa: E402
from plaza_backend.consensus_b import images_b as IB  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_pub import roles as ROLES  # noqa: E402
from plaza_backend.consensus_pub.generator_pub import precheck, scene_from_public, validate_g_output  # noqa: E402


def scene_public():
    return M.R.build_scene_public(M.dev_case())


class FrozenTest(unittest.TestCase):
    def test_stage_a_unchanged(self):
        st = M.frozen_state()
        self.assertTrue(st["unchanged"], st)
        self.assertTrue(st["frozen_I_prompt_matches_manifest"], st)

    def test_dev_sources_outside_stage_a_glob(self):
        srcs = [str(p) for p in M.M23.untracked_source_files()]
        self.assertFalse(any("consensus_b" in s or "pub25" in s for s in srcs))

    def test_frozen_validator_still_requires_initial_ids(self):
        sp = scene_public()
        lay = copy.deepcopy(M.L0) + [{"id": "bench#4", "x": 17.0, "z": 8.5, "yaw_deg": 180.0}]
        out, probs = validate_g_output({"status": "proposed", "layout": lay}, {"scene_public": sp}, scene_from_public(sp))
        self.assertEqual(out["status"], "invalid_output")


class EditValidationTest(unittest.TestCase):
    def setUp(self):
        self.sp = scene_public()
        self.g = M._g_stub(self.sp)

    def v(self, layout, g=None, edits=None):
        o = {"status": "proposed", "layout": layout}
        if edits is not None:
            o["edits"] = edits
        return EB.validate_g_output_edit(o, g or self.g)

    def test_add_same_for_fh_and_rg_shapes(self):
        nb = {"id": "bench#4", "x": 17.0, "z": 8.5, "yaw_deg": 180.0}
        a, _ = self.v(copy.deepcopy(M.L0) + [nb])
        b, _ = self.v(copy.deepcopy(M.L0) + [dict(nb, type="bench")], edits={"added": [{"id": "bench#4", "type": "bench"}], "removed": []})
        self.assertEqual(a["status"], "proposed")
        self.assertEqual(b["status"], "proposed")
        self.assertEqual(a["edits"], b["edits"])

    def test_remove_and_limits(self):
        r, _ = self.v([o for o in M.L0 if o["id"] != "bench#1"])
        self.assertEqual(r["edits"]["removed"], ["bench#1"])
        r2, p2 = self.v([o for o in M.L0 if o["id"] not in ("bench#1", "bench#2")])
        self.assertEqual(r2["status"], "invalid_output")
        self.assertTrue(any("too many removals" in x for x in p2))

    def test_retired_id_not_reused_and_tree_rejected(self):
        st = EB.next_state(self.g["scene_public"]["edit"]["state"], [o for o in M.L0 if o["id"] != "bench#3"], "P001",
                           {"added": [], "removed": ["bench#3"]})
        g2 = M._g_stub(self.sp, st)
        r, p = self.v([o for o in M.L0 if o["id"] != "bench#3"] + [{"id": "bench#3", "x": 17.0, "z": 8.5, "yaw_deg": 0.0}], g=g2)
        self.assertEqual(r["status"], "invalid_output")
        self.assertTrue(any("retired" in x for x in p))
        r3, p3 = self.v(copy.deepcopy(M.L0) + [{"id": "T1", "x": 6.0, "z": 5.0, "yaw_deg": 0.0}])
        self.assertEqual(r3["status"], "invalid_output")

    def test_geometry_still_checked(self):
        r, _ = self.v(copy.deepcopy(M.L0) + [{"id": "bench#4", "x": 14.0, "z": 5.0, "yaw_deg": 0.0}])
        self.assertEqual(r["status"], "geometry_violation")

    def test_declared_edits_must_match(self):
        r, p = self.v(copy.deepcopy(M.L0) + [{"id": "bench#4", "x": 17.0, "z": 8.5, "yaw_deg": 0.0}], edits={"added": [], "removed": []})
        self.assertEqual(r["status"], "invalid_output")


class EditSessionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenes = {sc["scene_id"]: sc for sc in M.edit_scenes()}
        cls.tmp = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_add_rg_new_id_referenceable_and_stale_acceptance(self):
        sess, entries, _, _ = M.run_edit_scene(self.scenes["S-add"], "RG", Path(self.tmp.name))
        self.assertEqual(sess.proposals[0]["edits"]["added"], [{"id": "bench#4", "type": "bench"}])
        w = sess.store.active()["wishes"]
        self.assertTrue(any("bench#4" in json.dumps(x["components"]) for x in w))
        self.assertTrue(sess.rounds[1]["stale_reactions"])
        self.assertEqual(sess.end["end_status"], "agreed")
        self.assertEqual(sess.end["proposal_id"], "P003")

    def test_remove_rg_target_removed_not_withdrawn(self):
        sess, entries, _, _ = M.run_edit_scene(self.scenes["S-remove"], "RG", Path(self.tmp.name))
        p1 = sess.proposals[0]
        self.assertEqual(len(p1["edits"]["removed"]), 1)
        gone = p1["edits"]["removed"][0]
        tr = p1["per_person"]["A"].get("target_removed") or []
        self.assertTrue(tr)
        rid = tr[0]["record_id"]
        self.assertEqual(sess.store.wishes[rid]["status"], "active")
        self.assertNotIn(rid, p1["per_person"]["A"]["met_wishes"])
        self.assertNotIn(rid, [u["id"] for u in p1["per_person"]["A"]["unmet_wishes"]])
        self.assertIn(gone, sess.scene_public["edit"]["state"]["retired_ids"])
        self.assertNotIn(gone, sess.ctx["movable_ids"])
        e = next(x for x in entries if x["event_id"] == "A-r1-1")
        self.assertEqual(e["interpretation"]["outcome"], "technical_failure")      # 削除済み ID の参照は状態に入らない

    def test_remove_fh_reused_id_rejected(self):
        sess, _, _, _ = M.run_edit_scene(self.scenes["S-remove"], "FH", Path(self.tmp.name))
        self.assertEqual(sess.proposals[0]["edits"]["removed"], ["bench#3"])
        self.assertEqual(sess.proposals[1]["status"], "invalid_output")
        self.assertEqual(sess.last_layout_pid, "P001")

    def test_no_shortage_infeasibility_when_additions_allowed(self):
        r = M.precheck_case(scene_public())
        self.assertEqual(r["frozen_precheck"]["status"], "proven_infeasible")
        self.assertEqual(r["validated_status"], "proposed")
        self.assertEqual(r["edits"]["added"][0]["id"], "bench#4")


class EvalSideTest(unittest.TestCase):
    def test_score_vs_ideal_counts_and_unevaluated(self):
        spec = scene_public()["spec"]
        s = EB.score_vs_ideal(M.IDEAL_A, M.L0, spec)
        self.assertEqual((s["matched"], s["shortage"], s["surplus"]), (3, 1, 0))
        z = EB.score_vs_ideal([], M.L0, spec)
        self.assertEqual(z["matched"], 0)
        self.assertIsNone(z["pos_diff_mean_m"])
        self.assertIsNone(z["yaw_diff_mean_deg"])
        self.assertFalse(z["evaluated"])

    def test_witness_reachability(self):
        spec = scene_public()["spec"]
        two = copy.deepcopy(M.L0) + [{"id": "bench#4", "type": "bench", "x": 17.0, "z": 8.5, "yaw_deg": 0.0},
                                     {"id": "bench#5", "type": "bench", "x": 3.0, "z": 1.5, "yaw_deg": 0.0}]
        r = EB.check_witness(two, M.L0, EB.EDIT_PERMISSION_DEV, spec, 1, {})
        self.assertEqual(r["proposals_needed"], 2)
        self.assertFalse(r["reachable"])
        r2 = EB.check_witness(two, M.L0, EB.EDIT_PERMISSION_DEV, spec, 3, {})
        self.assertTrue(r2["reachable"])


class ImageTest(unittest.TestCase):
    def test_oblique_all_visible(self):
        spec = scene_public()["spec"]
        objs = [dict(a, yaw_deg=0.0, draw_front=True) for a in M.T12] + [dict(o, draw_front=True) for o in M.L0]
        _, rec = IB.render_oblique(objs, spec)
        self.assertTrue(rec["all_visible"], rec)

    def test_mm_request_keeps_frozen_fields_and_restores_builder(self):
        cfg = dict(M.MODEL_CFG)
        base = IO.build_chat_request(cfg, "sys", {"a": 1})
        mm = IB.build_chat_request_mm(cfg, "sys", {"a": 1}, [{"label": "x", "bytes": b"\x89PNG"}])
        self.assertEqual({k: v for k, v in base.items() if k != "messages"}, {k: v for k, v in mm.items() if k != "messages"})
        self.assertEqual(mm["messages"][1]["content"][0]["text"], base["messages"][1]["content"])
        orig = ROLES.build_chat_request

        def boom(role_input):
            raise RuntimeError("x")
        ad = IB.ImageRoleAdapter("P", IO.FakeChatTransport(lambda r, n: "{}"), "sys", cfg, ROLES.validate_p_llm_output, provider=boom)
        with self.assertRaises(RuntimeError):
            ad.call({"role": "P", "contract": "x", "person_id": "A", "private": {}, "public": {}})
        self.assertIs(ROLES.build_chat_request, orig)

    def test_image_dialogue_checks_pass_and_support_has_no_images(self):
        case = M.dev_case()
        with tempfile.TemporaryDirectory() as t:
            for cond in ("RG", "FH"):
                run = M.run_image_dialogue(case, cond, Path(t) / cond)
                chk = M.check_image_run(case, cond, run, Path(t) / cond)
                self.assertTrue(chk["all_ok"], [r for r in chk["rows"] if not r["ok"]])
                self.assertTrue(all(not x["has_image_part"] for x in chk["support"]))
                self.assertEqual(run["sess"].end["end_status"], "agreed")


class IDiagTest(unittest.TestCase):
    def test_classifier_selfcheck(self):
        tmpl = M.M24.a1_targets()["d3_partial/A-in-2"]["i_input"]
        items = [dict(it, i_input=M.M24._i_input_for(it, tmpl)) for it in M.M24.contrast_items()]
        self.assertTrue(M.classifier_selfcheck(items)["all_expected"])

    def test_i_edit_validator(self):
        sp = scene_public()
        sp["edit"] = {"permission": EB.EDIT_PERMISSION_DEV,
                      "state": EB.next_state(EB.initial_edit_state(M.L0), [o for o in M.L0 if o["id"] != "bench#1"], "P001",
                                             {"added": [], "removed": ["bench#1"]})}
        tmpl = M.M24.a1_targets()["d3_partial/A-in-2"]["i_input"]
        inp = copy.deepcopy(tmpl)
        inp["scene_public"] = sp
        ok, why = EB.validate_i_llm_output_edit({"status": "ok", "ops": [M._op("add_wish", [M._dist("bench#1", "T1", hi=2.5)], ["bench#1"])],
                                                 "clarification": None, "unsupported": None}, inp)
        self.assertFalse(ok)
        self.assertIn("retired_object", why)
        ok2, _ = EB.validate_i_llm_output_edit({"status": "ok", "ops": [{"op": "dev_count_wish", "payload": {"type": "bench", "min": 4, "max": None}}],
                                                "clarification": None, "unsupported": None}, inp)
        self.assertTrue(ok2)
        ok3, _ = EB.validate_i_llm_output_edit({"status": "ok", "ops": [{"op": "dev_count_wish", "payload": {"type": "tree", "min": 4}}],
                                                "clarification": None, "unsupported": None}, inp)
        self.assertFalse(ok3)


if __name__ == "__main__":
    unittest.main()
