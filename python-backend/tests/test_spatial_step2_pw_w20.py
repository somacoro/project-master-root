"""pw-dev-v20 の単体テスト（研究 API を使わない）。重い対話（候補生成・選択・偽通信の通算）は作業単位の確認で行い、ここでは部品だけを確かめる。

  python -m unittest tests.test_spatial_step2_pw_w20
"""
import base64
import copy
import hashlib
import io
import os
import sys
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
BE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BE))

from plaza_backend.consensus_w18 import evaluate18 as E18  # noqa: E402
from plaza_backend.consensus_w18 import runner18 as RN18  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402
from plaza_backend.consensus_w20 import evaluate20 as E20  # noqa: E402
from plaza_backend.consensus_w20 import ideal20 as I20  # noqa: E402
from plaza_backend.consensus_w20 import persona20 as P20  # noqa: E402
from plaza_backend.consensus_w20 import send20 as S20  # noqa: E402


def png(w, h, color=(10, 20, 30)):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (w, h), color).save(b, format="PNG")
    return b.getvalue()


def wish(text):
    return E18.wishes_of(text)[0]


class TestGuards(unittest.TestCase):
    def test_delta_and_each_and_unit(self):
        t = "あと2席ほしいです。"
        rs, mt = E20.guard_of(dict(wish(t), item="seats"), t)
        self.assertTrue(any(r.startswith("delta_not_total") for r in rs))
        t = "東と西にそれぞれ2席ほしいです。"
        rs, _ = E20.guard_of(dict(wish(t), item="seats"), t)
        self.assertTrue(any(r.startswith("per_scope_each") for r in rs))
        rs, _ = E20.guard_of({"item": "lawn_area", "quantity": {"value": 2, "unit": "席"}, "matched": "芝生"}, "芝生を2席")
        self.assertTrue(any(r.startswith("unit_mismatch") for r in rs))

    def test_maintain_word(self):
        _, mt = E20.guard_of({"item": "seats", "quantity": None, "matched": "席"}, "席は今のままがいいです。")
        self.assertTrue(mt)

    def test_level_if_focus_guarded(self):
        self.assertEqual(E20.level_if_focus({"quantity": {"value": 3, "unit": "席"}, "level_guard20": ["delta_not_total（x）"]})[0], None)


class TestPersonaPrompt(unittest.TestCase):
    def test_three_replacements_only(self):
        a, b = RN19.PERSONA_PROMPT19.splitlines(), P20.PERSONA_PROMPT20.splitlines()
        self.assertEqual(len(a), len(b))
        self.assertEqual(sum(1 for x, y in zip(a, b) if x != y), 3)
        for c in RN19.CHOICES19:
            self.assertIn(c, P20.PERSONA_PROMPT20)
        self.assertFalse([w for w in RN18.METHOD_WORDS18 if w in P20.PERSONA_PROMPT20])

    def test_replacement_source_must_exist_once(self):
        with self.assertRaises(ValueError):
            P20.build_prompt20("別の文")


class TestSend20(unittest.TestCase):
    def setUp(self):
        self.fig, self.other, self.pub = png(40, 30), png(30, 40, (200, 0, 0)), png(50, 50, (0, 200, 0))
        self.fs = hashlib.sha256(self.fig).hexdigest()
        self.os_ = hashlib.sha256(self.other).hexdigest()
        self.ps = hashlib.sha256(self.pub).hexdigest()
        self.body = {"role": "P", "persona_id": "X", "private": {"description": "私的な説明", "conditions_now": {}, "figure_refs": ["private_image:X"], "figure_sha256": self.fs},
                     "public": {"scene": {"description": "公開"}, "utterances": [], "proposals": [], "image": {"label": "全員に見えている現在の配置図", "png_base64": base64.b64encode(self.pub).decode(), "sha256": self.ps}}}
        self.res = {self.fs: self.fig, self.os_: self.other}.get

    def test_body_has_real_images_and_prompt20(self):
        fr = S20.build_request20("P", self.body, figure_bytes=self.res)
        self.assertEqual(fr["n_images"], 2)
        self.assertEqual([m["sha256"] for m in fr["images"]], [self.fs, self.ps])
        self.assertEqual(fr["request"]["messages"][0]["content"], P20.PERSONA_PROMPT20)
        urls = [p["image_url"]["url"] for p in fr["request"]["messages"][1]["content"] if p["type"] == "image_url"]
        self.assertTrue(urls[0].endswith(base64.b64encode(self.fig).decode()))
        self.assertNotIn("figure_sha256", fr["request"]["messages"][1]["content"][0]["text"])
        self.assertNotEqual(fr["final_sha"], fr["log_sha"])

    def test_bound_rule_excludes_base64(self):
        fr = S20.build_request20("P", self.body, figure_bytes=self.res)
        self.assertEqual(fr["input_tokens_bound"], fr["text_bytes"] + 16 * 2 + 64 + RN19.IMAGE_TOKENS19 * 2)
        self.assertLess(fr["text_bytes"], fr["request_bytes"])

    def test_wrong_figure_hash_raises(self):
        b = copy.deepcopy(self.body)
        b["private"]["figure_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            S20.build_request20("P", b, figure_bytes=self.res)

    def test_scan_detects_swapped_and_group_figure(self):
        b = copy.deepcopy(self.body)
        b["private"]["figure_sha256"] = self.os_
        fr = S20.build_request20("P", b, figure_bytes=self.res)
        sc = S20.scan_final20(fr, [], "P", own_figure_sha=self.fs, figure_shas=[self.fs, self.os_])
        self.assertIn("image1_not_own_figure", sc["images"]["problems"])
        self.assertFalse(sc["ok"])
        ok = S20.scan_final20(S20.build_request20("P", self.body, figure_bytes=self.res), [], "P", own_figure_sha=self.fs, figure_shas=[self.fs, self.os_])
        self.assertTrue(ok["ok"])

    def test_scan_markers_ignore_base64(self):
        fr = S20.build_request20("P", self.body, figure_bytes=self.res)
        self.assertTrue(S20.scan_final20(fr, ["私的な説明"], "P", own_figure_sha=self.fs, figure_shas=[self.fs])["marker_hits"])

    def test_tile_tokens(self):
        self.assertEqual(S20.image_tokens_tile(512, 512), 85 + 170)
        self.assertEqual(S20.image_tokens_tile(100, 100, "low"), 85)


class TestIdeal20(unittest.TestCase):
    def st(self, benches, lawn=(0, 0, 10, 10)):
        return {"objects": [{"id": f"b{i}", "type": "bench", "x": x, "z": z} for i, (x, z) in enumerate(benches)],
                "regions": [{"id": "L", "use": "lawn", "shape": {"type": "rect", "x0": lawn[0], "z0": lawn[1], "x1": lawn[2], "z1": lawn[3]}}]}

    def test_objects(self):
        o = I20.object_diff(self.st([(1, 1), (20, 20)]), self.st([(20, 20), (4, 1), (30, 30)]))["bench"]
        self.assertAlmostEqual(o["pos_err_max_m"], 3.0)
        self.assertEqual((o["ref_only"], o["layout_only"]), (0, 1))

    def test_regions(self):
        r = I20.region_overlap(self.st([]), self.st([], lawn=(0, 0, 5, 10)), "lawn")
        self.assertEqual((r["area_ref_m2"], r["area_layout_m2"]), (100.0, 50.0))
        self.assertAlmostEqual(r["iou"], 0.5, places=2)


class TestSufficiencyAcceptance(unittest.TestCase):
    class Mz:
        def value(self, st, item, scope):
            return st["v"]

    def pub(self, choice3="accept", text3="この案でよいです。"):
        u = [{"utterance_id": "round0-X", "person": "X", "round": 0, "text": "席がほしいです。"},
             {"utterance_id": "round1-X", "person": "X", "round": 1, "text": "もう少し席がほしいです。", "reaction_choice": "request_change", "reaction_to": "P001"},
             {"utterance_id": "round2-X", "person": "X", "round": 2, "text": text3, "reaction_choice": choice3, "reaction_to": "P002"}]
        return {"utterances": u, "proposals": [{"proposal_id": "P001", "valid": True, "state": {"v": 1}}, {"proposal_id": "P002", "valid": True, "state": {"v": 3}}],
                "attempt_log": [{"round": "round0", "proposal_id": "P001", "valid": True}, {"round": "round1", "proposal_id": "P002", "valid": True}], "terminated": {"reason": "all_explicit_accept", "proposal_id": "P002"}}

    def test_first_sufficiency_and_accept_are_separate(self):
        c = [{"id": "k", "person": "X", "item": "seats", "scope": None, "op": ">=", "threshold": 3}]
        r = E20.sufficiency_acceptance20(self.Mz(), c, self.pub())["X"]
        self.assertEqual((r["class"], r["first_sufficiency_attempt"], r["first_accept_of_sufficient"]), ("sufficient_and_accepted", "P002", "round2-X"))
        r = E20.sufficiency_acceptance20(self.Mz(), c, self.pub(choice3="hold"))["X"]
        self.assertEqual(r["class"], "sufficient_not_accepted")
        c2 = [dict(c[0], threshold=10)]
        r = E20.sufficiency_acceptance20(self.Mz(), c2, self.pub())["X"]
        self.assertEqual((r["class"], r["accepted_without_sufficiency"]), ("not_sufficient", ["round2-X"]))


if __name__ == "__main__":
    unittest.main()
