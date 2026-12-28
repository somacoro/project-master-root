"""pw-dev-v29 の受け側・記録・指示文・本人役の固定作例（無送信）。人工の発話だけ。"""
import json
import os
import sys
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import spatial_step2_pw_v21_env as EN  # noqa: E402
import spatial_step2_pw_v29_script as SC  # noqa: E402

from plaza_backend.consensus_w13.env13 import provider13  # noqa: E402,F401
from plaza_backend.consensus_w26 import interpret26 as I26  # noqa: E402
from plaza_backend.consensus_w28 import interpret28 as I28  # noqa: E402
from plaza_backend.consensus_w29 import criteria29 as CR  # noqa: E402
from plaza_backend.consensus_w29 import downstream29 as DS  # noqa: E402
from plaza_backend.consensus_w29 import iprime29 as IP  # noqa: E402
from plaza_backend.consensus_w29 import persona29 as P29  # noqa: E402

E, ev, LB, RL, Q = EN.env21("CS2"), SC.ev, SC.LB, SC.RL, SC.Q


def run(turns):
    """turns: [(人, 本文, 根拠)]。全て初期配置への発話として解釈・記録する。戻り値: (解釈の記録, 記録の書き出し)。"""
    by = {}
    for p, t, e in turns:
        by[p] = (t, e)
    us = [{"utterance_id": f"round0-{p}", "person": p, "round": 0, "text": by[p][0] if p in by else "特にありません。", "about": None} for p in ("X", "Y")]
    outs = {f"round0-{p}": json.dumps({"evidence": by[p][1] if p in by else []}, ensure_ascii=False) for p in ("X", "Y")}
    st = {"utterances": us, "proposals": []}
    rec = DS.run_downstream29(E, EN.KB.INT12, st, outs, upto=0, select=False, rules26=dict(I26.RULES26_ON), rules28=dict(I28.RULES28_ON), selection_rule="2", stage29="D3", lam29=.25)
    return rec


def events(rec, p):
    return [e["event"] for e in rec["event_log"]["events"] if e["person"] == p]


def got(t, evidence):
    rec = run([("Y", t, evidence)])
    return [(e["kind"], (e.get("target") or {}).get("item"), CR.skey((e.get("target") or {}).get("scope")), e.get("direction")) for e in events(rec, "Y")], rec, events(rec, "Y")


class Receiver(unittest.TestCase):
    def test_retain_part(self):
        k, rec, es = got("芝生は一部残しつつ、中央に舗装を広げてほしいです。", [ev("retain_part", "lawn_area", "芝生は一部残しつつ", None, None, "until_changed"), ev("wish", "surf_paved", "中央に舗装を広げてほしい", "+", LB("中央"))])
        self.assertIn(("retain_part29", "lawn_area", "site", None), k)
        self.assertFalse([x for x in k if x[1] == "lawn_area" and x[0] != "retain_part29"], k)                          # 維持・減少・許容・比較を作らない
        self.assertIn(("wish", "surf_paved", "geo:中央", "+"), k)

    def test_affirmation(self):
        k, _, _ = got("西側の木が増えたのはいいですね。", [ev("affirmation", "planted_trees", "西側の木が増えたのはいいですね", None, LB("西"), "this_proposal")])
        self.assertEqual([x[0] for x in k], ["affirm29"])

    def test_area_total_delta_upper_zero(self):
        for text, it, want in (
            ("中央の舗装は300㎡にしてほしいです。", ev("wish", "surf_paved", "中央の舗装は300㎡にしてほしい", "+", LB("中央"), "persistent", Q(300, "㎡")), [("level_goal", 300.0)]),
            ("芝生は200㎡以上は残したいです。", ev("retain_part", "lawn_area", "芝生は200㎡以上は残したい", None, None, "until_changed", Q(200, "㎡")), [("retain_part29", 200)]),
            ("芝生は400㎡までに減らしてほしいです。", ev("wish", "lawn_area", "芝生は400㎡までに減らしてほしい", "-", None, "persistent", Q(400, "㎡")), [("max_level13", 400.0)]),
            ("芝生は0㎡にしてほしいです。", ev("wish", "lawn_area", "芝生は0㎡にしてほしい", "-", None, "persistent", Q(0, "㎡")), [("max_level13", 0.0)])):
            _, rec, es = got(text, [it])
            v = [(e["kind"], (e.get("level") or {}).get("value", (e.get("quantity29") or {}).get("value"))) for e in es if (e.get("target") or {}).get("item") in ("lawn_area", "surf_paved") and e["kind"] != "wish"]
            self.assertEqual(v, want, (text, [(e["kind"], e.get("rule")) for e in es]))

    def test_area_operation(self):
        _, _, es = got("今回は芝生を100㎡増やしてください。", [ev("op_request", "lawn_area", "今回は芝生を100㎡増やしてください", "+", None, "this_turn", Q(100, "㎡", "delta"))])
        g = [e for e in es if e["kind"] == "op_goal"]
        self.assertEqual((len(g), g[0]["quantity"]["value"], g[0]["quantity"]["mode"], g[0]["valid"]["scope"]), (1, 100, "delta", "this_turn"))
        self.assertFalse([e for e in es if e["kind"] in ("wish", "level_goal")])

    def test_area_bad_quantity(self):
        for it in (ev("wish", "surf_paved", "舗装を広くしてほしい", "+", None, "persistent", Q(300, "㎡")), ev("wish", "surf_paved", "舗装を広くしてほしい", "+", None, "persistent", Q(3, "台")), ev("wish", "surf_paved", "舗装を広くしてほしい", "+", None, "persistent", Q(0, "㎡"))):
            _, rec, es = got("舗装を広くしてほしいです。", [it])
            self.assertFalse([e for e in es if e["kind"] in ("level_goal", "max_level13", "op_goal")], it["quantity"])

    def test_multi_place_logic(self):
        k, _, _ = got("東側と西側に席がほしいです。", [ev("wish", "seats", "東側と西側に席がほしい", "+", LB("東", "西"))])
        self.assertEqual({x[2] for x in k if x[0] == "wish"}, {"geo:東", "geo:西"})
        k, _, _ = got("東側か西側のどちらかに席がほしいです。", [ev("wish", "seats", "東側か西側のどちらかに席がほしい", "+", LB("東", "西", logic="either"))])
        self.assertNotEqual({x[2] for x in k if x[0] == "wish"}, {"geo:東", "geo:西"})

    def test_place_op(self):
        k, _, es = got("トイレ周りに舗装を入れてください。", [ev("op_request", "surf_paved", "トイレ周りに舗装を入れてください", "+", RL("トイレ周り"), "this_turn")])
        self.assertEqual([(x[0], x[2]) for x in k if x[1] == "surf_paved"], [("op_goal", "geo:トイレ周辺")])

    def test_span_must_be_in_text(self):
        k, _, _ = got("芝生が好きです。", [ev("retain_part", "lawn_area", "芝生を一部残して", None, None, "until_changed")])
        self.assertFalse([x for x in k if x[0] == "retain_part29"])

    def test_tolerance_and_maintain_stay_separate(self):
        k, _, _ = got("芝生は減ってもいいです。", [ev("tolerance", "lawn_area", "芝生は減ってもいい", "-", None, "until_changed")])
        self.assertEqual([x[0] for x in k], ["tolerance"])
        k, _, _ = got("芝生はこのまま残したいです。", [ev("wish", "lawn_area", "芝生はこのまま残したい", "maintain")])
        self.assertIn("wish", [x[0] for x in k])


class Prompts(unittest.TestCase):
    def test_vocab_matches_receiver(self):
        v = {r["key"]: r for r in IP.vocab29(E["vocab15"])["available_items"]}
        old = {r["key"]: r for r in E["vocab15"]["available_items"]}
        self.assertTrue(all(v[k]["unit"] == "㎡" and v[k]["quantity"] is True for k in ("lawn_area", "surf_paved", "event_area")))
        self.assertTrue(all(v[k] == old[k] for k in old if k not in ("lawn_area", "surf_paved", "event_area")))
        self.assertFalse(old["lawn_area"]["quantity"])                                      # 元の語彙は変えない

    def test_prompt_edits_once(self):
        for w in ("retain_part=", "affirmation=", "㎡"):
            self.assertIn(w, IP.SYSTEM_PROMPT29)
        self.assertNotIn("priority_order", IP.SYSTEM_PROMPT29)
        self.assertEqual(P29.PERSONA_PROMPT29.count("priority_order"), 1)

    def test_private_order_only_statements(self):
        base = {"heading": "h", "description": [], "conditions_now": {}, "figure_legend": [], "figure_sha256": "x"}
        x = P29.private29(base, ["一つ目の希望の文", "二つ目の希望の文"])
        self.assertEqual(x["priority_order"], ["一つ目の希望の文", "二つ目の希望の文"])
        self.assertNotIn("priority_order", base)
        with self.assertRaises(ValueError):
            P29.private29(base, ["a", "b", "c"])


class NoLayout(unittest.TestCase):
    def test_reasons_are_no_layout_attempts(self):
        """案を出さない理由が、実行側で内部例外にならず、配置のない試行として続く。"""
        from plaza_backend.consensus_w19.runner19 import NO_LAYOUT_CLASSES
        from plaza_backend.consensus_w20.runner20 import classify_proposal20
        from plaza_backend.consensus_w29.support29 import NO_LAYOUT29, kind_of29
        for r in NO_LAYOUT29:
            self.assertIn(classify_proposal20({"kind": kind_of29(r)}), NO_LAYOUT_CLASSES)
        for r in ("apply_failed", "unknown", "method_not_applicable", "state_mismatch"):
            self.assertEqual(kind_of29(r), r)


if __name__ == "__main__":
    unittest.main()
