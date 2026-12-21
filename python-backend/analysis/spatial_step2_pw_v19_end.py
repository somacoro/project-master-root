"""pw-dev-v19: U10 の走査（V19-7）、終了時の照合と最終の manifest（V19-9）。研究 API を使わない。v18 の作り方（spatial_step2_pw_v18_end.py）と同じ。

  u10      … v19 の run（出力・状態・模擬台帳・進捗・再開の記録・検査記録・画像の名前）・条件書・作り直した送信本文相当・コードの走査。評価側の保存先（evaluator_only）は除く。
             境界の対照（禁止情報をわざと混ぜた場面）の保存物の一致は、宣言した対照のファイルに限って既知として登録し、それ以外の一致を未知とする
  endcheck … 旧コード・旧結果・凍結・条件書・台帳の不変、リンク、単体テスト、U10 の最終走査、git の除外
  manifest … 最終の manifest（最後に 1 回）
"""
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w15 import u10_15 as U10  # noqa: E402
from plaza_backend.consensus_w16 import u10_16 as U16  # noqa: E402

V = M.V
ROOT, RUN19, OUT19, PROT = M.ROOT, M.RUN19, M.OUT19, M.PROT
FILES_E = M.FILES + (__file__,)
IMPL_E = "python-backend/analysis/spatial_step2_pw_v19_end.py"
RESULTS_DOC = "doc/research/spatial_consensus/step2_v2/pref_weights/v19/results_v19_2026-12-21.md"
DOCS19 = ("doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/research_plan.md", "doc/research/spatial_consensus/decisions_and_open_questions.md", "doc/research/spatial_consensus/experiments.md",
          "doc/thesis_draft/README.md", "doc/thesis_draft/sc_ch4_method_boundary.md", "doc/thesis_draft/sc_ch5_evaluation_method.md", "doc/thesis_draft/sc_ch6_discussion.md", "doc/thesis_draft/sc_ch7_conclusion.md")
EV_MARK18 = ["EV18" + "-", "private_image" + ":", "の私的資料（模擬"]                      # v18・v19 の模擬で使う評価側の人工の条件の識別値と、模擬の私的資料の目印
CONTROL_DIRS = ("fakecomm/F7_boundary/",)                       # 境界の対照（評価側の識別値を発話に混ぜた台本 leak）の保存物
TEST_SUITES = ("w19", "w18", "w16", "w15", "w14", "w13", "w13h2", "w12", "w11", "w10", "w10_move", "w10_surface")


def markers19():
    return M.markers() + EV_MARK18


def v19_code_files():
    return sorted((HERE.parent / "plaza_backend" / "consensus_w19").glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v19*.py"))


def scopes(docs=False):
    mk_ = markers19()
    sc = {"v19_dev_run": U16.raw_scan(RUN19, mk_, exclude_parts=("evaluator_only",)),
          "v19_protocol_and_results": U16.raw_scan(OUT19, mk_, exclude_parts=("evaluator_only", "runs"), extra_files=[ROOT / p_ for p_ in (DOCS19 + (RESULTS_DOC,)) if docs and (ROOT / p_).exists()])}
    return mk_, sc


PHRASE18 = "評価側の" + "条件"            # 説明の語（評価側の条件という言い方）。条件の中身・識別値ではない。送信本文相当では禁止の語として検査する（body_scan）


def control_registry(hits, mk_=None):
    """既知として登録する一致: ① 宣言した境界の対照（禁止情報をわざと混ぜた場面）のファイルの中の一致、② 説明の語（PHRASE18）だけの一致。
    ② は、依頼の写し・条件書・結果の説明の文が『評価側の条件』という言い方を使うためで、条件の中身（識別値・しきい値・私的資料の文）の一致は含めない。どちらも検査の範囲からは外さない（生の走査に残る）。"""
    mk_ = mk_ or markers19()
    ph = mk_.index(PHRASE18) if PHRASE18 in mk_ else None
    reg = []
    for h in hits:
        rel = str(h["path"])
        if any(c in rel for c in CONTROL_DIRS) or (ph is not None and h.get("marker_index") == ph):
            reg.append({k: h.get(k) for k in ("path", "where", "marker_index", "file_sha256", "value_sha256")})
    return reg


def code_registry(hits):
    """評価側のスクリプト（spatial_step2_pw_v18_ev.py）が班の資料の置き場を読む行だけを既知とする（V18-6 の評価側の部分。読んだ文は evaluator_only にだけ置く）。"""
    return [h for h in hits if h["file"] in ("spatial_step2_pw_v19_ev.py", "spatial_step2_pw_v19_run.py") and h["token_index"] == 0]


def body_scan(mk_):
    """最終送信予定本文（V19-6 の全ての場面の全ての呼び出しを、保存した状態から作り直す）に目印がないか。本文は保存しない（件数だけ）。
    本人役の本文は自分の模擬の私的資料を含むので、私的資料の目印は公開の部分（利用者側の本文の public）と、I′・FH の本文に当てる。"""
    import spatial_step2_pw_v19_run as RUN
    from plaza_backend.consensus_w13 import fh13 as FH13
    from plaza_backend.consensus_w16 import iprime16 as IP16
    from plaza_backend.consensus_w19 import runner19 as RN19
    n, n_all_ok = 0, True
    rd = RUN19 / "runner"
    groups = sorted({p.name.rsplit("_", 2)[0] for p in (rd / "states").glob("*_state.json")})
    for p in sorted((rd / "states").glob("*_state.json")):
        g, m = p.name[:-len("_state.json")].rsplit("_", 1)
        rows, s = RUN.rebuild19(rd, g, m)
        n_all_ok &= all(r["final_sha_same_as_run"] and r["bound_same_as_run"] for r in rows)
        n += len(rows)
    mats = [IP16.SYSTEM_PROMPT16, FH13.CONTRACT, RN19.PERSONA_PROMPT19, json.dumps(RN19.OUTPUT_SPEC19, ensure_ascii=False), json.dumps(RUN.R18.env18()["public_scene"], ensure_ascii=False), json.dumps(RUN.R18.env18()["vocab15"], ensure_ascii=False, default=str)]
    for p in sorted((rd / "states").glob("*_state.json")):
        s = json.loads(p.read_text(encoding="utf-8"))
        mats.append(json.dumps([{k: u.get(k) for k in ("person", "text", "reaction_choice", "reaction_to")} for u in s["utterances"]], ensure_ascii=False))
        mats.append(json.dumps([{k: q.get(k) for k in ("proposal_id", "kind", "valid", "ops", "layout", "public_changes", "public_quantities")} for q in s["proposals"]], ensure_ascii=False, default=str))
    ev_only = [w for w in EV_MARK18[:1] + ["評価側の条件", "evaluator" + "_only"] if any(w in t for t in mats)]
    n_hit = 0
    for t in mats:
        n_hit += len(U10.scan_text(t, [x for x in mk_ if x not in EV_MARK18[1:]]))
    return {"n_rebuilt_calls": n, "rebuilt_sha_all_same": n_all_ok, "n_materials": len(mats), "n_marker_hits_in_materials": n_hit, "evaluator_words_in_materials": len(ev_only), "n_dialogue_states": len(list((rd / "states").glob("*_state.json"))),
            "final_body": "作り直した最終送信予定本文のハッシュと入力の上界が、実行時の記録と全て同じ"}


def code_checks():
    names, chits, net = U16.code_scan(v19_code_files())
    env_pat = re.compile("|".join([r"os\." + r"environ\[[\"'](?!PLAZA_)", r"getenv\([\"'](?!PLAZA_)", "load_" + "dotenv", r"[\"']\." + r"env[\"']"]))
    reads_env = [f_.name for f_ in v19_code_files() if env_pat.search(f_.read_text(encoding="utf-8"))]
    real_tr = re.compile("|".join(["ApprovalGated" + "ChatTransport\\(", r"\bOpen" + r"AI\(", r"llm_client\.(?:chat|complete|create_client)\(", "PLAZA_STEP2_" + r"REAL_API[\"']\s*\]\s*="]))
    real_tr_files = [f_.name for f_ in v19_code_files() if real_tr.search(f_.read_text(encoding="utf-8"))]
    return {"files": names, "hits": chits, "network_imports": net, "reads_env_or_dotenv": reads_env, "real_transport_created": real_tr_files}


def u10_run(docs=False):
    mk_, sc = scopes(docs=docs)
    regs = {k: control_registry(v["hits"], mk_) for k, v in sc.items()}
    adj = {k: U16.adjudicate(v["hits"], regs[k]) for k, v in sc.items()}
    return mk_, sc, regs, adj


U10_COND = {
    "purpose": "U10 と既存の情報境界が v19 の保存物・送信本文相当・コードで保たれていることを確かめる（生の走査と判断を分ける）",
    "scope": ["v19 の run（出力・対話の状態・模擬台帳・呼び出しの記録・進捗・再開の記録・検査記録・画像のファイル名。評価側の保存先を除く）", "v19 の条件書・結果の保存先（評価側を除く）", "作り直した送信本文相当と、その材料（公開の発話・提案・通知・数量・固定の指示文・公開の語彙）",
              "v19 のコード（秘密情報の語・通信のモジュールの読み込み・実際の送信口の作成・鍵の環境変数の読み取り）"],
    "markers": "v17 までの目印（理想図・本人の資料・評価側の識別子の接頭辞）＋ v19 の評価側の人工の条件の識別値と模擬の私的資料の目印",
    "declared_controls": "境界の対照（禁止情報をわざと混ぜた場面: fakecomm/base の bd_*・leak）の保存物の中の一致は、宣言した対照のファイルに限り既知として登録する。検査の範囲からは外さない",
    "criteria": ["負例で走査が止まる（全ての形式を検出）", "区分ごとの負例は検出し、正常例は検出しない", "v19 の run に未知の一致がない（宣言した対照のファイルの一致だけが既知）", "v19 の条件書・結果の保存先に未知の一致がない",
                 "送信本文相当の材料に目印・評価側の語がなく、作り直した入力は実行時の入力と同じ", "画像のファイル名に目印がない", "v19 のコードに秘密情報の語がなく、鍵の環境変数・dotenv を読まず、実際の送信口を作らない",
                 "検査記録・進捗に目印の文字列がない（v14 の検査記録への混入の再発なし。書いた後の再走査を含む）", "API の台帳が開始時と同じ"],
}


def cmd_u10(a):
    M.conditions("V19-7_u10", U10_COND)
    t0 = time.time()
    crit = {}
    mk_, sc, regs, adj = u10_run()
    neg = U10.negative_selftest(mk_)
    bs = body_scan(mk_)
    cc = code_checks()
    adjc = U16.adjudicate_code(cc["hits"], code_registry(cc["hits"]))
    raw = {"run_id": M.RUN_ID, "kind": "u10_raw_scan（生の走査。目印の文字列は含めない。判断は u10_adjudication）", "saved_at": M.now(), "n_markers": len(mk_),
           "scans": {k: {kk: v[kk] for kk in ("n_files_scanned", "n_hits", "excluded_parts")} | {"files_with_hits": [M.rel_root(x) for x in v["files_with_hits"]], "hits": [dict(h, path=M.rel_root(h["path"])) for h in v["hits"]]} for k, v in sc.items()},
           "send_body_equivalents": bs, "code": {"files": cc["files"], "hits": cc["hits"], "network_imports": cc["network_imports"]}}
    rel_raw, _ = M.save_result("verification/u10_raw_scan.json", raw)
    imgs = [p for p in RUN19.rglob("*.png") if "evaluator_only" not in p.parts]
    img_hits = sum(1 for p in imgs if U10.scan_text(str(p.relative_to(RUN19)), mk_))
    samples = {"send_body": ("request.json", json.dumps({"role": "I", "utterance": "中央に広い芝生がほしいです。"}, ensure_ascii=False)), "input_source": ("inputs.json", (PROT / "conditions" / "V19-6_runner.json").read_text(encoding="utf-8")),
               "saved_response": ("ledger.jsonl", (RUN19 / "runner" / "ledgers" / "S1_real.jsonl").read_text(encoding="utf-8").splitlines()[1] + "\n"), "progress": ("progress.json", M.PROGRESS.read_text(encoding="utf-8")),
               "exception": ("error.json", json.dumps({"unit": "V19-x", "error": "StopRun: ledger_mismatch"}, ensure_ascii=False)), "resume_record": ("RESUME.md", (RUN19 / "RESUME.md").read_text(encoding="utf-8")),
               "check_record": ("v7_fake.json", (RUN19 / "v7" / "v7_fake.json").read_text(encoding="utf-8"))}
    mk_content = [m for m in mk_ if m != PHRASE18]                # 区分ごとの確認は、中身の目印（私的資料・識別値）で行う。説明の語は正常な検査記録・条件書にも出る
    cat = U16.category_selftest(mk_content, samples)
    ph_i = mk_.index(PHRASE18)
    n_phrase = {k: sum(1 for h in v["hits"] if h.get("marker_index") == ph_i) for k, v in sc.items()}
    n_ctrl_only = {k: sum(1 for h in v["hits"] if h.get("marker_index") != ph_i and any(c in str(h["path"]) for c in CONTROL_DIRS)) for k, v in sc.items()}
    led = ROOT / "python-backend/data/api_ledger.jsonl"
    st0 = V.load(PROT / "start_state_pw_v19.json")
    n_ctrl = {k: len(regs[k]) for k in regs}
    allowed_net = {"runner18.py": [], }
    crit["負例で走査が止まる（全ての形式を検出）"] = neg["ok"]
    crit["区分ごとの負例は検出し、正常例は検出しない"] = cat["ok"]
    crit["v19 の run に未知の一致がない（宣言した対照のファイルの一致だけが既知）"] = not adj["v19_dev_run"]["unknown"]
    crit["v19 の条件書・結果の保存先に未知の一致がない"] = not adj["v19_protocol_and_results"]["unknown"]
    crit["送信本文相当の材料に目印・評価側の語がなく、作り直した入力は実行時の入力と同じ"] = bs["n_marker_hits_in_materials"] == 0 and bs["evaluator_words_in_materials"] == 0 and bs["rebuilt_sha_all_same"]
    crit["画像のファイル名に目印がない"] = img_hits == 0 and len(imgs) > 0
    crit["v19 のコードに秘密情報の語がなく、鍵の環境変数・dotenv を読まず、実際の送信口を作らない"] = not adjc["unknown"] and not cc["reads_env_or_dotenv"] and not cc["real_transport_created"]
    adjr = {"run_id": M.RUN_ID, "kind": "u10_adjudication（生の走査に対する判断。件数・位置・安全な識別子だけ）", "saved_at": M.now(), "raw_scan": f"runs/{M.RUN_ID}/{rel_raw}", "negative_selftest": {"ok": neg["ok"], "n_forms": neg.get("n_forms")},
            "category_selftest": cat, "scans": {k: {"known_declared_controls": len(v["known"]), "unknown": v["unknown"], "registry_unmatched": len(v["registry_unmatched"])} for k, v in adj.items()},
            "declared_control_files": sorted({M.rel_root(r["path"]) for k in regs for r in regs[k] if any(c in str(r["path"]) for c in CONTROL_DIRS)}), "images": {"n": len(imgs), "name_hits": img_hits},
            "known_breakdown": {"descriptive_phrase_hits": n_phrase, "declared_control_hits_other_markers": n_ctrl_only,
                                "phrase_rule": "説明の語（評価側の条件という言い方）だけの一致は既知とする。依頼の写し・条件書・結果の説明の文がこの言い方を使うため。条件の中身（識別値・私的資料の文）の一致は未知として残る。送信本文相当ではこの語も禁止の語として検査し 0 件"},
            "code_known": [{k: h[k] for k in ("file", "lineno", "token_index")} for h in code_registry(cc["hits"])],
            "code": {"unknown": adjc["unknown"], "network_imports": cc["network_imports"], "reads_env_or_dotenv": cc["reads_env_or_dotenv"], "real_transport_created": cc["real_transport_created"]}, "send_body_equivalents": bs}
    rel_adj, _ = M.save_result("verification/u10_adjudication.json", adjr)
    mk2, sc2, regs2, adj2 = u10_run()
    resc = {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（検査記録を書いた後の再走査）", "saved_at": M.now(), "after": [rel_raw, rel_adj],
            "scans": {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"], "unknown": adj2[k]["unknown"]} for k, v in sc2.items()}, "ok": all(not v["unknown"] for v in adj2.values())}
    M.save_result("verification/u10_rescan_after_write.json", resc)
    rec_txt = (RUN19 / rel_raw).read_text(encoding="utf-8") + (RUN19 / rel_adj).read_text(encoding="utf-8") + M.PROGRESS.read_text(encoding="utf-8")
    crit["検査記録・進捗に目印の文字列がない（v14 の検査記録への混入の再発なし。書いた後の再走査を含む）"] = resc["ok"] and not U10.scan_text(rec_txt, mk_content)
    crit["API の台帳が開始時と同じ"] = V.file_sha(led) == st0["ledger"]["sha256"]
    EV = M.EVAL_DIR / "u10"
    EV.mkdir(parents=True, exist_ok=True)
    V.jdump(EV / "u10_v19_detail.json", {"markers": mk_, "hits": {k: v["hits"] for k, v in sc.items()}, "registry": regs, "code_hits": cc["hits"]})
    M.save_result("verification/u10_criteria.json", {"run_id": M.RUN_ID, "kind": "u10_criteria", "saved_at": M.now(), "criteria": crit, "all_criteria_met": all(crit.values()), "n_declared_control_hits": n_ctrl, "sec": round(time.time() - t0, 1)})
    M.progress_update("V19-7_send", None, u10={"criteria_ok": sum(1 for v in crit.values() if v), "criteria_n": len(crit), "outputs": [f"runs/{M.RUN_ID}/{rel_raw}", f"runs/{M.RUN_ID}/{rel_adj}", f"runs/{M.RUN_ID}/verification/u10_rescan_after_write.json"]})
    M.show(crit)
    print(json.dumps({k: {"files": v["n_files_scanned"], "hits": v["n_hits"], "known": len(adj[k]["known"]), "unknown": len(adj[k]["unknown"])} for k, v in sc.items()}, ensure_ascii=False), bs, cc["network_imports"], cc["real_transport_created"])
    if adj["v19_dev_run"]["unknown"]:
        print(json.dumps(adj["v19_dev_run"]["unknown"][:8], ensure_ascii=False, default=str)[:1200])


# ==================================================================================== 終了時の照合・manifest
def _links(md_path):
    p = ROOT / md_path
    if not p.exists():
        return {"missing_doc": True, "broken": [md_path]}
    txt = p.read_text(encoding="utf-8")
    bad = []
    for m in re.finditer(r"\]\(([^)\s]+)\)", txt):
        tgt = m.group(1)
        if tgt.startswith(("http://", "https://", "mailto:")):
            continue
        path, _, anchor = tgt.partition("#")
        f = (p.parent / path).resolve() if path else p
        if not f.exists():
            bad.append(tgt)
            continue
        if anchor and f.suffix == ".md":
            t2 = f.read_text(encoding="utf-8")
            if f'id="{anchor}"' in t2 or f"id='{anchor}'" in t2:
                continue
            heads = {re.sub(r"[^\w\- ]", "", unicodedata.normalize("NFKC", h).lower()).strip().replace(" ", "-") for h in re.findall(r"^#+\s+(.*)$", t2, re.M)}
            if anchor.lower() not in heads:
                bad.append(tgt)
    return {"n_links": len(re.findall(r"\]\(([^)\s]+)\)", txt)), "broken": bad}


def _run_tests():
    out = {}
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)
    for t in TEST_SUITES:
        r = subprocess.run([sys.executable, "-m", "unittest", f"tests.test_spatial_step2_pw_{t}"], capture_output=True, text=True, cwd=HERE.parent, env=env)
        txt = r.stdout + r.stderr
        m = re.search(r"Ran (\d+) tests?", txt)
        out[t] = {"ran": int(m.group(1)) if m else None, "ok": r.returncode == 0 and "\nOK" in txt, "returncode": r.returncode, "tail": txt[-300:] if r.returncode else None}
    return out


def cmd_endcheck(a):
    M.progress_update("V19-8_docs", "done", outputs=[{"path": RESULTS_DOC}] + [{"path": p_} for p_ in DOCS19], running=None, error=None,
                      resume={"position": "完了（文書の編集）。直す時は文書を編集し、endcheck と manifest をやり直す", "command": "（文書の編集）"}, changed_files=[RESULTS_DOC] + list(DOCS19))
    with M.Unit("V19-9_verify", files=FILES_E, impl_files=(IMPL_E,), implemented="終了時の照合（開始時のコード・入力・台帳・v18 の manifest と保全表・リンク・単体テスト・U10 の最終走査・git の除外）") as u:
        t0 = time.time()
        ss = V.load(PROT / "start_state_pw_v19.json")
        sha = lambda rel_: V.file_sha(ROOT / rel_) if (ROOT / rel_).exists() else None  # noqa: E731
        code_changed = [p for p, h in ss["code_sha256"].items() if sha(p) != h]
        input_changed = [p for p, h in ss["input_sha256"].items() if sha(p) != h]
        docs_changed = sorted(p for p, h in ss["docs_at_start"].items() if sha(p) != (h.get("sha256") if isinstance(h, dict) else h))
        led = ROOT / "python-backend/data/api_ledger.jsonl"
        led_now = {"rows": sum(1 for ln in open(led, encoding="utf-8") if ln.strip()), "sha256": V.file_sha(led)}
        v18m = ss["v18_manifest_vs_now"]
        v18_same = V.file_sha(ROOT / v18m["manifest"]) == v18m["manifest_sha256"]
        supp_changed = [p for p, h in ss["v18_supplement"].items() if sha(p) != h]
        links = {d_: _links(d_) for d_ in DOCS19 + (RESULTS_DOC,)}
        broken = {d_: v["broken"] for d_, v in links.items() if v.get("broken")}
        tests = _run_tests()
        mk_, sc, regs, adj = u10_run(docs=True)
        cc = code_checks()
        adjc = U16.adjudicate_code(cc["hits"], code_registry(cc["hits"]))
        u10ok = all(not v["unknown"] for v in adj.values()) and not adjc["unknown"]
        new_files = sorted([p for r_ in (HERE.parent / "plaza_backend/consensus_w19", OUT19) for p in r_.rglob("*") if p.is_file() and "__pycache__" not in p.parts] + [p for p in v19_code_files() if "consensus_w19" not in str(p)]
                           + [HERE.parent / "tests" / "test_spatial_step2_pw_w19.py"])
        new_files = [p for p in new_files if p.exists()]
        rels = [str(p.relative_to(ROOT)) for p in new_files]
        ign = subprocess.run(["git", "check-ignore", "--stdin"], input="\n".join(rels), capture_output=True, text=True, cwd=ROOT).stdout.split()
        big = [r_ for r_, p in zip(rels, new_files) if p.stat().st_size > 5_000_000]
        crit = {f"開始時にあった v18 以前のコード（{len(ss['code_sha256'])} ファイル）が変わっていない": not code_changed,
                f"開始時にあった v18 以前の run・実応答・条件書・結果・凍結・事後変更記録（入力 {len(ss['input_sha256'])} ファイル）が変わっていない": not input_changed,
                "v18 の manifest と、v18 終了後の圧縮保全表・事後集計（supplement）が開始時と同じ": v18_same and not supp_changed,
                "実際の API 台帳が開始時と同じ（行数・ハッシュ。v19 は研究 API を実行していない）": led_now["rows"] == ss["ledger"]["rows"] and led_now["sha256"] == ss["ledger"]["sha256"],
                "編集した文書と結果書のリンク先が存在する": not broken,
                f"単体テスト（v19 と旧版 {len(TEST_SUITES) - 1} 本）が全て通る": all(t["ok"] for t in tests.values()),
                "U10 の最終の走査: v19 の run・条件書と結果書・編集した正本と修論・コードに未知の一致がない": u10ok,
                "v19 の新しいファイルが git の除外に掛からない": not ign,
                "v19 の新しいファイルに 5 MB を超えるものがない（候補別の表は圧縮して分割）": not big}
        res_ = M.head("V19-9", "endcheck（終了時の照合）", files=FILES_E, results={
            "code_changed": code_changed, "input_changed": input_changed, "docs_changed_since_start": docs_changed, "ledger": dict(led_now, rows_start=ss["ledger"]["rows"]), "v18_manifest_same": v18_same, "v18_supplement_changed": supp_changed,
            "links": {d_: {"n_links": v.get("n_links"), "n_broken": len(v.get("broken") or [])} for d_, v in links.items()}, "broken_links": broken, "tests": tests,
            "u10_final": {"scan": {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"], "known_declared_controls": len(adj[k]["known"]), "unknown": adj[k]["unknown"]} for k, v in sc.items()}, "code_unknown": adjc["unknown"], "ok": u10ok},
            "git_ignored_new_files": ign, "large_files_over_5MB": big, "n_new_files": len(new_files)}, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
            note="docs_changed_since_start は今回の編集とメインチャットの並行の編集を含みうる。最終の manifest は manifest コマンドで最後に作る")
        p_end = u.save("verification/endcheck_v19.json", res_)
        mk2, sc2, regs2, adj2 = u10_run()
        u.save("verification/u10_rescan_after_endcheck.json", {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（終了時の照合の記録を書いた後の再走査）", "saved_at": M.now(), "after": M.rel_root(p_end),
                                                               "scans": {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"], "unknown": adj2[k]["unknown"]} for k, v in sc2.items()}, "ok": all(not v["unknown"] for v in adj2.values())})
        crit["終了時の照合の記録を書いた後の再走査でも未知の一致がない（結果を保存）"] = all(not v["unknown"] for v in adj2.values())
        u.criteria = crit
        u.findings = [f"コードの変更 {len(code_changed)}・入力の変更 {len(input_changed)}・台帳 {led_now['rows']} 行（開始時 {ss['ledger']['rows']}）・壊れたリンク {sum(len(v) for v in broken.values())}・"
                      f"テスト {sum(t['ran'] or 0 for t in tests.values())} 件（全て通過 {all(t['ok'] for t in tests.values())}）・U10 {u10ok}・git の除外 {len(ign)}・5MB 超 {len(big)}"]
    M.show(crit)
    print(json.dumps({"docs_changed": docs_changed, "broken": broken, "tests": {k: (v["ran"], v["ok"]) for k, v in tests.items()}, "ignored": ign, "big": big, "ledger": led_now}, ensure_ascii=False)[:2500])


def cmd_manifest(a):
    """最終の manifest（最後に 1 回）。進捗・再開の手引きを先に確定し、その後に manifest を書く。manifest 自身と、その後の U10 の再走査の記録は含めない。"""
    d = M.progress_load()
    not_done = [n for n in d["order"] if n != "V19-9_verify" and d["units"].get(n, {}).get("status") != "done"]
    if not_done:
        raise SystemExit(f"未完了の作業単位がある: {not_done}")
    after_name = "verification/u10_after_manifest.json"
    M.progress_update("V19-9_verify", "done", manifest={"path": f"runs/{M.RUN_ID}/manifest.json（同じ内容なら上書きしない・違えば *.rerunN.json）", "written_after": [f"runs/{M.RUN_ID}/{after_name}"],
                                                       "rule": "manifest は進捗・再開の手引き・結果書の確定の後に作る。manifest 自身と、その後の U10 の再走査の記録は含めない"},
                      resume={"position": "完了（最後の書き込みは manifest と、その後の U10 の再走査の記録）。作り直す時は endcheck → manifest の順", "command": next(x[3] for x in M.UNITS if x[0] == "V19-9_verify")})
    M.write_resume()
    roots = [HERE.parent / "plaza_backend/consensus_w19", OUT19]
    skip = lambda p: (p.name.startswith("manifest") and p.parent == RUN19) or p.name in (".progress.lock",) or "__pycache__" in p.parts or p == RUN19 / after_name or p.name.endswith(".tmp")  # noqa: E731
    files = sorted([p for r_ in roots for p in r_.rglob("*") if p.is_file() and not skip(p)] + [p for p in v19_code_files() if "consensus_w19" not in str(p)]
                   + [p for p in (HERE.parent / "tests" / "test_spatial_step2_pw_w19.py",) if p.exists()] + [ROOT / p_ for p_ in DOCS19 + (RESULTS_DOC,) if (ROOT / p_).exists() and not str(ROOT / p_).startswith(str(OUT19))])
    man = {"run_id": M.RUN_ID, "created_at": M.now(), "n_files": len(files),
           "rule": "v19 で作った・変えたコード・条件・出力・文書（評価側の保存先はパスとハッシュだけ）。manifest 自身と written_after は含めない。空の .progress.lock は除く", "written_after": [f"runs/{M.RUN_ID}/{after_name}"],
           "files": [{"path": str(p.relative_to(ROOT)), "sha256": V.file_sha(p), "bytes": p.stat().st_size} for p in files]}
    mrel, mhow = M.save_result("manifest.json", man)
    mk_, sc, regs, adj = u10_run()
    q = RUN19 / after_name
    if q.exists():
        q = q.with_name(f"{q.stem}.rerun{len(list(q.parent.glob('u10_after_manifest*.json')))}{q.suffix}")
    V.jdump(q, {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（最終の manifest の後の再走査）", "saved_at": M.now(), "after": mrel,
                "scans": {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"], "unknown": adj[k]["unknown"]} for k, v in sc.items()}, "ok": all(not v["unknown"] for v in adj.values())})
    print(mrel, mhow, len(files), "u10_after_manifest ok:", all(not v["unknown"] for v in adj.values()), q.name)


COMMANDS = {"u10": cmd_u10, "endcheck": cmd_endcheck, "manifest": cmd_manifest}
