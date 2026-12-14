"""段階B（2026-12-08、比較計画§7.5）のテスト。API を使わない（設計・採点の部品と、保存済みの偽通信の確認結果だけ）。

python -m unittest tests.test_spatial_step2_stageb -v（python-backend で、PLAZA_API_DISABLED=1 で実行）

対象:
- 版の固定（段階Bの設計ハッシュ、段階A・v2.7 FH の凍結が変わっていないこと）
- 新規4場面（幾何・見本・私的条件・理想図の抽出）、方式の実行順の均衡、補助診断の固定履歴の事前確認と数値なしの発話
- 上限と試算（472・32・504 試行、最悪 20.784・1.44 USD）、組ごとの再試行枠
- 段階Bの採点の規則（列の軸、台数、近さ、役割による理想の対応、具体値の候補）
- 書き出しの束が方式名・次案・E を含まないこと、自然な訂正の分類・具体値の分類の論理（偽通信の確認結果の上で）

部品と経路の確認であり、実 LLM の能力・段階Bの成績・方式の優劣は検証しない。
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import spatial_step2_pub26 as M26  # noqa: E402
import spatial_step2_pub27 as M27  # noqa: E402
import spatial_step2_stageb as M  # noqa: E402
import spatial_step2_stageb_design as D  # noqa: E402
import spatial_step2_stageb_report as RPT  # noqa: E402
from plaza_backend.consensus_b import stageb_score as SS  # noqa: E402

CHECKS = M.OUT / "checks"


def _unit(utt, k, kind, target, persistence="persistent", mention="new", refs=(), **args):
    return {"uid": f"{utt}:{k}", "utt": utt, "speaker": utt.split("-")[0], "kind": kind, "target": target, "args": args,
            "persistence": persistence, "mention": mention, "refs": list(refs), "quote": "", "strength": "wish"}


class FrozenTest(unittest.TestCase):
    def test_stage_b_design_unchanged(self):
        man = M._load(M.MANIFEST_PATH)
        self.assertEqual(M.current_design_sha256(), man["design_sha256"])

    def test_stage_a_and_v27_unchanged(self):
        self.assertTrue(M26.frozen_state()["unchanged"])
        self.assertEqual(M27.current_design_sha256(), M27._load(M27.MANIFEST_PATH)["design_sha256"])

    def test_checks_all_passed_before_freeze(self):
        chk = M._load(CHECKS / "checks_summary.json")
        self.assertTrue(chk["all_pass"])


class DesignTest(unittest.TestCase):
    def test_scenes_and_balance(self):
        r = M.check_scenes()
        self.assertTrue(r["pass"], r)
        self.assertEqual(len(D.schedule()), 8)

    def test_witness_e_only_and_role_of_not_public(self):
        for c in D.main_scenes():
            pub = json.dumps(M26.R.build_scene_public(c), ensure_ascii=False)
            self.assertNotIn("witness", pub)
            self.assertNotIn("role_of", pub)

    def test_aux_precheck_and_numeric_free(self):
        for h in D.aux_histories():
            case = D.aux_case(h)
            anchors = M26.R.build_scene_public(case)["spec"]["fixed_anchors"]
            pc = SS.aux_precheck(h, anchors, D.POINTS)
            self.assertTrue(pc["room_for_improvement"] and pc["other_satisfied_in_previous"] >= 1 and pc["witness_both"], (h["hist_id"], pc))
            if h["kind"] in ("distance", "position"):
                for u in h["utterances"] + [h["correction"]]:
                    self.assertTrue(SS.numeric_free(u["text"]), u["text"])
        self.assertEqual(sorted(h["corrector"] for h in D.aux_histories()), ["A", "A", "B", "B"])

    def test_caps_and_worst_case(self):
        self.assertEqual(sum(D.MAIN_ROLE_CAPS.values()), 472)
        self.assertEqual(sum(D.AUX_ROLE_CAPS.values()), 32)
        e = M._load(M.PROTO / "estimate.json")
        self.assertEqual(e["worst_all_attempts_usd"], {"main": 20.784, "aux": 1.44, "total": 22.224})
        self.assertTrue(e["prices_match_plan"])

    def test_retry_quota_per_group(self):
        d = Path(tempfile.mkdtemp())
        ap = M._load(M._fake_approval(d, "main"))
        prices = {M.MODEL_CFG["model"]: {"input": 2.0, "output": 10.0}}
        g = M.StageBBudgetGuard(d / "b.json", M.stageb_caps(ap, prices), ledger_totals_fn=lambda: {"cost_usd": 0.0})
        self.assertTrue(g.allow_retry({"group_id": "g1", "retry_segment": "I"})[0])
        self.assertTrue(g.allow_retry({"group_id": "g1", "retry_segment": "I"})[0])
        self.assertTrue(g.allow_retry({"group_id": "g1", "retry_segment": "I"})[0])
        self.assertFalse(g.allow_retry({"group_id": "g1", "retry_segment": "I"})[0])
        self.assertTrue(g.allow_retry({"group_id": "g2", "retry_segment": "I"})[0])
        self.assertTrue(g.allow_retry({"group_id": "g1", "retry_segment": "P:shared"})[0])
        self.assertFalse(g.allow_retry({"group_id": "g1", "retry_segment": "P:shared"})[0])
        self.assertFalse(g.allow_retry({"group_id": "g1", "retry_segment": "unknown"})[0])


class ScoringTest(unittest.TestCase):
    def test_rule_checks(self):
        r = M.scoring_rule_checks()
        self.assertTrue(r["pass"], r)

    def test_aux_not_generated(self):
        h = D.aux_histories()[0]
        anchors = M26.R.build_scene_public(D.aux_case(h))["spec"]["fixed_anchors"]
        s = SS.aux_score(h, None, anchors, D.POINTS)
        self.assertEqual((s["improved"]["verdict"], s["maintained"]["verdict"], s["both"]), ("not_generated", "not_generated", "not_generated"))


class ReportLogicTest(unittest.TestCase):
    """保存済みの偽通信の確認結果（checks/）の上で、集計の論理を確かめる。"""

    def test_packets_hide_method_and_e(self):
        tmp = Path(tempfile.mkdtemp())
        old = (RPT.BLIND, RPT.main_base)
        try:
            RPT.BLIND = tmp / "blind"
            RPT.main_base = lambda rid: CHECKS / "c2_all"

            class A:
                run_id = "c2_all"
            RPT.cmd_packets(A)
            pk = json.loads((tmp / "blind" / "packets.json").read_text(encoding="utf-8"))["packets"]
            txt = json.dumps(pk, ensure_ascii=False)
            for word in ('"FH"', '"RG"', "method", "e_scores", "ideal", "witness", "conditions", "reason_claimed", "agreed", "round_limit"):
                self.assertNotIn(word, txt, msg=f"packet contains {word}")
            self.assertEqual(len(pk), 16)
            mp = json.loads((tmp / "blind" / "mapping_sealed.json").read_text(encoding="utf-8"))["mapping"]
            self.assertEqual(sorted((v["group_id"], v["method"]) for v in mp.values()),
                             sorted((g["group_id"], m) for g in D.schedule() for m in ("FH", "RG")))
        finally:
            RPT.BLIND, RPT.main_base = old

    def test_main_row_reached_on_fake(self):
        base = CHECKS / "c2_all"
        g = D.schedule()[0]
        sc = RPT.scenes()
        row = RPT.main_row(g, "FH", RPT.load_slot(base, g["group_id"], "FH"), RPT.load_shared(base, g["group_id"]), sc[g["case_id"]], 1)
        self.assertEqual(row["category"], "reached")
        self.assertTrue(row["first_proposal_agreement"])
        none = RPT.main_row(g, "FH", None, None, sc[g["case_id"]], 1)
        self.assertEqual(none["category"], "not_run")
        self.assertIsNone(none["ideal_pos_sum_m"])

    def test_natural_correction_and_numeric(self):
        base = CHECKS / "c3_limit"
        gid = "b2_shared_distance__r1"
        slot = RPT.load_slot(base, gid, "FH")
        anchors, points, initial = RPT.scene_geo(RPT.scenes()["b2_shared_distance"])
        N = lambda *ids: {"mode": "named", "ids": list(ids)}  # noqa: E731
        units = [_unit("B-in-1", 1, "dist", N("bench#3"), ref="plaza_center", op=">=", v=2.5),
                 _unit("A-r1-1", 1, "move_closer", N("bench#3"), "operation", ref="plaza_center")]
        nc = RPT.natural_correction(units, slot["snap"], initial, anchors, points, slot["summary"])
        self.assertEqual((nc["category"], nc["correction_utt"], nc["improved"], nc["maintained"], nc["both"]),
                         ("scored", "A-r1-1", "not_improved", "maintained", "not_both"))
        only_other = RPT.natural_correction(units[1:], slot["snap"], initial, anchors, points, slot["summary"])
        self.assertEqual(only_other["category"], "no_satisfied_wish_of_other")
        self.assertEqual(RPT.natural_correction([], slot["snap"], initial, anchors, points, slot["summary"])["category"], "no_correction")
        # §4: 量を言わない操作も、指定方向へ 0.10 m 以上動けば改善（公開希望の採点の「量は判定不能」を改善の判定に持ち込まない）
        import copy
        snap2 = copy.deepcopy(slot["snap"])
        p2 = next(p for p in snap2["proposals"] if p["proposal_id"] == "P002")
        next(o for o in p2["layout"] if o["id"] == "bench#3")["z"] -= 0.5
        for d, want in (("S", "improved"), ("N", "not_improved")):
            op = [units[0], _unit("A-r1-1", 1, "move_dir", N("bench#3"), "operation", dir=d)]
            nc2 = RPT.natural_correction(op, snap2, initial, anchors, points, slot["summary"])
            self.assertEqual((nc2["category"], nc2["improved"]), ("scored", want), d)
        row = {"category": "no_agreement_limit"}
        self.assertEqual(RPT.numeric_class({"A-in-1": (True, "2m")}, {}, row, [])["category"], "from_shared_initial")
        self.assertEqual(RPT.numeric_class({"A-in-1": (False, "")}, {"A-r2-1": (True, "3m")}, row, ["A-r1-1", "A-r2-1"])["category"],
                         "after_first_proposal")
        self.assertEqual(RPT.numeric_class({"A-in-1": (False, "")}, {}, row, [])["category"], "none_until_end")
        self.assertEqual(RPT.numeric_class({}, {}, {"category": "technical_failure"}, [])["category"], "unclassifiable")
        self.assertEqual(RPT.numeric_class({}, {}, {"category": "not_run"}, [])["category"], "unclassifiable")


if __name__ == "__main__":
    unittest.main()
