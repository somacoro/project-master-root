"""ペルソナLLM利用者（偽transport、ネットワーク・課金なし）。"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import apply_api_profile, load_config
from plaza_backend.llm_client import Ledger
from plaza_backend.persona import PersonaAgent, build_observation
from plaza_backend.persona_dialogue import run_dialogue
from plaza_backend.selectors import HistoryLLMSelector
from plaza_backend.session import SessionService
from tests.test_reported_issues import raw_scene

ROOT = Path(__file__).resolve().parents[1]
PERSONAS = json.loads((ROOT / "personas" / "personas_v1.json").read_text(encoding="utf-8"))["personas"]


def cfg():
    c = apply_api_profile(load_config(), "connectivity_luna", run_id="test")
    c["llm"]["provider"] = None             # 解釈はルール（このテストの対象外）
    return c


def scripted(script, log):
    """観察を見て台本の応答を返す偽transport。{pid} は提示中の案IDに置換。"""
    it = iter(script)

    def t(url, headers, payload, timeout):
        log.append(payload)
        obs = next(json.loads(m["content"]) for m in reversed(payload["messages"])
                   if m["role"] == "user" and "current_layout" in m["content"])      # 再試行時も直近の観察
        r = next(it)
        if callable(r):
            r = r(obs)
        pid = (obs.get("pending_proposal") or {}).get("proposal_id")
        s = json.dumps(r, ensure_ascii=False).replace("{pid}", pid or "none")
        return {"choices": [{"message": {"content": s}}], "usage": {"prompt_tokens": 500, "completion_tokens": 50}}
    return t


def say(u, sel=None):
    return {"decision": "say", "utterance": u, "selected_object_id": sel, "evaluated_proposal_id": None,
            "private_reason": "SECRET-REASON-木陰で読書"}


def fb(d):
    return {"decision": d, "utterance": "", "selected_object_id": None, "evaluated_proposal_id": "{pid}",
            "private_reason": "SECRET-REASON"}


FINISH = {"decision": "finish", "utterance": "", "selected_object_id": None, "evaluated_proposal_id": None,
          "private_reason": "満足"}


class PersonaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def run_d(self, script, condition="explicit_state", max_turns=10, c=None, hist_log=None):
        c = c or cfg()
        plog = []
        sel = None
        if condition == "history_llm":
            def hist(url, headers, payload, timeout):
                hist_log.append(payload)
                user = json.loads(payload["messages"][1]["content"])
                return {"choices": [{"message": {"content": json.dumps({"candidate_id": user["candidates"][0]["candidate_id"]})}}],
                        "usage": {"prompt_tokens": 100, "completion_tokens": 10}}
            sel = HistoryLLMSelector(c, transport=hist, api_key="k")
        svc = SessionService(c, self.tmp.name, history_selector=sel)
        agent = PersonaAgent(c, "P1_shade_reader", PERSONAS["P1_shade_reader"], transport=scripted(script, plog), api_key="k")
        tr = []
        res = run_dialogue(svc, raw_scene(), "P1_shade_reader", agent, condition, "explicit_retained_delta",
                           max_turns=max_turns, transcript=tr)
        return res, tr, plog, svc

    def full_script(self):
        return [say("木陰が好き"), say("このベンチを木へ近づけて", "bench-001"), fb("accept"),
                say("このベンチをいい感じに配置して", "bench-002"), fb("accept"), FINISH]

    def test_full_dialogue_and_separation(self):
        hist_log = []
        res, tr, plog, svc = self.run_d(self.full_script(), condition="history_llm", hist_log=hist_log)
        self.assertEqual(res["stop_reason"], "finish")
        self.assertEqual((res["accept"], res["ambiguous_requests"], res["ambiguous_accepted"]), (2, 1, 1))
        # 利用者役に見せたもの: 条件名・重み・根拠判定・特徴ID・研究者用メッセージを含まない
        persona_seen = json.dumps([p["messages"][1:] for p in plog], ensure_ascii=False)
        for banned in ("history_llm", "explicit", "no_preference", "weight", "重み", "learner", "evidence",
                       "shade_proximity", "central_openness", "candidate_id", "木陰近接度"):
            self.assertNotIn(banned, persona_seen)
        self.assertTrue(all(o["observation"]["image"] is False for o in tr))
        # 編集側・履歴LLMに渡したもの: ペルソナ本文・非公開理由を含まない
        events = "".join(p.read_text(encoding="utf-8") for p in Path(self.tmp.name).glob("*/events.jsonl"))
        hist_text = json.dumps(hist_log, ensure_ascii=False)
        for secret in ("SECRET-REASON", "昼休み", "本を読みたい", "private_reason"):
            self.assertNotIn(secret, events)
            self.assertNotIn(secret, hist_text)
        # 評価用ログには非公開理由が残る
        self.assertIn("SECRET-REASON", json.dumps(tr, ensure_ascii=False))

    def test_invalid_proposal_id_is_retried(self):
        bad = {"decision": "accept", "utterance": "", "selected_object_id": None, "evaluated_proposal_id": "p-made-up",
               "private_reason": ""}
        res, tr, plog, _ = self.run_d([say("このベンチを木へ近づけて", "bench-001"), bad, fb("accept"), FINISH])
        self.assertEqual(res["accept"], 1)
        self.assertEqual(tr[1]["persona_diag"]["attempts"], 2)
        self.assertIn("evaluated_proposal_id", tr[1]["persona_diag"]["errors"][0])

    def test_accept_without_pending_is_invalid(self):
        res, tr, _, _ = self.run_d([fb("accept"), fb("accept"), FINISH])
        self.assertEqual(res["persona_invalid"], 1)          # 2回とも無効 → この手番は失敗、次へ
        self.assertEqual(res["stop_reason"], "finish")       # 失敗後も再開できる

    def test_consecutive_failures_stop(self):
        res, _, _, _ = self.run_d([{"decision": "oops"}] * 6, max_turns=10)
        self.assertEqual(res["stop_reason"], "consecutive_failures")

    def test_max_turns(self):
        res, _, _, _ = self.run_d([say("このベンチを少し右へ", "bench-001"), fb("reject")] * 5, max_turns=3)
        self.assertEqual((res["stop_reason"], res["turns"]), ("max_turns", 3))

    def test_budget_stop(self):
        c = cfg()
        c["api"]["budget_usd_total"] = 0.0
        res, _, _, _ = self.run_d(self.full_script(), c=c)
        self.assertEqual(res["stop_reason"], "budget")

    def test_observation_has_no_unshown_candidates(self):
        res, tr, _, _ = self.run_d(self.full_script())
        obs = [t["observation"] for t in tr if t["observation"].get("pending_proposal")]
        self.assertTrue(obs)
        for o in obs:
            self.assertEqual(set(o["pending_proposal"]), {"proposal_id", "description", "changes"})


if __name__ == "__main__":
    unittest.main()
