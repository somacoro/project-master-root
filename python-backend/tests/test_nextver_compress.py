"""履歴圧縮型（compress-v1）の無料確認。偽の通信で実際の経路（解釈器 v6 → 状態 → V/R → 窓・メモリ → 選択の本文）を通す。"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.nextver import compress as CP
from plaza_backend.nextver import gated_v2 as GD2
from plaza_backend.nextver import selector as SEL
from plaza_backend.nextver.session import apply_profile_v15

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
from nextver_fake_gate import FakeGate                 # noqa: E402
import dist_sim                                          # noqa: E402

LAYOUT = dist_sim.layouts(707, 8)[0]
DELEG = "次はこっちのベンチも、いい感じに配置してください。"


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        self.old = {k: os.environ.get(k) for k in ("PLAZA_API_LEDGER", "PLAZA_API_DISABLED")}
        os.environ["PLAZA_API_LEDGER"] = str(self.t / "ledger.jsonl")
        os.environ["PLAZA_API_DISABLED"] = "1"
        self.cfg = apply_profile_v15(load_config(BACKEND_ROOT / "config" / "config_v15_dev.json"), "evaluation_sol", run_id="cmp-test")
        self.svc = GD2.SessionServiceGateV2(self.cfg, data_dir=self.t / "s", transport=FakeGate(), api_key="fake-not-real")
        self.sid = self.svc.create_session(copy.deepcopy(LAYOUT), session_id="c1", selection_condition="no_preference")["session_id"]
        self.sel = GD2.GateSelector(self.cfg, api_key="build-not-real")

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def say(self, text, sel, decide=None):
        r = self.svc.propose(self.sid, {"utterance": text, "selected_ids": sel, "base_scene_revision": self.svc.state(self.sid)["scene"]["scene_revision"]})
        p = self.svc.state(self.sid)["pending_proposal"]
        if p and decide:
            self.svc.feedback(self.sid, {"proposal_id": p["proposal_id"], "decision": decide})
        return r

    def snap(self, r):
        ev = [json.loads(l) for l in open(self.svc.data_dir / self.sid / "events.jsonl", encoding="utf-8")]
        return next(e for e in ev if e["event_type"] == "candidates_generated" and e["request_id"] == r["request_id"])["selection"]["meta"]["eval_snapshot"]

    def stall(self, n):
        for i in range(n):
            self.say("露店を少し右に動かしてください。" if i % 2 == 0 else "露店をもう少し奥に動かしてください。", ["stall-001"], "accept")


class Window(Env):
    def test_window_drops_old_family_and_memory_keeps_band(self):
        self.say("普段はどのベンチも木から4〜5mがいいです。", [])
        self.stall(2)
        r = self.say(DELEG, ["bench-002"])
        sn = self.snap(r)
        cf, sf, _ = CP.condition_input("F", sn)
        cr, sr, ir = CP.condition_input("R", sn)
        cc, sc, ic = CP.condition_input("C", sn)
        w0 = ir["window"]["window_start"]
        self.assertTrue(all(x["turn"] >= w0 for x in cr["dialogue_history"]))
        self.assertTrue(all(p["description_turn"] >= w0 for p in cr["presented_proposals"]))         # 提示案も窓に揃える
        self.assertNotIn("4〜5m", json.dumps(cr, ensure_ascii=False))                                # R には古い希望が残らない
        self.assertIn("4〜5m", json.dumps(cf["dialogue_history"], ensure_ascii=False))
        self.assertEqual([p["value"] for p in sc["preferences"]], ["4〜5m"])                          # C のメモリに残る
        self.assertNotIn("L_range", json.dumps(sc, ensure_ascii=False))
        pr, pc = self.sel.api_payload(cr, sr), self.sel.api_payload(cc, sc)
        self.assertTrue(SEL.payloads_differ_only_in_state(pr, pc)[0])
        self.assertEqual(self.sel.api_payload(cf, sf), self.sel.api_payload(*GD2.condition_input("llm_A_history", sn)))   # F は A と同じ本文
        self.assertEqual(json.loads(pr["messages"][1]["content"])["candidates"], json.loads(self.sel.api_payload(cf, sf)["messages"][1]["content"])["candidates"])

    def test_retracted_and_hidden_restrictions_are_not_reinserted(self):
        self.say("ちなみに、ベンチはいつもどれも木から6〜7mくらいにしています。", [])
        self.say("すみません、さっきの6〜7mの話は取り消します。忘れてください。", [])
        self.stall(2)
        r = self.say(DELEG, ["bench-002"])
        sn = self.snap(r)
        cc, sc, ic = CP.condition_input("C", sn)
        self.assertIsNone(sc)                                                                         # 有効な好み・見える制限・未確定が無い → null
        self.assertEqual(ic["memory"]["restrictions_hidden_by_window"], 1)
        self.assertNotIn("6〜7m", json.dumps(cc, ensure_ascii=False))

    def test_visible_restriction_kept_even_without_valid_preference(self):
        self.say("このベンチだけは、木から5mくらいがいいです。", ["bench-001"], "reject")             # 直前の要求系列（窓の中）の対象限定
        r = self.say(DELEG, ["bench-002"])
        sn = self.snap(r)
        cc, sc, ic = CP.condition_input("C", sn)
        self.assertEqual(sc["preferences"], [])                                                       # 有効な好みは空
        self.assertEqual([x["restriction"] for x in sc["restrictions"]], ["利用者が対象を限定した"])    # 見える制限は残す

    def test_scope_unknown_is_uncertain_not_preference_and_restore(self):
        self.say("普段は木から3mくらいが落ち着きます。", ["bench-001"], "reject")
        self.stall(2)
        r = self.say(DELEG, ["bench-002"])
        sn = self.snap(r)
        cc, sc, ic = CP.condition_input("C", sn)
        self.assertEqual(sc["preferences"], [])
        self.assertEqual([u["why"] for u in sc["uncertain"]], ["範囲（どのベンチに・いつまで）が言われていない"])
        svc2 = GD2.SessionServiceGateV2(self.cfg, data_dir=self.t / "s", transport=FakeGate(), api_key="fake-not-real")   # 保存から復元
        self.assertEqual(svc2.get(self.sid).pref["nextver"]["turn_map"], self.svc.get(self.sid).pref["nextver"]["turn_map"])
        self.assertEqual(CP.condition_input("C", json.loads(json.dumps(sn)))[1], sc)


if __name__ == "__main__":
    unittest.main()
