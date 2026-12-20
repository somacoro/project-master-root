"""支援側への I′ の結果の受け渡し（pw-support-v15、開発版・未採用）。

v14 の runner14 は応答のない発話・形式不正の発話を支援側に渡さず（outs から除く）、v14 の支援側（make_support）はその発話を {"evidence": []}（正常な空の根拠）にしていた。
ここでは I′ の記録（runner の s["iprime"][発話ID] = {raw, status, error}）を次の 7 種類に分け、技術失敗を pipeline15 の failures に渡す。
  empty_evidence（正常な空の根拠）／structured（根拠あり）／partial_missing・unsupported・held はイベント変換の後に route15 で分かる種類（ここでは structured に含める）／
  format_invalid（形式不正）／no_response（応答なし）／technical_failure（通信の失敗・課金不明など）／not_attempted（記録がない＝送っていない）
"""
import json

from ..consensus_w5 import iprime3 as I3

SUPPORT15_VERSION = "pw-support-v15"
FAIL_KINDS = ("format_invalid", "no_response", "technical_failure", "not_attempted")


def classify_entry(entry):
    """I′ の記録 1 件の分類。戻り値: (種類, 解析済みの出力 or None, 詳細)。"""
    if entry is None:
        return "not_attempted", None, "I′ の記録がない（送っていない）"
    raw, err, st = entry.get("raw"), entry.get("error"), entry.get("status")
    if raw is None:
        kind = err.get("kind") if isinstance(err, dict) else None
        detail = err.get("detail") if isinstance(err, dict) else (str(err) if err else st)
        return ("no_response" if kind in (None, "no_response") else "technical_failure"), None, detail
    parsed, perr = I3.parse(raw) if not err else (None, err)
    if perr is not None:
        k = (perr or {}).get("kind") if isinstance(perr, dict) else None
        return ("no_response" if k == "no_response" else "format_invalid"), None, (perr or {}).get("detail") if isinstance(perr, dict) else str(perr)
    if not (parsed.get("evidence") or []):
        return "empty_evidence", parsed, None
    return "structured", parsed, None


def split_outputs(iprime_records, utterance_ids):
    """戻り値: (raw_outputs, failures, 分類の表)。技術失敗は空の根拠にしない。"""
    outs, fails, table = {}, {}, {}
    for uid in utterance_ids:
        kind, parsed, detail = classify_entry(iprime_records.get(uid))
        table[uid] = kind
        if kind in FAIL_KINDS:
            fails[uid] = {"kind": kind, "detail": detail, "status": "technical_failure"}
        else:
            outs[uid] = parsed
    return outs, fails, table


def summarize(table):
    out = {}
    for k in table.values():
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))


def dumps(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True)


ITEM_KEYS15 = tuple(k for k in I3.EMPTY if k not in ("evidence_id", "note"))


def field_gaps(raw_text):
    """応答の根拠の各件に、出力の形の欄が欠けていないか（事後追加 PH15-12）。I3.parse は欠けた欄を既定値で受けるので、分類とは別に記録する。
    戻り値: {n_items, n_items_with_gaps, gaps: [{index, missing}]}（JSON でない時は None）。分類（classify_entry）の種類は変えない。"""
    if raw_text is None:
        return None
    try:
        obj = json.loads(raw_text)
    except (ValueError, TypeError):
        return None
    ev = obj.get("evidence") if isinstance(obj, dict) else None
    if not isinstance(ev, list):
        return None
    gaps = []
    for i, it in enumerate(ev):
        if isinstance(it, dict):
            miss = [k for k in ITEM_KEYS15 if k not in it]
            if miss:
                gaps.append({"index": i, "missing": miss})
    return {"n_items": len(ev), "n_items_with_gaps": len(gaps), "gaps": gaps}
