"""評価手順 v3（2026-12-02）の部品: 配置の復元（学習を変えない）、最初の委任要求の同定と固定、集計の採用規則・未実行、
C1 の重大誤り、R3 の本文・評価ラベル・監査の整合。実通信なし。"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.session import SessionService

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import dist_interp_diag as DI                              # noqa: E402
import dist_persona_metrics as PM                          # noqa: E402
import dist_persona_report as REP                          # noqa: E402
import dist_sim as DS                                      # noqa: E402


class RestoreLayout(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.svc = SessionService(load_config(), self.tmp.name)
        self.lay = DS.layouts(101, 1)[0]
        self.sid = self.svc.create_session(copy.deepcopy(self.lay), selection_condition="distance_S")["session_id"]

    def tearDown(self):
        self.tmp.cleanup()

    def _rev(self):
        return self.svc.state(self.sid)["scene"]["scene_revision"]

    def test_restore_keeps_learning_state_and_logs_before_after(self):
        run = DS.Run(load_config(), self.lay, "distance_S")         # 構造化の台本で一般の評価を作り、採用する
        self.svc, self.sid = run.svc, run.sid
        DS.fix_bench(run, "bench-001", [3.0, 4.0], "stated", "general")
        self.assertTrue(self.svc.get(self.sid).pref["distance"]["evidence"])
        self.addCleanup(run.close)
        self.svc.reset_task(self.sid)
        before = copy.deepcopy(self.svc.get(self.sid).pref)
        out = self.svc.restore_layout(self.sid, self.lay, notice="配置を戻しました。")
        self.assertEqual(out["status"], "ok")
        after = self.svc.get(self.sid).pref
        for k in ("distance", "evidence", "learners", "learning_inputs"):
            self.assertEqual(json.dumps(before[k], sort_keys=True), json.dumps(after[k], sort_keys=True), k)
        self.assertEqual(after["dialogue"][-1], {"turn": len(after["dialogue"]), "role": "system", "text": "配置を戻しました。"})
        scene = self.svc.state(self.sid)["scene"]
        self.assertEqual({o["object_id"]: o["position_m"] for o in scene["objects"]}, {o["object_id"]: o["position_m"] for o in self.lay["objects"]})
        ev = [json.loads(l) for l in open(self.svc.data_dir / self.sid / "events.jsonl", encoding="utf-8")]
        lr = [e for e in ev if e["event_type"] == "layout_restored"][0]
        self.assertEqual(lr["learning"], "none")
        self.assertNotEqual(lr["before"]["bench-001"]["position_m"], lr["after"]["bench-001"]["position_m"])

    def test_restore_refused_while_proposal_pending(self):
        self.svc.propose(self.sid, {"base_scene_revision": 0, "utterance": "x", "selected_ids": ["bench-002"],
                                    "intent": {"action": "relocate", "resolved_target_ids": ["bench-002"]}})
        out = self.svc.restore_layout(self.sid, self.lay)
        self.assertEqual(out["error"]["code"], "pending_proposal")


def _turn(n, decision, utt=None, sel=None, sys=None):
    return {"dialog_id": "R1/x/no_preference/t0/task1", "turn": n, "persona_response": {"decision": decision, "utterance": utt, "selected_object_id": sel},
            "system": sys}


class FirstDelegation(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(PM.classify_utterance("こっちのベンチもいい感じに配置して"), "delegation")
        self.assertEqual(PM.classify_utterance("このベンチを木へ近づけて"), "concrete")
        self.assertEqual(PM.classify_utterance("木の近くにいい感じに置いて"), "delegation_with_constraint")
        self.assertEqual(PM.classify_utterance("これもお願い"), "unclassified")

    def test_first_request_is_fixed_and_not_replaced_by_later_success(self):
        turns = [_turn(1, "say", "このベンチを木へ近づけて", "bench-001", {"request_id": "r1"}),
                 _turn(2, "say", "これもお願い", "bench-002", {"request_id": "r2"}),
                 _turn(3, "say", "いい感じに配置して", None, {"request_id": "r3", "status": "proposed", "relation": "approach"}),
                 _turn(4, "say", "おまかせで配置して", None, {"request_id": "r4", "status": "proposed", "relation": "relocate_free"})]
        opp, amb, conc = PM.identify_first_delegation(turns)
        self.assertEqual((opp["turn"], opp["request_id"], opp["selected"]), (3, "r3", "bench-002"))    # 選択は直前の明示選択を引き継ぐ
        self.assertEqual([a["turn"] for a in amb], [2])        # 分類できない bench-002 への発話は裁定用に残す
        self.assertEqual(conc, [])

    def test_target_by_text(self):
        opp, _, _ = PM.identify_first_delegation([_turn(1, "say", "もう一つのベンチもいい感じに", "bench-001", {"request_id": "q"})])
        self.assertTrue(opp["target_by_text"])


class ReportRules(unittest.TestCase):
    def test_adoption_not_run_and_incomplete(self):
        sched = ["R1/L/distance_S/t0", "R1/L/no_preference/t0", "R2/L/distance_S/t0"]
        rows = [{"dialog_id": sched[0], "attempt": "0", "technical_failure": "1"},
                {"dialog_id": sched[0], "attempt": "1", "technical_failure": "0", "task1_outcome": "misinterpreted", "task1_success": "0"},
                {"dialog_id": sched[1], "attempt": "0", "technical_failure": "1"}]
        adopted, st = REP.adopt(sched, rows)
        self.assertEqual(adopted[sched[0]]["attempt"], "1")              # 最後に完了した試行（良い方を選ばない）
        self.assertEqual((st["not_run"], st["technical_retry_pending"], st["retried"]), (1, 1, 1))
        truth = json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]
        ops = REP.opportunities(sched, adopted, {p: t["groups"] for p, t in truth.items()})
        o = {(x["dialog_id"], x["task"]): x for x in ops}
        self.assertEqual((o[(sched[2], "task1")]["outcome"], o[(sched[2], "task1")]["success"]), ("not_run", 0))
        self.assertEqual(o[(sched[2], "task2")]["defined"], 0)            # R2 課題2は距離適合の分母から外す
        self.assertEqual(o[(sched[0], "task1")]["success"], 0)
        s = REP.summarize([x for x in ops if x["condition"] == "distance_S"])
        self.assertEqual((s["opportunities"], s["defined"], s["not_run"]), (4, 3, 2))
        self.assertFalse(REP.criteria({"distance_S": s, "no_preference": s}, complete=False)["judged"])

    def test_threshold_counts(self):
        def fake(n_def, succ):
            return {"defined": n_def, "opportunities": n_def + 3, "main_success": succ, "main_rate": succ / n_def, "reach_rate": 0.5,
                    "turn_limit_rate": 0.0, "corrections_mean": 1.0, "questions_new_plus_reshown_mean": 0.5, "constraint_violations": 0,
                    "s_rule_violations": 0}
        for n_def, need in ((33, 4), (66, 7)):
            ok = REP.criteria({"distance_S": fake(n_def, 10 + need), "no_preference": fake(n_def, 10)}, True)
            ng = REP.criteria({"distance_S": fake(n_def, 10 + need - 1), "no_preference": fake(n_def, 10)}, True)
            self.assertEqual((ok["main"]["required_success_diff"], ok["main"]["pass"], ng["main"]["pass"]), (need, True, False))


class C1Critical(unittest.TestCase):
    def test_types(self):
        exp = {"distance_kind": None, "scope": None, "scope_answer": None, "continues_previous": False, "distance_retract": False}
        self.assertEqual(DI.critical_errors(exp, {**exp, "distance_kind": "too_close", "scope": "unknown"}), ["fabricated_evidence"])
        e2 = {**exp, "distance_kind": "acceptable", "scope": "this_object"}
        self.assertEqual(DI.critical_errors(e2, {**e2, "scope": "general"}), ["over_generalization"])
        self.assertEqual(DI.critical_errors(e2, {**e2, "scope": "unknown"}), [])          # 範囲を控えめにするのは重大誤りではない
        self.assertEqual(DI.critical_errors(e2, {**e2, "distance_kind": "too_far"}), ["polarity_error"])
        self.assertEqual(DI.critical_errors(exp, {**exp, "distance_retract": True}), ["retraction_error"])
        self.assertEqual(DI.critical_errors(exp, {**exp, "scope_answer": "general"}), ["fabricated_scope_answer"])
        e3 = {**exp, "scope_answer": "this_object"}
        self.assertEqual(DI.critical_errors(e3, {**e3, "scope_answer": "general"}), ["over_generalization"])


class R3Consistency(unittest.TestCase):
    def test_text_labels_and_applicability_agree(self):
        p = json.loads((BACKEND_ROOT / "personas" / "personas_dist_v1.json").read_text(encoding="utf-8"))["personas"]["R3"]
        t = json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]["R3"]
        self.assertIsNone(p["temporary"])                                # bench-001 の事情を「今回だけ」として渡さない
        self.assertTrue(any("bench-001 だけ" in x for x in p["lasting_preferences"]))
        self.assertTrue(any("bench-002" in x and "当てはめるつもりはない" in x for x in p["lasting_preferences"]))
        self.assertEqual((t["b1_scope"], t["b2_scope"]), ("this_object", "this_object"))
        self.assertEqual(t["applicability"]["bench-002"], {"objects": ["bench-002"], "tasks": "all", "expiry": "lasting"})
        ev_b1 = {"target_object_id": "bench-001", "task_id": "t001"}
        ev_b2 = {"target_object_id": "bench-002", "task_id": "t001"}
        self.assertFalse(PM._truth_applicable(t, ev_b1, "t001"))          # bench-001 だけの事情を bench-002 へ使えば誤転用
        self.assertTrue(PM._truth_applicable(t, ev_b2, "t002"))           # bench-002 自身の継続的な好み（S は設計上使わない＝取りこぼし）
        r2 = json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]["R2"]
        self.assertFalse(PM._truth_applicable(r2, {"target_object_id": "bench-001", "task_id": "t001"}, "t002"))   # 課題の好みは課題2で失効

    def test_groups_cover_schedule(self):
        truth = json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]
        gs = [g for t in truth.values() for g in t["groups"].values()]
        self.assertEqual(len(gs), 12)
        self.assertEqual(sum(g != "undefined_interval" for g in gs), 11)   # 1配置あたり 11 機会 → 3配置で 33


if __name__ == "__main__":
    unittest.main()
