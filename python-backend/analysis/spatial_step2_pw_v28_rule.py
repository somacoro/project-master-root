"""pw-dev-v28 V28-1: 選択規則②の由来の分類・記録の置き換えと、受け側の局所修正の局所対照。人工の短い発話だけを使う。無送信。"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spatial_step2_pw_v28 as M  # noqa: E402
import spatial_step2_pw_v28_lib as L  # noqa: E402
from plaza_backend.consensus_w28 import origin28, records28, select28  # noqa: E402,F401
from plaza_backend.consensus_w28 import support28 as SP28  # noqa: E402

UNIT = "V28-1_rule"
PK = "python-backend/plaza_backend/consensus_w28/"
FILES = M.FILES + (L.__file__, __file__)
IMPL = tuple(PK + f for f in ("__init__.py", "origin28.py", "interpret28.py", "records28.py", "select28.py", "pipeline28.py", "support28.py", "downstream28.py")) + ("python-backend/analysis/spatial_step2_pw_v28_gen.py", "python-backend/analysis/spatial_step2_pw_v28_lib.py", "python-backend/analysis/spatial_step2_pw_v28_rule.py")
W, ev, Q, LB, TX = L.W, L.ev, L.Q, L.LB, L.TX
A, E_Q, E_N, E_M = "auto_existence", "explicit_quantity", "explicit_necessity", "maintain"
T2, TREE = "table_count", "planted_trees"
MIN2 = ("X", 0, "机は少なくとも2台ほしいです。", [W(T2, "机は少なくとも2台ほしい", quantity=Q(2, "台", "total"))])
# 名前: (発話の列, 期待する有効な下限 [(項目, 範囲, 値, 分類)], 期待する有効な希望, 注)
RULE_CASES = {
    "R1a 必須表現（必ず）": ([("X", 0, "新しい木は必ず植えてほしいです。", [W(TREE, "新しい木は必ず植えてほしい")])], [(TREE, "site", 1, E_N)], [TREE], None),
    "R1b 必須表現（欠かせない）": ([("X", 0, "屋根は欠かせません。", [W("roof_count", "屋根は欠かせません")])], [("roof_count", "site", 1, E_N)], ["roof_count"], None),
    "R1c 必須でない（必ずしも）": ([("X", 0, "必ずしも屋根は必要ないです。", [ev("not_required", "roof_count", "必ずしも屋根は必要ない")])], [], [], None),
    "R1d 強い言い方だけ（どうしても）": ([("X", 0, "どうしても屋根がほしいです。", [W("roof_count", "どうしても屋根がほしい")])], [("roof_count", "site", 1, A)], ["roof_count"], "曖昧として記録"),
    "R1e 必須の語が別の文": ([("X", 0, "屋根を増やしたいです。これは絶対です。", [W("roof_count", "屋根を増やしたい")])], [("roof_count", "site", 1, A)], ["roof_count"], "曖昧として記録"),
    "R1f 二つの項目の並び": ([("X", 0, "机と屋根は必ず置いてほしいです。", [W(T2, "机と屋根は必ず置いてほしい"), W("roof_count", "机と屋根は必ず置いてほしい")])], [("roof_count", "site", 1, E_N), (T2, "site", 1, E_N)], ["roof_count", T2], None),
    "R1g 片方の項目だけに掛かる": ([("X", 0, "机を増やして屋根は必ず置いてほしいです。", [W(T2, "机を増やして"), W("roof_count", "屋根は必ず置いてほしい")])], [("roof_count", "site", 1, E_N), (T2, "site", 1, A)], ["roof_count", T2], "机の側は曖昧として記録"),
    "R1h 他者の希望への言及": ([("X", 0, "Yさんが屋根は必要と言っていたので、私も屋根を置きたいです。", [W("roof_count", "屋根を置きたい")])], [("roof_count", "site", 1, A)], ["roof_count"], "曖昧として記録"),
    "R2a 数量だけの希望（2 台）": ([("X", 0, "机を2台置いてほしいです。", [W(T2, "机を2台置いてほしい", quantity=Q(2, "台", "total"))])], [(T2, "site", 2, E_Q)], [T2], None),
    "R2b 数量だけの希望（値 1）": ([("X", 0, "木を1本植えてほしいです。", [W(TREE, "木を1本植えてほしい", quantity=Q(1, "本", "total"))])], [(TREE, "site", 1, E_Q)], [TREE], None),
    "R2c 数量のない一般の希望（値 1）": ([("X", 0, "新しい木を植えてほしいです。", [W(TREE, "新しい木を植えてほしい")])], [(TREE, "site", 1, A)], [TREE], None),
    "R3a 最低台数（机）": ([MIN2], [(T2, "site", 2, E_Q)], [T2], None),
    "R3b 最低台数（ベンチ）": ([("X", 0, "ベンチは少なくとも5台ほしいです。", [W("bench_count", "ベンチは少なくとも5台ほしい", quantity=Q(5, "台", "total"))])], [("bench_count", "site", 5, E_Q)], [], "重みは作らない"),
    "R4 維持": ([("X", 0, "今ある木は残してほしいです。", [W("trees_preserved", "今ある木は残してほしい", "maintain")])], [("trees_preserved", "site", "base", E_M)], [], None),
    "R5a 単発操作": ([("X", 0, "今回は木を1本追加してください。", [ev("op_request", TREE, "今回は木を1本追加して", "+", "this_turn", quantity=Q(1, "本", "delta"))])], [], [], "op_goal 1 件"),
    "R5b 単発操作（必ず）": ([("X", 0, "今回は必ず木を1本追加してください。", [ev("op_request", TREE, "今回は必ず木を1本追加して", "+", "this_turn", quantity=Q(1, "本", "delta"))])], [], [], "op_goal 1 件"),
    "R6a 明示条件の後の一般の再述": ([MIN2, ("X", 1, "机も増やしたいです。", [W(T2, "机も増やしたい")])], [(T2, "site", 2, E_Q)], [T2], "自動の側は覆われた記録"),
    "R6b 必須の後の一般の再述": ([("X", 0, "屋根は必ず置いてほしいです。", [W("roof_count", "屋根は必ず置いてほしい")]), ("X", 1, "屋根がほしいです。", [W("roof_count", "屋根がほしい")])], [("roof_count", "site", 1, E_N)], ["roof_count"], None),
    "R6c 明示条件の後の必須の再述": ([MIN2, ("X", 1, "机は必ずほしいです。", [W(T2, "机は必ずほしい")])], [(T2, "site", 1, E_N), (T2, "site", 2, E_Q)], [T2], "弱い言い直しで先の条件を下げない"),
    "R6d 別人の再述": ([MIN2, ("Y", 1, "机も増やしたいです。", [W(T2, "机も増やしたい")])], [(T2, "site", 2, E_Q)], [T2], None),
    "R7a 訂正（数量）": ([MIN2, ("X", 1, "やっぱり机は1台でいいです。", [W(T2, "やっぱり机は1台でいい", quantity=Q(1, "台", "total"), change_marker=True)])], [(T2, "site", 1, E_Q)], [T2], None),
    "R7b 撤回": ([MIN2, ("X", 1, "机の希望は取り下げます。", [ev("withdrawal", T2, "机の希望は取り下げます", change_marker=True)])], [], [], None),
    "R7c 撤回（自動の下限）": ([("X", 0, "屋根がほしいです。", [W("roof_count", "屋根がほしい")]), ("X", 1, "屋根の希望は取り下げます。", [ev("withdrawal", "roof_count", "屋根の希望は取り下げます", change_marker=True)])], [], [], None),
    "R7d 撤回（ベンチの台数）": ([("X", 0, "ベンチは少なくとも5台ほしいです。", [W("bench_count", "ベンチは少なくとも5台ほしい", quantity=Q(5, "台", "total"))]), ("X", 1, "ベンチの希望は取り下げます。", [ev("withdrawal", "seats", "ベンチの希望は取り下げます", change_marker=True)])], [], [], None),
    "R8a 明示が先・自動が後（同じ値）": ([("X", 0, "木を1本植えてほしいです。", [W(TREE, "木を1本植えてほしい", quantity=Q(1, "本", "total"))]), ("X", 1, "木がほしいです。", [W(TREE, "木がほしい")])], [(TREE, "site", 1, E_Q)], [TREE], None),
    "R8b 自動が先・明示が後（同じ値）": ([("X", 0, "木がほしいです。", [W(TREE, "木がほしい")]), ("X", 1, "木を1本植えてほしいです。", [W(TREE, "木を1本植えてほしい", quantity=Q(1, "本", "total"))])], [(TREE, "site", 1, E_Q)], [TREE], None),
    "R8c 同じ発話の中": ([("X", 0, "木がほしいです。木は1本植えてほしいです。", [W(TREE, "木がほしい"), W(TREE, "木は1本植えてほしい", quantity=Q(1, "本", "total"))])], [(TREE, "site", 1, E_Q)], [TREE], None),
    "R9 自動の下限の項目の重み": ([("X", 0, "屋根と机がほしいです。", [W("roof_count", "屋根と机がほしい"), W(T2, "屋根と机がほしい")])], [("roof_count", "site", 1, A), (T2, "site", 1, A)], ["roof_count", T2], "二つとも重みが正"),
}
B5 = "ベンチは5台"
BENCH = {
    "最低": ("ベンチは少なくとも5台ほしい", dict(quantity=Q(5, "台", "total")), [("min", 5)]), "合計（条件の語なし）": ("ベンチは合計5台ほしい", dict(quantity=Q(5, "台", "total")), [("min", 5)]),
    "上限": ("ベンチは5台までにしてほしい", dict(quantity=Q(5, "台", "total")), [("max", 5)]), "ちょうど": ("ベンチはちょうど5台ほしい", dict(quantity=Q(5, "台", "total")), [("max", 5), ("min", 5)]),
    "増分": ("ベンチをあと2台増やしてほしい", dict(quantity=Q(2, "台", "delta")), [("min", "base+2")]), "南側の最低": ("南側にベンチが少なくとも2台ほしい", dict(quantity=Q(2, "台", "total"), scope=LB("南")), [("min", 2)]),
    "維持": ("ベンチは今の数のままがいい", dict(d="maintain"), [("min", "base")]), "数だけ（追加か合計か不明）": ("ベンチを3台ほしい", dict(quantity=Q(3, "台", "unknown")), []), "東西に 2 台ずつ": ("東西にベンチを2台ずつほしい", dict(quantity=Q(2, "台", "per_scope_each"), scope=LB("東", "西", logic="each")), [])}
R_, T_ = W("roof_count", "屋根がほしい"), W(T2, "机を増やしたい")
PARTIAL = {
    "P1 独立した希望": ("屋根がほしいです。机を増やしたいです。", [R_, W(T2, "机を撤去したい")], "partially_rejected", ["roof_count"], []),
    "P2 条件付き受容が退けられた時の受容": ("この案でいいです。ただし屋根がほしいです。", [ev("acceptance", None, "この案でいい", None, "this_proposal", proposal_ref={"reference": "current", "label": None}), ev("conditional_acceptance", None, "ただし屋根がほしい", None, "this_proposal", proposal_ref={"reference": "current", "label": None})], "partially_rejected", [], [1]),
    "P3 譲歩が退けられた時の同じ箇所の希望": ("木は減ってもいいので机を増やしたいです。", [ev("conditional_concession", None, "木は減ってもいいので机を増やしたい", None, "persistent", comparison={"preferred": T2, "over": T2}), T_], "partially_rejected", [], [2]),
    "P4 撤回が退けられても、別の節の希望は使う": ("机はもういりません。屋根がほしいです。", [ev("withdrawal", T2, "机はもういりません", None, "this_turn"), R_], "partially_rejected", ["roof_count"], []),
    "P5 全て退けられた": ("屋根がほしいです。", [W("roof_count", "東屋がほしい")], "all_rejected", None, []), "P6 正常な空": ("こんにちは。", [], "normal_empty", [], []),
    "P7 意味上の未対応だけ": ("噴水がほしいです。", [ev("unsupported", None, "噴水がほしい", None, "persistent", topic="噴水", object_text="噴水")], "all_unsupported", [], [])}
COND = {
    "request": "■2・3", "prereg": "prereg_v28.json の selection_rule.local_controls・receiver_fixes",
    "rule_cases": {k: {"turns": [[p, r, t, [[e["type"], e.get("item"), e["span"]] for e in evs]] for p, r, t, evs in v[0]], "expected_levels": v[1], "expected_wishes": v[2], "note": v[3]} for k, v in RULE_CASES.items()},
    "bench": {k: {"text": v[0], "expected": v[2]} for k, v in BENCH.items()}, "partial": {k: {"text": v[0], "evidence": [[e["type"], e.get("item"), e["span"]] for e in v[1]], "expected_outcome": v[2], "expected_wishes": v[3], "expected_held": v[4]} for k, v in PARTIAL.items()},
    "sweep": "公開語彙の全項目 × 許容・単独の重視・非必須（有効期間 3 通り）× 先の希望なし・あり: 例外 0、希望・水準・上限・重みを新しく作らない、先の希望と先の水準が残る、非必須の有効期間が根拠の値",
    "explicit_settings": ["interpret28 の rules26・rules28", "score28 の selection_rule", "run_support28 の rules26・rules28・selection_rule", "make_support28 の候補集合・応答の由来・方式・規則"],
    "ranking": {"S1": "『新しい木は必ず』と『新しい木を植えてほしい』で、①の未達数は同じ・②の未達数は必須の側だけが数える", "S2": "ベンチの最低台数が、配置のベンチの数で判定される", "S3": "項目 11 個で method_not_applicable（no_hypothesis）が記録され、配置を作らない"},
    "criteria": ["K1 由来と記録の対照が全て期待どおり", "K2 曖昧と注記した対照に、曖昧の理由が残る", "K3 ベンチの台数の対照が期待どおり", "K4 部分棄却の対照が期待どおり（区分・使った希望・保留）", "K5 全項目の走査で例外 0・不要な希望と水準 0・先の記録の保持", "K6 設定を省くと例外になる", "K7 順位の対照 S1〜S3"],
    "not_claimed": "人工の短い発話での機構の確認。実 LLM の抽出の正しさや、配置の良し悪しは示さない"}


def levels_of(rec, person="X"):
    d = rec["rounds"][-1]["records_detail26"][person]["levels"]
    return d


def check_rule(name):
    turns, exp, wishes, note = RULE_CASES[name]
    rec = L.dialogue(turns)
    v = L.view(rec)
    got = sorted([(a, b, x, c) for a, b, x, c, s in v["levels"] if s == "active"], key=str)
    want = [tuple(x) for x in exp]
    if any(x[2] == "base" for x in want):
        got2 = [(a, b, "base" if x > 0 else x, c) for a, b, x, c in got]
    else:
        got2 = got
    act = sorted(x.split("|")[0] for x in v["active"])
    evs = L.events(rec)
    amb = [[(e.get("target") or {}).get("item"), (e["origin28"].get("necessity") or {}).get("ambiguous")] for e in evs if e.get("kind") == "level_goal" and (e["origin28"].get("necessity") or {}).get("ambiguous")]
    ok = sorted(got2, key=str) == sorted(want, key=str) and act == sorted(wishes) and (not wishes or all(v["weights"].get(w, 0) > 0 for w in wishes))
    if name.startswith("R5"):
        ok = ok and sum(1 for e in evs if e.get("kind") == "op_goal") == 1
    ex = rec["records_export"]["X"]
    return name, {"ok": ok, "levels": got, "wishes": act, "weights": v["weights"], "ambiguous": amb, "changes": [x["detail"]["rule"] for x in ex if x["type"] == "level_changes28"], "covered": sum(1 for x in ex if x["type"] == "covered_levels28"), "kinds": sorted({e["kind"] for e in evs if e.get("kind")})}


def check_bench(name):
    text, k, exp = BENCH[name]
    k = dict(k)
    d = k.pop("d", "+")
    rec = L.dialogue([("X", 0, text + "です。", [W("bench_count", text, d, **k)])])
    evs = L.events(rec)
    n0 = sum(1 for o in L.env()["st0"]["objects"] if o["type"] == "bench") if isinstance(L.env()["st0"], dict) else sum(1 for o in L.env()["st0"].to_json()["objects"] if o["type"] == "bench")
    want = sorted((b, {"base": n0, "base+2": n0 + 2}.get(v, v)) for b, v in exp)
    got = sorted((e["level"]["bound"], e["level"]["value"]) for e in evs if e.get("kind") in ("level_goal", "max_level13"))
    return name, {"ok": got == want and not any(e.get("kind") == "wish" for e in evs), "got": got, "want": want, "kinds": sorted({e["kind"] for e in evs if e.get("kind")}), "held_reason": [e.get("detail") for e in evs if e.get("kind") == "held13"]}


def check_partial(name):
    text, evs, out, wishes, held = PARTIAL[name]
    rec = L.dialogue([("X", 0, text, evs)])
    r = L.receiver(rec, "round0-X")
    act = sorted(x.split("|")[0] for x in L.view(rec)["active"])
    return name, {"ok": r["outcome"] == out and (wishes is None or act == sorted(wishes)) and [h["index"] for h in r["held"]] == held and (out != "partially_rejected" or bool(r["rejected"] and r["rejected"][0]["errors"])), "outcome": r["outcome"], "wishes": act, "held": r["held"], "rejected": r["rejected"], "evidence": r["evidence"]}


SAY = "この点について述べます"


def sweep(x):
    item, t, p, prior = x
    d = None
    turns = ([("X", 0, "これがほしいです。", [W(item, "これがほしい")])] if prior else []) + [("X", 1 if prior else 0, SAY + "。", [ev(t, item, SAY, d, p)])]
    try:
        rec = L.dialogue(turns)
        uid = f"round{1 if prior else 0}-X"
        evs = L.events(rec, uid)
        new = [e["kind"] for e in evs if e.get("kind") in ("wish", "level_goal", "max_level13", "op_goal")]
        v = L.view(rec)
        keep = True
        if prior:
            r0 = L.dialogue(turns[:1])
            a, b = L.view(r0), v
            keep = a["active"] == b["active"] and [x_[:4] for x_ in a["levels"]] == [x_[:4] for x_ in b["levels"] if x_[4] == "active"] and a["weights"] == b["weights"]
        val = sorted({(e.get("valid") or {}).get("scope") for e in evs if e.get("kind") in ("not_requested14", "tolerance", "emphasis", "not_required")})
        return [item, t, p, prior, "ok" if not new and keep and (not evs or val == [p] or t == "emphasis") and evs else "NG", {"new": new, "kept": keep, "valid": val, "kinds": sorted({str(e.get("kind")) for e in evs}), "rejected": L.receiver(rec, uid)["outcome"]}]
    except Exception as e:  # noqa: BLE001
        return [item, t, p, prior, "例外", {"error": f"{type(e).__name__}: {str(e)[:80]}"}]


# ---- 事後の追加（PH28-2）: 実 LLM が返しうる崩れた形・語彙の組合せで、例外が出ないことの走査。例外は実行全体の停止になるため
SHAPE_T = "西側に木を3本植えたいです。机も増やしたいです。芝生は減ってもいいです。"
SHAPE_GOOD = W(T2, "机も増やしたい")
SHAPE_BASE = {"wish": W(TREE, "西側に木を3本植えたい", scope=LB("西"), quantity=Q(3, "本", "total")), "tolerance": ev("tolerance", "lawn_area", "芝生は減ってもいい", "-", "until_changed"),
              "comparison": ev("importance_comparison", None, "机も増やしたい", None, "persistent", comparison={"preferred": T2, "over": "lawn_area", "form": "explicit"}),
              "conditional": ev("conditional_acceptance", None, "西側に木を3本植えたい", None, "this_proposal", proposal_ref={"reference": "current", "label": None}), "bench": W("bench_count", "机も増やしたい", quantity=Q(3, "台", "total"))}
SHAPE_KEYS = ("type", "span", "item", "object_text", "object_id_text", "scope", "direction", "quantity", "persistence", "comparison", "restore", "concession", "proposal_ref", "condition_text", "change_marker", "understanding", "unresolved", "topic")
SHAPE_SUB = {"scope": ("type", "labels", "logic", "text"), "quantity": ("value", "unit", "mode", "bound"), "comparison": ("preferred", "over", "form"), "proposal_ref": ("reference", "label")}
BADS = ("maintain", [], ["x"], 1, True, {}, {"a": 1}, 0.5, None)


def shape_case(x):
    """欄 1 つを崩した根拠と、正しい根拠を一緒に渡す。例外がなく、退けた時は理由があり、否定・条件の対応が崩れない限り正しい根拠が残る。"""
    n, k, q, v = x
    e = json.loads(json.dumps(SHAPE_BASE[n], ensure_ascii=False))
    if q is None:
        e[k] = v
    else:
        e[k] = dict(e.get(k) or {}, **{q: v})
    try:
        rec = L.dialogue([("X", 0, SHAPE_T, [e, SHAPE_GOOD])])
        r = L.receiver(rec, "round0-X")
        kept = any(T2 in y for y in L.view(rec)["active"]) or any(h["index"] == 2 for h in r["held"])
        return [n, k, q, str(v), "ok" if kept and all(y["errors"] for y in r["rejected"]) else "NG", r["outcome"]]
    except Exception as ex_:  # noqa: BLE001
        return [n, k, q, str(v), "例外", f"{type(ex_).__name__}: {str(ex_)[:80]}"]


COMBO_SCOPE = {"none": TX(), "site": TX("site"), "label": LB("西"), "each": LB("東", "西", logic="each"), "multi": LB("東", "西"), "undefined": TX("undefined_place", "入口のあたり"), "relation": TX("relation", "木のそば")}


def combo_case(x):
    """語彙の中の組合せ（種類 × 項目 × 場所 × 数量 × 有効期間）。意味は問わず、例外がないことだけを見る。前の巡の希望がある時も通す。"""
    t, item, sc, q, p, d = x
    e = ev(t, item, SAY if not q else "3台ここに置きたい", d, p, scope=COMBO_SCOPE[sc])
    if t in ("importance_comparison", "situational_priority", "conditional_concession"):
        e.update(item=None, comparison={"preferred": item, "over": "lawn_area" if item != "lawn_area" else T2, "form": "explicit"})
    if q:
        e["quantity"] = Q(3, "台", q)
    try:
        L.dialogue([("X", 0, "これがほしいです。", [W(item, "これがほしい")]), ("Y", 0, "芝生を広げたいです。", [W("lawn_area", "芝生を広げたい")]), ("X", 1, (SAY if not q else "3台ここに置きたい") + "。", [e])])
        return [*x, "ok"]
    except Exception as ex_:  # noqa: BLE001
        return [*x, f"{type(ex_).__name__}: {str(ex_)[:80]}"]


def combo_jobs(items, types, every=7):
    """全ての組合せから、間隔を空けて規則的に選ぶ（every は組合せの周期と互いに素）。"""
    al = [(t, i, sc, q, p, d) for t in types for i in items for sc in COMBO_SCOPE for q in (None, "total", "delta", "unknown") for p in ("persistent", "this_turn", "until_changed", "unknown") for d in ("+", "-", "maintain", None)]
    return al[::every], len(al)


def settings_checks():
    E, st = L.env(), {}
    from plaza_backend.consensus_w28 import interpret28 as I28
    from plaza_backend.consensus_w28 import pipeline28 as PL28

    def raises(f, kinds=(ValueError, TypeError)):
        try:
            f()
            return False
        except kinds:
            return True
    st["interpret28 rules28 なし"] = raises(lambda: I28.interpret28({"evidence": []}, {"text": ""}, None, None, rules26={}))
    st["interpret28 rules26 なし"] = raises(lambda: I28.interpret28({"evidence": []}, {"text": ""}, None, None, rules28=L.RULES28))
    st["rules28 の鍵の欠け"] = raises(lambda: I28.rules_of28({"origin": True}))
    st["score28 selection_rule なし"] = raises(lambda: select28.score28(None, [], {}))
    st["run_support28 規則なし"] = raises(lambda: L.DS28.run_downstream28(E, L.KB.INT12, {"utterances": [{"utterance_id": "round0-X", "person": "X", "round": 0, "text": "a", "about": "P000"}], "proposals": []}, {"round0-X": {"evidence": []}}))
    full = dict(cs_name="CS2", spec_cs=None, modes=("B",), iprime_version="v", origin="mock", rules26=L.RULES26, rules28=L.RULES28, selection_rule="2")
    for k in ("cs_name", "spec_cs", "modes", "origin", "rules26", "rules28", "selection_rule"):
        st[f"make_support28 {k} なし"] = raises(lambda k_=k: SP28.make_support28(E, L.KB.INT12, **{q: v for q, v in full.items() if q != k_}))
    st["全て明示"] = callable(SP28.make_support28(E, L.KB.INT12, **full))
    return st


ELEVEN = ["event_area", "lawn_area", "planted_trees", "roof_count", "route_center_reach", "seats_near_existing", "seats", "setup_units", "stage_count", "surf_paved", "table_count", "trees_preserved"]      # 有効な希望として数えられる 12 項目（初回の 11 項目は、保留・同じ項目への統合で 9 項目しか数えられず、対照の条件を満たしていなかった）


def rank_case(name):
    k = {}

    def hook(mode, r, cands, base, use, cx):
        rows = r["rows"]
        k.update(n=len(rows), chosen=r["chosen"], chosen_rule1=r["chosen_rule1"], levels=r["levels28"], unmet1=sorted({x["unmet_rule1"] for x in rows}), unmet2=sorted({x["unmet_rule2"] for x in rows}), auto=sum(x["unmet_auto_floor"] for x in rows),
                 bench_ok=all(c["met"] == (sum(1 for o in next(z for z in cands if z["cand_id"] == x["cand_id"])["state"]["objects"] if o["type"] == "bench") >= c["level_value"]) for x in rows[:400] for c in [dict(q, level_value=q["key"][6]) for q in x["conditions"] if q.get("item") == "bench_count"]),
                 rows_rule1={x["cand_id"]: x["unmet_rule1"] for x in rows[:50]})
    turns = {"S1n": [("X", 0, "新しい木は必ず植えてほしいです。", [W(TREE, "新しい木は必ず植えてほしい")])], "S1g": [("X", 0, "新しい木を植えてほしいです。", [W(TREE, "新しい木を植えてほしい")])],
             "S2": [("X", 0, "ベンチは少なくとも8台ほしいです。芝生を広げたいです。", [W("bench_count", "ベンチは少なくとも8台ほしい", quantity=Q(8, "台", "total")), W("lawn_area", "芝生を広げたい")])],
             "S3": [("X", 0, "いろいろほしいです。", [W(i, "いろいろほしい") for i in ELEVEN])]}[name]
    rec = L.dialogue(turns, select=True, row_hook=hook)
    rr = rec["rounds"][-1]
    return name, dict(k, terminated=rec["terminated"], next=rr.get("next"), weights_status=[w["status"] for w in rec.get("weights_status") or []], K=[w["K"] for w in rec.get("weights_status") or []], round_keys=sorted(rr))


def cmd_rule(a):
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES, impl_files=IMPL, implemented="選択規則②（由来の分類・記録の置き換え・順位）と、許容・非必須・重視・ベンチの台数・部分棄却の受け側の修正、設定の明示") as u:
        items = [x["key"] for x in L.env()["vocab15"]["available_items"]]
        jobs = [(i, t, p, pr) for i in items for t, ps in (("tolerance", ("until_changed", "this_turn")), ("emphasis", ("persistent",)), ("not_required", ("persistent", "this_turn", "unknown"))) for p in ps for pr in (False, True)]
        from plaza_backend.consensus_w13 import interpret13 as I13
        I3_TYPES, a_every = I13.I3.TYPES, 31
        with ProcessPoolExecutor(6) as ex:
            f4 = [ex.submit(rank_case, n) for n in ("S1n", "S1g", "S2", "S3")]
            r1, r2, r3 = dict(ex.map(check_rule, RULE_CASES)), dict(ex.map(check_bench, BENCH)), dict(ex.map(check_partial, PARTIAL))
            sw = list(ex.map(sweep, jobs, chunksize=8))
            sj = [(n, k, None, v) for n in SHAPE_BASE for k in SHAPE_KEYS for v in BADS] + [(n, k, q, v) for n in SHAPE_BASE for k, qs in SHAPE_SUB.items() for q in qs for v in BADS]
            sh = list(ex.map(shape_case, sj, chunksize=16))
            cj, n_all = combo_jobs(items, sorted(I3_TYPES), a_every)
            cb = list(ex.map(combo_case, cj, chunksize=64))
            rk = dict(f.result() for f in f4)
        st = settings_checks()
        bad_sw = [x for x in sw if x[4] != "ok"]
        s1n, s1g, s2, s3 = (rk[k] for k in ("S1n", "S1g", "S2", "S3"))
        sr = {"S1": s1n["unmet1"] == s1g["unmet1"] == [0, 1] and s1n["unmet2"] == [0, 1] and s1g["unmet2"] == [0] and s1n["rows_rule1"] is not None,
              "S2": s2["bench_ok"] and s2["unmet2"] == [0, 1] or (s2["bench_ok"] and s2["unmet2"] == [1]), "S3": (s3["terminated"] or {}).get("reason") == "method_not_applicable" and s3["next"] is None and s3["K"][-1]["X"] >= 11 and all(x["X"] == "no_hypothesis" for x in s3["weights_status"])}
        amb = all(r1[k]["ambiguous"] for k, v in RULE_CASES.items() if v[3] and "曖昧" in v[3])
        c = COND["criteria"]
        u.criteria = {c[0]: all(x["ok"] for x in r1.values()), c[1]: amb, c[2]: all(x["ok"] for x in r2.values()), c[3]: all(x["ok"] for x in r3.values()), c[4]: not bad_sw, c[5]: all(st.values()), c[6]: all(sr.values()), "K8（事後の追加 PH28-2）崩れた形の根拠で例外がなく、その根拠だけを理由つきで退け、独立した根拠を使う": all(x[4] == "ok" for x in sh), "K9（事後の追加 PH28-2）語彙の組合せの標本で例外がない": all(x[-1] == "ok" for x in cb)}
        body = {"rule_cases": r1, "bench": r2, "partial": r3, "sweep": {"n": len(sw), "bad": bad_sw, "kinds": sorted({f"{x[1]}:{'+'.join(x[5].get('kinds') or [])}" for x in sw})}, "shape_sweep": {"n": len(sh), "bad": [x for x in sh if x[4] != "ok"][:40], "outcomes": {o: sum(1 for x in sh if x[5] == o) for o in sorted({x[5] for x in sh})}}, "combo_sweep": {"n": len(cb), "n_all_combinations": n_all, "every": a_every, "bad": [x for x in cb if x[-1] != "ok"][:40]}, "settings": st, "ranking": rk, "ranking_ok": sr}
        u.save("v1/v1_rule.json", M.head(UNIT, "local_controls_v28", FILES, criteria=dict(u.criteria), **json.loads(json.dumps(body, ensure_ascii=False, default=str))))
        u.findings = [f"対照 {len(r1)}＋{len(r2)}＋{len(r3)} 件、全項目の走査 {len(sw)} 件（期待と違う {len(bad_sw)} 件）", COND["not_claimed"]]
        ng = {"rule": {k: v for k, v in r1.items() if not v["ok"]}, "bench": {k: v for k, v in r2.items() if not v["ok"]}, "partial": {k: v for k, v in r3.items() if not v["ok"]}, "sweep": bad_sw[:6], "shape": [x for x in sh if x[4] != "ok"][:8], "combo": [x for x in cb if x[-1] != "ok"][:12], "settings": [k for k, v in st.items() if not v], "rank": {} if all(sr.values()) else rk}
    M.show(u.criteria)
    print(json.dumps(ng, ensure_ascii=False, default=str)[:6000])


COMMANDS = {"rule": cmd_rule}
