"""pw-dev-v29 の補足: 残った要求に応える候補が、保存済みの採点表にあったかを数える（事後の集計。送信しない。私的な順位は使わない）。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_gaps.py <実行の保存先> <対話>
出力は runs/pw-v29-20261224a/v6/gaps_<対話>.json。候補の数は幾何の条件を満たすものだけ。順位は記録した採点の順位。
東・西は x=21.25、南・北は z=20.75 で分けた敷地の半分（採点の定義と同じ）。1 回の選択の候補の有無だけで、複数の案をかけて実現できるかは分からない。
"""
import json
import math
import os
import sys
from collections import Counter
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import numpy as np  # noqa: E402
import spatial_step2_pw_v29_lib as M  # noqa: E402
import spatial_step2_pw_v29_rsens as RS  # noqa: E402
import spatial_step2_pw_v29_sim as SM  # noqa: E402
from plaza_backend.consensus_w29 import match29 as MT  # noqa: E402

XM, ZM = 21.25, 20.75


def objs(o):
    if isinstance(o, dict):
        if isinstance(o.get("objects"), list):
            return o["objects"]
        for v in o.values():
            r = objs(v)
            if r:
                return r
    return None


def name(x):
    return x.get("variant") or f"{x['op']}:{x.get('type') or x.get('id')}@{x.get('slot') or ''}"


def grp(a, m, js):
    js = list(js)
    if not js:
        return {"n": 0}
    b = min(js, key=lambda j: a["rank"][j])
    return {"n": len(js), "best_rank": int(a["rank"][b]), "best_total": round(float(a["total"][b]), 9), "best_ops": [name(x) for x in m["ops"][b]]}


def one(run_dir, d, st, n):
    p = st["proposals"][n]
    k = p["proposal_id"]
    a, m = MT.load29(run_dir, d, "B", k)
    ok = np.where(a["geom"] == 0)[0]
    has = lambda j, f: any(f(x) for x in m["ops"][j])  # noqa: E731
    i = m["cand_id"].index(p["cand_id"])
    v = st["support_trace"][k]["selection29"]["B"]
    out = {"proposal_id": k, "n_candidates": len(m["ops"]), "n_geom_ok": int(len(ok)), "chosen": {"cand_id": p["cand_id"], "rank": int(a["rank"][i]), "total": round(float(a["total"][i]), 9), "ops": [name(x) for x in m["ops"][i]]},
           "first_without_adjustment": v["first_without_adjustment"], "changed_by_adjustment": v["first_without_adjustment"] is not None and v["first_without_adjustment"] != v["chosen"]}
    # 舗装の形: 候補数と、その候補の舗装の測定値（公開の項目。幅 6 m 以上だけを数える）
    pave = {}
    for q in ("toilet_surround", "south_path"):
        js = [j for j in ok if has(j, lambda x: x.get("variant") == q)]
        pave[q] = grp(a, m, js) | {"surf_paved_values": {c[4:]: sorted({float(a[c][j]) for j in js}) for c in a if c.startswith("col:surf_paved")}}
    pave["n_shapes_max_per_candidate"] = max(sum(x.get("id") == "R_pave" for x in m["ops"][j]) for j in ok)
    S, r = a.get("col:surf_paved|geo:中央"), a.get("col:route_center_through_paved|site")
    if S is not None and r is not None:
        pave["center_paved_and_route"] = int(((S[ok] > 1) & (r[ok] > 0)).sum())
        pave["center_paved"], pave["route"] = int((S[ok] > 1).sum()), int((r[ok] > 0).sum())
    out["pave"] = pave
    # 芝生: 舗装の形を替えない候補だけで、芝生の形と面積
    c = "col:lawn_area|use:R_lawn_c"
    if c in a:
        js = [j for j in ok if has(j, lambda x: x.get("id") == "R_lawn_c") and not has(j, lambda x: x.get("id") == "R_pave")]
        out["lawn_changed_pave_kept"] = {"n": len(js), "variants": sorted({x["variant"] for j in js for x in m["ops"][j] if x.get("id") == "R_lawn_c"}), "max_area": max((float(a[c][j]) for j in js), default=None)}
    # 机: 置ける位置と、南の既存のベンチから 3 m 以内に置ける候補
    T = [j for j in ok if has(j, lambda x: x.get("type") == "table")]
    pos = Counter((x["slot"], round(x["x"], 2), round(x["z"], 2)) for j in T for x in m["ops"][j] if x.get("type") == "table")
    base = objs(st["proposals"][n - 1]) if n else []
    ben = [(b["id"], b["x"], b["z"]) for b in base or [] if b["type"] == "bench"]
    south = [b for b in ben if b[2] < 10]
    near = lambda x: x.get("type") == "table" and any(math.hypot(x["x"] - b[1], x["z"] - b[2]) <= 3 for b in south)  # noqa: E731
    out["table"] = {"n": len(T), "positions": sorted([list(q) + [c_] for q, c_ in pos.items()]), "base_benches": [list(b) for b in ben], "south_edge_benches_z_lt_10": [b[0] for b in south], "within_3m_of_south_edge_bench": grp(a, m, [j for j in T if has(j, near)]),
                    "at_VB_siteS_120": grp(a, m, [j for j in T if has(j, lambda x: x.get("slot") == "TB_VB_siteS_120")]), "at_VB_siteS_120_without_removal": sum(has(j, lambda x: x.get("slot") == "TB_VB_siteS_120") and not has(j, lambda x: x["op"] == "remove_object") for j in T)}
    out["social_spots"] = {c_[4:]: grp(a, m, [j for j in ok if a[c_][j] > 0]) for c_ in a if c_.startswith("col:social_spots")}
    # 補正なしの第 1 位の同点の内訳（ベンチの東西）
    P = [q for q in ("X", "Y") if f"U:{q}" in a]
    t, _ = RS.total(a, P, {q: RS.weights(v["persons"][q]["b"], {}) for q in P})
    top = ok[t[ok] == t[ok].min()]
    lab = lambda x: (f"{x.get('type')}" + ("" if "x" not in x else "東" if x["x"] >= XM else "西")) if x.get("type") else name(x)  # noqa: E731
    out["top_without_adjustment"] = {"n": int(len(top)), "kinds": {"＋".join(q): c_ for q, c_ in Counter(tuple(sorted(lab(x) for x in m["ops"][j])) for j in top).most_common(6)}}
    t1 = a["total"][ok]
    out["n_top_with_adjustment"] = int((t1 == t1.min()).sum())
    out["b"] = {q: v["persons"][q]["b"] for q in P}
    out["r1"] = {q: sorted(x for x, y in v["persons"][q]["r"].items() if y) for q in P}
    return out


def main(run_dir, d):
    st = SM.state_of(Path(run_dir), d, "B")
    rec = {"at": M.now(), "dialogue": d, "note": "事後の集計。採点・選択・対話には使っていない", "rows": [one(Path(run_dir), d, st, n) for n in range(len(st["proposals"]))]}
    print(M.save(f"v6/gaps_{d}.json", rec))
    for r in rec["rows"]:
        print(json.dumps({q: r[q] for q in ("proposal_id", "chosen", "changed_by_adjustment", "pave", "lawn_changed_pave_kept", "social_spots", "top_without_adjustment", "n_top_with_adjustment") if q in r}, ensure_ascii=False))
        print("   机", r["table"]["n"], "位置", len(r["table"]["positions"]), "南端のベンチ", r["table"]["south_edge_benches_z_lt_10"], "3m以内", r["table"]["within_3m_of_south_edge_bench"], "VB_siteS_120 撤去なし", r["table"]["at_VB_siteS_120_without_removal"])


if __name__ == "__main__":
    main(*_A[1:3])
