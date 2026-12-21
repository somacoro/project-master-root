"""解釈の後処理（pw-interpret-v19、開発版・未採用）。interpret18 の前に、数量の表明の局所修正を足す。v18 以前のファイルは変えない。

v18 の再照合で分かった、数量の誤った適用・情報の欠落（analysis/spatial_step2_pw_v19_sem.py の対照で確認）:
  ① 今回の操作の依頼の上限（「今回は木を 4 本までに」）が、合計の操作目標（非『台』は『以上』、『台』は厳密）になり、上限が下限・厳密一致として適用される
  ② 今回の操作の依頼の厳密一致（「ちょうど 4 本」）が、単位が『台』以外では『以上』だけで評価される
  ③ 範囲ごとの数量（「東側にも西側にも 1 本ずつ」）が v12・v13 の項目で最初の範囲だけになり、もう一方が落ちる（希望は最初の範囲の合計の下限、依頼は最初の範囲の合計）
  ④ 旧 4 項目（席・ベンチの台数）の上限・厳密一致・維持・台数の下限が、向き未確定の希望・対象のない未対応・厳密一致の依頼になる
  ⑤ 減らす向きで出力された上限（direction "-" と「まで」）が保留になり上限が残らない

規則（rules19。どれも個別に切れる。意味を表せない時は適用せず、原発話・対象・数量・理由を持つ記録にする）:
  op_bound19      … 今回の操作の依頼（範囲 1 つ以下）: 上限は適用しない（未対応の記録）。厳密一致で単位が『台』以外は、既存の評価の厳密一致の形（向き maintain・合計。select5 の |値−n|≤eps）で渡す。
                     旧 4 項目のベンチの台数の「少なくとも n 台」は、基準案の値が分かれば増分の形（合計が n 以上と同じ意味）にし、既に満たしていれば適用しない記録にする
  per_scope19     … 範囲ごとの数量（複数の範囲・each）: 希望は水準にせず保留（各範囲の数量を記録に残す。追加か合計かが決まらない）。今回の操作の依頼（増やす向き・上限や厳密一致の語なし）は、
                     既存の評価の範囲ごとの形（各範囲で基準案から +k。select3 の per_scope_each）で渡す。旧版のベンチの台数の依頼は旧経路のまま（同じ形）で、読みの根拠を注記する
  old_item_bound19 … 旧 4 項目の数量つきの希望で、上限・厳密一致、およびベンチの台数の希望（下限・維持を含む）は適用しない（未対応の記録。対象を残す）
  max_any_direction19 … 上限の語がある合計の希望は、構造化の向きが "-" でも上限の水準にする（interpret18 の上限の経路に渡す）
記録: 適用しないものは kind="held13"（RecordStore13 が記録だけにする種類）で残し、status19 で分ける:
  held        … 保留（意味が決まらない。確認が要る）: reason="meaning_unresolved"
  unsupported … 未対応（意味は読めるが、今の評価の形で表せない）: reason="unsupported_form19"
  no_op       … 適用不要（既に満たしている下限の依頼）: reason="already_satisfied19"
取得元: 各イベントの provenance19 に、v19 の規則名を書く（interpret18 の provenance18 は残す）。
"""
import copy

from ..consensus_w13 import interpret13 as I13
from ..consensus_w15 import interpret15 as I15
from ..consensus_w15 import units15 as U15
from ..consensus_w18 import interpret18 as I18
from . import INTERPRET19_VERSION

R1 = I15.R1
RULES19_DEFAULT = {"op_bound19": True, "per_scope19": True, "old_item_bound19": True, "max_any_direction19": True}
OLD_QTY_ITEMS = ("seats", "bench_count", "rest_seats")
STATUS = {"meaning_unresolved": "held", "unsupported_form19": "unsupported", "already_satisfied19": "no_op"}


def _com(it, utterance, rule):
    return {"span": it.get("span"), "person": utterance["person"], "utterance_id": utterance["utterance_id"], "base_proposal_id": utterance.get("base_proposal_id"), "rule": rule,
            "extractor": INTERPRET19_VERSION, "acquired_by": R1, "iprime_type": it.get("type")}


def _held(it, utterance, item, labs, reason, detail, stated, rule, **extra):
    return dict(_com(it, utterance, rule), kind="held13", reason=reason, status19=STATUS[reason], detail=detail, target={"item": item, "scope_labels": list(labs)}, usable=False, quantity_stated=stated,
                utterance_text19=utterance.get("text"), **extra)


def pre19(ev_items, utterance, X, spec, bv, r19):
    """数量つきの希望・操作の依頼のうち、v18 までの経路で誤って適用される形を先に取り出す。戻り値: (interpret18 に渡す残り, v19 のイベント, 記録)。"""
    rest, evs, log = [], [], []
    base = utterance.get("base_proposal_id")
    for it in ev_items:
        q = it.get("quantity") if isinstance(it, dict) else None
        t = it.get("type") if isinstance(it, dict) else None
        item = I13.ALIASES.get(it.get("item"), it.get("item")) if isinstance(it, dict) else None
        if not isinstance(it, dict) or t not in ("wish", "op_request") or it.get("persistence") == "conditional" or it.get("condition_text") or item is None:
            rest.append(it)
            continue
        new, old = item in I15.V1213, item in OLD_QTY_ITEMS
        d = it.get("direction")
        sco = it.get("scope") or {}
        labs = list(sco.get("labels") or [])
        # --- 数量のない維持（旧版のベンチの台数は対象のない未対応になる）
        if not isinstance(q, dict):
            if r19["old_item_bound19"] and item == "bench_count" and t == "wish" and d == "maintain":
                evs.append(_held(it, utterance, item, labs, "unsupported_form19", "ベンチの台数を今のまま保つ希望（旧 4 項目の経路に、台数の維持・水準の形がない）", None, "interpret19.old_item"))
                log.append({"rule": "old_item_bound19", "item": item, "span": it.get("span"), "form": "maintain_count", "status": "unsupported"})
                continue
            rest.append(it)
            continue
        if not (new or old):
            rest.append(it)
            continue
        if (new and (I13.validate13(dict(it, item=item, quantity=None), utterance.get("text") or "", spec) or U15.check_quantity(item, q, it.get("span")))):
            rest.append(it)                                   # 検査で落ちるものは旧経路で拒否の記録にする
            continue
        bound, basis = I18.bound_of(it)
        unit = U15.UNIT_ALIASES.get(q.get("unit"), q.get("unit"))
        mode = q.get("mode")
        stated = {"value": q.get("value"), "unit": unit, "mode": mode, "bound": bound, "bound_basis": basis, "direction_stated": d, "type": t, "persistence": it.get("persistence")}
        multi = len(labs) > 1 or mode == "per_scope_each"
        # --- 範囲ごとの数量
        if multi:
            if not r19["per_scope19"] or len(labs) < 2:
                rest.append(it)
                continue
            per = {lab: q.get("value") for lab in labs}
            if t == "op_request" and d in ("+", None) and bound in (None, "min") and sco.get("logic") in ("each", None) and mode == "per_scope_each":
                if item == "bench_count":
                    rest.append(it)                           # 旧経路が同じ形（各範囲で基準案から +k）にする。後で注記だけ足す
                    log.append({"rule": "per_scope19", "item": item, "span": it.get("span"), "form": "op_per_scope_each", "via": "old_path", "per_scope": per})
                    continue
                if new:
                    evs.append(dict(_com(it, utterance, "interpret19.per_scope"), kind="op_goal", goal_type="quantity", target={"item": item, "scope": None}, direction="+", valid={"scope": "this_turn", "from_proposal": base},
                                    quantity={"item": item, "unit": unit, "value": q.get("value"), "mode": "per_scope_each", "scope": None, "direction": "+", "per_scope": per, "delta_or_total": "delta", "usable": True, "stated": stated},
                                    usable=True, magnitude="stated",
                                    quantity19={"form": "per_scope_each", "per_scope": per, "reading": "各範囲で基準案から +k（今回の操作の依頼）", "reading_basis": "構造化の向き + と種類 op_request（規則の読み。合計の読みは採らない）",
                                                "alt_reading_not_applied": "各範囲の合計が k 以上（既にあれば満たす）"}))
                    log.append({"rule": "per_scope19", "item": item, "span": it.get("span"), "form": "op_per_scope_each", "via": "interpret19", "per_scope": per})
                    continue
            evs.append(_held(it, utterance, item, labs, "meaning_unresolved", "範囲ごとの数量。各範囲で追加か合計か・条件（以上・以下・ちょうど）が決まらない、または今の評価の形で表せない（希望・水準・依頼にしない。確認が要る）",
                             stated, "interpret19.per_scope", per_scope19=per, scope_logic19=sco.get("logic")))
            log.append({"rule": "per_scope19", "item": item, "span": it.get("span"), "form": f"{t}_per_scope", "status": "held", "per_scope": per})
            continue
        sc = I15._scope(X, it, item)[0] if new else None
        b = bv.value(X, base, item, sc) if (bv is not None and new) else None
        # --- 今回の操作の依頼
        if t == "op_request" and r19["op_bound19"]:
            if bound == "max":
                evs.append(_held(it, utterance, item, labs, "unsupported_form19", "今回の操作の依頼の上限（n まで）。今回だけの上限の達成条件の形がない（下限・厳密一致として適用しない）", stated, "interpret19.op_bound"))
                log.append({"rule": "op_bound19", "item": item, "span": it.get("span"), "form": "op_max", "status": "unsupported"})
                continue
            if bound == "exact" and unit != "台" and mode in ("total", "unknown") and d in ("+", None, "maintain"):
                tgt = {"item": item, "scope": sc} if new else {"item": item, "scope": None}
                evs.append(dict(_com(it, utterance, "interpret19.op_bound"), kind="op_goal", goal_type="quantity", target=tgt, direction="maintain", valid={"scope": "this_turn", "from_proposal": base},
                                quantity={"item": item, "value": q["value"], "unit": unit, "mode": "total", "scope": tgt["scope"], "direction": "maintain", "usable": True, "stated": stated}, usable=True, magnitude="stated", base_value=b,
                                quantity19={"form": "exact_total", "bound": "exact", "reading": "今回の案で合計がちょうど n（既存の評価の厳密一致の形: 向き maintain・合計）", "reading_basis": f"条件の語（{basis}）"}))
                log.append({"rule": "op_bound19", "item": item, "span": it.get("span"), "form": "op_exact_non_dai", "status": "applied_exact"})
                continue
            if item == "bench_count" and bound == "min" and mode in ("total", "unknown") and d in ("+", None):
                vb = _old_value(X, base, item)
                if vb is None:
                    evs.append(_held(it, utterance, item, labs, "unsupported_form19", "ベンチの台数の下限つきの今回の依頼。基準案の台数が分からず増分の形にできない（厳密一致として適用しない）", stated, "interpret19.op_bound"))
                    log.append({"rule": "op_bound19", "item": item, "span": it.get("span"), "form": "op_min_bench", "status": "unsupported"})
                elif q["value"] - int(round(vb)) >= 1:
                    dv = q["value"] - int(round(vb))             # 旧経路の検査は数量が範囲の文にあることを求めるので、書き換えた根拠を旧経路へ渡さず、同じ形のイベントを直接作る
                    evs.append(dict(_com(it, utterance, "interpret19.op_bound"), kind="op_goal", goal_type="quantity", target={"item": item, "scope": None}, direction="+", valid={"scope": "this_turn", "from_proposal": base},
                                    quantity={"item": item, "unit": unit, "value": dv, "mode": "delta", "scope": None, "direction": "+", "usable": True, "stated": stated, "total19": q["value"]}, usable=True, magnitude="stated", base_value=vb,
                                    quantity19={"form": "min_total_as_delta", "bound": "min", "total": q["value"], "base_value": vb, "reading": "合計が n 以上（基準案からの増分 n−基準値 以上の形。厳密一致にしない）", "reading_basis": f"条件の語（{basis}）"}))
                    log.append({"rule": "op_bound19", "item": item, "span": it.get("span"), "form": "op_min_bench", "status": "applied_as_delta", "delta": dv, "base_value": vb})
                else:
                    evs.append(_held(it, utterance, item, labs, "already_satisfied19", "ベンチの台数の下限つきの今回の依頼。基準案が既に満たしている（操作の目標にしない）", stated, "interpret19.op_bound", base_value=vb))
                    log.append({"rule": "op_bound19", "item": item, "span": it.get("span"), "form": "op_min_bench", "status": "no_op", "base_value": vb})
                continue
            if old and bound == "exact" and unit != "台":
                evs.append(_held(it, utterance, item, labs, "unsupported_form19", "旧 4 項目の厳密一致の今回の依頼（席数）。確認していない形なので適用しない", stated, "interpret19.op_bound"))
                log.append({"rule": "op_bound19", "item": item, "span": it.get("span"), "form": "op_exact_old", "status": "unsupported"})
                continue
            rest.append(it)
            continue
        # --- 継続の希望
        if t == "wish":
            if old and r19["old_item_bound19"]:
                if item == "bench_count":
                    evs.append(_held(it, utterance, item, labs, "unsupported_form19", "ベンチの台数の数量つきの希望（下限・上限・ちょうど・維持）。旧 4 項目の経路に台数の水準の形がない（席数の希望に読み替えない）", stated, "interpret19.old_item"))
                    log.append({"rule": "old_item_bound19", "item": item, "span": it.get("span"), "form": f"wish_{bound or 'plain'}_bench", "status": "unsupported"})
                    continue
                if bound in ("max", "exact"):
                    evs.append(_held(it, utterance, item, labs, "unsupported_form19", "旧 4 項目の上限・厳密一致の希望。上限の水準の形がない（増やす希望・下限として適用しない）", stated, "interpret19.old_item"))
                    log.append({"rule": "old_item_bound19", "item": item, "span": it.get("span"), "form": f"wish_{bound}_old", "status": "unsupported"})
                    continue
            if new and r19["max_any_direction19"] and bound == "max" and d == "-" and mode in ("total", "unknown") and len(labs) <= 1:
                it2 = copy.deepcopy(it)
                it2["direction"] = None
                it2["rewritten19"] = {"from": stated, "form": "上限の語があるので、向き - を上限の水準として読む"}
                rest.append(it2)
                log.append({"rule": "max_any_direction19", "item": item, "span": it.get("span"), "status": "routed_to_max_level"})
                continue
        rest.append(it)
    return rest, evs, log


def _old_value(X, base, item):
    """旧 4 項目の基準案の値（評価文脈 X の value_fn があれば使う）。"""
    try:
        return X._val(base, item, None) if getattr(X, "value_fn", None) else None
    except Exception:
        return None


def interpret19(output, utterance, X, vocab, order=(), source_label=None, rules=None, scene_spec=None, rules13=None, base_values=None, rules14=None, rules15=None, rules18=None, rules19=None,
                iprime_version=None, output_origin="unknown"):
    r19 = dict(RULES19_DEFAULT, **(rules19 or {}))
    out = I18.normalize18(output)
    ev_items = out.get("evidence") or []
    # normalize18 は quantity.bound を quantity_bound18 に移す。interpret18 は自分でも normalize するので、残りは quantity.bound に戻して渡す
    rest, ev19, log = pre19(ev_items, utterance, X, scene_spec, base_values, r19)
    rewritten = {}
    rest2 = []
    for it in rest:
        if isinstance(it, dict):
            it = dict(it)
            rw = it.pop("rewritten19", None)
            if rw:
                rewritten[(it.get("span"), I13.ALIASES.get(it.get("item"), it.get("item")))] = rw
            b = it.pop("quantity_bound18", None)
            if b is not None and isinstance(it.get("quantity"), dict):
                it["quantity"] = dict(it["quantity"], bound=b)
        rest2.append(it)
    r = I18.interpret18(dict(out, evidence=rest2), utterance, X, vocab, order, source_label=source_label, rules=rules, scene_spec=scene_spec, rules13=rules13, base_values=base_values, rules14=rules14, rules15=rules15,
                        rules18=rules18, iprime_version=iprime_version, output_origin=output_origin)
    evs = [copy.deepcopy(e) for e in r["events"]]
    # v19 で取り出した根拠と重なる、規則の経路（全文の読み）のイベントを落とす（interpret15・18 の ① と同じ考え）
    handled = [(e.get("span"), (e.get("target") or {}).get("item")) for e in ev19 if e.get("span")]
    keep, dropped = [], []
    for e in evs:
        it_ = I15._item(e)
        if e.get("acquired_by") in (I15.R2, I15.R2F) and e.get("kind") in I15.DEDUP_KINDS + ("held13", "max_level13", "unsupported") and any(
                I15._overlap(e.get("span"), s) and (it_ == i or it_ is None or (I13.ALIASES.get(it_, it_) in ("seats", "bench_count") and i in ("seats", "bench_count"))) for s, i in handled):
            dropped.append({"kind": e.get("kind"), "item": it_, "span": e.get("span"), "rule": e.get("rule")})
            continue
        keep.append(e)
    evs = keep
    # 注記: 書き換えた依頼・旧経路の範囲ごとの依頼・対象のない未対応
    by_span = {}
    for it in ev_items:
        if isinstance(it, dict) and it.get("span"):
            by_span.setdefault(it["span"], []).append(it)
    for e in evs:
        key = (e.get("span"), I15._item(e))
        if key in rewritten and e.get("kind") in ("op_goal", "max_level13"):
            e["quantity19"] = dict(rewritten[key], rule="interpret19.rewrite")
        qq = e.get("quantity") if isinstance(e.get("quantity"), dict) else {}
        if e.get("kind") == "op_goal" and qq.get("mode") == "per_scope_each" and "quantity19" not in e:
            e["quantity19"] = {"form": "per_scope_each", "per_scope": qq.get("per_scope"), "reading": "各範囲で基準案から +k（今回の操作の依頼）",
                               "reading_basis": "構造化の向き + と種類 op_request（旧経路の規則の読み delta_or_total=delta。合計の読みは採らない）", "alt_reading_not_applied": "各範囲の合計が k 以上（既にあれば満たす）"}
        if e.get("kind") == "unsupported" and not (e.get("target") or {}).get("item"):
            src = [x for x in by_span.get(e.get("span"), []) if x.get("item")]
            if src:
                x = src[0]
                e["stated19"] = {"item": I13.ALIASES.get(x["item"], x["item"]), "type": x.get("type"), "direction": x.get("direction"), "quantity": x.get("quantity"), "scope_labels": (x.get("scope") or {}).get("labels"),
                                 "note": "旧経路の未対応の記録は対象を持たない。構造化の欄から対象を補って残す（適用はしない）"}
    evs = ev19 + evs
    for e in evs:
        if str(e.get("rule", "")).startswith("interpret19") or "quantity19" in e or "stated19" in e:
            e["provenance19"] = {"interpret": INTERPRET19_VERSION, "iprime": iprime_version, "output_origin": output_origin, "route": I15.ROUTE_SOURCE.get(R1, R1), "text_origin": "public_utterance",
                                 "v19_rule": e.get("rule") if str(e.get("rule", "")).startswith("interpret19") else (e.get("quantity19") or {}).get("rule") or "interpret19.annotate"}
    added = dict(r["added"], v19={"quantity": log, "rule_events_dropped": dropped})
    return dict(r, events=evs, added=added, version=INTERPRET19_VERSION, interpret18_version=r.get("version"), rules19=dict(r19), iprime_version=iprime_version, output_origin=output_origin)
