"""抽出・保持範囲の確認ランナーと今回予算の上限（偽transport、課金なし）。"""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from plaza_backend.config import BACKEND_ROOT, apply_api_profile, load_config
from plaza_backend.llm_interpreter import LLMInterpreter

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import budget_guard                         # noqa: E402
import interp_dev_replay as R               # noqa: E402
import scope_eval as E                      # noqa: E402
from extraction_scoring import scope_result  # noqa: E402


class ScopeEval(unittest.TestCase):
    def test_scope_results(self):
        for lab, got, want in (("general", "general", "ok"), ("general", "task_policy", "under_general"), ("task_policy", "task_policy", "ok"),
                               ("task_policy", "general", "over_general"), ("task_policy", "uncertain", "ok_limited"),
                               ("uncertain", "current_edit", "ok"), ("current_edit", "task_policy", "over_task"),
                               ("uncertain", "general", "over_general"), ("either", "general", "unjudged"),
                               ("not_general", "task_policy", "ok"), ("not_general", "general", "over_general")):
            self.assertEqual(scope_result(lab, got), want, (lab, got))

    def test_items_run_and_summarize(self):
        its = E.items("synthetic")
        self.assertEqual(len(its), 10)
        c = apply_api_profile(load_config(), "connectivity_luna", run_id="t")
        c["llm"]["prompt_version"] = "interp-prompt-v4"
        answers = []
        for lab, *_ in its:
            exp = json.loads(lab["expected_json"])
            answers.append({"edit": None, "clarification": None if exp or lab["retractions"] else "?",
                            "evidence": [{"feature_id": e["feature_id"], "polarity": e["polarity"], "source_span": e["span"],
                                          "scope": e["retention"]} for e in exp if e["extract"] == "required"],
                            "edit_exception": lab["edit_exception"] == "1",
                            "retractions": [{"feature_id": x["feature_id"], "scope": "unknown", "source_span": lab["utterance"][:4]}
                                            for x in lab["retractions"]]})
        it = iter(answers)
        tp = lambda u, h, p, t: {"choices": [{"message": {"content": json.dumps(next(it), ensure_ascii=False)}}],
                                 "usage": {"prompt_tokens": 1, "completion_tokens": 1}}
        rows = []
        R.run(its, LLMInterpreter(c, transport=tp, api_key="k"), rows.append, c["interpreter"])
        s = E.summarize(rows, {i[0]["item_id"]: i[0] for i in its}, "interp-prompt-v4")
        self.assertEqual((s["required"]["kept"], s["required"]["not_emitted"], s["extra"]), (5, 0, {}))
        self.assertEqual(s["retractions"], {"一致": 1})
        self.assertEqual(set(s["scope"]), {"ok"})
        self.assertEqual(s["exception_vs_draft"], {"label=1,flag=1": 2, "label=0,flag=0": 8})

    def test_dev_subset_and_unseen_hash(self):
        self.assertEqual(len(E.items("dev")), 31)
        d = json.loads(E.FILES["unseen"].read_text(encoding="utf-8"))
        self.assertEqual(hashlib.sha256(json.dumps(d["items"], ensure_ascii=False, sort_keys=True).encode()).hexdigest(), d["sha256"])
        v1 = json.loads((E.FILES["unseen"].parent / "extraction_unseen_v1.json").read_text(encoding="utf-8"))
        self.assertEqual([x["utterance"] for x in v1["items"]], [x["utterance"] for x in d["items"]][:40])

    def test_budget_guard_takes_the_smallest(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = Path(tmp) / "b.json"
            b.write_text(json.dumps({"absolute_cap_usd": 0.05}))
            c = apply_api_profile(load_config(), "connectivity_luna", run_id="t")
            led = Path(tmp) / "l.jsonl"
            led.write_text(json.dumps({"cost_usd": 0.01, "cost_reserved_usd": 0.02, "status": "error"}) + "\n")
            with mock.patch.object(budget_guard, "FILE", b), mock.patch.object(budget_guard, "ledger_path", lambda c: str(led)):
                self.assertAlmostEqual(budget_guard.apply(c, 1.0)["effective_total_cap_usd"], 0.05)      # 今回の絶対上限
                self.assertAlmostEqual(c["api"]["budget_usd_total"], 0.05)
                self.assertAlmostEqual(budget_guard.apply(c, 0.01)["effective_total_cap_usd"], 0.04)     # 使用済み（予備含む）＋run上限


if __name__ == "__main__":
    unittest.main()
