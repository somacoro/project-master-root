"""pw-dev-v6（consensus_w6）の単体テスト。発話は開発用の例だけ（R2 の対話・v5 の評価例の発話は使わない）。API・通信は使わない。"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from plaza_backend.consensus_w3 import envs as ENVS  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5 import ingest as ING  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w5 import reactions5 as RX5  # noqa: E402
from plaza_backend.consensus_w5.eventlog5 import EventLog5  # noqa: E402
from plaza_backend.consensus_w5.records5 import RecordStore5  # noqa: E402
from plaza_backend.consensus_w6 import convert6 as C6  # noqa: E402
from plaza_backend.consensus_w6 import dialogue6 as D6  # noqa: E402
from plaza_backend.consensus_w6 import persona6 as PS  # noqa: E402
from plaza_backend.consensus_w6 import pipeline6 as P6  # noqa: E402
from plaza_backend.consensus_w6 import reactions6 as RX6  # noqa: E402
from plaza_backend.consensus_w6.records6 import RecordStore6  # noqa: E402

STORE = {"unresolved_policy": "hold_renorm", "contradiction_policy": "keep_both_and_flag"}
SETTINGS = {"persons": ["PA", "PB"], "store": STORE}
CUR, PREV, UNK = {"reference": "current", "label": None}, {"reference": "previous", "label": None}, {"reference": "unknown", "label": None}


def E(type_, span, **kw):
    d = {"type": type_, "span": span}
    d.update(kw)
    return d


def cmp_ev(uid, pref="seats", over="lawn_area", kind="situational_priority", base="P001", **kw):
    d = {"kind": kind, "person": "PA", "utterance_id": uid, "span": "x", "base_proposal_id": base, "comparison": {"preferred": pref, "over": over}}
    d.update(kw)
    return d


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec, _ = ENVS.lsite_with_slots(("T", "B", "G"))
        cls.spec = spec
        st = ING.public_context(spec, SETTINGS, [])["props"]["P000"]["state"]
        cls.props = [{"proposal_id": "P001", "state": st, "ops": [], "base_proposal_id": "P000"}, {"proposal_id": "P002", "state": st, "ops": [], "base_proposal_id": "P001"}]
        cls.cx2 = ING.public_context(spec, SETTINGS, cls.props)

    def store(self, cls_=RecordStore6, **kw):
        st = cls_(["PA", "PB"], dict(STORE, **kw))
        for i, item in enumerate(("lawn_area", "seats")):
            st.apply({"kind": "wish", "person": "PA", "utterance_id": f"s{i}", "span": "x", "base_proposal_id": "P000", "target": {"item": item, "scope": None}, "direction": "+"})
        return st


class TestRecords6(Base):
    def w(self, st, base="P001"):
        return st.person_model("PA", "B", base)["weights"]["seats"]

    def test_same_turn_duplicate_situational_counted_once(self):
        s5, s6 = self.store(RecordStore5), self.store()
        for st in (s5, s6):
            st.apply(cmp_ev("u1"))
            st.apply(cmp_ev("u2"))
        self.assertGreater(self.w(s5), 0.69)                 # v5: 2 回掛かる
        self.assertAlmostEqual(self.w(s6), 0.6333, places=3)  # v6: 1 回
        self.assertAlmostEqual(self.w(s6, "P002"), 0.5)       # 次の巡には持ち越さない
        self.assertEqual([a["reason"] for a in s6.person_model("PA", "B", "P001")["situational_set_aside"]], ["repeat_same_turn"])

    def test_situational_same_as_persistent_not_multiplied(self):
        s6 = self.store()
        s6.apply(cmp_ev("u1", kind="importance_comparison"))
        s6.apply(cmp_ev("u2"))
        self.assertAlmostEqual(self.w(s6), 0.6333, places=3)
        self.assertAlmostEqual(self.w(s6, "P002"), 0.6333, places=3)
        s6b = self.store()
        s6b.apply(cmp_ev("u2"))                              # 順序が逆でも同じ
        s6b.apply(cmp_ev("u1", kind="importance_comparison"))
        self.assertAlmostEqual(self.w(s6b), 0.6333, places=3)

    def test_unknown_persistence_duplicates(self):
        s6 = self.store()
        s6.apply(cmp_ev("u1", kind="importance_comparison", persistence_unresolved=True))
        s6.apply(cmp_ev("u2", kind="importance_comparison", persistence_unresolved=True))
        self.assertAlmostEqual(self.w(s6), 0.6333, places=3)
        self.assertAlmostEqual(self.w(s6, "P002"), 0.5)
        self.assertEqual(s6._sig("PA")["comparisons"], [])

    def test_change_marker_supersedes_same_turn(self):
        s6 = self.store()
        s6.apply(cmp_ev("u1"))
        s6.apply(cmp_ev("u2", pref="lawn_area", over="seats", change_marker=True))
        self.assertAlmostEqual(self.w(s6), 0.3667, places=3)

    def test_opposite_without_change_marker_is_unchanged_and_flagged(self):
        s5, s6 = self.store(RecordStore5), self.store()
        for st in (s5, s6):
            st.apply(cmp_ev("u1", kind="importance_comparison"))
            st.apply(cmp_ev("u2", pref="lawn_area", over="seats"))
        self.assertAlmostEqual(self.w(s5), self.w(s6))
        self.assertAlmostEqual(self.w(s6), 0.5)
        self.assertTrue(s6.person_model("PA", "B", "P001")["situational_conflicts"])

    def test_dedup_off_equals_v5(self):
        s5, s6 = self.store(RecordStore5), self.store(situational_dedup=False)
        for st in (s5, s6):
            st.apply(cmp_ev("u1"))
            st.apply(cmp_ev("u2"))
        self.assertAlmostEqual(self.w(s5), self.w(s6))

    def test_rank_weights_unaffected(self):
        s6 = self.store()
        s6.apply(cmp_ev("u1"))
        s6.apply(cmp_ev("u2"))
        self.assertAlmostEqual(s6.person_model("PA", "E", "P001")["weights"]["seats"], 2 / 3, places=6)


class TestConvert6(Base):
    T = "催しの日だけ、東と西のそれぞれに座れる場所を増やしてほしいです"

    def ev(self, logic="each", persistence="conditional", cond="催しの日だけ"):
        return E("wish", self.T, item="seats", direction="+", persistence=persistence, condition_text=cond, scope={"type": "multi", "labels": ["東", "西"], "logic": logic, "text": "東と西"})

    def run_(self, fn, e):
        u = {"utterance_id": "u1", "person": "PA", "text": self.T, "base_proposal_id": "P002"}
        return fn({"evidence": [e]}, u, self.cx2["X"], self.cx2["vocab"], self.cx2["order"])["events"]

    def test_conditional_multi_each_keeps_condition(self):
        v5 = self.run_(I3.interpret, self.ev())
        v6 = self.run_(C6.interpret6, self.ev())
        self.assertEqual([e["kind"] for e in v5], ["wish", "wish"])                       # v5: 無条件の継続希望になる
        self.assertEqual([e["kind"] for e in v6], ["conditional_wish", "conditional_wish"])
        self.assertTrue(all(e["valid"]["scope"] == "conditional" and e["condition"]["text"] == "催しの日だけ" for e in v6))
        self.assertEqual(sorted(e["target"]["scope"]["label"] for e in v6), ["東", "西"])

    def test_conditional_multi_either_is_held(self):
        v6 = self.run_(C6.interpret6, self.ev("either"))
        self.assertEqual(len(v6), 1)
        self.assertEqual(v6[0]["kind"], "conditional_wish")
        self.assertIn("scope_logic", v6[0]["unresolved_parts"])

    def test_missing_condition_text_is_unresolved(self):
        v6 = self.run_(C6.interpret6, self.ev(cond=None))
        self.assertTrue(all("condition_text" in e["unresolved_parts"] for e in v6))

    def test_other_types_unchanged(self):
        e = self.ev(persistence="persistent", cond=None)
        self.assertEqual(self.run_(I3.interpret, e), self.run_(C6.interpret6, e))
        st = RecordStore6(["PA", "PB"], STORE)
        log = EventLog5()
        u = {"utterance_id": "u1", "person": "PA", "text": self.T, "base_proposal_id": "P002"}
        r = C6.interpret6({"evidence": [self.ev()]}, u, self.cx2["X"], self.cx2["vocab"], self.cx2["order"])
        rows, _ = log.confirm5(u, r["events"], "iprime_mock", I3.IPRIME3_VERSION, st.version, r["validation"])
        for row in rows:
            st.apply_event(row)
        self.assertEqual(st.p["PA"].active_wishes(), [])
        self.assertEqual(len(st.p["PA"].lists["conditional"]), 2)


class TestReactions6(Base):
    def status(self, text, evidence, fn=RX6.person_status6):
        u = {"utterance_id": "u1", "person": "PA", "text": text, "base_proposal_id": "P002"}
        r = C6.interpret6({"evidence": evidence}, u, self.cx2["X"], self.cx2["vocab"], self.cx2["order"])
        log = EventLog5()
        rows, _ = log.confirm5(u, r["events"], "iprime_mock", I3.IPRIME3_VERSION, RecordStore6.version, r["validation"])
        st = RecordStore6(["PA", "PB"], STORE)
        cls = {row["event_id"]: st.apply_event(row)["class"] for row in rows}
        return fn(rows, cls, "P002", {"u1": log.status_of("u1")}, True)[0]

    def rx(self, type_, span, ref, **kw):
        return E(type_, span, proposal_ref=ref, persistence="this_proposal", **kw)

    def test_old_hold_does_not_block_latest_acceptance(self):
        t = "前の案は決めかねていましたが、この案は受け入れます"
        ev = [self.rx("hold", "前の案は決めかねていました", PREV), self.rx("acceptance", "この案は受け入れます", CUR)]
        self.assertEqual(self.status(t, ev, RX5.person_status), "accept_with_request")
        self.assertEqual(self.status(t, ev), "accept")

    def test_same_proposal_coexistence_blocks(self):
        t = "この案でよい気もしますが、まだ決めかねています"
        self.assertEqual(self.status(t, [self.rx("acceptance", "この案でよい気もします", CUR), self.rx("hold", "まだ決めかねています", CUR)]), "accept_with_request")

    def test_unresolved_targets(self):
        t = "この案は受け入れます。ただ、あちらの案については保留です"
        self.assertEqual(self.status(t, [self.rx("acceptance", "この案は受け入れます", CUR), self.rx("hold", "あちらの案については保留です", UNK)]), "reaction_target_unresolved")
        self.assertEqual(self.status("あの案ならよいです", [self.rx("acceptance", "あの案ならよいです", UNK)]), "accept_target_unresolved")

    def test_conditional_and_old_acceptance(self):
        t = "ベンチが増えるなら、この案でよいです"
        self.assertEqual(self.status(t, [self.rx("conditional_acceptance", t, CUR, condition_text="ベンチが増えるなら")]), "conditional_accept")
        self.assertEqual(self.status("前の案のほうならよかったです", [self.rx("acceptance", "前の案のほうならよかったです", PREV)]), "accept_other_proposal")

    def test_missing_and_failure(self):
        self.assertEqual(RX6.person_status6([], {}, "P002", {}, False)[0], "no_response")
        self.assertEqual(RX6.person_status6([], {}, "P002", {"u1": {"status": "technical_failure", "flags": ["technical_failure"]}}, True)[0], "technical_failure")

    def test_decide(self):
        ok = RX6.decide6("P002", {"PA": ("accept", {}), "PB": ("accept", {})})
        self.assertTrue(ok["terminate"])
        for other in ("hold", "accept_with_request", "conditional_accept", "no_response", "technical_failure", "reaction_target_unresolved", "accept_other_proposal", "interpretation_unresolved"):
            self.assertFalse(RX6.decide6("P002", {"PA": ("accept", {}), "PB": (other, {})})["terminate"], other)
        self.assertFalse(RX6.decide6("P000", {"PA": ("accept", {}), "PB": ("accept", {})})["terminate"])


class FakeIO:
    """通信しない io。台本の発話と、発話ごとの I′ の出力を返す。"""

    def __init__(self, script, mock, fail=()):
        self.script, self.mock, self.fail = script, mock, set(fail)
        self.persona_inputs, self.payloads = [], []

    def persona(self, did, person, kind, k, pi):
        self.persona_inputs.append((did, person, kind, k, pi))
        R4.validate_persona_input(pi)
        if (person, k) in self.fail:
            return {"status": "technical_failure", "failure_class": "transport_transient", "call_key": f"{did}:P:{person}:k{k:02d}", "text": None, "stance": None}
        t = self.script.get((person, k), "まだ決められません")
        return {"status": "ok", "text": t, "stance": None, "call_key": f"{did}:P:{person}:k{k:02d}"}

    def iprime(self, did, utterance, payload):
        self.payloads.append((did, utterance["utterance_id"], payload))
        return {"status": "ok", "output": {"evidence": self.mock.get(utterance["text"], [])}, "call_key": f"{did}:I:{utterance['utterance_id']}"}


HOLD, ACC = "まだ決められません", "この案でよいです"
MOCK = {"芝生を広くしたいです": [E("wish", "芝生を広くしたいです", item="lawn_area", direction="+", persistence="persistent")],
        "座れる場所を増やしたいです": [E("wish", "座れる場所を増やしたいです", item="seats", direction="+", persistence="persistent")],
        HOLD: [E("hold", HOLD, persistence="this_proposal", proposal_ref=CUR)], ACC: [E("acceptance", ACC, persistence="this_proposal", proposal_ref=CUR)]}
OWN = {p: {"description": f"{p} の説明", "conditions_now": {"version": "t", "policy": "p", "conditions": ["c"]}, "figure_refs": ["画像1"], "source_note": "test"} for p in ("PA", "PB")}


class TestDialogue6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec, _ = ENVS.lsite_with_slots(("T",))
        cls.spec = spec
        cls.norm = EnvScene(spec).normalization()
        cls.settings = {"persons": ["PA", "PB"], "modes": ["A", "B", "E"], "norm": cls.norm, "store": STORE, "gen": {"max_edits": 1, "budget": {"max_candidates": 40, "max_seconds": 600.0}}}

    def run_dialogue(self, script, tmp, method="B", max_proposals=3, fail=(), stop_after_k=None, io=None, opening=None):
        io = io or FakeIO(script, MOCK, fail)
        op = opening or D6.make_opening(1, self.spec, self.settings, ["PA", "PB"], ["PA", "PB"], OWN, io, Path(tmp) / "open.json", self.norm)
        d = D6.Dialogue6("dlgQ7", method, self.spec, self.settings, ["PA", "PB"], ["PA", "PB"], OWN, io, Path(tmp) / "d1", self.norm, opening=op, max_proposals=max_proposals, checkpoint=2)
        r = d.run(stop_after_k=stop_after_k)
        return d, io, r, op

    def test_opening_is_blind_and_shared(self):
        script = {("PA", 0): "芝生を広くしたいです", ("PB", 0): "座れる場所を増やしたいです", ("PA", 1): ACC, ("PB", 1): ACC}
        with tempfile.TemporaryDirectory() as tmp:
            d, io, r, op = self.run_dialogue(script, tmp)
            opening_inputs = [x for x in io.persona_inputs if x[2] == "opening"]
            self.assertTrue(all(not x[4]["public"]["utterances"] for x in opening_inputs))
            self.assertTrue(all(not p[2]["context"] for p in io.payloads[:2]))
            self.assertEqual(r["terminated"]["reason"], "all_explicit_accept")
            self.assertEqual(r["terminated"]["fourth_proposal"], "not_reached")
            self.assertEqual(d.st["presented"][0]["system"]["reaction_status"], {"PA": "accept", "PB": "accept"})
            later = [x for x in io.persona_inputs if x[2] == "reaction" and x[1] == "PB"][0]
            self.assertIn("PA-k01", [u["utterance_id"] for u in later[4]["public"]["utterances"]])
            first = [x for x in io.persona_inputs if x[2] == "reaction" and x[1] == "PA"][0]
            self.assertNotIn("PB-k01", [u["utterance_id"] for u in first[4]["public"]["utterances"]])
            self.assertEqual(set(d.st["presented"][0]["unpresented"]), {"A", "E"})
            blob = json.dumps([x[4] for x in io.persona_inputs], ensure_ascii=False)
            for marker in ("apply_mode", "tie-public", "dlgQ7", "weights"):
                self.assertNotIn(marker, blob)
            self.assertNotIn("PB の説明", json.dumps([x[4] for x in io.persona_inputs if x[1] == "PA"], ensure_ascii=False))

    def test_cap_final_reaction_checkpoint_and_missing(self):
        script = {("PA", 0): "芝生を広くしたいです", ("PB", 0): "座れる場所を増やしたいです"}
        with tempfile.TemporaryDirectory() as tmp:
            d, io, r, op = self.run_dialogue(script, tmp, fail=[("PB", 2)])
            self.assertEqual(r["terminated"]["reason"], "max_proposals")
            self.assertEqual(len(d.st["presented"]), 3)
            self.assertEqual(d.st["presented"][-1]["reactions"]["PA"]["status"], "utterance")      # 最終案にも反応を取得
            self.assertIsNotNone(d.st["presented"][-1]["system"])
            self.assertEqual(d.st["checkpoint"]["k"], 2)
            self.assertEqual(d.st["checkpoint"]["reaction_obtained"], {"PA": "utterance", "PB": "technical_failure"})
            self.assertEqual(d.st["presented"][1]["system"]["reaction_status"]["PB"], "no_response")
            self.assertEqual(r["terminated"]["fourth_proposal"], "presented")

    def test_resume_gives_same_state_without_duplicates(self):
        script = {("PA", 0): "芝生を広くしたいです", ("PB", 0): "座れる場所を増やしたいです", ("PA", 3): ACC, ("PB", 3): ACC}
        with tempfile.TemporaryDirectory() as t1, tempfile.TemporaryDirectory() as t2:
            d_full, _, r_full, _ = self.run_dialogue(script, t1)
            io = FakeIO(script, MOCK)
            d1, io, r1, op = self.run_dialogue(script, t2, stop_after_k=1, io=io)
            self.assertIsNone(r1["terminated"])
            d2 = D6.Dialogue6("dlgQ7", "B", self.spec, self.settings, ["PA", "PB"], ["PA", "PB"], OWN, io, Path(t2) / "d1", self.norm, max_proposals=3, checkpoint=2)
            r2 = d2.run()
            self.assertEqual(r2["terminated"], r_full["terminated"])
            self.assertEqual(d2.st["utterances"], d_full.st["utterances"])
            self.assertEqual([p["state"] for p in d2.st["proposals"]], [p["state"] for p in d_full.st["proposals"]])
            ids = [e["event_id"] for e in d2.st["event_log"]["events"]]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(len(ids), len(d_full.st["event_log"]["events"]))

    def test_no_candidates_and_missing_events(self):
        script = {("PA", 0): "芝生を広くしたいです", ("PB", 0): "座れる場所を増やしたいです"}
        with tempfile.TemporaryDirectory() as tmp:
            io = FakeIO(script, MOCK)
            op = D6.make_opening(1, self.spec, self.settings, ["PA", "PB"], ["PA", "PB"], OWN, io, Path(tmp) / "open.json", self.norm)
            st = dict(self.settings, _test_drop_all_candidates=True)
            d = D6.Dialogue6("d1", "A", self.spec, st, ["PA", "PB"], ["PA", "PB"], OWN, io, Path(tmp) / "d1", self.norm, opening=op, max_proposals=3)
            r = d.run()
            self.assertEqual(r["terminated"]["reason"], "no_valid_proposal")
            inp = R4.build_support_input4(self.spec, [{"person": "PA", "utterance_id": "x1", "text": "芝生を広くしたいです", "round": "round0"}], (), (), dict(self.settings, apply_mode="A"))
            with self.assertRaises(Exception):
                P6.run_support6(inp)                        # 確定していない発話を規則で読み直さない（既定は error）


class TestPersona6(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(PS.parse('{"utterance": "この案でよいです", "stance": "accept"}')[0], {"utterance": "この案でよいです", "stance": "accept", "stance_raw": "accept"})
        self.assertIsNone(PS.parse('{"utterance": null}')[0]["utterance"])
        self.assertIsNone(PS.parse('{"utterance": "  "}')[0]["utterance"])
        self.assertEqual(PS.parse("x")[1]["kind"], "format_invalid")
        self.assertEqual(PS.parse('{"stance": "accept"}')[1]["kind"], "format_invalid")
        self.assertEqual(PS.parse('{"utterance": "a"}', "length")[1]["kind"], "format_invalid")
        self.assertIsNone(PS.parse('{"utterance": "a", "stance": "勝ち"}')[0]["stance"])

    def test_request_shape_and_redaction(self):
        spec, _ = ENVS.lsite_with_slots(("T",))
        pi = PS.build_input("PA", OWN["PA"], spec, [], [], EnvScene(spec).normalization(), "opening")
        req = PS.build_request(pi, [{"label": "a", "bytes": b"\x89PNG1"}, {"label": "b", "bytes": b"\x89PNG2"}], {"model": "m", "max_completion_tokens": 1000, "reasoning_effort": "low"})
        info = PS.inspect_request(req)
        self.assertEqual(len(info["images"]), 2)
        self.assertEqual(info["json"]["own_private"]["description"], "PA の説明")
        self.assertEqual(req["max_completion_tokens"], 1000)
        self.assertEqual(req["response_format"], {"type": "json_object"})
        red = json.dumps(PS.redact_request(req))
        self.assertNotIn("iVBOR", red)
        self.assertIn("omitted sha256=", red)
        self.assertLess(PS.text_bytes(req), len(json.dumps(req)) + 1)
        for word in ("優先順位を付け", "受け入れないでください"):
            self.assertIn(word, PS.PERSONA_PROMPT)


if __name__ == "__main__":
    unittest.main()
