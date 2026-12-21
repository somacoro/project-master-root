"""pw-dev-v20: U10 の走査（V20-7）、本比較に進めるかの判定の整理（V20-8）、終了時の照合と最終の manifest（V20-10）。研究 API を使わない。v19 の作り方（spatial_step2_pw_v19_end.py）と同じ。

  u10      … v20 の run（出力・状態・記録・進捗・再開の記録・検査記録・画像の名前・偽通信の記録の圧縮ファイルの中身）・条件書・送信本文の材料・コードの走査。評価側の保存先（evaluator_only）は除く。
             目印は v19 までの目印 ＋ 評価側の模擬の条件の識別値 ＋ 班の資料の説明文（1〜7 班。本文そのもの）。境界の違反対照（V1〜V6）の記録の中の一致だけを既知として登録する
  judge    … V20-8: 項目ごとに、実装・局所確認・実支援経路への統合確認・無送信の比較・実 LLM でしか分からないこと・判断待ちに分ける
  endcheck … 旧コード・旧結果・凍結・条件書・台帳の不変、リンク、単体テスト、U10 の最終走査、git の除外
  manifest … 最終の manifest（最後に 1 回）
"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20 as M  # noqa: E402
import spatial_step2_pw_v19_end as E19  # noqa: E402  読むだけ（リンクの検査・テストの実行の部品）

sys.argv = _ARGV
from plaza_backend.consensus_w15 import u10_15 as U10  # noqa: E402
from plaza_backend.consensus_w16 import u10_16 as U16  # noqa: E402

V = M.V
ROOT, RUN20, OUT20, PROT = M.ROOT, M.RUN20, M.OUT20, M.PROT
FILES_E = M.FILES + (__file__,)
IMPL_E = "python-backend/analysis/spatial_step2_pw_v20_end.py"
RESULTS_DOC = "doc/research/spatial_consensus/step2_v2/pref_weights/v20/results_v20_2026-12-22.md"
DOCS20 = ("doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/research_plan.md", "doc/research/spatial_consensus/decisions_and_open_questions.md", "doc/research/spatial_consensus/experiments.md",
          "doc/thesis_draft/README.md", "doc/thesis_draft/sc_ch4_method_boundary.md", "doc/thesis_draft/sc_ch5_evaluation_method.md", "doc/thesis_draft/sc_ch6_discussion.md")
EV_MARK18 = E19.EV_MARK18
COND_IDS = [f"{p}-" + f"c{i}" for p in ("X", "Y") for i in (1, 2)]            # 評価側の模擬の条件の識別値（語を分けて組み立てる）
GROUP_DIR = "doc/ideal" + "_image/sakaiminami"
ARCHIVE = RUN20 / "v7" / "v7_fakecomm_records.tar.xz"
CONTROL_MEMBERS = ("V1_swap_figure/", "V2_eval_id_in_utterance/", "V3_other_private_in_public/", "V3b_unrelated_group_private/", "V4_file_name/", "V5_method_name/", "V6_eval_only_criteria/")
TEST_SUITES = ("w20", "w19", "w18", "w16", "w15", "w14", "w13", "w13h2", "w12", "w11", "w10", "w10_move", "w10_surface")
PHRASE18 = E19.PHRASE18


def group_descriptions():
    out = []
    for g in range(1, 8):
        p = ROOT / GROUP_DIR / f"group{g}.json"
        if p.exists():
            d = V.load(p).get("description") or ""
            if d:
                out.append(d)
    return out


def markers20():
    return M.markers() + EV_MARK18 + COND_IDS + group_descriptions()


def v20_code_files():
    return sorted((HERE.parent / "plaza_backend" / "consensus_w20").glob("*.py")) + sorted(HERE.glob("spatial_step2_pw_v20*.py")) + [p for p in (HERE.parent / "tests" / "test_spatial_step2_pw_w20.py",) if p.exists()]


def _extract_archive(tmp):
    if not ARCHIVE.exists():
        return None
    with tarfile.open(ARCHIVE, "r:xz") as tf:
        for m in tf.getmembers():
            if m.isfile() and not m.name.startswith(("/", "..")) and ".." not in Path(m.name).parts:
                dst = Path(tmp) / m.name
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(tf.extractfile(m).read())
    return Path(tmp)


def _head_json(p, n=20):
    d = V.load(p)
    if isinstance(d, dict):
        d = {k: (v[:n] if isinstance(v, list) else v) for k, v in list(d.items())[:n]}
    elif isinstance(d, list):
        d = d[:n]
    return json.dumps(d, ensure_ascii=False)


def _arel(x, tmp):
    x = Path(x)
    return str(x.resolve().relative_to(Path(tmp).resolve())) if x.is_absolute() else str(x)


def scopes(docs=False):
    mk_ = markers20()
    sc = {"v20_dev_run": U16.raw_scan(RUN20, mk_, exclude_parts=("evaluator_only",)),
          "v20_protocol_and_results": U16.raw_scan(OUT20, mk_, exclude_parts=("evaluator_only", "runs"), extra_files=[ROOT / p_ for p_ in (DOCS20 + (RESULTS_DOC,)) if docs and (ROOT / p_).exists()])}
    with tempfile.TemporaryDirectory(dir=os.environ.get("PW20_TMP") or None) as tmp:
        root = _extract_archive(tmp)
        if root is not None:
            r = U16.raw_scan(root, mk_, exclude_parts=())
            for h in r["hits"]:
                h["path"] = "v7_fakecomm_records.tar.xz!" + _arel(h["path"], tmp)
            r["files_with_hits"] = ["v7_fakecomm_records.tar.xz!" + _arel(x, tmp) for x in r["files_with_hits"]]
            sc["v20_fakecomm_archive_members"] = r
    return mk_, sc


def control_registry(hits, mk_):
    """既知とする一致: ① 違反対照（V1〜V6）の記録の中の一致、② 説明の語（評価側の条件という言い方）だけの一致。検査の範囲からは外さない。"""
    ph = mk_.index(PHRASE18) if PHRASE18 in mk_ else None
    return [{k: h.get(k) for k in ("path", "where", "marker_index", "file_sha256", "value_sha256")} for h in hits
            if any(("!" + c) in str(h["path"]) for c in CONTROL_MEMBERS) or (ph is not None and h.get("marker_index") == ph)]


CODE_FLAG_LINE_SHA = "8550ca7c5e9df73e1ac9157a2a5b6e4e26253b0211d7930bd66591faac256bdc"   # spatial_step2_pw_v20_ver.py の参照経路の検査の行（行が変われば未知になる）
SNAPSHOT_NAMES = (".sources.json.gz", "sources_reconstructed.json.gz")


def code_copy_registry(hits, mk_):
    """（補足 PH20-8）条件を書く時に残したソースの写し（v20 で新設。protocol/conditions/*.sources.json.gz と V20-1 の復元したソース）の中の一致を、コードの写しとして既知にする。
    条件: 写しの中身が全て .py のファイルで、一致の位置がその .py の本文（または写し全体）であり、目印が班の資料の説明文ではない（説明文の一致は未知のまま止める）。
    コードの中の目印の定義・模擬の評価側の条件の識別値は、元のコードと同じ内容（コードの検査は code_checks）。"""
    n_code_side = len(mk_) - len(group_descriptions())
    reg, cache = [], {}
    for h in hits:
        pth = str(h["path"])
        if not pth.endswith(SNAPSHOT_NAMES) or h.get("marker_index") is None or h["marker_index"] >= n_code_side:
            continue
        fp = Path(pth) if Path(pth).is_absolute() else OUT20 / pth
        if fp not in cache:
            import gzip
            try:
                d = json.load(gzip.open(fp, "rt", encoding="utf-8"))
                cache[fp] = isinstance(d, dict) and bool(d) and all(re.search(r"\.py(?:@[0-9a-f]{16})?$", str(k)) for k in d), set(d) if isinstance(d, dict) else set()
            except Exception:  # noqa: BLE001
                cache[fp] = (False, set())
        only_py, keys = cache[fp]
        w = str(h.get("where"))
        if only_py and (w == "<raw>" or (w.startswith("$0.") and w[3:] in keys)):
            reg.append({k: h.get(k) for k in ("path", "where", "marker_index", "file_sha256", "value_sha256")})
    return reg


def code_registry(hits):
    """班の資料の置き場を読む評価側・本人役側の行（語を分けて組み立てた置き場の文字列）だけを既知とする。"""
    known = [h for h in hits if h["file"] in ("spatial_step2_pw_v20_env.py", "spatial_step2_pw_v20_dlg.py", "spatial_step2_pw_v20_ideal.py", "spatial_step2_pw_v20_send.py", "spatial_step2_pw_v20_end.py") and h["token_index"] == 0]
    # （補足 PH20-8）V20-1 の参照経路の検査が、開いたファイルの名前に班の資料の置き場の語があるかを調べる行（読むための行ではない）
    return known + [h for h in hits if h["file"] == "spatial_step2_pw_v20_ver.py" and h["token_index"] == 0 and h["line_sha256"] == CODE_FLAG_LINE_SHA]


def u10_run(docs=False):
    mk_, sc = scopes(docs=docs)
    regs = {k: control_registry(v["hits"], mk_) + code_copy_registry(v["hits"], mk_) for k, v in sc.items()}
    adj = {k: U16.adjudicate(v["hits"], regs[k]) for k, v in sc.items()}
    return mk_, sc, regs, adj


def code_checks():
    names, chits, net = U16.code_scan(v20_code_files())
    env_pat = re.compile("|".join([r"os\." + r"environ\[[\"'](?!PLAZA_)", r"getenv\([\"'](?!PLAZA_|PW20_)", "load_" + "dotenv", r"[\"']\." + r"env[\"']"]))
    reads_env = [f_.name for f_ in v20_code_files() if env_pat.search(f_.read_text(encoding="utf-8"))]
    real_tr = re.compile("|".join(["ApprovalGated" + "ChatTransport\\(", r"\bOpen" + r"AI\(", r"llm_client\.(?:chat|complete|create_client)\(", "PLAZA_STEP2_" + r"REAL_API[\"']\s*\]\s*=", r"_headers\(", r"http_fn\("]))
    real_tr_files = [f_.name for f_ in v20_code_files() if real_tr.search(f_.read_text(encoding="utf-8"))]
    return {"files": names, "hits": chits, "network_imports": net, "reads_env_or_dotenv": reads_env, "real_transport_created": real_tr_files}


def body_materials_scan(mk_):
    """送信本文の材料（固定の指示文・出力仕様・公開の場面と語彙）に目印・評価側の語がないか。実入力相当の本文そのものの検査は送信の前に行った（V20-7 の F1・R1・E1・E2 の全ての本文）。"""
    import spatial_step2_pw_v19_run as RUN
    from plaza_backend.consensus_w13 import fh13 as FH13
    from plaza_backend.consensus_w16 import iprime16 as IP16
    from plaza_backend.consensus_w19 import runner19 as RN19
    from plaza_backend.consensus_w20 import persona20 as P20
    mats = [IP16.SYSTEM_PROMPT16, FH13.CONTRACT, P20.PERSONA_PROMPT20, json.dumps(RN19.OUTPUT_SPEC19, ensure_ascii=False), json.dumps(RUN.R18.env18()["public_scene"], ensure_ascii=False), json.dumps(RUN.R18.env18()["vocab15"], ensure_ascii=False, default=str)]
    n_hit = sum(len(U10.scan_text(t, [x for x in mk_ if x not in EV_MARK18[1:]])) for t in mats)
    ev_words = [w for w in ["評価側の" + "条件", "evaluator" + "_only", "評価" + "専用"] + COND_IDS if any(w in t for t in mats)]
    v7 = V.load(RUN20 / "v7" / "v7_send.json")
    est = V.load(RUN20 / "v7" / "v7_estimate.json")
    return {"n_materials": len(mats), "n_marker_hits_in_materials": n_hit, "evaluator_words_in_materials": len(ev_words),
            "pre_send_scans": {"F1_bodies": v7["cases"]["F1_full"]["n_final_records"], "F1_all_ok": v7["criteria"][next(k for k in v7["criteria"] if "境界の検査が正常" in k and k.startswith("F1"))],
                               "estimate_all_ok": est["criteria"][next(iter(est["criteria"]))], "violation_controls_stopped": v7["criteria"][next(k for k in v7["criteria"] if k.startswith("違反対照"))]}}


U10_COND = {
    "purpose": "U10 と既存の情報境界が v20 の保存物・送信本文の材料・コードで保たれていることを確かめる（生の走査と判断を分ける）",
    "scope": ["v20 の run（出力・対話の状態・模擬台帳・呼び出しの記録・進捗・再開の記録・検査記録・画像のファイル名。評価側の保存先を除く）", "偽通信の記録の圧縮ファイルの中身（展開して走査）", "v20 の条件書・結果の保存先（評価側を除く）",
              "送信本文の材料（固定の指示文・出力仕様・公開の場面と語彙）。実入力相当の本文は送信の前の検査（V20-7）", "v20 のコード（秘密情報の語・通信のモジュールの読み込み・実際の送信口の作成・鍵の環境変数の読み取り）"],
    "markers": "v19 までの目印 ＋ 評価側の模擬の条件の識別値 ＋ 1〜7 班の資料の説明文（本文そのもの。記録には目印の番号とハッシュだけ）",
    "declared_controls": "偽通信の違反対照（V1〜V6）の記録の中の一致と、説明の語（評価側の条件という言い方）だけの一致を既知として登録する。検査の範囲からは外さない",
    "criteria": ["負例で走査が止まる（全ての形式を検出）", "区分ごとの負例は検出し、正常例は検出しない", "v20 の run に未知の一致がない", "偽通信の記録の圧縮ファイルの中身に未知の一致がない（違反対照の一致だけが既知）", "v20 の条件書・結果の保存先に未知の一致がない",
                 "送信本文の材料に目印・評価側の語がなく、実入力相当の本文の送信の前の検査が全て正常で、違反対照が全て止まった", "画像のファイル名に目印がない", "v20 のコードに秘密情報の語がなく、鍵の環境変数・dotenv を読まず、実際の送信口を作らない",
                 "検査記録・進捗に目印の文字列がない（書いた後の再走査を含む）", "API の台帳が開始時と同じ"],
}


def cmd_u10(a):
    M.conditions("V20-7_u10", U10_COND)
    t0 = time.time()
    crit = {}
    mk_, sc, regs, adj = u10_run()
    neg = U10.negative_selftest(mk_)
    bs = body_materials_scan(mk_)
    cc = code_checks()
    adjc = U16.adjudicate_code(cc["hits"], code_registry(cc["hits"]))
    raw = {"run_id": M.RUN_ID, "kind": "u10_raw_scan（生の走査。目印の文字列は含めない。判断は u10_adjudication）", "saved_at": M.now(), "n_markers": len(mk_),
           "scans": {k: {kk: v[kk] for kk in ("n_files_scanned", "n_hits", "excluded_parts")} | {"files_with_hits": [M.rel_root(x) if not str(x).startswith("v7_") else x for x in v["files_with_hits"]],
                                                                                                  "hits": [dict(h, path=M.rel_root(h["path"]) if not str(h["path"]).startswith("v7_") else h["path"]) for h in v["hits"]]} for k, v in sc.items()},
           "send_body_materials": bs, "code": {"files": cc["files"], "hits": cc["hits"], "network_imports": cc["network_imports"]}}
    rel_raw, _ = M.save_result("verification/u10_raw_scan.json", raw)
    imgs = [p for p in RUN20.rglob("*.png") if "evaluator_only" not in p.parts]
    img_hits = sum(1 for p in imgs if U10.scan_text(str(p.relative_to(RUN20)), mk_))
    samples = {"send_body": ("request.json", json.dumps({"role": "I", "utterance": "中央に広い芝生がほしいです。"}, ensure_ascii=False)), "input_source": ("inputs.json", (PROT / "conditions" / "V20-7_send.json").read_text(encoding="utf-8")),
               "saved_response": ("call_map.json", _head_json(RUN20 / "v7" / "v7_call_map_F1.json")), "progress": ("progress.json", M.PROGRESS.read_text(encoding="utf-8")),
               "exception": ("error.json", json.dumps({"unit": "V20-x", "error": "StopRun: ledger_mismatch"}, ensure_ascii=False)), "resume_record": ("RESUME.md", (RUN20 / "RESUME.md").read_text(encoding="utf-8") if (RUN20 / "RESUME.md").exists() else "# 再開"),
               "check_record": ("v7_send.json", (RUN20 / "v7" / "v7_send.json").read_text(encoding="utf-8"))}
    mk_content = [m for m in mk_ if m != PHRASE18]
    cat = U16.category_selftest(mk_content, samples)
    led = ROOT / "python-backend/data/api_ledger.jsonl"
    st0 = V.load(PROT / "start_state_pw_v20.json")
    crit["負例で走査が止まる（全ての形式を検出）"] = neg["ok"]
    crit["区分ごとの負例は検出し、正常例は検出しない"] = cat["ok"]
    crit["v20 の run に未知の一致がない"] = not adj["v20_dev_run"]["unknown"]
    crit["偽通信の記録の圧縮ファイルの中身に未知の一致がない（違反対照の一致だけが既知）"] = "v20_fakecomm_archive_members" in adj and not adj["v20_fakecomm_archive_members"]["unknown"]
    crit["v20 の条件書・結果の保存先に未知の一致がない"] = not adj["v20_protocol_and_results"]["unknown"]
    crit["送信本文の材料に目印・評価側の語がなく、実入力相当の本文の送信の前の検査が全て正常で、違反対照が全て止まった"] = (bs["n_marker_hits_in_materials"] == 0 and bs["evaluator_words_in_materials"] == 0 and bs["pre_send_scans"]["F1_all_ok"]
                                                                                   and bs["pre_send_scans"]["estimate_all_ok"] and bs["pre_send_scans"]["violation_controls_stopped"])
    crit["画像のファイル名に目印がない"] = img_hits == 0
    crit["v20 のコードに秘密情報の語がなく、鍵の環境変数・dotenv を読まず、実際の送信口を作らない"] = not adjc["unknown"] and not cc["reads_env_or_dotenv"] and not cc["real_transport_created"]
    adjr = {"run_id": M.RUN_ID, "kind": "u10_adjudication（生の走査に対する判断。件数・位置・安全な識別子だけ）", "saved_at": M.now(), "raw_scan": f"runs/{M.RUN_ID}/{rel_raw}", "negative_selftest": {"ok": neg["ok"], "n_forms": neg.get("n_forms")},
            "category_selftest": cat, "scans": {k: {"known_declared_controls": len(v["known"]), "unknown": v["unknown"], "registry_unmatched": len(v["registry_unmatched"])} for k, v in adj.items()},
            "images": {"n": len(imgs), "name_hits": img_hits}, "code_known": [{k: h[k] for k in ("file", "lineno", "token_index")} for h in code_registry(cc["hits"])],
            "code": {"unknown": adjc["unknown"], "network_imports": cc["network_imports"], "reads_env_or_dotenv": cc["reads_env_or_dotenv"], "real_transport_created": cc["real_transport_created"]}, "send_body_materials": bs,
            "markers_note": "目印は v19 までの目印・評価側の模擬の条件の識別値・1〜7 班の説明文。評価側の保存先には目印のハッシュだけを置く"}
    rel_adj, _ = M.save_result("verification/u10_adjudication.json", adjr)
    mk2, sc2, regs2, adj2 = u10_run()
    resc = {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（検査記録を書いた後の再走査）", "saved_at": M.now(), "after": [rel_raw, rel_adj],
            "scans": {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"], "unknown": adj2[k]["unknown"]} for k, v in sc2.items()}, "ok": all(not v["unknown"] for v in adj2.values())}
    M.save_result("verification/u10_rescan_after_write.json", resc)
    rec_txt = (RUN20 / rel_raw).read_text(encoding="utf-8") + (RUN20 / rel_adj).read_text(encoding="utf-8") + M.PROGRESS.read_text(encoding="utf-8")
    crit["検査記録・進捗に目印の文字列がない（書いた後の再走査を含む）"] = resc["ok"] and not U10.scan_text(rec_txt, mk_content)
    crit["API の台帳が開始時と同じ"] = V.file_sha(led) == st0["ledger"]["sha256"]
    EV = M.EVAL_DIR / "u10"
    EV.mkdir(parents=True, exist_ok=True)
    V.jdump(EV / "u10_v20_detail.json", {"marker_sha256": [hashlib.sha256(m.encode("utf-8")).hexdigest()[:16] for m in mk_], "hits": {k: v["hits"] for k, v in sc.items()}, "registry": regs, "code_hits": cc["hits"]})
    M.save_result("verification/u10_criteria.json", {"run_id": M.RUN_ID, "kind": "u10_criteria", "saved_at": M.now(), "criteria": crit, "all_criteria_met": all(crit.values()), "n_declared_control_hits": {k: len(v) for k, v in regs.items()}, "sec": round(time.time() - t0, 1)})
    M.progress_update("V20-7_send", None, u10={"criteria_ok": sum(1 for v in crit.values() if v), "criteria_n": len(crit), "outputs": [f"runs/{M.RUN_ID}/{rel_raw}", f"runs/{M.RUN_ID}/{rel_adj}", f"runs/{M.RUN_ID}/verification/u10_rescan_after_write.json"]})
    M.show(crit)
    print(json.dumps({k: {"files": v["n_files_scanned"], "hits": v["n_hits"], "known": len(adj[k]["known"]), "unknown": len(adj[k]["unknown"])} for k, v in sc.items()}, ensure_ascii=False), bs, cc["network_imports"], cc["real_transport_created"], cc["reads_env_or_dotenv"])
    for k in adj:
        if adj[k]["unknown"]:
            print(k, json.dumps(adj[k]["unknown"][:8], ensure_ascii=False, default=str)[:1500])
    if adjc["unknown"]:
        print("code", json.dumps(adjc["unknown"][:10], ensure_ascii=False))


# ==================================================================================== V20-8: 判定の整理
CLASSES = {"implemented": "実装済み", "local": "局所確認済み（部品・対照）", "integrated": "実支援経路に統合して確認済み（模擬の応答）", "nosend_comparison": "無送信の比較で確認済み", "real_llm_only": "実 LLM でしか分からない", "decision": "著者・指導教員の判断待ち"}
JUDGE_ITEMS = [
    ("巡・提案試行・有効案・再開の整合（runner20・support20・pipeline20）", ["implemented", "integrated"], "V20-2（8/8）・V20-2b（2/2）", "v19 の不整合（配置のない試行・両者の無発話・本人役の技術失敗・欄の欠落）を再現し、v20 で直した。24＋10 の中断点で再開が一致"),
    ("数量つきの今回だけの依頼の有効範囲と未達の記録", ["implemented", "integrated"], "V20-2b", "同じ基準案の間は配置のない試行をまたいで使い、次の有効案（変更なしを含む）で期限切れ。数量なしの数えない項目の依頼は事象にならない（PH20-1。解釈は変えていない）"),
    ("公開発話から独立評価までの同一の模擬対話での接続", ["integrated"], "V20-3（10/10）・V20-3b（3/3）", "模擬の対話の人物・時点は重点不明が多く、評価できる重点は配置のない試行に当たった。改善の機会と選択の差の追跡は v19 の C5 で確認"),
    ("評価側の数量の読みの保護（増分・範囲ごと・単位・維持の語）", ["implemented", "local"], "V20-3 の測定の対応 31 行", "v19 で誤った達成判定になり得た 6 形が v20 で 0。採用は未決（開発版）"),
    ("今回だけの優先の有効範囲（支援側と評価側の違い）", ["decision"], "PH20-3", "支援側は次の有効案まで、評価側は述べた巡だけ"),
    ("自然対話の場面（1×3・1×5）と希望の対応", ["local", "nosend_comparison"], "V20-4（8/8）", "各班の主要な希望を記録・測定・編集・候補・代理・未対応に分けた。中央のイベント空間・南の集いの場・東の出店・舗装でない中央の通り抜けは、どの候補集合でも改善の候補がない"),
    ("舗装の形の最小限の拡張 CS2", ["implemented", "local", "integrated"], "V20-4", "CS2 は CS1 の候補を全て含み、共通の候補の測定は全件で同じ。中央の芝生とまとまった舗装面の併存は CS0・CS1 で 0、CS2 で 192（各基準案）。本比較での採否は判断待ち"),
    ("FH と B の同じ環境・権限・形", ["local", "integrated"], "V20-4", "FH の公開入力に CS2 の形が全て入り、FH の検証と B の適用で同じ配置"),
    ("本人役の指示文の受容方針の明確化（PERSONA_PROMPT20）", ["implemented", "local"], "V20-5", "置き換え 3 か所・4 区分は同じ。実 LLM がこの方針でどう反応するかは未確認"),
    ("本人役の私的設定の構成要素の区分と由来（追記）", ["local", "decision"], "V20-5", "受容の必要条件は未作成（研究者の設定）。concept を入れるか、画像 1 の説明の文言、図の抽象度は判断事項"),
    ("必要条件の初回充足と明示受容の別々の記録", ["implemented", "local"], "V20-5（対照 7/7）", "必要条件が未作成のため、自然対話の場面では計算できない"),
    ("調整過程の観察の基準（K1〜K7）と自動の候補の抽出", ["implemented", "local"], "V20-5（対照 4/4）・PH20-4", "自動の抽出は候補だけ。人手の符号化の手順は未作成"),
    ("理想配置との差の補助指標（D1〜D4）", ["implemented", "local", "decision"], "V20-6（対照 10/10）", "班の理想図に物体の配置がなく参照は作っていない。参照の作り方（R1〜R3）・要約（S1〜S3）・主指標にするかは判断事項"),
    ("実入力相当の最終送信予定本文（画像 2 枚の実物・班の説明文・PERSONA_PROMPT20）", ["implemented", "integrated"], "V20-7（12/13。F6 の基準は PH20-7）", "受容の必要条件の欄は未作成の仮の欄。実 API での画像の扱いは未確認"),
    ("偽通信の 8 対話の通算（予約・精算・再開・課金不明・上限・境界）", ["integrated", "nosend_comparison"], "V20-7・V20-7b_f6（3/3）", "8 対話で予約 114・受け取り 114 が最終送信予定本文と一致。中断 4 種で送り直しなし"),
    ("費用の上限の規則（精算＋留保＋次の予約 ≤ 上限、または予約額の累計 ≤ 上限）", ["decision"], "PH20-7", "実装は前者。後者の方が保守的"),
    ("承認つきの実送信口・実台帳の帰属の照合への自然対話の runner の接続", ["decision"], "V20-7 の未確認", "send17 は I′ の Runner17 だけ。接続は未実装（実行の承認の前に実装と無送信の確認が要る）"),
    ("本人役が画像 2 枚と説明から受容の 4 区分を守って答えるか、I′ v16 が自然対話の発話を読めるか、FH が出力の形を守るか", ["real_llm_only"], "V20-7 の接続確認の案", "各 1 回の接続確認（上限 約 0.64 米ドル）。承認が要る"),
    ("本比較の費用（8 対話 上限 51.92・12 対話 上限 75.38 米ドル）", ["decision"], "V20-7_estimate", "30 米ドル以上の見込みで事前確認が要る。今回の承認額は 0 米ドル"),
]


def cmd_judge(a):
    M.conditions("V20-8_judge", {"purpose": "本比較に進めるかの判定の材料を、項目ごとに 6 区分で整理する（判定そのものは著者・指導教員）", "classes": CLASSES, "items": [x[0] for x in JUDGE_ITEMS],
                                 "criteria": ["全ての項目に区分と根拠がある", "根拠の作業単位が全て done", "実 LLM でしか分からないことと、判断待ちの項目を分けた"]})
    with M.Unit("V20-8_judge", files=FILES_E, impl_files=(IMPL_E,), implemented="判定の整理") as u:
        d = M.progress_load()
        units = {n: (u_ or {}).get("status") for n, u_ in sorted(d["units"].items()) if n.startswith(("V20-1_", "V20-2", "V20-3", "V20-4", "V20-5", "V20-6", "V20-7"))}
        rows = [{"item": i, "classes": [CLASSES[c] for c in cs], "class_keys": cs, "evidence": ev, "note": nt} for i, cs, ev, nt in JUDGE_ITEMS]
        crit = {"全ての項目に区分と根拠がある": all(r["classes"] and r["evidence"] for r in rows), "根拠の作業単位が全て done": all(v == "done" for v in units.values()),
                "実 LLM でしか分からないことと、判断待ちの項目を分けた": any("real_llm_only" in r["class_keys"] for r in rows) and any("decision" in r["class_keys"] for r in rows)}
        u.criteria = crit
        u.save("v8/v8_judge.json", M.head("V20-8_judge", "readiness_classification", FILES_E, criteria=crit, rows=rows, units=units,
                                         summary={"ready_to_decide": "実行の判断ができる状態（無送信の範囲の確認は済み）。実行には、承認つきの送信口への接続・受容の必要条件の作成・新しい承認が要る",
                                                  "not_ready": ["承認つきの実送信口・実台帳の帰属の照合への自然対話の runner の接続（未実装）", "本人役の受容の必要条件（未作成）"]}))
        u.findings = [f"{len(rows)} 項目", f"判断待ち {sum(1 for r in rows if 'decision' in r['class_keys'])}・実 LLM でしか分からない {sum(1 for r in rows if 'real_llm_only' in r['class_keys'])}"]
    M.show(crit)


# ==================================================================================== 終了時の照合・manifest
def cmd_endcheck(a):
    M.progress_update("V20-9_docs", "done", outputs=[{"path": RESULTS_DOC}] + [{"path": p_} for p_ in DOCS20], running=None, error=None,
                      resume={"position": "完了（文書の編集）。直す時は文書を編集し、endcheck と manifest をやり直す", "command": "（文書の編集）"}, changed_files=[RESULTS_DOC] + list(DOCS20))
    with M.Unit("V20-10_verify", files=FILES_E, impl_files=(IMPL_E,), implemented="終了時の照合（開始時のコード・入力・台帳・v19 の manifest・リンク・単体テスト・U10 の最終走査・git の除外）") as u:
        t0 = time.time()
        ss = V.load(PROT / "start_state_pw_v20.json")
        sha = lambda rel_: V.file_sha(ROOT / rel_) if (ROOT / rel_).exists() else None  # noqa: E731
        code_changed = [p for p, h in ss["code_sha256"].items() if sha(p) != h]
        input_changed = [p for p, h in ss["input_sha256"].items() if sha(p) != h]
        docs_changed = sorted(p for p, h in ss["docs_at_start"].items() if sha(p) != (h.get("sha256") if isinstance(h, dict) else h))
        led = ROOT / "python-backend/data/api_ledger.jsonl"
        led_now = {"rows": sum(1 for ln in open(led, encoding="utf-8") if ln.strip()), "sha256": V.file_sha(led)}
        v19m = ss["v19_manifest_vs_now"]
        v19_same = V.file_sha(ROOT / v19m["manifest"]) == v19m["manifest_sha256"]
        ptr = V.load(PROT / "uncommitted_at_start.patch.pointer.json")
        derived = ss.get("derived_files") or {}
        derived_changed = []
        for p, h in derived.items():
            q = PROT / p if not str(p).startswith("doc/") else ROOT / p
            if p == "uncommitted_at_start.patch":
                if not (ptr["original_sha256"] == h and ptr["roundtrip_sha256_ok"] and (ROOT / ptr["relocated_to"]).exists() and V.file_sha(ROOT / ptr["relocated_to"]) == ptr["relocated_sha256"]):
                    derived_changed.append(p)
            elif q.exists() and V.file_sha(q) != h:
                derived_changed.append(p)
        links = {d_: E19._links(d_) for d_ in DOCS20 + (RESULTS_DOC,)}
        broken = {d_: v["broken"] for d_, v in links.items() if v.get("broken")}
        E19.TEST_SUITES = TEST_SUITES
        tests = E19._run_tests()
        mk_, sc, regs, adj = u10_run(docs=True)
        cc = code_checks()
        adjc = U16.adjudicate_code(cc["hits"], code_registry(cc["hits"]))
        u10ok = all(not v["unknown"] for v in adj.values()) and not adjc["unknown"]
        new_files = sorted([p for r_ in (HERE.parent / "plaza_backend/consensus_w20", OUT20) for p in r_.rglob("*") if p.is_file() and "__pycache__" not in p.parts] + [p for p in v20_code_files() if "consensus_w20" not in str(p)])
        new_files = [p for p in new_files if p.exists()]
        rels = [str(p.relative_to(ROOT)) for p in new_files]
        ign = subprocess.run(["git", "check-ignore", "--stdin"], input="\n".join(rels), capture_output=True, text=True, cwd=ROOT).stdout.split()
        big = [r_ for r_, p in zip(rels, new_files) if p.stat().st_size > 5_000_000]
        crit = {f"開始時にあった v19 以前のコード（{len(ss['code_sha256'])} ファイル）が変わっていない": not code_changed,
                f"開始時にあった v19 以前の run・実応答・条件書・結果・凍結・事後変更記録（入力 {len(ss['input_sha256'])} ファイル）が変わっていない": not input_changed,
                "v19 の manifest が開始時と同じ。開始時に作った記録は同じか、移した記録の参照と展開後のハッシュが合う（PH20-6）": v19_same and not derived_changed,
                "実際の API 台帳が開始時と同じ（行数・ハッシュ。v20 は研究 API を実行していない）": led_now["rows"] == ss["ledger"]["rows"] and led_now["sha256"] == ss["ledger"]["sha256"],
                "編集した文書と結果書のリンク先が存在する": not broken,
                f"単体テスト（v20 と旧版 {len(TEST_SUITES) - 1} 本）が全て通る": all(t["ok"] for t in tests.values()),
                "U10 の最終の走査: v20 の run・偽通信の記録・条件書と結果書・編集した正本と修論・コードに未知の一致がない": u10ok,
                "v20 の新しいファイルが git の除外に掛からない": not ign,
                "v20 の新しいファイルに 5 MB を超えるものがない": not big}
        res_ = M.head("V20-10", "endcheck（終了時の照合）", files=FILES_E, results={
            "code_changed": code_changed, "input_changed": input_changed, "docs_changed_since_start": docs_changed, "ledger": dict(led_now, rows_start=ss["ledger"]["rows"]), "v19_manifest_same": v19_same, "derived_changed": derived_changed,
            "links": {d_: {"n_links": v.get("n_links"), "n_broken": len(v.get("broken") or [])} for d_, v in links.items()}, "broken_links": broken, "tests": tests,
            "u10_final": {"scan": {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"], "known_declared_controls": len(adj[k]["known"]), "unknown": adj[k]["unknown"]} for k, v in sc.items()}, "code_unknown": adjc["unknown"], "ok": u10ok},
            "git_ignored_new_files": ign, "large_files_over_5MB": big, "n_new_files": len(new_files)}, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
            note="docs_changed_since_start は今回の編集とメインチャットの並行の編集を含みうる。最終の manifest は manifest コマンドで最後に作る")
        p_end = u.save("verification/endcheck_v20.json", res_)
        mk2, sc2, regs2, adj2 = u10_run()
        u.save("verification/u10_rescan_after_endcheck.json", {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（終了時の照合の記録を書いた後の再走査）", "saved_at": M.now(), "after": M.rel_root(p_end),
                                                               "scans": {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"], "unknown": adj2[k]["unknown"]} for k, v in sc2.items()}, "ok": all(not v["unknown"] for v in adj2.values())})
        crit["終了時の照合の記録を書いた後の再走査でも未知の一致がない（結果を保存）"] = all(not v["unknown"] for v in adj2.values())
        u.criteria = crit
        u.findings = [f"コードの変更 {len(code_changed)}・入力の変更 {len(input_changed)}・台帳 {led_now['rows']} 行（開始時 {ss['ledger']['rows']}）・壊れたリンク {sum(len(v) for v in broken.values())}・"
                      f"テスト {sum(t['ran'] or 0 for t in tests.values())} 件（全て通過 {all(t['ok'] for t in tests.values())}）・U10 {u10ok}・git の除外 {len(ign)}・5MB 超 {len(big)}"]
    M.show(crit)
    print(json.dumps({"code_changed": code_changed[:5], "input_changed": input_changed[:5], "derived_changed": derived_changed, "docs_changed": docs_changed, "broken": broken, "tests": {k: (v["ran"], v["ok"]) for k, v in tests.items()}, "ignored": ign, "big": big, "ledger": led_now,
                      "u10_unknown": {k: v["unknown"][:3] for k, v in adj.items() if v["unknown"]}, "code_unknown": adjc["unknown"][:3]}, ensure_ascii=False)[:3000])


def cmd_manifest(a):
    """最終の manifest（最後に 1 回）。進捗・再開の手引きを先に確定し、その後に manifest を書く。manifest 自身と、その後の U10 の再走査の記録は含めない。"""
    d = M.progress_load()
    not_done = [n for n in sorted(set(d["order"]) | set(d["units"])) if n != "V20-10_verify" and d["units"].get(n, {}).get("status") != "done"]
    if not_done:
        raise SystemExit(f"未完了の作業単位がある: {not_done}")
    after_name = "verification/u10_after_manifest.json"
    M.progress_update("V20-10_verify", "done", manifest={"path": f"runs/{M.RUN_ID}/manifest.json（同じ内容なら上書きしない・違えば *.rerunN.json）", "written_after": [f"runs/{M.RUN_ID}/{after_name}"],
                                                        "rule": "manifest は進捗・再開の手引き・結果書の確定の後に作る。manifest 自身と、その後の U10 の再走査の記録は含めない"},
                      resume={"position": "完了（最後の書き込みは manifest と、その後の U10 の再走査の記録）。作り直す時は endcheck → manifest の順", "command": next(x[3] for x in M.UNITS if x[0] == "V20-10_verify")})
    M.write_resume()
    roots = [HERE.parent / "plaza_backend/consensus_w20", OUT20]
    skip = lambda p: (p.name.startswith("manifest") and p.parent == RUN20) or p.name in (".progress.lock",) or "__pycache__" in p.parts or p == RUN20 / after_name or p.name.endswith(".tmp")  # noqa: E731
    files = sorted([p for r_ in roots for p in r_.rglob("*") if p.is_file() and not skip(p)] + [p for p in v20_code_files() if "consensus_w20" not in str(p)]
                   + [ROOT / p_ for p_ in DOCS20 + (RESULTS_DOC,) if (ROOT / p_).exists() and not str(ROOT / p_).startswith(str(OUT20))])
    man = {"run_id": M.RUN_ID, "created_at": M.now(), "n_files": len(files),
           "rule": "v20 で作った・変えたコード・条件・出力・文書（評価側の保存先はパスとハッシュだけ）。manifest 自身と written_after は含めない。空の .progress.lock は除く。描画した公開配置図など一時領域の保存物は含めない（同じコマンドで作り直せる）",
           "written_after": [f"runs/{M.RUN_ID}/{after_name}"],
           "files": [{"path": str(p.relative_to(ROOT)), "sha256": V.file_sha(p), "bytes": p.stat().st_size} for p in files]}
    mrel, mhow = M.save_result("manifest.json", man)
    mk_, sc, regs, adj = u10_run()
    q = RUN20 / after_name
    if q.exists():
        q = q.with_name(f"{q.stem}.rerun{len(list(q.parent.glob('u10_after_manifest*.json')))}{q.suffix}")
    V.jdump(q, {"run_id": M.RUN_ID, "kind": "u10_rescan_after_write（最終の manifest の後の再走査）", "saved_at": M.now(), "after": mrel,
                "scans": {k: {"n_files_scanned": v["n_files_scanned"], "n_hits": v["n_hits"], "unknown": adj[k]["unknown"]} for k, v in sc.items()}, "ok": all(not v["unknown"] for v in adj.values())})
    print(mrel, mhow, len(files), "u10_after_manifest ok:", all(not v["unknown"] for v in adj.values()), q.name)


COMMANDS = {"u10": cmd_u10, "judge": cmd_judge, "endcheck": cmd_endcheck, "manifest": cmd_manifest}
