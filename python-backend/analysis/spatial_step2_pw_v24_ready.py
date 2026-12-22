"""pw-dev-v24【4】・【5】: 実施前の確認（V24-5 ready）。当日の公式資料の確認の記録、画像の入力上界の根拠、実際の送信本文ごとの予約額・見込額、条件書と設計のハッシュ、開始条件の一覧。送信しない・認証情報を読まない。

v23 からの差: 予備実験の条件の確認（S10）は一時領域の組み立てで行う（v23 は初期配置図を実の保存先に描き、保存先が未使用という自分の開始条件を壊した）。承認記録の重複（S12）は、今回の実行 ID だけを調べる。最後に、実の保存先が未使用のままかを見直す。
"""
import gzip
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v24 as M  # noqa: E402
import spatial_step2_pw_v24_real as RE  # noqa: E402
import spatial_step2_pw_v24_sim as SM  # noqa: E402

sys.argv = _ARGV
CT, SD, V = SM.CT, SM.SD24, M.V
DOCS_CHECK = M.PROT / "official_docs_check_2026-12-22.json"
TMPR = M.TMP / "ready"
FILES_R = M.FILES + (__file__, RE.__file__, SM.__file__)
IMPL_R = ("python-backend/analysis/spatial_step2_pw_v24_ready.py", "python-backend/analysis/spatial_step2_pw_v24_real.py")
OBS = {"P": {"ratio": 0.28, "out": 101}, "I": {"ratio": 0.25, "out": 166}, "FH": {"ratio": 0.28, "out": 114}}          # 過去の実応答（v17 までの台帳）での、実入力÷文の上界・出力の平均
IMG_EXPECT = 1700                                                       # 見込みの画像 1 枚の入力（パッチ式の表の最大の倍率 2.46×676＝1,663。見込みだけに使い、予約には使わない）
OFFICIAL = {
    "kind": "official_docs_check_v24", "checked_on": "2026-12-22（この依頼の開始後）", "how": "公開の公式資料のページを読んだ（全て HTTP 200）。研究の情報は送っていない。トークンを数える API は使っていない（送信に当たるため）",
    "pages": ["https://developers.openai.com/api/docs/" + x for x in ("models/gpt-6.2-sol", "pricing", "guides/images-vision", "guides/prompt-caching", "guides/reasoning", "guides/fast-mode", "guides/priority-processing", "guides/flex-processing", "guides/structured-outputs", "guides/token-counting", "guides/rate-limits")] + ["https://developers.openai.com/api/reference（Chat Completions の作成）"],
    "model": {"listed": True, "status": "Latest", "deprecation_notice": False, "chat_completions": True, "input": "文・画像", "output": "文", "context": 1050000, "max_input": 922000, "max_output": 128000, "reasoning": "対応。effort の none は受け付けない"},
    "json_output": "Chat Completions の JSON mode（response_format=json_object）は資料に載っている。本文に JSON で返す指示が要る（今回の 3 役割の指示文に入っている）。モデルのページは structured_outputs の対応を挙げ、JSON mode には触れていない → 接続確認で確かめる",
    "price_per_1M_usd_standard_short_context": {"input": 2.0, "cached_read": 0.10, "cache_write_30m": 2.5, "cache_write_12h": 5.0, "output": 10.0, "applies_up_to_input_tokens": 272000}, "price_over_272K": "入力・キャッシュは 2 倍、出力は 1.5 倍（要求の全体）。今回の上界は 272K より小さく、超える要求は送らない",
    "processing_tiers": {"parameter": "service_tier（既定は auto＝プロジェクトの設定しだい）", "standard": "default を明示すると標準の処理・標準の料金", "fast": "2 倍（応答には priority と出る）", "ultrafast": "3 倍（2027-03-01 から 6 倍）", "batch": "0.5 倍（別の経路）", "flex": "このモデルの料金表にない", "response": "指定すると、実際に使われた区分が応答に入る（指定と違うことがある）"},
    "this_run": "要求に service_tier=default を明示し、応答の区分を保存する。default でない・入っていない時は設定の異常として止め、3 倍までの最大額を留保する",
    "regional_uplift": "2026-03-05 以後の公開モデルは、地域の処理先・FedRAMP で 10% 加算。このアカウントに当たるかは資料では分からない → 予約・精算の単価に 10% を入れる", "prompt_caching": "既定で有効（1,024 トークン以上・保持 30 分）。12 時間の保持は明示した時だけ（今回は指定しない）。読出しは安いが、予約・精算では全ての入力を 30 分の書込みの単価で数える",
    "reasoning_tokens": "出力として課金され、出力上限（max_completion_tokens）に含まれる",
    "images": "detail=high・819×819 を 2 枚。gpt-6.2-sol は、画像の換算表（パッチの倍率・タイル）のどちらにも載っていない。そこで、資料にある全ての換算規則をこの大きさに当てた最大（gpt-4o-mini のタイル式 25,501）を上回る 26,000 を 1 枚の上界にする。v23 の 6,000 は試算値だったので使わない",
    "not_stated": ["gpt-6.2-sol の画像の換算の式そのもの（上界は全規則の最大で代える。実際の使用量が上界を超えたら停止）", "reasoning_effort=low がこのモデルで使えるという明記（none は不可とだけある。過去の実行では受理）", "打切り・429・タイムアウトの時の課金（課金不明として留保する）"]}
CHECKS = {
    "S1": "作業単位 V24-1〜V24-4 が全ての基準を満たして終わっている", "S2": "V24-2〜V24-4 の記録の実装（consensus_w24）が今の実装と同じ。V24-1 は、その実行の時の写しとの差が保存物の走査（savedscan24）だけ（解釈・記録・支援・評価の処理は同じ）", "S3": "単体テスト（v24 と、読み込む旧版）が全て通る", "S4": "公式資料の確認が今日の日付であり、今の単価・処理区分・モデルの設定が条件と合う",
    "S5": "両単位の上限・論理呼び出し・試行・モデル・処理区分・出力上限・予算の規則が、依頼【5】の範囲と同じ", "S6": "見込額が 30 米ドル未満で各単位の停止上限以下。接続確認は、6 試行の全てを予約しても上限（1.00 米ドル）以下。予備実験は、74 論理呼び出しの初回の予約の合計が上限以下",
    "S7": "実台帳の行数・額・ハッシュが開始時と同じ", "S8": "実行 ID が実台帳・保存先と重ならない（全ての確認の後にも見直す）", "S9": "2 回組み立てた設計のハッシュが同じで、接続確認と予備実験の共通の条件が、上限・台帳・識別の欄を除いて同じ",
    "S10": "予備実験の条件（一時領域の組み立てで確認）: 1 班×3 班・FH と B・初発共有・CS2・最大 10 試行・配置なし 2 回・必要条件なし・研究用の図・画像 2 枚", "S11": "U10: v24 の保存物・コード・追加した行に、評価側の識別値・私的資料の一致がない", "S12": "今回の実行 ID の承認記録がまだない。旧い承認記録（v23 など）は残っていてよく、使わない",
    "S13": "画像の入力上界: 実際に送る全ての画像が、上界の根拠にした大きさ以下で、上界が資料の全ての換算規則の値以上", "S14": "条件書・評価方法・送信処理・使用版が固定されている（V24-6〜V24-8 の条件、実行版、設計のハッシュ）",
    "S15": "実送信の入口だけを読み込んだ状態から、実行（run）の経路の関数が後で読み込みうるモジュールに、送信禁止の値を書くものがない（v23 の停止の原因と同じ経路が残っていない）"}
COND = {"request": "【4】・【5】", "purpose": "実送信の前の確認を、1 つの記録にまとめる。1 つでも満たさなければ承認記録を作らず、送信しない", "start_conditions": CHECKS, "official_docs": OFFICIAL,
        "estimate_rule": {"reserve": "実際の本文ごと: （文の UTF-8 バイト数＋固定分＋画像 26,000/枚）× 2.75 米ドル/100 万＋出力の上限 × 11 米ドル/100 万。送る前に、規則 A（精算額＋留保＋未精算の予約＋次の最大額 ≤ 上限）で毎回確かめる",
                          "size_case": "10 提案試行まで続く対話（P 42・I′ 22・FH 10 の本文）を代用の支援処理で作り、本文ごとの予約を合計する", "expected": "文の上界 × 過去の実応答の比＋画像 1 枚 1,700、出力は過去の平均の 3 倍（参考の見込み。保証ではない）", "observed": OBS,
                          "connect_cap_note": "依頼の上限 0.72 では、画像の上界を 26,000 に上げたため、6 試行の全ての予約（約 0.78）が収まらなかった。利用者の追加の指示で上限は 1.00 になった（protocol/request_addendum_pw_v24_2026-12-22_connect_cap.md）。試行の数・予備実験の上限は変わっていない"},
        "criteria": [f"{k} {v}" for k, v in CHECKS.items()], "not_claimed": "停止上限の中で全ての試行が終わることは保証しない。JSON 出力・推論の設定・画像 2 枚の受理・処理区分の実際の値は、接続確認で初めて分かる"}


def finals(d):
    return list({x["call_id"]: x for x in SM.rows(d / "final_bodies/final_log.jsonl")}.values())


def expect(x):
    o = OBS[x["role"]]
    n = int(x["n_images"] or 0)
    return ((x["input_tokens_bound"] - n * SD.IMAGE_TOKENS24) * o["ratio"] + n * IMG_EXPECT) * SD.PRICE24["in"] + 3 * o["out"] * SD.PRICE24["out"]


def size_case():
    from spatial_step2_pw_v22_ref import TU
    s = SM.Sim24(TMPR / "size", {"plan": RE.PLANS["pilot"], "unit": "pilot", "approved_usd": 60.0, "run_id": SM.FAKE + "size"}, SM.S22.R19.SCRIPTS19["max"], TU.textmap20())
    r = s.run()
    fin, out = finals(TMPR / "size"), {}
    for role in ("P", "I", "FH"):
        xs = [x for x in fin if x["role"] == role]
        out[role] = {"n": len(xs), "bound_max": max(x["input_tokens_bound"] for x in xs), "reserve_max_usd": round(max(x["worst_case_usd"] for x in xs), 6), "reserve_sum_usd": round(sum(x["worst_case_usd"] for x in xs), 6), "expected_usd": round(sum(expect(x) for x in xs), 6)}
    return {"by_role": out, "n_logical": len(fin), "all_first_attempts_reserved_usd": round(sum(v["reserve_sum_usd"] for v in out.values()), 4), "expected_usd": round(sum(v["expected_usd"] for v in out.values()), 4), "halted": r["halted"], "ends": r["dialogues"], "images": sorted({(tuple(i["size"])) for x in fin for i in x["images"]})}


def connect_case():
    import spatial_step2_pw_v24_exec as XE
    s = RE.build(TMPR / "connect", "connect", "fake", None, {"port": "fake"}, XE.SCRIPTS["rep"], XE.textmap())
    s.fh_mock = lambda: XE.fh_mock(s.E["sc"])
    s.run()
    fin = finals(TMPR / "connect")
    w = {x["role"]: x["worst_case_usd"] for x in fin}
    t = sorted(w.values(), reverse=True)
    return {"reserve_usd": w, "three_first_attempts_usd": round(sum(t), 6), "six_attempts_usd": round(2 * sum(t), 6), "expected_usd": round(sum(expect(x) for x in fin), 4), "images": sorted({tuple(i["size"]) for x in fin for i in x["images"]})}


def run_tests():
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)

    def one(t):
        r = subprocess.run([sys.executable, "-m", "unittest", f"tests.test_spatial_step2_pw_{t}"], capture_output=True, text=True, cwd=HERE.parent, env=env, stdin=subprocess.DEVNULL)
        x = r.stdout + r.stderr
        n = [ln for ln in x.splitlines() if ln.startswith("Ran ")]
        return t, {"ran": int(n[-1].split()[1]) if n else None, "ok": r.returncode == 0 and "\nOK" in x}
    with ThreadPoolExecutor(4) as ex:
        return dict(ex.map(one, ("w24", "w23", "w22", "w21", "w20", "w19")))


def strip(d):
    """接続確認と予備実験の共通の条件（識別・対話の名前・上限を除く）。"""
    c = json.loads(json.dumps(d["conditions"], default=str))
    ident = c.pop("identity", None) or {}
    c.pop("sha256", None)
    c["dialogues"] = [{"persons": v["persons"]} for v in c["dialogues"].values()]
    return {**{k: v for k, v in c.items() if k not in ("caps", "budget")}, "version": ident.get("implementation_version"), "request": ident.get("request_sha256"), "amendment": ident.get("amendment_sha256")}, {k: v for k, v in (c.get("budget") or {}).items() if not k.startswith(("cap", "max_", "logical", "approved"))}


def pilot_conditions():
    """予備実験の条件の中身。初期配置図などの描画は一時領域で行い、実の保存先に触れない。"""
    P = RE.build(TMPR / "pilot_conditions", "pilot", "real")
    mat = P.mat["N1x3_r1"]
    fg = {v["sha256"] for v in SM.S22.specs_figs()[1].values()}
    cfg = P.cfg("N1x3_r1", "FH")
    priv = json.dumps([mat[0][p] for p in SM.PERSONS], ensure_ascii=False)
    pc = {"pair": list(P.pair["N1x3_r1"]), "plan": RE.PLANS["pilot"], "cs": P.o["cs"], "max_proposals": cfg["max_proposals"], "max_consecutive_no_layout": cfg["max_consecutive_no_layout"], "n_figures": len(mat[1]), "research_figures_only": set(mat[1]) <= fg, "support": P.o["support"],
          "required_conditions_in_materials": any(k in priv for k in ("必要条件\"", "required_conditions", "acceptance_conditions")), "unit": P.cond["identity"]["unit"]}
    ok = pc["pair"] == [1, 3] and pc["plan"] == [["N1x3_r1", ["FH", "B"]]] and pc["cs"] == "CS2" and pc["max_proposals"] == 10 and pc["max_consecutive_no_layout"] == 2 and pc["research_figures_only"] and pc["n_figures"] == 2 and not pc["required_conditions_in_materials"] and pc["support"] == "real" and pc["unit"] == "pilot"
    return pc, ok, P.design["design_sha256"]


def cmd_ready(a):
    import spatial_step2_pw_v24_end as EN_
    import spatial_step2_pw_v24_evalpilot as EP
    if any(RE.approval_path(n).exists() for n in RE.RUN_IDS):
        raise SystemExit("今回の実行 ID の承認記録がすでにある。実施前の確認をやり直さない")
    if not DOCS_CHECK.exists():
        V.jdump(DOCS_CHECK, OFFICIAL)
    M.conditions("V24-5_ready", COND)
    M.conditions("V24-6_connect", RE.COND_CONNECT)                          # 実施の前に固定する
    M.conditions("V24-7_pilot", RE.COND_PILOT)
    M.conditions("V24-8_eval", EP.COND)
    with M.Unit("V24-5_ready", files=FILES_R, impl_files=IMPL_R, implemented="実施前の確認・画像の入力上界の根拠・予約額と見込額・設計のハッシュ") as u:
        t0, crit, out = time.time(), {}, {}
        shutil.rmtree(TMPR, ignore_errors=True)
        TMPR.mkdir(parents=True)
        with ThreadPoolExecutor(2) as ex:
            ft, fc = ex.submit(run_tests), ex.submit(size_case)
            out["tests"], out["size_case"] = ft.result(), fc.result()
        out["connect_case"] = connect_case()
        q = subprocess.run([sys.executable, str(HERE / "spatial_step2_pw_v24_late.py")], capture_output=True, text=True, cwd=HERE.parent, env=dict(os.environ, PLAZA_API_DISABLED="1"), stdin=subprocess.DEVNULL)
        out["late_imports"] = json.loads(q.stdout.strip().splitlines()[-1]) if q.returncode == 0 else {"ok": False, "error": q.stderr[-300:]}
        us, vk = M.progress_load()["units"], M.version_key()
        un = {n: V.load(M.latest(M.RUN24 / f)) for n, f in (("V24-1_prefs", "v1/v1_prefs.json"), ("V24-2_match", "v2/v2_match.json"), ("V24-3_safety", "v3/v3_safety.json"), ("V24-4_exec", "v4/v4_exec.json"))}
        out["units"] = {n: {"status": us[n]["status"], "all_ok": all(d["criteria"].values()), "impl24": (d.get("version_key") or {}).get("impl24")} for n, d in un.items()}
        out["impl24_now"] = vk["impl24"]
        snap = json.load(gzip.open(M.PROT / "conditions/V24-1b_prefs.sources.json.gz", "rt", encoding="utf-8"))
        now_ = {str(p.relative_to(M.ROOT)): p.read_text(encoding="utf-8") for p in (HERE.parent / "plaza_backend/consensus_w24").glob("*.py")}
        out["w24_files_changed_since_V24-1"] = [] if out["units"]["V24-1_prefs"]["impl24"] == vk["impl24"] else sorted(Path(k).name for k in set(now_) | {x for x in snap if "/consensus_w24/" in x} if now_.get(k) != snap.get(k))
        ds = {n: [RE.build(RE.real_dir(n), n, "real") for _ in range(2)] for n in ("connect", "pilot")}
        out["design_sha256"], out["conditions_sha256"] = {n: x[0].design["design_sha256"] for n, x in ds.items()}, {n: x[0].control.sha256 for n, x in ds.items()}
        out["implementation_version"] = ds["pilot"][0].cond["identity"]["implementation_version"]
        out["identity"], out["run_ids"], out["caps"] = {n: x[0].cond["identity"] for n, x in ds.items()}, dict(RE.RUN_IDS), {n: x[0].design["caps"] for n, x in ds.items()}
        led, ss = SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9), V.load(M.PROT / "start_state_pw_v24.json")["ledger"]
        out["ledger"] = led
        out["pilot_conditions"], s10, tmp_design = pilot_conditions()
        sizes = sorted({tuple(x) for x in out["size_case"]["images"] + out["connect_case"]["images"]})
        out["image_bound"] = {"per_image_reserved": SD.IMAGE_TOKENS24, "max_patches_allowed": SD.IMAGE_PATCHES24, "table": [SD.image_bound_table24(s) for s in sizes]}
        sc = EN_.final_scan("ready")
        out["u10"] = {k: sc[k] for k in ("n_markers", "v24_out", "v24_code", "diff_added_lines", "n_unknown", "ok")}
        ok, lim, pr = {}, CT.UNIT_LIMITS24, OFFICIAL["price_per_1M_usd_standard_short_context"]
        ok["S1"] = all(v["status"] == "done" and v["all_ok"] for v in out["units"].values())
        ok["S2"] = all(v["impl24"] == vk["impl24"] for n, v in out["units"].items() if n != "V24-1_prefs") and set(out["w24_files_changed_since_V24-1"]) <= {"savedscan24.py"}
        ok["S3"] = all(t["ok"] for t in out["tests"].values())
        ok["S4"] = OFFICIAL["checked_on"].startswith(time.strftime("%Y-%m-%d")) and OFFICIAL["model"]["listed"] and SD.PRICE24["in"] * 1e6 >= pr["cache_write_30m"] * 1.1 - 1e-9 and SD.PRICE24["out"] * 1e6 >= pr["output"] * 1.1 - 1e-9 and SD.SERVICE_TIER24 == "default" and SD.TIER_WORST_MULTIPLIER24 >= 3
        ok["S5"] = all(x[0].design["caps"][k] == lim[n][k] for n, x in ds.items() for k in ("approved_usd", "max_attempts", "logical_calls")) and all(x[0].design["budget_rule"] == "A" and x[0].design["caps"]["max_transport_attempts_per_call"] == 2 and x[0].design["caps"]["max_billing_unknown"] == 2 and not CT._real_limits(x[0].design)
                       and all(m["model"] == "gpt-6.2-sol" and m["reasoning_effort"] == "low" and m["service_tier"] == "default" and m["max_completion_tokens"] == {"P": 1000, "I": 1200, "FH": 1500}[r] for r, m in x[0].model_cfg.items()) for x in ds.values())
        ex_ = {"connect": out["connect_case"]["expected_usd"], "pilot": out["size_case"]["expected_usd"]}
        out["expected_usd"], cc = dict(ex_, total=round(sum(ex_.values()), 4)), out["connect_case"]
        ok["S6"] = sum(ex_.values()) < 30 and sum(v["approved_usd"] for v in lim.values()) < 30 and all(ex_[n] <= lim[n]["approved_usd"] for n in ex_) and cc["six_attempts_usd"] <= lim["connect"]["approved_usd"] and out["size_case"]["n_logical"] == 74 and out["size_case"]["all_first_attempts_reserved_usd"] <= lim["pilot"]["approved_usd"]
        ok["S7"] = led["rows"] == ss["rows"] and led["sha256"] == ss["sha256"]
        a1, a2 = strip(ds["connect"][0].design), strip(ds["pilot"][0].design)
        out["common_conditions_diff"] = [sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k)) for x, y in zip(a1, a2)]
        ok["S9"] = all(x[0].design["design_sha256"] == x[1].design["design_sha256"] for x in ds.values()) and out["common_conditions_diff"] == [[], []] and tmp_design == out["design_sha256"]["pilot"]
        ok["S10"], ok["S11"], ok["S12"] = s10, sc["ok"], not any(RE.approval_path(n).exists() for n in RE.RUN_IDS)
        ok["S13"] = bool(sizes) and all(t["patches"] <= SD.IMAGE_PATCHES24 and t["max"] <= SD.IMAGE_TOKENS24 for t in out["image_bound"]["table"])
        ok["S14"] = all((M.PROT / "conditions" / f"{n}.json").exists() for n in ("V24-6_connect", "V24-7_pilot", "V24-8_eval")) and bool(out["implementation_version"])
        ok["S15"] = out["late_imports"]["ok"]
        used = {r.get("run_id") for r in SM.rows(SM.REAL_LEDGER)}                     # 全ての確認の後に見直す
        out["real_dirs_exist_after_checks"] = {n: RE.real_dir(n).exists() for n in RE.RUN_IDS}
        ok["S8"] = not (set(RE.RUN_IDS.values()) & used) and not any(out["real_dirs_exist_after_checks"].values()) and not (set(RE.RUN_IDS.values()) & {"nd23-connect-20261222a", "nd23-pilot-20261222a"})
        crit = {f"{k} {v}": bool(ok[k]) for k, v in CHECKS.items()}
        out["start_conditions_all_ok"] = len(ok) == len(CHECKS) and all(ok.values())
        out["time_estimate"] = {"connect": "1 分前後（3 送信）", "pilot": "提案試行の数による。方式 B の候補の採点が 1 試行 2〜4 分で、合意まで 4 試行なら 10 分前後、10 試行なら最大 40 分前後"}
        out["sec"] = round(time.time() - t0, 1)
        u.criteria = crit
        u.save("v5/v5_ready.json", M.head("V24-5_ready", "start_conditions", FILES_R, criteria=crit, official_docs=M.rel_root(DOCS_CHECK), **out))
        u.findings = [f"見込額 接続 {ex_['connect']}・予備 {ex_['pilot']} 米ドル、上限 {lim['connect']['approved_usd']:.2f}・{lim['pilot']['approved_usd']:.2f}", f"予備実験の 74 呼び出しの初回の予約の合計 {out['size_case']['all_first_attempts_reserved_usd']} 米ドル", f"接続確認の予約: 初回 3 件 {cc['three_first_attempts_usd']}・6 試行の全て {cc['six_attempts_usd']} 米ドル"]
        u.unverified = ["JSON 出力・推論の設定・画像 2 枚の受理・処理区分と実際の使用量（接続確認で確かめる）"]
    M.show(crit)
    print(json.dumps({k: v for k, v in out.items() if k not in ("caps", "identity")}, ensure_ascii=False, default=str)[:6500])


COMMANDS = {"ready": cmd_ready}
