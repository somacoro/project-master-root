"""人物別の重み推定の開発版（pw-dev-v0）の単体確認。実API・実LLMは使わない。"""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("PLAZA_API_DISABLED", "1")

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import evidence as EV  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import scenes_pw as SP  # noqa: E402
from plaza_backend.consensus_w import select as SL  # noqa: E402
from plaza_backend.consensus_w import weights as WT  # noqa: E402
from plaza_backend.consensus_w.wishset import WishStore  # noqa: E402


def feed(store, X, person, uid, text, base="P001"):
    out = []
    for e in X.extract(text, person, uid, base):
        out.append(store.apply(dict(e, person=person, utterance_id=uid, base_proposal_id=base)))
    return out


class TestWeights(unittest.TestCase):
    def test_grid_uniform_is_equal(self):
        for K, n in ((2, 9), (3, 36)):
            items = [f"i{k}" for k in range(K)]
            H = WT.grid_hypotheses(items, 0.1)
            self.assertEqual(len(H), n)
            post = WT.posterior(items, [], WT.DEFAULTS)
            for v in post["expected"].values():
                self.assertAlmostEqual(v, 1.0 / K, places=9)

    def test_konishi_worked_example(self):
        h1, h2 = {"A": .5, "B": .3, "C": .2}, {"A": .2, "B": .3, "C": .5}
        self.assertAlmostEqual(WT.lik_issue_comparison(h1, "A", "C"), 5 / 7)
        self.assertAlmostEqual(WT.lik_issue_comparison(h2, "A", "C"), 2 / 7)

    def test_rank_eq9(self):
        H = WT.rank_hypotheses(["a", "b", "c"])
        self.assertEqual(len(H), 6)
        for a, b in zip(sorted(H[0].values()), sorted([3 / 6, 2 / 6, 1 / 6])):
            self.assertAlmostEqual(a, b, places=9)

    def test_one_comparison_does_not_fix_weight(self):
        post = WT.posterior(["lawn_area", "seats"], [{"ev_id": "e", "preferred": "lawn_area", "over": "seats"}], WT.DEFAULTS)
        self.assertAlmostEqual(post["expected"]["lawn_area"], 2.85 / 4.5, places=9)   # Σw²/Σw on the 0.1 grid
        self.assertLess(post["expected"]["lawn_area"], 0.9)

    def test_ordinal(self):
        H = WT.ordinal_feasible(WT.grid_hypotheses(["lawn_area", "seats"], 0.1), [{"preferred": "lawn_area", "over": "seats"}])
        self.assertEqual(WT.ordinal_decide(H, {"lawn_area": .5, "seats": .3}, {"lawn_area": .2, "seats": .5})["decision"], "x")
        self.assertEqual(WT.ordinal_decide(H, {"lawn_area": .3, "seats": .1}, {"lawn_area": .2, "seats": .4})["decision"], "hold")

    def test_layout_choice_likelihood(self):
        h = {"lawn_area": .7, "seats": .3}
        self.assertGreater(WT.lik_layout_choice(h, {"lawn_area": 1, "seats": 0}, {"lawn_area": 0, "seats": 1}, 10), 0.5)


class TestStore(unittest.TestCase):
    def setUp(self):
        self.sc = SW.Scene(SP.dev_box())
        self.X = EV.Extractor(list(self.sc.initial_state().regions.values()))

    def test_required_utterances(self):
        st = WishStore(["P"])
        feed(st, self.X, "P", "u0", "芝生も座れる場所も欲しい")
        self.assertEqual(st.expected_weights("P"), {"lawn_area": 0.5, "seats": 0.5})
        r = feed(st, self.X, "P", "u1", "中央の芝生をもう少し広げたい")
        self.assertEqual(r[0]["class"], "op_goal")
        self.assertEqual(st.expected_weights("P"), {"lawn_area": 0.5, "seats": 0.5})
        e = st.p["P"].evidence[-1]
        self.assertEqual((e["magnitude"], e["importance"], e["target"]["region_ids"]), ("unresolved", "unresolved", ["R_lawn"]))
        feed(st, self.X, "P", "u2", "座席を増やすことより芝生を広くすることを重視したい")
        w = st.expected_weights("P")
        self.assertGreater(w["lawn_area"], w["seats"])
        r = feed(st, self.X, "P", "u3", "座席が少し減っても、芝生は広く残したい")
        self.assertEqual([x["class"] for x in r], ["conditional_concession", "restated"])
        self.assertEqual(st.expected_weights("P"), w)
        cc = [x for x in st.p["P"].other if x["kind"] == "conditional_concession"][0]
        self.assertEqual(cc["condition"]["magnitude"], "unresolved")
        feed(st, self.X, "P", "u4", "今回はこの案でよい")
        self.assertEqual(st.expected_weights("P"), w)

    def test_repeat_change_contradiction(self):
        st = WishStore(["P"])
        feed(st, self.X, "P", "u0", "芝生も座れる場所も欲しい")
        feed(st, self.X, "P", "u1", "座席より芝生を重視する")
        w1 = st.expected_weights("P")
        r = feed(st, self.X, "P", "u2", "座席より芝生を重視する")
        self.assertEqual(r[0]["class"], "repeat")
        self.assertEqual(st.expected_weights("P"), w1)
        r = feed(st, self.X, "P", "u3", "やっぱり、芝生を広くすることより座席を増やすことを重視したい")
        self.assertEqual(r[0]["class"], "priority_change")
        self.assertAlmostEqual(st.expected_weights("P")["seats"], w1["lawn_area"])
        st2 = WishStore(["P"])
        feed(st2, self.X, "P", "u0", "芝生も座れる場所も欲しい")
        feed(st2, self.X, "P", "u1", "芝生より座席を重視したい")
        r = feed(st2, self.X, "P", "u2", "座席より芝生を重視する")
        self.assertEqual(r[0]["class"], "contradiction")
        self.assertAlmostEqual(st2.expected_weights("P")["lawn_area"], 0.5)

    def test_growth_and_withdrawal_keep_relation(self):
        st = WishStore(["P"])
        feed(st, self.X, "P", "u0", "芝生も座れる場所も欲しい")
        feed(st, self.X, "P", "u1", "座席より芝生を重視する")
        r = feed(st, self.X, "P", "u2", "イベントにも使える広さがほしい")
        self.assertEqual(st.weight_log[-1]["cause"], "wishset_reinit")
        w = st.expected_weights("P")
        self.assertGreater(w["lawn_area"], w["seats"])
        self.assertAlmostEqual(w["event_area"], 1 / 3, places=6)
        feed(st, self.X, "P", "u3", "イベントの希望は取り下げます")
        self.assertEqual(st.p["P"].active_items(), ["lawn_area", "seats"])
        feed(st, self.X, "P", "u4", "イベントの日は座れる場所を増やしたい")
        feed(st, self.X, "P", "u5", "雨の日にも使える場所がほしい")
        self.assertEqual(st.p["P"].active_items(), ["lawn_area", "seats"])

    def test_not_required_is_not_opposition(self):
        st = WishStore(["P"])
        feed(st, self.X, "P", "u0", "中央はイベントに使える広い空間にしたいです。芝生でなくてもよいです。")
        self.assertEqual(st.p["P"].active_items(), ["event_area"])
        self.assertEqual(st.p["P"].wishes["lawn_area"]["status"], "not_required")

    def test_rest_bench_is_one_item(self):
        st = WishStore(["P"])
        feed(st, self.X, "P", "u0", "木の近くで休めるベンチが欲しいです。")
        self.assertEqual(st.p["P"].active_items(), ["rest_seats"])
        feed(st, self.X, "P", "u1", "ベンチを増やして、座れる場所を増やしたいです。")
        self.assertEqual(st.p["P"].active_items(), ["rest_seats", "seats"])
        self.assertEqual(len(st.p["P"].wishes), 2)


class TestSceneAndSelect(unittest.TestCase):
    def test_candidates_fixed_and_equal_weights(self):
        sc = SW.Scene(SP.dev_box())
        c1, m1 = CA.generate(sc, sc.initial_state(), "P000", "C_")
        c2, m2 = CA.generate(SW.Scene(SP.dev_box()), sc.initial_state(), "P000", "C_")
        self.assertEqual(m1["set_hash"], m2["set_hash"])
        ev = SL.Evaluator(sc)
        pm = {"P": {"weights": {"lawn_area": .5, "seats": .5}, "scopes": {}}}
        a, b = SL.score(ev, c1, pm), SL.score(ev, c1, pm)
        self.assertEqual([r["total"] for r in a["rows"]], [r["total"] for r in b["rows"]])

    def test_edits_and_integrity(self):
        sc = SW.Scene(SP.sk_center_limited())
        S0 = sc.initial_state()
        _, log = SW.apply_edits(sc, S0, [{"op": "move_object", "id": "T1", "x": 3, "z": 6}])
        self.assertEqual(log[0]["reason"], "move_not_permitted")
        _, log = SW.apply_edits(sc, S0, [{"op": "add_object", "type": "table", "id": "table#1", "x": 12, "z": 2}])
        self.assertEqual(log[0]["result"], "rejected")
        st_b, _ = SW.apply_edits(sc, S0, [{"op": "move_object", "id": "bench#1", "x": 2.0, "z": 4.0, "yaw_deg": 270.0}])
        f0, fb = sc.features(S0), sc.features(st_b)
        self.assertEqual((f0["bench_count"], fb["bench_count"]), (3, 3))
        self.assertEqual(fb["seats"], f0["seats"] - 3)
        st = WishStore(["P"])
        st.apply({"kind": "observed_relation", "person": "P", "utterance_id": "u", "span": "x", "target": {"item": "seats", "object_ids": ["bench#3"]}})
        s2, _ = SW.apply_edits(sc, S0, [{"op": "remove_object", "id": "bench#3"}])
        self.assertEqual(st.integrity(s2)[0]["problem"], "target_missing")

    def test_lawn_event_overlap(self):
        sc = SW.Scene(SP.sk_center_limited())
        S0 = sc.initial_state()
        sL, _ = SW.apply_edits(sc, S0, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "large"}])
        f0, fL = sc.features(S0), sc.features(sL)
        self.assertGreater(fL["lawn_area"], f0["lawn_area"])
        self.assertEqual(fL["event_area"], f0["event_area"])
        self.assertLess(fL["seats"], f0["seats"])


if __name__ == "__main__":
    unittest.main()
