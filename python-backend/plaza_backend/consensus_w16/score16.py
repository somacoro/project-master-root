"""I′ 単独の診断の採点（pw-score-v16、開発版・未採用）。score15 を土台にした差分（score15 は変えない）。期待（評価側）は引数で受け取り、このモジュールは持たない。

v15 からの変更（V16-1・V16-2・V16-3）:
  L1  … 欄の制約を足す（scope_logic・scope_type・scope_text_any・object_id_text の文字列の一致（空白・全角を正規化）・restore.reference_proposal・change_marker は真偽値の型まで）。
         合わない時に誤りの種類（必要な根拠の欠落・余分な根拠・対象・数量・方向・範囲・持続性・反応の対象・種類・条件・考えの変更の印・欄の型の不正）を返す（diagnose_l1）。
         合った読みで、必要な根拠に割り当てた根拠の番号を返す（対の属性の比較に使う）
  L2  … alternatives があっても、共通の require・forbid を全ての選択肢に適用する（v15 は alternatives があると共通の欄を見ていなかった）。
         イベントの見方に object_id_text・per_scope・scope の labels・goal_type・restore_aspect を足す
  対  … 変わるべき属性（must_change）と保つべき属性（must_keep）を対ごとに指定し、主な根拠（必要な根拠の 1 件目に割り当てた根拠）の属性で判定する。L2 の対はイベントの属性で判定
  分類 … 保存した応答 1 件の分類（正常・正常な空・保留・一部欠落・下位の欄の型の不正・形式不正・応答なし・途中停止・未実施・記録の破損）と課金の状態を分ける（classify_row16）
"""
import itertools
import json
import re
import unicodedata

from ..consensus_w5 import iprime3 as I3
from ..consensus_w15 import score15 as SC15

SCORE16_VERSION = "pw-score-v16"

# ------------------------------------------------------------------ 誤りの種類（L1）
ETYPES = ("missing", "extra", "target", "quantity", "direction", "scope", "persistence", "reaction_target", "type", "condition", "change_marker", "field_type_invalid", "forbidden_reading", "other")
ETYPE_LABEL = {"missing": "必要な根拠の欠落", "extra": "余分な根拠", "target": "対象（項目・物・比較の両側）", "quantity": "数量", "direction": "方向", "scope": "範囲",
               "persistence": "持続性", "reaction_target": "反応の対象（案・復元）", "type": "種類", "condition": "条件", "change_marker": "考えの変更の印",
               "field_type_invalid": "欄の型の不正・欠け（判定不能）", "forbidden_reading": "あってはならない読み", "other": "その他"}
FIELD_ETYPE = {"type": "type", "item": "target", "object_text": "target", "object_id_text": "target", "comparison": "target", "comparison.preferred": "target", "comparison.over": "target",
               "comparison.form": "other", "decrease_of": "target", "quantity": "quantity", "quantity.value": "quantity", "quantity.unit": "quantity", "quantity.mode": "quantity",
               "direction": "direction", "scope_labels": "scope", "scope_logic": "scope", "scope_type": "scope", "scope_text_any": "scope", "persistence": "persistence",
               "proposal_ref": "reaction_target", "proposal_ref.reference": "reaction_target", "proposal_ref.label": "reaction_target", "restore": "reaction_target",
               "restore.aspect": "reaction_target", "restore.reference": "reaction_target", "restore.reference_proposal": "reaction_target", "condition_text": "condition", "change_marker": "change_marker"}
FIELD_ETYPE.update({"proposal_ref_any": "reaction_target", "restore_any": "reaction_target"})
# 制約の鍵 → 出力の欄（型の不正の判定に使う。事後追加 PH16-1: v1 の最初の実行で scope_labels 等を scope の型の不正として数えられなかった）
FIELD_BASE = {"scope_labels": "scope", "scope_logic": "scope", "scope_type": "scope", "scope_text_any": "scope", "decrease_of": "concession", "proposal_ref_any": "proposal_ref", "restore_any": "restore"}
DICT_FIELDS = ("scope", "quantity", "comparison", "restore", "concession", "proposal_ref")
STR_OR_NULL = ("item", "object_text", "object_id_text", "condition_text", "topic", "span")
ENUMS = {"type": I3.TYPES, "direction": ("+", "-", "maintain", None), "persistence": I3.PERSIST, "understanding": ("full", "partial", "none")}


def _n(s):
    return unicodedata.normalize("NFKC", s or "")


def _ns(s):
    """文字列の比較用（NFKC・空白を除く）。"""
    return re.sub(r"\s+", "", _n(s)) if isinstance(s, str) else s


def _in(v, allowed):
    return SC15._in(v, allowed)


def type_problems(ev):
    """根拠 1 件の欄の型の不正（出力の形と違う型）。戻り値: 欄の名前の一覧（欠けた欄は含めない。欠けは support の field_gaps で数える）。"""
    bad = []
    if not isinstance(ev, dict):
        return ["<not_object>"]
    for k, allowed in ENUMS.items():
        if k in ev and ev[k] not in allowed:
            bad.append(k)
    for k in STR_OR_NULL:
        if k in ev and ev[k] is not None and not isinstance(ev[k], str):
            bad.append(k)
    for k in DICT_FIELDS:
        if k in ev and ev[k] is not None and not isinstance(ev[k], dict):
            bad.append(k)
    sc = ev.get("scope")
    if isinstance(sc, dict):
        if sc.get("type") not in I3.SCOPE_TYPES:
            bad.append("scope.type")
        if not isinstance(sc.get("labels", []), list) or not all(isinstance(x, str) for x in sc.get("labels") or []):
            bad.append("scope.labels")
        if sc.get("logic") not in ("each", "either", "equal", None):
            bad.append("scope.logic")
    q = ev.get("quantity")
    if isinstance(q, dict):
        v = q.get("value")
        if not (isinstance(v, int) and not isinstance(v, bool) and v > 0):
            bad.append("quantity.value")
        if not isinstance(q.get("unit"), str):
            bad.append("quantity.unit")
        if q.get("mode") not in ("delta", "total", "per_scope_each", "unknown"):
            bad.append("quantity.mode")
    pr = ev.get("proposal_ref")
    if isinstance(pr, dict) and pr.get("reference") not in I3.REF_KINDS:
        bad.append("proposal_ref.reference")
    rs = ev.get("restore")
    if isinstance(rs, dict):
        if rs.get("aspect") not in ("level", "shape_location", "unspecified"):
            bad.append("restore.aspect")
        if rs.get("reference") not in ("previous", "initial", "named", "unknown"):
            bad.append("restore.reference")
    if "change_marker" in ev and not isinstance(ev["change_marker"], bool):
        bad.append("change_marker")
    if "unresolved" in ev and not isinstance(ev["unresolved"], list):
        bad.append("unresolved")
    return bad


def _textflag(v, want):
    if want == "any":
        return True
    if want is True:
        return isinstance(v, str) and bool(v.strip())
    if want is None:
        return not v
    if isinstance(want, (list, tuple)):
        return isinstance(v, str) and _ns(v) in {_ns(w) for w in want}
    return isinstance(v, str) and _ns(v) == _ns(want)


def mismatches(ev, c):
    """根拠 1 件と制約 c の合わない欄の一覧（全て）。"""
    out = []
    if not isinstance(ev, dict):
        return ["<not_object>"]
    for k, want in c.items():
        if k in ("note", "id", "etype") or want == "any":
            continue
        if k == "scope_labels":
            sc = ev.get("scope")
            labs = sc.get("labels") if isinstance(sc, dict) else None
            if not isinstance(labs, list) or sorted(map(str, labs)) != sorted(want):
                out.append(k)
        elif k == "scope_logic":
            sc = ev.get("scope")
            if not isinstance(sc, dict) or not _in(sc.get("logic"), want):
                out.append(k)
        elif k == "scope_type":
            sc = ev.get("scope")
            if not isinstance(sc, dict) or not _in(sc.get("type"), want):
                out.append(k)
        elif k == "scope_text_any":
            sc = ev.get("scope")
            t = _n(sc.get("text")) if isinstance(sc, dict) and isinstance(sc.get("text"), str) else ""
            if not any(_n(w) in t for w in want):
                out.append(k)
        elif k == "quantity":
            q = ev.get("quantity")
            if want is None:
                if q is not None:
                    out.append(k)
            elif not isinstance(q, dict):
                out.append(k)
            else:
                for kk in ("value", "unit", "mode"):
                    if kk in want:
                        v = q.get(kk)
                        if kk == "value" and (isinstance(v, bool) or not isinstance(v, int)):
                            out.append("quantity.value")
                        elif not _in(v, want[kk]):
                            out.append(f"quantity.{kk}")
        elif k == "comparison":
            cmp_ = ev.get("comparison")
            if want is None:
                if cmp_ is not None:
                    out.append(k)
                continue
            if not isinstance(cmp_, dict):
                out.append(k)
                continue
            for kk in ("preferred", "over", "form"):
                if kk in want and not _in(cmp_.get(kk), want[kk]):
                    out.append(f"comparison.{kk}")
        elif k == "decrease_of":
            con = ev.get("concession")
            if not _in((con if isinstance(con, dict) else {}).get("decrease_of"), want):
                out.append(k)
        elif k in ("condition_text", "object_text", "object_id_text"):
            if not _textflag(ev.get(k), want):
                out.append(k)
        elif k == "proposal_ref":
            pr = ev.get("proposal_ref")
            if want is None:
                if pr is not None:
                    out.append(k)
                continue
            if not isinstance(pr, dict):
                out.append(k)
                continue
            for kk in ("reference", "label"):
                if kk in want and not _in(pr.get(kk), want[kk]):
                    out.append(f"proposal_ref.{kk}")
        elif k == "restore":
            rs = ev.get("restore")
            if not isinstance(rs, dict):
                out.append(k)
                continue
            for kk in ("aspect", "reference", "reference_proposal"):
                if kk in want and not _in(rs.get(kk), want[kk]):
                    out.append(f"restore.{kk}")
        elif k in ("proposal_ref_any", "restore_any"):
            # 同じ対象を指す別表現の一覧（例: 「この案」＝current、または named と今の案のラベル）。どれか一つの組に全て合えばよい
            fld = "proposal_ref" if k == "proposal_ref_any" else "restore"
            v = ev.get(fld)
            if not isinstance(v, dict) or not any(all(_in(v.get(kk), ww) for kk, ww in alt.items()) for alt in want):
                out.append(fld)
        elif k == "change_marker":
            v = ev.get("change_marker")
            if want is True and v is not True:
                out.append(k)
            elif want is False and v not in (False, None):
                out.append(k)
        else:
            if not _in(ev.get(k), want):
                out.append(k)
    return out


def match_item(ev, c):
    m = mismatches(ev, c)
    return (not m), (m[0] if m else None)


def match_reading(evidence, reading):
    """読み 1 つに合うか。戻り値: (bool, 理由, 割り当て)。割り当て＝required の各制約に割り当てた根拠の番号。"""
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
    """読み 1 つに対する誤りの種類（最も近い根拠で数える）。"""
    req, opt, forbid = reading.get("required") or [], reading.get("optional") or [], reading.get("forbid") or []
    errs, used = [], set()
    for j, ev in enumerate(evidence):
        for f in forbid:
            if match_item(ev, f)[0]:
                errs.append(f.get("etype", "forbidden_reading"))
                used.add(j)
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
        if bj is not None and "type" in best and len(best) >= 3:      # 種類も多くの欄も違う＝その意味の根拠がない（欠落）
            errs.append("missing")
            continue
        used.add(bj)
        tp = set(type_problems(evidence[bj]))
        for f in best:
            base = FIELD_BASE.get(f, f.split(".")[0])
            errs.append("field_type_invalid" if (f in tp or base in tp) else FIELD_ETYPE.get(f, "other"))
    for j, ev in enumerate(evidence):
        if j in used:
            continue
        if not any(match_item(ev, o)[0] for o in opt):
            errs.append("extra" if not type_problems(ev) else "field_type_invalid")
    return errs


def diagnose_l1(evidence, readings):
    """許容される読みのどれかに合えば合格。合わなければ、誤りの最も少ない読みの誤りの種類を返す。
    戻り値: {ok, reading, assignment, error_types, closest_reading, detail}。"""
    evidence = evidence if isinstance(evidence, list) else []
    detail = []
    for i, r in enumerate(readings):
        ok, why, combo = match_reading(evidence, r)
        if ok:
            return {"ok": True, "reading": r.get("name") or i, "assignment": combo, "error_types": [], "closest_reading": r.get("name") or i, "detail": None}
        detail.append({"reading": r.get("name") or i, "why": why})
    errs = [(r.get("name") or i, _errors_for_reading(evidence, r)) for i, r in enumerate(readings)]
    m = min((len(e) for _, e in errs), default=0)
    tied = [(nm, e) for nm, e in errs if len(e) == m]          # 事後追加 PH16-1: 誤りの数が同じ最も近い読みが複数あれば、その誤りの種類を合わせて返す
    ets = sorted({t for _, e in tied for t in e}) or ["other"]
    return {"ok": False, "reading": None, "assignment": None, "error_types": ets, "closest_reading": [nm for nm, _ in tied], "detail": detail}


score_l1 = diagnose_l1


# ------------------------------------------------------------------ L2（イベント）
def ev_view16(e):
    v = SC15._ev_view(e)
    t = e.get("target") if isinstance(e.get("target"), dict) else {}
    q = e.get("quantity") if isinstance(e.get("quantity"), dict) else {}
    sc = t.get("scope") if isinstance(t.get("scope"), dict) else {}
    v.update(object_id_text=_ns(t.get("object_id_text")) if t.get("object_id_text") else None, per_scope=q.get("per_scope"), scope_labels=sorted(sc.get("labels") or []) if sc.get("labels") else None,
             goal_type=e.get("goal_type"), restore_aspect=e.get("restore_aspect"), iprime_type=e.get("iprime_type"))
    return v


def match_event(v, c):
    for k, want in c.items():
        if k in ("note", "id") or want == "any":
            continue
        if k == "value_approx":
            if v.get("value") is None or abs(float(v["value"]) - float(want)) > 1e-6:
                return False
            continue
        if k == "object_id_text":
            if v.get(k) != _ns(want):
                return False
            continue
        if not _in(v.get(k), want):
            return False
    return True


def score_l2(events, exp):
    """exp: {require: [...], forbid: [...], alternatives: [{require, forbid}]}。共通の require・forbid は全ての選択肢に適用する（v16 の修正）。"""
    views = [ev_view16(e) for e in events]
    shared_req, shared_forb = exp.get("require") or [], exp.get("forbid") or []
    alts = exp.get("alternatives") or [{}]
    tried = []
    for a in alts:
        req = shared_req + (a.get("require") or [])
        forb = shared_forb + (a.get("forbid") or [])
        miss = [c.get("id") or c for c in req if not any(match_event(v, c) for v in views)]
        bad = [c.get("id") or c for c in forb if any(match_event(v, c) for v in views)]
        if not miss and not bad:
            return {"ok": True, "detail": None}
        tried.append({"missing": miss, "forbidden_present": bad})
    return {"ok": False, "detail": tried}


def l2_requires_events(exp):
    return bool(exp.get("require") or any(a.get("require") for a in exp.get("alternatives") or []))


def fill_outcome(r1_ok, final_ok):
    """構造化出力の由来だけの判定（r1_ok）と、規則の補いを含む最終の判定（final_ok）から、補いの結果。"""
    if r1_ok == final_ok:
        return "no_change"
    return "fixed" if final_ok else "broke"


# ------------------------------------------------------------------ 対（属性の指定）
PAIR_ATTRS = ("type", "item", "direction", "persistence", "scope", "quantity", "comparison", "condition", "decrease_of", "change_marker", "proposal_ref", "restore", "object_id")


def attrs_of(ev):
    if not isinstance(ev, dict):
        return {}
    sc = ev.get("scope") if isinstance(ev.get("scope"), dict) else {}
    q = ev.get("quantity") if isinstance(ev.get("quantity"), dict) else None
    c = ev.get("comparison") if isinstance(ev.get("comparison"), dict) else None
    pr = ev.get("proposal_ref") if isinstance(ev.get("proposal_ref"), dict) else None
    rs = ev.get("restore") if isinstance(ev.get("restore"), dict) else None
    con = ev.get("concession") if isinstance(ev.get("concession"), dict) else {}
    return {"type": ev.get("type"), "item": ev.get("item"), "direction": ev.get("direction"), "persistence": ev.get("persistence"),
            "scope": [sc.get("type"), sorted(sc.get("labels") or []), sc.get("logic")], "quantity": None if q is None else [q.get("value"), q.get("unit"), q.get("mode")],
            "comparison": None if c is None else [c.get("preferred"), c.get("over")], "condition": bool(ev.get("condition_text")), "decrease_of": con.get("decrease_of"),
            "change_marker": ev.get("change_marker") is True, "proposal_ref": None if pr is None else [pr.get("reference"), pr.get("label")],
            "restore": None if rs is None else [rs.get("aspect"), rs.get("reference"), rs.get("reference_proposal")], "object_id": _ns(ev.get("object_id_text")) if ev.get("object_id_text") else None}


def primary_evidence(evidence, l1):
    """L1 で合った読みの、必要な根拠の 1 件目に割り当てた根拠。必要な根拠がない読みは None。"""
    a = (l1 or {}).get("assignment")
    if not a:
        return None
    return evidence[a[0]]


def pair_check(spec, A, Bb):
    """spec: {level, must_change: [属性], must_keep: [属性], l2_attr: 属性名（L2 の対）, l2_event: 制約}。A・Bb: {evidence, L1, L2, events}。
    戻り値: {ok, both_correct, changed, kept, unintended}。"""
    lv = spec.get("level", "L1")
    both = bool((A.get(lv) or {}).get("ok")) and bool((Bb.get(lv) or {}).get("ok"))
    if lv == "L2":
        sel = spec["l2_event"]
        va = [ev_view16(e) for e in A.get("events") or [] if match_event(ev_view16(e), sel)]
        vb = [ev_view16(e) for e in Bb.get("events") or [] if match_event(ev_view16(e), sel)]
        ka = va[0] if va else {}
        kb = vb[0] if vb else {}
    else:
        ka = attrs_of(primary_evidence(A.get("evidence") or [], A.get("L1")))
        kb = attrs_of(primary_evidence(Bb.get("evidence") or [], Bb.get("L1")))
    changed = {a: (ka.get(a) != kb.get(a)) for a in spec.get("must_change") or []}
    kept = {a: (ka.get(a) == kb.get(a)) for a in spec.get("must_keep") or []}
    if lv == "L2" and spec.get("l1_must_keep"):          # L2 の対でも、L1 の形は同じであるべき属性（P6: 種類・項目・向き）
        la = attrs_of(primary_evidence(A.get("evidence") or [], A.get("L1")))
        lb = attrs_of(primary_evidence(Bb.get("evidence") or [], Bb.get("L1")))
        for a in spec["l1_must_keep"]:
            kept[f"L1.{a}"] = bool(la) and bool(lb) and la.get(a) == lb.get(a)
    ok = both and bool(ka) and bool(kb) and all(changed.values()) and all(kept.values())
    return {"ok": ok, "both_correct": both, "changed": changed, "kept": kept, "attrs_a": ka, "attrs_b": kb}


def aggregate_pairs16(pair_specs, per_item):
    rows = []
    for p in pair_specs:
        A, Bb = per_item.get(p["a"]), per_item.get(p["b"])
        if A is None or Bb is None or A.get("excluded") or Bb.get("excluded"):
            rows.append(dict(p, status="excluded", ok=None))
            continue
        rows.append(dict(p, **pair_check(p, A, Bb)))
    n = [r for r in rows if r.get("status") != "excluded"]
    return {"rows": rows, "n": len(n), "n_ok": sum(1 for r in n if r["ok"]), "n_excluded": len(rows) - len(n),
            "by_relation": {rel: {"n": sum(1 for r in n if r["relation"] == rel), "n_ok": sum(1 for r in n if r["relation"] == rel and r["ok"])} for rel in ("should_change", "should_keep")}}


# ------------------------------------------------------------------ 保存した応答 1 件の分類（V16-3）
RESPONSE_CLASSES = ("structured", "normal_empty", "held", "partial_missing", "subfield_type_invalid", "format_invalid", "no_response", "stopped_midway", "not_executed", "record_corrupt")
SCORABLE = ("structured", "normal_empty", "held", "partial_missing", "subfield_type_invalid")
CLASS_LABEL = {"structured": "正常（根拠あり）", "normal_empty": "正常な空", "held": "保留（hold・unclear・理解 none だけ）", "partial_missing": "一部欠落（欄の欠け）",
               "subfield_type_invalid": "下位の欄の型の不正", "format_invalid": "形式不正（再試行の後も）", "no_response": "応答なし（空の応答・通信の失敗で本文なし）",
               "stopped_midway": "途中停止（試行を始めたが、中断・停止で最終の応答がない）", "not_executed": "未実施（試行なし）", "record_corrupt": "記録の破損（行が読めない）"}
ITEM_KEYS = tuple(k for k in I3.EMPTY if k not in ("evidence_id", "note"))


def classify_raw16(raw):
    """応答本文 → (分類, 解析済みの根拠の一覧 or None, 詳細)。形式の検査は iprime3.parse と同じ（I′ の再試行の基準を変えない）。"""
    if raw is None or raw == "":
        return "no_response", None, "応答なし"
    parsed, perr = I3.parse(raw)
    if perr is not None:
        return "format_invalid", None, perr.get("detail")
    ev = parsed.get("evidence") or []
    if not ev:
        return "normal_empty", ev, None
    tps = [type_problems(x) for x in ev]
    if any(tps):
        return "subfield_type_invalid", ev, [{"index": i, "fields": t} for i, t in enumerate(tps) if t]
    gaps = [{"index": i, "missing": [k for k in ITEM_KEYS if k not in x]} for i, x in enumerate(ev)]
    gaps = [g for g in gaps if g["missing"]]
    if gaps:
        return "partial_missing", ev, gaps
    if all(x.get("type") in ("hold", "unclear") or x.get("understanding") == "none" for x in ev):
        return "held", ev, None
    return "structured", ev, None


def billing_state(row):
    """出力の行の課金の状態（採点の可否とは別）。actual＝全試行の usage あり、billing_unknown＝課金不明の試行あり、not_sent＝送っていない、none＝行なし。"""
    if row is None:
        return "none"
    atts = row.get("attempts") or []
    sent = [a for a in atts if a.get("kind") not in ("not_sent_budget_stop", "released_not_sent")]
    if not sent:
        return "not_sent"
    if any(a.get("billing_unknown") or a.get("resume") in ("recovered_held", "uncertain_new") or a.get("kind") == "interrupted" and a.get("resume") != "recovered_actual" for a in sent):
        return "billing_unknown"
    if row.get("billing_unknown"):
        return "billing_unknown"
    return "actual"


def classify_row16(row):
    """outputs.jsonl の 1 行（なければ None）→ {class, scorable, billing, evidence, detail}。1 件の不正な行で例外を出さない。"""
    try:
        if row is None:
            return {"class": "not_executed", "scorable": False, "billing": "none", "evidence": None, "detail": "出力の行がない（試行なし）"}
        fin = row.get("final")
        if not isinstance(fin, dict):
            return {"class": "record_corrupt", "scorable": False, "billing": billing_state(row), "evidence": None, "detail": "final がない"}
        atts = row.get("attempts") or []
        sent = [a for a in atts if a.get("kind") not in ("not_sent_budget_stop", "released_not_sent")]
        if fin.get("classification") == "not_attempted" or not sent:
            if sent or any(a.get("kind") == "not_sent_budget_stop" for a in atts) and len(atts) > 1:
                return {"class": "stopped_midway", "scorable": False, "billing": billing_state(row), "evidence": None, "detail": fin.get("failure_class")}
            return {"class": "not_executed", "scorable": False, "billing": billing_state(row), "evidence": None, "detail": fin.get("failure_class")}
        if any(a.get("kind") == "interrupted" for a in atts) and fin.get("raw") is None:
            return {"class": "stopped_midway", "scorable": False, "billing": billing_state(row), "evidence": None, "detail": fin.get("failure_class")}
        if any(a.get("kind") == "not_sent_budget_stop" for a in atts) and fin.get("raw") is None:
            return {"class": "stopped_midway", "scorable": False, "billing": billing_state(row), "evidence": None, "detail": fin.get("failure_class")}
        if fin.get("finish_reason") == "length":
            return {"class": "format_invalid", "scorable": False, "billing": billing_state(row), "evidence": None, "detail": "打ち切り（finish_reason=length）"}
        cls, ev, det = classify_raw16(fin.get("raw"))
        return {"class": cls, "scorable": cls in SCORABLE, "billing": billing_state(row), "evidence": ev, "detail": det}
    except Exception as e:  # noqa: BLE001  1 件の不正な行で残りを止めない
        return {"class": "record_corrupt", "scorable": False, "billing": "unknown", "evidence": None, "detail": f"{type(e).__name__}"}
