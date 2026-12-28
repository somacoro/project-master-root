"""pw-dev-v29 の固定作例（無送信）。満足度の式・維持と許容・部分維持・必須・今回の操作・再要求の補正・選択の鍵。"""
import json
import os
import unittest

os.environ.setdefault("PLAZA_API_DISABLED", "1")
import numpy as np  # noqa: E402

from plaza_backend.consensus_w13.weights13 import posterior13  # noqa: E402,F401
from plaza_backend.consensus_w29 import criteria29 as CR  # noqa: E402
from plaza_backend.consensus_w29 import rerequest29 as RR  # noqa: E402
from plaza_backend.consensus_w29 import satisfaction29 as SA  # noqa: E402
from plaza_backend.consensus_w29 import select29 as SL  # noqa: E402
from plaza_backend.consensus_w29 import weights29 as W  # noqa: E402

G = lambda lab: {"kind": "geographic", "label": lab}  # noqa: E731
LAWN = {"kind": "use_region", "region_ids": ["R_lawn_c"], "label": "中央"}
WS = {"grid_step": 0.1, "luce_beta": 1.0, "hypothesis_space": "grid", "prior": "uniform"}
HS = {"lawn_area": 729.0, "surf_paved": 1621.75, "event_area": 1621.75, "seats": 30.0, "rest_seats": 69.0, "table_count": 3.0, "route_center_through": 1.0}


def ev(kind, uid, item, scope=None, d=None, span="", base="P000", **kw):
    e = {"kind": kind, "person": "Y", "utterance_id": uid, "base_proposal_id": base, "target": {"item": item, "scope": scope}, "direction": d, "span": span, "ev_id": f"{uid}:{kind}:{item}:{CR.skey(scope)}:{kw.pop('n', 0)}"}
    e.update(kw)
    return e


def level(uid, item, scope, v, source="quantity", span="", base="P000", **kw):
    return ev("level_goal", uid, item, scope, None, span, base, level={"bound": "min", "value": v, "source": source, "unit": "台"}, **kw)


def build(evs, base_id="P003", vals=None, texts=None):
    vals = vals or {}
    return CR.build29("Y", evs, base_id, lambda p, i, s: vals.get((p, i, CR.skey(s)), vals.get((i, CR.skey(s)))), texts=texts)


def one(b, item, sk="site"):
    x = [c for c in b["criteria"] if (c["item"], c["scope_key"]) == (item, sk)]
    return x[0] if len(x) == 1 else (None if not x else x)


class Src:
    """作例の候補の表。"""
    init_trees = 29

    def __init__(self, cols, base):
        self.c, self.b, self.n, self.crits = {k: np.array(v, dtype=float) for k, v in cols.items()}, base, len(next(iter(cols.values()))), {}

    def col(self, i, s):
        return self.c.get((i, CR.skey(s)))

    def base(self, i, s):
        return self.b.get((i, CR.skey(s)))

    def H(self, i):
        return HS.get(i)

    def meaning(self, c):
        return None

    def met(self, e):
        return self.c.get(("met", e))

    def increased(self, item, person):
        from plaza_backend.consensus_w29.live29 import LiveSrc
        return LiveSrc.increased(self, item, person)


def crit(p, item, typ, scope=None, **kw):
    return dict({"person": p, "parent": CR.parent_of(item), "item": item, "scope": scope, "scope_key": CR.skey(scope), "type": typ, "q": None, "a": None, "ev_id": "e", "utterance_id": "u", "utterance_ids": ["u"], "span": ""}, **kw)


def run(src, crits, stage="D2", hards=(), r=None, comps=None, named=None, geom=None, lam=None):
    persons = sorted(crits)
    src.crits = crits
    n = src.n
    return SL.score29(persons, crits, list(hards), comps or {}, r or {}, src, stage, np.zeros(n) if geom is None else np.array(geom), np.arange(n) * 0 + 1, np.arange(n), named_unmet=named, wset=WS, lam=lam)


class Satisfaction(unittest.TestCase):
    def test_rise(self):
        np.testing.assert_allclose(SA.rise([3, 4, 5, 6], 5), [0.6, 0.8, 1, 1])
        with self.assertRaises(ValueError):
            SA.rise([1], 0)

    def test_decrease_table(self):
        n = [2, 4, 5, 6, 8]
        np.testing.assert_allclose(SA.upper(n, 4, 8), [1, 1, .75, .5, 0])
        np.testing.assert_allclose(SA.exact(n, 4, 8), [.75, 1, .875, .75, .5])
        np.testing.assert_allclose(SA.less(n, 8), [.75, .5, .375, .25, 0])
        np.testing.assert_allclose(SA.upper(n, 8, 8), [1] * 5)
        np.testing.assert_allclose(SA.upper([0, 1, 3], 0, 3), [1, 2 / 3, 0])

    def test_unknown_or_zero_limit(self):
        self.assertIsNone(SA.upper([1], 1, None))
        self.assertIsNone(SA.exact([1], 1, None))
        self.assertIsNone(SA.exact([1], 9, 8))
        self.assertIsNone(SA.less([1], 0))
        self.assertIsNone(SA.after_decrease(3, 4))
        self.assertEqual(SA.after_decrease(6, 2), 4)

    def test_keep_and_remain(self):
        self.assertAlmostEqual(float(SA.keep(441, 727.5)), 441 / 727.5)
        np.testing.assert_allclose(SA.remain([0, 1, 400], 727.5), [0, 1, 1])
        self.assertIsNone(SA.keep(3, 0))
        self.assertIsNone(SA.remain(3, 0))

    def test_nan_is_kept(self):
        self.assertTrue(np.isnan(SA.linear([np.nan], 10))[0] and np.isnan(SA.upper([np.nan], 9, 8))[0] and np.isnan(SA.remain([np.nan], 1))[0])


class Criteria(unittest.TestCase):
    def test_retain_part_replaces_own_maintain_only(self):
        evs = [ev("wish", "round1-Y", "lawn_area", LAWN, "maintain", "このまま残して", "P001"), level("round1-Y", "lawn_area", LAWN, 727.5, "maintain_base_value", "このまま残して", "P001"),
               ev("retain_part29", "round2-Y", "lawn_area", LAWN, None, "芝生を一部残しつつ", "P002", base_value=727.5), ev("wish", "round2-Y", "surf_paved", G("中央"), "+", "舗装を中央に", "P002")]
        b = build(evs)
        self.assertEqual((one(b, "lawn_area", "use:R_lawn_c")["type"], one(b, "lawn_area", "use:R_lawn_c")["a"]), ("retain_part", 727.5))
        self.assertEqual(one(b, "surf_paved", "geo:中央")["type"], "increase")
        self.assertFalse(b["hards"])

    def test_retain_part_zero_base_is_held(self):
        b = build([ev("retain_part29", "round2-Y", "lawn_area", LAWN, None, "一部残しつつ", "P002", base_value=0.0)])
        self.assertEqual((b["criteria"], len(b["held"])), ([], 1))

    def test_affirmation_makes_nothing(self):
        b = build([ev("affirm29", "round2-Y", "planted_trees", G("西"), None, "木が増えたのはいいですね", "P002")])
        self.assertEqual((b["criteria"], [r["kind"] for r in b["recorded"]]), ([], ["affirmation"]))

    def test_tolerance_restores_earlier_wish(self):
        evs = [ev("wish", "round0-Y", "seats", None, "+", "席を増やして"), ev("wish", "round1-Y", "seats", None, "maintain", "席は保って", "P001"), level("round1-Y", "seats", None, 9, "maintain_base_value", "席は保って", "P001"),
               ev("tolerance", "round2-Y", "seats", None, "-", "席は減ってもいい", "P002", valid={"scope": "until_changed"})]
        self.assertEqual(one(build(evs), "seats")["type"], "increase")

    def test_tolerance_without_earlier_wish_waives_but_keeps_item(self):
        evs = [ev("wish", "round1-Y", "lawn_area", LAWN, "maintain", "残して", "P001"), level("round1-Y", "lawn_area", LAWN, 700, "maintain_base_value", "残して", "P001"), ev("tolerance", "round2-Y", "lawn_area", LAWN, "-", "減ってもいい", "P002", valid={"scope": "until_changed"})]
        self.assertEqual(one(build(evs), "lawn_area", "use:R_lawn_c")["type"], "waived")

    def test_tolerance_this_turn_expires_with_next_valid_proposal(self):
        evs = [ev("wish", "round1-Y", "lawn_area", LAWN, "maintain", "残して", "P001"), level("round1-Y", "lawn_area", LAWN, 700, "maintain_base_value", "残して", "P001"), ev("tolerance", "round2-Y", "lawn_area", LAWN, "-", "今回は減ってもいい", "P002", valid={"scope": "this_turn"})]
        c = one(build(evs, "P002"), "lawn_area", "use:R_lawn_c")                # 配置のない試行の後も基準案は P002 のまま
        self.assertTrue(c["type"] == "maintain" and c.get("relief_all"))
        c = one(build(evs, "P003"), "lawn_area", "use:R_lawn_c")
        self.assertTrue(c["type"] == "maintain" and not c.get("relief_all"))

    def test_tolerance_other_scope(self):
        evs = [ev("wish", "round1-Y", "lawn_area", None, "maintain", "芝生は残して", "P001"), level("round1-Y", "lawn_area", None, 700, "maintain_base_value", "芝生は残して", "P001"), ev("tolerance", "round2-Y", "lawn_area", LAWN, "-", "中央は減ってもいい", "P002", valid={"scope": "until_changed"})]
        b = build(evs)
        self.assertEqual(one(b, "lawn_area")["type"], "maintain")
        self.assertIn("tolerance_other_scope_not_relaxed", [r["kind"] for r in b["recorded"]])

    def test_goal_and_operation_are_separate(self):
        """現在 3 台、継続 8 台、今回は 2 台追加。"""
        evs = [level("round0-Y", "bench_count", None, 8, span="最終的に8台"), ev("op_goal", "round1-Y", "bench_count", None, "+", "今回は2台追加", "P001", goal_type="quantity", quantity={"value": 2, "unit": "台", "mode": "delta"}, usable=True)]
        b = build(evs, "P001")
        c = one(b, "bench_count")
        self.assertEqual((c["parent"], c["type"], c["q"]), ("seats", "target", 8.0))
        add, rec = CR.op_criteria29("Y", b, [evs[1]], lambda i, s: 3.0)
        self.assertEqual((add, rec[0]["use"], rec[0]["operation_target"], rec[0]["base_value"]), ([], "recorded_only", 5.0, 3.0))

    def test_operation_without_parent_is_this_turn_item(self):
        g = ev("op_goal", "round1-Y", "bench_count", None, "+", "2台追加", "P001", goal_type="quantity", quantity={"value": 2, "unit": "台", "mode": "delta"}, usable=True)
        add, rec = CR.op_criteria29("Y", build([], "P001"), [g], lambda i, s: 3.0)
        self.assertEqual((add[0]["type"], add[0]["q"], add[0]["this_turn"], rec[0]["use"]), ("op_target", 5.0, True, "this_turn_item"))

    def test_decrease_more_than_present_is_held(self):
        g = ev("op_goal", "round1-Y", "bench_count", None, "-", "5台減らして", "P001", goal_type="quantity", quantity={"value": 5, "unit": "台", "mode": "delta"}, usable=True)
        add, rec = CR.op_criteria29("Y", build([], "P001"), [g], lambda i, s: 3.0)
        self.assertEqual((add, rec[0]["use"]), ([], "held_contradiction"))

    def test_target_after_reached(self):
        evs = [level("round0-Y", "bench_count", None, 5, span="5台"), ev("wish", "round2-Y", "seats", None, "+", "さらに増やしたい", "P002")]
        self.assertEqual(one(build(evs, vals={("bench_count", "site"): 5.0}), "seats")["type"], "increase")
        c = one(build(evs, vals={("bench_count", "site"): 4.0}), "bench_count")
        self.assertEqual((c["type"], c["q"]), ("target", 5.0))

    def test_maintain_below_target_keeps_target(self):
        evs = [level("round0-Y", "bench_count", None, 8, span="8台"), level("round1-Y", "bench_count", None, 3, "maintain_base_value", "今のベンチは残して", "P001")]
        self.assertEqual((one(build(evs), "bench_count")["type"], one(build(evs), "bench_count")["q"]), ("target", 8.0))

    def test_exact_and_upper(self):
        up = ev("max_level13", "round0-Y", "bench_count", None, None, "ちょうど5台", level={"bound": "max", "value": 5})
        self.assertEqual(one(build([level("round0-Y", "bench_count", None, 5, span="ちょうど5台"), up]), "bench_count")["type"], "exact")
        self.assertEqual(one(build([up]), "bench_count")["type"], "max")

    def test_hard_words(self):
        def h(text, span):
            return build([level("round0-Y", "seats", None, 9, span=span)], texts={"round0-Y": text})["hards"]
        self.assertFalse(h("席は少なくとも9席ほしいです。", "席は少なくとも9席ほしいです"))
        self.assertTrue(h("席は最低でも9席は必要です。", "席は最低でも9席は必要です"))
        self.assertTrue(h("席は必ず9席にしてください。", "席は必ず9席にしてください"))
        self.assertFalse(h("必ずしも9席でなくていいです。", "9席でなくていいです"))
        b = build([ev("max_level13", "round0-Y", "planted_trees", None, None, "木は植えないでください", level={"bound": "max", "value": 0, "source": "negation_absence"})], texts={"round0-Y": "木は植えないでください。"})
        self.assertEqual((b["hards"][0]["bound"], b["hards"][0]["value"]), ("max", 0.0))
        b = build([ev("max_level13", "round0-Y", "planted_trees", None, None, "木はいらない", level={"bound": "max", "value": 0, "source": "negation_absence"})], texts={"round0-Y": "木はいらない。"})
        self.assertFalse(b["hards"])

    def test_withdrawal_removes_all_routes(self):
        evs = [ev("wish", "round0-Y", "seats", None, "+", "席は必ずほしい"), level("round1-Y", "bench_count", None, 5, span="5台"), ev("withdrawal", "round2-Y", "seats", None, None, "席の希望はなしで", "P002")]
        b = build(evs, texts={"round0-Y": "席は必ずほしい。"})
        self.assertEqual((b["criteria"], b["hards"]), ([], []))

    def test_unresolved_scope_is_held(self):
        b = build([ev("wish", "round0-Y", "rest_seats", {"kind": "unresolved", "label": "周辺の木陰", "reason": "label_not_defined"}, "+", "木陰に")])
        self.assertEqual((b["criteria"], len(b["held"])), ([], 1))

    def test_conditional_concession(self):
        evs = [ev("wish", "round1-Y", "lawn_area", LAWN, "maintain", "残して", "P001"), level("round1-Y", "lawn_area", LAWN, 700, "maintain_base_value", "残して", "P001"),
               {"kind": "conditional_concession", "person": "Y", "utterance_id": "round2-Y", "base_proposal_id": "P002", "ev_id": "c", "span": "舗装が増えるなら芝生は減ってもいい", "comparison": {"preferred": "surf_paved", "over": "lawn_area"}, "concession": {"decrease_of": "lawn_area"}, "valid": {"scope": "conditional"}}]
        c = one(build(evs), "lawn_area", "use:R_lawn_c")
        s = Src({("lawn_area", "use:R_lawn_c"): [700, 350, 350], ("surf_paved", "site"): [0, 0, 100]}, {("lawn_area", "use:R_lawn_c"): 700.0, ("surf_paved", "site"): 0.0})
        s.crits = {"Y": [c]}
        np.testing.assert_allclose(SL.satisfy(c, s, "D2")[0], [1, .5, 1])


class Weights(unittest.TestCase):
    def test_equal_four(self):
        b = {k: .25 for k in "abcd"}
        a = W.adjust(b, {"a": 1}, [], .25)
        self.assertAlmostEqual(a["w"]["a"], 5 / 17)
        self.assertAlmostEqual(a["w"]["b"], 4 / 17)
        self.assertEqual(W.adjust(b, {"a": 1}, [], 0)["w"], b)

    def test_all_adjusted_is_no_change(self):
        self.assertAlmostEqual(W.adjust({"a": .5, "b": .5}, {"a": 1, "b": 1}, [], .25)["w"]["a"], .5)

    def test_conflict_drops_only_the_reversing_one(self):
        b, c = {"a": .30, "b": .28, "c": .42}, [{"preferred": "a", "over": "b", "ev_id": "e1"}]
        x = W.adjust(b, {"b": 1, "c": 1}, c, .25)
        self.assertEqual((x["r_used"], [d["item"] for d in x["dropped"]]), ({"a": 0, "b": 0, "c": 1}, ["b"]))
        self.assertGreater(x["w"]["a"], x["w"]["b"])

    def test_original_conflict_is_marked(self):
        x = W.adjust({"a": .4, "b": .6}, {"b": 1}, [{"preferred": "a", "over": "b", "ev_id": "e1"}], .25)
        self.assertEqual((x["original_conflict"][0]["kind"], x["r_used"]["b"]), ("contradicted_before_adjustment", 1))

    def test_k10_k11(self):
        self.assertEqual(W.base_weights([str(i) for i in range(10)], [], WS)["status"], "single_hypothesis")
        self.assertEqual(W.base_weights([str(i) for i in range(11)], [], WS)["status"], "no_hypothesis")

    def test_comparison_recomputed_from_scratch(self):
        c = [{"ev_id": "e", "preferred": "a", "over": "b"}]
        x, y = W.base_weights(["a", "b", "c"], c, WS)["b"], W.base_weights(["a", "b", "c"], c, WS)["b"]
        self.assertEqual(x, y)
        self.assertGreater(x["a"], x["b"])


class Rerequest(unittest.TestCase):
    S = G("中央")

    def opps(self, pid="P001", base=0.0, chosen=0.0, best=700.0, state="ok", **kw):
        o = {"person": "Y", "parent": "surf_paved", "item": "surf_paved", "scope_key": "geo:中央", "type": "increase", "q": None, "base": base, "chosen": chosen, "best": best, "n_better": 1, "state": state}
        o.update(kw)
        return {pid: {"Y|surf_paved|geo:中央": o}}

    def j(self, evs, opps, base_id="P001", v=0.0, texts=None):
        return RR.judge("Y", build(evs, base_id), opps, base_id, lambda i, s: v, texts)

    def w(self, rd, base, span="中央に舗装を"):
        return ev("wish", f"round{rd}-Y", "surf_paved", self.S, "+", span, base)

    def test_positive(self):
        x = self.j([self.w(0, "P000"), self.w(1, "P001")], self.opps())
        self.assertEqual((x["r"], x["evidence"][0]["unresolved"]), ({"surf_paved": 1}, "still_zero"))

    def test_first_statement_does_not_count(self):
        self.assertEqual(self.j([self.w(1, "P001")], {"P001": {}})["rejected"][0]["reason"], "first_time")
        self.assertEqual(self.j([self.w(0, "P000")], {}, "P000")["r"], {"surf_paved": 0})

    def test_not_counted_cases(self):
        two = [self.w(0, "P000"), self.w(1, "P001")]
        for kw, why in (({"best": 0.0}, "at_best_in_set"), ({"state": "unmeasurable"}, "unmeasurable"), ({"state": "no_candidate"}, "no_candidate_or_failed"), ({"chosen": 300.0}, "partial_improvement_undetermined"), ({"type": "target", "q": 200.0, "chosen": 200.0}, "achieved")):
            x = self.j(two, self.opps(**kw))
            self.assertEqual((x["r"]["surf_paved"], x["rejected"][0]["reason"]), (0, why))
        self.assertEqual(self.j(two, {})["rejected"][0]["reason"], "not_effective_proposal")

    def test_partial_with_shortage_word(self):
        x = self.j([self.w(0, "P000"), self.w(1, "P001")], self.opps(chosen=300.0), texts={"round1-Y": "舗装がまだ足りないので、中央に舗装を"})
        self.assertEqual(x["evidence"][0]["unresolved"], "shortage_stated")

    def test_not_increased(self):
        self.assertEqual(self.j([self.w(0, "P000"), self.w(1, "P001")], self.opps(base=300.0, chosen=300.0))["evidence"][0]["unresolved"], "not_increased")

    def test_other_place_and_duplicates(self):
        other = ev("wish", "round1-Y", "surf_paved", G("南"), "+", "南に舗装を", "P001")
        self.assertEqual(self.j([self.w(0, "P000"), other], self.opps())["r"], {"surf_paved": 0})
        dup = [self.w(0, "P000"), self.w(1, "P001"), dict(self.w(1, "P001", "舗装をお願いします"), ev_id="dup")]
        x = self.j(dup, self.opps())
        self.assertEqual((len(x["evidence"]), x["r"]["surf_paved"], x["rejected"][0]["reason"]), (1, 1, "same_proposal_duplicate"))
        self.assertEqual(json.dumps(x, default=str), json.dumps(self.j(dup, self.opps()), default=str))        # 読み直しても増えない

    def test_two_proposals_still_one(self):
        o = dict(self.opps("P001"), **self.opps("P002"))
        x = self.j([self.w(0, "P000"), self.w(1, "P001"), self.w(2, "P002")], o, "P002")
        self.assertEqual((len(x["evidence"]), x["r"]["surf_paved"]), (2, 1))

    def test_lapse(self):
        base = [self.w(0, "P000"), self.w(1, "P001")]
        for e, why in ((ev("affirm29", "round2-Y", "surf_paved", self.S, None, "いいですね", "P002"), "later_affirm"), (ev("withdrawal", "round2-Y", "surf_paved", self.S, None, "なしで", "P002"), "later_withdraw")):
            x = self.j(base + [e], self.opps(), "P002")
            self.assertTrue(not x["evidence"] and x["lapsed"][0]["lapsed"].startswith(why), x)
        q = [level("round0-Y", "table_count", None, 2, span="2台"), level("round1-Y", "table_count", None, 2, span="2台", base="P001", n=1)]
        o = {"P001": {"Y|table_count|site": {"parent": "table_count", "item": "table_count", "scope_key": "site", "type": "target", "q": 2.0, "base": 0.0, "chosen": 1.0, "best": 3.0, "n_better": 3, "state": "ok"}}}
        self.assertEqual(RR.judge("Y", build(q, "P001"), o, "P001", lambda i, s: 1.0)["r"]["table_count"], 1)
        self.assertEqual(RR.judge("Y", build(q, "P002"), o, "P002", lambda i, s: 2.0)["lapsed"][0]["lapsed"], "achieved")

    def test_op_only_expires(self):
        g = ev("op_goal", "round1-Y", "surf_paved", self.S, "+", "舗装を入れて", "P001", goal_type="direction", usable=True)
        self.assertEqual(self.j([self.w(0, "P000"), g], self.opps(), "P001")["r"]["surf_paved"], 1)
        self.assertEqual(self.j([self.w(0, "P000"), g], self.opps(), "P002")["lapsed"][0]["lapsed"], "op_expired")

    def test_comparison_clause_is_not_reused(self):
        c = {"kind": "importance_comparison", "person": "Y", "utterance_id": "round1-Y", "base_proposal_id": "P001", "ev_id": "cmp", "span": "中央に舗装を", "comparison": {"preferred": "surf_paved", "over": "seats"}}
        self.assertEqual(self.j([self.w(0, "P000"), self.w(1, "P001"), c], self.opps())["rejected"][0]["reason"], "used_in_comparison")


class Selection(unittest.TestCase):
    def two(self):
        """X: 芝生の維持（727.5）、Y: 中央の舗装と、芝生の一部残存。候補: 0 そのまま／1 半分を舗装／2 全部を舗装。"""
        s = Src({("lawn_area", "use:R_lawn_c"): [727.5, 441, 0], ("surf_paved", "geo:中央"): [0, 280, 726.25]}, {("lawn_area", "use:R_lawn_c"): 727.5, ("surf_paved", "geo:中央"): 0.0})
        return s, {"X": [crit("X", "lawn_area", "maintain", LAWN, a=727.5)], "Y": [crit("Y", "surf_paved", "increase", G("中央")), crit("Y", "lawn_area", "retain_part", LAWN, a=727.5)]}

    def test_maintain_is_utility_not_filter(self):
        s, c = self.two()
        x = run(s, c)
        np.testing.assert_allclose(x["per"]["X"]["U"], [1, round(441 / 727.5, 9), 0])
        self.assertEqual(x["status"], "ok")
        self.assertTrue((x["hard_unmet"] == 0).all() and (x["named_unmet"] == 0).all())

    def test_same_items_in_all_stages(self):
        s, c = self.two()
        a, b, d = (run(s, c, st, r={"Y": {"surf_paved": 1}}) for st in ("D1", "D2", "D3"))
        self.assertEqual(sorted(a["per"]["Y"]["s"]), sorted(b["per"]["Y"]["s"]))
        np.testing.assert_array_equal(b["per"]["Y"]["s"]["surf_paved"], d["per"]["Y"]["s"]["surf_paved"])
        self.assertAlmostEqual(d["per"]["Y"]["weights"]["w"]["surf_paved"], 1.25 / 2.25)
        self.assertAlmostEqual(b["per"]["Y"]["weights"]["w"]["surf_paved"], .5)

    def test_hard_limits_the_set(self):
        s, c = self.two()
        h = {"person": "Y", "item": "surf_paved", "scope": G("中央"), "scope_key": "geo:中央", "bound": "min", "value": 200.0}
        x = run(s, c, hards=[h])
        self.assertIn(x["chosen"], (1, 2))
        self.assertEqual(x["hard_unmet"].tolist(), [1, 0, 0])

    def test_hard_conflict_and_unmeasurable(self):
        s, c = self.two()
        h = [{"person": "Y", "item": "surf_paved", "scope": G("中央"), "scope_key": "geo:中央", "bound": "min", "value": 700.0}, {"person": "X", "item": "lawn_area", "scope": LAWN, "scope_key": "use:R_lawn_c", "bound": "min", "value": 727.5}]
        x = run(s, c, hards=h)
        self.assertEqual((x["status"], x["chosen"], x["compromise_estimate"]["n_unmet"]), ("hard_not_satisfiable_in_set", None, 1))
        x = run(s, c, hards=[{"person": "Y", "item": "stage_count", "scope": None, "scope_key": "site", "bound": "min", "value": 1.0}])
        self.assertEqual((x["status"], x["chosen"]), ("hard_unmeasurable", None))
        self.assertEqual(run(s, c, geom=[1, 1, 1])["status"], "no_valid_candidate")

    def test_named_operation_before_utility(self):
        s, c = self.two()
        self.assertEqual(run(s, c, named=[1, 1, 0])["chosen"], 2)

    def test_unmeasurable_item_leaves_all_candidates(self):
        s, c = self.two()
        s.c[("table_count", "site")] = np.array([1, np.nan, 2.0])
        c["Y"].append(crit("Y", "table_count", "increase"))
        x = run(s, c)
        self.assertEqual((x["per"]["Y"]["weights"]["K"], x["held"][0]["item"]), (2, "table_count"))

    def test_target_over_physical_limit_is_not_rewritten(self):
        s = Src({("table_count", "site"): [0, 3]}, {("table_count", "site"): 0.0})
        a, name, flag = SL.satisfy(crit("Y", "table_count", "target", q=5.0), s, "D2")
        np.testing.assert_allclose(a, [0, .6])
        self.assertIn("超える", flag)

    def test_area_upper_without_limit_is_held(self):
        s = Src({("event_area", "geo:東"): [500, 600]}, {("event_area", "geo:東"): 596.25})
        self.assertIsNone(SL.satisfy(crit("Y", "event_area", "max", G("東"), q=550.0), s, "D2")[0])
        a, name, _ = SL.satisfy(crit("Y", "event_area", "less", G("東")), s, "D2")
        self.assertEqual(name, "1-n/H")

    def test_reasons(self):
        s, c = self.two()
        x = run(s, c, named=[0, 1, 0])
        self.assertEqual(SL.why_below(x, 1, 0, np.zeros(3), np.ones(3), np.arange(3)), "named_op")


if __name__ == "__main__":
    unittest.main()
