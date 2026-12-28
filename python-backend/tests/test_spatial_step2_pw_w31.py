"""pw-dev-v31 の固定作例（無送信・人工の入力）。教示の差の範囲・承認の本文の照合・4 条件の切り替え。"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from test_spatial_step2_pw_w29 import LAWN, WS, Src, crit  # noqa: E402

from plaza_backend.consensus_w29 import persona29 as P29  # noqa: E402
from plaza_backend.consensus_w29 import select29 as SL  # noqa: E402
from plaza_backend.consensus_w31 import compare31 as C  # noqa: E402
from plaza_backend.consensus_w31 import control31 as CT  # noqa: E402
from plaza_backend.consensus_w31 import persona31 as P31  # noqa: E402

LK, S0 = ("lawn_area", "use:R_lawn_c"), ("seats", "site")
CMP = [{"ev_id": "e1", "preferred": "seats", "over": "lawn_area", "utterance_id": "round1-X"}]


def kw(comps, hards=(), named=None, geom=None, extra=()):
    s = Src({LK: [100, 700, 300, 100], S0: [0, 0, 3, 6], **dict(extra)}, {LK: 100.0, S0: 0.0})
    cs = {"X": [crit("X", "lawn_area", "increase", LAWN), crit("X", "seats", "increase")], "Y": [crit("Y", "seats", "increase"), crit("Y", "lawn_area", "increase", LAWN)]}
    s.crits = cs
    n = s.n
    return dict(persons=["X", "Y"], criteria=cs, hards=list(hards), comparisons=comps, src=s, geom=np.zeros(n) if geom is None else np.array(geom), n_edits=np.ones(n, dtype=int), tie_rank=np.arange(n), named_unmet=np.zeros(n, dtype=int) if named is None else np.array(named), wset=WS)


IDS = ["c0", "c1", "c2", "c3"]


class Prompt(unittest.TestCase):
    def test_only_two_places(self):
        a, b = P29.PERSONA_PROMPT29.splitlines(), P31.PERSONA_PROMPT31.splitlines()
        gone, new = [x for x in a if x not in b], [x for x in b if x not in a]
        self.assertEqual((len(gone), len(new), len(b) - len(a)), (1, 2, 1))
        self.assertEqual(gone[0].replace("優先順位を付けたり、", ""), new[0])
        self.assertEqual(new[1], "- " + P31.EXPRESS_TEXT31)
        self.assertEqual([x for x in b if x not in new], [x for x in a if x not in gone])

    def test_kept(self):
        for w in ("対立したり、譲ったり、数を挙げたり、", "同じ配置を求めたり、要望を足したり、受け入れたりする必要はありません", "1〜3文", "この順序だけから新しい必須条件を作らず"):
            self.assertIn(w, P31.PERSONA_PROMPT31)

    def test_text_is_the_request(self):
        t = (CT.ROOT31 / CT.REQUEST31).read_text(encoding="utf-8")
        self.assertIn(P31.EXPRESS_TEXT31, "".join(t.split()))

    def test_source_change_is_refused(self):
        with self.assertRaises(ValueError):
            P31.build_prompt31(P31.PERSONA_PROMPT31)


class Document(unittest.TestCase):
    def test_document(self):
        old, ok = CT.APPROVAL_DOC31, "nd31-d5-20261224a"
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.md"
            try:
                CT.APPROVAL_DOC31 = str(f)
                bad = lambda: CT.document_problems31({"approval_document": CT.approval_document31(ok)}, ok, "real")  # noqa: E731
                self.assertTrue(bad())
                f.write_text("nd31-d3-20261224a\n", encoding="utf-8")
                self.assertTrue(bad())
                f.write_text(ok + "\n", encoding="utf-8")
                self.assertEqual(bad(), [])
                saved = CT.approval_document31(ok)
                f.write_text(ok + " 変更\n", encoding="utf-8")
                self.assertTrue(CT.document_problems31({"approval_document": saved}, ok, "real"))
                self.assertTrue(CT.document_problems31({"approval_document": CT.approval_document31(ok, "fake")}, ok, "real"))
            finally:
                CT.APPROVAL_DOC31 = old

    def test_limits(self):
        self.assertEqual({(v["approved_usd"], v["max_attempts"], v["max_proposals"], tuple(v["logical_calls"].values())) for v in CT.UNIT_LIMITS31.values()}, {(4.0, 56, 6, (14, 14, 0))})
        self.assertEqual((CT.GLOBAL31["cap_usd"], CT.GLOBAL31["max_attempts"], CT.GLOBAL31["max_logical_calls"]), (8.0, 112, 56))


class Four(unittest.TestCase):
    def go(self, comps, r, **k):
        q = k.pop("off", ())
        return C.compare31(kw(comps, **k), r, "D3", 0.25, IDS, q)

    def test_no_comparison(self):
        res, x = self.go({"X": [], "Y": []}, {"X": {"lawn_area": 1}, "Y": {}})
        for a, b in (("A", "B"), ("A+R", "B+R")):
            self.assertTrue(np.array_equal(res[a]["total"], res[b]["total"]) and np.array_equal(res[a]["rank"], res[b]["rank"]))
        self.assertEqual([d["b_changed"] for d in x["diffs"]], [False] * 4)
        self.assertEqual([d["w_changed"] for d in x["diffs"]], [False, False, True, True])
        self.assertEqual((x["n_comparisons_passed"], x["n_comparisons_applied"]), (0, 0))

    def test_drop_is_not_reused(self):
        _, x = self.go({"X": CMP, "Y": []}, {"X": {"lawn_area": 1}, "Y": {}})
        w = {c: x["weights"][c]["X"] for c in C.CONDITIONS}
        self.assertGreater(w["B"]["b"]["seats"], w["B"]["b"]["lawn_area"])
        self.assertEqual({c: w[c]["r_original"]["lawn_area"] for c in w}, {c: 1 for c in w})                         # 元の根拠は 4 条件で同じ
        r = w["B"]["b"]["seats"] / w["B"]["b"]["lawn_area"]
        self.assertEqual(w["B+R"]["r_used"]["lawn_area"], int(r > 1.25))
        self.assertEqual(bool(w["B+R"]["dropped"]), r <= 1.25)
        self.assertEqual((w["A+R"]["r_used"]["lawn_area"], w["A+R"]["dropped"], w["B"]["r_used"]["lawn_area"], w["A"]["r_used"]["lawn_area"]), (1, [], 0, 0))
        self.assertEqual(x["weights"]["A"]["Y"]["b"], x["weights"]["B"]["Y"]["b"])                                    # 比較のない人の b は変わらない

    def test_drop_happens_and_is_recorded(self):
        T, D = ("table_count", "site"), ("stage_count", "site")
        s = Src({LK: [100, 700, 300, 100], S0: [0, 0, 3, 6], T: [0, 1, 2, 3], D: [0, 1, 0, 1]}, {LK: 100.0, S0: 0.0, T: 0.0, D: 0.0})
        s.crits = cs = {"X": [crit("X", "lawn_area", "increase", LAWN)] + [crit("X", i, "increase") for i in ("seats", "table_count", "stage_count")], "Y": [crit("Y", "seats", "increase")]}
        comps = {"X": [{"ev_id": "e1", "preferred": "seats", "over": "table_count", "utterance_id": "round1-X"}, {"ev_id": "e2", "preferred": "table_count", "over": "lawn_area", "utterance_id": "round1-X"}], "Y": []}
        k = dict(kw(comps), criteria=cs, src=s)
        res, x = C.compare31(k, {"X": {"lawn_area": 1, "seats": 1}, "Y": {}}, "D3", 0.25, IDS)
        w = {c: x["weights"][c]["X"] for c in C.CONDITIONS}
        b = w["B+R"]["b"]
        self.assertTrue(1 < b["table_count"] / b["lawn_area"] <= 1.25)                                               # 補正をそのまま掛けると、述べられた向きが逆になる
        self.assertEqual([(q["item"], q["because"]["ev_id"]) for q in w["B+R"]["dropped"]], [("lawn_area", "e2")])
        self.assertEqual((w["B+R"]["r_original"]["lawn_area"], w["B+R"]["r_used"]["lawn_area"], w["B+R"]["r_used"]["seats"]), (1, 0, 1))
        self.assertGreater(w["B+R"]["w"]["table_count"], w["B+R"]["w"]["lawn_area"])
        self.assertEqual((w["A+R"]["r_used"]["lawn_area"], w["A+R"]["r_used"]["seats"], w["A+R"]["dropped"]), (1, 1, []))  # 比較のない条件に、除外を転用しない
        self.assertTrue(np.array_equal(res["B+R"]["total"], SL.score29(**dict(k, r={"X": {"lawn_area": 1, "seats": 1}, "Y": {}}, stage="D3", lam=0.25))["total"]))

    def test_opposite_comparisons_are_equal(self):
        _, x = self.go({"X": CMP + [{"ev_id": "e2", "preferred": "lawn_area", "over": "seats", "utterance_id": "round2-X"}], "Y": []}, {"X": {"lawn_area": 1}, "Y": {}})
        w = x["weights"]["B+R"]["X"]
        self.assertAlmostEqual(w["b"]["seats"], w["b"]["lawn_area"], places=9)                                        # 逆向きの 2 件で同率
        self.assertEqual({q["kind"] for q in w["original_conflict"]}, {"equal"})
        self.assertEqual(w["dropped"], [])

    def test_first_choice_change_is_detected(self):
        """芝生だけ良い案と席だけ良い案。等重みでは芝生の案、『席＞芝生』の比較が入ると席の案が第一候補になる（統制の作例）。"""
        s = Src({LK: [0, 700, 0, 0], S0: [0, 0, 27, 3]}, {LK: 0.0, S0: 0.0})
        s.crits = cs = {"X": [crit("X", "lawn_area", "increase", LAWN), crit("X", "seats", "increase")], "Y": [crit("Y", "lawn_area", "increase", LAWN), crit("Y", "seats", "increase")]}
        k = dict(kw({"X": CMP, "Y": [dict(CMP[0], ev_id="y1")]}), criteria=cs, src=s)
        _, x = C.compare31(k, {"X": {}, "Y": {}}, "D3", 0.25, IDS)
        self.assertEqual({c: x["choice"][c]["chosen"] for c in C.CONDITIONS}, {"A": "c1", "B": "c2", "A+R": "c1", "B+R": "c2"})
        self.assertEqual({(d["from"], d["to"]): d["first_changed"] for d in x["diffs"]}, {("A", "B"): True, ("A+R", "B+R"): True, ("B", "B+R"): False, ("A", "A+R"): False})

    def test_held(self):
        _, x = self.go({"X": [dict(CMP[0], over="stage_count")], "Y": []}, {"X": {}, "Y": {}})
        q = x["weights"]["B+R"]["X"]["comparisons"][0]
        self.assertEqual((q["use"], q["why"], x["n_comparisons_passed"], x["n_comparisons_applied"]), ("held", "評価の項目にない: stage_count", 1, 0))
        self.assertFalse(any(d["b_changed"] or d["first_changed"] for d in x["diffs"][:2]))

    def test_hard_and_named_are_kept(self):
        h = {"item": "lawn_area", "scope": LAWN, "value": 200.0, "bound": "min", "ev_id": "h", "person": "Y", "utterance_id": "round1-Y"}
        res, x = self.go({"X": CMP, "Y": CMP}, {"X": {}, "Y": {}}, hards=[h], named=[0, 1, 0, 0], geom=[0, 0, 0, 0])
        self.assertEqual({c: x["choice"][c]["chosen"] for c in C.CONDITIONS}, {c: "c2" for c in C.CONDITIONS})         # 必須で c0・c3、名指しで c1 が外れる
        self.assertTrue(all(np.array_equal(res["A"]["hard_unmet"], res[c]["hard_unmet"]) and np.array_equal(res["A"]["named_unmet"], res[c]["named_unmet"]) for c in res))

    def test_actual_equals_the_selection(self):
        k, r = kw({"X": CMP, "Y": []}), {"X": {"seats": 1}, "Y": {"lawn_area": 1}}
        a, b = SL.score29(r=r, stage="D3", lam=0.25, **k), C.four31(k, r, "D3", 0.25)["B+R"]
        self.assertTrue(np.array_equal(a["total"], b["total"]) and np.array_equal(a["rank"], b["rank"]) and a["chosen"] == b["chosen"])

    def test_off_one_person(self):
        both, r = {"X": CMP, "Y": [dict(CMP[0], ev_id="y1")]}, {"X": {}, "Y": {}}
        _, x = self.go(both, r, off=("Y",))
        _, y = self.go({"X": CMP, "Y": []}, r)
        self.assertEqual(x["weights"]["B+R"], y["weights"]["B+R"])
        self.assertEqual(x["off"], ["Y"])


if __name__ == "__main__":
    unittest.main()
