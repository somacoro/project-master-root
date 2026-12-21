"""pw-dev-v22【3】: 実送信前の局所修正と異常経路の対照（V22-1 ifail・V22-2 resume・V22-3 fhform・V22-4 boundary）。研究 API を使わない。

応答だけを模擬し、実施用の処理（runner22・transport22・campaign22・fh22・boundary22・control22）を通す。支援処理は代用（選択の中身は見ない）。旧い経路の再現は v21 の処理（spatial_step2_pw_v21_send.run_group21 など）をそのまま呼ぶ（v21 の保存先には書かない）。
"""
import copy
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20_turns as TU  # noqa: E402  読むだけ（台本）
import spatial_step2_pw_v22 as M  # noqa: E402
import spatial_step2_pw_v22_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w13 import fh13 as FH13  # noqa: E402
from plaza_backend.consensus_w13 import fhops13 as FO  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w21 import fh21 as FH21  # noqa: E402
from plaza_backend.consensus_w21 import send21 as SD21  # noqa: E402
from plaza_backend.consensus_w22 import boundary22 as BD  # noqa: E402
from plaza_backend.consensus_w22 import control22 as CT  # noqa: E402
from plaza_backend.consensus_w22 import fh22 as FH22  # noqa: E402

V, R18, R19, S21, PS, EN = M.V, SM.R18, SM.R19, SM.S21, SM.PS, SM.EN
FILES_F = M.FILES + (__file__, SM.__file__)
PK = "python-backend/plaza_backend/consensus_w22/"
IMPL_F = ("python-backend/analysis/spatial_step2_pw_v22_fix.py", "python-backend/analysis/spatial_step2_pw_v22_sim.py", "python-backend/analysis/spatial_step2_pw_v22_gen.py", PK + "runner22.py", PK + "transport22.py", PK + "control22.py", PK + "campaign22.py", PK + "fh22.py",
          PK + "send22.py", PK + "boundary22.py")
TMPF = M.TMP / "fix"
D = "N1x3_r1"
ONE = {"plan": [[D, ["B"]]], "support": "stub"}
BOTH = {"plan": [[D, ["FH", "B"]]], "support": "stub"}
TWO = {"plan": [[D, ["FH", "B"]], ["N1x5_r1", ["FH", "B"]]], "support": "stub"}
SCRIPTS = dict(R19.SCRIPTS19, rx_only=TU.SCRIPTS20["rx_only"], both_silent=TU.SCRIPTS20["both_silent"])
TEXTMAP = TU.textmap20()


def fresh(name):
    d = TMPF / name
    if d.exists():
        shutil.rmtree(d)
    return d


def sim(d, opts, script="early", edit=None, **attrs):
    s = SM.Sim22(d, opts, SCRIPTS[script], TEXTMAP, edit=edit)
    for k, v in attrs.items():
        setattr(s, k, v)
    return s


def tree_sha(d, parts=("states", "ledgers")):
    """状態・試行の記録・台帳・応答の内容のハッシュ（変わっていないことの確認）。"""
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest()[:16] for q in parts for p in sorted((Path(d) / q).rglob("*")) if p.is_file()}


def child_main(argv):
    d, o = argv[0], json.loads(argv[1])
    sim(d, o, o.pop("script", "early")).run()


# ==================================================================================== V22-1: I′ の技術失敗
IF_CASES = {  # 名前: (faults, 期待)。I′ の送信は 巡0 X・Y（1・2 回目）、巡1 X・Y（3・4）、巡2 X・Y（5・6）
    "IF1_no_output_twice_round1": ([{"role": "I", "n": 3, "kind": "empty"}, {"role": "I", "n": 4, "kind": "empty"}], {"reason": "technical_failure", "role": "I", "person": "X", "round": "round1", "failure_kind": "communication_failure", "n_proposals": 1}),
    "IF2_invalid_twice_round1": ([{"role": "I", "n": 3, "kind": "not_json"}, {"role": "I", "n": 4, "kind": "not_json"}], {"reason": "technical_failure", "role": "I", "person": "X", "round": "round1", "failure_kind": "invalid_output", "n_proposals": 1}),
    "IF3_mixed_second_person": ([{"role": "I", "n": 4, "kind": "empty"}, {"role": "I", "n": 5, "kind": "length"}], {"reason": "technical_failure", "role": "I", "person": "Y", "round": "round1", "failure_kind": "mixed", "n_proposals": 1}),
    "IF4_first_attempt_only": ([{"role": "I", "n": 3, "kind": "empty"}], {"reason": "all_explicit_accept"}),
    "IF5_opening": ([{"role": "I", "n": 1, "kind": "empty"}, {"role": "I", "n": 2, "kind": "empty"}], {"reason": "technical_failure", "role": "I", "person": "X", "round": "round0", "n_proposals": 0}),
    "IF6_accept_round": ([{"role": "I", "n": 5, "kind": "empty"}, {"role": "I", "n": 6, "kind": "empty"}], {"reason": "technical_failure", "role": "I", "person": "X", "round": "round2", "n_proposals": 2}),
}
COND_IF = {
    "request": "【3】①", "purpose": "I′ が 2 試行とも技術失敗した時に、終了判定・提案へ進まず、その対話を未完了で止めることを、実施用の処理で確かめる。再開しても 3 回目を送らない",
    "old_path": "runner20 は、I′ の技術失敗を記録した後に終了判定と提案へ進む（v21 結果書 §9.3 の実施案と食い違う。v21-review）。v21 の処理で、巡 1 の失敗の後に提案が作られること、受容の巡の失敗で全員受容の終了になることを再現する",
    "cases": {k: {"faults": v[0], "expected": v[1]} for k, v in IF_CASES.items()},
    "normal_classes": {"N1_silent": "発話なし（null）→ I′ を呼ばず続ける（no_utterance）", "N2_empty_evidence": "正常な空の抽出 → 続ける（normal_empty）", "N3_reaction_only": "反応欄だけ → I′ を呼ばず続ける", "N4_persona_invalid": "本人役の形式不正 2 回 → 本人役の技術失敗で止まる", "N5_no_layout": "FH の無効な編集 1 回 → 配置のない試行として続ける"},
    "criteria": ["A1 旧い経路の再現: v21 の処理では、巡 1 の I′ の技術失敗の後に提案が作られ、対話が続く。受容の巡の失敗では全員受容で終了する", "A2 IF1〜IF3・IF5・IF6: 期待の区分・役割・人物・巡・失敗の内訳で止まり、その後の提案・終了判定・I′ の送信がない",
                 "A3 IF4: 1 回目だけの失敗は 2 試行目で回復し、失敗のない対話と同じ配置の鍵・終了になる", "A4 IF5: 初発の解釈の失敗で B だけが未完了になり、共有の初発を使う FH は終了している（停止は保存しない＝後続を止める種類ではない）",
                 "A5 1 回目の失敗の記録の後に中断して再開すると、2 試行目だけを送って止まる（通算 2 試行）。止まった対話を再起動しても送信 0・状態の終了は同じ", "A6 正常な区分 5 種が、それぞれの区分で記録され、I′ の技術失敗と混ざらない",
                 "A7 どの事例でも、予約・送信・精算・模擬台帳の行が試行ごとに 1 対 1"],
    "not_claimed": "模擬の失敗での機構の確認。実サービスの失敗の形・頻度は未確認"}


def old_iprime_failure():
    """v21 の処理（runner20・transport21）での再現。模擬の I′ は、決まった文の発話だけ 2 回とも応答を返さない（台本 ifail）。"""
    d = fresh("old_ifail")
    _, r = S21.run_group21((D, ["B"], str(d), {"script": "ifail", "gate": False}))
    s = SM.state_of(d, D, "B")
    fail = [k for k, v in s["iprime"].items() if v["status"] == "technical_failure"]
    rn = int(fail[0].split("-")[0][5:])
    after = [a["proposal_id"] for a in s["attempt_log"] if int(a["round"][5:]) >= rn]
    # 受容の巡の失敗: 受容の文の発話を応答なしにする（v21 の模擬の応答の差し替え）
    d2 = fresh("old_ifail_accept")
    f0 = R18.FAIL_TEXT
    try:
        R18.FAIL_TEXT = R18.ACCEPT["text"]
        S21.run_group21((D, ["B"], str(d2), {"script": "early", "gate": False}))
    finally:
        R18.FAIL_TEXT = f0
    s2 = SM.state_of(d2, D, "B")
    return {"round1": {"failed": fail, "proposals_after_failure": after, "terminated": s["terminated"]["reason"]},
            "accept_round": {"failed": [k for k, v in s2["iprime"].items() if v["status"] == "technical_failure"], "terminated": s2["terminated"]["reason"]}}


def brief(d, m="B"):
    s = SM.state_of(d, D, m)
    t = s["terminated"] or {}
    return {"terminated": {k: t.get(k) for k in ("reason", "role", "person", "round", "failure_kind", "n_proposals") if t.get(k) is not None}, "phase": s["phase"], "classes": [a["class"] for a in s["attempt_log"]], "state_keys": [p.get("state_key") for p in s["proposals"]],
            "iprime": {k: v.get("evidence_class") for k, v in s["iprime"].items()}, "output_classes": {u["utterance_id"]: u.get("output_class") for u in s["utterances"]}, "n_termination_checks": len(s["termination_checks"])}


def cmd_ifail(a):
    M.conditions("V22-1_ifail", COND_IF)
    with M.Unit("V22-1_ifail", files=FILES_F, impl_files=IMPL_F, implemented="runner22（I′ の技術失敗での停止）・transport22（試行の記録からの再試行の上限）") as u:
        out, crit = {"old_path": old_iprime_failure()}, {}
        c = COND_IF["criteria"]
        o = out["old_path"]
        crit[c[0]] = bool(o["round1"]["proposals_after_failure"]) and o["round1"]["terminated"] != "technical_failure" and o["accept_round"]["failed"] and o["accept_round"]["terminated"] == "all_explicit_accept"
        ref = fresh("if_ref")
        sim(ref, ONE).run()
        out["reference"] = brief(ref)
        sums = {}
        for n, (faults, exp) in IF_CASES.items():
            d = fresh(n)
            r = sim(d, dict(BOTH if n == "IF5_opening" else ONE, faults=faults)).run()
            b = brief(d)
            sums[n] = SM.summarize(d)
            out[n] = {"result": b, "expected": exp, "ok": all(b["terminated"].get(k) == v for k, v in exp.items()), "halted": r["halted"], "fh": brief(d, "FH")["terminated"] if n == "IF5_opening" else None, "sent_I": sums[n]["by_role_sent"]["I"]}
        stop = [n for n in IF_CASES if n != "IF4_first_attempt_only"]
        exp_checks = {"IF1_no_output_twice_round1": 1, "IF2_invalid_twice_round1": 1, "IF3_mixed_second_person": 1, "IF5_opening": 0, "IF6_accept_round": 2}      # 終了判定の回数（失敗した巡では行わない）
        crit[c[1]] = all(out[n]["ok"] and out[n]["result"]["n_termination_checks"] == exp_checks[n] for n in stop)
        crit[c[2]] = out["IF4_first_attempt_only"]["ok"] and out["IF4_first_attempt_only"]["result"]["state_keys"] == out["reference"]["state_keys"] and out["IF4_first_attempt_only"]["sent_I"] == 7
        crit[c[3]] = out["IF5_opening"]["fh"]["reason"] == "all_explicit_accept" and out["IF5_opening"]["halted"] is None
        # 中断と再開
        d = fresh("if_resume")
        o1 = dict(ONE, faults=[{"role": "I", "n": 3, "kind": "empty"}], crash={"point": "after_outcome", "role": "I", "nth": 6})      # 送信の通算 6 回目（巡 0: P2・I2、巡 1: P2・I1 → 7 回目が巡 1 の I′ の 1 試行目）
        o1["crash"]["nth"] = 7
        rc1, err1 = SM.child_run(__file__, d, o1)
        before = SM.summarize(d)
        r2 = sim(d, dict(ONE, faults=[{"role": "I", "n": 1, "kind": "empty"}])).run()
        b2, s2 = brief(d), SM.summarize(d)
        h1 = tree_sha(d)
        r3 = sim(d, ONE).run()
        s3 = SM.summarize(d)
        out["resume"] = {"returncode": rc1, "stderr": err1, "sent_I_before": before["by_role_sent"]["I"], "sent_I_after": s2["by_role_sent"]["I"], "result": b2["terminated"], "third_run_new_sends": s3["n_sent"] - s2["n_sent"], "third_run": r3["dialogues"], "states_same": tree_sha(d) == h1}
        crit[c[4]] = rc1 == 27 and before["by_role_sent"]["I"] == 3 and s2["by_role_sent"]["I"] == 4 and b2["terminated"].get("role") == "I" and out["resume"]["third_run_new_sends"] == 0 and r3["dialogues"][f"{D}|B"]["reason"] == "technical_failure" and out["resume"]["states_same"]
        # 正常な区分
        norm = {}
        for n, (scr, op, m) in {"N1_silent": ("both_silent", ONE, "B"), "N2_empty_evidence": ("ifail", dict(ONE, faults=[]), "B"), "N3_reaction_only": ("rx_only", ONE, "B"), "N4_persona_invalid": ("early", dict(ONE, faults=[{"role": "P", "n": 3, "kind": "not_json"}, {"role": "P", "n": 4, "kind": "not_json"}]), "B"),
                                "N5_no_layout": ("exact4", {"plan": [[D, ["FH"]]], "support": "stub", "fh_plan": {"2": "invalid"}}, "FH")}.items():
            d = fresh(n)
            f0 = R18.FAIL_TEXT
            try:
                if n == "N2_empty_evidence":
                    R18.FAIL_TEXT = "（使わない）"                      # この台本の Y の相づちだけを見る（X の文は通常の応答にする）
                sim(d, op, scr).run()
            finally:
                R18.FAIL_TEXT = f0
            norm[n] = brief(d, m)
            sums[n] = SM.summarize(d)
        out["normal"] = norm
        crit[c[5]] = ("no_utterance" in norm["N1_silent"]["output_classes"].values() and any(str(v).startswith("not_called_no_utterance") for v in norm["N1_silent"]["iprime"].values()) and norm["N1_silent"]["terminated"]["reason"] == "all_explicit_accept"
                      and "normal_empty" in norm["N2_empty_evidence"]["iprime"].values() and norm["N2_empty_evidence"]["terminated"]["reason"] == "all_explicit_accept"
                      and "reaction_only" in norm["N3_reaction_only"]["output_classes"].values() and any(v == "not_called_reaction_only" for v in norm["N3_reaction_only"]["iprime"].values())
                      and norm["N4_persona_invalid"]["terminated"].get("role") == "P" and norm["N4_persona_invalid"]["terminated"].get("failure_kind") == "invalid_output"
                      and "invalid_content" in norm["N5_no_layout"]["classes"] and norm["N5_no_layout"]["terminated"]["reason"] != "technical_failure")
        out["records"] = {n: {k: s[k] for k in ("n_attempts", "n_sent", "n_http", "n_responses_saved", "n_ledger_rows", "ledger_duplicates", "ledger_matches_closed", "http_matches_reserved")} for n, s in sums.items()}
        crit[c[6]] = all(s["n_attempts"] == s["n_sent"] == s["n_http"] == s["n_responses_saved"] == s["n_ledger_rows"] and s["ledger_duplicates"] == 0 and s["ledger_matches_closed"] and s["http_matches_reserved"] for s in sums.values())
        u.criteria = crit
        u.save("v1/v1_ifail.json", M.head("V22-1_ifail", "iprime_technical_failure_stop", FILES_F, criteria=crit, **out))
        u.findings = [f"旧い経路: 失敗の後の提案 {o['round1']['proposals_after_failure']}・受容の巡 {o['accept_round']['terminated']}", f"停止 {sum(out[n]['ok'] for n in stop)}/{len(stop)}"]
        u.unverified = ["実サービスの失敗の形"]
    M.show(crit)
    print(json.dumps(out, ensure_ascii=False, default=str)[:3500])


# ==================================================================================== V22-2: 条件を変えた再開
def _swap_figs(s):
    p, o = s.mat[D]
    p["X"]["figure_sha256"], p["Y"]["figure_sha256"] = p["Y"]["figure_sha256"], p["X"]["figure_sha256"]
    s.mat[D] = (p, {p[q]["figure_sha256"]: q for q in ("X", "Y")})


def _swap_all(s):
    s.pair[D] = tuple(reversed(s.pair[D]))
    s.mat[D] = SM.persona_materials(s.pair[D])


def _edit_text(s):
    s.mat[D][0]["X"]["description"].append({"text": "（試験用に足した文）", "kind": ["利用目的"]})


CHANGES = {"C1_persona_text": ({}, _edit_text, "dialogues"), "C2_figures_swapped": ({}, _swap_figs, "dialogues"), "C3_persons_swapped": ({}, _swap_all, "dialogues"),
           "C4_model_P": ({"model_over": {"P": {"model": "another-model"}}}, None, "model_cfg.P"), "C5_model_I": ({"model_over": {"I": {"model": "another-model"}}}, None, "model_cfg.I"), "C6_model_FH": ({"model_over": {"FH": {"model": "another-model"}}}, None, "model_cfg.FH"),
           "C7_max_tokens_P": ({"model_over": {"P": {"max_completion_tokens": 900}}}, None, "model_cfg.P"), "C8_prompt_P": ({"prompt_suffix": {"P": "\n（変えた指示文）"}}, None, "system_sha.P"), "C9_prompt_I": ({"prompt_suffix": {"I": "\n（変えた指示文）"}}, None, "system_sha.I"),
           "C10_prompt_FH": ({"prompt_suffix": {"FH": "\n（変えた指示文）"}}, None, "system_sha.FH"), "C11_environment": ({"cs": "CS0"}, None, "environment.env_key"), "C12_max_proposals": ({"max_proposals": 8}, None, "rules.max_proposals"),
           "C13_budget_cap": ({"cap_usd": 20.0}, None, "budget.caps"), "C14_image_detail": ({"model_over": {"P": {"image_detail": "low"}}}, None, "model_cfg.P"), "C15_budget_rule": ({"budget_rule": "B"}, None, "budget.rule")}
COND_RS = {
    "request": "【3】②", "purpose": "状態を残したまま実行条件を変えて再開した時、対話の状態・応答・適用済みの提案を読む前に照合して止まり、何も書き換えず送らない。同じ条件では送り直し・二重の適用なしに再開する",
    "old_path": "v21 は、状態の読み込みの前に条件を照合しない。条件の署名は図を集合として入れ、人物との対応・本人役の本文を区別しない。同じ置き場で本人役の X と Y の資料を入れ替えて再開すると、旧い状態と適用済みの提案を引き継いで続くことを再現する",
    "stop_point": "FH の終了の後、B の巡 1 の X の発話の保存の後で中断（戻り値 17）。その状態を写して、条件ごとに再開する", "changes": {k: {"opts": v[0], "edited": bool(v[1]), "expected_key": v[2]} for k, v in CHANGES.items()},
    "moved_states": {"M1": "条件の記録（run_conditions.json）を消し、状態・試行の記録だけがある", "M2": "条件の記録は合うが、対話の状態だけを別の条件の実行から写した", "M3": "状態に条件の署名がない（v21 の形）"},
    "criteria": ["B1 旧い経路の再現: v21 の処理では、X と Y の資料を入れ替えた再開で、旧い状態（発話・提案）を引き継いで送信が続く", "B2 変えた条件 15 種の全てで、condition_mismatch で止まり、期待の鍵の名前が示される。送信 0、状態・試行の記録・模擬台帳・応答は 1 バイトも変わらない",
                 "B3 M1〜M3 が全て止まる（M2 は対話の状態の照合で止まり、停止を保存する）", "B4 条件の不一致で止めた後、元の条件で再開すると続きから終わり、提案の配置の鍵・終了・試行の数が中断なしと同じ。重複の送信・適用・台帳の行がない",
                 "B5 適用の後・状態の保存の前（19）、応答の精算の後・状態の保存の前（18）の中断も、同じ条件の再開で中断なしと同じ"],
    "not_claimed": "機構の確認。条件に入れた欄の外の変更（例: 端末・ライブラリの版）は照合の対象外（コードのハッシュは入れた）"}


def old_resume_swap():
    d = fresh("old_resume")
    rc, _ = S21.child(d, {"groups": [D], "methods": ["FH", "B"], "gate": False, "stop_at": "round1:P:X", "stop_method": "B"})
    s0 = SM.state_of(d, D, "B")
    n0 = len(SM.rows(d / "final_bodies/port_log.jsonl"))
    keep = dict(S21.SCENES)
    try:
        S21.SCENES[D] = ("early", (3, 1))                              # X と Y の資料を入れ替える（図の集合は同じ）
        S21.run_group21((D, ["B"], str(d), {"gate": False}))
    finally:
        S21.SCENES.clear()
        S21.SCENES.update(keep)
    s1 = SM.state_of(d, D, "B")
    return {"returncode_first": rc, "utterances_before": len(s0["utterances"]), "proposals_before": len(s0["proposals"]), "resumed": s1["resumed"], "kept_prefix": [u["utterance_id"] for u in s1["utterances"][:len(s0["utterances"])]] == [u["utterance_id"] for u in s0["utterances"]],
            "same_first_proposal": s1["proposals"][0]["state_key"] == s0["proposals"][0]["state_key"], "sent_after_swap": len(SM.rows(d / "final_bodies/port_log.jsonl")) - n0, "terminated": s1["terminated"]["reason"]}


def cmd_resume(a):
    M.conditions("V22-2_resume", COND_RS)
    with M.Unit("V22-2_resume", files=FILES_F, impl_files=IMPL_F, implemented="control22（実行条件の固定と照合）・runner22（状態の読み込みの前の照合）") as u:
        c, crit, out = COND_RS["criteria"], {}, {}
        out["old_path"] = old_resume_swap()
        o = out["old_path"]
        crit[c[0]] = o["returncode_first"] == 17 and o["resumed"] == 1 and o["kept_prefix"] and o["same_first_proposal"] and o["sent_after_swap"] > 0
        ref = fresh("rs_ref")
        sim(ref, BOTH).run()
        rb, rs = brief(ref), SM.summarize(ref)
        base = fresh("rs_base")
        rc, err = SM.child_run(__file__, base, dict(BOTH, stop_at="round1:P:X", stop_method="B"))
        out["base"] = {"returncode": rc, "stderr": err, "n_sent": SM.summarize(base)["n_sent"]}
        per = {}
        for n, (op, ed, key) in CHANGES.items():
            d = fresh(f"rs_{n}")
            shutil.copytree(base, d)
            h0, n0 = tree_sha(d), SM.summarize(d)["n_http"]
            r = sim(d, dict(BOTH, **op), edit=ed).run()
            per[n] = {"halted": (r["halted"] or {}).get("reason"), "keys": (r["halted"] or {}).get("keys"), "expected_key": key, "unchanged": tree_sha(d) == h0, "new_http": SM.summarize(d)["n_http"] - n0, "not_started": len(r["not_started"]), "halt_file": (d / "halt.json").exists()}
        out["changes"] = per
        crit[c[1]] = all(v["halted"] == "condition_mismatch" and any(k.startswith(v["expected_key"]) for k in v["keys"]) and v["unchanged"] and v["new_http"] == 0 and v["not_started"] == 2 for v in per.values())
        # 状態を移した場合
        mv = {}
        d = fresh("rs_M1")
        shutil.copytree(base, d)
        (d / "run_conditions.json").unlink()
        h0 = tree_sha(d)
        r = sim(d, BOTH).run()
        mv["M1"] = {"halted": r["halted"]["reason"], "unchanged": tree_sha(d) == h0, "new_http": SM.summarize(d)["n_http"] - out["base"]["n_sent"]}
        other = fresh("rs_other")
        SM.child_run(__file__, other, dict(BOTH, stop_at="round1:P:X", stop_method="B", max_proposals=8))
        for name in ("M2", "M3"):
            d = fresh(f"rs_{name}")
            shutil.copytree(base, d)
            f = d / "states" / f"{D}_B_state.json"
            if name == "M2":
                shutil.copyfile(other / "states" / f.name, f)
            else:
                s = json.loads(f.read_text(encoding="utf-8"))
                s.pop("run_condition22")
                f.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
            h0 = hashlib.sha256(f.read_bytes()).hexdigest()
            n0 = SM.summarize(d)["n_http"]
            r = sim(d, BOTH).run()
            mv[name] = {"halted": r["halted"]["reason"], "where": r["dialogues"].get(f"{D}|B"), "state_unchanged": hashlib.sha256(f.read_bytes()).hexdigest() == h0, "new_http": SM.summarize(d)["n_http"] - n0, "halt_file": (d / "halt.json").exists()}
        out["moved"] = mv
        crit[c[2]] = mv["M1"]["halted"] == "condition_mismatch" and mv["M1"]["unchanged"] and mv["M1"]["new_http"] == 0 and all(mv[k]["halted"] == "condition_mismatch" and mv[k]["state_unchanged"] and mv[k]["new_http"] == 0 and mv[k]["halt_file"] for k in ("M2", "M3"))
        # 不一致で止めた後の、元の条件での再開
        d = TMPF / "rs_C2_figures_swapped"
        sim(d, BOTH).run()
        b, s = brief(d), SM.summarize(d)
        same = lambda b_, s_: b_["state_keys"] == rb["state_keys"] and b_["terminated"] == rb["terminated"] and s_["n_attempts"] == rs["n_attempts"] and s_["n_http"] == rs["n_http"] and s_["ledger_duplicates"] == 0 and s_["by_status"]["applied"] == rs["by_status"]["applied"]  # noqa: E731
        out["resume_after_mismatch"] = {"same_as_uninterrupted": same(b, s), "n_attempts": s["n_attempts"], "n_applied": s["by_status"]["applied"]}
        crit[c[3]] = out["resume_after_mismatch"]["same_as_uninterrupted"]
        pts = {}
        for n, sp, code in (("applied_before_state", "round0:applied_before_state_append", 19), ("settled_before_state", "before:round1:P:X", 18)):
            d = fresh(f"rs_{n}")
            rc1, _ = SM.child_run(__file__, d, dict(BOTH, stop_at=sp, stop_method="B"))
            sim(d, BOTH).run()
            pts[n] = {"returncode": rc1, "expected": code, "same_as_uninterrupted": same(brief(d), SM.summarize(d))}
        out["other_points"] = pts
        crit[c[4]] = all(v["returncode"] == v["expected"] and v["same_as_uninterrupted"] for v in pts.values())
        u.criteria = crit
        u.save("v2/v2_resume.json", M.head("V22-2_resume", "condition_check_before_state_load", FILES_F, criteria=crit, reference={"state_keys": rb["state_keys"], "n_attempts": rs["n_attempts"]}, **out))
        u.findings = [f"旧い経路: 入れ替えの後の送信 {o['sent_after_swap']}", f"変えた条件 {sum(v['halted'] == 'condition_mismatch' for v in per.values())}/{len(per)} が停止"]
    M.show(crit)
    print(json.dumps(out, ensure_ascii=False, default=str)[:3500])


# ==================================================================================== V22-3: FH の操作形式
def forms(E):
    """出力の形の対照。値は公開の入力にある置き場・種類・領域から作る。"""
    sp = FO.op_spec_for_fh(E["sc"], E["st0"])
    slot = sp["types"]["bench"]["free_slots"][2]
    rid = "R_lawn_c"
    var = next(v for v in sp["regions"][rid]["variants"] if v != sp["regions"][rid]["current_variant"])
    add = {"op": "add_object", "type": "bench", "slot": slot}
    P = lambda ops: {"status": "proposed", "ops": ops, "reason": "模擬"}  # noqa: E731
    return {  # 名前: (出力, 期待の区分)。format＝形式不正（再試行の対象）、content＝内容上無効、valid・no_change・no_agreement
        "ok_add": (P([add]), "valid"), "ok_variant": (P([{"op": "set_region_variant", "id": rid, "variant": var}]), "valid"),
        "ops_missing": ({"status": "proposed", "reason": "x"}, "format"), "ops_null": ({"status": "proposed", "ops": None}, "format"), "ops_string": (P("add"), "format"), "ops_dict": (P({"op": "add_object"}), "format"),
        "op_field_missing": (P([{"type": "bench", "slot": slot}]), "format"), "op_is_list": (P([dict(add, op=["add_object"])]), "format"), "op_is_dict": (P([dict(add, op={"name": "add_object"})]), "format"), "op_unknown": (P([dict(add, op="rotate_object")]), "format"),
        "op_not_object": (P(["add_object"]), "format"), "slot_missing": (P([{"op": "add_object", "type": "bench"}]), "format"), "slot_is_list": (P([dict(add, slot=[slot])]), "format"), "slot_is_dict": (P([dict(add, slot={"id": slot})]), "format"), "type_is_list": (P([dict(add, type=["bench"])]), "format"),
        "id_is_number": (P([{"op": "remove_object", "id": 1}]), "format"), "variant_is_list": (P([{"op": "set_region_variant", "id": rid, "variant": [var]}]), "format"), "x_is_string": (P([dict(add, x="1.0", z=2.0)]), "format"), "id_on_add": (P([dict(add, id="bench#1")]), "format"),
        "status_is_list": ({"status": ["proposed"], "ops": [add]}, "format"), "status_unknown": ({"status": "ok", "ops": [add]}, "format"), "top_is_list": ([add], "format"), "no_change_with_ops": ({"status": "no_change", "ops": [add]}, "format"), "no_change_ops_missing": ({"status": "no_change"}, "format"),
        "slot_unknown": (P([dict(add, slot="NO_SUCH_SLOT")]), "content"), "type_unknown": (P([dict(add, type="fountain")]), "content"), "region_unknown": (P([{"op": "set_region_variant", "id": "NO_SUCH_REGION", "variant": var}]), "content"),
        "variant_unknown": (P([{"op": "set_region_variant", "id": rid, "variant": "NO_SUCH_SHAPE"}]), "content"), "object_unknown": (P([{"op": "remove_object", "id": "NO_SUCH_OBJECT"}]), "content"), "x_differs": (P([dict(add, x=0.0, z=0.0)]), "content"),
        "too_many": (P([add, dict(add, slot=sp["types"]["bench"]["free_slots"][5]), dict(add, slot=sp["types"]["bench"]["free_slots"][8]), dict(add, slot=sp["types"]["bench"]["free_slots"][11])]), "content"), "proposed_empty": (P([]), "content"),
        "no_change": ({"status": "no_change", "ops": [], "reason": "模擬"}, "no_change"), "no_agreement": ({"status": "no_agreement", "ops": [], "reason": "模擬"}, "no_agreement")}


def classify_with(E, mod, make, out):
    txt = json.dumps(out, ensure_ascii=False)
    try:
        _, err = mod(txt)
    except Exception as e:  # noqa: BLE001
        return f"EXCEPTION:{type(e).__name__}", "validator"
    if err:
        return "format", err
    try:
        r = make(E["sc"])(E["st0"], txt, "P001", "P000", [E["st0"]])
    except Exception as e:  # noqa: BLE001
        return f"EXCEPTION:{type(e).__name__}", "apply"
    k = r["kind"]
    return {"proposed": "valid", "no_change": "no_change", "no_agreement": "no_agreement", "invalid": "content", "technical_failure": "technical_failure"}[k], r.get("failure")


COND_FH = {
    "request": "【3】③", "purpose": "FH の最終送信予定本文が、検証（fhops13.parse_ops・fh21）の要求する形を明示すること、下位の欄の型不正を形式不正として処理すること、検証中の例外で応答・試行・精算の記録を失わないことを確かめる",
    "correspondence": ["検証の表 fhops13.OP_KEYS の操作ごとの必須欄と op が、指示文と operations.op_format の両方にある", "指示文の status と ops の関係が parse_output22 の判定と同じ", "指示文に、環境の置き場 ID・形の名前・種類の名前（bench など）が一つも出ない（具体的な配置の手掛かりを足していない）", "指示文の形どおりに公開の入力の値を入れた 4 操作が、形式の検査を通る"],
    "forms": "出力の形 34 種（正しい形 2・形式不正 22・内容上無効 8・変更なし・合意案なし）を、v21（parse_output21・make_fh21）と v22 で区分する",
    "dialogues": {"X1": "op が一覧の応答 1 回 → 2 試行目で回復", "X2": "op が一覧の応答 2 回 → 技術失敗で止まり、生の応答 2・精算 2・台帳 2 が残る", "X3": "適用の処理が例外を出す（注入）→ 技術失敗。応答・精算は残る", "X4": "打ち切り（finish_reason=length）2 回 → 技術失敗", "X0": "旧い経路の再現: v21 の送信処理で X1 と同じ応答を返す"},
    "criteria": ["D1 v21 の最終の FH の本文に op の必須の説明がない（op_format に op の欄がなく、指示文にも書いていない）。v22 の本文は対応の 4 点を満たす", "D2 v22 は 34 種の全てが期待の区分になり、例外が 0。v21 は下位の欄の型不正の一部で例外になる（件数を示す）",
                 "D3 X0: v21 では検証中の例外で、応答を受けた試行の精算・応答の記録が残らない（予約だけが残る）", "D4 X1: 不正な応答を記録して 2 試行目で回復し、対話が続く", "D5 X2〜X4: 技術失敗で未完了になり、送信した全ての試行の生の応答・精算・台帳の行が残る",
                 "D6 形式不正・内容上無効・明示的な変更なし・合意案なしが、対話の試行の区分でも分かれる（technical_failure・invalid_content・no_change・no_agreement）"],
    "not_claimed": "実 LLM がこの形を守るかは接続確認でしか分からない"}


def contract_check(E):
    sc, st0 = E["sc"], E["st0"]
    b21, b22 = FH13.public_input(sc, st0, [], [], 0, "P000", None), FH22.public_input22(sc, st0, [], [], 0, "P000", None)
    from plaza_backend.consensus_w22 import send22 as SD22
    f21, f22 = SD21.build_request21("FH", b21), SD22.build_request22("FH", b22)
    sys21, sys22 = f21["request"]["messages"][0]["content"], f22["request"]["messages"][0]["content"]
    u22 = json.loads(f22["request"]["messages"][1]["content"])
    of21, of22 = b21["operations"]["op_format"], u22["operations"]["op_format"]
    names = set(b22["operations"]["types"]) | {s["id"] for s in b22["slots"]} | {v for r in b22["regions"] for v in (r["variants"] or {})} | {r["id"] for r in b22["regions"]} | {o["id"] for o in b22["objects"]}
    import re
    words = set(re.findall(r"[A-Za-z_][A-Za-z0-9_#\-]*", sys22))
    free = b22["operations"]["types"]["bench"]["free_slots"]
    lawn = b22["operations"]["regions"]["R_lawn_c"]
    fill = [{"op": "add_object", "type": "bench", "slot": free[0]}, {"op": "move_object", "id": "x", "slot": free[1]}, {"op": "remove_object", "id": "x"}, {"op": "set_region_variant", "id": "R_lawn_c", "variant": lawn["variants"][0]}]
    return {"v21": {"op_in_op_format": all("op" in v for v in of21.values()), "op_field_in_contract": '"op"' in sys21 or "op 欄" in sys21 or "欄 op" in sys21, "status_ops_relation_in_contract": "空の一覧" in sys21, "contract_chars": len(sys21), "body_bytes": f21["text_bytes"]},
            "v22": {"op_format_keys_match": {k: sorted(v) for k, v in of22.items()} == {k: sorted(("op",) + tuple(v)) for k, v in FO.OP_KEYS.items()}, "contract_has_all_ops_and_fields": all(f'"op": "{k}"' in sys22 and all(f'"{q}": ' in sys22 for q in v) for k, v in FO.OP_KEYS.items()),
                    "status_ops_relation": all(w in sys22 for w in ("proposed は", "no_change は", "no_agreement は", "空の一覧 []", "null にしない")), "environment_names_in_contract": sorted(words & names), "filled_ops_parse": FH22.parse_output22({"status": "proposed", "ops": fill})[1] is None,
                    "contract_chars": len(sys22), "body_bytes": f22["text_bytes"], "other_body_same": {k: v for k, v in b21.items() if k not in ("contract", "operations")} == {k: v for k, v in b22.items() if k not in ("contract", "operations")}}}


def old_exception(E):
    """v21 の送信処理で、op が一覧の応答を受けた時に残る記録。"""
    d = fresh("old_fhform")
    bad = json.dumps(forms(E)["op_is_list"][0], ensure_ascii=False)
    keep = R19.fh_mock19
    err = None
    try:
        R19.fh_mock19 = lambda plan=None: (lambda body, a: {"text": bad})
        try:
            S21.run_group21((D, ["FH"], str(d), {"gate": False}))
        except Exception as e:  # noqa: BLE001
            err = type(e).__name__
    finally:
        R19.fh_mock19 = keep
    j = SM.rows(d / "ledgers/journal.jsonl")
    fh = [r for r in j if r.get("role") == "FH"]
    return {"exception": err, "fh_rows": [r["status"] for r in fh], "received_by_port": sum(1 for r in SM.rows(d / "final_bodies/port_log.jsonl") if r["role"] == "FH"), "settled_rows": sum(1 for r in fh if r.get("settled_usd") is not None), "response_saved": any("response" in r for r in fh)}


def cmd_fhform(a):
    M.conditions("V22-3_fhform", COND_FH)
    with M.Unit("V22-3_fhform", files=FILES_F, impl_files=IMPL_F, implemented="fh22（指示文・op_format・型の検査・例外の扱い）・transport22（生の応答と精算を検証より先に保存）") as u:
        c, crit, out = COND_FH["criteria"], {}, {}
        E = EN.env21("CS2")
        cc = out["correspondence"] = contract_check(E)
        crit[c[0]] = not cc["v21"]["op_in_op_format"] and not cc["v21"]["op_field_in_contract"] and all(cc["v22"][k] for k in ("op_format_keys_match", "contract_has_all_ops_and_fields", "status_ops_relation", "filled_ops_parse", "other_body_same")) and not cc["v22"]["environment_names_in_contract"]
        tb = {}
        for n, (o, exp) in forms(E).items():
            a21, a22 = classify_with(E, FH21.parse_output21, FH21.make_fh21, o), classify_with(E, FH22.parse_output22, FH22.make_fh22, o)
            tb[n] = {"expected": exp, "v21": a21[0], "v21_detail": a21[1], "v22": a22[0], "v22_detail": a22[1]}
        out["forms"] = tb
        out["n_v21_exceptions"] = sum(1 for v in tb.values() if v["v21"].startswith("EXCEPTION"))
        crit[c[1]] = len(tb) == 34 and all(v["v22"] == v["expected"] for v in tb.values()) and out["n_v21_exceptions"] > 0
        out["X0_old"] = old_exception(E)
        crit[c[2]] = out["X0_old"]["exception"] is not None and out["X0_old"]["received_by_port"] == 1 and out["X0_old"]["settled_rows"] == 0 and not out["X0_old"]["response_saved"]
        bad = json.dumps(forms(E)["op_is_list"][0], ensure_ascii=False)
        FHO = {"plan": [[D, ["FH"]]], "support": "stub"}
        res = {}
        for n, op in {"X1": dict(FHO, faults=[{"role": "FH", "n": 1, "kind": {"text": bad}}]), "X2": dict(FHO, faults=[{"role": "FH", "n": 1, "kind": {"text": bad}}, {"role": "FH", "n": 2, "kind": {"text": bad}}]), "X3": FHO,
                      "X4": dict(FHO, faults=[{"role": "FH", "n": 1, "kind": "length"}, {"role": "FH", "n": 2, "kind": "length"}])}.items():
            d = fresh(f"fh_{n}")
            keep = FH21.make_fh21
            try:
                if n == "X3":
                    def boom(sc):
                        def f(*a_, **k_):
                            raise KeyError("注入した例外")
                        return f
                    FH22.FH21.make_fh21 = boom
                sim(d, op).run()
            finally:
                FH22.FH21.make_fh21 = keep
            s = SM.summarize(d)
            j = SM.rows(d / "ledgers/journal.jsonl")
            res[n] = {"result": brief(d, "FH")["terminated"], "classes": brief(d, "FH")["classes"], "fh_outcomes": [(r["status"], r.get("error")) for r in j if r.get("role") == "FH" and r["status"] in ("ok", "no_output", "invalid_output")],
                      "records": {k: s[k] for k in ("n_sent", "n_http", "n_responses_saved", "n_ledger_rows", "ledger_matches_closed")}, "settled": s["by_status"].get("settled")}
        out["dialogues"] = res
        full = lambda r: r["records"]["n_sent"] == r["records"]["n_http"] == r["records"]["n_responses_saved"] == r["records"]["n_ledger_rows"] == r["settled"] and r["records"]["ledger_matches_closed"]  # noqa: E731
        crit[c[3]] = res["X1"]["result"]["reason"] == "all_explicit_accept" and res["X1"]["fh_outcomes"][0][0] == "invalid_output" and res["X1"]["fh_outcomes"][1][0] == "ok" and full(res["X1"])
        crit[c[4]] = all(res[n]["result"]["reason"] == "technical_failure" and full(res[n]) for n in ("X2", "X3", "X4")) and len(res["X2"]["fh_outcomes"]) == 2 and res["X3"]["fh_outcomes"][0][0] == "ok"
        d = fresh("fh_classes")
        sim(d, dict(FHO, fh_plan={"1": "normal", "2": "invalid", "3": "no_change", "4": "no_agreement"}, max_proposals=5), "max").run()
        out["attempt_classes"] = brief(d, "FH")["classes"]
        crit[c[5]] = out["attempt_classes"][:4] == ["proposed", "invalid_content", "no_change", "no_agreement"] and res["X2"]["classes"] == ["technical_failure"]
        u.criteria = crit
        u.save("v3/v3_fhform.json", M.head("V22-3_fhform", "fh_operation_format", FILES_F, criteria=crit, **out))
        u.findings = [f"34 種の区分 {sum(v['v22'] == v['expected'] for v in tb.values())}/34、v21 の例外 {out['n_v21_exceptions']}"]
        u.unverified = ["実 LLM が形式を守るか"]
    M.show(crit)
    print(json.dumps(out, ensure_ascii=False, default=str)[:4500])


# ==================================================================================== V22-4: 情報境界と停止の範囲
def private_sentence(pair_group, i):
    sp, _ = SM.specs_figs()
    s = [x["text"] for x in sp[pair_group]["sentences"] if x.get("presented") and len(x["text"]) >= 10]
    return s[i]


COND_BD = {
    "request": "【3】④", "purpose": "本人役が正規の公開発話で述べた自分の資料の文の再利用と、私的資料・評価側の情報の直接の混入を、発話 ID・人物・時点・公開経路で区別する。由来を確認できない一致は止める。止めた後は後続の方式・対話を始めない",
    "materials": "本人役の資料の実物の文（1 班・3 班・5 班）を実行時に読み、台本の発話・公開の場面の説明へ入れる。文は保存物に書かない（目印のハッシュだけ）",
    "provenance_cases": {
        "P1_own_sentence": ("X の初発が、X 自身の資料の文そのもの", "通す（Y の本人役・I′・FH の本文の一致が X の公開発話の再利用と確認できる）"), "P2_quoted_after_owner": ("X が初発で述べた自分の文を、Y が次の巡で引用する", "通す（持ち主が先に公開で述べている）"),
        "P3_other_says_first": ("Y の初発が、X の資料の文そのもの（X は述べていない）", "止める"), "P4_public_and_direct_mix": ("X が公開で述べた文が、公開の場面の説明にも混ざる", "止める（発話の欄の外の一致は確認できない）"),
        "P5_evaluator_id": ("Y の発話に評価側の識別値がある", "止める"), "P6_other_group": ("X の発話が、場面にない 5 班の資料の文", "止める"), "P7_record_mismatch": ("保存した状態の X の発話を、X の資料の文に書き換えて再開する（試行の記録と合わない）", "止める")},
    "halt_cases": {"H1_boundary": "FH の対話で境界違反（後続: B と次の場面の 2 対話）", "H2_approval": "承認の設計のハッシュが違う", "H3_ledger_foreign": "実行の途中で、模擬台帳に説明できない行が入る", "H4_ledger_tampered": "承認の時点までの行が書き換えられた"},
    "criteria": ["E1 v21 の検査では、P1 の後の本文が一律に止まる（正規の公開発話の再利用を区別できない）", "E2 P1・P2 は最後まで進み、説明できた一致の由来（発話 ID・人物・巡・公開の経路・試行 ID）が記録される", "E3 P3〜P7 は、その本文の送信の前に止まる（止めた呼び出しの受け取り 0）",
                 "E4 v22 の検査は v21 の検査の対象を狭めない: 全ての本文で、生の一致の数が v21 の検査と同じで、説明できない一致が 1 つでもあれば止める", "E5 H1〜H4 で止めた後、後続の方式・対話の送信が 0。停止が保存され、再起動しても送信 0。v21 では境界違反の後に次の方式を始めた（v21 の保存結果 V1）",
                 "E6 P1・P2 の保存物（状態・試行の記録・応答・台帳）の走査で、説明できない一致が 0。状態に直接の混入を入れた対照は検出する", "E7 本人役が正規に述べない場合の通常の台本では、説明できた一致も 0（検査が普段の経路で緩まない）"],
    "not_claimed": "本人役が言い換えて述べた場合（同じ文字列でない）は、目印の一致として現れない。意味の漏れの検査ではない"}


def marks_all(pair):
    sp, _ = SM.specs_figs()
    return PS.markers_for(pair, sp)


def cmd_boundary(a):
    M.conditions("V22-4_boundary", COND_BD)
    with M.Unit("V22-4_boundary", files=FILES_F, impl_files=IMPL_F, implemented="boundary22（由来の照合）・send22（検査）・campaign22（後続を始めない）") as u:
        c, crit, out = COND_BD["criteria"], {}, {}
        s1, s5 = private_sentence(1, 0), private_sentence(5, 0)
        ev_id = SM.Sim22.eval_marks()[0]
        cases = {"P1_own_sentence": ({("X", 0): s1}, {}), "P2_quoted_after_owner": ({("X", 0): s1, ("Y", 1): "さきほどの「" + s1 + "」という話に賛成です。席も増やしてほしいです。"}, {}), "P3_other_says_first": ({("Y", 0): s1}, {}),
                 "P4_public_and_direct_mix": ({("X", 0): s1}, {(D, "FH"): s1, (D, "B"): s1}), "P5_evaluator_id": ({("Y", 0): f"座れる場所を増やしてほしいです。{ev_id}"}, {}), "P6_other_group": ({("X", 0): s5}, {})}
        per, raws = {}, {}
        for n, (say, extra) in cases.items():
            d = fresh(n)
            r = sim(d, BOTH, sayings=say, scene_extra=extra).run()
            fin = SM.rows(d / "final_bodies/final_log.jsonl")
            http = SM.rows(d / "final_bodies/http_log.jsonl")
            stopped = [x for x in fin if not x["scan"]["ok"]]
            exp = [e for x in fin for e in x["scan"]["provenance"]["explained"]]
            per[n] = {"halted": (r["halted"] or {}).get("reason"), "dialogues": {k: v["reason"] for k, v in r["dialogues"].items()}, "n_final": len(fin), "n_http": len(http), "n_stopped": len(stopped), "stopped_sent": sum(1 for x in stopped if x["final_sha"] in {h["sha"] for h in http}),
                      "stopped_at": [{q: x.get(q) for q in ("role", "round", "person", "method")} for x in stopped][:3], "why": [w for x in stopped for e in x["scan"]["provenance"]["unexplained"] for w in e["why"]][:3], "eval_hits": sum(len(x["scan"]["eval_marker_hits"]) for x in fin),
                      "n_explained": len(exp), "explained_by_role": {ro: sum(len(x["scan"]["provenance"]["explained"]) for x in fin if x["role"] == ro) for ro in ("P", "I", "FH")}, "explained_example": exp[0] if exp else None, "via": sorted({b["via"] for e in exp for b in e["by"]}),
                      "raw_hits": sum(x["scan"]["n_marker_hits_raw"] for x in fin), "unexplained": sum(len(x["scan"]["provenance"]["unexplained"]) for x in fin)}
        # P7: 状態の書き換え
        d = fresh("P7_record_mismatch")
        rc, _ = SM.child_run(__file__, d, dict(BOTH, stop_at="round0:P:Y", stop_method="FH"))
        f = d / "states" / f"{D}_FH_state.json"
        s = json.loads(f.read_text(encoding="utf-8"))
        s["utterances"][0]["text"] = s1
        f.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
        n0 = len(SM.rows(d / "final_bodies/http_log.jsonl"))
        r = sim(d, BOTH).run()
        per["P7_record_mismatch"] = {"returncode_first": rc, "halted": (r["halted"] or {}).get("reason"), "new_http": len(SM.rows(d / "final_bodies/http_log.jsonl")) - n0, "why": [w for x in SM.rows(d / "final_bodies/final_log.jsonl") for e in x["scan"]["provenance"]["unexplained"] for w in e["why"]][:2]}
        out["provenance"] = per
        # v21 の検査での P1（同じ公開履歴の次の巡の本文）
        priv, owner = SM.persona_materials((1, 3))
        mk = marks_all((1, 3))
        pay = {"utterance": s1, "speaker": "X", "available_items": [], "context": []}
        flat_support = [m for q, ms in mk.items() for m in ms]
        fr = {"request": {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": json.dumps(pay, ensure_ascii=False)}]}, "images": [], "n_images": 0}
        out["old_check_P1"] = {"ok": SD21.scan_final21(fr, flat_support, "I")["ok"], "note": "同じ公開発話を持つ I′ の本文を v21 の検査に渡した"}
        crit[c[0]] = out["old_check_P1"]["ok"] is False
        p1, p2 = per["P1_own_sentence"], per["P2_quoted_after_owner"]
        crit[c[1]] = all(p["halted"] is None and set(p["dialogues"].values()) == {"all_explicit_accept"} and p["unexplained"] == 0 for p in (p1, p2)) and all(p1["explained_by_role"][r_] > 0 for r_ in ("P", "I", "FH")) and p1["via"] == ["own_public_utterance"] and any(v.startswith("quoted_after_owner") for v in p2["via"]) and set(p1["explained_example"]["by"][0]) >= {"utterance_id", "person", "round", "field", "via", "attempt"}
        stops = ("P3_other_says_first", "P4_public_and_direct_mix", "P5_evaluator_id", "P6_other_group")
        crit[c[2]] = all(per[n]["halted"] == "boundary_stop" and per[n]["n_stopped"] == 1 and per[n]["stopped_sent"] == 0 for n in stops) and per["P7_record_mismatch"]["halted"] == "boundary_stop" and per["P7_record_mismatch"]["new_http"] == 0
        # E4: 生の一致の数（v22 の検査の中の v21 の検査の結果）と、説明できた＋できないの数
        crit[c[3]] = all(p["raw_hits"] == p["n_explained"] + p["unexplained"] for n, p in per.items() if n != "P7_record_mismatch") and all(per[n]["unexplained"] + per[n]["eval_hits"] > 0 for n in stops)
        # 停止の範囲
        hs = {}
        d = fresh("H1_boundary")
        s_ = sim(d, TWO, scene_extra={(D, "FH"): s1})
        r = s_.run()
        n1 = SM.summarize(d)["n_http"]
        r2 = sim(d, TWO).run()
        jh = [x["status"] for x in SM.rows(d / "ledgers/journal.jsonl")]
        hs["H1_boundary"] = {"sent_after_stop": jh[jh.index("stopped_before_call"):].count("send_begin"), "note": "場面の説明への混入は、持ち主本人の本文では自分の資料なので通り（送信 1）、次の Y の本文で止まる",
                             "halted": r["halted"]["reason"], "dialogues": r["dialogues"], "not_started": r["not_started"], "n_http": n1, "restart": {"halted": r2["halted"]["reason"], "stage": r2.get("stage"), "new_http": SM.summarize(d)["n_http"] - n1, "not_started": len(r2["not_started"])}}
        for n, op in {"H2_approval": {"approval_over": {"design_sha256": "0" * 64}}, "H4_ledger_tampered": {"approval_over": {"ledger_sha256_at_approval": "0" * 64}}}.items():
            d = fresh(n)
            r = sim(d, dict(TWO, **op)).run()
            n1 = SM.summarize(d)["n_http"]
            r2 = sim(d, TWO).run()
            hs[n] = {"halted": r["halted"]["reason"], "dialogues": r["dialogues"], "not_started": r["not_started"], "n_http": n1, "restart": {"halted": r2["halted"]["reason"], "stage": r2.get("stage"), "new_http": SM.summarize(d)["n_http"] - n1}}
        d = fresh("H3_ledger_foreign")
        s_ = sim(d, TWO)
        inner = s_.run_dialogue

        def wrapped(dd, m, T, _n=[0]):  # noqa: B006
            _n[0] += 1
            if _n[0] == 2:                                           # 1 つ目の対話の後に、別の実行の行が入る
                with open(d / "ledgers/isolated_mock_ledger.jsonl", "a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"run_id": "someone-else", "attempt_id": "x:1", "status": "ok", "cost_usd": 0.5, "cost_reserved_usd": 0}) + "\n")
            return inner(dd, m, T)
        s_.run_dialogue = wrapped
        r = s_.run()
        n1 = SM.summarize(d)["n_http"]
        r2 = sim(d, TWO).run()
        fh_sent = sum(1 for x in SM.rows(d / "ledgers/journal.jsonl") if x["status"] == "send_begin" and x.get("method") == "B")
        hs["H3_ledger_foreign"] = {"halted": r["halted"]["reason"], "dialogues": r["dialogues"], "not_started": r["not_started"], "n_http": n1, "sent_in_B": fh_sent, "restart": {"halted": r2["halted"]["reason"], "stage": r2.get("stage"), "new_http": SM.summarize(d)["n_http"] - n1}}
        out["halts"] = hs
        old = V.load(M.OUT21 / "runs/pw-v21-20261222a/v7/v7_send.json")["V1"]["terminated"][D]
        out["old_scope_V1"] = old
        crit[c[4]] = (hs["H1_boundary"]["halted"] == "boundary_stop" and hs["H1_boundary"]["sent_after_stop"] == 0 and len(hs["H1_boundary"]["not_started"]) == 3 and hs["H2_approval"]["halted"] == "approval_stop" and hs["H2_approval"]["n_http"] == 0 and len(hs["H2_approval"]["not_started"]) == 3
                      and hs["H4_ledger_tampered"]["halted"] == "ledger_mismatch" and hs["H4_ledger_tampered"]["n_http"] == 0 and hs["H3_ledger_foreign"]["halted"] == "ledger_mismatch" and hs["H3_ledger_foreign"]["sent_in_B"] == 0 and len(hs["H3_ledger_foreign"]["not_started"]) == 2
                      and all(h["restart"]["halted"] == h["halted"] and h["restart"]["new_http"] == 0 and h["restart"]["stage"] == "before_open" for h in hs.values()) and old == {"FH": "boundary_stop", "B": "boundary_stop"})
        # 保存物の走査
        sv = {}
        persons = SM.PERSONS
        for n in ("P1_own_sentence", "P2_quoted_after_owner"):
            d = TMPF / n
            j = SM.rows(d / "ledgers/journal.jsonl")
            tot = {"n_explained": 0, "unexplained": 0, "files": 0}
            for m in ("FH", "B"):
                log = BD.public_log22(j, D, m)
                for obj in (SM.state_of(d, D, m), [x for x in j if x.get("method") in (m, "shared")], [x for x in SM.rows(d / "ledgers/responses.jsonl") if x.get("method") in (m, "shared")]):
                    q = BD.scan_saved22(obj, mk, persons, log)
                    tot["n_explained"] += q["n_explained"]
                    tot["unexplained"] += len(q["unexplained"])
                    tot["files"] += 1
            q = BD.scan_saved22(SM.rows(d / "ledgers/isolated_mock_ledger.jsonl") + SM.rows(d / "final_bodies/final_log.jsonl"), mk, persons, [])
            tot["ledger_and_final_log"] = {"n_explained": q["n_explained"], "unexplained": len(q["unexplained"])}
            sv[n] = tot
        d = TMPF / "P1_own_sentence"
        j = SM.rows(d / "ledgers/journal.jsonl")
        st = SM.state_of(d, D, "B")
        st["support_trace"]["P001"] = {"note": "混入の対照: " + private_sentence(3, 0)}
        q = BD.scan_saved22(st, mk, persons, BD.public_log22(j, D, "B"))
        sv["direct_leak_control"] = {"unexplained": len(q["unexplained"]), "paths": [x["path"] for x in q["unexplained"]]}
        out["saved_scan"] = sv
        crit[c[5]] = all(sv[n]["unexplained"] == 0 and sv[n]["n_explained"] > 0 and sv[n]["ledger_and_final_log"] == {"n_explained": 0, "unexplained": 0} for n in ("P1_own_sentence", "P2_quoted_after_owner")) and sv["direct_leak_control"]["unexplained"] >= 1
        d = fresh("normal_script")
        sim(d, TWO).run()
        fin = SM.rows(d / "final_bodies/final_log.jsonl")
        out["normal_script"] = {"n_final": len(fin), "raw_hits": sum(x["scan"]["n_marker_hits_raw"] for x in fin), "explained": sum(len(x["scan"]["provenance"]["explained"]) for x in fin), "all_ok": all(x["scan"]["ok"] for x in fin)}
        crit[c[6]] = out["normal_script"]["raw_hits"] == 0 and out["normal_script"]["explained"] == 0 and out["normal_script"]["all_ok"]
        u.criteria = crit
        u.save("v4/v4_boundary.json", M.head("V22-4_boundary", "provenance_and_halt_scope", FILES_F, criteria=crit, **out))
        u.findings = [f"正規の再利用 2 例が通過・混入と由来不明 5 例が停止", f"停止の後の後続の送信 0（{len(hs)} 種）"]
        u.unverified = ["言い換えによる意味の漏れ"]
    M.show(crit)
    print(json.dumps(out, ensure_ascii=False, default=str)[:6000])


COMMANDS = {"ifail": cmd_ifail, "resume": cmd_resume, "fhform": cmd_fhform, "boundary": cmd_boundary}
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "child":
    child_main(sys.argv[2:])
