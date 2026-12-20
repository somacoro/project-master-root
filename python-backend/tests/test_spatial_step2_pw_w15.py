"""pw-dev-v15 の単体テスト（無送信。v15 で直した局所の処理・失敗の区別・U10・採点・送信の経路の偽の確認と、保存した作業単位の要約）。

実行: cd python-backend && PLAZA_API_DISABLED=1 python -m unittest tests.test_spatial_step2_pw_w15
  TestLocal15    … V15-1 の対照（v1_cases）を v15 の経路で全て満たす。数量の単位・案の番号の除外
  TestRecords15  … 同じ目的群の代表が入力の順に依らない、export_records が v15 の一覧を行として足す（12/21 に見つけた不具合の回帰）
  TestSupport15  … I′ の記録の分類（空・形式不正・応答なし・技術失敗・未送信）、欄の欠け（PH15-12）
  TestU10_15     … 負例（10 形式）を全て検出し、目印のない対照は検出しない
  TestScore15    … 許容される読み・変異の検出・対の集計の除外
  TestSend15     … 送信本文が固定した公開の入力と一致、偽の送信で二重送信なし・再利用の拒否・承認なしで送信口を作れない
  TestGen15      … pipeline15 が pipeline14 からの機械的な置き換えと一致
  TestSavedRun15 … 保存した進捗（作業単位が完了し、基準を満たしていること）。出力がない時は skip
"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "analysis"))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v15 as K  # noqa: E402
import spatial_step2_pw_v15_diag as DG  # noqa: E402
import spatial_step2_pw_v15_gen as GEN  # noqa: E402
import spatial_step2_pw_v15_send as SD  # noqa: E402

sys.argv = _ARGV

from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_w15 import interpret15 as I15  # noqa: E402
from plaza_backend.consensus_w15 import records15 as RC15  # noqa: E402
from plaza_backend.consensus_w15 import score15 as SC  # noqa: E402
from plaza_backend.consensus_w15 import support15 as S15  # noqa: E402
from plaza_backend.consensus_w15 import u10_15 as U10  # noqa: E402
from plaza_backend.consensus_w15 import units15 as U15  # noqa: E402

_CTX = {}


def ctx():
    if not _CTX:
        spec, cx = K.KB.ctx()
        _CTX.update(spec=spec, cx=cx, states=K.base_states(spec, cx))
    return _CTX["spec"], _CTX["cx"], _CTX["states"]


class TestLocal15(unittest.TestCase):
    def test_v1_cases_v15_path(self):
        spec, cx, states = ctx()
        bad = []
        for cid, c in K.v1_cases().items():
            o, ok = K.run_case(c, "v15", spec, cx, states)
            if not ok:
                bad.append((cid, o.get("exception") if isinstance(o, dict) else None))
        self.assertEqual(bad, [])

    def test_units(self):
        self.assertIn("本", U15.units_of("planted_trees"))
        self.assertIn("基", U15.units_of("roof_count"))
        self.assertTrue(U15.check_quantity("planted_trees", {"value": 2, "unit": "台", "mode": "total"}, "新しい木を2台植えたい"))
        self.assertEqual(U15.check_quantity("planted_trees", {"value": 3, "unit": "本", "mode": "total"}, "新しい木を3本植えたい"), [])
        self.assertEqual(set(U15.quantity_pairs15("P002の木を増やして")), set())
        self.assertIn((3, "本"), set(U15.quantity_pairs15("新しい木を3本植えたい")))


class TestRecords15(unittest.TestCase):
    def test_export_records_v15_lists_are_rows(self):
        spec, cx, states = ctx()
        r = K.run_v15("席を削ってまで新しい木を増やさなくていいです。", [dict(K.CMP("seats", "planted_trees", "席を削ってまで新しい木を増やさなくていい", "conditional", t="conditional_concession"),
                                                                              concession={"decrease_of": None, "magnitude_word": None}, condition_text="席を削ってまで")], spec, cx, states)
        st = K.apply_store(RC15.RecordStore15(["Z"]), [r])
        rows = st.export_records("Z")
        self.assertIsInstance(rows, list)
        self.assertTrue(any(x.get("type") == "conditional_protect15" for x in rows))

    def test_alias_order_independent(self):
        spec, cx, states = ctx()
        c = K.v1_cases()["O1"]
        o, ok = K.run_case(c, "v15", spec, cx, states)
        self.assertTrue(ok, o)


class TestSupport15(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(S15.classify_entry(None)[0], "not_attempted")
        self.assertEqual(S15.classify_entry({"raw": None, "error": None})[0], "no_response")
        self.assertEqual(S15.classify_entry({"raw": None, "error": {"kind": "timeout"}})[0], "technical_failure")
        self.assertEqual(S15.classify_entry({"raw": "{not json", "error": None})[0], "format_invalid")
        self.assertEqual(S15.classify_entry({"raw": '{"evidence": []}', "error": None})[0], "empty_evidence")

    def test_field_gaps(self):
        it = SD.hold_item("木は増やさなくていい")
        self.assertEqual(S15.field_gaps(json.dumps({"evidence": [it]}, ensure_ascii=False))["n_items_with_gaps"], 0)
        it.pop("persistence")
        self.assertEqual(S15.field_gaps(json.dumps({"evidence": [it]}, ensure_ascii=False))["gaps"][0]["missing"], ["persistence"])
        self.assertIsNone(S15.field_gaps("{bad"))


class TestU10_15(unittest.TestCase):
    def test_negative_selftest(self):
        r = U10.negative_selftest(["EVALMARK-XYZ", "評価側の条件"])
        self.assertTrue(r["ok"], r)
        self.assertTrue(r["clean_control_not_detected"])
        self.assertGreaterEqual(r["n_forms"], 10)


class TestScore15(unittest.TestCase):
    def test_gold_passes_and_mutations_detected(self):
        for x in DG.ITEMS:
            self.assertTrue(SC.score_l1(x["gold"], x["readings"])["ok"], x["id"])
        x = next(i for i in DG.ITEMS if i["id"] == "D15-01")
        m = copy.deepcopy(x["gold"])
        m[0]["comparison"] = dict(m[0]["comparison"], preferred=m[0]["comparison"]["over"], over=m[0]["comparison"]["preferred"])
        self.assertFalse(SC.score_l1(m, x["readings"])["ok"])
        self.assertFalse(SC.score_l1([], x["readings"])["ok"])

    def test_pairs_exclusion(self):
        per = {"A": {"L1": {"ok": True}, "key": [1]}, "B": {"excluded": True}}
        r = SC.aggregate_pairs([{"pair_id": "p", "a": "A", "b": "B", "relation": "should_keep", "level": "L1"}], per)
        self.assertEqual(r["n"], 0)


class TestSend15(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (SD.PROT / "diag15_inputs.json").exists():
            raise unittest.SkipTest("固定した公開の入力がない")
        cls.inp, cls.plan, cls.hashes = SD.load_inputs()
        cls.calls = SD.build_calls(cls.inp, cls.plan)

    def test_payload_matches_fixed(self):
        self.assertEqual(len(self.calls), self.plan["n_items"])
        self.assertTrue(all(c["payload_matches_fixed"] for c in self.calls))

    def test_fake_no_double_send_and_reuse_refusal(self):
        calls = self.calls[:3]
        caps = SD.caps_of(1.0, len(calls))
        dsg = dict(SD.design(calls, self.hashes, caps), run_id_for_ledger="pw-v15-unittest")
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "run"
            _, r1, in1, lg1, s1 = SD.run_fake("t", calls, dsg, {}, d=d)
            self.assertEqual(len(in1.sent), 3)
            self.assertEqual(lg1.totals()["calls"], 3)
            _, r2, in2, _, s2 = SD.run_fake("t", calls, dsg, {}, d=d)
            self.assertEqual(len(in2.sent), 0)
            with self.assertRaises(SD.ReuseRefused):
                SD.run_fake("t", calls, dict(dsg, design_sha256="0" * 64), {}, d=d)

    def test_real_transport_not_constructible(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(IO.NotApproved):
                SD.make_real_transport(SD.REAL_RUN_PREFIX + "x", Path(td) / "none.json", "0" * 64, http_fn=lambda *a: None, headers_fn=lambda: {})
        with self.assertRaises(SystemExit):
            SD.cmd_real(None)


class TestGen15(unittest.TestCase):
    def test_pipeline15_generated(self):
        self.assertTrue(GEN.check())


class TestSavedRun15(unittest.TestCase):
    UNITS = ("V15-1_local_fixes", "V15-2_failure_boundary", "V15-3_diag_conditions", "V15-4_send_fake", "V15-4c_fake_scoring")

    def test_progress(self):
        if not K.PROGRESS.exists():
            raise unittest.SkipTest("保存した進捗がない")
        d = json.loads(K.PROGRESS.read_text(encoding="utf-8"))
        for u in self.UNITS:
            with self.subTest(unit=u):
                self.assertIn(u, d["units"])
                self.assertEqual(d["units"][u].get("status"), "done")
                self.assertTrue(d["units"][u].get("all_criteria_met"), d["units"][u].get("criteria"))
                self.assertEqual(d["units"][u].get("api_calls", 0), 0)


if __name__ == "__main__":
    unittest.main()
