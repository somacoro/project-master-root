"""pw-dev-v20: 実支援経路での巡・提案試行・有効案・再開の整合（依頼【2】。V20-2）。研究 API を使わない（偽の応答関数と模擬台帳だけ）。

  turns … (a) v19 の経路（runner19＋make_support19＋pipeline19。実際の pipeline を通す）で、配置のない試行・両者の無発話・本人役の技術失敗・欄の欠落の時の挙動を記録する（v19 のコードは読むだけ）
          (b) v20 の経路（runner20＋support20＋pipeline20。実際の pipeline を通す。候補集合 CS0）で、通常の複数巡・配置のない試行を挟む・変更なしの有効案・一人だけの発話・両者の無発話・反応欄だけ・
              配置のない試行と無発話の連続・配置のない試行の連続（上限）・今回だけの依頼／状況的な優先と配置のない試行・本人役の通信失敗・欄の欠落・再試行での回復・opening の反応欄の欠落・I′ の技術失敗
          (c) 同じ模擬入力で、中断なしと、途中で止めて別のプロセスで再開した時の、人物別記録・重み・提案・適用配置・終了理由の一致
          (d) 計画のない通常の対話で、pipeline20 の選択が pipeline19 と同じ（GEN20 の置き換えが通常の経路を変えない回帰）
  child … 中断の確認用の子プロセス（os._exit で止まる）
模擬の本人役・模擬の I′ は台本どおりに応答する（実 LLM の挙動ではない）。配置のない試行・変更なしの有効案は、候補の提供者の出力を空にする／基準案と同じ候補だけにする注入で作る（pipeline の経路はそのまま通る）。
"""
import copy
import hashlib
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19_run as R19  # noqa: E402  v19 の模擬の部品（読むだけ）
import spatial_step2_pw_v20 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w19 import config19 as C19  # noqa: E402
from plaza_backend.consensus_w19 import pipeline19 as PL19  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402
from plaza_backend.consensus_w20 import pipeline20 as PL20  # noqa: E402
from plaza_backend.consensus_w20 import runner20 as RN20  # noqa: E402
from plaza_backend.consensus_w20 import support20 as SP20  # noqa: E402

R18 = R19.R18
KB, V, H = R18.KB, R18.V, R18.H
T, W, lab, mk = R18.T, R18.W, R18.lab, R18.mk
OPEN, RX, RY, ACCEPT = R18.OPEN, R18.RX, R18.RY, R18.ACCEPT
NOUT, RX_ONLY = R19.NOUT, R19.RX_ONLY
PERSONS = R18.PERSONS
PYX = "/opt/miniconda3/envs/master-moc/bin/python"
FILES_T = M.FILES + (__file__,)
IMPL_T = ("python-backend/analysis/spatial_step2_pw_v20_turns.py", "python-backend/analysis/spatial_step2_pw_v20_gen.py", "python-backend/plaza_backend/consensus_w20/__init__.py",
          "python-backend/plaza_backend/consensus_w20/pipeline20.py", "python-backend/plaza_backend/consensus_w20/runner20.py", "python-backend/plaza_backend/consensus_w20/support20.py")
SIM = M.RUN20 / "v2" / "sim"
TT_X = T("今回はもう少し屋根の下の席を増やしてほしいです。", [W("covered_seats", "今回はもう少し屋根の下の席を増やしてほしい", pers="this_turn", t="op_request")], "request_change")
SIT_X = T("今回は中央の芝生より屋根の下の席を優先してほしいです。", [H.CMP("covered_seats", "lawn_area", "今回は中央の芝生より屋根の下の席を優先してほしい", "this_turn", "situational_priority")], "request_change")
OPEN_NORX = {p: dict(OPEN[p], raw={"utterance": OPEN[p]["text"]}) for p in PERSONS}           # opening の巡で reaction の欄がない（不正にしない）
P_NONE = {"text": "（応答なし）", "evidence": [], "raw_by_attempt": [None, None]}                 # 2 回とも応答がない（通信の失敗）
P_MISSING = {"text": "（欄の欠落）", "evidence": [], "raw_by_attempt": [{"reaction": {"choice": "hold", "to": None}}, {"reaction": {"choice": "hold", "to": None}}]}   # utterance の欄がない
P_RETRY = dict(RX[0], raw_by_attempt=[{"utterance": 123, "reaction": {"choice": "request_change", "to": None}}, None])    # 1 回目は型不正、2 回目は台本どおり（None＝台本の応答）
SCRIPTS20 = {
    "normal": {"X": [OPEN["X"], RX[0], RX[1], ACCEPT], "Y": [OPEN["Y"], RY[0], RY[0], ACCEPT]},
    "one_speaker": {"X": [OPEN["X"], RX[0], RX[1], ACCEPT], "Y": [OPEN["Y"], NOUT, RY[0], ACCEPT]},
    "both_silent": {"X": [OPEN["X"], NOUT, RX[1], ACCEPT], "Y": [OPEN["Y"], NOUT, RY[0], ACCEPT]},
    "rx_only": {"X": [OPEN["X"], RX_ONLY, RX[1], ACCEPT], "Y": [OPEN["Y"], RX_ONLY, RY[0], ACCEPT]},
    "tt": {"X": [OPEN["X"], TT_X, RX[1], ACCEPT, ACCEPT], "Y": [OPEN["Y"], RY[0], RY[0], ACCEPT, ACCEPT]},
    "sit": {"X": [OPEN["X"], SIT_X, RX[1], ACCEPT, ACCEPT], "Y": [OPEN["Y"], RY[0], RY[0], ACCEPT, ACCEPT]},
    "silence5": {"X": [OPEN["X"], NOUT, RX[1], ACCEPT, ACCEPT], "Y": [OPEN["Y"], NOUT, RY[0], ACCEPT, ACCEPT]},
    "p_none": {"X": [OPEN["X"], P_NONE, ACCEPT], "Y": [OPEN["Y"], RY[0], ACCEPT]},
    "p_missing": {"X": [OPEN["X"], RX[0], ACCEPT], "Y": [OPEN["Y"], P_MISSING, ACCEPT]},
    "p_retry": {"X": [OPEN["X"], P_RETRY, RX[1], ACCEPT], "Y": [OPEN["Y"], RY[0], RY[0], ACCEPT]},
    "open_norx": {"X": [OPEN_NORX["X"], RX[0], ACCEPT], "Y": [OPEN_NORX["Y"], RY[0], ACCEPT]},
    "i_fail": {"X": [OPEN["X"], T(R18.FAIL_TEXT, [W("covered_seats", "屋根の位置をもう少し考えてほしい")], "request_change"), RX[1], ACCEPT], "Y": [OPEN["Y"], T(R18.EMPTY_TEXT, [], "hold"), RY[0], ACCEPT]},
}
# V20-2b（補足）: 数量つきの今回だけの依頼（interpret15 の単位の規則で op_goal になる）。V20-2 の TT_X（数量なし・数えない項目）は interpret13 で事象にならなかった
TTQ_X = T("今回は屋根の下の席を2席にしてほしいです。", [W("covered_seats", "今回は屋根の下の席を2席にしてほしい", pers="this_turn", t="op_request", q={"value": 2, "unit": "席", "mode": "total"})], "request_change")
SCRIPTS20["ttq"] = {"X": [OPEN["X"], TTQ_X, RX[1], ACCEPT, ACCEPT, ACCEPT], "Y": [OPEN["Y"], RY[0], RY[0], ACCEPT, ACCEPT, ACCEPT]}
# 事例: (名前, 台本, 方式, 注入 {試行 ID: no_candidates・base_only}, 中断点の一覧)
CASES = [
    ("C01_normal", "normal", ["A", "B", "E", "FH"], {}, ["round1:P:Y", "before:round1:proposed", "round1:applied_before_state_append", "round2:I:X"]),
    ("C02_nolayout_mid", "normal", ["B"], {"P002": "no_candidates"}, ["round1:proposed", "round1:applied_before_state_append", "round2:P:X"]),
    ("C03_nochange", "normal", ["B"], {"P002": "base_only"}, ["round1:applied_before_state_append", "round2:I:Y"]),
    ("C04_one_speaker", "one_speaker", ["B"], {}, ["round1:P:Y", "round2:I:X"]),
    ("C05_both_silent", "both_silent", ["B"], {}, ["round1:P:Y", "round1:applied_before_state_append"]),
    ("C06_rx_only", "rx_only", ["B"], {}, ["round1:proposed"]),
    ("C07_silence_nolayout", "silence5", ["B"], {"P002": "no_candidates"}, ["round1:applied_before_state_append", "round2:P:Y", "before:round2:proposed"]),
    ("C08_two_nolayout", "normal", ["B"], {"P002": "no_candidates", "P003": "no_candidates"}, ["round2:applied_before_state_append"]),
    ("C09_thisturn_nolayout", "tt", ["B"], {"P002": "no_candidates"}, ["round2:applied_before_state_append"]),
    ("C10_thisturn_nochange", "tt", ["B"], {"P002": "base_only"}, ["round2:I:X"]),
    ("C11_situational_nolayout", "sit", ["B"], {"P002": "no_candidates"}, ["round1:proposed"]),
    ("C12_persona_none", "p_none", ["B", "FH"], {}, []),
    ("C13_persona_missing", "p_missing", ["B"], {}, []),
    ("C14_persona_retry", "p_retry", ["B"], {}, ["round1:P:X"]),
    ("C15_opening_norx", "open_norx", ["B"], {}, []),
    ("C16_iprime_fail", "i_fail", ["B"], {}, ["round1:I:X", "round2:P:X"]),
]
# v19 の経路で挙動を記録する事例（v19 のコードは変えない。注入は make_support19 と同じ呼び出しに候補の提供者の包みを足しただけ）
CASES19 = [("V19_normal", "normal", "B", {}), ("V19_nolayout_mid", "normal", "B", {"P002": "no_candidates"}), ("V19_both_silent", "both_silent", "B", {}), ("V19_one_speaker", "one_speaker", "B", {}),
           ("V19_nochange", "normal", "B", {"P002": "base_only"}), ("V19_persona_none", "p_none", "B", {}), ("V19_persona_missing", "p_missing", "B", {})]
BUDGET0 = R19.BUDGET0


def J(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, default=str)


def sha16(o):
    return hashlib.sha256(J(o).encode("utf-8")).hexdigest()[:16]


def textmap20():
    m = R19.textmap19()
    for sc in SCRIPTS20.values():
        for ts in sc.values():
            for t in ts:
                if t.get("text"):
                    m[t["text"]] = t["evidence"]
    return m


def persona_mock20(script):
    """台本の本人役。raw＝応答そのもの、raw_by_attempt＝通信の試行ごとの応答（None は台本どおりの応答）。それ以外は persona_mock18 と同じ。"""
    def f(body, a):
        p, pub = body["persona_id"], body["public"]
        n = sum(1 for h in pub["utterances"] if h["speaker"] == p)
        ts = script[p]
        t = ts[min(n, len(ts) - 1)]
        if "raw_by_attempt" in t:
            r = t["raw_by_attempt"][min(a, len(t["raw_by_attempt"])) - 1]
            if r is not None or t.get("text") in ("（応答なし）",):
                return copy.deepcopy(r)
        if "raw" in t:
            return copy.deepcopy(t["raw"])
        to = None
        if t.get("choice"):
            valid = [x["proposal_id"] for x in pub["proposals"] if x["valid"]]
            to = {"current": pub["current_proposal_id"], "previous": valid[-2] if len(valid) >= 2 else None, "none": None, "latest_attempt": (pub.get("latest_attempt") or {}).get("proposal_id")}[t.get("to", "current")]
        return {"utterance": t["text"], "reaction": {"choice": t.get("choice"), "to": to}}
    return f


def support19_injected(inject=None):
    """v19 の支援処理（make_support19 と同じ呼び出し）に、候補の提供者の注入だけを足した写し。v19 の経路の挙動の記録用。"""
    E = R18.env18()

    def f(utts, outs, failures, proposals, k, method, nid):
        cfg = dict(E["cfg"], apply_mode=method, max_proposals=None)
        env = EN13.PublicEnv13(E["spec"], cfg, name="E13_base")
        sched = C19.ScheduledEnv19(env, cfg, [(0, "CS0", None, EN13.provider13(log={}))])
        prov0 = sched.cand_provider()

        def prov(base_id, next_id, base_state, cx, named_ids=()):
            cands, meta = prov0(base_id, next_id, base_state, cx, named_ids)
            kind = (inject or {}).get(nid)
            if kind == "no_candidates":
                return [], dict(meta, injected="no_candidates")
            if kind == "base_only":
                return [c for c in cands if c["n_edits"] == 0], dict(meta, injected="base_only")
            return cands, meta
        us = [{"utterance_id": u["utterance_id"], "person": u["person"], "round": f"round{u['round']}", "text": u["text"]} for u in utts]
        outs2 = {u["utterance_id"]: outs[u["utterance_id"]] for u in utts if u["utterance_id"] in outs}
        fails = {u["utterance_id"]: failures[u["utterance_id"]] for u in utts if u["utterance_id"] in failures}
        for uid in [u["utterance_id"] for u in utts if u["utterance_id"] not in outs2 and u["utterance_id"] not in fails]:
            fails[uid] = {"kind": "technical_failure", "detail": "missing_output"}
        gp = [{"proposal_id": p["proposal_id"], "state": p["state"], "base_proposal_id": p["base_proposal_id"]} for p in proposals]
        inp = R4.build_support_input4(E["spec"], us, gp, (), cfg, None, None)
        rec = PL19.run_support19(inp, rules=KB.INT12, raw_outputs=outs2, failures=fails, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=prov, modes=["A", "B", "E"],
                                 select_rounds={k}, iprime_version=IP16.IPRIME16_VERSION, output_origin="mock", ignore_internal_termination=True)
        rr = rec["rounds"][-1]
        base_pid = proposals[-1]["proposal_id"] if proposals else "P000"
        com = {"proposal_id": nid, "base_proposal_id": base_pid, "internal_termination": rr.get("internal_termination18"),
               "pipeline_rounds": [{"round": r["round"], "base": r["base"], "next": r.get("next"), "selection_skipped": r.get("selection_skipped"), "terminated": r.get("terminated")} for r in rec["rounds"]]}
        if rr.get("next") != nid:
            reason = rr.get("terminated") or ("selection_skipped" if rr.get("selection_skipped") else "unknown")
            return dict(com, kind=reason, valid=False, has_layout=False, state=None, detail={"pipeline_terminated": rec["terminated"], "last_round": rr["round"], "pipeline_next": rr.get("next")})
        pl = rec["proposals"][-1]
        ch = rr["selection"][method]
        return dict(com, kind="proposed", valid=True, has_layout=True, state=pl["state"], state_key=pl["state_key14"], env_key=pl["env_key"], ops_text=ch.get("ops_text"), cand_id=ch.get("chosen"))
    return f


def make_cfg20(group, method, script_key, run_dir, recorder, ii, support, v19=False, stop_at=None):
    resp = {"P": recorder.wrap("P", persona_mock20(SCRIPTS20[script_key])), "I": recorder.wrap("I", R18.iprime_mock18(textmap20())), "FH": recorder.wrap("FH", R19.fh_mock19())}
    cfg = R18.make_cfg18(group, method, "early", run_dir, recorder, ii, max_proposals=10, stop_at=stop_at, responders=resp, support=support)
    E = R18.env18()
    cfg["meta_base"] = dict(cfg["meta_base"], impl=RN19.RUNNER19_VERSION if v19 else RN20.RUNNER20_VERSION, condition="v19-mock-path-check" if v19 else "v20-mock-dev")
    cfg["initial_state_key"] = R19.KY.state_key(R19.SW.State.from_json(E["st0"]))
    cfg["max_consecutive_no_layout"] = 2
    return cfg


def run_one(args):
    """一つの事例・方式を実行する（中断点があれば、その点で子プロセスが止まる）。戻り値は状態の要約。"""
    case, script_key, method, inject, run_dir, stop_at, v19 = args
    run_dir = Path(run_dir)
    t0 = time.time()
    ledger = RL13.TempLedger(run_dir / "ledgers" / f"{case}_{method}.jsonl")
    T_ = RN19.Transport19(ledger, R18.markers18(), max_attempts=2, budget=BUDGET0)
    rec = R18.Recorder18(run_dir / "mock_calls" / f"{case}_{method}.jsonl")
    ii = R18.make_render18(run_dir, case)(R18.env18()["st0"], "P000")
    keep = []
    if v19:
        sup = support19_injected(inject)
        cfg = make_cfg20(case, method, script_key, run_dir, rec, ii, sup, v19=True, stop_at=stop_at)
        R = RN19.Runner19(cfg, T_)
    else:
        sup = SP20.make_support20(R18.env18(), KB.INT12, cs_name="CS0", spec_cs=None, iprime_version=IP16.IPRIME16_VERSION, origin="mock", keep=keep, inject=inject)
        cfg = make_cfg20(case, method, script_key, run_dir, rec, ii, sup, stop_at=stop_at)
        R = RN20.Runner20(cfg, T_)
    if R.stop_before_start:
        return case, method, {"stop_before_start": R.stop_before_start}
    try:
        s = R.run()
    except RL13.BoundaryStop as e:
        return case, method, {"boundary_stop": str(e)[:200]}
    return case, method, {"sec": round(time.time() - t0, 1), "keep": keep, "terminated": s["terminated"]}


def state_of(run_dir, case, method):
    return json.loads((Path(run_dir) / "states" / f"{case}_{method}_state.json").read_text(encoding="utf-8"))


def signature(s):
    """中断なしと再開後で比べる値（時間・再開の回数・保存の段階は除く）。"""
    tr = {aid: {k: t.get(k) for k in ("plan", "records_export", "weights", "chosen", "selection_status", "unmet_chosen", "unmet_expired", "effective_this_turn", "candidates", "rounds", "interpretation")} for aid, t in s.get("support_trace", {}).items()}
    return {"terminated": {k: v for k, v in (s["terminated"] or {}).items() if k not in ("detail",)},
            "proposals": [{k: p.get(k) for k in ("proposal_id", "class19", "raw_kind", "valid", "state_key", "base_proposal_id", "cand_id", "ops_text")} for p in s["proposals"]],
            "attempt_log": s["attempt_log"], "utterances": [{k: u.get(k) for k in ("utterance_id", "text", "output_class", "about", "reaction_choice", "reaction_to", "status")} for u in s["utterances"]],
            "iprime": {uid: {k: v.get(k) for k in ("status", "evidence_class", "base")} for uid, v in s["iprime"].items()}, "termination_checks": [{k: c.get(k) for k in ("round", "classes", "terminate")} for c in s["termination_checks"]],
            "support_trace": tr}


def fresh_dir(p):
    p = Path(p)
    if not p.exists():
        return p
    n = 1
    while Path(f"{p}.rerun{n}").exists():
        n += 1
    return Path(f"{p}.rerun{n}")


def child_main(argv):
    a = json.loads(argv[0])
    run_one((a["case"], a["script"], a["method"], a["inject"], a["run_dir"], a["stop_at"], a.get("v19", False)))


def run_child(case, script, method, inject, run_dir, stop_at, v19=False):
    arg = json.dumps({"case": case, "script": script, "method": method, "inject": inject, "run_dir": str(run_dir), "stop_at": stop_at, "v19": v19}, ensure_ascii=False)
    r = subprocess.run([PYX, str(Path(__file__).resolve()), "child", arg], cwd=str(HERE.parent), env=dict(os.environ, PLAZA_API_DISABLED="1"), capture_output=True, text=True)
    return r.returncode, r.stderr[-600:]


def _resume_task(args):
    case, script, method, inject, rdir, stop_at = args
    rc, err = run_child(case, script, method, inject, rdir, stop_at)
    st_exists = (Path(rdir) / "states" / f"{case}_{method}_state.json").exists()
    _, _, o = run_one((case, script, method, inject, str(rdir), None, False))
    return case, method, stop_at, {"child_rc": rc, "child_err": err if rc not in (17, 18, 19) else None, "state_saved_before_resume": st_exists, "resume": o}


# ------------------------------------------------------------------------------------ 検査（v20 の経路）
def check_v20(s, inject):
    """一つの対話の状態について、巡・試行・有効案・基準案・記録の整合を確かめる。戻り値: {基準: 合否}, 補足。"""
    out, info = {}, {}
    al, props = s["attempt_log"], s["proposals"]
    out["試行の記録が巡 0 から連続し、試行 ID が P{巡+1}"] = all(a["round"] == f"round{j}" and a["proposal_id"] == f"P{j + 1:03d}" and a["attempt_index"] == j + 1 for j, a in enumerate(al))
    lv, ok_base = "P000", True
    for a in al:
        ok_base &= a["base"] == lv
        if a["valid"]:
            lv = a["proposal_id"]
    out["各試行の基準案が、それまでの最新の有効案"] = ok_base
    ok_about = all(u["about"] == (next((a["base"] for a in al if a["round"] == f"round{u['round']}"), u["about"])) for u in s["utterances"])
    out["発話の参照の案（about）が、その巡の試行の基準案"] = ok_about
    tr_ok, dup_ok, plan_ok = True, True, True
    for aid, tr in s.get("support_trace", {}).items():
        k = int(aid[1:]) - 1
        rs = tr["rounds"]
        tr_ok &= [r["round"] for r in rs] == [f"round{j}" for j in range(k + 1)] and not any(r.get("selection_skipped") for r in rs)
        plan_ok &= all(r["base"] == p["base_id"] for r, p in zip(rs, tr["plan"])) and [p["kind"] for p in tr["plan"]][:-1] == ["follow" if a["valid"] else "no_layout" for a in al[:k]]
        uids = [x["utterance_id"] for x in tr["interpretation"]]
        dup_ok &= len(uids) == len(set(uids)) and set(uids) == {u["utterance_id"] for u in s["utterances"] if u["text"] and u["round"] <= k}
    out["支援処理の各呼び出しで、巡 0 から今回の巡までを飛ばさず処理し、選択を飛ばした巡がない"] = tr_ok
    out["支援処理の各呼び出しの巡の基準案が計画と同じで、計画の区分が試行の記録と同じ"] = plan_ok
    out["各呼び出しで、本文のある発話をちょうど 1 回ずつ解釈し、本文のない発話を解釈しない"] = dup_ok
    out["有効案を失わない（提示済みの有効案が全て支援処理の計画の follow にある）"] = all(sorted(a["attempt_id"] for a in tr["plan"] if a["kind"] == "follow") == sorted(a["proposal_id"] for a in al[:int(aid[1:]) - 1] if a["valid"]) for aid, tr in s.get("support_trace", {}).items())
    inj_ok = True
    for aid, kind in inject.items():
        a = next((x for x in al if x["proposal_id"] == aid), None)
        if a is None:
            continue
        inj_ok &= (kind == "no_candidates" and a["class"] == "no_candidates" and not a["valid"]) or (kind == "base_only" and a["class"] == "no_change" and a["valid"])
    out["注入した試行の区分（候補なし＝配置のない試行、基準案だけ＝変更なしの有効案）"] = inj_ok
    info["classes"] = [a["class"] for a in al]
    info["terminated"] = (s["terminated"] or {}).get("reason")
    return out, info


def thisturn_info(s):
    """今回だけの依頼・状況的な優先が、どの試行の選択に使われたか（記録だけ）。"""
    rows = {}
    for aid, tr in sorted(s.get("support_trace", {}).items()):
        conds = tr.get("conditions_at_choice") or {}
        tt = sorted({(c.get("person"), c.get("item"), c.get("utterance_id"), c.get("valid"), c.get("met")) for c in (conds.get("B") or []) if c.get("valid") == "this_turn"}, key=str)
        eff = tr.get("effective_this_turn") or {}
        rows[aid] = {"base": tr["plan"][-1]["base_id"], "this_turn_conditions_B": [list(x) for x in tt], "unmet_expired": tr.get("unmet_expired"),
                     "situational_used": {p: [x for x in (eff.get(p) or {}).get("used_in_selection") or [] if "situational" in J(x)] for p in PERSONS},
                     "records_unmet_expired": {p: [r for r in (tr.get("records_export") or {}).get(p) or [] if r.get("type") == "unmet_op_expired18"] for p in PERSONS}}
    return rows


COND = {
    "request": "【2】", "purpose": "実支援経路（runner・pipeline・支援関数）で、巡・提案試行・有効案・発話の参照の案・次案の基準案を区別し、配置のない試行・変更なしの有効案・一人だけの発話・両者の無発話・反応欄だけ・それらの連続・途中の保存と再開で、"
                                    "最新の有効案から正しい状態で次案生成へ進むこと。本人役・I′ の出力の区分（正常な無発話・反応のみ・欄の欠落・型不正・通信失敗・I′ の技術失敗）",
    "paths": {"v19": "runner19＋make_support19（の写しに候補の提供者の注入だけを足したもの）＋pipeline19。実際の pipeline を通す（代用の支援処理ではない）",
              "v20": "runner20＋support20＋pipeline20。実際の pipeline を通す。候補集合 CS0・方式 B（通常の事例だけ A・B・E・FH）",
              "stub": "v19 の stub_support19 の試験（V19-6・V19-7）は選択を通さない代用の支援処理だった（区別のため、今回は使わない）"},
    "cases": [{"name": c[0], "script": c[1], "methods": c[2], "inject": c[3], "resume_points": c[4]} for c in CASES], "cases_v19": [{"name": c[0], "script": c[1], "method": c[2], "inject": c[3]} for c in CASES19],
    "injection": "配置のない試行＝候補の提供者の出力を空にする（pipeline は候補なしの経路を通る）。変更なしの有効案＝候補を基準案と同じ配置（編集 0）だけにする（pipeline は選択・適用の経路を通り、適用後の鍵が基準案と同じ）",
    "criteria_v20_each_dialogue": ["試行の記録が巡 0 から連続し、試行 ID が P{巡+1}", "各試行の基準案が、それまでの最新の有効案", "発話の参照の案（about）が、その巡の試行の基準案", "支援処理の各呼び出しで、巡 0 から今回の巡までを飛ばさず処理し、選択を飛ばした巡がない",
                                   "支援処理の各呼び出しの巡の基準案が計画と同じで、計画の区分が試行の記録と同じ", "各呼び出しで、本文のある発話をちょうど 1 回ずつ解釈し、本文のない発話を解釈しない", "有効案を失わない（提示済みの有効案が全て支援処理の計画の follow にある）",
                                   "注入した試行の区分（候補なし＝配置のない試行、基準案だけ＝変更なしの有効案）"],
    "expected_termination": {"C01_normal": "all_explicit_accept", "C02_nolayout_mid": "all_explicit_accept", "C03_nochange": "all_explicit_accept", "C04_one_speaker": "all_explicit_accept", "C05_both_silent": "all_explicit_accept",
                             "C06_rx_only": "all_explicit_accept", "C07_silence_nolayout": "all_explicit_accept", "C08_two_nolayout": "consecutive_no_layout_attempts", "C09_thisturn_nolayout": "all_explicit_accept",
                             "C10_thisturn_nochange": "all_explicit_accept", "C11_situational_nolayout": "all_explicit_accept", "C12_persona_none": "technical_failure", "C13_persona_missing": "technical_failure",
                             "C14_persona_retry": "all_explicit_accept", "C15_opening_norx": "all_explicit_accept", "C16_iprime_fail": "all_explicit_accept"},
    "expected_persona": {"C12_persona_none": "communication_failure", "C13_persona_missing": "invalid_output（missing_field:utterance）", "C14_persona_retry": "1 回目 type:utterance の不正、2 回目で回復",
                         "C15_opening_norx": "opening の reaction の欄の欠落を不正にせず、欠落として記録", "C16_iprime_fail": "I′ の技術失敗（2 回応答なし）を technical_failure として渡し、空の根拠にしない"},
    "resume": "各中断点で子プロセスを止め（os._exit）、別のプロセスで同じ実行の場所から再開する。中断なしの実行の署名（終了理由・提案・試行の記録・発話・I′ の区分・終了の判定・支援処理の記録〔巡の計画・人物別記録・重み・選択・未達の記録〕）と一致すること",
    "regression": "C01_normal の方式 B で、v20 の経路と v19 の経路（V19_normal）の提案の配置の鍵・選んだ候補が同じ",
    "v19_expected_issues": {"V19_nolayout_mid": "配置のない試行の次の巡で、pipeline が P002 を選択を飛ばした巡として止まり、実装上の異常で対話が止まる（不具合の再現）", "V19_both_silent": "両者無発話の巡が巡の並びから消え、試行 ID がずれて実装上の異常で止まる",
                            "V19_persona_none": "本人役の通信失敗が本文なしの発話として続行される", "V19_persona_missing": "utterance の欄の欠落が無発話として通る"},
    "not_claimed": "模擬の応答での動作確認。実 LLM の応答の分布・抽出の挙動は確かめていない。候補集合 CS1 は通常の経路（V20-1 の再計算）以外では確かめていない",
}


def cmd_turns(a):
    from multiprocessing import Pool
    M.conditions("V20-2_turns", COND, extra_sources=(HERE / "spatial_step2_pw_v20_gen.py",))
    with M.Unit("V20-2_turns", files=FILES_T, impl_files=IMPL_T, implemented="consensus_w20（pipeline20・runner20・support20）と試験") as u:
        crit, out = {}, {}
        base = fresh_dir(SIM)
        base.mkdir(parents=True, exist_ok=True)
        tasks = [(c[0], c[1], m, c[3], str(base / "main"), None, False) for c in CASES for m in c[2]] + [(n, sk, m, inj, str(base / "v19path"), None, True) for n, sk, m, inj in CASES19]
        res = {}
        t0 = time.time()
        with Pool(min(a.procs, len(tasks))) as pool:
            for case, method, o in pool.imap_unordered(run_one, tasks, chunksize=1):
                res[(case, method)] = o
                print(f"  {case} {method}: {(o.get('terminated') or {}).get('reason')} {o.get('sec')}s", flush=True)
        out["sec_main"] = round(time.time() - t0, 1)
        # (a) v19 の経路
        v19rows = {}
        for n, sk, m, inj in CASES19:
            s = state_of(base / "v19path", n, m)
            v19rows[n] = {"terminated": s["terminated"], "classes": [x["class"] for x in s["attempt_log"]], "raw_kinds": [x["raw_kind"] for x in s["attempt_log"]],
                          "output_classes": [x.get("output_class") for x in s["utterances"]], "statuses": [x.get("status") for x in s["utterances"]],
                          "iprime": {uid: v.get("evidence_class") for uid, v in s["iprime"].items()}, "texts_none": [x["utterance_id"] for x in s["utterances"] if not x["text"]],
                          "last_detail": (s["terminated"] or {}).get("detail")}
        out["v19_path"] = v19rows
        v19_iss = {"V19_nolayout_mid": v19rows["V19_nolayout_mid"]["terminated"]["reason"] == "implementation_error" and "selection_skipped" in v19rows["V19_nolayout_mid"]["raw_kinds"],
                   "V19_both_silent": v19rows["V19_both_silent"]["terminated"]["reason"] == "implementation_error" and "unknown" in v19rows["V19_both_silent"]["raw_kinds"],
                   "V19_persona_none": "technical_failure" in v19rows["V19_persona_none"]["output_classes"] and v19rows["V19_persona_none"]["terminated"]["reason"] != "technical_failure",
                   "V19_persona_missing": v19rows["V19_persona_missing"]["terminated"]["reason"] == "all_explicit_accept" and "reaction_only" in v19rows["V19_persona_missing"]["output_classes"]}
        out["v19_issue_reproduced"] = v19_iss
        crit["v19 の経路の現象を実際の pipeline で記録した（配置のない試行の次の巡・両者無発話の巡で止まる、本人役の失敗・欄の欠落を無発話として続行する）"] = all(v19_iss.values())
        # (b) v20 の経路
        rows, all_ok, term_ok = {}, True, True
        for c in CASES:
            for m in c[2]:
                s = state_of(base / "main", c[0], m)
                ck, info = check_v20(s, c[3])
                rows[f"{c[0]}|{m}"] = {"criteria": ck, **info, "output_classes": [x.get("output_class") for x in s["utterances"]], "iprime": {uid: v.get("evidence_class") for uid, v in s["iprime"].items()},
                                       "persona_failure": [x.get("failure") for x in s["utterances"] if x.get("failure")], "counts": s.get("counts"), "sec": res[(c[0], m)].get("sec"),
                                       "support_sec": [k_["sec"] for k_ in res[(c[0], m)].get("keep") or []], "thisturn": thisturn_info(s) if c[0] in ("C09_thisturn_nolayout", "C10_thisturn_nochange", "C11_situational_nolayout") else None}
                all_ok &= all(ck.values())
                term_ok &= (s["terminated"] or {}).get("reason") == COND["expected_termination"][c[0]]
        out["v20_path"] = rows
        crit["v20 の経路の全ての事例・方式で、巡・試行・有効案・基準案・解釈の整合の基準を全て満たす"] = all_ok
        crit["v20 の経路の全ての事例・方式の終了理由が、事前に書いた期待と同じ"] = term_ok
        pf = {n: rows[f"{n}|B"] for n in ("C12_persona_none", "C13_persona_missing", "C14_persona_retry", "C15_opening_norx", "C16_iprime_fail")}
        pchk = {"C12": (pf["C12_persona_none"]["persona_failure"] or [{}])[0].get("kind") == "communication_failure" and rows["C12_persona_none|FH"]["terminated"] == "technical_failure",
                "C13": (pf["C13_persona_missing"]["persona_failure"] or [{}])[0].get("kind") == "invalid_output" and all(x.get("error") == "missing_field:utterance" for x in pf["C13_persona_missing"]["persona_failure"][0]["attempts"]),
                "C14": "technical_failure" not in pf["C14_persona_retry"]["output_classes"] and pf["C14_persona_retry"]["terminated"] == "all_explicit_accept",
                "C15": pf["C15_opening_norx"]["output_classes"][:2] == ["utterance_only", "utterance_only"],
                "C16": "technical_failure" in pf["C16_iprime_fail"]["iprime"].values() and "normal_empty" in pf["C16_iprime_fail"]["iprime"].values()}
        s14 = state_of(base / "main", "C14_persona_retry", "B")
        l14 = [r for r in R19.ledger_rows(base / "main" / "ledgers" / "C14_persona_retry_B.jsonl") if r.get("role") == "P" and r.get("round") == 1 and r.get("person") == "X"]
        pchk["C14_ledger"] = [r["status"] for r in l14 if r["status"] in ("invalid_output", "ok")] == ["invalid_output", "ok"] and l14[[r["status"] for r in l14].index("invalid_output")].get("error") == "type:utterance"
        s15 = state_of(base / "main", "C15_opening_norx", "B")
        pchk["C15_missing_recorded"] = all((u.get("output_info") or {}).get("missing_fields") == ["reaction"] for u in s15["utterances"] if u["round"] == 0)
        s05 = state_of(base / "main", "C06_rx_only", "B")
        pchk["C06_rx_only"] = [u["output_class"] for u in s05["utterances"] if u["round"] == 1] == ["reaction_only", "reaction_only"] and all(s05["iprime"][u["utterance_id"]]["evidence_class"] == "not_called_reaction_only" for u in s05["utterances"] if u["round"] == 1)
        out["persona_iprime_checks"] = pchk
        crit["本人役の通信失敗・欄の欠落・型不正（再試行で回復）・opening の反応欄の欠落・反応欄だけ・I′ の技術失敗を区別し、失敗を無発話・受容・空の根拠に変換しない"] = all(pchk.values())
        # (d) 回帰
        s20 = state_of(base / "main", "C01_normal", "B")
        s19 = state_of(base / "v19path", "V19_normal", "B")
        reg = {"v20": [(p["proposal_id"], p.get("state_key"), p.get("cand_id")) for p in s20["proposals"]], "v19": [(p["proposal_id"], p.get("state_key"), p.get("cand_id")) for p in s19["proposals"]],
               "v20_terminated": s20["terminated"]["reason"], "v19_terminated": s19["terminated"]["reason"]}
        out["regression_v19_v20_normal"] = reg
        crit["計画のない通常の対話（巡の欠けがない）で、v20 の経路の提案が v19 の経路と同じ（配置の鍵・選んだ候補・終了理由）"] = reg["v20"] == reg["v19"] and reg["v20_terminated"] == reg["v19_terminated"]
        # (c) 中断と再開
        rtasks = []
        for c in CASES:
            for pt in c[4]:
                for m in (["B"] if "B" in c[2] else c[2][:1]):
                    rtasks.append((c[0], c[1], m, c[3], str(base / "resume" / f"{c[0]}_{m}_{pt.replace(':', '_')}"), pt))
        rres = {}
        t1 = time.time()
        with Pool(min(a.procs, len(rtasks))) as pool:
            for case, m, pt, o in pool.imap_unordered(_resume_task, rtasks, chunksize=1):
                rres[(case, m, pt)] = o
                print(f"  resume {case} {m} {pt}: rc={o['child_rc']}", flush=True)
        out["sec_resume"] = round(time.time() - t1, 1)
        rrows, r_ok = {}, True
        for (case, m, pt), o in sorted(rres.items()):
            rd = base / "resume" / f"{case}_{m}_{pt.replace(':', '_')}"
            s_r = state_of(rd, case, m)
            s_m = state_of(base / "main", case, m)
            same = sha16(signature(s_r)) == sha16(signature(s_m))
            diff = [k for k in signature(s_m) if J(signature(s_m)[k]) != J(signature(s_r)[k])]
            led = R19.ledger_rows(rd / "ledgers" / f"{case}_{m}.jsonl")
            dup_ok = len({r["call_id"] for r in led if r.get("status") == "ok"}) == sum(1 for r in led if r.get("status") == "ok")
            app = [r["proposal_id"] for r in led if r.get("status") == "applied"]
            rrows[f"{case}|{m}|{pt}"] = {"child_rc": o["child_rc"], "child_err": o["child_err"], "resumed": s_r.get("resumed"), "same_signature": same, "differs_in": diff, "no_duplicate_ok_call": dup_ok,
                                         "applied_rows": app, "applied_once_each": len(app) == len(set(app)), "replayed_rows": sum(1 for r in led if r.get("status") == "replayed"),
                                         "stopped_at_point": o["child_rc"] in (17, 18, 19)}
            r_ok &= same and dup_ok and len(app) == len(set(app)) and o["child_rc"] in (17, 18, 19)
        out["resume"] = rrows
        crit["全ての中断点で子プロセスが止まり、別のプロセスの再開の結果が中断なしと同じ（人物別記録・重み・提案・適用配置・終了理由）。成功した呼び出しの二重の記録・二重の適用がない"] = r_ok
        # 本人役・FH の入力に支援処理の記録が入らない
        leak = []
        for c in CASES:
            for m in c[2]:
                for r in R18.Recorder18(base / "main" / "mock_calls" / f"{c[0]}_{m}.jsonl").rows():
                    if r["role"] in ("P", "FH") and any(w in J(r) for w in ("support_trace", "records_export", "weights")):
                        leak.append(f"{c[0]}|{m}|{r['role']}")
        bodies = []
        for c in CASES:
            for m in c[2]:
                s = state_of(base / "main", c[0], m)
                bodies.append(any(w in J(s["proposals"]) for w in ("support_trace20",)))
        out["boundary"] = {"recorder_leaks": leak, "trace_in_proposals": sum(bodies)}
        crit["支援処理の記録（support_trace）が本人役・FH の入力の形に入らず、提示した案の記録にも残らない（状態の support_trace にだけある）"] = not leak and not any(bodies)
        u.criteria = crit
        u.save("v2/v2_turns.json", M.head("V20-2_turns", "turns_resume_check", FILES_T, criteria=crit, sim_dir=M.rel_root(base), **out))
        u.findings = [f"v19 の経路の現象の再現 {sum(v19_iss.values())}/{len(v19_iss)}", f"v20 の事例・方式 {len(rows)}（基準を全て満たす {sum(all(r['criteria'].values()) for r in rows.values())}）",
                      f"再開 {len(rrows)} 件のうち一致 {sum(r['same_signature'] for r in rrows.values())}"]
        M.show(crit)
        print(json.dumps({"v19": {k: (v["terminated"] or {}).get("reason") for k, v in v19rows.items()}, "v19_issue": v19_iss, "v20": {k: (v["terminated"], v["classes"], {q: x for q, x in v["criteria"].items() if not x}) for k, v in rows.items()},
                          "persona": pchk, "regression": reg, "resume_bad": {k: v for k, v in rrows.items() if not (v["same_signature"] and v["stopped_at_point"])}, "sec": [out["sec_main"], out["sec_resume"]]}, ensure_ascii=False, default=str)[:6000])


# ------------------------------------------------------------------------------------ V20-2b（補足）: 数量つきの今回だけの依頼
CASES_TT = [  # (名前, 方式, 注入, 中断点, 依頼の後の最初の有効案)
    ("T01_ttq_normal", ["A", "B", "E"], {}, ["round1:applied_before_state_append", "round2:I:X"], "P002"),
    ("T02_ttq_nolayout", ["B"], {"P002": "no_candidates"}, ["before:round2:proposed", "round2:I:X", "round2:applied_before_state_append", "round3:P:X"], "P003"),
    ("T03_ttq_nochange", ["B"], {"P002": "base_only"}, ["round1:applied_before_state_append", "round2:I:X"], "P002"),
    ("T04_ttq_nolayout_nochange", ["B"], {"P002": "no_candidates", "P003": "base_only"}, ["round2:applied_before_state_append", "round3:I:X"], "P003"),
]
CASES_TT19 = [("V19_ttq_normal", "B", {}), ("V19_ttq_nochange", "B", {"P002": "base_only"})]
REQ_UID = "round1-X"
COND_TT = {
    "request": "【2】【3】", "unit": "V20-2b_turns_tt（V20-2 の補足。V20-2 の基準と出力は変えない）",
    "why": "V20-2 の C09・C10 の今回だけの依頼（『今回はもう少し屋根の下の席を増やしてほしい』。数量なし・covered_seats は数える項目でない）は、interpret13 の op_request の規則で水準が決まらず、事象・記録・拒否のどれにもならなかった（黙って落ちる）。"
           "このため C09・C10 は、配置のない試行・変更なしの有効案をまたぐ今回だけの依頼の経路を通っていなかった。V20-2 の基準は巡・試行の整合だけを見ていたので合格になっている（合格を数え直さない）",
    "interpretation_not_changed": "解釈の規則は変えない（v19 と同じ）。数量なしの依頼が黙って落ちることは発見として記録し、扱い（保留の記録にする等）は判断事項にする",
    "script": {"request": TTQ_X["text"], "evidence": "op_request・this_turn・covered_seats・quantity 2 席（total）", "rounds": "X: opening・依頼・RX[1]・受容…／Y: opening・RY[0]・RY[0]・受容…"},
    "cases": [{"name": c[0], "methods": c[1], "inject": c[2], "resume_points": c[3], "first_valid_after_request": c[4]} for c in CASES_TT], "cases_v19": [{"name": c[0], "method": c[1], "inject": c[2]} for c in CASES_TT19],
    "expected": {"scope_of_request": "依頼は基準案 P001 に対する今回の依頼。基準案が P001 の呼び出し（配置のない試行を挟んでも基準案は P001 のまま）の選択の達成条件に入り、新しい有効案（変更なしを含む）の後の呼び出しには入らない",
                 "unmet": "依頼の後の最初の有効案で未達なら、その試行の適用の後に未達の記録をちょうど 1 件書き、以後の全ての呼び出しの人物別記録に 1 件だけ残る（再開をまたいでも二重にならない）。達成なら記録しない",
                 "not_persistent": "依頼を継続の希望・水準にしない", "v19": "v19 の経路では未達の記録が選択の呼び出しの中だけにあり、次の呼び出しの人物別記録に残らない（版の差の再現。配置のない試行は v19 の経路では止まるので通常と変更なしだけ）"},
    "criteria_each": ["依頼が op_goal（今回だけ・基準案 P001）として解釈される", "基準案が P001 で選択のある呼び出しの達成条件にだけ依頼が入る", "未達の記録が、最初の有効案の試行にだけ、未達の時だけ 1 件",
                      "最初の有効案より後の呼び出しの人物別記録に未達の記録がちょうど 1 件（それ以前は 0 件）", "依頼が継続の希望・水準の記録にならない"],
    "not_claimed": "模擬の応答での確認。依頼を次の案へ持ち越す・却下の理由を本人役に示す・自動の再提案は実装しない（依頼【3】）",
}


def tt_check(s, first_valid):
    out, info = {}, {}
    tr = s.get("support_trace", {})
    req = []
    for aid, t in tr.items():
        for c in (t.get("conditions_at_choice") or {}).get("B") or []:
            if c.get("utterance_id") == REQ_UID:
                req.append((aid, c.get("source"), c.get("valid"), c.get("met")))
    rec_rows = {aid: [r for r in (t.get("records_export") or {}).get("X") or [] if REQ_UID in (r.get("utterance_ids") or [])] for aid, t in tr.items()}
    og = [r for rows in rec_rows.values() for r in rows if r.get("type") in ("op_goal", "op_goals", "op_goal13")]
    info["record_types_for_request"] = {aid: sorted({r.get("type") for r in rows}) for aid, rows in rec_rows.items()}
    out["依頼が op_goal（今回だけ・基準案 P001）として解釈される"] = any(x[1] == "op_goal" and x[2] == "this_turn" for x in req) or bool(og)
    with_choice = {aid for aid, t in tr.items() if (t.get("conditions_at_choice") or {}).get("B") is not None and t.get("chosen")}
    in_cond = {x[0] for x in req}
    base_p001 = {aid for aid, t in tr.items() if t["plan"][-1]["base_id"] == "P001"}
    out["基準案が P001 で選択のある呼び出しの達成条件にだけ依頼が入る"] = in_cond == (base_p001 & with_choice)
    met_at_first = next((x[3] for x in req if x[0] == first_valid), None)
    ue = {aid: [r for r in ((t.get("unmet_expired") or {}).get("rows") or []) if r.get("utterance_id") == REQ_UID] for aid, t in tr.items()}
    exp_n = 1 if met_at_first is False else 0
    out["未達の記録が、最初の有効案の試行にだけ、未達の時だけ 1 件"] = len(ue.get(first_valid, [])) == exp_n and all(not v for aid, v in ue.items() if aid != first_valid)
    later = [aid for aid in tr if int(aid[1:]) > int(first_valid[1:])]
    earlier = [aid for aid in tr if int(aid[1:]) <= int(first_valid[1:])]
    cnt = {aid: sum(1 for r in rec_rows[aid] if r.get("type") == "unmet_op_expired18") for aid in tr}
    out["最初の有効案より後の呼び出しの人物別記録に未達の記録がちょうど 1 件（それ以前は 0 件）"] = all(cnt[a] == exp_n for a in later) and all(cnt[a] == 0 for a in earlier if a != first_valid)
    persistent = [r for rows in rec_rows.values() for r in rows if r.get("type") in ("wish", "level", "min_level", "level_goal") and (r.get("detail") or {}).get("valid") != "this_turn"]
    out["依頼が継続の希望・水準の記録にならない"] = not persistent
    info.update(req_in_conditions=sorted(req), met_at_first_valid=met_at_first, unmet_expired_by_attempt={a: len(v) for a, v in ue.items()}, unmet_records_by_call=cnt, classes=[a["class"] for a in s["attempt_log"]],
                terminated=(s["terminated"] or {}).get("reason"), unmet_at_first_in_record=(cnt.get(first_valid), "その試行の呼び出しの記録（適用の後の記録を含むかは support20 の出力の時点に依る）"))
    return out, info


def cmd_turns_tt(a):
    from multiprocessing import Pool
    M.conditions("V20-2b_turns_tt", COND_TT)
    with M.Unit("V20-2b_turns_tt", files=FILES_T, impl_files=IMPL_T, implemented="V20-2 の補足（数量つきの今回だけの依頼）") as u:
        crit, out = {}, {}
        base = fresh_dir(M.RUN20 / "v2b" / "sim")
        base.mkdir(parents=True, exist_ok=True)
        tasks = [(c[0], "ttq", m, c[2], str(base / "main"), None, False) for c in CASES_TT for m in c[1]] + [(n, "ttq", m, inj, str(base / "v19path"), None, True) for n, m, inj in CASES_TT19]
        res = {}
        t0 = time.time()
        with Pool(min(a.procs, len(tasks))) as pool:
            for case, method, o in pool.imap_unordered(run_one, tasks, chunksize=1):
                res[(case, method)] = o
                print(f"  {case} {method}: {(o.get('terminated') or {}).get('reason')} {o.get('sec')}s", flush=True)
        rows, ok_all = {}, True
        for c in CASES_TT:
            for m in c[1]:
                s = state_of(base / "main", c[0], m)
                ck, info = tt_check(s, c[4])
                ck2, info2 = check_v20(s, c[2])
                rows[f"{c[0]}|{m}"] = {"criteria": ck, "criteria_v20_turns": ck2, **info}
                ok_all &= all(ck.values()) and all(ck2.values())
        out["v20_path"] = rows
        crit["v20 の経路の全ての事例・方式で、今回だけの依頼の有効範囲・未達の記録・継続にしないことの基準と、V20-2 の巡・試行の整合の基準を満たす"] = ok_all
        v19 = {}
        for n, m, inj in CASES_TT19:
            s = state_of(base / "v19path", n, m)
            tr = s.get("support_trace") or {}
            v19[n] = {"terminated": (s["terminated"] or {}).get("reason"), "classes": [x["class"] for x in s["attempt_log"]], "has_support_trace": bool(tr),
                      "note": "v19 の経路の状態には支援処理の記録（support_trace）がない。未達の記録の残り方は v19 の pipeline の記録（各提案の support の記録）から読む"}
        out["v19_path"] = v19
        rtasks = [(c[0], "ttq", "B", c[2], str(base / "resume" / f"{c[0]}_B_{pt.replace(':', '_')}"), pt) for c in CASES_TT for pt in c[3]]
        rres = {}
        with Pool(min(a.procs, len(rtasks))) as pool:
            for case, m, pt, o in pool.imap_unordered(_resume_task, rtasks, chunksize=1):
                rres[(case, m, pt)] = o
                print(f"  resume {case} {m} {pt}: rc={o['child_rc']}", flush=True)
        rrows, r_ok = {}, True
        for (case, m, pt), o in sorted(rres.items()):
            rd = base / "resume" / f"{case}_{m}_{pt.replace(':', '_')}"
            s_r, s_m = state_of(rd, case, m), state_of(base / "main", case, m)
            same = sha16(signature(s_r)) == sha16(signature(s_m))
            led = R19.ledger_rows(rd / "ledgers" / f"{case}_{m}.jsonl")
            app = [r["proposal_id"] for r in led if r.get("status") == "applied"]
            dup_ok = len({r["call_id"] for r in led if r.get("status") == "ok"}) == sum(1 for r in led if r.get("status") == "ok")
            rrows[f"{case}|{m}|{pt}"] = {"child_rc": o["child_rc"], "child_err": o["child_err"], "same_signature": same, "differs_in": [k for k in signature(s_m) if J(signature(s_m)[k]) != J(signature(s_r)[k])],
                                         "no_duplicate_ok_call": dup_ok, "applied_once_each": len(app) == len(set(app)), "unmet_records_by_call": tt_check(s_r, next(c[4] for c in CASES_TT if c[0] == case))[1]["unmet_records_by_call"]}
            r_ok &= same and dup_ok and len(app) == len(set(app)) and o["child_rc"] in (17, 18, 19)
        out["resume"] = rrows
        crit["全ての中断点で子プロセスが止まり、再開の結果（未達の記録を含む支援処理の記録）が中断なしと同じ。二重の記録・二重の適用がない"] = r_ok
        out["sec"] = round(time.time() - t0, 1)
        u.criteria = crit
        u.save("v2b/v2b_turns_tt.json", M.head("V20-2b_turns_tt", "this_turn_request_check", FILES_T, criteria=crit, sim_dir=M.rel_root(base), **out))
        u.findings = [f"事例・方式 {len(rows)}（基準を全て満たす {sum(all(r['criteria'].values()) and all(r['criteria_v20_turns'].values()) for r in rows.values())}）", f"再開 {len(rrows)} 件のうち一致 {sum(r['same_signature'] for r in rrows.values())}"]
        M.show(crit)
        print(json.dumps({"rows": {k: {"crit": {q: x for q, x in v["criteria"].items() if not x}, "crit2": {q: x for q, x in v["criteria_v20_turns"].items() if not x}, "req": v["req_in_conditions"], "met": v["met_at_first_valid"],
                                       "ue": v["unmet_expired_by_attempt"], "cnt": v["unmet_records_by_call"], "classes": v["classes"], "term": v["terminated"], "types": v["record_types_for_request"]} for k, v in rows.items()},
                          "v19": v19, "resume_bad": {k: v for k, v in rrows.items() if not v["same_signature"]}}, ensure_ascii=False, default=str)[:6000])


COMMANDS = {"turns": cmd_turns, "turns_tt": cmd_turns_tt}

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "child":
        child_main(sys.argv[2:])
