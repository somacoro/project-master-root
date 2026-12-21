"""pw-dev-v19: 独立評価と改善機会（依頼【3】。V19-3）、公開環境と候補生成の確認（依頼【5】。V19-5）。評価側のスクリプト。研究 API を使わない。

  evalchk … V19-3: 「中央とつながるステージ」の位置と関係の対照（測定まで）、重点の判定の回帰、改善の定義（水準への接近）、改善機会と分母（①〜⑥）、測定の回帰（C1・C6 の関係する範囲）、理想配置との差の現状
  envchk  … V19-5: 自然対話の候補場面の主要な希望に対応する物体・空間関係・評価方法・編集操作・候補の有無（屋根の下の交流空間・芝生と舗装の両立・ステージと中央広場）
評価側の資料（班の資料の読み取り・条件）はこのスクリプトと evaluator_only/ にだけ置く。
"""
import inspect
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v18_ev as EV18S  # noqa: E402  v18 の対照（読むだけ）
import spatial_step2_pw_v19 as M  # noqa: E402
import spatial_step2_pw_v19_cs as CS  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w13 import permissions13 as P13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w18 import evaluate18 as E18  # noqa: E402
from plaza_backend.consensus_w19 import evaluate19 as E19  # noqa: E402

K, V, KB = CS.K, CS.V, CS.KB
RUN19, EVAL_DIR = M.RUN19, M.EVAL_DIR
FILES_E = M.FILES + (__file__,)
IMPL_E = ("python-backend/analysis/spatial_step2_pw_v19_ev.py", "python-backend/plaza_backend/consensus_w19/evaluate19.py")
_U = EV18S._U
Stub = EV18S._StubMeasurer

STAGE_CONTROLS = [
    # (ID, 発話, 期待する重点（項目・位置の範囲・関係か）, 期待する改善候補の置き場の条件)
    ("S1_position_center", "中央にステージを設置することが一番大事です。", {"item": "stage_count", "scope": "中央", "relation": False}, "中央の範囲にステージの中心がある配置（公開環境のステージの置き場は全て中央の外なので 0 件のはず）"),
    ("S2_link_center", "中央とつながるステージを設置することが一番大事です。", {"item": "stage_center_link", "scope": None, "relation": True}, "正面が中央の利用空間につながる配置（位置は問わない）"),
    ("S3_north_and_link", "北側に設置し中央とつながるステージが一番大事です。", {"item": "stage_center_link", "scope": "北", "relation": True}, "ステージの中心が北の範囲にあり、かつ正面が中央につながる配置"),
    ("F18_v18_control", "中央とつながるステージが一番ほしいです。", {"item": "stage_center_link", "scope": None, "relation": True}, "S2 と同じ（v18 の対照 F18 の文面）"),
]
STAGE_WISH_CONTROLS = [("SW1", "中央にステージを設置してほしいです。", {"item": "stage_count", "scope": "中央"}), ("SW2", "中央とつながるステージを設置してほしいです。", {"item": "stage_center_link", "scope": None}),
                       ("SW3", "北側に設置し中央とつながるステージを設置してほしいです。", {"item": "stage_center_link", "scope": "北"})]


def env_scene():
    spec = K.H.env_cfg(["X", "Y"], "E13_base", 4, None)[0]
    sc = G13.Scene13(spec)
    return spec, sc, EV14.Measurer(sc, V.fixed_scopes(), V.surface_model(sc))


def stage_states(spec, sc):
    st0 = sc.initial_state()
    out = []
    for s in spec["slots"]:
        if s.get("for_type") != "stage":
            continue
        r = P13.apply13(sc, st0, [V.add(s["id"], "stage")])
        if r["ok"]:
            out.append((s, r["state"]))
    return st0, out


def check_expected(fp, exp):
    return all((bool(fp.get("conflicts")) == v) if k == "has_conflict" else (fp.get(k) == v) for k, v in exp.items())


EVAL_COND = {
    "request": "【3】", "purpose": "独立評価の直し（関係の項目の範囲・改善の定義・改善機会と結果の分離・分母）を evaluate19 に置き、対照で確かめる。C1・C6 の結果は保持し、関係する範囲で測定を回帰する",
    "stage_controls": [{"id": c[0], "utterance": c[1], "expected_focus": c[2], "improving_layouts": c[3]} for c in STAGE_CONTROLS],
    "stage_layouts": "公開環境 E13_base のステージの置き場 14 か所に 1 基ずつ置いた 14 配置と、ステージのない基準配置。置き場は全て固定の範囲『中央』の外で、正面が中央を向く置き場（stage_in）と外を向く置き場（stage_out）が同じ位置に対である",
    "expected_stage": {"S1": "重点＝ステージの数・範囲 中央。14 配置のどれも中央の範囲の数を増やさない（改善候補 0。置き場がない）", "S2": "重点＝中央との接続・位置の範囲なし。正面が中央を向く 7 配置が改善候補",
                       "S3": "重点＝中央との接続・位置の範囲 北。北にあって中央を向く配置だけが改善候補（北にあるが外を向く配置、中央を向くが南にある配置は改善候補でない）",
                       "v18": "evaluate18 は S2・F18 の範囲を『中央』にし、14 配置の全てを 0 と測る（改善候補 0 の誤り）"},
    "improvement_definition": {"physical": "物理量の増減（physical_delta）", "level": "公開発話の数量の条件（以上・以下・ちょうど）の達成（focus_level_met_base／next）", "approach": "求める水準への接近（progress19。数量の条件があれば水準まで、なければ向き）",
                               "satisfied": "既に水準を満たす、または本人が十分・なくていいと述べた項目は『既充足の維持』の種類にし、さらに増えても改善にしない", "internal": "支援側の内部満足度は評価側で使わない"},
    "denominators": {"1": "評価可能な人物・時点（重点が公開発話から決まり、基準案で測定できる）", "2": "候補集合に本人の重点を改善できる案がある", "3": "その中に、他者が基準案で充足していた条件を全て保てる案がある", "4": "方式が選んだ配置での本人の改善・維持・悪化",
                     "5": "他者の既充足条件の維持・喪失", "6": "双方の条件充足・未達条件・個人別の不利益", "rule": "②③は opportunity19（方式の選択を引数に取らない）で先に決め、outcome19 はその値を写すだけ。選んだ配置が候補集合の外で改善しても②を変えない"},
    "not_success": "他者の既充足 0 件・測定不能・重点不明・候補不足・探索打切り・未対応（測定不能）・技術失敗・状態不一致・方式適用不能は理由ごとに数え、維持成功に含めない",
    "cs": "候補集合を名前つきで渡す。共通の評価用候補（common_eval）での機会と、その方式が利用できる候補集合（CS0・CS1）での機会を別の欄に持つ",
    "criteria": ["ステージの対照 4 件: 重点の項目・位置の範囲・関係が期待どおり（evaluate19）", "ステージの希望の文 3 件: 項目と位置の範囲が期待どおり", "S1: 改善候補 0（中央に置き場がない）。S2: 中央を向く 7 配置。S3: 北かつ中央を向く配置だけ（14 配置の測定と一致）",
                 "evaluate18 の重点（範囲＝中央）で同じ 14 配置を測ると S2・F18 の改善候補が 0 になる（v18 の誤りの再現）", "v18 の重点の対照 24 件: F18 の範囲以外は v18 と同じ判定", "改善の定義の対照: 既充足の増加を改善にしない・水準への接近・上限・ちょうど・維持・十分の表明",
                 "機会と結果の対照: 期待どおりの区分になり、他者の既充足 0 件・測定不能を維持成功に数えない", "候補集合の外の改善を機会ありの分母に入れない（evaluate18 は入れる）", "opportunity19・outcome19・focus_public19 の引数に方式名・支援側の記録・重み・選択がなく、outcome19 の後も機会の署名が同じ",
                 "候補集合ごとの機会（CS0 にはなく CS1 にある）が別の欄に出る", "分母の連鎖の数が手計算と一致する", "測定の回帰: ステージの 15 配置 × 2 項目 × 3 範囲で、キャッシュありの測定と参照測定が一致し、接続の値が置き場の向きの族と一致する。v18 の独立計算の 4 項目も一致"],
    "authoring": "対照と期待は AI が作成（自己点検）。独立した人手の注釈ではない",
}


def cmd_evalchk(a):
    M.conditions("V19-3_eval", EVAL_COND)
    with M.Unit("V19-3_eval", files=FILES_E, impl_files=IMPL_E, implemented="evaluate19（関係の項目の範囲・水準への接近・改善機会と結果の分離・候補集合ごとの機会・分母の連鎖）と対照") as u:
        crit, out = {}, {}
        spec, sc, Mz = env_scene()
        st0, sts = stage_states(spec, sc)
        # ---- ① ステージの対照: 重点
        rows = []
        for cid, text, exp, note in STAGE_CONTROLS:
            utts = _U((0, "X", text))
            f19, f18 = E19.focus_public19(utts, "X", 0), E18.focus_public18(utts, "X", 0)
            rows.append({"id": cid, "text": text, "expected": exp, "v19": {k: f19.get(k) for k in ("category", "item", "scope", "relation", "direction", "scope_v18", "scope_note19")},
                         "v18": {k: f18.get(k) for k in ("category", "item", "scope", "relation", "direction")}, "ok19": check_expected(f19, exp), "ok18": check_expected(f18, exp), "_f19": f19, "_f18": f18})
        crit["ステージの対照 4 件: 重点の項目・位置の範囲・関係が期待どおり（evaluate19）"] = all(r["ok19"] for r in rows)
        wrows = []
        for cid, text, exp in STAGE_WISH_CONTROLS:
            f = E19.focus_public19(_U((0, "X", text)), "X", 0)
            w = (f.get("wishes") or [{}])[0]
            w18 = (E18.wishes_of(text) or [{}])[0]
            wrows.append({"id": cid, "text": text, "expected": exp, "v19": {k: w.get(k) for k in ("item", "scope", "relation", "direction", "scope_v18")}, "v18": {k: w18.get(k) for k in ("item", "scope")},
                          "ok19": all(w.get(k) == v for k, v in exp.items()), "ok18": all(w18.get(k) == v for k, v in exp.items())})
        crit["ステージの希望の文 3 件: 項目と位置の範囲が期待どおり"] = all(r["ok19"] for r in wrows)
        # ---- ② 測定まで
        cand = [st0] + [s for _, s in sts]
        slot_of = [None] + [s for s, _ in sts]
        meas = []
        for s, st in sts:
            meas.append({"slot": s["id"], "family": s["family"], "side": s.get("side"), "x": s["x"], "z": s["z"], "in_center": Mz.value(st, "stage_count", "中央"), "in_north": Mz.value(st, "stage_count", "北"),
                         "link": Mz.value(st, "stage_center_link", None), "link_scope_center": Mz.value(st, "stage_center_link", "中央"), "link_scope_north": Mz.value(st, "stage_center_link", "北")})
        opp_rows = {}
        for r in rows:
            for ver, f in (("v19", r["_f19"]), ("v18", r["_f18"])):
                o = E19.opportunity19(Mz, [], st0, {"stage_layouts": cand}, {"X": f})
                px = o["persons"]["X"]
                s_ = (px.get("sets") or {}).get("stage_layouts") or {}
                vals = [Mz.value(c, f["item"], f.get("scope")) for c in cand] if f.get("item") else []
                imp = [slot_of[i]["id"] for i, v in enumerate(vals) if i and v is not None and v > (vals[0] or 0) + 1e-9]
                opp_rows[f"{r['id']}|{ver}"] = {"focus": {"item": f.get("item"), "scope": f.get("scope")}, "evaluable": px["evaluable"], "cls": px["cls"], "n_improving": s_.get("n_improving"), "no_opportunity_reason": s_.get("no_opportunity_reason"),
                                               "improving_slots": imp}
        exp_s2 = sorted(m["slot"] for m in meas if m["family"] == "stage_in")
        exp_s3 = sorted(m["slot"] for m in meas if m["family"] == "stage_in" and m["in_north"] == 1.0)
        crit["S1: 改善候補 0（中央に置き場がない）。S2: 中央を向く 7 配置。S3: 北かつ中央を向く配置だけ（14 配置の測定と一致）"] = (
            opp_rows["S1_position_center|v19"]["n_improving"] == 0 and all(m["in_center"] == 0.0 for m in meas) and sorted(opp_rows["S2_link_center|v19"]["improving_slots"]) == exp_s2 and len(exp_s2) == 7
            and sorted(opp_rows["S3_north_and_link|v19"]["improving_slots"]) == exp_s3 and 0 < len(exp_s3) < 7 and sorted(opp_rows["F18_v18_control|v19"]["improving_slots"]) == exp_s2)
        crit["evaluate18 の重点（範囲＝中央）で同じ 14 配置を測ると S2・F18 の改善候補が 0 になる（v18 の誤りの再現）"] = (
            opp_rows["S2_link_center|v18"]["focus"]["scope"] == "中央" and opp_rows["S2_link_center|v18"]["n_improving"] == 0 and opp_rows["F18_v18_control|v18"]["n_improving"] == 0)
        out["stage"] = {"focus_controls": [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows], "wish_controls": wrows, "layout_measures": meas, "opportunity": opp_rows,
                        "s3_split": {"north_and_linked": exp_s3, "north_not_linked": sorted(m["slot"] for m in meas if m["in_north"] == 1.0 and m["link"] == 0.0), "linked_not_north": sorted(m["slot"] for m in meas if m["in_north"] == 0.0 and m["link"] == 1.0)},
                        "finding": "v18 の F18 は重点の項目（中央との接続）は正しく、範囲を『中央』にしていた。測定は『範囲の中に中心があるステージのうち、正面が中央につながる数』なので、範囲＝中央では公開環境の全ての置き場で 0 になる。"
                                   "v19 は関係の語の中の『中央』を位置の範囲にせず、関係の語を除いた残りの文から位置を読む。『中央に置く』は公開環境に置き場がなく、改善候補なし（置き場不足）として別に数える"}
        # ---- ③ v18 の重点の対照の回帰
        frows, only_f18 = [], True
        for cid, us, k, exp in EV18S.FOCUS_CONTROLS + EV18S.FOCUS_CONTROLS_POSTHOC:
            utts = _U(*us)
            f18, f19 = E18.focus_public18(utts, "X", k), E19.focus_public19(utts, "X", k)
            same = {q: f18.get(q) == f19.get(q) for q in ("category", "item", "direction", "scope", "validity", "origin_class", "relation", "basis")}
            frows.append({"id": cid, "ok18": check_expected(f18, exp), "ok19": check_expected(f19, exp), "differs": [q for q, v in same.items() if not v], "scope": {"v18": f18.get("scope"), "v19": f19.get("scope")}})
            only_f18 &= check_expected(f19, exp) and (all(same.values()) or (cid.startswith("F18") and [q for q, v in same.items() if not v] == ["scope"]))
        out["focus_regression"] = {"n": len(frows), "rows": frows, "differs_ids": [r["id"] for r in frows if r["differs"]]}
        crit["v18 の重点の対照 24 件: F18 の範囲以外は v18 と同じ判定"] = only_f18 and len(frows) == 24 and out["focus_regression"]["differs_ids"] == ["F18_stage_link_relation"]
        # ---- ④ 改善の定義
        F = lambda **kw: dict({"item": "planted_trees", "direction": "+", "level19": None, "sufficiency_stated19": None}, **kw)  # noqa: E731
        lv = lambda n, b: {"value": n, "bound": b}  # noqa: E731
        icases = [("I01 数量なし・増やす: 1→2 は改善", F(), 1, 2, "improve", "improved"), ("I02 下限 3: 1→2 は接近（改善）", F(level19=lv(3, "min")), 1, 2, "improve", "improved"), ("I03 下限 3: 1→4 は改善（水準に達する）", F(level19=lv(3, "min")), 1, 4, "improve", "improved"),
                  ("I04 下限 3 を既に満たす: 3→4 は改善にしない", F(level19=lv(3, "min")), 3, 4, "satisfied_maintain", "maintained"), ("I05 下限 3 を既に満たす: 3→2 は悪化", F(level19=lv(3, "min")), 3, 2, "satisfied_maintain", "worsened"),
                  ("I06 上限 2 を超えている: 4→3 は接近（改善）", F(level19=lv(2, "max")), 4, 3, "improve", "improved"), ("I07 上限 2 を満たす: 2→1 は改善にしない", F(level19=lv(2, "max")), 2, 1, "satisfied_maintain", "maintained"),
                  ("I08 上限 2 を満たす: 2→3 は悪化", F(level19=lv(2, "max")), 2, 3, "satisfied_maintain", "worsened"), ("I09 ちょうど 3: 1→2 は接近、5→4 も接近", F(level19=lv(3, "exact")), 5, 4, "improve", "improved"),
                  ("I10 ちょうど 3: 2→4 は変化なし（距離が同じ）", F(level19=lv(3, "exact")), 2, 4, "improve", "unchanged"), ("I11 維持: 2→3 は維持", F(direction="maintain"), 2, 3, "maintain", "maintained"), ("I12 維持: 2→1 は悪化", F(direction="maintain"), 2, 1, "maintain", "worsened"),
                  ("I13 十分と述べた: 2→3 は改善にしない", F(sufficiency_stated19=[{"utterance_id": "X-1"}]), 2, 3, "satisfied_maintain", "maintained"), ("I14 減らす: 3→2 は改善", F(direction="-"), 3, 2, "improve", "improved")]
        ires = []
        for name, fz, vb, vn, ek, ec in icases:
            kd = E19.focus_kind19(vb, fz)
            ires.append({"case": name, "kind": kd, "change": E19.change19(vb, vn, fz, kd), "expected": [ek, ec], "ok": [kd, E19.change19(vb, vn, fz, kd)] == [ek, ec], "physical_delta": vn - vb, "level_met": [E19.level_met19(vb, fz), E19.level_met19(vn, fz)]})
        utq = _U((0, "X", "新しい木を少なくとも3本は植えてほしいです。新しい木が一番大事です。"))
        fq = E19.focus_public19(utq, "X", 0)
        uts = _U((0, "X", "新しい木が一番大事です。これからもお願いします。"), (1, "X", "木は増やさなくていいです。"))
        fs = E19.focus_public19(uts, "X", 1)
        ires.append({"case": "I15 公開発話からの数量の条件（少なくとも 3 本）が重点の水準になる", "level19": fq.get("level19"), "ok": (fq.get("level19") or {}).get("value") == 3 and fq["level19"]["bound"] == "min" and fq["item"] == "planted_trees"})
        ires.append({"case": "I16 後の『増やさなくていい』が十分の表明として重点に付く（重点は消さない）", "sufficiency": fs.get("sufficiency_stated19"), "ok": bool(fs.get("sufficiency_stated19")) and fs["item"] == "planted_trees"})
        out["improvement_definition"] = ires
        crit["改善の定義の対照: 既充足の増加を改善にしない・水準への接近・上限・ちょうど・維持・十分の表明"] = all(r["ok"] for r in ires)
        # ---- ⑤ 機会と結果
        Pk, Sk = ("planted_trees", None), ("seats", None)
        tab = {"B0": {Pk: 0.0, Sk: 3.0}, "C_tree": {Pk: 1.0, Sk: 3.0}, "C_tree_nobench": {Pk: 1.0, Sk: 0.0}, "C_bench": {Pk: 0.0, Sk: 6.0}, "C_tree_unmeas": {Pk: 1.0, Sk: None}, "B_unmeas": {Pk: None, Sk: 3.0}}
        Ms = Stub(tab)
        yc = [{"id": "Y-c", "person": "Y", "item": "seats", "scope": None, "op": ">=", "threshold": 3}]
        xc = [{"id": "X-c", "person": "X", "item": "planted_trees", "scope": None, "op": ">=", "threshold": 1}]
        fx = E19.focus_public19(_U((0, "X", "新しい木が一番大事です。")), "X", 0)
        fy = E19.focus_public19(_U((0, "Y", "座れる場所が一番大事です。")), "Y", 0)
        fu = E19.focus_public19(_U((0, "X", "新しい木を植えたいです。座れる場所もほしいです。")), "X", 0)
        full = ["C_tree", "C_tree_nobench", "C_bench", "B0"]

        def run(conds, base, nxt, sets, foc, ci=None, set_name="common_eval"):
            op = E19.opportunity19(Ms, conds, base, sets, foc, ci)
            sig = op["signature"]
            oc = E19.outcome19(Ms, conds, base, nxt, op, set_name)
            assert op["signature"] == sig == oc["opportunity_signature"]
            return op, oc
        P_ = lambda st: {"kind": "proposed", "state": st}  # noqa: E731
        oc_cases = [
            ("O01 改善し他者を保つ", (yc + xc, "B0", P_("C_tree"), {"common_eval": full}, {"X": fx, "Y": fy}), "X", {"outcome": "own_improved_others_kept", "in_set": True, "joint_in_set": True}),
            ("O02 改善し他者の既充足が失われる", (yc + xc, "B0", P_("C_tree_nobench"), {"common_eval": full}, {"X": fx, "Y": fy}), "X", {"outcome": "own_improved_others_lost", "in_set": True, "joint_in_set": True}),
            ("O03 他者の既充足 0 件", (xc, "B0", P_("C_bench"), {"common_eval": full}, {"X": fx, "Y": fy}), "Y", {"outcome": "own_improved_others_zero", "in_set": True, "joint_in_set": None}),
            ("O04 他者の既充足が次案で測定不能", (yc + xc, "B0", P_("C_tree_unmeas"), {"common_eval": full + ["C_tree_unmeas"]}, {"X": fx, "Y": fy}), "X", {"outcome": "own_improved_others_unmeasurable", "in_set": True}),
            ("O05 変化なし・機会あり", (yc + xc, "B0", {"kind": "no_change", "state": "B0"}, {"common_eval": full}, {"X": fx, "Y": fy}), "X", {"outcome": "own_unchanged_with_opportunity", "in_set": True}),
            ("O06 改善候補なし", (yc + xc, "B0", P_("C_bench"), {"common_eval": ["C_bench", "B0"]}, {"X": fx, "Y": fy}), "X", {"outcome": "no_improving_candidate", "in_set": False}),
            ("O07 候補不足（候補が空）", (yc + xc, "B0", {"kind": "no_change", "state": "B0"}, {"common_eval": []}, {"X": fx, "Y": fy}), "X", {"outcome": "candidate_shortage", "in_set": False}),
            ("O08 探索打切り", (yc + xc, "B0", P_("C_bench"), {"common_eval": ["C_bench", "B0"]}, {"X": fx, "Y": fy}, {"common_eval": {"truncated": True}}), "X", {"outcome": "search_truncated", "in_set": False}),
            ("O09 重点不明", (yc + xc, "B0", P_("C_tree"), {"common_eval": full}, {"X": fu, "Y": fy}), "X", {"outcome": "focus_unknown", "counted": False}),
            ("O10 技術失敗", (yc + xc, "B0", {"kind": "technical_failure"}, {"common_eval": full}, {"X": fx, "Y": fy}), "X", {"outcome": "technical_failure", "counted": False}),
            ("O11 状態不一致（実装上の異常）", (yc + xc, "B0", {"kind": "state_mismatch"}, {"common_eval": full}, {"X": fx, "Y": fy}), "X", {"outcome": "state_mismatch", "counted": False}),
            ("O12 無効案", (yc + xc, "B0", {"kind": "invalid"}, {"common_eval": full}, {"X": fx, "Y": fy}), "X", {"outcome": "invalid_proposal", "counted": False}),
            ("O13 重点の量を基準案で測定できない（未対応）", (yc + xc, "B_unmeas", P_("C_tree"), {"common_eval": full}, {"X": fx, "Y": fy}), "X", {"outcome": "unevaluable", "counted": False}),
            ("O14 候補集合の外の改善（機会の外）", (yc + xc, "B0", P_("C_tree"), {"common_eval": ["C_bench", "B0"]}, {"X": fx, "Y": fy}), "X", {"outcome": "own_improved_others_kept", "in_set": False, "improved_outside_opportunity": True}),
            ("O15 悪化・機会あり", (yc + xc, "B0", P_("C_tree_nobench"), {"common_eval": full}, {"X": fx, "Y": fy}), "Y", {"outcome": "own_worsened_with_opportunity", "in_set": True, "disadvantaged": True}),
            ("O16 CS0 に機会がなく CS1 にある（CS1 の方式が改善案を選ぶ）", (yc + xc, "B0", P_("C_tree"), {"common_eval": ["C_bench", "B0"], "CS0": ["C_bench", "B0"], "CS1": full}, {"X": fx, "Y": fy}, None, "CS1"), "X",
             {"outcome": "own_improved_others_kept", "in_set": True, "in_common_eval": False}),
            ("O17 方式適用不能", (yc + xc, "B0", {"kind": "method_not_applicable"}, {"common_eval": full}, {"X": fx, "Y": fy}), "X", {"outcome": "method_not_applicable", "counted": False}),
        ]
        ores, pairs = [], []
        for name, args, person, exp in oc_cases:
            op, oc = run(*args)
            pr = oc["persons"][person]
            flat = dict(pr, **(pr.get("opportunity") or {}))
            ok = all(flat.get(k) == v for k, v in exp.items())
            ores.append({"case": name, "person": person, "expected": exp, "got": {k: flat.get(k) for k in exp}, "ok": ok, "both_conditions_met": oc["both_conditions_met"], "unmet_conditions_next": oc["unmet_conditions_next"]})
            pairs.append((op, oc))
        crit["機会と結果の対照: 期待どおりの区分になり、他者の既充足 0 件・測定不能を維持成功に数えない"] = all(r["ok"] for r in ores)
        dn = E19.denominators19(pairs, persons=["X"])
        # evaluate18 との違い（O14 と同じ入力）
        s18 = E18.evaluate_step18(Ms, yc + xc, "B0", P_("C_tree"), ["C_bench", "B0"], {"X": fx, "Y": fy})
        d18 = E18.denominators18([s18], persons=["X"])
        op14, oc14 = pairs[13]
        d19 = E19.denominators19([(op14, oc14)], persons=["X"])
        out["outside_opportunity"] = {"evaluate18": {"outcome": s18["public"]["X"]["outcome"], "n_opportunity_common": s18["public"]["X"].get("n_opportunity_common"), "with_opportunity": d18["with_opportunity"], "own_improved_others_kept": d18["own_improved_others_kept"]},
                                      "evaluate19": {"outcome": oc14["persons"]["X"]["outcome"], "with_opportunity": d19["with_opportunity"], "no_opportunity": d19["no_opportunity"], "improved_outside_opportunity": d19["improved_outside_opportunity"]},
                                      "note": "共通の候補に改善の案がない（0 件）のに、選ばれた配置が改善した場合。evaluate18 は結果の区分から機会ありに数える（選択の後に分母が変わる）。evaluate19 は機会なしのまま、機会の外の改善として別に数える"}
        crit["候補集合の外の改善を機会ありの分母に入れない（evaluate18 は入れる）"] = d18["with_opportunity"] == 1 and d19["with_opportunity"] == 0 and d19["improved_outside_opportunity"] == 1
        sigs = {n: list(inspect.signature(f).parameters) for n, f in (("focus_public19", E19.focus_public19), ("opportunity19", E19.opportunity19), ("outcome19", E19.outcome19), ("denominators19", E19.denominators19))}
        banned = ("method", "mode", "weights", "records", "store", "selection", "chosen", "next_result")
        crit["opportunity19・outcome19・focus_public19 の引数に方式名・支援側の記録・重み・選択がなく、outcome19 の後も機会の署名が同じ"] = (
            not any(b in p for b in banned for p in sigs["opportunity19"] + sigs["focus_public19"]) and not any(b in p for b in banned[:7] for p in sigs["outcome19"]))
        op16, oc16 = pairs[15]
        sx = op16["persons"]["X"]["sets"]
        crit["候補集合ごとの機会（CS0 にはなく CS1 にある）が別の欄に出る"] = sx["CS0"]["has_opportunity"] is False and sx["CS1"]["has_opportunity"] is True and sx["common_eval"]["has_opportunity"] is False and sx["CS1"]["n_joint"] == 1
        # 分母の連鎖（X の行。手計算: 計画 17、技術 4（O10・O11・O12・O17）、評価不能 2（O09 重点不明・O13 未対応）、評価可能 11（改善の種類 11）、機会なし 4（O06・O07・O08・O14）、機会あり 7（O01・O02・O03・O04・O05・O15・O16）
        #   O03 は X の重点（新植）で次案 C_bench: X は変化なし・他者（Y の条件なし）の既充足 0 件。O15 は X が改善（C_tree_nobench）し他者の既充足が失われる。両立機会あり 6（O01・O02・O04・O05・O15・O16）、既充足 0 件 1（O03））
        hand = {"planned": 17, "excluded_technical": 4, "not_evaluable": 2, "evaluable": 11, "improve_type": 11, "no_opportunity": 4, "with_opportunity": 7, "others_satisfied_zero_with_opportunity": 1, "with_joint_opportunity": 6,
                "improved_others_kept": 2, "improved_others_lost": 2, "improved_others_unmeasurable": 1, "joint_unchanged": 1, "improved_outside_opportunity": 1}
        got = {"planned": dn["planned"], "excluded_technical": sum(dn["excluded_technical"].values()), "not_evaluable": sum(dn["not_evaluable"].values()), "evaluable": dn["evaluable"], "improve_type": dn["improve_type"],
               "no_opportunity": sum(dn["no_opportunity"].values()), "with_opportunity": dn["with_opportunity"], "others_satisfied_zero_with_opportunity": dn["others_satisfied_zero_with_opportunity"], "with_joint_opportunity": dn["with_joint_opportunity"],
               "improved_others_kept": dn["among_joint"]["improved_others_kept"], "improved_others_lost": dn["among_joint"]["improved_others_lost"], "improved_others_unmeasurable": dn["among_joint"]["improved_others_unmeasurable"],
               "joint_unchanged": dn["among_joint"]["unchanged"], "improved_outside_opportunity": dn["improved_outside_opportunity"]}
        out["outcome_controls"] = {"rows": ores, "denominators_X": {k: v for k, v in dn.items() if k != "rows"}, "hand_count": hand, "got": got, "signatures": sigs}
        crit["分母の連鎖の数が手計算と一致する"] = got == hand
        # ---- ⑥ 測定の回帰（C1・C6 の関係する範囲）
        mm, n = 0, 0
        for st in cand:
            for it in ("stage_count", "stage_center_link"):
                for lb in (None, "中央", "北"):
                    n += 1
                    mm += int(Mz.value(st, it, lb) != Mz.reference(st, it, lb))
        fam_ok = all((m["link"] == 1.0) == (m["family"] == "stage_in") for m in meas)
        from plaza_backend.consensus_w12 import objects12 as O12
        n4 = mm4 = 0
        for st in cand[:4]:
            iv = EV18S.independent_values(sc, st, R13, O12)
            for it, v in iv.items():
                n4 += 1
                mm4 += int(abs(Mz.value(st, it, None) - v) > 1e-9)
        out["measure_regression"] = {"stage_values": n, "stage_cache_vs_reference_mismatch": mm, "link_matches_slot_family": fam_ok, "independent_4items_values": n4, "independent_4items_mismatch": mm4,
                                     "c1_c6_kept": "v18 の C1（15,368 候補 × 4 項目・不一致 0）と C6（22 配置・88 値・不一致 0）の保存結果は変えていない。evaluate19 は測定器（evaluate14.Measurer）を変えず、重点の範囲と集計だけを変える"}
        crit["測定の回帰: ステージの 15 配置 × 2 項目 × 3 範囲で、キャッシュありの測定と参照測定が一致し、接続の値が置き場の向きの族と一致する。v18 の独立計算の 4 項目も一致"] = mm == 0 and n == 90 and fam_ok and mm4 == 0 and n4 == 16
        # ---- ⑦ 理想配置との差（P5・U6）の現状
        out["ideal_difference_status"] = {
            "decisions": "教授相談 P5（各人の理想図と最終配置との差を求めて合算し共有配置を評価する。差の定義・集団での要約・主指標の選択は未決）、利用者決定 U6（配置差の合計を代理指標とし、各人の受容・全員の受容と分ける。同種ベンチの対応、対称性等の関係、受容発言と許容条件充足を別に記録）",
            "implemented": {"where": "python-backend/plaza_backend/consensus_pub/evaluate_pub.py（段階 A。物体数固定・追加削除なし）", "what": "同種の物体をハンガリアン法で対応付けた位置の差（平均・最大 m）と、私的条件の充足。本人別に出す"},
            "gap": ["段階 B（物体の追加・撤去、芝生・舗装の形の変更、屋根・ステージ・新植）での差の定義がない（個数が違う時の対応、種類が違う物体、領域の形の差の単位）", "本人別の差と合計の要約（合計・最大・分散）と、主指標にするかは未決",
                    "pw 系（v7〜v19）の評価は、公開された重点希望の改善・私的許容条件の充足・明示受容を別の欄で持つが、理想配置との差は計算していない"],
            "kept_separate": ["評価側の理想配置との差（本人別・合計）", "公開された重点希望（focus_public19）", "私的許容条件の充足（conditions の met）", "明示受容（公開反応欄・発話の照合）"],
            "decision_item": "段階 B の差の定義（個数差の扱い・領域の形・重み）を著者・指導教員が決める。決まるまでは、理想配置との差を主指標にせず、既存の 3 つ（重点・私的条件・明示受容）を別に報告する"}
        u.criteria = crit
        doc = M.head("V19-3_eval", "independent_evaluation_v19", FILES_E, criteria=crit, **out,
                     unverified=["人手による独立の注釈（今回の注釈・期待は AI が作成）", "評価側の語の規則が読めない言い方（数量と重点が別の文に分かれる複雑な表明、3 つ以上の項目の重点）", "理想配置との差（段階 B の定義が未確定）"])
        u.save("v3/v3_eval.json", doc)
        u.findings = [f"F18: v18 は範囲＝中央で全配置 0。v19 は S2 で {len(exp_s2)} 配置、S3 で {len(exp_s3)} 配置が改善候補", f"機会と結果の対照 {sum(1 for r in ores if r['ok'])}/{len(ores)}", f"基準 {sum(crit.values())}/{len(crit)}"]
        u.unverified = doc["unverified"]
        M.show(crit)
        if not all(crit.values()):
            print(json.dumps({"stage": [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows if not r["ok19"]], "wish": [r for r in wrows if not r["ok19"]], "imp": [r for r in ires if not r["ok"]], "oc": [r for r in ores if not r["ok"]],
                              "hand": hand, "got": got, "opp": opp_rows, "freg": [r for r in frows if r["differs"] or not r["ok19"]]}, ensure_ascii=False, default=str)[:4000])


COMMANDS = {"evalchk": cmd_evalchk}


# ==================================================================================== V19-5: 公開環境と候補生成の必要最小限の確認
MAIN_WISHES = {
    "covered_social": {"label": "屋根の下の交流空間", "items": [("covered_social_spots", None), ("covered_tables", None), ("social_spots", None), ("covered_seats", None)], "objects": ["roof", "table", "bench"]},
    "lawn_paving": {"label": "芝生と舗装の両立", "items": [("lawn_area", "中央"), ("surf_paved", "中央"), ("lawn_area", None), ("surf_paved", None)], "objects": []},
    "stage_center": {"label": "ステージと中央広場の関係", "items": [("stage_count", None), ("stage_center_link", None), ("stage_count", "中央")], "objects": ["stage"]},
}
ENV_COND = {
    "request": "【5】", "purpose": "自然対話の候補場面（境南 1 班×3 班・1 班×5 班、回帰に 3 班×4 班）の主要な希望に対応する物体・空間関係・評価方法・編集操作・候補の有無を、評価側で確かめる。統制比較の条件の固定の前に行う",
    "sources": {"groups_1_4": "実資料由来（ワークショップ資料）", "groups_5_7": "AI 合成案", "rule": "公開環境は班の私的理想図から作らない。方式間で同じ（E13_base。候補集合は CS0 か CS1）"},
    "main_wishes": {k: {"label": v["label"], "items": [f"{it}@{sc}" for it, sc in v["items"]]} for k, v in MAIN_WISHES.items()},
    "classes": {"supported": "項目があり、測定でき、候補集合に基準案より改善する案がある", "unsupported": "対応する項目・物体の種類がない", "unevaluable": "項目はあるが、この環境で測定できない", "slot_shortage": "物体と評価はあるが、成立する置き場の組がない",
                "edit_cap": "1 案の編集数（2 操作）では作れないが、複数の案を重ねれば作れる", "search_truncated": "候補の探索が打ち切られた", "rejected_by_conflict": "候補はあるが、他者の条件との競合で選ばれない（候補集合の性質ではない。ここでは判定しない）"},
    "candidate_check": "初期配置 P000 からの 1 案（2 操作まで）の候補（CS0・CS1）を列挙し、評価側の測定で、各項目を初期配置より改善する候補の数を数える。方式の採点・選択は行わない",
    "extension_rule": "主要な検証対象が候補集合の制約で成立しない時だけ、公開環境に基づく最小限の拡張を検討する。具体的な理想配置・折衷案を候補に埋め込まない。評価関数を調整しない。今回は検討と成立の確認までで、統制比較の候補集合（CS0・CS1）は変えない",
    "criteria": ["班の資料の説明文から、評価側の語の規則で主要な希望の項目を読み、1〜4 班（実資料由来）と 5〜7 班（AI 合成案）を分けて数える", "3 つの主要な希望について、物体・評価・編集操作・候補の有無を CS0 と CS1 で分けて判定する",
                 "屋根の下の交流空間: 机の置き場 × 屋根の置き場の全ての組で、机を覆える組の数を数える（成立しない理由を置き場不足・編集上限と分ける）", "芝生と舗装の両立: 中央の芝生と中央の舗装がともに正になる候補の数を CS0 と CS1 で数える",
                 "ステージと中央広場: 位置（中央に置く）と関係（中央とつながる）を分けて候補の数を数える", "候補の探索の打切りがない", "最小限の拡張の案（屋根の格子の置き場の下に机と向かい合うベンチの置き場を足す）が、公開環境の規則だけで成立するかを確かめる（採用しない）"],
}


def _enum_p000(cs):
    import spatial_step2_pw_v19_cf as CF
    return CF.enumerate_cell(0, cs, [])


def cmd_envchk(a):
    M.conditions("V19-5_env", ENV_COND)
    with M.Unit("V19-5_env", files=FILES_E, impl_files=IMPL_E[:1], implemented="主要な希望の候補の有無の確認（評価側）と、最小限の拡張の成立の確認") as u:
        import spatial_step2_pw_v19_cf as CF
        from plaza_backend.consensus_w12 import objects12 as O12
        crit, out = {}, {}
        spec, sc, Mz = env_scene()
        st0 = sc.initial_state()
        # ---- ① 班の資料（評価側だけが読む）
        gdir = V.ROOT / ("doc/ideal" + "_image/sakaiminami")
        pub, ev = {}, {}
        wish_of_cat = {"covered_social": ("covered_social_spots", "covered_seats", "social_spots", "roof_count", "table_count"), "lawn_paving": ("lawn_area", "surf_paved"), "stage_center": ("stage_center_link", "stage_count")}
        for g in range(1, 8):
            d = V.load(gdir / f"group{g}.json")
            f = E19.focus_public19([{"utterance_id": f"G{g}-{i}", "person": "G", "round": "round0", "text": s_ + "。"} for i, s_ in enumerate(d.get("description", "").replace("\n", "。").split("。")) if s_.strip()], "G", 0)
            items = sorted({(w["item"], w.get("scope")) for w in f.get("wishes") or []}, key=str)
            cats = {k: sorted({it for it, _ in items if it in v}) for k, v in wish_of_cat.items()}
            meas = [(it, sc_) for it, sc_ in items if Mz.value(st0, it, sc_) is not None]
            pub[f"group{g}"] = {"source": "実資料由来（ワークショップ資料）" if g <= 4 else "AI 合成案", "n_items_by_word_rule": len(items), "n_measurable_in_E13": len(meas), "main_wish_categories": {k: len(v) for k, v in cats.items()}}
            ev[f"group{g}"] = {"items": [f"{it}@{sc_}" for it, sc_ in items], "not_measurable": [f"{it}@{sc_}" for it, sc_ in items if (it, sc_) not in meas], "categories": cats}
        scenes = {"1x3": ["group1", "group3"], "1x5": ["group1", "group5"], "3x4（回帰）": ["group3", "group4"]}
        out["groups"] = pub
        out["scenes"] = {k: {"groups": v, "sources": [pub[g]["source"] for g in v], "main_wish_categories": {c: sum(pub[g]["main_wish_categories"][c] for g in v) for c in wish_of_cat}} for k, v in scenes.items()}
        crit["班の資料の説明文から、評価側の語の規則で主要な希望の項目を読み、1〜4 班（実資料由来）と 5〜7 班（AI 合成案）を分けて数える"] = len(pub) == 7 and [pub[f"group{g}"]["source"][:2] for g in range(1, 8)] == ["実資"] * 4 + ["AI"] * 3
        # ---- ② 候補の有無（P000 からの 1 案。CS0・CS1）
        cdir = EVAL_DIR / "envchk"
        cdir.mkdir(parents=True, exist_ok=True)
        cp = cdir / "cache_p000_candidates.json"
        items_all = sorted({x for v in MAIN_WISHES.values() for x in v["items"]}, key=str)
        if cp.exists():
            tab = V.load(cp)
        else:
            c0, cx0, m0 = CF.enumerate_cell(0, "CS0", [])
            c1, cx1, m1 = CF.enumerate_cell(0, "CS1", [])
            M1 = EV14.Measurer(cx1["scene"], V.fixed_scopes(), V.surface_model(cx1["scene"]))
            k0 = {CS.op_sig(c) for c in c0}
            rows = []
            for c in c1:
                st = CF.strip_variants(c["state"])
                rows.append({"in_cs0": CS.op_sig(c) in k0, "n_edits": c["n_edits"], "v": [M1.value(st, it, sc_) for it, sc_ in items_all]})
            base = [M1.value(CF.strip_variants(cx1["props"]["P000"]["state"]), it, sc_) for it, sc_ in items_all]
            tab = {"items": [f"{it}@{sc_}" for it, sc_ in items_all], "base": base, "rows": rows, "cells": {"CS0": m0, "CS1": m1}}
            V.jdump(cp, tab)
        ix = {n: i for i, n in enumerate(tab["items"])}
        cand = {}
        for n, i in ix.items():
            b = tab["base"][i]
            cand[n] = {"base": b, "measurable": b is not None, **{cs: {"n": sum(1 for r in tab["rows"] if cs == "CS1" or r["in_cs0"]), "n_improving": sum(1 for r in tab["rows"] if (cs == "CS1" or r["in_cs0"]) and r["v"][i] is not None and b is not None and r["v"][i] > b + 1e-9),
                                                                    "max": max((r["v"][i] for r in tab["rows"] if (cs == "CS1" or r["in_cs0"]) and r["v"][i] is not None), default=None)} for cs in ("CS0", "CS1")}}
        out["candidates_from_P000"] = {"cells": {cs: {q: tab["cells"][cs].get(q) for q in ("n", "set_hash", "truncated", "n_single_ops", "excluded")} for cs in ("CS0", "CS1")}, "by_item": cand}
        crit["候補の探索の打切りがない"] = all(not tab["cells"][cs].get("truncated") for cs in ("CS0", "CS1"))
        # ---- ③ 屋根の下の交流空間: 机 × 屋根の置き場の組
        tslots = [s for s in spec["slots"] if s.get("for_type") == "table"]
        rslots = [s for s in spec["slots"] if s.get("for_type") == "roof"]
        n_pair = n_valid = n_cov = 0
        for t in tslots:
            for r in rslots:
                n_pair += 1
                res = P13.apply13(sc, st0, [V.add(t["id"], "table"), V.add(r["id"], "roof")])
                if not res["ok"]:
                    continue
                n_valid += 1
                n_cov += int((Mz.value(res["state"], "covered_tables", None) or 0) > 0)
        meta = K.H.env_cfg(["X", "Y"], "E13_base", 4, None)[1]
        out["covered_social"] = {"n_table_slots": len(tslots), "n_roof_slots": len(rslots), "pairs": n_pair, "pairs_geometry_valid": n_valid, "pairs_table_covered": n_cov, "roof_slot_generation": {k: v for k, v in (meta.get("roof") or {}).items() if k in ("by_family", "rejected")},
                                 "class": "slot_shortage" if n_cov == 0 else "edit_cap",
                                 "why": "机の置き場（既存のベンチの置き場の正面）に屋根を重ねる置き場（roof_table）は、既存の木からの離隔（2 m）と除外する用途で全て落ちる（rejected の roof_table:*）。格子・ベンチ上の屋根の置き場は机の置き場を覆わない",
                                 "covered_seats": "屋根の下の席（ベンチだけ）は候補がある", "needs_ops": "屋根 1・机 1・向かい合うベンチ 2 の 4 操作（1 案 2 操作まで → 2 案以上）"}
        crit["屋根の下の交流空間: 机の置き場 × 屋根の置き場の全ての組で、机を覆える組の数を数える（成立しない理由を置き場不足・編集上限と分ける）"] = n_pair == len(tslots) * len(rslots) and n_pair > 0
        # ---- ④ 芝生と舗装の両立
        iL, iP = ix["lawn_area@中央"], ix["surf_paved@中央"]
        both = {cs: sum(1 for r in tab["rows"] if (cs == "CS1" or r["in_cs0"]) and (r["v"][iL] or 0) > 0 and (r["v"][iP] or 0) > 0) for cs in ("CS0", "CS1")}
        paved = {cs: sum(1 for r in tab["rows"] if (cs == "CS1" or r["in_cs0"]) and (r["v"][iP] or 0) > 0) for cs in ("CS0", "CS1")}
        jL, jP = ix["lawn_area@None"], ix["surf_paved@None"]
        both_site = {cs: sum(1 for r in tab["rows"] if (cs == "CS1" or r["in_cs0"]) and (r["v"][jL] or 0) > 0 and (r["v"][jP] or 0) > 0) for cs in ("CS0", "CS1")}
        gain_both = {cs: sum(1 for r in tab["rows"] if (cs == "CS1" or r["in_cs0"]) and r["v"][iL] is not None and r["v"][iP] is not None and r["v"][iL] > (tab["base"][iL] or 0) + 1e-9 and r["v"][iP] > (tab["base"][iP] or 0) + 1e-9) for cs in ("CS0", "CS1")}
        out["lawn_paving"] = {"center_lawn_and_center_paved_both_positive": both, "site_lawn_and_site_paved_both_positive": both_site, "center_lawn_and_center_paved_both_improved_from_base": gain_both, "center_paved_positive": paved, "base": {"lawn_area@中央": tab["base"][iL], "surf_paved@中央": tab["base"][iP]},
                              "class": {cs: ("supported" if both[cs] else "slot_shortage（形の候補の組がない）") for cs in ("CS0", "CS1")}, "note": "初期配置 P000（芝生は最大の形）からの 1 案。舗装の形と芝生の形の両方の切替は 2 操作"}
        crit["芝生と舗装の両立: 中央の芝生と中央の舗装がともに正になる候補の数を CS0 と CS1 で数える"] = all(isinstance(both[cs], int) for cs in both)
        # ---- ⑤ ステージ
        st_, sts = stage_states(spec, sc)
        out["stage_center"] = {"n_stage_slots": len(sts), "position_in_center": sum(1 for _, s in sts if Mz.value(s, "stage_count", "中央") > 0), "linked_to_center": sum(1 for _, s in sts if Mz.value(s, "stage_center_link", None) > 0),
                               "class": {"position_center": "slot_shortage（中央の範囲にステージの置き場がない）", "link_center": "supported"}}
        crit["ステージと中央広場: 位置（中央に置く）と関係（中央とつながる）を分けて候補の数を数える"] = out["stage_center"]["position_in_center"] == 0 and out["stage_center"]["linked_to_center"] == 7
        table = {}
        for k, v in MAIN_WISHES.items():
            rows = {}
            for it, sc_ in v["items"]:
                n = f"{it}@{sc_}"
                c = cand[n]
                rows[n] = {"measurable": c["measurable"], "CS0_improving": c["CS0"]["n_improving"], "CS1_improving": c["CS1"]["n_improving"],
                           "class": {cs: ("unevaluable" if not c["measurable"] else "supported" if c[cs]["n_improving"] else "no_candidate_in_one_proposal") for cs in ("CS0", "CS1")}}
            table[k] = {"label": v["label"], "object_types_available": {t: bool(((spec.get("edit_permission") or {}).get("types") or {}).get(t, {}).get("add")) for t in v["objects"]}, "items": rows}
        out["support_table"] = table
        crit["3 つの主要な希望について、物体・評価・編集操作・候補の有無を CS0 と CS1 で分けて判定する"] = len(table) == 3 and all(r["measurable"] for t in table.values() for r in t["items"].values())
        # ---- ⑥ 最小限の拡張の案（採用しない）: 屋根の格子の置き場の下に、机と向かい合うベンチの置き場を足す（公開環境の寸法の規則だけ）
        import copy as _cp
        tg = O12.SET["table"]
        off = tg.get("offset_m", 1.6)
        ext_ok, ext_rows = 0, []
        for r in [s for s in rslots if s["family"] == "roof_grid"]:
            extra = [{"id": f"XT_{r['id']}", "x": r["x"], "z": r["z"], "yaw_deg": 0.0, "for_type": "table", "family": "table_under_roof19", "near_tree": False}]
            for name, dx, dz in (("E", off, 0.0), ("W", -off, 0.0), ("N", 0.0, off), ("S", 0.0, -off)):
                for yaw in (0.0, 90.0, 180.0, 270.0):
                    fx, fz = O12.forward(yaw)
                    if fx * (-dx) + fz * (-dz) > 0.99 * off:                    # 机の方を向く向きだけ
                        extra.append({"id": f"XB_{r['id']}_{name}", "x": round(r["x"] + dx, 3), "z": round(r["z"] + dz, 3), "yaw_deg": yaw, "for_type": "bench", "family": "facing_under_roof19", "near_tree": False})
            sp2 = _cp.deepcopy(spec)
            sp2["slots"] = sp2["slots"] + extra
            sc2 = G13.Scene13(sp2)
            M2 = EV14.Measurer(sc2, V.fixed_scopes(), V.surface_model(sc2))
            s0 = sc2.initial_state()
            best, why = 0.0, None
            r1 = P13.apply13(sc2, s0, [V.add(r["id"], "roof"), V.add(f"XT_{r['id']}", "table")])
            if not r1["ok"]:
                why = f"roof+table:{r1['failure']}"
            else:
                for a_, b_ in (("E", "W"), ("N", "S")):
                    ids = [f"XB_{r['id']}_{a_}", f"XB_{r['id']}_{b_}"]
                    if not all(any(x["id"] == i for x in extra) for i in ids):
                        continue
                    r2 = P13.apply13(sc2, r1["state"], [V.add(ids[0], "bench"), V.add(ids[1], "bench")])
                    if r2["ok"]:
                        best = max(best, M2.value(r2["state"], "covered_social_spots", None) or 0.0)
                    else:
                        why = f"benches:{r2['failure']}"
            ext_ok += int(best > 0)
            ext_rows.append({"roof_slot": r["id"], "covered_social_spots": best, "failure": None if best > 0 else why})
        out["extension_candidate"] = {"rule": f"屋根の格子の置き場（{len(ext_rows)} か所）の中心に机の置き場、机から {off} m の東西・南北に机を向くベンチの置き場を足す。屋根 1・机 1（1 案目）→ ベンチ 2（2 案目）の 4 操作", "n_roof_grid_slots": len(ext_rows), "n_slots_where_constructible": ext_ok,
                                      "rows": ext_rows, "status": "検討だけ（未採用）。統制比較の候補集合（CS0・CS1）には入れていない。自然対話で屋根の下の交流空間を検証対象にするなら、実行の前に候補集合として固定する（判断事項）",
                                      "not_done": "理想配置・折衷案の埋め込み、評価関数の調整、大規模な物体の追加"}
        crit["最小限の拡張の案（屋根の格子の置き場の下に机と向かい合うベンチの置き場を足す）が、公開環境の規則だけで成立するかを確かめる（採用しない）"] = len(ext_rows) > 0
        u.criteria = crit
        u.save_eval("envchk/v5_group_items.json", M.head("V19-5_env", "group_items_evaluator_only", FILES_E, groups=ev))
        doc = M.head("V19-5_env", "public_env_candidate_check", FILES_E, criteria=crit, **out,
                     summary={"covered_social": f"置き場不足（机 {len(tslots)} × 屋根 {len(rslots)} の {n_pair} 組のうち机を覆える組 {n_cov}）。拡張の案では {ext_ok}/{len(ext_rows)} か所で成立（2 案で 4 操作）",
                              "lawn_paving": f"中央の芝生と中央の舗装がともに正の候補: CS0 {both['CS0']}・CS1 {both['CS1']}。敷地全体で芝生と舗装がともに正の候補: CS0 {both_site['CS0']}・CS1 {both_site['CS1']}（P000 からの 1 案）", "stage_center": "中央に置く: 置き場なし（0/14）。中央とつながる: 7/14"},
                     unverified=["班の組ごとの公開環境（今回も共通の E13_base）", "2 案以上を重ねた到達可能性の全列挙（屋根の下の交流空間は構成の確認だけ）", "他者との競合による不採用（方式の選択の結果で、候補集合の性質ではない）"])
        u.save("v5/v5_env.json", doc)
        u.findings = [doc["summary"]["covered_social"], doc["summary"]["lawn_paving"], doc["summary"]["stage_center"], f"基準 {sum(crit.values())}/{len(crit)}"]
        u.unverified = doc["unverified"]
        M.show(crit)
        print(json.dumps(doc["summary"], ensure_ascii=False))
        print(json.dumps(out["scenes"], ensure_ascii=False)[:800])
        print(json.dumps({k: {n: (r["CS0_improving"], r["CS1_improving"]) for n, r in t["items"].items()} for k, t in table.items()}, ensure_ascii=False))


COMMANDS["envchk"] = cmd_envchk
