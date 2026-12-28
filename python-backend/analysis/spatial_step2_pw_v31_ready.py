"""pw-dev-v31 の実送信の前の確認（送信しない・認証情報を読まない）。1 つでも満たさなければ all_ok にならず、承認記録を作れない。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_ready.py bodies    … 送信予定の本文を、v29 で実際に送った本文と比べる（教示の変更範囲）→ v4/v4_bodies.json
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_ready.py integ     … 偽通信の統合確認の判定 → v4/v4_integ.json
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_ready.py fourrun <d5|d3|C|extra>  … 4 条件の確認の材料（extra は C の後）
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_ready.py four      … 4 条件の選び直しの確認（v29 の保存した 12 選択と、人工の台本 C）の判定 → v4/v4_four.json
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_ready.py after     … 第 1 対話の後の照合・移行の判定の確認 → v4/v4_after.json
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_ready.py ready     … 開始条件の一覧・見積もり → v4/v4_ready.json
著者の承認は、この記録とは別に要る（承認の本文を protocol/approvals/author_approval_pw_v31.md に保存するまで、承認記録は作れない）。
"""
import difflib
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
import spatial_step2_pw_v31_integ as IG  # noqa: E402
import spatial_step2_pw_v31_lib as M  # noqa: E402
import spatial_step2_pw_v31_real as RE  # noqa: E402
import spatial_step2_pw_v31_sim as SM  # noqa: E402
from plaza_backend.consensus_w29 import persona29 as P29  # noqa: E402

sys.argv = _A
V, CT, SD, TMPI = M.V, SM.CT, SM.SD, IG.TMPI
V29 = M.OUT31.parent / "v29"
OLD = {"d5": ("nd29-d5-20261224a", "N1x5_v29", "N1x5_v31"), "d3": ("nd29-d3-20261224a", "N1x3_v29", "N1x3_v31")}
FOUR = M.TMP / "evaluator_only" / "four"                                   # 4 条件の確認の出力（人工の台本と v29 の保存物。評価側）
TESTS = ("tests.test_spatial_step2_pw_w31", "tests.test_spatial_step2_pw_w29", "tests.test_spatial_step2_pw_w29_recv", "tests.test_spatial_step2_pw_w30")


def jload(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def body(run_dir, d, role, person, tag="shared_round0"):
    sub = "persona_and_evaluator_only/bodies" if role == "P" else "final_bodies/bodies"
    x = sorted((Path(run_dir) / sub / d).glob(f"{tag}_{role}_{person}_*.json"))
    assert len(x) == 1, (role, person, len(x))
    return jload(x[0])["request"]


def bodies():
    """最初の巡の送信予定の本文（実送信と同じ組み立て・同じ送信口の、送る直前の本文）を、v29 の実送信の本文と全ての欄で比べる。内容は出力しない（本人役の本文は評価側の情報を含む）。"""
    src = {"d5": TMPI / "T" / "T1_max6", "d3": TMPI / "C"}
    ch = [i for i, (a, b) in enumerate(zip(P29.PERSONA_PROMPT29.splitlines(), SM.PROMPTS["P"].splitlines())) if a != b][:1]
    out, ck = {"rows": [], "changed_from_line": ch[0] + 1}, {}
    for unit, (rid, d0, d1) in OLD.items():
        for p in SM.PERSONS:
            a, b = body(V29 / "runs" / rid, d0, "P", p), body(src[unit], d1, "P", p)
            sa, sb = a["messages"][0]["content"], b["messages"][0]["content"]
            df = [x for x in difflib.ndiff(sa.splitlines(), sb.splitlines()) if x[:2] in ("- ", "+ ")]
            out["rows"].append({"unit": unit, "role": "P", "person": p, "same_keys": sorted(a) == sorted(b), "same_settings": {k: v for k, v in a.items() if k != "messages"} == {k: v for k, v in b.items() if k != "messages"}, "settings": {k: v for k, v in b.items() if k != "messages"}, "same_user_message_and_images": a["messages"][1:] == b["messages"][1:],
                                "n_images": sum(1 for x in b["messages"][1]["content"] if x.get("type") == "image_url"), "system_lines_removed": sum(x[0] == "-" for x in df), "system_lines_added": sum(x[0] == "+" for x in df), "system_is_v31": sb == SM.PROMPTS["P"], "system_before_is_v29": sa == P29.PERSONA_PROMPT29})
            a, b = body(V29 / "runs" / rid, d0, "I", p), body(src[unit], d1, "I", p)
            qa, qb = json.loads(a["messages"][1]["content"]), json.loads(b["messages"][1]["content"])
            out["rows"].append({"unit": unit, "role": "I", "person": p, "same_settings": {k: v for k, v in a.items() if k != "messages"} == {k: v for k, v in b.items() if k != "messages"}, "settings": {k: v for k, v in b.items() if k != "messages"}, "same_system": a["messages"][0] == b["messages"][0], "input_fields_that_differ": sorted(k for k in set(qa) | set(qb) if qa.get(k) != qb.get(k)), "n_images": 0 if isinstance(b["messages"][1]["content"], str) else 1})
    P, I = [r for r in out["rows"] if r["role"] == "P"], [r for r in out["rows"] if r["role"] == "I"]
    ck["B1 本人役の最初の本文は、指示文の 1 行の変更と 1 行の追加のほか、私的資料・順位・画像・公開の場面・設定が v29 と同じ"] = len(P) == 4 and all(r["same_keys"] and r["same_settings"] and r["same_user_message_and_images"] and r["n_images"] == 2 and (r["system_lines_removed"], r["system_lines_added"]) == (1, 2) and r["system_is_v31"] and r["system_before_is_v29"] for r in P)
    ck["B2 I′ の指示・語彙・設定が v29 と同じで、違うのは人工の発話の本文だけ"] = len(I) == 4 and all(r["same_settings"] and r["same_system"] and r["input_fields_that_differ"] == ["utterance"] and r["n_images"] == 0 for r in I)
    allp = [jload(f)["request"]["messages"][0]["content"] for s in src.values() for f in (Path(s) / "persona_and_evaluator_only/bodies").rglob("*.json")]
    ck["B3 全ての巡で、本人役の指示文が v31 の 1 種類"] = len(allp) > 0 and set(allp) == {SM.PROMPTS["P"]}
    alli = [f.read_text(encoding="utf-8") for s in src.values() for f in (Path(s) / "final_bodies/bodies").rglob("*.json")]
    ck["B4 支援側（I′）の本文に、順位の欄の名前も、本人役への追加の教示もない"] = len(alli) > 0 and not any(P29.PRIORITY_KEY in t or "何を重視しているかを伝えることが" in t for t in alli)
    out.update(at=M.now(), criteria=ck, all_ok=all(ck.values()), code_sha=SM.code_sha(), n_persona_bodies=len(allp), n_iprime_bodies=len(alli), note="最初の巡の本文は実送信の時と同じ。後の巡の本文は実際の発話で変わる（指示文・設定・欄の作り方は同じ）")
    p = M.save("v4/v4_bodies.json", out)
    show(ck, p, out["all_ok"])


def after_check():
    """第 1 対話の後の照合と移行の判定を、偽通信の保存物の写しで動かす。実の置き場・台帳には触れない。再現の確認は、採点表が揃っている台本 C の保存物で行う（F の支援処理は代用で、採点表を持たない）。"""
    import spatial_step2_pw_v31_after as AF
    root, ck, info = M.TMP / "aftercheck", {}, {}
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(TMPI / "F", root)
    shutil.rmtree(root / "runs" / RE.RUN_IDS["d3"])
    for q in ("approvals/approval_d3_%s.json" % RE.RUN_IDS["d3"], "approvals/design_d3.json", "v5_d5.json"):
        (root / q).unlink()
    led, doc = root / "ledger.jsonl", root / "author_approval_mock.md"
    led.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in SM.rows(led) if r.get("run_id") != RE.RUN_IDS["d3"]), encoding="utf-8")
    n0 = sum(1 for r in SM.rows(led) if r.get("run_id") not in RE.RUN_IDS.values())
    st0 = SM.S17.prefix_state(led, n0)
    keep = (CT.APPROVAL_DOC31, RE.AP_DIR, RE.READY, RE.real_dir, RE.approval_path, SM.REAL_LEDGER, SM.start_state, M.RUN31, AF.CM.reproduce)
    try:
        CT.APPROVAL_DOC31, RE.AP_DIR, RE.READY = str(doc), root / "approvals", {"d5": root / "v4_ready.json", "d3": root / "v5" / "v5_d5.json"}
        RE.real_dir, RE.approval_path = (lambda u: root / "runs" / RE.RUN_IDS[u]), (lambda u: root / "approvals" / f"approval_{u}_{RE.RUN_IDS[u]}.json")
        SM.REAL_LEDGER, SM.start_state, M.RUN31 = led, (lambda: {"rows": st0["rows"], "usd": st0["usd"], "sha256": st0["sha256"]}), root
        r, all_rows = jload(RE.READY["d5"]), led.read_text(encoding="utf-8")
        led.write_text("".join(ln + "\n" for ln in all_rows.splitlines()[:n0]), encoding="utf-8")                    # 開始条件の記録は、第 1 対話の前の台帳で作る
        before = RE.build("d3").design
        led.write_text(all_rows, encoding="utf-8")
        now_d3 = RE.build("d3").design
        ck["A0 第 2 対話の設計は、第 1 対話の使用量の欄だけが変わり、それを除いた本体は同じ"] = before["design_sha256"] != now_d3["design_sha256"] and AF.core_sha(before) == AF.core_sha(now_d3)
        r["design_sha256"]["d3"], r["design_core_sha256"], r["official_checked_on"] = before["design_sha256"], {"d3": AF.core_sha(before)}, time.strftime("%Y-%m-%d")
        RE.READY["d5"].write_text(json.dumps(r), encoding="utf-8")
        ac = AF.accounting("d5")
        ck["A1 送信・応答・精算・台帳の照合が合う"] = ac["ok"] and ac["n_sent"] == ac["n_ledger_rows"] > 0
        full, real = led.read_text(encoding="utf-8"), AF.CM.reproduce
        led.write_text("".join(ln + "\n" for ln in full.splitlines()[:-1]), encoding="utf-8")
        ck["A2 台帳の行が 1 つ欠けると不合格になる"] = not AF.accounting("d5")["ok"]
        led.write_text(full, encoding="utf-8")
        AF.transition()
        bad = jload(M.latest(RE.READY["d3"]))
        ck["A3 採点表の欠けた対話からは移行しない。外れるのは保存物の揃い・再現だけで、第 2 対話の承認記録も作れない"] = not bad["all_ok"] and sorted(k for k, v in bad["criteria"].items() if not v) == sorted(["全ての試行に、状態・採点表・配置図が揃う", "保存した採点と第一候補を、保存物から再現できる"]) and bool(RE.approval_checks("d3")[3])
        rp = real(TMPI / "C", "N1x3_v31")
        info["reproduction_C"] = rp
        AF.CM.reproduce = lambda *a, **k: rp
        AF.transition()
        good = jload(M.latest(RE.READY["d3"]))
        ck["A4 保存物が揃い採点を再現できれば移行の条件が成り立ち、その記録で第 2 対話の承認の照合が通る"] = good["all_ok"] and rp["complete"] and rp["ok"] and rp["n"] > 0 and RE.approval_checks("d3")[3] == []
        other = json.loads(json.dumps(before, default=str))
        other["caps"]["approved_usd"] = 5.0
        RE.READY["d5"].write_text(json.dumps(dict(r, design_core_sha256={"d3": AF.core_sha(other)})), encoding="utf-8")
        AF.transition()
        ck["A7 上限などの条件が開始条件の確認の時と違えば、移行しない"] = [k for k, v in jload(M.latest(RE.READY["d3"]))["criteria"].items() if not v] == ["実装・設定が第 1 対話と同じ"]
        RE.READY["d5"].write_text(json.dumps(r), encoding="utf-8")
        AF.transition()
        led.write_text(full + json.dumps({"run_id": "someone-else", "attempt_id": "x:1", "status": "ok", "cost_usd": 0.1, "cost_reserved_usd": 0}) + "\n", encoding="utf-8")
        ck["A5 移行の判定の後に台帳が動くと、第 2 対話の承認を止める"] = bool(RE.approval_checks("d3")[3])
        led.write_text(full, encoding="utf-8")
        info.update(criteria=list(good["criteria"]), unit_estimate=good["estimate"], not_used=not any(w in k for k in good["criteria"] for w in ("受容", "比較", "日時", "速報")))
        ck["A6 移行の条件に、受容・比較・日時・速報がない"] = info["not_used"]
    finally:
        CT.APPROVAL_DOC31, RE.AP_DIR, RE.READY, RE.real_dir, RE.approval_path, SM.REAL_LEDGER, SM.start_state, M.RUN31, AF.CM.reproduce = keep
    out = {"at": M.now(), "criteria": ck, "all_ok": all(ck.values()) and len(ck) == 8, "info": info, "code_sha": json.loads(json.dumps(SM.code_sha())), "after_sha16": M.file_sha16(HERE / "spatial_step2_pw_v31_after.py")}
    show(ck, M.save("v4/v4_after.json", out), out["all_ok"], json.dumps(info, ensure_ascii=False))


def show(ck, p, ok, extra=""):
    for k, v in ck.items():
        print("OK " if v else "NG ", k)
    print(Path(p).name, ok, extra)


def judge_integ():
    names = ("C", "R", "T", "F", "D")
    R = {n: V.load(TMPI / f"{n}.json") for n in names if (TMPI / f"{n}.json").exists()}
    now_sha, ck, info = json.loads(json.dumps(SM.code_sha())), {}, {}
    ck["I0 全項目が今の実装の結果"] = len(R) == len(names) and all(r["code_sha"] == now_sha for r in R.values())
    t = (R.get("T") or {}).get("log") or {}
    end = lambda n: [x["reason"] for x in (t.get(n) or {}).get("dialogues", {}).values()]  # noqa: E731
    stop = lambda n, h: (t.get(n) or {}).get("halted") == h  # noqa: E731
    ck["I1 6 回の提案の後に最後の反応を取って終わる（本人役 14・I′ 14・FH 0）"] = end("T1_max6") == ["max_proposals_after_final_reaction"] and t["T1_max6"]["calls"] == {"P": 14, "I": 14, "FH": 0}
    ck["I2 形式不正は 1 回だけ再試行し、2 回続けば技術的に未完了"] = end("T2_p_invalid_once") == ["all_explicit_accept"] and end("T3_p_invalid_twice") == end("T4_i_empty_twice") == ["technical_failure"] and t["T3_p_invalid_twice"]["n_http"] == 2
    ck["I3 課金不明・429 は留保し、再送しない"] = end("T5_unknown_once") == end("T6_429") == ["billing_unknown"]
    pre = [n for n in t if n.split("_")[0] in ("T9", "T10", "T11", "T12", "T13", "T17", "T18")]
    ck["I4 費用の上限・別の実行の行・承認なし・設定や回数の違い・別の依頼の承認・別の版で止まる"] = stop("T7_unit_cap", "budget_cap_reached") and stop("T8_foreign_row", "ledger_mismatch") and len(pre) == 7 and all(stop(n, "approval_stop") and t[n]["nothing_written"] and t[n]["n_http"] == 0 for n in pre)
    ck["I5 本人役の順位の文が公開の場面・相手の発話に出ると、送る前に止まる"] = stop("T14_priority_in_public", "boundary_stop") and stop("T15_priority_said_by_other", "boundary_stop") and t["T14_priority_in_public"]["calls"]["I"] == 0
    ck["I6 内部例外で止まり、再起動しても送信が増えない"] = stop("T16_internal", "internal_exception") and all((v.get("again") or {}).get("new_http", 0) == 0 and v.get("sent_twice") in (0, None) and v.get("ledger_matches_closed") in (True, None) for k, v in t.items() if k.startswith("T"))
    g = t.get("global_room") or {}
    ck["I7 通算の上限（8 米ドル・112 試行）で止まる"] = bool(g.get("ok_small") and g.get("stops_at_cap") and g.get("stops_at_attempts"))
    f = (R.get("F") or {}).get("log") or {}
    ck["I8 実の命令の流れ（著者の承認の本文なし・別の実行 ID・別の日の資料確認・開始条件・移行の記録・台帳の変化を拒否、再起動で送信 0）"] = bool(f) and len(f["refusals"]) == 12 and all(x["exit"] and x["nothing_written"] for x in f["refusals"].values()) and f["run_without_approval"]["exit"] is not None and not f["run_without_approval"]["run_dir"] and f["run_d5"]["exit"] is None \
        and f["run_d5"]["out"]["n_ended"] == 1 and f["run_d5_again"]["new_http"] == 0 and f["run_d3"]["exit"] is None and all(x["ok"] for x in f["scan"].values()) and f["assert_enabled_stops_when_disabled"] is not None
    d = R.get("D") or {}
    q = {k: v for k, v in d.items() if isinstance(v, dict) and "dotenv_loads" in v}
    ck["I9 実送信の入口は、許可・実行 ID・承認記録のどれかが欠けると動かず、鍵の読み込みも行わない"] = len(q) == 7 and all(v["dotenv_loads"] == 0 and v["exit"] not in ("None", "completed") for v in q.values()) and d["run_dirs_exist"] == [False, False]
    info["approval_kinds"] = ak = IG.approval_kinds()
    ck["I10 承認の本文がない今は、形の整った承認も受け付けない。模擬・v29 以前の承認・旧い台帳起点・上限の増額も受け付けない"] = ak["well_formed"] == 1 and all(ak[k] > 1 for k in ("mock", "old_run_id", "old_ledger_baseline", "higher_cap", "other_version")) and ak["missing"] > 0 and bool(ak["old_records"]) and all(x > 0 for x in ak["old_records"] + ak["old_records_as_is"])
    st, hist = {n: SM.state_of(TMPI / n, "N1x3_v31", "B") for n in ("C", "R")}, {n: IG.histories(TMPI / n, "N1x3_v31") for n in ("C", "R")}
    hist["T1"] = IG.histories(TMPI / "T/T1_max6", "N1x5_v31")
    info["ends"], info["histories"] = {n: s["terminated"]["reason"] for n, s in st.items()}, hist
    ck["I11 実の支援処理で、比較を含む台本が受容まで通る"] = set(info["ends"].values()) == {"all_explicit_accept"}
    ck["I12 本文の公開履歴が保存した発話と全件一致し、順位は本人の本文だけにある"] = all(h[r][0] > 0 and h[r][1] == 0 for h in hist.values() for r in ("P", "I")) and all(h["priority_ok"][1] == 0 and h["priority_ok"][0] == h["P"][0] and set(h["n_images"]) == {2} for h in hist.values())
    outs = {"C": R["C"]["out"], "R": R["R"]["second"]["out"]}
    ck["I13 保存物の走査が全て合格"] = all(o and o["scan"]["ok"] and not o["scan"]["priority_key_hits"] for o in outs.values()) and t["T1_max6"]["scan_ok"]
    sel = lambda s, k: ((s["support_trace"].get(k) or {}).get("selection29") or {}).get("B") or {}  # noqa: E731
    lay = lambda s: [(p["proposal_id"], p.get("state_key"), p.get("cand_id")) for p in s["proposals"]]  # noqa: E731
    fin = lambda x: {(r["role"], r["round"], r["person"]): r["final_sha"] for r in SM.rows(x / "final_bodies/final_log.jsonl")}  # noqa: E731
    sm, tb = SM.summarize(TMPI / "R"), [sorted(q.name for q in (TMPI / n / "tables29").rglob("*") if q.is_file()) for n in ("C", "R")]
    info["resume"] = q = {"first_rc": R["R"]["first"]["rc"], "resumed": st["R"]["resumed"], "same_layouts": lay(st["C"]) == lay(st["R"]), "same_selection": all(json.dumps(sel(st["C"], p[0]).get("persons"), sort_keys=True) == json.dumps(sel(st["R"], p[0]).get("persons"), sort_keys=True) for p in lay(st["C"])), "same_end": st["C"]["terminated"] == st["R"]["terminated"],
                          "same_utterances": st["C"]["utterances"] == st["R"]["utterances"], "same_bodies": fin(TMPI / "C") == fin(TMPI / "R"), "same_tables": tb[0] == tb[1] and bool(tb[0]), "ledger_matches_closed": sm["ledger_matches_closed"], "sent_twice": sm["sent_twice"], "n_sent": sm["n_sent"], "n_http": sm["n_http"], "n_ledger_rows": sm["n_ledger_rows"], "n_bodies": len(fin(TMPI / "R"))}
    ck["I14 途中で止めて再開しても、発話・本文・配置・重み・比較の扱いが同じで、応答を再利用し二重に送らない"] = q["first_rc"] == 17 and q["resumed"] == 1 and all(q[k] for k in ("same_layouts", "same_selection", "same_end", "same_utterances", "same_bodies", "same_tables", "ledger_matches_closed")) and q["n_bodies"] > 0 and q["sent_twice"] == 0 and q["n_sent"] == q["n_http"] == q["n_ledger_rows"]
    out = {"at": M.now(), "criteria": ck, "all_ok": all(ck.values()) and len(ck) == 15, "n": len(ck), "code_sha": now_sha, "info": info, "job_sec": {n: r["job_sec"] for n, r in R.items()}, "not_repeated": "v29 で確かめた台本（受容 S・必須を満たせない Z・必須つき H・6 提案の再要求 A）は、支援処理の版が同じなので動かしていない", "note": "人工の台本。方式の優劣・実 LLM の挙動は見ていない"}
    show(ck, M.save("v4/v4_integ.json", out), out["all_ok"], json.dumps(info, ensure_ascii=False, default=str)[:1800])


def judge_four():
    """compare の出力（人工の台本 C、v29 の 2 対話）から、照合・切り替え・記録の働きを確かめる。"""
    X = {n: V.load(M.latest(FOUR / f)) for n, f in (("C", "compare_N1x3_v31.json"), ("d5", "compare_N1x5_v29.json"), ("d3", "compare_N1x3_v29.json"))}
    ck, info = {}, {n: x["counts"] for n, x in X.items()}
    ck["V1 B+R が、保存した全候補の採点・順位・測定値・重み・第一候補を再現する（v29 の 12 選択と台本 C の全選択）"] = all(not x["counts"]["not_reproduced"] for x in X.values()) and len(X["d5"]["counts"]["reproduced"]) + len(X["d3"]["counts"]["reproduced"]) == 12 and len(X["C"]["counts"]["reproduced"]) == X["C"]["counts"]["n_selections"] > 0
    df = lambda s, a, b: next(q for q in s["compare"]["diffs"] if (q["from"], q["to"]) == (a, b))  # noqa: E731
    z = [s for n in ("d5", "d3") for s in X[n]["selections"]]
    ck["V2 比較が 0 件の v29 では、A＝B・A+R＝B+R が全候補の F+M・順位まで一致し、4 条件の対象時点は 0"] = all(s["compare"]["n_comparisons_passed"] == 0 and all(df(s, a, b)["n_total_changed"] == df(s, a, b)["n_rank_changed"] == 0 and not df(s, a, b)["b_changed"] and not df(s, a, b)["w_changed"] for a, b in (("A", "B"), ("A+R", "B+R"))) for s in z)
    v0 = [(s["proposal_id"], s["compare"]["choice"]["A"]["chosen"] == sv, s["compare"]["choice"]["B"]["chosen"] == sv) for n in ("d5", "d3") for s in X[n]["selections"] for sv in [SM.state_of(V29 / "runs" / OLD[n][0], OLD[n][1], "B")["support_trace"][s["proposal_id"]]["selection29"]["B"]["first_without_adjustment"]]]
    ck["V3 補正なしの条件の第一候補が、v29 の実行時に保存した『補正なしの第一候補』と 12 選択で同じ"] = len(v0) == 12 and all(a and b for _, a, b in v0)
    c = X["C"]["selections"]
    W = lambda s, k="B+R": s["compare"]["weights"][k]  # noqa: E731
    cs = [(s["proposal_id"], p, q) for s in c for p in SM.PERSONS for q in W(s)[p]["comparisons"]]
    recs = [(s["proposal_id"], r) for s in c for r in s["extraction"]["person_records"]]
    ck["V4 比較の適用と保留（理由つき）が分かれる"] = any(q["use"] == "applied" for *_, q in cs) and any(q["use"] == "held" and q["why"] for *_, q in cs)
    ck["V5 継続の比較が後の選択でも使われ、当巡の優先と区別して記録される"] = len({k for k, p, q in cs if q["use"] == "applied" and not q.get("situational")}) >= 2 and any(q.get("situational") for *_, q in cs) and any(r["period"] == "this_turn" and r["status"].startswith("active") for _, r in recs)
    dr = [(s["proposal_id"], p, W(s)[p]["dropped"], W(s, "A+R")[p]["dropped"]) for s in c for p in SM.PERSONS if W(s)[p]["dropped"] or W(s, "A+R")[p]["dropped"]]
    use = lambda s, k, p: {i: int(bool(v) and i not in {x["item"] for x in W(s, k)[p]["dropped"]}) for i, v in W(s, k)[p]["r_original"].items()}  # noqa: E731
    ck["V6 元の r・使った r・除外が条件ごとに整合し、比較のない条件では除外が起きない（台本 C では除外が起きない。起きる場合は固定作例 test_drop_happens_and_is_recorded で確かめる）"] = all(not W(s, "A+R")[p]["dropped"] and all(use(s, k, p) == W(s, k)[p]["r_used"] for k in ("A+R", "B+R")) and not any(any(W(s, k)[p]["r_used"].values()) for k in ("A", "B")) for s in c for p in SM.PERSONS) and any(any(W(s)[p]["r_used"].values()) for s in c for p in SM.PERSONS)
    ck["V7 適用・b の差・w の差・順位・第一候補を別々に数えられる"] = all(k in X["C"]["counts"] for k in ("b_changed_A→B", "w_changed_A+R→B+R", "rank_changed_A→B", "first_changed_A→B", "first_changed_A+R→B+R"))
    kept = [s["compare"]["conditions_kept"] for s in c]
    ck["V8 明示の必須・名指しの操作・譲歩の緩和がある時点でも、4 条件で同じ条件のまま計算する"] = any(k["n_hards"] for k in kept) and any(k["named_unmet_max"] for k in kept) and any(k["n_relief_if"] for k in kept)
    o, f1 = V.load(M.latest(FOUR / "off_N1x3_v31.json")), V.load(M.latest(FOUR / "f1_N1x3_v31.json"))
    ck["V9 一人ずつ比較を外す確認と、譲歩の失効（F1）との差の確認が動く"] = o["n"] == 2 and o["other_person_unchanged"] and f1["relief_v29"] > 0 and f1["relief_F1"] == 0
    j = V.load(M.latest(FOUR / "judge_control.json"))
    ck["V10 意味の判断の束に、抽出・採点・私的情報・同じ巡の相手の発話・後の発話がなく、判断は抽出の分析より前に一度だけ固定できる"] = all(j["checks"].values())
    info.update(applied=[(k, p, q["preferred"], q["over"], q["use"], bool(q.get("situational"))) for k, p, q in cs], dropped=[(k, p, [x["item"] for x in d]) for k, p, d, *_ in dr], kept=kept, off=o, f1=f1, first={s["proposal_id"]: {k: s["compare"]["choice"][k]["chosen"] for k in ("A", "B", "A+R", "B+R")} for s in c}, sec={n: x["sec"] for n, x in X.items()})
    out = {"at": M.now(), "criteria": ck, "all_ok": all(ck.values()) and len(ck) == 10, "info": info, "compare_code": {p.name: M.file_sha16(p) for p in (HERE / "spatial_step2_pw_v31_compare.py", HERE.parent / "plaza_backend/consensus_w31/compare31.py")}, "note": "台本 C は人工の発話と応答。処理の働きだけを確かめ、比較が選択を変える頻度・向きの証拠にしない"}
    show(ck, M.save("evaluator_only/v4_four.json", out), out["all_ok"], json.dumps(info, ensure_ascii=False, default=str)[:3500])


def one_test(t):
    r = subprocess.run([sys.executable, "-m", "unittest", t], capture_output=True, text=True, cwd=HERE.parent, env=dict(os.environ, PLAZA_API_DISABLED="1"), stdin=subprocess.DEVNULL)
    x = r.stdout + r.stderr
    n = [ln for ln in x.splitlines() if ln.startswith("Ran ")]
    return t, {"ran": int(n[-1].split()[1]) if n else None, "ok": r.returncode == 0 and "\nOK" in x, "tail": x[-300:] if r.returncode else None}


def code_files():
    return sorted((HERE.parent / "plaza_backend/consensus_w31").glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v31_*.py")) + sorted((HERE.parent / "tests").glob("test_spatial_step2_pw_w31*.py"))


def scan(tag, procs=4):
    mk, tmp = M.markers31(), M.TMP / f"scan_{tag}"
    shutil.rmtree(tmp, ignore_errors=True)
    s = SC28.scan_scopes28({"v31_out": {"root": M.OUT31}}, mk, tmp, procs)["scopes"]["v31_out"]
    code = [h for f in code_files() for h in SC28.B21.scan_text21(f.read_text(encoding="utf-8"), mk, M.rel_root(f))]
    out = {"tag": tag, "at": M.now(), "n_markers": len(mk), "excluded_parts": list(M.PRIVATE_PARTS), "v31_out": {q: s[q] for q in ("n_files_scanned", "n_hits", "n_compressed_members", "compressed_scanned", "n_compressed_hits")}, "hits": [{q: h.get(q) for q in ("path", "where", "marker_index")} for h in s["hits"] + s["compressed_hits"]][:20], "code": {"n_files": len(code_files()), "n_hits": len(code), "files": sorted({h["path"] for h in code})}}
    return dict(out, ok=s["n_hits"] + s["n_compressed_hits"] + len(code) == 0)


def estimate():
    """見込み。主: v29 の実送信の使用量（同じ設定・同じ長さの対話）に、指示文の増えた分を足す。余裕を見た値: 6 提案まで続く台本の本文のバイト数×1.3×実績の入力の比の最大＋出力の実績の最大。"""
    new = len(SM.PROMPTS["P"].encode()) - len(P29.PERSONA_PROMPT29.encode())
    rows, act, mx = [r for r in SM.rows(SM.REAL_LEDGER)], {}, {"P": 0, "I": 0}
    ratio = {"P": 0.0, "I": 0.0}
    for unit, (rid, d0, _) in OLD.items():
        fin = {x["final_sha"]: x for x in SM.rows(V29 / "runs" / rid / "final_bodies/final_log.jsonl")}
        js = [r for r in SM.rows(V29 / "runs" / rid / "ledgers/journal.jsonl") if r.get("status") == "settled"]
        by = {}
        for r in js:
            by.setdefault(r["role"], []).append(r)
            mx[r["role"]] = max(mx[r["role"]], int(r.get("completion_tokens") or 0))
        for role, xs in by.items():
            tb = sum(x["text_bytes"] for x in fin.values() if x["role"] == role)
            ratio[role] = max(ratio[role], sum(int(r.get("prompt_tokens") or 0) for r in xs) / tb)
        act[unit] = {"usd": round(sum(float(r.get("cost_usd") or 0) + float(r.get("cost_reserved_usd") or 0) for r in rows if r.get("run_id") == rid), 4), "n": len(js), **{role: {"prompt_tokens": sum(int(r.get("prompt_tokens") or 0) for r in xs), "cached_tokens": sum(int(r.get("cached_tokens") or 0) for r in xs), "completion_tokens": sum(int(r.get("completion_tokens") or 0) for r in xs)} for role, xs in by.items()}}
    fin, size = list({x["call_id"]: x for x in SM.rows(TMPI / "T" / "T1_max6" / "final_bodies/final_log.jsonl")}.values()), {}
    for role in ("P", "I"):
        xs = [x for x in fin if x["role"] == role]
        size[role] = {"n": len(xs), "text_bytes_max": max(x["text_bytes"] for x in xs), "input_bound_max": max(x["input_tokens_bound"] for x in xs), "reserve_max_usd": round(max(x["worst_case_usd"] for x in xs), 6), "reserve_sum_usd": round(sum(x["worst_case_usd"] for x in xs), 4), "images": sorted({tuple(i["size"]) for x in xs for i in x["images"]}), "n_images": sorted({x["n_images"] for x in xs}),
                      "margin_usd": round(sum(1.3 * x["text_bytes"] * ratio[role] * SD.PRICE24["in"] + mx[role] * SD.PRICE24["out"] for x in xs), 4)}
    add = 14 * new * ratio["P"] * SD.PRICE24["in"]
    likely = {u: round(a["usd"] + add, 4) for u, a in act.items()}
    margin = round(sum(v["margin_usd"] for v in size.values()), 4)
    return {"unit_usd": {u: margin for u in OLD}, "total_usd": round(2 * margin, 4), "likely_unit_usd": likely, "likely_total_usd": round(sum(likely.values()), 4), "prompt_added_bytes": new, "added_usd_per_dialogue": round(add, 5), "v29_actual": act, "v29_max_output": mx, "input_tokens_per_text_byte": {k: round(v, 4) for k, v in ratio.items()},
            "rule": "likely＝v29 の実績＋指示文の増加分（予約の単価）。unit_usd・total_usd＝余裕を見た値で、開始条件の判定に使う。発話が長くなる・I′ の推論が増えると likely を超えうる"}, size


def ready():
    import spatial_step2_pw_v31_after as AF
    if any(RE.approval_path(n).exists() for n in RE.RUN_IDS):
        raise SystemExit("今回の実行 ID の承認記録がすでにある。実施前の確認をやり直さない")
    t0, ck = time.time(), {}
    with ThreadPoolExecutor(5) as ex:
        ft, fs = [ex.submit(one_test, t) for t in TESTS], ex.submit(scan, "ready")
        tests, sc = dict(f.result() for f in ft), fs.result()
    (est, sz), led, start = estimate(), SM.S17.prefix_state(SM.REAL_LEDGER, 10 ** 9), V.load(SM.START)
    ds, now_sha = {n: [RE.build(n) for _ in range(2)] for n in RE.RUN_IDS}, json.loads(json.dumps(SM.code_sha()))
    ig, bd, fo, off, af = (V.load(M.latest(M.RUN31 / p)) for p in ("v4/v4_integ.json", "v4/v4_bodies.json", "evaluator_only/v4_four.json", "../../protocol/official_docs_check_v31.json", "v4/v4_after.json"))
    ss = start["ledger"]
    ck["S1 送信予定の本文の差が、教示の 2 か所だけ"] = bd["all_ok"] and bd["code_sha"] == now_sha
    ck["S2 偽通信の統合確認が全て合格し、今の実装と同じ"] = ig["all_ok"] and ig["code_sha"] == now_sha
    ck["S3 4 条件の選び直しの確認が全て合格し、今の実装と同じ"] = fo["all_ok"] and all(M.file_sha16(next(p for p in code_files() if p.name == n)) == v for n, v in fo["compare_code"].items())
    ck["S3b 第 1 対話の後の照合と移行の判定が動く"] = af["all_ok"] and af["code_sha"] == now_sha and af["after_sha16"] == M.file_sha16(HERE / "spatial_step2_pw_v31_after.py")
    ck["S4 単体テスト"] = all(t["ok"] and t["ran"] for t in tests.values())
    ck["S5 事前条件のハッシュが固定の時と同じ。順位の設定・評価の仕様が開始時と同じ"] = M.prereg_ok() and all(start["input_sha256"][M.rel_root(p)] == CT.file_sha31(p) for p in (M.PRIORITY, M.SPEC))
    ck["S6 U10 の走査で一致 0"] = sc["ok"]
    ck["S7 公式の料金・モデル・推論・画像・キャッシュ・処理区分を当日に確認し、予約の単価がそれ以上"] = off["checked_at"][:10] == time.strftime("%Y-%m-%d") and SD.PRICE24["in"] * 1e6 >= off["price_usd_per_1m"]["cache_write_30m"] * 1.1 - 1e-9 and SD.PRICE24["out"] * 1e6 >= off["price_usd_per_1m"]["output"] * 1.1 - 1e-9
    ck["S8 余裕を見た見込み＋最大の予約が、1 対話 4.00 米ドル以下"] = all(v + max(x["reserve_max_usd"] for x in sz.values()) <= 4.0 for v in est["unit_usd"].values()) and est["total_usd"] <= 8.0
    ck["S9 論理呼び出し 28・入力の上界が 272,000 未満・本人役の画像 2 枚・I′ の画像 0 枚"] = sz["P"]["n"] == sz["I"]["n"] == 14 and all(v["input_bound_max"] < 272000 for v in sz.values()) and sz["P"]["n_images"] == [2] and sz["I"]["n_images"] == [0]
    ck["S10 画像の大きさが、入力の上界の根拠の中"] = all(t["patches"] <= SD.IMAGE_PATCHES24 and t["max"] <= SD.IMAGE_TOKENS24 for t in [SD.image_bound_table24(tuple(s)) for s in sz["P"]["images"]])
    ck["S11 台帳が開始時と同じ"] = led["rows"] == ss["rows"] and led["sha256"] == ss["sha256"]
    used = {r.get("run_id") for r in SM.rows(SM.REAL_LEDGER)}
    ck["S12 実行 ID・保存先・承認記録が新しい"] = not (set(RE.RUN_IDS.values()) & used) and not any(RE.real_dir(n).exists() or RE.approval_path(n).exists() for n in RE.RUN_IDS)
    lim = lambda s: (s.design["caps"]["approved_usd"], s.design["caps"]["max_attempts"], tuple(s.design["caps"]["logical_calls"].values()), s.cond["rules"]["max_proposals"], s.cond["model_cfg"]["P"]["reasoning_effort"], s.cond["model_cfg"]["I"]["reasoning_effort"], s.cond["model_cfg"]["P"]["max_completion_tokens"], s.cond["model_cfg"]["I"]["max_completion_tokens"], s.design["budget_rule"])  # noqa: E731
    ck["S13 設計が再現でき、上限・設定が実施候補と同じ"] = all(x[0].design["design_sha256"] == x[1].design["design_sha256"] and lim(x[0]) == (4.0, 56, (14, 14, 0), 6, "low", "medium", 1000, 8000, "A") for x in ds.values())
    old = start["code_sha256"]
    ck["S14 v30 以前のコードが開始時と同じ"] = len(old) == 665 and all(CT.file_sha31(M.ROOT / p) == v for p, v in old.items())
    ck["S15 著者の承認の本文・承認記録がまだない（実送信は止まったまま）"] = not (M.ROOT / CT.APPROVAL_DOC31).exists() and not list(RE.AP_DIR.glob("approval_*.json"))
    out = {"at": M.now(), "all_ok": all(ck.values()), "criteria": ck, "design_sha256": {n: x[0].design["design_sha256"] for n, x in ds.items()}, "design_core_sha256": {n: AF.core_sha(x[0].design) for n, x in ds.items()}, "implementation_version": ds["d5"][0].cond["identity"]["implementation_version"], "ledger": led, "official_checked_on": off["checked_at"][:10], "estimate": est, "size_case": sz, "tests": tests, "u10": sc, "code_sha": now_sha, "run_ids": RE.RUN_IDS, "n_old_code_files": len(old),
           "sec": round(time.time() - t0, 1), "unverified": ["新しい教示での実際の発話・抽出・使用量・応答時間", "I′ が実の優先表明を正しく構造化するか（人工の応答でしか通していない）"], "note": "この記録は承認ではない。承認の後に実施日が変わる時は、公式資料の確認とこの一覧をやり直す"}
    show(ck, M.save("v4/v4_ready.json", out), out["all_ok"], json.dumps({"estimate": est, "size": sz, "tests": {k: v["ran"] for k, v in tests.items()}, "u10": sc["v31_out"], "hits": sc["hits"], "code": sc["code"], "sec": out["sec"]}, ensure_ascii=False, default=str)[:3500])


def four_run(part):
    """4 条件の確認の材料を作る。部分ごとに独立なので分けて動かせる。part: d5・d3（v29 の保存物）・C（台本 C の 4 条件）・extra（一人ずつ外す・F1・判断の固定の対照）。"""
    import spatial_step2_pw_v31_compare as CM
    FOUR.mkdir(parents=True, exist_ok=True)
    if part in OLD:
        CM.run(V29 / "runs" / OLD[part][0], OLD[part][1], out_dir=FOUR)
        return
    d, name = TMPI / "C", "N1x3_v31"
    if part == "C":
        CM.run(d, name, out_dir=FOUR)
        return
    st = SM.state_of(d, name, "B")
    last = [a["proposal_id"] for a in st["attempt_log"]][-1]                 # 台本では、言い直しと二人の比較が最後の選択で有効
    off = [CM.off_one(d, name, last, p, n_proc=4, out_dir=FOUR) for p in SM.PERSONS]
    full = next(s for s in V.load(M.latest(FOUR / f"compare_{name}.json"))["selections"] if s["proposal_id"] == last)["compare"]
    same = all(json.dumps(o["compare"]["weights"]["B+R"][q], sort_keys=True) == json.dumps(full["weights"]["B+R"][q], sort_keys=True) for o, q in zip(off, reversed(SM.PERSONS)))
    M.save(f"off_{name}.json", {"n": len(off), "proposal_id": last, "other_person_unchanged": same and all(not o["compare"]["weights"]["B+R"][q]["comparisons"] for o, q in zip(off, SM.PERSONS)), "first": {"both": full["choice"]["B+R"]["chosen"], **{f"off_{o['compare']['off'][0]}": o["compare"]["choice"]["B+R"]["chosen"] for o in off}}}, base=FOUR)
    f1 = CM.f1_one(d, name, last, n_proc=4, out_dir=FOUR)
    M.save(f"f1_{name}.json", {"proposal_id": last, "relief_v29": len(f1["v29"]["relief"]), "relief_F1": len(f1["F1"]["relief"]), "first_changed": f1["first_changed"]}, base=FOUR)
    judge_control(CM, d, name)


def judge_control(CM, d, name):
    """判断の束の中身と、固定の順序の対照。"""
    w = M.TMP / "evaluator_only" / "judge_control"
    shutil.rmtree(w, ignore_errors=True)
    w.mkdir(parents=True)
    f, idx = CM.packet(d, name, out_dir=w)
    txt, st = f.read_text(encoding="utf-8"), SM.state_of(d, name, "B")
    secs = txt.split("\n## ")[1:]
    later = [(s.split("（")[0], u["utterance_id"]) for s, me in zip(secs, st["utterances"]) for u in st["utterances"] if u["round"] >= me["round"] and u["utterance_id"] != me["utterance_id"] and f"- {u['utterance_id']}（" in s]
    ck = {"no_same_or_later_utterance": not later, "one_section_per_utterance": len(secs) == len(st["utterances"]) == len(idx), "no_marker": not M.M28.hit_indexes(txt, M.markers31()), "no_internal_word": not any(x in txt for x in ("evidence", "comparison", "F+M", "ベイズ", "重み", "再要求", "v29", "cand_id", P29.PRIORITY_KEY))}
    good = {"judge": "対照", "read": ["束"], "prior_knowledge": ["人工の台本"], "not_read": ["抽出"], "rows": [{"utterance_id": u["utterance_id"], "kind": "none", "reason": "対照"} for u in idx]}
    src = w / "in.json"

    def tryit(j):
        src.write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")
        try:
            CM.judge(d, name, src, out_dir=w)
            return True
        except SystemExit:
            return False
    bad_span = dict(good, rows=[dict(good["rows"][0], kind="both_or_maintain", span="この発話にない文")] + good["rows"][1:])
    ck["refuse_missing_row"], ck["refuse_span_not_in_text"], ck["refuse_no_judge"] = not tryit(dict(good, rows=good["rows"][1:])), not tryit(bad_span), not tryit({k: v for k, v in good.items() if k != "judge"})
    ck["accept_once"], ck["refuse_second"] = tryit(good), not tryit(good)
    (w / f"judgment_{name}.json").rename(w / "kept.json")
    (w / f"compare_{name}.json").write_text("{}", encoding="utf-8")
    ck["refuse_after_analysis"] = not tryit(good)
    fake = M.OUT31 / "runs" / "nd31-control-not-a-run"
    try:
        CM.run(fake, name)
        ck["real_run_needs_judgment_first"] = False
    except SystemExit as e:
        ck["real_run_needs_judgment_first"] = "判断を固定" in str(e)
    ck["no_dir_left"] = not fake.exists()
    M.save("judge_control.json", {"at": M.now(), "checks": ck}, base=FOUR)
    print(json.dumps(ck, ensure_ascii=False))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["fourrun"] and len(a) == 2 and a[1] in ("d5", "d3", "C", "extra"):
        four_run(a[1])
        raise SystemExit(0)
    f_ = {"bodies": bodies, "integ": judge_integ, "four": judge_four, "after": after_check, "ready": ready}.get(a[0] if len(a) == 1 else "")
    if f_ is None:
        raise SystemExit(__doc__)
    f_()
