"""希望の解釈（pw-interpret-v15、開発版・未採用）。interpret14 の前後に局所修正を足す（interpret14 以前は変えない）。

v14 の経路で人工対照により再現した不整合だけを直す（V15-1。prereg_v15.json の対照 N・C・Q）。規則名は RULES15_DEFAULT で、一つずつ切り替えられる。
  not_required15   … 構造化の not_required（「増やさなくていい」）を、要求しない記録（not_requested14。記録だけ）にする。
                     v14 では v12 の項目（新植など）が interpret12.object_events に渡り、+ の希望と最低 1 本になっていた。v13 だけの項目（屋根など）は十分性になっていた
  sufficiency15    … v12 の項目の十分性（「新しい木はもう十分」）を、採点と同じ測定の基準量を持つ十分性の記録にする（v14 は interpret12 で例外になっていた）
  conditional15    … 条件付きの希望（persistence=conditional・condition_text、または全文の規則の読みが「〜の時だけ」等の条件の節にある）を、
                     無条件の継続の希望・存在の最低水準にせず、条件の文を持つ conditional_wish（記録だけ。日常の配置の評価に使わない）にする
  units15          … v12・v13 の項目の数量: 単位と項目の一致、（数, 単位）の組が span にあること（units15.check_quantity）。追加（delta）と合計（total）を分け、
                     追加は基準案の値＋数を合計にする（v14 は v12 の項目の追加を合計として扱い、検証もしていなかった）
  negation_r1_15   … 構造化結果の否定（向き −）にも否定の区別を当てる（v14 は全文の規則の経路だけ）: なくていい＝要求しない（記録だけ）、植えないで等＝追加禁止（上限＝基準案の値）、
                     いらない・ない方がいい＝存在を望まない（上限 0）
  concession_protect15 … 「ＡをＶてまでＢをＶなくていい」（守りたい対象Ａ、見送る操作＝Ｂの増加、条件＝「ＡをＶてまで」）を、旧版の条件付きの譲歩（一方が減ってよい）と区別し、
                     conditional_protect15（記録だけ。重み・条件にしない。許容される解釈を併記）にする。Ａが減ってよい・Ｂが減ってよいという意味にしない
  provenance15     … 全てのイベントに版（I′・解釈）と取得元（実LLM・模擬・保存出力・根拠部分の規則・原発話全文の規則・人工イベント）を記録する
"""
import copy
import re
import unicodedata

from ..consensus_w5 import iprime3 as I3
from ..consensus_w10 import interpret10 as I10
from ..consensus_w12 import interpret12 as I12
from ..consensus_w13 import interpret13 as I13
from ..consensus_w14 import interpret14 as I14
from . import units15 as U15

INTERPRET15_VERSION = "pw-interpret-v15"
R1, R2, R2F = I13.R1, I13.R2, I13.R2F
R3 = "R3_artificial"
RULES15_DEFAULT = {"not_required15": True, "sufficiency15": True, "conditional15": True, "units15": True, "negation_r1_15": True, "concession_protect15": True, "provenance15": True}
V1213 = set(I13.ITEMS13_INTERP) | set(I12.V12_ITEMS) | set(I13.ALIASES)
COUNT_ITEMS = {k for k, d in I13.ITEMS13_INTERP.items() if d.get("count")}
ROUTE_SOURCE = {R1: "structured_output", R2: "rule_span", R2F: "rule_fulltext", R3: "artificial_event"}
RX_COND15 = re.compile(r"(?:時|とき|日|間|場合|際)(?:だけ|のみ|に限って|に限り)|(?:なら|たら|れば)、?")
RX_NOT_REQ15 = re.compile(r"なくて(?:も)?(?:いい|よい|大丈夫|かまわない)|必要(?:は)?ない")
RX_ABSENCE15 = re.compile(r"いらない|要らない|ない方が(?:いい|よい)|ないほうが(?:いい|よい)|なくしてほしい")
RX_PROHIBIT15 = re.compile(r"たくない|(?:植え|置か|増やさ|足さ|設置し|作ら)ないで|しないで|ないでほしい")
RX_PROTECT15 = re.compile(r"(?P<a>[^、。]{1,12}?)を(?:削|減ら|なくし|狭く|潰|犠牲に)[^、。]{0,4}?(?:てまで|でまで)(?P<b>[^、。]{1,14}?)(?:を|は)?(?:増やさ|足さ|植えな|置かな|広げな|作らな|設けな)[^、。]{0,6}?(?:なくていい|なくてよい|ないでいい|なくても)")
DEDUP_KINDS = ("wish", "level_goal", "op_goal", "max_level13", "not_requested14", "sufficiency", "conditional_wish")


def _n(s):
    return unicodedata.normalize("NFKC", s or "")


def _item(e):
    t = e.get("target") or {}
    return t.get("item") if isinstance(t, dict) else None


def _overlap(a, b):
    a, b = _n(a), _n(b)
    return bool(a) and bool(b) and (a in b or b in a)


def _clause(text, span):
    """span を含む文（「。」で区切る）の、span より前の部分。"""
    t, s = _n(text), _n(span)
    i = t.find(s)
    if i < 0:
        return ""
    st = t.rfind("。", 0, i) + 1
    return t[st:i + len(s)]


def _com(it, utterance, rule, route=R1):
    return {"span": it.get("span"), "person": utterance["person"], "utterance_id": utterance["utterance_id"], "base_proposal_id": utterance.get("base_proposal_id"), "rule": rule,
            "extractor": INTERPRET15_VERSION, "acquired_by": route, "iprime_type": it.get("type")}


def _scope(X, it, item):
    labs = ((it.get("scope") or {}).get("labels") or [])
    return I13._scope(X, labs[0] if labs else None, item), labs


def pre15(ev_items, utterance, X, spec, bv, r15):
    """構造化結果のうち、v14 の経路で誤る項目を取り出してイベントにする。戻り値: (interpret14 に渡す残り, v15 のイベント, 記録)。"""
    rest, evs, log = [], [], []
    base = utterance.get("base_proposal_id")
    for it in ev_items:
        if not isinstance(it, dict):
            rest.append(it)
            continue
        item = I13.ALIASES.get(it.get("item"), it.get("item"))
        t = it.get("type")
        if item not in V1213 or t not in ("not_required", "sufficiency", "wish", "op_request"):
            rest.append(it)
            continue
        sc, labs = _scope(X, it, item)
        if len(labs) > 1:
            rest.append(it)                                   # 複数の範囲の結び方は interpret13 の扱い（保留・範囲ごと）に任せる
            continue
        com = _com(it, utterance, "interpret15.pre")
        verrs = I13.validate13(dict(it, item=item, quantity=None), utterance.get("text") or "", spec)       # 旧版と同じ検査（type・span・persistence）。数量は下の units15 で検査する
        if verrs:
            evs.append(dict(com, kind="interpret_rejected13", errors=verrs, usable=False, rule="interpret15.validate"))
            log.append({"rule": "validate15", "item": item, "span": it.get("span"), "rejected": verrs})
            continue
        valid = {"scope": "this_turn" if it.get("persistence") == "this_turn" else "persistent", "from_proposal": base}
        if t == "not_required" and r15["not_required15"]:
            evs.append(dict(com, kind="not_requested14", target={"item": item, "scope": sc}, direction="-", negation_class15="not_requested", rule="interpret15.not_required", valid=valid,
                            note15="増設を要求しない（構造化の not_required）。希望・最低水準・撤回・比較にしない（記録だけ）"))
            log.append({"rule": "not_required15", "item": item, "span": it.get("span")})
            continue
        if t == "sufficiency" and item in I12.V12_ITEMS and r15["sufficiency15"]:
            evs.append(dict(com, kind="sufficiency", target={"item": item, "scope": sc}, base_value=bv.value(X, base, item, sc) if bv is not None else None, measure="measures13（採点と同じ）",
                            rule="interpret15.sufficiency", valid=dict(valid, scope="persistent")))
            log.append({"rule": "sufficiency15", "item": item, "span": it.get("span")})
            continue
        cond_text = it.get("condition_text")
        if t == "wish" and r15["conditional15"] and (it.get("persistence") == "conditional" or cond_text):
            evs.append(dict(com, kind="conditional_wish", target={"item": item, "scope": sc}, direction=it.get("direction") or "+", rule="interpret15.conditional", usable=False,
                            condition={"text": cond_text, "applies_to_daily_layout": False}, valid={"scope": "conditional", "from_proposal": base},
                            note15="条件付きの希望。無条件の継続の希望・存在の最低水準にしない（記録だけ）"))
            log.append({"rule": "conditional15", "item": item, "span": it.get("span"), "condition_text": cond_text})
            continue
        q = it.get("quantity")
        if q is not None and t in ("wish", "op_request") and r15["units15"]:
            errs = U15.check_quantity(item, q, it.get("span"))
            if errs:
                evs.append(dict(com, kind="interpret_rejected13", errors=errs, usable=False, rule="interpret15.units"))
                log.append({"rule": "units15", "item": item, "span": it.get("span"), "rejected": errs})
                continue
            d = it.get("direction") or "+"
            unit = U15.UNIT_ALIASES.get(q["unit"], q["unit"])
            b = bv.value(X, base, item, sc) if bv is not None else None
            stated = {"value": q["value"], "unit": unit, "mode": q["mode"]}
            if q["mode"] == "unknown" or d not in ("+",) or (q["mode"] == "delta" and b is None) or q["mode"] == "per_scope_each":
                evs.append(dict(com, kind="held13", reason="meaning_unresolved", detail="数量の向き・追加か合計かが決まらない、または減らす数量（v15 は記録だけ）", target={"item": item, "scope_labels": labs},
                                usable=False, quantity_stated=stated, rule="interpret15.units"))
                log.append({"rule": "units15", "item": item, "span": it.get("span"), "held": stated})
                continue
            total = int(round(b)) + q["value"] if q["mode"] == "delta" else q["value"]
            if t == "op_request":
                evs.append(dict(com, kind="op_goal", goal_type="quantity", target={"item": item, "scope": sc}, direction="+", valid={"scope": "this_turn", "from_proposal": base},
                                quantity={"value": total, "unit": unit, "mode": "total", "scope": sc, "stated": stated}, usable=True, magnitude="stated", base_value=b, rule="interpret15.units"))
            else:
                evs.append(dict(com, kind="wish", target={"item": item, "scope": sc}, direction="+", change_marker=False, valid=valid, rule="interpret15.units",
                                evaluability={"category": 2 if sc else 1, "reason": f"v12・v13 の項目 {item}（数量つき）"}))
                evs.append(dict(com, kind="level_goal", target={"item": item, "scope": sc}, valid=valid, rule="interpret15.units", converter=INTERPRET15_VERSION, not_inferred=["importance（重要度）"],
                                level={"bound": "min", "value": total, "unit": unit, "source": "quantity", "stated": stated, "base_value": b}, level_origin14="quantity"))
            log.append({"rule": "units15", "item": item, "span": it.get("span"), "total": total, "stated": stated})
            continue
        rest.append(it)
    return rest, evs, log


def interpret15(output, utterance, X, vocab, order=(), source_label=None, rules=None, scene_spec=None, rules13=None, base_values=None, rules14=None, rules15=None,
                iprime_version=None, output_origin="unknown"):
    """interpret14 の前後に v15 の修正を足す。output_origin: real_llm・mock・saved_output・none（技術失敗）・artificial。"""
    r15 = dict(RULES15_DEFAULT, **(rules15 or {}))
    out = copy.deepcopy(output) if output is not None else {"evidence": []}
    ev_items = out.get("evidence") or []
    bv = base_values
    rest, ev15, log_pre = pre15(ev_items, utterance, X, scene_spec, bv, r15)
    r = I14.interpret14(dict(out, evidence=rest), utterance, X, vocab, order, source_label or I3.IPRIME3_VERSION, rules=rules, scene_spec=scene_spec, rules13=rules13, base_values=base_values, rules14=rules14)
    evs = [copy.deepcopy(e) for e in r["events"]]
    log = {"pre": log_pre, "dedup_handled": [], "negation_r1": [], "conditional_rule": [], "concession_protect": []}
    base = utterance.get("base_proposal_id")
    text = utterance.get("text") or ""
    # ① v15 で取り出した構造化の根拠と重なる、規則の経路の読みを落とす（interpret13 の全文の規則は、取り出した項目を「構造化結果にない」と見て足し直すため）
    handled = [(e.get("span"), _item(e)) for e in ev15 if e.get("span")]
    keep = []
    for e in evs:
        if e.get("acquired_by") in (R2, R2F) and e.get("kind") in DEDUP_KINDS and any(_overlap(e.get("span"), s) and (_item(e) == i or I14._type_of(_item(e)) == I14._type_of(i) and I14._type_of(i)) for s, i in handled):
            log["dedup_handled"].append({"kind": e.get("kind"), "item": _item(e), "span": e.get("span"), "rule": e.get("rule")})
            continue
        keep.append(e)
    evs = keep
    # ② 構造化結果の否定の区別
    if r15["negation_r1_15"]:
        out2 = []
        drop_max = set()
        for e in evs:
            if e.get("acquired_by") == R1 and e.get("kind") == "wish" and e.get("direction") == "-" and _item(e) in COUNT_ITEMS:
                sp = _n(e.get("span"))
                cls = "not_requested" if RX_NOT_REQ15.search(sp) else "absence" if RX_ABSENCE15.search(sp) else "prohibit_add" if RX_PROHIBIT15.search(sp) else "negation_other"
                e["negation_class15"] = cls
                if cls == "not_requested":
                    e = dict(e, kind="not_requested14", kind_original15="wish", note15="増設を要求しない（なくていい）。上限・向き − の希望にしない（記録だけ）")
                    drop_max.add((_item(e), e.get("span")))
                log["negation_r1"].append({"item": _item(e), "class": cls, "span": e.get("span")})
            out2.append(e)
        evs2 = []
        for e in out2:
            if e.get("acquired_by") == R1 and e.get("kind") == "max_level13":
                if (_item(e), e.get("span")) in drop_max:
                    continue
                sp = _n(e.get("span"))
                if not RX_ABSENCE15.search(sp) and RX_PROHIBIT15.search(sp):
                    v = bv.value(X, base, _item(e), (e.get("target") or {}).get("scope")) if bv is not None else None
                    e = dict(e, level=dict(e["level"], value=v if v is not None else e["level"]["value"], source="prohibit_add15（基準案の値を上限。開発規則・未採用）"), negation_class15="prohibit_add")
                elif RX_ABSENCE15.search(sp):
                    e = dict(e, negation_class15="absence")
            evs2.append(e)
        evs = evs2
    # ③ 規則の経路の読みが条件の節にある時は、条件付きの希望（記録だけ）にする
    if r15["conditional15"]:
        out3 = []
        for e in evs:
            if e.get("acquired_by") in (R2, R2F) and e.get("kind") in ("wish", "level_goal") and _item(e) in V1213 and e.get("direction", "+") in ("+", None):
                cl = _clause(text, e.get("span"))
                m = RX_COND15.search(cl) if cl else None
                if m:
                    log["conditional_rule"].append({"kind": e.get("kind"), "item": _item(e), "span": e.get("span"), "marker": m.group(0)})
                    if e.get("kind") == "level_goal":
                        continue
                    e = dict(e, kind="conditional_wish", usable=False, condition={"text": cl[:m.end()], "applies_to_daily_layout": False}, kind_original15="wish",
                             valid={"scope": "conditional", "from_proposal": base}, note15="条件の節にある全文の規則の読み。無条件の希望・最低水準にしない（記録だけ）")
            out3.append(e)
        evs = out3
    # ④ 守りたい対象と見送る操作（「ＡをＶてまでＢをＶなくていい」）
    if r15["concession_protect15"]:
        out4 = []
        raw_conc = {_n(it.get("span")): it for it in ev_items if isinstance(it, dict) and it.get("type") == "conditional_concession" and it.get("span")}
        for e in evs:
            if e.get("kind") == "conditional_concession" and I10.route_of(e) == R1:          # 旧 4 項目の譲歩は acquired_by を持たない（interpret9 の読みでは構造化の経路）
                m = RX_PROTECT15.search(_n(e.get("span"))) or RX_PROTECT15.search(_n(text))
                c = e.get("comparison") or {}
                raw = raw_conc.get(_n(e.get("span")))
                dec = ((raw.get("concession") if raw is not None else e.get("concession")) or {}).get("decrease_of")      # 出力のままの decrease_of（events13 は over で上書きするため、元の出力を見る）
                if raw is not None and isinstance(raw.get("comparison"), dict):
                    c = dict(c, llm_raw={"preferred": raw["comparison"].get("preferred"), "over": raw["comparison"].get("over")})
                if not m and dec is not None and dec != c.get("over"):
                    # 旧版の意味（over＝減ってよい側＝decrease_of）と食い違う出力は、どちらの読みにも決めずに保留する
                    log["concession_protect"].append({"held": "decrease_of と over が食い違う", "span": e.get("span"), "llm_comparison": c, "llm_concession": e.get("concession")})
                    out4.append({k: v for k, v in e.items() if k not in ("comparison", "concession")} | {"kind": "held13", "reason": "concession_inconsistent15", "kind_original15": "conditional_concession",
                                                                                                    "usable": False, "llm_comparison": c, "llm_concession": e.get("concession")})
                    continue
                if m or dec is None:
                    a = I13._word_item(m.group("a")) if m else c.get("preferred")
                    b = I13._word_item(m.group("b")) if m else c.get("over")
                    e2 = {k: v for k, v in e.items() if k not in ("concession", "comparison")}
                    e2.update(kind="conditional_protect15", kind_original15="conditional_concession", usable=False,
                              protect={"item": a, "text": m.group("a") if m else None}, forgone_op={"op": "increase", "item": b, "text": m.group("b") if m else None},
                              condition={"text": (m.group(0).split("てまで")[0] + "てまで") if m and "てまで" in m.group(0) else None, "applies_to_daily_layout": False},
                              persistence15="unknown", llm_comparison=c, llm_concession=e.get("concession"),
                              llm_comparison_consistent15=(c.get("preferred"), c.get("over")) == (a, b),
                              alternatives15=[{"reading": "importance_comparison（間接。持続性不明）", "preferred": a, "over": b, "persistence": "unknown"},
                                              {"reading": "操作の条件（Ａを減らすなら Ｂを増やさない）", "condition_on": a, "blocked_op": f"increase:{b}"},
                                              {"reading": "保留"}],
                              note15="守りたい対象・見送る操作・条件を区別した記録。重み・達成条件にしない。旧版の条件付きの譲歩（一方が減ってよい）ではない")
                    log["concession_protect"].append({"protect": a, "forgone_increase": b, "span": e.get("span"), "llm_comparison": c, "llm_concession": e.get("concession")})
                    e = e2
            out4.append(e)
        evs = out4
    evs = ev15 + evs
    # ⑤ 版と取得元
    if r15["provenance15"]:
        for e in evs:
            rt = I10.route_of(e)                                  # 旧版の経路のイベントは acquired_by を持たない（interpret9 の route_of と同じ読み）
            e["provenance15"] = {"interpret": INTERPRET15_VERSION, "iprime": iprime_version, "output_origin": output_origin if rt == R1 else None,
                                 "route": ROUTE_SOURCE.get(rt, rt), "acquired_by_set": e.get("acquired_by") is not None, "converter": e.get("extractor") or e.get("converter")}
    val = dict(r["validation"])
    val["rejected"] = list(val.get("rejected") or []) + [{"index": None, "errors": e["errors"], "raw": None, "v15": True} for e in ev15 if e.get("kind") == "interpret_rejected13"]
    added = dict(r["added"], v15=log)
    return dict(r, events=evs, added=added, validation=val, version=INTERPRET15_VERSION, rules15=r15, iprime_version=iprime_version, output_origin=output_origin)
