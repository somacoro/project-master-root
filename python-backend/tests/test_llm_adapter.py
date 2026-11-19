"""LLM adapter の検証（ネットワーク・課金なし。transport を偽物に差し替え）。"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import load_catalog, load_config
from plaza_backend.llm_interpreter import LLMInterpreter, ProviderError
from plaza_backend.scene import normalize_scene
from plaza_backend.session import SessionService, make_interpreter
from plaza_backend.interpreter import MockInterpreter

EXAMPLE = Path(__file__).resolve().parents[2] / "doc" / "examples" / "scene.example.json"
BASE = load_config()


def cfg(**llm):
    c = copy.deepcopy(BASE)
    c["llm"].update({"provider": "openai_chat", "model": "test-model", "max_calls": 10, **llm})
    return c


def fake(responses, log=None):
    """responses: 各呼び出しで返す content 文字列、または例外。"""
    it = iter(responses)

    def transport(url, headers, payload, timeout):
        if log is not None:
            log.append({"url": url, "headers": headers, "payload": payload})
        r = next(it)
        if isinstance(r, Exception):
            raise r
        return {"choices": [{"message": {"content": r}}], "usage": {"total_tokens": 42}, "model": "test-model"}
    return transport


def scene():
    return normalize_scene(json.loads(EXAMPLE.read_text(encoding="utf-8")), load_catalog(BASE))


class LLMAdapterTest(unittest.TestCase):
    def test_default_config_stays_mock(self):
        self.assertIsInstance(make_interpreter(BASE), MockInterpreter)
        c = copy.deepcopy(BASE)
        c["llm"].update({"provider": "openai_chat", "model": "m"})   # max_calls 未設定
        with self.assertRaises(ValueError):
            LLMInterpreter(c)

    def test_preference_and_edit(self):
        log = []
        it = LLMInterpreter(cfg(), transport=fake([json.dumps({
            "edit": {"action": "approach", "target_ids": ["bench-001"], "direction": None, "small": False},
            "evidence": [{"feature_id": "shade_proximity", "polarity": 1, "source_span": "木陰が好き", "scope": "general"}],
            "clarification": None})], log), api_key="sk-test")
        r = it.interpret(scene(), "木陰が好きなので、このベンチを木の方に寄せて", ["bench-001"])
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["edit"]["action"], "approach")
        self.assertEqual(r["edit"]["amount"], BASE["interpreter"]["approach"]["default"])
        self.assertEqual(r["evidence"][0]["feature_id"], "shade_proximity")
        self.assertEqual(r["llm_meta"]["usage"]["total_tokens"], 42)
        # キーはヘッダにのみ。結果に含めない
        self.assertEqual(log[0]["headers"]["Authorization"], "Bearer sk-test")
        self.assertNotIn("sk-test", json.dumps(r, ensure_ascii=False))
        self.assertEqual(log[0]["payload"]["model"], "test-model")

    def test_invented_reason_is_dropped(self):
        it = LLMAdapterTest._it([json.dumps({
            "edit": {"action": "approach", "target_ids": ["bench-001"]},
            "evidence": [{"feature_id": "shade_proximity", "polarity": 1, "source_span": "涼しい所が好きだから",
                          "scope": "general"}], "clarification": None})])
        r = it.interpret(scene(), "このベンチを木へ近づけて", ["bench-001"])
        self.assertEqual(r["evidence"], [])            # 発話に無い理由は根拠にしない
        self.assertEqual(len(r["dropped_evidence"]), 1)

    def test_unknown_target_requires_clarification(self):
        it = LLMAdapterTest._it([json.dumps({"edit": {"action": "relocate", "target_ids": ["bench-999"]},
                                             "evidence": [], "clarification": None})])
        r = it.interpret(scene(), "ベンチを動かして", [])
        self.assertEqual(r["status"], "clarification_required")

    def test_retry_then_success(self):
        it = LLMAdapterTest._it(["not json", json.dumps({"edit": None, "evidence": [
            {"feature_id": "central_openness", "polarity": 1, "source_span": "中央は広い方がいい", "scope": "general"}],
            "clarification": None})])
        r = it.interpret(scene(), "中央は広い方がいい", [])
        self.assertEqual(r["llm_meta"]["attempts"], 2)
        self.assertIsNone(r["edit"])

    def test_call_cap(self):
        it = LLMInterpreter(cfg(max_calls=1, max_retries=3), transport=fake(["bad", "bad"]), api_key="k")
        with self.assertRaises(ProviderError):
            it.interpret(scene(), "木陰が好き", [])
        self.assertEqual(it.calls, 1)

    def test_t16_provider_failure_keeps_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            it = LLMInterpreter(cfg(max_retries=1), transport=fake([OSError("down"), "{bad"]), api_key="k")
            svc = SessionService(cfg(), tmp, interpreter=it)
            sid = svc.create_session(json.loads(EXAMPLE.read_text(encoding="utf-8")))["session_id"]
            before = svc.state(sid)
            r = svc.propose(sid, {"base_scene_revision": 0, "utterance": "木陰が好き", "selected_ids": []})
            self.assertEqual(r["status"], "failed")
            self.assertEqual(r["error"]["code"], "provider_error")
            after = svc.state(sid)
            self.assertEqual(after["scene"], before["scene"])
            self.assertEqual(after["preference_state"]["evidence"], [])
            self.assertEqual(after["preference_state"]["learners"], before["preference_state"]["learners"])

    def test_missing_api_key(self):
        it = LLMInterpreter(cfg(api_key_env="PLAZA_TEST_NO_SUCH_KEY"), transport=fake([]))
        with self.assertRaises(ProviderError):
            it.interpret(scene(), "木陰が好き", [])

    @staticmethod
    def _it(responses):
        return LLMInterpreter(cfg(), transport=fake(responses), api_key="k")


if __name__ == "__main__":
    unittest.main()
