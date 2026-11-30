"""抽出診断の採点（期待根拠ごとに 生出力 → 検証 → 経路 を追う）。仕様: doc/research/extraction_diagnosis_spec_2026-11-25.md §1"""
OUTCOMES = ("kept", "dropped_by_validation", "lost_by_path", "feature_or_polarity_error", "not_emitted", "response_error")
ALLOWED = {"general": {"general"}, "task_policy": {"uncertain"}, "this_op": {"current_edit", "uncertain"}}


def _norm(t):
    """検証前の生根拠も読めるよう、特徴・極性・span を取り出す。"""
    ev = t["normalized"] if isinstance(t["normalized"], dict) else {}
    return ev.get("feature_id"), ev.get("polarity"), str(ev.get("source_span") or ""), ev.get("scope")


def overlap(utterance, a, b):
    """発話中の2つの span が重なる文字数。どちらかが発話に無ければ、共通部分文字列で近似する。"""
    pa, pb = utterance.find(a), utterance.find(b)
    if a and b and pa >= 0 and pb >= 0:
        return max(0, min(pa + len(a), pb + len(b)) - max(pa, pb))
    best = 0
    for i in range(len(a)):
        for j in range(i + best + 1, len(a) + 1):
            if a[i:j] in b:
                best = j - i
            else:
                break
    return best if best >= 4 else 0        # 助詞などの偶然の一致を重なりとみなさない


LIMITED = ("current_edit", "uncertain")


def scope_result(retention, scope):
    """保持範囲の結果。current_edit と uncertain は、どちらも後続へ持ち越さない（LIMITED）ので互いに ok とする。"""
    if retention in ("undecidable", "either"):
        return "unjudged"
    if retention == "not_general":
        return "over_general" if scope == "general" else "ok"
    if retention in LIMITED:                                    # scope_v3 のラベル
        return "ok" if scope in LIMITED else "over_general" if scope == "general" else "over_task"
    if retention == "task_policy" and scope == "task_policy":
        return "ok"
    if scope in ALLOWED[retention]:                             # v2・v3 は task_policy を表せず uncertain を許容（診断A と同じ）
        return "ok" if retention != "task_policy" else "ok_limited"
    if scope == "general":
        return "over_general"
    if retention == "general":
        return "under_general"
    return "other"


def score(utterance, expected, trace, final_evidence, responded=True):
    """expected: ラベル v2 の期待根拠。trace: LLMInterpreter.trace_evidence。final_evidence: 解釈結果に残った根拠。"""
    used, rows = set(), []
    final = [(e["feature_id"], e["polarity"], e["source_span"], e["scope"]) for e in final_evidence]
    # 1対1対応: 特徴・極性が一致する組を、検証を通ったもの・span の重なりが大きいものから割り当てる
    pairs = []
    for i, x in enumerate(expected):
        for t in trace:
            f, p, sp, _ = _norm(t)
            if f == x["feature_id"] and p == x["polarity"]:
                pairs.append((t["valid"], overlap(utterance, x["span"], sp), -i, -t["index"], i, t))
    match = {}
    for _, ov, _, _, i, t in sorted(pairs, key=lambda q: q[:4], reverse=True):
        if i not in match and t["index"] not in used:
            match[i] = (t, ov)
            used.add(t["index"])
    for i, x in enumerate(expected):
        r = {"expected": x, "outcome": None, "reasons": [], "scope": None, "scope_result": None, "span_overlap": None,
             "raw_index": None}
        if not responded:
            r["outcome"] = "response_error"
        elif i in match:
            t, ov = match[i]
            f, p, sp, sc = _norm(t)
            r.update(raw_index=t["index"], span_overlap=ov, scope=sc, emitted_span=sp)
            if not t["valid"]:
                r.update(outcome="dropped_by_validation", reasons=t["reasons"])
            elif (f, p, sp, sc) in final:
                r.update(outcome="kept", scope_result=scope_result(x["retention"], sc))
            else:
                r.update(outcome="lost_by_path")
        else:
            near = [t for t in trace if t["index"] not in used and overlap(utterance, x["span"], _norm(t)[2]) > 0]
            if near:
                t = max(near, key=lambda t: overlap(utterance, x["span"], _norm(t)[2]))
                used.add(t["index"])
                f, p, sp, sc = _norm(t)
                r.update(outcome="feature_or_polarity_error", raw_index=t["index"], scope=sc, emitted_span=sp,
                         reasons=[k for k, v in (("feature", f != x["feature_id"]), ("polarity", p != x["polarity"])) if v]
                         + (t["reasons"] or []), emitted=[f, p])
            else:
                r["outcome"] = "not_emitted"
        rows.append(r)
    extra = [{"raw": t["raw"], "fate": "kept" if t["valid"] and _norm(t) in final else ("lost_by_path" if t["valid"] else "dropped"),
              "reasons": t["reasons"], "scope": _norm(t)[3]} for t in trace if t["index"] not in used]
    return {"expected": rows, "extra": extra}
