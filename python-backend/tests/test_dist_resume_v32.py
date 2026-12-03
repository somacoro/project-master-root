"""再開・集計の最小修正（dist-persona-v3.2・dist-persona-report-v3.1・dist-c0-check-v2.1、2026-12-03）の回帰確認。実通信なし（偽の通信）。
- 再開・技術的再試行では --trial-start・--trials の明示が要る。正規予定（分母）と違う予定では始めない。
- 送信前の上限判定で止まった開始不能（全役割で台帳記録 0）は再試行枠に数えない。途中まで呼んだ失敗は数える。
- 正規予定に無い行（別の試行）は除外して残し、他の run の正常な行を上書きしない。run をまたぐ重複は中止する。
- 運用上の通算上限（予算ファイルの operational_caps）が解釈器・H・M の max_calls へ転記される。"""
import csv
import json
import os
import sys
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT, load_config

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
sys.path.insert(0, str(BACKEND_ROOT / "tests"))
import dist_c0_check as C0                                 # noqa: E402
import dist_persona as R                                   # noqa: E402
import dist_persona_report as REP                          # noqa: E402
from dist_fake_llm import Fake                             # noqa: E402
import test_dist_persona_runner as TPR                     # noqa: E402

S = "R1/sim-303-0/distance_S/t0"


class Base(unittest.TestCase):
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

    def prog(self, run="x"):
        return [json.loads(l) for l in open(self.t / run / "progress.jsonl", encoding="utf-8")]


class ResumeArgs(Base):
    def test_resume_requires_explicit_trials_and_same_schedule(self):
        self.run_("--conditions", "distance_S")
        n0 = len(self.prog())
        for extra in (("--resume",), ("--resume", "--retry-technical"), ("--resume", "--trial-start", "0")):
            with self.assertRaises(SystemExit) as e:
                self.run_("--conditions", "distance_S", *extra)
            self.assertIn("--trial-start", str(e.exception))
        with self.assertRaises(SystemExit) as e:          # 試行番号の取り違え（正規予定は試行0）
            self.run_("--conditions", "distance_S", "--resume", "--trial-start", "1", "--trials", "1")
        self.assertIn("正規予定", str(e.exception))
        with self.assertRaises(SystemExit) as e:          # 分母を変える（条件を足す）
            self.run_("--conditions", "distance_S,no_preference", "--resume", "--trial-start", "0", "--trials", "1")
        self.assertIn("正規予定", str(e.exception))
        self.assertEqual(len(self.prog()), n0)             # 何も始めていない
        canon = json.loads((self.t / "x" / R.CANON).read_text(encoding="utf-8"))
        self.assertEqual((canon["trials"], canon["scheduled"]), ([0], [S]))


class StartBlocked(Base):
    def test_pre_send_block_does_not_use_retry_slot(self):
        self.run_("--conditions", "distance_S", "--approve-cost-usd", "0.000000001")     # 最初の送信の前に上限判定で止まる
        r0 = self.rows()[0]
        self.assertEqual((r0["technical_failure"], r0["api_calls_attempt"], r0["start_blocked_pre_send"]), ("1", "0", "1"))
        led = self.t / "ledger.jsonl"
        self.assertEqual(sum(1 for l in open(led, encoding="utf-8") if l.strip()) if led.exists() else 0, 0)   # 送信の試みも 0
        # 通常の再開（--retry-technical なし）でも、開始不能の対話は未実行として始める。途中で通信断 → モデル対話の試行1回目
        self.run_("--conditions", "distance_S", "--resume", "--trial-start", "0", "--trials", "1", fake=Fake(fail_persona_call=2))
        r1 = self.rows()[1]
        self.assertEqual((r1["attempt"], r1["technical_failure"], r1["start_blocked_pre_send"]), ("1", "1", "0"))
        self.assertGreater(int(r1["api_calls_attempt"]), 0)
        # 技術的再試行: 開始不能を数えないので、まだ1回やり直せる（旧規則では done が2回で打ち切り）
        self.run_("--conditions", "distance_S", "--resume", "--retry-technical", "--trial-start", "0", "--trials", "1")
        rows = self.rows()
        self.assertEqual([r["attempt"] for r in rows], ["0", "1", "2"])
        self.assertEqual(rows[2]["technical_failure"], "0")
        self.run_("--conditions", "distance_S", "--resume", "--retry-technical", "--trial-start", "0", "--trials", "1")
        self.assertEqual(len(self.rows()), 3)                                          # 上限（モデル対話2回）に達した
        self.assertEqual(sum(1 for p in self.prog() if p["status"] == "started"), 3)   # 運用上の開始は履歴に残る
        rep = REP.main([str(self.t / "x")])
        self.assertEqual(rep["attempt_status"], {"completed": 1, "retried": 1})
        self.assertEqual([x["dialog_id"] for x in rep["start_blocked_pre_send"]], [S])
        self.assertTrue(rep["complete"])

    def test_partial_api_failure_is_not_start_blocked(self):
        self.run_("--conditions", "distance_S", fake=Fake(fail_persona_call=2))
        r = self.rows()[0]
        self.assertEqual((r["technical_failure"], r["start_blocked_pre_send"]), ("1", "0"))
        self.assertGreater(int(r["api_calls_attempt"]), 0)


class CrossRun(Base):
    def make_two(self):
        self.run_("--conditions", "distance_S")                                         # run x: 試行0（正常）
        R.main(["--run-id", "y", "--fake", "--approve-cost-usd", "1.0", "--personas", "R1", "--layouts", "1", "--conditions", "distance_S",
                "--budget", self.budget(), "--freeze", str(self.freeze), "--out-root", str(self.t), "--trial-start", "1", "--trials", "1"],
               transport=Fake(fail_persona_call=1))                                     # run y: 試行1（技術的失敗）
        x, y = self.t / "x", self.t / "y"
        bad = dict(list(csv.DictReader(open(x / "dialogs.csv", encoding="utf-8-sig")))[0])
        bad.update(technical_failure="1", session_id="wrong-trial-in-y")                # y に混入した試行0の失敗行
        ys = list(csv.DictReader(open(y / "dialogs.csv", encoding="utf-8-sig"))) + [bad]
        R._write(y / "dialogs.csv", ys)
        return x, y

    def test_wrong_trial_row_is_excluded_and_does_not_overwrite(self):
        x, y = self.make_two()
        info = {}
        sched, rows, _ = REP.load([x, y], info)
        adopted, _ = REP.adopt(sched, rows)
        self.assertEqual((adopted[S]["_run"], adopted[S]["technical_failure"]), (str(x), "0"))
        self.assertEqual([(e["dialog_id"], e["reason"]) for e in info["excluded_rows"]], [(S, "not_in_canonical_schedule")])
        self.assertEqual(C0.check(y, 303)["excluded_rows"][0]["session_id"], "wrong-trial-in-y")

    def test_cross_run_duplicate_without_canonical_is_refused(self):
        x, y = self.make_two()
        (y / R.CANON).unlink()                                                          # 正規予定が無く、履歴の予定に試行0が混ざった run
        m = json.loads((y / "meta.json").read_text(encoding="utf-8"))
        m["scheduled"] = m["scheduled"] + [S]
        (y / "meta.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(SystemExit) as e:
            REP.load([x, y])
        self.assertIn("無言で採用・上書きしない", str(e.exception))


class OperationalCaps(Base):
    def test_caps_are_transferred_to_roles_and_nothing_else_changes(self):
        p = self.t / "b2.json"
        p.write_text(json.dumps({"approved_additional_usd": 1.0, "ledger_at_approval_usd": 0.0, "human_checks_done": True,
                                 "operational_caps": {"max_calls_total": 8000, "max_output_tokens_total": 1200000}}), encoding="utf-8")
        cfg, info = R.gate(load_config(), str(p), str(self.freeze), 1.0, "cap-test")
        base, _ = R.gate(load_config(), self.budget(), str(self.freeze), 1.0, "cap-test")
        self.assertEqual((cfg["api"]["max_calls_total"], cfg["api"]["max_output_tokens_total"]), (8000, 1200000))
        self.assertEqual({k: cfg[k]["max_calls"] for k in ("llm", "history_llm", "context_memory_llm")},
                         {"llm": 8000, "history_llm": 8000, "context_memory_llm": 8000})
        self.assertEqual(info["operational_caps"]["max_calls_total"], {"config_file": 4000, "applied": 8000})
        for k in ("llm", "history_llm", "context_memory_llm"):
            base[k]["max_calls"] = 8000
        base["api"].update(max_calls_total=8000, max_output_tokens_total=1200000)
        self.assertEqual(cfg, base)                                                     # モデル・出力上限・プロンプト版などは同じ
        self.assertEqual(load_config()["api"]["max_calls_total"], 4000)                 # 設定ファイルは変えない


if __name__ == "__main__":
    unittest.main()
