"""距離方式のペルソナ対話（2つの課題）の評価ランナー。版: dist-persona-v3.1（2026-12-02）。評価計画 §6.2、計画 doc/research/distance_v1/api_plan_2026-12-02.md
v3: 課題2は全物体を配置の初期状態へ戻して始める（評価手順。学習・証拠は変えない）、最初の委任要求を生の発話で同定して固定（dist_persona_metrics）、
    技術的失敗だけを1回やり直す（--retry-technical、採用は最後に完了した試行）。v2 は archive/v14-dist-v1.1-2026-12-01/。
v3.1: 計画 §7 の停止条件を実装（技術的失敗が5対話続いたら停止・予算停止）。停止理由・きっかけの対話・以後の not_run を
    meta.json の stop と progress.jsonl の run_stopped に保存する。方式・指標・採用規則は v3 と同じ。
v3.2（2026-12-03、運用と再開だけの修正。方式・モデル・プロンプト・候補・学習・選択・ペルソナ・評価ラベル・指標・基準は v3.1 と同じ。
    追補 doc/research/distance_v1/freeze_addendum_2026-12-03.md）:
    - 正規予定（<run>/canonical_schedule.json）: 初回に予定（--only で絞る前の全予定）を書き、再開では同じ予定（分母）でなければ始めない。
      再開（--resume）と技術的再試行（--retry-technical）では --trial-start と --trials を明示しなければ始めない。
    - 送信前の上限判定で止まり、この試行で全役割の台帳記録が 0（外部API送信 0・モデル応答 0）の開始不能（start_blocked_pre_send）は、
      運用上の開始の履歴として残し、モデル対話の試行（再試行枠 max_attempts_per_dialog）に数えない。途中まで API を呼んだ失敗・
      課金不明の通信失敗（台帳に記録が残る）はこれに含めない。
    - 予算ファイルの operational_caps（利用者が承認した通算の呼び出し回数・出力トークンの上限）を api に当ててから実API用の設定を作る
      （解釈器・H・M の max_calls へも同じ値が転記される）。
実APIは、予算ファイルの承認・凍結の一致・人手確認の完了がそろった時だけ始める（どれかが欠ければ拒否）。
  オフライン確認（台本の利用者・規則解釈・モック）: --offline-check
  偽の通信での確認（実際の LLM クラスを通す。実通信なし）: --fake（テスト用。予算・凍結ファイルは引数で与える）
  実行（承認後）: --run-id X --approve-cost-usd Y [--trials 2] ／ 中断の再開: --resume
観察は構造化された配置情報（座標・木までの距離・中立の提案説明・確認文）で、Unity の画像ではない。
評価用の区間・範囲（personas_dist_eval_v1.json）は集計だけで使い、利用者役・編集側へ渡さない。
"""
import argparse
import copy
import csv
import hashlib
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plaza_backend import distance_pref as DP                               # noqa: E402
from plaza_backend.config import BACKEND_ROOT, apply_api_profile, ledger_path, load_config   # noqa: E402
from plaza_backend.interpreter import MockInterpreter                       # noqa: E402
from plaza_backend.llm_client import Ledger                                 # noqa: E402
from plaza_backend.llm_interpreter import LLMInterpreter                    # noqa: E402
from plaza_backend.persona import PersonaAgent                              # noqa: E402
from plaza_backend.persona_dialogue import run_dialogue                     # noqa: E402
from plaza_backend.selectors import ContextMemorySelector, HistoryLLMSelector   # noqa: E402
from plaza_backend.session import SessionService                            # noqa: E402
import dist_sim                                                             # noqa: E402
import dist_persona_metrics as PM                                            # noqa: E402

ROOT = BACKEND_ROOT.parent
DV = ROOT / "doc" / "research" / "distance_v1"
VERSION = "dist-persona-v3.2"
CANON = "canonical_schedule.json"
CONDS = ("no_preference", "distance_S", "history_llm", "context_memory_llm")
TECHNICAL = ("budget", "network", "consecutive_failures")
RESTORE_NOTICE = "この配置課題を終了しました。次の配置課題のため、広場の配置を課題の開始時の状態に戻しました。"
NEXT_TASK = RESTORE_NOTICE + "次の配置課題です。もう一つのベンチ（bench-002）を、場所を指定せずに任せてください。"
PLAN = {"layout_seed": 303, "layouts": 3, "max_turns_task1": 10, "max_turns_task2": 6, "profile": "evaluation_sol",
        "prompt_version": "interp-prompt-v5", "history_max_turns": 80, "task2_start": "restore_initial_layout_all_objects",
        "max_attempts_per_dialog": 2, "retry": "technical_failure_only_once", "adopt": "last_completed_attempt",
        "delegation_rule": PM.DELEG_RULE, "metrics": PM.VERSION, "stop_after_consecutive_technical_dialogs": 5,
        "stop_conditions": ["budget", "consecutive_technical_dialogs"]}


# ------------------------------------------------------------------ 凍結と予算の門
def frozen_files():
    fs = sorted((BACKEND_ROOT / "plaza_backend").glob("*.py"))
    fs += [BACKEND_ROOT / "analysis" / n for n in ("dist_persona.py", "dist_persona_metrics.py", "dist_persona_report.py", "dist_interp_diag.py",
                                                   "dist_c0_check.py", "dist_sim.py", "d_recorder.py")]
    fs += [DV / "utterances_v1.json"]
    fs += [BACKEND_ROOT / "config" / n for n in ("default_config.json", "catalog.json")]
    fs += [BACKEND_ROOT / "personas" / n for n in ("personas_dist_v1.json", "personas_dist_eval_v1.json")]
    fs += [DV / "api_plan_2026-12-02.md"]
    return fs


def prompt_hashes():
    from plaza_backend import llm_interpreter, persona, selectors
    h = lambda t: hashlib.sha256(t.encode("utf-8")).hexdigest()
    return {"interp-prompt-v5": h(llm_interpreter.PROMPTS["interp-prompt-v5"]), "hist-select-v1": h(selectors.SYSTEM_PROMPT),
            "ctx-mem-v1": h(selectors.CTX_MEMORY_PROMPT), "persona-prompt-v1": h(persona.SYSTEM)}


def file_hashes():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in frozen_files()}


def check_freeze(path):
    if not Path(path).exists():
        return False, ["凍結記録が無い"], None
    fz = json.loads(Path(path).read_text(encoding="utf-8"))
    now, ph = file_hashes(), prompt_hashes()
    diff = [k for k in sorted(set(now) | set(fz["files"])) if now.get(k) != fz["files"].get(k)]
    diff += [f"prompt:{k}" for k, v in ph.items() if fz["prompts"].get(k) != v]
    return not diff, diff, fz.get("freeze_id")


def write_freeze(path):
    files = file_hashes()
    fid = "distP-" + hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:12]
    Path(path).write_text(json.dumps({"freeze_id": fid, "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "plan": PLAN, "conditions": CONDS,
                                      "prompts": prompt_hashes(), "files": files}, ensure_ascii=False, indent=1), encoding="utf-8")
    return fid


def gate(cfg, budget_path, freeze_path, approve, run_id):
    """実API（または偽の通信）を始める条件をすべて確かめ、予算を絞った設定を返す。満たさなければ終了する。"""
    ok, diff, fid = check_freeze(freeze_path)
    if not ok:
        sys.exit("凍結した版と違うため開始しない: " + ", ".join(diff[:10]))
    b = json.loads(Path(budget_path).read_text(encoding="utf-8"))
    if not b.get("approved_additional_usd"):
        sys.exit("予算が未承認（approved_additional_usd が null）のため開始しない")
    if not b.get("human_checks_done"):
        sys.exit("人手の確認（ペルソナ本文・課題文）が未完了のため開始しない")
    if not approve:
        sys.exit("--approve-cost-usd が無いため開始しない")
    cfg = copy.deepcopy(cfg)
    oc, applied = b.get("operational_caps") or {}, {}
    for k in ("max_calls_total", "max_output_tokens_total"):       # 利用者が承認した運用上の通算上限（方式の設定ではない）
        if oc.get(k) is not None:
            applied[k] = {"config_file": cfg["api"][k], "applied": int(oc[k])}
            cfg["api"][k] = int(oc[k])
    cfg = apply_api_profile(cfg, PLAN["profile"], run_id=run_id)      # 解釈器・H・M の max_calls へ api.max_calls_total が転記される
    cfg["llm"]["prompt_version"] = PLAN["prompt_version"]       # 計画で固定（既定設定の v2 ではなく v5）
    used = Ledger(ledger_path(cfg), cfg["api"]).totals()["cost_usd"]
    cap = min(b["ledger_at_approval_usd"] + b["approved_additional_usd"], used + approve)
    cfg["api"]["budget_usd_total"] = cap
    return cfg, {"freeze_id": fid, "used_before_usd": used, "run_cap_usd": cap, "approval": {k: b.get(k) for k in ("approved_additional_usd", "ledger_at_approval_usd")},
                 "operational_caps": applied, "derived_max_calls": {k: cfg[k].get("max_calls") for k in ("llm", "history_llm", "context_memory_llm") if k in cfg}}


def _ledger_count(cfg, did):
    """この run の台帳で、この対話（全役割・全課題）に対応づいた記録の数（送信の試み・応答・課金不明の失敗を含む）。"""
    return sum(1 for x in Ledger(ledger_path(cfg), cfg["api"]).records()
               if x.get("run_id") == cfg["api"].get("run_id") and str(x.get("dialog", "")).startswith(did + "/"))


# ------------------------------------------------------------------ 集計: analysis/dist_persona_metrics.py（dist-persona-metrics-v1）


# ------------------------------------------------------------------ 実行
def main(argv=None, transport=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--offline-check", action="store_true")
    ap.add_argument("--fake", action="store_true", help="偽の通信（テスト用、transport を引数で与える）")
    ap.add_argument("--approve-cost-usd", type=float)
    ap.add_argument("--trials", type=int, default=None, help="初回の既定は 1。再開・技術的再試行では明示が必要")
    ap.add_argument("--personas", default="R1,R2,R3,R4,R5,R6")
    ap.add_argument("--conditions", default=",".join(CONDS))
    ap.add_argument("--layouts", type=int, default=PLAN["layouts"])
    ap.add_argument("--layout-seed", type=int, default=PLAN["layout_seed"], help="評価は 303。開発用の疎通（C0）は 101")
    ap.add_argument("--trial-start", type=int, default=None, help="この番号から --trials 個（試行1だけなら --trial-start 1 --trials 1）。"
                    "初回の既定は 0。再開・技術的再試行では明示が必要")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--only", help="対象を dialog_id（カンマ区切り）に絞る")
    ap.add_argument("--retry-technical", action="store_true", help="同じ run で、最後の完了試行が技術的失敗の対話だけを1回やり直す（上限は PLAN）")
    ap.add_argument("--budget", default=str(DV / "budget_dist.json"))
    ap.add_argument("--freeze", default=str(DV / "freeze_dist_persona.json"))
    ap.add_argument("--out-root", default=str(DV))
    ap.add_argument("--write-freeze", action="store_true", help="凍結記録を書く（既にあれば中止）")
    a = ap.parse_args(argv)
    if a.write_freeze:
        if Path(a.freeze).exists():
            sys.exit(f"{a.freeze} は既にある（凍結を上書きしない）")
        print(write_freeze(a.freeze))
        return None
    out = Path(a.out_root) / a.run_id
    if out.exists() and not a.resume:
        sys.exit(f"{out} は既にある（再開は --resume）")
    if (a.resume or a.retry_technical) and (a.trial_start is None or a.trials is None):
        sys.exit("再開・技術的再試行では --trial-start と --trials を明示する（試行番号の取り違えを防ぐ）")
    a.trial_start = 0 if a.trial_start is None else a.trial_start
    a.trials = 1 if a.trials is None else a.trials
    personas = json.loads((BACKEND_ROOT / "personas" / "personas_dist_v1.json").read_text(encoding="utf-8"))
    truth = json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]
    lays = dist_sim.layouts(a.layout_seed, a.layouts)
    info = {}
    import d_recorder
    if a.offline_check:
        cfg = load_config(BACKEND_ROOT / "config" / "test_history_mock_v14.json")
        interp_of = lambda: MockInterpreter(cfg)
        from dist_fake_llm import Fake
        agent_of = None
    else:
        if not a.fake and transport is not None:
            sys.exit("transport は --fake の時だけ")
        if a.fake and transport is None:
            sys.exit("--fake には偽の transport が必要（テストから呼ぶ）")
        cfg, info = gate(load_config(), a.budget, a.freeze, a.approve_cost_usd, a.run_id)
        d_recorder.REC.__init__()
        d_recorder.install_transport(transport)          # 送受信の本文を call_id と対応づけて保存（認証ヘッダーは保存しない）
        interp_of = lambda: LLMInterpreter(cfg)
    order = [(t, pid, sc, c) for t in range(a.trial_start, a.trial_start + a.trials) for pid in a.personas.split(",") for sc in lays for c in a.conditions.split(",")]
    full = [f"{pid}/{sc['scene_id']}/{c}/t{t}" for t, pid, sc, c in order]
    canon_path = out / CANON
    if a.resume:
        # 正規予定（分母）が同じでなければ、API を呼ぶ前に止める（v3.2）
        if not canon_path.exists():
            sys.exit(f"{canon_path} が無い（再開の前に正規予定を作る: analysis/dist_canonical.py）")
        canon = json.loads(canon_path.read_text(encoding="utf-8"))
        if sorted(full) != sorted(canon["scheduled"]) or len(full) != len(canon["scheduled"]):
            sys.exit(f"指定した予定（{len(full)} 対話、試行 {a.trial_start}〜{a.trial_start + a.trials - 1}）が正規予定"
                     f"（{len(canon['scheduled'])} 対話、試行 {canon.get('trials')}）と違うため始めない")
    else:
        canon = None
    out.mkdir(parents=True, exist_ok=True)
    if canon is None:
        canon = {"version": VERSION, "run_id": a.run_id, "trials": list(range(a.trial_start, a.trial_start + a.trials)),
                 "personas": a.personas.split(","), "layout_seed": a.layout_seed, "layouts": [sc["scene_id"] for sc in lays],
                 "conditions": a.conditions.split(","), "scheduled": full, "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                 "start_blocked_pre_send": [], "excluded_rows": []}
        canon_path.write_text(json.dumps(canon, ensure_ascii=False, indent=1), encoding="utf-8")
    legacy_blocked = {(x["dialog_id"], int(x["attempt"])) for x in canon.get("start_blocked_pre_send", [])}
    if not a.offline_check:
        (out / "record").mkdir(exist_ok=True)
        d_recorder.REC.set_out(out / "record")
    prog_path = out / "progress.jsonl"
    prog = [json.loads(l) for l in open(prog_path, encoding="utf-8")] if prog_path.exists() else []
    # 送信前の開始不能（start_blocked_pre_send）はモデル対話の試行に数えない（運用上の開始の履歴としては progress に残る）
    blocked = lambda p: bool(int(p.get("start_blocked_pre_send", 0))) or (p["dialog_id"], int(p.get("attempt", 0))) in legacy_blocked
    done_recs = {}
    for p in prog:
        if p["status"] == "done" and not blocked(p):
            done_recs[p["dialog_id"]] = p                 # 最後に完了したモデル対話の試行
    started = [p["dialog_id"] for p in prog if p["status"] == "started"]
    n_done_all = lambda d: sum(1 for p in prog if p["dialog_id"] == d and p["status"] == "done")
    n_done = lambda d: sum(1 for p in prog if p["dialog_id"] == d and p["status"] == "done" and not blocked(p))
    interrupted = [d for d in dict.fromkeys(started) if sum(1 for p in prog if p["dialog_id"] == d and p["status"] == "started") > n_done_all(d)]
    only = set(a.only.split(",")) if a.only else None
    rows_path, tr_path = out / "dialogs.csv", out / "transcripts.jsonl"
    rows = list(csv.DictReader(open(rows_path, encoding="utf-8-sig"))) if rows_path.exists() else []
    not_run, stop, stop_info, consec_tech = [], False, None, []

    sched = [d for d in full if only is None or d in only]

    def skip(did):
        if only is not None and did not in only:
            return True
        if did not in done_recs:
            return False
        if a.retry_technical and int(done_recs[did].get("technical_failure", 0)) and n_done(did) < PLAN["max_attempts_per_dialog"]:
            return False                                    # 技術的失敗だけ、上限まで1回やり直す（結果の良し悪しでは選ばない）
        return True

    def log_prog(rec):
        with open(prog_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    for did in interrupted:
        log_prog({"dialog_id": did, "status": "interrupted_marked", "note": "前回の実行で途中終了。記録は残し、新しいセッションでやり直す"})
    try:
        for trial, pid, sc, cond in order:
            did = f"{pid}/{sc['scene_id']}/{cond}/t{trial}"
            if skip(did):
                continue
            if stop:
                not_run.append(did)
                continue
            attempt = sum(1 for p in prog if p["dialog_id"] == did and p["status"] == "started")   # 以前に始めた回数（中断・やり直しの後は r1, r2…）
            sid = did.replace("/", "__") + (f"__r{attempt}" if attempt else "")
            rec = {"dialog_id": did, "status": "started", "session_id": sid, "attempt": attempt, "ts": time.time()}
            prog.append(rec)
            log_prog(rec)
            svc = SessionService(cfg, out / "sessions", interpreter=interp_of())
            if cond == "history_llm" and not a.offline_check:
                svc._history_selector = HistoryLLMSelector(cfg)
            if cond == "context_memory_llm" and not a.offline_check:
                svc._memory_selector = ContextMemorySelector(cfg)
            if a.offline_check:
                from dist_fake_llm import Fake
                fk = Fake()
                agent1 = agent2 = _ScriptPersona(fk)
            else:
                agent1 = PersonaAgent(cfg, pid, personas["personas"][pid])
                agent2 = agent1                                     # 同じ利用者役が課題2も続ける（履歴を持ち越す）
            d_recorder.REC.trial_ctx = {"dialog": did}
            led0 = None if a.offline_check else _ledger_count(cfg, did)
            tr, t0 = [], time.perf_counter()
            r1 = run_dialogue(svc, sc, pid, agent1, cond, cfg["learner"]["id"], max_turns=PLAN["max_turns_task1"], dialog_id=did + "/task1",
                              transcript=tr, session_id=sid)
            r2, restore = None, {}
            if r1["stop_reason"] not in TECHNICAL:
                p = svc.state(sid)["pending_proposal"]
                if p:
                    svc.feedback(sid, {"proposal_id": p["proposal_id"], "decision": "reject"})
                svc.reset_task(sid)
                # 評価手順（v3）: 課題2は全物体を配置の初期状態へ戻して始める。学習・証拠は変えず、通知は全条件の履歴へ同じく入る
                rr = svc.restore_layout(sid, sc, reason="persona_eval_task2_start", notice=RESTORE_NOTICE)
                restore = {"task2_restore_status": rr["status"],
                           "task2_restore_moved_objects": " ".join(k for k in rr.get("before", {}) if rr["before"][k]["position_m"] != rr["after"][k]["position_m"])}
                n1 = sum(1 for _ in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8"))
                r2 = run_dialogue(svc, sc, pid, agent2, cond, cfg["learner"]["id"], max_turns=PLAN["max_turns_task2"], dialog_id=did + "/task2",
                                  transcript=tr, session_id=sid, existing_session=True, first_message=NEXT_TASK, turn_offset=r1["turns"])
            else:
                n1 = sum(1 for _ in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8"))
            n2 = sum(1 for _ in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8"))
            tech = r1["stop_reason"] in TECHNICAL or ((r2 or {}).get("stop_reason") in TECHNICAL)
            row = {"dialog_id": did, "session_id": sid, "attempt": attempt, "persona": pid, "layout": sc["scene_id"], "condition": cond, "trial": trial,
                   "technical_failure": int(tech), "seconds": round(time.perf_counter() - t0, 2), **restore}
            row.update(PM.task_metrics(svc, sid, tr, truth[pid], cond, 0, n1, "task1", r1["stop_reason"], sc))
            row.update(PM.task_metrics(svc, sid, tr, truth[pid], cond, n1, n2, "task2", (r2 or {}).get("stop_reason", "not_started"), sc))
            if not a.offline_check:
                recs = [x for x in Ledger(ledger_path(cfg), cfg["api"]).records() if x.get("run_id") == cfg["api"].get("run_id") and str(x.get("dialog", "")).startswith(did)]
                row.update(api_calls=len(recs), api_cost_usd=round(sum(x.get("cost_usd") or 0 for x in recs), 6),
                           api_reserved_usd=round(sum(x.get("cost_reserved_usd") or 0 for x in recs), 6))
                n_att = _ledger_count(cfg, did) - led0
                # 開始不能: 技術的停止で、この試行の台帳記録が全役割で 0（送信前の上限判定で止まった＝外部送信 0・応答 0）
                row.update(api_calls_attempt=n_att, start_blocked_pre_send=int(bool(tech) and n_att == 0))
            rows.append(row)
            with open(tr_path, "a", encoding="utf-8") as f:
                for t in tr:
                    f.write(json.dumps(t, ensure_ascii=False) + "\n")
            _write(rows_path, rows)
            rec = {"dialog_id": did, "status": "done", "attempt": attempt, "technical_failure": int(tech),
                   "start_blocked_pre_send": int(row.get("start_blocked_pre_send", 0)), "ts": time.time()}
            prog.append(rec)
            log_prog(rec)
            consec_tech = consec_tech + [did] if tech else []       # この実行の中で続いた技術的失敗の対話（やり直しの回も数える）
            reason = None
            if "budget" in (r1["stop_reason"], (r2 or {}).get("stop_reason")):
                reason = "budget"
            elif len(consec_tech) >= PLAN["stop_after_consecutive_technical_dialogs"]:
                reason = "consecutive_technical_dialogs"
            if reason:
                stop = True
                stop_info = {"reason": reason, "trigger_dialog": did, "consecutive_technical_dialogs": list(consec_tech), "ts": time.time()}
                log_prog({"dialog_id": did, "status": "run_stopped", **stop_info})
    except KeyboardInterrupt:
        _meta(out, a, cfg, info, rows, not_run, "interrupted", sched)
        sys.exit(130)
    _meta(out, a, cfg, info, rows, not_run, "completed" if not stop else f"stopped_by_{stop_info['reason']}", sched, stop_info)
    return out


class _ScriptPersona:
    """オフライン確認用: 偽の利用者役（dist_fake_llm の台本）を PersonaAgent と同じ形で使う。"""

    def __init__(self, fake):
        self.fake, self.call_meta, self.msgs = fake, {}, [{"role": "system", "content": "利用者を演じます"}]

    def act(self, obs):
        self.msgs.append({"role": "user", "content": json.dumps(obs, ensure_ascii=False)})
        r = self.fake.persona({"messages": self.msgs}, self.msgs[-1]["content"])
        self.msgs.append({"role": "assistant", "content": json.dumps(r, ensure_ascii=False)})
        return r, {"attempts": 1}


def _write(path, rows):
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def _meta(out, a, cfg, info, rows, not_run, status, scheduled=None, stop_info=None):
    old = json.loads((out / "meta.json").read_text(encoding="utf-8")) if (out / "meta.json").exists() else {}
    sched = list(dict.fromkeys((old.get("scheduled") or []) + (scheduled or [])))
    (out / "meta.json").write_text(json.dumps({"version": VERSION, "status": status, "offline_check": a.offline_check, "fake": a.fake, "scheduled": sched,
                                               "canonical_schedule": CANON, "trial_start": a.trial_start, "trials": a.trials,
                                               "config_version": cfg["config_version"], "plan": PLAN, "dialogs_done": len(rows), "not_run": not_run,
                                               "technical_failures": [r["dialog_id"] for r in rows if str(r.get("technical_failure")) == "1"],
                                               "stop": ({**stop_info, "not_run_after_stop": not_run} if stop_info else None),
                                               "stops_history": (old.get("stops_history") or []) + ([{**stop_info, "not_run_after_stop": not_run}] if stop_info else []),
                                               **info, "observation": "構造化（画像なし）", "command": " ".join(sys.argv)}, ensure_ascii=False, indent=1),
                                   encoding="utf-8")


if __name__ == "__main__":
    main()
