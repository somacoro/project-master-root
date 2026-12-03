"""独立予備評価の経路（v3＋B0、nextver/evaluation.py・nextver_persona.py v2・nextver_prelim.py）の無料確認。偽の通信・台本の利用者役。"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.nextver import evaluation as EV
from plaza_backend.nextver import presentation as PR
from plaza_backend.nextver.session import apply_profile_v15

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
from nextver_fake_llm import FakeV15                          # noqa: E402
import nextver_persona as NP                                  # noqa: E402
import nextver_prelim as PL                                   # noqa: E402

PF = BACKEND_ROOT / "personas" / "personas_dist_eval_v2_draft.json"
SCENE = json.loads((BACKEND_ROOT.parent / "doc" / "research" / "distance_v1" / "dist-C2-t0" / "sessions" / "R1__sim-303-0__history_llm__t0"
                    / "initial_scene.json").read_text(encoding="utf-8"))


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        self.old = {k: os.environ.get(k) for k in ("PLAZA_API_LEDGER", "PLAZA_API_DISABLED")}
        os.environ["PLAZA_API_LEDGER"] = str(self.t / "ledger.jsonl")
        os.environ["PLAZA_API_DISABLED"] = "1"

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()


class EvalSession(Env):
    def svc(self, fake):
        cfg = apply_profile_v15(load_config(BACKEND_ROOT / "config" / "config_v15_dev.json"), "evaluation_sol", run_id="t")
        return EV.SessionServiceEval(cfg, data_dir=self.t / "s", transport=fake, api_key="fake-not-real")

    def test_snapshot_under_N_and_v3_b0_under_AB(self):
        for cond in ("no_preference", "llm_A_history", "llm_B_state"):
            fake = FakeV15()
            svc = self.svc(fake)
            sid = svc.create_session(copy.deepcopy(SCENE), session_id=cond, selection_condition=cond)["session_id"]
            svc.propose(sid, {"utterance": "木の幹から3〜4mくらいが普段からの好みで、ほかのベンチも同じです。", "selected_ids": ["bench-002"], "base_scene_revision": 0})
            r = svc.propose(sid, {"utterance": "このベンチをいい感じに配置して", "selected_ids": ["bench-002"], "base_scene_revision": 0})
            snap = r["proposal"]["selection"]["meta"]["eval_snapshot"]
            self.assertEqual(snap["versions"]["selector_prompt"], "sel-ab-v3")
            self.assertEqual([x["value"] for x in snap["state"]["stated_by_user"]], ["3〜4m"])     # N でも状態を記録（入力には使わない）
            sel_payloads = [p["payload"] for p in fake.payloads if p["role"] == "ab_selector"]
            if cond == "no_preference":
                self.assertEqual(sel_payloads, [])                                                 # N は API の選択をしない
            else:
                self.assertEqual(sel_payloads[-1]["messages"][0]["content"], PR.SYSTEM_PROMPT_AB_V3)
                st = json.loads(sel_payloads[-1]["messages"][1]["content"])["preference_state"]
                if cond == "llm_A_history":
                    self.assertIsNone(st)
                else:
                    self.assertEqual(st["reading_guide"], PR.B0_READING_GUIDE)                      # B0 の提示
            self.assertEqual(svc._versions()["eval"], EV.EVAL_VERSION)


class Pipeline(Env):
    def test_unreached_kept_in_plan_and_denominator(self):
        NP.main(["--run-id", "h", "--fake", "--conditions", "no_preference", "--personas", "P1,P8", "--layouts", "1",
                 "--trial-start", "0", "--trials", "1", "--out-root", str(self.t), "--only", "P1/sim-404-0/no_preference/t0"])
        s = PL.build_opportunities(self.t / "h", PF, self.t / "o.jsonl")
        opps = [json.loads(l) for l in open(self.t / "o.jsonl", encoding="utf-8")]
        self.assertEqual(s["opportunities"], 4)                                       # 予定 2 対話 × 2 課題（P8 は未実行でも残る）
        self.assertEqual([o["outcome"] for o in opps if o["persona"] == "P8"], ["not_run", "not_run"])
        PL.main(["run-ab", "--opportunities", str(self.t / "o.jsonl"), "--out-dir", str(self.t / "ab"), "--fake"])
        plan = json.loads((self.t / "ab" / "plan.json").read_text(encoding="utf-8"))
        self.assertEqual(len(plan["cells"]), 4 * 2 * 2)
        self.assertEqual(len(plan["api_cells"]), 2 * 2 * 2)                           # API は到達した機会だけ
        rep = PL.report(self.t / "ab", self.t / "o.jsonl")
        self.assertEqual(rep["main_in_interval_over_planned"]["llm_A_history"]["planned"], 4)   # P1 の 2 機会 × 2 回（P8 は区間未定義）
        self.assertTrue(rep["complete"])

    def test_gates_and_freeze(self):
        fz = self.t / "fz.json"
        NP.write_freeze(fz, str(PF), 404, 3)
        ok, diff, fid = NP.check_freeze(fz, str(PF), 404, 3)
        self.assertTrue(ok, diff)
        os.environ.pop("PLAZA_API_DISABLED")
        b = self.t / "b.json"
        b.write_text(json.dumps({"approvals": {}}), encoding="utf-8")
        with self.assertRaises(SystemExit) as cm:
            NP.main(["--run-id", "r", "--conditions", "no_preference", "--personas", "P1", "--layouts", "1", "--trial-start", "0", "--trials", "1",
                     "--out-root", str(self.t), "--budget", str(b), "--freeze", str(fz)])
        self.assertIn("承認", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
