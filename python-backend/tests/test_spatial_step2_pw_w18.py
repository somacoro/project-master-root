"""pw-dev-v18 の単体テスト（研究 API を使わない）。重い対話（候補生成・選択）は作業単位の確認で行い、ここでは部品だけを確かめる。

  python -m unittest tests.test_spatial_step2_pw_w18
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
sys.path.insert(0, str(BE / "analysis"))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v18_gen as GEN  # noqa: E402
import spatial_step2_pw_v18_sem as S  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w14 import runner14 as RN14  # noqa: E402
from plaza_backend.consensus_w18 import evaluate18 as EV18  # noqa: E402
from plaza_backend.consensus_w18 import interpret18 as I18  # noqa: E402
from plaza_backend.consensus_w18 import iprime18 as IP18  # noqa: E402
from plaza_backend.consensus_w18 import records18 as RC18  # noqa: E402
from plaza_backend.consensus_w18 import runner18 as RN18  # noqa: E402
from plaza_backend.consensus_w18 import score18 as SC18  # noqa: E402

W = lambda **kw: S.mk(type="wish", **kw)  # noqa: E731


def U(*rows):
    return [{"utterance_id": f"{p}-{i}", "person": p, "round": f"round{r}", "text": t} for i, (r, p, t) in enumerate(rows)]


class TestInterpret18(unittest.TestCase):
    def conv(self, ev, text, ver):
        return S.view(S.convert(ev, text, "P002", ver)[0])

    def test_lower_bound_makes_level(self):
        t = "屋根は少なくとも1基はほしいです。"
        ev = [W(span=t, item="roof_count", direction="+", quantity=S.q(1, "基", "unknown"))]
        self.assertFalse(S.has(self.conv(ev, t, "v15"), kind="level_goal", item="roof_count"))
        v = self.conv(ev, t, "v18")
        self.assertTrue(S.has(v, kind="level_goal", item="roof_count", bound="min", level=1))
        self.assertEqual(S.count(v, kind="level_goal", item="roof_count"), 1)

    def test_upper_bound_and_exact(self):
        t = "新しい木は4本までにしてほしいです。"
        v = self.conv([W(span=t, item="planted_trees", quantity=S.q(4, "本", "total"))], t, "v18")
        self.assertTrue(S.has(v, kind="max_level13", item="planted_trees", bound="max", level=4))
        self.assertFalse(S.has(v, kind="level_goal", item="planted_trees"))
        t = "新しい木はちょうど4本にしてほしいです。"
        v = self.conv([W(span=t, item="planted_trees", quantity=S.q(4, "本", "total"))], t, "v18")
        self.assertTrue(S.has(v, kind="level_goal", item="planted_trees", bound="min", level=4) and S.has(v, kind="max_level13", item="planted_trees", level=4))

    def test_unqualified_total_keeps_exact_unsettled(self):
        t = "新しい木は全部で4本にしてほしいです。"
        v = self.conv([W(span=t, item="planted_trees", quantity=S.q(4, "本", "total"))], t, "v18")
        self.assertTrue(S.has(v, kind="level_goal", item="planted_trees", bound="min", level=4, exact_unsettled=True))
        self.assertFalse(S.has(v, kind="max_level13", item="planted_trees"))

    def test_op_total_not_forced_exact(self):
        t = "今回は机を合計2台にしてほしいです。"
        ev = [S.mk(type="op_request", persistence="this_turn", span=t, item="table_count", direction="+", quantity=S.q(2, "台", "total"))]
        self.assertTrue(S.has(self.conv(ev, t, "v15"), kind="op_goal", item="table_count", q_mode="total"))
        self.assertTrue(S.has(self.conv(ev, t, "v18"), kind="op_goal", item="table_count", q_mode="delta", q_total18=2))

    def test_structured_bound_field(self):
        t = "屋根は少なくとも1基はほしいです。"
        out = I18.normalize18({"evidence": [W(span=t, item="roof_count", direction="+", quantity=S.q(1, "基", "total", "min"))]})
        self.assertEqual(out["evidence"][0]["quantity_bound18"], "min")
        self.assertNotIn("bound", out["evidence"][0]["quantity"])
        v = self.conv([W(span=t, item="roof_count", direction="+", quantity=S.q(1, "基", "total", "min"))], t, "v18")
        self.assertTrue(S.has(v, kind="level_goal", item="roof_count", bound_basis="structured"))

    def test_critique_target_kept_without_wish(self):
        t = "この案はベンチが足りないです。"
        ev = [S.mk(type="revise_request", span=t, item="seats", direction="+", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})]
        self.assertFalse(S.has(self.conv(ev, t, "v15"), kind="critique_target18"))
        v = self.conv(ev, t, "v18")
        self.assertTrue(S.has(v, kind="critique_target18", item="seats") and S.has(v, kind="plan_reaction"))
        self.assertFalse(S.has(v, kind="wish", item="seats"))

    def test_concession_request_derived_once(self):
        t = "今回は芝生が少し減ってもいいので、ベンチを増やしてほしいです。"
        c = S.mk(type="conditional_concession", span=t, persistence="this_turn", comparison={"preferred": "seats", "over": "lawn_area", "form": "indirect"}, concession={"decrease_of": "lawn_area", "magnitude_word": "少し"})
        v = self.conv([c], t, "v18")
        self.assertTrue(S.has(v, kind="op_goal", item="seats", derived18="concession_request"))
        v2 = self.conv([c, S.mk(type="op_request", span="ベンチを増やしてほしい", item="seats", direction="+", persistence="this_turn")], t, "v18")
        self.assertEqual(S.count(v2, kind="op_goal", item="seats"), 1)


class TestPipelineAndRecords18(unittest.TestCase):
    def test_pipeline18_generated(self):
        src, dst = GEN.paths()
        self.assertEqual(GEN.gen18(src.read_text(encoding="utf-8")), dst.read_text(encoding="utf-8"))

    def test_records18_lists(self):
        st = RC18.RecordStore18(["Z"])
        r = st._apply3({"kind": "critique_target18", "person": "Z", "utterance_id": "u", "target": {"item": "seats"}})
        self.assertEqual(r["class"], "critique_target18")
        self.assertEqual(len(st.p["Z"].lists["critique_target18"]), 1)
        n = st.note_unmet_ops18([{"source": "op_goal", "valid": "this_turn", "met": False, "person": "Z", "item": "lawn_area"}, {"source": "level", "valid": "persistent", "met": False, "person": "Z"}], "P001", "P002", "round1")
        self.assertEqual(n, 1)
        self.assertEqual(st.p["Z"].lists["unmet_op_expired18"][0]["status"], "expired_unmet")

    def test_prompt18(self):
        self.assertEqual(len(IP18.PROMPT18_EDITS), 3)
        self.assertIn('"bound"', IP18.SYSTEM_PROMPT18)
        self.assertGreater(len(IP18.SYSTEM_PROMPT18), len(IP18.IP16.SYSTEM_PROMPT16))

    def test_score18_alt(self):
        rd = [{"name": "unsupported", "required": [{"type": "unsupported", "item": None, "direction": None, "persistence": ["persistent", "unknown"], "scope_labels": [], "quantity": None}]}]
        ev = [S.mk(type="unsupported", span="屋台がほしい", direction="+")]
        ok, used = SC18.diagnose_l1_alt(ev, rd)
        self.assertTrue(ok)
        self.assertEqual(used[0]["rule"], "A1")
        ok2, _ = SC18.diagnose_l1_alt([S.mk(type="wish", span="屋台がほしい", item="seats", direction="+")], rd)
        self.assertFalse(ok2)


class TestEvaluate18(unittest.TestCase):
    def test_focus_distinctions(self):
        f = EV18.focus_public18(U((0, "X", "今ある木を残すことが何より大切です。")), "X", 0)
        self.assertEqual((f["item"], f["direction"], f["origin_class"]), ("trees_preserved", "maintain", "existing"))
        self.assertEqual(EV18.focus_public18(U((0, "X", "木が一番大事です。")), "X", 0)["category"], "ambiguous_target")
        f = EV18.focus_public18(U((0, "X", "屋根の下の席が一番ほしいです。")), "X", 0)
        self.assertEqual((f["item"], f["relation"]), ("covered_seats", True))
        self.assertEqual(EV18.focus_public18(U((0, "X", "屋根が一番ほしいです。")), "X", 0)["item"], "roof_count")
        f = EV18.focus_public18(U((0, "X", "新しい木が一番大事です。これからもお願いします。"), (1, "X", "木は増やさなくていいです。")), "X", 1)
        self.assertEqual(f["item"], "planted_trees")
        self.assertTrue(f["conflicts"])
        self.assertEqual(EV18.wishes_of("屋根は少なくとも1基はほしいです。")[0]["direction"], "+")

    def test_outcomes_and_denominators(self):
        class Mz:
            t = {"B": {("planted_trees", None): 0.0, ("seats", None): 3.0}, "N": {("planted_trees", None): 1.0, ("seats", None): 3.0}, "L": {("planted_trees", None): 1.0, ("seats", None): 0.0}}

            def value(self, st, item, scope=None):
                return None if st is None else self.t[st].get((item, scope))
        foc = {"X": EV18.focus_public18(U((0, "X", "新しい木が一番大事です。")), "X", 0)}
        yc = [{"id": "c", "person": "Y", "item": "seats", "scope": None, "op": ">=", "threshold": 3}]
        e1 = EV18.evaluate_step18(Mz(), yc, "B", {"kind": "proposed", "state": "N"}, ["B", "N", "L"], foc)
        e2 = EV18.evaluate_step18(Mz(), yc, "B", {"kind": "proposed", "state": "L"}, ["B", "N", "L"], foc)
        e3 = EV18.evaluate_step18(Mz(), [dict(yc[0], threshold=6)], "B", {"kind": "proposed", "state": "N"}, ["B", "N"], foc)
        e4 = EV18.evaluate_step18(Mz(), yc, "B", {"kind": "no_agreement"}, ["B", "N"], foc)
        self.assertEqual([e["public"]["X"]["outcome"] for e in (e1, e2, e3, e4)], ["own_improved_others_kept", "own_improved_others_lost", "own_improved_others_zero", "no_agreement"])
        d = EV18.denominators18([e1, e2, e3, e4], persons=("X",))
        self.assertEqual((d["planned"], d["excluded"], d["own_improved"], d["own_improved_others_kept"], d["own_improved_others_zero"]), (4, 1, 3, 1, 1))


class TestRunner18(unittest.TestCase):
    def test_reaction_classes_and_termination(self):
        props = [{"proposal_id": "P001", "valid": True}, {"proposal_id": "P002", "valid": False}]
        row = lambda p, ch, to: {"person": p, "reaction": ch, "reaction_to": to}  # noqa: E731
        self.assertEqual(RN18.classify_reaction18(row("X", "accept", "P002"), "P001", props), "accept_invalid_attempt")
        self.assertEqual(RN18.classify_reaction18(row("X", "accept", None), "P001", props), "target_missing")
        self.assertEqual(RN18.classify_reaction18(row("X", "conditional_accept", "P001"), "P001", props), "conditional_accept")
        self.assertEqual(RN18.explicit_row18({"person": "Y", "reaction_choice": "conditional_accept", "reaction_to": "P001"})["reaction"], "conditional_accept")
        self.assertIsNone(RN18.explicit_row18({"person": "X", "reaction_choice": "accept", "reaction_to": None})["reaction_to"])
        self.assertEqual(RN18.termination18([row("X", "accept", "P001"), row("Y", "accept", "P001")], ["X", "Y"], "P001", props)[0], "all_explicit_accept")
        self.assertIsNone(RN18.termination18([row("X", "accept", "P001"), row("Y", "accept", "P002")], ["X", "Y"], "P001", props)[0])
        self.assertIsNone(RN18.termination18([row("X", "accept", "P000"), row("Y", "accept", "P000")], ["X", "Y"], "P000", [])[0])

    def test_notice_has_no_method_word(self):
        for k in ("no_agreement", "invalid", "technical_failure", "no_change"):
            n = RN18.public_notice18({"kind": k})
            self.assertFalse(any(w in n for w in RN18.METHOD_WORDS18))
        self.assertNotIn("reason", RN18.FH_PUBLIC_KEYS)

    def _transport(self, d, **kw):
        return RN18.Transport18(RL13.TempLedger(Path(d) / "l.jsonl"), {"X": ["私的X"], "Y": ["私的Y"], "EVAL": ["EVID"]}, **kw)

    META = {"impl": "t", "condition": "t", "env_key": "e", "permission": "p", "role": "I", "dialogue": "d", "method": "B", "history_sha": "h", "base_layout_key": "b", "round": 1, "person": "X", "call_no": 1}

    def test_reserve_settle_and_unresolved_reservation(self):
        body = RL13.iprime_input("こんにちは", "X", "P000", {"a": 1}, ["P000"], [])
        with tempfile.TemporaryDirectory() as d:
            T = self._transport(d)
            r = T.send("I", body, lambda b, a: {"text": "{}"}, dict(self.META))
            self.assertEqual(r["status"], "ok")
            st = [x["status"] for x in T.ledger.rows]
            self.assertEqual(st, ["reserved", "ok"])
            self.assertGreater(T.spent_usd(), 0)
            T.ledger.add({"call_id": "zz", "attempt": 1, "role": "I", "status": "reserved", "reserved_usd": 0.01, "dialogue": "d"})      # 別の呼び出しの予約だけが残った状態
            m2 = dict(self.META, round=2)
            cid = RL13.sha({k: m2.get(k) for k in ("dialogue", "method", "role", "round", "person", "call_no")})
            T.ledger.add({"call_id": cid, "attempt": 1, "role": "I", "status": "reserved", "reserved_usd": 0.01, "dialogue": "d"})
            called = []
            with self.assertRaises(RN14.StopRun):
                T.send("I", body, lambda b, a: called.append(1) or {"text": "{}"}, m2)
            self.assertEqual(called, [])
            self.assertEqual(T.billing_unknown_total(), 1)

    def test_budget_cap_and_boundary(self):
        body = RL13.iprime_input("こんにちは", "X", "P000", {"a": 1}, ["P000"], [])
        with tempfile.TemporaryDirectory() as d:
            T = self._transport(d, budget={"cap_usd": 0.0001, "price_in": 2.5e-6, "price_out": 10e-6, "max_out": {"I": 1200}, "image_tokens": 3000})
            called = []
            with self.assertRaises(RN14.StopRun):
                T.send("I", body, lambda b, a: called.append(1) or {"text": "{}"}, dict(self.META))
            self.assertEqual(called, [])
        with tempfile.TemporaryDirectory() as d:
            T = self._transport(d)
            bad = RL13.iprime_input("EVID を満たして", "X", "P000", {"a": 1}, ["P000"], [])
            with self.assertRaises(RL13.BoundaryStop):
                T.send("I", bad, lambda b, a: {"text": "{}"}, dict(self.META))
            pb = RL13.persona_input("X", {"description": "私的X", "conditions_now": {"conditions": ["c"]}}, {"scene": {"description": "FH の案"}, "utterances": []})
            with self.assertRaises(RL13.BoundaryStop):
                T.send("P", pb, lambda b, a: {"utterance": "x"}, dict(self.META, role="P"), self_person="X")
            ok = RL13.persona_input("X", {"description": "私的X", "conditions_now": {"conditions": ["c"]}}, {"scene": {"description": "広場"}, "utterances": []})
            self.assertEqual(T.send("P", ok, lambda b, a: {"utterance": "x"}, dict(self.META, role="P", round=3), self_person="X")["status"], "ok")
            other = RL13.persona_input("X", {"description": "私的X 私的Y"}, {"scene": {"description": "広場"}, "utterances": []})
            with self.assertRaises(RL13.BoundaryStop):
                T.send("P", other, lambda b, a: {"utterance": "x"}, dict(self.META, role="P", round=4), self_person="X")


if __name__ == "__main__":
    unittest.main()
