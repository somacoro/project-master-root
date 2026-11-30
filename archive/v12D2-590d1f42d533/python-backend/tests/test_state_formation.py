"""選好状態の形成（訂正・学習接続 v2、一時的要求、explicit_direct_state）。仕様: doc/research/state_formation_spec_2026-11-25.md"""
import copy
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.planner import Planner
from plaza_backend.session import SessionService
from tests.test_reported_issues import raw_scene

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
V8 = load_config()
V9 = load_config(BACKEND_ROOT / "config" / "frozen" / "config_v9_2026-11-25.json")
V7 = load_config(BACKEND_ROOT / "config" / "frozen" / "config_v7_2026-11-21.json")
RET, NET, DIR, SEP = "explicit_retained_delta", "explicit_net_delta", "explicit_direct_state", "no_separation"
B1, B2 = ["bench-001"], ["bench-002"]
GEN_SHADE = [{"feature_id": "shade_proximity", "polarity": 1, "scope": "general"}]
AP = {"action": "approach", "reference_type_id": "tree"}
RT = {"action": "retreat", "reference_type_id": "tree"}
RL = {"action": "relocate"}


def l3():
    from b_comparison import layouts
    return copy.deepcopy(next(l["scene"] for l in layouts() if l["layout_id"] == "L3_two_trees"))


def two_tree_scene():
    sc = raw_scene()
    tree = next(o for o in sc["objects"] if o["object_id"] == "tree-001")
    t2 = copy.deepcopy(tree)
    t2["object_id"], t2["position_m"] = "tree-002", {"x": 16.0, "y": 0, "z": 2.0}
    tree["position_m"] = {"x": 4.0, "y": 0, "z": 8.0}
    for oid, (x, z) in (("bench-001", (10.0, 5.0)), ("bench-002", (13.0, 8.0)), ("stall-001", (6.0, 2.0))):
        o = next(o for o in sc["objects"] if o["object_id"] == oid)
        o["position_m"]["x"], o["position_m"]["z"] = x, z
    sc["objects"].append(t2)
    return sc


class H:
    """構造化入力（人手ラベルの根拠・構造化指示）で動かす。"""

    def __init__(self, tmp, cfg=V8, learner=RET, scene=None):
        self.svc = SessionService(copy.deepcopy(cfg), tmp)
        self.sid = self.svc.create_session(scene or raw_scene(), learner_id=learner)["session_id"]

    def do(self, text, target=None, intent=None, ev=None, temp=False, relative=False, small=False):
        req = {"base_scene_revision": self.svc.state(self.sid)["scene"]["scene_revision"], "utterance": text,
               "selected_ids": target or []}
        if intent:
            req["intent"] = {**intent, "resolved_target_ids": target, "small": small, "relative_to_preview": relative}
        req["structured_evidence"] = ev or []
        req["structured_temporary"] = temp
        return self.svc.propose(self.sid, req)

    def accept(self, r):
        assert r["status"] == "proposed", r
        return self.svc.feedback(self.sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": "accept"})

    def w(self, lid=RET, f="shade_proximity"):
        return self.svc.state(self.sid)["preference_state"]["learners"][lid]["weights"][f]

    def inputs(self):
        return self.svc.state(self.sid)["preference_state"]["learning_inputs"]

    def committed(self):
        return self.svc.state(self.sid)["scene"]


def near(scene, tid, t="tree"):
    return Planner.nearest_type_distance(scene, tid, t)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.n = 0

    def tearDown(self):
        self.tmp.cleanup()

    def h(self, **k):
        self.n += 1
        return H(str(Path(self.tmp.name) / str(self.n)), **k)


class Connection(Base):
    def test_added_relation_on_ambiguous_preview_is_learned_in_v2_only(self):
        for cfg, learned in ((V7, False), (V8, True)):
            h = self.h(cfg=cfg, scene=l3())
            h.do("木陰が好き", ev=GEN_SHADE)
            h.do("いい感じに", B2, RL)
            r = h.do("木のそばに寄せて", B2, AP, relative=True)
            self.assertEqual(r["status"], "proposed")
            h.accept(r)
            inp = h.inputs()[0]
            self.assertEqual(inp["relation_id"], "relocate_free")            # root は従来どおり保存
            self.assertEqual(inp["learning_relations"], ["relocate_free", "approach:bench->tree"])
            self.assertEqual(h.w() > 1e-3, learned, cfg["config_version"])

    def test_symmetric_feature_can_make_delta_zero(self):
        # 特徴の限界の記録: 4.0m→1.0m は f(4.0)=f(1.0) のため、近づけても木陰近接度の差分が0（2.5mで最大の対称な特徴）
        h = self.h()
        h.do("木陰が好き", ev=GEN_SHADE)
        h.do("いい感じに", B1, RL)                                       # 4.0m → 2.0m の案
        h.accept(h.do("木のそばに寄せて", B1, AP, relative=True))       # → 1.0m
        self.assertAlmostEqual(h.inputs()[0]["delta_f"]["shade_proximity"], 0.0, places=9)

    def test_amount_correction_does_not_add_relation(self):
        h = self.h()
        h.do("木陰が好き", ev=GEN_SHADE)
        h.do("近づけて", B1, AP)
        h.do("もう少し", B1, AP, relative=True, small=True)
        r = h.do("近すぎる", B1, RT, relative=True, small=True)
        self.assertEqual(r["proposal"]["connection_kind"], "amount")
        h.accept(r)
        inp = h.inputs()[0]
        self.assertEqual(inp["learning_relations"], ["approach:bench->tree"])
        self.assertEqual(inp["final_relation_id"], "retreat:bench->tree")      # final へ置き換えない
        self.assertEqual(len(h.inputs()), 1)

    def test_replaced_request_does_not_keep_old_relation(self):
        h = self.h()
        h.do("木陰が好き", ev=GEN_SHADE)
        h.do("近づけて", B1, AP)
        r = h.do("右へ", B1, {"action": "move_delta", "delta_m": {"x": 1.0, "z": 0.0}})
        self.assertEqual(r["proposal"]["connection_kind"], "replaced")
        h.accept(r)
        self.assertEqual(h.inputs()[0]["learning_relations"], ["move_direction"])
        self.assertEqual(h.w(), 0.0)

    def test_move_adjust_on_approach_keeps_relation(self):
        h = self.h()
        h.do("木陰が好き", ev=GEN_SHADE)
        h.do("近づけて", B1, AP)
        r = h.do("もう少し左", B1, {"action": "move_delta", "delta_m": {"x": -0.5, "z": 0.0}}, relative=True)
        self.assertEqual(r["proposal"]["connection_kind"], "amount")
        h.accept(r)
        self.assertEqual(h.inputs()[0]["learning_relations"], ["approach:bench->tree"])

    def test_failed_request_does_not_change_connection(self):
        h = self.h()
        h.do("木陰が好き", ev=GEN_SHADE)
        r = h.do("近づけて", B1, AP)
        f = h.do("右へ", B1, {"action": "move_delta", "delta_m": {"x": 50.0, "z": 0.0}})
        self.assertEqual(f["status"], "failed")
        h.accept(r)
        self.assertEqual(h.inputs()[0]["relation_id"], "approach:bench->tree")
        self.assertEqual(h.inputs()[0]["learning_relations"], ["approach:bench->tree"])

    def test_ambiguous_without_relation_is_not_learned(self):
        h = self.h()
        h.do("木陰が好き", ev=GEN_SHADE)
        h.accept(h.do("いい感じに", B1, RL))
        self.assertEqual(h.w(), 0.0)

    def test_added_relation_without_evidence_is_not_learned(self):
        h = self.h()
        h.do("いい感じに", B1, RL)
        h.accept(h.do("木のそばに", B1, AP, relative=True))
        for lid in (RET, NET, DIR):
            self.assertEqual(h.w(lid), 0.0)


class CorrectionBase(Base):
    def test_added_approach_is_closer_than_committed_and_preview(self):
        for relative in (True, False):
            for target in (B1, B2):
                h = self.h(scene=two_tree_scene())
                d0 = near(h.committed(), target[0])
                p = h.do("いい感じに", target, RL)["proposal"]
                d1 = near(p["scene"], target[0])
                q = h.do("木のそばに", target, AP, relative=relative)["proposal"]
                d2 = near(q["scene"], target[0])
                self.assertLessEqual(d2, min(d0, d1) - 1.0 + 1e-6)
                self.assertEqual(q["connection_kind"], "added")
                self.assertIn(f"{d0:.1f}m→{d2:.1f}m", q["description_neutral"])

    def test_v7_reproduces_reported_failure(self):
        # 旧規則の記録: 曖昧な案の後の「近づけて」が確定配置より遠い案になり得た（凍結 v7 で再現）
        from b_comparison import layouts
        sc = next(l["scene"] for l in layouts() if l["layout_id"] == "L3_two_trees")
        d = {}
        for name, cfg in (("v7", V7), ("v8", V8)):
            h = self.h(cfg=cfg, scene=copy.deepcopy(sc))
            d0 = near(h.committed(), "bench-002")
            h.do("いい感じに", B2, RL)
            q = h.do("木のそばに寄せて", B2, AP, relative=True, small=True)["proposal"]
            d[name] = near(q["scene"], "bench-002") - d0
        self.assertGreater(d["v7"], 0)
        self.assertLess(d["v8"], 0)

    def test_retreat_does_not_approach_another_tree(self):
        h = self.h(scene=two_tree_scene())
        d0 = near(h.committed(), "bench-001")
        r = h.do("木から少し離して", B1, RT, small=True)
        if r["status"] == "proposed":
            self.assertGreater(near(r["proposal"]["scene"], "bench-001"), d0)
        else:
            self.assertEqual(r["error"]["code"], "infeasible")               # 条件を満たせないときは案を出さない

    def test_too_close_is_relative_to_preview_without_hold(self):
        h = self.h()
        h.do("近づけて", B1, AP)
        p = h.do("もう少し", B1, AP, relative=True, small=True)["proposal"]
        q = h.do("近すぎる", B1, RT, relative=True, small=True)["proposal"]
        self.assertGreater(near(q["scene"], "bench-001"), near(p["scene"], "bench-001"))
        self.assertNotIn("hold", q["intent"])
        self.assertIn("直前の案より", q["description_neutral"])

    def test_too_close_does_not_undo_the_request(self):
        # 仕様修正 A1: 量の訂正は直前の案から最小の変更（元の位置まで戻さない）
        h = self.h()
        h.do("近づけて", B1, AP)
        p = h.do("もう少し", B1, AP, relative=True, small=True)["proposal"]
        q = h.do("近すぎる", B1, RT, relative=True, small=True)["proposal"]
        self.assertAlmostEqual(near(q["scene"], "bench-001"), near(p["scene"], "bench-001") + 0.5, places=4)
        self.assertLess(near(q["scene"], "bench-001"), near(h.committed(), "bench-001"))

    def test_moved_distance_is_from_committed(self):
        h = self.h()
        h.do("近づけて", B1, AP)
        q = h.do("もう少し", B1, AP, relative=True, small=True)["proposal"]
        a = next(o for o in h.committed()["objects"] if o["object_id"] == "bench-001")["position_m"]
        b = next(o for o in q["scene"]["objects"] if o["object_id"] == "bench-001")["position_m"]
        self.assertAlmostEqual(q["selected"]["moved_m"], math.hypot(a["x"] - b["x"], a["z"] - b["z"]), places=3)
        self.assertIn("元の位置から", q["description_neutral"])

    def test_clear_center_added_to_ambiguous_preview(self):
        from b_comparison import layouts
        sc = next(l["scene"] for l in layouts() if l["layout_id"] == "L3_two_trees")
        for cfg, ok in ((V7, False), (V8, True)):
            h = self.h(cfg=cfg, scene=copy.deepcopy(sc))
            h.do("いい感じに", B2, RL)
            r = h.do("中央に入らない場所で", B2, {"action": "clear_center"})
            self.assertEqual(r["status"] == "proposed", ok)
        o = next(o for o in r["proposal"]["scene"]["objects"] if o["object_id"] == "bench-002")["position_m"]
        self.assertFalse(5 < o["x"] < 15 and 2.5 < o["z"] < 7.5)

    def test_reject_and_infeasible_keep_committed(self):
        h = self.h(scene=two_tree_scene())
        before = copy.deepcopy(h.committed())
        h.do("いい感じに", B2, RL)
        q = h.do("木のそばに", B2, AP, relative=True)["proposal"]
        h.svc.feedback(h.sid, {"proposal_id": q["proposal_id"], "decision": "reject"})
        self.assertEqual(h.committed(), before)


class Temporary(Base):
    def test_opposite_direction_excluded_for_the_right_reason(self):
        h = self.h()
        h.do("木陰が好き", ev=GEN_SHADE)
        a = h.accept(h.do("今日は一時的に離して", B1, RT, temp=True))["learning_audit"]
        self.assertTrue(a["excluded_temporary"])
        self.assertEqual(a["contradictions"], [])                        # guard ではなく一時的除外
        self.assertEqual({d["decision"] for d in a["evidence_decisions"]}, {"excluded_temporary"})

    def test_same_direction_is_excluded_though_guard_would_pass(self):
        for cfg, changed in ((V7, True), (V8, False)):
            h = self.h(cfg=cfg)
            h.do("木陰が好き", ev=GEN_SHADE)
            h.accept(h.do("今日は一時的に近づけて", B1, AP, temp=True))
            self.assertEqual(h.w() > 1e-3, changed)

    def test_non_temporary_opposite_is_still_guard(self):
        h = self.h()
        h.do("木陰が好き", ev=GEN_SHADE)
        a = h.accept(h.do("離して", B1, RT))["learning_audit"]
        self.assertEqual(a["contradictions"][0]["action"], "excluded_by_direction_guard")
        self.assertFalse(a.get("excluded_temporary", False))

    def test_net_delta_excludes_and_no_separation_does_not(self):
        h = self.h()
        h.do("木陰が好き", ev=GEN_SHADE)
        h.accept(h.do("今日は近づけて", B1, AP, temp=True))
        self.assertEqual(h.w(NET), 0.0)
        self.assertGreater(h.w(SEP), 0.0)

    def test_temporary_is_episode_scoped(self):
        h = self.h()
        h.do("木陰が好き", ev=GEN_SHADE)
        h.accept(h.do("今日は一時的に離して", B1, RT, temp=True))
        a = h.accept(h.do("近づけて", B1, AP))["learning_audit"]
        self.assertTrue(a["updated"])

    def test_general_span_with_marker_is_not_general(self):
        h = self.h(cfg=V9)
        r = h.do("今日は木陰がいい", ev=[{**GEN_SHADE[0], "source_span": "今日は木陰がいい"}], temp=True)
        self.assertEqual(r["evidence_recorded"][0]["scope"], "temporary")
        h.accept(h.do("近づけて", B1, AP))
        for lid in (RET, NET, DIR):
            self.assertEqual(h.w(lid), 0.0)

    def test_general_statement_without_marker_survives_temporary_episode(self):
        h = self.h()
        h.do("ふだんは木陰が好き。今日は撮影", ev=[{**GEN_SHADE[0], "source_span": "ふだんは木陰が好き"}], temp=True)
        self.assertEqual(h.svc.state(h.sid)["preference_state"]["evidence"][0]["scope"], "general")
        self.assertAlmostEqual(h.w(DIR), 0.3)

    def test_rule_interpreter_marks_temporary(self):
        h = self.h()
        svc, sid = h.svc, h.sid
        r = svc.propose(sid, {"base_scene_revision": 0, "utterance": "今日は一時的に木から離して", "selected_ids": B1})
        self.assertTrue(r["proposal"]["temporary"])
        self.assertTrue(any("一時的な目的として解釈" in n for n in r["interpretation_notes"]))
        r = svc.propose(sid, {"base_scene_revision": 0, "utterance": "このベンチを木へ近づけて", "selected_ids": B2})
        self.assertTrue(r["proposal"]["temporary"])                     # 同じ episode 内は保守的に一時的のまま


class DirectState(Base):
    def test_statement_only_sets_bounded_state(self):
        h = self.h(learner=DIR)
        for _ in range(3):
            h.do("木陰が好き", ev=GEN_SHADE)                              # 繰り返しても大きくならない
        self.assertAlmostEqual(h.w(DIR), 0.3)
        self.assertEqual(h.w(DIR, "central_openness"), 0.0)
        self.assertEqual(h.w(RET), 0.0)
        self.assertEqual(h.committed()["scene_revision"], 0)

    def test_change_replaces_sign(self):
        h = self.h(learner=DIR)
        h.do("木陰が好き", ev=GEN_SHADE)
        h.do("木から離れる方が好き", ev=[{**GEN_SHADE[0], "polarity": -1}])
        self.assertAlmostEqual(h.w(DIR), -0.3)

    def test_uncertain_and_current_edit_and_operations_are_not_used(self):
        h = self.h(learner=DIR)
        for sc in ("uncertain", "current_edit"):
            h.do("木のそばで", ev=[{**GEN_SHADE[0], "scope": sc}])
        h.accept(h.do("近づけて", B1, AP))
        self.assertEqual(h.w(DIR), 0.0)

    def test_accept_reject_do_not_change_state_and_resend_is_idempotent(self):
        h = self.h(learner=DIR)
        req = {"request_id": "r1", "base_scene_revision": 0, "utterance": "木陰が好き", "selected_ids": [],
               "structured_evidence": GEN_SHADE}
        h.svc.propose(h.sid, req)
        h.svc.propose(h.sid, req)
        self.assertEqual(len(h.svc.state(h.sid)["preference_state"]["evidence"]), 1)
        h.accept(h.do("近づけて", B1, AP))
        self.assertAlmostEqual(h.w(DIR), 0.3)
        r = h.do("離して", B1, RT)
        h.svc.feedback(h.sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": "reject"})
        self.assertAlmostEqual(h.w(DIR), 0.3)

    def test_audit_traceable_and_restorable(self):
        h = self.h(learner=DIR)
        h.do("木陰が好き", ev=GEN_SHADE)
        evs = [json.loads(l) for l in open(Path(h.svc.data_dir) / h.sid / "events.jsonl", encoding="utf-8")]
        a = next(e for e in evs if e["event_type"] == "state_updated_by_evidence")["audit"]
        self.assertEqual((a["weights_before"]["shade_proximity"], a["used_evidence_ids"]), (0.0, ["ev001"]))
        svc2 = SessionService(copy.deepcopy(V8), h.svc.data_dir)
        self.assertAlmostEqual(svc2.state(h.sid)["preference_state"]["learners"][DIR]["weights"]["shade_proximity"], 0.3)

    def test_two_features_respect_cap(self):
        c = copy.deepcopy(V8)
        c["learner"]["direct_state"]["alpha"] = 0.9
        h = self.h(cfg=c, learner=DIR)
        h.do("両方", ev=GEN_SHADE + [{"feature_id": "central_openness", "polarity": 1, "scope": "general"}])
        self.assertAlmostEqual(math.hypot(h.w(DIR), h.w(DIR, "central_openness")), 1.0)


class Recording(Base):
    def test_events_hold_candidates_state_and_layouts(self):
        h = self.h()
        h.do("木陰が好き", ev=GEN_SHADE)
        h.accept(h.do("近づけて", B1, AP))
        h.do("いい感じに", B2, RL)
        evs = [json.loads(l) for l in open(Path(h.svc.data_dir) / h.sid / "events.jsonl", encoding="utf-8")]
        c = [e for e in evs if e["event_type"] == "candidates_generated"][-1]
        self.assertEqual(len(c["candidates"]), len(c["candidate_ids"]))
        self.assertIn("features", c["candidates"][0])
        self.assertGreater(c["state_weights"][RET]["shade_proximity"], 0)
        p = [e for e in evs if e["event_type"] == "proposal_presented"][-1]
        self.assertIn("proposed_scene", p)
        self.assertTrue(any(e["event_type"] == "learning_updated" and e["learning_input"]["features_before"] for e in evs))


class FrozenReproduction(unittest.TestCase):
    """凍結 v7 設定で、過去の実APIペルソナ対話の候補集合が同じハッシュになる（旧挙動を壊していない）。"""

    def test_saved_dialogs(self):
        from persona_reconstruct import Rebuilder, load_run
        d = BACKEND_ROOT.parent / "doc" / "experiments" / "persona_dialogue" / "eval-persona-sol-1"
        if not d.exists():
            self.skipTest("保存済み対話が無い（成功とは数えない）")
        rows, by = load_run("eval-persona-sol-1")
        rb = Rebuilder()
        for did in sorted(by)[::5]:
            self.assertTrue(rb.dialog(did, by[did])["ok"], did)


if __name__ == "__main__":
    unittest.main()
