"""pw-dev-v29 V29-2: v28 の保存履歴から候補集合を復元し、生の物理量を全候補で 1 回だけ測って保存する（D0〜D3 と再要求の改善機会で共有する）。無送信。v28 の保存物・コードは読むだけ。

  python analysis/spatial_step2_pw_v29_measure.py probe <反復> <k> <full|raw>  … 小さい標本（結果は保存しない）
  python analysis/spatial_step2_pw_v29_measure.py one <反復> <k> <full|raw> [並列数] … 1 時点。full は v28 の採点（規則②）もそのまま計算し、保存済みの採点表と全候補・全列で照合する（D0）
  python analysis/spatial_step2_pw_v29_measure.py all                          … 4 時点（full）と、改善機会のための P001・P003〜P007（raw）
測る対象（項目・範囲）は採点の結果に依存しない固定の一覧（PAIRS）。値は評価器の戻り値のままで、満足度から逆算しない。
"""
import json
import lzma
import os
import sys
import time
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import numpy as np  # noqa: E402
import spatial_step2_pw_v28_sim as SM  # noqa: E402  読むだけ
from plaza_backend.consensus_w9 import meaning9 as M9  # noqa: E402
from plaza_backend.consensus_w28 import downstream28 as D28  # noqa: E402
from plaza_backend.consensus_w28 import match28 as MT28  # noqa: E402

sys.argv = _A
RUN28 = SM.M.OUT28 / "runs" / "nd28-main-20261223a"
OUT = SM.M.OUT28.parent / "v29" / "runs" / "pw-v29-20261224a" / "v2" / "measure"
SITE, G = None, lambda lab: {"kind": "geographic", "label": lab}  # noqa: E731
LAWN = {"kind": "use_region", "region_ids": ["R_lawn_c"]}
# (名前, 項目, 範囲)。範囲の呼び名: site＝敷地全体、geo:＝固定した地理的範囲、use:R_lawn_c＝中央の可変用途領域
PAIRS = [("lawn_area|site", "lawn_area", SITE), ("lawn_area|use:R_lawn_c", "lawn_area", LAWN), ("surf_lawn|geo:中央", "surf_lawn", G("中央")),
         ("surf_paved|site", "surf_paved", SITE), ("surf_paved|geo:中央", "surf_paved", G("中央")), ("surf_paved|geo:南", "surf_paved", G("南")), ("surf_paved|geo:トイレ周辺", "surf_paved", G("トイレ周辺")),
         ("event_area|site", "event_area", SITE), ("event_area|geo:中央", "event_area", G("中央")), ("event_area|geo:東", "event_area", G("東")),
         ("seats|site", "seats", SITE), ("seats|geo:南", "seats", G("南")), ("bench_count|site", "bench_count", SITE),
         ("rest_seats|site", "rest_seats", SITE), ("rest_seats|geo:西", "rest_seats", G("西")), ("rest_seats|geo:北", "rest_seats", G("北")), ("rest_seats|geo:南", "rest_seats", G("南")),
         ("planted_trees|site", "planted_trees", SITE), ("planted_trees|geo:西", "planted_trees", G("西")), ("planted_trees|geo:南", "planted_trees", G("南")), ("trees_preserved|geo:外周", "trees_preserved", G("外周")),
         ("seats_near_planted|site", "seats_near_planted", SITE), ("seats_near_planted|geo:西", "seats_near_planted", G("西")), ("seats_near_existing|site", "seats_near_existing", SITE), ("seats_near_existing|geo:東", "seats_near_existing", G("東")),
         ("seats_near_any_tree|site", "seats_near_any_tree", SITE), ("seats_near_any_tree|geo:西", "seats_near_any_tree", G("西")),
         ("table_count|site", "table_count", SITE), ("social_spots|site", "social_spots", SITE), ("social_spots|geo:南", "social_spots", G("南")),
         ("route_center_reach|site", "route_center_reach", SITE), ("route_center_through|site", "route_center_through", SITE), ("route_center_through_paved|site", "route_center_through_paved", SITE)]


class Done(Exception):
    pass


def state_of(r):
    return json.loads((RUN28 / f"states/N1x5_r{r}_B_state.json").read_text(encoding="utf-8"))


def outs_of(st, k):
    """第 k 案の選択の時点までの応答だけ（未来の発話を渡さない）。"""
    rd = {u["utterance_id"]: u["round"] for u in st["utterances"]}
    return {u: v["raw"] for u, v in st["iprime"].items() if v.get("raw") and rd[u] < k}


def s_or_none(ev, v, it):
    try:
        return float(ev.s_of(v, it))
    except KeyError:
        return None                                          # 尺度のない項目（bench_count）


def measure(ev, cands, base_cand):
    M = np.full((len(cands), len(PAIRS)), np.nan)
    base = [ev.value(base_cand, item, sc) for _, item, sc in PAIRS]
    for i, c in enumerate(cands):
        for j, (_, item, sc) in enumerate(PAIRS):
            v = ev.value(c, item, sc)
            if v is not None:
                M[i, j] = v
    return M, base


def _child(i, n, mode, args, part):
    """分割した一片（候補 i::n）。評価器は複製先で別々に動く。値は候補ごとに独立なので、分割は結果に影響しない（順位と同点の順だけは、まとめた後に全体で付ける）。"""
    ev, cands, pms, og, base_cand, settings, kw, f0, persons, meta = args
    cs = cands[i::n]
    t = time.time()
    M, base = measure(ev, cs, base_cand)
    t1 = time.time()
    np.savez(str(part) + f".{i}.npz", M=M)
    out = {"base": base, "sec_measure": t1 - t}
    if mode == "full":
        r = f0(ev, cs, pms, og, base_cand, settings, **kw)
        tb = MT28.table_row28("B", r, cs, meta, persons)
        out["table"] = {"rows": tb["rows"], "extra": tb["table28"]["extra"], "conditions": tb["table28"]["conditions"], "weights": tb["weights"], "items": tb["items"]}
        out["tie_key"] = {x["cand_id"]: list(x["tie_key"]) for x in r["rows"]}
        out["sec_score"] = time.time() - t1
    (part.parent / f"{part.name}.{i}.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")


def run_one(r, k, mode, n_proc=8, limit=None):
    """候補の復元は v28 の処理をそのまま通す（履歴は第 k 案の選択の時点まで）。採点の入口で止め、分割して測る。"""
    import multiprocessing as mp
    st, tag = state_of(r), f"r{r}_P{k:03d}"
    outs, box = outs_of(st, k), {}
    f0, S0 = D28.PL28.SL28.score28, time.time()

    def hook(ev, cands, pms, og, base_cand, settings, **kw):
        cs = cands if limit is None else cands[:: max(1, len(cands) // limit)]
        box.update(cands=cs, base_cand=base_cand, sec_cands=round(time.time() - S0, 1), norm={it: s_or_none(ev, 1e9, it) for it in sorted({p[1] for p in PAIRS})}, unit_s={it: s_or_none(ev, 1.0, it) for it in sorted({p[1] for p in PAIRS})},
                   scopes={q: {a: b for a, b in v.items() if not a.startswith("_")} for q, v in ev.scopes.items()})
        print(tag, "candidates", len(cs), box["sec_cands"], "s", flush=True)
        part = OUT / "parts" / tag
        part.parent.mkdir(parents=True, exist_ok=True)
        meta = {"base_id": f"P{k - 1:03d}", "next_id": f"P{k:03d}", "named_ids": kw.get("named_ids") or [], "pms": pms, "given_key": None, "given_identity_key": None, "round": f"round{k - 1}", "persons": SM.PERSONS, "store": None, "scene": None, "op_goals": og, "levels": kw.get("levels")}
        args = (ev, cs, pms, og, base_cand, settings, kw, f0, SM.PERSONS, meta)
        ctx = mp.get_context("fork")
        ps = [ctx.Process(target=_child, args=(i, n_proc, mode, args, part)) for i in range(n_proc)]
        t1 = time.time()
        [p.start() for p in ps]
        [p.join() for p in ps]
        if any(p.exitcode for p in ps):
            raise SystemExit(f"{tag}: 分割した計算が失敗した {[p.exitcode for p in ps]}")
        box["sec_parallel"] = round(time.time() - t1, 1)
        box["parts"] = [json.loads((part.parent / f"{part.name}.{i}.json").read_text(encoding="utf-8")) for i in range(n_proc)]
        M = np.full((len(cs), len(PAIRS)), np.nan)
        for i in range(n_proc):
            M[i::n_proc] = np.load(str(part) + f".{i}.npz")["M"]
        box["M"], box["base"] = M, box["parts"][0]["base"]
        raise Done()
    D28.PL28.SL28.score28 = hook
    E = SM.EN.env21("CS2")
    try:
        D28.run_downstream28(E, SM.EN.KB.INT12, st, outs, upto=k - 1, select=True, rules26=SM.RULES26, rules28=SM.RULES28, selection_rule="2")
    except Done:
        pass
    finally:
        D28.PL28.SL28.score28 = f0
    return st, f"N1x5_r{r}", f"P{k:03d}", box


def compare_d0(old, box):
    """分割して計算した v28 の採点を、保存済みの表と全候補・全列で比べる。順位は選択鍵（幾何・未達数・F+M・編集数・同点の鍵）で全体を並べ直して付ける。"""
    rows, extra, tk = {}, {}, {}
    for p in box["parts"]:
        rows.update(p["table"]["rows"])
        extra.update(p["table"]["extra"])
        tk.update(p["tie_key"])
    od = {c["cand_id"]: c["order"] for c in box["cands"]}
    ne = {c["cand_id"]: c["n_edits"] for c in box["cands"]}
    tie = {c: i for i, c in enumerate(sorted(rows, key=lambda c: (ne[c], tuple(tk[c]), od[c])))}
    order = sorted(rows, key=lambda c: (rows[c][0] > 0, rows[c][1], rows[c][2], ne[c], tuple(tk[c])))
    rank = {c: i + 1 for i, c in enumerate(order)}
    cols = {"geom": 0, "unmet": 1, "total": 2, "n_edits": 3, "U_X": 5, "U_Y": 6, "s_X": 7, "s_Y": 8}
    diff = {q: sum(1 for c in old["rows"] if json.loads(json.dumps(rows[c][j])) != old["rows"][c][j]) for q, j in cols.items()}
    ex_cols = {"unmet_rule1": 0, "unmet_rule2": 1, "unmet_auto_floor": 2, "F": 3, "M": 4, "met": 6, "ops": 7}
    diff.update({q: sum(1 for c in old["rows"] if json.loads(json.dumps(extra[c][j])) != old["table28"]["extra"][c][j]) for q, j in ex_cols.items()})
    diff["rank"] = sum(1 for c in old["rows"] if rank[c] != old["rows"][c][4])
    diff["tie_rank"] = sum(1 for c in old["rows"] if tie[c] != old["table28"]["extra"][c][5])
    pw = box["parts"][0]["table"]
    return {"first": order[0], "saved_first": old["chosen"], "first_same": order[0] == old["chosen"], "n_diff_by_column": diff, "all_same": not any(diff.values()), "weights_same": json.loads(json.dumps(pw["weights"])) == old["weights"], "conditions_same": json.loads(json.dumps(pw["conditions"])) == old["table28"]["conditions"],
            "top5": order[:5]}


def save_one(r, k, mode, n_proc=8):
    t0 = time.time()
    p = OUT / f"r{r}_P{k:03d}.npz"
    if p.exists():
        print(p.name, "exists", flush=True)
        return
    st, d, nid, box = run_one(r, k, mode, n_proc)
    old = MT28.load28(RUN28, d, "B", nid)
    c0 = box["cands"]
    ids, ph = [c["cand_id"] for c in c0], [c["physical_key"] for c in c0]
    ops = [["|".join(str(o[q]) for q in MT28.OPK if o.get(q) is not None) for o in c["ops"]] for c in c0]
    chosen = next(x["cand_id"] for x in st["proposals"] if x["proposal_id"] == nid)
    key_chosen = next(x["state_key"] for x in st["proposals"] if x["proposal_id"] == nid) if any("state_key" in x for x in st["proposals"]) else None
    chk = {"n": len(ids), "n_saved_table": len(old["rows"]), "same_cand_ids": sorted(ids) == sorted(old["rows"]), "same_ops": all(old["table28"]["extra"][i][7] == o for i, o in zip(ids, ops)), "saved_chosen": old["chosen"], "state_chosen": chosen, "state_key": key_chosen,
           "same_physical_keys": dict(zip(ids, ph)) == old["phys"] if isinstance(old.get("phys"), dict) else (sorted(ph) == sorted(old["phys"]) if isinstance(old.get("phys"), list) else None)}
    if mode == "full":
        chk["d0"] = compare_d0(old, box)
    tie = [[c.get("change", {}).get("objects_changed", c["n_edits"]), c.get("change", {}).get("move_distance_m", 0.0), c.get("change", {}).get("region_area_change_m2", 0.0)] for c in c0]
    ic = ids.index(chosen)
    np.savez_compressed(p, M=box["M"], n_edits=np.array([c["n_edits"] for c in c0]), order=np.array([c["order"] for c in c0]), geom=np.array([len(c["features"].get("geometry_violations") or []) for c in c0]), tie=np.array(tie, dtype=float))
    with lzma.open(OUT / f"r{r}_{nid}_cands.json.xz", "wt", encoding="utf-8", preset=2) as f:
        json.dump({"cand_id": ids, "physical_key": ph, "ops": ops}, f, ensure_ascii=False)
    meta = {"dialogue": d, "next_id": nid, "mode": mode, "pairs": [[a, b, sc] for a, b, sc in PAIRS], "base_values": box["base"], "base_cand_id": box["base_cand"]["cand_id"], "chosen_values": [None if np.isnan(x) else float(x) for x in box["M"][ic]], "s_at_1e9": box["norm"], "s_at_1": box["unit_s"], "scopes": box["scopes"], "check": chk,
            "sec": {"total": round(time.time() - t0, 1), "cands": box["sec_cands"], "parallel": box["sec_parallel"], "n_proc": n_proc}, "env_disabled": os.environ.get("PLAZA_API_DISABLED"), "label": "v28 の結果を見た後の事後診断"}
    (OUT / f"r{r}_{nid}_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for x in (OUT / "parts").glob(f"r{r}_{nid}.*"):
        x.unlink()                                          # 自分が作った分割の一時ファイル
    print(json.dumps({"tag": f"r{r}_{nid}", **{q: v for q, v in chk.items()}, "sec": meta["sec"]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "one":
        save_one(int(a[1]), int(a[2]), a[3], int(a[4]) if len(a) > 4 else 8)
    elif a and a[0] == "probe":
        st, d, nid, box = run_one(int(a[1]), int(a[2]), a[3], 2, 40)
        print(len(box["cands"]), box["sec_parallel"], [p.get("sec_score") for p in box["parts"]], box["base"])
        for x in (OUT / "parts").glob(f"r{a[1]}_{nid}.*"):
            x.unlink()
    elif a and a[0] == "all":
        for r_, k_, m_ in [(1, 2, "full"), (2, 2, "full"), (1, 8, "full"), (2, 8, "full")] + [(r, k, "raw") for k in (1, 7, 6, 5, 4, 3) for r in (1, 2)]:
            os.spawnv(os.P_WAIT, sys.executable, [sys.executable, __file__, "one", str(r_), str(k_), m_, "8"])
    else:
        raise SystemExit(__doc__)
