"""接続確認（pw-connect-v24、開発版・未採用）: 本人役・I′・FH を 1 論理呼び出しずつ、予備実験と同じ本文の作り方・同じ送信処理で送る。connect23 は変えない。

  本人役 X の初発（画像 2 枚） → その発話の I′ の解釈（文脈は空） → X の発話だけを履歴に入れた FH の 1 回目の提案（検証と適用まで）
connect23 からの差:
  1. FH の提案の検証・適用の中の例外（技術失敗に変えて返されたものも）を、停止（internal_exception）として保存し、接続確認を不合格にする
  2. 停止・課金不明・境界の違反で送信処理が止めた時も、状態のファイルに終わり方を残す
  3. 状態に残す本人役の応答は公開の欄（発話・明示反応）だけ
  4. 合否に、処理区分（service_tier）・内部例外と停止の記録がないこと・生の応答との対応を足す。さらに、予備実験へ進む前の照合（recheck24）は、合格の旗ではなく、保存したファイルと実台帳から計算し直す
応答は別の実行 ID・別の保存先に置き、予備実験では使わない。本人役の無発話は形式として正しいが、I′ を呼べないので未完了として止める（強制・送り直しをしない）。
"""
import copy
import json
from pathlib import Path

from ..consensus_w13 import roles13 as RL13
from ..consensus_w14 import runner14 as RN
from ..consensus_w15 import iprime15 as IP15
from ..consensus_w20.runner20 import classify_proposal20, persona_output_class20, v_persona20
from ..consensus_w22 import fh22 as FH22
from . import CONNECT24_VERSION
from . import control24 as CT
from . import faults24 as FT
from . import send24 as SD
from .runner24 import Runner24

METHOD = "CONNECT"


def run_connect24(cfg_of, T, dialogue, person="X"):
    """cfg_of(方式) → runner の設定（予備実験と同じ作り方）。戻り値: 状態（terminated を持つ）。技術失敗・無発話・停止で止める。"""
    rb, rf = Runner24(cfg_of("B"), T), Runner24(cfg_of("FH"), T)
    c = rb.c
    path = Path(c["store"]) / f"{dialogue}_{METHOD}_state.json"
    st = {"version": CONNECT24_VERSION, "dialogue": dialogue, "method": METHOD, "run_condition22": copy.deepcopy(c["run_condition22"]), "steps": {}, "terminated": None}
    try:
        return _steps(st, path, rb, rf, T, dialogue, person)
    except RN.StopRun as e:
        st["terminated"] = {"reason": str(e).split(":")[0], "detail": str(e)[:200]}
    except RL13.BoundaryStop as e:
        st["terminated"] = {"reason": "boundary_stop", "detail": str(e)[:200]}
    RN.atomic_write(path, st)
    return st


def _steps(st, path, rb, rf, T, dialogue, person):
    c = rb.c

    def end(reason, **kw):
        st["terminated"] = dict({"reason": reason}, **kw)
        RN.atomic_write(path, st)
        return st

    def step(role, r, **kw):
        st["steps"][role] = dict({"status": r["status"], "attempts": r["attempts"], "call_id": r["call_id"], "final_sha": r["final_sha"], "response_ok": r["status"] != "technical_failure" and r["response"] is not None}, **kw)
        RN.atomic_write(path, st)

    def technical(role, r):
        return end("technical_failure", **{"class": "technical_failure"}, role=role, person=person, failure_kind=(rb.failure_detail(r.get("call_id")) or {}).get("kind"))
    r = T.send("P", RL13.persona_input(person, c["private"][person], rb.public_view(0)), None, rb.meta("P", person, 0, True), self_person=person, validate=lambda x: v_persona20(x, 0))
    if r["status"] == "technical_failure" or r["response"] is None:
        step("P", r)
        return technical("P", r)
    oc, info = persona_output_class20(r["response"], 0)
    text = r["response"].get("utterance") if oc in ("utterance_with_reaction", "utterance_only") else None
    step("P", r, output_class=oc, output_info=info, text=text, response=r["response"], person=person, utterance_id=f"round0-{person}")
    if not text:
        return end("connect_incomplete", why="本人役の初発が無発話（形式は正しい）。I′ を呼べないので 3 役割の応答がそろわない")
    objs = IP15.objects15(rb.shown_state(), c["scopes"], c["scene"].spec)
    ctx, _ = IP15.context15([])
    pay = IP15.build_user_payload15(text, person, "P000", c["vocab15"], ["P000"], ctx, objs)
    IP15.check_payload15(pay)
    r = T.send("I", RL13.iprime_input(text, person, "P000", pay, ["P000"], objs), None, rb.meta("I", person, 0, True), validate=(c.get("validators") or {}).get("I"))
    raw = (r["response"] or {}).get("text")
    parsed, perr = IP15.parse15(raw) if raw is not None else (None, {"kind": "no_response"})
    step("I", r, raw=raw, parse_error=perr, n_evidence=len((parsed or {}).get("evidence") or []) if not perr else None)
    if r["status"] == "technical_failure" or perr:
        st["steps"]["I"]["response_ok"] = False
        return technical("I", r)
    base = c["initial_state"]
    hist = [{"round": "round0", "speaker": person, "text": text}]
    r = T.send("FH", FH22.public_input22(c["scene"], base, hist, rf.fh_public_proposals(), 0, "P000", None), None, rf.meta("FH", None, 0), validate=(c.get("validators") or {}).get("FH"))
    if r["status"] == "technical_failure":
        step("FH", r)
        return technical("FH", r)
    raw = (r["response"] or {}).get("text")
    try:
        prop = c["fh_fn"](base, raw, "P001", "P000", [base])
        conv = FT.converted24(prop)
        cls = classify_proposal20(prop, c.get("initial_state_key")) if conv is None else None
    except RN.StopRun:
        raise
    except Exception as e:  # noqa: BLE001
        step("FH", r, raw=raw)
        raise rf.fault24("fh_validate_apply", e, "round0", "P001", "FH", r.get("call_id")) from e
    if conv is not None:
        step("FH", r, raw=raw)
        raise rf.fault24("fh_validate_apply", conv, "round0", "P001", "FH", r.get("call_id"))
    step("FH", r, raw=raw, proposal={"class": cls, **{k: prop.get(k) for k in ("kind", "valid", "ops", "ops_text", "failure", "detail", "state_key")}})
    return end("connect_completed")


CHECKS24 = {
    "k1_three_roles_valid": "3 役割の全てで、形式の正しい応答が得られた（2 試行目を含む。本人役が無発話なら I′ を呼べないので不合格）", "k2_usage_and_cost_match_ledger": "使用量が全てあり、精算額と台帳の行・保存した応答が 1 対 1 で一致する",
    "k3_no_billing_unknown": "課金不明がない", "k4_no_bound_exceeded": "入力・出力の上界の超過がなく、精算額が予約額以下", "k5_boundary_ok": "送った全ての本文で境界の検査が通った", "k6_images": "本人役の画像が、本人の研究用の図と今の公開配置図の 2 枚で、ほかの役割には画像がない",
    "k7_model": "応答のモデルが指定したモデル", "k8_not_halted": "停止していない", "k9_service_tier": "応答の処理区分が、要求した標準の処理（default）", "k10_no_internal_fault": "内部例外・照合の不一致の記録がない"}


def connect_checks24(st, journal, index, raw, final, ledger_rows, run_id, model, own_figure_sha, halted):
    """接続確認の合否（事前に固定した項目）。FH の提案の配置としての有効・無効は、送信・形式・適用処理の正常性と区別し、合否にしない（記録だけ）。"""
    s = st["steps"]
    acc = [r for r in journal if r.get("status") in ("settled", "billing_unknown")]
    aid = lambda r: f"{r['call_id']}:{r['attempt']}"  # noqa: E731
    res = {aid(r): r for r in journal if r.get("status") == "reserved"}
    led = {r["attempt_id"]: r for r in ledger_rows if r.get("run_id") == run_id}
    img = next((r["images"] for r in final if r["role"] == "P"), [])
    use = [{"role": r["role"], "attempt": r["attempt"], **{k: r.get(k) for k in ("prompt_tokens", "completion_tokens", "reasoning_tokens", "cached_tokens", "finish_reason", "response_model", "service_tier", "settled_usd", "held_usd", "cost_estimate_standard", "latency_ms")},
            "input_tokens_bound": res[aid(r)]["input_tokens_bound"], "reserved_usd": res[aid(r)]["reserved_usd"]} for r in acc]
    ck = {
        "k1_three_roles_valid": [s.get(r, {}).get("response_ok") for r in ("P", "I", "FH")] == [True] * 3 and (st["terminated"] or {}).get("reason") == "connect_completed",
        "k2_usage_and_cost_match_ledger": bool(acc) and all(r["status"] == "settled" for r in acc) and set(led) == {aid(r) for r in acc} and all(abs(led[aid(r)]["cost_usd"] - r["settled_usd"]) < 1e-9 for r in acc) and len(index) == len(raw) == len(acc) == len(res) and {r["attempt_id"] for r in raw} == set(led),
        "k3_no_billing_unknown": not any(r["status"] == "billing_unknown" for r in acc),
        "k4_no_bound_exceeded": not any(r.get("bound_exceeded") for r in acc) and all(u["settled_usd"] is not None and u["settled_usd"] <= u["reserved_usd"] + 1e-12 for u in use),
        "k5_boundary_ok": bool(final) and all(r["scan"]["ok"] for r in final) and not any(r.get("status") == "stopped_before_call" for r in journal), "k6_images": [i.get("sha256") for i in img][:1] == [own_figure_sha] and len(img) == 2 and all(r["n_images"] == 0 for r in final if r["role"] != "P"),
        "k7_model": bool(use) and all(str(u["response_model"] or "").startswith(model) for u in use), "k8_not_halted": halted is None, "k9_service_tier": bool(use) and all(u["service_tier"] == SD.SERVICE_TIER24 for u in use),
        "k10_no_internal_fault": not any(r.get("status") in ("internal_fault", "verification_failed", "reuse_rejected") or r.get("halt") for r in journal)}
    return ck, {"usage": use, "images_P": img, "retries": sum(1 for r in acc if r["attempt"] > 1), "spent_usd": round(sum(r.get("settled_usd") or 0 for r in acc), 10)}


def recheck24(run_dir, run_id, control, approval, ledger_path, checks, scan, mode="real"):
    """予備実験の承認記録を作る前の照合。合格の旗（connect_check.json）を信用せず、保存したファイル・実台帳・承認記録・設計から計算し直す。
    control: 同じ組み立てで作り直した RunControl24（条件・設計・承認・台帳を持つ）。checks: 保存物から計算し直した connect_checks24 の結果。scan: 保存後の境界の走査。戻り値: ({項目: bool}, 詳細)。"""
    d = Path(run_dir)
    J = CT.Journal24(d / "ledgers/journal.jsonl", run_id)
    j = J.rows
    idx, b2 = CT.read_jsonl24(d / "ledgers/responses.jsonl")
    raw, b3 = CT.read_jsonl24(d / CT.RAW_REL24)
    lrows, _ = CT.read_jsonl24(ledger_path)
    known = {f"{r['call_id']}:{r['attempt']}" for r in j if r.get("status") == "reserved"}
    ident = json.loads((d / "identity.json").read_text(encoding="utf-8")) if (d / "identity.json").exists() else {}
    probs = CT.verify24(control, J, d / "ledgers/responses.jsonl", d / CT.RAW_REL24)
    mine = [r for r in lrows if r.get("run_id") == run_id]
    want = "real_llm" if mode == "real" else "mock"
    ck = {
        "r1_run_id_everywhere": bool(j) and {r.get("run_id") for r in j} == {run_id} == {r.get("run_id") for r in raw} == {r.get("run_id") for r in idx} and ident.get("run_id") == run_id == approval.get("run_id"),
        "r2_send_mode": approval.get("mock") is (mode != "real") and bool(mine) and all(r.get("output_origin") == want for r in mine) and (mode != "real" or not any(r.get("fake_usage") for r in mine)),
        "r3_approval_conditions_design_ledger": not probs, "r4_all_attempts_settled": bool(known) and all(any(x.get("status") == "settled" for x in j if f"{x['call_id']}:{x['attempt']}" == k) for k in known) and not (b2 or b3),
        "r5_raw_responses": {r["attempt_id"] for r in raw} == {r["attempt_id"] for r in idx} == known, "r6_no_halt": not (d / "halt.json").exists() and not any(r.get("halt") for r in j),
        "r7_ledger_rows": {r["attempt_id"] for r in mine} == known and len(mine) == len(known) and all(r.get("status") == "ok" and not r.get("billing_unknown") for r in mine), "r8_saved_scan": scan["ok"] is True, "r9_checks_recomputed": bool(checks) and all(checks.values())}
    return ck, {"problems": [p for _, p in probs], "n_attempts": len(known), "spent_usd": round(sum(r.get("cost_usd") or 0 for r in mine), 10)}
