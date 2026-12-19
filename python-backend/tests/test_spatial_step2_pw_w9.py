"""pw-dev-v9 の単体テスト（送信なし。PLAZA_API_DISABLED=1）。

  規則の切替、希望の意味の追加解釈、達成条件の鍵と未達の数え方、記録（意味の置換・撤回）、まとまりの代理評価、
  規則を全て切った時の再現（r2B の round1 までを実際に再生）、保存した診断の要約の照合。
候補集合（作業用の場所）には依存しない。保存した要約がない時は、その照合だけを飛ばす。
"""
import copy
import os
import sys
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "analysis"))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v9 as V9  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w9 import conditions9 as CD9  # noqa: E402
from plaza_backend.consensus_w9 import meaning9 as M9  # noqa: E402
from plaza_backend.consensus_w9 import pipeline9 as P9  # noqa: E402
from plaza_backend.consensus_w9.records9 import RecordStore9  # noqa: E402
from plaza_backend.consensus_w9.rules9 import RULES9_OFF, is_v6_equivalent, rules9  # noqa: E402

V7, V8 = V9.V7, V9.V8
RUN = V9.RUN9


class RulesTest(unittest.TestCase):
    def test_default_is_all_off(self):
        self.assertEqual(rules9(), RULES9_OFF)
        self.assertTrue(is_v6_equivalent(rules9()))
        self.assertFalse(is_v6_equivalent(rules9(unmet_count="dedup")))

    def test_unknown_rule_or_value_is_rejected(self):
        with self.assertRaises(KeyError):
            rules9(move=True)
        with self.assertRaises(ValueError):
            rules9(accept="V9")
        with self.assertRaises(ValueError):
            rules9(beyond_min="zero")

    def test_api_disabled(self):
        self.assertEqual(os.environ.get("PLAZA_API_DISABLED"), "1")


class MeaningRuleTest(unittest.TestCase):
    def test_eight_meanings(self):
        c = M9.classify_meaning
        self.assertEqual(c("座席を増やしたい")["mode"], "increase")
        self.assertEqual(c("12席以上ほしい", "seats", "+", has_quantity=True)["mode"], "min_condition")
        self.assertEqual(c("座れる場所がほしい")["mode"], "existence")
        m = c("人が集まって座れる場所がほしい")
        self.assertEqual((m["mode"], m["also"]), ("gathering", ["existence"]))
        self.assertEqual(c("今の座れる場所を残したい")["mode"], "maintain")

    def test_min_word_needs_a_quantity(self):
        # 数量がなければ、「以上」の語だけでは最低条件にしない
        self.assertEqual(M9.classify_meaning("これ以上ほしい", has_quantity=False)["mode"], "existence")

    def test_undetermined(self):
        m = M9.classify_meaning("南側に人が集まって座れる場所を残しつつ")
        self.assertEqual(m["mode"], "undetermined")
        self.assertIn("維持", m["undetermined_reason"])
        self.assertEqual(M9.classify_meaning("南側の席について")["mode"], "undetermined")

    def test_increase_wins_over_existence(self):
        self.assertEqual(M9.classify_meaning("座れる場所をもっとつくりたい")["mode"], "increase")

    def test_rule_does_not_look_at_ids(self):
        import inspect
        src = inspect.getsource(M9.classify_meaning)
        for word in ("utterance_id", "person", "G3", "G4", "M0"):
            self.assertNotIn(word, src)


class _Rv:
    scopes = {}

    def __init__(self, benches):
        self.benches = benches

    def checks(self, cand):
        class St:
            objects = {b["id"]: {"type": "bench", "x": b["x"], "z": b["z"]} for b in self.benches}
        return St, {b["id"]: {"available": b.get("available", True), "capacity": 3} for b in self.benches}


class _Ev:
    class scene:
        W, H = 40, 40

    def __init__(self, benches):
        self.rv = _Rv(benches)


class ClusterProxyTest(unittest.TestCase):
    def test_concentrated_and_dispersed_with_same_total(self):
        near = _Ev([{"id": "a", "x": 0, "z": 0}, {"id": "b", "x": 3, "z": 0}, {"id": "c", "x": 20, "z": 20}])
        far = _Ev([{"id": "a", "x": 0, "z": 0}, {"id": "b", "x": 10, "z": 0}, {"id": "c", "x": 20, "z": 20}])
        cn, cf = M9.cluster_seats(near, None, None, 3.5), M9.cluster_seats(far, None, None, 3.5)
        self.assertEqual((cn["total_seats"], cf["total_seats"]), (9, 9))
        self.assertEqual((cn["max_seats"], cf["max_seats"]), (6, 3))
        self.assertEqual(M9.proxy_satisfaction(near, None, "seats", None, "gathering", 9)["s"], 1.0)
        self.assertEqual(M9.proxy_satisfaction(far, None, "seats", None, "gathering", 9)["s"], 0.5)

    def test_chain_is_one_group_and_unavailable_bench_is_skipped(self):
        ev = _Ev([{"id": "a", "x": 0, "z": 0}, {"id": "b", "x": 3, "z": 0}, {"id": "c", "x": 6, "z": 0}, {"id": "d", "x": 9, "z": 0, "available": False}])
        self.assertEqual(M9.cluster_seats(ev, None, None, 3.5)["max_seats"], 9)

    def test_existence_and_non_seat_items(self):
        ev = _Ev([])
        self.assertEqual(M9.proxy_satisfaction(ev, None, "seats", None, "existence", 3)["met"], True)
        self.assertAlmostEqual(M9.proxy_satisfaction(ev, None, "seats", None, "existence", 0)["s"], 0.0)
        self.assertIsNone(M9.proxy_satisfaction(ev, None, "lawn_area", None, "gathering", 700.0))
        self.assertIsNone(M9.proxy_satisfaction(ev, None, "seats", None, "increase", 9))

    def test_unsupported_scope_is_unevaluable(self):
        ev = _Ev([{"id": "a", "x": 0, "z": 0}])
        r = M9.proxy_satisfaction(ev, None, "seats", {"kind": "use_region", "region_ids": ["R"]}, "gathering", 3)
        self.assertIn("unevaluable", r)


def _cond(source, person, item, scope, key, met):
    return {"source": source, "person": person, "item": item, "scope_key": scope, "key": key, "met": met, "ev_id": f"{source}-{person}"}


class UnmetCountTest(unittest.TestCase):
    K12 = ("ge", "G3", "seats", "site", 12.0, None)

    def test_same_requirement_in_level_and_goal_is_one(self):
        c = CD9.count_unmet([_cond("op_goal", "G3", "seats", "site", self.K12, False), _cond("level", "G3", "seats", "site", self.K12, False)])
        self.assertEqual((c["each"], c["dedup"]), (2, 1))
        self.assertEqual(c["duplicates"][0]["n_records"], 2)

    def test_not_merged(self):
        other_person = ("ge", "G4", "seats", "site", 12.0, None)
        other_scope = ("ge", "G3", "seats", "geo:南", 12.0, None)
        other_value = ("ge", "G3", "seats", "site", 6.0, None)
        other_ref = ("ge", "G3", "seats", "site", 12.0, "P002")
        for k in (other_person, other_scope, other_value, other_ref):
            c = CD9.count_unmet([_cond("level", "G3", "seats", "site", self.K12, False), _cond("op_goal", k[1], "seats", k[3], k, False)])
            self.assertEqual((c["each"], c["dedup"]), (2, 2), k)

    def test_keyless_conditions_count_one_each_and_met_ones_do_not_count(self):
        c = CD9.count_unmet([_cond("op_goal", "G3", "seats", "site", None, False), _cond("op_goal", "G3", "seats", "site", None, False), _cond("level", "G3", "seats", "site", self.K12, True)])
        self.assertEqual((c["each"], c["dedup"]), (2, 2))

    def test_keys_from_records(self):
        goal = {"person": "G3", "target": {"item": "seats", "scope": None}, "goal_type": "quantity", "direction": "+", "quantity": {"value": 12, "unit": "席", "mode": "total"}}
        level = {"person": "G3", "target": {"item": "seats", "scope": None}, "level": {"bound": "min", "value": 12}}
        self.assertEqual(CD9.goal_key(goal, {"met": False, "value": 9, "base_value": 9}, "P002"), CD9.level_key(level))
        delta = dict(goal, quantity={"value": 3, "unit": "席", "mode": "delta"})
        self.assertEqual(CD9.goal_key(delta, {"met": False, "value": 9, "base_value": 9}, "P002"), ("ge", "G3", "seats", "site", 12.0, "P002"))
        self.assertIsNone(CD9.goal_key(goal, {"skipped": "scope unresolved"}, "P002"))
        keep = dict(goal, direction="maintain", quantity={"value": 9, "unit": "席", "mode": "total"})
        self.assertEqual(CD9.goal_key(keep, {"met": True, "value": 9, "base_value": 9}, "P002")[0], "eq")


class RecordStore9Test(unittest.TestCase):
    def setUp(self):
        self.store = RecordStore9(["G3", "G4"], V7.R.env()["settings"].get("store"))

    def test_meaning_restated_changed_and_kept(self):
        s = self.store
        self.assertEqual(s.set_meaning("G3", "seats", "geo:南", "gathering", "R2_added_rule", utterance_id="u1")["class"], "meaning_new")
        self.assertEqual(s.set_meaning("G3", "seats", "geo:南", "gathering", "R2_added_rule", utterance_id="u2")["class"], "meaning_restated")
        self.assertEqual(s.set_meaning("G3", "seats", "geo:南", "existence", "R3_artificial")["class"], "meaning_changed")
        ms = s.p["G3"].lists["meanings"]
        self.assertEqual([(m["mode"], m["status"]) for m in ms], [("gathering", "superseded"), ("existence", "active")])
        self.assertEqual(ms[0]["utterance_ids"], ["u1", "u2"])
        self.assertEqual(s.meaning_of("G3", "seats", "geo:南")["previous_mode"], "gathering")
        self.assertIsNone(s.meaning_of("G4", "seats", "geo:南"))

    def test_compat_v6_drops_empty_lists(self):
        a, b = RecordStore9(["G3"], None, compat_v6=True), RecordStore9(["G3"], None)
        self.assertNotIn("meanings", a._sig("G3"))
        self.assertIn("meanings", b._sig("G3"))
        self.assertNotIn("meanings", a.snapshot3("G3")["lists"])


class ReplayTest(unittest.TestCase):
    """規則を全て切った v9 の対話処理が、v6 の保存した巡の記録を再現する（r2B の round0・round1。候補生成・選択は省く）。"""

    def test_round_records_equal_to_saved(self):
        dl = V7.dialogue("r2B")
        for k in (0, 1):
            rec = V9.run9("r2B", None, upto=k, select=False, with_cands=False)
            rr, saved = rec["rounds"][-1], dl["rounds"][f"round{k}"]
            self.assertTrue(rec["v6_equivalent_rules"])
            for key in V9.HEAD_KEYS:
                self.assertEqual(B.canonical(V9._norm_version(rr.get(key))), B.canonical(V9._norm_version(saved.get(key))), (k, key))
            self.assertTrue(rec["event_log_summary"]["event_bodies_same_as_v6"])

    def test_reinterpretation_with_rules_off_gives_the_same_events(self):
        rec = V9.run9("r2B", None, upto=1, event_source="reinterpret", select=False, with_cands=False)
        self.assertTrue(rec["event_log_summary"]["event_bodies_same_as_v6"])
        self.assertEqual(rec["event_log_summary"]["duplicate_applications_skipped"], 0)

    def test_meaning_rule_reads_g3_opening_as_gathering(self):
        rec = V9.run9("r2B", {"meaning_rule": True}, upto=0, event_source="reinterpret", select=False, with_cands=False)
        ms = [m for x in rec["interpretation"] if x["utterance_id"] == "G3-open" for m in x["meanings"]]
        self.assertIn(("seats", "南", "gathering"), [(m["item"], m["scope"], m["mode"]) for m in ms])
        self.assertIn(("seats", "site", "min_condition"), [(m["item"], m["scope"], m["mode"]) for m in ms])

    def test_forbidden_key_in_input_is_rejected(self):
        inp = copy.deepcopy(V7.support_input_full("r2B", 0))
        inp["private_conditions"] = {"G3": "x"}
        with self.assertRaises(Exception):
            P9.run_support9(inp, select=False)

    def test_utterance_without_events_or_output_is_not_reread_by_rules(self):
        inp = copy.deepcopy(V7.support_input_full("r2B", 0))
        inp["confirmed_events"] = {"version": inp["confirmed_events"]["version"], "utterances": {}, "events": []}
        with self.assertRaises(Exception):
            P9.run_support9(inp, select=False)


class MockRouteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cx = V7.context_at("r2B", 2)

    def _apply(self, items, rules):
        store = RecordStore9(V9.PERSONS, V7.R.env()["settings"].get("store"))
        return store, V9.mock_apply(store, self.cx, "G4", "G4-t", "P002", items, rules=rules)

    def test_min_condition_is_a_level_only_with_the_level_rule(self):
        items = V8.mock_outputs()["M02"][0][1]
        s1, a1 = self._apply(items, {})
        s2, a2 = self._apply(items, {"level": True, "meaning_rule": True})
        self.assertEqual(s1.levels_active(), [])
        self.assertEqual([(e["level"]["bound"], e["level"]["value"]) for e in s2.levels_active()], [("min", 12)])
        self.assertEqual([e["meaning"]["mode"] for e in a2["events"] if e.get("meaning")], ["min_condition"])
        self.assertEqual(a1["validation"]["n_rejected"], 0)

    def test_route_labels(self):
        items = V8.mock_outputs()["M04"][0][1]
        _, a = self._apply(items, {"meaning_rule": True})
        w = next(e for e in a["events"] if e["kind"] == "wish")
        self.assertEqual(w["route"], {"content": "R1_structured", "meaning": "R2_added_rule"})

    def test_same_utterance_is_not_applied_twice(self):
        store, a = self._apply(V8.mock_outputs()["M01"][0][1], {})
        n = len(store.change_log)
        for row in a["log"].rows:
            store.apply_event(row)
        self.assertEqual(len(store.change_log), n)
        self.assertGreaterEqual(len(store.skipped), 1)


class SavedRunTest(unittest.TestCase):
    def _load(self, *parts):
        p = RUN.joinpath(*parts)
        if not p.exists():
            self.skipTest(f"{p.name} がない（先に analysis/spatial_step2_pw_v9.py を実行する）")
        return V9.load(p)

    def test_replay(self):
        d = self._load("replay", "replay_summary.json")
        self.assertEqual((d["n_round_records"], d["n_round_records_equal"], d["n_selection_rows"], d["n_selection_rows_equal"]), (66, 66, 180, 180))
        self.assertTrue(d["event_bodies_same_when_reinterpreted_with_rules_off"])
        self.assertEqual(d["api_calls"], 0)

    def test_switches(self):
        d = self._load("switches", "switches_summary.json")
        self.assertEqual(d["unit"]["n_restored_v9"], 9)
        for kind in ("rebuild", "local"):
            for n in ("C1", "C2", "C3"):
                self.assertEqual(d["selection_ids_match_v7"][kind][n], {"match": 21, "n": 21})
        self.assertEqual((d["accept"]["tally_vs_collation"]["V0"]["miss"], d["accept"]["tally_vs_collation"]["V1"]["miss"]), (54, 16))
        self.assertEqual(d["seat_additions_18"]["C1"]["same_as_presented"], 13)
        self.assertEqual(d["accept"]["first_termination_proposal"], d["accept"]["v7_first_all_accept"])

    def test_unmet(self):
        d = self._load("unmet", "unmet.json")
        self.assertTrue(d["posthoc_r1A_round2"]["collation_with_v7"]["matches_v7"])
        self.assertEqual(d["posthoc_r1A_round2"]["collation_with_v7"]["no_edit_each"], {"op_unmet": 1, "level_unmet": 1, "unmet_each": 2})
        self.assertEqual(d["posthoc_r1A_round2"]["by_count_mode"]["dedup"]["B"]["no_edit_row"]["unmet_dedup"], 1)
        cases = d["artificial"]["cases"]
        self.assertEqual({c: (v["no_edit_unmet"]["each"], v["no_edit_unmet"]["dedup"]) for c, v in cases.items()}, {"A1": (1, 1), "A2": (2, 1), "A3": (2, 1), "A4": (1, 1), "A5": (2, 2), "A6": (2, 1)})
        self.assertEqual([cases[c]["same_choice"] for c in ("A1", "A2", "A3", "A4", "A5", "A6")], [True] * 5 + [False])
        self.assertTrue(cases["A6"]["added_after_first_results"])

    def test_r2b(self):
        d = self._load("r2b", "r2b_summary.json")
        self.assertTrue(d["G0_reproduces_saved_choice_and_presented"])
        self.assertTrue(all(d["G-R2_equals_G-R3-gather"].values()))
        self.assertTrue(all(d["S-first_matches_v8"].values()))
        self.assertEqual([d["table"]["G-R3-exist"][f"round{k}"]["class"] for k in (2, 3, 4, 5)], ["変更なし"] * 4)
        self.assertEqual([d["table"]["TF"][f"round{k}"]["same_as_G0"] for k in (2, 3, 4, 5)], [True] * 4)

    def test_silence_and_u10(self):
        d = self._load("silence", "silence.json")
        self.assertTrue(d["all_criteria_met"])
        u = self._load("u10", "u10_check.json")["newly_confirmed_in_v9"]
        self.assertFalse(u["support_inputs"]["any_forbidden_key"] or u["support_inputs"]["any_private_marker"])
        self.assertFalse(u["static_check_consensus_w9"]["any_banned_import"] or u["static_check_consensus_w9"]["any_file_or_network_call"])
        self.assertEqual(u["outputs_scan"]["hits"], [])


if __name__ == "__main__":
    unittest.main()
