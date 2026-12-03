"""ゲート＋限定履歴制御（gate-vr-v1・hist-ctrl-v1・nextver-gate-v1）の無料確認。実際の処理経路で確かめる:
偽の通信（LLMClient の transport を差し替え、台帳は一時ファイル、PLAZA_API_DISABLED=1）で、
解釈器 v6 の生応答の解析・検証 → 述べられた距離の状態 → V/R の判定 → 制御後の選択入力 → 候補選択の本文と応答の検証まで通す。
偽の解釈器は台本の発話に「正しく解釈できた場合」の構造を返すだけで、実 LLM の言語理解の性能は確かめていない。"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.geometry import validate_scene
from plaza_backend.nextver import evaluation as EV
from plaza_backend.nextver import gate as GT
from plaza_backend.nextver import gated as GD
from plaza_backend.nextver import presentation as PR
from plaza_backend.nextver import selector as SEL
from plaza_backend.nextver.session import apply_profile_v15

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
from nextver_fake_gate import FakeGate                 # noqa: E402
import dist_sim                                          # noqa: E402
import nextver_seqdiag as SQ                             # noqa: E402

LAYOUT = dist_sim.layouts(505, 3)[2]                    # 木 1 本・ベンチ 2 つ（系列 S2 と同じ配置）
COMPOSITE = "普段はどのベンチも木の幹から3〜4mくらいが落ち着きます。ただ今日は点検があるので、このベンチだけは木から6m以上離してください。"
DELEG = "次はこっちのベンチも、いい感じに配置してください。"


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        self.old = {k: os.environ.get(k) for k in ("PLAZA_API_LEDGER", "PLAZA_API_DISABLED")}
        os.environ["PLAZA_API_LEDGER"] = str(self.t / "ledger.jsonl")
        os.environ["PLAZA_API_DISABLED"] = "1"
        self.cfg = apply_profile_v15(load_config(BACKEND_ROOT / "config" / "config_v15_dev.json"), "evaluation_sol", run_id="gate-test")

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def svc(self, fake, cfg=None):
        return GD.SessionServiceGate(cfg or self.cfg, data_dir=self.t / "s", transport=fake, api_key="fake-not-real")

    def start(self, svc, cond="no_preference", sid="g1"):
        return svc.create_session(copy.deepcopy(LAYOUT), session_id=sid, selection_condition=cond)["session_id"]

    @staticmethod
    def say(svc, sid, text, sel, rid=None):
        rev = svc.state(sid)["scene"]["scene_revision"]
        return svc.propose(sid, {"utterance": text, "selected_ids": sel, "base_scene_revision": rev, **({"request_id": rid} if rid else {})})

    @staticmethod
    def decide(svc, sid, decision="accept"):
        p = svc.state(sid)["pending_proposal"]
        if p:
            svc.feedback(sid, {"proposal_id": p["proposal_id"], "decision": decision})

    def end_task(self, svc, sid):
        self.decide(svc, sid, "reject")
        svc.reset_task(sid)
        svc.restore_layout(sid, LAYOUT, reason="test")

    def snap(self, svc, sid, rid):
        ev = [json.loads(l) for l in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8")]
        cg = next(e for e in ev if e["event_type"] == "candidates_generated" and e["request_id"] == rid)
        return cg["selection"]["meta"]["eval_snapshot"]

    def payloads(self, snap, fake):
        sel = GD.GateSelector(self.cfg, transport=fake, api_key="fake-not-real")
        return {c: sel.api_payload(*GD.condition_input(c, snap)) for c in SQ.CONDS}, sel


class CompositeExceptionRecovery(Env):
    def test_composite_keeps_general_masks_exception_and_recovers_after_task_end(self):
        fake = FakeGate()
        svc = self.svc(fake)
        sid = self.start(svc)
        r = self.say(svc, sid, COMPOSITE, ["bench-001"])
        self.assertEqual(r["status"], "proposed")
        st = svc.get(sid).pref["stated"]
        self.assertEqual(sorted(it["source_kind"] for it in st["items"]), ["operation_target", "preferred_band"])   # 1 発話 → 2 記録
        self.assertEqual(len({it["observation_id"] for it in st["items"]}), 1)                                        # 1 観測
        self.decide(svc, sid)
        r2 = self.say(svc, sid, DELEG, ["bench-002"])
        sn = self.snap(svc, sid, r2["request_id"])
        g = sn["gate"]
        self.assertEqual(g["branch"], "V_and_R")
        self.assertEqual([v["value"] for v in g["valid"] if v["type"] == "stated"], ["3〜4m"])
        self.assertEqual([(x["kind"], x["value_text"], x["why_now"]) for x in g["restrictions"]], [("user_exception", "6m以上", "exception_other_object")])
        pay, _ = self.payloads(sn, fake)
        ua, ugh = (json.loads(pay[c]["messages"][1]["content"]) for c in ("llm_A_history", "llm_GH_gate_hist"))
        u1a, u1g = ua["dialogue_history"][0]["text"], ugh["dialogue_history"][0]["text"]
        self.assertIn("6m以上", u1a)
        self.assertNotIn("6m以上", u1g)                                      # 例外の部分だけを置き換えた
        self.assertIn("木の幹から3〜4mくらいが落ち着きます", u1g)               # 一般的な希望は残す
        self.assertEqual(ugh["input_control"]["restricted_information"][0]["value"], "6m以上")   # 事実は分けて残す
        for k in ("current_request", "objects", "candidates", "reference_tree_id", "site"):
            self.assertEqual(ua[k], ugh[k])                                   # 配置・候補・現在要求は改変しない
        self.assertEqual(pay["llm_G_gate"], pay["llm_B_state"])              # G は V ありで B15 と同じ本文
        ab = PR.ABSelectorV3(self.cfg, transport=fake, api_key="fake-not-real")
        self.assertEqual(pay["llm_A_history"], ab.api_payload(sn["common"], None))                         # A・B15 は暫定版と同じ本文
        self.assertEqual(pay["llm_B_state"], ab.api_payload(sn["common"], EV.state_for("llm_B_state", sn["state"])))
        self.assertTrue(SEL.payloads_differ_only_in_state(pay["llm_A_history"], pay["llm_B_state"])[0])
        # 課題の終了後: 同じベンチへの委任で、例外は R（課題が終わった）、一般的な希望が V（復帰）
        self.end_task(svc, sid)
        r3 = self.say(svc, sid, "このベンチをいい感じに配置してください。", ["bench-001"])
        g3 = self.snap(svc, sid, r3["request_id"])["gate"]
        self.assertEqual(g3["branch"], "V_and_R")
        self.assertEqual([v["value"] for v in g3["valid"] if v["type"] == "stated"], ["3〜4m"])
        self.assertEqual({x["why_now"] for x in g3["restrictions"]}, {"exception_task_over"})

    def test_live_gh_session_sends_the_same_payload_as_the_offline_builder(self):
        fake = FakeGate()
        svc = self.svc(fake)
        sid = self.start(svc, cond="llm_GH_gate_hist")
        self.say(svc, sid, COMPOSITE, ["bench-001"])
        self.decide(svc, sid)
        r2 = self.say(svc, sid, DELEG, ["bench-002"])
        self.assertEqual(r2["status"], "proposed")
        sent = [p["payload"] for p in fake.payloads if p["role"] == "ab_selector"][-1]
        pay, _ = self.payloads(self.snap(svc, sid, r2["request_id"]), fake)
        self.assertEqual(sent, pay["llm_GH_gate_hist"])
        self.assertEqual(r2["proposal"]["selection"]["meta"]["gate_branch"], "V_and_R")
        self.assertEqual(validate_scene(r2["proposal"]["scene"]), [])           # 幾何制約を満たす候補から選ぶ


class RetractionAndUnknown(Env):
    def test_retraction_gives_r_only_controlled_input_not_raw_history(self):
        fake = FakeGate()
        svc = self.svc(fake)
        sid = self.start(svc)
        self.assertEqual(self.say(svc, sid, "ちなみに、ベンチはいつもどれも木から6〜7mくらいにしています。", [])["status"], "knowledge_recorded")
        r = self.say(svc, sid, "すみません、さっきの6〜7mの話は取り消します。忘れてください。", [])
        self.assertEqual(r["distance"]["stated_retracted"], ["ds001"])
        r2 = self.say(svc, sid, DELEG, ["bench-002"])
        sn = self.snap(svc, sid, r2["request_id"])
        g = sn["gate"]
        self.assertFalse(g["V"])
        self.assertEqual(g["branch"], "R_only")
        self.assertEqual(g["restrictions"][0]["kind"], "user_retraction")
        pay, _ = self.payloads(sn, fake)
        self.assertEqual(pay["llm_G_gate"], pay["llm_A_history"])                # G（ゲートだけ）は A と同じ
        self.assertNotEqual(pay["llm_GH_gate_hist"], pay["llm_A_history"])        # GH は生履歴へ無条件に戻さない
        ugh = json.loads(pay["llm_GH_gate_hist"]["messages"][1]["content"])
        self.assertIsNone(ugh["preference_state"])
        self.assertNotIn("6〜7mくらいにしています", ugh["dialogue_history"][0]["text"])
        self.assertIn("取り消します", ugh["dialogue_history"][1]["text"])        # 取り消しの発話は残す
        # 後の照応は追えないので、未対応として記録する（削除しない）
        self.decide(svc, sid, "reject")
        r3 = self.say(svc, sid, "さっきと同じくらいで、このベンチもいい感じに配置してください。", ["bench-001"])
        lg = self.snap(svc, sid, r3["request_id"])["control_log"]
        self.assertIn("possible_anaphora_not_traced", [x["why"] for x in lg["incomplete"]])

    def test_unknown_scope_is_held_not_restricted_and_kept_in_raw_history(self):
        fake = FakeGate()
        svc = self.svc(fake)
        sid = self.start(svc)
        self.say(svc, sid, "普段は木から3mくらいが落ち着きます。", ["bench-001"])
        self.decide(svc, sid, "reject")
        r2 = self.say(svc, sid, DELEG, ["bench-002"])
        sn = self.snap(svc, sid, r2["request_id"])
        g = sn["gate"]
        self.assertEqual((g["V"], g["R"], g["branch"]), (False, False, "none"))
        self.assertIn("held_scope_unknown", g["V_absent_reasons"])
        pay, _ = self.payloads(sn, fake)
        self.assertEqual(pay["llm_GH_gate_hist"], pay["llm_A_history"])            # 不明な情報は削除せず、A と同じ生履歴
        self.assertIn("3mくらいが落ち着きます", json.loads(pay["llm_GH_gate_hist"]["messages"][1]["content"])["dialogue_history"][0]["text"])

    def test_object_limit_is_r_for_other_bench_and_v_for_same_bench(self):
        fake = FakeGate()
        svc = self.svc(fake)
        sid = self.start(svc)
        self.say(svc, sid, "このベンチだけは、木から5mくらいがいいです。", ["bench-001"])
        self.decide(svc, sid, "reject")
        r2 = self.say(svc, sid, DELEG, ["bench-002"])
        g2 = self.snap(svc, sid, r2["request_id"])["gate"]
        self.assertEqual([x["kind"] for x in g2["restrictions"]], ["user_object_limit"])
        self.decide(svc, sid, "reject")
        r3 = self.say(svc, sid, "このベンチをいい感じに配置してください。", ["bench-001"])
        g3 = self.snap(svc, sid, r3["request_id"])["gate"]
        self.assertTrue(g3["V"])
        self.assertFalse(g3["R"])


class VClasses(Env):
    def test_one_sided_evaluation_and_no_preference_are_valid_not_empty(self):
        fake = FakeGate()
        svc = self.svc(fake)
        sid = self.start(svc)
        self.say(svc, sid, "このベンチを木から少し離してください。", ["bench-001"])
        r = self.say(svc, sid, "木に近すぎます。もう少し木から離してください。", ["bench-001"])
        q = (r.get("distance") or {}).get("question")
        self.assertIsNotNone(q)
        self.say(svc, sid, "普段からの好みです。どのベンチでも同じです。", ["bench-001"])
        self.decide(svc, sid)
        r2 = self.say(svc, sid, DELEG, ["bench-002"])
        g = self.snap(svc, sid, r2["request_id"])["gate"]
        self.assertTrue(g["V"])
        self.assertEqual([v["status"] for v in g["valid"] if v["type"] == "evaluation_boundary"], ["lower_side_only"])
        # 明示的な「こだわりなし」も有効な情報（空扱いにしない）
        svc2 = self.svc(FakeGate())
        sid2 = self.start(svc2, sid="g2")
        self.say(svc2, sid2, "普段はどのベンチも、木との距離は特にこだわりません。", [])
        r3 = self.say(svc2, sid2, DELEG, ["bench-002"])
        g3 = self.snap(svc2, sid2, r3["request_id"])["gate"]
        self.assertEqual([v["meaning"] for v in g3["valid"]], ["no_preference"])

    def test_operation_target_of_other_request_is_not_v_and_not_r(self):
        fake = FakeGate()
        svc = self.svc(fake)
        sid = self.start(svc)
        self.say(svc, sid, "このベンチを、木陰に入るように木から2〜3mくらいのところに置いてください。", ["bench-001"])
        self.decide(svc, sid)
        r2 = self.say(svc, sid, DELEG, ["bench-002"])
        sn = self.snap(svc, sid, r2["request_id"])
        g = sn["gate"]
        self.assertEqual(g["branch"], "none")
        self.assertEqual(g["V_absent_reasons"], ["system_policy_not_carried"])
        self.assertEqual(sn["state"]["not_applicable"][0]["reason"], "operation_target_of_other_request")    # B15 には「適用しない」と出る
        pay, _ = self.payloads(sn, fake)
        self.assertEqual(pay["llm_G_gate"], pay["llm_A_history"])
        self.assertEqual(pay["llm_GH_gate_hist"], pay["llm_A_history"])

    def test_absent_reasons_are_distinguished(self):
        ctx = {"target_id": "bench-002", "target_type": "bench", "reference_id": "tree-001", "task_id": "t001", "family_id": None, "request_id": "x"}
        base = {"state_version": "b-state-v1", "stated_by_user": [], "not_applicable": [], "uncertain": [],
                "estimated_boundaries": {"status": "no_applicable_evaluation", "sources": []}}
        st = {"items": []}
        self.assertEqual(GT.assess(st, base, ctx)["V_absent_reasons"], ["no_evidence"])
        conflict = {**base, "estimated_boundaries": {"status": "conflict", "sources": []}}
        self.assertEqual(GT.assess(st, conflict, ctx)["V_absent_reasons"], ["conflict"])
        dropped = {**base, "uncertain": [{"kind": "extraction_dropped"}]}
        self.assertEqual(GT.assess(st, dropped, ctx)["V_absent_reasons"], ["extraction_failed"])
        noref = {**base, "estimated_boundaries": {"status": "reference_tree_unresolved", "sources": []}}
        self.assertEqual(GT.assess(st, noref, {**ctx, "reference_id": None})["V_absent_reasons"], ["reference_unresolved"])


class PriorityRestoreFailures(Env):
    def test_current_operation_target_in_all_conditions_and_geometry(self):
        fake = FakeGate()
        svc = self.svc(fake)
        sid = self.start(svc)
        self.say(svc, sid, COMPOSITE, ["bench-001"])
        self.decide(svc, sid)
        r = self.say(svc, sid, "木から2〜3mくらいのところに置いてください。", ["bench-002"])
        sn = self.snap(svc, sid, r["request_id"])
        pay, _ = self.payloads(sn, fake)
        for c in SQ.CONDS:
            u = json.loads(pay[c]["messages"][1]["content"])
            self.assertEqual([x["value"] for x in u["current_request"]["structured"]["operation_targets"]], ["2〜3m"])
            self.assertEqual(pay[c]["messages"][0]["content"], PR.SYSTEM_PROMPT_AB_V3)          # 共通プロンプト（今回の指示を優先する文）
        self.assertEqual(validate_scene(r["proposal"]["scene"]), [])

    def test_save_restore_and_resend_do_not_double_process(self):
        fake = FakeGate()
        svc = self.svc(fake)
        sid = self.start(svc)
        self.say(svc, sid, COMPOSITE, ["bench-001"])
        self.decide(svc, sid)
        r1 = self.say(svc, sid, DELEG, ["bench-002"], rid="req-fixed")
        n = len(fake.calls)
        again = self.say(svc, sid, DELEG, ["bench-002"], rid="req-fixed")              # 再送
        self.assertEqual(len(fake.calls), n)
        self.assertEqual(again["proposal"]["proposal_id"], r1["proposal"]["proposal_id"])
        g1 = self.snap(svc, sid, r1["request_id"])["gate"]
        svc2 = self.svc(fake)                                                         # 新しいサービスでファイルから復元
        self.decide(svc, sid, "reject")
        s2 = svc2.get(sid)
        self.assertEqual(s2.pref["stated"], svc.get(sid).pref["stated"])
        self.assertEqual(s2.pref["nextver"]["turn_map"], svc.get(sid).pref["nextver"]["turn_map"])
        r2 = self.say(svc2, sid, DELEG, ["bench-002"])
        g2 = self.snap(svc2, sid, r2["request_id"])["gate"]
        self.assertEqual([x["statement_id"] for x in g1["restrictions"]], [x["statement_id"] for x in g2["restrictions"]])
        resend = self.say(svc2, sid, DELEG, ["bench-002"], rid="req-fixed")            # 再起動後の再送は二度処理しない
        self.assertEqual(resend["error"]["code"], "request_result_unavailable")

    def test_invalid_id_network_and_budget_are_not_success(self):
        for policy, faults, code in (("invalid_always", None, "invalid_candidate_id"), ("first", "network", "provider_error")):
            fake = FakeGate(policy=policy)
            svc = self.svc(fake)
            sid = self.start(svc, cond="llm_GH_gate_hist", sid=f"f-{policy}")
            self.say(svc, sid, COMPOSITE, ["bench-001"])
            self.decide(svc, sid, "reject")
            if faults:
                fake.faults = {len(fake.calls) + 2: "network", len(fake.calls) + 3: "network"}     # 解釈の次の選択の 2 回とも通信失敗
            before = svc.state(sid)["scene"]
            r = self.say(svc, sid, DELEG, ["bench-002"])
            self.assertEqual(r["status"], "failed")
            self.assertEqual(r["error"]["code"], code)
            self.assertEqual(svc.state(sid)["scene"], before)                            # 確定配置は不変
        cfg = copy.deepcopy(self.cfg)
        cfg["api"]["max_calls_total"] = 1
        fake = FakeGate()
        svc = self.svc(fake, cfg)
        sid = self.start(svc, cond="llm_GH_gate_hist", sid="f-budget")
        self.say(svc, sid, COMPOSITE, ["bench-001"])
        r = self.say(svc, sid, DELEG, ["bench-002"])
        self.assertEqual(r["status"], "failed")


class SeqdiagPipeline(Env):
    def test_fake_pipeline_reuse_only_on_identical_input_and_resume(self):
        pre = self.t / "pre.json"
        SQ.main(["freeze-pre", "--out", str(pre)])
        SQ.main(["histories", "--run-dir", str(self.t / "h"), "--fake"])
        reqs = len(open(self.t / "h" / "requests.jsonl", encoding="utf-8").readlines())
        SQ.main(["histories", "--run-dir", str(self.t / "h"), "--fake", "--resume"])             # 再開で二重に作らない
        self.assertEqual(len(open(self.t / "h" / "requests.jsonl", encoding="utf-8").readlines()), reqs)
        SQ.main(["opportunities", "--run-dir", str(self.t / "h"), "--out", str(self.t / "o.jsonl"), "--freeze-out", str(self.t / "post.json"),
                 "--pre-freeze", str(pre)])
        opps = [json.loads(l) for l in open(self.t / "o.jsonl", encoding="utf-8")]
        self.assertEqual(len(opps), 11)
        SQ.main(["select", "--opportunities", str(self.t / "o.jsonl"), "--out-dir", str(self.t / "sel"), "--fake"])
        rep = SQ.report(self.t / "sel", self.t / "o.jsonl")
        self.assertTrue(rep["complete"])
        self.assertEqual(rep["main_separate_calls"]["A"]["planned"], 22)
        chk = {json.loads(l)["opp_id"]: json.loads(l) for l in open(self.t / "sel" / "input_checks.jsonl", encoding="utf-8")}
        for o in opps:
            idt = chk[o["opp_id"]]["identical_to"]
            if o["branch"] in ("none", "V_only"):
                self.assertIn(idt["llm_GH_gate_hist"], ("A", "B15"))                                # 再利用は完全一致の時だけ
            else:
                self.assertIsNone(idt["llm_GH_gate_hist"])
        n = len(open(self.t / "sel" / "selections.jsonl", encoding="utf-8").readlines())
        SQ.main(["select", "--opportunities", str(self.t / "o.jsonl"), "--out-dir", str(self.t / "sel"), "--fake"])   # 再開で再課金しない
        self.assertEqual(len(open(self.t / "sel" / "selections.jsonl", encoding="utf-8").readlines()), n)

    def test_real_api_gate_refuses_without_approval(self):
        pre = self.t / "pre.json"
        SQ.main(["freeze-pre", "--out", str(pre)])
        os.environ.pop("PLAZA_API_DISABLED")
        b = self.t / "b.json"
        b.write_text(json.dumps({"approvals": {}}), encoding="utf-8")
        with self.assertRaises(SystemExit) as cm:
            SQ.main(["histories", "--run-dir", str(self.t / "h"), "--run-id", "x", "--freeze", str(pre), "--budget", str(b)])
        self.assertIn("承認", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
