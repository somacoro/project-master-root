"""条件 M（文脈付きメモリLLM）: 偽の通信で、メモの保存・新しいやり取りだけを渡すこと・失敗時に別方式へ切り替えないことを確かめる。API なし。"""
import copy
import json
import tempfile
import unittest

from plaza_backend.config import load_config
from plaza_backend.selectors import ContextMemorySelector, SelectorError
from plaza_backend.session import SessionService
from tests.test_distance_pref import AP, B1, B2, RL2, SCENE


def cfg():
    c = load_config()
    c["context_memory_llm"].update(provider="openai_chat", model="gpt-6.2-sol", max_calls=20)
    c["roles"]["history_selector"]["model"] = "gpt-6.2-sol"
    c["api"]["budget_usd_total"] = 100
    return c


class M(unittest.TestCase):
    def run_with(self, replies):
        log = []

        def t(url, headers, payload, timeout):
            log.append(json.loads(payload["messages"][1]["content"]))
            r = replies.pop(0)
            if isinstance(r, Exception):
                raise r
            return {"choices": [{"message": {"content": json.dumps(r(log[-1]), ensure_ascii=False)}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
        c = cfg()
        svc = SessionService(c, tempfile.mkdtemp())
        svc._memory_selector = ContextMemorySelector(c, transport=t, api_key="k")
        sid = svc.create_session(copy.deepcopy(SCENE), selection_condition="context_memory_llm")["session_id"]
        return svc, sid, log

    def test_memory_is_kept_and_only_new_turns_are_sent(self):
        first = lambda u: {"memory": [{"memory_id": "m1", "statement": "木から3mくらいがよい", "context": {"scope": "task", "object_id": B1, "task_id": "t001"}}],
                           "used_memory_ids": [], "candidate_id": u["candidates"][0]["candidate_id"], "reason": "x"}
        second = lambda u: {"memory": u["memory"], "used_memory_ids": ["m1"], "candidate_id": u["candidates"][-1]["candidate_id"], "reason": "y"}
        svc, sid, log = self.run_with([first, second])
        svc.propose(sid, {"base_scene_revision": 0, "utterance": "このベンチを木へ近づけて", "selected_ids": [B1], "intent": AP})
        p = svc.state(sid)["pending_proposal"]
        svc.feedback(sid, {"proposal_id": p["proposal_id"], "decision": "accept"})
        r = svc.propose(sid, {"base_scene_revision": 1, "utterance": "このベンチをいい感じに配置して", "selected_ids": [B2], "intent": RL2})
        self.assertEqual(r["status"], "proposed")
        self.assertEqual(log[1]["memory"][0]["memory_id"], "m1")               # 前回のメモを持ち越す
        self.assertTrue(all(d["turn"] > 1 for d in log[1]["new_dialogue"]))  # 新しいやり取りだけ
        self.assertEqual(svc.get(sid).pref["context_memory"]["entries"][0]["statement"], "木から3mくらいがよい")
        self.assertEqual(r["proposal"]["selection"]["meta"]["used_memory_ids"], ["m1"])

    def test_failure_is_reported_not_replaced(self):
        bad = lambda u: {"memory": [], "candidate_id": "c-none"}
        svc, sid, _ = self.run_with([bad, bad])
        r = svc.propose(sid, {"base_scene_revision": 0, "utterance": "x", "selected_ids": [B1], "intent": AP})
        self.assertEqual((r["status"], r["error"]["code"]), ("failed", "invalid_candidate_id"))

    def test_not_configured_refuses_to_start(self):
        with self.assertRaises(SelectorError):
            SessionService(load_config(), tempfile.mkdtemp()).create_session(copy.deepcopy(SCENE), selection_condition="context_memory_llm")


if __name__ == "__main__":
    unittest.main()
