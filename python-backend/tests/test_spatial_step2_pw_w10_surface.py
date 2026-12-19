"""pw-dev-v10 担当 S（地表別評価の対話処理への接続と、公開環境の定義と候補集合の分離）の単体テスト。API・通信は使わない。

人工の小さな場面（24 m × 12 m。芝生の形の候補 3 種、置き場 3）と、境南の近似の公開の初期配置だけを使う。R2 の保存記録・大きな候補集合は読まない。
発話は人工の文と模擬の抽出出力（実LLM の抽出ではない）。
"""
import copy
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import scenes_pw as SP  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w3 import envs as ENVS  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w7 import context7 as CX7  # noqa: E402
from plaza_backend.consensus_w7 import fast7 as F7  # noqa: E402
from plaza_backend.consensus_w9 import surface9 as SF9  # noqa: E402
from plaza_backend.consensus_w10 import interpret10 as I10  # noqa: E402
from plaza_backend.consensus_w10 import pipeline10 as P10  # noqa: E402
from plaza_backend.consensus_w10 import select10 as S10  # noqa: E402
from plaza_backend.consensus_w10 import surface10 as SF10  # noqa: E402
from plaza_backend.consensus_w10.records10 import RecordStore10  # noqa: E402

PERSONS = ["H4", "H5"]
NONE = SP._rect(12, 6, 12, 6)
HALF = SP._rect(12, 3, 18, 9)
FULL = SP._rect(6, 3, 18, 9)
XL = SP._rect(4, 3, 20, 9)             # 中央の外接矩形（6〜18）の外へ出る人工の追加候補


def box_spec():
    """人工の小さな場面（24 m × 12 m）。地面は用途 paving（地表の注記なし）。中央の芝生は なし／半分／全部 の 3 種。置き場 3（うち 1 つは木の近く）。"""
    W, H = 24.0, 12.0
    lawn = {"id": "R_lawn", "use": "lawn", "labels": ["中央"], "shape": copy.deepcopy(NONE), "variant": "none", "variants": {"none": copy.deepcopy(NONE), "half": copy.deepcopy(HALF), "full": copy.deepcopy(FULL)}}
    s = {"scene_id": "surface10_test_box", "title": "v10 の単体テスト用の人工の場面", "purpose": "単体テスト", "source": {"kind": "researcher_artificial", "note": "研究者が作った人工の場面"},
         "site": {"width_m": W, "depth_m": H, "landmarks": [], "entries": [], "axes": "x 東・z 北（m）"},
         "initial": {"regions": [{"id": "R_ground", "use": "paving", "labels": [], "shape": SP._rect(0, 0, W, H)}, lawn], "objects": [SP._tree(1, 1.0, 1.0)]},
         "slots": [SP._slot("S_w", 3.0, 6.0, 90), SP._slot("S_e", 21.0, 6.0, 270), SP._slot("S_t", 3.0, 1.5, 90, True)],
         "edit_permission": copy.deepcopy(SP.PERMISSION_COMMON), "settings": copy.deepcopy(SP.SETTINGS_COMMON)}
    s["edit_permission"]["types"]["bench"].update(min_count=0, max_count=3)
    s["settings"]["excluded_uses"] = ["outside", "facility"]
    return s


CFG = {"persons": PERSONS, "modes": ["A", "B", "E"], "apply_mode": "B", "tie_rule": "tie-public-change-v1", "store": {"unresolved_policy": "hold_renorm", "contradiction_policy": "keep_both_and_flag"},
       "gen": {"max_edits": 2}, "max_proposals": 5}


def mock(type_, span, item=None, label=None, direction=None, persistence="persistent", **kw):
    it = copy.deepcopy(I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(type=type_, span=span, item=item, direction=direction, persistence=persistence)
    if label:
        it["scope"] = {"type": "label", "labels": [label], "logic": None, "text": None}
    it.update(kw)
    return it


T4 = "中央に広い芝生の広場がほしいです"
T5 = "中央に、催しに使える広くて平らな舗装の広場がほしいです"
T5_PLAIN = "中央に、催しに使える広い広場がほしいです"
ACC = {"reference": "current", "label": None}


def env_of(paved=True, spec=None):
    return SF10.PublicEnv(spec or box_spec(), CFG, name="box", with_paved_center=paved)


def run(utts, raw, rules=None, env=None, spec=None, artificial=None, hook=None):
    env = env or env_of()
    spec = spec or box_spec()
    inp = R4.build_support_input4(spec, utts, [], (), copy.deepcopy(CFG), None, None)
    return P10.run_support10(inp, rules=rules, raw_outputs=raw, event_source="reinterpret", context_provider=env.context_provider(spec, CFG), artificial_events=artificial, row_hook=hook, surface=env.surface())


def utt(uid, person, text, k=0):
    return {"utterance_id": uid, "person": person, "text": text, "round": f"round{k}"}


def open_round(h5_text=T5):
    utts = [utt("H4-0", "H4", T4), utt("H5-0", "H5", h5_text)]
    raw = {"H4-0": {"evidence": [mock("wish", T4, "lawn_area", "中央", "+")]}, "H5-0": {"evidence": [mock("wish", h5_text, "event_area", "中央", "+")]}}
    return utts, raw


def active(rr, p):
    return sorted(k for k, w in rr["records_after"][p]["wishes"].items() if w["status"] == "active")


def lawn_variant(state_json):
    return next(r for r in state_json["regions"] if r["use"] == "lawn").get("variant")


class TestPublicEnv(unittest.TestCase):
    def test_base_definitions(self):
        env = env_of()
        self.assertEqual(tuple(env.scopes["中央"]["rect"]), (6, 3, 18, 9))
        self.assertEqual(env.norm["lawn_area"]["hi"], 72.0)
        self.assertEqual(env.surface_layers[0]["shape"], {"type": "rect", "x0": 6, "z0": 3, "x1": 18, "z1": 9})
        self.assertTrue(env.surface_layers[0]["artificial"])
        d = env.describe()
        self.assertEqual([r["id"] for r in d["editable"]["regions_with_shape_candidates"]], ["R_lawn"])
        self.assertEqual([r["id"] for r in d["fixed"]["regions"]], ["R_ground"])

    def test_frozen_definitions_do_not_change_with_added_candidates(self):
        env = env_of()
        cs1 = SF10.extend_candidates(box_spec(), variants={"R_lawn": {"xl": XL}}, slots=[SP._slot("S_t2", 1.0, 3.25, 0, True)])
        self.assertTrue(env.check_candidate_spec(cs1)["ok"])
        cx = env.context(cs1, CFG)
        self.assertEqual(tuple(cx["ev"].rv.scopes["中央"]["rect"]), (6, 3, 18, 9))
        self.assertEqual(cx["norm"], env.norm)
        self.assertEqual(cx["surface"]["overlays"][0]["shape"], env.surface_layers[0]["shape"])
        self.assertEqual(cx["env"]["scopes_recomputed_from_candidate_spec"]["中央"]["rect"], [4, 3, 20, 9])

    def test_unfrozen_context_changes_center_norm_and_paved_layer(self):
        env = env_of()
        cs1 = SF10.extend_candidates(box_spec(), variants={"R_lawn": {"xl": XL}}, slots=[SP._slot("S_t2", 1.0, 3.25, 0, True)])
        cx = env.context(cs1, CFG, freeze=False)
        self.assertEqual(tuple(cx["ev"].rv.scopes["中央"]["rect"]), (4, 3, 20, 9))
        self.assertEqual(cx["norm"]["lawn_area"]["hi"], 96.0)
        self.assertGreater(cx["norm"]["rest_seats"]["hi"], env.norm["rest_seats"]["hi"])
        self.assertEqual(cx["norm"]["event_area"]["hi"], env.norm["event_area"]["hi"])          # 候補が地面の中に収まるので、イベントの尺度は変わらない
        self.assertEqual(cx["surface"]["overlays"][0]["shape"]["x0"], 4)
        d0, d1 = SF10.definition_values(box_spec()), SF10.definition_values(cs1)
        self.assertNotEqual(d0["center_rect"], d1["center_rect"])
        self.assertEqual(d1["n_slots_near_tree"], d0["n_slots_near_tree"] + 1)

    def test_candidate_spec_check_rejects_environment_changes(self):
        env = env_of()
        for change in (lambda s: s["initial"]["objects"][0].update(x=2.0), lambda s: s["site"].update(width_m=25.0), lambda s: s["settings"].update(event_min_width_m=4.0),
                       lambda s: s["initial"]["regions"][1]["variants"]["half"].update(x0=11.0), lambda s: s["slots"].pop()):
            s2 = box_spec()
            change(s2)
            self.assertFalse(env.check_candidate_spec(s2)["ok"])
            with self.assertRaises(SF10.EnvMismatch):
                env.context(s2, CFG)

    def test_frozen_context_equals_existing_context_on_base_spec(self):
        spec, _ = ENVS.sakai_v3()
        env = SF10.PublicEnv(spec, {}, name="sakai")
        cx, old = env.context(spec, {}), CX7.build_context7(spec, {}, fast=True)
        self.assertEqual(cx["norm"], old["norm"])
        self.assertEqual(SF10._scopes_json(cx["ev"].rv.scopes), SF10._scopes_json(old["ev"].rv.scopes))
        self.assertEqual(cx["vocab"], old["vocab"])
        c = cx["props"]["P000"]
        for item, lab in (("event_area", "中央"), ("seats", "南"), ("lawn_area", "中央")):
            sc = {"kind": "geographic", "label": lab}
            self.assertEqual(cx["ev"].value(c, item, sc), old["ev"].value(old["props"]["P000"], item, sc))

    def _sets(self):
        cs0 = box_spec()
        cs1 = SF10.extend_candidates(cs0, variants={"R_lawn": {"xl": XL}}, slots=[SP._slot("S_t2", 1.0, 3.25, 0, True)])
        out = {}
        for name, sp in (("CS0", cs0), ("CS1", cs1)):
            scene = F7.FastEnvScene(sp)
            out[name] = CG.generate(scene, scene.initial_state(), "P001_", 2, None, "P000")[0]
        return cs0, cs1, out

    def _score(self, env, spec, cands, freeze):
        cx = env.context(spec, CFG if freeze else {k: v for k, v in CFG.items()}, freeze=freeze)
        ev = P10.surface_evaluator(cx["ev"], cx["scene"], cx["surface"])
        cen = {"kind": "geographic", "label": "中央"}
        lawn = {"kind": "use_region", "region_ids": ["R_lawn"], "label": "中央", "use": "lawn"}
        pms = {"H4": {"weights": {"lawn_area": 1.0}, "subs": {"lawn_area": [{"scope": lawn, "scope_key": "use:R_lawn", "wish_id": None}]}, "suff": {}},
               "H5": {"weights": {"event_area": 0.5, "surf_paved": 0.5}, "subs": {"event_area": [{"scope": cen, "scope_key": "geo:中央", "wish_id": None}], "surf_paved": [{"scope": cen, "scope_key": "geo:中央", "wish_id": None}]}, "suff": {}}}
        base = next(c for c in cands if c["n_edits"] == 0)
        r = S10.score10(ev, cands, pms, None, base, {"tie_rule": "tie-public-change-v1"}, rules={}, base_id="P000")
        vals = {c["physical_key"]: (ev.value(c, "event_area", cen), ev.value(c, "surf_paved", cen), ev.value(c, "seats", cen)) for c in cands}
        return r, vals

    def test_common_candidates_have_equal_values_when_frozen(self):
        cs0, cs1, sets = self._sets()
        env = env_of()
        k0, k1 = {c["physical_key"]: c for c in sets["CS0"]}, {c["physical_key"]: c for c in sets["CS1"]}
        self.assertTrue(set(k0) <= set(k1))
        self.assertGreater(len(k1), len(k0))
        r0, v0 = self._score(env, cs0, sets["CS0"], True)
        r1, v1 = self._score(env, cs1, sets["CS1"], True)
        for pk in k0:
            a, b = r0["by_id"][k0[pk]["cand_id"]], r1["by_id"][k1[pk]["cand_id"]]
            self.assertEqual(v0[pk], v1[pk])
            self.assertEqual({p: (v["U"], v["s"]) for p, v in a["per_person"].items()}, {p: (v["U"], v["s"]) for p, v in b["per_person"].items()})
            self.assertEqual((a["F"], a["M"], a["total"]), (b["F"], b["M"], b["total"]))

    def test_common_candidates_differ_without_freeze(self):
        cs0, cs1, sets = self._sets()
        env = env_of()
        k0, k1 = {c["physical_key"]: c for c in sets["CS0"]}, {c["physical_key"]: c for c in sets["CS1"]}
        r0, v0 = self._score(env, cs0, sets["CS0"], False)
        r1, v1 = self._score(env, cs1, sets["CS1"], False)
        self.assertTrue(any(v0[pk] != v1[pk] for pk in k0))
        self.assertTrue(any(r0["by_id"][k0[pk]["cand_id"]]["total"] != r1["by_id"][k1[pk]["cand_id"]]["total"] for pk in k0))

    def test_rebase_state_adds_candidates_only(self):
        cs0 = box_spec()
        cs1 = SF10.extend_candidates(cs0, variants={"R_lawn": {"xl": XL}})
        st0 = EnvScene(cs0).initial_state()
        st1 = SF10.rebase_state(st0, cs1)
        self.assertIn("xl", st1.regions["R_lawn"]["variants"])
        self.assertNotIn("xl", st0.regions["R_lawn"]["variants"])
        self.assertEqual(CA.physical_key(st0), CA.physical_key(st1))

    def test_scope_capacity_and_stated_quantity(self):
        env = env_of(paved=False)
        cap = SF10.scope_capacity(env, "中央")
        self.assertEqual(cap["rect_area_m2"], 72.0)
        self.assertEqual(cap["max_event_area_no_objects_m2"], 72.0)
        q = SF10.quantity_vs_scope(env, "event_area", "中央", 100.0)
        self.assertFalse(q["satisfiable_within_scope"])
        self.assertTrue(q["satisfiable_site_wide"])
        self.assertTrue(SF10.quantity_vs_scope(env, "event_area", "中央", 72.0)["satisfiable_within_scope"])


class TestSurfaceInDialogue(unittest.TestCase):
    def _digest(self):
        box = {}

        def hook(mode, r, cands, base_cand, ev, ctx):
            box[(ctx["round"], mode)] = [(x["cand_id"], x["rank"], x["total"], tuple(sorted((p, v["U"]) for p, v in x["per_person"].items()))) for x in r["rows"]]
        return box, hook

    def test_surface_rule_off_and_on_agree_without_surface_word(self):
        utts, raw = open_round(T5_PLAIN)
        b0, h0 = self._digest()
        b1, h1 = self._digest()
        r0 = run(utts, raw, {}, hook=h0)
        r1 = run(utts, raw, {"surface": True}, hook=h1)
        self.assertEqual(b0, b1)
        self.assertEqual(active(r1["rounds"][0], "H5"), ["event_area|geo:中央"])
        self.assertEqual(r0["rounds"][0]["selection"]["B"]["chosen_physical_key"], r1["rounds"][0]["selection"]["B"]["chosen_physical_key"])

    def test_rule_off_keeps_existing_item_even_with_surface_word(self):
        utts, raw = open_round()
        r0 = run(utts, raw, {})
        self.assertEqual(active(r0["rounds"][0], "H5"), ["event_area|geo:中央"])
        self.assertIsNone(r0["surface"])

    def test_retarget_by_rule_records_surface_item_and_route(self):
        utts, raw = open_round()
        r1 = run(utts, raw, {"surface": True})
        rr = r1["rounds"][0]
        self.assertEqual(active(rr, "H5"), ["surf_paved|geo:中央"])
        exp = [x for x in r1["records_export"]["H5"] if x["type"] == "wish"]
        self.assertEqual(exp[0]["item"], "surf_paved")
        s = rr["selection"]["B"]
        self.assertEqual(list(s["weights"]["H5"]), ["surf_paved"])
        self.assertTrue(r1["surface"]["overlays"][0]["artificial"])
        vals = [d["value"] for d in s["per_person_chosen"]["H5"]["detail"]["surf_paved"]]
        self.assertIn(vals[0], (0.0, 36.0, 72.0))

    def test_item_switch_changes_values_of_same_candidates(self):
        utts, raw = open_round()
        b0, h0 = self._digest()
        b1, h1 = self._digest()
        run(utts, raw, {}, hook=h0)
        run(utts, raw, {"surface": True}, hook=h1)
        self.assertNotEqual(b0, b1)

    def test_rule_route_equals_artificial_route(self):
        utts, raw = open_round()
        env = env_of()
        r2 = run(utts, raw, {"surface": True}, env=env)
        raw4 = {"H4-0": raw["H4-0"], "H5-0": {"evidence": []}}
        art = {"H5-0": [SF10.surface_event("H5", "H5-0", "P000", "surf_paved", {"kind": "geographic", "label": "中央", "basis": env.scopes["中央"]["basis"]})]}
        r4 = run(utts, raw4, {"surface": True}, env=env, artificial=art)
        a, b = r2["rounds"][0]["selection"]["B"], r4["rounds"][0]["selection"]["B"]
        self.assertEqual((a["chosen_physical_key"], a["total_chosen"], a["U_chosen"]), (b["chosen_physical_key"], b["total_chosen"], b["U_chosen"]))
        self.assertEqual(r4["artificial"]["events"][0]["acquired_by"], "R3_artificial")
        self.assertEqual(active(r2["rounds"][0], "H5"), active(r4["rounds"][0], "H5"))

    def test_environment_without_paving_gives_zero_for_all_candidates(self):
        utts, raw = open_round()
        box, hook = self._digest()
        vals = set()

        def h(mode, r, cands, base_cand, ev, ctx):
            for c in cands:
                vals.add(ev.value(c, "surf_paved", {"kind": "geographic", "label": "中央"}))
        run(utts, raw, {"surface": True}, env=env_of(paved=False), hook=h)
        self.assertEqual(vals, {0.0})

    def test_chosen_plan_becomes_next_base(self):
        utts, raw = open_round()
        utts += [utt("H4-1", "H4", "この案でよいです。", 1), utt("H5-1", "H5", "この案でよいです。", 1)]
        raw["H4-1"] = {"evidence": [mock("acceptance", "この案でよいです", persistence="this_proposal", proposal_ref=ACC)]}
        raw["H5-1"] = {"evidence": [mock("acceptance", "この案でよいです", persistence="this_proposal", proposal_ref=ACC)]}
        rec = run(utts, raw, {"surface": True})
        r0, r1 = rec["rounds"][0], rec["rounds"][1]
        self.assertFalse(r0["adopted_given_proposal"])
        self.assertTrue(r0["applied_all"])
        self.assertEqual(r1["base"], "P001")
        st = next(p for p in rec["proposals"] if p["proposal_id"] == "P001")["state"]
        self.assertEqual(CA.physical_key(SW.State.from_json(st)), r0["physical_key_after"])
        self.assertEqual(rec["terminated"]["reason"], "all_explicit_accept")
        self.assertEqual(rec["event_log_summary"]["duplicate_applications_skipped"], 0)

    def _change_dialogue(self):
        utts, raw = open_round()
        t1 = "やはり舗装の広場はいりません。土のままの広い広場がほしいです。"
        utts += [utt("H5-1", "H5", t1, 1)]
        raw["H5-1"] = {"evidence": [mock("withdrawal", "やはり舗装の広場はいりません", "event_area", "中央", None, change_marker=True), mock("wish", "土のままの広い広場がほしいです", "event_area", "中央", "+")]}
        return utts, raw

    def test_core_retargets_wish_but_not_withdrawal(self):
        utts, raw = self._change_dialogue()
        rec = run(utts, raw, {"surface": True})
        self.assertEqual(active(rec["rounds"][1], "H5"), ["surf_paved|geo:中央", "surf_soil|geo:中央"])       # コアのままでは、舗装の希望が残る（未対応の確認）

    def test_extended_retarget_withdraws_surface_wish_and_is_restored(self):
        utts, raw = self._change_dialogue()
        with SF10.extended_retarget(I10):
            rec = run(utts, raw, {"surface": True})
        self.assertIs(I10.SF9, SF9)
        self.assertEqual(active(rec["rounds"][1], "H5"), ["surf_soil|geo:中央"])
        w = rec["rounds"][1]["records_after"]["H5"]["wishes"]["surf_paved|geo:中央"]
        self.assertEqual(w["status"], "withdrawn")
        with self.assertRaises(RuntimeError):
            with SF10.extended_retarget(I10):
                raise RuntimeError("x")
        self.assertIs(I10.SF9, SF9)

    def test_artificial_withdrawal_removes_surface_wish(self):
        store = RecordStore10(PERSONS, CFG["store"])
        cen = {"kind": "geographic", "label": "中央", "basis": "t"}
        store.apply(dict(SF10.surface_event("H5", "u1", "P000", "surf_paved", cen), ev_id=None))
        self.assertEqual(store.person_model("H5", "B", "P000")["weights"], {"surf_paved": 1.0})
        store.apply(dict(SF10.surface_event("H5", "u2", "P000", "surf_soil", cen), ev_id=None))
        self.assertEqual(sorted(store.person_model("H5", "A", "P000")["weights"]), ["surf_paved", "surf_soil"])
        r = store.apply(dict(SF10.surface_event("H5", "u3", "P000", "surf_paved", cen, kind="withdrawal"), ev_id=None))
        self.assertEqual(r["class"], "withdrawn")
        self.assertEqual(store.person_model("H5", "B", "P000")["weights"], {"surf_soil": 1.0})

    def test_known_gap_min_level_stays_on_event_area(self):
        t = "中央に、催しに使える舗装の広場を30 m²以上ほしいです"
        utts = [utt("H4-0", "H4", T4), utt("H5-0", "H5", t)]
        raw = {"H4-0": {"evidence": [mock("wish", T4, "lawn_area", "中央", "+")]}, "H5-0": {"evidence": [mock("wish", t, "event_area", "中央", "+")]}}
        rec = run(utts, raw, {"surface": True, "level": True})
        lv = [x for x in rec["records_export"]["H5"] if x["type"] == "level"]
        self.assertEqual([(x["item"], x["value"]) for x in lv], [("event_area", 30.0)])               # 希望は surf_paved、最低水準は event_area のまま（コアの未対応）
        self.assertEqual(active(rec["rounds"][0], "H5"), ["surf_paved|geo:中央"])


class TestRetargetExtension(unittest.TestCase):
    def _ev(self, kind, span, item="event_area"):
        return {"kind": kind, "span": span, "target": {"item": item, "scope": {"kind": "geographic", "label": "中央"}}, "direction": "+" if kind == "wish" else None}

    def test_wish_same_as_surface9(self):
        e = self._ev("wish", "舗装の広場がほしい")
        self.assertEqual(SF10.retarget_event(e)[0], SF9.retarget_event_surface(e)[0])

    def test_withdrawal_with_and_without_negation(self):
        for span in ("やはり舗装の広場はいりません", "舗装はいらない", "舗装でなくてよい"):
            new, r = SF10.retarget_event(self._ev("withdrawal", span))
            self.assertEqual(new["target"]["item"], "surf_paved", span)
            self.assertEqual(new["acquired_by"], "R2_added_rule")
        new, _ = SF10.retarget_event(self._ev("not_required", "土の広場は必ずしも要りません"))
        self.assertEqual(new["target"]["item"], "surf_soil")

    def test_conflict_and_no_word_keep_item(self):
        for span in ("舗装でなく土の広場", "広場の希望は取り下げます"):
            new, r = SF10.retarget_event(self._ev("withdrawal", span))
            self.assertEqual(new["target"]["item"], "event_area", span)
            self.assertIn(new["surface_reading"]["status"], ("conflict", "undetermined"))

    def test_non_insistence_is_not_a_surface_wish(self):
        """事後追加: 「芝生にこだわらず」を芝生の希望として読まない（surface9 の規則は芝生の希望に付け替える）。"""
        e = self._ev("wish", "中央は芝生にこだわらず、イベントに使えるまとまった空間を残したいです")
        self.assertEqual(SF9.retarget_event_surface(e)[0]["target"]["item"], "surf_lawn")          # v9 の規則の誤読（記録）
        new, r = SF10.retarget_event(e)
        self.assertEqual(new["target"]["item"], "event_area")
        self.assertEqual(new["surface_reading"]["status"], "undetermined")
        e2 = self._ev("wish", "芝生でなくてもよいので、舗装の広場がほしい")
        self.assertEqual(SF10.retarget_event(e2)[0]["target"]["item"], "surf_paved")

    def test_other_items_untouched(self):
        e = self._ev("withdrawal", "舗装の広場はいりません", item="seats")
        self.assertEqual(SF10.retarget_event(e)[0], e)


class TestHelpers(unittest.TestCase):
    def test_classify_change(self):
        self.assertEqual(SF10.classify_change(0.1, 0.2), "双方の改善")
        self.assertEqual(SF10.classify_change(0.1, 0.0), "片方の改善と他方の維持")
        self.assertEqual(SF10.classify_change(0.1, -0.2), "一方の改善と他方の悪化")
        self.assertEqual(SF10.classify_change(0.0, 0.0), "双方の維持")
        self.assertEqual(SF10.classify_change(0.0, -0.1), "片方の悪化と他方の維持")
        self.assertEqual(SF10.classify_change(-0.1, -0.1), "双方の悪化")

    def test_surface_event_only_for_surface_items(self):
        with self.assertRaises(ValueError):
            SF10.surface_event("H5", "u", "P000", "event_area")
        e = SF10.surface_event("H5", "u", "P000", "surf_paved", kind="level_goal", level={"value": 50.0})
        self.assertEqual((e["level"]["bound"], e["level"]["value"], e["acquired_by"]), ("min", 50.0, "R3_artificial"))

    def test_extend_candidates_rejects_existing_names(self):
        with self.assertRaises(ValueError):
            SF10.extend_candidates(box_spec(), variants={"R_lawn": {"half": XL}})
        with self.assertRaises(ValueError):
            SF10.extend_candidates(box_spec(), slots=[SP._slot("S_w", 5.0, 6.0, 90)])


if __name__ == "__main__":
    unittest.main()
