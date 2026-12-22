"""pw-dev-v26 V26-3b: 舗装の形 × 芝生の形の全ての組を、その芝生の配置で測り直す（V26-3 は、有効性だけを芝生ごとに調べ、面積は基準の芝生のまま測っていた）。無送信。"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spatial_step2_pw_v26 as M  # noqa: E402
import spatial_step2_pw_v26_lib as L  # noqa: E402
import spatial_step2_pw_v26_paving as P  # noqa: E402

UNIT = "V26-3b_lawn"
FILES_B = P.FILES_P + (__file__,)
COND = {"request": "【4】", "why": "V26-3 の『芝生を変える・撤去する』の件数は、有効性をその芝生で判定し、面積は基準の芝生のまま測っていた。芝生を減らすと舗装の面積が増える形を数え落とす", "grid": "舗装 55 × 芝生 51 × 基準案 3。有効（幾何・2 操作以内）な組だけを、その配置で測る。判定の定義は V26-3 と同じ",
        "criteria": ["L1 芝生を固定した時の件数が V26-3 と同じ", "L2 南側の通路の維持とトイレ周辺の増加を同時に満たす有効な組の有無が、V26-3 の結論と同じか違うかを記録した"]}


def job(x):
    name, base, shapes = x
    sc = L.env()["sc"]
    b0 = P.PV.measure(sc, base, routes=False)
    l0, p0 = P.cur(base, "R_lawn_c"), P.cur(base, "R_pave")
    out = []
    for k in shapes:
        s1 = P.with_region(base, "R_pave", k)
        for lv in P.variants_of(base, "R_lawn_c"):
            s2 = P.with_region(s1, "R_lawn_c", lv) if lv != l0 else s1
            if int(k != p0) + int(lv != l0) > 2 or sc.geometry_violations(P.SW.State.from_json(s2)):
                continue
            m = P.PV.measure(sc, s2, routes=False)
            out.append([k, lv, {q: m[q] for q in ("total", "usable", "south_cover", "toilet_m2")}, m["south_cover"] >= b0["south_cover"] - 1e-3 and m["south_cover"] >= 0.05, m["toilet_m2"] - b0["toilet_m2"] >= 1.0])
    return name, out


def cmd_paving2(a):
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES_B, impl_files=("python-backend/analysis/spatial_step2_pw_v26_paving2.py",), implemented="舗装 × 芝生の組ごとの測り直し") as u:
        bs = P.bases()
        jobs = [(n, s, P.variants_of(s, "R_pave")[i::3]) for n, s in bs.items() for i in range(3)]
        res = {}
        with ProcessPoolExecutor(5) as ex:
            for n, o in ex.map(job, jobs):
                res.setdefault(n, []).extend(o)
        first = M.V.load(M.latest(M.RUN26 / "v3/v3_paving.json"))["tables"]
        tab = {}
        for n, rows_ in res.items():
            l0 = P.cur(bs[n], "R_lawn_c")
            w_of = lambda lv, l0=l0: "fixed" if lv == l0 else "removed" if lv == "none" else "changed"  # noqa: E731
            tab[n] = {}
            for w in ("fixed", "changed", "removed"):
                r = [x for x in rows_ if w_of(x[1]) == w]
                sh = lambda f, r=r: sorted({x[0] for x in r if f(x)})  # noqa: E731
                tab[n][w] = {"pairs": len(r), "valid": len(sh(lambda x: True)), "area>0_usable=0": len(sh(lambda x: x[2]["total"] > 0 and x[2]["usable"] == 0)), "toilet_added": sh(lambda x: x[4]), "toilet_added_usable=0": len(sh(lambda x: x[4] and x[2]["usable"] == 0)), "south_kept": sh(lambda x: x[3]), "both": sh(lambda x: x[3] and x[4])}
        c = COND["criteria"]
        u.criteria = {c[0]: all(tab[n]["fixed"]["valid"] == first[n]["counts"]["all"]["fixed"] and len(tab[n]["fixed"]["toilet_added"]) == first[n]["counts"]["toilet_added"]["fixed"] and tab[n]["fixed"]["area>0_usable=0"] == first[n]["counts"]["area>0_usable=0"]["fixed"] for n in tab), c[1]: all("both" in v for t in tab.values() for v in t.values())}
        mx = {n: max((x for x in r if x[4]), key=lambda x: x[2]["toilet_m2"], default=None) for n, r in res.items()}
        u.save("v3/v3b_lawn_measured.json", M.head(UNIT, "remeasured_with_each_lawn", FILES_B, criteria=dict(u.criteria), tables=tab, largest_toilet_area=mx, first_run="v3/v3_paving.json の counts の changed・removed は基準の芝生で測った値。この表で読み替える"))
        u.findings = [f"{n}: 両立する有効な組 固定 {len(t['fixed']['both'])}・変更 {len(t['changed']['both'])}・撤去 {len(t['removed']['both'])}。トイレ周辺が増える形 {len(t['fixed']['toilet_added'])}・{len(t['changed']['toilet_added'])}・{len(t['removed']['toilet_added'])}" for n, t in tab.items()]
    M.show(u.criteria)
    print("\n".join(u.findings))
    print(json.dumps({n: {w: {k: (len(v) if isinstance(v, list) else v) for k, v in y.items()} for w, y in t.items()} for n, t in tab.items()}, ensure_ascii=False), json.dumps(mx, ensure_ascii=False))


COMMANDS = {"paving2": cmd_paving2}
if __name__ == "__main__":
    cmd_paving2(None)
