"""保持範囲 v3（general / task_policy / current_edit / uncertain）。仕様: doc/research/scope_v3/spec_2026-11-25.md"""
import copy
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT, apply_api_profile, load_config
from plaza_backend.learners import effective_weights, replay
from plaza_backend.llm_interpreter import PROMPTS, LLMInterpreter
from plaza_backend.server import serve
from plaza_backend.session import SessionService
from tests.test_reported_issues import raw_scene
from tests.test_state_formation import AP, B1, B2, RL, RT, l3

V10 = load_config(BACKEND_ROOT / "config" / "frozen" / "config_v10_2026-11-26.json")     # scope_v3 の規則（v12 の規則は test_scope_v4.py）
RET, NET, DIR = "explicit_retained_delta", "explicit_net_delta", "explicit_direct_state"
CC = {"action": "clear_center"}


def ev(f="shade_proximity", p=1, scope="general", span=None):
    return [{"feature_id": f, "polarity": p, "scope": scope, **({"source_span": span} if span else {})}]


CEN = ev("central_openness", 1, "task_policy")


class H:
    def __init__(self, tmp, learner=DIR, cond="explicit_state", scene=None, cfg=V10):
        self.svc = SessionService(copy.deepcopy(cfg), tmp)
        self.sid = self.svc.create_session(scene or l3(), learner_id=learner, selection_condition=cond)["session_id"]

    def do(self, text, target=None, intent=None, e=None, exception=False, relative=False, small=False, retract=None, rid=None):
        req = {"base_scene_revision": self.svc.state(self.sid)["scene"]["scene_revision"], "utterance": text,
               "selected_ids": target or [], "structured_evidence": e or [], "structured_temporary": exception}
        if rid:
            req["request_id"] = rid
        if retract:
            req["structured_retractions"] = retract
        if intent:
            req["intent"] = {**intent, "resolved_target_ids": target, "small": small, "relative_to_preview": relative}
        return self.svc.propose(self.sid, req)

    def fb(self, r, d="accept"):
        assert r["status"] == "proposed", r
        return self.svc.feedback(self.sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": d})

    def st(self):
        return self.svc.state(self.sid)["preference_state"]

    def w(self, lid, f="shade_proximity"):
        return self.st()["learners"][lid]["weights"][f]

    def t(self, lid, f="central_openness"):
        return self.st()["learners"][lid]["task_weights"][f]

    def eff(self, f, lid=None):
        s = self.svc.get(self.sid)
        return self.svc.weights(s, lid)[f]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.n = 0

    def tearDown(self):
        self.tmp.cleanup()

    def h(self, **k):
        self.n += 1
        return H(str(Path(self.tmp.name) / str(self.n)), **k)


class TaskPolicy(Base):
    def test_used_for_next_object_and_kept_apart_from_general(self):
        for lid in (RET, DIR):
            h = self.h(learner=lid)
            h.fb(h.do("週末イベント用に中央を空けたい。端へ", B1, CC, CEN))
            self.assertEqual(h.w(lid, "central_openness"), 0.0)              # 恒常的好みにしない
            self.assertGreater(h.t(lid), 1e-3)
            p = h.do("いい感じに", B2, RL)["proposal"]
            zero = p["comparison_selections"]["no_preference"]["candidate_id"]
            self.assertNotEqual(p["selection"]["candidate_id"], zero)       # 次の物体の曖昧要求で使われる
            self.assertEqual(p["comparison_selections"][f"{lid}:general_only"]["candidate_id"], zero)
            self.assertEqual(p["comparison_selections"][f"{lid}:task_only"]["candidate_id"], p["selection"]["candidate_id"])

    def test_not_used_by_no_preference(self):
        h = self.h(cond="no_preference")
        h.fb(h.do("中央を空けたい", B1, CC, CEN))
        p = h.do("いい感じに", B2, RL)["proposal"]
        self.assertEqual(p["selection"]["candidate_id"], p["comparison_selections"]["no_preference"]["candidate_id"])
        self.assertEqual(p["weights_used"], {})

    def test_reset_expires_task_but_keeps_general(self):
        for lid in (RET, DIR, NET):
            h = self.h(learner=lid)
            h.do("ふだん木陰が好き", e=ev())
            h.fb(h.do("木へ", B1, AP))
            h.fb(h.do("中央を空けたい", B1, CC, CEN))
            g = h.w(lid)
            self.assertGreater(h.t(lid), 1e-3)
            r = h.svc.reset_task(h.sid)
            self.assertEqual((r["status"], r["task_id"]), ("ok", "t002"))
            self.assertEqual((h.t(lid), h.w(lid)), (0.0, g))
            self.assertEqual([e["status"] for e in h.st()["evidence"]], ["active", "task_ended"])
            self.assertEqual(h.eff("central_openness"), 0.0)
            h.do("中央を空けたい", e=CEN)                                  # 新しい課題では新しく始まる
            self.assertEqual(h.st()["evidence"][-1]["task_id"], "t002")

    def test_reset_is_idempotent_and_refuses_pending(self):
        h = self.h()
        h.do("中央を空けたい", e=CEN)
        h.do("いい感じに", B2, RL)
        self.assertEqual(h.svc.reset_task(h.sid)["error"]["code"], "pending_proposal")
        self.assertAlmostEqual(h.t(DIR), 0.3)
        p = h.svc.get(h.sid).pending()
        h.svc.feedback(h.sid, {"proposal_id": p["proposal_id"], "decision": "reject"})
        a = h.svc.reset_task(h.sid, "rr")
        self.assertEqual(h.svc.reset_task(h.sid, "rr"), a)
        self.assertEqual(h.st()["task"]["task_id"], "t002")

    def test_explicit_retraction(self):
        for lid in (RET, DIR, NET):
            h = self.h(learner=lid)
            h.do("ふだん木陰が好き", e=ev())
            h.fb(h.do("中央を空けたい", B1, CC, CEN))
            h.do("もう中央は空けなくていい", retract=[{"feature_id": "central_openness", "scope": "unknown", "source_span": "x"}])
            self.assertEqual(h.t(lid), 0.0)
            self.assertEqual([e["status"] for e in h.st()["evidence"]], ["active", "retracted"])
            self.assertGreaterEqual(h.w(DIR), 0.3 - 1e-9)                 # 別の特徴の一般的好みは残る
            p = h.do("いい感じに", B2, RL)["proposal"]
            self.assertNotIn("central_openness", [f for f, v in p["weights_used"].items() if abs(v) > 1e-9])

    def test_ambiguous_retraction_asks_and_changes_nothing(self):
        h = self.h()
        h.do("ふだん木陰が好き", e=ev())
        h.do("この課題では木の近くにそろえる", e=ev(scope="task_policy"))
        r = h.do("もう木陰にこだわらなくていい", retract=[{"feature_id": "shade_proximity", "scope": "unknown", "source_span": "x"}])
        self.assertEqual(r["error"]["code"], "retract_scope_ambiguous")
        self.assertEqual([e["status"] for e in h.st()["evidence"]], ["active", "active"])
        h.do("課題の方針だけやめる", retract=[{"feature_id": "shade_proximity", "scope": "task_policy", "source_span": "x"}])
        self.assertEqual([e["status"] for e in h.st()["evidence"]], ["active", "retracted"])
        self.assertAlmostEqual(h.eff("shade_proximity"), 0.3)

    def test_general_retraction_direct_returns_delta_remains(self):
        h = self.h()
        h.do("ふだん木陰が好き", e=ev())
        h.fb(h.do("木へ", B1, AP))
        before = h.w(RET)
        h.do("その好みはやめます", retract=[{"feature_id": "shade_proximity", "scope": "general", "source_span": "x"}])
        self.assertEqual((h.w(DIR), h.w(RET)), (0.0, before))            # 差分方式は過去の加算を消す式がない（限界）

    def test_task_overrides_general_only_during_task(self):
        h = self.h()
        h.do("ふだん木陰が好き", e=ev())
        h.do("この課題では木から離す", e=ev(p=-1, scope="task_policy"))
        self.assertAlmostEqual(h.eff("shade_proximity"), -0.3)
        self.assertAlmostEqual(h.w(DIR), 0.3)
        h.svc.reset_task(h.sid)
        self.assertAlmostEqual(h.eff("shade_proximity"), 0.3)

    def test_repeat_does_not_accumulate(self):
        h = self.h(learner=DIR)
        for _ in range(3):
            h.do("中央を空けたい", e=CEN)
        self.assertAlmostEqual(h.t(DIR), 0.3)
        self.assertEqual([e["status"] for e in h.st()["evidence"]], ["superseded", "superseded", "active"])
        h1, h2 = self.h(learner=RET), self.h(learner=RET)
        h1.fb(h1.do("中央を空けたい", B1, CC, CEN))
        for _ in range(3):
            h2.do("中央を空けたい", e=CEN)
        h2.fb(h2.do("端へ", B1, CC))
        self.assertAlmostEqual(h1.t(RET), h2.t(RET))

    def test_corrections_learn_once(self):
        h = self.h(learner=RET)
        h.do("木の近くにそろえる", e=ev(scope="task_policy"))
        h.do("木へ", B1, AP)
        h.do("もう少し", B1, AP, relative=True, small=True)
        a = h.fb(h.do("近すぎる", B1, RT, relative=True, small=True))
        self.assertEqual(len(h.st()["learning_inputs"]), 1)
        self.assertEqual(a["task_audits"][RET]["used_evidence_ids"], ["ev001"])
        self.assertEqual(h.w(RET), 0.0)

    def test_persist_and_restore(self):
        h = self.h()
        h.do("中央を空けたい", e=CEN)
        svc2 = SessionService(copy.deepcopy(V10), h.svc.data_dir)
        self.assertAlmostEqual(svc2.weights(svc2.get(h.sid))["central_openness"], 0.3)

    def test_old_config_ignores_task_policy_state(self):
        v9 = load_config(BACKEND_ROOT / "config" / "frozen" / "config_v9_2026-11-25.json")
        h = self.h(cfg=v9)
        h.do("木陰が好き", e=ev())
        self.assertAlmostEqual(h.w(DIR), 0.3)
        self.assertEqual(h.eff("shade_proximity"), h.w(DIR))


class Scope(Base):
    def test_limited_scopes_do_not_carry_over(self):
        for sc in ("uncertain", "current_edit"):
            h = self.h(learner=RET)
            a = h.fb(h.do("木陰で読みたいので寄せて", B1, AP, ev(scope=sc)))
            for lid in (RET, DIR, NET):
                self.assertEqual((h.w(lid), h.t(lid, "shade_proximity")), (0.0, 0.0))
            self.assertEqual(a["learning_audit"]["evidence_decisions"][-1]["decision"], "scope_limited")   # 監査には残る
            self.assertEqual(h.st()["evidence"][0]["status"], "expired")

    def test_operation_exception_keeps_general_and_task(self):
        for lid in (RET, DIR):
            h = self.h(learner=lid)
            h.do("ふだん木陰が好き", e=ev())
            h.fb(h.do("木へ", B1, AP))
            g = h.w(lid)
            a = h.fb(h.do("撮影のためこのベンチだけ離して", B1, RT, exception=True))
            self.assertEqual(h.w(lid), g)
            self.assertTrue(a["shadow_audits"][RET]["excluded_temporary"])
            p = h.do("いい感じに", B2, RL)["proposal"]
            self.assertGreater(p["weights_used"]["shade_proximity"], 0)

    def test_same_utterance_general_kept_with_exception(self):
        h = self.h()
        h.fb(h.do("木陰は好きだが撮影のためこれだけ離して", B1, RT, ev(span="木陰は好きだが"), exception=True))
        self.assertAlmostEqual(h.w(DIR), 0.3)
        self.assertEqual(h.w(RET), 0.0)

    def test_period_limited_task_policy_is_not_an_exception(self):
        h = self.h(learner=RET)
        a = h.fb(h.do("週末イベント用に空けたいので端へ", B1, CC, CEN))
        self.assertFalse(a["shadow_audits"][RET].get("excluded_temporary", False))
        self.assertGreater(h.t(RET), 1e-3)

    def test_plain_operation_creates_nothing(self):
        h = self.h(learner=RET)
        h.fb(h.do("木へ近づけて", B1, AP))
        h.fb(h.do("中央を空けて", B1, CC))
        for lid in (RET, DIR, NET):
            for f in ("shade_proximity", "central_openness"):
                self.assertEqual((h.w(lid, f), h.t(lid, f)), (0.0, 0.0))

    def test_change_vs_distance_adjustment(self):
        h = self.h()
        h.do("ふだん木陰が好き", e=ev())
        h.do("木へ", B1, AP)
        h.do("近すぎる", B1, RT, relative=True, small=True)                # 距離の微調整: 好みは変わらない
        self.assertAlmostEqual(h.w(DIR), 0.3)
        h.do("最近は離れた席が好きになった", e=ev(p=-1))                   # 好みの変更
        self.assertAlmostEqual(h.w(DIR), -0.3)

    def test_reject_does_not_change_states(self):
        h = self.h(learner=RET)
        h.do("中央を空けたい", e=CEN)
        b = copy.deepcopy(h.st()["learners"])
        h.fb(h.do("端へ", B1, CC), "reject")
        for lid in (RET, DIR):
            self.assertEqual(h.st()["learners"][lid]["task_weights"], b[lid]["task_weights"])

    def test_current_instruction_outranks_policy(self):
        # 方針は候補の順位だけに使う。明示指示（木へ近づける）を満たさない候補は選ばれない
        h = self.h()
        h.do("この課題では木から離す", e=ev(p=-1, scope="task_policy"))
        p = h.do("このベンチは木へ近づけて", B1, AP)["proposal"]
        self.assertEqual(p["intent"]["relation_id"], "approach:bench->tree")
        self.assertIn("近づける", p["description_neutral"])

    def test_replay_matches_live(self):
        h = self.h(learner=RET)
        h.do("ふだん木陰が好き", e=ev())
        h.fb(h.do("中央を空けたい", B1, CC, CEN))
        h.fb(h.do("木へ", B1, AP))
        st = h.st()
        out = replay(st["learning_inputs"], ["shade_proximity", "central_openness"], st["learner_settings"])
        for lid in out:
            for k in ("weights", "task_weights"):
                for f, v in out[lid][k].items():
                    self.assertAlmostEqual(v, st["learners"][lid][k][f], places=12, msg=(lid, k, f))

    def test_effective_weights(self):
        g, t = {"a": 0.5, "b": 0.2}, {"a": -0.3, "b": 0.0}
        self.assertEqual(effective_weights(g, t, {"a", "b"}, 1.0), {"a": -0.3, "b": 0.2})
        self.assertEqual(effective_weights(g, t, set(), 1.0), g)
        self.assertEqual(effective_weights(g, t, {"a"}, 1.0, use_general=False), {"a": -0.3, "b": 0.0})
        self.assertEqual(effective_weights(g, t, {"a"}, 1.0, use_task=False), g)

    def test_research_view_separates_preference_and_policy(self):
        h = self.h()
        h.do("ふだん木陰が好き", e=ev())
        h.do("中央を空けたい", e=CEN)
        v = h.svc.state(h.sid)["research"]
        g, t = ({r["feature_id"]: r["value"] for r in v[k]} for k in ("general_weights", "task_weights"))
        self.assertEqual((v["task_id"], len(v["task_policies"])), ("t001", 1))
        self.assertAlmostEqual(g["shade_proximity"], 0.3)
        self.assertAlmostEqual(t["central_openness"], 0.3)
        self.assertEqual((g["central_openness"], t["shade_proximity"]), (0.0, 0.0))
        old = self.h(cfg=load_config(BACKEND_ROOT / "config" / "frozen" / "config_v9_2026-11-25.json"))
        self.assertEqual(old.svc.state(old.sid)["research"]["task_id"], "")

    def test_separate_history_events(self):
        h = self.h()
        h.do("ふだん木陰が好き", e=ev())
        h.do("中央を空けたい", e=CEN)
        h.svc.reset_task(h.sid)
        kinds = [json.loads(l)["event_type"] for l in open(Path(h.svc.data_dir) / h.sid / "events.jsonl", encoding="utf-8")]
        for k in ("state_updated_by_evidence", "task_state_updated_by_evidence", "task_state_cleared", "task_ended"):
            self.assertIn(k, kinds)


class Prompt(Base):
    def llm(self, utt, response, version, sel=("bench-001",), accept=False, learner=DIR):
        self.n += 1
        c = apply_api_profile(copy.deepcopy(V10), "connectivity_luna", run_id="t")
        c["llm"]["prompt_version"] = version
        sent = []

        def tp(url, headers, payload, timeout):
            sent.append(payload)
            return {"choices": [{"message": {"content": json.dumps(response, ensure_ascii=False)}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
        svc = SessionService(c, str(Path(self.tmp.name) / f"p{self.n}"), interpreter=LLMInterpreter(c, transport=tp, api_key="k"))
        sid = svc.create_session(raw_scene(), learner_id=learner)["session_id"]
        r = svc.propose(sid, {"base_scene_revision": 0, "utterance": utt, "selected_ids": list(sel)})
        return r, svc, sid, sent

    def test_versions_differ_one_step_at_a_time(self):
        v2, v3, v4 = (PROMPTS[f"interp-prompt-v{i}"] for i in (2, 3, 4))
        self.assertEqual(len(v3.splitlines()) - len(v2.splitlines()), 1)
        self.assertNotIn("task_policy", v3)
        self.assertIn("temporary_purpose", v3)
        self.assertIn("task_policy", v4)
        self.assertNotIn("temporary_purpose", v4)
        for s in ("週末", "イベント", "昼休み", "日なたで"):       # 開発用の発話をそのまま例にしない
            self.assertNotIn(s, v4.replace("期間の語（今日・週末 等）", ""))

    def test_schema_by_version(self):
        for v, has in (("interp-prompt-v2", False), ("interp-prompt-v3", False), ("interp-prompt-v4", True)):
            _, _, _, sent = self.llm("x", {"edit": None, "evidence": [], "clarification": "?"}, v)
            user = json.loads(sent[0]["messages"][1]["content"])
            self.assertEqual("edit_exception" in user["output_schema"], has)
            self.assertEqual("task_policy" in user["output_schema"]["evidence"][0]["scope"], has)

    def test_task_policy_rejected_by_old_versions(self):
        e = [{"feature_id": "central_openness", "polarity": 1, "scope": "task_policy", "source_span": "中央は空けておきたい"}]
        r, svc, sid, _ = self.llm("中央は空けておきたい", {"edit": None, "evidence": e}, "interp-prompt-v4")
        self.assertEqual(svc.state(sid)["preference_state"]["evidence"][0]["scope"], "task_policy")
        r, svc, sid, _ = self.llm("中央は空けておきたい", {"edit": None, "evidence": e}, "interp-prompt-v3")
        self.assertEqual(svc.state(sid)["preference_state"]["evidence"], [])

    def test_exception_flag_by_version(self):
        edit = {"action": "retreat", "target_ids": ["bench-001"], "reference_type": "tree"}
        r, *_ = self.llm("今日はこれだけ離して", {"edit": edit, "evidence": [], "edit_exception": True}, "interp-prompt-v4")
        self.assertTrue(r["proposal"]["temporary"])
        r, *_ = self.llm("週末に使うので離して", {"edit": edit, "evidence": [], "edit_exception": False, "temporary_purpose": True},
                         "interp-prompt-v4")
        self.assertFalse(r["proposal"]["temporary"])
        r, *_ = self.llm("週末に使うので離して", {"edit": edit, "evidence": [], "temporary_purpose": True}, "interp-prompt-v3")
        self.assertTrue(r["proposal"]["temporary"])                        # v3 では従来の扱い

    def test_retraction_only_utterance(self):
        r, svc, sid, _ = self.llm("もう中央は空けなくていいです", {"edit": None, "evidence": [], "retractions": [
            {"feature_id": "central_openness", "scope": "task_policy", "source_span": "中央は空けなくていい"}]}, "interp-prompt-v4")
        self.assertEqual(r["status"], "knowledge_recorded")
        self.assertTrue(any("取り消す方針・好みがありません" in n for n in r["interpretation_notes"]))
        r, *_ = self.llm("やめます", {"edit": None, "evidence": [], "retractions": [
            {"feature_id": "central_openness", "scope": "task_policy", "source_span": "発話に無い"}]}, "interp-prompt-v4")
        self.assertEqual(r["status"], "failed")


class MockAndServer(Base):
    def test_rule_interpreter_flow_and_reset_endpoint(self):
        svc = SessionService(copy.deepcopy(V10), self.tmp.name + "/srv")
        httpd = serve(svc, "127.0.0.1", 0)
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        try:
            base = f"http://127.0.0.1:{httpd.server_address[1]}"

            def post(path, body):
                rq = urllib.request.Request(base + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
                return json.loads(urllib.request.urlopen(rq).read())
            sid = post("/sessions", {"scene": l3(), "learner_id": DIR})["session_id"]
            say = lambda t, sel=(): post(f"/sessions/{sid}/proposals", {
                "base_scene_revision": svc.state(sid)["scene"]["scene_revision"], "utterance": t, "selected_ids": list(sel)})
            r = say("イベント用に中央は空けておきたい")
            self.assertEqual(r["evidence_recorded"][0]["scope"], "task_policy")
            self.assertAlmostEqual(svc.weights(svc.get(sid))["central_openness"], 0.3)
            r = say("もう中央は空けなくていい")
            self.assertEqual(svc.weights(svc.get(sid))["central_openness"], 0.0)
            say("イベント用に中央は空けておきたい")
            r = post(f"/sessions/{sid}/task/reset", {"reason": "task_end"})
            self.assertEqual((r["status"], r["task_id"]), ("ok", "t002"))
            self.assertEqual(svc.weights(svc.get(sid))["central_openness"], 0.0)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
