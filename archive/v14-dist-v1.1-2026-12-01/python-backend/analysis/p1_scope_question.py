"""P1型（範囲不明）の扱いの整理（APIを呼ばない）: 一問確認が何回・どこで出るか、具体操作への好みの影響、P1とP5の不発の理由の記録。"""
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
E = ROOT / "doc" / "experiments" / "persona_dialogue"
man = json.loads((E / "dev-C-manifest.json").read_text(encoding="utf-8"))


def main():
    rows, ops, why = [], [], []
    for d in man["dialogs"]:
        if not d["in_comparison"]:
            continue
        ev = [json.loads(l) for l in open(E / d["run"] / "sessions" / d["dialog_id"].replace("/", "__") / "events.jsonl", encoding="utf-8")]
        amb = next(i for i, e in enumerate(ev) if e["event_type"] == "proposal_presented" and e["intent"]["relation_id"] == "relocate_free"
                   and e["changed_object_ids"] == ["bench-002"])
        evd = [(i, e["evidence"]) for i, e in enumerate(ev) if e["event_type"] == "evidence_recorded"]
        q = []                                   # 一問確認の規則案: uncertain の根拠が記録され、同じ特徴で課題内にまだ尋ねていないとき
        for i, x in evd:
            if x["scope"] == "uncertain" and x["feature_id"] not in [z for z, _ in q]:
                q.append((x["feature_id"], "任せる前" if i < amb else "任せた後"))
        rows.append({"dialog": d["dialog_id"], "evidence_before_delegation": " ".join(f"{x['feature_id']}{x['polarity']:+d}:{x['scope']}" for i, x in evd if i < amb),
                     "questions": len(q), "before_delegation": sum(w == "任せる前" for _, w in q)})
        pid = d["dialog_id"][:2]
        if pid in ("P1", "P5"):
            why.append({"dialog": d["dialog_id"], "utterances_before": [e["utterance"] for e in ev[:amb] if e["event_type"] == "utterance_received"],
                        "evidence_before": rows[-1]["evidence_before_delegation"] or "なし",
                        "raw_evidence_before": [json.loads(e["interpretation"]["llm_meta"]["raw_response"]).get("evidence") for e in ev[:amb]
                                                if e["event_type"] == "interpretation_completed" and e["interpretation"].get("llm_meta")]})
        pres = {e["proposal_id"]: e for e in ev if e["event_type"] == "proposal_presented"}
        for c in (e for e in ev if e["event_type"] == "candidates_generated"):
            p = pres[c["proposal_id"]]
            if p["intent"]["relation_id"] == "relocate_free" or "explicit" not in d["dialog_id"]:
                continue
            mv = {x["candidate_id"]: x["moved_m"] for x in c["candidates"]}
            z = c["comparison_selections"]["no_preference"]["candidate_id"]
            ops.append({"dialog": d["dialog_id"], "relation": p["intent"]["relation_id"], "small": bool(p["intent"].get("amount_word")),
                        "differs": c["selection"]["candidate_id"] != z, "extra_move_m": round(mv[c["selection"]["candidate_id"]] - mv[z], 2)})
    dev = [json.loads(l) for l in open(ROOT / "doc/research/scope_v3/dev-v4-1/responses.jsonl", encoding="utf-8")]
    un = [json.loads(l) for l in open(ROOT / "doc/research/scope_v3/unseen-v4-1/responses.jsonl", encoding="utf-8")]
    cnt = lambda rs: dict(Counter(e["scope"] for r in rs for e in r.get("evidence_after_validation") or []))
    out = {"dialogs": rows, "questions_total": sum(r["questions"] for r in rows), "dialogs_with_question": sum(r["questions"] > 0 for r in rows),
           "by_persona": {p: sum(r["questions"] for r in rows if r["dialog"].startswith(p)) for p in ("P1", "P2", "P4", "P5")},
           "scope_counts": {"dev_v4_31件": cnt(dev), "unseen_v4_43件": cnt(un)},
           "concrete_operations_in_explicit_dialogs": {"n": len(ops), "differs_from_no_preference": sum(o["differs"] for o in ops),
                                                       "extra_move_ge_1m": sum(o["extra_move_m"] >= 1 for o in ops), "rows": [o for o in ops if o["differs"]]},
           "why_P1_P5": why}
    (ROOT / "doc" / "research" / "pre_D" / "p1_scope_question.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k in ("questions_total", "dialogs_with_question", "by_persona", "scope_counts", "concrete_operations_in_explicit_dialogs"):
        print(k, json.dumps(out[k], ensure_ascii=False))
    for w in why:
        print(w["dialog"][:2], w["dialog"].split("/")[2][-14:], w["evidence_before"], w["raw_evidence_before"])


main()
