"""pw-dev-v30: 回帰（v29 の 2 対話の全時点で build30＝build29）、譲歩の件数、比較 1 件の強さと項目数、送信本文の条件の確認。無送信。本人役の本文は語の有無だけを数え、内容は出力しない。"""
import json, os, sys
from pathlib import Path
os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import spatial_step2_pw_v30_probe as PB
import spatial_step2_pw_v30_scan as SC
from plaza_backend.consensus_w29 import criteria29 as CR
from plaza_backend.consensus_w30.criteria30 import build30, weight_record30
PW, RUN = SC.PW, SC.RUN
out = {"regression": [], "strength": [], "bodies": {}}
for d, (rid, name, title) in SC.DLG.items():
    st = json.load(open(PW / "v29/runs" / rid / f"states/{name}_B_state.json", encoding="utf-8"))
    txt = {u["utterance_id"]: u["text"] for u in st["utterances"]}
    rnd = {u["utterance_id"]: u["round"] for u in st["utterances"]}
    for k in range(1, 7):
        outs = {u: v["raw"] for u, v in st["iprime"].items() if rnd[u] < k}
        box, s0 = [], PB.PL.RecordStore29

        class Store(s0):
            def __init__(self, *a, **kw):
                super().__init__(*a, **kw)
                box.append(self)
        PB.PL.RecordStore29 = Store
        try:
            PB.DS.run_downstream29(PB.SM.EN.env21("CS2"), PB.SM.EN.KB.INT12, st, outs, upto=k - 1, select=False, rules26=PB.SM.RULES26, rules28=PB.SM.RULES28, selection_rule="2", stage29="D3", lam29=0.25)
        finally:
            PB.PL.RecordStore29 = s0
        for q in "XY":
            saved = st["support_trace"][f"P{k:03d}"]["selection29"]["B"]["persons"][q]
            vals = {(i["item"], i["scope_key"]): i["base_value"] for i in saved["items"]}
            f = lambda pid, item, scope: vals.get((item, CR.skey(scope)))  # noqa: E731  値は基準案の保存値で代用（同じ値を両版に渡す）
            ev = box[-1].p[q].evidence
            a, b = CR.build29(q, ev, f"P{k-1:03d}", f, texts=txt), build30(q, ev, f"P{k-1:03d}", f, texts=txt)
            out["regression"].append({"dialogue": d, "proposal": f"P{k:03d}", "person": q, "same": a == b, "n_evidence": len(ev), "n_concession_saved": len(saved["concessions"]), "n_comparison_saved": len(saved["comparisons"])})
    pb = sorted((PW / "v29/runs" / rid / "persona_and_evaluator_only/bodies" / name).glob("*.json"))
    ib = sorted((PW / "v29/runs" / rid / "final_bodies/bodies" / name).glob("*.json"))
    sys_ = lambda p: json.load(open(p, encoding="utf-8"))["request"]["messages"][0]["content"]  # noqa: E731
    usr = lambda p: json.loads(json.load(open(p, encoding="utf-8"))["request"]["messages"][1]["content"])  # noqa: E731
    pj = [next(json.loads(x["text"]) for x in json.load(open(p, encoding="utf-8"))["request"]["messages"][1]["content"] if x.get("type") == "text") for p in pb]
    u = [usr(p) for p in ib]
    out["bodies"][d] = {"persona": len(pb), "persona_with_priority_field": sum("priority_order" in x["private"] for x in pj), "persona_with_no_need_to_rank": sum("優先順位" in sys_(p) and "必要はありません" in sys_(p) for p in pb), "persona_sees_quantities": sum("quantities_now" in x["public"] for x in pj), "persona_sees_edit_limit": sum(x["public"]["scene"].get("per_proposal_max_edits") == 2 for x in pj),
                        "iprime": len(ib), "iprime_context_only_for_reference": sum("context の発話から evidence を作らない" in sys_(p) for p in ib), "iprime_user_keys": sorted({k for x in u for k in x}), "iprime_context_keys": sorted({k for x in u for c in x["context"] for k in c})}
for K in range(2, 12):
    x = weight_record30(["a", "b"] + [f"i{n}" for n in range(K - 2)], [{"ev_id": "e", "preferred": "a", "over": "b"}], SC.WS)
    out["strength"].append({"K": K, "grid_hypotheses": x["grid_hypotheses"], "equal": round(1 / K, 4), "preferred": x["b"].get("a"), "over": x["b"].get("b"), "ratio": round(x["b"]["a"] / x["b"]["b"], 3) if x["b"] else None})
f = RUN / "evaluator_only/check_v30.json"
assert not f.exists()
f.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(len(out["regression"]), all(r["same"] for r in out["regression"]), sum(r["n_concession_saved"] for r in out["regression"]), sum(r["n_comparison_saved"] for r in out["regression"]))
print(json.dumps(out["bodies"], ensure_ascii=False, indent=0))
for s in out["strength"]: print(s)
