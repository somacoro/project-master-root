"""適用範囲の固定シナリオ（構造化入力、APIを呼ばない）。仕様: doc/research/scope_v3/spec_2026-11-25.md
同じ抽出入力・適用範囲を各方式に与え、最後の任せる依頼で「使うべき情報が使われたか」「使うべきでない情報が使われなかったか」を見る。
v9 は task_policy を表せないので、general への昇格（v9昇格）と破棄（v9破棄）の2通りを参照として示す。
"""
import argparse
import copy
import csv
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from b_comparison import layouts                                             # noqa: E402
from dialogue_metrics import ambiguous_quality                              # noqa: E402
from plaza_backend.config import BACKEND_ROOT, load_config                   # noqa: E402
from plaza_backend.planner import PlanError, site_diagonal                   # noqa: E402
from plaza_backend.session import SessionService                             # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
V10, V9 = load_config(BACKEND_ROOT / "config" / "frozen" / "config_v10_2026-11-26.json"), load_config(BACKEND_ROOT / "config" / "frozen" / "config_v9_2026-11-25.json")
B1, B2 = ["bench-001"], ["bench-002"]
AP, RT, CC = ({"action": "approach", "reference_type_id": "tree"}, {"action": "retreat", "reference_type_id": "tree"}, {"action": "clear_center"})
S, C = "shade_proximity", "central_openness"
MODES = {"v10": V10, "v9昇格": V9, "v9破棄": V9}
LEARN = {"差分": "explicit_retained_delta", "直接": "explicit_direct_state", "案A(補助)": "explicit_net_delta"}
# 名前: (手順, 任せる依頼で使うべき好み {特徴: 符号} or None, 備考)
SC = {
    "T1 課題方針→次の物体": ([("edit", B1, CC, (C, 1, "task_policy"))], {C: 1}),
    "T2 課題方針→リセット": ([("edit", B1, CC, (C, 1, "task_policy")), ("reset",)], None),
    "T3 課題方針→撤回": ([("edit", B1, CC, (C, 1, "task_policy")), ("retract", C, "task_policy")], None),
    "T4 好み→操作の例外": ([("say", (S, 1, "general")), ("edit", B1, AP, None), ("edit_exc", B1, RT)], {S: 1}),
    "T5 好みと例外だけ（関連編集なし）": ([("say", (S, 1, "general")), ("edit_exc", B1, RT)], {S: 1}),
    "T6 範囲不明→関連編集": ([("edit", B1, AP, (S, 1, "uncertain"))], None),
    "T7 操作だけ": ([("edit", B1, AP, None), ("edit", B1, CC, None)], None),
    "T8 同じ方針を3回": ([("say", (C, 1, "task_policy"))] * 2 + [("edit", B1, CC, (C, 1, "task_policy"))], {C: 1}),
    "T9 方針→訂正→採用": ([("say", (S, 1, "task_policy")), ("prop", B1, AP), ("corr", B1, AP), ("corr_acc", B1, RT)], {S: 1}),
    "T10 好みの変更": ([("say", (S, 1, "general")), ("edit", B1, AP, None), ("say", (S, -1, "general"))], {S: -1}),
    "T11 好み＋別特徴の方針": ([("say", (S, 1, "general")), ("edit", B1, AP, None), ("say", (C, 1, "task_policy")), ("edit", B1, CC, None)], {S: 1, C: 1}),
    "T12 案への評価だけ": ([("edit", B1, AP, (S, 1, "current_edit"))], None),
}


class NotRun(Exception):
    pass


def play(cfg, scene, steps, mode, tmp, lid):
    svc = SessionService(copy.deepcopy(cfg), tmp)
    sid = svc.create_session(copy.deepcopy(scene), learner_id=lid)["session_id"]

    def do(target=None, intent=None, e=None, exc=False, rel=False, small=False, retract=None):
        ev = []
        if e:
            sc = e[2]
            if mode != "v10" and sc == "task_policy":
                sc = "general" if mode == "v9昇格" else None
            if sc:
                ev = [{"feature_id": e[0], "polarity": e[1], "scope": sc}]
        req = {"base_scene_revision": svc.state(sid)["scene"]["scene_revision"], "utterance": "x", "selected_ids": target or [],
               "structured_evidence": ev, "structured_temporary": exc}
        if retract:
            req["structured_retractions"] = retract
        if intent:
            req["intent"] = {**intent, "resolved_target_ids": target, "relative_to_preview": rel, "small": small}
        r = svc.propose(sid, req)
        if intent and r["status"] != "proposed":
            raise NotRun((r.get("error") or {}).get("code") or r["status"])
        return r

    acc = lambda r: svc.feedback(sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": "accept"})
    for st in steps:
        k = st[0]
        if k == "say":
            do(e=st[1])
        elif k == "edit":
            acc(do(st[1], st[2], st[3]))
        elif k == "edit_exc":
            acc(do(st[1], st[2], exc=True, small=True))
        elif k == "prop":
            do(st[1], st[2])
        elif k == "corr":
            do(st[1], st[2], rel=True, small=True)
        elif k == "corr_acc":
            acc(do(st[1], st[2], rel=True, small=True))
        elif k == "reset":
            svc.reset_task(sid)
        elif k == "retract":
            do(retract=[{"feature_id": st[1], "scope": st[2], "source_span": "x"}])
    return svc, sid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = ROOT / "doc" / "research" / "scope_v3" / a.out
    if out.exists():
        sys.exit("既にある")
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        n = 0
        for lay in layouts():
            for name, (steps, use) in SC.items():
                for mode, cfg in MODES.items():
                    for lname, lid in LEARN.items():
                        n += 1
                        row = {"layout": lay["layout_id"], "scenario": name, "mode": mode, "method": lname}
                        try:
                            svc, sid = play(cfg, lay["scene"], steps, mode, f"{tmp}/{n}", lid)
                            s = svc.get(sid)
                            st = svc.state(sid)
                            it = svc.interpreter.interpret(st["scene"], None, [], {"action": "relocate", "resolved_target_ids": B2})
                            cands, _, _ = svc.planner.generate(st["scene"], it["edit"])
                        except (NotRun, PlanError) as e:
                            rows.append({**row, "status": f"not_run:{e}"})
                            continue
                        w = svc.weights(s)
                        pick = lambda x: svc.planner.rank(cands, x)[0]["candidate_id"]
                        zero = {f: 0.0 for f in w}
                        row.update(status="ok", w_shade=round(w[S], 5), w_central=round(w[C], 5), changed=int(pick(w) != pick(zero)))
                        if use is None:
                            row["unwanted_use"] = int(max(abs(v) for v in w.values()) >= 1e-3)
                        else:
                            row["needed_state"] = int(all(w[f] * p >= 1e-3 for f, p in use.items()))
                            row["unwanted_use"] = int(any(abs(w[f]) >= 1e-3 and (f not in use or w[f] * use[f] < 0) for f in w))
                            ws = {f: float(use.get(f, 0)) for f in w}
                            rr = [{"candidate_id": c["candidate_id"], "features": c["features"]["values_by_id"], "moved_m": c["moved_m"]} for c in cands]
                            d = site_diagonal(st["scene"])
                            row["gap"], row["gap_none"] = ambiguous_quality(ws, rr, pick(w), d)["gap"], ambiguous_quality(ws, rr, pick(zero), d)["gap"]
                            if mode == "v10":
                                for k, g, t in (("general_only", True, False), ("task_only", False, True)):
                                    row[f"gap_{k}"] = ambiguous_quality(ws, rr, pick(svc.weights(s, lid, g, t)), d)["gap"]
                        rows.append(row)
    out.mkdir(parents=True)
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(out / "results.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    agg = defaultdict(list)
    for r in rows:
        agg[(r["scenario"], r["mode"], r["method"])].append(r)
    summ = []
    mean = lambda xs: round(sum(xs) / len(xs), 4) if xs else ""
    for (sc, mode, m), rs in agg.items():
        ok = [r for r in rs if r["status"] == "ok"]
        summ.append({"scenario": sc, "mode": mode, "method": m, "ran": len(ok), "not_run": len(rs) - len(ok),
                     "needed": f"{sum(r['needed_state'] for r in ok if 'needed_state' in r)}/{sum('needed_state' in r for r in ok)}",
                     "unwanted": f"{sum(r['unwanted_use'] for r in ok)}/{len(ok)}", "choice_changed": sum(r["changed"] for r in ok),
                     **{k: mean([r[k] for r in ok if k in r]) for k in ("gap", "gap_none", "gap_general_only", "gap_task_only")}})
    with open(out / "summary.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summ[0]))
        w.writeheader()
        w.writerows(summ)
    for x in summ:
        if x["method"] != "案A(補助)":
            print(x["scenario"], x["mode"], x["method"], f"ran{x['ran']} 必要{x['needed']} 不要{x['unwanted']} 変化{x['choice_changed']} gap{x['gap']}/{x['gap_none']} g{x['gap_general_only']} t{x['gap_task_only']}")
    for mode in MODES:
        for m in LEARN:
            ok = [r for r in rows if r["mode"] == mode and r["method"] == m and r["status"] == "ok"]
            nd = [r for r in ok if "needed_state" in r]
            print("計", mode, m, f"必要 {sum(r['needed_state'] for r in nd)}/{len(nd)} 不要 {sum(r['unwanted_use'] for r in ok)}/{len(ok)} not_run {sum(r['status'] != 'ok' for r in rows if r['mode'] == mode and r['method'] == m)}")


main()
