import copy
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from plaza_backend.config import load_config
from plaza_backend.geometry import convex_overlap, world_footprint
from plaza_backend.server import serve
from plaza_backend.session import SessionService

EXAMPLE = Path(__file__).resolve().parents[2] / "doc" / "examples" / "scene.example.json"


def load_scene():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def pos(scene, oid):
    o = next(o for o in scene["objects"] if o["object_id"] == oid)
    return o["position_m"]["x"], o["position_m"]["z"]


class GeometryTest(unittest.TestCase):
    def test_yaw_rotation(self):
        o = {"position_m": {"x": 0, "z": 0}, "yaw_deg": 90, "footprint_local_xz": [[0, 1]]}
        x, z = world_footprint(o)[0]
        self.assertAlmostEqual(x, 1.0)   # local +z(前面) -> yaw=90 で +x
        self.assertAlmostEqual(z, 0.0)

    def test_touching_is_not_overlap(self):
        a = [(0, 0), (1, 0), (1, 1), (0, 1)]
        b = [(1, 0), (2, 0), (2, 1), (1, 1)]
        self.assertFalse(convex_overlap(a, b))
        self.assertTrue(convex_overlap(a, [(0.5, 0.5), (1.5, 0.5), (1.5, 1.5), (0.5, 1.5)]))


class SessionLoopTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.svc = SessionService(load_config(), self.tmp.name)
        self.sid = self.svc.create_session(load_scene())["session_id"]

    def tearDown(self):
        self.tmp.cleanup()

    def propose(self, **kw):
        req = {"base_scene_revision": 0, "selected_ids": ["bench-001"], "utterance": "右へ動かして"}
        req.update(kw)
        return self.svc.propose(self.sid, req)

    def test_preview_does_not_change_committed(self):
        before = copy.deepcopy(self.svc.state(self.sid)["scene"])
        r = self.propose()
        self.assertEqual(r["status"], "proposed")
        self.assertEqual(pos(r["proposal"]["scene"], "bench-001"), (11.0, 5.0))
        self.assertEqual(self.svc.state(self.sid)["scene"], before)

    def test_small_step(self):
        r = self.propose(utterance="少し右へ")
        self.assertEqual(pos(r["proposal"]["scene"], "bench-001"), (10.0, 5.0))

    def test_reject_keeps_state(self):
        before = copy.deepcopy(self.svc.state(self.sid))
        pid = self.propose()["proposal"]["proposal_id"]
        r = self.svc.feedback(self.sid, {"proposal_id": pid, "decision": "reject"})
        self.assertEqual(r["scene_revision"], 0)
        after = self.svc.state(self.sid)
        self.assertEqual(after["scene"], before["scene"])
        # 重み・根拠・学習入力は不変（episode番号は却下で閉じられるため進む）
        for key in ("learners", "evidence", "learning_inputs"):
            self.assertEqual(after["preference_state"][key], before["preference_state"][key])
        # 却下後の採用は不可
        r2 = self.svc.feedback(self.sid, {"proposal_id": pid, "decision": "accept"})
        self.assertEqual(r2["status"], "failed")
        self.assertEqual(self.svc.state(self.sid)["scene"]["scene_revision"], 0)

    def test_accept_commits_once_and_persists(self):
        pid = self.propose()["proposal"]["proposal_id"]
        r1 = self.svc.feedback(self.sid, {"request_id": "fb-1", "proposal_id": pid, "decision": "accept"})
        r2 = self.svc.feedback(self.sid, {"request_id": "fb-2", "proposal_id": pid, "decision": "accept"})
        r3 = self.svc.feedback(self.sid, {"request_id": "fb-1", "proposal_id": pid, "decision": "accept"})
        self.assertEqual(r1["scene_revision"], 1)
        self.assertEqual(r2["scene_revision"], 1)
        self.assertTrue(r2["duplicate"])
        self.assertEqual(r3["scene_revision"], 1)
        st = self.svc.state(self.sid)["scene"]
        self.assertEqual(st["scene_revision"], 1)
        self.assertEqual(pos(st, "bench-001"), (11.0, 5.0))
        self.assertEqual(pos(st, "tree-001"), (5.0, 5.0))  # 非対象は不変
        self.assertFalse(r1["learning_audit"]["updated"])
        # 別プロセス相当: 新しいサービスでディスクから復元
        svc2 = SessionService(load_config(), self.tmp.name)
        self.assertEqual(svc2.state(self.sid)["scene"], st)

    def test_stale_revision(self):
        p1 = self.propose()["proposal"]["proposal_id"]
        self.svc.feedback(self.sid, {"proposal_id": p1, "decision": "accept"})
        r = self.propose(utterance="左へ")  # base 0 のまま
        self.assertEqual(r["error"]["code"], "stale_revision")
        self.assertEqual(self.svc.state(self.sid)["scene"]["scene_revision"], 1)

    def test_old_pending_proposal_superseded(self):
        p1 = self.propose()["proposal"]["proposal_id"]
        self.propose(utterance="左へ")
        r = self.svc.feedback(self.sid, {"proposal_id": p1, "decision": "accept"})
        self.assertEqual(r["status"], "failed")
        self.assertEqual(self.svc.state(self.sid)["scene"]["scene_revision"], 0)

    def test_ambiguous_target_requires_clarification(self):
        r = self.propose(selected_ids=[], utterance="ベンチを右へ動かして")
        self.assertEqual(r["status"], "clarification_required")
        self.assertEqual(self.svc.state(self.sid)["scene"]["scene_revision"], 0)

    def test_infeasible_overlap_and_boundary(self):
        r = self.propose(intent={"action": "move", "resolved_target_ids": ["bench-001"], "delta_m": {"x": -3, "z": 0}})
        self.assertEqual(r["error"]["code"], "infeasible")
        self.assertEqual(r["error"]["violations"][0]["code"], "overlap")
        r = self.propose(intent={"action": "move", "resolved_target_ids": ["bench-002"], "delta_m": {"x": 6, "z": 0}})
        self.assertEqual(r["error"]["violations"][0]["code"], "outside_boundary")

    def test_structured_intent(self):
        r = self.propose(utterance=None, intent={"action": "move", "resolved_target_ids": ["bench-001"],
                                                 "delta_m": {"x": 0, "z": 2}})
        self.assertEqual(pos(r["proposal"]["scene"], "bench-001"), (9.0, 7.0))

    def test_events_logged(self):
        pid = self.propose()["proposal"]["proposal_id"]
        self.svc.feedback(self.sid, {"proposal_id": pid, "decision": "accept"})
        lines = (Path(self.tmp.name) / self.sid / "events.jsonl").read_text(encoding="utf-8").splitlines()
        types = [json.loads(l)["event_type"] for l in lines]
        for t in ["session_started", "utterance_received", "interpretation_completed",
                  "proposal_presented", "feedback_received", "scene_committed", "learning_updated"]:
            self.assertIn(t, types)


class HttpSmokeTest(unittest.TestCase):
    def test_http_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = SessionService(load_config(), tmp)
            httpd = serve(svc, "127.0.0.1", 0)
            port = httpd.server_address[1]
            th = threading.Thread(target=httpd.serve_forever, daemon=True)
            th.start()
            try:
                def call(method, path, body=None):
                    data = json.dumps(body).encode() if body is not None else None
                    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method,
                                                 headers={"Content-Type": "application/json"})
                    with urllib.request.urlopen(req) as res:
                        return json.loads(res.read())
                self.assertEqual(call("GET", "/health")["status"], "ok")
                # Unityと同じく footprint/roles なしの最小シーン
                scene = load_scene()
                for o in scene["objects"]:
                    o.pop("footprint_local_xz"); o.pop("roles")
                sid = call("POST", "/sessions", {"scene": scene})["session_id"]
                r = call("POST", f"/sessions/{sid}/proposals",
                         {"base_scene_revision": 0, "selected_ids": ["bench-001"], "utterance": "右へ"})
                pid = r["proposal"]["proposal_id"]
                a = call("POST", f"/sessions/{sid}/feedback", {"proposal_id": pid, "decision": "accept"})
                self.assertEqual(a["scene_revision"], 1)
                st = call("GET", f"/sessions/{sid}/state")
                self.assertEqual(pos(st["scene"], "bench-001"), (11.0, 5.0))
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
