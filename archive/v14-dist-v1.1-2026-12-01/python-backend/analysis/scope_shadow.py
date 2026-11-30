"""対話確認C: 各対話の最初の任せる依頼で、同じ候補集合に対する両方式の選択と、範囲不明の扱いの感度（APIを呼ばない）。
各対話の経路はその条件の提案で決まっている。影の状態は候補選択に使われていない。
"""
import csv
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dialogue_metrics import ambiguous_quality, is_delegation                    # noqa: E402
from plaza_backend.learners import effective_weights, make_learner, scoped_evidence, step_scoped   # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
E = ROOT / "doc" / "experiments" / "persona_dialogue"
DIAG = math.hypot(20, 10)
LID = {"差分": "explicit_retained_delta", "直接": "explicit_direct_state", "案A(補助)": "explicit_net_delta"}


def pick(cands, w, lam=0.1):
    """planner.rank と同じ順位規則（U_w − λ·変更コスト、同点は変更コスト小→生成順）。"""
    return sorted(cands, key=lambda c: (-round(sum(w[k] * (c["features"].get(k) or 0) for k in w) - lam * c["change_cost"], 12),
                                        round(c["change_cost"], 12), c["candidate_id"]))[0]["candidate_id"]


def relabeled_state(events, upto, ls, lid, scopes):
    """指定した範囲の根拠を task_policy とみなして、任せる依頼の時点の有効な重みを作り直す。"""
    ln = make_learner(lid, ls)
    f = list(ls_feats)
    rec = {"weights": {k: 0.0 for k in f}, "state": None, "task_weights": {k: 0.0 for k in f}, "task_state": None}
    evid = []
    for e in events[:upto]:
        if e["event_type"] == "evidence_recorded":
            evid.append(e["evidence"])
        elif e["event_type"] == "learning_updated":
            inp = dict(e["learning_input"])
            inp["evidence"] = [{**x, "scope": "task_policy" if x["scope"] in scopes else x["scope"],
                                "status": "active" if x["scope"] in scopes else x["status"]} for x in inp["evidence"]]
            rec, _, _ = step_scoped(ln, rec, inp, ls)
    cur = [{**x, "scope": "task_policy" if x["scope"] in scopes else x["scope"], "status": "active"} for x in evid]
    for which, wk, sk in (("general", "weights", "state"), ("task", "task_weights", "task_state")):
        r = ln.on_evidence(rec[wk], scoped_evidence(cur, which, ls), rec[sk])
        if r:
            rec[wk], rec[sk] = r[0], r[2]
    act = {x["feature_id"] for x in cur if x["scope"] == "task_policy"}
    return effective_weights(rec["weights"], rec["task_weights"], act, ls["norm_cap"])


ls_feats = ("shade_proximity", "central_openness")


def main():
    w_star = json.loads((ROOT / "python-backend/personas/personas_eval_v1.json").read_text(encoding="utf-8"))["w_star"]
    rows = []
    for run in ("dev-C-scope3-sol-1", "dev-C-scope3-sol-2", "dev-C-scope3-sol-3"):
        for r in csv.DictReader(open(E / run / "dialogs.csv", encoding="utf-8-sig")):
            d = E / run / "sessions" / r["dialog_id"].replace("/", "__")
            ev = [json.loads(l) for l in open(d / "events.jsonl", encoding="utf-8")]
            ls = json.loads((d / "committed_scene.json").read_text(encoding="utf-8"))["preference_state"]["learner_settings"]
            utt = {e["request_id"]: e.get("utterance") for e in ev if e["event_type"] == "utterance_received"}
            i = next(i for i, e in enumerate(ev) if e["event_type"] == "candidates_generated" and is_delegation(utt.get(e["request_id"])))
            c = ev[i]
            q = lambda cid: ambiguous_quality(w_star[r["persona"]], c["candidates"], cid, DIAG)["gap"]
            row = {"dialog": r["dialog_id"], "none": q(c["comparison_selections"]["no_preference"]["candidate_id"]), "actual": q(c["selection"]["candidate_id"])}
            for n, lid in LID.items():
                row[f"{n}"] = q(c["comparison_selections"][f"{lid}:both"]["candidate_id"])
                base = relabeled_state(ev, i, ls, lid, ())
                assert pick(c["candidates"], base) == c["comparison_selections"][f"{lid}:both"]["candidate_id"], (r["dialog_id"], n, base)
                row[f"{n}+不明を方針"] = q(pick(c["candidates"], relabeled_state(ev, i, ls, lid, ("uncertain",))))
                row[f"{n}+不明・今回を方針"] = q(pick(c["candidates"], relabeled_state(ev, i, ls, lid, ("uncertain", "current_edit"))))
            rows.append(row)
    out = ROOT / "doc" / "research" / "scope_v3" / "shadow_dialogC.csv"
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        p = r["dialog"].split("/")
        print(p[0][:2], p[2].replace("explicit_state@explicit_", "")[:14].ljust(14), {k: round(v, 3) for k, v in r.items() if k != "dialog"})


main()
