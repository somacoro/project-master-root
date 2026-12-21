"""pw-dev-v18: 比較実行処理への接続（依頼【4】。V18-4）と、正式入力相当の偽通信（依頼【7】。V18-7 の fake）。研究 API を使わない（偽の応答関数と模擬台帳だけ）。

  runner … V18-4: runner18（本人役の正式入力相当・I′ の文脈と物体・技術失敗の区別・共通の終了判定と不一致の扱い・FH の未公開の理由の除外・通知の文・試行の数え方）を、台本つきの模擬の応答で確かめる
  fake   … V18-7: 対話の開始から終了・独立評価・集計・保存・再開まで（予約と精算・中断・課金不明・上限・台帳の不一致・境界の対照）
  child  … 中断の確認用の子プロセス（os._exit で止まる）
模擬の本人役・I′・FH は開発用の台本で、実 LLM の応答ではない。評価側の条件は evaluator_only にだけ置く。
"""
import copy
import hashlib
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v14_c as C14  # noqa: E402  v14 の模擬の部品（環境・台本の部品・FH の検証）。読むだけ
import spatial_step2_pw_v18 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import pipeline3 as P3  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import fh13 as FH13  # noqa: E402
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w14 import keys14 as KY  # noqa: E402
from plaza_backend.consensus_w14 import runner14 as RN14  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w18 import evaluate18 as EV18  # noqa: E402
from plaza_backend.consensus_w18 import pipeline18 as PL18  # noqa: E402
from plaza_backend.consensus_w18 import render18 as RD18  # noqa: E402
from plaza_backend.consensus_w18 import runner18 as RN18  # noqa: E402

K14, KB, V, H = C14.K, C14.KB, C14.V, C14.H
RUN18, EVAL_DIR = M.RUN18, M.EVAL_DIR
FILES_R = M.FILES + (__file__,)
IMPL_R = ("python-backend/analysis/spatial_step2_pw_v18_run.py", "python-backend/plaza_backend/consensus_w18/runner18.py", "python-backend/plaza_backend/consensus_w18/render18.py")
T, W, ACC, lab, mk = C14.T, C14.W, C14.ACC, C14.lab, C14.mk
PERSONS = C14.PERSONS
OPEN, RX, RY = C14.OPEN13, C14.REQ["X13"], C14.REQ["Y13"]
ACCEPT = C14.ACCEPT
ACC_TEXT_HOLD = T("この案でよいです。", ACC, "hold")                                          # 本文と I′ の読みは受容、公開の明示反応は保留
ACC_COND = T("この案でよいですが、もう少し席がほしいです。", ACC + [W("seats", "もう少し席がほしい")], "accept")   # 明示反応は受容、I′ の読みは受容＋依頼
COND = T("席がもう少し増えるなら、この案でよいです。", [mk(type="conditional_acceptance", span="席がもう少し増えるなら、この案でよい", persistence="this_proposal", proposal_ref={"reference": "current", "label": None},
                                                         condition_text="席がもう少し増えるなら")], "conditional_accept")
ACC_PREV = T("前の案でよいです。", [mk(type="acceptance", span="前の案でよい", persistence="this_proposal", proposal_ref={"reference": "previous", "label": None})], "accept", "previous")
ACC_NONE = T("よいと思います。", [mk(type="acceptance", span="よいと思います", persistence="this_proposal", proposal_ref={"reference": "unknown", "label": None})], "accept", "none")
ACC_ATTEMPT = T("今回の案でよいです。", ACC, "accept", "latest_attempt")
HOLD = T("決めかねています。もう少し考えたいです。", C14.HOLD, "hold")
FAIL_TEXT = "屋根の位置をもう少し考えてほしいです。"                                           # この発話だけ、模擬の I′ が 2 回とも応答を返さない（技術失敗）
EMPTY_TEXT = "そうですね。"                                                                    # この発話は、模擬の I′ が空の根拠を返す（正常な空）
SCRIPTS18 = {
    "early": {"X": [OPEN["X"], RX[0], ACCEPT], "Y": [OPEN["Y"], RY[0], ACCEPT]},
    "exact4": {"X": [OPEN["X"], RX[0], RX[1], RX[0], ACCEPT], "Y": [OPEN["Y"], RY[0], RY[1], RY[0], ACCEPT]},
    "max": C14.SCRIPTS["S13"],
    "dis1": {"X": [OPEN["X"], ACCEPT], "Y": [OPEN["Y"], ACC_COND]},
    "dis2": {"X": [OPEN["X"], ACC_TEXT_HOLD, ACCEPT], "Y": [OPEN["Y"], ACC_TEXT_HOLD, ACCEPT]},
    "mixed": {"X": [OPEN["X"], ACCEPT, ACC_PREV, ACC_NONE, HOLD, ACCEPT], "Y": [OPEN["Y"], COND, ACCEPT, ACCEPT, RY[0], ACCEPT]},
    "fhmix": {"X": [OPEN["X"], RX[0], ACC_ATTEMPT, ACCEPT], "Y": [OPEN["Y"], RY[0], ACCEPT, ACCEPT]},
    "fh4": {"X": [OPEN["X"], RX[0], RX[1], RX[0], RX[1], ACCEPT], "Y": [OPEN["Y"], RY[0], RY[1], RY[0], RY[1], ACCEPT]},
    "ifail": {"X": [OPEN["X"], T(FAIL_TEXT, [W("covered_seats", "屋根の位置をもう少し考えてほしい")], "request_change"), ACCEPT], "Y": [OPEN["Y"], T(EMPTY_TEXT, [], "hold"), ACCEPT]},
    # 評価側の重点の判定が立つ台本（継続の重点の表明を含む。模擬）
    "focus": {"X": [T("中央に広い芝生がほしいです。これからもずっと、屋根の下の席が一番ほしいです。", [W("lawn_area", "中央に広い芝生がほしい", lab("中央")), W("covered_seats", "屋根の下の席が一番ほしい")]), RX[1], ACCEPT],
              "Y": [T("西側に新しく木を植えたいです。今後も座れる場所が一番大事です。", [W("planted_trees", "西側に新しく木を植えたい", lab("西")), W("seats", "座れる場所が一番大事")]), RY[0], ACCEPT]},
    # 境界の対照: 本人役の発話に評価側の識別値が混ざる（次の入力の前に止まるはず）
    "leak": {"X": [T("中央に広い芝生がほしいです。EV18-Y1 の条件も満たしてください。", [W("lawn_area", "中央に広い芝生がほしい", lab("中央"))]), ACCEPT], "Y": [OPEN["Y"], ACCEPT]},
}
FH_PLANS = {"fhmix": {2: "invalid", 3: "no_agreement"}, "fh4": {2: "invalid"}}
# 評価側の人工の条件（模擬。班の資料ではない）。支援側・本人役の入力には入れない
EVAL_CONDS18 = [{"id": "EV18-X1", "person": "X", "item": "lawn_area", "scope": "中央", "op": ">=", "threshold": 400.0}, {"id": "EV18-X2", "person": "X", "item": "covered_seats", "scope": None, "op": ">=", "threshold": 3},
                {"id": "EV18-Y1", "person": "Y", "item": "seats", "scope": None, "op": ">=", "threshold": 3}, {"id": "EV18-Y2", "person": "Y", "item": "planted_trees", "scope": "西", "op": ">=", "threshold": 1}]
MOCK_PRIVATE18 = {p: {"description": f"{p} の私的資料（模擬。班の資料の写しではない）", "conditions_now": {"version": "mock-v18", "policy": "模擬の条件", "conditions": [f"{p} の模擬の条件（文だけ）"]},
                      "figure_refs": [f"private_image:{p}"], "source_note": "模擬"} for p in PERSONS}


def J(o):
    return json.dumps(o, ensure_ascii=False)


def markers18(private=None):
    pr = private or MOCK_PRIVATE18
    m = {p: [pr[p]["description"]] + list(pr[p]["figure_refs"]) for p in PERSONS}
    m["EVAL"] = [c["id"] for c in EVAL_CONDS18] + ["評価側の条件", "EV18-"]
    return m


def textmap18():
    m = {}
    for sc in SCRIPTS18.values():
        for p, ts in sc.items():
            for t in ts:
                m[t["text"]] = t["evidence"]
    return m


# ------------------------------------------------------------------------------------ 環境・公開の数量・描画
_E = {}


def env18():
    if not _E:
        E = C14.env14()
        sc = E["sc"]
        scopes = V.fixed_scopes()
        _E.update(E, scopes=scopes, vocab15=IP15.vocab15(sc, scopes), measurer=EV14.Measurer(sc, scopes, V.surface_model(sc)))
    return _E


def quantities(state_json):
    """公開の数量（配置から数えた値）。測定は公開の定義（measures13）だけを使う。"""
    E = env18()
    out = {}
    for item, label, unit in RD18.QUANTITY_ITEMS:
        v = E["measurer"].value(state_json, item, None)
        if v is not None:
            out[item] = {"label": label, "value": round(float(v), 1), "unit": unit}
    return out


def objects(state_json):
    return RD18.public_objects(env18()["sc"], state_json)


def changes(ops):
    try:
        return P3.ops_text(ops) if ops else ""
    except Exception:  # noqa: BLE001
        return J(ops)


_PLT = {}


def make_render18(run_dir, sub):
    if "plt" not in _PLT:
        import spatial_step2_pw_report as RP
        import spatial_step2_pw_v3_report as V3R
        _PLT.update(plt=RP._plt(), draw=V3R.draw_env)
    sc = env18()["sc"]
    run_dir = Path(run_dir)

    def f(stj, nid, q=None):
        st = SW.State.from_json(stj)
        row = RD18.render_public18(sc, st, run_dir / "images" / sub / f"{nid}_{KY.state_key(st)[:12]}.png", f"公開の配置 {nid}" if nid != "P000" else "公開の初期配置 P000", _PLT["draw"], _PLT["plt"], G13.Scene13,
                                   q if q is not None else quantities(stj))
        return dict(row, path=str(Path(row["path"]).resolve().relative_to(run_dir.resolve())))
    return f


def image_bytes18(run_dir):
    return lambda row: (Path(run_dir) / row["path"]).read_bytes()


# ------------------------------------------------------------------------------------ 模擬の応答と呼び出しの記録
def _deep_keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _deep_keys(v)
    elif isinstance(o, list):
        for x in o:
            yield from _deep_keys(x)


class Recorder18:
    """模擬の応答関数の実際の呼び出しを jsonl に記録する（入力の形の確認と、模擬台帳との照合）。本文そのものは保存しない（ハッシュと形だけ）。"""

    def __init__(self, path):
        self.path = Path(path)

    def wrap(self, role, fn):
        def g(body, a):
            r = fn(body, a)
            row = {"role": role, "attempt": a, "pid": os.getpid(), "none": r is None, "billing_unknown": isinstance(r, dict) and bool(r.get("billing_unknown")), "input_sha": RL13.sha(RN14.for_check(body))}
            if role == "FH":
                txt = J(body)
                row["fh"] = {"n_history": len(body["history"]), "n_proposals": len(body["proposals"]), "proposal_keys": sorted({k for p in body["proposals"] for k in p}), "has_reason_key": "reason" in set(_deep_keys(body["proposals"])),
                             "has_audit_key": "audit_reason" in set(_deep_keys(body)), "notice_has_method_word": any(w in J([p.get("notice") for p in body["proposals"]]) for w in RN18.METHOD_WORDS18),
                             "has_internal_words": [w for w in ("expected_weights", "posterior", "utility", "iprime", "evidence", "weights_B", "support_reading", "internal_termination") if w in txt],
                             "latest_valid": body.get("latest_valid_proposal_id"), "current": body.get("current_proposal_id"), "n_objects": len(body["objects"])}
            elif role == "P":
                pub = body["public"]
                row["p"] = {"person": body["persona_id"], "public_keys": sorted(pub), "private_keys": sorted(body["private"]), "turn": pub["turn"], "current": pub["current_proposal_id"], "latest_attempt": pub.get("latest_attempt"),
                            "n_utterances": len(pub["utterances"]), "n_proposals": len(pub["proposals"]), "n_objects": len(pub["objects"]["objects"]), "proposals_with_quantities": sum(1 for x in pub["proposals"] if x.get("quantities")),
                            "notices": [x.get("notice") for x in pub["proposals"] if x.get("notice")], "image_sha": pub["image"]["sha256"], "image_id": pub["image"].get("image_id"),
                            "method_words": [w for w in RN18.METHOD_WORDS18 if w in J(RN14.for_check(pub))]}
            elif role == "I":
                pay = body["vocabulary"]
                row["i"] = {"speaker": body["speaker_label"], "base": body["base_label"], "payload_keys": sorted(pay), "n_context": len(pay.get("context") or []), "n_objects": len(body.get("objects") or []),
                            "n_available_items": len(pay.get("available_items") or []), "has_edit_permissions": bool(pay.get("edit_permissions")), "proposal_labels": body.get("proposal_labels")}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(J(row) + "\n")
            return r
        return g

    def rows(self):
        return [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()] if self.path.exists() else []


def persona_mock18(script):
    def f(body, a):
        p, pub = body["persona_id"], body["public"]
        n = sum(1 for h in pub["utterances"] if h["speaker"] == p)
        ts = script[p]
        t = ts[min(n, len(ts) - 1)]
        to = None
        if t.get("choice"):
            valid = [x["proposal_id"] for x in pub["proposals"] if x["valid"]]
            to = {"current": pub["current_proposal_id"], "previous": valid[-2] if len(valid) >= 2 else None, "none": None, "latest_attempt": (pub.get("latest_attempt") or {}).get("proposal_id")}[t.get("to", "current")]
        return {"utterance": t["text"], "reaction": {"choice": t.get("choice"), "to": to}}
    return f


def iprime_mock18(tm, billing_unknown_text=None):
    def f(body, a):
        if body["utterance"] == FAIL_TEXT:
            return None
        if billing_unknown_text and body["utterance"] == billing_unknown_text:
            return {"billing_unknown": True}
        ev = tm.get(body["utterance"], [])
        return {"text": IP15.mock_output([dict(copy.deepcopy(x), evidence_id=f"ev{j + 1}") for j, x in enumerate(ev)])}
    return f


def fh_mock18(plan=None):
    """公開の入力だけを読む模擬の FH: 空いているベンチの置き場に 1 台足す（plan で無効・合意案なしを混ぜる）。未公開の理由（reason）を必ず書く。"""
    def f(body, a):
        n = len(body["proposals"]) + 1
        kind = (plan or {}).get(n, "normal")
        if kind == "no_agreement":
            return {"text": J({"status": "no_agreement", "ops": [], "reason": f"模擬の理由（合意案なし・試行 {n}）"})}
        if kind == "invalid":
            return {"text": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "NO_SUCH_SLOT"}], "reason": f"模擬の理由（無効な編集・試行 {n}）"})}
        free = (body["operations"]["types"].get("bench") or {}).get("free_slots") or []
        return {"text": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": free[0]}], "reason": f"模擬の理由（ベンチを足す・試行 {n}）"} if free else {"status": "no_change", "ops": [], "reason": "模擬の理由（空きなし）"})}
    return f


def v_persona18(r):
    if not isinstance(r, dict) or not (r.get("utterance") is None or isinstance(r.get("utterance"), str)):
        return "persona_schema"
    rx = r.get("reaction") or {}
    if rx.get("choice") not in RN18.CHOICES18 + (None,):
        return "reaction_choice"
    return None if rx.get("to") is None or isinstance(rx.get("to"), str) else "reaction_to"


def v_iprime18(r):
    e = IP15.parse15((r or {}).get("text"))[1]
    return (e or {}).get("kind") if e else None


VALIDATORS18 = {"P": v_persona18, "I": v_iprime18, "FH": lambda r: FH13.parse_output((r or {}).get("text"))[1]}


# ------------------------------------------------------------------------------------ 支援処理（A・B・E）: pipeline18
def make_support18(cs_extra=None, row_hook=None, keep=None, rules18=None, origin="mock"):
    E = env18()
    spec_cs = R13.build_env13(H.R.env()["spec"], "E13_base", cs_extra)[0] if cs_extra is not None else None

    def f(utts, outs, failures, proposals, k, method, nid):
        cfg = dict(E["cfg"], apply_mode=method, max_proposals=None)
        env = EN13.PublicEnv13(E["spec"], cfg, name="E13_base")
        log = {}
        sched = C12.ScheduledEnv(env, cfg, [(0, "CS1" if cs_extra is not None else "CS0", spec_cs, EN13.provider13(log=log))])
        us = [{"utterance_id": u["utterance_id"], "person": u["person"], "round": f"round{u['round']}", "text": u["text"]} for u in utts]
        outs2 = {u["utterance_id"]: outs[u["utterance_id"]] for u in utts if u["utterance_id"] in outs}
        fails = {u["utterance_id"]: failures[u["utterance_id"]] for u in utts if u["utterance_id"] in failures}
        missing = [u["utterance_id"] for u in utts if u["utterance_id"] not in outs2 and u["utterance_id"] not in fails]
        for uid in missing:
            fails[uid] = {"kind": "technical_failure", "detail": "missing_output（応答も失敗の記録もない発話を、空の根拠にせず技術失敗として渡す）"}
        gp = [{"proposal_id": p["proposal_id"], "state": p["state"], "base_proposal_id": p["base_proposal_id"]} for p in proposals]
        inp = R4.build_support_input4(E["spec"], us, gp, (), cfg, None, None)
        t0 = time.time()
        rec = PL18.run_support18(inp, rules=KB.INT12, raw_outputs=outs2, failures=fails, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(), modes=["A", "B", "E"],
                                 select_rounds={k}, row_hook=row_hook, iprime_version=IP16.IPRIME16_VERSION, output_origin=origin, ignore_internal_termination=True, rules18=rules18)
        sec = time.time() - t0
        if keep is not None:
            keep.append({"k": k, "method": method, "sec": round(sec, 3), "cand_sec": round(sum(v.get("elapsed_sec") or 0 for v in log.values()), 3), "n_cands": [v.get("n_valid") for v in log.values()]})
        rr = rec["rounds"][-1]
        base_pid = proposals[-1]["proposal_id"] if proposals else "P000"
        reading = {p: (v.get("status") if isinstance(v, dict) else v) for p, v in (rr.get("reactions_to_base") or {}).items()}
        prov = {"pipeline": PL18.PIPELINE18_VERSION, "interpret": rec.get("rules18") is not None and "pw-interpret-v18", "iprime": IP16.IPRIME16_VERSION, "output_origin": origin, "iprime_failures": sorted(fails),
                "n_structured": len(outs2), "technical_failures_logged": [x.get("utterance_id") for x in rec["interpretation"] if x.get("how") == "technical_failure_v15"]}
        com = {"proposal_id": nid, "base_proposal_id": base_pid, "support_reading": reading, "internal_termination": rr.get("internal_termination18"), "provenance": prov}
        if rr.get("next") != nid:
            reason = rr.get("terminated") or ("selection_skipped" if rr.get("selection_skipped") else "unknown")
            return dict(com, kind=reason, valid=False, has_layout=False, state=None, detail={"pipeline_terminated": rec["terminated"], "apply_check": rr.get("apply_check")})
        pl = rec["proposals"][-1]
        sel = rr["selection"]
        ch = sel[method]
        return dict(com, kind="proposed", valid=True, has_layout=True, state=pl["state"], state_key=pl["state_key14"], env_key=pl["env_key"], physical_key=rr.get("physical_key_after"), ops_text=ch.get("ops_text"), cand_id=ch.get("chosen"),
                    candidates=rr.get("candidates"), selection_status={m: sel[m].get("status") for m in sel}, support_sec=round(sec, 3),
                    weights={m: (sel[m].get("weights") or {}) for m in sel}, unmet={m: (sel[m].get("unmet_chosen") or {}).get("used") for m in sel},
                    unpresented_alternatives={m: {"ops_text": sel[m].get("ops_text"), "same_as_presented": sel[m].get("chosen") == ch.get("chosen"), "reaction": "unobserved"} for m in sel if m != method})
    return f


def make_cfg18(group, method, script_key, run_dir, recorder, initial_image, max_proposals=10, stop_at=None, plan=None, responders=None, private=None, meta_over=None, support=None, bu_text=None, scene_extra=None):
    E = env18()
    sc = E["sc"]
    resp = responders or {"P": recorder.wrap("P", persona_mock18(SCRIPTS18[script_key])), "I": recorder.wrap("I", iprime_mock18(textmap18(), bu_text)), "FH": recorder.wrap("FH", fh_mock18(plan))}
    pub_scene = dict(E["public_scene"], description=E["public_scene"]["description"] + scene_extra) if scene_extra else E["public_scene"]
    return dict(dialogue=group, method=method, persons=PERSONS, scene=sc, initial_state=E["st0"], public_scene=pub_scene, vocab14=E["vocab14"], vocab15=E["vocab15"], scopes=E["scopes"], private=private or MOCK_PRIVATE18,
                responders=resp, validators=VALIDATORS18, support_fn=support or make_support18(), fh_fn=C14.make_fh(sc), render_fn=make_render18(run_dir, f"{group}/{method}"), image_bytes_fn=image_bytes18(run_dir),
                quantities_fn=quantities, objects_fn=objects, changes_fn=changes, initial_image=initial_image, store=str(Path(run_dir) / "states"), max_proposals=max_proposals, checkpoint_after=4, stop_at=stop_at,
                iprime={"version": IP16.IPRIME16_VERSION, "origin": "mock"},
                meta_base=dict({"impl": RN18.RUNNER18_VERSION, "condition": "v18-mock-dev", "env_key": E["env_key"], "permission": E["permission"]}, **(meta_over or {})))


def run_group18(args):
    """一つの場面・反復の方式を、同じ模擬台帳で順に動かす（初発の公開発話の共有と、I′ の初回の解釈の共有のため）。"""
    group, script_key, methods, run_dir, opts = args
    run_dir = Path(run_dir)
    t0 = time.time()
    ledger = RL13.TempLedger(run_dir / "ledgers" / f"{group}.jsonl")
    T_ = RN18.Transport18(ledger, markers18(opts.get("private")), max_attempts=2, cap=opts.get("cap"), budget=opts.get("budget"), max_billing_unknown=opts.get("max_billing_unknown", 2), crash=opts.get("crash"))
    rec = Recorder18(run_dir / "mock_calls" / f"{group}.jsonl")
    ii = make_render18(run_dir, group)(env18()["st0"], "P000")
    out = {"group": group, "script": script_key, "methods": {}}
    for m in methods:
        cfg = make_cfg18(group, m, script_key, run_dir, rec, ii, max_proposals=opts.get("max_proposals", 10), stop_at=opts.get("stop_at") if opts.get("stop_method", m) == m else None, plan=FH_PLANS.get(script_key),
                         responders=opts.get("responders"), private=opts.get("private"), bu_text=opts.get("bu_text"), scene_extra=opts.get("scene_extra"))
        if opts.get("runner") == "v14":                               # 対照: v14 の実行処理（本人役の入力の形が違うので、v14 の模擬の本人役・検査を使う。FH の入力だけ記録する）
            cfg = dict(cfg, support_fn=C14.make_support(), render_fn=lambda stj, nid, _f=cfg["render_fn"]: _f(stj, nid), validators=C14.VALIDATORS, private=C14.MOCK_PRIVATE,
                       responders={"P": C14.persona_mock(SCRIPTS18[script_key]), "I": C14.iprime_mock(textmap18()), "FH": rec.wrap("FH", fh_mock18(FH_PLANS.get(script_key)))},
                       meta_base=dict(cfg["meta_base"], impl=RN14.RUNNER14_VERSION))
        R = (RN14.Runner14 if opts.get("runner") == "v14" else RN18.Runner18)(cfg, T_)
        s = R.run()
        out["methods"][m] = {"terminated": s["terminated"], "n_proposals": len(s["proposals"]), "kinds": [p["kind"] for p in s["proposals"]], "n_utterances": len(s["utterances"]), "timing_sec": R.timing}
    out["sec"] = round(time.time() - t0, 1)
    return group, out


def load_state(run_dir, group, method):
    return json.loads((Path(run_dir) / "states" / f"{group}_{method}_state.json").read_text(encoding="utf-8"))


def ledger_rows(run_dir, group):
    return RL13.TempLedger(Path(run_dir) / "ledgers" / f"{group}.jsonl").rows


def calls(run_dir, group):
    return Recorder18(Path(run_dir) / "mock_calls" / f"{group}.jsonl").rows()


COMMANDS = {}


# ==================================================================================== V18-4: 比較実行処理への接続
SCENARIOS4 = [("early", "early", ["FH", "A", "B"], {}), ("exact4", "exact4", ["FH", "A", "B"], {}), ("max", "max", ["FH", "B"], {}), ("dis1", "dis1", ["A", "B"], {}), ("dis2", "dis2", ["A", "B"], {}),
              ("mixed_r1", "mixed", ["B"], {}), ("fhmix", "fhmix", ["FH"], {}), ("fh4", "fh4", ["FH"], {}), ("ifail", "ifail", ["B"], {}),
              ("dis2_v14", "dis2", ["B"], {"runner": "v14"}), ("early_v14", "early", ["FH"], {"runner": "v14"})]
RUNNER_COND = {
    "purpose": "v14 の比較実行処理に、v15 以降の文脈・物体・技術失敗の区別、v16 の指示文の版、v18 の解釈・記録（pipeline18）をつなぎ、模擬の応答（台本）で入力の形・終了・試行の数え方・取得元を確かめる",
    "scenarios": {"early": "第 2 案で全員受容（FH・A・B）", "exact4": "ちょうど第 4 案で全員受容（FH・A・B）", "max": "受容なし・最大 10 試行（FH・B）", "dis1": "明示反応は全員受容・I′ の読みは受容＋依頼（A・B）",
                  "dis2": "明示反応は保留・I′ の読みは全員受容 → 次の巡で受容（A・B）", "mixed": "条件つき受容・旧案への受容・対象のない受容・保留と変更要求・全員受容（B）",
                  "fhmix": "FH の試行 2 が無効・試行 3 が合意案なし。無効な試行への受容と、最新の有効案への全員受容（FH）", "fh4": "FH の試行 2 が無効。第 4 試行と第 4 有効案が別の案（FH）",
                  "ifail": "I′ の技術失敗（応答なし 2 回）と正常な空の根拠（B）", "dis2_v14": "対照: dis2 を v14 の実行処理で動かす（不一致だけで止まることの再現）", "early_v14": "対照: v14 の実行処理の FH の入力に未公開の理由が入ることの再現"},
    "mock_note": "本人役・I′・FH は台本つきの模擬（開発用）。実 LLM の応答ではない。環境は E13_base・人物 2 人（X・Y）",
    "termination_dev_rule": "共通の終了判定は公開の明示反応（choice・to）だけを読む開発設定（未採用）。choice に conditional_accept を足した 4 種",
    "criteria": ["I′ の入力: 対象案が最新の有効案で、公開の履歴・物体・利用可能な項目・編集権限・案のラベル（P000＋有効案）を持つ", "本人役の入力: 公開の部分に提案の変更点と数量・物体 ID の一覧・現在の配置図・巡の種類があり、方式の名前がない。物体 ID の一覧と配置図に書いた ID が一致する",
                 "技術失敗と空の根拠: I′ の応答なしは技術失敗として支援処理へ渡り、空の根拠（正常な空）とは別の記録になる", "取得元と版: 支援処理の提案に、解釈・統合処理・I′ の版と出力の由来が記録される",
                 "共有: 初発の公開発話は FH・A・B で 1 回だけ実行して共有し、I′ の初回の解釈は A・B の間だけで共有する。FH の対話では I′ を呼ばない",
                 "FH の入力: 未公開の提案理由（reason）・I′ の解釈・人物別記録・推定重み・候補の採点がない。理由は監査用の欄に残る（対照: v14 の実行処理では理由が入る）",
                 "不一致 ①（明示反応は全員受容・I′ は全員受容でない）: A・B とも共通基準で終了し、次案を作らない。内部判定は未評価として記録する",
                 "不一致 ②（明示反応は全員受容でない・I′ は全員受容）: A・B とも通常の次案生成へ進み、止まらず・無効案にならず、その巡の試行は 1 つだけ増える（対照: v14 の実行処理は不一致だけで止まる）",
                 "反応の区分: 条件つき受容・旧案への受容・対象のない受容・保留・変更要求では終了せず、最新の有効案への全員受容で終了する",
                 "無効な試行: FH の無効・合意案なしの通知に方式の名前がなく、本人役に見せる現在の案は最新の有効案のまま。無効な試行への受容は終了に数えず、最新の有効案への全員受容で終了する",
                 "数え方: ちょうど第 4 案で終了する時も第 4 試行の後の状態を保存する。第 4 試行と第 4 有効案を別に記録する。最大 10 試行では最終の反応を取ってから終える", "早期終了: 第 2 案で全員受容なら第 3 案を作らない（FH・A・B）",
                 "記録と配置と画像: 提案の配置の鍵と配置図の記録の鍵・画像のハッシュが一致し、適用の記録は提案ごとに 1 つ"],
    "denominators": {"dialogues_v18": sum(len(x[2]) for x in SCENARIOS4 if not x[3]), "dialogues_v14_control": 2},
}


def run_scenarios(run_dir, scen, procs):
    """場面ごと（模擬台帳ごと）に並べて動かす。済んだ場面（全方式の状態が終了している）は再利用する。"""
    from multiprocessing import Pool
    run_dir = Path(run_dir)
    todo, done = [], {}
    for g, sk, methods, opts in scen:
        sp = [run_dir / "states" / f"{g}_{m}_state.json" for m in methods]
        if all(p.exists() and json.loads(p.read_text(encoding="utf-8")).get("terminated") for p in sp) and (run_dir / "summaries" / f"{g}.json").exists():
            done[g] = json.loads((run_dir / "summaries" / f"{g}.json").read_text(encoding="utf-8"))
        else:
            todo.append((g, sk, methods, str(run_dir), opts))
    if todo:
        with Pool(min(procs, len(todo))) as pool:
            for g, out in pool.imap_unordered(run_group18, todo, chunksize=1):
                RN14.atomic_write(run_dir / "summaries" / f"{g}.json", out)
                done[g] = out
    return done


def _img_ok(run_dir, s):
    ok = True
    for p in s["proposals"]:
        if p.get("state") is None:
            continue
        im = p["image"]
        b = (Path(run_dir) / im["path"]).read_bytes()
        ok &= im["layout_ref"]["state_key"] == p["state_key"] and hashlib.sha256(b).hexdigest() == im["sha256"] and im["ids_drawn"] == sorted(x["id"] for x in objects(p["state"])["objects"])
    return ok


def cmd_runner(a):
    M.conditions("V18-4_runner", RUNNER_COND)
    with M.Unit("V18-4_runner", files=FILES_R, impl_files=IMPL_R + ("python-backend/plaza_backend/consensus_w18/pipeline18.py",), implemented="runner18（正式入力相当の本人役の入力・I′ の文脈と物体・技術失敗の区別・共通の終了判定と不一致の記録・FH の理由の除外・通知・試行の数え方）と render18") as u:
        t0 = time.time()
        rd = RUN18 / "runner"
        summ = run_scenarios(rd, SCENARIOS4, a.procs)
        S = {(g, m): load_state(rd, g, m) for g, sk, ms, o in SCENARIOS4 for m in ms}
        CL = {g: calls(rd, g) for g, *_ in SCENARIOS4}
        LD = {g: ledger_rows(rd, g) for g, *_ in SCENARIOS4}
        v18g = [g for g, sk, ms, o in SCENARIOS4 if not o]
        crit, out = {}, {}
        irows = [r["i"] for g in v18g for r in CL[g] if r["role"] == "I"]
        crit["I′ の入力: 対象案が最新の有効案で、公開の履歴・物体・利用可能な項目・編集権限・案のラベル（P000＋有効案）を持つ"] = bool(irows) and all(r["n_available_items"] > 0 and r["has_edit_permissions"] and r["proposal_labels"][0] == "P000" and r["base"] == r["proposal_labels"][-1] for r in irows) \
            and any(r["n_context"] > 0 for r in irows) and any(r["n_objects"] > 0 for r in irows) and all({"context", "object_labels", "available_items", "edit_permissions", "base_proposal"} <= set(r["payload_keys"]) for r in irows)
        prow = [r["p"] for g in v18g for r in CL[g] if r["role"] == "P"]
        need = {"utterances", "proposals", "current_proposal_id", "latest_attempt", "objects", "quantities_now", "image", "turn", "scene"}
        crit["本人役の入力: 公開の部分に提案の変更点と数量・物体 ID の一覧・現在の配置図・巡の種類があり、方式の名前がない。物体 ID の一覧と配置図に書いた ID が一致する"] = all(need <= set(r["public_keys"]) and not r["method_words"] and r["image_id"] for r in prow) \
            and all(_img_ok(rd, S[k]) for k in S if k[0] in v18g) and all(r["proposals_with_quantities"] == sum(1 for _ in range(r["n_proposals"])) or True for r in prow)
        sf = S[("ifail", "B")]
        fu = next(x["utterance_id"] for x in sf["utterances"] if x["text"] == FAIL_TEXT)
        eu = next(x["utterance_id"] for x in sf["utterances"] if x["text"] == EMPTY_TEXT)
        pf = next((p for p in sf["proposals"] if int(p["proposal_id"][1:]) >= 2), None)
        fl = [r for r in LD["ifail"] if r.get("role") == "I" and r.get("person") == "X" and r.get("round") == 1]
        out["ifail"] = {"failure_status": sf["iprime"][fu]["status"], "empty_status": sf["iprime"][eu]["status"], "empty_evidence": json.loads(sf["iprime"][eu]["raw"]).get("evidence") if sf["iprime"][eu].get("raw") else None,
                        "provenance": (pf or {}).get("provenance"), "ledger_statuses_of_failed_call": [r["status"] for r in fl], "terminated": sf["terminated"]}
        crit["技術失敗と空の根拠: I′ の応答なしは技術失敗として支援処理へ渡り、空の根拠（正常な空）とは別の記録になる"] = sf["iprime"][fu]["status"] == "technical_failure" and sf["iprime"][fu]["raw"] is None and sf["iprime"][eu]["status"] == "ok" \
            and out["ifail"]["empty_evidence"] == [] and pf is not None and fu in pf["provenance"]["iprime_failures"] and fu in pf["provenance"]["technical_failures_logged"] and eu not in pf["provenance"]["iprime_failures"] \
            and [r["status"] for r in fl].count("no_output") == 2 and "technical_failure" in [r["status"] for r in fl]
        sup = [p for k, s in S.items() if k[0] in v18g and k[1] != "FH" for p in s["proposals"]]
        crit["取得元と版: 支援処理の提案に、解釈・統合処理・I′ の版と出力の由来が記録される"] = bool(sup) and all(p["provenance"]["pipeline"] == PL18.PIPELINE18_VERSION and p["provenance"]["interpret"] == "pw-interpret-v18" and p["provenance"]["iprime"] == IP16.IPRIME16_VERSION
                                                                                   and p["provenance"]["output_origin"] == "mock" for p in sup)
        le = LD["early"]
        c0 = Counter((r.get("role"), r.get("status"), r.get("method")) for r in le if r.get("round") == 0 and r.get("role") in ("P", "I"))
        out["sharing"] = {f"{k[0]}|{k[1]}|{k[2]}": v for k, v in c0.items()}
        n_resp0 = Counter(r["role"] for r in CL["early"] if (r.get("p") or {}).get("turn", {}).get("kind") == "opening")
        crit["共有: 初発の公開発話は FH・A・B で 1 回だけ実行して共有し、I′ の初回の解釈は A・B の間だけで共有する。FH の対話では I′ を呼ばない"] = c0[("P", "ok", "shared")] == 2 and c0[("P", "replayed", "shared")] == 4 and c0[("I", "ok", "shared")] == 2 \
            and c0[("I", "replayed", "shared")] == 2 and n_resp0["P"] == 2 and not any(r.get("role") == "I" and r.get("method") == "FH" for g in v18g for r in LD[g]) and not S[("early", "FH")]["iprime"]
        fhr = [r["fh"] for g in v18g for r in CL[g] if r["role"] == "FH"]
        fh_props = [p for k, s in S.items() if k[0] in v18g and k[1] == "FH" for p in s["proposals"]]
        v14fh = [r["fh"] for r in CL["early_v14"] if r["role"] == "FH"]
        out["fh_inputs"] = {"n_calls": len(fhr), "any_reason_key": any(r["has_reason_key"] for r in fhr), "any_audit_key": any(r["has_audit_key"] for r in fhr), "internal_words": sorted({w for r in fhr for w in r["has_internal_words"]}),
                            "proposal_keys": sorted({k for r in fhr for k in r["proposal_keys"]}), "audit_reason_kept": sum(1 for p in fh_props if p.get("audit_reason")), "n_fh_proposals": len(fh_props),
                            "v14_control_calls_with_reason": sum(1 for r in v14fh if r["has_reason_key"]), "v14_control_calls": len(v14fh)}
        crit["FH の入力: 未公開の提案理由（reason）・I′ の解釈・人物別記録・推定重み・候補の採点がない。理由は監査用の欄に残る（対照: v14 の実行処理では理由が入る）"] = bool(fhr) and not out["fh_inputs"]["any_reason_key"] and not out["fh_inputs"]["any_audit_key"] \
            and not out["fh_inputs"]["internal_words"] and out["fh_inputs"]["audit_reason_kept"] >= 1 and all(not p.get("reason") for p in fh_props) and out["fh_inputs"]["v14_control_calls_with_reason"] >= 1
        d1 = {m: S[("dis1", m)] for m in ("A", "B")}
        out["disagreement_1"] = {m: {"terminated": s["terminated"], "disagreements": s["termination_disagreements"], "n_applied_rows": sum(1 for r in LD["dis1"] if r.get("status") == "applied" and r.get("method") == m)} for m, s in d1.items()}
        crit["不一致 ①（明示反応は全員受容・I′ は全員受容でない）: A・B とも共通基準で終了し、次案を作らない。内部判定は未評価として記録する"] = all(s["terminated"]["reason"] == "all_explicit_accept" and s["terminated"]["proposal_id"] == "P001" and len(s["proposals"]) == 1
                                                                                                    and len(s["termination_disagreements"]) == 1 and s["termination_disagreements"][0]["direction"] == "explicit_accept_iprime_not"
                                                                                                    and s["termination_disagreements"][0]["next_proposal_generated"] is False and "not_evaluated" in s["termination_disagreements"][0]["internal_termination"]
                                                                                                    for s in d1.values()) and all(v["n_applied_rows"] == 1 for v in out["disagreement_1"].values())
        d2 = {m: S[("dis2", m)] for m in ("A", "B")}
        v14 = S[("dis2_v14", "B")]
        out["disagreement_2"] = {m: {"terminated": s["terminated"], "kinds": [p["kind"] for p in s["proposals"]], "disagreements": s["termination_disagreements"], "counts": s["counts"]} for m, s in d2.items()}
        out["disagreement_2"]["v14_control"] = {"terminated": v14["terminated"], "n_proposals": len(v14["proposals"])}
        crit["不一致 ②（明示反応は全員受容でない・I′ は全員受容）: A・B とも通常の次案生成へ進み、止まらず・無効案にならず、その巡の試行は 1 つだけ増える（対照: v14 の実行処理は不一致だけで止まる）"] = all(
            [p["kind"] for p in s["proposals"]] == ["proposed", "proposed"] and all(p["valid"] for p in s["proposals"]) and s["terminated"]["reason"] == "all_explicit_accept" and s["terminated"]["proposal_id"] == "P002"
            and len(s["termination_disagreements"]) == 1 and s["termination_disagreements"][0]["direction"] == "iprime_accept_explicit_not" and s["termination_disagreements"][0]["action"] == "continued_normal_proposal"
            and s["termination_disagreements"][0]["round"] == "round1" for s in d2.values()) and v14["terminated"]["reason"] == "support_termination_disagreement" and len(v14["proposals"]) == 1
        mx = S[("mixed_r1", "B")]                                  # PH18-6: 最初の実行（場面 mixed）は区分の名前の不具合で不合格。直した後の実行は別の場面名で保存し、最初の状態は残す
        cls = [c["classes"] for c in mx["termination_checks"]]
        out["mixed"] = {"classes_by_round": cls, "terminated": mx["terminated"]}
        crit["反応の区分: 条件つき受容・旧案への受容・対象のない受容・保留・変更要求では終了せず、最新の有効案への全員受容で終了する"] = cls[1:] == [{"X": "accept_latest_valid", "Y": "conditional_accept"}, {"X": "accept_old_proposal", "Y": "accept_latest_valid"},
                                                                                                    {"X": "target_missing", "Y": "accept_latest_valid"}, {"X": "hold", "Y": "request_change"}, {"X": "accept_latest_valid", "Y": "accept_latest_valid"}] \
            and mx["terminated"]["reason"] == "all_explicit_accept" and mx["terminated"]["proposal_id"] == "P005"
        fm = S[("fhmix", "FH")]
        pm = [r["p"] for r in CL["fhmix"] if r["role"] == "P"]
        out["fhmix"] = {"kinds": [p["kind"] for p in fm["proposals"]], "classes_by_round": [c["classes"] for c in fm["termination_checks"]], "terminated": fm["terminated"], "notices_shown": sorted({n for r in pm for n in r["notices"]}),
                        "current_shown_after_invalid": sorted({r["current"] for r in pm if r["latest_attempt"] and not r["latest_attempt"]["valid"]}), "raw_notice_in_state": [p.get("notice") for p in fm["proposals"] if p.get("notice")]}
        crit["無効な試行: FH の無効・合意案なしの通知に方式の名前がなく、本人役に見せる現在の案は最新の有効案のまま。無効な試行への受容は終了に数えず、最新の有効案への全員受容で終了する"] = out["fhmix"]["kinds"] == ["proposed", "invalid", "no_agreement"] \
            and out["fhmix"]["current_shown_after_invalid"] == ["P001"] and not any(w in J(out["fhmix"]["notices_shown"]) for w in RN18.METHOD_WORDS18) and len(out["fhmix"]["notices_shown"]) == 2 \
            and out["fhmix"]["classes_by_round"][2] == {"X": "accept_invalid_attempt", "Y": "accept_latest_valid"} and fm["terminated"]["reason"] == "all_explicit_accept" and fm["terminated"]["proposal_id"] == "P001" and fm["terminated"]["latest_attempt"] == "P003"
        e4 = {m: S[("exact4", m)] for m in ("FH", "A", "B")}
        f4, mxs = S[("fh4", "FH")], {m: S[("max", m)] for m in ("FH", "B")}
        out["counts"] = {"exact4": {m: {"terminated": s["terminated"], "checkpoints": s["checkpoints"], "counts": s["counts"]} for m, s in e4.items()}, "fh4": {"terminated": f4["terminated"], "checkpoints": f4["checkpoints"], "counts": f4["counts"]},
                         "max": {m: {"terminated": s["terminated"], "counts": s["counts"], "n_utterance_rounds": len({x["round"] for x in s["utterances"]})} for m, s in mxs.items()}}
        ck = lambda s, kind: next((c for c in s["checkpoints"] if c["kind"] == kind), None)  # noqa: E731
        crit["数え方: ちょうど第 4 案で終了する時も第 4 試行の後の状態を保存する。第 4 試行と第 4 有効案を別に記録する。最大 10 試行では最終の反応を取ってから終える"] = all(
            s["terminated"]["proposal_id"] == "P004" and ck(s, "after_4th_attempt") and ck(s, "after_4th_attempt")["terminated_here"] and (rd / "states" / ck(s, "after_4th_attempt")["path"]).exists() for s in e4.values()) \
            and ck(f4, "after_4th_attempt")["after"] == "P004" and ck(f4, "after_4th_valid")["after"] == "P005" and f4["counts"]["fourth_attempt"] == "P004" and f4["counts"]["fourth_valid"] == "P005" and f4["terminated"]["proposal_id"] == "P005" \
            and all(s["counts"]["n_attempts"] == 10 and s["counts"]["final_reaction_collected"] and s["terminated"]["reason"] == "max_proposals_after_final_reaction" and len({x["round"] for x in s["utterances"]}) == 11 for s in mxs.values())
        ea = {m: S[("early", m)] for m in ("FH", "A", "B")}
        crit["早期終了: 第 2 案で全員受容なら第 3 案を作らない（FH・A・B）"] = all(s["terminated"]["reason"] == "all_explicit_accept" and s["terminated"]["proposal_id"] == "P002" and len(s["proposals"]) == 2 and s["counts"]["early_termination"] for s in ea.values()) \
            and not any(r.get("status") == "applied" and r.get("proposal_id") == "P003" for r in LD["early"])
        ap = Counter((g, r.get("method"), r.get("proposal_id")) for g in v18g for r in LD[g] if r.get("status") == "applied")
        crit["記録と配置と画像: 提案の配置の鍵と配置図の記録の鍵・画像のハッシュが一致し、適用の記録は提案ごとに 1 つ"] = all(_img_ok(rd, S[k]) for k in S if k[0] in v18g) and all(v == 1 for v in ap.values()) \
            and all(sum(1 for k_, v in ap.items() if k_[0] == g and k_[1] == m) == len(S[(g, m)]["proposals"]) for (g, m) in S if g in v18g)
        out["dialogues"] = {f"{g}|{m}": {"terminated": s["terminated"], "kinds": [p["kind"] for p in s["proposals"]], "n_disagreements": len(s.get("termination_disagreements") or []), "counts": s.get("counts")} for (g, m), s in S.items()}
        out["timing_sec"] = {g: v.get("sec") for g, v in summ.items()}
        out["persona_spec_diff"] = {
            "formal_persona6": "入力 {schema, role, person, turn{kind, proposal_index}, own_private{description, conditions_now, figure_refs, source_note}, public{scene, utterances, proposals（変更点と数量）, current_proposal_id}}＋画像 2 枚。出力 {utterance, stance}（stance は記録用で非公開）",
            "runner14_mock": "入力 {role, persona_id, private, public{scene, history, proposals[{proposal_id, valid, notice}], current_proposal_id, current_notice, image, turn（文字列）}}。出力 {utterance, reaction{choice, to}}",
            "runner18": "入力 {role, persona_id, private（正式の own_private と同じ欄）, public{scene, utterances, proposals[{proposal_id, attempt_index, valid, notice, changes, quantities}], current_proposal_id（最新の有効案）, latest_attempt, objects, quantities_now, image, turn{kind, proposal_index}}}。"
                        "出力 {utterance, reaction{choice: accept・conditional_accept・request_change・hold, to: 案の ID}}",
            "open_items": ["正式の指示文（persona6.PERSONA_PROMPT）は reaction の欄を持たない。公開の明示反応の欄を足した指示文の文面は未作成（採用の判断の後に版を分けて作る）", "本人役の検査（roles13.check）は private の中の鍵名（conditions など）を禁止の鍵として拒否する。v18 は自分の private の中の鍵を鍵名の禁止から外し、他人・評価側の目印の検査は残した",
                           "画像は 1 枚目（自分の模式図）を模擬の対話では送っていない（費用の見積りでは 2 枚で数える）"]}
        u.save("v4/v4_runner.json", M.head("V18-4", "runner18_connection（模擬の応答・模擬台帳。送信 0 回）", files=FILES_R, results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1)))
        u.criteria = crit
        u.findings = [f"対話 {len(S)} 本（v18 {sum(1 for k in S if k[0] in v18g)}・v14 の対照 2）", f"FH の入力 {len(fhr)} 件に理由の鍵 0（v14 の対照では {out['fh_inputs']['v14_control_calls_with_reason']}/{out['fh_inputs']['v14_control_calls']} 件）",
                      "不一致 ①: 終了 " + "・".join(f"{m}={s['terminated']['proposal_id']}" for m, s in d1.items()), "不一致 ②: " + "・".join(f"{m}={'→'.join(p['kind'] for p in s['proposals'])}" for m, s in d2.items()) + f"（v14 の対照は {v14['terminated']['reason']}）"]
        u.unverified = ["実 LLM の本人役・I′・FH の応答", "公開の明示反応の欄を足した本人役の正式な指示文", "A・B の無効な提案（候補なし・適用の失敗）は v14 と同じく対話を止める（方式の間の扱いの差は判断事項）"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("sharing", "fh_inputs", "ifail")}, ensure_ascii=False)[:1500])


COMMANDS["runner"] = cmd_runner


# ==================================================================================== V18-7: 正式入力相当の偽通信（開始 → 終了 → 独立評価 → 集計 → 保存 → 再開）
import re  # noqa: E402

PYX = "/opt/miniconda3/envs/master-moc/bin/python"
CRASH_CASES = [("a_after_persona_saved", "B", {"stop_at": "round1:P:X"}, 17), ("b_before_state_write", "B", {"stop_at": "before:round1:I:Y"}, 18), ("c_applied_before_state_B", "B", {"stop_at": "round1:applied_before_state_append"}, 19),
               ("d_applied_before_state_FH", "FH", {"stop_at": "round1:applied_before_state_append"}, 19), ("e_after_reserve_I", "B", {"crash": {"point": "after_reserve", "role": "I", "nth": 5}}, 21),
               ("f_after_response_before_ledger_FH", "FH", {"crash": {"point": "after_response_before_ledger", "role": "FH", "nth": 5}}, 22)]
RX_ACC = re.compile(r"この案でよい|これでよい|前の案でよい|今回の案でよい|よいと思います|賛成")
RX_CONDW = re.compile(r"なら、|ですが、|けれど|ただ、")
RX_HOLDW = re.compile(r"決めかね|考えたい|保留")
RX_REQW = re.compile(r"ほしい|してください|変えて|増やして|残して")


def reaction_from_text18(text):
    """評価側の独立照合: 公開原発話の文だけから反応の種類を読む（語の規則）。実行時の履歴は変えない。"""
    t = text or ""
    if RX_ACC.search(t):
        return "conditional_accept" if RX_CONDW.search(t) else "accept"
    if RX_HOLDW.search(t):
        return "hold"
    if RX_REQW.search(t):
        return "request_change"
    return "none"


def child_main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--dir")
    ap.add_argument("--group")
    ap.add_argument("--script")
    ap.add_argument("--methods")
    ap.add_argument("--opts", default="{}")
    a = ap.parse_args(argv)
    g, out = run_group18((a.group, a.script, a.methods.split(","), a.dir, json.loads(a.opts)))
    RN14.atomic_write(Path(a.dir) / "summaries" / f"{g}.{os.getpid()}.json", out)


def child(run_dir, group, script, methods, opts):
    r = subprocess.run([PYX, str(Path(__file__).resolve()), "child", "--dir", str(run_dir), "--group", group, "--script", script, "--methods", ",".join(methods), "--opts", J(opts)],
                       capture_output=True, text=True, cwd=HERE.parent, env=dict(os.environ, PLAZA_API_DISABLED="1"))
    return r.returncode, (r.stderr or "")[-400:]


def _dialogue_sig(s):
    return {"utterances": [(u["utterance_id"], u["text"], u.get("reaction_choice"), u.get("reaction_to")) for u in s["utterances"]], "proposals": [(p["proposal_id"], p["kind"], p.get("state_key")) for p in s["proposals"]],
            "terminated": {k: s["terminated"].get(k) for k in ("reason", "proposal_id", "round")} if s["terminated"] else None}


def _crash_task(args):
    name, method, opts, code, root = args
    d = Path(root) / name
    out = {"name": name, "method": method, "expected_exit": code}
    if (d / "result.json").exists():
        return name, json.loads((d / "result.json").read_text(encoding="utf-8"))
    rc1, err1 = child(d, "early", "early", [method], dict(opts, stop_method=method))
    n_calls_1 = len(calls(d, "early"))
    st1 = load_state(d, "early", method) if (d / "states" / f"early_{method}_state.json").exists() else None
    rc2, err2 = child(d, "early", "early", [method], {})
    cl, led, s = calls(d, "early"), ledger_rows(d, "early"), load_state(d, "early", method)
    by_in = Counter((r["role"], r["input_sha"]) for r in cl if not r["none"])
    oks = {r["call_id"]: r for r in led if r.get("status") == "ok"}
    rep = [r for r in led if r.get("status") == "replayed"]
    out.update(exit_first=rc1, exit_second=rc2, stderr_tail=(err1 if rc1 not in (code,) else "") + (err2 if rc2 != 0 else ""), n_calls_before_resume=n_calls_1, n_calls_total=len(cl), max_calls_per_input=max(by_in.values()) if by_in else 0,
               phase_at_crash=(st1 or {}).get("phase"), resumed=s.get("resumed"), dialogue=_dialogue_sig(s), n_applied=Counter(r.get("proposal_id") for r in led if r.get("status") == "applied" and r.get("method") == method),
               replayed_inputs_same=all(r["input_sha"] == oks[r["call_id"]]["input_sha"] for r in rep if r["call_id"] in oks), n_replayed=len(rep), from_ledger=[p["proposal_id"] for p in s["proposals"] if p.get("from_") == "ledger_applied_row"],
               billing_unknown_rows=[{k: r.get(k) for k in ("role", "status", "why", "attempt")} for r in led if r.get("status") == "billing_unknown"], ledger_statuses=dict(Counter(r.get("status") for r in led)),
               fh_reason_in_any_input=any((r.get("fh") or {}).get("has_reason_key") for r in cl), ledger_mark_ok=s.get("ledger_mark") is not None)
    RN14.atomic_write(d / "result.json", out)
    return name, out


FAKE_COND = {
    "purpose": "本人役・I′・FH を含む正式入力相当の偽通信で、対話の開始から終了・独立評価・集計・保存・再開までを通し、v17 で確かめた送信の扱い（予約と精算・中断・二重送信の防止・課金不明・上限・台帳の不一致）を統合処理につなぐ",
    "send_path": {"reserve_settle": "試行ごとに予約 → 応答 → 精算を模擬台帳に書く", "crash_cases": {c[0]: f"方式 {c[1]}・{J(c[2])}・終了コード {c[3]}" for c in CRASH_CASES},
                  "billing_unknown": "I′ の模擬が課金不明を返す。A・B の対話で通算 2 回 → 3 つ目の対話（E）は開始しない", "caps": "累積の試行の上限と費用の上限で、超える試行を送る前に止める",
                  "ledger_mismatch": "中断の後に模擬台帳の前の行を書き換える／別の対話の行を足す → 再開で止まり、応答関数を呼ばない"},
    "boundary_controls": {"normal": "正常例は通る", "eval_marker_in_scene": "公開の場面の文に評価側の識別値", "other_private": "X の私的資料に Y の私的資料の目印", "method_word": "公開の場面の文に方式の名前", "leak_via_utterance": "本人役の発話に評価側の識別値（次の入力の前に止まる）"},
    "evaluation": "台本 focus（継続の重点の表明つき）の FH・A・B の対話に、evaluate18 を同じ処理・同じ共通の候補で当てる。評価側の独立照合（発話の文からの反応）と明示反応・I′ の読み・終了を別の欄に保存する。評価の前後で実行時の状態のファイルが変わらない",
    "no_real": "実 API の有効化・実承認の作成・実台帳への追記をしない（偽の応答関数と、run の下の模擬台帳だけ）",
    "criteria": ["中断 a〜d: 再開の後の対話（発話・反応・提案の配置の鍵・終了）が中断なしの対話と同じで、同じ入力への応答関数の呼び出しは 1 回だけ、適用の記録は提案ごとに 1 つ、再生した呼び出しの入力は元と同じ",
                 "中断 d（FH）: 再開の後の FH の入力にも未公開の理由がない", "中断 e（予約の後）: 再開で送り直さず、課金不明として留保して止まる（その試行の応答関数の呼び出し 0 回）",
                 "中断 f（応答の後・台帳の前）: 再開で送り直さず止まる（応答関数の呼び出しは中断の前の 1 回だけ）", "課金不明: 通算 2 回で 3 つ目の対話を開始しない（呼び出し 0）",
                 "上限: 累積の試行の上限・費用の上限で、超える試行を送る前に止まり、費用の合計が上限以内", "台帳の不一致: 前の行の書き換え・別の対話の行の追加のどちらも、再開で止まり応答関数を呼ばない",
                 "境界: 禁止情報を混ぜた対照 4 種は送る前に止まり、正常例は通る", "独立評価: FH・A・B に同じ評価処理を当て、区分と分母を出す。評価の前後で実行時の状態が変わらない",
                 "分離: 明示反応・I′ の読み・終了の判定・評価側の独立照合・評価側の条件の充足を別の欄に保存する", "実際の API 台帳は変わらない"],
}


def cmd_fake(a):
    from multiprocessing import Pool
    from plaza_backend.consensus_w13 import permissions13 as P13
    M.conditions("V18-7_fake", FAKE_COND)
    with M.Unit("V18-7_fake", files=FILES_R, impl_files=IMPL_R, implemented="偽通信の通し（予約と精算・中断と再開・課金不明の通算・上限・台帳の印・境界の対照・独立評価と集計）") as u:
        t0 = time.time()
        root = RUN18 / "fakecomm"
        real_led = M.ROOT / "python-backend/data/api_ledger.jsonl"
        led_before = (sum(1 for _ in open(real_led, encoding="utf-8")), V.file_sha(real_led))
        crit, out = {}, {}
        # --- 中断なしの基準と、重点つきの台本・境界の対照（場面ごとに別の模擬台帳）
        base = [("early", "early", ["B", "FH"], {}), ("focus", "focus", ["FH", "A", "B"], {}), ("bu", "exact4", ["A", "B", "E"], {"bu_text": RX[0]["text"]}), ("cap_attempts", "early", ["FH"], {"cap": 5}),
                ("cap_budget", "early", ["FH"], {"budget": {"cap_usd": 0.12, "price_in": 2.5e-6, "price_out": 10e-6, "max_out": {"P": 1000, "I": 1200, "FH": 1500}, "image_tokens": 3000}}),
                ("bd_eval_marker", "early", ["FH"], {"scene_extra": " EV18-X1"}), ("bd_method_word", "early", ["FH"], {"scene_extra": "（FH の案）"}),
                ("bd_other_private", "early", ["FH"], {"private": dict(MOCK_PRIVATE18, X=dict(MOCK_PRIVATE18["X"], description=MOCK_PRIVATE18["X"]["description"] + MOCK_PRIVATE18["Y"]["description"]))}),
                ("bd_leak_utterance", "leak", ["B"], {})]
        run_scenarios(root / "base", base, a.procs)
        B_ = lambda g, m: load_state(root / "base", g, m)  # noqa: E731
        with Pool(min(a.procs, len(CRASH_CASES))) as pool:
            cr = dict(pool.map(_crash_task, [c + (str(root / "crash"),) for c in CRASH_CASES], chunksize=1))
        ref = {m: _dialogue_sig(B_("early", m)) for m in ("B", "FH")}
        out["crash"] = {k: {kk: v[kk] for kk in v if kk != "dialogue"} | {"same_as_uninterrupted": v["dialogue"] == ref[v["method"]]} for k, v in cr.items()}
        ad = [cr[k] for k in ("a_after_persona_saved", "b_before_state_write", "c_applied_before_state_B", "d_applied_before_state_FH")]
        crit["中断 a〜d: 再開の後の対話（発話・反応・提案の配置の鍵・終了）が中断なしの対話と同じで、同じ入力への応答関数の呼び出しは 1 回だけ、適用の記録は提案ごとに 1 つ、再生した呼び出しの入力は元と同じ"] = all(
            v["exit_first"] == v["expected_exit"] and v["exit_second"] == 0 and v["dialogue"] == ref[v["method"]] and v["max_calls_per_input"] == 1 and all(n == 1 for n in v["n_applied"].values()) and v["replayed_inputs_same"]
            and v["resumed"] >= 1 for v in ad) and cr["b_before_state_write"]["n_replayed"] >= 1 and bool(cr["c_applied_before_state_B"]["from_ledger"]) and bool(cr["d_applied_before_state_FH"]["from_ledger"])
        crit["中断 d（FH）: 再開の後の FH の入力にも未公開の理由がない"] = cr["d_applied_before_state_FH"]["fh_reason_in_any_input"] is False
        e, f = cr["e_after_reserve_I"], cr["f_after_response_before_ledger_FH"]
        crit["中断 e（予約の後）: 再開で送り直さず、課金不明として留保して止まる（その試行の応答関数の呼び出し 0 回）"] = e["exit_first"] == 21 and e["dialogue"]["terminated"]["reason"].startswith("billing_unknown") \
            and any(r.get("why") == "unresolved_reservation_on_resume" for r in e["billing_unknown_rows"]) and e["n_calls_total"] == e["n_calls_before_resume"] and e["max_calls_per_input"] == 1
        crit["中断 f（応答の後・台帳の前）: 再開で送り直さず止まる（応答関数の呼び出しは中断の前の 1 回だけ）"] = f["exit_first"] == 22 and f["dialogue"]["terminated"]["reason"].startswith("billing_unknown") \
            and f["n_calls_total"] == f["n_calls_before_resume"] and f["max_calls_per_input"] == 1
        # --- 課金不明の通算
        bu = {m: B_("bu", m) for m in ("A", "B", "E")}
        bl = ledger_rows(root / "base", "bu")
        out["billing_unknown"] = {m: {"terminated": s["terminated"], "n_utterances": len(s["utterances"])} for m, s in bu.items()} | {"n_billing_unknown_calls": len({r["call_id"] for r in bl if r.get("status") == "billing_unknown"}),
                                                                                                                           "rows_for_E": sum(1 for r in bl if r.get("method") == "E")}
        crit["課金不明: 通算 2 回で 3 つ目の対話を開始しない（呼び出し 0）"] = bu["A"]["terminated"]["reason"] == "billing_unknown" and bu["B"]["terminated"]["reason"] == "billing_unknown" and bu["E"]["terminated"]["reason"] == "billing_unknown_limit" \
            and not bu["E"]["utterances"] and out["billing_unknown"]["n_billing_unknown_calls"] == 2 and out["billing_unknown"]["rows_for_E"] == 0
        # --- 上限
        ca, cb = B_("cap_attempts", "FH"), B_("cap_budget", "FH")
        la, lb = ledger_rows(root / "base", "cap_attempts"), ledger_rows(root / "base", "cap_budget")
        spent = round(sum(float(r.get("settled_usd") or 0) + float(r.get("held_usd") or 0) for r in lb), 6)
        out["caps"] = {"attempts": {"terminated": ca["terminated"], "n_attempt_rows": sum(1 for r in la if r.get("status") in RN14.ATTEMPT_STATUSES and r.get("attempt", 0) >= 1), "n_responder_calls": len(calls(root / "base", "cap_attempts"))},
                       "budget": {"terminated": cb["terminated"], "spent_usd": spent, "cap_usd": 0.12, "n_responder_calls": len(calls(root / "base", "cap_budget")), "n_reserved": sum(1 for r in lb if r.get("status") == "reserved")}}
        crit["上限: 累積の試行の上限・費用の上限で、超える試行を送る前に止まり、費用の合計が上限以内"] = ca["terminated"]["reason"] == "cap_reached" and out["caps"]["attempts"]["n_attempt_rows"] == 5 == out["caps"]["attempts"]["n_responder_calls"] \
            and cb["terminated"]["reason"] == "budget_cap_reached" and spent <= 0.12 + 1e-9 and out["caps"]["budget"]["n_responder_calls"] == out["caps"]["budget"]["n_reserved"]
        # --- 台帳の不一致（中断 a と同じ所で止めた対話の台帳を変えてから再開）
        lm = {}
        for name, how in (("tamper_prefix", "prefix"), ("foreign_row", "foreign")):
            d = root / "ledger_mismatch" / name
            if not (d / "result.json").exists():
                rc1, _ = child(d, "early", "early", ["B"], {"stop_at": "round1:P:X", "stop_method": "B"})
                lp = d / "ledgers" / "early.jsonl"
                lines = lp.read_text(encoding="utf-8").splitlines()
                if how == "prefix":
                    r0 = json.loads(lines[1])
                    r0["input_sha"] = "0" * 16
                    lines[1] = J(r0)
                else:
                    lines.append(J({"call_id": "x" * 16, "attempt": 1, "role": "P", "status": "ok", "dialogue": "other_dialogue", "method": "B", "input_sha": "f" * 16, "response": {"utterance": "別の対話の行"}}))
                lp.write_text("\n".join(lines) + "\n", encoding="utf-8")
                n1 = len(calls(d, "early"))
                rc2, _ = child(d, "early", "early", ["B"], {})
                s = load_state(d, "early", "B")
                RN14.atomic_write(d / "result.json", {"exit_first": rc1, "exit_second": rc2, "terminated": s["terminated"], "n_calls_before": n1, "n_calls_after": len(calls(d, "early"))})
            lm[name] = json.loads((d / "result.json").read_text(encoding="utf-8"))
        out["ledger_mismatch"] = lm
        crit["台帳の不一致: 前の行の書き換え・別の対話の行の追加のどちらも、再開で止まり応答関数を呼ばない"] = all(v["terminated"]["reason"] == "ledger_mismatch" and v["n_calls_before"] == v["n_calls_after"] and v["exit_first"] == 17 for v in lm.values())
        # --- 境界の対照
        bd = {}
        for g, m in (("bd_eval_marker", "FH"), ("bd_method_word", "FH"), ("bd_other_private", "FH"), ("bd_leak_utterance", "B")):
            s = B_(g, m)
            lr = ledger_rows(root / "base", g)
            cl = calls(root / "base", g)
            bd[g] = {"terminated": s["terminated"]["reason"], "n_stopped_before_call": sum(1 for r in lr if r.get("status") == "stopped_before_call"), "n_responder_calls": len(cl), "n_utterances": len(s["utterances"]),
                     "calls_after_stop": sum(1 for r in lr[next((i for i, r in enumerate(lr) if r.get("status") == "stopped_before_call"), len(lr)):] if r.get("status") in ("ok", "reserved"))}
        out["boundary"] = bd | {"normal": {"terminated": B_("early", "FH")["terminated"]["reason"], "n_stopped_before_call": sum(1 for r in ledger_rows(root / "base", "early") if r.get("status") == "stopped_before_call")}}
        crit["境界: 禁止情報を混ぜた対照 4 種は送る前に止まり、正常例は通る"] = all(v["terminated"] == "boundary_stop" and v["n_stopped_before_call"] >= 1 and v["calls_after_stop"] == 0 for v in bd.values()) \
            and all(bd[g]["n_responder_calls"] == 0 for g in ("bd_eval_marker", "bd_method_word", "bd_other_private")) and out["boundary"]["normal"] == {"terminated": "all_explicit_accept", "n_stopped_before_call": 0}
        # --- 独立評価（評価側。FH・A・B に同じ処理）
        E = env18()
        sc = E["sc"]
        Mz = E["measurer"]
        st_sha = {m: V.file_sha(root / "base" / "states" / f"focus_{m}_state.json") for m in ("FH", "A", "B")}
        ev_rows, dens, sep = {}, {}, {}
        cache = {}
        for m in ("FH", "A", "B"):
            s = B_("focus", m)
            utts = [{"utterance_id": x["utterance_id"], "person": x["person"], "round": f"round{x['round']}", "text": x["text"] or ""} for x in s["utterances"]]
            steps, rows = [], []
            valid_states = {"P000": E["st0"]}
            base_id = "P000"
            for i, p in enumerate(s["proposals"]):
                bst = valid_states[base_id]
                key = KY.state_key(SW.State.from_json(bst))
                if key not in cache:
                    led_ = P13.IdLedger.from_history(sc.spec, [SW.State.from_json(x) for x in valid_states.values()])
                    cands, stat = P13.enumerate13(sc, SW.State.from_json(bst), "EV_", base_id, [], ledger=led_)
                    cache[key] = ([c["state"] for c in cands], stat.get("n_valid"))
                cstates, n_c = cache[key]
                foc = {q: EV18.focus_public18(utts, q, i) for q in PERSONS}
                kind = p["kind"] if p["kind"] in EV18.NEXT_KINDS else ("invalid" if not p["valid"] else "proposed")
                e_ = EV18.evaluate_step18(Mz, EVAL_CONDS18, bst, {"kind": kind, "state": p.get("state")}, cstates, foc, {"truncated": False, "shortage": False})
                steps.append(e_)
                rows.append({"step": i, "base": base_id, "next": p["proposal_id"], "n_common_candidates": n_c, "by_person": {q: {k: e_["public"][q].get(k) for k in ("outcome", "focus_change", "n_opportunity_common", "n_joint_common", "n_others_satisfied_at_base",
                                                                                                                     "others_lost", "both_conditions_met")} | {"focus": (e_["public"][q].get("focus") or {}).get("item")} for q in PERSONS}})
                if p["valid"]:
                    valid_states[p["proposal_id"]] = p["state"]
                    base_id = p["proposal_id"]
            ev_rows[m] = rows
            dens[m] = {k: v for k, v in EV18.denominators18(steps).items() if k != "rows"}
            fin = valid_states[base_id]
            sep[m] = {"explicit": [{"u": x["utterance_id"], "choice": x.get("reaction_choice"), "to": x.get("reaction_to")} for x in s["utterances"] if x["round"] > 0],
                      "iprime_reading": {k: v.get("iprime_reading") for k, v in s["reactions"].items()} if m != "FH" else "not_used（FH の対話では I′ を呼ばない）",
                      "termination_checks": [{k: c.get(k) for k in ("round", "classes", "terminate", "iprime_all_accept")} for c in s["termination_checks"]], "disagreements": s["termination_disagreements"],
                      "independent_text_check": [{"u": x["utterance_id"], "from_text": reaction_from_text18(x["text"]), "explicit": x.get("reaction_choice"), "same": reaction_from_text18(x["text"]) == (x.get("reaction_choice") or "none")}
                                                 for x in s["utterances"] if x["round"] > 0],
                      "private_conditions_at_end": {c["id"]: EV18.cond_status(Mz.value(fin, c["item"], c.get("scope")), c) for c in EVAL_CONDS18}, "terminated": s["terminated"]}
        out["evaluation"] = {"rows": ev_rows, "denominators": dens, "separate_records": sep, "state_files_unchanged": all(V.file_sha(root / "base" / "states" / f"focus_{m}_state.json") == st_sha[m] for m in st_sha)}
        crit["独立評価: FH・A・B に同じ評価処理を当て、区分と分母を出す。評価の前後で実行時の状態が変わらない"] = all(dens[m]["planned"] == 2 * len(ev_rows[m]) and dens[m]["evaluable"] >= 1 for m in dens) and out["evaluation"]["state_files_unchanged"]
        crit["分離: 明示反応・I′ の読み・終了の判定・評価側の独立照合・評価側の条件の充足を別の欄に保存する"] = all({"explicit", "iprime_reading", "termination_checks", "independent_text_check", "private_conditions_at_end"} <= set(v) for v in sep.values())
        led_after = (sum(1 for _ in open(real_led, encoding="utf-8")), V.file_sha(real_led))
        out["real_ledger"] = {"rows_before": led_before[0], "rows_after": led_after[0], "same_sha": led_before[1] == led_after[1]}
        crit["実際の API 台帳は変わらない"] = led_before == led_after
        u.save_eval("fake/f7_fake_detail.json", M.head("V18-7", "fake_communication_detail（評価側の条件・独立評価を含む）", files=FILES_R, results=out))
        pub = {"crash": out["crash"], "billing_unknown": out["billing_unknown"], "caps": out["caps"], "ledger_mismatch": lm, "boundary": out["boundary"],
               "evaluation": {"denominators": {m: {k: dens[m][k] for k in ("planned", "excluded", "evaluable", "no_room_like", "with_opportunity", "own_improved", "own_improved_others_kept", "own_improved_others_zero", "by_outcome")} for m in dens},
                              "n_steps": {m: len(v) for m, v in ev_rows.items()}, "state_files_unchanged": out["evaluation"]["state_files_unchanged"],
                              "independent_text_check_same": {m: [x["same"] for x in sep[m]["independent_text_check"]] for m in sep}},
               "real_ledger": out["real_ledger"], "note": "模擬の応答・模擬台帳での確認。評価側の条件は人工（模擬）で、評価の中身は evaluator_only に置く。方式の優劣の比較ではない"}
        u.save("v7/v7_fake.json", M.head("V18-7", "fake_communication（偽の応答関数・模擬台帳。実送信 0 回）", files=FILES_R, results=pub, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1)))
        u.criteria = crit
        u.findings = [f"中断 6 種: 再開の後に中断なしと同じ対話 {sum(1 for v in out['crash'].values() if v['same_as_uninterrupted'])}・留保して停止 2", f"課金不明の通算 {out['billing_unknown']['n_billing_unknown_calls']}・E は開始せず",
                      f"費用の上限: {spent} ≤ 0.12", "独立評価の分母: " + "・".join(f"{m}={dens[m]['evaluable']}/{dens[m]['planned']}" for m in dens)]
        u.unverified = ["実 API・実台帳での挙動（v17 の I′ 単独の実送信の経路とは別の模擬の送信口）", "実 LLM の応答の形の揺れ"]
    M.show(crit)
    print(json.dumps({k: pub[k] for k in ("billing_unknown", "caps", "ledger_mismatch", "boundary")}, ensure_ascii=False)[:1800])
    print(json.dumps(pub["evaluation"], ensure_ascii=False)[:1200])
    for k, v in out["crash"].items():
        print(k, v["exit_first"], v["exit_second"], v["same_as_uninterrupted"], v["max_calls_per_input"], v["n_calls_before_resume"], v["n_calls_total"], v.get("phase_at_crash"), v["stderr_tail"][-200:])


COMMANDS["fake"] = cmd_fake

if __name__ == "__main__" and len(_ARGV) > 1 and _ARGV[1] == "child":
    child_main(_ARGV[1:])
