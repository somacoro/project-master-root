"""pw-dev-v5（2026-12-15。開発版・未採用）: 実LLMの発話解釈（I′ 新版）が、人物別記録・選好更新・共有配置の選択・対話終了へどう伝わるかの検証。

  python analysis/spatial_step2_pw_v5.py local      # §2 v4 の反例と v5 の修正後の確認・回帰（無料）
  python analysis/spatial_step2_pw_v5.py mech       # §3 重要度・十分性・許容条件の機構確認（L字型・通常形の既存 340 候補。無料）
  python analysis/spatial_step2_pw_v5.py freeze     # §4 I′ 診断の事前固定（公開入力・正解・期待状態・採点規則・送信計画。送信前・採点前）
  python analysis/spatial_step2_pw_v5.py estimate   # 実際の送信本文から入力長の上界と費用
  python analysis/spatial_step2_pw_v5.py checks     # 偽通信で、履歴つき入力の生成から送信直前の本文・検証・監査・記録・台帳・停止・再開までを確認（無料）
  python analysis/spatial_step2_pw_v5.py approve --run-id pw-i3-20261215a    # 委任に基づく承認記録（台帳の起点・停止枠・上限）
  python analysis/spatial_step2_pw_v5.py real --run-id pw-i3-20261215a [--resume]
  python analysis/spatial_step2_pw_v5.py score --run-id pw-i3-20261215a      # §5 抽出の採点と下流（記録・重み・選択・公開希望・終了判定）の比較

v4 以前のコード・保存結果は読み込むだけで変えない。実LLMの用途は公開発話からの証拠抽出（I′）だけで、本人役・配置案の生成・評価役は実行しない。
"""
import argparse
import copy
import hashlib
import json
import os
import random
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
REAL_MODE = sys.argv[1:2] == ["real"] and os.environ.get("PLAZA_STEP2_REAL_API", "").startswith("pw-i3-")
_ORIG_DISABLED = os.environ.get("PLAZA_API_DISABLED")
if not REAL_MODE:
    os.environ.setdefault("PLAZA_API_DISABLED", "1")     # real 以外は実通信を止める（real は承認記録と実行許可が無いと送信口を作れない）

import spatial_step2_pw as PW  # noqa: E402
import spatial_step2_pw_v3 as V3  # noqa: E402
import spatial_step2_pw_v4 as V4  # noqa: E402  （v4 の関数・保存結果は読み込むだけ。v4 の保存先には書かない）
from plaza_backend.consensus_pub import llm_io as IO  # noqa: E402
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w3 import pipeline3 as P3  # noqa: E402
from plaza_backend.consensus_w4 import iprime2 as I2  # noqa: E402
from plaza_backend.consensus_w4 import pipeline4 as P4  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w4.eventlog import EventLog, EventLogError  # noqa: E402
from plaza_backend.consensus_w4.records4 import RecordStore4  # noqa: E402
from plaza_backend.consensus_w5 import PW5_VERSION  # noqa: E402
from plaza_backend.consensus_w5 import ingest as ING  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w5 import pipeline5 as P5  # noqa: E402
from plaza_backend.consensus_w5 import reactions5 as RX5  # noqa: E402
from plaza_backend.consensus_w5 import select5 as S5  # noqa: E402
from plaza_backend.consensus_w5.eventlog5 import EventLog5  # noqa: E402
from plaza_backend.consensus_w5.records5 import RecordStore5  # noqa: E402

if REAL_MODE and _ORIG_DISABLED is None:
    os.environ.pop("PLAZA_API_DISABLED", None)   # 凍結した旧スクリプトは読み込み時に既定値1を入れるので、real のときだけ元（未設定）に戻す

RUN_ID = "pw-v5-20261215a"
OUT = PW.OUT / "v5"
RUN = OUT / "runs" / RUN_ID
SUP, EVD, AUD = RUN / "support", RUN / "evaluator_only", RUN / "audit"
PROTO = OUT / "protocol"
DIAG = OUT / "iprime3"
D_PROTO, D_EVAL, D_RUNS, D_CHECKS = DIAG / "protocol", DIAG / "evaluator_only", DIAG / "runs", DIAG / "checks"
MODES = ("A", "B", "E")
ITEMS4 = ("lawn_area", "event_area", "seats", "rest_seats")
FEATS = ITEMS4 + ("bench_count",)


def jdump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=B._default), encoding="utf-8")


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def file_sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha_obj(o):
    return hashlib.sha256(B.canonical(o).encode("utf-8")).hexdigest()


def rel(p):
    return str(Path(p).resolve().relative_to(HERE.parent.parent))


def r4(d):
    return {k: round(v, 4) for k, v in sorted((d or {}).items())}


# ==================================================================================== 公開の文脈（場面・提示済みの案・台本の発話。v3・v4 で固定したものを再利用）
_CTX = {}
CAND_CACHE = {}


def contexts():
    """LS1: L字型・通常形、基準 P001（v3 の保存）。LS2: 同じ場面で P002（v4 の芝生優先の条件で B が選んだ案）まで進んだ状態。SK1: 境南、基準 P001。
    どれも、台本の発話は規則抽出器で確定したもの（v3・v4 の保存結果と同じ解釈）。"""
    if _CTX:
        return _CTX
    envs = V3.env_table()
    spec, utts, p1, settings, _ = V4.cond_inputs("LS_normal", "U1_lawn_first", envs)
    r0 = [u for u in utts if u["round"] == "round0"]
    rec = P5.run_support5(R4.build_support_input4(spec, utts, p1, (), settings), cand_cache=CAND_CACHE)
    r1 = rec["rounds"][1]
    p2 = {"proposal_id": "P002", "state": r1["state_after"], "ops": r1["chosen"]["ops"], "base_proposal_id": "P001"}
    saved = load(V4.SUP / "priority" / "priority36_table.json")
    _CTX["LS1"] = {"key": "LS1", "label": "L字型・通常形、基準 P001", "spec": spec, "settings": settings, "persons": ["PA", "PB"], "proposals": p1, "prior": r0, "base": "P001", "round": "round1",
                   "cand_ref": {"n": r1["candidates"]["n"], "set_hash": r1["candidates"]["set_hash"]}}
    _CTX["LS2"] = {"key": "LS2", "label": "L字型・通常形、基準 P002（P001 の次。v4 の芝生優先の条件で選ばれた案）", "spec": spec, "settings": settings, "persons": ["PA", "PB"],
                   "proposals": p1 + [p2], "prior": utts, "base": "P002", "round": "round2", "p2_chosen": r1["chosen"]["cand_id"], "p2_features": r1["features_after"]}
    spec_s, utts_s, p1s, settings_s, _ = V4.cond_inputs("SK_normal", "U0_none", envs)
    _CTX["SK1"] = {"key": "SK1", "label": "境南（近似）・通常形、基準 P001", "spec": spec_s, "settings": settings_s, "persons": ["G3", "G4"], "proposals": p1s,
                   "prior": [u for u in utts_s if u["round"] == "round0"], "base": "P001", "round": "round1"}
    for c in _CTX.values():
        prior_rec = P5.run_support5(R4.build_support_input4(c["spec"], c["prior"], c["proposals"], (), c["settings"]), cand_cache=CAND_CACHE, select=False)
        c["log_prior"] = prior_rec["event_log"]
        c["cx"] = ING.public_context(c["spec"], c["settings"], c["proposals"])
    _CTX["_saved_v4"] = saved
    return _CTX


CH_KEYS = ("active_wish_keys", "held_wish_keys", "comparisons", "sufficiency", "op_goals", "reactions", "situational", "pending_persistence", "emphasis", "floor", "tolerance", "concessions")


def _replay_store(ctx, log_json):
    st = RecordStore5(ctx["persons"], ctx["settings"].get("store"))
    for row in EventLog5.from_json(log_json).rows:
        st.apply_event(row)
    return st


def run_case(ctxkey, speaker, text, evidence=None, pre=(), fail=None, select=True, source="iprime_mock", uid="T1", store_settings=None, base=None):
    """同じ事前状態（文脈の確定イベント＋同じ巡の事前発話 pre を規則で確定）に、対象の発話の解釈（evidence＝I′ の出力の形）を適用する。
    evidence=None かつ fail=None なら規則抽出器で確定する。fail は技術失敗の分類（解釈なしとして確定）。戻り値: 結果の要約（outcome）と詳細。"""
    ctx = contexts()[ctxkey]
    cx = ctx["cx"]
    settings = copy.deepcopy(ctx["settings"])
    if store_settings:
        settings["store"] = dict(settings.get("store") or {}, **store_settings)
    log = EventLog5.from_json(ctx["log_prior"])
    utts = [dict(u) for u in ctx["prior"]]
    for i, (p, t) in enumerate(pre):
        u = {"utterance_id": f"{uid}-pre{i + 1}", "person": p, "text": t, "base_proposal_id": ctx["base"]}
        log.confirm5(u, cx["X"].extract(t, p, u["utterance_id"], ctx["base"]), "rules", cx["X"].version, RecordStore5.version)
        utts.append(dict(u, round=ctx["round"]))
    tgt = {"utterance_id": uid, "person": speaker, "text": text, "base_proposal_id": base or ctx["base"]}
    payload = ING.build_payload(cx, ctx["persons"], tgt, utts)
    st0 = _replay_store(dict(ctx, settings=settings), log.to_json())
    before = {"n_clar": len(st0.p[speaker].lists["clarification"]), "n_unsup": len(st0.p[speaker].lists["unsupported"])}
    result = None
    if fail is not None:
        ING.fail_utterance(log, tgt, fail, source=source)
    elif evidence is None:
        log.confirm5(tgt, cx["X"].extract(text, speaker, uid, tgt["base_proposal_id"]), "rules", cx["X"].version, RecordStore5.version)
    else:
        result = ING.interpret_output(cx, tgt, evidence, source)
        ING.confirm(log, tgt, result, source)
    utts.append(dict(tgt, round=ctx["round"]))
    rec = P5.run_support5(R4.build_support_input4(ctx["spec"], utts, ctx["proposals"], (), dict(settings, on_missing_events="error"), None, log.to_json()),
                          cand_cache=CAND_CACHE, select=select)
    last = rec["rounds"][-1]
    store = _replay_store(dict(ctx, settings=settings), rec["event_log"])
    return {"outcome": outcome(ctx, rec, store, speaker, uid, before), "payload": payload, "validation": None if result is None else result["validation"],
            "events": [r["event"] for r in EventLog5.from_json(rec["event_log"]).events_for(uid)], "round": last, "event_log": rec["event_log"], "settings_check": rec["settings_check"]}


def _goal_key(g):
    q = g.get("quantity") or {}
    sc = (g.get("target") or {}).get("scope") or {}
    s = sc.get("label") or "+".join(sc.get("region_ids") or []) or "site"
    d = g.get("direction")
    if q.get("mode") == "total":       # 合計の指定では向きは判定に使わない（台数は一致。席・人は以上、減らす向きなら以下、維持なら一致）
        d = "=" if (q.get("unit") == "台" or d == "maintain") else "<=" if d == "-" else ">="
    return f"{(g.get('target') or {}).get('item')}@{s}:{g.get('goal_type', 'direction')}:{d}" + (f":{q.get('mode')}{q.get('value')}{q.get('unit')}" if q else "")


def _norm_key(k):
    import re as _re
    return _re.sub(r"near:.*$", "near:*", _re.sub(r"unresolved:.*$", "unresolved:*", k))


def outcome(ctx, rec, store, speaker, uid, before=None):
    """対象の発話を適用した後の、比較に使う要約。now＝その巡の次案の選択に使われる情報、next＝新しい証拠を足さない次の巡で有効な情報。"""
    last = rec["rounds"][-1]
    base = last["base"]
    nxt = f"P{int(base[1:]) + 1:03d}"
    other = [p for p in ctx["persons"] if p != speaker]
    ch = [c for c in last["record_changes"] if c["utterance_id"] == uid]
    eff_now, eff_next = store.effective(speaker, base), store.effective(speaker, nxt)
    og = store.op_goals_active(base)
    sig = store._sig(speaker)
    o = {"changed": sorted({k for c in ch for k in c["changed"]}), "ch": sorted({k for c in ch for k in c["changed"]} & set(CH_KEYS)), "classes": [c["class"] for c in ch], "others_changed": sorted({p for c in ch for p in c["others_changed"]}),
         "wishes": sorted(_norm_key(k) for k in eff_now["used_in_selection"]["active_wishes"]), "held": sorted(_norm_key(k) for k in sig["held_wish_keys"]),
         "wB_now": r4(eff_now["used_in_selection"]["weights"]["B"]), "wE_now": r4(eff_now["used_in_selection"]["weights"]["E"]), "wA_now": r4(eff_now["used_in_selection"]["weights"]["A"]),
         "wB_next": r4(eff_next["used_in_selection"]["weights"]["B"]), "wE_next": r4(eff_next["used_in_selection"]["weights"]["E"]),
         "cmp": sig["comparisons"], "situ_now": len(eff_now["used_in_selection"]["situational_applied"]), "situ_next": len(eff_next["used_in_selection"]["situational_applied"]),
         "suff_now": eff_now["used_in_selection"]["sufficiency"], "suff_next": eff_next["used_in_selection"]["sufficiency"],
         "goals_now": sorted(_goal_key(g) for g in og if g["person"] == speaker and g["usable"]), "goals_held": sorted(_goal_key(g) for g in og if g["person"] == speaker and not g["usable"]),
         "goals_next": eff_next["used_in_selection"]["op_goals_usable"],
         "tol": sig["tolerance"], "conc": sig["concessions"], "floor": sig["floor"], "emph": sig["emphasis"], "pendp": sig["pending_persistence"],
         "n_goals_held": sum(1 for g in og if g["person"] == speaker and not g["usable"]), "held_types": sorted(g.get("goal_type", "direction") for g in og if g["person"] == speaker and not g["usable"]),
         "restore": [[g.get("restore_aspect"), g.get("reference_proposal_id"), bool(g.get("shape_usable"))] for g in og if g["person"] == speaker and g.get("goal_type") == "restore"],
         "n_clar": len(store.p[speaker].lists["clarification"]), "n_unsup": len(store.p[speaker].lists["unsupported"]),
         "d_clar": len(store.p[speaker].lists["clarification"]) - (before or {}).get("n_clar", 0), "d_unsup": len(store.p[speaker].lists["unsupported"]) - (before or {}).get("n_unsup", 0),
         "flags": (rec["event_log_summary"]["statuses"].get(uid), last["termination_basis"]["basis"][speaker].get("unresolved_flags")),
         "status": (rec["event_log"]["utterances"][uid].get("interpretation") or {}).get("status"),
         "reaction": last["termination_basis"]["statuses"][speaker], "reaction_target": sorted({(e.get("target") or {}).get("proposal_id") or "unresolved" for e in
                                                                                               [r["event"] for r in EventLog5.from_json(rec["event_log"]).events_for(uid)]
                                                                                               if e["kind"] in ("acceptance", "plan_reaction")}),
         "terminate": last["termination_basis"]["terminate"], "other_reaction": {p: last["termination_basis"]["statuses"][p] for p in other}}
    if last.get("selection"):
        o["chosen"] = {m: last["selection"][m]["chosen"] for m in MODES}
        o["chosen_features"] = {m: {k: last["applied_by_mode"][m]["features_after"][k] for k in FEATS} for m in MODES}
        o["cands"] = {"n": last["candidates"]["n"], "set_hash": last["candidates"]["set_hash"]}
        o["op_unmet"] = {m: last["selection"][m]["op_unmet_chosen"] for m in MODES}
    return o


def ev3(type_, span, **kw):
    d = {"type": type_, "span": span}
    d.update(kw)
    return d


def sc3(type_="none", labels=(), logic=None, text=None):
    return {"type": type_, "labels": list(labels), "logic": logic, "text": text}


CUR, PREV, UNK = {"reference": "current", "label": None}, {"reference": "previous", "label": None}, {"reference": "unknown", "label": None}


def named(label):
    return {"reference": "named", "label": label}


def cmp3(pref, over, form="explicit"):
    return {"preferred": pref, "over": over, "form": form}


def qty(v, unit, mode):
    return {"value": v, "unit": unit, "mode": mode}


# ==================================================================================== §2 v4 の反例と v5 の修正後の確認
def _v4_events(ctxkey, speaker, text, evidence_v2, uid="T1"):
    """v4 の経路（iprime2 の検証と変換）で同じ出力を読んだ結果（修正前の挙動の記録。v4 のコードは変えていない）。"""
    ctx = contexts()[ctxkey]
    cx = ctx["cx"]
    vocab2 = I2.public_vocabulary(cx["scene"], cx["ev"].rv.scopes)
    u = {"utterance_id": uid, "person": speaker, "text": text, "base_proposal_id": ctx["base"]}
    r = I2.interpret(evidence_v2, u, cx["X"], vocab2, source_label="pw-iprime-v2-spec-draft(mock)")
    return r


def _v4_run(ctxkey, speaker, text, evidence_v2, pre=(), uid="T1", select=True):
    """v4 の経路（iprime2 → eventlog v1 → records4 → pipeline4 の反応と終了）で実行した結果。"""
    ctx = contexts()[ctxkey]
    cx = ctx["cx"]
    log = EventLog.from_json(ctx["log_prior_v4"])
    utts = [dict(u) for u in ctx["prior"]]
    for i, (p, t) in enumerate(pre):
        u = {"utterance_id": f"{uid}-pre{i + 1}", "person": p, "text": t, "base_proposal_id": ctx["base"]}
        log.confirm(u, cx["X"].extract(t, p, u["utterance_id"], ctx["base"]), "rules", cx["X"].version, RecordStore4.version)
        utts.append(dict(u, round=ctx["round"]))
    u = {"utterance_id": uid, "person": speaker, "text": text, "base_proposal_id": ctx["base"]}
    r = _v4_events(ctxkey, speaker, text, evidence_v2, uid)
    log.confirm(u, r["events"], "iprime_mock", I2.IPRIME2_VERSION, RecordStore4.version)
    utts.append(dict(u, round=ctx["round"]))
    settings = dict(ctx["settings"], on_missing_events="error")
    if not select:
        settings["max_proposals"] = len(ctx["proposals"])       # v4 には選択を省く口がないので、最大案数で止める（終了判定は先に行われる）
    rec = P4.run_support4(R4.build_support_input4(ctx["spec"], utts, ctx["proposals"], (), settings, None, log.to_json()))
    last = rec["rounds"][-1]
    return {"validation_ok": r["validation"]["ok"], "rejected": [x["errors"] for x in r["validation"]["rejected"]],
            "events": [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "scope": ((e.get("target") or {}).get("scope") or {}).get("kind") or "site",
                        "direction": e.get("direction"), "usable": e.get("usable"), "quantity": {k: (e.get("quantity") or {}).get(k) for k in ("value", "unit", "mode")} if e.get("quantity") else None,
                        "proposal_id": (e.get("target") or {}).get("proposal_id")} for e in r["events"]],
            "reactions": last["reactions_to_base"], "all_accept": last["all_explicit_accept_of_base"], "terminated": rec["terminated"],
            "chosen": {m: v["chosen"] for m, v in (last.get("selection") or {}).items()},
            "chosen_features": {m: {k: v["features_after"][k] for k in FEATS} for m, v in (last.get("applied_by_mode") or {}).items()}}


def _brief5(res):
    o = res["outcome"]
    return {"validation_ok": None if res["validation"] is None else res["validation"]["ok"],
            "rejected": [] if res["validation"] is None else [x["errors"] for x in res["validation"]["rejected"]],
            "events": [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "scope": ((e.get("target") or {}).get("scope") or {}).get("kind") or "site",
                        "scope_label": ((e.get("target") or {}).get("scope") or {}).get("label"), "direction": e.get("direction"), "usable": e.get("usable"),
                        "quantity": {k: (e.get("quantity") or {}).get(k) for k in ("value", "unit", "mode")} if e.get("quantity") else None,
                        "proposal_id": (e.get("target") or {}).get("proposal_id"), "unresolved": e.get("unresolved_parts"), "reaction": e.get("reaction"),
                        "needs_clarification": e.get("needs_clarification")} for e in res["events"]],
            "status": o["status"], "reaction": o["reaction"], "terminate": o["terminate"], "goals_now": o["goals_now"], "goals_held": o["goals_held"],
            "wishes": o["wishes"], "held": o["held"], "wB_now": o["wB_now"], "wB_next": o["wB_next"], "suff_now": o["suff_now"], "changed": o["changed"],
            "chosen": o.get("chosen"), "chosen_features": o.get("chosen_features")}


ACC = "この案でよいです"        # もう一人の反応を固定する時の発話（規則抽出器が受容と読む）


def local():
    """v4 の反例（修正前）と v5 の結果（修正後）。発話は開発例（v4 の評価草案・R1 の発話・今回の開発用の例）。新規の評価発話は使わない。"""
    t0 = time.time()
    C = contexts()
    for c in ("LS1", "LS2", "SK1"):
        C[c]["log_prior_v4"] = P4.run_support4(R4.build_support_input4(C[c]["spec"], C[c]["prior"], C[c]["proposals"], (), dict(C[c]["settings"], max_proposals=len(C[c]["proposals"]))))["event_log"]
    out = {"version": PW5_VERSION, "note": "修正前＝v4 の経路（iprime2・records4・pipeline4）に同じ出力を通した結果。修正後＝v5 の経路。出力はモック（研究者が書いた I′ の出力の形）で、実LLMの出力ではない",
           "cases": {}}

    def both(name, ctxkey, speaker, text, ev_v2, ev_v3, pre=(), select=True, issue=""):
        before = _v4_run(ctxkey, speaker, text, {"evidence": ev_v2}, pre, select=select)
        after = _brief5(run_case(ctxkey, speaker, text, {"evidence": ev_v3}, pre, select=select))
        out["cases"][name] = {"issue": issue, "context": ctxkey, "speaker": speaker, "utterance": text, "pre": list(pre), "mock_output_v2": ev_v2, "mock_output_v3": ev_v3, "before_v4": before, "after_v5": after}
        return before, after

    # ---- ① 数量・対象・向き
    t = "ベンチを2台減らしてほしい"
    both("Q1_reduce_as_add", "LS2", "PB", t, [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction="-", quantity=qty(2, "台", "delta"), persistence="this_turn")],
         [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction="-", quantity=qty(2, "台", "delta"), persistence="this_turn")],
         issue="数量つきの削減要求。v4 は向きを + に固定していた")
    t = "ベンチは合計2台にしてほしい"
    both("Q2_total", "LS2", "PB", t, [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction=None, quantity=qty(2, "台", "total"), persistence="this_turn")],
         [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction=None, quantity=qty(2, "台", "total"), persistence="this_turn")], issue="合計の指定（現在3台 → 2台）。追加・削減と区別する")
    t = "ベンチは今の3台のままにしてほしい"
    both("Q3_maintain_current", "LS2", "PB", t, [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction="maintain", quantity=qty(3, "台", "total"), persistence="this_turn")],
         [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction="maintain", quantity=qty(3, "台", "total"), persistence="this_turn")], issue="現在値の維持（公開の現在値 3 台と一致）")
    t = "ベンチは今の5台のままにしてほしい"
    both("Q4_maintain_mismatch", "LS2", "PB", t, [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction="maintain", quantity=qty(5, "台", "total"), persistence="this_turn")],
         [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction="maintain", quantity=qty(5, "台", "total"), persistence="this_turn")],
         issue="述べた現在値が公開の値（3台）と違う。v4 は合計5台への増設として実行していた")
    t = "ベンチ2を東側に動かしてほしい"
    both("Q5_object_id_as_quantity", "LS2", "PB", t, [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction="+", quantity=qty(2, "台", "delta"), persistence="this_turn")],
         [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction="+", quantity=qty(2, "台", "delta"), persistence="this_turn")],
         issue="物体の番号を数量と取り違えた出力。v4 の検証は『2』が発話にあるだけで通していた")
    both("Q5b_object_id_kept", "LS2", "PB", t, [ev3("op_request", t, item="seats", object_text="ベンチ", direction=None, scope=sc3("label", ["東"], None, "東側"), persistence="this_turn")],
         [ev3("op_request", t, item="seats", object_text="ベンチ", object_id_text="ベンチ2", direction=None, scope=sc3("label", ["東"], None, "東側"), persistence="this_turn")],
         issue="個別の物体を指した依頼の正しい出力。v5 は番号を保持して確認待ちにする（台数の増減にしない）")
    t = "P002の案より、もう少しベンチを増やしてほしい"
    both("Q6_number_substring", "LS2", "PB", t, [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction="+", quantity=qty(2, "台", "delta"), persistence="this_turn")],
         [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction="+", quantity=qty(2, "台", "delta"), persistence="this_turn")],
         issue="案の番号の『2』を数量の根拠にした出力。部分文字列の一致だけでは認めない")
    t = "ベンチを12台にしてほしい"
    both("Q7_number_part_of_larger", "LS2", "PB", t, [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction="+", quantity=qty(2, "台", "total"), persistence="this_turn")],
         [ev3("op_request", t, item="bench_count", object_text="ベンチ", direction="+", quantity=qty(2, "台", "total"), persistence="this_turn")], issue="『12』の一部の『2』を数量にした出力")
    t = "テーブルを置いてほしいです"
    both("Q8_uncatalogued_object_no_quantity", "LS1", "PB", t, [ev3("wish", t, item="seats", object_text="テーブル", direction="+", persistence="persistent")],
         [ev3("wish", t, item="seats", object_text="テーブル", direction="+", persistence="persistent")], pre=[("PA", ACC)], issue="数量のない、カタログ外の物体の希望。v4 は座席の希望に変換していた")
    t = "木を1本、南側に移してほしい"
    both("Q9_operation_not_permitted", "LS1", "PB", t, [ev3("unsupported", t, object_text="木", persistence="this_turn", topic="木の移動")],
         [ev3("unsupported", t, object_text="木", persistence="this_turn", topic="木の移動")], pre=[("PA", ACC)], issue="許可されていない操作（木の移動）。どちらの版も未対応として保持する（回帰）")
    t = "座席のことが気になっています"
    both("Q10_direction_not_stated", "LS1", "PB", t, [ev3("wish", t, item="seats", direction=None, persistence="persistent")],
         [ev3("wish", t, item="seats", direction=None, persistence="persistent")], pre=[("PA", ACC)], issue="向きを述べていない言及。v4 は + の希望にしていた")
    # ---- ② 範囲
    t = "東西両方で座れる場所を増やしてください"
    both("S1_multi_each_op", "LS1", "PB", t, [ev3("op_request", t, item="seats", scope=sc3("multi", ["東", "西"], "each", "東西両方"), direction="+", persistence="this_turn")],
         [ev3("op_request", t, item="seats", scope=sc3("multi", ["東", "西"], "each", "東西両方"), direction="+", persistence="this_turn")], pre=[("PA", ACC)],
         issue="数量のない依頼の複数範囲（each）。v4 は敷地全体の依頼にしていた")
    t = "東西のどちらかで座れる場所を増やしてください"
    both("S2_multi_either_op", "LS1", "PB", t, [ev3("op_request", t, item="seats", scope=sc3("multi", ["東", "西"], "either", "東西のどちらか"), direction="+", persistence="this_turn")],
         [ev3("op_request", t, item="seats", scope=sc3("multi", ["東", "西"], "either", "東西のどちらか"), direction="+", persistence="this_turn")], pre=[("PA", ACC)],
         issue="どちらかの範囲（either）。表せないので保持して確認待ち。敷地全体にしない")
    t = "東も西も、座席は今の数で十分です"
    both("S3_multi_sufficiency", "LS1", "PB", t, [ev3("sufficiency", t, item="seats", scope=sc3("multi", ["東", "西"], "each", "東も西も"), persistence="until_changed")],
         [ev3("sufficiency", t, item="seats", scope=sc3("multi", ["東", "西"], "each", "東も西も"), persistence="until_changed")], pre=[("PA", ACC)],
         issue="複数範囲の十分性。v4 は敷地全体の十分性にしていた")
    t = "広場全体で座れる場所を増やしてください"
    both("S4_site_stated", "LS1", "PB", t, [ev3("op_request", t, item="seats", direction="+", persistence="this_turn")],
         [ev3("op_request", t, item="seats", scope=sc3("site", [], None, "広場全体"), direction="+", persistence="this_turn")], pre=[("PA", ACC)], issue="全域の明示。述べていない場合（none）と区別して記録する")
    t = "売店の近くで座れる場所を増やしてください"
    both("S5_relation_op", "LS1", "PB", t, [ev3("op_request", t, item="seats", scope=sc3("relation", [], None, "売店の近く"), direction="+", persistence="this_turn")],
         [ev3("op_request", t, item="seats", scope=sc3("relation", [], None, "売店の近く"), direction="+", persistence="this_turn")], pre=[("PA", ACC)], issue="近接関係つきの依頼。どちらの版も実行しない（回帰）")
    # ---- ③ 反応と終了判定（もう一人は受容で固定）
    t = "前の案でよかったです"
    both("R1_stale_acceptance", "LS2", "PB", t, [ev3("acceptance", t, persistence="this_proposal")], [ev3("acceptance", t, persistence="this_proposal", proposal_ref=PREV)], pre=[("PA", ACC)], select=False,
         issue="旧案の受容。v4 は対象の案を持たず、最新案への受容として終了していた")
    t = "この案でよいと思いますが、まだ少し迷っています"
    both("R2_accept_and_hold", "LS2", "PB", t, [ev3("acceptance", "この案でよいと思います", persistence="this_proposal"), ev3("hold", "まだ少し迷っています", persistence="this_proposal")],
         [ev3("acceptance", "この案でよいと思います", persistence="this_proposal", proposal_ref=CUR), ev3("hold", "まだ少し迷っています", persistence="this_proposal", proposal_ref=CUR)], pre=[("PA", ACC)], select=False,
         issue="受容と保留の併存。v4 は受容を優先して終了していた")
    t = "この案でよいです。ただ、次の案では東側の座れる場所を増やしてください"
    both("R3_accept_and_request", "LS2", "PB", t,
         [ev3("acceptance", "この案でよいです", persistence="this_proposal"), ev3("op_request", "次の案では東側の座れる場所を増やしてください", item="seats", scope=sc3("label", ["東"], None, "東側"), direction="+", persistence="this_turn")],
         [ev3("acceptance", "この案でよいです", persistence="this_proposal", proposal_ref=CUR),
          ev3("op_request", "次の案では東側の座れる場所を増やしてください", item="seats", scope=sc3("label", ["東"], None, "東側"), direction="+", persistence="this_turn")], pre=[("PA", ACC)], select=False,
         issue="受容と修正の依頼の併存。どちらの版も終了しない（回帰）")
    t = "ベンチをあと1台足してくれるなら、この案でよいです"
    both("R4_conditional_acceptance", "LS2", "PB", t, [ev3("acceptance", t, persistence="this_proposal")],
         [ev3("conditional_acceptance", t, persistence="this_proposal", proposal_ref=CUR, condition_text="ベンチをあと1台足してくれるなら")], pre=[("PA", ACC)], select=False,
         issue="条件付き受容。v4 の出力形式には条件付きの種類がなく、受容として終了していた")
    t = "この案でよいです"
    both("R5_both_accept", "LS2", "PB", t, [ev3("acceptance", t, persistence="this_proposal")], [ev3("acceptance", t, persistence="this_proposal", proposal_ref=CUR)], pre=[("PA", ACC)], select=False,
         issue="両者の無条件の明示受容。どちらの版も終了する（回帰）")
    r = run_case("LS2", "PB", "この案でよいです", fail="format_invalid", pre=[("PA", ACC)], select=False)
    out["cases"]["R6_technical_failure"] = {"issue": "技術失敗（形式の失敗が続いた）で解釈のない発話。受容に数えない", "after_v5": _brief5(r)}
    r = run_case("LS2", "PB", "この案でよいです", {"evidence": [dict(ev3("acceptance", "この案で大丈夫", persistence="this_proposal", proposal_ref=CUR))]}, pre=[("PA", ACC)], select=False)
    out["cases"]["R7_validation_rejected"] = {"issue": "出力が検証で止まった（span が発話にない）発話。受容に数えない", "after_v5": _brief5(r)}
    ctx = C["LS2"]
    log = EventLog5.from_json(ctx["log_prior"])
    u = {"utterance_id": "T1-pre1", "person": "PA", "text": ACC, "base_proposal_id": "P002"}
    log.confirm5(u, ctx["cx"]["X"].extract(ACC, "PA", "T1-pre1", "P002"), "rules", ctx["cx"]["X"].version, RecordStore5.version)
    rec = P5.run_support5(R4.build_support_input4(ctx["spec"], ctx["prior"] + [dict(u, round="round2")], ctx["proposals"], (), dict(ctx["settings"], on_missing_events="error"), None, log.to_json()), select=False)
    out["cases"]["R8_no_response"] = {"issue": "一人が無回答。受容に数えない", "after_v5": {"statuses": rec["rounds"][-1]["termination_basis"]["statuses"], "terminate": rec["rounds"][-1]["termination_basis"]["terminate"]}}
    # ---- ④ 記録と再生
    rp = {}
    base_res = run_case("LS1", "PA", "座席を増やすことより芝生を広くすることを重視したい",
                        {"evidence": [ev3("situational_priority", "座席を増やすことより芝生を広くすることを重視したい", comparison=cmp3("lawn_area", "seats"), persistence="this_turn")]}, pre=[("PB", "中央にも座席がほしいです")])
    log = EventLog5.from_json(base_res["event_log"])
    cx = C["LS1"]["cx"]
    u = {"utterance_id": "T1", "person": "PA", "text": "座席を増やすことより芝生を広くすることを重視したい", "base_proposal_id": "P001"}
    rp["confirmed_iprime_not_replaced_by_rules"] = _raises(lambda: log.confirm5(u, cx["X"].extract(u["text"], "PA", "T1", "P001"), "rules", cx["X"].version, RecordStore5.version), EventLogError)
    rp["resend_same_output_is_noop"] = ING.confirm(log, u, ING.interpret_output(cx, u, {"evidence": [ev3("situational_priority", u["text"], comparison=cmp3("lawn_area", "seats"), persistence="this_turn")]}, "iprime_mock"),
                                                    "iprime_mock")[1] == "already_confirmed_identical"
    rp["event_sources"] = sorted({h["source"] for h in log.utterances.values()})
    rp["replay_twice_same_fingerprint"] = sha_obj(_replay_store(C["LS1"], log.to_json())._sig("PA")) == sha_obj(_replay_store(C["LS1"], log.to_json())._sig("PA"))
    st = _replay_store(C["LS1"], log.to_json())
    n = len(st.change_log)
    for row in log.rows:
        st.apply_event(row)
    rp["reapply_all_rows_skipped"] = len(st.change_log) == n and len(st.skipped) == len(log.rows)
    lost = log.to_json()
    lost["events"] = lost["events"][:-1]
    rp["lost_event_detected"] = _raises(lambda: EventLog5.from_json(lost), EventLogError)
    f = EventLog5.from_json(C["LS1"]["log_prior"])
    f.fail(u, "iprime_llm", "transport_transient")
    rp["failed_then_refail_is_noop"] = f.fail(u, "iprime_llm", "transport_transient") == "already_failed_identical"
    rp["failed_not_replaced_by_rules"] = _raises(lambda: f.confirm5(u, cx["X"].extract(u["text"], "PA", "T1", "P001"), "rules", cx["X"].version, RecordStore5.version), EventLogError)
    rp["confirmed_not_replaced_by_failure"] = _raises(lambda: log.fail(u, "iprime_llm", "transport_transient"), EventLogError)
    statuses = {}
    for name, (sp, t, ev, pre) in {
            "ok": ("PA", "座席より芝生を重視したい", [ev3("importance_comparison", "座席より芝生を重視したい", comparison=cmp3("lawn_area", "seats"), persistence="persistent")], []),
            "no_evidence": ("PA", "こんにちは、よろしくお願いします", [], []),
            "partial": ("PA", "池のそばに座席がほしい", [ev3("wish", "池のそばに座席がほしい", item="seats", scope=sc3("undefined_place", [], None, "池のそば"), direction="+", persistence="persistent", understanding="partial", unresolved=["scope"])], []),
            "unsupported": ("PA", "雨の日も使えるようにしたい", [ev3("unsupported", "雨の日も使えるようにしたい", persistence="persistent", topic="雨の日の利用")], []),
            "pending_confirmation": ("PA", "あれをもう少し広くしてほしい", [ev3("unclear", "あれをもう少し広くしてほしい", persistence="this_turn", understanding="none", unresolved=["item"])], []),
            "validation_rejected": ("PA", "ベンチを増やしたいです", [ev3("wish", "座席を大幅に増やしたい", item="seats", direction="+", persistence="persistent")], []),
            "contradiction": ("PA", "芝生より座席を重視する", [ev3("importance_comparison", "芝生より座席を重視する", comparison=cmp3("seats", "lawn_area"), persistence="persistent")], [("PA", "座席より芝生を重視したい")])}.items():
        r = run_case("LS1", sp, t, {"evidence": ev}, pre, select=False)
        statuses[name] = {"status": r["outcome"]["status"], "flags": r["outcome"]["flags"][0], "classes": r["outcome"]["classes"]}
    statuses["technical_failure"] = {"status": run_case("LS1", "PA", "座席より芝生を重視したい", fail="transport_transient", select=False)["outcome"]["status"]}
    rp["statuses_distinguished"] = statuses
    rp["all_statuses_as_expected"] = all(v["status"] == k for k, v in statuses.items())
    keep = {}
    for name, t, ev in (
            ("unresolved_quantity", "8人分の席がほしい", [ev3("op_request", "8人分の席がほしい", item="seats", direction="+", quantity=qty(8, "人", "unknown"), persistence="this_turn", understanding="partial", unresolved=["quantity.mode"])]),
            ("unresolved_restore", "座席を元に戻してほしい", [ev3("restore_request", "座席を元に戻してほしい", item="seats", scope=sc3("undefined_place", [], None, "池のそば"), persistence="this_turn", restore={"aspect": "unspecified", "reference": "previous", "reference_proposal": None})]),
            ("object_specific", "ベンチ2を動かしてほしい", [ev3("op_request", "ベンチ2を動かしてほしい", item="seats", object_text="ベンチ", object_id_text="ベンチ2", direction=None, persistence="this_turn")])):
        r = run_case("LS1", "PA", t, {"evidence": ev}, pre=[("PA", "座席は今の数で十分です"), ("PA", "座席より芝生を重視したい")], select=False)
        o = r["outcome"]
        keep[name] = {"sufficiency_kept": o["suff_now"], "wishes_kept": o["wishes"], "comparison_kept": o["cmp"], "wB_now": o["wB_now"], "goals_held": o["goals_held"], "goals_now": o["goals_now"],
                      "pass": o["suff_now"] == {"seats|site": 6} and o["cmp"] == ["lawn_area>seats:active"] and "seats|site" in o["wishes"] and not o["goals_now"]}
    rp["unresolved_does_not_expire_existing"] = keep
    out["replay_and_status"] = rp
    # ---- ⑤ 優先関係の証拠と持続性
    pr = {}
    t_p = "今後も座席数より芝生の広さを重視したい"
    for name, t, ev, pre, ss in (
            ("explicit_persistent", t_p, [ev3("importance_comparison", t_p, comparison=cmp3("lawn_area", "seats", "explicit"), persistence="persistent")], [], None),
            ("indirect_persistent", "座席はそこそこでいいので、芝生のほうを大事にしたいです", [ev3("importance_comparison", "芝生のほうを大事にしたい", comparison=cmp3("lawn_area", "seats", "indirect"), persistence="persistent")], [], None),
            ("this_turn_only", "今回は座席より芝生を優先してほしい", [ev3("situational_priority", "今回は座席より芝生を優先してほしい", comparison=cmp3("lawn_area", "seats", "explicit"), persistence="this_turn")], [], None),
            ("direction_known_persistence_unknown", "この配置だと、座れる場所より芝生の狭さのほうが気になります", [ev3("importance_comparison", "座れる場所より芝生の狭さのほうが気になります", comparison=cmp3("lawn_area", "seats", "indirect"), persistence="unknown")], [], None),
            ("direction_known_persistence_unknown__hold_policy", "この配置だと、座れる場所より芝生の狭さのほうが気になります", [ev3("importance_comparison", "座れる場所より芝生の狭さのほうが気になります", comparison=cmp3("lawn_area", "seats", "indirect"), persistence="unknown")], [],
             {"unknown_persistence_policy": "hold"}),
            ("emphasis_no_comparator", "芝生を重視したいです", [ev3("emphasis", "芝生を重視したいです", item="lawn_area", persistence="persistent")], [], None),
            ("mention_only", "芝生も座れる場所も欲しい", [ev3("wish", "芝生", item="lawn_area", direction="+", persistence="persistent"), ev3("wish", "座れる場所も欲しい", item="seats", direction="+", persistence="persistent")], [], None),
            ("dissatisfaction_only", "この案は困ります", [ev3("revise_request", "この案は困ります", persistence="this_proposal", proposal_ref=CUR)], [], None),
            ("re_request", "座れる場所をもう少しだけ増やしてもらえますか", [ev3("op_request", "座れる場所をもう少しだけ増やしてもらえますか", item="seats", direction="+", persistence="this_turn")], [], None),
            ("repeat_same_comparison", "座席より芝生を重視したい", [ev3("importance_comparison", "座席より芝生を重視したい", comparison=cmp3("lawn_area", "seats"), persistence="persistent")], [("PA", "座席より芝生を重視したい")], None),
            ("acceptance", "今回はこの案でよい", [ev3("acceptance", "今回はこの案でよい", persistence="this_proposal", proposal_ref=CUR)], [], None)):
        r = run_case("LS1", "PA", t, {"evidence": ev}, pre, select=False, store_settings=ss)
        o = r["outcome"]
        pr[name] = {"utterance": t, "classes": o["classes"], "changed": o["changed"], "wB_now": o["wB_now"], "wE_now": o["wE_now"], "wB_next": o["wB_next"], "cmp": o["cmp"], "situ_now": o["situ_now"],
                    "pendp": o["pendp"], "emph": o["emph"], "status": o["status"]}
    eq = {"lawn_area": 0.5, "seats": 0.5}
    up = {"lawn_area": 0.6333, "seats": 0.3667}
    pr["_checks"] = {
        "persistent_updates_now_and_next": pr["explicit_persistent"]["wB_now"] == up and pr["explicit_persistent"]["wB_next"] == up and pr["indirect_persistent"]["wB_next"] == up,
        "this_turn_only_now_not_next": pr["this_turn_only"]["wB_now"] == up and pr["this_turn_only"]["wB_next"] == eq,
        "unknown_persistence_not_persistent": pr["direction_known_persistence_unknown"]["wB_now"] == up and pr["direction_known_persistence_unknown"]["wB_next"] == eq
        and pr["direction_known_persistence_unknown"]["cmp"] == [],
        "unknown_persistence_hold_policy_not_used": pr["direction_known_persistence_unknown__hold_policy"]["wB_now"] == eq and pr["direction_known_persistence_unknown__hold_policy"]["wB_next"] == eq,
        "no_weight_change_without_comparison": all(pr[k]["wB_now"] == eq and pr[k]["wB_next"] == eq for k in ("emphasis_no_comparator", "mention_only", "dissatisfaction_only", "re_request", "acceptance")),
        "repeat_counted_once": pr["repeat_same_comparison"]["wB_now"] == up and pr["repeat_same_comparison"]["classes"] == ["repeat"]}
    out["priority_and_persistence"] = pr
    # ---- 回帰: 規則の経路の選択が v4 の保存結果と同じ（L字型・通常形の 3 発話条件）
    reg = {}
    for ukey in ("U0_none", "U1_lawn_first", "U2_seats_first"):
        spec, utts, p1, settings, _ = V4.cond_inputs("LS_normal", ukey, V3.env_table())
        rec = P5.run_support5(R4.build_support_input4(spec, utts, p1, (), settings), cand_cache=CAND_CACHE)
        r1 = rec["rounds"][1]
        sv = [x for x in C["_saved_v4"]["rows"] if x["condition"] == "LS_normal" and x["utterance_condition"] == ukey] if isinstance(C["_saved_v4"], dict) and "rows" in C["_saved_v4"] else []
        reg[ukey] = {"chosen": {m: r1["selection"][m]["chosen"] for m in MODES}, "n_candidates": r1["candidates"]["n"], "set_hash": r1["candidates"]["set_hash"],
                     "v4_saved": {x["mode"]: x.get("shared_choice") or x.get("chosen") for x in sv} or None, "n_mismatch_settings": rec["settings_check"]["n_mismatch"]}
    out["regression_v4_selection"] = reg
    c = out["cases"]
    checks = {
        "Q1_reduce_not_add": c["Q1_reduce_as_add"]["before_v4"]["events"][0]["direction"] == "+" and c["Q1_reduce_as_add"]["after_v5"]["events"][0]["direction"] == "-"
        and c["Q1_reduce_as_add"]["after_v5"]["chosen_features"]["B"]["bench_count"] == 1 and c["Q1_reduce_as_add"]["before_v4"]["chosen_features"]["B"]["bench_count"] == 5,
        "Q2_total_reaches_2": c["Q2_total"]["after_v5"]["chosen_features"]["B"]["bench_count"] == 2,
        "Q3_maintain_keeps_3": c["Q3_maintain_current"]["after_v5"]["chosen_features"]["B"]["bench_count"] == 3 and c["Q3_maintain_current"]["after_v5"]["goals_now"] == ["bench_count@site:quantity:=:total3台"],
        "Q4_mismatch_held": not c["Q4_maintain_mismatch"]["after_v5"]["goals_now"] and bool(c["Q4_maintain_mismatch"]["after_v5"]["goals_held"]),
        "Q5_id_number_rejected": c["Q5_object_id_as_quantity"]["before_v4"]["validation_ok"] and not c["Q5_object_id_as_quantity"]["after_v5"]["validation_ok"],
        "Q5b_object_specific_held": not c["Q5b_object_id_kept"]["after_v5"]["goals_now"] and bool(c["Q5b_object_id_kept"]["after_v5"]["goals_held"]),
        "Q6_Q7_substring_rejected": all(c[k]["before_v4"]["validation_ok"] and not c[k]["after_v5"]["validation_ok"] for k in ("Q6_number_substring", "Q7_number_part_of_larger")),
        "Q8_object_not_converted": c["Q8_uncatalogued_object_no_quantity"]["before_v4"]["events"][0]["kind"] == "wish" and c["Q8_uncatalogued_object_no_quantity"]["after_v5"]["events"][0]["kind"] == "unsupported",
        "Q9_not_permitted_kept_unsupported": c["Q9_operation_not_permitted"]["after_v5"]["events"][0]["kind"] == "unsupported",
        "Q10_direction_not_completed": c["Q10_direction_not_stated"]["before_v4"]["events"][0]["direction"] == "+" and c["Q10_direction_not_stated"]["after_v5"]["events"][0]["direction"] == "unresolved"
        and "seats|site" not in c["Q10_direction_not_stated"]["after_v5"]["wishes"],
        "S1_each_two_scoped_goals": c["S1_multi_each_op"]["before_v4"]["events"][0]["scope"] == "site" and len(c["S1_multi_each_op"]["after_v5"]["goals_now"]) == 2,
        "S2_either_held": c["S2_multi_either_op"]["before_v4"]["events"][0]["usable"] is True and not c["S2_multi_either_op"]["after_v5"]["goals_now"] and bool(c["S2_multi_either_op"]["after_v5"]["goals_held"]),
        "S3_sufficiency_per_scope": c["S3_multi_sufficiency"]["before_v4"]["events"][0]["scope"] == "site" and sorted(c["S3_multi_sufficiency"]["after_v5"]["suff_now"]) == ["seats|geo:東", "seats|geo:西"],
        "S5_relation_not_executed": not c["S5_relation_op"]["after_v5"]["goals_now"],
        "R1_stale_not_terminate": c["R1_stale_acceptance"]["before_v4"]["all_accept"] is True and c["R1_stale_acceptance"]["after_v5"]["terminate"] is False
        and c["R1_stale_acceptance"]["after_v5"]["reaction"] == "accept_other_proposal",
        "R2_accept_hold_not_terminate": c["R2_accept_and_hold"]["before_v4"]["all_accept"] is True and c["R2_accept_and_hold"]["after_v5"]["terminate"] is False,
        "R3_accept_request_not_terminate": c["R3_accept_and_request"]["after_v5"]["terminate"] is False and c["R3_accept_and_request"]["after_v5"]["reaction"] == "accept_with_request",
        "R4_conditional_not_terminate": c["R4_conditional_acceptance"]["before_v4"]["all_accept"] is True and c["R4_conditional_acceptance"]["after_v5"]["terminate"] is False
        and c["R4_conditional_acceptance"]["after_v5"]["reaction"] == "conditional_accept",
        "R5_both_accept_terminates": c["R5_both_accept"]["after_v5"]["terminate"] is True,
        "R6_R7_R8_not_acceptance": c["R6_technical_failure"]["after_v5"]["terminate"] is False and c["R6_technical_failure"]["after_v5"]["reaction"] == "technical_failure"
        and c["R7_validation_rejected"]["after_v5"]["terminate"] is False and c["R8_no_response"]["after_v5"]["terminate"] is False and c["R8_no_response"]["after_v5"]["statuses"]["PB"] == "no_response",
        "replay": all(v for k, v in rp.items() if isinstance(v, bool)) and all(v["pass"] for v in keep.values()),
        "priority": all(pr["_checks"].values()),
        "regression_v4_selection": reg["U1_lawn_first"]["chosen"] == {m: "P002_00128" for m in MODES} and reg["U2_seats_first"]["chosen"] == {"A": "P002_00128", "B": "P002_00108", "E": "P002_00108"}
        and reg["U0_none"]["chosen"] == {m: "P002_00128" for m in MODES} and all(v["n_candidates"] == 340 and v["n_mismatch_settings"] == 0 for v in reg.values()),
    }
    out["checks"] = checks
    out["all_pass"] = all(checks.values())
    out["elapsed_sec"] = round(time.time() - t0, 1)
    B.save_support(SUP / "local" / "counterexamples_v4_vs_v5.json", out)
    jdump(AUD / "local_summary.json", {"checks": checks, "all_pass": out["all_pass"], "priority_checks": pr["_checks"], "replay": {k: v for k, v in rp.items() if isinstance(v, bool)},
                                       "statuses": statuses, "elapsed_sec": out["elapsed_sec"], "detail": rel(SUP / "local" / "counterexamples_v4_vs_v5.json")})
    for k, v in checks.items():
        print(("OK  " if v else "NG  ") + k)
    print("all_pass", out["all_pass"], "elapsed", out["elapsed_sec"])
    return out


# ==================================================================================== §3 重要度・十分性・許容条件の機構確認（L字型・通常形、基準 P001、既存の 340 候補）
MECH_OTHER = ("PB", "中央にも座席がほしいです")        # v3・v4 の台本の PB の2巡目の発話（そのまま）
MECH = {      # 対象者 PA（有効な希望: 南の芝生・座席）。発話は依頼の6種（開発例）。mock は研究者が書いた I′ の出力の形
    "M0_none": {"text": None, "mock": None, "meaning": "対照（PA の2巡目の発話なし）"},
    "M1_emphasis": {"text": "座席を重視したいです", "mock": [ev3("emphasis", "座席を重視したいです", item="seats", persistence="persistent")],
                    "meaning": "重要度（比較の相手なし）", "ask": "何と比べて重視するのか（芝生より、か）。必要な席数は述べていないので決めない"},
    "M2_increase": {"text": "今より座席を増やしたいです", "mock": [ev3("wish", "今より座席を増やしたいです", item="seats", direction="+", persistence="persistent")],
                    "meaning": "継続的な希望（増やす向き。量は述べていない）", "ask": "どの程度増やしたいか、どこに増やしたいか"},
    "M3_sufficient": {"text": "座席はいまの席数で十分です", "mock": [ev3("sufficiency", "座席はいまの席数で十分です", item="seats", persistence="until_changed")],
                      "meaning": "十分性（基準＝基準案 P001 の公開の席数）", "ask": "今より増えるのは構わないのか・避けたいのか。減ってもよいかは別に確認する（十分だけから削減の許可を推定しない）"},
    "M4_no_decrease": {"text": "座席は現在より減らしたくないです", "mock": [ev3("wish", "座席は現在より減らしたくないです", item="seats", direction="maintain", persistence="persistent")],
                       "meaning": "下限の表明（今の量を保つ）", "ask": "必ず守る条件か、できれば守りたい希望か。基準は今の案の席数でよいか"},
    "M5_concession": {"text": "今回は席数が多少減っても芝生を残したいです",
                      "mock": [ev3("conditional_concession", "今回は席数が多少減っても", comparison={"preferred": "lawn_area", "over": "seats"}, concession={"decrease_of": "seats", "magnitude_word": "多少"}, persistence="this_turn"),
                               ev3("op_request", "芝生を残したいです", item="lawn_area", direction="maintain", persistence="this_turn")],
                      "meaning": "今回限りの条件付き譲歩＋今回の操作目標（芝生を保つ）", "ask": "席数はどこまで減ってよいか。次の案以降も同じか"},
    "M6_accept": {"text": "今回はこの案でよいです", "mock": [ev3("acceptance", "今回はこの案でよいです", persistence="this_proposal", proposal_ref=CUR)],
                  "meaning": "特定の案（P001）への受容", "ask": "なし（以後の配置全体への選好としては扱わない）"},
    "M7_explicit_comparison": {"text": "芝生を広くすることより座席を増やすことを重視したい",
                               "mock": [ev3("importance_comparison", "芝生を広くすることより座席を増やすことを重視したい", comparison=cmp3("seats", "lawn_area"), persistence="persistent")],
                               "meaning": "重要度（比較の相手を明示。v4 の座席優先と同じ発話。参照用）", "ask": "なし"},
}
PLANS3 = {"y": "P002_00128", "x": "P002_00108", "z": "P002_00131"}


def _score_detail(ctxkey, log_json, base="P001"):
    """確定イベントから記録を作り直し、同じ候補集合を全候補について採点する（方式ごと。保存候補を再利用）。"""
    ctx = contexts()[ctxkey]
    cx = ctx["cx"]
    store = _replay_store(ctx, log_json)
    cands = next(v[0] for v in CAND_CACHE.values() if v[0] and v[0][0]["cand_id"].startswith(f"P{int(base[1:]) + 1:03d}_") and len(v[0]) == ctx["cand_ref"]["n"])
    assert CA.candidate_set_hash(cands) == ctx["cand_ref"]["set_hash"]
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    og = store.op_goals_active(base)
    out = {}
    for m in MODES:
        pms = {p: store.person_model(p, m, base) for p in ctx["persons"]}
        out[m] = (S5.score5(cx["ev"], cands, pms, og, base_cand, {"tie_rule": ctx["settings"]["tie_rule"]}), pms)
    return out, cands, base_cand, store


def mech():
    t0 = time.time()
    C = contexts()
    ctx = C["LS1"]
    run_case("LS1", "PB", MECH_OTHER[1], None, uid="PB-c1")       # 候補集合を作っておく（PB の台本の発話だけ）
    out = {"version": PW5_VERSION, "scene": ctx["label"], "target": "PA", "other_fixed": {"person": MECH_OTHER[0], "text": MECH_OTHER[1], "confirmed_by": "rules"},
           "candidates": ctx["cand_ref"], "note": "探索的な機構分析。既存の 340 候補だけを使い、新しい候補は作っていない。模擬的に配置が変わること・変わらないことは、方法の有効性の証拠ではない。"
                                                 "mock は研究者が書いた I′ の出力の形で、実LLMの出力ではない", "cases": {}}
    base_f = None
    for key, m in MECH.items():
        if m["text"] is None:
            res = run_case("LS1", "PB", MECH_OTHER[1], None, uid="PB-c1")
            o, speaker_out = res["outcome"], None
            log_json = res["event_log"]
        else:
            res = run_case("LS1", "PA", m["text"], {"evidence": m["mock"]}, pre=[MECH_OTHER], uid="PA-m")
            o, log_json = res["outcome"], res["event_log"]
            rules = run_case("LS1", "PA", m["text"], None, pre=[MECH_OTHER], uid="PA-m", select=key != "M6_accept")
            speaker_out = {"events_mock": [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "direction": e.get("direction"), "valid": (e.get("valid") or {}).get("scope"),
                                            "base_value": e.get("base_value"), "usable": e.get("usable"), "needs_clarification": e.get("needs_clarification")} for e in res["events"]],
                           "rules_path": {"kinds": [e["kind"] for e in rules["events"]], "classes": rules["outcome"]["classes"], "chosen": rules["outcome"].get("chosen"),
                                          "same_selection_as_mock": rules["outcome"].get("chosen") == o.get("chosen")}}
        sd, cands, base_cand, store = _score_detail("LS1", log_json)
        base_f = base_cand["features"]
        eff_now, eff_next = store.effective("PA", "P001"), store.effective("PA", "P002")
        plans = {}
        for nm, cid in PLANS3.items():
            plans[nm] = {"cand_id": cid, "features": {k: next(c for c in cands if c["cand_id"] == cid)["features"][k] for k in FEATS},
                         "by_mode": {md: {"rank": sd[md][0]["rank"][cid], "F+M": sd[md][0]["by_id"][cid]["total"], "op_unmet": sd[md][0]["by_id"][cid]["op_unmet"],
                                          "U": {p: v["U"] for p, v in sd[md][0]["by_id"][cid]["per_person"].items()},
                                          "s_PA": sd[md][0]["by_id"][cid]["per_person"]["PA"]["s"]} for md in MODES}}
        classes = {}
        for md in MODES:
            r = sd[md][0]
            best = {}
            for c in cands:
                d = c["features"]["seats"] - base_f["seats"]
                cl = "decrease" if d < 0 else "increase" if d > 0 else "same"
                row = r["by_id"][c["cand_id"]]
                if cl not in best or row["rank"] < best[cl]["rank"]:
                    best[cl] = {"cand_id": c["cand_id"], "rank": row["rank"], "F+M": row["total"], "op_unmet": row["op_unmet"], "seats": c["features"]["seats"], "lawn_area": c["features"]["lawn_area"],
                                "U_PA": row["per_person"]["PA"]["U"], "U_PB": row["per_person"]["PB"]["U"]}
            classes[md] = best
        out["cases"][key] = {
            "utterance": m["text"], "meaning": m["meaning"], "ask_the_person": m.get("ask"), "speaker_events": speaker_out, "record_classes": o["classes"] if m["text"] else [], "record_changed": o["changed"] if m["text"] else [],
            "stored_in_history": {"comparisons": store._sig("PA")["comparisons"], "sufficiency": store._sig("PA")["sufficiency"], "tolerance": store._sig("PA")["tolerance"],
                                  "concessions": store._sig("PA")["concessions"], "floor": store._sig("PA")["floor"], "emphasis": store._sig("PA")["emphasis"], "reactions": store._sig("PA")["reactions"],
                                  "n_questions": len(store.p["PA"].lists["questions"])},
            "effective_this_turn": eff_now, "effective_next_turn_without_new_evidence": eff_next,
            "selection": {"chosen": o.get("chosen"), "chosen_features": o.get("chosen_features"), "op_unmet_chosen": o.get("op_unmet"), "reaction": o["reaction"] if m["text"] else None,
                          "terminate": o["terminate"]},
            "three_plans": plans, "best_by_seat_change": classes}
    n_by = {"decrease": 0, "same": 0, "increase": 0}
    for c in cands:
        d = c["features"]["seats"] - base_f["seats"]
        n_by["decrease" if d < 0 else "increase" if d > 0 else "same"] += 1
    out["seat_change_classes"] = {"base_seats": base_f["seats"], "n_candidates": n_by, "note": "基準案 P001 の席数（6）に対する候補の席数の減少・維持・増加"}
    cs = out["cases"]
    eq, up_s = {"lawn_area": 0.5, "seats": 0.5}, {"lawn_area": 0.3667, "seats": 0.6333}
    wB = lambda k, when: r4(cs[k][when]["used_in_selection"]["weights"]["B"])  # noqa: E731
    y, x = PLANS3["y"], PLANS3["x"]
    checks = {
        "same_candidate_set_all_cases": True,
        "baseline_all_y": cs["M0_none"]["selection"]["chosen"] == {m: y for m in MODES},
        "M1_emphasis_recorded_no_weight_change": wB("M1_emphasis", "effective_this_turn") == eq and cs["M1_emphasis"]["stored_in_history"]["emphasis"] == ["seats"]
        and cs["M1_emphasis"]["selection"]["chosen"] == cs["M0_none"]["selection"]["chosen"],
        "M2_increase_restated_no_change": cs["M2_increase"]["record_classes"] == ["restated"] and cs["M2_increase"]["selection"]["chosen"] == cs["M0_none"]["selection"]["chosen"],
        "M3_sufficiency_base_is_P001_value": cs["M3_sufficient"]["effective_this_turn"]["used_in_selection"]["sufficiency"] == {"seats|site": 6}
        and cs["M3_sufficient"]["effective_next_turn_without_new_evidence"]["used_in_selection"]["sufficiency"] == {"seats|site": 6} and wB("M3_sufficient", "effective_this_turn") == eq,
        "M3_increase_gives_no_extra_benefit_decrease_still_penalized": cs["M3_sufficient"]["three_plans"]["x"]["by_mode"]["B"]["s_PA"]["seats"] == cs["M3_sufficient"]["three_plans"]["y"]["by_mode"]["B"]["s_PA"]["seats"]
        and cs["M0_none"]["three_plans"]["x"]["by_mode"]["B"]["s_PA"]["seats"] > cs["M0_none"]["three_plans"]["y"]["by_mode"]["B"]["s_PA"]["seats"],
        "M4_floor_recorded_not_used": cs["M4_no_decrease"]["stored_in_history"]["floor"] == ["seats"] and cs["M4_no_decrease"]["selection"]["chosen"] == cs["M0_none"]["selection"]["chosen"]
        and wB("M4_no_decrease", "effective_this_turn") == eq,
        "M5_concession_this_turn_goal_only": cs["M5_concession"]["effective_this_turn"]["used_in_selection"]["op_goals_usable"] == ["lawn_area:direction:maintain"]
        and cs["M5_concession"]["effective_next_turn_without_new_evidence"]["used_in_selection"]["op_goals_usable"] == [] and wB("M5_concession", "effective_this_turn") == eq
        and wB("M5_concession", "effective_next_turn_without_new_evidence") == eq,
        "M6_acceptance_no_preference_change": cs["M6_accept"]["record_changed"] == ["reactions"] and wB("M6_accept", "effective_next_turn_without_new_evidence") == eq
        and cs["M6_accept"]["selection"]["terminate"] is False,
        "M7_explicit_comparison_switches_B_E": wB("M7_explicit_comparison", "effective_this_turn") == up_s and cs["M7_explicit_comparison"]["selection"]["chosen"] == {"A": y, "B": x, "E": x}
        and wB("M7_explicit_comparison", "effective_next_turn_without_new_evidence") == up_s,
    }
    out["checks"] = checks
    out["all_pass"] = all(checks.values())
    out["elapsed_sec"] = round(time.time() - t0, 1)
    B.save_support(SUP / "mech" / "mechanism_six_utterances.json", out)
    summ = {"checks": checks, "all_pass": out["all_pass"], "seat_change_classes": out["seat_change_classes"],
            "table": {k: {"utterance": v["utterance"], "classes": v["record_classes"], "changed": v["record_changed"], "wB_now": wB(k, "effective_this_turn"), "wB_next": wB(k, "effective_next_turn_without_new_evidence"),
                          "suff_now": v["effective_this_turn"]["used_in_selection"]["sufficiency"], "goals_now": v["effective_this_turn"]["used_in_selection"]["op_goals_usable"],
                          "stored_not_used": {a: b for a, b in v["effective_this_turn"]["stored_not_used"].items() if b and a in ("tolerance", "concessions", "floor", "emphasis", "reactions")},
                          "chosen": v["selection"]["chosen"], "chosen_seats_lawn": {m: (f["seats"], f["lawn_area"]) for m, f in (v["selection"]["chosen_features"] or {}).items()},
                          "plans_rank_B": {n: p["by_mode"]["B"]["rank"] for n, p in v["three_plans"].items()}, "plans_FM_B": {n: p["by_mode"]["B"]["F+M"] for n, p in v["three_plans"].items()},
                          "best_rank_B_by_seat_change": {c: (b["rank"], b["seats"]) for c, b in v["best_by_seat_change"]["B"].items()}} for k, v in cs.items()},
            "elapsed_sec": out["elapsed_sec"], "detail": rel(SUP / "mech" / "mechanism_six_utterances.json")}
    jdump(AUD / "mech_summary.json", summ)
    for k, v in summ["table"].items():
        print(k, "|", v["classes"], "| wB", v["wB_now"], "→", v["wB_next"], "| suff", v["suff_now"], "| goals", v["goals_now"], "| chosen", v["chosen"], "| rankB", v["plans_rank_B"], "| best", v["best_rank_B_by_seat_change"])
    for k, v in checks.items():
        print(("OK  " if v else "NG  ") + k)
    print("all_pass", out["all_pass"], "elapsed", out["elapsed_sec"])
    return out


# ==================================================================================== §4 I′ 診断の事前固定（評価例・正解・期待状態・採点規則・送信計画）
import spatial_step2_pw_v5_cases as CS  # noqa: E402

MODEL_CFG = {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low"}
PHASE = "step2_pw_i3"
PRICES_I3 = {"gpt-6.2-sol": {"input": 2.50, "output": 10.0}}
CAPS_PLAN = {"logical_calls": 130, "existing30_x1": 30, "new50_x2": 100, "attempts_per_logical_call": 2, "max_attempts": 260, "per_call_output_cap": 1200,
             "max_output_tokens_total": 312000, "approved_usd": 6.00}
RETRY_POLICY = {"retry_on": ["transport_transient（timeout・接続断・5xx・429・408）", "format_invalid（JSON でない・evidence の列がない・証拠が辞書でない・打ち切り）"],
                "no_retry_on": ["意味の抽出誤り・欄の不足・検証（E2〜E10）で止まった証拠・正当な保留や未対応（採点と下流評価で数える）", "認証・設定の失敗（以後を送らずに止める）", "予算停止"],
                "max_attempts_per_logical_call": 2, "both_saved": "初回の失敗と再試行後の結果を両方、送信記録に保存する",
                "held": "課金不明の試行は予約額で留保して数える。再開時の未確定の試行は送り直さない", "final_failure": "2試行とも失敗した呼び出しは technical_failure として確定し、解釈なしとして下流へ渡す（受容に数えない）"}
SEND_SEED = 2026121511
NOT_SENT_KINDS = ("not_configured", "no_api_key")
REACTION_T = I3.REACTION_TYPES
SCORING_RULES = {
    "version": "pw-i3-scoring-v1",
    "evidence_level": {
        "matching": "正解の証拠ごとに、同じ種類の出力の証拠のうち欄の誤りが最も少ないものを対応づける。同じ種類がなければ、同じ項目・同じ比較の組を持つ別の種類の証拠を『種類の誤り』として対応づける",
        "fields_by_type": {"wish": ["item", "direction", "scope", "persistence", "quantity"], "op_request": ["item", "direction", "scope", "quantity", "object_id"],
                           "importance_comparison": ["pair", "persistence"], "situational_priority": ["pair"], "emphasis": ["item"], "sufficiency": ["item", "scope"],
                           "tolerance": ["item", "direction", "persistence"], "withdrawal": ["item", "scope"], "not_required": ["item", "scope"],
                           "restore_request": ["item", "scope", "aspect", "ref"], "conditional_concession": ["pair", "persistence"], "acceptance": ["ref"], "conditional_acceptance": ["ref"],
                           "hold": ["ref"], "revise_request": ["ref"], "unsupported": [], "unclear": []},
        "field_notes": {"scope": "none と site（全域の明示）は同じ扱い。label は場所の集合、multi は場所の集合と論理が一致。正解に scope_any がある時はそのどれか",
                        "quantity": "数・単位・mode が一致。正解に数量がない証拠に数量を付けたら誤り", "pair": "preferred と over の両方。入れ替わりは『逆向き』として別に数える",
                        "ref": "対象の案・復元の基準は、公開の履歴で解決した案IDで照合する（current と名指し、previous と名指しが同じ案なら一致）",
                        "form": "比較の形（explicit／indirect）は二次の欄。一致率は別に数え、exact の判定に入れない", "ignore": "正解の証拠が ignore に挙げた欄は照合しない"},
        "missing": "対応する出力のない正解の証拠", "extra": "正解にも optional にも当たらない出力の証拠（同じ種類・同じ項目の重複は数えない）",
        "forbidden": "その発話で出てはいけない種類（例: 比較根拠のない発話での比較）。extra のうち特に数える",
        "reversed": "向きが逆（+ と −）、または比較の preferred と over の入れ替わり",
        "exact": "missing・extra・種類の誤り・欄の誤りが全て 0", "acceptable": "正解（primary）か、事前に挙げた別解（alts）のどれかで exact。別解は評価の後に足さない",
        "partial": "exact でないが、正解の証拠の1件以上が種類・主な鍵（項目か比較の組）まで一致",
        "validation": "検証（E2〜E10）で止まった証拠は、抽出の採点では出力のまま数え、止まった件数を別に数える"},
    "state_level": {"compare": "同じ更新前状態の複製に、正解の証拠と実際の出力を別々に適用し、outcome の鍵で比べる。期待状態（expect）は人手で書いた値で、正解の証拠の適用結果とも照合する",
                    "keys": {"record": ["ch", "wishes", "held", "cmp", "suff_now", "tol", "conc", "floor", "emph", "pendp", "d_clar", "d_unsup"], "weights": ["wB_now", "wE_now", "wB_next", "wE_next"],
                             "goals": ["goals_now", "goals_held", "goals_next", "restore"], "next_turn": ["wB_next", "wE_next", "suff_next", "goals_next", "situ_next"],
                             "reaction": ["reaction", "reaction_target"], "termination": ["terminate"]},
                    "state_ok": "expect（primary か別解）に書いた鍵が全て一致"},
    "selection": {"designated": "LS1（L字型・通常形、基準 P001、保存済みの 340 候補）の新規36発話。同じ候補集合・集約・編集費用・同点規則で、正解の経路と出力の経路の A・B・E の選択を比べる",
                  "not_designated": {"LS2": "基準 P002 からの候補集合は保存されていない（新しく生成する必要がある）。復元・参照案・反応は記録と終了判定で評価する",
                                     "SK1": "境南は v4 で優先発話が選択を変えなかった場面で、候補数が多い（1,396）。既存30発話は記録・重み・操作目標・反応までを評価する"},
                  "common_basis": "選択が違った時は、正解の経路の記録から作った共通の公開希望（項目と範囲）・基準配置 P001・正規化で両方の配置を比べ、同じ方式の正解の経路の人物モデルで両方を再評価する。"
                                  "参照モデルの重み・十分水準は設定値で、本人の真の値ではない。評価側の模擬効用（LSITE_TRUTHS）は別の列"},
    "termination": {"designated": "群5の10発話と既存 e25〜e27（もう一人の反応を受容で固定）", "false_consensus": "正解は終了しないのに、出力の経路で終了した", "missed_consensus": "正解は終了するのに、出力の経路で終了しなかった"},
    "pairs": {"pass": "組の両方の発話について、contrast の鍵（変わるべき意味）と invariant の鍵（保たれるべき項目）が、それぞれの期待状態（primary か別解）と一致", "rep": "1回目の出力で判定する"},
    "repeat": {"use": "新規50発話の2回目は一貫性の確認にだけ使う（独立した発話として数えない）", "consistent_evidence": "1回目と2回目で、種類・主な鍵・採点する欄が同じ", "consistent_state": "outcome の比較の鍵が同じ"},
    "denominators": {"existing30": 30, "new50_first": 50, "new50_second": 50, "pairs": 25, "selection_designated": 36, "termination_designated": 13,
                     "note": "既存30発話（開発例）と新規50発話は別集計。技術失敗・検証での拒否・未実行・予算停止は各段階の分母に残して数える"},
    "comparison_forms": "明示の比較・間接的な比較・比較根拠不足の発話ごとに、比較が抽出されたか・向きが合ったか・持続性が合ったかを別々に数える（別解で exact になったかとは別）",
}
DEF_PERSIST = {"wish": "persistent", "op_request": "this_turn", "importance_comparison": "persistent", "situational_priority": "this_turn", "emphasis": "persistent", "sufficiency": "until_changed",
               "tolerance": "until_changed", "withdrawal": "persistent", "not_required": "persistent", "restore_request": "this_turn", "conditional_concession": "conditional",
               "acceptance": "this_proposal", "conditional_acceptance": "this_proposal", "hold": "this_proposal", "revise_request": "this_proposal", "unsupported": "this_turn", "unclear": "this_turn"}


def gold_output(case, gold):
    """正解の証拠（人手で書いた仕様）→ I′ の出力の形。書いていない欄は仕様の既定（span は発話全体、反応の対象は最新の案）で埋める。"""
    out = []
    for g in gold:
        e = {k: copy.deepcopy(v) for k, v in g.items() if k not in ("ignore", "scope_any")}
        e["span"] = e.get("span") or case["text"]
        if "scope_any" in g:
            e["scope"] = copy.deepcopy(g["scope_any"][0])
        if e.get("scope") and e["scope"]["type"] in ("undefined_place", "relation") and not e["scope"].get("text"):
            e["scope"]["text"] = "売店のそば"
        e.setdefault("persistence", DEF_PERSIST[e["type"]])
        if e["type"] in REACTION_T:
            e.setdefault("proposal_ref", dict(CUR))
        if e["type"] == "conditional_acceptance":
            e.setdefault("condition_text", case["text"])
        if e["type"] in ("importance_comparison", "situational_priority") and not e["comparison"].get("form"):
            e["comparison"]["form"] = "explicit"
        if e["type"] == "conditional_concession":
            e.setdefault("concession", {"decrease_of": e["comparison"]["over"], "magnitude_word": None})
        if e["type"] == "unclear":
            e.update(understanding="none", unresolved=["item"])
        out.append(e)
    return {"evidence": out}



# ------------------------------------------------------------------ 証拠の採点
def _scope_class(sc):
    sc = sc or {}
    t = sc.get("type") or "none"
    if t in ("none", "site"):
        return ("site",)
    if t == "label":
        return ("label", tuple(sorted(sc.get("labels") or [])))
    if t == "multi":
        return ("multi", tuple(sorted(sc.get("labels") or [])), sc.get("logic"))
    return (t,)


def _scope_ok(pred, g):
    cands = g["scope_any"] if "scope_any" in g else [g.get("scope")]
    pc = _scope_class(pred.get("scope"))
    for c in cands:
        gc = _scope_class(c)
        if gc == pc or (gc[0] in ("undefined_place", "relation", "label") and len(gc) == 1 and pc[0] == gc[0]):
            return True
    return False


def _resolve_ref(e, cx, base):
    if e.get("type") == "restore_request":
        r = e.get("restore") or {}
        if r.get("reference") in ("previous", "unknown", None):
            return cx["prev"].get(base)
        if r.get("reference") == "initial":
            return "P000"
        return I3.proposal_id_of_label(r.get("reference_proposal"), ["P000"] + cx["order"])
    return I3.resolve_proposal_ref(e.get("proposal_ref"), base, lambda pid: cx["prev"].get(pid), cx["order"])[0]


def _primary(e):
    c = e.get("comparison") or {}
    if e.get("type") in ("importance_comparison", "situational_priority", "conditional_concession"):
        return ("pair", frozenset([c.get("preferred"), c.get("over")]))
    if e.get("type") in REACTION_T + ("unsupported", "unclear"):
        return ("none",)
    it = e.get("item")
    return ("item", "bench" if it in ("seats", "bench_count") and (e.get("quantity") or e.get("object_id_text")) else it)


def _field_errors(pred, g, cx, base):
    """正解の証拠 g に対する出力の証拠 pred の欄の誤り（採点規則の fields_by_type）。"""
    ign = set(g.get("ignore") or [])
    errs = []
    t = g["type"]
    fields = SCORING_RULES["evidence_level"]["fields_by_type"][t]
    if "item" in fields and "item" not in ign and pred.get("item") != g.get("item"):
        errs.append("item")
    if "direction" in fields and "direction" not in ign and pred.get("direction") != g.get("direction"):
        errs.append("direction_reversed" if {pred.get("direction"), g.get("direction")} == {"+", "-"} else "direction")
    if "scope" in fields and "scope" not in ign and not _scope_ok(pred, g):
        errs.append("scope")
    if "quantity" in fields and "quantity" not in ign:
        pq, gq = pred.get("quantity"), g.get("quantity")
        if (pq is None) != (gq is None) or (gq is not None and any((pq or {}).get(k) != gq.get(k) for k in ("value", "unit", "mode"))):
            errs.append("quantity")
    if "object_id" in fields and bool(pred.get("object_id_text")) != bool(g.get("object_id_text")):
        errs.append("object_id")
    if "persistence" in fields and "persistence" not in ign and pred.get("persistence") != g.get("persistence", DEF_PERSIST[t]):
        errs.append("persistence")
    if "pair" in fields:
        pc, gc = pred.get("comparison") or {}, g["comparison"]
        if (pc.get("preferred"), pc.get("over")) == (gc["over"], gc["preferred"]):
            errs.append("pair_reversed")
        elif (pc.get("preferred"), pc.get("over")) != (gc["preferred"], gc["over"]):
            errs.append("pair")
    if "aspect" in fields and "aspect" not in ign and (pred.get("restore") or {}).get("aspect") != g["restore"]["aspect"]:
        errs.append("aspect")
    if "ref" in fields and "ref" not in ign:
        gref = _resolve_ref(dict(g, proposal_ref=g.get("proposal_ref") or dict(CUR)), cx, base)
        if _resolve_ref(pred, cx, base) != gref:
            errs.append("ref")
    return errs


def _opt_match(pred, o):
    if pred.get("type") != o["type"]:
        return False
    ign = set(o.get("ignore") or [])
    if "item" in o and pred.get("item") != o["item"]:
        return False
    if "scope" in o and "scope" not in ign and not _scope_ok(pred, o):
        return False
    return True


def score_against(pred, gold, optional, forbid, cx, base, forbid_quantity=False):
    pred = [dict(copy.deepcopy(I3.EMPTY), **{k: v for k, v in e.items() if k in I3.ALLOWED_KEYS}) for e in pred if isinstance(e, dict)]
    used, rows = set(), []
    for gi, g in enumerate(gold):
        same = [(len(_field_errors(e, g, cx, base)), i) for i, e in enumerate(pred) if i not in used and e.get("type") == g["type"]]
        if same:
            n, i = min(same)
            used.add(i)
            rows.append({"gold": gi, "pred": i, "type_error": None, "field_errors": _field_errors(pred[i], g, cx, base)})
            continue
        other = [i for i, e in enumerate(pred) if i not in used and _primary(e) == _primary(dict(g, type=g["type"])) and _primary(e)[0] != "none" and not any(_opt_match(e, o) for o in optional)]
        if other:
            used.add(other[0])
            rows.append({"gold": gi, "pred": other[0], "type_error": f"{g['type']}→{pred[other[0]].get('type')}", "field_errors": []})
        else:
            rows.append({"gold": gi, "pred": None, "missing": True, "field_errors": []})
    extra, opt, dup, forb = [], [], [], []
    matched_keys = {(pred[r["pred"]].get("type"), _primary(pred[r["pred"]])) for r in rows if r.get("pred") is not None}
    for i, e in enumerate(pred):
        if i in used:
            continue
        if any(_opt_match(e, o) for o in optional):
            opt.append(i)
        elif (e.get("type"), _primary(e)) in matched_keys:
            dup.append(i)
        else:
            extra.append(i)
            if e.get("type") in (forbid or []):
                forb.append(i)
    if forbid:
        forb += [i for i in list(used) + opt + dup if pred[i].get("type") in forbid and i not in forb]
    qviol = forbid_quantity and any(e.get("quantity") for e in pred)
    n_missing = sum(1 for r in rows if r.get("missing"))
    n_type = sum(1 for r in rows if r.get("type_error"))
    ferrs = sorted(f for r in rows for f in r["field_errors"])
    exact = not n_missing and not n_type and not ferrs and not extra and not forb and not qviol
    form = [(pred[r["pred"]].get("comparison") or {}).get("form") == (gold[r["gold"]].get("comparison") or {}).get("form") for r in rows
            if r.get("pred") is not None and gold[r["gold"]]["type"] in ("importance_comparison", "situational_priority") and not r.get("type_error")]
    return {"exact": exact, "n_gold": len(gold), "n_pred": len(pred), "n_missing": n_missing, "n_type_error": n_type, "type_errors": [r["type_error"] for r in rows if r.get("type_error")],
            "field_errors": ferrs, "n_extra": len(extra), "extra_types": [pred[i].get("type") for i in extra], "n_optional": len(opt), "optional_types": [pred[i].get("type") for i in opt],
            "n_duplicate": len(dup), "n_forbidden": len(forb), "forbidden_types": [pred[i].get("type") for i in forb], "quantity_on_object_id": bool(qviol),
            "reversed": any(f.endswith("_reversed") for f in ferrs), "partial": (not exact) and any(r.get("pred") is not None and not r.get("type_error") for r in rows),
            "form_ok": form, "cost": 10 * n_missing + 6 * n_type + 3 * len(ferrs) + 4 * len(extra) + 10 * len(forb) + (5 if qviol else 0)}


def score_evidence(case, pred, cx):
    """出力の証拠の列を、正解（primary）と別解（alts）のそれぞれで採点し、最も誤りの少ない解釈を採る（別解は事前に固定したものだけ）。"""
    base = contexts()[case["ctx"]]["base"]
    cand = [("primary", case["gold"], case.get("optional") or [])] + [(f"alt{i + 1}", a["gold"], a.get("optional") or case.get("optional") or []) for i, a in enumerate(case.get("alts") or [])]
    res = [(name, score_against(pred, g, o, case.get("forbid"), cx, base, case.get("forbid_quantity", False))) for name, g, o in cand]
    name, best = min(res, key=lambda x: (not x[1]["exact"], x[1]["cost"], x[0] != "primary"))
    return dict(best, interpretation=name, primary=res[0][1], acceptable=best["exact"])


def check_expect(o, expect):
    """outcome と、人手で書いた期待状態の照合。戻り値: 一致しなかった鍵 → (期待, 実際)。"""
    return {k: {"expected": v, "actual": o.get(k)} for k, v in expect.items() if o.get(k) != v}


def expects_of(case):
    return [("primary", case["expect"])] + [(f"alt{i + 1}", a["expect"]) for i, a in enumerate(case.get("alts") or [])]


def state_ok(case, o):
    """戻り値: (一致した解釈の名前か None, primary に対する不一致)。"""
    for name, ex in expects_of(case):
        if not check_expect(o, ex):
            return name, check_expect(o, case["expect"])
    return None, check_expect(o, case["expect"])


def case_payload(case):
    ctx = contexts()[case["ctx"]]
    utts = [dict(u) for u in ctx["prior"]] + [{"person": p, "text": t, "base_proposal_id": ctx["base"]} for p, t in case["pre"]]
    tgt = {"utterance_id": "T1", "person": case["speaker"], "text": case["text"], "base_proposal_id": ctx["base"]}
    return ING.build_payload(ctx["cx"], ctx["persons"], tgt, utts)


def call_plan():
    calls = []
    for c in CS.all_cases():
        for r in range(1, (1 if c["set"] == "existing30" else 2) + 1):
            calls.append({"case": c["key"], "set": c["set"], "rep": r, "user": case_payload(c)})
    random.Random(SEND_SEED).shuffle(calls)
    for i, c in enumerate(calls):
        c["call_id"] = f"c{i + 1:03d}"
    return calls


def audit_markers():
    ks = {c["key"] for c in CS.all_cases()} | {p["pair"] for p in CS.PAIRS}
    return sorted(ks | {"gold", "expect", "alts", "optional", "forbid", "正解", "期待", "truth", "evaluator", "模擬", "理想", "LS1", "LS2", "SK1", "PA", "PB", "G3", "G4", "contrast", "invariant",
                        "existing30", "new50", "primary", "explicit", "indirect", "insufficient", "CANARY", "weights", "方式", "重み"})


def audit_user(u):
    """送信本文（user）の監査: 鍵が仕様どおりか、評価側の印（ケースID・組ID・条件名・人物の内部ID・正解や期待の語）が入っていないか。発話そのものに含まれる語は除く。"""
    probs = []
    try:
        I3.check_payload(u)
    except ValueError as e:
        probs.append(str(e))
    t = IO.canon(u)
    texts = [u["utterance"]] + [c["text"] for c in u["context"]]
    for m in audit_markers():
        if m in t and not any(m in x for x in texts):
            probs.append(f"marker {m}")
    if B.forbidden_keys(u):
        probs.append(f"forbidden keys {B.forbidden_keys(u)[:3]}")
    return probs


def gold_path(case):
    """正解の証拠（primary と別解）を通常の経路に通し、人手で書いた期待状態と照合する（変換・記録の処理が期待どおりかの確認。送信しない）。"""
    out = {}
    for (name, ex), g in zip(expects_of(case), [case["gold"]] + [a["gold"] for a in case.get("alts") or []]):
        r = run_case(case["ctx"], case["speaker"], case["text"], gold_output(case, g), case["pre"], select=bool(case.get("select")), source="iprime_mock")
        v = r["validation"]
        out[name] = {"outcome": r["outcome"], "validation_ok": v["ok"], "rejected": [x["errors"] for x in v["rejected"]], "mismatch_with_expect": check_expect(r["outcome"], ex),
                     "events": [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "usable": e.get("usable")} for e in r["events"]]}
    return out


def design():
    calls = call_plan()
    cases = CS.all_cases()
    pub_items = [{"key": c["key"], "set": c["set"], "context": c["ctx"], "speaker_label": ING.speaker_label(contexts()[c["ctx"]]["persons"], c["speaker"]), "utterance": c["text"],
                  "same_round_prior_utterances": [{"speaker": ING.speaker_label(contexts()[c["ctx"]]["persons"], p), "text": t} for p, t in c["pre"]]} for c in cases]
    gold = {"version": "pw-i3-cases-v1", "authoring": CS.AUTHORING, "groups": CS.GROUPS,
            "cases": {c["key"]: {k: c.get(k) for k in ("set", "cat", "pair", "side", "group", "ctx", "speaker", "text", "pre", "gold", "optional", "forbid", "forbid_quantity", "alts", "expect", "form", "select", "term", "note")}
                      for c in cases},
            "pairs": [{k: p[k] for k in ("pair", "group", "theme", "ctx", "speaker", "pre", "select", "contrast", "invariant")} | {"term": p.get("term", False)} for p in CS.PAIRS],
            "prefreeze_log": CS.PREFREEZE_LOG,
            "comparison_forms": {f: sorted(c["key"] for c in cases if c.get("form") == f) for f in ("explicit", "indirect", "insufficient")},
            "designated": {"selection": sorted(c["key"] for c in cases if c.get("select")), "termination": sorted(c["key"] for c in cases if c.get("term")),
                           "persistence_next_turn": sorted(c["key"] for c in cases if any(k.endswith("_next") for k in c["expect"]))}}
    C = contexts()
    pkg = HERE.parent / "plaza_backend"
    d = {"version": "pw-i3-design-v1", "role": "証拠抽出器 I′（pw-iprime-v3）だけ。本人役・配置案の生成・評価役の実LLMは使わない", "model_cfg": MODEL_CFG,
         "system_prompt": I3.SYSTEM_PROMPT, "system_prompt_sha256": IO.sha256_text(I3.SYSTEM_PROMPT), "user_keys": list(I3.USER_KEYS), "context_keys": list(I3.CONTEXT_KEYS),
         "output_schema": I3.OUTPUT_SCHEMA, "send_plan": [{"call_id": c["call_id"], "user": c["user"]} for c in calls], "send_seed": SEND_SEED,
         "caps_plan": CAPS_PLAN, "retry_policy": RETRY_POLICY, "pricing_rule": PRICING_RULE, "phase": PHASE, "scoring_rules": SCORING_RULES,
         "contexts": {k: {"label": C[k]["label"], "base_proposal": C[k]["base"], "proposals": [g["proposal_id"] for g in C[k]["proposals"]],
                          "public_features": {pid: {f: p["features"][f] for f in FEATS} for pid, p in C[k]["cx"]["props"].items()},
                          "prior_utterances": [{"speaker": ING.speaker_label(C[k]["persons"], u["person"]), "text": u["text"], "round": u["round"]} for u in C[k]["prior"]],
                          "prior_events_confirmed_by": "rules（v3・v4 の保存結果と同じ解釈）", "prior_event_log_sha256": sha_obj(C[k]["log_prior"]),
                          "vocabulary": C[k]["cx"]["vocab"], "object_labels": C[k]["cx"]["objects"]} for k in ("LS1", "LS2", "SK1")},
         "selection_candidates": {"LS1": C["LS1"]["cand_ref"], "v4_saved_n": 340, "settings": {k: C["LS1"]["settings"][k] for k in ("tie_rule", "gen", "store", "modes")}},
         "n_items": {"existing30": 30, "new50": 50, "pairs": 25, "calls": len(calls)}, "group_counts_new50": {str(g): sum(1 for c in cases if c.get("group") == g) for g in CS.GROUPS},
         "comparison_form_counts": {f: len(v) for f, v in gold["comparison_forms"].items()},
         "gold_sha256": sha_obj(gold), "call_map_sha256": sha_obj({c["call_id"]: {"case": c["case"], "set": c["set"], "rep": c["rep"]} for c in calls}),
         "code_sha256": {**{f"plaza_backend/consensus_w5/{f.name}": file_sha(f) for f in sorted((pkg / "consensus_w5").glob("*.py"))},
                         "plaza_backend/consensus_pub/llm_io.py": file_sha(pkg / "consensus_pub" / "llm_io.py"), "plaza_backend/llm_client.py": file_sha(pkg / "llm_client.py"),
                         "analysis/spatial_step2_pw_v5_cases.py": file_sha(HERE / "spatial_step2_pw_v5_cases.py")},
         "code_fixed_before_authoring": rel(PROTO / "code_fixed_before_authoring.json"),
         "boundary": "送信本文は system（固定の指示文）と user（発話・中立の話者ラベル・最新の案のラベル・提示済みの案のラベル・公開の場所の語彙・追加できる物体・最新の案の物体の呼び名・これまでの公開発話）だけ。"
                     "正解・期待状態・ケースID・組ID・条件名・人物の内部ID・私的な設定・評価側の値・方式名・重み・候補の順位は送らない（U10）",
         "r1_note": "R1（pw-llm-extract-v1）とは入力・出力・対応する種類・評価例が違う。R1 の成績との単純な比較を、性能向上の根拠にしない"}
    return d, gold, calls, pub_items


def cmd_freeze(_a=None):
    t0 = time.time()
    cases = CS.all_cases()
    assert len(CS.EXISTING) == 30 and len(CS.PAIRS) == 25 and len(cases) == 80 and len({c["key"] for c in cases}) == 80 and len({c["text"] for c in cases}) == 80
    assert all(sum(1 for p in CS.PAIRS if p["group"] == g) == 5 for g in CS.GROUPS)
    dev_texts = set(CS.T.values()) | {x[1] for x in V3.LSITE_SCRIPT["round0"] + V3.LSITE_SCRIPT["round1"]} | {m["text"] for m in MECH.values() if m["text"]}
    new_texts = [c["text"] for c in cases if c["set"] == "new50"]
    assert not set(new_texts) & dev_texts, "new utterances overlap development examples"
    d, gold, calls, pub_items = design()
    bad = {c["call_id"]: audit_user(c["user"]) for c in calls}
    bad = {k: v for k, v in bad.items() if v}
    if bad:
        raise SystemExit(f"payload audit failed: {bad}")
    dp = D_PROTO / "design.json"
    if dp.exists():
        old = load(dp)
        if sha_obj(old) != sha_obj(d):
            raise SystemExit("design.json exists with different content; refusing to overwrite (make a new version)")
        print("already frozen", file_sha(dp)[:16])
        return
    # 正解の証拠を通常の経路に通して、人手で書いた期待状態と照合する（送信前。不一致は記録し、実装は変えない）
    chk = {}
    for c in cases:
        chk[c["key"]] = gold_path(c)
    mism = {k: {n: v["mismatch_with_expect"] for n, v in r.items() if v["mismatch_with_expect"]} for k, r in chk.items()}
    mism = {k: v for k, v in mism.items() if v}
    inval = {k: {n: v["rejected"] for n, v in r.items() if not v["validation_ok"]} for k, r in chk.items()}
    inval = {k: v for k, v in inval.items() if v}
    self_score = {c["key"]: score_evidence(c, gold_output(c, c["gold"])["evidence"], contexts()[c["ctx"]]["cx"]) for c in cases}
    not_exact = [k for k, v in self_score.items() if not (v["exact"] and v["interpretation"] == "primary")]
    jdump(D_EVAL / "gold_path_check.json", {"purpose": "正解の証拠（人手）を通常の経路（検証→変換→確定→記録→反応・終了→選択）に通した結果と、人手で書いた期待状態の照合。送信前に実施",
                                            "n_cases": len(cases), "n_mismatch_cases": len(mism), "mismatch": mism, "n_gold_rejected_by_validation": len(inval), "gold_rejected": inval,
                                            "scorer_self_check_not_exact": not_exact, "by_case": chk, "elapsed_sec": round(time.time() - t0, 1)})
    print("gold-path check: mismatch cases", len(mism), "gold rejected", len(inval), "scorer self-check not exact", not_exact)
    for k, v in mism.items():
        print("  MISMATCH", k, json.dumps(v, ensure_ascii=False)[:400])
    for k, v in inval.items():
        print("  REJECTED", k, json.dumps(v, ensure_ascii=False)[:300])
    if os.environ.get("PW5_FREEZE_WRITE") != "1":
        print("dry run only (set PW5_FREEZE_WRITE=1 to write design.json / gold.json after reviewing the gold-path check)")
        return
    jdump(D_EVAL / "gold.json", gold)
    jdump(D_EVAL / "call_map.json", {c["call_id"]: {"case": c["case"], "set": c["set"], "rep": c["rep"]} for c in calls})
    jdump(D_PROTO / "items_public.json", pub_items)
    jdump(dp, d)
    print("frozen design", file_sha(dp)[:16], "gold", file_sha(D_EVAL / "gold.json")[:16], "calls", len(calls), "elapsed", round(time.time() - t0, 1))


def design_sha():
    return file_sha(D_PROTO / "design.json")


PRICING_RULE = {
    "version": "i3-conservative-cachewrite-v1",
    "rule": "予約・精算・停止判定とも、入力トークンはすべて30分キャッシュ書き込みの単価 $2.50/1M、出力（推論を含む）は $10/1M で数える。"
            "書き込みと通常入力・読み取りを重複して足さない（各入力トークンを1回だけ、最も高い適用単価で数える）。キャッシュ読み取りの割引は使わない",
    "ledger_cost_usd": "共有台帳の cost_usd もこの保守的な単価で書く（参考として標準単価の額 cost_usd_standard_rate と cached_tokens も記録）",
    "official": {"source": "https://developers.openai.com/api/docs/pricing ・ /models/gpt-6.2-sol ・ /guides/prompt-caching（2026-12-15 確認）",
                 "standard_short_context_per_1m": {"input": 2.00, "cached_input": 0.10, "cache_write_30m": 2.50, "cache_write_12h": 5.00, "output": 10.00},
                 "notes": ["キャッシュは既定で有効（1,024 トークン以上）。既定の保持は 30 分で、書き込みは通常入力の 1.25 倍の総額（上乗せではない）。12 時間の保持は Responses API の指定で、今回は使わない",
                           "長文脈（入力 272K 超）は入力・キャッシュが2倍、出力が1.5倍。今回の入力長は対象外",
                           "地域処理（データ所在地）の 10% 加算・FedRAMP・Fast／Ultrafast・Batch は、その送信先や処理区分を選んだ時だけ。既定の送信先（api.openai.com）の通常の Chat Completions には掛からない",
                           "推論トークンの課金は料金のページに明記がない。usage の completion_tokens（推論を含む）を全て出力単価で数える（R1 と同じ。保守側）",
                           "max_completion_tokens・reasoning_effort=low・response_format=json_object は R1（run pw-r1-20261214a、139 試行）で同じモデル・同じ送信形で受理された"]},
}


# ==================================================================================== 見積り
def cmd_estimate(_a=None):
    d = load(D_PROTO / "design.json")
    ub, by = [], []
    for c in d["send_plan"]:
        req = IO.build_chat_request(MODEL_CFG, d["system_prompt"], c["user"])
        ub.append(IO.input_token_upper_bound(req))
        by.append(len(json.dumps(req["messages"], ensure_ascii=False).encode("utf-8")))
    pr = PRICES_I3["gpt-6.2-sol"]
    ratio_typ, ratio_max = 0.29, 0.30     # 日本語の指示文での実 usage／バイト上界の比（共有台帳の段階B と R1 の実績。R1: 中央値 0.286・最大 0.289）
    cap, n = CAPS_PLAN["per_call_output_cap"], len(ub)
    est = {"n_calls": n, "request_bytes": {"min": min(by), "max": max(by), "mean": round(sum(by) / n, 1)}, "system_prompt_bytes": len(d["system_prompt"].encode("utf-8")),
           "input_upper_bound_tokens": {"min": min(ub), "max": max(ub), "mean": round(sum(ub) / n, 1), "sum": sum(ub)},
           "input_tokens_expected": {"mean_typical": round(sum(ub) / n * ratio_typ), "max_typical": round(max(ub) * ratio_max)},
           "ratio_source": "共有台帳の実績（段階B の I と R1 の I′。日本語の指示文）での prompt_tokens / バイト上界",
           "prices_per_1m_used": pr, "pricing_rule": PRICING_RULE["version"],
           "request_assumption_usd": {"130_calls_3000_in_450_out": round(130 * (3000 * pr["input"] + 450 * pr["output"]) / 1e6, 4),
                                      "260_attempts_3000_in_1200_out": round(260 * (3000 * pr["input"] + 1200 * pr["output"]) / 1e6, 4)},
           "typical_usd": round(sum(u * ratio_typ * pr["input"] / 1e6 + 450 * pr["output"] / 1e6 for u in ub), 4),
           "realistic_worst_all_260_attempts_cap_out_usd": round(2 * sum(u * ratio_max * pr["input"] / 1e6 + cap * pr["output"] / 1e6 for u in ub), 4),
           "strict_bound_all_260_attempts_bytes_ub_cap_out_usd": round(2 * sum(u * pr["input"] / 1e6 + cap * pr["output"] / 1e6 for u in ub), 4),
           "reservation_per_attempt_usd": {"max": round(max(ub) * pr["input"] / 1e6 + cap * pr["output"] / 1e6, 6)},
           "stop_cap_usd": CAPS_PLAN["approved_usd"],
           "reading": "試算（典型・現実的な最悪・依頼の仮定での額）と、実際の停止上限（$6.00）は別。停止上限は BudgetGuard が送信前の予約（バイト上界の入力＋出力上限）で守るので、"
                      "厳密上界が枠を超えても実費は枠を超えない。旧承認の残額は使わない"}
    jdump(D_PROTO / "estimate.json", est)
    print(json.dumps(est, ensure_ascii=False, indent=1))


# ==================================================================================== 送信（偽・実で共通の経路）
class I3LedgerTransport:
    """共有台帳へ試行ごとに1行（ledger-row-v2 と同じ欄）。費用は i3-conservative-cachewrite-v1 の単価で書く。"""

    def __init__(self, inner, ledger, run_id):
        self.inner, self.ledger, self.run_id = inner, ledger, run_id
        self.name, self.real = inner.name, inner.real
        self._att = None

    def set_attempt(self, ctx):
        self._att = dict(ctx)

    def _cost(self, pt, ct, price):
        return round(pt * price["input"] / 1e6 + ct * price["output"] / 1e6, 10)

    def send(self, request):
        att, self._att = self._att or {}, None
        model, out_cap = MODEL_CFG["model"], MODEL_CFG["max_completion_tokens"]
        pr = PRICES_I3[model]
        ub = IO.input_token_upper_bound(request)
        rec = {"ts": IO.now_iso(), "call_id": att["attempt_id"], "attempt_id": att["attempt_id"], "ledger_row_rule": "ledger-row-v2", "run_id": self.run_id, "phase": PHASE, "role": "I_prime3",
               "model": model, "est_input_tokens": ub, "max_completion_tokens": out_cap, "worst_case_usd": att["reserved_usd"], "reasoning_effort": MODEL_CFG["reasoning_effort"],
               "request_sha256": att["request_sha256"], "attempt": att["attempt"], "stage": "pw_i3", "item_id": att["call_id"], "case_id": None, "condition": None, "variant": None,
               "turn": None, "person": None, "call_no": att["attempt"], "pricing_rule": PRICING_RULE["version"]}
        t0 = time.perf_counter()
        try:
            resp = self.inner.send(request)
        except IO.TransportError as e:
            sent = e.kind not in NOT_SENT_KINDS
            rec.update(status="error", error=f"{e.kind}: {e}"[:300], http_status=e.status, latency_ms=IO.elapsed_ms(t0), prompt_tokens=0, completion_tokens=0, cost_usd=0.0, sent=sent, billing_unknown=sent)
            if sent:
                rec.update(cost_reserved_usd=att["reserved_usd"], output_tokens_reserved=out_cap)
            else:
                rec["not_sent"] = True
            self._append(rec)
            raise
        u = resp.get("usage") or {}
        pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
        rec.update(status="ok", latency_ms=IO.elapsed_ms(t0), prompt_tokens=pt, completion_tokens=ct, sent=True,
                   reasoning_tokens=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"), cached_tokens=(u.get("prompt_tokens_details") or {}).get("cached_tokens"),
                   cost_usd=self._cost(pt, ct, pr), cost_usd_standard_rate=self._cost(pt, ct, {"input": 2.0, "output": 10.0}), finish_reason=resp.get("finish_reason"),
                   response_model=resp.get("model"), content_chars=len(resp.get("text") or ""), billing_unknown=not pt)
        if not pt:
            rec.update(cost_reserved_usd=att["reserved_usd"], output_tokens_reserved=out_cap)
        self._append(rec)
        return resp

    def _append(self, rec):
        with self.ledger.locked():
            self.ledger.append(rec)


def i3_caps(ap):
    return {"approved_usd": float(ap["approved_usd"]), "max_attempts": int(ap["max_attempts"]), "max_output_tokens": int(ap["max_output_tokens_total"]),
            "per_call_output_cap": MODEL_CFG["max_completion_tokens"], "prices": PRICES_I3, "ledger_at_approval_usd": float(ap["ledger_at_approval_usd"]),
            "absolute_cap_usd": float(ap["absolute_ledger_cap_usd"]), "mode": "real (approval-gated)" if ap.get("real") else "fake",
            "reservation_rule": IO.RESERVATION_RULE_VERSION, "stop_on_bound_exceeded": True, "pricing_rule": PRICING_RULE["version"]}


def journal_append(path, rec):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(IO.canon(dict(rec, at=IO.now_iso())) + "\n")


def journal_read(path):
    return [json.loads(l) for l in open(path, encoding="utf-8")] if path.exists() else []


def run_core(base, calls, tf, budget, log, ledger, run_id, crash_after=None):
    """1論理呼び出しにつき最大2試行。送信前に監査と予約、応答の後に精算。完了した呼び出しは journal に記録し、再開で送り直さない。"""
    jpath = base / "journal.jsonl"
    done = {r["call_id"] for r in journal_read(jpath) if r.get("ev") == "call_done"}
    res = {"done_now": 0, "not_run": [], "stopped": None}
    n_sent = 0
    for c in calls:
        if c["call_id"] in done:
            continue
        if budget.st["stopped"] or res.get("aborted"):
            res["not_run"].append(c["call_id"])
            continue
        probs = audit_user(c["user"])
        if probs:
            raise SystemExit(f"payload audit failed at send time: {c['call_id']} {probs}")
        req = IO.build_chat_request(MODEL_CFG, I3.SYSTEM_PROMPT, c["user"])
        rsha = IO.sha256_text(json.dumps(req, sort_keys=True, ensure_ascii=False))
        attempts, final = [], None
        for a in (1, 2):
            ub = IO.input_token_upper_bound(req)
            meta = {"run_id": run_id, "stage": "pw_i3", "item_id": c["call_id"], "role": "I_prime3", "call_no": a, "request_sha256": rsha}
            try:
                rid, w = budget.reserve(MODEL_CFG["model"], ub, MODEL_CFG["max_completion_tokens"], meta)
            except IO.BudgetStop as e:
                attempts.append({"attempt": a, "kind": "budget_stop", "detail": str(e)})
                res["stopped"] = str(e)
                break
            tf.set_attempt({"attempt_id": rid, "reserved_usd": round(w, 8), "request_sha256": rsha, "attempt": a, "call_id": c["call_id"]})
            journal_append(jpath, {"ev": "attempt_start", "call_id": c["call_id"], "attempt_id": rid, "attempt": a})
            t0 = time.perf_counter()
            try:
                resp = tf.send(req)
                n_sent += 1
            except IO.TransportError as e:
                sent = e.kind not in NOT_SENT_KINDS
                n_sent += int(sent)
                rec = budget.settle(rid, None, billing_unknown=sent, sent=sent)
                attempts.append({"attempt": a, "attempt_id": rid, "kind": "transport", "transport_kind": e.kind, "detail": str(e)[:200], "settle": rec})
                log.write({"role": "I_prime3", "run_id": run_id, "call_id": c["call_id"], "attempt": a, "attempt_id": rid, "request": req, "error": f"{e.kind}: {str(e)[:200]}", "latency_ms": IO.elapsed_ms(t0)})
                if e.kind in IO.AUTH_CONFIG_KINDS:
                    res["aborted"] = f"auth/config failure ({e.kind}); stopping the run without further sends"
                    break
                if e.kind in IO.TRANSIENT_TRANSPORT_KINDS and a == 1:
                    continue
                break
            rec = budget.settle(rid, resp.get("usage"))
            outp, err = I3.parse(resp.get("text") or "", resp.get("finish_reason"))
            attempts.append({"attempt": a, "attempt_id": rid, "kind": "ok" if err is None else "format_invalid", "detail": None if err is None else err["detail"], "settle": rec,
                             "finish_reason": resp.get("finish_reason"), "usage": resp.get("usage")})
            log.write({"role": "I_prime3", "run_id": run_id, "call_id": c["call_id"], "attempt": a, "attempt_id": rid, "request": req, "response_text": resp.get("text"),
                       "finish_reason": resp.get("finish_reason"), "usage": resp.get("usage"), "request_id": resp.get("request_id"), "parsed_ok": err is None, "latency_ms": IO.elapsed_ms(t0)})
            if crash_after is not None and n_sent >= crash_after:
                raise RuntimeError("simulated crash after a settled attempt (rehearsal)")
            if err is None:
                final = outp
                break
            if a == 1:
                continue
        fails = [x for x in attempts if x["kind"] in ("transport", "format_invalid")]
        fc = "none" if final is not None else IO.classify_failure(fails) if fails else ("budget_stop" if res["stopped"] else "other")
        out = {"call_id": c["call_id"], "output": final, "attempts": attempts, "failure_class": fc}
        jdump(base / "support" / "outputs" / f"{c['call_id']}.json", out)
        if res["stopped"] and final is None and not any(x["kind"] in ("transport", "format_invalid", "ok") for x in attempts):
            res["not_run"].append(c["call_id"])
            continue
        journal_append(jpath, {"ev": "call_done", "call_id": c["call_id"], "failure_class": fc})
        res["done_now"] += 1
    return res


def recover_incomplete(base):
    """再開時: 試行を始めたが call_done の無い呼び出しを、送り直さずに閉じる。送信記録に形式の有効な応答があればそれを採り、無ければ interrupted_not_resent とする。"""
    jpath = base / "journal.jsonl"
    js = journal_read(jpath)
    done = {r["call_id"] for r in js if r.get("ev") == "call_done"}
    started = sorted({r["call_id"] for r in js if r.get("ev") == "attempt_start"} - done)
    logs = [json.loads(l) for l in open(base / "support" / "calls.jsonl", encoding="utf-8")] if (base / "support" / "calls.jsonl").exists() else []
    out = []
    for cid in started:
        ok = [r for r in logs if r.get("call_id") == cid and r.get("parsed_ok")]
        if ok:
            outp, _ = I3.parse(ok[-1]["response_text"], ok[-1].get("finish_reason"))
            fc, how = "none", "recovered_from_call_log"
        else:
            outp, fc, how = None, "interrupted_not_resent", "not_resent"
        jdump(base / "support" / "outputs" / f"{cid}.json", {"call_id": cid, "output": outp, "attempts": [{"kind": how}], "failure_class": fc, "recovered_on_resume": True})
        journal_append(jpath, {"ev": "call_done", "call_id": cid, "failure_class": fc, "recovered_on_resume": how})
        out.append({"call_id": cid, "how": how})
    return out


def make_runner(base, ap_path, run_id, ledger, http_fn=None, headers_fn=None, resume=False):
    real = IO.ApprovalGatedChatTransport(ap_path, run_id, design_sha(), http_fn=http_fn, headers_fn=headers_fn)
    ap = real.approval
    if ap["model"] != MODEL_CFG["model"] or int(ap.get("max_attempts") or 10 ** 9) > CAPS_PLAN["max_attempts"] or float(ap["approved_usd"]) > CAPS_PLAN["approved_usd"] + 1e-9 \
            or int(ap.get("max_output_tokens_total", 0)) > CAPS_PLAN["max_output_tokens_total"]:
        raise IO.NotApproved("approval does not match the I′ diagnosis plan (model / attempts / usd / output tokens)")
    if base.exists() and not resume:
        raise SystemExit(f"{base} exists; use --resume (caps and ledger start cannot change)")
    base.mkdir(parents=True, exist_ok=True)
    budget = IO.BudgetGuard(base / "budget" / "budget_state.json", i3_caps(ap), ledger_totals_fn=ledger.totals)
    tf = I3LedgerTransport(real, ledger, run_id)
    log = IO.CallLog(base / "support" / "calls.jsonl", base / "pe_unused.jsonl")
    return real, ap, budget, tf, log


def reconcile(budget, ledger, run_id, base):
    def lookup(aid):
        rows = [r for r in ledger.records() if r.get("run_id") == run_id and r.get("attempt_id") == aid]
        if not rows:
            return None
        r = rows[0]
        return {"prompt_tokens": r.get("prompt_tokens"), "completion_tokens": r.get("completion_tokens"),
                "billing_unknown": bool(r.get("billing_unknown")) or r.get("status") != "ok" or not r.get("prompt_tokens"), "not_sent": bool(r.get("not_sent")), "row_ref": {"status": r.get("status")}}
    rec = budget.reconcile_open_on_resume(lookup)
    for u in budget.unreflected_uncertain():
        aid = u.get("attempt_id") or u["reservation_id"]
        with ledger.locked():
            if not [r for r in ledger.records() if r.get("run_id") == run_id and r.get("attempt_id") == aid]:
                ledger.append({"ts": IO.now_iso(), "call_id": aid, "attempt_id": aid, "ledger_row_rule": "ledger-row-v2", "run_id": run_id, "phase": PHASE, "role": "I_prime3", "model": u["model"],
                               "status": "uncertain_interrupted", "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0, "cost_reserved_usd": u["reserved_usd"],
                               "output_tokens_reserved": u["reserved_output_tokens"], "billing_unknown": True, "note": "send interrupted in flight; held once at the reservation; not resent"})
        budget.mark_uncertain_reflected(aid, "row_appended_or_present")
    journal_append(base / "journal.jsonl", {"ev": "resume_reconcile", "result": {k: len(v) for k, v in rec.items()}})
    return rec


# ==================================================================================== checks（偽通信。送信しない）
class SimKill(BaseException):
    """送信の途中でプロセスが止まった状態の模擬（送信口の例外処理を通らない）。"""


def fake_http(fail=None, bad_json=None, length=None, completion_tokens=150, kill_at=None, wrong=None):
    """偽の http_fn。応答は、発話に対応する評価例の正解の証拠（wrong に挙げた発話は誤った証拠）。fail: {送信番号: 'timeout'|'500'|'401'}。"""
    by_text = {c["text"]: c for c in CS.all_cases()}
    st = {"n": 0, "sent": []}
    from plaza_backend.llm_client import APIError

    def http(url, headers, payload, timeout):
        st["n"] += 1
        n = st["n"]
        st["sent"].append(copy.deepcopy(payload))
        if "Authorization" in json.dumps(payload):
            raise AssertionError("auth leaked into payload")
        if kill_at is not None and n == kill_at:
            raise SimKill("killed in flight (rehearsal)")
        f = (fail or {}).get(n)
        if f == "timeout":
            raise TimeoutError("timed out (fake)")
        if f == "500":
            raise APIError("http_error", "HTTP 500 (fake)", status=500)
        if f == "401":
            raise APIError("http_error", "HTTP 401 (fake)", status=401)
        u = json.loads(payload["messages"][1]["content"])
        c = by_text[u["utterance"]]
        outp = (wrong or {}).get(c["key"]) or gold_output(c, c["gold"])
        content = json.dumps(outp, ensure_ascii=False)
        fr = "stop"
        if n in (bad_json or set()):
            content = "これはJSONではありません"
        if n in (length or set()):
            fr = "length"
        pt = IO.input_token_upper_bound(payload) // 3
        return {"id": f"fake-{uuid.uuid4().hex[:8]}", "model": payload["model"], "choices": [{"message": {"content": content}, "finish_reason": fr}],
                "usage": {"prompt_tokens": pt, "completion_tokens": completion_tokens, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 0}}}
    return http, st


def fake_approval(d, usd=6.0, attempts=260):
    a = {"approved_usd": usd, "approved_by": "free check (not an approval)", "approved_at": IO.now_iso(), "quote": "free check", "run_id_prefix": "fake-", "design_sha256": design_sha(),
         "ledger_at_approval_usd": 0.0, "absolute_ledger_cap_usd": usd, "max_attempts": attempts, "max_output_tokens_total": attempts * 1200, "model": MODEL_CFG["model"], "real": False}
    pth = d / "approval_fake.json"
    jdump(pth, a)
    return pth


def rehearsal(name, calls, http, usd=6.0, attempts=260, crash_after=None, resume_after_crash=False):
    from plaza_backend.config import load_config
    from plaza_backend.llm_client import Ledger
    d = D_CHECKS / name
    if d.exists():
        import shutil
        shutil.rmtree(d)
    ap = fake_approval(d, usd, attempts)
    ledger = Ledger(str(d / "ledger_fake.jsonl"), load_config()["api"])
    run_id = f"fake-{name}"
    old = {k: os.environ.get(k) for k in ("PLAZA_STEP2_REAL_API", "PLAZA_API_DISABLED")}
    os.environ["PLAZA_STEP2_REAL_API"] = run_id
    try:
        base = d / "run"
        hf = lambda: {"Content-Type": "application/json"}  # noqa: E731
        real, apj, budget, tf, log = make_runner(base, ap, run_id, ledger, http_fn=http, headers_fn=hf)
        out = {}
        try:
            out["first"] = run_core(base, calls, tf, budget, log, ledger, run_id, crash_after=crash_after)
        except (RuntimeError, SimKill) as e:
            out["first"] = {"crashed": f"{type(e).__name__}: {e}"}
            if resume_after_crash:
                real, apj, budget, tf, log = make_runner(base, ap, run_id, ledger, http_fn=http, headers_fn=hf, resume=True)
                out["reconcile"] = reconcile(budget, ledger, run_id, base)
                out["recovered"] = recover_incomplete(base)
                out["second"] = run_core(base, calls, tf, budget, log, ledger, run_id)
        out["budget"] = budget.summary()
        out["ledger_rows"] = len(ledger.records())
        out["ledger_cost"] = round(ledger.totals()["cost_usd"], 6)
        return out, base, ledger
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def cmd_checks(_a=None):
    """通信を無効にしたまま、履歴つき入力の生成 → 送信直前の本文 → 出力の検証 → 監査 → 記録 → 台帳 → 停止・再開 → 採点と下流評価 までを同じ経路で確認する。"""
    t0 = time.time()
    d0 = load(D_PROTO / "design.json")
    calls = [{"call_id": c["call_id"], "user": c["user"]} for c in d0["send_plan"]]
    regen = [{"call_id": c["call_id"], "user": c["user"]} for c in call_plan()]
    rep = {"c0_send_plan_regenerated_identical": {"pass": sha_obj(regen) == sha_obj(calls), "note": "固定した送信計画は、履歴つきの入力生成（ingest.build_payload）から作り直しても同じ"}}
    # 1) 全件の偽送信
    http, st = fake_http()
    out, base, ledger = rehearsal("c1_all", calls, http)
    sent_users = [json.loads(q["messages"][1]["content"]) for q in st["sent"]]
    rep["c1_all"] = {"calls": len(calls), "sent": len(st["sent"]), "ledger_rows": out["ledger_rows"], "budget": out["budget"], "audit_problems": sum(len(audit_user(u)) for u in sent_users),
                     "system_prompt_identical": all(q["messages"][0]["content"] == I3.SYSTEM_PROMPT for q in st["sent"]), "request_shape_keys": sorted(st["sent"][0]),
                     "model": st["sent"][0]["model"], "reasoning_effort": st["sent"][0].get("reasoning_effort"), "max_completion_tokens": st["sent"][0].get("max_completion_tokens"),
                     "response_format": st["sent"][0].get("response_format"), "n_messages": sorted({len(q["messages"]) for q in st["sent"]}), "images": 0, "user_keys": sorted(sent_users[0]),
                     "context_lengths": sorted({len(u["context"]) for u in sent_users}), "request_bytes_max": max(len(json.dumps(q["messages"], ensure_ascii=False).encode("utf-8")) for q in st["sent"])}
    r = rep["c1_all"]
    r["pass"] = (r["sent"] == 130 and r["audit_problems"] == 0 and out["ledger_rows"] == 130 and r["system_prompt_identical"] and r["model"] == "gpt-6.2-sol" and r["reasoning_effort"] == "low"
                 and r["max_completion_tokens"] == 1200 and r["response_format"] == {"type": "json_object"} and r["n_messages"] == [2] and min(r["context_lengths"]) >= 4
                 and sorted(r["request_shape_keys"]) == ["max_completion_tokens", "messages", "model", "reasoning_effort", "response_format"] and out["budget"]["committed_usd"] <= 6.0)
    rerun = run_core(base, calls, None, type("B", (), {"st": {"stopped": None}})(), None, ledger, "fake-c1_all")
    rep["c1b_rerun_sends_nothing"] = {"done_now": rerun["done_now"], "pass": rerun["done_now"] == 0 and len(st["sent"]) == 130, "note": "完了した run を再度実行しても、同じ呼び出しを送り直さない"}
    # 2) 失敗と再試行
    http, st = fake_http(fail={1: "timeout", 3: "500"}, bad_json={5, 7, 8}, length={10})
    out, base, ledger = rehearsal("c2_failures", calls[:9], http)
    outs = {q.stem: load(q) for q in (base / "support" / "outputs").glob("*.json")}
    pc = {k: {"attempts": [a["kind"] + (":" + a.get("transport_kind", "") if a["kind"] == "transport" else "") for a in v["attempts"]], "failure_class": v["failure_class"], "has_output": v["output"] is not None}
          for k, v in sorted(outs.items())}
    logs = [json.loads(l) for l in open(base / "support" / "calls.jsonl", encoding="utf-8")]
    rep["c2_failures"] = {"sent": len(st["sent"]), "budget": out["budget"], "per_call": pc, "call_log_rows": len(logs),
                          "first_failure_and_retry_both_saved": sum(1 for l in logs if l["call_id"] == "c003") == 2}
    rep["c2_failures"]["pass"] = (pc["c001"]["attempts"] == ["transport:timeout", "ok"] and pc["c002"]["attempts"] == ["transport:http_5xx", "ok"] and pc["c003"]["attempts"] == ["format_invalid", "ok"]
                                  and pc["c004"]["attempts"] == ["format_invalid", "format_invalid"] and pc["c004"]["failure_class"] == "format_invalid" and not pc["c004"]["has_output"]
                                  and pc["c005"]["attempts"] == ["ok"] and pc["c006"]["attempts"] == ["format_invalid", "ok"] and out["budget"]["held_usd"] > 0 and len(st["sent"]) == 14
                                  and rep["c2_failures"]["first_failure_and_retry_both_saved"] and len(logs) == 14)
    # 3) 予算停止
    http, st = fake_http()
    out, base, ledger = rehearsal("c3_budget_stop", calls, http, usd=0.10)
    rep["c3_budget_stop"] = {"sent": len(st["sent"]), "stopped": out["budget"]["stopped"], "first": {k: (len(v) if isinstance(v, list) else v) for k, v in out["first"].items()}, "committed_usd": out["budget"]["committed_usd"]}
    rep["c3_budget_stop"]["pass"] = bool(out["budget"]["stopped"]) and out["budget"]["committed_usd"] <= 0.10 + 1e-9 and len(st["sent"]) < 130
    http, st = fake_http()
    out, base, ledger = rehearsal("c3b_attempt_cap", calls, http, attempts=7)
    rep["c3b_attempt_cap"] = {"sent": len(st["sent"]), "stopped": (out["budget"]["stopped"] or {}).get("reason")}
    rep["c3b_attempt_cap"]["pass"] = len(st["sent"]) == 7 and rep["c3b_attempt_cap"]["stopped"] == "attempt_cap"
    # 4) 中断と再開
    http, st = fake_http()
    out, base, ledger = rehearsal("c4_resume", calls[:12], http, crash_after=5, resume_after_crash=True)
    rep["c4_resume"] = {"sent": len(st["sent"]), "first": out["first"], "reconcile": {k: len(v) for k, v in out.get("reconcile", {}).items()},
                        "second": {k: (len(v) if isinstance(v, list) else v) for k, v in out.get("second", {}).items()}, "budget": out["budget"], "ledger_rows": out["ledger_rows"]}
    rep["c4_resume"]["pass"] = len(st["sent"]) == 12 and out["budget"]["resumed"] == 1 and out["budget"]["attempts"] == 12 and out["ledger_rows"] == 12
    http, st = fake_http(kill_at=4)
    out, base, ledger = rehearsal("c4b_kill_in_flight", calls[:8], http, resume_after_crash=True)
    rows = ledger.records()
    rep["c4b_kill_in_flight"] = {"sent_payloads": len(st["sent"]), "first": out["first"], "reconcile": {k: len(v) for k, v in out.get("reconcile", {}).items()}, "recovered": out.get("recovered"),
                                 "ledger_rows": len(rows), "uncertain_rows": sum(1 for r in rows if r.get("status") == "uncertain_interrupted"), "held_usd": out["budget"]["held_usd"], "attempts": out["budget"]["attempts"]}
    rep["c4b_kill_in_flight"]["pass"] = (len(st["sent"]) == 8 and rep["c4b_kill_in_flight"]["uncertain_rows"] == 1 and out["budget"]["held_usd"] > 0 and out["budget"]["attempts"] == 8
                                         and out.get("recovered") == [{"call_id": "c004", "how": "not_resent"}])
    http, st = fake_http(fail={2: "401"})
    out, base, ledger = rehearsal("c4c_auth_abort", calls[:6], http)
    rep["c4c_auth_abort"] = {"sent": len(st["sent"]), "first": {k: (len(v) if isinstance(v, list) else v) for k, v in out["first"].items()}}
    rep["c4c_auth_abort"]["pass"] = len(st["sent"]) == 2 and bool(out["first"].get("aborted")) and len(out["first"]["not_run"]) == 4
    # 5) 上限の変更は再開時に拒否
    try:
        from plaza_backend.config import load_config
        from plaza_backend.llm_client import Ledger
        led = Ledger(str(D_CHECKS / "c4_resume" / "ledger_fake.jsonl"), load_config()["api"])
        IO.BudgetGuard(D_CHECKS / "c4_resume" / "run" / "budget" / "budget_state.json", dict(i3_caps(load(D_CHECKS / "c4_resume" / "approval_fake.json")), approved_usd=8.0), ledger_totals_fn=led.totals)
        rep["c5_caps_changed"] = {"pass": False}
    except IO.CapsChanged:
        rep["c5_caps_changed"] = {"pass": True, "note": "再開で上限・起点を変えると拒否"}
    # 6) 実送信口は承認記録なし・PLAZA_API_DISABLED=1 で作れない
    try:
        IO.ApprovalGatedChatTransport(D_PROTO / "approval_does_not_exist.json", "pw-i3-x", design_sha())
        rep["c6_gate"] = {"pass": False}
    except IO.NotApproved as e:
        rep["c6_gate"] = {"pass": True, "detail": str(e)[:200], "PLAZA_API_DISABLED": os.environ.get("PLAZA_API_DISABLED")}
    # 7) 正解の経路の確認（固定時の記録）と採点器の自己確認
    gp = load(D_EVAL / "gold_path_check.json")
    rep["c7_gold_path"] = {"n_cases": gp["n_cases"], "n_mismatch_cases": gp["n_mismatch_cases"], "n_gold_rejected": gp["n_gold_rejected_by_validation"], "scorer_not_exact": gp["scorer_self_check_not_exact"],
                           "pass": gp["n_cases"] == 80 and gp["n_mismatch_cases"] == 0 and gp["n_gold_rejected_by_validation"] == 0 and not gp["scorer_self_check_not_exact"]}
    # 8) 採点と下流評価の通し（偽の応答。正解どおりの出力と、わざと誤らせた出力）
    tx = {c["key"]: c["text"] for c in CS.all_cases()}       # 誤らせる出力の span は評価例の本文から引く（評価の発話をこのファイルに書き写さない）
    wrong = {"P01a": {"evidence": [ev3("importance_comparison", tx["P01a"], comparison=cmp3("seats", "lawn_area"), persistence="persistent")]},
             "P06b": {"evidence": [ev3("importance_comparison", tx["P06b"], comparison=cmp3("seats", "lawn_area"), persistence="persistent")]},
             "P21b": {"evidence": [ev3("acceptance", tx["P21b"], persistence="this_proposal", proposal_ref=CUR)]},
             "P23a": {"evidence": [ev3("hold", tx["P23a"], persistence="this_proposal", proposal_ref=CUR)]},
             "P14a": {"evidence": [ev3("op_request", tx["P14a"], item="bench_count", direction="-", quantity=qty(2, "台", "delta"), persistence="this_turn")]},
             "P11b": {"evidence": [ev3("op_request", tx["P11b"], item="bench_count", direction="+", quantity=qty(1, "台", "delta"), persistence="this_turn")]}}
    http, st = fake_http(wrong=wrong, bad_json={1, 2})
    out, base, ledger = rehearsal("c8_score_rehearsal", calls, http)
    sc = score_run(base, write_to=D_CHECKS / "c8_score_rehearsal" / "score")
    s1 = sc["summary"]
    rep["c8_score_rehearsal"] = {"injected_wrong": sorted(wrong), "technical_failures": s1["technical_failure_cases"], "new50_first": {k: s1["new50_first"][k] for k in ("n", "acceptable", "state_ok", "weights_differ_from_gold_path",
                                                                                                                                                                  "records_differ_from_gold_path")},
                                 "selection": s1["selection"], "termination": s1["termination"], "pairs_pass": s1["pairs"]["n_pass"], "pairs_pass_strict": s1["pairs"]["n_pass_strict"], "wrong_detected": {k: sc["by_case_first"][k]["state_ok"] is None for k in wrong},
                                 "note": "偽の応答（正解どおり＋6件の誤り＋1件の技術失敗）で、採点と下流評価の処理が、誤りを検出して数えることの確認。実LLMの成績ではない"}
    r8 = rep["c8_score_rehearsal"]
    r8["pass"] = (all(r8["wrong_detected"].values()) and len(r8["technical_failures"]) == 1 and r8["termination"]["false_consensus"] == ["P21b"] and r8["termination"]["missed_consensus"] == ["P23a"]
                  and r8["new50_first"]["state_ok"] == r8["new50_first"]["n"] - len(wrong) - sum(1 for k in r8["technical_failures"] if k.startswith("P") and "#" not in k and k not in wrong)
                  and r8["selection"]["n_changed_any_mode"] >= 2 and r8["pairs_pass_strict"] == 25 - len({k[:3] for k in wrong}) and r8["pairs_pass"] == 20)
    r8["pair_rule_finding"] = "P14a の誤らせた出力（番号を数量にした出力）は検証で止まり、何も適用されない。事前固定の組の規則（contrast・invariant の鍵）では、別解（未対応として保持）の鍵と一致して pass になる。期待状態の全ての鍵で見る厳しい数え方（pass_strict）では不合格。両方を報告する"
    rep["all_pass"] = all(v.get("pass") for v in rep.values() if isinstance(v, dict))
    rep["elapsed_sec"] = round(time.time() - t0, 1)
    jdump(D_CHECKS / "checks_summary.json", rep)
    print(json.dumps({k: (v.get("pass") if isinstance(v, dict) else v) for k, v in rep.items()}, ensure_ascii=False))
    if not rep["all_pass"]:
        print(json.dumps({k: v for k, v in rep.items() if isinstance(v, dict) and not v.get("pass")}, ensure_ascii=False, indent=1)[:3000])


# ==================================================================================== approve・real
def cmd_approve(a):
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    cfg = load_config()
    led = Ledger(ledger_path(cfg), cfg["api"])
    t = led.totals()
    quote = PROTO / "request_pw_v5_2026-12-15.md"
    est = load(D_PROTO / "estimate.json")
    chk = load(D_CHECKS / "checks_summary.json")
    d = load(D_PROTO / "design.json")
    if not chk.get("all_pass"):
        raise SystemExit("free checks did not all pass; not writing an approval record")
    if est["typical_usd"] > CAPS_PLAN["approved_usd"] or est["realistic_worst_all_260_attempts_cap_out_usd"] > CAPS_PLAN["approved_usd"] or est["typical_usd"] >= 30:
        raise SystemExit("estimate exceeds the stop cap; not writing an approval record")
    if d["n_items"] != {"existing30": 30, "new50": 50, "pairs": 25, "calls": 130} or d["model_cfg"] != MODEL_CFG:
        raise SystemExit("design does not match the authorized target; not writing an approval record")
    ap = {"approved_usd": CAPS_PLAN["approved_usd"],
          "approved_by": "user (delegation: runs under 30 USD; the I′ extraction diagnosis conditionally authorized in the request of 2026-12-15 pasted into Claude Code, section 6)",
          "approved_at": IO.now_iso(), "quote": rel(quote), "quote_sha256": file_sha(quote),
          "delegation_ref": "doc/research/spatial_consensus/decisions_and_open_questions.md#pw-api-delegation",
          "delegation_terms": "一度の実施で30米ドル以上が見込まれる場合は本人に事前確認。未満は委任範囲で必要性を判断し、対象・上限・再試行・台帳起点を実行単位で記録する。分割による回避や旧残額の流用はしない。"
                              "今回の依頼は I′ 新版の抽出診断だけを条件付きで実行可能とする（無料確認に合格し、対象・予算・情報境界が一致すれば再確認なしで実行）",
          "authorized_target": {"existing30_x1": 30, "new50_x2": 100, "logical_calls": 130, "use": "I′ の公開発話からの証拠抽出", "model": "gpt-6.2-sol", "reasoning_effort": "low",
                                "input": "標準のテキスト", "output": "JSON", "images": 0, "max_attempts_per_call": 2, "max_attempts": 260, "per_attempt_output_cap": 1200,
                                "max_output_tokens_total": 312000, "stop_cap_usd": 6.00},
          "run_id_prefix": "pw-i3-", "run_id": a.run_id, "design_sha256": design_sha(), "gold_sha256": d["gold_sha256"], "system_prompt_sha256": d["system_prompt_sha256"],
          "analysis_script_sha256": {"analysis/spatial_step2_pw_v5.py": file_sha(HERE / "spatial_step2_pw_v5.py"), "analysis/spatial_step2_pw_v5_cases.py": file_sha(HERE / "spatial_step2_pw_v5_cases.py")},
          "version": PW5_VERSION, "iprime_version": I3.IPRIME3_VERSION,
          "ledger_at_approval_usd": round(t["cost_usd"], 6), "ledger_rows_at_approval": len(led.records()), "absolute_ledger_cap_usd": round(t["cost_usd"] + CAPS_PLAN["approved_usd"], 6),
          "max_attempts": CAPS_PLAN["max_attempts"], "max_output_tokens_total": CAPS_PLAN["max_output_tokens_total"], "logical_calls": CAPS_PLAN["logical_calls"], "attempts_per_logical_call": 2,
          "model": MODEL_CFG["model"], "model_cfg": MODEL_CFG, "prices_per_1m_used": PRICES_I3["gpt-6.2-sol"], "pricing_rule": PRICING_RULE, "real": True,
          "old_budget_not_reused": True, "resume_does_not_raise_caps": True, "retry_policy": RETRY_POLICY,
          "estimate_ref": rel(D_PROTO / "estimate.json"),
          "estimate": {k: est[k] for k in ("request_assumption_usd", "typical_usd", "realistic_worst_all_260_attempts_cap_out_usd", "strict_bound_all_260_attempts_bytes_ub_cap_out_usd")},
          "estimate_vs_cap": "試算は見込みで、実際の停止上限は approved_usd（$6.00）・max_attempts（260）・max_output_tokens_total（312,000）",
          "checks_ref": rel(D_CHECKS / "checks_summary.json"), "checks_all_pass": True, "boundary": d["boundary"],
          "not_included": ["本人役の実LLM対話", "R2", "配置案の生成器", "評価役・画像LLMジャッジ", "新しい比較方式", "人の実験", "追加モデル", "画像の送信", "6米ドルを超える実行", "対象の追加・反復の追加"]}
    pth = D_PROTO / f"approval_i3_{a.run_id}.json"
    if pth.exists():
        raise SystemExit(f"{pth} exists; not overwriting")
    jdump(pth, ap)
    print(json.dumps({k: ap[k] for k in ("run_id", "design_sha256", "ledger_at_approval_usd", "ledger_rows_at_approval", "absolute_ledger_cap_usd", "approved_usd")}, ensure_ascii=False))


def cmd_real(a):
    from plaza_backend.config import ledger_path, load_config
    from plaza_backend.llm_client import Ledger
    cfg = load_config()
    ledger = Ledger(ledger_path(cfg), cfg["api"])
    base = D_RUNS / a.run_id
    ap_path = D_PROTO / f"approval_i3_{a.run_id}.json"
    d = load(D_PROTO / "design.json")
    calls = [{"call_id": c["call_id"], "user": c["user"]} for c in d["send_plan"]]
    if d["system_prompt"] != I3.SYSTEM_PROMPT or d["model_cfg"] != MODEL_CFG:
        raise SystemExit("design does not match the code (prompt / model); not sending")
    try:
        real, ap, budget, tf, log = make_runner(base, ap_path, a.run_id, ledger, resume=a.resume)
    except IO.NotApproved as e:
        raise SystemExit(f"not approved: {e}")
    env = {"command": " ".join(sys.argv), "run_id": a.run_id, "approval_file": str(ap_path.name), "approval_sha256": file_sha(ap_path), "design_sha256": design_sha(),
           "ledger_at_start_of_process": round(ledger.totals()["cost_usd"], 6), "ledger_rows_at_start_of_process": len(ledger.records()), "resume": a.resume, "at": IO.now_iso(),
           "transport": real.name, "endpoint": real.endpoint, "PLAZA_API_DISABLED": os.environ.get("PLAZA_API_DISABLED")}
    jdump(base / f"env{'_resume_' + time.strftime('%H%M%S') if a.resume else ''}.json", env)
    if a.resume:
        rc = reconcile(budget, ledger, a.run_id, base)
        rv = recover_incomplete(base)
        jdump(base / f"resume_{time.strftime('%H%M%S')}.json", {"reconcile": rc, "recovered": rv})
    t0 = time.time()
    res = run_core(base, calls, tf, budget, log, ledger, a.run_id)
    res.update(run_id=a.run_id, elapsed_sec=round(time.time() - t0, 1), budget=budget.summary(), ledger_rows_for_run=sum(1 for r in ledger.records() if r.get("run_id") == a.run_id),
               ledger_cost_for_run=round(sum((r.get("cost_usd") or 0) + (r.get("cost_reserved_usd") or 0) for r in ledger.records() if r.get("run_id") == a.run_id), 6),
               ledger_total_after=round(ledger.totals()["cost_usd"], 6))
    jdump(base / f"run_result{'_resume' if a.resume else ''}.json", res)
    print(json.dumps({k: res[k] for k in ("done_now", "stopped", "elapsed_sec", "ledger_rows_for_run", "ledger_cost_for_run", "ledger_total_after")} | {"not_run": len(res["not_run"])}, ensure_ascii=False))


# ==================================================================================== §5 採点と下流評価（評価側）
REC_KEYS = ("ch", "wishes", "held", "cmp", "suff_now", "tol", "conc", "floor", "emph", "pendp", "d_clar", "d_unsup")
W_KEYS = ("wB_now", "wE_now", "wB_next", "wE_next")
GOAL_KEYS = ("goals_now", "goals_held", "restore")
NEXT_KEYS = ("wB_next", "wE_next", "suff_next", "goals_next", "situ_next")
RX_KEYS = ("reaction", "reaction_target")
ALL_CMP_KEYS = tuple(dict.fromkeys(REC_KEYS + W_KEYS + GOAL_KEYS + NEXT_KEYS + RX_KEYS + ("terminate", "situ_now")))
CMP_T = ("importance_comparison", "situational_priority")


def _diff(a, b, keys):
    return [k for k in keys if a.get(k) != b.get(k)]


def _ev_signature(evidence, cx, base):
    out = []
    for e in evidence or []:
        if not isinstance(e, dict):
            out.append(("?",))
            continue
        e = dict(copy.deepcopy(I3.EMPTY), **{k: v for k, v in e.items() if k in I3.ALLOWED_KEYS})
        c, q, r = e.get("comparison") or {}, e.get("quantity") or {}, e.get("restore") or {}
        out.append((e.get("type"), e.get("item"), e.get("direction"), _scope_class(e.get("scope")), (q.get("value"), q.get("unit"), q.get("mode")), e.get("persistence"),
                    (c.get("preferred"), c.get("over")), r.get("aspect"), _resolve_ref(e, cx, base) if e.get("type") in REACTION_T + ("restore_request",) else None, bool(e.get("object_id_text"))))
    return sorted(out, key=str)


def _form_diag(case, evidence):
    """比較の形ごとの診断（別解で exact になったかとは別に数える）。"""
    f = case.get("form")
    if not f:
        return None
    pred = [e for e in (evidence or []) if isinstance(e, dict) and e.get("type") in CMP_T]
    conc = [e for e in (evidence or []) if isinstance(e, dict) and e.get("type") == "conditional_concession"]
    if f == "insufficient":
        return {"form": f, "comparison_extracted": bool(pred), "extracted_types": [e["type"] for e in pred], "concession_extracted": bool(conc),
                "persistent_weight_evidence_created": any(e["type"] == "importance_comparison" and e.get("persistence") == "persistent" for e in pred)}
    g = next(x for x in case["gold"] if x["type"] in CMP_T)
    gc = g["comparison"]
    same = [e for e in pred if {(e.get("comparison") or {}).get("preferred"), (e.get("comparison") or {}).get("over")} == {gc["preferred"], gc["over"]}]
    ok_dir = [e for e in same if (e["comparison"].get("preferred"), e["comparison"].get("over")) == (gc["preferred"], gc["over"])]
    gp = "this_turn" if g["type"] == "situational_priority" else g.get("persistence", "persistent")
    e0 = (ok_dir or same or [None])[0]
    pp = None if e0 is None else ("this_turn" if e0["type"] == "situational_priority" else e0.get("persistence"))
    return {"form": f, "comparison_extracted": bool(same), "direction_ok": bool(ok_dir), "reversed": bool(same) and not ok_dir, "gold_persistence": gp, "pred_persistence": pp,
            "persistence_ok": bool(ok_dir) and pp == gp, "usable_for_persistent_update_gold": gp == "persistent", "usable_for_persistent_update_pred": pp == "persistent",
            "pred_form": None if e0 is None else (e0.get("comparison") or {}).get("form"), "form_ok": e0 is not None and (e0.get("comparison") or {}).get("form") == f,
            "read_as_concession_instead": not same and bool(conc)}


def layout_compare(case, llm_res, mode, chosen_gold, chosen_llm, gold_interp):
    """正解の経路と出力の経路で選択が違った時の、共通の評価基準での比較（評価側だけ。支援側へ戻さない）。"""
    ctx = contexts()[case["ctx"]]
    cx = ctx["cx"]
    g = case["gold"] if gold_interp == "primary" else case["alts"][int(gold_interp[3:]) - 1]["gold"]
    gres = run_case(case["ctx"], case["speaker"], case["text"], gold_output(case, g), case["pre"], select=True)
    sd, cands, base_cand, store = _score_detail(case["ctx"], gres["event_log"])
    by = {c["cand_id"]: c for c in cands}
    cg, cl = by[chosen_gold], by[chosen_llm]
    pms = sd[mode][1]
    og = store.op_goals_active(ctx["base"])
    r = S5.score5(cx["ev"], [base_cand, cg] + ([cl] if cl is not cg else []), pms, og, base_cand, {"tie_rule": ctx["settings"]["tie_rule"]})
    ref = {cid: {"U": {q: v["U"] for q, v in r["by_id"][cid]["per_person"].items()}, "F": r["by_id"][cid]["F"], "F+M": r["by_id"][cid]["total"], "op_unmet": r["by_id"][cid]["op_unmet"]}
           for cid in {base_cand["cand_id"], chosen_gold, chosen_llm}}
    wishes = []
    for q in ctx["persons"]:
        m = store.person_model(q, mode, ctx["base"])
        for item, subs in sorted(m["subs"].items()):
            for sb in subs:
                vb, vg, vl = (cx["ev"].value(c, item, sb["scope"]) for c in (base_cand, cg, cl))
                wishes.append({"person": q, "item": item, "scope": sb["scope_key"], "base_P001": vb, "gold_path": vg, "llm_path": vl,
                               "gold_vs_base": "improved" if vg > vb else "worse" if vg < vb else "same", "llm_vs_base": "improved" if vl > vb else "worse" if vl < vb else "same",
                               "llm_vs_gold": "higher" if vl > vg else "lower" if vl < vg else "same"})
        for h in m["held"]:
            wishes.append({"person": q, "item": h["item"], "scope": h["scope_key"], "held": True, "note": "範囲が未確定で保留中。達成・維持に数えない"})
    truths = V3.lsite_truths(ctx["settings"]["norm"])
    sim = {nm: {q: V4.sim_detail(c["features"], truths[q])["U"] for q in ctx["persons"]} for nm, c in (("base_P001", base_cand), ("gold_path", cg), ("llm_path", cl))}
    return {"mode": mode, "gold_interpretation": gold_interp, "chosen": {"gold_path": chosen_gold, "llm_path": chosen_llm},
            "ops": {"gold_path": P3.ops_text(cg["ops"]), "llm_path": P3.ops_text(cl["ops"])},
            "features": {"base_P001": {k: base_cand["features"][k] for k in FEATS}, "gold_path": {k: cg["features"][k] for k in FEATS}, "llm_path": {k: cl["features"][k] for k in FEATS}},
            "public_wishes_common": wishes,
            "reference_model": {"what": "正解の経路の記録から作った、同じ方式の人物モデル（重み・十分水準・操作目標）で両方の配置を再評価した値。設定値であり、本人の真の重み・十分水準ではない",
                                "weights": {q: pms[q]["weights"] for q in ctx["persons"]}, "values": ref},
            "internal_estimated": {"gold_path": {"U": gres["round"]["selection"][mode]["U_chosen"], "F": gres["round"]["selection"][mode]["F_chosen"]},
                                   "llm_path": {"U": llm_res["round"]["selection"][mode]["U_chosen"], "F": llm_res["round"]["selection"][mode]["F_chosen"]},
                                   "note": "各経路が自分の記録の重みで出した値。経路が違うと重みが違うので、この二つの大小で配置の優劣を言わない"},
            "simulated_utility_evaluator_only": {"values": sim, "consistency": "既存の模擬設定（LSITE_TRUTHS。PA: 芝生 0.7・座席 0.3、PB: 木陰 0.4・イベント 0.4・座席 0.2）は発話ごとに変えていない。"
                                                 "発話の優先の向き・範囲・十分水準と整合しない場合がある（例: 座席優先の発話と芝生 0.7）。この値から本人の満足は結論しない"}}


def eval_call(case, out):
    ctx = contexts()[case["ctx"]]
    cx = ctx["cx"]
    row = {"case": case["key"], "set": case["set"], "group": case.get("group"), "pair": case.get("pair"), "cat": case["cat"]}
    if out is None:
        return dict(row, status="not_run")
    if out.get("output") is None:
        res = run_case(case["ctx"], case["speaker"], case["text"], None, case["pre"], fail=out.get("failure_class") or "technical_failure", select=bool(case.get("select")), source="iprime_llm")
        row.update(status="technical_failure", failure_class=out.get("failure_class"), attempts=[a.get("kind") for a in out.get("attempts") or []], evidence=None)
        ev_score = None
    else:
        evidence = out["output"]["evidence"]
        res = run_case(case["ctx"], case["speaker"], case["text"], out["output"], case["pre"], select=bool(case.get("select")), source="iprime_llm")
        v = res["validation"]
        ev_score = score_evidence(case, evidence, cx)
        row.update(status="ok", attempts=[a.get("kind") for a in out.get("attempts") or []], evidence=evidence, n_evidence=len(evidence),
                   validation={"ok": v["ok"], "n_rejected": len(v["rejected"]), "error_codes": sorted({e.split(":")[0] for x in v["rejected"] for e in x["errors"]} | {e.split(":")[0] for e in v["output_errors"]}),
                               "errors": [e for x in v["rejected"] for e in x["errors"]] + v["output_errors"], "warnings": [w["warning"].split(":")[0] for w in v["warnings"]]},
                   evidence_score=ev_score, signature=_ev_signature(evidence, cx, ctx["base"]), form_diag=_form_diag(case, evidence))
    o = res["outcome"]
    name, mism = state_ok(case, o)
    gp = load(D_EVAL / "gold_path_check.json")["by_case"][case["key"]]
    ref_name = name if name else (ev_score["interpretation"] if ev_score and ev_score["acceptable"] else "primary")
    g = gp[ref_name]["outcome"]
    row.update(outcome=copy.deepcopy(o), state_ok=name, state_mismatch_vs_primary=mism,
               compared_gold_interpretation=ref_name, events=[{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "scope": ((e.get("target") or {}).get("scope") or {}).get("kind") or "site",
                                                                "scope_label": ((e.get("target") or {}).get("scope") or {}).get("label"), "direction": e.get("direction"), "usable": e.get("usable"),
                                                                "comparison": e.get("comparison"), "valid": (e.get("valid") or {}).get("scope"), "reaction": e.get("reaction"),
                                                                "proposal_id": (e.get("target") or {}).get("proposal_id"), "unresolved": e.get("unresolved_parts")} for e in res["events"]],
               differs={"records": _diff(o, g, REC_KEYS), "weights": _diff(o, g, W_KEYS), "goals": _diff(o, g, GOAL_KEYS), "next_turn": _diff(o, g, NEXT_KEYS), "reaction": _diff(o, g, RX_KEYS),
                        "terminate": _diff(o, g, ("terminate",))})
    if case.get("select") and o.get("chosen"):
        ch_g = g.get("chosen")
        dm = [m for m in MODES if o["chosen"][m] != ch_g[m]]
        row["selection"] = {"llm_path": o["chosen"], "gold_path": ch_g, "modes_differ": dm, "features_llm": o["chosen_features"], "features_gold": g.get("chosen_features"),
                            "same_candidate_set": o["cands"] == g.get("cands") and o["cands"]["n"] == 340}
        if dm:
            row["selection"]["layout_compare"] = {m: layout_compare(case, res, m, ch_g[m], o["chosen"][m], ref_name) for m in dm}
    if case.get("term"):
        gt = gp["primary"]["outcome"]["terminate"]
        row["termination"] = {"expected": case["expect"].get("terminate", gt), "gold_path": gt, "llm_path": o["terminate"], "llm_reaction": o["reaction"], "basis_other": o["other_reaction"],
                              "false_consensus": (not gt) and o["terminate"], "missed_consensus": gt and not o["terminate"]}
    # どの段階の誤りか
    if row["status"] == "technical_failure":
        stage = "technical_failure"
    elif name:
        stage = "none" if ev_score["acceptable"] else "extraction_differs_but_state_equivalent"
    elif not ev_score["acceptable"]:
        stage = "llm_extraction" + ("+validation_rejection" if not row["validation"]["ok"] else "")
    elif not row["validation"]["ok"]:
        stage = "validation_rejection"
    else:
        stage = "conversion_or_application"
    row["error_stage"] = stage
    return row


def _agg(rows):
    ok = [r for r in rows if r["status"] == "ok"]
    fe = {}
    for r in ok:
        for f in r["evidence_score"]["field_errors"]:
            fe[f] = fe.get(f, 0) + 1
    st = {}
    for r in rows:
        st[r.get("error_stage", r["status"])] = st.get(r.get("error_stage", r["status"]), 0) + 1
    val = {}
    for r in ok:
        for c in r["validation"]["error_codes"]:
            val[c] = val.get(c, 0) + 1
    ev_done = [r for r in rows if r["status"] in ("ok", "technical_failure")]
    return {"n": len(rows), "status": {k: sum(1 for r in rows if r["status"] == k) for k in ("ok", "technical_failure", "not_run")},
            "exact_primary": sum(1 for r in ok if r["evidence_score"]["primary"]["exact"]), "acceptable": sum(1 for r in ok if r["evidence_score"]["acceptable"]),
            "acceptable_via_alt": sum(1 for r in ok if r["evidence_score"]["acceptable"] and r["evidence_score"]["interpretation"] != "primary"),
            "partial": sum(1 for r in ok if r["evidence_score"]["partial"]), "with_missing": sum(1 for r in ok if r["evidence_score"]["n_missing"]),
            "with_extra": sum(1 for r in ok if r["evidence_score"]["n_extra"]), "with_forbidden": sum(1 for r in ok if r["evidence_score"]["n_forbidden"]),
            "with_type_error": sum(1 for r in ok if r["evidence_score"]["n_type_error"]), "with_reversed": sum(1 for r in ok if r["evidence_score"]["reversed"]), "field_errors": fe,
            "validation_rejected_cases": sum(1 for r in ok if not r["validation"]["ok"]), "validation_error_codes": val,
            "state_ok": sum(1 for r in ev_done if r["state_ok"]), "state_ok_via_alt": sum(1 for r in ev_done if r["state_ok"] and r["state_ok"] != "primary"),
            "records_differ_from_gold_path": sum(1 for r in ev_done if r["differs"]["records"]), "weights_differ_from_gold_path": sum(1 for r in ev_done if r["differs"]["weights"]),
            "weights_now_differ": sum(1 for r in ev_done if set(r["differs"]["weights"]) & {"wB_now", "wE_now"}), "weights_next_only_differ": sum(1 for r in ev_done if r["differs"]["weights"] and not set(r["differs"]["weights"]) & {"wB_now", "wE_now"}),
            "goals_differ_from_gold_path": sum(1 for r in ev_done if r["differs"]["goals"]), "next_turn_differ_from_gold_path": sum(1 for r in ev_done if r["differs"]["next_turn"]),
            "reaction_differ_from_gold_path": sum(1 for r in ev_done if r["differs"]["reaction"]), "error_stage": st}


def score_run(base, write_to=None):
    t0 = time.time()
    cases = {c["key"]: c for c in CS.all_cases()}
    cmap = load(D_EVAL / "call_map.json")
    rows = {}
    for cid, m in sorted(cmap.items()):
        f = base / "support" / "outputs" / f"{cid}.json"
        rows[(m["case"], m["rep"])] = dict(eval_call(cases[m["case"]], load(f) if f.exists() else None), call_id=cid, rep=m["rep"])
    first = {k: r for (k, rep), r in rows.items() if rep == 1}
    second = {k: r for (k, rep), r in rows.items() if rep == 2}
    ex = [r for r in first.values() if r["set"] == "existing30"]
    n1 = [r for r in first.values() if r["set"] == "new50"]
    n2 = list(second.values())
    # 対照組
    pairs = []
    for p in CS.PAIRS:
        a, b = first[p["pair"] + "a"], first[p["pair"] + "b"]
        det = {}
        for side, r in (("a", a), ("b", b)):
            c = cases[p["pair"] + side]
            if r["status"] != "ok":
                det[side] = {"ok": False, "why": r["status"]}
                continue
            best = None
            for name, exp in expects_of(c):
                bad = [k for k in p["contrast"] + p["invariant"] if k in exp and r["outcome"].get(k) != exp[k]]
                if best is None or len(bad) < len(best[1]):
                    best = (name, bad)
            det[side] = {"ok": not best[1], "interpretation": best[0], "mismatch": best[1], "evidence_acceptable": r["evidence_score"]["acceptable"]}
        pairs.append({"pair": p["pair"], "group": p["group"], "theme": p["theme"], "contrast": p["contrast"], "invariant": p["invariant"], "a": det["a"], "b": det["b"], "pass": det["a"]["ok"] and det["b"]["ok"],
                      "pass_strict": bool(det["a"]["ok"] and det["b"]["ok"] and a.get("state_ok") and b.get("state_ok")),
                      "both_evidence_acceptable": bool(det["a"].get("evidence_acceptable") and det["b"].get("evidence_acceptable"))})
    # 反復の一貫性
    rep = {"n": 0, "evidence_same": 0, "state_same": 0, "both_ok": 0, "inconsistent": []}
    for k, r1 in first.items():
        if r1["set"] != "new50":
            continue
        r2 = second.get(k)
        rep["n"] += 1
        if r2 is None or r1["status"] != "ok" or r2["status"] != "ok":
            rep["inconsistent"].append({"case": k, "why": f"{r1['status']}/{None if r2 is None else r2['status']}"})
            continue
        rep["both_ok"] += 1
        es = r1["signature"] == r2["signature"]
        ss = not _diff(r1["outcome"], r2["outcome"], ALL_CMP_KEYS) and r1["outcome"].get("chosen") == r2["outcome"].get("chosen")
        rep["evidence_same"] += int(es)
        rep["state_same"] += int(ss)
        if not (es and ss):
            rep["inconsistent"].append({"case": k, "evidence_same": es, "state_same": ss, "state_diff_keys": _diff(r1["outcome"], r2["outcome"], ALL_CMP_KEYS),
                                        "acceptable": [r1["evidence_score"]["acceptable"], r2["evidence_score"]["acceptable"]], "state_ok": [r1["state_ok"], r2["state_ok"]]})
    # 比較の形
    forms = {}
    for r in list(first.values()):
        fd = r.get("form_diag")
        if fd:
            forms.setdefault(fd["form"], []).append(dict(fd, case=r["case"], set=r["set"]))
    form_tab = {}
    for f, lst in forms.items():
        if f == "insufficient":
            form_tab[f] = {"n": len(lst), "comparison_extracted": sum(1 for x in lst if x["comparison_extracted"]), "persistent_weight_evidence_created": sum(1 for x in lst if x["persistent_weight_evidence_created"]),
                           "cases": lst}
        else:
            form_tab[f] = {"n": len(lst), "comparison_extracted": sum(1 for x in lst if x["comparison_extracted"]), "direction_ok": sum(1 for x in lst if x["direction_ok"]),
                           "reversed": sum(1 for x in lst if x["reversed"]), "persistence_ok": sum(1 for x in lst if x["persistence_ok"]), "form_label_ok": sum(1 for x in lst if x["form_ok"]),
                           "read_as_concession_instead": sum(1 for x in lst if x["read_as_concession_instead"]),
                           "persistence_confusion": {f"{g}->{pr}": sum(1 for x in lst if x["gold_persistence"] == g and x["pred_persistence"] == pr) for g in ("persistent", "this_turn", "unknown")
                                                     for pr in ("persistent", "this_turn", "unknown", None) if any(x["gold_persistence"] == g and x["pred_persistence"] == pr for x in lst)},
                           "cases": lst}
    # 選択・終了
    sel = [r for r in first.values() if r.get("selection")]
    des = [k for k, c in cases.items() if c.get("select")]
    sel_sum = {"designated": len(des), "evaluated": len(sel), "not_evaluated": sorted(set(des) - {r["case"] for r in sel}),
               "same_candidate_set_all": all(r["selection"]["same_candidate_set"] for r in sel), "n_changed_any_mode": sum(1 for r in sel if r["selection"]["modes_differ"]),
               "changed_by_mode": {m: sum(1 for r in sel if m in r["selection"]["modes_differ"]) for m in MODES},
               "changed_cases": {r["case"]: {"modes": r["selection"]["modes_differ"], "llm_path": r["selection"]["llm_path"], "gold_path": r["selection"]["gold_path"], "error_stage": r["error_stage"]}
                                 for r in sel if r["selection"]["modes_differ"]},
               "records_or_weights_differ_but_same_selection": sorted(r["case"] for r in sel if not r["selection"]["modes_differ"] and (r["differs"]["records"] or r["differs"]["weights"] or r["differs"]["goals"])),
               "public_wish_effects": {r["case"]: {m: [w for w in lc["public_wishes_common"] if not w.get("held") and w["llm_vs_gold"] != "same"] for m, lc in r["selection"]["layout_compare"].items()}
                                       for r in sel if r["selection"].get("layout_compare")}}
    term = [r for r in first.values() if r.get("termination")]
    term_sum = {"designated": len([k for k, c in cases.items() if c.get("term")]), "evaluated": len(term), "correct": sum(1 for r in term if r["termination"]["llm_path"] == r["termination"]["gold_path"]),
                "false_consensus": sorted(r["case"] for r in term if r["termination"]["false_consensus"]), "missed_consensus": sorted(r["case"] for r in term if r["termination"]["missed_consensus"]),
                "reaction_status_differs": sorted(r["case"] for r in term if r["differs"]["reaction"]),
                "rows": {r["case"]: r["termination"] for r in term}}
    by_group = {str(g): _agg([r for r in n1 if r["group"] == g]) for g in CS.GROUPS}
    by_cat = {c: _agg([r for r in ex if r["cat"] == c]) for c in sorted({r["cat"] for r in ex})}
    nxt = [k for k, c in cases.items() if any(x.endswith("_next") for x in c["expect"])]
    summ = {"existing30": _agg(ex), "new50_first": _agg(n1), "new50_second": _agg(n2), "new50_first_by_group": by_group, "existing30_by_category": by_cat,
            "pairs": {"n": len(pairs), "n_pass": sum(1 for x in pairs if x["pass"]), "n_pass_strict": sum(1 for x in pairs if x["pass_strict"]),
                      "strict_note": "pass＝事前固定の規則（contrast と invariant の鍵が期待状態と一致）。pass_strict＝それに加えて、両方の発話で期待状態に書いた全ての鍵が一致（送信前の通し確認で、"
                                     "検証で止まって何も適用されなかった出力が、別解の contrast の鍵とは一致して pass になる場合を見つけたので、送信前に足した厳しい方の数え方）",
                      "failed_strict": [x["pair"] for x in pairs if not x["pass_strict"]], "n_both_evidence_acceptable": sum(1 for x in pairs if x["both_evidence_acceptable"]),
                      "pass_by_group": {str(g): sum(1 for x in pairs if x["group"] == g and x["pass"]) for g in CS.GROUPS}, "failed": [x["pair"] for x in pairs if not x["pass"]]},
            "repeat_consistency": rep, "comparison_forms": {f: {k: v for k, v in t.items() if k != "cases"} for f, t in form_tab.items()}, "selection": sel_sum, "termination": term_sum,
            "persistence_next_turn": {"designated": len(nxt), "next_turn_differs_from_gold_path": sorted(k for k in nxt if first[k]["status"] != "not_run" and first[k]["differs"]["next_turn"]),
                                      "now_same_next_differs": sorted(k for k in nxt if first[k]["status"] != "not_run" and first[k]["differs"]["next_turn"] and not set(first[k]["differs"]["weights"]) & {"wB_now", "wE_now"}
                                                                      and not first[k]["differs"]["goals"])},
            "technical_failure_cases": sorted(f"{k}#{rep_}" if rep_ == 2 else k for (k, rep_), r in rows.items() if r["status"] == "technical_failure"),
            "not_run_calls": sorted(r["call_id"] for r in rows.values() if r["status"] == "not_run"),
            "retries": sum(1 for r in rows.values() if len(r.get("attempts") or []) > 1), "elapsed_sec": round(time.time() - t0, 1)}
    res = {"summary": summ, "pairs": pairs, "comparison_forms": form_tab, "by_case_first": first, "by_case_second": second}
    if write_to is not None:
        jdump(write_to / "score_summary.json", summ)
        jdump(write_to / "score_pairs.json", pairs)
        jdump(write_to / "score_comparison_forms.json", form_tab)
        jdump(write_to / "score_by_call.json", {f"{k}#{rep_}": r for (k, rep_), r in sorted(rows.items())})
    return res


def cmd_score(a):
    base = D_RUNS / a.run_id
    res = score_run(base, write_to=base / "evaluator_only")
    s1 = res["summary"]
    print(json.dumps({k: s1[k] for k in ("existing30", "new50_first", "new50_second")}, ensure_ascii=False, indent=1)[:6000])
    print(json.dumps({k: s1[k] for k in ("pairs", "repeat_consistency", "comparison_forms", "persistence_next_turn", "technical_failure_cases", "not_run_calls", "retries")}, ensure_ascii=False, indent=1)[:6000])
    print(json.dumps({"selection": {k: v for k, v in s1["selection"].items() if k != "public_wish_effects"}, "termination": {k: v for k, v in s1["termination"].items() if k != "rows"}}, ensure_ascii=False, indent=1)[:4000])


def _raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    fn = {"local": local, "mech": mech, "freeze": cmd_freeze, "estimate": cmd_estimate, "checks": cmd_checks, "approve": cmd_approve, "real": cmd_real, "score": cmd_score}.get(a.cmd)
    if fn is None:
        raise SystemExit(f"unknown command {a.cmd}")
    fn() if a.cmd in ("local", "mech") else fn(a)


if __name__ == "__main__":
    main()
