"""pw-dev-v24 の単体テスト（研究 API を使わない・認証情報を読まない）。重い対話は作業単位の確認で行い、ここでは部品だけを確かめる。

  python -m unittest tests.test_spatial_step2_pw_w24
"""
import copy
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
BE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BE))

from plaza_backend.consensus_w14 import runner14 as RN14  # noqa: E402
from plaza_backend.consensus_w21 import transport21 as T21  # noqa: E402
from plaza_backend.consensus_w22 import control22 as CT22  # noqa: E402
from plaza_backend.consensus_w22 import transport22 as T22  # noqa: E402
from plaza_backend.consensus_w24 import control24 as CT  # noqa: E402
from plaza_backend.consensus_w24 import evaluate24 as EV  # noqa: E402
from plaza_backend.consensus_w24 import faults24 as FT  # noqa: E402
from plaza_backend.consensus_w24 import match24 as MT  # noqa: E402
from plaza_backend.consensus_w24 import realport24 as RP  # noqa: E402
from plaza_backend.consensus_w24 import savedscan24 as SS  # noqa: E402
from plaza_backend.consensus_w24 import send24 as SD  # noqa: E402
from plaza_backend.consensus_w24 import transport24 as T24  # noqa: E402

REQ = "doc/research/spatial_consensus/step2_v2/pref_weights/v24/protocol/request_pw_v24_2026-12-22.md"
OLD_REQ = "doc/research/spatial_consensus/step2_v2/pref_weights/v23/protocol/request_pw_v23_2026-12-22.md"


class TestUnitLimits(unittest.TestCase):
    def test_caps_are_the_approved_ones(self):
        self.assertEqual(CT.UNIT_LIMITS24, {"connect": {"approved_usd": 1.0, "max_attempts": 6, "logical_calls": {"P": 1, "I": 1, "FH": 1}}, "pilot": {"approved_usd": 13.97, "max_attempts": 148, "logical_calls": {"P": 42, "I": 22, "FH": 10}}})

    def test_the_amendment_is_the_users_words(self):
        self.assertIn("> 上限0.72ドルを上限1ドルに変更します。", (CT.ROOT24 / CT.ADDENDUM24).read_text(encoding="utf-8"))


class TestApproval(unittest.TestCase):
    def make(self, unit="connect", mode="real", model=None, **over):
        lim = CT.UNIT_LIMITS24[unit]
        rid = (CT.FAKE_RUN_PREFIX24 if mode == "fake" else CT.REAL_RUN_PREFIX24) + "t"
        mc = {r: dict({"model": CT.MODEL24, "reasoning_effort": CT.EFFORT24, "max_completion_tokens": n, "service_tier": "default"}, **(model or {})) for r, n in CT.OUTPUT_CAPS24.items()}
        caps = dict({"approved_usd": lim["approved_usd"], "max_attempts": lim["max_attempts"], "max_billing_unknown": 2, "max_transport_attempts_per_call": 2, "logical_calls": copy.deepcopy(lim["logical_calls"])}, **over)
        c = CT.run_conditions24(rid, unit, {"model_cfg": mc, "code": {"x": "1"}}, {}, REQ)
        d, i = T22.design22(unit, rid, c, caps, "A"), c["identity"]
        a = {"approved_usd": caps["approved_usd"], "approved_by": "t", "approved_at": "t", "quote": "t", "run_id": rid, "unit": unit, "design_sha256": d["design_sha256"], "ledger_at_approval_usd": 0.0, "ledger_rows_at_approval": 0, "ledger_sha256_at_approval": hashlib.sha256(b"").hexdigest(),
             "max_attempts": caps["max_attempts"], "max_billing_unknown": 2, "budget_rule": "A", "mock": mode == "fake", "implementation_version": i["implementation_version"], "conditions_sha256": CT22.sha22(CT22.key_hashes22(c)),
             "basis": {**{k: i[k] for k in ("request_path", "request_sha256", "amendment_path", "amendment_sha256")}, "section": "t", "delegation": "t"}}
        return rid, d, a

    def probs(self, rid, d, a, mode="real"):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "ledger.jsonl"
            p.write_text("")
            return CT.approval_problems24(a, rid, d, p, set(), mode)[0]

    def test_complete_records_pass_and_kinds_do_not_mix(self):
        for unit in ("connect", "pilot"):
            rid, d, a = self.make(unit)
            self.assertEqual(self.probs(rid, d, a), [])
            self.assertTrue(self.probs(rid, d, dict(a, mock=True)))
            self.assertTrue(self.probs(rid, d, a, "fake"))
            self.assertTrue(self.probs(rid, d, None))

    def test_basis_must_name_this_request_and_amendment(self):
        rid, d, a = self.make()
        old = {"request_path": OLD_REQ, "request_sha256": CT.file_sha24(CT.ROOT24 / OLD_REQ)}
        for ch in ({"request_sha256": "0" * 64}, {"amendment_sha256": "0" * 64}, {"amendment_path": None}, {"amendment_sha256": None}, {"section": None}, {"delegation": None}, old):
            self.assertTrue(self.probs(rid, d, dict(a, basis=dict(a["basis"], **ch))), ch)
        self.assertTrue(self.probs(rid, d, dict(a, basis=None)))
        for k in ("implementation_version", "conditions_sha256", "design_sha256", "ledger_sha256_at_approval"):
            self.assertTrue(self.probs(rid, d, dict(a, **{k: "0" * 64})), k)

    def test_caps_and_settings_cannot_go_over_the_units(self):
        for over in ({"approved_usd": 1.01}, {"max_attempts": 7}, {"logical_calls": {"P": 2, "I": 1, "FH": 1}}, {"max_transport_attempts_per_call": 3}, {"max_billing_unknown": 3}):
            self.assertTrue(self.probs(*self.make(**over)), over)
        self.assertTrue(self.probs(*self.make("pilot", approved_usd=13.98)))
        for m in ({"model": "other"}, {"reasoning_effort": "medium"}, {"service_tier": "auto"}, {"max_completion_tokens": 3000}):
            self.assertTrue(self.probs(*self.make(model=m)), m)

    def test_design_change_is_refused(self):
        rid, d, a = self.make()
        d2 = copy.deepcopy(d)
        d2["conditions"]["model_cfg"]["P"]["model"] = "other"
        self.assertTrue(self.probs(rid, d2, a))
        self.assertFalse(T21.design_ok21(d2))


class TestSend(unittest.TestCase):
    def test_image_bound_covers_every_published_rule(self):
        t = SD.image_bound_table24((819, 819))
        self.assertEqual((t["patches"], t["tiles"]), (676, 4))
        self.assertLessEqual(t["max"], SD.IMAGE_TOKENS24)
        self.assertGreater(SD.patches24((833, 819)), SD.IMAGE_PATCHES24)

    def test_tier(self):
        self.assertIsNone(SD.tier_problem24("default", "default"))
        self.assertEqual(SD.tier_problem24("default", None), "service_tier_missing")
        self.assertTrue(SD.tier_problem24("default", "priority").startswith("service_tier_differs"))
        self.assertGreaterEqual(SD.TIER_WORST_MULTIPLIER24, 3.0)

    def test_real_port_is_off_by_default(self):
        with self.assertRaises(T22.NotConnected22):
            RP.RealPort24("real", "nd24-t", check=lambda: [])


class TestFaults(unittest.TestCase):
    def test_converted_exceptions_are_found(self):
        self.assertIsNone(FT.converted24({"kind": "invalid", "failure": "no_such_slot", "detail": {}}))
        self.assertIsNotNone(FT.converted24({"kind": "technical_failure", "failure": "validation_exception:KeyError"}))
        self.assertIsNotNone(FT.converted24({"kind": "technical_failure", "detail": {"exception": "KeyError", "message": "x"}}))
        self.assertIsNotNone(FT.converted24(None))

    def test_message_is_not_kept(self):
        try:
            raise RuntimeError("対話の中の文")
        except RuntimeError as e:
            d = FT.describe24(e)
        self.assertNotIn("対話の中の文", json.dumps(d, ensure_ascii=False))
        x = FT.InternalFault24("s", d)
        self.assertIsInstance(x, RN14.StopRun)
        self.assertTrue(str(x).startswith(FT.REASON24))
        self.assertIn(FT.REASON24, CT.HALT_REASONS24)


class TestPublicPart(unittest.TestCase):
    def test_only_public_fields_stay(self):
        q = T24.Transport24.public_part24({"utterance": "a", "reaction": {"choice": "accept", "to": "current", "why": "z"}, "memo": "y"})
        self.assertEqual(q, {"utterance": "a", "reaction": {"choice": "accept", "to": "current"}})
        r = T24.Transport24.text_ref24("生の応答")
        self.assertNotIn("生の応答", json.dumps(r, ensure_ascii=False))

    def test_credential_shapes_are_found(self):
        for t in ("Bea" + "rer abcdefghijkl", "s" + "k-" + "a" * 20, '"Author' + 'ization": "x"'):
            self.assertTrue(SS.RX_AUTH24.search(t), t)
        self.assertFalse(SS.RX_AUTH24.search("task-list の説明"))


class TestPriorityWithdrawal(unittest.TestCase):
    L, S_ = "今後も中央の芝生より屋根の下の席を優先してほしいです。", "今後も新しい木より屋根の下の席を優先してほしいです。"

    def run_(self, *texts):
        us = [{"utterance_id": f"round{i}-X", "person": "X", "round": f"round{i}", "text": t} for i, t in enumerate(texts)]
        return EV.prepare_texts24(us, "X", len(texts) - 1, [])

    def test_only_the_named_pair_is_withdrawn(self):
        us, wd, _ = self.run_(self.L + self.S_, "中央の芝生より屋根の下の席を優先という話は取り消します。")
        self.assertEqual((wd[-1]["status"], [x["b"] for x in wd[-1]["affects"]], [x["b"] for x in wd[-1]["kept"]]), ("applied", ["lawn_area"], ["planted_trees"]))
        t = " ".join(u["text"] for u in us)
        self.assertIn("新しい木より", t)
        self.assertNotIn("中央の芝生より", t)

    def test_unclear_target_withdraws_nothing(self):
        us, wd, _ = self.run_(self.L + self.S_, "屋根の下の席を優先という話は取り消します。")
        self.assertEqual((wd[-1]["status"], wd[-1]["affects"], wd[-1]["unresolved24"]), ("target_unresolved", [], True))
        self.assertIn("中央の芝生より", " ".join(u["text"] for u in us))

    def test_all_and_wish(self):
        self.assertEqual(len(self.run_(self.L + self.S_, "屋根の下の席を優先という話は全部取り消します。")[1][-1]["affects"]), 2)
        self.assertEqual(self.run_(self.L, "屋根の下の席の希望は取り下げます。")[1], [])


class TestMatch(unittest.TestCase):
    def test_base_is_recomputed_from_valid_layouts(self):
        rows = [("P001", "invalid_content", False), ("P002", "proposed", True), ("P003", "no_candidates", False), ("P004", "proposed", True)]
        st = {"attempt_log": [{"proposal_id": i, "class": c, "valid": v, "base": "P999", "round": f"round{k}"} for k, (i, c, v) in enumerate(rows)],
              "proposals": [{"proposal_id": i, "valid": v, "has_layout": v, "state": {"objects": [], "regions": {}} if v else None} for i, c, v in rows]}
        self.assertEqual([MT.expected_base24(st, k) for k in range(4)], ["P000", "P000", "P002", "P002"])

    def test_statuses_are_distinct(self):
        self.assertEqual(len({MT.OK, MT.NG, MT.UV, MT.TR, MT.NC, MT.NA}), 6)


if __name__ == "__main__":
    unittest.main()
