"""次版の分岐する対話のランナー（nextver_persona.py）の無料確認。偽の通信と台本の利用者役。評価対象外。"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import nextver_persona as NP                                # noqa: E402


class Runner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = {k: os.environ.get(k) for k in ("PLAZA_API_LEDGER", "PLAZA_API_DISABLED")}
        os.environ["PLAZA_API_LEDGER"] = str(Path(self.tmp.name) / "ledger.jsonl")
        os.environ["PLAZA_API_DISABLED"] = "1"

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_fake_dialogs_and_resume(self):
        argv = ["--run-id", "f", "--fake", "--personas", "P1", "--layouts", "1", "--trial-start", "0", "--trials", "1", "--out-root", self.tmp.name]
        out = NP.main(argv)
        rows = [json.loads(l) for l in open(out / "dialogs.jsonl", encoding="utf-8")]
        self.assertEqual([r["condition"] for r in rows], ["llm_A_history", "llm_B_state"])
        self.assertEqual([r["task1_b_state_shown"] for r in rows], [False, True])       # A でも B の状態を記録するが、入力には入れない
        self.assertTrue(all(r["technical_failure"] == 0 for r in rows))
        calls = [json.loads(l) for l in open(out / "record" / "api_calls.jsonl", encoding="utf-8")]
        self.assertFalse(any("fake-not-real" in json.dumps(c) for c in calls))
        n = len(calls)
        NP.main(argv + ["--resume"])                                                     # 完了した対話は再実行しない
        self.assertEqual(len(open(out / "record" / "api_calls.jsonl", encoding="utf-8").readlines()), n)
        with self.assertRaises(SystemExit):                                              # 予定を後から変えない
            NP.main(argv[:-4] + ["--trials", "2", "--out-root", self.tmp.name, "--resume"])

    def test_real_api_refused_without_unseen_approval(self):
        b = Path(self.tmp.name) / "b.json"
        b.write_text(json.dumps({"approvals": {}, "human_checks": {"unseen_evaluation_done": False}}), encoding="utf-8")
        os.environ.pop("PLAZA_API_DISABLED", None)
        with self.assertRaises(SystemExit) as cm:
            NP.main(["--run-id", "r", "--personas", "P1", "--layouts", "1", "--trial-start", "0", "--trials", "1", "--out-root", self.tmp.name,
                     "--budget", str(b)])
        self.assertIn("承認", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
