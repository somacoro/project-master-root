"""pw-dev-v9 担当 M（個別のベンチの移動と、操作間の優先）の単体テスト。API・通信は使わない。

保存済みの R2 の記録（読み取りだけ。r2B の round2 の基準案 P002）と、そこから編集を当てて作る少数の候補を使う。
候補集合の作り直しは round2（3,991 件）だけ行い、保存した集合ハッシュと照合する。
確認項目の閾値は protocol/prereg_v9_move.json（計算の前に保存）と同じ値を move9 の定数から読む。
"""
import inspect
import json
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

import spatial_step2_pw_v9_move as VM  # noqa: E402
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w7 import move7 as M7  # noqa: E402
from plaza_backend.consensus_w7 import select7 as S7  # noqa: E402
from plaza_backend.consensus_w9 import conditions9 as CD9  # noqa: E402
from plaza_backend.consensus_w9 import move9 as M9  # noqa: E402

sys.argv = _ARGV
V7, R = VM.V7, VM.R
TGT = "bench#3"
RUN = VM.RUN9
_CTX = {}


def _ctx():
    """r2B の round2（基準案 P002）の公開の文脈。移動の依頼は v7 の move の規則だけで作り直した状態から読む。"""
    if not _CTX:
        e = R.env()
        rr = V7.dialogue("r2B")["rounds"]["round2"]
        cx = V7.context_at("r2B", 2)
        base_state = SW.State.from_json(cx["props"][rr["base"]]["state"])
        store, _, _, _ = V7.build_state("r2B", 2, V7.RULES_MOVE_ONLY, "rebuild")
        wish = next(M9.wish_from_move_event(m) for m in store.moves_active(rr["base"]) if m.get("usable"))
        _CTX.update(e=e, rr=rr, scene=cx["scene"], ev=cx["ev"], base_state=base_state, store=store, wish=wish, slots={s["id"]: s for s in e["spec"]["slots"]},
                    pms={p: store.person_model(p, "B", rr["base"]) for p in V7.PERSONS}, og=store.op_goals_active(rr["base"]), tie={"tie_rule": e["settings"]["tie_rule"]},
                    new_ids=CA._next_ids(base_state, 2))
    return _CTX


def _mv(slot, oid=TGT):
    s = _ctx()["slots"][slot]
    return {"op": "move_object", "id": oid, "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}


def _add(slot, n=0):
    s = _ctx()["slots"][slot]
    return {"op": "add_object", "type": "bench", "id": _ctx()["new_ids"][n], "slot": s["id"], "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}


def _cand(ops, cid, order=0, st0=None):
    c = _ctx()
    st0 = c["base_state"] if st0 is None else st0
    st, log = SW.apply_edits(c["scene"], st0, ops)
    assert all(l["result"] == "applied" for l in log), log
    f = c["scene"].features(st)
    f.pop("_masks", None)
    return {"cand_id": cid, "order": order, "base_id": "P002", "ops": ops, "n_edits": len(ops), "state": st.to_json(), "physical_key": CA.physical_key(st), "features": f, "change": CG.change_amount(st0, st)}


def _small():
    """少数の候補: X0 変更なし／X1 実行時の案（増設 2 台）／X2 増設＋対象を K_T8 へ／X4 対象だけ K_T8 へ／X5 対象だけ K_T2 へ／X6 南に増設＋対象を K_T2 へ。"""
    if "small" not in _CTX:
        cs = [_cand([], "X0", 0), _cand([_add("K_T25"), _add("VB_R_out_see2_167", 1)], "X1", 1), _cand([_add("K_T6"), _mv("K_T8")], "X2", 2),
              _cand([_mv("K_T8")], "X4", 3), _cand([_mv("K_T2")], "X5", 4), _cand([_add("VB_siteS_120"), _mv("K_T2")], "X6", 5)]
        c = _ctx()
        r7 = S7.score7(c["ev"], cs, c["pms"], c["og"], cs[0], c["tie"], levels=(), moves=(), use_levels=False, use_moves=False)
        _CTX["small"] = (cs, r7)
    return _CTX["small"]


def _rr(opt, wishes=None, priorities=(), r7=None, cs=None):
    c = _ctx()
    cs0, r70 = _small()
    cs, r7 = cs or cs0, r7 or r70
    return M9.rerank9(r7, cs, cs[0], c["scene"], c["ev"], [c["wish"]] if wishes is None else wishes, priorities, opt, {})


def _prio(kind, utterance_id="G4-k02", person="G4", targets=(TGT,)):
    return {"kind": "op_priority", "priority": kind, "person": person, "utterance_id": utterance_id, "base_proposal_id": "P002", "target_ids": list(targets), "acquired_by": "R3（テスト用の人工の記録）"}


class PriorityLexicalTest(unittest.TestCase):
    """操作間の優先を、語の類型で読む規則（R2）。個別の例文専用の分岐はない。"""

    def kinds(self, text):
        return [x["kind"] for x in M9.read_op_priority(text)]

    def test_four_kinds(self):
        self.assertEqual(self.kinds("席を増やすより、そのベンチを芝生の西の縁へ移してほしいです。"), ["prefer_move_over_add"])
        self.assertEqual(self.kinds("ベンチを追加するより、今あるものを動かしてください。"), ["prefer_move_over_add"])
        self.assertEqual(self.kinds("ベンチは増やさず、階段のそばの1台だけを移してほしいです。"), ["no_add"])
        self.assertEqual(self.kinds("席はこれ以上増やさないでください。"), ["no_seat_increase"])
        self.assertEqual(self.kinds("席数は減らさないでほしいです。"), ["no_seat_decrease"])

    def test_not_read(self):
        self.assertEqual(self.kinds("南西の階段そばのベンチを、西側の芝生の縁へ移してほしいです。"), [])        # 移動の依頼だけ
        self.assertEqual(self.kinds("南側に席を増やしてほしいです。"), [])                                      # 増設の希望だけ
        self.assertEqual(self.kinds("ベンチを移すより、席を増やしてほしいです。"), [])                          # 逆向き（移動より増設）は読まない
        self.assertEqual(self.kinds("席を増やしたいです。それより先に、ベンチを移してほしいです。"), [])          # 別の文にまたがる時は読まない
        self.assertEqual(self.kinds(""), [])
        self.assertEqual(self.kinds(None), [])

    def test_records_only_from_op_request_span(self):
        evd = [{"type": "wish", "item": "seats", "span": "席を増やすより、そのベンチを移してほしい"}, {"type": "op_request", "item": "seats", "span": "ベンチは増やさず"}, {"type": "sufficiency", "span": "席数は減らさないで"}]
        recs = M9.op_priority_records("G4", "U1", "P009", evd, [TGT])
        self.assertEqual([r["priority"] for r in recs], ["no_add"])
        r = recs[0]
        self.assertTrue(r["acquired_by"].startswith("R2"))
        self.assertEqual((r["person"], r["utterance_id"], r["base_proposal_id"], r["target_ids"], r["iprime_index"]), ("G4", "U1", "P009", [TGT], 1))
        self.assertEqual(r["valid"], {"scope": "this_turn", "from_proposal": "P009"})
        self.assertIn("評価項目間の重要度（重みは変えない）", r["not_inferred"])
        self.assertEqual(M9.op_priority_records("G4", "U1", "P009", None), [])

    def test_saved_iprime_outputs(self):
        """保存した I′ の出力（r2B）: k05 は依頼の根拠部分から読める。k06 は、根拠部分が「追加するより」を含まずに切り出されていて読めない。k09 は「増設しない」。"""
        got = {}
        for uid in ("G4-k02", "G4-k05", "G4-k06", "G4-k09"):
            out = V7.raw_output("r2B", uid)
            u = next(x for x in V7.dialogue("r2B")["state"]["utterances"] if x["utterance_id"] == uid)
            got[uid] = ([r["priority"] for r in M9.op_priority_records(u["person"], uid, u["base_proposal_id"], out.get("evidence"))], [x["kind"] for x in M9.read_op_priority(u["text"])])
        self.assertEqual(got["G4-k02"], ([], []))
        self.assertEqual(got["G4-k05"], (["prefer_move_over_add"], ["prefer_move_over_add"]))
        self.assertEqual(got["G4-k06"], ([], ["prefer_move_over_add"]))
        self.assertEqual(got["G4-k09"], (["no_add"], ["no_add"]))


class PriorityStatusTest(unittest.TestCase):
    """操作間の優先を、候補が実際に含む編集から判定する（by_candidate_edits）。四つの種類は別々の記録。"""

    def setUp(self):
        self.base = _cand([], "B")
        self.add = _cand([_add("K_T25")], "A")
        self.move = _cand([_mv("K_T8")], "M")
        self.both = _cand([_add("K_T6"), _mv("K_T8")], "AM")
        self.other = _cand([_add("K_T6"), _mv("K_T8", "bench#2")], "AO")      # 追加＋対象でないベンチの移動
        self.rem = _cand([{"op": "remove_object", "id": "bench#1"}], "R")

    def st(self, kind, cand, strict=False, targets=(TGT,)):
        return M9.priority_status(_prio(kind, targets=targets), self.base, cand, strict)

    def test_prefer_move_over_add(self):
        self.assertEqual([self.st("prefer_move_over_add", c)["tier"] for c in (self.base, self.add, self.move, self.both)], ["neither", "add_without_move", "move_without_add", "add_with_move"])
        self.assertEqual([self.st("prefer_move_over_add", c)["met"] for c in (self.base, self.add, self.move, self.both)], [True, False, True, True])
        self.assertEqual([self.st("prefer_move_over_add", c, strict=True)["met"] for c in (self.base, self.add, self.move, self.both)], [True, False, True, False])   # 厳しい読み: 追加を含めば未達

    def test_prefer_needs_named_target(self):
        self.assertFalse(self.st("prefer_move_over_add", self.other)["met"])                 # 名指しの対象を動かしていない追加は未達
        self.assertTrue(self.st("prefer_move_over_add", self.other, targets=())["met"])      # 名指しがなければ、既存のベンチのどれかの移動でよい

    def test_other_three_kinds(self):
        self.assertEqual([self.st("no_add", c)["met"] for c in (self.base, self.add, self.move, self.both, self.rem)], [True, False, True, False, True])
        self.assertEqual([self.st("no_seat_increase", c)["met"] for c in (self.base, self.add, self.move, self.rem)], [True, False, True, True])
        self.assertEqual([self.st("no_seat_decrease", c)["met"] for c in (self.base, self.add, self.move, self.rem)], [True, True, True, False])
        self.assertNotIn("met", M9.priority_status(_prio("unknown_kind"), self.base, self.add))

    def test_edit_class_and_profile(self):
        self.assertEqual([M9.edit_class(c) for c in (self.base, self.add, self.move, self.both, self.rem)], ["現状維持", "増設だけ", "移動だけ", "移動と増設の併用", "その他"])
        pf = M9.edit_profile(self.base, self.both, [TGT])
        self.assertEqual((pf["n_add"], pf["n_move"], pf["target_moved"], pf["seats_delta"]), (1, 1, True, 3))
        self.assertFalse(M9.edit_profile(self.base, self.other, [TGT])["target_moved"])


class MoveChecksTest(unittest.TestCase):
    """確認項目 c1〜c4 は別々の判定。芝生の形だけの変化と、ベンチの移動を分ける。通り道・周回は位置で達成にしない。"""

    def chk(self, cand, wish=None, base=None):
        c = _ctx()
        return M9.move_checks(c["scene"], c["ev"], base or _small()[0][0], cand, wish or c["wish"])

    def test_wish_record(self):
        w = _ctx()["wish"]
        self.assertEqual((w["person"], w["utterance_id"], w["base_proposal_id"], w["target_id"]), ("G4", "G4-k02", "P002", TGT))
        self.assertEqual((w["destination"]["relation"], w["destination"]["side"], w["destination"]["reference_proposal_id"]), ("lawn_edge", "西", "P002"))
        self.assertTrue(w["usable"] and not w["conditional"])
        self.assertEqual(w["acquired_by"]["request"], "R1")
        self.assertEqual(w["acquired_by"]["target_object"], "R2")
        self.assertTrue(w["unsupported"])                                 # 通り道・周回は未対応として残す

    def test_not_moved(self):
        for cid in (0, 1):
            s = self.chk(_small()[0][cid])
            self.assertEqual((s["c1_target_resolved"], s["c2_moved"], s["c3_closer"], s["c4_relation"]), (True, False, False, False))
            self.assertEqual(s["edge_distance_ref_before_m"], s["edge_distance_ref_after_m"])

    def test_closer_but_relation_not_met(self):
        s = self.chk(_small()[0][3])                                       # 対象だけ K_T8（西の並木沿い）へ
        self.assertEqual((s["c2_moved"], s["c3_closer"], s["c4_relation"]), (True, True, False))
        self.assertEqual((s["edge_distance_ref_before_m"], s["edge_distance_ref_after_m"]), (8.556, 4.39))
        self.assertFalse(s["relation_detail"]["within_theta"])
        self.assertEqual(set(s["relation_by_theta"].values()), {False})

    def test_relation_met(self):
        s = self.chk(_small()[0][4])                                       # 対象だけ K_T2 へ（縁から 0.75 m・芝生の外）
        self.assertEqual((s["c2_moved"], s["c3_closer"], s["c4_relation"]), (True, True, True))
        self.assertEqual(s["edge_distance_cand_after_m"], 0.75)
        self.assertEqual(s["relation_detail"], {"within_theta": True, "outside_lawn": True, "nearest_edge_is_side": True, "available": True})
        self.assertEqual(s["relation_by_theta"], {str(M9.EDGE_THETA_M): True, "1.0": True, "2.0": True})

    def test_moving_another_bench_does_not_count(self):
        s = self.chk(_cand([_mv("K_T2", "bench#2")], "O"))                # 対象でないベンチを縁へ動かしても、対象の確認項目は満たさない
        self.assertEqual((s["c2_moved"], s["c3_closer"], s["c4_relation"]), (False, False, False))

    def test_lawn_change_only(self):
        c = _ctx()
        st_mid, _ = SW.apply_edits(c["scene"], c["base_state"], [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "mid"}])
        base = _cand([], "Lb", st0=st_mid)
        grow = _cand([{"op": "set_region_variant", "id": "R_lawn_c", "variant": "large"}], "Lg", st0=st_mid)
        s = self.chk(grow, base=base)
        self.assertEqual((s["c2_moved"], s["c3_closer"], s["c4_relation"]), (False, False, False))
        self.assertTrue(s["closer_by_lawn_change_only"] and s["lawn_changed"])
        self.assertLess(s["edge_distance_cand_after_m"], s["edge_distance_ref_before_m"])

    def test_unresolved_target_is_not_judged(self):
        w = dict(_ctx()["wish"], target_id=None, resolution={"unique": False})
        s = self.chk(_small()[0][4], wish=w)
        self.assertEqual((s["c1_target_resolved"], s["c2_moved"], s["c3_closer"], s["c4_relation"]), (False, None, None, None))

    def test_near_tree_relation(self):
        w = dict(_ctx()["wish"], destination={"relation": "near_tree", "side": "西", "toward": None, "text": "西側の木の近く"})
        s = self.chk(_small()[0][3], wish=w)                               # K_T8 は西の並木沿い
        self.assertEqual((s["c2_moved"], s["c3_closer"], s["c4_relation"]), (True, None, True))
        self.assertFalse(self.chk(_small()[0][0], wish=w)["c4_relation"])

    def test_no_passage_judgement(self):
        s = self.chk(_small()[0][4])
        self.assertEqual(s["unsupported"], ["通り道・周回（位置だけで達成としない）"])
        self.assertFalse([k for k in s if "passage" in k or "loop" in k])


class KeyTest(unittest.TestCase):
    """重複除去とキャッシュの鍵: 名指しされた対象 ID がある時だけ ID を区別する。"""

    def test_identity_key(self):
        a, b = _cand([_mv("K_T8"), _add("K_T6")], "A"), _cand([_mv("K_T6"), _add("K_T8")], "B")
        self.assertEqual(a["physical_key"], b["physical_key"])
        self.assertEqual(M9.identity_key(a["state"]), a["physical_key"])                               # 名指しがなければ旧版の鍵と同じ
        self.assertEqual(M9.identity_key(a["state"]), M9.identity_key(b["state"]))
        self.assertNotEqual(M9.identity_key(a["state"], [TGT]), M9.identity_key(b["state"], [TGT]))
        self.assertEqual(M9.identity_key(a["state"], ["bench#1"]), M9.identity_key(b["state"], ["bench#1"]))   # 動いていない別の ID を名指ししても区別しない

    def test_cache_key(self):
        c = _ctx()
        swapped = SW.State.from_json(M9.clone_with_ids({"state": c["base_state"].to_json(), "ops": []}, {"bench#2": TGT, TGT: "bench#2"})["state"])
        gen = c["e"]["settings"]["gen"]
        k = lambda st, ids: M9.cand_cache_key9(c["e"]["spec"], None, st, gen, "P003", "P002", ids)  # noqa: E731
        self.assertEqual(CA.physical_key(c["base_state"]), CA.physical_key(swapped))
        self.assertEqual(k(c["base_state"], ()), k(swapped, ()))
        self.assertNotEqual(k(c["base_state"], [TGT]), k(swapped, [TGT]))
        self.assertNotEqual(k(c["base_state"], ()), k(c["base_state"], [TGT]))

    def test_id_dependent_value_is_not_read_through_physical_cache(self):
        """物理配置が同じで、対象を除く南の席が違う 2 候補。候補自身の状態から数えると 9 と 6 になる。"""
        c = _ctx()
        a, b = _cand([_mv("K_T2"), _add("VB_siteS_120")], "CA"), _cand([_mv("VB_siteS_120"), _add("K_T2")], "CB")
        base = _cand([], "CB0")
        self.assertEqual(a["physical_key"], b["physical_key"])
        sa, sb = (M9.seat_keep_diagnostics(c["scene"], c["ev"], base, x, TGT) for x in (a, b))
        self.assertEqual((sa["south_seats_other_benches"], sb["south_seats_other_benches"]), ({"base": 6, "cand": 9}, {"base": 6, "cand": 6}))
        self.assertTrue(sa["id_safe"] and sa["south_kept"] and sb["south_kept"])

    def test_generate_named(self):
        c = _ctx()
        gen = c["e"]["settings"]["gen"]
        plain, m0 = M9.generate_named(c["scene"], c["base_state"], "P003_", gen.get("max_edits"), gen.get("budget"), "P002", named_ids=())
        self.assertEqual((len(plain), CA.candidate_set_hash(plain)), (c["rr"]["candidates"]["n"] if "n" in c["rr"]["candidates"] else 3991, c["rr"]["candidates"]["set_hash"]))   # 名指しなし＝旧版の集合
        named, m1 = M9.generate_named(c["scene"], c["base_state"], "P003n_", gen.get("max_edits"), gen.get("budget"), "P002", named_ids=(TGT,))
        self.assertEqual({x["physical_key"] for x in named}, {x["physical_key"] for x in plain})       # 物理配置の集合は同じ
        self.assertEqual(len(named) - len(plain), m1["n_kept_only_by_named_id"])
        self.assertEqual(len({x["identity_key"] for x in named}), len(named))
        self.assertGreater(sum(1 for x in named if M7.moved_to(x, TGT)), sum(1 for x in plain if M7.moved_to(x, TGT)))
        groups = {}
        for x in named:
            mv = M7.moved_to(x, TGT)
            gone = any(o["op"] == "remove_object" and o.get("id") == TGT for o in x["ops"])
            groups.setdefault(x["physical_key"], []).append("removed" if gone else (mv["x"], mv["z"]) if mv else "stay")
        multi = [g for g in groups.values() if len(g) > 1]
        self.assertEqual(sum(len(g) - 1 for g in multi), m1["n_kept_only_by_named_id"])
        self.assertTrue(all(len(set(g)) == len(g) for g in multi))                                     # 物理配置が重なる候補どうしは、対象の位置（そのまま・移動先・撤去）が互いに違う


class Rerank9Test(unittest.TestCase):
    """採点の包み: 効用・F・M・同点規則は score7 のまま。鍵の 2 段目の未達数だけを足す。条件は一つずつ切り替える。"""

    def test_off_reproduces_score7(self):
        cs, r7 = _small()
        r9 = _rr({})
        self.assertEqual([x["cand_id"] for x in r9["rows"]], [x["cand_id"] for x in r7["rows"]])
        self.assertEqual(r9["chosen"], r7["chosen"])
        self.assertEqual(r9["chosen"], "X1")                                # 移動を数えなければ、増設だけの案（実行時と同じ形）
        for x in r9["rows"]:
            self.assertEqual(x["unmet9"], x["op_unmet"])
            y = r7["by_id"][x["cand_id"]]
            self.assertEqual((x["F"], x["M"], x["total"]), (y["F"], y["M"], y["total"]))
            self.assertEqual({p: v["U"] for p, v in x["per_person"].items()}, {p: v["U"] for p, v in y["per_person"].items()})
        self.assertNotIn("unmet9", r7["rows"][0])                           # score7 の結果は書き換えない

    def test_each_check_added_separately(self):
        un = lambda r: {x["cand_id"]: x["unmet9"] for x in r["rows"]}  # noqa: E731
        k1, k2, k3 = _rr({"moved": True}), _rr({"moved": True, "dest": "closer"}), _rr({"moved": True, "dest": "relation"})
        self.assertEqual(un(k1), {"X0": 1, "X1": 1, "X2": 0, "X4": 0, "X5": 0, "X6": 0})
        self.assertEqual(un(k2), un(k1))                                    # この少数の候補では、動かす候補は全て縁に近づく
        self.assertEqual(un(k3), {"X0": 1, "X1": 1, "X2": 1, "X4": 1, "X5": 0, "X6": 0})
        self.assertEqual((k1["chosen"], k3["chosen"]), ("X2", "X6"))
        self.assertEqual(un(_rr({"dest": "relation"})), {"X0": 1, "X1": 1, "X2": 1, "X4": 1, "X5": 0, "X6": 0})   # c4 だけでも、動かない候補は満たさない

    def test_per_wish_and_per_check(self):
        a, b = _rr({"moved": True, "dest": "relation"}), _rr({"moved": True, "dest": "relation", "count": "per_check"})
        self.assertEqual({x["cand_id"]: x["unmet9"] for x in b["rows"]}, {"X0": 2, "X1": 2, "X2": 1, "X4": 1, "X5": 0, "X6": 0})
        self.assertEqual(a["chosen"], b["chosen"])
        for x in a["rows"]:
            self.assertEqual((x["move9"]["unmet_per_wish"], x["move9"]["unmet_per_check"]), (b["by_id"][x["cand_id"]]["move9"]["unmet_per_wish"], b["by_id"][x["cand_id"]]["move9"]["unmet_per_check"]))
        # 希望ごと: 動かない候補どうしは F+M の順。確認項目ごと: 動かして関係を満たさない候補が、動かない候補より上
        self.assertLess(a["rank"]["X1"], a["rank"]["X4"])
        self.assertLess(b["rank"]["X4"], b["rank"]["X1"])

    def test_priority_same_utterance_is_one_unit(self):
        same, other = [_prio("prefer_move_over_add", "G4-k02")], [_prio("prefer_move_over_add", "G4-k99")]
        o = {"moved": True, "priority": "by_candidate_edits"}
        a = _rr(o, priorities=same)
        self.assertEqual(a["by_id"]["X1"]["unmet9"], 1)                     # 同じ発話の「動かす」と「増設より移動」は 1 件
        self.assertEqual(_rr(dict(o, count="per_check"), priorities=same)["by_id"]["X1"]["unmet9"], 2)
        self.assertEqual(_rr(o, priorities=other)["by_id"]["X1"]["unmet9"], 2)   # 別の発話の記録は別に数える
        self.assertEqual(a["by_id"]["X2"]["unmet9"], 0)                     # 追加と対象の移動の併用は未達にしない（主条件）
        s = _rr(dict(o, priority_strict=True), priorities=same)
        self.assertEqual((s["by_id"]["X2"]["unmet9"], s["by_id"]["X4"]["unmet9"], s["chosen"]), (1, 0, "X4"))      # 厳しい読み: 追加を含めば未達
        p = _rr({"priority": "by_candidate_edits"}, priorities=same)        # 優先だけ: 追加だけの案が未達、変更なしは未達でない
        self.assertEqual((p["by_id"]["X1"]["unmet9"], p["by_id"]["X0"]["unmet9"]), (1, 0))

    def test_no_add_priority(self):
        r = _rr({"moved": True, "priority": "by_candidate_edits"}, priorities=[_prio("no_add", "G4-k02")])
        self.assertEqual({x["cand_id"]: x["unmet9"] for x in r["rows"]}, {"X0": 1, "X1": 1, "X2": 1, "X4": 0, "X5": 0, "X6": 1})
        self.assertEqual(r["chosen"], "X4")

    def test_both_goals_only(self):
        c = _ctx()
        cs, r7 = _small()
        base = _rr({"moved": True, "dest": "relation"})
        off = _rr({"moved": True, "dest": "relation", "priority": "both_goals_only"})
        self.assertEqual(off["both_goals_persons"], [])                     # 増設の操作目標がなければ何もしない
        self.assertEqual([x["cand_id"] for x in off["rows"]], [x["cand_id"] for x in base["rows"]])
        goal = {"kind": "op_goal", "ev_id": "ART:add", "person": "G4", "utterance_id": "ART", "base_proposal_id": "P002", "goal_type": "direction", "direction": "+", "usable": True,
                "target": {"item": "seats", "scope": None}, "valid": {"scope": "this_turn", "from_proposal": "P002"}}
        r7g = S7.score7(c["ev"], cs, c["pms"], list(c["og"]) + [goal], cs[0], c["tie"], levels=(), moves=(), use_levels=False, use_moves=False)
        k3 = _rr({"moved": True, "dest": "relation"}, r7=r7g)
        on = _rr({"moved": True, "dest": "relation", "priority": "both_goals_only"}, r7=r7g)
        self.assertEqual(on["both_goals_persons"], ["G4"])
        self.assertEqual((k3["by_id"]["X5"]["unmet9"], on["by_id"]["X5"]["unmet9"], on["by_id"]["X5"]["move9"]["discount"]), (1, 0, 1))   # 移動の確認項目を満たす候補だけ、増設の未達を数えない
        self.assertEqual((k3["by_id"]["X4"]["unmet9"], on["by_id"]["X4"]["unmet9"]), (2, 2))                                             # 関係を満たさない候補には適用しない
        self.assertEqual(on["by_id"]["X6"]["unmet9"], 0)

    def test_held_conditional_wish_is_not_counted(self):
        held = dict(_ctx()["wish"], utterance_id="G3-kXX", person="G3", usable=False, conditional=True)
        r = _rr({"moved": True, "dest": "relation"}, wishes=[held])
        self.assertEqual({x["unmet9"] for x in r["rows"]}, {0})
        self.assertEqual(r["rows"][0]["move9"]["wishes"][0]["enabled"], [])
        self.assertIsNotNone(r["rows"][0]["move9"]["wishes"][0]["checks"]["c2_moved"])   # 判定は記録に残す

    def test_adapter_for_select9(self):
        """select9 へ渡す条件の一覧: dedup が希望ごと、each が確認項目ごとの数え方に一致する。"""
        c = _ctx()
        cs, _ = _small()
        pr = [_prio("prefer_move_over_add", "G4-k02")]
        for opt in ({"moved": True}, {"moved": True, "dest": "relation"}, {"moved": True, "dest": "relation", "priority": "by_candidate_edits"}, {"moved": True, "dest": "closer", "priority": "by_candidate_edits", "priority_strict": True}):
            f = M9.extra_conditions9(c["scene"], c["ev"], cs[0], [c["wish"]], pr, opt)
            r9 = _rr(opt, priorities=pr)
            for cand in cs:
                conds = f(r9["by_id"][cand["cand_id"]], cand)
                n = CD9.count_unmet(conds)
                m = r9["by_id"][cand["cand_id"]]["move9"]
                self.assertEqual((n["dedup"], n["each"]), (m["unmet_per_wish"], m["unmet_per_check"]), (opt, cand["cand_id"]))
                self.assertTrue(all(x["source"] == "move9" and x["valid"] == "this_turn" and x["person"] == "G4" for x in conds))
        self.assertEqual(M9.extra_conditions9(c["scene"], c["ev"], cs[0], [c["wish"]], pr, {})(None, cs[1]), [])

    def test_score9_with_adapter_matches_rerank9(self):
        """select9.score9 の extra_conditions に渡した時の未達数と選択が、rerank9 と同じ（他の規則は全て切）。"""
        from plaza_backend.consensus_w9 import select9 as S9
        c = _ctx()
        cs, _ = _small()
        pr = [_prio("prefer_move_over_add", "G4-k02")]
        for opt, mode in (({"moved": True}, "dedup"), ({"moved": True, "dest": "relation"}, "dedup"), ({"moved": True, "dest": "relation"}, "each"),
                          ({"moved": True, "dest": "relation", "priority": "by_candidate_edits", "priority_strict": True}, "dedup")):
            f = M9.extra_conditions9(c["scene"], c["ev"], cs[0], [c["wish"]], pr, opt)
            r = S9.score9(c["ev"], cs, c["pms"], c["og"], cs[0], c["tie"], levels=(), rules={"unmet_count": mode}, base_id="P002", extra_conditions=f)
            r9 = _rr(dict(opt, count="per_wish" if mode == "dedup" else "per_check"), priorities=pr)
            self.assertEqual({x["cand_id"]: x["unmet_total"] for x in r["rows"]}, {x["cand_id"]: x["unmet9"] for x in r9["rows"]}, (opt, mode))
            self.assertEqual(r["chosen"], r9["chosen"], (opt, mode))


class OthersImpactTest(unittest.TestCase):
    """c6: 他者の希望への影響は、効用の変化と診断を別々に記録する（合否にしない）。"""

    def test_roles_and_changes(self):
        cs, r7 = _small()
        b = r7["by_id"]["X0"]
        add = M9.others_impact(b, r7["by_id"]["X1"], "G4")
        self.assertEqual((add["G4"]["role"], add["G3"]["role"]), ("依頼した本人", "他者"))
        self.assertEqual((add["G3"]["change"], add["G4"]["change"]), ("改善", "維持"))
        far = M9.others_impact(b, r7["by_id"]["X5"], "G4")                  # 対象だけを北西の K_T2 へ: G3 の南側の席が減る
        self.assertEqual((far["G3"]["change"], far["G4"]["change"]), ("悪化", "維持"))
        self.assertLess(far["G3"]["delta_U"], 0)
        self.assertEqual(M9.others_impact(b, r7["by_id"]["X6"], "G4")["G3"]["change"], "維持")   # 南に 1 台足すと元に戻る

    def test_seat_diagnostics_are_separate(self):
        c = _ctx()
        cs, _ = _small()
        d = M9.seat_keep_diagnostics(c["scene"], c["ev"], cs[0], cs[4], TGT)
        self.assertEqual(set(d), {"rest_seats", "rest_kept", "south_seats_other_benches", "south_kept", "id_safe"})
        self.assertEqual(d["south_seats_other_benches"], {"base": 6, "cand": 6})     # 対象を除く南の席は減らない（対象自身は南から出る）


class BoundaryTest(unittest.TestCase):
    """情報境界: move9 は評価側の情報を引数に取らず、評価側の関数を呼ばない。"""

    def test_no_evaluator_side_names(self):
        src = inspect.getsource(M9)
        for word in ("eval_conditions", "private", "ideal", "persona", "truth", "requests", "anthropic", "openai"):
            self.assertNotIn(word, src)
        for name, fn in inspect.getmembers(M9, inspect.isfunction):
            if fn.__module__ == M9.__name__:
                self.assertFalse({"private_conditions", "ideal", "labels", "truth"} & set(inspect.signature(fn).parameters), name)


@unittest.skipUnless((RUN / "move_summary.json").exists(), "保存した診断の出力がない")
class SavedRunTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = json.loads((RUN / "move_summary.json").read_text(encoding="utf-8"))
        cls.pt = {p["timepoint"]: p for p in cls.s["points"]}

    def ch(self, tp, st, cond):
        return self.pt[tp]["choices"][st][cond]

    def test_no_api_and_prereg(self):
        import hashlib
        self.assertEqual(self.s["api_calls"], 0)
        pre = VM.OUT9 / "protocol" / "prereg_v9_move.json"
        self.assertEqual(hashlib.sha256(pre.read_bytes()).hexdigest(), self.s["prereg_sha256"]["prereg_v9_move"])
        st = self.s["researcher_settings"]
        self.assertEqual((st["edge_theta_m"], st["edge_theta_sensitivity_m"], st["closer_eps_m"], st["edge_tie_m"]), (1.5, [1.0, 2.0], 0.10, 0.05))

    def test_reproduction(self):
        self.assertTrue(self.s["all_K0_reproduced"])
        self.assertTrue(self.s["T1_all_id_check_vs_v7"]["all_match_v7"])
        self.assertEqual((self.ch("T1", "old", "K0")["cand_id"], self.ch("T2", "old", "K0")["cand_id"]), ("P003_02087", "P006_00029"))
        for tp in ("T1", "T2"):
            self.assertEqual(self.ch(tp, "old", "K0")["ops_text"], self.ch(tp, "named_id", "K0")["ops_text"])     # 名指しの ID を鍵に足しても、移動を数えなければ同じ形

    def test_artificial_controls(self):
        a = self.s["artificial_controls"]
        self.assertTrue(a["a_lawn_change_only"]["as_expected"] and a["b_identity_key_pair"]["as_expected"] and a["c_cache_key"]["as_expected"])
        d = a["d_both_goals_synthetic"]["rows"]
        self.assertEqual((d["移動の依頼だけ:K3Pb"]["both_goals_persons"], d["移動の依頼＋人工の増設の操作目標:K3Pb"]["both_goals_persons"]), ([], ["G4"]))
        self.assertEqual(d["移動の依頼＋人工の増設の操作目標:K3Pb"]["discount"], 1)

    def test_checks_are_reported_for_the_requesters_wish(self):
        for tp, uid in (("T1", "G4-k02"), ("T2", "G4-k05")):
            for st in ("old", "named_id"):
                for cond, v in self.pt[tp]["choices"][st].items():
                    self.assertEqual([x["utterance_id"] for x in v["target_checks"]], [uid], (tp, st, cond))
        t = self.ch("T2", "old", "K1")["target_checks"][0]                 # 旧版の重複除去・「動かす」だけ: 対象は縁から遠ざかる
        self.assertEqual((t["c2_moved"], t["c3_closer"], t["c4_relation"], t["edge_distance_ref_before_m"], t["edge_distance_ref_after_m"]), (True, False, False, 8.556, 11.714))
        for tp in ("T1", "T2"):
            t = self.ch(tp, "named_id", "K1")["target_checks"][0]          # 名指しの ID を鍵に足す・「動かす」だけ: 西の並木沿いへ
            self.assertEqual((t["c2_moved"], t["c3_closer"], t["c4_relation"], t["to_xz"]), (True, True, False, [3.61, 12.48]))
            for st in ("old", "named_id"):
                t = self.ch(tp, st, "K3")["target_checks"][0]
                self.assertEqual((t["c4_relation"], t["to_xz"], t["edge_distance_ref_after_m"]), (True, [7.25, 31.41], 0.75))

    def test_priority_modes(self):
        self.assertEqual(self.pt["T1"]["priorities"], [])
        self.assertEqual([(x["utterance_id"], x["priority"]) for x in self.pt["T2"]["priorities"]], [("G4-k05", "prefer_move_over_add")])
        for st in ("old", "named_id"):
            self.assertEqual(self.ch("T2", st, "K1Pb")["cand_id"], self.ch("T2", st, "K1")["cand_id"])   # 増設の操作目標がないので both_goals_only は何も変えない
            self.assertEqual(self.ch("T2", st, "K0")["class"], "増設だけ")
            self.assertNotEqual(self.ch("T2", st, "P")["class"], "増設だけ")                              # 候補の編集から判定すると、増設だけの案は選ばれない
            self.assertEqual(self.ch("T2", st, "K3Ps")["class"], "移動だけ")                              # 厳しい読み

    def test_counting_comparison(self):
        for tp in ("T1", "T2"):
            for st in ("old", "named_id"):
                for k, v in self.pt[tp]["counting_comparison"][st].items():
                    self.assertTrue(v["same_choice"], (tp, st, k))
                    self.assertEqual(max(int(x) for x in v["unmet_distribution"]["per_wish"]), 1)

    def test_evaluator_only_is_separate(self):
        for name in ("move_summary.json", "move_T1.json", "move_T2.json"):
            self.assertNotIn("private_conditions", (RUN / name).read_text(encoding="utf-8"))
        self.assertTrue((RUN / "evaluator_only" / "move_private_conditions.json").exists())


if __name__ == "__main__":
    unittest.main()
