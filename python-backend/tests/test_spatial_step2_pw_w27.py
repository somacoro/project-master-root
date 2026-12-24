"""pw-dev-v27 の単体テスト（研究 API を使わない。候補の列挙・採点はしない）。"""
import copy
import itertools
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "analysis")]
_A, sys.argv = sys.argv, [sys.argv[0]]
import spatial_step2_pw_v27_cmp as C  # noqa: E402
import spatial_step2_pw_v27_floor as F  # noqa: E402

sys.argv = _A


def rows_of(mets, totals):
    return [{"cand_id": f"c{i}", "geom": 0, "met": list(m), "unmet": sum(1 for x in m if not x), "total": t, "n_edits": 1, "tie_rank": i} for i, (m, t) in enumerate(zip(mets, totals))]


class ClassOf(unittest.TestCase):
    wish = {"type": "wish", "direction": "+", "quantity": None}

    def test_value_one_is_not_enough(self):
        # 同じ値 1 でも、明示された 1 本・維持の 1 本は自動の存在下限にしない
        self.assertEqual(F.class_of("existence_default", self.wish), "auto_existence")
        self.assertEqual(F.class_of("quantity", dict(self.wish, quantity={"value": 1})), "explicit_quantity")
        self.assertEqual(F.class_of("maintain_base_value", dict(self.wish, direction="maintain")), "maintain")

    def test_conflict_is_undetermined(self):
        self.assertEqual(F.class_of("existence_default", dict(self.wish, quantity={"value": 1})), "undetermined")
        self.assertEqual(F.class_of("maintain_base_value", self.wish), "undetermined")
        self.assertEqual(F.class_of("existence_default", None), "undetermined")
        self.assertEqual(F.class_of(None, self.wish), "undetermined")


class Argument(unittest.TestCase):
    """②の第一候補の論証が、並べ替えの結果と食い違わないこと（小さい組合せの総当たり）。"""

    def brute(self, rows, auto):
        return min(rows, key=lambda r: (r["geom"] > 0, F.split_unmet(r["met"], auto)[1], r["total"], r["n_edits"], r["tie_rank"]))["cand_id"]

    def test_all_small_cases(self):
        seen = set()
        for auto in itertools.product([True, False], repeat=2):
            for ms in itertools.product(itertools.product([True, False], repeat=2), repeat=3):
                for ts in ((1.0, 2.0, 3.0), (3.0, 1.0, 2.0), (2.0, 2.0, 1.0)):
                    rows = rows_of(ms, ts)
                    t1, t3 = min(rows, key=F.key1)["cand_id"], min(rows, key=F.key3)["cand_id"]
                    a = F.argue(rows, list(auto), t1, t3)
                    seen.add(a["by"])
                    if a["first"] is not None:
                        self.assertEqual(a["first"], self.brute(rows, auto))
        self.assertEqual(seen, {"L1", "L2", "L3", None})

    def test_undetermined_is_left_open(self):
        rows = rows_of([(True, False), (False, True)], [1.0, 2.0])          # ③の首位が、自動以外の条件を満たさない
        a = F.argue(rows, [True, False], "c0", "c0")
        self.assertIsNone(a["by"])
        self.assertIsNone(a["first"])


class Compare(unittest.TestCase):
    def tables(self):
        row = {"F": 1.0, "total": 1.0, "rank": 1}
        t = {"common": {"a": {"M": 0.1}, "b": {"M": 0.2}}, "modes": {m: {"rows": {"a": dict(row), "b": dict(row)}, "chosen": "a", "n_ties": 1} for m in C.MODES}}
        return {"history": "h", "cs": "CS0", "round": "round0", "confirm_sha256": "x", "table": t}

    def test_first_difference_order(self):
        a = self.tables()
        self.assertEqual(C.first_difference(a, copy.deepcopy(a), True, True)["stage"], "保存形式")
        b = copy.deepcopy(a)
        b["table"]["modes"]["B"]["chosen"] = "b"
        self.assertEqual(C.first_difference(a, b, True, True)["stage"], "選択")
        b["table"]["modes"]["B"]["rows"]["a"]["F"] = 2.0
        self.assertEqual(C.first_difference(a, b, True, True)["stage"], "採点")
        b["table"]["common"]["c"] = {"M": 0.0}
        self.assertEqual(C.first_difference(a, b, True, True)["stage"], "候補")
        self.assertEqual(C.first_difference(a, b, True, False)["stage"], "入力")
        self.assertEqual(C.first_difference(a, b, False, False)["stage"], "版")

    def test_one_difference_is_detected(self):
        new = {"n": 2, "uncompressed_sha256": "s", "candidates": {"n": 2, "set_hash": "h"}, "by_mode": {m: {"chosen": "a", "chosen_cand_id": "p", "n_ties": 1, "weights": {"X": 1}} for m in C.MODES}}
        sv = {"table": {"n": 2, "uncompressed_sha256": "s"}, "brief": {"candidates": {"n": 2, "set_hash": "h"}, "chosen": {m: {"cand_id": "p"} for m in C.MODES}}, "by_mode": copy.deepcopy(new["by_mode"])}
        self.assertTrue(C.ok_round(C.compare_round(new, sv)))
        for path in (("n",), ("uncompressed_sha256",), ("candidates", "set_hash"), ("by_mode", "E", "chosen"), ("by_mode", "A", "n_ties"), ("by_mode", "B", "weights")):
            x = copy.deepcopy(new)
            o = x
            for k in path[:-1]:
                o = o[k]
            o[path[-1]] = "changed"
            self.assertFalse(C.ok_round(C.compare_round(x, sv)), path)

    def test_cells_do_not_overlap(self):
        self.assertEqual((len(C.CELLS), len(C.CELLS20), len(set(C.CELLS) | set(C.CELLS20))), (9, 3, 12))


class Guard(unittest.TestCase):
    def test_controls_are_stopped(self):
        d = C.violations_control()
        self.assertEqual(d["violations_after_import"], [])
        self.assertEqual({k: v["stopped"] for k, v in d["controls"].items()}, {k: True for k in d["controls"]})
        self.assertEqual(len(d["controls"]), 9)

    def test_import_only_opens_no_evaluator_file(self):
        r = subprocess.run([sys.executable, str(C.SEL), "--import-only"], capture_output=True, text=True, cwd=ROOT, stdin=subprocess.DEVNULL)
        d = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual((d["violations"], d["blocked_modules_loaded"], d["env_disabled"], d["env_real_api"]), ([], [], "1", None))
        self.assertFalse([p for p in d["opened_non_code"] if "evaluator_only" in p or "/runs/" in p])


if __name__ == "__main__":
    unittest.main()
