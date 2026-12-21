"""pw-dev-v21 の開始時の状態を保存する（読み取りとハッシュだけ）。再実行しても、既にある記録は上書きしない。
v20 の protocol/v20_protocol.py を雛形にした。依頼の写しは request_pw_v21_2026-12-22.md（チャットの本文から保存済み）。

開始時の HEAD は v20 の保存のコミット（1e8ff49）。v20 の終了後のメインチャットによる訂正はこのコミットに含まれる
（終了時の版は v20/protocol/docs_at_close.json.gz、訂正後の版は HEAD）。追跡中の未コミットの変更は、開始時から既にあった削除 1 件だけ。
- uncommitted_at_start.patch: 追跡中のファイルの HEAD からの差分
- start_state_pw_v21.json: v20 以前のコード・入力（run・条件・結果・凍結）・文書のハッシュ、v20 の manifest との照合（終了時の文書の写しで終了後の訂正を説明）、台帳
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
V21 = PW / "v21"
req = V21 / "protocol/request_pw_v21_2026-12-22.md"
assert req.exists(), "依頼の写しがない"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(*a):
    return subprocess.run(a, cwd=ROOT, capture_output=True, text=True).stdout


def v20_manifest_vs_now():
    """v20 の manifest の各行と現在のファイル。違う行は、v20 終了時の文書の写しで当時のハッシュが説明できるか（終了後の訂正）を分ける。"""
    mp = PW / "v20/runs/pw-v20-20261222a/manifest.json"
    mf = json.load(open(mp, encoding="utf-8"))
    cp = PW / "v20/protocol/docs_at_close.json.gz"
    close = json.load(gzip.open(cp))
    close_sha = {k: hashlib.sha256(v.encode("utf-8")).hexdigest() for k, v in close.items()}
    n_same, corrected, unexplained = 0, [], []
    for r in mf["files"]:
        p = ROOT / r["path"]
        cur = sha(p) if p.exists() else None
        if cur == r["sha256"]:
            n_same += 1
        elif r["path"] in close_sha and close_sha[r["path"]] == r["sha256"]:
            corrected.append({"path": r["path"], "manifest_sha16": r["sha256"][:16], "current_sha16": (cur or "missing")[:16], "explained_by": "docs_at_close（v20 終了後の文書の訂正）"})
        else:
            unexplained.append({"path": r["path"], "manifest_sha16": r["sha256"][:16], "current_sha16": (cur or "missing")[:16]})
    return {"manifest": str(mp.relative_to(ROOT)), "manifest_sha256": sha(mp), "n_rows": len(mf["files"]), "n_rows_same_now": n_same,
            "rows_corrected_after_close": corrected, "rows_unexplained": unexplained,
            "docs_at_close": {"path": str(cp.relative_to(ROOT)), "sha256": sha(cp), "n_docs": len(close),
                              "docs_now_differ_from_close": sorted(k for k in close if (ROOT / k).exists() and sha(ROOT / k) != close_sha[k])}}


st_p = V21 / "protocol/start_state_pw_v21.json"
if not st_p.exists():
    code = {}
    pats = ["python-backend/plaza_backend/consensus*/**/*.py", "python-backend/plaza_backend/*.py", "python-backend/analysis/spatial_step2_*.py", "python-backend/tests/test_*.py"]
    for pat in pats:
        for p in sorted(glob.glob(str(ROOT / pat), recursive=True)):
            if "consensus_w21" in p or "pw_v21" in p or "pw_w21" in p or "__pycache__" in p:
                continue
            code[str(Path(p).relative_to(ROOT))] = sha(p)
    files = []
    for v in ("v20", "v19", "v18", "v17", "v16", "v15", "v14", "v13", "v12", "v11", "v10", "v9", "v8", "v7"):
        files += sorted(x for x in (PW / v).rglob("*") if x.is_file() and not x.name.endswith(".lock"))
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
    porcelain = [ln for ln in run("git", "status", "--porcelain", "--untracked-files=all").split("\n") if ln]
    patch = V21 / "protocol/uncommitted_at_start.patch"
    patch.write_text(run("git", "diff", "HEAD"), encoding="utf-8")
    # 参照のみの置き場（今回は変更しない）。終了時に、開始時からあったファイルが変わっていないかを確かめるために、パスとハッシュを残す
    ref_only = {}
    for d in ("doc/thesis_submission", "doc/kuisthesis", "output/seminar_2026-12-22"):
        for x in sorted((ROOT / d).rglob("*")) if (ROOT / d).exists() else []:
            if x.is_file() and ".git/" not in str(x):
                ref_only[str(x.relative_to(ROOT))] = [x.stat().st_size, int(x.stat().st_mtime)]
    led = ROOT / "python-backend/data/api_ledger.jsonl"
    rows = [json.loads(ln) for ln in open(led, encoding="utf-8") if ln.strip()]
    usd = round(sum(float(r.get("cost_usd") or 0) + float(r.get("cost_reserved_usd") or 0) for r in rows), 7)
    m20 = v20_manifest_vs_now()
    state = {"recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             "purpose": "pw-dev-v21 の開始時の状態。終了時に、v20 以前のコード・run・事前条件・結果・実応答・v20 終了後の訂正と、台帳（v21 は新規の研究 API を実行しないので、行数・ハッシュとも同じはず）が変わっていないことを確かめる",
             "git_head": run("git", "rev-parse", "HEAD").strip(),
             "git_status_porcelain_untracked_all_excluding_reference_only": [ln for ln in porcelain if not any(d in ln for d in ("doc/thesis_submission/", "doc/kuisthesis/", "output/seminar_2026-12-22/"))],
             "commits": {"v14": "ec6d799", "v15": "80dd595", "v16": "716bc83", "v17": "e0faa65", "v18": "7bb5586", "v19": "b07d192", "v20": "1e8ff49"},
             "uncommitted_note": "開始時の HEAD は v20 の保存のコミット（1e8ff49。v20 の終了後のメインチャットによる訂正を含む）。追跡中の未コミットの変更は、開始時から既にあった削除 1 件（output/seminar_2026-12-15/ の一時ファイル）だけ。"
                                 "未追跡は参照のみの置き場（doc/thesis_submission/・doc/kuisthesis/・output/seminar_2026-12-22/）と、空のロックファイル",
             "reference_only_dirs": {"note": "参照のみ（作成・変更・削除・移動をしない）。他のチャットが並行して編集しうるので、大きさと更新時刻だけを残す（本文は読まない・写さない）", "n_files": len(ref_only), "files_size_mtime": ref_only},
             "v20_manifest_vs_now": m20,
             "docs_at_start": docs, "code_sha256": code, "input_sha256": inputs,
             "ledger": {"path": "python-backend/data/api_ledger.jsonl", "rows": len(rows), "sha256": sha(led), "usd_cost_plus_reserved": usd},
             "env": {"python": run("/opt/miniconda3/envs/master-moc/bin/python", "--version").strip(), "PLAZA_API_DISABLED": "1 を全ての実行で設定する（v21 は実送信をしない。PLAZA_STEP2_REAL_API は設定しない。v17 の承認は使用済みで再利用しない。今回の承認額は 0 米ドル）"},
             "request_copy": {"path": str(req.relative_to(ROOT)), "sha256": sha(req)},
             "derived_files": {"uncommitted_at_start.patch": sha(patch)}}
    st_p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print("start state written: code", len(code), "inputs", len(inputs), "docs", len(docs), "ref-only", len(ref_only), "ledger", state["ledger"]["rows"], usd, state["git_head"][:8], "patch bytes", patch.stat().st_size)
    print("v20 manifest: rows", m20["n_rows"], "same now", m20["n_rows_same_now"], "corrected after close", [d["path"].split("/")[-1] for d in m20["rows_corrected_after_close"]],
          "unexplained", [d["path"] for d in m20["rows_unexplained"]], "docs differ from close", [x.split("/")[-1] for x in m20["docs_at_close"]["docs_now_differ_from_close"]])
else:
    print("start state exists (kept)")
