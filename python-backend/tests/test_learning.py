"""特徴・解釈・候補選択・学習の単体／結合テスト（09 の T 番号を併記）。"""
import copy
import json
import math
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import load_config, load_catalog
from plaza_backend.features import FeatureRegistry, central_openness, shade_proximity
from plaza_backend.interpreter import MockInterpreter
from plaza_backend.learners import ExplicitRetainedDelta, make_learner, project_l2, replay
from plaza_backend.planner import Planner, PlanError
from plaza_backend.scene import normalize_scene
from plaza_backend.session import SessionService

EXAMPLE = Path(__file__).resolve().parents[2] / "doc" / "examples" / "scene.example.json"
CFG = load_config()


def scene0():
    return normalize_scene(json.loads(EXAMPLE.read_text(encoding="utf-8")), load_catalog(CFG))


def obj(scene, oid):
    return next(o for o in scene["objects"] if o["object_id"] == oid)


def dist(scene, a, b):
    pa, pb = obj(scene, a)["position_m"], obj(scene, b)["position_m"]
    return math.hypot(pa["x"] - pb["x"], pa["z"] - pb["z"])


SHADE = CFG["features"]["definitions"][0]["parameters"]
CENTRAL = CFG["features"]["definitions"][1]["parameters"]


class FeatureTest(unittest.TestCase):
    def test_shade_hand_calculation(self):
        s = scene0()
        # bench-001 d=4 → exp(-1.5²/2), bench-002 d=√104
        e1 = math.exp(-(1.5 ** 2) / 2)
        e2 = math.exp(-((math.sqrt(104) - 2.5) ** 2) / 2)
        v, _ = shade_proximity(s, SHADE)
        self.assertAlmostEqual(v, (e1 + e2) / 2, places=9)
        obj(s, "bench-001")["position_m"]["x"] = 7.5   # d=2.5 → 1.0
        v2, diag = shade_proximity(s, SHADE)
        self.assertAlmostEqual(diag["per_bench"]["bench-001"]["score"], 1.0)
        self.assertGreater(v2, v)

    def test_shade_empty_cases(self):
        s = scene0()
        s["objects"] = [o for o in s["objects"] if o["type_id"] != "tree"]
        self.assertEqual(shade_proximity(s, SHADE), (0.0, {"empty": "no_tree"}))
        s["objects"] = [o for o in s["objects"] if o["type_id"] != "bench"]
        self.assertEqual(shade_proximity(s, SHADE)[0], 0.0)

    def test_central_openness_empty_and_blocked(self):
        s = scene0()
        s["objects"] = []        # T11: 物体0 → 境界だけ。中心(10,5)で半径5 → 1.0
        v, d = central_openness(s, CENTRAL)
        self.assertAlmostEqual(v, 1.0)
        self.assertTrue(math.isfinite(v))
        s2 = scene0()
        v2, _ = central_openness(s2, CENTRAL)
        self.assertLess(v2, 1.0)
        obj(s2, "bench-001")["position_m"]["x"] = 2.0  # 中央から外すと余白が増える
        self.assertGreater(central_openness(s2, CENTRAL)[0], v2)

    def test_registry_snapshot_has_versions(self):
        reg = FeatureRegistry(CFG)
        snap = reg.evaluate(scene0())
        self.assertEqual(snap["feature_set_version"], "partial-shade-central-v1")
        self.assertEqual(set(snap["values_by_id"]), {"shade_proximity", "central_openness"})
        self.assertTrue(all(snap["validity_by_id"].values()))


class InterpreterTest(unittest.TestCase):
    def setUp(self):
        self.it = MockInterpreter(CFG)
        self.s = scene0()

    def run_(self, text, sel=()):
        return self.it.interpret(self.s, text, list(sel))

    def test_general_preference_only(self):
        r = self.run_("木陰が好き")
        self.assertIsNone(r["edit"])
        self.assertEqual([(e["feature_id"], e["polarity"], e["scope"]) for e in r["evidence"]],
                         [("shade_proximity", 1, "general")])

    def test_local_operation_has_no_evidence(self):
        r = self.run_("このベンチを木へ近づけて", ["bench-001"])
        self.assertEqual(r["edit"]["action"], "approach")
        self.assertEqual(r["evidence"], [])

    def test_preference_and_edit_in_one_utterance(self):
        r = self.run_("木陰が好きなので、このベンチを木へ近づけて", ["bench-001"])
        self.assertEqual(r["edit"]["action"], "approach")
        self.assertEqual(len(r["evidence"]), 1)
        self.assertEqual(r["evidence"][0]["source_span"], "木陰が好きな")

    def test_placement_evaluations(self):
        r = self.run_("この配置は木から遠すぎる")
        self.assertEqual((r["evidence"][0]["feature_id"], r["evidence"][0]["polarity"], r["evidence"][0]["scope"]),
                         ("shade_proximity", 1, "current_edit"))
        r = self.run_("この配置は露店が多すぎる")
        self.assertEqual((r["evidence"][0]["feature_id"], r["evidence"][0]["polarity"]), ("activity", -1))
        r = self.run_("この配置は中央が狭い")
        self.assertEqual((r["evidence"][0]["feature_id"], r["evidence"][0]["polarity"]), ("central_openness", 1))

    def test_negative_preference(self):
        r = self.run_("木陰は好きじゃない")
        self.assertEqual(r["evidence"][0]["polarity"], -1)

    def test_ambiguous_target_clarification(self):  # T02
        r = self.run_("ベンチを右へ動かして")
        self.assertEqual(r["status"], "clarification_required")

    def test_unknown_utterance_fails(self):
        self.assertEqual(self.run_("こんにちは")["status"], "failed")


class PlannerTest(unittest.TestCase):
    def setUp(self):
        self.reg = FeatureRegistry(CFG)
        self.planner = Planner(CFG, self.reg)
        self.s = scene0()
        self.it = MockInterpreter(CFG)

    def edit(self, text, sel):
        return self.it.interpret(self.s, text, sel)["edit"]

    def test_t01_approach_tree(self):
        ranked, _, stats = self.planner.plan(self.s, self.edit("このベンチを木へ近づけて", ["bench-001"]),
                                             {"shade_proximity": 0.0, "central_openness": 0.0})
        best = ranked[0]["scene"]
        self.assertLessEqual(dist(best, "bench-001", "tree-001"), dist(self.s, "bench-001", "tree-001") - 1.0 + 1e-6)
        for oid in ("tree-001", "bench-002", "stall-001"):
            self.assertEqual(obj(best, oid), obj(self.s, oid))
        self.assertLessEqual(stats["feasible"], CFG["planner"]["candidate_limit"])     # v12 の generated は調べた位置の数
        # 重み0では最小変更（直線的に1m）
        self.assertAlmostEqual(ranked[0]["moved_m"], 1.0, places=6)

    def test_t13_same_candidates_different_weights(self):
        e = self.edit("このベンチを動かして", ["bench-002"])
        picks = {}
        for name, w in {"none": {"shade_proximity": 0.0, "central_openness": 0.0},
                        "shade": {"shade_proximity": 0.3, "central_openness": 0.0},
                        "central": {"shade_proximity": 0.0, "central_openness": 0.3}}.items():
            ranked, _, _ = self.planner.plan(self.s, e, w)
            picks[name] = ranked[0]
            self.assertEqual(len(ranked), len(self.planner.plan(self.s, e, {"shade_proximity": 0, "central_openness": 0})[0]))
        self.assertEqual(len({p["label"] for p in picks.values()}), 3)
        self.assertLess(dist(picks["shade"]["scene"], "bench-002", "tree-001"),
                        dist(picks["none"]["scene"], "bench-002", "tree-001"))
        self.assertGreater(picks["central"]["features"]["values_by_id"]["central_openness"],
                           picks["none"]["features"]["values_by_id"]["central_openness"])

    def test_t14_instruction_beats_utility(self):
        # 木陰を強く嫌う重みでも「木へ近づけて」の必須条件を満たす案だけが選ばれる
        e = self.edit("このベンチを木へ近づけて", ["bench-001"])
        ranked, _, stats = self.planner.plan(self.s, e, {"shade_proximity": -1.0, "central_openness": 0.0})
        lo, hi = stats["required_d_range_m"]
        for c in ranked:
            self.assertTrue(lo - 1e-6 <= dist(c["scene"], "bench-001", "tree-001") <= hi + 1e-6)

    def test_t12_all_infeasible(self):
        e = {"action": "move_delta", "resolved_target_ids": ["bench-001"], "relation_id": "move_direction",
             "delta_m": {"x": -4.0, "z": 0.0}}
        with self.assertRaises(PlanError) as cm:
            self.planner.plan(self.s, e, {"shade_proximity": 0, "central_openness": 0})
        self.assertEqual(cm.exception.code, "infeasible")

    def test_t15_extra_feature_registry(self):
        cfg = copy.deepcopy(CFG)
        extra = copy.deepcopy(cfg["features"]["definitions"][0])
        extra["feature_id"] = "shade_proximity_wide"
        extra["parameters"]["sigma_m"] = 3.0
        cfg["features"]["definitions"].append(extra)
        cfg["features"]["feature_set_version"] = "test-three"
        reg = FeatureRegistry(cfg)
        w = {k: 0.1 for k in reg.feature_ids}
        ranked, _, _ = Planner(cfg, reg).plan(self.s, self.edit("このベンチを木へ近づけて", ["bench-001"]), w)
        self.assertIn("shade_proximity_wide", ranked[0]["features"]["values_by_id"])
        learner = make_learner("explicit_retained_delta", cfg["learner"])
        new, audit = learner.update(w, {"episode_id": "e1", "proposal_id": "p", "relation_id": "approach:bench->tree",
                                        "delta_f": {k: 0.1 for k in w},
                                        "evidence": [{"evidence_id": "ev1", "seq": 1, "feature_id": "shade_proximity",
                                                      "polarity": 1, "scope": "general", "status": "active",
                                                      "episode_id": "e0"}]})
        self.assertEqual(audit["mask"], {"shade_proximity": 1, "central_openness": 0, "shade_proximity_wide": 0})


class LearnerUnitTest(unittest.TestCase):
    def test_projection_caps_norm(self):
        w, s, n = project_l2({"a": 3.0, "b": 4.0}, 1.0)
        self.assertAlmostEqual(math.hypot(*w.values()), 1.0)
        self.assertAlmostEqual(s, 0.2)
        w2, s2, _ = project_l2({"a": 0.3}, 1.0)
        self.assertEqual((w2, s2), ({"a": 0.3}, 1.0))  # ノルム以下では正規化しない

    def test_projection_shrinks_non_target(self):
        learner = ExplicitRetainedDelta(CFG["learner"])
        w = {"shade_proximity": 0.0, "central_openness": 0.99}
        inp = {"episode_id": "e2", "proposal_id": "p", "relation_id": "approach:bench->tree",
               "delta_f": {"shade_proximity": 1.0, "central_openness": 0.5},
               "evidence": [{"evidence_id": "ev1", "seq": 1, "feature_id": "shade_proximity", "polarity": 1,
                             "scope": "general", "status": "active", "episode_id": "e1"}]}
        new, audit = learner.update(w, inp)
        self.assertEqual(audit["mask"]["central_openness"], 0)
        self.assertEqual(audit["additive_update"]["central_openness"], 0.0)
        self.assertLess(new["central_openness"], 0.99)       # 加算対象外でも射影で縮む
        self.assertLess(audit["projection_scale"], 1.0)


class SessionLearningTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.svc = SessionService(CFG, self.tmp.name)
        self.sid = self.svc.create_session(json.loads(EXAMPLE.read_text(encoding="utf-8")),
                                           learner_id="explicit_retained_delta")["session_id"]

    def tearDown(self):
        self.tmp.cleanup()

    def use_v9(self):
        """旧保持規則（配置評価を一般の重みへ学習）を凍結 v9 で確認する。scope_v3 は tests/test_scope_v3.py。"""
        from plaza_backend.config import BACKEND_ROOT, load_config
        cfg = load_config(BACKEND_ROOT / "config" / "frozen" / "config_v9_2026-11-25.json")
        self.svc = SessionService(cfg, self.tmp.name + "/v9")
        self.sid = self.svc.create_session(json.loads(EXAMPLE.read_text(encoding="utf-8")),
                                           learner_id="explicit_retained_delta")["session_id"]

    def rev(self):
        return self.svc.state(self.sid)["scene"]["scene_revision"]

    def say(self, text, sel=()):
        return self.svc.propose(self.sid, {"base_scene_revision": self.rev(), "utterance": text,
                                           "selected_ids": list(sel)})

    def fb(self, r, decision="accept", rid=None):
        return self.svc.feedback(self.sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": decision,
                                            "request_id": rid})

    def W(self, lid="explicit_retained_delta"):
        return self.svc.state(self.sid)["preference_state"]["learners"][lid]["weights"]

    def zero(self, lid="explicit_retained_delta"):
        return all(v == 0.0 for v in self.W(lid).values())

    def test_t18_preference_only_records(self):
        r = self.say("木陰が好き")
        self.assertEqual(r["status"], "knowledge_recorded")
        self.assertEqual(r["scene_revision"], 0)
        self.assertEqual(self.rev(), 0)
        for lid in ("no_update", "no_separation", "explicit_retained_delta"):
            self.assertTrue(self.zero(lid))
        ev = self.svc.state(self.sid)["preference_state"]["evidence"]
        self.assertEqual([(e["evidence_id"], e["status"]) for e in ev], [("ev001", "active")])

    def test_t19_related_edit_updates_once_with_evidence(self):
        self.say("木陰が好き")
        f0 = self.svc.state(self.sid)["features"]["values_by_id"]
        r = self.say("このベンチを木へ近づけて", ["bench-001"])
        self.assertTrue(self.zero())                     # プレビューでは更新しない
        a = self.fb(r)
        au = a["learning_audit"]
        self.assertEqual(au["used_evidence_ids"], ["ev001"])
        self.assertEqual(au["mask"], {"shade_proximity": 1, "central_openness": 0})
        f1 = self.svc.state(self.sid)["features"]["values_by_id"]
        self.assertAlmostEqual(self.W()["shade_proximity"], 0.3 * (f1["shade_proximity"] - f0["shade_proximity"]))
        self.assertEqual(self.W()["central_openness"], 0.0)  # 付随変化（中央余白も変化）は加算しない
        self.assertNotEqual(f1["central_openness"], f0["central_openness"])
        # 比較方式（同じ採用記録）
        self.assertTrue(self.zero("no_update"))
        self.assertGreater(self.W("no_separation")["central_openness"], 0.0)
        # T07: 二重採用・再送
        w1 = self.W()
        a2 = self.fb(r)
        self.assertTrue(a2["duplicate"])
        self.assertEqual(self.W(), w1)
        self.assertEqual(len(self.svc.state(self.sid)["preference_state"]["learning_inputs"]), 1)

    def test_t09_local_edit_without_related_evidence(self):
        a = self.fb(self.say("このベンチを木へ近づけて", ["bench-001"]))   # 根拠なし
        self.assertFalse(a["learning_audit"]["updated"])
        self.assertTrue(self.zero())
        self.assertGreater(abs(self.W("no_separation")["shade_proximity"]), 0)
        self.say("木陰が好き")
        a = self.fb(self.say("少し右へ動かして", ["bench-002"]))           # 関係が対応しない
        self.assertFalse(a["learning_audit"]["updated"])
        d = a["learning_audit"]["evidence_decisions"][0]
        self.assertEqual((d["evidence_id"], d["decision"]), ("ev001", "unrelated"))
        self.assertIn("move_direction", d["reason"])
        self.assertTrue(self.zero())

    def test_t05_reject_and_failure_do_not_update(self):
        self.say("木陰が好き")
        r = self.say("このベンチを木へ近づけて", ["bench-001"])
        self.fb(r, "reject")
        self.assertTrue(self.zero())
        self.assertEqual(self.rev(), 0)
        f = self.svc.propose(self.sid, {"base_scene_revision": 0, "selected_ids": ["bench-001"],
                                        "intent": {"action": "move", "resolved_target_ids": ["bench-001"],
                                                   "delta_m": {"x": -4, "z": 0}}})
        self.assertEqual(f["status"], "failed")
        self.assertTrue(self.zero())
        # 一般的好みは却下・失敗後も有効で、次の関連採用で使われる
        a = self.fb(self.say("このベンチを木へ近づけて", ["bench-001"]))
        self.assertEqual(a["learning_audit"]["used_evidence_ids"], ["ev001"])

    def test_t20_placement_evaluation_scope(self):
        self.use_v9()
        r0 = self.say("この配置は木から遠すぎる")
        self.assertEqual(r0["status"], "knowledge_recorded")
        self.assertTrue(self.zero())
        a = self.fb(self.say("このベンチを木へ近づけて", ["bench-001"]))
        self.assertEqual(a["learning_audit"]["used_evidence_ids"], ["ev001"])
        w1 = self.W()
        self.assertGreater(w1["shade_proximity"], 0)
        ev = self.svc.state(self.sid)["preference_state"]["evidence"][0]
        self.assertEqual(ev["status"], "expired")          # episodeを越えて使わない
        a2 = self.fb(self.say("このベンチを木へ近づけて", ["bench-002"]))
        self.assertFalse(a2["learning_audit"]["updated"])
        self.assertEqual(self.W(), w1)

    def test_t20_evaluation_expires_on_reject(self):
        self.say("この配置は木から遠すぎる")
        self.fb(self.say("このベンチを木へ近づけて", ["bench-001"]), "reject")
        a = self.fb(self.say("このベンチを木へ近づけて", ["bench-001"]))
        self.assertFalse(a["learning_audit"]["updated"])

    def test_unsupported_feature_evidence_is_kept_not_used(self):
        self.use_v9()
        r = self.say("この配置は露店が多すぎる")
        self.assertEqual(r["status"], "knowledge_recorded")
        a = self.fb(self.say("このベンチを動かして", ["bench-001"]))
        self.assertFalse(a["learning_audit"]["updated"])
        self.assertEqual(a["learning_audit"]["evidence_decisions"][0]["decision"], "unsupported_feature")

    def test_t21_corrections_count_once(self):
        self.say("木陰が好き")
        self.say("少し木へ近づけて", ["bench-001"])
        r2 = self.say("このベンチを木へ近づけて", ["bench-001"])        # 同episode内の訂正
        self.assertIsNotNone(r2["proposal"]["correction_of"])
        a = self.fb(r2)
        st = self.svc.state(self.sid)["preference_state"]
        self.assertEqual(len(st["learning_inputs"]), 1)
        self.assertEqual(st["learning_inputs"][0]["correction_count"], 1)
        self.assertEqual(a["learning_audit"]["used_evidence_ids"], ["ev001"])

    def test_t22_direction_guard(self):
        self.say("木陰は好きじゃない")
        a = self.fb(self.say("このベンチを木へ近づけて", ["bench-001"]))
        au = a["learning_audit"]
        self.assertEqual(au["contradictions"][0]["action"], "excluded_by_direction_guard")
        self.assertTrue(self.zero())
        self.assertGreater(self.W("no_separation")["shade_proximity"], 0)

    def test_t25_newest_general_evidence_replaces(self):
        self.say("木陰が好き")
        self.say("やっぱり木陰は嫌い")
        ev = self.svc.state(self.sid)["preference_state"]["evidence"]
        self.assertEqual([e["status"] for e in ev], ["superseded", "active"])
        a = self.fb(self.say("このベンチを木へ近づけて", ["bench-001"]))
        self.assertEqual(a["learning_audit"]["contradictions"][0]["evidence_id"], "ev002")
        self.assertTrue(self.zero())

    def test_learned_weight_changes_followup_proposal(self):
        # 学習なしの同一シナリオと比較: 曖昧な「動かして」の提案が木陰側へ変わる
        other = SessionService(CFG, self.tmp.name)
        sid0 = other.create_session(json.loads(EXAMPLE.read_text(encoding="utf-8")), learner_id="no_update")["session_id"]
        picks = {}
        for svc, sid in ((self.svc, self.sid), (other, sid0)):
            def say(t, sel=(), svc=svc, sid=sid):
                rev = svc.state(sid)["scene"]["scene_revision"]
                return svc.propose(sid, {"base_scene_revision": rev, "utterance": t, "selected_ids": list(sel)})
            say("木陰が好き")
            r = say("このベンチを木へ近づけて", ["bench-001"])
            svc.feedback(sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": "accept"})
            r = say("このベンチを動かして", ["bench-002"])
            picks[svc.state(sid)["preference_state"]["active_learner_id"]] = r["proposal"]
        exp, none = picks["explicit_retained_delta"], picks["no_update"]
        self.assertLess(dist(exp["scene"], "bench-002", "tree-001"), dist(none["scene"], "bench-002", "tree-001"))
        self.assertGreater(exp["selected"]["features"]["shade_proximity"], none["selected"]["features"]["shade_proximity"])
        self.assertGreater(exp["weights_used"]["shade_proximity"], 0)
        self.assertEqual(none["weights_used"]["shade_proximity"], 0)

    def test_placement_evaluation_needs_related_operation(self):
        self.use_v9()
        # 修正前は「同episodeなら関連」としていたため、行き先未指定の移動でも中央余白を学習していた
        self.say("この配置は中央が狭い")
        a = self.fb(self.say("このベンチを動かして", ["bench-001"]))
        au = a["learning_audit"]
        self.assertFalse(au["updated"])
        self.assertEqual(au["evidence_decisions"][0]["decision"], "unrelated")
        self.assertTrue(self.zero())

    def test_t24_replay_matches_live_shadows(self):
        self.say("木陰が好き")
        self.fb(self.say("このベンチを木へ近づけて", ["bench-001"]))
        self.say("この配置は中央が狭い")
        self.fb(self.say("このベンチを動かして", ["bench-002"]))
        self.fb(self.say("少し右へ", ["bench-002"]))
        st = self.svc.state(self.sid)["preference_state"]
        out = replay(st["learning_inputs"], list(self.W()), st["learner_settings"])
        for lid, rec in out.items():
            for k, v in rec["weights"].items():
                self.assertAlmostEqual(v, st["learners"][lid]["weights"][k], places=12)
        self.assertEqual(len(out["explicit_retained_delta"]["trace"]), 3)

    def test_persistence_restores_weights_and_evidence(self):
        self.say("木陰が好き")
        self.fb(self.say("このベンチを木へ近づけて", ["bench-001"]))
        st = self.svc.state(self.sid)["preference_state"]
        svc2 = SessionService(CFG, self.tmp.name)
        st2 = svc2.state(self.sid)["preference_state"]
        self.assertEqual(st2["learners"], st["learners"])
        self.assertEqual(st2["evidence"], st["evidence"])


if __name__ == "__main__":
    unittest.main()
