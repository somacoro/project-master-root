"""pw-dev-v2（consensus_w2）の単体テスト。API は使わない。保存済みの候補を読むテストは、ファイルが無ければ飛ばす。"""
import copy
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "analysis"))

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import scenes_pw as SP  # noqa: E402
from plaza_backend.consensus_w2 import extract2 as X2  # noqa: E402
from plaza_backend.consensus_w2 import geo as G  # noqa: E402
from plaza_backend.consensus_w2 import select2 as S2  # noqa: E402
from plaza_backend.consensus_w2 import slots as SLT  # noqa: E402
from plaza_backend.consensus_w2 import wishset2 as W2  # noqa: E402

CONFIRM = HERE.parent.parent / "doc/research/spatial_consensus/step2_v2/pref_weights/runs/pw-confirm-20261214a"


def _saved_available():
    return (CONFIRM / "support" / "sk_split_path" / "candidates_P002.json").exists()


class TestDirection(unittest.TestCase):
    def test_direction_cues(self):
        self.assertEqual(X2.direction_of("東側の座席は減らしてほしい")[0], "-")
        self.assertEqual(X2.direction_of("ベンチは撤去してほしい")[0], "-")
        self.assertEqual(X2.direction_of("芝生は広く残したい")[0], "maintain")
        self.assertEqual(X2.direction_of("座れる場所を増やしたい")[0], "+")
        self.assertEqual(X2.direction_of("芝生も少しはあったほうがいいかもしれません")[0], "+")

    def test_relation_is_category4_not_two_wishes(self):
        sc = SW.Scene(SP.sk_split_path())
        X = X2.ScopedExtractor(sc, G.geo_scopes(sc))
        evs = X.extract("芝生の近くに座席がほしい", "G4", "u1", "P001")
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0]["target"]["relation"], "near:芝生")
        self.assertEqual(evs[0]["evaluability"]["category"], 4)


class TestGeoScopes(unittest.TestCase):
    def test_split_east_west_from_initial_path(self):
        sc = SW.Scene(SP.sk_split_path())
        g = G.geo_scopes(sc)
        self.assertEqual(g["東"]["rect"][0], 20)
        self.assertEqual(g["西"]["rect"][2], 16)
        self.assertTrue(g["中央"].get("unresolved"))      # 中央の通路がある場面では『中央』を一つに決めない

    def test_limited_center_from_labelled_region(self):
        sc = SW.Scene(SP.sk_center_limited())
        g = G.geo_scopes(sc)
        self.assertFalse(g["中央"].get("unresolved"))
        self.assertEqual(g["東"]["rect"], (12.0, 0.0, 24.0, 16.0))

    @unittest.skipUnless(_saved_available(), "保存済み候補なし")
    def test_c2_019_vs_020_east_seats(self):
        import json
        sc = SW.Scene(SP.sk_split_path())
        c2 = json.loads((CONFIRM / "support/sk_split_path/candidates_P002.json").read_text(encoding="utf-8"))["candidates"]
        by = {c["cand_id"]: c for c in c2}
        rv = G.RegionalValues(sc)
        east = {"kind": "geographic", "label": "東"}
        self.assertEqual({k: by["C2_019"]["features"][k] for k in ("lawn_area", "event_area", "seats", "rest_seats")},
                         {k: by["C2_020"]["features"][k] for k in ("lawn_area", "event_area", "seats", "rest_seats")})
        self.assertEqual(rv.value(by["C2_019"], "seats", east), 6)
        self.assertEqual(rv.value(by["C2_020"], "seats", east), 9)


class TestWishset2(unittest.TestCase):
    def setUp(self):
        self.sc = SW.Scene(SP.sk_split_path())
        self.X = X2.ScopedExtractor(self.sc, G.geo_scopes(self.sc))
        self.st = W2.WishStore2(["G3", "G4"])

    def say(self, text, uid, person="G4"):
        evs = self.X.extract(text, person, uid, "P001")
        return [self.st.apply(dict(e, person=person))["class"] for e in evs]

    def test_scope_add_change_withdraw_readd(self):
        self.say("座れる場所が欲しい", "u1")
        self.assertEqual(self.say("東側に座席がほしい", "u2"), ["new_scope"])
        self.say("東側じゃなくて西側に座席がほしい", "u3")
        snap = self.st.snapshot("G4")
        self.assertEqual(snap["wishes"]["seats|geo:東"]["status"], "superseded")
        self.assertIn("seats|geo:西", snap["active_wish_keys"])
        self.say("西側の座席の希望は取り下げます", "u4")
        snap = self.st.snapshot("G4")
        self.assertEqual(snap["active_wish_keys"], ["seats|site"])            # 範囲を指定した取り下げは敷地全体の希望を残す
        self.say("座れる場所がほしい", "u5")
        self.assertEqual(self.st.snapshot("G4")["active_wish_keys"], ["seats|site"])   # 古い範囲を再利用しない
        self.assertEqual(self.say("西側に座席がほしい", "u6"), ["re_added"])
        self.assertEqual(set(self.st.snapshot("G4")["expected_weights"]), {"seats"})   # 重みは親項目だけ（分割で合計を増やさない）
        self.assertEqual(self.st.snapshot("G3")["active_wish_keys"], [])                 # 他者の希望は増やさない

    def test_decrease_is_held_not_plus(self):
        self.say("東側に座席がほしい", "u1")
        cls = self.say("東側の座席は減らしてほしい", "u2")
        self.assertIn(cls[0], ("contradiction_direction", "held_needs_new_evaluation"))
        snap = self.st.snapshot("G4")
        self.assertIn("seats|geo:東", snap["active_wish_keys"])     # 変更の印なしの逆向きは既存の希望を残して確認へ
        held = [k for k, w in snap["wishes"].items() if w["status"] == "held_needs_new_evaluation"]
        self.assertTrue(held)

    def test_sub_wish_keeps_parent_weight(self):
        self.say("芝生も座れる場所も欲しい", "u1")
        w1 = dict(self.st.snapshot("G4")["expected_weights"])
        self.say("東側に座席がほしい", "u2")
        self.assertEqual(self.st.snapshot("G4")["expected_weights"], w1)


class TestSelect2(unittest.TestCase):
    @unittest.skipUnless(_saved_available(), "保存済み候補なし")
    def test_site_only_matches_v0_choices(self):
        import json
        for sid in ("sk_center_limited", "sk_split_path"):
            sc = SW.Scene(getattr(SP, sid)())
            c2 = json.loads((CONFIRM / f"support/{sid}/candidates_P002.json").read_text(encoding="utf-8"))["candidates"]
            tr = json.loads((CONFIRM / f"support/{sid}/ab_trace.json").read_text(encoding="utf-8"))
            ev2 = S2.Evaluator2(sc, tr["normalization"])
            base = c2[0]
            for cond, row in tr["conditions"].items():
                for m in ("A", "B"):
                    pms = {p: {"weights": dict(w), "subs": {}, "suff": {}} for p, w in row["weights"][m].items()}
                    r = S2.score2(ev2, c2, pms, None, base)
                    self.assertEqual(r["chosen"], row["chosen"][m], (sid, cond, m))

    def _result(self, chosen, ties):
        return {"chosen": chosen, "ties": ties, "rows": []}

    def test_simultaneous_status_after_selection(self):
        self.assertEqual(S2.simultaneous_status(self._result("x1", ["x1"]), ["x1", "x2"])["status"], "simultaneous_chosen")
        r = S2.simultaneous_status(self._result("x0", ["x0", "x2"]), ["x2"])
        self.assertEqual(r["status"], "simultaneous_exists_not_chosen")
        self.assertTrue(r["in_tie_set"])
        self.assertEqual(S2.simultaneous_status(self._result("x0", ["x0"]), [])["status"], "no_simultaneous_candidate")
        self.assertEqual(S2.simultaneous_status(None, ["x1"])["status"], "unevaluable")
        self.assertEqual(S2.simultaneous_status(None, ["x1"], error=ValueError("boom"))["status"], "selection_failed")

    def test_chosen_case_small_input(self):
        """試験用の小さな入力（実験結果として数えない）: 同時成立候補が実際に選ばれる。"""
        sc = SW.Scene(SP.sk_split_path())
        ev2 = S2.Evaluator2(sc, sc.normalization())
        P1 = sc.initial_state()
        cands, _ = CA.generate(sc, P1, "P000", "T_", max_edits=1)
        for c in cands:
            c.pop("_masks", None)
        base = cands[0]
        pms = {"G4": {"weights": {"seats": 1.0}, "subs": {}, "suff": {}}}
        r = S2.score2(ev2, cands, pms, None, base)
        sim = [c["cand_id"] for c in cands if c["features"]["seats"] > base["features"]["seats"]]
        self.assertEqual(S2.simultaneous_status(r, sim)["status"], "simultaneous_chosen")

    def test_suff_cap_only_removes_gain_above_base(self):
        sc = SW.Scene(SP.sk_split_path())
        ev2 = S2.Evaluator2(sc, sc.normalization())
        cands, _ = CA.generate(sc, sc.initial_state(), "P000", "T_", max_edits=1)
        for c in cands:
            c.pop("_masks", None)
        base = cands[0]
        b = base["features"]["seats"]
        pm_on = {"G4": {"weights": {"seats": 1.0}, "subs": {}, "suff": {("seats", "site"): b}}}
        r = S2.score2(ev2, cands, pm_on, None, base)
        more = [c for c in cands if c["features"]["seats"] > b]
        less = [c for c in cands if c["features"]["seats"] < b]
        self.assertTrue(more and less)
        u_base = r["by_id"][base["cand_id"]]["per_person"]["G4"]["U"]
        self.assertAlmostEqual(r["by_id"][more[0]["cand_id"]]["per_person"]["G4"]["U"], u_base)     # 基準を超える分は利益なし
        self.assertLess(r["by_id"][less[0]["cand_id"]]["per_person"]["G4"]["U"], u_base)            # 基準未満は減点のまま


class TestSlots(unittest.TestCase):
    def test_existing_slots_kept_and_added_are_valid(self):
        for fn in (SP.sk_center_limited, SP.sk_split_path):
            sc = SW.Scene(fn())
            spec, kept, rejected = SLT.expanded_spec(sc)
            self.assertEqual(spec["slots"][:len(sc.spec["slots"])], sc.spec["slots"])
            for k in kept:
                for s in sc.spec["slots"]:
                    self.assertGreaterEqual(((k["x"] - s["x"]) ** 2 + (k["z"] - s["z"]) ** 2) ** 0.5, SLT.RULE["dedupe_m"])
            st = SLT.validity_state(sc)
            for k in kept:
                probe = {"id": "p", "type": "bench", "x": k["x"], "z": k["z"], "yaw_deg": k["yaw_deg"]}
                chk = sc.object_checks(SW.State(list(st.objects.values()) + [probe], list(st.regions.values())))["p"]
                self.assertTrue(chk["available"], (k, chk))

    def test_old_single_edit_candidates_contained(self):
        sc = SW.Scene(SP.sk_center_limited())
        spec, _, _ = SLT.expanded_spec(sc)
        sx = SW.Scene(spec)
        P0 = sc.initial_state()
        old, _ = CA.generate(sc, P0, "P000", "O_", max_edits=1)
        new, _ = CA.generate(sx, P0, "P000", "N_", max_edits=1)
        self.assertTrue({c["physical_key"] for c in old} <= {c["physical_key"] for c in new})


if __name__ == "__main__":
    unittest.main()
