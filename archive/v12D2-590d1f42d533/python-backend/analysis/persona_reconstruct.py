"""保存済みペルソナ対話（transcripts.jsonl）から、失われた内部状態を復元する（APIを呼ばない）。

復元できるもの: 配置・候補集合・特徴・採用差分。候補生成は決定的なので、記録された candidate_set_id（候補位置のハッシュ）と
  一致する操作（対象・量・方向）だけを採用する。一致しない手番は「復元不可」とする。
復元できないもの: 解釈器の応答全文・手番ごとの根拠・破棄された根拠・一時的目的フラグ（保存されていない）。
根拠の所属 episode は、最終の状態（expired/active）と最終重みに整合する割当を全列挙し、一意のときだけ「確定」とする。
当時の規則（config/frozen/config_v7_2026-11-21.json）で再現する。
"""
import argparse
import copy
import csv
import itertools
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from b_comparison import layouts                                         # noqa: E402
from plaza_backend.config import load_catalog, load_config                # noqa: E402
from plaza_backend.features import FeatureRegistry, feature_delta         # noqa: E402
from plaza_backend.interpreter import MockInterpreter                     # noqa: E402
from plaza_backend.learners import make_learner                           # noqa: E402
from plaza_backend.planner import Planner, PlanError                      # noqa: E402
from plaza_backend.scene import normalize_scene                           # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BACK = ROOT / "python-backend"
FROZEN = BACK / "config" / "frozen" / "config_v7_2026-11-21.json"


class Rebuilder:
    def __init__(self, cfg=None):
        self.cfg = cfg or load_config(FROZEN)
        self.reg = FeatureRegistry(self.cfg)
        self.planner = Planner(self.cfg, self.reg)
        self.interp = MockInterpreter(self.cfg)
        self.catalog = load_catalog(self.cfg)
        self.lays = {l["layout_id"]: l["scene"] for l in layouts()}

    def edits(self, scene, relation, target):
        ic = self.cfg["interpreter"]
        T = [target]
        if relation.startswith(("approach:", "retreat:")):
            act, ref = relation.split(":")[0], relation.split("->")[1]
            for small in (False, True):
                yield {"action": act, "resolved_target_ids": T, "reference_type_id": ref, "small": small}
        elif relation.startswith("clear_center:"):
            yield {"action": "clear_center", "resolved_target_ids": T}
        elif relation == "relocate_free":
            yield {"action": "relocate", "resolved_target_ids": T}
        elif relation == "move_direction":
            for d, (dx, dz) in ic["directions"].items():
                for k in ("small", "default"):
                    s = ic["step_m"][k]
                    yield {"action": "move_delta", "resolved_target_ids": T, "delta_m": {"x": dx * s, "z": dz * s}}

    def find(self, scene, relation, cset, prefer):
        order = [prefer] if prefer else []
        order += [o["object_id"] for o in scene["objects"] if o["object_id"] not in order]
        for tid in order:
            for intent in self.edits(scene, relation, tid):
                r = self.interp.interpret(scene, None, [], intent)
                if r["status"] != "ok" or r["edit"]["relation_id"] != relation:
                    continue
                try:
                    cands, _, stats = self.planner.generate(scene, r["edit"])
                except PlanError:
                    continue
                if stats["candidate_set_id"] == cset:
                    return intent, r["edit"], cands, stats
        return None

    def dialog(self, dialog_id, turns):
        pid, lid, cond, trial = dialog_id.split("/")
        X = normalize_scene(copy.deepcopy(self.lays[lid]), self.catalog)
        pend, selected, ep, epn, ok = None, None, None, 0, True
        out = {"dialog_id": dialog_id, "persona": pid, "layout": lid, "condition": cond, "turns": [], "accepted": [],
               "ambiguous": [], "initial_scene": X}
        for t in turns:
            p, s = t.get("persona_response") or {}, t.get("system") or {}
            if p.get("selected_object_id"):
                selected = p["selected_object_id"]
            row = {"turn": t["turn"], "decision": p.get("decision"), "utterance": p.get("utterance"), "status": s.get("status"),
                   "code": s.get("code"), "relation": s.get("relation"), "selected": selected}
            if p.get("decision") in ("say", "revise"):
                if s.get("status") in ("proposed", "knowledge_recorded", "clarification_required") or \
                        (s.get("status") == "failed" and s.get("code") in ("already_satisfied", "infeasible", "reference_not_found")):
                    if ep is None:
                        epn += 1
                        ep = {"episode_id": f"e{epn:03d}", "root": None, "turns": [], "proposals": 0}
                    ep["turns"].append(t["turn"])
                    row["episode_id"] = ep["episode_id"]
                if s.get("status") == "proposed":
                    rel_pv = bool(s.get("base_is_preview"))
                    base = pend["scene"] if rel_pv and pend else X
                    prefer = pend["target"] if rel_pv and pend else selected
                    hit = self.find(base, s["relation"], s["candidate_set_id"], prefer)
                    row["reconstructed"] = bool(hit)
                    ep["proposals"] += 1
                    if not rel_pv:
                        ep["root"] = s["relation"]
                    if hit is None:
                        ok = False
                        pend = None
                        out["turns"].append(row)
                        break
                    intent, edit, cands, stats = hit
                    cand = next(c for c in cands if c["candidate_id"] == s["selected_candidate"])
                    row.update(intent=intent, base_is_preview=rel_pv)
                    if s["relation"] == "relocate_free" and not rel_pv:
                        out["ambiguous"].append({"turn": t["turn"], "committed": copy.deepcopy(X), "cands": cands,
                                                 "selected_candidate": s["selected_candidate"], "edit": edit,
                                                 "accepted_count": len(out["accepted"])})
                    pend = {"scene": cand["scene"], "target": edit["resolved_target_ids"][0], "relation": s["relation"],
                            "pid": s["proposal_id"], "turn": t["turn"], "intent": intent}
                elif s.get("status") == "withdrawn":
                    pend, ep = None, None
            elif p.get("decision") == "accept" and s.get("status") == "ok" and pend:
                f0, f1 = self.reg.evaluate(X), self.reg.evaluate(pend["scene"])
                out["accepted"].append({"turn": t["turn"], "episode_id": ep["episode_id"], "episode_turns": list(ep["turns"]),
                                        "relation_id": ep["root"], "final_relation_id": pend["relation"],
                                        "delta_f": feature_delta(f0, f1), "features_before": f0["values_by_id"],
                                        "features_after": f1["values_by_id"], "target": pend["target"],
                                        "before": copy.deepcopy(X), "after": copy.deepcopy(pend["scene"]),
                                        "proposals_in_episode": ep["proposals"]})
                row["episode_id"] = ep["episode_id"]
                X = copy.deepcopy(pend["scene"])
                pend, ep = None, None
            elif p.get("decision") == "reject" and s.get("status") == "ok":
                pend, ep = None, None
            out["turns"].append(row)
        out.update(ok=ok, open_episode=ep["episode_id"] if ep else None, n_episodes=epn, final_scene=X,
                   final_features=self.reg.evaluate(X)["values_by_id"])
        return out

    def attribute(self, d, ev_list, w_final, learner_id="explicit_retained_delta"):
        """最終根拠の所属 episode を、状態と最終重みに整合する割当の全列挙で調べる。"""
        eps = [f"e{i + 1:03d}" for i in range(d["n_episodes"])]
        ep_turns = defaultdict(list)
        for r in d["turns"]:
            if r.get("episode_id") and r["decision"] in ("say", "revise"):
                ep_turns[r["episode_id"]].append(r["turn"])
        learner = make_learner(learner_id, self.cfg["learner"])
        sols = []
        for combo in itertools.combinations_with_replacement(range(len(eps)), len(ev_list)):
            good = True
            for (f, p, sc, st), ei in zip(ev_list, combo):
                if sc in ("uncertain", "current_edit") and ((st == "active") != (eps[ei] == d["open_episode"])):
                    good = False
            # 応答 knowledge_recorded（好みだけの記録）は根拠が1件以上ある発話でしか返らない（llm_interpreter の規則）
            need = defaultdict(int)
            for r in d["turns"]:
                if r["status"] == "knowledge_recorded":
                    need[r["episode_id"]] += 1
            if any(sum(1 for ei in combo if eps[ei] == e) < n for e, n in need.items()):
                good = False
            if not good:
                continue
            w = {k: 0.0 for k in self.reg.feature_ids}
            for a in d["accepted"]:
                ai = eps.index(a["episode_id"])
                evs = [{"evidence_id": f"ev{i + 1:03d}", "seq": i + 1, "feature_id": f, "polarity": p, "scope": sc,
                        "status": "active" if (sc == "general" or ei == ai) else "expired", "episode_id": eps[ei]}
                       for i, ((f, p, sc, st), ei) in enumerate(zip(ev_list, combo)) if ei <= ai]
                w, _, _ = learner.step(w, {"episode_id": a["episode_id"], "proposal_id": "x", "relation_id": a["relation_id"],
                                           "delta_f": a["delta_f"], "evidence": evs})
            if all(abs(round(w[k], 4) - w_final[k]) < 1.5e-4 for k in w):
                sols.append(([eps[i] for i in combo], w))
        return sols


def load_run(run):
    d = ROOT / "doc" / "experiments" / "persona_dialogue" / run
    rows = {r["dialog_id"]: r for r in csv.DictReader(open(d / "dialogs.csv", encoding="utf-8-sig"))}
    by = defaultdict(list)
    for l in open(d / "transcripts.jsonl", encoding="utf-8"):
        t = json.loads(l)
        by[t["dialog_id"]].append(t)
    return rows, by


def parse_evidence(s):
    out = []
    for x in s.split():
        fp, scope, st = x.split(":")
        out.append((fp[:-2], int(fp[-2:]), scope, st))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="eval-persona-sol-1")
    a = ap.parse_args()
    rows, by = load_run(a.run)
    rb = Rebuilder()
    n = good = match = 0
    for did, turns in by.items():
        d = rb.dialog(did, turns)
        r = rows[did]
        props = [x for x in d["turns"] if x["status"] == "proposed"]
        n += len(props)
        good += sum(1 for x in props if x.get("reconstructed"))
        fin = abs(sum({"P1": (1, 0), "P2": (0, 1), "P3": (-1, 0), "P4": (1, 0), "P5": (1, 0)}[did[:2]][i] * d["final_features"][k]
                      for i, k in enumerate(("shade_proximity", "central_openness"))) - float(r["u_star_final"])) < 1e-4
        match += fin
        ev = parse_evidence(r["evidence"])
        sols = rb.attribute(d, ev, {"shade_proximity": float(r["w_shade"]), "central_openness": float(r["w_central"])}) if d["ok"] else []
        print(did, "ok" if d["ok"] else "NG", "U*一致" if fin else "U*不一致", "学習入力一致" if len(d["accepted"]) == int(r["learning_inputs"]) else "学習入力不一致",
              "| ev", [f"{e[0][:5]}{e[1]:+d}:{e[2]}:{e[3]}" for e in ev], "割当", [s[0] for s in sols], "w", [{k[:5]: f"{v:.2e}" for k, v in s[1].items()} for s in sols][:1],
              "| acc", [(x["episode_id"], x["relation_id"], x["final_relation_id"], {k[:5]: round(v, 4) for k, v in x["delta_f"].items()}) for x in d["accepted"]])
    print("提案", n, "復元", good, "最終U*一致", match, "/", len(by))
