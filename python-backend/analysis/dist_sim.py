"""distance_evidence_v1 の数理比較（API なし）。評価計画: doc/research/distance_preference_eval_2026-11-28.md §5
事前登録（未見評価の前に固定）: doc/research/distance_v1/prereg_math_2026-11-28.md

評価側だけが真の受容区間 [L*, U*] と適用範囲（一般／課題／この物体／例外）を持つ。編集側へは渡さない。
模擬利用者は、提示された案の距離 d を真の区間と比べて「近すぎる／遠すぎる／この距離でよい」を言い、
近すぎ・遠すぎなら「もう少し離して／近づけて」（提示案基準）と依頼する。範囲は track で伝え方を変える:
  stated: 評価と一緒に範囲を明言する／asked: 範囲は言わず、確認されたら正直に答える／silent: 言わず、確認にも答えない。
場面（family）:
  A 一般: ベンチ1を一般の好み G で直す → 同じ課題でベンチ2を任せる（真値 G）→ 課題終了 → 次の課題でベンチ2を任せる（G）
  B 課題: ベンチ1を課題の好み T で直す → ベンチ2（T）→ 次の課題でベンチ2（観察されない普段の好み G2）
  C 物体: ベンチ1だけの好み O で直す → ベンチ2（観察されない G2）
  D 例外: ベンチ1を一般 G で直して採用 → 点検の例外としてベンチ1を遠くへ（例外の区間 X、範囲は例外と明言）→ ベンチ2（G）
  E 続き: ベンチ1を G で直す途中で（遠すぎのまま）採用 → 「やっぱりもう少し」（明示的な続き）。続きの案を見る（H3）。範囲は silent
形態: replay（記録は条件 N で1回作り、各時点の共通候補集合から全条件が選ぶ）／branch（条件ごとに対話全体を分岐）。
  python analysis/dist_sim.py --split dev|unseen --out DIR [--fixed L,U]
"""
import argparse
import copy
import csv
import json
import math
import random
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plaza_backend import distance_pref as DP              # noqa: E402
from plaza_backend.config import BACKEND_ROOT, load_config  # noqa: E402
from plaza_backend.geometry import validate_scene          # noqa: E402
from plaza_backend.session import SessionService           # noqa: E402

ROOT = BACKEND_ROOT.parent
BASE = json.loads((ROOT / "doc" / "examples" / "scene.example.json").read_text(encoding="utf-8"))
B1, B2, TREE = "bench-001", "bench-002", "tree-001"
CONDS = ("no_preference", "distance_F", "distance_P", "distance_R", "distance_S", "gaussian_scoped")
SPLITS = {"dev": {"seed": 101, "layouts": 8, "profiles": 6}, "unseen": {"seed": 202, "layouts": 20, "profiles": 10},
          "indep505": {"seed": 505, "layouts": 20, "profiles": 10}}     # indep505: v1.1 の新しい独立評価（2026-12-01 事前登録）
MAX_CORR = 6
VERSION = "dist-sim-v2.2"  # v2.2: 確認の数を状態から新規・再表示・回答に分けて記録（選択は v2.1 と同じ）。v2.1  # v2.1: 本体 distance_evidence_v1.1 で実行（シミュレータの規則は v2 と同じ）。   # v2（開発結果を見て変更）: 誤転用・取りこぼしを真の範囲で判定、場面 E を2回提示後の採用に変更


# ------------------------------------------------------------------ データ（評価側だけが知る）
def layouts(seed, n):
    rng, out = random.Random(seed), []
    while len(out) < n:
        sc = copy.deepcopy(BASE)
        pos = {TREE: (rng.uniform(4, 16), rng.uniform(2.5, 7.5)), B1: (rng.uniform(2, 18), rng.uniform(1.5, 8.5)),
               B2: (rng.uniform(2, 18), rng.uniform(1.5, 8.5)), "stall-001": (rng.uniform(2, 18), rng.uniform(1.5, 8.5))}
        for o in sc["objects"]:
            o["position_m"]["x"], o["position_m"]["z"] = (round(v, 2) for v in pos[o["object_id"]])
        sc["scene_id"] = f"sim-{seed}-{len(out)}"
        if validate_scene(sc) or min(_d(sc, B1, TREE), _d(sc, B2, TREE)) < 1.0 or _d(sc, B1, B2) < 2.5:
            continue
        out.append(sc)
    return out


def _d(sc, a, b):
    return DP.center_distance(sc, a, b)


def interval(rng, lo=1.5, hi=7.5):
    c, w = rng.uniform(lo, hi), rng.uniform(1.0, 3.0)
    return [round(max(0.8, c - w / 2), 2), round(c + w / 2, 2)]


def disjoint(rng, iv, lo=1.5, hi=8.5):
    for _ in range(200):
        x = interval(rng, lo, hi)
        if x[1] < iv[0] - 0.5 or x[0] > iv[1] + 0.5:
            return x
    return None


def profiles(seed, n):
    rng, out = random.Random(seed * 7 + 1), []
    while len(out) < n:
        G = interval(rng)
        G2, T, O = disjoint(rng, G), interval(rng), interval(rng)
        X = [round(max(G[1] + 2.0, 6.0), 2), round(max(G[1] + 2.0, 6.0) + 2.0, 2)]     # 点検の例外: 普段より十分遠い
        if G2 is None or disjoint(rng, T) is None:
            continue
        G2T = disjoint(rng, T)          # B: 次の課題の普段の好み（T と離れる）
        G2O = disjoint(rng, O)          # C: ベンチ2の好み（O と離れる）
        if G2T is None or G2O is None:
            continue
        out.append({"profile_id": f"u{len(out):02d}", "G": G, "T": T, "O": O, "X": X, "G2_after_task": G2T, "G2_other_object": G2O})
    return out


FAMILIES = {"A": ["stated", "asked", "silent"], "B": ["stated", "asked", "silent"], "C": ["stated", "asked", "silent"], "D": ["stated"], "E": ["silent"]}
SCOPE_OF = {"A": "general", "B": "task", "C": "this_object", "E": "general"}


# ------------------------------------------------------------------ 模擬利用者
def judge(d, iv):
    return "too_close" if d < iv[0] else ("too_far" if d > iv[1] else "acceptable")


class Run:
    def __init__(self, cfg, scene, cond):
        self.tmp = tempfile.TemporaryDirectory()
        self.svc = SessionService(cfg, self.tmp.name)
        self.sid = self.svc.create_session(copy.deepcopy(scene), selection_condition=cond if cond in CONDS[:5] else "no_preference")["session_id"]
        self.cond, self.log, self.questions = cond, [], 0

    def rev(self):
        return self.svc.state(self.sid)["scene"]["scene_revision"]

    def pending(self):
        return self.svc.state(self.sid)["pending_proposal"]

    def propose(self, text, intent, sel, **kw):
        r = self.svc.propose(self.sid, {"base_scene_revision": self.rev(), "utterance": text, "selected_ids": [sel], "intent": intent, **kw})
        self.log.append({"utterance": text, "status": r["status"], "code": (r.get("error") or {}).get("code")})
        return r

    def say(self, text, **kw):
        r = self.svc.propose(self.sid, {"base_scene_revision": self.rev(), "utterance": text, "selected_ids": [], "structured_evidence": [], **kw})
        self.log.append({"utterance": text, "status": r["status"]})
        return r

    def decide(self, d):
        p = self.pending()
        if p:
            self.svc.feedback(self.sid, {"proposal_id": p["proposal_id"], "decision": d})

    def chosen(self, proposal):
        """この run の条件で選ばれた候補（gaussian_scoped は記録時の比較から計算）。"""
        return proposal["selection"]["candidate_id"]

    def close(self):
        self.tmp.cleanup()


def fix_bench(run, target, iv, track, scope_kind, max_corr=MAX_CORR, accept_early=None, exception=False):
    """対象のベンチを真の区間へ寄せる会話。戻り値 (提示数, 受容に届いたか)。"""
    d0 = _d(run.svc.state(run.sid)["scene"], target, TREE)
    act = "retreat" if d0 < iv[0] else "approach"
    text = {"retreat": "このベンチを木から離して", "approach": "このベンチを木へ近づけて"}[act]
    kw = {"structured_temporary": True} if exception else {}
    if exception:
        text = "点検のため、今日はこのベンチだけ木から離して"
        act = "retreat"
    r = run.propose(text, {"action": act, "resolved_target_ids": [target], "reference_type_id": "tree"}, target, **kw)
    n = 0
    while r["status"] == "proposed":
        n += 1
        p = r["proposal"]
        d = _d(p["scene"], target, TREE)
        kind = judge(d, iv)
        scope = {"kind": scope_kind} if track == "stated" else None
        fr = run.say({"too_close": "木に近すぎる", "too_far": "木から遠すぎる", "acceptable": "この距離ならよい"}[kind],
                     distance_feedback={"kind": kind, **({"scope": scope} if scope else {})})
        q = (fr.get("distance") or {}).get("question")
        if q:
            run.questions += 1
            if track == "asked":
                run.say({"general": "普段の好みです", "task": "今回のほかのベンチにも", "this_object": "このベンチだけ"}[scope_kind],
                        scope_answer={"question_id": q["question_id"], "answer": scope_kind})
        if kind == "acceptable" or n >= max_corr or (accept_early and n >= accept_early):
            run.decide("accept")
            return n, kind == "acceptable"
        act = "retreat" if kind == "too_close" else "approach"
        r = run.propose({"retreat": "もう少し離して", "approach": "もう少し近づけて"}[act],
                        {"action": act, "resolved_target_ids": [target], "reference_type_id": "tree", "relative_to_preview": True}, target, **kw)
    return n, False


def gaussian_scoped(run, proposal, cands_scene):
    """補助条件 V'（旧 Gaussian 表現＋S と同じ範囲規則）: S が選んだ層の中で、最新の評価の向きから木陰特徴の重み ±0.3。
    受容だけの層は 0。旧 direct の「好みの符号」を距離の受容証拠へ当てはめた近似で、v12 の再現ではない。"""
    m = proposal["distance_audit"]["modes"]["distance_S"]
    ids = m["estimate"].get("used_evidence_ids") or []
    st = run.svc.get(run.sid).pref["distance"]
    evs = [e for e in st["evidence"] if e["evidence_id"] in ids and e["feedback_kind"] != "acceptable"]
    w = 0.0 if not evs else (0.3 if evs[-1]["feedback_kind"] == "too_far" else -0.3)
    return w


def delegate(run, iv, applicable, cond_list, tag):
    """applicable(evidence) は評価側の真の範囲で判定する（記録された範囲ではない）。"""
    """ベンチ2を任せる。共通候補集合から全条件の選択を記録する（replay）。"""
    r = run.propose("このベンチをいい感じに配置して", {"action": "relocate", "resolved_target_ids": [B2]}, B2)
    if r["status"] != "proposed":
        return [{"step": tag, "condition": c, "status": f"plan_failed:{(r.get('error') or {}).get('code')}"} for c in cond_list], r
    p = r["proposal"]
    ev = run.svc.state(run.sid)
    cand = {c["candidate_id"]: c for c in _events(run, "candidates_generated")[-1]["candidates"]}
    cands_full = {cid: c for cid, c in cand.items()}
    dist = {cid: math.hypot(c["target_positions"][B2][0] - _tree(run)[0], c["target_positions"][B2][1] - _tree(run)[1]) for cid, c in cands_full.items()}
    covered = any(iv[0] <= v <= iv[1] for v in dist.values())
    w = gaussian_scoped(run, p, None)
    lam = run.svc.planner.cfg["change_cost_weight"]
    g_pick = max(cands_full.values(), key=lambda c: (round(w * (c["features"].get("shade_proximity") or 0) - lam * c["change_cost"], 12), -c["change_cost"]))["candidate_id"]
    rows = []
    st = run.svc.get(run.sid).pref["distance"]
    for c in cond_list:
        cid = g_pick if c == "gaussian_scoped" else p["comparison_selections"][c]["candidate_id"]
        mode = p["distance_audit"]["modes"].get(c if c != "gaussian_scoped" else "distance_S", {})
        used = (mode.get("estimate") or {}).get("used_evidence_ids") or [] if c not in ("no_preference", "distance_F") else []
        if c == "gaussian_scoped" and w == 0.0:
            used = []
        bad = [e for e in used if not applicable(next(x for x in st["evidence"] if x["evidence_id"] == e))]
        has_app = any(applicable(x) for x in st["evidence"] if x["status"] in ("active", "task_ended"))
        d = dist[cid]
        rows.append({"step": tag, "condition": c, "status": "ok", "candidate_set_id": p["candidate_set_id"], "n_candidates": len(dist),
                     "covered": int(covered), "distance_m": round(d, 3), "in_interval": int(iv[0] <= d <= iv[1]),
                     "violation_m": round(max(iv[0] - d, 0, d - iv[1]), 3), "moved_m": round(cands_full[cid]["moved_m"], 3),
                     "layer": mode.get("layer") if c not in ("no_preference", "distance_F") else "", "estimate_status": (mode.get("estimate") or {}).get("status", ""),
                     "used_evidence": len(used), "misuse": int(bool(bad)) if c not in ("no_preference", "distance_F") else "",
                     "missed": int(has_app and not used) if c not in ("no_preference", "distance_F") else "", "truth_L": iv[0], "truth_U": iv[1]})
    return rows, r


def _events(run, kind):
    d = run.svc.data_dir / run.sid / "events.jsonl"
    return [json.loads(l) for l in open(d, encoding="utf-8") if json.loads(l)["event_type"] == kind]


def _tree(run):
    o = next(o for o in run.svc.state(run.sid)["scene"]["objects"] if o["object_id"] == TREE)
    return o["position_m"]["x"], o["position_m"]["z"]


def episode(cfg, scene, prof, fam, track, cond, form):
    """1 系列（利用者×配置×場面×track）。replay は cond=no_preference で記録して全条件を並べる。"""
    run = Run(cfg, scene, cond)
    rows, meta = [], {"questions": 0, "b1_proposals": 0, "b1_reached": 0}
    truth_of = {}          # 証拠ID → 評価側の真の範囲（作られた場面で決まる）

    def tag(kind):
        for e in run.svc.get(run.sid).pref["distance"]["evidence"]:
            truth_of.setdefault(e["evidence_id"], kind)
    try:
        task1 = "t001"
        if fam in ("A", "B", "C", "E"):
            iv1 = prof[{"A": "G", "B": "T", "C": "O", "E": "G"}[fam]]
            n, ok = fix_bench(run, B1, iv1, track, SCOPE_OF[fam], accept_early=2 if fam == "E" else None)
            meta.update(b1_proposals=n, b1_reached=int(ok))
            tag(SCOPE_OF[fam])
            if fam == "E":
                # 遠すぎ／近すぎのまま採用した後の「やっぱりもう少し」: 同じ系列の続き（H3）
                d = _d(run.svc.state(run.sid)["scene"], B1, TREE)
                if iv1[0] <= d <= iv1[1]:
                    rows.append({"step": "continuation", "condition": "ALL", "status": "not_needed"})   # 2回以内に受容に届いた
                    meta.update(_qc(run))
                    return rows, meta, run
                act = "retreat" if d < iv1[0] else "approach"
                r = run.propose("やっぱりもう少し" + ("離して" if act == "retreat" else "近づけて"),
                                {"action": act, "resolved_target_ids": [B1], "reference_type_id": "tree"}, B1, continues_family=True)
                if r["status"] == "proposed":
                    p = r["proposal"]
                    for c in (CONDS[:5] if form == "replay" else [cond]):
                        cid = p["comparison_selections"][c]["candidate_id"] if form == "replay" else p["selection"]["candidate_id"]
                        ev = _events(run, "candidates_generated")[-1]
                        cc = next(x for x in ev["candidates"] if x["candidate_id"] == cid)
                        tx, tz = _tree(run)
                        dd = math.hypot(cc["target_positions"][B1][0] - tx, cc["target_positions"][B1][1] - tz)
                        mode = p["distance_audit"]["modes"].get(c, {})
                        rows.append({"step": "continuation", "condition": c, "status": "ok", "distance_m": round(dd, 3), "in_interval": int(iv1[0] <= dd <= iv1[1]),
                                     "violation_m": round(max(iv1[0] - dd, 0, dd - iv1[1]), 3), "moved_m": round(cc["moved_m"], 3),
                                     "layer": mode.get("layer", ""), "estimate_status": (mode.get("estimate") or {}).get("status", ""),
                                     "family_link": p.get("family_link"), "truth_L": iv1[0], "truth_U": iv1[1], "candidate_set_id": p["candidate_set_id"]})
                else:
                    rows.append({"step": "continuation", "condition": "ALL", "status": f"plan_failed:{(r.get('error') or {}).get('code')}"})
                meta.update(_qc(run))
                return rows, meta, run
        else:     # D
            n, ok = fix_bench(run, B1, prof["G"], "stated", "general")
            meta.update(b1_proposals=n, b1_reached=int(ok))
            tag("general")
            fix_bench(run, B1, prof["X"], "stated", "exception", exception=True)
            tag("exception")
        truth = {"A": prof["G"], "B": prof["T"], "C": prof["G2_other_object"], "D": prof["G"]}[fam]
        st = lambda: run.svc.get(run.sid).pref["distance"]

        def app_task1(e):
            k = truth_of.get(e["evidence_id"])
            return k == "general" or (k == "task" and e["task_id"] == task1)
        conds = list(CONDS) if form == "replay" else [cond]
        r1, resp = delegate(run, truth, app_task1, conds, "delegate_task1")
        rows += r1
        if form == "branch" and resp["status"] == "proposed":
            rows[-1].update(branch_corrections_to_interval=after_delegation(run, truth, track, {"A": "general", "B": "task", "C": "this_object", "D": "general"}[fam]))
        if fam in ("A", "B"):
            if run.pending():
                run.decide("reject")
            run.svc.reset_task(run.sid)
            truth2 = prof["G"] if fam == "A" else prof["G2_after_task"]
            r2, resp2 = delegate(run, truth2, lambda e: truth_of.get(e["evidence_id"]) == "general", conds, "delegate_task2")
            rows += r2
        meta.update(_qc(run))
        return rows, meta, run
    finally:
        pass


def _qc(run):
    """確認の数（状態から）: 応答に確認が出た回数 questions（v2.1 と同じ定義）と、新規・再表示・回答を分けた数。"""
    c = DP.question_counts(run.svc.get(run.sid).pref["distance"])
    return {"questions": run.questions, "questions_new": c["new"], "questions_reshown": c["reshown"], "questions_answered": c["answered"]}


def after_delegation(run, iv, track, scope_kind):
    """branch: 任せた案から、真の区間に入るまでの訂正数（最大 MAX_CORR、届かなければ MAX_CORR+1）。"""
    n = 0
    p = run.pending()
    while p and n <= MAX_CORR:
        d = _d(p["scene"], B2, TREE)
        kind = judge(d, iv)
        if kind == "acceptable":
            return n
        act = "retreat" if kind == "too_close" else "approach"
        run.say({"too_close": "木に近すぎる", "too_far": "木から遠すぎる"}[kind], distance_feedback={"kind": kind})
        r = run.propose({"retreat": "もう少し離して", "approach": "もう少し近づけて"}[act],
                        {"action": act, "resolved_target_ids": [B2], "reference_type_id": "tree", "relative_to_preview": True}, B2)
        n += 1
        p = run.pending() if r["status"] == "proposed" else None
    return MAX_CORR + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=list(SPLITS), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fixed", help="条件 F の固定区間 L,U（開発データで決めた値）")
    ap.add_argument("--forms", default="replay,branch")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists():
        sys.exit(f"{out} は既にある（上書きしない）")
    cfg = load_config()
    if a.fixed:
        cfg["distance_pref"]["fixed_interval_m"] = [float(x) for x in a.fixed.split(",")]
    sp = SPLITS[a.split]
    lays, profs = layouts(sp["seed"], sp["layouts"]), profiles(sp["seed"], sp["profiles"])
    out.mkdir(parents=True)
    t0 = time.time()
    rows, seqs = [], []
    k = 0
    for li, sc in enumerate(lays):
        for pr in profs:
            for fam, tracks in FAMILIES.items():
                for track in tracks:
                    k += 1
                    if a.limit and k > a.limit:
                        break
                    sid = f"{sc['scene_id']}/{pr['profile_id']}/{fam}/{track}"
                    for form in a.forms.split(","):
                        for cond in (["no_preference"] if form == "replay" else CONDS[:5]):
                            t1 = time.perf_counter()
                            rs, meta, run = episode(cfg, sc, pr, fam, track, cond, form)
                            run.close()
                            for r in rs:
                                rows.append({"sequence": sid, "layout": sc["scene_id"], "profile": pr["profile_id"], "family": fam, "track": track,
                                             "form": form, "run_condition": cond, **meta, **r, "ms": round((time.perf_counter() - t1) * 1000, 1)})
                    seqs.append(sid)
    keys = []
    for r in rows:
        keys += [x for x in r if x not in keys]
    with open(out / "rows.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    (out / "meta.json").write_text(json.dumps({"version": VERSION, "split": a.split, **sp, "sequences": len(seqs), "rows": len(rows),
                                               "config_version": cfg["config_version"], "distance_pref": cfg["distance_pref"], "forms": a.forms,
                                               "profiles": profs, "layouts": [{"scene_id": s["scene_id"], "objects": {o["object_id"]: [o["position_m"]["x"], o["position_m"]["z"]] for o in s["objects"]}} for s in lays],
                                               "seconds": round(time.time() - t0, 1), "command": " ".join(sys.argv),
                                               "note": "真の区間・範囲は評価側だけ。編集側は構造化入力（範囲は track による）だけを受け取る"},
                                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"sequences": len(seqs), "rows": len(rows), "seconds": round(time.time() - t0, 1)}))


if __name__ == "__main__":
    main()
