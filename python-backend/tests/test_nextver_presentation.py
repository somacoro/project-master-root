"""状態の提示だけを変える比較（presentation.py・nextver_presentation_compare.py）の無料確認。"""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

from plaza_backend.config import BACKEND_ROOT
from plaza_backend.nextver import presentation as PR
from plaza_backend.nextver import selector as SEL

sys.path.insert(0, str(BACKEND_ROOT / "analysis"))
import nextver_presentation_compare as PC                   # noqa: E402

SNAPS = [json.loads(l) for l in open(PC.SNAPS, encoding="utf-8")]


def _nums(obj):
    return {float(x) for x in re.findall(r"\d+(?:\.\d+)?", json.dumps(obj, ensure_ascii=False))}


class Presentation(unittest.TestCase):
    def test_b1_adds_no_new_facts(self):
        for s in SNAPS:
            b0, b1 = s["state"], PR.present_b1(s["state"])
            facts = {k: v for k, v in b1.items() if k != "reading_guide"}
            self.assertLessEqual(_nums(facts), _nums(b0), s["case_id"])          # 数値は保存済みの状態にあるものだけ
            said0 = {x.get("said") for sec in ("stated_by_user", "uncertain", "not_applicable") for x in b0.get(sec) or []}
            said0 |= {x.get("said") for x in (b0.get("estimated_boundaries") or {}).get("sources") or []}
            said1 = {r.get("said") for r in b1["user_statements"] + b1["evaluations"] + b1["unreadable_statements"]}
            self.assertLessEqual(said1, said0, s["case_id"])                     # 原文の抜き出しも同じ
            n0 = len(b0["stated_by_user"]) + sum(1 for x in b0["uncertain"] if x["kind"] == "stated_scope_unknown") + len(b0["not_applicable"])
            self.assertEqual(len(b1["user_statements"]), n0)                       # 発言を足しも落としもしない
            self.assertNotIn("boundary_hypotheses_m", json.dumps(b1))              # 境界の仮説の幅は示さない

    def test_storage_rules_do_not_promote_unconfirmed(self):
        held = {"kind": "stated_scope_unknown", "meaning": "preferred_band", "value": "3〜4m", "range_m": [3, 4], "said": "x", "turn": 3,
                "scope": {"objects": "unknown", "duration": "lasting", "exception": False}, "reason": "scope_unknown"}
        st = {"stated_by_user": [], "uncertain": [held], "not_applicable": [
            {"meaning": "operation_target", "value": "6m以上", "value_m": 6, "said": "y", "turn": 1, "reason": "operation_target_of_other_request",
             "scope": {"objects": "this_object", "duration": "this_request", "exception": True}},
            {"meaning": "operation_target", "value": "3〜4m", "range_m": [3, 4], "said": "z", "turn": 2, "reason": "task_ended",
             "scope": {"objects": "unknown", "duration": "this_request", "exception": False}},
            {"meaning": "preferred_band", "value": "5〜6m", "range_m": [5, 6], "said": "w", "turn": 4, "reason": "task_ended",
             "scope": {"objects": "all_benches", "duration": "this_task", "exception": False}},
            {"meaning": "preferred_band", "value": "1.5〜2.5m", "range_m": [1.5, 2.5], "said": "v", "turn": 5, "reason": "other_object",
             "scope": {"objects": "this_object", "duration": "lasting", "exception": False}}],
              "estimated_boundaries": {"status": "lower_side_only", "constraints": "2.34 < L", "sources": []}}
        b1 = PR.present_b1(st)
        got = [r["system_storage"]["status"] for r in b1["user_statements"]]
        self.assertEqual(got, ["restricted_by_user", "not_carried_by_system_policy", "kept_unconfirmed", "restricted_by_user", "restricted_by_user"])
        self.assertNotIn("applicable_now", got)                                    # 未確定を一般的な好みへ昇格させない
        self.assertEqual(b1["boundary_constraints"]["status"], "近い側（これより近いと近すぎる）だけの制約")
        self.assertTrue(any("片側だけの制約は、希望する距離の帯全体や最適な距離を表しません" in g for g in b1["reading_guide"]))
        self.assertTrue(any("対話履歴に判断材料が無いという意味ではありません" in g for g in b1["reading_guide"]))

    def test_inputs_identical_except_state_and_common_prompt(self):
        sel = PR.ABSelectorV3.__new__(PR.ABSelectorV3)
        for s in SNAPS:
            sts = PC.states_for(s)
            ma = PR.ABSelectorV3.messages(sel, s["common"], sts[PC.A])
            for c in (PC.B0, PC.B1):
                mb = PR.ABSelectorV3.messages(sel, s["common"], sts[c])
                self.assertEqual(ma[0], mb[0])                                     # 共通プロンプト sel-ab-v3 は A を含めて同じ
                ua, ub = json.loads(ma[1]["content"]), json.loads(mb[1]["content"])
                ua.pop("preference_state"), ub.pop("preference_state")
                self.assertEqual(ua, ub)
        self.assertNotIn("stated_by_user は利用者が明言し", PR.SYSTEM_PROMPT_AB_V3)
        self.assertEqual(PR.present_b0(SNAPS[0]["state"])["reading_guide"], PR.B0_READING_GUIDE)

    def test_gate_and_fake_run(self):
        with tempfile.TemporaryDirectory() as t:
            old = {k: os.environ.get(k) for k in ("PLAZA_API_LEDGER", "PLAZA_API_DISABLED")}
            os.environ["PLAZA_API_LEDGER"] = str(Path(t) / "l.jsonl")
            try:
                os.environ["PLAZA_API_DISABLED"] = "1"
                ids = ",".join(s["case_id"] for s in SNAPS[:2])
                PC.main(["run", "--out-dir", str(Path(t) / "o"), "--fake", "--only", ids])
                rep = PC.report(Path(t) / "o")
                self.assertEqual(rep["cells"]["by_status"]["ok"], 12)
                os.environ.pop("PLAZA_API_DISABLED")
                b = Path(t) / "b.json"
                b.write_text(json.dumps({"approvals": {}}), encoding="utf-8")
                with self.assertRaises(SystemExit) as cm:
                    PC.main(["run", "--out-dir", str(Path(t) / "r"), "--budget", str(b)])
                self.assertIn("承認", str(cm.exception))
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
