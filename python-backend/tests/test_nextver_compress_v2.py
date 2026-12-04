"""compress-v2（既知の適用範囲の出力漏れの修正）と長系列の第1段階の無料確認。

- 保存した compress-v1 の実際の推定状態（16 機会）で、F・R の入力が v1 とバイト一致し、C のメモリだけが変わること。
- 評価の元の記録（dp_evidence）にある範囲・確認の回答・課題・手番がメモリへ渡ること（v1 は落としていた）。
- 新しい範囲推定をしないこと（範囲不明は uncertain のまま、元データに無い範囲は補わない、撤回・失効した値を戻さない）。
- 長系列の台本が、偽の解釈器で 80 手番以内・窓の外からの混入なしに評価時点まで届くこと（構造の確認。品質ではない）。
"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.nextver import compress as CP1
from plaza_backend.nextver import compress_v2 as CP2
from plaza_backend.nextver import gated_v2 as GD2
from plaza_backend.nextver.session import apply_profile_v15

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import nextver_compress_long as CL                      # noqa: E402

OPPS = BACKEND_ROOT.parent / "doc" / "research" / "nextver_v15" / "compress_v1" / "nv15-compress-hist-1" / "opportunities.jsonl"


def _opps():
    return {o["opp_id"]: o for o in (json.loads(l) for l in OPPS.read_text(encoding="utf-8").splitlines() if l.strip()) if o.get("reached")}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = {k: os.environ.get(k) for k in ("PLAZA_API_LEDGER", "PLAZA_API_DISABLED")}
        os.environ["PLAZA_API_LEDGER"] = str(Path(self.tmp.name) / "ledger.jsonl")
        os.environ["PLAZA_API_DISABLED"] = "1"
        self.cfg = apply_profile_v15(load_config(BACKEND_ROOT / "config" / "config_v15_dev.json"), "evaluation_sol", run_id="cmp2-test")
        self.sel = GD2.GateSelector(self.cfg, api_key="build-not-real")
        self.opps = _opps()

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()


class SavedStates(Base):
    def test_F_R_identical_and_only_C_memory_changes(self):
        changed = []
        for oid, o in self.opps.items():
            sn = o["snapshot"]
            for c in ("F", "R"):
                p1 = self.sel.api_payload(*CP1.condition_input(c, sn)[:2])
                p2 = self.sel.api_payload(*CP2.condition_input(c, sn)[:2])
                self.assertEqual(GD2.payload_hash(p1), GD2.payload_hash(p2), f"{oid} {c}")
            c1, m1, _ = CP1.condition_input("C", sn)
            c2, m2, _ = CP2.condition_input("C", sn)
            self.assertEqual(c1, c2)                                   # 窓の common は同じ
            if (m1 is None) != (m2 is None):
                self.fail(f"{oid}: メモリの有無が変わった")
            if m1 != m2:
                changed.append(oid)
        self.assertEqual(sorted(changed), sorted(set(self.opps) - {"Q3|O2", "Q8|O1"}))

    def test_evaluation_scope_from_source_is_passed(self):
        sn = self.opps["Q7|O1"]["snapshot"]
        m1 = CP1.condition_input("C", sn)[1]
        m2 = CP2.condition_input("C", sn)[1]
        self.assertTrue(all("scope" not in e for e in m1["evaluation_constraints"]["evaluations"]))      # v1 は落としていた
        for e in m2["evaluation_constraints"]["evaluations"]:
            self.assertEqual(e["scope"]["kind"], "general")
            self.assertIn("dq001", e["scope"]["confirmed_by"])
            self.assertEqual(e["task"], "t001")
            self.assertIsInstance(e["turn"], int)
        # 撤回した 6〜7m は窓の外の制限で、メモリに戻らない
        self.assertNotIn("6〜7m", json.dumps(m2, ensure_ascii=False))

    def test_scope_unknown_stays_uncertain_no_new_inference(self):
        sn = self.opps["Q8|O2"]["snapshot"]
        m2 = CP2.condition_input("C", sn)[1]
        self.assertEqual(m2["preferences"], [])
        u = m2["uncertain"][0]
        self.assertEqual(u["scope"]["objects"], "unknown")
        self.assertEqual(u["scope"]["duration"], "unknown")
        self.assertEqual(u["value"], "3mくらい")

    def test_missing_source_scope_is_not_invented(self):
        sn = copy.deepcopy(self.opps["Q2|O1"]["snapshot"])
        sn["dp_evidence"] = []                                          # 元の証拠の記録が無い
        for s in sn["state"]["estimated_boundaries"]["sources"]:
            s["scope"] = None
        m2 = CP2.condition_input("C", sn)[1]
        for e in m2["evaluation_constraints"]["evaluations"]:
            self.assertNotIn("scope", e)
            self.assertIsNone(e["task"])
        self.assertNotIn("general", json.dumps(m2["evaluation_constraints"], ensure_ascii=False))

    def test_semantic_retention_v2_full_v1_partial(self):
        rows = {"v1": [], "v2": []}
        for o in self.opps.values():
            for name, mod in CL.MODS.items():
                r, extra, _, _ = CL.retention(o["snapshot"], mod)
                self.assertEqual(extra, [])
                rows[name] += r
        s1, s2 = CL.summarize_retention(rows["v1"]), CL.summarize_retention(rows["v2"])
        d1, d2 = s1["needed_nonR_dropped_by_window"], s2["needed_nonR_dropped_by_window"]
        self.assertEqual(d2["items"], 18)
        self.assertEqual(d2["full_retention"], 18)
        self.assertLess(d1["full_retention"], 18)                       # v1 は ID は残るが課題・範囲が欠ける
        self.assertEqual(d1["by_dimension"]["メモリにある（ID）"], "18/18")
        self.assertEqual(s2["R_hidden_not_reappearing"], "16/16")


class LongFake(Base):
    def test_long_sequence_reaches_points_within_80_without_leak(self):
        spec = json.loads(CL.SPEC_LONG.read_text(encoding="utf-8"))
        spec["sequences"] = spec["sequences"][:1]                       # L1 だけ（構造の確認）
        sp = Path(self.tmp.name) / "spec.json"
        sp.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        run = Path(self.tmp.name) / "run"
        CL.run_histories(sp, run, "cmp2-test-fake", fake=True)
        opps = CL.SQ.build_opportunities(run, sp, Path(self.tmp.name) / "opps.jsonl")
        self.assertEqual([o["reached"] for o in opps], [1, 1, 1])
        for o in opps:
            sn = o["snapshot"]
            p = CL.parts(sn, CP2, self.sel)
            self.assertTrue(p["F_within_80"])
            self.assertEqual(p["leak"], [])
            self.assertTrue(p["R_C_only_state"])
            self.assertTrue(p["facts_same"])
        last = CL.parts(opps[-1]["snapshot"], CP2, self.sel)
        self.assertGreater(last["turns_F"], 40)
        self.assertEqual(last["turns_R"], 4)


if __name__ == "__main__":
    unittest.main()
