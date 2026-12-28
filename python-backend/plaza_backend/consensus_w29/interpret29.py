"""I′ の応答の受け側（pw-interpret-v29）。新しい根拠の種類と ㎡ の数量をここで扱い、残りを interpret28 に渡す（interpret28 以前は変えない）。

  retain_part … 一部を残したいという表明。維持・減少の希望・許容・比較にしない。数量（『200㎡以上残したい』）があれば、その量を保存する
  affirmation … 案の一部をよいと述べただけの表明。記録だけ（維持・希望・受容にしない）
  ㎡ の数量   … lawn_area・surf_paved・event_area。引用文に数字と単位の組がある時だけ。合計・増分・減少分・上限を分ける。0㎡（なくす）は上限 0
  複数の場所  … 結び方の欄が空で、どちらか・均等の語がなければ、場所ごとに分ける（落とさない）
"""
import copy
import re

from ..consensus_w import scene_w as SW
from ..consensus_w2 import extract2 as X2
from ..consensus_w5 import iprime3 as I3
from ..consensus_w9 import surface9 as SF9
from ..consensus_w13 import interpret13 as I13
from ..consensus_w15 import units15 as U15
from ..consensus_w18 import interpret18 as I18
from ..consensus_w28 import interpret28 as I28
from ..consensus_w28 import origin28 as OR
from . import INTERPRET29_VERSION

AREA_ITEMS = ("lawn_area", "surf_paved", "event_area")
NEW_TYPES = ("retain_part", "affirmation")
RX_M2 = re.compile(r"(?<![0-9A-Za-z#＃.])(\d+)(?:㎡|m2|m²|平米|平方メートル)", re.I)
RX_EITHER = re.compile(r"どちらか|いずれか|どっちか|もしくは|または|均等|同じくらい")
RX_ZERO = re.compile(r"ゼロ|なくし|無くし|全部(?:やめ|取|撤)|すべて(?:やめ|取|撤)|(?<!\d)0(?:㎡|m2|m²|平米|台|席|本)")


def m2_pairs(span):
    return {int(m.group(1)) for m in RX_M2.finditer(OR.n(I3._ascii_digits(span or "")).replace("m²", "m2"))}


def check_m2(it):
    q = it.get("quantity")
    if q is None:
        return []
    if not isinstance(q, dict) or not isinstance(q.get("value"), int) or isinstance(q.get("value"), bool) or q["value"] < 0:
        return ["E6: 面積の数量は 0 以上の整数"]
    if q.get("unit") not in ("㎡", "m2", "m²"):
        return [f"E6: 単位 {q.get('unit')!r} は面積の項目の単位（㎡）でない"]
    if q.get("mode") not in ("delta", "total", "unknown"):
        return [f"E6: 面積の mode {q.get('mode')!r}"]
    if q["value"] == 0:
        return [] if RX_ZERO.search(OR.n(it.get("span"))) else ["E8: 0 とする根拠（ゼロ・なくす等）が引用文にない"]
    return [] if q["value"] in m2_pairs(it.get("span")) else [f"E8: 数量 {q['value']}㎡ の組が引用文にない"]


def _com(it, u, rule, raw):
    return {"span": it.get("span"), "person": u["person"], "utterance_id": u["utterance_id"], "base_proposal_id": u.get("base_proposal_id"), "rule": f"interpret29.{rule}", "extractor": INTERPRET29_VERSION, "acquired_by": I13.R1,
            "iprime_type": it.get("type"), "evidence_ref26": [raw + 1], "converter": INTERPRET29_VERSION}


def _scopes(X, it, geo):
    from ..consensus_w26 import places26 as P26
    item, sc = I28._item(it), it.get("scope") or {}
    labs = list(sc.get("labels") or [])
    if sc.get("type") in ("relation", "undefined_place"):
        pl = P26.places_of(sc.get("text")) if item in I13.SURF_ITEMS or item == "surf_paved" else None
        if pl is None:
            return [{"kind": "unresolved", "label": sc.get("text"), "reason": "label_not_defined"}]
        labs = [p["label"] for p in pl]
    return [toilet(geo) if item == "surf_paved" and lb == "トイレ" and P26.TOILET in geo else X2.resolve_scope(geo, X.regions, lb, item) for lb in labs] or [None]


def toilet(geo):
    from ..consensus_w26 import places26 as P26
    return {"kind": "geographic", "label": P26.TOILET, "basis": geo[P26.TOILET]["basis"]}


def _value(X, base, item, sc, bv, geo=None):
    """基準案の量。I′ の受け側と同じ評価器で測る。測れなければ None。"""
    try:
        if item in I13.SURF_ITEMS and bv is not None and bv.states.get(base) is not None:             # 地表の面積は、採点と同じ地表の計算で、足した範囲（トイレ周辺）も含めて数える
            a = SF9.SurfaceModel(X.scene, scopes=geo).area(SW.State.from_json(bv.states[base]), SF9.SURFACE_ITEMS[item], None if sc is None or sc.get("kind") in (None, "site") else sc["label"])
            return None if a is None else float(a["usable"])
        v = bv.value(X, base, item, sc) if bv is not None and item in I13.ITEMS13_INTERP else X._val(base, item, sc)
        return None if v is None else float(v)
    except Exception:  # noqa: BLE001  測れない時は None を残す（0 で代用しない）
        return None


def new_events(it, u, X, raw, geo, bv):
    """retain_part・affirmation・㎡ の数量のイベント。戻り値: (イベント, 扱い, 誤り)。"""
    item, t, base = I28._item(it), it.get("type"), u.get("base_proposal_id") or "P000"
    errs = ([] if it.get("span") and I3._norm(it["span"]) in I3._norm(u.get("text") or "") else ["E2: 引用文が発話の中にない"]) + ([] if item in I13.ITEMS13_INTERP or item in I28.OLD4 + ("bench_count", "surf_paved") else [f"E3: item {item!r} は定義にない"])
    if item in AREA_ITEMS:
        errs += check_m2(it)
    elif t == "retain_part" and it.get("quantity") is not None:
        errs += U15.check_quantity(item, it["quantity"], it.get("span"))
    if errs:
        return [], "rejected29", errs
    q, d, out = it.get("quantity"), it.get("direction"), []
    for sc in _scopes(X, it, geo):
        com = dict(_com(it, u, t if t in NEW_TYPES else "area_quantity", raw), target={"item": item, "scope": sc})
        v = None if sc and sc.get("kind") == "unresolved" else _value(X, base, item, sc, bv, geo)
        if t == "affirmation":
            out.append(dict(com, kind="affirm29", valid={"scope": "this_proposal", "from_proposal": base}, not_inferred=["maintain", "wish", "acceptance"]))
            continue
        if t == "retain_part" and q is None:
            out.append(dict(com, kind="retain_part29", base_value=v, valid={"scope": "until_changed", "from_proposal": base}, not_inferred=["maintain_all", "decrease_wish", "comparison", "sufficient_level"]))
            continue
        unit = "m2" if item in AREA_ITEMS else q["unit"]
        if t == "retain_part" or (d == "maintain" and q["mode"] == "total"):
            out.append(dict(com, kind="retain_part29", base_value=v, quantity29={"value": q["value"], "unit": unit}, valid={"scope": "until_changed", "from_proposal": base}, not_inferred=["comparison"]))
            continue
        if t == "op_request" or (d == "-" and q["mode"] == "delta"):                   # 減らす量だけの表明は、操作の差分だけを記録し、恒久の好みにしない
            out.append(dict(com, kind="op_goal", goal_type="quantity", direction=d or "+", quantity={"value": q["value"], "unit": unit, "mode": q["mode"], "scope": sc}, usable=q["mode"] != "unknown" and v is not None, magnitude="stated", base_value=v,
                            valid={"scope": "this_turn", "from_proposal": base}))
            continue
        bound, basis = I18.bound_of(it)
        if q["mode"] == "unknown" and bound is None or (q["mode"] == "delta" and v is None):
            out.append(dict(com, kind="held13", reason="meaning_unresolved", detail="面積の数量が合計か増分か決まらない", target={"item": item, "scope_labels": I28._labels(it)}, usable=False))
            continue
        tot = q["value"] + (v if q["mode"] == "delta" else 0)
        lv = {"value": tot, "unit": unit, "stated": {"value": q["value"], "unit": unit, "mode": q["mode"], "bound": bound, "bound_basis": basis}, "base_value": v}
        if d == "-" or bound == "max" or q["value"] == 0:
            out.append(dict(com, kind="max_level13", level=dict(lv, bound="max", source="stated_upper_bound28"), valid={"scope": "persistent", "from_proposal": base}))
        else:
            out.append(dict(com, kind="level_goal", level=dict(lv, bound="min", source="quantity"), level_origin14="quantity", exact_unsettled=bound is None, valid={"scope": "persistent", "from_proposal": base},
                            origin28={"version": OR.ORIGIN28_VERSION, "cls": OR.QUANTITY, "ranking": True, "why": "㎡ の数量が引用文と構造化根拠の両方にある"}))
            if bound == "exact":
                out.append(dict(com, kind="max_level13", level=dict(lv, bound="max", source="stated_upper_bound28"), valid={"scope": "persistent", "from_proposal": base}))
    return out, {"retain_part": "retain_part29", "affirmation": "affirm29"}.get(t, "area_quantity29"), []


def fill_logic(it):
    """複数の場所の結び方が空の時、どちらか・均等の語がなければ each（場所を落とさない）。"""
    sc = it.get("scope") or {}
    if sc.get("type") == "multi" and sc.get("logic") in (None, "") and len(sc.get("labels") or []) > 1 and not RX_EITHER.search(it.get("span") or ""):
        return dict(copy.deepcopy(it), scope=dict(sc, logic="each")), True
    return it, False


def split_places(it):
    """舗装の場所の『トイレ』は、建物そのものでなく『トイレ周り』と読む（公開の場所の表は places26）。両方・それぞれの複数の場所は、場所ごとの根拠に分ける。"""
    sc = it.get("scope") or {}
    labs = sc.get("labels") or []
    if I28._item(it) != "surf_paved" or "トイレ" not in labs or (len(labs) > 1 and sc.get("logic") != "each"):
        return [it]
    near = dict(copy.deepcopy(it), scope={"type": "relation", "labels": [], "logic": None, "text": "トイレ周り"})
    return [dict(copy.deepcopy(it), scope={"type": "label", "labels": [lb], "logic": None, "text": None}) if lb != "トイレ" else near for lb in labs]


def place_op(it, u, X, raw, geo, bv):
    """場所の語が『トイレ周り』などの、数量のない舗装の今回限りの依頼（旧経路は範囲を見つけられず保留にしていた）。範囲が決まり、基準案の値を測れる時だけ。"""
    sc = it.get("scope") or {}
    if it.get("type") != "op_request" or I28._item(it) != "surf_paved" or sc.get("type") not in ("relation", "undefined_place") or it.get("quantity") is not None or it.get("direction") not in ("+", "-"):
        return None
    if not it.get("span") or I3._norm(it["span"]) not in I3._norm(u.get("text") or ""):
        return None
    out, base = [], u.get("base_proposal_id") or "P000"
    for s in _scopes(X, it, geo):
        v = None if s is None or s.get("kind") == "unresolved" else _value(X, base, "surf_paved", s, bv, geo)
        if v is None:
            return None
        out.append(dict(_com(it, u, "place_op", raw), kind="op_goal", goal_type="direction", target={"item": "surf_paved", "scope": s}, direction=it["direction"], usable=True, magnitude="unresolved", base_value=v, valid={"scope": "this_turn", "from_proposal": base}))
    return out


def interpret29(output, utterance, X, vocab, order=(), **kw):
    evidence = (output or {}).get("evidence") if isinstance(output, dict) else None
    if not isinstance(evidence, list) or any(not isinstance(e, dict) for e in evidence):
        return I28.interpret28(output, utterance, X, vocab, order, **kw)
    from ..consensus_w26 import interpret26 as I26
    geo = I26.scopes26(X.geo, X.scene, kw.get("rules26")) if (kw.get("rules26") or {}).get("paving_places") else X.geo
    bv, mine, handled, rest, idx, log = kw.get("base_values"), [], [], [], [], []
    for i, it in enumerate(evidence):
        try:
            shape = I28.shape_errors(it) if it.get("type") not in NEW_TYPES else I28.shape_errors(dict(it, type="wish"))
        except Exception as e:  # noqa: BLE001
            shape = [f"E1: {type(e).__name__}"]
        area_q = it.get("quantity") is not None and I28._item(it) in AREA_ITEMS and it.get("type") in ("wish", "op_request")
        if not shape:
            it, filled = fill_logic(it)
            if filled:
                log.append({"index": i + 1, "state": "logic_filled_each", "labels": I28._labels(it)})
        parts = [it] if shape else split_places(it)
        if len(parts) > 1 or parts[0] is not it:
            log.append({"index": i + 1, "state": "places_split29", "labels": I28._labels(it)})
        ops = None if shape else [place_op(x, utterance, X, i, geo, bv) for x in parts]
        if ops and any(ops):
            for x, o in zip(parts, ops):
                if o:
                    mine += o
                    handled.append((x.get("span"), "surf_paved"))
            log.append({"index": i + 1, "state": "place_op29", "n": sum(len(o) for o in ops if o)})
            parts = [x for x, o in zip(parts, ops) if not o]
        if not shape and (it.get("type") in NEW_TYPES or area_q):
            evs, how, errs = new_events(it, utterance, X, i, geo, bv)
            mine += evs
            handled.append((it.get("span"), I28._item(it)))
            log.append({"index": i + 1, "state": how, "errors": errs, "type": it.get("type"), "item": it.get("item"), "events": [e["kind"] for e in evs]})
            continue
        rest += parts
        idx += [i] * len(parts)
    res = I28.interpret28(dict(output, evidence=rest), utterance, X, vocab, order, **kw)
    evs, dropped = I28.drop_rule_events([copy.deepcopy(e) for e in res["events"]], handled, utterance) if handled else (res["events"], [])
    for e in evs:
        if e.get("evidence_ref26"):
            e["evidence_ref26"] = sorted(idx[k - 1] + 1 for k in e["evidence_ref26"] if 1 <= k <= len(idx))
    rc = copy.deepcopy(res.get("receiver28"))
    for part in ("evidence", "rejected"):
        for x in (rc or {}).get(part) or []:
            if isinstance(x.get("index"), int) and 1 <= x["index"] <= len(idx):
                x["index"] = idx[x["index"] - 1] + 1
    allev = sorted(mine + evs, key=lambda e: min(e.get("evidence_ref26") or [10 ** 6]))
    return dict(res, events=allev, receiver28=rc, receiver29={"version": INTERPRET29_VERSION, "log": log, "dropped_rule_events": dropped, "n_new_events": len(mine), "rejected": [x for x in log if x.get("errors")]})
