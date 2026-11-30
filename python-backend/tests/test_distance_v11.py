"""distance_evidence_v1.1 の統合回帰（SessionService 経由、構造化入力と規則解釈。API なし）。
確認済み範囲の継承、確認の照合と計数、新要求／続きの事前判定、参照木IDの優先。"""
import copy
import unittest

from plaza_backend import distance_pref as DP
from tests.test_distance_pref import AP, B1, B2, RL2, SCENE, T, Svc

RT = {"action": "retreat", "resolved_target_ids": [B1], "reference_type_id": "tree"}


def two_trees():
    sc = copy.deepcopy(SCENE)
    t2 = copy.deepcopy(next(o for o in sc["objects"] if o["object_id"] == T))
    t2.update(object_id="tree-002", position_m={"x": 12, "y": 0, "z": 2})
    sc["objects"].append(t2)
    return sc


class TwoTrees(Svc):
    def __init__(self, cond="distance_S"):
        import tempfile
        from plaza_backend.session import SessionService
        from tests.test_distance_pref import CFG
        self.tmp = tempfile.TemporaryDirectory()
        self.svc = SessionService(CFG, self.tmp.name)
        self.sid = self.svc.create_session(two_trees(), selection_condition=cond)["session_id"]


class ConfirmedScope(unittest.TestCase):
    def test_answered_scope_is_inherited_within_the_same_family(self):
        h = Svc()
        h.say("このベンチを木へ近づけて", AP)
        q = h.fb("too_far")["distance"]["question"]
        self.assertEqual(q["shown_as"], "new")
        h.say("今回のほかのベンチにも", scope_answer={"question_id": q["question_id"], "answer": "task"})
        h.say("もう少し近づけて", {**AP, "relative_to_preview": True})
        r = h.fb("acceptable")
        e = h.st()["evidence"][-1]
        self.assertEqual((e["scope"]["kind"], e["scope_inherited"]), ("task", q["question_id"]))
        self.assertIsNone(r["distance"]["question"])                                    # 聞き直さない
        self.assertEqual(DP.question_counts(h.st()), {"new": 1, "reshown": 0, "answered": 1, "cancelled": 0, "expired": 0, "pending": 0,
                                                      "not_asked_family_limit": 0})

    def test_stated_scope_overrides_and_is_recorded(self):
        h = Svc()
        h.say("このベンチを木へ近づけて", AP)
        q = h.fb("too_far")["distance"]["question"]
        h.say("x", scope_answer={"question_id": q["question_id"], "answer": "task"})
        h.fb("acceptable", "this_object")
        e = h.st()["evidence"][-1]
        self.assertEqual(e["scope"]["kind"], "this_object")
        self.assertTrue(e["scope_inherited"].startswith("differs_from"))

    def test_declined_family_is_not_asked_again(self):
        h = Svc()
        h.say("このベンチを木へ近づけて", AP)
        q = h.fb("too_far")["distance"]["question"]
        h.say("答えない", scope_answer={"question_id": q["question_id"], "answer": "cancel"})
        r = h.fb("acceptable")
        self.assertIsNone(r["distance"]["question"])
        self.assertEqual(h.st()["evidence"][-1]["scope"]["kind"], "unknown")
        c = DP.question_counts(h.st())
        self.assertEqual((c["new"], c["cancelled"], c["not_asked_family_limit"]), (1, 1, 1))


class QuestionMatching(unittest.TestCase):
    def test_reshown_within_family_and_new_question_for_another_target(self):
        h = Svc()
        h.say("このベンチを木へ近づけて", AP)
        q1 = h.fb("too_far")["distance"]["question"]
        r = h.fb("too_close")
        self.assertEqual((r["distance"]["question"]["question_id"], r["distance"]["question"]["shown_as"]), (q1["question_id"], "reshown"))
        h.decide("accept")
        h.delegate()
        q2 = h.fb("acceptable")["distance"]["question"]
        self.assertNotEqual(q2["question_id"], q1["question_id"])            # 別の対象・系列の証拠を古い確認にまとめない
        qs = {q["question_id"]: q for q in h.st()["questions"]}
        self.assertEqual(len(qs[q1["question_id"]]["evidence_ids"]), 2)
        self.assertEqual(qs[q2["question_id"]]["target_object_id"], B2)
        c = DP.question_counts(h.st())
        self.assertEqual((c["new"], c["reshown"], c["pending"]), (2, 1, 2))
        # 回答は質問 ID で対応づく（新しい方に答えても古い方は保留のまま）
        h.say("x", scope_answer={"question_id": q2["question_id"], "answer": "general"})
        self.assertEqual(qs[q1["question_id"]]["status"], "pending")


class FamilyBeforeSelection(unittest.TestCase):
    def setUp(self):
        self.h = Svc()
        self.h.say("このベンチを木へ近づけて", AP)
        self.h.fb("too_far")                       # 範囲未確定（局所）
        self.h.decide("accept")

    def test_new_request_does_not_carry_local_unknown_evidence(self):
        p = self.h.say("このベンチを木へ近づけて", AP)["proposal"]
        m = p["distance_audit"]["modes"]["distance_S"]
        self.assertEqual(p["family_link"], "new")
        self.assertEqual(p["distance_audit"]["family_resolution"], {"family_id": None, "link": "new"})
        self.assertEqual(m["layer"], "none")

    def test_explicit_continuation_uses_the_family(self):
        p = self.h.say("やっぱりもう少し近づけて", AP, continues_family=True)["proposal"]
        self.assertEqual(p["family_link"], "explicit_continuation")
        self.assertEqual(p["distance_audit"]["modes"]["distance_S"]["layer"], "object")

    def test_failed_request_does_not_open_or_close_a_family(self):
        before = copy.deepcopy(self.h.st()["families"])
        r = self.h.say("このベンチを木へ近づけて", {**AP, "resolved_target_ids": ["bench-404"]}, sel=("bench-404",))
        self.assertEqual(r["status"], "failed")
        self.assertEqual(self.h.st()["families"], before)


class ReferenceId(unittest.TestCase):
    def test_explicit_tree_id_in_utterance_and_request(self):
        h = TwoTrees()
        ap2 = {**AP, "reference_object_id": "tree-002"}
        r = h.say("このベンチを tree-002 へ近づけて", ap2)
        self.assertEqual(r["status"], "proposed", r.get("error"))
        h.svc.propose(h.sid, {"base_scene_revision": 0, "utterance": "tree-002から遠すぎる", "selected_ids": []})
        e = h.st()["evidence"][-1]
        self.assertEqual(e["reference_object_id"], "tree-002")                 # 発話の ID を優先
        r = h.fb("too_far", reference_id="tree-999")
        self.assertEqual(r["error"]["code"], "distance_evaluation_unresolved")
        self.assertEqual(r["error"]["distance"]["skipped"][0]["reason"], "explicit_reference_not_a_tree")   # 別の規則へ切り替えない
        h.fb("too_far", reference_id="tree-001")
        self.assertEqual(h.st()["evidence"][-1]["reference_object_id"], "tree-001")
        p = h.say("このベンチを tree-001 へ近づけて", {**AP, "reference_object_id": "tree-001"})["proposal"]
        self.assertEqual(p["distance_audit"]["reference_id"], "tree-001")      # 要求の参照 ID を優先


if __name__ == "__main__":
    unittest.main()
