"""pw-dev-v8（十分性の基準と、数値を含まない希望・反応の無送信診断）の単体テスト。API・通信は使わない。

保存済みの R2 の記録（読み取りだけ）と、小さな合成の候補を使う。大きな候補集合の作り直しはしない。
"""
import copy
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "analysis"))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw_v8 as V8  # noqa: E402
from plaza_backend.consensus_w3 import select3 as S3  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w5 import select5 as S5  # noqa: E402

sys.argv = _ARGV


class _Ev:
    """合成の評価器: 値は候補の features、満足度は 30 席を上限にした線形。"""

    def value(self, cand, item, scope=None):
        if scope and scope.get("label") == "南":
            return cand["features"]["seats_south"]
        return cand["features"][item]

    def s_of(self, v, item):
        return min(1.0, max(0.0, v / 30.0))


def _cand(i, seats, south, n_edits, ops=()):
    return {"cand_id": f"C{i}", "order": i, "n_edits": n_edits, "ops": list(ops), "features": {"seats": seats, "seats_south": south}, "physical_key": f"k{i}"}


def _pms(base_g4):
    south = {"kind": "geographic", "label": "南"}
    return {"G3": {"weights": {"seats": 1.0}, "subs": {"seats": [{"scope": south, "scope_key": "geo:南", "wish_id": "w1"}]}, "suff": {}, "policy": "hold_renorm"},
            "G4": {"weights": {"seats": 1.0}, "subs": {"seats": [{"scope": None, "scope_key": "site", "wish_id": "w2"}]}, "suff": {("seats", "site"): base_g4}, "policy": "hold_renorm"}}


class SufficiencyRuleTest(unittest.TestCase):
    def test_first_sufficiency_is_g4_k02_with_9_seats(self):
        f = V8.first_sufficiency("r2B")
        self.assertEqual((f["utterance_id"], f["round"], f["base_proposal_id"], f["base_value"]), ("G4-k02", 2, "P002", 9))

    def test_restatement_is_not_an_explicit_change(self):
        f = V8.first_sufficiency("r2B")
        for k in (2, 3, 4, 5):
            changes, restated = V8.explicit_changes("r2B", k, f)
            self.assertEqual(changes, [])
            self.assertEqual([x["round"] for x in restated], list(range(3, k + 1)))

    def test_op_class(self):
        add = _cand(1, 18, 18, 1, [{"op": "add_object", "type": "bench", "id": "bench#9"}])
        rem = _cand(2, 12, 12, 1, [{"op": "remove_object", "id": "bench#1"}])
        mov = _cand(3, 15, 15, 1, [{"op": "move_object", "id": V8.TARGET_BENCH}])
        same = _cand(0, 15, 15, 0)
        self.assertEqual(V8.op_class(same, 15), ["維持"])
        self.assertEqual(V8.op_class(add, 15), ["増席"])
        self.assertEqual(V8.op_class(rem, 15), ["減席"])
        self.assertEqual(V8.op_class(mov, 15), ["移動のみ", "対象のベンチの移動（参考）"])


class SufficiencyMechanismTest(unittest.TestCase):
    """基準量を下げると、基準量以上の候補での G4 の満足度が下がり、減席の順位が上がる。G3 の増席による効用の上昇は残り、最上位は変わらない。"""

    def setUp(self):
        self.cands = [_cand(0, 15, 15, 0), _cand(1, 21, 21, 2), _cand(2, 12, 12, 1), _cand(3, 15, 12, 1)]
        self.ev = _Ev()

    def _score(self, base):
        return S5.score5(self.ev, self.cands, _pms(base), [], self.cands[0], {"tie_rule": "tie-public-change-v1"})

    def test_values_ranks_choice(self):
        cur, fst = self._score(15), self._score(9)
        self.assertEqual(cur["chosen"], "C1")
        self.assertEqual(fst["chosen"], "C1")                                   # 最終の選択は同じ
        for c in self.cands:                                                     # G3 の効用は基準量で変わらない
            self.assertEqual(cur["by_id"][c["cand_id"]]["per_person"]["G3"]["U"], fst["by_id"][c["cand_id"]]["per_person"]["G3"]["U"])
        self.assertAlmostEqual(cur["by_id"]["C0"]["per_person"]["G4"]["U"], 0.5)   # 15 席で頭打ち
        self.assertAlmostEqual(fst["by_id"]["C0"]["per_person"]["G4"]["U"], 0.3)   # 9 席で頭打ち
        self.assertAlmostEqual(cur["by_id"]["C2"]["per_person"]["G4"]["U"], 0.4)   # S-current では 12 席は減点
        self.assertAlmostEqual(fst["by_id"]["C2"]["per_person"]["G4"]["U"], 0.3)   # S-first では 9 席以上は同じ
        self.assertEqual(cur["by_id"]["C1"]["per_person"]["G4"]["U"], cur["by_id"]["C0"]["per_person"]["G4"]["U"])   # 増席は G4 の効用を変えない

    def test_suff_only_caps_gain(self):
        r = S3.score3(self.ev, self.cands, _pms(15), None, self.cands[0])
        self.assertEqual(r["by_id"]["C1"]["per_person"]["G4"]["s"]["seats"], 0.5)
        self.assertEqual(r["by_id"]["C1"]["per_person"]["G3"]["s"]["seats"], 0.7)


class MockOutputTest(unittest.TestCase):
    """模擬の抽出出力は I′ の出力仕様の検証を通る。項目のない個別の物体の依頼（M09）だけは、R2 の実例と同じく検証で止まる。"""

    @classmethod
    def setUpClass(cls):
        cls.cx = V8.V7.context_at("r2B", 2)

    def test_validation(self):
        for mid, variants in V8.mock_outputs().items():
            for vname, items in variants:
                v = I3.validate({"evidence": copy.deepcopy(items)}, V8.MEANINGS[mid], self.cx["vocab"])
                self.assertEqual(v["output_errors"], [], (mid, vname))
                if mid == "M09":
                    self.assertEqual(len(v["rejected"]), 1)
                else:
                    self.assertEqual(v["rejected"], [], (mid, vname))

    def test_spans_are_substrings(self):
        for mid, variants in V8.mock_outputs().items():
            for _, items in variants:
                for it in items:
                    self.assertIn(it["span"], V8.MEANINGS[mid])


class SavedRunTest(unittest.TestCase):
    """保存した診断の出力がある時だけ、要点を照合する。"""

    def test_saved_summary(self):
        p = V8.RUN8 / "sufficiency" / "suff_summary.json"
        if not p.exists():
            self.skipTest("v8 の出力がない")
        s = V8.load(p)
        self.assertTrue(s["all_S_current_reproduced"])
        self.assertEqual(s["api_calls"], 0)
        self.assertEqual([pt["suff_base"]["S-current"] for pt in s["points"]], [9, 15, 21, 27])
        self.assertTrue(all(pt["suff_base"]["S-first"] == 9 for pt in s["points"]))
        self.assertTrue(all(pt["level3_choice"]["same_chosen_id"] for pt in s["points"]))
        self.assertEqual(s["points"][0]["level1_values"]["n_candidates_total_changed"], 0)       # P002 は同じ値の対照
        self.assertTrue(all(pt["level1_values"]["n_candidates_G3_U_changed"] == 0 for pt in s["points"]))


if __name__ == "__main__":
    unittest.main()
