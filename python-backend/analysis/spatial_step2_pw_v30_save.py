"""pw-dev-v30: 固定した意味判断と現行の抽出の照合、適用経路の探り（P1〜P5）の結果を保存する。無送信。"""
import json
from collections import Counter
import spatial_step2_pw_v30_compare as C
import spatial_step2_pw_v30_probe as P
ann, st, ev = C.load()
rows = []
for i, a in ann.items():
    es = ev[i]
    n_c = sum(bool(e.get("comparison")) for e in es)
    n_k = sum(e["type"] == "conditional_concession" for e in es)
    assert a["cmp"][0] == "C"
    rows.append({"id": i, "src": a["src"], "dialogue": a["dialogue"], "judgement": a["cmp"][0], "why": a["cmp"][1], "alt": [{k: x[k] for k in ("kind", "preferred", "over", "persistence", "basis", "why_not", "history")} for x in a.get("alt") or []],
                 "extracted": {"n_evidence": len(es), "types": dict(Counter(e["type"] for e in es)), "n_comparison": n_c, "n_concession": n_k, "unsupported": [e["span"] for e in es if e["type"].startswith("unsupported")]},
                 "agree_on_comparison": (n_c + n_k == 0) == (a["cmp"][0] == "C"), "cause": "none_stated" if n_c + n_k == 0 else "check"})
out = {"note": "判断は抽出を見る前に固定（annotation_v30.json）。注釈者は開発担当の AI 1 名で、盲検でも独立した人手注釈でもない", "n": len(rows), "summary": {"judgement": dict(Counter(r["judgement"] for r in rows)), "agree_on_comparison": sum(r["agree_on_comparison"] for r in rows), "cause": dict(Counter(r["cause"] for r in rows)), "with_alt": sum(bool(r["alt"]) for r in rows), "alt_kind": dict(Counter(x["kind"] for r in rows for x in r["alt"]))}, "rows": rows}
f = C.RUN / "s1/match_v30.json"
assert not f.exists()
f.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(out["summary"], sum(len(r["extracted"]["unsupported"]) for r in rows), sum(r["extracted"]["n_evidence"] for r in rows))
for r in rows:
    if r["extracted"]["unsupported"]: print(r["id"], r["extracted"]["unsupported"])
pr = {}
for name, (t, k) in P.CASES.items():
    s, rec = P.run(t, k)
    v = P.view(s, "X", f"P{k:03d}")
    pr[name] = {"turns": {f"round{r}-{p}": x[0] for (r, p), x in t.items()}, "items": v["items"], "K": v["K"], "n_hyp": v["n_hyp"], "comparisons_passed": [{k2: c.get(k2) for k2 in ("ev_id", "preferred", "over", "situational")} for c in v["comparisons_passed"]], "applied": v["applied"], "set_aside": v["set_aside"], "b": v["b"], "relief_if": [(c["item"], c["type"], c["relief_if"]) for c in v["criteria"] if c.get("relief_if")], "concessions": v["concessions"]}
g = C.RUN / "s1/probe_v30.json"
assert not g.exists()
g.write_text(json.dumps({"note": "人工の発話と人工の応答を v29 の本体（変更なし）に通した。実 LLM の抽出精度の確認ではない", "cases": pr}, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
print(len(pr))
