"""共通APIクライアントと費用台帳（偽transport、ネットワーク・課金なし）。"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import apply_api_profile, load_config
from plaza_backend.llm_client import APIError, BudgetExceeded, LLMClient, Ledger

BASE = load_config()


def fake(usage=(100, 50), content='{"ok": true}', log=None, exc=None):
    def t(url, headers, payload, timeout):
        if log is not None:
            log.append({"headers": headers, "payload": payload})
        if exc:
            raise exc
        return {"choices": [{"message": {"content": content}, "finish_reason": "stop"}], "model": payload["model"],
                "usage": {"prompt_tokens": usage[0], "completion_tokens": usage[1],
                          "completion_tokens_details": {"reasoning_tokens": usage[1] // 2}}}
    return t


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = apply_api_profile(BASE, "connectivity_luna", run_id="t")
        self.path = Path(self.tmp.name) / "ledger.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def client(self, role="interpreter", cfg=None, **kw):
        cfg = cfg or self.cfg
        return LLMClient(cfg, role, ledger=Ledger(self.path, cfg["api"]), api_key="sk-secret-test", **kw)

    def test_usage_and_cost_recorded_without_secret(self):
        log = []
        c = self.client(transport=fake((1000, 400), log=log))
        content, rec = c.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(rec["cost_usd"], round(1000 * 0.10 / 1e6 + 400 * 0.50 / 1e6, 6))
        self.assertEqual(rec["reasoning_tokens"], 200)
        self.assertEqual(log[0]["payload"]["model"], "gpt-6-luna")
        self.assertEqual(log[0]["payload"]["max_completion_tokens"], 2000)
        self.assertEqual(log[0]["payload"]["reasoning_effort"], "low")
        self.assertNotIn("temperature", log[0]["payload"])
        text = self.path.read_text(encoding="utf-8")
        self.assertNotIn("sk-secret-test", text)
        self.assertNotIn("Authorization", text)
        self.assertEqual(json.loads(text)["phase"], "connectivity")

    def test_persists_across_instances_and_roles(self):
        self.client("interpreter", transport=fake()).chat([{"role": "user", "content": "a"}])
        self.client("history_selector", transport=fake()).chat([{"role": "user", "content": "b"}])
        t = Ledger(self.path, self.cfg["api"]).totals()      # 再起動相当
        self.assertEqual(t["calls"], 2)
        self.assertEqual(set(t["by_role"]), {"interpreter", "history_selector"})

    def test_precheck_refuses_before_calling(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["api"]["budget_usd_total"] = 0.0005            # 出力上限2000×0.5/1M=0.001 > 0.0005
        log = []
        with self.assertRaises(BudgetExceeded):
            self.client(cfg=cfg, transport=fake(log=log)).chat([{"role": "user", "content": "x"}])
        self.assertEqual(log, [])                           # 呼んでいない
        self.assertFalse(self.path.exists())

    def test_phase_cap_counts_all_roles(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["api"]["phase_caps_usd"]["connectivity"] = 0.0016
        self.client(cfg=cfg, transport=fake((100, 100))).chat([{"role": "user", "content": "x"}])
        with self.assertRaises(BudgetExceeded):             # 使用0.00006 + 最悪0.001余 > 0.0016 ではない→2回目で超える
            for _ in range(3):
                self.client("persona_user", cfg=cfg, transport=fake((100, 2500))).chat([{"role": "user", "content": "x"}])

    def test_call_and_output_token_caps(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["api"]["max_calls_total"] = 1
        self.client(cfg=cfg, transport=fake()).chat([{"role": "user", "content": "x"}])
        with self.assertRaises(BudgetExceeded):
            self.client(cfg=cfg, transport=fake()).chat([{"role": "user", "content": "x"}])
        cfg2 = copy.deepcopy(self.cfg)
        cfg2["api"]["max_output_tokens_total"] = 1000      # 出力上限2000の呼び出しは開始しない
        with self.assertRaises(BudgetExceeded):
            LLMClient(cfg2, "interpreter", ledger=Ledger(Path(self.tmp.name) / "l2.jsonl", cfg2["api"]),
                      api_key="k", transport=fake()).chat([{"role": "user", "content": "x"}])

    def test_errors_are_recorded(self):
        with self.assertRaises(APIError):
            self.client(transport=fake(exc=APIError("http_error", "HTTP 400: bad", 400))).chat([{"role": "user", "content": "x"}])
        rec = json.loads(self.path.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(rec["status"], "error")
        self.assertEqual(rec["cost_usd"], 0.0)

    def test_unpriced_model_refused(self):
        cfg = copy.deepcopy(self.cfg)
        for r in cfg["roles"].values():
            r["model"] = "unknown-model"
        with self.assertRaises(BudgetExceeded):
            self.client(cfg=cfg, transport=fake()).chat([{"role": "user", "content": "x"}])

    def test_default_config_has_no_model(self):
        with self.assertRaises(APIError):
            LLMClient(BASE, "interpreter", api_key="k", transport=fake())


if __name__ == "__main__":
    unittest.main()
