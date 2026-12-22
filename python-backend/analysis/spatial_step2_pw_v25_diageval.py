"""pw-dev-v25【8】: I′ 単独の診断の結果の整理（V25-8 diageval）。送信しない。応答を固定した期待と照合し、既存の解釈・人物別記録までの対応を残す。支援処理へは何も戻さない。"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v25 as M  # noqa: E402
import spatial_step2_pw_v25_expect as X  # noqa: E402
import spatial_step2_pw_v25_real as RE  # noqa: E402
import spatial_step2_pw_v25_sim as SM  # noqa: E402

V = M.V
UNIT = "V25-8_diageval"
FILES_D = M.FILES + (__file__, X.__file__, SM.__file__)
IMPL_D = ("python-backend/analysis/spatial_step2_pw_v25_diageval.py", "python-backend/analysis/spatial_step2_pw_v25_expect.py")
COND = {
    "request": "【8】", "purpose": "5 発話の応答を、送信の前に固定した期待と照合し、終了理由・トークン・費用と、人物別記録・採点の対象までの対応を、発話ごとに残す",
    "materials": "実行 nd25-iprime-diag-20261222a の保存物だけ。期待は protocol/diag_expectations_v25.json（送信の前に固定）", "denominators": "発話 5、主な期待 24（6・6・6・1・5 の合計から、実際に応答が得られた発話の分を分母にし、技術失敗の発話は別に数える）、補助の期待 1",
    "criteria": ["D1 送信した試行・生の応答・実台帳の行が 1 対 1 で、承認・設計・台帳の照合に合った状態だけで送った", "D2 どの予約の時点でも、精算額＋留保＋未精算の予約＋次の最大額が 1.20 米ドル以下で、試行は 10 以下・各発話 2 以下",
                 "D3 失敗の区分が保存され、送り直しは打切り・空の本文・形式不正だけ。正常な空・意味の誤り・取得漏れを送り直していない", "D4 送った本文が、固定した 5 件の本文と同じで、保存物の走査・情報境界の違反が 0", "D5 応答のある全ての発話で、全ての期待と根拠に区分が付き、件数の合計が合う",
                 "D6 応答のある全ての発話を、既存の解釈・人物別記録へ入れ、根拠ごとに記録の鍵・状態・採点の対象かを残す。比較の根拠がない発話で、重みが均等のまま変わらない", "D7 支援側の部品と実送信の入口が、期待・登録簿・評価の部品を読み込んでいない"],
    "recorded_not_judged": "取得・一部・漏れ・誤読・規則の補完の件数と内容、トークン数、費用、時間。意味の合否の基準値は設けない", "not_claimed": "開発中に読んだ 5 発話の結果。初見の発話での精度・方式の優劣・上限 4,000 の一般的な十分性・合意や満足の改善は示さない。旧い FH の履歴の診断であり、B が進めた対話ではない"}


def _overlap(a, b):
    return bool(a and b and (a in b or b in a))


def trace(evs, rec, k, p):
    """根拠ごとの、人物別記録での行き先。"""
    evn = [e["event"] for e in rec["event_log"]["events"]]
    a = next(x for x in rec["rounds"] if x["round"] == f"round{k}")["records_after"][p]
    out = []
    for i, e in enumerate(evs):
        hit = [z for z in evn if _overlap(e.get("span"), z.get("span"))]
        keys = {n: {"status": w.get("status"), "direction": w.get("direction"), "evaluable": (w.get("evaluability") or {}).get("category"), "why": (w.get("evaluability") or {}).get("reason")} for n, w in a["wishes"].items() if e.get("item") and n.split("|")[0] == e["item"]}
        s = e.get("scope") or {}
        lost = s.get("type") in ("label", "multi", "relation", "undefined_place") and bool(keys) and all(n.split("|")[1].startswith("site") and "~rel" not in n for n in keys)
        out.append({"n": i, "item": e.get("item"), "events": sorted({str(z.get("kind")) for z in hit}), "record_keys": keys, "levels": [z for z in a["levels"] if e.get("item") and z.split("|")[0] == e["item"]], "place_not_in_record_key": lost, "in_scoring": any(z["status"] == "active" for z in keys.values())})
    used = [e.get("span") for e in evs]
    return out, [{"kind": z.get("kind"), "item": z.get("item"), "span": z.get("span"), "rule": z.get("rule"), "acquired_by": z.get("acquired_by")} for z in evn if not any(_overlap(z.get("span"), u) for u in used)]


def analyse(run_dir, src=None):
    """保存物から作る（書かない）。戻り値: {"utterances": …, "run": …}。"""
    d, E, st0 = Path(run_dir), SM.EN.env21("CS2"), SM.source_state()
    text = {u["utterance_id"]: u for u in st0["utterances"]}
    st = V.load(d / f"states/{SM.DIALOGUE}_{SM.DG.METHOD25}_state.json")
    j, inp = SM.rows(d / "ledgers/journal.jsonl"), SM.inputs25(E)
    v = inp["round0-X"]["body"]["vocabulary"]
    voc = {"items": [z["key"] for z in v["available_items"]], "places": v["place_labels"]}
    raw = SM.rows(d / SM.CT24.RAW_REL24)
    out = {}
    for u in SM.DG.TARGETS25:
        r = st["results"].get(u)
        if r is None:
            out[u] = {"status": "未送信", "text": text[u]["text"]}
            continue
        ats = [{k: a.get(k) for k in ("attempt", "failure_class", "finish_reason", "prompt_tokens", "completion_tokens", "reasoning_tokens", "cached_tokens", "settled_usd", "latency_ms", "accounting")} for a in r.get("attempts") or []]
        extra = {x["attempt"]: x for x in j if x.get("call_id") == r["call_id"] and x.get("status") == "settled"}
        for a in ats:
            z = extra.get(a["attempt"]) or {}
            a.update({k: z.get(k) for k in ("cached_tokens", "latency_ms", "service_tier", "response_model", "cost_estimate_standard") if a.get(k) is None})
            a["visible_tokens"] = None if a["completion_tokens"] is None else a["completion_tokens"] - (a["reasoning_tokens"] or 0)
        row = {"status": r["status"], "evidence_class": r["evidence_class"], "text": text[u]["text"], "base": inp[u]["base"], "context_utterances": len(inp[u]["context_ids"]), "attempts": ats, "failure": r.get("failure"), "final_sha": r.get("final_sha")}
        if r.get("raw"):
            ev = json.loads(r["raw"])["evidence"]
            rec = SM.DS.run_downstream25(E, SM.EN.KB.INT12, st0, {u: r["raw"]}, origin=(src or "real_llm"))
            tr, added = trace(ev, rec, inp[u]["round"], inp[u]["person"])
            b = brief25(rec, inp[u]["round"], inp[u]["person"])
            row.update(raw_evidence=ev, compared=X.compare(u, ev, text[u]["text"], voc), record=b, trace=tr, rule_added_events=added)
        out[u] = row
    res = [r for r in j if r.get("status") == "reserved"]
    set_ = {(r["call_id"], r["attempt"]): r for r in j if r.get("status") == "settled"}
    peak, held = 0.0, 0.0
    for i, r in enumerate(j):
        if r.get("status") == "reserved":
            peak = max(peak, sum(x.get("settled_usd") or 0 for x in j[:i] if x.get("status") == "settled") + sum(x.get("held_usd") or x.get("reserved_usd") or 0 for x in j[:i] if x.get("status") == "uncertain_hold") + r["reserved_usd"])
    return {"utterances": out, "run": {"halted": (V.load(d / "halt.json") if (d / "halt.json").exists() else None), "terminated": st["terminated"], "first_check": st["first_check"], "n_reserved": len(res), "n_settled": len(set_), "settled_usd": round(sum(x["settled_usd"] for x in set_.values()), 8), "peak_rule_a_usd": round(peak, 8),
            "standard_estimate_usd": round(sum((x.get("cost_estimate_standard") or {}).get("standard_no_cache_write", 0) for x in set_.values()), 6), "raw_attempts": sorted(x["attempt_id"] for x in raw), "attempts_per_call": {c: sum(1 for x in res if x["call_id"] == c) for c in {x["call_id"] for x in res}},
            "bodies": sorted({x["final_sha"] for x in res})}}


def brief25(rec, k, p):
    r = next(x for x in rec["rounds"] if x["round"] == f"round{k}")
    a, t, it = r["records_after"][p], r["effective_this_turn"][p]["used_in_selection"], next(x for x in rec["interpretation"] if x["round"] == f"round{k}")
    return {"n_events": it["n_events"], "n_rejected": it["n_rejected"], "wishes": {n: {"status": w.get("status"), "direction": w.get("direction")} for n, w in a["wishes"].items()}, "weights": a["weights_B"], "weights_used": t["weights"]["B"], "comparisons": a["comparisons"], "levels": a["levels"], "op_goals": a["op_goals"], "moves": a["moves"], "sufficiency": a["sufficiency"], "reaction": r["reactions_to_base"].get(p),
            "held": [{"span": e["event"].get("span"), "kind": e["event"].get("kind"), "reason": e["event"].get("reason"), "topic": e["event"].get("topic")} for e in rec["event_log"]["events"] if e["event"].get("kind") in ("held13", "unsupported", "clarification")]}


def support_imports_clean():
    """支援側・実送信の入口が、期待・登録簿・評価の部品を読み込んでいないこと（文字列で調べる）。"""
    names = ("spatial_step2_pw_v25_expect", "wish_register", "evaluate25", "diageval", "v25_wishes")
    fs = [p for p in (HERE.parent / "plaza_backend/consensus_w25").glob("*.py") if p.name != "evaluate25.py"] + [Path(RE.__file__), Path(SM.__file__)]
    return [f"{p.name}:{n}" for p in fs for n in names if any(n in ln and ("import" in ln or "load(" in ln) for ln in p.read_text(encoding="utf-8").splitlines())]


def judge(o, run_dir, ledger, run_id):
    c, us, run = COND["criteria"], o["utterances"], o["run"]
    led = [r for r in SM.rows(ledger) if r.get("run_id") == run_id]
    done = {u: x for u, x in us.items() if x.get("compared")}
    table = SM.inputs_table(SM.inputs25(SM.EN.env21("CS2")))
    sent = {x["final_sha"] for u, x in us.items() if x.get("final_sha")}
    scan = [r for r in SM.rows(Path(run_dir) / "saved_scan_history.jsonl")]
    eq = lambda w: len({round(z, 9) for z in w.values()}) <= 1  # noqa: E731
    retry = [(u, i) for u, x in us.items() for i, a in enumerate((x.get("attempts") or [])[:-1]) if a["failure_class"] not in ("truncated_empty", "truncated_partial", "empty_response", "invalid_format", "abnormal_finish")]
    n = lambda x: x["counts"]["main_obtained"] + x["counts"]["main_partial"] + x["counts"]["main_missed"] == x["counts"]["main_expected"] and all(z["class"] for z in x["evidence"])  # noqa: E731
    return {c[0]: sorted(x["attempt_id"] for x in led) == sorted(run["raw_attempts"]) and len(led) == run["n_reserved"] == run["n_settled"] and abs(sum((x.get("cost_usd") or 0) + (x.get("cost_reserved_usd") or 0) for x in led) - run["settled_usd"]) < 1e-9,
            c[1]: run["peak_rule_a_usd"] <= 1.20 and run["n_reserved"] <= 10 and all(v <= 2 for v in run["attempts_per_call"].values()), c[2]: not retry and all(x["status"] == "未送信" or x["evidence_class"] or x.get("failure") for x in us.values()),
            c[3]: sent <= {t["final_sha"] for t in table.values()} and set(run["bodies"]) <= {t["final_sha"] for t in table.values()} and bool(scan) and all(s["ok"] for s in scan), c[4]: bool(done) and all(n(x["compared"]) for x in done.values()),
            c[5]: bool(done) and all(len(x["trace"]) == len(x["raw_evidence"]) and (bool(x["record"]["comparisons"]) or eq(x["record"]["weights"])) for x in done.values()), c[6]: not support_imports_clean()}


def cmd_diageval(a):
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES_D, impl_files=IMPL_D, implemented="I′ 単独の診断の結果の整理") as u:
        if V.load(SM.CRITERIA) != json.loads(json.dumps(dict(X.file_body(), recorded_at=V.load(SM.CRITERIA)["recorded_at"]), ensure_ascii=False)):
            raise SystemExit("期待のファイルが、固定した時の内容と違う")
        o = analyse(RE.REAL_DIR)
        u.criteria = crit = judge(o, RE.REAL_DIR, SM.REAL_LEDGER, RE.RUN_ID)
        u.save("v8/v8_diageval.json", M.head(UNIT, "extraction_diagnosis", FILES_D, criteria=dict(crit), real_run_id=RE.RUN_ID, **o))
        u.findings = [f"{k}: {x['compared']['counts']}" for k, x in o["utterances"].items() if x.get("compared")]
        u.unverified = ["初見の発話での取得の精度", "B の実対話での累積の取得", "上限 4,000 の、ほかの発話での十分性"]
    M.show(u.criteria)
    print(json.dumps({k: x.get("compared", {}).get("counts") or x["status"] for k, x in o["utterances"].items()}, ensure_ascii=False))


# ------------------------------------------------------------------------------------ 結果を見た後の確認（PH25-6）
PLACE = {"round0-X": {"lawn": "中央", "keep_trees": None, "plant_west": "西", "tree_bench": None, "pave_toilet": "トイレ", "pave_south": "南"},
         "round0-Y": {"lawn_optional": "中央", "center_open": "中央", "tree_bench_e": "東", "tree_bench_w": "西", "social_south": "南", "road_west": "西"},
         "round1-X": {"keep_lawn": None, "plant_west": "西", "keep_trees_east": "東", "tree_bench": None, "pave_toilet": "トイレ", "pave_south": "南"}, "round3-Y": {"accept": None},
         "round7-X": {"keep_lawn": "中央", "keep_bench_e": "東", "keep_bench_w": "西", "keep_pave_south": "南", "pave_toilet": "トイレ"}}
SCORING = [["round0-X", "round0-Y"], ["round1-X"], ["round7-X"]]
STAGES = {"scored": "採点に入る（項目・場所とも）", "scored_place_lost": "採点に入るが、場所の区別が落ちる", "protected_level": "下回らない水準として守られる", "protected_level_zero": "維持の水準になるが、基準の値が 0 で守られない", "held": "記録に保留として残り、採点に入らない", "place_undefined": "記録にはあるが、範囲が決まらず採点に入らない",
          "place_dropped": "並べた場所の片方が記録に入らない", "rejected": "受け側の検証で退けられ、記録に入らない", "unsupported": "未対応として残る（測り方がない）", "reaction": "反応として残る"}


def scoring_case(us):
    """保存した応答を、既存の候補の列挙と採点へ入れる。選ばれた案は提示しない（B の対話ではない）。"""
    d, E, st, k = V.load(M.latest(M.RUN25 / "v8/v8_diageval.json")), SM.EN.env21("CS2"), SM.source_state(), {}

    def hook(mode, r, cands, base, use, cx):
        row, ch = r["by_id"][r["chosen"]], next(c for c in cands if c["cand_id"] == r["chosen"])
        k.update(n_candidates=len(cands), chosen_ops=[{q: o.get(q) for q in ("op", "type", "slot", "id", "variant")} for o in ch["ops"]], n_unmet_by_all=len(r["levels_unmet_by_all_candidates"]),
                 scored={p: {z["wish_id"].split(":", 1)[1]: [z["value"], round(z["s"], 4)] for v in x["detail"].values() for z in v} for p, x in row["per_person"].items()}, weights={p: x["w"] for p, x in row["per_person"].items()}, levels=[[z["person"], z["item"], z["scope"], z["bound"], z["level"], z["value"], z["met"]] for z in row["levels"]])
    outs = {u: json.dumps({"evidence": d["utterances"][u]["raw_evidence"]}, ensure_ascii=False) for u in us}
    rec = SM.DS.run_downstream25(E, SM.EN.KB.INT12, st, outs, select=True, origin="real_llm", row_hook=hook)
    rej = [{"utterance_id": x["event"]["utterance_id"], **{q: x["event"].get(q) for q in ("rejected", "rejected_raw")}} for x in rec["event_log"]["events"] if x["event"].get("validation_rejected")]
    held = [{"utterance_id": x["event"]["utterance_id"], "span": x["event"].get("span"), "detail": x["event"].get("detail")} for x in rec["event_log"]["events"] if x["event"].get("kind") == "held13"]
    return dict(k, utterances=us, rejected=rej, held=held)


def stage_of(u, q, x, sc):
    """期待 1 つの行き先。"""
    p, e = u[-1], x["raw_evidence"][q["evidence"]]
    place = PLACE[u][q["id"]]
    if e["type"] == "acceptance":
        return "reaction"
    if e["type"] == "unsupported":
        return "unsupported"
    rj = next((z for z in sc["rejected"] if z["utterance_id"] == u), None)
    if rj and any(z["span"] == e["span"] and z["type"] == e["type"] for z in rj["rejected_raw"]):
        return "rejected"
    keys = [k.split("@") for k in sc["scored"].get(p, {}) if k.split("@")[0] == e["item"]]
    lv = [z for z in sc["levels"] if z[0] == p and z[1] == e["item"]]
    if e["direction"] == "maintain":
        z = next((z for z in lv if place in (None, z[2]) or z[2] == "中央"), None)
        return "held" if z is None else "protected_level" if z[4] > 0 else "protected_level_zero"
    if keys:
        ok = place is None or any(place in s or (place == "中央" and s == "use:R_lawn_c") for _, s in keys)
        return "scored" if ok else "scored_place_lost"
    rec = [k for k in x["record"]["wishes"] if k.split("|")[0] == e["item"]]
    if any("unresolved" in k for k in rec):
        return "place_undefined" if any(place in k for k in rec) else "place_dropped"
    return "held"


def cmd_diagtrace(a):
    M.posthoc_add({"id": "PH25-6", "unit": UNIT, "what": "結果を見た後の確認。応答を既存の候補の列挙と採点へ入れ、主な期待 24 件の行き先を、採点・水準・保留・退けた・場所落ちに分けた。退けた理由も記録した",
                   "why": "V25-8 の対応表の『採点の対象か』は、記録の状態だけを見ていた。範囲が決まらない希望（round1-X の舗装）は、記録では有効でも採点に入らないと分かった", "effect": "V25-8 の判定と件数は変えない。採点の対象かどうかは、この確認の値を使う"})
    with M.Unit(UNIT, files=FILES_D, impl_files=IMPL_D, implemented="応答の行き先の事後の確認") as u:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(3) as ex:
            cs = list(ex.map(scoring_case, SCORING))
        d = V.load(M.latest(M.RUN25 / "v8/v8_diageval.json"))
        by, rows_ = {q: c for c in cs for q in c["utterances"]}, []
        by["round3-Y"] = {"rejected": [], "held": [], "scored": {}, "levels": []}
        for uid, x in d["utterances"].items():
            rows_ += [{"utterance_id": uid, "id": q["id"], "what": q["what"], "stage": stage_of(uid, q, x, by[uid])} for q in x["compared"]["expected"] if q["main"] and q["evidence"] is not None]
        n = {k: sum(1 for z in rows_ if z["stage"] == k) for k in STAGES}
        u.criteria = {"T1（事後）主な期待の全てに行き先が付き、件数の合計が合う": sum(n.values()) == len(rows_) == sum(x["compared"]["counts"]["main_expected"] for x in d["utterances"].values()), "T2（事後）比較の根拠がないので、採点に使われた重みは人物ごとに均等": all(len({round(w, 6) for w in v.values()}) <= 1 for c in cs for v in c["weights"].values())}
        u.save("v8/v8b_stages.json", M.head(UNIT, "posthoc_stage_trace", FILES_D, criteria=dict(u.criteria), stages=STAGES, counts=n, rows=rows_, scoring=cs, note="選ばれた案は採点の対象を確かめるための計算で、本人役に提示していない。B の対話の結果ではない"))
        u.findings = [f"主な期待 {len(rows_)} 件の行き先: " + "・".join(f"{STAGES[k]} {v}" for k, v in n.items() if v)]
    M.show(u.criteria)
    print(json.dumps(n, ensure_ascii=False))


# ------------------------------------------------------------------------------------ B 単独の探索対話の見積り（未承認の案）
SUPPORT_SEC = [{"persons": 2, "candidates": 26955, "sec": 187.8}, {"persons": 1, "candidates": 14806, "sec": 57.1}]  # この日の計測（2 件を同時に計算。候補の列挙から採点まで）


def cmd_bplan(a):
    """v24 の実対話と同じ長さの対話を B だけで行う時の、本人役と I′ の費用・時間。実際の送信本文と、保存した使用量から計算する。送信しない。"""
    E, st, SD = SM.EN.env21("CS2"), SM.source_state(), SM.SD
    j = [r for r in SM.rows(SM.SRC_DIR / "ledgers/journal.jsonl") if r.get("role") == "P"]
    res, se = [r for r in j if r["status"] == "reserved"], [r for r in j if r["status"] == "settled"]
    d = V.load(M.latest(M.RUN25 / "v8/v8_diageval.json"))
    at = [x["attempts"][0] for x in d["utterances"].values()]
    i_usd, i_sec = [z["settled_usd"] for z in at], [z["latency_ms"] / 1000 for z in at]
    imax = {u["utterance_id"]: SM.request_of(SM.DG.rebuild25(st, u["utterance_id"], E)["body"])["input_tokens_bound"] * SD.PRICE24["in"] + 4000 * SD.PRICE24["out"] for u in st["utterances"] if u["text"]}
    pr = lambda r: int(str(r["round"]).replace("round", ""))  # noqa: E731
    cand = [26955, 14806, 35797, 48643] + [48146] * 6
    per = sum(x["sec"] for x in SUPPORT_SEC) / sum(x["persons"] * x["candidates"] for x in SUPPORT_SEC)
    plans = {}
    for n in (3, 10):
        ps, pmax = [r["settled_usd"] for r in se if pr(r) <= n], [r["reserved_usd"] for r in res if pr(r) <= n]
        im = [v for k, v in imax.items() if int(k[5:].split("-")[0]) <= n]
        plans[str(n)] = {"proposals": n, "calls": {"P": len(pmax), "I": len(im)}, "expected_usd": round(sum(ps) + len(im) * sum(i_usd) / len(i_usd), 4), "expected_usd_i_highest": round(sum(ps) + len(im) * max(i_usd), 4), "one_attempt_max_usd": round(sum(pmax) + sum(im), 4), "two_attempts_max_usd": round(2 * (sum(pmax) + sum(im)), 4),
                         "largest_single_reservation_usd": round(max(pmax + im), 4), "llm_sec": round(sum(r["latency_ms"] for r in se if pr(r) <= n) / 1000 + len(im) * sum(i_sec) / len(i_sec)), "support_sec": round(2 * per * sum(cand[:n]))}
    with M.Unit(UNIT, files=FILES_D, impl_files=IMPL_D, implemented="B 単独の探索対話の見積り") as u:
        u.criteria = {"E1 本人役の呼び出し数・I′ の本文数が、旧い対話の発話 22 件と一致": plans["10"]["calls"] == {"P": 22, "I": 22}}
        u.save("v8/v8c_b_plan.json", M.head(UNIT, "b_only_dialogue_estimate_not_approved", FILES_D, criteria=dict(u.criteria), plans=plans, support_measured=SUPPORT_SEC, candidates_assumed=cand,
               note="未承認の案。本人役は v24 の FH の対話の実際の予約と精算、I′ は旧い公開発話から作った 22 本文（上限 4,000）と V25-7 の精算の平均から。B の実際の発話・案の数は違いうる。単価は安全側"))
    M.show(u.criteria)
    print(json.dumps(plans, ensure_ascii=False))


COMMANDS = {"diageval": cmd_diageval, "diagtrace": cmd_diagtrace, "bplan": cmd_bplan}
