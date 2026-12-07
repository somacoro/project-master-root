"""ステップ2 v2（plaza_backend/consensus_pub、公開／非公開の情報境界）のテスト。API を使わない。

python -m unittest tests.test_spatial_step2_pub -v（python-backend で、PLAZA_API_DISABLED=1 で実行）

境界・状態更新・生成状態・保存復元・LLM 接続口（偽の送信口）の単体確認。確認 A〜D の本体は analysis/spatial_step2_pub.py checks で、
この試験はその部品が壊れていないことの回帰確認である。実 LLM の性能・利用者役の忠実度・合意形成支援の有効性は検証しない。
2026-12-07（v2.1）: LLM 接続口の2件を新しい契約（I 出力の status 必須、送信形は Chat Completions の本文）に合わせて更新した。
v2.1 の新しい確認は tests/test_spatial_step2_pub21.py。
"""
import copy
import json
import unittest

from plaza_backend.consensus.prefs import OpRejected
from plaza_backend.consensus_pub.boundary import (PublicEvent, build_public_context, canon, check_support_snapshot,
                                                  make_utterance_event, publicize_p_output, sanitize_public_op, system_event)
from plaza_backend.consensus_pub.prompts import PROMPTS
from plaza_backend.consensus_pub.roles import (LLMGenerator, LLMInterpreter, LLMRoleAdapter, NoNetworkTransport, NumericGenerator,
                                               RecordingFakeTransport, RuleInterpreter, StructuredDiagnosticInterpreter, check_role_input,
                                               validate_g_llm_output, validate_i_llm_output)
from plaza_backend.consensus_pub.session_pub import PublicSession
from plaza_backend.spatial import spec as SP

ANCH = [{"id": "T1", "type": "tree", "x": 6.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 14.0, "z": 5.0}]
FAST = {"starts": 8, "iters": 300}
CANARY = "ZQXTESTCANARY"


def scene_public(n_bench=2):
    spec = SP.build_public_spec(ANCH, [{"type": "bench", "count": n_bench, "interchangeable": True}])
    init = [{"id": f"bench#{k + 1}", "type": "bench", "x": 4.0 + 4.0 * k, "z": 2.0, "yaw_deg": 0.0} for k in range(n_bench)]
    return {"spec": spec, "initial_layout": init, "persons": ["A", "B"]}


def session(interp=None, gen=None, n_bench=2, max_rounds=4, gen_params=FAST):
    return PublicSession(scene_public(n_bench), interp or RuleInterpreter(), gen or NumericGenerator(), max_rounds=max_rounds,
                         gen_params=gen_params)


def utter(s, speaker, eid, text=None, **kw):
    ev = make_utterance_event(speaker, eid, s.ctx, text=text, **kw)
    return s.handle(ev)


def codes(entry):
    return [r.get("code") or r.get("classification") or r.get("status") for r in entry["results"]]


def dist_wish(subject, lo, hi, ref="T1"):
    return {"op": "add_wish", "payload": {"components": [
        {"rel": {"type": "distance", "subject": subject, "reference": {"kind": "object", "id": ref}},
         "bands": {"distance_m": {"lo": lo, "hi": hi, "unit": "m", "source": "stated"}}}]}}


class BoundaryTest(unittest.TestCase):
    def setUp(self):
        self.ctx = build_public_context(scene_public())

    def test_events_are_sealed_and_immutable(self):
        with self.assertRaises(TypeError):
            PublicEvent({"kind": "utterance", "event_id": "x"})
        ev = make_utterance_event("A", "A-1", self.ctx, text="ベンチ1は木1の近く")
        with self.assertRaises(AttributeError):
            ev.foo = 1
        d = ev.to_json()
        d["text"] = "changed"
        self.assertEqual(ev.get("text"), "ベンチ1は木1の近く")

    def test_publicize_drops_private_note_unknown_keys_and_system_ops(self):
        raw = {"acts": [{"text": "ベンチ1は木1から2〜3mがいい", "selected": "bench#1", "why": CANARY, "actor": "system",
                         "ops": [dict(dist_wish({"kind": "object", "id": "bench#1"}, 2, 3), secret=CANARY)]},
                        {"text": "", "selected": CANARY}],
               "private_note": CANARY, "system_ops": [{"op": "propose"}], "actor": "system"}
        evs, audit = publicize_p_output(raw, "A", ["A-in-1", "A-in-2"], self.ctx, allow_ops=False)
        self.assertEqual(len(evs), 1)
        self.assertEqual(set(evs[0].to_json()), {"kind", "event_id", "utterance_id", "speaker", "text", "selected", "boundary_version"})
        self.assertEqual(canon([e.to_json() for e in evs]).count(CANARY), 0)
        self.assertEqual(audit["dropped_top_keys"], ["actor", "private_note", "system_ops"])
        issues = canon(audit["act_issues"])
        self.assertIn("ops_not_allowed_in_this_mode", issues)
        self.assertIn("not_a_public_object_id", issues)

    def test_speaker_and_ids_are_set_by_the_runner(self):
        with self.assertRaises(ValueError):
            make_utterance_event("C", "C-1", self.ctx, text="x")
        evs, _ = publicize_p_output({"acts": [{"text": "a"}, {"text": "b"}]}, "B", ["B-in-1"], self.ctx)
        self.assertEqual([e.event_id for e in evs], ["B-in-1"])
        self.assertEqual(evs[0].get("speaker"), "B")

    def test_sanitize_op_actor_slots_points_and_nested_keys(self):
        op = dist_wish({"kind": "slot", "id": "A:u:s1", "type": "bench"}, 2, 3)
        op["payload"]["components"][0]["rel"]["subject"]["note"] = CANARY
        op["payload"][CANARY] = 1
        clean, iss = sanitize_public_op(op, "A", "A-in-1", self.ctx)
        self.assertEqual(clean["actor"], "A")
        self.assertTrue(clean["payload"]["components"][0]["rel"]["subject"]["id"].startswith("A:A-in-1:s"))
        self.assertEqual(canon(clean).count(CANARY), 0)
        self.assertTrue(any(i["issue"] == "dropped_key" for i in iss))
        self.assertIsNone(sanitize_public_op(dict(op, actor="B"), "A", "A-in-1", self.ctx)[0])
        self.assertIsNone(sanitize_public_op(dict(op, actor="system"), "A", "A-in-1", self.ctx)[0])
        self.assertIsNone(sanitize_public_op({"op": "propose", "actor": "A"}, "A", "A-in-1", self.ctx)[0])
        bad = dist_wish({"kind": "object", "id": "bench#9"}, 2, 3)
        self.assertIsNone(sanitize_public_op(bad, "A", "A-in-1", self.ctx)[0])
        other_slot = dist_wish({"kind": "slot", "id": "B:u:s1", "type": "bench"}, 2, 3)
        c, iss = sanitize_public_op(other_slot, "A", "A-in-1", self.ctx)
        self.assertIsNone(c)
        self.assertIn("slot_not_owned_by_speaker", [i["issue"] for i in iss])

    def test_role_input_rejects_private_fields(self):
        s = session()
        ev = make_utterance_event("A", "A-1", s.ctx, text="ベンチ1は木1の近く").to_json()
        inp = s.build_i_input(ev)
        check_role_input("I", inp)
        with self.assertRaises(ValueError):
            check_role_input("I", dict(inp, ideal_layout=[]))
        bad = copy.deepcopy(inp)
        bad["event"]["private_note"] = "x"
        with self.assertRaises(ValueError):
            check_role_input("I", bad)


class StoreAndSessionTest(unittest.TestCase):
    def test_restated_unclear_explicit_change_new(self):
        s = session()
        seq = [("A1", "ベンチ1は木1から2.5m以内がいい"), ("A2", "ベンチ1は木1から2.5m以内がいい"),
               ("A3", "ベンチ1は木1から3m以内がいい"), ("A4", "やっぱりベンチ1は木1から3m以内がいい"), ("A5", "ベンチ2は北向きがいい")]
        for eid, text in seq:
            utter(s, "A", eid, text)
        cl = [c["classification"] for c in s.store.classifications]
        self.assertEqual(cl, ["new", "restated", "unclear", "explicit_change", "new"])
        w = s.store.wishes["A:w001"]
        self.assertEqual(w["components"][0]["bands"]["distance_m"]["hi"], 3.0)
        self.assertEqual(len([x for x in s.store.wishes.values() if x["owner"] == "A"]), 2)
        self.assertEqual(len(s.store.clarifications), 1)

    def test_band_wish_is_not_a_hard_limit_and_unknowns_stay_unknown(self):
        s = session()
        utter(s, "B", "B1", "ベンチ1は木1から2〜4mにしたい")
        self.assertEqual(len(s.store.hard_limits), 0)
        self.assertEqual(len(s.store.accept_conds), 0)
        w = s.store.wishes["B:w001"]
        self.assertEqual(w["components"][0]["bands"]["distance_m"], {"lo": 2.0, "hi": 4.0, "unit": "m", "source": "stated"})
        self.assertEqual({k: w["fields"][k] for k in ("tolerance", "importance", "concession")},
                         {"tolerance": "unknown", "importance": "unknown", "concession": "unknown"})

    def test_image_candidates_are_not_on_the_support_path(self):
        s = session()
        with self.assertRaises(OpRejected) as cm:
            s.store._apply({"op": "add_candidates", "actor": "A", "payload": {"candidates": []}})
        self.assertEqual(cm.exception.code, "not_in_public_path")

    def test_raw_dict_is_rejected_without_recording_content(self):
        s = session()
        e = s.handle({"kind": "utterance", "event_id": "A-1", "speaker": "A", "text": f"ベンチ1は木1の近く {CANARY}"})
        self.assertEqual(codes(e), ["not_public_event"])
        self.assertEqual(canon(s.snapshot()).count(CANARY), 0)
        self.assertEqual(len(s.store.wishes), 0)

    def test_resend_does_not_amplify(self):
        s = session()
        ev = make_utterance_event("A", "A1", s.ctx, text="ベンチ1は木1から2.5m以内がいい")
        s.handle(ev)
        self.assertEqual(codes(s.handle(ev)), ["same_event_resent"])
        other = make_utterance_event("A", "A1", s.ctx, text="ベンチ1は木1から3m以内がいい")
        self.assertEqual(codes(s.handle(other)), ["event_id_conflict"])
        self.assertEqual(sorted(s.store.wishes), ["A:w001"])
        self.assertEqual(len(s.store.wishes["A:w001"].get("restatements", [])), 0)

    def test_stale_and_missing_reactions_are_not_acceptance_and_accept_keeps_records(self):
        s = session()
        utter(s, "A", "A1", "どのベンチも木1から2.5mくらいがいい")
        utter(s, "B", "B1", "どのベンチも木1から2〜3mにしたい")
        s.handle(system_event("propose", "S1p"))
        before = s.store.person_digest("A")
        utter(s, "A", "A-r1", "これでいい")
        self.assertEqual(s.store.person_digest("A"), before)
        r1 = s.handle(system_event("close_round", "S1c"))["results"][0]
        self.assertEqual(r1["reactions"]["B"], "no_response")
        self.assertFalse(r1["all_accept_same_proposal"])
        s.handle(system_event("propose", "S2p"))
        utter(s, "A", "A-r2", reaction_choice="accept", reaction_to="P001")
        utter(s, "B", "B-r2", "これでいい")
        r2 = s.handle(system_event("close_round", "S2c"))["results"][0]
        self.assertEqual(len(r2["stale_reactions"]), 1)
        self.assertFalse(r2["all_accept_same_proposal"])
        self.assertEqual(s.status, "open")

    def test_snapshot_round_trip_and_tamper_rejection(self):
        s = session()
        utter(s, "A", "A1", "ベンチ1は木1から2.5m以内がいい")
        s.handle(system_event("propose", "S1p"))
        utter(s, "A", "A-r1", "これでいい")
        snap = json.loads(canon(s.snapshot()))
        self.assertEqual(check_support_snapshot(snap), [])
        r = PublicSession.restore(snap, RuleInterpreter(), NumericGenerator())
        self.assertEqual(canon(r.snapshot()), canon(s.snapshot()))
        for tamper in (lambda d: d["events"][0]["event"].__setitem__("private_note", "x"),
                       lambda d: d.__setitem__("evaluation", {}),
                       lambda d: d["store"].__setitem__("ideal_layout", [])):
            t = copy.deepcopy(snap)
            tamper(t)
            with self.assertRaises(ValueError):
                PublicSession.restore(t, RuleInterpreter(), NumericGenerator())


class GeneratorStatusTest(unittest.TestCase):
    def test_confirmed_contradiction_without_search(self):
        s = session()
        utter(s, "A", "A1", "ベンチ1を木1から2m以上は絶対に離さないで")
        utter(s, "B", "B1", "ベンチ1が木1から5m未満なのは絶対に嫌")
        s.handle(system_event("propose", "p"))
        self.assertEqual(s.current["status"], "confirmed_contradiction")
        self.assertFalse(s.current["search_state"]["searched"])
        self.assertEqual(sorted(s.current["ask"]["to"]), ["A", "B"])

    def test_proven_infeasible_distance_and_slots(self):
        s = session()
        utter(s, "B", "B1", "ベンチ1が木1から30m未満なのは絶対に嫌")
        s.handle(system_event("propose", "p"))
        self.assertEqual((s.current["status"], s.current["search_state"]["precheck"]["reason"]),
                         ("proven_infeasible", "distance_lower_bound_beyond_plaza"))
        s = session(interp=StructuredDiagnosticInterpreter())
        three = dist_wish({"kind": "slot", "id": "A:u:s1", "type": "bench"}, 1, 3)
        comps = three["payload"]["components"]
        for k in (2, 3):
            c = copy.deepcopy(comps[0])
            c["rel"]["subject"]["id"] = f"A:u:s{k}"
            comps.append(c)
        utter(s, "A", "A1", "（3台を木1から1〜3m）", public_ops=[three])
        s.handle(system_event("propose", "p"))
        self.assertEqual((s.current["status"], s.current["search_state"]["precheck"]["reason"]),
                         ("proven_infeasible", "more_slots_than_objects"))

    def test_search_failure_is_not_promoted_to_contradiction(self):
        s = session(gen_params={"starts": 1, "iters": 0})
        utter(s, "A", "A1", "ベンチ1を木1から2m以上は絶対に離さないで")
        s.handle(system_event("propose", "p"))
        self.assertEqual(s.current["status"], "search_not_found")
        self.assertNotIn(s.current["status"], ("confirmed_contradiction", "proven_infeasible"))

    def test_geometry_violation_blocks_acceptance(self):
        class OverlapG:
            name, input_kind = "overlap", "G"

            def generate(self, g_input):
                return {"status": "proposed", "layout": [{"id": o["id"], "x": 10.0, "z": 5.0, "yaw_deg": 0.0} for o in g_input["base_layout"]]}
        s = session(gen=OverlapG())
        s.handle(system_event("propose", "p"))
        self.assertEqual(s.current["status"], "geometry_violation")
        self.assertEqual(codes(s.handle(make_utterance_event("A", "A1", s.ctx, reaction_choice="accept"))), ["nothing_to_accept"])

    def test_injected_failure_is_technical_failure(self):
        s = session()
        s.handle(system_event("inject_failure", "f"))
        s.handle(system_event("propose", "p"))
        self.assertEqual(s.end["end_status"], "technical_failure")
        self.assertEqual(codes(utter(s, "A", "A1", "これでいい")), ["session_ended"])


class LLMPortTest(unittest.TestCase):
    WISH = {"status": "ok", "ops": [dist_wish({"kind": "object", "id": "bench#1"}, 2.0, 3.0)], "clarification": None, "unsupported": None}

    @staticmethod
    def sent_input(ft, k=0):
        """v1.1: 送信口へ渡るのは実際の送信形（Chat Completions の本文）。user メッセージが役割入力の JSON。"""
        return json.loads(ft.sent[k]["messages"][1]["content"])

    def test_fake_interpreter_goes_through_the_same_validation(self):
        ft = RecordingFakeTransport(lambda p: json.dumps(self.WISH))
        s = session(interp=LLMInterpreter(LLMRoleAdapter("I", ft, PROMPTS["I"], {}, validate_i_llm_output)))
        evs, _ = publicize_p_output({"acts": [{"text": "ベンチ1は木1から2〜3mがいい"}], "private_note": CANARY}, "A", ["A-in-1"], s.ctx)
        s.handle(evs[0])
        self.assertEqual(sorted(s.store.wishes), ["A:w001"])
        self.assertEqual(canon(ft.sent).count(CANARY), 0)
        self.assertEqual(sorted(self.sent_input(ft)), sorted(["contract", "current_proposal", "event", "issued_proposal_ids", "role",
                                                             "scene_public", "speaker_records"]))

    def test_invalid_json_retries_once_then_technical_failure(self):
        ft = RecordingFakeTransport(lambda p: "not json")
        s = session(interp=LLMInterpreter(LLMRoleAdapter("I", ft, PROMPTS["I"], {}, validate_i_llm_output)))
        utter(s, "A", "A1", "ベンチ1は木1から2〜3mがいい")
        self.assertEqual(s.events[-1]["interpretation"]["status"], "technical_failure")
        self.assertEqual(len(ft.sent), 2)
        self.assertEqual(len(s.store.wishes), 0)

    def test_no_network_transport_never_sends(self):
        s = session(interp=LLMInterpreter(LLMRoleAdapter("I", NoNetworkTransport(), PROMPTS["I"], {}, validate_i_llm_output)))
        utter(s, "A", "A1", "ベンチ1は木1から2〜3mがいい")
        self.assertEqual(s.events[-1]["interpretation"]["status"], "technical_failure")
        self.assertEqual(len(s.store.wishes), 0)

    def test_full_history_generator_output_is_geometry_checked(self):
        over = {"status": "proposed", "layout": [{"id": "bench#1", "x": 10, "z": 5, "yaw_deg": 0}, {"id": "bench#2", "x": 10, "z": 5, "yaw_deg": 0}]}
        ft = RecordingFakeTransport(lambda p: json.dumps(over))
        s = session(gen=LLMGenerator(LLMRoleAdapter("G_full_history", ft, PROMPTS["G_full_history"], {}, validate_g_llm_output)))
        utter(s, "A", "A1", "ベンチ1は木1から2〜3mがいい")
        s.handle(system_event("propose", "p"))
        self.assertEqual(s.current["status"], "geometry_violation")
        self.assertEqual(sorted(self.sent_input(ft)), sorted(["contract", "proposal_id", "proposals", "public_history", "role", "round",
                                                             "scene_public"]))


if __name__ == "__main__":
    unittest.main()
