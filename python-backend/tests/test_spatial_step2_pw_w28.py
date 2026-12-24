"""pw-dev-v28 の単体テスト（研究 API を使わない。候補の列挙・採点はしない）。"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "analysis")]
_A, sys.argv = sys.argv, [sys.argv[0]]
import spatial_step2_pw_v28_rule as R  # noqa: E402
import spatial_step2_pw_v28_sim as SM  # noqa: E402

sys.argv = _A
from plaza_backend.consensus_w28 import control28 as CT  # noqa: E402
from plaza_backend.consensus_w28 import evaluate28 as E28  # noqa: E402
from plaza_backend.consensus_w28 import match28 as MT28  # noqa: E402


class Origin(unittest.TestCase):
    """下限の由来。値が 1 というだけでは、自動の下限と判定しない。"""

    def test_cases(self):
        for k in ("R1a 必須表現（必ず）", "R1d 強い言い方だけ（どうしても）", "R2b 数量だけの希望（値 1）", "R2c 数量のない一般の希望（値 1）", "R4 維持", "R5b 単発操作（必ず）", "R6a 明示条件の後の一般の再述", "R7b 撤回", "R8b 自動が先・明示が後（同じ値）"):
            with self.subTest(k):
                self.assertTrue(R.check_rule(k)[1]["ok"])

    def test_bench_and_partial(self):
        self.assertTrue(R.check_bench("最低")[1]["ok"])
        for k in ("P1 独立した希望", "P6 正常な空"):
            self.assertTrue(R.check_partial(k)[1]["ok"])

    def test_missing_settings_raise(self):
        self.assertTrue(all(R.settings_checks().values()))


class Shapes(unittest.TestCase):
    """崩れた形の根拠と、重みのつく希望がない人で、内部例外にならない（実行全体の停止を防ぐ）。"""

    def test_malformed_field_rejects_only_that_item(self):
        for x in (("wish", "scope", None, "maintain"), ("wish", "quantity", None, ["x"]), ("comparison", "comparison", None, 1), ("tolerance", "scope", "labels", "x"), ("bench", "quantity", "value", {"a": 1})):
            with self.subTest(x):
                self.assertEqual(R.shape_case(x)[4], "ok")

    def test_person_without_weights_in_table(self):
        row = {"cand_id": "P001_00000", "geom": 0, "unmet_total": 0, "unmet_rule1": 1, "unmet_rule2": 0, "unmet_auto_floor": 1, "total": 0.5, "n_edits": 0, "rank": 1, "per_person": {"X": {"U": 0.5, "s": {"seats": 0.5}}}, "conditions": [], "F": 0.5, "M": 0.0, "tie_key": (0,), "order": 0}
        r = {"rows": [row], "chosen": "P001_00000", "chosen_rule1": "P001_00000", "selection_rule": "2", "levels28": [], "n_ties": 1, "ties": ["P001_00000"]}
        cx = {"pms": {"X": {"weights": {"seats": 1.0}}, "Y": {"weights": {}}}, "base_id": "P000", "next_id": "P001", "named_ids": []}
        t = MT28.table_row28("B", r, [{"cand_id": "P001_00000", "ops": [], "order": 0, "physical_key": "k"}], cx, ("X", "Y"))
        self.assertEqual((t["items"]["Y"], t["rows"]["P001_00000"][5:7], t["weights"]["Y"]), ([], [0.5, 0.0], {}))


class Limits(unittest.TestCase):
    def test_units_do_not_share(self):
        u = CT.UNIT_LIMITS28
        self.assertEqual(sum(v["approved_usd"] for v in u.values()), CT.GLOBAL28["cap_usd"])
        self.assertEqual(sum(v["max_attempts"] for v in u.values()), CT.GLOBAL28["max_attempts"])
        self.assertEqual(sum(sum(v["logical_calls"].values()) for v in u.values()), CT.GLOBAL28["max_logical_calls"])
        self.assertEqual((u["pilot"]["approved_usd"], u["main"]["approved_usd"], CT.GLOBAL28["max_billing_unknown"]), (3.0, 24.0, 2))

    def test_global_room(self):
        with tempfile.TemporaryDirectory() as t:
            led = Path(t) / "l.jsonl"
            led.write_text(json.dumps({"run_id": "old", "attempt_id": "a:1", "status": "ok", "cost_usd": 5.0, "cost_reserved_usd": 0}) + "\n", encoding="utf-8")
            st = SM.S17.prefix_state(led, 1)
            g = CT.global_caps28(st, [], led)
            with open(led, "a", encoding="utf-8") as f:
                f.write(json.dumps({"run_id": "nd28-x", "attempt_id": "b:1", "status": "ok", "cost_usd": 26.0, "cost_reserved_usd": 0}) + "\n")
            d = {"caps": {"global": g}}
            self.assertIsNone(CT.global_room28(d, led, 0.5, 0.4))
            self.assertIsNotNone(CT.global_room28(d, led, 0.5, 0.6))


class Evaluate(unittest.TestCase):
    W = {"id": "a", "dialogue": "d", "person": "X", "label": "木", "scope": None, "direction": "+", "kind": "操作", "how": "直接", "public": ["planted_trees", None], "independent": None, "spans": ["木がほしい"], "quantity": None, "note": None}

    def row(self, w=None, **k):
        return E28.state_rows28(dict(self.W, **(w or {})), k.get("p"), k.get("i"), missing=k.get("m"))

    def test_states(self):
        self.assertEqual((self.row(p=(0, 2))["state_final"], self.row(p=(0, 2))["change"]), ("達成", "改善"))
        self.assertEqual(self.row(p=(3, 3))["change"], "維持（未達のまま）")
        self.assertEqual(self.row({"direction": "maintain"}, p=(3, 2))["change"], "悪化")
        self.assertEqual(self.row({"direction": "relation"}, p=(1, 1))["state_initial"], "達成")

    def test_missing_is_not_zero(self):
        r = self.row(p=(0, 2), m="技術的に未完了")
        self.assertEqual((r["state_final"], r["change"], r["why"]), ("欠測", "欠測", "技術的に未完了"))
        self.assertEqual(self.row({"how": "測定不能"}, p=(0, 2))["state_final"], "測定不能")

    def test_two_measures_must_agree(self):
        self.assertEqual(self.row({"independent": ["facts25", "planted_trees", None]}, p=(0, 2), i=(0, 0))["change"], "未確定")

    def test_every_sentence_is_listed(self):
        o = {("d", "X"): "木がほしい。机もほしい。"}
        lst = {"wishes": [self.W], "not_counted": []}
        self.assertTrue(E28.list_problems28(lst, o, {"planted_trees"}, {}))
        self.assertEqual(E28.list_problems28(dict(lst, not_counted=[{"dialogue": "d", "person": "X", "span": "机もほしい", "why": "試し"}]), o, {"planted_trees"}, {}), [])


class Entry(unittest.TestCase):
    def test_refuses_without_permission(self):
        env = {k: v for k, v in os.environ.items() if k != "PLAZA_STEP2_REAL_API"}
        r = subprocess.run([sys.executable, str(ROOT / "analysis/spatial_step2_pw_v28_real.py"), "run", "pilot"], capture_output=True, text=True, cwd=ROOT, env=dict(env, PLAZA_API_DISABLED="1"), stdin=subprocess.DEVNULL)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("実送信は無効", r.stderr)

    def test_model_settings(self):
        self.assertEqual({r: (m["model"], m["reasoning_effort"], m["service_tier"], m["max_completion_tokens"]) for r, m in SM.MODEL_CFG.items()},
                         {"P": ("gpt-6.2-sol", "low", "default", 1000), "I": ("gpt-6.2-sol", "low", "default", 4000), "FH": ("gpt-6.2-sol", "low", "default", 1500)})


class Rules(unittest.TestCase):
    def test_first_by_rule(self):
        ex = lambda u1, u2, tie: [u1, u2, 0, 0.0, 0.0, tie, "", []]  # noqa: E731
        rows = {"a": [0, 0, 1.0, 1], "b": [0, 0, 0.5, 1], "c": [1, 0, 0.1, 1]}
        t = {"rows": rows, "table28": {"extra": {"a": ex(0, 0, 0), "b": ex(1, 0, 1), "c": ex(0, 0, 2)}}}
        self.assertEqual((MT28.first_by_rule(copy.deepcopy(t), "1"), MT28.first_by_rule(copy.deepcopy(t), "2")), ("a", "b"))


if __name__ == "__main__":
    unittest.main()
