"""pw-dev-v16 の単体テスト（無送信。指示文の差分・採点の修正・保存した応答の分類・送信の経路の中断と再開・承認の照合・U10 の既知の一致と区分ごとの負例）。

実行: cd python-backend && PLAZA_API_DISABLED=1 python -m unittest tests.test_spatial_step2_pw_w16
  TestPrompt16   … 指示文の 2 つの差分が 1 回ずつ入り、欄の型と意味（change_marker・quantity・proposal_ref・restore）を本文で定める。発話の文を含まない
  TestScore16    … 正解 60 件が L1 に合う・共通の禁止を全ての選択肢に適用・反応の対象・欄の型の不正・誤りの種類・対の属性
  TestClassify16 … 保存した応答 1 件の分類（空・保留・一部欠落・型不正・形式不正・応答なし・途中停止・未実行・記録の破損）。1 件の不正で例外を出さない
  TestSend16     … 偽の送信: 予約の後・送信の途中・台帳の後・精算の後・再試行の途中・累積の停止の直後の中断から再開（送り直さない・二重精算しない）、停止は再起動で解除しない、承認の照合
  TestU10_16     … 既知の一致は内容・位置・ハッシュが全て合う時だけ、区分ごとの負例を検出し正常例を検出しない
  TestSavedRun16 … 保存した進捗（作業単位が完了）。出力がない時は skip
"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "analysis"))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v16_diag as DG  # noqa: E402

sys.argv = _ARGV

from plaza_backend import llm_client as LC  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w15 import score15 as SC15  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w16 import score16 as SC  # noqa: E402
from plaza_backend.consensus_w16 import send16 as SD  # noqa: E402
from plaza_backend.consensus_w16 import u10_16 as U16  # noqa: E402

ROOT = HERE.parent.parent
OUT16 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v16"
BY = {x["id"]: x for x in DG.ITEMS}


class TestPrompt16(unittest.TestCase):
    def test_edits_applied_once_and_fields_defined(self):
        for old, new, _ in IP16.PROMPT16_EDITS:
            self.assertEqual(IP15.SYSTEM_PROMPT15.count(old), 1)
            self.assertIn(new, IP16.SYSTEM_PROMPT16)
        for s in ("change_marker: 真偽値", "\"value\": 正の整数", "proposal_ref（反応が向けられた案）", "案の一部（特定の物・場所・項目）だけをよいと述べた表明は案全体の受容にしない"):
            self.assertIn(s, IP16.SYSTEM_PROMPT16)
            self.assertNotIn(s, IP15.SYSTEM_PROMPT15)

    def test_no_utterance_text_in_added_block(self):
        added = IP16.FIELD_BLOCK16
        for x in DG.ITEMS:
            t = x["text"]
            for i in range(len(t) - 8):
                self.assertNotIn(t[i:i + 8], added, x["id"])


class TestScore16(unittest.TestCase):
    def test_gold_passes(self):
        for x in DG.ITEMS:
            self.assertTrue(SC.diagnose_l1(x["gold"], x["readings"])["ok"], x["id"])

    def test_wrong_bench_and_reaction_target(self):
        g = copy.deepcopy(BY["D15-28"]["gold"])
        g[0]["object_id_text"] = "ベンチ2"
        r = SC.diagnose_l1(g, BY["D15-28"]["readings"])
        self.assertFalse(r["ok"])
        self.assertIn("target", r["error_types"])
        g = copy.deepcopy(BY["D15-46"]["gold"])
        g[0]["proposal_ref"] = {"reference": "previous", "label": None}
        self.assertIn("reaction_target", SC.diagnose_l1(g, BY["D15-46"]["readings"])["error_types"])

    def test_field_type_invalid(self):
        g = copy.deepcopy(BY["D15-43"]["gold"])
        g[0]["quantity"] = "1台ずつ"
        r = SC.diagnose_l1(g, BY["D15-43"]["readings"])
        self.assertFalse(r["ok"])
        self.assertIn("field_type_invalid", r["error_types"])

    def test_shared_forbid_applies_to_alternatives(self):
        ev = lambda kind, item, d: {"kind": kind, "target": {"item": item, "scope": None}, "direction": d}  # noqa: E731
        both = [ev("op_goal", "bench_count", "+"), ev("op_goal", "bench_count", "-")]
        self.assertFalse(SC.score_l2(both, BY["D15-21"]["l2"])["ok"])
        self.assertTrue(SC15.score_l2(both, next(x for x in __import__("spatial_step2_pw_v15_diag").ITEMS if x["id"] == "D15-21")["l2"])["ok"])

    def test_pair_attrs_gold(self):
        per = {x["id"]: {"evidence": x["gold"], "L1": SC.diagnose_l1(x["gold"], x["readings"])} for x in DG.ITEMS}
        rows = [SC.pair_check(p, per[p["a"]], per[p["b"]]) for p in DG.PAIRS if p.get("level", "L1") == "L1"]
        self.assertTrue(all(r["ok"] for r in rows))


class TestClassify16(unittest.TestCase):
    def test_classes(self):
        hold = dict(copy.deepcopy(IP15.I3.EMPTY), type="hold", span="x", persistence="unknown")
        hold.pop("evidence_id", None)
        hold.pop("note", None)
        self.assertEqual(SC.classify_raw16(IP16.mock_output([]))[0], "normal_empty")
        self.assertEqual(SC.classify_raw16(IP16.mock_output([hold]))[0], "held")
        h2 = dict(hold)
        h2.pop("persistence")
        self.assertEqual(SC.classify_raw16(IP16.mock_output([h2]))[0], "partial_missing")
        self.assertEqual(SC.classify_raw16(IP16.mock_output([dict(hold, quantity="2台")]))[0], "subfield_type_invalid")
        self.assertEqual(SC.classify_raw16('{"evidence": [')[0], "format_invalid")
        self.assertEqual(SC.classify_raw16("")[0], "no_response")
        self.assertEqual(SC.classify_row16(None)["class"], "not_executed")
        self.assertEqual(SC.classify_row16({"call_key": "x", "final": "broken"})["class"], "record_corrupt")
        self.assertEqual(SC.classify_row16({"attempts": [{"kind": "interrupted", "billing_unknown": True}], "final": {"raw": None, "classification": "technical_failure"}})["class"], "stopped_midway")
        self.assertEqual(SC.classify_row16(42)["class"], "record_corrupt")


def _calls_and_design():
    inp = json.loads((OUT16 / "protocol/diag16_inputs.json").read_text(encoding="utf-8"))
    pl = json.loads((OUT16 / "protocol/diag16_plan.json").read_text(encoding="utf-8"))
    m = {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low"}
    calls = SD.build_calls16(inp, pl, m, IP16.SYSTEM_PROMPT16, IP16.build_user_payload16, IP16.check_payload16)[:6]
    caps = SD.caps16(2.5, len(calls), m, {"gpt-6.2-sol": {"input": 2.5, "output": 10.0}})
    dsg = SD.design16(calls, {"model_cfg": m, "caps": caps, "inputs": {"inputs_sha256": "t", "plan_sha256": "t"}})
    return calls, dsg


def _responder(script):
    seen = {}

    def f(request, n):
        u = json.loads(request["messages"][1]["content"])["utterance"]
        k = seen[u] = seen.get(u, 0) + 1
        kind = script.get((u, k), "ok")
        if kind == "kill":
            raise SD.SimKill("kill")
        if kind == "invalid":
            return '{"evidence": ['
        if kind == "timeout":
            raise IO.TransportError("timeout", "t", billing_unknown=True)
        return IP16.mock_output([])
    return f


@unittest.skipUnless((OUT16 / "protocol/diag16_inputs.json").exists(), "v16 の公開の入力がない")
class TestSend16(unittest.TestCase):
    def run_fake(self, d, calls, dsg, script, crash=None):
        lg = LC.Ledger(Path(d) / "fake_ledger.jsonl", {"pricing_per_1m": dsg["caps"]["prices"]})
        tr = SD.FakeChatTransport16(_responder(script))
        r = SD.Runner16(d, dsg, calls, tr, lg, {"t": 1}, "fake_transport", "pw-v16-unittest", crash=crash)
        try:
            s = r.run()
        except SD.SimKill:
            s = {"killed": True}
        return r, tr, lg, s

    def test_crash_points_resume_without_resend(self):
        calls, dsg = _calls_and_design()
        U = {c["call_key"]: json.loads(c["request"]["messages"][1]["content"])["utterance"] for c in calls}
        k = [c["call_key"] for c in calls]
        cases = [("after_reserve", {}, 1), ("after_ledger", {}, 1), ("after_settle", {}, 1), ("mid_retry", {(U[k[2]], 1): "invalid"}, 1)]
        for point, script, att in cases:
            with tempfile.TemporaryDirectory() as d:
                _, t1, _, s1 = self.run_fake(d, calls, dsg, script, crash={(point, k[2], att)})
                self.assertTrue(s1.get("killed"), point)
                r2, t2, lg, s2 = self.run_fake(d, calls, dsg, {})
                r3, t3, _, _ = self.run_fake(d, calls, dsg, {})
                self.assertEqual(len(t3.sent), 0, point)
                self.assertTrue(s2["reconcile"]["explained"], point)
                rows = SD.rows(Path(d) / "outputs.jsonl")
                self.assertEqual(len({x["call_key"] for x in rows}), len(calls), point)
                self.assertEqual(len(rows), len(calls), point)
                self.assertEqual(r3.budget.summary()["attempts"], lg.totals()["calls"], point)

    def test_mid_send_kill_is_held_not_resent(self):
        calls, dsg = _calls_and_design()
        U = {c["call_key"]: json.loads(c["request"]["messages"][1]["content"])["utterance"] for c in calls}
        k = [c["call_key"] for c in calls]
        with tempfile.TemporaryDirectory() as d:
            _, t1, _, _ = self.run_fake(d, calls, dsg, {(U[k[1]], 1): "kill"})
            r2, t2, lg, s2 = self.run_fake(d, calls, dsg, {})
            self.assertNotIn(calls[1]["request_sha256"], [SD.sha_obj(x) for x in t2.sent])
            row = next(x for x in SD.rows(Path(d) / "outputs.jsonl") if x["call_key"] == k[1])
            self.assertEqual(SC.classify_row16(row)["class"], "stopped_midway")
            self.assertTrue(any(x.get("status") == "uncertain_hold" for x in lg.records()))

    def test_stop_persists_on_restart(self):
        calls, dsg = _calls_and_design()
        U = {c["call_key"]: json.loads(c["request"]["messages"][1]["content"])["utterance"] for c in calls}
        k = [c["call_key"] for c in calls]
        with tempfile.TemporaryDirectory() as d:
            _, t1, _, s1 = self.run_fake(d, calls, dsg, {(U[k[0]], 1): "timeout", (U[k[0]], 2): "timeout"})
            self.assertEqual((s1["stopped"] or {}).get("reason"), "billing_unknown_limit")
            _, t2, _, s2 = self.run_fake(d, calls, dsg, {})
            self.assertEqual(len(t2.sent), 0)

    def test_approval_problems(self):
        calls, dsg = _calls_and_design()
        ls = {"rows": 3, "usd": 1.0}
        good = {"approved_usd": 2.5, "approved_by": "t", "approved_at": "t", "quote": "t", "run_id": "pw-i16-x", "design_sha256": dsg["design_sha256"], "model": "gpt-6.2-sol",
                "ledger_at_approval_usd": 1.0, "ledger_rows_at_approval": 3, "max_attempts": 12, "max_output_tokens_total": 14400, "per_call_output_cap": 1200, "max_billing_unknown": 2}
        self.assertEqual(SD.approval_problems16(good, "pw-i16-x", dsg, ls, effective_caps=SD.effective_caps16(dsg, good)), [])
        for bad in ({"run_id": "pw-i16-y"}, {"design_sha256": "0"}, {"model": "m"}, {"ledger_rows_at_approval": 4}, {"approved_usd": 3.0}, {"max_attempts": 10}):
            self.assertTrue(SD.approval_problems16(dict(good, **bad), "pw-i16-x", dsg, ls), bad)
        self.assertEqual(SD.approval_problems16(None, "pw-i16-x", dsg, ls), ["approval record missing"])
        self.assertFalse(SD.REAL_ENABLED16)


class TestU10_16(unittest.TestCase):
    def test_known_requires_all_hashes(self):
        h = {"path": "a.json", "where": "$0.x", "marker_index": 1, "file_sha256": "f", "value_sha256": "v"}
        reg = [dict(h)]
        self.assertEqual(len(U16.adjudicate([h], reg)["known"]), 1)
        self.assertEqual(len(U16.adjudicate([dict(h, file_sha256="g")], reg)["unknown"]), 1)
        self.assertEqual(len(U16.adjudicate([dict(h, where="$0.y")], reg)["unknown"]), 1)

    def test_category_selftest(self):
        mk = ["ZZQ-marker-1"]
        samples = {c: (f"{c}.json", json.dumps({"a": "公開の文"}, ensure_ascii=False)) for c in U16.CATEGORIES}
        samples["resume_record"] = ("RESUME.md", "# 再開\n")
        self.assertTrue(U16.category_selftest(mk, samples)["ok"])


class TestSavedRun16(unittest.TestCase):
    def test_progress(self):
        p = OUT16 / "runs/pw-v16-20261221a/progress.json"
        if not p.exists():
            self.skipTest("進捗がない")
        d = json.loads(p.read_text(encoding="utf-8"))
        for u in ("V16-0_start", "V16-1_spec_alignment", "V16-4_send_resume", "V16-3a_mock_saved", "V16-2_levels", "V16-3_batch_scoring"):
            self.assertEqual(d["units"][u]["status"], "done", u)


if __name__ == "__main__":
    unittest.main()
