"""pw-dev-v19 の開始時の状態を保存する（読み取りとハッシュだけ）。再実行しても、既にある記録は上書きしない。
v18 の protocol/v18_protocol.py を雛形にした。依頼の写しは request_pw_v19_2026-12-21.md（チャットの本文から保存済み）。
v18 以前のコード・run・事前条件・結果・台帳と、開始時の変更（メインチャットによる v18 終了後の訂正・圧縮保全表・事後集計）を、終了時に照合するための記録。
v18 の manifest との照合では、v18 終了時の文書の写し（v18/protocol/docs_at_close.json.gz）を使い、終了後の文書の訂正を破損と区別する。"""
import datetime
import glob
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("/Users/coro/project-master-root")
PW = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights"
V19 = PW / "v19"
(V19 / "protocol").mkdir(parents=True, exist_ok=True)
req = V19 / "protocol/request_pw_v19_2026-12-21.md"
assert req.exists(), "依頼の写しがない"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(*a):
    return subprocess.run(a, cwd=ROOT, capture_output=True, text=True).stdout


def v18_manifest_vs_now():
    """v18 の manifest の各行と現在のファイル。違う行は、終了時の文書の写しで当時のハッシュが説明できるか（終了後の訂正）を分ける。"""
    mp = PW / "v18/runs/pw-v18-20261221a/manifest.json"
    mf = json.load(open(mp, encoding="utf-8"))
    close = json.load(gzip.open(PW / "v18/protocol/docs_at_close.json.gz"))
    close_sha = {k: hashlib.sha256(v.encode("utf-8")).hexdigest() for k, v in close.items()}
    n_same, corrected, unexplained = 0, [], []
    for r in mf["files"]:
        p = ROOT / r["path"]
        cur = sha(p) if p.exists() else None
        if cur == r["sha256"]:
            n_same += 1
        elif r["path"] in close_sha and close_sha[r["path"]] == r["sha256"]:
            corrected.append({"path": r["path"], "manifest_sha16": r["sha256"][:16], "current_sha16": (cur or "missing")[:16], "explained_by": "docs_at_close（終了後の文書の訂正）"})
        else:
            unexplained.append({"path": r["path"], "manifest_sha16": r["sha256"][:16], "current_sha16": (cur or "missing")[:16]})
    return {"manifest": str(mp.relative_to(ROOT)), "manifest_sha256": sha(mp), "n_rows": len(mf["files"]), "n_rows_same_now": n_same,
            "rows_corrected_after_close": corrected, "rows_unexplained": unexplained,
            "docs_at_close": {"path": "doc/research/spatial_consensus/step2_v2/pref_weights/v18/protocol/docs_at_close.json.gz", "sha256": sha(PW / "v18/protocol/docs_at_close.json.gz"),
                              "n_docs": len(close), "docs_now_differ_from_close": sorted(k for k in close if (ROOT / k).exists() and sha(ROOT / k) != close_sha[k])}}


st_p = V19 / "protocol/start_state_pw_v19.json"
if not st_p.exists():
    code = {}
    pats = ["python-backend/plaza_backend/consensus*/**/*.py", "python-backend/plaza_backend/*.py", "python-backend/analysis/spatial_step2_*.py", "python-backend/tests/test_*.py"]
    for pat in pats:
        for p in sorted(glob.glob(str(ROOT / pat), recursive=True)):
            if "consensus_w19" in p or "pw_v19" in p or "pw_w19" in p or "__pycache__" in p:
                continue
            code[str(Path(p).relative_to(ROOT))] = sha(p)
    files = []
    for v in ("v18", "v17", "v16", "v15", "v14", "v13", "v12", "v11", "v10", "v9", "v8", "v7"):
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
    (V19 / "protocol/uncommitted_at_start.patch").write_text(run("git", "diff", "HEAD"), encoding="utf-8")
    led = ROOT / "python-backend/data/api_ledger.jsonl"
    rows = [json.loads(ln) for ln in open(led, encoding="utf-8") if ln.strip()]
    usd = round(sum(float(r.get("cost_usd") or 0) + float(r.get("cost_reserved_usd") or 0) for r in rows), 7)
    m18 = v18_manifest_vs_now()
    state = {"recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             "purpose": "pw-dev-v19 の開始時の状態。終了時に、v18 以前のコード・run・事前条件・結果・実応答・v18 終了後の圧縮保全表と事後集計と、台帳（v19 は新規の研究 API を実行しないので、行数・ハッシュとも開始時と同じ）を照合する",
             "git_head": run("git", "rev-parse", "HEAD").strip(), "git_status_porcelain": [ln for ln in run("git", "status", "--porcelain").split("\n") if ln],
             "commits": {"v14": "ec6d799", "v15": "80dd595", "v16": "716bc83", "v17": "e0faa65", "v18": run("git", "log", "-1", "--format=%h", "--", "doc/research/spatial_consensus/step2_v2/pref_weights/v18").strip()},
             "uncommitted_note": "開始時の HEAD は v18 の保存のコミット（commits.v18）。v18 の作業フォルダ・コード・メインチャットによる終了後の訂正（結果書 §6.3・#v18-review、supplement/evaluator_only/ の圧縮保全表と事後集計、protocol/docs_at_close.json.gz、研究計画 #pw-v19-proposal、論文管理 #submission-20261221）はコミット済みで、v19 では開始前からの変更として保持する。開始時の未コミットは git_status_porcelain のとおり（既存の削除 1 件、作業用の空の .lock、doc/kuisthesis/ と doc/thesis_submission/ は v19 の対象外で触らない）。v19 は v18 以前のファイルを変えない",
             "v18_supplement": {str(x.relative_to(ROOT)): sha(x) for x in sorted((PW / "v18/supplement").rglob("*")) if x.is_file()},
             "v18_manifest_vs_now": m18,
             "docs_at_start": docs, "code_sha256": code, "input_sha256": inputs,
             "ledger": {"path": "python-backend/data/api_ledger.jsonl", "rows": len(rows), "sha256": sha(led), "usd_cost_plus_reserved": usd,
                        "pw_i16_run_ids": sorted({r.get("run_id") for r in rows if str(r.get("run_id", "")).startswith("pw-i16-")})},
             "env": {"python": run("/opt/miniconda3/envs/master-moc/bin/python", "--version").strip(), "PLAZA_API_DISABLED": "1 を全ての実行で設定する（v19 は実送信をしない。PLAZA_STEP2_REAL_API は設定しない。v17 の承認は使用済み）"},
             "request_copy": {"path": str(req.relative_to(ROOT)), "sha256": sha(req)}}
    st_p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print("start state written: code", len(code), "inputs", len(inputs), "docs", len(docs), "ledger", state["ledger"]["rows"], usd, state["ledger"]["pw_i16_run_ids"], state["git_head"][:8])
    print("v18 manifest: rows", m18["n_rows"], "same now", m18["n_rows_same_now"], "corrected after close", [d["path"].split("/")[-1] for d in m18["rows_corrected_after_close"]],
          "unexplained", [d["path"].split("/")[-1] for d in m18["rows_unexplained"]], "docs differ from close", [x.split("/")[-1] for x in m18["docs_at_close"]["docs_now_differ_from_close"]])
else:
    print("start state exists (kept)")
