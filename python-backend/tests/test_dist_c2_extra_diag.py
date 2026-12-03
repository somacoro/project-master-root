"""追加診断（dist-c2-extra-diag-v1）の数値範囲の判定と、偽の通信の保存記録（評価対象外）での実行。実通信なし。"""
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import dist_c2_extra_diag as XD                             # noqa: E402
import dist_failure_diag as FD                              # noqa: E402

RUN = BACKEND_ROOT.parent / "doc" / "research" / "distance_v1" / "fake-check-persona-3"


class Ranges(unittest.TestCase):
    def test_range_forms(self):
        self.assertEqual(XD.ranges("幹から3〜4mくらい離してほしい"), [(3.0, 4.0)])
        self.assertEqual(XD.ranges("木の幹から3〜4メートルくらいの場所"), [(3.0, 4.0)])
        self.assertEqual(XD.ranges("木から2.5～3.5mに"), [(2.5, 3.5)])
        self.assertEqual(XD.ranges("木から6m以上離して"), [])          # 片側の言明は範囲にしない
        self.assertEqual(XD.ranges("5.6mだとまだ遠い"), [])


class Run(unittest.TestCase):
    def test_runs_on_fake_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            FD.main([str(RUN), "--out", tmp])
            s = XD.main([str(RUN), "--diag", tmp])
            self.assertTrue(s["s_rescore_all_match_record"])
            self.assertTrue((Path(tmp) / "extra" / "range_statements.csv").exists())


if __name__ == "__main__":
    unittest.main()
