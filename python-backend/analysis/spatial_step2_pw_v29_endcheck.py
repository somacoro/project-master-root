"""pw-dev-v29 の終了時の照合（送信しない）。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_endcheck.py [記録名]
v28 の固定範囲・原結果、台帳の後発行、実装の版、単体テスト、保存物の走査、正本のリンクと情報境界を確かめ、verification/endcheck_v29.json に残す（上書きしない）。
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import spatial_step2_pw_v29_lib as M  # noqa: E402
import spatial_step2_pw_v29_ready as RD  # noqa: E402
import spatial_step2_pw_v29_sim as SM  # noqa: E402

V, ROOT = RD.V, HERE.parent.parent
RUNS = {"nd29-d5-20261224a": 0.7505795, "nd29-d3-20261224a": 0.74134225}
SC, TD = ROOT / "doc/research/spatial_consensus", ROOT / "doc/thesis_draft"
CANON = [SC / "README.md", SC / "research_plan.md", SC / "decisions_and_open_questions.md", SC / "experiments.md", TD / "README.md", TD / "sc_ch4_method_boundary.md", TD / "sc_ch5_evaluation_method.md", TD / "sc_ch6_discussion.md"]


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=True).stdout


def links(f):
    """v29 を指すリンクと、v29 の文書の全てのリンク。先のファイルと見出しの印があるか。"""
    t, bad, n = f.read_text(encoding="utf-8"), [], 0
    for a in re.findall(r"\]\(([^)\s]+)\)", t):
        if a.startswith("http") or (f in CANON and "v29" not in a):
            continue
        n += 1
        p, _, h = a.partition("#")
        q = (f.parent / p) if p else f
        if not q.exists() or (h and q.suffix == ".md" and f'id="{h}"' not in q.read_text(encoding="utf-8")):
            bad.append(a)
    return n, bad


def main(name):
    ck, info = {}, {}
    with ThreadPoolExecutor(4) as ex:
        ft, fs = [ex.submit(RD.one_test, t) for t in RD.TESTS], ex.submit(RD.scan, "final")
        fv = ex.submit(lambda: subprocess.run([sys.executable, str(HERE / "spatial_step2_pw_v28_close.py"), "verify"], capture_output=True, text=True, cwd=HERE.parent, stdin=subprocess.DEVNULL))
        tests, sc, vv = dict(f.result() for f in ft), fs.result(), fv.result()
    vj = json.loads(vv.stdout[vv.stdout.index("{"):]) if "{" in vv.stdout else {}
    ck["E1 v28 の終了照合（固定した台帳の範囲・原結果・実行版）"] = vv.returncode == 0 and vj.get("ok") is True
    info["v28_close"] = vj
    st = [x for x in git("status", "--porcelain", "-z").split("\0") if x and not x.startswith("??")]
    info["tracked_changes"] = st
    allowed = {str(p.relative_to(ROOT)) for p in CANON}
    ck["E2 追跡中のファイルの変更は研究管理文書と研究用原稿だけ（開始時からある削除 1 件を除く）"] = all(x[3:] in allowed for x in st if not (x.startswith(" D") and "~$" in x))
    v6 = "doc/research/spatial_consensus/step2_v2/pref_weights/v28/runs/pw-v28-20261223a/v6/v6_main.json"
    info["v28_v6_main_sha256"] = hashlib.sha256((ROOT / v6).read_bytes()).hexdigest()
    ck["E3 v28 の本比較の結果（v6_main.json）がコミット済みの内容と同じ"] = info["v28_v6_main_sha256"] == hashlib.sha256(subprocess.run(["git", "-C", str(ROOT), "show", "HEAD:" + v6], capture_output=True, check=True).stdout).hexdigest()
    s0, rows, now = V.load(SM.START)["ledger"], SM.rows(SM.REAL_LEDGER), SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9)
    pre, add = SM.S17.prefix_state(SM.REAL_LEDGER, s0["rows"]), rows[s0["rows"]:]
    cnt = {r: sum(x.get("run_id") == r for x in add) for r in RUNS}
    info["ledger"] = {"start": {k: s0[k] for k in ("rows", "sha256")}, "now": {k: now[k] for k in ("rows", "usd", "sha256")}, "added": cnt}
    ck["E4 台帳: 開始時の 9,240 行は不変、増えた 56 行は全て v29 の 2 対話"] = pre["sha256"] == s0["sha256"] and len(add) == 56 and cnt == {r: 28 for r in RUNS}
    ac = {u: V.load(M.RUN29 / f"v5/account_{u}.json") for u in ("d5", "d3")}
    ck["E5 会計の照合が 2 対話とも合格し、費用が一致"] = all(a["ok"] for a in ac.values()) and all(abs(ac[u]["unit_usd"] - RUNS[r]) < 1e-9 for u, r in (("d5", "nd29-d5-20261224a"), ("d3", "nd29-d3-20261224a")))
    ig = V.load(M.latest(M.RUN29 / "v4/v4_integ.json"))
    ck["E6 支援・対話の実装が、送信前の確認の時と同じ"] = ig["code_sha"] == json.loads(json.dumps(SM.code_sha()))
    ck["E7 単体テスト"] = all(t["ok"] and t["ran"] for t in tests.values())
    info["tests"] = {k: v["ran"] for k, v in tests.items()}
    ck["E8 v29 の保存物と実装の走査で、本人役・評価側の情報との一致 0"] = sc["ok"]
    info["scan"] = sc
    ck["E9 事前条件が固定の時と同じ"] = M.prereg_ok()
    docs = CANON + sorted(M.OUT29.glob("*.md"))
    bl, bd, mk = {}, [], M.markers29()
    for f in docs:
        n, bad = links(f)
        bl[str(f.relative_to(ROOT))] = {"n": n, "bad": bad}
        old = subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:{f.relative_to(ROOT)}"], capture_output=True, text=True).stdout if f in CANON else ""
        now_, was = (set(M.M28.hit_indexes(x, mk)) for x in (f.read_text(encoding="utf-8"), old))
        if was:
            info.setdefault("boundary_before", {})[f.name] = len(was)
        if now_ - was:
            bd.append(f"{f.name}: {len(now_ - was)} 種")
    info["links"], info["boundary"] = bl, bd
    ck["E10 v29 の文書と、正本から v29 へのリンクが切れていない"] = not any(v["bad"] for v in bl.values())
    ck["E11 文書に、今回の変更で増えた、本人役・評価側の情報との一致がない"] = not bd
    ck["E12 著者の方針書が残っている"] = (SC / "notes/v29_author_brief_2026-12-24.md").exists()
    big = [(str(p.relative_to(M.OUT29)), p.stat().st_size) for p in M.OUT29.rglob("*") if p.is_file() and p.stat().st_size > 5_000_000]
    fs_ = [p for p in M.OUT29.rglob("*") if p.is_file()]
    info["size"] = {"n_files": len(fs_), "bytes": sum(p.stat().st_size for p in fs_), "over_5MB": big}
    out = {"at": M.now(), "all_ok": all(ck.values()), "checks": ck, "info": info}
    p = M.save(f"verification/{name}.json", out)
    for k, v in ck.items():
        print("OK " if v else "NG ", k)
    print(p.name, out["all_ok"], json.dumps({k: info[k] for k in ("ledger", "tests", "boundary", "boundary_before", "size")}, ensure_ascii=False)[:3500], sc["v29_out"], sc["hits"], sc["code"])


if __name__ == "__main__":
    main(*(_A[1:2] or ["endcheck_v29"]))
