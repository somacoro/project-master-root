"""pw-dev-v10 のコアの単体テスト（送信なし。PLAZA_API_DISABLED=1）。

  規則の切替、公開の原発話全文の追加解釈（③）、操作間の優先と増設の側の範囲、条件付きの希望の適用条件、十分性の測定量、
  記録（条件付きの希望・撤回時の連動・十分性の測定量の失効）、達成条件の鍵と未達の数え方、採点（v9 との一致、対応する測定量の十分性、名指しの ID の同点の順）、
  対話処理（規則を全て切った時の v9 との一致、選んだ案を次巡の基準案にする人工の複数巡の例）、保存した診断の要約の照合。
候補集合（作業用の場所）には依存しない。保存した要約がない時は、その照合だけを飛ばす。
個別移動の診断は test_spatial_step2_pw_w10_move.py、地表と環境は test_spatial_step2_pw_w10_surface.py。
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
import spatial_step2_pw_v10 as V10  # noqa: E402
import spatial_step2_pw_v10_checks as CK  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w7 import context7 as CX7  # noqa: E402
from plaza_backend.consensus_w9 import interpret9 as I9  # noqa: E402
from plaza_backend.consensus_w9 import select9 as S9  # noqa: E402
from plaza_backend.consensus_w9.records9 import RecordStore9  # noqa: E402
from plaza_backend.consensus_w10 import conditions10 as CD10  # noqa: E402
from plaza_backend.consensus_w10 import fulltext10 as FT  # noqa: E402
from plaza_backend.consensus_w10 import interpret10 as I10  # noqa: E402
from plaza_backend.consensus_w10 import move10 as MV10  # noqa: E402
from plaza_backend.consensus_w10 import pipeline10 as P10  # noqa: E402
from plaza_backend.consensus_w10 import select10 as S10  # noqa: E402
from plaza_backend.consensus_w10.records10 import RecordStore10  # noqa: E402
from plaza_backend.consensus_w10.rules10 import RULES10_OFF, is_v6_equivalent, is_v9_equivalent, need_move, rules10  # noqa: E402

V7, V8, V9, R = V10.V7, V10.V8, V10.V9, V10.R
RUN = V10.RUN10
PERSONS = V10.PERSONS
mk, lab, SITE = V8._mk, V9.lab, V9.SITE
_CX = {}


def cx_at(k=0):
    """R2 の公開環境と、r2B の実際に提示した案（P001〜Pk）からの文脈（公開の入力だけ）。"""
    if k not in _CX:
        _CX[k] = V7.context_at("r2B", k)
    return _CX[k]


def small_set():
    """公開の初期配置からの候補集合（旧版の生成規則。736 件）。"""
    if "set" not in _CX:
        cx = cx_at(0)
        e = R.env()
        _CX["set"] = CG.generate(cx["scene"], cx["scene"].initial_state(), "P001_", e["settings"]["gen"].get("max_edits"), e["settings"]["gen"].get("budget"), "P000")[0]
    return _CX["set"]


class RulesTest(unittest.TestCase):
    def test_default_is_all_off(self):
        self.assertEqual(rules10(), RULES10_OFF)
        self.assertTrue(is_v6_equivalent(rules10()) and is_v9_equivalent(rules10()))
        self.assertTrue(is_v9_equivalent(rules10(unit=True, unmet_count="dedup")))
        self.assertFalse(is_v9_equivalent(rules10(cond_wish="on")))
        self.assertFalse(is_v6_equivalent(rules10(unit=True)))

    def test_unknown_rule_or_value_is_rejected(self):
        with self.assertRaises(KeyError):
            rules10(sidewalk=True)
        for kw in ({"move": True}, {"op_priority": "strict"}, {"suff_map": "all"}, {"dedup": "id"}, {"accept": "V9"}, {"cond_gather": "six"}):
            with self.assertRaises(ValueError):
                rules10(**kw)

    def test_move_reading_is_needed_only_for_move_related_rules(self):
        self.assertFalse(need_move(rules10(unit=True, meaning_rule=True, suff_map="matched", fulltext_fill=True)))
        for kw in ({"move": "moved"}, {"cond_wish": "on"}, {"op_priority": "edits"}, {"dedup": "named_id"}):
            self.assertTrue(need_move(rules10(**kw)))

    def test_api_disabled(self):
        self.assertEqual(os.environ.get("PLAZA_API_DISABLED"), "1")


class FullTextTest(unittest.TestCase):
    def test_widen_to_clause_boundaries(self):
        t = "北側は静かなので、人が集まって座れる場所がほしいです。芝生はそのままで。"
        self.assertEqual(FT.widen_to_clauses(t, "座れる場所がほしいです"), "人が集まって座れる場所がほしいです")
        self.assertEqual(FT.widen_to_clauses(t, "見つからない句"), "見つからない句")
        self.assertEqual(FT.widen_to_clauses("みんなで集まれるように、座れる場所がほしい", "座れる場所がほしい"), "座れる場所がほしい")      # 別の節の語は拾わない

    def test_quantity_with_min_word_only(self):
        cx = cx_at(0)
        r = FT.read_utterance("今は全体で9席です。北側は少なくとも6席ほしいです。", "PX", "PX-t1", "P000", cx["X"], R.env()["spec"], cx["props"]["P000"]["state"])
        self.assertEqual(len(r["events"]), 1)
        e = r["events"][0]
        self.assertEqual((e["kind"], e["target"]["item"], e["target"]["scope"]["label"], e["level"]["value"], e["acquired_by"]), ("level_goal", "seats", "北", 6, FT.R2F))
        self.assertTrue(any("最低の語" in s["reason"] for s in r["skipped"]))

    def test_request_becomes_this_turn_goal_and_scope_is_nearest_cue(self):
        cx = cx_at(0)
        r = FT.read_utterance("北側にもベンチを足して全体で15席以上にしてほしいです。", "PX", "PX-t2", "P000", cx["X"], R.env()["spec"], cx["props"]["P000"]["state"])
        e = r["events"][0]
        self.assertEqual((e["kind"], e["goal_type"], e["target"]["item"], e["target"]["scope"], e["quantity"]["value"], e["valid"]["scope"]), ("op_goal", "quantity", "seats", None, 15, "this_turn"))

    def test_each_scope_and_unstated_scope(self):
        cx = cx_at(0)
        r = FT.read_utterance("東西の木の近くにそれぞれ3席以上とイベント用の空き900 m²以上を保ちたいです。", "PX", "PX-t3", "P000", cx["X"], R.env()["spec"], cx["props"]["P000"]["state"])
        got = sorted((e["target"]["item"], (e["target"]["scope"] or {}).get("label"), e["level"]["value"]) for e in r["events"])
        self.assertEqual(got, sorted([("rest_seats", "東", 3), ("rest_seats", "西", 3), ("event_area", None, 900.0)]))
        ev = next(e for e in r["events"] if e["target"]["item"] == "event_area")
        self.assertFalse(ev["fulltext"]["scope_stated"])            # 範囲を述べていない（敷地全体・中央に補わない）

    def test_conditional_move_is_kept_as_condition_not_request(self):
        cx = cx_at(2)
        st = cx["props"]["P002"]["state"]
        r = FT.read_utterance("南西の階段そばのベンチを東側へ移すなら、通り道をふさがない位置に置き、全体で15席以上にしてほしいです。", "PX", "PX-t4", "P002", cx["X"], R.env()["spec"], st)
        mv = next(e for e in r["events"] if e.get("goal_type") == "object_move")
        self.assertFalse(mv["usable"])
        self.assertTrue(mv["move"]["conditional"])
        self.assertEqual(mv["target"]["object_id"], "bench#3")
        q = next(e for e in r["events"] if e.get("goal_type") == "quantity")
        self.assertEqual(q["fulltext"]["cond_scope"], {"narrow": False, "wide": True})

    def test_policy_holds_when_not_independently_established(self):
        cx = cx_at(2)
        st = cx["props"]["P002"]["state"]
        text = "南西の階段そばのベンチを東側へ移すなら、通り道をふさがない位置に置き、全体で15席以上にしてほしいです。"
        r = FT.read_utterance(text, "G3", "G3-t5", "P002", cx["X"], R.env()["spec"], st)
        empty = RecordStore10(PERSONS, R.env()["settings"].get("store"))
        acts = {(x["event"].get("goal_type") or x["event"]["kind"]): x["action"] for x in FT.apply_policy(empty, "G3", r["events"])}
        self.assertEqual(acts, {"object_move": "apply", "quantity": "hold"})
        store = RecordStore10(PERSONS, R.env()["settings"].get("store"))
        V10.mock_apply10(store, cx, "G3", "G3-t0", "P002", [mk(type="wish", span="15席以上ほしい", item="seats", scope=SITE, direction="+", quantity={"value": 15, "unit": "席", "mode": "total"}, persistence="persistent")], rules={"level": True})
        acts = {(x["event"].get("goal_type") or x["event"]["kind"]): x["action"] for x in FT.apply_policy(store, "G3", r["events"])}
        self.assertEqual(acts["quantity"], "apply_restated")

    def test_clause_of_second_quantity_does_not_start_with_the_previous_min_word(self):
        cx = cx_at(0)
        r = FT.read_utterance("東西の木の近くにそれぞれ3席以上とイベント用の空き900 m²以上を保ちたいです。", "PX", "PX-t6", "P000", cx["X"], R.env()["spec"], cx["props"]["P000"]["state"])
        ev = next(e for e in r["events"] if e["target"]["item"] == "event_area")
        self.assertTrue(ev["span"].startswith("イベント用の空き"))

    def test_reader_does_not_look_at_ids(self):
        import inspect
        src = inspect.getsource(FT)
        for token in ("G3", "G4", "r2B", "k02", "K_T2", "bench#"):
            self.assertNotIn(token, src)


class InterpretTest(unittest.TestCase):
    def test_rules_off_gives_the_same_events_as_v9(self):
        cx = cx_at(0)
        out = V7.raw_output("r2B", "G3-open")
        uu = {"utterance_id": "G3-open", "person": "G3", "text": next(u["text"] for u in V7.dialogue("r2B")["state"]["utterances"] if u["utterance_id"] == "G3-open"), "base_proposal_id": "P000"}
        for rl in ({}, {"unit": True, "level": True, "maintain": True, "meaning_rule": True}):
            a = I9.interpret9(out, uu, cx["X"], cx["vocab"], cx["order"], rules=rl, scene_spec=R.env()["spec"])["events"]
            b = I10.interpret10(out, uu, cx["X"], cx["vocab"], cx["order"], rules=rl, scene_spec=R.env()["spec"])["events"]
            self.assertEqual(B.canonical(a), B.canonical(b))

    def test_op_priority_keeps_the_scope_of_the_add_side(self):
        r = I10.read_op_priority10("ただ、北側に席を追加するより、あのベンチを芝生の東の縁へ移してほしいです。")
        self.assertEqual([(x["kind"], (x["add_scope"] or {}).get("label")) for x in r], [("prefer_move_over_add", "北")])
        r = I10.read_op_priority10("席を増やすより、そのベンチを移してほしいです。")
        self.assertEqual([(x["kind"], x["add_scope"]) for x in r], [("prefer_move_over_add", None)])
        self.assertEqual(I10.read_op_priority10("ベンチを東へ移してほしいです。"), [])

    def test_op_priority_sources(self):
        text = "ただ、北側に席を追加するより、南西の階段そばにあるベンチを芝生の西の縁へ移してほしいです。"
        out = {"evidence": [{"type": "op_request", "span": "南西の階段そばにあるベンチを芝生の西の縁へ移してほしいです。"}]}
        uu = {"utterance_id": "PX-p1", "person": "PX", "text": text, "base_proposal_id": "P002"}
        self.assertEqual(I10.op_priority_events(out, uu, rules10(op_priority="edits")), [])                      # ②: 根拠部分に優先の語がない
        ev = I10.op_priority_events(out, uu, rules10(op_priority="edits", priority_source="full_text"))        # ③: 原発話全文
        self.assertEqual([(e["priority"], e["add_scope"]["label"], e["acquired_by"], e["valid"]["scope"]) for e in ev], [("prefer_move_over_add", "北", I10.R2F, "this_turn")])

    def test_applies_when(self):
        cx = cx_at(2)
        st = cx["props"]["P002"]["state"]
        spec = R.env()["spec"]
        a = I10.applies_when_of("南西の階段そばのベンチを移すなら", spec, st)
        self.assertEqual((a["type"], a["object_id"]), ("target_moved", "bench#3"))
        self.assertEqual(I10.applies_when_of("雨の日だけ", spec, st)["type"], "undetermined")
        self.assertEqual(I10.applies_when_of("どこかのベンチを移すなら", spec, st)["type"], "undetermined")

    def test_conditional_request_typed_as_this_turn_request(self):
        # 事後追加の値 on+req: I′ が今回の依頼（op_request）としながら condition_text に「（対象）を移すなら」を取り出した証拠を、無条件の今回の操作目標にしない
        cx = cx_at(4)
        out = V7.raw_output("r2B", "G3-k04")
        uu = {"utterance_id": "G3-k04", "person": "G3", "text": next(u["text"] for u in V7.dialogue("r2B")["state"]["utterances"] if u["utterance_id"] == "G3-k04"), "base_proposal_id": "P004"}
        kinds = lambda rl: sorted((e["kind"], e.get("goal_type"), bool((e.get("move") or {}).get("conditional")), e.get("usable")) for e in I10.interpret10(out, uu, cx["X"], cx["vocab"], cx["order"], rules=rl, scene_spec=R.env()["spec"])["events"]  # noqa: E731
                                  if e["kind"] in ("op_goal", "conditional_wish"))
        on = kinds({"cond_wish": "on"})
        req = kinds({"cond_wish": "on+req"})
        self.assertIn(("op_goal", "direction", False, True), on)                  # on: 南側の席を保つ、が無条件の今回の操作目標のまま
        self.assertNotIn(("op_goal", "direction", False, True), req)
        self.assertIn(("conditional_wish", None, False, None), req)               # on+req: 条件付きの希望
        self.assertIn(("op_goal", "object_move", True, False), req)               # 移動する場合の条件（使えない移動の記録）

    def test_sufficiency_measure(self):
        f = I10.suff_measure_of
        self.assertEqual(f("南側の席は15席あるので十分です", "seats", True)["measure"], "count")
        self.assertEqual(f("南側の集まって座れる場所はもう十分です", "seats")["measure"], "gathering")
        self.assertEqual(f("南側はもう十分です", "seats")["measure"], "undetermined")
        self.assertEqual(f("南側の集まって座れる席はもう十分です", "seats")["measure"], "undetermined")
        self.assertEqual(f("中央の芝生は十分に広く", "lawn_area")["measure"], "area")


class RecordsTest(unittest.TestCase):
    RL = {"level": True, "maintain": True, "meaning_rule": True, "suff_map": "matched", "cond_wish": "on"}

    def _cond(self, text="南西の階段そばのベンチを移すなら、南側の席は減らさないでほしいです", direction="maintain"):
        return [mk(type="wish", span=text, item="seats", scope=lab("南"), direction=direction, persistence="conditional", condition_text="南西の階段そばのベンチを移すなら")]

    def test_conditional_wish_is_not_converted_to_unconditional(self):
        cx = cx_at(2)
        st = RecordStore10(PERSONS, R.env()["settings"].get("store"))
        V10.mock_apply10(st, cx, "G3", "G3-r1", "P002", self._cond(), rules=self.RL)
        ps = st.p["G3"]
        self.assertEqual(len(ps.lists["cond_conditions"]), 1)
        self.assertEqual(ps.lists["cond_conditions"][0]["applies_when"]["object_id"], "bench#3")
        self.assertEqual(st.person_model("G3", "B", "P002")["weights"], {})          # 効用の項目にならない
        self.assertEqual(st.moves_active("P002"), [])                              # 移動の依頼にならない
        self.assertEqual(st.levels_active(), [])                                   # 継続的な水準にならない
        self.assertEqual(st.named_targets("P002"), ["bench#3"])

    def test_conditional_wish_restated_and_superseded(self):
        cx = cx_at(2)
        st = RecordStore10(PERSONS, R.env()["settings"].get("store"))
        V10.mock_apply10(st, cx, "G3", "G3-r1", "P002", self._cond(), rules=self.RL)
        V10.mock_apply10(st, cx, "G3", "G3-r2", "P002", self._cond(), rules=self.RL)
        recs = st.p["G3"].lists["cond_conditions"]
        self.assertEqual((len(recs), recs[0]["utterance_ids"]), (1, ["G3-r1", "G3-r2"]))
        V10.mock_apply10(st, cx, "G3", "G3-r3", "P002", self._cond("南西の階段そばのベンチを移すなら、南側に人が集まって座れる場所を残したいです"), rules=self.RL)
        self.assertEqual([(r["measure"], r["status"]) for r in recs], [("count", "superseded"), ("gathering", "active")])

    def test_withdrawal_cascade_is_a_switch(self):
        cx = cx_at(2)
        res = {}
        for cascade in (False, True):
            st = RecordStore10(PERSONS, R.env()["settings"].get("store"), cascade=cascade)
            rl = dict(self.RL, withdraw_cascade=cascade)
            V10.mock_apply10(st, cx, "G3", "G3-w1", "P002", [mk(type="wish", span="南側は6席以上ほしいです", item="seats", scope=lab("南"), direction="+", quantity={"value": 6, "unit": "席", "mode": "total"}, persistence="persistent"),
                                                              mk(type="wish", span="北側は3席以上ほしいです", item="seats", scope=lab("北"), direction="+", quantity={"value": 3, "unit": "席", "mode": "total"}, persistence="persistent")], rules=rl)
            V10.mock_apply10(st, cx, "G3", "G3-w2", "P002", self._cond(), rules=rl)
            V10.mock_apply10(st, cx, "G3", "G3-w3", "P002", [mk(type="withdrawal", span="南側の座れる場所の希望は取り下げます", item="seats", scope=lab("南"), persistence="persistent")], rules=rl)
            res[cascade] = (sorted(f"{e['target']['scope']['label']}:{e['status']}" for e in st.p["G3"].lists["levels"]), [r["status"] for r in st.p["G3"].lists["cond_conditions"]])
        self.assertEqual(res[False], (["北:active", "南:active"], ["active"]))
        self.assertEqual(res[True], (["北:active", "南:withdrawn_with_wish"], ["withdrawn_with_wish"]))

    def test_sufficiency_measure_follows_the_sufficiency(self):
        cx = cx_at(2)
        st = RecordStore10(PERSONS, R.env()["settings"].get("store"))
        V10.mock_apply10(st, cx, "G3", "G3-s0", "P002", [mk(type="wish", span="南側に座れる場所がほしいです", item="seats", scope=lab("南"), direction="+", persistence="persistent")], rules=self.RL)
        V10.mock_apply10(st, cx, "G3", "G3-s1", "P002", [mk(type="sufficiency", span="南側の席は今の数で十分です", item="seats", scope=lab("南"), persistence="until_changed")], rules=self.RL)
        self.assertEqual({k: v["measure"] for k, v in st.person_model("G3", "B", "P002")["suff_measure"].items()}, {("seats", "geo:南"): "count"})
        V10.mock_apply10(st, cx, "G3", "G3-s2", "P002", [mk(type="op_request", span="南側にベンチを足してほしいです", item="seats", scope=lab("南"), direction="+", persistence="this_turn")], rules=self.RL)
        self.assertEqual(st.person_model("G3", "B", "P002")["suff"], {})
        self.assertEqual([x["status"] for x in st.p["G3"].lists["suff_measures"]], ["inactive_with_sufficiency"])

    def test_empty_v10_lists_do_not_appear_in_snapshots(self):
        a, b = RecordStore9(PERSONS, None, compat_v6=True), RecordStore10(PERSONS, None, compat_v6=True)
        self.assertEqual(a.snapshot3("G3"), b.snapshot3("G3"))
        self.assertEqual(a._sig("G3"), b._sig("G3"))

    def test_export_has_provenance(self):
        cx = cx_at(2)
        st = RecordStore10(PERSONS, R.env()["settings"].get("store"))
        V10.mock_apply10(st, cx, "G3", "G3-e1", "P002", self._cond(), rules=self.RL)
        rows = st.export_records("G3")
        c = next(r for r in rows if r["type"] == "conditional_condition")
        self.assertEqual((c["utterance_ids"], c["base_proposal_id"], c["applies_when"]["type"], c["valid"]["scope"]), (["G3-e1"], "P002", "target_moved", "conditional"))


class ConditionsTest(unittest.TestCase):
    def _c(self, key, met=False, **kw):
        return dict({"source": "x", "ev_id": None, "utterance_id": "u", "met": met, "key": key}, **kw)

    def test_only_fully_equal_keys_are_merged(self):
        k = ("ge", "G3", "count", "seats", "site", "seat", 12.0, None, None)
        self.assertEqual(CD10.count_unmet([self._c(k), self._c(k)])["dedup"], 1)
        for other in (("ge", "G4") + k[2:], k[:3] + ("rest_seats",) + k[4:], k[:4] + ("geo:南",) + k[5:], k[:6] + (10.0,) + k[7:], k[:5] + ("bench",) + k[6:], k[:7] + ("P002",) + k[8:], k[:8] + (("target_moved", "bench#3"),),
                      k[:2] + ("gathering",) + k[3:]):
            self.assertEqual(CD10.count_unmet([self._c(k), self._c(other)])["dedup"], 2, other)

    def test_not_applicable_and_skipped_are_not_counted(self):
        r = CD10.count_unmet([self._c(None, met=None, applies=False), self._c(None, met=None, skipped="x"), self._c(None, met=True), self._c(None, met=False)])
        self.assertEqual((r["each"], r["dedup"], r["n_not_applicable"], r["n_skipped"]), (1, 1, 1, 1))

    def test_v10_key_adds_unit_class_and_measure(self):
        self.assertEqual(CD10.key10(("ge", "G3", "seats", "site", 12.0, None), "seats", "人"), CD10.key10(("ge", "G3", "seats", "site", 12.0, None), "seats", "席"))
        self.assertNotEqual(CD10.key10(("eq", "G3", "bench_count", "site", 12.0, None), "bench_count", "台")[5], "seat")
        self.assertIsNone(CD10.key10(None, "seats"))


class SelectTest(unittest.TestCase):
    def _store(self, cls):
        st = cls(PERSONS, R.env()["settings"].get("store"))
        for row in V8.event_rows("r2B"):
            if row["utterance_id"].endswith("-open"):
                st.apply_event(copy.deepcopy(row))
        return st

    def test_same_as_v9_when_v10_rules_are_default(self):
        cx, cands = cx_at(0), small_set()
        base = next(c for c in cands if c["n_edits"] == 0)
        a, b = self._store(RecordStore9), self._store(RecordStore10)
        for rl in ({}, {"unmet_count": "dedup"}, {"meaning_eval": True, "beyond_min": "cap"}):
            for m in ("A", "B", "E"):
                r9 = S9.score9(cx["ev"], cands, {p: a.person_model(p, m, "P000") for p in PERSONS}, a.op_goals_active("P000"), base, V9.sel_settings(), levels=a.levels_active(), rules=rl, base_id="P000")
                r10 = S10.score10(cx["ev"], cands, {p: b.person_model(p, m, "P000") for p in PERSONS}, b.op_goals_active("P000"), base, V9.sel_settings(), levels=b.levels_active(), rules=rl, base_id="P000")
                self.assertEqual([(x["cand_id"], x["total"], x["unmet_total"]) for x in r9["rows"]], [(x["cand_id"], x["total"], x["unmet_total"]) for x in r10["rows"]])

    def test_matched_sufficiency_does_not_transfer_between_measures(self):
        cx, cands = cx_at(0), small_set()
        base = next(c for c in cands if c["n_edits"] == 0)
        st = self._store(RecordStore10)
        st.set_meaning("G3", "seats", "geo:南", "gathering", I10.R3)
        pms = {p: st.person_model(p, "B", "P000") for p in PERSONS}
        key = ("seats", "geo:南")
        ref = S10.score10(cx["ev"], cands, pms, [], base, V9.sel_settings(), rules={"meaning_eval": True, "suff_map": "matched"}, base_id="P000")
        sha = lambda r: V10.sha_obj([(x["cand_id"], x["total"]) for x in r["rows"]])  # noqa: E731
        for meas, changes in (("count", False), ("undetermined", False), ("gathering", True)):
            pm2 = copy.deepcopy(pms)
            pm2["G3"]["suff"][key] = 3.0
            pm2["G3"]["suff_measure"][key] = {"measure": meas, "base_proposal_id": "P000", "scope": V9.south_scope("r2B")}
            r = S10.score10(cx["ev"], cands, pm2, [], base, V9.sel_settings(), rules={"meaning_eval": True, "suff_map": "matched"}, base_id="P000", suff_ctx={("G3", "seats", "geo:南"): 3})
            self.assertEqual(sha(r) != sha(ref), changes, meas)

    def test_named_id_breaks_ties_deterministically(self):
        cx, cands = cx_at(0), small_set()
        base = next(c for c in cands if c["n_edits"] == 0)
        st = self._store(RecordStore10)
        pms = {p: st.person_model(p, "B", "P000") for p in PERSONS}
        c = next(x for x in cands if x["n_edits"] == 1)
        twin = dict(copy.deepcopy(c), cand_id="P001_twin", order=len(cands), identity_key=c["physical_key"] + "|zzzz")
        orig = dict(c, identity_key=c["physical_key"] + "|aaaa")
        pool = [x if x["cand_id"] != c["cand_id"] else orig for x in cands]
        for order in (pool + [twin], [twin] + pool):
            r = S10.score10(cx["ev"], order, pms, [], base, V9.sel_settings(), rules={"dedup": "named_id"}, base_id="P000", named_ids=["bench#1"])
            self.assertLess(r["rank"][c["cand_id"]], r["rank"]["P001_twin"])


class MoveConditionsTest(unittest.TestCase):
    def test_priority_counts_only_adds_in_the_stated_scope(self):
        cx = cx_at(2)
        cands = [c for c in small_set()][:1]          # 文脈の確認だけ（下で人工の候補を作る）
        self.assertTrue(cands)
        base = {"cand_id": "b", "ops": [], "features": {"seats": 9}, "state": cx["props"]["P002"]["state"]}
        north = {"cand_id": "n", "ops": [{"op": "add_object", "x": 20.0, "z": 35.0}], "features": {"seats": 12}}
        south = {"cand_id": "s", "ops": [{"op": "add_object", "x": 20.0, "z": 5.0}], "features": {"seats": 12}}
        rec = {"priority": "prefer_move_over_add", "person": "G4", "utterance_id": "u", "target_ids": ["bench#3"], "add_scope": {"label": "南"}}
        sc = cx["ev"].rv.scopes
        self.assertTrue(MV10.priority_status10(rec, base, north, cx["scene"], sc)["met"])            # 南側の外の増設は、南側の増設より移動という優先に反しない
        self.assertFalse(MV10.priority_status10(rec, base, south, cx["scene"], sc)["met"])
        self.assertFalse(MV10.priority_status10(dict(rec, add_scope=None), base, north, cx["scene"], sc)["met"])
        both = {"cand_id": "m", "ops": south["ops"] + [{"op": "move_object", "id": "bench#3", "x": 5.0, "z": 20.0}], "features": {"seats": 12}}
        self.assertTrue(MV10.priority_status10(rec, base, both, cx["scene"], sc)["met"])              # 併用を許す読み
        self.assertFalse(MV10.priority_status10(rec, base, both, cx["scene"], sc, strict=True)["met"])  # 厳しい読み


class PipelineTest(unittest.TestCase):
    def test_rules_off_equals_v9_on_saved_history(self):
        a = V9.run9("r2B", None, upto=1, select=False, with_cands=False)
        b = V10.run10("r2B", None, upto=1, select=False, with_cands=False)
        n = V9._norm_version
        for ra, rb in zip(a["rounds"], b["rounds"]):
            self.assertEqual(B.canonical(n({k: ra.get(k) for k in V9.HEAD_KEYS})), B.canonical(n({k: rb.get(k) for k in V9.HEAD_KEYS})))
        self.assertTrue(b["v6_equivalent_rules"] and b["event_log_summary"]["event_bodies_same_as_v6"])

    def test_technical_failure_is_kept_and_fulltext_goes_to_a_separate_record(self):
        rec = V10.run10("r2B", {"fulltext_fill": True, "level": True, "unit": True}, upto=2, event_source="reinterpret", select=False, with_cands=False)
        self.assertEqual(rec["event_log_summary"]["technical_failures_kept"], ["G3-k02"])
        self.assertEqual([f["utterance_id"] for f in rec["fulltext"]], ["G3-k02"])
        self.assertFalse(any(r["utterance_id"] == "G3-k02" for r in rec["event_log"]["events"]))
        st = next(u for rr in rec["rounds"] for u in rr["utterances"] if u["utterance_id"] == "G3-k02")["interpretation"]["status"]
        self.assertEqual(st, "technical_failure")
        acts = {e["action"] for e in rec["fulltext"][0]["events"]}
        self.assertTrue(acts <= {"apply", "apply_restated", "hold"})

    def test_multi_round_uses_the_chosen_plan_as_next_base(self):
        e = R.env()
        cfg = dict(copy.deepcopy(e["settings"]), apply_mode="B", max_proposals=R.CAPS_PLAN["max_proposals"], on_missing_events="error")
        utts, outs = CK._mr_inputs()
        from plaza_backend.consensus_w4 import roles as R4
        rec = P10.run_support10(R4.build_support_input4(e["spec"], utts, (), (), cfg, None, None), rules=CK.INT_C, raw_outputs=outs, event_source="reinterpret", modes=["B"])
        self.assertEqual([rr["base"] for rr in rec["rounds"]], ["P000", "P001", "P002"])
        self.assertEqual(rec["rounds"][1]["named_ids"], ["bench#1"])
        self.assertEqual(rec["terminated"]["reason"], "all_explicit_accept")
        from plaza_backend.consensus_w import scene_w as SW
        for i, p in enumerate(rec["proposals"]):
            self.assertEqual(CA.physical_key(SW.State.from_json(p["state"])), rec["rounds"][i]["physical_key_after"])


class SavedSummaryTest(unittest.TestCase):
    """保存した診断の要約がある時だけ照合する（計算はしない）。"""

    def _load(self, *parts):
        p = RUN.joinpath(*parts)
        if not p.exists():
            self.skipTest(f"{p} がない")
        return V10.load(p)

    def test_regress(self):
        d = self._load("regress", "regress_summary.json")
        self.assertEqual((d["v6"]["n_round_records_equal"], d["v6"]["n_selection_rows_equal"]), (66, 180))
        self.assertTrue(d["v9_D5"]["all_chosen_equal"] and d["v9_D5"]["all_rows_sha_equal"] and d["v9_D2_r2B_C3"]["all_equal"] and d["v9_D3_r1A_round2"]["all_equal"])

    def test_artificial_checks(self):
        self.assertTrue(self._load("unmet", "unmet.json")["all_as_expected"])
        s = self._load("suff", "suff.json")
        self.assertTrue(s["all_criteria_met"] and s["all_invariants_hold"])
        self.assertTrue(self._load("multiround", "multiround.json")["all_criteria_met"])
        self.assertTrue(self._load("weights", "weights.json")["all_equal"])

    def test_r2b_baseline_reproduces_saved(self):
        d = self._load("r2b", "r2b_summary.json")
        self.assertTrue(d["V6_reproduces_saved_choice_and_presented"])


if __name__ == "__main__":
    unittest.main()
