"""本比較D のランナーの門（未承認・凍結の不一致では実APIを始めない）。API は使わない。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from plaza_backend.config import BACKEND_ROOT

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import d_common as D                                  # noqa: E402
from dialogue_metrics import burden                    # noqa: E402


class Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        files = {str(p.relative_to(D.ROOT)): D.sha(p) for p in D.frozen_files()}
        (t / "freeze.json").write_text(json.dumps({"freeze_id": "test", "files": files, "prompts": D.prompt_hashes()}), encoding="utf-8")
        self.patches = [mock.patch.object(D, "FREEZE", t / "freeze.json"), mock.patch.object(D, "BUDGET", t / "budget.json")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def budget(self, **k):
        D.BUDGET.write_text(json.dumps({"approved_additional_usd": None, "ledger_at_approval_usd": None, "human_checks_done": False, **k}), encoding="utf-8")

    def test_unapproved_budget_refuses(self):
        self.budget()
        with self.assertRaises(SystemExit) as e:
            D.open_run("D1-structured", "x", 1.0)
        self.assertIn("未承認", str(e.exception))

    def test_run_cap_is_required_and_total_cap_is_bound_to_the_approval(self):
        self.budget(approved_additional_usd=0.5, ledger_at_approval_usd=7.4167)
        with self.assertRaises(SystemExit):
            D.open_run("D1-structured", "x", None)
        cfg, info = D.open_run("D1-structured", "x", 100.0)
        self.assertAlmostEqual(cfg["api"]["budget_usd_total"], 7.9167)
        self.assertEqual(cfg["llm"]["prompt_version"], "interp-prompt-v4")
        self.assertEqual((cfg["learner"]["id"], cfg["learner"]["retention_version"]), ("explicit_retained_delta", "scope_v4"))

    def test_persona_text_needs_human_check_only_for_dialogues(self):
        self.budget(approved_additional_usd=0.5, ledger_at_approval_usd=7.4167)
        with self.assertRaises(SystemExit) as e:
            D.open_run("D2", "x", 1.0)
        self.assertIn("人手", str(e.exception))

    def test_any_change_after_freeze_refuses(self):
        self.budget(approved_additional_usd=0.5, ledger_at_approval_usd=7.4167)
        fz = json.loads(D.FREEZE.read_text(encoding="utf-8"))
        fz["files"]["python-backend/plaza_backend/planner.py"] = "0" * 64
        D.FREEZE.write_text(json.dumps(fz), encoding="utf-8")
        with self.assertRaises(SystemExit) as e:
            D.open_run("D1-structured", "x", 1.0)
        self.assertIn("planner.py", str(e.exception))

    def test_eval_layouts_are_the_fixed_ones(self):
        self.assertEqual([l["layout_id"] for l in D.eval_layouts()], ["E1", "E2", "E3", "E4", "E5", "E6"])

    def test_clarification_and_failure_are_counted_apart(self):
        t = [{"turn": 1, "decision": "say", "status": "proposed"}, {"turn": 2, "decision": "revise", "status": "clarification_required"},
             {"turn": 3, "decision": "revise", "status": "failed"}]
        b = burden(t, 1, "p")
        self.assertEqual((b["revise_after_amb"], b["fail_after_amb"], b["clarification_after_amb"]), (2, 2, 1))


if __name__ == "__main__":
    unittest.main()
