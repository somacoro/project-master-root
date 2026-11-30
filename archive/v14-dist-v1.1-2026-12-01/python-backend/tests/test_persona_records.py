"""ペルソナ実験の記録の永続化と指標の分離（偽transport、課金なし）。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT
from tests.test_persona import FINISH, PERSONAS, cfg, fb, say, scripted
from tests.test_reported_issues import raw_scene

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
from dialogue_metrics import burden                            # noqa: E402
from persona_experiment import run_cell                        # noqa: E402
from plaza_backend.interpreter import MockInterpreter          # noqa: E402
from plaza_backend.persona import PersonaAgent                 # noqa: E402

W = {"shade_proximity": 1.0, "central_openness": 0.0}


class Records(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def cell(self, script, learner="explicit_retained_delta", trial=0):
        c = cfg()
        agent = PersonaAgent(c, "P1_shade_reader", PERSONAS["P1_shade_reader"], transport=scripted(script, []), api_key="k")
        return run_cell(c, self.out, MockInterpreter(c), None, agent, raw_scene(), "P1_shade_reader", "L1", "explicit_state",
                        trial, learner, 10, W)

    SCRIPT = [say("木陰が好き"), say("このベンチを木へ近づけて", "bench-001"), fb("accept"),
              say("このベンチをいい感じに配置して", "bench-002"), say("少し右へ動かして", "bench-002"), fb("accept"), FINISH]

    def script(self):
        s = list(self.SCRIPT)
        s[4] = {**s[4], "decision": "revise", "evaluated_proposal_id": "{pid}"}
        return s

    def test_everything_is_persisted(self):
        row, tr, res = self.cell(self.script())
        d = self.out / "sessions" / "P1_shade_reader__L1__explicit_state__t0"
        for f in ("events.jsonl", "committed_scene.json", "initial_scene.json", "config_snapshot.json"):
            self.assertTrue((d / f).exists(), f)
        ev = [json.loads(l) for l in open(d / "events.jsonl", encoding="utf-8")]
        kinds = {e["event_type"] for e in ev}
        self.assertTrue({"interpretation_completed", "evidence_recorded", "candidates_generated", "proposal_presented",
                         "learning_updated", "scene_committed"} <= kinds)
        saved = json.loads((d / "committed_scene.json").read_text(encoding="utf-8"))
        self.assertEqual(len(saved["preference_state"]["learning_inputs"]), 2)
        acc = next(t for t in tr if (t["system"] or {}).get("decision") == "accept")
        self.assertTrue(acc["system"]["learning"]["updated"])
        self.assertEqual(tr[0]["system"]["evidence_recorded"][0]["scope"], "general")
        text = (d / "events.jsonl").read_text(encoding="utf-8") + (d / "committed_scene.json").read_text(encoding="utf-8")
        for secret in ("SECRET-REASON", "昼休み", "Authorization", "sk-"):
            self.assertNotIn(secret, text)

    def test_metrics_are_separate(self):
        row, _, _ = self.cell(self.script())
        self.assertEqual((row["adopted_edits"], row["effective_updates"], row["nonzero_final_weight"]), (2, 1, 1))
        self.assertEqual((row["revise_before_amb"], row["revise_after_amb"], row["amb_outcome"], row["amb_accepted_as_is"]),
                         (0, 1, "accepted", 0))
        self.assertGreater(row["first_amb_state_norm"], 0)
        self.assertGreaterEqual(row["first_amb_gap"], 0)
        self.assertEqual(row["reached_delegation"], 1)
        self.assertAlmostEqual(row["first_amb_abs_u"], row["u_before_amb"] + row["first_amb_improvement"], places=5)
        self.assertLessEqual(row["first_amb_improvement"], row["first_amb_best_improvement"] + 1e-9)
        self.assertAlmostEqual(row["u_before_amb"] + row["delta_u_after_amb"], row["u_star_final"], places=4)

    def test_adopted_without_preference_has_no_update(self):
        row, _, _ = self.cell([say("このベンチを木へ近づけて", "bench-001"), fb("accept"), FINISH])
        self.assertEqual((row["adopted_edits"], row["numeric_updates"], row["nonzero_final_weight"]), (1, 0, 0))
        self.assertEqual(row["learning_inputs"], 1)       # 旧指標だと「学習あり」に数えられていた

    def test_direct_state_updates_without_adoption(self):
        row, _, _ = self.cell([say("木陰が好き"), FINISH], learner="explicit_direct_state")
        self.assertEqual((row["adopted_edits"], row["effective_updates"], row["nonzero_final_weight"]), (0, 1, 1))

    def test_partial_record_survives_crash(self):
        with self.assertRaises(RuntimeError):
            self.cell([say("木陰が好き"), RaisingItem()])
        d = self.out / "sessions" / "P1_shade_reader__L1__explicit_state__t0"
        self.assertIn("evidence_recorded", (d / "events.jsonl").read_text(encoding="utf-8"))

    def test_network_failure_is_technical_stop_with_records(self):
        class Boom:
            def __call__(self, obs):
                raise TimeoutError("read timed out")
        row, tr, res = self.cell([say("木陰が好き"), Boom()])
        self.assertEqual((res["stop_reason"], row["turns"]), ("network", 2))
        self.assertIn("TimeoutError", tr[-1]["persona_diag"]["error"])

    def test_burden_counts_only_ambiguous_episode(self):
        t = [{"turn": 1, "decision": "say", "status": "proposed"}, {"turn": 2, "decision": "revise", "status": "proposed"},
             {"turn": 3, "decision": "accept", "status": "ok", "proposal_id": "a"},
             {"turn": 4, "decision": "say", "status": "proposed"}, {"turn": 5, "decision": "revise", "status": "failed"},
             {"turn": 6, "decision": "reject", "status": "ok"}, {"turn": 7, "decision": "revise", "status": "proposed"}]
        b = burden(t, 4, "b")
        self.assertEqual((b["revise_before_amb"], b["revise_after_amb"], b["fail_after_amb"], b["amb_outcome"]), (1, 1, 1, "rejected"))


class RaisingItem:
    def __call__(self, obs):
        raise RuntimeError("途中で停止")


if __name__ == "__main__":
    unittest.main()
