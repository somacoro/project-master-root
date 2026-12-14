"""pw-dev-v5（consensus_w5）の単体テスト。発話は開発例だけ（I′ 診断の新規の評価発話は使わない）。API・通信は使わない。"""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from plaza_backend.consensus_w3 import envs as ENVS  # noqa: E402
from plaza_backend.consensus_w4.eventlog import EventLogError  # noqa: E402
from plaza_backend.consensus_w5 import ingest as ING  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w5 import reactions5 as RX  # noqa: E402
from plaza_backend.consensus_w5 import select5 as S5  # noqa: E402
from plaza_backend.consensus_w5.eventlog5 import EventLog5  # noqa: E402
from plaza_backend.consensus_w5.records5 import RecordStore5  # noqa: E402

SETTINGS = {"persons": ["PA", "PB"], "store": {"unresolved_policy": "hold_renorm", "contradiction_policy": "keep_both_and_flag"}}
CUR = {"reference": "current", "label": None}


def E(type_, span, **kw):
    d = {"type": type_, "span": span}
    d.update(kw)
    return d


def S(type_="none", labels=(), logic=None, text=None):
    return {"type": type_, "labels": list(labels), "logic": logic, "text": text}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec, _ = ENVS.lsite_with_slots(("T", "B", "G"))
        cls.spec = spec
        cls.cx = ING.public_context(spec, SETTINGS, [])
        st = cls.cx["props"]["P000"]["state"]
        cls.cx2 = ING.public_context(spec, SETTINGS, [{"proposal_id": "P001", "state": st, "ops": [], "base_proposal_id": "P000"},
                                                      {"proposal_id": "P002", "state": st, "ops": [], "base_proposal_id": "P001"}])

    def interp(self, text, evidence, person="PA", base="P002", cx=None):
        cx = cx or self.cx2
        u = {"utterance_id": "u1", "person": person, "text": text, "base_proposal_id": base}
        return ING.interpret_output(cx, u, {"evidence": evidence}), u


class TestValidate(Base):
    def test_quantity_needs_number_unit_pair_in_span(self):
        t = "P002の案より、もう少しベンチを増やしてほしい"
        v = I3.validate({"evidence": [E("op_request", t, item="bench_count", direction="+", quantity={"value": 2, "unit": "台", "mode": "delta"}, persistence="this_turn")]}, t, self.cx2["vocab"])
        self.assertFalse(v["ok"])
        self.assertTrue(any(e.startswith("E8") for e in v["rejected"][0]["errors"]))
        t = "ベンチを12台にしてほしい"
        v = I3.validate({"evidence": [E("op_request", t, item="bench_count", direction="+", quantity={"value": 2, "unit": "台", "mode": "total"}, persistence="this_turn")]}, t, self.cx2["vocab"])
        self.assertFalse(v["ok"])
        v = I3.validate({"evidence": [E("op_request", t, item="bench_count", direction="+", quantity={"value": 12, "unit": "台", "mode": "total"}, persistence="this_turn")]}, t, self.cx2["vocab"])
        self.assertTrue(v["ok"])

    def test_object_number_is_not_quantity(self):
        self.assertEqual(I3.quantity_pairs("ベンチ2を東側に動かして"), set())
        self.assertEqual(I3.quantity_pairs("2番のベンチを動かして"), set())
        self.assertEqual(I3.quantity_pairs("ベンチを２台追加して"), {(2, "台")})
        self.assertEqual(I3.quantity_pairs("ベンチを三台追加して"), {(3, "台")})
        self.assertEqual(I3.quantity_pairs("第2案よりベンチを1台減らして"), {(1, "台")})

    def test_persistence_rules(self):
        t = "次の案では座れる場所を増やしてください"
        v = I3.validate({"evidence": [E("op_request", t, item="seats", direction="+", persistence="persistent")]}, t, self.cx2["vocab"])
        self.assertTrue(any(e.startswith("E5") for e in v["rejected"][0]["errors"]))
        t = "今回はこの案でよい"
        v = I3.validate({"evidence": [E("acceptance", t, persistence="persistent", proposal_ref=CUR)]}, t, self.cx2["vocab"])
        self.assertTrue(any(e.startswith("E5") for e in v["rejected"][0]["errors"]))
        t = "座席より芝生を重視したい"
        for p, ok in (("persistent", True), ("unknown", True), ("this_turn", False)):
            v = I3.validate({"evidence": [E("importance_comparison", t, comparison={"preferred": "lawn_area", "over": "seats", "form": "explicit"}, persistence=p)]}, t, self.cx2["vocab"])
            self.assertEqual(v["ok"], ok, p)

    def test_forbidden_fields_and_reaction_ref(self):
        t = "今回はこの案でよい"
        v = I3.validate({"evidence": [dict(E("acceptance", t, persistence="this_proposal", proposal_ref=CUR), consensus=True)]}, t, self.cx2["vocab"])
        self.assertTrue(any(e.startswith("E9") for e in v["rejected"][0]["errors"]))
        v = I3.validate({"evidence": [E("acceptance", t, persistence="this_proposal")]}, t, self.cx2["vocab"])
        self.assertTrue(v["ok"])
        self.assertEqual(v["items"][0]["proposal_ref"]["reference"], "unknown")       # 対象の案を補完しない
        v = I3.validate({"evidence": [E("conditional_acceptance", t, persistence="this_proposal", proposal_ref=CUR)]}, t, self.cx2["vocab"])
        self.assertFalse(v["ok"])

    def test_parse_format_only(self):
        self.assertIsNone(I3.parse("これはJSONではありません")[0])
        self.assertIsNone(I3.parse('{"evidence": []}', "length")[0])
        self.assertEqual(I3.parse('{"evidence": []}')[0], {"evidence": []})
        self.assertIsNone(I3.parse('{"events": []}')[0])


class TestToEvents(Base):
    def test_reduce_is_not_add(self):
        t = "ベンチを2台減らしてほしい"
        r, _ = self.interp(t, [E("op_request", t, item="bench_count", object_text="ベンチ", direction="-", quantity={"value": 2, "unit": "台", "mode": "delta"}, persistence="this_turn")])
        e = r["events"][0]
        self.assertEqual((e["kind"], e["direction"], e["usable"], e["quantity"]["mode"]), ("op_goal", "-", True, "delta"))

    def test_delta_without_direction_is_held(self):
        t = "ベンチを2台"
        r, _ = self.interp(t, [E("op_request", t, item="bench_count", direction=None, quantity={"value": 2, "unit": "台", "mode": "delta"}, persistence="this_turn")])
        self.assertFalse(r["events"][0]["usable"])
        self.assertIn("direction", r["events"][0]["unresolved_parts"])

    def test_maintain_with_stated_value(self):
        t = "ベンチは今の2台のままにしてほしい"
        r, _ = self.interp(t, [E("op_request", t, item="bench_count", direction="maintain", quantity={"value": 2, "unit": "台", "mode": "total"}, persistence="this_turn")])
        self.assertTrue(r["events"][0]["usable"])
        t = "ベンチは今の5台のままにしてほしい"
        r, _ = self.interp(t, [E("op_request", t, item="bench_count", direction="maintain", quantity={"value": 5, "unit": "台", "mode": "total"}, persistence="this_turn")])
        self.assertFalse(r["events"][0]["usable"])
        self.assertIn("stated_current_value_mismatch", r["events"][0]["unresolved_parts"])

    def test_object_specific_and_uncatalogued(self):
        t = "ベンチ2を東側に動かしてほしい"
        r, _ = self.interp(t, [E("op_request", t, item="seats", object_text="ベンチ", object_id_text="ベンチ2", direction=None, scope=S("label", ["東"], None, "東側"), persistence="this_turn")])
        e = r["events"][0]
        self.assertEqual((e["kind"], e["usable"], e["goal_type"]), ("op_goal", False, "object_specific"))
        t = "テーブルを置いてほしいです"
        r, _ = self.interp(t, [E("wish", t, item="seats", object_text="テーブル", direction="+", persistence="persistent")])
        self.assertEqual(r["events"][0]["kind"], "unsupported")

    def test_direction_not_completed(self):
        t = "座席のことが気になっています"
        r, _ = self.interp(t, [E("wish", t, item="seats", direction=None, persistence="persistent")])
        self.assertEqual(r["events"][0]["direction"], "unresolved")

    def test_multi_scope_not_dropped_to_site(self):
        t = "東西両方で座れる場所を増やしてください"
        r, _ = self.interp(t, [E("op_request", t, item="seats", scope=S("multi", ["東", "西"], "each", "東西両方"), direction="+", persistence="this_turn")])
        self.assertEqual(sorted(e["target"]["scope"]["label"] for e in r["events"]), ["東", "西"])
        t = "東西のどちらかで座れる場所を増やしてください"
        r, _ = self.interp(t, [E("op_request", t, item="seats", scope=S("multi", ["東", "西"], "either", "東西のどちらか"), direction="+", persistence="this_turn")])
        self.assertEqual((len(r["events"]), r["events"][0]["usable"]), (1, False))
        t = "東西のどちらかは、座席は今の数で十分です"
        r, _ = self.interp(t, [E("sufficiency", t, item="seats", scope=S("multi", ["東", "西"], "either", "東西のどちらか"), persistence="until_changed")])
        self.assertEqual(r["events"][0]["kind"], "clarification")
        t = "広場全体で座れる場所を増やしてください"
        r, _ = self.interp(t, [E("op_request", t, item="seats", scope=S("site", [], None, "広場全体"), direction="+", persistence="this_turn")])
        self.assertEqual((r["events"][0]["target"]["scope"], r["events"][0]["scope_stated"]), (None, "site"))

    def test_reaction_target(self):
        for ref, want in ((CUR, "P002"), ({"reference": "previous", "label": None}, "P001"), ({"reference": "named", "label": "1番目の案"}, "P001"),
                          ({"reference": "named", "label": "P009"}, None), ({"reference": "unknown", "label": None}, None)):
            r, _ = self.interp("その案でよいです", [E("acceptance", "その案でよいです", persistence="this_proposal", proposal_ref=ref)])
            self.assertEqual(r["events"][0]["target"]["proposal_id"], want, ref)
        r, _ = self.interp("前の案でよかったです", [E("acceptance", "前の案でよかったです", persistence="this_proposal", proposal_ref={"reference": "previous", "label": None})], base="P001",
                           cx=ING.public_context(self.spec, SETTINGS, [{"proposal_id": "P001", "state": self.cx["props"]["P000"]["state"], "ops": [], "base_proposal_id": "P000"}]))
        self.assertIsNone(r["events"][0]["target"]["proposal_id"])      # 一つ前に提示した案がない

    def test_payload_keys_and_history(self):
        prior = [{"person": "PA", "text": "南側の芝生を広げたいです", "base_proposal_id": "P000"}, {"person": "PB", "text": "この案でよいです", "base_proposal_id": "P001"}]
        p = ING.build_payload(self.cx2, ["PA", "PB"], {"person": "PA", "text": "この案でよいです", "base_proposal_id": "P002"}, prior)
        self.assertEqual(set(p), set(I3.USER_KEYS))
        self.assertEqual(p["context"], [{"speaker": "話者1", "text": "南側の芝生を広げたいです", "about": None}, {"speaker": "話者2", "text": "この案でよいです", "about": "P001"}])
        self.assertEqual(p["proposal_labels"], ["P001", "P002"])
        with self.assertRaises(ValueError):
            I3.check_payload(dict(p, gold_events=[]))


class TestRecords(Base):
    def store(self):
        st = RecordStore5(["PA", "PB"], SETTINGS["store"])
        for i, (item, sc) in enumerate((("lawn_area", None), ("seats", None))):
            st.apply({"kind": "wish", "person": "PA", "utterance_id": f"s{i}", "span": "x", "base_proposal_id": "P000", "target": {"item": item, "scope": sc}, "direction": "+"})
        return st

    def cmp(self, **kw):
        d = {"kind": "importance_comparison", "person": "PA", "utterance_id": "c1", "span": "x", "base_proposal_id": "P001", "target": {"items": ["lawn_area", "seats"]},
             "comparison": {"preferred": "lawn_area", "over": "seats"}}
        d.update(kw)
        return d

    def test_unknown_persistence_is_this_turn_only(self):
        st = self.store()
        r = st.apply(self.cmp(persistence_unresolved=True))
        self.assertEqual(r["class"], "priority_direction_this_turn_only")
        self.assertGreater(st.person_model("PA", "B", "P001")["weights"]["lawn_area"], 0.6)
        self.assertAlmostEqual(st.person_model("PA", "B", "P002")["weights"]["lawn_area"], 0.5)
        self.assertEqual(st._sig("PA")["comparisons"], [])
        self.assertEqual(len(st.p["PA"].lists["questions"]), 1)

    def test_unknown_persistence_hold_policy(self):
        st = RecordStore5(["PA", "PB"], dict(SETTINGS["store"], unknown_persistence_policy="hold"))
        for i, item in enumerate(("lawn_area", "seats")):
            st.apply({"kind": "wish", "person": "PA", "utterance_id": f"s{i}", "span": "x", "base_proposal_id": "P000", "target": {"item": item, "scope": None}, "direction": "+"})
        st.apply(self.cmp(persistence_unresolved=True))
        self.assertAlmostEqual(st.person_model("PA", "B", "P001")["weights"]["lawn_area"], 0.5)

    def test_emphasis_floor_acceptance_do_not_change_weights(self):
        st = self.store()
        w0 = st.person_model("PA", "B", "P001")["weights"]
        st.apply({"kind": "emphasis", "person": "PA", "utterance_id": "e1", "span": "x", "base_proposal_id": "P001", "target": {"item": "lawn_area", "scope": None}})
        st.apply({"kind": "wish", "person": "PA", "utterance_id": "f1", "span": "x", "base_proposal_id": "P001", "target": {"item": "seats", "scope": None}, "direction": "maintain", "floor_statement": True})
        st.apply({"kind": "acceptance", "person": "PA", "utterance_id": "a1", "span": "x", "base_proposal_id": "P001", "target": {"proposal_id": "P001"}, "reaction": "accept"})
        st.apply({"kind": "wish", "person": "PA", "utterance_id": "w2", "span": "x", "base_proposal_id": "P001", "target": {"item": "seats", "scope": None}, "direction": "+"})
        self.assertEqual(st.person_model("PA", "B", "P001")["weights"], w0)
        self.assertEqual(st.person_model("PA", "B", "P002")["weights"], w0)
        eff = st.effective("PA", "P001")
        self.assertEqual((eff["stored_not_used"]["emphasis"], eff["stored_not_used"]["floor"]), (["lawn_area"], ["seats"]))


class TestReactions(unittest.TestCase):
    def rows(self, *evs):
        return [{"event_id": f"u#e{i + 1}", "event": e} for i, e in enumerate(evs)]

    def st(self, rows, classes=None, interp=None, has=True, latest="P002"):
        return RX.person_status(rows, classes or {}, latest, interp if interp is not None else {"u": {"status": "ok", "flags": ["ok"]}}, has)[0]

    def test_statuses(self):
        acc = {"kind": "acceptance", "target": {"proposal_id": "P002"}}
        self.assertEqual(self.st(self.rows(acc)), "accept")
        self.assertEqual(self.st(self.rows({"kind": "acceptance", "target": {"proposal_id": "P001"}})), "accept_other_proposal")
        self.assertEqual(self.st(self.rows({"kind": "acceptance", "target": {"proposal_id": None}})), "accept_other_proposal")
        self.assertEqual(self.st(self.rows(acc, {"kind": "plan_reaction", "reaction": "hold", "target": {"proposal_id": "P002"}})), "accept_with_request")
        self.assertEqual(self.st(self.rows(acc, {"kind": "op_goal", "usable": False, "target": {"item": "seats"}})), "accept_with_request")
        self.assertEqual(self.st(self.rows({"kind": "plan_reaction", "reaction": "conditional_accept", "target": {"proposal_id": "P002"}})), "conditional_accept")
        self.assertEqual(self.st(self.rows(acc), interp={"u": {"status": "validation_rejected", "flags": ["validation_rejected"]}}), "interpretation_unresolved")
        self.assertEqual(self.st([], interp={"u": {"status": "technical_failure", "flags": ["technical_failure"]}}), "technical_failure")
        self.assertEqual(self.st([], interp={}, has=False), "no_response")
        self.assertEqual(self.st(self.rows(acc, {"kind": "wish", "target": {"item": "seats"}}), classes={"u#e2": "restated"}), "accept")
        self.assertEqual(self.st(self.rows(acc, {"kind": "wish", "target": {"item": "seats"}}), classes={"u#e2": "new"}), "accept_with_request")

    def test_decide(self):
        ok = ("accept", {})
        self.assertTrue(RX.decide("P002", {"PA": ok, "PB": ok})["terminate"])
        self.assertFalse(RX.decide("P000", {"PA": ok, "PB": ok})["terminate"])
        for bad in ("conditional_accept", "accept_other_proposal", "hold", "no_response", "technical_failure", "interpretation_unresolved", "accept_with_request"):
            self.assertFalse(RX.decide("P002", {"PA": ok, "PB": (bad, {})})["terminate"], bad)


class TestEventLog5(unittest.TestCase):
    U = {"utterance_id": "u1", "person": "PA", "text": "この案でよいです", "base_proposal_id": "P001"}

    def test_failure_is_confirmed_once(self):
        log = EventLog5()
        self.assertEqual(log.fail(self.U, "iprime_llm", "format_invalid"), "failed_recorded")
        self.assertEqual(log.fail(self.U, "iprime_llm", "format_invalid"), "already_failed_identical")
        self.assertEqual(log.status_of("u1")["status"], "technical_failure")
        with self.assertRaises(EventLogError):
            log.confirm5(self.U, [{"kind": "acceptance", "target": {"proposal_id": "P001"}}], "rules", "x", "y")
        self.assertEqual(EventLog5.from_json(log.to_json()).status_of("u1")["status"], "technical_failure")

    def test_status_flags(self):
        log = EventLog5()
        log.confirm5(self.U, [], "iprime_mock", "x", "y")
        self.assertEqual(log.status_of("u1")["status"], "no_evidence")
        log2 = EventLog5()
        log2.confirm5(self.U, [{"kind": "op_goal", "usable": False, "target": {"item": "seats"}}, {"kind": "unsupported", "target": {}}], "iprime_mock", "x", "y")
        self.assertEqual(log2.status_of("u1")["flags"], ["unsupported", "partial"])


class TestGoalStatus5(Base):
    def test_reduce_and_exact(self):
        ev = self.cx["ev"]
        base = self.cx["props"]["P000"]
        less = dict(base, features=dict(base["features"], bench_count=0))
        g = {"goal_type": "quantity", "usable": True, "direction": "-", "target": {"item": "bench_count", "scope": None}, "quantity": {"value": 2, "unit": "台", "mode": "delta"}}
        self.assertTrue(S5.goal_status5(ev, g, less, base, 1e-9)["met"])
        self.assertFalse(S5.goal_status5(ev, g, base, base, 1e-9)["met"])
        g2 = {"goal_type": "quantity", "usable": True, "direction": "maintain", "target": {"item": "bench_count", "scope": None}, "quantity": {"value": 2, "unit": "台", "mode": "total"}}
        self.assertTrue(S5.goal_status5(ev, g2, base, base, 1e-9)["met"])
        self.assertFalse(S5.goal_status5(ev, g2, less, base, 1e-9)["met"])


if __name__ == "__main__":
    unittest.main()
