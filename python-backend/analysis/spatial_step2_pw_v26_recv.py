"""pw-dev-v26 V26-2: 公開語彙と受け側の対応、受け側の局所修正の確認、人工対照、修正後の記録・採点の追跡。無送信。"""
import copy
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spatial_step2_pw_v26 as M  # noqa: E402
import spatial_step2_pw_v26_lib as L  # noqa: E402
import spatial_step2_pw_v26_trace as T  # noqa: E402
from plaza_backend.consensus_w2.wishset2 import scope_key  # noqa: E402
from plaza_backend.consensus_w26 import interpret26 as I26  # noqa: E402
from plaza_backend.consensus_w26 import places26 as P26  # noqa: E402
from plaza_backend.consensus_w26 import trace26 as TR  # noqa: E402

UNIT = "V26-2_recv"
FILES_R = M.FILES + (L.__file__, T.__file__, __file__, I26.__file__, P26.__file__, TR.__file__)
IMPL_R = ("python-backend/analysis/spatial_step2_pw_v26_recv.py", "python-backend/plaza_backend/consensus_w26/interpret26.py", "python-backend/plaza_backend/consensus_w26/places26.py")
RULES = ["not_required_surface", "multi_logic_from_text", "near_tree_relation", "paving_places", "maintain_without_increase"]
# 規則ごとに変わってよい根拠（発話, 番号）。結果を見る前に固定
TARGET = {"not_required_surface": [["round0-Y", 1]], "multi_logic_from_text": [["round0-Y", 4], ["round7-X", 2]], "near_tree_relation": [["round0-X", 5]], "paving_places": [["round0-X", 6], ["round0-X", 7], ["round1-X", 5], ["round7-X", 4]],
          "maintain_without_increase": [["round0-X", 3], ["round1-X", 3], ["round7-X", 3]]}
FORMS = [("wish+", "wish", "+", "persistent"), ("wish-", "wish", "-", "persistent"), ("maintain", "wish", "maintain", "persistent"), ("op_request", "op_request", "+", "this_turn"), ("sufficiency", "sufficiency", None, "persistent"), ("not_required", "not_required", None, "persistent"),
         ("withdrawal", "withdrawal", None, "persistent"), ("tolerance", "tolerance", "-", "persistent"), ("emphasis", "emphasis", None, "persistent")]
NEUTRAL = "この点について述べます"
W = lambda item, span, scope, t="wish", d="+", p="persistent": {"type": t, "span": span, "item": item, "scope": scope, "direction": d, "persistence": p, "change_marker": False, "understanding": "full"}  # noqa: E731
LB = lambda *a: {"type": "label" if len(a) == 1 else "multi", "labels": list(a), "logic": None, "text": None}  # noqa: E731
TX = lambda t, s: {"type": t, "labels": [], "logic": None, "text": s}  # noqa: E731
# 人工対照: (名前, 発話, 根拠, 期待するイベントの集合 {(種類, 項目, 範囲)}）。『読めない時は保留』を含む
CTRL = [
    ("both_tozai", "東西の木のそばに席がほしいです。", W("rest_seats", "東西の木のそばに席がほしい", LB("東", "西")), {("wish", "rest_seats", "geo:東"), ("wish", "rest_seats", "geo:西")}),
    ("both_to", "東側と西側の木のそばに席がほしいです。", W("seats_near_any_tree", "東側と西側の木のそばに席がほしい", LB("東", "西")), {("wish", "seats_near_any_tree", "geo:東"), ("wish", "seats_near_any_tree", "geo:西")}),
    ("either_ka", "東か西の木のそばに席がほしいです。", W("seats_near_any_tree", "東か西の木のそばに席がほしい", LB("東", "西")), {("held13", "seats_near_any_tree", None)}),
    ("either_or", "東と西のどちらかに席がほしいです。", W("seats_near_any_tree", "東と西のどちらかに席がほしい", LB("東", "西")), {("held13", "seats_near_any_tree", None)}),
    ("unclear_ya", "東や西の木のそばに席がほしいです。", W("seats_near_any_tree", "東や西の木のそばに席がほしい", LB("東", "西")), {("held13", "seats_near_any_tree", None)}),
    ("near_site", "木のそばに席がほしいです。", W("rest_seats", "木のそばに席がほしい", TX("relation", "木のそば")), {("wish", "rest_seats", "site")}),
    ("near_east", "東側の木の近くに席がほしいです。", W("rest_seats", "東側の木の近くに席がほしい", TX("relation", "東側の木の近く")), {("wish", "rest_seats", "geo:東")}),
    ("near_existing_kept", "今ある木のそばに席がほしいです。", W("rest_seats", "今ある木のそばに席がほしい", TX("relation", "今ある木のそば")), {("wish~held", "rest_seats", "site")}),
    ("near_stage_kept", "ステージのそばに席がほしいです。", W("rest_seats", "ステージのそばに席がほしい", TX("relation", "ステージのそば")), {("wish~held", "rest_seats", "site")}),
    ("pave_toilet", "トイレの周りを舗装してほしいです。", W("surf_paved", "トイレの周りを舗装してほしい", TX("relation", "トイレの周り")), {("wish", "surf_paved", "geo:トイレ周辺")}),
    ("pave_two", "トイレの周りと南側の通路を舗装してほしいです。", W("surf_paved", "トイレの周りと南側の通路を舗装してほしい", TX("relation", "トイレの周りと南側の通路")), {("wish", "surf_paved", "geo:トイレ周辺"), ("wish", "surf_paved", "geo:南")}),
    ("pave_unknown", "西の道路沿いを舗装してほしいです。", W("surf_paved", "西の道路沿いを舗装してほしい", TX("undefined_place", "西の道路沿い")), {("held13", "surf_paved", None)}),
    ("pave_either", "トイレの周りか南側のどちらかを舗装してほしいです。", W("surf_paved", "トイレの周りか南側のどちらかを舗装してほしい", LB("トイレ", "南")), {("held13", "surf_paved", None)}),
    ("pave_site", "広場を舗装してほしいです。", W("surf_paved", "広場を舗装してほしい", TX("none", None)), {("wish", "surf_paved", "site")}),
    ("lawn_not_required", "芝生にはこだわりません。", W("surf_lawn", "芝生にはこだわりません", TX("none", None), "not_required", None), {("not_requested14", "surf_lawn", "site")}),
    ("lawn_reduce", "芝生を減らしてほしいです。", W("lawn_area", "芝生を減らしてほしい", TX("none", None), "wish", "-"), {("wish-", "lawn_area", "site")}),
    ("lawn_keep", "芝生はこのままがいいです。", W("lawn_area", "芝生はこのままがいい", TX("none", None), "wish", "maintain"), {("wish~maintain", "lawn_area", "site"), ("level_goal", "lawn_area", "site")}),
    ("lawn_enough", "芝生はもう十分です。", W("lawn_area", "芝生はもう十分です", TX("none", None), "sufficiency", None), {("sufficiency", "lawn_area", "site")}),
    ("lawn_withdraw", "芝生の希望は取り下げます。", W("lawn_area", "芝生の希望は取り下げます", TX("none", None), "withdrawal", None), {("withdrawal", "lawn_area", "site")}),
    ("trees_keep", "今ある木は残してほしいです。", W("trees_preserved", "今ある木は残してほしい", TX("none", None), "wish", "maintain"), {("wish~maintain", "trees_preserved", "site"), ("level_goal", "trees_preserved", "site")}),
]
SEMANTIC = ["lawn_not_required", "lawn_reduce", "lawn_keep", "lawn_enough", "lawn_withdraw"]
COND = {"request": "【3】", "prereg": "prereg_v26.json の units.V26-2_recv・rules26", "rules": RULES, "targets": TARGET, "forms": [f[0] for f in FORMS], "vocab_table": "公開語彙の全ての項目 × 種類 9 × 範囲 2（なし・南）を、同じ中立の文で 1 件ずつ解釈に通す（人工。文は意味を持たない）",
        "controls": {n: {"text": t, "evidence": {k: e[k] for k in ("type", "item", "scope", "direction")}, "expected": sorted([list(map(str, x)) for x in exp])} for n, t, e, exp in CTRL}, "semantic_controls": SEMANTIC,
        "maintain_check": "維持だけの根拠 1 件（round7-X の 3 番、round0-X の 3 番）を単独で通し、規則なしで正の重みが付くかを見る。付けば maintain_without_increase を有効の側に入れる（事前登録の条件）",
        "weights": "規則の前後で、比較の証拠の数が 0 のまま・項目の重みの合計が 1・場所を分けた項目の重みの数が 1 つ",
        "criteria": ["C1 対応表の全ての組に結果が付き、棄却される組を直すもの・直さないものに分けた", "C2 規則ごとに、変わった根拠が事前の対象と一致", "C3 場所の対照が全て期待どおり（読めない結び方は保留のまま）", "C4 場所を分けても重み・比較・水準が重複しない", "C5 こだわらない・減らす・維持・十分・撤回が別の記録になる", "C6 木の近くの席は木陰・温熱の項目を作らず、既存木・新植・任意の木・方角の区別が残る", "C7 道路沿いの余地は未対応のまま",
                     "C8 修正後の 3 条件の採点で、記録・重み・水準・選択が対応し、範囲が落ちた根拠が 0"]}


def run_text(text, evs, rules):
    """人工の 1 発話（round0-X の位置）を解釈に通す。"""
    st = copy.deepcopy(L.SM.source_state())
    st["utterances"] = [dict(u, text=text) for u in st["utterances"] if u["utterance_id"] == "round0-X"]
    return L.DS26.run_downstream26(L.env(), L.KB.INT12, st, {"round0-X": json.dumps({"evidence": evs}, ensure_ascii=False)}, select=False, origin="mock", rules26=rules)


def sig(e):
    t, k = e.get("target") or {}, e.get("kind")
    if k == "wish":
        k = {"-": "wish-", "maintain": "wish~maintain"}.get(e.get("direction"), "wish~held" if t.get("relation") else "wish")
    return (k, t.get("item"), None if k == "held13" else scope_key(t.get("scope")))


def events(rec):
    return [x["event"] for x in rec["event_log"]["events"]]


def outcome(rec):
    evs = events(rec)
    if any(e.get("validation_rejected") for e in evs) or any(e.get("kind") == "interpret_rejected13" for e in evs):
        return "棄却"
    ks = sorted({sig(e)[0] for e in evs if e.get("kind")})
    if not ks:
        return "イベントなし"
    un = any(((e.get("target") or {}).get("scope") or {}).get("kind") == "unresolved" for e in evs)
    return "+".join(ks) + ("（範囲未確定）" if un else "")


def _vocab_job(x):
    item, (name, t, d, p), lab, on = x
    ev = W(item, NEUTRAL, LB(lab) if lab else TX("none", None), t, d, p)
    try:
        r = outcome(run_text(NEUTRAL + "。", [ev], I26.RULES26_ON if on else {}))
    except Exception as ex:  # noqa: BLE001  例外も結果として残す（棄却・希望なしに読み替えない）
        r = f"例外 {type(ex).__name__}: {str(ex)[:60]}"
    return [item, name, lab or "なし", "on" if on else "off", r]


def by_evidence(rec, uid):
    out = {}
    for e in events(rec):
        if e.get("utterance_id") == uid:
            body = {k: v for k, v in e.items() if k not in ("ev_id", "evidence_ref26", "evidence_id", "event_id", "seq")}
            for n in e.get("evidence_ref26") or [0]:
                out.setdefault(n, []).append(json.dumps(body, ensure_ascii=False, sort_keys=True, default=str))
    return {k: sorted(v) for k, v in out.items()}


def rule_effects():
    out = {}
    for rule in RULES:
        ch = []
        for uid in L.UTTS:
            us = [uid]
            a, b = by_evidence(L.interpret_only(us, {"trace": True}), uid), by_evidence(L.interpret_only(us, {"trace": True, rule: True}), uid)
            ch += [[uid, n] for n in sorted(set(a) | set(b)) if a.get(n) != b.get(n) and n != 0]
        out[rule] = ch
    return out


def maintain_only():
    out = {}
    for uid, n in (("round7-X", 3), ("round0-X", 3)):
        for on in (False, True):
            keep = lambda u, ev, n_=n: [ev[n_ - 1]]  # noqa: E731
            rec = L.interpret_only([uid], {"maintain_without_increase": on, "trace": True}, edit=keep)
            s = rec["rounds"][-1]["records_after"]["X"]
            out[f"{uid}#{n}|{'on' if on else 'off'}"] = {"weights": s.get("weights_B"), "active": s.get("active_wish_keys"), "held": s.get("held_wish_keys"), "levels": s.get("levels")}
    return out


def cmd_recv(a):
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES_R, impl_files=IMPL_R, implemented="受け側の局所修正（規則 5 つと追跡）、語彙の対応表、人工対照、修正後の採点") as u:
        items = [x["key"] for x in L.env()["vocab15"]["available_items"]]
        jobs = [(i, f, lab, on) for i in items for f in FORMS for lab in (None, "南") for on in (False, True)]
        with ProcessPoolExecutor(min(6, os.cpu_count() or 4)) as ex:
            vt = list(ex.map(_vocab_job, jobs, chunksize=12))
        rej = {s: [r[:3] for r in vt if r[3] == s and (r[4] == "棄却" or r[4].startswith("例外") or r[4] == "イベントなし")] for s in ("off", "on")}
        fixed = [r for r in rej["off"] if r not in rej["on"]]
        eff = rule_effects()
        mo = maintain_only()
        need_maintain = all(v["weights"] and any(w > 0 for w in v["weights"].values()) for k, v in mo.items() if k.endswith("|off"))
        gone = all(not v["weights"] and v["levels"] for k, v in mo.items() if k.endswith("|on"))
        ctl = {}
        for n, t, e, exp in CTRL:
            evs = [x for x in events(run_text(t, [e], I26.RULES26_ON)) if x.get("kind")]
            got = {sig(x) for x in evs}
            ctl[n] = {"got": sorted([list(map(str, x)) for x in got]), "ok": got == exp, "shade_items": sorted({str((x.get("target") or {}).get("item")) for x in evs if "shade" in str((x.get("target") or {}).get("item"))})}
        # 場所を分けた時の重み・比較
        one = run_text("東側の木のそばに席がほしいです。中央を広くしたいです。", [W("rest_seats", "東側の木のそばに席がほしい", LB("東")), W("event_area", "中央を広くしたい", LB("中央"))], I26.RULES26_ON)
        two = run_text("東西の木のそばに席がほしいです。中央を広くしたいです。", [W("rest_seats", "東西の木のそばに席がほしい", LB("東", "西")), W("event_area", "中央を広くしたい", LB("中央"))], I26.RULES26_ON)
        r1, r2 = (x["rounds"][-1] for x in (one, two))
        split = {"one": r1["records_after"]["X"]["weights_B"], "two": r2["records_after"]["X"]["weights_B"], "n_comparisons": [r1["records_detail26"]["X"]["n_comparisons"], r2["records_detail26"]["X"]["n_comparisons"]], "n_levels": [len(r1["records_detail26"]["X"]["levels"]), len(r2["records_detail26"]["X"]["levels"])]}
        res = L.run_jobs([f"{c}_on" for c in L.CASES], 3)
        rows_ = T.table(L.ON, "on")
        off = {(x["utterance_id"], x["n"]): x for x in V_load_v1()["rows"]}
        for x in rows_:
            x["expected_ids"], x["state_before"] = off[(x["utterance_id"], x["n"])]["expected_ids"], off[(x["utterance_id"], x["n"])]["state"]
        st = {}
        for x in rows_:
            st[x["state"]] = st.get(x["state"], 0) + 1
        lost = [[x["utterance_id"], x["n"], x["place_lost"]] for x in rows_ if x["place_lost"]]
        wsum = all(abs(sum(v.values()) - 1) < 1e-6 for r in res.values() for v in r["weights"].values() if v)
        road = next(x for x in rows_ if (x["utterance_id"], x["n"]) == ("round0-Y", 6))
        c = COND["criteria"]
        u.criteria = {c[0]: len(vt) == len(jobs), c[1]: {k: sorted(v) for k, v in eff.items()} == {k: sorted(v) for k, v in TARGET.items()}, c[2]: all(v["ok"] for n, v in ctl.items() if n not in SEMANTIC), c[3]: split["one"] == split["two"] and split["n_comparisons"] == [0, 0] and split["n_levels"][0] == split["n_levels"][1] and wsum,
                      c[4]: all(ctl[n]["ok"] for n in SEMANTIC) and len({json.dumps(ctl[n]["got"]) for n in SEMANTIC}) == len(SEMANTIC), c[5]: all(not v["shade_items"] for v in ctl.values()) and all(ctl[n]["ok"] for n in ("near_site", "near_east", "near_existing_kept", "both_to")), c[6]: road["state"] == "record_only" and [e["kind"] for e in road["events"]] == ["unsupported"],
                      c[7]: not lost and all(x["events"] for x in rows_)}
        u.save("v2/v2_recv.json", M.head(UNIT, "local_fix", FILES_R, criteria=dict(u.criteria), vocab_table=vt, rejected=rej, fixed_by_rules=fixed, rule_effects=eff, maintain_only=mo, maintain_rule_enabled=need_maintain and gone, controls=ctl, split_check=split,
                                         jobs={k: {q: v[q] for q in ("n_candidates", "chosen", "chosen_ops", "weights", "scored", "levels", "n_unmet_by_all", "sec")} for k, v in res.items()}, rows=rows_, state_counts=st, place_lost=lost, toilet_scope=P26.scopes26(L.env()["scopes"], L.env()["sc"], {"paving_places": True}).get(P26.TOILET),
                                         note="人工対照は意味の確認用の短い文で、実の発話ではない。修正後の選択は採点の対応を確かめる計算で、B の対話の結果ではない"))
        u.findings = [f"語彙の対応表 {len(vt)} 組: 棄却・例外・イベントなしは規則なし {len(rej['off'])}・規則あり {len(rej['on'])}", f"維持だけの発話に正の重みが付くことの確認 {need_maintain}（規則を有効にした後は水準だけ {gone}）", f"修正後の根拠 23 件の状態 {st}・範囲が落ちた根拠 {len(lost)}"]
    M.show(u.criteria)
    print(json.dumps({"rej_off": rej["off"], "rej_on": rej["on"], "eff": eff, "mo": mo, "ctl_bad": {k: v for k, v in ctl.items() if not v["ok"]}, "split": split, "states": st, "lost": lost, "chosen": {k: [v["chosen_ops"], v["scored"], v["levels"]] for k, v in res.items()}}, ensure_ascii=False, default=str)[:9000])


def V_load_v1():
    return M.V.load(M.latest(M.RUN26 / "v1/v1_repro.json"))


COMMANDS = {"recv": cmd_recv}
