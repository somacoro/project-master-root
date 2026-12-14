"""pw-followup（consensus_w1）の単体テスト。API は使わない。"""
import json
import os
import unittest

os.environ.setdefault("PLAZA_API_DISABLED", "1")

from plaza_backend.consensus_w import evidence as EV  # noqa: E402
from plaza_backend.consensus_w.wishset import WishStore  # noqa: E402
from plaza_backend.consensus_w1 import llm_extract as LX  # noqa: E402
from plaza_backend.consensus_w1 import r1_score as RS  # noqa: E402
from plaza_backend.consensus_w1 import sufficiency as SU  # noqa: E402

REGIONS = [{"id": "R_lawn_c", "use": "lawn", "labels": ["中央"]}, {"id": "R_path", "use": "path", "labels": ["中央通路"]}]


def ev(kind, **kw):
    d = {"kind": kind, "span": kw.pop("span", "x"), "item": None, "preferred": None, "over": None, "scope": "none", "region_label": None,
         "change_marker": False, "condition_text": None, "observed": None, "topic": None, "reason": None}
    d.update(kw)
    return d


class TestSufficiency(unittest.TestCase):
    def test_extract_relative_to_base(self):
        out = SU.extract("座席は今の数で十分です", "G4", "u1", "P001", {"seats": 15})
        self.assertEqual(len(out), 1)
        e = out[0]
        self.assertEqual(e["kind"], "sufficiency")
        self.assertEqual(e["target"]["item"], "seats")
        self.assertEqual(e["base_value"], 15)
        self.assertIn("acceptable_below_base", e["not_inferred"])

    def test_cap_keeps_penalty_below_base(self):
        s = lambda v: min(v / 24.0, 1.0)  # noqa: E731
        self.assertAlmostEqual(SU.s_capped(s, 21, 15, 0.0), s(15))       # 基準量を超える分は利益0
        self.assertAlmostEqual(SU.s_capped(s, 12, 15, 0.0), s(12))       # 下回れば元の s のまま減点
        self.assertAlmostEqual(SU.s_capped(s, 21, 15, 1.0), s(21))       # γ=1 なら元に戻る

    def test_weight_drop_is_contrast_only(self):
        w = SU.weight_drop({"lawn_area": 0.5, "seats": 0.5}, "seats", 0.5)
        self.assertAlmostEqual(sum(w.values()), 1.0)
        self.assertGreater(w["lawn_area"], w["seats"])

    def test_wishstore_does_not_change_weights(self):
        st = WishStore(["G4"])
        for it in ("lawn_area", "seats"):
            st.apply({"kind": "wish", "person": "G4", "utterance_id": "a", "span": "x", "target": {"item": it}})
        before = st.expected_weights("G4")
        e = SU.extract("座席は今の数で十分です", "G4", "u1", "P001", {"seats": 15})[0]
        r = st.apply(dict(e, person="G4"))
        self.assertEqual(r["class"], "sufficiency")
        self.assertEqual(st.expected_weights("G4"), before)


class TestLLMExtract(unittest.TestCase):
    def test_prompt_has_no_test_ids(self):
        for m in ("G3", "G4", "V2_", "wl0.", "N01", "K05", "正解"):
            self.assertNotIn(m, LX.SYSTEM_PROMPT)

    def test_public_regions_drop_ids(self):
        pr = LX.public_regions(REGIONS)
        self.assertEqual(pr, [{"label": "中央", "use": "芝生"}, {"label": "中央通路", "use": "通路"}])
        self.assertNotIn("R_lawn_c", json.dumps(pr, ensure_ascii=False))

    def test_parse_valid_and_invalid(self):
        evs, err = LX.parse(json.dumps({"events": [ev("acceptance", scope="this_proposal")]}))
        self.assertIsNone(err)
        self.assertEqual(evs[0]["kind"], "acceptance")
        self.assertEqual(LX.parse("not json")[1]["kind"], "format_invalid")
        self.assertEqual(LX.parse(json.dumps({"events": [{"kind": "weight"}]}))[1]["kind"], "format_invalid")
        self.assertEqual(LX.parse(json.dumps({"events": []}), finish_reason="length")[1]["kind"], "format_invalid")
        self.assertEqual(LX.parse(json.dumps({"events": []}))[0], [])

    def test_semantic_issue_is_not_format_failure(self):
        evs, err = LX.parse(json.dumps({"events": [ev("wish", item="trees")]}))
        self.assertIsNone(err)
        self.assertIn("item_missing_or_unknown", LX.event_issues(evs[0], "x"))
        conv = LX.to_v0_evidence(evs[0], "x", "G4", "u", "P001", REGIONS)
        self.assertEqual(conv["kind"], "clarification")

    def test_convert_to_store(self):
        text = "座席より芝生を重視します"
        st = WishStore(["G4"])
        for it in ("lawn_area", "seats"):
            st.apply({"kind": "wish", "person": "G4", "utterance_id": "a", "span": "x", "target": {"item": it}})
        e = ev("importance_comparison", span=text, preferred="lawn_area", over="seats", scope="persistent")
        r = st.apply(dict(LX.to_v0_evidence(e, text, "G4", "u", "P001", REGIONS), person="G4"))
        self.assertEqual(r["class"], "priority")
        self.assertGreater(st.expected_weights("G4")["lawn_area"], 0.6)
        e2 = ev("op_goal", span="中央の芝生", item="lawn_area", region_label="中央", scope="this_turn")
        c2 = LX.to_v0_evidence(e2, "中央の芝生を広げて", "G4", "u", "P001", REGIONS)
        self.assertEqual(c2["target"]["region_ids"], ["R_lawn_c"])


class TestR1Score(unittest.TestCase):
    def gold(self, kind, **kw):
        d = {"kind": kind, "item": None, "preferred": None, "over": None, "scope": None, "change_marker": None, "condition": None, "span_hint": None}
        d.update(kw)
        return d

    def test_exact_and_reversal(self):
        u = "座席より芝生を重視します"
        g = [self.gold("importance_comparison", preferred="lawn_area", over="seats", scope="persistent", change_marker=False)]
        p = [RS.from_llm(ev("importance_comparison", span=u, preferred="lawn_area", over="seats", scope="persistent"))]
        self.assertTrue(RS.score_item(p, {"utterance": u, "gold": g})["exact"])
        p2 = [RS.from_llm(ev("importance_comparison", span=u, preferred="seats", over="lawn_area", scope="persistent"))]
        r = RS.score_item(p2, {"utterance": u, "gold": g})
        self.assertFalse(r["core_exact"])
        self.assertEqual(r["direction_reversed"], 1)

    def test_optional_and_spurious(self):
        u = "座席が少し減っても芝生は残したい"
        g = [self.gold("conditional_concession", preferred="lawn_area", over="seats", scope="conditional"),
             dict(self.gold("wish", item="lawn_area", scope="persistent"), optional=True)]
        p = [RS.from_llm(ev("conditional_concession", span=u, preferred="lawn_area", over="seats", scope="conditional"))]
        self.assertTrue(RS.score_item(p, {"utterance": u, "gold": g})["exact"])
        p.append(RS.from_llm(ev("wish", span=u, item="lawn_area", scope="persistent")))
        self.assertTrue(RS.score_item(p, {"utterance": u, "gold": g})["exact"])
        p3 = [RS.from_llm(ev("importance_comparison", span=u, preferred="lawn_area", over="seats", scope="persistent"))]
        r = RS.score_item(p3, {"utterance": u, "gold": g})
        self.assertTrue(r["spurious_weight_update"])

    def test_alternatives_and_region(self):
        u = "東側にも座れる場所がほしい"
        g = [dict(self.gold("wish", item="seats", scope="persistent"), region_label="東")]
        alt = [[dict(self.gold("wish", item="rest_seats", scope="persistent"), region_label="東")]]
        p = [RS.from_llm(ev("wish", span=u, item="rest_seats", scope="persistent", region_label="東側"))]
        r = RS.score_item(p, {"utterance": u, "gold": g, "alternatives": alt})
        self.assertTrue(r["exact"])
        self.assertEqual(r["interpretation_used"], "alternative_1")

    def test_empty_gold(self):
        self.assertTrue(RS.score_item([], {"utterance": "なるほど", "gold": []})["exact"])
        r = RS.score_item([RS.from_llm(ev("acceptance", span="なるほど", scope="this_proposal"))], {"utterance": "なるほど", "gold": []})
        self.assertFalse(r["exact"])
        self.assertEqual(len(r["extra"]), 1)

    def test_rule_abstain(self):
        out = EV.Extractor(REGIONS).extract("なるほど、よくわかりました", "G3", "u", "P001")
        self.assertEqual(RS.from_rule(out[0]), "abstain")


if __name__ == "__main__":
    unittest.main()
