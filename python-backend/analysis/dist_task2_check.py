"""課題2の開始配置の確認（開発用 seed 101、API なし・構造化の台本利用者）。版: dist-task2-check-v1（2026-12-02）
ペルソナ評価の手順（課題1の終了配置を残して課題2を始める＝現手順 A、全物体を配置の初期状態へ戻す＝改訂手順 B）で、
課題2の bench-002 の開始距離・N と S が実際に選ぶ初回案の距離・評価区間内か・区間内の候補があるかを数える。

- 利用者は評価上の区間（personas_dist_eval_v1.json）に従う構造化の台本（LLM ではない）。課題1でベンチ1を直し、ベンチ2を任せて区間へ入るまで
  直して採用する（各最大 6 回）。R5 は範囲を聞かれたら答える、R6 は評価を言わず移動だけを頼む、それ以外は範囲を明言する。
- 条件は N（no_preference）と S（distance_S）の分岐。H・M は LLM が必要なので含めない。
- 評価用 seed 303 は使わない。結果は手順の選択だけに使い、方式の有効性の証拠にはしない。
  python analysis/dist_task2_check.py --out ../doc/research/distance_v1/task2-start-check-1
"""
import argparse
import csv
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plaza_backend.config import BACKEND_ROOT, load_config   # noqa: E402
import dist_sim as DS                                         # noqa: E402

VERSION = "dist-task2-check-v1"
B1, B2, TREE = DS.B1, DS.B2, DS.TREE
MAXC = 6
TRACK = {"R1": "stated", "R2": "stated", "R3": "stated", "R4": "stated", "R5": "asked", "R6": "none"}
RESTORE_NOTICE = "この配置課題を終了しました。次の配置課題のため、広場の配置を課題の開始時の状態に戻しました。"


def correct(run, target, iv, track, scope, first_resp, exception=False):
    """提示中の案を区間へ寄せる（評価を言う／言わない）。最後に採用する。戻り値 (訂正数, 区間に入ったか)。"""
    r, n = first_resp, 0
    kw = {"structured_temporary": True} if exception else {}
    while r["status"] == "proposed":
        d = DS._d(r["proposal"]["scene"], target, TREE)
        kind = DS.judge(d, iv)
        if track != "none":
            sc = {"scope": {"kind": scope}} if track == "stated" else {}
            fr = run.say({"too_close": "木に近すぎる", "too_far": "木から遠すぎる", "acceptable": "この距離ならよい"}[kind],
                         distance_feedback={"kind": kind, **sc})
            q = (fr.get("distance") or {}).get("question")
            if q and track == "asked":
                run.say("答えます", scope_answer={"question_id": q["question_id"], "answer": scope})
        if kind == "acceptable" or n >= MAXC:
            run.decide("accept")
            return n, kind == "acceptable"
        act = "retreat" if kind == "too_close" else "approach"
        n += 1
        r = run.propose({"retreat": "もう少し離して", "approach": "もう少し近づけて"}[act],
                        {"action": act, "resolved_target_ids": [target], "reference_type_id": "tree", "relative_to_preview": True}, target, **kw)
    return n, False


def task1(run, t):
    sc = run.svc.state(run.sid)["scene"]
    exc = t["b1_scope"] == "exception"
    d0 = DS._d(sc, B1, TREE)
    act = "retreat" if (exc or d0 < t["b1"][0]) else "approach"
    text = "点検のため、今日はこのベンチだけ木から離して" if exc else {"retreat": "このベンチを木から離して", "approach": "このベンチを木へ近づけて"}[act]
    r = run.propose(text, {"action": act, "resolved_target_ids": [B1], "reference_type_id": "tree"}, B1,
                    **({"structured_temporary": True} if exc else {}))
    n1, ok1 = correct(run, B1, t["b1"], "stated" if exc else t["track"], t["b1_scope"], r, exception=exc)
    r = run.propose("このベンチをいい感じに配置して", {"action": "relocate", "resolved_target_ids": [B2]}, B2)
    n2, ok2 = correct(run, B2, t["b2_task1"], t["track"], t["b2_scope"], r)
    return {"t1_b1_corrections": n1, "t1_b1_reached": int(ok1), "t1_b2_corrections": n2, "t1_b2_reached": int(ok2),
            "t1_b2_status": r["status"]}


def task2_measure(run, iv):
    st = run.svc.state(run.sid)["scene"]
    tx, tz = DS._tree(run)
    d0 = DS._d(st, B2, TREE)
    out = {"t2_start_distance_m": round(d0, 3), "t2_start_in_interval": "" if iv is None else int(iv[0] <= d0 <= iv[1])}
    r = run.propose("このベンチをいい感じに配置して", {"action": "relocate", "resolved_target_ids": [B2]}, B2)
    out["t2_status"] = r["status"] if r["status"] == "proposed" else f"failed:{(r.get('error') or {}).get('code')}"
    if r["status"] != "proposed":
        return out
    p = r["proposal"]
    cands = {c["candidate_id"]: c for c in DS._events(run, "candidates_generated")[-1]["candidates"]}
    dist = {cid: math.hypot(c["target_positions"][B2][0] - tx, c["target_positions"][B2][1] - tz) for cid, c in cands.items()}
    out.update(t2_n_candidates=len(cands), t2_min_moved_m=round(min(c["moved_m"] for c in cands.values()), 3))
    if iv is not None:
        out["t2_covered"] = int(any(iv[0] <= v <= iv[1] for v in dist.values()))
    for m, key in (("no_preference", "N"), ("distance_S", "S"), ("distance_F", "F"), ("distance_P", "P")):
        cid = p["comparison_selections"][m]["candidate_id"]
        out[f"t2_{key}_distance_m"] = round(dist[cid], 3)
        out[f"t2_{key}_moved_m"] = round(cands[cid]["moved_m"], 3)
        if iv is not None:
            out[f"t2_{key}_in_interval"] = int(iv[0] <= dist[cid] <= iv[1])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--layouts", type=int, default=8)
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists():
        sys.exit(f"{out} は既にある（上書きしない）")
    cfg = load_config()
    truth = json.loads((BACKEND_ROOT / "personas" / "personas_dist_eval_v1.json").read_text(encoding="utf-8"))["truth"]
    lays = DS.layouts(101, a.layouts)
    rows = []
    for sc in lays:
        for pid, t in truth.items():
            t = {**t, "track": TRACK[pid]}
            for cond in ("no_preference", "distance_S"):
                for proc in ("A_keep_task1_end", "B_restore_initial"):
                    run = DS.Run(cfg, sc, cond)
                    try:
                        row = {"layout": sc["scene_id"], "persona": pid, "run_condition": cond, "procedure": proc,
                               "t1_start_b2_distance_m": round(DS._d(sc, B2, TREE), 3)}
                        row.update(task1(run, t))
                        if run.pending():
                            run.decide("reject")
                        run.svc.reset_task(run.sid)
                        if proc == "B_restore_initial":
                            rr = run.svc.restore_layout(run.sid, sc, notice=RESTORE_NOTICE)
                            row["restore_status"] = rr["status"]
                        row["t1_end_b2_distance_m"] = round(DS._d(run.svc.state(run.sid)["scene"], B2, TREE), 3) if proc == "A_keep_task1_end" else ""
                        row.update(task2_measure(run, t["b2_task2"]))
                        row["t2_interval"] = "" if t["b2_task2"] is None else f"{t['b2_task2'][0]}-{t['b2_task2'][1]}"
                    finally:
                        run.close()
                    rows.append(row)
    out.mkdir(parents=True)
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(out / "rows.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    summ = summarize(rows)
    (out / "summary.json").write_text(json.dumps({"version": VERSION, "seed": 101, "layouts": a.layouts, "config_version": cfg["config_version"],
                                                  "note": "開発用・構造化の台本利用者。手順の選択にだけ使い、有効性の証拠にしない。H・M は含まない",
                                                  "summary": summ, "command": " ".join(sys.argv)}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=1))


def summarize(rows):
    out = {}
    for proc in ("A_keep_task1_end", "B_restore_initial"):
        for cond in ("no_preference", "distance_S"):
            rs = [r for r in rows if r["procedure"] == proc and r["run_condition"] == cond and r["t2_interval"] and r.get("t2_status") == "proposed"]
            m = lambda k: round(sum(int(r[k]) for r in rs) / len(rs), 3) if rs else None
            out[f"{proc}/{cond}"] = {"n_defined": len(rs), "start_in_interval": m("t2_start_in_interval"), "covered": m("t2_covered"),
                                     "N_pick_in_interval": m("t2_N_in_interval"), "S_pick_in_interval": m("t2_S_in_interval"),
                                     "F_pick_in_interval": m("t2_F_in_interval"), "P_pick_in_interval": m("t2_P_in_interval"),
                                     "failed": sum(1 for r in rows if r["procedure"] == proc and r["run_condition"] == cond and r.get("t2_status") != "proposed")}
    return out


if __name__ == "__main__":
    main()
