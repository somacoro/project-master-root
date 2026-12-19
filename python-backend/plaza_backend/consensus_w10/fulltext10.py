"""公開の原発話全文への追加解釈（取得経路 ③ R2F_full_text。pw-fulltext-lex-v1、開発版・未採用）。

I′ の構造化結果（①）と、I′ が切り出した根拠部分への追加解釈（②）は、I′ の出力がある発話でしか使えない。ここでは公開の原発話そのものを、語の類型の規則で読む。
発話 ID・人物・人工例の識別子は見ない。個別の例文専用の分岐は置かない。読めるのは次の類型だけで、当たらないものは作らない（補わない）。

  1. widen_to_clauses … I′ の根拠部分を、原発話の中で節の境界（、。）まで広げる（根拠部分の切り方で落ちた語を拾うための読み。別の節の語は拾わない）
  2. read_utterance   … 技術失敗で I′ の解釈がない発話から、次を読む
       数量と最低の語（以上・少なくとも・最低）を伴う句 → 項目と範囲の手がかりが同じ節にある時だけ、最低水準（保つ・残す・ほしい等）か、今回の数量の依頼（〜にしてほしい）
       「（対象）を…移すなら」 → 移動する場合の条件（移動の依頼ではない。使えない移動の記録として保持）
     数だけで最低の語のない句（観察の報告「9席なので」など）は読まない。範囲の手がかりがなければ、範囲は「述べていない」と記録する（敷地全体・中央に補わない）
  3. apply_policy     … 「移すなら」を含む文の中の記録は、条件がどこまで掛かるかが文面から決まらない。狭い読み（条件は直後の節だけ）と広い読み（文全体）を両方記録し、
       同じ人物の同等の希望が別の発話で独立に成立している時だけ、再言及として適用する。成立していなければ保留する（条件付きの希望を無条件の希望に変換しない）
反応（賛成・不賛成）は読まない。技術失敗の発話の解釈の状態は technical_failure のまま変えない。
"""
import re
import unicodedata

from ..consensus_w2 import extract2 as X2
from ..consensus_w2 import wishset2 as W2
from ..consensus_w7 import move7 as M7

FULLTEXT_VERSION = "pw-fulltext-lex-v1"
R2F = "R2F_full_text"
RX_Q = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(席|人|台|m²|㎡|m2|平米|平方メートル)")
RX_MIN_AFTER = re.compile(r"^\s*以上")
RX_MIN_BEFORE = re.compile(r"(?:少なくとも|最低(?:でも)?)\s*$")
RX_REQUEST = re.compile(r"にしてほしい|してほしい|にしてください|してください|お願い")
RX_KEEP = re.compile(r"保ち|保つ|保って|残し|残す|残して|維持")
RX_WISH = re.compile(r"ほしい|欲しい|したい|確保|設け")
RX_COND_MOVE = re.compile(r"(?P<obj>[^、。]*?ベンチ[^、。をは]{0,12}?)(?:を|は)(?P<mid>[^、。]*?)(?:移す|移動する|動かす)(?:なら|のであれば|場合|とき)")
RX_TREE = re.compile(r"木の(?:近く|そば|下|陰|かげ)|木陰|木かげ")
AREA_UNITS = ("m²", "㎡", "m2", "平米", "平方メートル")
SCOPE_EACH = re.compile(r"(?:東西|東側と西側|西側と東側|東と西|西と東)[^、。\d]{0,10}?(?:それぞれ|ずつ)")
SCOPE_SITE = re.compile(r"広場全体|敷地全体|全体|合計|全部で")
SCOPE_LABEL = re.compile(r"(東|西|南|北)(?:側|の方)?|中央|真ん中")


def _nfkc(s):
    return unicodedata.normalize("NFKC", s or "")


def widen_to_clauses(text, span):
    """根拠部分を、原発話の中で節の境界（、。）まで広げた文。原発話に見つからなければ根拠部分をそのまま返す。"""
    if not text or not span:
        return span
    i = text.find(span)
    if i < 0:
        return span
    j = i + len(span)
    a = max(text.rfind("、", 0, i), text.rfind("。", 0, i)) + 1
    ends = [k for k in (text.find("、", j), text.find("。", j)) if k >= 0]
    b = min(ends) if ends else len(text)
    if j > 0 and text[j - 1] in "、。":          # 根拠部分が句読点で終わっていれば、そこを境界にする
        b = j
    return text[a:b]


def _sentences(text):
    out, a = [], 0
    for m in re.finditer(r"。", text):
        out.append((a, m.end()))
        a = m.end()
    if a < len(text):
        out.append((a, len(text)))
    return [(a, b) for a, b in out if text[a:b].strip()]


def _clause_bounds(text, a, b, pos):
    """文 [a, b) の中で、位置 pos を含む節（、で区切る）の範囲。"""
    s = max(text.rfind("、", a, pos) + 1, a)
    e = text.find("、", pos, b)
    return s, (e if e >= 0 else b)


def _scope_cue(window):
    """手がかりの文から範囲を読む。数に最も近い（最後の）手がかりを採る。戻り値: None（述べていない）／{"kind": "site"}／{"kind": "label", "label"}／{"kind": "each", "labels"}。"""
    hits = []
    masked = window
    for m in SCOPE_EACH.finditer(window):
        hits.append((m.start(), {"kind": "each", "labels": ["東", "西"], "matched": m.group(0)}))
        masked = masked[:m.start()] + "＿" * (m.end() - m.start()) + masked[m.end():]
    for m in SCOPE_SITE.finditer(masked):
        hits.append((m.start(), {"kind": "site", "matched": m.group(0)}))
    for m in SCOPE_LABEL.finditer(masked):
        lab = m.group(1) or "中央"
        hits.append((m.start(), {"kind": "label", "label": lab, "matched": m.group(0)}))
    if not hits:
        return None
    return sorted(hits, key=lambda t: t[0])[-1][1]


def _item_of(unit, window):
    if unit in ("席", "人"):
        return "rest_seats" if RX_TREE.search(window) else "seats"
    if unit == "台":
        return "bench_count"
    if "芝生" in window and not re.search(r"イベント|催し", window):
        return "lawn_area"
    if re.search(r"イベント|催し", window):
        return "event_area"
    return None


def _resolve(X, label, item):
    return X2.resolve_scope(X.geo, X.regions, label, item)


def read_utterance(text, person, uid, base, X, spec=None, state=None):
    """公開の原発話全文から、数量と最低の語を伴う句と、移動する場合の条件を読む。戻り値: {events, conditional, skipped, version}。events の各件は acquired_by=R2F と、読みの根拠（fulltext）を持つ。"""
    t = text or ""
    events, skipped, cond_all = [], [], []
    common = lambda span: {"span": span, "person": person, "utterance_id": uid, "base_proposal_id": base, "rule": FULLTEXT_VERSION, "extractor": FULLTEXT_VERSION, "acquired_by": R2F}  # noqa: E731
    for si, (a, b) in enumerate(_sentences(t)):
        sent = t[a:b]
        cm = RX_COND_MOVE.search(sent)
        cond = None
        if cm:
            c_end = a + cm.end()
            ns, ne = _clause_bounds(t, a, b, min(c_end + 1, b - 1)) if c_end < b - 1 else (c_end, c_end)
            narrow = (ns, ne) if ns >= c_end else (c_end, c_end)
            obj = cm.group("obj").strip()
            res = M7.resolve_object(spec, state, obj) if (spec is not None and state is not None) else {"unique": False, "how": "no_public_layout_given"}
            span_c = t[a + cm.start():narrow[1]]
            dest = M7.destination_of({"scope": {"text": None, "labels": []}, "span": span_c})
            cond = {"sentence_index": si, "object_text": obj, "resolution": res, "narrow_clause": t[narrow[0]:narrow[1]].strip("、"), "narrow_range": list(narrow), "span": span_c}
            cond_all.append(cond)
            events.append(dict(common(span_c), kind="op_goal", goal_type="object_move", valid={"scope": "this_turn", "from_proposal": base},
                               target={"item": None, "scope": None, "object_id_text": obj, "object_id": res.get("object_id")}, direction=None,
                               move={"resolution": res, "destination": dest, "conditional": True}, usable=False, magnitude="unresolved",
                               unresolved_parts=sorted(set(["conditional_on_move"] + ([] if res.get("unique") else ["object_not_uniquely_resolved"]))),
                               needs_clarification="移す場合の条件として述べられた（移動の依頼ではない。保持するだけ）",
                               fulltext={"sentence_index": si, "type": "conditional_move", "narrow_clause": cond["narrow_clause"]}))
        prev_end = a
        for m in RX_Q.finditer(sent):
            qs, qe = a + m.start(), a + m.end()
            cs, ce = _clause_bounds(t, a, b, qs)
            m_after = RX_MIN_AFTER.match(t[qe:ce])
            is_min = bool(m_after or RX_MIN_BEFORE.search(t[cs:qs]))
            w0 = max(cs, prev_end)
            while w0 < qs and t[w0] in "とや・、 ":      # 並列の助詞・読点は句の先頭に含めない
                w0 += 1
            window, after = t[w0:qs], t[qe:ce]
            prev_end = qe + (m_after.end() if m_after else 0)      # 「以上」は前の句に含める
            value, unit = float(m.group(1).replace(",", "")), m.group(2)
            if not is_min:
                skipped.append({"sentence_index": si, "text": t[w0:qe], "reason": "最低の語（以上・少なくとも・最低）がない数（観察の報告など。読まない）"})
                continue
            item = _item_of(unit, window)
            if item is None:
                skipped.append({"sentence_index": si, "text": t[w0:qe], "reason": "項目の手がかりが同じ節にない（補わない）"})
                continue
            cue = _scope_cue(window)
            how = "request" if RX_REQUEST.search(after) else "keep" if RX_KEEP.search(after) else "wish" if RX_WISH.search(after) else None
            if how is None:
                skipped.append({"sentence_index": si, "text": t[w0:ce], "reason": "依頼・保持・希望の語が同じ節にない（補わない）"})
                continue
            in_narrow = bool(cond and cond["narrow_range"][0] <= qs < cond["narrow_range"][1])
            meta = {"sentence_index": si, "type": how, "cue_window": window, "scope_cue": cue, "scope_stated": cue is not None, "in_conditional_sentence": bool(cond and qs >= a + cm.end()),
                    "cond_scope": None if not (cond and qs >= a + cm.end()) else {"narrow": in_narrow, "wide": True}}
            span_q = t[w0:ce]
            v = int(value) if abs(value - int(value)) < 1e-9 and unit not in AREA_UNITS else value
            labels = cue["labels"] if cue and cue["kind"] == "each" else [cue["label"]] if cue and cue["kind"] == "label" else [None]
            u = "m2" if unit in AREA_UNITS else unit
            for lab in labels:
                sc = _resolve(X, lab, item) if lab else None
                if sc is not None and sc.get("kind") == "unresolved":
                    skipped.append({"sentence_index": si, "text": span_q, "reason": f"範囲『{lab}』が未確定（水準にしない）"})
                    continue
                grp = {"group": {"id": f"{uid}:each:{'|'.join(labels)}", "logic": "each", "labels": labels}} if len(labels) > 1 else {}
                if how == "request" and u != "m2":
                    events.append(dict(common(span_q), kind="op_goal", valid={"scope": "this_turn", "from_proposal": base}, target=dict({"item": item, "scope": sc}, **grp), direction="+",
                                       goal_type="quantity", quantity={"item": item, "unit": unit, "value": v, "mode": "total", "scope": sc, "direction": "+", "usable": True}, usable=True,
                                       magnitude="stated", confirmed_parts={"value": v, "unit": unit, "mode": "total", "direction": "+"}, needs_clarification=None, unresolved_parts=[], fulltext=meta))
                else:
                    events.append(dict(common(span_q), kind="level_goal", valid={"scope": "persistent", "from_proposal": base}, target=dict({"item": item, "scope": sc}, **grp),
                                       level={"bound": "min", "value": v, "unit": u, "source": "full_text_quantity_with_min_word"}, not_inferred=["sufficiency（追加の利益の上限）", "importance（重要度）"], fulltext=meta))
    return {"events": events, "conditional": cond_all, "skipped": skipped, "version": FULLTEXT_VERSION}


def _established(store, person, item, scope_key, value):
    """同じ人物の同等の希望（同じ項目・範囲・数）が、別の発話で独立に成立しているか。戻り値: 成立していれば根拠の一覧、なければ空。"""
    ps = store.p[person]
    out = []
    for e in ps.lists.get("levels", []):
        t = e.get("target") or {}
        if e.get("status") == "active" and (t.get("item"), W2.scope_key(t.get("scope"))) == (item, scope_key) and abs(e["level"]["value"] - value) < 1e-9:
            out.append({"record": "level", "utterance_id": e.get("utterance_id"), "bound": e["level"]["bound"]})
    for e in ps.evidence:
        t = e.get("target") or {}
        if e.get("kind") == "wish" and (t.get("item"), W2.scope_key(t.get("scope"))) == (item, scope_key) and (e.get("quantity_stated") or {}).get("value") == value:
            out.append({"record": "wish_with_stated_quantity", "utterance_id": e.get("utterance_id")})
        if e.get("kind") == "op_goal" and e.get("goal_type") == "quantity" and (t.get("item"), W2.scope_key(t.get("scope"))) == (item, scope_key) \
                and (e.get("quantity") or {}).get("mode") == "total" and (e.get("quantity") or {}).get("value") == value and e.get("acquired_by") != R2F:
            out.append({"record": "earlier_op_goal", "utterance_id": e.get("utterance_id")})
    return out


def _same_item_other_scope(store, person, item, scope_key, value):
    ps = store.p[person]
    out = []
    for e in ps.lists.get("levels", []):
        t = e.get("target") or {}
        sk = W2.scope_key(t.get("scope"))
        if e.get("status") == "active" and t.get("item") == item and sk != scope_key and abs(e["level"]["value"] - value) < 1e-9:
            out.append({"record": "level", "scope_key": sk, "utterance_id": e.get("utterance_id")})
    for (it, sk), w in ps.wishes.items():
        if it == item and sk != scope_key and w.get("status") == "active":
            out.append({"record": "wish", "scope_key": sk, "utterance_ids": list(w.get("utterance_ids") or [])})
    return out


def apply_policy(store, person, events):
    """read_utterance の各イベントを、適用する／再言及として適用する／保留する に分ける。戻り値: [{event, action, reason, established, other_scope}]。"""
    out = []
    for e in events:
        ft = e.get("fulltext") or {}
        if ft.get("type") == "conditional_move":
            out.append({"event": e, "action": "apply", "reason": "移動する場合の条件（使えない移動の記録として保持。移動の依頼にしない）"})
            continue
        t = e["target"]
        sk = W2.scope_key(t.get("scope"))
        value = e["level"]["value"] if e["kind"] == "level_goal" else e["quantity"]["value"]
        est = _established(store, person, t["item"], sk, value)
        other = _same_item_other_scope(store, person, t["item"], sk, value)
        if not ft.get("in_conditional_sentence"):
            out.append({"event": e, "action": "apply", "reason": "条件の語のない文の句", "established": est, "other_scope": other})
        elif est:
            out.append({"event": e, "action": "apply_restated", "reason": "「移すなら」を含む文の句。同じ人物の同等の希望が別の発話で独立に成立しているので、再言及として適用する", "established": est, "other_scope": other})
        else:
            out.append({"event": e, "action": "hold", "reason": "「移すなら」を含む文の句で、条件の掛かる範囲が文面から決まらない。独立に成立した同等の希望がないので保留する（無条件の希望に変換しない）",
                        "established": est, "other_scope": other})
    return out
