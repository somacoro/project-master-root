"""ステップ2 v2.1（2026-12-07、段階A前の修正）のテスト。API を使わない（偽の送信口・送信しない送信口だけ）。

python -m unittest tests.test_spatial_step2_pub21 -v（python-backend で、PLAZA_API_DISABLED=1 で実行）

対象（既存タスク IMP-02〜05・RES-07・RES-08 の小修正）: I の操作の検証（形式不正・必須参照・対象数・単位・帯・成分番号・所有者）、
取引としての適用（巻き戻し）、I の結果の区別、試行予算の共有（通信・JSON・スキーマ）、複数成分の関係と帯の結び付き、
公開履歴と受付監査の分離、比較入力から状態由来の未充足情報を除くこと・通知の規則、P の act 上限、上限（予約・精算・課金不明・停止・再開）、
承認ゲート、呼び出しの記録の分離、保存・復元。部品の確認であり、実 LLM の性能・利用者役の忠実度・合意形成支援の有効性は検証しない。
"""
import copy
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

from plaza_backend.consensus_pub import llm_io as IO
from plaza_backend.consensus_pub.boundary import (build_public_context, canon, make_utterance_event, publicize_p_output,
                                                  sanitize_public_op, system_event)
from plaza_backend.consensus_pub.prompts import I_EXAMPLES, PROMPTS
from plaza_backend.consensus_pub.roles import (LLMGenerator, LLMInterpreter, LLMPersona, LLMRoleAdapter, NumericGenerator,
                                               RuleInterpreter, _validate_interpreter_ops, validate_g_llm_output, validate_i_llm_output,
                                               validate_p_llm_output)
from plaza_backend.consensus_pub.session_pub import NOTICE_MAX, PublicSession, notice_for
from plaza_backend.consensus_pub.store_pub import PublicPreferenceStore, item_key, relation_key
from tests.test_spatial_step2_pub import CANARY, FAST, codes, dist_wish, scene_public, session, utter

B1 = {"kind": "object", "id": "bench#1"}
B2 = {"kind": "object", "id": "bench#2"}
T1 = {"kind": "object", "id": "T1"}
T2 = {"kind": "object", "id": "T2"}


def comp(subject, ref, lo, hi):
    return {"rel": {"type": "distance", "subject": subject, "reference": ref},
            "bands": {"distance_m": {"lo": lo, "hi": hi, "unit": "m", "source": "stated"}}}


def wish(*comps, intent=None):
    pl = {"components": list(comps)}
    if intent:
        pl["intent"] = intent
    return {"op": "add_wish", "payload": pl}


class ScriptedI:
    """決めた操作列を返す解釈器（規則・LLM の誤りを模す）。"""
    name, version = "scripted", "scripted"

    def __init__(self, outs):
        self.outs = list(outs)

    def interpret(self, i_input):
        return copy.deepcopy(self.outs.pop(0))


def fake_adapter(role, responses, validator, budget=None, call_log=None, max_attempts=2):
    """responses: 文字列（応答文）か TransportError の列。"""
    seq = list(responses)

    def responder(req, n):
        r = seq.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    t = IO.FakeChatTransport(responder)
    return LLMRoleAdapter(role, t, PROMPTS[role], {"model": "gpt-6.2-sol", "max_completion_tokens": 1000}, validator,
                          budget=budget, call_log=call_log, max_attempts=max_attempts), t


class OpSchemaTest(unittest.TestCase):
    def setUp(self):
        self.ctx = build_public_context(scene_public())
        self.ctx["proposal_ids"] = ["P001"]

    def bad(self, op, issue):
        c, iss = sanitize_public_op(op, "A", "u1", self.ctx)
        self.assertIsNone(c, iss)
        self.assertIn(issue, [i.get("issue") for i in iss], iss)

    def test_missing_required_ref_member_count_and_unsupported_type(self):
        self.bad({"op": "add_wish", "payload": {"components": [{"rel": {"type": "distance", "subject": B1},
                                                                "bands": {"distance_m": {"hi": 2, "unit": "m", "source": "stated"}}}]}},
                 "missing_required_ref")
        three = [B1, B2, {"kind": "slot", "id": "A:s1", "type": "bench"}]
        self.bad({"op": "add_wish", "payload": {"components": [{"rel": {"type": "facing_pair", "members": three}, "bands": {
            "offset_ab_deg": {"center": 0, "halfwidth": 15, "period": 360, "unit": "deg", "source": "system_criterion"}}}]}},
                 "bad_member_count")
        self.bad({"op": "add_wish", "payload": {"components": [{"rel": {"type": "point_symmetric", "members": [B1, B2],
                                                                        "center": {"x": 1, "z": 1}},
                                                                "bands": {"pos_residual_m": {"hi": 0.3, "unit": "m", "source": "stated"}}}]}},
                 "relation_not_supported_in_public_path")
        self.bad({"op": "add_wish", "payload": {"components": [{"rel": {"type": "orientation", "subject": B1, "reference": T1},
                                                                "bands": {"yaw_deg": {"center": 0, "halfwidth": 20, "period": 360,
                                                                                      "unit": "deg", "source": "stated"}}}]}},
                 "ref_not_used_by_type")
        self.bad({"op": "add_wish", "payload": {"components": [{"rel": {"type": "distance", "subject": T1, "reference": B1},
                                                                "bands": {"distance_m": {"hi": 2, "unit": "m", "source": "stated"}}}]}},
                 "ref_kind_not_allowed")
        self.bad({"op": "add_wish", "payload": {"components": [{"rel": {"type": "coord", "subject": B1},
                                                                "bands": {"x_m": {"lo": 1, "hi": 2, "unit": "m", "source": "stated"}}}]}},
                 "axis_must_be_x_or_z")

    def test_bands_units_and_values(self):
        self.bad(wish({"rel": {"type": "distance", "subject": B1, "reference": T1},
                       "bands": {"distance_m": {"lo": 3, "hi": 2, "unit": "m", "source": "stated"}}}), "lo_greater_than_hi")
        self.bad(wish({"rel": {"type": "distance", "subject": B1, "reference": T1},
                       "bands": {"distance_m": {"lo": 2, "hi": 3, "unit": "deg", "source": "stated"}}}), "unit_mismatch")
        self.bad(wish({"rel": {"type": "distance", "subject": B1, "reference": T1},
                       "bands": {"distance_m": {"lo": -1, "hi": 3, "unit": "m", "source": "stated"}}}), "negative_value_for_nonnegative_quantity")
        self.bad(wish({"rel": {"type": "direction", "subject": B1, "reference": T1},
                       "bands": {"bearing_deg": {"lo": 350, "hi": 10, "unit": "deg", "source": "stated"}}}),
                 "angle_band_must_use_center_halfwidth_period")
        self.bad(wish({"rel": {"type": "direction", "subject": B1, "reference": T1},
                       "bands": {"bearing_deg": {"center": 0, "halfwidth": 200, "period": 360, "unit": "deg", "source": "stated"}}}),
                 "halfwidth_out_of_range")
        self.bad(wish({"rel": {"type": "distance", "subject": B1, "reference": T1},
                       "bands": {"distance_m": {"lo": None, "hi": None, "unit": "m", "source": "stated"}}}), "band_without_lo_or_hi")
        self.bad(wish({"rel": {"type": "distance", "subject": B1, "reference": T1},
                       "bands": {"distance_m": {"hi": 1e6, "unit": "m", "source": "stated"}}}), "value_out_of_range")
        self.bad({"op": "add_wish", "payload": {"components": []}}, "missing")

    def test_record_ids_kind_and_owner(self):
        self.bad({"op": "withdraw_wish", "wish_id": "B:w001"}, "record_not_owned_by_speaker")
        self.bad({"op": "withdraw_wish"}, "missing_record_id")
        self.bad({"op": "withdraw_hard_limit", "limit_id": "A:w001"}, "record_id_kind_mismatch")
        self.bad({"op": "change_wish", "wish_id": "A:w001", "payload": {"changes": {"scope": {"status": "unknown"}}}}, "no_supported_change")
        self.bad({}, "op_kind_not_allowed_for_persons")

    def test_interpreter_ops_mixed_invalid_is_fatal_and_records_checked(self):
        ev = {"speaker": "A", "utterance_id": "u1"}
        good = dist_wish(B1, 2, 3)
        out, iss, fatal = _validate_interpreter_ops([good, "x", {}], ev, self.ctx, with_fatal=True)
        self.assertTrue(fatal)
        recs = {"wishes": [{"wish_id": "A:w001", "owner": "A", "components": [comp(B1, T1, 2, 3)]}], "hard_limits": [], "accept_conds": []}
        ch = {"op": "change_wish", "wish_id": "A:w001",
              "payload": {"changes": {"bands": {"3": {"distance_m": {"lo": 1, "hi": 2, "unit": "m", "source": "stated"}}}}}}
        out, iss, fatal = _validate_interpreter_ops([ch], ev, self.ctx, records=recs, with_fatal=True)
        self.assertTrue(fatal)
        self.assertIn("component_index_out_of_range", [i["issue"] for i in iss])
        out, iss, fatal = _validate_interpreter_ops([{"op": "withdraw_wish", "wish_id": "A:w002"}], ev, self.ctx, records=recs, with_fatal=True)
        self.assertIn("record_not_found_among_speaker_active_records", [i["issue"] for i in iss])
        out, iss, fatal = _validate_interpreter_ops([dict(good, extra_field=1)], ev, self.ctx, with_fatal=True)
        self.assertFalse(fatal)          # 未知の欄だけでは形式不正にしない（確定した情報を捨てない）
        self.assertEqual(len(out), 1)

    def test_prompt_examples_pass_the_validator(self):
        s = session(n_bench=2)
        s.handle(system_event("propose", "p"))      # P001
        s.handle(system_event("close_round", "c"))
        s.handle(system_event("propose", "p2"))     # P002
        i_input = s.build_i_input({"kind": "utterance", "event_id": "A-x", "utterance_id": "A-x", "speaker": "A", "text": "x",
                                   "boundary_version": "x"})
        n = 0
        for line in I_EXAMPLES.split("\n"):
            m = re.search(r"→ (\{.*\})$", line)
            if not m:
                continue
            obj = json.loads(m.group(1).replace("<話者>", "A"))
            ok, why = validate_i_llm_output(obj, i_input)
            self.assertTrue(ok, (line[:40], why))
            n += 1
        self.assertEqual(n, 4)


class AtomicApplyTest(unittest.TestCase):
    def test_mixed_valid_invalid_ops_apply_nothing(self):
        s = session(interp=ScriptedI([{"status": "ok", "ops": [dist_wish(B1, 2, 3), {"op": "add_wish"}]}]))
        before = canon(s.store.snapshot())
        e = utter(s, "A", "A1", "x")
        self.assertEqual(e["interpretation"]["outcome"], "ops_invalid")
        self.assertEqual(canon(s.store.snapshot()), before)

    def test_state_apply_failure_rolls_back_earlier_ops(self):
        class OverlapG:
            name, input_kind = "overlap", "G"

            def generate(self, g_input):
                return {"status": "proposed", "layout": [{"id": o["id"], "x": 10.0, "z": 5.0, "yaw_deg": 0.0} for o in g_input["base_layout"]]}
        out = {"status": "ok", "ops": [dist_wish(B1, 2, 3), {"op": "reaction", "payload": {"response": "accept", "proposal_id": "P001"}}]}
        s = session(interp=ScriptedI([out]), gen=OverlapG())
        s.handle(system_event("propose", "p"))       # geometry_violation（配置なし）→ accept は nothing_to_accept
        before = canon(s.store.snapshot())
        e = utter(s, "A", "A1", "x")
        self.assertEqual(e["interpretation"]["outcome"], "state_apply_failed")
        self.assertEqual(e["transactions"][-1]["status"], "rolled_back")
        self.assertTrue(all(r.get("rolled_back") for r in e["results"]))
        self.assertEqual(canon(s.store.snapshot()), before)
        self.assertEqual(len(s.store.wishes), 0)

    def test_out_of_range_change_index_is_rejected_not_raised(self):
        st = PublicPreferenceStore(session().scene, ["A", "B"])
        r = st.apply(dict(dist_wish(B1, 2, 3), actor="A"))
        self.assertEqual(r["status"], "applied")
        ch = {"op": "change_wish", "actor": "A", "wish_id": "A:w001",
              "payload": {"changes": {"bands": {"5": {"distance_m": {"lo": 1, "hi": 2, "unit": "m", "source": "stated"}}}}}}
        self.assertEqual(st.apply(ch)["code"], "bad_component_index")
        ch["payload"]["changes"]["bands"] = {"0": {"bearing_deg": {"center": 0, "halfwidth": 20, "period": 360, "unit": "deg", "source": "stated"}}}
        self.assertEqual(st.apply(ch)["code"], "bad_quantity")

    def test_unexpected_store_exception_is_contained_and_rolled_back(self):
        s = session(interp=ScriptedI([{"status": "ok", "ops": [dist_wish(B1, 2, 3), dist_wish(B2, 2, 3, ref="T2")]}]))
        orig = PublicPreferenceStore._add_v2
        calls = {"n": 0}

        def boom(self, op):
            calls["n"] += 1
            if calls["n"] == 2:
                raise ZeroDivisionError("injected")
            return orig(self, op)
        PublicPreferenceStore._add_v2 = boom
        try:
            e = utter(s, "A", "A1", "x")
        finally:
            PublicPreferenceStore._add_v2 = orig
        self.assertEqual(e["interpretation"]["outcome"], "state_apply_failed")
        self.assertIn("internal_error", codes(e))
        self.assertEqual(len(s.store.wishes), 0)

    def test_explicit_choice_is_a_separate_transaction(self):
        s = session(interp=ScriptedI([{"status": "ok", "ops": [{"op": "add_wish"}]}]))
        s.handle(system_event("propose", "p"))
        e = s.handle(make_utterance_event("A", "A1", s.ctx, text="x", reaction_choice="hold"))
        self.assertEqual(e["interpretation"]["outcome"], "ops_invalid")
        self.assertEqual(s.store.reactions[-1]["response"], "hold")


class LLMInterpreterTest(unittest.TestCase):
    def i_session(self, responses):
        ad, t = fake_adapter("I", responses, validate_i_llm_output)
        return session(interp=LLMInterpreter(ad)), t

    def test_partial_is_applied_and_recorded(self):
        out = {"status": "partial", "ops": [dist_wish(B1, 2, 3)], "clarification": None, "unsupported": "並びを不規則に"}
        s, t = self.i_session([json.dumps(out)])
        e = utter(s, "A", "A1", "ベンチ1は木1から2〜3m、並びは不規則に")
        it = e["interpretation"]
        self.assertEqual(it["outcome"], "partial")
        self.assertEqual(it["applied_ops"], ["add_wish", "record_unsupported"])
        self.assertEqual(it["not_applied_meaning"], "並びを不規則に")
        self.assertEqual(len(s.store.wishes), 1)
        self.assertEqual(s.store.unsupported[-1]["needed"], "partial understanding: not applied")

    def test_semantic_outcomes_are_not_retried(self):
        for out in ({"status": "unsupported", "ops": [], "clarification": None, "unsupported": "意味"},
                    {"status": "clarification", "ops": [], "clarification": "どれ？", "unsupported": None}):
            s, t = self.i_session([json.dumps(out), json.dumps(out)])
            e = utter(s, "A", "A1", "x")
            self.assertEqual(e["interpretation"]["outcome"], out["status"])
            self.assertEqual(len(t.sent), 1)

    def test_transport_json_schema_share_two_attempts(self):
        ok = json.dumps({"status": "ok", "ops": [dist_wish(B1, 2, 3)], "clarification": None, "unsupported": None})
        s, t = self.i_session([IO.TransportError("timeout", "t", billing_unknown=True), ok])
        e = utter(s, "A", "A1", "x")
        self.assertEqual(e["interpretation"]["outcome"], "ok")
        self.assertEqual(len(t.sent), 2)
        s, t = self.i_session([IO.TransportError("timeout", "t", billing_unknown=True), "not json"])
        e = utter(s, "A", "A1", "x")
        self.assertEqual((e["interpretation"]["outcome"], e["interpretation"]["failure_kind"]), ("technical_failure", "format_invalid"))
        s, t = self.i_session([IO.TransportError("http_5xx", "x", billing_unknown=True)] * 2)
        e = utter(s, "A", "A1", "x")
        self.assertEqual(e["interpretation"]["failure_kind"], "transport")
        bad_ops = json.dumps({"status": "ok", "ops": [{"op": "add_wish", "payload": {"components": [{"rel": {"type": "distance", "subject": B1},
                                                                                                      "bands": {}}]}}]})
        s, t = self.i_session([bad_ops, bad_ops])
        e = utter(s, "A", "A1", "x")
        self.assertEqual(e["interpretation"]["failure_kind"], "format_invalid")
        self.assertEqual(len(t.sent), 2)
        self.assertEqual(len(s.store.wishes), 0)
        s, t = self.i_session([json.dumps({"ops": []})] * 2)          # status の無い出力（v1.0 の形）はスキーマ違反
        self.assertEqual(utter(s, "A", "A1", "x")["interpretation"]["outcome"], "technical_failure")


class MultiComponentTest(unittest.TestCase):
    def store(self):
        return PublicPreferenceStore(session().scene, ["A", "B"])

    def test_reorder_is_restatement_and_band_swap_is_not(self):
        st = self.store()
        st.apply(dict(wish(comp(B1, T1, 2, 3), comp(B2, T2, 4, 5)), actor="A"))
        r = st.apply(dict(wish(comp(B2, T2, 4, 5), comp(B1, T1, 2, 3)), actor="A"))
        self.assertEqual(r["classification"], "restated")
        r = st.apply(dict(wish(comp(B1, T1, 4, 5), comp(B2, T2, 2, 3)), actor="A"))
        self.assertEqual(r["classification"], "unclear")       # v2 は帯の集合が同じなので言い直しと誤判定した
        self.assertEqual(len(st.wishes), 1)
        self.assertNotEqual(item_key([comp(B1, T1, 2, 3), comp(B2, T2, 4, 5)]), item_key([comp(B1, T1, 4, 5), comp(B2, T2, 2, 3)]))
        self.assertEqual(relation_key([comp(B1, T1, 2, 3), comp(B2, T2, 4, 5)]), relation_key([comp(B2, T2, 9, 9), comp(B1, T1, 1, 1)]))

    def test_explicit_change_maps_by_relation_not_order(self):
        st = self.store()
        st.apply(dict(wish(comp(B1, T1, 2, 3), comp(B2, T2, 4, 5)), actor="A"))
        r = st.apply(dict(wish(comp(B2, T2, 6, 7), comp(B1, T1, 2, 3), intent="change"), actor="A"))
        self.assertEqual(r["classification"], "explicit_change")
        bands = {c["rel"]["subject"]["id"]: c["bands"]["distance_m"]["lo"] for c in st.wishes["A:w001"]["components"]}
        self.assertEqual(bands, {"bench#1": 2, "bench#2": 6})

    def test_slot_components_reorder_and_owners_are_separate(self):
        st = self.store()
        s1, s2 = {"kind": "slot", "id": "A:u1:s1", "type": "bench"}, {"kind": "slot", "id": "A:u1:s2", "type": "bench"}
        t1, t2 = {"kind": "slot", "id": "A:u2:s1", "type": "bench"}, {"kind": "slot", "id": "A:u2:s2", "type": "bench"}
        st.apply(dict(wish(comp(s1, T1, 2, 3), comp(s2, T2, 4, 5)), actor="A"))
        r = st.apply(dict(wish(comp(t1, T2, 4, 5), comp(t2, T1, 2, 3)), actor="A"))
        self.assertEqual(r["classification"], "restated")
        b1 = {"kind": "slot", "id": "B:u3:s1", "type": "bench"}
        b2 = {"kind": "slot", "id": "B:u3:s2", "type": "bench"}
        r = st.apply(dict(wish(comp(b1, T1, 2, 3), comp(b2, T2, 4, 5)), actor="B"))
        self.assertEqual(r["classification"], "new")              # 他人の同じ希望とは混同しない
        r = st.apply(dict(wish(comp(B1, T1, 2, 3)), actor="B"))
        self.assertEqual(r["classification"], "new")              # 別の対象（共有 ID とスロット）は別の関係

    def test_duplicate_relation_components_make_change_unclear(self):
        st = self.store()
        st.apply(dict(wish(comp(B1, T1, 2, 3), comp(B1, T1, 5, 6)), actor="A"))
        r = st.apply(dict(wish(comp(B1, T1, 1, 2), comp(B1, T1, 7, 8), intent="change"), actor="A"))
        self.assertEqual(r["classification"], "unclear")
        self.assertEqual(st.clarifications[-1]["reason"], "change_component_ambiguous")


class PublicHistoryTest(unittest.TestCase):
    def test_resend_conflict_post_end_are_not_published(self):
        s = session()
        ev = make_utterance_event("A", "A1", s.ctx, text="ベンチ1は木1から2〜3mにしたい")
        s.handle(ev)
        s.handle(ev)                                                                   # 通信の再送
        s.handle(make_utterance_event("A", "A1", s.ctx, text="別の内容"))                # 同じ ID の内容違い
        s.handle(make_utterance_event("A", "A2", s.ctx, text="ベンチ1は木1から2〜3mにしたい"))   # 人が同じことを言い直した（新しい発話）
        s.handle(make_utterance_event("B", "B1", s.ctx, text="ふむふむ"))                 # 解釈できない発話も公開された会話
        s.handle({"kind": "utterance", "text": CANARY})
        s.handle(system_event("inject_failure", "f"))
        s.handle(system_event("propose", "p"))
        s.handle(make_utterance_event("A", "A3", s.ctx, text="終了後"))
        hist = s.public_history()
        self.assertEqual([h.get("event_id") for h in hist if "speaker" in h], ["A1", "A2", "B1"])
        self.assertEqual(sum(1 for h in hist if h.get("text") == "別の内容"), 0)
        self.assertEqual(canon(hist).count(CANARY), 0)
        aud = {a["event_id"]: a for a in s.receipt_audit() if a["event_id"]}
        self.assertFalse(aud["A3"]["published"])
        self.assertEqual(sum(1 for a in s.receipt_audit() if not a["published"]), 4)
        self.assertEqual(s.events[4]["interpretation"]["outcome"], "no_match")


class ComparisonInputTest(unittest.TestCase):
    def test_no_state_derived_unmet_lists_in_fh_or_p_inputs(self):
        s = session()
        utter(s, "A", "A1", "ベンチ1は木1から2〜3mにしたい")
        utter(s, "B", "B1", "ベンチ1を木1から5m以上離したい")
        s.handle(system_event("propose", "p"))
        self.assertTrue(s.current.get("per_person"))         # 監査用の表は支援側の記録に残る
        view = s.public_view_for_persons()
        fh = {"proposals": s.public_proposals(), "history": s.public_history()}
        for obj in (view, fh):
            txt = canon(obj)
            for key in ("unmet", "per_person", "wishes_satisfied", "ask"):
                self.assertNotIn(key, txt)
        self.assertEqual(view["current_proposal"]["has_layout"], True)
        self.assertNotIn("notice", view["current_proposal"])

    def test_notice_rule_same_for_both_conditions(self):
        rg = {"proposal_id": "P001", "status": "confirmed_contradiction", "layout": None,
              "ask": {"to": ["A", "B"], "what": "これらの『絶対』の条件は同時には満たせません。"}}
        fh = {"proposal_id": "P001", "status": "declined_by_generator", "layout": None, "reason_claimed": "あ" * 300}
        with_layout = {"proposal_id": "P002", "status": "proposed", "layout": [{"id": "bench#1"}], "reason_with_layout": "理由"}
        t, tr = notice_for(rg)
        self.assertTrue(t.startswith("（A・Bさんへ）"))
        t, tr = notice_for(fh)
        self.assertEqual(len(t), NOTICE_MAX)
        self.assertEqual(tr["original_chars"], 300)
        self.assertEqual(notice_for(with_layout), (None, None))

    def test_fh_reason_with_layout_is_not_shown(self):
        out = {"status": "proposed", "layout": [{"id": "bench#1", "x": 4, "z": 2, "yaw_deg": 0}, {"id": "bench#2", "x": 12, "z": 2, "yaw_deg": 0}],
               "reason": CANARY}
        ad, t = fake_adapter("G_full_history", [json.dumps(out)], validate_g_llm_output)
        s = session(gen=LLMGenerator(ad), interp=None)
        s.interp = None
        utter(s, "A", "A1", "ベンチ1は木1から2〜3m")
        s.handle(system_event("propose", "p"))
        self.assertEqual(s.current["status"], "proposed")
        self.assertEqual(s.current.get("reason_with_layout"), None)    # session は既知の項目だけを案に写す
        self.assertEqual(canon(s.public_view_for_persons()).count(CANARY), 0)
        self.assertEqual(s.events[0]["interpretation"]["outcome"], "not_interpreted_in_condition")
        self.assertEqual(len(s.public_history()), 2)


class PersonaActCapTest(unittest.TestCase):
    def test_over_cap_acts_are_dropped_and_audited(self):
        ctx = build_public_context(scene_public())
        ctx["proposal_ids"], ctx["current_proposal_id"] = ["P001"], "P001"
        acts = [{"text": f"発言{k}"} for k in range(4)] + [{"text": "これでいい", "reaction": "accept", "proposal_id": "P001"}]
        evs, aud = publicize_p_output({"acts": acts}, "A", [f"A-{k}" for k in range(5)], ctx, act_cap=3)
        self.assertEqual(len(evs), 3)
        self.assertEqual(len(aud["over_cap"]), 2)
        self.assertEqual(aud["dropped_reactions"], [{"act": 4, "reaction": "accept"}])

    def test_llm_persona_failure_is_distinct_from_silence(self):
        ad, t = fake_adapter("P", ["not json", "not json"], validate_p_llm_output)
        p = LLMPersona("A", ad)
        p_input = {"role": "P", "contract": "x", "person_id": "A", "private": {"note": CANARY}, "public": {"phase": "input"}}
        self.assertEqual(p.respond(p_input), {"acts": []})
        self.assertEqual(p.last_status, "technical_failure")
        ad, t = fake_adapter("P", [json.dumps({"acts": [], "private_note": "様子を見る"})], validate_p_llm_output)
        p = LLMPersona("A", ad)
        p.respond(p_input)
        self.assertEqual(p.last_status, "no_utterance")


class BudgetAndLogTest(unittest.TestCase):
    CAPS = {"approved_usd": 0.05, "max_attempts": 5, "max_output_tokens": 4000, "per_call_output_cap": 1000,
            "prices": {"gpt-6.2-sol": {"input": 2.0, "output": 10.0}}}

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.d = Path(self.td.name)

    def tearDown(self):
        self.td.cleanup()

    def test_reserve_settle_hold_and_stops(self):
        g = IO.BudgetGuard(self.d / "b.json", dict(self.CAPS, approved_usd=0.03))
        rid, w = g.reserve("gpt-6.2-sol", 1000, 1000)
        self.assertAlmostEqual(w, 0.012)
        g.settle(rid, {"prompt_tokens": 800, "completion_tokens": 100})
        self.assertAlmostEqual(g.st["spent_usd"], 0.0026)
        rid, w = g.reserve("gpt-6.2-sol", 1000, 1000)
        g.settle(rid, None, billing_unknown=True)             # 課金不明は予約額を留保
        self.assertAlmostEqual(g.st["held_usd"], 0.012)
        rid, w = g.reserve("gpt-6.2-sol", 1000, 1000)
        g.settle(rid, None, sent=False)                       # 送らなかった試行は数えない
        self.assertEqual(g.st["attempts"], 2)
        g.reserve("gpt-6.2-sol", 1000, 1000)                  # 未精算の予約も上限に入る
        with self.assertRaises(IO.BudgetStop) as cm:
            g.reserve("gpt-6.2-sol", 1000, 1000)
        self.assertEqual(cm.exception.reason, "usd_cap")
        with self.assertRaises(IO.BudgetStop):
            g.reserve("gpt-6.2-sol", 10, 10)                   # 一度止まったら再開でも止まったまま

    def test_attempt_and_output_caps_and_resume(self):
        caps = dict(self.CAPS, approved_usd=10.0, max_attempts=2)
        g = IO.BudgetGuard(self.d / "b.json", caps)
        for _ in range(2):
            rid, _ = g.reserve("gpt-6.2-sol", 100, 500)
            g.settle(rid, {"prompt_tokens": 100, "completion_tokens": 500})
        g2 = IO.BudgetGuard(self.d / "b.json", caps)              # 再開: 数え直さない
        self.assertEqual(g2.st["attempts"], 2)
        with self.assertRaises(IO.BudgetStop) as cm:
            g2.reserve("gpt-6.2-sol", 100, 500)
        self.assertEqual(cm.exception.reason, "attempt_cap")
        with self.assertRaises(IO.CapsChanged):
            IO.BudgetGuard(self.d / "b.json", dict(caps, max_attempts=99))      # 再開で上限を増やせない
        g3 = IO.BudgetGuard(self.d / "c.json", dict(caps, max_attempts=10, max_output_tokens=900))
        rid, _ = g3.reserve("gpt-6.2-sol", 100, 500)
        with self.assertRaises(IO.BudgetStop) as cm:
            g3.reserve("gpt-6.2-sol", 100, 500)
        self.assertEqual(cm.exception.reason, "output_token_cap")

    def test_ledger_absolute_cap(self):
        caps = dict(self.CAPS, approved_usd=10.0, absolute_cap_usd=60.0)
        g = IO.BudgetGuard(self.d / "b.json", caps, ledger_totals_fn=lambda: {"cost_usd": 59.995})
        with self.assertRaises(IO.BudgetStop) as cm:
            g.reserve("gpt-6.2-sol", 1000, 1000)
        self.assertEqual(cm.exception.reason, "ledger_absolute_cap")

    def test_adapter_logs_split_by_side_and_budget_stop_not_sent(self):
        log = IO.CallLog(self.d / "support.jsonl", self.d / "pe.jsonl")
        g = IO.BudgetGuard(self.d / "b.json", dict(self.CAPS, approved_usd=1.0))
        ad, t = fake_adapter("P", [json.dumps({"acts": [], "private_note": CANARY})], validate_p_llm_output, budget=g, call_log=log)
        ad.call({"role": "P", "contract": "x", "person_id": "A", "private": {"n": CANARY}, "public": {"phase": "input"}})
        self.assertFalse((self.d / "support.jsonl").exists() and (self.d / "support.jsonl").read_text())
        self.assertIn(CANARY, (self.d / "pe.jsonl").read_text())
        rec = json.loads((self.d / "pe.jsonl").read_text().splitlines()[0])
        for k in ("request", "response_text", "usage", "request_id", "budget", "validation", "latency_ms", "est_input_tokens"):
            self.assertIn(k, rec)
        ok = json.dumps({"status": "no_op", "ops": [], "clarification": None, "unsupported": None})
        g2 = IO.BudgetGuard(self.d / "b2.json", dict(self.CAPS, approved_usd=0.001))
        ad, t = fake_adapter("I", [ok], validate_i_llm_output, budget=g2, call_log=log)
        s = session(interp=LLMInterpreter(ad))
        with self.assertRaises(IO.BudgetStop):
            utter(s, "A", "A1", "x")
        self.assertEqual(len(t.sent), 0)
        self.assertEqual(s.end["end_status"], "stopped_budget")          # 技術失敗ではなく上限での停止
        self.assertEqual(s.events[-1]["results"][-1]["code"], "budget_stop")
        self.assertEqual(codes(utter(s, "A", "A2", "y")), ["session_ended"])
        last = json.loads((self.d / "support.jsonl").read_text().splitlines()[-1])
        self.assertEqual((last["status"], last["stop_reason"]), ("not_sent", "usd_cap"))
        with self.assertRaises(ValueError):
            log.write({"role": "I", "headers": {"Authorization": "x"}})
        with self.assertRaises(ValueError):
            log.write({"role": "I", "note": "Bearer abc"})


class ApprovalGateTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.d = Path(self.td.name)
        self.env = {k: os.environ.get(k) for k in ("PLAZA_STEP2_REAL_API",)}

    def tearDown(self):
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.td.cleanup()

    def approval(self, **kw):
        a = {"approved_usd": 1.0, "approved_by": "test", "approved_at": "2026-12-07", "quote": "test", "run_id_prefix": "s2v21-A-",
             "design_sha256": "abc", "ledger_at_approval_usd": 1.0, "max_attempts": 10, "max_output_tokens_total": 10000, "model": "m"}
        a.update(kw)
        p = self.d / "approval.json"
        p.write_text(json.dumps(a), encoding="utf-8")
        return p

    def test_refuses_without_a_complete_approval_and_run_permission(self):
        with self.assertRaises(IO.NotApproved):
            IO.ApprovalGatedChatTransport(self.d / "missing.json", "s2v21-A-1", "abc")
        with self.assertRaises(IO.NotApproved):
            IO.ApprovalGatedChatTransport(self.approval(approved_usd=None), "s2v21-A-1", "abc", http_fn=lambda *a: {})
        with self.assertRaises(IO.NotApproved):            # 実行の許可（環境変数）が無い
            IO.ApprovalGatedChatTransport(self.approval(), "s2v21-A-1", "abc", http_fn=lambda *a: {})
        os.environ["PLAZA_STEP2_REAL_API"] = "s2v21-A-1"
        with self.assertRaises(IO.NotApproved):            # 設計のハッシュが違う
            IO.ApprovalGatedChatTransport(self.approval(), "s2v21-A-1", "zzz", http_fn=lambda *a: {})
        with self.assertRaises(IO.NotApproved):            # 既定の http_transport は PLAZA_API_DISABLED=1 で作れない
            IO.ApprovalGatedChatTransport(self.approval(), "s2v21-A-1", "abc")

    def test_send_maps_errors_without_network(self):
        from plaza_backend.llm_client import APIError
        os.environ["PLAZA_STEP2_REAL_API"] = "s2v21-A-1"
        seen = {}

        def http_5xx(url, headers, payload, timeout):
            seen["auth"] = "Authorization" in headers
            raise APIError("http_error", "HTTP 503", status=503)
        old = os.environ.get("OPENAI_API_KEY")
        os.environ["OPENAI_API_KEY"] = "test-not-a-key"
        try:
            t = IO.ApprovalGatedChatTransport(self.approval(), "s2v21-A-1", "abc", http_fn=http_5xx)
            with self.assertRaises(IO.TransportError) as cm:
                t.send({"model": "m", "messages": []})
            self.assertTrue(cm.exception.billing_unknown)
            self.assertTrue(seen["auth"])
            t2 = IO.ApprovalGatedChatTransport(self.approval(), "s2v21-A-1", "abc", http_fn=lambda *a: {
                "id": "req1", "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 3}})
            r = t2.send({"model": "m", "messages": []})
            self.assertEqual((r["request_id"], r["text"]), ("req1", "{}"))
            self.assertNotIn("Authorization", canon(r))
        finally:
            if old is None:
                os.environ.pop("OPENAI_API_KEY", None)
            else:
                os.environ["OPENAI_API_KEY"] = old


class SaveRestoreTest(unittest.TestCase):
    def test_disk_round_trip_with_v21_fields(self):
        s = session()
        ev = make_utterance_event("A", "A1", s.ctx, text="ベンチ1は木1から2〜3mにしたい")
        s.handle(ev)
        s.handle(ev)
        s.handle(system_event("propose", "p"))
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "snap.json"
            p.write_text(json.dumps(s.snapshot(), ensure_ascii=False), encoding="utf-8")
            r = PublicSession.restore(json.loads(p.read_text(encoding="utf-8")), RuleInterpreter(), NumericGenerator())
        self.assertEqual(canon(r.snapshot()), canon(s.snapshot()))
        self.assertEqual(r.public_history(), s.public_history())
        self.assertEqual(r.receipt_audit(), s.receipt_audit())


if __name__ == "__main__":
    unittest.main()


class RealBranchDriverTest(unittest.TestCase):
    """実 API の分岐（run_stage_a_real）を、送信しない偽の http_fn・一時の台帳・一時の承認記録で通す。.env は読まない（headers_fn を渡す）。
    実 API の承認・実行ではない。偽の応答は規則・台本で、LLM の性能ではない。"""

    def setUp(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
        import spatial_step2_pub21 as M
        self.M = M
        if not M.TARGETS_PATH.exists():
            self.skipTest("stage A targets are not saved (run `plan` first)")
        from plaza_backend.config import load_config
        from plaza_backend.llm_client import Ledger
        self.td = tempfile.TemporaryDirectory()
        self.d = Path(self.td.name)
        self.env_old = os.environ.get("PLAZA_STEP2_REAL_API")
        self.ledger = Ledger(self.d / "ledger.jsonl", load_config()["api"])
        self.ledger.append({"run_id": "earlier", "cost_usd": 2.0, "completion_tokens": 0})      # 承認前までの支出（起点）
        self.design = "d" * 64
        self.headers = lambda: {"Content-Type": "application/json"}
        cases = {c["case_id"]: c for c in M.CASES.cases()}
        self.case = cases["d3_partial"]
        self.targets = [t for t in json.loads(M.TARGETS_PATH.read_text(encoding="utf-8"))["A1"]["items"] if t["case_id"] == "d3_partial"][:2]
        self.plan = [("d3_partial", "RG"), ("d3_partial", "FH")]

    def tearDown(self):
        if self.env_old is None:
            os.environ.pop("PLAZA_STEP2_REAL_API", None)
        else:
            os.environ["PLAZA_STEP2_REAL_API"] = self.env_old
        self.td.cleanup()

    def approval(self, **kw):
        a = {"approved_usd": 3.0, "approved_by": "test", "approved_at": "2026-12-07", "quote": "test", "run_id_prefix": "s2v21-A-",
             "design_sha256": self.design, "ledger_at_approval_usd": 2.0, "max_attempts": 300, "max_output_tokens_total": 300000,
             "model": self.M.MODEL_CFG["model"]}
        a.update(kw)
        p = self.d / "approval.json"
        p.write_text(json.dumps(a), encoding="utf-8")
        return p

    def fake_http(self):
        M = self.M
        sp = M.R.build_scene_public(self.case)
        r_i, r_g = M.fake_i_responder(sp), M.fake_fh_responder(sp)
        r_p = {p: M.fake_p_responder(self.case, p) for p in self.case["public"]["persons"]}
        seen = []

        def http(url, headers, payload, timeout):
            seen.append(sorted(headers))
            n = len(seen)
            system, inp = payload["messages"][0]["content"], json.loads(payload["messages"][1]["content"])
            text = (r_i(payload, n) if system == PROMPTS["I"] else r_p[inp["person_id"]](payload, n) if system == PROMPTS["P"]
                    else r_g(payload, n))
            return {"id": f"fakehttp-{n}", "model": payload["model"], "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": IO.estimate_input_tokens(payload), "completion_tokens": 40}}
        return http, seen

    def run_real(self, base, ap, http, resume=False, run_id="s2v21-A-test1"):
        return self.M.run_stage_a_real(base, ap, run_id, self.design, self.ledger, http_fn=http, headers_fn=self.headers,
                                       targets=self.targets, a2_plan=self.plan, resume=resume)

    def test_same_core_with_ledger_records_and_resume_without_raising_caps(self):
        http, seen = self.fake_http()
        ap, base = self.approval(), self.d / "run"
        with self.assertRaises(IO.NotApproved):                      # 実行の許可（環境変数）が無い
            self.run_real(base, ap, http)
        self.assertEqual(len(seen), 0)
        os.environ["PLAZA_STEP2_REAL_API"] = "s2v21-A-test1"
        res = self.run_real(base, ap, http)
        n = len(seen)
        self.assertGreater(n, 0)
        self.assertEqual(res["ledger_records_for_run"], n)           # 試行ごとに共有の台帳へ記録
        self.assertEqual(res["budget"]["attempts"], n)
        self.assertEqual(res["A1"]["n_run"], 2)
        self.assertEqual([s["end"] for s in res["A2"]], ["agreed", "agreed"])
        self.assertEqual(res["budget"]["caps"]["absolute_cap_usd"], 5.0)
        self.assertEqual(res["budget"]["caps"]["ledger_at_approval_usd"], 2.0)
        self.assertTrue(all(h == ["Content-Type"] for h in seen))
        txt = (self.d / "ledger.jsonl").read_text(encoding="utf-8") + "".join(p.read_text(encoding="utf-8") for p in base.rglob("*.jsonl"))
        self.assertNotIn("Authorization", txt)
        self.assertNotIn("Bearer", txt)
        # P の本文・私的メモは支援側の記録へ出ない（送信本文の自動監査も同じ）
        sup = "".join(p.read_text(encoding="utf-8") for p in base.rglob("calls.jsonl") if p.parent.name == "support")
        self.assertNotIn("[private]", sup)
        self.assertTrue(res["payload_audit"]["totals"]["pass"])
        self.assertEqual(res["payload_audit"]["totals"]["support_requests"], n - res["payload_audit"]["totals"]["p_requests"])
        # 再開（同じ承認）: 終えた単位は飛ばし、新しい送信をしない。最初の実行の記録は上書きしない
        env_first = (base / "env.json").read_text(encoding="utf-8")
        res2 = self.run_real(base, ap, http, resume=True)
        self.assertEqual(len(seen), n)
        self.assertTrue(all(s.get("resumed_from_saved") for s in res2["A2"]))
        self.assertEqual((base / "env.json").read_text(encoding="utf-8"), env_first)
        self.assertTrue(list(base.glob("env_resume_*.json")))
        # 上限を変えた承認での再開は拒否（台帳の起点・上限を増やさない）
        with self.assertRaises(IO.CapsChanged):
            self.run_real(base, self.approval(approved_usd=10.0), http, resume=True)
        with self.assertRaises(IO.CapsChanged):
            self.run_real(base, self.approval(ledger_at_approval_usd=0.0), http, resume=True)
        with self.assertRaises(SystemExit):                          # 既存の実行先を再開の指定なしに使わない
            self.run_real(base, ap, http)

    def test_ledger_absolute_cap_stops_before_sending_and_records_not_run(self):
        self.ledger.append({"run_id": "other", "cost_usd": 2.99})    # 承認後の別の支出で台帳が 4.99（絶対上限 5.0）
        http, seen = self.fake_http()
        os.environ["PLAZA_STEP2_REAL_API"] = "s2v21-A-test2"
        res = self.run_real(self.d / "run2", self.approval(), http, run_id="s2v21-A-test2")
        self.assertEqual(len(seen), 0)
        self.assertEqual(res["budget"]["stopped"]["reason"], "ledger_absolute_cap")
        self.assertEqual(res["budget"]["attempts"], 0)
        self.assertEqual(sum(1 for x in res["not_run"] if x["stage"] == "A1"), 2)
        self.assertEqual(sum(1 for x in res["not_run"] if x["stage"] == "A2"), 2)
        self.assertEqual(res["ledger_records_for_run"], 0)


class DesignManifestTest(unittest.TestCase):
    """承認の対象の設計（計画・対象・プロンプト・モデル設定・ソース）が変わったら、実 API の分岐を始めない。"""

    def test_manifest_detects_a_change(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
        import spatial_step2_pub21 as M
        if not (M.PLAN_PATH.exists() and M.TARGETS_PATH.exists()):
            self.skipTest("plan/targets not saved")
        a = M.design_manifest()
        self.assertEqual(canon(a), canon(M.design_manifest()))         # 決定的
        old = M.MODEL_CFG["max_completion_tokens"]
        try:
            M.MODEL_CFG["max_completion_tokens"] = old + 1
            self.assertNotEqual(canon(a), canon(M.design_manifest()))
        finally:
            M.MODEL_CFG["max_completion_tokens"] = old
        old_p = M.PR.PROMPTS["I"]
        try:
            M.PR.PROMPTS["I"] = old_p + " "
            self.assertNotEqual(canon(a), canon(M.design_manifest()))
        finally:
            M.PR.PROMPTS["I"] = old_p


class PayloadAuditTest(unittest.TestCase):
    """送信本文の自動監査が、私的な欄名・P の私的メモの文字列・状態由来のキー・他者の私的条件を実際に数えること（負の対照）。"""

    def test_audit_detects_planted_leaks(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
        import spatial_step2_pub21 as M
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "A2" / "x"
            (d / "support").mkdir(parents=True)
            (d / "user_role_and_evaluator_only").mkdir(parents=True)
            note = "[private] condition=ZQXNOTE leak test"
            p_req = lambda pid, pub: {"messages": [{"role": "system", "content": "p"}, {"role": "user", "content": json.dumps(
                {"person_id": pid, "private": {"conditions_desc": f"{pid} の私的条件ZQX"}, "public": pub}, ensure_ascii=False)}]}
            pe = [{"role": "P", "request": p_req("A", {"h": "B の私的条件ZQX"}), "response_text": json.dumps({"acts": [], "private_note": note})},
                  {"role": "P", "request": p_req("B", {"h": "ok"}), "response_text": "{}"}]
            sup = [{"role": "I", "request": {"messages": [{"role": "system", "content": "i"}, {"role": "user", "content": json.dumps(
                {"event": {"text": note}, "ideal": [1], "current_proposal": {"unmet": []}}, ensure_ascii=False)}]}}]
            (d / "user_role_and_evaluator_only" / "calls.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in pe), encoding="utf-8")
            (d / "support" / "calls.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in sup), encoding="utf-8")
            t = M.payload_audit(Path(td))["totals"]
        self.assertFalse(t["pass"])
        self.assertEqual(t["private_keys_in_support"], 1)
        self.assertEqual(t["state_derived_keys_in_support"], 1)
        self.assertGreaterEqual(t["p_private_note_in_support"], 1)
        self.assertEqual(t["other_person_condition_desc_in_p_public"], 1)
