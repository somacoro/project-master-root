"""pw-dev-v16 の開始時の状態を保存する（読み取りとハッシュだけ）。再実行しても、既にある記録は上書きしない。
v15 の protocol/v15_protocol.py を雛形にした。依頼の写しは request_pw_v16_2026-12-21.md（チャットの本文から保存済み）。
v15 以前のコード・run・事前条件・結果・台帳と、開始時の未コミットの変更（v14・v15 一式、メインチャットの訂正）を、終了時に照合するための記録。"""
import datetime
import glob
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("/Users/coro/project-master-root")
PW = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights"
V16 = PW / "v16"
(V16 / "protocol").mkdir(parents=True, exist_ok=True)
req = V16 / "protocol/request_pw_v16_2026-12-21.md"
assert req.exists(), "依頼の写しがない"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(*a):
    return subprocess.run(a, cwd=ROOT, capture_output=True, text=True).stdout


def manifest_vs_close(ver, mrel):
    """終了時 manifest の結果書の欄が、protocol/results_v*_at_close.md.gz の展開後に対応するか。manifest の各行と現在のファイルの一致数も記録する。"""
    mp = PW / ver / mrel
    mf = json.load(open(mp, encoding="utf-8"))
    rows = mf.get("results", mf).get("files", [])
    rdoc = f"results_{ver}_2026-12-21.md"
    mrow = next((r for r in rows if str(r.get("path", "")).endswith(rdoc)), None)
    at_close = hashlib.sha256(gzip.open(PW / ver / f"protocol/results_{ver}_at_close.md.gz").read()).hexdigest()
    n_same, diff = 0, []
    for r in rows:
        p = ROOT / r["path"] if str(r["path"]).startswith(("doc/", "python-backend/")) else PW / ver / r["path"]
        cur = sha(p) if p.exists() else None
        if cur == r.get("sha256"):
            n_same += 1
        else:
            diff.append({"path": r["path"], "manifest_sha16": (r.get("sha256") or "")[:16], "current_sha16": (cur or "missing")[:16]})
    return {"manifest": str(mp.relative_to(ROOT)), "manifest_sha256": sha(mp), "results_doc_row_sha16": (mrow or {}).get("sha256", "")[:16],
            "at_close_gz_expanded_sha256": at_close, "manifest_matches_at_close": bool(mrow) and mrow.get("sha256") == at_close,
            "current_results_doc_sha256": sha(PW / ver / rdoc), "n_rows": len(rows), "n_rows_same_now": n_same, "rows_differing_now": diff}


st_p = V16 / "protocol/start_state_pw_v16.json"
if not st_p.exists():
    code = {}
    pats = ["python-backend/plaza_backend/consensus*/**/*.py", "python-backend/plaza_backend/*.py", "python-backend/analysis/spatial_step2_*.py", "python-backend/tests/test_*.py"]
    for pat in pats:
        for p in sorted(glob.glob(str(ROOT / pat), recursive=True)):
            if "consensus_w16" in p or "pw_v16" in p or "pw_w16" in p or "__pycache__" in p:
                continue
            code[str(Path(p).relative_to(ROOT))] = sha(p)
    files = []
    for v in ("v15", "v14", "v13", "v12", "v11", "v10", "v9", "v8", "v7"):
        files += sorted(x for x in (PW / v).rglob("*") if x.is_file() and x.name != ".progress.lock")
    files += sorted(x for x in (PW / "v6").rglob("*") if x.is_file() and "/requests/" not in str(x))
    files += sorted(x for x in (PW / "v5/iprime3/evaluator_only").glob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/research/spatial_consensus/step2_v2/stage_b").rglob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/ideal_image").rglob("*") if x.is_file())
    inputs = {str(p.relative_to(ROOT)): sha(p) for p in files}
    doc_list = ["doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/decisions_and_open_questions.md", "doc/research/spatial_consensus/experiments.md",
                "doc/research/spatial_consensus/research_plan.md", "doc/research/spatial_consensus/step2_v2/README.md",
                "doc/research/spatial_consensus/step2_v1/comparison_plan_and_api_estimate.md", "doc/03_architecture.md", "AGENTS.md", "CLAUDE.md", "doc/thesis_draft/README.md",
                "doc/research/spatial_consensus/README_history_2026-12-21.md", "output/research/spatial_implicit_preference_review_2026-12-15.md"] + \
        sorted(str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "doc/thesis_draft/sc_*.md")))
    docs = {p: {"sha256": sha(ROOT / p), "lines": sum(1 for _ in open(ROOT / p, encoding="utf-8")), "modified_vs_HEAD": bool(run("git", "status", "--porcelain", "--", p).strip())}
            for p in doc_list if (ROOT / p).exists()}
    (V16 / "protocol/uncommitted_at_start.patch").write_text(run("git", "diff", "HEAD"), encoding="utf-8")
    led = ROOT / "python-backend/data/api_ledger.jsonl"
    m15 = manifest_vs_close("v15", "runs/pw-v15-20261221a/manifest.rerun2.json")
    m14 = manifest_vs_close("v14", "runs/pw-v14-20261221a/manifest.json")
    state = {"recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             "purpose": "pw-dev-v16 の開始時の状態。終了時に、v15 以前のコード・run・事前条件・結果・台帳と、開始時にあった未コミットの変更が変わっていないことを照合する",
             "git_head": run("git", "rev-parse", "HEAD").strip(), "git_status_porcelain": [ln for ln in run("git", "status", "--porcelain").split("\n") if ln],
             "commits": {"v13": "688ccb0", "v14": "ec6d799", "v15": "80dd595"},
             "uncommitted_note": "依頼文は v14・v15 を未コミットとしているが、開始時の HEAD は 80dd595（v15）で、v14 は ec6d799 でコミット済みだった（利用者のコミット）。"
                                 "開始時の未コミットの変更は git_status_porcelain のとおり（既存の削除 1 件と作業用の .progress.lock・空の fake_ledger.lock、v16 の作業フォルダ）。"
                                 "v16 は v15 以前のファイルを変えない。差分は uncommitted_at_start.patch（追跡済みファイル）と input_sha256",
             "first_write_note": "最初の書き込み（start_state_pw_v16.superseded_first_write.json）は、コミットの状態を依頼文のまま未コミットと書き、v14 manifest の相対パスを解決できず、"
                                 "コードの範囲が v15 の記録より狭かったので、実装の前に作り直した。最初の書き込みも残す",
             "v15_manifest_vs_results": m15, "v14_manifest_vs_results": m14,
             "v15_progress_note": "v15 の progress.json は終了時 manifest（manifest.rerun2.json）の作成後にも更新され、manifest の値と異なる（v15 結果書 §7.5）。v16 は manifest も progress.json も変えない",
             "docs_at_start": docs, "code_sha256": code, "input_sha256": inputs,
             "ledger": {"path": "python-backend/data/api_ledger.jsonl", "rows": sum(1 for _ in open(led, "rb")), "sha256": sha(led)},
             "env": {"python": run("/opt/miniconda3/envs/master-moc/bin/python", "--version").strip(), "PLAZA_API_DISABLED": "1 を全ての実行で設定する"},
             "request_copy": {"path": str(req.relative_to(ROOT)), "sha256": sha(req)}}
    st_p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print("start state written: code", len(code), "inputs", len(inputs), "docs", len(docs), "ledger", state["ledger"]["rows"], state["git_head"][:8])
    print("v15 manifest: rows", m15["n_rows"], "same now", m15["n_rows_same_now"], "results row matches at_close", m15["manifest_matches_at_close"], [d["path"].split("/")[-1] for d in m15["rows_differing_now"]])
    print("v14 manifest: rows", m14["n_rows"], "same now", m14["n_rows_same_now"], "results row matches at_close", m14["manifest_matches_at_close"], [d["path"].split("/")[-1] for d in m14["rows_differing_now"]][:5])
else:
    print("start state exists (kept)")
