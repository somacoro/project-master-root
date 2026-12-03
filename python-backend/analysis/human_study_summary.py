"""人による比較実験 v2 のログ集計（human-study-summary-v1、2026-12-02、準備。実施前）。
Unity から作られたセッション（server の data_dir/<session_id>/events.jsonl・committed_scene.json）を、参加者×ブロック×課題の表にする。
  python analysis/human_study_summary.py --sessions <data_dir> --assignment ../doc/human_study_v2/assignment.csv \
      --condition-key <研究者だけが持つ条件コード表.csv> [--questionnaire <転記CSV>] --out <出力先>
- 参加者・ブロックは session meta（participant_id・task_id・condition_code）から取る。条件コード→条件名の表は研究者だけが持ち、
  集計の最後にだけ結合する（条件を伏せた表 blind.csv も出す）。
- 人には評価区間（真値）が無い。区間内率は出さない。指標は行動（任せた案をそのまま採用したか、その後の訂正数、確認の数、時間）と
  質問票。距離は記述（任せた案の木までの距離、本人が課題1で整えた bench-001 の距離）で、好みの正解とは扱わない。
- 任せる依頼の同定は deleg-id-v1（dist_persona_metrics）を、発話と選択対象だけで行う。
"""
import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plaza_backend import distance_pref as DP            # noqa: E402
import dist_persona_metrics as PM                         # noqa: E402

VERSION = "human-study-summary-v1"
B2 = "bench-002"


def _jsonl(p):
    p = Path(p)
    return [json.loads(l) for l in open(p, encoding="utf-8")] if p.exists() else []


def _ts(e):
    try:
        return datetime.fromisoformat(e["timestamp"]).timestamp()
    except (KeyError, ValueError):
        return None


def split_tasks(ev):
    """課題の区切り（task_ended）で events を分ける。"""
    out, cur = [], []
    for e in ev:
        cur.append(e)
        if e["event_type"] == "task_ended":
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def task_rows(sdir):
    ev = _jsonl(sdir / "events.jsonl")
    if not ev:
        return []
    meta = next((e for e in ev if e["event_type"] == "session_started"), {})
    m = meta.get("session_meta") or meta.get("meta") or {}
    cs = json.loads((sdir / "committed_scene.json").read_text(encoding="utf-8")) if (sdir / "committed_scene.json").exists() else {}
    dist = ((cs.get("preference_state") or {}).get("distance") or {})
    rows = []
    for k, seg in enumerate(split_tasks(ev)):
        tid = f"t{k + 1:03d}"
        utts = [e for e in seg if e["event_type"] == "utterance_received"]
        props = {e["proposal_id"]: e for e in seg if e["event_type"] == "proposal_presented"}
        prop_by_req = {e.get("request_id"): e for e in props.values()}
        fb = [e for e in seg if e["event_type"] == "feedback_received"]
        first = None
        last_sel = None
        for u in utts:
            sel = (u.get("selected_ids") or [None])[0] or last_sel
            last_sel = sel or last_sel
            cls = PM.classify_utterance(u.get("utterance"))
            if cls in ("delegation", "delegation_with_constraint") and (sel == B2 or PM.B2_TEXT.search(u.get("utterance") or "")):
                first = u
                break
        r = {"session_id": sdir.name, "participant_id": m.get("participant_id", ""), "block_task_id": m.get("task_id", ""),
             "condition_code": m.get("condition_code", ""), "task": tid, "utterances": len(utts),
             "corrections": sum(1 for p in props.values() if p.get("base_is_preview")),
             "accepts": sum(1 for f in fb if f.get("decision") == "accept"), "rejects": sum(1 for f in fb if f.get("decision") == "reject"),
             "failures": sum(1 for e in seg if e["event_type"] == "failure"),
             "seconds": round((_ts(seg[-1]) or 0) - (_ts(seg[0]) or 0), 1) if _ts(seg[0]) else "",
             "questions_new": sum(1 for e in dist.get("events", []) if e.get("kind") == "question_asked"
                                  and e.get("question_id") in {q["question_id"] for q in dist.get("questions", []) if q.get("task_id") == tid}),
             "questions_answered": sum(1 for q in dist.get("questions", []) if q.get("task_id") == tid and q.get("status") == "answered"),
             "distance_evidence": sum(1 for e in dist.get("evidence", []) if e.get("task_id") == tid),
             "evidence_scope_by_answer": sum(1 for e in dist.get("evidence", []) if e.get("task_id") == tid
                                             and ((e.get("scope") or {}).get("confirmed_by") or e.get("scope_inherited")))}
        if first is None:
            r.update(delegation_found=0, first_delegation_outcome="not_reached")
        else:
            p = prop_by_req.get(first.get("request_id"))
            r["delegation_found"] = 1
            r["first_delegation_utterance"] = first.get("utterance")
            if p is None:
                r["first_delegation_outcome"] = "no_proposal"
            else:
                sc = p.get("proposed_scene") or {}
                tree = next((o["object_id"] for o in sc.get("objects", []) if o.get("type_id") == "tree"), None)
                r["first_delegation_outcome"] = "proposed"
                r["first_delegation_distance_m"] = round(DP.center_distance(sc, B2, tree), 3) if tree and sc else ""
                r["first_delegation_accepted_as_is"] = int(any(f.get("proposal_id") == p["proposal_id"] and f.get("decision") == "accept" for f in fb))
                r["corrections_after_delegation"] = sum(1 for q in props.values() if q.get("base_is_preview") and (_ts(q) or 0) > (_ts(p) or 0))
        rows.append(r)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--assignment")
    ap.add_argument("--condition-key", help="condition_code,condition の CSV（研究者だけ）")
    ap.add_argument("--questionnaire")
    a = ap.parse_args(argv)
    rows = []
    for sdir in sorted(Path(a.sessions).iterdir()):
        if sdir.is_dir():
            rows += task_rows(sdir)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    def write(name, rs):
        keys = list(dict.fromkeys(k for r in rs for k in r))
        with open(out / name, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rs)
    write("blind_tasks.csv", rows)                    # 条件名を含まない
    if a.condition_key:
        key = {r["condition_code"]: r["condition"] for r in csv.DictReader(open(a.condition_key, encoding="utf-8-sig"))}
        un = [{**r, "condition": key.get(r["condition_code"], "")} for r in rows]
        write("unblinded_tasks.csv", un)
    summary = {"version": VERSION, "sessions": len({r["session_id"] for r in rows}), "tasks": len(rows),
               "delegation_found": sum(r.get("delegation_found", 0) for r in rows),
               "note": "人の行動ログの記述。真の好みの区間は無いので区間内率は出さない。有意差・一般的な優位は言わない"}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return rows


if __name__ == "__main__":
    main()
