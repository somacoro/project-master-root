"""pw-dev-v10 担当 M（個別の移動・操作間の優先・移動する場合の条件付きの希望を対話処理に通す）の単体テスト。API・通信は使わない。

保存済みの R2 の記録（読み取りだけ。r2B）と、基準案から編集を当てて作る少数の候補を使う。対話処理を通すテストは round1・2（候補 1,396・3,991・名指し 5,479 件）だけを使い、
候補集合は旧版の規則で作り直して保存した集合ハッシュと照合する（名指しの集合は作業用の場所に置く）。
閾値は protocol/prereg_v10_move.json（計算の前に保存）と同じ値を move9・meaning9 の定数から読む。
"""
import copy
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")
os.environ.setdefault("PW_V7_SCRATCH", "/private/tmp/claude-501/s/285078672794/scratchpad/v8_work")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "analysis"))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw_v10_move as VM  # noqa: E402
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w5.eventlog5 import EventLog5  # noqa: E402
from plaza_backend.consensus_w7 import move7 as M7  # noqa: E402
from plaza_backend.consensus_w9 import meaning9 as M9  # noqa: E402
from plaza_backend.consensus_w10 import conditions10 as CD10  # noqa: E402
from plaza_backend.consensus_w10 import interpret10 as I10  # noqa: E402
from plaza_backend.consensus_w10 import move10 as MV10  # noqa: E402
from plaza_backend.consensus_w10 import pipeline10 as P10  # noqa: E402
from plaza_backend.consensus_w10 import select10 as S10  # noqa: E402
from plaza_backend.consensus_w10.records10 import RecordStore10  # noqa: E402
from plaza_backend.consensus_w10.rules10 import rules10  # noqa: E402

sys.argv = _ARGV
V10, V9, V7, R = VM.V10, VM.V9, VM.V7, VM.R
DID, TGT = "r2B", "bench#3"
SOUTH = {"kind": "geographic", "label": "南"}
ID = {"dedup": "named_id"}
_C = {}


def _store(k, rules):
    """round k までの発話を、保存した I′ の応答から interpret10 で読み直した記録（対話処理と同じ順）。技術失敗の発話はイベントなし。"""
    key = ("store", k, tuple(sorted(rules.items())))
    if key not in _C:
        e = R.env()
        store, log = RecordStore10(V7.PERSONS, e["settings"].get("store")), EventLog5()
        for u in V7.utterances_upto(DID, k):
            out = V7.raw_output(DID, u["utterance_id"])
            if out is None:
                continue
            cx = V7.context_at(DID, int(u["round"][5:]))
            uu = {kk: u[kk] for kk in ("utterance_id", "person", "text", "base_proposal_id")}
            res = I10.interpret10(out, uu, cx["X"], cx["vocab"], cx["order"], rules=rules, scene_spec=e["spec"])
            rows, _ = log.confirm5(uu, res["events"], "iprime_llm", I3.IPRIME3_VERSION, store.version, res["validation"])
            for r in rows:
                store.apply_event(r)
        _C[key] = store
    return _C[key]


def _ctx(k=2):
    key = ("ctx", k)
    if key not in _C:
        e = R.env()
        cx = V7.context_at(DID, k)
        base_id = f"P{k:03d}"
        base_state = SW.State.from_json(cx["props"][base_id]["state"])
        f = cx["scene"].features(base_state)
        f.pop("_masks", None)
        base = {"cand_id": "B0", "order": 0, "base_id": base_id, "ops": [], "n_edits": 0, "state": base_state.to_json(), "physical_key": CA.physical_key(base_state), "features": f, "change": CG.change_amount(base_state, base_state)}
        base["identity_key"] = MV10.identity_key(base_state, [TGT])
        _C[key] = {"e": e, "scene": cx["scene"], "ev": cx["ev"], "base_state": base_state, "base": base, "base_id": base_id, "slots": {s["id"]: s for s in e["spec"]["slots"]}, "new_ids": CA._next_ids(base_state, 2),
                   "tie": {"tie_rule": e["settings"]["tie_rule"]}}
    return _C[key]


def _mv(slot, oid=TGT, k=2):
    s = _ctx(k)["slots"][slot]
    return {"op": "move_object", "id": oid, "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}


def _add(slot, n=0, k=2):
    s = _ctx(k)["slots"][slot]
    return {"op": "add_object", "type": "bench", "id": _ctx(k)["new_ids"][n], "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}


def _cand(ops, cid, order=1, k=2):
    c = _ctx(k)
    st, log = SW.apply_edits(c["scene"], c["base_state"], ops)
    assert all(l["result"] == "applied" for l in log), log
    f = c["scene"].features(st)
    f.pop("_masks", None)
    return {"cand_id": cid, "order": order, "base_id": c["base_id"], "ops": ops, "n_edits": len(ops), "state": st.to_json(), "physical_key": CA.physical_key(st), "identity_key": MV10.identity_key(st, [TGT]), "features": f,
            "change": CG.change_amount(c["base_state"], st)}


def _free_slot(pred, k=2, avoid=()):
    """条件 pred(slot) を満たし、増設が通る置き場を一つ返す。"""
    c = _ctx(k)
    for sid, s in sorted(c["slots"].items()):
        if sid in avoid or not pred(s):
            continue
        st, log = SW.apply_edits(c["scene"], c["base_state"], [{"op": "add_object", "type": "bench", "id": c["new_ids"][0], "slot": sid, "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}])
        if all(l["result"] == "applied" for l in log) and not c["scene"].geometry_violations(st) and not (c["scene"].features(st).get("benches_unavailable") or {}):
            return sid
    raise AssertionError("no slot")


def _north():
    c = _ctx()
    return _free_slot(lambda s: s["z"] > c["scene"].H / 2 + 3)


def _south():
    c = _ctx()
    return _free_slot(lambda s: s["z"] < c["scene"].H / 2 - 3 and s["x"] > 10)


PRIO = {"priority": "prefer_move_over_add", "person": "G4", "utterance_id": "U1", "target_ids": [TGT], "add_scope": None}


class TestOpPriorityReading(unittest.TestCase):
    def test_add_scope_is_kept(self):
        r = I10.read_op_priority10("ただ、南側に席を追加するより、南西の階段そばにあるベンチを、芝生の西の縁へ移してほしいです。")
        self.assertEqual([x["kind"] for x in r], ["prefer_move_over_add"])
        self.assertEqual(r[0]["add_scope"]["label"], "南")

    def test_no_scope_when_not_stated(self):
        r = I10.read_op_priority10("席を増やすより、そのベンチを芝生の西の縁へ移してほしいです。")
        self.assertEqual([x["kind"] for x in r], ["prefer_move_over_add"])
        self.assertIsNone(r[0]["add_scope"])

    def test_no_add_is_a_different_kind(self):
        r = I10.read_op_priority10("ベンチは増やさず、南西の階段のすぐそばにある1台だけを移してほしいです。")
        self.assertIn("no_add", [x["kind"] for x in r])
        self.assertNotIn("prefer_move_over_add", [x["kind"] for x in r])

    def test_plain_move_request_has_no_priority(self):
        self.assertEqual(I10.read_op_priority10("南西の階段そばのベンチを、芝生の西の縁へ移してほしいです。"), [])

    def test_saved_outputs_k05_span_and_k06_full_text(self):
        """G4-k05 は依頼の根拠部分（②）で読める。G4-k06 は根拠部分に「追加するより」が入っておらず、原発話全文（③）でだけ読め、範囲『南』が残る。"""
        dl = V7.dialogue(DID)
        for uid, by_span, scope in (("G4-k05", True, None), ("G4-k06", False, "南")):
            u = next(x for x in dl["state"]["utterances"] if x["utterance_id"] == uid)
            out = V7.raw_output(DID, uid)
            uu = {kk: u[kk] for kk in ("utterance_id", "person", "text", "base_proposal_id")}
            a = I10.op_priority_events(out, uu, rules10(op_priority="edits", priority_source="span"), [TGT])
            b = I10.op_priority_events(out, uu, rules10(op_priority="edits", priority_source="full_text"), [TGT])
            self.assertEqual(bool(a), by_span, uid)
            self.assertEqual([x["priority"] for x in b], ["prefer_move_over_add"], uid)
            self.assertEqual((b[0]["add_scope"] or {}).get("label"), scope, uid)
            self.assertEqual(b[0]["acquired_by"], I10.R2F)
            self.assertIn("述べていない範囲の増設の禁止", b[0]["not_inferred"])


class TestPriorityStatus(unittest.TestCase):
    def setUp(self):
        self.c = _ctx()
        self.n, self.s = _north(), _south()
        self.sc = self.c["ev"].rv.scopes

    def _st(self, cand, rec, strict=False):
        return MV10.priority_status10(rec, self.c["base"], cand, self.c["scene"], self.sc, strict)

    def test_without_scope_any_add_without_move_is_unmet(self):
        for slot in (self.n, self.s):
            st = self._st(_cand([_add(slot)], "A"), PRIO)
            self.assertFalse(st["met"])
            self.assertEqual(st["tier"], "add_without_move")

    def test_with_south_scope_only_south_adds_count(self):
        rec = dict(PRIO, add_scope={"label": "南"})
        north = self._st(_cand([_add(self.n)], "A"), rec)
        south = self._st(_cand([_add(self.s)], "B"), rec)
        self.assertTrue(north["met"])
        self.assertEqual((north["tier"], north["n_add_counted"], north["n_add_all"]), ("neither", 0, 1))
        self.assertFalse(south["met"])
        self.assertEqual(south["tier"], "add_without_move")

    def test_combined_is_met_in_lenient_and_unmet_in_strict(self):
        c = _cand([_add(self.s), _mv("K_T2")], "C")
        self.assertTrue(self._st(c, PRIO)["met"])
        self.assertEqual(self._st(c, PRIO)["tier"], "add_with_move")
        self.assertFalse(self._st(c, PRIO, strict=True)["met"])

    def test_move_only_and_no_change(self):
        self.assertEqual(self._st(_cand([_mv("K_T2")], "M"), PRIO)["tier"], "move_without_add")
        self.assertEqual(self._st(self.c["base"], PRIO)["tier"], "neither")
        self.assertTrue(self._st(self.c["base"], PRIO, strict=True)["met"])

    def test_moving_another_bench_does_not_satisfy(self):
        c = _cand([_add(self.s), _mv("K_T2", "bench#2")], "O")
        self.assertFalse(self._st(c, PRIO)["met"])

    def test_other_kinds_are_judged_separately(self):
        c = _cand([_add(self.n)], "A")
        self.assertFalse(self._st(c, dict(PRIO, priority="no_add"))["met"])
        self.assertFalse(self._st(c, dict(PRIO, priority="no_seat_increase"))["met"])
        self.assertTrue(self._st(c, dict(PRIO, priority="no_seat_decrease"))["met"])
        self.assertTrue(self._st(_cand([_mv("K_T2")], "M"), dict(PRIO, priority="no_add"))["met"])

    def test_unresolved_scope_is_skipped(self):
        st = self._st(_cand([_add(self.n)], "A"), dict(PRIO, add_scope={"label": "どこか"}))
        self.assertNotIn("met", st)
        self.assertIn("skipped", st)


class TestClusterIdSafe(unittest.TestCase):
    def setUp(self):
        self.c = _ctx()
        self.s = _south()

    def test_quantity_equals_meaning9(self):
        for i, ops in enumerate(([], [_add(self.s)], [_mv("K_T2")], [_add(self.s), _mv("K_T2")])):
            cand = _cand(ops, f"Q{i}") if ops else self.c["base"]
            for d in (3.5, 5.0):
                a, b = M9.cluster_seats(self.c["ev"], cand, SOUTH, d), MV10.cluster_id_safe(self.c["scene"], self.c["ev"], cand, SOUTH, d)
                self.assertEqual((a["max_seats"], a["total_seats"], a["n_benches"]), (b["max_seats"], b["total_seats"], b["n_benches"]))

    def test_group_ids_come_from_own_state(self):
        """同じ物理配置で、対象と新しいベンチの行き先を入れ替えた 2 候補。南の群に入る ID は各候補自身の状態に従う。"""
        a = _cand([_mv("K_T2"), _add(self.s)], "A")                       # 対象は北西、新しいベンチは南
        b = _cand([_mv(self.s), _add("K_T2")], "B")                       # 対象は南、新しいベンチは北西
        self.assertEqual(a["physical_key"], b["physical_key"])
        self.assertNotEqual(a["identity_key"], b["identity_key"])
        ia = {i for g in MV10.cluster_id_safe(self.c["scene"], self.c["ev"], a, SOUTH, 3.5)["groups"] for i in g["ids"]}
        ib = {i for g in MV10.cluster_id_safe(self.c["scene"], self.c["ev"], b, SOUTH, 3.5)["groups"] for i in g["ids"]}
        self.assertNotIn(TGT, ia)
        self.assertIn(TGT, ib)
        self.assertIn(self.c["new_ids"][0], ia)

    def test_unsupported_scope_is_none(self):
        self.assertIsNone(MV10.cluster_id_safe(self.c["scene"], self.c["ev"], self.c["base"], {"kind": "use_region", "region_ids": ["R_lawn_c"]}, 3.5))
        self.assertIsNotNone(MV10.cluster_id_safe(self.c["scene"], self.c["ev"], self.c["base"], None, 3.5))

    def test_group_kept(self):
        base = {"groups": [{"ids": ["a", "b", "t"], "seats": 9}]}
        self.assertEqual(MV10.group_kept(base, {"groups": [{"ids": ["a", "b", "t", "x"]}]}, "t")["all_in_one_group"], True)
        g = MV10.group_kept(base, {"groups": [{"ids": ["a", "b"]}, {"ids": ["t"]}]}, "t")
        self.assertEqual((g["all_in_one_group"], g["target_in_base_group"], g["others_in_one_group"]), (False, True, True))
        g = MV10.group_kept(base, {"groups": [{"ids": ["a"]}, {"ids": ["b"]}]}, "t")
        self.assertEqual(g["others_in_one_group"], False)
        self.assertIsNone(MV10.group_kept({"groups": []}, {"groups": []}, "t")["all_in_one_group"])


def _cond_rec(measure="gathering", direction="maintain", aw=None):
    return {"person": "G3", "item": "seats", "scope": SOUTH, "scope_key": "geo:南", "direction": direction, "measure": measure, "utterance_ids": ["U3"],
            "applies_when": {"type": "target_moved", "object_id": TGT} if aw is None else aw}


class TestCondStatus(unittest.TestCase):
    def setUp(self):
        self.c = _ctx()
        self.s = _south()
        self.kb, self.th = rules10(cond_wish="on"), rules10(cond_wish="on", cond_gather="threshold")

    def _st(self, cand, rec, rules=None):
        return MV10.cond_status(rec, self.c["scene"], self.c["ev"], self.c["base"], cand, rules or self.kb)

    def test_not_applicable_when_target_not_moved(self):
        for cand in (self.c["base"], _cand([_add(self.s)], "A"), _cand([_mv("K_T2", "bench#2")], "O")):
            st = self._st(cand, _cond_rec())
            self.assertIs(st["applies"], False)
            self.assertIsNone(st["met"])
            self.assertNotIn("skipped", st)

    def test_gathering_keep_base_and_threshold_are_both_recorded(self):
        st = self._st(_cand([_mv("K_T2")], "M"), _cond_rec())
        self.assertIs(st["applies"], True)
        self.assertEqual(st["base_value"], MV10.cluster_id_safe(self.c["scene"], self.c["ev"], self.c["base"], SOUTH, 3.5)["max_seats"])
        self.assertEqual(st["met"], st["met_keep_base"])
        self.assertEqual(st["met_keep_base"], st["value"] >= st["base_value"])
        self.assertEqual(st["met_threshold"], st["value"] >= M9.SETTINGS["cluster_min_seats"])
        self.assertEqual(self._st(_cand([_mv("K_T2")], "M"), _cond_rec(), self.th)["met"], st["met_threshold"])
        self.assertTrue(st["id_safe"])

    def test_count_measure_compares_seats_in_scope(self):
        st = self._st(_cand([_mv("K_T2")], "M"), _cond_rec(measure="count"))      # 対象が南から出る → 南の席が減る
        self.assertIs(st["applies"], True)
        self.assertEqual((st["base_value"], st["value"], st["met"]), (9, 6, False))
        st2 = self._st(_cand([_mv("K_T2"), _add(self.s)], "MA"), _cond_rec(measure="count"))
        self.assertTrue(st2["met"])

    def test_undetermined_condition_is_held(self):
        st = self._st(_cand([_mv("K_T2")], "M"), _cond_rec(aw={"type": "undetermined", "reason": "x"}))
        self.assertIsNone(st["applies"])
        self.assertIn("skipped", st)
        self.assertNotIn("met", st)

    def test_non_maintain_direction_is_not_evaluated(self):
        st = self._st(_cand([_mv("K_T2")], "M"), _cond_rec(direction="unresolved"))
        self.assertIs(st["applies"], True)
        self.assertIn("skipped", st)
        self.assertNotIn("met", st)


class TestConditionsFromStore(unittest.TestCase):
    """r2B の round5（基準案 P005）の記録から、その巡の達成条件を作る。G4-k05 は移動の依頼と操作間の優先、G3-k05 は移動する場合の条件。"""

    @classmethod
    def setUpClass(cls):
        cls.rules = dict(ID, move="relation", op_priority="edits", cond_wish="on")
        cls.store = _store(5, cls.rules)
        cls.c = _ctx(5)
        cls.s = _free_slot(lambda s: s["z"] < cls.c["scene"].H / 2 - 3, k=5)
        cls.base = cls.c["base"]
        cls.add = _cand([_add(cls.s, k=5)], "A", k=5)
        cls.mv = _cand([_mv("K_T2", k=5)], "M", k=5)
        cls.mv_far = _cand([_mv("K_T8", k=5)], "M8", k=5)
        cls.both = _cand([_add(cls.s, k=5), _mv("K_T2", k=5)], "MA", k=5)

    def _conds(self, cand, **kw):
        fn, summ = MV10.conditions10(self.c["scene"], self.c["ev"], self.base, self.store, "P005", rules10(**dict(self.rules, **kw)), {}, None)
        return fn({}, cand), summ

    def test_records(self):
        self.assertEqual(self.store.named_targets("P005"), [TGT])
        w = MV10.wishes_from_store(self.store, "P005")
        self.assertEqual(sorted((x["person"], x["usable"], x["conditional"]) for x in w), [("G3", False, True), ("G4", True, False)])
        p = self.store.op_priorities_active("P005")
        self.assertEqual([(x["person"], x["priority"], x["add_scope"]) for x in p], [("G4", "prefer_move_over_add", None)])
        cc = [x for x in self.store.cond_conditions_active() if "G3-k05" in x["utterance_ids"]]
        self.assertEqual([(x["item"], x["scope_key"], x["direction"], x["measure"], x["applies_when"]["object_id"]) for x in cc], [("seats", "geo:南", "maintain", "gathering", TGT)])

    def test_per_wish_merges_move_and_priority_of_one_utterance(self):
        for cand, met in ((self.base, False), (self.add, False), (self.mv, True), (self.mv_far, False), (self.both, True)):
            conds, _ = self._conds(cand)
            units = [x for x in conds if x["record_kind"] == "move_request_unit"]
            self.assertEqual(len(units), 1)
            self.assertEqual(units[0]["key"], ("move_unit", "G4", "G4-k05"))
            self.assertEqual(units[0]["met"], met, cand["cand_id"])
            self.assertEqual(sorted(p["check"] for p in units[0]["parts"]), ["c2_moved", "c4_relation", "op_priority:prefer_move_over_add"])

    def test_priority_unmet_implies_move_unmet_in_lenient_reading(self):
        for cand in (self.base, self.add, self.mv, self.mv_far, self.both):
            parts = {p["check"]: p["met"] for p in [x for x in self._conds(cand)[0] if x["record_kind"] == "move_request_unit"][0]["parts"]}
            if parts["op_priority:prefer_move_over_add"] is False:
                self.assertFalse(parts["c2_moved"])

    def test_strict_reading_differs_only_on_combined(self):
        strict = lambda c: [x for x in self._conds(c, op_priority="edits_strict")[0] if x["record_kind"] == "move_request_unit"][0]["met"]  # noqa: E731
        self.assertEqual([strict(c) for c in (self.mv, self.both, self.add)], [True, False, False])

    def test_per_check_counts_each_item(self):
        conds, _ = self._conds(self.add, move_count="per_check")
        kinds = sorted(x["record_kind"] for x in conds if x["source"] == "move10")
        self.assertEqual(kinds, ["c2_moved", "c4_relation", "op_priority:prefer_move_over_add"])
        self.assertTrue(all(x["key"] is None for x in conds if x["source"] == "move10"))
        self.assertEqual(CD10.count_unmet([x for x in conds if x["source"] == "move10"])["each"], 3)
        conds2, _ = self._conds(self.add)
        self.assertEqual(CD10.count_unmet([x for x in conds2 if x["source"] == "move10"])["each"], 1)

    def test_conditional_wish_not_applicable_is_not_counted(self):
        for cand in (self.base, self.add):
            cc = [x for x in self._conds(cand)[0] if x["source"] == "cond10"]
            self.assertTrue(cc)
            self.assertTrue(all(x["applies"] is False and x["met"] is None for x in cc))
            n = CD10.count_unmet(cc)
            self.assertEqual((n["each"], n["dedup"], n["n_not_applicable"]), (0, 0, len(cc)))

    def test_conditional_wish_applies_only_to_moving_candidates(self):
        cc = [x for x in self._conds(self.mv)[0] if x["source"] == "cond10"]
        kinds = sorted(x["record_kind"] for x in cc if x["applies"])
        self.assertIn("cond_keep_gathering", kinds)
        self.assertIn("cond_destination:near_tree", kinds)
        dest = next(x for x in cc if x["record_kind"] == "cond_destination:near_tree")
        self.assertTrue(dest["met"])                                              # K_T2 は西側の木の近く
        far = next(x for x in self._conds(self.mv_far)[0] if x["record_kind"].startswith("cond_destination"))
        self.assertEqual(far["applies"], True)

    def test_cond_off_and_all_off_add_nothing(self):
        conds, _ = self._conds(self.mv, cond_wish="off")
        self.assertFalse([x for x in conds if x["source"] == "cond10"])
        fn, _ = MV10.conditions10(self.c["scene"], self.c["ev"], self.base, self.store, "P005", rules10(), {}, None)
        self.assertEqual(fn({}, self.mv), [])

    def test_conditional_wish_does_not_create_unconditional_records(self):
        off = _store(5, dict(ID, move="relation", op_priority="edits"))
        for p in V7.PERSONS:
            a, b = self.store.person_model(p, "B", "P005"), off.person_model(p, "B", "P005")
            self.assertEqual(a["weights"], b["weights"])
            self.assertEqual(a["suff"], b["suff"])
            self.assertEqual(sorted(self.store.p[p].wishes), sorted(off.p[p].wishes))
            self.assertEqual(len(self.store.p[p].lists["levels"]), len(off.p[p].lists["levels"]))
            self.assertEqual(len(self.store.p[p].lists["moves"]), len(off.p[p].lists["moves"]))
        self.assertEqual([(g.get("person"), g.get("utterance_id")) for g in self.store.op_goals_active("P005")], [(g.get("person"), g.get("utterance_id")) for g in off.op_goals_active("P005")])
        self.assertFalse(off.cond_conditions_active())

    def test_k04_conditional_statement_is_an_unconditional_op_goal_in_saved_structure(self):
        """G3-k04 では、I′ が「移すなら…残しつつ」を今回の依頼（op_request）として構造化した。条件付きの希望の記録にはならず、条件なしの今回の操作目標（南の座席を保つ）になる（現状の記録の確認）。"""
        st = _store(4, self.rules)
        og = [g for g in st.op_goals_active("P004") if g.get("person") == "G3" and g.get("utterance_id") == "G3-k04" and (g.get("target") or {}).get("item") == "seats"]
        self.assertEqual([(g.get("direction"), g.get("usable")) for g in og], [("maintain", True)])
        self.assertFalse([x for x in st.cond_conditions_active() if "G3-k04" in x["utterance_ids"]])
        self.assertTrue([x for x in st.cond_conditions_active() if "G3-k03" in x["utterance_ids"]])      # G3-k03 の条件付きの希望は有効のまま残る

    def test_on_req_converts_k04_conditional_request(self):
        """事後追加（メインが条件書の保存後に足した cond_wish="on+req"）: G3-k04 の「移すなら…残しつつ」は、無条件の今回の操作目標ではなく条件付きの希望になり、
        「西側の木の近くに置くと」は移動する場合の条件（使えない移動の記録）になる。G4 自身の「南側にも座れる場所を残しつつ」は無条件の操作目標のまま。"""
        st = _store(4, dict(self.rules, cond_wish="on+req"))
        og = [g for g in st.op_goals_active("P004") if g.get("person") == "G3" and g.get("utterance_id") == "G3-k04" and (g.get("target") or {}).get("item") == "seats"]
        self.assertEqual(og, [])
        cc = [x for x in st.cond_conditions_active() if "G3-k04" in x["utterance_ids"]]
        self.assertEqual([(x["item"], x["scope_key"], x["direction"], x["measure"], x["applies_when"]["object_id"]) for x in cc], [("seats", "geo:南", "maintain", "gathering", TGT)])
        w = [x for x in MV10.wishes_from_store(st, "P004") if x["person"] == "G3"]
        self.assertEqual([(x["usable"], x["conditional"], x["target_id"], x["destination"]["relation"]) for x in w], [(False, True, TGT, "near_tree")])
        g4 = [g for g in st.op_goals_active("P004") if g.get("person") == "G4" and (g.get("target") or {}).get("item") == "seats" and g.get("direction") == "maintain"]
        self.assertEqual(len(g4), 1)
        # round5 の記録は on と on+req で同じ（G3-k05 の依頼は既に条件付きの移動として読まれている）
        a, b = _store(5, dict(self.rules)), _store(5, dict(self.rules, cond_wish="on+req"))
        self.assertEqual([(g.get("person"), g.get("utterance_id")) for g in a.op_goals_active("P005")], [(g.get("person"), g.get("utterance_id")) for g in b.op_goals_active("P005")])
        self.assertEqual(len(MV10.wishes_from_store(a, "P005")), len(MV10.wishes_from_store(b, "P005")))

    def test_named_targets_by_round(self):
        self.assertEqual(_store(1, dict(ID)).named_targets("P001"), [])
        self.assertEqual(_store(3, dict(ID)).named_targets("P003"), [])           # G4-k03 の移動の依頼は unsupported 型で、移動の記録にならない
        self.assertEqual(_store(3, dict(ID, cond_wish="on")).named_targets("P003"), [TGT])


class TestScoreWithNamedIds(unittest.TestCase):
    def test_id_variants_same_utility_different_unmet_and_stable_order(self):
        c = _ctx(5)
        s = _free_slot(lambda t: t["z"] < c["scene"].H / 2 - 3, k=5)
        a = _cand([_mv("K_T2", k=5), _add(s, k=5)], "X1", order=1, k=5)
        b = _cand([_mv(s, k=5), _add("K_T2", k=5)], "X2", order=2, k=5)
        self.assertEqual(a["physical_key"], b["physical_key"])
        rules = dict(ID, move="relation")
        store = _store(5, rules)
        pms = {p: store.person_model(p, "B", "P005") for p in V7.PERSONS}
        out = []
        for cands in ([c["base"], a, b], [c["base"], b, a]):
            fn, _ = MV10.conditions10(c["scene"], c["ev"], c["base"], store, "P005", rules10(**rules), {}, None)
            r = S10.score10(c["ev"], cands, pms, store.op_goals_active("P005"), c["base"], VM.sel_settings(), levels=store.levels_active(), rules=rules, base_id="P005", extra_conditions=fn, named_ids=[TGT])
            out.append(r)
            self.assertEqual(r["by_id"]["X1"]["per_person"]["G3"]["U"], r["by_id"]["X2"]["per_person"]["G3"]["U"])
            self.assertEqual(r["by_id"]["X1"]["total"], r["by_id"]["X2"]["total"])
            self.assertEqual((r["by_id"]["X1"]["unmet_total"], r["by_id"]["X2"]["unmet_total"]), (0, 1))
            self.assertEqual(r["chosen"], "X1")
        self.assertEqual([x["cand_id"] for x in out[0]["rows"]], [x["cand_id"] for x in out[1]["rows"]])

    def test_same_unmet_variants_order_does_not_depend_on_input_order(self):
        """未達数・総費用・物理配置が同じで ID の位置が違う 2 候補の順は、候補の並びに依らない（同点規則の変化量、その次に名指しの ID の位置を含む鍵で決まる）。"""
        c = _ctx(5)
        s = _free_slot(lambda t: t["z"] < c["scene"].H / 2 - 3, k=5)
        s2 = _free_slot(lambda t: t["z"] < c["scene"].H / 2 - 3, k=5, avoid=(s,))
        a = _cand([_mv(s, k=5), _add(s2, k=5)], "Y1", order=1, k=5)
        b = _cand([_mv(s2, k=5), _add(s, k=5)], "Y2", order=2, k=5)
        self.assertEqual(a["physical_key"], b["physical_key"])
        store = _store(5, dict(ID))
        pms = {p: store.person_model(p, "B", "P005") for p in V7.PERSONS}
        first = []
        for cands in ([a, b, c["base"]], [b, a, c["base"]]):
            r = S10.score10(c["ev"], cands, pms, store.op_goals_active("P005"), c["base"], VM.sel_settings(), rules=dict(ID), base_id="P005", named_ids=[TGT])
            order = [x["cand_id"] for x in r["rows"] if x["cand_id"] in ("Y1", "Y2")]
            first.append(order[0])
            self.assertEqual(r["by_id"]["Y1"]["total"], r["by_id"]["Y2"]["total"])
            self.assertEqual(r["by_id"]["Y1"]["unmet_total"], r["by_id"]["Y2"]["unmet_total"])
            exp = min((a, b), key=lambda x: (x["change"].get("objects_changed", x["n_edits"]), x["change"].get("move_distance_m", 0.0), x["change"].get("region_area_change_m2", 0.0), x["physical_key"], x["identity_key"]))
            self.assertEqual(order[0], exp["cand_id"])
        self.assertEqual(first[0], first[1])


class TestKeys(unittest.TestCase):
    def test_identity_and_cache_keys(self):
        c = _ctx()
        e = c["e"]
        gen, lp = e["settings"]["gen"], e["settings"].get("lawn_partial")
        k0 = MV10.cand_cache_key(e["spec"], lp, c["base_state"], gen, "P003", "P002", ())
        k1 = MV10.cand_cache_key(e["spec"], lp, c["base_state"], gen, "P003", "P002", (TGT,))
        self.assertNotEqual(k0, k1)
        self.assertEqual(MV10.identity_key(c["base_state"], ()), CA.physical_key(c["base_state"]))
        self.assertNotEqual(MV10.identity_key(c["base_state"], (TGT,)), CA.physical_key(c["base_state"]))


class TestPipeline(unittest.TestCase):
    """対話処理（run10）を通す。round1（名指しなし）と round2（T1）。"""

    def test_no_named_round_is_unchanged_by_named_dedup(self):
        a = V10.run10(DID, {}, upto=2, event_source="reinterpret", select_rounds={1})
        b = V10.run10(DID, dict(ID), upto=2, event_source="reinterpret", select_rounds={1})
        ra, rb = VM.round_of(a, 1), VM.round_of(b, 1)
        self.assertEqual(rb["named_ids"], [])
        self.assertEqual(ra["candidates"]["set_hash"], rb["candidates"]["set_hash"])
        saved = V7.dialogue(DID)["rounds"]["round1"]
        self.assertEqual(rb["candidates"]["set_hash"], saved["candidates"]["set_hash"])
        for m in V7.MODES:
            self.assertEqual(ra["selection"][m]["chosen"], rb["selection"][m]["chosen"])
            self.assertEqual(rb["selection"][m]["chosen"], saved["selection"][m]["chosen"])
            self.assertIsNone(rb["selection"][m]["same_identity_as_presented"])

    def test_t1_k3_named_reproduces_v9(self):
        rec = V10.run10(DID, dict(ID, move="relation"), upto=3, event_source="reinterpret", select_rounds={2})
        rr = VM.round_of(rec, 2)
        v9 = VM.load(VM.RUN9M / "move_T1.json")["conditions"]["named_id"]["K3"]
        s = rr["selection"]["B"]
        self.assertEqual(rr["named_ids"], [TGT])
        self.assertEqual(rr["candidates"]["n"], 5479)
        self.assertEqual((s["ops_text"], s["chosen_physical_key"], s["total_chosen"], s["n_ties"], s["unmet_chosen"]["used"]),
                         (v9["chosen"]["ops_text"], v9["chosen"]["physical_key"], v9["chosen"]["total"], v9["n_ties"], v9["chosen"]["unmet9"]))
        self.assertIn("G3-k02", rec["event_log_summary"]["technical_failures_kept"])

    def test_presented_match_distinguishes_id_positions(self):
        """人工対照: 入力の次案 P003 を、選択案と同じ物理配置で対象の ID の位置が違う配置に置き換える。"""
        rules = dict(ID, move="moved")
        ctx, cand = V10.providers10(DID)
        raw = V9.raw_outputs(DID)
        inp0 = V7.support_input_full(DID, 3)
        run = lambda inp: VM.round_of(P10.run_support10(inp, rules=rules, raw_outputs=raw, event_source="reinterpret", cand_provider=cand, context_provider=ctx, select_rounds={2}, modes=["B"]), 2)["selection"]["B"]  # noqa: E731
        s0 = run(inp0)
        cands, _ = VM.named_cands(2)
        A = next(x for x in cands if x["cand_id"] == s0["chosen"])
        Bs = [x for x in cands if x["physical_key"] == A["physical_key"] and x["cand_id"] != A["cand_id"]]
        self.assertTrue(Bs, "選択案に ID の違う同じ物理配置の候補がある")
        for given, same_id in ((Bs[0], False), (A, True)):
            inp = copy.deepcopy(inp0)
            for g in inp["proposals"]:
                if g["proposal_id"] == "P003":
                    g["state"] = copy.deepcopy(given["state"])
            s = run(inp)
            self.assertEqual(s["chosen"], A["cand_id"])
            self.assertIs(s["same_as_presented"], True)
            self.assertIs(s["same_identity_as_presented"], same_id)
            self.assertEqual(s["n_candidates_with_presented_physical_layout"], 1 + len(Bs))
            self.assertEqual(s["presented_row"]["cand_id"], given["cand_id"])

    def test_execution_applies_chosen_id_position(self):
        """次案を与えない入力では、選んだ案が適用され、対象の ID は選んだ候補の行き先にある。"""
        ctx, cand = V10.providers10(DID)
        rec = P10.run_support10(V7.support_input_full(DID, 2), rules=dict(ID, move="relation"), raw_outputs=V9.raw_outputs(DID), event_source="reinterpret", cand_provider=cand, context_provider=ctx,
                                select_rounds={2}, modes=["B"])
        rr = rec["rounds"][-1]
        self.assertFalse(rr["adopted_given_proposal"])
        self.assertTrue(rr["applied_all"])
        s = rr["selection"]["B"]
        st = SW.State.from_json(rr["state_after"])
        mv = next(o for o in s["ops"] if o["op"] == "move_object" and o["id"] == TGT)
        self.assertEqual((st.objects[TGT]["x"], st.objects[TGT]["z"]), (mv["x"], mv["z"]))
        self.assertEqual(rr["identity_key_after"], s["chosen_identity_key"])
        self.assertEqual(rec["proposals"][-1]["proposal_id"], "P003")


if __name__ == "__main__":
    unittest.main()
