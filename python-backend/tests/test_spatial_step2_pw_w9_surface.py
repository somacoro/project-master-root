"""pw-dev-v9 担当 S（地表の種類別のまとまった利用可能面積）の単体テスト。API・通信は使わない。

人工の小さな場面（24 m × 12 m）と、境南の近似の公開の初期配置だけを使う。大きな候補集合の読み込み・作り直しはしない。
期待値は protocol/prereg_v9_surface.json の contrasts（計算の前に保存）と同じ。
"""
import copy
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "analysis"))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw_v9_surface as VS  # noqa: E402
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import scenes_pw as SP  # noqa: E402
from plaza_backend.consensus_w2.geo import geo_scopes  # noqa: E402
from plaza_backend.consensus_w3 import envs as ENVS  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene  # noqa: E402
from plaza_backend.consensus_w6.records6 import RecordStore6  # noqa: E402
from plaza_backend.consensus_w7.fast7 import FastEnvScene, fast_evaluator  # noqa: E402
from plaza_backend.consensus_w9 import surface9 as SF  # noqa: E402

sys.argv = _ARGV


def _box(regions, objects=()):
    scene = EnvScene(VS.box_spec(regions, objects))
    return scene, SF.SurfaceModel(scene, scopes=geo_scopes(scene)), scene.initial_state()


def _paved(rid, x0, z0, x1, z1):
    return VS._paved(rid, x0, z0, x1, z1)


_SAKAI = {}


def _sakai():
    if not _SAKAI:
        spec, _ = ENVS.sakai_v3()
        scene = FastEnvScene(spec)
        norm = EnvScene(ENVS.sakai_base()).normalization()
        ev = fast_evaluator(scene, norm)
        _SAKAI.update(scene=scene, ev=ev, st0=scene.initial_state())
    return _SAKAI


def _cand(scene, st, cid):
    f = scene.features(st)
    f.pop("_masks", None)
    return {"cand_id": cid, "state": st.to_json(), "features": f, "physical_key": CA.physical_key(st), "ops": [], "n_edits": 0, "order": 0}


def _with_variant(scene, st0, v):
    lawn = next(r for r in st0.regions.values() if r["use"] == "lawn")
    if v == lawn.get("variant"):
        return st0
    st, log = SW.apply_edits(scene, st0, [{"op": "set_region_variant", "id": lawn["id"], "variant": v}])
    assert all(x["result"] == "applied" for x in log)
    return st


class TestGeometryContrasts(unittest.TestCase):
    """条件書の対照 C1〜C8。"""

    def test_c1_contiguous(self):
        _, m, st = _box([_paved("R_p1", 2, 3, 14, 9)])
        a = m.area(st, ("paved",))
        self.assertEqual((a["usable"], a["raw_total"], a["absent"]), (72.0, 72.0, False))

    def test_c2_split_same_total(self):
        _, m, st = _box([_paved("R_p1", 2, 3, 8, 9), _paved("R_p2", 10, 3, 16, 9)])
        a = m.area(st, ("paved",))
        self.assertEqual((a["usable"], a["raw_total"]), (36.0, 72.0))        # 合計は同じ 72 m²、まとまりは半分

    def test_c3_too_narrow(self):
        _, m, st = _box([_paved("R_p1", 2, 4, 20, 8)])
        a = m.area(st, ("paved",))
        self.assertEqual((a["usable"], a["raw_total"], a["absent"]), (0.0, 72.0, False))    # 幅 4 m は 6 m に満たない。地表は存在する
        self.assertEqual(m.area(st, ("paved",), min_width_m=4.0)["usable"], 72.0)           # 必要な幅を 4 m にすれば全部が残る

    def test_c4_surface_absent(self):
        _, m, st = _box([])
        a = m.area(st, ("paved",))
        self.assertEqual((a["usable"], a["raw_total"], a["absent"]), (0.0, 0.0, True))      # 幅不足の 0 と、地表がない 0 を absent で分ける

    def test_c5_lawn_over_paved_not_double_counted(self):
        scene, m, st = _box([_paved("R_p1", 2, 3, 14, 9), {"id": "R_lawn", "use": "lawn", "labels": [], "shape": SP._rect(8, 3, 14, 9)}])
        p, l = m.area(st, ("paved",)), m.area(st, ("lawn",))
        self.assertEqual((p["usable"], l["usable"]), (36.0, 36.0))
        self.assertEqual(p["raw_total"] + l["raw_total"], 72.0)
        tot = sum(m.area(st, (s,))["raw_total"] for s in SF.SURFACES)
        self.assertEqual(tot, m.area(st, SF.SURFACES)["raw_total"])                          # 四つの地表はセルを分け合う（重複なし）
        self.assertEqual(tot, 288.0)

    def test_c6_scope_cut(self):
        _, m, st = _box([_paved("R_p1", 6, 3, 18, 9)])
        self.assertEqual(m.area(st, ("paved",))["usable"], 72.0)
        self.assertEqual(m.area(st, ("paved",), "東")["usable"], 36.0)
        self.assertEqual(m.area(st, ("paved",), "西")["usable"], 36.0)

    def test_c7_unknown_is_not_paved(self):
        _, m, st = _box([])
        self.assertEqual(m.area(st, ("unknown",))["usable"], 288.0)
        self.assertEqual(m.area(st, ("paved",))["usable"], 0.0)
        self.assertEqual(m.area(st, ("soil",))["usable"], 0.0)

    def test_c8_obstacle_reduces(self):
        _, m, st = _box([_paved("R_p1", 2, 3, 14, 9)], [SP._tree(1, 8.0, 6.0)])
        a = m.area(st, ("paved",))
        self.assertLess(a["usable"], 72.0)
        self.assertEqual(a["raw_total"], 72.0)
        self.assertLess(a["free_total"], 72.0)

    def test_any_equals_existing_event_area(self):
        for name, c in VS.CONTRASTS.items():
            scene, m, st = _box(c["regions"], c.get("objects", ()))
            self.assertEqual(m.area(st, SF.SURFACES)["usable"], scene.features(st)["event_area"], name)

    def test_excluded_and_path_regions_are_not_counted(self):
        regs = [_paved("R_p1", 2, 3, 14, 9), {"id": "R_path", "use": "path", "labels": [], "shape": SP._rect(7, 0, 9, 12)},
                {"id": "R_fac", "use": "facility", "labels": [], "shape": SP._rect(20, 8, 24, 12)}]
        scene, m, st = _box(regs)
        self.assertEqual(m.area(st, ("paved",))["raw_total"], 60.0)                           # 通路の下の舗装 2 m × 6 m は数えない
        self.assertEqual(m.area(st, SF.SURFACES)["usable"], scene.features(st)["event_area"])

    def test_unresolved_scope_gives_none(self):
        scene, _, st = _box([_paved("R_p1", 2, 3, 14, 9)])
        m = SF.SurfaceModel(scene, scopes={"中央": {"unresolved": "not_found"}})
        self.assertIsNone(m.area(st, ("paved",), "中央"))
        self.assertIsNone(m.area(st, ("paved",), "定義のない範囲"))


class TestSurfaceAttribute(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(SF.region_surface({"id": "a", "use": "paving"}), ("unknown", "no_attribute"))            # 用途 paving を硬質舗装とみなさない
        self.assertEqual(SF.region_surface({"id": "a", "use": "lawn"}), ("lawn", "use_lawn"))
        self.assertEqual(SF.region_surface({"id": "a", "use": "paving", "surface": "paved"}), ("paved", "region_field"))
        self.assertEqual(SF.region_surface({"id": "R_ground", "use": "paving"}, SF.ANNOTATIONS["sakaiminami_approx"]), ("soil", "environment_annotation"))

    def test_sakai_ground_is_soil_and_lsite_is_unknown(self):
        k = _sakai()
        d = SF.SurfaceModel(k["scene"]).describe()
        by = {r["id"]: r for r in d["regions"]}
        self.assertEqual(by["R_ground"]["surface"], "soil")
        self.assertEqual(by["R_lawn_c"]["surface"], "lawn")
        self.assertFalse(any(r["surface"] == "paved" for r in d["regions"]))                    # 既存の環境に硬質舗装はない
        ls = EnvScene(ENVS.lsite())
        self.assertEqual({r["id"]: r["surface"] for r in SF.SurfaceModel(ls).describe()["regions"]}["R_ground"], "unknown")


class TestSakaiShapes(unittest.TestCase):
    def test_event_area_same_but_surface_values_differ(self):
        k = _sakai()
        scene, st0 = k["scene"], k["st0"]
        m = SF.SurfaceModel(scene, scopes=k["ev"].rv.scopes)
        ev_vals, lawn_vals, soil_vals = [], [], []
        for v in VS.SHAPES5:
            st = _with_variant(scene, st0, v)
            f = scene.features(st)
            ev_vals.append(f["event_area"])
            lawn_vals.append(m.area(st, ("lawn",))["usable"])
            soil_vals.append(m.area(st, ("soil",))["usable"])
            self.assertEqual(m.area(st, SF.SURFACES)["usable"], f["event_area"])
            self.assertEqual(m.area(st, ("paved",))["absent"], True)
        self.assertEqual(len(set(ev_vals)), 1)
        self.assertEqual(len(set(lawn_vals)), 5)
        self.assertEqual(len(set(soil_vals)), 5)

    def test_overlay_does_not_change_state_or_existing_items(self):
        k = _sakai()
        scene, st0, ev = k["scene"], k["st0"], k["ev"]
        st = _with_variant(scene, st0, "small")
        before = copy.deepcopy(st.to_json())
        f_before = {x: scene.features(st)[x] for x in SW.FEATURES}
        x0, z0, x1, z1 = ev.rv.scopes["中央"]["rect"]
        mp = SF.SurfaceModel(scene, overlays=[SF.paved_overlay("A", SP._rect(x0, z0, x1, z1), "test")], scopes=ev.rv.scopes)
        a = mp.area(st, ("paved",), "中央")
        self.assertGreater(a["usable"], 0.0)
        self.assertEqual(st.to_json(), before)
        self.assertEqual({x: scene.features(st)[x] for x in SW.FEATURES}, f_before)
        self.assertEqual(mp.area(st, SF.SURFACES)["usable"], f_before["event_area"])
        self.assertEqual(SF.SurfaceModel(scene, scopes=ev.rv.scopes).area(st, ("paved",), "中央")["usable"], 0.0)   # 層を足さなければ舗装はない


class TestEvaluatorWrapper(unittest.TestCase):
    def test_existing_items_pass_through(self):
        k = _sakai()
        scene, st0, ev = k["scene"], k["st0"], k["ev"]
        wrap = SF.SurfaceEvaluator(ev, SF.SurfaceModel(scene))
        center = {"kind": "geographic", "label": "中央"}
        lawn_scope = {"kind": "use_region", "region_ids": ["R_lawn_c"], "label": "中央", "use": "lawn"}
        for v in ("none", "mid", "octagon"):
            c = _cand(scene, _with_variant(scene, st0, v), f"c_{v}")
            for item in SW.FEATURES:
                for sc in (None, center):
                    self.assertEqual(wrap.value(c, item, sc), ev.value(c, item, sc), (v, item, sc))
            self.assertEqual(wrap.value(c, "lawn_area", lawn_scope), ev.value(c, "lawn_area", lawn_scope))
            self.assertEqual(wrap.s_of(300.0, "event_area"), ev.s_of(300.0, "event_area"))
            self.assertEqual(wrap.value(c, "surf_any"), c["features"]["event_area"])
            self.assertIsNone(wrap.value(c, "surf_paved", lawn_scope))                         # 用途領域の範囲では数えない
        self.assertIs(wrap.norm, ev.norm)
        self.assertEqual(wrap.surface_norm["surf_paved"]["hi"], ev.norm["event_area"]["hi"])
        self.assertEqual(wrap.s_of(0.0, "surf_paved"), 0.0)


class TestTextRuleAndRecords(unittest.TestCase):
    def test_surface_from_text(self):
        self.assertEqual(SF.surface_from_text("広くて平らな舗装の広場がほしい")["surface"], "paved")
        self.assertEqual(SF.surface_from_text("石畳の広場")["surface"], "paved")
        self.assertEqual(SF.surface_from_text("土のままの広場を残したい")["surface"], "soil")
        self.assertEqual(SF.surface_from_text("芝生でイベントをしたい")["surface"], "lawn")
        self.assertEqual(SF.surface_from_text("イベントに使える広い場所がほしい")["status"], "undetermined")
        self.assertEqual(SF.surface_from_text("芝生と舗装の両方でイベントをしたい")["status"], "conflict")
        self.assertEqual(SF.surface_from_text("舗装でなくてよいのでイベントの場所がほしい")["status"], "undetermined")   # 直後の否定は採らない
        self.assertEqual(SF.surface_from_text("芝生でなくてもよい。舗装の広場がほしい")["surface"], "paved")

    def _ev(self, item, span, scope=None):
        return {"kind": "wish", "span": span, "person": "H5", "utterance_id": "H5-s01", "base_proposal_id": "P000", "rule": "t", "extractor": "t",
                "valid": {"scope": "persistent", "from_proposal": "P000"}, "target": {"item": item, "scope": scope}, "direction": "+", "change_marker": False,
                "evaluability": {"category": 1, "reason": "t"}}

    def test_retarget_keeps_other_fields(self):
        sc = {"kind": "geographic", "label": "中央", "basis": "t"}
        ev = self._ev("event_area", "催しに使える広くて平らな舗装の広場がほしい", sc)
        new, r = SF.retarget_event_surface(ev)
        self.assertEqual(new["target"]["item"], "surf_paved")
        self.assertEqual(new["retargeted_from"], "event_area")
        self.assertEqual(new["acquired_by"], "R2_added_rule")
        for k in ("person", "utterance_id", "base_proposal_id", "valid", "direction", "span"):
            self.assertEqual(new[k], ev[k])
        self.assertEqual(new["target"]["scope"], sc)
        self.assertEqual(ev["target"]["item"], "event_area")                                   # 元のイベントは変えない
        same, _ = SF.retarget_event_surface(self._ev("event_area", "イベントに使える広い場所がほしい"))
        self.assertEqual(same["target"]["item"], "event_area")
        self.assertEqual(same["surface_reading"]["status"], "undetermined")
        other = self._ev("seats", "舗装のそばにベンチがほしい")
        self.assertIs(SF.retarget_event_surface(other)[0], other)                              # 他の項目の希望には触れない

    def test_store_keeps_surface_wish_and_existing_behaviour(self):
        Store = SF.surface_store_class(RecordStore6)
        a, b = Store(["H5"]), RecordStore6(["H5"])
        e1 = self._ev("event_area", "（人工）イベント")
        for s in (a, b):
            s.apply(copy.deepcopy(e1))
        for m in ("A", "B", "E"):
            self.assertEqual(a.person_model("H5", m, "P000"), b.person_model("H5", m, "P000"))    # 既存の項目だけなら同じ人物モデル
        r = a.apply(self._ev("surf_paved", "（人工）舗装のまとまり"))
        self.assertEqual(r["class"], "new")
        self.assertEqual(r["log"]["cause"], "wishset_reinit")                                   # 項目の集合が変わったことによる再正規化
        self.assertEqual(a.person_model("H5", "B", "P000")["weights"], {"event_area": 0.5, "surf_paved": 0.5})
        self.assertEqual(a.person_model("H5", "E", "P000")["weights"], {"event_area": 0.5, "surf_paved": 0.5})
        r2 = a.apply({"kind": "importance_comparison", "span": "（人工）", "person": "H5", "utterance_id": "H5-c1", "base_proposal_id": "P000", "rule": "t", "extractor": "t",
                      "valid": {"scope": "persistent", "from_proposal": "P000"}, "target": {"items": ["surf_paved", "event_area"]},
                      "comparison": {"preferred": "surf_paved", "over": "event_area"}, "comparison_form": "explicit", "change_marker": False})
        self.assertNotEqual(r2["log"]["cause"], "wishset_reinit")                               # 比較の証拠による更新は別の原因として記録される
        self.assertEqual(a.person_model("H5", "A", "P000")["weights"], {"event_area": 0.5, "surf_paved": 0.5})
        wb, we = a.person_model("H5", "B", "P000")["weights"], a.person_model("H5", "E", "P000")["weights"]
        self.assertGreater(wb["surf_paved"], 0.5)
        self.assertGreater(we["surf_paved"], wb["surf_paved"] - 1e-9)
        with self.assertRaises(KeyError):                                                      # 既存の記録のクラスは地表別の項目を受け付けない（変えていない）
            b.apply(self._ev("surf_paved", "（人工）舗装のまとまり"))


if __name__ == "__main__":
    unittest.main()
