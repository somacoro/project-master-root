"""保存した送受信の本文による再生（無料・API なし）。版: nextver-replay-v1（2026-12-04）

d_recorder が保存した api_calls.jsonl（各呼び出しの送信本文と応答）を読み、同じ送信本文が来たら保存した応答を返す transport。
送信本文が一致しなければ止める（ReplayMiss）。新しい API の呼び出し・台帳の課金は無い（台帳は一時ファイルにする）。
用途: 系列診断 v1 の台本の履歴を、R を直した経路（gated_v2.SessionServiceGateV2）で作り直し、同じ観測から
各機会の入力・状態・V/R（gate-vr-v2）・制御後の入力を得る。解釈器の出力は保存済みのものそのままで、作り直しではない。
"""
import copy
import json
import shutil
import time
from collections import Counter
from pathlib import Path

VERSION = "nextver-replay-v1"


class ReplayMiss(RuntimeError):
    pass


def _key(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


class ReplayTransport:
    def __init__(self, api_call_files):
        self.table, self.used, self.misses = {}, Counter(), []
        for f in api_call_files:
            for line in open(f, encoding="utf-8"):
                if not line.strip():
                    continue
                r = json.loads(line)
                t = r.get("transport") or {}
                if t.get("outcome") == "response":
                    self.table.setdefault(_key(t["request"]), []).append(t["response"])
        self.calls = []

    def __call__(self, url, headers, payload, timeout):
        k = _key(payload)
        if k not in self.table:
            self.misses.append(payload)
            raise ReplayMiss("保存した送信本文に一致しない呼び出し（再生できない）")
        i = self.used[k]
        resps = self.table[k]
        self.used[k] += 1
        self.calls.append("replay")
        return copy.deepcopy(resps[min(i, len(resps) - 1)])


def replay_sequences(spec, record_files, out, cfg, svc_class, sq, sid_map=None):
    """系列診断 v1 と同じ台本・規則で、保存した応答を使って履歴を作り直す（sq = nextver_seqdiag モジュール）。"""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tr = ReplayTransport(record_files)
    for seq in spec["sequences"]:
        sq_id = seq["seq_id"]
        sid = (sid_map or {}).get(sq_id, sq_id)                 # 元の実行と同じセッション ID（送信本文の配置に含まれるため）
        _p = lambda rec: sq._append(out / "progress.jsonl", rec)
        _p({"seq_id": sq_id, "status": "started", "attempt": 0, "session_id": sid, "ts": time.time()})
        svc = svc_class(cfg, out / "sessions", transport=tr, api_key="replay-not-real")
        layout = sq.layout_of(seq)
        if seq.get("fork_of"):
            src = out / "forks" / seq["fork_point"]
            sq.fork_copy(src, out / "sessions" / sid, sid)
            for t in sq._jsonl(out / "forks" / (seq["fork_point"] + "_transcript.jsonl")):
                sq._append(out / "transcripts.jsonl", {**t, "seq_id": sq_id, "session_id": sid, "shared_prefix_from": t["seq_id"]})
        else:
            svc.create_session(copy.deepcopy(layout), session_id=sid, selection_condition="no_preference",
                               meta={"seq_id": sq_id, "ui_mode": "scripted_user"})
        drv = sq.Driver(svc, sid, sq_id, out, spec["reaction_texts"])
        tech = False
        for step in seq["steps"]:
            if step.get("fork_point"):
                snap = out / "forks" / step["fork_point"]
                if svc.state(sid)["pending_proposal"] is None and not snap.exists():
                    svc.get(sid).save()
                    shutil.copytree(out / "sessions" / sid, snap)
                    rows = [t for t in sq._jsonl(out / "transcripts.jsonl") if t.get("session_id") == sid]
                    Path(str(snap) + "_transcript.jsonl").write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in rows), encoding="utf-8")
                continue
            if step.get("end_task"):
                drv.end_task(layout)
                continue
            res = drv.request(step)
            sq._append(out / "requests.jsonl", {"seq_id": sq_id, "session_id": sid, **res})
            if res["technical"]:
                tech = True
                break
        _p({"seq_id": sq_id, "status": "done", "technical": int(tech), "session_id": sid, "ts": time.time()})
    return {"version": VERSION, "replayed_calls": len(tr.calls), "misses": len(tr.misses), "recorded_requests": len(tr.table),
            "unused_recorded": sum(1 for k, v in tr.table.items() if tr.used[k] == 0)}
