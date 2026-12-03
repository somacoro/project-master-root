"""gate-vr-v2（R の対象限定の最小修正）と nextver-gate-v2 の経路の無料確認。偽の通信で実際の処理経路を通す。
対照: 操作対象の指定（「このベンチを」）は R にしない／限定の語（だけ）・他の物体との対比（限定の語なし）は R／
操作の範囲だけの「ほかはそのまま」は R にしない／物体を話題にしているだけ（「このベンチは〜ので」）は判断できない＝R にも一般にもしない。
撤回・例外・課題の終了・保存と復元は v1 と同じ扱いを保つ。"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.nextver import gate_v2 as GT2
from plaza_backend.nextver import gated_v2 as GD2
from plaza_backend.nextver.session import apply_profile_v15

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
from nextver_fake_gate import FakeGate                 # noqa: E402
import dist_sim                                          # noqa: E402
import nextver_seqdiag as SQ                             # noqa: E402

LAYOUT = dist_sim.layouts(505, 3)[2]
DELEG = "次はこっちのベンチも、いい感じに配置してください。"
COMPOSITE = "普段はどのベンチも木の幹から3〜4mくらいが落ち着きます。ただ今日は点検があるので、このベンチだけは木から6m以上離してください。"


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        self.old = {k: os.environ.get(k) for k in ("PLAZA_API_LEDGER", "PLAZA_API_DISABLED")}
        os.environ["PLAZA_API_LEDGER"] = str(self.t / "ledger.jsonl")
        os.environ["PLAZA_API_DISABLED"] = "1"
        self.cfg = apply_profile_v15(load_config(BACKEND_ROOT / "config" / "config_v15_dev.json"), "evaluation_sol", run_id="gate2-test")

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def svc(self, fake=None):
        return GD2.SessionServiceGateV2(self.cfg, data_dir=self.t / "s", transport=fake or FakeGate(), api_key="fake-not-real")

    def run_two(self, first, sel1="bench-001", decide="reject", svc=None):
        svc = svc or self.svc()
        self.n = getattr(self, "n", 0) + 1
        sid = svc.create_session(copy.deepcopy(LAYOUT), session_id=f"v2-{self.n}", selection_condition="no_preference")["session_id"]
        rev = lambda: svc.state(sid)["scene"]["scene_revision"]
        svc.propose(sid, {"utterance": first, "selected_ids": [sel1] if sel1 else [], "base_scene_revision": rev()})
        p = svc.state(sid)["pending_proposal"]
        if p:
            svc.feedback(sid, {"proposal_id": p["proposal_id"], "decision": decide})
        r = svc.propose(sid, {"utterance": DELEG, "selected_ids": ["bench-002"], "base_scene_revision": rev()})
        ev = [json.loads(l) for l in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8")]
        cg = next(e for e in ev if e["event_type"] == "candidates_generated" and e["request_id"] == r["request_id"])
        return svc, sid, cg["selection"]["meta"]["eval_snapshot"]


class ObjectScopeRole(Env):
    def test_designation_vs_restriction_contrast(self):
        cases = {"このベンチを、木から2〜3mくらいのところに置いてください。": ("operation_target_designation", False),
                 "このベンチだけは、木から5mくらいがいいです。": ("user_transfer_restriction", True),
                 "ほかのベンチは3mでいいけど、このベンチは木から5mくらいがいいです。": ("user_transfer_restriction", True),     # 限定の語なしの限定
                 "ほかはそのままで、このベンチを木から5mくらいに離してください。": ("operation_target_designation", False),     # 操作の範囲だけ
                 "このベンチは木陰で使いたいので、木から2mくらいがいいです。": ("undeterminable", False)}
        for text, (role, is_r) in cases.items():
            with self.subTest(text=text):
                _, _, sn = self.run_two(text)
                items = sn["stated_items"]
                self.assertEqual([GT2.object_scope_role(it) for it in items if it["scope"].get("objects") == "this_object"][:1], [role])
                self.assertEqual(any(x["kind"] == "user_object_limit" for x in sn["gate"]["restrictions"]), is_r)
                if not is_r:
                    roles = [x.get("object_scope_role") for x in sn["gate"]["not_restricted"]]
                    self.assertIn(role, roles)                                   # 記録は残す
                    self.assertFalse(any(v["type"] == "stated" for v in sn["gate"]["valid"]))   # 一般的な好みにも変えない

    def test_designation_gives_a_equivalent_input(self):
        _, _, sn = self.run_two("このベンチを、木から2〜3mくらいのところに置いてください。", decide="accept")
        self.assertEqual(sn["gate"]["branch"], "none")
        sel = GD2.GateSelector(self.cfg, transport=FakeGate(), api_key="fake-not-real")
        pa = sel.api_payload(*GD2.condition_input("llm_A_history", sn))
        pg = sel.api_payload(*GD2.condition_input("llm_GH_gate_hist", sn))
        self.assertEqual(pa, pg)                                                # 前の操作目標は生履歴のまま（A と同じ）


class KeptBehaviour(Env):
    def test_exception_retraction_task_end_and_r_only_rule(self):
        _, _, sn = self.run_two(COMPOSITE, decide="accept")
        self.assertEqual(sn["gate"]["branch"], "V_and_R")
        self.assertEqual({x["kind"] for x in sn["gate"]["restrictions"]}, {"user_exception"})
        svc = self.svc()
        sid = svc.create_session(copy.deepcopy(LAYOUT), session_id="r", selection_condition="no_preference")["session_id"]
        svc.propose(sid, {"utterance": "ちなみに、ベンチはいつもどれも木から6〜7mくらいにしています。", "selected_ids": [], "base_scene_revision": 0})
        svc.propose(sid, {"utterance": "すみません、さっきの6〜7mの話は取り消します。忘れてください。", "selected_ids": [], "base_scene_revision": 0})
        r = svc.propose(sid, {"utterance": DELEG, "selected_ids": ["bench-002"], "base_scene_revision": 0})
        ev = [json.loads(l) for l in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8")]
        sn = next(e for e in ev if e["event_type"] == "candidates_generated" and e["request_id"] == r["request_id"])["selection"]["meta"]["eval_snapshot"]
        self.assertEqual(sn["gate"]["branch"], "R_only")                       # 有効状態が空でも、生履歴へ無条件に戻さない
        sel = GD2.GateSelector(self.cfg, transport=FakeGate(), api_key="fake-not-real")
        self.assertNotEqual(sel.api_payload(*GD2.condition_input("llm_GH_gate_hist", sn)), sel.api_payload(*GD2.condition_input("llm_A_history", sn)))
        # 課題の終了後の同じベンチ: 例外は R（課題が終わった）、一般的な希望は V
        svc2 = self.svc()
        sid2 = svc2.create_session(copy.deepcopy(LAYOUT), session_id="t", selection_condition="no_preference")["session_id"]
        svc2.propose(sid2, {"utterance": COMPOSITE, "selected_ids": ["bench-001"], "base_scene_revision": 0})
        p = svc2.state(sid2)["pending_proposal"]
        svc2.feedback(sid2, {"proposal_id": p["proposal_id"], "decision": "reject"})
        svc2.reset_task(sid2)
        svc2.restore_layout(sid2, LAYOUT, reason="test")
        r = svc2.propose(sid2, {"utterance": "このベンチをいい感じに配置してください。", "selected_ids": ["bench-001"],
                                "base_scene_revision": svc2.state(sid2)["scene"]["scene_revision"]})
        ev = [json.loads(l) for l in open(svc2.data_dir / sid2 / "events.jsonl", encoding="utf-8")]
        g = next(e for e in ev if e["event_type"] == "candidates_generated" and e["request_id"] == r["request_id"])["selection"]["meta"]["eval_snapshot"]["gate"]
        self.assertEqual(g["branch"], "V_and_R")
        self.assertEqual({x["why_now"] for x in g["restrictions"]}, {"exception_task_over"})

    def test_v_is_content_based_and_snapshot_restores(self):
        svc = self.svc()
        sid = svc.create_session(copy.deepcopy(LAYOUT), session_id="v", selection_condition="no_preference")["session_id"]
        svc.propose(sid, {"utterance": "普段はどのベンチも、木との距離は特にこだわりません。", "selected_ids": [], "base_scene_revision": 0})
        r = svc.propose(sid, {"utterance": DELEG, "selected_ids": ["bench-002"], "base_scene_revision": 0})
        ev = [json.loads(l) for l in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8")]
        sn = next(e for e in ev if e["event_type"] == "candidates_generated" and e["request_id"] == r["request_id"])["selection"]["meta"]["eval_snapshot"]
        self.assertEqual([v["meaning"] for v in sn["gate"]["valid"]], ["no_preference"])
        self.assertEqual(sn["versions"]["gate"], "gate-vr-v2")
        # 保存した観測（stated_items・turn_map）から同じ V/R を作り直せる
        g2 = GT2.assess({"items": sn["stated_items"]}, sn["state"], sn["ctx"], {"evidence": sn["dp_evidence"]})
        self.assertEqual((g2["V"], g2["R"], g2["branch"]), (sn["gate"]["V"], sn["gate"]["R"], sn["gate"]["branch"]))
        svc2 = self.svc()
        self.assertEqual(svc2.get(sid).pref["nextver"]["turn_map"], svc.get(sid).pref["nextver"]["turn_map"])

    def test_v1_files_and_freeze_unchanged(self):
        ok, diff, fid = SQ.check_freeze(BACKEND_ROOT.parent / "doc" / "research" / "nextver_v15" / "seqdiag_v1" / "freeze_seqdiag_pre_v1.json")
        self.assertTrue(ok, diff)
        self.assertEqual(fid, "nv15seq-c6f07d269c14")


if __name__ == "__main__":
    unittest.main()


class Track2LoadInputs(Env):
    def test_load_inputs_keep_evidence_and_same_neutral_turns(self):
        import nextver_track2 as T2
        short = [json.loads(l) for l in open(T2.T2 / "replay_v2" / "opportunities_short.jsonl", encoding="utf-8")]
        spec = json.loads(T2.LOAD_SPEC.read_text(encoding="utf-8"))
        sel = GD2.GateSelector(self.cfg, api_key="build-not-real")
        n = json.loads((T2.T2 / "load_meta.json").read_text(encoding="utf-8"))["n_pairs"]
        for o in short:
            ld = T2.build_load(o["snapshot"], spec, n)
            ok, rec = T2.check_load(o["snapshot"], ld, sel, spec, n)
            self.assertTrue(ok, (o["opp_id"], rec))
            ha = [x["text"] for x in GD2.condition_input("llm_A_history", ld)[0]["dialogue_history"]]
            hg = [x["text"] for x in GD2.condition_input("llm_GH_gate_hist", ld)[0]["dialogue_history"]]
            neutral = [x["text"] for x in T2.neutral_block(spec, n, 0)]
            self.assertEqual([t for t in ha if t in neutral], neutral)            # A と GH に同じ中立の手番が同じ順で入る
            self.assertEqual([t for t in hg if t in neutral], neutral)
            self.assertLessEqual(len(ha), 80)
