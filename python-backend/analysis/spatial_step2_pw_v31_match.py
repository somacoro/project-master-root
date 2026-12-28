"""固定した意味の判断と I′ の抽出を、発話ごとに並べる（送信しない。評価側だけ）。  python analysis/spatial_step2_pw_v31_match.py <run_dir> <対話名>"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights/v31/runs/pw-v31-20261224a/evaluator_only/eval31"
COMP = {"direct_comparison", "indirect_comparison"}


def main(run_dir, d, m="B"):
    run_dir = Path(run_dir)
    st = json.loads((run_dir / "states" / f"{d}_{m}_state.json").read_text(encoding="utf-8"))
    J = json.loads((EV / run_dir.name / f"judgment_{d}.json").read_text(encoding="utf-8"))
    last, rows, C = f"round{st['round']}", [], Counter()
    for u in st["utterances"]:
        uid = u["utterance_id"]
        ev = (json.loads(st["iprime"][uid]["raw"]) if st["iprime"][uid].get("raw") else {}).get("evidence", [])
        jr = [r for r in J["rows"] if r["utterance_id"] == uid]
        x = [{"type": e["type"], "span": e["span"], "comparison": e["comparison"], "persistence": e["persistence"]} for e in ev if e.get("comparison")]
        c = [{"type": e["type"], "span": e["span"], "item": e["item"], "concession": e["concession"]} for e in ev if e.get("concession") or "concession" in e["type"]]
        jc = [r for r in jr if r["kind"] in COMP]
        k = "両方あり" if x and jc else "判断だけ" if jc else "抽出だけ" if x else "両方なし"
        C[k] += 1
        rows.append({"utterance_id": uid, "last_reaction": uid.startswith(last), "judged": [{q: r.get(q) for q in ("kind", "span", "preferred", "over", "period", "alt")} for r in jr], "extracted_comparisons": x, "extracted_concessions": c, "types": dict(Counter(e["type"] for e in ev)), "match": k})
    out = {"dialogue": d, "n_utterances": len(rows), "match": dict(C), "judged_kinds": dict(Counter(r["kind"] for r in J["rows"])), "rows": rows}
    (EV / run_dir.name / f"match_{d}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("n_utterances", "match", "judged_kinds")}, ensure_ascii=False))
    for r in rows:
        if r["match"] != "両方なし" or r["extracted_concessions"]:
            print(r["utterance_id"], r["match"], "判断", [(q["kind"], q["preferred"], q["over"], q["period"]) for q in r["judged"]], "抽出", r["extracted_comparisons"], "譲歩", r["extracted_concessions"])


if __name__ == "__main__":
    main(*sys.argv[1:3])
