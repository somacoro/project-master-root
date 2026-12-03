"""次版 v15-dev の無料確認（実通信なし。偽の通信は LLMClient の transport に差し替え、台帳は一時ファイル）。
解釈器 v6 の生応答の解析・検証 → 状態の記録・適用 → 保存・復元 → A／B の入力の生成と応答の検証までを、実際の関数で通す。
これは処理の接続と仕様上の動作の確認で、実 LLM の言語理解や提案方式の有効性の確認ではない。"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend import distance_pref as DP
from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.geometry import validate_scene
from plaza_backend.nextver import lang as NL
from plaza_backend.nextver import selector as SEL
from plaza_backend.nextver import stated as SD
from plaza_backend.nextver.session import SessionServiceV15, apply_profile_v15
from plaza_backend.selectors import SelectorError

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
from nextver_fake_llm import FakeV15                      # noqa: E402

DV = BACKEND_ROOT.parent / "doc" / "research" / "distance_v1"
SESS = DV / "dist-C2-t0" / "sessions" / "R1__sim-303-0__history_llm__t0"
SCENE = json.loads((SESS / "initial_scene.json").read_text(encoding="utf-8"))


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = {k: os.environ.get(k) for k in ("PLAZA_API_LEDGER", "PLAZA_API_DISABLED")}
        os.environ["PLAZA_API_LEDGER"] = str(Path(self.tmp.name) / "ledger.jsonl")
        os.environ["PLAZA_API_DISABLED"] = "1"
        self.cfg = apply_profile_v15(load_config(BACKEND_ROOT / "config" / "config_v15_dev.json"), "evaluation_sol", run_id="nv-test")

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def svc(self, fake):
        return SessionServiceV15(self.cfg, data_dir=Path(self.tmp.name) / "s", transport=fake, api_key="fake-not-real")

    def session(self, svc, cond, sid="t1"):
        return svc.create_session(copy.deepcopy(SCENE), session_id=sid, selection_condition=cond)["session_id"]

    @staticmethod
    def say(svc, sid, text, sel, rev, rid=None):
        return svc.propose(sid, {"utterance": text, "selected_ids": sel, "base_scene_revision": rev, **({"request_id": rid} if rid else {})})


# ---------------------------------------------------------------- 1. 意味・単位・数値範囲と原文の対応
class Validate(unittest.TestCase):
    def v(self, items, u, retract=None):
        return NL.validate_stated({"stated_distances": items, "stated_retract": retract}, u, SCENE, ["bench-001"])

    def item(self, kind, vt, a=None, b=None, span="", unit="m", direction=None, scope=None):
        return {"kind": kind, "value": {"type": vt, "a": a, "b": b, "unit": unit, "direction": direction}, "source_span": span,
                "target_ids": ["bench-001"], "reference_id": None, "scope": scope or {"objects": "unknown", "duration": "unknown"}}

    def test_values_must_match_span(self):
        u = "木の幹から3〜4mくらいが普段からの好みです。"
        ok = self.v([self.item("preferred_band", "range", 3, 4, "木の幹から3〜4mくらいが普段からの好み",
                               scope={"objects": "unknown", "duration": "lasting", "source_span": "普段"})], u)
        self.assertEqual(len(ok["stated"]), 1)
        self.assertEqual(ok["stated"][0]["value"]["a_m"], 3.0)
        self.assertEqual(ok["stated"][0]["scope"]["duration"], "lasting")
        bad = self.v([self.item("preferred_band", "range", 3, 5, "木の幹から3〜4mくらい")], u)           # 5 は原文に無い
        self.assertEqual(bad["stated_drops"][0]["reasons"], ["value_not_in_span"])
        nospan = self.v([self.item("preferred_band", "range", 3, 4, "3〜4mが好き")], u)                 # 抜き出しが発話に無い
        self.assertIn("span_not_in_utterance", nospan["stated_drops"][0]["reasons"])

    def test_units_and_order_and_domain(self):
        u = "ベンチは木から350cm以上離してください。"
        cm = self.v([self.item("operation_target", "at_least", 350, None, "木から350cm以上", unit="cm")], u)
        self.assertAlmostEqual(cm["stated"][0]["value"]["a_m"], 3.5)
        mism = self.v([self.item("operation_target", "at_least", 350, None, "木から350cm以上", unit="m")], u)
        self.assertIn("unit_mismatch", mism["stated_drops"][0]["reasons"])
        u2 = "4〜3mくらいにしてください。"
        sw = self.v([self.item("operation_target", "range", 4, 3, "4〜3mくらい")], u2)
        self.assertEqual((sw["stated"][0]["value"]["a_m"], sw["stated"][0]["value"]["b_m"]), (3.0, 4.0))
        u3 = "木から40mくらい離して"
        self.assertIn("out_of_domain", self.v([self.item("operation_target", "point", 40, None, "木から40mくらい")], u3)["stated_drops"][0]["reasons"])

    def test_types_and_scope_evidence(self):
        u = "もう少し木に近づけてください。距離は特にこだわりません。"
        r = self.v([self.item("relative_wish", "delta", span="もう少し木に近づけて"),                       # 向きが無い
                    self.item("relative_wish", "delta", span="もう少し木に近づけて", direction="closer"),
                    self.item("no_preference", "none", span="距離は特にこだわりません"),
                    self.item("preferred_band", "delta", span="もう少し木に近づけて", direction="closer")], u)
        self.assertEqual([d["reasons"] for d in r["stated_drops"]], [["delta_without_direction"], ["value_type_mismatch:delta"]])
        self.assertEqual([x["kind"] for x in r["stated"]], ["relative_wish", "no_preference"])
        u2 = "このベンチは3〜4mがいいです。"
        sc = self.v([self.item("preferred_band", "range", 3, 4, "3〜4mがいい", scope={"objects": "this_object", "duration": "lasting",
                                                                                  "source_span": "普段"})], u2)      # 範囲の根拠が発話に無い
        self.assertEqual((sc["stated"][0]["scope"]["objects"], sc["stated"][0]["scope"]["duration"]), ("unknown", "unknown"))
        op = self.v([self.item("operation_target", "point", 4, None, "3〜4mがいい".replace("3〜", ""),
                               scope={"objects": "unknown", "duration": "lasting", "source_span": "このベンチは"})], u2)
        self.assertEqual(op["stated"][0]["scope"]["duration"], "this_request")       # 操作目標はその要求だけ

    def test_multiple_meanings_one_utterance(self):
        u = "普段は3〜4mが好きだが、今日はこのベンチだけ6m以上にして。"
        r = self.v([self.item("preferred_band", "range", 3, 4, "普段は3〜4mが好き", scope={"objects": "unknown", "duration": "lasting", "source_span": "普段"}),
                    self.item("operation_target", "at_least", 6, None, "今日はこのベンチだけ6m以上",
                              scope={"objects": "this_object", "duration": "this_request", "exception": True, "source_span": "今日はこのベンチだけ"})], u)
        self.assertEqual([x["kind"] for x in r["stated"]], ["preferred_band", "operation_target"])
        st, dp = SD.new_state(SD.settings({})), DP.new_state(DP.settings({}))
        made = SD.record(st, dp, DP.settings({}), r["stated"], request_id="r1", turn=1, utterance=u, task_id="t001", family_id=None,
                         scene=SCENE, selected_ids=["bench-001"], reference_id="tree-001", extractor="test")
        self.assertEqual(len({m["observation_id"] for m in made}), 1)                 # 1 つの観測（独立した2観測ではない）
        self.assertEqual(len(st["observations"]), 1)
        self.assertEqual(made[1]["scope"]["exception"], True)


# ---------------------------------------------------------------- 2〜4. 対象・参照木・系列・期限、持ち越し、撤回・置換・課題終了
def _rec(st, dp, kind, vt, a, b, scope, rid, task="t001", fam=None, target="bench-001", span="x"):
    v = {"kind": kind, "source_span": span, "value": {"type": vt, "a": a, "b": b, "unit": "m", "direction": None, "a_m": a, "b_m": b},
         "target_ids": [target], "reference_id": None, "scope": scope}
    return SD.record(st, dp, DP.settings({}), [v], request_id=rid, turn=1, utterance=span, task_id=task, family_id=fam, scene=SCENE,
                     selected_ids=[target], reference_id="tree-001", extractor="test")[0]


class Applicability(unittest.TestCase):
    def setUp(self):
        self.st, self.dp = SD.new_state(SD.settings({})), DP.new_state(DP.settings({}))

    def ctx(self, rid, target="bench-002", task="t001", fam=None):
        return {"target_id": target, "target_type": "bench", "reference_id": "tree-001", "task_id": task, "family_id": fam, "request_id": rid}

    def test_operation_target_not_carried_over(self):
        op = _rec(self.st, self.dp, "operation_target", "range", 3, 4, {"objects": "unknown", "duration": "this_request"}, "r1")
        SD.patch_family(self.st, self.dp, "r1", "rf001")
        self.assertEqual(SD.applicability(op, self.ctx("r2", "bench-001", fam="rf001"))[0], "applicable")       # 同じ系列の続き
        self.assertEqual(SD.applicability(op, self.ctx("r3", "bench-002", fam=None)), ("not_applicable", "operation_target_of_other_request"))
        self.assertEqual(SD.current_request_info(self.st, self.ctx("r3"))["operation_targets"], [])
        state = SD.selection_state(self.st, self.dp, DP.settings({}), self.ctx("r3"))
        self.assertEqual(state["stated_by_user"], [])
        self.assertEqual(state["not_applicable"][0]["reason"], "operation_target_of_other_request")

    def test_scope_axes_and_unknown_vs_no_preference(self):
        gen = _rec(self.st, self.dp, "preferred_band", "range", 3, 4, {"objects": "all_benches", "duration": "lasting"}, "r1")
        unk = _rec(self.st, self.dp, "preferred_band", "range", 5, 6, {"objects": "unknown", "duration": "unknown"}, "r2")
        obj = _rec(self.st, self.dp, "preferred_band", "range", 1.5, 2.5, {"objects": "this_object", "duration": "lasting"}, "r3")
        nop = _rec(self.st, self.dp, "no_preference", "none", None, None, {"objects": "all_benches", "duration": "this_task"}, "r4", target="bench-002")
        c = self.ctx("r9")
        self.assertEqual(SD.applicability(gen, c), ("applicable", "scope_all_benches_lasting"))
        self.assertEqual(SD.applicability(unk, c), ("held", "scope_unknown"))
        self.assertEqual(SD.applicability(obj, c), ("not_applicable", "other_object"))
        self.assertEqual(SD.applicability(nop, c)[0], "applicable")
        self.assertEqual(SD.applicability(nop, self.ctx("r9", task="t002"))[1], "other_task")
        s = SD.selection_state(self.st, self.dp, DP.settings({}), c)
        self.assertEqual({x["meaning"] for x in s["stated_by_user"]}, {"preferred_band", "no_preference"})
        self.assertEqual([x["kind"] for x in s["uncertain"]], ["stated_scope_unknown"])

    def test_acceptance_scope_expiry_consistent(self):
        obj = _rec(self.st, self.dp, "acceptance_statement", "range", 3, 4, {"objects": "this_object", "duration": "lasting"}, "r1",
                   target="bench-002")
        gen = _rec(self.st, self.dp, "acceptance_statement", "range", 2, 5, {"objects": "all_benches", "duration": "lasting"}, "r2")
        tsk = _rec(self.st, self.dp, "acceptance_statement", "range", 2.5, 4.5, {"objects": "all_benches", "duration": "this_task"}, "r3")
        self.assertEqual((obj["dp_evidence_ids"], obj["interval_evidence"]), ([], "not_derived:scope_not_representable_in_v1.1"))
        self.assertEqual(gen["interval_evidence"], "derived:general")
        self.assertEqual(tsk["interval_evidence"], "derived:task")
        DP.end_task(self.dp, "t001", "end")                       # v14 の reset_task と同じ順（v1.1 の証拠 → 言明）
        SD.end_task(self.st, "t001", "end")
        status = lambda it: {e["status"] for e in self.dp["evidence"] if e["evidence_id"] in it["dp_evidence_ids"]}
        self.assertEqual((gen["status"], status(gen)), ("active", {"active"}))           # 一般: 両方残る
        self.assertEqual((tsk["status"], status(tsk)), ("task_ended", {"task_ended"}))   # 課題限定: 両方失効
        self.assertEqual(obj["status"], "active")                                        # 対象限定＋lasting: 言明だけ（区間の証拠は作らない）
        c2 = self.ctx("r9", target="bench-002", task="t002")
        self.assertEqual(SD.applicability(obj, c2), ("applicable", "scope_this_object_lasting"))
        self.assertEqual(SD.applicability(obj, self.ctx("r9", target="bench-001", task="t002"))[1], "other_object")
        s = SD.selection_state(self.st, self.dp, DP.settings({}), c2)
        self.assertIn([3, 4], [x.get("range_m") for x in s["stated_by_user"]])
        self.assertNotIn(obj["statement_id"], [x.get("statement_id") for x in s["estimated_boundaries"]["sources"]])

    def test_operation_target_check_rules(self):
        op = _rec(self.st, self.dp, "operation_target", "point", 4, None, {"objects": "unknown", "duration": "this_request"}, "r1")
        info = SD.current_request_info(self.st, self.ctx("r1", target="bench-001"))["operation_targets"][0]
        self.assertEqual((info["type"], info["value_m"]), ("point", 4))
        self.assertTrue(SD.satisfies_target(4.5, info))
        self.assertFalse(SD.satisfies_target(4.51, info))                                # 概数の許容幅 ±0.5m（結果を見る前に固定）
        self.assertTrue(SD.satisfies_target(3.5, {"type": "range", "range_m": [3, 4]}))
        self.assertFalse(SD.satisfies_target(2.9, {"type": "at_least", "value_m": 3}))
        import nextver_fixed_history as FH
        common = {"current_request": {"structured": {"target_ids": ["bench-001"], "operation_targets": [info]}},
                  "candidates": [{"candidate_id": "c0", "targets": {"bench-001": {"distance_to_reference_tree_m": 2.0}}},
                                 {"candidate_id": "c1", "targets": {"bench-001": {"distance_to_reference_tree_m": 4.2}}}]}
        self.assertEqual(FH.instruction_check(common, "c0")["op_target_status"], "violated")
        self.assertEqual(FH.instruction_check(common, "c1")["op_target_status"], "satisfied")
        common["candidates"].pop()
        self.assertEqual(FH.instruction_check(common, "c0")["op_target_status"], "unhandled_no_candidate_satisfies")

    def test_supersede_retract_end_task_and_acceptance(self):
        a = _rec(self.st, self.dp, "preferred_band", "range", 3, 4, {"objects": "all_benches", "duration": "lasting"}, "r1")
        b = _rec(self.st, self.dp, "preferred_band", "range", 2, 3, {"objects": "all_benches", "duration": "lasting"}, "r2")
        self.assertEqual((a["status"], a["superseded_by"], b["supersedes"]), ("superseded", b["statement_id"], [a["statement_id"]]))
        acc = _rec(self.st, self.dp, "acceptance_statement", "range", 2.5, 4, {"objects": "all_benches", "duration": "this_task"}, "r3")
        self.assertEqual(len(acc["dp_evidence_ids"]), 2)                    # 両端を受容（1 つの観測）
        est = SD.estimated_boundaries(self.dp, DP.settings({}), self.ctx("r9"))
        self.assertEqual(est["status"], "both_sides_constrained")
        self.assertEqual(est["boundary_hypotheses_m"]["U_range"], [4.0, 15.0])     # 範囲の外を不適と推定しない（U の上側は区切られない）
        self.assertEqual(est["boundary_hypotheses_m"]["L_range"], [0.0, 2.5])
        self.assertEqual(SD.retract(self.st, self.dp, {"kind": "acceptance_statement"}, "r4"), [acc["statement_id"]])
        self.assertTrue(all(e["status"] == "retracted" for e in self.dp["evidence"] if e["evidence_id"] in acc["dp_evidence_ids"]))
        t = _rec(self.st, self.dp, "preferred_band", "range", 5, 6, {"objects": "all_benches", "duration": "this_task"}, "r5")
        ended = SD.end_task(self.st, "t001", "r6")
        self.assertIn(t["statement_id"], ended)
        self.assertNotIn(b["statement_id"], ended)                          # 一般は残す
        self.assertEqual(SD.applicability(t, self.ctx("r7", task="t002"))[1], "task_ended")


# ---------------------------------------------------------------- 実際の経路（解釈器 v6 → セッション → A／B）
class SessionPath(Env):
    def test_end_to_end_save_restore_and_priority(self):
        fake = FakeV15(policy="state_band")
        svc = self.svc(fake)
        sid = self.session(svc, "llm_B_state")
        r = self.say(svc, sid, "まずこのベンチを、木の幹から3〜4mくらい離してください。", ["bench-001"], 0)
        self.assertEqual(r["status"], "proposed")
        cur = json.loads(fake.payloads[-1]["payload"]["messages"][1]["content"])["current_request"]["structured"]
        self.assertEqual(cur["operation_targets"][0]["value"], "3〜4m")       # 今回の操作目標は A・B 共通の current_request
        self.assertIn("今回の指示は、過去の好みより優先します", fake.payloads[-1]["payload"]["messages"][0]["content"])
        svc.feedback(sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": "accept", "request_id": "fb1"})
        r = self.say(svc, sid, "木の幹から3〜4mくらいが普段からの好みで、ほかのベンチも同じです。", ["bench-002"], 1)
        self.assertEqual(r["status"], "knowledge_recorded")
        r = self.say(svc, sid, "こっちのベンチも、いい感じに配置してもらえますか？", ["bench-002"], 1)
        p = r["proposal"]
        st = p["selection"]["meta"]["b_state_snapshot"]
        self.assertEqual([x["value"] for x in st["stated_by_user"]], ["3〜4m"])
        self.assertEqual(st["not_applicable"][0]["meaning"], "operation_target")
        d = SEL.candidate_descriptions_v2([{"candidate_id": "x", "scene": p["scene"], "moved_m": 0.0}], ["bench-002"], "tree-001")[0]
        self.assertTrue(3 <= d["targets"]["bench-002"]["distance_to_reference_tree_m"] <= 4)
        self.assertEqual(validate_scene(p["scene"]), [])                       # 幾何制約（候補は計画器が生成したもののまま）
        self.assertIn(p["selection"]["candidate_id"], p["candidate_ids"])
        before = copy.deepcopy(svc.state(sid)["preference_state"]["stated"])
        svc2 = self.svc(FakeV15())                                             # 保存・復元（新しいサービスがファイルから読む）
        self.assertEqual(svc2.state(sid)["preference_state"]["stated"], before)
        self.assertEqual(svc2.state(sid)["preference_state"]["selection_condition"], "llm_B_state")

    def test_task_end_expires_non_lasting_and_retract(self):
        fake = FakeV15()
        svc = self.svc(fake)
        sid = self.session(svc, "llm_A_history")
        self.say(svc, sid, "今回の展示だけ、ほかのベンチも木から5〜6mにしたいです。", ["bench-001"], 0)
        self.say(svc, sid, "木の幹から3〜4mくらいが普段からの好みです。", ["bench-001"], 0)
        items = svc.state(sid)["preference_state"]["stated"]["items"]
        self.assertEqual([(i["source_kind"], i["scope"]["duration"]) for i in items], [("preferred_band", "this_task"), ("preferred_band", "lasting")])
        r = svc.reset_task(sid, request_id="end1")
        self.assertEqual(r["stated_ended"], [items[0]["statement_id"]])
        items = svc.state(sid)["preference_state"]["stated"]["items"]
        self.assertEqual([i["status"] for i in items], ["task_ended", "active"])
        self.say(svc, sid, "さっきの距離の好みは取り消します。", ["bench-001"], 0)
        self.assertEqual(svc.state(sid)["preference_state"]["stated"]["items"][1]["status"], "retracted")

    def test_ab_inputs_identical_except_state(self):
        payloads = {}
        for cond in ("llm_A_history", "llm_B_state"):
            fake = FakeV15(policy="first")
            svc = self.svc(fake)
            sid = self.session(svc, cond, sid=cond)
            r = self.say(svc, sid, "まずこのベンチを、木の幹から3〜4mくらい離してください。", ["bench-001"], 0, rid="q1")
            svc.feedback(sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": "accept", "request_id": "fb1"})
            self.say(svc, sid, "木の幹から3〜4mくらいが普段からの好みで、ほかのベンチも同じです。", ["bench-002"], 1, rid="q2")
            self.say(svc, sid, "こっちのベンチも、いい感じに配置してもらえますか？", ["bench-002"], 1, rid="q3")
            payloads[cond] = [x["payload"] for x in fake.payloads if x["role"] == "ab_selector"][-1]
        pa, pb = payloads["llm_A_history"], payloads["llm_B_state"]
        same, diff = SEL.payloads_differ_only_in_state(pa, pb)
        self.assertTrue(same, diff)
        ua, ub = (json.loads(p["messages"][1]["content"]) for p in (pa, pb))
        self.assertIsNone(ua["preference_state"])
        self.assertEqual(ub["preference_state"]["stated_by_user"][0]["value"], "3〜4m")
        self.assertEqual([c["candidate_id"] for c in ua["candidates"]], [c["candidate_id"] for c in ub["candidates"]])
        self.assertEqual({k: pa[k] for k in pa if k != "messages"}, {k: pb[k] for k in pb if k != "messages"})   # 生成設定も同じ

    def test_invalid_id_network_and_failures_are_recorded(self):
        svc = self.svc(FakeV15(policy="invalid_once"))
        sid = self.session(svc, "llm_B_state")
        r = self.say(svc, sid, "このベンチをいい感じに配置して", ["bench-002"], 0)
        self.assertEqual(r["status"], "proposed")
        self.assertEqual(r["proposal"]["selection"]["meta"]["attempts"], 2)
        self.assertTrue(r["proposal"]["selection"]["meta"]["errors"][0].startswith("invalid_candidate_id"))
        svc = self.svc(FakeV15(policy="invalid_always"))
        sid = self.session(svc, "llm_A_history", sid="t2")
        r = self.say(svc, sid, "このベンチをいい感じに配置して", ["bench-002"], 0)
        self.assertEqual((r["status"], r["error"]["code"]), ("failed", "invalid_candidate_id"))   # 黙って別方式に切り替えない
        self.assertEqual(svc.state(sid)["scene"]["scene_revision"], 0)
        svc = self.svc(FakeV15(faults={1: "network", 2: "network", 3: "network"}))
        sid = self.session(svc, "llm_B_state", sid="t3")
        r = self.say(svc, sid, "木の幹から3〜4mくらいが普段からの好みです。", ["bench-002"], 0)
        self.assertEqual((r["status"], r["error"]["code"]), ("failed", "provider_error"))
        self.assertEqual(svc.state(sid)["preference_state"]["stated"]["items"], [])      # 抽出の失敗で状態を変えない

    def test_drops_and_no_estimate_are_distinguished(self):
        svc = self.svc(FakeV15(faults={1: "bad_number"}))
        sid = self.session(svc, "llm_B_state")
        self.say(svc, sid, "木の幹から3〜4mくらいが普段からの好みです。", ["bench-002"], 0)
        r = self.say(svc, sid, "このベンチをいい感じに配置して", ["bench-002"], 0)
        st = r["proposal"]["selection"]["meta"]["b_state_snapshot"]
        self.assertEqual(st["stated_by_user"], [])
        self.assertEqual([x["kind"] for x in st["uncertain"]], ["extraction_dropped"])     # 抽出・検証の失敗は「情報なし」と分ける
        self.assertEqual(st["uncertain"][0]["reasons"], ["value_not_in_span"])
        svc = self.svc(FakeV15())
        sid = self.session(svc, "llm_B_state", sid="t2")
        r = self.say(svc, sid, "このベンチをいい感じに配置して", ["bench-002"], 0)
        st = r["proposal"]["selection"]["meta"]["b_state_snapshot"]
        self.assertEqual((st["counts"]["stated_applicable"], st["counts"]["uncertain"], st["estimated_boundaries"]["status"]),
                         (0, 0, "no_applicable_evaluation"))                                   # 根拠なしは正常な未推定

    def test_selector_not_configured_refuses(self):
        cfg = load_config(BACKEND_ROOT / "config" / "config_v15_dev.json")
        svc = SessionServiceV15(cfg, data_dir=Path(self.tmp.name) / "n")
        with self.assertRaises(SelectorError):
            svc.create_session(copy.deepcopy(SCENE), session_id="x", selection_condition="llm_B_state")


# ---------------------------------------------------------------- 固定履歴の再構成（記録 C2 の 1 対話、偽の通信）
class FixedHistory(Env):
    def test_replay_uses_only_observations_before_opportunity(self):
        import nextver_fixed_history as FH
        import csv
        rows = {r["dialog_id"]: r for r in csv.DictReader(open(DV / "dist-C2-t0" / "dialogs.csv", encoding="utf-8-sig"))}
        row = rows["R1/sim-303-0/history_llm/t0"]
        o1, o2 = row["task1_opportunity_request_id"], row["task2_opportunity_request_id"]
        svc = self.svc(FakeV15())
        snaps, log = FH.replay(svc, SESS, {o1, o2}, ["a", "b"])
        self.assertEqual(log["failures"], [])
        ev = FH._events(SESS)
        dlg = json.loads((SESS / "committed_scene.json").read_text(encoding="utf-8"))["preference_state"]["dialogue"]
        users = [d for d in dlg if d["role"] == "user"]
        utt = {e["request_id"]: e["utterance"] for e in ev if e["event_type"] == "utterance_received"}
        order = [e["request_id"] for e in ev if e["event_type"] == "utterance_received"]
        for rid in (o1, o2):
            tn = users[order.index(rid)]["turn"]              # 対話履歴での機会の発話の手番
            s = snaps[rid]
            self.assertEqual(s["common"]["dialogue_history"][-1]["text"], utt[rid])
            self.assertEqual(len(s["common"]["dialogue_history"]), tn)                 # 機会の発話までの記録だけ
            cg = next(e for e in ev if e["event_type"] == "candidates_generated" and e["request_id"] == rid)
            self.assertEqual([c["candidate_id"] for c in s["common"]["candidates"]], [c["candidate_id"] for c in cg["candidates"]])
            turns = [x["turn"] for x in s["state"]["stated_by_user"] + s["state"]["not_applicable"]]
            self.assertTrue(all(t <= tn for t in turns))                               # 後続の発話を使わない
            self.assertTrue(all(p["description_turn"] is not None and p["description_turn"] < tn for p in s["common"]["presented_proposals"]))
            sel = svc.ab_selector()
            self.assertTrue(SEL.payloads_differ_only_in_state(sel.api_payload(s["common"], None), sel.api_payload(s["common"], s["state"]))[0])
        st2 = snaps[o2]["state"]
        self.assertEqual(st2["estimated_boundaries"]["status"], "both_sides_constrained")   # 記録の確認（dq001）へ回答「普段」が対応した
        self.assertEqual([x["value"] for x in st2["stated_by_user"]], ["3〜4m"])

    def test_cli_run_two_cases_fake(self):
        import nextver_fixed_history as FH
        cases = Path(self.tmp.name) / "cases.json"
        FH.select_cases([DV / "dist-C2-t0"], cases)
        c = json.loads(cases.read_text(encoding="utf-8"))
        self.assertTrue(c["cases"])
        ids = ",".join(x["case_id"] for x in c["cases"][:2])
        out = Path(self.tmp.name) / "fh"
        FH.main(["run", "--cases", str(cases), "--out-dir", str(out), "--fake", "--only", ids, "--repeats", "1"])
        rep = FH.report(out)
        self.assertEqual(rep["cells"]["by_status"].get("ok"), 6)                       # 2 事例 × A・B・D × 1 回（予定は全事例）
        self.assertEqual(rep["cells"]["planned"], len(c["cases"]) * 3)
        self.assertEqual(rep["pairs"]["complete_pair"], 2)
        snaps = [json.loads(l) for l in open(out / "snapshots.jsonl", encoding="utf-8")]
        self.assertTrue(all(all(x["only_state_differs"].values()) for x in snaps))
        meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
        self.assertTrue(meta["fake"])
        calls = [json.loads(l) for l in open(out / "api_calls.jsonl", encoding="utf-8")]
        self.assertTrue(calls and all(r["transport"] and "request" in r["transport"] for r in calls))   # 送受信の本文を call_id と対応づけて追記
        self.assertFalse(any("Authorization" in json.dumps(r) or "fake-not-real" in json.dumps(r) for r in calls))   # 認証情報は残さない
        sel_calls = [r for r in calls if r["ledger"].get("purpose") == "ab_select"]
        self.assertTrue(all(r["ledger"].get("cell") and r["ledger"].get("case_id") for r in sel_calls))
        os.environ.pop("PLAZA_API_DISABLED", None)
        b = Path(self.tmp.name) / "budget.json"
        fz = Path(self.tmp.name) / "freeze.json"
        FH.write_freeze(fz, cases)
        appr = {"dev_diagnosis": {"approved_usd": 5.0, "ledger_at_approval_usd": 0.0, "max_calls_total": 8000, "max_output_tokens_total": 1200000}}
        for budget, why in (({"approvals": {}}, "承認"), ({"approvals": appr}, "レビュー")):       # 承認が無い／エージェントのレビューの記録が無い
            b.write_text(json.dumps(budget), encoding="utf-8")
            with self.assertRaises(SystemExit) as cm:
                FH.main(["run", "--cases", str(cases), "--out-dir", str(out / "r"), "--budget", str(b), "--freeze", str(fz)])
            self.assertIn(why, str(cm.exception))
        b.write_text(json.dumps({"approvals": appr, "reviews": {"dev_diagnosis_agent_spec_review": {"by": "agent", "basis": "x"}}}), encoding="utf-8")
        fz2 = Path(self.tmp.name) / "freeze2.json"
        FH.write_freeze(fz2, cases)
        d = json.loads(fz2.read_text(encoding="utf-8"))
        d["prompts"]["sel-ab-v2"] = "changed"
        fz2.write_text(json.dumps(d), encoding="utf-8")
        with self.assertRaises(SystemExit) as cm:                                     # 凍結と一致しなければ止まる
            FH.main(["run", "--cases", str(cases), "--out-dir", str(out / "r"), "--budget", str(b), "--freeze", str(fz2)])
        self.assertIn("凍結", str(cm.exception))

    def test_budget_cap_stops_run_and_saves_partial(self):
        import nextver_fixed_history as FH
        cases = Path(self.tmp.name) / "cases.json"
        FH.select_cases([DV / "dist-C2-t0"], cases)
        orig = FH.apply_profile_v15

        def tiny(cfg, profile, run_id=None):
            c = orig(cfg, profile, run_id=run_id)
            c["api"]["max_calls_total"] = 5                     # 偽の通信でも台帳の上限で止まることを確かめる
            return c
        FH.apply_profile_v15 = tiny
        try:
            out = Path(self.tmp.name) / "fh_cap"
            FH.main(["run", "--cases", str(cases), "--out-dir", str(out), "--fake", "--repeats", "1"])
        finally:
            FH.apply_profile_v15 = orig
        meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
        self.assertFalse(meta["complete"])
        self.assertIn("上限", meta["stopped"]["reason"])
        self.assertTrue((out / "plan.json").exists() and (out / "api_calls.jsonl").exists())

    def test_resume_does_not_rebill_and_input_mismatch_stops(self):
        import nextver_fixed_history as FH
        cases = Path(self.tmp.name) / "cases.json"
        FH.select_cases([DV / "dist-C2-t0"], cases)
        c = json.loads(cases.read_text(encoding="utf-8"))
        ids = ",".join(x["case_id"] for x in c["cases"][:2])
        out = Path(self.tmp.name) / "fh_resume"
        argv = ["run", "--cases", str(cases), "--out-dir", str(out), "--fake", "--only", ids, "--repeats", "1"]
        FH.main(argv)
        n1 = len(open(out / "api_calls.jsonl", encoding="utf-8").readlines())
        sel1 = open(out / "selections.jsonl", encoding="utf-8").read()
        FH.main(argv)                                                                  # 再開: 完了セルは再課金・上書きしない
        self.assertEqual(len(open(out / "api_calls.jsonl", encoding="utf-8").readlines()), n1)
        self.assertEqual(open(out / "selections.jsonl", encoding="utf-8").read(), sel1)
        with self.assertRaises(SystemExit):                                            # 予定（反復数）を実行中に変えない
            FH.main(argv[:-1] + ["2"])
        out2 = Path(self.tmp.name) / "fh_mismatch"
        orig = FH.SEL.payloads_differ_only_in_state
        FH.SEL.payloads_differ_only_in_state = lambda pa, pb: (False, ["messages"])
        try:
            FH.main(["run", "--cases", str(cases), "--out-dir", str(out2), "--fake", "--only", ids, "--repeats", "1"])
        finally:
            FH.SEL.payloads_differ_only_in_state = orig
        meta = json.loads((out2 / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["stopped"]["stage"], "input_check")
        prog = [json.loads(l) for l in open(out2 / "progress.jsonl", encoding="utf-8")]
        self.assertTrue(prog and all(p["status"] == "not_run_input_mismatch" for p in prog))
        self.assertFalse((out2 / "selections.jsonl").exists())                        # 入力差のあるセルは実行しない

    def test_interpreter_retries_bad_json(self):
        fake = FakeV15(faults={1: "bad_json"})
        svc = self.svc(fake)
        sid = self.session(svc, "llm_B_state")
        r = self.say(svc, sid, "木の幹から3〜4mくらいが普段からの好みです。", ["bench-002"], 0)
        self.assertEqual(r["status"], "knowledge_recorded")
        self.assertEqual(fake.calls[:2], ["interpreter", "interpreter"])
        self.assertEqual(len(svc.state(sid)["preference_state"]["stated"]["items"]), 1)

    def test_v14_freeze_unchanged(self):
        sys.argv = ["x"]
        import dist_persona as D
        ok, diff, fid = D.check_freeze(DV / "freeze_dist_persona_2026-12-03.json")
        self.assertTrue(ok, diff)
        self.assertEqual(fid, "distP-31bce4a55a33")


if __name__ == "__main__":
    unittest.main()
