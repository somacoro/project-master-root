"""予備実験の自動リハーサル（ログ→集計の経路確認用）。人による使いやすさ確認の代わりにはならない。

- counterbalancing.csv の slot 1, 2 に従い、参加者 R01, R02（リハーサル用ID）が練習＋本課題3つを行う。
- 履歴LLMは config/test_history_mock.json のモック（先頭候補、評価対象外）。
- 質問票は合成値（REHEARSAL）。結果は実験データではない。
使い方: cd python-backend && python3 analysis/pilot_rehearsal.py
"""
import copy
import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend.config import load_config            # noqa: E402
from plaza_backend.session import SessionService       # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT.parent / "doc" / "pilot"
OUT = DOC / "rehearsal_auto"
TASK_SCRIPT = {
    "T0": [("このベンチを少し右へ動かして", ["bench-001"]), ("もう少し右へ", ["bench-001"]), ("<accept>", None)],
    "T1": [("木陰が好き", []), ("このベンチを木へ近づけて", ["bench-001"]), ("<accept>", None),
           ("このベンチをいい感じに配置して", ["bench-002"]), ("この案は近すぎる", []), ("<accept>", None)],
    "T2": [("中央の余白が好き", []), ("このベンチで中央を空けて", ["bench-001"]), ("<accept>", None),
           ("このベンチをいい感じに配置して", ["bench-002"]), ("<accept>", None)],
    "T3": [("木のそばに座りたい", []), ("木陰が好き", []), ("このベンチを木へ近づけて", ["bench-001"]), ("<accept>", None),
           ("このベンチをいい感じに配置して", ["bench-002"]), ("やっぱりやめて", []),
           ("このベンチをいい感じに配置して", ["bench-002"]), ("<accept>", None)],
}
CODE = {"no_preference": "A", "history_llm": "B", "explicit_state": "C"}


def task_scene(base, tasks, tid):
    sc = copy.deepcopy(base)
    for o in sc["objects"]:
        if o["object_id"] in tasks["tasks"][tid]["layout"]:
            o["position_m"]["x"], o["position_m"]["z"] = tasks["tasks"][tid]["layout"][o["object_id"]]
    return sc


def run_task(svc, base, tasks, pid, tid, cond):
    sid = svc.create_session(task_scene(base, tasks, tid), learner_id="explicit_retained_delta",
                             selection_condition=cond,
                             meta={"participant_id": pid, "task_id": tid, "condition_code": CODE[cond],
                                   "ui_mode": "participant"})["session_id"]
    last = None
    for text, sel in TASK_SCRIPT[tid]:
        if text == "<accept>":
            if last:
                svc.feedback(sid, {"proposal_id": last, "decision": "accept"})
                last = None
            continue
        rev = svc.state(sid)["scene"]["scene_revision"]
        r = svc.propose(sid, {"base_scene_revision": rev, "utterance": text, "selected_ids": sel})
        if r["status"] == "proposed":
            last = r["proposal"]["proposal_id"]
        elif r["status"] == "withdrawn":
            last = None
    return sid


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    data = OUT / "data"
    data.mkdir(parents=True)
    cfg = load_config(ROOT / "config" / "test_history_mock.json")
    svc = SessionService(cfg, data)
    base = json.loads((ROOT.parent / "doc" / "examples" / "scene.example.json").read_text(encoding="utf-8"))
    tasks = json.loads((ROOT / "pilot" / "tasks.json").read_text(encoding="utf-8"))
    slots = list(csv.DictReader(open(DOC / "counterbalancing.csv", encoding="utf-8")))
    qrows = []
    for pid, slot in (("R01", slots[0]), ("R02", slots[1])):
        run_task(svc, base, tasks, pid, "T0", "no_preference")
        for i in (1, 2, 3):
            tid, cond = slot[f"task_{i}"], slot[f"cond_{i}"]
            run_task(svc, base, tasks, pid, tid, cond)
            qrows.append({"participant_id": pid, "task_id": tid, "condition_code": CODE[cond], "end_reason": "accepted",
                          "Q1": 5, "Q2": "NA" if cond == "no_preference" else 4, "Q3": 4, "Q4": 3,
                          "F1": "REHEARSAL", "F2": "REHEARSAL", "note": "合成値（リハーサル）。実験データではない"})
        qrows.append({"participant_id": pid, "task_id": "POST", "P1": "判断できない", "P2": 5, "P3": 4, "P4": "なし",
                      "note": "合成値（リハーサル）"})
    keys = ["participant_id", "task_id", "condition_code", "end_reason", "Q1", "Q2", "Q3", "Q4", "F1", "F2",
            "P1", "P2", "P3", "P4", "F3", "note"]
    with open(OUT / "questionnaire_rehearsal.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(qrows)
    r = subprocess.run([sys.executable, str(ROOT / "analysis" / "pilot_analysis.py"), "--data", str(data),
                        "--questionnaire", str(OUT / "questionnaire_rehearsal.csv"), "--out", str(OUT / "results")],
                       capture_output=True, text=True)
    print(r.stdout, r.stderr)
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
