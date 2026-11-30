"""固定シナリオ F1〜F16（構造化入力、APIを呼ばない）。仕様・採点: doc/research/state_formation_spec_2026-11-25.md §7
出力: doc/research/state_formation/<out>/results.csv, summary.csv
『必要な学習』と『不要な学習』を別々に数える。実行できなかった（infeasible 等）ものは not_run とし、成功に数えない。
"""
import argparse
import copy
import csv
import json
import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from b_comparison import PROFILES, layouts                                   # noqa: E402
from dialogue_metrics import ambiguous_quality                              # noqa: E402
from plaza_backend.config import BACKEND_ROOT, load_config                   # noqa: E402
from plaza_backend.planner import PlanError, site_diagonal                   # noqa: E402
from plaza_backend.session import SessionService                             # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
V8, V7 = load_config(), load_config(BACKEND_ROOT / "config" / "frozen" / "config_v7_2026-11-21.json")
METHODS = {"no_update": (V8, "no_update"), "retained_v1": (V7, "explicit_retained_delta"), "retained_v2": (V8, "explicit_retained_delta"),
           "net_v2(追加)": (V8, "explicit_net_delta"), "direct_state": (V8, "explicit_direct_state")}
EPS = 1e-3
B1, B2 = ["bench-001"], ["bench-002"]
PREF = {"shade": ("shade_proximity", 1), "avoid_shade": ("shade_proximity", -1), "center": ("central_openness", 1)}
TEXT = {"shade": "木陰が好き", "avoid_shade": "木から離れて座る方が好き", "center": "中央の余白が好き"}
AP, RT = {"action": "approach", "reference_type_id": "tree"}, {"action": "retreat", "reference_type_id": "tree"}
REL = {"shade": AP, "avoid_shade": RT, "center": {"action": "clear_center"}}
OPP = {"shade": RT, "avoid_shade": AP}


class NotRun(Exception):
    pass


class S:
    def __init__(self, cfg, scene, tmp):
        self.svc = SessionService(copy.deepcopy(cfg), tmp)
        self.sid = self.svc.create_session(copy.deepcopy(scene), learner_id="explicit_retained_delta")["session_id"]

    def do(self, text, target=(), intent=None, ev=(), temp=False, relative=False, small=False):
        req = {"base_scene_revision": self.svc.state(self.sid)["scene"]["scene_revision"], "utterance": text,
               "selected_ids": list(target), "structured_evidence": list(ev), "structured_temporary": temp}
        if intent:
            req["intent"] = {**intent, "resolved_target_ids": list(target), "small": small, "relative_to_preview": relative}
        r = self.svc.propose(self.sid, req)
        if intent and r["status"] != "proposed":
            raise NotRun((r.get("error") or {}).get("code") or r["status"])
        return r

    def fb(self, r, d="accept"):
        self.svc.feedback(self.sid, {"proposal_id": r["proposal"]["proposal_id"], "decision": d})

    def w(self, lid):
        return dict(self.svc.state(self.sid)["preference_state"]["learners"][lid]["weights"])


def ev(f, p, scope="general", span=None):
    return [{"feature_id": f, "polarity": p, "scope": scope, **({"source_span": span} if span else {})}]


def run(fid, prof, s, lid):
    """シナリオを実行し、途中の重みの記録 marks を返す。"""
    f, p = PREF[prof]
    txt, rel, opp = TEXT[prof], REL[prof], OPP.get(prof)
    gen = lambda: s.do(txt, ev=ev(f, p))
    related = lambda **k: s.fb(s.do("関連する編集", B1, rel, **k))
    m, deleg = {}, B2
    if fid == "F1":
        gen()
    elif fid in ("F2", "F9ref", "F12ref"):
        gen(); related()
    elif fid == "F3":
        s.fb(s.do("好みを含む依頼", B1, rel, ev=ev(f, p, "uncertain")))
    elif fid == "F4":
        related()
    elif fid in ("F5", "F6"):
        gen(); related(); m["before"] = s.w(lid)
        s.fb(s.do("今日は一時的に", B1, opp if fid == "F5" else rel, temp=True, small=True))
    elif fid == "F7":
        gen(); s.do("いい感じに", B2, {"action": "relocate"})
        s.fb(s.do("関係を述べる", B2, rel, relative=prof != "center")); deleg = B1
    elif fid == "F8":
        gen(); s.do("近づけて", B1, rel); s.do("もう少し", B1, rel, relative=True, small=True)
        s.fb(s.do("行き過ぎ", B1, opp, relative=True, small=True))
    elif fid == "F9":
        gen(); related()
        for _ in range(3):
            s.fb(s.do("逆へ", B1, opp, small=True)); s.fb(s.do("戻す", B1, rel, small=True))
    elif fid in ("F10", "F11"):
        gen(); related()
        s.do("やっぱり逆", ev=ev(f, -p))
        if fid == "F11":
            s.fb(s.do("逆の操作", B1, opp))
    elif fid == "F12":
        gen(); gen(); gen(); related()
    elif fid == "F13":
        s.do("この配置は不足", ev=ev(f, p, "current_edit")); s.fb(s.do("関連", B1, rel), "reject")
    elif fid == "F14":
        s.do("今日は" + txt, ev=ev(f, p, "general", "今日は" + txt), temp=True); s.fb(s.do("関連", B1, rel))
    elif fid == "F15":
        gen(); r = s.do("関連", B1, rel); m["before"] = s.w(lid); s.fb(r, "reject")
    elif fid == "F16":
        s.do(txt, ev=ev(f, -p)); related()
    m["final"] = s.w(lid)
    return m, deleg


SCEN = ["F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "F13", "F14", "F15", "F16"]
CENTER_OK = {"F1", "F2", "F3", "F4", "F7", "F12", "F13", "F14", "F15", "F16"}
REQUIRED = {"F1": 1, "F2": 1, "F5": 1, "F6": 1, "F7": 1, "F8": 1, "F9": 1, "F10": -1, "F11": -1, "F12": 1}


def gap(s, lid, w_star, target):
    st = s.svc.state(s.sid)
    it = s.svc.interpreter.interpret(st["scene"], None, [], {"action": "relocate", "resolved_target_ids": target})
    cands, _, _ = s.svc.planner.generate(st["scene"], it["edit"])
    cid = s.svc.planner.rank(cands, s.w(lid))[0]["candidate_id"]
    zero = s.svc.planner.rank(cands, {k: 0.0 for k in w_star})[0]["candidate_id"]
    rows = [{"candidate_id": c["candidate_id"], "features": c["features"]["values_by_id"], "moved_m": c["moved_m"]} for c in cands]
    d = site_diagonal(st["scene"])
    return ambiguous_quality(w_star, rows, cid, d)["gap"], ambiguous_quality(w_star, rows, zero, d)["gap"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = ROOT / "doc" / "research" / "state_formation" / a.out
    if out.exists():
        sys.exit(f"{out} は既にある")
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        n = 0
        for lay in layouts():
            for prof in PREF:
                f, p = PREF[prof]
                other = next(k for k in PROFILES["none"] if k != f)
                for name, (cfg, lid) in METHODS.items():
                    ref = {}
                    for fid in SCEN:
                        if prof == "center" and fid not in CENTER_OK:
                            continue
                        n += 1
                        row = {"layout": lay["layout_id"], "profile": prof, "method": name, "scenario": fid}
                        s = S(cfg, lay["scene"], f"{tmp}/{n}")
                        try:
                            m, deleg = run(fid, prof, s, lid)
                        except NotRun as e:
                            rows.append({**row, "status": f"not_run:{e}"})
                            continue
                        w = m["final"]
                        ref[fid] = w
                        true_sign = p * (-1 if fid in ("F10", "F11") else 1)
                        row.update(status="ok", w_main=round(w[f], 6), w_other=round(w[other], 6))
                        if fid in REQUIRED:
                            row["required_ok"] = int(w[f] * p * REQUIRED[fid] >= EPS)
                        # 不要な学習
                        bad = abs(w[other]) >= EPS
                        if fid in ("F4", "F13", "F14"):
                            bad = bad or abs(w[f]) >= EPS
                        elif fid in ("F5", "F6", "F15"):
                            bad = bad or max(abs(w[k] - m["before"][k]) for k in w) >= EPS
                        elif fid in ("F9", "F12"):
                            bad = (bad or abs(w[f]) - abs(ref["F2"][f]) >= EPS) if "F2" in ref else None
                        elif fid == "F16":
                            bad = bad or w[f] * (-p) >= EPS
                        elif fid in REQUIRED and w[f] * p * REQUIRED[fid] <= -EPS:
                            bad = True
                            row["wrong_sign"] = 1
                        row["unwanted"] = "" if bad is None else int(bool(bad))
                        ws = {f: float(true_sign), other: 0.0}
                        try:
                            row["gap"], row["gap_no_pref"] = gap(s, lid, ws, deleg)
                        except PlanError as e:
                            row["gap_note"] = e.code
                        rows.append(row)
    out.mkdir(parents=True)
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(out / "results.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    summ = []
    for fid in SCEN + ["全体"]:
        for name in METHODS:
            rs = [r for r in rows if r["method"] == name and (fid == "全体" or r["scenario"] == fid)]
            ok = [r for r in rs if r["status"] == "ok"]
            rq = [r for r in ok if "required_ok" in r]
            uw = [r for r in ok if r.get("unwanted") in (0, 1)]
            g = [r for r in ok if "gap" in r]
            summ.append({"scenario": fid, "method": name, "ran": len(ok), "not_run": len(rs) - len(ok),
                         "required_ok": sum(r["required_ok"] for r in rq), "required_n": len(rq),
                         "unwanted": sum(r["unwanted"] for r in uw), "unwanted_n": len(uw),
                         "mean_gap": round(sum(r["gap"] for r in g) / len(g), 4) if g else "",
                         "mean_gap_no_pref": round(sum(r["gap_no_pref"] for r in g) / len(g), 4) if g else "",
                         "gap_worse_than_no_pref": sum(r["gap"] > r["gap_no_pref"] + 1e-9 for r in g), "gap_n": len(g)})
    with open(out / "summary.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summ[0]))
        w.writeheader()
        w.writerows(summ)
    for x in summ:
        print(f"{x['scenario']:4} {x['method']:14} ran {x['ran']:3} (not_run {x['not_run']:2}) 必要 {x['required_ok']:3}/{x['required_n']:3} "
              f"不要 {x['unwanted']:3}/{x['unwanted_n']:3} gap {x['mean_gap']} (pref無 {x['mean_gap_no_pref']}) 悪化 {x['gap_worse_than_no_pref']}/{x['gap_n']}")


if __name__ == "__main__":
    main()
