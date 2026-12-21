"""pw-dev-v21 の単体テスト（研究 API を使わない）。重い対話（候補生成・選択・偽通信の通算）は作業単位の確認で行い、ここでは部品だけを確かめる。

  python -m unittest tests.test_spatial_step2_pw_w21
"""
import gzip
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
BE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BE))

from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w20 import persona20 as P20  # noqa: E402
from plaza_backend.consensus_w21 import accept21 as A21  # noqa: E402
from plaza_backend.consensus_w21 import boundary21 as B21  # noqa: E402
from plaza_backend.consensus_w21 import evaluate21 as E21  # noqa: E402
from plaza_backend.consensus_w21 import fh21 as FH21  # noqa: E402
from plaza_backend.consensus_w21 import interpret21 as I21  # noqa: E402
from plaza_backend.consensus_w21 import persona21 as P21  # noqa: E402
from plaza_backend.consensus_w21 import transport21 as T21  # noqa: E402

MK = "ZZ-" + "marker-1"          # テスト用の目印（実際の評価側の識別値ではない）


class TestBoundary(unittest.TestCase):
    def test_split_regression_has_no_ids(self):
        reg = {"c": {"same_as_saved": True, "artificial_conditions": {"n": 2, "n_met_next": 1, "newly_met": [MK], "lost": [], "unmet_next": ["q"], "values": {MK: [0, 1]}}}}
        pub, ev = B21.split_regression21(reg, lambda i: "X")
        self.assertNotIn(MK, json.dumps(pub))
        self.assertEqual(pub["c"]["artificial_conditions"]["n_newly_met_by_person"], {"X": 1})
        self.assertIn(MK, json.dumps(ev))

    def test_compressed_forms_are_scanned(self):
        with tempfile.TemporaryDirectory() as d:
            files = B21.make_violation_files21(Path(d) / "v", MK)
            self.assertEqual(len(files), 13)
            sc = B21.scan_scopes21({"v": {"root": Path(d) / "v", "exclude_parts": ()}}, [MK], Path(d) / "tmp")["scopes"]["v"]
            hit = {h["path"] for h in sc["hits"]} | {h["path"].split("!")[0] for h in sc["compressed_hits"]}
            for name in ("saved/t.json.xz", "saved/records.tar.xz", "saved/z.json.gz", "diff/changes.patch", "protocol/conditions/U.sources.json.gz"):
                self.assertIn(name, hit)

    def test_private_parts_are_excluded(self):
        with tempfile.TemporaryDirectory() as d:
            for part in B21.PRIVATE_PARTS21:
                p = Path(d) / "r" / part / "x.json"
                p.parent.mkdir(parents=True)
                p.write_text(json.dumps({"id": MK}))
            sc = B21.scan_scopes21({"r": {"root": Path(d) / "r"}}, [MK], Path(d) / "tmp")["scopes"]["r"]
            self.assertEqual(sc["n_hits"], 0)


class TestPersona(unittest.TestCase):
    def test_prompt_is_six_replacements(self):
        a, b = P20.PERSONA_PROMPT20.splitlines(), P21.PERSONA_PROMPT21.splitlines()
        self.assertEqual(len(a), len(b))
        self.assertEqual(sum(1 for x, y in zip(a, b) if x != y), 6)
        self.assertEqual(a[17:], b[17:])
        with self.assertRaises(ValueError):
            P21.build_prompt21("別の文")

    def _spec(self):
        desc = "雨上がりでも座って話せる所があるとよい。軒下の腰掛けは最低でも四つは要る。噴水はなくてもかまわない。"      # テスト用に作った文（どの班の資料・対照の資料とも別）
        sents = P21.split_sentences21(desc)
        kinds = [["purpose", "layout"], ["necessary"], ["not_required"]]
        spec = {"heading": "見出し", "sentences": [{"id": f"s{i}", "text": t, "kinds": k, "source": "description", "presented": True} for i, (t, k) in enumerate(zip(sents, kinds))],
                "explicit": {"quantities": ["s1"], "necessary_conditions": ["s1"], "prohibitions": [], "not_required": ["s2"]},
                "zones": [{"id": "z", "category": "rest", "position": "中央", "label": "休憩の場", "shape": {"type": "rect", "x0": 0, "z0": 0, "x1": 1, "z1": 1}, "from": ["s0"]}]}
        return spec, desc

    def test_spec_check_and_private(self):
        spec, desc = self._spec()
        self.assertTrue(all(P21.check_spec21(spec, desc, "見出し").values()))
        pr = P21.private21(spec, "0" * 64, {"rest": "休憩"})
        self.assertEqual(sorted(k for k in pr if k != "figure_sha256"), ["conditions_now", "description", "figure_legend", "heading"])
        self.assertEqual([x["text"] for x in pr["conditions_now"]["necessary_conditions"]], [spec["sentences"][1]["text"]])
        self.assertIsNone(pr["conditions_now"]["note"])
        self.assertNotIn(spec["sentences"][1]["text"], [x["text"] for x in pr["description"]])

    def test_no_conditions_note(self):
        spec, _ = self._spec()
        spec["sentences"][1]["kinds"] = ["layout"]
        pr = P21.private21(spec, "0" * 64, {"rest": "休憩"})
        self.assertEqual(pr["conditions_now"]["necessary_conditions"], [])
        self.assertEqual(pr["conditions_now"]["note"], P21.NO_CONDITIONS_NOTE21)

    def test_added_number_is_detected(self):
        spec, desc = self._spec()
        spec["sentences"][0]["text"] = spec["sentences"][0]["text"].replace("があるとよい", "が 5 席あるとよい")
        chk = P21.check_spec21(spec, desc, "見出し")
        self.assertFalse(chk["sentences_join_equals_source"])
        self.assertFalse(chk["explicit_quantity_matches_rule"])


class TestFH(unittest.TestCase):
    def test_ops_forms(self):
        p = lambda d: FH21.parse_output21(json.dumps(d))  # noqa: E731
        self.assertEqual(p({"status": "proposed"})[1], "schema_ops_missing")
        self.assertEqual(p({"status": "proposed", "ops": None})[1], "schema_ops_null")
        self.assertEqual(p({"status": "proposed", "ops": {}})[1], "schema_ops_type")
        self.assertEqual(p({"status": "proposed", "ops": []})[0]["ops_form"], "empty_list")
        self.assertIsNone(p({"status": "no_change", "ops": []})[1])
        self.assertEqual(p({"status": "no_change"})[1], "schema_ops_missing")


class TestAcceptance(unittest.TestCase):
    ATT = [{"proposal_id": "P001", "round": "round0", "valid": True}, {"proposal_id": "P002", "round": "round1", "valid": False}, {"proposal_id": "P003", "round": "round2", "valid": True}]

    def u(self, k, to, ch="accept"):
        return {"utterance_id": f"round{k}-X", "person": "X", "round": k, "text": "この案でよいです。", "reaction_choice": ch, "reaction_to": to}

    def test_time_aware_classes(self):
        self.assertEqual(A21.reaction_class21(self.u(1, "P001"), self.ATT), "accept_latest_valid")
        self.assertEqual(A21.reaction_class21(self.u(1, "P003"), self.ATT), "accept_not_yet_presented")
        self.assertEqual(A21.reaction_class21(self.u(2, "P002"), self.ATT), "accept_invalid_attempt")
        self.assertEqual(A21.reaction_class21(self.u(3, "P001"), self.ATT), "accept_old_proposal")
        self.assertEqual(A21.reaction_class21(self.u(3, "P009"), self.ATT), "accept_unknown_target")
        self.assertEqual(A21.reaction_class21(self.u(1, "P000"), self.ATT), "accept_initial")
        self.assertEqual(A21.reaction_class21(self.u(1, "P001", "hold"), self.ATT), "hold")

    def test_optional_wish(self):
        self.assertEqual(A21.optional_wishes21("この案でよいです。"), [])
        self.assertEqual(A21.optional_wishes21("この案でよいです。できれば席がもう少し増えるとうれしいです。")[0]["item"], "seats")

    def test_no_conditions_is_not_sufficient(self):
        pub = {"utterances": [self.u(1, "P001")], "attempt_log": self.ATT[:1], "proposals": [{"proposal_id": "P001", "valid": True, "state": {}}], "terminated": {"reason": "all_explicit_accept", "round": "round1", "proposal_id": "P001"}}
        r = A21.sufficiency_acceptance21(None, [], pub, ["X"])["X"]
        self.assertEqual((r["class"], r["counts_as_sufficient"], r["acceptance_class"]), ("no_conditions", None, "accepted_final_valid"))


class TestWindow(unittest.TestCase):
    def test_window(self):
        att = [{"round": "round0", "valid": True}, {"round": "round1", "valid": False}, {"round": "round2", "valid": False}, {"round": "round3", "valid": True}]
        self.assertEqual([E21.window21(att, s) for s in range(5)], [0, 1, 1, 1, 4])


class _BV:
    def __init__(self, v):
        self.v = v

    def value(self, X, base, item, sc):
        return self.v


class TestInterpret(unittest.TestCase):
    def it(self, **kw):
        d = {"type": "op_request", "span": "今回は屋根の下の席を増やしてほしい", "item": "covered_seats", "scope": {"type": "none", "labels": []}, "direction": "+", "quantity": None, "persistence": "this_turn", "unresolved": []}
        d.update(kw)
        return {"evidence": [d]}

    U = {"utterance_id": "round1-X", "person": "X", "text": "今回は屋根の下の席を増やしてほしいです。", "base_proposal_id": "P001"}

    def test_direction_goal_without_quantity(self):
        add, _ = I21.silent_op_requests21(self.it(), self.U, None, None, _BV(0.0), [])
        self.assertEqual((add[0]["kind"], add[0]["goal_type"], add[0]["direction"], add[0].get("quantity")), ("op_goal", "direction", "+", None))
        self.assertEqual(add[0]["valid"], {"scope": "this_turn", "from_proposal": "P001"})

    def test_held_when_unmeasurable_and_no_duplicate(self):
        add, _ = I21.silent_op_requests21(self.it(), self.U, None, None, _BV(None), [])
        self.assertEqual((add[0]["kind"], add[0]["usable"]), ("held13", False))
        have = [{"utterance_id": "round1-X", "kind": "op_goal", "span": "今回は屋根の下の席を増やしてほしい", "target": {"item": "covered_seats", "scope": None}}]
        self.assertEqual(I21.silent_op_requests21(self.it(), self.U, None, None, _BV(0.0), have)[0], [])

    def test_wish_is_not_converted(self):
        self.assertEqual(I21.silent_op_requests21(self.it(type="wish", persistence="persistent"), self.U, None, None, _BV(0.0), [])[0], [])


class TestTransport(unittest.TestCase):
    def design(self, **kw):
        cond = {"model_cfg": {"P": {"model": "m", "max_completion_tokens": 10}}, "system_sha": {"P": "s"}, "figure_shas": ["f"]}
        cond.update(kw)
        return T21.design21("pilot", T21.FAKE_RUN_PREFIX + "t", cond, {"approved_usd": 1.0, "max_attempts": 5, "max_billing_unknown": 2}, "A", ["d1"])

    def approval(self, d, led, **kw):
        from plaza_backend.consensus_w17 import send17 as S17
        st = S17.prefix_state(led, 1)
        a = {"approved_usd": 1.0, "approved_by": "mock", "approved_at": "t", "quote": "mock", "run_id": d["run_id"], "unit": "pilot", "design_sha256": d["design_sha256"], "ledger_at_approval_usd": st["usd"], "ledger_rows_at_approval": st["rows"],
             "ledger_sha256_at_approval": st["sha256"], "max_attempts": 5, "max_billing_unknown": 2, "budget_rule": "A", "mock": True}
        a.update(kw)
        return a

    def test_approval_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            led = Path(tmp) / "l.jsonl"
            led.write_text(json.dumps({"run_id": "old", "attempt_id": "a", "cost_usd": 0.1}) + "\n")
            d = self.design()
            self.assertEqual(T21.approval_problems21(self.approval(d, led), d["run_id"], d, led)[0], [])
            self.assertTrue(T21.approval_problems21(None, d["run_id"], d, led)[0])
            self.assertTrue(T21.approval_problems21(self.approval(d, led, mock=False), d["run_id"], d, led)[0])
            d2 = self.design(system_sha={"P": "changed"})
            self.assertTrue(any("design hash" in x for x in T21.approval_problems21(self.approval(d, led), d2["run_id"], d2, led)[0]))
            with open(led, "a") as f:
                f.write(json.dumps({"run_id": "someone", "attempt_id": "z", "cost_usd": 1}) + "\n")
            self.assertTrue(any("another run" in x for x in T21.approval_problems21(self.approval(d, led, ledger_rows_at_approval=1), d["run_id"], d, led)[0]))

    def test_real_paths_are_not_connected(self):
        d = self.design()
        with self.assertRaises(T21.NotConnected21):
            T21.approval_problems21({}, d["run_id"], d, None, mode="real")
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.jsonl"
            with self.assertRaises(T21.NotConnected21):
                T21.Gate21(d, None, d["run_id"], p, real_ledger_path=p)
            with self.assertRaises(T21.NotConnected21):
                T21.Gate21(d, None, d["run_id"], p, mode="real")

    def test_reuse_key_changes_with_signature(self):
        meta = {"impl": "x", "condition": "c", "env_key": "e", "permission": "p", "role": "P", "dialogue": "d", "method": "m", "history_sha": "h", "base_layout_key": "b"}
        self.assertNotEqual(RL13.reuse_key(dict(meta, condition="c|req:a"), "i"), RL13.reuse_key(dict(meta, condition="c|req:b"), "i"))

    def test_request_matches_design(self):
        d = self.design()
        fr = {"request": {"model": "m", "max_completion_tokens": 10, "messages": [{"role": "system", "content": "x"}, {"role": "user", "content": []}]}, "system_sha": "s"}
        self.assertEqual(T21.request_matches_design21(fr, "P", dict(d, conditions=dict(d["conditions"], model_cfg={"P": {"model": "m", "max_completion_tokens": 10, "n_images": 0}})), "f"), [])
        self.assertIn("system_prompt", T21.request_matches_design21(dict(fr, system_sha="other"), "P", dict(d, conditions=dict(d["conditions"], model_cfg={"P": {"model": "m", "max_completion_tokens": 10, "n_images": 0}})), "f"))
        self.assertIn("figure", T21.request_matches_design21(fr, "P", dict(d, conditions=dict(d["conditions"], model_cfg={"P": {"model": "m", "max_completion_tokens": 10, "n_images": 0}})), "other"))


if __name__ == "__main__":
    unittest.main()
