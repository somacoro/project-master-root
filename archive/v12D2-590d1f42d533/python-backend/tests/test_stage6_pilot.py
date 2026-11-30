"""段階6: 予備実験の課題配信と集計処理。"""
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from plaza_backend.config import load_config
from plaza_backend.server import serve
from plaza_backend.session import SessionService
from tests.test_reported_issues import raw_scene

ROOT = Path(__file__).resolve().parents[1]


class PilotTasks(unittest.TestCase):
    def test_task_endpoint_has_no_evaluation_info(self):
        with tempfile.TemporaryDirectory() as tmp:
            httpd = serve(SessionService(load_config(), tmp), "127.0.0.1", 0)
            th = threading.Thread(target=httpd.serve_forever, daemon=True)
            th.start()
            try:
                port = httpd.server_address[1]
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/pilot/tasks/T2") as r:
                    body = json.loads(r.read())
                self.assertEqual({p["object_id"] for p in body["positions"]}, {"bench-001", "bench-002"})
                text = json.dumps(body, ensure_ascii=False)
                for banned in ("w_star", "shade_proximity", "central_openness", "lambda"):
                    self.assertNotIn(banned, text)
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/pilot/tasks/T9")
                self.assertEqual(cm.exception.code, 404)
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_task_layouts_are_valid(self):
        from plaza_backend.geometry import validate_scene
        from plaza_backend.scene import normalize_scene
        from plaza_backend.config import load_catalog
        tasks = json.loads((ROOT / "pilot" / "tasks.json").read_text(encoding="utf-8"))
        cfg = load_config()
        for tid, t in tasks["tasks"].items():
            sc = raw_scene()
            for o in sc["objects"]:
                if o["object_id"] in t["layout"]:
                    o["position_m"]["x"], o["position_m"]["z"] = t["layout"][o["object_id"]]
            self.assertEqual(validate_scene(normalize_scene(sc, load_catalog(cfg))), [], tid)


class PilotAnalysis(unittest.TestCase):
    def test_analysis_from_logs_and_questionnaire(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            data.mkdir()
            svc = SessionService(load_config(), data)
            for cond, tid in (("no_preference", "T1"), ("explicit_state", "T2")):
                sid = svc.create_session(raw_scene(), selection_condition=cond,
                                         meta={"participant_id": "X1", "task_id": tid, "condition_code": "A"})["session_id"]
                rev = 0
                svc.propose(sid, {"base_scene_revision": rev, "utterance": "木陰が好き", "selected_ids": []})
                r = svc.propose(sid, {"base_scene_revision": rev, "utterance": "このベンチを木へ近づけて", "selected_ids": ["bench-001"]})
                svc.propose(sid, {"base_scene_revision": rev, "utterance": "もう少し近づけて", "selected_ids": ["bench-001"]})
                p = svc.state(sid)["pending_proposal_ids"][0]
                svc.feedback(sid, {"proposal_id": p, "decision": "accept"})
            q = Path(tmp) / "q.csv"
            q.write_text("participant_id,task_id,condition_code,end_reason,Q1,Q2,Q3,Q4\n"
                         "X1,T1,A,accepted,5,NA,4,3\nX1,T2,C,technical_failure,6,6,6,2\n", encoding="utf-8")
            out = Path(tmp) / "res"
            r = subprocess.run([sys.executable, str(ROOT / "analysis" / "pilot_analysis.py"), "--data", str(data),
                                "--questionnaire", str(q), "--out", str(out)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            import csv
            rows = {x["task_id"]: x for x in csv.DictReader(open(out / "per_task.csv", encoding="utf-8-sig"))}
            self.assertEqual(rows["T1"]["n_preview_corrections"], "1")
            self.assertEqual(rows["T1"]["Q2"], "")                  # NA は欠損
            self.assertEqual(rows["T2"]["excluded"], "True")        # technical_failure は除外
            by = {x["condition"]: x for x in csv.DictReader(open(out / "by_condition.csv", encoding="utf-8-sig"))}
            self.assertEqual(by["explicit_state"]["n_excluded_technical"], "1")
            self.assertEqual(by["explicit_state"]["Q1_n"], "0")
            self.assertTrue((out / "questionnaire_by_condition.svg").exists())


if __name__ == "__main__":
    unittest.main()
