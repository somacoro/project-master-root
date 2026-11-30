"""2026-11-19 手動確認で報告された3件の回帰テスト。"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import load_config
from plaza_backend.session import SessionService

EXAMPLE = Path(__file__).resolve().parents[2] / "doc" / "examples" / "scene.example.json"
CFG = load_config()
LEARNERS = ("no_update", "no_separation", "explicit_retained_delta")


def raw_scene():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


class Harness:
    def __init__(self, tmp, learner_id, cfg=CFG, scene=None):
        self.svc = SessionService(cfg, tmp)
        self.sid = self.svc.create_session(scene or raw_scene(), learner_id=learner_id)["session_id"]

    def say(self, text, sel=()):
        rev = self.svc.state(self.sid)["scene"]["scene_revision"]
        return self.svc.propose(self.sid, {"base_scene_revision": rev, "utterance": text, "selected_ids": list(sel)})

    def accept(self, r):
        assert r["status"] == "proposed", r
        return self.svc.feedback(self.sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": "accept"})

    def weights(self, lid):
        return self.svc.state(self.sid)["preference_state"]["learners"][lid]["weights"]

    def features(self):
        return self.svc.state(self.sid)["features"]["values_by_id"]


class Issue2ExplicitRelatedness(unittest.TestCase):
    """明示のみ: 根拠と操作の関連は要求関係で判定し、特徴差分で判定しない。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def h(self):
        return Harness(self.tmp.name, "explicit_retained_delta")

    def test_a_no_evidence_approach_tree_no_update(self):
        h = self.h()
        f0 = h.features()
        a = h.accept(h.say("このベンチを木へ近づけて", ["bench-001"]))
        self.assertGreater(h.features()["shade_proximity"] - f0["shade_proximity"], 0)   # 差分はある
        au = a["learning_audit"]
        self.assertFalse(au["updated"])
        self.assertEqual(au["used_evidence_ids"], [])
        self.assertEqual(au["evidence_decisions"], [])
        self.assertEqual(h.weights("explicit_retained_delta"), {"shade_proximity": 0.0, "central_openness": 0.0})

    def test_b_shade_preference_then_approach_updates_on_accept(self):
        h = self.h()
        h.say("木陰が好き")
        r = h.say("このベンチを木へ近づけて", ["bench-001"])
        self.assertEqual(h.weights("explicit_retained_delta")["shade_proximity"], 0.0)   # プレビューでは不変
        f0 = h.features()
        a = h.accept(r)
        au = a["learning_audit"]
        self.assertTrue(au["updated"])
        self.assertEqual(au["used_evidence_ids"], ["ev001"])
        self.assertEqual(au["relation_id"], "approach:bench->tree")
        d = au["evidence_decisions"][0]
        self.assertEqual(d["decision"], "used")
        self.assertIn("approach:bench->tree", d["reason"])
        df = h.features()["shade_proximity"] - f0["shade_proximity"]
        self.assertAlmostEqual(h.weights("explicit_retained_delta")["shade_proximity"], 0.3 * df)
        self.assertEqual(h.weights("explicit_retained_delta")["central_openness"], 0.0)

    def test_c_shade_preference_then_small_right_or_left_no_update(self):
        for word in ("少し右へ動かして", "少し左へ動かして"):
            with self.subTest(word=word):
                h = self.h()
                h.say("木陰が好き")
                f0 = h.features()
                a = h.accept(h.say(word, ["bench-001"]))
                df = h.features()["shade_proximity"] - f0["shade_proximity"]
                self.assertNotEqual(df, 0.0)            # 偶然の木陰近接度変化がある
                au = a["learning_audit"]
                self.assertFalse(au["updated"])
                self.assertEqual(au["mask"]["shade_proximity"], 0)
                d = au["evidence_decisions"][0]
                # 方向矛盾による除外ではなく「無関連」と判定されていること（Δfの符号に依存しない）
                self.assertEqual(d["decision"], "unrelated")
                self.assertIn("move_direction", d["reason"])
                self.assertEqual(h.weights("explicit_retained_delta")["shade_proximity"], 0.0)

    def test_c2_placement_evaluation_then_unrelated_move_no_update(self):
        from plaza_backend.config import BACKEND_ROOT, load_config
        h = Harness(self.tmp.name + "/v9", "explicit_retained_delta",
                    cfg=load_config(BACKEND_ROOT / "config" / "frozen" / "config_v9_2026-11-25.json"))   # 旧保持規則
        h.say("この配置は木から遠すぎる")
        a = h.accept(h.say("少し左へ動かして", ["bench-001"]))     # 同episode・木陰Δ>0
        self.assertFalse(a["learning_audit"]["updated"])
        self.assertEqual(a["learning_audit"]["evidence_decisions"][0]["decision"], "unrelated")

    def test_stall_to_tree_is_not_shade_related(self):
        h = self.h()
        h.say("木陰が好き")
        a = h.accept(h.say("この露店を木へ近づけて", ["stall-001"]))
        au = a["learning_audit"]
        self.assertEqual(au["relation_id"], "approach:stall->tree")
        self.assertEqual(au["evidence_decisions"][0]["decision"], "unrelated")
        self.assertEqual(au["mask"]["shade_proximity"], 0)

    def test_decisions_are_logged(self):
        h = self.h()
        h.say("木陰が好き")
        h.accept(h.say("少し右へ動かして", ["bench-001"]))
        lines = (Path(self.tmp.name) / h.sid / "events.jsonl").read_text(encoding="utf-8").splitlines()
        ev = [json.loads(l) for l in lines if json.loads(l)["event_type"] == "learning_updated"][0]
        d = ev["audits"]["explicit_retained_delta"]["evidence_decisions"][0]
        self.assertEqual(d["decision"], "unrelated")
        research = h.svc.state(h.sid)["research"]
        self.assertTrue(any("ev001" in l and "unrelated" in l for l in research["audit_lines"]))


class Issue3ActiveVsComparisonWeights(unittest.TestCase):
    """使用中の重みだけが候補選択に使われ、比較用（影）の更新が混入しない。"""

    SCRIPT = [("木陰が好き", ()), ("このベンチを木へ近づけて", ("bench-001",)), ("少し左へ動かして", ("bench-002",)),
              ("このベンチを動かして", ("bench-002",)), ("このベンチを動かして", ("bench-001",))]

    def run_script(self, learner_id, shadow_all):
        cfg = copy.deepcopy(CFG)
        cfg["learner"]["shadow_all"] = shadow_all
        with tempfile.TemporaryDirectory() as tmp:
            h = Harness(tmp, learner_id, cfg)
            picks = []
            for text, sel in self.SCRIPT:
                r = h.say(text, sel)
                if r["status"] != "proposed":
                    continue
                p = r["proposal"]
                picks.append((p["selected"]["label"], p["weights_used"], p["learner_id_used"]))
                h.accept(r)
            st = h.svc.state(h.sid)
            return picks, st

    def test_no_update_active_weights_always_zero_and_shadows_do_not_leak(self):
        with_shadow, st = self.run_script("no_update", True)
        alone, _ = self.run_script("no_update", False)
        # 比較用の学習器は実際に更新されている
        self.assertGreater(abs(st["preference_state"]["learners"]["no_separation"]["weights"]["shade_proximity"]), 0)
        for label, w, lid in with_shadow:
            self.assertEqual(lid, "no_update")
            self.assertTrue(all(v == 0.0 for v in w.values()), w)
        self.assertTrue(all(v["value"] == 0.0 for v in st["research"]["active_weights"]))
        # 比較用の更新があっても無くても、選ばれる候補は同一
        self.assertEqual([p[0] for p in with_shadow], [p[0] for p in alone])

    def test_explicit_uses_only_its_own_weights(self):
        with_shadow, st = self.run_script("explicit_retained_delta", True)
        alone, _ = self.run_script("explicit_retained_delta", False)
        self.assertEqual([p[0] for p in with_shadow], [p[0] for p in alone])
        self.assertEqual([p[1] for p in with_shadow], [p[1] for p in alone])
        final_used = with_shadow[-1][1]
        ns = st["preference_state"]["learners"]["no_separation"]["weights"]
        self.assertNotEqual(final_used, ns)

    def test_research_view_marks_active(self):
        _, st = self.run_script("no_update", True)
        rows = st["research"]["learners"]
        self.assertEqual([r["learner_id"] for r in rows if r["active"]], ["no_update"])


class Issue1ApproachTargetsAndCodes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.h = Harness(self.tmp.name, "explicit_retained_delta")

    def tearDown(self):
        self.tmp.cleanup()

    def test_bench_to_stall_supported(self):
        r = self.h.say("このベンチを露店へ近づけて", ["bench-002"])
        self.assertEqual(r["status"], "proposed", r.get("error"))
        self.assertEqual(r["proposal"]["intent"]["relation_id"], "approach:bench->stall")
        self.assertEqual(r["proposal"]["planner_stats"]["reference_id"], "stall-001")
        self.assertEqual(r["interpretation_notes"], [])

    def test_notation_variant_is_corrected_and_shown(self):
        r = self.h.say("露天へ近付けて", ["bench-001"])
        self.assertEqual(r["status"], "proposed", r.get("error"))
        self.assertEqual(r["proposal"]["intent"]["reference"]["type_id"], "stall")
        self.assertEqual(r["interpretation_notes"], ["表記揺れを補正: 露天→露店", "表記揺れを補正: 近付け→近づけ"])

    def test_stall_to_bench_supported(self):
        r = self.h.say("ベンチへ近づけて", ["stall-001"])
        self.assertEqual(r["status"], "proposed", r.get("error"))
        self.assertEqual(r["proposal"]["intent"]["relation_id"], "approach:stall->bench")

    def test_near_marker_with_move_verb(self):
        r = self.h.say("このベンチを木の近くへ動かして", ["bench-001"])
        self.assertEqual(r["proposal"]["intent"]["relation_id"], "approach:bench->tree")

    def test_distinct_failure_codes(self):
        cases = {
            "噴水へ近づけて": ("failed", "unsupported_reference"),
            "近づけて": ("failed", "reference_missing"),
            "このベンチを持ち上げて": ("failed", "unsupported_operation"),
        }
        for text, (status, code) in cases.items():
            with self.subTest(text=text):
                r = self.h.say(text, ["bench-001"])
                self.assertEqual((r["status"], r["error"]["code"]), (status, code))
                self.assertEqual(self.h.svc.state(self.h.sid)["scene"]["scene_revision"], 0)
        r = self.h.say("露店へ近づけて", [])          # 対象（動かす物）が未指定
        self.assertEqual((r["status"], r["error"]["code"]), ("clarification_required", "target_unresolved"))

    def test_reference_type_absent_from_scene(self):
        scene = raw_scene()
        scene["objects"] = [o for o in scene["objects"] if o["type_id"] != "stall"]
        h = Harness(self.tmp.name, "explicit_retained_delta", scene=scene)
        r = h.say("露店へ近づけて", ["bench-001"])
        self.assertEqual((r["status"], r["error"]["code"]), ("failed", "reference_not_found"))


if __name__ == "__main__":
    unittest.main()
