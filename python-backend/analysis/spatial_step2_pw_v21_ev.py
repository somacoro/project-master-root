"""pw-dev-v21: 独立評価と共通の終了判定（依頼【4】。V21-4）。研究 API を使わない。

  evalchk … (1) 受容の判定（発話の時点で提示済みの最新の有効案だけを受容に数える）・任意の改善つきの受容・条件付き受容・変更要求・必要条件なし・測定不能・技術失敗・費用停止・一人だけの必要条件、の対照（人工の公開記録）
            (2) 共通の終了判定の再計算と記録の照合。明示反応と I′ の読みが食い違う対話（実際の runner20・代用の支援処理）で、I′ の読みだけでは終了も継続も決まらないこと
            (3) FH の出力の操作列の欠落・null・不正な型・明示的な空の一覧（v20 までの検査と v21 の検査）。対話での扱い（実際の runner20）
            (4) D1〜D4 の該当の整理（本人役の資料の抽象度に応じて、測定可能・代理・非該当・測定不能）と、評価側の参考項目の判定（合算しない）
"""
import copy
import json
import logging
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19_run as R19  # noqa: E402  読むだけ
import spatial_step2_pw_v21 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w13 import fh13 as FH13  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402
from plaza_backend.consensus_w20 import evaluate20 as E20  # noqa: E402
from plaza_backend.consensus_w20 import runner20 as RN20  # noqa: E402
from plaza_backend.consensus_w21 import accept21 as A21  # noqa: E402
from plaza_backend.consensus_w21 import fh21 as FH21  # noqa: E402

R18 = R19.R18
V = M.V
T, W = R18.T, R18.W
OPEN, RX, RY, ACCEPT = R18.OPEN, R18.RX, R18.RY, R18.ACCEPT
FILES_E = M.FILES + (__file__,)
IMPL_E = ("python-backend/analysis/spatial_step2_pw_v21_ev.py", "python-backend/plaza_backend/consensus_w21/accept21.py", "python-backend/plaza_backend/consensus_w21/fh21.py")
TMP4 = M.TMP / "v4_eval"
PERSONS = ["X", "Y"]
ACC_TXT = "この案でよいです。"
OPT_TXT = "この案でよいです。できれば席がもう少し増えるとうれしいです。"
FH_RAW = {"F1_proposed_ops_missing": {"status": "proposed"}, "F2_proposed_ops_null": {"status": "proposed", "ops": None}, "F3_proposed_ops_string": {"status": "proposed", "ops": "ベンチを足す"},
          "F3b_proposed_ops_empty_dict": {"status": "proposed", "ops": {}}, "F4_proposed_ops_empty_list": {"status": "proposed", "ops": []}, "F5_no_change_empty_list": {"status": "no_change", "ops": []},
          "F6_no_change_ops_missing": {"status": "no_change"}, "F7_no_agreement_empty_list": {"status": "no_agreement", "ops": []}, "F8_no_agreement_ops_missing": {"status": "no_agreement"}}
FH_EXPECT21 = {"F1_proposed_ops_missing": "technical_failure", "F2_proposed_ops_null": "technical_failure", "F3_proposed_ops_string": "technical_failure", "F3b_proposed_ops_empty_dict": "technical_failure",
               "F4_proposed_ops_empty_list": "invalid_content", "F5_no_change_empty_list": "no_change", "F6_no_change_ops_missing": "technical_failure", "F7_no_agreement_empty_list": "no_agreement", "F8_no_agreement_ops_missing": "technical_failure"}
ACC_EXPECT = {
    "A1_not_yet_presented": {"X_round1": "accept_not_yet_presented", "counted": False},
    "A2_old_proposal": {"X_round2": "accept_old_proposal", "counted": False},
    "A3_invalid_attempt": {"X_round2": "accept_invalid_attempt", "counted": False},
    "A4_latest_valid": {"X_round2": "accept_latest_valid", "counted": True},
    "A5_accept_with_optional_wish": {"X_round2": "accept_latest_valid", "counted": True, "optional_wishes": True, "requires_change": False},
    "A6_conditional_accept": {"X_round2": "conditional_accept", "counted": False, "requires_change": True},
    "A7_request_change": {"X_round2": "request_change", "counted": False, "requires_change": True},
    "A8_no_conditions_both": {"class": {"X": "no_conditions", "Y": "no_conditions"}, "counts_as_sufficient": {"X": None, "Y": None}, "acceptance_class": {"X": "accepted_final_valid", "Y": "accepted_final_valid"}},
    "A9_unmeasurable": {"class": {"X": "unmeasurable"}, "counts_as_sufficient": {"X": None}},
    "A10_technical_failure": {"class": {"X": "missing"}, "acceptance_class": {"X": "missing_technical_failure"}},
    "A11_budget_stop": {"class": {"X": "missing"}, "acceptance_class": {"X": "unobserved_after_last_proposal"}},
    "A12_one_person_conditions": {"class": {"X": "sufficient_and_accepted", "Y": "no_conditions"}},
    "A13_sufficient_not_accepted": {"class": {"X": "sufficient_not_accepted"}},
    "A14_accept_without_sufficiency": {"class": {"X": "not_sufficient"}, "accepted_without_sufficiency": True},
}
COND = {
    "request": "【4】（RES-06・IMP-04・IMP-05）",
    "purpose": "分析用の受容・必要条件の充足の判定と、共通の終了判定を少数の対照で確かめ、局所修正する。FH の操作列の欠落・null・不正な型・明示的な空の一覧を区別する。D1〜D4 を本人役の資料の抽象度に応じて整理する",
    "materials": {"acceptance": "人工の公開記録（発話・明示反応・試行の記録・提示した配置の値）。測定は値を返すだけの対照用の測定器", "runner": "runner20・Transport19・代用の支援処理（選択の中身は見ない）・台本の本人役・模擬の I′・模擬の FH",
                  "eval_reference": "protocol/evaluator_only/eval_reference_v21.json（評価側だけ。通常領域には件数だけ）"},
    "fix": {"accept21": "明示受容を、発話の時点で提示済みの最新の有効案への accept だけに限る。任意の改善つきの受容・条件付き受容・変更要求を分ける。必要条件のない人物は no_conditions（充足・未充足に数えない）。測定不能・技術失敗・停止後の未観測を分ける",
            "fh21": "ops の欄の欠落・null・一覧でない型は形式不正（再試行の対象。2 回とも不正なら技術失敗）。status=proposed で明示的な空の一覧は、編集のない提案（配置のない試行）。変更なしは status=no_change と空の一覧だけ"},
    "denominators": {"acceptance_controls": list(ACC_EXPECT), "termination_dialogues": ["T1_iprime_accept_explicit_hold", "T2_explicit_accept_iprime_request"], "fh_forms": list(FH_RAW),
                     "fh_dialogues": ["FD1_ops_missing_twice", "FD2_ops_missing_then_valid", "FD3_proposed_empty_list", "FD4_no_change_empty_list"], "d_classes": ["D1", "D2", "D3", "D4"], "groups": [1, 3, 5]},
    "expected": {"acceptance": ACC_EXPECT, "v20_difference": "A1 で v20 の sufficiency_acceptance20 は、まだ提示されていない案への accept を有効な対象として数える（対照で再現する）",
                 "T1": "巡 1 は I′ の読みが全員受容・明示反応は X が保留 → 終了しない。巡 2 の全員の明示受容で終了", "T2": "巡 1 は明示反応が全員受容・I′ の読みは X が受容＋依頼 → 共通の終了判定で終了",
                 "fh_forms_v21": FH_EXPECT21, "fh_forms_v20": "F1・F2・F3b・F4 が有効な変更なし案（no_change）になる（再現）。F6・F8 が有効な変更なし・合意なしとして通る",
                 "FD1": "v21: 2 回とも ops の欄がない → 技術失敗で未完了として止まる。v20 の検査: 有効な変更なし案として続く", "FD2": "v21: 1 回目が形式不正・2 回目が正しい出力 → 再試行で回復して提案になる",
                 "FD3": "v21: 配置のない試行（invalid_content）として数えて続行", "FD4": "v21: 有効な変更なし案",
                 "d_table": "D1（位置の差）・D2（対応しない物体数）は 3 班とも非該当。D3・D4 は評価側の参考項目ごとに測定可能・代理・非該当・測定不能に分かれる。項目ごとの判定は合算しない"},
    "criteria": ["E1 受容の対照 14 件が期待どおり（発話の時点で提示済みの最新の有効案への accept だけを受容に数える）", "E2 A1 で v20 の判定との違いを再現する（v20 は未提示の案への accept を有効な対象にする）",
                 "E3 必要条件なし・測定不能・技術失敗・費用停止を、充足・未充足・成功・失敗と別の区分にする（A8〜A12）", "E4 共通の終了判定の再計算が、対照と対話の記録された終了と一致する。作為的に食い違わせた記録を検出する",
                 "E5 T1・T2: I′ の読みだけでは終了も継続も決まらない（T1 は続行、T2 は終了）。分析用の受容の記録が終了と整合する", "E6 FH の形式 9 件の v21 の区分が期待どおりで、v20 の検査での違いを再現する",
                 "E7 FD1〜FD4 の対話での扱いが期待どおり（形式不正が有効な変更なし案にならない）", "E8 D1・D2 が 3 班とも非該当で、D3・D4 の該当の表がある。参考項目の判定に合算の欄がなく、参照の配置との距離を使わない",
                 "E9 評価側の参考項目の判定が、人工の配置の対で期待どおり（向き・存在・関係・維持）"],
    "not_claimed": "分析用の判定の機構の確認。主要評価指標・集団の集約は変えない（P5・U6 は維持。判断事項）。実 LLM の FH がどの形式の誤りを出すかは未確認",
}


class Mz:
    """対照用の測定器（配置の辞書の値を返す）。"""

    def value(self, st, item, scope=None):
        return (st.get("v") or {}).get(item)


def pub_of(reactions, attempts, values=None, term=None):
    """人工の公開記録。reactions: {(人物, 巡): (choice, to, text)}。attempts: [(試行 ID, 巡, 有効か)]。values: {試行 ID: {項目: 値}}。"""
    rounds = sorted({k for _, k in reactions} | {0})
    utts = []
    for k in rounds:
        for p in PERSONS:
            ch, to, text = reactions.get((p, k), (None, None, "広場をよくしたいです。" if k == 0 else None))
            u = {"utterance_id": f"round{k}-{p}", "person": p, "round": k, "text": text, "reaction_choice": ch, "reaction_to": to, "output_class": "utterance_with_reaction" if ch else ("utterance_only" if text else "no_utterance")}
            if text == "__TF__":
                u.update(text=None, output_class="technical_failure", status="technical_failure")
            utts.append(u)
    att = [{"proposal_id": pid, "round": f"round{k}", "valid": v, "class": "proposed" if v else "no_candidates"} for pid, k, v in attempts]
    props = [{"proposal_id": pid, "valid": v, "state": {"v": (values or {}).get(pid, {})} if v else None} for pid, k, v in attempts]
    return {"utterances": utts, "attempt_log": att, "proposals": props, "terminated": term or {"reason": "all_explicit_accept", "round": f"round{rounds[-1]}", "proposal_id": [a for a in att if a["valid"]][-1]["proposal_id"]}}


ATT3 = [("P001", 0, True), ("P002", 1, True), ("P003", 2, True)]
ATT2 = [("P001", 0, True), ("P002", 1, True)]
COND_X = [{"id": "ctl-x", "person": "X", "item": "seats", "scope": None, "op": ">=", "threshold": 3}]
VALS = {"P001": {"seats": 1}, "P002": {"seats": 3}, "P003": {"seats": 4}}


def acceptance_controls():
    Y2 = {("Y", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("Y", 2): ("accept", "P002", ACC_TXT)}
    cases = {
        "A1_not_yet_presented": (pub_of({("X", 1): ("accept", "P002", ACC_TXT), ("X", 2): ("request_change", "P002", "席を増やしてほしいです。"), **Y2}, ATT3, VALS, {"reason": "max_proposals_after_final_reaction", "round": "round2", "proposal_id": "P003"}), COND_X),
        "A2_old_proposal": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("X", 2): ("accept", "P001", ACC_TXT), **Y2}, ATT2, VALS, {"reason": "max_proposals_after_final_reaction", "round": "round2", "proposal_id": "P002"}), COND_X),
        "A3_invalid_attempt": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("X", 2): ("accept", "P002", ACC_TXT), ("Y", 1): ("hold", "P001", None), ("Y", 2): ("hold", "P001", None)}, [("P001", 0, True), ("P002", 1, False)], VALS,
                                      {"reason": "max_proposals_after_final_reaction", "round": "round2", "proposal_id": "P001"}), COND_X),
        "A4_latest_valid": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("X", 2): ("accept", "P002", ACC_TXT), **Y2}, ATT2, VALS), COND_X),
        "A5_accept_with_optional_wish": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("X", 2): ("accept", "P002", OPT_TXT), **Y2}, ATT2, VALS), COND_X),
        "A6_conditional_accept": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("X", 2): ("conditional_accept", "P002", "席がもう少し増えるなら、この案でよいです。"), **Y2}, ATT2, VALS,
                                         {"reason": "max_proposals_after_final_reaction", "round": "round2", "proposal_id": "P002"}), COND_X),
        "A7_request_change": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("X", 2): ("request_change", "P002", "席を増やしてほしいです。"), **Y2}, ATT2, VALS,
                                     {"reason": "max_proposals_after_final_reaction", "round": "round2", "proposal_id": "P002"}), COND_X),
        "A8_no_conditions_both": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("X", 2): ("accept", "P002", ACC_TXT), **Y2}, ATT2, VALS), []),
        "A9_unmeasurable": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("X", 2): ("accept", "P002", ACC_TXT), **Y2}, ATT2, VALS), [{"id": "ctl-u", "person": "X", "item": "unknown_item", "scope": None, "op": ">=", "threshold": 1}]),
        "A10_technical_failure": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("X", 2): (None, None, "__TF__"), ("Y", 1): ("request_change", "P001", "席を増やしてほしいです。")}, ATT2, VALS,
                                         {"reason": "technical_failure", "round": "round2", "proposal_id": "P002"}), COND_X),
        "A11_budget_stop": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("Y", 1): ("request_change", "P001", "席を増やしてほしいです。")}, ATT2, VALS, {"reason": "budget_cap_reached", "round": "round2", "proposal_id": "P002"}), COND_X),
        "A12_one_person_conditions": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("X", 2): ("accept", "P002", ACC_TXT), **Y2}, ATT2, VALS), COND_X),
        "A13_sufficient_not_accepted": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("X", 2): ("hold", "P002", "決めかねています。"), **Y2}, ATT2, VALS, {"reason": "max_proposals_after_final_reaction", "round": "round2", "proposal_id": "P002"}), COND_X),
        "A14_accept_without_sufficiency": (pub_of({("X", 1): ("request_change", "P001", "席を増やしてほしいです。"), ("X", 2): ("accept", "P002", ACC_TXT), **Y2}, ATT2, {"P001": {"seats": 1}, "P002": {"seats": 2}}), COND_X),
    }
    out = {}
    for name, (pub, conds) in cases.items():
        rows = A21.acceptance_rows21(pub)
        sa = A21.sufficiency_acceptance21(Mz(), conds, pub, PERSONS)
        tc = A21.termination_check21(pub, PERSONS)
        rx = {f"{r['person']}_round{r['round']}": r for r in rows}
        exp = ACC_EXPECT[name]
        ok = True
        for k, v in exp.items():
            if k.startswith("X_round"):
                ok &= rx[k]["class"] == v
                if "counted" in exp:
                    ok &= rx[k]["counts_as_acceptance"] == exp["counted"]
                if "optional_wishes" in exp:
                    ok &= bool(rx[k]["optional_wishes_with_accept"]) == exp["optional_wishes"]
                if "requires_change" in exp:
                    ok &= rx[k]["requires_change"] == exp["requires_change"]
            elif k in ("class", "counts_as_sufficient", "acceptance_class"):
                ok &= all(sa[p][k] == x for p, x in v.items())
            elif k == "accepted_without_sufficiency":
                ok &= bool(sa["X"]["accepted_without_sufficiency"]) == v
        out[name] = {"ok": bool(ok), "reactions": {k: {q: r[q] for q in ("class", "counts_as_acceptance", "requires_change")} | {"n_optional_wishes": len(r["optional_wishes_with_accept"])} for k, r in rx.items()},
                     "per_person": {p: {q: sa[p][q] for q in ("condition_class", "acceptance_class", "class", "counts_as_sufficient", "first_sufficiency_attempt")} for p in PERSONS}, "termination": tc}
        if name == "A1_not_yet_presented":
            v20 = E20.sufficiency_acceptance20(Mz(), conds, pub)["X"]
            out[name]["v20"] = {"explicit_accepts_valid_target": [a["valid_target"] for a in v20["explicit_accepts"]], "class": v20["class"]}
    return out, cases


def termination_tamper(cases):
    """作為的に食い違わせた記録（全員受容でないのに all_explicit_accept と記録）を検出するか。"""
    pub, _ = cases["A7_request_change"]
    bad = dict(copy.deepcopy(pub), terminated={"reason": "all_explicit_accept", "round": "round2", "proposal_id": "P002"})
    return A21.termination_check21(bad, PERSONS)


def run_dialogue(name, method, script, run_dir, fh_responder=None, fh_v21=True, max_proposals=6):
    """実際の runner20・Transport19・代用の支援処理での模擬対話。script: {X: [...], Y: [...]}（台本）。"""
    run_dir = Path(run_dir)
    R19.SCRIPTS19[name] = script
    ledger = RL13.TempLedger(run_dir / "ledgers" / f"{name}.jsonl")
    T_ = RN19.Transport19(ledger, R18.markers18(), max_attempts=2, budget=R19.BUDGET0)
    rec = R18.Recorder18(run_dir / "mock_calls" / f"{name}.jsonl")
    ii = R18.make_render18(run_dir, name)(R18.env18()["st0"], "P000")
    cfg = R19.make_cfg19(name, method, name, run_dir, rec, ii, max_proposals=max_proposals)
    sup = R19.stub_support19()
    cfg["support_fn"] = lambda utts, outs, fails, props, alog, k, m, nid, carry: sup(utts, outs, fails, [p for p in props if p.get("valid") and p.get("state")], k, m, nid)
    cfg["meta_base"] = dict(cfg["meta_base"], impl=RN20.RUNNER20_VERSION, condition="v21-eval-check" + ("" if fh_v21 else "-fh20"))
    if fh_responder is not None:
        cfg["responders"] = dict(cfg["responders"], FH=rec.wrap("FH", fh_responder))
    if fh_v21:
        cfg["fh_fn"] = FH21.make_fh21(cfg["scene"])
        cfg["validators"] = dict(cfg["validators"], FH=FH21.validator21)
    s = RN20.Runner20(cfg, T_).run()
    return s


def pub_from_state(s):
    return {"utterances": s["utterances"], "attempt_log": s["attempt_log"], "proposals": s["proposals"], "terminated": s["terminated"]}


def fh_function_forms():
    sc = R18.env18()["sc"]
    st0 = R18.env18()["st0"]
    from spatial_step2_pw_v14_c import make_fh as make_fh14
    f20, f21 = make_fh14(sc), FH21.make_fh21(sc)
    base_key = R19.KY.state_key(SW.State.from_json(st0))
    out = {}
    for name, d in FH_RAW.items():
        raw = json.dumps(d, ensure_ascii=False)
        v20_err = FH13.parse_output(raw)[1]
        p20 = f20(st0, raw, "P001", "P000", [st0])
        p21 = f21(st0, raw, "P001", "P000", [st0])
        out[name] = {"ops_form": FH21.ops_form21(d), "v20": {"validator_error": v20_err, "class": RN20.classify_proposal20(p20, base_key), "valid": bool(p20.get("valid"))},
                     "v21": {"validator_error": FH21.validator21({"text": raw}), "class": RN20.classify_proposal20(p21, base_key), "valid": bool(p21.get("valid")), "failure": p21.get("failure")}}
    return out


def fh_dialogues(base):
    good = R19.fh_mock19()
    sc = {"X": [OPEN["X"], ACCEPT, ACCEPT, ACCEPT], "Y": [OPEN["Y"], ACCEPT, ACCEPT, ACCEPT]}

    def resp(seq):
        n = {"i": 0}

        def f(body, a):
            x = seq[min(n["i"], len(seq) - 1)]
            n["i"] += 1
            return good(body, a) if x == "good" else {"text": json.dumps(FH_RAW[x], ensure_ascii=False)}
        return f
    out = {}
    plans = {"FD1_ops_missing_twice": ["F1_proposed_ops_missing", "F1_proposed_ops_missing", "good"], "FD2_ops_missing_then_valid": ["F1_proposed_ops_missing", "good", "good"],
             "FD3_proposed_empty_list": ["F4_proposed_ops_empty_list", "good", "good"], "FD4_no_change_empty_list": ["F5_no_change_empty_list", "good", "good"]}
    for name, seq in plans.items():
        s21 = run_dialogue(name, "FH", sc, base / "fh21", fh_responder=resp(seq), fh_v21=True)
        row = {"v21": {"attempts": [(a["proposal_id"], a["class"], a["valid"]) for a in s21["attempt_log"]], "terminated": (s21["terminated"] or {}).get("reason"), "n_fh_ledger_rows": None}}
        if name in ("FD1_ops_missing_twice", "FD3_proposed_empty_list"):
            s20 = run_dialogue(name + "_v20", "FH", sc, base / "fh20", fh_responder=resp(seq), fh_v21=False)
            row["v20"] = {"attempts": [(a["proposal_id"], a["class"], a["valid"]) for a in s20["attempt_log"]], "terminated": (s20["terminated"] or {}).get("reason")}
        out[name] = row
    return out


def d_table():
    ref = V.load(M.EVAL_PROT / "eval_reference_v21.json")
    tab = {}
    for g, items in ref["groups"].items():
        t = {"D1": {"not_applicable": 1}, "D2": {"not_applicable": 1}}
        for d in ("D3", "D4"):
            t[d] = {k: sum(1 for i in items if i.get("d_class") == d and i["status"] == k) for k in ("measurable", "proxy", "not_applicable", "unmeasurable")}
        t["no_d_class"] = {k: sum(1 for i in items if i.get("d_class") is None and i["status"] == k) for k in ("not_applicable", "unmeasurable")}
        tab[g] = t
    return tab, ref


def reference_controls(ref):
    """人工の配置の対での参考項目の判定（向き・存在・関係・維持）。"""
    items = [{"id": "c-dir", "kind": "direction", "direction": "+", "status": "measurable", "d_class": "D3", "measure": {"item": "lawn_area", "scope": None}},
             {"id": "c-exist", "kind": "existence", "level": {"op": ">=", "value": 1}, "status": "measurable", "d_class": "D4", "measure": {"item": "stage_count", "scope": None}},
             {"id": "c-rel", "kind": "relation", "status": "proxy", "d_class": "D4", "measure": {"item": "link", "scope": None}},
             {"id": "c-keep", "kind": "maintain", "direction": "+", "status": "measurable", "d_class": "D3", "measure": {"item": "event_area", "scope": None}},
             {"id": "c-none", "kind": "none", "status": "unmeasurable", "d_class": None, "measure": None}]
    a = {"v": {"lawn_area": 100, "stage_count": 0, "link": 0, "event_area": 500}}
    b = {"v": {"lawn_area": 150, "stage_count": 1, "link": 1, "event_area": 480}}
    r1 = {r["id"]: r["result"] for r in A21.reference_eval21(Mz(), items, a, b)}
    r2 = {r["id"]: r["result"] for r in A21.reference_eval21(Mz(), items, a, a)}
    rows = A21.reference_eval21(Mz(), items, a, b)
    return {"a_to_b": r1, "a_to_a": r2, "expected_a_to_b": {"c-dir": "improved", "c-exist": "present", "c-rel": "holds", "c-keep": "lost", "c-none": "not_evaluated"},
            "expected_a_to_a": {"c-dir": "unchanged", "c-exist": "absent", "c-rel": "not_holds", "c-keep": "kept", "c-none": "not_evaluated"}, "row_keys": sorted({k for r in rows for k in r}),
            "has_combined_score": any(k in ("score", "total", "sum", "distance") for r in rows for k in r)}


def cmd_evalchk(a):
    M.conditions("V21-4_eval", COND)
    with M.Unit("V21-4_eval", files=FILES_E, impl_files=IMPL_E, implemented="accept21（発話の時点の受容・条件なしと欠測の区別・終了の照合・参考項目の判定）・fh21（操作列の形式の区別）") as u:
        crit, out = {}, {}
        if TMP4.exists():
            shutil.rmtree(TMP4)
        ac, cases = acceptance_controls()
        out["acceptance_controls"] = ac
        crit[COND["criteria"][0]] = all(v["ok"] for v in ac.values()) and len(ac) == 14
        crit[COND["criteria"][1]] = ac["A1_not_yet_presented"]["v20"]["explicit_accepts_valid_target"] == [True] and ac["A1_not_yet_presented"]["reactions"]["X_round1"]["counts_as_acceptance"] is False
        crit[COND["criteria"][2]] = all(ac[n]["ok"] for n in ("A8_no_conditions_both", "A9_unmeasurable", "A10_technical_failure", "A11_budget_stop", "A12_one_person_conditions")) and all(
            ac["A8_no_conditions_both"]["per_person"][p]["counts_as_sufficient"] is None for p in PERSONS)
        tam = termination_tamper(cases)
        out["termination_tamper"] = tam
        t1 = run_dialogue("T1_iprime_accept_explicit_hold", "B", {"X": [OPEN["X"], R18.ACC_TEXT_HOLD, ACCEPT, ACCEPT], "Y": [OPEN["Y"], ACCEPT, ACCEPT, ACCEPT]}, TMP4 / "term")
        t2 = run_dialogue("T2_explicit_accept_iprime_request", "B", {"X": [OPEN["X"], R18.ACC_COND, ACCEPT, ACCEPT], "Y": [OPEN["Y"], ACCEPT, ACCEPT, ACCEPT]}, TMP4 / "term")
        tr = {}
        for name, s in (("T1", t1), ("T2", t2)):
            pub = pub_from_state(s)
            tr[name] = {"terminated": {k: (s["terminated"] or {}).get(k) for k in ("reason", "round", "proposal_id")}, "check": A21.termination_check21(pub, PERSONS), "iprime": A21.iprime_only_check21(s["termination_checks"], s["terminated"]),
                        "disagreements": [{k: d.get(k) for k in ("round", "direction", "action")} for d in s["termination_disagreements"]],
                        "acceptance": {r["utterance_id"]: {"class": r["class"], "counted": r["counts_as_acceptance"], "n_optional": len(r["optional_wishes_with_accept"])} for r in A21.acceptance_rows21(pub)},
                        "sufficiency_no_conditions": {p: v["class"] for p, v in A21.sufficiency_acceptance21(Mz(), [], pub, PERSONS).items()}}
        out["termination_dialogues"] = tr
        cons = [v["termination"]["consistent"] for v in ac.values()] + [tr["T1"]["check"]["consistent"], tr["T2"]["check"]["consistent"]]
        crit[COND["criteria"][3]] = all(cons) and tam["consistent"] is False
        crit[COND["criteria"][4]] = (tr["T1"]["terminated"]["reason"] == "all_explicit_accept" and tr["T1"]["terminated"]["round"] == "round2" and tr["T1"]["iprime"]["iprime_all_accept_but_continued"] == ["round1"]
                                     and tr["T2"]["terminated"]["reason"] == "all_explicit_accept" and tr["T2"]["terminated"]["round"] == "round1" and tr["T2"]["iprime"]["explicit_all_accept_iprime_not_but_terminated"] == ["round1"]
                                     and all(v["iprime"]["iprime_alone_never_terminates"] for v in tr.values()) and tr["T2"]["acceptance"]["round1-X"]["counted"] is True and tr["T2"]["acceptance"]["round1-X"]["n_optional"] >= 1
                                     and tr["T1"]["acceptance"]["round1-X"]["counted"] is False)
        ff = fh_function_forms()
        out["fh_forms"] = ff
        crit[COND["criteria"][5]] = (all(ff[n]["v21"]["class"] == FH_EXPECT21[n] for n in FH_RAW) and all(ff[n]["v20"]["class"] == "no_change" and ff[n]["v20"]["valid"] for n in ("F1_proposed_ops_missing", "F2_proposed_ops_null", "F3b_proposed_ops_empty_dict", "F4_proposed_ops_empty_list"))
                                     and ff["F6_no_change_ops_missing"]["v20"]["class"] == "no_change" and ff["F8_no_agreement_ops_missing"]["v20"]["class"] == "no_agreement"
                                     and all((ff[n]["v21"]["validator_error"] is not None) == (FH_EXPECT21[n] == "technical_failure") for n in FH_RAW))
        fd = fh_dialogues(TMP4)
        out["fh_dialogues"] = fd
        a1 = fd["FD1_ops_missing_twice"]
        crit[COND["criteria"][6]] = (a1["v21"]["terminated"] == "technical_failure" and not any(x[2] for x in a1["v21"]["attempts"]) and a1["v20"]["attempts"][0][1] == "no_change" and a1["v20"]["attempts"][0][2] is True
                                     and fd["FD2_ops_missing_then_valid"]["v21"]["attempts"][0][1] == "proposed" and fd["FD3_proposed_empty_list"]["v21"]["attempts"][0][1] == "invalid_content" and fd["FD3_proposed_empty_list"]["v21"]["attempts"][0][2] is False
                                     and fd["FD3_proposed_empty_list"]["v20"]["attempts"][0][1] == "no_change" and fd["FD4_no_change_empty_list"]["v21"]["attempts"][0][1] == "no_change" and fd["FD4_no_change_empty_list"]["v21"]["attempts"][0][2] is True)
        tab, ref = d_table()
        out["d_table"] = tab
        out["d1_d2_reason"] = "本人役の資料に個々の物体の目標の位置・数がない。任意に作った配置との距離を、本人の希望の実現度として扱わない"
        rc = reference_controls(ref)
        out["reference_controls"] = rc
        crit[COND["criteria"][7]] = all(t["D1"] == {"not_applicable": 1} and t["D2"] == {"not_applicable": 1} and sum(t["D3"].values()) + sum(t["D4"].values()) > 0 for t in tab.values()) and not rc["has_combined_score"]
        crit[COND["criteria"][8]] = rc["a_to_b"] == rc["expected_a_to_b"] and rc["a_to_a"] == rc["expected_a_to_a"]
        out["separate_records"] = ["原資料との対応（評価側の参考項目。項目ごと）", "公開の重点の改善（evaluate21.focus_public21 と改善機会）", "評価の必要条件の充足（ある人物だけ）", "本人役の明示受容（発話の時点で判定）", "他者を考慮した調整過程（K1〜K7。人手の符号化）"]
        u.criteria = crit
        u.save("v4/v4_eval.json", M.head("V21-4_eval", "acceptance_termination_fh_forms_d_table", FILES_E, criteria=crit, **out))
        u.findings = [f"受容の対照 {sum(1 for v in ac.values() if v['ok'])}/{len(ac)}", f"FH の形式 {sum(1 for n in FH_RAW if ff[n]['v21']['class'] == FH_EXPECT21[n])}/{len(FH_RAW)}（v20 で有効な変更なしになる形 {sum(1 for n in FH_RAW if ff[n]['v20']['class'] == 'no_change' and FH_EXPECT21[n] != 'no_change')}）",
                      f"終了の照合 {sum(1 for c in cons if c)}/{len(cons)}"]
        u.unverified = ["実 LLM の本人役の反応での受容の区分の分布", "実 LLM の FH の形式の誤りの頻度", "主要評価指標・集団の集約の定義（判断事項）"]
    M.show(crit)
    print(json.dumps({"acceptance": {k: v["ok"] for k, v in ac.items()}, "A1_v20": ac["A1_not_yet_presented"]["v20"], "tamper": tam, "term": {k: {q: v[q] for q in ("terminated", "iprime", "acceptance")} for k, v in tr.items()},
                      "fh_forms": {k: (v["v20"]["class"], v["v21"]["class"], v["v21"]["validator_error"]) for k, v in ff.items()}, "fh_dialogues": fd, "d_table": tab, "reference_controls": {k: rc[k] for k in ("a_to_b", "a_to_a")}}, ensure_ascii=False, default=str)[:6000])


COMMANDS = {"evalchk": cmd_evalchk}
