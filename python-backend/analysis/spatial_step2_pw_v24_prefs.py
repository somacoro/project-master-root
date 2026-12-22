"""pw-dev-v24【2】①: 『優先だけの撤回』を、対象の比較だけに限る（V24-1 prefs）。研究 API を使わない。

同じ台本を v23 と v24 の両方の支援処理・評価で動かし、v23 の消しすぎの再現と、v24 での残り方を並べる。I′ の応答は模擬（根拠の種類と範囲を台本で決める）。
"""
import copy
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v23_context as C23  # noqa: E402  読むだけ（V1〜V6・W1〜W8 の台本）
import spatial_step2_pw_v24 as M  # noqa: E402
import spatial_step2_pw_v24_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w23 import evaluate23 as EV23  # noqa: E402
from plaza_backend.consensus_w24 import evaluate24 as EV24  # noqa: E402

V, EN, R18, RF, S23 = M.V, SM.EN, SM.S22.R18, C23.RF, SM.S23
T, W, mk, C_, TU, OPX, OPY, MINX, WD = R18.T, R18.W, R18.mk, RF.C_, RF.TU, C23.OPX, C23.OPY, C23.MINX, C23.WD
FILES_P = M.FILES + (__file__, SM.__file__)
PK = "python-backend/plaza_backend/consensus_w24/"
IMPL_P = ("python-backend/analysis/spatial_step2_pw_v24_prefs.py", "python-backend/analysis/spatial_step2_pw_v24_gen.py") + tuple(PK + f for f in ("interpret24.py", "records24.py", "pipeline24.py", "support24.py", "evaluate24.py"))
TMPP = M.TMP / "prefs"
D = "N1x3_prf"
A, L, S_ = "covered_seats", "lawn_area", "planted_trees"
PERS = lambda a, b, span: C_(a, b, span, "persistent", "importance_comparison", False)  # noqa: E731
P_L, P_S = "今後も中央の芝生より屋根の下の席を優先してほしい", "今後も新しい木より屋根の下の席を優先してほしい"
TWO = T(P_L + "です。" + P_S + "です。", [PERS(A, L, P_L), PERS(A, S_, P_S)], "request_change")
ONE = T(P_L + "です。", [PERS(A, L, P_L)], "request_change")
NAMED, ITEM = "中央の芝生より屋根の下の席を優先という話は取り消します", "屋根の下の席を優先という話は取り消します"
ALL, THIS, PERW, NOWW = "屋根の下の席を優先という話は全部取り消します", "今回だけの屋根の下の席の優先は取り消します", "今後も屋根の下の席を優先という話は取り消します", "今回は屋根の下の席を優先という話を取り消します"
NOWX = "今回だけは、屋根の下の席の優先を取り消します"
cmpw = lambda span: C_(A, L, span, "persistent", "importance_comparison", True)  # noqa: E731
req = lambda span, ev: T(span + "。", ev, "request_change")  # noqa: E731
BOTH = T(P_L + "です。今回は必ず中央の芝生より屋根の下の席を優先してください。", [PERS(A, L, P_L), C_(A, L, "今回は必ず中央の芝生より屋根の下の席を優先してください", "this_turn", "situational_priority", False)], "request_change")
HOLD = T("もう少し見たいです。", [], "hold")
N9 = {   # 名前: (X の初発, 巡 1, 巡 2)。巡 2 の処理で見る
    "N1_two_pairs_one_named": (OPX, TWO, req(NAMED, [WD(NAMED, A)])),
    "N2_two_pairs_item_only": (OPX, TWO, req(ITEM, [WD(ITEM, A)])),
    "N3_two_pairs_all": (OPX, TWO, req(ALL, [WD(ALL, A)])),
    "N4_two_pairs_both_events_from_one_clause": (OPX, TWO, req(NAMED, [WD(NAMED, A), cmpw(NAMED)])),
    "N5_two_pairs_minimum_kept": (MINX, TWO, req(NAMED, [cmpw(NAMED)])),
    "N6_standing_and_temporary_no_period": (OPX, BOTH, req(ITEM, [WD(ITEM, A)])),
    "N7_standing_and_temporary_temporary_named": (OPX, BOTH, req(THIS, [WD(THIS, A)])),
    "N8_standing_and_temporary_standing_named": (OPX, BOTH, req(PERW, [WD(PERW, A)])),
    "N9_one_pair_withdraw_this_time_only": (OPX, ONE, req(NOWX, [WD(NOWX.split("、")[1], A)])),
    "N10_two_pairs_wish_withdrawn": (OPX, TWO, req(C23.WISHWD.rstrip("。"), [WD("屋根の下の席の希望は取り下げます", A)])),
    "N11_pair_not_stated_before": (OPX, ONE, req("新しい木より屋根の下の席を優先という話は取り消します", [WD("新しい木より屋根の下の席を優先という話は取り消します", A)])),
    "N0a_two_pairs_no_withdrawal": (OPX, TWO, HOLD), "N0b_standing_and_temporary_no_withdrawal": (OPX, BOTH, HOLD), "N0c_one_pair_no_withdrawal": (OPX, ONE, HOLD),
}
CASES = {**C23.CASES, **N9}
BASE_ONLY = C23.BASE_ONLY
EXPECT = {  # 支援側の期待: 状態、残る継続の比較、残る今回限りの比較の数
    "N1_two_pairs_one_named": ("applied", [[A, S_]], None), "N2_two_pairs_item_only": ("target_unresolved", [[A, L], [A, S_]], None), "N3_two_pairs_all": ("applied", [], None), "N4_two_pairs_both_events_from_one_clause": ("applied", [[A, S_]], None),
    "N5_two_pairs_minimum_kept": ("applied", [[A, S_]], None), "N6_standing_and_temporary_no_period": ("period_unresolved", [[A, L]], 1), "N7_standing_and_temporary_temporary_named": ("applied", [[A, L]], 0), "N8_standing_and_temporary_standing_named": ("applied", [], 1),
    "N9_one_pair_withdraw_this_time_only": ("period_unresolved", [[A, L]], None), "N11_pair_not_stated_before": ("pair_not_active", [[A, L]], None)}
COND = {
    "request": "【2】①", "purpose": "優先だけを取り消した時に、公開発話の中で対象と確認できる比較だけを外し、希望・数量の条件・同じ項目の別の比較を残す。対象・有効期間が決まらない時は、どれも消さず未確定として残す",
    "problem_in_v23": "取り消しの事象が優先する側の項目だけを持ち、その項目を優先する比較を全て無効にしていた（支援側・評価側とも）",
    "cases": {k: {"opening": v[0]["text"], "round1": v[1]["text"], "round2": v[2]["text"], "iprime_mock_types": [e["type"] for e in v[2]["evidence"]], "expected_support": EXPECT.get(k)} for k, v in CASES.items()},
    "path": "台本の本人役・模擬の I′・支援処理（CS0・方式 B。v22・v23 の対照と同じ条件）・評価側。N の例は同じ台本を v23 と v24 の両方で動かし、V・W の例は v23 の保存した結果と比べる。巡 2 の処理で見る",
    "not_changed": "I′ の指示文・出力の形・検査（v16）、interpret21、重みの更新（ベイズ更新）・集約・候補の選択、評価の尺度と分母、旧版の保存結果。V2・V3・V5 の読みの区別と、支援側と評価側の不一致は、一致させる方向に変えない",
    "criteria": [
        "P1 v23 の消しすぎの再現: 同じ項目の比較が二つある時、一つだけを名指しした取り消し（N1）でも、項目だけの取り消し（N2）でも、v23 の支援側は両方を消す",
        "P2 v24 の支援側: N1・N4・N5 は名指しした比較だけを外し、もう一つを残す。N3（全部）は両方を外す。状態・残る比較が期待どおり（N1〜N9・N11）",
        "P3 v24 の支援側: 対象・期間が決まらない N2・N6・N9 は、比較を 1 つも変えず、重みも取り消しを述べなかった対照（N0a〜N0c）と同じで、未確定（確認が要る）として、候補の一覧と理由を記録する",
        "P4 どの優先だけの取り消し（V4・W1・W2・W5〜W8・N1〜N9・N11）でも、支援側の希望・数量の水準は減らない。N5 の数量の水準も残る。希望の取り下げ（W3・W4・N10）は v23 と同じ",
        "P5 V1〜V6・W1〜W8 は、支援側の希望・水準・重みと評価側の重点が v23 と同じ（変える必要のない経路が変わっていない）。V2・V3・V5 の、支援側と評価側の読みの違いも同じ",
        "P6 v24 の評価側: N1・N4・N5 で残る比較（新しい木との比較）による重点が続き、N2・N6・N9 では未確定の印が付いて、優先の表明を消さない。N3・N7・N8 は該当する表明だけを外す。希望は全ての場合に残る",
        "P7 一つの節から取り消しと比較の両方が抽出された時（N4）、二つ目の取り消しとして数えず、残す比較を消さない"],
    "not_claimed": "実 LLM の I′ が、取り消しをどの種類・範囲で返すか。語の規則が自然な言い方を網羅すること。未確定の時に、利用者へ確認する対話の仕組みは作っていない（記録だけ）"}

P6B = "P6b v24 の評価側（P6 の訂正版）: N1・N4・N5 は、名指しした比較だけが外れ、新しい木との比較の記録が残る。新しい木は本人の希望の項目ではなく、屋根の下の席と芝生の優劣を示す表明がなくなるので、重点は不明になり、支援側の重みも均等になる。N2・N6・N9 では未確定の印が付いて、優先の表明を消さない。N3・N7・N8 は該当する表明だけを外す。希望は全ての場合に残る（取り下げた N10 を除く）"
COND_B = dict(COND, criteria=[P6B if x.startswith("P6 ") else x for x in COND["criteria"]], amends={
    "of": "V24-1_prefs", "changed": "P6 だけ", "when": "開発時の試行の結果と、判定の途中で止まった 1 回目の実行の後（結果を見た後の訂正）",
    "why": "元の P6 は『残る比較による重点が続く』としたが、残るのは本人の希望にない項目との比較で、希望どうしの優劣の根拠はなくなる。重点を続けると、撤回された優先を推測で残すことになる。実装は変えず、期待を直した", "original_result": "元の P6 は不合格として出力に残し、合格に数え直さない"})


def one_case(args):
    name, ver = args
    ox, r1, r2 = CASES[name]
    d = TMPP / f"{name}_{ver}"
    script = {"X": [ox, r1, r2, R18.ACCEPT, R18.ACCEPT], "Y": [OPY, R18.RY[0], R18.RY[0], R18.ACCEPT, R18.ACCEPT]}
    tm = TU.textmap20()
    for t in (ox, r1, r2):
        tm[t["text"]] = t["evidence"]
    fast = name in N9                                                    # N の例は、巡 0・1 を候補なしにして基準案を開始時の配置のままにする（見るのは巡 2 の記録と重み）
    inj = {"P001": "no_candidates", "P002": "no_candidates"} if fast else {} if name in BASE_ONLY else {"P002": "no_candidates"}
    kw = dict(spec_cs=None, modes=("B",), iprime_version=SM.IP16.IPRIME16_VERSION, origin="mock", inject=inj)
    opts = {"plan": [[D, ["B"]]], "cs": "CS0", "support": "real", "max_proposals": 3, "logical_calls": None}
    if ver == "v24":
        s = SM.Sim24(d, opts, script, tm, make_support=lambda S, dd, m: SM.SP24.make_support24(S.E, EN.KB.INT12, cs_name=S.E["cs"], **kw))
        EV, EK, UK, PT = EV24, "priority_withdrawals24", "priority_withdrawal_unresolved24", "priority_withdrawal24"
    else:
        s = S23.Sim23(d, opts, script, tm, make_support=lambda S, dd, m: S23.SP23.make_support23(S.E, EN.KB.INT12, cs_name=S.E["cs"], **kw))
        EV, EK, UK, PT = EV23, "priority_withdrawals23", None, "priority_withdrawal23"
    s.cfg_over = {"max_consecutive_no_layout": 9} if fast else {}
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
                   "weights": {k: round(v, 4) for k, v in w.items()}, "favours": top, "comparisons_active": sorted([x["preferred"], x["over"]] for x in rx if x.get("type") == "comparison" and x.get("status") == "active"),
                   "n_situational": len(eff.get("situational") or eff.get("situational_comparisons") or []), "converted": [y for x in tr["interpretation"] for y in x["converted23"]], "pw": [{k: x[k] for k in ("item", "status", "detail")} for x in rx if x.get("type") == PT]}
    texts, al = [u for u in st["utterances"] if u.get("text")], [x for x in st["attempt_log"] if int(x["round"][5:]) < 2]
    fp = EV.focus23(texts, "X", 2, al)
    ev = {"focus": fp.get("item"), "category": fp.get("category"), "wishes": sorted({w["item"] for w in EV.wishes23(fp, 2)}), "conditions": [{k: c[k] for k in ("item", "bound", "value", "status")} for c in fp["conditions23"]], "priority_withdrawals": [{k: x.get(k) for k in ("status", "items", "affects", "kept", "period_stated")} for x in fp[EK]],
          "unresolved": bool(fp.get(UK)) if UK else None, "reversals": [x["kind"] for x in fp["reversal22"]["rows"] if x["live"]], "reading_unsettled": fp["reversal22"]["reading_unsettled"]}
    sup_top = recs[2]["favours"] or (next(iter(recs[2]["weights"])) if len(recs[2]["weights"]) == 1 else None)
    return name, ver, {"halted": r["halted"], "classes": [x["class"] for x in st["attempt_log"]], "support": recs, "evaluator": ev, "agree": sup_top == ev["focus"]}


def run_all(names=None):
    from multiprocessing import Pool
    if TMPP.exists():
        shutil.rmtree(TMPP)
    TMPP.mkdir(parents=True)
    out = {}
    with Pool(9) as pool:
        for n, v, r in pool.imap_unordered(one_case, [(n, v) for n in (names or CASES) for v in ("v24", "v23") if v == "v24" or (n in N9 and not n.startswith("N0"))], chunksize=1):
            out.setdefault(n, {})[v] = r
    old = V.load(M.latest(M.OUT23 / "runs/pw-v23-20261222a/v2/v2_context.json"))["preference"]           # V1〜V6・W1〜W8 の v23 の結果は、保存した結果を使う（同じ台本・同じ条件）
    for n in (names or CASES):
        if n in old:
            out[n]["v23"] = dict(old[n], support={int(q): x for q, x in old[n]["support"].items()})             # JSON では巡の番号が文字列になる
    out = {n: out[n] for n in (names or CASES)}
    (TMPP / "all.json").write_text(json.dumps(out, ensure_ascii=False, default=str), encoding="utf-8")                 # 判定だけをやり直せるように、計算の結果を一時領域に残す
    return out


def cmd_prefs(a):
    M.conditions("V24-1_prefs", COND)
    M.conditions("V24-1b_prefs", COND_B)
    with M.Unit("V24-1_prefs", files=FILES_P, impl_files=IMPL_P, implemented="interpret24・records24・pipeline24・support24（支援側）、evaluate24（評価側）: 優先だけの撤回を、対象の比較だけに限る") as u:
        c, crit, t0 = COND_B["criteria"], {}, time.time()
        p = run_all()
        s = lambda n, v="v24", q=2: p[n][v]["support"][q]  # noqa: E731
        e = lambda n, v="v24": p[n][v]["evaluator"]  # noqa: E731
        crit[c[0]] = all(s(n, "v23", 1)["comparisons_active"] == [[A, L], [A, S_]] and s(n, "v23")["comparisons_active"] == [] for n in ("N1_two_pairs_one_named", "N2_two_pairs_item_only"))
        chk = {}
        for n, (st, kept, ns) in EXPECT.items():
            pw = s(n)["pw"]
            chk[n] = len(pw) == 1 and pw[0]["status"] == st and s(n)["comparisons_active"] == sorted(kept) and (ns is None or len(pw[0]["detail"]["active_before"]) - len(pw[0]["detail"]["withdrawn_comparisons"]) - len(pw[0]["detail"]["withdrawn_situational"]) - len(kept) == ns)
        crit[c[1]] = all(chk.values())
        un = ("N2_two_pairs_item_only", "N6_standing_and_temporary_no_period", "N9_one_pair_withdraw_this_time_only")
        crit[c[2]] = all(s(n)["comparisons_active"] == s(n, q=1)["comparisons_active"] and s(n)["pw"][0]["detail"]["needs_confirmation"] and s(n)["pw"][0]["detail"]["active_before"] == s(n)["pw"][0]["detail"]["kept_comparisons"] and not s(n)["pw"][0]["detail"]["withdrawn_situational"] for n in un) and all(s(n)["weights"] and s(n)["weights"] == s(z)["weights"] for n, z in zip(un, ("N0a_two_pairs_no_withdrawal", "N0b_standing_and_temporary_no_withdrawal", "N0c_one_pair_no_withdrawal")))
        PW = [n for n in p if n not in ("V1_correction_marked", "V2_correction_marker_missing", "V3_unmarked_reversal", "V5_persistent_then_this_turn", "V6_persistent_corrected", "W3_wish_withdrawn", "W4_wish_with_minimum_withdrawn", "N10_two_pairs_wish_withdrawn") and not n.startswith("N0")]
        WI = ("W3_wish_withdrawn", "W4_wish_with_minimum_withdrawn", "N10_two_pairs_wish_withdrawn")
        crit[c[3]] = all(set(s(n, q=1)["wishes"]) <= set(s(n)["wishes"]) and set(s(n, q=1)["levels"]) <= set(s(n)["levels"]) for n in PW) and bool(s("N5_two_pairs_minimum_kept")["levels"]) and all((s(n)["wishes"], s(n)["levels"], s(n)["weights"], s(n)["comparisons_active"]) == (s(n, "v23")["wishes"], s(n, "v23")["levels"], s(n, "v23")["weights"], s(n, "v23").get("comparisons_active", s(n)["comparisons_active"])) for n in WI)
        same = {n: {"support": all(s(n)[k] == s(n, "v23")[k] for k in ("wishes", "levels", "weights", "favours")), "evaluator": all(e(n)[k] == e(n, "v23")[k] for k in ("focus", "category", "wishes", "conditions", "reversals", "reading_unsettled")), "agree": p[n]["v24"]["agree"] == p[n]["v23"]["agree"]} for n in C23.CASES}
        crit[c[4]] = all(all(v.values()) for v in same.values())
        ek = lambda n: e(n)["priority_withdrawals"][-1]  # noqa: E731
        kept = lambda n: sorted([x["a"], x["b"]] for x in ek(n)["kept"])  # noqa: E731
        NM = ("N1_two_pairs_one_named", "N4_two_pairs_both_events_from_one_clause", "N5_two_pairs_minimum_kept")
        others = all(e(n)["unresolved"] and not ek(n)["affects"] and e(n)["focus"] == A for n in un) \
            and ek("N3_two_pairs_all")["status"] == "applied" and not kept("N3_two_pairs_all") and all(A in e(n)["wishes"] for n in N9 if n != "N10_two_pairs_wish_withdrawn") and ek("N7_standing_and_temporary_temporary_named")["status"] == "applied" and [x["validity"] for x in ek("N7_standing_and_temporary_temporary_named")["kept"]] == ["persistent"] and [x["validity"] for x in ek("N8_standing_and_temporary_standing_named")["kept"]] == ["this_turn"] and all(any(q["item"] == A and q["value"] == 4 and q["status"] == "active" for q in e(n)["conditions"]) for n in ("N5_two_pairs_minimum_kept", "W2_priority_withdrawn_minimum_kept"))
        named = all(ek(n)["status"] == "applied" and kept(n) == [[A, S_]] for n in NM)
        crit[c[5]] = others and named and all(e(n)["focus"] is None and e(n)["category"] == "focus_unknown" and s(n)["favours"] is None for n in NM)
        first = {next(x for x in COND["criteria"] if x.startswith("P6 ")): others and named and all(e(n)["focus"] == A for n in NM)}               # 元の P6 の判定（残す）
        n4 = s("N4_two_pairs_both_events_from_one_clause")
        crit[c[6]] = [x["to"] for x in n4["converted"]] == ["priority_withdrawal24", "merged_into_same_clause"] and len(n4["pw"]) == 1 and n4["comparisons_active"] == [[A, S_]]
        u.criteria = crit
        out = {"cases": p, "criteria_first_version": first, "amended": COND_B["amends"], "expected_check": chk, "same_as_v23": same, "changed_from_v23": [n for n in p if "v23" in p[n] and (s(n)["weights"], s(n)["wishes"]) != (s(n, "v23")["weights"], s(n, "v23")["wishes"])], "mismatch_support_evaluator_v24": [n for n in p if not p[n]["v24"]["agree"]], "sec": round(time.time() - t0, 1)}
        u.save("v1/v1_prefs.json", M.head("V24-1_prefs", "priority_only_withdrawal", FILES_P, criteria=crit, **out))
        u.findings = [f"v23 と支援側の結果が変わった例 {out['changed_from_v23']}", f"支援側と評価側の重点の不一致 {len(out['mismatch_support_evaluator_v24'])}/{len(p)}（一致させていない）"]
        u.unverified = ["実 LLM の I′ が取り消しをどの種類・範囲で返すか"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("expected_check", "changed_from_v23", "mismatch_support_evaluator_v24", "sec")}, ensure_ascii=False))


COMMANDS = {"prefs": cmd_prefs}
