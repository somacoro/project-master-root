"""ステップ2 v2.3（2026-12-07、段階A前の局所修正2件）のテスト。API を使わない（偽の送信口・偽の http 関数・一時台帳だけ）。

python -m unittest tests.test_spatial_step2_pub23 -v（python-backend で、PLAZA_API_DISABLED=1 で実行）

対象（IMP-04・05、RES-06・08）: 終了判定の出所をラウンドが閉じた時点の記録から取ること（遅れた旧案への受容の扱い）、act と公開
イベントの対応（途中の act が非公開・拒否でもたどれる。旧記録の復元・判定不能）、試行ID（予約・送信記録・台帳）と再開時の照合
（確定実績の回収・不明の一度だけの留保・冪等な台帳反映）、再実行の判断の記録＝枠の消費、台帳の行の予約額（4xx・一般例外）、
評価側の読み取り（撤回の時点・根拠不足）と O22（RG だけ）、設計の写し v3、承認の無い実 API の分岐の拒否。
部品と経路の確認であり、実 LLM の性能・利用者役の忠実度・FH と RG の優劣は検証しない。
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import load_config
from plaza_backend.consensus_pub import llm_io as IO
from plaza_backend.llm_client import Ledger

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import spatial_step2_pub22 as M22  # noqa: E402
import spatial_step2_pub23 as M  # noqa: E402

CASES = {c["case_id"]: c for c in M.CASES.cases()}


def caps(**kw):
    c = {"approved_usd": 10.0, "max_attempts": 100, "max_output_tokens": 10 ** 6, "per_call_output_cap": 1000,
         "prices": {"m": {"input": 2.0, "output": 10.0}}}
    c.update(kw)
    return c


class ReactionSourceTest(unittest.TestCase):
    def test_end_source_from_round_record_and_late_acceptance(self):
        with tempfile.TemporaryDirectory() as td:
            sess, full, summ, d = M.run_p3_fresh(Path(td), CASES)
            pr = json.loads((d / "evaluator_only" / "reaction_provenance.json").read_text(encoding="utf-8"))
            a1 = next(x for x in pr["end_judgements"] if x["person"] == "A" and x["round"] == 1)
            self.assertEqual((a1["end_value"], a1["source"], a1["evidence_event_id"], a1["basis"]),
                             ("no_response", "system", None, "round_record"))
            self.assertEqual(a1["late_reactions_to_this_proposal"], ["A-r2-1"])
            late = [x for x in pr["late_reactions"] if x["event_id"] == "A-r2-1"]
            self.assertEqual((late[0]["proposal_id"], late[0]["response"], late[0]["event_round"]), ("P001", "accept", 2))
            a4 = next(x for x in pr["end_judgements"] if x["person"] == "A" and x["round"] == 4)
            self.assertEqual((a4["source"], a4["evidence_event_id"]), ("explicit", "A-r4-1"))
            self.assertEqual(sess.rounds[0]["reactions"], {"A": "no_response", "B": "hold"})    # 終了の規則は変えていない

    def test_reconstruction_for_old_records_and_undeterminable(self):
        old = M.V22_FAKE_FINAL / "scenarios" / "P3" / "A2" / "d3_partial_RG" / "support" / "support_record.json"
        snap = json.loads(old.read_text(encoding="utf-8"))
        rows, late = M.end_judgements(snap)
        a1 = next(x for x in rows if x["person"] == "A" and x["round"] == 1)
        self.assertEqual((a1["source"], a1["evidence_event_id"], a1["basis"]), ("system", None, "reconstructed_event_window"))
        snap["rounds"][0]["reactions"]["A"] = "accept"               # 保存の値と復元が食い違う → 判定不能
        rows2, _ = M.end_judgements(snap)
        self.assertEqual(next(x for x in rows2 if x["person"] == "A" and x["round"] == 1)["source"], "判定不能")

    def test_act_map_with_a_non_public_middle_act(self):
        case = CASES["d4_hard_withdraw"]
        base_a = M.R21.fake_p_responder(case, "A")

        def ra(request, n):
            pub = M.R21.decode_input(request)["public"]
            if pub.get("phase") == "round" and pub.get("round") == 1:
                pid = (pub.get("current_proposal") or {}).get("proposal_id")
                return json.dumps({"acts": [{"text": "考えさせて"}, {"reaction": "maybe", "proposal_id": pid},
                                            {"text": "これでいい", "reaction": "accept", "proposal_id": pid}]}, ensure_ascii=False)
            return base_a(request, n)
        with tempfile.TemporaryDirectory() as td:
            g = IO.BudgetGuard(Path(td) / "b.json", M22.fake_caps())
            sess, full, summ, d = M.run_a2_dialogue23(Path(td), case, "RG", g, p_responders={"A": ra})
            t = next(x for x in full["p_turns"] if x["person"] == "A" and x["tag"] == "r1")
            self.assertEqual([m["event_id"] for m in t["act_map"]], ["A-r1-1", None, "A-r1-3"])
            self.assertEqual(t["act_map"][1]["boundary_status"], "no_public_content")
            self.assertEqual(t["act_map"][2]["session"]["explicit_choice_tx"]["failed_code"], "nothing_to_accept")
            legacy = {k: v for k, v in t.items() if k != "act_map"}
            recon, basis = M.act_map_for_turn(legacy)
            self.assertEqual((basis, [m["event_id"] for m in recon]), ("reconstructed_id_pattern", ["A-r1-1", None, "A-r1-3"]))
            _, basis2 = M.act_map_for_turn(dict(legacy, event_ids=["X-1"]))
            self.assertEqual(basis2, "undeterminable")


class ReadingTest(unittest.TestCase):
    def test_withdrawal_read_by_the_same_rule_and_insufficient_evidence(self):
        d = M.V21_FAKE_FINAL / "A2" / "d4_hard_withdraw_RG" / "support" / "support_record.json"
        snap = json.loads(d.read_text(encoding="utf-8"))
        tl, ev = M.timeline_v2("d4_hard_withdraw", "B", snap, M.evaluator_reading(snap))
        self.assertEqual(tl["P002"][:2], ("after_withdrawal", True))
        self.assertTrue(ev["crosscheck"]["script_text_agrees_with_reading"])
        self.assertEqual(ev["human_check"], "未照合")
        v = M._variant(snap, "B", {"ベンチ1が木1から5m未満なのは絶対に嫌": "あれがちょっと気になる",
                                   "さっきの絶対の条件は取り消します": "さっきのはもういいです"})
        tl2, _ = M.timeline_v2("d4_hard_withdraw", "B", v, M.evaluator_reading(v))
        self.assertFalse(tl2["P002"][1])
        self.assertIn("insufficient evidence", tl2["P002"][2])

    def test_o22_rg_only_and_evidence_classes(self):
        d = M.V21_FAKE_FINAL / "A2" / "d4_hard_withdraw_RG_faults"
        full = json.loads((d / "user_role_and_evaluator_only" / "full_record.json").read_text(encoding="utf-8"))
        snap = json.loads((d / "support" / "support_record.json").read_text(encoding="utf-8"))
        ev = json.loads((d / "evaluator_only" / "evaluation.json").read_text(encoding="utf-8"))
        pr = M.reaction_provenance23(full, snap, ev, "d4_hard_withdraw", "RG")
        b = next(x for x in pr["o22"]["items"] if x["event_id"] == "B-r1-1")
        self.assertEqual((b["evidence"], b["spontaneous_rerequest"], b["record_recovered"]), ("evaluable", False, False))
        self.assertEqual(pr["o22"]["recovery_rate"], "0/1")
        fh = M.reaction_provenance23(full, snap, ev, "d4_hard_withdraw", "FH")
        self.assertEqual((fh["o22"]["applicable"], fh["o22"]["recovery_rate"]), (False, "not_applicable"))

    def test_o22_reader_clarification_is_insufficient_evidence(self):
        d = M.V21_FAKE_FINAL / "A2" / "d3_partial_RG"
        full = json.loads((d / "user_role_and_evaluator_only" / "full_record.json").read_text(encoding="utf-8"))
        snap = json.loads((d / "support" / "support_record.json").read_text(encoding="utf-8"))
        ev = json.loads((d / "evaluator_only" / "evaluation.json").read_text(encoding="utf-8"))
        pr = M.reaction_provenance23(full, snap, ev, "d3_partial", "RG")
        b = next(x for x in pr["o22"]["items"] if x["event_id"] == "B-in-2")
        self.assertEqual((b["reader_outcome"], b["evidence"]), ("clarification", "undeterminable_insufficient_evidence"))
        self.assertEqual(pr["o22"]["recovery_rate"], "not_evaluated")


class LedgerAndResumeTest(unittest.TestCase):
    def _ledger(self, td):
        return Ledger(Path(td) / "ledger.jsonl", load_config()["api"])

    def test_ledger_row_reserves_for_4xx_and_exception(self):
        with tempfile.TemporaryDirectory() as td:
            led = self._ledger(td)

            class Inner:
                name, real, sent, injected = "x", False, [], []

                def __init__(self, exc):
                    self.exc = exc

                def send(self, request):
                    raise self.exc
            req = {"model": M.MODEL_CFG["model"], "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "{}"}]}
            for exc in (IO.TransportError("http_4xx", "401", billing_unknown=False, status=401), ValueError("boom")):
                t = M.LedgerTransport23(Inner(exc), led, "ph", "P", "run", M.MODEL_CFG)
                t.set_attempt({"attempt_id": f"a-{type(exc).__name__}", "reserved_usd": 0.0123})
                with self.assertRaises(type(exc)):
                    t.send(req)
            rows = led.records()
            self.assertEqual([r["attempt_id"] for r in rows], ["a-TransportError", "a-ValueError"])
            self.assertTrue(all(r["cost_reserved_usd"] == 0.0123 and r["output_tokens_reserved"] == 1000 for r in rows))

    def test_reconcile_recovers_actual_holds_once_and_reflects_idempotently(self):
        with tempfile.TemporaryDirectory() as td:
            led = self._ledger(td)
            g = IO.BudgetGuard(Path(td) / "b.json", caps())
            r1, _ = g.reserve("m", 100, 1000, meta={"role": "P"})
            r2, w2 = g.reserve("m", 100, 1000, meta={"role": "P"})
            led.append({"run_id": "run", "attempt_id": r1, "status": "ok", "prompt_tokens": 80, "completion_tokens": 30, "cost_usd": 0.00046})
            g2 = IO.BudgetGuard(Path(td) / "b.json", caps())
            out = g2.reconcile_open_on_resume(M.ledger_lookup(led, "run"))
            self.assertEqual([x["attempt_id"] for x in out["recovered_actual"]], [r1])
            self.assertEqual([x["attempt_id"] for x in out["uncertain_new"]], [r2])
            self.assertAlmostEqual(g2.st["spent_usd"], 0.00046)
            self.assertAlmostEqual(g2.st["held_usd"], w2)
            j = M22.Journal(Path(td) / "j.jsonl")
            with self.assertRaises(M.SimulatedCrash):
                M.reflect_uncertain(g2, led, "run", j, crash_at={"after_ledger_reflection_before_mark"})
            g3 = IO.BudgetGuard(Path(td) / "b.json", caps())
            self.assertEqual([x["how"] for x in M.reflect_uncertain(g3, led, "run", j)], ["row_already_present"])
            self.assertEqual(M.reflect_uncertain(g3, led, "run", j), [])
            self.assertEqual(sum(1 for r in led.records() if r.get("attempt_id") == r2), 1)

    def test_rerun_slot_is_the_decision_record(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "run"
            tr = {("d3_partial_FH", "G_full_history"): {1: "timeout", 2: "http_5xx"}, ("d4_hard_withdraw_FH", "G_full_history"): {1: "timeout", 2: "timeout"}}
            plan = [("d3_partial", "FH"), ("d4_hard_withdraw", "FH")]
            g = IO.BudgetGuard(base / "budget" / "budget_state.json", M22.fake_caps())
            with self.assertRaises(M.SimulatedCrash):
                M.stage_a_core23(base, g, M22.tf_by_label(tr), [], CASES, a2_plan=plan, crash_at={"between_decision_and_slot:d3_partial_FH"})
            g2 = IO.BudgetGuard(base / "budget" / "budget_state.json", M22.fake_caps())
            c = M.stage_a_core23(base, g2, M22.tf_by_label(tr), [], CASES, a2_plan=plan, resume=True)
            self.assertEqual([x["decision"] for x in c["rerun_decisions"]], ["rerun", "eligible_but_slot_used"])
            self.assertEqual(c["rerun_slot_check"], {"rerun_decisions_with_rerun": 1, "rerun_units_started": ["A2:d3_partial_FH_rerun1"]})
            slot = [e for e in M22.R21._jsonl(base / "stage_journal.jsonl") if e["unit"] == "RERUN_SLOT"]
            self.assertEqual((len(slot), slot[0]["repaired"]), (1, True))

    def test_same_body_attempts_are_distinct_on_the_real_branch(self):
        with tempfile.TemporaryDirectory() as td:
            st = {"g": 0}

            def pred(rec):
                if rec.get("role") == "G_full_history":
                    st["g"] += 1
                    return st["g"] == 2
                return False
            out = M.real_branch_scenario(Path(td), "L5", [M._proc("P1", http={"g_invalid_first": ("d4_hard_withdraw",)}, crash_pred=pred),
                                                          M._proc("P2")], [("d4_hard_withdraw", "FH")])
            rec = json.loads((Path(td) / "L5" / "attempt_reconciliation_after_process2.json").read_text(encoding="utf-8"))
            self.assertTrue(rec["checks"]["all"])
            grp = [g for g in rec["same_body_groups"] if len(g["attempt_ids"]) == 2]
            self.assertTrue(grp and grp[0]["distinct"] and grp[0]["each_has_one_ledger_row"])
            kinds = sorted(r["kind"] for r in rec["per_attempt"] if r["attempt_id"] in grp[0]["attempt_ids"])
            self.assertEqual(kinds, ["actual", "recovered_actual"])
            self.assertEqual(out["processes"][1]["http_sends"], 0)
            self.assertIsNone(os.environ.get("PLAZA_STEP2_REAL_API"))


class ManifestAndGateTest(unittest.TestCase):
    def test_manifest_v3_names_the_rules(self):
        if not M.PLAN_PATH.exists():
            self.skipTest("plan not saved")
        man = M.design_manifest()
        self.assertEqual(man["manifest_version"], "stage-a-design-manifest-v3")
        self.assertEqual((man["rerun_rule"]["version"], man["resume_rule"]["version"], man["attempt_rule"]["version"],
                          man["provenance_rule"]["version"], man["eval_reading"]["version"], man["o22_rule"]["version"]),
                         ("dialogue-rerun-v3", "stage-resume-v2", "attempt-id-v1", "reaction-provenance-v2", "eval-reading-v1", "o22-v2"))
        self.assertEqual(M.canon(man), M.canon(M.design_manifest()))

    def test_real_branch_refuses_without_approval(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(IO.NotApproved):
                M.run_stage_a_real23(Path(td) / "run", Path(td) / "missing_approval.json", "s2v23-A-x", "0" * 64, self._ledger(td))
            self.assertFalse((Path(td) / "run").exists())

    _ledger = LedgerAndResumeTest._ledger


if __name__ == "__main__":
    unittest.main()
