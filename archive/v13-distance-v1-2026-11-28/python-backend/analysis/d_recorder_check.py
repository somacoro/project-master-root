"""記録層の有無で結果が変わらないことをモック（偽の通信）で確かめる（APIなし・開発用 L1〜L5 だけ）。
同じ偽応答の列で、(a) 凍結ランナーだけ、(b) 記録層つき を実行し、出力 CSV を比べる（時間の列は除く）。
  python analysis/d_recorder_check.py D1|D2
"""
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
part = sys.argv[1]
SCR = Path(os.environ.get("D_CHECK_OUT", tempfile.mkdtemp()))
child = r'''
import json, os, sys, hashlib
sys.path.insert(0, "{here}")
import d_common as D
from pathlib import Path
from plaza_backend import llm_client
D.BUDGET = Path(os.environ["CHK_BUDGET"])
D.FREEZE = Path(os.environ["CHK_FREEZE"])
D.eval_layouts = lambda ids=None: [l for l in D.dev_layouts() if l["layout_id"].startswith(("L1", "L3", "L5"))]
n = [0]
def fake(url, headers, payload, timeout):
    n[0] += 1
    if n[0] == 3:
        raise llm_client.APIError("http_error", "HTTP 500: fake", status=500)
    sysm = payload["messages"][0]["content"]
    user = payload["messages"][-1]["content"]
    h = int(hashlib.sha256(user.encode()).hexdigest(), 16)
    if "候補の中から" in sysm:
        c = json.loads(user)["candidates"]
        out = {{"candidate_id": c[h % len(c)]["candidate_id"], "reason": "fake"}}
    elif "ペルソナ" in sysm:
        obs = json.loads(user) if user.startswith("{{") else {{}}
        pid = (obs.get("pending_proposal") or {{}}).get("proposal_id")
        k = sum(1 for m in payload["messages"] if m["role"] == "assistant")
        seq = [("say", "このベンチを木へ近づけて", "bench-001"), ("accept", None, None), ("say", "このベンチをいい感じに配置して", "bench-002"), ("accept", None, None), ("finish", None, None)]
        d, t, s = seq[min(k, 4)]
        if d == "accept" and not pid:
            d, t, s = "finish", None, None
        out = {{"decision": d, "utterance": t, "selected_object_id": s, "evaluated_proposal_id": pid if d == "accept" else None, "private_reason": ""}}
    else:
        u = json.loads(user); t = u["utterance"]; sel = u["selected_ids"]
        act = "approach" if "近づけ" in t else "retreat" if "離し" in t else "clear_center" if "中央を空け" in t else "relocate" if "いい感じ" in t else ("move" if "動か" in t else None)
        ev = []
        if "木陰" in t or "木の近く" in t: ev = [{{"feature_id": "shade_proximity", "polarity": 1, "source_span": t[:4], "scope": "general"}}]
        edit = {{"action": act, "target_ids": sel, "direction": "左" if "左" in t else None, "small": "少し" in t, "reference_type": "tree" if "木" in t and act in ("approach", "retreat") else None}} if act else None
        out = {{"edit": edit, "preview_correction": None, "withdraw": False, "evidence": ev, "clarification": None, "edit_exception": False, "retractions": [], "unhandled": []}}
    return {{"choices": [{{"message": {{"content": json.dumps(out, ensure_ascii=False)}}, "finish_reason": "stop"}}], "usage": {{"prompt_tokens": 1000, "completion_tokens": 20}}, "model": "fake"}}
mode, part, argv = sys.argv[1], sys.argv[2], sys.argv[3:]
if mode == "plain":
    llm_client.http_transport = fake
    import importlib
    m = importlib.import_module("run_D1" if part == "D1" else "run_D2")
    if part == "D2":
        import plaza_backend.persona as P   # PersonaAgent は構築時に http_transport を読む
    sys.argv = ["x"] + argv
    m.main()
else:
    import d_recorder
    d_recorder.run(part, ["--freeze", os.environ["CHK_FREEZE"]] + argv, base_transport=fake)
'''.format(here=str(HERE))
res = {}
for mode in ("plain", "recorded"):
    rid = f"_reccheck-{part}-{mode}"
    root = HERE.parents[1] / "doc" / "experiments" / "D" / rid
    if root.exists():
        shutil.rmtree(root)
    with tempfile.TemporaryDirectory() as t:
        b = Path(t) / "budget.json"
        b.write_text(json.dumps({"approved_additional_usd": 1.0, "ledger_at_approval_usd": 0.0, "human_checks_done": True}), encoding="utf-8")
        env = {**os.environ, "CHK_BUDGET": str(b), "CHK_FREEZE": os.environ.get("CHK_FREEZE", str(HERE.parents[1] / "doc" / "research" / "eval_v2" / "freeze_v12_D2.json")), "PLAZA_API_LEDGER": str(Path(t) / "ledger.jsonl")}
        env.pop("PLAZA_API_DISABLED", None)
        argv = ["--track", "nl", "--run-id", rid, "--approve-cost-usd", "1.0"] if part == "D1" else ["--trial", "0", "--run-id", rid, "--approve-cost-usd", "1.0"]
        p = subprocess.run([sys.executable, "-c", child, mode, part, *argv], cwd=HERE.parent, env=env, capture_output=True, text=True)
        if p.returncode:
            sys.exit(p.stdout[-2000:] + p.stderr[-3000:])
    files = ["fixed_input.csv", "steps.csv"] if part == "D1" else ["dialogs.csv", "transcripts.jsonl"]
    norm = {}
    for f in files:
        txt = (root / f).read_text(encoding="utf-8-sig")
        txt = txt.replace(rid, "RID")
        if f.endswith(".csv"):
            rows = list(csv.DictReader(txt.splitlines()))
            for r in rows:
                for k in list(r):
                    if re.search(r"latency|elapsed|_ms$|_s$|session_id|call_id|^ts$", k):
                        r.pop(k)
            txt = json.dumps(rows, ensure_ascii=False)
        else:
            txt = re.sub(r'"(latency_ms|elapsed_ms|elapsed_s|call_id|ts|session_id)": [^,}]+', '"\\1": X', txt)
            txt = re.sub(r"p-[0-9a-f]{10}", "p-X", txt)
            txt = re.sub(r"\b[0-9a-f]{32}\b", "UUID", txt)          # request_id（実行ごとの乱数）
        norm[f] = txt
    rec = root / "record"
    res[mode] = {"hash": {f: hashlib.sha256(v.encode()).hexdigest() for f, v in norm.items()}, "files": sorted(x.name for x in rec.iterdir()) if rec.exists() else []}
    if rec.exists():
        calls = [json.loads(l) for l in open(rec / "api_calls.jsonl", encoding="utf-8")]
        res[mode].update(calls=len(calls), failed_recorded=sum(1 for c in calls if c["transport"] and c["transport"]["outcome"] == "exception"),
                         headers_saved=any("Authorization" in json.dumps(c, ensure_ascii=False) or "Bearer" in json.dumps(c, ensure_ascii=False) for c in calls),
                         sessions=len(list((root / "sessions").iterdir())) if (root / "sessions").exists() else None)
    dst = SCR / rid
    if dst.exists():
        shutil.rmtree(dst)
    shutil.move(str(root), dst)
ok = res["plain"]["hash"] == res["recorded"]["hash"]
print(json.dumps({"part": part, "same_outputs": ok, **res, "kept_in": str(SCR)}, ensure_ascii=False, indent=1))
sys.exit(0 if ok else 1)
