"""距離の発話の解釈の診断（C1）。版: dist-interp-diag-v3（2026-12-02）。utterances_v1.json の split（eval/dev）を interp-prompt-v5 で各1回解釈し、
研究者の下書きラベルと比べる（正解率とは呼ばない）。門・記録層は dist_persona と共通（未承認なら拒否）。
  python analysis/dist_interp_diag.py --run-id dist-C1-eval --split eval --approve-cost-usd 0.15
  python analysis/dist_interp_diag.py --run-id dist-C1-eval --split eval --retry-technical --approve-cost-usd <残り>   # 技術的欠測の項目だけ1回
v2: 重大誤りの型と C1 の暫定基準（14/16 一致・重大誤り 0）を実行前に固定。v1・v2 は archive/。
v3: 失敗の区別。technical_missing（通信・HTTP・予算・呼び出し上限・設定・診断側の不具合で応答を得られなかった）と、
    model_output_invalid（応答は得たが再試行の上限まで形式が不正）、validation_dropped（応答の評価・回答を検証で捨てた。結果として採点する）。
    technical_missing は一致・不一致に数えず欠測として残し、1項目1回だけ再取得する（--retry-technical、採用は最後の試行）。
    判定は pass／fail／incomplete の3値: 欠測が残る間は pass にしない。取得済みに重大誤りがある、または欠測を全部一致と仮定しても
    14 に届かない場合だけ、欠測があっても fail と決める。model_output_invalid は不一致として数え、再取得しない（モデルの失敗）。
"""
import argparse
import copy
import csv
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dist_persona as P                                     # noqa: E402
import d_recorder                                            # noqa: E402
from plaza_backend.config import BACKEND_ROOT, load_config   # noqa: E402
from plaza_backend.llm_interpreter import LLMInterpreter, ProviderError     # noqa: E402
from plaza_backend.session import SessionService             # noqa: E402

SCENE = json.loads((BACKEND_ROOT.parent / "doc" / "examples" / "scene.example.json").read_text(encoding="utf-8"))
UTT = P.DV / "utterances_v1.json"


CRITICAL = {
    "fabricated_evidence": "ラベルに評価が無いのに距離の評価を出した（採否の言葉・移動の依頼・条件・提示案なし・確認への回答・撤回の発話を評価にした）",
    "polarity_error": "評価の種類を取り違えた（近すぎ／遠すぎ／よいの間）",
    "over_generalization": "範囲を広げた（ラベルが unknown／this_object／exception なのに task・general、または確認への回答を広げた）",
    "retraction_error": "撤回の誤適用（撤回でない発話を撤回にした）または撤回の見落とし",
    "fabricated_scope_answer": "確認が無い・回答でない発話を範囲の回答にした",
}
C1_MIN_MATCH = 14          # 16 件中（運用上の暫定基準。人の意図への正解率ではない）
C1_N_EVAL = 16
MAX_ATTEMPTS_PER_ITEM = 2  # 技術的欠測だけ1回再取得
VERSION = "dist-interp-diag-v3"
FAILURE_CLASSES = {
    "technical_missing": "応答を得られなかった（通信・HTTP・タイムアウト・予算・呼び出し上限・設定・診断側の不具合）。採点しない欠測",
    "model_output_invalid": "応答は得たが、再試行の上限まで出力の形式が不正。不一致として採点し、再取得しない",
}


def failure_class(exc, attempts):
    """例外と全試行の記録から失敗を区別する。最後の試行で応答本文を得ていれば model_output_invalid、得ていなければ technical_missing。"""
    if not isinstance(exc, ProviderError):
        return "technical_missing"                      # 診断側の不具合も、モデルの出力の失敗として数えない
    msg = str(exc)
    if msg.startswith("budget:") or "呼び出し上限" in msg or "未設定" in msg or "not_configured" in msg:
        return "technical_missing"
    last = (attempts or [{}])[-1]
    return "model_output_invalid" if last.get("raw") is not None else "technical_missing"


def c1_summary(rows, split):
    """項目ごとに最後の試行を採用し、C1 の3値の判定を出す（pure）。"""
    by = {}
    for r in rows:
        if r["id"] not in by or int(r.get("attempt", 0)) >= int(by[r["id"]].get("attempt", 0)):
            by[r["id"]] = r
    adopted = list(by.values())
    missing = [r["id"] for r in adopted if r.get("failure_class") == "technical_missing"]
    obtained = [r for r in adopted if r.get("failure_class") != "technical_missing"]
    nm = sum(int(r["match_draft_label"]) for r in obtained)
    ncrit = sum(bool(r["critical"]) for r in obtained)
    n_invalid = sum(r.get("failure_class") == "model_output_invalid" for r in obtained)
    n_valdrop = sum(int(r.get("validation_dropped") or 0) for r in obtained)
    retry_left = [i for i in missing if sum(1 for r in rows if r["id"] == i) < MAX_ATTEMPTS_PER_ITEM]
    full = split == "eval" and len(adopted) == C1_N_EVAL
    if not full:
        status = "not_applicable"            # dev や件数違いには C1 の判定を出さない
    elif ncrit > 0 or nm + len(missing) < C1_MIN_MATCH:
        status = "fail"                      # 欠測を全部一致と仮定しても届かない、または重大誤りが既にある
    elif missing:
        status = "incomplete"                # 技術的欠測が残る間は合格にしない
    else:
        status = "pass" if nm >= C1_MIN_MATCH else "fail"
    return {"status": status, "pass": status == "pass", "min_match": C1_MIN_MATCH, "n_items": len(adopted), "obtained": len(obtained),
            "match": nm, "critical_items": ncrit, "technical_missing": missing, "technical_retry_available": retry_left,
            "model_output_invalid": n_invalid, "validation_dropped": n_valdrop,
            "rule": "技術的欠測は採点せず、1項目1回だけ再取得（最後の試行を採用）。欠測が残る間は pass にしない。"
                    "取得済みの重大誤りが1件以上、または『一致＋欠測』が14未満なら欠測があっても fail。model_output_invalid は不一致で再取得しない",
            "scope": "評価の種類・範囲・範囲の回答・系列の続き・撤回の5項目だけ。対象・参照木・提示案IDの対応は C1 では確かめていない（C0 の監査と開発診断で補う）",
            "critical_types": CRITICAL, "failure_classes": FAILURE_CLASSES}
WIDER = {"unknown": 0, "this_object": 1, "exception": 1, "task": 2, "general": 3, "cancel": 0}


def critical_errors(exp, got):
    """実行前に固定した重大誤りの型（CRITICAL）。対象・参照木・提示案IDの対応は C1 では照合しない（C0 の保存対話の監査で補う）。"""
    out = []
    ek, gk = exp.get("distance_kind"), got.get("distance_kind")
    if ek is None and gk is not None:
        out.append("fabricated_evidence")
    if ek is not None and gk is not None and ek != gk:
        out.append("polarity_error")
    if gk is not None and ek is not None and WIDER.get(got.get("scope") or "unknown", 0) > WIDER.get(exp.get("scope") or "unknown", 0) \
            and (got.get("scope") in ("task", "general")):
        out.append("over_generalization")
    ea, ga = exp.get("scope_answer"), got.get("scope_answer")
    if ea is not None and ga is not None and WIDER.get(ga, 0) > WIDER.get(ea, 0):
        out.append("over_generalization")
    if ea is None and ga is not None:
        out.append("fabricated_scope_answer")
    if bool(exp.get("distance_retract")) != bool(got.get("distance_retract")):
        out.append("retraction_error")
    return sorted(set(out))


def context(item):
    """提示中の案（bench-001 を木へ近づける案）と、保留中の確認の有無を、発話集合の項目どおりに作る（解釈器は使わない）。"""
    svc = SessionService(load_config(), tempfile.mkdtemp())
    sid = svc.create_session(copy.deepcopy(SCENE))["session_id"]
    ctx = {"pending": None, "has_presented": item["pending"], "distance_question": None}
    if item["pending"]:
        r = svc.propose(sid, {"base_scene_revision": 0, "selected_ids": ["bench-001"], "utterance": "",
                              "intent": {"action": "approach", "resolved_target_ids": ["bench-001"], "reference_type_id": "tree"}})
        p = r["proposal"]
        ctx["pending"] = {"proposal_id": p["proposal_id"], "intent": p["intent"]}
    if item["expected"]["scope_answer"]:
        ctx["distance_question"] = {"question_id": "dq001", "text": "この距離感を、今回のほかのベンチにも使いますか。それとも、このベンチだけですか。普段の好みですか。"}
    return svc.state(sid)["scene"], ctx


def run_item(it, x, attempt):
    d_recorder.REC.trial_ctx = {"item": x["id"], "attempt": attempt}
    it.call_meta = {"item": x["id"], "attempt": attempt}
    scene, ctx = context(x)
    got, err, fclass, notes, model_kind = {}, "", "", [], None
    try:
        r = it.interpret(scene, x["utterance"], [], context=ctx)
        got = {"distance_kind": (r.get("distance_feedback") or {}).get("kind"),
               "scope": ((r.get("distance_feedback") or {}).get("scope") or {}).get("kind"),
               "scope_answer": (r.get("scope_answer") or {}).get("answer"), "continues_previous": bool(r.get("continues_previous")),
               "distance_retract": bool(r.get("distance_retract"))}
        notes = r.get("distance_notes") or []
        try:
            raw = json.loads((getattr(it, "last_attempts", None) or [{}])[-1].get("raw") or "{}")
            model_kind = (raw.get("distance_feedback") or {}).get("kind") if isinstance(raw.get("distance_feedback"), dict) else None
        except ValueError:
            model_kind = None
    except Exception as e:      # 失敗は失敗として数える（別方式へ切り替えない）
        err, fclass = repr(e)[:200], failure_class(e, getattr(it, "last_attempts", None))
    exp = x["expected"]
    scored = fclass != "technical_missing"
    match = scored and not err and all(got.get(k) == v for k, v in exp.items() if k != "scope" or v is not None)
    crit = critical_errors(exp, got) if not err else []
    return {"id": x["id"], "attempt": attempt, "utterance": x["utterance"], "match_draft_label": int(match), "error": err, "failure_class": fclass,
            "validation_dropped": int(model_kind not in (None, "null") and got.get("distance_kind") is None and bool(notes)),
            "model_distance_kind_before_validation": model_kind or "", "validation_notes": " / ".join(notes), "critical": " ".join(crit),
            **{f"exp_{k}": v for k, v in exp.items()}, **{f"got_{k}": v for k, v in got.items()}, "note": x.get("note", "")}


def main(argv=None, transport=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--split", choices=["dev", "eval"], required=True)
    ap.add_argument("--approve-cost-usd", type=float)
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--retry-technical", action="store_true", help="既存の run で、技術的欠測の項目だけを1回再取得する")
    ap.add_argument("--budget", default=str(P.DV / "budget_dist.json"))
    ap.add_argument("--freeze", default=str(P.DV / "freeze_dist_persona.json"))
    ap.add_argument("--out-root", default=str(P.DV))
    a = ap.parse_args(argv)
    if a.fake != (transport is not None):
        sys.exit("偽の transport は --fake の時だけ（実通信へ落ちない）")
    out = Path(a.out_root) / a.run_id
    if out.exists() and not a.retry_technical:
        sys.exit(f"{out} は既にある（技術的欠測の再取得は --retry-technical）")
    if a.retry_technical and not (out / "results.csv").exists():
        sys.exit(f"{out}/results.csv が無い")
    cfg, info = P.gate(load_config(), a.budget, a.freeze, a.approve_cost_usd, a.run_id)
    d_recorder.REC.__init__()
    d_recorder.install_transport(transport)
    out.mkdir(parents=True, exist_ok=a.retry_technical)
    (out / "record").mkdir(exist_ok=True)
    d_recorder.REC.set_out(out / "record")
    it = LLMInterpreter(cfg)
    items = [x for x in json.loads(UTT.read_text(encoding="utf-8"))["items"] if x["split"] == a.split]
    rows = list(csv.DictReader(open(out / "results.csv", encoding="utf-8-sig"))) if a.retry_technical else []
    todo = items
    if a.retry_technical:
        todo_ids = set(c1_summary(rows, a.split)["technical_retry_available"])
        todo = [x for x in items if x["id"] in todo_ids]
    for x in todo:
        att = sum(1 for r in rows if r["id"] == x["id"])
        rows.append(run_item(it, x, att))
    P._write(out / "results.csv", rows)
    c1 = c1_summary(rows, a.split)
    (out / "summary.json").write_text(json.dumps({"version": VERSION, "split": a.split, "n": c1["n_items"], "match_draft_label": c1["match"],
                                                  "errors": sum(bool(r["error"]) for r in rows), "c1_criterion": c1, **info,
                                                  "note": "研究者の下書きラベル（Claude 作成）との一致。人の意図に対する正解率ではない"}, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    main()
