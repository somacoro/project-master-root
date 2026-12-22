"""pw-dev-v26 V26-3: 舗装の測定の区別と、CS2 の登録済みの形でできること・できないことの確認。無送信。候補の選択はしない（代表例の比較は V26-5）。"""
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spatial_step2_pw_v26 as M  # noqa: E402
import spatial_step2_pw_v26_lib as L  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w26 import paving26 as PV  # noqa: E402

UNIT = "V26-3_paving"
FILES_P = M.FILES + (L.__file__, __file__, PV.__file__)
IMPL_P = ("python-backend/analysis/spatial_step2_pw_v26_paving.py", "python-backend/plaza_backend/consensus_w26/paving26.py")
COND = {"request": "【4】", "prereg": "prereg_v26.json の units.V26-3_paving", "bases": ["P000（初期）", "P004", "P007"], "shapes": "R_pave の登録済みの形の全て（なしを含む）", "lawn": {"fixed": "芝生の形を基準案のまま", "changed": "登録済みのほかの芝生の形（なし以外）のどれか", "removed": "芝生なし"},
        "definitions": {"south_cover": "登録済みの形 south_path の矩形（x 0.5〜25.5・z 0〜3 m）のうち舗装の割合。通路そのものの正解ではなく代理", "toilet": f"トイレの建物の外形から {PV.TOILET_BAND_M} m 以内（評価側の既存の設定）", "usable": "支援側の surf_paved と同じ（幅 6 m・障害物の余地・最大の連結部分）", "route": f"舗装の面だけを幅 {PV.ROUTE_W} m で歩いた接続"},
        "thresholds": {"south_kept": "south_cover が基準案から減らない（−0.001 以内）", "south_added": "south_cover が 0.05 以上増える", "toilet_added": "toilet_m2 が 1 ㎡ 以上増える"},
        "local_controls": {"none": "全ての値が 0", "south_path": "south_cover が 0.99 以上・トイレの周り 0・usable 0・total は 0 より大", "toilet_surround": "トイレの周りが 0 より大・south_cover 0", "center_plaza": "usable が 0 より大・south_cover 0・トイレの周り 0"},
        "validity": "geometry_violations（公開の幾何の検査。芝生と舗装の重なり、物との重なり、敷地の外など）が空。編集は、変えた領域の数（1 案 2 操作以内）",
        "criteria": ["P1 6 つの測定が別々の欄で出て、total ≧ free ≧ usable が全ての形で成り立つ", "P2 定義は条件に固定（この欄）", "P3 局所対照 4 つが定義どおり", "P4 存在・有効・達成を分けて数える", "P5 南側の維持とトイレ周辺の追加の同時達成の有無と、理由の特定", "P6 最小限の拡張案と再検証の範囲（結果書に記載。実装しない）"]}


def with_region(state, rid, variant):
    s = copy.deepcopy(state)
    r = next(x for x in s["regions"] if x["id"] == rid)
    r.update(variant=variant, shape=copy.deepcopy(r["variants"][variant]))
    return s


def variants_of(state, rid):
    return list(next(x for x in state["regions"] if x["id"] == rid)["variants"])


def cur(state, rid):
    return next(x for x in state["regions"] if x["id"] == rid)["variant"]


def bases():
    st = L.SM.source_state()
    s0 = L.env()["st0"]
    out = {"P000": s0 if isinstance(s0, dict) else s0.to_json()}
    for p in st["proposals"]:
        if p["proposal_id"] in ("P004", "P007"):
            out[p["proposal_id"]] = p["state"]
    for k, s in out.items():                                                  # 保存した案の領域に形の一覧がない時は、公開の場面定義から補う
        for r in s["regions"]:
            if not r.get("variants"):
                q = next((x for x in L.env()["spec"]["initial"]["regions"] if x["id"] == r["id"]), None)
                if q and q.get("variants"):
                    r["variants"] = q["variants"]
    return out


def kinds(v):
    """違反の種類だけ（重なりの相手を含む短い文字列）。"""
    out = set()
    for x in v:
        t = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, sort_keys=True) if isinstance(x, dict) else " ".join(map(str, x)) if isinstance(x, (list, tuple)) else str(x)
        out.add(t[:90])
    return sorted(out)


def table(sc, base):
    b0 = PV.measure(sc, base)
    lawn0, pave0 = cur(base, "R_lawn_c"), cur(base, "R_pave")
    lawns = variants_of(base, "R_lawn_c")
    opts = {"fixed": [lawn0], "changed": [x for x in lawns if x not in (lawn0, "none")], "removed": ["none"] if lawn0 != "none" else []}
    rows = []
    for k in variants_of(base, "R_pave"):
        s1 = with_region(base, "R_pave", k)
        m = PV.measure(sc, s1)
        row = {"shape": k, "m": m, "south_kept": m["south_cover"] >= b0["south_cover"] - 1e-3, "south_added": m["south_cover"] - b0["south_cover"] >= 0.05, "toilet_added": m["toilet_m2"] - b0["toilet_m2"] >= 1.0, "valid": {}}
        for w, ls in opts.items():
            ok, why = [], []
            for lv in ls:
                s2 = with_region(s1, "R_lawn_c", lv) if lv != lawn0 else s1
                v = sc.geometry_violations(SW.State.from_json(s2))
                n_ops = int(k != pave0) + int(lv != lawn0)
                if not v and n_ops <= 2:
                    ok.append(lv)
                else:
                    why += kinds(v)
            row["valid"][w] = {"n_ok": len(ok), "n_tried": len(ls), "lawn_ok": ok[:6], "why_not": sorted(set(why))[:3] if not ok else []}
        rows.append(row)
    n = lambda f, w=None: sum(1 for r in rows if f(r) and (w is None or r["valid"][w]["n_ok"]))  # noqa: E731
    cnt = {}
    for name, f in {"all": lambda r: True, "area>0": lambda r: r["m"]["total"] > 0, "usable>0": lambda r: r["m"]["usable"] > 0, "area>0_usable=0": lambda r: r["m"]["total"] > 0 and r["m"]["usable"] == 0, "south_added": lambda r: r["south_added"], "south_kept_and_covered": lambda r: r["south_kept"] and r["m"]["south_cover"] >= 0.05,
                    "toilet_added": lambda r: r["toilet_added"], "toilet_added_usable=0": lambda r: r["toilet_added"] and r["m"]["usable"] == 0, "both(south_cover>=0.05,toilet_added)": lambda r: r["m"]["south_cover"] >= 0.05 and r["south_kept"] and r["toilet_added"]}.items():
        cnt[name] = {"exists": n(f), **{w: n(f, w) for w in opts}}
    return {"base": b0, "lawn": lawn0, "pave": pave0, "n_lawn_variants": len(lawns), "counts": cnt, "rows": rows}


def cmd_paving(a):
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES_P, impl_files=IMPL_P, implemented="舗装の 6 つの測定と、登録済みの形 × 芝生 3 条件 × 基準案 3 つの確認") as u:
        sc = L.env()["sc"]
        from concurrent.futures import ProcessPoolExecutor
        bs = bases()
        with ProcessPoolExecutor(3) as ex:
            res = dict(zip(bs, ex.map(_job, bs.values())))
        r0 = {x["shape"]: x["m"] for x in res["P000"]["rows"]}
        ctl = {"none": all(r0["none"][k] in (0, 0.0, False) for k in ("total", "free", "usable", "south_cover", "toilet_m2", "paved_pairs", "toilet_link")),
               "south_path": r0["south_path"]["south_cover"] >= 0.99 and r0["south_path"]["toilet_m2"] == 0 and r0["south_path"]["usable"] == 0 and r0["south_path"]["total"] > 0,
               "toilet_surround": r0["toilet_surround"]["toilet_m2"] > 0 and r0["toilet_surround"]["south_cover"] == 0, "center_plaza": r0["center_plaza"]["usable"] > 0 and r0["center_plaza"]["south_cover"] == 0 and r0["center_plaza"]["toilet_m2"] == 0}
        both = {b: {w: [r["shape"] for r in x["rows"] if r["m"]["south_cover"] >= 0.05 and r["south_kept"] and r["toilet_added"] and (w == "exists" or r["valid"][w]["n_ok"])] for w in ("exists", "fixed", "changed", "removed")} for b, x in res.items()}
        # 同時に満たせない理由: 1 つの領域に 1 つの形しか入らない（南側の形・トイレの形はそれぞれ別の形として登録）
        sep = {b: {"south_only": [r["shape"] for r in x["rows"] if r["m"]["south_cover"] >= 0.05 and not r["toilet_added"]], "toilet_only": [r["shape"] for r in x["rows"] if r["toilet_added"] and r["m"]["south_cover"] < 0.05]} for b, x in res.items()}
        crit = COND["criteria"]
        u.criteria = {crit[0]: all(r["m"]["total"] >= r["m"]["free"] - 1e-6 >= r["m"]["usable"] - 2e-6 for x in res.values() for r in x["rows"]), crit[2]: all(ctl.values()), crit[3]: all(set(r["valid"]) == {"fixed", "changed", "removed"} for x in res.values() for r in x["rows"]), crit[4]: all("exists" in v for v in both.values())}
        u.save("v3/v3_paving.json", M.head(UNIT, "saved_data_check", FILES_P, criteria=dict(u.criteria), controls=ctl, tables=res, both=both, separate=sep, note="候補の選択はしていない。面積から歩行可能性・接続を導かない"))
        u.findings = [f"{b}: 南側とトイレ周辺を同時に満たす形 {len(both[b]['exists'])}（芝生固定で有効 {len(both[b]['fixed'])}・変更 {len(both[b]['changed'])}・撤去 {len(both[b]['removed'])}）" for b in both]
    M.show(u.criteria)
    print(json.dumps({"ctl": ctl, "both": both, "counts": {b: x["counts"] for b, x in res.items()}, "base": {b: x["base"] for b, x in res.items()}, "lawn": {b: x["lawn"] for b, x in res.items()}}, ensure_ascii=False))


def _job(base):
    return table(L.env()["sc"], base)


COMMANDS = {"paving": cmd_paving}
