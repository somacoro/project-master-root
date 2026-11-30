"""v12（scope_v4・量の判定 v2）の固定シナリオ。構造化入力・規則解釈、L1〜L5 だけ（E1〜E6 は使わない）。APIを呼ばない。

A. 今回配置への評価: 採用前後・無関係・却下・逆向き・例外・課題終了・撤回・一般的好みとの競合（差分／直接）
C. 共通候補: 3条件 × 2方式で、同じ台本の解釈・候補集合・除外数が一致するか（履歴LLM はモック）
B. 距離条件・移動量・実行不能: 参照3種 × 近づける/離す × 量2種 × 好み5種（なし／木陰±／中央±）
出力: doc/research/scope_v4/<run>/（既にあれば中止）
"""
import argparse
import copy
import csv
import json
import math
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from b_comparison import layouts                                             # noqa: E402
from plaza_backend.config import BACKEND_ROOT, load_config                   # noqa: E402
from plaza_backend.planner import Planner, PlanError                         # noqa: E402
from plaza_backend.scene import find_object                                  # noqa: E402
from plaza_backend.session import SessionService                             # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CFG = {"v12": load_config(BACKEND_ROOT / "config" / "frozen" / "config_v12_2026-11-26.json") if (BACKEND_ROOT / "config" / "frozen" / "config_v12_2026-11-26.json").exists() else load_config(), "v10": load_config(BACKEND_ROOT / "config" / "frozen" / "config_v10_2026-11-26.json")}
LEARN = {"差分": "explicit_retained_delta", "直接": "explicit_direct_state"}
S, C = "shade_proximity", "central_openness"
B1, B2 = ["bench-001"], ["bench-002"]
AP, RT = {"action": "approach", "reference_type_id": "tree"}, {"action": "retreat", "reference_type_id": "tree"}
MV, RL = {"action": "move_delta", "delta_m": {"x": 1.0, "z": 0.0}}, {"action": "relocate"}
E = lambda f, p, s: [{"feature_id": f, "polarity": p, "scope": s}]
FAR = E(S, 1, "current_edit")
# 名前: (手順, v12 で後続に評価を使うべきか)
SC = {
    "A1 評価だけ（採用前）": ([("say", FAR)], False),
    "A2 評価→関連編集を採用": ([("say", FAR), ("acc", AP)], True),
    "A3 評価→無関係な編集を採用": ([("say", FAR), ("acc", MV)], False),
    "A4 評価→関連編集を却下": ([("say", FAR), ("rej", AP)], False),
    "A5 評価→逆向きの編集を採用": ([("say", FAR), ("acc", RT)], False),
    "A6 評価→操作の例外として採用": ([("say", FAR), ("exc", AP)], False),
    "A7 A2→課題終了": ([("say", FAR), ("acc", AP), ("reset",)], False),
    "A8 A2→撤回": ([("say", FAR), ("acc", AP), ("retract",)], False),
    "A9 好み(−)→A2（競合、同じ課題）": ([("say", E(S, -1, "general")), ("say", FAR), ("acc", AP)], True),
    "A10 A9→課題終了（好みに戻る）": ([("say", E(S, -1, "general")), ("say", FAR), ("acc", AP), ("reset",)], False),
    "A12 評価→撤回→関連編集を採用": ([("say", FAR), ("retract",), ("acc", AP)], False),
    "A11 範囲不明→関連編集を採用": ([("say", E(S, 1, "uncertain")), ("acc", AP)], False),
}


class S0:
    def __init__(self, cfg, scene, lid, tmp, cond="explicit_state"):
        self.svc = SessionService(copy.deepcopy(cfg), tmp)
        self.sid = self.svc.create_session(copy.deepcopy(scene), learner_id=lid, selection_condition=cond)["session_id"]

    def do(self, target=None, intent=None, ev=(), exc=False, small=False, retract=None):
        req = {"base_scene_revision": self.svc.state(self.sid)["scene"]["scene_revision"], "utterance": "x", "selected_ids": target or [],
               "structured_evidence": list(ev), "structured_temporary": exc}
        if retract:
            req["structured_retractions"] = retract
        if intent:
            req["intent"] = {**intent, "resolved_target_ids": target, "small": small}
        return self.svc.propose(self.sid, req)

    def fb(self, r, d):
        return self.svc.feedback(self.sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": d})


def part_a():
    rows = []
    for lay in layouts():
        for name, (steps, use) in SC.items():
            for ver, cfg in CFG.items():
                for ln, lid in LEARN.items():
                    with tempfile.TemporaryDirectory() as tmp:
                        s = S0(cfg, lay["scene"], lid, tmp)
                        row = {"layout": lay["layout_id"], "scenario": name, "version": ver, "method": ln, "status": "ok",
                               "expected_evaluation_used": int(use)}
                        for st in steps:
                            k = st[0]
                            if k == "say":
                                s.do(ev=st[1])
                            elif k == "reset":
                                s.svc.reset_task(s.sid)
                            elif k == "retract":
                                s.do(retract=[{"feature_id": S, "scope": "unknown", "source_span": "x"}])
                            else:
                                r = s.do(B1, st[1], exc=(k == "exc"))
                                if r["status"] != "proposed":
                                    row["status"] = "not_run:" + r["error"]["code"]
                                    break
                                fb = s.fb(r, "reject" if k == "rej" else "accept")
                                if k == "acc":
                                    row["delta_f_shade"] = round(fb["learning_audit"]["raw_delta_f"][S], 6)
                        if row["status"] == "ok":
                            sess = s.svc.get(s.sid)
                            st = sess.pref["learners"][lid]
                            e = st.get("evaluation_weights", {}).get(S, 0.0)
                            p = s.do(B2, RL)["proposal"]
                            row.update(w_general=round(st["weights"][S], 6), w_policy=round(st["task_weights"][S], 6), w_evaluation=round(e, 6),
                                       w_used=round(p["weights_used"][S], 6), evaluation_used=int(abs(e) > 1e-9),
                                       moved_m=p["selected"]["moved_m"], differs_from_no_preference=int(
                                           p["selection"]["candidate_id"] != p["comparison_selections"]["no_preference"]["candidate_id"]),
                                       candidate_set_id=p["candidate_set_id"])
                            # 成立の条件は Δf>0。特徴が 2.5m で最大のため、A5（離す）でも Δf>0、近づけても Δf<=0 の配置がある
                            df = row.get("delta_f_shade")
                            exp = (df > 1e-9) if (use or name.startswith("A5")) and df is not None else use
                            row["as_specified"] = int(row["evaluation_used"] == (int(exp) if ver == "v12" else 0))
                        rows.append(row)
    return rows


def part_b():
    rows = []
    prefs = {"なし": [], "木陰+": E(S, 1, "general"), "木陰-": E(S, -1, "general"), "中央+": E(C, 1, "general"), "中央-": E(C, -1, "general")}
    for lay in layouts():
        for pn, pv in prefs.items():
            for ver, cfg in CFG.items():
                with tempfile.TemporaryDirectory() as tmp:
                    s = S0(cfg, lay["scene"], "explicit_direct_state", tmp)
                    if pv:
                        s.do(ev=pv)
                    base = s.svc.state(s.sid)["scene"]
                    for tid in ("bench-001", "bench-002"):
                        for rt in ("tree", "bench", "stall"):
                            for act in ("approach", "retreat"):
                                for small in (False, True):
                                    r = s.do([tid], {"action": act, "reference_type_id": rt}, small=small)
                                    row = {"layout": lay["layout_id"], "pref": pn, "version": ver, "target": tid, "ref": rt, "action": act,
                                           "amount": "少し" if small else "既定", "status": r["status"]}
                                    if r["status"] != "proposed":
                                        row.update(error=r["error"]["code"], message=r["error"]["message"])
                                    else:
                                        p = r["proposal"]
                                        ch = (Planner.nearest_type_distance(p["scene"], tid, rt) - Planner.nearest_type_distance(base, tid, rt)) * (1 if act == "retreat" else -1)
                                        lo = 0.5 if small else 1.0
                                        row.update(nearest_change_m=round(ch, 3), moved_m=p["selected"]["moved_m"],
                                                   distance_ok=int(ch >= lo - 1e-3 and (not small or ch <= 1.5 + 1e-3)),
                                                   move_ok=int(not small or p["selected"]["moved_m"] <= 1.5 + 1e-3),
                                                   candidates=p["planner_stats"]["feasible"], amount_basis=p["planner_stats"].get("amount_basis"),
                                                   label=p["selected"]["label"])
                                        s.fb(r, "reject")
                                    rows.append(row)
    return rows


def part_c():
    """同じ台本を全条件に与え、任せる・近づける・離す・少し・例外・右へ の候補集合を比べる（却下で状態を戻す）。"""
    out = []
    script = [("木へ", B1, AP, {}), ("離す", B1, RT, {}), ("少し離す", B1, RT, {"small": True}), ("少し近づける", B2, AP, {"small": True}),
              ("例外で離す", B1, RT, {"exc": True}), ("いい感じに", B2, RL, {}), ("右へ", B1, MV, {})]
    cfg = copy.deepcopy(CFG["v12"])
    cfg["history_llm"].update(provider="mock_first", model="mock", allow_mock=True)
    for lay in layouts():
        res = {}
        for cond in ("no_preference", "history_llm", "explicit_state"):
            for lid in LEARN.values():
                with tempfile.TemporaryDirectory() as tmp:
                    s = S0(cfg, lay["scene"], lid, tmp, cond)
                    s.do(ev=E(C, 1, "general"))
                    s.do(ev=FAR)
                    r = s.do(B1, AP)
                    if r["status"] == "proposed":        # 評価を成立させてから比べる（重みは条件・方式で違う）
                        s.fb(r, "reject")
                    for name, t, i, k in script:
                        r = s.do(t, i, **k)
                        if r["status"] == "proposed":
                            st = r["proposal"]["planner_stats"]
                            res[(cond, lid, name)] = (r["proposal"]["candidate_set_id"], st["feasible"], st["rejected_geometry"], st["rejected_instruction"],
                                                      json.dumps({x: r["proposal"]["intent"].get(x) for x in ("action", "amount", "reference", "resolved_target_ids")}, sort_keys=True))
                            s.fb(r, "reject")
                        else:
                            res[(cond, lid, name)] = (r["error"]["code"],)
        for name, *_ in script:
            vals = {k: v for k, v in res.items() if k[2] == name}
            out.append({"layout": lay["layout_id"], "step": name, "arms": len(vals), "distinct": len(set(vals.values())),
                        "value": str(next(iter(vals.values()))[:4])})
    return out


def write(path, rows):
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = ROOT / "doc" / "research" / "scope_v4" / a.out
    if out.exists():
        sys.exit("既にある")
    A, B, CC = part_a(), part_b(), part_c()
    out.mkdir(parents=True)
    write(out / "evaluation_scenarios.csv", A)
    write(out / "amount_scenarios.csv", B)
    write(out / "common_candidates.csv", CC)
    summ = {"A": {}, "B": {}, "C": {"steps": len(CC), "identical_across_arms": sum(c["distinct"] == 1 for c in CC)},
            "config": CFG["v12"]["config_version"]}
    for ver in CFG:
        ok = [r for r in A if r["version"] == ver and r["status"] == "ok"]
        summ["A"][ver] = {"ran": len(ok), "as_specified": sum(r["as_specified"] for r in ok),
                          "not_run": sum(1 for r in A if r["version"] == ver and r["status"] != "ok")}
        g = [r for r in B if r["version"] == ver]
        for am in ("既定", "少し"):
            p = [r for r in g if r["amount"] == am and r["status"] == "proposed"]
            summ["B"][f"{ver}/{am}"] = {"n": sum(1 for r in g if r["amount"] == am), "proposed": len(p),
                                        "distance_not_met": sum(1 - r["distance_ok"] for r in p), "move_over_1.5": sum(1 - r["move_ok"] for r in p),
                                        "infeasible": sum(1 for r in g if r["amount"] == am and r.get("error") == "infeasible"),
                                        "other_fail": sum(1 for r in g if r["amount"] == am and r["status"] != "proposed" and r.get("error") != "infeasible"),
                                        "mean_moved_m": round(sum(r["moved_m"] for r in p) / max(1, len(p)), 3),
                                        "only_local_candidates_chosen": sum(1 for r in p if str(r.get("label", "")).startswith("m")),
                                        "mean_candidates": round(sum(r["candidates"] for r in p) / max(1, len(p)), 1)}
    (out / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=1))
    for r in A:
        if r["status"] == "ok" and not r["as_specified"]:
            print("NG", r)


if __name__ == "__main__":
    main()
