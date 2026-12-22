"""公開発話だけからの独立評価（pw-evaluate-v23、開発版・未採用。評価側だけで使う）。支援側の解釈・記録・重み・採点は読まない（nonimprovement23 だけは、評価の後の切り分け用に採点表を読む。区分・分母には使わない）。evaluate22 は変えない。

evaluate22 からの差:
  1. 公開で明示された数量条件を、希望の行とは別に、条件そのものの列として持つ（conditions23）。最初の根拠の発話 ID と、数量なしの再言及・同じ数量の言い直しの ID を分け、数量の変更・取り下げ・不要の表明・今回限りの期限切れを履歴に残す。
     条件は自分の範囲を保つ（後の発話が同じ項目を別の範囲で述べても、条件を見失わない）。下限と上限は、両立する時は併存する
  2. 配置のない試行でも、基準案で既に満たしていた条件の存在を残し、結果を『次案なしのため判定不能』にする。『該当する条件なし』（適用対象が 0 件）とは別の区分にする
  3. 『優先だけの撤回』を、希望そのものの取り下げと分ける。優先の表明だけを無効にし、希望と数量条件は残す（priority_withdrawals23）
  4. 継続の優先の後の『今回だけ』の逆向きは、今回の例外として読み、期限が過ぎた後は継続の優先に戻す（evaluate18 は同じ対の後の発話で置き換えたままにしていた）。印のない逆向きは、これまでどおり読みが決まらない印を付ける
  5. 有効案では、改善候補の有無に関係なく、重点と全ての公開の希望の物理量の変化を保存する
  6. 観測できた明示反応の合意と、技術的な完遂を別々に集計する（completion23）
"""
import copy
import re

from ..consensus_w18 import evaluate18 as E18
from ..consensus_w20 import evaluate20 as E20
from ..consensus_w21 import accept21 as A21
from ..consensus_w21 import evaluate21 as E21
from ..consensus_w22 import evaluate22 as EV22
from . import EVALUATE23_VERSION
from . import link23 as LK

EPS = 1e-9
rn = LK.rn
_END = r"(?:取り消|取消|取り下げ|撤回|なしに|なしで|やめ|しなくて(?:も)?(?:いい|よい|大丈夫|かまわ))"
RX_PRI_WD23 = re.compile(r"(?:優先|重視)(?:順位|度)?(?:する|して(?:ほしい|もらう|ください)?|したい|の|で)?(?:と(?:いう|いった|言った|の))?(?:話|件|お願い|希望|依頼|こと|発言|表明)?(?:は|を|も)?、?(?:いったん|もう|一度|やはり|やっぱり)?" + _END
                         + r"|(?:取り消|取り下げ|撤回)(?:し|す|す?る|たい)[^。、]{0,8}?(?:優先|重視)")
RX_UNIQ_WORD23 = re.compile(r"一番|いちばん|何より|特に|最も")
COND_RESULT23 = {"kept": "維持", "lost": "喪失", "unmeasurable": "測定不能", "no_next_proposal": "次案なしのため判定不能"}


def _clause_span(sent, m):
    a = sent.rfind("、", 0, m.start()) + 1
    b = sent.find("、", m.end())
    return a, (len(sent) if b < 0 else b + 1)


def priority_withdrawal_clauses23(text):
    """優先だけの撤回の節と、それを除いた文。戻り値: (残りの文, [{clause, items}])。items は節の中の項目（優先の対なら 2 つ）。"""
    out, found = [], []
    for sent in re.split(r"(?<=[。！!？?])", E18._n(text or "")):
        m = RX_PRI_WD23.search(sent)
        while m:
            a, b = _clause_span(sent, m)
            cl = sent[a:b]
            pr = E18.RX_PAIR.search(cl) or re.search(r"(?P<b>[^、。]{1,18}?)より(?:も)?(?P<a>[^、。]{1,18}?)(?:を|の方を|のほうを)?優先", cl)
            if pr:
                its = [x[0] for x in (E18.word_target(pr.group("a")), E18.word_target(pr.group("b"))) if x]
            else:
                tg = E18.word_target(cl)
                its = [tg[0]] if tg else []
            found.append({"clause": cl.strip("、"), "items": its, "pair": bool(pr) and len(its) == 2})
            sent = sent[:a] + sent[b:]
            m = RX_PRI_WD23.search(sent)
        out.append(sent)
    return "".join(out), found


def _drop_pair(text, a, b):
    """優先の対（a を b より優先）の節だけを文から除く。"""
    def f(m):
        x, y = E18.word_target(m.group("a")), E18.word_target(m.group("b"))
        return "" if x and y and x[0] == a and y[0] == b else m.group(0)
    return E18.RX_PAIR.sub(f, text)


def _drop_unique(text, item):
    def f(m):
        tg = E18.word_target(m.group("w") or m.group("w2") or "")
        return RX_UNIQ_WORD23.sub("", m.group(0)) if tg and tg[0] == item else m.group(0)
    return E18.RX_UNIQUE.sub(f, text)


def _priorities(u):
    t = E18._n(u["text"])
    v = "this_turn" if E18.RX_THIS.search(t) else "persistent" if E18.RX_PERSIST.search(t) else "unknown"
    out = []
    for m in E18.RX_PAIR.finditer(t):
        x, y = E18.word_target(m.group("a")), E18.word_target(m.group("b"))
        if x and y and x[0] != y[0]:
            out.append({"kind": "pair", "a": x[0], "b": y[0], "utterance_id": u["utterance_id"], "round": rn(u["round"]), "validity": v})
    for m in E18.RX_UNIQUE.finditer(t):
        tg = E18.word_target(m.group("w") or m.group("w2") or "")
        if tg:
            out.append({"kind": "unique", "a": tg[0], "b": None, "utterance_id": u["utterance_id"], "round": rn(u["round"]), "validity": v})
    return out


def prepare_texts23(utterances, person, step_round, attempt_log):
    """本人の発話から、優先だけの撤回と、期限の過ぎた『今回だけ』の例外を反映した文を作る。戻り値: (発話の列, 撤回の記録, 例外の記録)。他者の発話は変えない。"""
    us = [dict(u, text=EV22.drop_mentions22(u["text"])[0]) for u in utterances if u.get("text")]
    mine = sorted((u for u in us if u["person"] == person and rn(u["round"]) <= step_round), key=lambda u: rn(u["round"]))
    wd, exc = [], []
    for i, u in enumerate(mine):
        rest, found = priority_withdrawal_clauses23(u["text"])
        u["text"] = rest
        for f in found:
            pri = [dict(p, idx=j) for j, x in enumerate(mine[:i + 1]) for p in _priorities(x)]
            if f["pair"]:
                hit = [p for p in pri if p["kind"] == "pair" and (p["a"], p["b"]) == (f["items"][0], f["items"][1])]
            elif f["items"]:
                hit = [p for p in pri if p["a"] == f["items"][0]]
            else:
                hit = pri if len({(p["kind"], p["a"], p["b"]) for p in pri}) == 1 else []
            st = "applied" if hit else ("no_active_priority" if not pri or f["items"] else "target_unresolved（対象の優先が一つに決まらない。どれも消さない）")
            for p in hit:
                x = mine[p["idx"]]
                x["text"] = _drop_pair(x["text"], p["a"], p["b"]) if p["kind"] == "pair" else _drop_unique(x["text"], p["a"])
            wd.append({"utterance_id": u["utterance_id"], "clause": f["clause"], "items": f["items"], "status": st, "affects": [{k: p[k] for k in ("kind", "a", "b", "utterance_id", "validity")} for p in hit], "wish_kept": True})
    w0 = E21.window21(attempt_log, step_round)
    pers = [p for u in mine for p in _priorities(u) if p["kind"] == "pair" and p["validity"] == "persistent"]
    for u in mine:
        for p in _priorities(u):
            if p["kind"] != "pair" or p["validity"] != "this_turn":
                continue
            base = [q for q in pers if q["round"] < p["round"] and {q["a"], q["b"]} == {p["a"], p["b"]}]
            if not base:
                continue
            expired = p["round"] < w0
            exc.append({"utterance_id": u["utterance_id"], "prefer": p["a"], "over": p["b"], "persistent_from": base[-1]["utterance_id"], "opposite": base[-1]["a"] == p["b"], "expired": expired})
            if expired:                                            # 今回だけの例外の期限が過ぎた: 継続の優先を読み直す（同じ対の後の表明として置き換えたままにしない）
                u["text"] = _drop_pair(u["text"], p["a"], p["b"])
    return [u for u in us if u["text"].strip("、。 ")] + [u for u in us if not u["text"].strip("、。 ")], wd, exc


# ------------------------------------------------------------------------------------ 公開で明示された条件
def conditions23(texts, person, step_round, attempt_log):
    """公開で明示された数量条件の一覧（有効・終了の履歴つき）。texts は prepare_texts23 の文。戻り値: [条件]。条件の ID は最初の根拠の発話から作り、再言及では変えない。"""
    w0 = E21.window21(attempt_log, step_round)
    cs, n = [], {}

    def end(c, why, u):
        c["status"], c["ended_by"] = why, {"utterance_id": u["utterance_id"], "round": rn(u["round"])}
    for u in sorted((x for x in texts if x["person"] == person and rn(x["round"]) <= step_round), key=lambda x: rn(x["round"])):
        t = E18._n(u["text"])
        for m in E18.RX_WITHDRAW.finditer(t):
            tg = E18.word_target(m.group("w"))
            for c in cs:
                if tg and c["status"] == "active" and c["item"] == tg[0]:
                    end(c, "withdrawn", u)
        for sent in re.split(r"[。！!？?]", t):
            if sent and E18.RX_NOT_REQUIRED.search(sent):
                tg = E18.word_target(sent)
                for c in cs:
                    if tg and c["status"] == "active" and c["item"] == tg[0]:
                        end(c, "not_required", u)
        valid = "this_turn" if E18.RX_THIS.search(t) else "persistent" if E18.RX_PERSIST.search(t) else "unknown"
        for w in E18.wishes_of(t):
            q, sc = w.get("quantity"), w.get("scope")
            same = [c for c in cs if c["status"] == "active" and c["item"] == w["item"]]
            guard = E20.guard_of(w, t)[0] if q else []
            if not q or not q.get("bound") or guard:
                for c in same:
                    if sc in (None, c["scope"]):
                        c["restated_by"].append({"utterance_id": u["utterance_id"], "round": rn(u["round"]), "how": "数量なしの再言及" if not q else "水準として当てない数量" if guard else "上下限の語のない数量"})
                continue
            v, b = q["value"], q["bound"]
            eq = [c for c in same if (c["scope"], c["bound"], c["value"]) == (sc, b, v)]
            if eq:
                eq[0]["restated_by"].append({"utterance_id": u["utterance_id"], "round": rn(u["round"]), "how": "同じ数量の言い直し"})
                continue
            prev = None
            for c in same:
                compat = {c["bound"], b} == {"min", "max"} and (c["value"] <= v if c["bound"] == "min" else v <= c["value"])
                if c["scope"] == sc and not compat:
                    end(c, "changed", u)
                    prev = c["condition_id"]
            key = f"{person}:{u['utterance_id']}:{w['item']}:{sc or 'site'}"
            n[key] = n.get(key, 0) + 1
            cs.append({"condition_id": key + (f":{n[key]}" if n[key] > 1 else ""), "person": person, "item": w["item"], "scope": sc, "bound": b, "value": v, "unit": q.get("unit"), "validity": valid, "source_utterance_id": u["utterance_id"], "source_round": rn(u["round"]),
                       "restated_by": [], "replaces": prev, "status": "active", "ended_by": None})
    for c in cs:
        if c["status"] == "active" and c["validity"] == "this_turn" and c["source_round"] < w0:
            c["status"], c["ended_by"] = "expired_this_turn", {"from_round": w0}
    return cs


def focus23(utterances, person, step_round, attempt_log):
    raw = [u for u in utterances if u.get("text")]
    mentions = [{"utterance_id": u["utterance_id"], "n_clauses": len(d)} for u in raw if u["person"] == person and rn(u["round"]) <= step_round for _, d in [EV22.drop_mentions22(u["text"])] if d]
    texts, wd, exc = prepare_texts23(raw, person, step_round, attempt_log)
    fp = E21.focus_public21(texts, person, step_round, attempt_log)
    rv = EV22.reversals22(texts, person, step_round, attempt_log)
    live_exc = [x for x in exc if x["opposite"] and not x["expired"]]
    for r in rv["rows"]:
        if r["kind"] == "unmarked_reversal" and any(x["utterance_id"] == r["utterance_id"] for x in live_exc):
            r["kind"] = "this_turn_exception_over_persistent"
    unset = [r for r in rv["rows"] if r["live"] and r["kind"] in ("unmarked_reversal", "this_turn_exception_over_persistent")]
    rv = dict(rv, reading_unsettled=bool(unset), why=rv["why"] if any(r["kind"] == "unmarked_reversal" for r in unset) else ("継続の優先と逆向きの『今回だけ』の優先。評価側は今回の例外と読む。支援側は打ち消し合う（扱いの一致は求めない）" if unset else None))
    return dict(fp, version=EVALUATE23_VERSION, evaluate21_version=fp.get("version"), reversal22=rv, mentions22=mentions, priority_withdrawals23=wd, exceptions23=exc, conditions23=conditions23(texts, person, step_round, attempt_log), explicit22={})


def _met(v, c):
    return EV22._met(v, c)


def wish_effect23(measure, base, nxt, w):
    """公開の希望 1 つの変化。配置のない試行は no_next_proposal（基準案の値は残す）。"""
    r = EV22.wish_effect22(measure, base, nxt, dict(w, explicit_condition=None))
    if r["result"] == "no_layout":
        r = dict(r, result="no_next_proposal")
    return r


def wishes23(fp, step_round):
    """本人の有効な公開の希望。条件は別の列（condition_ids で結ぶ）。"""
    act = [c for c in fp["conditions23"] if c["status"] == "active"]
    return [dict({k: w[k] for k in ("utterance_id", "round", "item", "scope", "direction", "relation", "validity", "quantity_not_used")}, condition_ids=[c["condition_id"] for c in act if c["item"] == w["item"] and (w["scope"] in (None, c["scope"]))])
            for w in EV22.public_wishes22(fp, step_round)]


def condition_effects23(measure, fp, base, nxt):
    """有効な条件ごとの、基準案での充足と次案での維持。適用対象（基準案で満たしていた条件）かどうかを分ける。"""
    out = []
    for c in fp["conditions23"]:
        if c["status"] != "active":
            continue
        vb = measure(base, c["item"], c["scope"])
        vn = measure(nxt, c["item"], c["scope"]) if nxt is not None else None
        mb, mn = _met(vb, c), _met(vn, c)
        res = None
        if mb:
            res = "no_next_proposal" if nxt is None else "unmeasurable" if mn is None else "kept" if mn else "lost"
        out.append({**{k: c[k] for k in ("condition_id", "person", "item", "scope", "bound", "value", "unit", "validity", "source_utterance_id")}, "restated_by": [x["utterance_id"] for x in c["restated_by"]], "value_base": vb, "value_next": vn, "met_base": mb, "met_next": mn,
                    "applies": bool(mb), "result": res, "newly_met": (mb is False and mn is True) if nxt is not None else None})
    return out


def _cond_status(rows):
    ap = [r for r in rows if r["applies"]]
    if not rows:
        return "条件の表明なし（適用対象 0 件）"
    if not ap:
        return "条件はあるが、基準案で満たしているものがない（適用対象 0 件）"
    if all(r["result"] == "no_next_proposal" for r in ap):
        return f"適用対象 {len(ap)} 件。次案なしのため判定不能"
    return f"適用対象 {len(ap)} 件"


def others23(measure, fps, person, base, nxt, step_round):
    wishes, conds = [], []
    for q, fp in fps.items():
        if q == person:
            continue
        for w in wishes23(fp, step_round):
            wishes.append({"person": q, **{k: w[k] for k in ("utterance_id", "item", "scope", "direction", "validity", "condition_ids")}, **wish_effect23(measure, base, nxt, w)})
        conds += condition_effects23(measure, fp, base, nxt)
    return {"wishes": wishes, "conditions": conds, "conditions_status": _cond_status(conds)}


def person_time23(measure, fps, person, base, proposal, ref, step_round):
    """人物時点 1 件: 区分（evaluate22 と同じ 13 種・分母）に、希望ごとの物理量の変化・自分と他者の条件を付ける。"""
    fp = fps[person]
    pt = EV22.person_time22(measure, fp, base, proposal, ref)
    pt["required_conditions"] = "置いていない（研究者が追加した必要条件なし）"
    nxt = proposal["state"] if pt["presented"] else None
    own = [dict({k: w[k] for k in ("utterance_id", "item", "scope", "direction", "validity", "condition_ids")}, **wish_effect23(measure, base, nxt, w)) for w in wishes23(fp, step_round)]
    oc = condition_effects23(measure, fp, base, nxt)
    oth = others23(measure, fps, person, base, nxt, step_round)
    return dict(pt, own_wishes=own, own_conditions=oc, own_conditions_status=_cond_status(oc), others_wishes=oth["wishes"], others_conditions=oth["conditions"], others_conditions_status=oth["conditions_status"])


def utterance_effects23(measure, st, initial_state, link):
    """発話ごとの K5: その発話で述べた希望の物理量が、次の有効案で（その有効案の基準案から）どう変わったか。配置のない試行への結び付けはしない。"""
    props = {p["proposal_id"]: p for p in st["proposals"]}
    state = lambda i: initial_state if i == "P000" else props[i]["state"]  # noqa: E731
    out = {}
    for r in link["rows"]:
        nv = r["next_valid"]
        u = next(x for x in st["utterances"] if x["utterance_id"] == r["utterance_id"])
        ws = []
        if u.get("text"):
            t, _ = priority_withdrawal_clauses23(EV22.drop_mentions22(u["text"])[0])
            for w in E18.wishes_of(t):
                g, mt = E20.guard_of(w, t)
                ws.append({"utterance_id": u["utterance_id"], "item": w["item"], "scope": w.get("scope"), "direction": "maintain" if mt and (w.get("direction") or "+") == "+" else w.get("direction") or "+", "quantity": w.get("quantity"), "quantity_not_used": g or None})
        if nv["status"] != "presented":
            out[r["utterance_id"]] = {"status": "no_next_valid_proposal", "reason": nv["reason"], "stated": [{k: w[k] for k in ("item", "scope", "direction")} for w in ws], "effects": []}
            continue
        b, n = state(nv["base"]), state(nv["attempt_id"])
        out[r["utterance_id"]] = {"status": "measured" if ws else "no_wish_stated_in_utterance", "attempt": nv["attempt_id"], "base": nv["base"], "kind": nv["kind"], "effects": [dict(w, **wish_effect23(measure, b, n, w)) for w in ws]}
    return out


def re_requests23(st, link):
    """同じ人が、次の有効案の前に（配置のない試行の後などで）または次の有効案の後に、同じ項目をもう一度述べた発話。変更を求める反応つきのものだけを再要求とする。"""
    items = {}
    for u in st["utterances"]:
        if u.get("text"):
            t, _ = priority_withdrawal_clauses23(EV22.drop_mentions22(u["text"])[0])
            items[u["utterance_id"]] = {w["item"] for w in E18.wishes_of(t)}
    out = {}
    for r in link["rows"]:
        mine = items.get(r["utterance_id"]) or set()
        later = [x for x in link["rows"] if x["person"] == r["person"] and x["round"] > r["round"]]
        nv = r["next_valid"].get("after_round")
        L = []
        for x in later:
            u = next(y for y in st["utterances"] if y["utterance_id"] == x["utterance_id"])
            both = sorted(mine & (items.get(x["utterance_id"]) or set()))
            if both and u.get("reaction_choice") in ("request_change", "conditional_accept", "hold"):
                L.append({"utterance_id": x["utterance_id"], "items": both, "when": "before_next_valid" if nv is None or x["round"] <= nv else "after_next_valid"})
        prev = [x for x in link["rows"] if x["person"] == r["person"] and x["round"] < r["round"]]
        u0 = next(y for y in st["utterances"] if y["utterance_id"] == r["utterance_id"])
        rep = [{"utterance_id": x["utterance_id"], "items": sorted(mine & (items.get(x["utterance_id"]) or set()))} for x in prev if mine & (items.get(x["utterance_id"]) or set())]
        out[r["utterance_id"]] = {"is_re_request": bool(rep) and u0.get("reaction_choice") in ("request_change", "conditional_accept", "hold"), "repeats": rep, "re_requested_later": L}
    return out


def completion23(st, persons):
    """観測できた明示の合意と、技術的な完遂を別々に出す。全員の明示受容が観測できても、I′ の技術失敗などで未完了の時は、技術的な完遂にも、合意の未観測にも数えない。"""
    tc = A21.termination_check21(st, persons)
    t = (st.get("terminated") or {}).get("reason")
    lr = max((rn(u["round"]) for u in st["utterances"]), default=None)
    last = [r for r in A21.acceptance_rows21(st) if r["round"] == lr]
    obs = tc["recomputed_all_accept"]
    tech = t in ("all_explicit_accept", "consecutive_no_layout_attempts", "max_proposals_after_final_reaction")
    return {"observed_all_explicit_accept": obs, "observed_reactions_last_round": {r["person"]: r["class"] for r in last}, "technical_completion": tech, "terminated": t, "termination_consistent": tc["consistent"],
            "class": ("agreed_and_completed" if t == "all_explicit_accept" else "agreed_but_incomplete（受容は観測。処理は未完了）") if obs else ("completed_without_agreement" if tech else "incomplete_without_observed_agreement"),
            "failure": None if tech else {k: (st.get("terminated") or {}).get(k) for k in ("reason", "class", "role", "person", "failure_kind", "utterance_id", "round", "detail")}}


def opportunity_log23(rows):
    """前の選択が次の改善機会（基準案・参照候補集合・同じ編集上限での改善候補の数）を変えたか。rows: 一つの対話の人物時点（試行の順）。"""
    out = []
    for p in sorted({r["person"] for r in rows}):
        prev = None
        for r in sorted((x for x in rows if x["person"] == p), key=lambda x: x["round"]):
            cur = {k: r.get(k) for k in ("attempt", "base", "reference_set_hash", "max_edits", "n_reference_layouts", "n_improving_layouts", "opportunity", "value_base")}
            cur["focus"] = (r.get("focus") or {}).get("item")
            if prev is not None:
                same = prev["focus"] == cur["focus"] and cur["focus"] is not None
                out.append({"person": p, "from_attempt": prev["attempt"], "to_attempt": cur["attempt"], "base_changed": prev["base"] != cur["base"], "reference_set_changed": prev["reference_set_hash"] != cur["reference_set_hash"], "max_edits": [prev["max_edits"], cur["max_edits"]], "same_focus": same,
                            "n_improving": [prev["n_improving_layouts"], cur["n_improving_layouts"]], "value_base": [prev["value_base"], cur["value_base"]], "opportunity": [prev["opportunity"], cur["opportunity"]],
                            "note": None if same else "重点の項目が違うか不明なので、改善候補の数は直接比べない"})
            prev = cur
    return out


STAGE_ORDER23 = ("unmet", "own_utility", "aggregate", "edits_or_tie")


def nonimprovement23(tab, i, item, focus_values, base_value, improves):
    """B の未改善: 全ての改善候補を採点表で見る（最上位だけで代表させない）。tab: 方式 B の採点表（rows: [幾何, 未達数, 総合値（小さいほど良い）, 編集数, 順位, U_X, U_Y, s_X, s_Y]）。
    focus_values: 候補 → 評価側の重点の値。improves: 値 → 改善か。戻り値: 重なる理由の件数・最初に順位が分かれる段ごとの件数・代表。"""
    rows, ch, j = tab["rows"], tab["chosen"], 1 - i
    rc = rows[ch]
    imp = [c for c in rows if rows[c][0] == 0 and focus_values.get(c) is not None and improves(focus_values[c])]
    geom_ng = sum(1 for c in rows if rows[c][0] != 0 and focus_values.get(c) is not None and improves(focus_values[c]))
    over = {"unmet_more": 0, "own_utility_lower": 0, "other_utility_lower": 0, "more_edits": 0}
    first = {"unmet_more": 0, "total_worse": 0, "tie_edits_or_order": 0, "ranked_above_chosen": 0}
    tw = {"own_lower_other_not": 0, "other_lower_own_not": 0, "both_lower": 0, "neither_lower": 0}
    ex = {}
    for c in imp:
        q = rows[c]
        own, oth = q[5 + i] < rc[5 + i] - 1e-12, q[5 + j] < rc[5 + j] - 1e-12
        over["unmet_more"] += q[1] > rc[1]
        over["own_utility_lower"] += own
        over["other_utility_lower"] += oth
        over["more_edits"] += q[3] > rc[3]
        f = "unmet_more" if q[1] > rc[1] else "ranked_above_chosen" if q[1] < rc[1] or q[2] < rc[2] - 1e-12 else "total_worse" if q[2] > rc[2] + 1e-12 else "tie_edits_or_order"
        first[f] += 1
        if f == "total_worse":
            tw["both_lower" if own and oth else "own_lower_other_not" if own else "other_lower_own_not" if oth else "neither_lower"] += 1
        if f not in ex or q[4] < rows[ex[f]][4]:
            ex[f] = c
    show = lambda q: {"rank": q[4], "unmet": q[1], "total": round(q[2], 6), "n_edits": q[3], "U_own": round(q[5 + i], 6), "U_other": round(q[5 + j], 6)}  # noqa: E731
    return {"item": item, "base_value": base_value, "n_rows": len(rows), "n_improving_geometry_ok": len(imp), "n_improving_geometry_ng": geom_ng, "overlapping_reasons": over, "first_stage_where_rank_differs": first, "total_worse_detail": tw, "chosen": show(rc),
            "best_by_first_stage": {k: dict(show(rows[c]), cand_id=c, value=focus_values[c]) for k, c in ex.items()}, "note": "重なる理由は候補ごとに複数あてはまる。順位が最初に分かれる段は一つ。総合値は小さいほど上位"}


def process23(st, link, effects, rereq, base_rows, records=None):
    """調整過程の候補 K1〜K7。語の規則と記録だけで作り、人手で確認した判断（human_confirmed）は空のまま別の欄にする。base_rows: K1〜K3 の候補（coord_candidates）。records: 発話 ID → B の記録の件数。"""
    kb = {r["utterance_id"]: r for r in base_rows}
    out = []
    for r in link["rows"]:
        u = next(x for x in st["utterances"] if x["utterance_id"] == r["utterance_id"])
        if r["round"] == 0:
            continue
        b, t = kb.get(r["utterance_id"]) or {}, u.get("text") or ""
        rest, wd = priority_withdrawal_clauses23(t)
        rx = r["reactions_to_next"]
        out.append({"utterance_id": r["utterance_id"], "person": r["person"], "round": r["round"], "rule_candidate": {
            "K1_mention": bool(b.get("K1_candidate")), "K2_incorporate": bool(b.get("K2_candidate")), "K3_concession_or_alternative": bool(b.get("K3_candidate")), "correction": bool(EV22.RX_CORRECT22.search(E18._n(t))), "priority_withdrawal": bool(wd), "re_request": rereq[r["utterance_id"]]["is_re_request"],
            "optional_wish_with_accept": bool(A21.optional_wishes21(t)) and u.get("reaction_choice") == "accept"},
            "K4_records": records.get(r["utterance_id"]) if records is not None else "該当なし（FH）", "K5_change_at_next_valid": effects[r["utterance_id"]], "K6_reaction_at_utterance": r["at_utterance"]["reaction"],
            "K6_reaction_to_next_valid": None if rx is None else {"attempt": r["next_valid"]["attempt_id"], "own": {k: (rx["own"].get("first") or {}).get(k) for k in ("utterance_id", "choice", "to", "reaction_key")} | {"status": rx["own"]["status"]},
                                                                  "others": {p: {k: (v.get("first") or {}).get(k) for k in ("utterance_id", "choice", "to", "reaction_key")} | {"status": v["status"]} for p, v in rx["others"].items()}},
            "K7_re_requested_later": rereq[r["utterance_id"]]["re_requested_later"], "human_confirmed": None})
    return out


CHAIN = EV22.denominators22


def denominators23(rows):
    d = CHAIN(rows)
    ap = [c for r in rows for c in r["others_conditions"] if c["applies"]]
    ow = [c for r in rows for c in r["own_conditions"] if c["applies"]]
    cnt = lambda xs: {z: sum(1 for c in xs if c["result"] == z) for z in COND_RESULT23}  # noqa: E731
    wr = [w for r in rows for w in r["own_wishes"]]
    return dict(d, others_conditions={"n_applicable": len(ap), **cnt(ap), "person_times_without_applicable": sum(1 for r in rows if not any(c["applies"] for c in r["others_conditions"]))}, own_conditions={"n_applicable": len(ow), **cnt(ow)},
                own_wishes_by_result={z: sum(1 for w in wr if w["result"] == z) for z in sorted({w["result"] for w in wr})}, valid_proposals_with_measured_focus_change=sum(1 for r in rows if r.get("own_change")))


def clone(x):
    return copy.deepcopy(x)
