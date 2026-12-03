"""次版 v15-dev の対話ランナー（利用者役と編集側の対話、2 つの課題）。版: nextver-persona-v2（2026-12-03 深夜。v1 は同日夜）
v2: 編集側を SessionServiceEval（暫定版 v3＋B0、nextver/evaluation.py）にした。ペルソナ・真値のファイルを明示して読み、版を記録する。
    実API の門（独立予備評価: approvals.independent_prelim・エージェントのレビュー・凍結の一致・上限）を接続した。
    N の対話で固定履歴を作るときは、各選択の直前の A・B 共通の入力と状態が events.jsonl の eval_snapshot に残る。

v14 のランナー（dist_persona.py、凍結）は変えず、同じ部品を使う:
- 対話の進行 persona_dialogue.run_dialogue、利用者役 PersonaAgent、課題の指標 dist_persona_metrics.task_metrics、
  配置 dist_sim.layouts、送受信の記録 d_recorder。
- 課題の手順は v14 と同じ（課題1 → 提示中の案を却下 → reset_task → 配置を初期状態へ戻す → 課題2）。
- 編集側は SessionServiceV15（解釈器 v6、条件 llm_A_history／llm_B_state。参照として context_memory_llm・no_preference も可）。
揃えるもの: 初期条件（配置・利用者役・課題の手順・最大手番）と、解釈・参照解決・確認（質問）の規則と上限（全条件で同じ SessionServiceV15）。
分岐後の履歴・配置・確認の回数の一致は求めない。固定履歴の診断の結果を、この対話の成功率・負担とは呼ばない。

実API の門（未見本評価）: approvals.unseen_evaluation（利用者の承認）と human_checks.unseen_evaluation_done（人の確認）と凍結が要る。
現時点ではどれも無いので、実API では動かない。無料確認は --fake（偽の通信と台本の利用者役）だけ。
"""
import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import BACKEND_ROOT, load_config                 # noqa: E402
from plaza_backend.nextver import NEXTVER_VERSION                          # noqa: E402
from plaza_backend.nextver.evaluation import VERSIONS as EVAL_VERSIONS, SessionServiceEval   # noqa: E402
from plaza_backend.nextver.session import apply_profile_v15                          # noqa: E402
from plaza_backend.llm_client import Ledger                                           # noqa: E402
from plaza_backend.config import ledger_path                                          # noqa: E402
import hashlib                                                                       # noqa: E402
from plaza_backend.persona import PersonaAgent                             # noqa: E402
from plaza_backend.persona_dialogue import run_dialogue                    # noqa: E402
import dist_persona_metrics as PM                                           # noqa: E402
import dist_sim                                                             # noqa: E402

VERSION = "nextver-persona-v2"
NV = BACKEND_ROOT.parent / "doc" / "research" / "nextver_v15"
CONDS_DEFAULT = ("llm_A_history", "llm_B_state")
CONDS_ALLOWED = ("llm_A_history", "llm_B_state", "context_memory_llm", "no_preference")
TECHNICAL = ("budget", "network", "consecutive_failures")
RESTORE_NOTICE = "この配置課題を終了しました。次の配置課題のため、広場の配置を課題の開始時の状態に戻しました。"
NEXT_TASK = RESTORE_NOTICE + "次の配置課題です。もう一つのベンチ（bench-002）を、場所を指定せずに任せてください。"
PLAN = {"layout_seed": 404, "layouts": 3, "max_turns_task1": 10, "max_turns_task2": 6, "profile": "evaluation_sol",
        "prompt_version": "interp-prompt-v6", "selector_prompt": "sel-ab-v3", "state_presentation": "b0", "history_max_turns": 80,
        "task2_start": "restore_initial_layout_all_objects", "max_attempts_per_dialog": 2, "retry": "technical_failure_only_once",
        "delegation_rule": PM.DELEG_RULE, "metrics": PM.VERSION}


FREEZE_FILES = ["plaza_backend/nextver/__init__.py", "plaza_backend/nextver/stated.py", "plaza_backend/nextver/lang.py",
                "plaza_backend/nextver/interpreter.py", "plaza_backend/nextver/selector.py", "plaza_backend/nextver/session.py",
                "plaza_backend/nextver/presentation.py", "plaza_backend/nextver/evaluation.py", "plaza_backend/persona.py",
                "plaza_backend/persona_dialogue.py", "plaza_backend/llm_client.py", "plaza_backend/llm_interpreter.py",
                "plaza_backend/session.py", "plaza_backend/planner.py", "analysis/nextver_persona.py", "analysis/nextver_prelim.py",
                "analysis/dist_persona_metrics.py", "analysis/dist_sim.py", "analysis/d_recorder.py", "config/config_v15_dev.json"]


def freeze_hashes(persona_file, layout_seed, layouts):
    from plaza_backend import persona as P
    from plaza_backend.nextver.interpreter import PROMPT_V6
    from plaza_backend.nextver import presentation as PR
    h = lambda b: hashlib.sha256(b).hexdigest()
    files = {f: h((BACKEND_ROOT / f).read_bytes()) for f in FREEZE_FILES}
    files["persona_file"] = h(Path(persona_file).read_bytes())
    files["layouts"] = h(json.dumps(dist_sim.layouts(layout_seed, layouts), sort_keys=True).encode())
    prompts = {"interp-prompt-v6": h(PROMPT_V6.encode()), "sel-ab-v3": h(PR.SYSTEM_PROMPT_AB_V3.encode()),
               "b0_reading_guide": h(json.dumps(PR.B0_READING_GUIDE, ensure_ascii=False).encode()), "persona-prompt-v1": h(P.SYSTEM.encode())}
    return files, prompts


def write_freeze(path, persona_file, layout_seed, layouts, extra=None):
    files, prompts = freeze_hashes(persona_file, layout_seed, layouts)
    fid = "nv15prelim-" + hashlib.sha256(json.dumps([files, prompts], sort_keys=True).encode()).hexdigest()[:12]
    Path(path).write_text(json.dumps({"freeze_id": fid, "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "files": files, "prompts": prompts,
                                      "persona_file": str(persona_file), "layout_seed": layout_seed, "layouts": layouts,
                                      "layout_ids": [x["scene_id"] for x in dist_sim.layouts(layout_seed, layouts)],
                                      "versions": EVAL_VERSIONS, "plan": PLAN, **(extra or {})}, ensure_ascii=False, indent=1), encoding="utf-8")
    return fid


def check_freeze(path, persona_file, layout_seed, layouts):
    fz = json.loads(Path(path).read_text(encoding="utf-8"))
    files, prompts = freeze_hashes(persona_file, layout_seed, layouts)
    diff = [k for k in sorted(set(files) | set(fz["files"])) if files.get(k) != fz["files"].get(k)]
    diff += [f"prompt:{k}" for k in sorted(set(prompts) | set(fz["prompts"])) if prompts.get(k) != fz["prompts"].get(k)]
    return not diff, diff, fz["freeze_id"]


def gate_prelim(a, base):
    """独立予備評価の実API の門。利用者の承認（approvals.independent_prelim）・エージェントのレビュー・凍結の一致が要る。
    人の意図ラベルの確認（human_checks）とは別の経路で、human_checks を true にしない。旧枠の残額は使わない。"""
    if os.environ.get("PLAZA_API_DISABLED"):
        sys.exit("PLAZA_API_DISABLED が設定されているため実APIを呼ばない")
    b = json.loads(Path(a.budget).read_text(encoding="utf-8"))
    ap = (b.get("approvals") or {}).get("independent_prelim") or {}
    if any(ap.get(k) is None for k in ("approved_usd", "ledger_at_approval_usd", "max_calls_total", "max_output_tokens_total")) or not ap["approved_usd"] > 0:
        sys.exit("独立予備評価の承認（approvals.independent_prelim）が無い。実APIは呼ばない")
    rv = (b.get("reviews") or {}).get("independent_prelim_agent_review") or {}
    if not (rv.get("by") and rv.get("basis")):
        sys.exit("エージェントのレビューの記録（reviews.independent_prelim_agent_review）が無い。実APIは呼ばない")
    if not a.freeze:
        sys.exit("--freeze が無い")
    ok, diff, fid = check_freeze(a.freeze, a.persona_file, a.layout_seed, a.layouts)
    if not ok:
        sys.exit(f"凍結と一致しない: {diff}")
    base["api"]["max_calls_total"] = int(ap["max_calls_total"])
    base["api"]["max_output_tokens_total"] = int(ap["max_output_tokens_total"])
    absolute = round(ap["ledger_at_approval_usd"] + ap["approved_usd"], 6)
    base["api"]["budget_usd_total"] = absolute
    base["api"]["phase_caps_usd"] = {}
    now = Ledger(ledger_path(base), base["api"]).totals()
    if now["cost_usd"] >= absolute:
        sys.exit(f"台帳 {now['cost_usd']:.6f} が絶対上限 {absolute} に達している")
    return {"mode": "real", "freeze_id": fid, "absolute_cap_usd": absolute, "ledger_at_approval_usd": ap["ledger_at_approval_usd"],
            "ledger_at_start": {"usd": round(now["cost_usd"], 6), "calls": now["calls"], "output_tokens": now["output_tokens"]},
            "review_by": rv.get("by")}


class ScriptPersona:
    """無料確認用の台本の利用者役（dist_fake_llm の台本）。PersonaAgent と同じ形で使う。評価対象外。"""

    def __init__(self):
        from dist_fake_llm import Fake
        self.fake, self.call_meta, self.msgs = Fake(), {}, [{"role": "system", "content": "利用者を演じます"}]

    def act(self, obs):
        self.msgs.append({"role": "user", "content": json.dumps(obs, ensure_ascii=False)})
        r = self.fake.persona({"messages": self.msgs}, self.msgs[-1]["content"])
        self.msgs.append({"role": "assistant", "content": json.dumps(r, ensure_ascii=False)})
        return r, {"attempts": 1}


def _jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


def _append(p, rec):
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")


def b_state_at_opportunities(svc, sid, transcript):
    """各課題の最初の委任での B の状態（A の対話でも計算して記録してある。入力に入れたかは state_shown）。"""
    events = [json.loads(l) for l in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8")]
    out = {}
    for tag in ("task1", "task2"):
        tr = [t for t in transcript if t["dialog_id"].endswith("/" + tag)]
        opp, _, _ = PM.identify_first_delegation(tr)
        rid = (opp or {}).get("request_id")
        cg = next((e for e in events if e["event_type"] == "candidates_generated" and e["request_id"] == rid), None) if rid else None
        meta = ((cg or {}).get("selection") or {}).get("meta") or {}
        st = meta.get("b_state_snapshot") or {}
        out[tag] = {"state_shown": meta.get("state_shown"), "stated_applicable": (st.get("counts") or {}).get("stated_applicable"),
                    "uncertain": (st.get("counts") or {}).get("uncertain"),
                    "estimate_status": (st.get("estimated_boundaries") or {}).get("status"),
                    "stated_ranges": json.dumps([x.get("range_m") for x in st.get("stated_by_user") or [] if x.get("range_m")])}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--fake", action="store_true", help="偽の通信（解釈器・候補選択）と台本の利用者役（無料確認）")
    ap.add_argument("--personas", default=None, help="既定はペルソナ草案の全員")
    ap.add_argument("--persona-file", default=str(BACKEND_ROOT / "personas" / "personas_dist_eval_v2_draft.json"))
    ap.add_argument("--conditions", default=",".join(CONDS_DEFAULT))
    ap.add_argument("--layout-seed", type=int, default=PLAN["layout_seed"])
    ap.add_argument("--layouts", type=int, default=PLAN["layouts"])
    ap.add_argument("--trial-start", type=int, required=True)
    ap.add_argument("--trials", type=int, required=True)
    ap.add_argument("--out-root", default=str(NV))
    ap.add_argument("--budget", default=str(NV / "budget_nextver.json"))
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--freeze", default=None)
    ap.add_argument("--only", default=None, help="実行する対話（予定は全体のまま。残りは再開で実行）")
    ap.add_argument("--retry-technical", action="store_true")
    a = ap.parse_args(argv)
    conds = a.conditions.split(",")
    bad = [c for c in conds if c not in CONDS_ALLOWED]
    if bad:
        sys.exit(f"未知の条件 {bad}")
    pf = json.loads(Path(a.persona_file).read_text(encoding="utf-8"))
    personas, truth = pf["personas"], pf["truth"]
    pids = a.personas.split(",") if a.personas else list(personas)
    lays = dist_sim.layouts(a.layout_seed, a.layouts)
    out = Path(a.out_root) / a.run_id
    if out.exists() and not a.resume:
        sys.exit(f"{out} は既にある（再開は --resume）")
    out.mkdir(parents=True, exist_ok=True)
    sched = [f"{pid}/{sc['scene_id']}/{c}/t{t}" for t in range(a.trial_start, a.trial_start + a.trials) for pid in pids for sc in lays for c in conds]
    canon = out / "canonical_schedule.json"
    if canon.exists():
        if json.loads(canon.read_text(encoding="utf-8"))["scheduled"] != sched:
            sys.exit("予定が既存の canonical_schedule.json と違う（予定を後から変えない）")
    else:
        canon.write_text(json.dumps({"version": VERSION, "nextver": NEXTVER_VERSION, "scheduled": sched, "plan": PLAN,
                                     "persona_file": a.persona_file, "persona_status": pf.get("status"), "conditions": conds},
                                    ensure_ascii=False, indent=1), encoding="utf-8")
    base = load_config(BACKEND_ROOT / "config" / "config_v15_dev.json")
    if a.fake:
        if not os.environ.get("PLAZA_API_LEDGER"):
            os.environ["PLAZA_API_LEDGER"] = str(Path(tempfile.mkdtemp()) / "fake_ledger.jsonl")
        if Path(os.environ["PLAZA_API_LEDGER"]).resolve() == (BACKEND_ROOT / base["api"]["ledger_path"]).resolve():
            sys.exit("偽の通信で本番の台帳を使わない")
    info = {"mode": "fake"} if a.fake else gate_prelim(a, base)
    cfg = apply_profile_v15(base, PLAN["profile"], run_id=a.run_id)
    info["derived_max_calls"] = {k: cfg[k].get("max_calls") for k in ("llm", "history_llm", "context_memory_llm", "ab_selector")}
    info["api_caps"] = {k: cfg["api"][k] for k in ("budget_usd_total", "max_calls_total", "max_output_tokens_total")}
    info["generation"] = {r: {k: cfg["roles"][r].get(k) for k in ("model", "max_completion_tokens", "reasoning_effort")}
                          for r in ("interpreter", "ab_selector", "persona_user")}
    _append(out / "runs.jsonl", {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "run_id": a.run_id, "only": a.only, "gate": info,
                                 "versions": EVAL_VERSIONS, "persona_file": a.persona_file})
    if "context_memory_llm" in conds:
        cfg["context_memory_llm"]["allow_mock"] = False
    import d_recorder
    from plaza_backend import llm_client
    orig_io = (llm_client.http_transport, llm_client.Ledger.append)
    d_recorder.REC.__init__()
    fake = None
    if a.fake:
        from nextver_fake_llm import FakeV15
        fake = FakeV15(policy="first")
    d_recorder.install_transport(fake)
    (out / "record").mkdir(exist_ok=True)
    d_recorder.REC.set_out(out / "record")
    api_key = "fake-not-real" if a.fake else None
    prog = _jsonl(out / "progress.jsonl")
    last_done = {}
    for p in prog:
        if p["status"] == "done":
            last_done[p["dialog_id"]] = p
    # 完了した対話は再実行しない。技術的失敗だけ、--retry-technical の時に同じ予定で 1 回やり直す（結果の良し悪しでは選ばない）
    done = {d for d, p in last_done.items() if not (a.retry_technical and p.get("technical_failure")
                                                   and sum(1 for q in prog if q["dialog_id"] == d and q["status"] == "done") < PLAN["max_attempts_per_dialog"])}
    t_all = time.time()
    try:
        only = set(a.only.split(",")) if a.only else None
        stop = None
        for did in sched:
            if did in done or (only is not None and did not in only):
                continue
            if stop:
                break
            pid, lay, cond, tt = did.split("/")
            sc = next(x for x in lays if x["scene_id"] == lay)
            attempt = sum(1 for q in _jsonl(out / "progress.jsonl") if q["dialog_id"] == did and q["status"] == "started")
            sid = did.replace("/", "__") + (f"__r{attempt}" if attempt else "")      # 中断・やり直しは新しいセッションで（記録は残す）
            _append(out / "progress.jsonl", {"dialog_id": did, "status": "started", "attempt": attempt, "session_id": sid, "ts": time.time()})
            svc = SessionServiceEval(cfg, out / "sessions", api_key=api_key)
            if cond == "context_memory_llm":
                from plaza_backend.selectors import ContextMemorySelector
                svc._memory_selector = ContextMemorySelector(cfg, api_key=api_key)
            agent = ScriptPersona() if a.fake else PersonaAgent(cfg, pid, personas[pid], api_key=api_key)
            d_recorder.REC.trial_ctx = {"dialog": did}
            tr, t0 = [], time.perf_counter()
            r1 = run_dialogue(svc, sc, pid, agent, cond, cfg["learner"]["id"], max_turns=PLAN["max_turns_task1"], dialog_id=did + "/task1",
                              transcript=tr, session_id=sid)
            r2 = None
            if r1["stop_reason"] not in TECHNICAL:
                p = svc.state(sid)["pending_proposal"]
                if p:
                    svc.feedback(sid, {"proposal_id": p["proposal_id"], "decision": "reject"})
                svc.reset_task(sid)
                svc.restore_layout(sid, sc, reason="persona_eval_task2_start", notice=RESTORE_NOTICE)
                n1 = sum(1 for _ in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8"))
                r2 = run_dialogue(svc, sc, pid, agent, cond, cfg["learner"]["id"], max_turns=PLAN["max_turns_task2"], dialog_id=did + "/task2",
                                  transcript=tr, session_id=sid, existing_session=True, first_message=NEXT_TASK, turn_offset=r1["turns"])
            else:
                n1 = sum(1 for _ in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8"))
            n2 = sum(1 for _ in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8"))
            tech = r1["stop_reason"] in TECHNICAL or ((r2 or {}).get("stop_reason") in TECHNICAL)
            row = {"dialog_id": did, "session_id": sid, "attempt": attempt, "persona": pid, "layout": lay, "condition": cond, "trial": tt[1:],
                   "utterance_type": personas[pid].get("utterance_type"),
                   "technical_failure": int(tech), "seconds": round(time.perf_counter() - t0, 2)}
            row.update(PM.task_metrics(svc, sid, tr, truth[pid], cond, 0, n1, "task1", r1["stop_reason"], sc))
            row.update(PM.task_metrics(svc, sid, tr, truth[pid], cond, n1, n2, "task2", (r2 or {}).get("stop_reason", "not_started"), sc))
            for tag, v in b_state_at_opportunities(svc, sid, tr).items():
                row.update({f"{tag}_b_{k}": x for k, x in v.items()})
            _append(out / "dialogs.jsonl", row)
            for t in tr:
                _append(out / "transcripts.jsonl", t)
            _append(out / "progress.jsonl", {"dialog_id": did, "status": "done", "technical_failure": int(tech), "ts": time.time(),
                                             "stops": [r1["stop_reason"], (r2 or {}).get("stop_reason")]})
            if "budget" in (r1["stop_reason"], (r2 or {}).get("stop_reason")):
                stop = {"at": did, "reason": "budget"}
    finally:
        llm_client.http_transport, llm_client.Ledger.append = orig_io
    rows = _jsonl(out / "dialogs.jsonl")
    meta = {"version": VERSION, "nextver": NEXTVER_VERSION, "versions": EVAL_VERSIONS, "fake": a.fake, "scheduled": len(sched), "done": len(rows),
            "gate": info, "persona_file": a.persona_file, "persona_status": pf.get("status"),
            "seconds": round(time.time() - t_all, 1), "plan": PLAN, "conditions": conds,
            "note": "分岐する対話の評価ランナー。--fake は接続の無料確認で、評価対象外"}
    if fake:
        meta["fake_calls"] = {k: fake.calls.count(k) for k in set(fake.calls)}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    main()
