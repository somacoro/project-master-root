"""案A explicit_net_delta の検証（仕様: doc/research/net_delta_spec_and_prereg_2026-11-21.md）。"""
import copy
import math
import tempfile
import unittest

from tests.test_reported_issues import CFG, Harness
from plaza_backend.config import BACKEND_ROOT, load_config
from plaza_backend.learners import ExplicitNetDelta, replay
from plaza_backend.session import SessionService

NET, OLD = "explicit_net_delta", "explicit_retained_delta"
APPROACH, RETREAT = ("このベンチを木へ近づけて", ["bench-001"]), ("このベンチを木から離して", ["bench-001"])


def ev(eid, seq, fid="shade_proximity", pol=1, status="active", scope="general", episode="e0"):
    return {"evidence_id": eid, "seq": seq, "feature_id": fid, "polarity": pol, "status": status, "scope": scope,
            "episode_id": episode}


def inp(ep, rel, df, evidence):
    return {"episode_id": ep, "proposal_id": "p-" + ep, "relation_id": rel,
            "delta_f": {"shade_proximity": 0.0, "central_openness": 0.0, **df}, "evidence": evidence}


TREE, CENTER = "approach:bench->tree", "clear_center:bench"


class Session(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def run_steps(self, steps, learner=NET, h=None):
        h = h or Harness(self.tmp.name, learner)
        for text, sel in steps:
            r = h.say(text, sel)
            if r["status"] == "proposed":
                h.accept(r)
        return h

    # 1. 同じ配置に戻る往復を増やしても増幅しない
    def test_round_trips_do_not_amplify(self):
        ws, ws_old, d = [], [], []
        for n in range(0, 5):
            h = self.run_steps([("木陰が好き", [])] + [APPROACH] + [RETREAT, APPROACH] * n)
            ws.append(h.weights(NET)["shade_proximity"])
            ws_old.append(h.weights(OLD)["shade_proximity"])
            st = h.svc.state(h.sid)["scene"]
            b = next(o for o in st["objects"] if o["object_id"] == "bench-001")["position_m"]
            d.append(round(math.hypot(b["x"] - 5, b["z"] - 5), 6))
        self.assertEqual(len(set(d)), 1)                         # どの N でも同じ配置
        for w in ws:
            self.assertAlmostEqual(w, ws[0], places=12)          # 案A: 不変
        self.assertGreater(ws_old[-1], ws_old[0] * 4.9)          # 既定方式: N+1 倍に増える
        self.assertAlmostEqual(ws[0], ws_old[0], places=12)      # 往復なしでは一致

    # 2. 無関係な操作を挟んでも累積に含めない
    def test_unrelated_operations_not_accumulated(self):
        base = self.run_steps([("木陰が好き", []), APPROACH])
        w0 = base.weights(NET)["shade_proximity"]
        h = self.run_steps([("木陰が好き", []), APPROACH, ("少し左へ動かして", ["bench-002"]),
                            ("このベンチを動かして", ["bench-002"])])
        st = h.svc.state(h.sid)["preference_state"]
        dfs = [i["delta_f"]["shade_proximity"] for i in st["learning_inputs"][1:]]
        self.assertTrue(any(abs(x) > 1e-6 for x in dfs))          # 無関係な操作で木陰は変化している
        self.assertAlmostEqual(h.weights(NET)["shade_proximity"], w0, places=12)
        ledger = st["learners"][NET]["state"]["ledger"]
        self.assertEqual(ledger["ev001"]["episodes"], ["e001"])   # 関連 episode のみ

    # 3a. 異なる根拠・特徴は独立に累積
    def test_independent_features(self):
        h = self.run_steps([("木陰が好き", []), APPROACH, ("中央の余白が好き", []),
                            ("このベンチで中央を空けて", ["bench-002"])])
        led = h.svc.state(h.sid)["preference_state"]["learners"][NET]["state"]["ledger"]
        self.assertEqual({k: v["feature_id"] for k, v in led.items()},
                         {"ev001": "shade_proximity", "ev002": "central_openness"})
        w = h.weights(NET)
        self.assertGreater(w["shade_proximity"], 0)
        self.assertGreater(w["central_openness"], 0)
        self.assertAlmostEqual(w["central_openness"], led["ev002"]["contribution"], places=12)

    # 3b. 根拠の置換: 旧根拠は凍結し寄与は残る。新根拠は0から
    def test_replacement_freezes_old_contribution(self):
        h = self.run_steps([("木陰が好き", []), APPROACH, ("やっぱり木から離れて座る方が好き", []), RETREAT])
        st = h.svc.state(h.sid)["preference_state"]["learners"][NET]
        led = st["state"]["ledger"]
        self.assertTrue(led["ev001"]["frozen"])
        self.assertEqual(led["ev001"]["frozen_reason"], "superseded")
        self.assertAlmostEqual(led["ev001"]["contribution"], 0.3 * 0.278922, places=5)
        self.assertEqual(led["ev002"]["episodes"], ["e002"])
        self.assertAlmostEqual(st["state"]["u"]["shade_proximity"],
                               led["ev001"]["contribution"] + led["ev002"]["contribution"], places=12)
        # 4→3→4: 旧 +0.084 と新 −0.084 が相殺し 0（負にはならない＝案Aでも好み変更は未解決）
        self.assertAlmostEqual(h.weights(NET)["shade_proximity"], 0.0, places=9)

    # 3c. 再送（同じ採用・同じ episode の再適用）で二重計上しない
    def test_resend_and_duplicate_episode(self):
        h = Harness(self.tmp.name, NET)
        h.say("木陰が好き")
        r = h.say(*APPROACH)
        h.accept(r)
        w1 = h.weights(NET)
        f = h.svc.feedback(h.sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": "accept"})
        self.assertTrue(f["duplicate"])
        self.assertEqual(h.weights(NET), w1)
        learner = ExplicitNetDelta(CFG["learner"])
        x = inp("e1", TREE, {"shade_proximity": 0.2}, [ev("ev1", 1)])
        w, _, s1 = learner.step({"shade_proximity": 0.0, "central_openness": 0.0}, x, None)
        w2, a2, s2 = learner.step(w, x, s1)                       # 同じ episode を再適用
        self.assertEqual(w2, w)
        self.assertEqual(a2["evidence_decisions"][0]["decision"], "already_counted")

    # 3d. 保存・復元後も同じ状態から続く
    def test_persist_restore_continues(self):
        h = self.run_steps([("木陰が好き", []), APPROACH, RETREAT])
        svc2 = SessionService(CFG, self.tmp.name)
        h2 = Harness.__new__(Harness)
        h2.svc, h2.sid = svc2, h.sid
        self.assertEqual(svc2.state(h.sid)["preference_state"]["learners"][NET],
                         h.svc.state(h.sid)["preference_state"]["learners"][NET])
        self.run_steps([APPROACH], h=h2)
        ref = self.run_steps([("木陰が好き", []), APPROACH, RETREAT, APPROACH])
        self.assertAlmostEqual(h2.weights(NET)["shade_proximity"], ref.weights(NET)["shade_proximity"], places=12)
        # replay も同じ状態を再構成
        st = svc2.state(h.sid)["preference_state"]
        out = replay(st["learning_inputs"], list(st["learners"][NET]["weights"]), st["learner_settings"], [NET])
        self.assertEqual(out[NET]["weights"], st["learners"][NET]["weights"])


class Projection(unittest.TestCase):
    def setUp(self):
        self.cfg = copy.deepcopy(CFG["learner"])
        self.fids = {"shade_proximity": 0.0, "central_openness": 0.0}

    def run_inputs(self, xs, eta):
        self.cfg["eta"] = eta
        learner = ExplicitNetDelta(self.cfg)
        w, st, audits = dict(self.fids), None, []
        for x in xs:
            w, a, st = learner.step(w, x, st)
            audits.append(a)
        return w, st, audits

    def seq(self, n_round_trips):
        evs = [ev("ev1", 1), ev("ev2", 2, fid="central_openness")]
        xs = [inp("e1", TREE, {"shade_proximity": 0.3}, evs), inp("e2", CENTER, {"central_openness": 0.4}, evs)]
        for i in range(n_round_trips):
            xs.append(inp(f"r{i}a", TREE, {"shade_proximity": -0.3}, evs))
            xs.append(inp(f"r{i}b", TREE, {"shade_proximity": 0.3}, evs))
        return xs

    def test_without_projection(self):
        w, st, audits = self.run_inputs(self.seq(0), eta=0.3)
        self.assertEqual(audits[-1]["projection_scale"], 1.0)
        self.assertEqual(w, st["u"])

    def test_with_projection_is_path_independent(self):
        w0, st0, a0 = self.run_inputs(self.seq(0), eta=3.0)      # u=(0.9,1.2) ノルム1.5 > 1
        self.assertLess(a0[-1]["projection_scale"], 1.0)
        self.assertAlmostEqual(math.hypot(*w0.values()), 1.0, places=12)
        self.assertAlmostEqual(w0["shade_proximity"] / w0["central_openness"], 0.9 / 1.2, places=12)
        w3, st3, _ = self.run_inputs(self.seq(3), eta=3.0)
        for k in w0:
            self.assertAlmostEqual(w3[k], w0[k], places=12)       # 往復しても射影後の重みは同じ
        self.assertEqual(st3["u"], st0["u"])                      # 台帳は未射影のまま

    def test_existing_method_projection_is_path_dependent(self):
        # 参考: 既定方式は逐次射影なので往復で比率も変わる
        from plaza_backend.learners import ExplicitRetainedDelta
        self.cfg["eta"] = 3.0
        old = ExplicitRetainedDelta(self.cfg)
        res = []
        for n in (0, 3):
            w = dict(self.fids)
            for x in self.seq(n):
                w, _ = old.update(w, x)
            res.append(w)
        self.assertNotAlmostEqual(res[0]["shade_proximity"], res[1]["shade_proximity"], places=6)


class NotSolvedByNet(unittest.TestCase):
    """案Aの範囲外（解決しない）ことを固定する。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_too_close_correction_still_raises_weight(self):
        h = Harness(self.tmp.name, NET)
        for t, sel in [("木陰が好き", []), APPROACH, APPROACH, APPROACH,
                       ("少し木から離して", ["bench-001"]), ("少し木から離して", ["bench-001"])]:
            r = h.say(t, sel)
            if r["status"] == "proposed":
                h.accept(r)
        # 4→3→2→1→1.5→2.0: 正味の Δf>0 のため重みは正（望ましい距離 2.0m は表現されない）
        self.assertGreater(h.weights(NET)["shade_proximity"], 0.05)

    def test_temporary_round_trip_loses_retained_weight(self):
        # 事前登録 2.3: 一時的な離脱を含む1往復は正味0（既定方式は保持）。一時的除外のない当時の規則（凍結 v7）で確認
        h = Harness(self.tmp.name, NET, cfg=load_config(BACKEND_ROOT / "config" / "frozen" / "config_v7_2026-11-21.json"))
        for t, sel in [("木陰が好き", []), APPROACH, ("今日は一時的に木から離して", ["bench-001"])]:
            r = h.say(t, sel)
            if r["status"] == "proposed":
                h.accept(r)
        self.assertAlmostEqual(h.weights(NET)["shade_proximity"], 0.0, places=9)
        self.assertGreater(h.weights(OLD)["shade_proximity"], 0.08)


if __name__ == "__main__":
    unittest.main()
