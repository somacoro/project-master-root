"""pw-dev-v30 の固定作例（無送信・人工の入力）。条件付きの譲歩の失効と、比較の適用・保留の記録。下流の処理の確認で、抽出の精度は確かめない。"""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from test_spatial_step2_pw_w29 import G, LAWN, WS, Src, build, crit, ev, level, one, run  # noqa: E402

from plaza_backend.consensus_w29 import criteria29 as CR  # noqa: E402
from plaza_backend.consensus_w30.criteria30 import build30, weight_record30  # noqa: E402

KEY = "use:R_lawn_c"


def keep(u, span="残して", base="P001"):
    return [ev("wish", u, "lawn_area", LAWN, "maintain", span, base), level(u, "lawn_area", LAWN, 700, "maintain_base_value", span, base)]


def conc(u, base="P002", scope="conditional", n=""):
    return {"kind": "conditional_concession", "person": "Y", "utterance_id": u, "base_proposal_id": base, "ev_id": "c" + n, "span": "席が増えるなら芝生は減ってもいい", "comparison": {"preferred": "seats", "over": "lawn_area"}, "concession": {"decrease_of": "lawn_area"}, "valid": {"scope": scope}}


def b30(evs, base="P003"):
    return build30("Y", evs, base, lambda p, i, s: {"lawn_area": 700.0, "seats": 3.0}.get(i), texts=None)


def relief(b):
    c = one(b, "lawn_area", KEY)
    return [r["ev_id"] for r in (c or {}).get("relief_if") or []]


class ConcessionLapse(unittest.TestCase):
    def test_old_version_keeps_it(self):
        self.assertEqual([r["ev_id"] for r in one(build(keep("round1-Y") + [conc("round2-Y")] + keep("round3-Y", "やっぱりこのまま残したい", "P003")), "lawn_area", KEY)["relief_if"]], ["c"])

    def test_stays(self):
        aff = {"kind": "affirm29", "person": "Y", "utterance_id": "round3-Y", "base_proposal_id": "P003", "target": {"item": "lawn_area", "scope": LAWN}, "span": "芝生がいいですね", "ev_id": "a"}
        for name, evs in {"維持→譲歩": keep("round1-Y") + [conc("round2-Y")], "同じ発話": keep("round2-Y", base="P002") + [conc("round2-Y")], "同じ発話・逆順": [conc("round2-Y")] + keep("round2-Y", base="P002"),
                          "肯定だけ": keep("round1-Y") + [conc("round2-Y"), aff], "他の項目の維持": keep("round1-Y") + [conc("round2-Y"), ev("wish", "round3-Y", "seats", None, "maintain", "席はこのまま", "P003")]}.items():
            with self.subTest(name):
                b = b30(evs)
                self.assertEqual((relief(b), b["concessions"][0]["active"]), (["c"], True))

    def test_lapses(self):
        for name, evs, by in (("維持", keep("round1-Y") + [conc("round2-Y")] + keep("round3-Y", "やっぱりこのまま残したい", "P003"), "maintain"),
                              ("増加→維持", keep("round1-Y") + [conc("round2-Y"), ev("wish", "round3-Y", "lawn_area", LAWN, "+", "もっと広げて", "P003")] + keep("round4-Y", base="P004"), "seek")):
            with self.subTest(name):
                b = b30(evs, "P004")
                self.assertEqual((relief(b), b["concessions"][0]["active"], b["concessions"][0]["lapsed"]["kind"]), ([], False, by))
                self.assertEqual(one(b, "lawn_area", KEY)["type"], "maintain")

    def test_new_concession_after_lapse(self):
        b = b30(keep("round1-Y") + [conc("round2-Y", n="1")] + keep("round3-Y", base="P003") + [conc("round4-Y", "P004", n="2")], "P004")
        self.assertEqual((relief(b), [x["active"] for x in b["concessions"]]), (["c2"], [False, True]))

    def test_this_turn_is_unchanged(self):
        b = b30(keep("round1-Y") + [conc("round2-Y", scope="this_turn")], "P003")
        self.assertEqual((relief(b), b["concessions"][0]["active"]), ([], False))

    def test_selection_follows_the_latest_statement(self):
        """同じ 3 候補（今のまま／芝生を半分にして席 6／芝生を保って席 3）で、言い直しの前・後（v29 の扱い）・後（v30 の扱い）の第一候補。"""
        cols, base = {("lawn_area", KEY): [700, 350, 700], ("seats", "site"): [0, 6, 3]}, {("lawn_area", KEY): 700.0, ("seats", "site"): 0.0}
        seat = [ev("wish", "round1-Y", "seats", None, "+", "席がほしい", "P001")]
        before, after = seat + keep("round1-Y") + [conc("round2-Y")], seat + keep("round1-Y") + [conc("round2-Y")] + keep("round3-Y", "やっぱり残したい", "P003")
        f = lambda b: run(Src(cols, base), {"Y": b["criteria"]}, "D3", r={"Y": {}})["order"][0]  # noqa: E731
        self.assertEqual((f(b30(before)), f(build(after)), f(b30(after))), (1, 1, 2))
        s = run(Src(cols, base), {"Y": b30(after)["criteria"]}, "D3", r={"Y": {}})["per"]["Y"]["s"]["lawn_area"]
        np.testing.assert_allclose(s, [1, .5, 1])

    def test_no_concession_is_identical(self):
        evs = keep("round1-Y") + [ev("wish", "round2-Y", "seats", G("西"), "+", "席を", "P002")]
        self.assertEqual(b30(evs), CR.build29("Y", evs, "P003", lambda p, i, s: {"lawn_area": 700.0, "seats": 3.0}.get(i), texts=None))


class WeightRecord(unittest.TestCase):
    C = [{"ev_id": "e1", "preferred": "event_area", "over": "lawn_area"}]

    def test_applied_and_held(self):
        a, h = weight_record30(["event_area", "lawn_area", "seats"], self.C, WS), weight_record30(["event_area", "seats"], self.C, WS)
        self.assertEqual((a["comparisons"][0]["use"], a["effective"]), ("applied", True))
        self.assertEqual((h["comparisons"][0]["use"], h["comparisons"][0]["why"], h["comparisons"][0]["missing"], h["effective"]), ("held", "not_in_items", ["lawn_area"], False))
        self.assertEqual(h["b"], {"event_area": .5, "seats": .5})

    def test_ten_items_have_one_hypothesis(self):
        x = weight_record30(["event_area", "lawn_area"] + [f"i{n}" for n in range(8)], self.C, WS)
        self.assertEqual((x["grid_hypotheses"], x["comparisons"][0]["use"], x["effective"]), (1, "applied", False))
        self.assertEqual(len(set(x["b"].values())), 1)
        y = weight_record30(["event_area", "lawn_area"] + [f"i{n}" for n in range(9)], self.C, WS)
        self.assertEqual((y["grid_hypotheses"], y["comparisons"][0]["why"], y["b"]), (0, "no_hypothesis", {}))

    def test_strength_by_number_of_items(self):
        r = [(lambda b: b["event_area"] / b["lawn_area"])(weight_record30(["event_area", "lawn_area"] + [f"i{n}" for n in range(K - 2)], self.C, WS)["b"]) for K in range(2, 11)]
        self.assertTrue(all(a > b for a, b in zip(r, r[1:])))
        self.assertGreater(r[4], 1.25)          # K=6
        self.assertLess(r[5], 1.25)             # K=7: 比較 1 件の差が、再要求の補正 1 件より小さい


if __name__ == "__main__":
    unittest.main()
