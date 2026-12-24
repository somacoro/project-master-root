"""pw-dev-v28: U10 の最終の走査、終了時の照合と最終の manifest。研究 API を使わない。v27 の作り方（spatial_step2_pw_v27_end.py）から写し、照合の相手を v27 以前にした。旧いコードはハッシュの一致で確かめ、使い回す旧版の単体テストだけを一緒に動かす。

  u10      … v28 の保存物（run・条件書・結果書。圧縮保存物は展開）・標準出力の記録・コード・単体テスト・追跡中の差分のうち今回足した行・編集した文書の走査。既知の登録は使わない
  endcheck … 旧コード・旧結果・条件・台帳・v28 の manifest の不変、リンク、単体テスト、U10 の最終走査、git の除外、5 MB
  manifest … 最終の manifest（最後に 1 回）
"""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19_end as E19  # noqa: E402  読むだけ（リンクの検査・テストの実行の部品）
import spatial_step2_pw_v28 as M  # noqa: E402
import spatial_step2_pw_v28_close as CL  # noqa: E402  終了時点の固定（PH28-9）
import spatial_step2_pw_v28_scan as SC28  # noqa: E402  U10 の走査を同じ範囲・判定で速くした別版（PH28-14）

sys.argv = _ARGV
from plaza_backend.consensus_w21 import boundary21 as B21  # noqa: E402

V = M.V
ROOT, RUN28, OUT28, PROT = M.ROOT, M.RUN28, M.OUT28, M.PROT
FILES_E = M.FILES + (__file__, CL.__file__, SC28.__file__)
IMPL_E = "python-backend/analysis/spatial_step2_pw_v28_end.py"
RESULTS_DOC = "doc/research/spatial_consensus/step2_v2/pref_weights/v28/results_v28_2026-12-23.md"
REF_ONLY = tuple(sorted({"/".join(k.split("/")[:2]) + "/" for k in V.load(PROT / "start_state_pw_v28.json")["reference_only_dirs"]["files_size_mtime"]}))
TEST_SUITES = ("w28", "w26", "w25", "w24", "w23", "w22")          # v28 と、送信・台帳・評価で使い回す旧版
TMPE = M.TMP / "end"


def v28_code_files():
    return sorted((HERE.parent / "plaza_backend" / "consensus_w28").glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v28*.py")) + sorted((HERE.parent / "tests").glob("test_spatial_step2_pw_w28*.py"))


START = {}


def start_docs():
    """開始時の文書の本文（評価側の保存先に置いた写し）。v27 の終了後の訂正と、今回の編集を分けるために使う。"""
    if not START:
        import gzip
        START.update(json.load(gzip.open(PROT / "evaluator_only/docs_at_start_pw_v28.json.gz")))
    return START


def edited_docs():
    """開始時の本文から変わった文書と、新しい結果書。"""
    out = sorted(p for p, t in start_docs().items() if (ROOT / p).exists() and (ROOT / p).read_text(encoding="utf-8") != t)
    return out + ([RESULTS_DOC] if (ROOT / RESULTS_DOC).exists() else [])


def added_lines(d):
    import difflib
    old = start_docs().get(d, "").splitlines()
    new = (ROOT / d).read_text(encoding="utf-8").splitlines()
    return "\n".join(x[2:] for x in difflib.ndiff(old, new) if x.startswith("+ ")) if d in start_docs() else "\n".join(new)


def docs_scan(mk_):
    """文書ごとに、今の本文の一致と、開始時の本文の一致を比べる。今回の編集で増えた一致だけを未知として数える。"""
    out = {}
    for d in edited_docs():
        now_, st = set(M.hit_indexes((ROOT / d).read_text(encoding="utf-8"), mk_)), set(M.hit_indexes(start_docs().get(d, ""), mk_))
        out[d] = {"existed_at_start": d in start_docs(), "n_hits_now": len(now_), "n_hits_at_start": len(st), "new_marker_indexes": sorted(now_ - st)}
    return out


def final_scan(tag):
    mk_ = M.markers()
    tmp = TMPE / f"scan_{tag}"
    if tmp.exists():
        import shutil
        shutil.rmtree(tmp)
    sc = SC28.scan_scopes28({"v28_out": {"root": OUT28}}, mk_, tmp, int(os.environ.get("PW28_PROCS") or 6))["scopes"]["v28_out"]          # 範囲・判定は boundary21.scan_scopes21 と同じ（PH28-14）
    code = [h for f in v28_code_files() for h in B21.scan_text21(f.read_text(encoding="utf-8"), mk_, M.rel_root(f))]
    added = "\n".join(added_lines(d) for d in edited_docs())
    dh = B21.scan_text21(added, mk_, "今回足した行（開始時の本文との差）")
    docs = docs_scan(mk_)
    logs = sorted((RUN28 / "logs").glob("*.log"))
    n_unknown = sc["n_hits"] + sc["n_compressed_hits"] + len(code) + len(dh) + sum(len(v["new_marker_indexes"]) for v in docs.values())
    return {"tag": tag, "n_markers": len(mk_), "known_registry": "なし（既知として除外する一致を登録していない）", "excluded_parts": list(M.PRIVATE_PARTS),
            "v28_out": {q: sc[q] for q in ("n_files_scanned", "n_hits", "n_compressed_members", "compressed_scanned", "n_compressed_hits")},
            "v28_out_hits": [{q: h.get(q) for q in ("path", "where", "marker_index")} for h in sc["hits"] + sc["compressed_hits"]][:20],
            "logs_in_scope": len(logs), "v28_code": {"n_files": len(v28_code_files()), "n_hits": len(code), "files": sorted({h["path"] for h in code})},
            "diff_added_lines": {"bytes": len(added), "n_hits": len(dh), "marker_indexes": [h["marker_index"] for h in dh]}, "docs": docs, "n_unknown": n_unknown, "ok": n_unknown == 0}


U10_COND = {
    "request": "■4・7・10（U10 の維持）",
    "purpose": "v28 の通常領域に、理想図・未発話の関係・真の許容条件につながる評価側の識別値・私的資料の文・班の資料の説明文がないことを、保存物・圧縮保存物・標準出力の記録・コード・単体テスト・追加した差分の行・編集した文書について確かめる",
    "markers": "M.markers()（v21 までの目印＋v22〜v28 の接頭辞＋v21〜v28 の評価側の資料の識別値＋1〜7 班の資料の説明文・見出し・各文）",
    "scope": {"v28_out": "v28 の保存先の全体（protocol・runs・結果書）。評価側の保存先と、本人役と評価側だけの保存先は除く。.gz・.xz・.tar.* は展開して走査", "code": "consensus_w28・分析スクリプト・単体テスト",
              "diff": "追跡中の差分のうち追加した行（doc/research・doc/thesis_draft・python-backend・CLAUDE.md）", "docs": "今回変えた文書と新しい結果書。コミット済みの本文に既にあった一致は別に数える"},
    "criteria": ["U1 v28 の保存先（圧縮保存物の中を含む）の一致が 0", "U2 v28 のコード・単体テストの一致が 0", "U3 追加した差分の行と、編集した文書で今回増えた一致が 0", "U4 既知として除外する登録を使っていない"],
}


def cmd_u10(a):
    M.conditions("V28-9_u10", U10_COND)
    s = final_scan("u10")
    crit = {U10_COND["criteria"][0]: s["v28_out"]["n_hits"] + s["v28_out"]["n_compressed_hits"] == 0, U10_COND["criteria"][1]: s["v28_code"]["n_hits"] == 0,
            U10_COND["criteria"][2]: s["diff_added_lines"]["n_hits"] == 0 and all(not v["new_marker_indexes"] for v in s["docs"].values()), U10_COND["criteria"][3]: True}
    rel, how = M.save_result("verification/u10_final.json", M.head("V28-9_verify", "u10_final_scan", FILES_E, criteria=crit, **s))
    M.progress_update("V28-9_verify", None, u10={"output": f"runs/{M.RUN_ID}/{rel}", "criteria": {"n": len(crit), "n_ok": sum(crit.values())}, "n_unknown": s["n_unknown"]})
    M.show(crit)
    print(json.dumps({k: s[k] for k in ("v28_out", "v28_out_hits", "v28_code", "diff_added_lines", "docs", "n_unknown")}, ensure_ascii=False)[:3000])


# ==================================================================================== 終了時の照合・manifest
def new_files():
    roots = [HERE.parent / "plaza_backend" / "consensus_w28", OUT28]
    fs = sorted([p for r_ in roots for p in r_.rglob("*") if p.is_file() and "__pycache__" not in p.parts] + [p for p in v28_code_files() if "consensus_w28" not in str(p)] + [p for p in HERE.glob("spatial_step2_pw_v28*.json")])
    return [p for p in fs if p.exists()]


def run_tests():
    """単体テストの各本を並列に実行する（本どうしは独立。結果は 1 本ずつ E19._run_tests と同じ形）。"""
    import re
    from concurrent.futures import ThreadPoolExecutor
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)

    def one(t):
        r = subprocess.run([sys.executable, "-m", "unittest", f"tests.test_spatial_step2_pw_{t}"], capture_output=True, text=True, cwd=HERE.parent, env=env)
        txt = r.stdout + r.stderr
        m = re.search(r"Ran (\d+) tests?", txt)
        return t, {"ran": int(m.group(1)) if m else None, "ok": r.returncode == 0 and "\nOK" in txt, "returncode": r.returncode, "tail": txt[-300:] if r.returncode else None}
    with ThreadPoolExecutor(6) as ex:
        return dict(ex.map(one, TEST_SUITES))


def cmd_endcheck(a):
    docs = edited_docs()
    M.progress_update("V28-8_docs", "done", outputs=[{"path": p_} for p_ in docs], running=None, error=None, resume={"position": "完了（文書の編集）。直す時は文書を編集し、endcheck と manifest をやり直す", "command": "（文書の編集）"}, changed_files=list(docs))
    with M.Unit("V28-9_verify", files=FILES_E, impl_files=(IMPL_E,), implemented="終了時の照合（開始時のコード・入力・台帳・v28 の manifest・リンク・単体テスト・U10 の最終走査・git の除外）") as u:
        t0 = time.time()
        ss = V.load(PROT / "start_state_pw_v28.json")
        sha = lambda rel_: V.file_sha(ROOT / rel_) if (ROOT / rel_).exists() else None  # noqa: E731
        code_changed = [p for p, h in ss["code_sha256"].items() if sha(p) != h]
        input_changed = [p for p, h in ss["input_sha256"].items() if sha(p) != h]
        docs_changed = sorted(p for p, h in ss["docs_at_start"].items() if sha(p) != (h.get("sha256") if isinstance(h, dict) else h))
        led = ROOT / ss["ledger"]["path"]
        led_now = {"rows": sum(1 for ln in open(led, encoding="utf-8") if ln.strip()), "sha256": V.file_sha(led)}
        lines = [ln for ln in led.read_bytes().splitlines(keepends=True) if ln.strip()]
        head_same = hashlib.sha256(b"".join(lines[:ss["ledger"]["rows"]])).hexdigest() == ss["ledger"]["sha256"]
        closed = V.load(CL.PATH)                                               # 台帳は、固定した終了時点までの範囲だけで確かめる。後の行は後続の版のもの（PH28-9）
        close_ok, close_more = CL.compare(closed)
        extra = [json.loads(x) for x in lines[ss["ledger"]["rows"]:closed["ledger"]["end_rows"]]]
        approved = {V.load(p)["run_id"] for p in sorted((PROT / "approvals").glob("approval_*.json"))} if (PROT / "approvals").exists() else set()
        led_now.update(start_rows_same=head_same, n_added=len(extra), added_run_ids=sorted({str(r.get("run_id")) for r in extra}), added_usd=round(sum(float(r.get("cost_usd") or 0) + float(r.get("cost_reserved_usd") or 0) for r in extra), 10))
        vprev = ss["v27_manifest_vs_now"]
        prev_same = V.file_sha(ROOT / vprev["manifest"]) == vprev["manifest_sha256"]
        derived_changed = [p for p, h in dict(ss.get("derived_files") or {}, **{"request_pw_v28_2026-12-23.md": ss["request_copy"]["sha256"]}).items() if V.file_sha(PROT / "evaluator_only" / p if p.startswith("docs_at_start") else PROT / p) != h]
        ref = ss["reference_only_dirs"]["files_size_mtime"]
        ref_now = {}
        for d_ in REF_ONLY:
            for p in (ROOT / d_).rglob("*") if (ROOT / d_).exists() else []:
                if p.is_file():
                    st = p.stat()
                    ref_now[str(p.relative_to(ROOT))] = [st.st_size, int(st.st_mtime)]
        ref_diff = {"n_start": len(ref), "n_now": len(ref_now), "n_added": len(set(ref_now) - set(ref)), "n_removed": len(set(ref) - set(ref_now)), "n_changed": sum(1 for k in ref if k in ref_now and list(ref[k]) != ref_now[k])}
        own_refs = [h for f in v28_code_files() for d_ in REF_ONLY if d_ in f.read_text(encoding="utf-8") and f.name not in ("spatial_step2_pw_v28_end.py",) and "v28_protocol" not in f.name for h in [f"{f.name}:{d_}"]]
        links = {d_: E19._links(d_) for d_ in docs}
        broken = {d_: v["broken"] for d_, v in links.items() if v.get("broken")}
        E19.TEST_SUITES = TEST_SUITES
        tests = run_tests()
        s = final_scan("endcheck")
        nf = new_files()
        rels = [str(p.relative_to(ROOT)) for p in nf]
        ign = subprocess.run(["git", "check-ignore", "--stdin"], input="\n".join(rels), capture_output=True, text=True, cwd=ROOT).stdout.split()
        big = [r_ for r_, p in zip(rels, nf) if p.stat().st_size > 5_000_000]
        big_raw = {str((OUT28 / r_).relative_to(ROOT)) for r_ in closed["raw_over_5MB"]}
        head_now = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
        crit = {f"開始時にあった v27 以前のコード（{len(ss['code_sha256'])} ファイル）が変わっていない": not code_changed,
                f"開始時にあった v27 以前の run・実応答・条件書・結果・凍結・事後変更記録（入力 {len(ss['input_sha256'])} ファイル）が変わっていない": not input_changed,
                "v27 の manifest が開始時と同じ。開始時に作った記録・依頼の写しが同じ": prev_same and not derived_changed,
                "実際の API 台帳の開始時までの行が変わっておらず、増えた行は、この依頼に基づく承認記録のある実行 ID だけ。追加額が 27 米ドル以内（本比較の終了時点で固定した範囲）": head_same and set(led_now["added_run_ids"]) <= approved and led_now["added_usd"] <= 27.0 and len(extra) <= 680 and close_ok["ledger_range_same"] and close_ok["no_v28_rows_after_close"],
                "実送信の原結果・実行版が、本比較の終了時点で固定した記録と同じ": close_ok["raw_same"] and close_ok["implementation_same"],
                "本比較の終了時点で HEAD が開始時と同じ（v28 はコミットしていない）": closed["git_head"]["close"] == ss["git_head"],
                "v28 のコードに、参照のみの置き場へ書き込む処理がない（パスの記述がない）": not own_refs,
                "編集した文書と結果書のリンク先が存在する": not broken,
                "リンク切れは、開始時の本文に既にあったものだけ（今回足したリンクに切れはない）": all(f"]({x})" in start_docs().get(d_, "") for d_, v in broken.items() for x in v),
                f"単体テスト（v28 と、使い回す旧版 {len(TEST_SUITES) - 1} 本）が全て通る": all(t["ok"] for t in tests.values()),
                "U10 の最終の走査: v28 の保存物・圧縮保存物・記録・コード・追加した差分の行・編集した文書に一致がない（既知の登録なし）": s["ok"],
                "v28 の新しいファイルが git の除外に掛からない": not ign,
                "v28 の新しいファイルに 5 MB を超えるものがない": not big,
                "5 MB を超えるファイルは、固定した実送信の原結果だけ（分析の出力・文書・コードにはない）": set(big) <= big_raw}
        res_ = M.head("V28-9_verify", "endcheck（終了時の照合）", FILES_E, results={
            "code_changed": code_changed, "input_changed": input_changed, "docs_changed_since_start": docs_changed, "edited_docs": docs, "ledger": dict(led_now, rows_start=ss["ledger"]["rows"], rows_close=closed["ledger"]["end_rows"], **close_more), "close_state": {"path": M.rel_root(CL.PATH), "checks": close_ok}, "prev_manifest_same": prev_same, "derived_changed": derived_changed,
            "git_head": {"start": ss["git_head"], "now": head_now}, "reference_only_dirs": dict(ref_diff, note="参照のみの置き場の大きさ・更新時刻の差。他のチャットの並行の編集を含みうる（v28 は読むだけ）。基準にはしない"), "reference_only_paths_in_v28_code": own_refs,
            "links": {d_: {"n_links": v.get("n_links"), "n_broken": len(v.get("broken") or [])} for d_, v in links.items()}, "broken_links": broken, "tests": tests, "u10_final": s,
            "git_ignored_new_files": ign, "large_files_over_5MB": big, "n_new_files": len(nf)}, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
            note="docs_changed_since_start は今回の編集とメインチャットの並行の編集を含みうる。最終の manifest は manifest コマンドで最後に作る")
        p_end = u.save("verification/endcheck_v28.json", res_)
        s2 = final_scan("after_endcheck")
        u.save("verification/u10_rescan_after_endcheck.json", {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（終了時の照合の記録を書いた後の再走査）", "saved_at": M.now(), "after": M.rel_root(p_end), "v28_out": s2["v28_out"], "n_unknown": s2["n_unknown"], "ok": s2["ok"]})
        crit["終了時の照合の記録を書いた後の再走査でも一致がない（結果を保存）"] = s2["ok"]
        u.criteria = crit
        u.findings = [f"コードの変更 {len(code_changed)}・入力の変更 {len(input_changed)}・台帳 {led_now['rows']} 行（開始時 {ss['ledger']['rows']}）・壊れたリンク {sum(len(v) for v in broken.values())}・"
                      f"テスト {sum(t['ran'] or 0 for t in tests.values())} 件（全て通過 {all(t['ok'] for t in tests.values())}）・U10 {s['ok']}・git の除外 {len(ign)}・5MB 超 {len(big)}"]
    M.show(crit)
    print(json.dumps({"code_changed": code_changed[:5], "input_changed": input_changed[:5], "derived_changed": derived_changed, "docs_changed": docs_changed, "edited_docs": docs, "broken": broken, "tests": {k: (v["ran"], v["ok"]) for k, v in tests.items()},
                      "ignored": ign, "big": big, "ledger": led_now, "ref_only": ref_diff, "own_refs": own_refs, "u10": {k: s[k] for k in ("v28_out", "v28_code", "diff_added_lines", "n_unknown")}, "docs_new_hits": {k: v["new_marker_indexes"] for k, v in s["docs"].items() if v["new_marker_indexes"]}},
                     ensure_ascii=False)[:3500])


def cmd_manifest(a):
    """最終の manifest（最後に 1 回）。進捗・再開の手引きを先に確定し、その後に manifest を書く。manifest 自身と、その後の U10 の再走査の記録は含めない。"""
    d = M.progress_load()
    not_done = [n for n in sorted(set(d["order"]) | set(d["units"])) if n != "V28-9_verify" and d["units"].get(n, {}).get("status") not in ("done", "stopped", "not_run")]          # stopped・not_run は、理由を進捗と結果書に書いて残す（完了に読み替えない）
    if not_done:
        raise SystemExit(f"未完了の作業単位がある: {not_done}")
    after_name = "verification/u10_after_manifest.json"
    M.progress_update("V28-9_verify", "done", manifest={"path": f"runs/{M.RUN_ID}/manifest.json（同じ内容なら上書きしない・違えば *.rerunN.json）", "written_after": [f"runs/{M.RUN_ID}/{after_name}"],
                                                        "rule": "manifest は進捗・再開の手引き・結果書の確定の後に作る。manifest 自身と、その後の U10 の再走査の記録は含めない"},
                      resume={"position": "完了（最後の書き込みは manifest と、その後の U10 の再走査の記録）。作り直す時は endcheck → manifest の順", "command": next(x[3] for x in M.UNITS if x[0] == "V28-9_verify")})
    M.write_resume()
    skip = lambda p: (p.name.startswith("manifest") and p.parent == RUN28) or p.name in (".progress.lock",) or p == RUN28 / after_name or p.name.endswith(".tmp")  # noqa: E731
    docs = [ROOT / p_ for p_ in edited_docs() if not str(ROOT / p_).startswith(str(OUT28))]
    files = sorted([p for p in new_files() if not skip(p)] + docs)
    man = {"run_id": M.RUN_ID, "created_at": M.now(), "n_files": len(files),
           "rule": "v28 で作った・変えたコード・条件・出力・文書（評価側の保存先と、本人役と評価側だけの保存先はパスとハッシュだけ）。manifest 自身と written_after は含めない。空の .progress.lock は除く。一時領域の保存物（偽通信の作業用の記録・展開した走査）は含めない（同じコマンドで作り直せる）",
           "written_after": [f"runs/{M.RUN_ID}/{after_name}"], "files": [{"path": str(p.relative_to(ROOT)), "sha256": V.file_sha(p), "bytes": p.stat().st_size} for p in files]}
    mrel, mhow = M.save_result("manifest.json", man)
    s = final_scan("after_manifest")
    q = RUN28 / after_name
    if q.exists():
        q = q.with_name(f"{q.stem}.rerun{len(list(q.parent.glob('u10_after_manifest*.json')))}{q.suffix}")
    V.jdump(q, {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（最終の manifest の後の再走査）", "saved_at": M.now(), "after": mrel, "v28_out": s["v28_out"], "n_unknown": s["n_unknown"], "ok": s["ok"]})
    print(mrel, mhow, len(files), "u10_after_manifest ok:", s["ok"], q.name)


COMMANDS = {"u10": cmd_u10, "endcheck": cmd_endcheck, "manifest": cmd_manifest}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args(argv)
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
