"""pw-dev-v26 の単体テスト（研究 API を使わない。候補の列挙・採点はしない）。"""
import copy
import json
import os
import sys
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "analysis")]
from plaza_backend.consensus_w26 import cases26 as CS  # noqa: E402
from plaza_backend.consensus_w26 import evaluate26 as E26  # noqa: E402
from plaza_backend.consensus_w26 import interpret26 as I26  # noqa: E402
from plaza_backend.consensus_w26 import places26 as P26  # noqa: E402
from plaza_backend.consensus_w26 import trace26 as TR  # noqa: E402

ON = I26.rules_of(I26.RULES26_ON)
AGG = {"mean_weight": 0.5, "max_weight": 0.5, "softmax_tau": 0.05}


def ev(item, span, scope, t="wish", d="+"):
    return {"type": t, "span": span, "item": item, "scope": scope, "direction": d}


def multi(*labs, logic=None):
    return {"type": "multi", "labels": list(labs), "logic": logic, "text": None}


def rel(t, k="relation"):
    return {"type": k, "labels": [], "logic": None, "text": t}


class Places(unittest.TestCase):
    def test_logic_only_when_stated(self):
        self.assertEqual(P26.logic_of("東西の木のそば", ["東", "西"])[0], "each")
        self.assertEqual(P26.logic_of("東側と西側の木", ["東", "西"])[0], "each")
        self.assertEqual(P26.logic_of("東か西の木", ["東", "西"])[0], "either")
        self.assertEqual(P26.logic_of("東と西のどちらかの木", ["東", "西"])[0], "either")
        self.assertIsNone(P26.logic_of("東や西の木", ["東", "西"])[0])
        self.assertIsNone(P26.logic_of("東側。西側。", ["東", "西"])[0])

    def test_places(self):
        self.assertEqual([p["label"] for p in P26.places_of("トイレの周りと南側の通路")], ["トイレ", "南"])
        self.assertTrue(P26.places_of("南側の通路")[0]["coarse"])
        self.assertFalse(P26.places_of("南側")[0]["coarse"])
        self.assertEqual(P26.places_of("北西のトイレ周り")[0]["label"], "トイレ")
        for t in ("西の道路沿い", "南側の通路沿い", "ステージの前", "トイレの周りと噴水"):
            self.assertIsNone(P26.places_of(t), t)


class Normalize(unittest.TestCase):
    def test_source_is_not_changed(self):
        o = {"evidence": [ev("rest_seats", "東西の木のそばに席", multi("東", "西")), ev("surf_paved", "トイレの周りを舗装", rel("トイレの周り")), ev("surf_lawn", "芝生にこだわらない", rel(None, "none"), "not_required", None)]}
        b = copy.deepcopy(o)
        out, tags, log, direct = I26.normalize26(o, ON)
        self.assertEqual(o, b)
        self.assertEqual([t["raw"] for t in tags], [0, 1])
        self.assertEqual([d["kind"] for d in direct], ["not_requested14"])
        self.assertEqual(out["evidence"][0]["scope"]["logic"], "each")

    def test_paving_split_and_hold(self):
        out, tags, _, direct = I26.normalize26({"evidence": [ev("surf_paved", "x", multi("トイレ", "南", logic="each"))]}, ON)
        self.assertEqual([(e["scope"]["labels"], t["raw"]) for e, t in zip(out["evidence"], tags)], [(["トイレ"], 0), (["南"], 0)])
        for sc in (rel("西の道路沿い", "undefined_place"), multi("トイレ", "南", logic="either"), multi("トイレ", "南")):
            out, _, _, direct = I26.normalize26({"evidence": [ev("surf_paved", "x", sc)]}, ON)
            self.assertEqual((out["evidence"], [d["kind"] for d in direct]), ([], ["held13"]))

    def test_near_tree(self):
        f = lambda t, item="rest_seats": I26.normalize26({"evidence": [ev(item, "x", rel(t))]}, ON)[0]["evidence"][0]["scope"]  # noqa: E731
        self.assertEqual(f("木のそば")["type"], "none")
        self.assertEqual(f("東側の木の近く")["labels"], ["東"])
        self.assertEqual((f("東西の木のそば")["labels"], f("東西の木のそば")["logic"]), (["東", "西"], "each"))
        for t in ("今ある木のそば", "新しい木の近く", "ステージのそば"):
            self.assertEqual(f(t)["type"], "relation", t)
        self.assertEqual(f("木のそば", "seats")["type"], "relation")            # 項目に木の近さを含まない席は変えない

    def test_off_and_unknown_rule(self):
        o = {"evidence": [ev("rest_seats", "東西の木のそばに席", multi("東", "西"))]}
        out, _, log, direct = I26.normalize26(o, I26.rules_of({}))
        self.assertEqual((out, log, direct), (o, [], []))
        with self.assertRaises(ValueError):
            I26.rules_of({"no_such_rule": True})


class SavedResponses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import spatial_step2_pw_v26_lib as L
        cls.L = L

    def events(self, us, rules):
        return [x["event"] for x in self.L.interpret_only(us, rules)["event_log"]["events"]]

    def test_off_equals_v25(self):
        L = self.L
        for us in (["round0-X", "round0-Y"], ["round7-X"]):
            old = L.SM.DS.run_downstream25(L.env(), L.KB.INT12, L.SM.source_state(), L.outs_of(us), origin="saved_real_llm")
            self.assertEqual([x["event"] for x in old["event_log"]["events"]], self.events(us, {}))

    def test_places_kept_and_no_increase_from_maintain(self):
        e = self.events(["round7-X"], self.L.ON)
        w = [(x["target"]["item"], x["target"]["scope"]["label"], x["direction"]) for x in e if x["kind"] == "wish" and x["target"]["item"] != "lawn_area"]
        self.assertEqual(sorted(w), sorted([("surf_paved", P26.TOILET, "+"), ("seats_near_any_tree", "東", "maintain"), ("seats_near_any_tree", "西", "maintain"), ("surf_paved", "南", "maintain")]))
        r = self.L.interpret_only(["round7-X"], self.L.ON)["rounds"][-1]["records_after"]["X"]
        self.assertEqual(r["active_wish_keys"], [f"surf_paved|geo:{P26.TOILET}"])

    def test_not_required_is_record_only(self):
        e = [x for x in self.events(["round0-Y"], self.L.ON) if (x.get("target") or {}).get("item") == "surf_lawn"]
        self.assertEqual([x["kind"] for x in e], ["not_requested14"])
        r = self.L.interpret_only(["round0-Y"], self.L.ON)["rounds"][-1]
        self.assertNotIn("surf_lawn", r["records_after"]["Y"]["weights_B"])

    def test_toilet_scope_is_public_geometry(self):
        E = self.L.env()
        s = P26.scopes26(E["scopes"], E["sc"], {"paving_places": True})
        self.assertIs(P26.scopes26(E["scopes"], E["sc"], {}), E["scopes"])
        self.assertNotIn(P26.TOILET, E["scopes"])
        x0, z0, x1, z1 = s[P26.TOILET]["rect"]
        self.assertAlmostEqual(x0, 8.88 - 3.5)
        self.assertAlmostEqual(z0, 34.32 - 3.5)
        self.assertLessEqual(z1, E["sc"].H)
        self.assertGreater(x1, 16.89)

    def test_paving_measures_separate(self):
        from plaza_backend.consensus_w26 import paving26 as PV
        E = self.L.env()
        s0 = E["st0"] if isinstance(E["st0"], dict) else E["st0"].to_json()

        def m(v):
            s = copy.deepcopy(s0)
            r = next(x for x in s["regions"] if x["id"] == "R_pave")
            r.update(variant=v, shape=r["variants"][v])
            return PV.measure(E["sc"], s)
        a, b = m("south_path"), m("toilet_surround")
        self.assertGreaterEqual(a["south_cover"], 0.99)
        self.assertEqual((a["toilet_m2"], a["usable"], b["south_cover"]), (0, 0, 0))
        self.assertGreater(b["toilet_m2"], 0)


def row(cid, rank, unmet, sx, sy, n=1, F=None, wx=None):
    wx = wx or {k: 1 / len(sx) for k in sx}
    dx, dy = 1 - sum(wx[k] * sx[k] for k in sx), 1 - sum(sy.values()) / len(sy)
    f = round(CS.loss([dx, dy], AGG), 9)
    pp = {"X": {"U": 1 - dx, "D": dx, "w": wx, "s": sx, "detail": {k: [(f"X:{k}@site", v, v)] for k, v in sx.items()}}, "Y": {"U": 1 - dy, "D": dy, "w": {k: 1 / len(sy) for k in sy}, "s": sy, "detail": {k: [(f"Y:{k}@site", v, v)] for k, v in sy.items()}}}
    return {"cand_id": cid, "rank": rank, "tie_rank": rank, "geom": 0, "unmet": unmet, "F": f, "M": 1e-4 * n, "total": round(f + 1e-4 * n, 9), "n_edits": n, "ops": [], "levels": [("X", "a", "site", "min", 1, sx["a"], unmet == 0)], "pp": pp}


class Causes(unittest.TestCase):
    REC = {"state": "utility", "in_utility": True, "as_floor": False, "keys": ["b@"]}

    def run_(self, rows, chosen, f, rec=None):
        return CS.causes(rows, chosen, f, rec or self.REC, "X", rows[-1])

    def test_unmet_no_candidate_reflected_missing(self):
        base = row("c0", 3, 1, {"a": 0.0, "b": 0.0}, {"q": 0.0}, 0)
        ch, im = row("c1", 1, 0, {"a": 1.0, "b": 0.0}, {"q": 0.0}), row("c2", 2, 1, {"a": 0.0, "b": 1.0}, {"q": 0.0})
        g = lambda r: r["pp"]["X"]["s"]["b"] > 0  # noqa: E731
        self.assertEqual(self.run_([ch, im, base], ch, g)[2][0], "unmet_priority")
        self.assertEqual(self.run_([ch, base], ch, g)[2], ["no_candidate"])
        self.assertEqual(self.run_([im, base], im, g)[2], ["reflected"])
        self.assertEqual(self.run_([ch, im, base], ch, g, {"state": "rejected", "in_utility": False, "as_floor": False, "keys": ["b@"]})[2][:2], ["record_missing", "not_in_utility"])

    def test_own_others_blind(self):
        base = row("c0", 9, 0, {"a": 0.0, "b": 0.0}, {"q": 0.0}, 0)
        g = lambda r: r["cand_id"] == "im"  # noqa: E731
        ch, im = row("c1", 1, 0, {"a": 1.0, "b": 0.0}, {"q": 0.5}), row("im", 2, 0, {"a": 0.0, "b": 0.4}, {"q": 0.5})
        self.assertIn("own_tradeoff", self.run_([ch, im, base], ch, g)[2])
        ch, im = row("c1", 1, 0, {"a": 0.5, "b": 0.0}, {"q": 1.0}), row("im", 2, 0, {"a": 0.5, "b": 0.4}, {"q": 0.0})
        self.assertIn("others_aggregation", self.run_([ch, im, base], ch, g)[2])
        ch, im = row("c1", 1, 0, {"a": 0.5, "b": 0.0}, {"q": 1.0}), row("im", 2, 0, {"a": 0.5, "b": 0.0}, {"q": 1.0}, 2)
        c, d = self.run_([ch, im, base], ch, g)[2:]
        self.assertTrue({"measure_blind", "edit_or_tie"} <= set(c))
        self.assertEqual(d["blind_to"], ["基準案", "選択案"])

    def test_weight_room_uses_current_order(self):
        rows = [row("a", 1, 0, {"a": 1.0, "b": 0.0}, {"q": 0.5}), row("b", 2, 0, {"a": 0.0, "b": 0.9}, {"q": 0.5}), row("c", 3, 1, {"a": 1.0, "b": 1.0}, {"q": 1.0})]
        w = CS.weight_room(rows, "X", AGG, 9)
        self.assertEqual((w["current"]["cand_id"], w["n_choices"], w["n_weights"]), ("a", 2, 11))
        self.assertEqual(CS.weight_room(rows, "X", AGG, 9, layer=False)["current"]["cand_id"], "c")
        t = CS.tradeoff(rows, "X")
        self.assertTrue(t["pairs"][0]["tradeoff"])
        self.assertEqual(t["n_layer"], 2)


class Evaluate(unittest.TestCase):
    def test_flat_after_worse_is_not_kept(self):
        r = lambda s, p, n, a="maintain": E26.outcome26({"initial": 0, "seen": s, "prev": p, "now": n}, a)["result"]  # noqa: E731
        self.assertEqual(r(6, 4, 4), "悪化のまま（横ばい）")
        self.assertEqual(r(6, 6, 6), "維持")
        self.assertEqual(r(0, 0, 0), "基準の値が 0（維持を確かめられない）")
        self.assertEqual(r(5, 5, 0, "not_required"), "対象外（実現を求めていない）")
        self.assertEqual(r(5, 5, 2, "reduce"), "実現")

    def test_unneeded_split(self):
        self.assertEqual([E26.act26("unneeded", s) for s in ("屋根はいりません", "机を減らして")], ["not_required", "reduce"])

    def test_social(self):
        s = {"objects": [{"type": "table", "x": 10, "z": 5}, {"type": "bench", "x": 11, "z": 5}, {"type": "bench", "x": 30, "z": 5}, {"type": "bench", "x": 10, "z": 30}]}
        self.assertEqual(E26.social26(s, (0, 0, 42, 20)), {"tables": 1, "benches": 2, "seats": 6, "both_in_range": True, "benches_near_each_table": [1], "table_with_2_benches_near": 0})


class Trace(unittest.TestCase):
    def test_wanted_places(self):
        self.assertEqual(TR.wanted_places({"scope": rel("木のそば")}), [])
        self.assertEqual(TR.wanted_places({"scope": rel("北西のトイレ周り")}), [P26.TOILET])
        self.assertEqual(TR.wanted_places({"scope": multi("トイレ", "南")}), [P26.TOILET, "南"])
        self.assertEqual(TR.wanted_places({"scope": rel("西の道路沿い", "undefined_place")}), ["?西の道路沿い"])


class TraceFloor(unittest.TestCase):
    def test_floor_is_linked_by_place_label(self):
        """採点の水準の行は表示名（南）、イベントの鍵は geo:南。結べないと、下限として評価された根拠が『保留』に見える。"""
        tg = {"item": "surf_paved", "scope": {"kind": "geographic", "label": "南"}}
        evs = [{"utterance_id": "round7-X", "kind": "wish", "target": tg, "direction": "maintain", "evidence_ref26": [3]}, {"utterance_id": "round7-X", "kind": "level_goal", "target": tg, "level": {"value": 5.0}, "evidence_ref26": [3]}]
        det = {"wishes": [{"item": "surf_paved", "key": "geo:南~dir:maintain", "wish_id": "X:surf_paved@geo:南", "utterance_ids": ["round7-X"], "spans": ["s"], "status": "held_needs_new_evaluation"}]}
        e = dict(ev("surf_paved", "s", {"type": "label", "labels": ["南"], "logic": None, "text": None}, "wish", "maintain"))
        r = {"pp": {"X": {"detail": {}, "w": {}}}, "levels": [["X", "surf_paved", "南", "min", 5.0, 5.0, True]]}
        x = TR.row_of("round7-X", "X", 3, e, evs, set(), det, r, r)
        self.assertEqual((x["state"], len(x["floor"]), x["place_kept"]), ("floor", 1, ["南"]))


class Generated(unittest.TestCase):
    def test_generated_files_match_source(self):
        import spatial_step2_pw_v26_gen as G
        for n in G.JOBS:
            self.assertEqual((G.PK / "consensus_w26" / n).read_text(encoding="utf-8"), G.build(n), n)

    def test_support_side_does_not_import_evaluation(self):
        import re
        pk = ROOT / "plaza_backend/consensus_w26"
        for f in ("places26.py", "interpret26.py", "pipeline26.py", "downstream26.py", "support26.py"):
            t = (pk / f).read_text(encoding="utf-8")
            self.assertFalse(re.search(r"^\s*(?:from|import)\b.*\b(?:paving26|trace26|cases26|evaluate\d+)\b", t, re.M), f)
            self.assertNotIn("api_ledger", t)


if __name__ == "__main__":
    unittest.main()
