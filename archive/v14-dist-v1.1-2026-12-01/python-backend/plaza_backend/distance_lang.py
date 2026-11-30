"""distance_evidence_v1 の発話の構造化（評価の種類・範囲・確認への回答・続き・撤回）。距離の数値は扱わない（Python が配置から計算）。

- rule_extract: 規則解釈器（モック）用の限定規則 dist-rule-v1。自由な言語理解ではない。
- validate_llm: 実LLM（interp-prompt-v5）の出力の検証。発話に無い引用・未知の値は使わない（理由を残す）。
どちらも同じ形を返す: {"distance_feedback": {...}|None, "scope_answer": {...}|None, "continues_previous": bool,
                        "distance_retract": {...}|None, "distance_notes": [...]}
"""
import re

RULE_VERSION = "dist-rule-v1.1"    # v1.1: 発話中の木の ID（tree-NNN）を参照木として渡す
KINDS = ("too_close", "too_far", "acceptable")
SCOPES = ("this_object", "task", "general", "exception", "unknown")
ANSWERS = ("this_object", "task", "general", "cancel")

TOO_CLOSE = re.compile(r"近すぎ(?!な)")
TOO_FAR = re.compile(r"遠すぎ(?!な)|まだ(木から)?遠い|ちょっと遠い|少し遠い|遠いかな|遠いです")
ACCEPT = re.compile(r"この距離(なら|で|が)(よい|いい|ちょうどいい|大丈夫)|このくらい(が|で)(いい|よい|ちょうどいい)|ちょうどいい|この離れ具合(が|で)(いい|よい)")
SCOPE_WORDS = (("this_object", re.compile(r"このベンチだけ|この物だけ|これだけ")),
               ("task", re.compile(r"(ほか|他)のベンチ(に)?も|今回の(ほか|他)|今回は全部|今回の課題では")),
               ("general", re.compile(r"普段|いつも")),
               ("exception", re.compile(r"点検|今日だけ")))
CANCEL = re.compile(r"わからない|分からない|答えない|どちらでもない|決めない")
RETRACT = re.compile(r"(評価|距離)(は|を)?取り消|さっきの(評価|距離)")


def _scope(text):
    for k, pat in SCOPE_WORDS:
        m = pat.search(text)
        if m:
            return {"kind": k, "source_span": m.group(0)}
    return None


def empty():
    return {"distance_feedback": None, "scope_answer": None, "continues_previous": False, "distance_retract": None, "distance_notes": []}


def rule_extract(text, context=None, edit=None):
    out = empty()
    text = text or ""
    ctx = context or {}
    kind, span = None, None
    for k, pat in (("too_close", TOO_CLOSE), ("too_far", TOO_FAR), ("acceptable", ACCEPT)):
        m = pat.search(text)
        if m:
            kind, span = k, m.group(0)
            break
    if "近すぎな" in text or "近すぎず" in text:
        out["distance_notes"].append("「近すぎない」は距離の条件・否定として扱い、近すぎの評価にしない")
    sc = _scope(text)
    if kind and (ctx.get("pending") or ctx.get("has_presented")):
        tid = re.search(r"tree-\d{3}", text)
        out["distance_feedback"] = {"kind": kind, "source_span": span, "scope": sc or {"kind": "unknown"}, "extractor": RULE_VERSION,
                                    **({"reference_id": tid.group(0)} if tid else {})}
    elif kind:
        out["distance_notes"].append("評価する提示案がないため、距離の評価として記録しない")
    if ctx.get("distance_question") and not kind:
        if sc and sc["kind"] in ANSWERS:
            out["scope_answer"] = {"question_id": ctx["distance_question"]["question_id"], "answer": sc["kind"], "source_span": sc["source_span"]}
        elif CANCEL.search(text):
            out["scope_answer"] = {"question_id": ctx["distance_question"]["question_id"], "answer": "cancel"}
    if "やっぱり" in text and edit and edit.get("action") in ("approach", "retreat"):
        out["continues_previous"] = True
    if RETRACT.search(text):
        out["distance_retract"] = {"latest": True}
    return out


def validate_llm(data, utterance, scene, context=None, extractor="llm"):
    """interp-prompt-v5 の距離の項目を検証する。"""
    out = empty()
    ctx, u = context or {}, utterance or ""
    trees = {o["object_id"] for o in scene["objects"] if o["type_id"] == "tree"}
    fb = data.get("distance_feedback") if isinstance(data, dict) else None
    if isinstance(fb, dict) and fb.get("kind") not in (None, "null"):
        why = []
        if fb.get("kind") not in KINDS:
            why.append("unknown_kind")
        span = str(fb.get("source_span") or "")
        if not span or span not in u:
            why.append("span_not_in_utterance")
        if not (ctx.get("pending") or ctx.get("has_presented")):
            why.append("no_presented_proposal")
        ref = fb.get("reference_id")
        if ref not in (None, "null") and ref not in trees:
            why.append("reference_not_a_tree")
        sc = data.get("distance_scope") if isinstance(data.get("distance_scope"), dict) else {}
        sk = sc.get("kind") if sc.get("kind") in SCOPES else "unknown"
        if sk != "unknown" and (not sc.get("source_span") or str(sc["source_span"]) not in u):
            out["distance_notes"].append(f"範囲 {sk} の引用が発話に無いため、範囲は未確定とする")
            sk = "unknown"
        if why:
            out["distance_notes"].append("距離の評価を使わない: " + "、".join(why))
        else:
            out["distance_feedback"] = {"kind": fb["kind"], "source_span": span, "reference_id": ref if ref in trees else None,
                                        "scope": {"kind": sk, "source_span": sc.get("source_span") if sk != "unknown" else None},
                                        "extractor": extractor}
    ans = data.get("scope_answer") if isinstance(data, dict) else None
    if ans not in (None, "null"):
        if ans in ANSWERS and ctx.get("distance_question"):
            out["scope_answer"] = {"question_id": ctx["distance_question"]["question_id"], "answer": ans}
        else:
            out["distance_notes"].append("範囲の回答を使わない（確認が無い、または未知の値）")
    out["continues_previous"] = bool(data.get("continues_previous")) if isinstance(data, dict) else False
    if isinstance(data, dict) and data.get("distance_retract") is True:
        out["distance_retract"] = {"latest": True}
    return out


def has_content(d):
    return bool(d["distance_feedback"] or d["scope_answer"] or d["distance_retract"])
