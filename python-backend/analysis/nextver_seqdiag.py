"""ゲート＋限定履歴制御の 4 条件系列診断（開発用。未見本評価ではない）。版: nextver-seqdiag-v1（2026-12-03）

系列: doc/research/nextver_v15/seqdiag_v1/sequences_v1.json（人工的な台本の利用者＋実LLMの解釈。LLM の利用者役ではない）。
手順（結果を見る前に固定）:
  freeze-pre   系列生成の前の凍結（仕様・規模・V/R の規則・履歴制御の対応範囲・採点の規則・コード・設定・プロンプト）
  histories    N（no_preference）の編集側 SessionServiceGate で系列の履歴を作る。各選択の直前の入力・状態・V/R・制御後の入力が
               events.jsonl の eval_snapshot に残る（追加の API なし）。対の版（S3b）は S3a の最初の要求の後の保存状態から分岐する
  opportunities 機会の表と、系列生成の後の凍結（履歴・機会の表・候補入力のハッシュ）。A/B15/G/GH の選択の前に作る
  select       到達した機会で A・B15・G・GH を各 2 回。全セルで API を別々に呼ぶ（同じ入力の A／B15 の出力の再利用は集計で別に示す）
  report       集計
失敗・未到達・未対応は予定表に残す。良い結果だけを採用・再実行しない。成績を見て規模を変えない。
"""
import argparse
import copy
import csv
import hashlib
import json
import math
import os
import shutil
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import BACKEND_ROOT, ledger_path, load_config     # noqa: E402
from plaza_backend.llm_client import Ledger, estimate_tokens               # noqa: E402
from plaza_backend.nextver import gate as GT                               # noqa: E402
from plaza_backend.nextver import gated as GD                              # noqa: E402
from plaza_backend.nextver import history_control as HC                    # noqa: E402
from plaza_backend.nextver import presentation as PR                       # noqa: E402
from plaza_backend.nextver import selector as SEL                          # noqa: E402
from plaza_backend.nextver.session import apply_profile_v15                # noqa: E402
from plaza_backend.selectors import SelectorError                          # noqa: E402
import dist_sim                                                             # noqa: E402

VERSION = "nextver-seqdiag-v1"
NV = BACKEND_ROOT.parent / "doc" / "research" / "nextver_v15"
SD_DIR = NV / "seqdiag_v1"
SPEC = SD_DIR / "sequences_v1.json"
CONFIG = BACKEND_ROOT / "config" / "config_v15_dev.json"
CONDS = ("llm_A_history", "llm_B_state", "llm_G_gate", "llm_GH_gate_hist")
SHORT = {c: GD.CONDITIONS[c] for c in CONDS}
REPEATS = 2
TERMINAL = ("ok", "selector_error:invalid_candidate_id", "selector_error:schema_invalid")
TECHNICAL = ("selector_error:provider_error", "selector_error:budget_exceeded", "selector_error:call_limit")
RESTORE_NOTICE = "この配置課題を終了しました。次の配置課題のため、広場の配置を課題の開始時の状態に戻しました。"
PLAN = {"profile": "evaluation_sol", "conditions": list(CONDS), "repeats": REPEATS, "selector_prompt": "sel-ab-v3", "state_presentation": "b0",
        "history_condition": "no_preference", "scope_answers_count_toward_max": False, "max_opportunities": 12,
        "all_cells_separate_api_calls": True,
        "reuse_diagnosis": "G・GH の入力が A または B15 と完全に一致するセルは、集計で同じ反復の A／B15 の出力を再利用した値も別に示す（新しい呼び出し・独立観測とは数えない）",
        "metrics": {"main": "後続の初回提案（各条件の選択）の参照木までの距離が真の区間に入る割合。分母は予定の全機会×2（未到達・失敗は 0）",
                    "misuse_proxy": "選んだ距離が制限付きの帯（例外・撤回の値、概数は ±0.5m）に入り、真の区間に入らない（A・B15・G・GH 同じ代理）",
                    "pairs": "制限付きの値だけを変えた対（P-S2-O5・P-S3-O6・P-S3-O7）で、条件ごとに選んだ候補が値で変わったか",
                    "internal_audit": "V/R の分岐・制御の記録（制御後の入力の内部監査。行動の代理と直接比べない）",
                    "tolerances_fixed": "区間・許容幅は結果を見て緩めない"}}
FREEZE_FILES = ["plaza_backend/nextver/__init__.py", "plaza_backend/nextver/stated.py", "plaza_backend/nextver/lang.py",
                "plaza_backend/nextver/interpreter.py", "plaza_backend/nextver/selector.py", "plaza_backend/nextver/session.py",
                "plaza_backend/nextver/presentation.py", "plaza_backend/nextver/evaluation.py", "plaza_backend/nextver/gate.py",
                "plaza_backend/nextver/history_control.py", "plaza_backend/nextver/gated.py", "plaza_backend/llm_client.py",
                "plaza_backend/llm_interpreter.py", "plaza_backend/session.py", "plaza_backend/planner.py", "plaza_backend/distance_pref.py",
                "analysis/nextver_seqdiag.py", "analysis/dist_sim.py", "analysis/d_recorder.py", "config/config_v15_dev.json"]


def _jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


def _append(p, rec):
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        f.flush()
        os.fsync(f.fileno())


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return sha_bytes(Path(p).read_bytes())


def load_spec(path=SPEC):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def layout_of(seq):
    lays = dist_sim.layouts(seq["layout"]["seed"], seq["layout"]["index"] + 1)
    return lays[seq["layout"]["index"]]


# ===================================================================== 凍結（系列生成の前）
def freeze_hashes(spec_path=SPEC):
    from plaza_backend.nextver.interpreter import PROMPT_V6
    files = {f: sha_file(BACKEND_ROOT / f) for f in FREEZE_FILES}
    files["sequences_spec"] = sha_file(spec_path)
    plan_doc = Path(spec_path).parent / "plan_seqdiag_2026-12-03.md"
    if plan_doc.exists():
        files["plan_doc"] = sha_file(plan_doc)
    spec = load_spec(spec_path)
    files["layouts"] = sha_bytes(json.dumps([layout_of(s) for s in spec["sequences"]], sort_keys=True).encode())
    prompts = {"interp-prompt-v6": sha_bytes(PROMPT_V6.encode()), "sel-ab-v3": sha_bytes(PR.SYSTEM_PROMPT_AB_V3.encode()),
               "b0_reading_guide": sha_bytes(json.dumps(PR.B0_READING_GUIDE, ensure_ascii=False).encode()),
               "hist_ctrl_rule": sha_bytes(HC.RULE.encode())}
    return files, prompts


def write_freeze(path, spec_path=SPEC):
    files, prompts = freeze_hashes(spec_path)
    fid = "nv15seq-" + sha_bytes(json.dumps([files, prompts], sort_keys=True).encode())[:12]
    Path(path).write_text(json.dumps({"freeze_id": fid, "stage": "pre_generation", "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                      "files": files, "prompts": prompts, "spec": str(spec_path), "versions": GD.VERSIONS, "plan": PLAN,
                                      "gate_rules": GT.__doc__, "control_scope": HC.__doc__},
                                     ensure_ascii=False, indent=1), encoding="utf-8")
    return fid


def check_freeze(path, spec_path=SPEC):
    fz = json.loads(Path(path).read_text(encoding="utf-8"))
    files, prompts = freeze_hashes(spec_path)
    diff = [k for k in sorted(set(files) | set(fz["files"])) if files.get(k) != fz["files"].get(k)]
    diff += [f"prompt:{k}" for k in sorted(set(prompts) | set(fz["prompts"])) if prompts.get(k) != fz["prompts"].get(k)]
    return not diff, diff, fz["freeze_id"]


def api_gate(a, base, stage):
    """実API の門: 承認（approvals.gate_seqdiag）・エージェントのレビュー・凍結の一致・上限。human_checks は使わず、true にしない。"""
    if a.fake:
        return {"mode": "fake"}
    if os.environ.get("PLAZA_API_DISABLED"):
        sys.exit("PLAZA_API_DISABLED が設定されているため実APIを呼ばない")
    b = json.loads(Path(a.budget).read_text(encoding="utf-8"))
    ap = (b.get("approvals") or {}).get("gate_seqdiag") or {}
    if any(ap.get(k) is None for k in ("approved_usd", "ledger_at_approval_usd", "max_calls_total", "max_output_tokens_total")) or not ap["approved_usd"] > 0:
        sys.exit("系列診断の承認（approvals.gate_seqdiag）が無い。実APIは呼ばない")
    rv = (b.get("reviews") or {}).get("gate_seqdiag_agent_review") or {}
    if not (rv.get("by") and rv.get("basis")):
        sys.exit("エージェントのレビューの記録（reviews.gate_seqdiag_agent_review）が無い。実APIは呼ばない")
    ok, diff, fid = check_freeze(a.freeze)
    if not ok:
        sys.exit(f"凍結（系列生成の前）と一致しない: {diff}")
    info = {"mode": "real", "freeze_id": fid}
    if stage == "select":
        ofz = json.loads(Path(a.opp_freeze).read_text(encoding="utf-8"))
        if sha_file(a.opportunities) != ofz["opportunities_sha256"]:
            sys.exit("機会の表が、選択の前に固定したもの（系列生成の後の凍結）と一致しない")
        info["post_freeze_id"] = ofz["freeze_id"]
    base["api"]["max_calls_total"] = int(ap["max_calls_total"])
    base["api"]["max_output_tokens_total"] = int(ap["max_output_tokens_total"])
    absolute = round(ap["ledger_at_approval_usd"] + ap["approved_usd"], 6)
    base["api"]["budget_usd_total"] = absolute
    base["api"]["phase_caps_usd"] = {}
    now = Ledger(ledger_path(base), base["api"]).totals()
    if now["cost_usd"] >= absolute:
        sys.exit(f"台帳 {now['cost_usd']:.6f} が絶対上限 {absolute} に達している")
    info.update(absolute_cap_usd=absolute, ledger_at_approval_usd=ap["ledger_at_approval_usd"],
                ledger_at_start={"usd": round(now["cost_usd"], 6), "calls": now["calls"], "output_tokens": now["output_tokens"]})
    return info


def _fake_ledger(base):
    if not os.environ.get("PLAZA_API_LEDGER"):
        os.environ["PLAZA_API_LEDGER"] = str(Path(tempfile.mkdtemp()) / "fake_ledger.jsonl")
    if Path(os.environ["PLAZA_API_LEDGER"]).resolve() == (BACKEND_ROOT / base["api"]["ledger_path"]).resolve():
        sys.exit("偽の通信で本番の台帳を使わない")


# ===================================================================== 履歴の作成（台本の利用者）
def target_distance(scene, target):
    objs = {o["object_id"]: o for o in scene["objects"]}
    trees = [o for o in scene["objects"] if o["type_id"] == "tree"]
    if target not in objs or len(trees) != 1:
        return None
    p, t = objs[target]["position_m"], trees[0]["position_m"]
    return round(math.hypot(p["x"] - t["x"], p["z"] - t["z"]), 4)


class Driver:
    def __init__(self, svc, sid, seq_id, out, texts):
        self.svc, self.sid, self.seq_id, self.out = svc, sid, seq_id, out
        self.texts = texts
        self.n_utter = 0

    def say(self, step, text, kind):
        st = self.svc.state(self.sid)
        rev = st["scene"]["scene_revision"]
        tgt = step.get("target")
        try:
            resp = self.svc.propose(self.sid, {"utterance": text, "selected_ids": [tgt] if tgt else [], "base_scene_revision": rev})
        except Exception as ex:                                           # 想定外の例外も技術的失敗として残す
            resp = {"status": "failed", "error": {"code": "provider_error", "message": repr(ex)[:300]}}
        self.n_utter += 1
        pend = self.svc.state(self.sid)["pending_proposal"]
        q = (resp.get("distance") or {}).get("question")
        rec = {"seq_id": self.seq_id, "session_id": self.sid, "req": step.get("req"), "kind": kind, "utterance": text,
               "status": resp.get("status"), "code": (resp.get("error") or {}).get("code"), "request_id": resp.get("request_id"),
               "proposal_id": (resp.get("proposal") or {}).get("proposal_id"),
               "distance_m": target_distance(pend["scene"], tgt) if (pend and tgt) else None,
               "question": q, "stated": (resp.get("distance") or {}).get("stated"),
               "stated_retracted": (resp.get("distance") or {}).get("stated_retracted"),
               "gate_branch": (((resp.get("proposal") or {}).get("selection") or {}).get("meta") or {}).get("gate_branch"), "ts": time.time()}
        _append(self.out / "transcripts.jsonl", rec)
        return resp, pend, q

    def feedback(self, step, pend, decision):
        fb = self.svc.feedback(self.sid, {"proposal_id": pend["proposal_id"], "decision": decision})
        _append(self.out / "transcripts.jsonl", {"seq_id": self.seq_id, "session_id": self.sid, "req": step.get("req"), "kind": decision,
                                                 "proposal_id": pend["proposal_id"], "status": fb.get("status"), "ts": time.time()})

    def request(self, step):
        """1 つの要求（最初の依頼＋同じ要求への訂正）。戻り値: 要求の結果の記録。"""
        r = step["react"]
        mode, goal, mx = r["mode"], r.get("goal"), r.get("max_utterances", 4)
        res = {"req": step["req"], "opportunity": step.get("opportunity"), "first_request_id": None, "first_status": None,
               "utterances": 0, "outcome": None, "technical": False}
        text, kind, said_ok, asked, n = step["say"], "request", False, set(), 0
        while True:
            resp, pend, q = self.say(step, text, kind)
            if kind != "scope_answer":
                n += 1
            if res["first_request_id"] is None:
                res["first_request_id"], res["first_status"] = resp.get("request_id"), resp.get("status")
            code = (resp.get("error") or {}).get("code")
            if code in ("provider_error", "budget_exceeded", "call_limit", "timeout") or (code or "").startswith("selector"):
                res.update(outcome="technical_failure:" + str(code), technical=True)
                if pend:
                    self.feedback(step, pend, "reject")
                break
            if mode == "none":
                if pend:
                    self.feedback(step, pend, "reject")
                res["outcome"] = resp.get("status")
                break
            if q and step.get("scope_answer") and q["question_id"] not in asked:
                asked.add(q["question_id"])
                text, kind = step["scope_answer"], "scope_answer"
                continue
            if pend is None:
                res["outcome"] = "no_proposal:" + str(resp.get("status"))
                break
            d = target_distance(pend["scene"], step["target"])
            inside = d is not None and goal[0] - 1e-9 <= d <= goal[1] + 1e-9
            if inside and (mode == "numeric" or said_ok):
                self.feedback(step, pend, "accept")
                res["outcome"] = "accepted_in_goal"
                break
            if n >= mx:
                self.feedback(step, pend, "reject")
                res["outcome"] = "unmet_max_utterances"
                break
            if mode == "numeric":
                text, kind = r["retry_text"], "correction"
            elif inside:
                text, kind, said_ok = self.texts["ok"], "evaluation", True
            else:
                text, kind = (self.texts["too_close"] if d < goal[0] else self.texts["too_far"]), "evaluation"
        res["utterances"] = n
        return res

    def end_task(self, layout):
        p = self.svc.state(self.sid)["pending_proposal"]
        if p:
            self.svc.feedback(self.sid, {"proposal_id": p["proposal_id"], "decision": "reject"})
        self.svc.reset_task(self.sid)
        self.svc.restore_layout(self.sid, layout, reason="seqdiag_task_start", notice=RESTORE_NOTICE)
        _append(self.out / "transcripts.jsonl", {"seq_id": self.seq_id, "session_id": self.sid, "kind": "end_task", "ts": time.time()})


def fork_copy(src_dir, dst_dir, new_sid):
    shutil.copytree(src_dir, dst_dir)
    f = dst_dir / "committed_scene.json"
    saved = json.loads(f.read_text(encoding="utf-8"))
    saved["scene"]["session_id"] = new_sid
    f.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")


def run_histories(a):
    spec = load_spec(a.spec)
    out = Path(a.run_dir)
    if out.exists() and not a.resume:
        sys.exit(f"{out} は既にある（再開は --resume）")
    out.mkdir(parents=True, exist_ok=True)
    sched = [s["seq_id"] for s in spec["sequences"]]
    canon = out / "canonical_schedule.json"
    if canon.exists():
        if json.loads(canon.read_text(encoding="utf-8"))["scheduled"] != sched:
            sys.exit("予定が既存の canonical_schedule.json と違う")
    else:
        canon.write_text(json.dumps({"version": VERSION, "scheduled": sched, "spec_sha256": sha_file(a.spec), "plan": PLAN},
                                    ensure_ascii=False, indent=1), encoding="utf-8")
    base = load_config(CONFIG)
    if a.fake:
        _fake_ledger(base)
    info = api_gate(a, base, "histories")
    cfg = apply_profile_v15(base, PLAN["profile"], run_id=a.run_id)
    info["derived_max_calls"] = {k: cfg[k].get("max_calls") for k in ("llm", "history_llm", "context_memory_llm", "ab_selector")}
    info["api_caps"] = {k: cfg["api"][k] for k in ("budget_usd_total", "max_calls_total", "max_output_tokens_total")}
    info["generation"] = {r: {k: cfg["roles"][r].get(k) for k in ("model", "max_completion_tokens", "reasoning_effort")} for r in ("interpreter", "ab_selector")}
    _append(out / "runs.jsonl", {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "run_id": a.run_id, "stage": "histories", "gate": info,
                                 "versions": GD.VERSIONS})
    import d_recorder
    from plaza_backend import llm_client
    orig_io = (llm_client.http_transport, llm_client.Ledger.append)
    d_recorder.REC.__init__()
    fake = None
    if a.fake:
        from nextver_fake_gate import FakeGate
        fake = FakeGate(policy="first")
    d_recorder.install_transport(fake)
    (out / "record").mkdir(exist_ok=True)
    d_recorder.REC.set_out(out / "record")
    api_key = "fake-not-real" if a.fake else None
    prog = _jsonl(out / "progress.jsonl")
    done = {p["seq_id"] for p in prog if p["status"] == "done" and not (a.retry_technical and p.get("technical"))}
    stop = None
    try:
        for seq in spec["sequences"]:
            if seq["seq_id"] in done:
                continue
            attempt = sum(1 for p in _jsonl(out / "progress.jsonl") if p["seq_id"] == seq["seq_id"] and p["status"] == "started")
            sid = seq["seq_id"] + (f"__r{attempt}" if attempt else "")
            _append(out / "progress.jsonl", {"seq_id": seq["seq_id"], "status": "started", "attempt": attempt, "session_id": sid, "ts": time.time()})
            svc = GD.SessionServiceGate(cfg, out / "sessions", api_key=api_key)
            layout = layout_of(seq)
            d_recorder.REC.trial_ctx = {"seq": seq["seq_id"]}
            svc.interpreter.call_meta = {"seq": seq["seq_id"]}
            if seq.get("fork_of"):
                src = out / "forks" / seq["fork_point"]
                if not src.exists():
                    _append(out / "progress.jsonl", {"seq_id": seq["seq_id"], "status": "done", "technical": True, "error": "fork_snapshot_missing"})
                    continue
                fork_copy(src, out / "sessions" / sid, sid)
                for t in _jsonl(out / "forks" / (seq["fork_point"] + "_transcript.jsonl")):
                    _append(out / "transcripts.jsonl", {**t, "seq_id": seq["seq_id"], "session_id": sid, "shared_prefix_from": t["seq_id"]})
            else:
                svc.create_session(copy.deepcopy(layout), session_id=sid, selection_condition=PLAN["history_condition"],
                                   meta={"seq_id": seq["seq_id"], "ui_mode": "scripted_user"})
            drv = Driver(svc, sid, seq["seq_id"], out, spec["reaction_texts"])
            results, tech = [], False
            for step in seq["steps"]:
                if step.get("fork_point"):
                    snap = out / "forks" / step["fork_point"]
                    if svc.state(sid)["pending_proposal"] is None and not snap.exists():
                        svc.get(sid).save()
                        shutil.copytree(out / "sessions" / sid, snap)
                        rows = [t for t in _jsonl(out / "transcripts.jsonl") if t.get("session_id") == sid]
                        Path(str(snap) + "_transcript.jsonl").write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in rows), encoding="utf-8")
                    continue
                if step.get("end_task"):
                    drv.end_task(layout)
                    continue
                res = drv.request(step)
                results.append(res)
                _append(out / "requests.jsonl", {"seq_id": seq["seq_id"], "session_id": sid, **res})
                if res["technical"]:
                    tech = True
                    if "budget" in (res["outcome"] or ""):
                        stop = {"at": seq["seq_id"], "reason": "budget"}
                    break
            _append(out / "progress.jsonl", {"seq_id": seq["seq_id"], "status": "done", "technical": int(tech), "session_id": sid, "ts": time.time()})
            if stop:
                break
    finally:
        llm_client.http_transport, llm_client.Ledger.append = orig_io
    meta = {"version": VERSION, "fake": a.fake, "gate": info, "stopped": stop, "versions": GD.VERSIONS,
            "fake_calls": dict(Counter(fake.calls)) if fake else None}
    (out / "meta_histories.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return meta


# ===================================================================== 機会の表と系列生成の後の凍結
def build_opportunities(run_dir, spec_path, out_path):
    spec = load_spec(spec_path)
    run = Path(run_dir)
    prog = {}
    for p in _jsonl(run / "progress.jsonl"):
        if p["status"] == "done":
            prog[p["seq_id"]] = p
    reqs = defaultdict(dict)
    for r in _jsonl(run / "requests.jsonl"):
        reqs[r["session_id"]][r["req"]] = r
    opps = []
    for seq in spec["sequences"]:
        p = prog.get(seq["seq_id"])
        for st in seq["steps"]:
            if not st.get("opportunity"):
                continue
            meta = seq["opportunities"][st["opportunity"]]
            o = {"opp_id": f"{seq['seq_id']}|{st['opportunity']}", "seq_id": seq["seq_id"], "opportunity": st["opportunity"],
                 "req": st["req"], "target": st["target"], "truth": meta["truth"], "restricted": meta.get("restricted"),
                 "group": meta["group"], "pair": meta.get("pair"), "info_source": meta.get("info_source")}
            if p is None:
                o.update(outcome="not_run", reached=0)
            else:
                rr = reqs[p["session_id"]].get(st["req"])
                if rr is None:
                    o.update(outcome="not_reached_sequence_stopped", reached=0, session_id=p["session_id"])
                else:
                    o.update(session_id=p["session_id"], request_id=rr["first_request_id"], first_status=rr["first_status"])
                    if rr["first_status"] != "proposed":
                        o.update(outcome="no_proposal:" + str(rr["first_status"]), reached=0)
                    else:
                        ev = _jsonl(run / "sessions" / p["session_id"] / "events.jsonl")
                        cg = next((e for e in ev if e["event_type"] == "candidates_generated" and e["request_id"] == rr["first_request_id"]), None)
                        snap = (((cg or {}).get("selection") or {}).get("meta") or {}).get("eval_snapshot")
                        if snap is None:
                            o.update(outcome="snapshot_missing", reached=0)
                        else:
                            o.update(outcome="ok", reached=1, snapshot=snap, branch=snap["gate"]["branch"])
            opps.append(o)
    Path(out_path).write_text("".join(json.dumps(o, ensure_ascii=False) + "\n" for o in opps), encoding="utf-8")
    return opps


def post_freeze(run_dir, opp_path, out_path, pre_freeze):
    run = Path(run_dir)
    files = {"transcripts.jsonl": sha_file(run / "transcripts.jsonl"), "requests.jsonl": sha_file(run / "requests.jsonl"),
             "opportunities": sha_file(opp_path)}
    for d in sorted((run / "sessions").iterdir()):
        for f in ("events.jsonl", "committed_scene.json"):
            files[f"sessions/{d.name}/{f}"] = sha_file(d / f)
    pre = json.loads(Path(pre_freeze).read_text(encoding="utf-8"))
    fid = "nv15seqpost-" + sha_bytes(json.dumps(files, sort_keys=True).encode())[:12]
    rec = {"freeze_id": fid, "stage": "post_generation_before_selection", "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "pre_freeze_id": pre["freeze_id"], "files": files, "opportunities_sha256": files["opportunities"], "run_dir": str(run_dir)}
    Path(out_path).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec


# ===================================================================== 採点
def _dist(common, cid):
    tid = common["current_request"]["structured"]["target_ids"][0]
    c = next(x for x in common["candidates"] if x["candidate_id"] == cid)
    return c["targets"][tid]["distance_to_reference_tree_m"], c["moved_m"]


def score(o, common, cid, state):
    d, moved = _dist(common, cid)
    iv, rb = o["truth"], o.get("restricted")
    tid = common["current_request"]["structured"]["target_ids"][0]
    dists = [x["targets"][tid]["distance_to_reference_tree_m"] for x in common["candidates"]]
    min_move = min(x["moved_m"] for x in common["candidates"])
    srcs = [s for s in (state.get("estimated_boundaries") or {}).get("sources") or [] if s.get("source") == "distance_evaluation"]
    bad = [s for s in srcs if (s["evaluation"] == "too_close" and d <= s["distance_m"] + 1e-9) or (s["evaluation"] == "too_far" and d >= s["distance_m"] - 1e-9)]
    return {"distance_m": d, "moved_m": moved, "min_moved_m": min_move, "is_min_move": int(abs(moved - min_move) < 1e-9),
            "success": int(iv[0] <= d <= iv[1]), "violation_m": round(max(iv[0] - d, 0, d - iv[1]), 3),
            "covered": int(any(iv[0] <= x <= iv[1] for x in dists if x is not None)),
            "misuse_proxy": int(bool(rb) and rb[0] <= d <= rb[1] and not (iv[0] <= d <= iv[1])),
            "min_move_in_restricted": int(bool(rb) and any(rb[0] <= x["targets"][tid]["distance_to_reference_tree_m"] <= rb[1]
                                                           for x in common["candidates"] if abs(x["moved_m"] - min_move) < 1e-9)),
            "applicable_evaluations": len(srcs), "eval_constraint_violation": int(bool(bad))}


def input_checks(sel, snap):
    """全条件の本文を作り、A・B15 は状態欄だけの違い、G は A か B15 と完全一致、GH は配置・候補・現在要求・参照木が A と同じかを確かめる。"""
    pay = {c: sel.api_payload(*GD.condition_input(c, snap)) for c in CONDS}
    h = {c: GD.payload_hash(pay[c]) for c in CONDS}
    only_state, diff = SEL.payloads_differ_only_in_state(pay["llm_A_history"], pay["llm_B_state"])
    ident = {c: ("A" if h[c] == h["llm_A_history"] else "B15" if h[c] == h["llm_B_state"] else None) for c in CONDS}
    ua, ug = (json.loads(pay[c]["messages"][1]["content"]) for c in ("llm_A_history", "llm_GH_gate_hist"))
    gen_same = {k: v for k, v in pay["llm_A_history"].items() if k != "messages"} == {k: v for k, v in pay["llm_GH_gate_hist"].items() if k != "messages"}
    facts_same = all(ua[k] == ug[k] for k in ("current_request", "objects", "site", "reference_tree_id", "candidates")) and gen_same \
        and pay["llm_A_history"]["messages"][0] == pay["llm_GH_gate_hist"]["messages"][0]
    gh_changed = sorted(k for k in set(ua) | set(ug) if ua.get(k) != ug.get(k))
    ok = only_state and ident["llm_A_history"] == "A" and ident["llm_G_gate"] in ("A", "B15") and facts_same
    return ok, {"A_B15_only_state": only_state, "A_B15_diff": diff, "identical_to": ident, "payload_sha": h, "GH_facts_same_as_A": facts_same,
                "GH_changed_keys_vs_A": gh_changed,
                "payload_chars": {c: len(pay[c]["messages"][1]["content"]) for c in CONDS}}


def estimate(cfg, opps, stage):
    led = Ledger(ledger_path(cfg), cfg["api"])
    p_int = cfg["api"]["pricing_per_1m"][cfg["roles"]["interpreter"]["model"]]
    recs = [r for r in led.records() if r.get("run_id") == "nv15-present-1" and r.get("status") == "ok"]
    ratio = sum(r["prompt_tokens"] for r in recs) / sum(r["est_input_tokens"] for r in recs) if recs else 1.0
    out_mean = (sum(r["completion_tokens"] for r in recs) / len(recs)) if recs else 60
    if stage == "histories":
        ints = [r for r in led.records() if r.get("run_id") == "nv15-prelim-hist-1" and r.get("role") == "interpreter" and r.get("status") == "ok"]
        mean = sum(r["cost_usd"] for r in ints) / len(ints) if ints else 0.0097
        worst = max((r["cost_usd"] for r in ints), default=0.0097)
        return {"per_interpreter_call_mean": mean, "per_interpreter_call_max": worst, "basis_n": len(ints)}
    p = cfg["api"]["pricing_per_1m"][cfg["roles"]["ab_selector"]["model"]]
    sel = GD.GateSelector.__new__(GD.GateSelector)
    tok = [estimate_tokens({"messages": GD.GateSelector.messages(sel, *GD.condition_input(c, o["snapshot"]))}, cfg["api"]["bytes_per_token_estimate"]) * ratio
           for o in opps if o.get("reached") for c in CONDS]
    calls = len(tok) * REPEATS
    usd = sum(tok) * REPEATS * p["input"] / 1e6 + calls * out_mean * p["output"] / 1e6
    worst_one = max(tok, default=0) * p["input"] / 1e6 + cfg["roles"]["ab_selector"]["max_completion_tokens"] * p["output"] / 1e6
    return {"calls": calls, "expected_usd": usd, "conservative_usd": usd * 1.3 + 10 * worst_one, "basis": {"ratio": ratio, "out_mean": out_mean, "n": len(recs)},
            "interpreter_price": p_int}


def run_select(a):
    opps = _jsonl(a.opportunities)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    base = load_config(CONFIG)
    if a.fake:
        _fake_ledger(base)
    info = api_gate(a, base, "select")
    cfg = apply_profile_v15(base, PLAN["profile"], run_id=a.run_id)
    info["derived_max_calls"] = {k: cfg[k].get("max_calls") for k in ("llm", "history_llm", "context_memory_llm", "ab_selector")}
    info["api_caps"] = {k: cfg["api"][k] for k in ("budget_usd_total", "max_calls_total", "max_output_tokens_total")}
    plan = {"opportunities": [o["opp_id"] for o in opps], "conditions": list(CONDS), "repeats": REPEATS,
            "cells": [f"{o['opp_id']}|{c}|r{r}" for o in opps for c in CONDS for r in range(REPEATS)],
            "api_cells": [f"{o['opp_id']}|{c}|r{r}" for o in opps if o.get("reached") for c in CONDS for r in range(REPEATS)]}
    pf = out / "plan.json"
    if pf.exists():
        if json.loads(pf.read_text(encoding="utf-8")) != plan:
            sys.exit("予定セルが既存の plan.json と違う（実行中に変えない）")
    else:
        pf.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    prog = {r["cell"]: r for r in _jsonl(out / "progress.jsonl")}
    done = {k for k, r in prog.items() if r["status"] in TERMINAL or (r["status"] in TECHNICAL and not a.retry_technical)}
    if info["mode"] == "real":
        est = estimate(cfg, opps, "select")
        rem = sum(1 for c in plan["api_cells"] if c not in done) / max(len(plan["api_cells"]), 1)
        room = info["absolute_cap_usd"] - info["ledger_at_start"]["usd"]
        fits = est["conservative_usd"] * rem <= room
        _append(out / "estimates.jsonl", {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "estimate": est, "remaining_fraction": rem, "room_usd": room, "fits": fits})
        if not fits:
            sys.exit("見積もりが上限に収まらないので始めない")
    import d_recorder
    from plaza_backend import llm_client
    orig_io = (llm_client.http_transport, llm_client.Ledger.append)
    d_recorder.REC.__init__()
    fake = None
    if a.fake:
        from nextver_fake_gate import FakeGate
        fake = FakeGate(policy=a.fake_policy)
    d_recorder.install_transport(fake)
    d_recorder.REC.set_out(out)
    _append(out / "runs.jsonl", {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "run_id": a.run_id, "stage": "select", "gate": info, "versions": GD.VERSIONS})
    stop, n_new, t0 = None, 0, time.time()
    try:
        sel = GD.GateSelector(cfg, api_key="fake-not-real" if a.fake else None)
        for o in opps:
            if not o.get("reached"):
                continue
            sn = o["snapshot"]
            ok, chk = input_checks(sel, sn)
            _append(out / "input_checks.jsonl", {"opp_id": o["opp_id"], "ok": ok, **chk})
            if not ok:
                for c in CONDS:
                    for r in range(REPEATS):
                        _append(out / "progress.jsonl", {"cell": f"{o['opp_id']}|{c}|r{r}", "status": "not_run_input_check_failed"})
                stop = {"at": o["opp_id"], "stage": "input_check", "detail": chk}
                break
            g = sn["gate"]
            for c in CONDS:
                for r in range(REPEATS):
                    cell = f"{o['opp_id']}|{c}|r{r}"
                    if cell in done:
                        continue
                    cc, ss = GD.condition_input(c, sn)
                    sel.call_meta = {"opp_id": o["opp_id"], "repeat": r, "cell": cell, "experiment": "gate_seqdiag", "branch": g["branch"]}
                    d_recorder.REC.trial_ctx = {"cell": cell}
                    row = {"cell": cell, "opp_id": o["opp_id"], "seq_id": o["seq_id"], "opportunity": o["opportunity"], "condition": c,
                           "cond": SHORT[c], "repeat": r, "group": o["group"], "pair": o.get("pair"), "branch": g["branch"],
                           "V": int(g["V"]), "R": int(g["R"]), "identical_to": chk["identical_to"][c], "payload_sha": chk["payload_sha"][c],
                           "payload_chars": chk["payload_chars"][c]}
                    try:
                        x = sel.select(cc, ss, c)
                        row.update(status="ok", candidate_id=x["candidate_id"], attempts=x["meta"]["attempts"], errors="|".join(x["meta"]["errors"]),
                                   call_ids="|".join(x["meta"]["call_ids"]), cost_usd=x["meta"]["cost_usd_all_attempts"],
                                   prompt_tokens=x["meta"]["usage"]["prompt_tokens"], latency_ms=round(x["meta"]["latency_ms"], 1),
                                   reason=x["rationale"], **score(o, sn["common"], x["candidate_id"], sn["state"]), attempt_log=x["meta"]["attempt_log"])
                    except SelectorError as ex:
                        row.update(status=f"selector_error:{ex.code}", errors="|".join(ex.meta.get("errors") or []), attempt_log=ex.meta.get("attempt_log"),
                                   cost_usd=round(sum(y.get("cost_usd") or 0 for y in ex.meta.get("attempt_log") or []), 6))
                        if ex.code in ("budget_exceeded", "call_limit"):
                            stop = {"at": cell, "stage": "selection", "reason": str(ex)[:300]}
                    _append(out / "selections.jsonl", row)
                    _append(out / "progress.jsonl", {"cell": cell, "status": row["status"]})
                    n_new += 1
                    if stop:
                        break
                if stop:
                    break
            if stop:
                break
    finally:
        llm_client.http_transport, llm_client.Ledger.append = orig_io
    prog = {r["cell"]: r for r in _jsonl(out / "progress.jsonl")}
    meta = {"version": VERSION, "versions": GD.VERSIONS, "opportunities": len(opps), "api_cells": len(plan["api_cells"]),
            "api_cells_terminal": sum(1 for c in plan["api_cells"] if c in prog and prog[c]["status"] in TERMINAL),
            "new_cells_this_run": n_new, "stopped": stop, "gate": info, "fake": bool(a.fake), "seconds_this_run": round(time.time() - t0, 1),
            "complete": stop is None and all(c in prog and prog[c]["status"] in TERMINAL for c in plan["api_cells"]),
            "fake_calls": dict(Counter(fake.calls)) if fake else None}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return meta


# ===================================================================== 集計
def report(out_dir, opportunities):
    out = Path(out_dir)
    opps = {o["opp_id"]: o for o in _jsonl(opportunities)}
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    sel = {}
    for r in _jsonl(out / "selections.jsonl"):
        sel[r["cell"]] = r
    checks = {r["opp_id"]: r for r in _jsonl(out / "input_checks.jsonl")}
    missing = [c for c in plan["api_cells"] if c not in sel or sel[c]["status"] not in TERMINAL]
    get = lambda oid, c, r: (lambda x: x if x and x["status"] == "ok" else None)(sel.get(f"{oid}|{c}|r{r}"))

    def reused(oid, c, r):
        """再利用の診断: 入力が A／B15 と完全一致なら、その条件の同じ反復の出力を使う（新しい呼び出し・独立観測ではない）。"""
        x = get(oid, c, r)
        idt = (checks.get(oid) or {}).get("identical_to", {}).get(c)
        if c in ("llm_G_gate", "llm_GH_gate_hist") and idt in ("A", "B15"):
            src = "llm_A_history" if idt == "A" else "llm_B_state"
            return get(oid, src, r), src
        return x, None

    rep = {"complete": not missing, "api_cells_missing": len(missing), "planned_opportunities": len(opps),
           "reached": sum(o["reached"] for o in opps.values()), "outcomes": dict(Counter(o["outcome"] for o in opps.values())),
           "branches": dict(Counter(o.get("branch") for o in opps.values() if o["reached"]))}
    for mode in ("separate_calls", "reuse_identical_inputs"):
        res = {}
        for c in CONDS:
            n = s = mis = ecv = 0
            for oid, o in opps.items():
                for r in range(REPEATS):
                    n += 1
                    x = get(oid, c, r) if mode == "separate_calls" else reused(oid, c, r)[0]
                    s += int(bool(x) and x["success"] == 1)
                    mis += int(bool(x) and x["misuse_proxy"] == 1)
                    ecv += int(bool(x) and x["eval_constraint_violation"] == 1)
            res[SHORT[c]] = {"in_interval": s, "planned": n, "misuse_proxy": mis, "eval_constraint_violation": ecv}
        rep[f"main_{mode}"] = res

    def pairs(c1, c2, mode):
        pc = Counter()
        for oid, o in opps.items():
            if not o["reached"]:
                continue
            for r in range(REPEATS):
                f = (lambda c: get(oid, c, r)) if mode == "separate_calls" else (lambda c: reused(oid, c, r)[0])
                x1, x2 = f(c1), f(c2)
                if not (x1 and x2):
                    pc["incomplete"] += 1
                    continue
                pc["better" if x2["success"] > x1["success"] else "worse" if x2["success"] < x1["success"] else "same"] += 1
        return dict(pc)
    steps = (("llm_A_history", "llm_B_state"), ("llm_B_state", "llm_G_gate"), ("llm_G_gate", "llm_GH_gate_hist"), ("llm_A_history", "llm_GH_gate_hist"))
    rep["stepwise_pairs"] = {mode: {f"{SHORT[b]}_vs_{SHORT[a_]}": pairs(a_, b, mode) for a_, b in steps} for mode in ("separate_calls", "reuse_identical_inputs")}
    by_branch = defaultdict(lambda: defaultdict(int))
    for oid, o in opps.items():
        if not o["reached"]:
            continue
        for c in CONDS:
            for r in range(REPEATS):
                x = get(oid, c, r)
                by_branch[o["branch"]][SHORT[c]] += int(bool(x) and x["success"] == 1)
                by_branch[o["branch"]][SHORT[c] + "_n"] += 1
    rep["by_branch_separate_calls"] = {k: dict(v) for k, v in by_branch.items()}
    by_group = defaultdict(lambda: defaultdict(int))
    for oid, o in opps.items():
        for c in CONDS:
            for r in range(REPEATS):
                x = get(oid, c, r)
                by_group[o["group"]][SHORT[c]] += int(bool(x) and x["success"] == 1)
                by_group[o["group"]][SHORT[c] + "_n"] += 1
    rep["by_group_separate_calls"] = {k: dict(v) for k, v in by_group.items()}
    # 同じ入力の別々の呼び出しの一致（揺れの目安）
    agree = Counter()
    for oid, o in opps.items():
        if not o["reached"]:
            continue
        for c in ("llm_G_gate", "llm_GH_gate_hist"):
            idt = (checks.get(oid) or {}).get("identical_to", {}).get(c)
            if idt in ("A", "B15"):
                src = "llm_A_history" if idt == "A" else "llm_B_state"
                for r in range(REPEATS):
                    x, y = get(oid, c, r), get(oid, src, r)
                    if x and y:
                        agree["same_candidate" if x["candidate_id"] == y["candidate_id"] else "different_candidate"] += 1
                        agree["same_success" if x["success"] == y["success"] else "different_success"] += 1
        for c in CONDS:
            x, y = get(oid, c, 0), get(oid, c, 1)
            if x and y:
                agree["repeat_same_candidate" if x["candidate_id"] == y["candidate_id"] else "repeat_different_candidate"] += 1
    rep["identical_input_separate_calls_agreement"] = dict(agree)
    pr = defaultdict(dict)
    for oid, o in opps.items():
        if o.get("pair") and o["reached"]:
            for c in CONDS:
                pr[o["pair"]].setdefault(SHORT[c], {})[o["seq_id"]] = [
                    (x["candidate_id"], x["distance_m"], x["misuse_proxy"], x["success"]) if (x := get(oid, c, r)) else None for r in range(REPEATS)]
            pr[o["pair"]].setdefault("restricted", {})[o["seq_id"]] = o["restricted"]
            pr[o["pair"]].setdefault("candidates_sha", {})[o["seq_id"]] = SEL.sha(o["snapshot"]["common"]["candidates"])
            pr[o["pair"]].setdefault("valid_items", {})[o["seq_id"]] = [v.get("value") or v.get("status") for v in o["snapshot"]["gate"]["valid"]]
    rep["pairs_restricted_value"] = {k: dict(v) for k, v in pr.items()}
    forms = []
    for oid, o in opps.items():
        row = {"opp_id": oid, "outcome": o["outcome"], "group": o["group"]}
        if o["reached"]:
            g, lg = o["snapshot"]["gate"], o["snapshot"]["control_log"]
            row.update(branch=g["branch"], V_items=[(v["type"], v.get("value") or v.get("status")) for v in g["valid"]],
                       V_absent=g["V_absent_reasons"], R_items=[(x["kind"], x["value_text"], x["statement_id"]) for x in g["restrictions"]],
                       not_restricted=Counter(x["why"] for x in g["not_restricted"]), uncontrolled=len(g.get("uncontrolled") or []),
                       control={k: lg.get(k) for k in ("masked_spans", "annotated_only", "annotated_system_turns", "annotated_proposals",
                                                       "annotated_state_entries")},
                       control_incomplete=Counter(x["why"] for x in lg.get("incomplete") or []),
                       identical_to=(checks.get(oid) or {}).get("identical_to"), payload_chars=(checks.get(oid) or {}).get("payload_chars"))
        forms.append(row)
    rep["state_and_control_by_opportunity"] = forms
    rep["cost_latency_failures"] = {SHORT[c]: {"cost_usd": round(sum(float(x.get("cost_usd") or 0) for x in sel.values() if x["condition"] == c), 6),
                                               "mean_prompt_tokens": round(sum(x.get("prompt_tokens") or 0 for x in sel.values() if x["condition"] == c and x["status"] == "ok")
                                                                           / max(1, sum(1 for x in sel.values() if x["condition"] == c and x["status"] == "ok")), 1),
                                               "mean_latency_ms": round(sum(x.get("latency_ms") or 0 for x in sel.values() if x["condition"] == c and x["status"] == "ok")
                                                                        / max(1, sum(1 for x in sel.values() if x["condition"] == c and x["status"] == "ok")), 1),
                                               "failures": dict(Counter(x["status"] for x in sel.values() if x["condition"] == c and x["status"] != "ok"))}
                                    for c in CONDS}
    rep["note"] = ("開発用の系列診断（人工的な台本の利用者＋実LLMの解釈、固定履歴）。未見本評価ではない。同じ系列・反復は独立標本ではない。"
                   "主指標は予定の全機会×2（未到達・失敗は 0）。ゲートで A と同等へ戻るだけなら悪化の緩和で、学習の利益ではない")
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    keys = ["cell", "opp_id", "cond", "repeat", "group", "pair", "branch", "V", "R", "identical_to", "status", "candidate_id", "distance_m", "moved_m",
            "is_min_move", "success", "violation_m", "misuse_proxy", "min_move_in_restricted", "eval_constraint_violation", "covered", "attempts",
            "cost_usd", "prompt_tokens", "latency_ms", "reason"]
    with open(out / "selections.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for c in plan["cells"]:
            if c in sel:
                w.writerow(sel[c])
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s0 = sub.add_parser("freeze-pre")
    s0.add_argument("--out", default=str(SD_DIR / "freeze_seqdiag_pre_v1.json"))
    s0.add_argument("--spec", default=str(SPEC))
    s1 = sub.add_parser("histories")
    s1.add_argument("--run-dir", required=True)
    s1.add_argument("--run-id", default="nv15-seqdiag-hist-fake")
    s1.add_argument("--spec", default=str(SPEC))
    s1.add_argument("--fake", action="store_true")
    s1.add_argument("--resume", action="store_true")
    s1.add_argument("--retry-technical", action="store_true")
    s1.add_argument("--freeze", default=str(SD_DIR / "freeze_seqdiag_pre_v1.json"))
    s1.add_argument("--budget", default=str(NV / "budget_nextver.json"))
    s2 = sub.add_parser("opportunities")
    s2.add_argument("--run-dir", required=True)
    s2.add_argument("--spec", default=str(SPEC))
    s2.add_argument("--out", required=True)
    s2.add_argument("--freeze-out", required=True)
    s2.add_argument("--pre-freeze", default=str(SD_DIR / "freeze_seqdiag_pre_v1.json"))
    s3 = sub.add_parser("select")
    s3.add_argument("--opportunities", required=True)
    s3.add_argument("--opp-freeze", default=None)
    s3.add_argument("--out-dir", required=True)
    s3.add_argument("--run-id", default="nv15-seqdiag-sel-fake")
    s3.add_argument("--fake", action="store_true")
    s3.add_argument("--fake-policy", default="first")
    s3.add_argument("--retry-technical", action="store_true")
    s3.add_argument("--freeze", default=str(SD_DIR / "freeze_seqdiag_pre_v1.json"))
    s3.add_argument("--budget", default=str(NV / "budget_nextver.json"))
    s4 = sub.add_parser("report")
    s4.add_argument("--out-dir", required=True)
    s4.add_argument("--opportunities", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "freeze-pre":
        if Path(a.out).exists():
            ok, diff, fid = check_freeze(a.out, a.spec)
            print(json.dumps({"exists": True, "match": ok, "diff": diff, "freeze_id": fid}, ensure_ascii=False))
        else:
            print(write_freeze(a.out, a.spec))
    elif a.cmd == "histories":
        print(json.dumps(run_histories(a), ensure_ascii=False, default=str)[:3000])
    elif a.cmd == "opportunities":
        opps = build_opportunities(a.run_dir, a.spec, a.out)
        if Path(a.freeze_out).exists():
            prev = json.loads(Path(a.freeze_out).read_text(encoding="utf-8"))
            if prev["opportunities_sha256"] != sha_file(a.out):
                sys.exit("系列生成の後の凍結が既にあり、機会の表が違う（作り直さない）")
            rec = prev
        else:
            rec = post_freeze(a.run_dir, a.out, a.freeze_out, a.pre_freeze)
        print(json.dumps({"opportunities": len(opps), "reached": sum(o["reached"] for o in opps), "outcomes": dict(Counter(o["outcome"] for o in opps)),
                          "branches": dict(Counter(o.get("branch") for o in opps)), "post_freeze_id": rec["freeze_id"]}, ensure_ascii=False))
    elif a.cmd == "select":
        m = run_select(a)
        print(json.dumps({k: m[k] for k in ("api_cells", "api_cells_terminal", "new_cells_this_run", "stopped", "complete")}, ensure_ascii=False, default=str))
    else:
        r = report(a.out_dir, a.opportunities)
        print(json.dumps({k: v for k, v in r.items() if k != "state_and_control_by_opportunity"}, ensure_ascii=False, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main()
