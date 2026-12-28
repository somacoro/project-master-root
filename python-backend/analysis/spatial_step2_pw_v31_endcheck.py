"""pw-dev-v31（準備の段階）の終了時の照合（無送信）。開始時のハッシュ・台帳・試験・情報境界・リンク・結果書の数値を確かめる。出力は上書きしない。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_endcheck.py
"""
import gzip
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
_A, sys.argv = sys.argv[:], sys.argv[:1]
import spatial_step2_pw_v31_ready as RD  # noqa: E402

sys.argv = _A
M, CT, RE = RD.M, RD.CT, RD.RE
ROOT, SC = M.ROOT, M.ROOT / "doc/research/spatial_consensus"
RES = M.OUT31 / "results_v31_2026-12-24.md"
CANON = [SC / "README.md", SC / "research_plan.md", SC / "decisions_and_open_questions.md", SC / "experiments.md"]
TESTS = RD.TESTS + tuple(f"tests.test_spatial_step2_pw_{x}" for x in ("w28", "w13", "w6", "w5"))


def links(f):
    bad, n = [], 0
    for a in re.findall(r"\]\(([^)\s]+)\)", f.read_text(encoding="utf-8")):
        if a.startswith("http") or (f in CANON and "v31" not in a):
            continue
        n += 1
        p, _, h = a.partition("#")
        q = (f.parent / p) if p else f
        if "endcheck_v31" not in a and (not q.exists() or (h and q.suffix == ".md" and f'id="{h}"' not in q.read_text(encoding="utf-8"))):
            bad.append(a)
    return n, bad


def main():
    st, ck, info = M.V.load(M.PROT / "start_state_pw_v31.json"), {}, {}
    hs = [(p, h) for k in ("code_sha256", "input_sha256") for p, h in st[k].items()]
    with ThreadPoolExecutor(8) as ex:
        ft = [ex.submit(RD.one_test, t) for t in TESTS]
        fs = ex.submit(RD.scan, "endcheck", 3)
        same = list(ex.map(lambda x: (ROOT / x[0]).exists() and CT.file_sha31(ROOT / x[0]) == x[1], hs))
        tests, sc = dict(f.result() for f in ft), fs.result()
    info["n_hashed"], info["changed_since_start"] = len(hs), [p for (p, _), ok in zip(hs, same) if not ok]
    ck["開始時のコード・v30 以前の保存物が不変"] = not info["changed_since_start"] and len(hs) == 665 + 7764
    info["docs_changed"] = docs = [p for p, v in st["docs_at_start"].items() if CT.file_sha31(ROOT / p) != v["sha256"]]
    ck["文書の変更は管理文書だけ"] = set(docs) <= {M.rel_root(p) for p in CANON}
    ref = st["reference_only_dirs"]["files_size_mtime"]
    info["reference_only_changed"] = [p for p, (s, m) in ref.items() if not (ROOT / p).exists() or [(ROOT / p).stat().st_size, int((ROOT / p).stat().st_mtime)] != [s, int(m)]]
    led = RD.SM.S17.prefix_state(RD.SM.REAL_LEDGER, 10 ** 9)
    ck["API 台帳が不変（研究 API 0 回・0 米ドル）"] = (led["rows"], led["sha256"]) == (st["ledger"]["rows"], st["ledger"]["sha256"])
    ck["著者の方針書が不変"] = CT.file_sha31(ROOT / st["author_brief"]["path"]) == st["author_brief"]["sha256"]
    ck["コミットしていない"] = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() == st["git_head"]
    ck["事前条件が固定の時と同じ"] = M.prereg_ok()
    ck["著者の承認の本文・承認記録・実行の保存先がない（送っていない）"] = not (ROOT / CT.APPROVAL_DOC31).exists() and not list(RE.AP_DIR.glob("approval_*.json")) and not any(RE.real_dir(n).exists() for n in RE.RUN_IDS)
    info["tests"] = {k: v["ran"] for k, v in tests.items()}
    ck["単体テスト"] = all(t["ok"] and t["ran"] for t in tests.values())
    old, mk = json.loads(gzip.open(M.PROT / "evaluator_only/docs_at_start_pw_v31.json.gz").read()), M.markers31()
    grew = [M.rel_root(p) for p in CANON if set(M.M28.hit_indexes(p.read_text(encoding="utf-8"), mk)) - set(M.M28.hit_indexes(old[M.rel_root(p)], mk))]
    info["u10"] = {**sc["v31_out"], "code": sc["code"]}
    ck["通常領域に本人役・評価側の情報との一致がない"] = sc["ok"] and not grew
    lk = {M.rel_root(p): links(p) for p in CANON + [RES]}
    info["links"] = {k: n for k, (n, _) in lk.items()}
    ck["リンク"] = not any(b for _, b in lk.values())
    r = M.V.load(M.latest(M.RUN31 / "v4/v4_ready.json"))
    cur = {n: RE.build(n).design["design_sha256"] for n in RE.RUN_IDS}
    ck["開始条件の一覧が合格のままで、設計・実装・台帳が今と同じ"] = r["all_ok"] and r["design_sha256"] == cur and r["code_sha"] == json.loads(json.dumps(RD.SM.code_sha())) and r["ledger"]["sha256"] == led["sha256"]
    t, e = RES.read_text(encoding="utf-8"), r["estimate"]
    want = [*RE.RUN_IDS.values(), f"{e['likely_total_usd']:.2f}", f"{e['total_usd']:.2f}", f"{e['unit_usd']['d5']:.2f}", *(f"{v:.2f}" for v in e["likely_unit_usd"].values()), f"{led['rows']:,}", *(v[:12] for v in cur.values()), led["sha256"][:12]]
    info["numbers_missing_in_results"] = [x for x in want if x not in t]
    ck["結果書の実行 ID・見込み・台帳・設計の値が、保存した記録と同じ"] = not info["numbers_missing_in_results"]
    f = M.save("verification/endcheck_v31.json", {"at": M.now(), "all_ok": all(ck.values()), "checks": ck, "info": info})
    for k, x in ck.items():
        print("OK " if x else "NG ", k)
    print(f.name, all(ck.values()), json.dumps(info, ensure_ascii=False)[:1800], {k: b for k, (_, b) in lk.items() if b}, {k: v["tail"] for k, v in tests.items() if not v["ok"]}, grew)


if __name__ == "__main__":
    main()
