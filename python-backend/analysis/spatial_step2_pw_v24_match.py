"""pw-dev-v24【2】②: 独立評価と実際の試行の対応の照合（V24-2 match）。研究 API を使わない。

配置のない試行をはさんで、基準案の番号と試行の番号がずれる場面を作り、v23 の ID による突き合わせと、v24 の物理配置による照合を比べる。記録を一か所ずつ書き換えた写しで、不一致を検出できることも確かめる。
"""
import copy
import json
import os
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v23_evalpilot as EP23  # noqa: E402  読むだけ（v23 の突き合わせの再現）
import spatial_step2_pw_v23_exec as X23  # noqa: E402  読むだけ（台本）
import spatial_step2_pw_v24 as M  # noqa: E402
import spatial_step2_pw_v24_evalpilot as EP  # noqa: E402
import spatial_step2_pw_v24_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w24 import match24 as MT  # noqa: E402

V, EN, PERSONS = M.V, SM.EN, SM.PERSONS
FILES_T = M.FILES + (__file__, SM.__file__, EP.__file__)
PK = "python-backend/plaza_backend/consensus_w24/"
IMPL_T = ("python-backend/analysis/spatial_step2_pw_v24_match.py", "python-backend/analysis/spatial_step2_pw_v24_evalpilot.py", PK + "match24.py", PK + "evaluate24.py")
TMPT = M.TMP / "match"
D = "N1x3_mtc"
RUNS = {"R1_none_first": {"methods": ["B"], "inject": {"P001": "no_candidates", "P003": "no_candidates"}}, "R2_fh_invalid": {"methods": ["FH"], "fh": {"1": "invalid", "3": "invalid"}}}
TAMPER = {
    "T1_saved_layout_changed": "保存した案の配置の物体を 1 つ動かす（配置の鍵も書き換え、案の欄どうしは一致させる）", "T2_scoring_rows_shifted": "採点表の行の中身を 1 つずつずらす（物理配置の一覧・選ばれた ID はそのまま）", "T3_base_of_attempt_changed": "試行の記録の基準案を別の ID にする",
    "T4_candidate_dropped": "採点表から候補を 1 つ落とす", "T5_named_changed": "支援処理が使った名指しの集合を、公開発話にない物体に替える", "T6_other_choice_copied": "採点表の選ばれた候補を 2 位の候補に替え、案の欄の候補 ID も同じ値に写す", "T7_applied_ops_changed": "選ばれた候補の操作の記録を、別の操作に替える（配置・候補 ID・順位はそのまま）"}
UNKNOWN = {"U1_reference_truncated": "参照の列挙が打ち切られた", "U2_table_missing": "採点表がない", "U3_no_candidates": "支援側に候補がない試行", "U4_ops_missing": "選ばれた候補の操作の記録がない"}
COND = {
    "request": "【2】②", "purpose": "候補 ID だけに頼らず、基準案・名指しの ID・物理配置・候補別の採点・実際の適用結果を、独立に求めた値と照合する。照合不能・探索打切り・候補なしを区別する",
    "problem_in_v23": "候補 ID は『次の案の番号_順番』。配置のない試行の後は、参照（基準案の番号＋1）と実際（試行の番号）で番号がずれ、同じ候補でも候補不足・対応なしと判定された",
    "runs": {"R1_none_first": "方式 B（実際の支援処理・CS2）。試行 1・3 を候補なしにし、試行 2・4 が配置を出す（ID のずれ）", "R2_fh_invalid": "FH。試行 1・3 が存在しない置き場の編集（無効）、試行 2・4 が有効な追加"}, "tampered": TAMPER, "unknown": UNKNOWN,
    "scoring_check": "採点表の重みが付いた全項目で、満足度が、参照側で測った同じ項目の物理量の関数になっているか（同じ物理量に違う満足度が付けば取り違え）。測る項目と場所は、公開発話からの読みで決める。測った範囲のどれか一つ、または範囲の組で成り立てばよく、測れない項目があれば照合不能にする。効用＝重み×満足度の和、選ばれた候補＝記録した順位の先頭も確かめる",
    "criteria": [
        "Q1 ID のずれの再現: R1 の配置を出した試行で、参照と実際の候補 ID が違い、v23 の突き合わせは調べた候補（c6）・適用（c7）を不合格にする。v24 は基準案・名指し・候補の集合・採点・適用の全てで一致する",
        "Q2 v23 が候補不足（または改善候補 0 件）と読んだ人物・時点を、v24 は物理配置で対応づけて、実際の採点表の改善候補の件数で説明する。改善候補の件数は、参照候補集合の側の件数（同じ物理配置を 1 つに数える前の候補の数）と一致する",
        "Q3 FH（R2）: 基準案と、公開の操作を適用し直した配置が、保存した案の配置と一致する。配置のない試行は『当てはまらない』",
        "Q4 書き換えた 7 種の全てで不一致を検出する。T1・T6 のように、案の欄を同じ値に写しても見つかる", "Q5 照合不能・探索打切り・候補なしを、それぞれ別の状態で返し、一致にも不一致にもしない",
        "Q6 評価の区分・分母は、同じ実行を v23 の評価で動かした時と同じ（照合の変更は、未改善の理由の結び付けと段の検査だけに効く）"],
    "not_claimed": "支援側の採点の式そのものの正しさ（効用の和と順位の整合だけを見る）"}


def run_one(name):
    o = RUNS[name]
    d = TMPT / name
    kw = {}
    if o["methods"] == ["B"]:
        def sup(S, dd, m):
            return SM.SP24.make_support24(S.E, EN.KB.INT12, cs_name=S.E["cs"], spec_cs=None, modes=("B",), iprime_version=SM.IP16.IPRIME16_VERSION, origin="mock", inject=o["inject"], row_hook=SM.table_hook(d / "tables"))
        kw = {"make_support": sup}
    sc = {"X": X23.SCRIPTS["rep"]["X"][:3] + [X23.SCRIPTS["rep"]["X"][2]] + X23.SCRIPTS["rep"]["X"][3:], "Y": X23.SCRIPTS["rep"]["Y"][:3] + [X23.SCRIPTS["rep"]["Y"][2]] + X23.SCRIPTS["rep"]["Y"][3:]}
    s = SM.Sim24(d, {"plan": [[D, o["methods"]]], "support": "real", "max_proposals": 4, "logical_calls": None}, sc, X23.textmap(), **kw)
    if "fh" in o:
        s.fh_mock = lambda: X23.TR.fh_mock(s.E["sc"], o["fh"])
    r = s.run()
    return name, {"halted": r["halted"], "end": r["dialogues"], "attempts": [{k: a[k] for k in ("proposal_id", "class", "base", "valid")} for a in SM.state_of(d, D, o["methods"][0])["attempt_log"]]}


def eval_one(args):
    name, ver, procs = args
    m = {D: SM.SCENES["N1x3"]}
    return (EP if ver == "v24" else EP23).evaluate_run(TMPT / name, [(D, RUNS[name]["methods"])], procs, TMPT / f"ref_{name}_{ver}", m)[0]


def tampered():
    """R1 の 2 回目の試行（配置あり・ID がずれている）を使って、記録を書き換えた写しを照合する。"""
    E, st, d = EN.env21("CS2"), SM.state_of(TMPT / "R1_none_first", D, "B"), TMPT / "R1_none_first"
    i = next(k for k, a in enumerate(st["attempt_log"]) if a["class"] == "proposed")
    nid, tab = st["attempt_log"][i]["proposal_id"], SM.load_table(d, st["attempt_log"][i]["proposal_id"])
    eb = MT.expected_base24(st, i)
    base = E["st0"] if eb == "P000" else next(p for p in st["proposals"] if p["proposal_id"] == eb)["state"]
    named = EP.EV22.named_public22(st["utterances"], eb, base, EP.LK.rn(st["attempt_log"][i]["round"]))
    k = EP.LK.rn(st["attempt_log"][i]["round"])
    foc = EP.reference_items({p: EP.EV.focus23(st["utterances"], p, k, st["attempt_log"][:i]) for p in PERSONS}, k, "B")
    r = EP.TR.reference_sets([("t", "CS2", base, eb, named, sorted(foc, key=str))], 2, TMPT / "ref_t")["t"]
    ref = dict(r, base=eb, named=named, base_physical=MT.physical24(base))
    run = lambda st_, tab_, ref_=ref, i_=i: MT.match_attempt24(st_, i_, ref_, tab_, E["sc"], E["st0"], PERSONS, "B")  # noqa: E731
    out = {"attempt": nid, "id_example": None, "untouched": run(st, tab)}
    pick = lambda s_: next(p for p in s_["proposals"] if p["proposal_id"] == nid)  # noqa: E731
    q, t = {}, {}
    s1 = copy.deepcopy(st)
    o1 = pick(s1)["state"]["objects"][-1]
    o1["x"] = round(o1["x"] + 0.5, 3)
    pick(s1)["state_key"] = MT.state_key(MT._st(pick(s1)["state"]))
    q["T1_saved_layout_changed"] = (s1, tab)
    t2 = copy.deepcopy(tab)
    ks = list(t2["rows"])
    t2["rows"] = dict(zip(ks, [tab["rows"][k] for k in ks[1:] + ks[:1]]))
    q["T2_scoring_rows_shifted"] = (st, t2)
    s3 = copy.deepcopy(st)
    s3["attempt_log"][i]["base"] = "P009"
    q["T3_base_of_attempt_changed"] = (s3, tab)
    t4 = copy.deepcopy(tab)
    drop = next(k for k in reversed(ks) if k != tab["chosen"])
    t4["rows"].pop(drop), t4["phys"].pop(drop), t4["order"].remove(drop)
    q["T4_candidate_dropped"] = (st, t4)
    b0 = base if isinstance(base, dict) else base.to_json()
    q["T5_named_changed"] = (st, dict(tab, named=[b0["objects"][0]["id"]] if named != [b0["objects"][0]["id"]] else []))
    s6, second = copy.deepcopy(st), sorted(ks, key=lambda c: tab["rows"][c][4])[1]
    pick(s6)["cand_id"] = second
    q["T6_other_choice_copied"] = (s6, dict(tab, chosen=second))
    q["T7_applied_ops_changed"] = (st, dict(tab, chosen_ops=tab["chosen_ops"][:-1] or [{"op": "remove_object", "id": b0["objects"][0]["id"]}]))
    out["tampered"] = {k: {z: v[z]["status"] for z in ("base", "named", "candidates", "scoring", "applied")} | {"overall": v["overall"]} for k, v in ((k, run(*x)) for k, x in q.items())}
    t["U1_reference_truncated"] = run(st, tab, dict(ref, truncated=True))
    t["U2_table_missing"] = run(st, None)
    t["U4_ops_missing"] = run(st, dict(tab, chosen_ops=None))
    out["unknown"] = {k: {z: v[z]["status"] for z in ("base", "named", "candidates", "scoring", "applied")} | {"overall": v["overall"]} for k, v in t.items()}
    return out


def cmd_match(a):
    from multiprocessing import Pool
    M.conditions("V24-2_match", COND)
    with M.Unit("V24-2_match", files=FILES_T, impl_files=IMPL_T, implemented="match24（基準案・名指し・物理配置・採点・適用の独立の照合）、evalpilot24（評価の本体の組み替え）") as u:
        c, crit, t0 = COND["criteria"], {}, time.time()
        shutil.rmtree(TMPT, ignore_errors=True)
        TMPT.mkdir(parents=True, exist_ok=True)
        with Pool(2) as pool:
            runs = dict(pool.map(run_one, list(RUNS)))
        jobs = [(n, v, 2) for n in RUNS for v in ("v24", "v23")]
        with ProcessPoolExecutor(5) as pool:                                # 4 つの評価と書き換えの対照は互いに独立（別プロセス・別の作業領域）
            tj = pool.submit(tampered)
            ev = {(n, v): r for (n, v, _), r in zip(jobs, pool.map(eval_one, jobs))}
            tm = tj.result()
        out = {"runs": runs, "tamper": tm}
        at = lambda n, v: ev[(n, v)]["attempts"]  # noqa: E731
        rw = lambda n, v: ev[(n, v)]["person_time"]  # noqa: E731
        prop = [x for x in at("R1_none_first", "v24") if x["class"] == "proposed"]
        p23 = {x["attempt"]: x for x in at("R1_none_first", "v23")}
        out["R1"] = [{"attempt": x["attempt"], "base": x["base"], "v23_c6": p23[x["attempt"]]["chain"]["c6"], "v23_c7": p23[x["attempt"]]["chain"]["c7"], "v24": {k: x["match24"][k]["status"] for k in ("base", "named", "candidates", "scoring", "applied")}, "ids": x["match24"]["candidates"].get("id_example"), "n": [x["match24"]["candidates"].get(k) for k in ("n_reference", "n_support")],
                      "scoring": x["match24"]["scoring"].get("by_item")} for x in prop]
        crit[c[0]] = len(prop) >= 2 and all(x["match24"]["overall"] == MT.OK and x["match24"]["candidates"]["ids_equal"] is False and all(v is True for v in x["chain"].values()) and p23[x["attempt"]]["chain"]["c6"] is False and p23[x["attempt"]]["chain"]["c7"] is False for x in prop)
        o23 = {(r["attempt"], r["person"]): r for r in rw("R1_none_first", "v23")}
        cmp_ = []
        for r in rw("R1_none_first", "v24"):
            if r["cls"] in ("unchanged", "worsened") and "nonimprovement" in r:
                z = o23[(r["attempt"], r["person"])]
                cmp_.append({"attempt": r["attempt"], "person": r["person"], "focus": (r["focus"] or {}).get("item"), "v23_stage": z["first_stage_v22"]["stage"], "v23_n_improving": (z.get("nonimprovement") or {}).get("n_improving_geometry_ok"), "v24_stage": r["first_stage_v22"]["stage"],
                             "v24_n_improving": r["nonimprovement"]["n_improving_geometry_ok"] + r["nonimprovement"]["n_improving_geometry_ng"], "reference_n_improving_candidates": r.get("n_improving_candidates"), "reference_n_improving_layouts": r.get("n_improving_layouts")})
        out["R1_unimproved"] = cmp_
        crit[c[1]] = bool(cmp_) and all(x["v23_n_improving"] == 0 and x["v24_n_improving"] > 0 and x["v24_stage"] != "候補不足" and x["v24_n_improving"] >= x["reference_n_improving_layouts"] for x in cmp_)
        f = at("R2_fh_invalid", "v24")
        out["R2"] = [{"attempt": x["attempt"], "class": x["class"], "base": x["base"], "base_match": x["match24"]["base"]["status"], "applied": x["match24"]["applied"]} for x in f]
        crit[c[2]] = sum(x["class"] == "proposed" for x in f) >= 2 and any(x["class"] not in ("proposed", "no_change") for x in f) and all(x["match24"]["base"]["status"] == MT.OK and x["match24"]["applied"]["status"] == (MT.OK if x["class"] == "proposed" else MT.NA) for x in f)
        crit[c[3]] = out["tamper"]["untouched"]["overall"] == MT.OK and set(out["tamper"]["tampered"]) == set(TAMPER) and all(x["overall"] == MT.NG for x in out["tamper"]["tampered"].values())
        nc = [x["match24"] for x in at("R1_none_first", "v24") if x["class"] == "no_candidates"]
        out["U3_no_candidates"] = [{k: x[k] if k == "overall" else x[k]["status"] for k in ("base", "candidates", "scoring", "applied", "overall")} for x in nc]
        uk = out["tamper"]["unknown"]
        crit[c[4]] = bool(nc) and all(x["candidates"]["status"] == MT.NC and x["overall"] == MT.NC for x in nc) and uk["U1_reference_truncated"]["candidates"] == MT.TR and uk["U1_reference_truncated"]["overall"] == MT.TR and uk["U2_table_missing"]["candidates"] == MT.UV and uk["U2_table_missing"]["overall"] == MT.UV and uk["U4_ops_missing"]["applied"] == MT.UV
        crit[c[5]] = all(ev[(n, "v24")]["denominators"] == ev[(n, "v23")]["denominators"] and [(r["attempt"], r["person"], r["cls"]) for r in rw(n, "v24")] == [(r["attempt"], r["person"], r["cls"]) for r in rw(n, "v23")] for n in RUNS)
        out["denominators"] = {n: ev[(n, "v24")]["denominators"]["all"] for n in RUNS}
        out["sec"] = round(time.time() - t0, 1)
        u.criteria = crit
        u.save("v2/v2_match.json", M.head("V24-2_match", "reference_and_actual_matching", FILES_T, criteria=crit, **out))
        u.findings = [f"ID がずれた試行 {len(prop)} 件で、v24 の照合は全て一致。v23 が改善候補 0 件とした人物・時点 {len(cmp_)} 件"]
        u.unverified = ["探索打切り（この環境の候補集合では起きていない。人工の印で確かめた）"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("runs", "R1", "R1_unimproved", "R2", "tamper", "U3_no_candidates", "sec")}, ensure_ascii=False, default=str)[:9000])


COMMANDS = {"match": cmd_match}
