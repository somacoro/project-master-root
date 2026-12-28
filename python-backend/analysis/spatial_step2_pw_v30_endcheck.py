"""pw-dev-v30 の終了時の照合（無送信）。開始時のハッシュ・台帳・試験・情報境界・リンク・結果書の数値を確かめる。出力は上書きしない。"""
import hashlib, json, os, re, subprocess, sys, datetime
from collections import Counter
from pathlib import Path
os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
_A, sys.argv = sys.argv[:], sys.argv[:1]
import spatial_step2_pw_v29_lib as M  # noqa: E402
ROOT = HERE.parents[1]
SC, TD = ROOT / "doc/research/spatial_consensus", ROOT / "doc/thesis_draft"
V30 = SC / "step2_v2/pref_weights/v30"
RUN = V30 / "runs/pw-v30-20261224a"
RES = V30 / "results_v30_2026-12-24.md"
CANON = [SC / "README.md", SC / "research_plan.md", SC / "decisions_and_open_questions.md", SC / "experiments.md", TD / "README.md"]
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()  # noqa: E731
J = lambda p: json.load(open(p, encoding="utf-8"))  # noqa: E731


def links(f):
    bad, n = [], 0
    for a in re.findall(r"\]\(([^)\s]+)\)", f.read_text(encoding="utf-8")):
        if a.startswith("http") or (f in CANON and "v30" not in a):
            continue
        n += 1
        p, _, h = a.partition("#")
        q = (f.parent / p) if p else f
        if "endcheck_v30.json" not in a and (not q.exists() or (h and q.suffix == ".md" and f'id="{h}"' not in q.read_text(encoding="utf-8"))):
            bad.append(a)
    return n, bad


def main():
    st, ck, info = J(V30 / "protocol/start_state_pw_v30.json"), {}, {}
    ch = [p for k in ("code_sha256", "input_sha256") for p, h in st[k].items() if not (ROOT / p).exists() or sha(ROOT / p) != h]
    info["changed_since_start"], info["n_hashed"] = ch, len(st["code_sha256"]) + len(st["input_sha256"])
    ck["開始時のコード・v29 以前の保存物が不変"] = not ch
    docs = [p for p, v in st["docs_at_start"].items() if sha(ROOT / p) != v["sha256"]]
    info["docs_changed"] = docs
    ck["文書の変更は管理文書だけ"] = set(docs) <= {str(p.relative_to(ROOT)) for p in CANON}
    ref = st["reference_only_dirs"]["files_size_mtime"]
    mv = [p for p, (s, m) in ref.items() if not (ROOT / p).exists() or [(ROOT / p).stat().st_size, int((ROOT / p).stat().st_mtime)] != [s, m]]
    info["reference_only_changed"] = mv
    led = ROOT / st["ledger"]["path"]
    rows = sum(1 for x in open(led, encoding="utf-8") if x.strip())
    ck["API 台帳が不変（研究 API 0 回）"] = sha(led) == st["ledger"]["sha256"] and rows == st["ledger"]["rows"]
    ck["著者の方針書が不変"] = sha(ROOT / st["author_brief"]["path"]) == st["author_brief"]["sha256"]
    ck["コミットしていない"] = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() == st["git_head"]
    ck["事前条件・注釈が固定の時と同じ"] = all(sha(p) == (p.with_suffix(".sha256")).read_text().split()[0] for p in (V30 / "protocol/prereg_stage1_v30.json", V30 / "protocol/prereg_stage2_v30.json", RUN / "s1/annotation_v30.json"))
    t = subprocess.run([sys.executable, "-m", "unittest"] + [f"tests.test_spatial_step2_pw_{x}" for x in ("w30", "w29", "w29_recv", "w28", "w6", "w5", "w13")], capture_output=True, text=True, cwd=HERE.parent)
    info["tests"] = t.stderr.strip().splitlines()[-3:]
    ck["単体テスト"] = t.returncode == 0
    mk, hits = M.markers29(), {}
    fs = [p for p in V30.rglob("*") if p.is_file() and "evaluator_only" not in str(p) and p.suffix in (".json", ".md", ".txt", ".py")] + list(HERE.glob("spatial_step2_pw_v30_*.py")) + list((HERE.parent / "plaza_backend/consensus_w30").glob("*.py")) + [HERE.parent / "tests/test_spatial_step2_pw_w30.py"]
    for p in fs:
        h = M.M28.hit_indexes(p.read_text(encoding="utf-8"), mk)
        if h:
            hits[str(p.relative_to(ROOT))] = len(h)
    info["boundary_hits"], info["n_scanned"] = hits, len(fs)
    old = json.loads(__import__("gzip").open(V30 / "protocol/evaluator_only/docs_at_start_pw_v30.json.gz").read())
    grew = [str(p.relative_to(ROOT)) for p in CANON if set(M.M28.hit_indexes(p.read_text(encoding="utf-8"), mk)) - set(M.M28.hit_indexes(old[str(p.relative_to(ROOT))], mk))]
    ck["通常領域に本人役・評価側の情報との一致がない"] = not hits and not grew
    lk = {str(p.relative_to(ROOT)): links(p) for p in CANON + [RES]}
    info["links"] = lk
    ck["リンク"] = not any(b for _, b in lk.values())
    s, c = J(RUN / "s2/scan_v30.json"), J(RUN / "s2/c6_v30.json")
    str_ = {(r["dialogue"], r["proposal"], r["person"], r["preferred"]): r["structure"] for r in s["scan"]}
    ask = [r for r in c["c6"] if r["status"] == "要求中"]
    room = [r for r in ask if r["ceiling"] == "上げられる" and r["s_chosen"] < r["s_max"] - 1e-9]
    up = lambda r: r["all"]["rose"] or r["corner"]["rose"]  # noqa: E731
    v = {"C2": [sum(r[k]["changed"] for r in s["scan"]) for k in ("B_r", "B_0", "E_r")] + [len(s["scan"])], "C1": sum(r[f"alt_lam{x}"]["changed"] for r in s["rows"] for x in ("0.25", "0.0")), "ask": [len(ask), len(room), sum(r["all"]["rose"] for r in room), sum(up(r) for r in room)],
         "structure": sorted((k[0], k[1], n) for k, n in Counter((str_[r["dialogue"], r["proposal"], r["person"], r["item"]], up(r)) for r in room).items()), "C5": sum(r["changed"] for r in J(RUN / "s2/c5_v30.json")), "kept": [sum(r["kept"] for r in c["c2_breakdown"]), sum(r["dropped"] > 0 for r in c["c2_breakdown"])], "regression": all(r["same"] for r in J(RUN / "evaluator_only/check_v30.json")["regression"])}
    info["numbers"] = v
    ck["結果書の数値"] = v == {"C2": [7, 39, 52, 616], "C1": 0, "ask": [65, 42, 10, 24], "structure": [("S1", False, 4), ("S1", True, 24), ("S2", False, 14)], "C5": 4, "kept": [616, 30], "regression": True}
    d = RUN / "verification"
    d.mkdir(exist_ok=True)
    f, n = d / "endcheck_v30.json", 0
    while f.exists():
        n += 1
        f = d / f"endcheck_v30.rerun{n}.json"
    f.write_text(json.dumps({"at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "all_ok": all(ck.values()), "checks": ck, "info": info}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for k, x in ck.items():
        print("OK " if x else "NG ", k)
    print(f.name, json.dumps({k: info[k] for k in info if k != "links"}, ensure_ascii=False)[:2500], {k: b for k, (_, b) in lk.items() if b})


if __name__ == "__main__":
    main()
