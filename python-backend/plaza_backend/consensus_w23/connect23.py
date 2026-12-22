"""接続確認（pw-connect-v23、開発版・未採用）: 本人役・I′・FH を 1 論理呼び出しずつ、予備実験と同じ本文の作り方・同じ送信処理で送る。

  本人役 X の初発（画像 2 枚） → その発話の I′ の解釈（文脈は空） → X の発話だけを履歴に入れた FH の 1 回目の提案（検証と適用まで）
応答は別の実行 ID・別の保存先に置き、予備実験では使わない（再利用の鍵に実行 ID が入り、保存先も別）。本人役の無発話は形式として正しいが、I′ を呼べないので『3 役割の応答がそろわない』として止める（強制・送り直しをしない）。
"""
import copy
import json
from pathlib import Path

from ..consensus_w13 import roles13 as RL13
from ..consensus_w14 import runner14 as RN
from ..consensus_w15 import iprime15 as IP15
from ..consensus_w20.runner20 import classify_proposal20, persona_output_class20, v_persona20
from ..consensus_w22 import fh22 as FH22
from .runner23 import Runner23

CONNECT23_VERSION = "pw-connect-v23"
METHOD = "CONNECT"


def run_connect23(cfg_of, T, dialogue, person="X"):
    """cfg_of(方式) → runner の設定（予備実験と同じ作り方）。戻り値: 状態（terminated を持つ）。技術失敗・無発話で止める。"""
    rb, rf = Runner23(cfg_of("B"), T), Runner23(cfg_of("FH"), T)
    c = rb.c
    path = Path(c["store"]) / f"{dialogue}_{METHOD}_state.json"
    st = {"version": CONNECT23_VERSION, "dialogue": dialogue, "method": METHOD, "run_condition22": copy.deepcopy(c["run_condition22"]), "steps": {}, "terminated": None}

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
    step("P", r, output_class=oc, output_info=info, text=text, response=r["response"])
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
    prop = c["fh_fn"](base, raw, "P001", "P000", [base])
    step("FH", r, raw=raw, proposal={"class": classify_proposal20(prop, c.get("initial_state_key")), **{k: prop.get(k) for k in ("kind", "valid", "ops", "ops_text", "failure", "detail", "state_key")}})
    return end("connect_completed")


def connect_checks23(st, journal, responses, final, ledger_rows, run_id, model, own_figure_sha, halted):
    """接続確認の合否（事前に固定した項目）。FH の提案の配置としての有効・無効は、送信経路の合否にしない（記録だけ）。戻り値: {項目: bool}, 詳細。"""
    s = st["steps"]
    acc = [r for r in journal if r.get("status") in ("settled", "billing_unknown")]
    res = {f"{r['call_id']}:{r['attempt']}": r for r in journal if r.get("status") == "reserved"}
    mine = [r for r in ledger_rows if r.get("run_id") == run_id]
    led = {r["attempt_id"]: r for r in mine}
    img = next((r["images"] for r in final if r["role"] == "P"), [])
    use = [{"role": r["role"], "attempt": r["attempt"], "prompt_tokens": r.get("prompt_tokens"), "completion_tokens": r.get("completion_tokens"), "reasoning_tokens": r.get("reasoning_tokens"), "cached_tokens": r.get("cached_tokens"), "finish_reason": r.get("finish_reason"), "response_model": r.get("response_model"), "settled_usd": r.get("settled_usd"), "standard_estimate": r.get("cost_estimate_standard"),
            "latency_ms": r.get("latency_ms"), "input_tokens_bound": res[f"{r['call_id']}:{r['attempt']}"]["input_tokens_bound"], "reserved_usd": res[f"{r['call_id']}:{r['attempt']}"]["reserved_usd"]} for r in acc]
    ck = {
        "k1_three_roles_valid": [s.get(r, {}).get("response_ok") for r in ("P", "I", "FH")] == [True] * 3 and st["terminated"]["reason"] == "connect_completed",
        "k2_usage_and_cost_match_ledger": bool(acc) and all(r["status"] == "settled" for r in acc) and set(led) == {f"{r['call_id']}:{r['attempt']}" for r in acc} and all(abs(led[f"{r['call_id']}:{r['attempt']}"]["cost_usd"] - r["settled_usd"]) < 1e-9 for r in acc) and len(responses) == len(acc) == len(res),
        "k3_no_billing_unknown": not any(r["status"] == "billing_unknown" for r in acc), "k4_no_bound_exceeded": not any(r.get("bound_exceeded") for r in acc) and all(u["settled_usd"] is not None and u["settled_usd"] <= u["reserved_usd"] + 1e-12 for u in use),
        "k5_boundary_ok": bool(final) and all(r["scan"]["ok"] for r in final) and not any(r.get("status") == "stopped_before_call" for r in journal), "k6_images": [i.get("sha256") for i in img][:1] == [own_figure_sha] and len(img) == 2 and all(r["n_images"] == 0 for r in final if r["role"] != "P"),
        "k7_model": bool(use) and all(str(u["response_model"] or "").startswith(model) for u in use), "k8_not_halted": halted is None}
    return ck, {"usage": use, "images_P": img, "retries": sum(1 for r in acc if r["attempt"] > 1), "spent_usd": round(sum(r.get("settled_usd") or 0 for r in acc), 10)}


def dump(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, default=str)
