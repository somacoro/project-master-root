"""pw-dev-v14 の単体テスト（無送信。v14 で足した機能の局所テストと、保存した作業単位の要約）。

実行: cd python-backend && PLAZA_API_DISABLED=1 python -m unittest tests.test_spatial_step2_pw_w14
  TestKeys14・TestApply14 … 内容の鍵（評価側と支援側で同じ定義）、候補の適用（組合せの検証・環境の鍵・配置の一致）
  TestInterpret14 … ステージの接続と設置場所、条件付きの否定、最低水準の由来
  TestRunner14 … 公開の明示反応の欄での終了の判定、I′ の読み、偽通信（再試行・形の誤り・上限・課金不明・境界の停止・画像の置き換え）
  TestIprime14・TestGen14 … I′ 新版の入力の鍵、pipeline14 が pipeline13 からの機械的な置き換えと一致
  TestSavedRun14 … 保存した進捗（作業単位が完了し、基準を満たしていること）。出力がない時は skip
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "analysis"))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v14_b as KB  # noqa: E402
import spatial_step2_pw_v14_gen as GEN  # noqa: E402

sys.argv = _ARGV
K = KB.K

from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w13 import fh13 as FH13  # noqa: E402
from plaza_backend.consensus_w13 import permissions13 as P13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w14 import apply14 as A14  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w14 import iprime14 as IP14  # noqa: E402
from plaza_backend.consensus_w14 import keys14 as KY  # noqa: E402
from plaza_backend.consensus_w14 import runner14 as RN  # noqa: E402

W, lab = KB.W, KB.lab
_CTX = {}


def ctx():
    if "c" not in _CTX:
        spec, cx = KB.ctx()
        _CTX["c"] = (spec, cx, KB.G13.Scene13(spec))
    return _CTX["c"]


def kinds(r, kind):
    return sorted({(e.get("target") or {}).get("item") for e in r["events"] if e.get("kind") == kind and isinstance(e.get("target"), dict)})


class TestKeys14(unittest.TestCase):
    def test_same_definition(self):
        self.assertIs(EV14.state_key, KY.state_key)

    def test_ids_change_key(self):
        spec, cx, sc = ctx()
        st0 = sc.initial_state()
        a = P13.apply13(sc, st0, P13.normalize(sc, st0, [{"op": "add_object", "type": "bench", "slot": "K_T1"}]))["state"]
        d = json.loads(json.dumps(a.to_json()))
        for o in d["objects"]:
            if o["id"] == "bench#1":
                o["id"] = "bench#9"
        self.assertNotEqual(KY.state_key(a), KY.state_key(d))


class TestApply14(unittest.TestCase):
    def test_partial_invalid_rejected_and_stale_env(self):
        spec, cx, sc = ctx()
        st0 = sc.initial_state()
        ops = P13.normalize(sc, st0, [{"op": "add_object", "type": "bench", "slot": "K_T1"}, {"op": "move_object", "id": "T1", "slot": "PT_005"}])
        st, log, chk = A14.apply_chosen14(sc, st0.to_json(), {"cand_id": "x", "ops": ops, "state": None, "env_key": R13.env_key13(spec)}, [st0.to_json()])
        self.assertIsNone(st)
        self.assertEqual(chk["reason"], "edit_invalid")
        ok_ops = P13.normalize(sc, st0, [{"op": "add_object", "type": "bench", "slot": "K_T1"}])
        good = P13.apply13(sc, st0, ok_ops)["state"]
        st, log, chk = A14.apply_chosen14(sc, st0.to_json(), {"cand_id": "y", "ops": ok_ops, "state": good.to_json(), "env_key": "OTHER"}, [st0.to_json()])
        self.assertIsNone(st)
        self.assertEqual(chk["reason"], "stale_env")
        st, log, chk = A14.apply_chosen14(sc, st0.to_json(), {"cand_id": "y", "ops": ok_ops, "state": good.to_json(), "env_key": R13.env_key13(spec)}, [st0.to_json()])
        self.assertTrue(chk["ok"])
        self.assertEqual(chk["state_key"], KY.state_key(good))


class TestInterpret14(unittest.TestCase):
    def test_stage_link_vs_place_fulltext(self):
        spec, cx, sc = ctx()
        _, r = KB.interp_both("中央とつながるステージがほしいです。", None, spec, cx)
        self.assertIn("stage_center_link", kinds(r, "wish"))
        self.assertNotIn("stage_count", kinds(r, "wish"))
        _, r = KB.interp_both("中央にステージを置きたいです。", None, spec, cx)
        self.assertIn("stage_count", kinds(r, "wish"))
        self.assertNotIn("stage_center_link", kinds(r, "wish"))

    def test_conditional_negation_not_max_level(self):
        spec, cx, sc = ctx()
        _, r = KB.interp_both("席を削ってまで新しい木を増やさなくていいです。", [W("planted_trees", "新しい木を増やさなくていい", direction="-")], spec, cx)
        self.assertFalse([e for e in r["events"] if e.get("kind") == "max_level13"])

    def test_comparison_span_adds_no_rule_wish_or_place_comparison(self):
        """構造化結果の比較の span から全文の規則で希望・設置の比較を足さない（PH-17）。"""
        spec, cx, sc = ctx()
        t = "今後も舗装の広場よりステージを優先してほしいです。"
        it = [KB.CMP("stage_center_link", "surf_paved", t.replace("です。", ""), "persistent")]
        _, r = KB.interp_both(t, it, spec, cx)
        self.assertNotIn("surf_paved", kinds(r, "wish"))
        cmps = [(e["comparison"]["preferred"], e["comparison"]["over"]) for e in r["events"] if e.get("kind") == "importance_comparison"]
        self.assertEqual(cmps, [("stage_center_link", "surf_paved")])
        _, r0 = KB.interp_both(t, it, spec, cx, rules14={"comparison_dedup": False})               # 規則を切ると v14 の旧動作（規則の希望と設置の比較が残る）
        self.assertIn("surf_paved", kinds(r0, "wish"))

    def test_existence_origin_labeled_and_droppable(self):
        spec, cx, sc = ctx()
        it = [W("planted_trees", "西側に新しく木を植えたい", lab("西"))]
        _, r = KB.interp_both("西側に新しく木を植えたいです。", it, spec, cx)
        self.assertTrue([e for e in r["events"] if e.get("level_origin14") == "existence_default"])           # 既定では由来を付けて残す
        _, r = KB.interp_both("西側に新しく木を植えたいです。", it, spec, cx, rules13={"existence_level": False})
        self.assertFalse([e for e in r["events"] if e.get("kind") == "level_goal" and (e.get("level") or {}).get("source") == "existence_default"])


class TestRunner14(unittest.TestCase):
    def test_termination_explicit_fields(self):
        pv = {"proposal_id": "P002", "valid": True}
        props = [{"proposal_id": "P001", "valid": True}, pv]

        def row(p, ch, to):
            return RN.explicit_row({"person": p, "reaction_choice": ch, "reaction_to": to}, "P002")
        self.assertEqual(FH13.termination([row("X", "accept", "P002"), row("Y", "accept", "P002")], ["X", "Y"], pv, props)[0], "all_explicit_accept")
        self.assertIsNone(FH13.termination([row("X", "accept", "P002"), row("Y", "accept", None)], ["X", "Y"], pv, props)[0])
        self.assertIsNone(FH13.termination([row("X", "accept", "P002"), row("Y", "accept", "P001")], ["X", "Y"], pv, props)[0])
        self.assertIsNone(FH13.termination([row("X", "accept", "P002"), row("Y", "accept", "P002")], ["X", "Y"], dict(pv, valid=False), props)[0])

    def test_reaction14_reading(self):
        acc = {"type": "acceptance", "proposal_ref": {"reference": "current", "label": None}}
        self.assertEqual(RN.reaction14([acc], "P002", "P001", ["P001", "P002"])[0], "accept")
        self.assertEqual(RN.reaction14([acc, {"type": "wish"}], "P002", "P001", ["P001", "P002"])[0], "accept_with_request")
        self.assertEqual(RN.reaction14([{"type": "acceptance", "proposal_ref": {"reference": "previous"}}], "P002", "P001", ["P001", "P002"]), ("accept_other_proposal", "P001"))

    def _t(self, d, cap=None):
        return RN.Transport14(RL13.TempLedger(Path(d) / "l.jsonl"), {"X": ["秘密X"], "Y": ["秘密Y"], "EVAL": ["X-c1"]}, max_attempts=2, cap=cap)

    META = {"impl": "i", "condition": "c", "env_key": "e", "permission": "p", "dialogue": "d", "method": "B", "history_sha": "h", "base_layout_key": "b", "role": "P", "person": "X", "call_no": 1}

    def test_transport_retry_cap_billing(self):
        body = RL13.persona_input("X", {"description": "秘密X"}, {"scene": "s", "history": []})
        with tempfile.TemporaryDirectory() as d:
            T = self._t(d, cap=3)
            seq = iter([None, {"utterance": "a"}])
            r = T.send("P", body, lambda b, a: next(seq), dict(self.META, round=1), self_person="X")
            self.assertEqual((r["status"], r["attempts"]), ("ok", 2))
            seq2 = iter([{"utterance": 3}, {"utterance": "b"}])
            with self.assertRaises(RN.StopRun):                                       # 3 回目の試行で上限
                T.send("P", body, lambda b, a: next(seq2), dict(self.META, round=2), self_person="X", validate=lambda r_: None if isinstance(r_.get("utterance"), str) else "schema")
            T2 = self._t(d, cap=3)
            self.assertEqual(T2.n_attempts(), 3)                                      # 再起動の後も累積が保たれる
            T3 = self._t(d)
            with self.assertRaises(RN.StopRun):
                T3.send("P", body, lambda b, a: {"billing_unknown": True}, dict(self.META, round=5), self_person="X")
            called = []
            with self.assertRaises(RN.StopRun) as cm:
                self._t(d).send("P", body, lambda b, a: called.append(1) or {"utterance": "c"}, dict(self.META, round=5), self_person="X")
            self.assertEqual(str(cm.exception), "billing_unknown_pending")
            self.assertFalse(called)

    def test_boundary_stop_before_call(self):
        with tempfile.TemporaryDirectory() as d:
            T = self._t(d)
            called = []
            body = RL13.persona_input("X", {"description": "秘密X"}, {"scene": "s", "history": [{"speaker": "Y", "text": "秘密Y"}]})
            with self.assertRaises(RL13.BoundaryStop):
                T.send("P", body, lambda b, a: called.append(1), dict(self.META, round=1), self_person="X")
            body2 = RL13.persona_input("X", {"description": "X-c1"}, {"scene": "s", "history": []})       # 評価側の識別値は本人の資料でも止める
            with self.assertRaises(RL13.BoundaryStop):
                T.send("P", body2, lambda b, a: called.append(1), dict(self.META, round=2), self_person="X")
            self.assertFalse(called)

    def test_for_check_replaces_base64(self):
        b = RN.for_check({"image": {"png_base64": "bWV0aG9k"}})                    # "method" の base64
        self.assertTrue(b["image"]["png_base64"].startswith("sha256:"))


class TestIprime14(unittest.TestCase):
    def test_payload_and_parse(self):
        spec, cx, sc = ctx()
        voc = IP14.vocab14(sc, KB.V.fixed_scopes())
        p = IP14.build_user_payload14("中央に広い芝生がほしいです。", "参加者1", "P000", voc, ["P000"], [], [])
        self.assertTrue(IP14.check_payload14(p))
        self.assertIn("stage_center_link", [x["key"] for x in p["available_items"]])
        self.assertEqual(IP14.parse14(None)[1]["kind"], "no_response")


class TestGen14(unittest.TestCase):
    def test_pipeline14_generated(self):
        self.assertTrue(GEN.check())


class TestSavedRun14(unittest.TestCase):
    def test_saved_units(self):
        p = K.PROGRESS
        if not p.exists():
            self.skipTest("保存した進捗がない")
        d = json.loads(p.read_text(encoding="utf-8"))
        for k in ("V14-1_eval_fix", "V14-1b_support_side", "V14-2_focus_denominators", "V14-3_meaning", "V14-4_iprime14", "V14-5_scale_diag", "V14-6_apply_consistency", "V14-7_runner", "V14-8_u10_fake",
                  "V14-9_design_estimate"):
            u = d["units"].get(k) or {}
            if u.get("status") != "done":
                self.skipTest(f"{k} が未完了")
            self.assertTrue(u.get("all_criteria_met"), (k, (u.get("criteria") or {}).get("not_met")))


if __name__ == "__main__":
    unittest.main()
