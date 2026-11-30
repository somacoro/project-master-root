"""一時的な評価が general として直接方式へ入らないこと・一般的好みを一律に落とさないこと（偽transport、課金なし）。"""
import copy
import json
import tempfile
import unittest

from plaza_backend.config import BACKEND_ROOT, apply_api_profile, load_config
from plaza_backend.llm_interpreter import LLMInterpreter
from plaza_backend.session import SessionService
from plaza_backend.temporality import judge
from tests.test_reported_issues import raw_scene

CFG = load_config()
I = CFG["interpreter"]
DIR, RET = "explicit_direct_state", "explicit_retained_delta"


class Judge(unittest.TestCase):
    def check(self, utt, span, want, flag=False):
        self.assertEqual(judge(utt, span, I, flag)[0], want, (utt, span, judge(utt, span, I, flag)))

    def test_temporary(self):
        for u, s in (("今日は木陰がいい", "木陰がいい"), ("今日は、木陰がいい", "木陰がいい"), ("今日は木陰がいい", "今日は木陰がいい"),
                     ("今日は撮影があるので、木陰がいいです。", "木陰がいいです"), ("今回は日差しが欲しいので、木から離して", "日差しが欲しい"),
                     ("木陰がいいな、今日は。", "木陰がいいな")):
            for flag in (True, False):
                self.check(u, s, "temporary", flag)

    def test_keep(self):
        for u, s in (("普段は木陰が好きだが、今日は撮影のため離して", "木陰が好き"),
                     ("普段は木陰が好きだが今日は撮影のため離して", "木陰が好き"),
                     ("普段は木陰が好きだが、今日は撮影のため離して", "普段は木陰が好きだが"),
                     ("木陰が好きなんだけど、今日は木から離して", "木陰が好き"),
                     ("今日は撮影なので、ふだんは木陰が好きだけど離して", "木陰が好き"),
                     ("今日は撮影なので離してください。木陰が好きです。", "木陰が好き"), ("ふだんは木陰が好き", "ふだんは木陰が好き")):
            for flag in (True, False):
                self.check(u, s, "keep", flag)
        self.check("木陰が好き", "木陰が好き", "keep", False)

    def test_unclear_is_neither_promoted_nor_dropped(self):
        self.check("今日は撮影があるけど、木陰が好き", "木陰が好き", "unclear", True)
        self.check("撮影のときは木陰がいい", "木陰がいい", "unclear", True)       # 標識語なし・解釈器だけが一時的とした
        self.check("今日は普段どおり木陰が好き", "木陰が好き", "unclear", True)


class Session(unittest.TestCase):
    def run_llm(self, utt, response, accept=False, cfg=CFG):
        with tempfile.TemporaryDirectory() as tmp:
            c = apply_api_profile(copy.deepcopy(cfg), "connectivity_luna", run_id="t")

            def tp(url, headers, payload, timeout):
                return {"choices": [{"message": {"content": json.dumps(response, ensure_ascii=False)}}],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
            svc = SessionService(c, tmp, interpreter=LLMInterpreter(c, transport=tp, api_key="k"))
            sid = svc.create_session(raw_scene(), learner_id=DIR)["session_id"]
            r = svc.propose(sid, {"base_scene_revision": 0, "utterance": utt, "selected_ids": ["bench-001"]})
            audit = None
            if accept:
                audit = svc.feedback(sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": "accept"})["shadow_audits"]
            st = svc.state(sid)["preference_state"]
            return st["evidence"], {k: st["learners"][k]["weights"]["shade_proximity"] for k in (DIR, RET)}, audit

    EV = {"feature_id": "shade_proximity", "polarity": 1, "scope": "general"}

    def test_short_span_does_not_enter_direct_state(self):
        for flag in (True, False):            # 解釈器の一時的フラグが落ちても入らない
            ev, w, _ = self.run_llm("今日は木陰がいい", {"edit": None, "evidence": [{**self.EV, "source_span": "木陰がいい"}],
                                                   "temporary_purpose": flag},
                                    cfg=load_config(BACKEND_ROOT / "config" / "frozen" / "config_v9_2026-11-25.json"))
            self.assertEqual((ev[0]["scope"], ev[0]["scope_original"], w[DIR]), ("temporary", "general", 0.0))
            self.assertEqual(ev[0]["temporal_judgement"]["result"], "temporary")

    def test_v10_limits_instead_of_discarding(self):
        for flag in (True, False):
            ev, w, _ = self.run_llm("今日は木陰がいい", {"edit": None, "evidence": [{**self.EV, "source_span": "木陰がいい"}],
                                                   "temporary_purpose": flag})
            self.assertEqual((ev[0]["scope"], ev[0]["scope_original"], w[DIR]), ("uncertain", "general", 0.0))

    def test_v8_rule_missed_it(self):
        v8 = load_config(BACKEND_ROOT / "config" / "frozen" / "config_v8_2026-11-25.json")
        ev, w, _ = self.run_llm("今日は木陰がいい", {"edit": None, "evidence": [{**self.EV, "source_span": "木陰がいい"}],
                                               "temporary_purpose": True}, cfg=v8)
        self.assertEqual((ev[0]["scope"], w[DIR]), ("general", 0.3))      # 修正前の見落としの記録

    def test_general_kept_and_temporary_edit_excluded(self):
        ev, w, audit = self.run_llm(
            "普段は木陰が好きだが、今日は撮影のため離して",
            {"edit": {"action": "retreat", "target_ids": ["bench-001"], "reference_type": "tree"},
             "evidence": [{**self.EV, "source_span": "木陰が好き"}], "temporary_purpose": True}, accept=True)
        self.assertEqual((ev[0]["scope"], ev[0]["status"]), ("general", "active"))
        self.assertAlmostEqual(w[DIR], 0.3)                               # 一般的好みは保持
        self.assertEqual(w[RET], 0.0)
        self.assertTrue(audit[RET]["excluded_temporary"])                 # 操作は一時的として除外（guard ではない）
        self.assertEqual(audit[RET]["contradictions"], [])

    def test_same_direction_temporary_edit(self):
        _, w, audit = self.run_llm(
            "普段は木陰が好きだが、今日は撮影のため木へ近づけて",
            {"edit": {"action": "approach", "target_ids": ["bench-001"], "reference_type": "tree"},
             "evidence": [{**self.EV, "source_span": "木陰が好き"}], "temporary_purpose": True}, accept=True)
        self.assertAlmostEqual(w[DIR], 0.3)
        self.assertEqual(w[RET], 0.0)
        self.assertTrue(audit[RET]["excluded_temporary"])

    def test_unclear_becomes_episode_only(self):
        ev, w, _ = self.run_llm("今日は撮影があるけど、木陰が好き", {"edit": None, "evidence": [{**self.EV, "source_span": "木陰が好き"}],
                                                         "temporary_purpose": True})
        self.assertEqual((ev[0]["scope"], w[DIR]), ("uncertain", 0.0))

    def test_plain_general_is_untouched(self):
        ev, w, _ = self.run_llm("木陰が好き", {"edit": None, "evidence": [{**self.EV, "source_span": "木陰が好き"}]})
        self.assertEqual((ev[0]["scope"], w[DIR]), ("general", 0.3))


if __name__ == "__main__":
    unittest.main()
