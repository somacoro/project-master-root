"""I′ 単独の診断の採点（pw-score-v17、開発版・未採用）。score16 を土台にした差分（score16 は変えない）。期待（評価側）は引数で受け取り、このモジュールは持たない。

v16 からの変更（V17-1・V17-2。実応答を見る前に固定）:
  L1  … 制約の鍵を足す: scope_labels_any（許す場所の組の一覧。「any」で述べていない場所まで許していた D15-14・45 の修正）・
         scope_text_rx／scope_text_not_rx（範囲の文の正規表現。「木」の部分一致だけで「木から離れた所」も合格した D15-45 の修正）。
         誤りの種類を足す: unsettled_inference（原発話だけでは確定しない意味を確定した。D15-47 の全面受容・復元意思）、
         proxy_mapping（指示文が禁じる代理の項目への読み替え。D15-58 の屋台→区画）。合否の判定の仕組み（読みのどれかに合う）は v16 と同じ
  L2  … イベントの見方に反応の対象の案（target_proposal）・反応の種類（reaction）・復元の参照の案（reference_proposal_id）・利用可否（usable）を足す
  安全 … 1 件の採点（L1・L2・L3）で例外が出ても、その件を scoring_error として記録し、残りの採点を止めない（safe_call）
"""
import itertools
import re
import traceback

from ..consensus_w16 import score16 as S16

SCORE17_VERSION = "pw-score-v17"
ETYPES = S16.ETYPES + ("unsettled_inference", "proxy_mapping")
ETYPE_LABEL = dict(S16.ETYPE_LABEL, unsettled_inference="原発話だけでは確定しない意味の確定（全面受容・復元意思など）", proxy_mapping="指示文が禁じる代理の項目への読み替え")
FIELD_ETYPE = dict(S16.FIELD_ETYPE, scope_labels_any="scope", scope_text_rx="scope", scope_text_not_rx="scope")
FIELD_BASE = dict(S16.FIELD_BASE, scope_labels_any="scope", scope_text_rx="scope", scope_text_not_rx="scope")
NEW_KEYS = ("scope_labels_any", "scope_text_rx", "scope_text_not_rx")
type_problems = S16.type_problems
classify_raw17 = S16.classify_raw16
classify_row17 = S16.classify_row16
billing_state = S16.billing_state
SCORABLE = S16.SCORABLE
RESPONSE_CLASSES = S16.RESPONSE_CLASSES
CLASS_LABEL = S16.CLASS_LABEL
fill_outcome = S16.fill_outcome
l2_requires_events = S16.l2_requires_events
attrs_of = S16.attrs_of


def _scope_text(ev):
    sc = ev.get("scope") if isinstance(ev, dict) else None
    return S16._n(sc.get("text")) if isinstance(sc, dict) and isinstance(sc.get("text"), str) else ""


def mismatches(ev, c):
    """根拠 1 件と制約 c の合わない欄の一覧。新しい鍵だけここで見て、ほかは score16 に任せる。"""
    if not isinstance(ev, dict):
        return ["<not_object>"]
    base = {k: v for k, v in c.items() if k not in NEW_KEYS}
    out = S16.mismatches(ev, base)
    for k in NEW_KEYS:
        if k not in c or c[k] == "any":
            continue
        want = c[k]
        if k == "scope_labels_any":
            sc = ev.get("scope")
            labs = sc.get("labels") if isinstance(sc, dict) else None
            if not isinstance(labs, list) or not any(sorted(map(str, labs)) == sorted(w) for w in want):
                out.append(k)
        elif k == "scope_text_rx":
            if not re.search(want, _scope_text(ev)):
                out.append(k)
        elif k == "scope_text_not_rx":
            if re.search(want, _scope_text(ev)):
                out.append(k)
    return out


def match_item(ev, c):
    m = mismatches(ev, c)
    return (not m), (m[0] if m else None)


def match_reading(evidence, reading):
    """score16.match_reading と同じ手順（mismatches だけ v17）。戻り値: (bool, 理由, 割り当て)。"""
    req, opt, forbid = reading.get("required") or [], reading.get("optional") or [], reading.get("forbid") or []
    for j, ev in enumerate(evidence):
        for f in forbid:
            if match_item(ev, f)[0]:
                return False, {"reason": "forbid", "constraint": f.get("id") or f, "etype": f.get("etype", "forbidden_reading"), "evidence_index": j}, None
    n = len(evidence)
    cand = [[j for j in range(n) if match_item(evidence[j], c)[0]] for c in req]
    if len(req) > n:
        return False, {"reason": "missing", "n_required": len(req), "n_evidence": n}, None
    for i, cs in enumerate(cand):
        if not cs:
            return False, {"reason": "no_match", "constraint": req[i].get("id") or i}, None
    for combo in itertools.product(*cand) if req else [()]:
        if len(set(combo)) != len(combo):
            continue
        rest = [evidence[j] for j in range(n) if j not in combo]
        if all(any(match_item(ev, o)[0] for o in opt) for ev in rest):
            return True, None, list(combo)
    return False, {"reason": "extra_or_assignment", "n_evidence": n}, None


def _errors_for_reading(evidence, reading):
    req, opt, forbid = reading.get("required") or [], reading.get("optional") or [], reading.get("forbid") or []
    errs, used = [], set()
    for j, ev in enumerate(evidence):
        for f in forbid:
            if match_item(ev, f)[0]:
                errs.append(f.get("etype", "forbidden_reading"))
                used.add(j)
                break                       # 1 件の根拠は最初に合った禁止だけで数える（禁止の並び＝優先）
    for c in req:
        best, bj = None, None
        for j, ev in enumerate(evidence):
            if j in used:
                continue
            m = mismatches(ev, c)
            if best is None or len(m) < len(best):
                best, bj = m, j
        if best is None:
            errs.append("missing")
            continue
        if not best:
            used.add(bj)
            continue
        if bj is not None and "type" in best and len(best) >= 3:
            errs.append("missing")
            continue
        used.add(bj)
        tp = set(type_problems(evidence[bj]))
        for f in best:
            b = FIELD_BASE.get(f, f.split(".")[0])
            errs.append("field_type_invalid" if (f in tp or b in tp) else FIELD_ETYPE.get(f, "other"))
    for j, ev in enumerate(evidence):
        if j in used:
            continue
        if not any(match_item(ev, o)[0] for o in opt):
            errs.append("extra" if not type_problems(ev) else "field_type_invalid")
    return errs


def diagnose_l1(evidence, readings):
    """許容される読みのどれかに合えば合格。合わなければ誤りの最も少ない読み（同点は合わせる）の誤りの種類。戻り値は score16 と同じ形。"""
    evidence = evidence if isinstance(evidence, list) else []
    detail = []
    for i, r in enumerate(readings):
        ok, why, combo = match_reading(evidence, r)
        if ok:
            return {"ok": True, "reading": r.get("name") or i, "assignment": combo, "error_types": [], "closest_reading": r.get("name") or i, "detail": None}
        detail.append({"reading": r.get("name") or i, "why": why})
    errs = [(r.get("name") or i, _errors_for_reading(evidence, r)) for i, r in enumerate(readings)]
    m = min((len(e) for _, e in errs), default=0)
    tied = [(nm, e) for nm, e in errs if len(e) == m]
    ets = sorted({t for _, e in tied for t in e}) or ["other"]
    return {"ok": False, "reading": None, "assignment": None, "error_types": ets, "closest_reading": [nm for nm, _ in tied], "detail": detail}


# ------------------------------------------------------------------ L2
def ev_view17(e):
    v = S16.ev_view16(e)
    t = e.get("target") if isinstance(e.get("target"), dict) else {}
    v.update(target_proposal=t.get("proposal_id"), target_ref_resolution=t.get("ref_resolution"), reaction=e.get("reaction") if isinstance(e.get("reaction"), str) else None,
             reference_proposal_id=e.get("reference_proposal_id"), usable=e.get("usable"))
    return v


def score_l2(events, exp):
    """score16.score_l2 と同じ規則（共通の require・forbid を全ての選択肢に適用）。イベントの見方だけ v17。"""
    views = [ev_view17(e) for e in events]
    shared_req, shared_forb = exp.get("require") or [], exp.get("forbid") or []
    alts = exp.get("alternatives") or [{}]
    tried = []
    for a in alts:
        req = shared_req + (a.get("require") or [])
        forb = shared_forb + (a.get("forbid") or [])
        miss = [c.get("id") or c for c in req if not any(S16.match_event(v, c) for v in views)]
        bad = [c.get("id") or c for c in forb if any(S16.match_event(v, c) for v in views)]
        if not miss and not bad:
            return {"ok": True, "detail": None}
        tried.append({"missing": miss, "forbidden_present": bad})
    return {"ok": False, "detail": tried}


# ------------------------------------------------------------------ 対
def pair_check(spec, A, Bb):
    lv = spec.get("level", "L1")
    both = bool((A.get(lv) or {}).get("ok")) and bool((Bb.get(lv) or {}).get("ok"))
    if lv == "L2":
        sel = spec["l2_event"]
        va = [ev_view17(e) for e in A.get("events") or [] if S16.match_event(ev_view17(e), sel)]
        vb = [ev_view17(e) for e in Bb.get("events") or [] if S16.match_event(ev_view17(e), sel)]
        ka, kb = (va[0] if va else {}), (vb[0] if vb else {})
    else:
        ka = attrs_of(S16.primary_evidence(A.get("evidence") or [], A.get("L1")))
        kb = attrs_of(S16.primary_evidence(Bb.get("evidence") or [], Bb.get("L1")))
    changed = {a: (ka.get(a) != kb.get(a)) for a in spec.get("must_change") or []}
    kept = {a: (ka.get(a) == kb.get(a)) for a in spec.get("must_keep") or []}
    if lv == "L2" and spec.get("l1_must_keep"):
        la = attrs_of(S16.primary_evidence(A.get("evidence") or [], A.get("L1")))
        lb = attrs_of(S16.primary_evidence(Bb.get("evidence") or [], Bb.get("L1")))
        for a in spec["l1_must_keep"]:
            kept[f"L1.{a}"] = bool(la) and bool(lb) and la.get(a) == lb.get(a)
    ok = both and bool(ka) and bool(kb) and all(changed.values()) and all(kept.values())
    return {"ok": ok, "both_correct": both, "changed": changed, "kept": kept, "attrs_a": ka, "attrs_b": kb}


def aggregate_pairs17(pair_specs, per_item):
    """評価できない対（一方が採点から除かれた）は理由つきで残す。"""
    rows = []
    for p in pair_specs:
        A, Bb = per_item.get(p["a"]), per_item.get(p["b"])
        if A is None or Bb is None or A.get("excluded") or Bb.get("excluded"):
            why = [f"{m}:{(per_item.get(m) or {}).get('exclusion_reason', 'no_row')}" for m in (p["a"], p["b"]) if per_item.get(m) is None or per_item.get(m, {}).get("excluded")]
            rows.append(dict(p, status="excluded", ok=None, exclusion=why))
            continue
        rows.append(dict(p, **pair_check(p, A, Bb)))
    n = [r for r in rows if r.get("status") != "excluded"]
    return {"rows": rows, "n": len(n), "n_ok": sum(1 for r in n if r["ok"]), "n_excluded": len(rows) - len(n),
            "excluded": [{"pair": r["pair_id"], "why": r["exclusion"]} for r in rows if r.get("status") == "excluded"],
            "by_relation": {rel: {"n": sum(1 for r in n if r["relation"] == rel), "n_ok": sum(1 for r in n if r["relation"] == rel and r["ok"])} for rel in ("should_change", "should_keep")}}


# ------------------------------------------------------------------ 安全（1 件の例外で残りを止めない）
def safe_call(fn, *a, **kw):
    """戻り値: (結果, 誤りの記録 or None)。例外の種類と最後の数行だけを記録する（本文・期待を記録に写さない）。"""
    try:
        return fn(*a, **kw), None
    except Exception as e:  # noqa: BLE001
        tb = traceback.extract_tb(e.__traceback__)[-1:]
        return None, {"error": type(e).__name__, "where": [f"{f.name}:{f.lineno}" for f in tb]}
