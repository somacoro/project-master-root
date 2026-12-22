"""pw-dev-v23【2】: I′ の文脈と選好の保持の局所対照（V23-2 context）。研究 API を使わない。

(1) I′ に渡す文脈が、その発話の本人役が見ていた公開履歴と同じか（全発話の最終の要求本文で照合）。(2) 優先だけの取り消し・希望の取り下げ・訂正・逆向き・有効期間の扱い（v22 の V1〜V6 と、足した 8 例）。
"""
import copy
import json
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v22_ref as RF  # noqa: E402  読むだけ（V1〜V6 の台本）
import spatial_step2_pw_v23 as M  # noqa: E402
import spatial_step2_pw_v23_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w23 import evaluate23 as EV  # noqa: E402

V, EN, R18, S22 = M.V, SM.EN, SM.S22.R18, SM.S22
T, W, mk, C_, TU = R18.T, R18.W, R18.mk, RF.C_, RF.TU
FILES_C = M.FILES + (__file__, SM.__file__)
PK = "python-backend/plaza_backend/consensus_w23/"
IMPL_C = ("python-backend/analysis/spatial_step2_pw_v23_context.py", "python-backend/analysis/spatial_step2_pw_v23_gen.py") + tuple(PK + f for f in ("runner23.py", "pipeline23.py", "support23.py", "interpret23.py", "records23.py", "evaluate23.py"))
TMPC = M.TMP / "context"
D = "N1x3_ctx"
Q = lambda v, u, m="total": {"value": v, "unit": u, "mode": m}  # noqa: E731
OPX, OPY = R18.OPEN["X"], R18.OPEN["Y"]
MINX = T("中央に広い芝生がほしいです。屋根の下の席は少なくとも4席ほしいです。", [copy.deepcopy(OPX["evidence"][0]), W("covered_seats", "屋根の下の席は少なくとも4席ほしい", q=Q(4, "席"))])
WD = lambda span, item: mk(type="withdrawal", span=span, item=item, persistence="persistent", change_marker=True)  # noqa: E731
WISHWD = "屋根の下の席の希望は取り下げます。"
P8 = {  # 名前: (X の初発, 巡 1, 巡 2)。どれも巡 2 の処理で見る
    "W1_persistent_priority_withdrawn": (OPX, RF.X2["V6_persistent_corrected"][0], T(RF.WDR, [WD("屋根の下の席を優先という話は取り消します", "covered_seats")], "request_change")),
    "W2_priority_withdrawn_minimum_kept": (MINX, RF.SIT, T(RF.WDR, [WD("屋根の下の席を優先という話は取り消します", "covered_seats")], "request_change")),
    "W3_wish_withdrawn": (OPX, RF.SIT, T(WISHWD, [WD("屋根の下の席の希望は取り下げます", "covered_seats")], "request_change")),
    "W4_wish_with_minimum_withdrawn": (MINX, RF.SIT, T(WISHWD, [WD("屋根の下の席の希望は取り下げます", "covered_seats")], "request_change")),
    "W5_no_active_priority": (OPX, T("もう少し見たいです。", [], "hold"), T(RF.WDR, [WD("屋根の下の席を優先という話は取り消します", "covered_seats")], "request_change")),
    "W6_comparison_from_withdrawn_clause": (OPX, RF.SIT, T("中央の芝生より屋根の下の席を優先という話は取り消します。", [C_("covered_seats", "lawn_area", "中央の芝生より屋根の下の席を優先という話は取り消します", "persistent", "importance_comparison", True)], "request_change")),
    "W7_other_item_withdrawn": (OPX, RF.SIT, T("中央の芝生を優先という話は取り消します。", [WD("中央の芝生を優先という話は取り消します", "lawn_area")], "request_change")),
    "W8_withdrawn_then_new_wish": (OPX, RF.SIT, T(RF.WDR + "西側にも座れる場所がほしいです。", [WD("屋根の下の席を優先という話は取り消します", "covered_seats"), W("seats", "西側にも座れる場所がほしい", {"type": "label", "labels": ["西"], "logic": None, "text": "西側"})], "request_change"))}
CASES = {**{k: (OPX, a, b) for k, (a, b) in RF.X2.items()}, **P8}
BASE_ONLY = ("V5_persistent_then_this_turn", "V6_persistent_corrected", "W1_persistent_priority_withdrawn")          # 巡 1 も通常の試行（ほかは候補なし＝基準案が同じまま）
COND = {
    "request": "【2】", "purpose": "I′ の文脈を本人役が見た公開履歴にそろえた変更と、優先だけの取り消しで希望・最低条件を残す変更を、局所の対照で確かめる",
    "context_cases": {"C1": "10 提案試行の B（代用の支援処理）の全発話で、本人役の最終の要求本文の公開履歴と、同じ発話の I′ の最終の要求本文の文脈を比べる。v22 の処理でも同じ台本を動かして差を数える", "C2": "指示語: 『それをもう少し増やしてほしい』を、文脈の最後に挙がった項目で解く模擬の I′（X は同じ巡に別の項目を述べる）", "C3": "文脈の上限 40 を超える 22 提案試行の対話（切り詰め。代用の支援処理が尽きた後の配置のない試行の連続では止めない設定にした、文脈だけの対照）",
                      "C4": "巡 1 の X の解釈の後で中断し、再開する", "C5": "次案の生成（FH の本文・B の支援処理）には、同じ巡の両者の発話を使う"},
    "preference_cases": {k: {"opening": v[0]["text"], "round1": v[1]["text"], "round2": v[2]["text"], "iprime_mock_types": [e["type"] for e in v[2]["evidence"]]} for k, v in CASES.items()},
    "path": "台本の本人役・模擬の I′・runner23・support23（CS0・方式 B。v22 の V1〜V6 と同じ条件）・評価側は evaluate23。巡 2 の試行で見る。実 LLM の I′ が取り消しをどの種類で返すかは、ここでは確かめない",
    "versions_not_changed": "I′ の指示文・出力の形・検査（v16）、interpret21、records19、evaluate22、v17・v19 の保存結果",
    "criteria": [
        "J1 全発話で、I′ の文脈の発話（話者・文・順番）が、その発話の本人役が見た公開履歴と一致する。初発は両者とも空。状態に残した ID（delivery・context_ids23）も一致する。v22 では Y の巡 1 以降の全ての解釈に、同じ巡の X の発話が足されている（再現）",
        "J2 指示語の対照で、v23 は Y が見た履歴の項目に、v22 は Y が見ていない同じ巡の X の項目に解かれる",
        "J3 予定の上限（10 提案試行）では切り詰めが 0。22 提案試行では新しい方から 40 発話だけになり、件数と残した ID が記録され、公開発話の由来の照合も通る",
        "J4 中断からの再開で、以後の I′ の最終の要求本文のハッシュが中断なしと同じ", "J5 次案の生成は、同じ巡の両者の発話を使う",
        "J6 優先だけの取り消し（V4・W1・W2・W5〜W8）で、支援側の希望・数量の水準が 1 つも減らない。有効だった優先は外れ、重みが取り消しの前の向きを残さない。W3・W4（希望の取り下げ）では、これまでどおり希望が外れる",
        "J7 取り消した優先の節から抽出した比較は、新しい優先として使わず、その優先の取り消しとして扱う（W6）。別の項目の取り消し（W7）は、有効な優先を外さない（推し量って消さない）。取り消しと同じ発話の新しい希望（W8）は入る",
        "J8 評価側: 優先だけの取り消しの後、重点は優先に基づかず、公開の希望・条件は残る。W3・W4 では希望が外れる",
        "J9 V1・V2・V3・V5・V6 は、支援側の状態が v22 の記録と同じ（変えていない経路）。支援側と評価側の不一致は一致させずに一覧にする"],
    "not_claimed": "実 LLM の I′ の抽出、評価側の語の規則が自然な言い方を網羅することは未確認"}


class Cap(SM.FakeHttp23):
    """受け取った要求本文を、メモリだけに持つ（保存しない）。"""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.bodies = []

    def __call__(self, url, headers, payload, timeout):
        r = self.role_of(payload)
        b = self.decode(payload, r)
        self.bodies.append((r, b))
        return super().__call__(url, headers, payload, timeout)


def sim23(d, o, script, tm, resp=None, over=None):
    s = SM.Sim23(d, dict(o, logical_calls=None, approved_usd=60.0, max_attempts=900), script, tm)
    s.cfg_over = over or {}
    s.http_in = Cap(resp or S22.responders22(script, tm), log=s.dir / "final_bodies" / "http_log.jsonl")
    r = s.run()
    if r["halted"] or r["stage"] != "run":
        raise RuntimeError(json.dumps(r["halted"], ensure_ascii=False)[:300])
    return s


def sim22(d, o, script, tm, resp=None):
    f0, box = S22.FakeHttp22, {}

    class C22(Cap):
        def __init__(self, r, log=None, faults=()):
            super().__init__(resp or r, log, faults)
            box["h"] = self
    try:
        S22.FakeHttp22 = C22
        s = S22.Sim22(d, dict(o, cap_usd=60.0), script, tm)
        s.run()
    finally:
        S22.FakeHttp22 = f0
    return s, box["h"]


def compare_bodies(bodies):
    """I′ の本文ごとに、その話者の直前の本人役の本文の公開履歴と比べる（送信の順に対応する）。"""
    last, rows = {}, []
    for r, b in bodies:
        if r == "P":
            last[b["persona_id"]] = [(u["speaker"], u["text"]) for u in b["public"]["utterances"] if u["text"]]
        elif r == "I":
            ctx = [(c["speaker"], c["text"]) for c in b["context"]]
            seen = last.get(b["speaker"])
            rows.append({"speaker": b["speaker"], "n_seen": len(seen), "n_context": len(ctx), "same": ctx == seen, "extra": [c[0] for c in ctx if c not in seen][:3], "is_tail": bool(ctx) and ctx == seen[-len(ctx):]})
    return rows


def context_cases():
    out, tm, mx = {}, TU.textmap20(), S22.R19.SCRIPTS19["max"]
    n = {"plan": [["N1x3_r1", ["B"]]]}
    a = sim23(TMPC / "c1", n, mx, tm)
    b, h22 = sim22(TMPC / "c1_v22", n, mx, tm)
    r23, r22 = compare_bodies(a.http.bodies), compare_bodies(h22.bodies)
    st = SM.state_of(TMPC / "c1", "N1x3_r1", "B")
    ids = {u: (st["delivery"][u]["utterances"] == v["context_ids23"]) for u, v in st["iprime"].items() if v.get("raw")}
    out["C1"] = {"n_iprime": len(r23), "n_same_v23": sum(r["same"] for r in r23), "opening_empty": all(r["n_context"] == r["n_seen"] == 0 for r in r23[:2]), "ids_match": all(ids.values()), "n_ids": len(ids), "truncated_max": max(v.get("context_truncated") or 0 for v in st["iprime"].values()),
                 "v22": {"n_iprime": len(r22), "n_same": sum(r["same"] for r in r22), "different_speakers": sorted({r["speaker"] for r in r22 if not r["same"]}), "extra_speakers": sorted({x for r in r22 if not r["same"] for x in r["extra"]}), "n_same_X": sum(r["same"] for r in r22 if r["speaker"] == "X"), "n_X": sum(r["speaker"] == "X" for r in r22)}}
    # C2 指示語
    t = "それをもう少し増やしてほしいです。"
    script = {"X": [T("屋根の下で座れる場所がほしいです。", []), T("中央の芝生を広くしてほしいです。", [], "request_change"), R18.ACCEPT], "Y": [T("よろしくお願いします。", []), T(t, [], "request_change"), R18.ACCEPT]}
    words = {"屋根の下": "covered_seats", "芝生": "lawn_area"}
    seen = {}

    def im(tag):
        def f(body, n_):
            if body["utterance"] == t:
                last = next((k for c in reversed(body["context"]) for w, k in words.items() if w in c["text"]), None)
                seen[tag] = last
                return {"text": IP15.mock_output([dict(W(last, "それをもう少し増やしてほしい", pers="this_turn", t="op_request"), evidence_id="ev1")])}
            return {"text": IP15.mock_output([])}
        return f
    base = S22.responders22(script, {})
    sim23(TMPC / "c2", n, script, {}, dict(base, I=im("v23")))
    sim22(TMPC / "c2_v22", n, script, {}, dict(S22.responders22(script, {}), I=im("v22")))
    out["C2"] = dict(seen, Y_had_seen="covered_seats", X_said_in_the_same_round="lawn_area")
    # C3 切り詰め
    s = sim23(TMPC / "c3", dict(n, max_proposals=22), mx, tm, over={"max_consecutive_no_layout": 99})
    r = compare_bodies(s.http.bodies)
    st = SM.state_of(TMPC / "c3", "N1x3_r1", "B")
    tr = [(u, v) for u, v in st["iprime"].items() if v.get("context_truncated")]
    fin = SM.rows(TMPC / "c3/final_bodies/final_log.jsonl")
    out["C3"] = {"n_utterances": sum(1 for u in st["utterances"] if u["text"]), "n_truncated": len(tr), "max_truncated": max(v["context_truncated"] for _, v in tr), "kept": sorted({v["n_context"] for _, v in tr}), "all_tail_of_seen": all(x["same"] or x["is_tail"] for x in r),
                 "ids_are_tail": all(st["delivery"][u]["utterances"][-len(v["context_ids23"]):] == v["context_ids23"] for u, v in tr), "scans_ok": all(x["scan"]["ok"] for x in fin)}
    # C4 再開
    o = dict(n, script="max")
    rc = SM.child_run(__file__, TMPC / "c4", dict(o, stop_at="round1:I:X"))
    r2 = SM.child_run(__file__, TMPC / "c4", o)
    k = lambda d: {(x["round"], x["person"]): x["final_sha"] for x in SM.rows(d / "final_bodies/final_log.jsonl") if x["role"] == "I"}  # noqa: E731
    ref = SM.child_run(__file__, TMPC / "c4_ref", o)
    x, y = k(TMPC / "c4"), k(TMPC / "c4_ref")
    out["C4"] = {"returncodes": [rc[0], r2[0], ref[0]], "stderr": r2[1], "n": len(y), "same_bodies": x == y, "resumed": SM.state_of(TMPC / "c4", "N1x3_r1", "B")["resumed"]}
    # C5 次案の生成
    s = sim23(TMPC / "c5", {"plan": [["N1x3_r1", ["FH"]]]}, mx, tm)
    cur = [sorted({h["speaker"] for h in b["history"] if h["round"] == max((q["round"] for q in b["history"]), key=lambda z: int(z[5:])) and h["text"]}) for r_, b in s.http.bodies if r_ == "FH"]
    out["C5"] = {"n_FH": len(cur), "both_in_current_round": all(c == ["X", "Y"] for c in cur)}
    return out


def one_case(name):
    ox, r1, r2 = CASES[name]
    d = TMPC / name
    script = {"X": [ox, r1, r2, R18.ACCEPT, R18.ACCEPT], "Y": [OPY, R18.RY[0], R18.RY[0], R18.ACCEPT, R18.ACCEPT]}
    tm = TU.textmap20()
    for t in (ox, r1, r2):
        tm[t["text"]] = t["evidence"]
    inj = {} if name in BASE_ONLY else {"P002": "no_candidates"}

    def sup(S, dd, m):
        return SM.SP23.make_support23(S.E, EN.KB.INT12, cs_name=S.E["cs"], spec_cs=None, modes=("B",), iprime_version=SM.IP16.IPRIME16_VERSION, origin="mock", inject=inj)
    s = SM.Sim23(d, {"plan": [[D, ["B"]]], "cs": "CS0", "support": "real", "max_proposals": 3, "logical_calls": None}, script, tm, make_support=sup)
    r = s.run()
    st = SM.state_of(d, D, "B")
    a = {q: next(x for x in st["attempt_log"] if x["round"] == f"round{q}") for q in (1, 2)}
    recs = {}
    for q in (1, 2):
        tr = st["support_trace"][a[q]["proposal_id"]]
        rx = (tr.get("records_export") or {}).get("X") or []
        w = ((tr.get("weights") or {}).get("B") or {}).get("X") or {}
        top = max(w, key=w.get) if w and max(w.values()) - min(w.values()) > 1e-9 else None
        eff = ((tr.get("effective_this_turn") or {}).get("X") or {}).get("used_in_selection") or {}
        recs[q] = {"wishes": sorted({f"{x.get('item')}|{x.get('scope')}" for x in rx if x.get("type") == "wish" and x.get("status", "active") == "active"}), "levels": sorted({json.dumps([x.get("item"), x.get("value") or (x.get("detail") or {}).get("value"), x.get("status")], ensure_ascii=False) for x in rx if "level" in str(x.get("type"))}),
                   "weights": {k: round(v, 4) for k, v in w.items()}, "favours": top, "types": sorted({str(x.get("type")) for x in rx}), "conflicts": [c.get("kind") for c in eff.get("situational_conflicts") or []], "converted": [y for x in tr["interpretation"] for y in x["converted23"]],
                   "pw": [{k: x[k] for k in ("item", "status", "detail")} for x in rx if x.get("type") == "priority_withdrawal23"]}
    texts = [u for u in st["utterances"] if u.get("text")]
    al = [x for x in st["attempt_log"] if int(x["round"][5:]) < 2]
    fp = EV.focus23(texts, "X", 2, al)
    ev = {"focus": fp.get("item"), "category": fp.get("category"), "wishes": sorted({w["item"] for w in EV.wishes23(fp, 2)}), "conditions": [{k: c[k] for k in ("item", "bound", "value", "status")} for c in fp["conditions23"]], "priority_withdrawals": len(fp["priority_withdrawals23"]),
          "reversals": [x["kind"] for x in fp["reversal22"]["rows"] if x["live"]], "reading_unsettled": fp["reversal22"]["reading_unsettled"]}
    sup_top = recs[2]["favours"] or (next(iter(recs[2]["weights"])) if len(recs[2]["weights"]) == 1 else None)
    return name, {"halted": r["halted"], "classes": [x["class"] for x in st["attempt_log"]], "support": recs, "evaluator": ev, "agree": sup_top == ev["focus"]}


def child_main(argv):
    o = json.loads(argv[1])
    sc = o.pop("script")
    SM.Sim23(Path(argv[0]), o, S22.R19.SCRIPTS19[sc], TU.textmap20()).run()


def cmd_context(a):
    from multiprocessing import Pool
    M.conditions("V23-2_context", COND)
    with M.Unit("V23-2_context", files=FILES_C, impl_files=IMPL_C, implemented="runner23（I′ の文脈）・interpret23・records23（優先だけの取り消し）・pipeline23・support23") as u:
        c, crit, out, t0 = COND["criteria"], {}, {}, time.time()
        if TMPC.exists():
            shutil.rmtree(TMPC)
        TMPC.mkdir(parents=True)
        with Pool(8) as pool:
            ar = pool.map_async(one_case, list(CASES), chunksize=1)
            out["context"] = context_cases()
            res = dict(ar.get())
        out["preference"] = {k: res[k] for k in CASES}
        x, p = out["context"], out["preference"]
        c1 = x["C1"]
        crit[c[0]] = c1["n_iprime"] == c1["n_same_v23"] == c1["n_ids"] == 22 and c1["opening_empty"] and c1["ids_match"] and c1["v22"]["different_speakers"] == ["Y"] and c1["v22"]["extra_speakers"] == ["X"] and c1["v22"]["n_same_X"] == c1["v22"]["n_X"] and c1["v22"]["n_same"] == c1["v22"]["n_X"]
        crit[c[1]] = x["C2"]["v23"] == "covered_seats" and x["C2"]["v22"] == "lawn_area"
        crit[c[2]] = c1["truncated_max"] == 0 and x["C3"]["n_truncated"] > 0 and x["C3"]["kept"] == [40] and x["C3"]["all_tail_of_seen"] and x["C3"]["ids_are_tail"] and x["C3"]["scans_ok"]
        crit[c[3]] = x["C4"]["returncodes"][1:] == [0, 0] and x["C4"]["returncodes"][0] != 0 and x["C4"]["same_bodies"] and x["C4"]["resumed"] == 1
        crit[c[4]] = x["C5"]["n_FH"] == 10 and x["C5"]["both_in_current_round"]
        keep = lambda n: set(p[n]["support"][1]["wishes"]) <= set(p[n]["support"][2]["wishes"]) and p[n]["support"][1]["levels"] == p[n]["support"][2]["levels"]  # noqa: E731
        gone = lambda n: not any(w.startswith("covered_seats|") for w in p[n]["support"][2]["wishes"]) and any(w.startswith("covered_seats|") for w in p[n]["support"][1]["wishes"])  # noqa: E731
        applied = lambda n: any(q["status"] == "applied" and (q["detail"]["withdrawn_comparisons"] or q["detail"]["withdrawn_situational"]) for q in p[n]["support"][2]["pw"])  # noqa: E731
        PW = ("V4_priority_withdrawn", "W1_persistent_priority_withdrawn", "W2_priority_withdrawn_minimum_kept", "W5_no_active_priority", "W6_comparison_from_withdrawn_clause", "W7_other_item_withdrawn", "W8_withdrawn_then_new_wish")
        crit[c[5]] = all(keep(n) for n in PW) and all(applied(n) and p[n]["support"][2]["favours"] is None for n in ("V4_priority_withdrawn", "W1_persistent_priority_withdrawn", "W2_priority_withdrawn_minimum_kept", "W6_comparison_from_withdrawn_clause", "W8_withdrawn_then_new_wish")) and bool(p["W2_priority_withdrawn_minimum_kept"]["support"][2]["levels"]) and gone("W3_wish_withdrawn") and gone("W4_wish_with_minimum_withdrawn")
        w8 = p["W8_withdrawn_then_new_wish"]["support"]
        crit[c[6]] = [(y["from"], y["to"], y["item"]) for y in p["W6_comparison_from_withdrawn_clause"]["support"][2]["converted"]] == [("importance_comparison", "priority_withdrawal23", "covered_seats")] and p["W7_other_item_withdrawn"]["support"][2]["favours"] == "covered_seats" and p["W7_other_item_withdrawn"]["support"][2]["pw"][0]["status"] == "no_active_priority_for_item" and any(w.startswith("seats|") and w not in w8[1]["wishes"] for w in w8[2]["wishes"])
        E = lambda n: p[n]["evaluator"]  # noqa: E731
        crit[c[7]] = all("covered_seats" in E(n)["wishes"] for n in PW) and all(E(n)["priority_withdrawals"] >= 1 and E(n)["category"] not in ("explicit_priority", "this_turn_priority") and E(n)["focus"] != "covered_seats" for n in ("V4_priority_withdrawn", "W1_persistent_priority_withdrawn", "W2_priority_withdrawn_minimum_kept", "W6_comparison_from_withdrawn_clause")) \
            and any(q["item"] == "covered_seats" and q["value"] == 4 and q["status"] == "active" for q in E("W2_priority_withdrawn_minimum_kept")["conditions"]) and all("covered_seats" not in E(n)["wishes"] for n in ("W3_wish_withdrawn", "W4_wish_with_minimum_withdrawn"))
        old = V.load(M.OUT22 / "runs/pw-v22-20261222a/v5/v5_evalref.json")["reversals"]
        cmp_ = {}
        for n in RF.X2:
            w = {k: round(v, 4) for k, v in old[n]["support"]["weights_X"].items()}
            cmp_[n] = {"support_weights_same": w == p[n]["support"][2]["weights"], "v22": {"weights": w, "wishes": old[n]["support"]["active_wish_items"], "focus": old[n]["evaluator"]["focus"], "agree": old[n]["agree"]}, "v23": {"weights": p[n]["support"][2]["weights"], "wishes": p[n]["support"][2]["wishes"], "focus": E(n)["focus"], "category": E(n)["category"], "agree": p[n]["agree"]}}
        out["compared_with_v22"] = cmp_
        out["mismatches"] = [{"case": n, "support_favours": v["support"][2]["favours"], "support_weights": v["support"][2]["weights"], "evaluator_focus": v["evaluator"]["focus"], "evaluator_category": v["evaluator"]["category"], "reading_unsettled": v["evaluator"]["reading_unsettled"]} for n, v in p.items() if not v["agree"]]
        crit[c[8]] = all(cmp_[n]["support_weights_same"] for n in RF.X2 if n != "V4_priority_withdrawn")
        out["sec"] = round(time.time() - t0, 1)
        u.criteria = crit
        u.save("v2/v2_context.json", M.head("V23-2_context", "iprime_context_and_preference_retention", FILES_C, criteria=crit, **out))
        u.findings = [f"I′ の文脈が本人役の見た履歴と一致 v23 {c1['n_same_v23']}/{c1['n_iprime']}・v22 {c1['v22']['n_same']}/{c1['v22']['n_iprime']}", f"支援側と評価側の不一致 {len(out['mismatches'])}/{len(p)}（一致させていない）"]
        u.unverified = ["実 LLM の I′ が取り消し・訂正をどの種類・印で返すか"]
    M.show(crit)
    print(json.dumps({"context": out["context"], "mismatches": out["mismatches"], "sec": out["sec"]}, ensure_ascii=False)[:4500])
    print(json.dumps({k: {"s1": v["support"][1], "s2": v["support"][2], "e": v["evaluator"]} for k, v in out["preference"].items()}, ensure_ascii=False)[:9000])


COMMANDS = {"context": cmd_context}
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "child":
    child_main(sys.argv[2:])
