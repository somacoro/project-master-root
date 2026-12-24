"""pw-dev-v28 V28-4: 実送信の前の確認。評価の仕様の固定、当日の公式資料、予備と本比較の全体の再見積り、送信本文と設計の固定、開始条件の一覧。送信しない・認証情報を読まない。1 つでも満たさなければ承認記録を作らない。

承認記録と設計の写しは、この記録の後に spatial_step2_pw_v28_real.py の design・approve が作る。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v28 as M  # noqa: E402
import spatial_step2_pw_v28_eval as EV  # noqa: E402
import spatial_step2_pw_v28_integ as IG  # noqa: E402
import spatial_step2_pw_v28_real as RE  # noqa: E402
import spatial_step2_pw_v28_sim as SM  # noqa: E402

sys.argv = _ARGV
CT, SD, V = SM.CT, SM.SD, M.V
UNIT = "V28-4_ready"
DOCS_CHECK = M.PROT / "official_docs_check_v28.json"
TMPR = M.TMP / "ready"
FILES = M.FILES + (__file__, RE.__file__, SM.__file__, EV.__file__)
IMPL = ("python-backend/analysis/spatial_step2_pw_v28_ready.py", "python-backend/analysis/spatial_step2_pw_v28_late.py")
# 過去の実送信（v24 の予備 34 件・v25 の I′ 5 件）の、文の部分のバイト数に対する実際の入力トークン（画像 2 枚を含む本人役は、その合計）の比の最大と、出力の見込み
OBS = {"P": {"in_per_byte": 0.42, "out": 160}, "I": {"in_per_byte": 0.27, "out": 1300}, "FH": {"in_per_byte": 0.42, "out": 220}}
PRIOR = {"B_10_attempts_usd": 0.9842, "FH_pair_extra_usd": 1.18193075, "B_10_attempts_sec": 3262, "FH_pair_extra_sec": 88.69, "source": "比較計画§7.6（v25 の B 試算と v24 の試行記録）"}

EVAL_SPEC = {
    "kind": "evaluation_spec_v28", "status": "実送信の前に固定。変えた時は旧い版を残し、posthoc_additions_v28.json に理由と前後を書く",
    "basis": "prereg_v28.json の evaluation・pilot。ここでは計算の対応だけを足す",
    "order": ["実行（画面には終わり方・配置・発話を出さない）", "evalfix（初発の公開発話だけを表示）", "一覧を書く", "evalfix（形の検査とハッシュの固定）", "evaluate（固定した一覧がなければ動かない）", "後続の発話の読み（later_readings_v28.json。語の規則の読み違いだけを直す。理由を書く）", "図・事例"],
    "wish_list": {"unit": "組 × 人物 × 項目。同じ発話の再述は 1 項目。一覧に入れない文は not_counted に理由を書く（検査が、どちらにも入らない文を拒否する）", "fields": ["id", "dialogue", "person", "label", "scope", "direction", "kind", "how", "public", "independent", "spans", "quantity", "note"],
                  "direction": {"+": "増やす・新しく置く", "-": "減らす", "maintain": "初期配置の値以上", "relation": "成り立つか（1／0）", "none": "向きを読めない・求めていない（非該当）"}, "writer": "Claude（AI）。第三者の注釈ではない"},
    "states": {"final": "最後の『提示済み』の有効案（本人が次の巡で見た案）。初期配置 P000 と比べる", "threshold": "向きの変化は、面積 0.1 ㎡、個数・席・区画 1 以上", "two_measures": "公開の測定（measurer）と独立の計算（facts25・paving26・social26）が食い違えば『未確定』", "missing": "未実行・有効案なし・技術的に未完了を『欠測』とし、理由を分ける。技術的に未完了の対話の最後の有効案は『途中の観測』の欄に置く",
               "partial": "単一の希望には使わない。複合の希望は、要素を別の項目にして並べ、要素の一部だけが達成の時に本文で『部分』と書く"},
    "reference_items": {"source": "v22 の評価側の参考項目（1・3・5 班）。D3（量の方向）と D4（存在・関係）を人物別・項目別に、初期配置と最終有効案で並べる", "not_used_as": "本人の必須条件・受容の条件・合計点", "not_measured": "測れない項目は理由とともに分母に残す"},
    "process": {"denominator": "（人物, 提案の時点）。重点が公開発話から分かる時だけ、重点の段・同時改善の機会を数える", "reference_set": "公開の環境の列挙（CS2）。FH では候補の集合ではなく参照として使い、実際の提案と分ける", "later_wishes": "初発の後の発話で具体化した希望は方式別。発話の時に見ていた案・直前の有効案・次の提示案の値と、本人・他者の次の反応"},
    "reactions": "受容・条件付き・保留・変更の要求・無回答を、見ていた案の ID と一緒に数える。見ていない案への反応は作らない",
    "checks_of_evaluation": ["Q1 全ての枠", "Q2 分母", "Q3 終了の再計算", "Q4 段のつながり", "Q5 照合", "Q6 採点表からの再計算"],
    "examples": "良好＝両者の初発の項目の改善が多く悪化がない対話、問題＝悪化・未反映・技術的未完了・解釈の誤りが最も多い対話。両方式から選んだ理由と一緒に示す",
    "pilot_checks": {"M1": "終わり方が 3 つの共通の終了条件のどれかで、停止がない（campaign_result と終了の再計算）", "M2": "有効案が 1 件以上あり、照合（選択・適用・提示・反応の対象）に不一致がない", "M3": "本人役に渡した図・説明のハッシュ。発話の全件の読み合わせ（評価側の記録に残す）",
                     "M4": "I′ の応答と受け側の記録の全件の読み合わせ。(a) (b) (c) のどれかがあれば不合格。軽い読み落としは件数と影響を記録", "M5": "評価の命令が例外なく終わり、Q1〜Q6 を満たす", "M6": "保存物の走査と v28 の通常領域の走査が 0 件", "M7": "送信・応答・精算・実台帳の行の一致、上限、課金不明", "M8": "本比較の見込み 24 米ドル以内・全体 30 米ドル未満"},
    "later_comparisons": {"rule1_vs_rule2": "方式 B の各試行の候補別の採点表（下限の由来・両方の規則の未達数・順位）を保存する", "A_B_E": "同じ公開の記録・候補の表から、重みだけを替えて再計算できる。今回の本文では個別の効果を言わない"},
    "not_claimed": "4 組の記述。検定・優劣の一般化・人の参加者への外挿・個別の機構（選択規則 2・人物別の重み・I′）の効果は言わない"}

CHECKS = {
    "S1": "V28-1〜V28-3 が全ての基準を満たして終わっている", "S2": "V28-1〜V28-3 の記録の実装（consensus_w28・組み立て・入口）が今の実装と同じ（V28-1 との差は、評価側だけの evaluate28.py の追加だけ）", "S3": "使う部品の単体テストが全て通る",
    "S4": "当日の公式資料の確認があり、予約・精算の単価が、最も高い入力（30 分の書込み）と出力に 10% を足した値以上。処理区分は default を明示し、違えば 3 倍までを留保して止める", "S5": "上限・論理呼び出し・試行・モデル・推論・出力の上限・費用の規則が、依頼【6】と同じ（単位の合計が全体の上限と同じで、残額を移さない）",
    "S6": "予備と本比較の合計の見込額が 30 米ドル未満で、各単位の上限以下。1 送信の予約の最大が上限の中で確保できる", "S7": "実台帳の行数・累計額・ハッシュが開始時と同じ", "S8": "実行 ID が実台帳・保存先・旧い承認と重ならない", "S9": "2 回組み立てた設計のハッシュが同じ",
    "S10": "予定（場面・方式・順序・反復）が事前条件と同じ。CS2・最大 10 試行・配置なし 2 回・選択規則 2・v26 と v28 の受け側の規則・舗装の表示案 A・研究用の図 1 枚と公開の配置図 1 枚。渡す材料に研究者が決めた必須条件・優先順位・譲歩幅がない",
    "S11": "U10 の事前の走査: v28 の保存物とコードに、評価側の識別値・私的資料の文が 0 件", "S12": "今回の実行 ID の承認記録がまだない", "S13": "送る画像の大きさが、入力の上界の根拠にした大きさ以下で、上界が公式資料の全ての換算規則の値以上", "S14": "評価の仕様が固定され、設計の identity に入っている",
    "S15": "実送信の入口から、後で読み込まれうるモジュールに、送信禁止の値を書くものがない", "S16": "全ての本文の入力の上界が 272,000 トークン（割増の境目）より小さい"}
COND = {"request": "■1・5・6", "purpose": "実送信の前の確認を 1 つの記録にまとめる。1 つでも満たさなければ承認記録を作らず、送信しない", "start_conditions": CHECKS, "evaluation_spec": "protocol/evaluation_spec_v28.json",
        "estimate_rule": {"expected": "本文の文字の部分のバイト数 × 過去の実応答の比の最大（画像を含む）× 単価 2.75 米ドル/100 万＋出力の見込み × 11 米ドル/100 万。10 提案試行まで続く対話を代用の支援処理で作って数える。§7.6 の見込みと比べて高い方を使う", "reserve": "送信のたびに（文のバイト数＋固定分＋画像 26,000/枚）× 2.75＋出力の上限 × 11 を予約し、規則 A で単位と全体の上限を確かめる",
                          "stop": "合計の見込みが 30 米ドル以上、または単位の上限を超えれば送信しない"}, "not_claimed": "上限の中で全ての試行が終わることは保証しない"}


def finals(d):
    return list({x["call_id"]: x for x in SM.rows(d / "final_bodies/final_log.jsonl")}.values())


def expect(x):
    o = OBS[x["role"]]
    return x["text_bytes"] * o["in_per_byte"] * SD.PRICE24["in"] + o["out"] * SD.PRICE24["out"]


def size_case(unit):
    """10 提案試行まで続く対話（代用の支援処理・関数の偽の HTTP）で、本文ごとの上界・予約・見込みを数える。"""
    from spatial_step2_pw_v22_ref import TU
    o = {"plan": RE.PLANS[unit], "support": "stub", "port": "fake", "run_id": SM.FAKE + "size-" + unit}
    s = SM.Sim28(TMPR / f"size_{unit}", unit, "fake", None, o, SM.S22.R19.SCRIPTS19["max"], TU.textmap20())
    s.fh_mock = lambda: IG.fh_mock(s.E["sc"])
    r = s.run()
    fin, out = finals(TMPR / f"size_{unit}"), {}
    for role in ("P", "I", "FH"):
        xs = [x for x in fin if x["role"] == role]
        if xs:
            out[role] = {"n": len(xs), "text_bytes_max": max(x["text_bytes"] for x in xs), "input_bound_max": max(x["input_tokens_bound"] for x in xs), "reserve_max_usd": round(max(x["worst_case_usd"] for x in xs), 6), "reserve_sum_usd": round(sum(x["worst_case_usd"] for x in xs), 4), "expected_usd": round(sum(expect(x) for x in xs), 4)}
    return {"by_role": out, "n_logical": len(fin), "expected_usd": round(sum(v["expected_usd"] for v in out.values()), 4), "reserve_max_usd": max(v["reserve_max_usd"] for v in out.values()), "halted": (r.get("halted") or {}).get("reason"), "ends": sorted({v["reason"] for v in r["dialogues"].values()}), "n_dialogues": len(r["dialogues"]),
            "images": sorted({tuple(i["size"]) for x in fin for i in x["images"]}), "n_images_per_persona_body": sorted({x["n_images"] for x in fin if x["role"] == "P"}), "images_elsewhere": sum(1 for x in fin if x["role"] != "P" and x["n_images"])}


def run_tests(suites=("w28", "w26", "w25", "w24", "w23", "w22")):
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)

    def one(t):
        r = subprocess.run([sys.executable, "-m", "unittest", f"tests.test_spatial_step2_pw_{t}"], capture_output=True, text=True, cwd=HERE.parent, env=env, stdin=subprocess.DEVNULL)
        x = r.stdout + r.stderr
        n = [ln for ln in x.splitlines() if ln.startswith("Ran ")]
        return t, {"ran": int(n[-1].split()[1]) if n else None, "ok": r.returncode == 0 and "\nOK" in x, "tail": x[-300:] if r.returncode else None}
    with ThreadPoolExecutor(4) as ex:
        return dict(ex.map(one, suites))


def impl_without(name):
    """consensus_w28 から 1 ファイルを除いた時のハッシュ（V28-1 の後に足したのがその 1 つだけかを確かめる）。"""
    src = HERE.parent / "plaza_backend/consensus_w28"
    with tempfile.TemporaryDirectory(dir=TMPR) as t:
        d = Path(t) / "consensus_w28"
        d.mkdir()
        for p in src.glob("*.py"):
            if p.name != name:
                shutil.copy(p, d / p.name)
        return V._dir_sha(d)


def conditions_of(s):
    pre = V.load(M.PROT / "prereg_v28.json")
    want = {"pilot": [["N1x3_p1", ["B"]]], "main": [[d, list(ms)] for d, ms in pre["main"]["plan"]]}[s.unit]
    first = s.plan[0][0]
    cfg = s.cfg(first, s.plan[0][1][0], support=SM.S24.S21.stub_support21(s.E))
    fg = {v["sha256"] for v in SM.S22.specs_figs()[1].values()}
    mats = {d: s.mat[d] for d, _ in s.plan}
    priv = json.dumps([[mats[d][0][p] for p in SM.PERSONS] for d in mats], ensure_ascii=False, default=str)
    ms28 = s.cond["method_settings28"]
    r = {"plan_as_preregistered": [[d, list(ms)] for d, ms in s.plan] == want, "pairs": {d: list(s.pair[d]) for d, _ in s.plan}, "cs": s.o["cs"], "max_proposals": cfg["max_proposals"], "max_consecutive_no_layout": cfg["max_consecutive_no_layout"], "support": s.o["support"], "selection_rule": ms28["selection_rule"], "modes": ms28["modes"],
         "rules26_all_on": all(bool(v) for v in ms28["rules26"].values()), "rules28_all_on": all(bool(v) for v in ms28["rules28"].values()), "persona_quantities": ms28["persona_quantities"], "output_origin": ms28["output_origin"], "research_figures_only": all(set(m[1]) <= fg for m in mats.values()),
         "researcher_conditions_in_materials": any(k in priv for k in ("必要条件\"", "required_conditions", "acceptance_conditions", "priority_order", "譲歩"))}
    ok = r["plan_as_preregistered"] and all(r["pairs"][d] == ([1, 3] if "1x3" in d else [1, 5]) for d in r["pairs"]) and r["cs"] == "CS2" and r["max_proposals"] == 10 and r["max_consecutive_no_layout"] == 2 and r["support"] == "real" and str(r["selection_rule"]) == "2" and r["modes"] == ["B"] and r["rules26_all_on"] and r["rules28_all_on"] \
        and r["output_origin"] == "real_llm" and r["research_figures_only"] and not r["researcher_conditions_in_materials"]
    return r, ok


def write_spec():
    d = dict(EVAL_SPEC, prereg_sha256=M.prereg_sha(), code_at_fixing={p.name: M.file_sha16(p) for p in (Path(EV.__file__), HERE.parent / "plaza_backend/consensus_w28/evaluate28.py")}, reference_items_sha16=M.file_sha16(EV.REF22))
    if SM.SPEC.exists():
        if V.load(SM.SPEC) != json.loads(json.dumps(d, ensure_ascii=False)):
            raise SystemExit("固定した評価の仕様と、今の仕様が違う。旧い版を残し、posthoc に書いてから進める")
        return
    M.check_normal(json.dumps(d, ensure_ascii=False), "evaluation_spec", SM.SPEC.name)
    V.jdump(SM.SPEC, d)


def cmd_ready(a):
    import spatial_step2_pw_v28_end as EN_
    if any(RE.approval_path(n).exists() for n in RE.RUN_IDS):
        raise SystemExit("今回の実行 ID の承認記録がすでにある。実施前の確認をやり直さない")
    M.conditions(UNIT, COND)
    write_spec()
    with M.Unit(UNIT, files=FILES, impl_files=IMPL, implemented="実送信の前の確認・全体の再見積り・評価の仕様の固定") as u:
        t0, out, ok = time.time(), {}, {}
        shutil.rmtree(TMPR, ignore_errors=True)
        TMPR.mkdir(parents=True)
        with ThreadPoolExecutor(4) as ex:
            ft, fl = ex.submit(run_tests), ex.submit(lambda: subprocess.run([sys.executable, str(HERE / "spatial_step2_pw_v28_late.py")], capture_output=True, text=True, cwd=HERE.parent, env=dict(os.environ, PLAZA_API_DISABLED="1"), stdin=subprocess.DEVNULL))
            out["size_case"] = {n: size_case(n) for n in RE.RUN_IDS}
            q = fl.result()
            out["tests"], out["late_imports"] = ft.result(), json.loads(q.stdout.strip().splitlines()[-1]) if q.returncode == 0 else {"ok": False, "error": q.stderr[-300:]}
        us, vk = M.progress_load()["units"], M.version_key()
        un = {n: V.load(M.latest(M.RUN28 / f)) for n, f in (("V28-1_rule", "v1/v1_rule.json"), ("V28-2_regress", "v2/v2_regress.json"), ("V28-3_integ", "v3/v3_integ.json"))}
        out["units"] = {n: {"status": us[n]["status"], "all_ok": bool(d["criteria"]) and all(d["criteria"].values()), "impl28": (d.get("version_key") or {}).get("impl28")} for n, d in un.items()}
        out["impl28"] = {"now": vk["impl28"], "without_evaluate28": impl_without("evaluate28.py")}
        ds = {n: [RE.build(n) for _ in range(2)] for n in RE.RUN_IDS}
        out["code_sha_same_as_integration"] = un["V28-3_integ"].get("code_sha") == SM.code_sha()
        out["design_sha256"], out["conditions_sha256"] = {n: x[0].design["design_sha256"] for n, x in ds.items()}, {n: x[0].control.sha256 for n, x in ds.items()}
        out["implementation_version"], out["run_ids"] = ds["pilot"][0].cond["identity"]["implementation_version"], dict(RE.RUN_IDS)
        out["identity"], out["caps"] = {n: x[0].cond["identity"] for n, x in ds.items()}, {n: x[0].design["caps"] for n, x in ds.items()}
        led, ss = SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9), V.load(SM.START)["ledger"]
        out["ledger"] = led
        cx = {n: conditions_of(SM.Sim28(TMPR / f"cond_{n}", n, "real", None, plan=RE.PLANS[n], run_id=RE.RUN_IDS[n], prior_runs=RE.prior_of(n))) for n in RE.RUN_IDS}
        out["run_conditions"] = {n: x[0] for n, x in cx.items()}
        sizes = sorted({tuple(x) for c in out["size_case"].values() for x in c["images"]})
        out["image_bound"] = {"per_image_reserved": SD.IMAGE_TOKENS24, "max_patches_allowed": SD.IMAGE_PATCHES24, "table": [SD.image_bound_table24(s) for s in sizes]}
        pr = PRIOR
        plan_prior = {"pilot": pr["B_10_attempts_usd"], "main": 4 * (pr["B_10_attempts_usd"] + pr["FH_pair_extra_usd"])}
        unit_usd = {n: round(max(out["size_case"][n]["expected_usd"], plan_prior[n]), 4) for n in RE.RUN_IDS}
        out["estimate"] = {"total_usd": round(sum(unit_usd.values()), 4), "unit_usd": unit_usd, "from_bodies": {n: out["size_case"][n]["expected_usd"] for n in RE.RUN_IDS}, "from_plan_7_6": {n: round(v, 4) for n, v in plan_prior.items()}, "rule": "高い方", "time": {"pilot_sec_if_10_attempts": pr["B_10_attempts_sec"], "main_sec_if_all_10_attempts": round(4 * (pr["B_10_attempts_sec"] + pr["FH_pair_extra_sec"]))}}
        sc = EN_.final_scan("ready")
        out["u10"] = {k: sc[k] for k in ("n_markers", "v28_out", "v28_code", "diff_added_lines", "n_unknown", "ok")}
        off, lim = V.load(DOCS_CHECK), CT.UNIT_LIMITS28
        p1 = off["price_per_1M_usd_standard_short_context"]
        ok["S1"] = all(v["status"] == "done" and v["all_ok"] for v in out["units"].values())
        ok["S2"] = out["units"]["V28-3_integ"]["impl28"] == vk["impl28"] and out["code_sha_same_as_integration"] and all(v["impl28"] in (vk["impl28"], out["impl28"]["without_evaluate28"]) for v in out["units"].values())
        ok["S3"] = all(t["ok"] and t["ran"] for t in out["tests"].values())
        ok["S4"] = off["checked_on"].startswith(time.strftime("%Y-%m-%d")) and off["model"]["listed"] and not off["model"]["deprecation_notice"] and SD.PRICE24["in"] * 1e6 >= p1["cache_write_30m"] * 1.1 - 1e-9 and SD.PRICE24["out"] * 1e6 >= p1["output"] * 1.1 - 1e-9 and SD.SERVICE_TIER24 == "default" and SD.TIER_WORST_MULTIPLIER24 >= 3
        ok["S5"] = all(x[0].design["caps"][k] == lim[n][k] for n, x in ds.items() for k in ("approved_usd", "max_attempts", "logical_calls")) and all(x[0].design["budget_rule"] == "A" and x[0].design["caps"]["max_transport_attempts_per_call"] == 2 and x[0].design["caps"]["max_billing_unknown"] == 2 for x in ds.values()) \
            and all(all(m["model"] == "gpt-6.2-sol" and m["reasoning_effort"] == "low" and m["service_tier"] == "default" and m["max_completion_tokens"] == {"P": 1000, "I": 4000, "FH": 1500}[r] for r, m in x[0].model_cfg.items()) for x in ds.values()) and {n: v["approved_usd"] for n, v in lim.items()} == {"pilot": 3.0, "main": 24.0} \
            and sum(v["approved_usd"] for v in lim.values()) == CT.GLOBAL28["cap_usd"] == 27.0 and sum(v["max_attempts"] for v in lim.values()) == CT.GLOBAL28["max_attempts"] == 680 and sum(sum(v["logical_calls"].values()) for v in lim.values()) == CT.GLOBAL28["max_logical_calls"] == 340
        sz = out["size_case"]
        ok["S6"] = out["estimate"]["total_usd"] < 30 and all(unit_usd[n] <= lim[n]["approved_usd"] for n in unit_usd) and all(unit_usd[n] + sz[n]["reserve_max_usd"] <= lim[n]["approved_usd"] for n in unit_usd) and sz["pilot"]["n_logical"] == 44 and sz["main"]["n_logical"] == 296 and all(c["halted"] is None and c["ends"] == ["max_proposals_after_final_reaction"] for c in sz.values())
        ok["S7"] = led["rows"] == ss["rows"] and led["sha256"] == ss["sha256"] and abs(led["usd"] - ss["usd_cost_plus_reserved"]) <= 5.1e-8 and abs(led["usd"] - SM.start_state()["usd"]) < 1e-9
        ok["S9"] = all(x[0].design["design_sha256"] == x[1].design["design_sha256"] for x in ds.values())
        ok["S10"], ok["S11"] = all(x[1] for x in cx.values()) and all(c["n_images_per_persona_body"] == [2] and c["images_elsewhere"] == 0 for c in sz.values()), sc["ok"]
        ok["S12"] = not any(RE.approval_path(n).exists() for n in RE.RUN_IDS)
        ok["S13"] = bool(sizes) and all(t["patches"] <= SD.IMAGE_PATCHES24 and t["max"] <= SD.IMAGE_TOKENS24 for t in out["image_bound"]["table"])
        ok["S14"] = SM.SPEC.exists() and all(i["criteria_sha256"] == CT.file_sha28(SM.SPEC) for i in out["identity"].values())
        ok["S15"] = out["late_imports"]["ok"]
        ok["S16"] = all(r["input_bound_max"] < 272000 for c in sz.values() for r in c["by_role"].values())
        used = {r.get("run_id") for r in SM.rows(SM.REAL_LEDGER)}                  # 全ての確認の後に見直す
        out["real_dirs_exist_after_checks"] = {n: RE.real_dir(n).exists() for n in RE.RUN_IDS}
        ok["S8"] = not (set(RE.RUN_IDS.values()) & used) and not any(out["real_dirs_exist_after_checks"].values()) and all(r.startswith("nd28-") for r in RE.RUN_IDS.values())
        crit = {f"{k} {v}": bool(ok[k]) for k, v in CHECKS.items()}
        out["all_ok"], out["sec"] = len(ok) == len(CHECKS) and all(ok.values()), round(time.time() - t0, 1)
        u.criteria = crit
        u.save("v4/v4_ready.json", M.head(UNIT, "start_conditions", FILES, criteria=crit, official_docs=M.rel_root(DOCS_CHECK), **out))
        u.findings = [f"見込額 予備 {unit_usd['pilot']}・本比較 {unit_usd['main']}・合計 {out['estimate']['total_usd']} 米ドル（上限 3.00・24.00・27.00、停止の条件 30）", f"1 送信の予約の最大 予備 {sz['pilot']['reserve_max_usd']}・本比較 {sz['main']['reserve_max_usd']} 米ドル"]
        u.unverified = ["実際の使用量・応答時間"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("estimate", "size_case", "units", "impl28", "tests", "run_conditions", "u10", "design_sha256")}, ensure_ascii=False, default=str)[:7000])


COMMANDS = {"ready": cmd_ready}
