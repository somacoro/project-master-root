"""距離方式のペルソナ評価ランナー（dist-persona-v3）を偽の通信で確かめる。実通信・.env の読み込みなし。
門（未承認・凍結不一致・人手確認未完了での拒否）、送受信の記録（認証ヘッダーなし）、行動評価と内部監査の分離、
技術的失敗（通信断）、中断からの再開。"""
import csv
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend import llm_client
from plaza_backend.config import BACKEND_ROOT

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import dist_persona as R                                   # noqa: E402
from dist_fake_llm import Fake                             # noqa: E402


class Runner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        self.env = (llm_client._ENV_LOADED, os.environ.get("OPENAI_API_KEY"), llm_client.http_transport, llm_client.Ledger.append)
        llm_client._ENV_LOADED = True                      # .env を読まない（偽のキー）
        os.environ["OPENAI_API_KEY"] = "fake-test-key-not-real"
        self.freeze = self.t / "freeze.json"
        R.write_freeze(self.freeze)

    def tearDown(self):
        llm_client._ENV_LOADED, key, llm_client.http_transport, llm_client.Ledger.append = self.env
        if key is None:
            os.environ.pop("OPENAI_API_KEY", None)
        else:
            os.environ["OPENAI_API_KEY"] = key
        self.tmp.cleanup()

    def budget(self, approved=1.0, human=True):
        p = self.t / "budget.json"
        p.write_text(json.dumps({"approved_additional_usd": approved, "ledger_at_approval_usd": 0.0, "human_checks_done": human}), encoding="utf-8")
        return str(p)

    def run_(self, *extra, fake=None, budget=None, freeze=None):
        argv = ["--run-id", "x", "--fake", "--approve-cost-usd", "1.0", "--personas", "R1", "--layouts", "1", "--budget", budget or self.budget(),
                "--freeze", str(freeze or self.freeze), "--out-root", str(self.t), *extra]
        return R.main(argv, transport=fake or Fake())

    def rows(self):
        return list(csv.DictReader(open(self.t / "x" / "dialogs.csv", encoding="utf-8-sig")))

    def test_refuses_without_approval_freeze_or_human_check(self):
        with self.assertRaises(SystemExit) as e:
            self.run_(budget=self.budget(approved=None))
        self.assertIn("未承認", str(e.exception))
        with self.assertRaises(SystemExit) as e:
            self.run_(budget=self.budget(human=False))
        self.assertIn("人手", str(e.exception))
        fz = json.loads(self.freeze.read_text(encoding="utf-8"))
        fz["files"][next(iter(fz["files"]))] = "0" * 64
        bad = self.t / "bad.json"
        bad.write_text(json.dumps(fz), encoding="utf-8")
        with self.assertRaises(SystemExit) as e:
            self.run_(freeze=bad)
        self.assertIn("凍結", str(e.exception))
        with self.assertRaises(SystemExit) as e:          # --fake なのに偽の通信が無い（実通信へ落ちない）
            R.main(["--run-id", "y", "--fake", "--out-root", str(self.t), "--budget", self.budget(), "--freeze", str(self.freeze), "--approve-cost-usd", "1"])
        self.assertIn("偽の transport", str(e.exception))
        # 未承認の予算ファイルでは、--fake なしでも実APIを始めない（2026-12-02: 既定の予算ファイルは承認済みになったので、
        # 既定のファイルを読まずに未承認の写しで確かめる。承認後に既定のファイルでこのテストが実通信へ進むことを防ぐ）
        with self.assertRaises(SystemExit) as e:
            R.main(["--run-id", "z", "--out-root", str(self.t), "--budget", self.budget(approved=None), "--freeze", str(self.freeze),
                    "--approve-cost-usd", "1"])
        self.assertIn("未承認", str(e.exception))

    def test_full_path_records_and_separates_behavior_from_audit(self):
        self.run_()
        rows = {r["condition"]: r for r in self.rows()}
        self.assertEqual(set(rows), set(R.CONDS))
        for c, r in rows.items():
            self.assertEqual((r["technical_failure"], r["task1_reached"], r["task2_reached"]), ("0", "1", "1"), c)
            self.assertEqual((r["task1_outcome"], r["task2_outcome"], r["task1_opportunity_class"]), ("ok", "ok", "delegation"))
            self.assertIn("task1_in_interval", r)
            self.assertEqual(r["task2_restore_status"], "ok")           # 課題2は初期配置から
            self.assertEqual((r["task1_constraint_violations"], r["task2_constraint_violations"]), ("0", "0"))
        self.assertEqual(rows["distance_S"]["task2_s_rule_violation"], "0")
        self.assertEqual(rows["distance_S"]["task1_audit"], "auditable")
        for c in ("history_llm", "context_memory_llm"):
            self.assertEqual((rows[c]["task1_audit"], rows[c]["task1_misuse"]), ("not_auditable", ""))      # 0 とは書かない
        self.assertEqual(rows["no_preference"]["task1_audit"], "no_learning")
        calls = [json.loads(l) for l in open(self.t / "x" / "record" / "api_calls.jsonl", encoding="utf-8")]
        text = json.dumps(calls, ensure_ascii=False)
        self.assertNotIn("fake-test-key-not-real", text)
        self.assertNotIn("Authorization", text)
        self.assertTrue(all(c["transport"]["outcome"] == "response" and c["transport"]["request"]["messages"] for c in calls))
        roles = {c["ledger"]["role"] for c in calls}
        self.assertTrue({"interpreter", "persona_user", "history_selector"} <= roles)
        self.assertTrue(all(c["context"].get("dialog") for c in calls))
        meta = json.loads((self.t / "x" / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual((meta["status"], len(meta["scheduled"])), ("completed", 4))
        import dist_c0_check as C
        self.assertTrue(C.check(self.t / "x", 303)["pass"])          # C0 の技術経路の検査（偽の通信）
        import dist_persona_report as REP
        rep = REP.main([str(self.t / "x")])
        self.assertTrue(rep["complete"])
        self.assertEqual(rep["by_condition"]["distance_S"]["defined"], 2)
        self.assertTrue(rep["criteria_S_vs_N"]["judged"])
        self.assertEqual(rep["audit"][2]["misuse"], "")                  # H は監査不可（0 ではない）

    def test_network_failure_is_technical_and_recorded(self):
        self.run_("--conditions", "distance_S", fake=Fake(fail_persona_call=2))
        r = self.rows()[0]
        self.assertEqual((r["technical_failure"], r["task1_stop"], r["task2_stop"]), ("1", "network", "not_started"))
        calls = [json.loads(l) for l in open(self.t / "x" / "record" / "api_calls.jsonl", encoding="utf-8")]
        self.assertTrue(any(c["transport"] and c["transport"]["outcome"] == "exception" for c in calls))

    def test_retry_technical_once_and_adopt_last(self):
        self.run_("--conditions", "distance_S", fake=Fake(fail_persona_call=2))
        self.run_("--conditions", "distance_S", "--resume", "--retry-technical", "--trial-start", "0", "--trials", "1")
        rows = self.rows()
        self.assertEqual([r["attempt"] for r in rows], ["0", "1"])
        self.assertTrue(rows[1]["session_id"].endswith("__r1"))
        self.assertEqual(rows[1]["technical_failure"], "0")
        self.run_("--conditions", "distance_S", "--resume", "--retry-technical", "--trial-start", "0", "--trials", "1")   # 技術的失敗でなければやり直さない
        self.assertEqual(len(self.rows()), 2)
        import dist_persona_report as REP
        rep = REP.main([str(self.t / "x")])
        self.assertEqual(rep["attempt_status"].get("retried"), 1)
        self.assertTrue(rep["complete"])

    def test_resume_skips_done_and_reruns_interrupted(self):
        # v3.2: 再開は同じ予定（分母）でだけ行う。初回に全予定を作り、--only で no_preference だけを実行する
        self.run_("--conditions", "no_preference,distance_S", "--only", "R1/sim-303-0/no_preference/t0")
        out = self.t / "x"
        with open(out / "progress.jsonl", "a", encoding="utf-8") as f:     # 途中で止まった対話を作る
            f.write(json.dumps({"dialog_id": "R1/sim-303-0/distance_S/t0", "status": "started"}) + "\n")
        self.run_("--conditions", "no_preference,distance_S", "--resume", "--trial-start", "0", "--trials", "1")
        rows = self.rows()
        self.assertEqual([r["condition"] for r in rows], ["no_preference", "distance_S"])     # 完了済みは繰り返さない
        self.assertTrue(rows[1]["session_id"].endswith("__r1"))
        prog = [json.loads(l) for l in open(out / "progress.jsonl", encoding="utf-8")]
        self.assertIn("interrupted_marked", [p["status"] for p in prog])


class Diag(Runner):
    def test_interp_diag_runs_with_fake_and_refuses_unapproved(self):
        import dist_interp_diag as DI
        with self.assertRaises(SystemExit):
            DI.main(["--run-id", "d0", "--split", "eval", "--fake", "--approve-cost-usd", "1", "--budget", self.budget(approved=None),
                     "--freeze", str(self.freeze), "--out-root", str(self.t)], transport=Fake())
        out = DI.main(["--run-id", "d1", "--split", "eval", "--fake", "--approve-cost-usd", "1", "--budget", self.budget(),
                       "--freeze", str(self.freeze), "--out-root", str(self.t)], transport=Fake())
        s = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual((s["n"], s["errors"]), (16, 0))
        self.assertIn("pass", s["c1_criterion"])
        self.assertIn("fabricated_evidence", s["c1_criterion"]["critical_types"])
        self.assertTrue((out / "record" / "api_calls.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
