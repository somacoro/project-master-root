"""評価規約の追加（2026-12-02 後半）: 5対話連続の技術的失敗での停止（dist-persona-v3.1）、C1 の欠測と出力失敗の区別と3値判定
（dist-interp-diag-v3）、課題単位の採点と意味上の誤転用の別列（dist-persona-report-v3）、C0 の観測件数と3値（dist-c0-check-v2）。
実通信なし（偽の通信）。"""
import csv
import json
import os
import sys
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT
from plaza_backend.llm_interpreter import ProviderError

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
sys.path.insert(0, str(BACKEND_ROOT / "tests"))
import dist_c0_check as C0                                 # noqa: E402
import dist_interp_diag as DI                              # noqa: E402
import dist_persona_report as REP                          # noqa: E402
from dist_fake_llm import Fake                             # noqa: E402
import test_dist_persona_runner as TPR                     # noqa: E402  （TestCase を名前空間に置かない＝二重実行しない）


class Runner(unittest.TestCase):
    """test_dist_persona_runner.Runner の準備だけを借りる（そのテストは継承しない）。台帳はテストごとの一時ファイル。"""
    budget, run_, rows = TPR.Runner.budget, TPR.Runner.run_, TPR.Runner.rows

    def setUp(self):
        TPR.Runner.setUp(self)
        self._ledger_env = os.environ.get("PLAZA_API_LEDGER")
        os.environ["PLAZA_API_LEDGER"] = str(self.t / "ledger.jsonl")

    def tearDown(self):
        if self._ledger_env is None:
            os.environ.pop("PLAZA_API_LEDGER", None)
        else:
            os.environ["PLAZA_API_LEDGER"] = self._ledger_env
        TPR.Runner.tearDown(self)


class StopAfterConsecutiveTechnical(Runner):
    def test_five_consecutive_technical_dialogs_stop_and_rest_not_run(self):
        out = self.run_("--personas", "R1,R2", fake=Fake(fail_on=range(1, 100000)))      # すべての呼び出しが通信断
        meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["status"], "stopped_by_consecutive_technical_dialogs")
        self.assertEqual(meta["stop"]["reason"], "consecutive_technical_dialogs")
        self.assertEqual(len(meta["stop"]["consecutive_technical_dialogs"]), 5)
        self.assertEqual(meta["stop"]["trigger_dialog"], meta["stop"]["consecutive_technical_dialogs"][-1])
        self.assertEqual(len(meta["not_run"]), 3)                       # 8 対話の予定のうち残り 3 は not_run
        self.assertEqual(meta["stop"]["not_run_after_stop"], meta["not_run"])
        prog = [json.loads(l) for l in open(out / "progress.jsonl", encoding="utf-8")]
        self.assertEqual([p for p in prog if p["status"] == "run_stopped"][0]["reason"], "consecutive_technical_dialogs")
        rep = REP.main([str(out)])
        self.assertFalse(rep["complete"])                               # not_run とやり直し待ちがあるので判定しない
        self.assertFalse(rep["criteria_S_vs_N"]["judged"])
        self.assertEqual(rep["run_stops"][0]["reason"], "consecutive_technical_dialogs")

    def test_non_consecutive_failures_do_not_stop(self):
        out = self.run_("--personas", "R1", fake=Fake(fail_persona_call=2))   # 1 対話だけ技術的失敗
        meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["status"], "completed")
        self.assertIsNone(meta["stop"])


class C1Rules(unittest.TestCase):
    def rows(self, n_match, n_crit=0, n_missing=0, n_invalid=0):
        rows, k = [], 0
        for _ in range(n_match):
            rows.append({"id": f"e{k}", "attempt": 0, "match_draft_label": 1, "critical": "", "failure_class": ""}); k += 1
        for _ in range(n_crit):
            rows.append({"id": f"e{k}", "attempt": 0, "match_draft_label": 0, "critical": "polarity_error", "failure_class": ""}); k += 1
        for _ in range(n_missing):
            rows.append({"id": f"e{k}", "attempt": 0, "match_draft_label": 0, "critical": "", "failure_class": "technical_missing"}); k += 1
        for _ in range(n_invalid):
            rows.append({"id": f"e{k}", "attempt": 0, "match_draft_label": 0, "critical": "", "failure_class": "model_output_invalid"}); k += 1
        while k < 16:
            rows.append({"id": f"e{k}", "attempt": 0, "match_draft_label": 0, "critical": "", "failure_class": ""}); k += 1
        return rows

    def test_three_valued_verdict(self):
        self.assertEqual(DI.c1_summary(self.rows(16), "eval")["status"], "pass")
        self.assertEqual(DI.c1_summary(self.rows(14), "eval")["status"], "pass")
        self.assertEqual(DI.c1_summary(self.rows(15, n_missing=1), "eval")["status"], "incomplete")     # 欠測が残る間は合格にしない
        self.assertEqual(DI.c1_summary(self.rows(12, n_missing=2), "eval")["status"], "incomplete")     # 欠測が全部一致なら 14 に届く
        self.assertEqual(DI.c1_summary(self.rows(11, n_missing=2), "eval")["status"], "fail")           # 欠測を全部一致としても 13
        self.assertEqual(DI.c1_summary(self.rows(14, n_crit=1, n_missing=1), "eval")["status"], "fail")  # 重大誤りが既にある
        self.assertEqual(DI.c1_summary(self.rows(13, n_invalid=3), "eval")["status"], "fail")           # 出力の失敗は不一致
        self.assertEqual(DI.c1_summary(self.rows(16)[:10], "dev")["status"], "not_applicable")

    def test_retry_adopts_last_attempt_and_limits_to_one(self):
        rows = self.rows(15, n_missing=1)
        s = DI.c1_summary(rows, "eval")
        self.assertEqual(s["technical_retry_available"], ["e15"])
        rows.append({"id": "e15", "attempt": 1, "match_draft_label": 1, "critical": "", "failure_class": ""})
        self.assertEqual(DI.c1_summary(rows, "eval")["status"], "pass")
        rows2 = self.rows(15, n_missing=1) + [{"id": "e15", "attempt": 1, "match_draft_label": 0, "critical": "", "failure_class": "technical_missing"}]
        s2 = DI.c1_summary(rows2, "eval")
        self.assertEqual((s2["status"], s2["technical_retry_available"]), ("incomplete", []))      # 2 回目も欠測なら再取得しない

    def test_failure_class(self):
        self.assertEqual(DI.failure_class(ProviderError("budget: 超過"), []), "technical_missing")
        self.assertEqual(DI.failure_class(ProviderError("LLM解釈に失敗（2回）"), [{"raw": None}, {"raw": None}]), "technical_missing")
        self.assertEqual(DI.failure_class(ProviderError("LLM解釈に失敗（2回）"), [{"raw": None}, {"raw": "{bad"}]), "model_output_invalid")
        self.assertEqual(DI.failure_class(KeyError("x"), []), "technical_missing")          # 診断側の不具合をモデルの失敗にしない


class C1WithFakeTransport(Runner):
    def test_network_missing_is_not_scored_and_retry_fills(self):
        fk = Fake(fail_on=range(1, 5))                  # 最初の項目は再試行を含めて通信断（課金不明分は台帳で予備計上される）
        out = DI.main(["--run-id", "c1", "--split", "eval", "--fake", "--approve-cost-usd", "50", "--budget", self.budget(approved=50),
                       "--freeze", str(self.freeze), "--out-root", str(self.t)], transport=fk)
        s = json.loads((out / "summary.json").read_text(encoding="utf-8"))["c1_criterion"]
        self.assertTrue(s["technical_missing"])
        self.assertIn(s["status"], ("incomplete", "fail"))
        self.assertFalse(s["pass"])
        rows = list(csv.DictReader(open(out / "results.csv", encoding="utf-8-sig")))
        self.assertTrue(all(r["match_draft_label"] == "0" and r["critical"] == "" for r in rows if r["failure_class"] == "technical_missing"))
        DI.main(["--run-id", "c1", "--split", "eval", "--fake", "--retry-technical", "--approve-cost-usd", "50", "--budget", self.budget(approved=50),
                 "--freeze", str(self.freeze), "--out-root", str(self.t)], transport=Fake())
        s2 = json.loads((out / "summary.json").read_text(encoding="utf-8"))["c1_criterion"]
        self.assertEqual(s2["technical_missing"], [])
        self.assertEqual(s2["obtained"], 16)
        self.assertIn(s2["status"], ("pass", "fail"))


class TaskLevelScoring(unittest.TestCase):
    def test_final_attempt_tasks_are_kept_and_not_combined(self):
        did = "R1/L/distance_S/t0"
        rows = [  # 初回: 課題1 は区間外、課題2 は成功。再試行: 課題1 は成功、課題2 は技術的に観測できず
            {"dialog_id": did, "attempt": "0", "technical_failure": "1", "task1_outcome": "ok", "task1_success": "0", "task1_stop": "finish",
             "task2_outcome": "ok", "task2_success": "1", "task2_stop": "network"},
            {"dialog_id": did, "attempt": "1", "technical_failure": "1", "task1_outcome": "ok", "task1_success": "1", "task1_stop": "finish",
             "task2_outcome": "not_reached_technical", "task2_success": "0", "task2_stop": "network"}]
        adopted, st = REP.adopt([did], rows)
        self.assertEqual(st["technical_final"], 1)
        truth = json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]
        ops = {o["task"]: o for o in REP.opportunities([did], adopted, {p: t["groups"] for p, t in truth.items()})}
        self.assertEqual((ops["task1"]["success"], ops["task1"]["observed"], ops["task1"]["adopted_attempt"]), (1, 1, "1"))
        self.assertEqual((ops["task2"]["success"], ops["task2"]["observed"]), (0, 0))      # 初回の課題2の成功を組み合わせない
        s = REP.summarize(list(ops.values()))
        self.assertEqual((s["main_success"], s["unobserved_tasks"]), (1, 1))

    def test_rule_violation_and_semantic_misuse_are_separate(self):
        ops = [{"defined": 1, "success": 1, "outcome": "ok", "reached": 1, "audit": "auditable", "s_rule_violation": "0", "misuse": "1", "missed": "0",
                "observed": 1, "truncated_by_technical": 0, "in_interval": "1", "violation_m": "0", "accepted_as_is": "1", "covered": "1"}]
        s = REP.summarize(ops)
        self.assertEqual((s["s_rule_violations"], s["s_semantic_misuse"], s["s_audited_tasks"]), (0, 1, 1))
        crit = REP.criteria({"distance_S": {**s, "main_rate": 1.0, "reach_rate": 1.0, "turn_limit_rate": 0, "corrections_mean": 0,
                                            "questions_new_plus_reshown_mean": 0},
                             "no_preference": {**s, "main_success": 0, "main_rate": 0.0, "reach_rate": 1.0, "turn_limit_rate": 0,
                                               "corrections_mean": 0, "questions_new_plus_reshown_mean": 0}}, True)
        self.assertTrue(crit["s_rule_violations"]["pass"])
        self.assertEqual(crit["reported_not_gated"]["s_semantic_misuse"], 1)        # 規則違反 0 でも意味上の誤転用は別に出る


class C0Observed(Runner):
    def test_unobserved_checks_are_not_pass(self):
        self.run_()
        s = C0.check(self.t / "x", 303)
        self.assertEqual(s["verdict"], "pass")
        self.assertGreater(s["per_check"]["scope_expiry"]["observed_items"], 0)
        # 距離の証拠を消した記録では、範囲の失効・ID の対応の一部は「未観測」になり、合格と数えない
        for p in (self.t / "x" / "sessions").glob("*distance_S*/committed_scene.json"):
            d = json.loads(p.read_text(encoding="utf-8"))
            d["preference_state"]["distance"]["evidence"] = []
            p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        s2 = C0.check(self.t / "x", 303)
        dS = next(x for x in s2["dialog_checks"] if x["condition"] == "distance_S")
        self.assertEqual(dS["scope_expiry"]["status"], "not_observed")
        self.assertIn(dS["verdict"], ("incomplete_observation",))
        self.assertEqual(s2["verdict"], "incomplete_observation")
        self.assertFalse(s2["pass"])


if __name__ == "__main__":
    unittest.main()
