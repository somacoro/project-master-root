"""pw-dev-v26 V26-1: v25 の保存値の再現（規則を全て無効）と、I′ の根拠の番号ごとの追跡。無送信。"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spatial_step2_pw_v26 as M  # noqa: E402
import spatial_step2_pw_v26_lib as L  # noqa: E402
from plaza_backend.consensus_w26 import trace26 as TR  # noqa: E402

V, UNIT = M.V, "V26-1_repro"
FILES_T = M.FILES + (L.__file__, __file__, TR.__file__)
IMPL_T = ("python-backend/analysis/spatial_step2_pw_v26.py", "python-backend/analysis/spatial_step2_pw_v26_lib.py", "python-backend/analysis/spatial_step2_pw_v26_trace.py", "python-backend/analysis/spatial_step2_pw_v26_gen.py",
          "python-backend/plaza_backend/consensus_w26/pipeline26.py", "python-backend/plaza_backend/consensus_w26/downstream26.py", "python-backend/plaza_backend/consensus_w26/trace26.py")
COND = {"request": "【2】", "prereg": "prereg_v26.json の units.V26-1_repro", "compare_keys": ["n_candidates", "chosen_ops", "n_unmet_by_all", "scored", "weights", "levels", "rejected", "held"],
        "reference": "v25/runs/pw-v25-20261222a/v8/v8b_stages.json の scoring（3 条件）", "tolerance": "保存値と完全に一致（丸めは保存値の桁）", "counts": {"main_expected": 24, "distinct_evidence": 21, "evidence": 23},
        "trace": "規則は trace だけを有効にし、解釈・記録・採点が無効の時と同じことを確かめてから、番号を付けた表を作る",
        "criteria": ["R1 3 条件の全ての欄が保存値と一致", "R2 24／21／23", "R3 根拠 23 件に 1 行ずつ。一意でない結び付きの数を記録", "R4 状態の欄が分かれている", "R5 trace だけを有効にしたイベントが、番号の欄を除いて無効の時と同じ"]}


def person_of(uid):
    return uid.split("-")[1]


def case_of(uid):
    return next((c for c, us in L.CASES.items() if uid in us), None)


def table(rules, job_suffix):
    """規則の組ごとの追跡の表（23 行）。採点は job の保存した行から読む。"""
    out = []
    for us in list(L.CASES.values()) + [["round3-Y"]]:
        rec = L.interpret_only(us, rules)
        events = [x["event"] for x in rec["event_log"]["events"]]
        det = rec["rounds"][-1]["records_detail26"]
        base = chosen = None
        c = case_of(us[0])
        if c:
            d = L.load_rows(f"{c}_{job_suffix}")
            base = next(r for r in d["rows"] if r["n_edits"] == 0)
            chosen = next(r for r in d["rows"] if r["cand_id"] == d["chosen"])
        for uid in us:
            idx = raw_rejected(rec, uid, rules)
            for i, e in enumerate(L.evidence(uid)):
                out.append(TR.row_of(uid, person_of(uid), i + 1, e, events, idx, det.get(person_of(uid)), base, chosen))
    return out


def raw_rejected(rec, uid, rules):
    """検証で棄却された根拠の、元の応答での番号（0 から）。"""
    raws = []
    for x in rec["event_log"]["events"]:
        e = x["event"]
        if e.get("utterance_id") == uid and e.get("validation_rejected"):
            raws += list(e.get("rejected_raw") or [])
    ev = L.evidence(uid)
    keys = {json.dumps([r.get("span"), r.get("item"), r.get("type")], ensure_ascii=False) for r in raws if isinstance(r, dict)} | {json.dumps([(r.get("raw") or {}).get(k) for k in ("span", "item", "type")], ensure_ascii=False) for r in raws if isinstance(r, dict) and isinstance(r.get("raw"), dict)}
    return {i for i, r in enumerate(ev) if json.dumps([r.get("span"), r.get("item"), r.get("type")], ensure_ascii=False) in keys}


def strip(e):
    return {k: v for k, v in e.items() if k != "evidence_ref26"}


def counts24():
    d, _ = L.saved()
    main = [(u, q["id"], q["evidence"]) for u, x in d["utterances"].items() for q in x["compared"]["expected"] if q["main"]]
    return {"main_expected": len(main), "obtained": sum(1 for m in main if m[2] is not None), "distinct_evidence": len({(m[0], m[2]) for m in main}), "evidence": sum(len(x["raw_evidence"]) for x in d["utterances"].values()), "map": [[u, i, n + 1] for u, i, n in main]}


def cmd_repro(a):
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES_T, impl_files=IMPL_T, implemented="保存値の再現と、根拠の番号ごとの追跡") as u:
        res = L.run_jobs([f"{c}_off" for c in L.CASES], a.procs if a.procs <= 3 else 3)
        ref = {tuple(x["utterances"]): x for x in L.saved()[1]["scoring"]}
        cmp_ = {}
        for c, us in L.CASES.items():
            new, old = res[f"{c}_off"], ref[tuple(us)]
            cmp_[c] = {k: json.loads(json.dumps(new[k], ensure_ascii=False)) == old[k] for k in COND["compare_keys"]}
        n = counts24()
        same_ev = True
        for us in list(L.CASES.values()) + [["round3-Y"]]:
            r0, r1 = L.interpret_only(us, {}), L.interpret_only(us, {"trace": True})
            same_ev &= [strip(x["event"]) for x in r0["event_log"]["events"]] == [strip(x["event"]) for x in r1["event_log"]["events"]]
        rows_ = table({"trace": True}, "off")
        amb = [[x["utterance_id"], x["n"]] for x in rows_ if any(e["ambiguous"] for e in x["events"])]
        no_ev = [[x["utterance_id"], x["n"], x["state"]] for x in rows_ if not x["events"]]
        exp = {}
        for uid, i, k in n["map"]:
            exp.setdefault((uid, k), []).append(i)
        for x in rows_:
            x["expected_ids"] = exp.get((x["utterance_id"], x["n"]), [])
        st = {}
        for x in rows_:
            st[x["state"]] = st.get(x["state"], 0) + 1
        u.criteria = {COND["criteria"][0]: all(all(v.values()) for v in cmp_.values()), COND["criteria"][1]: (n["main_expected"], n["distinct_evidence"], n["evidence"]) == (24, 21, 23),
                      COND["criteria"][2]: len(rows_) == 23, COND["criteria"][3]: all({"acceptance", "record_keys", "utility", "floor", "place_kept", "state"} <= set(x) for x in rows_), COND["criteria"][4]: same_ev}
        u.save("v1/v1_repro.json", M.head(UNIT, "saved_data_check", FILES_T, criteria=dict(u.criteria), compare=cmp_, counts=n, jobs={k: {q: v[q] for q in ("n_candidates", "chosen", "chosen_ops", "weights", "scored", "levels", "n_unmet_by_all", "n_candidate_generation", "sec")} for k, v in res.items()},
                                          ambiguous=amb, no_event=no_ev, state_labels=TR.STATE_JA, state_counts=st, rows=rows_, note="規則は全て無効（v25 と同じ処理）。選択案は採点の対象を確かめる計算で、B の対話の結果ではない"))
        u.findings = [f"3 条件の保存値と一致 {sum(all(v.values()) for v in cmp_.values())}/3", f"根拠 23 件の状態 {st}・一意でない結び付き {len(amb)}・イベントのない根拠 {len(no_ev)}"]
    M.show(u.criteria)
    print(json.dumps({"cmp": cmp_, "states": st, "amb": amb, "no_event": no_ev}, ensure_ascii=False))


COMMANDS = {"repro": cmd_repro}
