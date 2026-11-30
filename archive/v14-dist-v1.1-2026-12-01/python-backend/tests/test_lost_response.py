"""応答を失ったがサーバでは処理済み、の模擬（中継で応答だけを捨てる）。再送・再同期・二重採用防止を実際の HTTP で確認する。"""
import copy
import http.client
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.server import serve
from plaza_backend.session import SessionService
from tests.test_reported_issues import raw_scene

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import fault_proxy                                                       # noqa: E402

LOST = (urllib.error.URLError, http.client.HTTPException, OSError)


class LostResponse(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.svc = SessionService(copy.deepcopy(load_config()), self.tmp.name)
        self.srv = serve(self.svc, "127.0.0.1", 0)
        self.prx = fault_proxy.make(f"http://127.0.0.1:{self.srv.server_address[1]}", 0)
        for h in (self.srv, self.prx):
            threading.Thread(target=h.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.prx.server_address[1]}"
        self.sid = self.call("/sessions", {"scene": raw_scene(), "learner_id": "explicit_direct_state"})["session_id"]

    def tearDown(self):
        for h in (self.prx, self.srv):
            h.shutdown()
            h.server_close()
        self.tmp.cleanup()

    def call(self, path, body=None):
        rq = urllib.request.Request(self.base + path, json.dumps(body).encode() if body is not None else None,
                                    {"Content-Type": "application/json"})
        with urllib.request.urlopen(rq, timeout=10) as r:
            return json.loads(r.read())

    def fault(self, kind, match):
        self.call(f"/__fault/{kind}/{match}", {})

    def lose(self, kind, match, path, body):
        self.fault(kind, match)
        with self.assertRaises(LOST):
            self.call(path, body)

    def say(self, text, rid, rev=0, sel=("bench-001",)):
        return {"request_id": rid, "base_scene_revision": rev, "utterance": text, "selected_ids": list(sel)}

    def state(self):
        return self.call(f"/sessions/{self.sid}/state")

    def events(self, kind):
        with open(self.svc.data_dir / self.sid / "events.jsonl", encoding="utf-8") as f:
            return [e for e in map(json.loads, f) if e["event_type"] == kind]

    def test_lost_proposal_is_visible_in_state_and_resend_is_idempotent(self):
        P = f"/sessions/{self.sid}/proposals"
        body = self.say("木陰が好きなので、このベンチを木へ近づけて", "u1")
        self.lose("drop_response", "proposals", P, body)
        st = self.state()
        self.assertEqual(st["pending_proposal"]["status"], "pending")          # サーバでは提示中
        r = self.call(P, body)                                                 # 同じ request_id で再送
        self.assertEqual(r["proposal"]["proposal_id"], st["pending_proposal"]["proposal_id"])
        pref = self.state()["preference_state"]
        self.assertEqual(len([d for d in pref["dialogue"] if d["role"] == "user"]), 1)     # 発話・根拠・提案を二重に数えない
        self.assertEqual(len(pref["evidence"]), 1)
        self.assertEqual(len(self.events("proposal_presented")), 1)

    def test_lost_preference_statement_is_not_counted_twice(self):
        P = f"/sessions/{self.sid}/proposals"
        body = self.say("木陰が好き", "u1")
        self.lose("drop_response", "proposals", P, body)
        self.assertEqual(self.call(P, body)["status"], "knowledge_recorded")
        self.assertEqual(len(self.state()["preference_state"]["evidence"]), 1)

    def test_lost_accept_does_not_double_commit_or_learn(self):
        P, F = f"/sessions/{self.sid}/proposals", f"/sessions/{self.sid}/feedback"
        self.call(P, self.say("木陰が好き", "u0"))
        pid = self.call(P, self.say("このベンチを木へ近づけて", "u1"))["proposal"]["proposal_id"]
        fb = {"request_id": "f1", "proposal_id": pid, "decision": "accept"}
        self.lose("drop_response", "feedback", F, fb)
        st = self.state()
        self.assertEqual((st["scene"]["scene_revision"], st["pending_proposal"]), (1, None))     # サーバでは採用済み
        again = self.call(F, fb)                                             # 同じ操作の再送
        other = self.call(F, {**fb, "request_id": "f2"})                     # 押し直し（別の request_id）
        self.assertEqual((again["scene_revision"], other["scene_revision"]), (1, 1))
        self.assertTrue(other["duplicate"])
        pref = self.state()["preference_state"]
        self.assertEqual((self.state()["scene"]["scene_revision"], len(pref["learning_inputs"])), (1, 1))
        self.assertEqual(len(self.events("scene_committed")), 1)
        # 採用済みの案を却下しようとしても確定状態は変わらない
        rej = self.call(F, {"request_id": "f3", "proposal_id": pid, "decision": "reject"})
        self.assertEqual((rej["status"], rej["error"]["code"]), ("failed", "proposal_not_pending"))
        self.assertEqual(self.state()["scene"]["scene_revision"], 1)

    def test_lost_reject(self):
        P, F = f"/sessions/{self.sid}/proposals", f"/sessions/{self.sid}/feedback"
        pid = self.call(P, self.say("このベンチを木へ近づけて", "u1"))["proposal"]["proposal_id"]
        fb = {"request_id": "f1", "proposal_id": pid, "decision": "reject"}
        self.lose("drop_response", "feedback", F, fb)
        self.assertEqual(self.call(F, fb)["decision"], "reject")
        acc = self.call(F, {"request_id": "f2", "proposal_id": pid, "decision": "accept"})
        self.assertEqual((acc["status"], self.state()["scene"]["scene_revision"]), ("failed", 0))

    def test_lost_task_end_advances_once(self):
        T = f"/sessions/{self.sid}/task/reset"
        self.lose("drop_response", "task/reset", T, {"request_id": "t1"})
        self.assertEqual(self.call(T, {"request_id": "t1"})["task_id"], "t002")
        self.assertEqual(self.state()["research"]["task_id"], "t002")

    def test_request_never_arrived(self):
        P = f"/sessions/{self.sid}/proposals"
        body = self.say("このベンチを木へ近づけて", "u1")
        self.lose("drop_request", "proposals", P, body)
        self.assertIsNone(self.state()["pending_proposal"])
        self.assertEqual(self.call(P, body)["status"], "proposed")            # 初めて処理される
        self.assertEqual(len(self.events("proposal_presented")), 1)

    def test_resend_while_still_processing_waits_for_one_result(self):
        """画面が先に諦め、サーバがまだ処理中に同じ request_id を再送しても、1回だけ処理される。"""
        import time
        slow, orig = [], self.svc.interpreter.interpret

        def interpret(*a, **k):
            slow.append(1)
            time.sleep(0.6)
            return orig(*a, **k)
        self.svc.interpreter.interpret = interpret
        P = f"/sessions/{self.sid}/proposals"
        body = self.say("このベンチを木へ近づけて", "u1")
        out = []
        ts = [threading.Thread(target=lambda: out.append(self.call(P, body))) for _ in range(2)]
        for t in ts:
            t.start()
            time.sleep(0.1)
        for t in ts:
            t.join()
        self.assertEqual(len(slow), 1)
        self.assertEqual(len({r["proposal"]["proposal_id"] for r in out}), 1)

    def test_stale_screen_cannot_commit_over_a_newer_state(self):
        """応答を失って画面の版が古いままでも、古い版の要求は確定状態を変えない。"""
        P, F = f"/sessions/{self.sid}/proposals", f"/sessions/{self.sid}/feedback"
        pid = self.call(P, self.say("このベンチを木へ近づけて", "u1"))["proposal"]["proposal_id"]
        self.lose("drop_response", "feedback", F, {"request_id": "f1", "proposal_id": pid, "decision": "accept"})
        before = self.state()["scene"]
        r = self.call(P, self.say("少し右へ", "u2", rev=0))
        self.assertEqual((r["status"], r["error"]["code"]), ("failed", "stale_revision"))
        self.assertEqual(self.state()["scene"], before)

    # ---- 再起動・中止（v12）
    def restart(self):
        """サーバだけ再起動（メモリの結果を失い、保存された状態から復元）。"""
        self.srv.shutdown()
        self.srv.server_close()
        port = self.srv.server_address[1]
        self.svc = SessionService(copy.deepcopy(load_config()), self.tmp.name)
        self.srv = serve(self.svc, "127.0.0.1", port)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def test_restart_after_lost_statement_is_not_processed_twice(self):
        P = f"/sessions/{self.sid}/proposals"
        body = self.say("木陰が好き", "u1")
        self.lose("drop_response", "proposals", P, body)
        self.restart()
        r = self.call(P, body)
        self.assertEqual((r["status"], r["error"]["code"]), ("failed", "request_result_unavailable"))
        pref = self.state()["preference_state"]
        self.assertEqual((len(pref["evidence"]), len([d for d in pref["dialogue"] if d["role"] == "user"])), (1, 1))

    def test_restart_after_lost_accept_keeps_single_commit(self):
        P, F = f"/sessions/{self.sid}/proposals", f"/sessions/{self.sid}/feedback"
        pid = self.call(P, self.say("このベンチを木へ近づけて", "u1"))["proposal"]["proposal_id"]
        fb = {"request_id": "f1", "proposal_id": pid, "decision": "accept"}
        self.lose("drop_response", "feedback", F, fb)
        self.restart()
        self.assertEqual(self.call(F, fb)["error"]["code"], "request_result_unavailable")
        self.assertEqual((self.state()["scene"]["scene_revision"], self.state()["pending_proposal"]), (1, None))

    def test_restart_loses_pending_proposal_and_old_preview_cannot_be_accepted(self):
        P, F = f"/sessions/{self.sid}/proposals", f"/sessions/{self.sid}/feedback"
        pid = self.call(P, self.say("このベンチを木へ近づけて", "u1"))["proposal"]["proposal_id"]
        self.restart()
        r = self.call(F, {"request_id": "f1", "proposal_id": pid, "decision": "accept"})
        self.assertEqual((r["status"], r["error"]["code"]), ("failed", "proposal_not_found"))
        self.assertEqual(self.state()["scene"]["scene_revision"], 0)

    def test_abort_closes_the_trial(self):
        P, F = f"/sessions/{self.sid}/proposals", f"/sessions/{self.sid}/feedback"
        pid = self.call(P, self.say("木陰が好きなので、このベンチを木へ近づけて", "u1"))["proposal"]["proposal_id"]
        before = self.state()
        A = f"/sessions/{self.sid}/abort"
        for _ in range(2):
            self.assertTrue(self.call(A, {"request_id": "a1", "detail": "test"})["aborted"])
        self.assertEqual(len(self.events("trial_aborted")), 1)
        for path, body in ((F, {"request_id": "f1", "proposal_id": pid, "decision": "accept"}), (P, self.say("少し右へ", "u2")),
                           (f"/sessions/{self.sid}/task/reset", {"request_id": "t1"})):
            self.assertEqual(self.call(path, body)["error"]["code"], "session_aborted")
        after = self.state()
        self.assertTrue(after["aborted"])
        self.assertEqual(after["scene"], before["scene"])
        self.assertEqual(after["preference_state"]["learners"], before["preference_state"]["learners"])
        self.restart()
        self.assertTrue(self.state()["aborted"])


if __name__ == "__main__":
    unittest.main()
