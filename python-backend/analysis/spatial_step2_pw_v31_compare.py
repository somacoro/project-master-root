"""pw-dev-v31 の対話の後の分析（評価側だけ。支援側・本人役へ戻さない。送信しない）。依頼■5〜■7。条件と判定基準は protocol/prereg_v31.json（送信前に固定）。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_compare.py packet <実行の保存先> <対話>            … 意味の判断の束（各発話の時点までに本人が見た公開情報だけ）
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_compare.py judge  <実行の保存先> <対話> <判断.json>  … 判断を固定する（抽出・選択の結果を読む前。一度だけ）
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_compare.py run    <実行の保存先> <対話>            … 全時点の 4 条件・抽出から選択までの記録・候補の追跡（実対話では、判断の固定の後だけ）
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_compare.py off    <実行の保存先> <対話> <案> <X|Y>  … 一人ずつ比較を外す事後の確認（二人の比較が同時に使われ、第一候補が変わった時だけ）
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_compare.py f1     <実行の保存先> <対話> <案>        … 条件つきの譲歩の後に言い直しがあった時点だけ、譲歩の失効（v30 の F1）を入れた時との差を見る
保存した応答と公開の履歴を、実対話と同じ支援処理に通して候補と評価を作り直し、保存した採点表と照合してから、重みの計算への入力だけを替える。支援処理・送信・対話の状態は変えない。
"""
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import numpy as np  # noqa: E402
import spatial_step2_pw_v31_lib as M  # noqa: E402
import spatial_step2_pw_v31_sim as SM  # noqa: E402
from plaza_backend.consensus_w31 import compare31 as C31  # noqa: E402

sys.argv = _A
V, LV29, MT29, SP29, RN29, EN, PERSONS = M.V, SM.LV29, SM.MT29, SM.SP29, SM.RN29, SM.EN, SM.PERSONS
CMP_TYPES = ("importance_comparison", "situational_priority", "conditional_concession")
NEAR_TYPES = ("emphasis", "tolerance", "not_required", "sufficiency", "withdrawal", "retain_part", "op_request", "restore_request")
KINDS = ("direct_comparison", "indirect_comparison", "conditional_concession", "both_or_maintain", "order_or_this_time", "undecidable_or_multiple", "none")


# ------------------------------------------------------------------------------------ 保存した時点の作り直し
def upto(st, a):
    """試行 a（attempt_log の行）を選ぶ直前の状態。それより後の発話・案・記録は渡さない。"""
    k, n = int(a["round"][5:]), a["attempt_index"] - 1
    us = [copy.deepcopy(u) for u in st["utterances"] if u["round"] <= k]
    ids = {u["utterance_id"] for u in us}
    props = copy.deepcopy(st["proposals"][:n])
    pid = {p["proposal_id"] for p in props}
    return {"k": k, "method": st["method"], "utterances": us, "iprime": {u: v for u, v in st["iprime"].items() if u in ids}, "proposals": props, "attempt_log": copy.deepcopy(st["attempt_log"][:n]), "support_trace": {q: v for q, v in st["support_trace"].items() if q in pid}}


def replay(st, a, origin, n_proc=4, E=None):
    """1 回の選択を、実対話と同じ支援処理に通す（無送信）。score29・choose29 の引数と、採点表に保存する内容を取り出す。"""
    s, box = upto(st, a), {"score": []}
    f0, g0 = LV29.SL.score29, LV29.choose29

    def score(**kw):
        box["score"].append(kw)
        return f0(**kw)

    def choose(ev, cands, pms, og, base_cand, settings, **kw):
        box.update(cands=cands, choose=kw)
        return g0(ev, cands, pms, og, base_cand, settings, **kw)
    runner = type("Carry", (RN29.Runner29,), {"__init__": lambda self: None})()                # 次の巡へ渡す記録（改善機会など）を、実対話と同じ関数で作る。対話は進めない
    runner.state = s
    support = SP29.make_support29(E or EN.env21(SM.CS), EN.KB.INT12, cs_name=SM.CS, spec_cs=None, modes=SM.MODES, iprime_version=SM.IP29.IPRIME29_VERSION, origin=origin, rules26=SM.RULES26, rules28=SM.RULES28, selection_rule=SM.SELECTION_RULE, stage29=SM.STAGE, lam29=SM.LAM, n_proc29=n_proc,
                                   sink29=lambda x: box.update(table=x))
    outs = {u: json.loads(v["raw"]) for u, v in s["iprime"].items() if v.get("raw")}
    fails = {u: {"kind": "technical_failure", "detail": (v.get("error") or {}).get("kind") if isinstance(v.get("error"), dict) else str(v.get("error"))} for u, v in s["iprime"].items() if v.get("status") == "technical_failure"}
    LV29.SL.score29, LV29.choose29 = score, choose
    try:
        prop = support(s["utterances"], outs, fails, s["proposals"], s["attempt_log"], s["k"], s["method"], a["proposal_id"], runner.support_carry())
    finally:
        LV29.SL.score29, LV29.choose29 = f0, g0
    return dict(box, prop=prop, s=s)


def split(kw):
    """score29 の引数から、4 条件で替える r・段階・係数を分ける。"""
    kw = dict(kw)
    return kw.pop("r"), kw.pop("stage"), kw.pop("lam"), kw


def same_table(run_dir, d, m, nid, box, res):
    """B+R の採点を、保存した採点表・状態と照合する。値は丸めずに比べる。"""
    arr, meta = MT29.load29(run_dir, d, m, nid)
    t = box["table"]
    ck = {"cand_id": list(t["cand_id"]) == meta["cand_id"], "ops": json.loads(json.dumps(t["ops"])) == meta["ops"], "total": np.array_equal(res["total"], arr["total"]), "F": np.array_equal(res["F"], arr["F"]), "rank": np.array_equal(res["rank"], arr["rank"]),
          "geom": np.array_equal(t["geom"], arr["geom"]), "U": all(np.array_equal(res["per"][p]["U"], arr[f"U:{p}"]) for p in res["persons"]), "columns": sorted("col:" + k for k in t["columns"]) == sorted(k for k in arr if k.startswith("col:")) and all(np.array_equal(v, arr["col:" + k], equal_nan=True) for k, v in t["columns"].items()),
          "satisfaction": all(np.array_equal(v, arr[f"s:{p}|{k}"]) for p in res["persons"] for k, v in res["per"][p]["s"].items())}
    return ck


def same_state(st, nid, box, res):
    v = ((st["support_trace"].get(nid) or {}).get("selection29") or {}).get("B") or {}
    p = next((x for x in st["proposals"] if x["proposal_id"] == nid), {})
    ids = list(box["table"]["cand_id"])
    ch = None if res["chosen"] is None else ids[res["chosen"]]
    j = lambda x: json.loads(json.dumps(x))  # noqa: E731
    return {"chosen": ch == v.get("chosen"), "cand_id": p.get("cand_id") == ch, "state_key": not p.get("valid") or p.get("state_key") == box["prop"].get("state_key"),
            "weights": all(j(res["per"][q]["weights"][k]) == v["persons"][q][k] for q in res["persons"] for k in ("b", "w", "r_used", "dropped", "original_conflict"))}


def attempts(st):
    return [a for a in st["attempt_log"] if a["proposal_id"] in st["support_trace"]]


def origin_of(st):
    xs = {((p.get("provenance") or {}).get("output_origin")) for p in st["proposals"]}
    return xs.pop() if len(xs) == 1 else "mock"


def each(run_dir, d, m, rows, what, jobs=None, n_proc=2):
    """選択ごとに独立なので、別の処理に分けて同時に動かす（結果は 1 つずつの時と同じ）。what: record（分析の記録）・check（照合の真偽だけ）。"""
    n_proc = int(os.environ.get("PW31_CMP_NPROC") or n_proc)                 # 1 選択の計算に使う処理の数（結果は変わらない）
    tmp = Path(tempfile.mkdtemp(prefix="cmp31_", dir=str(M.TMP if M.TMP.exists() else M.TMP.parent)))

    def go(a):
        f = tmp / f"{a['proposal_id']}.json"
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "one", str(run_dir), d, m, a["proposal_id"], what, str(n_proc), str(f)], capture_output=True, text=True, cwd=HERE.parent, env=dict(os.environ, PLAZA_API_DISABLED="1"), stdin=subprocess.DEVNULL)
        if r.returncode:
            raise RuntimeError(f"{a['proposal_id']}: {r.stderr[-1500:]}")
        return json.loads(f.read_text(encoding="utf-8"))
    try:
        with ThreadPoolExecutor(jobs or int(os.environ.get("PW31_CMP_JOBS") or 4)) as ex:
            return list(ex.map(go, rows))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def one(run_dir, d, m, nid, what, n_proc, out):
    st, E = SM.state_of(run_dir, d, m), EN.env21(SM.CS)
    a = next(x for x in st["attempt_log"] if x["proposal_id"] == nid)
    if what == "check":
        box = replay(st, a, origin_of(st), n_proc, E)
        r, stage, lam, kw = split(box["score"][0])
        res = C31.four31(kw, r, stage, lam)[C31.ACTUAL]
        x = {"ok": all(same_table(run_dir, d, m, nid, box, res).values()) and all(same_state(st, nid, box, res).values())}
    else:
        x = select_record(run_dir, d, m, st, a, n_proc, E)
    Path(out).write_text(json.dumps(x, ensure_ascii=False, default=str), encoding="utf-8")


def reproduce(run_dir, d, m="B"):
    """第 2 対話へ移る条件に使う。保存物が揃い、保存した採点と第一候補が再現できるか。中身（配置・比較・重み）は返さない。"""
    run_dir, st, todo, comp = Path(run_dir), SM.state_of(run_dir, d, m), [], []
    for a in st["attempt_log"]:
        nid = a["proposal_id"]
        p = next((x for x in st["proposals"] if x["proposal_id"] == nid), None)
        has = p is not None and nid in st["support_trace"] and all(q.exists() for q in MT29.paths29(run_dir, d, m, nid)) and (not p.get("valid") or (run_dir / p["image"]["path"]).exists())
        comp.append(has)
        todo += [a] if has else []
    ok = [x["ok"] for x in each(run_dir, d, m, todo, "check")]
    return {"n": len(comp), "complete": bool(comp) and all(comp), "ok": len(ok) == len(comp) and all(ok)}


# ------------------------------------------------------------------------------------ 抽出から記録まで（■5）
def extraction(st, s, box):
    """その時点までの I′ の根拠のうち、比較・譲歩・優先に関わるものと、人物別の記録・重みの計算への渡り方。"""
    ev_rows, store = [], box["choose"]["store"]
    base = box["choose"]["base_id"]
    kw = box["score"][0]
    passed = {(p, c["ev_id"]): c for p in kw["persons"] for c in kw["comparisons"].get(p) or []}
    tr = {x["utterance_id"]: x for x in box["prop"]["support_trace20"]["interpretation"]}
    for u in s["utterances"]:
        raw = (s["iprime"].get(u["utterance_id"]) or {}).get("raw")
        for i, e in enumerate((json.loads(raw).get("evidence") or []) if raw else [], 1):
            if e.get("type") in CMP_TYPES + NEAR_TYPES:
                r28 = (tr.get(u["utterance_id"]) or {}).get("receiver28") or {}
                x = next((q for q in r28.get("evidence") or [] if q.get("index") == i), {})
                ev_rows.append({"utterance_id": u["utterance_id"], "person": u["person"], "index": i, "type": e["type"], "is_comparison": e["type"] in CMP_TYPES, "span": e.get("span"), "span_in_text": bool(e.get("span")) and e["span"] in (u.get("text") or ""), "item": e.get("item"), "comparison": e.get("comparison"), "concession": e.get("concession"),
                                "persistence": e.get("persistence"), "condition_text": e.get("condition_text"), "change_marker": e.get("change_marker"), "receiver": {q: x.get(q) for q in ("state", "handled", "events")}, "rejected": [q for q in r28.get("rejected") or [] if q.get("index") == i], "held": [q for q in r28.get("held") or [] if q.get("index") == i]})
    recs = []
    for p in kw["persons"]:
        ps = store.p[p]
        src = {e.get("ev_id"): e for e in ps.evidence}
        _, aside, conflicts = store.situational_effective(p, base)
        why = {x["ev_id"]: x["reason"] for x in aside}
        rows = [("persistent", c, c["status"]) for c in ps.comparisons] + [("this_turn", e, "active" if e.get("base_proposal_id") == base else "expired（前の案の時だけ）") for e in ps.lists["situational"]]
        for kind, c, status in rows:
            pair = c.get("comparison") or c
            e = src.get(c["ev_id"]) or c
            recs.append({"person": p, "ev_id": c["ev_id"], "period": kind, "status": status, "preferred": pair["preferred"], "over": pair["over"], "utterance_id": e.get("utterance_id"), "span": e.get("span"), "base_proposal_id": e.get("base_proposal_id"), "passed_to_weights": (p, c["ev_id"]) in passed, "set_aside_reason": why.get(c["ev_id"]), "conflict": [x["kind"] for x in conflicts if x["ev_id"] == c["ev_id"]]})
    crit = [{"person": p, "item": c["item"], "scope_key": c["scope_key"], "type": c["type"], "relief_if": c.get("relief_if"), "relief_all": c.get("relief_all")} for p in kw["persons"] for c in kw["criteria"][p] if c.get("relief_if") or c.get("relief_all")]
    built = {p: v["concessions"] for p, v in (box["prop"]["support_trace20"]["selection29"]["B"]["persons"]).items() if v.get("concessions")}
    return {"iprime_evidence": ev_rows, "person_records": recs, "concessions": built, "relief_in_criteria": crit}


# ------------------------------------------------------------------------------------ 候補の追跡（■7）
def plan_view(i, box, res, kw):
    """候補 i の、人・評価ごとの満足度と生の量（編集前→候補）、4 条件の重みでの推定の効用。"""
    src, R = kw["src"], res[C31.ACTUAL]
    out = {"cand_id": box["table"]["cand_id"][i], "ops": box["table"]["ops"][i], "n_edits": int(kw["n_edits"][i]), "geometry_violations": int(kw["geom"][i]), "hard_unmet": int(R["hard_unmet"][i]), "named_unmet": int(R["named_unmet"][i]),
           "rank": {c: int(res[c]["rank"][i]) for c in res}, "F_plus_M": {c: float(res[c]["total"][i]) for c in res}, "U": {c: {p: float(res[c]["per"][p]["U"][i]) for p in kw["persons"]} for c in res}, "items": {}}
    for p in kw["persons"]:
        rows = []
        for parent, xs in R["per"][p]["subs"].items():
            for x in xs:
                c = x["c"]
                v = None if c["type"] in ("waived", "op_binary") else src.col(c["item"], c["scope"])
                b = None if v is None else src.base(c["item"], c["scope"])
                n = None if v is None else float(v[i])
                rows.append({"parent": parent, "item": c["item"], "scope_key": c["scope_key"], "type": c["type"], "s": round(float(x["s"][i]), 6), "base_value": b, "value": n, "change": None if b is None or n is None else ("増" if n > b + 1e-9 else "減" if n < b - 1e-9 else "同じ"), "relief": bool(c.get("relief_if") or c.get("relief_all")), "utterance_ids": c["utterance_ids"]})
        out["items"][p] = rows
    return out


def improvement(i, box, res, kw):
    """項目ごとに、選ばれた案より満足度の高い候補があるか。ない・制約で外れる・評価の順で下になる・測定不能を分ける。"""
    R, g = res[C31.ACTUAL], np.asarray(kw["geom"])
    ok = (g == 0) & (R["hard_unmet"] == 0)
    out = []
    for p in kw["persons"]:
        for parent, s in R["per"][p]["s"].items():
            up = s > s[i] + 1e-9
            q = up & ok
            row = {"person": p, "parent": parent, "s_chosen": round(float(s[i]), 6), "s_max_in_set": round(float(s[ok].max()), 6) if ok.any() else None, "n_better_any": int(up.sum()), "n_better": int(q.sum())}
            if q.any():
                j = int(np.where(q)[0][np.argmin(R["rank"][q])])
                why = LV29.SL.why_below(R, j, i, g, np.asarray(kw["n_edits"]), np.asarray(kw["tie_rank"]))
                row["best_better"] = {"cand_id": box["table"]["cand_id"][j], "rank": int(R["rank"][j]), "s": round(float(s[j]), 6), "F_plus_M_gap": round(float(R["total"][j] - R["total"][i]), 9), "why_below": why, "U": {x: float(R["per"][x]["U"][j]) for x in kw["persons"]}}
                row["class"] = {"named_op": "名指しの操作の段で下", "F_plus_M": "評価（F+M）で下", "n_edits": "編集数で下", "tie": "同点の規則で下"}.get(why, why)
            else:
                row["class"] = "幾何か明示の必須で外れる" if up.any() else "候補集合の中に改善がない"
            out.append(row)
    return {"rows": out, "unmeasured": [dict(x, **{"class": "測定不能"}) for x in R["held"]], "note": "『候補集合の中に改善がない』は、この選択の候補（最大 2 編集）の中にないという意味で、配置として不可能という意味ではない"}


def outcomes(rows):
    """最後の選択の時点の評価の項目ごとに、各案の量と満足度を時点順に並べる（公開の希望の反映と残り。十分性・受容は見ない）。"""
    xs = [x for x in rows if x.get("plans")]
    if not xs:
        return []
    act = lambda x: next((q for q in x["plans"] if C31.ACTUAL in q["first_in"]), None)  # noqa: E731
    out = []
    for p, its in (act(xs[-1]) or {"items": {}})["items"].items():
        for it in its:
            k, tr = (it["item"], it["scope_key"]), []
            for x in xs:
                r = next((z for z in act(x)["items"][p] if (z["item"], z["scope_key"]) == k), None)
                tr.append({"proposal_id": x["proposal_id"], "before": r and r["base_value"], "after": r and r["value"], "s": r and r["s"]})
            out.append({"person": p, "item": k[0], "scope_key": k[1], "type_last": it["type"], "trace": tr})
    return out


def select_record(run_dir, d, m, st, a, n_proc, E, off=()):
    nid = a["proposal_id"]
    box = replay(st, a, origin_of(st), n_proc, E)
    if not box["score"]:
        return {"proposal_id": nid, "round": a["round"], "no_selection": box["prop"].get("kind")}
    r, stage, lam, kw = split(box["score"][0])
    ids = list(box["table"]["cand_id"])
    res, rec = C31.compare31(kw, r, stage, lam, ids, off)
    out = {"proposal_id": nid, "round": a["round"], "base_id": box["choose"]["base_id"], "utterances_available": [u["utterance_id"] for u in box["s"]["utterances"]], "n_candidates": len(ids), "compare": rec}
    if not off:
        tb, ss = same_table(run_dir, d, m, nid, box, res[C31.ACTUAL]), same_state(st, nid, box, res[C31.ACTUAL])
        out["reproduced"] = {"table": tb, "state": ss, "ok": all(tb.values()) and all(ss.values())}
        out["extraction"] = extraction(st, box["s"], box)
        firsts = {}
        for c in C31.CONDITIONS:
            i = rec["choice"][c]["index"]
            if i is not None:
                firsts.setdefault(i, []).append(c)
        out["plans"] = [dict(plan_view(i, box, res, kw), first_in=cs) for i, cs in firsts.items()]
        z = [i for i in range(len(ids)) if kw["n_edits"][i] == 0]
        out["before_edit"] = plan_view(z[0], box, res, kw) if z else None
        i = rec["choice"][C31.ACTUAL]["index"]
        out["improvement"] = None if i is None else improvement(i, box, res, kw)
        out["top10"] = {c: [{"rank": n + 1, "cand_id": ids[int(j)], "F_plus_M": float(res[c]["total"][j]), "U": {p: float(res[c]["per"][p]["U"][j]) for p in kw["persons"]}, "ops": box["table"]["ops"][int(j)]} for n, j in enumerate(res[c]["order"][:10])] for c in C31.CONDITIONS}
        nx = [u for u in st["utterances"] if u["round"] == int(a["round"][5:]) + 1]
        out["after_presentation"] = [{q: u.get(q) for q in ("utterance_id", "person", "about", "reaction_choice", "reaction_to", "text")} for u in nx if u.get("about") == nid]
    return out


def counts(rows):
    """分母を分けた数え上げ。比較が重みの計算に渡った時点だけを、4 条件の対象時点とする。"""
    xs = [x for x in rows if "compare" in x]
    t = [x for x in xs if x["compare"]["n_comparisons_passed"]]
    df = lambda x, a, b: next(q for q in x["compare"]["diffs"] if (q["from"], q["to"]) == (a, b))  # noqa: E731
    pt = lambda ys: [x["proposal_id"] for x in ys]  # noqa: E731
    return {"n_selections": len(xs), "reproduced": pt(x for x in xs if x.get("reproduced", {}).get("ok")), "not_reproduced": pt(x for x in xs if not x.get("reproduced", {}).get("ok")),
            "extracted_comparisons_until": {x["proposal_id"]: sum(1 for e in x["extraction"]["iprime_evidence"] if e["is_comparison"]) for x in xs}, "passed_until": {x["proposal_id"]: x["compare"]["n_comparisons_passed"] for x in xs}, "applied_until": {x["proposal_id"]: x["compare"]["n_comparisons_applied"] for x in xs},
            "target_points": pt(t), **{f"{k}_{a}→{b}": pt(x for x in t if df(x, a, b)[f]) for a, b, _ in C31.PAIRS[:2] for k, f in (("b_changed", "b_changed"), ("w_changed", "w_changed"), ("first_changed", "first_changed"))},
            **{f"rank_changed_{a}→{b}": pt(x for x in t if df(x, a, b)["n_rank_changed"]) for a, b, _ in C31.PAIRS[:2]}, "dropped_in_B+R": {x["proposal_id"]: {p: w["dropped"] for p, w in x["compare"]["weights"]["B+R"].items() if w["dropped"]} for x in t if any(w["dropped"] for w in x["compare"]["weights"]["B+R"].values())}}


def is_real(run_dir):
    return Path(run_dir).resolve().parent == (M.OUT31 / "runs").resolve() and Path(run_dir).name.startswith("nd31-")


def judgment_path(run_dir, d):
    return M.RUN31 / "evaluator_only" / "eval31" / Path(run_dir).name / f"judgment_{d}.json"


def run(run_dir, d, m="B", out_dir=None):
    run_dir = Path(run_dir)
    if is_real(run_dir) and not judgment_path(run_dir, d).exists():
        raise SystemExit("実対話では、発話の意味の判断を固定してから動かす（judge）")
    t0, st = time.time(), SM.state_of(run_dir, d, m)
    rows = each(run_dir, d, m, attempts(st), "record")
    out = {"at": M.now(), "run_dir": run_dir.name, "dialogue": d, "conditions": {k: {"comparisons": v[0], "rerequest_adjustment": v[1]} for k, v in C31.CONDITIONS.items()}, "counts": counts(rows), "public_wish_outcomes": outcomes(rows), "selections": rows, "sec": round(time.time() - t0, 1),
           "note": "同じ履歴での 1 回の選び直し。条件を替えた後の対話の続き・未提示の案への反応は分からない。最後の案への発話は、次の選択がないので分母に入れない"}
    p = Path(out_dir) if out_dir else M.eval_dir(run_dir)
    f = M.save(f"compare_{d}.json", out, base=p)
    print(f, json.dumps(out["counts"], ensure_ascii=False), out["sec"])
    return out


def off_one(run_dir, d, nid, person, m="B", n_proc=8, out_dir=None):
    st = SM.state_of(run_dir, d, m)
    a = next(x for x in st["attempt_log"] if x["proposal_id"] == nid)
    out = select_record(Path(run_dir), d, m, st, a, n_proc, EN.env21(SM.CS), off=(person,))
    f = M.save(f"off_{d}_{nid}_{person}.json", out, base=Path(out_dir) if out_dir else M.eval_dir(run_dir))
    print(f, json.dumps(out["compare"]["choice"], ensure_ascii=False))
    return out


def f1_one(run_dir, d, nid, m="B", n_proc=8, out_dir=None):
    """保存した応答を、build29（実対話）と build30（譲歩の失効。親項目単位）で 1 回ずつ通し、譲歩の扱い・評価の緩和・第一候補の差だけを見る。実対話の結果は変えない。"""
    from plaza_backend.consensus_w29 import records29 as RC
    from plaza_backend.consensus_w30.criteria30 import build30
    st, E = SM.state_of(run_dir, d, m), EN.env21(SM.CS)
    a, out, f0 = next(x for x in st["attempt_log"] if x["proposal_id"] == nid), {}, RC.CR.build29
    for name, f in (("v29", f0), ("F1", build30)):
        RC.CR.build29 = f
        try:
            box = replay(st, a, origin_of(st), n_proc, E)
        finally:
            RC.CR.build29 = f0
        r, stage, lam, kw = split(box["score"][0])
        res = C31.four31(kw, r, stage, lam)[C31.ACTUAL]
        sel = box["prop"]["support_trace20"]["selection29"]["B"]["persons"]
        out[name] = {"concessions": {p: sel[p]["concessions"] for p in sel}, "relief": [{"person": p, "item": c["item"], "scope_key": c["scope_key"], "type": c["type"], "relief_if": c.get("relief_if")} for p in kw["persons"] for c in kw["criteria"][p] if c.get("relief_if")],
                     "choice": C31.choice31(res, list(box["table"]["cand_id"])), "chosen_plan": None if res["chosen"] is None else {q: plan_view(res["chosen"], box, {C31.ACTUAL: res}, kw)[q] for q in ("ops", "U", "items")}}
    out["first_changed"] = out["v29"]["choice"]["chosen"] != out["F1"]["choice"]["chosen"]
    fn = M.save(f"f1_{d}_{nid}.json", dict(out, at=M.now(), proposal_id=nid, note="F1 は親項目の単位で失効させ、場所・有効期間を分けない。採用・実対話への接続はしていない"), base=Path(out_dir) if out_dir else M.eval_dir(run_dir))
    print(fn, out["first_changed"], [len(out[k]["relief"]) for k in ("v29", "F1")])
    return out


# ------------------------------------------------------------------------------------ 意味の判断の束と固定（■5）
def packet(run_dir, d, m="B", out_dir=None):
    """発話ごとに、本人がその時点までに見た公開情報だけを並べる。同じ巡の相手の発話・後の発話・抽出・採点・選択の理由・方式名・私的情報は入れない。"""
    run_dir, st = Path(run_dir), SM.state_of(run_dir, d, m)
    pr, ls, idx = {p["proposal_id"]: p for p in st["proposals"]}, [f"# 意味の判断の束（{d}、公開情報だけ）", "", "発話ごとに、本人がその時点までに見た公開の発話・案・公開の数値だけを載せた。同じ巡の相手の発話は、本人には見えていない。", ""], []
    q = lambda p: "、".join(f"{v['label']} {v['value']:g}{v['unit']}" for v in (p.get("public_quantities") or {}).values())  # noqa: E731
    for u in st["utterances"]:
        seen = st["delivery"].get(u["utterance_id"]) or {}
        before = [x for x in st["utterances"] if x["round"] < u["round"]]
        if sorted(x["utterance_id"] for x in before if x.get("text")) != sorted(seen.get("utterances") or []):
            raise SystemExit(f"{u['utterance_id']}: 送信時に見せた発話の記録と違う")
        ls += [f"## {u['utterance_id']}（話者 {u['person']}、対象の案 {u['about']}）", "", "見えていた発話:", ""]
        ls += [f"- {x['utterance_id']}（{x['about']} へ、反応の欄 {x.get('reaction_choice') or 'なし'}）: {x['text']}" for x in before if x.get("text")] or ["- なし（最初の発話）"]
        ls += ["", "見えていた案:", ""]
        ls += [f"- {a}: 変更 {pr[a].get('public_changes') or '配置なし'}／{q(pr[a])}" + (f"／図 {Path(pr[a]['image']['path']).name}" if pr[a].get("image") else "") for a in seen.get("proposals") or []] or ["- なし（初期の配置だけ）"]
        ls += ["", f"**判断する発話**: {u.get('text') or '（発話なし）'}", ""]
        idx.append({"utterance_id": u["utterance_id"], "person": u["person"], "round": u["round"], "about": u["about"], "text": u.get("text"), "seen_utterances": seen.get("utterances") or [], "seen_proposals": seen.get("proposals") or []})
    p = Path(out_dir) if out_dir else M.eval_dir(run_dir)
    txt = "\n".join(ls) + "\n"
    f = p / f"packet_{d}.md"
    if f.exists() and f.read_text(encoding="utf-8") != txt:
        raise SystemExit("違う内容の束がすでにある")
    f.write_text(txt, encoding="utf-8")
    g = M.save(f"packet_{d}_index.json", {"dialogue": d, "packet_sha256": hashlib.sha256(txt.encode()).hexdigest(), "utterances": idx}, base=p)
    print(f, g, len(idx))
    return f, idx


def judge(run_dir, d, src, out_dir=None):
    """判断の形を確かめ、一度だけ固定する。抽出・選択の分析がすでにある時は受け付けない。"""
    p = Path(out_dir) if out_dir else M.eval_dir(run_dir)
    ix, J, out = V.load(p / f"packet_{d}_index.json"), json.loads(Path(src).read_text(encoding="utf-8")), p / f"judgment_{d}.json"
    if out.exists() or list(p.glob(f"compare_{d}*.json")):
        raise SystemExit("判断がすでに固定されているか、抽出・選択の分析が先に作られている")
    bad = [k for k in ("judge", "read", "prior_knowledge", "not_read") if not J.get(k)]
    text = {u["utterance_id"]: u.get("text") or "" for u in ix["utterances"]}
    rows = J.get("rows") or []
    if {r.get("utterance_id") for r in rows} != set(text):
        bad.append("全ての発話に 1 行以上の判断が要る")
    for r in rows:
        if r.get("kind") not in KINDS or (r["kind"] != "none" and not (r.get("span") and r["span"] in text.get(r["utterance_id"], ""))) or not r.get("reason"):
            bad.append(f"{r.get('utterance_id')}: 区分・原文の範囲・理由のどれかが合わない")
        if r.get("kind") in KINDS[:3] and not (r.get("preferred") and r.get("over") and r.get("period")):
            bad.append(f"{r.get('utterance_id')}: 優先する側・される側・有効期間が要る")
    if bad:
        raise SystemExit("\n".join(bad))
    M.save(out.name, dict(J, fixed_at=M.now(), packet_sha256=ix["packet_sha256"], prereg_sha256=hashlib.sha256((M.PROT / "prereg_v31.json").read_bytes()).hexdigest() if (M.PROT / "prereg_v31.json").exists() else None, independence="開発を担当した AI の側の判断。独立した人手の評価ではない"), base=p)
    print(out, len(rows))


if __name__ == "__main__":
    a = sys.argv[1:]
    n_ = int(os.environ.get("PW31_PROC") or 8)
    if a[:1] == ["packet"] and len(a) == 3:
        packet(a[1], a[2])
    elif a[:1] == ["judge"] and len(a) == 4:
        judge(a[1], a[2], a[3])
    elif a[:1] == ["run"] and len(a) == 3:
        run(a[1], a[2])
    elif a[:1] == ["one"] and len(a) == 8:
        one(Path(a[1]), a[2], a[3], a[4], a[5], int(a[6]), a[7])
    elif a[:1] == ["f1"] and len(a) == 4:
        f1_one(a[1], a[2], a[3], n_proc=n_)
    elif a[:1] == ["off"] and len(a) == 5 and a[4] in PERSONS:
        off_one(a[1], a[2], a[3], a[4], n_proc=n_)
    else:
        raise SystemExit(__doc__)
