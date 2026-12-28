"""pw-dev-v29 の実送信の前の確認（送信しない・認証情報を読まない）。1 つでも満たさなければ all_ok にならず、承認記録を作れない。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_ready.py integ     … 偽通信の統合確認の判定（一時の保存先の結果を読む）→ v4/v4_integ.json
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_ready.py scan <名>  … U10 の走査 → verification/u10_<名>.json
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_ready.py ready     … 開始条件の一覧 → v4/v4_ready.json
"""
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import spatial_step2_pw_v28_scan as SC28  # noqa: E402  読むだけ
import spatial_step2_pw_v29_integ as IG  # noqa: E402
import spatial_step2_pw_v29_lib as M  # noqa: E402
import spatial_step2_pw_v29_real as RE  # noqa: E402
import spatial_step2_pw_v29_sim as SM  # noqa: E402

sys.argv = _A
V, CT, SD = M.V, SM.CT, SM.SD
TMPI = IG.TMPI
# 見込みに使う実績: 入力はバイト数に対する実際の入力トークンの比の最大（v28 の ready と同じ）。出力は、本人役は v28 の実績、I′ は medium の実績がないので、承認の上限 8,000 の 6 割を置く
OBS = {"P": {"in_per_byte": 0.42, "out": 200}, "I": {"in_per_byte": 0.27, "out": 4800}}
TESTS = ("tests.test_spatial_step2_pw_w29", "tests.test_spatial_step2_pw_w29_recv", "tests.test_spatial_step2_pw_w28", "tests.test_spatial_step2_pw_w26", "tests.test_spatial_step2_pw_w25", "tests.test_spatial_step2_pw_w24")


def code_files():
    return sorted((HERE.parent / "plaza_backend/consensus_w29").glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v29_*.py")) + sorted((HERE.parent / "tests").glob("test_spatial_step2_pw_w29*.py"))


def scan(tag, procs=4):
    mk = M.markers29()
    tmp = M.TMP / f"scan_{tag}"
    shutil.rmtree(tmp, ignore_errors=True)
    s = SC28.scan_scopes28({"v29_out": {"root": M.OUT29}}, mk, tmp, procs)["scopes"]["v29_out"]
    code = [h for f in code_files() for h in SC28.B21.scan_text21(f.read_text(encoding="utf-8"), mk, M.rel_root(f))]
    out = {"tag": tag, "at": M.now(), "n_markers": len(mk), "excluded_parts": list(M.PRIVATE_PARTS), "v29_out": {q: s[q] for q in ("n_files_scanned", "n_hits", "n_compressed_members", "compressed_scanned", "n_compressed_hits")}, "hits": [{q: h.get(q) for q in ("path", "where", "marker_index")} for h in s["hits"] + s["compressed_hits"]][:20],
           "code": {"n_files": len(code_files()), "n_hits": len(code), "files": sorted({h["path"] for h in code})}}
    out["ok"] = s["n_hits"] + s["n_compressed_hits"] + len(code) == 0
    return out


def one_test(t):
    r = subprocess.run([sys.executable, "-m", "unittest", t], capture_output=True, text=True, cwd=HERE.parent, env=dict(os.environ, PLAZA_API_DISABLED="1"), stdin=subprocess.DEVNULL)
    x = r.stdout + r.stderr
    n = [ln for ln in x.splitlines() if ln.startswith("Ran ")]
    return t, {"ran": int(n[-1].split()[1]) if n else None, "ok": r.returncode == 0 and "\nOK" in x, "tail": x[-300:] if r.returncode else None}


def judge_integ():
    """統合確認の判定。どの項目も、今の実装（code_sha）で動かした結果でなければ不合格。"""
    R = {n: V.load(TMPI / f"{n}.json") for n in ("T", "F", "D", "S", "Z", "H", "A", "R") if (TMPI / f"{n}.json").exists()}
    now_sha, ck, info = json.loads(json.dumps(SM.code_sha())), {}, {}
    ck["I0 全項目が今の実装の結果"] = len(R) == 8 and all(r["code_sha"] == now_sha for r in R.values())
    t = (R.get("T") or {}).get("log") or {}
    end = lambda n: [x["reason"] for x in (t.get(n) or {}).get("dialogues", {}).values()]  # noqa: E731
    stop = lambda n, h: (t.get(n) or {}).get("halted") == h  # noqa: E731
    ck["I1 6 回の提案の後に最後の反応を取って終わる・呼び出しは本人役 14・I′ 14・FH 0"] = end("T1_max6") == ["max_proposals_after_final_reaction"] and t["T1_max6"]["calls"] == {"P": 14, "I": 14, "FH": 0}
    ck["I2 形式不正は 1 回だけ再試行して続き、2 回続けば技術的に未完了"] = end("T2_p_invalid_once") == ["all_explicit_accept"] and end("T3_p_invalid_twice") == ["technical_failure"] and end("T4_i_empty_twice") == ["technical_failure"] and t["T3_p_invalid_twice"]["n_http"] == 2
    ck["I3 課金不明・429 は留保し、再送しない"] = end("T5_unknown_once") == ["billing_unknown"] and end("T6_429") == ["billing_unknown"]
    ck["I4 費用の上限・別の実行の行・承認なし・設定の違い・回数の違い・旧い承認・別の版で止まる"] = stop("T7_unit_cap", "budget_cap_reached") and stop("T8_foreign_row", "ledger_mismatch") and all(stop(n, "approval_stop") and t[n]["nothing_written"] and t[n]["n_http"] == 0 for n in t if n.split("_")[0] in ("T9", "T10", "T11", "T12", "T13", "T17", "T18"))
    ck["I5 本人役の順位の文が公開の場面・相手の発話に出ると、支援側・相手の本文を送る前に止まる"] = stop("T14_priority_in_public", "boundary_stop") and stop("T15_priority_said_by_other", "boundary_stop") and t["T14_priority_in_public"]["calls"]["I"] == 0
    ck["I6 内部例外で止まり、再起動しても送信が増えない"] = stop("T16_internal", "internal_exception") and all((v.get("again") or {}).get("new_http", 0) == 0 and v.get("sent_twice") in (0, None) and v.get("ledger_matches_closed") in (True, None) for k, v in t.items() if k.startswith("T"))
    g = t.get("global_room") or {}
    ck["I7 通算の上限（8 米ドル・112 試行）で止まる"] = bool(g.get("ok_small") and g.get("stops_at_cap") and g.get("stops_at_attempts"))
    f = (R.get("F") or {}).get("log") or {}
    ck["I8 実の命令の流れ（design・approve・run、開始条件・移行の記録・台帳の変化の拒否、再起動で送信 0）"] = bool(f) and len(f["refusals"]) == 9 and all(x["exit"] and x["nothing_written"] for x in f["refusals"].values()) and f["run_without_approval"]["exit"] is not None and not f["run_without_approval"]["run_dir"] and f["run_d5"]["exit"] is None and f["run_d5"]["out"]["n_ended"] == 1 and f["run_d5_again"]["new_http"] == 0 and f["run_d3"]["exit"] is None and all(x["ok"] for x in f["scan"].values()) and f["assert_enabled_stops_when_disabled"] is not None
    d = R.get("D") or {}
    q = {k: v for k, v in d.items() if isinstance(v, dict) and "dotenv_loads" in v}
    ck["I9 実送信の入口は、許可・実行 ID・承認記録のどれかが欠けると動かず、鍵の読み込みも行わない"] = len(q) == 7 and all(v["dotenv_loads"] == 0 and v["exit"] not in ("None", "completed") for v in q.values()) and d["run_dirs_exist"] == [False, False]
    info["approval_kinds"] = ak = IG.approval_kinds()
    ck["I10 模擬・旧い承認・旧い台帳起点・上限の増額を受け付けない"] = ak["well_formed"] == 0 and all(ak[k] > 0 for k in ("mock", "missing", "old_run_id", "old_ledger_baseline", "higher_cap", "other_version")) and ak["old_records"] and all(x > 0 for x in ak["old_records"] + ak["old_records_as_is"])
    st, hist = {}, {}
    for n in ("S", "Z", "H", "A", "R"):
        dn = IG.JOBS.get(n, IG.RB)["plan"][0][0]
        if (TMPI / n / "states").exists():
            st[n], hist[n] = SM.state_of(TMPI / n, dn, "B"), IG.histories(TMPI / n, dn)
    ends = {n: (s["terminated"] or {}).get("reason") for n, s in st.items()}
    info["ends"], info["histories"] = ends, hist
    ck["I11 実の支援処理で、受容・配置なし 2 連続の終わりまで通る"] = ends.get("S") == ends.get("A") == ends.get("H") == "all_explicit_accept" and ends.get("Z") == "consecutive_no_layout_attempts"
    ck["I12 本文の公開履歴が保存した発話と全件一致し、順位は本人の本文だけに 2 文ある"] = len(hist) == 5 and all(h[r][0] > 0 and h[r][1] == 0 for h in hist.values() for r in ("P", "I")) and all(h["priority_ok"][1] == 0 and h["priority_ok"][0] == h["P"][0] and set(h["n_images"]) == {2} for h in hist.values())
    outs = {n: (R[n]["second"] if n == "R" else R[n])["out"] for n in ("S", "Z", "H", "A", "R") if n in R}
    ck["I13 保存物の走査が全て合格"] = all(o and o["scan"]["ok"] and not o["scan"]["priority_key_hits"] for o in outs.values())
    sel = lambda s, k: ((s["support_trace"].get(k) or {}).get("selection29") or {}).get("B") or {}  # noqa: E731
    if "A" in st and "R" in st:
        same = [(p["proposal_id"], p.get("state_key"), p.get("cand_id")) for p in st["A"]["proposals"]] == [(p["proposal_id"], p.get("state_key"), p.get("cand_id")) for p in st["R"]["proposals"]]
        rr = all(json.dumps(sel(st["A"], p["proposal_id"]).get("persons"), sort_keys=True) == json.dumps(sel(st["R"], p["proposal_id"]).get("persons"), sort_keys=True) for p in st["A"]["proposals"])
        # v28 の compare_resume と同じ判定（1 回目は終了コード 17 の強制終了なので、出力はない。posthoc A7）
        fin = lambda d: {(x["role"], x["round"], x["person"]): x["final_sha"] for x in SM.rows(d / "final_bodies/final_log.jsonl")}  # noqa: E731
        sm, tb = SM.summarize(TMPI / "R"), [sorted(q.name for q in (TMPI / n / "tables29").rglob("*") if q.is_file()) for n in ("A", "R")]
        info["resume"] = q = {"first_rc": R["R"]["first"]["rc"], "resumed": st["R"]["resumed"], "same_layouts": same, "same_selection": rr, "same_end": st["A"]["terminated"] == st["R"]["terminated"], "same_utterances": st["A"]["utterances"] == st["R"]["utterances"],
                              "same_bodies": fin(TMPI / "A") == fin(TMPI / "R"), "n_bodies": len(fin(TMPI / "R")), "same_tables": tb[0] == tb[1] and bool(tb[0]), "sent_twice": sm["sent_twice"], "ledger_matches_closed": sm["ledger_matches_closed"],
                              "n_sent": sm["n_sent"], "n_http": sm["n_http"], "n_ledger_rows": sm["n_ledger_rows"]}
        ck["I14 途中で止めて再開しても、配置・満足度・重み・再要求の判定が同じ"] = q["first_rc"] == 17 and q["resumed"] == 1 and all(q[k] for k in ("same_layouts", "same_selection", "same_end", "same_utterances", "same_bodies", "same_tables", "ledger_matches_closed")) \
            and q["n_bodies"] > 0 and q["sent_twice"] == 0 and q["n_sent"] == q["n_http"] == q["n_ledger_rows"]
        ev = lambda s: [(e["person"], e["parent"], e["proposal_id"]) for k in s["support_trace"] for p in SM.PERSONS for e in (sel(s, k).get("persons") or {}).get(p, {}).get("rerequest", {}).get("evidence", [])]  # noqa: E731
        info["rerequest_in_A"] = ev(st["A"])
        ck["I15 再要求の補正が、対話の中で一度以上起き、重みに 1.25 倍で入る（台本の再要求）"] = any(any(x == 1 for x in sel(st["A"], p["proposal_id"])["persons"][q]["r_used"].values()) for p in st["A"]["proposals"] for q in SM.PERSONS)
        its = {(i["parent"], i["type"]) for p in st["A"]["proposals"] for q in SM.PERSONS for i in sel(st["A"], p["proposal_id"])["persons"][q]["items"]}
        info["item_types_in_A"] = sorted(map(list, its))
        ck["I16 部分維持（量なし・㎡）・机の総数が評価の項目に入る"] = any(t_.startswith("retain_part") for _, t_ in its) and any(p_ == "table_count" for p_, _ in its)
    if "H" in st:
        hs = [h for p in st["H"]["proposals"] for h in sel(st["H"], p["proposal_id"]).get("hards") or []]
        info["hards_in_H"] = [[h["item"], h.get("bound"), h.get("q")] for h in hs]
        ck["I17 明示の必須（机 1 台以上）が条件に入り、選んだ配置が満たす"] = any(h["item"] == "table_count" for h in hs) and all(all(sel(st["H"], p["proposal_id"])["hard_met_chosen"]) for p in st["H"]["proposals"] if p.get("valid"))
    if "Z" in st:
        info["Z"] = [[p["proposal_id"], p.get("valid"), sel(st["Z"], p["proposal_id"]).get("status")] for p in st["Z"]["proposals"]]
        ck["I18 必須を満たす候補がない時は、配置を出さず、その理由を残す"] = all(not p.get("valid") for p in st["Z"]["proposals"]) and all(x[2] not in ("ok", None) for x in info["Z"])
    out = {"at": M.now(), "criteria": ck, "all_ok": all(ck.values()) and len(ck) == 19, "n": len(ck), "code_sha": now_sha, "info": info, "job_sec": {n: r["job_sec"] for n, r in R.items()}, "note": "人工の台本。方式の優劣・実 LLM の挙動は見ていない"}
    p = M.save("v4/v4_integ.json", out)
    for k, v in ck.items():
        print("OK " if v else "NG ", k)
    print(p.name, out["all_ok"], json.dumps(info, ensure_ascii=False, default=str)[:3000])


def size_case():
    """6 提案まで続く台本（T1）の最終の本文から、予約と見込みを数える。台本の発話は短いので、発話の長さの差は、本文のバイト数に 1.3 倍の余裕を置いて見込む。"""
    fin = list({x["call_id"]: x for x in SM.rows(TMPI / "T" / "T1_max6" / "final_bodies/final_log.jsonl")}.values())
    out = {}
    for role in ("P", "I"):
        xs = [x for x in fin if x["role"] == role]
        o = OBS[role]
        out[role] = {"n": len(xs), "text_bytes_max": max(x["text_bytes"] for x in xs), "input_bound_max": max(x["input_tokens_bound"] for x in xs), "reserve_max_usd": round(max(x["worst_case_usd"] for x in xs), 6), "reserve_sum_usd": round(sum(x["worst_case_usd"] for x in xs), 4),
                     "expected_usd": round(sum(1.3 * x["text_bytes"] * o["in_per_byte"] * SD.PRICE24["in"] + o["out"] * SD.PRICE24["out"] for x in xs), 4), "images": sorted({tuple(i["size"]) for x in xs for i in x["images"]}), "n_images": sorted({x["n_images"] for x in xs})}
    return out


def ready():
    if any(RE.approval_path(n).exists() for n in RE.RUN_IDS):
        raise SystemExit("今回の実行 ID の承認記録がすでにある。実施前の確認をやり直さない")
    t0, ck = time.time(), {}
    with ThreadPoolExecutor(5) as ex:
        ft, fs = list(map(lambda t: ex.submit(one_test, t), TESTS)), ex.submit(scan, "ready")
        fv = ex.submit(lambda: subprocess.run([sys.executable, str(HERE / "spatial_step2_pw_v28_close.py"), "verify"], capture_output=True, text=True, cwd=HERE.parent, env=dict(os.environ, PLAZA_API_DISABLED="1"), stdin=subprocess.DEVNULL))
        tests, sc, vv = dict(f.result() for f in ft), fs.result(), fv.result()
    sz, led, ss = size_case(), SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9), V.load(SM.START)["ledger"]
    ds = {n: [RE.build(n) for _ in range(2)] for n in RE.RUN_IDS}
    ig = V.load(M.latest(M.RUN29 / "v4/v4_integ.json"))
    cp = M.latest(M.RUN29 / "v3/summary_v29.json")
    cmp_ = V.load(cp) if cp else {}
    off = V.load(M.PROT / "official_docs_check_v29.json")
    unit = round(sum(v["expected_usd"] for v in sz.values()), 4)
    est = {"unit_usd": {"d5": unit, "d3": unit}, "total_usd": round(2 * unit, 4), "rule": "6 提案まで続いた時の、本文のバイト数×1.3×実績の比の最大×2.75＋出力の見込み×11（米ドル/100 万）。I′ の出力は medium の実績がなく、上限 8,000 の 6 割を置いた"}
    vj = json.loads(vv.stdout[vv.stdout.index("{"):]) if vv.returncode == 0 and "{" in vv.stdout else {}
    ck["S1 T1〜T4（D0 の再現・候補の一致・固定作例・D2 と D3 の差）"] = all((cmp_.get("criteria") or {}).get(k) is True for k in ("T1", "T2", "T3", "T4"))
    ck["S2 偽通信の統合確認が全て合格し、今の実装と同じ"] = ig["all_ok"] and ig["code_sha"] == json.loads(json.dumps(SM.code_sha()))
    ck["S3 単体テスト"] = all(t["ok"] and t["ran"] for t in tests.values())
    ck["S4 事前条件・順位の設定・評価の仕様のハッシュが固定の時と同じ"] = M.prereg_ok() and M.PRIORITY.exists() and M.SPEC.exists()
    ck["S5 U10 の走査で一致 0"] = sc["ok"]
    ck["S6 公式の料金・モデル・推論設定を当日に確認し、予約の単価が地域加算込みの単価以上"] = off["checked_at"].startswith(time.strftime("%Y-%m-%d")) if "checked_at" in off else time.strftime("%Y-%m-%d") in json.dumps(off)[:600]
    ck["S6b 予約の単価"] = SD.PRICE24["in"] * 1e6 >= 2.75 - 1e-9 and SD.PRICE24["out"] * 1e6 >= 11.0 - 1e-9
    ck["S7 1 対話の見込みが 4.00 米ドル以下・全体の見込みが 30 米ドル未満・見込みの後に最大の予約が残る"] = all(v + max(x["reserve_max_usd"] for x in sz.values()) <= 4.0 for v in est["unit_usd"].values()) and est["total_usd"] < 30
    ck["S8 論理呼び出し 28・入力の上界が 272,000 未満・本人役の画像 2 枚・I′ の画像 0 枚"] = sz["P"]["n"] == 14 and sz["I"]["n"] == 14 and all(v["input_bound_max"] < 272000 for v in sz.values()) and sz["P"]["n_images"] == [2] and sz["I"]["n_images"] == [0]
    ck["S9 台帳が開始時（9,240 行）と同じ"] = led["rows"] == ss["rows"] == 9240 and led["sha256"] == ss["sha256"]
    ck["S10 v28 の終了照合が合格"] = vj.get("ok") is True
    used = {r.get("run_id") for r in SM.rows(SM.REAL_LEDGER)}
    ck["S11 実行 ID・保存先・承認記録が新しい"] = not (set(RE.RUN_IDS.values()) & used) and not any(RE.real_dir(n).exists() or RE.approval_path(n).exists() for n in RE.RUN_IDS)
    ck["S12 設計が再現でき、上限・設定が承認の範囲と同じ"] = all(x[0].design["design_sha256"] == x[1].design["design_sha256"] and x[0].design["caps"]["approved_usd"] == 4.0 and x[0].design["caps"]["max_attempts"] == 56 and x[0].design["caps"]["logical_calls"] == {"P": 14, "I": 14, "FH": 0} and x[0].cond["rules"]["max_proposals"] == 6 and x[0].cond["model_cfg"]["P"]["reasoning_effort"] == "low" and x[0].cond["model_cfg"]["I"]["reasoning_effort"] == "medium" and x[0].cond["model_cfg"]["P"]["max_completion_tokens"] == 1000 and x[0].cond["model_cfg"]["I"]["max_completion_tokens"] == 8000 and x[0].cond["model_cfg"]["I"]["model"] == "gpt-6.2-sol" for x in ds.values())
    ck["S13 送る画像の大きさが入力の上界の根拠の中"] = all(t["patches"] <= SD.IMAGE_PATCHES24 and t["max"] <= SD.IMAGE_TOKENS24 for t in [SD.image_bound_table24(tuple(s)) for s in sz["P"]["images"]])
    ck["S14 説明できない再現の不一致がない"] = (cmp_.get("unexplained") == [])
    out = {"at": M.now(), "all_ok": all(ck.values()), "criteria": ck, "design_sha256": {n: x[0].design["design_sha256"] for n, x in ds.items()}, "implementation_version": ds["d5"][0].cond["identity"]["implementation_version"], "ledger": led, "estimate": est, "size_case": sz, "tests": tests, "u10": sc, "v28_close": {k: vj.get(k) for k in ("ok", "checks")}, "code_sha": SM.code_sha(), "run_ids": RE.RUN_IDS,
           "sec": round(time.time() - t0, 1), "unverified": ["実際の使用量・応答時間", "新しい I′ の実の抽出精度（追加の抽出診断は承認の対象外）"]}
    p = M.save("v4/v4_ready.json", out)
    for k, v in ck.items():
        print("OK " if v else "NG ", k)
    print(p.name, out["all_ok"], json.dumps({"estimate": est, "size": sz, "tests": {k: v["ran"] for k, v in tests.items()}, "u10": sc["v29_out"], "hits": sc["hits"], "code": sc["code"]}, ensure_ascii=False, default=str)[:2500])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["integ"]:
        judge_integ()
    elif a[:1] == ["scan"]:
        r_ = scan(a[1])
        M.save(f"verification/u10_{a[1]}.json", r_)
        print(json.dumps(r_, ensure_ascii=False)[:2500])
    elif a[:1] == ["ready"]:
        ready()
    else:
        raise SystemExit(__doc__)
