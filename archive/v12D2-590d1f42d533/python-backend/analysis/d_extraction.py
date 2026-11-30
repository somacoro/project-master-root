"""本比較D の抽出評価（実行できるもの: interp_gold_v1 の 33 件）。凍結した解釈器・v12 設定・interp-prompt-v4 で各1回。
別作成者の発話60件は用意されていないため未実行。ラベルは研究者の下書き（v1 時点）で、人の意図に対する正解率とは呼ばない。

実行前に決めた採点の扱い（ラベルの版と v4 の出力の違い。結果を見る前に固定）:
- temporary 項目（t01・t03）: v4 は temporary_purpose を返さない（一時的な操作は edit_exception で扱う）ため、temporary の項目は採点しない。
  代わりに edit_exception を別列に記録する（参考）。
- e03（activity 特徴）: 特徴 v1 に activity は無い（許可特徴は shade_proximity・central_openness）。期待ラベルのとおり採点するが、v1 では出せない項目として別に数える。
  python analysis/d_extraction.py --run-id D-extraction-gold-1 --approve-cost-usd 0.3
"""
import argparse
import csv
import json
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D                                    # noqa: E402
import d_recorder                                       # noqa: E402
import interp_eval as IE                                # noqa: E402
from plaza_backend.llm_interpreter import LLMInterpreter, ProviderError   # noqa: E402
from plaza_backend.session import SessionService       # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--run-id", required=True)
ap.add_argument("--approve-cost-usd", type=float, required=True)
ap.add_argument("--freeze", default=str(D.EV / "freeze_v12_D2.json"))
a = ap.parse_args()
out = D.ROOT / "doc" / "experiments" / "D" / a.run_id
if out.exists():
    sys.exit(f"{out} は既にある")
D.FREEZE = Path(a.freeze)
d_recorder.install_transport()
cfg, info = D.open_run("D-extraction", a.run_id, a.approve_cost_usd)
out.mkdir(parents=True)
(out / "record").mkdir()
d_recorder.REC.set_out(out / "record")
gold = json.loads(IE.GOLD.read_text(encoding="utf-8"))
interp = LLMInterpreter(cfg)
scene0 = SessionService(D.load_frozen_config(), tempfile.mkdtemp()).create_session(json.loads(IE.SCENE.read_text(encoding="utf-8")))["scene"]
rows = []
for it in gold["items"]:
    d_recorder.REC.trial_ctx = {"trial": it["id"]}
    interp.call_meta = {"trial": it["id"]}
    exp = {k: v for k, v in it["expected"].items() if k != "temporary"}
    with tempfile.TemporaryDirectory() as tmp:
        ctx, scene = (IE.context_for(it["pending"], tmp) if it["pending"] else (None, scene0))
        t0 = time.perf_counter()
        try:
            r = interp.interpret(scene, it["utterance"], it["selected"], context=ctx)
            got, err = IE.normalize(r), ""
        except ProviderError as e:
            r, got, err = {}, {"status": "provider_error", "action": None, "relation": None, "targets": None, "relative": None, "evidence": [], "temporary": None}, str(e)[:200]
        ok, fields = IE.compare(exp, got, "llm")
        rows.append({"id": it["id"], "split": it["split"], "category": it["category"], "utterance": it["utterance"], "match": ok,
                     **{f"ok_{k}": v for k, v in fields.items()}, "temporary_not_scored": "temporary" in it["expected"],
                     "edit_exception": r.get("edit_exception"), "feature_not_in_v1": it["id"] == "e03",
                     "got": json.dumps(got, ensure_ascii=False), "expected": json.dumps(it["expected"], ensure_ascii=False),
                     "error": err, "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "raw": (r.get("llm_meta") or {}).get("raw_response", "")})
D.write_csv(out / "results.csv", rows)
by = Counter()
for r in rows:
    by[(r["category"], r["match"])] += 1
cats = sorted({r["category"] for r in rows})
summ = {"run_id": a.run_id, **{k: info[k] for k in ("freeze_id", "used_before_usd", "run_cap_usd")}, "gold": gold["version"], "n": len(rows), "match": sum(r["match"] for r in rows),
        "by_category": {c: f"{by[(c, True)]}/{by[(c, True)] + by[(c, False)]}" for c in cats}, "by_split": {s: f"{sum(r['match'] for r in rows if r['split'] == s)}/{sum(r['split'] == s for r in rows)}" for s in ("dev", "test")},
        "mismatch_ids": [r["id"] for r in rows if not r["match"]], "provider_errors": sum(bool(r["error"]) for r in rows),
        "note": "研究者の下書きラベル（v1）との一致。人の意図に対する正解率ではない。temporary は採点しない（v4 は返さない）。dev 11 件は過去にプロンプト調整に使った",
        "api": D.api_summary(cfg, a.run_id), "recorder": d_recorder.VERSION}
(out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(summ, ensure_ascii=False, indent=1))
