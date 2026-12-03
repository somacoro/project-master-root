"""実API 記録用の失敗診断（dist-failure-diag-v1）を、保存済みの偽の通信の記録（評価対象外）で動かす。実通信なし。"""
import sys
import unittest

from plaza_backend.config import BACKEND_ROOT

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import dist_failure_diag as FD                              # noqa: E402

RUN = BACKEND_ROOT.parent / "doc" / "research" / "distance_v1" / "fake-check-persona-3"


class Diag(unittest.TestCase):
    def test_every_scheduled_opportunity_gets_a_stage(self):
        ops, opp, utt, status = FD.analyze([RUN])
        self.assertEqual(len(opp), len(ops))
        self.assertTrue(all(r.get("stage") for r in opp))
        self.assertTrue(all(r["stage"] == "x_undefined_interval" for r in opp if r["group"] == "undefined_interval" and r["outcome"] == "ok"))
        cats = {u["category"] for u in utt}
        self.assertTrue(cats <= {"explicit_distance_eval", "explicit_distance_eval_unextracted", "confirmation_answer", "confirmation_reply_unparsed",
                                 "spontaneous_preference", "delegation", "instruction", "correction"})


if __name__ == "__main__":
    unittest.main()
