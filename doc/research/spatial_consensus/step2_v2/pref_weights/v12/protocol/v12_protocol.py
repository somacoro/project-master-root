"""pw-dev-v12 の依頼の写しと開始時の状態を保存する（読み取りとハッシュだけ）。再実行しても、既にある写しと記録は上書きしない。"""
import json, hashlib, subprocess, glob, os, re, datetime
from pathlib import Path
ROOT = Path("/Users/coro/project-master-root")
PW = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights"
V12 = PW / "v12"
(V12 / "protocol").mkdir(parents=True, exist_ok=True)
req = V12 / "protocol/request_pw_v12_2026-12-20.md"
if not req.exists():
    body = None
    for tr in sorted(glob.glob("/Users/coro/.claude/projects/-Users-coro-project-master-root/*.jsonl"), key=os.path.getmtime, reverse=True)[:4]:
        for line in open(tr, encoding="utf-8"):
            try: r = json.loads(line)
            except Exception: continue
            if r.get("type") != "user": continue
            c = r.get("message", {}).get("content")
            texts = [c] if isinstance(c, str) else [x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text"]
            for t in texts:
                if "pw-dev-v11の実施後の開発として、人物別選好・空間編集の" in t and "<pasted_content" in t:
                    m = re.search(r"<pasted_content[^>]*>\n?(.*?)\n?</pasted_content", t, flags=re.S)
                    if m: body = m.group(1)
        if body: break
    assert body, "request not found"
    head = ("# pw-dev-v12 の依頼の写し（Claude Code に貼り付けられた本文のまま）\n\nこの文書は依頼の記録であり、実施記録・採用記録を兼ねない。今回は新規の研究 API の実行 0 回・0 米ドルで、承認記録は作らない。"
            "実施範囲は[結果書](../results_v12_2026-12-20.md)に書く。\n\n---\n\n")
    req.write_text(head + body.strip() + "\n", encoding="utf-8")
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def run(*a): return subprocess.run(a, cwd=ROOT, capture_output=True, text=True).stdout
st_p = V12 / "protocol/start_state_pw_v12.json"
if not st_p.exists():
    code = {}
    for p in sorted(glob.glob(str(ROOT / "python-backend/plaza_backend/consensus*/**/*.py"), recursive=True)) + sorted(glob.glob(str(ROOT / "python-backend/analysis/spatial_step2_*.py"))) + sorted(glob.glob(str(ROOT / "python-backend/tests/test_*.py"))) + sorted(glob.glob(str(ROOT / "python-backend/plaza_backend/*.py"))):
        if "consensus_w12" in p or "pw_v12" in p or "pw_w12" in p or "__pycache__" in p: continue
        code[str(Path(p).relative_to(ROOT))] = sha(p)
    files = []
    for v in ("v11", "v10", "v9", "v8", "v7"):
        files += sorted(x for x in (PW / v).rglob("*") if x.is_file())
    files += sorted(x for x in (PW / "v6").rglob("*") if x.is_file() and "/requests/" not in str(x))
    files += sorted(x for x in (PW / "v5/iprime3/evaluator_only").glob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/research/spatial_consensus/step2_v2/stage_b").rglob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/ideal_image").rglob("*") if x.is_file())
    inputs = {str(p.relative_to(ROOT)): sha(p) for p in files}
    doc_list = ["doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/decisions_and_open_questions.md", "doc/research/spatial_consensus/experiments.md", "doc/research/spatial_consensus/research_plan.md",
                "doc/research/spatial_consensus/step2_v2/README.md", "doc/research/spatial_consensus/step2_v1/comparison_plan_and_api_estimate.md", "doc/03_architecture.md",
                "doc/research/spatial_consensus/step2_v2/pref_weights/v11/results_v11_2026-12-20.md", "doc/thesis_draft/README.md"] + sorted(str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "doc/thesis_draft/sc_*.md")))
    docs = {p: {"sha256": sha(ROOT / p), "lines": sum(1 for _ in open(ROOT / p, encoding="utf-8")), "modified_vs_HEAD": bool(run("git", "status", "--porcelain", "--", p).strip())} for p in doc_list}
    (V12 / "protocol/uncommitted_at_start.patch").write_text(run("git", "diff", "HEAD"), encoding="utf-8")
    led = ROOT / "python-backend/data/api_ledger.jsonl"
    state = {"recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             "purpose": "pw-dev-v12 の開始時の状態。終了時に、v11 以前のコード・run・事前条件・結果・台帳が変わっていないことを照合する",
             "git_head": run("git", "rev-parse", "HEAD").strip(), "git_status_porcelain": [l for l in run("git", "status", "--porcelain").split("\n") if l],
             "commits": {"v9": "68dcc08", "v10": "96e93a2", "v10_p002_correction": "7d7d6d5", "v11": "0313472"},
             "uncommitted_note": "開始時点の未コミットの変更は、output/seminar_2026-12-15/ の Office の一時ファイルの削除 1 件だけ（利用者側の並行作業。触らない）。v11 の終了後の訂正は v11 のコミットに含まれ、差分は v11/report/post_review_2026-12-20.patch にある（記録用。作業ツリーには適用しない）",
             "docs_at_start": docs, "code_sha256": code, "input_sha256": inputs,
             "ledger": {"path": "python-backend/data/api_ledger.jsonl", "rows": sum(1 for _ in open(led, "rb")), "sha256": sha(led)},
             "v11_core_impl_sha": "616969952ec97f00",
             "env": {"python": run("/opt/miniconda3/envs/master-moc/bin/python", "--version").strip(), "PLAZA_API_DISABLED": "1 を全ての実行で設定する"}}
    st_p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print("start state written: code", len(code), "inputs", len(inputs), "docs", len(docs), "ledger", state["ledger"]["rows"], state["git_head"][:8])
else:
    print("start state exists (kept)")
print(req.stat().st_size, sum(1 for _ in open(req, encoding="utf-8")))
