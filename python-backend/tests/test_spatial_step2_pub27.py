"""ステップ2 v2.7-dev（2026-12-08、固定台数5場面への FH 追加）のテスト。API を使わない（偽の送信口と保存済みの記録だけ）。

python -m unittest tests.test_spatial_step2_pub27 -v（python-backend で、PLAZA_API_DISABLED=1 で実行）

対象: 版の固定（段階Aと FH の設計ハッシュ）、共有初発（3・2・2・4・2 件）と FH 初案の送信直前の履歴の一致、公開希望の共通採点の規則、
終了規則（全員の明示受容・旧案への反応・無回答）、送信中の中断からの再開（重複なし）、役割別の試行上限、並置の集計（到達の定義・最初の分岐・
生ログとの照合）。部品と経路の確認であり、実 LLM の能力・段階Bの成績・方式の優劣は検証しない。
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import spatial_step2_pub26 as M26  # noqa: E402
import spatial_step2_pub27 as M  # noqa: E402
import spatial_step2_pub27_report as RPT  # noqa: E402
from plaza_backend.consensus_b import public_wish_b as PW  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from spatial_step2_pub27_wishes import ALL, N, U  # noqa: E402

FH_RUN = "s2v27-FH-20261208a"
FH_BASE = M.OUT / "fh_real" / FH_RUN
T = M26.T12
PTS = M26.POINTS


def _lay(*objs):
    return [{"id": f"bench#{k + 1}", "type": "bench", "x": x, "z": z, "yaw_deg": y} for k, (x, z, y) in enumerate(objs)]


class FrozenTest(unittest.TestCase):
    def test_stage_a_unchanged(self):
        self.assertTrue(M26.frozen_state()["unchanged"])

    def test_fh_design_unchanged(self):
        man = M._load(M.MANIFEST_PATH)
        self.assertEqual(M.current_design_sha256(), man["design_sha256"])


class SharedInitialTest(unittest.TestCase):
    def test_counts(self):
        n = {cid: M.shared_initial(cid)[1]["n"] for cid in M.PLAN}
        self.assertEqual(n, M.EXPECTED_SHARED)
        self.assertEqual(sum(n.values()), 13)

    @unittest.skipUnless(FH_BASE.exists(), "FH real run not present")
    def test_first_fh_input_history_equals_shared(self):
        for cid in M.PLAN:
            snap = M._load(FH_BASE / "dialogues" / cid / "support" / "support_record.json")
            first = next(io["input"] for io in snap["role_io"] if io["role"] == M.FH_ROLE)
            self.assertEqual(first["proposal_id"], "P001")
            self.assertEqual(first["public_history"], M.shared_as_history(M.shared_initial(cid)[0]), cid)
            self.assertEqual(first["proposals"], [])


class PublicWishRuleTest(unittest.TestCase):
    def test_side_margin(self):
        u = U("A-in-1", 1, "side", N("bench#3"), ref="plaza_center", dir="W")
        near = PW.eval_unit(u, _lay((2, 2, 0), (5, 2, 0), (9.997, 9.4, 180)), None, T, PTS)["verdict"]
        far = PW.eval_unit(u, _lay((2, 2, 0), (5, 2, 0), (9.0, 9.4, 180)), None, T, PTS)["verdict"]
        self.assertNotEqual(near, "satisfied")
        self.assertEqual(far, "satisfied")

    def test_approximate_distance_is_undeterminable(self):
        u = U("A-in-1", 1, "dist", N("bench#1"), ref="T1", op="~", v=2.2)
        self.assertEqual(PW.eval_unit(u, _lay((6, 7.2, 180), (10, 2, 0), (14, 2, 0)), None, T, PTS)["verdict"], "undeterminable")

    def test_relative_operation_direction_and_amount(self):
        base = _lay((6, 8.5, 180), (10, 2, 0), (14, 2, 0))
        u = U("A-in-1", 1, "move_dir", N("bench#1"), "operation", dir="S", amount=1.7)
        moved = PW.eval_unit(u, _lay((6, 6.8, 180), (10, 2, 0), (14, 2, 0)), base, T, PTS)
        kept = PW.eval_unit(u, base, base, T, PTS)
        self.assertEqual(moved["verdict"], "undeterminable")  # 方向は充足、量は許容幅が不明
        self.assertEqual({p["part"]: p["verdict"] for p in moved["parts"]}["direction"], "satisfied")
        self.assertEqual(kept["verdict"], "unsatisfied")

    def test_prohibition_inverts(self):
        lay = _lay((6, 6.8, 180), (10, 2, 0), (14, 2, 0))
        pos = U("A-in-1", 1, "sector", N("bench#1"), ref="T1", dir="N")
        neg = U("B-in-1", 1, "sector", N("bench#1"), "prohibition", ref="T1", dir="N")
        self.assertEqual(PW.eval_unit(pos, lay, None, T, PTS)["verdict"], "satisfied")
        self.assertEqual(PW.eval_unit(neg, lay, None, T, PTS)["verdict"], "unsatisfied")
        near = U("A-in-1", 2, "sector", N("bench#1"), ref="T1", dir="N", near=True)
        self.assertEqual(PW.eval_unit(near, lay, None, T, PTS)["verdict"], "undeterminable")  # 「すぐ」の近さは判定不能

    def test_group_keep_all(self):
        base = _lay((6, 8.5, 180), (10, 2, 0), (14, 2, 0))
        u = U("A-r1-1", 1, "keep_pos", ALL("bench#2", "bench#3"))
        self.assertEqual(PW.eval_unit(u, _lay((1, 8.5, 180), (10.05, 2, 0), (14, 2, 0)), base, T, PTS)["verdict"], "satisfied")
        self.assertEqual(PW.eval_unit(u, _lay((1, 8.5, 180), (10.5, 2, 0), (14, 2, 0)), base, T, PTS)["verdict"], "unsatisfied")

    @unittest.skipUnless(FH_BASE.exists(), "FH real run not present")
    def test_saved_scoring_reproduces_and_no_subsequent(self):
        cid = "s5_clear_conflict"
        snap = M._load(FH_BASE / "dialogues" / cid / "support" / "support_record.json")
        sc = M.score_snapshot(cid, snap, "FH")
        saved = M._load(M.OUT / "wish_scoring" / f"FH_{cid}.json")
        self.assertEqual(sc["annotation_problems"], [])
        self.assertEqual(sc["per_proposal"], saved["per_proposal"])
        self.assertEqual({x["utt"] for x in sc["no_subsequent_proposal"]}, {"A-r4-1", "B-r4-1"})
        p3 = next(x for x in sc["per_proposal"] if x["proposal_id"] == "P003")
        self.assertFalse(p3["has_layout"])
        self.assertEqual(p3["shared_initial"]["no_layout"], p3["shared_initial"]["units"])


class RehearsalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def test_termination_explicit_latest_only(self):
        cid = "s2_shared_row"
        acc = lambda cur: M._acts(("（偽）受け入れます", "accept", cur.get("proposal_id")))  # noqa: E731
        chg = lambda cur: M._acts(("（偽）変えてほしい", "request_change", cur.get("proposal_id")))  # noqa: E731
        stale = lambda cur: M._acts(("（偽）前の案がよかった", "accept", "P001"))  # noqa: E731
        r = M.rehearsal(self.d, "t_first", [cid], p_over={(cid, "A", 1): acc, (cid, "B", 1): acc})
        s = M._summ(r, cid)
        self.assertEqual((s["end"], s["end_proposal_id"], s["i_calls"]), ("agreed", "P001", 0))
        r = M.rehearsal(self.d, "t_stale", [cid], p_over={(cid, "A", 1): chg, (cid, "B", 1): acc, (cid, "A", 2): stale, (cid, "B", 2): acc,
                                                          (cid, "A", 3): [], (cid, "B", 3): acc, (cid, "A", 4): chg, (cid, "B", 4): acc})
        s = M._summ(r, cid)
        self.assertEqual((s["end"], s["rounds"]), ("round_limit", 4))
        self.assertTrue(s["runner_end_equals_recomputed"])

    def test_resume_without_duplicate(self):
        r = M.rehearsal(self.d, "t_resume", ["s1_initial_partial", "s2_shared_row"], procs=2, crash_on_send=4)
        ids = [x.get("attempt_id") for x in r["ledger"].records()]
        self.assertFalse(r["processes"][0]["completed"])
        self.assertTrue(r["processes"][1]["completed"])
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(r["result"]["attempt_reconciliation"]["checks"]["all"])

    def test_role_cap_guard(self):
        g = M.RoleCappedBudgetGuard(self.d / "guard" / "state.json",
                                    dict(M26.pilot_caps({"approved_usd": 4.5, "max_attempts": 120, "max_output_tokens_total": 120000, "ledger_at_approval_usd": 0,
                                                         "absolute_ledger_cap_usd": 4.5, "frame": M.FRAME}, {M.MODEL_CFG["model"]: {"input": 2.0, "output": 10.0}}),
                                         max_attempts_by_role={"P": 1, M.FH_ROLE: 1}))
        out = []
        for role in ("P", "P", M.FH_ROLE, M.FH_ROLE):
            try:
                g.reserve(M.MODEL_CFG["model"], 1000, 1000, meta={"role": role})
                out.append("reserved")
            except IO.BudgetStop as e:
                out.append(e.reason)
                g.st["stopped"] = None
        self.assertEqual(out, ["reserved", "role_attempt_cap", "reserved", "role_attempt_cap"])


@unittest.skipUnless(FH_BASE.exists(), "FH real run not present")
class ReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        allc = M26.all_cases()
        cls.views = {m: {} for m in RPT.METHODS}
        for cid in M.PLAN:
            for m in RPT.METHODS:
                v = RPT.method_view(m, cid, allc[cid], FH_RUN)
                RPT.attach_wish(v, RPT.wish_of(m, cid))
                cls.views[m][cid] = v
        cls.v3 = RPT.method_view("RG", RPT.RG3_CID, allc[RPT.RG3_CID], None)

    def test_reach_denominator_and_definition(self):
        r = RPT.reach(self.views)
        for m in RPT.METHODS:
            self.assertEqual(r[m]["denominator"], 4)
            self.assertEqual(sum(r[m]["breakdown"].values()), 4)
            self.assertNotIn("s5_clear_conflict", [x["case_id"] for x in r[m]["rows"]])

    def test_satisfied_but_not_accepted_is_not_reach(self):
        # 3人版は全案で E が全員充足だが未合意: 到達の定義を同じ関数で当てると到達しない
        v = self.v3
        self.assertTrue(all(RPT._e_all(p) == "satisfied" for p in v["proposals"]))
        self.assertNotEqual(v["summary"]["end"], "agreed")

    def test_first_divergence_and_timelines(self):
        d = RPT.first_divergence(self.views["FH"]["s2_shared_row"], self.views["RG"]["s2_shared_row"])
        self.assertEqual(d["first"]["index"], 1)
        self.assertIn("reactions", d["first"]["diverged_on"])
        c = RPT.timeline_checks(self.views, self.v3)
        self.assertTrue(all(c["s1_bench1_bench2_kept"]["holds"].values()))
        self.assertTrue(c["s3_rg_distance_timeline"]["holds"])
        self.assertTrue(c["three_rg_facing_timeline"]["holds"])

    def test_named_ids(self):
        self.assertEqual(RPT.named_ids("ベンチ3台は、木より南側で"), set())
        self.assertEqual(RPT.named_ids("ベンチ１と２は"), {"bench#1", "bench#2"})
        self.assertEqual(RPT.named_ids("ベンチ2か3を西に"), {"bench#2", "bench#3"})

    def test_fh_s5_declines_shown_to_p(self):
        v = self.views["FH"]["s5_clear_conflict"]
        for p in v["proposals"]:
            if p["status"] == "declined_by_generator":
                shown = list((p["presented_to_p"] or {}).values())
                self.assertEqual(len(shown), 2)
                self.assertTrue(all((not s["has_layout"]) and s["notice"] == p["reason_claimed"] for s in shown))


class ExtensionTest(unittest.TestCase):
    """拡張の無料開発（ext-dev-v0）: 台数・領域の種類の採点、検出数の表、木の移動の登録・検証・関係の再計算。"""

    @classmethod
    def setUpClass(cls):
        import spatial_step2_pub25 as P25
        from plaza_backend.consensus_b import extensions_b as X
        cls.P25, cls.X = P25, X
        cls.spec = P25.R.build_scene_public(P25.dev_case())["spec"]

    def test_add_once_is_relative_to_base(self):
        X, base = self.X, _lay((10, 5, 180), (6, 7.5, 180), (14, 2.5, 0))
        four = base + [{"id": "bench#4", "type": "bench", "x": 14, "z": 7.5, "yaw_deg": 180}]
        u = {"kind": "add_once", "args": {"n": 1}}
        self.assertEqual(X.eval_ext_unit(u, four, base, self.spec)["verdict"], "satisfied")
        self.assertEqual(X.eval_ext_unit(u, four, four, self.spec)["verdict"], "unsatisfied")  # 基準が4台なら、もう1台足していない
        self.assertEqual(X.eval_ext_unit({"kind": "count_pref", "args": {"min": 2, "max": 2}}, base, None, self.spec)["verdict"], "unsatisfied")

    def test_clear_region_radius_only_when_stated(self):
        X, lay = self.X, _lay((10, 7.0, 180), (6, 7.5, 180), (14, 2.5, 0))  # 中心距離 2.0 m、外形は円に入る
        no_r = X.eval_ext_unit({"kind": "clear_region", "args": {"radius_m": None}}, lay, None, self.spec)
        r2 = X.eval_ext_unit({"kind": "clear_region", "args": {"radius_m": 2.0}}, lay, None, self.spec)
        self.assertEqual(no_r["verdict"], "undeterminable")
        self.assertGreater(no_r["overlap_area_m2"], 0)
        self.assertEqual(r2["verdict"], "unsatisfied")  # 外形で採点（中心だけなら 2.0 m ちょうどで境界）
        far = _lay((10, 8.6, 180), (6, 7.5, 180), (14, 2.5, 0))
        self.assertEqual(X.eval_ext_unit({"kind": "clear_region", "args": {"radius_m": 2.0}}, far, None, self.spec)["verdict"], "satisfied")

    def test_detection_table_separates_intended_and_missing(self):
        t = self.X.detection_table([{"person": "A", "ideal_count": 4, "detected_count": 3, "public_count": 3}])[0]
        self.assertEqual((t["intended_difference_vs_public"], t["detection_missing"], t["detection_extra"]), (1, 1, 0))

    def test_tree_registration_and_direction_of_operation(self):
        X = self.X
        case = M26.all_cases()["s5_clear_conflict"]
        sp = X.tree_scene(M26.R.build_scene_public(case), "T1")
        self.assertEqual(X.check_registration(sp), {"double_registered": [], "duplicate_movable_ids": []})
        base = [dict(o, type=o.get("type", "bench")) for o in sp["initial_layout"]]
        a = X.move_toward(base, "bench#1", "T1", 2.0)
        b = X.move_toward(base, "T1", "bench#1", 2.0)
        va, vb = X.validate_move(base, a, "bench#1"), X.validate_move(base, b, "T1")
        self.assertEqual([m["id"] for m in va["moved"]], ["bench#1"])
        self.assertEqual([m["id"] for m in vb["moved"]], ["T1"])
        rev = X.validate_move(base, a, "T1")  # 「木をベンチへ」なのにベンチが動いた
        self.assertFalse(rev["target_moved"])
        self.assertEqual([m["id"] for m in rev["non_target_moved"]], ["bench#1"])
        fixed = X.validate_move(base, base + [{"id": "T2", "type": "tree", "x": 13, "z": 5, "yaw_deg": 0}], "T1")
        self.assertFalse(fixed["ok"])
        anchors = [dict(x) for x in sp["spec"]["fixed_anchors"]]
        ra = {(r["subject"], r["reference"]): r for r in X.relations_after(a, anchors, [("bench#1", "T1"), ("T1", "T2")])}
        rb = {(r["subject"], r["reference"]): r for r in X.relations_after(b, anchors, [("bench#1", "T1"), ("T1", "T2")])}
        self.assertAlmostEqual(ra[("bench#1", "T1")]["dist_m"], 2.0, places=3)
        self.assertAlmostEqual(rb[("bench#1", "T1")]["dist_m"], 2.0, places=3)
        self.assertNotEqual(ra[("T1", "T2")]["dist_m"], rb[("T1", "T2")]["dist_m"])  # 木が動くと木どうしの関係も変わる

    def test_plaza_measures_shape(self):
        m = self.X.plaza_measures(_lay((10, 5, 180), (1, 9, 180), (19, 1, 0)), self.spec)
        self.assertEqual(m["center_overlap_objects"], ["bench#1"])
        self.assertEqual(m["n_peripheral_zones"], 2)


if __name__ == "__main__":
    unittest.main()
