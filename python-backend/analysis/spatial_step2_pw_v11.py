"""pw-dev-v11: 公開環境と探索候補の分離、操作要求と条件の接続、候補生成の拡張の無送信診断（新規の研究 API は使わない。送信 0 回）。

作業単位（中断・再開できる。状態は runs/<run>/progress.json、条件ごとの出力は確定ごとに保存）:
  u1_env    … U1: 公開環境の固定を対話処理に通す。v10 の保存値の再現、CS0 ⊂ CS1 の共通候補の一致、CS0 の案を CS1 の次巡へ引き継ぐ
  u3_p002   … U3: P002 の既存候補（名指し 5,479 件）で、希望の記録と評価だけを変えた効果。P005 の対照
  u4_expand … U4: 評価を固定して候補生成だけを広げる（A＝対象の移動 1＋増設 2、B＝生成した置き場で 2 編集）
  progress  … 作業単位の状態を表示する
U2・U5〜U7・U10・manifest は spatial_step2_pw_v11_checks.py、図は spatial_step2_pw_v11_report.py。
条件は protocol/prereg_v11.json（計算の前に保存）。条件書の保存後に足した条件は posthoc_addition として分ける。
出力: doc/research/spatial_consensus/step2_v2/pref_weights/v11/runs/<run_id>/。v10 以前の保存先には書かない。旧版のコードは変えない。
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

import spatial_step2_pw_v10 as V10  # noqa: E402  （R2 の保存記録・候補集合の作り直しを再利用する。v10 の出力先には書かない）

sys.argv = _ARGV
V7, V8, V9, R = V10.V7, V10.V8, V10.V9, V10.R
OUT11 = V7.PW.OUT / "v11"
RUN_ID = "pw-v11-20261219a"
RUN11 = OUT11 / "runs" / RUN_ID
RUN10 = V10.RUN10
PERSONS, MODES = V7.PERSONS, V7.MODES
jdump, load, sha_obj = V7.jdump, V7.load, V7.sha_obj
CANDS11 = Path(os.environ.get("PW_V11_CANDS", str(V7.SCRATCH / "cands11")))     # 候補集合の作業用の置き場（作り直せる。件数とハッシュは出力に残す）

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w7 import move7 as M7  # noqa: E402
from plaza_backend.consensus_w9 import move9 as MV9  # noqa: E402
from plaza_backend.consensus_w10 import move10 as MV10  # noqa: E402
from plaza_backend.consensus_w10 import pipeline10 as P10  # noqa: E402
from plaza_backend.consensus_w10 import select10 as S10  # noqa: E402
from plaza_backend.consensus_w11 import conditions11 as CD11  # noqa: E402
from plaza_backend.consensus_w11 import env11 as E11  # noqa: E402
from plaza_backend.consensus_w11 import paths11 as PA11  # noqa: E402
from plaza_backend.consensus_w11 import pipeline11 as P11  # noqa: E402
from plaza_backend.consensus_w11.rules11 import rules11, v10_part  # noqa: E402

ops_text = V10.ops_text


def file_sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def impl_sha():
    """v11 の実装の版（consensus_w11 の全ファイルのハッシュ）。再開時に、記録した版と同じ出力だけを再利用する。"""
    h = hashlib.sha256()
    for f in sorted((HERE.parent / "plaza_backend" / "consensus_w11").glob("*.py")):
        h.update(f.name.encode() + b"\0" + f.read_bytes())
    return h.hexdigest()[:16]


def prereg_sha():
    return (OUT11 / "protocol" / "prereg_v11.sha256").read_text(encoding="utf-8").split()[0]


# ==================================================================================== 作業単位の記録（中断・再開）
PROGRESS = RUN11 / "progress.json"


def progress_update(unit, status, **info):
    RUN11.mkdir(parents=True, exist_ok=True)
    d = load(PROGRESS) if PROGRESS.exists() else {"run_id": RUN_ID, "prereg_sha256": prereg_sha(), "units": {}, "note": "status は 未実施（記載なし）・running・done・failed・held。done の単位は impl_sha が今の実装と同じ時だけ再利用する"}
    u = d["units"].setdefault(unit, {"history": []})
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    u.update(status=status, updated_at=now, impl_sha=impl_sha(), **info)
    u["history"].append({"at": now, "status": status})
    jdump(PROGRESS, d)


class Unit:
    """作業単位。開始時に running、正常終了で done、例外で failed を記録する。"""

    def __init__(self, name, command, inputs=None):
        self.name, self.command, self.inputs = name, command, inputs or {}

    def __enter__(self):
        self.t0 = time.time()
        progress_update(self.name, "running", resume_command=self.command, inputs=self.inputs, started_at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"))
        self.outputs, self.remaining, self.note = [], [], None
        return self

    def __exit__(self, et, ev, tb):
        sec = round(time.time() - self.t0, 1)
        if et is None:
            progress_update(self.name, "done", outputs=sorted(set(self.outputs)), elapsed_sec=sec, remaining=self.remaining, summary_note=self.note)
        else:
            progress_update(self.name, "failed", outputs=sorted(set(self.outputs)), elapsed_sec=sec, error="".join(traceback.format_exception_only(et, ev)).strip()[:500],
                            remaining=["失敗した所から、resume_command を --reuse 付きで実行し直す"])
        return False


def out_path(*parts):
    p = RUN11.joinpath(*parts)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def reusable(p):
    """条件ごとの出力が、今の実装の版で作られたものか。"""
    if not p.exists():
        return False
    try:
        return load(p).get("impl_sha") == impl_sha()
    except Exception:
        return False


# ==================================================================================== 公開環境・候補集合・対話処理
_ENV = {}


def public_env():
    if "env" not in _ENV:
        e = R.env()
        _ENV["env"] = E11.PublicEnv11(e["spec"], e["settings"], name="sakaiminami_r2")
    return _ENV["env"]


_CX = {}


def context(did, k, spec_cs=None, tag="CS0"):
    """round k の発話が確定した時点の文脈（提示済みの案は P001〜Pk）。公開環境の定義（範囲・尺度・地表の層）を固定して注入する。"""
    key = (did, k, tag)
    if key not in _CX:
        _CX[key] = public_env().context(spec_cs, R.env()["settings"], V7.props_upto(did, k))
    return _CX[key]


def providers11(did, spec_cs=None, tag="CS0", cand_fn=None):
    def ctx(plist):
        return context(did, len(plist), spec_cs, tag)

    def cand(base_id, next_id, base_state, cx, named_ids=()):
        if cand_fn is not None:
            return cand_fn(base_id, next_id, base_state, cx, list(named_ids))
        k = int(base_id[1:])
        if not named_ids:
            return V7.get_set(did, k), {"source": "cached set regenerated by the old rule and checked against the saved hash", "set_hash": V7.cand_key(did, k)[0]}
        return V10.named_set(did, base_id, next_id, base_state, cx, list(named_ids))
    return ctx, cand


def run11(did, rules=None, upto=None, event_source="confirmed", reinterpret_round=None, select=True, spec_cs=None, tag="CS0", cand_fn=None, **kw):
    ctx, cand = providers11(did, spec_cs, tag, cand_fn)
    return P11.run_support11(V7.support_input_full(did, upto), rules=rules, raw_outputs=V9.raw_outputs(did), event_source=event_source, reinterpret_round=reinterpret_round,
                             cand_provider=cand, select=select, context_provider=ctx, **kw)


INT_C = {"unit": True, "level": True, "maintain": True, "meaning_rule": True, "meaning_eval": True, "unmet_count": "dedup", "suff_map": "matched", "dedup": "named_id", "move": "relation", "op_priority": "edits", "cond_wish": "on"}
FT = dict(INT_C, fulltext_fill=True, priority_source="full_text", meaning_source="full_text")
EVAL_CONDS = {"X0": INT_C, "X1": FT, "S-act": dict(FT, add_place="action"), "S-cond": dict(FT, add_place="action_cond"), "S-net": dict(FT, add_place="net")}
SEAT_EVALS = {"gather": {}, "linear": {"meaning_eval": False}}
TARGET = "bench#3"


def eval_rules(cond, seat):
    return dict(EVAL_CONDS[cond], **SEAT_EVALS[seat])


def cand_flags(cx, ev, cands, base_cand, wish, with_path=True):
    """候補ごとの 7 項目の判定（別々に）。"""
    scene = cx["scene"]
    south = V10.scope_of(cx, "南")
    sb = ev.value(base_cand, "seats", south)
    base_path = PA11.evaluate(scene, base_cand["state"]) if with_path else None
    pc = {}
    rows = {}
    for c in cands:
        ck = MV9.move_checks(scene, ev, base_cand, c, wish)
        cl = MV10.cluster_id_safe(scene, ev, c, south, 3.5)
        sv = ev.value(c, "seats", south)
        n_add_s = MV10.adds_in_scope(scene, ev.rv.scopes, c, "南")
        d = {"moved": bool(ck["c2_moved"]), "closer": bool(ck.get("c3_closer")), "relation": bool(ck.get("c4_relation")), "added_in_south": n_add_s, "south_delta": sv - sb,
             "seats": c["features"]["seats"], "seats12": c["features"]["seats"] >= 12, "cluster_south": cl["max_seats"], "cluster6": cl["max_seats"] >= 6}
        if with_path:
            k = c["physical_key"]
            if k not in pc:
                pe = PA11.evaluate(scene, c["state"])
                st = PA11.status_vs_base(base_path, pe)
                pc[k] = {"loop_clear": pe["loop_clear"], "n_connected": pe["connect"]["n_connected"], "connect_status": st["connect"], "loop_status": st["loop"]}
            d.update(pc[k])
        rows[c["cand_id"]] = d
    return rows, (None if base_path is None else {"n_connected": base_path["connect"]["n_connected"], "n_pairs": base_path["connect"]["n_pairs"], "loop_clear": base_path["loop_clear"], "width_m": base_path["connect"]["width_m"]})


def flag_counts(flags):
    f = list(flags.values())
    n = lambda fn: sum(1 for x in f if fn(x))  # noqa: E731
    out = {"n": len(f), "moved": n(lambda x: x["moved"]), "closer": n(lambda x: x["closer"]), "relation": n(lambda x: x["relation"]), "added_in_south": n(lambda x: x["added_in_south"] >= 1),
           "south_increase": n(lambda x: x["south_delta"] > 0), "south_keep": n(lambda x: x["south_delta"] == 0), "south_decrease": n(lambda x: x["south_delta"] < 0), "seats12": n(lambda x: x["seats12"]),
           "cluster6": n(lambda x: x["cluster6"]),
           "relation_seats12": n(lambda x: x["relation"] and x["seats12"]), "relation_seats12_added_south": n(lambda x: x["relation"] and x["seats12"] and x["added_in_south"] >= 1),
           "relation_seats12_south_keep_or_up": n(lambda x: x["relation"] and x["seats12"] and x["south_delta"] >= 0), "relation_seats12_south_up": n(lambda x: x["relation"] and x["seats12"] and x["south_delta"] > 0),
           "relation_cluster6": n(lambda x: x["relation"] and x["cluster6"]), "relation_cluster6_seats12": n(lambda x: x["relation"] and x["cluster6"] and x["seats12"]),
           "moved_cluster6": n(lambda x: x["moved"] and x["cluster6"]), "moved_cluster6_seats12": n(lambda x: x["moved"] and x["cluster6"] and x["seats12"])}
    if f and "loop_clear" in f[0]:
        out.update(loop_clear=n(lambda x: x["loop_clear"]), connect_status={s: n(lambda x, s=s: x["connect_status"] == s) for s in sorted({x["connect_status"] for x in f})},
                   loop_status={s: n(lambda x, s=s: x["loop_status"] == s) for s in sorted({x["loop_status"] for x in f})}, relation_and_loop_clear=n(lambda x: x["relation"] and x["loop_clear"]))
    return out


def person_items(row, base_row):
    """本人と他者の項目別の値・満足度・推定効用の、基準案からの変化。"""
    out = {}
    for p, v in row["per_person"].items():
        b = base_row["per_person"][p]
        items = {}
        for k, ds in v["detail"].items():
            for d, d0 in zip(ds, b["detail"][k]):
                if d.get("value") is None:
                    continue
                ds_ = None if d.get("s") is None or d0.get("s") is None else round(d["s"] - d0["s"], 6)
                items[f"{k}|{d['scope_key']}"] = {"value_base": d0.get("value"), "value": d.get("value"), "s_base": d0.get("s"), "s": d.get("s"),
                                                 "change": None if ds_ is None else "改善" if ds_ > 1e-9 else "悪化" if ds_ < -1e-9 else "維持"}
        dU = round(v["U"] - b["U"], 9)
        out[p] = {"U_base": b["U"], "U": v["U"], "change": "改善" if dU > 1e-9 else "悪化" if dU < -1e-9 else "維持", "items": items}
    return out


def row_view(r, x, by, base_cand, flags=None, top=None):
    c = by[x["cand_id"]]
    d = {"cand_id": x["cand_id"], "rank": x["rank"], "class": MV10.edit_class(c), "ops_text": ops_text(c), "n_edits": x["n_edits"], "unmet": x["unmet_total"], "unmet_each": x["unmet_each"],
         "not_applicable": x["n_not_applicable"], "F": x["F"], "M": x["M"], "total": x["total"], "U": {p: x["per_person"][p]["U"] for p in PERSONS},
         "persons": person_items(x, r["by_id"][base_cand["cand_id"]]), "conditions": P10._conds_view(x["conditions"])}
    if flags is not None:
        d["checks"] = flags.get(x["cand_id"])
    if top is not None:
        d["why_below_chosen"] = S10.why_below(x, top)
    return d


def tie_info(r):
    top = r["rows"][0]
    head = lambda x: (x["geom"] > 0, x["unmet_total"], x["total"])  # noqa: E731
    same = [x for x in r["rows"] if head(x) == head(top)]
    tier = [x for x in r["rows"] if (x["geom"] > 0, x["unmet_total"]) == (top["geom"] > 0, top["unmet_total"])]
    nxt = next((x for x in r["rows"] if head(x) != head(top)), None)
    return {"n_same_key_as_chosen": len(same), "n_same_unmet_tier": len(tier), "n_geom_ok": sum(1 for x in r["rows"] if x["geom"] == 0), "min_unmet": top["unmet_total"],
            "next_total_gap": None if nxt is None or nxt["unmet_total"] != top["unmet_total"] else round(nxt["total"] - top["total"], 9),
            "decided_by": S10.decided_by10(dict(r, rules=dict(r["rules"]))), "chosen_among_ties_by": "編集数 → 変えた物体数 → 移動距離 → 領域の面積変化 → 配置の鍵（同点規則）" if len(same) > 1 else None}


# ==================================================================================== U3: P002 の既存候補
REF_IDS = {"v10_INT-C": "P003_00731", "add_only_best_v10": "P003_02141", "v10_INT-C_linear": "P003_02967", "move_to_K_T26_plus_add_K_T24": "P003_02202", "target_only_K_T2": "P003_00102", "presented_P003": "P003_02223"}


def _u3_task(args):
    cond, seat, reuse = args
    p = out_path("p002", f"p002_{cond}_{seat}.json")
    if reuse and reusable(p):
        return load(p)["summary"]
    t0 = time.time()
    rules = eval_rules(cond, seat)
    keep = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        keep[mode] = (r, cands, base_cand, ev, ctx)
        return None
    rec = run11("r2B", rules, upto=3, event_source="reinterpret", select_rounds={2}, row_hook=hook)
    rr = next(x for x in rec["rounds"] if x["round"] == "round2")
    r, cands, base_cand, ev, ctx = keep["B"]
    by = {c["cand_id"]: c for c in cands}
    cx = context("r2B", 2)
    wish = next(w for w in MV10.wishes_from_store(ctx["store"], "P002") if w.get("usable"))
    fp = out_path("p002", "flags_cs0.json")
    if fp.exists() and load(fp).get("set_hash") == rr["candidates"]["set_hash"]:
        flags = load(fp)["flags"]
    else:
        flags, base_path = cand_flags(cx, ev, cands, base_cand, wish)
        jdump(fp, {"impl_sha": impl_sha(), "set_hash": rr["candidates"]["set_hash"], "n": len(cands), "base_path": base_path, "counts": flag_counts(flags), "flags": flags,
                   "definitions": "moved・closer・relation は move9 の c2・c3・c4。added_in_south は南側（z < 20.75）への増設の台数。south_delta は南側の利用可能な席数の基準案との差。cluster_south は南側の 3.5 m 連結の最大の席数。"
                                  "loop_clear・n_connected は paths11（幅 1.5 m。芝生は通れない面）。*_status は基準案との比較"})
    top = r["rows"][0]
    refs = {name: (row_view(r, r["by_id"][cid], by, base_cand, flags, top) if cid in r["by_id"] else None) for name, cid in REF_IDS.items()}
    best = {}
    for name, fn in (("relation_seats12_added_south", lambda f: f["relation"] and f["seats12"] and f["added_in_south"] >= 1), ("moved_cluster6_seats12", lambda f: f["moved"] and f["cluster6"] and f["seats12"]),
                     ("add_only", None)):
        x = next((x for x in r["rows"] if (MV10.edit_class(by[x["cand_id"]]) == "増設だけ" if fn is None else fn(flags[x["cand_id"]]))), None)
        best[name] = None if x is None else row_view(r, x, by, base_cand, flags, top)
    hist = {}
    for x in r["rows"]:
        hist[str(x["unmet_total"])] = hist.get(str(x["unmet_total"]), 0) + 1
    sel = rr["selection"]
    out = {"impl_sha": impl_sha(), "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "unit": "U3", "kind": "posthoc", "condition": cond, "seat_eval": seat, "rules_changed_from_v6": rec["rules"]["changed_from_v6"],
           "candidate_set": {"n": rr["candidates"]["n"], "set_hash": rr["candidates"]["set_hash"], "named_ids": rr["named_ids"]}, "by_mode": {m: sel[m]["chosen"] for m in MODES}, "modes_agree": rr["modes_agree"],
           "rows_sha_by_mode": {m: V10.rows_sha(keep[m][0]) for m in MODES}, "chosen": row_view(r, top, by, base_cand, flags), "ties": tie_info(r), "base": row_view(r, r["by_id"][base_cand["cand_id"]], by, base_cand, flags, top),
           "reference_candidates": refs, "best_by_property": best, "unmet_histogram": hist, "move_summary": rr["move"], "fulltext": rec["fulltext"],
           "weights": sel["B"]["weights"], "sec": round(time.time() - t0, 1)}
    out["summary"] = {"condition": cond, "seat_eval": seat, "chosen": top["cand_id"], "ops_text": out["chosen"]["ops_text"], "class": out["chosen"]["class"], "unmet": top["unmet_total"], "F": top["F"], "M": top["M"],
                      "total": top["total"], "U": out["chosen"]["U"], "checks": out["chosen"]["checks"], "n_same_key": out["ties"]["n_same_key_as_chosen"], "n_tier": out["ties"]["n_same_unmet_tier"],
                      "decided_by": out["ties"]["decided_by"], "modes_agree": rr["modes_agree"], "rows_sha": out["rows_sha_by_mode"]["B"], "set_hash": rr["candidates"]["set_hash"],
                      "ref_ranks": {k_: (None if v is None else {"rank": v["rank"], "unmet": v["unmet"], "total": v["total"]}) for k_, v in refs.items()},
                      "best_ranks": {k_: (None if v is None else {"cand_id": v["cand_id"], "rank": v["rank"], "unmet": v["unmet"], "total": v["total"], "ops_text": v["ops_text"]}) for k_, v in best.items()},
                      "unmet_histogram": hist, "sec": out["sec"]}
    jdump(p, out)
    return out["summary"]


def _u3_control_task(args):
    """対照: 範囲への追加の依頼がない巡（P003〜P005）では、規則 add_place を入れても選択と全候補の採点が X1 と変わらないか。"""
    cond, reuse = args
    p = out_path("p002", f"control_{cond}.json")
    if reuse and reusable(p):
        return load(p)
    sha = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        sha[(ctx["round"], mode)] = V10.rows_sha(r)
        return None
    t0 = time.time()
    rec = run11("r2B", eval_rules(cond, "gather"), upto=6, event_source="reinterpret", select_rounds={3, 4, 5}, row_hook=hook)
    rounds = {}
    for rr in rec["rounds"]:
        if rr.get("selection") and rr["round"] in ("round3", "round4", "round5"):
            sb = rr["selection"]["B"]
            rounds[rr["round"]] = {"base": rr["base"], "n_candidates": rr["candidates"]["n"], "set_hash": rr["candidates"]["set_hash"], "by_mode": {m: rr["selection"][m]["chosen"] for m in MODES}, "ops_text": sb["ops_text"] or "（変更なし）",
                                   "unmet": sb["unmet_chosen"], "total": sb["total_chosen"], "rows_sha_by_mode": {m: sha[(rr["round"], m)] for m in MODES}, "place_goals": (rr["move"] or {}).get("place_goals") or [],
                                   "not_applied": (rr["move"] or {}).get("not_applied") or []}
    out = {"impl_sha": impl_sha(), "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "unit": "U3", "kind": "posthoc（対照）", "condition": cond, "rounds": rounds, "sec": round(time.time() - t0, 1)}
    jdump(p, out)
    return out


def cmd_u3_p002(a):
    from multiprocessing import Pool
    tasks = [(c, s, a.reuse) for c in EVAL_CONDS for s in SEAT_EVALS]
    with Unit("U3_p002_existing", "python analysis/spatial_step2_pw_v11.py u3_p002 --reuse", {"dialogue": "r2B", "base": "P002", "set_hash": "a0994e5864b09735", "n": 5479}) as u:
        first = _u3_task(tasks[0])                                  # 判定の表（flags_cs0.json）を先に 1 回作る
        with Pool(min(a.procs, len(tasks) - 1)) as pool:
            res = [first] + pool.map(_u3_task, tasks[1:], chunksize=1)
        flags = load(out_path("p002", "flags_cs0.json"))
        v10 = {n: load(RUN10 / "r2b" / "rebuild" / f"r2b_{V10._e9_fn(n)}.json")["rounds"]["round2"] for n in ("INT-C", "INT-C-ft", "INT-C[linear]")}
        reg = {"X0/gather vs v10 INT-C": {"chosen": next(r for r in res if (r["condition"], r["seat_eval"]) == ("X0", "gather"))["chosen"] == v10["INT-C"]["chosen"],
                                          "rows_sha": next(r for r in res if (r["condition"], r["seat_eval"]) == ("X0", "gather"))["rows_sha"] == v10["INT-C"]["rows_sha_by_mode"]["B"]},
               "X1/gather vs v10 INT-C-ft": {"chosen": next(r for r in res if (r["condition"], r["seat_eval"]) == ("X1", "gather"))["chosen"] == v10["INT-C-ft"]["chosen"],
                                             "rows_sha": next(r for r in res if (r["condition"], r["seat_eval"]) == ("X1", "gather"))["rows_sha"] == v10["INT-C-ft"]["rows_sha_by_mode"]["B"]},
               "X0/linear vs v10 INT-C[linear]": {"chosen": next(r for r in res if (r["condition"], r["seat_eval"]) == ("X0", "linear"))["chosen"] == v10["INT-C[linear]"]["chosen"],
                                                  "rows_sha": next(r for r in res if (r["condition"], r["seat_eval"]) == ("X0", "linear"))["rows_sha"] == v10["INT-C[linear]"]["rows_sha_by_mode"]["B"]}}
        old = load(RUN10.parent.parent / "report" / "p002_south_addition.json")["counts"]
        c = flags["counts"]
        out = {"impl_sha": impl_sha(), "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "unit": "U3", "kind": "posthoc", "conditions": {k: {"changed": sorted(v)} for k, v in EVAL_CONDS.items()}, "seat_evals": list(SEAT_EVALS),
               "candidate_set": {"n": flags["n"], "set_hash": flags["set_hash"]}, "check_counts": c, "base_path": flags["base_path"],
               "matches_v10_posthoc_counts": {"relation_seats12": c["relation_seats12"] == old["west_edge_and_site_at_least_12"], "added_in_south": c["relation_seats12_added_south"] == old["added_in_south"],
                                              "relation_cluster6": c["relation_cluster6"] == old["south_cluster_at_least_6"]},
               "regression_vs_v10": reg, "table": res, "modes_agree_everywhere": all(r["modes_agree"] for r in res),
               "note": "保存した履歴（実際に提示した P002）の上の 1 巡の選び直し。未提示の案への本人役の反応は観測していない。S-act・S-cond・S-net は発話の正解ではなく、読みの違う診断条件"}
        with Pool(min(a.procs, len(EVAL_CONDS))) as pool:
            ctl = pool.map(_u3_control_task, [(c, a.reuse) for c in EVAL_CONDS], chunksize=1)
        x1 = next(c for c in ctl if c["condition"] == "X1")
        v10c = load(RUN10 / "r2b" / "rebuild" / "r2b_INT-C-ft.json")["rounds"]
        out["control_P003_to_P005"] = {
            "purpose": "範囲への追加の依頼がない巡では、規則 add_place を入れても選択と全候補の採点が変わらないこと（P005 は v10 の統合条件の案の再現も兼ねる）",
            "by_condition": {c["condition"]: {rn: {"base": v["base"], "chosen": v["by_mode"]["B"], "ops_text": v["ops_text"], "n_place_goals": len(v["place_goals"]), "same_choice_as_X1": v["by_mode"] == x1["rounds"][rn]["by_mode"],
                                                   "same_all_rows_as_X1": v["rows_sha_by_mode"] == x1["rounds"][rn]["rows_sha_by_mode"]} for rn, v in c["rounds"].items()} for c in ctl},
            "X1_same_as_v10_INT-C-ft": {rn: v["by_mode"] == v10c[rn]["by_mode"] and v["rows_sha_by_mode"] == v10c[rn]["rows_sha_by_mode"] for rn, v in x1["rounds"].items()},
            "all_same_as_X1_where_no_place_goal": all(v["by_mode"] == x1["rounds"][rn]["by_mode"] and v["rows_sha_by_mode"] == x1["rounds"][rn]["rows_sha_by_mode"]
                                                      for c in ctl if c["condition"] in ("S-act", "S-cond", "S-net") for rn, v in c["rounds"].items() if not v["place_goals"]),
            "rounds_with_place_goal": sorted({rn for c in ctl for rn, v in c["rounds"].items() if v["place_goals"]})}
        p = out_path("p002", "p002_summary.json")
        jdump(p, out)
        u.outputs = [str(p.relative_to(OUT11))] + [f"runs/{RUN_ID}/p002/p002_{t[0]}_{t[1]}.json" for t in tasks] + [f"runs/{RUN_ID}/p002/flags_cs0.json"] + [f"runs/{RUN_ID}/p002/control_{c}.json" for c in EVAL_CONDS]
        u.note = f"regression {reg}"
    print(json.dumps(out["check_counts"], ensure_ascii=False))
    print(json.dumps(out["matches_v10_posthoc_counts"]), json.dumps(reg))
    cc = out["control_P003_to_P005"]
    print("control", cc["all_same_as_X1_where_no_place_goal"], cc["rounds_with_place_goal"], cc["X1_same_as_v10_INT-C-ft"], {c: {rn: (v["chosen"], v["n_place_goals"]) for rn, v in d.items()} for c, d in cc["by_condition"].items()})
    for r in res:
        ck = r["checks"]
        print(f"{r['condition']:7s}{r['seat_eval']:7s} {r['chosen']} {r['class']} {r['ops_text']} | 未達 {r['unmet']} F+M {r['total']:.6f} U {r['U']} | 移 {ck['moved']} 縁 {ck['relation']} 南追加 {ck['added_in_south']} 南Δ {ck['south_delta']} 12席 {ck['seats12']} 群 {ck['cluster_south']} 周 {ck.get('loop_clear')} | 同鍵 {r['n_same_key']} ABE {'同' if r['modes_agree'] else '異'}")


# ==================================================================================== U4: 候補生成の拡張（評価は U3 の条件のまま）
BUDGET_X = {"max_candidates": 80000, "max_seconds": 3600.0}


def _cache(name, build):
    """候補集合の作業用の保存（作り直せる。実装の版ごとに別の名前）。"""
    p = CANDS11 / f"{name}_{impl_sha()}.pkl"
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


def spec_B(did="r2B", k=2):
    """CS-B: 基準案（Pk）の公開の配置から作った置き場を足した候補集合の定義。"""
    def build():
        cx = context(did, k)
        st = SW.State.from_json(cx["props"][f"P{k:03d}"]["state"])
        slots, meta = E11.gen_slots(cx["scene"], st)
        return E11.extend_candidates(R.env()["spec"], slots=slots), meta, slots
    return _cache(f"specB_{did}_{k}", build)


def spec_1(did="r2B", k=2):
    """CS1: 生成した置き場（B）と、生成した芝生の形の候補（L。頭打ちの確認用の wide_probe を含む）を足した候補集合の定義。型を限った編集（A）は候補の作り方で足す。"""
    def build():
        sb, meta_b, slots = spec_B(did, k)
        v, meta_l = E11.lawn_variants(public_env())
        rid = meta_l["region"]
        v[rid]["wide_probe"] = {"type": "rect", "x0": 7.0, "z0": 7.0, "x1": 36.0, "z1": 34.0}
        return E11.extend_candidates(R.env()["spec"], variants=v, slots=slots), {"slots": meta_b, "lawn_variants": dict(meta_l, saturation_probe="wide_probe（7〜36 × 7〜34。固定の『中央』より広い人工の形。頭打ちの確認用）")}
    return _cache(f"spec1_{did}_{k}", build)


def spec_L():
    """CS-L: 生成した芝生の形の候補を足した候補集合の定義。頭打ちの確認用に、固定の『中央』より広い形（wide。人工）も 1 つ足す。"""
    def build():
        v, meta = E11.lawn_variants(public_env())
        rid = meta["region"]
        v[rid]["wide_probe"] = {"type": "rect", "x0": 7.0, "z0": 7.0, "x1": 36.0, "z1": 34.0}
        return E11.extend_candidates(R.env()["spec"], variants=v), dict(meta, saturation_probe="wide_probe（7〜36 × 7〜34。固定の『中央』より広い。頭打ちの確認用の人工の形）")
    return _cache("specL", build)


def cs_candidates(kind, did, k, cx, base_state, named):
    """CS-A・CS-B・CS-L の候補（名指しの ID の鍵で重複を除く）。戻り値: (候補, 記録)。"""
    base_id, next_id = f"P{k:03d}", f"P{k + 1:03d}"

    def build():
        t0 = time.time()
        if kind == "A":
            cs0, m0 = V10.named_set(did, base_id, next_id, base_state, cx, named)
            typed, mt = E11.generate_typed(cx["scene"], base_state, f"{next_id}_T", base_id, TARGET, named, seen_identity={c["identity_key"] for c in cs0})
            return cs0 + typed, {"kind": "A", "n_cs0": len(cs0), "typed": mt, "n": len(cs0) + len(typed), "generation_sec": round(time.time() - t0, 1)}
        st = E11.carry_over(base_state, cx["scene"].spec) if kind in ("L", "1") else base_state
        cands, m = MV10.generate_named(cx["scene"], st, f"{next_id}_", None, BUDGET_X, base_id, named)
        meta = {"kind": kind, "n": len(cands), "meta": {kk: m[kk] for kk in ("n_single_ops", "n_combos_enumerated", "excluded", "n_valid", "n_physical_layouts", "n_kept_only_by_named_id", "max_edits", "budget", "truncated", "elapsed_sec")}}
        if kind == "1":                                              # CS1 = 2 編集（形の候補・生成した置き場を含む）＋ 型を限った 3 編集（既存の置き場。A と同じ型）
            typed, mt = E11.generate_typed(cx["scene"], st, f"{next_id}_T", base_id, TARGET, named, seen_identity={c["identity_key"] for c in cands}, slot_filter=lambda s_: not s_.startswith("G"))
            cands = cands + typed
            meta.update(n=len(cands), n_two_edit=len(cands) - len(typed), typed=mt)
        return cands, dict(meta, generation_sec=round(time.time() - t0, 1))
    return _cache(f"cs{kind}_{did}_{k}_{'-'.join(named)}", build)


def _u4_task(args):
    kind, cond, seat, reuse = args
    sub = {"1": "pubenv", "L": "lawn"}.get(kind, "expand")
    p = out_path(sub, f"expand_{kind}_{cond}_{seat}.json")
    if reuse and reusable(p):
        return load(p)["summary"]
    t0 = time.time()
    rules = eval_rules(cond, seat)
    did, k = "r2B", 2
    spec_cs, tag, slot_meta = None, "CS0", None
    if kind == "B":
        spec_cs, slot_meta, _ = spec_B(did, k)
        tag = "CSB"
    if kind == "1":
        spec_cs, slot_meta = spec_1(did, k)
        tag = "CS1"
    if kind == "L":
        spec_cs, slot_meta = spec_L()
        tag = "CSL"
    keep, cmeta = {}, {}

    def cand_fn(base_id, next_id, base_state, cx, named):
        cands, m = cs_candidates(kind, did, k, cx, base_state, named)
        cmeta.update(m)
        return cands, {"source": f"CS-{kind}", "n_physical_layouts": len({c["physical_key"] for c in cands})}

    def hook(mode, r, cands, base_cand, ev, ctx):
        keep[mode] = (r, cands, base_cand, ev, ctx)
        return None
    t1 = time.time()
    rec = run11(did, rules, upto=3, event_source="reinterpret", select_rounds={2}, row_hook=hook, spec_cs=spec_cs, tag=tag, cand_fn=cand_fn)
    t_score = time.time() - t1
    rr = next(x for x in rec["rounds"] if x["round"] == "round2")
    r, cands, base_cand, ev, ctx = keep["B"]
    by = {c["cand_id"]: c for c in cands}
    cx = context(did, k, spec_cs, tag)
    wish = next(w for w in MV10.wishes_from_store(ctx["store"], "P002") if w.get("usable"))
    fp = out_path(sub, f"flags_cs{kind}.json")
    t2 = time.time()
    if fp.exists() and load(fp).get("impl_sha") == impl_sha():
        fl = load(fp)
        flags = fl["flags"]
    else:
        flags, _ = cand_flags(cx, ev, cands, base_cand, wish, with_path=False)
        jdump(fp, {"impl_sha": impl_sha(), "set_hash": rr["candidates"]["set_hash"], "n": len(cands), "counts": flag_counts(flags), "flags": flags, "elapsed_sec": round(time.time() - t2, 1)})
    top = r["rows"][0]
    # CS0 の共通候補の値（同じ条件の U3 の出力と、名指しの ID の位置＋編集の内容の鍵で対応付ける）
    u3 = load(out_path("p002", f"p002_{cond}_{seat}.json"))
    cs0, _ = V10.named_set(did, "P002", "P003", SW.State.from_json(cx["props"]["P002"]["state"]), context(did, k), [TARGET])
    key0 = {E11.common_key(c, [TARGET]): c["cand_id"] for c in cs0}
    keyx = {E11.common_key(c, [TARGET]): c["cand_id"] for c in cands}
    common = sorted(set(key0) & set(keyx))
    joint = lambda f: f["relation"] and f["cluster6"] and f["seats12"]  # noqa: E731
    jrows = [x for x in r["rows"] if joint(flags[x["cand_id"]])]
    path_of = lambda c: {kk: v for kk, v in PA11.evaluate(cx["scene"], c["state"]).items() if kk == "loop_clear"} | {"n_connected": PA11.connect(cx["scene"], c["state"])["n_connected"]}  # noqa: E731
    out = {"impl_sha": impl_sha(), "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "unit": {"1": "U1", "L": "U5"}.get(kind, "U4"), "kind": "posthoc", "candidate_space": kind, "condition": cond, "seat_eval": seat,
           "candidate_set": {"n": len(cands), "set_hash": rr["candidates"]["set_hash"], "n_physical_layouts": len({c["physical_key"] for c in cands}), "generation": cmeta, "slots": slot_meta},
           "by_mode": {m: rr["selection"][m]["chosen"] for m in MODES}, "modes_agree": rr["modes_agree"], "chosen": dict(row_view(r, top, by, base_cand, flags), path=path_of(by[top["cand_id"]])), "ties": tie_info(r),
           "joint_relation_cluster6_seats12": {"n": len(jrows), "best": None if not jrows else dict(row_view(r, jrows[0], by, base_cand, flags, top), path=path_of(by[jrows[0]["cand_id"]])),
                                               "cand_ids": [x["cand_id"] for x in jrows][:60]},
           "common_with_cs0": {"n_cs0": len(key0), "n_common": len(common), "cs0_all_included": len(common) == len(key0)},
           "u3_choice_in_this_space": None, "timing_sec": {"score_and_conditions_3modes": round(t_score, 1), "flags": load(fp).get("elapsed_sec")}, "sec": None}
    # 共通候補の採点の一致（U3 の同じ条件の全候補の採点と比べるため、CS0 だけを同じ文脈で採点し直す）
    pms, og, lv = ctx["pms"], ctx["op_goals"], ctx["levels"]
    fn, _ = CD11.conditions11(cx["scene"], ev, base_cand, ctx["store"], "P002", rules11(**rules), {}, None, cx)
    sub = [by[keyx[kk]] for kk in common]
    r_sub = S10.score10(ev, sub, pms, og, base_cand, V9.sel_settings(), levels=lv, rules=v10_part(rules11(**rules)), base_id="P002", extra_conditions=fn, named_ids=[TARGET])
    cx0 = context(did, k)
    base0 = next(c for c in cs0 if c["n_edits"] == 0)
    fn0, _ = CD11.conditions11(cx0["scene"], cx0["ev"], base0, ctx["store"], "P002", rules11(**rules), {}, None, cx0)
    by0 = {c["cand_id"]: c for c in cs0}
    r0 = S10.score10(cx0["ev"], [by0[key0[kk]] for kk in common], pms, og, base0, V9.sel_settings(), levels=lv, rules=v10_part(rules11(**rules)), base_id="P002", extra_conditions=fn0, named_ids=[TARGET])
    mism = {"features": 0, "unmet": 0, "conditions": 0, "U": 0, "s": 0, "F": 0, "M": 0, "total": 0}
    cview = lambda x: sorted(json.dumps({kk: c_.get(kk) for kk in ("source", "record_kind", "person", "item", "scope_key", "met", "applies", "value")}, ensure_ascii=False, sort_keys=True) for c_ in x["conditions"])  # noqa: E731
    for kk in common:
        a_, b_ = r0["by_id"][key0[kk]], r_sub["by_id"][keyx[kk]]
        mism["features"] += int(B.canonical(by0[key0[kk]]["features"]) != B.canonical(by[keyx[kk]]["features"]))
        mism["unmet"] += int(a_["unmet_total"] != b_["unmet_total"])
        mism["conditions"] += int(cview(a_) != cview(b_))
        mism["U"] += int(any(a_["per_person"][p_]["U"] != b_["per_person"][p_]["U"] for p_ in PERSONS))
        mism["s"] += int(any(a_["per_person"][p_]["s"] != b_["per_person"][p_]["s"] for p_ in PERSONS))
        mism["F"] += int(a_["F"] != b_["F"])
        mism["M"] += int(a_["M"] != b_["M"])
        mism["total"] += int(a_["total"] != b_["total"])
    out["common_with_cs0"].update(mismatches=mism, all_equal=not any(mism.values()),
                                  order_among_common_same=[x["cand_id"] for x in r0["rows"]] == [key0[kk2] for kk2 in sorted(common, key=lambda q: r_sub["rank"][keyx[q]])],
                                  key="名指しの ID の位置を含む配置の鍵＋編集の内容（追加の位置、移動・撤去の ID と行き先、形の切替）")
    cid0 = u3["chosen"]["cand_id"]
    k0 = next((kk for kk, v in key0.items() if v == cid0), None)
    if k0 in keyx:
        x = r["by_id"][keyx[k0]]
        out["u3_choice_in_this_space"] = {"cs0_cand_id": cid0, "cand_id": x["cand_id"], "rank": x["rank"], "unmet": x["unmet_total"], "total": x["total"], "same_as_chosen": x["cand_id"] == top["cand_id"]}
    if kind == "1":                                                  # 固定した尺度を超える値と頭打ち（尺度は変えない）
        norm = cx["norm"]
        sat = {}
        for item, nm in norm.items():
            vals = [(c["features"].get(item), c["cand_id"]) for c in cands if c["features"].get(item) is not None]
            if not vals:
                continue
            over = [v for v in vals if v[0] > nm["hi"] + 1e-9]
            vmax = max(vals)
            sat[item] = {"lo": nm["lo"], "hi": nm["hi"], "n_values": len(vals), "n_above_hi": len(over), "n_at_hi": sum(1 for v in vals if abs(v[0] - nm["hi"]) <= 1e-9), "n_below_lo": sum(1 for v in vals if v[0] < nm["lo"] - 1e-9),
                         "max_value": vmax[0], "max_cand": vmax[1], "normalized_unclipped_at_max": round((vmax[0] - nm["lo"]) / (nm["hi"] - nm["lo"]), 6), "s_at_max": cx["ev"].s_of(vmax[0], item),
                         "saturated": bool(over), "n_above_hi_in_cs0": sum(1 for c in cs0 if c["features"].get(item) is not None and c["features"][item] > nm["hi"] + 1e-9)}
        persons_sat = {}
        for p_ in PERSONS:
            for kk_, ds in top["per_person"][p_]["detail"].items():
                for d in ds:
                    if d.get("value") is None or kk_ not in norm:
                        continue
                    n_cap = sum(1 for x in r["rows"] for d2 in x["per_person"][p_]["detail"].get(kk_, []) if d2.get("scope_key") == d["scope_key"] and d2.get("value") is not None and d2["value"] > norm[kk_]["hi"] + 1e-9)
                    persons_sat[f"{p_}|{kk_}|{d['scope_key']}"] = {"hi": norm[kk_]["hi"], "n_candidates_value_above_hi": n_cap, "chosen_value": d["value"], "chosen_s": d.get("s")}
        out["saturation"] = {"by_site_feature": sat, "by_person_item_scope": persons_sat, "note": "尺度（lo・hi）は公開環境の定義で固定。hi を超えた値の満足度は 1 で頭打ちになり、超えた分は評価に出ない。尺度は変えていない"}
        st1 = E11.carry_over(by0[u3["chosen"]["cand_id"]]["state"], cx["scene"].spec)
        nxt, mn = MV10.generate_named(cx["scene"], st1, "P004_", None, {"max_candidates": 80000, "max_seconds": 3600.0}, "P003", [TARGET])
        b1 = next(c for c in nxt if c["n_edits"] == 0)
        src = by0[u3["chosen"]["cand_id"]]
        r_n = S10.score10(ev, nxt, pms, og, b1, V9.sel_settings(), levels=lv, rules=v10_part(rules11(**rules)), base_id="P002", extra_conditions=None, named_ids=[TARGET])
        out["carry_over"] = {"from": {"space": "CS0", "cand_id": src["cand_id"], "ops_text": ops_text(src)}, "to_space": "CS1", "base_physical_key_same": b1["physical_key"] == src["physical_key"],
                             "base_identity_key_same": b1["identity_key"] == MV9.identity_key(src["state"], [TARGET]), "base_features_same": B.canonical(b1["features"]) == B.canonical(src["features"]),
                             "n_candidates_next": len(nxt), "n_using_generated_slot": sum(1 for c in nxt if any(str(o.get("slot", "")).startswith("G") for o in c["ops"])),
                             "n_using_generated_variant": sum(1 for c in nxt if any(o["op"] == "set_region_variant" and (str(o.get("variant", "")).startswith("g") or o.get("variant") == "wide_probe") for o in c["ops"])),
                             "generation": {kk: mn[kk] for kk in ("n_single_ops", "n_valid", "truncated", "elapsed_sec")}, "scoring_passes": len(r_n["rows"]) == len(nxt), "top_next": r_n["rows"][0]["cand_id"],
                             "note": "CS0 で選ばれた案（今回の選び直しの案。実際に提示された P003 ではない）の配置に、CS1 の形の候補を持たせて次巡の基準案にし、候補生成と採点が通ることを確かめた。採点は round2 の記録のまま（経路の確認）"}
    out["sec"] = round(time.time() - t0, 1)
    out["summary"] = {"space": kind, "condition": cond, "seat_eval": seat, "n": len(cands), "n_physical": out["candidate_set"]["n_physical_layouts"], "chosen": top["cand_id"], "ops_text": out["chosen"]["ops_text"], "class": out["chosen"]["class"],
                      "n_edits": top["n_edits"], "unmet": top["unmet_total"], "F": top["F"], "M": top["M"], "total": top["total"], "U": out["chosen"]["U"], "checks": out["chosen"]["checks"], "path": out["chosen"]["path"],
                      "n_joint": len(jrows), "joint_best": None if not jrows else {kk: out["joint_relation_cluster6_seats12"]["best"][kk] for kk in ("cand_id", "rank", "ops_text", "unmet", "total", "U", "path")},
                      "common_all_equal": out["common_with_cs0"]["all_equal"], "n_common": len(common), "cs0_all_included": out["common_with_cs0"]["cs0_all_included"], "changed_from_cs0": top["cand_id"] != (keyx.get(k0) if k0 else None),
                      "u3_choice_rank_here": None if out["u3_choice_in_this_space"] is None else out["u3_choice_in_this_space"]["rank"], "modes_agree": rr["modes_agree"], "n_same_key": out["ties"]["n_same_key_as_chosen"],
                      "set_hash": rr["candidates"]["set_hash"], "timing_sec": out["timing_sec"], "generation": cmeta, "sec": out["sec"]}
    jdump(p, out)
    return out["summary"]


def cmd_u4_expand(a):
    from multiprocessing import Pool
    res = []
    with Unit("U4_expansion", "python analysis/spatial_step2_pw_v11.py u4_expand --reuse", {"dialogue": "r2B", "base": "P002", "evaluation": "U3 の 5 条件 × 2 通り（固定）", "spaces": ["A: 対象の移動 1＋増設 2（既存の置き場）", "B: 生成した置き場で 2 編集"]}) as u:
        for kind in ("A", "B"):
            tasks = [(kind, c, s, a.reuse) for c in EVAL_CONDS for s in SEAT_EVALS]
            first = _u4_task(tasks[0])                             # 候補集合と判定の表を先に 1 回作る
            with Pool(min(a.procs, len(tasks) - 1)) as pool:
                res += [first] + pool.map(_u4_task, tasks[1:], chunksize=1)
        fl = {k_: load(out_path("expand", f"flags_cs{k_}.json")) for k_ in ("A", "B")}
        sb = spec_B()
        out = {"impl_sha": impl_sha(), "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "unit": "U4", "kind": "posthoc", "evaluation_fixed": "U3 の 5 条件 × 席の評価 2 通りをそのまま使った",
               "spaces": {"A": {"definition": "CS0（名指し 5,479 件）＋ 型を限った 3 編集（対象の移動 1 件＋増設 2 件。既存の置き場 35）", "check_counts": fl["A"]["counts"], "generation": next(r["generation"] for r in res if r["space"] == "A")},
                          "B": {"definition": "生成した置き場（芝生の各辺の外側・各ベンチの東西南北）を足し、2 編集のまま列挙", "slots": sb[1], "slot_list": [{kk: s_[kk] for kk in ("id", "x", "z", "yaw_deg", "family")} for s_ in sb[2]],
                                "check_counts": fl["B"]["counts"], "generation": next(r["generation"] for r in res if r["space"] == "B")}},
               "table": res, "common_candidates_all_equal": all(r["common_all_equal"] for r in res), "cs0_included_everywhere": all(r["cs0_all_included"] for r in res), "modes_agree_everywhere": all(r["modes_agree"] for r in res),
               "note": "保存した履歴（P002）の上の 1 巡の選び直し。評価は U3 と同じで、候補集合だけを替えた。候補集合にないことは物理的な不可能を意味しない。A は 3 編集（編集費用 0.0003）、B は 2 編集"}
        p = out_path("expand", "expand_summary.json")
        jdump(p, out)
        u.outputs = [str(p.relative_to(OUT11))] + [f"runs/{RUN_ID}/expand/expand_{r['space']}_{r['condition']}_{r['seat_eval']}.json" for r in res] + [f"runs/{RUN_ID}/expand/flags_csA.json", f"runs/{RUN_ID}/expand/flags_csB.json"]
    for k_ in ("A", "B"):
        c = fl[k_]["counts"]
        print(k_, {kk: c[kk] for kk in ("n", "relation", "relation_seats12", "relation_seats12_added_south", "relation_seats12_south_up", "relation_cluster6", "relation_cluster6_seats12", "moved_cluster6_seats12")}, out["spaces"][k_]["generation"])
    for r in res:
        ck = r["checks"]
        print(f"{r['space']} {r['condition']:7s}{r['seat_eval']:7s} {r['chosen']} {r['ops_text']} | 編 {r['n_edits']} 未達 {r['unmet']} F+M {r['total']:.6f} U3={r['U']['G3']:.2f} | 縁 {ck['relation']} 南Δ {ck['south_delta']} 群 {ck['cluster_south']} 周 {r['path']['loop_clear']} | 同時 {r['n_joint']} | 共通一致 {r['common_all_equal']} CS0替 {r['changed_from_cs0']} {r['sec']}s")


# ==================================================================================== U1: 公開環境の固定と CS0 ⊂ CS1
def _u1_reg_task(name):
    rules = {} if name == "V6" else INT_C
    sha = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        sha[(ctx["round"], mode)] = V10.rows_sha(r)
        return None
    t0 = time.time()
    rec = run11("r2B", rules, upto=6, event_source="reinterpret", select_rounds={2, 3, 4, 5}, row_hook=hook)
    saved = load(RUN10 / "r2b" / "rebuild" / f"r2b_{V10._e9_fn(name)}.json")["rounds"]
    rows = {}
    for rr in rec["rounds"]:
        if not rr.get("selection") or rr["round"] not in saved:
            continue
        sv = saved[rr["round"]]
        rows[rr["round"]] = {"base": rr["base"], "chosen_by_mode": {m: rr["selection"][m]["chosen"] for m in MODES}, "same_choice": all(rr["selection"][m]["chosen"] == sv["by_mode"][m] for m in MODES),
                             "same_all_rows": all(sha[(rr["round"], m)] == sv["rows_sha_by_mode"][m] for m in MODES), "same_candidate_set": rr["candidates"]["set_hash"] == sv["set_hash"], "n_candidates": rr["candidates"]["n"]}
    return {"condition": name, "v10_equivalent_rules": rec.get("v10_equivalent_rules"), "rounds": rows, "all_equal": len(rows) == 4 and all(v["same_choice"] and v["same_all_rows"] and v["same_candidate_set"] for v in rows.values()),
            "sec": round(time.time() - t0, 1)}


def cmd_u1_env(a):
    from multiprocessing import Pool
    with Unit("U1_env", "python analysis/spatial_step2_pw_v11.py u1_env --reuse", {"dialogue": "r2B", "base": "P002", "CS0": "a0994e5864b09735", "CS1": "CS0 ＋ 生成した置き場 ＋ 生成した芝生の形 ＋ 型を限った 3 編集"}) as u:
        env = public_env()
        layers = env.layers()
        jdump(out_path("pubenv", "env_definition.json"), {"impl_sha": impl_sha(), "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "unit": "U1", "layers": layers})
        with Pool(2) as pool:
            reg = pool.map(_u1_reg_task, ["V6", "INT-C"], chunksize=1)
        s1, m1 = spec_1()
        chk = env.check_candidate_spec(s1)
        c0, c1 = context("r2B", 2), context("r2B", 2, s1, "CS1")
        st0 = SW.State.from_json(c0["props"]["P002"]["state"])
        meas = {"P002": {"event_area_site": c0["props"]["P002"]["features"]["event_area"], "event_area@中央": c0["ev"].value(c0["props"]["P002"], "event_area", {"kind": "geographic", "label": "中央", "basis": env.scopes["中央"]["basis"]}),
                         "center_space": E11.center_space(c0["scene"], st0)}}
        for vname in ("none", "small", "mid", "large", "octagon"):
            stv, _ = SW.apply_edits(c0["scene"], st0, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": vname}])
            fv = c0["scene"].features(stv)
            fv.pop("_masks", None)
            cv = {"cand_id": f"v_{vname}", "state": stv.to_json(), "features": fv}
            meas[f"P002+lawn={vname}"] = {"lawn_area": fv["lawn_area"], "event_area_site": fv["event_area"], "event_area@中央": c0["ev"].value(cv, "event_area", {"kind": "geographic", "label": "中央", "basis": env.scopes["中央"]["basis"]}),
                                          "center_space": E11.center_space(c0["scene"], stv)}
        env_same = {"fingerprint_same": c0["env"]["fingerprint"] == c1["env"]["fingerprint"], "scopes_same": B.canonical(c0["env"]["scopes_used"]) == B.canonical(c1["env"]["scopes_used"]),
                    "norm_same": B.canonical(c0["env"]["norm_used"]) == B.canonical(c1["env"]["norm_used"]), "surface_layers_same": B.canonical(c0["surface"]) == B.canonical(c1["surface"]),
                    "tie_rule_same": V9.sel_settings().get("tie_rule"), "candidate_spec_check": chk,
                    "scopes_if_recomputed_from_CS1_would_differ": B.canonical(c1["env"]["scopes_recomputed_from_candidate_spec"]) != B.canonical(c1["env"]["scopes_used"]),
                    "center_if_recomputed": c1["env"]["scopes_recomputed_from_candidate_spec"].get("中央"), "center_fixed": c1["env"]["scopes_used"].get("中央")}
        cs0, _ = V10.named_set("r2B", "P002", "P003", st0, c0, [TARGET])
        cs_vals = {}
        for c in cs0:
            if c["physical_key"] not in cs_vals:
                cs_vals[c["physical_key"]] = E11.center_space(c0["scene"], c["state"])["area_m2"]
        cen = {"kind": "geographic", "label": "中央", "basis": env.scopes["中央"]["basis"]}
        ev_c = [c0["ev"].value(c, "event_area", cen) for c in cs0]
        cs_c = [cs_vals[c["physical_key"]] for c in cs0]
        reading = {"candidate_set": "CS0（5,479 件）", "stated_level": "G3 の最低水準: 中央のイベントに使える広さ 1,000 m² 以上（公開発話。範囲は『中央』と読まれている）",
                   "event_area@中央": {"min": min(ev_c), "max": max(ev_c), "n_at_least_1000": sum(1 for v in ev_c if v >= 1000 - 1e-9), "scope_rect_area_m2": 729.0},
                   "center_space": {"min": min(cs_c), "max": max(cs_c), "n_at_least_1000": sum(1 for v in cs_c if v >= 1000 - 1e-9), "n_zero_center_not_usable": sum(1 for v in cs_c if v == 0.0)},
                   "note": "固定の『中央』で切ったイベント面積は、範囲の面積 729 m² を超えないので、1,000 m² 以上は全候補で未達になる。中心を含む連結空間で数えた時に 1,000 m² 以上になる候補の件数は center_space.n_at_least_1000 のとおり"
                           "（全候補で同じ判定なら、どちらの測定量でも、この最低水準は候補の順位を変えない）。どちらの測定量が発話の意味かは確定していない。今回は希望の範囲を読み替えず、二つの測定量を別に記録しただけで、選択には使っていない"}
        reading["same_verdict_for_all_candidates"] = {"event_area@中央": reading["event_area@中央"]["n_at_least_1000"] in (0, len(cs0)), "center_space": reading["center_space"]["n_at_least_1000"] in (0, len(cs0))}
        res = [_u4_task(("1", c, "gather", a.reuse)) for c in ("X0", "S-act")]
        full = {c: load(out_path("pubenv", f"expand_1_{c}_gather.json")) for c in ("X0", "S-act")}
        out = {"impl_sha": impl_sha(), "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "unit": "U1", "kind": "artificial と reproduction と posthoc", "env_definition_file": f"runs/{RUN_ID}/pubenv/env_definition.json",
               "regression_vs_v10_saved": reg, "regression_all_equal": all(r["all_equal"] for r in reg), "CS1": {"definition": "CS0 ＋ 生成した置き場（B）＋ 生成した芝生の形（L。人工の wide_probe を含む）＋ 型を限った 3 編集（A。既存の置き場）", "generation": m1,
                                                                                                         "n": res[0]["n"], "n_physical": res[0]["n_physical"], "set_hash": res[0]["set_hash"]},
               "env_same_in_CS0_and_CS1": env_same, "two_measures": {"definition": layers["center_space"], "values": meas, "level_reading_counts": reading},
               "common_candidates": {c: full[c]["common_with_cs0"] for c in full}, "saturation": full["X0"]["saturation"], "carry_over": {c: full[c]["carry_over"] for c in full},
               "selection": res, "note": "CS1 の選択は保存した履歴（P002）の上の 1 巡の選び直し。wide_probe は頭打ちの確認用の人工の形で、採用する候補ではない"}
        p = out_path("pubenv", "u1_summary.json")
        jdump(p, out)
        u.outputs = [str(p.relative_to(OUT11)), f"runs/{RUN_ID}/pubenv/env_definition.json", f"runs/{RUN_ID}/pubenv/flags_cs1.json"] + [f"runs/{RUN_ID}/pubenv/expand_1_{c}_gather.json" for c in full]
    print("regression", [(r["condition"], r["all_equal"], r["sec"]) for r in reg])
    print("env", {k_: v for k_, v in env_same.items() if k_ not in ("candidate_spec_check", "center_if_recomputed", "center_fixed")}, chk["ok"], len(chk["added_slots"]), {k_: len(v) for k_, v in chk["added_variants"].items()})
    print("measures", json.dumps({k_: v for k_, v in reading.items() if k_ in ("event_area@中央", "center_space")}, ensure_ascii=False))
    for r in res:
        print(r["space"], r["condition"], r["n"], r["chosen"], r["ops_text"], "未達", r["unmet"], "F+M", r["total"], "共通一致", r["common_all_equal"], "CS0含む", r["cs0_all_included"], r["sec"], "s")
    print("saturation", json.dumps(out["saturation"]["by_site_feature"], ensure_ascii=False)[:1200])
    print("carry", json.dumps(out["carry_over"]["X0"], ensure_ascii=False)[:700])


def cmd_progress(a):
    if not PROGRESS.exists():
        print("progress.json がまだない（どの単位も未実施）")
        return
    d = load(PROGRESS)
    cur = impl_sha()
    for k, u in d["units"].items():
        print(f"{k:22s} {u['status']:8s} {u.get('elapsed_sec', '')!s:>7} 秒  版 {'同' if u.get('impl_sha') == cur else '違（再計算が要る）'}  再開: {u.get('resume_command')}")
        for x in u.get("remaining") or []:
            print("     残:", x)


COMMANDS = {"u1_env": cmd_u1_env, "u3_p002": cmd_u3_p002, "u4_expand": cmd_u4_expand, "progress": cmd_progress}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=5)
    ap.add_argument("--reuse", action="store_true")
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
