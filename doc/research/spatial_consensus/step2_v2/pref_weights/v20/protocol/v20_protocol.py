"""pw-dev-v20 の開始時の状態を保存する（読み取りとハッシュだけ）。再実行しても、既にある記録は上書きしない。
v19 の protocol/v19_protocol.py を雛形にした。依頼の写しは request_pw_v20_2026-12-22.md（チャットの本文から保存済み）。

v19 は開始時に未コミット（作業フォルダ・コード・正本 4 件と修論 5 件の編集、メインチャットによる終了後の訂正）。
終了時に v19 と v20 の差分を分離できるよう、次を保存する。
- uncommitted_at_start.patch: 追跡中のファイルの HEAD からの差分（v19 の編集と終了後の訂正を含む）
- docs_at_start.json.gz: 開始時に HEAD から変わっていた文書と v19 結果書の本文（パス → UTF-8 本文）
- start_state_pw_v20.json: 未追跡の v19 のファイルを含む全ファイルのハッシュ、v19 の manifest との照合（終了時の文書の写しで終了後の訂正を説明）、台帳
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
V20 = PW / "v20"
(V20 / "protocol").mkdir(parents=True, exist_ok=True)
req = V20 / "protocol/request_pw_v20_2026-12-22.md"
assert req.exists(), "依頼の写しがない"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(*a):
    return subprocess.run(a, cwd=ROOT, capture_output=True, text=True).stdout


def v19_manifest_vs_now():
    """v19 の manifest の各行と現在のファイル。違う行は、v19 終了時の文書の写しで当時のハッシュが説明できるか（終了後の訂正）を分ける。"""
    mp = PW / "v19/runs/pw-v19-20261221a/manifest.json"
    mf = json.load(open(mp, encoding="utf-8"))
    cp = PW / "v19/protocol/docs_at_close.json.gz"
    close = json.load(gzip.open(cp))
    close_sha = {k: hashlib.sha256(v.encode("utf-8")).hexdigest() for k, v in close.items()}
    n_same, corrected, unexplained = 0, [], []
    for r in mf["files"]:
        p = ROOT / r["path"]
        cur = sha(p) if p.exists() else None
        if cur == r["sha256"]:
            n_same += 1
        elif r["path"] in close_sha and close_sha[r["path"]] == r["sha256"]:
            corrected.append({"path": r["path"], "manifest_sha16": r["sha256"][:16], "current_sha16": (cur or "missing")[:16], "explained_by": "docs_at_close（v19 終了後の文書の訂正）"})
        else:
            unexplained.append({"path": r["path"], "manifest_sha16": r["sha256"][:16], "current_sha16": (cur or "missing")[:16]})
    return {"manifest": str(mp.relative_to(ROOT)), "manifest_sha256": sha(mp), "n_rows": len(mf["files"]), "n_rows_same_now": n_same,
            "rows_corrected_after_close": corrected, "rows_unexplained": unexplained,
            "docs_at_close": {"path": str(cp.relative_to(ROOT)), "sha256": sha(cp), "n_docs": len(close),
                              "docs_now_differ_from_close": sorted(k for k in close if (ROOT / k).exists() and sha(ROOT / k) != close_sha[k])}}


st_p = V20 / "protocol/start_state_pw_v20.json"
if not st_p.exists():
    code = {}
    pats = ["python-backend/plaza_backend/consensus*/**/*.py", "python-backend/plaza_backend/*.py", "python-backend/analysis/spatial_step2_*.py", "python-backend/tests/test_*.py"]
    for pat in pats:
        for p in sorted(glob.glob(str(ROOT / pat), recursive=True)):
            if "consensus_w20" in p or "pw_v20" in p or "pw_w20" in p or "__pycache__" in p:
                continue
            code[str(Path(p).relative_to(ROOT))] = sha(p)
    files = []
    for v in ("v19", "v18", "v17", "v16", "v15", "v14", "v13", "v12", "v11", "v10", "v9", "v8", "v7"):
        files += sorted(x for x in (PW / v).rglob("*") if x.is_file() and not x.name.endswith(".lock"))
    files += sorted(x for x in (PW / "v6").rglob("*") if x.is_file() and "/requests/" not in str(x))
    files += sorted(x for x in (PW / "v5/iprime3/evaluator_only").glob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/research/spatial_consensus/step2_v2/stage_b").rglob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/ideal_image").rglob("*") if x.is_file())
    inputs = {str(p.relative_to(ROOT)): sha(p) for p in files}
    doc_list = ["doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/decisions_and_open_questions.md", "doc/research/spatial_consensus/experiments.md",
                "doc/research/spatial_consensus/research_plan.md", "doc/research/spatial_consensus/step2_v2/README.md",
                "doc/research/spatial_consensus/step2_v1/comparison_plan_and_api_estimate.md", "doc/03_architecture.md", "AGENTS.md", "CLAUDE.md", "doc/thesis_draft/README.md",
                "doc/research/spatial_consensus/README_history_2026-12-21.md", "output/research/spatial_implicit_preference_review_2026-12-15.md",
                "doc/research/spatial_consensus/step2_v2/pref_weights/v19/results_v19_2026-12-21.md"] + \
        sorted(str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "doc/thesis_draft/sc_*.md")))
    docs = {p: {"sha256": sha(ROOT / p), "lines": sum(1 for _ in open(ROOT / p, encoding="utf-8")), "modified_vs_HEAD": bool(run("git", "status", "--porcelain", "--", p).strip())}
            for p in doc_list if (ROOT / p).exists()}
    porcelain = [ln for ln in run("git", "status", "--porcelain", "--untracked-files=all").split("\n") if ln]
    (V20 / "protocol/uncommitted_at_start.patch").write_text(run("git", "diff", "HEAD"), encoding="utf-8")
    # 開始時に HEAD から変わっていた文書と v19 結果書（未追跡）の本文。終了時に v20 の編集だけを取り出すために使う
    texts = {p: (ROOT / p).read_text(encoding="utf-8") for p, d in docs.items() if d["modified_vs_HEAD"]}
    with gzip.open(V20 / "protocol/docs_at_start.json.gz", "wt", encoding="utf-8") as f:
        json.dump(texts, f, ensure_ascii=False)
    untracked = [ln[3:] for ln in porcelain if ln.startswith("?? ")]
    untracked_v19 = {p: sha(ROOT / p) for p in untracked if ("pw_v19" in p or "pw_w19" in p or "consensus_w19" in p or "/v19/" in p) and not p.endswith(".lock") and (ROOT / p).is_file()}
    led = ROOT / "python-backend/data/api_ledger.jsonl"
    rows = [json.loads(ln) for ln in open(led, encoding="utf-8") if ln.strip()]
    usd = round(sum(float(r.get("cost_usd") or 0) + float(r.get("cost_reserved_usd") or 0) for r in rows), 7)
    m19 = v19_manifest_vs_now()
    state = {"recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             "purpose": "pw-dev-v20 の開始時の状態。終了時に、v19 以前のコード・run・事前条件・結果・実応答・v19 終了後の訂正と、台帳（v20 は新規の研究 API を実行しないので、行数・ハッシュとも開始時と同じ）を照合し、v19 と v20 の差分を分ける",
             "git_head": run("git", "rev-parse", "HEAD").strip(),
             "git_status_porcelain_untracked_all": porcelain,
             "commits": {"v14": "ec6d799", "v15": "80dd595", "v16": "716bc83", "v17": "e0faa65", "v18": "7bb5586", "v19": None},
             "uncommitted_note": "開始時の HEAD は v18 の保存のコミット。v19 は未コミット: 未追跡の v19 の作業フォルダ・consensus_w19・analysis/spatial_step2_pw_v19*.py・tests/test_spatial_step2_pw_w19.py（untracked_v19 にハッシュ）と、正本 4 件・修論 5 件の編集（uncommitted_at_start.patch・docs_at_start.json.gz）。この編集には v19 の作業とメインチャットによる v19 終了後の訂正（v19 結果書 §6.10 など、v19/protocol/docs_at_close.json.gz で区別）が入っている。ほかに既存の削除 1 件（output/seminar_2026-12-15/ の一時ファイル）、作業用の空の .lock、doc/kuisthesis/ と doc/thesis_submission/（参照のみ）。v20 はこれらを変えない",
             "untracked_v19": untracked_v19,
             "v19_manifest_vs_now": m19,
             "docs_at_start": docs, "code_sha256": code, "input_sha256": inputs,
             "ledger": {"path": "python-backend/data/api_ledger.jsonl", "rows": len(rows), "sha256": sha(led), "usd_cost_plus_reserved": usd},
             "env": {"python": run("/opt/miniconda3/envs/master-moc/bin/python", "--version").strip(), "PLAZA_API_DISABLED": "1 を全ての実行で設定する（v20 は実送信をしない。PLAZA_STEP2_REAL_API は設定しない。v17 の承認は使用済み）"},
             "request_copy": {"path": str(req.relative_to(ROOT)), "sha256": sha(req)},
             "derived_files": {"uncommitted_at_start.patch": sha(V20 / "protocol/uncommitted_at_start.patch"), "docs_at_start.json.gz": sha(V20 / "protocol/docs_at_start.json.gz")}}
    st_p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print("start state written: code", len(code), "inputs", len(inputs), "docs", len(docs), "untracked v19", len(untracked_v19), "ledger", state["ledger"]["rows"], usd, state["git_head"][:8])
    print("v19 manifest: rows", m19["n_rows"], "same now", m19["n_rows_same_now"], "corrected after close", [d["path"].split("/")[-1] for d in m19["rows_corrected_after_close"]],
          "unexplained", [d["path"] for d in m19["rows_unexplained"]], "docs differ from close", [x.split("/")[-1] for x in m19["docs_at_close"]["docs_now_differ_from_close"]])
    print("modified docs saved:", sorted(texts))
else:
    print("start state exists (kept)")
