"""解釈の後処理（pw-interpret-v18、開発版・未採用）。interpret15 の前後に、v17 の実抽出で下流に届いた・情報が落ちた箇所の局所修正を足す。v15 以前のファイルは変えない。

規則（rules18。どれも個別に切れる）:
  quantity_bound18     … v12・v13 の項目の数量で、数値（value）・基準（追加か合計か＝mode）・条件（以上・以下・ちょうど・未確定＝bound）を分ける。
                          bound は構造化出力の欄（quantity_bound18。I′ v18 の quantity.bound）があればそれを使い、なければ根拠の範囲の文の語から読む（少なくとも・以上・最低＝min、まで・以下・最大＝max、ちょうど・ぴったり＝exact）。
                          ・下限を述べた数量（「少なくとも 1 基」）は、mode が unknown でも合計の下限の水準（level_goal min）にする（v15 は保留。旧 4 項目の規則 read_min_level と同じ読み）
                          ・上限を述べた数量（「2 台まで」）は上限の水準（max_level13）にする（v15 は下限にしていた）
                          ・ちょうどを述べた数量は下限と上限の両方
                          ・条件の語のない合計（「全部で 4 本に」）は、両方の読み（ちょうど・以上）に共通する下限だけを水準にし、厳密な一致は未確定（exact_unsettled）として残す
                          ・操作の依頼の合計は、ちょうどを述べた時だけ厳密な一致（v15 は単位が「台」なら常に厳密）。単位が「台」でちょうどを述べていない合計は「合計が n 以上」と同じ意味の増分の形で評価に渡す（ほかの単位は v15 と同じ形）
  critique_target18    … 対象（項目・場所）を持つ案への不満・保留（revise_request・hold）は、案への反応とは別に、対象の記録（critique_target18。記録だけ・重みと達成条件にしない）を残す（v15 までは対象が落ちる）
  concession_request18 … 今回だけの条件つきの譲歩（一方が減るのを認めて他方を求める）で、求める側の操作の依頼が別の根拠にない時、求める側の「今回の増加の依頼」（op_goal・向き）を構造化の欄から作る
  rule_fill18          … "all"（既定）か "none"。"none" は規則の経路（R2・R2F）のイベントを落とす（構造化出力の由来だけにする切り分け。rule_fill_off_utterances で発話を限れる）
取得元: 各イベントの provenance18 に、解釈の版・I′ の版・発話ごとの出力の由来・経路・v18 の規則を書く。
"""
import copy
import re
import unicodedata

from ..consensus_w10 import interpret10 as I10
from ..consensus_w12 import interpret12 as I12
from ..consensus_w13 import interpret13 as I13
from ..consensus_w15 import interpret15 as I15
from ..consensus_w15 import units15 as U15
from . import INTERPRET18_VERSION

R1, R2, R2F = I15.R1, I15.R2, I15.R2F
RULES18_DEFAULT = {"quantity_bound18": True, "critique_target18": True, "concession_request18": True, "rule_fill18": "all", "rule_fill_off_utterances": None, "provenance18": True}
RX_MIN18 = re.compile(r"少なくとも|最低(?:でも)?|以上|は(?:確保|必要)|は欲しい|はほしい")
RX_MAX18 = re.compile(r"以下|以内|まで(?:に|で|なら|にして)?|最大(?:でも)?|多くても|超えない")
RX_EXACT18 = re.compile(r"ちょうど|ぴったり|きっかり|だけ(?:に|で)(?:して|いい|よい)")
BOUNDS = ("min", "max", "exact")
REACTION_TYPES = ("revise_request", "hold", "conditional_acceptance")
OLD_ITEMS = ("lawn_area", "seats", "event_area", "rest_seats", "bench_count")


def _n(s):
    return unicodedata.normalize("NFKC", s or "")


def normalize18(output):
    """I′ v18 の出力の quantity.bound を、旧版の検査（quantity の鍵は value・unit・mode）に通る形へ移す。戻り値は写し（元は変えない）。bound は evidence の quantity_bound18 に置く。"""
    out = copy.deepcopy(output) if output is not None else {"evidence": []}
    for it in out.get("evidence") or []:
        if isinstance(it, dict) and isinstance(it.get("quantity"), dict) and "bound" in it["quantity"]:
            b = it["quantity"].pop("bound")
            it["quantity_bound18"] = b if b in BOUNDS else None
    return out


def bound_of(it):
    """数量の条件（min・max・exact・None＝述べていない）と、その根拠（structured＝構造化の欄、span＝範囲の文の語）。"""
    b = it.get("quantity_bound18")
    if b in BOUNDS:
        return b, "structured"
    sp = _n(it.get("span"))
    if RX_EXACT18.search(sp):
        return "exact", "span"
    if RX_MIN18.search(sp):
        return "min", "span"
    if RX_MAX18.search(sp):
        return "max", "span"
    return None, None


def _com(it, utterance, rule):
    return {"span": it.get("span"), "person": utterance["person"], "utterance_id": utterance["utterance_id"], "base_proposal_id": utterance.get("base_proposal_id"), "rule": rule,
            "extractor": INTERPRET18_VERSION, "acquired_by": R1, "iprime_type": it.get("type")}


def pre18(ev_items, utterance, X, spec, bv, r18):
    """数量つきの v12・v13 の項目（希望・操作の依頼、範囲 1 つ以下）を取り出してイベントにする。戻り値: (interpret15 に渡す残り, v18 のイベント, 記録)。"""
    rest, evs, log = [], [], []
    base = utterance.get("base_proposal_id")
    for it in ev_items:
        q = it.get("quantity") if isinstance(it, dict) else None
        item = I13.ALIASES.get(it.get("item"), it.get("item")) if isinstance(it, dict) else None
        t = it.get("type") if isinstance(it, dict) else None
        if not (r18["quantity_bound18"] and isinstance(q, dict) and item in I15.V1213 and t in ("wish", "op_request")) or it.get("persistence") == "conditional" or it.get("condition_text"):
            rest.append(it)
            continue
        sc, labs = I15._scope(X, it, item)
        if len(labs) > 1 or q.get("mode") == "per_scope_each" or (it.get("direction") or "+") != "+":
            rest.append(it)                                   # 複数の範囲・範囲ごとの数量・減らす数量は v15 の扱い（保留と数量の記録）のまま
            continue
        if I13.validate13(dict(it, item=item, quantity=None), utterance.get("text") or "", spec) or U15.check_quantity(item, q, it.get("span")):
            rest.append(it)                                   # 検査で落ちるものは v15 の経路で拒否の記録にする
            continue
        bound, basis = bound_of(it)
        mode = q["mode"]
        b = bv.value(X, base, item, sc) if bv is not None else None
        if mode == "delta" and b is None:
            rest.append(it)
            continue
        if mode == "unknown" and bound is None:
            rest.append(it)                                   # 追加か合計かも条件も決まらない → v15 の保留のまま
            continue
        unit = U15.UNIT_ALIASES.get(q["unit"], q["unit"])
        stated = {"value": q["value"], "unit": unit, "mode": mode, "bound": bound, "bound_basis": basis, "direction_stated": it.get("direction")}
        total = int(round(b)) + q["value"] if mode == "delta" else q["value"]
        reading = "下限を述べた数量" if bound == "min" else "上限を述べた数量" if bound == "max" else "ちょうどを述べた数量" if bound == "exact" else "条件の語のない数量（厳密な一致は未確定）"
        com = _com(it, utterance, "interpret18.quantity")
        valid = {"scope": "this_turn" if it.get("persistence") == "this_turn" else "persistent", "from_proposal": base}
        qinfo = {"value": total, "basis": "total" if mode in ("total", "unknown") else "delta_from_base", "base_value": b, "base_proposal_id": base, "bound": bound or "min", "bound_stated": bound, "bound_basis": basis,
                 "exact_unsettled": bound is None, "mode_unsettled": mode == "unknown", "reading": reading}
        if t == "op_request":
            if bound == "max":
                rest.append(it)                               # 上限つきの操作の依頼は表せない → v15 の扱い
                continue
            if bound == "exact" or unit != "台" or b is None:
                # 旧版の評価は、合計の操作の目標を単位「台」の時だけ厳密な一致にし、ほかの単位は「以上」にする。単位が「台」でなければ v15 と同じ合計の形のまま（意味は「以上」）
                quantity = {"value": total, "unit": unit, "mode": "total", "scope": sc, "stated": stated}
            else:                                             # 単位「台」で、ちょうどを述べていない合計: 「合計が n 以上」と同じ意味の増分の形にする（厳密な一致を確定しない）
                quantity = {"value": total - int(round(b)), "unit": unit, "mode": "delta", "scope": sc, "stated": stated, "total18": total}
            evs.append(dict(com, kind="op_goal", goal_type="quantity", target={"item": item, "scope": sc}, direction="+", valid={"scope": "this_turn", "from_proposal": base}, quantity=quantity, usable=True,
                            magnitude="stated", base_value=b, quantity18=qinfo))
        else:
            if bound != "max":
                evs.append(dict(com, kind="wish", target={"item": item, "scope": sc}, direction="+", change_marker=False, valid=valid,
                                evaluability={"category": 2 if sc else 1, "reason": f"v12・v13 の項目 {item}（数量つき）"}))
                evs.append(dict(com, kind="level_goal", target={"item": item, "scope": sc}, valid=valid, converter=INTERPRET18_VERSION, not_inferred=["importance（重要度）"],
                                level={"bound": "min", "value": total, "unit": unit, "source": "quantity", "stated": stated, "base_value": b}, level_origin14="quantity", quantity18=qinfo))
            if bound in ("max", "exact"):
                evs.append(dict(com, kind="max_level13", target={"item": item, "scope": sc}, valid=valid, level={"bound": "max", "value": total, "unit": unit, "source": "stated_upper_bound18（開発規則・未採用）", "stated": stated},
                                quantity18=qinfo))
        log.append({"rule": "quantity_bound18", "item": item, "span": it.get("span"), "type": t, "total": total, "stated": stated, "reading": reading})
    return rest, evs, log


def _concession_requests(ev_items, r18):
    """今回だけの条件つきの譲歩で、求める側の依頼が別の根拠にない時の、派生の操作の依頼（構造化の欄から。全文は読まない）。"""
    if not r18["concession_request18"]:
        return []
    have = {(I13.ALIASES.get(it.get("item"), it.get("item"))) for it in ev_items if isinstance(it, dict) and it.get("type") in ("op_request", "wish") and it.get("direction") in ("+", None)}
    out = []
    for it in ev_items:
        if not (isinstance(it, dict) and it.get("type") == "conditional_concession" and it.get("persistence") == "this_turn"):
            continue
        c = it.get("comparison") or {}
        pref, dec = c.get("preferred"), (it.get("concession") or {}).get("decrease_of")
        if not pref or pref in have or dec is None or dec == pref:
            continue                                          # 減ってよい側を述べていない形（「Ａを削ってまでＢを増やさなくていい」）は求める表明ではない
        out.append({"type": "op_request", "span": it.get("span"), "item": pref, "object_text": None, "object_id_text": None, "scope": {"type": "none", "labels": [], "logic": None, "text": None}, "direction": "+", "quantity": None,
                    "persistence": "this_turn", "comparison": None, "restore": None, "concession": None, "proposal_ref": None, "condition_text": None, "change_marker": False, "understanding": "full", "unresolved": [], "topic": None,
                    "derived18": "concession_request"})
    return out


def interpret18(output, utterance, X, vocab, order=(), source_label=None, rules=None, scene_spec=None, rules13=None, base_values=None, rules14=None, rules15=None, rules18=None,
                iprime_version=None, output_origin="unknown"):
    r18 = dict(RULES18_DEFAULT, **(rules18 or {}))
    out = normalize18(output)
    ev_items = out.get("evidence") or []
    rest, ev18, log_q = pre18(ev_items, utterance, X, scene_spec, base_values, r18)
    derived = _concession_requests(ev_items, r18)
    r = I15.interpret15(dict(out, evidence=[{k: v for k, v in it.items() if k not in ("quantity_bound18", "derived18")} if isinstance(it, dict) else it for it in rest + derived]), utterance, X, vocab, order,
                        source_label=source_label, rules=rules, scene_spec=scene_spec, rules13=rules13, base_values=base_values, rules14=rules14, rules15=rules15, iprime_version=iprime_version, output_origin=output_origin)
    evs = [copy.deepcopy(e) for e in r["events"]]
    log = {"quantity": log_q, "dedup_handled": [], "critique_target": [], "concession_request": [], "rule_events_dropped": []}
    # ① v18 で取り出した数量の根拠と重なる、規則の経路の読みを落とす（interpret15 の ① と同じ考え）
    handled = [(e.get("span"), (e.get("target") or {}).get("item")) for e in ev18 if e.get("span")]
    keep = []
    for e in evs:
        it_ = I15._item(e)
        if e.get("acquired_by") in (R2, R2F) and e.get("kind") in I15.DEDUP_KINDS + ("held13", "max_level13") and any(I15._overlap(e.get("span"), s) and (it_ == i or (it_ is None and e.get("kind") == "held13")) for s, i in handled):
            log["dedup_handled"].append({"kind": e.get("kind"), "item": it_, "span": e.get("span"), "rule": e.get("rule")})
            continue
        keep.append(e)
    evs = keep
    # ② 派生の操作の依頼の印
    dspans = {(_n(d["span"]), d["item"]) for d in derived}
    for e in evs:
        if e.get("kind") == "op_goal" and I10.route_of(e) == R1 and (_n(e.get("span")), I15._item(e)) in dspans:
            e["derived18"] = "concession_request"
            e["note18"] = "今回だけの条件つきの譲歩の『求める側』から作った今回の増加の依頼（構造化の欄 comparison.preferred・concession.decrease_of・persistence から。全文の規則ではない。開発規則・未採用）"
            log["concession_request"].append({"item": I15._item(e), "span": e.get("span")})
    # ③ 対象を持つ案への不満・保留の、対象の記録
    if r18["critique_target18"]:
        for it in ev_items:
            if isinstance(it, dict) and it.get("type") in REACTION_TYPES and it.get("item"):
                item = I13.ALIASES.get(it["item"], it["item"])
                labs = ((it.get("scope") or {}).get("labels") or [])
                ev18.append(dict(_com(it, utterance, "interpret18.critique_target"), kind="critique_target18", target={"item": item, "scope_labels": labs, "scope_text": (it.get("scope") or {}).get("text")},
                                 direction_stated=it.get("direction"), reaction_type=it.get("type"), proposal_ref=it.get("proposal_ref"), valid={"scope": "this_proposal", "from_proposal": utterance.get("base_proposal_id")}, usable=False,
                                 unresolved18=["向き（増やす・減らす）" if it.get("direction") is None else None, "有効期間（この案だけか・継続か）"],
                                 note18="対象（項目・場所）を述べた案への不満・保留。案への反応（plan_reaction）とは別に対象を残す。希望・重み・達成条件にしない（確認が要る記録）"))
                log["critique_target"].append({"item": item, "scope_labels": labs, "type": it.get("type"), "span": it.get("span")})
    evs = ev18 + evs
    # ④ 規則の経路を落とす切り分け
    off = r18["rule_fill18"] == "none" and (r18["rule_fill_off_utterances"] is None or utterance.get("utterance_id") in r18["rule_fill_off_utterances"])
    if off:
        keep = []
        for e in evs:
            if I10.route_of(e) != R1:
                log["rule_events_dropped"].append({"kind": e.get("kind"), "item": I15._item(e), "route": I10.route_of(e), "span": e.get("span")})
                continue
            keep.append(e)
        evs = keep
    if r18["provenance18"]:
        for e in evs:
            rt = I10.route_of(e)
            e["provenance18"] = {"interpret": INTERPRET18_VERSION, "iprime": iprime_version, "output_origin": output_origin if rt == R1 else None, "route": I15.ROUTE_SOURCE.get(rt, rt),
                                 "text_origin": "public_utterance", "derived18": e.get("derived18"), "v18_rule": e.get("rule") if str(e.get("rule", "")).startswith("interpret18") else None}
    added = dict(r["added"], v18=log)
    return dict(r, events=evs, added=added, version=INTERPRET18_VERSION, rules18={k: (sorted(v) if isinstance(v, (set, frozenset)) else v) for k, v in r18.items()}, iprime_version=iprime_version, output_origin=output_origin)
