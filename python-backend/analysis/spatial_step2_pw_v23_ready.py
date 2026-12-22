"""pw-dev-v23【6】: 実施前の確認（V23-5 ready）。公式資料の確認の記録、実際の送信本文ごとの予約額・見込額、条件書と設計のハッシュ、開始条件の一覧。送信しない・認証情報を読まない。

ready     … 開始条件を全て確かめる（全て満たした時だけ、spatial_step2_pw_v23_real.py approve が承認記録を作れる）
"""
import json
import os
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
import spatial_step2_pw_v23 as M  # noqa: E402
import spatial_step2_pw_v23_real as RE  # noqa: E402
import spatial_step2_pw_v23_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w23 import control23 as CT  # noqa: E402
from plaza_backend.consensus_w23 import send23 as SD  # noqa: E402

V = M.V
DOCS_CHECK = M.PROT / "official_docs_check_2026-12-22.json"
TMPR = M.TMP / "ready"
FILES_R = M.FILES + (__file__, RE.__file__, SM.__file__)
IMPL_R = ("python-backend/analysis/spatial_step2_pw_v23_ready.py", "python-backend/analysis/spatial_step2_pw_v23_real.py")
OBS = {"P": {"ratio": 0.28, "out": 101}, "I": {"ratio": 0.25, "out": 166}, "FH": {"ratio": 0.28, "out": 114}}          # 過去の実応答（v17 までの台帳）での、実入力÷上界・出力の平均
OFFICIAL = {
    "kind": "official_docs_check_v23", "checked_on": "2026-12-22（この依頼の開始後）", "how": "公開の公式資料のページを読んだ（全て HTTP 200）。研究の情報は送っていない",
    "pages": ["https://developers.openai.com/api/docs/models/gpt-6.2-sol", "https://developers.openai.com/api/docs/pricing", "https://developers.openai.com/api/docs/guides/images-vision", "https://developers.openai.com/api/docs/guides/prompt-caching", "https://developers.openai.com/api/docs/guides/reasoning"],
    "model": {"listed": True, "deprecation_notice": False, "chat_completions": True, "input": "文・画像", "context": 1050000, "max_input": 922000, "max_output": 128000},
    "price_per_1M_usd_short_context": {"input": 2.0, "cached_read": 0.10, "cache_write_30m": 2.5, "cache_write_12h": 5.0, "output": 10.0, "applies_up_to_input_tokens": 272000}, "price_over_272K": {"input": 4.0, "cached_read": 0.20, "cache_write_30m": 5.0, "cache_write_12h": 10.0, "output": 15.0},
    "regional_uplift": "2026-03-05 以後の公開モデルは、地域の処理先で 10% 加算。このアカウントに当たるかは未確認 → 予約・精算に 10% を入れる", "prompt_caching": "既定で有効（1,024 トークン以上）。書込みは入力より高い単価 → 予約・精算では全ての入力を書込みの単価で数える",
    "reasoning_tokens": "出力として課金", "images": "gpt-6.2-sol の換算表は公式資料にない。同じ系列のモデルの detail=high の最大は 1 枚 3,000（819×819 は 812）。保証値ではないので予約は 1 枚 6,000。実際の使用量が上界を超えたら停止",
    "not_stated": ["JSON 出力の指定（json_object）の対応は、モデルのページに書かれていない（過去の実行では受理されている。接続確認で確かめる）", "reasoning_effort=low はこのモデルの一覧に明記がない（none は受け付けない。一般の一覧には low がある。過去の実行では受理されている）", "打切りの時の finish_reason・429・タイムアウトの課金"]}
CHECKS = {
    "S1": "作業単位 V23-1〜V23-4 が全ての基準を満たして終わっている", "S2": "V23-3・V23-4 の記録の実装（consensus_w23）が今の実装と同じ", "S3": "単体テスト（v23 と、読み込む旧版）が全て通る", "S4": "公式資料の確認が今日の日付であり、今の単価・モデルの設定が条件と合う",
    "S5": "両単位の上限・論理呼び出し・試行・モデル・出力上限・予算の規則が、依頼【6】の範囲と同じ", "S6": "見込額が 30 米ドル未満で、各単位の停止上限以下。接続確認は 6 試行の全てを予約しても上限以下", "S7": "実台帳の行数・額・ハッシュが開始時と同じ", "S8": "実行 ID が実台帳・保存先と重ならない",
    "S9": "2 回組み立てた設計のハッシュが同じで、接続確認と予備実験の共通の条件が、上限・台帳・識別の欄を除いて同じ", "S10": "予備実験の条件: 1 班×3 班・FH と B・初発共有・CS2・最大 10 試行・配置なし 2 回・必要条件なし・研究用の図・画像 2 枚", "S11": "U10: v23 の保存物・コード・追加した行に、評価側の識別値・私的資料の一致がない", "S12": "実の承認記録がまだなく、模擬・旧承認を使わない"}
COND = {"request": "【6】", "purpose": "実送信の前の確認を、1 つの記録にまとめる。1 つでも満たさなければ承認記録を作らず、送信しない", "start_conditions": CHECKS, "official_docs": OFFICIAL,
        "estimate_rule": {"reserve": "実際の本文ごと: （文の UTF-8 バイト数＋固定分＋画像 6,000/枚）× 2.75 米ドル/100 万＋出力の上限 × 11 米ドル/100 万", "size_case": "10 提案試行まで続く対話（P 42・I′ 22・FH 10 の本文）を代用の支援処理で作り、本文ごとの予約を合計する", "expected": "同じ本文の上界 × 過去の実応答の比、出力は過去の平均の 3 倍（参考の見込み。保証ではない）", "observed": OBS},
        "criteria": [f"{k} {v}" for k, v in CHECKS.items()], "not_claimed": "停止上限の中で全ての試行が終わることは保証しない。JSON 出力・推論の設定・画像 2 枚の受理は接続確認で初めて分かる"}


def size_case():
    s = SM.Sim23(TMPR / "size", {"plan": RE.PLANS["pilot"], "unit": "pilot", "approved_usd": 60.0, "run_id": SM.FAKE + "size"}, SM.S22.R19.SCRIPTS19["max"], SM.S22.TU.textmap20() if hasattr(SM.S22, "TU") else __import__("spatial_step2_pw_v22_ref").TU.textmap20())
    r = s.run()
    fin = {x["call_id"]: x for x in SM.rows(TMPR / "size/final_bodies/final_log.jsonl")}.values()
    out = {}
    for role in ("P", "I", "FH"):
        xs = [x for x in fin if x["role"] == role]
        o = OBS[role]
        out[role] = {"n": len(xs), "bound_max": max(x["input_tokens_bound"] for x in xs), "reserve_max_usd": round(max(x["worst_case_usd"] for x in xs), 6), "reserve_sum_usd": round(sum(x["worst_case_usd"] for x in xs), 6), "expected_usd": round(sum(x["input_tokens_bound"] * o["ratio"] * SD.PRICE23["in"] + 3 * o["out"] * SD.PRICE23["out"] for x in xs), 6)}
    return {"by_role": out, "all_first_attempts_reserved_usd": round(sum(v["reserve_sum_usd"] for v in out.values()), 4), "expected_usd": round(sum(v["expected_usd"] for v in out.values()), 4), "halted": r["halted"], "ends": r["dialogues"]}


def connect_case():
    import spatial_step2_pw_v23_exec as XE
    s = RE.build(TMPR / "connect", "connect", "fake", None, {"port": "fake"}, XE.SCRIPTS["rep"], XE.textmap())
    s.fh_mock = lambda: XE.fh_mock(s.E["sc"])
    s.run()
    fin = {x["call_id"]: x for x in SM.rows(TMPR / "connect/final_bodies/final_log.jsonl")}.values()
    w = {x["role"]: x["worst_case_usd"] for x in fin}
    return {"reserve_usd": w, "six_attempts_usd": round(2 * sum(w.values()), 6), "expected_usd": round(sum(x["input_tokens_bound"] * OBS[x["role"]]["ratio"] * SD.PRICE23["in"] + 3 * OBS[x["role"]]["out"] * SD.PRICE23["out"] for x in fin), 4)}


def run_tests():
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)

    def one(t):
        r = subprocess.run([sys.executable, "-m", "unittest", f"tests.test_spatial_step2_pw_{t}"], capture_output=True, text=True, cwd=HERE.parent, env=env)
        x = r.stdout + r.stderr
        n = [ln for ln in x.splitlines() if ln.startswith("Ran ")]
        return t, {"ran": int(n[-1].split()[1]) if n else None, "ok": r.returncode == 0 and "\nOK" in x}
    with ThreadPoolExecutor(4) as ex:
        return dict(ex.map(one, ("w23", "w22", "w21", "w20", "w19")))


def strip(d):
    """接続確認と予備実験の共通の条件（識別・対話の名前・上限を除く）。"""
    c = json.loads(json.dumps(d["conditions"], default=str))
    c.pop("identity", None)
    c.pop("sha256", None)
    c["dialogues"] = [{"persons": v["persons"]} for v in c["dialogues"].values()]
    return {k: v for k, v in c.items() if k not in ("caps", "budget")}, {k: v for k, v in (c.get("budget") or {}).items() if not k.startswith(("cap", "max_", "logical", "approved"))}


def cmd_ready(a):
    import spatial_step2_pw_v23_end as EN_
    import spatial_step2_pw_v23_evalpilot as EP
    if not DOCS_CHECK.exists():
        V.jdump(DOCS_CHECK, OFFICIAL)
    M.conditions("V23-5_ready", COND)
    M.conditions("V23-6_connect", RE.COND_CONNECT)                          # 実施の前に固定する
    M.conditions("V23-7_pilot", RE.COND_PILOT)
    M.conditions("V23-8_eval", EP.COND)
    with M.Unit("V23-5_ready", files=FILES_R, impl_files=IMPL_R, implemented="実施前の確認・予約額と見込額・設計のハッシュ") as u:
        t0, crit, out = time.time(), {}, {}
        import shutil
        shutil.rmtree(TMPR, ignore_errors=True)
        TMPR.mkdir(parents=True)
        with ThreadPoolExecutor(2) as ex:
            ft, fc = ex.submit(run_tests), ex.submit(size_case)
            out["tests"], out["size_case"] = ft.result(), fc.result()
        out["connect_case"] = connect_case()
        us = M.progress_load()["units"]
        un = {n: V.load(M.latest(M.RUN23 / f)) for n, f in (("V23-1_link", "v1/v1_link.json"), ("V23-2_context", "v2/v2_context.json"), ("V23-3_safety", "v3/v3_safety.json"), ("V23-4_exec", "v4/v4_exec.json"))}
        vk = M.version_key()
        out["units"] = {n: {"status": us[n]["status"], "all_ok": all(d["criteria"].values()), "impl23": (d.get("version_key") or {}).get("impl23")} for n, d in un.items()}
        out["impl23_now"] = vk["impl23"]
        ds = {n: [RE.build(RE.real_dir(n), n, "real") for _ in range(2)] for n in ("connect", "pilot")}
        out["design_sha256"] = {n: x[0].design["design_sha256"] for n, x in ds.items()}
        out["conditions_sha256"] = {n: x[0].control.sha256 for n, x in ds.items()}
        out["run_ids"], out["caps"] = dict(RE.RUN_IDS), {n: x[0].design["caps"] for n, x in ds.items()}
        led = SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9)
        ss = V.load(M.PROT / "start_state_pw_v23.json")["ledger"]
        out["ledger"] = led
        P = ds["pilot"][0]
        com = P.cond
        sc = EN_.final_scan("ready")
        out["u10"] = {k: sc[k] for k in ("n_markers", "v23_out", "v23_code", "diff_added_lines", "n_unknown", "ok")}
        ok = {}
        ok["S1"] = all(v["status"] == "done" and v["all_ok"] for v in out["units"].values())
        ok["S2"] = all(out["units"][n]["impl23"] == vk["impl23"] for n in ("V23-3_safety", "V23-4_exec"))
        ok["S3"] = all(t["ok"] for t in out["tests"].values())
        pr = OFFICIAL["price_per_1M_usd_short_context"]
        ok["S4"] = OFFICIAL["checked_on"].startswith(time.strftime("%Y-%m-%d")) and OFFICIAL["model"]["listed"] and SD.PRICE23["in"] * 1e6 >= pr["cache_write_30m"] * 1.1 - 1e-9 and SD.PRICE23["out"] * 1e6 >= pr["output"] * 1.1 - 1e-9
        lim = CT.UNIT_LIMITS23
        ok["S5"] = all(x[0].design["caps"]["approved_usd"] == lim[n]["approved_usd"] and x[0].design["caps"]["max_attempts"] == lim[n]["max_attempts"] and x[0].design["caps"]["logical_calls"] == lim[n]["logical_calls"] and x[0].design["budget_rule"] == "A" and x[0].design["caps"]["max_transport_attempts_per_call"] == 2 and x[0].design["caps"]["max_billing_unknown"] == 2
                       and all(m["model"] == CT.MODEL23 and m["reasoning_effort"] == CT.EFFORT23 and m["max_completion_tokens"] == CT.OUTPUT_CAPS23[r] for r, m in x[0].model_cfg.items() if r in CT.OUTPUT_CAPS23) for n, x in ds.items())
        ex_ = {"connect": out["connect_case"]["expected_usd"], "pilot": out["size_case"]["expected_usd"]}
        out["expected_usd"] = dict(ex_, total=round(sum(ex_.values()), 4))
        ok["S6"] = sum(ex_.values()) < 30 and all(ex_[n] <= lim[n]["approved_usd"] for n in ex_) and out["connect_case"]["six_attempts_usd"] <= lim["connect"]["approved_usd"]
        ok["S7"] = led["rows"] == ss["rows"] and led["sha256"] == ss["sha256"]
        used = {r.get("run_id") for r in SM.rows(SM.REAL_LEDGER)}
        ok["S8"] = not (set(RE.RUN_IDS.values()) & used) and not any(RE.real_dir(n).exists() for n in RE.RUN_IDS)
        a1, a2 = strip(ds["connect"][0].design), strip(P.design)
        a1[0]["dialogues"], a2[0]["dialogues"]
        out["common_conditions_diff"] = [sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k)) for x, y in zip(a1, a2)]
        ok["S9"] = all(x[0].design["design_sha256"] == x[1].design["design_sha256"] for x in ds.values()) and out["common_conditions_diff"] == [[], []]
        mat = P.mat["N1x3_r1"]
        fg = {v["sha256"] for v in SM.S22.specs_figs()[1].values()}
        cfg = P.cfg("N1x3_r1", "FH")
        out["pilot_conditions"] = {"pair": list(P.pair["N1x3_r1"]), "plan": RE.PLANS["pilot"], "cs": P.o["cs"], "max_proposals": cfg["max_proposals"], "max_consecutive_no_layout": cfg["max_consecutive_no_layout"], "n_figures": len(mat[1]), "research_figures_only": set(mat[1]) <= fg, "support": P.o["support"]}
        pc = out["pilot_conditions"]
        priv = json.dumps([mat[0][p] for p in SM.PERSONS], ensure_ascii=False)
        pc["required_conditions_in_materials"] = any(k in priv for k in ("必要条件\"", "required_conditions", "acceptance_conditions"))
        ok["S10"] = pc["pair"] == [1, 3] and pc["plan"] == [["N1x3_r1", ["FH", "B"]]] and pc["cs"] == "CS2" and pc["max_proposals"] == 10 and pc["max_consecutive_no_layout"] == 2 and pc["research_figures_only"] and pc["n_figures"] == 2 and not pc["required_conditions_in_materials"] and pc["support"] == "real" and com["identity"]["unit"] == "pilot"
        ok["S11"] = sc["ok"]
        ok["S12"] = not list(RE.AP_DIR.glob("approval_*.json"))
        crit = {f"{k} {v}": bool(ok[k]) for k, v in CHECKS.items()}
        out["start_conditions_all_ok"] = all(ok.values())
        out["sec"] = round(time.time() - t0, 1)
        u.criteria = crit
        u.save("v5/v5_ready.json", M.head("V23-5_ready", "start_conditions", FILES_R, criteria=crit, official_docs=M.rel_root(DOCS_CHECK), **out))
        u.findings = [f"見込額 接続 {ex_['connect']}・予備 {ex_['pilot']} 米ドル、上限 0.72・13.97", f"予備実験の全ての初回の試行の予約の合計 {out['size_case']['all_first_attempts_reserved_usd']} 米ドル（10 提案試行まで続いた時）"]
        u.unverified = ["JSON 出力・推論の設定・画像 2 枚の受理と実際の使用量（接続確認で確かめる）"]
    M.show(crit)
    print(json.dumps({k: v for k, v in out.items() if k != "caps"}, ensure_ascii=False, default=str)[:6000])


COMMANDS = {"ready": cmd_ready}
