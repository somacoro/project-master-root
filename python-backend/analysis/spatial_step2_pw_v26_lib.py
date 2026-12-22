"""pw-dev-v26 の共通の部品: 保存応答の読み込み、解釈だけの実行、候補の列挙と採点の実行（1 条件 = 1 プロセス）、全候補の行の保存（一時領域）と読み込み。無送信。

採点の 1 条件は job（場合 × 規則の組）で、python analysis/spatial_step2_pw_v26_lib.py --job <名前> で実行する。結果は一時領域 TMP/jobs/<名前>.pkl（全候補の行と配置）と <名前>.json（要約）。
"""
import copy
import json
import os
import pickle
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v26 as M  # noqa: E402
import spatial_step2_pw_v25_sim as SM  # noqa: E402  読むだけ（環境・旧い対話の状態の読み込み）

sys.argv = _ARGV
from plaza_backend.consensus_w26 import downstream26 as DS26  # noqa: E402
from plaza_backend.consensus_w26 import interpret26 as I26  # noqa: E402

V, PERSONS = M.V, SM.PERSONS
KB = SM.EN.KB
CASES = {"r0": ["round0-X", "round0-Y"], "r1": ["round1-X"], "r7": ["round7-X"]}
CASE_LABEL = {"r0": "初発 X・Y", "r1": "round1-X 単独", "r7": "round7-X 単独"}
UTTS = ["round0-X", "round0-Y", "round1-X", "round3-Y", "round7-X"]
OFF = {}
ON = dict(I26.RULES26_ON)
JOBDIR = M.TMP / "jobs"
_E = {}


def env():
    if "E" not in _E:
        _E["E"] = SM.EN.env21("CS2")
    return _E["E"]


def saved():
    """v25 の構造化応答（変更しない）と段階の表。"""
    d = V.load(M.latest(M.RUN25 / "v8/v8_diageval.json"))
    b = V.load(M.latest(M.RUN25 / "v8/v8b_stages.json"))
    return d, b


def evidence(uid):
    return copy.deepcopy(saved()[0]["utterances"][uid]["raw_evidence"])


def outs_of(us, edit=None):
    out = {}
    for u in us:
        ev = evidence(u)
        if edit:
            ev = edit(u, ev)
        out[u] = json.dumps({"evidence": ev}, ensure_ascii=False)
    return out


def interpret_only(us, rules26, edit=None, origin="saved_real_llm"):
    """解釈と人物別記録まで（候補の列挙・採点なし）。"""
    return DS26.run_downstream26(env(), KB.INT12, SM.source_state(), outs_of(us, edit), select=False, origin=origin, rules26=rules26)


def north_control(u, ev):
    """人工の対照: round0-Y の stage_center_link に範囲『北』を付ける（設置の要求・数量・優先順位は足さない）。"""
    if u == "round0-Y":
        for e in ev:
            if e.get("item") == "stage_center_link":
                e["scope"] = {"type": "label", "labels": ["北"], "logic": None, "text": None}
    return ev


JOBS = {f"{c}_{t}": {"case": c, "rules": r, "edit": None} for c in CASES for t, r in (("off", OFF), ("on", ON))}
JOBS["r0_north"] = {"case": "r0", "rules": ON, "edit": "north_control"}


def compact(r, cands):
    """全候補の行（現行の順序）を、分析に使う欄だけにする。"""
    by = {c["cand_id"]: c for c in cands}
    rows, tie = [], {x["cand_id"]: i for i, x in enumerate(sorted(r["rows"], key=lambda x: tuple(x["tie_key"])))}
    for x in r["rows"]:
        c = by[x["cand_id"]]
        rows.append({"cand_id": x["cand_id"], "geom": x["geom"], "unmet": x["unmet_total"], "F": x["F"], "M": x["M"], "total": x["total"], "n_edits": x["n_edits"], "rank": x["rank"], "tie_rank": tie[x["cand_id"]],
                     "ops": [{q: o.get(q) for q in ("op", "type", "slot", "id", "variant", "region", "region_id") if o.get(q) is not None} for o in c["ops"]], "state": c["state"],
                     "pp": {p: {"U": y["U"], "D": y["D"], "w": y["w"], "s": y["s"], "detail": {i: [(z["wish_id"], z["value"], z["s"]) for z in zz] for i, zz in y["detail"].items()}} for p, y in x["per_person"].items()},
                     "levels": [(z["person"], z["item"], z["scope"], z["bound"], z["level"], z["value"], z["met"]) for z in x["levels"]]})
    return rows


def impl_sha():
    """採点の結果に関わる v26 の実装（解釈・範囲・処理の流れ・この部品）。同じなら、済んだ job の結果を使い回す。"""
    pk = HERE.parent / "plaza_backend" / "consensus_w26"
    return M.sig16([M.file_sha16(pk / f) for f in ("interpret26.py", "places26.py", "pipeline26.py", "downstream26.py")] + [M.file_sha16(__file__)])


def run_job(name):
    j, k, t0, sha0 = JOBS[name], {}, time.time(), impl_sha()
    JOBDIR.mkdir(parents=True, exist_ok=True)
    (JOBDIR / f"{name}.json").unlink(missing_ok=True)
    (JOBDIR / f"{name}.running").write_text(str(os.getpid()))

    def hook(mode, r, cands, base, use, cx):
        row, ch = r["by_id"][r["chosen"]], next(c for c in cands if c["cand_id"] == r["chosen"])
        k.update(n_candidates=len(cands), base_id=base, chosen=r["chosen"], chosen_ops=[{q: o.get(q) for q in ("op", "type", "slot", "id", "variant")} for o in ch["ops"]], n_unmet_by_all=len(r["levels_unmet_by_all_candidates"]),
                 scored={p: {z["wish_id"].split(":", 1)[1]: [z["value"], round(z["s"], 4)] for v in x["detail"].values() for z in v} for p, x in row["per_person"].items()}, weights={p: x["w"] for p, x in row["per_person"].items()},
                 levels=[[z["person"], z["item"], z["scope"], z["bound"], z["level"], z["value"], z["met"]] for z in row["levels"]])
        JOBDIR.mkdir(parents=True, exist_ok=True)
        with open(JOBDIR / f"{name}.pkl", "wb") as f:
            pickle.dump({"rows": compact(r, cands), "chosen": r["chosen"], "mode": mode}, f, protocol=pickle.HIGHEST_PROTOCOL)
    us = CASES[j["case"]]
    rec = DS26.run_downstream26(env(), KB.INT12, SM.source_state(), outs_of(us, globals()[j["edit"]] if j["edit"] else None), select=True, origin="saved_real_llm" if not j["edit"] else "mock", row_hook=hook, rules26=j["rules"])
    k.update(record_brief(rec), utterances=us, rules26=I26.rules_of(j["rules"]), edit=j["edit"], sec=round(time.time() - t0, 1), n_candidate_generation={q: v for q, v in (rec["rounds"][-1].get("candidates") or {}).items() if q in ("n", "truncated", "budget", "n_generated", "stopped")} if rec.get("rounds") else None)
    if impl_sha() != sha0:
        raise SystemExit("実行中に実装が変わった")
    (JOBDIR / f"{name}.json").write_text(json.dumps(dict(k, impl=sha0), ensure_ascii=False), encoding="utf-8")
    (JOBDIR / f"{name}.running").unlink(missing_ok=True)
    print(name, k["n_candidates"], k["chosen_ops"], k["sec"])


def record_brief(rec):
    ev = rec["event_log"]["events"]
    rej = [{"utterance_id": x["event"]["utterance_id"], **{q: x["event"].get(q) for q in ("rejected", "rejected_raw")}} for x in ev if x["event"].get("validation_rejected")]
    held = [{"utterance_id": x["event"]["utterance_id"], "span": x["event"].get("span"), "detail": x["event"].get("detail")} for x in ev if x["event"].get("kind") == "held13"]
    return {"rejected": rej, "held": held}


def _alive(name):
    try:
        os.kill(int((JOBDIR / f"{name}.running").read_text()), 0)
        return True
    except (OSError, ValueError):
        return False


def run_jobs(names, procs=3):
    """別プロセスで並列に実行する。同じ実装で済んだ job の結果は使い回し、実行中の job は終わるのを待つ。"""
    env_ = dict(os.environ, PLAZA_API_DISABLED="1")

    def one(n):
        while _alive(n):
            time.sleep(2)
        if (JOBDIR / f"{n}.json").exists() and V.load(JOBDIR / f"{n}.json").get("impl") == impl_sha():
            return n, V.load(JOBDIR / f"{n}.json")
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--job", n], capture_output=True, text=True, cwd=HERE.parent, env=env_, stdin=subprocess.DEVNULL)
        if r.returncode:
            raise RuntimeError(f"{n}: {r.stderr[-1500:]}")
        return n, V.load(JOBDIR / f"{n}.json")
    with ThreadPoolExecutor(procs) as ex:
        return dict(ex.map(one, names))


def load_rows(name):
    with open(JOBDIR / f"{name}.pkl", "rb") as f:
        return pickle.load(f)


if __name__ == "__main__":
    sys.modules.setdefault("spatial_step2_pw_v26_lib", sys.modules["__main__"])
    if len(sys.argv) == 3 and sys.argv[1] == "--job":
        run_job(sys.argv[2])
