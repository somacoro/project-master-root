"""pw-dev-v28 の開始時の状態を保存する（読み取りとハッシュだけ）。再実行しても、既にある記録は上書きしない。v27 の protocol/v27_protocol.py を雛形にした。

次の 4 つを分けて残す（開始時の HEAD は ef362a9。v27 は未コミット）。
  1. v27 の終了時の版   … v27 の manifest.json と、終了時の 7 文書の写し v27/protocol/evaluator_only/docs_at_close_v27.json.gz（照合だけに使う。書き戻さない）
  2. 終了後の訂正       … docs_at_close と現在の本文の差（管理文書・結果書・研究管理用原稿の 12/23 の訂正と、次回実施分の著者方針。原結果の破損ではない）
  3. 開始時の未コミット … uncommitted_at_start.txt
  4. 台帳の起点         … 行数・累計額・ハッシュ（実送信の承認記録の起点と照合する）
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
V28 = PW / "v28"
req = V28 / "protocol/request_pw_v28_2026-12-23.md"
assert req.exists(), "依頼の写しがない"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(*a):
    return subprocess.run(a, cwd=ROOT, capture_output=True).stdout.decode("utf-8", "replace")


def prev_manifest_vs_now():
    mp = PW / "v27/runs/pw-v27-20261223a/manifest.json"
    mf = json.load(open(mp, encoding="utf-8"))
    cp = PW / "v27/protocol/evaluator_only/docs_at_close_v27.json.gz"
    close = json.load(gzip.open(cp))
    close = close.get("docs", close) if isinstance(close, dict) else close
    text = lambda v: v if isinstance(v, str) else v.get("text", "")  # noqa: E731
    close_sha = {k: hashlib.sha256(text(v).encode("utf-8")).hexdigest() for k, v in close.items() if isinstance(v, (str, dict))}
    n_same, corrected, unexplained = 0, [], []
    for r in mf["files"]:
        p = ROOT / r["path"]
        cur = sha(p) if p.exists() else None
        if cur == r["sha256"]:
            n_same += 1
        elif close_sha.get(r["path"]) == r["sha256"]:
            corrected.append({"path": r["path"], "manifest_sha16": r["sha256"][:16], "current_sha16": (cur or "missing")[:16], "explained_by": "docs_at_close_v27（v27 終了後の再照合・訂正、著者方針の追記。12/23）"})
        else:
            unexplained.append({"path": r["path"], "manifest_sha16": r["sha256"][:16], "current_sha16": (cur or "missing")[:16]})
    inm = {r["path"] for r in mf["files"]}
    return {"manifest": str(mp.relative_to(ROOT)), "manifest_sha256": sha(mp), "n_rows": len(mf["files"]), "n_rows_same_now": n_same, "rows_corrected_after_close": corrected, "rows_unexplained": unexplained,
            "docs_at_close": {"path": str(cp.relative_to(ROOT)), "sha256": sha(cp), "n_docs": len(close_sha), "use": "照合だけ。書き戻さない"},
            "prev_files_not_in_manifest": sorted(str(p.relative_to(ROOT)) for p in (PW / "v27").rglob("*") if p.is_file() and str(p.relative_to(ROOT)) not in inm and not p.name.endswith(".lock"))}


st_p = V28 / "protocol/start_state_pw_v28.json"
if not st_p.exists():
    code = {}
    for pat in ["python-backend/plaza_backend/consensus*/**/*.py", "python-backend/plaza_backend/*.py", "python-backend/analysis/spatial_step2_*.py", "python-backend/analysis/spatial_step2_*.json", "python-backend/tests/test_*.py"]:
        for p in sorted(glob.glob(str(ROOT / pat), recursive=True)):
            if "consensus_w28" in p or "pw_v28" in p or "pw_w28" in p or "__pycache__" in p:
                continue
            code[str(Path(p).relative_to(ROOT))] = sha(p)
    doc_list = ["doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/decisions_and_open_questions.md", "doc/research/spatial_consensus/experiments.md",
                "doc/research/spatial_consensus/research_plan.md", "doc/research/spatial_consensus/step2_v2/README.md", "doc/research/spatial_consensus/step2_v1/comparison_plan_and_api_estimate.md", "doc/03_architecture.md",
                "AGENTS.md", "CLAUDE.md", "doc/thesis_draft/README.md"] + sorted(str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "doc/thesis_draft/sc_*.md")))
    extra_docs = ["doc/research/spatial_consensus/step2_v2/pref_weights/v27/results_v27_2026-12-23.md"]
    files = [PW / "review_sensitivity_2026-12-22.md", ROOT / "doc/research/spatial_consensus/notes/author_questions_2026-12-22.txt"]
    for v in ("v27", "v26", "v25", "v24", "v23", "v22", "v21", "v20", "v19", "v18", "v17", "v16", "v15", "v14", "v13", "v12", "v11", "v10", "v9", "v8", "v7"):
        files += sorted(x for x in (PW / v).rglob("*") if x.is_file() and not x.name.endswith(".lock"))
    files += sorted(x for x in (PW / "v6").rglob("*") if x.is_file() and "/requests/" not in str(x))
    files += sorted(x for x in (PW / "v5/iprime3/evaluator_only").glob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/research/spatial_consensus/step2_v2/stage_b").rglob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/ideal_image").rglob("*") if x.is_file())
    inputs = {str(p.relative_to(ROOT)): sha(p) for p in files if p.exists()}
    docs = {p: {"sha256": sha(ROOT / p), "lines": sum(1 for _ in open(ROOT / p, encoding="utf-8")), "modified_vs_HEAD": bool(run("git", "status", "--porcelain", "--", p).strip())} for p in doc_list if (ROOT / p).exists()}
    cp = V28 / "protocol/evaluator_only/docs_at_start_pw_v28.json.gz"           # 文書の写しは評価側の語を含みうるので評価側の保存先に置く
    with gzip.GzipFile(cp, "wb", mtime=0) as f:
        f.write(json.dumps({p: (ROOT / p).read_text(encoding="utf-8") for p in doc_list + extra_docs if (ROOT / p).exists()}, ensure_ascii=False).encode("utf-8"))
    ref_dirs = ("doc/thesis_submission", "doc/kuisthesis", "output/seminar_2026-12-22", "output/seminar_2026-12-22_system", "output/consensus_focus_20261222")
    porcelain = [ln for ln in run("git", "-c", "core.quotepath=off", "status", "--porcelain", "--untracked-files=all").split("\n") if ln]
    porcelain = [ln for ln in porcelain if not any(d + "/" in ln for d in ref_dirs) and "pref_weights/v28/" not in ln and "pw_v28" not in ln]
    unc = V28 / "protocol/uncommitted_at_start.txt"
    unc.write_text("\n".join(porcelain) + "\n\n# git diff HEAD --stat\n" + run("git", "-c", "core.quotepath=off", "diff", "HEAD", "--stat"), encoding="utf-8")
    ref_only = {}
    for d in ref_dirs:
        for x in sorted((ROOT / d).rglob("*")) if (ROOT / d).exists() else []:
            if x.is_file() and ".git/" not in str(x):
                ref_only[str(x.relative_to(ROOT))] = [x.stat().st_size, int(x.stat().st_mtime)]
    led = ROOT / "python-backend/data/api_ledger.jsonl"
    rows = [json.loads(ln) for ln in open(led, encoding="utf-8") if ln.strip()]
    usd = round(sum(float(r.get("cost_usd") or 0) + float(r.get("cost_reserved_usd") or 0) for r in rows), 7)
    mprev = prev_manifest_vs_now()
    state = {"recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             "purpose": "pw-dev-v28 の開始時の状態。終了時に、v27 以前のコード・run・事前条件・結果・実応答と、台帳の開始時までの行が変わっていないことを確かめる（v28 は承認した範囲だけ台帳に行を足す）",
             "git_head": run("git", "rev-parse", "HEAD").strip(), "commits": {"v20": "1e8ff49", "v21": "673761f", "v22": "d0acee8", "v23・v24": "4f9bbb3", "v25・v26": "ef362a9", "v27": "未コミット"},
             "uncommitted_at_start": {"path": "protocol/uncommitted_at_start.txt", "sha256": sha(unc), "note": "追跡中の変更は、v27 の終了時までの文書の更新、その後の訂正と著者方針の追記、以前からある一時ファイルの削除 1 件。未追跡は v27 の保存物・コード、空のロックファイル、参照のみの置き場など"},
             "three_versions": {"v27_close": "v27 の manifest.json と docs_at_close_v27.json.gz", "after_close": "docs_at_close と docs_at_start の差（12/23 の訂正）", "uncommitted_before_v28": "uncommitted_at_start.txt"},
             "reference_only_dirs": {"note": "参照のみ（作成・変更・削除・移動をしない）。他のチャットが並行して編集しうるので、大きさと更新時刻だけを残す（本文は読まない・写さない）", "n_files": len(ref_only), "files_size_mtime": ref_only},
             "v27_manifest_vs_now": mprev, "docs_at_start": docs, "code_sha256": code, "input_sha256": inputs,
             "ledger": {"path": "python-backend/data/api_ledger.jsonl", "rows": len(rows), "sha256": sha(led), "usd_cost_plus_reserved": usd},
             "env": {"python": run("/opt/miniconda3/envs/master-moc/bin/python", "--version").strip(), "PLAZA_API_DISABLED": "無送信の作業では 1 を設定する。実送信は、承認記録と開始条件がそろった実行の処理だけで行う。v25 までの承認は使用済みで再利用しない"},
             "request_copy": {"path": str(req.relative_to(ROOT)), "sha256": sha(req)}, "derived_files": {"docs_at_start_pw_v28.json.gz": sha(cp)}}
    st_p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print("start state written: code", len(code), "inputs", len(inputs), "docs", len(docs), "ref-only", len(ref_only), "ledger", len(rows), usd, state["git_head"][:8])
    print("v27 manifest: rows", mprev["n_rows"], "same", mprev["n_rows_same_now"], "corrected", len(mprev["rows_corrected_after_close"]), "unexplained", mprev["rows_unexplained"])
    print("not in manifest:", len(mprev["prev_files_not_in_manifest"]), mprev["prev_files_not_in_manifest"][:12])
else:
    print("start state exists (kept)")
