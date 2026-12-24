"""pw-dev-v28 V28-2: 選択規則②の回帰。v25 で得た実応答（初発・第1巡 X・第7巡 X）を、v26・v27 と同じ条件で通し、保存済みの採点表・第一候補と照合する。無送信。

  job … 1 条件 = 1 プロセス: python analysis/spatial_step2_pw_v28_regress.py job <r0|r1|r7> <v26|v28>
  v26 = v26 の受け側の規則だけ（由来の分類は付ける）。v28 = 今回の受け側の修正も入れる（差は別の表に残す）
"""
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
import spatial_step2_pw_v28 as M  # noqa: E402
import spatial_step2_pw_v28_lib as L  # noqa: E402
from plaza_backend.consensus_w28 import match28 as MT28  # noqa: E402

UNIT = "V28-2_regress"
FILES = M.FILES + (L.__file__, __file__)
IMPL = ("python-backend/analysis/spatial_step2_pw_v28_regress.py", "python-backend/plaza_backend/consensus_w28/match28.py")
EXPECT = {"r0": {"rule1": "P001_24960", "rule2": "P001_06902"}, "r1": {"rule1": "P002_14268", "rule2": "P002_14268"}, "r7": {"rule1": "P008_00000", "rule2": "P008_00000"}}
LABEL = {"r0": "初発 X・Y", "r1": "第 1 巡 X 単独", "r7": "第 7 巡 X 単独"}
JOBS = [(c, s) for c in EXPECT for s in ("v26", "v28")]
OUTD = M.TMP / "regress"
COND = {"request": "■2（v26・27 の保存結果での①・②の照合）", "prereg": "prereg_v28.json の selection_rule.regression", "source": "v25 の実応答（保存済み）と v26・v27 の採点表（v27/runs/.../v2/tables）", "expected": EXPECT, "jobs": [f"{c}_{s}" for c, s in JOBS],
        "compare": "候補の数・全候補の geom・①の未達数・F・M・編集数・①の順位・下限ごとの成否・満足度・効用が、v27 で保存した表と一致", "separate": "今回の受け側の修正を入れた時の差は、記録（希望・下限・重み・保留）と第一候補に分けて別の表に残す。差があっても、特定の候補に合わせて評価関数を直さない",
        "criteria": ["S1 v26 の受け側の規則での①の第一候補が、保存結果と同じ（3 条件）", "S2 同じ条件での②の第一候補が、v27 の論証と同じ（3 条件）", "S3 全候補の採点の欄が、v27 の保存表と一致（3 条件）", "S4 除いた下限は全て由来が auto_existence で、v27 の分類と件数が同じ。由来の未確定が 0",
                     "S5 保存した表だけから計算し直した①・②の第一候補が、処理の結果と同じ", "S6 受け側の修正を入れた時の差を、根拠の番号と規則で説明できる（差がない時は、ないと記録）"],
        "not_claimed": "3 条件は、v24・v25 の一つの対話の発話だけ。第 1 巡・第 7 巡は FH の公開履歴での X 単独の試算で、B の実対話ではない。②で新しい希望の種類が入ることは、全体の改善の証拠ではない"}


def job(case, s):
    t0, k = time.time(), {}
    us = L.L26.CASES[case]

    def hook(mode, r, cands, base, use, cx):
        k["t"] = dict(MT28.table_row28(mode, r, cands, cx, [p for p in L.PERSONS if p in cx["pms"]]), dialogue=case, method=mode)          # 第 1 巡・第 7 巡は X 単独（Y の記録はない）
        k["levels28"] = r["levels28"]
    rec = L.DS28.run_downstream28(L.env(), L.KB.INT12, L.SM.source_state(), L.L26.outs_of(us), select=True, origin="saved_real_llm", row_hook=hook, rules26=L.RULES26, rules28=L.RULES28_ORIGIN_ONLY if s == "v26" else L.RULES28, selection_rule="2")
    rr = rec["rounds"][-1]
    sel = rr["selection"]["B"]
    out = {"case": case, "rules": s, "chosen": sel["chosen"], "chosen_rule1": sel["chosen_rule1"], "levels28": k["levels28"], "weights": sel["weights"], "unmet": sel["unmet_rules28"], "sec": round(time.time() - t0, 1),
           "records": {p: {q: rr["records_after"][p].get(q) for q in ("active_wish_keys", "held_wish_keys", "weights_B")} for p in L.PERSONS if p in rr["records_after"]}, "receiver": {x["utterance_id"]: x["receiver28"] for x in rec["interpretation"]},
           "events": [[e.get("utterance_id"), e.get("evidence_ref26"), e.get("kind"), (e.get("target") or {}).get("item"), (e.get("origin28") or {}).get("cls"), (e.get("valid") or {}).get("scope")] for e in L.events(rec)]}
    OUTD.mkdir(parents=True, exist_ok=True)
    import lzma
    with lzma.open(OUTD / f"{case}_{s}.table.xz", "wt", encoding="utf-8", preset=2) as f:
        json.dump(k["t"], f, ensure_ascii=False)
    (OUTD / f"{case}_{s}.json").write_text(json.dumps(out, ensure_ascii=False, default=str), encoding="utf-8")


def read27(name):
    import lzma
    c = json.loads(lzma.open(M.latest(M.RUN27 / f"v2/tables/{name}.json.xz")).read())
    f = ("cand_id", "geom", "unmet", "F", "M", "total", "n_edits", "rank", "tie_rank", "ops", "values", "met", "U", "s")
    c["dicts"] = {r[0]: dict(zip(f, r)) for r in c["rows"]}
    return c


def compare(case, s="v26"):
    import lzma
    t = json.loads(lzma.open(OUTD / f"{case}_{s}.table.xz").read())
    old, ex = read27(f"{case}_on"), t["table28"]["extra"]
    od = old["dicts"]
    diff = {k: 0 for k in ("geom", "unmet1", "total", "F", "M", "n_edits", "rank1", "met", "U", "s", "missing")}
    r1 = {c: i + 1 for i, c in enumerate(sorted(t["rows"], key=lambda c: (t["rows"][c][0] > 0, ex[c][0], t["rows"][c][2], t["rows"][c][3], ex[c][5])))}
    near, ps, op_ = lambda a, b: abs(a - b) <= 2e-6, list(t["items"]), list(old["items"])  # noqa: E731
    np_ = len(ps)
    extra_p = [p for p in ps if p not in op_]                                   # v28 の表には、重みのない人も 0 と空で残る（v27 の表には欄がない）。人物名で対応を取り、増えた人は 0 と空であることを確かめる（PH28-4）
    for c, q in t["rows"].items():
        o = od.get(c)
        if o is None:
            diff["missing"] += 1
            continue
        for k, v in {"geom": q[0] == int(o["geom"] > 0), "unmet1": ex[c][0] == o["unmet"], "total": near(q[2], o["total"]), "F": near(ex[c][3], o["F"]), "M": near(ex[c][4], o["M"]), "n_edits": q[3] == o["n_edits"], "rank1": r1[c] == o["rank"],
                     "met": [x for x in ex[c][6]] == [str(int(bool(z))) for z in o["met"]], "U": all(near(dict(zip(ps, q[5:5 + np_]))[p], v) for p, v in zip(op_, o["U"])) and len(op_) == len(o["U"]) and all(dict(zip(ps, q[5:5 + np_]))[p] == 0.0 for p in extra_p),
                     "s": (lambda z: len(sum((z[p] for p in op_), [])) == len(o["s"]) and all(near(a, b) for a, b in zip(sum((z[p] for p in op_), []), o["s"])) and not any(z[p] for p in extra_p))(dict(zip(ps, q[5 + np_:5 + 2 * np_])))}.items():
            diff[k] += int(not v)
    return {"n": len(t["rows"]), "n_saved": len(od), "n_different": diff, "items_same": {p: v for p, v in t["items"].items() if p in op_} == old["items"] and not any(t["items"][p] for p in extra_p), "persons_without_weights_added": extra_p, "first_from_table": {"rule1": MT28.first_by_rule(t, "1"), "rule2": MT28.first_by_rule(t, "2")}, "ops": {k: ex[MT28.first_by_rule(t, k)][7] for k in ("1", "2")},
            "unmet_first": {k: ex[MT28.first_by_rule(t, k)][:3] for k in ("1", "2")}}


def run_jobs(procs):
    def go(j):
        p = subprocess.run([sys.executable, __file__, "job", *j], cwd=str(HERE.parent), capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return j, p.returncode, (p.stderr or "")[-600:] if p.returncode else None
    with ThreadPoolExecutor(procs) as ex:
        return list(ex.map(go, JOBS))


def cmd_regress(a):
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES, impl_files=IMPL, implemented="②の回帰（v25 の実応答、v27 の保存表との照合）と、受け側の修正による差の表") as u:
        bad = [x for x in run_jobs(max(3, min(4, a.procs or 3))) if x[1]]
        if bad:
            raise SystemExit(f"job の失敗: {bad}")
        R = {f"{c}_{s}": V_load(OUTD / f"{c}_{s}.json") for c, s in JOBS}
        v27 = V_load(M.latest(M.RUN27 / "v2/v2_floor.json"))["comparisons"]
        cmp_ = {c: compare(c) for c in EXPECT}
        cmp28 = {c: compare(c, "v28") for c in EXPECT}
        dif = {}
        for c in EXPECT:
            x, y = R[f"{c}_v26"], R[f"{c}_v28"]
            ex, ey = [json.dumps(e, ensure_ascii=False) for e in x["events"]], [json.dumps(e, ensure_ascii=False) for e in y["events"]]
            dif[c] = {"events_only_before": [json.loads(e) for e in ex if e not in ey], "events_only_after": [json.loads(e) for e in ey if e not in ex], "records_same": x["records"] == y["records"], "levels_same": x["levels28"] == y["levels28"] or [[z[k] for k in ("person", "item", "scope", "value", "origin")] for z in x["levels28"]] == [[z[k] for k in ("person", "item", "scope", "value", "origin")] for z in y["levels28"]],
                      "chosen": [x["chosen"], y["chosen"]], "chosen_rule1": [x["chosen_rule1"], y["chosen_rule1"]], "receiver": y["receiver"], "scores_same_as_v27": not any(cmp28[c]["n_different"].values())}
        k = COND["criteria"]
        lv = {c: R[f"{c}_v26"]["levels28"] for c in EXPECT}
        u.criteria = {k[0]: all(R[f"{c}_v26"]["chosen_rule1"] == EXPECT[c]["rule1"] for c in EXPECT), k[1]: all(R[f"{c}_v26"]["chosen"] == EXPECT[c]["rule2"] for c in EXPECT),
                      k[2]: all(x["n"] == x["n_saved"] and x["items_same"] and not any(x["n_different"].values()) for x in cmp_.values()),
                      k[3]: all(sum(1 for z in lv[c] if not z["in_ranking"]) == v27[f"{c}_on"]["n_auto"] and len(lv[c]) == v27[f"{c}_on"]["n_conditions"] and all(z["origin"] in ("auto_existence", "explicit_quantity", "maintain") for z in lv[c]) for c in EXPECT),
                      k[4]: all(cmp_[c]["first_from_table"] == {"rule1": R[f"{c}_v26"]["chosen_rule1"], "rule2": R[f"{c}_v26"]["chosen"]} for c in EXPECT),
                      k[5]: all((d["records_same"] and d["levels_same"] and d["chosen"][0] == d["chosen"][1]) or d["events_only_after"] for d in dif.values())}
        u.save("v2/v2_regress.json", M.head(UNIT, "regression_v28", FILES, criteria=dict(u.criteria), jobs=R, compare_with_v27=cmp_, receiver_fix_differences=dif, note=COND["not_claimed"]))
        import shutil
        for c in EXPECT:                                                # 後から①・②を計算し直せるように、表も残す
            q = M.RUN28 / "v2" / "tables" / f"{c}_v28rules.json.xz"
            q.parent.mkdir(parents=True, exist_ok=True)
            if not q.exists():
                shutil.copy(OUTD / f"{c}_v28.table.xz", q)
        u.findings = [f"{LABEL[c]}: ①{R[f'{c}_v26']['chosen_rule1']} ②{R[f'{c}_v26']['chosen']}（候補 {cmp_[c]['n']}、自動の下限 {sum(1 for z in lv[c] if not z['in_ranking'])}/{len(lv[c])}）。受け側の修正後 ①{dif[c]['chosen_rule1'][1]} ②{dif[c]['chosen'][1]}" for c in EXPECT]
    M.show(u.criteria)
    for x in u.findings:
        print(x)
    print(json.dumps({c: {"diff": cmp_[c]["n_different"], "events": [dif[c]["events_only_before"], dif[c]["events_only_after"]]} for c in EXPECT}, ensure_ascii=False)[:3000])


V_load = M.V.load
COMMANDS = {"regress": cmd_regress}
if __name__ == "__main__" and len(_A) == 4 and _A[1] == "job":
    job(_A[2], _A[3])
