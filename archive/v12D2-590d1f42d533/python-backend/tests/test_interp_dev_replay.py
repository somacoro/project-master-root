"""抽出診断の採点・記録・上限（偽transport、課金なし）。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT, apply_api_profile, load_config
from plaza_backend.llm_client import Ledger
from plaza_backend.llm_interpreter import LLMInterpreter

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import interp_dev_replay as m                     # noqa: E402
from extraction_scoring import score              # noqa: E402

U = "昼休みに木陰で本を読みたいので、このベンチを木に寄せて。中央は広く空けておきたい。"
A = {"feature_id": "shade_proximity", "polarity": 1, "span": "昼休みに木陰で本を読みたい", "extract": "required", "retention": "undecidable"}
B = {"feature_id": "central_openness", "polarity": 1, "span": "中央は広く空けておきたい", "extract": "required", "retention": "task_policy"}


def raw(f="shade_proximity", p=1, span=A["span"], scope="uncertain"):
    return {"feature_id": f, "polarity": p, "source_span": span, "scope": scope}


def cfg():
    return apply_api_profile(load_config(), "connectivity_luna", run_id="t")


def interp(responses=None, c=None):
    it = iter(responses or [])

    def tp(url, headers, payload, timeout):
        x = next(it)
        if isinstance(x, Exception):
            raise x
        return {"choices": [{"message": {"content": x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 10}}
    return LLMInterpreter(c or cfg(), transport=tp, api_key="k")


class Scoring(unittest.TestCase):
    def s(self, expected, raws, final=None):
        ip = interp()
        tr = ip.trace_evidence({"evidence": raws}, U)
        fin = [{**t["normalized"]} for t in tr if t["valid"]] if final is None else final
        return score(U, expected, tr, fin)

    def outs(self, r):
        return [x["outcome"] for x in r["expected"]]

    def test_kept_and_scope(self):
        r = self.s([A, B], [raw(), raw("central_openness", 1, B["span"], "general")])
        self.assertEqual(self.outs(r), ["kept", "kept"])
        self.assertEqual([x["scope_result"] for x in r["expected"]], ["unjudged", "over_general"])
        self.assertEqual(r["extra"], [])

    def test_unrelated_drop_is_not_attributed_to_expected(self):
        # 期待した根拠は未出力、無関係な根拠だけが検証で破棄された
        r = self.s([A], [raw("activity_unknown", 1, "発話に無い")])
        self.assertEqual(self.outs(r), ["not_emitted"])
        self.assertEqual([(e["fate"], e["reasons"]) for e in r["extra"]], [("dropped", ["unknown_feature", "span_not_in_utterance"])])

    def test_expected_dropped_with_reason(self):
        r = self.s([A], [raw(span="木陰で本を読みたいから")])
        self.assertEqual((self.outs(r), r["expected"][0]["reasons"]), (["dropped_by_validation"], ["span_not_in_utterance"]))
        for bad, why in ((raw(scope="later"), "invalid_scope"), (raw(p=2), None), (raw(span=""), "empty_span")):
            r = self.s([A], [bad])
            if why:
                self.assertEqual((self.outs(r), r["expected"][0]["reasons"]), (["dropped_by_validation"], [why]))

    def test_correct_and_extra_together(self):
        r = self.s([A], [raw(), raw("central_openness", 1, "このベンチを木に寄せて")])
        self.assertEqual(self.outs(r), ["kept"])
        self.assertEqual([e["fate"] for e in r["extra"]], ["kept"])
        # 同じ特徴・極性の重複も余分に数える（1対1対応）
        r = self.s([A], [raw(), raw(span="木に寄せて")])
        self.assertEqual((self.outs(r), len(r["extra"])), (["kept"], 1))
        self.assertEqual(r["expected"][0]["raw_index"], 0)        # span が重なる方を対応させる

    def test_valid_one_is_matched_when_duplicate_is_dropped(self):
        r = self.s([A], [raw(span="無い"), raw()])
        self.assertEqual((self.outs(r), [e["fate"] for e in r["extra"]]), (["kept"], ["dropped"]))

    def test_feature_and_polarity_errors(self):
        r = self.s([A], [raw(p=-1)])
        self.assertEqual((self.outs(r), r["expected"][0]["reasons"]), (["feature_or_polarity_error"], ["polarity"]))
        r = self.s([A], [raw("central_openness")])
        self.assertEqual((self.outs(r), r["expected"][0]["reasons"]), (["feature_or_polarity_error"], ["feature"]))
        self.assertEqual(r["extra"], [])                          # 誤りとして対応づけ、余分と二重に数えない

    def test_partial_and_lost_by_path(self):
        self.assertEqual(self.outs(self.s([A, B], [raw()])), ["kept", "not_emitted"])
        self.assertEqual(self.outs(self.s([A], [raw()], final=[])), ["lost_by_path"])

    def test_scope_under_general_and_string_polarity(self):
        g = {**A, "retention": "general"}
        self.assertEqual(self.s([g], [raw(scope="uncertain")])["expected"][0]["scope_result"], "under_general")
        self.assertEqual(self.outs(self.s([A], [raw(p="1")])), ["kept"])          # "1" は検証で数値へ
        self.assertEqual(self.outs(self.s([A], ["文字列"])), ["not_emitted"])


class Runner(unittest.TestCase):
    def items(self):
        if not m.LABELS.exists():
            self.skipTest("ラベル案が無い（成功とは数えない）")
        return m.contexts()

    def pick(self, key, turn):
        return next(i for i in self.items() if i[0]["dialog_id"].startswith(key) and i[0]["turn"] == turn)

    def test_contexts(self):
        items = self.items()
        self.assertEqual(len(items), 86)
        self.assertEqual(self.pick("P1_shade_reader/L3", "2")[3]["intent"]["relation_id"], "approach:bench->tree")
        self.assertIsNone(self.pick("P1_shade_reader/L3", "5")[3])                     # 採用後は案なし
        ip = interp([{"edit": None, "evidence": [], "clarification": "x"}])
        row, _ = m.one(*self.pick("P1_shade_reader/L3", "2"), ip, load_config()["interpreter"])
        ctx = json.loads(row["input_context"])
        self.assertEqual((ctx["preview"]["action"], ctx["selected_ids"]), ("approach", ["bench-001"]))
        self.assertNotIn("P1_shade_reader", row["input_context"])                      # ペルソナIDを解釈器へ渡さない

    def test_records_all_attempts_and_path_loss(self):
        it = self.pick("P4_shade_temporary/L3", "1")
        sp = json.loads(it[0]["expected_json"])[0]["span"]
        good = {"edit": None, "evidence": [raw(span=sp, scope="general")]}
        ip = interp(["not json", good])
        row, stop = m.one(*it, ip, load_config()["interpreter"])
        self.assertEqual((len(row["attempts"]), row["attempts"][0]["raw"], stop), (2, "not json", None))
        self.assertIn("schema_invalid", row["attempts"][0]["error"])
        self.assertEqual(row["score"]["expected"][0]["scope_result"], "ok")
        # 訂正対象がないのに preview_correction を返した → 根拠は検証を通るが経路で失われる
        ip = interp([{**good, "preview_correction": "too_close"}])
        row, _ = m.one(*it, ip, load_config()["interpreter"])
        self.assertEqual(row["score"]["expected"][0]["outcome"], "lost_by_path")

    def test_error_response_is_not_counted_as_missing(self):
        it = self.pick("P4_shade_temporary/L3", "1")
        row, stop = m.one(*it, interp(["x", "x", "x"]), load_config()["interpreter"])
        self.assertEqual((row["status"], stop, row["score"]["expected"][0]["outcome"]), ("provider_error", "error", "response_error"))
        self.assertEqual(len(row["attempts"]), 3)

    def test_budget_stop_reports_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = cfg()
            led = Ledger(Path(tmp) / "l.jsonl", c["api"])
            ip = interp([{"edit": None, "evidence": [], "clarification": "x"}] * 5, c)
            ip.client.ledger = led
            rows = []
            worst = led.estimate_cost("gpt-6-luna", 5000, c["roles"]["interpreter"]["max_completion_tokens"])
            c["api"]["budget_usd_total"] = worst + 0.00001      # 1〜数回で、次の最悪値が上限を超える
            led.cfg = c["api"]
            items = self.items()
            ip = interp([{"edit": None, "evidence": [], "clarification": "x"}] * len(items), c)
            ip.client.ledger = led
            c["api"]["pricing_per_1m"]["gpt-6-luna"] = {"input": 2.0, "output": 2.0}     # 単価を上げて途中で止める
            done, undone, why = m.run(items, ip, rows.append, c["interpreter"])
            self.assertEqual(len(done), len(rows))
            self.assertEqual(len(done) + len(undone), 86)
            self.assertLessEqual(led.totals()["cost_usd"], c["api"]["budget_usd_total"])
            self.assertTrue(undone)
            self.assertIn("budget", why)

    def test_unknown_charge_is_reserved_including_retries(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = cfg()
            led = Ledger(Path(tmp) / "l.jsonl", c["api"])
            ip = interp([TimeoutError("t"), TimeoutError("t"), TimeoutError("t")], c)
            ip.client.ledger = led
            m.one(*self.pick("P4_shade_temporary/L3", "1"), ip, c["interpreter"])
            recs = led.records()
            self.assertEqual(len(recs), 3)
            self.assertTrue(all(r["cost_reserved_usd"] > 0 for r in recs))
            self.assertAlmostEqual(led.totals()["cost_usd"], sum(r["cost_reserved_usd"] for r in recs), places=9)

    def test_approval_cap_is_hard(self):
        self.assertEqual(m.MAX_APPROVED_USD, 0.50)


if __name__ == "__main__":
    unittest.main()
