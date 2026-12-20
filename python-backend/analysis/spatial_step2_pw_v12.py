"""pw-dev-v12: 統合版に向けた無送信の開発診断（新規の研究 API は使わない。送信 0 回）。

作業単位（中断・再開できる。状態は runs/<run>/progress.json、条件ごとの出力は確定ごとに保存）:
  w1_recheck … W1: v11 の限定再照合（CS0 の通路 4 列と基準案、交換関係の判定の分離と P005 の 150 件、S-net の表）
  w3_perm    … W3: 編集権限の定義を生成器と検証に当てる。v11 の候補集合の検証、名指しの対象、固定範囲・尺度の不変
  w4_comp    … W4: 芝生の形の変更＋対象の移動＋増設の再生成と、個別・同時の達成、選択
  progress   … 作業単位の状態を表示する
W2・W5〜W10・U10・manifest は spatial_step2_pw_v12_checks.py、FH は spatial_step2_pw_v12_fh.py、図は spatial_step2_pw_v12_report.py。
条件は protocol/prereg_v12.json（計算の前に保存）。出力は doc/research/spatial_consensus/step2_v2/pref_weights/v12/runs/<run_id>/。v11 以前の保存先には書かない。
出力の再利用は、版の鍵（実装・依存・分析コード・条件書）・候補集合ハッシュ・評価定義のハッシュが全て一致する時だけ（集合ハッシュだけでは再利用しない）。
"""
import argparse
import copy
import datetime
import hashlib
import json
import os
import pickle
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw_v11 as V11  # noqa: E402  （v11 の関数を読むだけ。v11 の出力先には書かない）

sys.argv = _ARGV
V10, V9, V8, V7, R = V11.V10, V11.V9, V11.V8, V11.V7, V11.R
OUT12 = V7.PW.OUT / "v12"
RUN_ID = "pw-v12-20261220a"
RUN12 = OUT12 / "runs" / RUN_ID
RUN11 = V11.RUN11
PERSONS, MODES = V7.PERSONS, V7.MODES
jdump, load = V7.jdump, V7.load
CANDS12 = Path(os.environ.get("PW_V12_CANDS", str(V7.SCRATCH / "cands12")))
PROGRESS = RUN12 / "progress.json"

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w9 import move9 as MV9  # noqa: E402
from plaza_backend.consensus_w10 import move10 as MV10  # noqa: E402
from plaza_backend.consensus_w10 import select10 as S10  # noqa: E402
from plaza_backend.consensus_w11 import env11 as E11  # noqa: E402
from plaza_backend.consensus_w11 import paths11 as PA11  # noqa: E402

ops_text = V10.ops_text


def file_sha(p):
    return V11.file_sha(p)


def _dir_sha(d, pattern="*.py"):
    h = hashlib.sha256()
    for f in sorted(Path(d).glob(pattern)):
        h.update(f.name.encode() + b"\0" + f.read_bytes())
    return h.hexdigest()[:16]


def version_key(analysis_files=()):
    """出力の再利用の判定に使う版の鍵。実装（consensus_w12）、依存（consensus_w11・w10）、分析コード、条件書。"""
    pk = HERE.parent / "plaza_backend"
    return {"impl12": _dir_sha(pk / "consensus_w12"), "dep11": _dir_sha(pk / "consensus_w11"), "dep10": _dir_sha(pk / "consensus_w10"),
            "analysis": {Path(f).name: file_sha(f)[:16] for f in analysis_files}, "prereg": prereg_sha()[:16]}


def prereg_sha():
    return (OUT12 / "protocol" / "prereg_v12.sha256").read_text(encoding="utf-8").split()[0]


def eval_def_sha(obj):
    return B.fingerprint(obj)[:16]


def progress_update(unit, status, **info):
    RUN12.mkdir(parents=True, exist_ok=True)
    d = load(PROGRESS) if PROGRESS.exists() else {"run_id": RUN_ID, "prereg_sha256": prereg_sha(), "units": {},
                                                 "note": "status は running・done・failed・held。done でも、版の鍵が今と違えば再利用しない。stage は 実装済み・動作確認済み・比較済み・未実施 の区別"}
    u = d["units"].setdefault(unit, {"history": []})
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    u.update(status=status, updated_at=now, **info)
    u["history"].append({"at": now, "status": status})
    jdump(PROGRESS, d)


class Unit:
    def __init__(self, name, command, inputs=None, analysis_files=(__file__,), stage=None):
        self.name, self.command, self.inputs, self.files, self.stage = name, command, inputs or {}, analysis_files, stage

    def __enter__(self):
        self.t0 = time.time()
        self.outputs, self.remaining, self.note = [], [], None
        progress_update(self.name, "running", resume_command=self.command, inputs=self.inputs, version_key=version_key(self.files), stage=self.stage)
        return self

    def __exit__(self, et, ev, tb):
        sec = round(time.time() - self.t0, 1)
        if et is None:
            progress_update(self.name, "done", outputs=sorted(set(self.outputs)), elapsed_sec=sec, remaining=self.remaining, summary_note=self.note, version_key=version_key(self.files), stage=self.stage)
        else:
            progress_update(self.name, "failed", outputs=sorted(set(self.outputs)), elapsed_sec=sec, error="".join(traceback.format_exception_only(et, ev)).strip()[:600],
                            remaining=["失敗した所から resume_command を実行し直す"])
        return False


def out_path(*parts):
    p = RUN12.joinpath(*parts)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def head(unit, kind, files=(__file__,), **extra):
    return dict({"run_id": RUN_ID, "unit": unit, "kind": kind, "api_calls": 0, "prereg_sha256": prereg_sha(), "version_key": version_key(files)}, **extra)


def reusable(p, files=(__file__,), set_hash=None, eval_def=None):
    """保存した出力が、今の版の鍵・候補集合・評価定義で作られたものか。どれか一つでも違えば再利用しない。"""
    if not p.exists():
        return False
    try:
        d = load(p)
    except Exception:
        return False
    if d.get("version_key") != version_key(files):
        return False
    if set_hash is not None and d.get("set_hash") != set_hash:
        return False
    if eval_def is not None and d.get("eval_def_sha") != eval_def_sha(eval_def):
        return False
    return True


def cache(name, build):
    """候補集合などの作業用の保存（作り直せる）。実装の版ごとに別の名前。"""
    p = CANDS12 / f"{name}_{version_key()['impl12']}.pkl"
    if p.exists():
        with open(p, "rb") as f:
            return pickle.load(f)
    v = build()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(f".{os.getpid()}.tmp")
    with open(tmp, "wb") as f:
        pickle.dump(v, f, protocol=5)
    tmp.replace(p)
    return v


# ==================================================================================== W1: v11 の限定再照合
FLAG_COLS9 = ("moved", "closer", "relation", "added_in_south", "south_delta", "seats", "seats12", "cluster_south", "cluster6")
FLAG_COLS4 = ("loop_clear", "n_connected", "connect_status", "loop_status")


def p002_scored(rules, upto=3, did="r2B", rnd=2):
    """v11 と同じ経路で P002（round2）を採点し、行・候補・基準案・評価器・文脈を返す（v11 の出力先には書かない）。"""
    keep = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        keep[mode] = (r, cands, base_cand, ev, ctx)
        return None
    rec = V11.run11(did, rules, upto=upto, event_source="reinterpret", select_rounds={rnd}, row_hook=hook)
    return rec, keep


def w1a_flags():
    t0 = time.time()
    saved = load(RUN11 / "p002" / "flags_cs0.json")
    rec, keep = p002_scored(V11.INT_C)
    rr = next(x for x in rec["rounds"] if x["round"] == "round2")
    r, cands, base_cand, ev, ctx = keep["B"]
    cx = V11.context("r2B", 2)
    wish = next(w for w in MV10.wishes_from_store(ctx["store"], "P002") if w.get("usable"))
    flags, base_path = V11.cand_flags(cx, ev, cands, base_cand, wish, with_path=True)
    ids_saved, ids_now = list(saved["flags"]), [c["cand_id"] for c in cands]
    mism = {c: [] for c in FLAG_COLS9 + FLAG_COLS4}
    for cid in ids_now:
        a, b = saved["flags"].get(cid), flags[cid]
        for c in FLAG_COLS9 + FLAG_COLS4:
            if a is None or a.get(c) != b.get(c):
                mism[c].append(cid)
    cnt = lambda fl, fn: sum(1 for x in fl.values() if fn(x))  # noqa: E731
    derived = {}
    for name, src in (("saved", saved["flags"]), ("recomputed", flags)):
        derived[name] = {"moved_and_loop": cnt(src, lambda x: x["moved"] and x["loop_clear"]), "closer_and_loop": cnt(src, lambda x: x["closer"] and x["loop_clear"]),
                         "relation_and_loop": cnt(src, lambda x: x["relation"] and x["loop_clear"]), "loop_clear": cnt(src, lambda x: x["loop_clear"]),
                         "connect_status": {s: cnt(src, lambda x, s=s: x["connect_status"] == s) for s in sorted({x["connect_status"] for x in src.values()})},
                         "loop_status": {s: cnt(src, lambda x, s=s: x["loop_status"] == s) for s in sorted({x["loop_status"] for x in src.values()})}}
    out = head("W1", "recheck", set_hash=rr["candidates"]["set_hash"],
               target={"file": "v11/runs/pw-v11-20261219a/p002/flags_cs0.json", "impl_sha_saved": saved.get("impl_sha"), "v11_final_core": "616969952ec97f00",
                       "v11_core_now": V11.impl_sha()},
               candidate_set={"n": len(cands), "set_hash": rr["candidates"]["set_hash"], "same_as_saved": rr["candidates"]["set_hash"] == saved.get("set_hash")},
               ids_same_and_order_same=ids_saved == ids_now, base_path={"saved": saved.get("base_path"), "recomputed": base_path, "same": saved.get("base_path") == base_path},
               mismatches={c: {"n": len(v), "examples": v[:10]} for c, v in mism.items()}, all_13_columns_equal=not any(mism.values()), derived=derived,
               derived_same=derived["saved"] == derived["recomputed"], sec=round(time.time() - t0, 1),
               note="v11 の最終コアと最終の分析関数（cand_flags）で、同じ候補集合の判定を計算し直した。v11 の run・manifest は変えていない")
    p = out_path("recheck", "w1a_flags_cs0_recheck.json")
    jdump(p, out)
    jdump(out_path("recheck", "w1a_flags_cs0_recomputed.json"), head("W1", "recheck", set_hash=rr["candidates"]["set_hash"], base_path=base_path, flags=flags))
    return out


def opposite_pairs(x, y, eps=1e-9):
    """候補の対 (i,j) で x が上がり y が下がるものの数（x・y は満足度の列）。O(n log n) ではなく小さな集合を前提に O(n^2) で数える。"""
    import numpy as np
    x, y = np.asarray(x, float), np.asarray(y, float)
    n = 0
    ex = None
    for i in range(len(x)):
        dx, dy = x[i] - x, y[i] - y
        m = (dx > eps) & (dy < -eps)
        k = int(m.sum())
        if k and ex is None:
            ex = (i, int(np.flatnonzero(m)[0]))
        n += k
    return n, ex


def tradeoff2(S_items, items, idx, ids):
    """二つの判定を別々に返す: 逆方向の対の有無（と数・例）と、同時最大の候補の有無。"""
    import itertools
    import numpy as np
    out = []
    S = S_items[idx]
    for a, b in itertools.combinations(range(S.shape[1]), 2):
        x, y = S[:, a], S[:, b]
        n_opp, ex = opposite_pairs(x, y)
        jm = np.flatnonzero((x >= x.max() - 1e-12) & (y >= y.max() - 1e-12))
        out.append({"items": [items[a], items[b]], "n_candidates": int(len(idx)), "n_distinct": [int(len(np.unique(x))), int(len(np.unique(y)))],
                    "opposite_pairs": n_opp, "opposite_exists": n_opp > 0, "opposite_example": None if ex is None else {"higher_first": ids[idx[ex[0]]], "higher_second": ids[idx[ex[1]]],
                                                                                                               "values": [[round(float(x[ex[0]]), 6), round(float(y[ex[0]]), 6)], [round(float(x[ex[1]]), 6), round(float(y[ex[1]]), 6)]]},
                    "joint_max_exists": bool(len(jm)), "joint_max_candidates": [ids[idx[i]] for i in jm[:10]], "n_joint_max": int(len(jm)),
                    "v11_tradeoff_flag_would_be": bool(len(jm) == 0 and x.std() > 1e-12 and y.std() > 1e-12)})
    return out


def _rescore(r, cands, persons, named):
    import spatial_step2_pw_v11_checks as CK11
    return CK11.Rescore(r, cands, persons, named)


def w1b_tradeoff():
    import numpy as np
    t0 = time.time()
    keep = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        if mode == "B":
            keep[ctx["round"]] = (r, cands, base_cand, ev, ctx)
        return None
    V11.run11("r2B", V11.INT_C, upto=6, event_source="reinterpret", select_rounds={2, 5}, row_hook=hook)
    out = head("W1", "recheck", definitions=load(OUT12 / "protocol" / "prereg_v12.json")["W1_v11_recheck"]["b_tradeoff"], cases={})
    for rn in ("round2", "round5"):
        r, cands, base_cand, ev, ctx = keep[rn]
        by = {c["cand_id"]: c for c in cands}
        rs = _rescore(r, cands, PERSONS, True)
        geom_ok = ~rs.geom
        tier = np.flatnonzero(geom_ok & (rs.unmet == rs.unmet[geom_ok].min()))
        cx = V11.context("r2B", int(r["rows"][0]["cand_id"][1:4]) - 1)
        south = V10.scope_of(cx, "南")
        rows = []
        for i in tier:
            x = r["rows"][i]
            c = by[x["cand_id"]]
            cl = MV10.cluster_id_safe(cx["scene"], ev, c, south, 3.5)
            rows.append({"cand_id": x["cand_id"], "rank": x["rank"], "ops_text": ops_text(c), "n_edits": x["n_edits"], "lawn_area": c["features"]["lawn_area"], "seats": c["features"]["seats"],
                         "seats_south": ev.value(c, "seats", south), "cluster_south": cl["max_seats"], "event_area": c["features"]["event_area"], "rest_seats": c["features"]["rest_seats"],
                         "s": {p: x["per_person"][p]["s"] for p in PERSONS}, "U": {p: x["per_person"][p]["U"] for p in PERSONS},
                         "suff_used": {p: x["per_person"][p].get("suff_used") for p in PERSONS if x["per_person"][p].get("suff_used")},
                         "unmet_each": x["unmet_each"], "unmet_dedup": x["unmet_dedup"], "F": x["F"], "M": x["M"], "total": x["total"]})
        trade = {p: tradeoff2(rs.S[p], rs.items[p], tier, rs.ids) for p in PERSONS if len(rs.items[p]) > 1}
        trade_all = {p: tradeoff2(rs.S[p], rs.items[p], np.flatnonzero(geom_ok), rs.ids) for p in PERSONS if len(rs.items[p]) > 1}
        checks = {}
        for cid in ("P006_04359", "P006_06818", "P006_00090") if rn == "round5" else ("P003_00731", "P003_02967", "P003_02141"):
            if cid not in r["by_id"]:
                checks[cid] = {"in_candidate_set": False}
                continue
            x = r["by_id"][cid]
            c = by[cid]
            checks[cid] = {"in_candidate_set": True, "in_min_unmet_tier": bool(rs.unmet[rs.ids.index(cid)] == rs.unmet[geom_ok].min()), "rank": x["rank"], "unmet_dedup": x["unmet_dedup"],
                           "unmet_each": x["unmet_each"], "lawn_area": c["features"]["lawn_area"], "seats": c["features"]["seats"], "s": {p: x["per_person"][p]["s"] for p in PERSONS},
                           "U": {p: x["per_person"][p]["U"] for p in PERSONS}, "total": x["total"], "ops_text": ops_text(c),
                           "unmet_conditions": [{k: cc.get(k) for k in ("source", "record_kind", "person", "item", "scope_key", "value")} for cc in x["conditions"] if cc.get("met") is False]}
        out["cases"][rn] = {"base": base_cand["cand_id"], "n_candidates": len(cands), "min_unmet": int(rs.unmet[geom_ok].min()), "n_min_unmet_tier": int(len(tier)), "tradeoff_in_tier": trade,
                            "tradeoff_all_geom_ok": trade_all, "check_ids": checks, "tier_rows_file": f"recheck/w1b_tier_{rn}.json"}
        jdump(out_path("recheck", f"w1b_tier_{rn}.json"), head("W1", "recheck", round=rn, set_hash=CA.candidate_set_hash(cands), n=len(rows), rows=sorted(rows, key=lambda q: q["rank"])))
    # L 字型の 2 項目条件
    out["cases"]["L_shape"] = w1b_lshape()
    out["sec"] = round(time.time() - t0, 1)
    jdump(out_path("recheck", "w1b_tradeoff.json"), out)
    return out


def w1b_lshape():
    import numpy as np
    import spatial_step2_pw_v3 as V3
    import spatial_step2_pw_v4 as V4
    from plaza_backend.consensus_w4 import roles as R4
    from plaza_backend.consensus_w5 import pipeline5 as P5
    from plaza_backend.consensus_w5.eventlog5 import EventLog5
    from plaza_backend.consensus_w11.records11 import RecordStore11
    saved = load(V7.RUN7 / "diag39" / "diag39_rows_as_preregistered_2items.json")
    res = {}
    for skey, (ckey, n_exp, hash_exp, label) in V7.D39_SCENES.items():
        spec, utts, p1, settings, _ = V4.cond_inputs(ckey, "U0_none", V3.env_table())
        cache_ = {}
        rec = P5.run_support5(R4.build_support_input4(spec, utts, p1, (), settings), cand_cache=cache_)
        r1 = rec["rounds"][1]
        cands = next(v[0] for v in cache_.values() if len(v[0]) == r1["candidates"]["n"])
        cx = P5.build_context(spec, settings, p1)
        persons = settings["persons"]
        log = EventLog5.from_json(rec["event_log"])
        base_cand = next(c for c in cands if c["n_edits"] == 0)
        for row in saved[skey]["rows"]:
            st = RecordStore11(persons, settings.get("store"))
            for r_ in log.rows:
                st.apply_event(copy.deepcopy(r_))
            for i, c in enumerate(row["comparisons"]):
                a_, b_ = c.split(">")
                st.apply(V7.d39_art_event(V7.D39_SPEAKER, i + 1, a_, b_, "P001"))
            pms = {p: st.person_model(p, "B", "P001") for p in persons}
            r = S10.score10(cx["ev"], cands, pms, [], base_cand, {"tie_rule": settings["tie_rule"]}, levels=st.levels_active(), rules={}, base_id="P001")
            rs = _rescore(r, cands, persons, False)
            geom_ok = ~rs.geom
            tier = np.flatnonzero(geom_ok & (rs.unmet == rs.unmet[geom_ok].min()))
            name = "/".join(row["comparisons"]) or "none"
            res[f"{skey}:{name}"] = {"label": label, "n": len(cands), "n_tier": int(len(tier)), "tradeoff": {p: tradeoff2(rs.S[p], rs.items[p], tier, rs.ids) for p in persons if len(rs.items[p]) > 1}}
    return res


def w1c_snet():
    t = {}
    for cs, base in (("existing", RUN11 / "p002"), ("A", RUN11 / "expand"), ("B", RUN11 / "expand")):
        for seat in ("gather", "linear"):
            f = base / (f"p002_S-net_{seat}.json" if cs == "existing" else f"expand_{cs}_S-net_{seat}.json")
            d = load(f)
            s = d["summary"]
            ck = s["checks"]
            joint = s.get("n_joint") if cs != "existing" else load(RUN11 / "p002" / "flags_cs0.json")["counts"]["relation_cluster6_seats12"]
            t[f"{cs}/{seat}"] = {"chosen": s["chosen"], "ops_text": s["ops_text"], "unmet": s["unmet"], "U_G3": s["U"]["G3"], "U_G4": s["U"]["G4"], "relation": ck["relation"], "cluster_south": ck["cluster_south"],
                                 "south_delta": ck["south_delta"], "seats": ck["seats"], "n_joint_relation_cluster6_seats12_in_set": joint, "chosen_is_joint": bool(ck["relation"] and ck["cluster6"] and ck["seats12"]), "file": str(f.relative_to(OUT12.parent))}
    expected = {"existing/gather": 1.0, "A/gather": 1.0, "B/gather": 1.0, "existing/linear": 0.5, "A/linear": 0.4, "B/linear": 0.4}
    return head("W1", "recheck", table=t, matches_corrected_text={k: abs(t[k]["U_G3"] - v) < 1e-9 for k, v in expected.items()},
                note="保存出力の読み出しだけ（計算し直していない）。両立候補の有無（集合の中の件数）、選択案、評価方法を分けて記録する。線形とまとまりの効用は異なる満足度関数なので直接比べない")


def cmd_w1_recheck(a):
    with Unit("W1_v11_recheck", "python analysis/spatial_step2_pw_v12.py w1_recheck", {"v11_run": "pw-v11-20261219a", "set": "a0994e5864b09735"}, stage="比較済み（再照合）") as u:
        ra = w1a_flags()
        rb = w1b_tradeoff()
        rc = w1c_snet()
        jdump(out_path("recheck", "w1c_snet.json"), rc)
        summ = head("W1", "recheck", a={k: ra[k] for k in ("candidate_set", "ids_same_and_order_same", "all_13_columns_equal", "derived_same", "base_path")} | {"mismatch_counts": {c: v["n"] for c, v in ra["mismatches"].items()}, "derived": ra["derived"]},
                    b={rn: {"n_min_unmet_tier": v.get("n_min_unmet_tier"), "tradeoff_in_tier": v.get("tradeoff_in_tier"), "check_ids": v.get("check_ids")} for rn, v in rb["cases"].items() if rn != "L_shape"}
                    | {"L_shape": {k: {p: [(t["items"], t["opposite_exists"], t["joint_max_exists"]) for t in v["tradeoff"][p]] for p in v["tradeoff"]} for k, v in rb["cases"]["L_shape"].items()}},
                    c=rc["matches_corrected_text"])
        p = out_path("recheck", "w1_summary.json")
        jdump(p, summ)
        u.outputs = [f"runs/{RUN_ID}/recheck/" + n for n in ("w1_summary.json", "w1a_flags_cs0_recheck.json", "w1a_flags_cs0_recomputed.json", "w1b_tradeoff.json", "w1b_tier_round2.json", "w1b_tier_round5.json", "w1c_snet.json")]
    print("A", json.dumps(summ["a"], ensure_ascii=False)[:1500])
    for rn, v in rb["cases"].items():
        if rn == "L_shape":
            continue
        print(rn, v["n_min_unmet_tier"], json.dumps(v["tradeoff_in_tier"], ensure_ascii=False)[:900])
        print("   ids", json.dumps({k: {kk: vv for kk, vv in x.items() if kk in ("in_candidate_set", "in_min_unmet_tier", "rank", "unmet_dedup", "lawn_area", "seats", "s", "U")} for k, x in v["check_ids"].items()}, ensure_ascii=False)[:1500])
    print("L", json.dumps(summ["b"]["L_shape"], ensure_ascii=False)[:800])
    print("C", json.dumps(rc["matches_corrected_text"]), json.dumps({k: (v["chosen"], v["U_G3"], v["chosen_is_joint"], v["n_joint_relation_cluster6_seats12_in_set"]) for k, v in rc["table"].items()}, ensure_ascii=False))


# ==================================================================================== W3: 編集権限を生成器と検証に当てる
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w12 import objects12 as O12  # noqa: E402
from plaza_backend.consensus_w12 import permissions12 as PM  # noqa: E402
from plaza_backend.consensus_w12 import pipeline12 as P12  # noqa: E402

NAMED = ["bench#3"]


def store_at_p002():
    """P002 の基準案の時点の記録（INT-C の規則で再構築）。名指しの対象を記録から決めるのに使う。"""
    keep = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        keep["ctx"] = ctx
        return None
    V11.run11("r2B", V11.INT_C, upto=3, event_source="reinterpret", select_rounds={2}, row_hook=hook, modes=["B"])
    return keep["ctx"]["store"]


def check_set(scene, base_state, cands, prof, named):
    st0 = SW.State.from_json(base_state) if isinstance(base_state, dict) else base_state
    bad = {}
    for c in cands:
        r = PM.check(scene, st0, c["ops"], prof, named)
        if not r["ok"]:
            for x in r["reasons"]:
                bad[x.split(":")[0]] = bad.get(x.split(":")[0], 0) + 1
    return {"n": len(cands), "n_ok": len(cands) - sum(1 for c in cands if not PM.check(scene, st0, c["ops"], prof, named)["ok"]), "rejected_reasons": bad}


def composite_set(cxL, base_state, named):
    """芝生の形の変更 1＋名指しの対象の移動 1＋増設 1（v11 §7.1 と同じ新規 46 形・既存の置き場）を permissions12 で作り直す。"""
    spec_l, meta = V11.spec_L()
    names = set(meta.get("skipped_same_as_existing_or_duplicate") and []) or set()
    gen_names = {v for v in next(r for r in spec_l["initial"]["regions"] if r["id"] == "R_lawn_c")["variants"] if v.startswith("g")}
    st = E11.carry_over(base_state, spec_l)

    def build():
        return PM.enumerate12(cxL["scene"], st, "P2+T3vma", "P003_C", "P002", named, typed_only=["T3_variant_move_add"],
                              op_filter=lambda o: o["op"] != "set_region_variant" or o["variant"] in gen_names)
    return cache(f"composite_{'-'.join(named)}", build), sorted(gen_names)


def cmd_w3_perm(a):
    with Unit("W3_permissions", "python analysis/spatial_step2_pw_v12.py w3_perm", {"dialogue": "r2B", "base": "P002"}, stage="実装済み・動作確認済み") as u:
        t0 = time.time()
        store = store_at_p002()
        named = PM.targets_from_records(store, "P002")
        cx0 = V11.context("r2B", 2)
        st0 = SW.State.from_json(cx0["props"]["P002"]["state"])
        cs0, _ = V10.named_set("r2B", "P002", "P003", st0, cx0, named)
        sets = {"CS0": (cx0["scene"], st0, cs0, "P2")}
        csA = V11.cs_candidates("A", "r2B", 2, cx0, st0, named)[0]
        sets["A"] = (cx0["scene"], st0, csA, "P2+T3mva")
        specB, _, _ = V11.spec_B()
        cxB = V11.context("r2B", 2, specB, "CSB")
        sets["B"] = (cxB["scene"], st0, V11.cs_candidates("B", "r2B", 2, cxB, st0, named)[0], "P2")
        specL, _ = V11.spec_L()
        cxL = V11.context("r2B", 2, specL, "CSL")
        stL = E11.carry_over(st0, specL)
        sets["L"] = (cxL["scene"], stL, V11.cs_candidates("L", "r2B", 2, cxL, st0, named)[0], "P2")
        (comp, gstat), gen_names = composite_set(cxL, st0, named)
        sets["composite"] = (cxL["scene"], stL, comp, "P2+T3vma")
        checks = {k: dict(check_set(sc, st, cs, prof, named), profile=prof) for k, (sc, st, cs, prof) in sets.items()}
        # 同じ候補を、型を限らない P2 で検証すると、3 編集は拒否される
        checks["A_under_P2"] = dict(check_set(cx0["scene"], st0, csA, "P2", named), profile="P2")
        # 作り直しの一致（CS0 を permissions12 で列挙し、名指しの鍵の集合を比べる）
        re0, m0 = PM.enumerate12(cx0["scene"], st0, "P2", "P003_R", "P002", named)
        same0 = {c["identity_key"] for c in re0} == {c["identity_key"] for c in cs0}
        # 権限外の組合せ（人工）
        e12, emeta = O12.build_e12(R.env()["spec"])
        from plaza_backend.consensus_w7 import fast7 as F7
        sc12 = F7.FastEnvScene(e12)
        s12 = sc12.initial_state()
        bslot = next(x for x in e12["slots"] if x.get("for_type", "bench") == "bench")
        tslot = next(x for x in e12["slots"] if x.get("for_type") == "tree")
        add = lambda sl, t="bench": {"op": "add_object", "type": t, "slot": sl["id"], "x": sl["x"], "z": sl["z"], "yaw_deg": sl.get("yaw_deg", 0.0)}  # noqa: E731
        bs = [x for x in e12["slots"] if x.get("for_type", "bench") == "bench"][:3]
        tree0 = next(o for o in s12.objects.values() if o["type"] == "tree")
        neg = {"three_bench_adds_untyped": (s12, [add(bs[0]), add(bs[1]), add(bs[2])], "E12"), "remove_existing_tree": (s12, [{"op": "remove_object", "id": tree0["id"]}], "E12"),
               "move_existing_tree": (s12, [{"op": "move_object", "id": tree0["id"], "slot": tslot["id"], "x": tslot["x"], "z": tslot["z"]}], "E12"),
               "free_coordinates": (s12, [{"op": "add_object", "type": "bench", "x": 12.3, "z": 4.56, "yaw_deg": 0.0}], "E12"), "tree_on_bench_slot": (s12, [add(bslot, "tree")], "E12"),
               "table_in_P2": (s12, [add(next(x for x in e12["slots"] if x.get("for_type") == "table"), "table")], "P2"), "paving_in_P2": (s12, [{"op": "set_region_variant", "id": "R_pave", "variant": "center_ns"}], "P2"),
               "unknown_object": (s12, [{"op": "move_object", "id": "bench#99", "slot": bslot["id"], "x": bslot["x"], "z": bslot["z"]}], "E12"),
               "valid_tree_planting": (s12, [add(tslot, "tree")], "E12"), "valid_paving": (s12, [{"op": "set_region_variant", "id": "R_pave", "variant": "south_path"}], "E12")}
        neg_res = {k: PM.check(sc12, st, ops, prof) for k, (st, ops, prof) in neg.items()}
        # 名指しの対象の記録依存（P001 の記録では移動の依頼がない → 型を限った組合せを作らない）
        keep = {}

        def hook1(mode, r, cands, base_cand, ev, ctx):
            keep["ctx"] = ctx
            return None
        V11.run11("r2B", V11.INT_C, upto=2, event_source="reinterpret", select_rounds={1}, row_hook=hook1, modes=["B"])
        named_p001 = PM.targets_from_records(keep["ctx"]["store"], "P001")
        cx1 = V11.context("r2B", 1)
        typed_p001, tm1 = PM.enumerate12(cx1["scene"], SW.State.from_json(cx1["props"]["P001"]["state"]), "P2+T3mva", "X_", "P001", named_p001, typed_only=["T3_move_add_add"])
        # 固定の範囲・尺度の不変（E12・CS1・形の候補）
        env_r2 = V11.public_env()
        env12 = E11.PublicEnv11(e12, R.env()["settings"], name="E12")
        e12L = E11.extend_candidates(e12, variants={"R_lawn_c": {k: v for k, v in next(r for r in specL["initial"]["regions"] if r["id"] == "R_lawn_c")["variants"].items() if k.startswith("g")}})
        inv = {"scopes_same_R2_vs_E12": B.canonical(E11.SF10._scopes_json(env_r2.scopes)) == B.canonical(E11.SF10._scopes_json(env12.scopes)), "norm_same_R2_vs_E12": env_r2.norm == env12.norm,
               "E12_with_generated_lawn_shapes_check": env12.check_candidate_spec(e12L)["ok"], "center_rect_fixed": env12.scopes["中央"]["rect"],
               "E12_env_fingerprint_differs_from_R2": env12.fingerprint() != env_r2.fingerprint(),
               "note": "E12 は編集権限（木の新植・机・舗装）を足した別の公開環境なので、環境の指紋は R2 と違う。固定の地理的範囲と尺度は R2 と同じ"}
        crit = {"v11 の候補集合が、対応する権限の検証を全件通る": all(v["n_ok"] == v["n"] for k, v in checks.items() if k != "A_under_P2"),
                "型を限った 3 編集は、型を許さない P2 では拒否される": checks["A_under_P2"]["n_ok"] == checks["CS0"]["n"],
                "CS0 を permissions12 で作り直すと、名指しの鍵の集合が一致する": same0,
                "権限外の組合せを拒否し、権限内は通す": all(not neg_res[k]["ok"] for k in neg if not k.startswith("valid")) and all(neg_res[k]["ok"] for k in neg if k.startswith("valid")),
                "名指しの対象は記録から決まる（P002 で bench#3、P001 では対象なしで型を限った編集 0 件）": named == ["bench#3"] and named_p001 == [] and len(typed_p001) == 0,
                "形の変更＋移動＋増設の作り直しが v11 の生成集計と一致する": (gstat["n_enumerated"], gstat["n_valid"], gstat["n_physical_layouts"]) == (45632, 42780, 21390),
                "E12 で固定の範囲・尺度が R2 と同じ": inv["scopes_same_R2_vs_E12"] and inv["norm_same_R2_vs_E12"] and inv["E12_with_generated_lawn_shapes_check"]}
        out = head("W3", "artificial と reproduction", permission_profiles=PM.PROFILES, named_from_records={"P002": named, "P001": named_p001}, set_checks=checks,
                   cs0_regenerated={"n": len(re0), "identity_set_same": same0, "meta": m0}, composite_generation=dict(gstat, gen_shapes=len(gen_names), expected={"n_enumerated": 45632, "n_valid": 42780, "n_physical": 21390},
                                                                                                                         set_hash=CA.candidate_set_hash(comp)),
                   negative_and_positive=neg_res, e12={"meta": emeta, "invariants": inv}, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1))
        p = out_path("perm", "w3_permissions.json")
        jdump(p, out)
        u.outputs = [f"runs/{RUN_ID}/perm/w3_permissions.json"]
        u.remaining = [k for k, v in crit.items() if not v]
    for k, v in crit.items():
        print("OK " if v else "NG ", k)
    print(json.dumps({k: (v["n"], v["n_ok"], v["rejected_reasons"]) for k, v in checks.items()}, ensure_ascii=False))
    print(json.dumps(out["composite_generation"], ensure_ascii=False)[:800])
    print(json.dumps({k: (v["ok"], v["reasons"]) for k, v in neg_res.items()}, ensure_ascii=False)[:1200])


# ==================================================================================== W4: 芝生の形の変更＋対象の移動＋増設の複合診断
JOINT = {"J1_lawn440": "G4: 中央の芝生 440 m² 以上（記録された最低水準）", "J2_relation": "指定ベンチの移動と、候補の芝生の西縁の関係", "J3_add_south": "G3: 南側に 1 台以上追加",
         "J4_south_net": "南側の席数の純増", "J5_cluster6": "南側の 6 席以上のまとまり（研究者設定の代理評価）", "J6_seats12": "全域 12 席以上", "J7_loop": "芝生の周回（幅 1.5 m）", "J8_connect": "出入口 10 組の接続（幅 1.5 m）"}
W4_EVAL = {"X0": ("v10_INT-C", {}), "S-act": ("v11_S-act", {}), "S-net": ("v11_S-net", {}), "int12": ("int12_base", {})}
SEATS = {"gather": {}, "linear": {"meaning_eval": False}}


def _w4_ctx():
    specL, _ = V11.spec_L()
    return specL, V11.context("r2B", 2, specL, "CSL")


def _w4_store_info():
    keep = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        keep["ctx"] = ctx
        keep["ev"] = ev
        keep["base"] = base_cand
        return None
    V11.run11("r2B", V11.INT_C, upto=3, event_source="reinterpret", select_rounds={2}, row_hook=hook, modes=["B"])
    store = keep["ctx"]["store"]
    wish = next(w for w in MV10.wishes_from_store(store, "P002") if w.get("usable"))
    lawn_lv = next(lv for lv in store.levels_active() if lv["target"]["item"] == "lawn_area" and lv.get("person") == "G4")
    return store, wish, lawn_lv


def _flags_chunk(args):
    name, lo, hi, wish, lawn_scope = args
    specL, cx = _w4_ctx()
    pool = _w4_pool(name)
    cands = pool[lo:hi]
    base = next(c for c in _w4_pool("cs0") if c["n_edits"] == 0)
    ev = cx["ev"]
    flags, base_path = V11.cand_flags(cx, ev, cands, base, wish, with_path=True)
    for c in cands:
        mc = MV9.move_checks(cx["scene"], ev, base, c, wish)
        lv = ev.value(c, "lawn_area", lawn_scope)
        f = flags[c["cand_id"]]
        f.update(lawn_value=lv, lawn440=bool(lv is not None and lv >= 440 - 1e-9), closer_by_lawn_change_only=bool(mc.get("closer_by_lawn_change_only")),
                 relation_geometry_without_move=bool(mc.get("relation_geometry_without_move")), lawn_variant=next((r.get("variant") for r in c["state"]["regions"] if r["use"] == "lawn"), None))
    return flags, base_path


_POOL = {}
L_ID = lambda cid: "P003_L" + cid[5:]  # noqa: E731


def merged_flags(fl):
    out = {}
    out.update(fl["cs0"])
    out.update({L_ID(k): v for k, v in fl["L"].items()})
    out.update(fl["composite"])
    return out


def _w4_pool(name):
    if name in _POOL:
        return _POOL[name]
    specL, cx = _w4_ctx()
    cx0 = V11.context("r2B", 2)
    st0 = SW.State.from_json(cx0["props"]["P002"]["state"])
    if name == "cs0":
        v = V10.named_set("r2B", "P002", "P003", st0, cx0, NAMED)[0]
    elif name == "L":
        v = V11.cs_candidates("L", "r2B", 2, cx, st0, NAMED)[0]
    elif name == "L_renamed":                                     # CS0 と L は同じ接頭辞（P003_）で ID が重なるので、集合を合わせる時は付け直す（事後の修正 PA-3）
        v = [dict(c, cand_id=L_ID(c["cand_id"])) for c in _w4_pool("L")]
    elif name == "composite":
        (v, _), _ = composite_set(cx, st0, NAMED)
    elif name == "all":
        seen, v = set(), []
        for nm in ("cs0", "L_renamed", "composite"):
            for c in _w4_pool(nm):
                if c["identity_key"] in seen:
                    continue
                seen.add(c["identity_key"])
                v.append(c)
    elif name == "composite_only":
        base = next(c for c in _w4_pool("cs0") if c["n_edits"] == 0)
        v = [base] + _w4_pool("composite")
    _POOL[name] = v
    return v


def _jflags(f):
    return {"J1_lawn440": f["lawn440"], "J2_relation": f["relation"], "J3_add_south": f["added_in_south"] >= 1, "J4_south_net": f["south_delta"] > 0, "J5_cluster6": f["cluster6"],
            "J6_seats12": f["seats12"], "J7_loop": bool(f["loop_clear"]), "J8_connect": f["n_connected"] == 10}


def _joint_counts(flags, ids):
    import itertools
    J = list(JOINT)
    rows = [_jflags(flags[i]) for i in ids]
    each = {j: sum(1 for r in rows if r[j]) for j in J}
    pair = {f"{a}&{b}": sum(1 for r in rows if r[a] and r[b]) for a, b in itertools.combinations(J, 2)}
    combos = {"J2&J5&J6（v11 の 3 条件）": ("J2_relation", "J5_cluster6", "J6_seats12"), "J1&J2": ("J1_lawn440", "J2_relation"), "J1&J7": ("J1_lawn440", "J7_loop"), "J2&J7": ("J2_relation", "J7_loop"),
              "J1&J2&J7": ("J1_lawn440", "J2_relation", "J7_loop"), "J1&J7&J8": ("J1_lawn440", "J7_loop", "J8_connect"), "J1&J2&J7&J8": ("J1_lawn440", "J2_relation", "J7_loop", "J8_connect"),
              "J1&J2&J5&J6": ("J1_lawn440", "J2_relation", "J5_cluster6", "J6_seats12"), "J1&J2&J3&J6&J7&J8": ("J1_lawn440", "J2_relation", "J3_add_south", "J6_seats12", "J7_loop", "J8_connect"),
              "全 8 条件": tuple(J), "J4 以外の 7 条件": tuple(j for j in J if j != "J4_south_net"), "J5 以外の 7 条件": tuple(j for j in J if j != "J5_cluster6")}
    comb = {k: sum(1 for r in rows if all(r[j] for j in v)) for k, v in combos.items()}
    nmet = {}
    for r in rows:
        k = sum(1 for j in J if r[j])
        nmet[k] = nmet.get(k, 0) + 1
    best = max(nmet) if nmet else 0
    return {"n": len(rows), "each": each, "pairs": pair, "combos": comb, "n_conditions_met_histogram": dict(sorted(nmet.items())), "max_conditions_met": best}


def _w4_flags(a):
    p = out_path("composite", "w4_flags.json")
    names = ("cs0", "L", "composite")
    sizes = {n: len(_w4_pool(n)) for n in names}
    hashes = {n: CA.candidate_set_hash(_w4_pool(n)) for n in names}
    if reusable(p, set_hash=json.dumps(hashes, sort_keys=True)):
        return load(p)
    from multiprocessing import Pool
    store, wish, lawn_lv = _w4_store_info()
    tasks = []
    for n in names:
        step = max(1, sizes[n] // a.procs + 1)
        tasks += [(n, lo, min(sizes[n], lo + step), wish, lawn_lv["target"]["scope"]) for lo in range(0, sizes[n], step)]
    t0 = time.time()
    with Pool(a.procs) as pool:
        res = pool.map(_flags_chunk, tasks, chunksize=1)
    flags, base_path = {}, None
    for (n, lo, hi, _, _), (fl, bp) in zip(tasks, res):
        flags.setdefault(n, {}).update(fl)
        base_path = bp
    out = head("W4", "posthoc", set_hash=json.dumps(hashes, sort_keys=True), sets={n: {"n": sizes[n], "set_hash": hashes[n]} for n in names}, base_path=base_path, wish={k: wish.get(k) for k in ("utterance_id", "person", "target_id", "destination")},
               lawn_level={k: lawn_lv.get(k) for k in ("person", "utterance_id", "target", "level")}, joint_definitions=JOINT, flags=flags, sec=round(time.time() - t0, 1))
    jdump(p, out)
    return out


def _w4_select(args):
    cond, seat, pool_name, path_count = args
    tag = f"{cond}_{seat}_{pool_name}" + ("_count" if path_count else "")
    p = out_path("composite", f"w4_sel_{tag}.json")
    pname, extra = W4_EVAL[cond]
    pr = C12.profile(pname)
    rules = dict(pr["rules"], **SEATS[seat], **({"path": "count"} if path_count else {}))
    pool = _w4_pool(pool_name)
    sh = CA.candidate_set_hash(pool)
    if reusable(p, set_hash=sh, eval_def=rules):
        return load(p)["summary"]
    t0 = time.time()
    specL, cx = _w4_ctx()
    keep = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        keep[mode] = (r, cands, base_cand)
        return None

    def cand_fn(base_id, next_id, base_state, cx_, named):
        return pool, {"source": f"W4:{pool_name}"}
    ctx_p, cand_p = V11.providers11("r2B", specL, "CSL", cand_fn)
    rec = P12.run_support12(V7.support_input_full("r2B", 3), rules=rules, raw_outputs=V9.raw_outputs("r2B"), event_source="reinterpret", cand_provider=cand_p, context_provider=ctx_p,
                            select_rounds={2}, row_hook=hook, modes=["B"])
    r, cands, base_cand = keep["B"]
    flags = merged_flags(load(out_path("composite", "w4_flags.json"))["flags"])
    assert len({c["cand_id"] for c in cands}) == len(cands), "候補 ID の重なり"
    top = r["rows"][0]
    by = {c["cand_id"]: c for c in cands}

    def view(x):
        c = by[x["cand_id"]]
        f = flags.get(x["cand_id"])
        return {"cand_id": x["cand_id"], "rank": x["rank"], "ops_text": ops_text(c), "n_edits": x["n_edits"], "typed": c.get("typed"), "unmet": x["unmet_total"], "unmet_each": x["unmet_each"],
                "unmet_breakdown": [{k: cc.get(k) for k in ("source", "record_kind", "person", "item", "scope_key", "value")} for cc in x["conditions"] if cc.get("met") is False],
                "s": {q: x["per_person"][q]["s"] for q in PERSONS}, "U": {q: x["per_person"][q]["U"] for q in PERSONS}, "F": x["F"], "M": x["M"], "total": x["total"],
                "joint": None if f is None else _jflags(f), "lawn_variant": None if f is None else f.get("lawn_variant"), "lawn_value": None if f is None else f.get("lawn_value")}
    ids = [x["cand_id"] for x in r["rows"]]
    best = {}
    for k, js in (("J1&J2&J7&J8", ("J1_lawn440", "J2_relation", "J7_loop", "J8_connect")), ("J2&J5&J6", ("J2_relation", "J5_cluster6", "J6_seats12")), ("J1&J2&J5&J6", ("J1_lawn440", "J2_relation", "J5_cluster6", "J6_seats12"))):
        x = next((x for x in r["rows"] if x["cand_id"] in flags and all(_jflags(flags[x["cand_id"]])[j] for j in js)), None)
        best[k] = None if x is None else dict(view(x), why_below_chosen=S10.why_below(x, top))
    same = sum(1 for x in r["rows"] if (x["geom"] > 0, x["unmet_total"], x["total"]) == (top["geom"] > 0, top["unmet_total"], top["total"]))
    hist = {}
    for x in r["rows"]:
        hist[str(x["unmet_total"])] = hist.get(str(x["unmet_total"]), 0) + 1
    rr = next(x for x in rec["rounds"] if x["round"] == "round2")
    out = head("W4", "posthoc", set_hash=sh, eval_def_sha=eval_def_sha(rules), condition=cond, profile=pname, seat_eval=seat, pool=pool_name, path_count=path_count, rules_changed=rec["rules"]["changed_from_v6"],
               n=len(cands), chosen=view(top), n_same_key_as_chosen=same, decided_by=S10.decided_by10(dict(r, rules=dict(r["rules"]))), unmet_histogram=hist, best_joint=best,
               move_summary={k: rr["move"].get(k) for k in ("place_goals", "place_goals_held", "not_applied", "path_base")}, modes=["B"], sec=round(time.time() - t0, 1))
    out["summary"] = {"tag": tag, "condition": cond, "seat": seat, "pool": pool_name, "path_count": path_count, "n": len(cands), "chosen": out["chosen"], "n_same_key": same,
                      "best_joint": {k: (None if v is None else {kk: v[kk] for kk in ("cand_id", "rank", "ops_text", "unmet", "total", "U")}) for k, v in best.items()}, "sec": out["sec"]}
    jdump(p, out)
    return out["summary"]


def cmd_w4_comp(a):
    from multiprocessing import Pool
    with Unit("W4_composite", "python analysis/spatial_step2_pw_v12.py w4_comp", {"dialogue": "r2B", "base": "P002", "pools": ["composite_only", "all"]}, stage="比較済み（開発診断）") as u:
        t0 = time.time()
        fl = _w4_flags(a)
        flags = fl["flags"]
        sets = {"composite": list(flags["composite"]), "cs0": list(flags["cs0"]), "L": list(flags["L"])}
        all_ids = [c["cand_id"] for c in _w4_pool("all")]
        allflags = merged_flags(flags)
        joint = {"composite_only": _joint_counts(flags["composite"], sets["composite"]), "cs0": _joint_counts(flags["cs0"], sets["cs0"]), "L": _joint_counts(flags["L"], sets["L"]),
                 "all": _joint_counts(allflags, all_ids)}
        # 周回できる形の内訳（形の変更＋移動＋増設の候補で、形ごとに）
        by_shape = {}
        for cid in sets["composite"]:
            f = flags["composite"][cid]
            d = by_shape.setdefault(f["lawn_variant"], {"n": 0, "lawn440": 0, "loop": 0, "relation": 0, "relation_loop": 0, "lawn_value": f["lawn_value"]})
            d["n"] += 1
            d["lawn440"] += int(f["lawn440"])
            d["loop"] += int(bool(f["loop_clear"]))
            d["relation"] += int(f["relation"])
            d["relation_loop"] += int(f["relation"] and bool(f["loop_clear"]))
        tasks = [(c, s_, pn, False) for pn in ("composite_only", "all") for c in W4_EVAL for s_ in SEATS] + [("S-act", "gather", pn, True) for pn in ("composite_only", "all")]
        with Pool(min(a.procs, 4)) as pool:
            sels = pool.map(_w4_select, tasks, chunksize=1)
        out = head("W4", "posthoc", generation=load(out_path("perm", "w3_permissions.json"))["composite_generation"] if out_path("perm", "w3_permissions.json").exists() else None,
                   pools={k: len(_w4_pool(k)) for k in ("cs0", "L", "composite", "composite_only", "all")}, physical={k: len({c["physical_key"] for c in _w4_pool(k)}) for k in ("cs0", "L", "composite", "all")},
                   joint_definitions=JOINT, joint=joint, by_lawn_shape_in_composite=by_shape, selections=sels, flags_sec=fl.get("sec"), sec=round(time.time() - t0, 1),
                   note="保存履歴（r2B の P002）を使う開発診断。重みの方式は B だけで採点した（r2B の INT-C では A・B・E の重みが同じ）。新しい対話や独立した有効性評価ではない")
        p = out_path("composite", "w4_summary.json")
        jdump(p, out)
        u.outputs = [f"runs/{RUN_ID}/composite/w4_summary.json", f"runs/{RUN_ID}/composite/w4_flags.json"] + [f"runs/{RUN_ID}/composite/w4_sel_{x['tag']}.json" for x in sels]
    for k, v in joint.items():
        print(k, v["n"], json.dumps(v["each"], ensure_ascii=False), json.dumps(v["combos"], ensure_ascii=False), "max", v["max_conditions_met"])
    for x in sels:
        c = x["chosen"]
        print(x["tag"], x["n"], c["cand_id"], c["ops_text"], "未達", c["unmet"], "U", c["U"], "J", None if c["joint"] is None else "".join("1" if v else "0" for v in c["joint"].values()), "同鍵", x["n_same_key"], json.dumps(x["best_joint"], ensure_ascii=False)[:400])


def cmd_progress(a):
    if not PROGRESS.exists():
        print("progress.json がまだない")
        return
    d = load(PROGRESS)
    for k, u in d["units"].items():
        vk = u.get("version_key") or {}
        cur = version_key([HERE / n for n in (vk.get("analysis") or {})])
        same = vk == cur
        print(f"{k:26s} {u['status']:8s} {u.get('elapsed_sec', '')!s:>7} 秒  版 {'同' if same else '違（再計算が要る）'}  [{u.get('stage')}]  再開: {u.get('resume_command')}")
        for x in u.get("remaining") or []:
            print("     残:", x)


COMMANDS = {"w1_recheck": cmd_w1_recheck, "w3_perm": cmd_w3_perm, "w4_comp": cmd_w4_comp, "progress": cmd_progress}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=5)
    ap.add_argument("--reuse", action="store_true")
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
