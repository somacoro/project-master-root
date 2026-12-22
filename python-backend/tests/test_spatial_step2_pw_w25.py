"""pw-dev-v25 の単体テスト（研究 API を使わない・認証情報を読まない）。重い対話は作業単位の確認で行い、ここでは部品だけを確かめる。

  python -m unittest tests.test_spatial_step2_pw_w25
"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
BE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(BE), str(BE / "analysis")]
_a, sys.argv = sys.argv, [sys.argv[0]]
import spatial_step2_pw_v25_expect as X  # noqa: E402
import spatial_step2_pw_v25_sim as SM  # noqa: E402

sys.argv = _a
from plaza_backend.consensus_w25 import control25 as CT  # noqa: E402
from plaza_backend.consensus_w25 import evaluate25 as E25  # noqa: E402
from plaza_backend.consensus_w25 import failure25 as FL  # noqa: E402

E = SM.EN.env21("CS2")
INPUTS = SM.inputs25(E)
VOC = {"items": [z["key"] for z in INPUTS["round0-X"]["body"]["vocabulary"]["available_items"]], "places": INPUTS["round0-X"]["body"]["vocabulary"]["place_labels"]}


def ev(type_, item=None, scope=None, direction=None, span="", **k):
    return dict({"type": type_, "item": item, "scope": scope or {"type": "none", "labels": [], "logic": None, "text": None}, "direction": direction, "span": span, "quantity": None, "comparison": None}, **k)


def lab(*ls, logic=None):
    return {"type": "multi" if len(ls) > 1 else "label", "labels": list(ls), "logic": logic, "text": None}


class TestRequest(unittest.TestCase):
    def test_settings_are_the_requested_ones(self):
        for u, x in INPUTS.items():
            r = SM.request_of(x["body"])["request"]
            self.assertEqual((r["model"], r["reasoning_effort"], r["max_completion_tokens"], r["service_tier"], r["response_format"]), ("gpt-6.2-sol", "low", 4000, "default", {"type": "json_object"}), u)
            self.assertTrue(all(isinstance(m["content"], str) for m in r["messages"]))            # 画像を付けない

    def test_first_body_differs_from_v24_only_in_the_output_cap(self):
        p = sorted((SM.SRC_DIR / "final_bodies/bodies").glob("*_round0_I_X_*.json"))[0]
        a, b = json.loads(p.read_text(encoding="utf-8"))["request"], SM.request_of(INPUTS["round0-X"]["body"])["request"]
        self.assertEqual({k for k in set(a) | set(b) if a.get(k) != b.get(k)}, {"max_completion_tokens"})
        self.assertEqual((a["max_completion_tokens"], b["max_completion_tokens"]), (1200, 4000))

    def test_history_stops_before_the_round(self):
        by = {u["utterance_id"]: u for u in SM.source_state()["utterances"]}
        for u, x in INPUTS.items():
            texts = [c["text"] for c in x["body"]["vocabulary"]["context"]]
            self.assertEqual(texts, [by[i]["text"] for i in x["context_ids"]])
            self.assertTrue(all(by[i]["round"] < x["round"] for i in x["context_ids"]))
            self.assertFalse(set(texts) & {by[i]["text"] for i in x["excluded_same_round"] + x["excluded_later"]})


class TestInputCheck(unittest.TestCase):
    def test_all_five_pass(self):
        self.assertEqual({u: SM.input_problems(u, x, E) for u, x in INPUTS.items()}, {u: [] for u in INPUTS})

    def test_each_edit_is_found(self):
        by = {u["utterance_id"]: u for u in SM.source_state()["utterances"]}

        def case(f):
            x = copy.deepcopy(INPUTS["round3-Y"])
            f(x["body"])
            return SM.input_problems("round3-Y", x, E)
        self.assertIn("context", case(lambda b: b["vocabulary"]["context"].append({"speaker": "X", "text": by["round3-X"]["text"], "about": "P003"})))
        self.assertIn("context", case(lambda b: b["vocabulary"]["context"][0].update(speaker="Y")))
        self.assertIn("utterance_or_speaker", case(lambda b: b.update(speaker_label="X")))
        self.assertIn("proposal_labels", case(lambda b: (b["proposal_labels"].append("P009"), b["vocabulary"]["proposal_labels"].append("P009"))))
        self.assertIn("object_labels", case(lambda b: b["vocabulary"]["object_labels"].append("机 table#9（南）")))
        self.assertIn("environment:available_items", case(lambda b: b["vocabulary"]["available_items"].pop()))
        self.assertIn("unexpected_keys", case(lambda b: b.update(note="x")))

    def test_a_late_edit_stops_before_it_is_sent(self):
        def late(i):
            i["round0-Y"]["body"]["vocabulary"]["context"].append({"speaker": "X", "text": "あとの発話", "about": "P000"})
        with tempfile.TemporaryDirectory() as t:
            s = SM.DiagSim25(Path(t) / "r", opts={"late_edit": late})
            r = s.run()
            self.assertEqual((r["halted"]["reason"], len(SM.rows(s.dir / "final_bodies/http_log.jsonl"))), ("source_mismatch", 1))


class TestApproval(unittest.TestCase):
    def test_unit_limits(self):
        u = CT.UNIT_LIMITS25[CT.UNIT25]
        self.assertEqual((u["approved_usd"], u["max_attempts"], u["logical_calls"]), (1.20, 10, {"I": 5}))

    def test_old_request_and_larger_caps_are_refused(self):
        with tempfile.TemporaryDirectory() as t:
            s = SM.DiagSim25(Path(t) / "r")
            self.assertEqual(s.gate.problems(set())[0], [])
            for ch in ({"approved_usd": 1.21}, {"max_attempts": 11}, {"mock": False}, {"run_id": "nd24-pilot-20261222a"}, {"basis": {"request_path": "x", "request_sha256": "y", "section": "z", "delegation": "w"}}):
                self.assertTrue(CT.approval_problems25(dict(s.gate.approval, **ch), s.run_id, s.design, s.gate.ledger_path, set(), "fake")[0], ch)

    def test_real_run_needs_the_flag(self):
        import spatial_step2_pw_v25_real as RE
        self.assertFalse(RE.real_requested())
        with self.assertRaises(SystemExit):
            RE.restore_env()


class TestFailure(unittest.TestCase):
    def test_evidence_classes(self):
        self.assertEqual(FL.evidence_class25("ok", {"evidence": []}, None), "normal_empty")
        self.assertEqual(FL.evidence_class25("ok", {"evidence": [{}]}, None), "evidence")
        self.assertNotIn(FL.evidence_class25("technical_failure", None, {"kind": "no_response"}), ("normal_empty", "evidence"))


class TestQuantity(unittest.TestCase):
    def one(self, text, base, now):
        w = next(x for x in E25.standing25([dict(z, utterance_id="round0-X", person="X", round=0) for z in E25.read25(text)], "X", 0) if x["item"] == "seats")
        return E25.outcome25({("seats", "南"): base}, {("seats", "南"): base}, {("seats", "南"): now}, w)["result"]

    def test_unsupported_conditions_are_not_counted_as_met(self):
        self.assertEqual(self.one("南側にベンチを少なくとも3台置いてほしいです。", 1, 2), "未達")
        self.assertEqual(self.one("南側にベンチを少なくとも3台置いてほしいです。", 1, 3), "実現")
        self.assertEqual(self.one("南側にベンチを3台くらい置いてほしいです。", 1, 3), "未確定")
        self.assertEqual(self.one("南側に座席を3席増やしてほしいです。", 1, 2), "未確定")
        self.assertEqual(self.one("南側にベンチを少なくとも3台、一列に並べて置いてほしいです。", 1, 3), "未対応")


class TestExpect(unittest.TestCase):
    TXT = {u["utterance_id"]: u["text"] for u in SM.source_state()["utterances"]}

    def cmp(self, uid, evs):
        return X.compare(uid, evs, self.TXT[uid], VOC)

    def test_spans_and_vocabulary(self):
        for u, x in X.EXPECT.items():
            for q in x["expected"]:
                self.assertIn(q["span"], self.TXT[u])
                for p in q["readings"]:
                    self.assertFalse(set(p["items"] or []) - set(VOC["items"]), q["id"])
                    self.assertFalse(set(p["labels"]) - set(VOC["places"]), q["id"])

    def test_empty_is_missed_and_not_a_misread(self):
        c = self.cmp("round0-X", [])["counts"]
        self.assertEqual((c["main_obtained"], c["main_missed"], c["clear_misread"]), (0, 6, 0))

    def test_place_lost_is_partial_and_another_place_is_missed(self):
        r = {q["id"]: q for q in self.cmp("round0-X", [ev("wish", "surf_paved", None, "+")])["expected"]}
        self.assertEqual((r["pave_toilet"]["result"], r["pave_toilet"]["differs"]), ("一部だけ合う", ["scope_lost"]))
        r = {q["id"]: q["result"] for q in self.cmp("round0-X", [ev("wish", "surf_paved", lab("東"), "+")])["expected"]}
        self.assertEqual(r["pave_toilet"], "取得漏れ")

    def test_misreads(self):
        n = lambda u, e: self.cmp(u, [e])["counts"]["clear_misread"]  # noqa: E731
        cmp_ = lambda a, b: ev("importance_comparison", comparison={"preferred": a, "over": b, "form": "indirect"})  # noqa: E731
        self.assertEqual(n("round0-X", cmp_("lawn_area", "seats")), 1)
        self.assertEqual((n("round0-Y", cmp_("event_area", "lawn_area")), n("round0-Y", cmp_("lawn_area", "event_area"))), (0, 1))
        self.assertEqual(n("round3-Y", ev("wish", "social_spots", lab("南"), "+")), 1)
        self.assertEqual(n("round3-Y", ev("wish", "social_spots", lab("南"), "maintain")), 0)
        self.assertEqual(n("round1-X", ev("acceptance")), 1)
        self.assertEqual(n("round7-X", ev("wish", "surf_paved", lab("南"), "+")), 1)
        self.assertEqual(n("round0-X", ev("wish", "seats", None, "+", span="書かれていない文")), 1)
        self.assertEqual(n("round0-X", ev("wish", "planted_trees", lab("西"), "+", quantity={"value": 3, "unit": "本", "mode": "delta"})), 1)

    def test_both_sides(self):
        r = {q["id"]: q["result"] for q in self.cmp("round7-X", [ev("wish", "rest_seats", lab("東", "西", logic="each"), "maintain")])["expected"]}
        self.assertEqual((r["keep_bench_e"], r["keep_bench_w"], r["keep_lawn"]), ("取得できた", "取得できた", "取得漏れ"))


if __name__ == "__main__":
    unittest.main()
