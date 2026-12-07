"""ステップ2 v2.2（2026-12-07、段階A前の局所修正）のテスト。API を使わない（偽の送信口・偽の http 関数だけ）。

python -m unittest tests.test_spatial_step2_pub22 -v（python-backend で、PLAZA_API_DISABLED=1 で実行）

対象（既存タスク IMP-04・05、RES-04・06・07・08 の局所修正）: 失敗の分類（failure-class-v1）と送信口の種類の対応、予約の入力上界と
上界超過での停止、再開時の未確定の試行の留保、送信口の想定外の例外の精算、生成器の失敗の分類を終了の記録まで保つこと、
対話の再実行（一時的な通信失敗だけ・全体で最大1回・予定順）、中断と再開（送り直さない・回収・未実行の保持）、反応の出所（①②③）と
時点別の判定可能範囲、私的入力の識別値の役割別監査、設計の写し v2、実 API の分岐（偽の http・台帳・承認ゲート）。
部品と経路の確認であり、実 LLM の性能・利用者役の忠実度・FH と RG の優劣は検証しない。
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.consensus_pub import llm_io as IO
from plaza_backend.consensus_pub.prompts import PROMPTS
from plaza_backend.consensus_pub.roles import LLMGenerator, LLMRoleAdapter, RoleCallFailed, validate_g_llm_output

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import spatial_step2_pub22 as M  # noqa: E402


def caps(**kw):
    c = {"approved_usd": 10.0, "max_attempts": 100, "max_output_tokens": 10 ** 6, "per_call_output_cap": 1000,
         "prices": {"m": {"input": 2.0, "output": 10.0}}}
    c.update(kw)
    return c


class FailureClassTest(unittest.TestCase):
    def t(self, *kinds):
        out = []
        for k in kinds:
            out.append({"kind": "format_invalid", "detail": k} if k in ("json", "schema") else {"kind": "transport", "transport_kind": k})
        return IO.classify_failure(out)

    def test_rule_table_fixed_before_checks(self):
        self.assertEqual(self.t("timeout", "http_5xx"), "transport_transient")
        self.assertEqual(self.t("http_429", "connection"), "transport_transient")
        self.assertEqual(self.t("http_408", "timeout"), "transport_transient")
        self.assertEqual(self.t("timeout", "json"), "mixed_transport_format")
        self.assertEqual(self.t("schema", "http_5xx"), "mixed_transport_format")
        self.assertEqual(self.t("json", "schema"), "format_invalid")
        self.assertEqual(self.t("timeout", "http_4xx"), "transport_auth_config")       # 認証・設定の不備が優先
        self.assertEqual(self.t("json", "no_api_key"), "transport_auth_config")
        self.assertEqual(self.t("transport_exception", "timeout"), "transport_other")
        self.assertEqual(IO.classify_failure([]), "none")

    def test_gated_transport_maps_status_and_exceptions(self):
        from plaza_backend.llm_client import APIError
        with tempfile.TemporaryDirectory() as td:
            ap = Path(td) / "a.json"
            ap.write_text(json.dumps({"approved_usd": 1, "approved_by": "t", "approved_at": "t", "quote": "t", "run_id_prefix": "x",
                                      "design_sha256": "d", "ledger_at_approval_usd": 0, "max_attempts": 1, "max_output_tokens_total": 1,
                                      "model": "m"}), encoding="utf-8")
            old = os.environ.get("PLAZA_STEP2_REAL_API")
            os.environ["PLAZA_STEP2_REAL_API"] = "x1"
            try:
                cases = [(APIError("http_error", "HTTP 429", status=429), "http_429", False),
                         (APIError("http_error", "HTTP 408", status=408), "http_408", True),
                         (APIError("http_error", "HTTP 503", status=503), "http_5xx", True),
                         (APIError("http_error", "HTTP 401", status=401), "http_4xx", False),
                         (APIError("not_configured", "disabled"), "not_configured", False),
                         (TimeoutError("timed out"), "timeout", True), (ConnectionResetError("reset"), "connection", True),
                         (ValueError("bad body"), "transport_exception", True)]
                for exc, kind, bu in cases:
                    def http(url, headers, payload, timeout, exc=exc):
                        raise exc
                    t = IO.ApprovalGatedChatTransport(ap, "x1", "d", http_fn=http, headers_fn=lambda: {})
                    with self.assertRaises(IO.TransportError) as cm:
                        t.send({"messages": []})
                    self.assertEqual((cm.exception.kind, cm.exception.billing_unknown), (kind, bu), exc)
            finally:
                if old is None:
                    os.environ.pop("PLAZA_STEP2_REAL_API", None)
                else:
                    os.environ["PLAZA_STEP2_REAL_API"] = old


class ReservationTest(unittest.TestCase):
    def test_upper_bound_is_at_least_bytes_and_estimate(self):
        req = IO.build_chat_request({"model": "m", "max_completion_tokens": 10}, "システム", {"x": "ベンチを木から2〜3m"})
        b = len(json.dumps(req["messages"], ensure_ascii=False).encode("utf-8"))
        self.assertGreaterEqual(IO.input_token_upper_bound(req), b)
        self.assertGreater(IO.input_token_upper_bound(req), IO.estimate_input_tokens(req))

    def test_bound_exceeded_stops_only_when_enabled(self):
        with tempfile.TemporaryDirectory() as td:
            g = IO.BudgetGuard(Path(td) / "s.json", caps(stop_on_bound_exceeded=True))
            rid, _ = g.reserve("m", 100, 1000)
            g.settle(rid, {"prompt_tokens": 150, "completion_tokens": 10})
            self.assertEqual(g.st["stopped"]["reason"], "bound_exceeded")
            with self.assertRaises(IO.BudgetStop):
                g.reserve("m", 100, 1000)
            g2 = IO.BudgetGuard(Path(td) / "s2.json", caps())
            rid, _ = g2.reserve("m", 100, 1000)
            g2.settle(rid, {"prompt_tokens": 150, "completion_tokens": 10})
            self.assertIsNone(g2.st["stopped"])

    def test_hold_open_on_resume(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.json"
            g = IO.BudgetGuard(p, caps())
            rid, w = g.reserve("m", 100, 1000, meta={"role": "P", "person": "A", "turn": "r1", "secret_like": "x"})
            g2 = IO.BudgetGuard(p, caps())                 # 再開（同じ上限）
            moved = g2.hold_open_on_resume()
            self.assertEqual(len(moved), 1)
            self.assertNotIn("secret_like", moved[0]["meta"])
            self.assertAlmostEqual(g2.st["held_usd"], w)
            self.assertEqual(g2.st["output_tokens"], 1000)
            self.assertEqual(g2.st["open"], {})
            self.assertEqual(g2.hold_open_on_resume(), [])


class AdapterFailureTest(unittest.TestCase):
    def test_unexpected_transport_exception_is_settled_held_and_logged(self):
        class Boom:
            name, real = "boom", False

            def send(self, request):
                raise ValueError("boom")
        with tempfile.TemporaryDirectory() as td:
            g = IO.BudgetGuard(Path(td) / "s.json", caps(prices={"gpt-6.2-sol": {"input": 2.0, "output": 10.0}}))
            log = IO.CallLog(Path(td) / "sup.jsonl", Path(td) / "pe.jsonl")
            ad = LLMRoleAdapter("G_full_history", Boom(), PROMPTS["G_full_history"], M.MODEL_CFG, validate_g_llm_output, call_log=log,
                                budget=g, input_tokens_fn=IO.input_token_upper_bound)
            gin = {"role": "G_full_history", "contract": "x", "proposal_id": "P001", "round": 1, "scene_public": {}, "public_history": [],
                   "proposals": []}
            with self.assertRaises(ValueError) as cm:
                ad.call(gin)
            self.assertEqual(str(cm.exception), "boom")
            self.assertEqual(g.st["open"], {})
            self.assertGreater(g.st["held_usd"], 0)
            rec = M.R21._jsonl(Path(td) / "sup.jsonl")
            self.assertEqual(rec[0]["status"], "exception")

    def test_generator_failure_class_reaches_the_session_end(self):
        case = {c["case_id"]: c for c in M.CASES.cases()}["d4_hard_withdraw"]
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "run"
            g = IO.BudgetGuard(base / "b.json", M.fake_caps())
            tf = M.tf_by_label({("d4_hard_withdraw_FH", "G_full_history"): {1: "timeout", 2: "json"}})
            sess, full, summ, d = M.run_a2_dialogue22(base, case, "FH", g, tf=tf)
            self.assertEqual(summ["end"], "technical_failure")
            self.assertEqual(summ["end_cause"]["final_class"], "mixed_transport_format")
            self.assertEqual(summ["end_cause"]["role"], "G_full_history")
            self.assertEqual([a.get("transport_kind") or a.get("detail") for a in summ["end_cause"]["attempts"]], ["timeout", "json"])
            snap = json.loads((d / "support" / "support_record.json").read_text(encoding="utf-8"))
            self.assertEqual(snap["end"]["failure"]["final_class"], "mixed_transport_format")
            self.assertFalse(M.rerun_eligible(summ))
        self.assertTrue(issubclass(RoleCallFailed, RuntimeError))
        self.assertIsNotNone(LLMGenerator)


class RerunAndResumeTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.d = Path(self.td.name)
        self.cases = {c["case_id"]: c for c in M.CASES.cases()}

    def tearDown(self):
        self.td.cleanup()

    def test_only_transient_and_once_in_the_whole_stage(self):
        tr = {("d3_partial_FH", "G_full_history"): {1: "timeout", 2: "http_5xx"},
              ("d4_hard_withdraw_FH", "G_full_history"): {1: "http_429", 2: "timeout"}}
        base = self.d / "two"
        g = IO.BudgetGuard(base / "b.json", M.fake_caps())
        c = M.stage_a_core22(base, g, M.tf_by_label(tr), [], self.cases, a2_plan=[("d3_partial", "FH"), ("d4_hard_withdraw", "FH")])
        self.assertEqual([x["decision"] for x in c["rerun_decisions"]], ["rerun", "eligible_but_slot_used"])
        self.assertEqual([x["rerun_of"] for x in c["reruns"]], ["d3_partial_FH"])
        for name, f in (("fmt", {1: "json", 2: "schema"}), ("auth", {1: "http_401", 2: "http_401"}), ("exc", {1: "exception"})):
            base = self.d / name
            g = IO.BudgetGuard(base / "b.json", M.fake_caps())
            c = M.stage_a_core22(base, g, M.tf_by_label({("d4_hard_withdraw_FH", "G_full_history"): f}), [], self.cases,
                                 a2_plan=[("d4_hard_withdraw", "FH")])
            self.assertEqual(c["rerun_decisions"][0]["decision"], "not_eligible", name)
            self.assertEqual(c["reruns"], [])

    def test_resume_after_in_flight_interruption_does_not_resend(self):
        base = self.d / "s2"
        cp = base / "b.json"
        g = IO.BudgetGuard(cp, M.fake_caps())
        tf = M.tf_p({("d4_hard_withdraw_FH", "G_full_history"): {1: "timeout", 2: "http_5xx"}, ("d4_hard_withdraw_FH_rerun1", "P1"): {2: "crash"}})
        with self.assertRaises(M.SimulatedCrash):
            M.stage_a_core22(base, g, tf, [], self.cases, a2_plan=[("d4_hard_withdraw", "FH")])
        with self.assertRaises(SystemExit):                    # 同じ記録先を再開以外で使わない
            M.stage_a_core22(base, IO.BudgetGuard(cp, M.fake_caps()), M.fake_tf, [], self.cases, a2_plan=[("d4_hard_withdraw", "FH")])
        sent = []
        g2 = IO.BudgetGuard(cp, M.fake_caps())
        c = M.stage_a_core22(base, g2, M._counting_tf(M.fake_tf, sent), [], self.cases, a2_plan=[("d4_hard_withdraw", "FH")], resume=True)
        self.assertEqual(sent, [])
        self.assertEqual(len(c["uncertain_attempts_held_now"]), 1)
        self.assertEqual([x["kind"] for x in c["interrupted"]], ["rerun"])
        self.assertIn("dialogue_remainder_after_interruption", [x["kind"] for x in c["not_run"]])
        k = M.consistency(base, cp)
        self.assertTrue(k["attempts_consistent"] and k["usd_consistent"], k)
        self.assertEqual(k["units_started_more_than_once"], [])
        c2 = M.stage_a_core22(base, IO.BudgetGuard(cp, M.fake_caps()), M._counting_tf(M.fake_tf, sent), [], self.cases,
                              a2_plan=[("d4_hard_withdraw", "FH")], resume=True)           # 2回目の再開でも同じ
        self.assertEqual(sent, [])
        self.assertEqual(c2["uncertain_attempts_held_now"], [])
        self.assertEqual([x["kind"] for x in c2["interrupted"]], ["rerun"])

    def test_resume_after_main_runs_the_pending_rerun_once(self):
        base = self.d / "s1"
        cp = base / "b.json"
        tr = {("d4_hard_withdraw_FH", "G_full_history"): {1: "timeout", 2: "http_5xx"}}
        with self.assertRaises(M.SimulatedCrash):
            M.stage_a_core22(base, IO.BudgetGuard(cp, M.fake_caps()), M.tf_by_label(tr), [], self.cases, a2_plan=[("d4_hard_withdraw", "FH")],
                             crash_at={"before_rerun:d4_hard_withdraw_FH"})
        sent = []
        c = M.stage_a_core22(base, IO.BudgetGuard(cp, M.fake_caps()), M._counting_tf(M.tf_by_label(tr), sent), [], self.cases,
                             a2_plan=[("d4_hard_withdraw", "FH")], resume=True)
        self.assertEqual(set(sent), {"d4_hard_withdraw_FH_rerun1"})
        self.assertEqual(len(c["reruns"]), 1)
        slot = [e for e in M.R21._jsonl(base / "stage_journal.jsonl") if e["unit"] == "RERUN_SLOT"]
        self.assertEqual(len(slot), 1)


class ProvenanceTest(unittest.TestCase):
    """保存済み v2.1 の d4 偽通信の記録を読む（変更しない）。"""

    def setUp(self):
        self.base = M.V21_FAKE_FINAL / "A2"
        if not self.base.exists():
            self.skipTest("saved v2.1 fake run not found")

    def test_round1_explicit_interpreted_and_end_judgement_are_separated(self):
        fh = M.provenance_from_saved(self.base / "d4_hard_withdraw_FH", "d4_hard_withdraw", "FH", M.ROOT)
        rg = M.provenance_from_saved(self.base / "d4_hard_withdraw_RG", "d4_hard_withdraw", "RG", M.ROOT)
        for pr in (fh, rg):
            r1 = [o for o in pr["observations"] if o["round"] == 1]
            self.assertEqual({o["explicit"] for o in r1}, {"none"})
            self.assertEqual({o["explicit_none_reason"] for o in r1}, {"no_reaction_field"})
            self.assertEqual({o["private"]["status"] for o in r1}, {"no_layout"})
        self.assertEqual({o["person"]: (o["end_judgement"], o["end_judgement_source"]) for o in fh["observations"] if o["round"] == 1},
                         {"A": ("no_response", "system_no_response"), "B": ("no_response", "system_no_response")})
        self.assertEqual({o["person"]: (o["end_judgement"], o["end_judgement_source"]) for o in rg["observations"] if o["round"] == 1},
                         {"A": ("hold", "i_interpreted"), "B": ("request_change", "i_interpreted")})
        self.assertEqual(fh["observations"][0]["interpreted"], "not_applicable_no_I")
        self.assertFalse(fh["o22"]["applicable"])
        self.assertTrue(rg["all_accept_by_proposal"]["P002"]["explicit_accept_all_same_pid"])

    def test_b_time_segments_and_undeterminable_without_withdrawal(self):
        rg = M.provenance_from_saved(self.base / "d4_hard_withdraw_RG", "d4_hard_withdraw", "RG", M.ROOT)
        seg = {o["proposal_id"]: o["private"]["segment"] for o in rg["observations"] if o["person"] == "B"}
        self.assertEqual(seg, {"P001": "before_withdrawal", "P002": "after_withdrawal"})
        snap = json.loads((self.base / "d4_hard_withdraw_RG" / "support" / "support_record.json").read_text(encoding="utf-8"))
        for e in snap["events"]:
            ev = e.get("event") or {}
            if ev.get("speaker") == "B":
                ev["text"] = "別の内容"
                if e.get("interpretation"):
                    e["interpretation"]["applied_ops"] = []
        tl, _ = M.timeline_for("d4_hard_withdraw", "B", snap)
        self.assertTrue(all(not v[1] for v in tl.values()))
        obs = [{"private": {"status": "undeterminable"}, "explicit": "accept", "policy_violation": None, "explicit_none_reason": None,
                "end_judgement": "accept", "end_judgement_source": "explicit"}]
        agg = M.aggregate_observations(obs)
        self.assertEqual(agg["private_satisfaction_rate"]["value"], "not_evaluated")
        self.assertEqual(agg["acceptance_policy"]["value"], "not_evaluated")
        self.assertEqual(agg["excluded_undeterminable"], 1)

    def test_o22_on_the_saved_fault_dialogue(self):
        pr = M.provenance_from_saved(self.base / "d4_hard_withdraw_RG_faults", "d4_hard_withdraw", "RG", M.ROOT)
        b = [x for x in pr["o22"]["items"] if x["event_id"] == "B-r1-1"][0]
        self.assertFalse(b["shown_to_p"])
        self.assertEqual(b["next_turn"], "r2")
        self.assertIs(b["record_recovered"], False)
        self.assertEqual(pr["o22"]["recovery_rate"], "0/1")


class ReactionKindsTest(unittest.TestCase):
    def test_each_missing_explicit_reason_and_no_next_turn(self):
        cases = {c["case_id"]: c for c in M.CASES.cases()}
        with tempfile.TemporaryDirectory() as td:
            r = M.reaction_kinds_scenario(Path(td), cases)
        self.assertTrue(r["ok"], r["observations"])
        self.assertEqual(r["o22_summary"]["no_next_turn"], 1)


class CanaryAuditTest(unittest.TestCase):
    def test_counts_by_role_and_unexpected_route(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            v = M.CANARY["value"]

            def rec(role, person, txt):
                content = json.dumps({"person_id": person, "x": txt}, ensure_ascii=False)
                return json.dumps({"role": role, "status": "received", "request": {"messages": [{"role": "system", "content": "s"},
                                                                                                {"role": "user", "content": content}]}},
                                  ensure_ascii=False)
            d = base / "A2" / "d3_partial_RG"
            (d / "user_role_and_evaluator_only").mkdir(parents=True)
            (d / "support").mkdir(parents=True)
            (d / "user_role_and_evaluator_only" / "calls.jsonl").write_text(rec("P", "A", v) + "\n" + rec("P", "B", "-") + "\n", encoding="utf-8")
            (d / "support" / "calls.jsonl").write_text(rec("I", None, "-") + "\n", encoding="utf-8")
            a = M.canary_audit(base)
            self.assertTrue(a["complete"])
            self.assertEqual(a["by_role"]["support_G_full_history"]["status"], "unobserved")
            (d / "support" / "calls.jsonl").write_text(rec("I", None, v) + "\n", encoding="utf-8")
            a = M.canary_audit(base)
            self.assertFalse(a["complete"])
            self.assertEqual(a["unexpected_detections"][0]["route"], "unexplained")


class ManifestAndRealBranchTest(unittest.TestCase):
    def setUp(self):
        if not M.TARGETS_PATH.exists() or not M.PLAN_PATH.exists():
            self.skipTest("v2.2 plan / targets not saved (run `plan` first)")
        from plaza_backend.config import load_config
        from plaza_backend.llm_client import Ledger
        self.td = tempfile.TemporaryDirectory()
        self.d = Path(self.td.name)
        self.env_old = os.environ.get("PLAZA_STEP2_REAL_API")
        self.ledger = Ledger(self.d / "ledger.jsonl", load_config()["api"])
        self.ledger.append({"run_id": "earlier", "cost_usd": 2.0, "completion_tokens": 0})
        self.case = {c["case_id"]: c for c in M.CASES.cases()}["d4_hard_withdraw"]

    def tearDown(self):
        if self.env_old is None:
            os.environ.pop("PLAZA_STEP2_REAL_API", None)
        else:
            os.environ["PLAZA_STEP2_REAL_API"] = self.env_old
        self.td.cleanup()

    def test_manifest_is_deterministic_and_names_the_rules(self):
        a, b = M.design_manifest(), M.design_manifest()
        self.assertEqual(M.canon(a), M.canon(b))
        self.assertEqual(a["rerun_rule"]["max_reruns"], 1)
        self.assertEqual(a["reservation"]["rule"], "bytes-upper-bound-v1")
        self.assertEqual(a["canary"]["case_id"], "d3_partial")
        self.assertIn("analysis/spatial_step2_pub22.py", a["source_sha256"])

    def approval(self, **kw):
        a = {"approved_usd": 3.0, "approved_by": "test", "approved_at": "2026-12-07", "quote": "test", "run_id_prefix": "s2v22-A-",
             "design_sha256": "d" * 64, "ledger_at_approval_usd": 2.0, "max_attempts": 300, "max_output_tokens_total": 300000,
             "model": M.MODEL_CFG["model"]}
        a.update(kw)
        p = self.d / "approval.json"
        p.write_text(json.dumps(a), encoding="utf-8")
        return p

    def http(self, crash_at=None, fail_g=False):
        sp = M.R.build_scene_public(self.case)
        r_g = M.R21.fake_fh_responder(sp)
        r_p = {p: M.R21.fake_p_responder(self.case, p) for p in self.case["public"]["persons"]}
        seen = []

        def http(url, headers, payload, timeout):
            seen.append(sorted(headers))
            n = len(seen)
            if crash_at and n == crash_at:
                raise M.SimulatedCrash("in flight")
            system, inp = payload["messages"][0]["content"], json.loads(payload["messages"][1]["content"])
            if system == PROMPTS["G_full_history"] and fail_g and not getattr(http, "g_done", False):
                http.g_fail = getattr(http, "g_fail", 0) + 1
                if http.g_fail <= 2:
                    raise TimeoutError("timed out")
            text = r_p[inp["person_id"]](payload, n) if system == PROMPTS["P"] else r_g(payload, n)
            return {"id": f"fakehttp-{n}", "model": payload["model"], "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": IO.estimate_input_tokens(payload), "completion_tokens": 40}}
        return http, seen

    def test_real_branch_ledger_uncertain_rows_and_no_resend(self):
        ap, base, rid = self.approval(), self.d / "run", "s2v22-A-t1"
        http, seen = self.http(crash_at=3)
        with self.assertRaises(IO.NotApproved):
            M.run_stage_a_real(base, ap, rid, "d" * 64, self.ledger, http_fn=http, headers_fn=lambda: {"Content-Type": "application/json"},
                               targets=[], a2_plan=[("d4_hard_withdraw", "FH")])
        os.environ["PLAZA_STEP2_REAL_API"] = rid
        with self.assertRaises(M.SimulatedCrash):
            M.run_stage_a_real(base, ap, rid, "d" * 64, self.ledger, http_fn=http, headers_fn=lambda: {"Content-Type": "application/json"},
                               targets=[], a2_plan=[("d4_hard_withdraw", "FH")])
        n_before = len(seen)
        res = M.run_stage_a_real(base, ap, rid, "d" * 64, self.ledger, http_fn=http, headers_fn=lambda: {"Content-Type": "application/json"},
                                 targets=[], a2_plan=[("d4_hard_withdraw", "FH")], resume=True)
        self.assertEqual(len(seen), n_before)                          # 中断した対話は送り直さない
        rows = [r for r in self.ledger.records() if r.get("run_id") == rid]
        self.assertEqual(sum(1 for r in rows if r.get("status") == "uncertain_interrupted"), 1)
        self.assertEqual(len(rows), n_before)                          # 送信ごとに1行（中断した送信は留保の行）
        self.assertGreater(rows[-1]["cost_reserved_usd"], 0)
        self.assertEqual(res["budget"]["caps"]["absolute_cap_usd"], 5.0)
        txt = (self.d / "ledger.jsonl").read_text(encoding="utf-8") + "".join(p.read_text(encoding="utf-8") for p in base.rglob("*.jsonl"))
        self.assertNotIn("Authorization", txt)
        with self.assertRaises(IO.CapsChanged):                       # 台帳の起点を変えた承認では再開できない
            M.run_stage_a_real(base, self.approval(ledger_at_approval_usd=2.5), rid, "d" * 64, self.ledger, http_fn=http,
                               headers_fn=lambda: {}, targets=[], a2_plan=[("d4_hard_withdraw", "FH")], resume=True)

    def test_real_branch_rerun_after_transient_g_failure(self):
        ap, base, rid = self.approval(), self.d / "run2", "s2v22-A-t2"
        os.environ["PLAZA_STEP2_REAL_API"] = rid
        http, seen = self.http(fail_g=True)
        res = M.run_stage_a_real(base, ap, rid, "d" * 64, self.ledger, http_fn=http, headers_fn=lambda: {"Content-Type": "application/json"},
                                 targets=[], a2_plan=[("d4_hard_withdraw", "FH")])
        self.assertEqual(res["A2"][0]["end_cause"]["final_class"], "transport_transient")
        self.assertEqual([x["end"] for x in res["reruns"]], ["agreed"])
        held = [r for r in self.ledger.records() if r.get("run_id") == rid and r.get("cost_reserved_usd")]
        self.assertEqual(len(held), 2)                                 # タイムアウト2試行は課金不明として留保


if __name__ == "__main__":
    unittest.main()
