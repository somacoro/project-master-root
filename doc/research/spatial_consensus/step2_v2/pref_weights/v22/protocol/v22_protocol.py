"""pw-dev-v22 の開始時の状態を保存する（読み取りとハッシュだけ）。再実行しても、既にある記録は上書きしない。v21 の protocol/v21_protocol.py を雛形にした。

開始時の HEAD は v20 の保存のコミット（1e8ff49）で、v21 は未コミット。次の 3 つを分けて残す。
  1. v21 の終了時の保存版   … v21 の manifest.rerun1.json と v21/protocol/docs_at_close.json.gz（終了時の文書 9 件の本文）
  2. 終了後の訂正・査読対応 … docs_at_close と現在の本文の差（9 文書）と、終了後に増えたファイル（review_sensitivity_2026-12-22.md など）
  3. 開始前からの未コミット差分 … uncommitted_at_start.patch（追跡中のファイルの HEAD からの差分。v21 の編集と終了後の訂正の両方を含む）と、未追跡のファイルの一覧
- docs_at_start_pw_v22.json.gz: 開始時の文書の本文（今回編集しうるものと、v21 の結果書・査読後の事後分析）
- start_state_pw_v22.json: v21 以前のコード・入力（run・条件・結果・凍結）・文書のハッシュ、v21 の manifest との照合、台帳
"""
import datetime
import glob
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("/Users/coro/project-master-root")
PW = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights"
V22 = PW / "v22"
req = V22 / "protocol/request_pw_v22_2026-12-22.md"
assert req.exists(), "依頼の写しがない"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(*a):
    return subprocess.run(a, cwd=ROOT, capture_output=True, text=True).stdout


def v21_manifest_vs_now():
    """v21 の最終の manifest の各行と現在のファイル。違う行は、終了時の文書の写しで当時のハッシュが説明できるか（終了後の訂正）を分ける。"""
    mp = PW / "v21/runs/pw-v21-20261222a/manifest.rerun1.json"
    mf = json.load(open(mp, encoding="utf-8"))
    cp = PW / "v21/protocol/docs_at_close.json.gz"
    close = json.load(gzip.open(cp))
    close_sha = {k: hashlib.sha256(v.encode("utf-8")).hexdigest() for k, v in close.items()}
    n_same, corrected, unexplained = 0, [], []
    for r in mf["files"]:
        p = ROOT / r["path"]
        cur = sha(p) if p.exists() else None
        if cur == r["sha256"]:
            n_same += 1
        elif close_sha.get(r["path"]) == r["sha256"]:
            corrected.append({"path": r["path"], "manifest_sha16": r["sha256"][:16], "current_sha16": (cur or "missing")[:16], "explained_by": "docs_at_close（v21 終了後の訂正・査読対応）"})
        else:
            unexplained.append({"path": r["path"], "manifest_sha16": r["sha256"][:16], "current_sha16": (cur or "missing")[:16]})
    inm = {r["path"] for r in mf["files"]}
    return {"manifest": str(mp.relative_to(ROOT)), "manifest_sha256": sha(mp), "n_rows": len(mf["files"]), "n_rows_same_now": n_same, "rows_corrected_after_close": corrected, "rows_unexplained": unexplained,
            "docs_at_close": {"path": str(cp.relative_to(ROOT)), "sha256": sha(cp), "n_docs": len(close)}, "v21_files_not_in_manifest": sorted(str(p.relative_to(ROOT)) for p in (PW / "v21").rglob("*") if p.is_file() and str(p.relative_to(ROOT)) not in inm and not p.name.endswith(".lock"))}


st_p = V22 / "protocol/start_state_pw_v22.json"
if not st_p.exists():
    code = {}
    pats = ["python-backend/plaza_backend/consensus*/**/*.py", "python-backend/plaza_backend/*.py", "python-backend/analysis/spatial_step2_*.py", "python-backend/analysis/spatial_step2_*.json", "python-backend/tests/test_*.py"]
    for pat in pats:
        for p in sorted(glob.glob(str(ROOT / pat), recursive=True)):
            if "consensus_w22" in p or "pw_v22" in p or "pw_w22" in p or "__pycache__" in p:
                continue
            code[str(Path(p).relative_to(ROOT))] = sha(p)
    doc_list = ["doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/decisions_and_open_questions.md", "doc/research/spatial_consensus/experiments.md",
                "doc/research/spatial_consensus/research_plan.md", "doc/research/spatial_consensus/step2_v2/README.md",
                "doc/research/spatial_consensus/step2_v1/comparison_plan_and_api_estimate.md", "doc/03_architecture.md", "AGENTS.md", "CLAUDE.md", "doc/thesis_draft/README.md"] + \
        sorted(str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "doc/thesis_draft/sc_*.md")))
    extra_docs = ["doc/research/spatial_consensus/step2_v2/pref_weights/v21/results_v21_2026-12-22.md", "doc/research/spatial_consensus/step2_v2/pref_weights/review_sensitivity_2026-12-22.md"]
    files = [PW / "review_sensitivity_2026-12-22.md"]
    for v in ("v21", "v20", "v19", "v18", "v17", "v16", "v15", "v14", "v13", "v12", "v11", "v10", "v9", "v8", "v7"):
        files += sorted(x for x in (PW / v).rglob("*") if x.is_file() and not x.name.endswith(".lock"))
    files += sorted(x for x in (PW / "v6").rglob("*") if x.is_file() and "/requests/" not in str(x))
    files += sorted(x for x in (PW / "v5/iprime3/evaluator_only").glob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/research/spatial_consensus/step2_v2/stage_b").rglob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/ideal_image").rglob("*") if x.is_file())
    inputs = {str(p.relative_to(ROOT)): sha(p) for p in files}
    docs = {p: {"sha256": sha(ROOT / p), "lines": sum(1 for _ in open(ROOT / p, encoding="utf-8")), "modified_vs_HEAD": bool(run("git", "status", "--porcelain", "--", p).strip())} for p in doc_list if (ROOT / p).exists()}
    cp = V22 / "protocol/docs_at_start_pw_v22.json.gz"
    with gzip.GzipFile(cp, "wb", mtime=0) as f:
        f.write(json.dumps({p: (ROOT / p).read_text(encoding="utf-8") for p in doc_list + extra_docs if (ROOT / p).exists()}, ensure_ascii=False).encode("utf-8"))
    porcelain = [ln for ln in run("git", "-c", "core.quotepath=off", "status", "--porcelain", "--untracked-files=all").split("\n") if ln]
    ref_dirs = ("doc/thesis_submission", "doc/kuisthesis", "output/seminar_2026-12-22")
    patch = V22 / "protocol/uncommitted_at_start.patch"
    patch.write_text(run("git", "diff", "HEAD"), encoding="utf-8")
    ref_only = {}
    for d in ref_dirs:
        for x in sorted((ROOT / d).rglob("*")) if (ROOT / d).exists() else []:
            if x.is_file() and ".git/" not in str(x):
                ref_only[str(x.relative_to(ROOT))] = [x.stat().st_size, int(x.stat().st_mtime)]
    led = ROOT / "python-backend/data/api_ledger.jsonl"
    rows = [json.loads(ln) for ln in open(led, encoding="utf-8") if ln.strip()]
    usd = round(sum(float(r.get("cost_usd") or 0) + float(r.get("cost_reserved_usd") or 0) for r in rows), 7)
    m21 = v21_manifest_vs_now()
    state = {"recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             "purpose": "pw-dev-v22 の開始時の状態。終了時に、v21 以前のコード・run・事前条件・結果・実応答・終了後の訂正と、台帳（v22 は研究 API を実行しない）が変わっていないことを確かめる",
             "git_head": run("git", "rev-parse", "HEAD").strip(), "commits": {"v19": "b07d192", "v20": "1e8ff49", "v21": "未コミット"},
             "git_status_porcelain_untracked_all_excluding_reference_only": [ln for ln in porcelain if not any(d + "/" in ln for d in ref_dirs)],
             "uncommitted_note": "開始時の追跡中の変更は、v21 の文書の編集と v21 終了後の訂正・査読対応（8 文書）、開始前からあった一時ファイルの削除 1 件（output/seminar_2026-12-15/）。未追跡は v21 のコード・保存物・結果書、査読後の事後分析、参照のみの置き場、空のロックファイル",
             "three_versions": {"v21_close": "v21 の manifest.rerun1.json と docs_at_close.json.gz", "after_close": "docs_at_close と docs_at_start の差（9 文書）、review_sensitivity_2026-12-22.md", "uncommitted_before_v22": "uncommitted_at_start.patch と未追跡の一覧"},
             "reference_only_dirs": {"note": "参照のみ（作成・変更・削除・移動をしない）。他のチャットが並行して編集しうるので、大きさと更新時刻だけを残す（本文は読まない・写さない）", "n_files": len(ref_only), "files_size_mtime": ref_only},
             "v21_manifest_vs_now": m21, "docs_at_start": docs, "code_sha256": code, "input_sha256": inputs,
             "ledger": {"path": "python-backend/data/api_ledger.jsonl", "rows": len(rows), "sha256": sha(led), "usd_cost_plus_reserved": usd},
             "env": {"python": run("/opt/miniconda3/envs/master-moc/bin/python", "--version").strip(), "PLAZA_API_DISABLED": "1 を全ての実行で設定する（v22 は実送信をしない。PLAZA_STEP2_REAL_API は設定しない。v17 の承認は使用済みで再利用しない。今回の承認額は 0 米ドル）"},
             "request_copy": {"path": str(req.relative_to(ROOT)), "sha256": sha(req)}, "derived_files": {"uncommitted_at_start.patch": sha(patch), "docs_at_start_pw_v22.json.gz": sha(cp)}}
    st_p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print("start state written: code", len(code), "inputs", len(inputs), "docs", len(docs), "ref-only", len(ref_only), "ledger", len(rows), usd, state["git_head"][:8], "patch bytes", patch.stat().st_size)
    print("v21 manifest: rows", m21["n_rows"], "same", m21["n_rows_same_now"], "corrected", len(m21["rows_corrected_after_close"]), "unexplained", m21["rows_unexplained"])
else:
    print("start state exists (kept)")
