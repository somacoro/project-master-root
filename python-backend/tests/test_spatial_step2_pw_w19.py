"""pw-dev-v19 の単体テスト（研究 API を使わない）。重い対話（候補生成・選択）は作業単位の確認で行い、ここでは部品だけを確かめる。

  python -m unittest tests.test_spatial_step2_pw_w19
"""
import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
BE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BE))
sys.path.insert(0, str(BE / "analysis"))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19_gen as GEN  # noqa: E402
import spatial_step2_pw_v19_sem as S  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w14.keys14 import state_key  # noqa: E402
from plaza_backend.consensus_w18 import evaluate18 as E18  # noqa: E402
from plaza_backend.consensus_w19 import apply19 as A19  # noqa: E402
from plaza_backend.consensus_w19 import evaluate19 as E19  # noqa: E402
from plaza_backend.consensus_w19 import records19 as RC19  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402

W = lambda **kw: S.mk(type="wish", **kw)  # noqa: E731
OP = lambda **kw: S.mk(type="op_request", persistence="this_turn", **kw)  # noqa: E731
q = S.q


def U(*rows):
    return [{"utterance_id": f"{p}-{i}", "person": p, "round": f"round{r}", "text": t} for i, (r, p, t) in enumerate(rows)]


class Stub:
    def __init__(self, t):
        self.t = t

    def value(self, state, item, scope=None):
        return None if state is None else self.t.get(state, {}).get((item, scope))


class TestInterpret19(unittest.TestCase):
    def conv(self, ev, text):
        return S.view19(S.convert19(ev, text, "P002"))

    def test_op_upper_bound_not_applied_as_lower(self):
        t = "今回は新しい木を2本までにしてほしいです。"
        v = self.conv([OP(span=t, item="planted_trees", direction="+", quantity=q(2, "本", "total"))], t)
        self.assertFalse([x for x in v if x["kind"] == "op_goal"])
        h = [x for x in v if x["kind"] == "held13"]
        self.assertEqual((h[0]["status19"], h[0]["item"], h[0]["has_utterance"], h[0]["stated19"]), ("unsupported", "planted_trees", True, True))

    def test_op_exact_non_dai_uses_exact_form(self):
        t = "今回は新しい木をちょうど2本にしてほしいです。"
        v = self.conv([OP(span=t, item="planted_trees", direction="+", quantity=q(2, "本", "total"))], t)
        g = [x for x in v if x["kind"] == "op_goal"][0]
        self.assertEqual((g["q_mode"], g["q_value"], g["q_direction"], g["form19"], g["valid"]), ("total", 2, "maintain", "exact_total", "this_turn"))

    def test_per_scope_keeps_both_scopes(self):
        t = "東側にも西側にも新しい木を1本ずつほしいです。"
        v = self.conv([W(span=t, item="planted_trees", scope=S.lab("東", "西", logic="each"), direction="+", quantity=q(1, "本", "per_scope_each"))], t)
        self.assertEqual([(x["kind"], x["status19"], x["per_scope"]) for x in v], [("held13", "held", {"東": 1, "西": 1})])
        t = "東側にも西側にも屋根を1基ずつ置いてほしいです。"
        v = self.conv([OP(span=t, item="roof_count", scope=S.lab("東", "西", logic="each"), direction="+", quantity=q(1, "基", "per_scope_each"))], t)
        self.assertEqual([(x["kind"], x["q_mode"], x["per_scope"], x["valid"]) for x in v], [("op_goal", "per_scope_each", {"東": 1, "西": 1}, "this_turn")])

    def test_old_items_unsupported_keep_target(self):
        for t, ev in (("席は12席までにしてほしいです。", W(item="seats", quantity=q(12, "席", "total"))), ("ベンチは少なくとも3台はほしいです。", W(item="bench_count", direction="+", quantity=q(3, "台", "unknown"))),
                      ("今回はベンチを3台までにしてほしいです。", OP(item="bench_count", direction="+", quantity=q(3, "台", "total")))):
            ev["span"] = t
            v = self.conv([ev], t)
            self.assertEqual([(x["kind"], x["status19"]) for x in v], [("held13", "unsupported")], t)
            self.assertTrue(v[0]["item"] in ("seats", "bench_count") and v[0]["has_span"])

    def test_bench_min_op_is_not_exact(self):
        t = "今回はベンチを少なくとも3台にしてほしいです。"
        v = self.conv([OP(span=t, item="bench_count", direction="+", quantity=q(3, "台", "total"))], t)
        g = [x for x in v if x["kind"] == "op_goal"][0]
        self.assertEqual((g["q_mode"], g["q_value"], g["form19"]), ("delta", 1, "min_total_as_delta"))          # 基準案のベンチは 2 台

    def test_upper_bound_with_minus_direction(self):
        t = "新しい木は4本までにしてほしいです。"
        v = self.conv([W(span=t, item="planted_trees", direction="-", quantity=q(4, "本", "total"))], t)
        self.assertEqual([(x["kind"], x["bound"], x["level"]) for x in v], [("max_level13", "max", 4)])

    def test_pipeline19_generated(self):
        self.assertTrue(GEN.check())


class TestRecords19(unittest.TestCase):
    def test_max_replaced_and_withdrawal_expires_stated_levels(self):
        st = RC19.RecordStore19(["Z"])
        ps = st.p["Z"]
        ps.lists.setdefault("max_levels13", []).append({"status": "active", "target": {"item": "planted_trees", "scope": None}, "level": {"value": 2}, "utterance_id": "Z-1"})
        ps.lists.setdefault("levels", []).append({"status": "active", "target": {"item": "planted_trees", "scope": None}, "level": {"value": 3, "source": "quantity"}, "utterance_id": "Z-1"})
        self.assertEqual(st.r19, {"max_replace19": True, "withdraw_stated_levels19": True})
        # 置換と撤回の規則の本体（_apply3 の中の状態の書き換え）を、上位の適用を通さずに確かめる
        ev = {"kind": "max_level13", "person": "Z", "target": {"item": "planted_trees", "scope": None}, "level": {"value": 3}, "utterance_id": "Z-2"}
        st._apply3(ev)
        self.assertEqual([(e["status"], e["level"]["value"]) for e in ps.lists["max_levels13"]], [("superseded19", 2), ("active", 3)])


class TestApply19(unittest.TestCase):
    def test_layout_key_ignores_variants_only(self):
        a = {"objects": [{"id": "b1", "type": "bench", "x": 1.0, "z": 2.0}], "regions": [{"id": "R", "variant": "mid", "shape": {"type": "rect"}, "variants": {"mid": {}, "large": {}}}]}
        b = copy.deepcopy(a)
        b["regions"][0]["variants"]["extra"] = {}
        c = copy.deepcopy(a)
        c["objects"][0]["x"] = 1.5
        self.assertEqual(A19.layout_key19(a), A19.layout_key19(b))
        self.assertNotEqual(state_key(SW.State.from_json(a)), state_key(SW.State.from_json(b)))          # 内容の鍵（v14 の定義）は形の候補を含む
        self.assertNotEqual(A19.layout_key19(a), A19.layout_key19(c))
        self.assertEqual(A19.variants_sig19(b["regions"])["R"]["n"], 3)


class TestEvaluate19(unittest.TestCase):
    def test_relation_scope(self):
        f = E19.focus_public19(U((0, "X", "中央とつながるステージが一番ほしいです。")), "X", 0)
        self.assertEqual((f["item"], f["scope"], f["scope_v18"]), ("stage_center_link", None, "中央"))
        f = E19.focus_public19(U((0, "X", "北側に設置し中央とつながるステージが一番大事です。")), "X", 0)
        self.assertEqual((f["item"], f["scope"]), ("stage_center_link", "北"))
        f = E19.focus_public19(U((0, "X", "中央にステージを設置することが一番大事です。")), "X", 0)
        self.assertEqual((f["item"], f["scope"]), ("stage_count", "中央"))

    def test_progress_and_satisfied(self):
        fz = {"item": "planted_trees", "direction": "+", "level19": {"value": 3, "bound": "min"}, "sufficiency_stated19": None}
        self.assertEqual((E19.focus_kind19(1, fz), E19.change19(1, 2, fz, "improve")), ("improve", "improved"))
        self.assertEqual((E19.focus_kind19(3, fz), E19.change19(3, 4, fz, "satisfied_maintain")), ("satisfied_maintain", "maintained"))
        self.assertEqual(E19.change19(3, 2, fz, "satisfied_maintain"), "worsened")

    def test_opportunity_before_outcome(self):
        Pk, Sk = ("planted_trees", None), ("seats", None)
        Ms = Stub({"B0": {Pk: 0.0, Sk: 3.0}, "C_tree": {Pk: 1.0, Sk: 3.0}, "C_bench": {Pk: 0.0, Sk: 6.0}})
        conds = [{"id": "Y-c", "person": "Y", "item": "seats", "scope": None, "op": ">=", "threshold": 3}]
        fx = E19.focus_public19(U((0, "X", "新しい木が一番大事です。")), "X", 0)
        op = E19.opportunity19(Ms, conds, "B0", {"common_eval": ["C_bench", "B0"], "CS1": ["C_bench", "B0", "C_tree"]}, {"X": fx})
        sx = op["persons"]["X"]["sets"]
        self.assertEqual((sx["common_eval"]["has_opportunity"], sx["CS1"]["has_opportunity"], sx["CS1"]["n_joint"]), (False, True, 1))
        oc = E19.outcome19(Ms, conds, "B0", {"kind": "proposed", "state": "C_tree"}, op, "common_eval")
        px = oc["persons"]["X"]
        self.assertEqual((px["outcome"], px["improved_outside_opportunity"], oc["opportunity_signature"]), ("own_improved_others_kept", True, op["signature"]))
        d = E19.denominators19([(op, oc)], persons=["X"])
        self.assertEqual((d["with_opportunity"], d["improved_outside_opportunity"], d["no_opportunity"]), (0, 1, {"no_improving_candidate": 1}))
        s18 = E18.evaluate_step18(Ms, conds, "B0", {"kind": "proposed", "state": "C_tree"}, ["C_bench", "B0"], {"X": fx})
        self.assertEqual(E18.denominators18([s18], persons=["X"])["with_opportunity"], 1)                      # v18 は結果から機会ありに数える
        oc2 = E19.outcome19(Ms, conds, "B0", {"kind": "state_mismatch"}, op, "CS1")
        self.assertEqual((oc2["persons"]["X"]["outcome"], oc2["persons"]["X"]["counted"]), ("state_mismatch", False))


class TestRunner19(unittest.TestCase):
    def test_proposal_classes_and_policy(self):
        c = RN19.classify_proposal19
        self.assertEqual(c({"kind": "proposed", "state_key": "k2"}, "k1"), "proposed")
        self.assertEqual(c({"kind": "proposed", "state_key": "k1"}, "k1"), "no_change")
        self.assertEqual([c({"kind": k}) for k in ("invalid", "no_agreement", "no_valid_proposal", "method_not_applicable", "technical_failure", "selection_skipped")],
                         ["invalid_content", "no_agreement", "no_candidates", "method_not_applicable", "technical_failure", "implementation_error"])
        self.assertEqual(c({"kind": "apply_failed", "detail": {"apply_check": {"reason": "state_mismatch"}}}), "state_mismatch")
        self.assertTrue(all(RN19.POLICY19[k] == "continue_no_layout" for k in RN19.NO_LAYOUT_CLASSES))
        self.assertTrue(RN19.POLICY19["state_mismatch"].startswith("stop") and RN19.POLICY19["technical_failure"].startswith("stop"))
        self.assertFalse(any(w in RN19.public_notice19({"class19": k}) for k in RN19.NO_LAYOUT_CLASSES for w in RN19.RN18.METHOD_WORDS18))

    def test_final_body_is_single_source(self):
        body = RL13.persona_input("X", {"description": "模擬", "conditions_now": {"conditions": ["模擬の条件"]}, "figure_refs": ["private_image:X"]},
                                  {"scene": {"description": "広場"}, "utterances": [], "proposals": [], "current_proposal_id": "P000", "latest_attempt": None, "objects": {"objects": []}, "quantities_now": {},
                                   "image": {"label": "現在の配置図", "png_base64": "QUJD", "sha256": "abc", "image_id": "i"}, "turn": {"kind": "opening", "proposal_index": 0}})
        fr = RN19.build_request19("P", body)
        self.assertEqual((fr["n_images"], fr["request"]["messages"][0]["content"]), (2, RN19.PERSONA_PROMPT19))
        self.assertNotIn("QUJD", str(fr["request"]))
        self.assertEqual(fr["input_tokens_bound"], fr["text_bytes"] + 16 * 2 + 64 + 2 * RN19.IMAGE_TOKENS19)
        with tempfile.TemporaryDirectory() as d:
            T = RN19.Transport19(RL13.TempLedger(Path(d) / "l.jsonl"), {"X": ["模擬"], "Y": ["Y の秘密"]})
            wc, tok = T.worst_case("P", body)
            self.assertEqual((tok, wc), (fr["input_tokens_bound"], RN19.worst_case_usd19(fr)))
        self.assertFalse(any(w in RN19.PERSONA_PROMPT19 for w in RN19.RN18.METHOD_WORDS18))
        self.assertEqual(RN19.persona_output_class19({"utterance": None, "reaction": {"choice": "hold", "to": "P001"}}, "ok", 1), "reaction_only")
        self.assertEqual(RN19.persona_output_class19({"utterance": None, "reaction": None}, "ok", 1), "no_utterance")
        self.assertEqual(RN19.persona_output_class19(None, "technical_failure", 1), "technical_failure")

    def test_final_body_scan_blocks_other_private(self):
        body = RL13.iprime_input("中央に広い芝生がほしいです。Y の秘密", "X", "P000", {"available_items": []}, ["P000"], [])
        fr = RN19.build_request19("I", body)
        self.assertTrue(RN19.scan_final19(fr, [], "I")["ok"])
        fr2 = RN19.build_request19("I", RL13.iprime_input("x", "X", "P000", {"context": ["Y の秘密"]}, ["P000"], []))
        self.assertFalse(RN19.scan_final19(fr2, ["Y の秘密"], "I")["ok"])


if __name__ == "__main__":
    unittest.main()
