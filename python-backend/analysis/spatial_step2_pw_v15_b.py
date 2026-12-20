"""pw-dev-v15（無送信）の V15-2（技術失敗と空の根拠・U10）と終了時の U10 走査。共通部分は spatial_step2_pw_v15.py（入口は同じファイル）。"""
import ast
import re
import copy
import inspect
import json
import time
from pathlib import Path

import spatial_step2_pw_v15 as K
from spatial_step2_pw_v15 import CMP, IMPL, KB, OUT14, RUN15, H, IP15, PL14, PL15, SP15, U10, V, W, lab  # noqa: F401

from plaza_backend.consensus_w4 import roles as R4
from plaza_backend.consensus_w12 import config12 as C12
from plaza_backend.consensus_w13 import env13 as EN13
from plaza_backend.consensus_w13 import interpret13 as I13

FILES = (K.__file__, __file__)


# ==================================================================================== V15-2: 技術失敗と空の根拠
def run_pipe(path, script, outs, failures=None, rules=None, max_proposals=3):
    """KB.run_dialogue14 と同じ組み立て。raw_outputs と failures を明示して渡す。"""
    persons = sorted({p for _, p, _, _ in script})
    spec, meta, cfg = H.env_cfg(persons, "E13_base", max_proposals, None)
    env = EN13.PublicEnv13(spec, cfg, name="E13_base")
    utts = [{"utterance_id": f"{p}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(script)]
    sched = C12.ScheduledEnv(env, cfg, [(0, "CS0", None, EN13.provider13(log={}))])
    inp = R4.build_support_input4(spec, utts, (), (), cfg, None, None)
    kw = dict(rules=rules or KB.INT12, raw_outputs=outs, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(), modes=["A", "B", "E"],
              rules13={"existence_level": True})
    if path == "v14":
        return PL14.run_support14(inp, **kw), utts
    return PL15.run_support15(inp, failures=failures, iprime_version=IP15.IPRIME15_VERSION, output_origin="saved_real_llm", **kw), utts


def interp_view(rec, uid):
    rows = [x for x in rec["interpretation"] if x["utterance_id"] == uid]
    ft = [x for x in rec.get("fulltext") or [] if x["utterance_id"] == uid]
    st = None
    for rr in rec["rounds"]:
        for u in rr.get("utterances") or []:
            if u.get("utterance_id") == uid:
                st = u.get("interpretation")
    return {"how": [x.get("how") for x in rows], "status": (st or {}).get("status"), "failure": [x.get("failure") for x in rows if x.get("failure")],
            "counted_as_llm_success": [x.get("counted_as_llm_success") for x in rows if "counted_as_llm_success" in x],
            "fulltext_fill": [{"n_events": len(x["events"]), "failure_v15": x.get("failure_v15"), "counted_as_llm_success": x.get("counted_as_llm_success")} for x in ft]}


def cmd_v2(a):
    with K.Unit("V15-2_failure_boundary", files=FILES, impl_files=(IMPL + "support15.py", IMPL + "pipeline15.py", IMPL + "u10_15.py"),
                implemented="support15（I′ の記録の分類と技術失敗の受け渡し）・pipeline15（failures）・u10_15（走査・負例・置き換え）") as u:
        t0 = time.time()
        crit, out = {}, {}
        spec, cx = KB.ctx()
        # --- ① I′ の記録の分類（応答本文の段階）と取得経路（イベント変換の後）
        text = "中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。"
        full = [W("lawn_area", "中央に広い芝生がほしい", lab("中央")), W("covered_seats", "屋根の下で座れる場所もほしい")]
        entries = {"normal_empty": {"raw": IP15.mock_output([]), "status": "ok", "error": None},
                   "structured": {"raw": IP15.mock_output(full), "status": "ok", "error": None},
                   "partial_missing": {"raw": IP15.mock_output(full[:1]), "status": "ok", "error": None},
                   "unsupported": {"raw": IP15.mock_output([dict(W(None, "屋台を置きたい", t="unsupported", direction=None), object_text="屋台", topic="屋台")]), "status": "ok", "error": None, "text": "屋台を置きたいです。"},
                   "held_meaning": {"raw": IP15.mock_output([dict(CMP("seats", "lawn_area", "芝生が少し減ってもいいので、ベンチを増やしてほしい", "this_turn", t="conditional_concession"),
                                                                concession={"decrease_of": "seats", "magnitude_word": "少し"})]), "status": "ok", "error": None,
                                    "text": "今回は芝生が少し減ってもいいので、ベンチを増やしてほしいです。"},
                   "format_invalid": {"raw": "これは JSON ではない", "status": "technical_failure", "error": None},
                   "no_response": {"raw": None, "status": "technical_failure", "error": {"kind": "no_response", "detail": "応答なし"}},
                   "transport_failure": {"raw": None, "status": "technical_failure", "error": {"kind": "billing_unknown", "detail": "通信の失敗（課金不明）"}}}
        bv = I13.BaseValues(spec, cx["X"].geo, {pid: p["state"] for pid, p in cx["props"].items()})
        cls = {}
        for name, e in entries.items():
            kind, parsed, detail = SP15.classify_entry(e)
            utt = {"utterance_id": "u", "person": "Z", "text": e.get("text", text), "base_proposal_id": "P000"}
            evs, rt, r = IP15.interpret_utterance15(e["raw"], utt, cx["X"], cx["vocab"], cx["order"], spec, bv, "saved_real_llm", rules=KB.INT12)
            cls[name] = {"support15_kind": kind, "route15": rt.get("route"), "failure_kind": rt.get("kind"), "counted_as_llm_success": rt.get("counted_as_llm_success"),
                         "event_kinds": sorted({ev.get("kind") for ev in evs})}
        cls["not_attempted"] = {"support15_kind": SP15.classify_entry(None)[0]}
        out["classification"] = cls
        distinct = {(v["support15_kind"], v.get("route15"), v.get("failure_kind"), "unsupported" in (v.get("event_kinds") or []), "held13" in (v.get("event_kinds") or [])) for v in cls.values()}
        crit["正常な空の根拠・一部欠落・未対応・保留した意味・形式不正・応答なし・技術失敗（と未送信）を区別して記録"] = len(distinct) == len(cls) and cls["normal_empty"]["support15_kind"] == "empty_evidence" \
            and cls["format_invalid"]["support15_kind"] == "format_invalid" and cls["no_response"]["support15_kind"] == "no_response" and cls["transport_failure"]["support15_kind"] == "technical_failure" \
            and cls["partial_missing"]["route15"] == "structured_partial_missing" and "unsupported" in cls["unsupported"]["event_kinds"] and "held13" in cls["held_meaning"]["event_kinds"]
        crit["技術失敗（形式不正・応答なし・通信の失敗）は実LLM の成功に数えない"] = all(cls[k]["counted_as_llm_success"] is False for k in ("format_invalid", "no_response", "transport_failure"))
        # --- ② runner14 → make_support の経路の再現（v14）と v15 の受け渡し
        import spatial_step2_pw_v14_c as KC
        from plaza_backend.consensus_w14 import runner14 as RN14
        src_runner = inspect.getsource(RN14)
        src_support = inspect.getsource(KC.make_support)
        e_runner = 'outs = {uid: json.loads(v["raw"]) for uid, v in s["iprime"].items() if v.get("raw") and not v.get("error")}'
        e_support = 'outs2 = {u["utterance_id"]: outs.get(u["utterance_id"]) or {"evidence": []} for u in utts}'
        crit["v14 の該当箇所（runner14 の outs、make_support の outs2）がソースにある（再現の根拠）"] = e_runner in src_runner and e_support in src_support
        script = [("round0", "Z", "座れる場所を増やしてほしいです。", [W("seats", "座れる場所を増やしてほしい")]),
                  ("round1", "Z", "屋根の下で座れる場所がほしいです。", None),          # 応答なし（技術失敗）にする発話
                  ("round2", "Z", "この案を見ました。", [])]
        s_iprime = {"Z-0": {"raw": IP15.mock_output(script[0][3]), "status": "ok", "error": None}, "Z-1": {"raw": None, "status": "technical_failure", "error": {"kind": "no_response", "detail": "応答なし"}},
                    "Z-2": {"raw": IP15.mock_output([]), "status": "ok", "error": None}}
        utts = [{"utterance_id": f"Z-{i}"} for i in range(3)]
        s = {"iprime": s_iprime}
        outs = {uid: json.loads(v["raw"]) for uid, v in s["iprime"].items() if v.get("raw") and not v.get("error")}          # runner14 と同じ式
        outs2 = {u["utterance_id"]: outs.get(u["utterance_id"]) or {"evidence": []} for u in utts}                              # make_support と同じ式
        rec14_fail, _ = run_pipe("v14", script, outs2)
        rec14_empty, _ = run_pipe("v14", script, dict(outs2, **{"Z-1": {"evidence": []}}))
        v14f, v14e = interp_view(rec14_fail, "Z-1"), interp_view(rec14_empty, "Z-1")
        out["v14"] = {"outs2_for_failed": outs2["Z-1"], "failed_utterance": v14f, "genuine_empty_utterance": v14e}
        crit["v14: 技術失敗の発話が正常な空の根拠と同じ記録になる（再現）"] = outs2["Z-1"] == {"evidence": []} and v14f == v14e
        o15, f15, tab = SP15.split_outputs(s_iprime, [u["utterance_id"] for u in utts])
        rec15_fail, _ = run_pipe("v15", script, o15, failures=f15)
        rec15_empty, _ = run_pipe("v15", script, dict(o15, **{"Z-1": {"evidence": []}}), failures={})
        v15f, v15e = interp_view(rec15_fail, "Z-1"), interp_view(rec15_empty, "Z-1")
        rec15_nofill, _ = run_pipe("v15", script, o15, failures=f15, rules=dict(KB.INT12, fulltext_fill=False))
        v15n = interp_view(rec15_nofill, "Z-1")
        out["v15"] = {"split_table": tab, "failures": f15, "failed_utterance": v15f, "genuine_empty_utterance": v15e, "failed_without_fulltext_fill": v15n}
        crit["v15: 技術失敗の発話は technical_failure として確定し、正常な空の根拠と区別される"] = v15f["status"] == "technical_failure" and v15e["status"] != "technical_failure" and "technical_failure_v15" in v15f["how"]
        crit["v15: 技術失敗の後の規則の補い（fulltext_fill）は別に記録し、実LLM の成功に数えない（規則を切れば補わない）"] = bool(v15f["fulltext_fill"]) and all(x["failure_v15"] and x["counted_as_llm_success"] is False for x in v15f["fulltext_fill"]) \
            and not v15n["fulltext_fill"] and v15f["counted_as_llm_success"] == [False]
        try:
            run_pipe("v15", script, dict(o15, **{"Z-1": {"evidence": []}}), failures=f15)
            crit["v15: 技術失敗と応答の両方が渡されたら止まる"] = False
        except Exception as ex:                                   # noqa: BLE001
            crit["v15: 技術失敗と応答の両方が渡されたら止まる"] = "技術失敗と応答の両方" in str(ex)
        # --- ③ U10（v15 の走査）
        mk_ = K.markers()
        neg = U10.negative_selftest(mk_)
        out["u10_negative_selftest"] = neg
        crit["U10 負例: JSON の値・鍵・文字列化した辞書（一重引用符）・例外の文・入れ子の JSON・md・gz・jsonl・進捗・再開の記述の全てで検出し、目印のない対照は検出しない"] = neg["ok"]
        safe, detail = U10.safe_findings(["件数 3", f"確認 {mk_[0]} の値"], mk_)
        crit["共通の記録へ書く前の置き換え: 目印を含む行は件数だけの文に替え、元の行は評価側に分ける"] = safe[0] == "件数 3" and mk_[0] not in json.dumps(safe, ensure_ascii=False) and len(detail) == 1
        run14 = OUT14 / "runs/pw-v14-20261221a"
        s14 = U10.scan_tree(run14, mk_, exclude_parts=("evaluator_only", "boundary"))
        old_chk = V.load(run14 / "verification/u10_check.json")
        out["v14_rescan_read_only"] = {"n_files_scanned": s14["n_files_scanned"], "n_hits": s14["n_hits"], "files_with_hits": s14["files_with_hits"],
                                       "v14_checker_all_clear": old_chk.get("all_clear"), "v14_checker_output_hits": len(old_chk.get("output_hits") or []),
                                       "note": "v14 のファイルは変えていない（読むだけ）。目印の文字列はここに書かず、評価側の保存先に分けた"}
        crit["v14 の出力を v15 の走査で読むと PH-18 の検出がある（v14 の検査より狭くない）"] = s14["n_hits"] >= len(old_chk.get("output_hits") or []) and s14["n_hits"] > 0
        u.save_eval("u10/v14_rescan_detail.json", {"hits": s14["hits"], "markers": mk_, "note": "評価側の保存先。共通の記録には件数だけ"})
        res_ = K.head("V15-2", "artificial と integration（模擬の応答本文。実LLM の出力ではない）", files=FILES, results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1),
                      note="U10 の扱い: 採用済みの方針（U10）・今回の実装範囲（v15 の出力・進捗・検査記録・再開の記述の走査と置き換え）・無送信の確認（この単位）・実送信時の確認（未実施）を分ける")
        u.save("v2/v2_failure_boundary.json", res_)
        u.criteria = crit
        u.findings = [f"分類 {len(cls)} 種類を区別", "v14 の技術失敗→空の根拠を再現し、v15 で technical_failure として確定（規則の補いは別記録）",
                      f"U10 負例 {sum(1 for v in neg['per_form'].values() if v)}/{neg['n_forms']} 形式で検出", f"v14 の出力の再走査: {s14['n_hits']} 件・{len(s14['files_with_hits'])} ファイル（v14 は変えていない）"]
        u.unverified = ["実送信時の U10（送信本文・応答・台帳）は未実施", "本人役・評価側の実際の私的資料での走査（今回は模擬の目印と評価側の条件の識別値）"]
    K.show(crit)


# ==================================================================================== 終了時の U10
def code_scan():
    files = sorted((K.HERE.parent / "plaza_backend" / "consensus_w15").glob("*.py")) + sorted(K.HERE.glob("spatial_step2_pw_v15*.py")) + [K.HERE.parent / "tests" / "test_spatial_step2_pw_w15.py"]
    tok = ["ideal" + "_image", "PERSONA" + "_SPEC", "conditions" + "_private", "group" + "1.json", ".en" + "v", "api" + "_key"]
    hits, imports = [], {}
    for f in files:
        if not f.exists():
            continue
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                hits += [f"{f.name}:{node.lineno}:{t}" for t in tok if t in node.value]
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for al in node.names:
                    imports.setdefault(f.name, set()).add((getattr(node, "module", None) or "") + ":" + al.name)
    net = {fn: sorted(x for x in ims if any(k in x for k in ("consensus_pub.llm", "llm_client", "anthropic", "openai", "requests", "httpx", "urllib.request"))) for fn, ims in imports.items()}
    net = {k: v for k, v in net.items() if v}
    return [f.name for f in files if f.exists()], hits, net


def cmd_u10(a):
    mk_ = K.markers()
    t0 = time.time()
    neg = U10.negative_selftest(mk_)
    s1 = U10.scan_tree(RUN15, mk_, exclude_parts=("evaluator_only",))
    docs = [V.ROOT / p_ for p_ in ("doc/research/spatial_consensus/README.md", "doc/research/spatial_consensus/research_plan.md", "doc/research/spatial_consensus/decisions_and_open_questions.md",
                                   "doc/research/spatial_consensus/experiments.md", "doc/thesis_draft/README.md", "doc/thesis_draft/sc_ch4_method_boundary.md",
                                   "doc/thesis_draft/sc_ch5_evaluation_method.md", "doc/thesis_draft/sc_ch6_discussion.md")]
    s3 = U10.scan_tree(K.OUT15, mk_, exclude_parts=("evaluator_only", "runs"), extra_files=[d_ for d_ in docs if d_.exists()])   # 条件書・公開の入力・結果書・編集した正本と修論（事後に広げた範囲）
    files, hits, net = code_scan()
    led = V.ROOT / "python-backend/data/api_ledger.jsonl"
    st0 = V.load(K.OUT15 / "protocol/start_state_pw_v15.json")
    allowed_net = {"spatial_step2_pw_v15_send.py"}
    crit = {"負例で走査が止まる（全形式で検出）": neg["ok"],
            "v15 の出力・進捗・再開の記述・検査記録（評価側の保存先を除く）に目印がない": s1["n_hits"] == 0,
            "v15 の条件書・公開の入力・結果書・編集した正本と修論（評価側の保存先を除く）に目印がない": s3["n_hits"] == 0,
            "v15 のコードに理想図・私的仕様・鍵を指す文字列がない": not hits,
            "LLM・通信のモジュールを読み込むのは送信の準備のスクリプトだけ（偽通信で使う）": set(net) <= allowed_net,
            "API の台帳が開始時と同じ（送信 0 回）": V.file_sha(led) == st0["ledger"]["sha256"] and sum(1 for _ in open(led, "rb")) == st0["ledger"]["rows"]}
    res_ = K.head("V15-5", "verification（U10。件数・状態・安全な識別子だけ）", files=FILES, negative_selftest={"ok": neg["ok"], "n_forms": neg["n_forms"]}, scan={k: s1[k] for k in ("n_files_scanned", "n_hits", "files_with_hits", "excluded_parts", "n_markers")},
                  scan_docs={"n_files_scanned": s3["n_files_scanned"], "n_hits": s3["n_hits"], "files_with_hits": [str(x).split("project-master-root/")[-1] for x in s3["files_with_hits"]], "excluded_parts": s3["excluded_parts"]},
                  code_files=files, code_string_hits=len(hits), network_imports={k: len(v) for k, v in net.items()}, criteria=crit, all_clear=all(crit.values()), sec=round(time.time() - t0, 1))
    # 事後追加 PH15-14（最初の u10 の不合格を見た後）: 元の基準は変えずに残し、内訳の基準を並べる
    latest = {}
    for p_ in sorted(RUN15.rglob("*.json")):
        if "evaluator_only" in p_.parts:
            continue
        st_ = re.sub(r"\.rerun\d+$", "", p_.stem)
        n_ = int(re.search(r"\.rerun(\d+)$", p_.stem).group(1)) if re.search(r"\.rerun(\d+)$", p_.stem) else 0
        key_ = (str(p_.parent.relative_to(RUN15)), st_)
        if key_ not in latest or n_ > latest[key_][0]:
            latest[key_] = (n_, str(p_.relative_to(RUN15)))
    latest_paths = {v[1] for v in latest.values()}
    hit_files = set(s1["files_with_hits"])
    send_name = "spatial_step2_pw_v15_send.py"
    code_other = [h_ for h_ in hits if not h_.startswith(send_name + ":")]
    # 読み取りの検出（この関数自身の検出語に一致しないよう、code_scan と同じく語を分けて組み立てる）
    env_pat = re.compile("|".join([r"os\." + r"environ\[[\"'](?!PLAZA_)", r"getenv\([\"'](?!PLAZA_)", "load_" + "dotenv", r"[\"']\." + r"env[\"']"]))
    w15_files = sorted((K.HERE.parent / "plaza_backend" / "consensus_w15").glob("*.py")) + sorted(K.HERE.glob("spatial_step2_pw_v15*.py"))
    reads_env = [f_ for f_ in w15_files if env_pat.search(f_.read_text(encoding="utf-8"))]
    res_["posthoc_PH15_14"] = {
        "superseded_files_with_hits": sorted(hit_files - latest_paths), "latest_files_with_hits": sorted(hit_files & latest_paths),
        "code_hits_in_send_script": len(hits) - len(code_other), "code_hits_elsewhere": len(code_other), "files_reading_env_or_dotenv": [f_.name for f_ in reads_env],
        "note": "元の基準（目印なし・コードの文字列なし）は変えずに残した。内訳: 目印のある出力が各作業単位の最新の出力か、新しい出力に置き換わった古い出力か。コードの一致が送信の準備のスクリプト（失敗区分の名・秘密情報の検出語）の外にあるか。ファイルは移動・変更していない"}
    res_["criteria"]["事後追加 PH15-14: 各作業単位の最新の出力（評価側の保存先を除く）に目印がない"] = not (hit_files & latest_paths)
    res_["criteria"]["事後追加 PH15-14: 送信の準備のスクリプトの外のコードに鍵・理想図・私的仕様を指す文字列がなく、v15 のコードは dotenv のファイル・鍵の環境変数を読まない"] = (not code_other) and not reads_env
    res_["all_clear"] = all(res_["criteria"].values())
    crit = res_["criteria"]
    rel, how = K.save_result("verification/u10_v15.json", res_)
    s2 = U10.scan_tree(RUN15, mk_, exclude_parts=("evaluator_only",))            # 検査記録を書いた後の再走査
    crit2 = {"検査記録を書いた後の再走査でも目印がない": s2["n_hits"] == 0}
    if s1["n_hits"] or s2["n_hits"] or s3["n_hits"]:
        K.save_result("evaluator_only/u10/u10_v15_detail.json", {"hits": s1["hits"] + s2["hits"] + s3["hits"], "markers": mk_})
    print(rel, how)
    K.show(dict(crit, **crit2))
    return all(crit.values()) and all(crit2.values())


COMMANDS = {"v2": cmd_v2, "u10": cmd_u10}
