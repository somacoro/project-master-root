"""pw-dev-v25【6】・【7】: I′ 単独の診断の、送信の前の確認（V25-6 ready）。送信しない。1 つでも満たさなければ承認記録を作らない。"""
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v25 as M  # noqa: E402
import spatial_step2_pw_v25_diageval as DE  # noqa: E402
import spatial_step2_pw_v25_expect as X  # noqa: E402
import spatial_step2_pw_v25_real as RE  # noqa: E402
import spatial_step2_pw_v25_sim as SM  # noqa: E402

V, CT, SD = M.V, SM.CT, SM.SD
UNIT = "V25-6_ready"
FILES_R = M.FILES + (__file__, SM.__file__, RE.__file__, DE.__file__, X.__file__)
IMPL_R = tuple("python-backend/analysis/spatial_step2_pw_v25_" + x for x in ("ready.py", "real.py", "expect.py", "diageval.py", "late.py")) + ("python-backend/plaza_backend/consensus_w25/inputcheck25.py", "python-backend/tests/test_spatial_step2_pw_w25.py")
DOCS_CHECK = M.PROT / "official_docs_check_v25.json"
OFFICIAL = {
    "kind": "official_docs_check_v25", "checked_on": "2026-12-22（この依頼の開始後）", "how": "公開の公式資料のページを読んだ。研究の情報は送っていない。トークンを数える API は使っていない。Chat Completions の参照の最後の約 48,000 字は、要約だけで本文を読んでいない",
    "pages": ["https://developers.openai.com/api/docs/" + x for x in ("models/gpt-6.2-sol", "pricing", "guides/prompt-caching", "guides/reasoning")] + ["https://developers.openai.com/api/reference/resources/chat"],
    "model": {"listed": True, "deprecation_notice": False, "chat_completions": True, "context": 1050000, "max_input": 922000, "max_output": 128000, "reasoning_effort": "none は受け付けない。low がこのモデルで使えるという明記は見つからない（v24 の実送信では low で応答が返った）"},
    "json_output": "response_format=json_object は Chat Completions の参照に載っている（旧い JSON mode）。このモデルでの対応の明記は見つからない（v24 の実送信では正しい JSON が返った）",
    "price_per_1M_usd_standard_short_context": {"input": 2.0, "cached_read": 0.10, "cache_write_30m": 2.5, "cache_write_12h": 5.0, "output": 10.0, "applies_up_to_input_tokens": 272000},
    "processing_tiers": "service_tier の既定は auto（プロジェクトの設定しだい）。default を明示すると標準の処理・標準の料金。応答の service_tier は実際の区分。batch は半額、fast は 2 倍、ultrafast は 3 倍",
    "regional_uplift": "2026-03-05 以後の公開モデルは、地域の処理先で 10%、FedRAMP で 10% の加算（Private Inference は 40%。試験提供で、使っていない）。このアカウント・モデルに当たるかは資料では分からない → 予約・精算の単価に 10% を入れる",
    "prompt_caching": "既定で有効。1,024 トークン以上の共通の先頭が対象。保持は既定 30 分（12 時間は Responses API の指定）。書込みは入力の 1.25 倍（30 分）、読出しは 0.05 倍。書込みは入力の料金に足すのではなく置き換わる。この実行では指定しない → 予約・精算は、全ての入力を 30 分の書込みの単価で数える",
    "reasoning_tokens": "出力として課金され、max_completion_tokens に含まれる。上限に達すると finish_reason は length で、見える出力が空になりうる。資料は、推論と出力のために 25,000 トークン以上の余裕を勧めている。今回の 4,000 は依頼で決まった値で、変えない",
    "this_run": "要求に service_tier=default を明示し、応答の区分を保存する。default でない・入っていない時は設定の異常として止め、3 倍までの最大額を留保する"}
CHECKS = {
    "S1": "V25-1・V25-2・V25-5 の最新の結果が、全ての基準を満たしている（途中の不合格の結果は残している）", "S2": "その最新の結果の実装（consensus_w25）が今の実装と同じ", "S3": "v25 と、部品を使う旧版（v24・v23・v22・v21・v16・v15）の単体テストが全て通る",
    "S4": "当日の公式資料で、モデルの掲載・料金・処理区分・キャッシュ・地域加算・入出力の上限を確認し、予約の単価が、キャッシュ書込みと 10% の加算を含む公表の単価以上", "S5": "モデル・推論の設定・出力上限 4,000・処理区分 default・JSON 出力・画像なし・規則 A・5 論理呼び出し・最大 10 試行・各 2 試行・上限 1.20 米ドルが、依頼【7】と同じ",
    "S6": "5 件の実際の送信本文で見積り直し、全ての発話の 1 回目の最大額の合計と、全 10 試行の最大額の合計が、どちらも 1.20 米ドル以下", "S7": "実台帳の行数・額・ハッシュが開始時と同じ", "S8": "実行 ID が実台帳・保存先・旧い実行と重ならず、承認記録がまだない",
    "S9": "2 回組み立てた設計のハッシュが同じ", "S10": "round0-X の要求本文は、v24 が実際に送った本文と、出力上限のほかは同じ。I′ の指示文・出力の形・入力の作り方は v24 と同じ", "S11": "U10 の走査（v25 の保存物・コード・足した行）に一致がない",
    "S12": "5 件の入力が、公開記録との突き合わせの検査に合格する。同じ巡の相手の発話・後の巡・未提示の案を含まない", "S13": "実送信と同じ組み立ての練習（127.0.0.1 の受け手・隔離した台帳・模擬承認）が、停止なしに 5 件とも終わる", "S14": "許可の環境変数がない時・送信禁止が設定されている時、実行の命令は何も書かず送らずに終わる",
    "S15": "実行の経路で後から読み込まれるモジュールに、送信禁止の値を書くものがない", "S16": "期待・評価基準・V25-7 と V25-8 の条件が、送信の前に固定されている"}
COND = {"request": "【6】・【7】", "purpose": "実送信の前の確認を 1 つの記録にまとめる。1 つでも満たさなければ承認記録を作らず、送信しない", "start_conditions": CHECKS, "official_docs": OFFICIAL,
        "estimate_rule": {"reserve": "本文ごと:（文の UTF-8 バイト数＋固定分）× 2.75 米ドル/100 万＋出力の上限 4,000 × 11 米ドル/100 万", "expected": "入力は、v24 の round0-X の実際のトークン数と上界の比から。出力は、1,200（v24 で打ち切られた数）と 4,000（上限）の 2 通り"}, "criteria": [f"{k} {v}" for k, v in CHECKS.items()],
        "not_claimed": "上限 4,000 で全ての発話が終わることは保証しない。round0-X の期待は、v24 の接続確認の似た発話への応答を読んだ後に作った"}
COND_DIAG = {"request": "【6】・【7】", "purpose": "v24 で打ち切られた複合的な自然発話を、出力上限 4,000 で処理できるか、取得した情報が下流のどこまで届くかを、開発診断として確認する", "targets": list(SM.DG.TARGETS25), "run_id": RE.RUN_ID, "limits": CT.UNIT_LIMITS25[CT.UNIT25], "settings": SM.MODEL_I,
             "order": "round0-X を先に送る。正常な構造化応答の保存と、使用量・精算・台帳の一致、形式、下流への入力可能性を確かめた後だけ、残る 4 件へ進む。round0-X が 2 試行とも技術失敗なら、残りを送らない", "retry": "打切り・空の本文・形式不正だけ、同じ論理呼び出しの中で 1 回。正常な空・意味の誤り・取得漏れは結果として保存し、送り直さない",
             "stop": "通信・課金不明・429 は留保して送り直さず、通算 2 件で残りを停止。入力上界の超過、費用・試行の上限、情報境界の違反、承認・版・台帳の不一致、認証・設定の異常、予期しない内部例外で停止", "not_claimed": "旧い FH の公開履歴から作った診断用の入力。B が進めた対話ではなく、精度・方式の優劣・4,000 の一般的な十分性を示さない"}
TESTS = ("w25", "w24", "w23", "w22", "w21", "w16", "w15")


def run_tests():
    import re

    def one(t):
        r = subprocess.run([sys.executable, "-m", "unittest", f"tests.test_spatial_step2_pw_{t}"], capture_output=True, text=True, cwd=HERE.parent, env=dict(os.environ, PLAZA_API_DISABLED="1"), stdin=subprocess.DEVNULL)
        m = re.search(r"Ran (\d+) tests?", r.stdout + r.stderr)
        return t, {"ran": int(m.group(1)) if m else None, "ok": r.returncode == 0}
    with ThreadPoolExecutor(6) as ex:
        return dict(ex.map(one, TESTS))


def sub(*args, **env):
    e = dict(os.environ, PLAZA_API_DISABLED="1")
    for k, v in env.items():
        e.pop(k, None) if v is None else e.update({k: v})
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, cwd=HERE.parent, env=e, stdin=subprocess.DEVNULL)


def estimate():
    j = [r for r in SM.rows(SM.SRC_DIR / "ledgers/journal.jsonl") if r.get("role") == "I" and r.get("round") == 0]
    ratio = next(r["prompt_tokens"] for r in j if r["status"] == "settled") / next(r["input_tokens_bound"] for r in j if r["status"] == "reserved")
    sec = [r["latency_ms"] / r["completion_tokens"] for r in j if r["status"] == "settled"]
    out, inp = {}, SM.inputs25(SM.EN.env21("CS2"))
    t = SM.inputs_table(inp)
    for u, x in inp.items():
        fr = SM.request_of(x["body"])
        b = fr["input_tokens_bound"]
        mx = b * SD.PRICE24["in"] + CT.OUTPUT_CAP25 * SD.PRICE24["out"]
        e = round(b * ratio)
        out[u] = {"final_sha": fr["final_sha"], "request_bytes": fr["request_bytes"], "input_tokens_bound": b, "max_usd_per_attempt": round(mx, 8), "expected_input_tokens": e, "expected_usd_conservative": [round(e * SD.PRICE24["in"] + n * SD.PRICE24["out"], 6) for n in (1200, 4000)], "expected_usd_standard": [round(e * 2e-6 + n * 1e-5, 6) for n in (1200, 4000)], "table_same": t[u]["final_sha"] == fr["final_sha"]}
    s = lambda k, i=None: round(sum(v[k] if i is None else v[k][i] for v in out.values()), 6)  # noqa: E731
    return {"per_utterance": out, "first_attempts_max_usd": s("max_usd_per_attempt"), "ten_attempts_max_usd": round(2 * s("max_usd_per_attempt"), 6), "expected_first_attempts_usd_conservative": [s("expected_usd_conservative", i) for i in (0, 1)], "expected_first_attempts_usd_standard": [s("expected_usd_standard", i) for i in (0, 1)],
            "input_ratio_from_v24": round(ratio, 4), "time": {"ms_per_output_token_v24": [round(z, 2) for z in sec], "five_calls_sec": [round(5 * n * sum(sec) / len(sec) / 1000) for n in (1200, 4000)], "ten_calls_max_sec": round(10 * 4000 * sum(sec) / len(sec) / 1000)}}


def same_body():
    p = sorted((SM.SRC_DIR / "final_bodies/bodies").glob("*_round0_I_X_*.json"))[0]
    a, b = V.load(p)["request"], SM.request_of(SM.inputs25(SM.EN.env21("CS2"))["round0-X"]["body"])["request"]
    return {"differs": sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k)), "old_cap": a["max_completion_tokens"], "new_cap": b["max_completion_tokens"], "messages_same": a["messages"] == b["messages"], "system_same_as_v24": SM.IP16.SYSTEM_PROMPT16 == a["messages"][0]["content"]}


def cmd_ready(a):
    import spatial_step2_pw_v25_end as EN_
    if RE.APPROVAL.exists() or RE.REAL_DIR.exists():
        raise SystemExit("今回の実行 ID の承認記録か保存先がすでにある。実施前の確認をやり直さない")
    if not DOCS_CHECK.exists():
        V.jdump(DOCS_CHECK, OFFICIAL)
    if not SM.CRITERIA.exists():
        M.check_normal(json.dumps(X.file_body(), ensure_ascii=False), "expectations", SM.CRITERIA.name)
        V.jdump(SM.CRITERIA, dict(X.file_body(), recorded_at=M.now()))
    M.conditions(UNIT, COND)
    M.conditions("V25-7_diag", COND_DIAG)
    M.conditions("V25-8_diageval", DE.COND)
    with M.Unit(UNIT, files=FILES_R, impl_files=IMPL_R, implemented="期待の固定・実際の本文での見積り・開始条件・実送信の入口") as u:
        t0, out, ok = time.time(), {}, {}
        M.TMP.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.mkdtemp(prefix="pw25ready_", dir=str(M.TMP))
        with ThreadPoolExecutor(5) as ex:                                  # 互いに独立の確認を同時に動かす
            f = {"tests": ex.submit(run_tests), "late": ex.submit(sub, str(HERE / "spatial_step2_pw_v25_late.py")), "child": ex.submit(sub, str(Path(RE.__file__)), "child", str(Path(tmp) / "loop")),
                 "off1": ex.submit(sub, str(Path(RE.__file__)), "run"), "off2": ex.submit(sub, str(Path(RE.__file__)), "run", PLAZA_STEP2_REAL_API=RE.RUN_ID)}
            r = {k: v.result() for k, v in f.items()}
        out["tests"] = r["tests"]
        last = lambda q: json.loads(q.stdout.strip().splitlines()[-1]) if q.returncode == 0 and q.stdout.strip() else {"ok": False, "error": q.stderr[-300:]}  # noqa: E731
        out["late_imports"], out["rehearsal"] = last(r["late"]), last(r["child"])
        out["refused_without_permission"] = [{"rc": q.returncode, "message": (q.stderr.strip().splitlines() or [""])[-1][:120]} for q in (r["off1"], r["off2"])]
        now_ = M.version_key()["impl25"]
        un = {n: V.load(M.latest(M.RUN25 / p)) for n, p in (("V25-1_fail", "v1/v1_failures.json"), ("V25-2_match", "v2/v2_match.json"), ("V25-5_integ", "v5/v5_integ.json"))}
        out["units"] = {n: {"all_ok": all(d["criteria"].values()), "impl25": (d.get("version_key") or {}).get("impl25"), "saved_at": d.get("saved_at")} for n, d in un.items()}
        out["impl25_now"], out["estimate"], out["body_vs_v24"] = now_, estimate(), same_body()
        ds = [RE.build() for _ in range(2)]
        d = ds[0].design
        out.update(design_sha256=d["design_sha256"], conditions_sha256=ds[0].control.sha256, implementation_version=ds[0].cond["identity"]["implementation_version"], identity=ds[0].cond["identity"], run_id=RE.RUN_ID, caps=d["caps"], model_cfg=d["conditions"]["model_cfg"])
        led, ss = SM.S24.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9), V.load(M.PROT / "start_state_pw_v25.json")["ledger"]
        out["ledger"] = led
        E = SM.EN.env21("CS2")
        out["input_check"] = {q: SM.input_problems(q, x, E) for q, x in ds[0].inputs.items()}
        out["inputs"] = {q: {k: x[k] for k in ("round", "person", "base", "labels", "context_ids", "context_truncated", "excluded_same_round", "excluded_later")} for q, x in ds[0].inputs.items()}
        out["expectations"] = {"path": M.rel_root(SM.CRITERIA), "sha256": V.file_sha(SM.CRITERIA), "main_expected": sum(q["main"] for x in X.EXPECT.values() for q in x["expected"])}
        sc = EN_.final_scan("ready")
        out["u10"] = {k: sc[k] for k in ("n_markers", "v25_out", "v25_code", "diff_added_lines", "n_unknown", "ok")}
        pr, est, m = OFFICIAL["price_per_1M_usd_standard_short_context"], out["estimate"], d["conditions"]["model_cfg"]["I"]
        ok["S1"], ok["S2"], ok["S3"] = all(x["all_ok"] for x in out["units"].values()), all(x["impl25"] == now_ for x in out["units"].values()), all(t["ok"] and t["ran"] for t in out["tests"].values())
        ok["S4"] = OFFICIAL["checked_on"].startswith(time.strftime("%Y-%m-%d")) and OFFICIAL["model"]["listed"] and SD.PRICE24["in"] * 1e6 >= pr["cache_write_30m"] * 1.1 - 1e-9 and SD.PRICE24["out"] * 1e6 >= pr["output"] * 1.1 - 1e-9 and all(x["input_tokens_bound"] < pr["applies_up_to_input_tokens"] for x in est["per_utterance"].values())
        reqs = [SM.request_of(x["body"])["request"] for x in ds[0].inputs.values()]
        ok["S5"] = d["caps"] == SM.CAPS and d["budget_rule"] == "A" and (m["model"], m["reasoning_effort"], m["max_completion_tokens"], m["service_tier"]) == ("gpt-6.2-sol", "low", 4000, "default") and all(q["response_format"] == {"type": "json_object"} and q["service_tier"] == "default" and all(isinstance(z["content"], str) for z in q["messages"]) for q in reqs) \
            and (d["caps"]["approved_usd"], d["caps"]["max_attempts"], d["caps"]["max_transport_attempts_per_call"], d["caps"]["logical_calls"]) == (1.20, 10, 2, {"I": 5})
        ok["S6"] = est["first_attempts_max_usd"] <= 1.20 and est["ten_attempts_max_usd"] <= 1.20 and all(x["table_same"] for x in est["per_utterance"].values())
        ok["S7"] = (led["rows"], led["sha256"]) == (ss["rows"], ss["sha256"])
        ok["S9"], ok["S11"] = ds[0].design["design_sha256"] == ds[1].design["design_sha256"], sc["ok"]
        ok["S10"] = out["body_vs_v24"]["differs"] == ["max_completion_tokens"] and out["body_vs_v24"]["messages_same"] and out["body_vs_v24"]["system_same_as_v24"]
        ok["S12"] = all(v == [] for v in out["input_check"].values()) and all(x["context_truncated"] == 0 for x in out["inputs"].values())
        rh = out["rehearsal"]
        ok["S13"] = rh.get("halted") is None and (rh.get("terminated") or {}).get("reason") == "completed" and len(rh.get("results") or {}) == 5 and (rh.get("scan") or {}).get("ok") and rh.get("disabled_kept") == "1"
        ok["S14"] = all(q["rc"] != 0 and "送っていない" in q["message"] for q in out["refused_without_permission"])
        ok["S15"] = out["late_imports"]["ok"]
        ok["S16"] = SM.CRITERIA.exists() and all((M.PROT / "conditions" / f"{n}.json").exists() for n in ("V25-7_diag", "V25-8_diageval")) and out["identity"]["criteria_sha256"] == out["expectations"]["sha256"]
        ok["S8"] = RE.RUN_ID not in {q.get("run_id") for q in SM.rows(SM.REAL_LEDGER)} and not RE.REAL_DIR.exists() and not RE.APPROVAL.exists()      # 全ての確認の後に見る
        u.criteria = crit = {f"{k} {v}": bool(ok[k]) for k, v in CHECKS.items()}
        out["start_conditions_all_ok"], out["sec"] = len(ok) == len(CHECKS) and all(ok.values()), round(time.time() - t0, 1)
        u.save("v6/v6_ready.json", M.head(UNIT, "start_conditions", FILES_R, criteria=dict(crit), official_docs=M.rel_root(DOCS_CHECK), **out))
        u.findings = [f"1 回目の最大額の合計 {est['first_attempts_max_usd']}・全 10 試行の最大額 {est['ten_attempts_max_usd']} 米ドル（上限 1.20）", f"見込み（保守的な単価・1 回で終わる時）{est['expected_first_attempts_usd_conservative']} 米ドル"]
        u.unverified = ["low・JSON 出力・4,000 の受理と、実際の使用量（round0-X で確かめる）"]
    M.show(u.criteria)
    print(json.dumps({k: out[k] for k in ("estimate", "units", "tests", "body_vs_v24", "refused_without_permission", "u10", "start_conditions_all_ok", "design_sha256")}, ensure_ascii=False, default=str)[:4500])


COMMANDS = {"ready": cmd_ready}
