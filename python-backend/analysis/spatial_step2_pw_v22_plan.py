"""pw-dev-v22【5】: 接続確認・予備実験・本比較の条件案と見積り（V22-8 plan。未採用。実行しない）。研究 API を使わない。既存の台帳は読むだけ（過去の実送信の使用量・応答時間の実績）。"""
import json
import math
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v22 as M  # noqa: E402
import spatial_step2_pw_v22_exec as EX  # noqa: E402
import spatial_step2_pw_v22_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402

V = M.V
FILES_P = M.FILES + (__file__, EX.__file__, SM.__file__)
IMPL_P = ("python-backend/analysis/spatial_step2_pw_v22_plan.py",)
TMPP = M.TMP / "plan"
R_MAX = 10
PRICE = {"conservative": {"in": 2.5e-6, "out": 10e-6}, "provisional_official": {"in": 2.0e-6, "cached_in": 0.1e-6, "out": 10e-6, "regional_uplift": 0.10}}
UNITS = {
    "connectivity": {"title": "接続確認", "scene": "境南 1 班×3 班の初発 1 件（本人役 X）、その発話の解釈 1 件、FH の 1 回目の提案 1 件", "dialogues": 0, "calls": {"P": 1, "I": 1, "FH": 1}, "support": 0},
    "pilot": {"title": "独立した予備実験（必要な場合だけ）", "scene": "境南 1 班×3 班。同じ公開の初発を共有した FH・B 各 1 対話", "dialogues": 2, "calls": {"P": 2 + 2 * 2 * R_MAX, "I": 2 + 2 * R_MAX, "FH": R_MAX}, "support": R_MAX},
    "main": {"title": "本比較", "scene": "境南 1 班×3 班・1 班×5 班、各 2 反復、FH・B（8 対話）", "dialogues": 8, "calls": {"P": 4 * (2 + 2 * 2 * R_MAX), "I": 4 * (2 + 2 * R_MAX), "FH": 4 * R_MAX}, "support": 4 * R_MAX}}
PAST = {"P": ("pw-r2-20261215b", "P_persona_r2", "R2（12/15。画像 2 枚つきの本人役）"), "I": ("pw-i16-20261221a", "I_prime16", "v17（12/21。I′ v16 の単独の抽出 60 発話）"), "FH": ("s2B-main-20261208a", "G_full_history", "段階 B（12/8。全履歴の生成役。本文は今回より小さい）")}
COND = {
    "request": "【5】（RES-08・09）", "purpose": "変更後の最終の要求本文（v22 の処理・CONTRACT22・研究用ゾーニング図・CS2）から、接続確認・予備実験・本比較の呼び出し数・見込額・停止上限・時間・停止条件を更新する。どれも実行しない",
    "inputs": "受容しない台本（max）で 10 提案試行の FH・B を、2 場面で 1 回ずつ偽の HTTP で通した全ての本文の大きさ。支援処理の時間は、V22-6 の調整の台本の 3 つの基準案（候補 2.7 万・4.1 万・6.1 万）で測り直す。過去の実送信の使用量・応答時間は既存の台帳の実績（読むだけ）",
    "levels": {"stop_cap": "停止上限の案＝全ての論理呼び出しが 2 試行・入力は役割の最大の上界・出力は上限いっぱい・保守的な単価", "expected": "見込額＝1 試行・入力は上界の平均・出力は上限いっぱい・保守的な単価（事前確認の 30 米ドルはこの額に当てる。v21 と同じ定義）",
               "reference_measured": "参考（実績からの換算）＝1 試行・入力は過去の実送信の回帰（実トークン＝a×上界＋b）・出力は過去の平均・保守的な単価。FH は本文の大きさが過去と違うので外挿"},
    "price": {"values": PRICE, "note": "v17 の 2026-12-21 の確認記録の暫定値。今回は外部照会をしていない（最新の単価・地域の加算・キャッシュの扱いは未確認）"}, "model_cfg": SM.MODEL_CFG,
    "units": {k: {q: v[q] for q in ("title", "scene", "dialogues", "calls")} for k, v in UNITS.items()},
    "criteria": ["J1 10 提案試行の FH・B が両方の場面で終わり、全ての本文の境界の検査が正常", "J2 役割別の上界と、過去の実送信からの換算の根拠（件数・係数・残差・画像の枚数）を出す", "J2b 支援処理の時間を、採点表の記録なしで 3 つの基準案について測り、V22-6 と同じ案になる", "J3 3 つの実施単位の見込額・停止上限・参考の額・試行の上限・時間を分けて出す。30 米ドルの事前確認の要否と承認額 0 米ドルを明記する",
                 "J4 過去の実送信の打ち切り・失敗の件数から、I′ の技術失敗で対話が止まる見込みを出す", "J5 予備実験でしか確かめられない事項と、接続確認・無送信で足りる事項を分け、実施・省略の判断材料を示す", "J6 未確認の情報と、実施判断の前に確かめる事項を残す"],
    "not_claimed": "見積り。承認・実行可能の判定を兼ねない"}


def regress(run, role):
    rows = [r for r in SM.rows(SM.REAL_LEDGER) if r.get("run_id") == run and r.get("role") == role and r.get("status") == "ok" and r.get("prompt_tokens")]
    x, y = [float(r["est_input_tokens"]) for r in rows], [float(r["prompt_tokens"]) for r in rows]
    n, mx, my = len(x), sum(x) / len(x), sum(y) / len(y)
    a = sum((p - mx) * (q - my) for p, q in zip(x, y)) / sum((p - mx) ** 2 for p in x)
    b = my - a * mx
    ct = sorted(r["completion_tokens"] for r in rows)
    la = sorted(r["latency_ms"] / 1000 for r in rows)
    fin = {}
    for r in rows:
        fin[str(r.get("finish_reason"))] = fin.get(str(r.get("finish_reason")), 0) + 1
    return {"n": n, "slope": round(a, 5), "intercept": round(b, 1), "resid_sd": round(math.sqrt(sum((q - a * p - b) ** 2 for p, q in zip(x, y)) / n), 1), "bound_range": [min(x), max(x)], "ratio_of_sums": round(sum(y) / sum(x), 4), "max_prompt_over_bound": round(max(q / p for p, q in zip(x, y)), 4), "completion_mean": round(sum(ct) / n, 1),
            "completion_p90": ct[int(0.9 * n)], "completion_max": ct[-1], "latency_median_sec": round(la[n // 2], 1), "latency_p90_sec": round(la[int(0.9 * n)], 1), "n_images": rows[0].get("n_images"), "reasoning_effort": rows[0].get("reasoning_effort"), "reasoning_tokens_total": sum(r.get("reasoning_tokens") or 0 for r in rows),
            "finish_reasons": fin, "model": rows[0].get("model"), "max_completion_tokens": rows[0].get("max_completion_tokens")}


def support_once(args):
    """V22-6 の調整の台本（B）の巡 k の支援処理だけを、採点表の記録なしで動かした時間。同じ案になることも照合する。"""
    import time
    k, path = args
    s = json.loads(Path(path).read_text(encoding="utf-8"))
    E = SM.EN.env21("CS2")
    ut = [u for u in s["utterances"] if u["round"] <= k]
    outs = {u: json.loads(v["raw"]) for u, v in s["iprime"].items() if v.get("raw") and int(u.split("-")[0][5:]) <= k}
    f = SM.EN.support21(E, modes=("B",))
    t0 = time.time()
    r = f(ut, outs, {}, s["proposals"][:k], s["attempt_log"][:k], k, "B", f"P{k + 1:03d}", {})
    return {"round": k, "sec": round(time.time() - t0, 1), "n_candidates": (r.get("candidates") or {}).get("n"), "same_choice": r.get("state_key") == s["proposals"][k]["state_key"]}


def cmd_plan(a):
    M.conditions("V22-8_plan", COND)
    with M.Unit("V22-8_plan", files=FILES_P, impl_files=IMPL_P, implemented="実施単位ごとの見積り") as u:
        c, crit, out = COND["criteria"], {}, {}
        if TMPP.exists():
            shutil.rmtree(TMPP)
        runs = {"1x3": [["N1x3_r1", ["FH", "B"]]], "1x5": [["N1x5_r1", ["FH", "B"]]]}
        with ThreadPoolExecutor(2) as ex:
            rc = dict(zip(runs, ex.map(lambda k: SM.child_run(EX.__file__, TMPP / k, {"plan": runs[k], "script": "max", "cap_usd": 100.0}), runs)))
        fin = [r for k in runs for r in SM.rows(TMPP / k / "final_bodies/final_log.jsonl")]
        sm = {k: SM.summarize(TMPP / k) for k in runs}
        out["max_dialogues"] = {k: {"returncode": rc[k][0], "dialogues": sm[k]["dialogues"], "n_sent": sm[k]["n_sent"], "by_role_sent": sm[k]["by_role_sent"]} for k in runs}
        crit[c[0]] = all(rc[k][0] == 0 for k in runs) and all(v["reason"] == "max_proposals_after_final_reaction" and v["n_proposals"] == R_MAX for k in runs for v in sm[k]["dialogues"].values()) and all(r["scan"]["ok"] for r in fin)
        st = lambda xs: {"n": len(xs), "min": min(xs), "mean": round(sum(xs) / len(xs), 1), "max": max(xs)}  # noqa: E731
        bd = {ro: st([r["input_tokens_bound"] for r in fin if r["role"] == ro]) for ro in ("P", "I", "FH")}
        past = {ro: dict(regress(run, role), source=src) for ro, (run, role, src) in PAST.items()}
        r2i = regress("pw-r2-20261215b", "I_prime3")
        out["bounds"], out["past_real_usage"] = bd, dict(past, I_prime3_R2=dict(r2i, source="R2（12/15。I′3。自然対話の発話の解釈）"))
        mo = {r: v["max_completion_tokens"] for r, v in SM.MODEL_CFG.items()}
        pc = PRICE["conservative"]
        est_in = {ro: past[ro]["slope"] * bd[ro]["mean"] + past[ro]["intercept"] for ro in bd}
        out["reference_input_tokens"] = {ro: round(v) for ro, v in est_in.items()}
        crit[c[1]] = all(past[ro]["n"] >= 8 for ro in past) and past["P"]["n_images"] == 2 and all(past[ro]["max_prompt_over_bound"] < 1 for ro in past)
        from multiprocessing import Pool
        st_path = M.TMP / "trace" / "T2_1x3_adjust" / "states" / "N1x3_T2_B_state.json"
        with Pool(3) as pool:
            tm = pool.map(support_once, [(k, str(st_path)) for k in range(3)], chunksize=1)
        sup = [x["sec"] for x in tm]
        out["support_sec"] = {"measured": tm, "mean": round(sum(sup) / len(sup), 1), "max": max(sup), "growth_note": "候補の数は基準案の物体が増えると増えるので、後の試行ほど長い", "note": "方式 B だけの採点・採点表の記録なし。3 つの基準案を同時に動かした値（10 コア）。V22-6 の時間は、採点表の記録と並列の負荷を含む"}
        crit[c[2]] = all(x["same_choice"] for x in tm)
        plans = {}
        for k, un in UNITS.items():
            cl = un["calls"]
            cap = sum(cl[r] * 2 * (bd[r]["max"] * pc["in"] + mo[r] * pc["out"]) for r in cl)
            exp = sum(cl[r] * (bd[r]["mean"] * pc["in"] + mo[r] * pc["out"]) for r in cl)
            refm = sum(cl[r] * (est_in[r] * pc["in"] + past[r]["completion_mean"] * pc["out"]) for r in cl)
            llm = sum(cl[r] * past[r]["latency_p90_sec"] for r in cl)
            sp, sx = un["support"] * (out["support_sec"]["mean"] or 0), un["support"] * (out["support_sec"]["max"] or 0)
            plans[k] = {"title": un["title"], "scene": un["scene"], "dialogues": un["dialogues"], "logical_calls": cl, "attempt_cap": 2 * sum(cl.values()), "stop_cap_usd": round(cap, 2), "expected_usd": round(exp, 2), "reference_measured_usd": round(refm, 2),
                        "reference_measured_with_regional_uplift_usd": round(refm * 1.1, 2), "needs_pre_confirmation_30usd": exp >= 30, "stop_cap_over_30usd": cap >= 30, "minutes_max_10_proposals": {"llm_wait_p90": round(llm / 60, 1), "support": round(sp / 60, 1), "total_sequential": round((llm + sp) / 60, 1), "total_if_all_attempts_take_max_measured": round((llm + sx) / 60, 1)}}
        out["plans"] = plans
        out["approved_usd"] = 0
        crit[c[3]] = all(p["stop_cap_usd"] > p["expected_usd"] > p["reference_measured_usd"] > 0 for p in plans.values()) and out["approved_usd"] == 0
        p_len = (r2i["finish_reasons"].get("length", 0)) / r2i["n"]
        p16 = past["I"]["finish_reasons"].get("length", 0) / past["I"]["n"]
        stop = lambda p, n: round(1 - (1 - p * p) ** n, 4)  # noqa: E731
        out["iprime_failure_risk"] = {"R2_I3_length": [r2i["finish_reasons"].get("length", 0), r2i["n"]], "v17_I16_length": [past["I"]["finish_reasons"].get("length", 0), past["I"]["n"]], "per_call_rate": {"R2_I3": round(p_len, 4), "v17_I16": round(p16, 4)},
                                      "dialogue_stop_probability_if_independent": {"R2_I3_rate": {"6_calls": stop(p_len, 6), "22_calls": stop(p_len, 22)}, "v17_I16_rate": {"22_calls": stop(p16, 22)}},
                                      "note": "R2 の打ち切りは推論トークンが出力上限を使い切ったもの。v22 では打ち切りは不正な出力で、2 回続くと B の対話が未完了で止まる（FH には I′ がないので、この停止は B だけに起きる）。独立を仮定した目安で、I′ v16 の自然対話での頻度は未確認"}
        crit[c[4]] = r2i["n"] > 0 and past["I"]["n"] > 0
        out["pilot_decision"] = {
            "connectivity_or_no_send_is_enough": ["要求本文（画像 2 枚・JSON の出力指定・推論の設定）の受理、実際の入力トークンと上界の関係（接続確認の各 1 回）", "本人役・I′・FH の応答の形（接続確認。1 回では頻度は分からない）", "予約・精算・台帳・停止・再開・条件の照合（無送信で確認済み）", "情報境界の検査の動作（無送信で確認済み）"],
            "only_multi_round_dialogue": ["必要条件のない本人役が、どの巡で受容・変更要求・保留を選ぶか（すぐ受容して終わる、または 10 試行まで受容しない偏り）", "I′ が自然な複数巡の発話から、今回限りの依頼・優先・訂正の印を取り出すか", "本人役が自分の資料の文をそのまま述べる頻度（由来の照合が実際に働くか・止まるか）", "他者への言及・再要求・譲歩・代替の現れ方と、K1〜K7 の候補の規則の当たり方", "FH が複数巡で操作形式を守り続けるか、無効な編集の頻度"],
            "if_done": "費用と時間は上の表。やり直さず、本比較に合算しない。同じ場面（1 班×3 班）を本比較でも使うなら、予備の後に変えた点を条件書に残す", "if_skipped": "本比較の最初の組が実質的に最初の複数巡の観察になる。途中で条件を変えると本比較の一貫性が崩れるので、最初の組で重大な不具合が出た時の扱い（中止して新しい実行 ID でやり直すか）を先に決める必要がある",
            "material": "接続確認が正常でも、上の『複数巡でしか分からない』5 点は残る。教授相談の前に具体例が要るなら予備を行う理由があり、既存成果で相談が足りるなら省略できる。決めるのは著者・指導教員"}
        crit[c[5]] = len(out["pilot_decision"]["only_multi_round_dialogue"]) >= 3
        out["setting_differences"] = {"reasoning_effort": {"candidate": SM.MODEL_CFG["P"].get("reasoning_effort"), "v19_to_v21_draft": RN19.MODEL_CFG19["P"].get("reasoning_effort"), "all_past_real_runs": "low", "note": "v19〜v21 の案は推論の設定を指定していなかった（提供側の既定になる）。過去の実送信は全て low。v22 の候補は過去と同じ low にした。既定のままだと推論トークンが増え、打ち切り・費用の見込みが変わりうる"}}
        out["stop_conditions"] = ["呼び出しごと最大 2 試行（形式不正・空・打ち切り）。本人役・I′・FH のどれでも 2 回続けば、その対話を未完了で止める", "送信の有無・課金が不明な試行は留保して送り直さず、その対話を止める。通算 2 件で以後を止める", "停止上限（規則 A）・試行の上限・入力の上界の超過・4xx・承認や台帳の不一致・境界違反・条件の不一致で、以後の全ての対話を止める",
                                 "最新の有効な同一案への全員の明示受容で終了。最大 10 提案試行（最後の反応まで取る）。配置のない試行が 2 回続いたら止める", "意味的な成功を条件に対話をやり直さない"]
        out["unconfirmed"] = ["最新の単価・キャッシュの単価・地域の加算（暫定値のまま）", "モデル gpt-6.2-sol の現在の提供と、推論の設定・最大出力の扱い", "今回の画像（819×819 の研究用の図と公開配置図）の実トークン（過去の実績は R2 の画像での値）", "FH の大きな本文（上界の平均 " + str(round(bd["FH"]["mean"])) + "）での実トークンと応答時間（過去の実績は約 3,400）", "429 の課金の有無（今は課金不明として留保し送り直さない）"]
        crit[c[6]] = len(out["unconfirmed"]) >= 4
        out["roles_of_comparisons"] = {"FH_vs_B": "方式全体の比較（自然対話。履歴は方式ごとに分かれる）", "v19_A_B_E": "重みの方式の探索的な統制比較（固定した人工履歴）。自然対話の差を重み更新だけの差としない", "groups": "1〜4 班は実資料由来、5 班は AI 合成"}
        u.criteria = crit
        u.save("v8/v8_plan.json", M.head("V22-8_plan", "execution_units_and_estimates", FILES_P, criteria=crit, **out))
        u.findings = [f"{k}: 停止上限 {v['stop_cap_usd']}・見込額 {v['expected_usd']}・実績からの参考 {v['reference_measured_usd']} 米ドル" for k, v in plans.items()]
        u.unverified = out["unconfirmed"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("bounds", "reference_input_tokens", "plans", "iprime_failure_risk", "support_sec")}, ensure_ascii=False, default=str)[:4500])
    print(json.dumps(out["past_real_usage"], ensure_ascii=False)[:2500])


COMMANDS = {"plan": cmd_plan}
