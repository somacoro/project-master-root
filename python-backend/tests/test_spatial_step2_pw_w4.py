"""pw-dev-v4（consensus_w4）の単体テスト。API は使わない（PLAZA_API_DISABLED=1）。

  python -m unittest tests.test_spatial_step2_pw_w4
確認する範囲: 確定イベントの記録と再生、イベントIDごとの一度だけの適用、使えない操作目標と十分性、数量・対象・範囲の検証、復元の読み分け、
実効設定の記録、支援処理の再開、役割別の入力（本人役の許可項目・禁止鍵名・識別値）、I′ 新版の検証と変換、対話ループの終了と再開。
"""
import copy
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("PLAZA_API_DISABLED", "1")

from plaza_backend.consensus_w import candidates as CA
from plaza_backend.consensus_w import scene_w as SW
from plaza_backend.consensus_w import scenes_pw as SP
from plaza_backend.consensus_w3 import boundary as B
from plaza_backend.consensus_w3 import candgen3 as CG
from plaza_backend.consensus_w3 import envs as ENVS
from plaza_backend.consensus_w3 import select3 as S3
from plaza_backend.consensus_w3.env import EnvScene
from plaza_backend.consensus_w3.extract3 import Extractor3
from plaza_backend.consensus_w3.records3 import RecordStore3
from plaza_backend.consensus_w4 import dialogue4 as D4
from plaza_backend.consensus_w4 import iprime2 as I2
from plaza_backend.consensus_w4 import pipeline4 as P4
from plaza_backend.consensus_w4 import roles as R4
from plaza_backend.consensus_w4 import select4 as S4
from plaza_backend.consensus_w4.eventlog import EventLog, EventLogError
from plaza_backend.consensus_w4.extract4 import Extractor4
from plaza_backend.consensus_w4.records4 import RecordStore4

R0 = [("PA", "PA-s1", "南側の芝生を広げたいです"), ("PA", "PA-s2", "座れる場所もほしいです"),
      ("PB", "PB-s1", "東側に木の近くで休める場所がほしいです"), ("PB", "PB-s2", "イベントに使える広い空間がほしいです")]


def lsite():
    spec, _ = ENVS.lsite_with_slots(("T",))          # 置き場が少ない方（テストを軽くする）
    norm = EnvScene(ENVS.lsite()).normalization()
    settings = {"persons": ["PA", "PB"], "modes": ["A", "B", "E"], "apply_mode": "B", "norm": norm, "tie_rule": S3.SETTINGS["tie_rule"],
                "store": {"unresolved_policy": "hold_renorm", "contradiction_policy": "keep_both_and_flag"}, "gen": {"max_edits": 2, "budget": dict(CG.BUDGET_DEFAULT)}}
    return spec, settings


def utts(rows, rname):
    return [{"person": p, "utterance_id": uid, "text": t, "round": rname} for p, uid, t in rows]


def prop(scene, state_json, pid):
    st = SW.State.from_json(state_json)
    f = scene.features(st)
    f.pop("_masks", None)
    return {"cand_id": pid, "state": st.to_json(), "features": f, "physical_key": CA.physical_key(st)}


class TestEventLog(unittest.TestCase):
    def setUp(self):
        self.u = {"utterance_id": "u1", "person": "PA", "text": "芝生を広げたいです", "base_proposal_id": "P000"}
        self.ev = [{"kind": "wish", "span": "芝生を広げたい", "target": {"item": "lawn_area", "scope": None}, "direction": "+"}]

    def test_confirm_replay_and_refuse_reinterpretation(self):
        log = EventLog()
        rows, how = log.confirm(self.u, self.ev, "iprime_mock", "x", "y")
        self.assertEqual((how, rows[0]["event_id"], rows[0]["source"]), ("confirmed", "u1#e1", "iprime_mock"))
        self.assertEqual(log.confirm(self.u, self.ev, "iprime_mock", "x", "y")[1], "already_confirmed_identical")
        with self.assertRaises(EventLogError):
            log.confirm(self.u, [dict(self.ev[0], direction="-")], "rules", "x", "y")
        with self.assertRaises(EventLogError):
            log.check_utterance(dict(self.u, text="別の本文"))
        self.assertEqual(EventLog.from_json(log.to_json()).fingerprint(), log.fingerprint())

    def test_zero_events_are_also_confirmed(self):
        log = EventLog()
        log.confirm(self.u, [], "rules", "x", "y")
        self.assertTrue(log.has("u1"))
        self.assertEqual(log.events_for("u1"), [])

    def test_tamper_and_loss_detected(self):
        log = EventLog()
        log.confirm(self.u, self.ev, "rules", "x", "y")
        j = log.to_json()
        bad = copy.deepcopy(j)
        bad["events"][0]["event"]["direction"] = "-"
        with self.assertRaises(EventLogError):
            EventLog.from_json(bad)
        bad = copy.deepcopy(j)
        bad["events"] = []
        with self.assertRaises(EventLogError):
            EventLog.from_json(bad)


class TestRecords4(unittest.TestCase):
    def setUp(self):
        spec, _ = ENVS.sakai_v3()
        self.scene = EnvScene(spec)
        self.ev = S3.Evaluator3(self.scene, EnvScene(ENVS.sakai_base()).normalization())
        self.props = {"P000": prop(self.scene, self.scene.initial_state().to_json(), "P000")}
        self.kw = dict(value_fn=lambda pid, item, sc: self.ev.value(self.props[pid], item, sc) if pid in self.props else None, prev_of=lambda pid: None)

    def _run(self, Store, Xc, texts):
        store, X = Store(["G3"]), Xc(self.scene, self.ev.rv.scopes, **self.kw)
        for i, t in enumerate(["ベンチを増やして、座れる場所を増やしたいです"] + texts):
            for e in X.extract(t, "G3", f"u{i}", "P000"):
                store.apply(dict(e, person="G3"))
        return store

    def test_unusable_op_goal_keeps_sufficiency(self):
        texts = ["座席は今の数で十分です", "8人分の席がほしい"]
        v3 = self._run(RecordStore3, Extractor3, texts)._sig("G3")["sufficiency"]
        st4 = self._run(RecordStore4, Extractor4, texts)
        self.assertTrue(all(x.endswith(":superseded") for x in v3))               # v3 は十分性が置き換わる
        self.assertTrue(any(x.endswith(":active") for x in st4._sig("G3")["sufficiency"]))
        self.assertEqual(sum(1 for g in st4.op_goals_active("P000") if g["usable"]), 0)
        self.assertGreaterEqual(len(st4.p["G3"].lists["clarification"]), 1)

    def test_usable_increase_request_supersedes_sufficiency(self):
        st4 = self._run(RecordStore4, Extractor4, ["座席は今の数で十分です", "座席を6席増やしてほしい"])
        self.assertFalse(any(x.endswith(":active") for x in st4._sig("G3")["sufficiency"]))

    def test_apply_event_once(self):
        log = EventLog()
        u = {"utterance_id": "u1", "person": "G3", "text": "座席より芝生を重視したい", "base_proposal_id": "P000"}
        rows, _ = log.confirm(u, [{"kind": "importance_comparison", "span": u["text"], "comparison": {"preferred": "lawn_area", "over": "seats"}, "target": {"items": ["lawn_area", "seats"]}}], "manual", "x", "y")
        st = RecordStore4(["G3"])
        st.apply_event(rows[0])
        self.assertEqual(st.apply_event(rows[0])["class"], "duplicate_skipped")
        self.assertEqual(len(st.p["G3"].comparisons), 1)
        self.assertEqual(st.change_log[-1]["event_id"], "u1#e1")


class TestExtract4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec, _ = ENVS.sakai_v3()
        cls.scene = EnvScene(spec)
        cls.ev = S3.Evaluator3(cls.scene, EnvScene(ENVS.sakai_base()).normalization())
        cls.X3, cls.X4 = Extractor3(cls.scene, cls.ev.rv.scopes), Extractor4(cls.scene, cls.ev.rv.scopes)

    def one(self, X, t):
        return X.extract(t, "G3", "u", "P001")[0]

    def test_unsupported_object_is_not_converted_to_bench(self):
        self.assertEqual(self.one(self.X3, "テーブルを3台追加してほしい")["kind"], "op_goal")          # v3 の問題
        e = self.one(self.X4, "テーブルを3台追加してほしい")
        self.assertEqual((e["kind"], e["usable"], e["quantity_class"]), ("unsupported", False, "object_unsupported"))
        self.assertEqual(e["confirmed_parts"]["value"], 3)
        self.assertEqual(self.one(self.X4, "遊具を2台追加してほしい")["kind"], "unsupported")

    def test_undefined_place_and_relation_are_held(self):
        e = self.one(self.X4, "池のそばにベンチを3台追加してほしい")
        self.assertEqual((e["usable"], e["target"]["scope"]["kind"], e["quantity_class"]), (False, "unresolved", "scope_unresolved"))
        self.assertEqual(e["confirmed_parts"], {"value": 3, "unit": "台", "mode": "delta", "object": "bench"})
        r = self.one(self.X4, "木の近くにベンチを2台追加してほしい")
        self.assertEqual((r["usable"], r["quantity_class"], r["quantity"]["relation"]), (False, "relation_unresolved", "near:tree"))

    def test_quantity_classes_and_usable_cases_unchanged(self):
        want = {"ベンチを8台追加してほしい": ("add_count", True), "ベンチを合計8台にしてほしい": ("total_count", True), "座席を6席増やしてほしい": ("add_seats", True),
                "東西に4台ずつ追加してほしい": ("per_scope_count", True), "東西に4台ずつほしい": ("per_scope_count", False), "8人分の席がほしい": ("capacity_unresolved", False),
                "東側にベンチを2台追加してほしい": ("add_count", True)}
        for t, (qc, usable) in want.items():
            e = self.one(self.X4, t)
            self.assertEqual((e["quantity_class"], e["usable"]), (qc, usable), t)
            self.assertEqual(self.one(self.X3, t)["usable"], usable, t)
        self.assertEqual(self.one(self.X4, "あと3台ほしい")["quantity"]["object_resolution"]["status"], "assumed_from_catalog")

    def test_restore_aspect_words(self):
        for t, a in (("芝生を元に戻してほしい", "unspecified"), ("芝生を元の広さに戻してほしい", "level"), ("芝生を元の形に戻してほしい", "shape_location")):
            e = self.one(self.X4, t)
            self.assertEqual((e["kind"], e["restore_aspect"], e["shape_usable"]), ("restore_request", a, False), t)


class TestRestoreAndSelect4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = SW.Scene(SP.sk_split_path())
        st0 = cls.scene.initial_state()
        regs = {r["id"]: r for r in st0.to_json()["regions"]}
        cls.west = "R_lawn_w"
        v0 = regs[cls.west]["variant"]
        other = next(v for v in regs[cls.west]["variants"] if v != v0 and v != "none")
        st1, _ = SW.apply_edits(cls.scene, st0, [{"op": "set_region_variant", "id": cls.west, "variant": other}])
        cls.ev = S3.Evaluator3(cls.scene, cls.scene.normalization())
        cls.props = {"P000": prop(cls.scene, st0.to_json(), "P000"), "P001": prop(cls.scene, st1.to_json(), "P001")}
        cls.prev = {"P000": None, "P001": "P000"}
        cls.X = Extractor4(cls.scene, cls.ev.rv.scopes, value_fn=lambda pid, item, sc: cls.ev.value(cls.props[pid], item, sc), prev_of=lambda pid: cls.prev.get(pid),
                           state_fn=lambda pid: cls.props[pid]["state"])
        cls.cands, _ = CG.generate(cls.scene, st1, "C_", 1, None, "P001")
        cls.base = next(c for c in cls.cands if c["n_edits"] == 0)
        cls.v0 = v0

    def _store(self, text):
        store = RecordStore4(["G4"])
        for t, b in (("芝生を広くしたいです", "P000"), ("座れる場所もほしいです", "P000"), (text, "P001")):
            for e in self.X.extract(t, "G4", f"u{b}{len(store.change_log)}", b):
                store.apply(dict(e, person="G4"))
        return store

    def test_shape_target_is_the_changed_region(self):
        e = self.X.extract("芝生を元の形に戻してほしい", "G4", "u", "P001")[0]
        self.assertEqual((e["shape_usable"], e["shape_target"], e["reference_proposal_id"]), (True, {self.west: self.v0}, "P000"))
        e2 = self.X.extract("東側の芝生を元の形に戻してほしい", "G4", "u", "P001")[0]
        self.assertFalse(e2["shape_usable"])
        self.assertEqual(e2["shape_hold_reason"], "no_region_changed_between_reference_and_current")

    def test_explicit_shape_counts_shape_and_explicit_level_counts_level(self):
        for text, counted in (("芝生を元の形に戻してほしい", "shape"), ("芝生を元の広さに戻してほしい", "level")):
            store = self._store(text)
            og = store.op_goals_active("P001")
            for reading in ("level", "shape_if_identifiable"):
                r = S4.score4(self.ev, self.cands, {"G4": store.person_model("G4", "B", "P001")}, og, self.base, {"restore_reading": reading})
                g = r["by_id"][r["chosen"]]["op_goals"][0]
                self.assertEqual(g["counted"], counted, (text, reading))
                self.assertEqual(r["effective_settings"]["restore_reading"], reading)
                if counted == "shape":
                    st = SW.State.from_json({c["cand_id"]: c for c in self.cands}[r["chosen"]]["state"])
                    self.assertEqual(st.regions[self.west]["variant"], self.v0)

    def test_unspecified_follows_reading_setting(self):
        store = self._store("芝生を元に戻してほしい")
        og = store.op_goals_active("P001")
        pm = {"G4": store.person_model("G4", "B", "P001")}
        a = S4.score4(self.ev, self.cands, pm, og, self.base, {"restore_reading": "level"})
        b = S4.score4(self.ev, self.cands, pm, og, self.base, {"restore_reading": "shape_if_identifiable"})
        self.assertEqual(a["by_id"][a["chosen"]]["op_goals"][0]["counted"], "level")
        self.assertEqual(b["by_id"][b["chosen"]]["op_goals"][0]["counted"], "shape")
        self.assertIn("shape_met", a["by_id"][a["chosen"]]["op_goals"][0])          # 数えなかった方の判定も残す

    def test_score4_equals_score3_without_restore_goals(self):
        store = self._store("次の案では座れる場所を増やしてください")
        og = store.op_goals_active("P001")
        pm = {"G4": store.person_model("G4", "B", "P001")}
        for tie in ("tie-public-change-v1", "candidate_order"):
            a = S3.score3(self.ev, self.cands, pm, og, self.base, {"tie_rule": tie})
            b = S4.score4(self.ev, self.cands, pm, og, self.base, {"tie_rule": tie})
            self.assertEqual((a["chosen"], a["rank"], a["ties"]), (b["chosen"], b["rank"], b["ties"]))
            self.assertEqual(b["effective_settings"]["tie_rule"], tie)
        self.assertEqual(S4.check_declared({"tie_rule": "tie-public-change-v1"}, b["effective_settings"]), {"tie_rule": {"declared": "tie-public-change-v1", "effective": "candidate_order"}})


class TestPipelineAndDialogue4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec, cls.settings = lsite()
        cls.opening = [{"person": p, "utterance_id": uid, "text": t} for p, uid, t in R0]
        cls.priv = {p: {"description": f"（模擬）{p} の説明 MARK-{p}", "conditions_now": {}, "figure_refs": [], "source_note": "テスト"} for p in ("PA", "PB")}
        cls.script = {1: {"PA": "座席はそこそこでいいので、芝生のほうを大事にしたいです", "PB": "まだ決められません"},
                      2: {"PA": "この案でいいです", "PB": "この案でいいと思います"}}
        cls.mock = {"PA-r1": {"evidence": [{"type": "importance_comparison", "span": "芝生のほうを大事にしたい", "comparison": {"preferred": "lawn_area", "over": "seats"}, "persistence": "persistent"}]}}

    def make(self, **kw):
        return D4.Dialogue4(self.spec, self.settings, self.priv, lambda p, pi: (self.script.get(pi["turn"]["proposal_index"]) or {}).get(p),
                            lambda u, payload: copy.deepcopy(self.mock.get(u["utterance_id"])), allow_rules_fallback=True, **kw)

    def test_dialogue_terminates_resumes_and_keeps_confirmed_events(self):
        dx = self.make()
        rx = dx.run(self.opening)
        self.assertEqual((rx["terminated"]["reason"], rx["n_proposals"]), ("all_explicit_accept", 2))
        r1 = dx.last_record["rounds"][1]
        pa = next(u for u in r1["utterances"] if u["utterance_id"] == "PA-r1")
        self.assertEqual((pa["source"], pa["how"], pa["classes"]), ("iprime_mock", "replayed_confirmed", ["priority"]))
        self.assertEqual(dx.last_record["settings_check"]["n_mismatch"], 0)
        self.assertEqual(dx.last_record["event_log_summary"]["duplicate_applications_skipped"], 0)
        # 方式ごとの独立適用の照合
        for st in dx.selection_trace:
            self.assertEqual(set(st["chosen"]), {"A", "B", "E"})
        # 中断 → 保存 → 再開
        dy = self.make()
        dy.run(self.opening, stop_after_k=1)
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "state.json"
            B.save_support(f, dy.state_json())
            dz = self.make()
            dz.load_state(B.load_support(f))
        rz = dz.run(self.opening)
        self.assertEqual(P4.fingerprint_outputs4(dx.last_record), P4.fingerprint_outputs4(dz.last_record))
        self.assertEqual(rx["terminated"], rz["terminated"])
        strip = lambda t: [{k: x[k] for k in ("next", "candidate_set_hash", "chosen", "weights", "physical_key_after")} for x in t]  # noqa: E731
        self.assertEqual(strip(dx.selection_trace), strip(dz.selection_trace))

    def test_pipeline_applies_each_mode_independently_and_records_effective_settings(self):
        rec = P4.run_support4(R4.build_support_input4(self.spec, utts(R0, "round0"), (), (), self.settings))
        r = rec["rounds"][0]
        for m in ("A", "B", "E"):
            a = r["applied_by_mode"][m]
            self.assertTrue(a["applied_all"] and a["recomputed_matches_candidate"] and a["physical_key_matches_candidate"])
        led = rec["effective_settings_ledger"]
        self.assertEqual(len(led), 3 * 3)                                     # 共有 3 方式 ＋ 本人単独 2 人 × 3 方式
        self.assertTrue(all(x["effective"]["tie_rule"] == "tie-public-change-v1" and not x["mismatch_with_declared"] for x in led))
        self.assertEqual(rec["event_log_summary"]["sources"], ["rules"])

    def test_missing_events_raise_when_required_and_max_proposals(self):
        inp = R4.build_support_input4(self.spec, utts(R0, "round0"), (), (), dict(self.settings, on_missing_events="error"))
        with self.assertRaises(EventLogError):
            P4.run_support4(inp)
        d = D4.Dialogue4(self.spec, self.settings, self.priv, lambda p, pi: "まだ決められません", None, max_proposals=2, checkpoint=1)
        res = d.run(self.opening)
        self.assertEqual((res["terminated"]["reason"], res["n_proposals"]), ("max_proposals", 2))
        self.assertEqual(res["terminated"]["final_reactions"], {"PA": "hold", "PB": "hold"})
        self.assertEqual(res["checkpoint_state"]["k"], 1)

    def test_persona_input_has_no_internal_settings(self):
        d = self.make()
        d.run(self.opening)
        for rec in d.persona_inputs:
            pi, me = rec["input"], rec["person"]
            other = "PB" if me == "PA" else "PA"
            self.assertTrue(R4.validate_persona_input(pi))
            self.assertEqual(sorted(pi), sorted(R4.PERSONA_TOP))
            self.assertTrue(B.scan_markers(pi, [f"MARK-{me}"]))
            self.assertEqual(B.scan_markers(pi, [f"MARK-{other}", "tie-public-change-v1", "apply_mode", "hold_renorm", "0.6333333333"]), [])
        sup = d.session.support_view()
        self.assertEqual(B.scan_markers(sup, ["MARK-PA", "MARK-PB"]), [])
        self.assertIn("confirmed_events", sup)


class TestRoles(unittest.TestCase):
    def setUp(self):
        self.spec, _ = lsite()
        self.pi = R4.build_persona_input("PA", {"description": "x", "conditions_now": {}, "figure_refs": [], "source_note": "s"}, R4.public_scene_for_persona(self.spec), [], [], None, {"proposal_index": 0})

    def test_allow_list_and_forbidden_keys(self):
        self.assertTrue(R4.validate_persona_input(self.pi))
        self.assertEqual(R4.persona_forbidden_keys({"public_quantities": {"event_area": 1}}), [])          # 誤検出しない
        for bad in (dict(self.pi, settings_public={}), dict(self.pi, own_private=dict(self.pi["own_private"], conditions_now={"weights": {}})),
                    dict(self.pi, public=dict(self.pi["public"], proposals=[{"proposal_id": "P001", "rank": 1}]))):
            with self.assertRaises(R4.RoleBoundaryError):
                R4.validate_persona_input(bad)
        with self.assertRaises(R4.RoleBoundaryError):
            R4.build_persona_input("PA", {"description": "x", "true_weights": {}}, {}, [], [])

    def test_save_load_refuses_markers_of_others(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "p.json"
            fp = R4.save_persona(f, self.pi, other_markers=["OTHER"])
            self.assertEqual(B.fingerprint(R4.load_persona(f, other_markers=["OTHER"])), fp)
            with self.assertRaises(R4.RoleBoundaryError):
                R4.save_persona(f, dict(self.pi, turn={"proposal_index": 0, "note": "OTHER"}), other_markers=["OTHER"])

    def test_support_input_with_confirmed_events_is_validated(self):
        log = EventLog()
        log.confirm({"utterance_id": "u1", "person": "PA", "text": "t", "base_proposal_id": "P000"}, [], "rules", "x", "y")
        inp = R4.build_support_input4(self.spec, [], (), (), {}, None, log.to_json())
        self.assertTrue(R4.validate_support_input4(inp))
        bad = copy.deepcopy(inp)
        bad["confirmed_events"]["truth"] = 1
        with self.assertRaises(B.BoundaryError):
            R4.validate_support_input4(bad)
        with self.assertRaises(B.BoundaryError):
            R4.validate_support_input4(dict(inp, own_private={}))

    def test_persona_request_is_built_without_sending(self):
        req, meta = R4.build_persona_request(self.pi, "sys", [{"label": "図", "bytes": b"\x89PNG....", "class": "public_layout"}])
        self.assertEqual((len(meta), meta[0]["bytes"], req["model"]), (1, 8, None))
        self.assertIn("<omitted>", R4.redact_request(req)["messages"][1]["content"][2]["image_url"]["url"])


class TestIprime2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec, _ = ENVS.sakai_v3()
        cls.scene = EnvScene(spec)
        cls.ev = S3.Evaluator3(cls.scene, EnvScene(ENVS.sakai_base()).normalization())
        cls.props = {"P000": prop(cls.scene, cls.scene.initial_state().to_json(), "P000")}
        cls.X = Extractor4(cls.scene, cls.ev.rv.scopes, value_fn=lambda pid, item, sc: cls.ev.value(cls.props[pid], item, sc) if pid in cls.props else None,
                           prev_of=lambda pid: None, state_fn=lambda pid: cls.props[pid]["state"] if pid in cls.props else None)
        cls.vocab = I2.public_vocabulary(cls.scene, cls.ev.rv.scopes)

    def run_one(self, text, evidence):
        u = {"utterance_id": "u", "person": "G3", "text": text, "base_proposal_id": "P000"}
        return I2.interpret({"evidence": evidence}, u, self.X, self.vocab)

    def test_validation_rejects_bad_outputs(self):
        cmp_ = {"type": "importance_comparison", "span": "座席より芝生を重視したい", "comparison": {"preferred": "lawn_area", "over": "seats"}, "persistence": "persistent"}
        cases = {"E2": ("座席より芝生を重視したい", [dict(cmp_, span="芝生が一番")]), "E9": ("座席より芝生を重視したい", [dict(cmp_, weight=0.8)]),
                 "E5": ("座席より芝生を重視したい", [dict(cmp_, persistence="this_turn")]),
                 "E8": ("ベンチを増やしたい", [{"type": "op_request", "span": "ベンチを増やしたい", "item": "bench_count", "direction": "+", "quantity": {"value": 6, "unit": "台", "mode": "delta"}, "persistence": "this_turn"}]),
                 "E6": ("ベンチを2台追加", [{"type": "op_request", "span": "ベンチを2台追加", "item": "seats", "direction": "+", "quantity": {"value": 2, "unit": "台", "mode": "delta"}, "persistence": "this_turn"}])}
        for code, (text, evd) in cases.items():
            v = I2.validate({"evidence": evd}, text, self.vocab)
            self.assertFalse(v["ok"], code)
            self.assertTrue(any(e.startswith(code) for x in v["rejected"] for e in x["errors"]), code)
            self.assertEqual(v["items"], [])
        self.assertFalse(I2.validate(["x"], "t", self.vocab)["ok"])
        r = self.run_one("座席より芝生を重視したい", [dict(cmp_, weight=0.8)])
        self.assertEqual([e["kind"] for e in r["events"]], ["clarification"])          # 適用せず、確認待ちを立てる

    def test_conversion_keeps_unresolved_parts_and_scopes(self):
        r = self.run_one("東西両方に座席がほしい", [{"type": "wish", "span": "東西両方に座席がほしい", "item": "seats", "scope": {"type": "multi", "labels": ["東", "西"], "logic": "each"}, "direction": "+", "persistence": "persistent"}])
        self.assertEqual([e["target"]["scope"]["label"] for e in r["events"]], ["東", "西"])
        r = self.run_one("池のそばにベンチを3台追加してほしい", [{"type": "op_request", "span": "池のそばにベンチを3台追加してほしい", "item": "bench_count", "object_text": "ベンチ",
                                                               "scope": {"type": "undefined_place", "text": "池のそば"}, "direction": "+", "quantity": {"value": 3, "unit": "台", "mode": "delta"}, "persistence": "this_turn"}])
        e = r["events"][0]
        self.assertEqual((e["kind"], e["usable"], e["target"]["scope"]["kind"], e["confirmed_parts"]["value"]), ("op_goal", False, "unresolved", 3))
        r = self.run_one("テーブルを3台追加してほしい", [{"type": "unsupported", "span": "テーブルを3台追加してほしい", "object_text": "テーブル", "quantity": {"value": 3, "unit": "台", "mode": "delta"}, "persistence": "this_turn"}])
        self.assertEqual(r["events"][0]["kind"], "unsupported")
        r = self.run_one("公園のベンチを4台にしたい", [{"type": "op_request", "span": "ベンチを4台にしたい", "item": "bench_count", "object_text": "ブランコ", "direction": "+",
                                                    "quantity": {"value": 4, "unit": "台", "mode": "total"}, "persistence": "this_turn"}])
        self.assertEqual(r["events"][0]["kind"], "unsupported")                         # 物体の語がベンチでなければ変換しない

    def test_request_payload_is_public_only(self):
        payload = I2.build_user_payload("芝生を広げたい", "話者1", "P000", self.vocab)
        req = I2.build_request(payload)
        self.assertEqual(sorted(payload), sorted(I2.USER_KEYS))
        self.assertIsNone(req["model"])
        with self.assertRaises(ValueError):
            I2.build_request(dict(payload, private_note="x"))


if __name__ == "__main__":
    unittest.main()
