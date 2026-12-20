"""I′ 単独の診断の採点（pw-score-v15、開発版・未採用）。期待（評価側）は引数で受け取り、このモジュールは持たない。

採点の段階:
  L1 構造化出力  … 許容される読み（readings）のどれかに合うか。読み＝必要な根拠の制約の一覧（required）・あってもよい根拠（optional）・あってはならない根拠（forbid）
  L2 意味・イベント … 検証と規則の補いの後のイベントが、必要なイベント（require）を含み、禁止のイベント（forbid）を含まないか
  L3 人物別記録   … 重みの項目（items_in・items_out）・最低水準・上限・比較・記録だけの一覧・次の巡（新しい証拠なし）の状態
  L4 選択への影響 … 代表例で、正解の経路と抽出の経路の選択（候補）と重みを比べる（analysis 側で対話を走らせ、この関数は比較だけ）
制約の欄（L1）: type・item・direction・persistence（一覧）・scope_labels（一覧＝同じ集合、"any"）・quantity（None＝null、"any"、{value, unit, mode(一覧)}）・
  comparison（{preferred, over, form(一覧)}）・decrease_of（値または None。"any" で不問）・condition_text（True＝非空、None＝null、"any"）・object_text（同）・
  object_id_text（同）・proposal_ref（{reference(一覧), label}）・restore（{aspect(一覧), reference(一覧)}）・change_marker（bool、"any"）
値が一覧なら「いずれか」、"any" または欄なしなら不問。
"""
import itertools
import json
import unicodedata

SCORE15_VERSION = "pw-score-v15"


def _n(s):
    return unicodedata.normalize("NFKC", s or "")


def _in(v, allowed):
    if allowed == "any":
        return True
    if isinstance(allowed, (list, tuple)):
        return v in allowed
    return v == allowed


def _textflag(v, want):
    if want == "any":
        return True
    if want is True:
        return bool(v)
    if want is None:
        return not v
    return _n(v) == _n(want)


def match_item(ev, c):
    """根拠 1 件が制約 c に合うか。戻り値: (bool, 合わない欄)。"""
    for k, want in c.items():
        if k in ("note", "id") or want == "any":
            continue
        if k == "scope_labels":
            labs = sorted(((ev.get("scope") or {}).get("labels") or []))
            if sorted(want) != labs:
                return False, k
        elif k == "quantity":
            q = ev.get("quantity")
            if want is None:
                if q is not None:
                    return False, k
            else:
                if not isinstance(q, dict):
                    return False, k
                for kk in ("value", "unit", "mode"):
                    if kk in want and not _in(q.get(kk), want[kk]):
                        return False, f"quantity.{kk}"
        elif k == "comparison":
            cmp_ = ev.get("comparison") or {}
            for kk in ("preferred", "over", "form"):
                if kk in want and not _in(cmp_.get(kk), want[kk]):
                    return False, f"comparison.{kk}"
        elif k == "decrease_of":
            if not _in((ev.get("concession") or {}).get("decrease_of"), want):
                return False, k
        elif k in ("condition_text", "object_text", "object_id_text"):
            if not _textflag(ev.get(k), want):
                return False, k
        elif k == "proposal_ref":
            pr = ev.get("proposal_ref") or {}
            for kk in ("reference", "label"):
                if kk in want and not _in(pr.get(kk), want[kk]):
                    return False, f"proposal_ref.{kk}"
        elif k == "restore":
            rs = ev.get("restore") or {}
            for kk in ("aspect", "reference", "reference_proposal"):
                if kk in want and not _in(rs.get(kk), want[kk]):
                    return False, f"restore.{kk}"
        elif k == "change_marker":
            if bool(ev.get("change_marker")) != bool(want):
                return False, k
        else:
            if not _in(ev.get(k), want):
                return False, k
    return True, None


def match_reading(evidence, reading):
    """読み 1 つに合うか。required の各制約に別々の根拠を割り当て、残りの根拠は optional のどれかに合い、forbid に合う根拠がないこと。"""
    req, opt, forbid = reading.get("required") or [], reading.get("optional") or [], reading.get("forbid") or []
    for ev in evidence:
        for f in forbid:
            if match_item(ev, f)[0]:
                return False, {"reason": "forbid", "constraint": f.get("id") or f}
    n = len(evidence)
    if len(req) > n:
        return False, {"reason": "missing", "n_required": len(req), "n_evidence": n}
    cand = [[j for j in range(n) if match_item(evidence[j], c)[0]] for c in req]
    for i, cs in enumerate(cand):
        if not cs:
            fails = [match_item(ev, req[i])[1] for ev in evidence]
            return False, {"reason": "no_match", "constraint": req[i].get("id") or i, "fields": sorted({f for f in fails if f})}
    for combo in itertools.product(*cand) if req else [()]:
        if len(set(combo)) != len(combo):
            continue
        rest = [evidence[j] for j in range(n) if j not in combo]
        if all(any(match_item(ev, o)[0] for o in opt) for ev in rest):
            return True, None
    return False, {"reason": "extra_or_assignment", "n_evidence": n}


def score_l1(evidence, readings):
    """許容される読みのどれかに合えば合格。戻り値: {ok, reading, detail}。"""
    detail = []
    for i, r in enumerate(readings):
        ok, why = match_reading(evidence, r)
        if ok:
            return {"ok": True, "reading": r.get("name") or i, "detail": None}
        detail.append({"reading": r.get("name") or i, "why": why})
    return {"ok": False, "reading": None, "detail": detail}


# ------------------------------------------------------------------ L2（イベント）
def _ev_view(e):
    t = e.get("target") or {}
    sc = t.get("scope") if isinstance(t, dict) else None
    lv = e.get("level") or {}
    return {"kind": e.get("kind"), "item": t.get("item") if isinstance(t, dict) else None, "scope": (sc or {}).get("label") if isinstance(sc, dict) else None, "direction": e.get("direction"),
            "bound": lv.get("bound"), "value": lv.get("value"), "source": lv.get("source"), "negation_class15": e.get("negation_class15"), "quantity_total": (e.get("quantity") or {}).get("value"),
            "preferred": (e.get("comparison") or {}).get("preferred"), "over": (e.get("comparison") or {}).get("over"), "protect": (e.get("protect") or {}).get("item"),
            "forgone": (e.get("forgone_op") or {}).get("item"), "has_condition": bool((e.get("condition") or {}).get("text")), "valid_scope": (e.get("valid") or {}).get("scope")}


def match_event(v, c):
    for k, want in c.items():
        if k in ("note", "id") or want == "any":
            continue
        if k == "value_approx":
            if v.get("value") is None or abs(float(v["value"]) - float(want)) > 1e-6:
                return False
            continue
        if not _in(v.get(k), want):
            return False
    return True


def score_l2(events, exp):
    """exp: {require: [制約], forbid: [制約], alternatives: [{require, forbid}]}。alternatives があればどれか一つに合えば合格。"""
    views = [_ev_view(e) for e in events]
    alts = exp.get("alternatives") or [exp]
    tried = []
    for a in alts:
        miss = [c.get("id") or c for c in a.get("require") or [] if not any(match_event(v, c) for v in views)]
        bad = [c.get("id") or c for c in a.get("forbid") or [] if any(match_event(v, c) for v in views)]
        if not miss and not bad:
            return {"ok": True, "detail": None}
        tried.append({"missing": miss, "forbidden_present": bad})
    return {"ok": False, "detail": tried}


# ------------------------------------------------------------------ L3（人物別記録）
def score_l3(view, exp):
    """view: analysis 側で作る記録の要約 {items, levels, max_levels, comparisons, lists, next_round: {items, op_goals}}。exp: {items_in, items_out, levels, max_levels, comparisons_active, lists_nonempty, next_round}。"""
    fails = []
    for it in exp.get("items_in") or []:
        if it not in view["items"]:
            fails.append(f"items_in:{it}")
    for it in exp.get("items_out") or []:
        if it in view["items"]:
            fails.append(f"items_out:{it}")
    for c in exp.get("levels") or []:
        if not any(match_event(l, c) for l in view["levels"]):
            fails.append(f"level:{json.dumps(c, ensure_ascii=False)}")
    for c in exp.get("no_levels") or []:
        if any(match_event(l, c) for l in view["levels"]):
            fails.append(f"no_level:{json.dumps(c, ensure_ascii=False)}")
    for c in exp.get("max_levels") or []:
        if not any(match_event(l, c) for l in view["max_levels"]):
            fails.append(f"max_level:{json.dumps(c, ensure_ascii=False)}")
    for c in exp.get("comparisons_active") or []:
        if not any(x.get("preferred") == c["preferred"] and x.get("over") == c["over"] and x.get("status") == "active" for x in view["comparisons"]):
            fails.append(f"comparison:{c['preferred']}>{c['over']}")
    if exp.get("no_active_comparison"):
        if any(x.get("status") == "active" for x in view["comparisons"]):
            fails.append("no_active_comparison")
    for k in exp.get("lists_nonempty") or []:
        if not view["lists"].get(k):
            fails.append(f"list:{k}")
    nr = exp.get("next_round")
    if nr:
        for it in nr.get("items_in") or []:
            if it not in view["next_round"]["items"]:
                fails.append(f"next.items_in:{it}")
        for it in nr.get("items_out") or []:
            if it in view["next_round"]["items"]:
                fails.append(f"next.items_out:{it}")
        if "op_goals_active" in nr and bool(view["next_round"]["op_goals"]) != bool(nr["op_goals_active"]):
            fails.append("next.op_goals_active")
        if "comparison_applied" in nr and bool(view["next_round"].get("comparisons_applied")) != bool(nr["comparison_applied"]):
            fails.append("next.comparison_applied")
    return {"ok": not fails, "fails": fails}


# ------------------------------------------------------------------ 意味の鍵（言い換え・反転の対の集計）
def meaning_key(evidence):
    out = []
    for ev in evidence or []:
        q = ev.get("quantity") or {}
        c = ev.get("comparison") or {}
        out.append(json.dumps([ev.get("type"), ev.get("item"), ev.get("direction"), ev.get("persistence"), sorted((ev.get("scope") or {}).get("labels") or []), q.get("value"), q.get("unit"), q.get("mode"),
                               c.get("preferred"), c.get("over"), (ev.get("concession") or {}).get("decrease_of"), bool(ev.get("condition_text"))], ensure_ascii=False))
    return sorted(out)


def aggregate_pairs(pairs, per_item):
    """pairs: [{pair_id, a, b, relation(should_change・should_keep), level}]、per_item: {id: {L1: {ok}, L2: {...}, key: 意味の鍵}}。"""
    rows = []
    for p in pairs:
        A, Bb = per_item.get(p["a"]), per_item.get(p["b"])
        if A is None or Bb is None or A.get("excluded") or Bb.get("excluded"):
            rows.append(dict(p, status="excluded"))
            continue
        lv = p.get("level", "L1")
        both = bool((A.get(lv) or {}).get("ok")) and bool((Bb.get(lv) or {}).get("ok"))
        same = A.get("key") == Bb.get("key")
        ok = both and (same if p["relation"] == "should_keep" else (not same if lv == "L1" else True))
        rows.append(dict(p, both_correct=both, same_meaning_key=same, ok=ok))
    n = [r for r in rows if r.get("status") != "excluded"]
    return {"rows": rows, "n": len(n), "n_ok": sum(1 for r in n if r["ok"]), "by_relation": {rel: {"n": sum(1 for r in n if r["relation"] == rel), "n_ok": sum(1 for r in n if r["relation"] == rel and r["ok"])}
                                                                                             for rel in ("should_change", "should_keep")}}
