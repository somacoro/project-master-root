"""pw-dev-v16 V16-4・V16-6: I′ v16 単独の実LLM抽出診断の送信の経路（開発版）。今回は偽の送信口と専用の模擬台帳だけで確かめ、実送信はしない。

  - 凍結した旧スクリプト（analysis の spatial_step2_*）を読み込まない。plaza_backend の consensus_w16（指示・送信・精算・再開）・consensus_pub.llm_io・
    llm_client（台帳）・config だけを使う。
  - 送信本文は公開の入力（v16/protocol/diag16_inputs.json）と計画（diag16_plan.json）だけから作る。評価側の保存先は読まない。
  - 実送信（real）は、入口（cmd_real）と本体（run_real16）の両方で承認の内容を照合し、REAL_ENABLED16=False の間は送信口を作る前に必ず止まる。
  - 偽の送信（fake）は専用の模擬台帳（runs/<run>/send_fake/<場面>/fake_ledger.jsonl）だけへ書き、実際の API 台帳・既存の実験結果を変えない。

  コマンド: fake（V16-4: 偽の送信で経路を確かめる）・design（V16-6: 送信の条件を固定して保存し、固定した本文で偽の送信をやり直す）・
           estimate（V16-6: 費用・試行・時間の見積りと実施の判断に要る条件）・real（今回は必ず止まる）
"""
import argparse
import ast
import copy
import json
import math
import os
import statistics
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
REAL_MODE = sys.argv[1:2] == ["real"]
if not REAL_MODE:
    os.environ.setdefault("PLAZA_API_DISABLED", "1")

from plaza_backend import config as CFG  # noqa: E402
from plaza_backend import llm_client as LC  # noqa: E402
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w16 import score16 as S16  # noqa: E402
from plaza_backend.consensus_w16 import send16 as SD  # noqa: E402

ROOT = HERE.parent.parent
OUT16 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v16"
PROT = OUT16 / "protocol"
RUN_ID = "pw-v16-20261221a"
RUN16 = OUT16 / "runs" / RUN_ID
FAKE_DIR = RUN16 / "send_fake"
FAKE_LEDGER_RUN_ID = "pw-v16-fake-20261221"
MODEL_CFG = {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low"}
PRICES = {"gpt-6.2-sol": {"input": 2.50, "output": 10.0}}        # 予約・精算・停止の判定（保守的: 入力は全て 30 分のキャッシュ書き込みの単価）。v15 と同じ
PRICE_STANDARD = {"input": 2.00, "cached_input": 0.10, "cache_write_30m": 2.50, "cache_write_12h": 5.00, "output": 10.00}
STOP_CAP_CANDIDATE_USD = 2.50
PRICING16 = {
    "version": "i16-conservative-cachewrite-v1",
    "rule": "予約・精算・停止判定とも、入力トークンは全て 30 分のキャッシュ書き込みの単価 $2.50/1M、出力（推論を含む completion_tokens 全て）は $10/1M で数える。"
            "推論トークンは completion_tokens の内訳（reasoning_tokens）として返るので、出力の合計に二重に足さない。キャッシュ読み取りの割引は使わない",
    "v15_record_kept": "v15 の単価の記録（v15/runs/pw-v15-20261221a/v4/v4_estimate.json の pricing）は変えずに残す",
    "official_check_2026_12_21": {
        "how": "公式の公開ページを読んだ（研究資料・利用者の情報は送っていない。照会はモデル名と公開 URL だけ）",
        "sources_read": ["https://developers.openai.com/api/docs/guides/reasoning", "https://developers.openai.com/api/docs/pricing", "https://developers.openai.com/api/docs/models/gpt-6.2-sol"],
        "reasoning": ["推論トークンは出力トークンとして課金される（推論の手引き）",
                      "手引きの usage の例では output_tokens 1186 の中に reasoning_tokens 1024 が含まれる（内訳。足し直すと二重に数える）",
                      "Responses API の max_output_tokens は推論・可視の出力・書式のトークンを合わせた上限。上限に達すると incomplete になり、可視の応答がなくても入力と推論の費用が掛かりうる",
                      "手引きは使い始めに推論と出力のために 25,000 トークン以上を確保するよう勧めている（今回の上限は 1 試行 1,200 なので打ち切りの危険がある）"],
        "pricing_short_context_per_1m": PRICE_STANDARD,
        "long_context": "入力 272,000 トークン超の送信は、その送信の全入力・出力に長文脈の単価（入力 $4.00・出力 $15.00）。今回の入力長は対象外",
        "regional_processing": "2026-03-05 以降に公開のモデルは地域処理で 10% 加算。gpt-6.2-sol の公開日はページに記載がない。既定の送信先では地域処理を選ばない（見積りでは感度として 10% 増しも示す）",
        "model_page": ["Reasoning token support の記載あり", "Chat Completions は対応", "推論の強さ none は拒否されると記載（low が使えるかは記載なし）", "structured_outputs の記載はあるが json_object の記載はない",
                       "最大出力 128,000・文脈 1,050,000"],
        "page_last_updated": "3 ページとも更新日の表示なし",
    },
    "chat_completions_cap": "Chat Completions の max_completion_tokens が推論を含む上限であることは、v15 の結果書 §7.5（本体による確認、Chat Completions の作成の API の参照ページ）に基づく。この版の確認では推論の手引きに Chat Completions の記載がなかった",
    "unconfirmed": ["reasoning_effort=low・max_completion_tokens・response_format=json_object が gpt-6.2-sol で受理されるかは公式ページで確認できていない（過去の実送信 pw-r1-20261214a・pw-i3-20261215a で同じ送信形が受理された記録はある）",
                    "gpt-6.2-sol の推論の強さの既定値（今回は low を明示する）",
                    "地域処理の 10% 加算の対象か",
                    "v16 の指示は v5・v15 より長い（7,116 文字）。実入力の比が過去と同じかは送信するまで分からない（予約は上界で行い、上界を超えれば止まる）",
                    "推論を含む出力が 1,200 を超えて打ち切られる割合（過去の実送信の打ち切りの数は見積りに示す）"],
}
RETRY16 = {"max_attempts_per_call": SD.MAX_ATTEMPTS_PER_CALL, "retry_on": ["transport_transient（timeout・接続断・5xx・429・408）", "format_invalid（JSON でない・必須の欄がない・打ち切り finish_reason=length）", "no_response（空の応答）"],
           "no_retry_on": ["内容の不正解・空の根拠・保留・一部の欄の欠け・下位の欄の型の不正（意味の結果として採点する）", "認証・設定の不備（その場で止める）", "送ったか分からない試行（自動で送り直さない）"],
           "stop_on": ["transport_auth_config", f"課金不明の試行が run 全体で {SD.MAX_BILLING_UNKNOWN} 回", "予約の上界を実 usage が超えた（bound_exceeded）", "上限（金額・試行数・出力トークン・台帳の絶対上限）",
                       "再開の照合で説明できない差（reconcile_mismatch）", "承認・許可の欠け"],
           "stops_persist": "停止は stop_state.json と予算の状態に残り、単純な再起動では解除しない",
           "after_attempts": "最大試行の後も失敗した呼び出しは技術失敗（failure_class 付き）として記録し、次の呼び出しへ進む。内容の採点から除き、別に数える"}
CODE_FILES = (Path(__file__), HERE.parent / "plaza_backend/consensus_w16/send16.py", HERE.parent / "plaza_backend/consensus_w16/iprime16.py", HERE.parent / "plaza_backend/consensus_w16/score16.py",
              HERE.parent / "plaza_backend/consensus_w15/iprime15.py", HERE.parent / "plaza_backend/consensus_pub/llm_io.py", HERE.parent / "plaza_backend/llm_client.py")


def now():
    return SD.now()


def rel(p):
    return str(Path(p).resolve().relative_to(ROOT))


def save_new(path, obj):
    path = Path(path)
    body = json.dumps(obj, ensure_ascii=False, indent=1) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(body, encoding="utf-8")
        return path, "new"
    if path.read_text(encoding="utf-8") == body:
        return path, "same"
    n = 1
    while path.with_name(f"{path.stem}.rerun{n}{path.suffix}").exists():
        n += 1
    p2 = path.with_name(f"{path.stem}.rerun{n}{path.suffix}")
    p2.write_text(body, encoding="utf-8")
    return p2, f"rerun{n}"


# ==================================================================================== 送信本文（公開の入力だけから）
def load_inputs():
    ip, pp = PROT / "diag16_inputs.json", PROT / "diag16_plan.json"
    inp, plan = json.loads(ip.read_text(encoding="utf-8")), json.loads(pp.read_text(encoding="utf-8"))
    if plan["files"]["diag16_inputs.json"] != SD.file_sha(ip):
        raise SystemExit("公開の入力のハッシュが計画と違う（条件の固定後に入力が変わった）")
    return inp, plan, {"inputs_sha256": SD.file_sha(ip), "plan_sha256": SD.file_sha(pp), "inputs_path": rel(ip), "plan_path": rel(pp)}


def build_calls(inp, plan, model_cfg=None):
    return SD.build_calls16(inp, plan, model_cfg or MODEL_CFG, IP16.SYSTEM_PROMPT16, IP16.build_user_payload16, IP16.check_payload16)


def make_design(calls, hashes, approved_usd=STOP_CAP_CANDIDATE_USD, model_cfg=None):
    m = model_cfg or MODEL_CFG
    fields = {"model_cfg": m, "prices_used_per_1m": PRICES, "pricing": PRICING16, "retry": RETRY16, "iprime_version": IP16.IPRIME16_VERSION,
              "system_prompt16_sha256": SD.sha_text(IP16.SYSTEM_PROMPT16), "system_prompt_chars": len(IP16.SYSTEM_PROMPT16), "output_spec": "指示文の中の JSON の形（OUTPUT_SCHEMA は送らない）",
              "response_format": {"type": "json_object"}, "score_version_for_classification": S16.SCORE16_VERSION, "inputs": hashes,
              "code_sha256": {rel(p): SD.file_sha(p) for p in CODE_FILES}, "caps": SD.caps16(approved_usd, len(calls), m, PRICES)}
    return SD.design16(calls, fields)


def env_fingerprint(ledger_path, transport_name, model_cfg=None):
    return {"model_cfg": model_cfg or MODEL_CFG, "ledger_path": str(Path(ledger_path).resolve()), "transport": transport_name, "python": sys.version.split()[0], "llm_io": IO.LLM_IO_VERSION,
            "send_version": SD.SEND16_VERSION}


def real_ledger_path():
    env = os.environ.pop("PLAZA_API_LEDGER", None)
    try:
        cfg = CFG.load_config() if hasattr(CFG, "load_config") else None
        p = CFG.ledger_path(cfg) if cfg else None
    finally:
        if env is not None:
            os.environ["PLAZA_API_LEDGER"] = env
    return Path(p).resolve() if p else None


def real_ledger_state():
    rp = real_ledger_path()
    if not (rp and rp.exists()):
        return None
    return SD.ledger_state_of(LC.Ledger(rp, {"pricing_per_1m": PRICES}))


# ==================================================================================== 実送信（今回は必ず止まる。入口と本体の両方で照合）
def run_real16(run_id, approval_path, run_dir, design_path, http_fn=None, headers_fn=None, ledger_path=None):
    """実送信の本体。承認の内容を照合し（入口とは独立にもう一度）、REAL_ENABLED16=False の間は送信口を作る前に止める。"""
    try:
        ap = IO.load_approval(approval_path)
    except IO.NotApproved:
        ap = None
    dsg = json.loads(Path(design_path).read_text(encoding="utf-8"))
    lp = Path(ledger_path) if ledger_path else real_ledger_path()
    ledger = LC.Ledger(lp, {"pricing_per_1m": PRICES}) if lp else None
    lstate = SD.ledger_state_of(ledger) if ledger and Path(lp).exists() else None
    eff = SD.effective_caps16(dsg, ap) if ap and not SD.approval_problems16(ap, run_id, dsg, lstate) else None
    probs = SD.approval_problems16(ap, run_id, dsg, lstate, effective_caps=eff)
    if not SD.REAL_ENABLED16:
        raise SD.RealDisabled("実送信は無効（REAL_ENABLED16=False）。送信は 0 回（本体）", probs)
    if probs:
        raise IO.NotApproved("; ".join(probs))
    inp, plan, hashes = load_inputs()
    calls = build_calls(inp, plan)
    if [c["request_sha256"] for c in calls] != [r["request_sha256"] for r in dsg["requests"]]:
        raise IO.NotApproved("送信本文が固定した設計と違う")
    inner = IO.ApprovalGatedChatTransport(approval_path, run_id, dsg["design_sha256"], http_fn=http_fn, headers_fn=headers_fn)
    r = SD.Runner16(run_dir, dict(dsg, run_id_for_ledger=run_id), calls, inner, ledger, env_fingerprint(lp, inner.name), "real_llm", run_id, real=True, caps=eff)
    return r, r.run()


def cmd_real(a):
    """入口: 承認の内容を照合してから本体を呼ぶ。今回は REAL_ENABLED16=False なので、照合の結果を示して必ず止まる。"""
    rid = getattr(a, "run_id", None)
    apath = getattr(a, "approval", None)
    dpath = getattr(a, "design", None) or (PROT / "send" / "design16.json")
    try:
        ap = IO.load_approval(apath) if apath else None
    except IO.NotApproved:
        ap = None
    dsg = json.loads(Path(dpath).read_text(encoding="utf-8")) if Path(dpath).exists() else None
    probs = SD.approval_problems16(ap, rid, dsg, real_ledger_state()) if dsg else ["fixed design missing"]
    if not SD.REAL_ENABLED16:
        raise SD.RealDisabled("実送信は今回の依頼の範囲外（承認なし。REAL_ENABLED16=False）。送信は 0 回（入口）", probs)
    if probs:
        raise SystemExit("承認の照合で止める: " + "; ".join(probs))
    run_real16(rid, apath, RUN16 / "send_real" / rid, dpath)


# ==================================================================================== 偽の送信の場面
def _payload_of(request):
    return json.loads(request["messages"][1]["content"])


def hold_item(utterance):
    it = copy.deepcopy(IP16.IP15.I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(type="hold", span=utterance[: min(len(utterance), 12)], persistence="unknown")
    return it


def responder16(script=None):
    """入力（送信本文）だけから応答を作る。期待は使わない。script: {(発話, 試行): 種類}。"""
    script = script or {}
    seen = {}

    def f(request, n):
        u = _payload_of(request)["utterance"]
        k = seen[u] = seen.get(u, 0) + 1
        kind = script.get((u, k)) or "structured"
        if kind == "structured":
            return IP16.mock_output([hold_item(u)])
        if kind == "empty":
            return IP16.mock_output([])
        if kind == "partial":
            it = hold_item(u)
            it.pop("persistence", None)
            it.pop("scope", None)
            return IP16.mock_output([it])
        if kind == "subfield_invalid":
            it = hold_item(u)
            it["quantity"] = "2台"
            return IP16.mock_output([it])
        if kind == "invalid":
            return '{"evidence": [ {"type": "hold", '
        if kind == "blank":
            return ""
        if kind == "length":
            return {"text": '{"evidence": [ {"type": "hold", "span": "', "finish_reason": "length"}
        if kind == "usage_none":
            return {"text": IP16.mock_output([hold_item(u)]), "usage_none": True}
        if kind == "timeout":
            raise IO.TransportError("timeout", "simulated timeout", billing_unknown=True)
        if kind == "http_5xx":
            raise IO.TransportError("http_5xx", "simulated 503", billing_unknown=True, status=503)
        if kind == "auth":
            raise IO.TransportError("http_4xx", "simulated 401", billing_unknown=False, status=401)
        if kind == "kill_mid_send":
            raise SD.SimKill("simulated kill in flight (no response)")
        raise ValueError(kind)
    return f


def scenario_dir(name):
    d = FAKE_DIR / name
    if not d.exists():
        return d
    n = 1
    while (FAKE_DIR / f"{name}.rerun{n}").exists():
        n += 1
    return FAKE_DIR / f"{name}.rerun{n}"


def run_fake(name, calls, dsg, script=None, caps=None, crash=None, d=None, stop_after=None, model_cfg=None, origin="fake_transport"):
    d = d or scenario_dir(name)
    d.mkdir(parents=True, exist_ok=True)
    lp = d / "fake_ledger.jsonl"
    rp = real_ledger_path()
    if rp is not None and lp.resolve() == rp:
        raise SystemExit("模擬台帳が実際の API 台帳と同じ場所を指している")
    ledger = LC.Ledger(lp, {"pricing_per_1m": PRICES})
    inner = SD.FakeChatTransport16(responder16(script))
    r = SD.Runner16(d, dsg, calls, inner, ledger, env_fingerprint(lp, inner.name, model_cfg), origin, dsg["run_id_for_ledger"], crash=crash, caps=caps)
    killed = None
    try:
        summ = r.run(stop_after=stop_after)
    except SD.SimKill as e:
        killed = str(e)
        summ = {"killed": killed, "budget": r.budget.summary(), "n_outputs": len(SD.rows(r.op))}
    return d, r, inner, ledger, summ


def sends_by_sha(inners):
    out = Counter()
    for x in inners:
        for req in x.sent:
            out[SD.sha_obj(req)] += 1
    return out


def rows_of(r):
    return SD.rows(r.op)


def final_of(r, ck):
    return next((x for x in rows_of(r) if x["call_key"] == ck), None)


def crash_scenario(name, calls, dsg, U, keys, ck, point, attempt=1, script=None, script_restart=None):
    """1 回目: 指定の位置で中断。2 回目: 再起動（再開）して最後まで。3 回目: もう一度再起動（送信 0 回のはず）。"""
    script = dict(script or {})
    d, r1, in1, lg1, s1 = run_fake(name, calls, dsg, script, crash={(point, ck, attempt)} if point else None)
    script2 = script_restart if script_restart is not None else {k: v for k, v in script.items() if v != "kill_mid_send"}
    _, r2, in2, lg2, s2 = run_fake(name, calls, dsg, script2, d=d)
    _, r3, in3, lg3, s3 = run_fake(name, calls, dsg, script2, d=d)
    sends = sends_by_sha([in1, in2, in3])
    sha_ck = next(c["request_sha256"] for c in calls if c["call_key"] == ck)
    rec = r3.reconcile()
    resumes = SD.rows(r3.cp)
    att_ids = [a.get("attempt_id") for a in (final_of(r3, ck) or {}).get("attempts", [])]
    j = r3.journal()
    return {"dir": rel(d), "point": point, "call_key": ck, "first": {"killed": s1.get("killed"), "n_outputs": s1.get("n_outputs")},
            "second": {"killed": s2.get("killed"), "resume": s2.get("resume"), "stopped": (s2.get("stopped") or {}).get("reason") if s2.get("stopped") else None, "n_outputs": s2.get("n_outputs")},
            "third": {"sent": len(in3.sent), "n_outputs": s3.get("n_outputs"), "stopped": (s3.get("stopped") or {}).get("reason") if s3.get("stopped") else None},
            "sends_of_call": sends.get(sha_ck, 0), "max_sends_per_request": max(sends.values()) if sends else 0, "total_sends": sum(sends.values()),
            "final": (final_of(r3, ck) or {}).get("final"), "final_attempts": (final_of(r3, ck) or {}).get("attempts"), "row_class": S16.classify_row16(final_of(r3, ck))["class"],
            "row_billing": S16.classify_row16(final_of(r3, ck))["billing"], "n_rows": len(rows_of(r3)), "unique_rows": len({x["call_key"] for x in rows_of(r3)}),
            "budget_attempts": r3.budget.summary()["attempts"], "ledger_rows": lg3.totals()["calls"], "reconcile": rec, "n_resume_records": len(resumes),
            "attempt_ids_unique": len(att_ids) == len(set(att_ids)), "settled_events_per_attempt_max": max(Counter(x["attempt_id"] for x in j if x.get("event") == "settled").values() or [0]),
            "output_rows_for_call": sum(1 for x in rows_of(r3) if x["call_key"] == ck)}


def ledger_rows_by_attempt(ledger):
    return Counter(r.get("attempt_id") for r in ledger.records())


def cmd_fake(a, dsg=None, out_rel="v4/v4_send_fake.json", unit="V16-4_send_resume", only_s1=False):
    t0 = time.time()
    rp = real_ledger_path()
    real_before = {"exists": bool(rp and rp.exists()), "sha256": SD.file_sha(rp) if rp and rp.exists() else None, "rows": sum(1 for _ in open(rp, encoding="utf-8")) if rp and rp.exists() else None}
    inp, plan, hashes = load_inputs()
    calls = build_calls(inp, plan)
    dsg = dsg or make_design(calls, hashes)
    dsg = dict(dsg, run_id_for_ledger=FAKE_LEDGER_RUN_ID)
    caps = dsg["caps"]
    keys = [c["call_key"] for c in calls]
    U = {c["call_key"]: _payload_of(c["request"])["utterance"] for c in calls}
    crit, out = {}, {}
    # --- 0 送信本文
    src = Path(__file__).read_text(encoding="utf-8")
    bad_tokens = ["evaluator" + "_only", "diag16_" + "expected", "EXP" + "15-", "EXP" + "16-", "spatial_step2_pw_v16_" + "diag", "read" + "ings"]
    req_text = json.dumps([c["request"] for c in calls], ensure_ascii=False)
    crit["送信本文は公開の入力だけから作る（このスクリプトは評価側の保存先・期待を参照せず、本文に期待の識別子・評価側の欄がない）"] = \
        not any(t in src for t in bad_tokens) and not any(t in req_text for t in ("EXP" + "15-", "EXP" + "16-", "read" + "ings", "should_change", "should_keep", "\"gold\"", "expect_id", "must_change"))
    imports = sorted({(n.module or "") for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom)} | {al.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Import) for al in n.names})
    crit["凍結した旧スクリプト（analysis の spatial_step2_*）を読み込まない（plaza_backend の consensus_w16・llm_io・llm_client・config だけ）"] = \
        not any(m.startswith("spatial_step2") for m in imports) and {m for m in imports if m.startswith("plaza_backend")} <= {"plaza_backend", "plaza_backend.consensus_pub", "plaza_backend.consensus_w16"}
    sysp = {c["request"]["messages"][0]["content"] for c in calls}
    crit["全呼び出しで指示（I′ v16）・モデル設定・出力の形が設計と一致し、本文の入力が固定した公開の入力と同じ（payload のハッシュ）"] = \
        sysp == {IP16.SYSTEM_PROMPT16} and all(c["request"]["model"] == MODEL_CFG["model"] and c["request"]["max_completion_tokens"] == MODEL_CFG["max_completion_tokens"]
                                                and c["request"].get("reasoning_effort") == MODEL_CFG["reasoning_effort"] and c["request"]["response_format"] == {"type": "json_object"} for c in calls) \
        and all(c["payload_matches_fixed"] for c in calls) and len(calls) == plan["n_items"]
    out["requests"] = {"n": len(calls), "bytes_mean": round(statistics.mean(c["bytes"] for c in calls)), "bytes_max": max(c["bytes"] for c in calls), "input_bound_sum": sum(c["input_bound"] for c in calls),
                       "design_sha256": dsg["design_sha256"], "request_sha256_list_sha": SD.sha_obj([c["request_sha256"] for c in calls])}
    # --- 1 正常・空・保留・一部欠落・下位の欄の型不正・形式不正・応答なし・打ち切り・通信の失敗（1 回）
    script = {}
    kinds = ["structured", "empty", "partial", "invalid", "blank", "subfield_invalid", "length"]
    for i, k in enumerate(keys):
        kd = kinds[i % len(kinds)]
        if kd != "structured":
            script[(U[k], 1)] = kd
    script[(U[keys[7]], 1)] = "timeout"
    script[(U[keys[14]], 1)] = "invalid"
    script[(U[keys[14]], 2)] = "invalid"
    script[(U[keys[21]], 1)] = "blank"
    script[(U[keys[21]], 2)] = "blank"
    d1, r1, in1, lg1, s1 = run_fake("S1_mixed", calls, dsg, script)
    rows1 = rows_of(r1)
    cls1 = Counter(S16.classify_row16(x)["class"] for x in rows1)
    out["S1_mixed"] = {"dir": rel(d1), "summary": {k: s1.get(k) for k in ("n_calls_this_run", "stopped", "n_outputs")}, "classification": dict(cls1), "n_retried": sum(1 for x in rows1 if len(x["attempts"]) > 1),
                       "reconcile": s1.get("reconcile"), "script_kinds": dict(Counter(script.values()))}
    want = {"structured", "normal_empty", "held", "partial_missing", "subfield_type_invalid", "format_invalid", "no_response"}
    crit["S1: 60 呼び出し全てに最終の記録があり、正常（保留）・空・一部欠落・下位の欄の型不正・形式不正（再試行後も）・応答なしを区別する"] = \
        len(rows1) == len(calls) and len({x["call_key"] for x in rows1}) == len(calls) and want - {"structured"} <= set(cls1) and s1["stopped"] is None
    first_kind = {k: script.get((U[k], 1)) for k in keys}
    crit["S1: 形式不正・空の応答・打ち切り・通信の一時的な失敗は 1 回だけ再試行し、内容の結果（空・保留・一部欠落・型不正）は再試行しない（論理呼び出しあたり最大 2 試行）"] = \
        all(len(x["attempts"]) <= 2 for x in rows1) and all(len(x["attempts"]) == 2 for x in rows1 if first_kind[x["call_key"]] in ("invalid", "blank", "timeout", "length")) \
        and all(len(x["attempts"]) == 1 for x in rows1 if first_kind[x["call_key"]] in (None, "empty", "partial", "subfield_invalid"))
    crit["S1: 予算と模擬台帳を試行 ID で突き合わせて差がない（行数・額・試行）、偽の usage は印つき"] = (s1.get("reconcile") or {}).get("explained") is True \
        and all(x.get("fake_usage") for x in lg1.records() if x["status"] == "ok") and max(ledger_rows_by_attempt(lg1).values()) == 1
    crit["S1: 偽の送信の出力は実LLM の成功に数えない（counted_as_llm_success=false、output_origin=fake_transport）"] = all(not x["counted_as_llm_success"] and x["output_origin"] == "fake_transport" for x in rows1)
    if only_s1:
        res = {"run_id": RUN_ID, "unit": unit, "kind": "send_path_fake_final_bodies（固定した設計の本文で偽の送信。実送信 0 回）", "api_calls": 0, "saved_at": now(), "send_version": SD.SEND16_VERSION,
               "design_sha256": dsg["design_sha256"], "results": out, "criteria": crit, "all_criteria_met": all(crit.values()), "sec": round(time.time() - t0, 1)}
        return res
    # --- 2 再実行で二重送信・二重適用しない
    _, r1b, in1b, _, s1b = run_fake("S1_mixed", calls, dsg, script, d=d1)
    crit["S2: 完了した run を同じ条件で再実行しても送信 0 回・出力の行は増えない（二重送信・二重適用なし）"] = len(in1b.sent) == 0 and len(rows_of(r1b)) == len(calls) and s1b["n_calls_this_run"] == 0
    # --- 3 再利用の拒否（入力・版・環境・出所）
    refused = {}
    inp2 = copy.deepcopy(inp)
    inp2["items"][0]["utterance"] += "（変更）"
    calls2 = build_calls(inp2, plan)
    for nm, kw in (("input_changed", {"calls": calls2, "dsg": dsg}), ("design_changed", {"calls": calls, "dsg": dict(dsg, design_sha256="x" + dsg["design_sha256"][1:])}),
                   ("env_changed", {"calls": calls, "dsg": dsg, "model_cfg": dict(MODEL_CFG, max_completion_tokens=1000)}),
                   ("origin_real_llm", {"calls": calls, "dsg": dsg, "origin": "real_llm"})):
        try:
            run_fake("S1_mixed", kw["calls"], kw["dsg"], script, d=d1, model_cfg=kw.get("model_cfg"), origin=kw.get("origin", "fake_transport"))
            refused[nm] = False
        except SD.ReuseRefused as e:
            refused[nm] = str(e)[:160]
    out["S3_reuse_refusal"] = refused
    crit["S3: 入力・設計のハッシュ・環境（モデル設定）・出所（偽→実LLM）が違う再開・再利用を拒否する（偽の結果を実応答として使えない）"] = all(bool(v) for v in refused.values())
    # --- 4 課金不明の停止（再起動で解除しない）
    sc4 = {(U[keys[2]], 1): "timeout", (U[keys[2]], 2): "http_5xx"}
    d4, r4, in4, lg4, s4 = run_fake("S4_billing_unknown_stop", calls, dsg, sc4)
    _, r4b, in4b, lg4b, s4b = run_fake("S4_billing_unknown_stop", calls, dsg, {}, d=d4)
    sc4c = {(U[keys[1]], 1): "usage_none", (U[keys[4]], 1): "usage_none"}
    d4c, r4c, in4c, lg4c, s4c = run_fake("S4b_usage_missing_stop", calls, dsg, sc4c)
    _, r4d, in4d, _, s4d = run_fake("S4b_usage_missing_stop", calls, dsg, {}, d=d4c)
    out["S4_billing_unknown_stop"] = {"dir": rel(d4), "stopped": s4["stopped"], "sent": len(in4.sent), "held_usd": s4["budget"]["held_usd"], "restart_sent": len(in4b.sent), "restart_stopped": s4b["stopped"],
                                      "reconcile": s4b["reconcile"], "usage_missing": {"dir": rel(d4c), "stopped": s4c["stopped"], "sent": len(in4c.sent), "restart_sent": len(in4d.sent)},
                                      "rows_after_stop": dict(Counter(S16.classify_row16(x)["class"] for x in rows_of(r4b))), "n_rows": len(rows_of(r4b))}
    crit["S4: 課金不明の試行が run 全体で 2 回になったら止まり（通信の失敗・usage の欠け）、再起動しても送らない（留保は予約額で予算と台帳に残る）"] = \
        (s4["stopped"] or {}).get("reason") == "billing_unknown_limit" and len(in4.sent) == 4 and len(in4b.sent) == 0 and (s4b["stopped"] or {}).get("reason") == "billing_unknown_limit" \
        and s4["budget"]["held_usd"] > 0 and s4b["reconcile"]["explained"] and (s4c["stopped"] or {}).get("reason") == "billing_unknown_limit" and len(in4c.sent) == 5 and len(in4d.sent) == 0
    # --- 5 試行数・金額・出力トークンの上限（再起動で解除しない）
    d5, r5, in5, lg5, s5 = run_fake("S5_attempt_cap", calls, dsg, {}, caps=dict(caps, max_attempts=5))
    _, r5r, in5r, _, s5r = run_fake("S5_attempt_cap", calls, dsg, {}, caps=dict(caps, max_attempts=5), d=d5)
    d5b, r5b, in5b, lg5b, s5b = run_fake("S5_usd_cap", calls, dsg, {}, caps=dict(caps, approved_usd=0.01))
    d5c, r5c, in5c, lg5c, s5c = run_fake("S5_output_token_cap", calls, dsg, {}, caps=dict(caps, max_output_tokens=MODEL_CFG["max_completion_tokens"] + 100))
    caps_try = {}
    try:
        run_fake("S5_attempt_cap", calls, dsg, {}, caps=dict(caps, max_attempts=50), d=d5)
        caps_try["raise_cap_on_restart"] = False
    except IO.CapsChanged as e:
        caps_try["raise_cap_on_restart"] = str(e)[:120]
    out["S5_caps"] = {"attempt_cap": {"stopped": s5["stopped"], "sent": len(in5.sent), "ledger_rows": lg5.totals()["calls"], "restart_sent": len(in5r.sent)},
                      "usd_cap": {"stopped": s5b["stopped"], "sent": len(in5b.sent), "ledger_rows": lg5b.totals()["calls"]},
                      "output_token_cap": {"stopped": s5c["stopped"], "sent": len(in5c.sent)}, "cap_change_on_restart": caps_try,
                      "unexecuted_rows_after_attempt_cap": dict(Counter(S16.classify_row16(final_of(r5r, k))["class"] for k in keys))}
    crit["S5: 試行数の上限で 6 回目の前に止まり、金額の上限では 1 回も送らず、出力トークンの上限（実出力＋次の予約 1,200 が超える）で 2 回目の前に止まる。再起動しても送らず、上限を変えた再開は拒否する"] = \
        (s5["stopped"] or {}).get("reason") == "attempt_cap" and len(in5.sent) == 5 and lg5.totals()["calls"] == 5 and len(in5r.sent) == 0 \
        and (s5b["stopped"] or {}).get("reason") == "usd_cap" and len(in5b.sent) == 0 and lg5b.totals()["calls"] == 0 \
        and (s5c["stopped"] or {}).get("reason") == "output_token_cap" and len(in5c.sent) == 1 and bool(caps_try["raise_cap_on_restart"])
    # --- 6 中断位置 6 か所の再起動による再開
    C = {}
    C["C1_after_reserve"] = crash_scenario("S6_C1_after_reserve", calls, dsg, U, keys, keys[3], "after_reserve")
    C["C2_mid_send"] = crash_scenario("S6_C2_mid_send", calls, dsg, U, keys, keys[5], None, script={(U[keys[5]], 1): "kill_mid_send"})
    C["C3_after_ledger"] = crash_scenario("S6_C3_after_ledger", calls, dsg, U, keys, keys[6], "after_ledger")
    C["C4_after_settle"] = crash_scenario("S6_C4_after_settle", calls, dsg, U, keys, keys[8], "after_settle")
    C["C5_mid_retry"] = crash_scenario("S6_C5_mid_retry", calls, dsg, U, keys, keys[9], "mid_retry", script={(U[keys[9]], 1): "invalid"}, script_restart={})
    C["C6_after_cumulative_stop"] = crash_scenario("S6_C6_after_cumulative_stop", calls, dsg, U, keys, keys[10], "after_cumulative_stop", attempt=2,
                                                   script={(U[keys[10]], 1): "timeout", (U[keys[10]], 2): "timeout"})
    out["S6_crash_points"] = C
    common = all(c["max_sends_per_request"] <= 2 and c["attempt_ids_unique"] and c["settled_events_per_attempt_max"] == 1 and c["output_rows_for_call"] == 1 and c["third"]["sent"] == 0
                 and c["reconcile"]["explained"] and c["unique_rows"] == c["n_rows"] for c in C.values())
    crit["S6 共通: 6 か所とも、再起動後に同じ試行 ID の精算は 1 回・出力の行は呼び出しごとに 1 行・2 回目の再起動では送信 0 回・予算と台帳の照合に差がない"] = common
    c1, c2, c3, c4, c5, c6 = (C[k] for k in ("C1_after_reserve", "C2_mid_send", "C3_after_ledger", "C4_after_settle", "C5_mid_retry", "C6_after_cumulative_stop"))
    crit["S6-C1 予約の後・送信の前: 送っていない予約は解放して試行に数えず、再開で 1 回だけ送る（台帳の行なし）"] = \
        c1["first"]["killed"] and c1["second"]["resume"]["released_not_sent"] == 1 and c1["sends_of_call"] == 1 and c1["row_class"] == "held" and c1["budget_attempts"] == c1["total_sends"] == c1["ledger_rows"]
    crit["S6-C2 送信の途中（応答・課金が不明）: 送り直さず、予約額で留保し、台帳に留保の行を書き、出力は途中停止・課金不明として残す"] = \
        c2["first"]["killed"] and c2["sends_of_call"] == 1 and c2["second"]["resume"]["uncertain_held"] == 1 and c2["second"]["resume"]["hold_rows_written"] >= 1 \
        and c2["row_class"] == "stopped_midway" and c2["row_billing"] == "billing_unknown" and (c2["final"] or {}).get("failure_class") == "uncertain_send_held"
    crit["S6-C3 台帳の行の後・精算の前: 台帳の行で精算し、保存した応答から出力を作る（出力は失われない・送り直さない）"] = \
        c3["first"]["killed"] and c3["sends_of_call"] == 1 and c3["second"]["resume"]["settled_from_ledger"] == 1 and c3["row_class"] == "held" and c3["row_billing"] == "actual"
    crit["S6-C4 精算の後・出力の保存の前: 保存した応答から出力を作り直し、二重に精算しない"] = \
        c4["first"]["killed"] and c4["sends_of_call"] == 1 and c4["second"]["resume"]["outputs_rebuilt"] == 1 and c4["row_class"] == "held" and c4["budget_attempts"] == c4["ledger_rows"] == c4["total_sends"]
    crit["S6-C5 再試行の途中: 1 回目を数えたまま、残りの 1 試行だけ送る（論理呼び出しあたり計 2 試行）"] = \
        c5["first"]["killed"] and c5["sends_of_call"] == 2 and len(c5["final_attempts"] or []) == 2 and c5["second"]["resume"]["continued_calls"] == 1 and c5["row_class"] == "held"
    crit["S6-C6 累積の停止条件の直後: 再起動しても停止を解除せず送らない（止めた呼び出しは技術失敗、以後は未実行）"] = \
        c6["first"]["killed"] and c6["sends_of_call"] == 2 and c6["second"]["stopped"] == "billing_unknown_limit" and c6["third"]["stopped"] == "billing_unknown_limit" \
        and c6["n_rows"] == keys.index(keys[10]) + 1 and c6["row_class"] == "no_response" and c6["row_billing"] == "billing_unknown"
    # --- 6b v15 S6 の差（台帳 59 行・予算 60）の再現と解消、説明できない差での停止
    d6v = scenario_dir("S6v15_unreflected_hold")
    d6v.mkdir(parents=True, exist_ok=True)
    _, r6v, in6v, lg6v, s6v = run_fake("S6v15_unreflected_hold", calls, dsg, {}, d=d6v, stop_after=3)
    bg = IO.BudgetGuard(d6v / "budget.json", caps)
    rid_x, w_x = bg.reserve(MODEL_CFG["model"], calls[3]["input_bound"], MODEL_CFG["max_completion_tokens"], meta={"run_id": FAKE_LEDGER_RUN_ID, "item_id": keys[3], "call_no": 1})
    SD.append_jsonl(d6v / "journal.jsonl", {"event": "reserved", "attempt_id": rid_x, "attempt": 1, "call_key": keys[3], "input_bound": calls[3]["input_bound"], "reserved_usd": round(w_x, 8),
                                           "request_sha256": calls[3]["request_sha256"], "at": now()})
    SD.append_jsonl(d6v / "journal.jsonl", {"event": "send_begin", "attempt_id": rid_x, "call_key": keys[3], "attempt": 1, "at": now()})
    moved = bg.reconcile_open_on_resume(lambda rid: None)            # v15 の経路: 予算では留保・台帳には行がない（ledger_reflected=False）
    before = {"budget_attempts": bg.summary()["attempts"], "ledger_rows": lg6v.totals()["calls"], "unreflected": len(bg.unreflected_uncertain()), "held_usd": bg.summary()["held_usd"]}
    _, r6w, in6w, lg6w, s6w = run_fake("S6v15_unreflected_hold", calls, dsg, {}, d=d6v)
    after = {"budget_attempts": r6w.budget.summary()["attempts"], "ledger_rows": lg6w.totals()["calls"], "unreflected": len(r6w.budget.unreflected_uncertain()), "held_usd": r6w.budget.summary()["held_usd"],
             "reconcile": s6w["reconcile"], "sends_of_held_call": sends_by_sha([in6w]).get(calls[3]["request_sha256"], 0)}
    out["S6v15_unreflected_hold"] = {"dir": rel(d6v), "moved": len(moved["uncertain_new"]), "before": before, "after": after,
                                     "held_row": [{k: x.get(k) for k in ("status", "sent", "billing_unknown", "cost_reserved_usd", "written_on_resume")} for x in lg6w.records() if x.get("attempt_id") == rid_x]}
    crit["S6v15: 台帳に反映していない留保（予算の試行 4・台帳 3 行）を、反映済みとせず、再開で留保の行を書いてから反映済みにし、留保は予算に残る（送り直さない）"] = \
        before["budget_attempts"] == before["ledger_rows"] + 1 and before["unreflected"] == 1 and after["unreflected"] == 0 and after["ledger_rows"] == after["budget_attempts"] \
        and after["held_usd"] >= round(w_x, 6) - 1e-9 and after["reconcile"]["explained"] and after["sends_of_held_call"] == 0 and len(out["S6v15_unreflected_hold"]["held_row"]) == 1
    d6u = scenario_dir("S6_unexplained_diff_stop")
    _, r6u, in6u, lg6u, s6u = run_fake("S6_unexplained_diff_stop", calls, dsg, {}, d=d6u, stop_after=2)
    with open(d6u / "fake_ledger.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": IO.now_iso(), "run_id": FAKE_LEDGER_RUN_ID, "attempt_id": "zzzzzzzzzzzz", "status": "ok", "cost_usd": 0.01, "prompt_tokens": 10, "completion_tokens": 10,
                            "note": "照合の試験のために足した、予算に対応のない行"}, ensure_ascii=False) + "\n")
    stop_u = None
    try:
        _, r6u2, in6u2, _, s6u2 = run_fake("S6_unexplained_diff_stop", calls, dsg, {}, d=d6u)
    except SD.ReconcileStop as e:
        stop_u = str(e)[:200]
    try:
        _, r6u3, in6u3, _, s6u3 = run_fake("S6_unexplained_diff_stop", calls, dsg, {}, d=d6u)
        restart_u = {"sent": len(in6u3.sent), "stopped": (s6u3.get("stopped") or {}).get("reason")}
    except SD.ReconcileStop as e:
        restart_u = {"sent": 0, "stopped": "reconcile_mismatch(raised)", "detail": str(e)[:120]}
    st_u = json.loads((d6u / "stop_state.json").read_text(encoding="utf-8")) if (d6u / "stop_state.json").exists() else None
    out["S6_unexplained_diff_stop"] = {"dir": rel(d6u), "stopped_with": stop_u, "stop_state": (st_u or {}).get("reason"), "restart": restart_u}
    crit["S6: 予算と台帳の差を説明できない時（予算に対応のない台帳の行）、再開の照合で送信の前に止め、停止を保存し、再起動でも送らない"] = \
        bool(stop_u) and (st_u or {}).get("reason") == "reconcile_mismatch" and restart_u["sent"] == 0
    # --- 7 認証・設定の不備（再起動で解除しない）
    d7, r7, in7, lg7, s7 = run_fake("S7_auth_stop", calls, dsg, {(U[keys[1]], 1): "auth"})
    _, r7b, in7b, _, s7b = run_fake("S7_auth_stop", calls, dsg, {}, d=d7)
    out["S7_auth_stop"] = {"dir": rel(d7), "stopped": s7["stopped"], "sent": len(in7.sent), "restart_sent": len(in7b.sent), "restart_stopped": s7b["stopped"]}
    crit["S7: 認証・設定の不備（401）は再試行せずに止め、再起動しても止まったまま（送信 0 回）"] = (s7["stopped"] or {}).get("reason") == "transport_auth_config" and len(in7.sent) == 2 \
        and len(in7b.sent) == 0 and (s7b["stopped"] or {}).get("reason") == "transport_auth_config"
    # --- 8 実送信の承認の照合（実送信は無効のまま・外部と通信しない）
    gate = {}
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        led = td / "fake_shared_ledger.jsonl"
        led.write_text(json.dumps({"ts": "t", "run_id": "other", "status": "ok", "cost_usd": 1.25, "prompt_tokens": 1, "completion_tokens": 1}) + "\n", encoding="utf-8")
        lstate = SD.ledger_state_of(LC.Ledger(led, {"pricing_per_1m": PRICES}))
        dpath = td / "design16.json"
        dsg_fixed = make_design(calls, hashes)
        dpath.write_text(json.dumps(dsg_fixed, ensure_ascii=False), encoding="utf-8")
        rid = SD.REAL_RUN_PREFIX + "20261221test"
        good = {"approved_usd": dsg_fixed["caps"]["approved_usd"], "approved_by": "test", "approved_at": "test", "quote": "test", "run_id": rid, "run_id_prefix": SD.REAL_RUN_PREFIX,
                "design_sha256": dsg_fixed["design_sha256"], "model": MODEL_CFG["model"], "ledger_at_approval_usd": lstate["usd"], "ledger_rows_at_approval": lstate["rows"],
                "max_attempts": dsg_fixed["caps"]["max_attempts"], "max_output_tokens_total": dsg_fixed["caps"]["max_output_tokens"], "per_call_output_cap": dsg_fixed["caps"]["per_call_output_cap"],
                "max_billing_unknown": SD.MAX_BILLING_UNKNOWN}
        cases = {"correct_approval": (good, rid), "no_approval": (None, rid), "wrong_run_id": (good, SD.REAL_RUN_PREFIX + "20261221other"), "wrong_prefix": (dict(good, run_id="pw-v16-x"), "pw-v16-x"),
                 "wrong_design_hash": (dict(good, design_sha256="0" * 64), rid), "model_mismatch": (dict(good, model="gpt-other"), rid),
                 "ledger_usd_mismatch": (dict(good, ledger_at_approval_usd=lstate["usd"] + 0.5), rid), "ledger_rows_mismatch": (dict(good, ledger_rows_at_approval=lstate["rows"] + 3), rid),
                 "cap_usd_mismatch": (dict(good, approved_usd=3.0), rid), "cap_attempts_mismatch": (dict(good, max_attempts=60), rid),
                 "cap_output_mismatch": (dict(good, max_output_tokens_total=100000), rid), "billing_unknown_mismatch": (dict(good, max_billing_unknown=5), rid)}
        never = lambda *a_, **k_: (_ for _ in ()).throw(AssertionError("must not be called"))  # noqa: E731
        for nm, (ap_, rid_) in cases.items():
            apath = td / f"ap_{nm}.json"
            if ap_ is not None:
                apath.write_text(json.dumps(ap_, ensure_ascii=False), encoding="utf-8")
            res_entry, res_body = None, None
            try:
                cmd_real(argparse.Namespace(run_id=rid_, approval=str(apath) if ap_ is not None else None, design=str(dpath)))
                res_entry = {"stopped": False}
            except SD.RealDisabled as e:
                res_entry = {"stopped": "real_disabled", "problems": e.problems}
            try:
                run_real16(rid_, apath, td / f"run_{nm}", dpath, http_fn=never, headers_fn=never, ledger_path=led)
                res_body = {"stopped": False}
            except SD.RealDisabled as e:
                res_body = {"stopped": "real_disabled", "problems": e.problems}
            # 入口は実際の API 台帳の起点で照合するので台帳の問題が出る。本体（模擬の共有台帳）の結果で内容の照合を判定する
            gate[nm] = {"entry": res_entry, "body": res_body}
        caps_eff = SD.effective_caps16(dsg_fixed, good)
        minmerged = dict(caps_eff, max_attempts=min(caps_eff["max_attempts"], 60))
        gate["effective_caps_equal_design"] = {"problems_exact": SD.approval_problems16(good, rid, dsg_fixed, lstate, effective_caps=caps_eff),
                                               "problems_min_merged": SD.approval_problems16(good, rid, dsg_fixed, lstate, effective_caps=minmerged)}
        tampered = dict(dsg_fixed, caps=dict(dsg_fixed["caps"], approved_usd=9.0))
        gate["design_file_tampered"] = SD.approval_problems16(dict(good), rid, tampered, lstate)
    out["S8_approval"] = gate
    body_probs = {nm: (v["body"] or {}).get("problems") for nm, v in gate.items() if isinstance(v, dict) and "body" in v}
    crit["S8: 実送信が無効なので入口（cmd_real）と本体（run_real16）の両方が送信口を作る前に止まる（承認が正しくても止まる・外部と通信しない）"] = \
        all(v["entry"]["stopped"] == "real_disabled" and v["body"]["stopped"] == "real_disabled" for nm, v in gate.items() if isinstance(v, dict) and "entry" in v)
    crit["S8: 承認の内容の照合（実送信の無効とは別）で、承認なし・実行 ID 違い・接頭辞違い・設計のハッシュ違い・モデル・台帳の起点（額・行数）・上限（額・試行・出力・課金不明）の不一致を全て検出し、正しい承認では問題なし"] = \
        body_probs["correct_approval"] == [] and all(body_probs[k] for k in cases if k != "correct_approval")
    crit["S8: 実際に使う上限は設計の上限そのもので、最小値で混ぜた上限・書き換えた設計のファイルは照合で拒否する"] = gate["effective_caps_equal_design"]["problems_exact"] == [] \
        and bool(gate["effective_caps_equal_design"]["problems_min_merged"]) and bool(gate["design_file_tampered"])
    # --- 10 実送信の本体と同じ Runner を台帳の絶対上限つき（real=True）で、偽の送信口・一時の模擬台帳で通す（送信口は作らない）
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        led = td / "fake_shared_ledger.jsonl"
        led.write_text(json.dumps({"ts": "t", "run_id": "other", "status": "ok", "cost_usd": 0.5}) + "\n", encoding="utf-8")
        lg = LC.Ledger(led, {"pricing_per_1m": PRICES})
        ap10 = {"ledger_at_approval_usd": 0.5, "approved_usd": dsg["caps"]["approved_usd"]}
        eff = dict(SD.effective_caps16(dsg, ap10), absolute_cap_usd=0.5 + 0.2)
        inner = SD.FakeChatTransport16(responder16({}))
        r10 = SD.Runner16(td / "run", dict(dsg, run_id_for_ledger=SD.REAL_RUN_PREFIX + "fake-wiring"), calls, inner, lg, env_fingerprint(led, inner.name), "fake_transport",
                          SD.REAL_RUN_PREFIX + "fake-wiring", real=True, caps=eff)
        s10 = r10.run()
    out["S10_ledger_absolute_cap"] = {"stopped": s10["stopped"], "sent": len(inner.sent), "reconcile": s10["reconcile"]}
    crit["S10: 台帳全体の絶対上限（承認時の台帳の額＋承認額）で止まる（real=True の予算。送信口は偽）"] = (s10["stopped"] or {}).get("reason") == "ledger_absolute_cap" and 0 < len(inner.sent) < len(calls)
    # --- 9 秘密情報・実際の台帳
    files = [p for p in FAKE_DIR.rglob("*") if p.is_file()]
    blob = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in files)
    crit["S9: 偽の送信の記録（台帳・試行・応答・出力・予算・停止）に認証の情報（Authorization・Bearer・sk-・API キーの欄）がない"] = not any(t in blob for t in ("Authori" + "zation", "Bear" + "er ", "\"s" + "k-", "OPENAI_" + "API_KEY", "api" + "_key"))
    rp_after = {"exists": bool(rp and rp.exists()), "sha256": SD.file_sha(rp) if rp and rp.exists() else None, "rows": sum(1 for _ in open(rp, encoding="utf-8")) if rp and rp.exists() else None}
    crit["実際の API 台帳は変わらない（偽の送信は専用の模擬台帳だけへ書く）"] = rp_after == real_before and all((p.name != "api_ledger.jsonl") for p in files)
    out["real_ledger"] = {"path": rel(rp) if rp else None, "before": real_before, "after": rp_after}
    res = {"run_id": RUN_ID, "unit": unit, "kind": "send_path_fake（偽の送信口・模擬台帳。実送信 0 回）", "api_calls": 0, "saved_at": now(), "send_version": SD.SEND16_VERSION,
           "design_sha256_in_memory": dsg["design_sha256"], "code_sha256": dsg["code_sha256"], "results": out, "criteria": crit, "all_criteria_met": all(crit.values()), "sec": round(time.time() - t0, 1),
           "note": "偽の送信口の応答は送信本文（公開の入力）だけから作った模擬で、実LLM の出力・採点の対象ではない。usage も模擬（fake=true）。設計はこの実行の中で作ったもの（固定は design コマンド）"}
    p, how = save_new(RUN16 / out_rel, res)
    if RUN16 == OUT16 / "runs" / RUN_ID:
        progress_mark16(unit, "done", [rel(p)], res, command="PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v16_send.py fake")
    for k, v in crit.items():
        print(("OK  " if v else "NG  ") + k)
    print(rel(p), how)
    return res, p


# ==================================================================================== 設計の固定（V16-6）
def cmd_design(a):
    inp, plan, hashes = load_inputs()
    calls = build_calls(inp, plan)
    dsg = make_design(calls, hashes)
    dp = PROT / "send" / "design16.json"
    if dp.exists():
        old = json.loads(dp.read_text(encoding="utf-8"))
        if old["design_sha256"] != dsg["design_sha256"]:
            raise SystemExit("固定した設計（design16.json）と今の設計が違う。条件の固定ファイルは上書きしない（版を分けること）")
        how = "same"
    else:
        dp.parent.mkdir(parents=True, exist_ok=True)
        dp.write_text(json.dumps(dsg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        how = "new"
    (dp.parent / "design16.sha256").write_text(f"{dsg['design_sha256']}  design_sha256 of design16.json\n{SD.file_sha(dp)}  design16.json\n", encoding="utf-8")
    res = cmd_fake(a, dsg=dsg, only_s1=True, unit="V16-6_design_estimate")
    res["criteria"]["固定した設計の送信本文（60 件の request_sha256）で偽の送信をやり直し、本文が設計と一致する"] = \
        [r["request_sha256"] for r in dsg["requests"]] == [c["request_sha256"] for c in calls] and res["results"]["requests"]["design_sha256"] == dsg["design_sha256"]
    res["all_criteria_met"] = all(res["criteria"].values())
    p, how2 = save_new(RUN16 / "v6/v6_fake_final_bodies.json", res)
    progress_mark16("V16-6_design_estimate", "running", [rel(dp), rel(dp.parent / "design16.sha256"), rel(p)], res,
                    command="PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v16_send.py estimate")
    for k, v in res["criteria"].items():
        print(("OK  " if v else "NG  ") + k)
    print(rel(dp), how, dsg["design_sha256"], rel(p), how2)


# ==================================================================================== 見積り（V16-6）
def past_run_stats(run_id="pw-i3-20261215a"):
    rp = real_ledger_path()
    rows = [json.loads(ln) for ln in open(rp, encoding="utf-8") if ln.strip()] if rp and rp.exists() else []
    rows = [r for r in rows if r.get("run_id") == run_id and r.get("status") == "ok" and r.get("prompt_tokens")]
    if not rows:
        return None
    ratio = [r["prompt_tokens"] / r["est_input_tokens"] for r in rows if r.get("est_input_tokens")]
    ct = sorted(r["completion_tokens"] for r in rows)
    rt = sorted((r.get("reasoning_tokens") or 0) for r in rows)
    lat = sorted(r.get("latency_ms") or 0 for r in rows)
    q = lambda xs, p: xs[min(len(xs) - 1, int(math.ceil(p * len(xs))) - 1)]  # noqa: E731
    return {"run_id": run_id, "n_ok_rows": len(rows), "ratio_prompt_to_bound": {"mean": round(statistics.mean(ratio), 4), "max": round(max(ratio), 4)},
            "completion_tokens_incl_reasoning": {"mean": round(statistics.mean(ct), 1), "p95": q(ct, 0.95), "max": ct[-1]},
            "reasoning_tokens_within_completion": {"mean": round(statistics.mean(rt), 1), "p95": q(rt, 0.95), "max": rt[-1]},
            "latency_ms": {"mean": round(statistics.mean(lat)), "p95": q(lat, 0.95), "max": lat[-1]}, "finish_length": sum(1 for r in rows if r.get("finish_reason") == "length"),
            "n_completion_over_1200": sum(1 for x in ct if x > 1200)}


def cmd_estimate(a):
    t0 = time.time()
    inp, plan, hashes = load_inputs()
    calls = build_calls(inp, plan)
    dp = PROT / "send" / "design16.json"
    dsg = json.loads(dp.read_text(encoding="utf-8"))
    if dsg["design_sha256"] != make_design(calls, hashes)["design_sha256"]:
        raise SystemExit("固定した設計と今の本文・コードが違う（見積りは固定した設計に対して行う）")
    n = len(calls)
    bounds = [c["input_bound"] for c in calls]
    st = past_run_stats()
    pc, ps = PRICES[MODEL_CFG["model"]], PRICE_STANDARD
    oc = MODEL_CFG["max_completion_tokens"]
    A = SD.MAX_ATTEMPTS_PER_CALL
    caps = dsg["caps"]
    worst = [b * pc["input"] / 1e6 + oc * pc["output"] / 1e6 for b in bounds]
    est = {"n_logical_calls": n, "max_attempts": A * n, "input_bound_tokens": {"sum": sum(bounds), "mean": round(statistics.mean(bounds)), "max": max(bounds)}, "output_cap_per_attempt": oc,
           "model_cfg": MODEL_CFG, "past_run": st, "reasoning_tokens_rule": "推論トークンは completion_tokens の内訳。出力の合計（completion_tokens）に足し直さない"}
    ref = cons = None
    if st:
        r_mean, r_max = st["ratio_prompt_to_bound"]["mean"], st["ratio_prompt_to_bound"]["max"]
        o_mean, o_p95 = st["completion_tokens_incl_reasoning"]["mean"], st["completion_tokens_incl_reasoning"]["p95"]
        ref = sum(b * r_mean for b in bounds) * ps["input"] / 1e6 + n * o_mean * ps["output"] / 1e6
        cons = (sum(b * r_max for b in bounds) * pc["input"] / 1e6 + n * o_p95 * pc["output"] / 1e6) * 1.2
        lat_mean, lat_p95 = st["latency_ms"]["mean"] / 1000, st["latency_ms"]["p95"] / 1000
        est["time"] = {"reference_sec": round(n * lat_mean), "conservative_sec": round(n * 1.2 * lat_p95), "max_attempts_sec": round(A * n * max(lat_p95, 60.0)),
                       "note": "逐次の送信。最大は全試行が 60 秒（送信口の既定のタイムアウト）か p95 の大きい方まで掛かった場合"}
    strict = sum(worst) * A
    est["cost_usd"] = {"reference": round(ref, 3) if ref is not None else None, "conservative": round(cons, 3) if cons is not None else None,
                       "conservative_with_regional_10pct": round(cons * 1.1, 3) if cons is not None else None, "max_attempts_upper_bound": round(strict, 3),
                       "reservation_per_attempt": {"mean": round(statistics.mean(worst), 5), "max": round(max(worst), 5)},
                       "definitions": {"reference": "過去の実送信の実入力/上界の比の平均×各本文の上界を標準の入力単価 $2.00、出力（推論を含む）は過去の平均を $10.00。1 試行ずつ",
                                       "conservative": "比の最大×上界を保守的な入力単価 $2.50、出力（推論を含む）は過去の p95 を $10.00、さらに再試行の余裕 20%",
                                       "max_attempts_upper_bound": "全呼び出しが最大 2 試行、入力は本文の上界全て、出力は上限 1,200 全てを保守的な単価で（予約の合計の最大）",
                                       "reservation_per_attempt": "1 試行の送信の前に予約する最悪値（上界の入力×$2.50＋1,200×$10）"}}
    cap = caps["approved_usd"]
    # 上限の中で終わらない危険: 予約は 1 試行ずつ（逐次）なので、確定額＋次の予約が上限を超える時点で止まる
    def calls_completed(cost_per_call, extra_attempt_frac=0.0):
        spent, k = 0.0, 0
        for w, b in zip(worst, bounds):
            c = cost_per_call(b)
            if spent + w > cap + 1e-12:
                break
            spent += c * (1 + extra_attempt_frac)
            k += 1
        return k
    risk = {}
    if st:
        risk["reference_calls_completed"] = calls_completed(lambda b: b * st["ratio_prompt_to_bound"]["mean"] * pc["input"] / 1e6 + st["completion_tokens_incl_reasoning"]["mean"] * pc["output"] / 1e6)
        risk["conservative_calls_completed"] = calls_completed(lambda b: b * st["ratio_prompt_to_bound"]["max"] * pc["input"] / 1e6 + st["completion_tokens_incl_reasoning"]["p95"] * pc["output"] / 1e6, 0.2)
    risk["worst_all_max_output_calls_completed"] = calls_completed(lambda b: b * pc["input"] / 1e6 + oc * pc["output"] / 1e6)
    risk["worst_all_two_attempts_calls_completed"] = calls_completed(lambda b: 2 * (b * pc["input"] / 1e6 + oc * pc["output"] / 1e6))
    risk["billing_unknown_two_holds_usd"] = round(2 * max(worst), 4)
    risk["unexecuted_handling"] = ("上限・停止で送れなかった呼び出しは未実行（not_executed）・途中停止（stopped_midway）として記録し、計画の 60 件を分母にした値と、技術失敗を除いた値を両方示す。"
                                   "差し替え・選び直しはしない。続ける場合は新しい run と新しい承認で行い、同じ run の上限は上げない（予算の状態は上限の変更を拒否する）")
    est["cap_risk"] = risk
    rec = math.ceil(max(cons or 0, 1.0) * 2 * 2) / 2 if cons else None
    est["stop_cap"] = {"candidate_usd": cap, "rule_v15_style_recommendation": rec, "rule": "保守の見積りの 2 倍を 0.5 ドル単位に切り上げ（最低 1 ドル）。候補（$2.50）と並べて示す",
                       "max_attempts_cap": caps["max_attempts"], "max_output_tokens_total": caps["max_output_tokens"], "per_call_output_cap": caps["per_call_output_cap"], "billing_unknown_stop": SD.MAX_BILLING_UNKNOWN,
                       "status": "提案（未承認）。採否・額は利用者が決める"}
    lstate = real_ledger_state()
    est["approval_conditions_proposal"] = {
        "status": "提案（承認記録ではない。承認記録は作っていない）", "run_id_proposal": "pw-i16-YYYYMMDDa（送信の日付。例: 承認日が 2026-12-22 なら pw-i16-20261222a）",
        "design_path": rel(dp), "design_sha256": dsg["design_sha256"], "model": MODEL_CFG["model"], "reasoning_effort": MODEL_CFG["reasoning_effort"], "response_format": "json_object",
        "caps": {k: caps[k] for k in ("approved_usd", "max_attempts", "max_output_tokens", "per_call_output_cap")}, "max_billing_unknown": SD.MAX_BILLING_UNKNOWN,
        "ledger_baseline_now": lstate, "ledger_baseline_note": "承認の時点で台帳の行数・額・ハッシュを読み直して承認記録に書く（今の値は参考）。台帳の行が増えていれば照合で止まる",
        "approval_fields_required": list(SD.APPROVAL_KEYS16) + ["run_id_prefix"], "enable_steps": ["REAL_ENABLED16 を True にする（コードのハッシュが変わるので設計を作り直し、承認記録の設計のハッシュも新しくする）",
                                                                                                  "承認記録を保存する", "PLAZA_STEP2_REAL_API=<run_id> を設定し、PLAZA_API_DISABLED を解除する（実行の時だけ）"],
        "open_items": PRICING16["unconfirmed"] + ["期待の独立した人による確認（作成者が送信前に確かめる項目は結果書の一覧）", "U10 の最終走査（v16 の終了時）の判定"]}
    est["pricing"] = PRICING16
    res = {"run_id": RUN_ID, "unit": "V16-6_design_estimate", "kind": "estimate（送信 0 回）", "api_calls": 0, "saved_at": now(), "results": est, "sec": round(time.time() - t0, 1),
           "note": "実送信の結果ではない。過去の実送信（v5 の I′、同じモデル・同じ送信形）の台帳を読むだけで使い、台帳は変えない"}
    p, how = save_new(RUN16 / "v6/v6_estimate.json", res)
    progress_mark16("V16-6_design_estimate", "done", [rel(p)], None, command="PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v16_send.py design; ... estimate", add_outputs=True)
    print(json.dumps(est["cost_usd"], ensure_ascii=False), json.dumps(risk, ensure_ascii=False)[:600], json.dumps(est.get("time"), ensure_ascii=False), rel(p), how)


# ==================================================================================== 進捗（同じ進捗ファイルへ。評価側の情報は書かない）
def progress_mark16(unit, status, outputs, res=None, command=None, add_outputs=False):
    import fcntl
    pp = RUN16 / "progress.json"
    if not pp.exists():
        return
    with open(RUN16 / ".progress.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = json.loads(pp.read_text(encoding="utf-8"))
        u = d["units"].setdefault(unit, {"history": []})
        u["status"] = status
        u.setdefault("history", []).append({"at": now(), "status": status})
        crit = (res or {}).get("criteria") or {}
        prev = [o for o in (u.get("outputs") or []) if isinstance(o, dict)] if add_outputs else []
        u.update(updated_at=now(), outputs=prev + [{"path": o} for o in outputs], api_calls=0, error=None, running=None,
                 criteria=({"n": len(crit), "n_ok": sum(1 for v in crit.values() if v), "not_met": [k for k, v in crit.items() if not v]} if crit else u.get("criteria")),
                 all_criteria_met=(res or {}).get("all_criteria_met", u.get("all_criteria_met")),
                 changed_files=["python-backend/analysis/spatial_step2_pw_v16_send.py", "python-backend/plaza_backend/consensus_w16/send16.py"],
                 resume={"position": "完了。作り直す時はコマンドを実行する（出力は上書きせず *.rerunN.json、偽の送信の場面は *.rerunN のディレクトリ）" if status == "done" else "この単位の残りのコマンドから",
                         "command": command})
        tmp = pp.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(pp)
        fcntl.flock(lk, fcntl.LOCK_UN)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fake", "design", "estimate", "real"])
    ap.add_argument("--run-id", default=None, help="real のみ（pw-i16- で始める）")
    ap.add_argument("--approval", default=None, help="real のみ: 承認記録の JSON")
    ap.add_argument("--design", default=None, help="real のみ: 固定した設計（省略時は protocol/send/design16.json）")
    a = ap.parse_args()
    if a.cmd == "fake":
        cmd_fake(a)
    else:
        {"design": cmd_design, "estimate": cmd_estimate, "real": cmd_real}[a.cmd](a)


if __name__ == "__main__":
    main()
