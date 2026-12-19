"""pw-dev-v11 の単体テスト（送信なし。PLAZA_API_DISABLED=1）。

  規則の切替（既定は v10 と同じ）、範囲への追加の依頼の読み（否定・条件の語）、記録（範囲への追加の依頼は重みを変えない）、
  達成条件（追加の読みの違い、条件付きの希望の有効期間、対象の撤去による失効）、通路（格子の上の接続、基準案との比較）、
  公開環境と探索候補の分離（置き場・芝生の形・型を限った編集の生成、中心を含む連結空間、共通候補の鍵）、
  対話処理（規則を既定にした時の v10 との一致、保存と再開）、保存した診断の要約の照合。
候補集合（作業用の場所）には依存しない。保存した要約がない時は、その照合だけを飛ばす。
"""
import copy
import os
import sys
import unittest
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "analysis"))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v11 as V11  # noqa: E402
import spatial_step2_pw_v11_checks as CK  # noqa: E402

sys.argv = _ARGV
import numpy as np  # noqa: E402

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w10 import move10 as MV10  # noqa: E402
from plaza_backend.consensus_w10 import pipeline10 as P10  # noqa: E402
from plaza_backend.consensus_w10.rules10 import RULES10_OFF  # noqa: E402
from plaza_backend.consensus_w11 import conditions11 as CD11  # noqa: E402
from plaza_backend.consensus_w11 import env11 as E11  # noqa: E402
from plaza_backend.consensus_w11 import interpret11 as I11  # noqa: E402
from plaza_backend.consensus_w11 import paths11 as PA11  # noqa: E402
from plaza_backend.consensus_w11 import pipeline11 as P11  # noqa: E402
from plaza_backend.consensus_w11.rules11 import RULES11_NEW, RULES11_OFF, is_v6_equivalent, is_v10_equivalent, rules11, v10_part  # noqa: E402

R, V7, V9 = V11.R, V11.V7, V11.V9
PERSONS = V11.PERSONS
mk, lab = CK.mk, CK.lab
BT = CK.BT
_C = {}


def cx2():
    if "cx" not in _C:
        _C["cx"] = V11.context("r2B", 2)
    return _C["cx"]


def st2():
    return SW.State.from_json(cx2()["props"]["P002"]["state"])


def one_edit():
    """P002 からの 1 編集の候補（名指しの対象 bench#3）。"""
    if "one" not in _C:
        _C["one"] = MV10.generate_named(cx2()["scene"], st2(), "T_", 1, {"max_candidates": 5000, "max_seconds": 600.0}, "P002", ["bench#3"])[0]
    return _C["one"]


class Rules(unittest.TestCase):
    def test_defaults_are_v10(self):
        r = rules11()
        self.assertTrue(is_v10_equivalent(r))
        self.assertTrue(is_v6_equivalent(r))
        self.assertEqual(v10_part(r), RULES10_OFF)
        self.assertEqual({k: r[k] for k in RULES11_NEW}, RULES11_NEW)
        self.assertEqual(set(RULES11_OFF), set(RULES10_OFF) | set(RULES11_NEW))

    def test_changed_rule_is_not_v10(self):
        self.assertFalse(is_v10_equivalent(rules11(add_place="action")))
        self.assertFalse(is_v10_equivalent(rules11(cond_valid="this_turn")))

    def test_rejects_unknown(self):
        with self.assertRaises(Exception):
            rules11(add_place="everything")
        with self.assertRaises(Exception):
            rules11(no_such_rule=True)


class AddPlaceReading(unittest.TestCase):
    def test_reads_scope_and_conditional_sentence(self):
        r = I11.read_add_place(f"{BT}を西側へ移すなら、通り道をふさがない位置に置き、南側にもベンチを足して全体で12席以上にしてほしいです。")
        self.assertEqual([(x["label"], x["in_conditional_sentence"], x["cond_object_text"]) for x in r], [("南", True, BT)])
        r = I11.read_add_place("南側にもベンチを足してほしいです。")
        self.assertEqual([(x["label"], x["in_conditional_sentence"]) for x in r], [("南", False)])

    def test_condition_in_another_sentence_does_not_carry(self):
        r = I11.read_add_place(f"{BT}を移すなら、西側がいいです。東側にベンチを追加してほしいです。")
        self.assertEqual([(x["label"], x["in_conditional_sentence"]) for x in r], [("東", False)])

    def test_negation_and_plain_move_are_not_requests(self):
        for t in ("南側にはベンチを増やさないでほしいです。", "南側にベンチを追加しないでください。", "ベンチを東へ移してほしいです。", "南側の席は減らさないでほしいです。"):
            self.assertEqual(I11.read_add_place(t), [], t)

    def test_place_goal_event_is_separate_and_this_turn(self):
        cx = cx2()
        uu = {"utterance_id": "G3-t1", "person": "G3", "text": "南側にもベンチを足してほしいです。", "base_proposal_id": "P002"}
        ev = I11.place_goal_events([uu["text"]], uu, cx["X"], "R2_added_rule", R.env()["spec"], cx["props"]["P002"]["state"])
        self.assertEqual(len(ev), 1)
        e = ev[0]
        self.assertEqual((e["kind"], e["action"], e["object"], e["scope_label"], e["valid"]["scope"]), ("place_goal", "add", "bench", "南", "this_turn"))
        self.assertIn("範囲内の席数の純増（結果）", e["distinct_from"])


class Records(unittest.TestCase):
    def test_place_goal_does_not_change_weights_and_is_scoped_to_base(self):
        cx = cx2()
        store = CK.new_store()
        CK.mock_apply11(store, cx, "G3", "G3-w0", "P001", [mk(type="wish", span="南側に座れる場所がほしいです", item="seats", scope=lab("南"), direction="+", persistence="persistent"),
                                                           mk(type="wish", span="東側の木の近くに座れる場所がほしいです", item="rest_seats", scope=lab("東"), direction="+", persistence="persistent")], CK.RULES_U2)
        w0 = store.person_model("G3", "B", "P002")["weights"]
        r = CK.mock_apply11(store, cx, "G3", "G3-w1", "P002", [mk(type="op_request", span="南側にもベンチを足してほしいです", item="seats", scope=lab("南"), direction="+", persistence="this_turn")], CK.RULES_U2)
        self.assertIn("place_goal", r["classes"])
        self.assertEqual(store.person_model("G3", "B", "P002")["weights"], w0)
        self.assertEqual(len(store.place_goals_active("P002")), 1)
        self.assertEqual(store.place_goals_active("P003"), [])

    def test_snapshot_has_no_new_keys_when_unused(self):
        store = CK.new_store()
        snap = store.snapshot3("G3")
        self.assertNotIn("place_goals", snap)
        self.assertNotIn("place_goals", snap.get("lists", {}))

    def test_rule_off_reads_no_place_goal(self):
        cx = cx2()
        store = CK.new_store()
        r = CK.mock_apply11(store, cx, "G3", "G3-w1", "P002", [mk(type="op_request", span="南側にもベンチを足してほしいです", item="seats", scope=lab("南"), direction="+", persistence="this_turn")], dict(CK.RULES_U2, add_place="off"))
        self.assertNotIn("place_goal", r["classes"])


class Conditions(unittest.TestCase):
    def _goal_store(self, reading):
        cx = cx2()
        store = CK.new_store()
        CK.mock_apply11(store, cx, "G3", "G3-c1", "P002", [mk(type="op_request", span="南側にもベンチを足してほしいです", item="seats", scope=lab("南"), direction="+", persistence="this_turn")], dict(CK.RULES_U2, add_place=reading))
        return store

    def test_action_and_net_readings_differ(self):
        cx = cx2()
        cands = one_edit()
        base = next(c for c in cands if c["n_edits"] == 0)
        south = V11.V10.scope_of(cx, "南")
        add_s = next(c for c in cands if c["ops"] and c["ops"][0]["op"] == "add_object" and MV10.adds_in_scope(cx["scene"], cx["ev"].rv.scopes, c, "南") == 1)
        add_n = next(c for c in cands if c["ops"] and c["ops"][0]["op"] == "add_object" and MV10.adds_in_scope(cx["scene"], cx["ev"].rv.scopes, c, "南") == 0)
        out = {}
        for reading in ("action", "net"):
            r, _ = CK.conds_for(cx, self._goal_store(reading), "P002", base, [base, add_s, add_n], dict(CK.RULES_U2, add_place=reading))
            out[reading] = {c["cand_id"]: next(x["met"] for x in r["by_id"][c["cand_id"]]["conditions"] if x["source"] == "place11") for c in (base, add_s, add_n)}
        self.assertEqual(out["action"], {base["cand_id"]: False, add_s["cand_id"]: True, add_n["cand_id"]: False})
        self.assertEqual(out["net"][base["cand_id"]], False)
        self.assertEqual(out["net"][add_s["cand_id"]], cx["ev"].value(add_s, "seats", south) > cx["ev"].value(base, "seats", south))

    def test_rule_off_adds_no_condition(self):
        cx = cx2()
        cands = one_edit()
        base = next(c for c in cands if c["n_edits"] == 0)
        r, summ = CK.conds_for(cx, self._goal_store("action"), "P002", base, [base], dict(CK.RULES_U2, add_place="off"))
        self.assertEqual([c for c in r["by_id"][base["cand_id"]]["conditions"] if c["source"] == "place11"], [])
        self.assertEqual(summ["place_goals"], [])

    def test_validity_rules(self):
        props = {"P002": {"state": {"objects": [{"id": "b", "x": 1.0, "z": 1.0}]}}, "P003": {"state": {"objects": [{"id": "b", "x": 1.0, "z": 1.0}]}}, "P004": {"state": {"objects": [{"id": "b", "x": 5.0, "z": 1.0}]}},
                 "P005": {"state": {"objects": []}}, "P006": {"state": {"objects": [{"id": "b", "x": 9.0, "z": 9.0}]}}}
        cx = {"props": props, "order": ["P001", "P002", "P003", "P004", "P005", "P006"]}
        base = dict(RULES11_OFF)
        self.assertEqual(CD11.validity("P002", "b", "P003", dict(base, cond_valid="v10"), cx), (True, None))
        self.assertEqual(CD11.validity("P002", "b", "P002", dict(base, cond_valid="this_turn"), cx), (True, None))
        self.assertEqual(CD11.validity("P002", "b", "P003", dict(base, cond_valid="this_turn"), cx)[1], "expired_this_turn_only")
        self.assertEqual(CD11.validity("P002", "b", "P003", dict(base, cond_valid="until_moved"), cx), (True, None))
        self.assertEqual(CD11.validity("P002", "b", "P004", dict(base, cond_valid="until_moved"), cx)[1], "expired_target_already_moved")
        self.assertTrue(CD11.validity("P002", "b", "P006", dict(base, expire_removed=False), cx)[0])           # 失効の規則なし: ID が再利用されても適用される
        self.assertFalse(CD11.validity("P002", "b", "P006", dict(base, expire_removed=True), cx)[0])           # 途中の案で対象がなくなっている
        self.assertFalse(CD11.validity("P002", "b", "P005", dict(base, expire_removed=True), cx)[0])

    def test_conditional_condition_not_counted_for_non_mover(self):
        cx = cx2()
        cands = one_edit()
        base = next(c for c in cands if c["n_edits"] == 0)
        other = next(c for c in cands if c["ops"] and c["ops"][0]["op"] == "add_object")
        store = CK.new_store()
        CK.mock_apply11(store, cx, "G3", "G3-c2", "P002", [mk(type="wish", span=f"{BT}を移すなら、南側の席は減らさないでほしいです", item="seats", scope=lab("南"), direction="maintain", persistence="conditional", condition_text=f"{BT}を移すなら")], CK.RULES_U2)
        r, summ = CK.conds_for(cx, store, "P002", base, [base, other], CK.RULES_U2)
        cc = [c for c in r["by_id"][other["cand_id"]]["conditions"] if c["source"] == "cond10"]
        self.assertTrue(cc and all(c["applies"] is False and c["met"] is None for c in cc))
        self.assertEqual(sum(1 for w in summ["move_wishes"] if not w.get("conditional")), 0)


class Paths(unittest.TestCase):
    W, E, N = {"name": "西", "x": 0.0, "z": 10.0}, {"name": "東", "x": 20.0, "z": 10.0}, {"name": "北", "x": 5.0, "z": 20.0}

    def test_grid_cases(self):
        self.assertTrue(all(v["all_connected"] for v in CK._grid_case([], [self.W, self.E]).values()))
        gap = CK._grid_case([(9.5, 0.0, 10.5, 9.5), (9.5, 10.5, 10.5, 20.0)], [self.W, self.E])
        self.assertEqual([gap[k]["all_connected"] for k in ("w=1.0", "w=1.5", "w=2.0")], [True, False, False])
        self.assertFalse(any(v["all_connected"] for v in CK._grid_case([(9.5, 0.0, 10.5, 20.0)], [self.W, self.E]).values()))
        dead = CK._grid_case([(13.0, 0.0, 14.0, 20.0)], [self.W, self.E, self.N])["w=1.5"]
        self.assertEqual((dead["n_connected"], dead["n_pairs"], dead["pairs"]["西|北"], dead["pairs"]["西|東"]), (1, 3, True, False))

    def test_entry_without_walkable_cell_is_unreachable(self):
        n = 10
        xs = (np.arange(n) + 0.5) * 0.5
        X, Z = np.meshgrid(xs, xs)
        free = np.zeros((n, n), dtype=bool)
        r = PA11.connect_grid(free, X, Z, 0.5, [self.W, {"name": "東", "x": 5.0, "z": 2.5}], 1.0, 2.0)
        self.assertEqual(r["entries_unreachable"], ["東", "西"])
        self.assertFalse(r["all_connected"])

    def test_status_vs_base_separates_improvement_from_achievement(self):
        m = lambda nc, n, lp: {"connect": {"n_connected": nc, "n_pairs": n, "all_connected": nc == n}, "loop_clear": lp}  # noqa: E731
        self.assertEqual(PA11.status_vs_base(m(4, 10, False), m(10, 10, True))["connect"], "achieved")
        self.assertEqual(PA11.status_vs_base(m(4, 10, False), m(7, 10, False))["connect"], "improved_not_achieved")
        self.assertEqual(PA11.status_vs_base(m(4, 10, False), m(4, 10, False)), dict(PA11.status_vs_base(m(4, 10, False), m(4, 10, False)), connect="unchanged_unmet", loop="unchanged_unmet"))
        self.assertEqual(PA11.status_vs_base(m(10, 10, True), m(6, 10, False))["connect"], "worsened")
        self.assertEqual(PA11.status_vs_base(m(10, 10, True), m(6, 10, False))["loop"], "worsened")
        self.assertEqual(PA11.status_vs_base(m(10, 10, False), m(10, 10, None))["loop"], "not_applicable_no_lawn")

    def test_real_layout_connect_and_loop_are_separate(self):
        r = PA11.evaluate(cx2()["scene"], st2())
        self.assertTrue(r["connect"]["all_connected"])
        self.assertIs(r["loop_clear"], False)


class Env(unittest.TestCase):
    def test_env_definition_is_separate_from_candidates(self):
        env = V11.public_env()
        ly = env.layers()
        self.assertEqual(sorted(ly), sorted(["site", "fixed_scopes", "use_regions", "center_space", "surface", "scales", "exploration_candidates", "fingerprint", "version"]))
        slots, meta = E11.gen_slots(cx2()["scene"], st2())
        v, _ = E11.lawn_variants(env)
        spec_cs = E11.extend_candidates(R.env()["spec"], variants=v, slots=slots)
        chk = env.check_candidate_spec(spec_cs)
        self.assertTrue(chk["ok"] and chk["is_superset_of_base_candidates"])
        self.assertEqual(len(chk["added_slots"]), meta["n_added"])
        self.assertEqual(env.fingerprint(), E11.PublicEnv11(R.env()["spec"], R.env()["settings"], name="sakaiminami_r2").fingerprint())
        c0, c1 = env.context(None, R.env()["settings"], ()), env.context(spec_cs, R.env()["settings"], ())
        self.assertEqual(B.canonical(c0["env"]["scopes_used"]), B.canonical(c1["env"]["scopes_used"]))
        self.assertEqual(B.canonical(c0["env"]["norm_used"]), B.canonical(c1["env"]["norm_used"]))

    def test_gen_slots_deterministic_valid_and_public_only(self):
        a, ma = E11.gen_slots(cx2()["scene"], st2())
        b, _ = E11.gen_slots(cx2()["scene"], st2())
        self.assertEqual(B.canonical(a), B.canonical(b))
        self.assertGreater(len(a), 0)
        old = R.env()["spec"]["slots"]
        for s in a:
            self.assertTrue(s["id"].startswith("G"))
            self.assertTrue(all(np.hypot(s["x"] - o["x"], s["z"] - o["z"]) >= E11.GEN["slot_dedupe_m"] for o in old))
        self.assertEqual(ma["n_raw"], ma["n_added"] + ma["n_rejected"])
        import inspect
        self.assertEqual(list(inspect.signature(E11.gen_slots).parameters), ["scene", "base_state", "families", "settings"])

    def test_lawn_variants_inside_fixed_center_and_new(self):
        env = V11.public_env()
        v, meta = E11.lawn_variants(env)
        x0, z0, x1, z1 = env.scopes["中央"]["rect"]
        have = {B.canonical(s) for r in R.env()["spec"]["initial"]["regions"] if r.get("variants") for s in r["variants"].values()}
        shapes = v[meta["region"]]
        self.assertEqual(len(shapes), meta["n_generated"])
        for s in shapes.values():
            self.assertTrue(x0 - 1e-9 <= s["x0"] and s["x1"] <= x1 + 1e-9 and z0 - 1e-9 <= s["z0"] and s["z1"] <= z1 + 1e-9)
            self.assertNotIn(B.canonical(s), have)
        self.assertEqual(len({B.canonical(s) for s in shapes.values()}), len(shapes))

    def test_typed_generation_is_limited_to_the_type(self):
        typed, meta = E11.generate_typed(cx2()["scene"], st2(), "T_", "P002", "bench#3", ["bench#3"], max_candidates=40)
        self.assertEqual(len(typed), 40)
        self.assertEqual(meta["truncated"], "max_candidates")
        for c in typed:
            ops = sorted(o["op"] for o in c["ops"])
            self.assertEqual(ops, ["add_object", "add_object", "move_object"])
            self.assertEqual([o["id"] for o in c["ops"] if o["op"] == "move_object"], ["bench#3"])
            self.assertEqual(c["n_edits"], 3)
        only_old = E11.generate_typed(cx2()["scene"], st2(), "T_", "P002", "bench#3", ["bench#3"], max_candidates=5, slot_filter=lambda s: s.startswith("K_"))[0]
        self.assertTrue(all(o["slot"].startswith("K_") for c in only_old for o in c["ops"]))

    def test_center_space_is_not_cut_by_fixed_center(self):
        cx = cx2()
        cs = E11.center_space(cx["scene"], st2())
        cen = {"kind": "geographic", "label": "中央", "basis": V11.public_env().scopes["中央"]["basis"]}
        v = cx["ev"].value(cx["props"]["P002"], "event_area", cen)
        self.assertTrue(cs["center_usable"])
        self.assertGreater(cs["area_m2"], v)
        self.assertLessEqual(v, 729.0)

    def test_common_key_distinguishes_move_from_remove_and_add(self):
        a = {"ops": [{"op": "move_object", "id": "bench#3", "x": 1.0, "z": 2.0}], "identity_key": "k1"}
        b = {"ops": [{"op": "remove_object", "id": "bench#3"}, {"op": "add_object", "type": "bench", "id": "bench#4", "x": 1.0, "z": 2.0}], "identity_key": "k2"}
        c = {"ops": [{"op": "add_object", "type": "bench", "id": "bench#9", "x": 1.0, "z": 2.0}, {"op": "remove_object", "id": "bench#3"}], "identity_key": "k2"}
        self.assertNotEqual(E11.common_key(a), E11.common_key(b))
        self.assertEqual(E11.common_key(b), E11.common_key(c))                  # 新しく付いた ID と編集の順序には依らない


class Pipeline(unittest.TestCase):
    def test_default_rules_same_as_v10_without_selection(self):
        inp = V7.support_input_full("r2B", 3)
        a = P11.run_support11(inp, rules={}, raw_outputs=V9.raw_outputs("r2B"), event_source="reinterpret", select=False)
        b = P10.run_support10(inp, rules={}, raw_outputs=V9.raw_outputs("r2B"), event_source="reinterpret", select=False)
        self.assertEqual(len(a["rounds"]), len(b["rounds"]))
        for x, y in zip(a["rounds"], b["rounds"]):
            for p in PERSONS:
                self.assertEqual(B.canonical(x["records_after"][p]), B.canonical(y["records_after"][p]))
        self.assertEqual(B.canonical(a["records_export"]), B.canonical(b["records_export"]))

    def test_resume_replays_confirmed_and_interprets_only_new(self):
        e = R.env()
        cfg = CK._u7_cfg()
        utts, outs = CK._u7_inputs()
        utts01 = [u for u in utts if u["round"] in ("round0", "round1")]
        inp = R4.build_support_input4(e["spec"], utts01, (), (), cfg, None, None)
        full = P11.run_support11(inp, rules=CK.R11, raw_outputs=outs, event_source="reinterpret", select=False)
        keep = [u["utterance_id"] for u in utts01 if u["round"] == "round0"]
        inp2 = R4.build_support_input4(e["spec"], [dict(u, base_proposal_id="P000") if u["round"] == "round0" else u for u in utts01], (), (), cfg, None, CK._trunc_log(full["event_log"], keep))
        res = P11.run_support11(inp2, rules=CK.R11, raw_outputs=outs, event_source="resume", select=False)
        how = {x["utterance_id"]: x["how"] for rr in res["rounds"] for x in rr["utterances"]}
        self.assertTrue(all(how[uid] == "replayed_confirmed" for uid in keep))
        self.assertTrue(all(h == "reinterpreted_from_saved_output" for uid, h in how.items() if uid not in keep))
        for x, y in zip(full["rounds"], res["rounds"]):
            for p in PERSONS:
                self.assertEqual(B.canonical(x["records_after"][p]), B.canonical(y["records_after"][p]))


class SavedSummaries(unittest.TestCase):
    """保存した診断の要約（リポジトリの JSON）の照合。ファイルがない時は飛ばす。"""

    def _load(self, *parts):
        p = V11.RUN11.joinpath(*parts)
        if not p.exists():
            self.skipTest(f"{p.name} がない")
        return V11.load(p)

    def test_p002_existing(self):
        d = self._load("p002", "p002_summary.json")
        self.assertEqual((d["candidate_set"]["n"], d["candidate_set"]["set_hash"]), (5479, "a0994e5864b09735"))
        self.assertTrue(all(v["chosen"] and v["rows_sha"] for v in d["regression_vs_v10"].values()))
        self.assertTrue(all(d["matches_v10_posthoc_counts"].values()))
        c = d["check_counts"]
        self.assertEqual((c["relation_seats12"], c["relation_seats12_added_south"], c["relation_cluster6"], c["moved_cluster6"], c["moved_cluster6_seats12"]), (21, 8, 0, 12, 4))
        self.assertEqual(c["relation_seats12_south_up"], 0)

    def test_expansion_common_candidates_equal(self):
        d = self._load("expand", "expand_summary.json")
        self.assertTrue(d["common_candidates_all_equal"] and d["cs0_included_everywhere"])
        self.assertEqual(len(d["table"]), 20)

    def test_env_summary(self):
        d = self._load("pubenv", "u1_summary.json")
        self.assertTrue(d["regression_all_equal"])
        e = d["env_same_in_CS0_and_CS1"]
        self.assertTrue(e["fingerprint_same"] and e["scopes_same"] and e["norm_same"] and e["surface_layers_same"] and e["candidate_spec_check"]["ok"])
        self.assertTrue(all(v["all_equal"] and v["cs0_all_included"] for v in d["common_candidates"].values()))
        self.assertTrue(all(v["base_physical_key_same"] and v["base_identity_key_same"] and v["scoring_passes"] for v in d["carry_over"].values()))

    def test_criteria_of_artificial_units(self):
        for parts in (("records", "records_summary.json"), ("lawn", "lawn_paths.json"), ("integration", "integration.json")):
            d = self._load(*parts)
            self.assertTrue(d["all_criteria_met"], parts)

    def test_weights_summary(self):
        d = self._load("weights", "weights.json")
        self.assertTrue(d["rescore_checks_ok"] and d["L_shape_all_same_as_v7"])
        self.assertEqual(d["r2B"]["round2"]["artificial_weight_grid"]["n_distinct_choices_current_order"], 1)
        self.assertGreater(d["L_shape_2items"]["D1"]["evidence_sets"]["none"]["artificial_weight_grid"]["n_distinct_choices_current_order"], 1)

    def test_u10(self):
        d = self._load("u10", "u10_check.json")
        self.assertTrue(d["all_clear"])


if __name__ == "__main__":
    unittest.main()
