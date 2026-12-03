"""人実験 v2 のログ集計（human-study-summary-v1）が、保存済みの偽の通信の記録（評価対象外）で動き、課題ごとに分けられること。実通信なし。"""
import sys
import unittest

from plaza_backend.config import BACKEND_ROOT

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import human_study_summary as H                             # noqa: E402

RUN = BACKEND_ROOT.parent / "doc" / "research" / "distance_v1" / "fake-check-persona-3" / "sessions"


class Summary(unittest.TestCase):
    def test_tasks_split_and_delegation_found(self):
        rows = H.task_rows(RUN / "R1__sim-303-0__distance_S__t0")
        self.assertEqual([r["task"] for r in rows], ["t001", "t002"])
        self.assertEqual(rows[0]["participant_id"], "R1")
        self.assertTrue(all(r["delegation_found"] == 1 for r in rows))
        self.assertIn("first_delegation_accepted_as_is", rows[1])
        self.assertNotIn("in_interval", rows[0])                     # 人には真の区間が無い


if __name__ == "__main__":
    unittest.main()
