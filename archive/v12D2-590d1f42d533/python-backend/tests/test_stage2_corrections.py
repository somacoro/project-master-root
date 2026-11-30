"""段階2: プレビュー基準の訂正・撤回・混合発話・曖昧配置要求。"""
import math
import tempfile
import unittest

from tests.test_reported_issues import CFG, Harness
from plaza_backend.session import SessionService

EXP = "explicit_retained_delta"


def d_tree(scene, oid="bench-001"):
    o = next(o for o in scene["objects"] if o["object_id"] == oid)["position_m"]
    return math.hypot(o["x"] - 5.0, o["z"] - 5.0)


class PreviewCorrection(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.h = Harness(self.tmp.name, EXP)

    def tearDown(self):
        self.tmp.cleanup()

    def test_more_is_relative_to_preview_and_learning_once(self):
        h = self.h
        h.say("木陰が好き")
        p1 = h.say("このベンチを木へ近づけて", ["bench-001"])["proposal"]
        self.assertAlmostEqual(d_tree(p1["scene"]), 3.0, places=6)
        r2 = h.say("もう少し近づけて", ["bench-001"])
        p2 = r2["proposal"]
        self.assertTrue(p2["base_is_preview"])
        self.assertEqual(p2["intent"]["relative_to_preview"], p1["proposal_id"])
        self.assertEqual(p2["intent"]["target_resolution"], "inherited_from_preview")
        d2 = d_tree(p2["scene"])
        self.assertTrue(3.0 - 1.5 - 1e-6 <= d2 <= 3.0 - 0.5 + 1e-6)     # 直前提案(3.0m)基準の「少し」
        self.assertEqual(h.svc.state(h.sid)["scene"]["scene_revision"], 0)
        self.assertEqual(h.weights(EXP)["shade_proximity"], 0.0)        # プレビュー中は不変
        a = h.accept(r2)
        st = h.svc.state(h.sid)["preference_state"]
        self.assertEqual(len(st["learning_inputs"]), 1)                 # 採用時に一度だけ
        inp = st["learning_inputs"][0]
        self.assertEqual(inp["relation_id"], "approach:bench->tree")     # episode の元の要求
        self.assertEqual(len(inp["preview_corrections"]), 1)
        # Δf は最後の確定配置(4.0m) → 最終採用案(d2)
        f = lambda d: math.exp(-((d - 2.5) ** 2) / 2)
        b2 = math.exp(-((math.sqrt(104) - 2.5) ** 2) / 2)
        self.assertAlmostEqual(inp["delta_f"]["shade_proximity"], (f(d2) + b2) / 2 - (f(4.0) + b2) / 2, places=6)
        self.assertEqual(a["learning_audit"]["used_evidence_ids"], ["ev001"])

    def test_too_close_is_distance_correction_not_preference(self):
        h = self.h
        h.say("木陰が好き")
        h.say("このベンチを木へ近づけて", ["bench-001"])
        h.say("もう少し近づけて", ["bench-001"])
        p = h.say("もう少し近づけて", ["bench-001"])["proposal"]
        d_prev = d_tree(p["scene"])
        r = h.say("木の近くは好きだが、この案は近すぎる", [])
        self.assertEqual(r["status"], "proposed")
        ev = r["evidence_recorded"]
        self.assertEqual([(e["feature_id"], e["polarity"], e["scope"]) for e in ev], [("shade_proximity", 1, "general")])
        q = r["proposal"]
        self.assertEqual(q["intent"]["action"], "retreat")
        self.assertEqual(q["intent"]["correction_purpose"], "distance_correction")
        self.assertTrue(q["intent"]["requirement_replaced"])
        self.assertGreater(d_tree(q["scene"]), d_prev)
        self.assertTrue(q["base_is_preview"])

    def test_correction_without_preview(self):
        r = self.h.say("この案は近すぎる", [])
        self.assertEqual((r["status"], r["error"]["code"]), ("clarification_required", "nothing_to_correct"))

    def test_different_target_is_new_request(self):
        h = self.h
        h.say("このベンチを木へ近づけて", ["bench-001"])
        r = h.say("もう少し木へ近づけて", ["bench-002"])
        self.assertFalse(r["proposal"]["base_is_preview"])
        self.assertEqual(r["proposal"]["changed_object_ids"], ["bench-002"])

    def test_withdraw(self):
        h = self.h
        h.say("この配置は木から遠すぎる")
        h.say("このベンチを木へ近づけて", ["bench-001"])
        r = h.say("やっぱりやめて", [])
        self.assertEqual(r["status"], "withdrawn")
        st = h.svc.state(h.sid)
        self.assertEqual(st["scene"]["scene_revision"], 0)
        self.assertEqual(st["pending_proposal_ids"], [])
        self.assertEqual(st["preference_state"]["evidence"][0]["status"], "expired")   # 今回配置への評価は失効
        self.assertEqual(h.say("やっぱりやめて", [])["error"]["code"], "nothing_to_withdraw")

    def test_ambiguous_placement_request(self):
        r = self.h.say("このベンチをいい感じに配置して", ["bench-001"])
        self.assertEqual(r["proposal"]["intent"]["relation_id"], "relocate_free")

    def test_marker_topic_clause_carries(self):
        r = self.h.say("この配置は、木から遠すぎる", [])
        self.assertEqual(r["evidence_recorded"][0]["scope"], "current_edit")

    def test_persist_restore_with_dialogue_and_condition(self):
        h = self.h
        h.say("木陰が好き")
        h.accept(h.say("このベンチを木へ近づけて", ["bench-001"]))
        svc2 = SessionService(CFG, self.tmp.name)
        st = svc2.state(h.sid)["preference_state"]
        self.assertEqual(st["selection_condition"], "explicit_state")
        self.assertEqual([d["role"] for d in st["dialogue"]], ["user", "user", "system", "user_feedback"])


class NoPreferenceIsolation(unittest.TestCase):
    """好み利用なしに、履歴や共通の解釈処理を通じて過去の好みが混入しない。"""

    def run_cond(self, cond, with_pref):
        with tempfile.TemporaryDirectory() as tmp:
            svc = SessionService(CFG, tmp)
            import json
            from tests.test_reported_issues import raw_scene
            sid = svc.create_session(raw_scene(), learner_id=EXP, selection_condition=cond)["session_id"]

            def say(t, sel=()):
                rev = svc.state(sid)["scene"]["scene_revision"]
                return svc.propose(sid, {"base_scene_revision": rev, "utterance": t, "selected_ids": list(sel)})
            if with_pref:
                say("木陰が好き")
            r = say("このベンチを木へ近づけて", ["bench-001"])
            svc.feedback(sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": "accept"})
            p = say("このベンチをいい感じに配置して", ["bench-002"])["proposal"]
            w = svc.state(sid)["preference_state"]["learners"][EXP]["weights"]
            return p, w

    def test_no_preference_ignores_learned_state(self):
        p_with, w_with = self.run_cond("no_preference", True)
        p_without, _ = self.run_cond("no_preference", False)
        self.assertGreater(w_with["shade_proximity"], 0)                      # 状態は学習されている（比較用）
        self.assertEqual(p_with["weights_used"], {})
        self.assertEqual(p_with["selection"]["candidate_id"], p_without["selection"]["candidate_id"])
        self.assertEqual(p_with["candidate_set_id"], p_without["candidate_set_id"])
        e_with, _ = self.run_cond("explicit_state", True)
        self.assertEqual(e_with["candidate_set_id"], p_with["candidate_set_id"])
        self.assertNotEqual(e_with["selection"]["candidate_id"], p_with["selection"]["candidate_id"])


if __name__ == "__main__":
    unittest.main()
