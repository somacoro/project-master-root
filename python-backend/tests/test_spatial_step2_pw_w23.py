"""pw-dev-v23 の単体テスト（研究 API を使わない・認証情報を読まない）。重い対話は作業単位の確認で行い、ここでは部品だけを確かめる。

  python -m unittest tests.test_spatial_step2_pw_w23
"""
import copy
import json
import os
import tempfile
import sys
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
BE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BE))

from plaza_backend.consensus_w21 import transport21 as T21  # noqa: E402
from plaza_backend.consensus_w22 import transport22 as T22  # noqa: E402
from plaza_backend.consensus_w23 import boundary23 as BD  # noqa: E402
from plaza_backend.consensus_w23 import control23 as CT  # noqa: E402
from plaza_backend.consensus_w23 import evaluate23 as EV  # noqa: E402
from plaza_backend.consensus_w23 import interpret23 as I23  # noqa: E402
from plaza_backend.consensus_w23 import link23 as LK  # noqa: E402
from plaza_backend.consensus_w23 import realport23 as RP  # noqa: E402
from plaza_backend.consensus_w23 import send23 as SD  # noqa: E402

MARK = "テスト用に作った私的な文（どの班の資料とも別）"
OK = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}


def rec(r, p, t):
    return {"utterance_id": f"round{r}-{p}", "person": p, "round": r, "text": t, "call_id": f"{r}{p}", "attempt": 1}


class TestUsage(unittest.TestCase):
    def test_complete_usage(self):
        self.assertIsNone(SD.usage_problem23(OK, "x"))
        self.assertIsNone(SD.usage_problem23({"prompt_tokens": 1, "completion_tokens": 0}, ""))

    def test_missing_or_partial_usage_is_a_problem(self):
        for u in (None, {}, {"prompt_tokens": 10}, {"completion_tokens": 5}, dict(OK, completion_tokens=None), dict(OK, prompt_tokens=0), dict(OK, total_tokens=1), dict(OK, completion_tokens=-1), dict(OK, prompt_tokens=True)):
            self.assertIsNotNone(SD.usage_problem23(u, "x"), u)
        self.assertIsNotNone(SD.usage_problem23({"prompt_tokens": 1, "completion_tokens": 0}, "text"))

    def test_settlement_price_covers_every_listed_price(self):
        s = SD.PRICE_STANDARD23
        self.assertGreaterEqual(SD.PRICE23["in"], 1.1 * max(s["in"], s["cached_read"], s["cache_write_30m"]) - 1e-15)
        self.assertGreaterEqual(SD.PRICE23["out"], 1.1 * s["out"] - 1e-15)


class TestProvenance(unittest.TestCase):
    LOG = [rec(0, "X", MARK), rec(0, "Y", "別の文"), rec(1, "X", MARK)]

    def test_repeated_sentence_is_bound_by_position(self):
        u = {"history": [{"round": "round0", "speaker": "X", "text": MARK}, {"round": "round0", "speaker": "Y", "text": "別の文"}, {"round": "round1", "speaker": "X", "text": MARK}]}
        got = [(b[3] or {}).get("utterance_id") for b in BD.bind_entries23("FH", u, self.LOG, 1)]
        self.assertEqual(got, ["round0-X", "round0-Y", "round1-X"])

    def test_changed_round_or_order_is_not_bound(self):
        u = {"history": [{"round": "round0", "speaker": "X", "text": MARK}, {"round": "round0", "speaker": "X", "text": MARK}]}
        self.assertIn(None, [b[3] for b in BD.bind_entries23("FH", u, self.LOG, 1)])
        p = {"public": {"utterances": [{"speaker": "Y", "text": "別の文"}, {"speaker": "X", "text": MARK}]}}
        self.assertTrue(all(b[3] is None for b in BD.bind_entries23("P", p, self.LOG, 1)))

    def test_private_text_outside_utterance_fields_is_unexplained(self):
        self.assertEqual(BD.scan_saved23({"utterances": [{"utterance_id": "round0-X", "text": MARK}]}, {"X": [MARK]}, ("X", "Y"), self.LOG)["unexplained"], [])
        self.assertEqual(len(BD.scan_saved23({"note": MARK}, {"X": [MARK]}, ("X", "Y"), self.LOG)["unexplained"]), 1)
        self.assertEqual(len(BD.scan_saved23({"utterances": [{"utterance_id": "round0-Y", "text": MARK}]}, {"X": [MARK]}, ("X", "Y"), self.LOG)["unexplained"]), 1)


class TestApproval(unittest.TestCase):
    def make(self, unit="connect", mode="fake", **over):
        lim = CT.UNIT_LIMITS23[unit]
        rid = (CT.FAKE_RUN_PREFIX23 if mode == "fake" else CT.REAL_RUN_PREFIX23) + "t"
        mc = {r: {"model": CT.MODEL23, "reasoning_effort": CT.EFFORT23, "max_completion_tokens": n} for r, n in CT.OUTPUT_CAPS23.items()}
        caps = dict({"approved_usd": lim["approved_usd"], "max_attempts": lim["max_attempts"], "max_billing_unknown": 2, "max_transport_attempts_per_call": 2, "logical_calls": copy.deepcopy(lim["logical_calls"])}, **over)
        d = T22.design22(unit, rid, CT.run_conditions23(rid, unit, {"model_cfg": mc}, {}), caps, "A")
        a = {"approved_usd": caps["approved_usd"], "approved_by": "t", "approved_at": "t", "quote": "t", "run_id": rid, "unit": unit, "design_sha256": d["design_sha256"], "ledger_at_approval_usd": 0.0, "ledger_rows_at_approval": 0,
             "ledger_sha256_at_approval": __import__("hashlib").sha256(b"").hexdigest(), "max_attempts": caps["max_attempts"], "max_billing_unknown": 2, "budget_rule": "A", "mock": mode == "fake"}
        return rid, d, a

    def probs(self, rid, d, a, mode):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "ledger.jsonl"
            p.write_text("")
            return CT.approval_problems23(a, rid, d, p, set(), mode)[0]

    def test_kinds_do_not_mix(self):
        rid, d, a = self.make(mode="fake")
        self.assertEqual(self.probs(rid, d, a, "fake"), [])
        self.assertTrue(self.probs(rid, d, a, "real"))
        rid, d, a = self.make(mode="real")
        self.assertEqual(self.probs(rid, d, a, "real"), [])
        self.assertTrue(self.probs(rid, d, dict(a, mock=True), "real"))
        self.assertTrue(self.probs(rid, d, None, "real"))

    def test_real_caps_cannot_exceed_the_units(self):
        for over in ({"approved_usd": 0.73}, {"max_attempts": 7}, {"logical_calls": {"P": 2, "I": 1, "FH": 1}}, {"max_transport_attempts_per_call": 3}):
            rid, d, a = self.make(mode="real", **over)
            self.assertTrue(self.probs(rid, d, a, "real"), over)

    def test_design_change_is_refused(self):
        rid, d, a = self.make(mode="real")
        d2 = copy.deepcopy(d)
        d2["conditions"]["model_cfg"]["P"]["model"] = "other"
        self.assertTrue(self.probs(rid, d2, a, "real"))
        self.assertFalse(T21.design_ok21(d2))

    def test_gate_ledger_kind(self):
        rid, d, a = self.make()
        with tempfile.TemporaryDirectory() as t:
            real = Path(t) / "api_ledger.jsonl"
            with self.assertRaises(T22.NotConnected22):
                CT.Gate23(d, a, rid, real, real, "fake")
            with self.assertRaises(T22.NotConnected22):
                CT.Gate23(d, a, rid, Path(t) / "other.jsonl", real, "real")


class TestPort(unittest.TestCase):
    def test_real_port_is_off_by_default(self):
        with self.assertRaises(T22.NotConnected22):
            RP.RealPort23("real", "nd23-t", check=lambda: [])
        with self.assertRaises(T22.NotConnected22):
            RP.RealPort23("loopback", "x", endpoint="https://api.openai.com/v1/chat/completions")

    def test_error_text_is_not_kept(self):
        e = RP._error_fields(json.dumps({"error": {"type": "t", "code": "c", "message": "secret-looking text"}}))
        self.assertNotIn("secret", json.dumps(e))


class TestPriorityWithdrawal(unittest.TestCase):
    U = {"utterance_id": "round2-X"}

    def conv(self, text, *events):
        return I23.convert23(list(events), dict(self.U, text=text))

    def test_priority_only(self):
        t = "屋根の下の席を優先という話は取り消します。"
        out, log = self.conv(t, {"kind": "withdrawal", "span": t[:-1], "target": {"item": "covered_seats"}})
        self.assertEqual((out[0]["kind"], log[0]["item"]), ("priority_withdrawal23", "covered_seats"))
        out, log = self.conv(t, {"kind": "importance_comparison", "span": t[:-1], "comparison": {"preferred": "covered_seats", "over": "lawn_area"}})
        self.assertEqual(out[0]["kind"], "priority_withdrawal23")
        self.assertNotIn("comparison", out[0])

    def test_wish_withdrawal_and_new_priority_are_kept(self):
        t = "屋根の下の席の希望は取り下げます。"
        self.assertEqual(self.conv(t, {"kind": "withdrawal", "span": t[:-1], "target": {"item": "covered_seats"}})[1], [])
        t = "芝生の優先は取り消して、屋根の下の席を優先してほしいです。"
        for sp in (t[:-1], "屋根の下の席を優先してほしい"):
            out, log = self.conv(t, {"kind": "importance_comparison", "span": sp, "comparison": {"preferred": "covered_seats", "over": "lawn_area"}})
            self.assertEqual((out[0]["kind"], log), ("importance_comparison", []))

    def test_evaluator_reads_the_clause(self):
        self.assertTrue(EV.priority_withdrawal_clauses23("屋根の下の席を優先という話は取り消します。")[1])
        self.assertFalse(EV.priority_withdrawal_clauses23("屋根の下の席の希望は取り下げます。")[1])


class TestLink(unittest.TestCase):
    def st(self):
        u = lambda r, p, about, la, ch=None: {"utterance_id": f"round{r}-{p}", "person": p, "round": r, "text": "席を増やしてほしい", "about": about, "latest_attempt": la, "reaction_choice": ch, "reaction_to": about if ch else None}  # noqa: E731
        us = [u(0, p, "P000", None) for p in "XY"] + [u(1, p, "P001", "P001", "request_change") for p in "XY"] + [u(2, p, "P001", "P002", "request_change") for p in "XY"] + [u(3, p, "P003", "P003", "accept") for p in "XY"]
        at = [{"proposal_id": f"P00{i + 1}", "round": f"round{i}", "class": c, "valid": v, "base": b} for i, (c, v, b) in enumerate((("proposed", True, "P000"), ("invalid_content", False, "P001"), ("proposed", True, "P001")))]
        return {"dialogue": "d", "method": "B", "utterances": us, "attempt_log": at, "proposals": [], "terminated": {"reason": "all_explicit_accept"}}

    def test_no_layout_attempt_is_skipped(self):
        s = self.st()
        L = LK.link_utterances23(s)
        self.assertEqual(L["seen_mismatch"], [])
        r = next(x for x in L["rows"] if x["utterance_id"] == "round1-X")
        self.assertEqual((r["next_valid"]["attempt_id"], [g["attempt_id"] for g in r["gap_attempts"]]), ("P003", ["P002"]))
        self.assertEqual(LK.next_reaction23(s, L["history"], "P002", "X")["status"], "no_layout_no_target")
        self.assertEqual(LK.next_reaction23(s, L["history"], "P003", "X")["choice"], "accept")
        self.assertEqual(LK.next_reaction23(s, L["history"], "P001", "X")["utterance_id"], "round1-X")


if __name__ == "__main__":
    unittest.main()
