"""記録された45対話の近づける・離す提案について、説明の向きと確定配置に対する最寄り距離の変化が一致するかを、
当時の規則（v7）の実際の案と、同じ状況に v8 の規則を当てはめた案で数える（APIを呼ばない）。
v8 は各手番の当時の確定配置・直前の案・操作から1手だけ再計算する（その後の対話がどう変わるかは分からない）。候補選択は好み利用なし。
"""
import copy
import json
import sys
import types
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from persona_reconstruct import Rebuilder, load_run                 # noqa: E402
from plaza_backend.config import load_config                        # noqa: E402
from plaza_backend.features import FeatureRegistry                  # noqa: E402
from plaza_backend.planner import Planner, PlanError                # noqa: E402
from plaza_backend.session import SessionService                    # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def main():
    out = ROOT / "doc" / "research" / "state_formation" / "correction_consistency.json"
    rows, by = load_run("eval-persona-sol-1")
    rb = Rebuilder()
    cfg = load_config()
    reg = FeatureRegistry(cfg)
    pl = Planner(cfg, reg)
    stat, ex = Counter(), []
    for did, turns in by.items():
        d = rb.dialog(did, turns)
        X, pend, rels = copy.deepcopy(d["initial_scene"]), None, []
        sysrec = {t["turn"]: t.get("system") or {} for t in turns}
        for t in d["turns"]:
            if t["status"] == "proposed":
                s = sysrec[t["turn"]]
                edit = rb.interp.interpret(X, None, [], t["intent"])["edit"]
                rel_pv = bool(t["base_is_preview"])
                if rel_pv and pend:
                    edit["relative_to_preview"] = pend["pid"]
                stub = types.SimpleNamespace(committed=X)
                pending = {"intent": pend["edit"], "scene": pend["scene"], "proposal_id": pend["pid"]} if pend else None
                new_rels, kind = SessionService._connect(None, stub, {"user_relations": rels}, edit, pending)
                e2 = copy.deepcopy(edit)
                base = SessionService._apply_correction_v2(None, stub, {}, e2, pending, kind, new_rels)
                base_v7 = pend["scene"] if rel_pv and pend else X
                hit = rb.find(base_v7, s["relation"], s["candidate_set_id"], edit["resolved_target_ids"][0])
                old = next(c for c in hit[2] if c["candidate_id"] == s["selected_candidate"])["scene"]
                tid = edit["resolved_target_ids"][0]
                if edit["action"] in ("approach", "retreat"):
                    ref = edit["reference"]["type_id"]
                    near = lambda sc: Planner.nearest_type_distance(sc, tid, ref)
                    sign = -1 if edit["action"] == "approach" else 1
                    claim_free = "hold" not in e2                     # 逆向きの戻し（直前の案基準）は対象外
                    key = f"{kind}:{edit['action']}"
                    if claim_free:
                        stat[("対象外（直前の案への戻し）", key)] += 1
                    else:
                        bad_old = (near(old) - near(X)) * sign <= 1e-6
                        stat[("v7 " + ("不一致" if bad_old else "一致"), key)] += 1
                        try:
                            cands, _, st = pl.generate(base, e2, X)
                            new = pl.rank(cands, {k: 0.0 for k in reg.feature_ids})[0]["scene"]
                            bad_new = (near(new) - near(X)) * sign <= 1e-6
                            stat[("v8 " + ("不一致" if bad_new else "一致"), key)] += 1
                            if bad_old and len(ex) < 8:
                                ex.append({"dialog": did, "turn": t["turn"], "utterance": t["utterance"], "action": edit["action"],
                                           "committed_m": round(near(X), 2), "v7_m": round(near(old), 2), "v8_m": round(near(new), 2)})
                        except PlanError as err:
                            stat[(f"v8 案なし({err.code})", key)] += 1
                elif edit["action"] == "clear_center":
                    pass
                pend = {"scene": old, "edit": edit, "pid": s["proposal_id"]}
                rels = new_rels
            elif t["status"] == "failed" and t["code"] == "already_satisfied":
                stat[("v7 失敗 already_satisfied（曖昧な案の表示中の『中央を空けて』）", "clear_center")] += 1
            elif t["status"] == "withdrawn":
                pend, rels = None, []
            elif t["decision"] == "reject":
                pend, rels = None, []
            elif t["decision"] == "accept" and t["status"] == "ok" and pend:
                X, pend, rels = copy.deepcopy(pend["scene"]), None, []
    tot = Counter()
    for (k, _), v in stat.items():
        tot[k] += v
    res = {"totals": dict(tot), "by_kind": {f"{k[0]} | {k[1]}": v for k, v in sorted(stat.items())}, "examples": ex}
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


main()
