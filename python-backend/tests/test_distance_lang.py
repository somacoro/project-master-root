"""距離の言語処理（規則解釈器 dist-rule-v1・実LLM v5 の検証）。API なし（偽の通信）。モックの成功は実LLMの性能ではない。"""
import copy
import json
import tempfile
import unittest

from plaza_backend import distance_lang as DL
from plaza_backend.config import load_config
from plaza_backend.llm_interpreter import LLMInterpreter
from plaza_backend.session import SessionService
from tests.test_distance_pref import B1, B2, SCENE

CFG = load_config()


class NL:
    def __init__(self, interp=None):
        self.svc = SessionService(CFG, tempfile.mkdtemp(), interpreter=interp)
        self.sid = self.svc.create_session(copy.deepcopy(SCENE), selection_condition="distance_S")["session_id"]

    def say(self, t, sel=(B1,)):
        return self.svc.propose(self.sid, {"base_scene_revision": self.svc.state(self.sid)["scene"]["scene_revision"], "utterance": t,
                                           "selected_ids": list(sel)})

    def st(self):
        return self.svc.get(self.sid).pref["distance"]

    def accept(self):
        p = self.svc.state(self.sid)["pending_proposal"]
        self.svc.feedback(self.sid, {"proposal_id": p["proposal_id"], "decision": "accept"})


class Rule(unittest.TestCase):
    def test_flow_evaluation_question_answer_and_transfer(self):
        h = NL()
        h.say("このベンチを木へ近づけて")
        r = h.say("木に近すぎる")
        self.assertEqual(r["status"], "proposed")                       # 評価と訂正（少し離す）
        self.assertEqual(h.st()["evidence"][0]["feedback_kind"], "too_close")
        q = r["distance"]["question"]
        r = h.say("この距離ならよい")
        self.assertEqual((r["status"], h.st()["evidence"][-1]["feedback_kind"]), ("knowledge_recorded", "acceptable"))
        r = h.say("今回のほかのベンチにも")
        self.assertEqual(r["distance"]["answered"]["answer"], "task")
        h.accept()
        r = h.say("このベンチをいい感じに配置して", (B2,))
        self.assertEqual(r["proposal"]["distance_audit"]["modes"]["distance_S"]["layer"], "task")

    def test_trunk_condition_is_not_negative_preference_or_too_close(self):
        h = NL()
        h.say("このベンチを木へ近づけて")
        r = h.say("木の近くは好きだが、幹には近すぎない方がいい")
        self.assertEqual(h.st()["evidence"], [])
        self.assertEqual([(e["feature_id"], e["polarity"]) for e in r["evidence_recorded"]], [("shade_proximity", 1)])

    def test_stated_scope_moves_and_plain_words(self):
        h = NL()
        h.say("このベンチを木へ近づけて")
        h.say("このベンチだけ、この距離ならよい")
        self.assertEqual(h.st()["evidence"][0]["scope"]["kind"], "this_object")
        h.accept()
        n = len(h.st()["evidence"])
        h.say("少し右へ")
        h.say("木から離して")
        self.assertEqual(len(h.st()["evidence"]), n)                     # 移動の依頼だけでは評価にしない

    def test_retract_is_not_a_proposal_withdrawal(self):
        h = NL()
        h.say("このベンチを木へ近づけて")
        h.say("普段から、この距離ならよい")
        r = h.say("さっきの評価は取り消して")
        self.assertEqual(r["status"], "knowledge_recorded")
        self.assertEqual(h.st()["evidence"][0]["status"], "retracted")
        self.assertIsNotNone(h.svc.state(h.sid)["pending_proposal"])

    def test_evaluation_without_presented_proposal_is_not_recorded(self):
        d = DL.rule_extract("近すぎる", {"pending": None, "has_presented": False})
        self.assertIsNone(d["distance_feedback"])

    def test_continuation_flag(self):
        self.assertTrue(DL.rule_extract("やっぱりもう少し近づけて", {}, {"action": "approach"})["continues_previous"])


def fake(contents, log):
    def t(url, headers, payload, timeout):
        log.append(payload)
        c = contents.pop(0)
        return {"choices": [{"message": {"content": json.dumps(c, ensure_ascii=False)}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}, "model": "fake"}
    return t


BASE = {"edit": None, "preview_correction": None, "withdraw": False, "evidence": [], "clarification": None, "edit_exception": False,
        "retractions": [], "unhandled": []}


def llm(contents, log):
    c = copy.deepcopy(CFG)
    c["llm"].update(provider="openai_chat", model="gpt-6.2-sol", max_calls=50, prompt_version="interp-prompt-v5")
    c["roles"]["interpreter"]["model"] = "gpt-6.2-sol"
    c["api"]["budget_usd_total"] = 100        # 台帳は tests/__init__.py の一時ファイル（PLAZA_API_LEDGER）
    return LLMInterpreter(c, transport=fake(contents, log), api_key="k")


class V5(unittest.TestCase):
    def test_v4_prompt_text_is_unchanged_and_v5_extends_it(self):
        from plaza_backend.llm_interpreter import PROMPTS
        self.assertTrue(PROMPTS["interp-prompt-v5"].startswith(PROMPTS["interp-prompt-v4"]))

    def test_validation(self):
        log = []
        it = llm([{**BASE, "distance_feedback": {"kind": "too_far", "source_span": "遠すぎる"}, "distance_scope": {"kind": "general", "source_span": "普段"}},
                  {**BASE, "distance_feedback": {"kind": "too_far", "source_span": "捏造"}},
                  {**BASE, "distance_feedback": {"kind": "acceptable", "source_span": "よい"}, "distance_scope": {"kind": "task", "source_span": None}},
                  {**BASE, "scope_answer": "task"}], log)
        ctx = {"pending": {"proposal_id": "p1", "intent": {"action": "approach", "resolved_target_ids": [B1], "reference": {"type_id": "tree"}}},
               "has_presented": True, "distance_question": None}
        r = it.interpret(SCENE, "普段から遠すぎる", [B1], context=ctx)
        self.assertEqual((r["status"], r["distance_feedback"]["kind"], r["distance_feedback"]["scope"]["kind"]), ("ok", "too_far", "general"))
        self.assertIn("distance_question", log[0]["messages"][1]["content"])
        r = it.interpret(SCENE, "遠すぎる", [B1], context=ctx)
        self.assertIsNone(r["distance_feedback"])                          # 発話に無い引用は使わない
        r = it.interpret(SCENE, "これでよい", [B1], context=ctx)
        self.assertEqual(r["distance_feedback"]["scope"]["kind"], "unknown")    # 引用の無い範囲は未確定
        r = it.interpret(SCENE, "今回のほかのベンチにも", [], context=ctx)
        self.assertIsNone(r["scope_answer"])                               # 確認が無い時の回答は使わない


if __name__ == "__main__":
    unittest.main()
