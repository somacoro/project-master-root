"""pw-dev-v22 の単体テスト（研究 API を使わない）。重い対話は作業単位の確認で行い、ここでは部品だけを確かめる。

  python -m unittest tests.test_spatial_step2_pw_w22
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
BE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BE))

from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_w13 import fhops13 as FO  # noqa: E402
from plaza_backend.consensus_w22 import boundary22 as BD  # noqa: E402
from plaza_backend.consensus_w22 import campaign22 as CP  # noqa: E402
from plaza_backend.consensus_w22 import control22 as CT  # noqa: E402
from plaza_backend.consensus_w22 import evaluate22 as EV  # noqa: E402
from plaza_backend.consensus_w22 import fh22 as FH  # noqa: E402
from plaza_backend.consensus_w22 import transport22 as T22  # noqa: E402

MARK = "テスト用に作った私的な文（どの班の資料とも別）"


class TestFH(unittest.TestCase):
    def p(self, d):
        return FH.parse_output22(json.dumps(d))

    def test_contract_names_every_required_field(self):
        for op, keys in FO.OP_KEYS.items():
            self.assertIn(f'"op": "{op}"', FH.CONTRACT22)
            self.assertEqual(set(FH.op_format22()[op]), {"op"} | set(keys))

    def test_nested_types_do_not_raise(self):
        for op in (["add_object"], {"name": "add_object"}, 1):
            self.assertTrue(self.p({"status": "proposed", "ops": [{"op": op, "type": "bench", "slot": "s"}]})[1].startswith("schema_field_type:op"))
        self.assertEqual(self.p({"status": "proposed", "ops": [{"type": "bench", "slot": "s"}]})[1], "schema_op_field_missing:0")
        self.assertEqual(self.p({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "s", "x": True}]})[1], "schema_field_type:x:0")

    def test_v21_distinctions_are_kept(self):
        self.assertEqual(self.p({"status": "proposed"})[1], "schema_ops_missing")
        self.assertEqual(self.p({"status": "proposed", "ops": []})[0]["ops_form"], "empty_list")
        self.assertIsNone(self.p({"status": "no_change", "ops": []})[1])


class TestProvenance(unittest.TestCase):
    LOG = [{"utterance_id": "round0-X", "person": "X", "round": 0, "text": MARK, "call_id": "c", "attempt": 1}]

    def ex(self, user, role="FH", owner="X", log=None, cur=1):
        return BD.explain22(MARK, owner, role, user, json.dumps(user, ensure_ascii=False), self.LOG if log is None else log, cur)

    def test_own_public_utterance_is_explained(self):
        r = self.ex({"history": [{"speaker": "X", "text": MARK}]})
        self.assertTrue(r["ok"])
        self.assertEqual(r["by"][0]["utterance_id"], "round0-X")

    def test_direct_mix_is_not_explained(self):
        self.assertFalse(self.ex({"history": [{"speaker": "X", "text": MARK}], "note": MARK})["ok"])
        self.assertFalse(self.ex({"note": MARK})["ok"])

    def test_unrecorded_or_wrong_speaker_is_not_explained(self):
        self.assertFalse(self.ex({"history": [{"speaker": "X", "text": MARK}]}, log=[])["ok"])
        self.assertFalse(self.ex({"history": [{"speaker": "Y", "text": MARK}]})["ok"])

    def test_quote_needs_owner_first(self):
        q = {"utterance_id": "round1-Y", "person": "Y", "round": 1, "text": f"「{MARK}」に賛成です。", "call_id": "d", "attempt": 1}
        u = {"history": [{"speaker": "Y", "text": q["text"]}]}
        self.assertTrue(self.ex(u, log=self.LOG + [q])["ok"])
        self.assertFalse(self.ex(u, log=[q])["ok"])

    def test_future_round_is_not_explained(self):
        u = {"public": {"utterances": [{"speaker": "X", "text": MARK}]}}
        self.assertFalse(self.ex(u, role="P", cur=0)["ok"])
        self.assertTrue(self.ex(u, role="P", cur=1)["ok"])

    def test_other_owners_are_never_explained(self):
        r = BD.split_hits22({"OTHER": [MARK]}, ("X", "Y"), "FH", None, {"history": [{"speaker": "X", "text": MARK}]}, MARK, self.LOG, 1)
        self.assertEqual((len(r["explained"]), len(r["unexplained"])), (0, 1))

    def test_saved_scan(self):
        self.assertEqual(BD.scan_saved22({"raw": json.dumps({"span": MARK[:-1]}, ensure_ascii=False)}, {"X": [MARK[:-1]]}, ("X",), self.LOG)["unexplained"], [])
        self.assertEqual(len(BD.scan_saved22({"trace": "混入 " + MARK}, {"X": [MARK]}, ("X",), self.LOG)["unexplained"]), 1)


class TestControl(unittest.TestCase):
    def cond(self, **kw):
        c = {"model_cfg": {"P": {"model": "m"}}, "x": 1}
        c.update(kw)
        return CT.run_conditions22(c, {"d": {"methods": ["B"], "persons": {"X": CT.persona_row22(1, {"description": "a", "figure_sha256": "f1"}), "Y": CT.persona_row22(3, {"description": "b", "figure_sha256": "f2"})}}})

    def test_condition_is_fixed_and_compared(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(CT.RunControl22(t, self.cond()).open(), "new")
            self.assertEqual(CT.RunControl22(t, self.cond()).open(), "same")
            with self.assertRaises(CT.ConditionMismatch22) as e:
                CT.RunControl22(t, self.cond(x=2)).open()
            self.assertEqual(e.exception.keys, ["x"])

    def test_swapped_figures_change_the_signature(self):
        a = self.cond()
        b = self.cond()
        p = b["dialogues"]["d"]["persons"]
        p["X"]["figure_sha256"], p["Y"]["figure_sha256"] = p["Y"]["figure_sha256"], p["X"]["figure_sha256"]
        self.assertNotEqual(CT.dialogue_condition22(a, "d")["sha256"], CT.dialogue_condition22(b, "d")["sha256"])

    def test_state_without_conditions_is_refused(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "states").mkdir()
            (Path(t) / "states/d_B_state.json").write_text("{}")
            with self.assertRaises(CT.ConditionMismatch22):
                CT.RunControl22(t, self.cond()).open()

    def test_halt_keeps_first_reason(self):
        with tempfile.TemporaryDirectory() as t:
            c = CT.RunControl22(t, self.cond())
            c.halt("boundary_stop", "a")
            c.halt("cap_reached", "b")
            self.assertEqual(CT.RunControl22(t, self.cond()).halted()["reason"], "boundary_stop")
            r = CP.run_campaign22(t, c, [("d", ["B"])], None, None)
            self.assertEqual((r["stage"], r["not_started"]), ("before_open", ["d|B"]))


class TestTransport(unittest.TestCase):
    def test_real_send_stays_disabled(self):
        self.assertFalse(T22.REAL_SEND_ENABLED22)
        with self.assertRaises(T22.NotConnected22):
            T22.ChatPort22(lambda *a: None)
        self.assertIn("approval record missing", T22.approval_problems22(None, "nd-x", None, None, mode="real")[0])

    def test_port_uses_existing_send(self):
        def http(url, headers, payload, timeout):
            return {"id": "r", "model": "m", "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}
        http.is_fake22 = True
        self.assertIs(T22.ChatPort22.send, IO.ApprovalGatedChatTransport.send)
        self.assertEqual(T22.ChatPort22(http).send({"model": "m"})["text"], "{}")

    def test_decode(self):
        self.assertEqual(T22.decode22("I", "x")[0], {"text": "x"})
        self.assertEqual(T22.decode22("P", "not json")[1], "invalid_json")


class TestEvaluate(unittest.TestCase):
    def test_mentions_are_not_own_wishes(self):
        t, d = EV.drop_mentions22("Xさんの屋根の下の席の希望もわかるので、座れる場所は東側に寄せてもよいです。")
        self.assertEqual(len(d), 1)
        self.assertNotIn("屋根", t)

    def test_reversal_kinds(self):
        u = lambda r, t: {"utterance_id": f"round{r}-X", "person": "X", "round": r, "text": t}  # noqa: E731
        a = u(0, "今回は中央の芝生より屋根の下の席を優先してほしいです。")
        att = [{"round": "round0", "valid": False}]
        k = lambda t: [x["kind"] for x in EV.reversals22([a, u(1, t)], "X", 1, att)["rows"]]  # noqa: E731
        self.assertEqual(k("やっぱり今回は屋根の下の席より中央の芝生を優先してほしいです。"), ["explicit_correction"])
        self.assertEqual(k("今回は屋根の下の席より中央の芝生を優先してほしいです。"), ["unmarked_reversal"])
        self.assertEqual(EV.reversals22([a, u(1, "今回は屋根の下の席より中央の芝生を優先してほしいです。")], "X", 1, [{"round": "round0", "valid": True}])["rows"], [])

    def test_named_ids_use_public_text_and_current_base(self):
        st = {"objects": [{"id": "bench#1"}, {"id": "ntree#2"}]}
        u = [{"text": "ベンチ1を動かしてほしいです。ベンチ3台はそのままで。", "round": 1, "about": "P001"}, {"text": "ntree#2 は残してください。", "round": 1, "about": "P000"}]
        self.assertEqual(EV.named_public22(u, "P001", st, 1), ["bench#1"])

    def test_explicit_condition_survives_restatement(self):
        u = [{"utterance_id": "a", "person": "Y", "round": 0, "text": "席は少なくとも3席はほしいです。"}, {"utterance_id": "b", "person": "Y", "round": 1, "text": "もう少し席を増やしてほしいです。"}]
        self.assertEqual(EV.explicit_levels22(u, "Y", 1)[("seats", None)]["value"], 3)
        self.assertEqual(EV.explicit_levels22(u + [{"utterance_id": "c", "person": "Y", "round": 2, "text": "席はもう十分です。"}], "Y", 2), {})


if __name__ == "__main__":
    unittest.main()
