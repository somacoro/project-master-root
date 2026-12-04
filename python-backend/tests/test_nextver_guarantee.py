"""保証付き介入の診断（nextver-guarantee-v2）の定義の回帰確認。① 絶対保証と ② A に対する相対改善を区別する。"""
import sys
import unittest

from plaza_backend.config import BACKEND_ROOT

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import nextver_guarantee as G       # noqa: E402

S = lambda *t: [{"evaluation": e, "distance_m": d} for e, d in t]


class Relative(unittest.TestCase):
    def test_relative_improvement_possible_even_if_A_satisfies_constraints(self):
        # acceptable@3m、A=2.5m（制約を満たす）、候補 2.9m → 全整合区間で非悪化、一部で改善（② は成り立つ）
        self.assertEqual(G.relative_improvement(S(("acceptable", 3.0)), 2.5, 2.9), (True, True))
        self.assertEqual(G.relative_improvement(S(("acceptable", 3.0)), 2.5, 3.1)[0], False)    # 受容点を越えると悪化しうる
        self.assertEqual(G.absolute_guarantee(S(("acceptable", 3.0)))[0], (3.0, 3.0))          # 絶対保証は受容点だけ

    def test_one_sided_or_none_with_consistent_A_has_no_relative_improvement(self):
        self.assertFalse(G.relative_improvement(S(("too_far", 4.0)), 3.0, 2.5)[0])              # [3,3] も整合 → 2.5 はそこで悪化
        self.assertFalse(G.relative_improvement([], 3.0, 2.5)[0])

    def test_example_from_spec(self):
        self.assertEqual(G.relative_improvement(S(("too_far", 4.0)), 5.0, 3.5), (True, True))   # A が制約に反する場合


if __name__ == "__main__":
    unittest.main()
