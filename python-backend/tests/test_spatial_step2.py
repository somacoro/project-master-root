"""空間的共有配置・ステップ2（plaza_backend/consensus）のテスト。API を使わない。

python -m unittest tests.test_spatial_step2 -v（python-backend で実行）

構造化イベント・限定した日本語規則（ja-rules-v1）での動作確認であり、自然対話の性能や合意形成支援の有効性の検証ではない。
"""
import copy
import itertools
import math
import random
import unittest

import numpy as np

from plaza_backend.consensus import assign as AS
from plaza_backend.consensus import compromise as CP
from plaza_backend.consensus import relations2 as R2
from plaza_backend.consensus.model import SharedScene, image_ref
from plaza_backend.consensus.parse_ja import parse
from plaza_backend.consensus.prefs import PreferenceStore, candidates_from_relset
from plaza_backend.consensus.session import Session
from plaza_backend.spatial import evaluate as EV
from plaza_backend.spatial import relations as RL
from plaza_backend.spatial import spec as SP

ANCH = [{"id": "T1", "type": "tree", "x": 6.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 14.0, "z": 5.0}]
FAST = {"starts": 8, "iters": 300}


def _scene(n_bench=2, stall=False):
    inv = [{"type": "bench", "count": n_bench, "interchangeable": True}]
    init = [{"id": f"bench#{k + 1}", "type": "bench", "x": 4.0 + 4.0 * k, "z": 2.0, "yaw_deg": 0.0} for k in range(n_bench)]
    if stall:
        inv.append({"type": "stall", "count": 1, "interchangeable": False, "ids": ["S1"]})
        init.append({"id": "S1", "type": "stall", "x": 10.0, "z": 8.0, "yaw_deg": 180.0})
    spec = SP.build_public_spec(ANCH, inv)
    return SharedScene(spec, init)


def obj(i):
    return {"kind": "object", "id": i}


def lin(lo=None, hi=None, source="stated"):
    return {"lo": lo, "hi": hi, "unit": "m", "source": source}


def dist(subj, ref, band):
    return [{"rel": {"type": "distance", "subject": subj, "reference": ref}, "bands": {"distance_m": band}}]


def op(kind, actor, **kw):
    return dict({"op": kind, "actor": actor}, **kw)


def _dist_S1_T1(layout):
    L = {o["id"]: o for o in layout}
    return math.hypot(L["S1"]["x"] - 6.0, L["S1"]["z"] - 5.0)


class Assignment(unittest.TestCase):
    def test_hungarian_matches_bruteforce_rectangular(self):
        rng = random.Random(7)
        for _ in range(60):
            r = rng.randint(1, 5)
            c = rng.randint(r, 6)
            C = [[round(rng.uniform(0, 10), 3) for _ in range(c)] for _ in range(r)]
            cols, total = AS.hungarian(C)
            got = sum(C[i][j] for i, j in enumerate(cols))
            best = min(sum(C[i][p[i]] for i in range(r)) for p in itertools.permutations(range(c), r))
            self.assertAlmostEqual(got, best, places=9)
            self.assertAlmostEqual(total, best, places=9)
            self.assertEqual(len(set(cols)), r)

    def test_match_same_cost_as_permutation_on_small_case(self):
        spec = SP.build_public_spec(ANCH, [{"type": "bench", "count": 3, "interchangeable": True}])
        truth = [{"id": f"b{k}", "type": "bench", "role": "movable", "x": 3.0 + 3 * k, "z": 2.0 + k, "yaw_deg": 30.0 * k} for k in range(3)]
        pred = [{"id": f"bench#{k + 1}", "type": "bench", "x": 9.2 - 3 * k, "z": 4.1 - k, "yaw_deg": 10.0 + 25 * k} for k in range(3)]
        old = EV.match(truth, pred, spec)
        new = AS.match_hungarian(truth, pred, spec)
        self.assertTrue(AS.isclose(AS.objective_of(old, truth, pred, spec), AS.objective_of(new, truth, pred, spec), 1e-9))
        self.assertEqual(new["assign_version"], "assign-hungarian-v1")


class Records(unittest.TestCase):
    def setUp(self):
        self.scene = _scene(2, stall=True)
        self.st = PreferenceStore(self.scene, ["A", "B"])
        r = self.st.apply(op("add_wish", "A", payload={"components": dist(obj("S1"), obj("T1"), lin(hi=2.5))}))
        self.assertEqual(r["status"], "applied")
        self.wid = r["created"][0]

    def test_ownership_and_system_fields(self):
        r = self.st.apply(op("change_wish", "B", wish_id=self.wid, payload={"changes": {"bands": {"0": {"distance_m": lin(hi=9.0)}}}}))
        self.assertEqual((r["status"], r["code"]), ("rejected", "not_owner"))
        r = self.st.apply(op("withdraw_wish", "B", wish_id=self.wid))
        self.assertEqual(r["code"], "not_owner")
        r = self.st.apply(op("add_wish", "A", payload={"owner": "B", "components": dist(obj("S1"), obj("T1"), lin(lo=1.0))}))
        self.assertEqual(r["code"], "system_field")
        r = self.st.apply(op("add_wish", "C", payload={"components": dist(obj("S1"), obj("T1"), lin(lo=1.0))}))
        self.assertEqual(r["code"], "unknown_person")
        # 他人のスロットは参照できない
        r = self.st.apply(op("add_wish", "A", payload={"components": dist({"kind": "slot", "id": "B:u1:s1", "type": "bench"}, obj("T1"), lin(hi=3.0))}))
        self.assertEqual(r["code"], "bad_reference")
        r = self.st.apply(op("add_wish", "A", payload={"components": dist(obj("S1"), obj("T1"), {"lo": 1.0, "hi": None, "unit": "m"})}))
        self.assertEqual(r["code"], "missing_provenance")
        self.assertEqual(self.st.wishes[self.wid]["components"][0]["bands"]["distance_m"]["hi"], 2.5)

    def test_change_keeps_history_and_others_coexist(self):
        r = self.st.apply(op("add_wish", "B", payload={"components": dist(obj("S1"), obj("T1"), lin(lo=5.0))}))
        self.assertEqual(r["status"], "applied")
        r = self.st.apply(op("change_wish", "A", wish_id=self.wid, utterance_id="u9",
                             payload={"changes": {"bands": {"0": {"distance_m": lin(hi=3.0)}}}}))
        self.assertEqual(r["status"], "applied")
        w = self.st.wishes[self.wid]
        self.assertEqual(w["version"], 2)
        h = w["history"][-1]
        self.assertEqual(h["utterance_id"], "u9")
        self.assertEqual(h["old"]["bands"][0]["distance_m"]["hi"], 2.5)
        act = self.st.active()
        self.assertEqual(sorted(x["wish_id"] for x in act["wishes"]), ["A:w001", "B:w001"])
        r = self.st.apply(op("change_wish", "A", wish_id=self.wid, payload={"changes": {"components": []}}))
        self.assertEqual(r["code"], "field_not_changeable")

    def test_candidates_are_unconfirmed_and_bands_contain_observation(self):
        spec = self.scene.spec
        objs = [dict(a, yaw_deg=None) for a in ANCH] + [
            {"id": "bench#1", "type": "bench", "x": 6.0, "z": 7.6, "yaw_deg": 180.0},
            {"id": "bench#2", "type": "bench", "x": 12.0, "z": 2.5, "yaw_deg": 10.0},
            {"id": "S1", "type": "stall", "x": 9.0, "z": 8.0, "yaw_deg": 180.0}]
        rs = RL.build_relations(RL.grounded_from_layout(objs, spec), spec, {"kind": "test"})
        cands = candidates_from_relset(rs, "A", "img-A", self.scene)
        self.assertTrue(cands)
        for c in cands:
            self.assertEqual(c["status"], "observed_unconfirmed")
            for qn, ob in c["observation"].items():
                b = c["component"]["bands"][qn]
                self.assertEqual(b["source"], "short_text_granularity")
                v = ob["value"]
                if b.get("period"):
                    self.assertLessEqual(abs(((v - b["center"] + 180) % 360) - 180), b["halfwidth"] + 1e-6)
                else:
                    self.assertTrue((b["lo"] is None or v >= b["lo"] - 1e-6) and (b["hi"] is None or v <= b["hi"] + 1e-6), (qn, v, b))
        # ベンチは本人の理想図のスロット、露店・木は共有 ID
        self.assertEqual(image_ref("A", "bench#2", self.scene), {"kind": "slot", "id": "A:img:bench#2", "type": "bench"})
        self.assertEqual(image_ref("A", "S1", self.scene), {"kind": "object", "id": "S1"})
        r = self.st.apply({"op": "add_candidates", "actor": "A", "owner": "A", "candidates": cands})
        self.assertEqual(r["code"], "not_system")
        r = self.st.apply({"op": "add_candidates", "actor": "system", "owner": "A", "candidates": cands})
        self.assertEqual(r["status"], "applied")
        r = self.st.apply(op("confirm_candidate", "B", candidate_id=cands[0]["candidate_id"]))
        self.assertEqual(r["code"], "not_owner")


class Measures(unittest.TestCase):
    def test_relations2_agrees_with_step1_measure(self):
        P = {"T1": {"x": 6.0, "z": 5.0, "yaw": 0.0}, "b": {"x": 8.3, "z": 2.1, "yaw": 47.0}, "c": {"x": 12.0, "z": 7.5, "yaw": 200.0}}
        for t, q in (("distance", "distance_m"), ("direction", "bearing_deg")):
            a = R2.measure({"type": t, "subject": obj("b"), "reference": obj("T1")}, P)[q]
            b = RL.measure_batch({"type": t, "subject": obj("b"), "reference": obj("T1")}, P)[q]
            self.assertAlmostEqual(float(a), float(b), places=9)
        a = R2.measure({"type": "faces", "subject": obj("b"), "reference": obj("c")}, P)["offset_deg"]
        b = RL.measure_batch({"type": "faces", "subject": "b", "reference": obj("c")}, P)["offset_deg"]
        self.assertAlmostEqual(float(a), float(b), places=9)

    def test_band_excess_and_solve_margin(self):
        self.assertEqual(R2.excess(3.0, lin(lo=2.0, hi=4.0)), 0.0)
        self.assertAlmostEqual(R2.excess(1.5, lin(lo=2.0, hi=4.0)), 0.5)
        self.assertAlmostEqual(R2.excess(4.6, lin(lo=2.0, hi=None)), 0.0)
        m = CP.PARAMS["solve_margin"]
        b = CP.shrink_band(lin(lo=2.0, hi=4.0), m)
        self.assertAlmostEqual(b["lo"], 2.05)
        self.assertAlmostEqual(b["hi"], 3.95)
        b = CP.shrink_band(lin(lo=2.0, hi=2.04), m)
        self.assertEqual(b["lo"], b["hi"])
        b = CP.shrink_band({"center": 0.0, "halfwidth": 15.0, "period": 360.0, "unit": "deg", "source": "s"}, m)
        self.assertAlmostEqual(b["halfwidth"], 14.0)

    def test_pairings(self):
        self.assertEqual(len(list(R2._pairings(4))), 3)
        self.assertEqual(len(list(R2._pairings(5))), 15)
        self.assertEqual(len(list(R2._pairings(6))), 15)


class Parser(unittest.TestCase):
    def setUp(self):
        self.scene = _scene(2, stall=True)
        self.st = PreferenceStore(self.scene, ["A", "B"])

    def _p(self, text, speaker="A", **ctx):
        return parse(text, speaker, self.scene, self.st, dict({"utterance_id": "u1", "event_id": "e1"}, **ctx))

    def test_qualitative_and_clarification_and_unsupported(self):
        r = self._p("ベンチを向かい合わせたい")
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["ops"][0]["payload"]["components"][0]["rel"]["type"], "facing_pair")
        r = self._p("木1から2〜4mにしたい")
        self.assertEqual(r["status"], "clarification")
        self.assertEqual(r["ops"][0]["op"], "record_clarification")
        r = self._p("ベンチは不規則がいい")
        self.assertEqual(r["status"], "unsupported")
        self.assertTrue(all(o["op"] == "record_unsupported" for o in r["ops"]))
        # 向きの相対訂正を移動に読み替えない
        r = self._p("ベンチ1をもう少し右に向けて", proposal_id="P001", proposal_layout=self.scene.initial_layout())
        self.assertEqual(r["status"], "unsupported")
        self.assertFalse(any(o["op"] == "add_op_target" for o in r["ops"]))
        # 否定を逆の希望に読み替えない（明示の不可条件は除く）
        lay = self.scene.initial_layout()
        for text in ("露店は木1から2m以内は嫌", "ベンチ1を木1から3m以上は離さないで", "ベンチは左右対称じゃなくていい",
                     "露店を木1にもう少し近づけないで", "露店は木1から4mまでなら受け入れられない", "さっきの希望は取り消さないで"):
            r = self._p(text, proposal_id="P001", proposal_layout=lay)
            self.assertEqual(r["status"], "clarification", text)
            self.assertEqual([o["op"] for o in r["ops"]], ["record_clarification"], text)
        r = self._p("露店が木1から5m未満なのは絶対に嫌")
        self.assertEqual(r["ops"][0]["op"], "add_hard_limit")
        r = self._p("まだ決められない", proposal_id="P001", proposal_layout=lay)
        self.assertEqual(r["ops"][0]["payload"]["response"], "hold")
        r = self._p("こんにちは")
        self.assertEqual((r["status"], r["ops"]), ("no_match", []))

    def test_stated_band_and_hard_limit(self):
        r = self._p("露店は木1から5m以上がいい", "B")
        b = r["ops"][0]["payload"]["components"][0]["bands"]["distance_m"]
        self.assertEqual((r["ops"][0]["op"], b["lo"], b["hi"], b["source"]), ("add_wish", 5.0, None, "stated"))
        r = self._p("露店を木1から2m以上は絶対に離さないで")
        self.assertEqual(r["ops"][0]["op"], "add_hard_limit")

    def test_relative_correction_needs_a_proposal(self):
        r = self._p("露店を木1にもう少し近づけて")
        self.assertNotEqual(r["status"], "ok")
        lay = self.scene.initial_layout()
        r = self._p("露店を木1にもう少し近づけて", proposal_id="P001", proposal_layout=lay)
        self.assertEqual(r["status"], "ok")
        t = r["ops"][0]
        self.assertEqual(t["op"], "add_op_target")
        band = t["payload"]["components"][0]["bands"]["distance_m"]
        d0 = _dist_S1_T1(lay)
        self.assertEqual(band["source"], "system_step_rule")
        self.assertAlmostEqual(band["hi"], d0 - 0.25, places=3)
        self.assertEqual(r["ops"][-1]["payload"]["response"], "request_change")

    def test_acceptance_words(self):
        r = self._p("これでいい", proposal_id="P001", proposal_layout=self.scene.initial_layout())
        self.assertEqual(r["ops"][0]["payload"]["response"], "accept")
        r = self._p("考えさせて", proposal_id="P001", proposal_layout=None)
        self.assertEqual(r["ops"][0]["payload"]["response"], "hold")


class SessionFlow(unittest.TestCase):
    def _sess(self, max_rounds=3):
        scene = _scene(2, stall=True)
        st = PreferenceStore(scene, ["A", "B"])
        return Session(scene, st, max_rounds=max_rounds, gen_params=FAST), st

    def _react(self, s, who, resp, pid):
        return s.handle({"kind": "ops", "speaker": who, "ops": [op("reaction", who, payload={"proposal_id": pid, "response": resp})]})

    def test_acceptance_does_not_change_wishes_and_needs_everyone(self):
        s, st = self._sess()
        s.handle({"kind": "ops", "speaker": "A", "ops": [op("add_wish", "A", payload={"components": dist(obj("S1"), obj("T1"), lin(hi=4.0))})]})
        s.handle({"kind": "propose"})
        before = st.person_digest("A")
        self._react(s, "A", "accept", "P001")
        self.assertEqual(st.person_digest("A"), before)
        summ = s.handle({"kind": "close_round"})["results"][0]
        self.assertEqual(summ["reactions"], {"A": "accept", "B": "no_response"})
        self.assertFalse(summ["all_accept_same_proposal"])
        self.assertEqual(s.status, "open")
        # 新しい案に対し、旧案への受容は数えない
        s.handle({"kind": "propose"})
        self._react(s, "A", "accept", "P001")
        self._react(s, "B", "accept", "P002")
        summ = s.handle({"kind": "close_round"})["results"][0]
        self.assertEqual(summ["reactions"]["A"], "no_response")
        self.assertEqual(len(summ["stale_reactions"]), 1)
        self.assertEqual(s.status, "open")
        s.handle({"kind": "propose"})
        self._react(s, "A", "accept", "P003")
        self._react(s, "B", "accept", "P003")
        summ = s.handle({"kind": "close_round"})["results"][0]
        self.assertTrue(summ["all_accept_same_proposal"])
        self.assertEqual(s.end["end_status"], "agreed")
        e = s.handle({"kind": "propose"})
        self.assertEqual(e["results"][0]["code"], "session_ended")

    def test_speaker_mismatch_and_unknown_proposal(self):
        s, st = self._sess()
        e = s.handle({"kind": "ops", "speaker": "B", "ops": [op("add_wish", "A", payload={"components": dist(obj("S1"), obj("T1"), lin(hi=4.0))})]})
        self.assertEqual(e["results"][0]["code"], "speaker_mismatch")
        e = self._react(s, "A", "accept", "P009")
        self.assertEqual(e["results"][0]["code"], "unknown_proposal")
        self.assertFalse(st.wishes)

    def test_incompatible_hard_limits_give_no_agreement_with_reason(self):
        s, st = self._sess(max_rounds=1)
        s.handle({"kind": "ops", "speaker": "A", "ops": [op("add_hard_limit", "A", payload={"components": dist(obj("S1"), obj("T1"), lin(hi=2.0))})]})
        s.handle({"kind": "ops", "speaker": "B", "ops": [op("add_hard_limit", "B", payload={"components": dist(obj("S1"), obj("T1"), lin(lo=5.0))})]})
        r = s.handle({"kind": "propose"})["results"][0]
        self.assertEqual((r["status"], r["reason"]), ("no_agreement", "hard_limits_incompatible"))
        self.assertIsNone(s.current["layout"])
        e = self._react(s, "A", "accept", "P001")
        self.assertEqual(e["results"][0]["code"], "nothing_to_accept")
        s.handle({"kind": "close_round"})
        self.assertEqual(s.end["end_status"], "round_limit")
        self.assertEqual(s.end["last_reason"], "hard_limits_incompatible")
        self.assertEqual(len(st.hard_limits), 2)

    def test_technical_failure_is_recorded(self):
        s, st = self._sess()
        s.handle({"kind": "inject_failure", "what": "unit-test"})
        r = s.handle({"kind": "propose"})["results"][0]
        self.assertEqual(r["status"], "technical_failure")
        self.assertEqual(s.end["end_status"], "technical_failure")
        self.assertIn("unit-test", s.record()["proposals"][0]["error"])

    def test_relative_correction_moves_next_proposal(self):
        s, st = self._sess(max_rounds=3)
        s.handle({"kind": "ops", "speaker": "A", "ops": [op("add_wish", "A", payload={"components": dist(obj("S1"), obj("T1"), lin(hi=2.5))})]})
        s.handle({"kind": "ops", "speaker": "B", "ops": [op("add_wish", "B", payload={"components": dist(obj("S1"), obj("T1"), lin(lo=5.0))})]})
        s.handle({"kind": "propose"})
        d1 = _dist_S1_T1(s.current["layout"])
        e = s.handle({"kind": "utterance", "speaker": "A", "text": "露店を木1にもう少し近づけて", "utterance_id": "uA2"})
        self.assertEqual(e["parse"]["status"], "ok")
        s.handle({"kind": "close_round"})
        s.handle({"kind": "propose"})
        d2 = _dist_S1_T1(s.current["layout"])
        self.assertLessEqual(d2, d1 - 0.25 + 1e-3)
        self.assertGreaterEqual(d2, d1 - 1.0 - 1e-3)
        pp = s.current["per_person"]
        self.assertIn("dissatisfaction_D", pp["B"])
        # 操作目標は次の案だけに使い、希望には昇格しない
        self.assertEqual(len([w for w in st.wishes.values() if w["owner"] == "A"]), 1)
        self.assertEqual(st.op_targets["A:t001"]["status"], "used")


if __name__ == "__main__":
    unittest.main()
