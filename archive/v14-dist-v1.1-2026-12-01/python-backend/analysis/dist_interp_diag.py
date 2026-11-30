"""距離の発話の解釈の診断（C1）。版: dist-interp-diag-v1。utterances_v1.json の split（eval/dev）を interp-prompt-v5 で各1回解釈し、
研究者の下書きラベルと比べる（正解率とは呼ばない）。門・記録層は dist_persona と共通（未承認なら拒否）。
  python analysis/dist_interp_diag.py --run-id dist-C1-eval --split eval --approve-cost-usd 0.15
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
from plaza_backend.llm_interpreter import LLMInterpreter     # noqa: E402
from plaza_backend.session import SessionService             # noqa: E402

SCENE = json.loads((BACKEND_ROOT.parent / "doc" / "examples" / "scene.example.json").read_text(encoding="utf-8"))
UTT = P.DV / "utterances_v1.json"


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


def main(argv=None, transport=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--split", choices=["dev", "eval"], required=True)
    ap.add_argument("--approve-cost-usd", type=float)
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--budget", default=str(P.DV / "budget_dist.json"))
    ap.add_argument("--freeze", default=str(P.DV / "freeze_dist_persona.json"))
    ap.add_argument("--out-root", default=str(P.DV))
    a = ap.parse_args(argv)
    if a.fake != (transport is not None):
        sys.exit("偽の transport は --fake の時だけ（実通信へ落ちない）")
    out = Path(a.out_root) / a.run_id
    if out.exists():
        sys.exit(f"{out} は既にある")
    cfg, info = P.gate(load_config(), a.budget, a.freeze, a.approve_cost_usd, a.run_id)
    d_recorder.REC.__init__()
    d_recorder.install_transport(transport)
    out.mkdir(parents=True)
    (out / "record").mkdir()
    d_recorder.REC.set_out(out / "record")
    it = LLMInterpreter(cfg)
    items = [x for x in json.loads(UTT.read_text(encoding="utf-8"))["items"] if x["split"] == a.split]
    rows = []
    for x in items:
        d_recorder.REC.trial_ctx = {"item": x["id"]}
        it.call_meta = {"item": x["id"]}
        scene, ctx = context(x)
        try:
            r = it.interpret(scene, x["utterance"], [], context=ctx)
            got = {"distance_kind": (r.get("distance_feedback") or {}).get("kind"),
                   "scope": ((r.get("distance_feedback") or {}).get("scope") or {}).get("kind"),
                   "scope_answer": (r.get("scope_answer") or {}).get("answer"), "continues_previous": bool(r.get("continues_previous")),
                   "distance_retract": bool(r.get("distance_retract"))}
            err = ""
        except Exception as e:      # 失敗は失敗として数える（別方式へ切り替えない）
            got, err = {}, repr(e)[:200]
        exp = x["expected"]
        match = (not err) and all(got.get(k) == v for k, v in exp.items() if k != "scope" or v is not None)
        rows.append({"id": x["id"], "utterance": x["utterance"], "match_draft_label": int(match), "error": err,
                     **{f"exp_{k}": v for k, v in exp.items()}, **{f"got_{k}": v for k, v in got.items()}, "note": x.get("note", "")})
    P._write(out / "results.csv", rows)
    (out / "summary.json").write_text(json.dumps({"version": "dist-interp-diag-v1", "split": a.split, "n": len(rows), "match_draft_label": sum(r["match_draft_label"] for r in rows),
                                                  "errors": sum(bool(r["error"]) for r in rows), **info,
                                                  "note": "研究者の下書きラベル（Claude 作成）との一致。人の意図に対する正解率ではない"}, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    main()
