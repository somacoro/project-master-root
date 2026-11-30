"""scope_v4（評価の課題内利用）と量の判定 v2（最寄り距離・移動量）。仕様: doc/research/scope_v4/spec_2026-11-26.md"""
import copy
import math
import unittest

from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.learners import effective_weights, replay
from plaza_backend.planner import Planner
from plaza_backend.scene import find_object
from tests.test_reported_issues import raw_scene
from tests.test_scope_v3 import CC, DIR, H, NET, RET, Base as BaseV3, ev
from tests.test_state_formation import AP, B1, B2, RL, RT, l3

V12 = load_config()
V10 = load_config(BACKEND_ROOT / "config" / "frozen" / "config_v10_2026-11-26.json")
S, C = "shade_proximity", "central_openness"
FAR = ev(S, 1, "current_edit", "この配置は木から遠すぎる")
MV = {"action": "move_delta", "delta_m": {"x": 1.0, "z": 0.0}}
METHODS = (RET, DIR, NET)
nd = Planner.nearest_type_distance


class H4(H):
    def __init__(self, tmp, cfg=V12, **k):
        super().__init__(tmp, cfg=cfg, **k)

    def e(self, lid, f=S):
        return self.st()["learners"][lid]["evaluation_weights"][f]

    def status(self, i=-1):
        return self.st()["evidence"][i]["status"]


class Base(BaseV3):
    def h(self, **k):
        self.n += 1
        return H4(f"{self.tmp.name}/{self.n}", **k)


class Evaluation(Base):
    def far_accept(self, **k):
        h = self.h(**k)
        h.do("この配置は木から遠すぎる", B1, e=FAR)
        a = h.fb(h.do("このベンチを木へ近づけて", B1, AP))
        return h, a

    def test_not_used_before_accept(self):
        for lid in METHODS:
            h = self.h(learner=lid)
            h.do("この配置は木から遠すぎる", B1, e=FAR)
            self.assertEqual((h.e(lid), h.eff(S), h.status()), (0.0, 0.0, "active"))
            p = h.do("木へ", B1, AP)["proposal"]           # 提案の時点でも使わない
            self.assertEqual(p["weights_used"][S], 0.0)
            self.assertEqual(h.e(lid), 0.0)

    def test_used_after_related_accept_in_same_task_only(self):
        for lid in METHODS:
            h, a = self.far_accept(learner=lid)
            self.assertGreater(h.e(lid), 0)
            self.assertEqual(h.eff(S), h.e(lid))
            self.assertEqual((h.w(lid), h.t(lid, S)), (0.0, 0.0))     # 一般的好み・課題方針には入らない
            self.assertEqual(h.status(), "adopted")
            self.assertEqual(a["evaluation_audits"][lid]["established_evaluation_ids"], ["ev001"])
            p = h.do("いい感じに", B2, RL)["proposal"]
            self.assertGreater(p["weights_used"][S], 0)
            h.fb({"status": "proposed", "proposal": p}, "reject")
            h.svc.reset_task(h.sid)
            self.assertEqual((h.e(lid), h.eff(S), h.w(lid), h.status()), (0.0, 0.0, 0.0, "task_ended"))

    def test_delta_uses_same_formula_direct_assigns(self):
        h, a = self.far_accept(learner=RET)
        self.assertAlmostEqual(h.e(RET), 0.3 * a["learning_audit"]["raw_delta_f"][S])
        self.assertAlmostEqual(h.e(NET), h.e(RET))
        self.assertAlmostEqual(h.e(DIR), 0.3)
        for lid in ("no_update", "no_separation"):
            self.assertEqual(h.st()["learners"][lid]["evaluation_weights"][S], 0.0)

    def test_delta_counts_the_accept_once(self):
        h, _ = self.far_accept(learner=RET)
        w = h.e(RET)
        h.fb(h.do("もう一つも木へ", B2, {**AP}, small=True))      # 別 episode の関連編集では加算しない（根拠の有効期間は episode）
        self.assertEqual(h.e(RET), w)
        self.assertEqual(h.e(DIR), 0.3)

    def test_unrelated_reject_and_withdraw_do_not_establish(self):
        for lid in METHODS:
            for how in ("unrelated", "reject", "withdraw", "task_end"):
                h = self.h(learner=lid)
                h.do("この配置は木から遠すぎる", B1, e=FAR)
                if how == "unrelated":
                    h.fb(h.do("少し右へ", B1, MV))
                elif how == "reject":
                    h.fb(h.do("木へ", B1, AP), "reject")
                elif how == "withdraw":
                    h.do("木へ", B1, AP)
                    self.assertEqual(h.svc.propose(h.sid, {"base_scene_revision": 0, "utterance": "やっぱりやめて"})["status"], "withdrawn")
                else:
                    h.svc.reset_task(h.sid)
                self.assertEqual((h.e(lid), h.eff(S), h.status()), (0.0, 0.0, "expired"), (lid, how))

    def test_opposite_edit_is_guarded_for_all_methods(self):
        for lid in METHODS:
            h = self.h(learner=lid, scene=raw_scene())
            h.do("この配置は木から遠すぎる", B1, e=FAR)
            a = h.fb(h.do("木から離して", B1, RT))
            self.assertLess(a["learning_audit"]["raw_delta_f"][S], 0)
            self.assertEqual((h.e(lid), h.eff(S)), (0.0, 0.0))
            self.assertEqual(a["evaluation_audits"][lid]["established_evaluation_ids"], [])

    def test_no_aligned_change_does_not_establish(self):
        """4.0m→1.0m は 2.5m で対称な特徴の Δf が 0。動きのない採用から直接方式だけが成立しない。"""
        for lid in METHODS:
            h = self.h(learner=lid)
            h.do("木の近くは嫌", e=ev(S, -1))                      # 直接方式では 4.0→1.0m の案が選ばれる
            h.do("この配置は木から遠すぎる", B1, e=FAR)
            a = h.fb(h.do("木へ", B1, AP))
            df = a["learning_audit"]["raw_delta_f"][S]
            est = a["evaluation_audits"][lid]["established_evaluation_ids"]
            self.assertEqual(bool(est), df > 1e-12, (lid, df))
            if not est:
                self.assertEqual(a["evaluation_audits"][lid]["establish_decisions"][0]["decision"], "no_aligned_change")
                self.assertEqual((h.e(lid), h.status()), (0.0, "expired"))

    def test_retracted_before_accept_is_not_established(self):
        for lid in METHODS:
            h = self.h(learner=lid)
            h.do("この配置は木から遠すぎる", B1, e=FAR)
            h.do("木の近さは気にしなくていい", retract=[{"feature_id": S, "scope": "unknown", "source_span": "x"}])
            h.fb(h.do("木へ", B1, AP))
            self.assertEqual((h.e(lid), h.eff(S), h.st()["evidence"][0]["status"]), (0.0, 0.0, "retracted"))

    def test_source_is_traceable(self):
        h, a = self.far_accept(learner=RET)
        e = h.st()["evidence"][0]
        self.assertEqual((e["scope"], e["status"], e["adopted_task_id"], e["adopted_episode_id"], e["adopted_revision"]),
                         ("current_edit", "adopted", "t001", e["episode_id"], 1))
        self.assertEqual(e["adopted_proposal_id"], a["proposal_id"])
        ea = a["evaluation_audits"][RET]
        self.assertEqual((ea["weights_before"][S], ea["weights_after"][S]), (0.0, h.e(RET)))
        self.assertEqual((ea["used_evidence_ids"], ea["retained_as"], ea["task_id"]), (["ev001"], "evaluation", "t001"))
        self.assertEqual(a["learning_audit"]["weights_after"][S], 0.0)      # 一般的好みの監査には入らない

    def test_all_methods_identical_before_accept(self):
        """直接方式でも、評価は採用前に状態を変えない（一般的好みの発言は従来どおり）。"""
        h = self.h(learner=DIR)
        h.do("この配置は木から遠すぎる", B1, e=FAR)
        for lid in METHODS:
            self.assertEqual(h.eff(S, lid), 0.0)
        h.do("木へ", B1, AP)
        for lid in METHODS:
            self.assertEqual(h.eff(S, lid), 0.0)

    def test_exception_episode_does_not_establish(self):
        for lid in METHODS:
            h = self.h(learner=lid)
            h.do("この配置は木から遠すぎる", B1, e=FAR)
            h.fb(h.do("今日だけこのベンチを木へ", B1, AP, exception=True))
            self.assertEqual((h.e(lid), h.eff(S)), (0.0, 0.0))

    def test_retract_and_supersede(self):
        for lid in METHODS:
            h, _ = self.far_accept(learner=lid)
            h.do("木の近さは気にしなくていい", retract=[{"feature_id": S, "scope": "unknown", "source_span": "x"}])
            self.assertEqual((h.e(lid), h.eff(S), h.status()), (0.0, 0.0, "retracted"))
        h, _ = self.far_accept(learner=DIR)
        h.do("この配置は木に近すぎる", B2, e=ev(S, -1, "current_edit"))
        r = h.do("木から離して", B2, RT, small=True)
        h.fb(r)
        st = [e["status"] for e in h.st()["evidence"]]
        if "adopted" in st[1:]:
            self.assertEqual(st, ["superseded", "adopted"])
            self.assertAlmostEqual(h.e(DIR), -0.3)

    def test_retract_asks_when_general_and_evaluation_both_exist(self):
        h, _ = self.far_accept(learner=DIR)
        h.do("木陰が好き", e=ev())
        r = h.do("木の近さは気にしなくていい", retract=[{"feature_id": S, "scope": "unknown", "source_span": "x"}])
        self.assertEqual(r["status"], "clarification_required")
        self.assertAlmostEqual(h.e(DIR), 0.3)
        h.do("この課題では気にしない", retract=[{"feature_id": S, "scope": "task_policy", "source_span": "x"}])
        self.assertEqual((h.e(DIR), round(h.w(DIR), 6)), (0.0, 0.3))     # 一般的好みは残る

    def test_conflict_order_policy_then_evaluation_then_general(self):
        self.assertEqual(effective_weights({S: 0.3}, {S: -0.2}, {S}, 1.0, evaluation={S: 0.1}, evaluation_features={S})[S], -0.2)
        self.assertEqual(effective_weights({S: -0.3}, {S: 0.0}, set(), 1.0, evaluation={S: 0.1}, evaluation_features={S})[S], 0.1)
        self.assertEqual(effective_weights({S: -0.3}, {S: 0.0}, set(), 1.0, evaluation={S: 0.1}, evaluation_features=set())[S], -0.3)
        self.assertEqual(effective_weights({S: -0.3}, {}, set(), 1.0, True, True, {S: 0.1}, {S}, False)[S], -0.3)
        h = self.h(learner=DIR)                                             # 好み−、評価＋（同じ課題では評価、終了後は好み）
        h.do("この配置は木から遠すぎる", B1, e=FAR)
        h.fb(h.do("木へ", B1, AP))
        h.do("木の近くは嫌", e=ev(S, -1))
        self.assertAlmostEqual(h.eff(S), 0.3)
        self.assertAlmostEqual(h.w(DIR), -0.3)
        h.svc.reset_task(h.sid)
        self.assertAlmostEqual(h.eff(S), -0.3)

    def test_other_feature_general_preference_is_kept(self):
        h, _ = self.far_accept(learner=DIR)
        h.do("中央は広い方が好き", e=ev(C))
        self.assertAlmostEqual(h.eff(C), 0.3)
        self.assertAlmostEqual(h.eff(S), 0.3)

    def test_uncertain_is_recorded_but_not_carried(self):
        for lid in METHODS:
            h = self.h(learner=lid)
            h.fb(h.do("木陰で読みたいので寄せて", B1, AP, ev(scope="uncertain")))
            self.assertEqual((h.w(lid), h.t(lid, S), h.e(lid), h.eff(S)), (0.0, 0.0, 0.0, 0.0))
            self.assertEqual(h.st()["evidence"][0]["scope"], "uncertain")

    def test_arms_are_recorded_separately(self):
        h, _ = self.far_accept(learner=DIR)
        p = h.do("いい感じに", B2, RL)["proposal"]
        for arm in ("both", "general_only", "task_only", "evaluation_only"):
            self.assertIn(f"{DIR}:{arm}", p["comparison_selections"])
        cmp = p["comparison_selections"]
        self.assertEqual(cmp[f"{DIR}:general_only"]["candidate_id"], cmp["no_preference"]["candidate_id"])
        self.assertEqual(cmp[f"{DIR}:evaluation_only"]["candidate_id"], cmp["explicit_state"]["candidate_id"])

    def test_replay_matches_live_and_restore_keeps_state(self):
        h, _ = self.far_accept(learner=RET)
        st = h.st()
        rep = replay(st["learning_inputs"], [S, C], st["learner_settings"])
        for lid in METHODS:
            self.assertAlmostEqual(rep[lid]["evaluation_weights"][S], h.e(lid))
        from plaza_backend.session import SessionService
        svc2 = SessionService(copy.deepcopy(V12), h.svc.data_dir)
        self.assertEqual(svc2.state(h.sid)["preference_state"]["learners"][DIR]["evaluation_weights"][S], h.e(DIR))

    def test_v10_unchanged_and_duplicate_accept_once(self):
        h = self.h(learner=RET, cfg=V10)
        h.do("この配置は木から遠すぎる", B1, e=FAR)
        h.fb(h.do("木へ", B1, AP))
        self.assertEqual((h.eff(S), h.status()), (0.0, "expired"))
        h = self.h(learner=RET)
        h.do("この配置は木から遠すぎる", B1, e=FAR)
        r = h.do("木へ", B1, AP)
        h.fb(r)
        w = h.e(RET)
        self.assertTrue(h.fb(r)["duplicate"])
        self.assertEqual(h.e(RET), w)

    def test_no_preference_condition_never_uses_evaluation(self):
        h, _ = self.far_accept(learner=DIR, cond="no_preference")
        p = h.do("いい感じに", B2, RL)["proposal"]
        self.assertEqual(p["selection"]["candidate_id"], p["comparison_selections"]["no_preference"]["candidate_id"])


class Amount(Base):
    def moved(self, p, tid):
        return p["selected"]["moved_m"]

    def check(self, h, act, tid, rtype, small):
        base = h.svc.state(h.sid)["scene"]
        r = h.do("x", [tid], {"action": act, "reference_type_id": rtype}, small=small)
        if r["status"] != "proposed":
            self.assertEqual(r["error"]["code"], "infeasible")
            return None
        p = r["proposal"]
        amt = V12["interpreter"][act]["small" if small else "default"]
        for c in [p["scene"]]:
            change = nd(c, tid, rtype) - nd(base, tid, rtype)
            change = -change if act == "approach" else change
            self.assertGreaterEqual(change, amt["min_decrease_m" if act == "approach" else "min_increase_m"] - 1e-3)
            if small:
                self.assertLessEqual(change, 1.5 + 1e-3)
                self.assertLessEqual(self.moved(p, tid), 1.5 + 1e-3)
        h.fb(r, "reject")
        return p

    def test_every_reference_type_uses_nearest_distance_and_displacement(self):
        from b_comparison import layouts
        n = 0
        for lay in layouts():
            for learner, pref in ((DIR, ev(S, 1)), (DIR, ev(C, 1)), (DIR, ev(S, -1))):
                h = self.h(scene=copy.deepcopy(lay["scene"]), learner=learner)
                h.do("好み", e=pref)                         # 相反する好みがあっても量の条件は守る
                for tid in ("bench-001", "bench-002", "stall-001"):
                    for rtype in ("tree", "bench", "stall"):
                        for act in ("approach", "retreat"):
                            for small in (False, True):
                                if rtype == "stall" and tid == "stall-001":
                                    continue
                                n += self.check(h, act, tid, rtype, small) is not None
        self.assertGreater(n, 300)

    def test_exception_with_conflicting_preference_l3(self):
        """前回の 4.5m（参照の木では +4.5m だが最寄りは +0.3m）: 最寄りで +1.0m 以上を満たす案だけになる。"""
        h = self.h(scene=l3(), learner=DIR)
        h.do("木陰が好き", e=ev())
        base = h.svc.state(h.sid)["scene"]
        r = h.do("今日は一時的に木から離して", B1, RT, exception=True)
        p = r["proposal"]
        self.assertGreaterEqual(nd(p["scene"], "bench-001", "tree") - nd(base, "bench-001", "tree"), 1.0 - 1e-6)
        self.assertIn("いちばん近い木まで 4.0m→", p["description_neutral"])
        w = h.w(DIR)
        h.fb(r)
        self.assertEqual(h.w(DIR), w)                       # 例外から学習しない
        self.assertAlmostEqual(w, 0.3)                      # 既存の好みを無効化しない
        self.assertGreater(p["weights_used"][S], 0)         # 現在の指示を満たす候補内では好みを使う

    def test_infeasible_reports_reason_and_changes_nothing(self):
        from b_comparison import layouts
        l5 = next(l for l in layouts() if l["layout_id"].startswith("L5"))["scene"]
        h = self.h(scene=copy.deepcopy(l5), learner=DIR)
        before = h.svc.state(h.sid)["scene"]
        r = h.do("少し木から離して", B1, RT, small=True)
        self.assertEqual((r["status"], r["error"]["code"]), ("failed", "infeasible"))
        self.assertIn("いちばん近い木まで", r["error"]["message"])
        self.assertIn("1.5m 以内", r["error"]["message"])
        self.assertIn("今回の探索では", r["error"]["message"])
        self.assertNotIn("できません", r["error"]["message"])
        for w in ("重み", "shade", "特徴", "explicit"):
            self.assertNotIn(w, r["error"]["message"])
        self.assertEqual(h.svc.state(h.sid)["scene"], before)
        # 「離す」（量の語なし）は満たす場所があるので、条件を緩めずに案が出る
        self.assertEqual(h.do("木から離して", B1, RT)["status"], "proposed")

    def test_correction_measures_from_the_preview(self):
        h = self.h(scene=raw_scene(), learner=DIR)
        p1 = h.do("木へ", B1, AP)["proposal"]
        r = h.do("もう少し近づけて", B1, AP, relative=True, small=True)
        self.assertEqual(r["status"], "proposed", r)
        p2 = r["proposal"]
        a, b = (find_object(p["scene"], "bench-001")["position_m"] for p in (p1, p2))
        self.assertLessEqual(math.hypot(a["x"] - b["x"], a["z"] - b["z"]), 1.5 + 1e-6)
        self.assertGreaterEqual(nd(p1["scene"], "bench-001", "tree") - nd(p2["scene"], "bench-001", "tree"), 0.5 - 1e-3)
        self.assertIn("直前の案", p2["description_neutral"])

    def test_added_relation_after_vague_proposal_is_consistent(self):
        """曖昧な案の後の「もう少し木へ」: 述べた向きに進んでいる方（確定／直前の案）を基準に、量と移動量の両方を測る。"""
        for cond in ("no_preference", "explicit_state"):
            h = self.h(scene=l3(), learner=DIR, cond=cond)
            h.do("木陰が好き", e=ev())
            base = h.svc.state(h.sid)["scene"]
            p1 = h.do("いい感じに", B2, RL)["proposal"]
            r = h.do("もう少し木へ近づけて", B2, AP, relative=True, small=True)
            if r["status"] != "proposed":
                self.assertEqual(r["error"]["code"], "infeasible")
                continue
            d = [nd(x, "bench-002", "tree") for x in (base, p1["scene"], r["proposal"]["scene"])]
            self.assertLessEqual(d[2], min(d[:2]) - 0.5 + 1e-3)

    def test_candidates_are_independent_of_condition_and_learner(self):
        ids = set()
        for cond, lid in (("no_preference", RET), ("explicit_state", RET), ("explicit_state", DIR)):
            h = self.h(scene=l3(), learner=lid, cond=cond)
            h.do("木陰が好き", e=ev())
            ids.add(h.do("木から離して", B1, RT)["proposal"]["candidate_set_id"])
        self.assertEqual(len(ids), 1)

    def test_old_config_keeps_old_amount_rule(self):
        h = self.h(scene=l3(), learner=DIR, cfg=V10)
        h.do("木陰が好き", e=ev())
        p = h.do("木から離して", B1, RT)["proposal"]
        self.assertNotIn("amount_version", p["planner_stats"])

    def test_candidate_limit_still_applies(self):
        h = self.h(scene=raw_scene(), learner=DIR)
        p = h.do("木へ", B1, AP)["proposal"]
        self.assertLessEqual(p["planner_stats"]["feasible"], 64)

    def test_nearest_tree_switches_during_move(self):
        """操作で別の木が最寄りになる配置: 参照の木1本ではなく、その配置での最寄りで判定する。"""
        sc = raw_scene()
        t1 = next(o for o in sc["objects"] if o["object_id"] == "tree-001")
        t2 = copy.deepcopy(t1)
        t2["object_id"], t2["position_m"] = "tree-002", {"x": 12.0, "y": 0, "z": 5.0}
        t1["position_m"] = {"x": 6.0, "y": 0, "z": 5.0}
        sc["objects"].append(t2)
        pos = {"bench-001": (8.8, 5.0), "bench-002": (17.0, 8.0), "stall-001": (2.0, 2.0)}
        for oid, (x, z) in pos.items():
            o = next(o for o in sc["objects"] if o["object_id"] == oid)
            o["position_m"]["x"], o["position_m"]["z"] = x, z
        for small in (False, True):
            h = self.h(scene=copy.deepcopy(sc), learner=DIR)
            h.do("木陰が好き", e=ev())                                   # 好みは木の近くへ引く
            base = h.svc.state(h.sid)["scene"]
            r = h.do("木から離して", B1, RT, small=small)
            if r["status"] != "proposed":
                self.assertEqual(r["error"]["code"], "infeasible")
                continue
            s = h.svc.get(h.sid).proposals[r["proposal"]["proposal_id"]]
            lo = 0.5 if small else 1.0
            self.assertGreaterEqual(nd(s["scene"], "bench-001", "tree") - nd(base, "bench-001", "tree"), lo - 1e-3)
        # 旧規則では、参照の木からは離れるが最寄りの木へは十分離れない案が選ばれ得る（比較のための記録）
        h = self.h(scene=copy.deepcopy(sc), learner=DIR, cfg=V10)
        h.do("木陰が好き", e=ev())
        p = h.do("木から離して", B1, RT)["proposal"]
        self.assertLess(nd(p["scene"], "bench-001", "tree") - nd(sc, "bench-001", "tree"), 1.0)

    def test_accumulated_corrections_do_not_return(self):
        for sc in (raw_scene, l3):
            h = self.h(scene=sc(), learner=DIR)
            h.do("中央は広い方が好き", e=ev(C))
            base = h.svc.state(h.sid)["scene"]
            prev = h.do("木から離して", B1, RT)["proposal"]["scene"]
            for _ in range(4):
                r = h.do("もう少し離して", B1, RT, relative=True, small=True)
                if r["status"] != "proposed":
                    self.assertEqual(r["error"]["code"], "infeasible")
                    break
                new = r["proposal"]["scene"]
                a, b = (find_object(x, "bench-001")["position_m"] for x in (prev, new))
                self.assertLessEqual(math.hypot(a["x"] - b["x"], a["z"] - b["z"]), 1.5 + 1e-6)     # 移動量は直前の案から
                self.assertGreaterEqual(nd(new, "bench-001", "tree") - nd(prev, "bench-001", "tree"), 0.5 - 1e-3)
                self.assertGreater(nd(new, "bench-001", "tree"), nd(base, "bench-001", "tree") + 1.0)
                self.assertEqual(r["proposal"]["planner_stats"]["amount_basis"], "preview")
                prev = new

    def test_reverse_correction_from_preview_does_not_jump_back(self):
        h = self.h(scene=raw_scene(), learner=RET)
        base = h.svc.state(h.sid)["scene"]
        p1 = h.do("木へ", B1, AP)["proposal"]
        r = h.do("近すぎる", B1, RT, relative=True, small=True)
        self.assertEqual(r["status"], "proposed", r)
        a, b, o = (find_object(x, "bench-001")["position_m"] for x in (p1["scene"], r["proposal"]["scene"], base))
        self.assertLessEqual(math.hypot(a["x"] - b["x"], a["z"] - b["z"]), 1.5 + 1e-6)
        self.assertGreater(math.hypot(b["x"] - o["x"], b["z"] - o["z"]), 0.3)

    def test_new_small_operation_uses_committed_even_while_previewing(self):
        h = self.h(scene=l3(), learner=DIR)
        base = h.svc.state(h.sid)["scene"]
        h.do("木から離して", B1, RT)                                        # 提示中のまま、新しい操作
        p = h.do("少し木へ近づけて", B1, AP, small=True)["proposal"]
        self.assertEqual((p["connection_kind"], p["planner_stats"]["amount_basis"]), ("replaced", "committed"))
        a, b = (find_object(x, "bench-001")["position_m"] for x in (base, p["scene"]))
        self.assertLessEqual(math.hypot(a["x"] - b["x"], a["z"] - b["z"]), 1.5 + 1e-6)

    def test_current_instruction_beats_utility(self):
        """好みと反対の指示でも、選ばれる案は指示と量を満たす候補だけ。好みの大きさを上限いっぱいにしても同じ。"""
        for scene in (l3(), raw_scene()):
            h = self.h(scene=scene, learner=DIR)
            for lid in h.svc.get(h.sid).pref["learners"]:
                h.svc.get(h.sid).pref["learners"][lid]["weights"] = {S: 1.0, C: 0.0}
            base = h.svc.state(h.sid)["scene"]
            for small in (False, True):
                r = h.do("木から離して", B1, RT, small=small)
                if r["status"] == "proposed":
                    self.assertGreaterEqual(nd(r["proposal"]["scene"], "bench-001", "tree") - nd(base, "bench-001", "tree"),
                                            (0.5 if small else 1.0) - 1e-3)
                    h.fb(r, "reject")


class NamedReference(Base):
    """ID 指定はその物体、種類指定は最寄り。"""

    def say(self, h, text, sel=("bench-001",)):
        return h.svc.propose(h.sid, {"base_scene_revision": h.svc.state(h.sid)["scene"]["scene_revision"], "utterance": text,
                                     "selected_ids": list(sel)})

    def dist(self, scene, a, b):
        p, q = find_object(scene, a)["position_m"], find_object(scene, b)["position_m"]
        return math.hypot(p["x"] - q["x"], p["z"] - q["z"])

    def test_id_reference_is_measured_to_that_object(self):
        h = self.h(scene=l3())
        base = h.svc.state(h.sid)["scene"]
        for text in ("このベンチをtree-002へ近づけて", "bench-001をtree-002に近づけて"):
            r = self.say(h, text)
            p = r["proposal"]
            self.assertEqual(p["intent"]["reference"], {"type_id": "tree", "rule": "specified_object", "object_id": "tree-002"})
            self.assertEqual(p["intent"]["resolved_target_ids"], ["bench-001"])
            self.assertLessEqual(self.dist(p["scene"], "bench-001", "tree-002"), self.dist(base, "bench-001", "tree-002") - 1.0 + 1e-3)
            self.assertIn("tree-002まで", p["description_neutral"])
            self.assertNotIn("いちばん近い木", p["description_neutral"])
        r = self.say(h, "もう少し近づけて")                                   # 訂正は ID 指定を引き継ぐ
        self.assertEqual(r["proposal"]["intent"]["reference"]["object_id"], "tree-002")
        r = self.say(h, "もう少し木へ近づけて")                               # 種類で言い直すと最寄りへ戻る
        self.assertEqual(r["proposal"]["intent"]["reference"]["rule"], "nearest_to_target")

    def test_type_reference_uses_nearest(self):
        h = self.h(scene=l3())
        p = self.say(h, "このベンチを木へ近づけて")["proposal"]
        self.assertEqual(p["intent"]["reference"], {"type_id": "tree", "rule": "nearest_to_target"})
        self.assertIn("いちばん近い木まで", p["description_neutral"])

    def test_two_ids_ask(self):
        r = self.say(self.h(scene=l3()), "このベンチをtree-001に、tree-002に近づけて")
        self.assertEqual((r["status"], r["error"]["code"]), ("clarification_required", "reference_ambiguous"))

    def test_missing_id_fails(self):
        r = self.say(self.h(scene=l3()), "このベンチをtree-009へ近づけて")
        self.assertNotEqual(r["status"], "proposed")

    def test_llm_path_resolves_id_without_prompt_change(self):
        import json
        from plaza_backend.llm_interpreter import LLMInterpreter
        from plaza_backend.scene import normalize_scene
        from plaza_backend.config import load_catalog
        from tests.test_llm_adapter import cfg, fake
        out = json.dumps({"edit": {"action": "approach", "target_ids": ["bench-001"], "reference_type": "tree", "small": True}, "evidence": []})
        it = LLMInterpreter(cfg(), transport=fake([out, out]), api_key="sk-test")
        sc = normalize_scene(l3(), load_catalog(V12))
        self.assertEqual(it.interpret(sc, "このベンチをtree-002へ少し近づけて", ["bench-001"])["edit"]["reference"]["object_id"], "tree-002")
        self.assertNotIn("object_id", it.interpret(sc, "このベンチを木へ少し近づけて", ["bench-001"])["edit"]["reference"])

    def test_v10_does_not_have_the_rule(self):
        r = self.say(self.h(scene=l3(), cfg=V10), "このベンチをtree-002へ近づけて")
        self.assertNotEqual(r["status"], "proposed")


class CommonAcrossConditions(Base):
    def test_same_interpretation_candidates_constraints(self):
        """同じ台本（評価・任せる・近づける・離す・少し・訂正・例外）で、採用前の候補集合・条件・除外数が全条件で同じ。"""
        class Hist:
            def select(self, hist, u, scene, cands, reg, ids):
                return {"condition": "history_llm", "candidate_id": cands[0]["candidate_id"], "ranked_ids": [c["candidate_id"] for c in cands]}
        seen = {}
        script = [("木へ", B1, AP, {}), ("もう少し", B1, AP, {"relative": True, "small": True}), ("離す", B1, RT, {}),
                  ("少し離す", B1, RT, {"small": True}), ("例外", B1, RT, {"exception": True}), ("いい感じに", B2, RL, {}), ("右へ", B1, MV, {})]
        for cond in ("no_preference", "history_llm", "explicit_state"):
            for lid in (RET, DIR):
                h = self.h(scene=l3(), learner=lid, cond="no_preference" if cond == "history_llm" else cond)
                if cond == "history_llm":
                    h.svc._history_selector = Hist()
                    h.svc.get(h.sid).pref["selection_condition"] = "history_llm"
                h.do("木陰が好き", e=ev())
                h.do("この配置は木から遠すぎる", B1, e=FAR)
                out = []
                for text, t, i, k in script:
                    r = h.do(text, t, i, **k)
                    if k.get("relative") and r["status"] == "proposed":
                        out.append(sorted(r["proposal"]["planner_stats"]["required_d_range_m"]) if cond == "explicit_state" else None)
                    elif r["status"] == "proposed":
                        st = r["proposal"]["planner_stats"]
                        out.append((r["proposal"]["candidate_set_id"], st["feasible"], st["rejected_geometry"], st["rejected_instruction"]))
                    else:
                        out.append(r["error"]["code"])
                    if text not in ("木へ",) and r["status"] == "proposed":
                        h.fb(r, "reject")
                seen[(cond, lid)] = [o for o, s in zip(out, script) if not s[3].get("relative")]     # 訂正は直前の案に依存する
        self.assertEqual(len({str(v) for v in seen.values()}), 1, seen)


if __name__ == "__main__":
    unittest.main()
