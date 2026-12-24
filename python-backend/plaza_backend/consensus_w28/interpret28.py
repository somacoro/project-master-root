"""I′ の応答の受け側の局所修正（pw-interpret-v28）。I′ の指示文・仕様・応答は変えない。interpret26（規則は呼ぶ側が明示）の前後に足す。

  record_tolerance     … 許容（〜でもよい）は、項目によらず記録だけ。希望・下限・上限・重みにしない。数量・向きは記録に残す
  record_not_required  … 非必須は、旧 4 項目の継続の表明だけ旧経路のまま、それ以外（ベンチの台数・物体・地表・継続でない表明）は『求めていない』の記録にする。有効期間は根拠の値。先の希望・水準は消さない
  record_emphasis      … 向きのない単独の重視は記録だけ。向きを述べた重視は、その向きの希望と、重視の記録の二つにする
  bench_level          … ベンチの台数の希望（最低・合計・上限・ちょうど・増分）と維持を、台数の水準にする（重みは作らない。席数に読み替えない）
  hold_broken_cluster  … 退けた根拠と、否定・条件・譲歩・受容の対応がある根拠を、一緒に保留する。独立した根拠は使う
  origin               … 最低水準に由来の分類（origin28）を付ける
戻り値に receiver28（根拠ごとの扱い・発話の区分・退けた根拠と理由）を足す。
"""
import copy
import re

from ..consensus_w2 import extract2 as X2
from ..consensus_w5 import iprime3 as I3
from ..consensus_w13 import interpret13 as I13
from ..consensus_w15 import units15 as U15
from ..consensus_w18 import interpret18 as I18
from ..consensus_w26 import interpret26 as I26
from . import INTERPRET28_VERSION
from . import origin28 as OR

RULES28_KEYS = ("record_tolerance", "record_not_required", "record_emphasis", "bench_level", "hold_broken_cluster", "origin")
RULES28_ON = {k: True for k in RULES28_KEYS}
OLD4 = ("lawn_area", "seats", "event_area", "rest_seats")
R1, R2, R2F = I13.R1, I13.R2, I13.R2F
POLAR = ("conditional_acceptance", "conditional_concession", "withdrawal", "not_required", "tolerance", "hold", "revise_request")
OUTCOMES28 = {"evidence": "全ての根拠を使った", "partially_rejected": "一部の根拠を退け、独立した根拠を使った", "all_rejected": "全ての根拠が検査に通らない（希望なしに読み替えない）", "all_unsupported": "根拠はあるが、今の評価の形で表せない（意味上の未対応・保留）だけ", "normal_empty": "正常な空の抽出（根拠 0 件）"}
APPLIED = ("wish", "level_goal", "max_level13", "op_goal", "sufficiency", "tolerance", "emphasis", "not_requested14", "not_required", "withdrawal", "importance_comparison", "situational_priority", "conditional_concession", "acceptance", "plan_reaction", "restore_request",
           "conditional_wish", "place_goal", "op_priority", "priority_withdrawal24", "wish_scope_change", "critique_target18", "conditional_protect15")


def rules_of28(rules28):
    if rules28 is None:
        raise ValueError("rules28 を明示する（既定値で補わない）")
    r = dict(rules28)
    if set(r) != set(RULES28_KEYS) or any(not isinstance(v, bool) for v in r.values()):
        raise ValueError(f"interpret28 の規則の鍵が違う: {sorted(set(r) ^ set(RULES28_KEYS))}")
    return r


def _item(it):
    return I13.ALIASES.get(it.get("item"), it.get("item"))


def _labels(it):
    return list((it.get("scope") or {}).get("labels") or [])


def _scopes(X, it):
    return [X2.resolve_scope(X.geo, X.regions, lb, _item(it)) for lb in _labels(it)] or [None]


def _com(it, u, rule, raw):
    return {"span": it.get("span"), "person": u["person"], "utterance_id": u["utterance_id"], "base_proposal_id": u.get("base_proposal_id"), "rule": f"interpret28.{rule}", "extractor": INTERPRET28_VERSION, "acquired_by": R1, "iprime_type": it.get("type"),
            "evidence_ref26": [raw + 1]}


def _in_text(it, u):
    return bool(it.get("span")) and I3._norm(it["span"]) in I3._norm(u.get("text") or "")


def bench_events(it, u, X, raw, spec):
    """ベンチの台数の希望。戻り値: イベントの一覧、または None（旧経路に任せる）。"""
    q, d, labs = it.get("quantity"), it.get("direction"), _labels(it)
    if len(labs) > 1 or (it.get("scope") or {}).get("type") not in (None, "none", "site", "label") or it.get("persistence") not in ("persistent", "until_changed"):
        return None                                                        # 複数の範囲・関係・今回限りは、旧経路（v19 の保留）のまま
    sc = _scopes(X, it)[0]
    if sc is not None and sc.get("kind") not in ("geographic", "use_region", "site"):
        return None
    try:
        base = X._val(u.get("base_proposal_id") or "P000", "bench_count", sc)
    except Exception:  # noqa: BLE001  基準案の台数が取れない時は、旧経路の保留のまま
        base = None
    com = dict(_com(it, u, "bench_level", raw), target={"item": "bench_count", "scope": sc}, valid={"scope": "persistent", "from_proposal": u.get("base_proposal_id")}, converter=INTERPRET28_VERSION, not_inferred=["importance（重要度）", "席数の希望"])
    if d == "maintain" and not isinstance(q, dict):
        return None if base is None else [dict(com, kind="level_goal", level={"bound": "min", "value": int(round(base)), "unit": "台", "source": "maintain_base_value"}, level_origin14="maintain_base_value")]
    if not isinstance(q, dict) or q.get("unit") != "台" or q.get("mode") == "per_scope_each" or U15.check_quantity("bench_count", q, it.get("span")):
        return None
    if not isinstance(q.get("value"), int) or q["value"] <= 0 or (q["value"], "台") not in I3.quantity_pairs(it.get("span") or ""):
        return None
    bound, basis = I18.bound_of(it)
    mode = q.get("mode")
    if (mode == "unknown" and bound is None) or (mode == "delta" and (base is None or d == "-")) or (d == "-" and bound != "max"):
        return None                                                        # 追加か合計かが決まらない・減らす数量: 旧経路の保留のまま
    total = int(round(base)) + q["value"] if mode == "delta" else q["value"]
    stated = {"value": q["value"], "unit": "台", "mode": mode, "bound": bound, "bound_basis": basis}
    out = []
    if bound != "max":
        out.append(dict(com, kind="level_goal", level={"bound": "min", "value": total, "unit": "台", "source": "quantity", "stated": stated, "base_value": base}, level_origin14="quantity", exact_unsettled=bound is None))
    if bound in ("max", "exact"):
        out.append(dict(com, kind="max_level13", level={"bound": "max", "value": total, "unit": "台", "source": "stated_upper_bound28", "stated": stated}))
    return out


def take(it, u, X, raw, r, spec):
    """根拠 1 件を先に取り出すか。戻り値: (イベントの一覧, 扱い, interpret26 に渡す根拠か None)。扱いが None なら旧経路。"""
    t, item, sc = it.get("type"), _item(it), it.get("scope") or {}
    if item is None or not _in_text(it, u):
        return [], None, it
    tx = {"scope_text": sc.get("text")} if sc.get("text") else {}
    if t == "tolerance" and r["record_tolerance"]:
        return [dict(_com(it, u, "record_tolerance", raw), kind="tolerance", target=dict({"item": item, "scope": s}, **tx), direction=it.get("direction"), quantity=copy.deepcopy(it.get("quantity")), valid={"scope": it.get("persistence") or "unknown", "from_proposal": u.get("base_proposal_id")},
                     not_inferred=["lower_importance", "withdrawal", "wish", "level"], note28="許容の記録だけ（増減の希望・数量の条件にしない）") for s in _scopes(X, it)], "recorded_tolerance", None
    if t == "not_required" and r["record_not_required"]:
        if item in OLD4 and it.get("persistence") == "persistent" and sc.get("type") in (None, "none", "site"):
            return [], None, it                                              # 旧 4 項目の継続の表明は、旧経路（記録だけ・有効な希望は消さない）が正しく扱う
        return [dict(_com(it, u, "record_not_required", raw), kind="not_requested14", target=dict({"item": item, "scope": s}, **tx), direction=None, negation_class15="not_requested", change_marker=bool(it.get("change_marker")),
                     valid={"scope": it.get("persistence") or "unknown", "from_proposal": u.get("base_proposal_id")}, note28="求めていないの記録だけ（反対・減らす希望・禁止・撤回にしない。有効期間は根拠の値）") for s in _scopes(X, it)], "recorded_not_required", None
    if t == "emphasis" and r["record_emphasis"]:
        d = it.get("direction")
        evs = [dict(_com(it, u, "record_emphasis", raw), kind="emphasis", target=dict({"item": item, "scope": s}, **tx), comparator="unstated", direction=d, valid={"scope": it.get("persistence") or "unknown", "from_proposal": u.get("base_proposal_id")},
                    needs_clarification="何と比べて重視するのかが述べられていない（比較の相手・重みを作らない）") for s in _scopes(X, it)]
        if d in ("+", "-", "maintain"):
            return evs, "recorded_emphasis+wish", dict(copy.deepcopy(it), type="wish", persistence="persistent" if it.get("persistence") not in ("this_turn",) else "this_turn")
        return evs, "recorded_emphasis", None
    if t == "wish" and item == "bench_count" and r["bench_level"]:
        evs = bench_events(it, u, X, raw, spec)
        if evs is not None:
            return evs, "bench_level", None
    return [], None, it


FAMILY = {"seats": "bench", "bench_count": "bench", "rest_seats": "bench", "seats_near_any_tree": "bench", "seats_near_existing": "bench", "seats_near_planted": "bench"}


def _family(item):
    d = I13.ITEMS13_INTERP.get(item) or {}
    return FAMILY.get(item) or d.get("type") or item


def drop_rule_events(evs, handled, u):
    """先に取り出した根拠と重なる、全文の規則（③）の読みを落とす（許容・非必須・重視・台数から、希望を作り直さない）。"""
    keep, dropped = [], []
    for e in evs:
        it_ = (e.get("target") or {}).get("item") if isinstance(e.get("target"), dict) else None
        if e.get("acquired_by") in (R2, R2F) and e.get("span") and any(OR.n(e["span"]) and (OR.n(e["span"]) in OR.n(s) or OR.n(s) in OR.n(e["span"])) and (it_ is None or i is None or _family(it_) == _family(i)) for s, i in handled):
            dropped.append({"kind": e.get("kind"), "item": it_, "span": e.get("span"), "rule": e.get("rule")})
        else:
            keep.append(e)
    return keep, dropped


def _rejected(res, evidence):
    """検査に通らなかった根拠 → 元の番号と理由。対応づけられないものは index=None で残す。"""
    out, used = [], set()
    for x in (res["validation"].get("rejected") or []):
        raw = x.get("raw") if isinstance(x.get("raw"), dict) else {}
        c = [j for j, e in enumerate(evidence) if j not in used and isinstance(e, dict) and OR.n(e.get("span")) == OR.n(raw.get("span")) and (e.get("type"), _item(e)) == (raw.get("type"), I13.ALIASES.get(raw.get("item"), raw.get("item")))]
        j = c[0] if c else None
        if j is not None:
            used.add(j)
        out.append({"index": None if j is None else j + 1, "errors": list(x.get("errors") or []), "type": raw.get("type"), "item": raw.get("item"), "span": raw.get("span")})
    if not evidence and not out and res["validation"].get("output_errors"):
        out.append({"index": None, "errors": list(res["validation"]["output_errors"]), "type": None, "item": None, "span": None})
    return out


def _polar(e):
    return e.get("type") in POLAR or e.get("direction") == "-" or e.get("persistence") == "conditional" or bool(e.get("condition_text"))


STR_KEYS = ("type", "span", "item", "object_text", "object_id_text", "direction", "persistence", "condition_text", "understanding", "topic")
SUB_KEYS = {"scope": ("type", "logic", "text"), "quantity": ("unit", "mode", "bound"), "comparison": ("preferred", "over", "form"), "concession": ("decrease_of", "magnitude_word"), "restore": ("aspect", "reference", "label"), "proposal_ref": ("reference", "label")}


def shape_errors(e):
    """根拠 1 件の欄の型の崩れ（辞書の欄が文字列、など）。後の処理が読めない形を、その根拠だけ退けるために先に見る。中身の妥当性は旧い検査が見る。"""
    st = lambda v: v is None or isinstance(v, str)  # noqa: E731
    out = [f"形: {k} が文字列でない" for k in STR_KEYS if not st(e.get(k))]
    for k, ks in SUB_KEYS.items():
        v = e.get(k)
        if v is None:
            continue
        if not isinstance(v, dict):
            out.append(f"形: {k} が辞書でない")
            continue
        out += [f"形: {k}.{q} が文字列でない" for q in ks if not st(v.get(q))]
        if k == "scope" and v.get("labels") is not None and (not isinstance(v["labels"], list) or any(not isinstance(x, str) for x in v["labels"])):
            out.append("形: scope.labels が文字列の一覧でない")
    if e.get("unresolved") is not None and (not isinstance(e["unresolved"], list) or any(not isinstance(x, str) for x in e["unresolved"])):
        out.append("形: unresolved が文字列の一覧でない")
    return out


def broken_with(evidence, rejected, text):
    """退けた根拠と、否定・条件の対応が崩れる根拠の番号（1 始まり）→ 理由。"""
    cl, t, out = OR.clauses(text), OR.n(text), {}

    def where(e):
        s = OR.n(e.get("span"))
        a = t.find(s) if s else -1
        return (a, a + len(s)) if a >= 0 else None

    def own(w):
        return {i for i, (x, y, _) in enumerate(cl) if x < w[1] and w[0] < y}
    for x in rejected:
        if x["index"] is None:
            continue
        r = evidence[x["index"] - 1]
        wr = where(r)
        for j, e in enumerate(evidence):
            if j == x["index"] - 1 or not isinstance(e, dict) or any(y["index"] == j + 1 for y in rejected):
                continue
            if r.get("type") == "conditional_acceptance" and e.get("type") == "acceptance":
                out[j + 1] = f"退けた条件付きの受容（{x['index']} 番）と同じ発話の受容"
                continue
            if not (_polar(r) or _polar(e)):
                continue                                                   # どちらにも否定・条件がなければ独立
            we = where(e)
            if wr is None or we is None:
                continue
            overlap = wr[0] < we[1] and we[0] < wr[1]
            same = bool(own(wr) & own(we))
            if overlap or (same and (_item(e) == _item(r) or (_item(e) is None) != (_item(r) is None))):
                out[j + 1] = f"退けた根拠（{x['index']} 番）と、同じ箇所の否定・条件の対応が崩れる"
    return out


def interpret28(output, utterance, X, vocab, order=(), rules28=None, rules26=None, **kw):
    r = rules_of28(rules28)
    if rules26 is None:
        raise ValueError("rules26 を明示する（既定値で補わない）")
    evidence = [e for e in ((output or {}).get("evidence") or [])] if isinstance(output, dict) and isinstance((output or {}).get("evidence"), list) else None
    if evidence is None or any(not isinstance(e, dict) for e in evidence):
        res = I26.interpret26(output, utterance, X, vocab, order, rules26=rules26, **kw)
        return dict(res, receiver28={"version": INTERPRET28_VERSION, "rules28": r, "outcome": "all_rejected", "evidence": [], "rejected": [{"index": None, "errors": ["evidence の列が読めない"]}], "held": [], "dropped_rule_events": []})

    mal = {i + 1: er for i, er in enumerate(map(shape_errors, evidence)) if er}
    evidence = [{k: e.get(k) if isinstance(e.get(k), str) else None for k in ("type", "span", "item", "direction", "persistence")} if i + 1 in mal else e for i, e in enumerate(evidence)]      # 崩れた根拠は、型の合う欄だけを番号の対応のために残す（使わない）

    def run(skip):
        mine, handled, rest, idx, how = [], [], [], [], {}
        for i, it in enumerate(evidence):
            if i + 1 in mal:
                how[i + 1] = "malformed"
                continue
            if i + 1 in skip:
                how[i + 1] = "held_broken_cluster"
                handled.append((it.get("span"), _item(it)))
                mine.append(dict(_com(it, utterance, "hold_broken_cluster", i), kind="held13", reason="meaning_unresolved", detail=skip[i + 1], target={"item": _item(it), "scope_labels": _labels(it)}, usable=False))
                continue
            evs, h, keep = take(it, utterance, X, i, r, kw.get("scene_spec"))
            mine += evs
            if h:
                how[i + 1] = h
                if keep is None:
                    handled.append((it.get("span"), _item(it)))
            if keep is not None:
                rest.append(keep)
                idx.append(i)
        res = I26.interpret26(dict(output, evidence=rest), utterance, X, vocab, order, rules26=rules26, **kw)
        evs, dropped = drop_rule_events([copy.deepcopy(e) for e in res["events"]], handled, utterance)
        for e in evs:
            if e.get("evidence_ref26"):
                e["evidence_ref26"] = sorted(idx[k - 1] + 1 for k in e["evidence_ref26"] if 1 <= k <= len(idx))
        for x in res.get("normalized26") or []:
            if isinstance(x.get("raw"), int) and x["raw"] < len(idx):
                x["raw"] = idx[x["raw"]]
            elif isinstance(x.get("raw"), list):
                x["raw"] = [idx[k] for k in x["raw"] if k < len(idx)]
        return res, mine + evs, how, dropped
    res, evs, how, dropped = run({})
    shape = [{"index": k, "errors": er, "type": evidence[k - 1]["type"], "item": evidence[k - 1]["item"], "span": evidence[k - 1]["span"]} for k, er in mal.items()]
    rej = shape + _rejected(res, evidence)
    held = broken_with(evidence, rej, utterance.get("text")) if r["hold_broken_cluster"] and rej else {}
    if held:
        res, evs, how, dropped = run(held)
        rej2 = shape + _rejected(res, evidence)
        rej = rej2 if len(rej2) >= len(rej) else rej
    if r["hold_broken_cluster"] and rej:                                     # 退けた否定・条件の引用文から、全文の規則が希望だけを作り直さない
        polar = [(evidence[x["index"] - 1].get("span"), None) for x in rej if x["index"] is not None and _polar(evidence[x["index"] - 1])]
        evs, d2 = drop_rule_events(evs, polar, utterance)
        dropped = dropped + [dict(x, why="退けた否定・条件の根拠と同じ箇所") for x in d2]
    if r["origin"]:
        for e in evs:
            if e.get("kind") == "level_goal":
                refs = e.get("evidence_ref26") or []
                src = [evidence[k - 1] for k in refs]
                one = src[0] if len(src) == 1 else None
                if len(src) > 1:                                             # 引用文が同じ根拠が複数ある時は、項目が同じものだけを使う
                    same = [x for x in src if _item(x) == (e.get("target") or {}).get("item")]
                    one = same[0] if same and all((x.get("type"), x.get("direction"), x.get("quantity")) == (same[0].get("type"), same[0].get("direction"), same[0].get("quantity")) for x in same) else None
                if e.get("acquired_by") == R1 and one is None:
                    e["origin28"] = {"version": OR.ORIGIN28_VERSION, "cls": OR.UNDETERMINED, "ranking": True, "why": "対応する I′ の根拠が一つに決まらない", "route": {"rule": e.get("rule"), "converter": e.get("converter"), "source": (e.get("level") or {}).get("source")}}
                else:
                    others = [x.get("span") for k, x in enumerate(evidence) if k + 1 not in refs and _item(x) and _item(x) != (e.get("target") or {}).get("item")]
                    e["origin28"] = OR.classify(e, one, utterance.get("text"), others)
    bad = {x["index"] for x in rej}
    per = []
    for i, it in enumerate(evidence):
        ks = sorted({e.get("kind") for e in evs if i + 1 in (e.get("evidence_ref26") or [])})
        st = "rejected" if i + 1 in bad else how.get(i + 1) if str(how.get(i + 1)).startswith("held") else "used" if any(k in APPLIED for k in ks) else "unsupported_or_held" if ks else "no_event"
        per.append({"index": i + 1, "type": it.get("type"), "item": it.get("item"), "state": st, "handled": how.get(i + 1), "events": ks})
    n_used, n_rej = sum(1 for x in per if x["state"] == "used"), len(rej)
    outcome = "normal_empty" if not evidence else "all_rejected" if n_rej >= len(evidence) else "partially_rejected" if n_rej or held else "evidence" if n_used else "all_unsupported"
    return dict(res, events=evs, receiver28={"version": INTERPRET28_VERSION, "rules28": r, "outcome": outcome, "evidence": per, "rejected": rej, "held": [{"index": k, "why": v} for k, v in sorted(held.items())], "dropped_rule_events": dropped})
