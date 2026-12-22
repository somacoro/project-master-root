"""pw-dev-v26 V26-4: 時点・不要・数量・交流の測り方の確認と、今回扱う希望ごとの処理の表。無送信。"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spatial_step2_pw_v26 as M  # noqa: E402
import spatial_step2_pw_v26_lib as L  # noqa: E402
from plaza_backend.consensus_w13 import measures13 as M13  # noqa: E402
from plaza_backend.consensus_w25 import evaluate25 as E25  # noqa: E402
from plaza_backend.consensus_w26 import evaluate26 as E26  # noqa: E402

UNIT = "V26-4_eval"
FILES_V = M.FILES + (L.__file__, __file__, E26.__file__)
IMPL_V = ("python-backend/analysis/spatial_step2_pw_v26_eval.py", "python-backend/plaza_backend/consensus_w26/evaluate26.py")
S = lambda i, s, p, n: {"initial": i, "seen": s, "prev": p, "now": n}  # noqa: E731
# 時点の対照: (名前, 値, 行為, v26 の期待, v25 の規則の読み)。結果の前に固定
TIME = [("維持", S(0, 6, 6, 6), "maintain", "維持", "維持"), ("今回悪化", S(0, 6, 6, 4), "maintain", "悪化（今回）", "悪化"), ("悪化した後の横ばい", S(0, 6, 4, 4), "maintain", "悪化のまま（横ばい）", "維持"), ("悪化した後の一部回復", S(0, 6, 3, 4), "maintain", "悪化のまま（一部回復）", "維持"), ("基準の値が 0", S(0, 0, 0, 0), "maintain", "基準の値が 0（維持を確かめられない）", "未達"),
        ("追加の実現", S(0, 0, 0, 2), "add", "実現", "実現"), ("前の巡で実現・今回は同じ", S(0, 0, 2, 2), "add", "実現", "実現"), ("実現した後に一部減った", S(0, 0, 3, 2), "add", "実現（今回は減った）", "悪化"), ("初期から多いだけ", S(0, 2, 2, 2), "add", "未達", "未達"),
        ("求めていないものが減った", S(5, 5, 5, 0), "not_required", "対象外（実現を求めていない）", "対象外（実現を求めていない）"), ("減らす要求の実現", S(5, 5, 5, 2), "reduce", "実現", "実現")]
ACT = [("unneeded", "屋根はいりません", "not_required"), ("unneeded", "机は減らしてほしい", "reduce"), ("unneeded", "ベンチを撤去して", "reduce"), ("maintain", "そのまま", "maintain"), ("unneeded", "不要です", "not_required")]
QTY = [("3台並べてほしい", "unspecified"), ("3台くらい増やしてほしい", "about"), ("あと2台置いてほしい", "delta"), ("少なくとも3台ほしい", "min"), ("合計で6台にしてほしい", "total")]
SCOPES_FIX = "東・西・南・北は公開の初期配置から決めた固定の範囲。『中央』は、席・木・舗装・広さでは固定の矩形（芝生の全ての形の外接矩形）、芝生の広さ（lawn_area）では芝生の領域そのもの（形を変えると範囲も変わる）"
COND = {"request": "【5】", "prereg": "prereg_v26.json の units.V26-4_eval", "time_controls": [[n, v, a, e, o] for n, v, a, e, o in TIME], "act_controls": ACT, "quantity_controls": QTY, "saved": "v24 の FH の提示案 P001〜P010 と、v25 の公開希望の登録簿（評価側・AI の読み）",
        "deferred": "数量・一列配置の追加対照と、交流場所の評価の拡張は、依頼の追加条件により行わない。ここでは区別と集計だけ",
        "criteria": ["E1 4 時点の対照が期待どおり。v25 の規則が横ばいを『維持』と数えることを再現", "E2 不要と減らす要求の対照が期待どおり", "E3 台数と席数を別の欄で出した", "E4 交流の 3 つの測り方を別の欄で出した", "E5 固定の範囲と可変の領域の違いを、同じ配置の値で示した", "E6 今回扱う希望の処理の表がそろった（全ての採点の項目）"]}


def old25(v, act):
    k = ("x", None)
    return E25.outcome25({k: v["seen"]}, {k: v["prev"]}, {k: v["now"]}, {"item": "x", "scope": None, "act": "unneeded" if act == "reduce" else act})["result"]


def person_time():
    """v24 の FH の 20 の人物・時点で、v25 の結果と v26 の結果を比べる。"""
    st, E = L.SM.source_state(), L.env()
    reg = M.V.load(M.OUT25 / "protocol/evaluator_only/wish_register_v25.json")["wishes"]
    s0 = E["st0"] if isinstance(E["st0"], dict) else E["st0"].to_json()
    F = {"P000": E25.facts25(s0, E["scopes"])} | {p["proposal_id"]: E25.facts25(p["state"], E["scopes"]) for p in st["proposals"]}
    seen = {(u["person"], u["round"]): u.get("about") or "P000" for u in st["utterances"]}
    out = []
    for i, a in enumerate(st["attempt_log"]):
        eb, k, nid = L.SM.S24.MT.expected_base24(st, i), int(str(a["round"]).replace("round", "")), a["proposal_id"]
        if nid not in F:
            continue
        for p in L.PERSONS:
            for w in E25.standing25(reg, p, k):
                key = (w["item"], w["scope"])
                if key not in F[nid]:
                    continue
                first = next((r["utterance_id"] for r in reg if r["person"] == p and (r["item"], r["scope"]) == key and r["round"] == w["ref_round"]), None)
                sp = next((r.get("span") for r in reg if r["utterance_id"] == first and (r["item"], r["scope"]) == key), None)
                o = E25.outcome25(F[seen[(p, w["ref_round"])]], F[eb], F[nid], w)["result"]
                v = S(F["P000"][key], F[seen[(p, w["ref_round"])]][key], F[eb][key], F[nid][key])
                out.append({"proposal": nid, "person": p, "item": w["item"], "scope": w["scope"], "act": w["act"], "act26": E26.act26(w["act"], sp), "values": v, "v25": o, "v26": E26.outcome26(v, E26.act26(w["act"], sp))["result"]})
    return out


def handling():
    """今回扱う希望の項目ごとの処理（測定量・満足度・上限・水準・重み・未達数・集約）。値は V26-2 の採点の行から読む。"""
    out = []
    d = M.V.load(M.latest(M.RUN26 / "v2/v2b_recheck.json"))
    from plaza_backend.consensus_w13 import interpret13 as I13
    E = L.env()
    for x in d["rows"]:
        for u_ in x["utility"]:
            item = u_["wish_id"].split(":", 1)[1].split("@")[0]
            it13 = M13.ITEMS13.get(item) or {}
            hi = None
            try:
                hi = 1.0 / E["measurer"].ev.s_of(1.0, item) if hasattr(E["measurer"], "ev") else None
            except Exception:  # noqa: BLE001
                hi = None
            hi = hi or it13.get("hi") or {"lawn_area": 729.0, "event_area": 1621.75, "rest_seats": 69.0, "surf_paved": 1621.75}.get(item)
            out.append({"utterance_id": x["utterance_id"], "n": x["n"], "item": item, "key": u_["wish_id"].split(":", 1)[1], "unit": it13.get("unit") or {"lawn_area": "㎡", "event_area": "㎡", "surf_paved": "㎡", "rest_seats": "席"}.get(item), "satisfaction": f"値 ÷ {round(hi, 2)}（0〜1）", "hi": hi, "weight": u_["weight"],
                        "existence_level": next(([f["level"], f["scope"]] for f in x["floor"] if f["item"] == item), None), "no_existence_level_rule": item in I13.NO_EXISTENCE_LEVEL})
    return out


def cmd_eval(a):
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES_V, impl_files=IMPL_V, implemented="代理評価の時点・行為の区別、交流の 3 つの測り方、希望ごとの処理の表") as u:
        tm = [{"name": n, "values": v, "act": a_, "v26": E26.outcome26(v, a_)["result"], "expected": e, "v25": old25(v, a_), "v25_expected": o} for n, v, a_, e, o in TIME]
        ac = [{"act": x, "span": s, "got": E26.act26(x, s), "expected": e} for x, s, e in ACT]
        qt = [{"text": t, "kind": (E25.quantity25(t) or {}).get("kind"), "unsupported": (E25.quantity25(t) or {}).get("unsupported"), "expected": k} for t, k in QTY]
        pt = person_time()
        dif = [x for x in pt if x["v25"] != x["v26"]]
        E, st = L.env(), L.SM.source_state()
        rect = E["scopes"]["南"]["rect"]
        soc = {p["proposal_id"]: dict(E26.social26(p["state"], rect), existing_indicator=E["measurer"].value(p["state"], "social_spots", "南"), reactions={q: next((z["reaction_choice"] for z in st["utterances"] if z["person"] == q and z.get("reaction_to") == p["proposal_id"]), None) for q in L.PERSONS}) for p in st["proposals"]}
        lawn = {p["proposal_id"]: {"lawn_total": next(v for (i, z), v in E25.facts25(p["state"], E["scopes"]).items() if i == "lawn_area" and z is None), "lawn_in_fixed_center": E25.facts25(p["state"], E["scopes"])[("lawn_area", "中央")], "event_fixed_center": round(E["measurer"].value(p["state"], "event_area", "中央"), 1)} for p in st["proposals"] if p["proposal_id"] in ("P001", "P004", "P007")}
        hd = handling()
        c = COND["criteria"]
        u.criteria = {c[0]: all(x["v26"] == x["expected"] and x["v25"] == x["v25_expected"] for x in tm), c[1]: all(x["got"] == x["expected"] for x in ac) and all(x["kind"] == x["expected"] for x in qt), c[2]: all({"benches", "seats"} <= set(x) for x in soc.values()), c[3]: all({"both_in_range", "benches_near_each_table", "existing_indicator"} <= set(x) for x in soc.values()),
                      c[4]: bool(lawn), c[5]: bool(hd) and all(x["hi"] for x in hd)}
        u.save("v4/v4_eval.json", M.head(UNIT, "evaluation_side_check", FILES_V, criteria=dict(u.criteria), time_controls=tm, act_controls=ac, quantity_controls=qt, person_time={"n": len(pt), "n_different": len(dif), "different": dif, "by_result_v25": count(pt, "v25"), "by_result_v26": count(pt, "v26")}, social_south=soc, lawn_scope={"note": SCOPES_FIX, "values": lawn}, handling=hd,
                                          note="登録簿は AI の読みで、第三者の注釈ではない。値の対応は達成度・受容・方式の優劣ではない"))
        u.findings = [f"FH の保存した案の {len(pt)} の希望・時点のうち、時点と行為の区別で結果の名前が変わるもの {len(dif)}", f"既存の交流場所の指標が 1 以上の案 {sum(1 for x in soc.values() if (x['existing_indicator'] or 0) >= 1)}/{len(soc)}、南に机とベンチがそろう案 {sum(x['both_in_range'] for x in soc.values())}/{len(soc)}"]
    M.show(u.criteria)
    print(json.dumps({"tm_bad": [x for x in tm if x["v26"] != x["expected"] or x["v25"] != x["v25_expected"]], "ac_bad": [x for x in ac if x["got"] != x["expected"]], "qt": qt, "dif": dif, "soc": soc, "lawn": lawn, "hd": hd}, ensure_ascii=False)[:7000])


def count(rows_, k):
    out = {}
    for x in rows_:
        out[x[k]] = out.get(x[k], 0) + 1
    return out


COMMANDS = {"eval": cmd_eval}
