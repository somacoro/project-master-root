"""Bの前に固定した未見発話の整合（どのモデルにも入力しない）。"""
import csv
import hashlib
import json
import unittest

from plaza_backend.config import BACKEND_ROOT
from plaza_backend.llm_interpreter import SYSTEM_PROMPT

DOC = BACKEND_ROOT.parent / "doc" / "research"


class Unseen(unittest.TestCase):
    def setUp(self):
        p = DOC / "eval_v2" / "extraction_unseen_v1.json"
        if not p.exists():
            self.skipTest("未見発話が無い（成功とは数えない）")
        self.d = json.loads(p.read_text(encoding="utf-8"))

    def test_frozen_hash_and_spans(self):
        body = json.dumps(self.d["items"], ensure_ascii=False, sort_keys=True)
        self.assertEqual(hashlib.sha256(body.encode()).hexdigest(), self.d["sha256"])
        for x in self.d["items"]:
            for e in x["expected"]:
                self.assertIn(e["span"], x["utterance"])
                self.assertIn(e["extract"], ("required", "optional"))
                self.assertIn(e["retention"], ("general", "task_policy", "this_op", "undecidable"))

    def test_not_seen_in_dev_gold_or_prompt(self):
        seen = {i["utterance"] for i in json.loads((DOC / "interp_gold_v1.json").read_text(encoding="utf-8"))["items"]}
        seen |= {r["utterance"] for r in csv.DictReader(open(DOC / "state_formation" / "utterance_labels_draft_v2.csv", encoding="utf-8-sig"))}
        for x in self.d["items"]:
            self.assertNotIn(x["utterance"], seen)
            self.assertNotIn(x["utterance"].rstrip("。"), SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
