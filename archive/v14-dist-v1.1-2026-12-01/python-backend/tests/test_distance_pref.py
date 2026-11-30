"""distance_evidence_v1 の機構（仕様 §8 の 1〜11）。構造化入力・モックだけ（API なし）。
仕様: doc/research/distance_preference_spec_2026-11-28.md
"""
import copy
import json
import tempfile
import unittest

from plaza_backend import distance_pref as DP
from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.session import SessionService

CFG = load_config()
SET = DP.settings(CFG)
SCENE = json.loads((BACKEND_ROOT.parent / "doc" / "examples" / "scene.example.json").read_text(encoding="utf-8"))
B1, B2, T = "bench-001", "bench-002", "tree-001"
AP = {"action": "approach", "resolved_target_ids": [B1], "reference_type_id": "tree"}
RT = {"action": "retreat", "resolved_target_ids": [B1], "reference_type_id": "tree"}
RL2 = {"action": "relocate", "resolved_target_ids": [B2]}
MV = {"action": "move_delta", "resolved_target_ids": [B1], "delta_m": {"x": 1.0, "z": 0.0}}


def fake_prop(pid, d, target=B1):
    sc = copy.deepcopy(SCENE)
    for o in sc["objects"]:
        if o["object_id"] == target:
            o["position_m"] = {"x": 5 + d, "y": 0, "z": 5}
    return {"proposal_id": pid, "scene": sc, "changed_object_ids": [target], "base_scene_revision": 0, "episode_id": "e001",
            "request_family_id": "rf001"}


def ev_at(st, kind, d, pid=None, scope=None, task="t001", target=B1):
    p = fake_prop(pid or f"p{len(st['evidence'])}-{kind}-{d}", d, target)
    e, why = DP.add_evaluation(st, kind=kind, proposal=p, target_id=target, reference_id=T, request_id="r", source_span="x",
                               task_id=task, scope=scope or {"kind": "general"})
    assert why is None, why
    return e


class Estimator(unittest.TestCase):
    def test_1_close_far_acceptable_keeps_uncertainty(self):
        st = DP.new_state(SET)
        for k, d in (("too_close", 1), ("too_far", 5), ("acceptable", 3)):
            ev_at(st, k, d)
        est = DP.derive(st["evidence"], SET)
        self.assertEqual(est["status"], "identified_enough_for_ranking")
        self.assertEqual(est["constraints"], {"L_gt": 1.0, "L_le": 3.0, "U_ge": 3.0, "U_lt": 5.0})
        self.assertEqual(est["text"], "1 < L、L <= 3、3 <= U、U < 5")
        self.assertGreater(est["L_range"][0], 1.0)
        self.assertLessEqual(est["L_range"][1], 3.0)
        self.assertGreaterEqual(est["U_range"][0], 3.0)
        self.assertLess(est["U_range"][1], 5.0)
        self.assertGreater(est["n_hypotheses"], 1)            # 区間は1つに決まらない（3m 最適・1〜5m 全部と言わない）
        self.assertEqual(DP.cost(est, 3.0, SET), 0.0)          # 受容と言われた距離は区間外にならない
        self.assertGreater(DP.cost(est, 1.0, SET), 0.0)
        self.assertGreater(DP.cost(est, 5.0, SET), 0.0)
        self.assertGreater(DP.cost(est, 1.5, SET), 0.0)        # 1〜5 の内側でも受容とは限らない

    def test_one_sided_evidence_leaves_the_other_side_open(self):
        st = DP.new_state(SET)
        ev_at(st, "too_close", 2)
        est = DP.derive(st["evidence"], SET)
        self.assertEqual(est["status"], "partially_identified")
        self.assertFalse(est["upper_side_identified"])
        self.assertEqual(est["lower_cost"], "certain_violation_only")
        self.assertEqual(DP.cost(est, 14.0, SET), 0.0)        # 遠い側の境界を作らない（遠いほどよい、も作らない）
        self.assertEqual(DP.cost(est, 3.0, SET), DP.cost(est, 14.0, SET))
        self.assertGreater(DP.cost(est, 2.0, SET), 0.0)       # 近すぎと言われた距離は区間外
        self.assertGreater(DP.cost(est, 1.0, SET), DP.cost(est, 2.0, SET))

    def test_no_evidence_no_personalization(self):
        st = DP.new_state(SET)
        est = DP.derive(st["evidence"], SET)
        self.assertEqual(est["status"], "no_evidence")
        self.assertEqual(DP.cost(est, 3.0, SET), 0.0)

    def test_8_conflict_is_held(self):
        st = DP.new_state(SET)
        ev_at(st, "too_close", 4)
        ev_at(st, "acceptable", 3)
        est = DP.derive(st["evidence"], SET)
        self.assertEqual(est["status"], "conflict")
        self.assertEqual(DP.cost(est, 3.0, SET), 0.0)         # 空集合から距離を作らない

    def test_5_duplicates_do_not_change_the_estimate(self):
        a, b = DP.new_state(SET), DP.new_state(SET)
        ev_at(a, "too_close", 1.5, pid="p1")
        for _ in range(100):
            ev_at(b, "too_close", 1.5, pid="p1")
        ea, eb = DP.derive(a["evidence"], SET), DP.derive(b["evidence"], SET)
        self.assertEqual(ea["constraints"], eb["constraints"])
        self.assertEqual(DP.public(ea)["L_range"], DP.public(eb)["L_range"])
        self.assertEqual(sum(1 for e in b["evidence"] if e["duplicate_of"]), 99)
        self.assertEqual(DP.independent_support(b)["evidence"], 1)

    def test_8_retraction_reconstructs_from_active_evidence(self):
        st = DP.new_state(SET)
        e1 = ev_at(st, "too_close", 1)
        ev_at(st, "too_far", 6)
        DP.retract(st, [e1["evidence_id"]], "r2")
        fresh = DP.new_state(SET)
        ev_at(fresh, "too_far", 6)
        self.assertEqual(DP.derive(st["evidence"], SET)["constraints"], DP.derive(fresh["evidence"], SET)["constraints"])

    def test_supersede(self):
        st = DP.new_state(SET)
        old = ev_at(st, "acceptable", 3)
        new = ev_at(st, "acceptable", 6)
        DP.supersede(st, [old["evidence_id"]], new["evidence_id"], "r")
        self.assertEqual(DP.derive(st["evidence"], SET)["constraints"]["L_le"], 6.0)

    def test_3_linkage_is_validated(self):
        st = DP.new_state(SET)
        p = fake_prop("p1", 3)
        self.assertEqual(DP.add_evaluation(st, kind="too_close", proposal=p, target_id=B2, reference_id=T, request_id="r", source_span="",
                                           task_id="t001")[1], "target_not_in_proposal")
        self.assertEqual(DP.add_evaluation(st, kind="too_close", proposal=p, target_id=B1, reference_id="stall-001", request_id="r",
                                           source_span="", task_id="t001")[1], "reference_not_a_tree")
        self.assertEqual(DP.add_evaluation(st, kind="good", proposal=p, target_id=B1, reference_id=T, request_id="r", source_span="",
                                           task_id="t001")[1], "unknown_kind:good")
        self.assertEqual(DP.add_evaluation(st, kind="too_close", proposal=None, target_id=B1, reference_id=T, request_id="r",
                                           source_span="", task_id="t001")[1], "no_evaluated_proposal")
        self.assertEqual(st["evidence"], [])

    def test_11_layers(self):
        st = DP.new_state(SET)
        for k, d in (("too_close", 1.5), ("acceptable", 3), ("too_far", 5)):
            ev_at(st, k, d, scope={"kind": "general"})
        for k, d in (("too_close", 4.5), ("acceptable", 5.5), ("too_far", 7)):
            ev_at(st, k, d, scope={"kind": "task"})
        kw = dict(target_id=B2, target_type="bench", reference_id=T, task_id="t001", family_id="rf009", episode_id="e009")
        layer, est, _ = DP.estimate_for(st, "S", SET, **kw)
        self.assertEqual((layer, est["status"]), ("task", "identified_enough_for_ranking"))    # 文脈が違うので矛盾ではない
        self.assertEqual(DP.estimate_for(st, "P", SET, **kw)[1]["status"], "conflict")          # 範囲なしはまとめて矛盾
        DP.end_task(st, "t001", "r")
        layer, est, _ = DP.estimate_for(st, "S", SET, **{**kw, "task_id": "t002"})
        self.assertEqual((layer, est["constraints"]["U_lt"]), ("general", 5.0))                # 課題終了で一般へ戻る
        # 同じ層の矛盾は下位へ切り替えて隠さない
        ev_at(st, "too_close", 6, scope={"kind": "task"}, task="t002")
        ev_at(st, "acceptable", 5, scope={"kind": "task"}, task="t002")
        layer, est, _ = DP.estimate_for(st, "S", SET, **{**kw, "task_id": "t002"})
        self.assertEqual((layer, est["status"]), ("task", "conflict"))

    def test_question_answer_and_limit(self):
        st = DP.new_state(SET)
        e = ev_at(st, "acceptable", 3, scope={"kind": "unknown"})
        q, how = DP.maybe_ask(st, e, "t001")
        self.assertEqual(how, "new")
        self.assertEqual(DP.maybe_ask(st, e, "t001"), (None, None))          # 同じ証拠に二度聞かない
        e2 = ev_at(st, "too_close", 1, scope={"kind": "unknown"})             # 同じ対象・参照木・系列（rf001）
        q2, how2 = DP.maybe_ask(st, e2, "t001")
        self.assertEqual((q2["question_id"], how2), (q["question_id"], "reshown"))   # 未回答の確認に加える（再表示）
        DP.answer(st, q["question_id"], "task", "r")
        self.assertEqual({x["scope"]["kind"] for x in st["evidence"]}, {"task"})
        self.assertEqual(DP.answer(st, q["question_id"], "general", "r")[1], "question_answered")


class Svc:
    def __init__(self, cond="distance_S", cfg=CFG):
        self.tmp = tempfile.TemporaryDirectory()
        self.svc = SessionService(cfg, self.tmp.name)
        self.sid = self.svc.create_session(copy.deepcopy(SCENE), selection_condition=cond)["session_id"]

    def st(self):
        return self.svc.get(self.sid).pref["distance"]

    def rev(self):
        return self.svc.state(self.sid)["scene"]["scene_revision"]

    def say(self, text="", intent=None, sel=(B1,), **kw):
        req = {"base_scene_revision": self.rev(), "utterance": text, "selected_ids": list(sel), **kw}
        if intent is not None:
            req["intent"] = intent
        else:
            req["structured_evidence"] = []
        return self.svc.propose(self.sid, req)

    def fb(self, kind, scope=None, **kw):
        f = {"kind": kind, **({"scope": {"kind": scope}} if scope else {}), **kw}
        return self.say("（評価）", distance_feedback=f)

    def decide(self, d="accept"):
        pid = self.svc.state(self.sid)["pending_proposal"]["proposal_id"]
        return self.svc.feedback(self.sid, {"proposal_id": pid, "decision": d})

    def delegate(self):
        r = self.say("このベンチをいい感じに配置して", RL2, sel=(B2,))
        return r


class Session(unittest.TestCase):
    def test_2_plain_accept_reject_and_moves_make_no_distance_evidence(self):
        h = Svc()
        h.say("このベンチを木へ近づけて", AP)
        h.decide("accept")
        h.say("少し右へ", MV)
        h.decide("reject")
        self.assertEqual(h.st()["evidence"], [])
        self.assertEqual([e["kind"] for e in h.st()["events"]], ["plain_accept", "plain_reject"])

    def test_evaluation_before_accept_does_not_change_the_committed_scene(self):
        h = Svc()
        r = h.say("このベンチを木へ近づけて", AP)
        d = DP.center_distance(r["proposal"]["scene"], B1, T)
        r2 = h.fb("too_close")
        self.assertEqual(r2["status"], "knowledge_recorded")
        self.assertEqual(h.rev(), 0)
        e = h.st()["evidence"][0]
        self.assertAlmostEqual(e["distance_m"], d, 4)                     # 距離は提示した配置から Python が計算
        self.assertEqual(e["evaluated_proposal_id"], r["proposal"]["proposal_id"])
        self.assertIsNotNone(h.svc.state(h.sid)["pending_proposal"])      # 評価で案は消えない

    def test_3_old_proposal_and_unresolvable_reference(self):
        h = Svc()
        p1 = h.say("このベンチを木へ近づけて", AP)["proposal"]["proposal_id"]
        h.say("もう少し近づけて", {**AP, "relative_to_preview": True})
        h.fb("too_far", proposal_id=p1)
        e = h.st()["evidence"][0]
        self.assertFalse(e["evaluated_is_current"])
        r = h.fb("too_far", proposal_id="p-none")
        self.assertEqual(r["status"], "failed")
        self.assertEqual(r["error"]["code"], "distance_evaluation_unresolved")

    def test_5_family_links_corrections_and_explicit_continuation(self):
        h = Svc()
        a = h.say("このベンチを木へ近づけて", AP)["proposal"]
        b = h.say("もう少し近づけて", {**AP, "relative_to_preview": True})["proposal"]
        self.assertEqual(a["request_family_id"], b["request_family_id"])
        h.decide("accept")
        c = h.say("やっぱりもう少し近づけて", AP, continues_family=True)["proposal"]
        self.assertEqual(c["request_family_id"], a["request_family_id"])      # 採用後の続き（別 episode）も同じ系列
        self.assertNotEqual(c["episode_id"], a["episode_id"])
        h.decide("accept")
        d = h.delegate()["proposal"]
        self.assertNotEqual(d["request_family_id"], a["request_family_id"])   # 別物体は別系列

    def test_6_same_final_distance_different_scopes(self):
        out = {}
        for scope in ("general", "task", "this_object", "exception", "unknown"):
            h = Svc()
            h.say("このベンチを木へ近づけて", AP)
            h.fb("acceptable", scope)
            h.decide("accept")
            r = h.delegate()
            m = r["proposal"]["distance_audit"]["modes"]["distance_S"]
            out[scope] = (m["layer"], m["estimate"]["status"])
            if scope == "task":
                h.decide("reject")
                h.svc.reset_task(h.sid)
                m2 = h.delegate()["proposal"]["distance_audit"]["modes"]["distance_S"]
                out["task_after_end"] = m2["layer"]
        self.assertEqual(out["general"], ("general", "identified_enough_for_ranking"))
        self.assertEqual(out["task"], ("task", "identified_enough_for_ranking"))
        self.assertEqual(out["task_after_end"], "none")
        for k in ("this_object", "exception", "unknown"):
            self.assertEqual(out[k][0], "none", k)                  # 別のベンチへは持ち越さない

    def test_7_question_answer_no_answer_and_persistence(self):
        h = Svc()
        h.say("このベンチを木へ近づけて", AP)
        r = h.fb("acceptable")
        q = r["distance"]["question"]
        self.assertIsNotNone(q)
        self.assertEqual(h.rev(), 0)
        h.decide("accept")
        self.assertEqual(h.delegate()["proposal"]["distance_audit"]["modes"]["distance_S"]["layer"], "none")   # 無回答は同意ではない
        h.decide("reject")
        r = h.say("今回のほかのベンチにも", scope_answer={"question_id": q["question_id"], "answer": "task"})
        self.assertEqual(r["status"], "knowledge_recorded")
        self.assertEqual(h.rev(), 1)                                  # 回答で確定版は進まない
        m = h.delegate()["proposal"]["distance_audit"]["modes"]["distance_S"]
        self.assertEqual(m["layer"], "task")
        # 保存・復元: 新しいサービスで読み直しても同じ推定
        before = m["estimate"]
        svc2 = SessionService(CFG, h.tmp.name)
        st2 = svc2.get(h.sid).pref["distance"]
        layer, est, _ = DP.estimate_for(st2, "S", SET, target_id=B2, target_type="bench", reference_id=T, task_id="t001",
                                        family_id=None, episode_id=None)
        self.assertEqual((layer, DP.public(est)["constraints"]), ("task", before["constraints"]))

    def test_8_retraction_removes_only_that_contribution(self):
        h = Svc()
        h.say("このベンチを木へ近づけて", AP)
        h.fb("too_far", "general")
        e = h.st()["evidence"][0]["evidence_id"]
        h.decide("accept")
        self.assertEqual(h.delegate()["proposal"]["distance_audit"]["modes"]["distance_S"]["layer"], "general")
        h.decide("reject")
        h.say("さっきの評価は取り消して", distance_retract={"evidence_ids": [e]})
        self.assertEqual(h.delegate()["proposal"]["distance_audit"]["modes"]["distance_S"]["layer"], "none")

    def test_9_all_conditions_share_one_candidate_set(self):
        sel = {}
        for cond in ("no_preference", "distance_S", "distance_P", "distance_R", "distance_F"):
            h = Svc(cond)
            h.say("このベンチを木へ近づけて", AP)
            h.fb("too_far", "general")
            h.decide("accept")
            p = h.delegate()["proposal"]
            sel[cond] = (p["candidate_set_id"], p["selection"]["candidate_id"], p["comparison_selections"]["distance_S"]["candidate_id"])
        self.assertEqual(len({v[0] for v in sel.values()}), 1)
        self.assertEqual(len({v[2] for v in sel.values()}), 1)                 # 比較用の選択も条件によらず同じ
        self.assertEqual(sel["distance_S"][1], sel["distance_S"][2])

    def test_10_conflict_falls_back_to_no_personalization_and_is_reported(self):
        h = Svc("distance_S")
        p = h.say("このベンチを木へ近づけて", AP)["proposal"]["proposal_id"]
        h.fb("too_close", "general")
        h.fb("acceptable", "general", proposal_id=p)
        h.decide("accept")
        r = h.delegate()["proposal"]
        m = r["distance_audit"]["modes"]["distance_S"]
        self.assertEqual(m["estimate"]["status"], "conflict")
        self.assertEqual(r["selection"]["candidate_id"], r["comparison_selections"]["no_preference"]["candidate_id"])

    def test_reference_tree_change_is_not_combined(self):
        st = DP.new_state(SET)
        ev_at(st, "too_close", 2)                        # tree-001 との距離
        sc = copy.deepcopy(SCENE)
        t2 = copy.deepcopy(next(o for o in sc["objects"] if o["object_id"] == T))
        t2.update(object_id="tree-002", position_m={"x": 15, "y": 0, "z": 2})
        kw = dict(target_id=B2, target_type="bench", task_id="t001", family_id=None, episode_id=None)
        self.assertEqual(DP.estimate_for(st, "S", SET, reference_id="tree-002", **kw)[0], "none")
        self.assertEqual(DP.estimate_for(st, "S", SET, reference_id=T, **kw)[0], "general")

    def test_resent_request_does_not_add_evidence_twice(self):
        h = Svc()
        h.say("このベンチを木へ近づけて", AP)
        req = {"request_id": "same-1", "base_scene_revision": 0, "utterance": "x", "selected_ids": [], "structured_evidence": [],
               "distance_feedback": {"kind": "too_far", "scope": {"kind": "general"}}}
        a = h.svc.propose(h.sid, dict(req))
        b = h.svc.propose(h.sid, dict(req))
        self.assertEqual(a, b)
        self.assertEqual(len(h.st()["evidence"]), 1)

    def test_old_conditions_unchanged_without_distance_block(self):
        cfg = load_config(BACKEND_ROOT / "config" / "frozen" / "config_v12_2026-11-26.json")
        h = Svc("explicit_state", cfg)
        self.assertIsNone(h.svc.get(h.sid).pref["distance"])
        with self.assertRaises(Exception):
            Svc("distance_S", cfg)


if __name__ == "__main__":
    unittest.main()
