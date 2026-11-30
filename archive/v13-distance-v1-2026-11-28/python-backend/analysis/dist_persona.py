"""距離方式のペルソナ対話（2つの課題）。評価計画 §6.2。実APIは利用者の承認後だけ（--approve-cost-usd と予算ファイル）。
  オフライン確認（台本の利用者・規則解釈・モックの履歴/メモ、評価対象外）: python analysis/dist_persona.py --offline-check --run-id <id>
  実行（承認後）: python analysis/dist_persona.py --run-id <id> --approve-cost-usd X --trials 2
観察は構造化された配置情報（座標・木までの距離・中立の提案説明・確認文）で、Unity の画像ではない。
課題1: ベンチ1を整える → ベンチ2を任せる → 終了。システムが課題を終了 → 課題2: ベンチ2をもう一度任せる → 終了。
評価用の区間（personas_dist_eval_v1.json）は集計だけで使い、利用者役・編集側へ渡さない。
"""
import argparse
import copy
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
from plaza_backend.persona import PersonaAgent                              # noqa: E402
from plaza_backend.persona_dialogue import run_dialogue                     # noqa: E402
from plaza_backend.session import SessionService                            # noqa: E402
import dist_sim                                                             # noqa: E402

ROOT = BACKEND_ROOT.parent
CONDS = ("no_preference", "distance_S", "history_llm", "context_memory_llm")
NEXT_TASK = "この配置課題を終了しました。次の配置課題です。もう一つのベンチ（bench-002）を、場所を指定せずに任せてください。"
VERSION = "dist-persona-v1"


class ScriptAgent:
    """オフライン確認用の固定台本（評価には使わない）。"""

    def __init__(self, lines):
        self.q, self.call_meta = list(lines), {}

    def act(self, obs):
        d, text, sel = self.q.pop(0) if self.q else ("finish", None, None)
        pid = (obs.get("pending_proposal") or {}).get("proposal_id")
        if d in ("revise", "accept") and not pid:
            d, text = "finish", None
        return {"decision": d, "utterance": text, "selected_object_id": sel, "evaluated_proposal_id": pid, "private_reason": ""}, {"attempts": 1}


SCRIPT1 = [("say", "このベンチを木へ近づけて", "bench-001"), ("revise", "木に近すぎる", None), ("revise", "この距離ならよい", None),
           ("say", "今回のほかのベンチにも", None), ("accept", None, None), ("say", "このベンチをいい感じに配置して", "bench-002"), ("accept", None, None), ("finish", None, None)]
SCRIPT2 = [("say", "このベンチをいい感じに配置して", "bench-002"), ("accept", None, None), ("finish", None, None)]


def first_delegation(events, after_turn_event_index=0):
    """課題内の最初の任せ提案（bench-002 の relocate、提示案基準でない）。"""
    for i, e in enumerate(events[after_turn_event_index:], after_turn_event_index):
        if e["event_type"] == "proposal_presented" and e["intent"]["relation_id"] == "relocate_free" and not e.get("base_is_preview") \
                and e["changed_object_ids"] == ["bench-002"]:
            return i, e
    return None, None


def metrics(svc, sid, truth, pid, task_split):
    events = [json.loads(l) for l in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8")]
    st = svc.get(sid).pref["distance"]
    b1_scope = truth["b1_scope"]

    def truth_scope(e):
        if e["target_object_id"] == "bench-001":
            return b1_scope
        return "task" if pid == "R2" else "general"
    out = {}
    for k, (lo, hi) in enumerate(task_split):
        idx, e = first_delegation(events[lo:hi])
        tag = f"task{k + 1}"
        iv = truth[f"b2_{tag}"]
        if e is None:
            out[f"{tag}_reached"] = 0
            continue
        cg = next(x for x in events[lo:hi][idx::-1] if x["event_type"] == "candidates_generated" and x["proposal_id"] == e["proposal_id"])
        tree = next(o for o in e["proposed_scene"]["objects"] if o["type_id"] == "tree")["position_m"]
        dist = lambda cid: math.hypot(*(a - b for a, b in zip(next(c for c in cg["candidates"] if c["candidate_id"] == cid)["target_positions"]["bench-002"],
                                                              (tree["x"], tree["z"]))))
        d = DP.center_distance(e["proposed_scene"], "bench-002", next(o for o in e["proposed_scene"]["objects"] if o["type_id"] == "tree")["object_id"])
        row = {f"{tag}_reached": 1, f"{tag}_distance_m": round(d, 3)}
        if iv:
            row.update({f"{tag}_in_interval": int(iv[0] <= d <= iv[1]), f"{tag}_violation_m": round(max(iv[0] - d, 0, d - iv[1]), 3),
                        f"{tag}_covered": int(any(iv[0] <= dist(c["candidate_id"]) <= iv[1] for c in cg["candidates"]))})
        task_id = f"t{k + 1:03d}"
        prop = svc.get(sid).proposals[e["proposal_id"]]
        for mode in ("distance_N", "distance_F", "distance_P", "distance_R", "distance_S"):
            if mode == "distance_N":
                cid = prop["comparison_selections"]["no_preference"]["candidate_id"]
                used = []
            else:
                cid = prop["comparison_selections"][mode]["candidate_id"]
                used = prop["distance_audit"]["modes"][mode]["estimate"].get("used_evidence_ids") or []
            ev = {x["evidence_id"]: x for x in st["evidence"]}
            bad = [u for u in used if not (truth_scope(ev[u]) == "general" or (truth_scope(ev[u]) == "task" and ev[u]["task_id"] == task_id))]
            dd = dist(cid)
            row[f"{tag}_cmp_{mode}_distance_m"] = round(dd, 3)
            if iv:
                row[f"{tag}_cmp_{mode}_in_interval"] = int(iv[0] <= dd <= iv[1])
            row[f"{tag}_cmp_{mode}_misuse"] = int(bool(bad))
        out.update(row)
    ev = st["evidence"]
    out.update(evidence_n=len(ev), evidence_kinds=" ".join(f"{e['target_object_id'][-1]}:{e['feedback_kind']}:{e['scope']['kind']}" for e in ev),
               questions=len(st["questions"]), answered=sum(q["status"] == "answered" for q in st["questions"]),
               b1_scope_truth=b1_scope)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--offline-check", action="store_true")
    ap.add_argument("--approve-cost-usd", type=float)
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--personas", default="R1,R2,R3,R4,R5,R6")
    ap.add_argument("--conditions", default=",".join(CONDS))
    a = ap.parse_args()
    out = ROOT / "doc" / "research" / "distance_v1" / a.run_id
    if out.exists():
        sys.exit(f"{out} は既にある")
    personas = json.loads((BACKEND_ROOT / "personas" / "personas_dist_v1.json").read_text(encoding="utf-8"))
    truth = json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]
    if a.offline_check:
        cfg = load_config(BACKEND_ROOT / "config" / "test_history_mock_v13.json")
        lays = dist_sim.layouts(101, 1)
        interp, agent_of = MockInterpreter(cfg), (lambda pid, k: ScriptAgent(SCRIPT1 if k == 1 else SCRIPT2))
    else:
        sys.exit("実API の評価は未承認（新しい予算の承認と、ペルソナ本文の人手確認が必要）。オフライン確認は --offline-check")
    out.mkdir(parents=True)
    rows, tr = [], []
    for trial in range(a.trials):
        for pid in a.personas.split(","):
            for li, sc in enumerate(lays):
                for cond in a.conditions.split(","):
                    did = f"{pid}/{sc['scene_id']}/{cond}/t{trial}"
                    svc = SessionService(cfg, out / "sessions", interpreter=interp)
                    t0 = time.perf_counter()
                    sid = did.replace("/", "__")
                    r1 = run_dialogue(svc, sc, pid, agent_of(pid, 1), cond, cfg["learner"]["id"], max_turns=10, dialog_id=did + "/task1",
                                      transcript=tr, session_id=sid)
                    n1 = sum(1 for _ in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8"))
                    r2 = None
                    if r1["stop_reason"] not in ("budget", "network", "consecutive_failures"):
                        p = svc.state(sid)["pending_proposal"]
                        if p:
                            svc.feedback(sid, {"proposal_id": p["proposal_id"], "decision": "reject"})
                        svc.reset_task(sid)
                        n1 = sum(1 for _ in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8"))
                        r2 = run_dialogue(svc, sc, pid, agent_of(pid, 2), cond, cfg["learner"]["id"], max_turns=6, dialog_id=did + "/task2",
                                          transcript=tr, session_id=sid, existing_session=True, first_message=NEXT_TASK, turn_offset=r1["turns"])
                    n2 = sum(1 for _ in open(svc.data_dir / sid / "events.jsonl", encoding="utf-8"))
                    m = metrics(svc, sid, truth[pid], pid, [(0, n1), (n1, n2)])
                    rows.append({"dialog_id": did, "persona": pid, "layout": sc["scene_id"], "condition": cond, "trial": trial,
                                 "task1_turns": r1["turns"], "task1_stop": r1["stop_reason"], "task2_turns": (r2 or {}).get("turns"),
                                 "task2_stop": (r2 or {}).get("stop_reason"), "revise": r1["revise"] + ((r2 or {}).get("revise") or 0),
                                 "clarification": r1["clarification"] + ((r2 or {}).get("clarification") or 0),
                                 "system_failed": r1["system_failed"] + ((r2 or {}).get("system_failed") or 0),
                                 "seconds": round(time.perf_counter() - t0, 2), **m})
    with open(out / "transcripts.jsonl", "w", encoding="utf-8") as f:
        for t in tr:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    import csv
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(out / "dialogs.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    (out / "meta.json").write_text(json.dumps({"version": VERSION, "offline_check": a.offline_check, "config_version": cfg["config_version"],
                                               "personas": personas["version"], "dialogs": len(rows), "observation": "構造化（画像なし）",
                                               "command": " ".join(sys.argv)}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"dialogs": len(rows)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
