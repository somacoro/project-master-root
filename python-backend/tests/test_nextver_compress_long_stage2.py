"""長系列の圧縮診断・第2段階の前の運用・集計の修正の無料回帰（偽の通信・一時台帳。実API なし）。

- 変わった C の欠測は旧 C で補わず、入力不変の 2 機会だけ payload の一致を確かめて旧 C を使う。
- 内部の再試行（同じ実行の中の 2 回目の送信）は成功しても数え、追加の技術的再試行の上限（両役割で 4）で止まる。
- 再開しても、台帳から数えた残量だけで送る（再試行の枠を新たに与えない。1 セルの再試行は最大 1 回）。
- 実解釈の後の検査が不合格なら、候補選択を始めない（送信 0）。
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT
from plaza_backend.llm_client import BudgetExceeded, Ledger

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import nextver_compress_long as CL                      # noqa: E402

SHORT_OPPS = CL.SHORT_OPPS
REBUILD = CL.CL / "free" / "rebuild_short_v2.jsonl"


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        self.old = {k: os.environ.get(k) for k in ("PLAZA_API_LEDGER", "PLAZA_API_DISABLED")}
        os.environ["PLAZA_API_LEDGER"] = str(self.t / "ledger.jsonl")
        os.environ["PLAZA_API_DISABLED"] = "1"
        self.budget = self.t / "budget.json"
        self.budget.write_text(json.dumps({"approvals": {"compress_long_stage2": {
            "approved_usd": 3.0, "ledger_at_approval_usd": 0.0, "absolute_cap_usd": 3.0, "max_calls_total": 10000,
            "max_output_tokens_total": 1500000, "max_interpreter_calls": 85, "max_selection_calls": 94, "max_api_calls_this_frame": 180,
            "max_extra_technical_retries": 4, "max_technical_retries_per_cell": 1}}}), encoding="utf-8")

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def ledger(self):
        cfg = CL.cfg_free()
        return Ledger(CL.ledger_path(cfg), cfg["api"])

    def long_setup(self):
        """L1 だけの偽の履歴 → 機会の表 → 検査 → 短系列の検査 → 選択の前の固定。"""
        spec = json.loads(CL.SPEC_LONG.read_text(encoding="utf-8"))
        spec["sequences"] = spec["sequences"][:1]
        sp = self.t / "spec.json"
        sp.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        run = self.t / "hist"
        CL.main(["histories", "--fake", "--spec", str(sp), "--run-dir", str(run), "--run-id", "nv15-cmplong-hist-test"])
        (self.t / "design.json").write_text(json.dumps({"freeze_id": "test-design"}), encoding="utf-8")
        CL.main(["opportunities", "--spec", str(sp), "--run-dir", str(run), "--out", str(self.t / "opps.jsonl"),
                 "--freeze-out", str(self.t / "post.json"), "--design-freeze", str(self.t / "design.json")])
        CL.main(["check-inputs", "--spec", str(sp), "--opportunities", str(self.t / "opps.jsonl"), "--out", str(self.t / "checks.json")])
        CL.main(["check-short", "--out", str(self.t / "short_checks.json")])
        return sp

    def preselect(self, checks="checks.json"):
        CL.main(["freeze-preselect", "--opportunities", str(self.t / "opps.jsonl"), "--opp-freeze", str(self.t / "post.json"),
                 "--checks", str(self.t / checks), "--short-checks", str(self.t / "short_checks.json"), "--budget", str(self.budget),
                 "--out", str(self.t / "presel.json")])


class ShortReport(Env):
    def test_missing_changed_C_is_not_filled_and_only_two_old_C_reused(self):
        CL.main(["check-short", "--out", str(self.t / "short_checks.json")])
        chk = json.loads((self.t / "short_checks.json").read_text(encoding="utf-8"))
        self.assertTrue(chk["summary"]["pass"])
        self.assertEqual(sorted(chk["summary"]["old_C_reusable"]), ["Q3|O2", "Q8|O1"])
        opps = [o for o in CL._jsonl(SHORT_OPPS) if o.get("reached")]
        cells = CL.short_cells(opps, REBUILD)
        out = self.t / "short"
        out.mkdir()
        (out / "plan.json").write_text(json.dumps({"cells": cells}), encoding="utf-8")
        old = {r["cell"]: r for r in CL._jsonl(CL.SHORT_SEL / "selections.jsonl")}
        got = [c for c in cells if c.endswith("|C|r0") and c.startswith(("Q1", "Q2"))]      # 一部だけ取得したことにする
        with open(out / "selections.jsonl", "w", encoding="utf-8") as f:
            for c in got:
                f.write(json.dumps({**old[c], "cell": c}, ensure_ascii=False) + "\n")
        rep = CL.report_short_v2(out, SHORT_OPPS, CL.cfg_free(), self.t / "short_checks.json", REBUILD)
        self.assertEqual(rep["execution"]["C_v2"]["planned"], 28)
        self.assertEqual(rep["execution"]["C_v2"].get("obtained"), len(got))
        self.assertEqual(rep["execution"]["C_v2"].get("not_run"), 28 - len(got))
        self.assertFalse(rep["execution"]["C_v2"]["complete"])
        self.assertEqual(len(rep["reuse"]["missing_C_v2_cells_not_filled"]), 28 - len(got))
        self.assertEqual({r["cell"].split("|C|")[0] for r in rep["reuse"]["old_C_reused_cells"]}, {"Q3|O2", "Q8|O1"})
        self.assertTrue(all(r["payload_match"] for r in rep["reuse"]["old_C_reused_cells"]))
        # 欠けた C は旧版の成績で埋めない: 区間内は取得したセル＋入力不変の旧 C だけから数える
        main_c = rep["main_C_v2_with_reused_F_R"]["C"]
        self.assertLessEqual(main_c["completed"], len(got) + 4)
        self.assertEqual(rep["main_C_v2_with_reused_F_R"]["F"]["in_interval"], 28)


class Guard(Env):
    def test_internal_retry_counted_and_retry_cap_stops(self):
        self.long_setup()
        self.preselect()
        CL.main(["select", "--fake", "--fake-policy", "invalid_once", "--opportunities", str(self.t / "opps.jsonl"),
                 "--checks", str(self.t / "checks.json"), "--preselect", str(self.t / "presel.json"), "--out-dir", str(self.t / "sel"),
                 "--run-id", "nv15-cmplong-sel-test", "--budget", str(self.budget)])
        log = CL._jsonl(self.t / "sel" / "send_log.jsonl")
        kinds = [r["kind"] for r in log if not r["blocked"]]
        self.assertEqual(kinds.count("internal_retry"), 4)                 # 両役割で最大 4（解釈は再試行 0）
        self.assertTrue(any(r["blocked"] and "追加の技術的再試行" in r["blocked"] for r in log))
        rows = CL._jsonl(self.t / "sel" / "selections.jsonl")
        ok2 = [r for r in rows if r["status"] == "ok" and r["attempts"] == 2]
        self.assertGreaterEqual(len(ok2), 1)                              # 内部の再試行の後に成功したセル
        st = CL.SendGuard(self.ledger(), CL.STAGE2_CAPS, self.t / "x.jsonl").state()
        self.assertEqual(st["extra_retries"], 4)                          # 成功した再試行も数えている
        meta = json.loads((self.t / "sel" / "meta.json").read_text(encoding="utf-8"))
        self.assertIsNotNone(meta["stopped"])
        self.assertFalse(meta["complete"])

    def test_resume_gets_no_new_retry_room(self):
        led = self.ledger()
        for i in range(3):                                               # 前の実行: 3 セルが 2 回ずつ送信（追加の再試行 3）
            for _ in range(2):
                led.append({"run_id": "nv15-cmplong-sel-prev", "role": "ab_selector", "cell": f"X|E{i}|F|r0", "status": "ok",
                            "cost_usd": 0.0, "prompt_tokens": 1, "completion_tokens": 1})
        led.append({"run_id": "nv15-cmplong-sel-prev", "role": "ab_selector", "cell": "X|E9|F|r0", "status": "error", "cost_usd": 0.0,
                    "prompt_tokens": 0, "completion_tokens": 0})
        g = CL.SendGuard(self.ledger(), CL.STAGE2_CAPS, self.t / "g.jsonl")
        st = g.state()
        self.assertEqual((st["total"], st["extra_retries"]), (7, 3))
        with self.assertRaises(BudgetExceeded):                          # 1 セルの再試行は最大 1 回（再開でも）
            g.before("ab_selector", {"cell": "X|E0|F|r0"})
        g.before("ab_selector", {"cell": "X|E9|F|r0"})                   # 再開時の再送（4 回目の追加の再試行）は通る
        self.assertEqual(CL._jsonl(self.t / "g.jsonl")[-1]["kind"], "resume_resend")
        led.append({"run_id": "nv15-cmplong-sel-now", "role": "ab_selector", "cell": "X|E9|F|r0", "status": "ok", "cost_usd": 0.0,
                    "prompt_tokens": 1, "completion_tokens": 1})
        led.append({"run_id": "nv15-cmplong-sel-now", "role": "ab_selector", "cell": "X|E8|F|r0", "status": "error", "cost_usd": 0.0,
                    "prompt_tokens": 0, "completion_tokens": 0})
        g2 = CL.SendGuard(self.ledger(), CL.STAGE2_CAPS, self.t / "g2.jsonl")
        with self.assertRaises(BudgetExceeded):                          # 追加の再試行は合計 4 まで
            g2.before("ab_selector", {"cell": "X|E8|F|r0"})
        g2.before("ab_selector", {"cell": "X|E7|F|r0"})                  # 新しいセルの通常の送信は通る
        caps = dict(CL.STAGE2_CAPS, ab_selector=g2.state()["by_role"]["ab_selector"])
        with self.assertRaises(BudgetExceeded):                          # 役割別の上限
            CL.SendGuard(self.ledger(), caps, self.t / "g3.jsonl").before("ab_selector", {"cell": "X|E6|F|r0"})


class StartGate(Env):
    def test_failed_checks_refuse_selection_without_sending(self):
        self.long_setup()
        chk = json.loads((self.t / "checks.json").read_text(encoding="utf-8"))
        chk["summary"]["structural_pass"] = False
        (self.t / "checks_bad.json").write_text(json.dumps(chk, ensure_ascii=False), encoding="utf-8")
        self.preselect("checks_bad.json")
        fz = json.loads((self.t / "presel.json").read_text(encoding="utf-8"))
        self.assertFalse(fz["start_ok"])
        n0 = len(self.ledger().records())
        with self.assertRaises(SystemExit):
            CL.main(["select", "--fake", "--opportunities", str(self.t / "opps.jsonl"), "--checks", str(self.t / "checks_bad.json"),
                     "--preselect", str(self.t / "presel.json"), "--out-dir", str(self.t / "sel"), "--run-id", "nv15-cmplong-sel-test"])
        self.assertEqual(len(self.ledger().records()), n0)
        self.assertFalse((self.t / "sel").exists())

    def test_checks_or_payload_mismatch_refuses(self):
        self.long_setup()
        self.preselect()
        other = self.t / "checks_other.json"
        other.write_text((self.t / "checks.json").read_text(encoding="utf-8") + "\n", encoding="utf-8")
        with self.assertRaises(SystemExit):
            CL.main(["select", "--fake", "--opportunities", str(self.t / "opps.jsonl"), "--checks", str(other),
                     "--preselect", str(self.t / "presel.json"), "--out-dir", str(self.t / "sel2"), "--run-id", "nv15-cmplong-sel-test"])
        fz = json.loads((self.t / "presel.json").read_text(encoding="utf-8"))
        k = next(c for c in fz["cells"] if c.startswith("long:"))
        fz["cells"][k] = "0" * 64
        (self.t / "presel.json").write_text(json.dumps(fz), encoding="utf-8")
        with self.assertRaises(SystemExit):
            CL.main(["select", "--fake", "--opportunities", str(self.t / "opps.jsonl"), "--checks", str(self.t / "checks.json"),
                     "--preselect", str(self.t / "presel.json"), "--out-dir", str(self.t / "sel3"), "--run-id", "nv15-cmplong-sel-test"])
        self.assertEqual([r for r in self.ledger().records() if "sel" in str(r.get("run_id"))], [])


if __name__ == "__main__":
    unittest.main()
