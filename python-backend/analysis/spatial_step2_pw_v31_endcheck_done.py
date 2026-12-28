"""pw-dev-v31（2 対話の実施後）の終了時の照合（無送信）。準備段階の endcheck とは別物で、そちらの記録は残す。出力は上書きしない。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_endcheck_done.py
"""
import gzip
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

import spatial_step2_pw_v31_endcheck as E0

M, CT, RE, RD, ROOT, RES, CANON = E0.M, E0.CT, E0.RE, E0.RD, E0.ROOT, E0.RES, E0.CANON
RUNS = {"d5": "nd31-d5-20261224a", "d3": "nd31-d3-20261224a"}
DIA = {"d5": "N1x5_v31", "d3": "N1x3_v31"}


def main():
    st, ck, info = M.V.load(M.PROT / "start_state_pw_v31.json"), {}, {}
    hs = [(p, h) for k in ("code_sha256", "input_sha256") for p, h in st[k].items()]
    with ThreadPoolExecutor(8) as ex:
        ft = [ex.submit(RD.one_test, t) for t in E0.TESTS]
        fs = ex.submit(RD.scan, "endcheck", 3)
        same = list(ex.map(lambda x: (ROOT / x[0]).exists() and CT.file_sha31(ROOT / x[0]) == x[1], hs))
        tests, sc = dict(f.result() for f in ft), fs.result()
    info["changed_since_start"] = [p for (p, _), ok in zip(hs, same) if not ok]
    ck["開始時のコード・v30 以前の保存物 8,429 ファイルが不変"] = not info["changed_since_start"] and len(hs) == 665 + 7764
    info["docs_changed"] = [p for p, v in st["docs_at_start"].items() if CT.file_sha31(ROOT / p) != v["sha256"]]
    ck["文書の変更は管理文書だけ"] = set(info["docs_changed"]) <= {M.rel_root(p) for p in CANON}
    ref = st["reference_only_dirs"]["files_size_mtime"]
    info["reference_only_changed"] = [p for p, (s, m) in ref.items() if not (ROOT / p).exists() or [(ROOT / p).stat().st_size, int((ROOT / p).stat().st_mtime)] != [s, int(m)]]
    acc = {k: M.V.load(M.RUN31 / f"v5/account_{k}.json") for k in RUNS}
    led = RD.SM.S17.prefix_state(RD.SM.REAL_LEDGER, 10 ** 9)
    start = RD.SM.S17.prefix_state(RD.SM.REAL_LEDGER, st["ledger"]["rows"])
    usd = sum(a["unit_usd"] for a in acc.values())
    ck["台帳の開始時 9,296 行が不変で、増えたのは 2 実行の 56 行だけ"] = start["sha256"] == st["ledger"]["sha256"] and led["rows"] == st["ledger"]["rows"] + 56 and led["sha256"] == acc["d3"]["ledger_now"]["sha256"]
    ck["会計の照合が 2 対話とも合格し、上限（8.00 米ドル・112 試行・56 論理呼出し）の中"] = all(a["ok"] and a["n_sent"] == 28 and a["billing_unknown"] == 0 for a in acc.values()) and usd < 8.0
    info["usd"], info["ledger"] = {**{k: a["unit_usd"] for k, a in acc.items()}, "total": round(usd, 8)}, {"rows": led["rows"], "sha256": led["sha256"]}
    ck["移行の 7 条件が合格の記録がある"] = M.V.load(M.RUN31 / "v5/v5_d5.json")["all_ok"]
    ck["著者の方針書が不変"] = CT.file_sha31(ROOT / st["author_brief"]["path"]) == st["author_brief"]["sha256"]
    ck["コミットしていない"] = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() == st["git_head"]
    ck["事前条件が固定の時と同じ"] = M.prereg_ok()
    apdoc = (ROOT / CT.APPROVAL_DOC31)
    ap = {k: M.V.load(RE.AP_DIR / f"approval_{k}_{r}.json") for k, r in RUNS.items()}
    ck["著者の承認の本文と、その本文に基づく 2 件の承認記録だけがある"] = apdoc.exists() and all(r in apdoc.read_text(encoding="utf-8") for r in RUNS.values()) and len(list(RE.AP_DIR.glob("approval_*.json"))) == 2
    info["approval_doc_sha256"], info["approval_keys"] = CT.file_sha31(apdoc), {k: [x for x in a if "sha" in x][:8] for k, a in ap.items()}
    ck["実行の保存先は 2 件だけ"] = sorted(p.name for p in (M.OUT31 / "runs").glob("nd31-*")) == sorted(RUNS.values())
    ev = M.RUN31 / "evaluator_only/eval31"
    J, C = {}, {}
    for k, r in RUNS.items():
        J[k], C[k] = M.V.load(ev / r / f"judgment_{DIA[k]}.json"), M.V.load(ev / r / f"compare_{DIA[k]}.json")
    ck["意味の判断が 4 条件の計算より前に固定されている"] = all((ev / RUNS[k] / f"judgment_{DIA[k]}.json").stat().st_mtime < (ev / RUNS[k] / f"compare_{DIA[k]}.json").stat().st_mtime for k in RUNS)
    ck["4 条件の計算が、実対話の 12 選択を全て再現"] = all(C[k]["counts"]["n_selections"] == 6 and not C[k]["counts"]["not_reproduced"] for k in RUNS)
    info["tests"] = {k: v["ran"] for k, v in tests.items()}
    ck["単体テスト"] = all(t["ok"] and t["ran"] for t in tests.values())
    old, mk = json.loads(gzip.open(M.PROT / "evaluator_only/docs_at_start_pw_v31.json.gz").read()), M.markers31()
    grew = [M.rel_root(p) for p in CANON if set(M.M28.hit_indexes(p.read_text(encoding="utf-8"), mk)) - set(M.M28.hit_indexes(old[M.rel_root(p)], mk))]
    info["u10"] = {**sc["v31_out"], "code": sc["code"]}
    ck["通常領域に本人役・評価側の情報との一致がない"] = sc["ok"] and not grew
    lk = {M.rel_root(p): E0.links(p) for p in CANON + [RES]}
    lk = {k: (n, [x for x in b if "endcheck_done" not in x]) for k, (n, b) in lk.items()}                  # この照合の出力は、今まさに書くので除く
    ck["リンク"] = not any(b for _, b in lk.values())
    t = RES.read_text(encoding="utf-8")
    want = [f"{acc['d5']['unit_usd']:.4f}", f"{acc['d3']['unit_usd']:.4f}", f"{usd:.4f}", f"{led['rows']:,}", led["sha256"][:12], *RUNS.values()]
    info["numbers_missing_in_results"] = [x for x in want if x not in t]
    ck["結果書の費用・台帳・実行 ID が、保存した記録と同じ"] = not info["numbers_missing_in_results"]
    f = M.save("verification/endcheck_done_v31.json", {"at": M.now(), "all_ok": all(ck.values()), "checks": ck, "info": info})
    for k, x in ck.items():
        print("OK " if x else "NG ", k)
    print(f.name, all(ck.values()), json.dumps(info, ensure_ascii=False)[:1500], {k: b for k, (_, b) in lk.items() if b}, {k: v["tail"] for k, v in tests.items() if not v["ok"]}, grew)


if __name__ == "__main__":
    main()
