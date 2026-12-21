"""pw-dev-v17 V17-4〜V17-6: I′ v16（指示文は v16 のまま）単独の実LLM抽出診断の送信の経路。偽の送信口・模擬台帳・模擬の承認で確かめた同じコードで実送信する。

  - 凍結した旧スクリプト（analysis の spatial_step2_*）を読み込まない。plaza_backend の consensus_w17（送信・精算・再開の差分）・consensus_w16（指示・分類）・
    consensus_pub.llm_io・llm_client（台帳）・config だけを使う。
  - 送信本文は公開の入力（v16/protocol/diag16_inputs.json）と計画（v17/protocol/diag17_plan.json）だけから作る。評価側の保存先は読まない。
  - 実送信（real）は、入口（cmd_real）と本体（run_real17）が同じ照合（send17.approval_problems17: 承認記録・実行 ID・設計・台帳の承認時点の行と同じ run の正当な追記・
    実効の上限）を行い、本体は入口の照合の結果と自分の結果が一致することを確かめる。送信口（ApprovalGatedChatTransport）は承認記録と PLAZA_STEP2_REAL_API が
    実行 ID と一致し、PLAZA_API_DISABLED が未設定の時だけ作れる。REAL_ENABLED17=True（v16 は False で必ず止めた）
  - 偽の送信（fake）は専用の模擬台帳（runs/<run>/send_fake/<場面>/fake_ledger.jsonl・一時ディレクトリ）だけへ書き、実際の API 台帳・既存の実験結果を変えない。

  コマンド: design（設計の固定）・fake（V17-4: 偽の送信で経路を確かめる。v16 の 27 基準＋実送信の入口からの通しの経路・台帳の帰属・精算と試行の記録の間の中断）・
           estimate（費用・試行・時間の見積り）・approve（承認記録の作成）・real（承認の範囲の実送信）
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
from plaza_backend.consensus_w17 import score17 as SC17  # noqa: E402
from plaza_backend.consensus_w17 import send17 as SD  # noqa: E402

ROOT = HERE.parent.parent
OUT17 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v17"
PROT = OUT17 / "protocol"
PROT16 = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v16/protocol"
RUN_ID = "pw-v17-20261221a"
RUN17 = OUT17 / "runs" / RUN_ID
FAKE_DIR = RUN17 / "send_fake"
FAKE_LEDGER_RUN_ID = "pw-v17-fake-20261221"
MODEL_CFG = {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low"}
PRICES = {"gpt-6.2-sol": {"input": 2.50, "output": 10.0}}        # 予約・精算・停止の判定（保守的: 入力は全て 30 分のキャッシュ書き込みの単価）。v15 と同じ
PRICE_STANDARD = {"input": 2.00, "cached_input": 0.10, "cache_write_30m": 2.50, "cache_write_12h": 5.00, "output": 10.00}
STOP_CAP_CANDIDATE_USD = 2.50
PRICING17 = {
    "version": "i16-conservative-cachewrite-v1（v17 も同じ規則）",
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
    "official_recheck_v17_2026_12_21": {
        "how": "v17 の送信の前に同じ 3 ページを読み直した（公開 URL だけ。研究資料・利用者の情報は送っていない）",
        "pricing_short_context_per_1m": {"input": 2.00, "cached_input": 0.10, "cache_write_30m": 2.50, "cache_write_12h": 5.00, "output": 10.00},
        "long_context": "272,000 入力トークン超（ページにより『以下』『超』の言い方が違う）で入力 $4.00・出力 $15.00。今回の入力長は対象外",
        "regional_processing": "2026-03-05 以降に公開のモデルは 10% 加算（データの所在の処理）。gpt-6.2-sol の公開日の記載なし。既定の送信先では選ばない",
        "model_page": ["Chat Completions は Supported", "Reasoning token support の記載あり", "推論の強さの値の一覧なし（手引きは none を拒否と記載。low の受理は確認できない）",
                       "structured_outputs の記載あり、json_object の記載なし", "最大出力 128,000・文脈 1,050,000"],
        "reasoning_guide": ["推論トークンは出力として課金", "usage の例で output_tokens の内訳に reasoning_tokens（足し直さない）",
                            "max_output_tokens は推論・可視の出力・書式のトークンを合わせた上限。上限に達すると incomplete（可視の出力なしでも費用は掛かる）", "使い始めに 25,000 以上の確保を推奨"],
        "page_last_updated": "3 ページとも更新日の表示なし",
        "conclusion": "単価・規則は v16 の記録と同じ。送信形（reasoning_effort=low・max_completion_tokens・json_object）の受理は公式資料で確定できないので、依頼【6】のとおり承認した計画の最初の 1 件で確かめる（追加の有料の疎通の確認はしない）",
    },
    "chat_completions_cap": "Chat Completions の max_completion_tokens が推論を含む上限であることは、v15 の結果書 §7.5（本体による確認、Chat Completions の作成の API の参照ページ）に基づく。この版の確認では推論の手引きに Chat Completions の記載がなかった",
    "unconfirmed": ["reasoning_effort=low・max_completion_tokens・response_format=json_object が gpt-6.2-sol で受理されるかは公式ページで確認できていない（過去の実送信 pw-r1-20261214a・pw-i3-20261215a で同じ送信形が受理された記録はある）",
                    "gpt-6.2-sol の推論の強さの既定値（今回は low を明示する）",
                    "地域処理の 10% 加算の対象か",
                    "v16 の指示は v5・v15 より長い（7,116 文字）。実入力の比が過去と同じかは送信するまで分からない（予約は上界で行い、上界を超えれば止まる）",
                    "推論を含む出力が 1,200 を超えて打ち切られる割合（過去の実送信の打ち切りの数は見積りに示す）"],
}
RETRY17 = {"max_attempts_per_call": SD.MAX_ATTEMPTS_PER_CALL, "retry_on": ["transport_transient（timeout・接続断・5xx・429・408）", "format_invalid（JSON でない・必須の欄がない・打ち切り finish_reason=length）", "no_response（空の応答）"],
           "no_retry_on": ["内容の不正解・空の根拠・保留・一部の欄の欠け・下位の欄の型の不正（意味の結果として採点する）", "認証・設定の不備（その場で止める）", "送ったか分からない試行（自動で送り直さない）"],
           "stop_on": ["transport_auth_config", f"課金不明の試行が run 全体で {SD.MAX_BILLING_UNKNOWN} 回", "予約の上界を実 usage が超えた（bound_exceeded）", "上限（金額・試行数・出力トークン・台帳の絶対上限）",
                       "再開の照合で説明できない差（reconcile_mismatch）", "承認・許可の欠け"],
           "stops_persist": "停止は stop_state.json と予算の状態に残り、単純な再起動では解除しない",
           "after_attempts": "最大試行の後も失敗した呼び出しは技術失敗（failure_class 付き）として記録し、次の呼び出しへ進む。内容の採点から除き、別に数える"}
CODE_FILES = (Path(__file__), HERE.parent / "plaza_backend/consensus_w17/send17.py", HERE.parent / "plaza_backend/consensus_w17/score17.py", HERE.parent / "plaza_backend/consensus_w16/send16.py",
              HERE.parent / "plaza_backend/consensus_w16/iprime16.py", HERE.parent / "plaza_backend/consensus_w16/score16.py",
              HERE.parent / "plaza_backend/consensus_w15/iprime15.py", HERE.parent / "plaza_backend/consensus_pub/llm_io.py", HERE.parent / "plaza_backend/llm_client.py")


def now():
    return SD.now()


def rel(p):
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:                    # 一時ディレクトリ（偽の確認）はそのまま
        return str(p)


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
    ip, pp = PROT16 / "diag16_inputs.json", PROT / "diag17_plan.json"
    inp, plan = json.loads(ip.read_text(encoding="utf-8")), json.loads(pp.read_text(encoding="utf-8"))
    if plan["files"]["inputs_sha256"] != SD.file_sha(ip):
        raise SystemExit("公開の入力のハッシュが計画と違う（条件の固定後に入力が変わった）")
    return inp, plan, {"inputs_sha256": SD.file_sha(ip), "plan_sha256": SD.file_sha(pp), "inputs_path": rel(ip), "plan_path": rel(pp)}


def build_calls(inp, plan, model_cfg=None):
    return SD.build_calls17(inp, plan, model_cfg or MODEL_CFG, IP16.SYSTEM_PROMPT16, IP16.build_user_payload16, IP16.check_payload16)


def make_design(calls, hashes, approved_usd=STOP_CAP_CANDIDATE_USD, model_cfg=None):
    m = model_cfg or MODEL_CFG
    fields = {"model_cfg": m, "prices_used_per_1m": PRICES, "pricing": PRICING17, "retry": RETRY17, "iprime_version": IP16.IPRIME16_VERSION,
              "system_prompt16_sha256": SD.sha_text(IP16.SYSTEM_PROMPT16), "system_prompt_chars": len(IP16.SYSTEM_PROMPT16), "output_spec": "指示文の中の JSON の形（OUTPUT_SCHEMA は送らない）",
              "response_format": {"type": "json_object"}, "score_version_for_classification": SC17.SCORE17_VERSION, "inputs": hashes,
              "code_sha256": {rel(p): SD.file_sha(p) for p in CODE_FILES}, "caps": SD.caps17(approved_usd, len(calls), m, PRICES)}
    return SD.design17(calls, fields)


def env_fingerprint(ledger_path, transport_name, model_cfg=None):
    return {"model_cfg": model_cfg or MODEL_CFG, "ledger_path": str(Path(ledger_path).resolve()), "transport": transport_name, "python": sys.version.split()[0], "llm_io": IO.LLM_IO_VERSION,
            "send_version": SD.SEND17_VERSION}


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


# ==================================================================================== 実送信（入口と本体が同じ照合をする）
def known_attempts_of(run_dir):
    """この run の予算・試行の記録にある試行 ID（台帳の承認時点より後の行の帰属の照合に使う）。run がまだなければ空。"""
    ids = set()
    if run_dir is None:
        return ids
    bp = Path(run_dir) / "budget.json"
    if bp.exists():
        st = json.loads(bp.read_text(encoding="utf-8"))
        ids |= set(st.get("settled") or {}) | set(st.get("open") or {})
    ids |= {r.get("attempt_id") for r in SD.rows(Path(run_dir) / "journal.jsonl") if r.get("attempt_id")}
    return ids


def approval_check(ap, run_id, dsg, ledger_path, run_dir):
    """入口と本体の共通の照合。戻り値: (問題の一覧, 実効の上限 or None, 台帳の照合の結果)。"""
    known = known_attempts_of(run_dir)
    probs, la = SD.approval_problems17(ap, run_id, dsg, ledger_path, known_attempts=known)
    eff = None
    if not probs:
        eff = SD.effective_caps17(dsg, ap)
        p2, la = SD.approval_problems17(ap, run_id, dsg, ledger_path, known_attempts=known, effective_caps=eff)
        probs += p2
    return probs, (eff if not probs else None), la


def run_real17(run_id, approval_path, run_dir, design_path, http_fn=None, headers_fn=None, ledger_path=None, entry=None, crash=None):
    """実送信の本体。入口とは独立に同じ照合をやり直し、入口の照合の結果（問題なし・実効の上限）と一致する時だけ送信口を作る。"""
    try:
        ap = IO.load_approval(approval_path) if approval_path else None
    except IO.NotApproved:
        ap = None
    dsg = json.loads(Path(design_path).read_text(encoding="utf-8")) if design_path and Path(design_path).exists() else None
    lp = Path(ledger_path) if ledger_path else real_ledger_path()
    probs, eff, la = approval_check(ap, run_id, dsg, lp, run_dir) if dsg else (["fixed design missing"], None, None)
    if not SD.REAL_ENABLED17:
        probs.append("REAL_ENABLED17 is False")
    if entry is None:
        probs.append("entry check result not passed (the body is called only through the entry)")
    elif entry.get("problems") != [] or IO.canon(entry.get("effective_caps")) != IO.canon(eff):
        probs.append("entry and body checks differ (approval or caps changed between entry and body)")
    if probs:
        raise IO.NotApproved("; ".join(probs))
    inp, plan, hashes = load_inputs()
    calls = build_calls(inp, plan)
    if [c["request_sha256"] for c in calls] != [r["request_sha256"] for r in dsg["requests"]]:
        raise IO.NotApproved("送信本文が固定した設計と違う")
    inner = IO.ApprovalGatedChatTransport(approval_path, run_id, dsg["design_sha256"], http_fn=http_fn, headers_fn=headers_fn)
    ledger = LC.Ledger(lp, {"pricing_per_1m": PRICES})
    r = SD.Runner17(run_dir, dict(dsg, run_id_for_ledger=run_id), calls, inner, ledger, env_fingerprint(lp, inner.name), "real_llm", run_id, real=True, caps=eff, crash=crash,
                    approval=ap, ledger_baseline=SD.baseline_of(ap))
    try:
        summ = r.run()
    except SD.LedgerAttributionStop as e:
        summ = {"stopped": r.stop.get(), "ledger_attribution_stop": str(e)[:300], "n_outputs": len(SD.rows(r.op))}
    return r, summ


def cmd_real(a):
    """入口: 承認記録・設計・台帳（承認時点の行＋同じ run の正当な追記）・実効の上限を照合し、問題がなければ本体を呼ぶ。
    試験では a.ledger・a.run_dir・a.http_fn・a.headers_fn・a.crash で模擬台帳・一時の run・偽の HTTP を渡す（実際の CLI では渡さない）。"""
    rid = getattr(a, "run_id", None)
    apath = getattr(a, "approval", None)
    dpath = getattr(a, "design", None) or (PROT / "send" / "design17.json")
    lp = Path(a.ledger) if getattr(a, "ledger", None) else real_ledger_path()
    run_dir = Path(a.run_dir) if getattr(a, "run_dir", None) else (OUT17 / "runs" / rid if rid else None)
    try:
        ap = IO.load_approval(apath) if apath else None
    except IO.NotApproved:
        ap = None
    dsg = json.loads(Path(dpath).read_text(encoding="utf-8")) if Path(dpath).exists() else None
    probs, eff, la = approval_check(ap, rid, dsg, lp, run_dir) if dsg else (["fixed design missing"], None, None)
    if not SD.REAL_ENABLED17:
        probs.append("REAL_ENABLED17 is False")
    test_wiring = getattr(a, "http_fn", None) is not None
    if not test_wiring:
        if os.environ.get("PLAZA_STEP2_REAL_API") != rid:
            probs.append("PLAZA_STEP2_REAL_API is not set to this run_id")
        if os.environ.get("PLAZA_API_DISABLED"):
            probs.append("PLAZA_API_DISABLED is set")
    if run_dir is not None:
        run_dir.mkdir(parents=True, exist_ok=True)
        SD.append_jsonl(run_dir / "entry_checks.jsonl", {"at": now(), "run_id": rid, "problems": probs, "ledger": (la or {}).get("baseline_now"), "n_appended_after_baseline": len((la or {}).get("appended") or []),
                                                          "design_sha256": (dsg or {}).get("design_sha256"), "test_wiring": test_wiring})
    if probs:
        raise SystemExit("承認の照合で止める（入口。送信 0 回）: " + "; ".join(probs))
    return run_real17(rid, apath, run_dir, dpath, http_fn=getattr(a, "http_fn", None), headers_fn=getattr(a, "headers_fn", None), ledger_path=lp,
                      entry={"problems": probs, "effective_caps": eff}, crash=getattr(a, "crash", None))


def cmd_seal(a):
    """run の記録の封（run_seal.json）。実送信が終わって（完走・停止）、それ以上の追記がない時に 1 回だけ。採点はこの封と一致する時だけ行う。"""
    d = Path(a.run_dir) if a.run_dir else OUT17 / "runs" / a.run_id
    seal, how = SD.seal_run(d, {"run_id": a.run_id or d.name, "sealed_by": "spatial_step2_pw_v17_send.py seal"})
    print(how, json.dumps(seal["files_sha256"], ensure_ascii=False)[:400])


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
    inner = SD.FakeChatTransport17(responder16(script))
    r = SD.Runner17(d, dsg, calls, inner, ledger, env_fingerprint(lp, inner.name, model_cfg), origin, dsg["run_id_for_ledger"], crash=crash, caps=caps)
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


# ==================================================================================== v17: 実送信の経路の偽の確認（S8・S11〜S14）
from plaza_backend.consensus_w16 import send16 as SD16  # noqa: E402  v16 の再開の不具合の再現（S13）にだけ使う


class real_env:
    """実行の許可（PLAZA_STEP2_REAL_API）をこのプロセスの中だけで一時に設定し、終わったら戻す。PLAZA_API_DISABLED=1 は変えない（偽の HTTP は実通信しない）。"""

    def __init__(self, run_id):
        self.run_id = run_id

    def __enter__(self):
        self.old = os.environ.get("PLAZA_STEP2_REAL_API")
        os.environ["PLAZA_STEP2_REAL_API"] = self.run_id
        return self

    def __exit__(self, *a):
        if self.old is None:
            os.environ.pop("PLAZA_STEP2_REAL_API", None)
        else:
            os.environ["PLAZA_STEP2_REAL_API"] = self.old
        return False


def fake_http(script=None, on_send=None):
    """Chat Completions の応答の形（辞書）を返す偽の HTTP（通信しない）。script: {(発話, 試行): 種類}。応答は送信本文（公開の入力）だけから作る。"""
    seen, sent = {}, []

    def f(url, headers, payload, timeout):
        if any(k.lower() == ("authori" + "zation") for k in headers):
            raise AssertionError("fake http must not receive credentials")
        u = _payload_of(payload)["utterance"]
        k = seen[u] = seen.get(u, 0) + 1
        sent.append(SD.sha_obj(payload))
        if on_send:
            on_send(len(sent), u, k)
        kind = (script or {}).get((u, k)) or "structured"
        if kind == "http_5xx":
            raise LC.APIError("http_error", "HTTP 503: simulated", status=503)
        if kind == "auth":
            raise LC.APIError("http_error", "HTTP 401: simulated", status=401)
        if kind == "kill_mid_send":
            raise SD.SimKill("simulated kill in flight (no response)")
        text = IP16.mock_output([hold_item(u)]) if kind in ("structured", "usage_none") else IP16.mock_output([])
        usage = None if kind == "usage_none" else {"prompt_tokens": IO.estimate_input_tokens(payload), "completion_tokens": max(1, len(text) // 2),
                                                    "completion_tokens_details": {"reasoning_tokens": 0}, "prompt_tokens_details": {"cached_tokens": 0}, "fake": True}
        return {"id": f"fakehttp-{len(sent)}", "model": payload["model"], "choices": [{"message": {"content": text}, "finish_reason": "stop"}], "usage": usage}
    f.sent = sent
    return f


def no_key_headers():
    return {"Content-Type": "application/json"}


def mock_shared_ledger(path, n=3):
    """承認の時点の台帳の代わり（別の run の行が n 行）。実際の API 台帳ではない。"""
    with open(path, "w", encoding="utf-8") as f:
        for i in range(n):
            f.write(json.dumps({"ts": f"t{i}", "run_id": f"other-run-{i}", "attempt_id": f"other{i}", "status": "ok", "cost_usd": 0.25 * (i + 1), "prompt_tokens": 1, "completion_tokens": 1}) + "\n")
    return path


def approval_for(dsg, run_id, ledger_path, n_rows=None):
    st = SD.prefix_state(ledger_path, n_rows if n_rows is not None else len([ln for ln in SD.ledger_lines(ledger_path) if ln.strip()]))
    c = dsg["caps"]
    return {"approved_usd": c["approved_usd"], "approved_by": "test", "approved_at": "test", "quote": "test", "run_id": run_id, "run_id_prefix": SD.REAL_RUN_PREFIX,
            "design_sha256": dsg["design_sha256"], "model": dsg["model_cfg"]["model"], "ledger_at_approval_usd": st["usd"], "ledger_rows_at_approval": st["rows"],
            "ledger_sha256_at_approval": st["sha256"], "max_attempts": c["max_attempts"], "max_output_tokens_total": c["max_output_tokens"], "per_call_output_cap": c["per_call_output_cap"],
            "max_billing_unknown": SD.MAX_BILLING_UNKNOWN}


def real_setup(td, calls, hashes, rid, n_rows=3):
    td = Path(td)
    led = mock_shared_ledger(td / "mock_shared_ledger.jsonl", n_rows)
    dsg = make_design(calls, hashes)
    dpath = td / "design17.json"
    dpath.write_text(json.dumps(dsg, ensure_ascii=False), encoding="utf-8")
    ap = approval_for(dsg, rid, led)
    apath = td / "approval.json"
    apath.write_text(json.dumps(ap, ensure_ascii=False), encoding="utf-8")
    return led, dsg, dpath, ap, apath, td / "run"


def ns_real(rid, apath, dpath, led, run_dir, http, crash=None):
    return argparse.Namespace(run_id=rid, approval=str(apath) if apath else None, design=str(dpath), ledger=str(led), run_dir=str(run_dir), http_fn=http, headers_fn=no_key_headers, crash=crash)


def try_real(ns):
    """cmd_real を呼び、止まり方を返す（入口の停止＝SystemExit、本体の停止＝NotApproved、中断＝SimKill）。"""
    try:
        r, summ = cmd_real(ns)
        return {"stopped_at": None, "summary": {"stopped": (summ.get("stopped") or {}).get("reason") if summ.get("stopped") else None, "n_outputs": summ.get("n_outputs"),
                                                 "resume": summ.get("resume"), "ledger_attribution_stop": summ.get("ledger_attribution_stop")}}
    except SystemExit as e:
        return {"stopped_at": "entry", "detail": str(e)[:300]}
    except IO.NotApproved as e:
        return {"stopped_at": "body_or_transport", "detail": str(e)[:300]}
    except SD.SimKill as e:
        return {"stopped_at": "sim_kill", "detail": str(e)[:200]}


def appended_rows(led, n_base):
    return [json.loads(ln) for ln in SD.ledger_lines(led)[n_base:] if ln.strip()]


def s8_approval(calls, hashes, crit):
    gate = {}
    never = lambda *a_, **k_: (_ for _ in ()).throw(AssertionError("must not be called"))  # noqa: E731
    with tempfile.TemporaryDirectory() as td:
        rid = SD.REAL_RUN_PREFIX + "20261221test"
        led, dsg_fixed, dpath, good, apath0, _ = real_setup(td, calls, hashes, rid)
        td = Path(td)
        cases = {"correct_approval": (good, rid), "no_approval": (None, rid), "wrong_run_id": (good, SD.REAL_RUN_PREFIX + "20261221other"), "wrong_prefix": (dict(good, run_id="pw-v17-x"), "pw-v17-x"),
                 "wrong_design_hash": (dict(good, design_sha256="0" * 64), rid), "model_mismatch": (dict(good, model="gpt-other"), rid),
                 "ledger_usd_mismatch": (dict(good, ledger_at_approval_usd=good["ledger_at_approval_usd"] + 0.5), rid), "ledger_rows_mismatch": (dict(good, ledger_rows_at_approval=good["ledger_rows_at_approval"] + 3), rid),
                 "ledger_sha_mismatch": (dict(good, ledger_sha256_at_approval="0" * 64), rid),
                 "cap_usd_mismatch": (dict(good, approved_usd=3.0), rid), "cap_attempts_mismatch": (dict(good, max_attempts=60), rid),
                 "cap_output_mismatch": (dict(good, max_output_tokens_total=100000), rid), "billing_unknown_mismatch": (dict(good, max_billing_unknown=5), rid)}
        for nm, (ap_, rid_) in cases.items():
            apath = td / f"ap_{nm}.json"
            if ap_ is not None:
                apath.write_text(json.dumps(ap_, ensure_ascii=False), encoding="utf-8")
            ent = try_real(ns_real(rid_, apath if ap_ is not None else None, dpath, led, td / f"run_{nm}", never))
            try:
                run_real17(rid_, apath if ap_ is not None else None, td / f"runb_{nm}", dpath, http_fn=never, headers_fn=never, ledger_path=led, entry={"problems": [], "effective_caps": None})
                body = {"stopped": False}
            except IO.NotApproved as e:
                body = {"stopped": "body_or_transport", "detail": str(e)[:300]}
            probs, eff, la = approval_check(ap_, rid_, dsg_fixed, led, td / f"run_{nm}")
            gate[nm] = {"entry": ent, "body": body, "problems": probs}
        # 正しい承認: 入口と本体の照合は通るが、PLAZA_STEP2_REAL_API が未設定（または別の ID）の間は送信口が作れない
        old = os.environ.pop("PLAZA_STEP2_REAL_API", None)
        try:
            gate["correct_approval_without_run_permission"] = try_real(ns_real(rid, apath0, dpath, led, td / "run_noenv", never))
            with real_env(rid):
                os.environ["PLAZA_API_DISABLED"] = "1"
                try:
                    r_, _ = run_real17(rid, apath0, td / "run_default_http", dpath, http_fn=None, headers_fn=never, ledger_path=led,
                                       entry={"problems": [], "effective_caps": SD.effective_caps17(dsg_fixed, good)})
                    gate["default_http_with_api_disabled"] = {"stopped": False}
                except IO.NotApproved as e:
                    gate["default_http_with_api_disabled"] = {"stopped": "transport", "detail": str(e)[:200]}
        finally:
            if old is not None:
                os.environ["PLAZA_STEP2_REAL_API"] = old
        caps_eff = SD.effective_caps17(dsg_fixed, good)
        minmerged = dict(caps_eff, max_attempts=min(caps_eff["max_attempts"], 60))
        gate["effective_caps_equal_design"] = {"problems_exact": SD.approval_problems17(good, rid, dsg_fixed, led, effective_caps=caps_eff)[0],
                                               "problems_min_merged": SD.approval_problems17(good, rid, dsg_fixed, led, effective_caps=minmerged)[0]}
        tampered = dict(dsg_fixed, caps=dict(dsg_fixed["caps"], approved_usd=9.0))
        gate["design_file_tampered"] = SD.approval_problems17(dict(good), rid, tampered, led)[0]
    bad = [k for k in cases if k != "correct_approval"]
    crit["S8: 承認なし・実行 ID 違い・接頭辞違い・設計のハッシュ違い・モデル・台帳の起点（額・行数・ハッシュ）・上限（額・試行・出力・課金不明）の不一致で、入口（cmd_real）と本体（run_real17）の両方が送信口を作る前に止まり、正しい承認では照合の問題なし"] = \
        all(gate[k]["entry"]["stopped_at"] == "entry" and gate[k]["body"]["stopped"] == "body_or_transport" and gate[k]["problems"] for k in bad) and gate["correct_approval"]["problems"] == []
    crit["S8: 正しい承認でも、実行の許可（PLAZA_STEP2_REAL_API が実行 ID と一致）がない間と、PLAZA_API_DISABLED=1 で既定の送信口を使う時は、送信口が作れず送信 0 回（偽の HTTP も呼ばれない）"] = \
        gate["correct_approval_without_run_permission"]["stopped_at"] == "body_or_transport" and "PLAZA_STEP2_REAL_API" in gate["correct_approval_without_run_permission"]["detail"] \
        and gate["default_http_with_api_disabled"].get("stopped") == "transport" and gate["correct_approval"]["entry"]["stopped_at"] == "body_or_transport"
    crit["S8: 実際に使う上限は設計の上限そのもの（＋承認時の台帳の額からの絶対上限）で、最小値で混ぜた上限・書き換えた設計のファイルは照合で拒否する"] = gate["effective_caps_equal_design"]["problems_exact"] == [] \
        and bool(gate["effective_caps_equal_design"]["problems_min_merged"]) and bool(gate["design_file_tampered"])
    return gate


def s11_real_path(calls, hashes, U, keys, crit):
    """承認の照合 → 最初の実行 → 中断（精算の保存の後・試行の記録の前）→ 再開 → 課金不明 2 回で停止 → 再起動（送信 0 回）→ 封。"""
    rid = SD.REAL_RUN_PREFIX + "20261221s11"
    out = {}
    with tempfile.TemporaryDirectory() as td, real_env(rid):
        led, dsg, dpath, ap, apath, run_dir = real_setup(td, calls, hashes, rid)
        script = {(U[keys[12]], 1): "http_5xx", (U[keys[20]], 1): "http_5xx"}
        http = fake_http(script)
        crash_ck = keys[5]
        out["first"] = try_real(ns_real(rid, apath, dpath, led, run_dir, http, crash={("after_settle_before_journal", crash_ck, 1)}))
        n1 = len(http.sent)
        out["second"] = try_real(ns_real(rid, apath, dpath, led, run_dir, http))
        n2 = len(http.sent) - n1
        out["third"] = try_real(ns_real(rid, apath, dpath, led, run_dir, http))
        n3 = len(http.sent) - n1 - n2
        seal, how = SD.seal_run(run_dir, {"run_id": rid})
        sends = Counter(http.sent)
        sha_of = {c["call_key"]: c["request_sha256"] for c in calls}
        app = appended_rows(led, ap["ledger_rows_at_approval"])
        rows_ = SD.rows(Path(run_dir) / "outputs.jsonl")
        st = json.loads((Path(run_dir) / "stop_state.json").read_text(encoding="utf-8"))
        bud = json.loads((Path(run_dir) / "budget.json").read_text(encoding="utf-8"))
        la = SD.ledger_attribution(led, SD.baseline_of(ap), rid, known_attempts_of(run_dir))
        j = SD.rows(Path(run_dir) / "journal.jsonl")
        rec = [r for r in SD.rows(Path(run_dir) / "reconcile.jsonl") if r.get("event") == "recover_settle_from_budget"]
        ent = SD.rows(Path(run_dir) / "entry_checks.jsonl")
        out.update(sent={"first": n1, "second": n2, "third": n3}, sends_of_crash_call=sends.get(sha_of[crash_ck], 0), sends_of_5xx_call=sends.get(sha_of[keys[12]], 0),
                   max_sends_per_request=max(sends.values()), appended_rows=len(app), appended_run_ids=sorted({r.get("run_id") for r in app}), stop=st.get("reason"),
                   n_output_rows=len(rows_), unique_output_rows=len({r["call_key"] for r in rows_}), budget_attempts=bud["attempts"], ledger_attribution_ok=la["ok"],
                   settled_events_per_attempt_max=max(Counter(x["attempt_id"] for x in j if x.get("event") == "settled").values()), recovered=rec, entry_checks=len(ent),
                   entry_problems=[e["problems"] for e in ent], seal=how, not_executed=[k for k in keys if k not in {r["call_key"] for r in rows_}][:3])
    crit["S11: 実送信と同じ入口（cmd_real → run_real17 → ApprovalGatedChatTransport）に偽の HTTP・模擬台帳・模擬の承認を繋ぎ、承認の照合 → 最初の実行 → 中断 → 再開 → 停止 → 再起動 → 封を通す（実台帳・実 API を使わない）"] = \
        out["first"]["stopped_at"] == "sim_kill" and out["second"]["stopped_at"] is None and out["second"]["summary"]["stopped"] == "billing_unknown_limit" \
        and out["third"]["stopped_at"] is None and out["sent"]["third"] == 0 and out["seal"] == "new" and all(p == [] for p in out["entry_problems"])
    crit["S11: 再開をまたいで、中断した呼び出しは送り直さず（送信 1 回）、技術失敗の再試行は 1 回まで（送信 2 回）、試行 ID ごとの精算は 1 回、台帳の追記は全てこの run の行で予算の試行と同じ数、課金不明 2 回の停止は再起動で解除しない"] = \
        out["sends_of_crash_call"] == 1 and out["sends_of_5xx_call"] == 2 and out["max_sends_per_request"] <= 2 and out["settled_events_per_attempt_max"] == 1 \
        and out["appended_run_ids"] == [rid] and out["appended_rows"] == out["budget_attempts"] and out["ledger_attribution_ok"] and out["stop"] == "billing_unknown_limit" \
        and out["n_output_rows"] == out["unique_output_rows"] and bool(out["recovered"])
    return out


def s12_ledger_attribution(calls, hashes, U, keys, crit):
    """台帳の承認時点までの行の照合と、同じ run の正当な追記だけを許す帰属の照合。説明できない追記・変更・重複・欠けで送信の前に止まる。"""
    rid = SD.REAL_RUN_PREFIX + "20261221s12"
    res = {}

    def start(td, http):
        led, dsg, dpath, ap, apath, run_dir = real_setup(td, calls, hashes, rid)
        r0 = try_real(ns_real(rid, apath, dpath, led, run_dir, http, crash={("after_reserve", keys[3], 1)}))
        return led, dsg, dpath, ap, apath, run_dir, r0

    def lines_of(led):
        return [ln for ln in SD.ledger_lines(led) if ln.strip()]

    edits = {
        "unexplained_append_other_run": lambda led, ap: open(led, "ab").write((json.dumps({"ts": "x", "run_id": "other-run-x", "attempt_id": "ox", "status": "ok", "cost_usd": 0.01}) + "\n").encode()),
        "baseline_row_changed": lambda led, ap: Path(led).write_bytes(b"".join([lines_of(led)[0], lines_of(led)[1].replace(b'"cost_usd": 0.5', b'"cost_usd": 0.6')] + lines_of(led)[2:])),
        "duplicate_own_row": lambda led, ap: open(led, "ab").write(lines_of(led)[-1]),
        "baseline_row_missing": lambda led, ap: Path(led).write_bytes(b"".join(lines_of(led)[1:])),
        "own_row_unknown_attempt": lambda led, ap: open(led, "ab").write((json.dumps({"ts": "x", "run_id": rid, "attempt_id": "zzzzzzzz", "status": "ok", "cost_usd": 0.01}) + "\n").encode()),
    }
    for nm, fn in edits.items():
        with tempfile.TemporaryDirectory() as td, real_env(rid):
            http = fake_http()
            led, dsg, dpath, ap, apath, run_dir, r0 = start(td, http)
            n0 = len(http.sent)
            fn(led, ap)
            ent = try_real(ns_real(rid, apath, dpath, led, run_dir, http))
            try:
                run_real17(rid, apath, run_dir, dpath, http_fn=http, headers_fn=no_key_headers, ledger_path=led, entry={"problems": [], "effective_caps": SD.effective_caps17(dsg, ap)})
                body = {"stopped": False}
            except IO.NotApproved as e:
                body = {"stopped": "body", "detail": str(e)[:200]}
            # 照合を通らない台帳で、Runner の送信の前の照合も止める（入口・本体を経ない場合の最後の防御）
            r_ = SD.Runner17(run_dir, dict(dsg, run_id_for_ledger=rid), calls, SD.FakeChatTransport17(responder16({})), LC.Ledger(led, {"pricing_per_1m": PRICES}),
                             env_fingerprint(led, "openai-chat-gated"), "real_llm", rid, real=True, caps=SD.effective_caps17(dsg, ap), approval=ap, ledger_baseline=SD.baseline_of(ap))
            try:
                r_.run()
                guard = {"stopped": False}
            except (SD.LedgerAttributionStop, SD.ReconcileStop) as e:
                guard = {"stopped": type(e).__name__, "detail": str(e)[:200]}
            stp = json.loads((Path(run_dir) / "stop_state.json").read_text(encoding="utf-8")) if (Path(run_dir) / "stop_state.json").exists() else {}
            res[nm] = {"first": r0["stopped_at"], "entry": ent, "body": body, "runner_guard": guard, "stop_state": stp.get("reason"), "sent_after_edit": len(http.sent) - n0 + len(r_.tr.sent)}
    # 実行の途中で別の run の行が台帳に追記された（送信の前ごとの照合で止まる）
    with tempfile.TemporaryDirectory() as td, real_env(rid):
        holder = {}

        def on_send(n, u, k):
            if n == 4:
                with open(holder["led"], "a", encoding="utf-8") as f:
                    f.write(json.dumps({"ts": "x", "run_id": "other-run-mid", "attempt_id": "omid", "status": "ok", "cost_usd": 0.02}) + "\n")
        http = fake_http(on_send=on_send)
        led, dsg, dpath, ap, apath, run_dir = real_setup(td, calls, hashes, rid)
        holder["led"] = led
        r1 = try_real(ns_real(rid, apath, dpath, led, run_dir, http))
        n1 = len(http.sent)
        r2 = try_real(ns_real(rid, apath, dpath, led, run_dir, http))
        stp = json.loads((Path(run_dir) / "stop_state.json").read_text(encoding="utf-8"))
        res["mid_run_external_append"] = {"first": r1, "sent_first": n1, "restart": r2, "sent_restart": len(http.sent) - n1, "stop_state": stp.get("reason")}
    crit["S12: 台帳の承認時点までの行（行数・額・ハッシュ）の変更・欠け、別の run の行の追記、同じ試行の重複行、この run の試行に帰属しない行で、入口・本体・送信の前の照合のどれでも止まり、送信 0 回"] = \
        all(v["entry"]["stopped_at"] == "entry" and v["body"]["stopped"] == "body" and v["runner_guard"]["stopped"] and v["sent_after_edit"] == 0 for k, v in res.items() if k in edits)
    m = res["mid_run_external_append"]
    crit["S12: 実行の途中に別の run の行が追記されたら、次の送信の前に止め（停止を保存）、再起動でも送らない。この run の正当な追記だけの再開は止めない（S11）"] = \
        m["sent_first"] == 4 and m["stop_state"] == "ledger_attribution_mismatch" and m["sent_restart"] == 0 and m["restart"]["stopped_at"] == "entry"
    return res


def s13_settle_journal(calls, dsg, U, keys, crit):
    """精算の保存（budget.json）と試行の記録（journal の settled）の間の中断。v17 は予算の精算の記録から復元し、送り直さない。v16 の再開で同じ状態を再開すると 2 回目を送る（再現）。"""
    C = {}
    C["ok_path"] = crash_scenario("S13_ok_after_settle_before_journal", calls, dsg, U, keys, keys[4], "after_settle_before_journal")
    C["transport_error_path"] = crash_scenario("S13_5xx_after_settle_before_journal", calls, dsg, U, keys, keys[6], "after_settle_before_journal", script={(U[keys[6]], 1): "http_5xx"}, script_restart={})
    C["auth_path"] = crash_scenario("S13_auth_after_settle_before_journal", calls, dsg, U, keys, keys[2], "after_settle_before_journal", script={(U[keys[2]], 1): "auth"}, script_restart={})
    # v16 の再開（Runner16）で同じ中断から再開した場合（不具合の再現。模擬台帳だけ）
    d = scenario_dir("S13_v16_resume_repro")
    _, r1, in1, lg1, s1 = run_fake("S13_v16_resume_repro", calls, dsg, {}, crash={("after_settle_before_journal", keys[4], 1)}, d=d)
    lp = d / "fake_ledger.jsonl"
    ledger = LC.Ledger(lp, {"pricing_per_1m": PRICES})
    inner = SD.FakeChatTransport17(responder16({}))
    r16 = SD16.Runner16(d, dsg, calls, inner, ledger, env_fingerprint(lp, inner.name), "fake_transport", dsg["run_id_for_ledger"], caps=dsg["caps"])
    s16 = r16.run(stop_after=3)
    sha4 = next(c["request_sha256"] for c in calls if c["call_key"] == keys[4])
    C["v16_resume_repro"] = {"dir": rel(d), "first_killed": s1.get("killed"), "sends_of_call_total": sum(1 for x in in1.sent + inner.sent if SD.sha_obj(x) == sha4),
                             "attempts_of_call": len((final_of(r16, keys[4]) or {}).get("attempts") or [])}
    ok, er, au = C["ok_path"], C["transport_error_path"], C["auth_path"]
    common = all(c["max_sends_per_request"] <= 2 and c["attempt_ids_unique"] and c["settled_events_per_attempt_max"] == 1 and c["third"]["sent"] == 0 and c["reconcile"]["explained"]
                 for c in (ok, er, au))
    crit["S13: 精算の保存と試行の記録の間の中断から、応答ありは保存した応答で出力を作り送り直さず（送信 1 回）、通信の失敗は予定の再試行 1 回だけ（送信 2 回）、認証の失敗は停止を復元する。二重の精算・上限の戻りなし"] = \
        common and ok["first"]["killed"] and ok["sends_of_call"] == 1 and ok["row_class"] == "held" and ok["budget_attempts"] == ok["ledger_rows"] == ok["total_sends"] \
        and er["sends_of_call"] == 2 and len(er["final_attempts"] or []) == 2 and au["sends_of_call"] == 1 and au["second"]["stopped"] == "transport_auth_config" and au["third"]["stopped"] == "transport_auth_config"
    crit["S13: 同じ中断を v16 の再開（Runner16）で再開すると、保存した応答のある呼び出しに 2 回目を送る（v16 の不具合の再現。v17 で解消）"] = C["v16_resume_repro"]["sends_of_call_total"] == 2
    return C


def s14_entry_body(calls, hashes, U, keys, crit):
    """入口と本体の承認の照合・実効の上限の一致。本体だけの呼び出し・入口の後の承認の変更・認証の失敗（実送信の経路）で止まる。"""
    rid = SD.REAL_RUN_PREFIX + "20261221s14"
    res = {}
    with tempfile.TemporaryDirectory() as td, real_env(rid):
        led, dsg, dpath, ap, apath, run_dir = real_setup(td, calls, hashes, rid)
        http = fake_http()
        eff = SD.effective_caps17(dsg, ap)
        for nm, entry in (("body_without_entry", None), ("entry_caps_differ", {"problems": [], "effective_caps": dict(eff, approved_usd=9.0)}), ("entry_reported_problems", {"problems": ["x"], "effective_caps": eff})):
            try:
                run_real17(rid, apath, run_dir, dpath, http_fn=http, headers_fn=no_key_headers, ledger_path=led, entry=entry)
                res[nm] = {"stopped": False}
            except IO.NotApproved as e:
                res[nm] = {"stopped": "body", "detail": str(e)[:200]}
        Path(td, "approval_changed.json").write_text(json.dumps(dict(ap, approved_usd=3.0), ensure_ascii=False), encoding="utf-8")
        try:
            run_real17(rid, Path(td, "approval_changed.json"), run_dir, dpath, http_fn=http, headers_fn=no_key_headers, ledger_path=led, entry={"problems": [], "effective_caps": eff})
            res["approval_changed_after_entry"] = {"stopped": False}
        except IO.NotApproved as e:
            res["approval_changed_after_entry"] = {"stopped": "body", "detail": str(e)[:200]}
        res["sent_so_far"] = len(http.sent)
    with tempfile.TemporaryDirectory() as td, real_env(rid):
        led, dsg, dpath, ap, apath, run_dir = real_setup(td, calls, hashes, rid)
        http = fake_http({(U[keys[1]], 1): "auth"})
        a1 = try_real(ns_real(rid, apath, dpath, led, run_dir, http))
        n1 = len(http.sent)
        a2 = try_real(ns_real(rid, apath, dpath, led, run_dir, http))
        res["auth_on_real_path"] = {"first": a1, "sent": n1, "restart": a2, "restart_sent": len(http.sent) - n1}
    crit["S14: 本体は入口の照合の結果（問題なし・実効の上限）と自分の照合が一致する時だけ送信口を作る（本体だけの呼び出し・上限の食い違い・入口の後の承認の変更で止まり、送信 0 回）"] = \
        all(res[k]["stopped"] == "body" for k in ("body_without_entry", "entry_caps_differ", "entry_reported_problems", "approval_changed_after_entry")) and res["sent_so_far"] == 0
    au = res["auth_on_real_path"]
    crit["S14: 実送信の経路で認証の失敗（401）は再試行せずに止め、再起動しても送らない"] = au["first"]["summary"]["stopped"] == "transport_auth_config" and au["sent"] == 2 \
        and au["restart"]["summary"]["stopped"] == "transport_auth_config" and au["restart_sent"] == 0
    return res


def cmd_fake(a, dsg=None, out_rel="v4/v4_send_fake.json", unit="V17-4_send", only_s1=False):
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
    bad_tokens = ["evaluator" + "_only", "diag16_" + "expected", "diag17_" + "expected", "EXP" + "15-", "EXP" + "16-", "EXP" + "17-", "spatial_step2_pw_v16_" + "diag", "spatial_step2_pw_v17_" + "diag", "read" + "ings"]
    req_text = json.dumps([c["request"] for c in calls], ensure_ascii=False)
    crit["送信本文は公開の入力だけから作る（このスクリプトは評価側の保存先・期待を参照せず、本文に期待の識別子・評価側の欄がない）"] = \
        not any(t in src for t in bad_tokens) and not any(t in req_text for t in ("EXP" + "15-", "EXP" + "16-", "read" + "ings", "should_change", "should_keep", "\"gold\"", "expect_id", "must_change"))
    imports = sorted({(n.module or "") for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom)} | {al.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Import) for al in n.names})
    crit["凍結した旧スクリプト（analysis の spatial_step2_*）を読み込まない（plaza_backend の consensus_w17・consensus_w16・llm_io・llm_client・config だけ）"] = \
        not any(m.startswith("spatial_step2") for m in imports) and {m for m in imports if m.startswith("plaza_backend")} <= {"plaza_backend", "plaza_backend.consensus_pub", "plaza_backend.consensus_w16", "plaza_backend.consensus_w17"}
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
        res = {"run_id": RUN_ID, "unit": unit, "kind": "send_path_fake_final_bodies（固定した設計の本文で偽の送信。実送信 0 回）", "api_calls": 0, "saved_at": now(), "send_version": SD.SEND17_VERSION,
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
    # --- 8 実送信の承認の照合（REAL_ENABLED17=True。照合の問題・実行の許可の欠けで送信口を作る前に止まる・外部と通信しない）
    out["S8_approval"] = s8_approval(calls, hashes, crit)
    # --- 11〜14 実送信の入口からの通しの経路（偽の HTTP・模擬台帳・模擬の承認）・台帳の帰属・精算と試行の記録の間の中断・入口と本体の一致
    out["S11_real_path_end_to_end"] = s11_real_path(calls, hashes, U, keys, crit)
    out["S12_ledger_attribution"] = s12_ledger_attribution(calls, hashes, U, keys, crit)
    out["S13_settle_journal_crash"] = s13_settle_journal(calls, dsg, U, keys, crit)
    out["S14_entry_body"] = s14_entry_body(calls, hashes, U, keys, crit)
    # --- 10 実送信の本体と同じ Runner を台帳の絶対上限つき（real=True）で、偽の送信口・一時の模擬台帳で通す（送信口は作らない）
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        led = td / "fake_shared_ledger.jsonl"
        led.write_text(json.dumps({"ts": "t", "run_id": "other", "status": "ok", "cost_usd": 0.5}) + "\n", encoding="utf-8")
        lg = LC.Ledger(led, {"pricing_per_1m": PRICES})
        ap10 = {"ledger_at_approval_usd": 0.5, "approved_usd": dsg["caps"]["approved_usd"]}
        eff = dict(SD.effective_caps17(dsg, ap10), absolute_cap_usd=0.5 + 0.2)
        inner = SD.FakeChatTransport17(responder16({}))
        r10 = SD.Runner17(td / "run", dict(dsg, run_id_for_ledger=SD.REAL_RUN_PREFIX + "fake-wiring"), calls, inner, lg, env_fingerprint(led, inner.name), "fake_transport",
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
    res = {"run_id": RUN_ID, "unit": unit, "kind": "send_path_fake（偽の送信口・模擬台帳。実送信 0 回）", "api_calls": 0, "saved_at": now(), "send_version": SD.SEND17_VERSION,
           "design_sha256_in_memory": dsg["design_sha256"], "code_sha256": dsg["code_sha256"], "results": out, "criteria": crit, "all_criteria_met": all(crit.values()), "sec": round(time.time() - t0, 1),
           "note": "偽の送信口の応答は送信本文（公開の入力）だけから作った模擬で、実LLM の出力・採点の対象ではない。usage も模擬（fake=true）。設計はこの実行の中で作ったもの（固定は design コマンド）"}
    p, how = save_new(RUN17 / out_rel, res)
    if RUN17 == OUT17 / "runs" / RUN_ID:
        progress_mark17(unit, "done", [rel(p)], res, command="PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v17_send.py fake")
    for k, v in crit.items():
        print(("OK  " if v else "NG  ") + k)
    print(rel(p), how)
    return res, p


# ==================================================================================== 設計の固定（V17-4）
def cmd_design(a):
    inp, plan, hashes = load_inputs()
    calls = build_calls(inp, plan)
    dsg = make_design(calls, hashes)
    dp = PROT / "send" / "design17.json"
    if dp.exists():
        old = json.loads(dp.read_text(encoding="utf-8"))
        if old["design_sha256"] != dsg["design_sha256"]:
            raise SystemExit("固定した設計（design17.json）と今の設計が違う。条件の固定ファイルは上書きしない（版を分けること）")
        how = "same"
    else:
        dp.parent.mkdir(parents=True, exist_ok=True)
        dp.write_text(json.dumps(dsg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        how = "new"
    (dp.parent / "design17.sha256").write_text(f"{dsg['design_sha256']}  design_sha256 of design17.json\n{SD.file_sha(dp)}  design17.json\n", encoding="utf-8")
    res = cmd_fake(a, dsg=dsg, only_s1=True, unit="V17-4_send")
    res["criteria"]["固定した設計の送信本文（60 件の request_sha256）で偽の送信をやり直し、本文が設計と一致する"] = \
        [r["request_sha256"] for r in dsg["requests"]] == [c["request_sha256"] for c in calls] and res["results"]["requests"]["design_sha256"] == dsg["design_sha256"]
    res["all_criteria_met"] = all(res["criteria"].values())
    p, how2 = save_new(RUN17 / "v4/v4_fake_final_bodies.json", res)
    progress_mark17("V17-4_send", "running", [rel(dp), rel(dp.parent / "design17.sha256"), rel(p)], res,
                    command="PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v17_send.py fake")
    for k, v in res["criteria"].items():
        print(("OK  " if v else "NG  ") + k)
    print(rel(dp), how, dsg["design_sha256"], rel(p), how2)


# ==================================================================================== 見積り（V17-5）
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
    dp = PROT / "send" / "design17.json"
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
    est["approval_conditions"] = {
        "basis": "依頼【6】の条件付き承認（v17/protocol/request_pw_v17_2026-12-21.md）と決定記録 #pw-i17-approval。承認記録は approve コマンドで作る",
        "design_path": rel(dp), "design_sha256": dsg["design_sha256"], "model": MODEL_CFG["model"], "reasoning_effort": MODEL_CFG["reasoning_effort"], "response_format": "json_object",
        "caps": {k: caps[k] for k in ("approved_usd", "max_attempts", "max_output_tokens", "per_call_output_cap")}, "max_billing_unknown": SD.MAX_BILLING_UNKNOWN,
        "within_request_6": {"approved_usd": caps["approved_usd"] == 2.5, "max_attempts": caps["max_attempts"] == 120, "max_output_tokens_total": caps["max_output_tokens"] == 144000,
                             "per_call_output_cap": caps["per_call_output_cap"] == 1200, "max_billing_unknown": SD.MAX_BILLING_UNKNOWN == 2, "retry_per_call": SD.MAX_ATTEMPTS_PER_CALL == 2},
        "ledger_baseline_now": lstate, "ledger_baseline_note": "承認記録の作成の時に台帳の行数・額・ハッシュを読み直して書き、実行の直前に入口で照合する",
        "open_items": PRICING17["unconfirmed"]}
    est["pricing"] = PRICING17
    res = {"run_id": RUN_ID, "unit": "V17-5_fix", "kind": "estimate（送信 0 回）", "api_calls": 0, "saved_at": now(), "results": est, "sec": round(time.time() - t0, 1),
           "note": "実送信の結果ではない。過去の実送信（v5 の I′、同じモデル・同じ送信形）の台帳を読むだけで使い、台帳は変えない"}
    p, how = save_new(RUN17 / "v5/v5_estimate.json", res)
    progress_mark17("V17-5_fix", "running", [rel(p)], None, command="PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v17_send.py estimate", add_outputs=True)
    print(json.dumps(est["cost_usd"], ensure_ascii=False), json.dumps(risk, ensure_ascii=False)[:600], json.dumps(est.get("time"), ensure_ascii=False), rel(p), how)


# ==================================================================================== 承認記録（V17-5）
REQUEST_COPY = PROT / "request_pw_v17_2026-12-21.md"
DECISIONS = ROOT / "doc/research/spatial_consensus/decisions_and_open_questions.md"


def request_6_quote():
    t = REQUEST_COPY.read_text(encoding="utf-8")
    i = t.index("私は、今回のI′単独の実LLM抽出診断について")
    j = t.index("今回の追加費用の停止上限2.50米ドル", i) + len("今回の追加費用の停止上限2.50米ドル")
    return t[i:j]


def run_id_unique(rid):
    """台帳・既存の run のディレクトリ・承認記録に同じ ID がないか。"""
    rp = real_ledger_path()
    in_ledger = any(json.loads(ln).get("run_id") == rid for ln in open(rp, encoding="utf-8") if ln.strip()) if rp and rp.exists() else False
    dirs = [str(p.relative_to(ROOT)) for p in (ROOT / "doc/research/spatial_consensus/step2_v2").rglob(rid) if p.is_dir()]
    return {"in_ledger": in_ledger, "dirs": dirs, "unique": not in_ledger and not dirs}


def cmd_approve(a):
    """依頼【6】の写しと決定記録の条件付き承認を根拠に、最終設計（design17.json）に対応する実行用の承認記録を一度だけ作る。台帳の起点はこの時点で読み直す。"""
    rid = a.run_id
    if not rid or not rid.startswith(SD.REAL_RUN_PREFIX):
        raise SystemExit("--run-id は pw-i16- で始める")
    dp = PROT / "send" / "design17.json"
    dsg = json.loads(dp.read_text(encoding="utf-8"))
    inp, plan, hashes = load_inputs()
    calls = build_calls(inp, plan)
    if dsg["design_sha256"] != make_design(calls, hashes)["design_sha256"]:
        raise SystemExit("固定した設計と今の本文・コードが違う（承認記録は固定した最終設計に対して作る）")
    dec = DECISIONS.read_text(encoding="utf-8")
    if "pw-i17-approval" not in dec:
        raise SystemExit("決定記録に #pw-i17-approval がない")
    uniq = run_id_unique(rid)
    rp = real_ledger_path()
    nrows = len([ln for ln in SD.ledger_lines(rp) if ln.strip()])
    st = SD.prefix_state(rp, nrows)
    c = dsg["caps"]
    ap = {"approval_version": "pw-i17-approval-record-v1", "run_id": rid, "run_id_prefix": SD.REAL_RUN_PREFIX, "run_id_unique_check": uniq,
          "approved_usd": c["approved_usd"], "approved_by": "利用者（チャットでの依頼 pw-dev-v17【6】の条件付き承認）", "approved_at": "2026-12-21",
          "quote": request_6_quote(), "basis": {"request_copy": rel(REQUEST_COPY), "request_copy_sha256": SD.file_sha(REQUEST_COPY),
                                                 "decision_record": rel(DECISIONS) + "#pw-i17-approval", "condition": "【1】〜【5】の実送信に必要な条件が成立した時だけ有効（入口・本体の照合と事前の基準の合格で確かめる）"},
          "design_path": rel(dp), "design_sha256": dsg["design_sha256"], "model": dsg["model_cfg"]["model"], "reasoning_effort": dsg["model_cfg"]["reasoning_effort"],
          "response_format": "json_object", "per_call_output_cap": c["per_call_output_cap"], "max_attempts": c["max_attempts"], "max_output_tokens_total": c["max_output_tokens"],
          "max_billing_unknown": SD.MAX_BILLING_UNKNOWN, "retry_rule": "技術失敗のみ、各発話につき 1 回まで再試行（呼び出しあたり最大 2 試行）。送ったか分からない試行は自動で送り直さない",
          "ledger_at_approval_usd": st["usd"], "ledger_rows_at_approval": st["rows"], "ledger_sha256_at_approval": st["sha256"], "ledger_path": rel(rp),
          "not_allowed": ["上限を超えて完走させること", "発話の選び直し", "過去の承認枠の流用", "別モデル等への無断変更", "追加の有料の疎通の確認"],
          "first_call_check": "公式資料で送信形の受理を確定できないので、計画の最初の 1 件の結果で確かめる。設定の問題（認証・設定の停止）が出たら止める",
          "created_at": now()}
    out = PROT / "approval" / f"approval_{rid}.json"
    if out.exists():
        old = json.loads(out.read_text(encoding="utf-8"))
        same = {k: v for k, v in old.items() if k != "created_at"} == {k: v for k, v in ap.items() if k != "created_at"}
        print("exists", "same" if same else "DIFFERENT（上書きしない。台帳か設計が変わった）", rel(out))
        return
    if not uniq["unique"]:
        raise SystemExit(f"実行 ID が一意でない: {uniq}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(ap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out.parent / f"approval_{rid}.sha256").write_text(f"{SD.file_sha(out)}  approval_{rid}.json\n", encoding="utf-8")
    progress_mark17("V17-5_fix", "running", [rel(out)], None, command=f"PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v17_send.py approve --run-id {rid}", add_outputs=True)
    print("written", rel(out), json.dumps({k: ap[k] for k in ("run_id", "design_sha256", "ledger_rows_at_approval", "ledger_at_approval_usd")}, ensure_ascii=False))


# ==================================================================================== 進捗（同じ進捗ファイルへ。評価側の情報は書かない）
def progress_mark17(unit, status, outputs, res=None, command=None, add_outputs=False):
    import fcntl
    pp = RUN17 / "progress.json"
    if not pp.exists():
        return
    with open(RUN17 / ".progress.lock", "w") as lk:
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
                 changed_files=["python-backend/analysis/spatial_step2_pw_v17_send.py", "python-backend/plaza_backend/consensus_w17/send17.py"],
                 resume={"position": "完了。作り直す時はコマンドを実行する（出力は上書きせず *.rerunN.json、偽の送信の場面は *.rerunN のディレクトリ）" if status == "done" else "この単位の残りのコマンドから",
                         "command": command})
        tmp = pp.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(pp)
        fcntl.flock(lk, fcntl.LOCK_UN)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fake", "design", "estimate", "approve", "real", "seal"])
    ap.add_argument("--run-id", default=None, help="real のみ（pw-i16- で始める）")
    ap.add_argument("--approval", default=None, help="real のみ: 承認記録の JSON")
    ap.add_argument("--design", default=None, help="real のみ: 固定した設計（省略時は protocol/send/design17.json）")
    ap.add_argument("--run-dir", default=None, help="seal のみ")
    a = ap.parse_args()
    if a.cmd == "fake":
        cmd_fake(a)
    else:
        {"design": cmd_design, "estimate": cmd_estimate, "approve": cmd_approve, "real": cmd_real, "seal": cmd_seal}[a.cmd](a)


if __name__ == "__main__":
    main()
