"""pw-dev-v31 の開始時の状態を保存する（読み取りとハッシュだけ）。再実行しても、既にある記録は上書きしない。v30 の protocol/v30_protocol.py を雛形にした。
v29・v30 は未コミット（v28 までは 84f523d）。v30 以前のコード・run・条件・結果・台帳の開始時までの行を、終了時に照合する。著者の方針書（notes/v29_author_brief_2026-12-24.md）は未コミットの文書なので、ハッシュを残し、変更しない。"""
import datetime
import glob
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("/Users/coro/project-master-root")
PW = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights"
V31 = PW / "v31"
req = V31 / "protocol/request_pw_v31_2026-12-24.md"
BRIEF = "doc/research/spatial_consensus/notes/v29_author_brief_2026-12-24.md"
assert req.exists(), "依頼の写しがない"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(*a):
    return subprocess.run(a, cwd=ROOT, capture_output=True).stdout.decode("utf-8", "replace")


st_p = V31 / "protocol/start_state_pw_v31.json"
if not st_p.exists():
    code = {}
    for pat in ["python-backend/plaza_backend/consensus*/**/*.py", "python-backend/plaza_backend/*.py", "python-backend/analysis/spatial_step2_*.py", "python-backend/analysis/spatial_step2_*.json", "python-backend/tests/test_*.py"]:
        for p in sorted(glob.glob(str(ROOT / pat), recursive=True)):
            if "consensus_w31" in p or "pw_v31" in p or "pw_w31" in p or "__pycache__" in p:
                continue
            code[str(Path(p).relative_to(ROOT))] = sha(p)
    doc_list = ["doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/decisions_and_open_questions.md", "doc/research/spatial_consensus/experiments.md",
                "doc/research/spatial_consensus/research_plan.md", "doc/research/spatial_consensus/step2_v2/README.md", "doc/research/spatial_consensus/step2_v1/comparison_plan_and_api_estimate.md", "doc/03_architecture.md",
                "AGENTS.md", "CLAUDE.md", "doc/thesis_draft/README.md"] + sorted(str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "doc/thesis_draft/sc_*.md")))
    files = [PW / "review_sensitivity_2026-12-22.md", ROOT / "doc/research/spatial_consensus/notes/author_questions_2026-12-22.txt", ROOT / BRIEF]
    for v in range(30, 6, -1):
        files += sorted(x for x in (PW / f"v{v}").rglob("*") if x.is_file() and not x.name.endswith(".lock"))
    files += sorted(x for x in (PW / "v6").rglob("*") if x.is_file() and "/requests/" not in str(x))
    files += sorted(x for x in (PW / "v5/iprime3/evaluator_only").glob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/research/spatial_consensus/step2_v2/stage_b").rglob("*") if x.is_file())
    files += sorted(x for x in (ROOT / "doc/ideal_image").rglob("*") if x.is_file())
    inputs = {str(p.relative_to(ROOT)): sha(p) for p in files if p.exists()}
    docs = {p: {"sha256": sha(ROOT / p), "lines": sum(1 for _ in open(ROOT / p, encoding="utf-8")), "modified_vs_HEAD": bool(run("git", "status", "--porcelain", "--", p).strip())} for p in doc_list if (ROOT / p).exists()}
    cp = V31 / "protocol/evaluator_only/docs_at_start_pw_v31.json.gz"           # 文書の写しは評価側の語を含みうるので評価側の保存先に置く
    with gzip.GzipFile(cp, "wb", mtime=0) as f:
        f.write(json.dumps({p: (ROOT / p).read_text(encoding="utf-8") for p in doc_list if (ROOT / p).exists()}, ensure_ascii=False).encode("utf-8"))
    ref_dirs = ("doc/thesis_submission", "doc/kuisthesis", "output/seminar_2026-12-22", "output/seminar_2026-12-22_system", "output/consensus_focus_20261222")
    porcelain = [ln for ln in run("git", "-c", "core.quotepath=off", "status", "--porcelain", "--untracked-files=all").split("\n") if ln]
    porcelain = [ln for ln in porcelain if not any(d + "/" in ln for d in ref_dirs) and "pref_weights/v31/" not in ln and "pw_v31" not in ln and "pw_w31" not in ln and "consensus_w31" not in ln]
    unc = V31 / "protocol/uncommitted_at_start.txt"
    unc.write_text("\n".join(porcelain) + "\n\n# git diff HEAD --stat\n" + run("git", "-c", "core.quotepath=off", "diff", "HEAD", "--stat"), encoding="utf-8")
    ref_only = {}
    for d in ref_dirs:
        for x in sorted((ROOT / d).rglob("*")) if (ROOT / d).exists() else []:
            if x.is_file() and ".git/" not in str(x):
                ref_only[str(x.relative_to(ROOT))] = [x.stat().st_size, int(x.stat().st_mtime)]
    led = ROOT / "python-backend/data/api_ledger.jsonl"
    rows = [json.loads(ln) for ln in open(led, encoding="utf-8") if ln.strip()]
    usd = round(sum(float(r.get("cost_usd") or 0) + float(r.get("cost_reserved_usd") or 0) for r in rows), 7)
    close = [PW / "v29/runs/pw-v29-20261224a/verification/endcheck_v29.rerun3.json", PW / "v30/runs/pw-v30-20261224a/verification/endcheck_v30.json"]
    state = {"recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
             "purpose": "pw-dev-v31 の開始時の状態。終了時に、v30 以前のコード・run・事前条件・結果・実応答と、台帳の開始時までの行が変わっていないことを確かめる",
             "git_head": run("git", "rev-parse", "HEAD").strip(), "commits": {"v29・v30": "未コミット", "v28": "84f523d", "v25・v26": "ef362a9", "v23・v24": "4f9bbb3"},
             "uncommitted_at_start": {"path": "protocol/uncommitted_at_start.txt", "sha256": sha(unc)}, "author_brief": {"path": BRIEF, "sha256": sha(ROOT / BRIEF), "note": "未コミットの著者文書。変更・削除・上書きをしない"},
             "reference_only_dirs": {"note": "参照のみ。大きさと更新時刻だけを残す", "n_files": len(ref_only), "files_size_mtime": ref_only},
             "previous_endchecks": {str(c.relative_to(ROOT)): sha(c) for c in close}, "docs_at_start": docs, "code_sha256": code, "input_sha256": inputs,
             "ledger": {"path": "python-backend/data/api_ledger.jsonl", "rows": len(rows), "sha256": sha(led), "usd_cost_plus_reserved": usd},
             "env": {"python": run("/opt/miniconda3/envs/master-moc/bin/python", "--version").strip()},
             "request_copy": {"path": str(req.relative_to(ROOT)), "sha256": sha(req)}, "derived_files": {"docs_at_start_pw_v31.json.gz": sha(cp)}}
    st_p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print("start state written: code", len(code), "inputs", len(inputs), "docs", len(docs), "ref-only", len(ref_only), "ledger", len(rows), usd, state["git_head"][:8])
else:
    print("start state exists (kept)")
