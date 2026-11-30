"""離す操作・好み変更の解釈・中央を空けて・比較実験ランナーのテスト。"""
import json
import tempfile
import unittest
from pathlib import Path

from tests.test_reported_issues import Harness, raw_scene, CFG
from plaza_backend import experiment
from plaza_backend.config import BACKEND_ROOT, load_config


class RetreatAndPreferenceChange(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.h = Harness(self.tmp.name, "explicit_retained_delta")

    def tearDown(self):
        self.tmp.cleanup()

    def test_preference_change_statement_is_negative(self):
        r = self.h.say("やっぱり木から離れて座る方が好き")
        self.assertEqual(r["status"], "knowledge_recorded")
        ev = r["evidence_recorded"][0]
        self.assertEqual((ev["feature_id"], ev["polarity"], ev["scope"]), ("shade_proximity", -1, "general"))
        self.assertEqual(ev["matched"]["inverting_phrase"], "離れ")

    def test_retreat_increases_distance(self):
        r = self.h.say("このベンチを木から離して", ["bench-001"])
        self.assertEqual(r["proposal"]["intent"]["relation_id"], "retreat:bench->tree")
        st = r["proposal"]["planner_stats"]
        self.assertGreaterEqual(st["required_d_range_m"][0], st["d_old_m"] + 1.0 - 1e-9)

    def test_temporary_retreat_with_guard_keeps_weight(self):
        self.h.say("木陰が好き")
        self.h.accept(self.h.say("このベンチを木へ近づけて", ["bench-001"]))
        w1 = self.h.weights("explicit_retained_delta")["shade_proximity"]
        a = self.h.accept(self.h.say("このベンチを木から離して", ["bench-001"]))
        self.assertEqual(a["learning_audit"]["contradictions"][0]["action"], "excluded_by_direction_guard")
        self.assertEqual(self.h.weights("explicit_retained_delta")["shade_proximity"], w1)

    def test_stated_change_then_retreat_decreases(self):
        self.h.say("木陰が好き")
        self.h.accept(self.h.say("このベンチを木へ近づけて", ["bench-001"]))
        w1 = self.h.weights("explicit_retained_delta")["shade_proximity"]
        self.h.say("やっぱり木から離れて座る方が好き")
        a = self.h.accept(self.h.say("このベンチを木から離して", ["bench-001"]))
        self.assertEqual(a["learning_audit"]["used_evidence_ids"], ["ev002"])
        self.assertLess(self.h.weights("explicit_retained_delta")["shade_proximity"], w1)

    def test_uninterpreted_qualifier_is_reported_not_handled(self):
        # 凍結 v7 の挙動（v8 では一時的目的として扱う: tests/test_state_formation.py）
        h = Harness(self.tmp.name, "explicit_retained_delta",
                    cfg=load_config(BACKEND_ROOT / "config" / "frozen" / "config_v7_2026-11-21.json"))
        r = h.say("今日は一時的に木から離して", ["bench-001"])
        self.assertEqual(r["status"], "proposed")
        self.assertTrue(any("未解釈の語: 「一時的」" in n for n in r["interpretation_notes"]))


class ClearCenter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.h = Harness(self.tmp.name, "explicit_retained_delta")

    def tearDown(self):
        self.tmp.cleanup()

    def test_achievement_is_region_based(self):
        r = self.h.say("このベンチで中央を空けて", ["bench-001"])
        p = r["proposal"]
        self.assertEqual(p["intent"]["relation_id"], "clear_center:bench")
        o = next(o for o in p["scene"]["objects"] if o["object_id"] == "bench-001")
        x, z = o["position_m"]["x"], o["position_m"]["z"]
        # footprint(2×0.8) が x[5,15]×z[2.5,7.5] と重ならない
        self.assertTrue(x + 1.0 <= 5 or x - 1.0 >= 15 or z + 0.4 <= 2.5 or z - 0.4 >= 7.5)

    def test_already_outside_is_reported(self):
        scene = raw_scene()
        next(o for o in scene["objects"] if o["object_id"] == "stall-001")["position_m"]["x"] = 18.0
        h = Harness(self.tmp.name, "explicit_retained_delta", scene=scene)
        r = h.say("この露店で中央を空けて", ["stall-001"])
        self.assertEqual((r["status"], r["error"]["code"]), ("failed", "already_satisfied"))

    def test_central_preference_learned_on_related_edit(self):
        self.h.say("中央の余白が好き")
        a = self.h.accept(self.h.say("このベンチで中央を空けて", ["bench-001"]))
        au = a["learning_audit"]
        self.assertEqual(au["used_evidence_ids"], ["ev001"])
        self.assertEqual(au["mask"], {"shade_proximity": 0, "central_openness": 1})
        self.assertGreater(self.h.weights("explicit_retained_delta")["central_openness"], 0)

    def test_center_preference_not_linked_by_direction(self):
        # 中央から外れる方向へ動いても、要求関係が clear_center でなければ関連付けない
        self.h.say("中央の余白が好き")
        a = self.h.accept(self.h.say("少し左へ動かして", ["bench-001"]))
        self.assertEqual(a["learning_audit"]["evidence_decisions"][0]["decision"], "unrelated")


class ExperimentRunner(unittest.TestCase):
    def test_runner_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = experiment.run(tmp)
            out = Path(tmp)
            for f in ("steps.csv", "learning_trace.csv", "summary.csv", "meta.json", "weights_L1_example.svg"):
                self.assertTrue((out / f).exists(), f)
            byk = {(r["layout"], r["scenario"], r["variant"], r["ideal_sign"]): r for r in rows}
            # 既定(guard on)と別設定(guard off)の差: L1 S4 一時的に離す
            self.assertEqual(byk[("L1_example", "S4", "explicit_retained_delta", "+")]["judgement"], "一致")
            self.assertEqual(byk[("L1_example", "S4", "explicit_guard_off", "+")]["judgement"], "未学習(0)")
            # 非単調性: L2 で好み変更を明言して離すと guard off は逆向きに学習
            self.assertEqual(byk[("L2_near", "S6", "explicit_guard_off", "-")]["judgement"], "逆向き")
            # 学習できない例が含まれる
            self.assertEqual(byk[("L1_example", "S3", "explicit_retained_delta", "+")]["judgement"], "未学習(0)")


if __name__ == "__main__":
    unittest.main()
