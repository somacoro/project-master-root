"""限定した履歴・選択入力の利用制御（hist-ctrl-v1、2026-12-03）。

目的: 今回の判断に適用できないと利用者の言葉から明確に分かる情報（gate.restrictions の R）が、選択入力を通じて
好みの根拠へ戻ることを抑える。原ログ・保存された証拠台帳は変えず、今回の選択用のビューだけを作る。
過去の会話や配置の事実を消すこととは区別する（「過去に 6m へ動かした」事実は残し、「今回も 6m を好む」利用を止める）。

対応範囲（出所を request_id／turn／source_span／statement_id／要求系列で追える範囲だけ）:
- 利用者の発話: R の source_span（一字一句）を〔Rk〕の印に置き換え、内容は input_control.restricted_information に分けて示す（分離）。
  同じ発話の、制限の無い言明の抜き出しと重なる場合は置き換えず、注記だけにする（一般的な希望を消さない。制御は部分的と記録）。
- システムの説明: R の要求（同じ要求系列）への応答の手番に、無効化の注記を足す（距離の数値は事実として残す）。
- これまでの提示案（presented_proposals）: 同じ手番の案に restriction の印を付ける（距離は残す）。
- 状態（b-state）: not_applicable・uncertain の中の R の言明に、利用者の制限の注記を付ける。
未対応・制御不完全として記録するだけのもの（勝手に広く削除しない）:
- 出所の手番が履歴に無い、抜き出しが原文に見つからない、制限の無い言明と重なる
- 後の発話の照応（「さっきの」「前と同じ」など）で、制限付きの情報を指すかもしれないもの
- 追えない手番のシステムの説明に、同じ数値が出るもの
- 要求系列の手番の対応表（turn_map）が無い履歴（古いログ）では、システムの説明・提示案の注記は R の手番の直後だけ
注記・置き換えだけで、確実な忘却や完全な再利用防止を達成したとは主張しない。
"""
import copy
import re

VERSION = "hist-ctrl-v1"
ANAPHORA = re.compile(r"さっきの|前の(?:案|位置|距離|ベンチ)|前と同じ|さっきと同じ|同じくらい|同じように|あの距離|その距離|前回")
NUM = re.compile(r"\d+(?:\.\d+)?")
RULE = ("restricted_information の各項目は、利用者が取り消した・言い直した・対象や期間を限定した・一時的な例外と言った距離の指定です。"
        "そうした指定や案が過去にあったという事実の記録で、今回の距離の好みの根拠には使いません。対話履歴の〔R…〕は、その指定があった箇所です。"
        "システムが出所を追えなかった照応などは制御していません。")


def _span_pos(text, span):
    i = text.find(span) if span else -1
    return (i, i + len(span)) if i >= 0 else None


def _overlap(a, b):
    return a and b and a[0] < b[1] and b[0] < a[1]


def _family_turns(turn_map, r):
    """R の言明と同じ要求系列（無ければ同じ要求）の手番。対応表が無ければ None。"""
    if not turn_map:
        return None
    fam, req = r.get("request_family"), r.get("request_id")
    turns = set()
    for e in turn_map:
        if (fam and e.get("family_id") == fam) or e.get("request_id") == req:
            turns.update(e.get("turns") or [])
    return turns


def control_view(common, state, gate, st, turn_map=None):
    """戻り値 (制御後の common, 制御後の state（state が None なら None）, 記録)。R が無ければ入力をそのまま返す。"""
    log = {"version": VERSION, "restrictions": [], "masked_spans": 0, "annotated_only": 0, "annotated_system_turns": 0,
           "annotated_proposals": 0, "annotated_state_entries": 0, "incomplete": [], "turn_map_available": bool(turn_map)}
    R = gate.get("restrictions") or []
    if not R:
        return common, state, log
    c = copy.deepcopy(common)
    s2 = copy.deepcopy(state) if state is not None else None
    hist = c["dialogue_history"]
    items = {it["statement_id"]: it for it in (st or {}).get("items") or []}
    r_ids = {r["statement_id"] for r in R}
    restricted, sys_marks, prop_marks = [], {}, {}
    rid_of = {}
    for k, r in enumerate(R, 1):
        rid = f"R{k}"
        rid_of[r["statement_id"]] = rid
        entry = {"id": rid, "turn": r["turn"], "user_said": r["source_span"], "value": r["value_text"], "restriction": r["kind_ja"],
                 "user_scope_words": r.get("scope_span"), "about_object": r.get("about_object"), "task": r.get("task"),
                 "status_in_system": r["status"], "why_not_now": r["why_now"]}
        restricted.append(entry)
        rec = {"id": rid, "statement_id": r["statement_id"], "kind": r["kind"], "turn": r["turn"], "mask": None}
        u = next((h for h in hist if h.get("turn") == r["turn"] and h.get("role") == "user"), None)
        if u is None:
            rec["mask"] = "turn_not_in_history"
            log["incomplete"].append({"id": rid, "why": "turn_not_in_history"})
        else:
            pos = _span_pos(u["text"], r["source_span"])
            others = [it["source_span"] for it in items.values() if it.get("observation_id") == r.get("observation_id")
                      and it["statement_id"] not in r_ids]
            if pos is None:
                rec["mask"] = "span_not_found"
                u["text"] = u["text"] + f" 〔{rid}：この発話の制限付きの指定は input_control を参照〕"
                log["annotated_only"] += 1
                log["incomplete"].append({"id": rid, "why": "span_not_found_in_text"})
            elif any(_overlap(pos, _span_pos(u["text"], o)) for o in others):
                rec["mask"] = "overlap_annotated_only"
                u["text"] = u["text"] + f" 〔{rid}：この発話の一部（{r['value_text']}）は制限付き。input_control を参照〕"
                log["annotated_only"] += 1
                log["incomplete"].append({"id": rid, "why": "overlaps_unrestricted_statement"})
            else:
                u["text"] = u["text"][:pos[0]] + f"〔{rid}：制限付きの指定（input_control を参照）〕" + u["text"][pos[1]:]
                rec["mask"] = "masked"
                log["masked_spans"] += 1
        # システムの説明と提示案: 同じ要求系列の手番（対応表があれば）、無ければ R の手番の直後のシステムの手番
        fturns = _family_turns(turn_map, r)
        if fturns is None:
            nxt = next((h for h in hist if h.get("turn", 0) > r["turn"] and h.get("role") in ("system", "user")), None)
            fturns = {nxt["turn"]} if nxt and nxt.get("role") == "system" else set()
            if turn_map is None:
                log["incomplete"].append({"id": rid, "why": "turn_map_missing_only_next_system_turn"})
        for h in hist:
            if h.get("role") == "system" and h.get("turn") in fturns:
                sys_marks.setdefault(h["turn"], []).append(rid)
        for p in c.get("presented_proposals") or []:
            if p.get("description_turn") in fturns:
                prop_marks.setdefault(p["description_turn"], []).append(rid)
        # 撤回した発話そのもの（利用者の取り消しの指示）は残す。照応の検査からも外す
        rturns = set()
        if r.get("retracted_by_request"):
            rturns = {t for e in (turn_map or []) if e.get("request_id") == r["retracted_by_request"] for t in (e.get("turns") or [])}
            rec["retraction_utterance_turns"] = sorted(rturns)
        # 追えないもの（記録だけ）: 後の照応、追えない手番のシステムの説明に同じ数値
        nums = set(NUM.findall(r["value_text"]))
        for h in hist:
            if h.get("turn", 0) <= r["turn"] or h.get("turn") in fturns or h.get("turn") in rturns:
                continue
            if h.get("role") == "user" and ANAPHORA.search(h.get("text") or ""):
                log["incomplete"].append({"id": rid, "why": "possible_anaphora_not_traced", "turn": h["turn"]})
            if h.get("role") == "system" and nums and any(re.search(rf"(?<![\d.]){re.escape(n)}(?:\.0)?m", h.get("text") or "") for n in nums):
                log["incomplete"].append({"id": rid, "why": "value_echo_outside_traced_turns", "turn": h["turn"]})
        log["restrictions"].append(rec)
    for h in hist:
        if h.get("role") == "system" and h.get("turn") in sys_marks:
            ids = "・".join(dict.fromkeys(sys_marks[h["turn"]]))
            h["text"] = h["text"] + f" 〔{ids} の要求への応答。ここの距離は事実の記録で、今回の距離の好みの根拠にはしない〕"
            log["annotated_system_turns"] += 1
    for p in c.get("presented_proposals") or []:
        if p.get("description_turn") in prop_marks:
            p["restriction"] = {"ids": list(dict.fromkeys(prop_marks[p["description_turn"]])),
                                "note": "制限付きの要求への案（距離は事実。今回の好みの根拠にしない）"}
            log["annotated_proposals"] += 1
    if s2 is not None:
        for sec in ("not_applicable", "uncertain"):
            for x in s2.get(sec) or []:
                sid = x.get("id")
                if sid in rid_of:
                    x["user_restriction"] = {"id": rid_of[sid], "restriction": items.get(sid, {}).get("status") and
                                             next(r["kind_ja"] for r in R if r["statement_id"] == sid),
                                             "control": "利用者が明示した制限。今回の距離の好みの根拠にしない"}
                    log["annotated_state_entries"] += 1
    c["input_control"] = {"version": VERSION, "rule": RULE, "restricted_information": restricted}
    return c, s2, log
