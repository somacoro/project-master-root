"""D1 自然言語と構造化の対応比較（同じ配置・台本の 30 試行だけ。追加APIなし）。どこで差が生じたかを段階ごとに分ける。
  段階: 抽出（根拠の特徴・極性）→ 保持範囲（scope）→ 台本の進行（提案・採用・確認）→ 更新（状態の重み）→ 候補集合 → 選択
  python analysis/d1_nl_compare.py D1-nl-1 D1-structured-1
"""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_common as D                     # noqa: E402
import run_D1 as R                       # noqa: E402

nl, st = sys.argv[1], sys.argv[2]
base = D.ROOT / "doc" / "experiments" / "D"
out = base / nl / "vs_structured"
out.mkdir()
A = {json.loads(l)["trial"]: json.loads(l) for l in open(base / nl / "record" / "trials.jsonl", encoding="utf-8")}
B = {json.loads(l)["trial"]: json.loads(l) for l in open(base / st / "trace" / "trials.jsonl", encoding="utf-8")}
rows = lambda run: list(csv.DictReader(open(base / run / "fixed_input.csv", encoding="utf-8-sig")))
FA, FB = rows(nl), rows(st)
LIDS = {"差分": "explicit_retained_delta", "直接": "explicit_direct_state"}
PARTS = {"一般": "weights", "方針": "task_weights", "評価": "evaluation_weights"}
CONDS = ("no_preference", "explicit_delta", "explicit_direct", "history_llm")


def ev_key(evs):
    return sorted((e["feature_id"], e["polarity"], e["scope"]) for e in evs)


def gap(rs, t, c):
    v = [float(r["gap"]) for r in rs if r["trial"] == t and r["condition"] == c and r["status"] == "ok"]
    return sum(v) / len(v) if v else None


def cid(rs, t, c):
    return {r["candidate_id"] for r in rs if r["trial"] == t and r["condition"] == c and r["status"] == "ok"}


res, stage_counts = [], Counter()
for tn, a in A.items():
    ts = tn.replace("/nl", "/structured")
    b = B[ts]
    lay, prof, scen, _ = tn.split("/")
    exp = [ev for s in R.scenarios(prof)[scen] for ev in (s["evidence"] or [])]
    got_a = ev_key(a["evidence"])
    feat_a = sorted((f, p) for f, p, _ in got_a)
    feat_e = sorted((e["feature_id"], e["polarity"]) for e in exp)
    extraction = "一致" if feat_a == feat_e else ("未抽出" if len(feat_a) < len(feat_e) else "余分・違い")
    scope = "一致" if got_a == ev_key(exp) else ("範囲違い" if extraction == "一致" else "—")
    prog_a = [x["status"] for x in a["rows"] and []]  # 台本の進行は steps から
    sa = [x for x in json.load(open(base / nl / "record" / "recorder.json"))["argv"]] and None
    steps_a = [s for s in csv.DictReader(open(base / nl / "steps.csv", encoding="utf-8-sig")) if s["trial"] == tn]
    steps_b = [s for s in csv.DictReader(open(base / st / "steps.csv", encoding="utf-8-sig")) if s["trial"] == ts]
    progress = "一致" if [s["status"] for s in steps_a] == [s["status"] for s in steps_b] else "違い"
    adopted = (len(a["learning_inputs"]), len(b["learning_inputs"]))
    upd = {}
    for ln, lid in LIDS.items():
        for pn, pk in PARTS.items():
            wa, wb = a["learners"][lid][pk], b["learners"][lid][pk]
            upd[f"{ln}{pn}"] = max(abs(wa[k] - wb[k]) for k in wa)
    update_same = all(v < 1e-9 for v in upd.values())
    csid = (next(r["candidate_set_id"] for r in FA if r["trial"] == tn), next(r["candidate_set_id"] for r in FB if r["trial"] == ts))
    sel = {c: (cid(FA, tn, c), cid(FB, ts, c)) for c in CONDS}
    g = {c: (gap(FA, tn, c), gap(FB, ts, c)) for c in CONDS}
    # 最初に違いが生じた段階
    if extraction != "一致":
        first = "抽出"
    elif scope != "一致":
        first = "保持範囲"
    elif progress != "一致":
        first = "台本の進行（確認・提案）"
    elif not update_same:
        first = "更新"
    elif csid[0] != csid[1]:
        first = "候補集合"
    else:
        first = "なし（状態・候補とも同じ）"
    stage_counts[first] += 1
    res.append({"trial": tn, "layout": lay, "profile": prof, "scenario": scen, "first_difference": first, "extraction": extraction, "scope": scope,
                "expected_evidence": " ".join(f"{f}{p:+d}:{s}" for f, p, s in ev_key(exp)), "nl_evidence": " ".join(f"{f}{p:+d}:{s}" for f, p, s in got_a),
                "nl_evidence_status": " ".join(e["status"] for e in a["evidence"]),
                "nl_steps": " ".join(s["status"] for s in steps_a), "structured_steps": " ".join(s["status"] for s in steps_b),
                "adopted_nl_vs_structured": f"{adopted[0]}/{adopted[1]}", "same_candidate_set": csid[0] == csid[1],
                **{f"dw_{k}": round(v, 4) for k, v in upd.items()},
                **{f"sel_same_{c}": sel[c][0] <= sel[c][1] for c in CONDS},   # 自然言語の選択が構造化（履歴は2回）のどれかと同じ
                "history_nl": " ".join(sorted(sel["history_llm"][0])), "history_structured": " ".join(sorted(sel["history_llm"][1])),
                **{f"gap_nl_{c}": round(g[c][0], 4) for c in CONDS}, **{f"gap_st_{c}": round(g[c][1], 4) for c in CONDS}})
D.write_csv(out / "per_trial.csv", res)
summ = {"trials": len(res), "first_difference": dict(stage_counts),
        "same_candidate_set": sum(r["same_candidate_set"] for r in res),
        "selection_same": {c: sum(r[f"sel_same_{c}"] for r in res) for c in CONDS},
        "mean_gap": {c: {"nl": round(sum(r[f"gap_nl_{c}"] for r in res) / len(res), 4), "structured": round(sum(r[f"gap_st_{c}"] for r in res) / len(res), 4)} for c in CONDS},
        "extraction": dict(Counter(r["extraction"] for r in res)), "scope": dict(Counter(r["scope"] for r in res)),
        "note": "構造化の範囲ラベルは実験者が与えた台本の一部で、人の意図の正解ではない。履歴LLM の構造化は2回の平均、自然言語は1回"}
(out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(summ, ensure_ascii=False, indent=1))
