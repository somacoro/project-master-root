"""段階3: 3条件を同じ候補集合で比較する（履歴LLMは偽transport。ネットワーク・課金なし）。"""
import copy
import json
import tempfile
import unittest

from tests.test_reported_issues import CFG, raw_scene
from plaza_backend.selectors import HistoryLLMSelector, SelectorError
from plaza_backend.session import SessionService

EXP = "explicit_retained_delta"


def hcfg(**kw):
    c = copy.deepcopy(CFG)
    c["history_llm"].update({"provider": "openai_chat", "model": "test-model", "max_calls": 20, **kw})
    c["api"]["pricing_per_1m"]["test-model"] = {"input": 1.0, "output": 1.0}
    return c


def transport(responses, log):
    it = iter(responses)

    def t(url, headers, payload, timeout):
        log.append(payload)
        r = next(it)
        if isinstance(r, Exception):
            raise r
        return {"choices": [{"message": {"content": r}}], "usage": {"prompt_tokens": 80, "completion_tokens": 19, "total_tokens": 99}}
    return t


class Run:
    def __init__(self, tmp, cond, cfg=CFG, selector=None):
        self.svc = SessionService(cfg, tmp, history_selector=selector)
        self.sid = self.svc.create_session(raw_scene(), learner_id=EXP, selection_condition=cond)["session_id"]

    def say(self, t, sel=()):
        rev = self.svc.state(self.sid)["scene"]["scene_revision"]
        return self.svc.propose(self.sid, {"base_scene_revision": rev, "utterance": t, "selected_ids": list(sel)})

    def accept(self, r):
        return self.svc.feedback(self.sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": "accept"})

    def history(self):
        self.say("木陰が好き")
        self.accept(self.say("このベンチを木へ近づけて", ["bench-001"]))


class SameCandidateSet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_three_conditions_share_candidates(self):
        log = []
        res = {}
        for cond in ("no_preference", "explicit_state", "history_llm"):
            sel = None
            if cond == "history_llm":
                # 1回目（近づける）は c000、2回目（曖昧配置）は c010 を返す
                sel = HistoryLLMSelector(hcfg(), transport=transport(
                    [json.dumps({"candidate_id": "c000", "reason": "近い"}),
                     json.dumps({"candidate_id": "c010", "reason": "木陰"})], log), api_key="k")
            r = Run(self.tmp.name, cond, hcfg(), sel)
            r.history()
            p = r.say("このベンチをいい感じに配置して", ["bench-002"])["proposal"]
            res[cond] = p
        ids = {c: p["candidate_set_id"] for c, p in res.items()}
        self.assertEqual(len(set(ids.values())), 1, ids)
        self.assertEqual(res["no_preference"]["candidate_ids"], res["history_llm"]["candidate_ids"])
        self.assertEqual(res["history_llm"]["selection"]["candidate_id"], "c010")
        self.assertEqual(res["history_llm"]["selection"]["meta"]["usage"]["total_tokens"], 99)
        # 比較用の選択も同じ候補集合から（API不要の2条件）
        cmp_ = res["history_llm"]["comparison_selections"]
        self.assertEqual(cmp_["no_preference"]["candidate_id"], res["no_preference"]["selection"]["candidate_id"])
        self.assertEqual(cmp_["explicit_state"]["candidate_id"], res["explicit_state"]["selection"]["candidate_id"])

    def test_history_payload_has_no_weights_or_truth(self):
        log = []
        sel = HistoryLLMSelector(hcfg(), transport=transport(
            [json.dumps({"candidate_id": "c000"}), json.dumps({"candidate_id": "c000"})], log), api_key="k")
        r = Run(self.tmp.name, "history_llm", hcfg(), sel)
        r.history()
        r.say("このベンチをいい感じに配置して", ["bench-002"])
        w = r.svc.state(r.sid)["preference_state"]["learners"][EXP]["weights"]["shade_proximity"]
        self.assertGreater(w, 0)
        text = json.dumps(log[-1], ensure_ascii=False)
        for banned in ("weight", "w_star", "learner", "evidence", "persona", f"{w:.4f}", "ev001"):
            self.assertNotIn(banned, text)
        user = json.loads(log[-1]["messages"][1]["content"])
        self.assertEqual([d["text"] for d in user["dialogue_history"] if d["role"] == "user"],
                         ["木陰が好き", "このベンチを木へ近づけて", "このベンチをいい感じに配置して"])
        self.assertIn("candidates", user)


class Failures(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def check_fail(self, responses, code, **kw):
        log = []
        sel = HistoryLLMSelector(hcfg(**kw), transport=transport(responses, log), api_key="k")
        r = Run(self.tmp.name, "history_llm", hcfg(**kw), sel)
        before = r.svc.state(r.sid)
        out = r.say("このベンチを木へ近づけて", ["bench-001"])
        self.assertEqual((out["status"], out["error"]["code"]), ("failed", code))
        after = r.svc.state(r.sid)
        self.assertEqual(after["scene"], before["scene"])
        self.assertEqual(after["pending_proposal_ids"], [])
        return out

    def test_invalid_candidate_id(self):
        self.check_fail([json.dumps({"candidate_id": "c999"}), json.dumps({"candidate_id": "zzz"})],
                        "invalid_candidate_id")

    def test_api_failure(self):
        self.check_fail([OSError("connection refused"), OSError("connection refused")], "provider_error")

    def test_timeout(self):
        self.check_fail([TimeoutError("timed out"), TimeoutError("timed out")], "timeout")

    def test_schema_invalid(self):
        self.check_fail(["not json", "{bad"], "schema_invalid")

    def test_call_limit(self):
        self.check_fail([json.dumps({"candidate_id": "c999"})] * 5, "call_limit", max_calls=1, max_retries=3)

    def test_not_configured_rejects_session(self):
        with self.assertRaises(SelectorError) as cm:
            SessionService(CFG, self.tmp.name).create_session(raw_scene(), selection_condition="history_llm")
        self.assertEqual(cm.exception.code, "not_configured")

    def test_mock_is_labelled(self):
        c = copy.deepcopy(CFG)
        c["history_llm"].update({"provider": "mock_first", "model": "mock"})
        r = Run(self.tmp.name, "history_llm", c)
        p = r.say("このベンチを木へ近づけて", ["bench-001"])["proposal"]
        self.assertTrue(p["selection"]["meta"]["mock"])
        self.assertIn("MOCK", p["selection"]["rationale"])


if __name__ == "__main__":
    unittest.main()
