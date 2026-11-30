"""P3 型の距離指標（U* と符号が逆になる場合を確認）。"""
import copy
import sys
import unittest

from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.features import FeatureRegistry
from plaza_backend.scene import normalize_scene
from plaza_backend.config import load_catalog
from tests.test_reported_issues import raw_scene

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
from p3_metric import final_summary, proposal_distance_change        # noqa: E402


class P3(unittest.TestCase):
    def test_distance_is_monotone_where_feature_is_not(self):
        cfg = load_config()
        reg = FeatureRegistry(cfg)
        a = normalize_scene(raw_scene(), load_catalog(cfg))
        tree = next(o for o in a["objects"] if o["object_id"] == "tree-001")["position_m"]

        def at(d):
            s = copy.deepcopy(a)
            b = next(o for o in s["objects"] if o["object_id"] == "bench-001")["position_m"]
            b["x"], b["z"] = tree["x"] + d, tree["z"]
            return s
        f = lambda s: reg.evaluate(s)["values_by_id"]["shade_proximity"]
        s25, s10, s60, s90 = at(2.5), at(1.0), at(6.0), at(9.0)
        self.assertLess(f(s10), f(s25))                                        # 近づいても −重みでは「改善」
        self.assertLess(proposal_distance_change(s25, s10, "bench-001"), 0)    # 距離指標では悪化
        self.assertAlmostEqual(f(s60), f(s90), places=2)                       # 遠方で飽和
        self.assertGreater(proposal_distance_change(s60, s90, "bench-001"), 2.9)
        self.assertEqual(final_summary(s60, s25)["benches_closer"], 1)


if __name__ == "__main__":
    unittest.main()
