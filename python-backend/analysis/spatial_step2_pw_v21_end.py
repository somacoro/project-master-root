"""pw-dev-v21: U10 の最終の走査、実施判断の材料の整理（判定はしない）、終了時の照合と最終の manifest。研究 API を使わない。

  u10      … v21 の保存物（run・条件書・結果書。圧縮保存物は展開）・標準出力の記録・コード・単体テスト・追跡中の差分・編集した正本と研究管理用原稿の走査。既知の登録は使わない
             （評価側の保存先 evaluator_only と、本人役と評価側だけの保存先 persona_and_evaluator_only は範囲の外）
  judge    … 項目ごとに、実装・局所確認・実支援経路での確認・無送信の比較・実 LLM でしか分からないこと・判断待ちに分け、予備実験の前に要るものと本比較までに決めればよいものを分ける
  endcheck … 旧コード・旧結果・条件・台帳・v20 の manifest の不変、リンク、単体テスト、U10 の最終走査、git の除外、5 MB
  manifest … 最終の manifest（最後に 1 回）
"""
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
import spatial_step2_pw_v21 as M  # noqa: E402
import spatial_step2_pw_v21_bnd as BND  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w21 import boundary21 as B21  # noqa: E402

V = M.V
ROOT, RUN21, OUT21, PROT = M.ROOT, M.RUN21, M.OUT21, M.PROT
FILES_E = M.FILES + (__file__, BND.__file__)
IMPL_E = "python-backend/analysis/spatial_step2_pw_v21_end.py"
RESULTS_DOC = "doc/research/spatial_consensus/step2_v2/pref_weights/v21/results_v21_2026-12-22.md"
REF_ONLY = ("doc/thesis_submission/", "doc/kuisthesis/", "output/seminar_2026-12-22/")
TEST_SUITES = ("w21", "w20", "w19", "w18", "w16", "w15", "w14", "w13", "w13h2", "w12", "w11", "w10", "w10_move", "w10_surface")
TMPE = M.TMP / "end"


def v21_code_files():
    return sorted((HERE.parent / "plaza_backend" / "consensus_w21").glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v21*.py")) + sorted((HERE.parent / "tests").glob("test_spatial_step2_pw_w21*.py"))


def edited_docs():
    """追跡中で今回変わった文書（正本・研究管理用原稿）と、新しい結果書。参照のみの置き場は含めない。"""
    r = subprocess.run(["git", "-c", "core.quotepath=off", "diff", "--name-only", "HEAD", "--", "doc/research", "doc/thesis_draft", "CLAUDE.md"], capture_output=True, text=True, cwd=ROOT).stdout.split("\n")
    out = sorted(x for x in r if x.strip() and x.endswith(".md") and not x.startswith(REF_ONLY))
    return out + ([RESULTS_DOC] if (ROOT / RESULTS_DOC).exists() else [])


def docs_scan(mk_):
    """文書ごとに、今の本文の一致と、コミット済みの本文（HEAD）の一致を比べる。今回の編集で増えた一致だけを未知として数える（既にあった説明の語は別に数える）。"""
    out = {}
    for d in edited_docs():
        now_ = set(M.hit_indexes((ROOT / d).read_text(encoding="utf-8"), mk_))
        r = subprocess.run(["git", "show", f"HEAD:{d}"], capture_output=True, text=True, cwd=ROOT)
        head = set(M.hit_indexes(r.stdout, mk_)) if r.returncode == 0 else set()
        phrase = {mk_.index(M.PHRASE)} if M.PHRASE in mk_ else set()
        out[d] = {"in_head": r.returncode == 0, "n_hits_now": len(now_), "n_hits_at_head": len(head), "new_marker_indexes": sorted(now_ - head), "only_explanatory_phrase_now": bool(now_) and now_ <= phrase}
    return out


def final_scan(tag):
    mk_ = M.markers()
    tmp = TMPE / f"scan_{tag}"
    if tmp.exists():
        import shutil
        shutil.rmtree(tmp)
    sc = B21.scan_scopes21({"v21_out": {"root": OUT21}}, mk_, tmp)["scopes"]["v21_out"]
    code = [h for f in v21_code_files() for h in B21.scan_text21(f.read_text(encoding="utf-8"), mk_, M.rel_root(f))]
    diff = subprocess.run(["git", "diff", "HEAD", "--", "doc/research", "doc/thesis_draft", "python-backend", "CLAUDE.md"], capture_output=True, text=True, cwd=ROOT).stdout
    added = "\n".join(ln[1:] for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
    dh = B21.scan_text21(added, mk_, "git diff HEAD（追加した行）")
    docs = docs_scan(mk_)
    logs = sorted((RUN21 / "logs").glob("*.log"))
    n_unknown = sc["n_hits"] + sc["n_compressed_hits"] + len(code) + len(dh) + sum(len(v["new_marker_indexes"]) for v in docs.values())
    return {"tag": tag, "n_markers": len(mk_), "known_registry": "なし（既知として除外する一致を登録していない）", "excluded_parts": list(M.PRIVATE_PARTS),
            "v21_out": {q: sc[q] for q in ("n_files_scanned", "n_hits", "n_compressed_members", "compressed_scanned", "n_compressed_hits")},
            "v21_out_hits": [{q: h.get(q) for q in ("path", "where", "marker_index")} for h in sc["hits"] + sc["compressed_hits"]][:20],
            "logs_in_scope": len(logs), "v21_code": {"n_files": len(v21_code_files()), "n_hits": len(code), "files": sorted({h["path"] for h in code})},
            "diff_added_lines": {"bytes": len(added), "n_hits": len(dh), "marker_indexes": [h["marker_index"] for h in dh]}, "docs": docs, "n_unknown": n_unknown, "ok": n_unknown == 0}


U10_COND = {
    "request": "【9】（U10 の最終の走査）・【1】",
    "purpose": "v21 の通常領域に、理想図・未発話の関係・真の許容条件につながる評価側の識別値・私的資料の文・班の資料の説明文がないことを、保存物・圧縮保存物・標準出力の記録・コード・単体テスト・追加した差分の行・編集した文書について確かめる",
    "markers": "M.markers()（v20 までの目印＋v18〜v20 の評価側の模擬の識別値＋v21 の接頭辞と評価側の資料の識別値＋1〜7 班の資料の説明文・見出し・各文）",
    "scope": {"v21_out": "v21 の保存先の全体（protocol・runs・結果書）。評価側の保存先と、本人役と評価側だけの保存先は除く。.gz・.xz・.tar.* は展開して走査", "code": "consensus_w21・分析スクリプト・単体テスト",
              "diff": "追跡中の差分のうち追加した行（doc/research・doc/thesis_draft・python-backend・CLAUDE.md）", "docs": "今回変えた文書と新しい結果書。コミット済みの本文に既にあった一致は別に数える"},
    "criteria": ["U1 v21 の保存先（圧縮保存物の中を含む）の一致が 0", "U2 v21 のコード・単体テストの一致が 0", "U3 追加した差分の行と、編集した文書で今回増えた一致が 0", "U4 既知として除外する登録を使っていない"],
}


def cmd_u10(a):
    M.conditions("V21-10_u10", U10_COND)
    s = final_scan("u10")
    crit = {U10_COND["criteria"][0]: s["v21_out"]["n_hits"] + s["v21_out"]["n_compressed_hits"] == 0, U10_COND["criteria"][1]: s["v21_code"]["n_hits"] == 0,
            U10_COND["criteria"][2]: s["diff_added_lines"]["n_hits"] == 0 and all(not v["new_marker_indexes"] for v in s["docs"].values()), U10_COND["criteria"][3]: True}
    rel, how = M.save_result("verification/u10_final.json", M.head("V21-10_verify", "u10_final_scan", FILES_E, criteria=crit, **s))
    M.progress_update("V21-10_verify", None, u10={"output": f"runs/{M.RUN_ID}/{rel}", "criteria": {"n": len(crit), "n_ok": sum(crit.values())}, "n_unknown": s["n_unknown"]})
    M.show(crit)
    print(json.dumps({k: s[k] for k in ("v21_out", "v21_out_hits", "v21_code", "diff_added_lines", "docs", "n_unknown")}, ensure_ascii=False)[:3000])


# ==================================================================================== 実施判断の材料の整理（判定はしない）
CLASSES = {"implemented": "実装した", "local": "局所確認した（部品・対照）", "integrated": "実支援経路で確認した（模擬の応答）", "nosend": "無送信の比較・通算で確認した", "real_llm_only": "実 LLM でしか確認できない", "decision": "著者・指導教員の判断待ち"}
STAGE = {"pilot": "予備実験の前に要る", "main": "本比較までに決めればよい", "none": "実施の条件ではない（記録）"}


def judge_items():
    p = HERE / "spatial_step2_pw_v21_judge_items.json"
    return json.loads(p.read_text(encoding="utf-8"))


def cmd_judge(a):
    items = judge_items()
    M.conditions("V21-9_judge", {"request": "完了報告 1・7・8", "purpose": "実施判断の材料を項目ごとに整理する。正式採用・実行可能の判定はしない（著者・指導教員）", "classes": CLASSES, "stages": STAGE, "items": [x["item"] for x in items],
                                 "criteria": ["全ての項目に区分・根拠の作業単位・段階がある", "根拠の作業単位が全て done", "実 LLM でしか確認できないことと、判断待ちの項目を分けた", "予備実験の前に要る項目と、本比較までに決めればよい項目を分けた"]})
    d = M.progress_load()
    units = {n: (u_ or {}).get("status") for n, u_ in sorted(d["units"].items()) if n.startswith("V21-") and n not in ("V21-9_docs", "V21-10_verify")}
    rows = [dict(x, classes=[CLASSES[c] for c in x["class_keys"]], stage_label=STAGE[x["stage"]]) for x in items]
    crit = {"全ての項目に区分・根拠の作業単位・段階がある": all(r["class_keys"] and r["evidence"] and r["stage"] in STAGE for r in rows), "根拠の作業単位が全て done": all(v == "done" for v in units.values()),
            "実 LLM でしか確認できないことと、判断待ちの項目を分けた": any("real_llm_only" in r["class_keys"] for r in rows) and any("decision" in r["class_keys"] for r in rows),
            "予備実験の前に要る項目と、本比較までに決めればよい項目を分けた": any(r["stage"] == "pilot" for r in rows) and any(r["stage"] == "main" for r in rows)}
    rel, how = M.save_result("v9/v9_judge.json", M.head("V21-9_docs", "decision_material（判定はしない）", FILES_E, criteria=crit, rows=rows, units=units,
                                                       summary={"statement": "v21 は無送信の確認と実施判断の資料の作成まで。正式採用・実行可能の判定はしていない",
                                                                "blocking_pilot": [r["item"] for r in rows if r["stage"] == "pilot" and ("decision" in r["class_keys"] or r.get("open"))],
                                                                "deferrable_to_main": [r["item"] for r in rows if r["stage"] == "main" and ("decision" in r["class_keys"] or r.get("open"))]}))
    M.progress_update("V21-9_docs", None, judge={"output": f"runs/{M.RUN_ID}/{rel}", "criteria": {"n": len(crit), "n_ok": sum(crit.values())}, "n_items": len(rows)})
    M.show(crit)
    print(json.dumps({"n": len(rows), "units": units, "by_stage": {k: sum(1 for r in rows if r["stage"] == k) for k in STAGE}}, ensure_ascii=False))


# ==================================================================================== 終了時の照合・manifest
def new_files():
    roots = [HERE.parent / "plaza_backend" / "consensus_w21", OUT21]
    fs = sorted([p for r_ in roots for p in r_.rglob("*") if p.is_file() and "__pycache__" not in p.parts] + [p for p in v21_code_files() if "consensus_w21" not in str(p)] + [p for p in HERE.glob("spatial_step2_pw_v21*.json")])
    return [p for p in fs if p.exists()]


def cmd_endcheck(a):
    docs = edited_docs()
    M.progress_update("V21-9_docs", "done", outputs=[{"path": p_} for p_ in docs], running=None, error=None, resume={"position": "完了（文書の編集）。直す時は文書を編集し、endcheck と manifest をやり直す", "command": "（文書の編集）"}, changed_files=list(docs))
    with M.Unit("V21-10_verify", files=FILES_E, impl_files=(IMPL_E,), implemented="終了時の照合（開始時のコード・入力・台帳・v20 の manifest・リンク・単体テスト・U10 の最終走査・git の除外）") as u:
        t0 = time.time()
        ss = V.load(PROT / "start_state_pw_v21.json")
        sha = lambda rel_: V.file_sha(ROOT / rel_) if (ROOT / rel_).exists() else None  # noqa: E731
        code_changed = [p for p, h in ss["code_sha256"].items() if sha(p) != h]
        input_changed = [p for p, h in ss["input_sha256"].items() if sha(p) != h]
        docs_changed = sorted(p for p, h in ss["docs_at_start"].items() if sha(p) != (h.get("sha256") if isinstance(h, dict) else h))
        led = ROOT / ss["ledger"]["path"]
        led_now = {"rows": sum(1 for ln in open(led, encoding="utf-8") if ln.strip()), "sha256": V.file_sha(led)}
        v20m = ss["v20_manifest_vs_now"]
        v20_same = V.file_sha(ROOT / v20m["manifest"]) == v20m["manifest_sha256"]
        derived_changed = [p for p, h in (ss.get("derived_files") or {}).items() if (PROT / p).exists() and V.file_sha(PROT / p) != h]
        ref = ss["reference_only_dirs"]["files_size_mtime"]
        ref_now = {}
        for d_ in REF_ONLY:
            for p in (ROOT / d_).rglob("*") if (ROOT / d_).exists() else []:
                if p.is_file():
                    st = p.stat()
                    ref_now[str(p.relative_to(ROOT))] = [st.st_size, int(st.st_mtime)]
        ref_diff = {"n_start": len(ref), "n_now": len(ref_now), "n_added": len(set(ref_now) - set(ref)), "n_removed": len(set(ref) - set(ref_now)), "n_changed": sum(1 for k in ref if k in ref_now and list(ref[k]) != ref_now[k])}
        own_refs = [h for f in v21_code_files() for d_ in REF_ONLY if d_ in f.read_text(encoding="utf-8") and f.name not in ("spatial_step2_pw_v21_end.py",) and "v21_protocol" not in f.name for h in [f"{f.name}:{d_}"]]
        links = {d_: E19._links(d_) for d_ in docs}
        broken = {d_: v["broken"] for d_, v in links.items() if v.get("broken")}
        E19.TEST_SUITES = TEST_SUITES
        tests = E19._run_tests()
        s = final_scan("endcheck")
        nf = new_files()
        rels = [str(p.relative_to(ROOT)) for p in nf]
        ign = subprocess.run(["git", "check-ignore", "--stdin"], input="\n".join(rels), capture_output=True, text=True, cwd=ROOT).stdout.split()
        big = [r_ for r_, p in zip(rels, nf) if p.stat().st_size > 5_000_000]
        head_now = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
        crit = {f"開始時にあった v20 以前のコード（{len(ss['code_sha256'])} ファイル）が変わっていない": not code_changed,
                f"開始時にあった v20 以前の run・実応答・条件書・結果・凍結・事後変更記録（入力 {len(ss['input_sha256'])} ファイル）が変わっていない": not input_changed,
                "v20 の manifest が開始時と同じ。開始時に作った記録（未コミットの変更の写し）が同じ": v20_same and not derived_changed,
                "実際の API 台帳が開始時と同じ（行数・ハッシュ。v21 は研究 API を実行していない）": led_now["rows"] == ss["ledger"]["rows"] and led_now["sha256"] == ss["ledger"]["sha256"],
                "HEAD が開始時と同じ（v21 はコミットしていない）": head_now == ss["git_head"],
                "v21 のコードに、参照のみの置き場へ書き込む処理がない（パスの記述がない）": not own_refs,
                "編集した文書と結果書のリンク先が存在する": not broken,
                f"単体テスト（v21 と旧版 {len(TEST_SUITES) - 1} 本）が全て通る": all(t["ok"] for t in tests.values()),
                "U10 の最終の走査: v21 の保存物・圧縮保存物・記録・コード・追加した差分の行・編集した文書に一致がない（既知の登録なし）": s["ok"],
                "v21 の新しいファイルが git の除外に掛からない": not ign,
                "v21 の新しいファイルに 5 MB を超えるものがない": not big}
        res_ = M.head("V21-10_verify", "endcheck（終了時の照合）", FILES_E, results={
            "code_changed": code_changed, "input_changed": input_changed, "docs_changed_since_start": docs_changed, "edited_docs": docs, "ledger": dict(led_now, rows_start=ss["ledger"]["rows"]), "v20_manifest_same": v20_same, "derived_changed": derived_changed,
            "git_head": {"start": ss["git_head"], "now": head_now}, "reference_only_dirs": dict(ref_diff, note="参照のみの置き場の大きさ・更新時刻の差。他のチャットの並行の編集を含みうる（v21 は読むだけ）。基準にはしない"), "reference_only_paths_in_v21_code": own_refs,
            "links": {d_: {"n_links": v.get("n_links"), "n_broken": len(v.get("broken") or [])} for d_, v in links.items()}, "broken_links": broken, "tests": tests, "u10_final": s,
            "git_ignored_new_files": ign, "large_files_over_5MB": big, "n_new_files": len(nf)}, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
            note="docs_changed_since_start は今回の編集とメインチャットの並行の編集を含みうる。最終の manifest は manifest コマンドで最後に作る")
        p_end = u.save("verification/endcheck_v21.json", res_)
        s2 = final_scan("after_endcheck")
        u.save("verification/u10_rescan_after_endcheck.json", {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（終了時の照合の記録を書いた後の再走査）", "saved_at": M.now(), "after": M.rel_root(p_end), "v21_out": s2["v21_out"], "n_unknown": s2["n_unknown"], "ok": s2["ok"]})
        crit["終了時の照合の記録を書いた後の再走査でも一致がない（結果を保存）"] = s2["ok"]
        u.criteria = crit
        u.findings = [f"コードの変更 {len(code_changed)}・入力の変更 {len(input_changed)}・台帳 {led_now['rows']} 行（開始時 {ss['ledger']['rows']}）・壊れたリンク {sum(len(v) for v in broken.values())}・"
                      f"テスト {sum(t['ran'] or 0 for t in tests.values())} 件（全て通過 {all(t['ok'] for t in tests.values())}）・U10 {s['ok']}・git の除外 {len(ign)}・5MB 超 {len(big)}"]
    M.show(crit)
    print(json.dumps({"code_changed": code_changed[:5], "input_changed": input_changed[:5], "derived_changed": derived_changed, "docs_changed": docs_changed, "edited_docs": docs, "broken": broken, "tests": {k: (v["ran"], v["ok"]) for k, v in tests.items()},
                      "ignored": ign, "big": big, "ledger": led_now, "ref_only": ref_diff, "own_refs": own_refs, "u10": {k: s[k] for k in ("v21_out", "v21_code", "diff_added_lines", "n_unknown")}, "docs_new_hits": {k: v["new_marker_indexes"] for k, v in s["docs"].items() if v["new_marker_indexes"]}},
                     ensure_ascii=False)[:3500])


def cmd_manifest(a):
    """最終の manifest（最後に 1 回）。進捗・再開の手引きを先に確定し、その後に manifest を書く。manifest 自身と、その後の U10 の再走査の記録は含めない。"""
    d = M.progress_load()
    not_done = [n for n in sorted(set(d["order"]) | set(d["units"])) if n != "V21-10_verify" and d["units"].get(n, {}).get("status") != "done"]
    if not_done:
        raise SystemExit(f"未完了の作業単位がある: {not_done}")
    after_name = "verification/u10_after_manifest.json"
    M.progress_update("V21-10_verify", "done", manifest={"path": f"runs/{M.RUN_ID}/manifest.json（同じ内容なら上書きしない・違えば *.rerunN.json）", "written_after": [f"runs/{M.RUN_ID}/{after_name}"],
                                                        "rule": "manifest は進捗・再開の手引き・結果書の確定の後に作る。manifest 自身と、その後の U10 の再走査の記録は含めない"},
                      resume={"position": "完了（最後の書き込みは manifest と、その後の U10 の再走査の記録）。作り直す時は endcheck → manifest の順", "command": next(x[3] for x in M.UNITS if x[0] == "V21-10_verify")})
    M.write_resume()
    skip = lambda p: (p.name.startswith("manifest") and p.parent == RUN21) or p.name in (".progress.lock",) or p == RUN21 / after_name or p.name.endswith(".tmp")  # noqa: E731
    docs = [ROOT / p_ for p_ in edited_docs() if not str(ROOT / p_).startswith(str(OUT21))]
    files = sorted([p for p in new_files() if not skip(p)] + docs)
    man = {"run_id": M.RUN_ID, "created_at": M.now(), "n_files": len(files),
           "rule": "v21 で作った・変えたコード・条件・出力・文書（評価側の保存先と、本人役と評価側だけの保存先はパスとハッシュだけ）。manifest 自身と written_after は含めない。空の .progress.lock は除く。一時領域の保存物（偽通信の作業用の記録・展開した走査）は含めない（同じコマンドで作り直せる）",
           "written_after": [f"runs/{M.RUN_ID}/{after_name}"], "files": [{"path": str(p.relative_to(ROOT)), "sha256": V.file_sha(p), "bytes": p.stat().st_size} for p in files]}
    mrel, mhow = M.save_result("manifest.json", man)
    s = final_scan("after_manifest")
    q = RUN21 / after_name
    if q.exists():
        q = q.with_name(f"{q.stem}.rerun{len(list(q.parent.glob('u10_after_manifest*.json')))}{q.suffix}")
    V.jdump(q, {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（最終の manifest の後の再走査）", "saved_at": M.now(), "after": mrel, "v21_out": s["v21_out"], "n_unknown": s["n_unknown"], "ok": s["ok"]})
    print(mrel, mhow, len(files), "u10_after_manifest ok:", s["ok"], q.name)


COMMANDS = {"u10": cmd_u10, "judge": cmd_judge, "endcheck": cmd_endcheck, "manifest": cmd_manifest}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args(argv)
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
