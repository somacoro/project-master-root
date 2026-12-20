"""pw-dev-v13（後半）の単体テスト（無送信）。前半のテスト tests.test_spatial_step2_pw_w13 とは別に置く。

実行: cd python-backend && PLAZA_API_DISABLED=1 python -m unittest tests.test_spatial_step2_pw_w13h2
  TestWeights13    … 列挙の効率化が旧版の関数と同じ値（格子・事後分布・順位重み E）、仮説の数の上限
  TestInterpret13  … v13 の項目の比較・否定・十分性・未対応・C1b の保留
  TestFH13         … 最新有効案への全員の明示受容だけで終了、無効提案・旧案・条件付き・入力の境界
  TestRoles13      … 偽通信の境界違反で応答関数の前に停止、再利用の鍵
  TestPipeline13   … pipeline13 が pipeline12 からの置き換えだけで作られている、保存した要約の照合
"""
import copy
import json
import os
import random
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
import spatial_step2_pw_v6_r2 as R  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import weights as WW  # noqa: E402
from plaza_backend.consensus_w3.records3 import rank_weights  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import fh13 as FH13  # noqa: E402
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w13 import interpret13 as I13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w13 import weights13 as W13  # noqa: E402

RUN = HERE.parent.parent / "doc/research/spatial_consensus/step2_v2/pref_weights/v13/runs/pw-v13-20261220a"
_CX = {}


def ctx():
    if not _CX:
        spec, _ = R13.build_env13(R.env()["spec"], "E13_base")
        cfg = copy.deepcopy(R.env()["settings"])
        cfg.update(persons=["Z"])
        env = EN13.PublicEnv13(spec, cfg, name="E13_base")
        cx = env.context(None, cfg, [])
        _CX.update(spec=spec, cx=cx, bv=I13.BaseValues(spec, cx["X"].geo, {k: v["state"] for k, v in cx["props"].items()}))
    return _CX


def interp(text, items=None):
    c = ctx()
    utt = {"utterance_id": "u", "person": "Z", "text": text, "base_proposal_id": "P000"}
    return I13.interpret13({"evidence": items or []}, utt, c["cx"]["X"], c["cx"]["vocab"], c["cx"]["order"], rules=C12.profile("int12_base")["rules"], scene_spec=c["spec"], base_values=c["bv"])


def mk(**kw):
    it = copy.deepcopy(I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(kw)
    return it


class TestWeights13(unittest.TestCase):
    def test_grid_same_as_old(self):
        items = [f"i{k}" for k in range(9)]
        for K in range(1, 8):
            self.assertEqual(WW.grid_hypotheses(items[:K]), W13.grid_hypotheses_fast(items[:K]))
        self.assertEqual(len(W13.grid_hypotheses_fast([f"i{k}" for k in range(10)])), 1)
        self.assertEqual(W13.grid_hypotheses_fast([f"i{k}" for k in range(11)]), [])
        self.assertEqual(W13.posterior13([f"i{k}" for k in range(11)], [], WW.DEFAULTS)["status"], "no_hypothesis")

    def test_rank_same_as_old(self):
        random.seed(5)
        items = [f"i{k}" for k in range(7)]
        for K in range(1, 7):
            for _ in range(10):
                rel = [dict(zip(("preferred", "over"), random.sample(items[:K], 2))) for _ in range(random.randint(0, 3))] if K > 1 else []
                self.assertEqual(rank_weights(items[:K], rel), W13.rank_weights_fast(items[:K], rel))

    def test_posterior_same(self):
        comps = [{"ev_id": "c", "preferred": "a", "over": "b"}]
        for its in (["a", "b"], ["a", "b", "c"], ["a", "b", "c", "d", "e"]):
            self.assertEqual(WW.posterior(its, comps, WW.DEFAULTS)["expected"], W13.posterior13(its, comps, WW.DEFAULTS)["expected"])


class TestInterpret13(unittest.TestCase):
    def test_comparison_with_new_item_kept(self):
        r = interp("今後も席より屋根の下の席を優先してほしいです。", [mk(type="importance_comparison", span="今後も席より屋根の下の席を優先してほしい", comparison={"preferred": "covered_seats", "over": "seats", "form": "explicit"}, persistence="persistent")])
        c = [e for e in r["events"] if e.get("kind") == "importance_comparison"]
        self.assertEqual(len(c), 1)
        self.assertEqual(c[0]["comparison"], {"preferred": "covered_seats", "over": "seats"})
        self.assertNotEqual(I3.validate({"evidence": [mk(type="importance_comparison", span="x", comparison={"preferred": "covered_seats", "over": "seats", "form": "explicit"}, persistence="persistent")]}, "x", {})["rejected"], [])

    def test_negation_not_positive(self):
        for text in ("木は植えたくないです。", "木を植えたくないです。"):
            evs = interp(text)["events"]
            self.assertFalse(any(e.get("kind") == "wish" and e.get("direction") == "+" and (e.get("target") or {}).get("item") == "planted_trees" for e in evs), text)
            self.assertTrue(any(e.get("kind") == "max_level13" for e in evs), text)

    def test_unsupported_and_mapping(self):
        kinds = lambda t: [(e.get("kind"), (e.get("target") or {}).get("item"), e.get("reason")) for e in interp(t)["events"]]  # noqa: E731
        self.assertIn(("wish", "roof_count", None), kinds("屋根がほしいです。"))
        self.assertIn(("wish", "covered_seats", None), kinds("屋根の下で座りたいです。"))
        self.assertIn(("wish", "stage_center_link", None), kinds("ステージは中央の広場と一体で使いたいです。"))
        self.assertIn(("wish", "setup_units", None), kinds("東側にテントを置けるスペースを確保したいです。"))
        self.assertTrue(any(k[0] == "unsupported13" and k[2] == "type_not_registered" for k in kinds("テントを置きたいです。")))
        self.assertTrue(any(k[0] == "unsupported13" and k[2] == "measure_undefined" for k in kinds("裸足で歩ける広場にしたいです。")))
        self.assertIn(("sufficiency", "planted_trees", None), kinds("今の木の本数で十分です。"))

    def test_unavailable_type_not_weighted(self):
        spec, _ = R13.build_env13(R.env()["spec"], "E13_no_roof")
        self.assertEqual(I13.availability(spec, "covered_seats")[0], "type_unavailable_in_env")
        self.assertEqual(I13.availability(ctx()["spec"], "covered_seats")[0], "ok")

    def test_c1b_hold_blocks_fulltext_op_priority(self):
        r = interp("芝生を削ってまで席を増やさなくていいです。")
        self.assertTrue(any(e.get("kind") == "held_interpretation" for e in r["events"]))
        self.assertFalse(any(e.get("kind") == "op_priority" for e in r["events"]))


class TestFH13(unittest.TestCase):
    def setUp(self):
        spec, _ = R13.build_env13(R.env()["spec"], "E13_base")
        self.sc = G13.Scene13(spec)
        self.h0 = {"round": "round0", "utterances": [{"person": "X", "text": "席がほしい"}, {"person": "Y", "text": "芝生がほしい"}]}
        self.acc = {"round": "round1", "utterances": [{"person": "X", "text": "よい", "reaction": "accept"}, {"person": "Y", "text": "よい", "reaction": "accept"}]}

    def run_(self, rounds, table, **kw):
        f = lambda inp, a: table.get(inp["round"])  # noqa: E731
        return FH13.run_fh13(self.sc, rounds, f, ["X", "Y"], **kw)

    def test_invalid_then_accept_does_not_terminate(self):
        r = self.run_([self.h0, self.acc], {0: json.dumps({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "Z_99"}]}), 1: json.dumps({"status": "no_change", "ops": []})})
        self.assertIsNone(r["terminated"])
        self.assertFalse(r["proposals"][0]["valid"])

    def test_no_change_accept_terminates(self):
        r = self.run_([self.h0, self.acc], {0: json.dumps({"status": "no_change", "ops": []})})
        self.assertEqual((r["terminated"] or {}).get("proposal_id"), "P001")

    def test_conditional_and_old_accept(self):
        valid = json.dumps({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "VG_g3_1_185"}]})
        valid2 = json.dumps({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "VG_g1_2_190"}]})
        mid = {"round": "round1", "utterances": [{"person": "X", "text": "もっと"}, {"person": "Y", "text": "もっと"}]}
        old = {"round": "round2", "utterances": [{"person": "X", "text": "前の案", "reaction": "accept", "reaction_to": "P001"}, {"person": "Y", "text": "前の案", "reaction": "accept", "reaction_to": "P001"}]}
        cond = {"round": "round2", "utterances": [{"person": "X", "text": "よい", "reaction": "accept"}, {"person": "Y", "text": "条件つき", "reaction": "conditional_accept"}]}
        for last in (old, cond):
            r = self.run_([self.h0, mid, last], {0: valid, 1: valid2, 2: json.dumps({"status": "no_change", "ops": []})}, max_proposals=3)
            self.assertIsNone(r["terminated"])

    def test_boundary_stop_before_call(self):
        called = []
        f = lambda inp, a: called.append(1) or json.dumps({"status": "no_change", "ops": []})  # noqa: E731
        r = FH13.run_fh13(self.sc, [self.h0], f, ["X", "Y"], extra_input={"expected_weights": {"X": {}}})
        self.assertEqual(r["terminated"]["reason"], "boundary_stop")
        self.assertEqual(called, [])


class TestRoles13(unittest.TestCase):
    def test_stop_and_reuse(self):
        with tempfile.TemporaryDirectory() as d:
            led = RL13.TempLedger(Path(d) / "l.jsonl")
            T = RL13.FakeTransport(led, {"X": ["Xひみつ"], "Y": ["Yひみつ"]})
            meta = {"impl": "i", "condition": "c", "env_key": "e", "permission": "p", "role": "I", "dialogue": "d", "method": "B", "history_sha": "h", "base_layout_key": "b", "round": 0, "person": "X", "call_no": 1}
            called = []
            with self.assertRaises(RL13.BoundaryStop):
                T.send("I", RL13.iprime_input("文 Yひみつ", "X", "P000", {}), lambda b, a: called.append(a), meta)
            self.assertEqual(called, [])
            out = T.send("I", RL13.iprime_input("文", "X", "P000", {}), lambda b, a: {"ok": 1}, dict(meta, call_no=2))
            self.assertEqual(out["status"], "ok")
            again = RL13.FakeTransport(RL13.TempLedger(Path(d) / "l.jsonl"), {}).send("I", RL13.iprime_input("文", "X", "P000", {}), lambda b, a: {"ok": 2}, dict(meta, call_no=2))
            self.assertEqual(again["status"], "replayed")
            other = RL13.FakeTransport(RL13.TempLedger(Path(d) / "l.jsonl"), {}).send("I", RL13.iprime_input("文", "X", "P000", {}), lambda b, a: {"ok": 3}, dict(meta, call_no=2, base_layout_key="other"))
            self.assertEqual(other["status"], "ok")


class TestPipeline13(unittest.TestCase):
    def test_generated_from_pipeline12(self):
        pk = HERE.parent / "plaza_backend"
        p12 = (pk / "consensus_w12" / "pipeline12.py").read_text(encoding="utf-8")
        p13 = (pk / "consensus_w13" / "pipeline13.py").read_text(encoding="utf-8")
        only12 = [l for l in p12[p12.index("import copy"):].splitlines() if l not in p13.splitlines()]
        self.assertEqual(len(only12), 14)

    def test_saved_units(self):
        p = RUN / "progress.json"
        if not p.exists():
            self.skipTest("保存した進捗がない")
        d = json.loads(p.read_text(encoding="utf-8"))
        for k in ("H2-1_regression_v12", "H2-2_items_weights", "H2-3_meaning", "H2-4_unsupported", "H2-5_fh", "H2-6_u10_fakecomm", "H2-7_controlled_eval", "H2-8_diagnostics"):
            u = d["units"].get(k) or {}
            if u.get("status") != "done":
                self.skipTest(f"{k} が未完了")
            self.assertTrue(u.get("all_criteria_met"), (k, (u.get("criteria") or {}).get("not_met")))


if __name__ == "__main__":
    unittest.main()
