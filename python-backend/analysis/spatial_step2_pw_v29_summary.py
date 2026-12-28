"""D0〜D3 の比較のまとめと T1〜T4 の判定（pw-dev-v29）。保存済みの replay と測定だけを読む。無送信。v28 の結果を見た後の事後診断。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_summary.py [--partial]   → v3/summary_v29.json と v3/tables_v29.md
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import spatial_step2_pw_v29_lib as M  # noqa: E402

sys.argv = _A
V, V2, V3 = M.V, M.RUN29 / "v2" / "measure", M.RUN29 / "v3"
POINTS = ((1, 2), (1, 8), (2, 2), (2, 8))
ST = ("D0", "D1", "D2", "D3")
CAUSE = {"no_candidate": "候補集合になし", "excluded_by_unmet": "条件（未達数）による除外", "utility_or_below": "効用以下の順位", "mixed": "両方（未達数で除外された候補と、効用以下で負けた候補）"}
WHY = {"F_plus_M": "負担の合計 F＋M", "hard": "明示必須", "geometry": "幾何", "named_unmet": "名指しの操作の未達", "n_edits": "編集数", "tie": "同点の規則", "first": "第一候補"}
NAME = {"surf_paved|geo:中央": "中央の舗装 ㎡（固定した中央）", "route_center_through_paved|site": "中央を通り抜ける舗装の動線（1＝成立）", "lawn_area|use:R_lawn_c": "中央の芝生 ㎡（可変用途領域）"}


def test(t):
    r = subprocess.run([sys.executable, "-m", "unittest", t], capture_output=True, text=True, cwd=HERE.parent, env=dict(os.environ, PLAZA_API_DISABLED="1"), stdin=subprocess.DEVNULL)
    x = r.stdout + r.stderr
    return {"module": t, "ran": int(next(ln for ln in x.splitlines() if ln.startswith("Ran ")).split()[1]), "ok": r.returncode == 0}


def num(x):
    return "—" if x is None else str(int(x)) if float(x) == int(x) else f"{x:.2f}"


def main(partial):
    meta = {(r, k): V.load(V2 / f"r{r}_P{k:03d}_meta.json") for r in (1, 2) for k in range(1, 9) if (V2 / f"r{r}_P{k:03d}_meta.json").exists()}
    rep = {(r, k): V.load(M.latest(V3 / f"replay_r{r}_P{k:03d}.json")) for r, k in POINTS if M.latest(V3 / f"replay_r{r}_P{k:03d}.json")}
    with ThreadPoolExecutor(2) as ex:
        tests = list(ex.map(test, ("tests.test_spatial_step2_pw_w29", "tests.test_spatial_step2_pw_w29_recv")))
    lc = {p.stem: V.load(p) for p in sorted((M.RUN29 / "v2").glob("livecheck_*.json"))}
    d0 = {f"r{r}_P{k:03d}": meta[(r, k)]["check"]["d0"] for r, k in POINTS if (r, k) in meta}
    ck = {"T1": len(d0) == 4 and all(x["all_same"] and x["first_same"] and x["weights_same"] and x["conditions_same"] for x in d0.values()),
          "T2": len(meta) == 16 and all(m["check"]["same_cand_ids"] and m["check"]["same_ops"] and m["check"]["same_physical_keys"] and m["check"]["saved_chosen"] == m["check"]["state_chosen"] for m in meta.values()),
          "T3": all(t["ok"] and t["ran"] for t in tests),
          "T4": len(rep) == 4 and all(S["formula_same_D2_D3"] and S["same_items_D1_D2"] for x in rep.values() for S in x["systems"].values())}
    un = [k for k, x in d0.items() if not x["all_same"]] + [f"r{r}_P{k:03d}" for (r, k), m in meta.items() if not (m["check"]["same_cand_ids"] and m["check"]["same_ops"] and m["check"]["same_physical_keys"])] + [k for k, x in lc.items() if not x["same"]]
    pts, md = {}, []
    for (r, k), x in rep.items():
        tag = x["tag"]
        q = {"n_candidates": x["n_candidates"], "cause_D0": [dict({a: f.get(a) for a in ("person", "measure", "base", "D0_value", "max_in_set", "n_better", "best_rank", "best_value", "stages", "cause")}, cause_ja=CAUSE[f["cause"]]) for f in x["D0"]["focus"]], "systems": {}}
        md += [f"\n### 反復 {r}・第 {k} 案（候補 {x['n_candidates']:,} 件）\n", "| 希望 | 直前の案 | D0 で選んだ案 | 候補の中の最大 | より良い候補 | その最良の順位 | D0 で選ばれなかった段階 |", "|---|---:|---:|---:|---:|---:|---|"]
        for f in q["cause_D0"]:
            md.append(f"| {f['person']}：{NAME.get(f['measure'], f['measure'])} | {num(f['base'])} | {num(f['D0_value'])} | {num(f['max_in_set'])} | {f['n_better']:,} | {f['best_rank'] or '—'} | {f['cause_ja']} |")
        for s, S in x["systems"].items():
            u = {}
            for sc in ("D2", "D3"):                                                             # 同じ尺度で両方の配置を評価した効用だけを比べる
                b = S["layouts"].get("D0", {}).get("by_scale", {}).get(sc)
                u[sc] = {st: {p: round(L["by_scale"][sc]["U"][p] - b["U"][p], 6) for p in ("X", "Y")} for st, L in S["layouts"].items() if b and st != "D0"}
            foc = [{"person": f["person"], "measure": f["measure"], "values": f["chosen_value"], "best": f["best"]} for f in S["focus"]]
            chg = {st: {p: {c: sorted(f"{y['item']}|{y['scope_key']}" for y in v[p] if y["change"] == c) for c in ("improved", "worsened")} for p in v} for st, v in S["changes"]["D0"].items()}
            q["systems"][s] = {"chosen": S["chosen"], "status": S["status"], "rank_of_D0": S["rank_of_D0"], "rank_in_D0_of": S["rank_in_D0_of"], "same_layout_as_D0": {st: S["chosen"].get(st) == S["chosen"]["D0"] for st in ST}, "ops": {st: L["ops"] for st, L in S["layouts"].items()}, "focus": foc, "utility_difference_from_D0_same_scale": u, "changes_from_D0": chg,
                               "changes_from_base": {st: {p: {c: sorted(f"{y['item']}|{y['scope_key']}" for y in v[p] if y["change"] == c) for c in ("improved", "worsened", "same")} for p in v} for st, v in S["changes"]["base"].items()},
                               "weights": {p: {"K": v["K"], "K_v28": v["K_wishes_v28"], "w": v["w"], "r": v["r"], "weights_v28": v["weights_v28"], "evidence": [[e["parent"], e["scope_key"], e["proposal_id"], e["unresolved"]] for e in v["rerequest"]["evidence"]]} for p, v in S["persons"].items()}, "hards": S["hards"], "n_corrections": S["n_corrections"]}
            md += ["", f"**{ {'RP': '抽出は当時のまま（RP）', 'MC': '公開発話に基づく意味の修正（MC）', 'RP_Yretain': '補足: Y の「一部残しつつ」だけを直した場合'}[s]}**", "", "| 段階 | 選んだ案 | " + " | ".join(f"{f['person']}：{NAME.get(f['measure'], f['measure'])}" for f in foc) + " | X の効用の差（D3 の尺度） | Y の効用の差（D3 の尺度） |", "|---|---|" + "---:|" * (len(foc) + 2)]
            for st in ("base",) + ST:
                if S["chosen"].get(st) is None:
                    md.append(f"| {st} | 成立する候補なし（{S['status'].get(st)}） |" + " — |" * (len(foc) + 2))
                    continue
                dd = u["D3"].get(st, {"X": 0.0, "Y": 0.0})
                md.append(f"| {'直前の案' if st == 'base' else st} | {S['chosen'][st]} | " + " | ".join(num(f["values"].get(st)) for f in foc) + f" | {dd['X']:+.3f} | {dd['Y']:+.3f} |")
        pts[tag] = q
    out = {"at": M.now(), "label": "v28 の結果を見た後の事後診断。候補集合・公開履歴は v28 の保存物のまま", "partial": partial, "criteria": ck, "unexplained": un, "tests": tests, "d0_check": d0, "live_equals_replay": {k: x["same"] for k, x in lc.items()}, "points": pts}
    if not partial:
        assert len(meta) == 16 and len(rep) == 4, "測定か再生が残っている"
    if partial:
        print("partial: 保存しない")
    else:
        print(M.save("v3/summary_v29.json", out).name)
        p = V3 / "tables_v29.md"
        t = "# D0〜D3 の比較の表（自動作成）\n\nv28 の結果を見た後の事後診断。効用の差は、同じ尺度（D3）で D0 の配置と比べた値。直前の案は「変更なし」の候補。\n" + "\n".join(md) + "\n"
        M.check_normal(t, "tables", p.name)
        p.write_text(t, encoding="utf-8")
    print(json.dumps({"criteria": ck, "unexplained": un, "tests": tests, "n_meta": len(meta)}, ensure_ascii=False))
    print("\n".join(md))


if __name__ == "__main__":
    main("--partial" in sys.argv)
