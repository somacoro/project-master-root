"""pw-dev-v15 の依頼の写しと開始時の状態を保存する（読み取りとハッシュだけ）。再実行しても、既にある写しと記録は上書きしない。
v14 の protocol/v14_protocol.py を雛形にした。v14 までのコード・run・事前条件・結果・台帳と、開始時の利用者の変更を、終了時に照合するための記録。"""
import json, hashlib, subprocess, glob, os, re, datetime
from pathlib import Path
ROOT = Path("/Users/coro/project-master-root")
PW = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights"
V15 = PW / "v15"
(V15 / "protocol").mkdir(parents=True, exist_ok=True)
MARK = "pw-dev-v15として、I′単独の実LLM抽出診断に向けた"
req = V15 / "protocol/request_pw_v15_2026-12-21.md"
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
                if MARK in t.replace("\n", "") and "<pasted_content" in t:
                    m = re.search(r"<pasted_content[^>]*>\n?(.*?)\n?</pasted_content", t, flags=re.S)
                    if m: body = m.group(1)
        if body: break
    assert body, "request not found"
    head = ("# pw-dev-v15 の依頼の写し（Claude Code に貼り付けられた本文のまま）\n\nこの文書は依頼の記録であり、実施記録・採用記録を兼ねない。今回は新規の研究 API の実行 0 回・0 米ドルで、承認記録は作らない。"
            "実施範囲は[方法・結果書](../results_v15_2026-12-21.md)に書く。\n\n---\n\n")
    req.write_text(head + body.strip() + "\n", encoding="utf-8")
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def run(*a): return subprocess.run(a, cwd=ROOT, capture_output=True, text=True).stdout
st_p = V15 / "protocol/start_state_pw_v15.json"
if not st_p.exists():
    code = {}
    for p in sorted(glob.glob(str(ROOT / "python-backend/plaza_backend/consensus*/**/*.py"), recursive=True)) + sorted(glob.glob(str(ROOT / "python-backend/analysis/spatial_step2_*.py"))) + sorted(glob.glob(str(ROOT / "python-backend/tests/test_*.py"))) + sorted(glob.glob(str(ROOT / "python-backend/plaza_backend/*.py"))):
        if "consensus_w15" in p or "pw_v15" in p or "pw_w15" in p or "__pycache__" in p: continue
        code[str(Path(p).relative_to(ROOT))] = sha(p)
    files = []
    for v in ("v14", "v13", "v12", "v11", "v10", "v9", "v8", "v7"):
        files += sorted(x for x in (PW / v).rglob("*") if x.is_file() and x.name != ".progress.lock")
    files += sorted(x for x in (PW / "v6").rglob("*") if x.is_file() and "/requests/" not in str(x))
    files += sorted(x for x in (PW / "v5/iprime3/evaluator_only").glob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/research/spatial_consensus/step2_v2/stage_b").rglob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/ideal_image").rglob("*") if x.is_file())
    inputs = {str(p.relative_to(ROOT)): sha(p) for p in files}
    doc_list = ["doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/decisions_and_open_questions.md", "doc/research/spatial_consensus/experiments.md", "doc/research/spatial_consensus/research_plan.md",
                "doc/research/spatial_consensus/step2_v2/README.md", "doc/research/spatial_consensus/step2_v1/comparison_plan_and_api_estimate.md", "doc/03_architecture.md", "AGENTS.md", "CLAUDE.md",
                "doc/thesis_draft/README.md", "doc/research/spatial_consensus/README_history_2026-12-21.md", "doc/research/spatial_consensus/step2_v2/pref_weights/v14/results_v14_2026-12-21.md"] + sorted(str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "doc/thesis_draft/sc_*.md")))
    docs = {p: {"sha256": sha(ROOT / p), "lines": sum(1 for _ in open(ROOT / p, encoding="utf-8")), "modified_vs_HEAD": bool(run("git", "status", "--porcelain", "--", p).strip())} for p in doc_list if (ROOT / p).exists()}
    (V15 / "protocol/uncommitted_at_start.patch").write_text(run("git", "diff", "HEAD"), encoding="utf-8")
    led = ROOT / "python-backend/data/api_ledger.jsonl"
    import gzip
    mf = json.load(open(PW / "v14/runs/pw-v14-20261221a/manifest.json", encoding="utf-8"))
    rows = mf.get("results", mf).get("files", [])
    mrow = next((r for r in rows if str(r.get("path", "")).endswith("results_v14_2026-12-21.md")), None)
    at_close = hashlib.sha256(gzip.open(PW / "v14/protocol/results_v14_at_close.md.gz").read()).hexdigest()
    v14_rel = {"manifest_sha256": sha(PW / "v14/runs/pw-v14-20261221a/manifest.json"), "manifest_row_results_doc": mrow, "at_close_gz_expanded_sha256": at_close,
               "current_results_doc_sha256": sha(PW / "v14/results_v14_2026-12-21.md"),
               "manifest_matches_at_close": bool(mrow) and mrow.get("sha256") == at_close}
    state = {"recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             "purpose": "pw-dev-v15 の開始時の状態。終了時に、v14 以前のコード・run・事前条件・結果・台帳と、開始時にあった利用者の変更が変わっていないことを照合する",
             "git_head": run("git", "rev-parse", "HEAD").strip(), "git_status_porcelain": [l for l in run("git", "status", "--porcelain").split("\n") if l],
             "commits": {"v12": "ec314c4", "v13": "688ccb0", "v14": "未コミット（作業ツリーにある。開始時の内容を input_sha256 に記録）"},
             "uncommitted_note": "開始時点の未コミットの変更は、v14 一式（コード・run・protocol・結果書。未コミット）、正本 4 件・研究 README・修論 README と第4〜7章の v14 反映とメインチャットの訂正、README_history_2026-12-21.md（メインチャット）、output/seminar_2026-12-15/ の Office の一時ファイルの削除（利用者側。触らない）、v13・v14 の run の空の .progress.lock（排他用。照合から除く）。"
                                 "v14 終了時の manifest の結果書の欄は protocol/results_v14_at_close.md.gz を展開した訂正前の原文に対応し、現在の結果書はメインチャットの訂正後（不正な変更として扱わない）。文書は開始時のハッシュを残し、編集の直前に読み直す",
             "v14_manifest_vs_results": v14_rel,
             "docs_at_start": docs, "code_sha256": code, "input_sha256": inputs,
             "ledger": {"path": "python-backend/data/api_ledger.jsonl", "rows": sum(1 for _ in open(led, "rb")), "sha256": sha(led)},
             "env": {"python": run("/opt/miniconda3/envs/master-moc/bin/python", "--version").strip(), "PLAZA_API_DISABLED": "1 を全ての実行で設定する"}}
    st_p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print("start state written: code", len(code), "inputs", len(inputs), "docs", len(docs), "ledger", state["ledger"]["rows"], state["git_head"][:8])
else:
    print("start state exists (kept)")
print(req.name, req.stat().st_size, sum(1 for _ in open(req, encoding="utf-8")))
