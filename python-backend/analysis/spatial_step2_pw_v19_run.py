"""pw-dev-v19: 自然対話の実行処理の無送信の確認（依頼【6】。V19-6）、通算の偽通信・費用と時間（依頼【7】。V19-7）。研究 API を使わない（偽の応答関数と模擬台帳だけ）。

  runner   … V19-6: 本人役の正式な指示文案と出力仕様、初発と I′ の初回解釈の共有、FH への非開示、公開反応欄の扱い、共通の終了判定、提案の試行の共通の区分と扱い、最大 10 試行・最終反応・第 4 試行と第 4 有効案の記録、届いた公開情報の記録
  fake     … V19-7: 全場面・反復・方式・役割を 1 つの模擬台帳で通算する偽通信（予算・最大試行数・再開・重複送信の防止・課金不明・途中停止）。予約・停止判定が最終送信予定本文から計算されていること
  estimate … V19-7: 同じ最終送信予定本文からの、8 対話・12 対話の費用・所要時間・最大試行数・停止上限の案
模擬の本人役・模擬の I′・模擬の FH は台本どおりに応答する（実 LLM の挙動ではない）。私的資料は模擬（班の資料の写しではない）。
"""
import copy
import hashlib
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v18_run as R18  # noqa: E402  v18 の模擬の部品（環境・描画・模擬の応答・検査）。読むだけ
import spatial_step2_pw_v19 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import fh13 as FH13  # noqa: E402
from plaza_backend.consensus_w13 import permissions13 as P13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w14 import keys14 as KY  # noqa: E402
from plaza_backend.consensus_w14 import runner14 as RN14  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w16 import iprime16 as IP16  # noqa: E402
from plaza_backend.consensus_w19 import config19 as C19  # noqa: E402
from plaza_backend.consensus_w19 import pipeline19 as PL19  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402

C14, KB, V, H = R18.C14, R18.KB, R18.V, R18.H
RUN19, EVAL_DIR = M.RUN19, M.EVAL_DIR
FILES_R = M.FILES + (__file__,)
IMPL_R = ("python-backend/analysis/spatial_step2_pw_v19_run.py", "python-backend/plaza_backend/consensus_w19/runner19.py")
PERSONS = R18.PERSONS
T, W, lab, mk = R18.T, R18.W, R18.lab, R18.mk
OPEN, RX, RY, ACCEPT = R18.OPEN, R18.RX, R18.RY, R18.ACCEPT
PYX = "/opt/miniconda3/envs/master-moc/bin/python"
J = R18.J
NOUT = {"text": None, "evidence": [], "choice": None, "to": "current"}                         # 無発話（発話も反応もない）
RX_ONLY = {"text": None, "evidence": [], "choice": "hold", "to": "current"}                  # 反応欄のみ
SCRIPTS19 = dict(R18.SCRIPTS18)
SCRIPTS19.update({
    "req4": {"X": [OPEN["X"], RX[0], RX[1], RX[0], RX[1], RX[0], ACCEPT], "Y": [OPEN["Y"], RY[0], RY[0], RY[0], RY[0], RY[0], ACCEPT]},
    "outcls": {"X": [OPEN["X"], RX_ONLY, NOUT, ACCEPT], "Y": [OPEN["Y"], T(R18.EMPTY_TEXT, [], "hold"), T(R18.FAIL_TEXT, [W("covered_seats", "屋根の位置をもう少し考えてほしい")], "request_change"), ACCEPT]},
})


def textmap19():
    m = {}
    for sc in SCRIPTS19.values():
        for p, ts in sc.items():
            for t in ts:
                if t["text"]:
                    m[t["text"]] = t["evidence"]
    return m


def fh_mock19(plan=None):
    """公開の入力だけを読む模擬の FH。plan: {試行の番号: normal・invalid・no_agreement・no_change・fail（応答なし）}。未公開の理由（reason）を必ず書く。"""
    def f(body, a):
        n = len(body["proposals"]) + 1
        kind = (plan or {}).get(n, "normal")
        if kind == "fail":
            return None
        if kind == "no_agreement":
            return {"text": J({"status": "no_agreement", "ops": [], "reason": f"模擬の理由（合意案なし・試行 {n}）"})}
        if kind == "no_change":
            return {"text": J({"status": "no_change", "ops": [], "reason": f"模擬の理由（変更なし・試行 {n}）"})}
        if kind == "invalid":
            return {"text": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": "NO_SUCH_SLOT"}], "reason": f"模擬の理由（無効な編集・試行 {n}）"})}
        free = (body["operations"]["types"].get("bench") or {}).get("free_slots") or []
        # 空いている置き場を試行ごとにずらして選ぶ（同じ置き場の幾何の不成立が続いて、配置のない試行の連続の上限に掛からないようにする。v18 の模擬は常に先頭の置き場）
        return {"text": J({"status": "proposed", "ops": [{"op": "add_object", "type": "bench", "slot": free[(3 * n) % len(free)]}], "reason": f"模擬の理由（ベンチを足す・試行 {n}）"} if free else {"status": "no_change", "ops": [], "reason": "模擬の理由（空きなし）"})}
    return f


# ------------------------------------------------------------------------------------ 支援処理（A・B）
def make_support19(cs_extra=None, keep=None):
    """pipeline19（interpret19・records19・apply19）と ScheduledEnv19 での提案。"""
    E = R18.env18()
    spec_cs = R13.build_env13(H.R.env()["spec"], "E13_base", cs_extra)[0] if cs_extra is not None else None

    def f(utts, outs, failures, proposals, k, method, nid):
        cfg = dict(E["cfg"], apply_mode=method, max_proposals=None)
        env = EN13.PublicEnv13(E["spec"], cfg, name="E13_base")
        log = {}
        sched = C19.ScheduledEnv19(env, cfg, [(0, "CS1" if cs_extra is not None else "CS0", spec_cs, EN13.provider13(log=log))])
        us = [{"utterance_id": u["utterance_id"], "person": u["person"], "round": f"round{u['round']}", "text": u["text"]} for u in utts]
        outs2 = {u["utterance_id"]: outs[u["utterance_id"]] for u in utts if u["utterance_id"] in outs}
        fails = {u["utterance_id"]: failures[u["utterance_id"]] for u in utts if u["utterance_id"] in failures}
        for uid in [u["utterance_id"] for u in utts if u["utterance_id"] not in outs2 and u["utterance_id"] not in fails]:
            fails[uid] = {"kind": "technical_failure", "detail": "missing_output（応答も失敗の記録もない発話を、空の根拠にせず技術失敗として渡す）"}
        gp = [{"proposal_id": p["proposal_id"], "state": p["state"], "base_proposal_id": p["base_proposal_id"]} for p in proposals]
        inp = R4.build_support_input4(E["spec"], us, gp, (), cfg, None, None)
        t0 = time.time()
        rec = PL19.run_support19(inp, rules=KB.INT12, raw_outputs=outs2, failures=fails, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(), modes=["A", "B", "E"],
                                 select_rounds={k}, iprime_version=IP16.IPRIME16_VERSION, output_origin="mock", ignore_internal_termination=True)
        sec = time.time() - t0
        if keep is not None:
            keep.append({"k": k, "method": method, "sec": round(sec, 3), "cand_sec": round(sum(v.get("elapsed_sec") or 0 for v in log.values()), 3), "n_cands": [v.get("n_valid") for v in log.values()]})
        rr = rec["rounds"][-1]
        base_pid = proposals[-1]["proposal_id"] if proposals else "P000"
        com = {"proposal_id": nid, "base_proposal_id": base_pid, "internal_termination": rr.get("internal_termination18"),
               "provenance": {"pipeline": PL19.PIPELINE19_VERSION, "iprime": IP16.IPRIME16_VERSION, "output_origin": "mock", "iprime_failures": sorted(fails), "n_structured": len(outs2)}, "support_sec": round(sec, 3)}
        if rr.get("next") != nid:
            reason = rr.get("terminated") or ("selection_skipped" if rr.get("selection_skipped") else "unknown")
            return dict(com, kind=reason, valid=False, has_layout=False, state=None, detail={"pipeline_terminated": rec["terminated"], "apply_check": rr.get("apply_check"), "candidates": {q: (rr.get("candidates") or {}).get(q) for q in ("n", "set_hash")}})
        pl = rec["proposals"][-1]
        ch = rr["selection"][method]
        return dict(com, kind="proposed", valid=True, has_layout=True, state=pl["state"], state_key=pl["state_key14"], env_key=pl["env_key"], ops_text=ch.get("ops_text"), cand_id=ch.get("chosen"),
                    candidates={q: (rr.get("candidates") or {}).get(q) for q in ("n", "set_hash")}, apply_check={q: (rr.get("apply_check") or {}).get(q) for q in ("ok", "apply_base", "state_key")})
    return f


def stub_support19(plan=None):
    """速い代用の支援処理（通算の偽通信・試行の区分の対照用）。空いているベンチの置き場に 1 台足す。plan: {試行の番号: no_candidates・method_not_applicable・state_mismatch・exception・no_change}。
    選択の中身の確認には使わない（選択は make_support19 と統制比較で確かめる）。"""
    E = R18.env18()
    sc = E["sc"]

    def f(utts, outs, failures, proposals, k, method, nid):
        n = len(proposals) + 1 if plan is None else None
        base = proposals[-1] if proposals else None
        base_state = base["state"] if base else E["st0"]
        base_pid = base["proposal_id"] if base else "P000"
        com = {"proposal_id": nid, "base_proposal_id": base_pid, "provenance": {"pipeline": "stub19（選択なし）"}}
        kind = (plan or {}).get(int(nid[1:]), "normal")
        if kind == "exception":
            raise RuntimeError("stub: 支援処理の例外（対照）")
        if kind == "no_candidates":
            return dict(com, kind="no_valid_proposal", valid=False, has_layout=False, state=None, detail={"pipeline_terminated": {"reason": "no_valid_proposal"}})
        if kind == "method_not_applicable":
            return dict(com, kind="method_not_applicable", valid=False, has_layout=False, state=None, detail={"pipeline_terminated": {"reason": "method_not_applicable"}})
        if kind == "state_mismatch":
            return dict(com, kind="apply_failed", valid=False, has_layout=False, state=None, detail={"apply_check": {"ok": False, "reason": "state_mismatch"}})
        st = SW.State.from_json(base_state)
        if kind == "no_change":
            return dict(com, kind="proposed", valid=True, has_layout=True, state=base_state, state_key=KY.state_key(st), ops_text="")
        used = {o.get("slot") for o in st.objects.values()}
        for s in sc.spec["slots"]:
            if s.get("for_type", "bench") != "bench" or s["id"] in used:
                continue
            r = P13.apply13(sc, st, [{"op": "add_object", "type": "bench", "slot": s["id"]}], (), P13.IdLedger.from_history(sc.spec, [SW.State.from_json(E["st0"])] + [SW.State.from_json(p["state"]) for p in proposals]))
            if r["ok"]:
                return dict(com, kind="proposed", valid=True, has_layout=True, state=r["state"].to_json(), state_key=KY.state_key(r["state"]), ops_text=f"+bench@{s['id']}")
        return dict(com, kind="no_valid_proposal", valid=False, has_layout=False, state=None)
    return f


def make_cfg19(group, method, script_key, run_dir, recorder, initial_image, max_proposals=10, stop_at=None, fh_plan=None, support=None, bu_text=None, private=None, scene_extra=None):
    resp = {"P": recorder.wrap("P", R18.persona_mock18(SCRIPTS19[script_key])), "I": recorder.wrap("I", R18.iprime_mock18(textmap19(), bu_text)), "FH": recorder.wrap("FH", fh_mock19(fh_plan))}
    cfg = R18.make_cfg18(group, method, script_key if script_key in R18.SCRIPTS18 else "early", run_dir, recorder, initial_image, max_proposals=max_proposals, stop_at=stop_at, responders=resp, private=private, support=support or stub_support19(),
                         scene_extra=scene_extra)
    E = R18.env18()
    cfg["meta_base"] = dict(cfg["meta_base"], impl=RN19.RUNNER19_VERSION, condition="v19-mock-dev")
    cfg["initial_state_key"] = KY.state_key(SW.State.from_json(E["st0"]))
    cfg["max_consecutive_no_layout"] = 2
    return cfg


def run_group19(args):
    """一つの場面・反復の方式を、同じ模擬台帳で順に動かす。opts["ledger"] があれば、その台帳（全ての場面・反復・方式を通算する台帳）を使う。"""
    group, script_key, methods, run_dir, opts = args
    run_dir = Path(run_dir)
    t0 = time.time()
    ledger = RL13.TempLedger(Path(opts["ledger"]) if opts.get("ledger") else run_dir / "ledgers" / f"{group}.jsonl")
    T_ = RN19.Transport19(ledger, R18.markers18(opts.get("private")), max_attempts=2, cap=opts.get("cap"), budget=opts.get("budget"), max_billing_unknown=opts.get("max_billing_unknown", 2), crash=opts.get("crash"))
    rec = R18.Recorder18(run_dir / "mock_calls" / f"{group}.jsonl")
    ii = R18.make_render18(run_dir, group)(R18.env18()["st0"], "P000")
    out = {"group": group, "script": script_key, "methods": {}}
    for m in methods:
        sup = None
        if opts.get("support") == "real":
            sup = make_support19(keep=opts.get("keep"))
        elif (opts.get("support_plan") or {}).get(m):
            sup = stub_support19(opts["support_plan"][m])
        cfg = make_cfg19(group, m, script_key, run_dir, rec, ii, max_proposals=opts.get("max_proposals", 10), stop_at=opts.get("stop_at") if opts.get("stop_method", m) == m else None, fh_plan=opts.get("fh_plan"), support=sup,
                         bu_text=opts.get("bu_text"), private=opts.get("private"), scene_extra=opts.get("scene_extra"))
        R = RN19.Runner19(cfg, T_)
        try:
            s = R.run()
            out["methods"][m] = {"terminated": s["terminated"], "n_proposals": len(s["proposals"]), "kinds": [p["kind"] for p in s["proposals"]], "classes": [a["class"] for a in s["attempt_log"]], "n_utterances": len(s["utterances"]), "timing_sec": R.timing}
        except RL13.BoundaryStop as e:
            out["methods"][m] = {"terminated": {"reason": "boundary_stop", "detail": str(e)[:160]}, "n_proposals": len(R.state["proposals"])}
        if (R.state.get("terminated") or {}).get("reason") in ("billing_unknown_limit", "cap_reached", "budget_cap_reached") and opts.get("stop_campaign_on_limit", True):      # 通算の上限。1 件の課金不明は、その対話だけを止める（通算 2 回で以後を始めない）
            out["stopped_by"] = R.state["terminated"]["reason"]
            break
    out["sec"] = round(time.time() - t0, 1)
    out["spent_usd"], out["n_attempts"], out["billing_unknown_total"] = T_.spent_usd(), T_.n_attempts(), T_.billing_unknown_total()
    return group, out


def load_state(run_dir, group, method):
    return json.loads((Path(run_dir) / "states" / f"{group}_{method}_state.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------ 最終送信予定本文の作り直し（見積り・照合）
def rebuild19(run_dir, group, method, private=None, scene_extra=None):
    """保存した状態から、各呼び出しの内部入力を作り直し、最終送信予定本文（build_request19）を作る。実行時に記録した最終送信予定本文のハッシュ（state.final_bodies）と照合する。"""
    E = R18.env18()
    s = load_state(run_dir, group, method)
    img_b = R18.image_bytes18(run_dir)
    pr = private or R18.MOCK_PRIVATE18
    pub_scene = dict(E["public_scene"], description=E["public_scene"]["description"] + scene_extra) if scene_extra else E["public_scene"]      # 実行時と同じ公開の場面の説明（場面ごとの追記を含む）
    rows = []
    n_rounds = max(u["round"] for u in s["utterances"]) + 1
    for k in range(n_rounds):
        props = s["proposals"][:k]
        valid = [p for p in props if p["valid"]]
        lv = valid[-1] if valid else None
        pv = props[-1] if props else None
        shown = lv["state"] if lv else E["st0"]
        hist = [{"speaker": u["person"], "text": u["text"], "reaction": u.get("reaction_choice"), "reaction_to": u.get("reaction_to")} for u in s["utterances"] if u["round"] < k]
        pub_props = [{"proposal_id": p["proposal_id"], "attempt_index": i, "valid": p["valid"], "notice": RN19.public_notice19(p), "changes": p.get("public_changes"), "quantities": p.get("public_quantities")} for i, p in enumerate(props, 1)]
        if lv is not None:
            row = lv["image"]
            img = {"label": f"全員に見えている現在の配置図（{lv['proposal_id']}）", "png_base64": __import__("base64").b64encode(img_b(row)).decode("ascii"), "sha256": row["sha256"], "image_id": row.get("image_id")}
        else:
            b = next((Path(run_dir) / "images" / group).glob("P000_*.png")).read_bytes()
            img = {"label": "全員に見えている現在の配置図（初期の配置 P000）", "png_base64": __import__("base64").b64encode(b).decode("ascii"), "sha256": hashlib.sha256(b).hexdigest(), "image_id": None}
        la = None if pv is None else {"proposal_id": pv["proposal_id"], "valid": pv["valid"], "notice": RN19.public_notice19(pv)}
        public = {"scene": pub_scene, "utterances": hist, "proposals": pub_props, "current_proposal_id": lv["proposal_id"] if lv else "P000", "latest_attempt": la, "objects": R18.objects(shown), "quantities_now": R18.quantities(shown),
                  "image": img, "turn": {"kind": "opening" if k == 0 else "reaction", "proposal_index": len(props)}}
        for u in [u for u in s["utterances"] if u["round"] == k]:
            fr = RN19.build_request19("P", RL13.persona_input(u["person"], pr[u["person"]], public))
            rows.append(_rb("P", k, u["person"], fr, s["final_bodies"].get(f"P:{u['utterance_id']}")))
        if method != "FH":
            labels = [p["proposal_id"] for p in valid]
            base = lv["proposal_id"] if lv else "P000"
            for u in [u for u in s["utterances"] if u["round"] == k and u["text"]]:
                prior = [{"person": x["person"], "text": x["text"], "base_proposal_id": x.get("about") or "P000"} for x in s["utterances"] if x["text"] and (x["round"] < k or (x["round"] == k and x["utterance_id"] < u["utterance_id"]))]
                ctx, _ = IP15.context15(prior)
                objs = IP15.objects15(shown, E["scopes"], E["sc"].spec)
                pay = IP15.build_user_payload15(u["text"], u["person"], base, E["vocab15"], ["P000"] + labels, ctx, objs)
                fr = RN19.build_request19("I", RL13.iprime_input(u["text"], u["person"], base, pay, ["P000"] + labels, objs))
                rows.append(_rb("I", k, u["person"], fr, s["final_bodies"].get(f"I:{u['utterance_id']}")))
        if method == "FH" and f"FH:round{k}" in s["final_bodies"]:
            hist2 = [{"round": f"round{u['round']}", "speaker": u["person"], "text": u["text"]} for u in s["utterances"] if u["round"] <= k]
            fpp = [{k_: (RN19.public_notice19(p) if k_ == "notice" else v) for k_, v in p.items() if k_ in RN19.RN18.FH_PUBLIC_KEYS} for p in props]
            inp = FH13.public_input(E["sc"], shown, hist2, fpp, k, lv["proposal_id"] if lv else "P000", lv["proposal_id"] if lv else None)
            fr = RN19.build_request19("FH", inp)
            rows.append(dict(_rb("FH", k, None, fr, s["final_bodies"].get(f"FH:round{k}")), history_keys=sorted({q for h in hist2 for q in h}), has_reason="reason" in json.dumps(fpp, ensure_ascii=False)))
    return rows, s


def _rb(role, k, person, fr, saved):
    return {"role": role, "round": k, "person": person, "final_sha": fr["final_sha"], "input_tokens_bound": fr["input_tokens_bound"], "text_bytes": fr["text_bytes"], "n_images": fr["n_images"], "max_out": fr["max_out"],
            "worst_case_usd": RN19.worst_case_usd19(fr), "saved": saved, "final_sha_same_as_run": saved is not None and saved.get("final_sha") == fr["final_sha"], "bound_same_as_run": saved is not None and saved.get("input_tokens_bound") == fr["input_tokens_bound"]}


def ledger_rows(path):
    return RL13.TempLedger(Path(path)).rows


def reserve_vs_final(run_dir, group, methods, ledger_path=None, scene_extra=None):
    """模擬台帳の予約の行（予約額・入力の上界）と、作り直した最終送信予定本文の上界・最悪額の照合。"""
    rows = ledger_rows(ledger_path or (Path(run_dir) / "ledgers" / f"{group}.jsonl"))
    out = {"n_reserved": 0, "n_matched": 0, "mismatch": []}
    by = {}
    for m in methods:
        if not (Path(run_dir) / "states" / f"{group}_{m}_state.json").exists():
            continue
        rb, _ = rebuild19(run_dir, group, m, scene_extra=scene_extra)
        for r in rb:
            by.setdefault((r["role"], r["round"], r["person"]), []).append(r)
    for r in rows:
        if r.get("status") != "reserved" or r.get("dialogue") != group:
            continue
        out["n_reserved"] += 1
        cands = by.get((r["role"], int(str(r.get("round")).replace("round", "")) if r.get("round") is not None else None, r.get("person"))) or []
        ok = any(c["input_tokens_bound"] == r.get("input_tokens_bound") and abs(c["worst_case_usd"] - r.get("reserved_usd")) < 1e-9 for c in cands)
        out["n_matched"] += int(ok)
        if not ok and len(out["mismatch"]) < 5:
            out["mismatch"].append({"role": r["role"], "round": r.get("round"), "person": r.get("person"), "reserved_bound": r.get("input_tokens_bound"), "rebuilt": [c["input_tokens_bound"] for c in cands]})
    return out


# ------------------------------------------------------------------------------------ V19-6: 実行処理の確認
RUNNER_COND = {
    "request": "【6】", "purpose": "自然対話の比較条件と実行処理の、無送信の統合確認（模擬の応答）",
    "first_choice": {"design": "FH・B、2 場面 × 2 反復 × 2 方式 ＝ 8 対話。A を加えた 12 対話は任意", "opening": "初発の公開発話を方式間で共有する", "iprime_first": "I′ の初回解釈は I′ を使う方式（A・B）の間だけで共有する",
                     "fh_input": "FH には I′ の解釈・人物別内部記録・重み・候補の採点結果・公開の明示反応の欄を渡さない。FH の提案理由は監査専用", "reaction_field": "公開の明示反応の欄（choice・to）は共通の終了判定にだけ使う（方式の次案の生成に渡さない）。正式採否は判断事項",
                     "termination": "最新の有効な同一案への全員の明示受容（開発設定）", "max": "最大 10 提案試行、最終の反応を取ってから止める。第 4 試行と第 4 有効案の後の状態を保存"},
    "proposal_classes": {"classes": RN19.POLICY19, "rule": "FH と A・B で同じ規則。配置のない試行（提案内容の無効・候補なし・方式適用不能・方式が案を出さない）は数えて続行し、2 回続いたら止める。技術失敗は未完了として止める。状態不一致・実装上の異常は無効提案として続行しない",
                         "v18": "FH の無効案は続行、A・B の無効・候補なし・適用不能・適用失敗は全て対話を止めていた"},
    "scenarios": {"S1_real": "台本 early・実際の支援処理（pipeline19・CS0）・FH・A・B", "S2_classes_FH": "FH の試行に 無効・変更なし・合意案なし×2 を混ぜる", "S3_classes_B": "B の試行に 候補なし・変更なし・方式適用不能・候補なし を混ぜる（代用の支援処理）",
                  "S4_tech": "FH の応答なし（2 回）と、B の支援処理の例外", "S5_mismatch": "B の適用の状態不一致", "S6_max10": "受容しない台本で 10 試行（FH・B）", "S7_mixed": "旧案への受容・条件つき受容・保留・対象なし・無効な試行への受容を含む台本",
                  "S8_outcls": "無発話・反応欄のみ・正常な空の根拠・I′ の技術失敗を含む台本"},
    "criteria": ["S1: FH・A・B が全員の明示受容で終わり、A・B の提案が pipeline19 の適用の検査を通る", "初発の本人役の呼び出しが方式間で共有され（2 回だけ送る）、I′ の初回解釈が A・B の間だけで共有され、FH では I′ を呼ばない",
                 "FH の入力の履歴に公開の明示反応の欄がなく、提案理由・内部の語・方式名がない（全ての FH の呼び出し）", "本人役の入力（公開の部分）に方式の名前がなく、全ての方式で同じ鍵の構成", "試行の区分: FH と B で、同じ並びの扱い（続行・配置なしで続行・停止）になる（S2・S3）",
                 "配置のない試行が 2 回続くと、FH・B とも同じ理由で止まる", "技術失敗は FH・B とも未完了として止まり、状態不一致は実装上の異常として止まる（無効提案として続行しない）", "S6: 10 試行の後に最終の反応を取って止まり、第 4 試行・第 4 有効案の後の状態がある",
                 "S7: 旧案・無効な試行・対象なしへの受容、条件つき受容、保留、変更要求では終わらず、最新の有効案への全員の明示受容で終わる。I′ の読みとの不一致を両方向とも記録する", "S8: 無発話・反応欄のみ・正常な空の根拠・I′ の技術失敗が別の区分で記録される",
                 "本人役の発話ごとに、届いていた他者の発話と提示済みの試行が記録される", "全ての呼び出しで、作り直した最終送信予定本文のハッシュが実行時の記録と同じ", "模擬台帳の予約額と入力の上界が、最終送信予定本文から計算した値と全ての予約で同じ"],
    "not_claimed": "実 LLM の本人役・I′・FH の挙動。指示文の案の採用。模擬の応答は台本どおり",
}


def run_scen(run_dir, scen, procs):
    from multiprocessing import Pool
    todo = [(g, sk, ms, str(run_dir), o) for g, sk, ms, o in scen if not all((Path(run_dir) / "states" / f"{g}_{m}_state.json").exists() and load_state(run_dir, g, m).get("terminated") for m in ms)]
    res = {}
    if todo:
        with Pool(min(procs, len(todo))) as pool:
            for g, o in pool.imap_unordered(run_group19, todo, chunksize=1):
                res[g] = o
    return res


def cmd_runner(a):
    M.conditions("V19-6_runner", RUNNER_COND)
    with M.Unit("V19-6_runner", files=FILES_R, impl_files=IMPL_R, implemented="runner19（最終送信予定本文・本人役の指示文案・反応欄の扱い・試行の共通の区分・届いた公開情報の記録）と対照") as u:
        rd = RUN19 / "runner"
        scen = [("S1_real", "early", ["FH", "A", "B"], {"support": "real"}),
                ("S2_classes_FH", "req4", ["FH"], {"fh_plan": {2: "invalid", 3: "no_change", 4: "no_agreement", 5: "no_agreement"}}),
                ("S3_classes_B", "req4", ["B"], {"support_plan": {"B": {2: "no_candidates", 3: "no_change", 4: "method_not_applicable", 5: "no_candidates"}}}),
                ("S4_tech_FH", "req4", ["FH"], {"fh_plan": {2: "fail"}}), ("S4_tech_B", "req4", ["B"], {"support_plan": {"B": {2: "exception"}}}),
                ("S5_mismatch", "req4", ["B"], {"support_plan": {"B": {2: "state_mismatch"}}}),
                ("S6_max10", "max", ["FH", "B"], {}), ("S7_mixed", "mixed", ["FH", "A", "B"], {}), ("S8_outcls", "outcls", ["FH", "B"], {})]
        res = run_scen(rd, scen, a.procs)
        S = lambda g, m: load_state(rd, g, m)  # noqa: E731
        crit, out = {}, {"scenarios": {}}
        for g, sk, ms, o in scen:
            out["scenarios"][g] = {"script": sk, "methods": {m: {"terminated": S(g, m)["terminated"], "counts": S(g, m).get("counts"), "attempt_log": S(g, m)["attempt_log"], "n_utterances": len(S(g, m)["utterances"]),
                                                                 "termination_classes": [c["classes"] for c in S(g, m)["termination_checks"]], "disagreements": S(g, m)["termination_disagreements"]} for m in ms}}
        # S1
        s1 = {m: S("S1_real", m) for m in ("FH", "A", "B")}
        crit["S1: FH・A・B が全員の明示受容で終わり、A・B の提案が pipeline19 の適用の検査を通る"] = all(s["terminated"]["reason"] == "all_explicit_accept" for s in s1.values()) and all(
            (p.get("apply_check") or {}).get("ok") for m in ("A", "B") for p in s1[m]["proposals"])
        led1 = ledger_rows(rd / "ledgers" / "S1_real.jsonl")
        p0 = [r for r in led1 if r.get("role") == "P" and str(r.get("round")) in ("0", "round0")]
        i0 = [r for r in led1 if r.get("role") == "I" and str(r.get("round")) in ("0", "round0")]
        st = lambda rows, m=None: Counter(r["status"] for r in rows if m is None or r.get("method") == m)  # noqa: E731
        crit["初発の本人役の呼び出しが方式間で共有され（2 回だけ送る）、I′ の初回解釈が A・B の間だけで共有され、FH では I′ を呼ばない"] = (
            st(p0)["ok"] == 2 and st(p0)["replayed"] == 4 and st(i0)["ok"] == 2 and st(i0)["replayed"] == 2 and not [r for r in led1 if r.get("role") == "I" and r.get("method") == "FH"] and not s1["FH"]["iprime"])
        out["sharing"] = {"persona_round0": dict(st(p0)), "iprime_round0": dict(st(i0)), "iprime_rows_FH": 0, "note": "ok＝送信、replayed＝同じ入力の再利用（送らない）"}
        # FH の入力・本人役の入力（全ての場面）
        fh_rows, p_rows = [], []
        for g, sk, ms, o in scen:
            for r in R18.Recorder18(rd / "mock_calls" / f"{g}.jsonl").rows():
                if r["role"] == "FH":
                    fh_rows.append(r["fh"])
                elif r["role"] == "P":
                    p_rows.append(r["p"])
        rb_fh = [r for g, sk, ms, o in scen if "FH" in ms for r in rebuild19(rd, g, "FH")[0] if r["role"] == "FH"]
        crit["FH の入力の履歴に公開の明示反応の欄がなく、提案理由・内部の語・方式名がない（全ての FH の呼び出し）"] = bool(fh_rows) and all(
            not x["has_reason_key"] and not x["has_audit_key"] and not x["has_internal_words"] and not x["notice_has_method_word"] for x in fh_rows) and bool(rb_fh) and all(r["history_keys"] in ([], ["round", "speaker", "text"]) and not r["has_reason"] for r in rb_fh)
        crit["本人役の入力（公開の部分）に方式の名前がなく、全ての方式で同じ鍵の構成"] = bool(p_rows) and all(not x["method_words"] for x in p_rows) and len({J(x["public_keys"]) for x in p_rows}) == 1 and len({J(x["private_keys"]) for x in p_rows}) == 1
        out["inputs"] = {"n_fh_calls": len(fh_rows), "n_persona_calls": len(p_rows), "persona_public_keys": p_rows[0]["public_keys"] if p_rows else None, "fh_history_keys": sorted({J(r["history_keys"]) for r in rb_fh})}
        # 試行の区分
        a2, a3 = S("S2_classes_FH", "FH")["attempt_log"], S("S3_classes_B", "B")["attempt_log"]
        crit["試行の区分: FH と B で、同じ並びの扱い（続行・配置なしで続行・停止）になる（S2・S3）"] = [x["action"] for x in a2] == [x["action"] for x in a3] == ["continue", "continue_no_layout", "continue", "continue_no_layout", "continue_no_layout"] and (
            [x["class"] for x in a2] == ["proposed", "invalid_content", "no_change", "no_agreement", "no_agreement"] and [x["class"] for x in a3] == ["proposed", "no_candidates", "no_change", "method_not_applicable", "no_candidates"])
        crit["配置のない試行が 2 回続くと、FH・B とも同じ理由で止まる"] = S("S2_classes_FH", "FH")["terminated"]["reason"] == S("S3_classes_B", "B")["terminated"]["reason"] == "consecutive_no_layout_attempts"
        t4f, t4b, t5 = S("S4_tech_FH", "FH")["terminated"], S("S4_tech_B", "B")["terminated"], S("S5_mismatch", "B")["terminated"]
        crit["技術失敗は FH・B とも未完了として止まり、状態不一致は実装上の異常として止まる（無効提案として続行しない）"] = (
            t4f["reason"] == t4b["reason"] == "technical_failure" and t5["reason"] == "implementation_error" and t5["class"] == "state_mismatch" and len(S("S5_mismatch", "B")["proposals"]) == 1 and len(S("S4_tech_FH", "FH")["proposals"]) == 1)
        s6 = {m: S("S6_max10", m) for m in ("FH", "B")}
        crit["S6: 10 試行の後に最終の反応を取って止まり、第 4 試行・第 4 有効案の後の状態がある"] = all(
            s["terminated"]["reason"] == "max_proposals_after_final_reaction" and s["counts"]["n_attempts"] == 10 and s["counts"]["final_reaction_collected"] and {c["kind"] for c in s["checkpoints"]} == {"after_4th_attempt", "after_4th_valid"}
            and max(u["round"] for u in s["utterances"]) == 10 for s in s6.values())
        s7 = {m: S("S7_mixed", m) for m in ("FH", "A", "B")}
        cls7 = {m: [c["classes"] for c in s["termination_checks"]] for m, s in s7.items()}
        seen7 = {x for m in cls7 for c in cls7[m] for x in c.values()}
        dirs7 = {d["direction"] for m in ("A", "B") for d in s7[m]["termination_disagreements"]}
        crit["S7: 旧案・無効な試行・対象なしへの受容、条件つき受容、保留、変更要求では終わらず、最新の有効案への全員の明示受容で終わる。I′ の読みとの不一致を両方向とも記録する"] = (
            all(s["terminated"]["reason"] == "all_explicit_accept" and all(v == "accept_latest_valid" for v in cls7[m][-1].values()) and not any(all(v == "accept_latest_valid" for v in c.values()) for c in cls7[m][:-1]) for m, s in s7.items())
            and {"accept_old_proposal", "target_missing", "conditional_accept", "hold", "request_change"} <= seen7)
        out["mixed"] = {"classes_seen": sorted(seen7), "disagreement_directions": sorted(dirs7), "note": "不一致の向き: explicit_accept_iprime_not＝明示反応は全員受容・I′ の読みは違う（共通基準で終了）、iprime_accept_explicit_not＝I′ の読みは全員受容・明示反応は違う（続行）。"
                                                                                                    "この台本で現れた向きだけを記録する（両方向の対照は v18 の dis1・dis2 で確認済み。runner19 の該当の処理は v18 と同じ）"}
        s8 = {m: S("S8_outcls", m) for m in ("FH", "B")}
        oc8 = {m: Counter(u["output_class"] for u in s["utterances"]) for m, s in s8.items()}
        ev8 = Counter(v.get("evidence_class") for v in s8["B"]["iprime"].values())
        crit["S8: 無発話・反応欄のみ・正常な空の根拠・I′ の技術失敗が別の区分で記録される"] = all(oc8[m]["reaction_only"] >= 1 and oc8[m]["no_utterance"] >= 1 for m in oc8) and ev8["normal_empty"] >= 1 and ev8["technical_failure"] >= 1 and ev8["not_called_no_utterance"] >= 1
        out["output_classes"] = {"persona": {m: dict(v) for m, v in oc8.items()}, "iprime_B": dict(ev8)}
        dl_ok = True
        for g, sk, ms, o in scen:
            for m in ms:
                s = S(g, m)
                for uu in s["utterances"]:
                    d = s["delivery"].get(uu["utterance_id"])
                    exp = [x["utterance_id"] for x in s["utterances"] if x["round"] < uu["round"] and x["person"] != uu["person"] and x["text"]]
                    dl_ok &= d is not None and d["others_utterances"] == exp and d["proposals"] == [p["proposal_id"] for p in s["proposals"]][:uu["round"]]
        crit["本人役の発話ごとに、届いていた他者の発話と提示済みの試行が記録される"] = dl_ok
        allrb, rv = [], {}
        for g, sk, ms, o in scen:
            for m in ms:
                allrb += rebuild19(rd, g, m)[0]
            rv[g] = reserve_vs_final(rd, g, ms)
        crit["全ての呼び出しで、作り直した最終送信予定本文のハッシュが実行時の記録と同じ"] = bool(allrb) and all(r["final_sha_same_as_run"] and r["bound_same_as_run"] for r in allrb)
        crit["模擬台帳の予約額と入力の上界が、最終送信予定本文から計算した値と全ての予約で同じ"] = all(v["n_reserved"] > 0 and v["n_matched"] == v["n_reserved"] for v in rv.values())
        out["final_body"] = {"n_calls_rebuilt": len(allrb), "by_role": {r_: {"n": sum(1 for x in allrb if x["role"] == r_), "bound_min": min(x["input_tokens_bound"] for x in allrb if x["role"] == r_), "bound_max": max(x["input_tokens_bound"] for x in allrb if x["role"] == r_)}
                                                                       for r_ in ("P", "I", "FH") if any(x["role"] == r_ for x in allrb)}, "reserve_vs_final": rv, "bound_rule": RN19.BOUND_RULE19,
                             "v18_gap": "v18 は予約を内部入力（システム指示なし・画像 1 枚）から、見積りを別に作り直した本文（システム指示つき・画像 2 枚）から計算していた（本人役初回 5,384 対 12,191、I′ 最大 8,951 対 22,788）。v19 は両方を build_request19 の同じ本文から計算する"}
        out["persona_prompt"] = {"chars": len(RN19.PERSONA_PROMPT19), "sha256": hashlib.sha256(RN19.PERSONA_PROMPT19.encode("utf-8")).hexdigest(), "output_spec": RN19.OUTPUT_SPEC19, "model_cfg": RN19.MODEL_CFG19,
                                 "consistency": {"persona6": "v6 の指示文（persona6.PERSONA_PROMPT）の受け入れの方針・話し方を引き継ぎ、非公開の自己申告（stance）を公開の明示反応（reaction）に置き換えた", "v18_mock": "v18 の模擬入力と同じ鍵（private・public）。配置のない試行の通知・最新の試行・物体と数量の読み方を足した",
                                                 "runner": "出力の検査（v_persona18）と同じ形。choice は 4 種"}, "status": "案（未採用）。実 LLM では未確認"}
        timing = [x for x in (res.get("S1_real") or {}).get("methods", {}).values()]
        out["timing_S1_real"] = {m: v.get("timing_sec") for m, v in ((res.get("S1_real") or {}).get("methods") or {}).items()} or "（前回の実行の状態を再利用）"
        u.criteria = crit
        doc = M.head("V19-6_runner", "runner19_no_send_check", FILES_R, criteria=crit, **out,
                     unverified=["実 LLM の本人役が指示文の案に従って reaction を出すか", "実 LLM の FH が反応欄なしの履歴でどう振る舞うか", "配置のない試行の連続の上限（2）の妥当性", "班の組の実際の私的資料・公開環境での実行"])
        u.save("v6/v6_runner.json", doc)
        u.findings = [f"試行の区分: FH と B で同じ扱い。連続 2 回の配置なしで停止、技術失敗・状態不一致は別の理由で停止", f"最終送信予定本文: {len(allrb)} 呼び出しでハッシュ一致、予約は全て同じ本文から計算", f"基準 {sum(crit.values())}/{len(crit)}"]
        u.unverified = doc["unverified"]
        M.show(crit)
        if not all(crit.values()):
            print(json.dumps({"sharing": out["sharing"], "a2": a2, "a3": a3, "t": [t4f, t4b, t5], "s6": {m: (s["terminated"], s["counts"]) for m, s in s6.items()}, "cls7": cls7, "oc8": out["output_classes"], "rv": rv,
                              "rb_bad": [r for r in allrb if not (r["final_sha_same_as_run"] and r["bound_same_as_run"])][:4], "s1": {m: s["terminated"] for m, s in s1.items()}}, ensure_ascii=False, default=str)[:5000])


COMMANDS = {"runner": cmd_runner}


# ==================================================================================== V19-7: 通算の偽通信
CAMPAIGN = [("N1x3_r1", "early", "（模擬の場面 1）"), ("N1x3_r2", "req4", "（模擬の場面 1）"), ("N1x5_r1", "early", "（模擬の場面 2）"), ("N1x5_r2", "exact4", "（模擬の場面 2）")]
CAMP_METHODS = ["FH", "A", "B"]
BUDGET0 = {"cap_usd": None, "price_in": RN19.PRICE19["conservative"]["in"], "price_out": RN19.PRICE19["conservative"]["out"], "max_out": {r: c["max_completion_tokens"] for r, c in RN19.MODEL_CFG19.items()}, "image_tokens": RN19.IMAGE_TOKENS19}


def campaign(run_dir, opts):
    """全ての場面・反復・方式を、1 つの模擬台帳で順に動かす（通算の予算・試行の上限・課金不明の通算）。上限・課金不明で止まった後の対話は始めない。"""
    run_dir = Path(run_dir)
    led = run_dir / "ledgers" / "campaign.jsonl"
    out = {"groups": {}, "stopped_by": None, "not_started": []}
    for g, sk, extra in CAMPAIGN:
        if out["stopped_by"]:
            out["not_started"].append(g)
            continue
        o = dict(opts, ledger=str(led), scene_extra=extra)
        if opts.get("stop_group") not in (None, g):
            o.pop("stop_at", None)
            o.pop("crash", None)
        _, r = run_group19((g, sk, CAMP_METHODS, str(run_dir), o))
        out["groups"][g] = r
        if r.get("stopped_by") in ("cap_reached", "budget_cap_reached", "billing_unknown_limit") or (r.get("billing_unknown_total", 0) >= opts.get("max_billing_unknown", 2)):
            out["stopped_by"] = r.get("stopped_by") or "billing_unknown_limit"
    T_ = RN19.Transport19(RL13.TempLedger(led), R18.markers18(), budget=opts.get("budget"))
    out["ledger"] = {"n_rows": len(T_.ledger.rows), "n_attempts": T_.n_attempts(), "spent_usd": T_.spent_usd(), "billing_unknown_total": T_.billing_unknown_total(), "by_status": dict(Counter(r.get("status") for r in T_.ledger.rows)),
                     "by_role_sent": dict(Counter(r.get("role") for r in T_.ledger.rows if r.get("status") == "reserved"))}
    return out


def child_main(argv):
    run_dir, opts = argv[0], json.loads(argv[1])
    out = campaign(run_dir, opts)
    Path(run_dir).mkdir(parents=True, exist_ok=True)
    (Path(run_dir) / "campaign_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def child(run_dir, opts):
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)
    p = subprocess.run([PYX, str(Path(__file__).resolve()), "child", str(run_dir), json.dumps(opts, ensure_ascii=False)], cwd=str(HERE.parent), env=env, capture_output=True, text=True)
    return p.returncode, (p.stderr or "")[-400:]


def dialogue_sig(run_dir, g, m):
    p = Path(run_dir) / "states" / f"{g}_{m}_state.json"
    if not p.exists():
        return None
    s = json.loads(p.read_text(encoding="utf-8"))
    return RL13.sha({"u": [(u["utterance_id"], u["text"], u.get("reaction_choice"), u.get("reaction_to")) for u in s["utterances"]], "p": [(x["proposal_id"], x.get("state_key"), x.get("class19")) for x in s["proposals"]], "t": (s["terminated"] or {}).get("reason")})


def open_reservations(rows):
    closed = {(r["call_id"], r.get("attempt")) for r in rows if r.get("status") in ("ok", "no_output", "invalid_output", "billing_unknown")}
    return [r for r in rows if r.get("status") == "reserved" and (r["call_id"], r.get("attempt")) not in closed]


def _case(args):
    name, opts, resume = args
    rd = RUN19 / "fakecomm" / name
    t0 = time.time()
    log = []
    if not (rd / "campaign_result.json").exists() or resume:
        rc, err = child(rd, opts)
        log.append({"run": 1, "returncode": rc, "stderr_tail": err if rc not in (0, 17, 18, 19, 21, 22) else None})
        if resume:
            n_calls_before = sum(len(R18.Recorder18(p).rows()) for p in (rd / "mock_calls").glob("*.jsonl")) if (rd / "mock_calls").exists() else 0
            o2 = {k: v for k, v in opts.items() if k not in ("stop_at", "stop_method", "stop_group", "crash")}
            rc2, err2 = child(rd, o2)
            log.append({"run": 2, "returncode": rc2, "stderr_tail": err2 if rc2 != 0 else None, "mock_calls_before_resume": n_calls_before})
    res = json.loads((rd / "campaign_result.json").read_text(encoding="utf-8")) if (rd / "campaign_result.json").exists() else None
    return name, {"log": log, "result": res, "sec": round(time.time() - t0, 1)}


FAKE_COND = {
    "request": "【7】", "purpose": "実通信を無効にしたまま、全ての場面・反復・方式・役割を 1 つの模擬台帳で通算する偽通信で、予算・台帳・最大試行数・再開・重複送信の防止・課金不明・途中停止を確かめる",
    "campaign": {"dialogues": "模擬の 2 場面 × 2 反復 × FH・A・B ＝ 12 対話（8 対話の計画は FH・B の部分）", "ledger": "1 つの模擬台帳（実際の API 台帳ではない）", "support": "代用の支援処理（速い。選択の中身は V19-6 の S1 と統制比較で確かめる）",
                 "responders": "模擬の本人役・模擬の I′・模擬の FH（台本どおり）", "send": "実 API・実承認・実台帳は使わない（PLAZA_API_DISABLED=1。実送信の経路は呼ばない）"},
    "cases": {"F1_full": "上限なしで 12 対話を通す", "F2_resume": "2 つ目の場面・反復の方式 B の途中（本人役の応答を保存した後）で中断 → 同じコマンドで再開", "F3_reserve_crash": "本人役の予約の後・応答の前で中断 → 再開",
              "F4_billing_unknown": "I′ の応答が課金不明になる発話を混ぜる（通算 2 回で以後の対話を始めない）", "F5_attempt_cap": "通算の試行の上限を小さくする", "F6_budget_cap": "通算の費用の上限を小さくする",
              "F7_boundary": "本人役の発話に評価側の識別値が混ざる台本（次の入力の最終送信予定本文の検査で止まる）"},
    "criteria": ["F1: 12 対話が全て終わり、予約の全てに精算の行があり、予約額と入力の上界が最終送信予定本文から計算した値と同じ", "F2: 中断の後の再開で、12 対話の発話・反応・配置・終了が中断なし（F1）と同じで、同じ入力への模擬の応答の呼び出しが重複しない",
                 "F3: 予約だけで応答の記録がない呼び出しは、再開で送り直さず課金不明として留保して止まる（再開の後の模擬の応答の呼び出し 0）", "F4: 課金不明が通算 2 回になった後、次の対話を始めない（送信 0）",
                 "F5: 通算の試行の上限で止まり、上限を超える試行を送らない", "F6: 通算の費用の上限で止まり、合計が上限を超えない", "F7: 境界の違反は最終送信予定本文の検査で送信の前に止まる",
                 "実際の API 台帳は開始時と同じ（行数・ハッシュ）"],
    "not_claimed": "実 API での課金・再試行・障害の挙動。模擬台帳の金額は上界からの試算",
}


def cmd_fake(a):
    from multiprocessing import Pool
    M.conditions("V19-7_fake", FAKE_COND)
    with M.Unit("V19-7_send", files=FILES_R, impl_files=IMPL_R, implemented="通算の偽通信（1 つの模擬台帳・予算と試行の上限・再開・課金不明・境界）") as u:
        bu = RX[0]["text"]
        cases = [("F1_full", {"budget": BUDGET0}, False), ("F2_resume", {"budget": BUDGET0, "stop_at": "round1:P:X", "stop_method": "B", "stop_group": "N1x3_r2"}, True),
                 ("F3_reserve_crash", {"budget": BUDGET0, "crash": {"point": "after_reserve", "role": "P", "nth": 9}, "stop_group": "N1x3_r1"}, True),
                 ("F4_billing_unknown", {"budget": BUDGET0, "bu_text": bu}, False), ("F5_attempt_cap", {"budget": BUDGET0, "cap": 40}, False), ("F6_budget_cap", {"budget": dict(BUDGET0, cap_usd=1.2)}, False)]
        with Pool(min(a.procs, len(cases))) as pool:
            res = dict(pool.imap_unordered(_case, cases, chunksize=1))
        # F7: 境界（v18 の leak の台本）
        rd7 = RUN19 / "fakecomm" / "F7_boundary"
        _, r7 = run_group19(("leak", "leak", ["B"], str(rd7), {"budget": BUDGET0}))
        crit, out = {}, {"cases": {}}
        rdF = lambda n: RUN19 / "fakecomm" / n  # noqa: E731
        L = lambda n: ledger_rows(rdF(n) / "ledgers" / "campaign.jsonl")  # noqa: E731
        f1 = res["F1_full"]["result"]
        rows1 = L("F1_full")
        rv = {g: reserve_vs_final(rdF("F1_full"), g, CAMP_METHODS, rdF("F1_full") / "ledgers" / "campaign.jsonl", scene_extra=ex) for g, _, ex in CAMPAIGN}
        done1 = all((f1["groups"][g]["methods"][m]["terminated"] or {}).get("reason") in ("all_explicit_accept", "max_proposals_after_final_reaction") for g, _, _ in CAMPAIGN for m in CAMP_METHODS)
        crit["F1: 12 対話が全て終わり、予約の全てに精算の行があり、予約額と入力の上界が最終送信予定本文から計算した値と同じ"] = done1 and not open_reservations(rows1) and all(v["n_reserved"] > 0 and v["n_matched"] == v["n_reserved"] for v in rv.values())
        out["cases"]["F1_full"] = {"ledger": f1["ledger"], "terminated": {g: {m: (f1["groups"][g]["methods"][m]["terminated"] or {}).get("reason") for m in CAMP_METHODS} for g, _, _ in CAMPAIGN}, "reserve_vs_final": rv,
                                   "n_dialogues": 12, "by_role_sent": f1["ledger"]["by_role_sent"]}
        sig1 = {(g, m): dialogue_sig(rdF("F1_full"), g, m) for g, _, _ in CAMPAIGN for m in CAMP_METHODS}
        sig2 = {(g, m): dialogue_sig(rdF("F2_resume"), g, m) for g, _, _ in CAMPAIGN for m in CAMP_METHODS}
        calls2 = [r for p in (rdF("F2_resume") / "mock_calls").glob("*.jsonl") for r in R18.Recorder18(p).rows()]
        dup2 = [k for k, v in Counter((r["role"], r["input_sha"], r["attempt"]) for r in calls2).items() if v > 1]
        calls1 = [r for p in (rdF("F1_full") / "mock_calls").glob("*.jsonl") for r in R18.Recorder18(p).rows()]
        crit["F2: 中断の後の再開で、12 対話の発話・反応・配置・終了が中断なし（F1）と同じで、同じ入力への模擬の応答の呼び出しが重複しない"] = (
            res["F2_resume"]["log"][0]["returncode"] == 17 and res["F2_resume"]["log"][1]["returncode"] == 0 and sig1 == sig2 and all(sig1.values()) and len(calls2) == len(calls1) and not open_reservations(L("F2_resume")))
        out["cases"]["F2_resume"] = {"returncodes": [x["returncode"] for x in res["F2_resume"]["log"]], "same_as_uninterrupted": sig1 == sig2, "n_mock_calls": [len(calls1), len(calls2)], "n_same_input_calls_repeated": len(dup2),
                                     "note": "同じ入力・同じ試行番号の呼び出しの繰り返しは、同じ内容の別の論理呼び出し（別の方式の同じ公開入力）を含む。総数が中断なしと同じことで重複送信がないことを見る"}
        r3 = res["F3_reserve_crash"]
        rows3 = L("F3_reserve_crash")
        bu3 = [r for r in rows3 if r.get("status") == "billing_unknown"]
        cid3 = bu3[0]["call_id"] if bu3 else None
        i_bu = next((i for i, r in enumerate(rows3) if r.get("status") == "billing_unknown"), None)
        resent3 = [r for r in rows3[(i_bu or 0) + 1:] if r.get("call_id") == cid3 and r.get("status") in ("reserved", "ok")]
        st3 = {(g, m): ((json.loads((rdF("F3_reserve_crash") / "states" / f"{g}_{m}_state.json").read_text(encoding="utf-8")).get("terminated") or {}).get("reason") if (rdF("F3_reserve_crash") / "states" / f"{g}_{m}_state.json").exists() else None)
               for g, _, _ in CAMPAIGN for m in CAMP_METHODS}
        held3 = [k for k, v in st3.items() if v and v.startswith("billing_unknown")]
        # 基準の計算（PH19-7）: 留保した呼び出しを送り直さないこと・その対話が止まること・通算の上限（2 回）に達するまで他の対話は続くことを見る（最初の計算は、通算の偽通信の全体が止まることを求めていて誤り）
        crit["F3: 予約だけで応答の記録がない呼び出しは、再開で送り直さず課金不明として留保して止まる（再開の後の模擬の応答の呼び出し 0）"] = (
            r3["log"][0]["returncode"] == 21 and len(bu3) == 1 and bu3[0].get("why") == "unresolved_reservation_on_resume" and not resent3 and len(held3) >= 1 and (r3["result"] or {}).get("ledger", {}).get("billing_unknown_total") == 1)
        out["cases"]["F3_reserve_crash"] = {"returncodes": [x["returncode"] for x in r3["log"]], "billing_unknown_rows": len(bu3), "resent_rows_for_held_call": len(resent3), "dialogues_stopped_by_billing_unknown": [f"{g}|{m}" for g, m in held3],
                                            "other_dialogues": {f"{g}|{m}": v for (g, m), v in st3.items() if (g, m) not in held3}, "billing_unknown_total": (r3["result"] or {}).get("ledger", {}).get("billing_unknown_total"),
                                            "rule": "留保した呼び出しは送り直さない。その呼び出しを要る対話は止まる（未完了。差し替えない）。課金不明が通算 2 回に達するまで、他の対話は続く"}
        f4 = res["F4_billing_unknown"]["result"]
        rows4 = L("F4_billing_unknown")
        after = [g for g in f4["not_started"]]
        sent_after = [r for r in rows4 if r.get("dialogue") in after and r.get("status") == "reserved"]
        crit["F4: 課金不明が通算 2 回になった後、次の対話を始めない（送信 0）"] = f4["ledger"]["billing_unknown_total"] == 2 and len(after) >= 1 and not sent_after
        out["cases"]["F4_billing_unknown"] = {"billing_unknown_total": f4["ledger"]["billing_unknown_total"], "not_started": after, "sent_in_not_started": len(sent_after), "stopped_by": f4["stopped_by"]}
        f5 = res["F5_attempt_cap"]["result"]
        crit["F5: 通算の試行の上限で止まり、上限を超える試行を送らない"] = f5["ledger"]["n_attempts"] == 40 and f5["stopped_by"] == "cap_reached" and len(f5["not_started"]) >= 1
        out["cases"]["F5_attempt_cap"] = {"cap": 40, "n_attempts": f5["ledger"]["n_attempts"], "stopped_by": f5["stopped_by"], "not_started": f5["not_started"]}
        f6 = res["F6_budget_cap"]["result"]
        crit["F6: 通算の費用の上限で止まり、合計が上限を超えない"] = f6["stopped_by"] == "budget_cap_reached" and f6["ledger"]["spent_usd"] <= 1.2 + 1e-9 and len(f6["not_started"]) >= 1
        out["cases"]["F6_budget_cap"] = {"cap_usd": 1.2, "spent_usd": f6["ledger"]["spent_usd"], "stopped_by": f6["stopped_by"], "not_started": f6["not_started"], "full_campaign_spent_usd": f1["ledger"]["spent_usd"]}
        rows7 = ledger_rows(rd7 / "ledgers" / "leak.jsonl")
        st7 = [r for r in rows7 if r.get("status") == "stopped_before_call"]
        crit["F7: 境界の違反は最終送信予定本文の検査で送信の前に止まる"] = (r7["methods"]["B"]["terminated"] or {}).get("reason") == "boundary_stop" and len(st7) >= 1 and any((r.get("boundary") or {}).get("final_body") for r in st7)
        out["cases"]["F7_boundary"] = {"terminated": r7["methods"]["B"]["terminated"]["reason"], "stopped_before_call_rows": len(st7), "by_final_body_scan": sum(1 for r in st7 if (r.get("boundary") or {}).get("final_body"))}
        ss = V.load(M.PROT / "start_state_pw_v19.json")["ledger"]
        led = V.ROOT / ss["path"]
        crit["実際の API 台帳は開始時と同じ（行数・ハッシュ）"] = V.file_sha(led) == ss["sha256"] and sum(1 for ln in open(led, encoding="utf-8") if ln.strip()) == ss["rows"]
        u.criteria = crit
        doc = M.head("V19-7_send", "fake_campaign", FILES_R, criteria=crit, **out, real_ledger={"rows": ss["rows"], "sha256": ss["sha256"], "unchanged": crit["実際の API 台帳は開始時と同じ（行数・ハッシュ）"]},
                     inherited_from_v18=["台帳の不一致（前の行の書き換え・別の対話の行の追加）での停止", "応答の後・台帳に書く前の中断の扱い", "適用の後・状態に入れる前の中断で二重に適用しないこと（runner19 の該当の処理は runner18 と同じ。今回は再確認していない）"],
                     unverified=["実 API での課金・再試行・障害の挙動", "承認つきの実送信口（v17 の送信管理）との接続（今回は模擬の送信口だけ）"])
        u.save("v7/v7_fake.json", doc)
        u.findings = [f"12 対話を 1 つの模擬台帳で通算。予約 {sum(v['n_reserved'] for v in rv.values())} 件が全て最終送信予定本文から計算した値と一致", f"基準 {sum(crit.values())}/{len(crit)}"]
        u.unverified = doc["unverified"]
        M.show(crit)
        if not all(crit.values()):
            print(json.dumps({k: {"log": v["log"], "stopped_by": (v["result"] or {}).get("stopped_by"), "ledger": (v["result"] or {}).get("ledger"), "not_started": (v["result"] or {}).get("not_started")} for k, v in res.items()}, ensure_ascii=False, default=str)[:4000])
            print(json.dumps(out["cases"], ensure_ascii=False, default=str)[:3000])


COMMANDS["fake"] = cmd_fake

# ==================================================================================== V19-7: 費用と時間
EST_COND = {
    "request": "【7】", "purpose": "8 対話・12 対話の想定の費用・所要時間・最大試行数・停止上限の案を、最終送信予定本文（build_request19）から計算する（送信しない）",
    "inputs": "V19-6 の S6（受容しない台本・10 試行。FH と B）の保存した状態から作り直した最終送信予定本文。実行時に記録したハッシュと合うことを確かめてから使う",
    "bound_rule": RN19.BOUND_RULE19, "prices": RN19.PRICE19, "model_cfg": RN19.MODEL_CFG19,
    "plans": {"natural_FH_B": "2 場面 × 2 反復 × FH・B ＝ 8 対話（初発と I′ の初回の解釈を共有）", "natural_FH_A_B": "2 場面 × 2 反復 × FH・A・B ＝ 12 対話"},
    "levels": {"upper": "全ての論理呼び出しが 2 試行・入力は役割の最大の上界・出力は上限いっぱい・保守的な単価（停止上限の案）", "conservative": "1 試行・入力は上界の平均・出力は上限いっぱい・保守的な単価",
               "reference": "1 試行・入力は上界の平均 × 0.254（v17 の I′ の実測の比。本人役・FH には実測がなく同じ比を仮に使う）・出力は I′ 166／本人役 200・FH 400（仮定）・公式の単価（キャッシュなし）"},
    "private_adjustment": "模擬の私的資料は短い。班の資料（1・3・5 班）の説明文のバイト数（数だけを評価側で読む）との差を、本人役の上界に足す",
    "criteria": ["作り直した最終送信予定本文のハッシュが、実行時の記録と全ての呼び出しで合う", "役割別の入力の上界（最小・平均・最大）・出力の上限・論理呼び出し数・最大試行を出す", "8 対話・12 対話の 3 つの水準の見積りと、A を加える追加の費用を出す",
                 "停止上限の案（費用・試行・課金不明・提案試行）と、少数の接続確認の案を出す", "所要時間の内訳（支援処理の計算は実測、通信の待ちは仮定）を出す", "単価は既存の確認記録の暫定値とし、実行判断時に再確認する事項を残す"],
    "not_done": ["外部照会（単価・モデル・キャッシュの扱いの再確認）", "境南の班の組の実際の場面での測定（公開環境は E13_base、私的資料は模擬＋大きさの補正）", "実 LLM の出力の長さ・待ち時間の測定"],
}


def cmd_estimate(a):
    M.conditions("V19-7_estimate", EST_COND)
    crit, out = {}, {}
    rd = RUN19 / "runner"
    rows = {m: rebuild19(rd, "S6_max10", m)[0] for m in ("FH", "B")}
    allr = [r for m in rows for r in rows[m]]
    crit["作り直した最終送信予定本文のハッシュが、実行時の記録と全ての呼び出しで合う"] = bool(allr) and all(r["final_sha_same_as_run"] and r["bound_same_as_run"] for r in allr)
    gdir = V.ROOT / ("doc/ideal" + "_image/sakaiminami")
    real_b = {g: len(json.dumps(V.load(gdir / f"group{g}.json").get("description", ""), ensure_ascii=False).encode("utf-8")) for g in (1, 3, 5)}
    mock_b = len(json.dumps(R18.MOCK_PRIVATE18["X"]["description"], ensure_ascii=False).encode("utf-8"))
    adj = max(real_b.values()) - mock_b + 600                           # 受け入れ条件の文（数行）の分の余裕 600 バイトを足す
    st = lambda xs: {"n": len(xs), "min": min(xs), "mean": round(sum(xs) / len(xs), 1), "max": max(xs)}  # noqa: E731
    P_ = [r["input_tokens_bound"] + adj for r in rows["B"] if r["role"] == "P"]
    I_ = [r["input_tokens_bound"] for r in rows["B"] if r["role"] == "I"]
    F_ = [r["input_tokens_bound"] for r in rows["FH"] if r["role"] == "FH"]
    bounds = {"P": st(P_), "I": st(I_), "FH": st(F_)}
    mo = {r: c["max_completion_tokens"] for r, c in RN19.MODEL_CFG19.items()}
    out["bounds"] = {"by_role": bounds, "max_out": mo, "persona_first_call": P_[0], "private_adjustment_bytes": adj, "private_bytes": {"mock": mock_b, "real_description_groups_1_3_5": real_b}, "n_images": {"P": 2, "I": 0, "FH": 0},
                     "by_round_P": {str(k): max(r["input_tokens_bound"] + adj for r in rows["B"] if r["role"] == "P" and r["round"] == k) for k in range(11)},
                     "v18": {"mock_reservation_persona_first": 5384, "estimate_persona_first": 12191, "mock_reservation_iprime_max": 8951, "estimate_iprime_max": 22788, "note": "v19 は予約と見積りが同じ本文なので、この差はない（V19-6・V19-7 の照合）"}}
    crit["役割別の入力の上界（最小・平均・最大）・出力の上限・論理呼び出し数・最大試行を出す"] = all(bounds[r]["n"] > 0 for r in bounds)
    R_, ROUNDS_, GROUPS = 10, 11, 4                                   # 提案試行の上限 10、反応の巡 11（初発＋10）、場面×反復 4
    calls = {"natural_FH_B": {"P": GROUPS * (2 + 2 * 2 * R_), "I": GROUPS * (2 + 1 * 2 * R_), "FH": GROUPS * R_}, "natural_FH_A_B": {"P": GROUPS * (2 + 3 * 2 * R_), "I": GROUPS * (2 + 2 * 2 * R_), "FH": GROUPS * R_}}
    pc, po = RN19.PRICE19["conservative"], RN19.PRICE19["official"]
    ref_out = {"P": 200, "I": 166, "FH": 400}
    plans = {}
    for name, c in calls.items():
        up = sum(c[r] * 2 * (bounds[r]["max"] * pc["in"] + mo[r] * pc["out"]) for r in c)
        cons = sum(c[r] * (bounds[r]["mean"] * pc["in"] + mo[r] * pc["out"]) for r in c)
        ref = sum(c[r] * (bounds[r]["mean"] * 0.254 * po["in"] + ref_out[r] * po["out"]) for r in c)
        plans[name] = {"logical_calls": c, "max_transport_attempts": {r: 2 * c[r] for r in c}, "upper_usd": round(up, 2), "conservative_usd": round(cons, 2), "reference_usd": round(ref, 2), "reference_with_regional_uplift_usd": round(ref * (1 + po["regional_uplift"]), 2),
                       "by_role_upper_usd": {r: round(c[r] * 2 * (bounds[r]["max"] * pc["in"] + mo[r] * pc["out"]), 2) for r in c}}
    add_a = {k: round(plans["natural_FH_A_B"][k] - plans["natural_FH_B"][k], 2) for k in ("upper_usd", "conservative_usd", "reference_usd")}
    out["plans"] = plans
    out["adding_A"] = {"extra_cost": add_a, "value": "更新のない提案方式（等重み）の対話全体の基準が得られる（FH 対 提案方式の差と、重み更新を含む方式との差を分けて見られる）",
                       "limit": "自然対話では方式ごとに履歴が分かれるので、A 対 B の差は重み更新だけの差にならない。重み更新だけの寄与は統制比較（V19-4）で見る", "recommendation": "8 対話（FH・B）を中心にし、A は任意"}
    crit["8 対話・12 対話の 3 つの水準の見積りと、A を加える追加の費用を出す"] = all(p["upper_usd"] > p["conservative_usd"] > p["reference_usd"] > 0 for p in plans.values())
    conn = {"calls": {"P": 1, "I": 1, "FH": 1}, "upper_usd": round(sum(2 * (bounds[r]["max"] * pc["in"] + mo[r] * pc["out"]) for r in ("P", "I", "FH")), 3),
            "purpose": "本人役の指示文の案で reaction の欄が出るか、I′ v16 が今の語彙で通るか、FH が反応欄なしの履歴で出力の形を守るかを、各 1 回で見る（結果を比較に使わない。承認が要る）"}
    out["stop_caps"] = {name: {"budget_cap_usd": p["upper_usd"], "attempt_cap": sum(p["max_transport_attempts"].values()), "max_transport_attempts_per_call": 2, "max_proposal_attempts_per_dialogue": 10, "max_consecutive_no_layout": 2, "billing_unknown_limit": 2,
                               "rule": "予約額（最終送信予定本文の上界 × 保守的な単価）の累計が上限を超える試行は送らない。課金不明は留保して送り直さない。通算 2 回で以後の対話を始めない。技術失敗・課金不明で止まった対話は未完了として数え、差し替えない"}
                        for name, p in plans.items()}
    out["connectivity_check"] = conn
    crit["停止上限の案（費用・試行・課金不明・提案試行）と、少数の接続確認の案を出す"] = all(v["budget_cap_usd"] > 0 for v in out["stop_caps"].values()) and conn["upper_usd"] > 0
    run6 = sorted((RUN19 / "v6").glob("v6_runner*.json"))
    sup = None
    if run6:
        t = V.load(run6[-1]).get("timing_S1_real")
        if isinstance(t, dict):
            sup = {m: v for m, v in t.items()}
    agg = sorted((RUN19 / "v4").glob("v4c_run*.json"))
    cs_sec = None
    if agg:
        runs = V.load(agg[-1])["runs"]
        cs_sec = {cs: round(sum(v["sec"] for k, v in runs.items() if k.endswith(cs)) / max(1, sum(1 for k in runs if k.endswith(cs))) / 3, 1) for cs in ("CS0", "CS1")}
    wait = {"P": 20, "I": 15, "FH": 40}
    tm = {}
    for name, c in calls.items():
        n_sup = GROUPS * R_ * (1 if name == "natural_FH_B" else 2)
        llm = sum(c[r] * wait[r] for r in c)
        per = (cs_sec or {}).get("CS0") or 90.0
        tm[name] = {"llm_wait_sec_assumed": llm, "support_attempts": n_sup, "support_sec_per_attempt": per, "support_sec": round(n_sup * per), "total_hours_sequential": round((llm + n_sup * per) / 3600, 1),
                    "total_hours_4_groups_parallel": round((llm + n_sup * per) / 3600 / 4, 1), "note": "通信の待ちは仮定（本人役 20 秒・I′ 15 秒・FH 40 秒／呼び出し）。支援処理は 1 提案試行あたりの選択の実測（2 人・CS0。統制比較の実行の平均）。全て最大（受容なし・10 試行）の場合"}
    out["time"] = {"plans": tm, "support_selection_measured": {"per_round_sec_controlled_comparison": cs_sec, "S1_real_timing": sup}, "controlled_comparison": "API なし。V19-4c の 12 回の実行の所要時間は v4c_run.json の sec"}
    crit["所要時間の内訳（支援処理の計算は実測、通信の待ちは仮定）を出す"] = all(v["total_hours_sequential"] > 0 for v in tm.values())
    out["recheck_before_run"] = ["単価（入力・キャッシュ読み出し・出力）と地域の加算、キャッシュの書き込みの扱い（既存の確認記録は v17 の同日の公式資料）", "モデル名・出力上限・reasoning の設定（本人役・I′・FH とも gpt-6.2-sol を第一候補。FH の出力上限 1,500 は未固定）",
                                 "画像 1 枚あたりのトークン（上界 3,000 の仮定）と detail の設定", "本人役の 1 枚目の画像（自分の模式図）の実物での大きさ", "班の組の実際の私的資料・公開環境で作った最終送信予定本文での上界の測り直し（今回は模擬＋大きさの補正）",
                                 "実送信の承認（v17 の承認は使用済み。新しい承認が要る）と、承認つきの送信口・実台帳の帰属の照合への接続"]
    crit["単価は既存の確認記録の暫定値とし、実行判断時に再確認する事項を残す"] = len(out["recheck_before_run"]) >= 5
    p, how = M.save_result("v7/v7_estimate.json", M.head("V19-7_send", "estimate_from_final_bodies", FILES_R, criteria=crit, **out))
    M.progress_update("V19-7_send", None, estimate={"output": f"runs/{M.RUN_ID}/{p}", "criteria": {"n": len(crit), "n_ok": sum(crit.values())}, "plans": {k: {q: v[q] for q in ("upper_usd", "conservative_usd", "reference_usd")} for k, v in plans.items()}})
    M.show(crit)
    print(json.dumps({"bounds": bounds, "plans": {k: {q: v[q] for q in ("logical_calls", "upper_usd", "conservative_usd", "reference_usd")} for k, v in plans.items()}, "add_A": add_a, "time": {k: v["total_hours_sequential"] for k, v in tm.items()}}, ensure_ascii=False))


COMMANDS["estimate"] = cmd_estimate

if __name__ == "__main__" and len(_ARGV) > 1 and _ARGV[1] == "child":
    child_main(_ARGV[2:])


# ==================================================================================== V19-6 の事後の追加（PH19-5）: I′ の読みとの不一致の両方向と、無効な試行への受容
def cmd_runner2(a):
    """V19-6 の条件書の場面（S1〜S8）では、I′ の読みと明示反応の不一致の両方向と、無効な試行への受容が現れなかった。v18 の台本（dis1・dis2・fhmix）を runner19 で通して確かめる。"""
    rd = RUN19 / "runner"
    scen = [("S9_dis1", "dis1", ["A", "B"], {"support": "real"}), ("S9_dis2", "dis2", ["A", "B"], {"support": "real"}), ("S10_fhmix", "fhmix", ["FH"], {"fh_plan": {2: "invalid", 3: "no_agreement"}})]
    run_scen(rd, scen, a.procs)
    S = lambda g, m: load_state(rd, g, m)  # noqa: E731
    crit, out = {}, {}
    d1 = {m: S("S9_dis1", m) for m in ("A", "B")}
    d2 = {m: S("S9_dis2", m) for m in ("A", "B")}
    out["dis1"] = {m: {"terminated": s["terminated"], "disagreements": s["termination_disagreements"], "n_proposals": len(s["proposals"])} for m, s in d1.items()}
    out["dis2"] = {m: {"terminated": s["terminated"], "disagreements": s["termination_disagreements"], "n_proposals": len(s["proposals"])} for m, s in d2.items()}
    crit["①明示反応は全員受容・I′ の読みは全員受容でない → 共通の基準で終了し、次案を作らない（不一致を記録）"] = all(
        s["terminated"]["reason"] == "all_explicit_accept" and any(d["direction"] == "explicit_accept_iprime_not" and d["action"] == "terminated_by_common_rule" and not d["next_proposal_generated"] for d in s["termination_disagreements"]) for s in d1.values())
    crit["②I′ の読みは全員受容・明示反応は全員受容でない → 止めず、通常の次案の生成へ進む（不一致を記録。無効案にしない）"] = all(
        any(d["direction"] == "iprime_accept_explicit_not" and d["next_proposal_generated"] and d["action"] == "continued_normal_proposal" for d in s["termination_disagreements"]) and s["terminated"]["reason"] == "all_explicit_accept" for s in d2.values())
    fm = S("S10_fhmix", "FH")
    cls = [c["classes"] for c in fm["termination_checks"]]
    out["fhmix"] = {"terminated": fm["terminated"], "attempt_log": fm["attempt_log"], "termination_classes": cls}
    crit["無効な試行への受容（accept_invalid_attempt）は終了にならず、配置のない試行が 2 回続いて止まる"] = any("accept_invalid_attempt" in c.values() for c in cls) and fm["terminated"]["reason"] == "consecutive_no_layout_attempts" and [x["class"] for x in fm["attempt_log"]] == [
        "proposed", "invalid_content", "no_agreement"]
    rb = [r for g, sk, ms, o in scen for m in ms for r in rebuild19(rd, g, m)[0]]
    crit["この 3 場面でも、作り直した最終送信予定本文のハッシュが実行時の記録と同じ"] = bool(rb) and all(r["final_sha_same_as_run"] and r["bound_same_as_run"] for r in rb)
    M.posthoc_add({"id": "PH19-5", "unit": "V19-6_runner", "when": "V19-6 の保存した実行（13/13）の後", "what": "I′ の読みと明示反応の不一致の両方向（v18 の台本 dis1・dis2）と、無効な試行への受容（fhmix）を runner19 で確かめる追加の 3 場面（v6b_runner_disagreement.json）",
                   "why": "V19-6 の条件書の場面 S7 では不一致が現れず、基準の文（両方向とも記録する）に対して現れた向きが 0 だった。依頼【6】は両方向の不一致と無効案の確認を求めている", "effect": "V19-6 の基準・結果は変えていない。S7 の基準は『現れた不一致を記録する』の意味でしか確かめていないことを結果書に書く"})
    p, how = M.save_result("v6/v6b_runner_disagreement.json", M.head("V19-6_runner", "runner19_disagreement_posthoc（PH19-5）", FILES_R, criteria=crit, **out))
    M.progress_update("V19-6_runner", None, posthoc_runner2={"output": f"runs/{M.RUN_ID}/{p}", "criteria": {"n": len(crit), "n_ok": sum(crit.values())}})
    M.show(crit)
    if not all(crit.values()):
        print(json.dumps(out, ensure_ascii=False, default=str)[:3000])


COMMANDS["runner2"] = cmd_runner2
