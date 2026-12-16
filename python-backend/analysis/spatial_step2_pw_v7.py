"""pw-dev-v7: v6・R2 の保存記録の再生と、無送信の事後検証（新規の研究 API は使わない。送信 0 回）。

  timing     … 旧版の処理時間の内訳と、結果を変えない高速化（consensus_w7.fast7）の前後の照合（事前に指定した 4 巡）
  gensets    … R2 の 60 巡で使われた候補集合（異なるもの 25 件）を作り直して手元に置く（保存した集合ハッシュと照合する。作業用で、リポジトリには置かない）
  replay     … 旧版の再生: 記録・重み・終了判定（全ての巡）、I′ の生応答の再変換、候補集合と選択（作り直した巡）を保存結果と照合する
検証条件は protocol/prereg_v7.json（実装と採点の前に保存）。原記録を使う分析は全て事後・探索的分析。
出力: doc/research/spatial_consensus/step2_v2/pref_weights/v7/runs/<run_id>/。v6 以前の保存先には書かない。
"""
import argparse
import copy
import hashlib
import json
import os
import pickle
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw as PW  # noqa: E402
import spatial_step2_pw_v6_r2 as R  # noqa: E402
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5 import select5 as S5  # noqa: E402
from plaza_backend.consensus_w5.eventlog5 import EventLog5  # noqa: E402
from plaza_backend.consensus_w6 import convert6 as C6  # noqa: E402
from plaza_backend.consensus_w6 import pipeline6 as P6  # noqa: E402
from plaza_backend.consensus_w6.records6 import RecordStore6  # noqa: E402
from plaza_backend.consensus_w7 import context7 as CX7  # noqa: E402

sys.argv = _ARGV
OUT7 = PW.OUT / "v7"
RUN_ID = "pw-v7-20261216a"
RUN7 = OUT7 / "runs" / RUN_ID
R2RUN = R.RUNS / "pw-r2-20261215b"
SCRATCH = Path(os.environ.get("PW_V7_SCRATCH", "/private/tmp/claude-501/s/548842996643/scratchpad/v7_work"))
PERSONS = R.PERSONS
MODES = ("A", "B", "E")
DIDS = ("r1A", "r1B", "r2A", "r2B", "r3A", "r3B")
FEATS = ("lawn_area", "event_area", "seats", "rest_seats", "bench_count")


def jdump(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=B._default), encoding="utf-8")


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def sha_obj(o):
    return hashlib.sha256(B.canonical(o).encode("utf-8")).hexdigest()


def prereg_sha():
    return (OUT7 / "protocol" / "prereg_v7.sha256").read_text(encoding="utf-8").split()[0]


# ==================================================================================== R2 の保存記録の読み込み
_DLG = {}


def dialogue(did):
    if did not in _DLG:
        d = R2RUN / "dialogues" / did
        st = load(d / "state.json")
        rounds = {p.stem: load(p)["round"] for p in sorted((d / "support" / "rounds").glob("round*.json"), key=lambda p: int(p.stem[5:]))}
        _DLG[did] = {"state": st, "rounds": rounds}
    return _DLG[did]


def raw_output(did, uid):
    """保存した I′ の生応答（解析済みの JSON）。初発は反復ごとの r<rep>-open に 1 回だけある。技術失敗は None。"""
    key = f"r{did[1]}-open" if uid.endswith("-open") else did
    p = R2RUN / "support" / "outputs" / f"{key}_I_{uid}.json"
    if not p.exists():
        return None
    return load(p).get("output")


def props_upto(did, k):
    return [p for p in dialogue(did)["state"]["proposals"] if int(p["proposal_id"][1:]) <= k]


def utterances_upto(did, k):
    return [u for u in dialogue(did)["state"]["utterances"] if int(u["round"][5:]) <= k]


def old_store(did, k):
    """旧版の確定イベントを round k まで適用した人物別の記録（v6 の RecordStore6）。"""
    e = R.env()
    st = dialogue(did)["state"]
    log = EventLog5.from_json(st["event_log"])
    upto = {u["utterance_id"] for u in utterances_upto(did, k)}
    store = RecordStore6(PERSONS, e["settings"].get("store"))
    for row in log.rows:
        if row["utterance_id"] in upto:
            store.apply_event(row)
    return store


# ==================================================================================== 候補集合（作業用の保存。リポジトリには置かない）
def cand_key(did, k):
    rr = dialogue(did)["rounds"][f"round{k}"]
    return rr["candidates"]["set_hash"], rr["candidates"]["n"], rr["base"], rr["next"]


def cand_path(set_hash):
    return SCRATCH / "cands" / f"{set_hash}.pkl"


def generate_set(did, k, fast=True, timers=None):
    e = R.env()
    rr = dialogue(did)["rounds"][f"round{k}"]
    cx = CX7.build_context7(e["spec"], e["settings"], props_upto(did, k), fast=fast)
    base_state = SW.State.from_json(cx["props"][rr["base"]]["state"])
    gen = e["settings"]["gen"]
    if timers is not None:
        _instrument(cx["scene"], timers)
    t0 = time.perf_counter()
    cands, meta = CG.generate(cx["scene"], base_state, f"{rr['next']}_", gen.get("max_edits"), gen.get("budget"), rr["base"])
    return cands, meta, cx, time.perf_counter() - t0


def get_set(did, k):
    """作業用に保存した候補集合を読む。なければ fast で作り、保存した集合ハッシュと照合してから置く。"""
    h, n, _, _ = cand_key(did, k)
    p = cand_path(h)
    if p.exists():
        with open(p, "rb") as f:
            return pickle.load(f)
    cands, meta, _, _ = generate_set(did, k, fast=True)
    got = CA.candidate_set_hash(cands)
    if got != h or len(cands) != n:
        raise SystemExit(f"candidate set mismatch at {did} round{k}: {got} {len(cands)} vs saved {h} {n}")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(f".{os.getpid()}.tmp")
    with open(tmp, "wb") as f:
        pickle.dump(cands, f, protocol=5)
    tmp.replace(p)
    return cands


def _gen_task(args):
    did, k = args
    h, n, _, _ = cand_key(did, k)
    t0 = time.time()
    existed = cand_path(h).exists()
    cands = get_set(did, k)
    return {"dialogue": did, "round": f"round{k}", "set_hash": h, "n": len(cands), "matches_saved": True, "already_cached": existed, "sec": round(time.time() - t0, 1)}


def distinct_sets(rounds_by_did=None):
    seen, tasks = {}, []
    for did in DIDS:
        for k in (rounds_by_did or {}).get(did, range(10)):
            if f"round{k}" not in dialogue(did)["rounds"] or not dialogue(did)["rounds"][f"round{k}"].get("candidates"):
                continue
            h = cand_key(did, k)[0]
            if h not in seen:
                seen[h] = (did, k)
                tasks.append((did, k))
    return tasks


def cmd_gensets(a):
    from multiprocessing import Pool
    tasks = distinct_sets()
    tasks.sort(key=lambda t: -cand_key(*t)[1])
    t0 = time.time()
    with Pool(a.procs) as pool:
        rows = pool.map(_gen_task, tasks, chunksize=1)
    out = {"version": "pw-v7-gensets-v1", "prereg_sha256": prereg_sha(), "generator": "consensus_w3.candgen3.generate（旧版の生成規則）を、同じ値を返す場面クラス fast7.FastEnvScene で実行",
           "n_distinct_sets": len(rows), "n_candidates_total": sum(r["n"] for r in rows), "all_match_saved_hash_and_count": all(r["matches_saved"] for r in rows),
           "wall_sec": round(time.time() - t0, 1), "procs": a.procs, "sets": sorted(rows, key=lambda r: (r["dialogue"], int(r["round"][5:]))),
           "note": "候補の本体は作業用の場所に置き、リポジトリには保存しない（件数・集合ハッシュ・一致だけを残す）。再実行すれば同じ集合が得られる"}
    jdump(RUN7 / "replay" / "candidate_sets.json", out)
    print(json.dumps({k: v for k, v in out.items() if k != "sets"}, ensure_ascii=False))


# ==================================================================================== 採点（旧版の規則）
def score_old(ev, cands, store, base_id, modes=MODES, timers=None):
    e = R.env()
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    og = store.op_goals_active(base_id)
    res = {}
    for m in modes:
        pms = {p: store.person_model(p, m, base_id) for p in PERSONS}
        t0 = time.perf_counter()
        r = S5.score5(ev, cands, pms, og, base_cand, {"tie_rule": e["settings"]["tie_rule"]})
        if timers is not None:
            timers[f"score_{m}"] = round(time.perf_counter() - t0, 3)
        res[m] = {"r": r, "pms": pms}
    return res, base_cand, og


def rows_digest(r):
    """採点の全行（順位・F・M・未達数・各人の s・U・重み）の要約値。高速化の前後の照合に使う。"""
    return sha_obj([{"cand_id": x["cand_id"], "rank": x["rank"], "total": x["total"], "F": x["F"], "M": x["M"], "op_unmet": x["op_unmet"], "geom": x["geom"],
                     "per_person": {p: {"U": v["U"], "s": v["s"], "w": v["w"]} for p, v in x["per_person"].items()}} for x in r["rows"]])


# ==================================================================================== 処理時間の計測と、高速化の前後の照合
class _Timer:
    def __init__(self):
        self.t = {}
        self.n = {}

    def wrap(self, name, fn):
        def inner(*a, **kw):
            t0 = time.perf_counter()
            try:
                return fn(*a, **kw)
            finally:
                self.t[name] = self.t.get(name, 0.0) + time.perf_counter() - t0
                self.n[name] = self.n.get(name, 0) + 1
        return inner


def _instrument(scene, timers):
    """場面のインスタンスに時間の計測を付ける（クラスや旧版のモジュールは変えない）。features は内側で object_checks・geometry_violations を呼ぶ（入れ子の時間を含む）。"""
    tm = timers.setdefault("_timer", _Timer())
    for name in ("features", "geometry_violations", "object_checks"):
        setattr(scene, name, tm.wrap(name, getattr(scene, name)))


TIMING_ROUNDS = [("r1A", 0, "候補が少ない（736）"), ("r1A", 3, "中くらい（7,696）"), ("r1A", 5, "候補が最大（15,736）"), ("r1A", 7, "同じ配置の再提示（14,800）")]


def timing_one(did, k, fast):
    e = R.env()
    rr = dialogue(did)["rounds"][f"round{k}"]
    timers = {}
    t0 = time.perf_counter()
    cands, meta, cx, t_gen = generate_set(did, k, fast=fast, timers=timers)
    tm = timers["_timer"]
    gen_parts = {"generate_total": round(t_gen, 2), "features_in_generate": round(tm.t.get("features", 0.0), 2), "n_features_calls": tm.n.get("features", 0),
                 "geometry_violations_all_calls": round(tm.t.get("geometry_violations", 0.0), 2), "object_checks_all_calls": round(tm.t.get("object_checks", 0.0), 2)}
    n_gv, n_ft = tm.n.get("geometry_violations", 0), tm.n.get("features", 0)
    gv_direct = tm.t.get("geometry_violations", 0.0) * (max(n_gv - n_ft, 0) / n_gv) if n_gv else 0.0      # features の内側の呼び出しを除いた、生成が直接呼ぶ幾何検証（回数の比で按分）
    gen_parts["geometry_check_before_features_estimate"] = round(gv_direct, 2)
    gen_parts["enumeration_apply_dedup_other"] = round(t_gen - tm.t.get("features", 0.0) - gv_direct, 2)
    t1 = time.perf_counter()
    set_hash = CA.candidate_set_hash(cands)
    t_hash = time.perf_counter() - t1
    store = old_store(did, k)
    tm.t.clear()
    tm.n.clear()
    rv = cx["ev"].rv
    rv.value = tm.wrap("regional_value", rv.value)
    sc_t = {}
    res, base_cand, og = score_old(cx["ev"], cands, store, rr["base"], timers=sc_t)
    by = {c["cand_id"]: c for c in cands}
    t2 = time.perf_counter()
    applied = {}
    for m in MODES:
        c = by[res[m]["r"]["chosen"]]
        st_m, alog = SW.apply_edits(cx["scene"], SW.State.from_json(cx["props"][rr["base"]]["state"]), c["ops"])
        applied[m] = {"ops": c["ops"], "physical_key": CA.physical_key(st_m), "applied_all": all(l["result"] == "applied" for l in alog)}
    t_apply = time.perf_counter() - t2
    out = {"dialogue": did, "round": f"round{k}", "fast": fast, "n_candidates": len(cands), "set_hash": set_hash, "set_matches_saved": set_hash == rr["candidates"]["set_hash"] and len(cands) == rr["candidates"]["n"],
           "meta_excluded": meta["excluded"], "n_combos": meta["n_combos_enumerated"], "saved_generation_sec_in_r2": rr["candidates"]["meta"]["elapsed_sec"],
           "time_sec": {"generation": gen_parts, "set_hash": round(t_hash, 2), "scoring_by_mode": sc_t, "regional_value_in_scoring": round(tm.t.get("regional_value", 0.0), 2),
                        "features_in_scoring": round(tm.t.get("features", 0.0), 2), "n_features_calls_in_scoring": tm.n.get("features", 0),
                        "utility_and_aggregation_estimate": round(sum(sc_t.values()) - tm.t.get("regional_value", 0.0), 2), "apply_chosen_3_modes": round(t_apply, 3),
                        "total": round(time.perf_counter() - t0, 2)},
           "selection": {m: {"chosen": res[m]["r"]["chosen"], "chosen_tie_rule": res[m]["r"]["chosen_tie_rule"], "n_ties": res[m]["r"]["n_ties"], "ties": res[m]["r"]["ties"][:12], "rows_digest": rows_digest(res[m]["r"]),
                             "physical_key": applied[m]["physical_key"], "ops": applied[m]["ops"], "applied_all": applied[m]["applied_all"],
                             "matches_saved_choice": res[m]["r"]["chosen"] == rr["selection"][m]["chosen"], "matches_saved_physical_key": applied[m]["physical_key"] == rr["applied_by_mode"][m]["physical_key_after"]} for m in MODES}}
    return out


def _timing_task(args):
    return timing_one(*args)


def cmd_timing(a):
    from multiprocessing import Pool
    tasks = [(did, k, fast) for did, k, _ in TIMING_ROUNDS for fast in (False, True)]
    raw_path = RUN7 / "timing" / "timing_raw.json"
    stage1 = {}
    if a.fast_only and raw_path.exists():        # 旧版の計測値は残し、高速版だけ測り直す（高速化の二段目を足した後。一段目だけの計測値は fast_stage1 として残す）
        prev = load(raw_path)
        keep_old = [r for r in prev if not r["fast"]]
        for r in prev:
            if r["fast"]:
                stage1[(r["dialogue"], r["round"])] = r.get("stage1_time_sec") or r["time_sec"]
        with Pool(min(a.procs, 4)) as pool:
            new_fast = pool.map(_timing_task, [t for t in tasks if t[2]], chunksize=1)
        for r in new_fast:
            r["stage1_time_sec"] = stage1.get((r["dialogue"], r["round"]))
        rows = keep_old + new_fast
        jdump(raw_path, rows)
    elif a.reuse and raw_path.exists():          # 計測は済んでいて、集計だけやり直す時（計測値そのものは変えない）
        rows = load(raw_path)
    else:
        with Pool(min(a.procs, 4)) as pool:      # 計測の間は同時に走らせる数を抑える（時間の比は同じ条件どうしで取る）
            rows = pool.map(_timing_task, tasks, chunksize=1)
        jdump(raw_path, rows)
    cmp_rows = []
    for did, k, label in TIMING_ROUNDS:
        o = next(r for r in rows if r["dialogue"] == did and r["round"] == f"round{k}" and not r["fast"])
        f = next(r for r in rows if r["dialogue"] == did and r["round"] == f"round{k}" and r["fast"])
        eq = {"candidate_set_hash_and_count": o["set_hash"] == f["set_hash"] and o["n_candidates"] == f["n_candidates"], "excluded_counts": o["meta_excluded"] == f["meta_excluded"],
              "chosen_ids": all(o["selection"][m]["chosen"] == f["selection"][m]["chosen"] for m in MODES), "physical_keys": all(o["selection"][m]["physical_key"] == f["selection"][m]["physical_key"] for m in MODES),
              "applied_ops": all(o["selection"][m]["ops"] == f["selection"][m]["ops"] for m in MODES), "per_person_s_U_F_rank_all_rows": all(o["selection"][m]["rows_digest"] == f["selection"][m]["rows_digest"] for m in MODES),
              "ties_and_tie_rule": all(o["selection"][m]["ties"] == f["selection"][m]["ties"] and o["selection"][m]["chosen_tie_rule"] == f["selection"][m]["chosen_tie_rule"] and o["selection"][m]["n_ties"] == f["selection"][m]["n_ties"] for m in MODES),
              "both_match_saved_r2": o["set_matches_saved"] and f["set_matches_saved"] and all(o["selection"][m]["matches_saved_choice"] and f["selection"][m]["matches_saved_choice"] and o["selection"][m]["matches_saved_physical_key"] for m in MODES)}
        cmp_rows.append({"dialogue": did, "round": f"round{k}", "label": label, "n_candidates": o["n_candidates"], "old": o["time_sec"], "fast": f["time_sec"], "fast_stage1_only": f.get("stage1_time_sec"),
                         "speedup_total_stage1_only": None if not f.get("stage1_time_sec") else round(o["time_sec"]["total"] / f["stage1_time_sec"]["total"], 2), "equal": eq, "all_equal": all(eq.values()),
                         "speedup_generation": round(o["time_sec"]["generation"]["generate_total"] / max(f["time_sec"]["generation"]["generate_total"], 1e-9), 2),
                         "speedup_scoring": round(sum(o["time_sec"]["scoring_by_mode"].values()) / max(sum(f["time_sec"]["scoring_by_mode"].values()), 1e-9), 2),
                         "speedup_total": round(o["time_sec"]["total"] / max(f["time_sec"]["total"], 1e-9), 2)})
    # 保存と図（1 巡の記録の書き出しと、公開の配置図 1 枚）
    rr_path = R2RUN / "dialogues" / "r1A" / "support" / "rounds" / "round5.json"
    obj = load(rr_path)
    t0 = time.perf_counter()
    jdump(SCRATCH / "timing_dump_round5.json", obj)
    t_save = time.perf_counter() - t0
    e = R.env()
    st5 = SW.State.from_json(dialogue("r1A")["state"]["proposals"][5]["state"])
    t0 = time.perf_counter()
    R.render(e["scene"], st5, RUN7 / "timing" / "figure_sample_first_call.png", "timing sample (r1A P006)")
    t_fig1 = time.perf_counter() - t0
    t0 = time.perf_counter()
    R.render(e["scene"], st5, RUN7 / "timing" / "figure_sample_second_call.png", "timing sample (r1A P006)")
    t_fig2 = time.perf_counter() - t0
    run_res = load(R2RUN / "run_result.json")
    lat = 0.0
    for p in (R2RUN / "support" / "calls.jsonl", R2RUN / "user_role_and_evaluator_only" / "calls.jsonl"):
        lat += sum((json.loads(l).get("latency_ms") or 0) for l in open(p, encoding="utf-8") if l.strip()) / 1000.0
    by_hash, gen_saved_all = {}, 0.0
    for did in DIDS:
        for rn, rr in dialogue(did)["rounds"].items():
            if rr.get("candidates"):
                by_hash.setdefault(rr["candidates"]["set_hash"], rr["candidates"]["meta"]["elapsed_sec"])
                gen_saved_all += rr["candidates"]["meta"]["elapsed_sec"]
    out = {"version": "pw-v7-timing-v1", "prereg_sha256": prereg_sha(),
           "machine_note": "同じ計算機（10 コア）。旧版と、高速化の一段目（最大連結成分・範囲つきの芝生）は、同じ実行の中で同時に測った（並列 4）。二段目（外形の計算の再利用）を足した高速版は、別の実行で 4 巡を同時に測った。"
                           "絶対値は計算機と負荷に依存する。照合（equal）は、旧版の計測時の結果と、二段目まで入れた高速版の結果の間で取った",
           "stages": {"stage1": "最大連結成分の置き換え＋範囲つきの芝生の値だけを数える経路", "stage2": "stage1＋物体の外形から決まる計算（マスク・重なり・正面の余地・除外領域との交差）の再利用"},
           "rounds": cmp_rows, "all_rounds_equal": all(r["all_equal"] for r in cmp_rows),
           "save_and_figure_sec": {"round_record_json_dump": round(t_save, 3), "round_record_bytes": rr_path.stat().st_size, "public_layout_figure_first_call": round(t_fig1, 2), "public_layout_figure_second_call": round(t_fig2, 2)},
           "r2_run_reference": {"elapsed_sec": run_res["elapsed_sec"], "api_latency_sum_sec": round(lat, 1), "selection_rounds": 60, "distinct_candidate_sets": len(by_hash),
                                "generation_sec_recorded_once_per_distinct_set": round(sum(by_hash.values()), 1),
                                "cache_note": "R2 の実行では、同じ基準配置・同じ案IDの候補集合を対話の間で再利用した（60 巡に対して生成は 25 回）。採点は巡ごとに評価器を作り直すので、範囲つきの値は 60 巡とも候補ごとに計算した"},
           "adopted_in_v7_analysis": None}
    out["adopted_in_v7_analysis"] = bool(out["all_rounds_equal"])
    jdump(RUN7 / "timing" / "timing.json", out)
    print(json.dumps({"all_equal": out["all_rounds_equal"], "rounds": [{k: r[k] for k in ("round", "n_candidates", "speedup_generation", "speedup_scoring", "speedup_total", "all_equal")} |
                                                                    {"old_total": r["old"]["total"], "fast_total": r["fast"]["total"], "stage1_total": (r["fast_stage1_only"] or {}).get("total"), "old_gen": r["old"]["generation"]["generate_total"],
                                                                     "fast_gen": r["fast"]["generation"]["generate_total"], "old_score": r["old"]["scoring_by_mode"], "fast_score": r["fast"]["scoring_by_mode"]} for r in cmp_rows],
                      "save_fig": out["save_and_figure_sec"]}, ensure_ascii=False, indent=1))


# ==================================================================================== 旧版の再生（変更の前の照合）
def support_input_full(did, upto=None):
    """対話の公開入力（Dialogue6.support_input と同じ作り方）。upto=k なら round k の支援処理の時点（発話は round k まで、提示済みの案は P001〜Pk、確定イベントはその発話の分だけ）。"""
    e = R.env()
    st = dialogue(did)["state"]
    cfg = dict(copy.deepcopy(e["settings"]), apply_mode=st["method"], max_proposals=R.CAPS_PLAN["max_proposals"], on_missing_events="error")
    utts, props, log = st["utterances"], st["proposals"], st["event_log"]
    empty = list(st["empty_rounds"])
    if upto is not None:
        utts = [u for u in utts if int(u["round"][5:]) <= upto]
        props = [p for p in props if int(p["proposal_id"][1:]) <= upto]
        ids = {u["utterance_id"] for u in utts}
        log = {"version": log["version"], "utterances": {k: v for k, v in log["utterances"].items() if k in ids}, "events": [r for r in log["events"] if r["utterance_id"] in ids]}
        empty = [r for r in empty if int(r[5:]) <= upto]
    if empty:
        cfg["empty_rounds"] = empty
    return R4.build_support_input4(e["spec"], utts, props, (), cfg, None, log)


HEAD_KEYS = ("base", "utterances", "record_changes", "reactions_to_base", "termination_basis", "all_explicit_accept_of_base", "records_after", "effective_this_turn")


def replay_level1(did):
    """保存した巡の記録は、その巡の時点の支援処理（履歴はその巡まで）の最後の巡。同じ時点ごとに再生して照合する（候補生成・選択は省く）。
    全履歴を一度に再生した記録では、後の巡の再言及が、過去の巡のスナップショットの発話ID列に現れる（旧版の記録が同じ列を参照しているため。値の照合には使わない）。"""
    dl = dialogue(did)
    rec = P6.run_support6(support_input_full(did), cand_cache=None)
    rows, alias = [], 0
    for k in sorted(int(rn[5:]) for rn in dl["rounds"]):
        saved = dl["rounds"][f"round{k}"]
        rk = P6.run_support6(support_input_full(did, k), cand_cache=None, select=False)
        rr = rk["rounds"][-1]
        eq = {kk: B.canonical(rr.get(kk)) == B.canonical(saved.get(kk)) for kk in HEAD_KEYS}
        w_eq = all(rr["records_after"][p]["weights"] == saved["records_after"][p]["weights"] for p in PERSONS)
        full = next(x for x in rec["rounds"] if x["round"] == f"round{k}")
        alias += int(B.canonical(full["records_after"]) != B.canonical(saved["records_after"]))
        rows.append({"round": rr["round"], "saved": True, "base": rr["base"], "equal": eq, "all_equal": all(eq.values()) and rr["round"] == f"round{k}", "weights_equal": w_eq,
                     "statuses": rr["reactions_to_base"], "terminate": rr["all_explicit_accept_of_base"]})
    st = dl["state"]
    term_eq = (rec["terminated"] or {}).get("reason") == (st["terminated"] or {}).get("reason") and (rec["terminated"] or {}).get("n_proposals") == (st["terminated"] or {}).get("n_proposals")
    return {"dialogue": did, "method": st["method"], "n_round_records_saved": len(dl["rounds"]), "n_round_records_replayed": len(rows), "rounds": rows,
            "all_rounds_equal": all(r.get("all_equal") for r in rows) and len(rows) == len(dl["rounds"]), "terminated_replay": rec["terminated"], "terminated_saved": st["terminated"],
            "termination_equal": term_eq, "event_log_fingerprint_equal": rec["event_log_summary"]["fingerprint"] == EventLog5.from_json(st["event_log"]).fingerprint(),
            "rounds_where_single_full_replay_snapshot_differs_by_aliasing": alias}


def reconversion(did, shared_done):
    """保存した I′ の生応答を旧版の検証・変換に通し直して、確定イベントの本体と照合する（初発は反復ごとに 1 回）。"""
    from plaza_backend.consensus_w5 import ingest as ING
    from plaza_backend.consensus_w5 import iprime3 as I3
    from plaza_backend.consensus_w5.eventlog5 import interpretation_flags
    e = R.env()
    st = dialogue(did)["state"]
    log = EventLog5.from_json(st["event_log"])
    rows, cx_cache = [], {}
    for u in st["utterances"]:
        k = int(u["round"][5:])
        shared = k == 0
        if shared:
            key = (did[1], u["utterance_id"])
            if key in shared_done:
                continue
            shared_done.add(key)
        out = raw_output(did, u["utterance_id"])
        head = log.utterances[u["utterance_id"]]
        if out is None:
            rows.append({"unit": f"r{did[1]}-open" if shared else did, "utterance_id": u["utterance_id"], "shared_opening": shared, "raw_output": False,
                         "saved_status": (head.get("interpretation") or {}).get("status"), "equal": (head.get("interpretation") or {}).get("status") == "technical_failure" and head["n_events"] == 0})
            continue
        if k not in cx_cache:
            cx_cache[k] = ING.public_context(e["spec"], e["settings"], props_upto(did, k))
        cx = cx_cache[k]
        uu = {kk: u[kk] for kk in ("utterance_id", "person", "text", "base_proposal_id")}
        res = C6.interpret6(out, uu, cx["X"], cx["vocab"], cx["order"], source_label=f"{I3.IPRIME3_VERSION}(iprime_llm)")
        saved = log.events_for(u["utterance_id"])
        shas = [hashlib.sha256(B.canonical(ev).encode("utf-8")).hexdigest() for ev in res["events"]]
        flags = interpretation_flags(res["events"], res["validation"])
        sflags = [f for f in (head.get("interpretation") or {}).get("flags", []) if f != "contradiction"]
        rows.append({"unit": f"r{did[1]}-open" if shared else did, "utterance_id": u["utterance_id"], "shared_opening": shared, "raw_output": True, "n_events": len(shas), "n_events_saved": len(saved),
                     "events_equal": shas == [r["event_sha"] for r in saved], "flags_equal": [f for f in flags if f != "contradiction"] == sflags, "saved_status": (head.get("interpretation") or {}).get("status"),
                     "n_rejected": len(res["validation"]["rejected"]), "equal": shas == [r["event_sha"] for r in saved]})
    return rows


def _level2_task(args):
    did, k = args
    e = R.env()
    rr = dialogue(did)["rounds"][f"round{k}"]
    t0 = time.time()
    cands = get_set(did, k)
    cx = CX7.build_context7(e["spec"], e["settings"], props_upto(did, k), fast=True)
    store = old_store(did, k)
    res, base_cand, og = score_old(cx["ev"], cands, store, rr["base"])
    by = {c["cand_id"]: c for c in cands}
    base_state = SW.State.from_json(cx["props"][rr["base"]]["state"])
    out = {"dialogue": did, "round": f"round{k}", "base": rr["base"], "next": rr["next"], "n_candidates": len(cands), "set_hash": rr["candidates"]["set_hash"], "candidate_set_equal": True, "modes": {}}
    for m in MODES:
        r = res[m]["r"]
        sv, ap = rr["selection"][m], rr["applied_by_mode"][m]
        c = by[r["chosen"]]
        st_m, _ = SW.apply_edits(cx["scene"], base_state, c["ops"])
        top = r["by_id"][r["chosen"]]
        eq = {"chosen": r["chosen"] == sv["chosen"], "chosen_tie_rule": r["chosen_tie_rule"] == sv["chosen_tie_rule"], "n_ties": r["n_ties"] == sv["n_ties"], "ties": r["ties"][:12] == sv["ties"],
              "weights": {p: res[m]["pms"][p]["weights"] for p in PERSONS} == sv["weights"], "U": {p: v["U"] for p, v in top["per_person"].items()} == sv["U_chosen"],
              "F": top["F"] == sv["F_chosen"], "M": top["M"] == sv["M_chosen"], "op_unmet": top["op_unmet"] == sv["op_unmet_chosen"],
              "physical_key": CA.physical_key(st_m) == ap["physical_key_after"], "features": all(c["features"][f] == ap["features_after"][f] for f in FEATS), "ops": c["ops"] == ap["ops"]}
        out["modes"][m] = {"chosen": r["chosen"], "equal": eq, "all_equal": all(eq.values())}
    out["all_equal"] = all(v["all_equal"] for v in out["modes"].values())
    out["presented_mode_choice_is_next_proposal"] = rr["chosen"]["cand_id"] == out["modes"][dialogue(did)["state"]["method"]]["chosen"]
    out["sec"] = round(time.time() - t0, 1)
    return out


def cmd_replay(a):
    from multiprocessing import Pool
    t0 = time.time()
    l1 = [replay_level1(did) for did in DIDS]
    jdump(RUN7 / "replay" / "replay_level1.json", l1)
    done = set()
    rc = []
    for did in DIDS:
        rc.extend(reconversion(did, done))
    jdump(RUN7 / "replay" / "replay_reconversion.json", rc)
    tasks = [(did, k) for did in DIDS for k in range(10) if dialogue(did)["rounds"][f"round{k}"].get("candidates")]
    tasks.sort(key=lambda t: -cand_key(*t)[1])
    with Pool(a.procs) as pool:
        l2 = pool.map(_level2_task, tasks, chunksize=1)
    l2.sort(key=lambda r: (r["dialogue"], int(r["round"][5:])))
    jdump(RUN7 / "replay" / "replay_level2.json", l2)
    with_out = [r for r in rc if r["raw_output"]]
    summ = {"version": "pw-v7-replay-v1", "prereg_sha256": prereg_sha(), "source_run": "pw-r2-20261215b", "old_code": "consensus_w6.pipeline6.run_support6・convert6.interpret6・select5.score5・candgen3.generate（変更なし）",
            "level1_records_and_termination": {"dialogues": len(l1), "round_records_saved": sum(r["n_round_records_saved"] for r in l1), "round_records_replayed": sum(r["n_round_records_replayed"] for r in l1),
                                               "round_records_equal": sum(1 for r in l1 for x in r["rounds"] if x.get("all_equal")), "weights_equal": sum(1 for r in l1 for x in r["rounds"] if x.get("weights_equal")),
                                               "termination_equal": sum(1 for r in l1 if r["termination_equal"]), "event_log_fingerprint_equal": sum(1 for r in l1 if r["event_log_fingerprint_equal"]),
                                               "compared_fields": list(HEAD_KEYS), "mismatches": [{"dialogue": r["dialogue"], "round": x["round"], "equal": x.get("equal")} for r in l1 for x in r["rounds"] if not x.get("all_equal")],
                                               "method": "保存した巡ごとに、その巡までの履歴で再生した（実行時と同じ時点）",
                                               "single_full_replay_snapshot_differs_by_aliasing": sum(r["rounds_where_single_full_replay_snapshot_differs_by_aliasing"] for r in l1),
                                               "aliasing_note": "全履歴を一度に再生した記録では、後の巡の再言及が過去の巡のスナップショットの発話ID列に現れる（旧版の記録が同じ列を参照している。重み・選択・終了判定には影響しない）"},
            "level1c_rules_off_equals_old": None,
            "level1b_reconversion": {"utterances_counting_shared_opening_once": len(rc), "shared_opening": sum(1 for r in rc if r["shared_opening"]), "reactions": sum(1 for r in rc if not r["shared_opening"]),
                                     "with_raw_output": len(with_out), "technical_failure_no_output": len(rc) - len(with_out), "events_equal": sum(1 for r in with_out if r["events_equal"]),
                                     "flags_equal": sum(1 for r in with_out if r["flags_equal"]), "technical_failures_consistent": sum(1 for r in rc if not r["raw_output"] and r["equal"]),
                                     "mismatches": [r for r in rc if not r["equal"]]},
            "level2_candidates_and_selection": {"selection_rounds_saved": 60, "rounds_regenerated": len(l2), "not_regenerated": 60 - len(l2), "candidate_sets_equal": sum(1 for r in l2 if r["candidate_set_equal"]),
                                                "rounds_all_modes_equal": sum(1 for r in l2 if r["all_equal"]), "mode_rows": len(l2) * 3, "mode_rows_equal": sum(1 for r in l2 for m in MODES if r["modes"][m]["all_equal"]),
                                                "compared_fields": ["chosen", "chosen_tie_rule", "n_ties", "ties", "weights", "U", "F", "M", "op_unmet", "physical_key", "features", "ops"],
                                                "presented_choice_is_next_proposal": sum(1 for r in l2 if r["presented_mode_choice_is_next_proposal"]),
                                                "mismatches": [{"dialogue": r["dialogue"], "round": r["round"], "modes": {m: r["modes"][m]["equal"] for m in MODES if not r["modes"][m]["all_equal"]}} for r in l2 if not r["all_equal"]],
                                                "evaluator": "同じ値を返す fast7 の評価器で採点し、保存値（旧版の実行時の値）と照合した"},
            "wall_sec": round(time.time() - t0, 1)}
    # ---- v7 の規則を全て切った再構築が、旧版の確定イベント・記録と同じになること（v7 の処理の回帰確認）
    ev_ok = ev_n = rec_ok = 0
    for did in DIDS:
        store, log, _, _ = build_state(did, 10, RULES["C0"], "rebuild")
        old = EventLog5.from_json(dialogue(did)["state"]["event_log"])
        for uid in old.utterances:
            ev_n += 1
            ev_ok += [r_["event_sha"] for r_ in old.events_for(uid)] == [r_["event_sha"] for r_ in log.events_for(uid)]
        so = old_store(did, 10)

        def strip(d):
            d = {k_: v for k_, v in d.items() if k_ not in ("levels", "moves")}
            d["lists"] = {k_: v for k_, v in d["lists"].items() if k_ not in ("levels", "moves")}
            return B.canonical(d)
        rec_ok += all(strip(so.snapshot3(p)) == strip(store.snapshot3(p)) for p in PERSONS)
    summ["level1c_rules_off_equals_old"] = {"utterances_per_dialogue_total": ev_n, "events_equal": ev_ok, "dialogues_records_equal": rec_ok, "dialogues": len(DIDS),
                                            "note": "interpret7・RecordStore7 に v7 の規則を全て切って通した結果が、保存した確定イベントの本体と、旧版の記録（RecordStore6）に一致する（初発は対話ごとに数えるので 132）"}
    jdump(RUN7 / "replay" / "replay_summary.json", summ)
    print(json.dumps({k: ({kk: vv for kk, vv in v.items() if kk not in ("compared_fields",)} if isinstance(v, dict) else v) for k, v in summ.items()}, ensure_ascii=False, indent=1))


# ==================================================================================== ③ 終了規則だけの変更（O-pw35）
COLL_ACCEPT = ("accept_unconditional", "accept_with_restatement_only")
UNDETERMINED = ("accept_with_unmatched_content", "reaction_target_unresolved", "accept_target_unresolved", "interpretation_unresolved", "technical_failure")


def collation_labels():
    """評価側の既存の AI 照合（採点の参照にだけ使う。判定の処理には渡さない）。"""
    rows = load(R2RUN / "evaluator_only" / "utterance_rows.json")
    return {(r["unit"], r["utterance_id"]): r["collation"] for r in rows if not r["shared_opening"]}


def raw_rejected(did, uid, event):
    out = raw_output(did, uid)
    res = []
    for x in event.get("rejected") or []:
        raw = (out or {}).get("evidence", [])[x["index"]] if out and x["index"] < len((out or {}).get("evidence", [])) else {}
        res.append({"type": raw.get("type"), "span": raw.get("span"), "direction": raw.get("direction"), "errors": x["errors"]})
    return res


def accept_rows(did):
    from plaza_backend.consensus_w7 import reactions7 as RX7
    dl = dialogue(did)
    st, rounds = dl["state"], dl["rounds"]
    by_utt = {}
    for row in st["event_log"]["events"]:
        by_utt.setdefault(row["utterance_id"], []).append(row)
    texts = {u["utterance_id"]: u for u in st["utterances"]}
    out = []
    for pr in st["presented"]:
        k, pid = pr["k"], pr["proposal_id"]
        rr = rounds[f"round{k}"]
        ulog = {u["utterance_id"]: u for u in rr["utterances"]}
        st7 = {}
        for p in PERSONS:
            uid = f"{p}-k{k:02d}"
            rows = by_utt.get(uid, [])
            has = uid in texts
            cls = dict(zip(ulog[uid]["event_ids"], ulog[uid]["classes"])) if uid in ulog else {}
            interp = {uid: ulog[uid]["interpretation"]} if uid in ulog else {}
            prior = "".join(u["text"] for u in st["utterances"] if u["person"] == p and int(u["round"][5:]) < k)
            rawrej = {uid: [x for r_ in rows if r_["event"].get("validation_rejected") for x in raw_rejected(did, uid, r_["event"])]} if any(r_["event"].get("validation_rejected") for r_ in rows) else None
            s7, basis = RX7.person_status7(rows, cls, pid, interp, has, {uid: texts[uid]["text"]} if has else {}, prior, rawrej)
            st7[p] = (s7, basis)
            out.append({"dialogue": did, "method": st["method"], "rep": st["rep"], "k": k, "proposal_id": pid, "person": p, "utterance_id": uid if has else None, "text": texts[uid]["text"] if has else None,
                        "iprime_status": (interp.get(uid) or {}).get("status"), "V0_status": rr["termination_basis"]["statuses"][p], "V0_blocked_by": rr["termination_basis"]["basis"][p].get("blocked_by"),
                        "V1_status": s7, "evidence_classes": [{kk: d.get(kk) for kk in ("kind", "class", "span", "by") if d.get(kk) is not None} |
                                                               ({"missing": d["coverage"]["missing"], "negation": d["coverage"]["negation"]} if d.get("coverage") else {}) for d in basis.get("evidence_classes", [])]})
        for v in ("V1", "V1s"):
            d = RX7.decide7(pid, st7, v)
            for row in out[-len(PERSONS):]:
                row[f"{v}_all_accept"] = d["terminate"]
        for row in out[-len(PERSONS):]:
            row["V0_all_accept"] = rr["all_explicit_accept_of_base"]
    return out


def cmd_accept(a):
    from plaza_backend.consensus_w7 import reactions7 as RX7
    rows = []
    for did in DIDS:
        rows.extend(accept_rows(did))
    lab = collation_labels()
    chain = load(R2RUN / "evaluator_only" / "chain_summary.json")
    for r in rows:
        L = lab.get((r["dialogue"], r["utterance_id"])) or {}
        r["collation_reaction"] = L.get("reaction")
        r["collation_accept"] = L.get("reaction") in COLL_ACCEPT if L else None
        r["comparable"] = r["iprime_status"] != "technical_failure" and r["utterance_id"] is not None
        for v, ok in (("V0", ("accept",)), ("V1", RX7.ACCEPT_SETS["V1"]), ("V1s", RX7.ACCEPT_SETS["V1s"])):
            sa = r["V0_status" if v == "V0" else "V1_status"] in ok
            r[f"{v}_accept"] = sa
            r[f"{v}_outcome"] = None if r["collation_accept"] is None else ("hit" if sa and r["collation_accept"] else "false_detection" if sa else "miss" if r["collation_accept"] else "correct_non_accept")
    jdump(RUN7 / "accept" / "evaluator_only" / "accept_rows.json", rows)

    def tally(sub, v):
        key = "V0_status" if v == "V0" else "V1_status"
        t = {"n": len(sub), "collation_accept": sum(1 for r in sub if r["collation_accept"]), "system_accept": sum(1 for r in sub if r[f"{v}_accept"]),
             "hit": sum(1 for r in sub if r[f"{v}_outcome"] == "hit"), "false_detection": sum(1 for r in sub if r[f"{v}_outcome"] == "false_detection"),
             "miss": sum(1 for r in sub if r[f"{v}_outcome"] == "miss"), "correct_non_accept": sum(1 for r in sub if r[f"{v}_outcome"] == "correct_non_accept"),
             "undetermined_status": sum(1 for r in sub if r[key] in UNDETERMINED)}
        t["miss_by_system_status"] = {}
        for r in sub:
            if r[f"{v}_outcome"] == "miss":
                t["miss_by_system_status"][r[key]] = t["miss_by_system_status"].get(r[key], 0) + 1
        return t
    comp = [r for r in rows if r["comparable"]]
    firsts = {}
    for did in DIDS:
        sub = [r for r in rows if r["dialogue"] == did]
        f = {}
        for v in ("V0", "V1", "V1s"):
            ks = sorted({r["k"] for r in sub if r[f"{v}_all_accept"]})
            f[v] = ks[0] if ks else None
        ks = sorted(k for k in {r["k"] for r in sub} if all(r["collation_accept"] for r in sub if r["k"] == k))
        f["collation"] = ks[0] if ks else None
        sens = chain["termination_rule_sensitivity_posthoc"]["by_dialogue"][did]
        f["ref_v6_posthoc_unsupported_does_not_block"] = sens["unsupported_does_not_block"]
        f["first_private_all_met"] = sens["first_private_all_met"]
        k1 = f["V1"]
        f["V1_basis"] = None if k1 is None else {r["person"]: {"status": r["V1_status"], "utterance_id": r["utterance_id"], "evidence_classes": r["evidence_classes"]} for r in sub if r["k"] == k1}
        f["rounds_after_V1_termination_are_local_diagnostics"] = None if k1 is None else [k for k in sorted({r["k"] for r in sub}) if k > k1]
        firsts[did] = f
    by_status = {}
    for r in rows:
        by_status[r["V1_status"]] = by_status.get(r["V1_status"], 0) + 1
    by_class = {}
    for r in rows:
        for d in r["evidence_classes"]:
            by_class[d["class"]] = by_class.get(d["class"], 0) + 1
    focus = {"r3A_P003_G4": next(r for r in rows if r["dialogue"] == "r3A" and r["k"] == 3 and r["person"] == "G4"),
             "r2B_G3": [{kk: r[kk] for kk in ("k", "text", "V0_status", "V1_status", "collation_reaction", "evidence_classes")} for r in rows if r["dialogue"] == "r2B" and r["person"] == "G3"],
             "r2B_G4": [{kk: r[kk] for kk in ("k", "V0_status", "V1_status", "collation_reaction")} for r in rows if r["dialogue"] == "r2B" and r["person"] == "G4"]}
    unmatched = [{kk: r[kk] for kk in ("dialogue", "k", "person", "collation_reaction")} | {"missing": [d.get("missing") for d in r["evidence_classes"] if d["class"] == "unmatched"],
                                                                                             "spans": [d.get("span") for d in r["evidence_classes"] if d["class"] == "unmatched"]}
                 for r in rows if r["V1_status"] == "accept_with_unmatched_content"]
    out = {"version": "pw-v7-accept-v1", "prereg_sha256": prereg_sha(), "comparison_type": "③ 終了規則だけの変更（配置列・公開発話・確定イベントは実行時のまま）",
           "reference": "既存の AI 照合（人手の確認なし）。人の正解に対する精度ではない。照合ラベルは採点にだけ使い、判定の処理には渡していない",
           "denominators": {"all_reactions": len(rows), "comparable": len(comp), "excluded_technical_failure": len(rows) - len(comp)},
           "tally_comparable": {v: tally(comp, v) for v in ("V0", "V1", "V1s")}, "tally_all_120": {v: tally(rows, v) for v in ("V0", "V1", "V1s")},
           "by_person_comparable": {p: {v: tally([r for r in comp if r["person"] == p], v) for v in ("V0", "V1", "V1s")} for p in PERSONS},
           "by_proposal_comparable": {str(k): {v: {kk: vv for kk, vv in tally([r for r in comp if r["k"] == k], v).items() if kk in ("n", "collation_accept", "system_accept", "false_detection", "miss", "undetermined_status")}
                                               for v in ("V0", "V1", "V1s")} for k in range(1, 11)},
           "by_method_comparable": {m: {v: tally([r for r in comp if r["method"] == m], v) for v in ("V0", "V1", "V1s")} for m in ("A", "B")},
           "V1_status_counts": by_status, "evidence_class_counts_in_acceptance_utterances": by_class, "first_all_accept_proposal": firsts,
           "focus_cases": focus, "unmatched_content_cases": unmatched,
           "reading": ["V1・V1s の『初めて全員受容になる案』は、元の配置列と発話に終了判定だけを当て直した試算。実際の対話は 10 案まで続いており、その終了結果は変えていない",
                       "V1 で終了が成り立った後の巡は、元の履歴に基づく局所診断", "保存した反応は、未提示の案への反応ではない"]}
    jdump(RUN7 / "accept" / "evaluator_only" / "accept_summary.json", out)
    print(json.dumps({k: out[k] for k in ("denominators", "tally_comparable", "V1_status_counts", "evidence_class_counts_in_acceptance_utterances")} |
                     {"firsts": {d: {kk: vv for kk, vv in f.items() if kk not in ("V1_basis", "rounds_after_V1_termination_are_local_diagnostics")} for d, f in firsts.items()}}, ensure_ascii=False, indent=1))


# ==================================================================================== ①② 数量・十分性・単位・範囲（O-pw36・37）: 当該巡の局所比較と、初発からの状態再構築
RULES = {"C0": {"unit": False, "level": False, "maintain": False, "move": False}, "C1": {"unit": True, "level": False, "maintain": False, "move": False},
         "C2": {"unit": True, "level": True, "maintain": False, "move": False}, "C3": {"unit": True, "level": True, "maintain": True, "move": False}}
COND_LABEL = {"C0": "v6（旧版）", "C1": "単位（U）", "C2": "単位＋最低水準（U＋L）", "C3": "単位＋最低水準＋維持（U＋L＋M）", "C4": "C3 から、述べられた十分性を外す"}
_CX = {}


def context_at(did, j):
    """round j の発話が確定した時点の公開の文脈（提示済みの案は P001〜Pj）。"""
    key = (did, j)
    if key not in _CX:
        e = R.env()
        _CX[key] = CX7.build_context7(e["spec"], e["settings"], props_upto(did, j), fast=True)
    return _CX[key]


def build_state(did, k, rules, how):
    """round k までの人物別の状態を作る。how: 'old'（旧版の確定イベントをそのまま）／'local'（round k の発話だけ rules で処理し直す）／'rebuild'（初発から rules で処理し直す）。
    発話の順・基準案ID・有効期間は実行時のまま。後の発話は入れない。技術失敗の発話は解釈なしのまま。"""
    from plaza_backend.consensus_w5 import iprime3 as I3
    from plaza_backend.consensus_w7 import interpret7 as I7
    from plaza_backend.consensus_w7.records7 import RecordStore7
    e = R.env()
    st = dialogue(did)["state"]
    old = EventLog5.from_json(st["event_log"])
    log = EventLog5()
    info = []
    for u in utterances_upto(did, k):
        j = int(u["round"][5:])
        uid = u["utterance_id"]
        uu = {kk: u[kk] for kk in ("utterance_id", "person", "text", "base_proposal_id")}
        redo = how == "rebuild" or (how == "local" and j == k)
        out = raw_output(did, uid) if redo else None
        if not redo or out is None:
            log.utterances[uid] = copy.deepcopy(old.utterances[uid])
            log.rows.extend(old.events_for(uid))
            info.append({"utterance_id": uid, "round": j, "source": "old_confirmed_events" if not redo else "technical_failure_no_raw_output"})
            continue
        cx = context_at(did, j)
        res = I7.interpret7(out, uu, cx["X"], cx["vocab"], cx["order"], source_label=f"{I3.IPRIME3_VERSION}(iprime_llm)", rules=rules, scene_spec=e["spec"])
        log.confirm5(uu, res["events"], "iprime_llm", I3.IPRIME3_VERSION, RecordStore7.version, res["validation"])
        n_old = len(old.events_for(uid))
        info.append({"utterance_id": uid, "round": j, "source": "reinterpreted", "n_events": len(res["events"]), "n_events_old": n_old, "restored": res["validation"]["restored"],
                     "n_rejected": len(res["validation"]["rejected"]), "n_rejected_old": sum(len(r_["event"].get("rejected") or []) for r_ in old.events_for(uid) if r_["event"].get("validation_rejected")),
                     "levels": [{"item": ev_["target"]["item"], "scope": (ev_["target"].get("scope") or {}).get("label") or "site", "bound": ev_["level"]["bound"], "value": ev_["level"]["value"], "unit": ev_["level"].get("unit"),
                                 "span": ev_["span"]} for ev_ in res["events"] if ev_["kind"] == "level_goal"],
                     "status": log.status_of(uid)["status"], "status_old": (old.utterances[uid].get("interpretation") or {}).get("status")})
    store = RecordStore7(PERSONS, e["settings"].get("store"))
    classes = {}
    for row in log.rows:
        classes[row["event_id"]] = store.apply_event(row)["class"]
    return store, log, info, classes


def person_view(store, p, base_id):
    ps = store.p[p]
    pm = store.person_model(p, "A", base_id)
    return {"active_wishes": sorted(f"{w['item']}|{w['scope_key']}" for w in ps.active_wishes()), "held_wishes": sorted(f"{k_[0]}|{k_[1]}" for k_, w in ps.wishes.items() if w["status"] == "held_needs_new_evaluation"),
            "evaluable_items": sorted(pm["weights"]), "sufficiency": {f"{k_[0]}|{k_[1]}": v for k_, v in sorted(pm["suff"].items())},
            "levels": [f"{e_['target']['item']}|{(e_['target'].get('scope') or {}).get('label') or 'site'}:{e_['level']['bound']}>={e_['level']['value']}" for e_ in store.levels_active() if e_["person"] == p],
            "comparisons": [f"{c['preferred']}>{c['over']}" for c in ps.active_comparisons()], "weights": {m: store.person_model(p, m, base_id)["weights"] for m in MODES}}


def _row_view(row, cand):
    return {"cand_id": row["cand_id"], "rank": row["rank"], "n_edits": row["n_edits"], "F": row["F"], "M": row["M"], "total": row["total"], "op_unmet": row["op_unmet"], "level_unmet": row.get("level_unmet", 0),
            "unmet_total": row.get("unmet_total", row["op_unmet"]), "features": {f: cand["features"][f] for f in FEATS}, "physical_key": cand["physical_key"],
            "per_person": {p: {"U": v["U"], "s": v["s"], "w": v["w"], "values": {k_: [{"scope": d.get("scope_key"), "value": d.get("value"), "s": d.get("s"), "suff_base": d.get("suff_base")} for d in ds] for k_, ds in v["detail"].items()}}
                           for p, v in row["per_person"].items()},
            "levels": [{kk: x.get(kk) for kk in ("person", "item", "scope", "bound", "level", "value", "met", "skipped") if x.get(kk) is not None} for x in row.get("levels", [])],
            "op_goals": [{kk: g.get(kk) for kk in ("person", "item", "scope", "goal_type", "direction", "met", "skipped", "value", "base_value", "quantity") if g.get(kk) is not None} for g in row.get("op_goals", [])]}


def select_with(did, k, store, cands, cx, use_levels=True, drop_suff=False, extra_suff=None):
    from plaza_backend.consensus_w7 import select7 as S7
    e = R.env()
    rr = dialogue(did)["rounds"][f"round{k}"]
    base_id = rr["base"]
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    og = store.op_goals_active(base_id)
    levels = store.levels_active()
    by = {c["cand_id"]: c for c in cands}
    res = {}
    for m in MODES:
        pms = {p: store.person_model(p, m, base_id) for p in PERSONS}
        for p in PERSONS:
            if drop_suff:
                pms[p]["suff"] = {}
            for key_, v in ((extra_suff or {}).get(p) or {}).items():
                pms[p]["suff"][key_] = v
        r = S7.score7(cx["ev"], cands, pms, og, base_cand, {"tie_rule": e["settings"]["tie_rule"]}, levels=levels, moves=(), use_levels=use_levels, use_moves=False)
        top, bs = r["by_id"][r["chosen"]], r["by_id"][base_cand["cand_id"]]
        res[m] = {"chosen": _row_view(top, by[r["chosen"]]), "no_edit": _row_view(bs, base_cand), "n_ties": r["n_ties"], "ops_text": P6.P3.ops_text(by[r["chosen"]]["ops"]), "ops": by[r["chosen"]]["ops"],
                  "levels_unmet_by_all_candidates": r["levels_unmet_by_all_candidates"], "weights": {p: pms[p]["weights"] for p in PERSONS}}
    return res


def _quantity_task(args):
    did, k = args
    e = R.env()
    dl = dialogue(did)
    rr = dl["rounds"][f"round{k}"]
    method = dl["state"]["method"]
    cands = get_set(did, k)
    cx = context_at(did, k)
    presented_key = rr["physical_key_after"]
    out = {"dialogue": did, "method": method, "round": f"round{k}", "base": rr["base"], "next": rr["next"], "n_candidates": len(cands), "presented_next": {"physical_key": presented_key, "features": {f: rr["features_after"][f] for f in FEATS}, "ops_text": rr["chosen"]["ops_text"]},
           "conditions": {}}
    plans = [("C0", "old", "C0", {}), ("C1", "rebuild", "C1", {}), ("C2", "rebuild", "C2", {}), ("C3", "rebuild", "C3", {}), ("C4", "rebuild", "C3", {"drop_suff": True}),
             ("C1_local", "local", "C1", {}), ("C2_local", "local", "C2", {}), ("C3_local", "local", "C3", {})]
    for name, how, rk, kw in plans:
        store, log, info, _ = build_state(did, k, RULES[rk], how)
        sel = select_with(did, k, store, cands, cx, use_levels=rk in ("C2", "C3"), **kw)
        ch = sel[method]["chosen"]
        out["conditions"][name] = {"how": how, "rules": rk, "label": COND_LABEL.get(name.split("_")[0]), "persons": {p: person_view(store, p, rr["base"]) for p in PERSONS},
                                   "by_mode": {m: {"chosen": sel[m]["chosen"]["cand_id"], "physical_key": sel[m]["chosen"]["physical_key"], "features": sel[m]["chosen"]["features"], "ops_text": sel[m]["ops_text"],
                                                   "n_ties": sel[m]["n_ties"]} for m in MODES},
                                   "presented_mode": method, "chosen": ch, "no_edit": sel[method]["no_edit"], "ops_text": sel[method]["ops_text"], "levels_unmet_by_all_candidates": sel[method]["levels_unmet_by_all_candidates"],
                                   "same_as_presented_next": ch["physical_key"] == presented_key, "modes_agree": len({sel[m]["chosen"]["physical_key"] for m in MODES}) == 1,
                                   "seats_added_vs_base": ch["features"]["seats"] - sel[method]["no_edit"]["features"]["seats"], "edits": ch["n_edits"],
                                   "reinterpreted": [x for x in info if x["source"] == "reinterpreted" and (x["restored"] or x["levels"] or x["status"] != x["status_old"])]}
    c0 = out["conditions"]["C0"]
    out["C0_matches_saved_selection"] = all(c0["by_mode"][m]["chosen"] == rr["selection"][m]["chosen"] for m in MODES) and c0["same_as_presented_next"]
    # 評価側だけ: 各条件の選択案が満たす私的条件の数（処理には使わない）
    ev_only = {}
    by = {c["cand_id"]: c for c in cands}
    for name, c in out["conditions"].items():
        cand = by[c["chosen"]["cand_id"]]
        ev_only[name] = {p: {"n_met": (r_ := R.eval_conditions(p, cand, cx["ev"]))["n_met"], "n": r_["n"], "all_met": r_["all_met"]} for p in PERSONS}
    return out, {"dialogue": did, "round": f"round{k}", "private_conditions_met_by_chosen": ev_only}


QUANTITY_TARGETS = [("r1A", k) for k in range(0, 6)] + [(did, k) for did in DIDS if did != "r1A" for k in (3, 4, 5)]


def cmd_quantity(a):
    from multiprocessing import Pool
    from plaza_backend.consensus_w7 import interpret7 as I7
    t0 = time.time()
    tasks = sorted(QUANTITY_TARGETS, key=lambda t: -cand_key(*t)[1])
    with Pool(a.procs) as pool:
        res = pool.map(_quantity_task, tasks, chunksize=1)
    rows = sorted((r[0] for r in res), key=lambda r: (r["dialogue"], int(r["round"][5:])))
    evo = sorted((r[1] for r in res), key=lambda r: (r["dialogue"], int(r["round"][5:])))
    for r in rows:
        jdump(RUN7 / "quantity" / "rounds" / f"{r['dialogue']}_{r['round']}.json", r)
    jdump(RUN7 / "quantity" / "evaluator_only" / "private_conditions_by_condition.json", evo)
    # ---- 保存した単位の拒否の再処理（共有の初発は 1 回）
    e = R.env()
    rej, seen = [], set()
    for did in DIDS:
        st = dialogue(did)["state"]
        for u in st["utterances"]:
            j = int(u["round"][5:])
            key = (did[1], u["utterance_id"]) if j == 0 else (did, u["utterance_id"])
            if key in seen:
                continue
            seen.add(key)
            out = raw_output(did, u["utterance_id"])
            if out is None:
                continue
            cx = context_at(did, j)
            v6 = I7.validate7(out, u["text"], cx["vocab"], RULES["C0"])
            v7 = I7.validate7(out, u["text"], cx["vocab"], RULES["C3"])
            for r_ in v6["rejected"]:
                for er in r_["errors"]:
                    if er.startswith("E6: 単位") and "rest_seats" in er:
                        raw = r_["raw"]
                        restored = next((x for x in v7["restored"] if x["index"] == r_["index"]), None)
                        res7 = I7.interpret7({"evidence": [raw]}, {kk: u[kk] for kk in ("utterance_id", "person", "text", "base_proposal_id")}, cx["X"], cx["vocab"], cx["order"], rules=RULES["C3"], scene_spec=e["spec"]) if restored else None
                        rej.append({"unit": f"r{did[1]}-open" if j == 0 else did, "utterance_id": u["utterance_id"], "span": raw.get("span"), "type": raw.get("type"), "unit_word": (raw.get("quantity") or {}).get("unit"),
                                    "quantity": raw.get("quantity"), "scope": raw.get("scope"), "direction": raw.get("direction"), "restored_by_v7": bool(restored),
                                    "v7_events": None if res7 is None else [{"kind": x["kind"], "item": (x.get("target") or {}).get("item"), "scope": ((x.get("target") or {}).get("scope") or {}).get("label"),
                                                                             "direction": x.get("direction"), "goal_type": x.get("goal_type"), "usable": x.get("usable"), "level": x.get("level"),
                                                                             "needs_clarification": x.get("needs_clarification")} for x in res7["events"]],
                                    "class": "reprocessable_from_saved_output" if restored else "held_unit_dai_not_converted" if (raw.get("quantity") or {}).get("unit") == "台" else "not_restored"})
    jdump(RUN7 / "quantity" / "unit_rejections_reprocessed.json", rej)
    # ---- 集計
    add18 = [r for r in rows if int(r["round"][5:]) in (3, 4, 5)]
    names = ["C0", "C1", "C2", "C3", "C4", "C1_local", "C2_local", "C3_local"]

    def agg(sub, name):
        cs = [r["conditions"][name] for r in sub]
        return {"n": len(cs), "same_as_presented_next": sum(1 for c in cs if c["same_as_presented_next"]), "choice_adds_seats": sum(1 for c in cs if c["seats_added_vs_base"] > 0),
                "choice_is_no_edit": sum(1 for c in cs if c["edits"] == 0), "seats_added_total": sum(c["seats_added_vs_base"] for c in cs), "modes_agree": sum(1 for c in cs if c["modes_agree"]),
                "op_unmet_chosen_0_and_no_edit_0": sum(1 for c in cs if c["chosen"]["op_unmet"] == 0 and c["no_edit"]["op_unmet"] == 0),
                "level_unmet_chosen_equals_no_edit": sum(1 for c in cs if c["chosen"]["level_unmet"] == c["no_edit"]["level_unmet"]),
                "G3_U_chosen_gt_no_edit": sum(1 for c in cs if c["chosen"]["per_person"].get("G3", {}).get("U", 0) > c["no_edit"]["per_person"].get("G3", {}).get("U", 0) + 1e-12),
                "G4_U_chosen_gt_no_edit": sum(1 for c in cs if c["chosen"]["per_person"].get("G4", {}).get("U", 0) > c["no_edit"]["per_person"].get("G4", {}).get("U", 0) + 1e-12),
                "G4_U_chosen_eq_no_edit": sum(1 for c in cs if abs(c["chosen"]["per_person"].get("G4", {}).get("U", 0) - c["no_edit"]["per_person"].get("G4", {}).get("U", 0)) <= 1e-12),
                "total_chosen_lt_no_edit": sum(1 for c in cs if c["chosen"]["total"] < c["no_edit"]["total"])}
    summ = {"version": "pw-v7-quantity-v1", "prereg_sha256": prereg_sha(), "conditions": COND_LABEL, "comparison_types": {"old": "旧版の確定イベント", "local": "① round k の発話だけ v7 で処理", "rebuild": "② 初発から v7 で再構築"},
            "targets": {"r1A_chain": "r1A round0〜round5", "seat_additions_18": "6 対話 × round3・4・5"},
            "C0_matches_saved_selection": sum(1 for r in rows if r["C0_matches_saved_selection"]), "n_rounds": len(rows),
            "seat_additions_18": {n: agg(add18, n) for n in names}, "r1A_chain": {r["round"]: {n: {"chosen": r["conditions"][n]["chosen"]["cand_id"], "ops_text": r["conditions"][n]["ops_text"], "features": r["conditions"][n]["chosen"]["features"],
                                                                                               "same_as_presented_next": r["conditions"][n]["same_as_presented_next"], "unmet_total": r["conditions"][n]["chosen"]["unmet_total"],
                                                                                               "level_unmet": r["conditions"][n]["chosen"]["level_unmet"], "G3_items": r["conditions"][n]["persons"]["G3"]["evaluable_items"],
                                                                                               "G4_items": r["conditions"][n]["persons"]["G4"]["evaluable_items"], "G3_levels": r["conditions"][n]["persons"]["G3"]["levels"],
                                                                                               "G4_levels": r["conditions"][n]["persons"]["G4"]["levels"], "levels_unmet_by_all": r["conditions"][n]["levels_unmet_by_all_candidates"]}
                                                                                           for n in names} for r in rows if r["dialogue"] == "r1A"},
            "unit_rejections": {"n_evidence_counting_shared_opening_once": len(rej), "by_unit_word": {w: sum(1 for x in rej if x["unit_word"] == w) for w in sorted({x["unit_word"] for x in rej})},
                                "restored_by_v7": sum(1 for x in rej if x["restored_by_v7"]), "by_class": {c: sum(1 for x in rej if x["class"] == c) for c in sorted({x["class"] for x in rej})}},
            "reading": ["C1〜C4 の選択は、実際に提示された案列を固定し、同じ候補集合の上で記録だけを変えた 1 巡ごとの試算。選択が実際の次案と違った巡より後は、元の履歴に基づく局所診断",
                        "保存した反応は、未提示の案への反応ではない"], "wall_sec": round(time.time() - t0, 1)}
    jdump(RUN7 / "quantity" / "quantity_summary.json", summ)
    print(json.dumps({k_: summ[k_] for k_ in ("C0_matches_saved_selection", "n_rounds", "seat_additions_18", "unit_rejections")}, ensure_ascii=False, indent=1))


def cmd_quantity_cs(a):
    """人工の対照（機構確認。実際の発話ではない）: r1A の P004 への反応で G3 が十分性を述べたと仮定した時の、P004→P005 の選択。
    CS_a（事前の条件）: 『広場全体は 12 席で十分』＝座席（敷地全体）の基準量 12。 CS_b（事前の条件にない追加）: G3 の評価できる全ての席の希望（座席の各範囲・木の近くの席の各範囲）に、P004 の値を基準量として置く。"""
    did, k = "r1A", 4
    rr = dialogue(did)["rounds"][f"round{k}"]
    cands = get_set(did, k)
    cx = context_at(did, k)
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    out = {"version": "pw-v7-quantity-cs-v1", "prereg_sha256": prereg_sha(), "status": "人工の証拠による機構確認。実LLMの抽出性能でも、実際の対話の結果でもない", "dialogue": did, "round": f"round{k}", "base": rr["base"], "conditions": {}}
    for rk in ("C0", "C3"):
        store, _, _, _ = build_state(did, k, RULES[rk], "old" if rk == "C0" else "rebuild")
        pm = store.person_model("G3", "A", rr["base"])
        subs = [(it, sb["scope_key"], sb["scope"]) for it, sbs in sorted(pm["subs"].items()) for sb in sbs if it in pm["weights"]]
        plans = {"none": None, "CS_a_site_seats_12": {"G3": {("seats", "site"): 12}},
                 "CS_b_all_seat_wishes_at_P004_values": {"G3": {(it, sk): cx["ev"].value(base_cand, it, sc) for it, sk, sc in subs}}}
        for name, extra in plans.items():
            sel = select_with(did, k, store, cands, cx, use_levels=rk == "C3", extra_suff=extra)
            ch, ne = sel["A"]["chosen"], sel["A"]["no_edit"]
            out["conditions"][f"{rk}:{name}"] = {"rules": rk, "extra_sufficiency": None if extra is None else {f"{k_[0]}|{k_[1]}": v for k_, v in extra["G3"].items()}, "G3_evaluable_wishes": [f"{it}|{sk}" for it, sk, _ in subs],
                                                  "chosen": {"cand_id": ch["cand_id"], "ops_text": sel["A"]["ops_text"], "n_edits": ch["n_edits"], "features": ch["features"], "total": ch["total"], "U": {p: v["U"] for p, v in ch["per_person"].items()}},
                                                  "no_edit": {"total": ne["total"], "U": {p: v["U"] for p, v in ne["per_person"].items()}}, "adds_seats": ch["features"]["seats"] > ne["features"]["seats"], "choice_is_no_edit": ch["n_edits"] == 0,
                                                  "modes_agree": len({sel[m]["chosen"]["physical_key"] for m in MODES}) == 1}
    jdump(RUN7 / "quantity" / "artificial_sufficiency_control.json", out)
    for k_, v in out["conditions"].items():
        print(k_, "|", v["chosen"]["ops_text"], "| seats", v["chosen"]["features"]["seats"], "| no_edit:", v["choice_is_no_edit"], "| U", v["chosen"]["U"], "vs", v["no_edit"]["U"], "| suff", v["extra_sufficiency"])


# ==================================================================================== 個別のベンチの移動（O-pw38）: r2B の 2 時点
MOVE_POINTS = [("T1", "r2B", 2, "P002 への反応（G4-k02・G3-k02）と P002→P003 の選択"), ("T2", "r2B", 5, "P005 への反応（G4-k05・G3-k05）と P005→P006 の選択")]
RULES_MOVE_ONLY = {"unit": False, "level": False, "maintain": False, "move": True}
RULES_ALL = {"unit": True, "level": True, "maintain": True, "move": True}
PASS_W = (1.0, 1.5, 2.0)


def generate_id_aware(scene, base_state, prefix, max_edits, budget, base_id):
    """対象IDを区別する別条件: 物理配置が同じでも、どのベンチがどこにあるかが違えば別の候補として残す（識別値に物体IDと位置を含める）。他は candgen3.generate と同じ。"""
    import itertools
    bud = dict(CG.BUDGET_DEFAULT, **(budget or {}))
    singles = CA.single_ops(scene, base_state)
    out, seen, excl = [], set(), {"duplicate": 0, "geometry": 0, "rejected": 0}
    for n in range(0, max_edits + 1):
        for c in itertools.combinations(range(len(singles)), n):
            ops = [singles[i] for i in c]
            if any(CA._conflict(x, y) for x, y in itertools.combinations(ops, 2)):
                continue
            rv = [o for o in ops if o["op"] == "set_region_variant"]
            if len(rv) > 1 and len({o["id"] for o in rv}) < len(rv):
                continue
            if len(out) >= bud["max_candidates"]:
                return out, dict(excl, truncated="max_candidates")
            ops = [dict(o) for o in ops]
            ids = CA._next_ids(base_state, sum(1 for o in ops if o["op"] == "add_object"))
            for o in ops:
                if o["op"] == "add_object":
                    o["id"] = ids.pop(0)
            st, log = SW.apply_edits(scene, base_state, ops)
            if any(l["result"] != "applied" for l in log):
                excl["rejected"] += 1
                continue
            pk = CA.physical_key(st)
            k = pk + "|" + sha_obj(sorted((oid, round(o["x"], 3), round(o["z"], 3)) for oid, o in st.objects.items() if o["type"] == "bench"))[:16]
            if k in seen:
                excl["duplicate"] += 1
                continue
            seen.add(k)
            if scene.geometry_violations(st):
                excl["geometry"] += 1
                continue
            f = scene.features(st)
            f.pop("_masks", None)
            cand = {"cand_id": f"{prefix}{len(out):05d}", "order": len(out), "base_id": base_id, "ops": ops, "n_edits": len(ops), "state": st.to_json(), "physical_key": pk, "identity_key": k, "features": f,
                    "change": CG.change_amount(base_state, st)}
            cand["class"] = CG.classify(scene, cand)
            out.append(cand)
    return out, dict(excl, truncated=None)


def _diag_brief(d):
    return {"to": d.get("to"), "move_distance_m": d.get("move_distance_m"), "x_decreased": bool(d.get("to") and d["to"]["x"] < d["from"]["x"] - 1e-9), "closer_to_lawn_edge": d["closer_to_lawn_edge"],
            "lawn_edge_distance_before_m": d["lawn_edge_distance_before_m"], "lawn_edge_distance_after_m": d["lawn_edge_distance_after_m"], "rest_kept": d["rest_kept"], "rest_seats": d["rest_seats"],
            "south_kept": d["south_kept"], "south_seats_other_benches": d["south_seats_other_benches"], "target_available_after": d["target_available_after"],
            "passage_clear": {w: (v or {}).get("clear") for w, v in (d.get("passage") or {}).items()},
            "passage_walk_cells_in_band": {w: [(d["passage_base"][w] or {}).get("n_walk_cells_in_band"), (v or {}).get("n_walk_cells_in_band")] for w, v in (d.get("passage") or {}).items()}}


def move_point(name, did, k, label):
    from plaza_backend.consensus_w7 import interpret7 as I7
    from plaza_backend.consensus_w7 import move7 as M7
    from plaza_backend.consensus_w7 import select7 as S7
    e = R.env()
    dl = dialogue(did)
    rr = dl["rounds"][f"round{k}"]
    base_id = rr["base"]
    cands = get_set(did, k)
    cx = context_at(did, k)
    scene, ev = cx["scene"], cx["ev"]
    by = {c["cand_id"]: c for c in cands}
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    base_state_json = cx["props"][base_id]["state"]
    W = scene.W
    old_log = EventLog5.from_json(dl["state"]["event_log"])
    # ---- 対象の特定と、抽出・変換の各段階（その巡の発話ごと）
    stages = []
    for u in [x for x in dl["state"]["utterances"] if int(x["round"][5:]) == k]:
        uid = u["utterance_id"]
        out = raw_output(did, uid)
        old_evs = [r_["event"] for r_ in old_log.events_for(uid)]
        row = {"utterance_id": uid, "person": u["person"], "about": u["base_proposal_id"], "text": u["text"], "iprime_status_as_run": (old_log.utterances[uid].get("interpretation") or {}).get("status")}
        if out is None:
            m = __import__("re").search(r"(南西の階段[^、。]*?(?:ベンチ|1台|１台))", u["text"])
            txt = m.group(1) if m else None
            row.update(raw_output=False, researcher_supplied={"note": "I′ の技術失敗で解釈がない。発話の本文から研究者が呼び名を取り出した場合の特定（機構診断。実際の発話解釈ではない）", "object_id_text": txt,
                                                              "resolution": M7.resolve_object(e["spec"], base_state_json, txt) if txt else None})
            stages.append(row)
            continue
        uu = {kk: u[kk] for kk in ("utterance_id", "person", "text", "base_proposal_id")}
        v6 = I7.validate7(out, u["text"], cx["vocab"], RULES["C0"])
        r7 = I7.interpret7(out, uu, cx["X"], cx["vocab"], cx["order"], rules=RULES_ALL, scene_spec=e["spec"])
        items = []
        for i, raw in enumerate(out["evidence"]):
            if not raw.get("object_id_text"):
                continue
            rejected_v6 = next((x["errors"] for x in v6["rejected"] if x["index"] == i), None)
            ev6 = next((x for x in old_evs if x.get("span") == raw.get("span") and x["kind"] == "op_goal"), None)
            ev7 = next((x for x in r7["events"] if x.get("span") == raw.get("span") and x.get("goal_type") == "object_move"), None)
            items.append({"iprime": {kk: raw.get(kk) for kk in ("type", "span", "item", "object_text", "object_id_text", "scope", "direction", "quantity", "persistence")},
                          "v6": {"validation_rejected": rejected_v6, "event": None if ev6 is None else {"goal_type": ev6.get("goal_type"), "usable": ev6.get("usable"), "needs_clarification": ev6.get("needs_clarification")}},
                          "v7": None if ev7 is None else {"goal_type": ev7["goal_type"], "usable": ev7["usable"], "object_id": ev7["target"]["object_id"], "resolution": ev7["move"]["resolution"],
                                                          "destination": ev7["move"]["destination"], "conditional": ev7["move"]["conditional"], "needs_clarification": ev7.get("needs_clarification")}})
        row.update(raw_output=True, object_specific_evidence=items,
                   other_v7_events=[{"kind": x["kind"], "item": (x.get("target") or {}).get("item"), "scope": ((x.get("target") or {}).get("scope") or {}).get("label"), "direction": x.get("direction"), "goal_type": x.get("goal_type"),
                                     "usable": x.get("usable"), "span": (x.get("span") or "")[:60]} for x in r7["events"] if x.get("goal_type") != "object_move" and x["kind"] in ("op_goal", "conditional_wish", "sufficiency", "unsupported")])
        stages.append(row)
    ids = {it["v7"]["object_id"] for row in stages for it in row.get("object_specific_evidence", []) if it["v7"] and it["v7"]["object_id"]}
    target = sorted(ids)[0] if len(ids) == 1 else None
    out = {"timepoint": name, "label": label, "dialogue": did, "round": f"round{k}", "base": base_id, "next": rr["next"], "n_candidates": len(cands), "set_hash": rr["candidates"]["set_hash"], "stages_by_utterance": stages,
           "target_object_id": target, "target_resolved_uniquely_from_public_info": target is not None}
    if target is None:
        return out
    # ---- 既存の候補集合（旧規則の重複除去の後）にある、対象を動かす候補の診断
    movers = [c for c in cands if M7.moved_to(c, target)]
    old_644 = [c for c in movers if M7.moved_to(c, target)["x"] < W / 2]
    diags = {c["cand_id"]: M7.diagnostics(scene, ev, base_cand, c, target, toward="西", edge_side="西", widths=PASS_W) for c in movers}
    base_pass = {str(w): (M7.loop_clear(scene, SW.State.from_json(base_cand["state"]), w) or {}).get("clear") for w in PASS_W}

    def cnt(fn):
        return sum(1 for c in movers if fn(diags[c["cand_id"]]))
    lawn_same = {c["cand_id"]: not any(o["op"] == "set_region_variant" for o in c["ops"]) for c in movers}

    def not_reduced(cid, w):
        """事前の条件にない補足: 芝生の形が基準案と同じで、帯の中の通れるセルが基準案より減らない（基準案で一周が成り立たない場面でも使える相対的な条件）。"""
        d = diags[cid]
        a_, b_ = (d["passage"][str(w)] or {}).get("n_walk_cells_in_band"), (d["passage_base"][str(w)] or {}).get("n_walk_cells_in_band")
        return bool(lawn_same[cid] and a_ is not None and b_ is not None and a_ >= b_)
    allc = lambda d, w: d["closer_to_lawn_edge"] and d["rest_kept"] and d["south_kept"] and d["target_available_after"] and (d["passage"][str(w)] or {}).get("clear")  # noqa: E731
    allr = lambda cid, w: diags[cid]["closer_to_lawn_edge"] and diags[cid]["rest_kept"] and diags[cid]["south_kept"] and diags[cid]["target_available_after"] and not_reduced(cid, w)  # noqa: E731
    counts = {"moves_target": len(movers), "old_criterion_destination_in_west_half": len(old_644), "single_edit_moves": sum(1 for c in movers if c["n_edits"] == 1),
              "x_decreased（西へ動いた）": cnt(lambda d: d["to"]["x"] < d["from"]["x"] - 1e-9), "closer_to_lawn_west_edge": cnt(lambda d: d["closer_to_lawn_edge"]), "rest_seats_kept": cnt(lambda d: d["rest_kept"]),
              "south_seats_kept": cnt(lambda d: d["south_kept"]), "target_available_after": cnt(lambda d: d["target_available_after"]),
              "passage_clear": {str(w): cnt(lambda d, w=w: (d["passage"][str(w)] or {}).get("clear")) for w in PASS_W},
              "all_criteria_except_x_decrease": {str(w): cnt(lambda d, w=w: allc(d, w)) for w in PASS_W}, "passage_clear_at_base": base_pass,
              "lawn_shape_unchanged": sum(1 for c in movers if lawn_same[c["cand_id"]]),
              "passage_not_reduced_vs_base（補足）": {str(w): sum(1 for c in movers if not_reduced(c["cand_id"], w)) for w in PASS_W},
              "all_criteria_with_relative_passage（補足）": {str(w): sum(1 for c in movers if allr(c["cand_id"], w)) for w in PASS_W}}
    singles = sorted(({"cand_id": c["cand_id"], "slot": c["ops"][0].get("slot")} | _diag_brief(diags[c["cand_id"]]) for c in movers if c["n_edits"] == 1), key=lambda x: (x["lawn_edge_distance_after_m"] is None, x["lawn_edge_distance_after_m"]))
    # ---- 採点・選択: 実行時（旧版）／移動の操作目標だけ足す／v7 全体＋移動
    res = {}
    plans = [("M0_as_run", "old", RULES["C0"], False, False), ("M1_move_goal_only", "rebuild", RULES_MOVE_ONLY, False, True), ("M2_v7_all_with_move", "rebuild", RULES_ALL, True, True)]
    for pname, how, rules, use_levels, use_moves in plans:
        store, _, _, _ = build_state(did, k, rules, how)
        og = store.op_goals_active(base_id)
        moves = store.moves_active(base_id) if use_moves else []
        pms = {p: store.person_model(p, "A", base_id) for p in PERSONS}
        r = S7.score7(ev, cands, pms, og, base_cand, {"tie_rule": e["settings"]["tie_rule"]}, levels=store.levels_active(), moves=moves, use_levels=use_levels, use_moves=use_moves)
        ch = by[r["chosen"]]
        d_ch = M7.diagnostics(scene, ev, base_cand, ch, target, toward="西", edge_side="西", widths=PASS_W)
        ranked_movers = sorted(((r["rank"][c["cand_id"]], c["cand_id"]) for c in movers))
        best_all = {str(w): next(({"rank": rk, "cand_id": cid, "ops_text": P6.P3.ops_text(by[cid]["ops"]), "features": {f: by[cid]["features"][f] for f in FEATS}, "total": r["by_id"][cid]["total"]}
                                  for rk, cid in ranked_movers if allc(diags[cid], w)), None) for w in PASS_W}
        res[pname] = {"how": how, "rules": rules, "move_goals": [{"person": m_["person"], "object_id": m_["target"]["object_id"], "usable": m_["usable"], "conditional": m_["move"]["conditional"],
                                                                  "destination": m_["move"]["destination"]} for m_ in moves],
                      "chosen": {"cand_id": r["chosen"], "ops_text": P6.P3.ops_text(ch["ops"]), "features": {f: ch["features"][f] for f in FEATS}, "total": r["by_id"][r["chosen"]]["total"],
                                 "unmet_total": r["by_id"][r["chosen"]]["unmet_total"], "U": {p: v["U"] for p, v in r["by_id"][r["chosen"]]["per_person"].items()}, "n_ties": r["n_ties"],
                                 "moves_target": d_ch["moved"], "diagnostics": _diag_brief(d_ch) if d_ch["moved"] else None},
                      "best_ranked_candidate_moving_target": None if not ranked_movers else {"rank": ranked_movers[0][0], "cand_id": ranked_movers[0][1], "ops_text": P6.P3.ops_text(by[ranked_movers[0][1]]["ops"])},
                      "best_ranked_candidate_meeting_all_criteria": best_all,
                      "best_ranked_candidate_closer_to_lawn_edge": next(({"rank": rk, "cand_id": cid, "ops_text": P6.P3.ops_text(by[cid]["ops"]), "features": {f: by[cid]["features"][f] for f in FEATS},
                                                                           "diagnostics": _diag_brief(diags[cid])} for rk, cid in ranked_movers if diags[cid]["closer_to_lawn_edge"] and diags[cid]["target_available_after"]), None),
                      "best_ranked_candidate_meeting_all_with_relative_passage": {str(w): next(({"rank": rk, "cand_id": cid, "ops_text": P6.P3.ops_text(by[cid]["ops"]), "features": {f: by[cid]["features"][f] for f in FEATS},
                                                                                                 "total": r["by_id"][cid]["total"], "total_gap_to_chosen": round(r["by_id"][cid]["total"] - r["by_id"][r["chosen"]]["total"], 9),
                                                                                                 "diagnostics": _diag_brief(diags[cid])} for rk, cid in ranked_movers if allr(cid, w)), None) for w in PASS_W},
                      "matches_saved_choice": r["chosen"] == rr["selection"]["A"]["chosen"] if pname == "M0_as_run" else None}
    out.update(counts_among_existing_candidates=counts, single_edit_moves=singles, selection=res,
               note_644="旧集計の 644 は『対象を動かし、移動先が敷地の西半分』。元の位置も西半分なので、西へ動いたことは示さない" if name == "T1" else None)
    return out


def dedup_pair(did="r2B", k=2):
    """物理配置が同じで、対象のベンチの行き先だけが違う 1 組（旧規則の重複除去でどちらが残るか）。通常の編集権限・編集の適用・幾何検証を使う。"""
    from plaza_backend.consensus_w7 import move7 as M7
    e = R.env()
    rr = dialogue(did)["rounds"][f"round{k}"]
    cx = context_at(did, k)
    scene, ev = cx["scene"], cx["ev"]
    cands = get_set(did, k)
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    base_state = SW.State.from_json(cx["props"][rr["base"]]["state"])
    slots = {s_["id"]: s_ for s_ in e["spec"]["slots"]}
    ref = next((c for c in cands if c["cand_id"] == "P003_01275"), None)

    def mk(move_slot, add_slot):
        a, b = slots[move_slot], slots[add_slot]
        return [{"op": "move_object", "id": "bench#3", "slot": a["id"], "x": a["x"], "z": a["z"], "yaw_deg": a["yaw_deg"]},
                {"op": "add_object", "type": "bench", "id": CA._next_ids(base_state, 1)[0], "slot": b["id"], "x": b["x"], "z": b["z"], "yaw_deg": b["yaw_deg"]}]
    rows = {}
    for name, (ms, as_) in (("A_move_to_K_T8_add_K_T6", ("K_T8", "K_T6")), ("B_move_to_K_T6_add_K_T8", ("K_T6", "K_T8"))):
        ops = mk(ms, as_)
        st, log = SW.apply_edits(scene, base_state, ops)
        f = scene.features(st)
        f.pop("_masks", None)
        cand = {"cand_id": name, "ops": ops, "n_edits": 2, "state": st.to_json(), "physical_key": CA.physical_key(st), "features": f}
        d = M7.diagnostics(scene, ev, base_cand, cand, "bench#3", toward="西", edge_side="西", widths=PASS_W)
        kept = next((c for c in cands if c["physical_key"] == cand["physical_key"]), None)
        rows[name] = {"ops": ops, "applied_all": all(l["result"] == "applied" for l in log), "geometry_violations": len(scene.geometry_violations(st)), "physical_key": cand["physical_key"],
                      "features": {x: f[x] for x in FEATS}, "bench_positions_by_id": {oid: [o["x"], o["z"], o.get("slot")] for oid, o in sorted(st.objects.items()) if o["type"] == "bench"},
                      "target": _diag_brief(d), "kept_candidate_in_old_set": None if kept is None else {"cand_id": kept["cand_id"], "ops": kept["ops"]},
                      "this_ops_is_the_kept_one": kept is not None and sorted((o["op"], o.get("id"), o.get("slot")) for o in kept["ops"]) == sorted((o["op"], o.get("id"), o.get("slot")) for o in ops)}
    a, b = rows["A_move_to_K_T8_add_K_T6"], rows["B_move_to_K_T6_add_K_T8"]
    return {"base": rr["base"], "reference_candidate_P003_01275": None if ref is None else {"ops": ref["ops"], "physical_key": ref["physical_key"]}, "pair": rows,
            "both_applicable": a["applied_all"] and b["applied_all"] and a["geometry_violations"] == 0 and b["geometry_violations"] == 0, "physical_keys_equal": a["physical_key"] == b["physical_key"],
            "features_equal": a["features"] == b["features"], "target_destination_differs": a["target"]["to"] != b["target"]["to"],
            "target_move_distance_m": {"A": a["target"]["move_distance_m"], "B": b["target"]["move_distance_m"]},
            "target_lawn_edge_distance_after_m": {"A": a["target"]["lawn_edge_distance_after_m"], "B": b["target"]["lawn_edge_distance_after_m"]},
            "kept_by_old_dedup": "A" if a["this_ops_is_the_kept_one"] else "B" if b["this_ops_is_the_kept_one"] else "other_ops",
            "reading": "旧規則は物理配置が同じ候補の最初の 1 件だけを残す。物体IDに付いた依頼（このベンチを動かす）の達成は、残った方の編集の書き方で決まる"}


def id_aware_check(did="r2B", k=2):
    """対象IDを区別する別条件（T1 だけ）。旧規則の候補集合は変えない。"""
    from plaza_backend.consensus_w7 import move7 as M7
    from plaza_backend.consensus_w7 import select7 as S7
    e = R.env()
    rr = dialogue(did)["rounds"][f"round{k}"]
    cx = context_at(did, k)
    scene, ev = cx["scene"], cx["ev"]
    old = get_set(did, k)
    base_state = SW.State.from_json(cx["props"][rr["base"]]["state"])
    gen = e["settings"]["gen"]
    t0 = time.time()
    cands, excl = generate_id_aware(scene, base_state, f"{rr['next']}i_", gen.get("max_edits"), gen.get("budget"), rr["base"])
    t_gen = time.time() - t0
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    target = "bench#3"
    movers = [c for c in cands if M7.moved_to(c, target)]
    movers_old = [c for c in old if M7.moved_to(c, target)]
    old_keys = {c["physical_key"] for c in old}
    store, _, _, _ = build_state(did, k, RULES_MOVE_ONLY, "rebuild")
    og, moves = store.op_goals_active(rr["base"]), store.moves_active(rr["base"])
    pms = {p: store.person_model(p, "A", rr["base"]) for p in PERSONS}
    out = {"n_old": len(old), "n_id_aware": len(cands), "added_by_id_distinction": len(cands) - len(old), "physical_layouts_id_aware": len({c["physical_key"] for c in cands}),
           "same_physical_layouts_as_old": {c["physical_key"] for c in cands} == old_keys, "excluded": excl, "generation_sec": round(t_gen, 1),
           "candidates_moving_target": {"old": len(movers_old), "id_aware": len(movers)}, "physical_layouts_reachable_by_moving_target": {"old": len({c["physical_key"] for c in movers_old}), "id_aware": len({c["physical_key"] for c in movers})}}
    sel = {}
    for name, cs, bc in (("old_set", old, next(c for c in old if c["n_edits"] == 0)), ("id_aware_set", cands, base_cand)):
        r = S7.score7(ev, cs, pms, og, bc, {"tie_rule": e["settings"]["tie_rule"]}, levels=(), moves=moves, use_levels=False, use_moves=True)
        by = {c["cand_id"]: c for c in cs}
        ch = by[r["chosen"]]
        sel[name] = {"chosen": r["chosen"], "ops_text": P6.P3.ops_text(ch["ops"]), "physical_key": ch["physical_key"], "features": {f: ch["features"][f] for f in FEATS}, "total": r["by_id"][r["chosen"]]["total"],
                     "unmet_total": r["by_id"][r["chosen"]]["unmet_total"], "n_ties": r["n_ties"], "n_candidates_meeting_move_goal": sum(1 for x in r["rows"] if x["move_unmet"] == 0)}
    out["selection_with_move_goal_only"] = sel
    out["choice_physical_layout_changes_with_id_distinction"] = sel["old_set"]["physical_key"] != sel["id_aware_set"]["physical_key"]
    return out


def cmd_move(a):
    t0 = time.time()
    pts = [move_point(*p_) for p_ in MOVE_POINTS]
    dd = dedup_pair()
    ida = id_aware_check()
    e = R.env()
    from plaza_backend.consensus_w7 import move7 as M7
    s2 = SW.State.from_json(context_at("r2B", 2)["props"]["P002"]["state"])
    occ = {o.get("slot") for o in s2.objects.values() if o.get("slot")}
    lawn = next(r_ for r_ in s2.regions.values() if r_["use"] == "lawn")
    lm = SW.shape_poly(lawn["shape"])
    slots = sorted(({"slot": s_["id"], "x": s_["x"], "z": s_["z"], "west_edge_distance_m": M7.lawn_edge_distance(s2, s_["x"], s_["z"], "西"), "near_tree": bool(s_.get("near_tree")), "ew": s_["attrs"]["ew"], "ns": s_["attrs"]["ns"],
                     "inside_lawn_bbox": min(p_[0] for p_ in lm) <= s_["x"] <= max(p_[0] for p_ in lm) and min(p_[1] for p_ in lm) <= s_["z"] <= max(p_[1] for p_ in lm), "occupied_at_P002": s_["id"] in occ}
                    for s_ in e["spec"]["slots"]), key=lambda x: x["west_edge_distance_m"])
    out = {"version": "pw-v7-move-v1", "prereg_sha256": prereg_sha(), "timepoints": pts, "dedup_pair_check": dd, "id_aware_condition_T1": ida,
           "slots_by_distance_to_west_lawn_edge_at_P002": slots[:12],
           "scene_note": "この場面（境南の近似）には通路の領域がない。『通り道』は、芝生の周りを一周できる空きとして数えた（幅と帯の幅は研究者の設定）。園路の生成はしていない。"
                         "芝生が大きい形（large）の時は、北側のトイレ（施設の領域）が芝生の縁から 0.3 m にあり、基準案の時点で、帯 4 m の中を幅 1 m で一周することはできない（ベンチの位置に依らない）。"
                         "このため、基準案より通れる面を減らさないという相対的な条件を補足として加えた（事前の条件にはない）",
           "researcher_settings": {"margin_m": M7.MARGIN_M, "near_max_m": M7.NEAR_MAX_M, "passage_widths_m": list(PASS_W), "band_m": 4.0}, "wall_sec": round(time.time() - t0, 1)}
    jdump(RUN7 / "move" / "move_summary.json", out)
    for p_ in pts:
        print(p_["timepoint"], p_["target_object_id"], json.dumps(p_.get("counts_among_existing_candidates"), ensure_ascii=False))
        for k_, v in (p_.get("selection") or {}).items():
            print("  ", k_, v["chosen"]["ops_text"], v["chosen"]["features"], "moves_target", v["chosen"]["moves_target"], "diag", v["chosen"]["diagnostics"] and {kk: v["chosen"]["diagnostics"][kk] for kk in ("closer_to_lawn_edge", "lawn_edge_distance_after_m", "rest_kept", "south_kept")},
                  "| best closer", (v["best_ranked_candidate_closer_to_lawn_edge"] or {}).get("rank"), (v["best_ranked_candidate_closer_to_lawn_edge"] or {}).get("ops_text"),
                  "| best all(rel)", {w: ((x or {}).get("rank"), (x or {}).get("ops_text"), (x or {}).get("total_gap_to_chosen")) for w, x in v["best_ranked_candidate_meeting_all_with_relative_passage"].items()})
        print("   singles:", [(x["slot"], x["lawn_edge_distance_after_m"], x["closer_to_lawn_edge"], x["rest_kept"], x["south_kept"], x["target_available_after"], x["passage_walk_cells_in_band"]["1.0"]) for x in p_["single_edit_moves"][:8]])
    print(json.dumps({k_: v for k_, v in dd.items() if k_ not in ("pair", "reference_candidate_P003_01275")}, ensure_ascii=False))
    print(json.dumps(ida, ensure_ascii=False))


# ==================================================================================== O-pw39: 複数の比較証拠から重み・本人単独の順位・共有案までの統制診断（人工の証拠。送信なし）
D39_SCENES = {"D1": ("LS_normal", 340, "0ac9662d5ea1cd3e", "L字型・通常形"), "D2": ("LS_partial", 376, "14e7beadf32abf26", "L字型・部分形あり")}
D39_SPEAKER, D39_OTHER = "PB", "PA"


def d39_sets(items):
    import itertools
    pairs = list(itertools.combinations(sorted(items), 2))
    out = [()]
    for n in (1, 2, 3):
        for chosen in itertools.combinations(pairs, n):
            for dirs in itertools.product((0, 1), repeat=n):
                out.append(tuple((a, b) if d == 0 else (b, a) for (a, b), d in zip(chosen, dirs)))
    return out


def d39_order_info(items, comps):
    import itertools
    orders = [list(perm) for perm in itertools.permutations(sorted(items)) if all(perm.index(a) < perm.index(b) for a, b in comps)]
    pref, over = {a for a, _ in comps}, {b for _, b in comps}
    top = sorted(pref - over)
    shape = "none" if not comps else "cyclic" if not orders else {1: "single", 2: "chain" if len(orders) == 1 else ("fork_top" if len(top) == 1 else "fork_bottom"), 3: "full_order"}[len(comps)]
    return {"n_comparisons": len(comps), "consistent_orders": orders, "n_consistent_orders": len(orders), "shape": shape, "focus": top[0] if len(top) == 1 else None,
            "focus_rule": "比較で優先された側のうち、どの比較でも劣後していない項目が一つだけの時、その項目（比較に現れない項目は重点にしない）"}


def d39_art_event(person, i, a, b, base):
    return {"kind": "importance_comparison", "span": f"（人工の証拠）{a} を {b} より重視", "person": person, "utterance_id": f"{person}-art{i}", "base_proposal_id": base, "rule": "artificial",
            "extractor": "pw-v7-diag39-artificial", "valid": {"scope": "persistent", "from_proposal": base}, "target": {"items": [a, b]}, "comparison": {"preferred": a, "over": b},
            "comparison_form": "explicit", "change_marker": False}


D39_THIRD_WISH = {"kind": "wish", "span": "（人工の希望）座席がほしい（敷地全体）", "person": "PB", "utterance_id": "PB-art-w1", "base_proposal_id": "P001", "rule": "artificial", "extractor": "pw-v7-diag39-artificial",
                  "valid": {"scope": "persistent", "from_proposal": "P001"}, "target": {"item": "seats", "scope": None, "objects": "ベンチの席（座席数。台数ではない）"}, "direction": "+", "change_marker": False,
                  "evaluability": {"category": 1, "reason": "既存の指標 seats（敷地全体）"}}


def d39_scene(skey, third_wish=True):
    import itertools
    import spatial_step2_pw_v3 as V3
    import spatial_step2_pw_v4 as V4
    from plaza_backend.consensus_w.weights import posterior
    from plaza_backend.consensus_w3 import records3 as R3
    from plaza_backend.consensus_w5 import pipeline5 as P5
    ckey, n_exp, hash_exp, label = D39_SCENES[skey]
    envs = V3.env_table()
    spec, utts, p1, settings, _ = V4.cond_inputs(ckey, "U0_none", envs)
    cache = {}
    rec = P5.run_support5(R4.build_support_input4(spec, utts, p1, (), settings), cand_cache=cache)
    r1 = rec["rounds"][1]
    cands = next(v[0] for v in cache.values() if len(v[0]) == r1["candidates"]["n"])
    set_ok = len(cands) == n_exp and CA.candidate_set_hash(cands) == hash_exp
    cx = P5.build_context(spec, settings, p1)
    ev = cx["ev"]
    persons = settings["persons"]
    log = EventLog5.from_json(rec["event_log"])
    tie = {"tie_rule": settings["tie_rule"]}
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    by = {c["cand_id"]: c for c in cands}

    def fresh():
        st = RecordStore6(persons, settings.get("store"))
        for row in log.rows:
            st.apply_event(row)
        if third_wish:      # L字型の環境には「中央」の範囲がなく、台本の「中央にも座席がほしいです」は保留になる。3 項目にするため、同じ項目（座席）の敷地全体の希望を人工の証拠として足す
            st.apply(copy.deepcopy(D39_THIRD_WISH))
        return st
    st0 = fresh()
    pm0 = {p: st0.person_model(p, "A", "P001") for p in persons}
    items = sorted(pm0[D39_SPEAKER]["weights"])
    ref = [{"person": p, "item": it, "scope_key": sb["scope_key"], "scope": sb["scope"]} for p in persons for it, subs in sorted(pm0[p]["subs"].items()) for sb in subs]

    def phys(cand):
        rows = []
        for w in ref:
            vb, vc = ev.value(base_cand, w["item"], w["scope"]), ev.value(cand, w["item"], w["scope"])
            rows.append({"person": w["person"], "item": w["item"], "scope_key": w["scope_key"], "base": vb, "chosen": vc, "delta": None if vb is None or vc is None else round(vc - vb, 6)})
        return rows

    def run(pms):
        r = S5.score5(ev, cands, pms, [], base_cand, tie)
        alone = {}
        for p in persons:
            ra = S5.score5(ev, cands, {p: pms[p]}, [], base_cand, tie)
            alone[p] = {"chosen": ra["chosen"], "physical_key": by[ra["chosen"]]["physical_key"], "n_ties": ra["n_ties"], "rank_of_shared_choice": ra["rank"][r["chosen"]], "shared_rank_of_alone_choice": r["rank"][ra["chosen"]],
                        "features": {f: by[ra["chosen"]]["features"][f] for f in FEATS}}
        rows = r["rows"]
        nxt = next((x for x in rows[1:] if x["cand_id"] not in r["ties"]), None)
        top = rows[0]
        return {"chosen": r["chosen"], "physical_key": by[r["chosen"]]["physical_key"], "ops_text": P6.P3.ops_text(by[r["chosen"]]["ops"]), "n_edits": by[r["chosen"]]["n_edits"], "features": {f: by[r["chosen"]]["features"][f] for f in FEATS},
                "F": top["F"], "M": top["M"], "total": top["total"], "n_ties": r["n_ties"], "U": {p: v["U"] for p, v in top["per_person"].items()}, "s": {p: v["s"] for p, v in top["per_person"].items()},
                "runner_up": None if nxt is None else {"cand_id": nxt["cand_id"], "total": nxt["total"], "gap": round(nxt["total"] - top["total"], 9), "U": {p: v["U"] for p, v in nxt["per_person"].items()},
                                                       "physical_key": by[nxt["cand_id"]]["physical_key"]},
                "alone": alone, "physical": phys(by[r["chosen"]])}

    def levels(focus, ph):
        if focus is None:
            return {"applicable": False}
        own_f = [x for x in ph if x["person"] == D39_SPEAKER and x["item"] == focus]
        own_o = [x for x in ph if x["person"] == D39_SPEAKER and x["item"] != focus]
        oth = [x for x in ph if x["person"] != D39_SPEAKER]
        l1 = all(x["delta"] is not None and x["delta"] > 1e-9 for x in own_f)
        l2 = l1 and all(x["delta"] is not None and x["delta"] >= -1e-9 for x in oth)
        l3 = l2 and all(x["delta"] is not None and x["delta"] >= -1e-9 for x in own_o)
        return {"applicable": True, "L1": l1, "L2": l2, "L3": l3, "focus_delta": [x["delta"] for x in own_f], "own_other_worsened": [x["item"] for x in own_o if x["delta"] is not None and x["delta"] < -1e-9],
                "others_worsened": [f"{x['person']}:{x['item']}" for x in oth if x["delta"] is not None and x["delta"] < -1e-9]}
    # ---- 候補の間のトレードオフ（本人の項目ごとの満たされ方のベクトル。重みに依らない）
    r0 = S5.score5(ev, cands, pm0, [], base_cand, tie)
    tradeoff = {}
    for p in persons:
        vec = {x["cand_id"]: tuple(x["per_person"][p]["s"][it] for it in sorted(pm0[p]["weights"])) for x in r0["rows"]}
        uniq = sorted(set(vec.values()))
        front = [v for v in uniq if not any(all(o[i] >= v[i] for i in range(len(v))) and any(o[i] > v[i] for i in range(len(v))) for o in uniq)]
        tradeoff[p] = {"items": sorted(pm0[p]["weights"]), "n_candidates": len(vec), "n_distinct_satisfaction_vectors": len(uniq), "n_pareto_optimal_vectors": len(front), "pareto_front": [list(v) for v in front][:12],
                       "range_by_item": {it: [min(v[i] for v in uniq), max(v[i] for v in uniq)] for i, it in enumerate(sorted(pm0[p]["weights"]))},
                       "single_vector_dominates_all": len(front) == 1}
    rows = []
    for comps in d39_sets(items):
        info = d39_order_info(items, comps)
        st = fresh()
        for i, (a, b) in enumerate(comps):
            st.apply(d39_art_event(D39_SPEAKER, i + 1, a, b, "P001"))
        comp_list = [{"ev_id": f"c{i}", "preferred": a, "over": b} for i, (a, b) in enumerate(comps)]
        post = posterior(items, comp_list, st.settings)
        top_h = max(range(len(post["H"])), key=lambda i: post["post"][i])
        modes = {}
        for m in MODES:
            pms = {p: st.person_model(p, m, "P001") for p in persons}
            modes[m] = dict(run(pms), weights={p: pms[p]["weights"] for p in persons})
            modes[m]["levels"] = levels(info["focus"], modes[m]["physical"])
        # 投入順の全ての並び（重みと選択が順序に依らないこと）
        order_ok, max_diff = True, 0.0
        if len(comps) >= 2:
            for perm in itertools.permutations(comps):
                st2 = fresh()
                for i, (a, b) in enumerate(perm):
                    st2.apply(d39_art_event(D39_SPEAKER, i + 1, a, b, "P001"))
                for m in ("B", "E"):
                    w2 = st2.person_model(D39_SPEAKER, m, "P001")["weights"]
                    max_diff = max(max_diff, max(abs(w2[k_] - modes[m]["weights"][D39_SPEAKER][k_]) for k_ in w2))
                    r2 = S5.score5(ev, cands, {p: st2.person_model(p, m, "P001") for p in persons}, [], base_cand, tie)
                    order_ok = order_ok and r2["chosen"] == modes[m]["chosen"]
        rows.append({"scene": skey, "comparisons": [f"{a}>{b}" for a, b in comps], **info,
                     "B_posterior": {"n_hypotheses": len(post["H"]), "prior_each": post["prior"][0] if post["prior"] else None, "max_posterior": round(post["post"][top_h], 6), "argmax_hypothesis": post["H"][top_h],
                                     "expected": post["expected"], "n_hypotheses_consistent_with_all_comparisons": sum(1 for h in post["H"] if all(h[a] > h[b] for a, b in comps))},
                     "E_rank": {"weights": R3.rank_weights(items, comp_list), "n_consistent_orders": info["n_consistent_orders"]},
                     "modes": modes, "order_invariance": {"checked": len(comps) >= 2, "choices_equal_for_all_orders": order_ok, "max_weight_diff": max_diff},
                     "A_vs_B_shared_differs": modes["A"]["physical_key"] != modes["B"]["physical_key"], "A_vs_E_shared_differs": modes["A"]["physical_key"] != modes["E"]["physical_key"],
                     "B_vs_E_shared_differs": modes["B"]["physical_key"] != modes["E"]["physical_key"],
                     "A_vs_B_alone_differs": modes["A"]["alone"][D39_SPEAKER]["physical_key"] != modes["B"]["alone"][D39_SPEAKER]["physical_key"],
                     "B_vs_E_alone_differs": modes["B"]["alone"][D39_SPEAKER]["physical_key"] != modes["E"]["alone"][D39_SPEAKER]["physical_key"]})
    # ---- 重み仮説の格子の上の選択の地図（本人の重みを 1 つの仮説に固定した時の、本人単独と共有の第一候補）
    from plaza_backend.consensus_w.weights import grid_hypotheses
    simplex = {}
    for person in persons:
        its = sorted(pm0[person]["weights"])
        cells = []
        for h in grid_hypotheses(its, 0.1):
            pms = {p: st0.person_model(p, "A", "P001") for p in persons}
            pms[person] = dict(pms[person], weights=dict(h))
            r = run(pms)
            cells.append({"w": h, "shared": r["chosen"], "shared_key": r["physical_key"], "shared_features": r["features"], "alone": r["alone"][person]["chosen"], "alone_key": r["alone"][person]["physical_key"], "gap": (r["runner_up"] or {}).get("gap")})
        sh, al = {}, {}
        for c in cells:
            sh[c["shared"]] = sh.get(c["shared"], 0) + 1
            al[c["alone"]] = al.get(c["alone"], 0) + 1
        simplex[person] = {"items": its, "n_hypotheses": len(cells), "shared_choice_counts": sh, "alone_choice_counts": al, "n_distinct_shared": len(sh), "n_distinct_alone": len(al), "cells": cells,
                           "layouts": {cid: {"ops_text": P6.P3.ops_text(by[cid]["ops"]), "features": {f: by[cid]["features"][f] for f in FEATS}} for cid in sorted(set(sh) | set(al))}}
    # ---- 二次: PA にも比較 1 件がある場合（D1 だけ。集計だけ）
    secondary = None
    if skey == "D1":
        pa_items = sorted(pm0[D39_OTHER]["weights"])
        secondary = {}
        for a, b in ((pa_items[0], pa_items[1]), (pa_items[1], pa_items[0])):
            cnt = {"n": 0, "A_vs_B": 0, "A_vs_E": 0, "B_vs_E": 0, "layouts_B": set()}
            for comps in d39_sets(items):
                st = fresh()
                st.apply(d39_art_event(D39_OTHER, 0, a, b, "P001"))
                for i, (x, y) in enumerate(comps):
                    st.apply(d39_art_event(D39_SPEAKER, i + 1, x, y, "P001"))
                ch = {}
                for m in MODES:
                    r = S5.score5(ev, cands, {p: st.person_model(p, m, "P001") for p in persons}, [], base_cand, tie)
                    ch[m] = by[r["chosen"]]["physical_key"]
                cnt["n"] += 1
                cnt["A_vs_B"] += ch["A"] != ch["B"]
                cnt["A_vs_E"] += ch["A"] != ch["E"]
                cnt["B_vs_E"] += ch["B"] != ch["E"]
                cnt["layouts_B"].add(ch["B"])
            secondary[f"{D39_OTHER}:{a}>{b}"] = dict(cnt, layouts_B=len(cnt["layouts_B"]))
    return {"scene": skey, "label": label, "condition": ckey, "third_wish_artificial": bool(third_wish), "candidate_set": {"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "matches_existing": set_ok}, "base": "P001",
            "base_features": {f: base_cand["features"][f] for f in FEATS}, "persons": persons, "speaker": D39_SPEAKER, "speaker_items": items, "norm": settings["norm"],
            "reference_wishes": [{k_: w[k_] for k_ in ("person", "item", "scope_key")} for w in ref], "public_utterances": [(u["person"], u["text"]) for u in utts], "tradeoff": tradeoff, "rows": rows, "simplex": simplex, "secondary": secondary}


def cmd_diag39(a):
    for tag, third in (("as_preregistered_2items", False), ("main_3items", True)):
        _diag39_run(tag, third)


def _diag39_run(tag, third):
    t0 = time.time()
    scenes = {k: d39_scene(k, third) for k in D39_SCENES}
    jdump(RUN7 / "diag39" / f"diag39_rows_{tag}.json", scenes)
    n_items = len(next(iter(scenes.values()))["speaker_items"])
    summ = {"version": "pw-v7-diag39-v1", "prereg_sha256": prereg_sha(), "variant": tag,
            "status": "人工の比較証拠（継続的な明示の項目間比較）を記録に適用した機構確認。自然な発話から抽出できたことの証拠ではない。既存の候補集合を使う探索的分析",
            "deviation_from_prereg": None if not third else "事前の条件は PB の 3 項目目を seats@中央（既存の台本の PB-c1）とした。L字型の環境には『中央』の範囲がなく、この希望は保留になり、PB の評価できる項目は 2 つのままだった"
                                                            "（as_preregistered_2items として保存）。3 項目の設計を成り立たせるため、同じ項目（座席）の敷地全体の希望を人工の証拠として足した。"
                                                            "足す前に見たのは 2 項目の結果だけで、3 項目の他の案は試していない",
            "design": {"speaker": D39_SPEAKER, "n_speaker_items": n_items, "evidence_sets": len(next(iter(scenes.values()))["rows"]), "modes": list(MODES)}, "scenes": {}}
    for k, sc in scenes.items():
        rows = sc["rows"]

        def tally(sub):
            foc = [r for r in sub if r["focus"]]
            return {"n_sets": len(sub), "A_vs_B_shared_differs": sum(r["A_vs_B_shared_differs"] for r in sub), "A_vs_E_shared_differs": sum(r["A_vs_E_shared_differs"] for r in sub),
                    "B_vs_E_shared_differs": sum(r["B_vs_E_shared_differs"] for r in sub), "A_vs_B_alone_differs": sum(r["A_vs_B_alone_differs"] for r in sub), "B_vs_E_alone_differs": sum(r["B_vs_E_alone_differs"] for r in sub),
                    "sets_with_focus": len(foc), "levels": {m: {L: sum(1 for r in foc if r["modes"][m]["levels"][L]) for L in ("L1", "L2", "L3")} for m in MODES}}
        distinct = {m: sorted({r["modes"][m]["chosen"] for r in rows}) for m in MODES}
        changed = [{"comparisons": r["comparisons"], "shape": r["shape"], "focus": r["focus"], "weights_B": r["modes"]["B"]["weights"][D39_SPEAKER], "weights_E": r["modes"]["E"]["weights"][D39_SPEAKER],
                    "A": {"chosen": r["modes"]["A"]["chosen"], "ops_text": r["modes"]["A"]["ops_text"]}, "B": {"chosen": r["modes"]["B"]["chosen"], "ops_text": r["modes"]["B"]["ops_text"]},
                    "E": {"chosen": r["modes"]["E"]["chosen"], "ops_text": r["modes"]["E"]["ops_text"]},
                    "physical_B_minus_A": [{"person": x["person"], "item": x["item"], "scope_key": x["scope_key"], "A": y["chosen"], "B": x["chosen"], "diff": None if x["chosen"] is None or y["chosen"] is None else round(x["chosen"] - y["chosen"], 6)}
                                           for x, y in zip(r["modes"]["B"]["physical"], r["modes"]["A"]["physical"])],
                    "levels_A": r["modes"]["A"]["levels"], "levels_B": r["modes"]["B"]["levels"], "alone_B": r["modes"]["B"]["alone"][D39_SPEAKER]["chosen"], "alone_A": r["modes"]["A"]["alone"][D39_SPEAKER]["chosen"],
                    "B_rank_of_shared_in_alone": r["modes"]["B"]["alone"][D39_SPEAKER]["rank_of_shared_choice"]} for r in rows if r["A_vs_B_shared_differs"] or r["A_vs_E_shared_differs"] or r["B_vs_E_shared_differs"]]
        summ["scenes"][k] = {"label": sc["label"], "candidate_set": sc["candidate_set"], "speaker_items": sc["speaker_items"], "reference_wishes": sc["reference_wishes"], "base_features": sc["base_features"],
                             "all": tally(rows), "by_n_comparisons": {str(n): tally([r for r in rows if r["n_comparisons"] == n]) for n in (0, 1, 2, 3)}, "by_shape": {sh: tally([r for r in rows if r["shape"] == sh]) for sh in sorted({r["shape"] for r in rows})},
                             "distinct_shared_choices_by_mode": distinct, "sets_where_choice_differs_between_modes": changed,
                             "weights_examples": {"/".join(r["comparisons"]) or "none": {"B": r["modes"]["B"]["weights"][D39_SPEAKER], "E": r["modes"]["E"]["weights"][D39_SPEAKER], "shape": r["shape"],
                                                                                         "B_max_posterior": r["B_posterior"]["max_posterior"], "E_n_orders": r["E_rank"]["n_consistent_orders"]} for r in rows},
                             "order_invariance": {"sets_checked": sum(1 for r in rows if r["order_invariance"]["checked"]), "all_choices_equal": all(r["order_invariance"]["choices_equal_for_all_orders"] for r in rows),
                                                  "max_weight_diff": max(r["order_invariance"]["max_weight_diff"] for r in rows)},
                             "tradeoff": sc["tradeoff"],
                             "weight_range_reached": {m: {it: [round(min(r["modes"][m]["weights"][D39_SPEAKER][it] for r in rows), 4), round(max(r["modes"][m]["weights"][D39_SPEAKER][it] for r in rows), 4)] for it in sc["speaker_items"]} for m in MODES},
                             "simplex": {p: {kk: v[kk] for kk in ("items", "n_hypotheses", "shared_choice_counts", "alone_choice_counts", "n_distinct_shared", "n_distinct_alone", "layouts")} |
                                            {"hypotheses_with_minority_shared_choice": [c["w"] for c in v["cells"] if v["shared_choice_counts"][c["shared"]] < max(v["shared_choice_counts"].values())],
                                             "hypotheses_by_alone_choice": {cid: [c["w"] for c in v["cells"] if c["alone"] == cid][:12] for cid in v["alone_choice_counts"]}} for p, v in sc["simplex"].items()},
                             "secondary_other_person_has_one_comparison": sc["secondary"]}
    summ["wall_sec"] = round(time.time() - t0, 1)
    jdump(RUN7 / "diag39" / f"diag39_summary_{tag}.json", summ)
    print("=====", tag)
    for k, v in summ["scenes"].items():
        print(k, v["candidate_set"], v["speaker_items"], json.dumps(v["all"], ensure_ascii=False))
        print("  by_n", json.dumps({n: {kk: t[kk] for kk in ("n_sets", "A_vs_B_shared_differs", "A_vs_E_shared_differs", "B_vs_E_shared_differs", "A_vs_B_alone_differs")} for n, t in v["by_n_comparisons"].items()}, ensure_ascii=False))
        print("  distinct", v["distinct_shared_choices_by_mode"], "order", v["order_invariance"])
        print("  simplex", {p: (x["n_hypotheses"], x["shared_choice_counts"], x["alone_choice_counts"]) for p, x in v["simplex"].items()})
        print("  secondary", v["secondary_other_person_has_one_comparison"])


# ==================================================================================== 自然な言い方から取得・保持・適用できたものの整理（記述的な集計。規則による分類で、人手の確認はない）
import re as _re

SPEC_RULES = {  # 第一の軸: 空間的な希望の具体性（span の語による。複数に当たれば両方に数える）
    "numeric_target": None,                                                       # 数値と対象の指定（数量の欄、または 数＋単位）
    "object_relation": _re.compile(r"近く|そば|沿い|縁|周り|まわり|脇|隣|前に|向かい"),
    "region_pattern": _re.compile(r"東西|それぞれ|両側|両方|[東西南北]側|中央|全体|分け|集ま|偏|ずつ|一周|ぐるっと"),
    "use_purpose": _re.compile(r"休|集ま|おしゃべり|話し|イベント|催し|散歩|歩け|歩く|眺め|遊|座れ|座って|使い方|利用|立ち寄|腰を下ろ"),
    "abstract_value": _re.compile(r"主役|にぎわ|憩い|緑豊か|雰囲気|開放|落ち着|ゆったり|広々|いいですね|いいと思"),
}
SPEC_LABEL = {"numeric_target": "数値と対象の指定", "object_relation": "定性的な物体間の関係", "region_pattern": "領域と複数物体の配置パターン", "use_purpose": "用途と実現したい目的", "abstract_value": "抽象的な価値や印象"}
EVID_GROUP = {"wish": "通常の希望と単独の強調", "emphasis": "通常の希望と単独の強調", "revise_request": "不満・訂正・再要求", "hold": "不満・訂正・再要求", "restore_request": "不満・訂正・再要求",
              "importance_comparison": "項目間の比較（明示・間接）", "situational_priority": "今回限りの優先", "op_request": "今回の操作の依頼", "conditional_concession": "条件付き譲歩",
              "sufficiency": "十分性・許容・取り下げ・受容", "tolerance": "十分性・許容・取り下げ・受容", "withdrawal": "十分性・許容・取り下げ・受容", "not_required": "十分性・許容・取り下げ・受容",
              "acceptance": "十分性・許容・取り下げ・受容", "conditional_acceptance": "十分性・許容・取り下げ・受容", "unsupported": "評価項目にない内容（未対応）", "unclear": "対象不明"}
RX_NUM = _re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(席|台|人|m²|㎡|m2)")
RX_COND_AFTER = _re.compile(r"^\s*(?:以上|ずつ|を確保|は確保|を設け|に(?:して)?ほしい|にして|にしたい|確保したい|残し|保ち|保つ)")
RX_COND_BEFORE = _re.compile(r"(?:少なくとも|最低(?:でも)?|合計|もう)\s*$")
RX_OBJ_AFTER = _re.compile(r"^\s*(?:だけを|を(?:移|動)|のベンチ)")


def _nf(t):
    import unicodedata
    return unicodedata.normalize("NFKC", t or "")


def number_roles(text):
    """発話の中の『数＋単位』を、本人の数値条件／物体の特定／現況値の説明 に分ける（直前・直後の語の固定の規則）。"""
    t = _nf(text)
    out = []
    for m in RX_NUM.finditer(t):
        after, before = t[m.end():m.end() + 10], t[max(0, m.start() - 8):m.start()]
        role = "object_identifier" if (m.group(2) == "台" and RX_OBJ_AFTER.search(after)) else "own_condition" if (RX_COND_AFTER.search(after) or RX_COND_BEFORE.search(before)) else "current_value_description"
        out.append({"number": m.group(1), "unit": m.group(2), "role": role})
    return out


def spec_classes(ev_item):
    span = _nf(ev_item.get("span"))
    cls = []
    if ev_item.get("quantity") or RX_NUM.search(span):
        cls.append("numeric_target")
    sc = ev_item.get("scope") or {}
    if (SPEC_RULES["object_relation"].search(span) or sc.get("type") == "relation" or ev_item.get("item") == "rest_seats"):
        cls.append("object_relation")
    if SPEC_RULES["region_pattern"].search(span) or sc.get("type") in ("label", "multi", "undefined_place", "site"):
        cls.append("region_pattern")
    if SPEC_RULES["use_purpose"].search(span):
        cls.append("use_purpose")
    if SPEC_RULES["abstract_value"].search(span):
        cls.append("abstract_value")
    return cls or ["none_of_these"]


def cmd_taxonomy(a):
    from plaza_backend.consensus_w7 import interpret7 as I7
    from plaza_backend.consensus_w7 import reactions7 as RX7
    e = R.env()
    items, utt_rows, seen = [], [], set()
    for did in DIDS:
        st = dialogue(did)["state"]
        old = EventLog5.from_json(st["event_log"])
        for u in st["utterances"]:
            j = int(u["round"][5:])
            key = (did[1], u["utterance_id"]) if j == 0 else (did, u["utterance_id"])
            if key in seen:
                continue
            seen.add(key)
            unit = f"r{did[1]}-open" if j == 0 else did
            roles = number_roles(u["text"])
            utt_rows.append({"unit": unit, "utterance_id": u["utterance_id"], "person": u["person"], "shared_opening": j == 0, "has_digit": bool(_re.search(r"[0-9０-９]", u["text"])), "number_roles": roles,
                             "has_own_condition": any(r_["role"] == "own_condition" for r_ in roles), "has_current_value": any(r_["role"] == "current_value_description" for r_ in roles),
                             "has_object_identifier": any(r_["role"] == "object_identifier" for r_ in roles)})
            out = raw_output(did, u["utterance_id"])
            if out is None:
                continue
            cx = context_at(did, j)
            v6 = I7.validate7(out, u["text"], cx["vocab"], RULES["C0"])
            v7 = I7.validate7(out, u["text"], cx["vocab"], RULES_ALL)
            rej6 = {x["index"] for x in v6["rejected"]}
            rej7 = {x["index"] for x in v7["rejected"]}
            evs = [r_["event"] for r_ in old.events_for(u["utterance_id"])]
            prior = "".join(x["text"] for x in st["utterances"] if x["person"] == u["person"] and int(x["round"][5:]) < j)
            for i, raw in enumerate(out["evidence"]):
                mine = [x for x in evs if x.get("iprime_evidence_id") == f"ev{i + 1}"]
                kinds = [x["kind"] for x in mine]
                if i in rej6:
                    outcome = "rejected_by_validation"
                elif any(x["kind"] == "wish" and (x.get("evaluability") or {}).get("category") in (1, 2) and x.get("direction") == "+" for x in mine) or any(x["kind"] in ("op_goal", "restore_request") and x.get("usable") for x in mine) \
                        or any(x["kind"] in ("sufficiency", "importance_comparison", "situational_priority", "withdrawal", "not_required") for x in mine):
                    outcome = "applied_to_records_used_in_selection"
                elif any(x["kind"] in ("acceptance", "plan_reaction") for x in mine):
                    outcome = "reaction_recorded"
                else:
                    outcome = "held_recorded_only"
                items.append({"unit": unit, "utterance_id": u["utterance_id"], "person": u["person"], "index": i, "type": raw.get("type"), "group": EVID_GROUP.get(raw.get("type"), "その他"), "span": raw.get("span"),
                              "item": raw.get("item"), "scope_type": (raw.get("scope") or {}).get("type"), "has_quantity": bool(raw.get("quantity")), "span_has_number": bool(RX_NUM.search(_nf(raw.get("span")))),
                              "specificity": spec_classes(raw), "event_kinds_v6": kinds, "outcome_v6": outcome, "rejected_v6": i in rej6, "rejected_v7": i in rej7,
                              "restated_content": bool(prior) and RX7.coverage(raw.get("span"), prior)["covered"], "comparison": raw.get("comparison"), "persistence": raw.get("persistence")})
    jdump(RUN7 / "taxonomy" / "r2_evidence_items.json", items)

    def table(rows, key):
        t = {}
        for r_ in rows:
            for k_ in (r_[key] if isinstance(r_[key], list) else [r_[key]]):
                d = t.setdefault(k_, {"n": 0, "applied_to_records_used_in_selection": 0, "held_recorded_only": 0, "reaction_recorded": 0, "rejected_by_validation": 0, "rejected_v7": 0, "without_number": 0})
                d["n"] += 1
                d[r_["outcome_v6"]] += 1
                d["rejected_v7"] += int(r_["rejected_v7"])
                d["without_number"] += int(not r_["span_has_number"])
        return t
    wishlike = [r_ for r_ in items if r_["type"] in ("wish", "op_request", "unsupported", "emphasis")]
    no_num = [r_ for r_ in wishlike if not r_["span_has_number"]]
    cross = {}
    for r_ in items:
        for sp in r_["specificity"]:
            cross.setdefault(r_["group"], {}).setdefault(sp, 0)
            cross[r_["group"]][sp] += 1
    # ---- v5 の評価例（開発担当が作った対照集合）: 数字のない発話の範囲
    import spatial_step2_pw_v5 as V5
    import spatial_step2_pw_v5_cases as CS
    sc5 = V5.load(V5.D_RUNS / "pw-i3-20261215a" / "evaluator_only" / "score_by_call.json")
    cases = {c["key"]: c for c in CS.all_cases()}
    v5rows = []
    for k_, r_ in sc5.items():
        c = cases[r_["case"]]
        v5rows.append({"case": r_["case"], "set": r_["set"], "rep": r_["rep"], "has_digit": bool(_re.search(r"[0-9０-９]", c["text"])), "gold_types": sorted({g["type"] for g in c["gold"]}),
                       "exact": bool((r_.get("evidence_score") or {}).get("exact")), "state_ok": r_.get("state_ok")})
    main5 = [r_ for r_ in v5rows if r_["rep"] == 1]
    v5sum = {"n_calls": len(v5rows), "n_cases_main_rep": len(main5), "without_digit": {"n": sum(1 for r_ in main5 if not r_["has_digit"]), "evidence_exact": sum(1 for r_ in main5 if not r_["has_digit"] and r_["exact"]),
                                                                                         "state_ok": sum(1 for r_ in main5 if not r_["has_digit"] and r_["state_ok"])},
             "with_digit": {"n": sum(1 for r_ in main5 if r_["has_digit"]), "evidence_exact": sum(1 for r_ in main5 if r_["has_digit"] and r_["exact"]), "state_ok": sum(1 for r_ in main5 if r_["has_digit"] and r_["state_ok"])},
             "gold_types_in_cases_without_digit": {}, "note": "v5 の保存結果（主評価反復）から数え直した。exact は v5 の採点（期待値か別解と一致）。開発担当が作った対照集合で、自然な対話ではない"}
    for r_ in main5:
        if not r_["has_digit"]:
            for t_ in r_["gold_types"]:
                v5sum["gold_types_in_cases_without_digit"][t_] = v5sum["gold_types_in_cases_without_digit"].get(t_, 0) + 1
    # ---- R2 の「優先の根拠」6 件（12/16 の再照合が挙げたもの）を、発話の内容から分ける
    basis6 = []
    spec6 = [("r1-open", "G3-open", "不要・許容", "イベント空間に芝生を必須としない表明。芝生と他の項目のどちらを重視するかは述べていない"),
             ("r2-open", "G3-open", "不要・許容", "同上（『芝生にこだわらず』）"), ("r3-open", "G3-open", "不要・許容", "同上（『そこは芝生でなくてもかまいません』）"),
             ("r2B", "G4-k05", "操作間の選択", "『席を増やすより、そのベンチを…移してほしい』。増席（操作）と個別のベンチの移動（操作）の選択で、評価項目どうしの比較ではない"),
             ("r2B", "G4-k06", "操作間の選択", "『南側に席を追加するより、…移してほしい』。同上"), ("r2B", "G4-k09", "操作間の選択（間接）", "『ベンチは増やさず、…1台だけを…移してほしい』。増やさないことと移動の依頼")]
    for unit, uid, cat, why in spec6:
        its = [x for x in items if x["unit"] == unit and x["utterance_id"] == uid]
        did = unit if not unit.endswith("-open") else f"r{unit[1]}A"
        text = next(u["text"] for u in dialogue(did)["state"]["utterances"] if u["utterance_id"] == uid)
        basis6.append({"unit": unit, "utterance_id": uid, "text": text, "content_class": cat, "why": why, "evaluable_item_comparison": False, "persistence": "未確定（今後も続くかは述べていない）" if uid != "G3-open" else "継続的な不要の表明として記録",
                       "iprime_evidence": [{"type": x["type"], "item": x["item"], "span": x["span"], "outcome_v6": x["outcome_v6"], "rejected_v7": x["rejected_v7"]} for x in its
                                           if x["type"] in ("not_required", "importance_comparison", "situational_priority") or (x["type"] == "op_request" and uid != "G3-open")],
                       "extraction_or_application_failure": any(x["rejected_v6"] and x["type"] == "op_request" for x in its)})
    # ---- 例文 4 件: 規則抽出器の読みと、人工の証拠を v7 に通した結果（仕様の確認。抽出性能ではない）
    cx = context_at("r1A", 3)
    from plaza_backend.consensus_w7.records7 import RecordStore7
    ex_specs = [
        ("芝生を削ってまで席を増やさなくてよい", [{"type": "importance_comparison", "span": "芝生を削ってまで席を増やさなくてよい", "comparison": {"preferred": "lawn_area", "over": "seats", "form": "indirect"}, "persistence": "unknown"}],
         {"known": ["芝生を減らして席を増やす交換は望まない（この交換では芝生が優先）"], "unknown": ["今後も続く優先か今回だけか", "席そのものが不要かどうか（不要とは述べていない）", "芝生を減らさない増席は歓迎か", "許せる減少の量"]}),
        ("席が少ないことより芝生が狭い方が嫌", [{"type": "importance_comparison", "span": "席が少ないことより芝生が狭い方が嫌", "comparison": {"preferred": "lawn_area", "over": "seats", "form": "explicit"}, "persistence": "persistent"}],
         {"known": ["二つの不満の比較（芝生の狭さの方が大きい）。項目間の明示的な比較として使える"], "unknown": ["差の大きさ", "どの水準なら十分か", "対象の範囲（どこの芝生・席か）"]}),
        ("増やすのではなく移してほしい", [{"type": "op_request", "span": "増やすのではなく移してほしい", "item": None, "object_text": None, "direction": None, "persistence": "this_turn", "understanding": "partial", "unresolved": ["object", "destination"]}],
         {"known": ["今回の操作の選択（追加ではなく移動）"], "unknown": ["どの物体を、どこへ移すか", "席数を増やしたくないのか（維持の希望か）", "評価項目の重要度（操作の選択で、項目間の比較ではない）"]}),
        ("さっきも言ったが芝生を広げてほしい", [{"type": "op_request", "span": "芝生を広げてほしい", "item": "lawn_area", "direction": "+", "persistence": "this_turn"}],
         {"known": ["芝生を広げる依頼（向き＋）", "再要求であること（前の発話と同じ内容）"], "unknown": ["他の項目より重要か（回数では上げない）", "どこまで広げれば足りるか", "前の案で満たされなかった理由"]}),
    ]
    examples = []
    for text, evd, reading in ex_specs:
        rule_evs = cx["X"].extract(text, "G4", "EX", "P003")
        res = I7.interpret7({"evidence": evd}, {"utterance_id": "EX", "person": "G4", "text": text, "base_proposal_id": "P003"}, cx["X"], cx["vocab"], cx["order"], source_label="artificial", rules=RULES_ALL, scene_spec=e["spec"])
        st0 = RecordStore7(PERSONS, e["settings"].get("store"))
        for it, sc in (("lawn_area", None), ("seats", None)):
            st0.apply({"kind": "wish", "span": "(前提の希望)", "person": "G4", "utterance_id": "pre", "base_proposal_id": "P000", "rule": "artificial", "extractor": "artificial", "valid": {"scope": "persistent"},
                       "target": {"item": it, "scope": sc}, "direction": "+", "evaluability": {"category": 1}})
        w_before = st0.person_model("G4", "B", "P003")["weights"]
        cls = [st0.apply(dict(x, person="G4", utterance_id="EX", base_proposal_id="P003"))["class"] for x in res["events"]]
        examples.append({"text": text, "rule_extractor": [{"kind": x["kind"], "item": (x.get("target") or {}).get("item"), "comparison": x.get("comparison"), "direction": x.get("direction")} for x in rule_evs],
                         "artificial_evidence": evd, "validation_rejected": [x["errors"] for x in res["validation"]["rejected"]],
                         "v7_events": [{"kind": x["kind"], "comparison": x.get("comparison"), "persistence_unresolved": x.get("persistence_unresolved"), "item": (x.get("target") or {}).get("item"), "direction": x.get("direction"),
                                        "goal_type": x.get("goal_type"), "usable": x.get("usable"), "needs_clarification": x.get("needs_clarification")} for x in res["events"]],
                         "record_classes": cls, "weights_B_before": w_before, "weights_B_this_turn": st0.person_model("G4", "B", "P003")["weights"], "weights_B_next_turn": st0.person_model("G4", "B", "P004")["weights"],
                         "reading": reading, "note": "前提: この人物に芝生と座席の希望（敷地全体）がある。人工の証拠で、実LLMの抽出性能ではない"})
    n_utt = len(utt_rows)
    out = {"version": "pw-v7-taxonomy-v1", "prereg_sha256": prereg_sha(), "status": "規則による記述的な集計（人手の確認なし）。R2 は 2 ペルソナの LLM の発話で、人の発話ではない",
           "r2_units": {"utterances": n_utt, "shared_opening": sum(1 for r_ in utt_rows if r_["shared_opening"]), "reactions": sum(1 for r_ in utt_rows if not r_["shared_opening"]),
                        "with_raw_output": len({(r_["unit"], r_["utterance_id"]) for r_ in items}), "evidence_items": len(items)},
           "r2_numbers_in_utterances": {"with_any_digit": sum(1 for r_ in utt_rows if r_["has_digit"]), "with_own_numeric_condition": sum(1 for r_ in utt_rows if r_["has_own_condition"]),
                                        "with_current_value_description": sum(1 for r_ in utt_rows if r_["has_current_value"]), "with_object_identifier_number": sum(1 for r_ in utt_rows if r_["has_object_identifier"]),
                                        "only_current_value_description": sum(1 for r_ in utt_rows if r_["has_current_value"] and not r_["has_own_condition"] and not r_["has_object_identifier"]),
                                        "number_mentions_by_role": {role: sum(1 for r_ in utt_rows for x in r_["number_roles"] if x["role"] == role) for role in ("own_condition", "current_value_description", "object_identifier")},
                                        "object_number_labels（ベンチ3 など）": sum(1 for r_ in items if _re.search(r"(?:ベンチ|bench)\s*#?\s*\d", _nf(r_["span"])))},
           "r2_by_evidence_group": table(items, "group"), "r2_by_iprime_type": table(items, "type"), "r2_by_specificity": {SPEC_LABEL.get(k_, "どれにも当たらない"): v for k_, v in table(items, "specificity").items()},
           "r2_group_by_specificity": {g: {SPEC_LABEL.get(k_, "どれにも当たらない"): v for k_, v in d.items()} for g, d in cross.items()},
           "r2_wishes_without_numbers": {"wish_like_evidence": len(wishlike), "without_number": len(no_num), "by_outcome_v6": {o: sum(1 for r_ in no_num if r_["outcome_v6"] == o) for o in sorted({r_["outcome_v6"] for r_ in no_num})},
                                         "by_type": {t_: sum(1 for r_ in no_num if r_["type"] == t_) for t_ in sorted({r_["type"] for r_ in no_num})},
                                         "examples_held": [{"unit": r_["unit"], "utterance_id": r_["utterance_id"], "type": r_["type"], "span": r_["span"]} for r_ in no_num if r_["outcome_v6"] == "held_recorded_only"][:12]},
           "r2_restated_requests": {"op_request_or_wish_evidence": sum(1 for r_ in items if r_["type"] in ("op_request", "wish")), "content_fully_covered_by_own_prior_utterances": sum(1 for r_ in items if r_["type"] in ("op_request", "wish") and r_["restated_content"]),
                                    "weight_effect": "再要求・反復の回数で継続的な重みは変えていない（v0 からの規則。R2 では比較の記録が 0 件で、重みは全巡で等重み）"},
           "r2_comparisons_extracted": sum(1 for r_ in items if r_["type"] in ("importance_comparison", "situational_priority", "conditional_concession")),
           "r2_priority_basis_6": basis6, "v5_cases": v5sum, "example_sentences": examples}
    jdump(RUN7 / "taxonomy" / "taxonomy_summary.json", out)
    jdump(RUN7 / "taxonomy" / "r2_utterance_numbers.json", utt_rows)
    print(json.dumps({k_: out[k_] for k_ in ("r2_units", "r2_numbers_in_utterances", "r2_by_evidence_group", "r2_by_specificity", "r2_wishes_without_numbers", "r2_restated_requests", "r2_comparisons_extracted", "v5_cases")}, ensure_ascii=False, indent=1)[:6000])
    for b in basis6:
        print(b["unit"], b["utterance_id"], b["content_class"], [(x["type"], x["outcome_v6"]) for x in b["iprime_evidence"]], b["extraction_or_application_failure"])
    for x in examples:
        print(x["text"], "| rules:", [(y["kind"], y["item"]) for y in x["rule_extractor"]], "| v7:", [(y["kind"], y.get("goal_type"), y.get("usable")) for y in x["v7_events"]], x["record_classes"], x["weights_B_before"], x["weights_B_this_turn"], x["weights_B_next_turn"], x["validation_rejected"])


# ==================================================================================== 次の実験案のための無送信の下調べ（事前の検証条件にない追加。探索的）
def cmd_screen(a):
    """R2 の場面で、ある人物の重みを重み仮説の格子の 1 点に固定した時に、共有の第一候補が何通りに分かれるか（他者は等重み）。
    記録は v7 の単位の規則（C1）で初発から再構築したもの。重みが共有案に届きうる時点かどうかを、実LLM対話の前に見るための下調べ。"""
    from plaza_backend.consensus_w.weights import grid_hypotheses
    from plaza_backend.consensus_w7 import select7 as S7
    e = R.env()
    out = {"version": "pw-v7-screen-v1", "prereg_sha256": prereg_sha(), "status": "事前の検証条件にない追加（次の実験案のための下調べ。探索的）。人工的に重みを固定した計算で、発話から得た重みではない", "rows": []}
    for did, k in (("r1B", 0), ("r1B", 1), ("r1B", 2), ("r1B", 3), ("r2B", 2), ("r2B", 5)):
        rr = dialogue(did)["rounds"][f"round{k}"]
        cands = get_set(did, k)
        cx = context_at(did, k)
        store, _, _, _ = build_state(did, k, RULES["C1"], "rebuild")
        base_cand = next(c for c in cands if c["n_edits"] == 0)
        og = store.op_goals_active(rr["base"])
        by = {c["cand_id"]: c for c in cands}
        for person in PERSONS:
            pm0 = {p: store.person_model(p, "A", rr["base"]) for p in PERSONS}
            items = sorted(pm0[person]["weights"])
            if len(items) < 2:
                out["rows"].append({"dialogue": did, "round": f"round{k}", "base": rr["base"], "person": person, "items": items, "n_hypotheses": 0, "note": "評価できる項目が 1 つ以下（重みが動かない）"})
                continue
            dist = {}
            for h in grid_hypotheses(items, 0.1):
                pms = dict(pm0)
                pms[person] = dict(pm0[person], weights=dict(h))
                r = S7.score7(cx["ev"], cands, pms, og, base_cand, {"tie_rule": e["settings"]["tie_rule"]}, use_levels=False, use_moves=False)
                key = by[r["chosen"]]["physical_key"]
                d = dist.setdefault(key, {"n": 0, "ops_text": P6.P3.ops_text(by[r["chosen"]]["ops"]), "features": {f: by[r["chosen"]]["features"][f] for f in FEATS}, "weights_examples": []})
                d["n"] += 1
                if len(d["weights_examples"]) < 3:
                    d["weights_examples"].append(h)
            out["rows"].append({"dialogue": did, "round": f"round{k}", "base": rr["base"], "n_candidates": len(cands), "person": person, "items": items, "n_hypotheses": sum(d["n"] for d in dist.values()),
                                "n_distinct_shared_choices": len(dist), "largest_share": max(d["n"] for d in dist.values()), "choices": sorted(dist.values(), key=lambda d: -d["n"])})
    jdump(RUN7 / "diag39" / "screen_r2_scene.json", out)
    for r in out["rows"]:
        print(r["dialogue"], r["round"], r["person"], r["items"], r.get("n_hypotheses"), r.get("n_distinct_shared_choices"), r.get("largest_share"), [(c["n"], c["ops_text"]) for c in r.get("choices", [])][:4])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--procs", type=int, default=8)
    ap.add_argument("--reuse", action="store_true")
    ap.add_argument("--fast-only", dest="fast_only", action="store_true")
    a = ap.parse_args()
    fn = globals().get(f"cmd_{a.cmd}")
    if fn is None:
        raise SystemExit(f"unknown command {a.cmd}")
    fn(a)


if __name__ == "__main__":
    main()
