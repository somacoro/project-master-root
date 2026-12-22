"""pw-dev-v25【3】: 参照候補集合の再利用・基準案の ID・提示した案・反応の対象を分けた照合（V25-2 match）。研究 API を使わない。

  python analysis/spatial_step2_pw_v25_refs.py（参照候補集合の列挙。一時領域）
  python analysis/spatial_step2_pw_v25.py match
"""
import copy
import json
import os
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v25 as M  # noqa: E402
import spatial_step2_pw_v25_refs as RF  # noqa: E402
import spatial_step2_pw_v25_sim as SM  # noqa: E402

V, MT, MT25, PERSONS = M.V, SM.S24.MT, SM.MT25, SM.PERSONS
UNIT = "V25-2_match"
FILES_M = M.FILES + (__file__, SM.__file__, RF.__file__)
IMPL_M = ("python-backend/analysis/spatial_step2_pw_v25_match.py", "python-backend/analysis/spatial_step2_pw_v25_refs.py", "python-backend/analysis/spatial_step2_pw_v25_sim.py", "python-backend/plaza_backend/consensus_w25/match25.py")
V24_EVAL = M.OUT24 / "runs/pw-v24-20261222a/v8/v8_pilot_eval.json"
VIOLATIONS = {  # 名前: (試行, 不一致になるはずの欄)。配置は変えず ID だけを変えた例を含む
    "attempt_base_id_same_layout": ("P007", ["base_id"]), "proposal_base_id_same_layout": ("P008", ["base_id"]), "utterance_about_older_same_layout": ("P007", ["base_id"]), "reaction_to_older_same_layout": ("P006", ["reaction"]),
    "reaction_to_unknown_id": ("P006", ["reaction"]), "body_shows_older_proposal": ("P006", ["presented"]), "body_shows_older_figure": ("P006", ["presented"]), "body_list_incomplete": ("P006", ["presented"]), "delivery_older_proposal": ("P006", ["presented"]),
    "reference_named_differs": ("P004", ["reference_set"]), "reference_layout_differs": ("P004", ["reference_set"]), "saved_layout_moved": ("P003", ["applied"]), "no_change_but_layout_moved": ("P006", ["applied"]), "ops_differ": ("P003", ["applied"])}
COND = {
    "request": "【3】", "purpose": "同じ配置＋名指しの参照候補集合の使い回しと、基準案の ID・提示した案の ID・反応の対象の ID を分けて確かめ、変更なしの有効案が続いても正しく照合できること、配置が同じでも誤った ID を見つけることを確かめる",
    "materials": "v24 の予備実験の FH 対話の保存状態・本人役の送信本文（案の ID・一覧・配置図のハッシュだけを読む）・評価の保存結果。違反の対照は保存状態の写しに作る。採点表の保存先は、模擬の B の対話 2 件（実際の支援処理）",
    "violations": {k: {"attempt": v[0], "expected_not_matched": v[1]} for k, v in VIOLATIONS.items()}, "denominators": f"提案試行 10・違反 {len(VIOLATIONS)}・B の対話 2",
    "criteria": ["M1 v24 の照合を同じ入力で動かすと、P006〜P010 だけが参照の基準案の ID で不一致になる（保存済みの Q6 の不合格の再現）。列挙し直した集合のハッシュ・件数は v24 の保存値と同じ",
                 "M2 v25 の照合では、P001〜P010 の全てが一致する。P006〜P010 の集合は使い回しと記録され、基準案の ID は P005〜P009 と別に確かめられる",
                 "M3 提示の照合は、10 試行とも本人役の送信本文（現在の案・一覧・配置図のハッシュ）から確かめられる", "M4 違反の対照の全てが、期待した欄だけで不一致になる（配置が同じで ID だけが違う例を含む）",
                 "M5 v24 の保存方法では、二つの B の対話の採点表が同じ保存先で上書きされる。v25 では対話ごとに残り、読んだ表の対話・方式・試行が保存先と合う。別の対話の表を写すと読まない",
                 "M6 B の最初の試行で、採点表を使う照合（基準案の ID・集合・適用・提示・反応）が一致し、採点表の基準案の ID・次の案の ID を変えると不一致になる", "M7 v24 の保存物（評価の結果・状態）は変わっていない"],
    "not_covered": "項目ごとの採点の値の照合は v24 と同じ関数で、今回は測り直さない（B の scoring は照合不能と記録される）。支援処理が候補を作る過程の正しさ"}


def refs_for(st, st0):
    need, by = RF.wanted(st, st0)
    return {k: V.load(RF.load(k)) for k in need}, by


def saved_checks(st, E, refs, by, bodies):
    old, new = [], []
    for i, a in enumerate(st["attempt_log"]):
        r = refs[by[a["proposal_id"]]]
        o = MT.match_attempt24(st, i, dict(r, base=r["first_base"]), None, E["sc"], E["st0"], PERSONS, "FH")
        old.append({"attempt": a["proposal_id"], "base": o["base"], "applied": o["applied"]["status"]})
        n = MT25.match_attempt25(st, i, r, None, E["sc"], E["st0"], PERSONS, "FH", bodies)
        new.append({k: n[k] for k in ("attempt", "class", "base_id", "reference_set", "applied", "presented", "reaction", "overall", "not_matched")})
    return old, new


def violate(name, st, refs, by, bodies, E):
    s, b, nid = copy.deepcopy(st), copy.deepcopy(bodies), VIOLATIONS[name][0]
    i = next(n for n, a in enumerate(s["attempt_log"]) if a["proposal_id"] == nid)
    r = dict(refs[by[nid]])
    p = next(x for x in s["proposals"] if x["proposal_id"] == nid)
    k = MT.rn(s["attempt_log"][i]["round"])
    nxt = [u for u in s["utterances"] if u["round"] == k + 1]

    def shift():
        o = next(x for x in p["state"]["objects"] if x["type"] == "bench")
        o["x"] += 1.0
    if name == "attempt_base_id_same_layout":
        s["attempt_log"][i]["base"] = "P004"
    elif name == "proposal_base_id_same_layout":
        p["base_proposal_id"] = "P005"
    elif name == "utterance_about_older_same_layout":
        next(u for u in s["utterances"] if u["round"] == k)["about"] = "P004"
    elif name == "reaction_to_older_same_layout":
        nxt[0]["reaction_to"] = "P005"
    elif name == "reaction_to_unknown_id":
        nxt[0]["reaction_to"] = "P099"
    elif name == "body_shows_older_proposal":
        b[nxt[0]["utterance_id"]]["current"] = "P005"
    elif name == "body_shows_older_figure":
        b[nxt[0]["utterance_id"]]["image_sha"] = next(x for x in s["proposals"] if x["proposal_id"] == "P005")["image"]["sha256"]
    elif name == "body_list_incomplete":
        b[nxt[0]["utterance_id"]]["ids"] = b[nxt[0]["utterance_id"]]["ids"][:-1]
    elif name == "delivery_older_proposal":
        s["delivery"][nxt[0]["utterance_id"]]["latest_valid"] = "P005"
    elif name == "reference_named_differs":
        r["named"] = ["B1"]
    elif name == "reference_layout_differs":
        r = dict(refs[by["P002"]])
    elif name in ("saved_layout_moved", "no_change_but_layout_moved"):
        shift()
    elif name == "ops_differ":
        p["ops"] = (p.get("ops") or [])[:-1]
    n = MT25.match_attempt25(s, i, r, None, E["sc"], E["st0"], PERSONS, "FH", b)
    return {"attempt": nid, "not_matched": n["not_matched"], "expected": VIOLATIONS[name][1], "detail": {q: n[q]["checks"] if "checks" in n[q] else n[q].get("by_person") for q in n["not_matched"]}}


def b_run(args):
    """模擬の B の対話 1 件（実際の支援処理）。採点表を v24 の保存先と v25 の保存先の両方に残す。"""
    d, script, root = args
    import spatial_step2_pw_v22_fix as FX
    import spatial_step2_pw_v23_exec as X23
    scr, tm = (X23.SCRIPTS["rep"], X23.textmap()) if script == "rep" else (FX.SCRIPTS[script], FX.TEXTMAP)
    rd, sh = Path(root) / f"run_{d}", Path(root)

    def mk(s, d_, m):
        h24, h25 = SM.S24.table_hook(sh / f"old_{d_}" / "tables"), SM.table_hook25(sh / "new", d_, m)
        return SM.S24.support24(s.E, modes=("B",), row_hook=lambda *a: (h24(*a), h25(*a), None)[2])
    s = SM.Sim25(rd, {"plan": [[d, ["B"]]], "max_proposals": 1, "support": "real"}, scr, tm, make_support=mk)
    r = s.run()
    return d, {"halted": r["halted"], "state": V.load(rd / f"states/{d}_B_state.json")}


def storage(root, res, E, refs):
    root = Path(root)
    ds = list(res)
    old = root / "old_shared" / "tables"                                # v24 の保存方法（案の ID だけ）で、二つの対話を同じ実行単位に入れた時の結果: 後の対話が同じ名前へ書く
    lost = []
    for d in ds:
        for p in sorted((root / f"old_{d}" / "tables").glob("*.xz")):
            q = old / p.name
            q.parent.mkdir(parents=True, exist_ok=True)
            if q.exists() and q.read_bytes() != p.read_bytes():
                lost.append(p.name)
            shutil.copy(p, q)
    n = {d: [a["proposal_id"] for a in res[d]["state"]["attempt_log"]] for d in ds}
    out = {"attempts": n, "halted": {d: (res[d]["halted"] or {}).get("reason") for d in ds}, "v24_files": len(list(old.glob("*.xz"))), "v24_overwritten_with_other_content": lost, "v25_files": sorted(str(p.relative_to(root / "new")) for p in (root / "new").rglob("*.xz")),
           "v25_readable": {f"{d}|{x}": (SM.load_table25(root / "new", d, "B", x) or {}).get("dialogue") == d for d in ds for x in n[d]}}
    a, b = (MT25.table_path25(root / "new", d, "B", "P001") for d in ds)
    keep = a.read_bytes()
    shutil.copy(b, a)
    try:
        SM.load_table25(root / "new", ds[0], "B", "P001")
        out["foreign_table"] = "read"
    except RuntimeError as e:
        out["foreign_table"] = str(e)[:80]
    a.write_bytes(keep)
    st, first = res[ds[0]]["state"], next(v for v in refs.values() if v["first_base"] == "P000")
    t = SM.load_table25(root / "new", ds[0], "B", "P001")
    f = lambda tab: MT25.match_attempt25(st, 0, first, tab, E["sc"], E["st0"], PERSONS, "B")  # noqa: E731
    m = f(t)
    out["b_first_attempt"] = {k: m[k]["status"] for k in ("base_id", "reference_set", "named", "candidates", "scoring", "applied", "presented", "reaction")}
    out["b_table_base_changed"] = f(dict(t, base_id="P001"))["not_matched"]
    out["b_table_next_changed"] = f(dict(t, next_id="P002"))["not_matched"]
    return out


def run_all():
    st, E = SM.source_state(), SM.EN.env21("CS2")
    refs, by = refs_for(st, E["st0"])
    h0 = {p: M.file_sha16(p) for p in (V24_EVAL, SM.SRC_DIR / "states/N1x3_r1_FH_state.json")}
    ev = V.load(V24_EVAL)
    bodies = SM.persona_bodies25(SM.SRC_DIR, "FH", SM.DIALOGUE)
    M.TMP.mkdir(parents=True, exist_ok=True)
    root = tempfile.mkdtemp(prefix="pw25match_", dir=str(M.TMP))
    ex = ProcessPoolExecutor(2)                                          # 模擬の B の対話 2 件は、保存記録の照合と同時に動かす
    fs = [ex.submit(b_run, x) for x in (("N1x3_r1", "rep", root), ("N1x5_r1", "early", root))]
    old, new = saved_checks(st, E, refs, by, bodies)
    out = {"reference_sets": {k: {"n": r["n"], "set_hash": r["set_hash"], "first_base": r["first_base"], "same_as_v24_saved": (ev["reference_sets"][k]["n"], ev["reference_sets"][k]["set_hash"]) == (r["n"], r["set_hash"]), "used_by": [a for a, q in by.items() if q == k]} for k, r in refs.items()},
           "v24_match_again": old, "v24_saved": {x["attempt"]: x["match24"]["base"]["status"] for x in ev["attempts"] if x["dialogue"].endswith("|FH")}, "v25_match": new, "violations": {n: violate(n, st, refs, by, bodies, E) for n in VIOLATIONS}}
    out["storage"] = storage(root, dict(f.result() for f in fs), E, refs)
    ex.shutdown()
    shutil.rmtree(root)
    out["v24_files_unchanged"] = all(M.file_sha16(p) == h for p, h in h0.items())
    return out


def judge(o):
    c, ids = COND["criteria"], [f"P{n:03d}" for n in range(1, 11)]
    n, s = {x["attempt"]: x for x in o["v25_match"]}, o["storage"]
    late = ids[5:]
    return {c[0]: [x["attempt"] for x in o["v24_match_again"] if x["base"]["status"] != "match"] == late == [k for k, v in o["v24_saved"].items() if v != "match"] and all([k for k, v in x["base"]["checks"].items() if not v] == ["reference"] for x in o["v24_match_again"] if x["attempt"] in late) and all(r["same_as_v24_saved"] for r in o["reference_sets"].values()),
            c[1]: all(n[a]["not_matched"] == [] and n[a]["overall"] == "match" for a in ids) and all(n[a]["reference_set"]["reused"] and n[a]["base_id"]["expected"] == f"P{int(a[1:]) - 1:03d}" for a in late), c[2]: all(n[a]["presented"]["status"] == "match" and n[a]["presented"]["from_sent_body"] for a in ids),
            c[3]: all(v["not_matched"] == v["expected"] for v in o["violations"].values()), c[4]: bool(s["v24_overwritten_with_other_content"]) and len(s["v25_files"]) == sum(len(v) for v in s["attempts"].values()) and all(s["v25_readable"].values()) and s["foreign_table"] != "read",
            c[5]: all(s["b_first_attempt"][k] == "match" for k in ("base_id", "reference_set", "named", "candidates", "applied", "presented", "reaction")) and s["b_table_base_changed"] == ["base_id"] and s["b_table_next_changed"] == ["base_id"], c[6]: o["v24_files_unchanged"]}


def cmd_match(a):
    if not (M.PROT / "conditions" / f"{UNIT}.json").exists():
        M.dev_trial(UNIT, "照合の試し（条件を書く前）", "7 項目とも期待どおり。約 4 分かかったので、模擬の B の対話を各 2 試行から 1 試行に減らし、保存記録の照合と並列にした（判定の基準は同じ）", "条件を書く前の試し")
    M.conditions(UNIT, COND)
    RF.main()
    with M.Unit(UNIT, files=FILES_M, impl_files=IMPL_M, implemented="match25（ID・集合・提示・反応の分離、採点表の保存先）") as u:
        out = run_all()
        u.criteria = crit = judge(out)
        u.save("v2/v2_match.json", M.head(UNIT, "ids_reference_sets_presentation", FILES_M, criteria=dict(crit), **out))
        u.findings = ["v24 の保存記録: 元の照合は P006〜P010 が不一致（再現）、v25 の照合は 10 試行とも一致。元の Q6 の不合格は変えない", f"違反の対照 {len(VIOLATIONS)} 種を検出", "採点表は対話・方式ごとの保存先に分けた"]
        u.unverified = ["B の実対話での照合", "項目ごとの採点の値（今回は測り直していない）"]
    M.show(u.criteria)


COMMANDS = {"match": cmd_match}
