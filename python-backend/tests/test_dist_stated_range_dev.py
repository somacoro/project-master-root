"""述べられた距離の意味の分類（dist-stated-range-dev-v1、開発用の規則）と、偽の通信の保存記録（評価対象外）での実行。実通信なし。"""
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import dist_failure_diag as FD                              # noqa: E402
import dist_stated_range_dev as SR                          # noqa: E402

RUN = BACKEND_ROOT.parent / "doc" / "research" / "distance_v1" / "fake-check-persona-3"


def one(s):
    out = SR.classify_sentence(s)
    return [(x["meaning"], x["scope"], x["a"], x["b"], x["point"]) for x in out]


class Classify(unittest.TestCase):
    def test_meanings_are_kept_apart(self):
        self.assertEqual(one("木の幹から3〜4mくらいが普段からの好みで、ほかのベンチも同じです。"), [("preferred_band", "general", 3.0, 4.0, "")])
        self.assertEqual(one("今回の展示だけ、もう一つのベンチも含めて木から5〜6m離したいです。"), [("preferred_band", "task", 5.0, 6.0, "")])
        self.assertEqual(one("普段の好みではなく、今回は両方のベンチを木から5〜6mにしてください。"), [("preferred_band", "task", 5.0, 6.0, "")])
        # 「ほかのベンチも」は対象を広げるだけ。「今回の展示だけ」と同じ文なら課題の範囲（C3 で見つけた誤分類）
        self.assertEqual(one("今回の展示だけ、ほかのベンチも木から5〜6mにしたいです。"), [("preferred_band", "task", 5.0, 6.0, "")])
        self.assertEqual(one("このベンチだけ、背もたれが木の根に当たるので、木から3〜4m離してください。"),
                         [("operation_target", "this_object", 3.0, 4.0, "")])
        self.assertEqual(one("まずこのベンチを、木の幹から3〜4メートルくらい離してください。"), [("operation_target", "this_request", 3.0, 4.0, "")])
        self.assertEqual(one("木から3〜4mならどこでもいいです。")[0][:2], ("acceptance_statement", "unknown"))
        self.assertEqual(one("木の幹から3〜4mくらい離れていると落ち着きます。"), [("preferred_band", "unknown", 3.0, 4.0, "")])   # 範囲は言われていない
        self.assertEqual(one("今は木から8.4mも離れているので、近づけてください。")[0][0], "current_distance_description")

    def test_evaluation_relative_and_points(self):
        self.assertEqual(one("5.6mだとまだ遠いので、もう少し近づけてください。"), [("distance_evaluation_numeric", "this_request", "", "", 5.6)])
        self.assertEqual(one("あと1mほど木の方へ寄せてください。"), [("relative_wish", "this_request", "", "", 1.0)])
        self.assertEqual(one("もう少し近づけてください。"), [("relative_wish", "this_request", "", "", "")])
        self.assertEqual(one("木の幹から4mくらいまで近づけてください。"), [("operation_target_point", "this_request", "", "", 4.0)])
        self.assertEqual(one("あと少しだけ木から離して、5m以上にしてください。"), [("operation_target_one_sided", "this_request", "", "", 5.0)])


class Run(unittest.TestCase):
    def test_runs_on_fake_records_and_v0_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            FD.main([str(RUN), "--out", tmp])
            s = SR.main([str(RUN), "--diag", tmp, "--out", tmp + "/srd"])
            n, m = s["V0_matches_record_S"].split("/")
            self.assertEqual(n, m)
            self.assertEqual(s["zero_penalty_in_band_violations"], 0)
            self.assertTrue((Path(tmp) / "srd" / "statements.csv").exists())


if __name__ == "__main__":
    unittest.main()
