"""必要条件なしの条件での、試行ごとの独立評価（pw-evaluate-v22、開発版・未採用。評価側だけで使う）。支援側の解釈・人物別記録・重み・候補の採点・名指しの記録は読まない。evaluate14〜21・accept21 は変えない。

evaluate21 からの差:
  1. 必要条件（評価側だけが持つ条件）を使わない。人物・時点の区分は、公開発話の重点・測定・共通の参照候補・提示された案だけで決める。必要条件の充足・既充足条件の維持は、公開で明示された条件がなければ『対象なし』で、成功・失敗・維持・悪化に入れない
  2. 改善機会の参照候補集合を、公開情報だけの同じ規則で作る（named_public22: 今の基準案に向けた公開発話の中の物体の呼び名）。v21 は支援の記録の名指しを使っていたので、支援の記録のない FH では名指しが常に空だった。
     改善の候補の数は物理配置で数える（名指しは同じ物理配置を ID で区別して候補を増やすので、候補の行数で数えると方式で分母が変わりうる）
  3. 他者への影響を 2 つに分ける: (a) 他者が公開で述べた希望の、該当する物理量・関係の変化、(b) 公開で明示された測定可能な条件（数量と上下限の語がある）で、基準案で満たしていたものの維持。物理量の増加だけで希望全体の達成としない
  4. 優先の逆向きの表明を、明示的な訂正・撤回（やっぱり・考え直す・取り消すなど）と、単なる逆向きの比較に分けて印を付ける（重点の読みは evaluate21 のまま。読みが決まらない印を別の欄に出す）
  5. 語の規則の読みの前に、他者の希望への言及の節（「Xさんの屋根の下の席の希望もわかるので」など）を除く（本人の希望の表明として数えない。比較の中の語を言及として扱う evaluate18 と同じ考え方）。除いた節は mentions22 に残す
  6. 公開で明示された条件（数量と上下限の語）は、後の発話が同じ項目を数量なしで述べ直しても取り下げとしない（取り下げ・不要の表明・新しい数量で替わる）
"""
import re

from ..consensus_w18 import evaluate18 as E18
from ..consensus_w19 import evaluate19 as E19
from ..consensus_w21 import evaluate21 as E21
from . import EVALUATE22_VERSION

EPS = 1e-9
CLASSES22 = {
    "focus_unknown": "重点不明（公開発話から唯一の重点が決まらない）", "no_public_wish": "評価対象なし（本人の公開の希望がまだない）", "unmeasurable": "測定不能（重点の量を基準案で測れない）", "maintain_type": "保つ希望・既に満たした水準（改善の余地を見ない）",
    "no_improving_candidate": "改善候補なし（共通の参照候補集合に改善がない）", "search_truncated": "探索打切り（参照候補の列挙が打ち切られ、改善候補が見つかっていない）", "no_valid_proposal": "無効提案・配置のない試行", "technical_failure": "技術失敗で提案なし",
    "improved": "本人の重点が改善", "unchanged": "未改善（変化なし）", "worsened": "未改善（悪化）", "unmeasurable_next": "測定不能（提示された案で測れない）", "improved_outside_reference": "参照候補集合の外の改善（機会の分母に入れない）"}
RX_CORRECT22 = re.compile(r"やっぱり|やはり|考え直|考えが変わ|気が変わ|思い直|訂正|前言|(?:さっき|先ほど|さきほど|前)の(?:話|希望|優先|発言)[^。]{0,12}?(?:ではなく|じゃなく|と違)")
RX_WITHDRAW_PRI22 = re.compile(r"優先[^。]{0,16}?(?:取り消|取り下げ|撤回|なしに|やめ)|(?:取り消|取り下げ|撤回)[^。]{0,10}?優先")
RX_MENTION22 = re.compile(r"(?:[A-Z]さん|他の(?:方|人)|ほかの(?:方|人)|相手(?:の方)?|皆さん|みなさん)(?:の|が|も)[^、。]{0,28}?(?:希望|意見|考え|話|ご要望|要望|言う|言って|言われ|おっしゃ)")
RX_OBJ_ID22 = re.compile(r"[a-z]+#\d+")
RX_BENCH_NO22 = re.compile(r"ベンチ\s*(\d+)(?!\s*(?:台|席|つ|脚|本))|(\d+)\s*番(?:の|目の)?\s*ベンチ")


def rn(x):
    return int(str(x).replace("round", ""))


def named_public22(utterances, base_id, base_state, k):
    """今の基準案に向けた公開発話（about が基準案と同じ・巡 k まで）の中で呼ばれた物体の ID。方式に依らない規則。基準案の配置にない ID は入れない。"""
    ids = {o["id"] for o in base_state["objects"]}
    out = set()
    for u in utterances:
        if not u.get("text") or rn(u["round"]) > k or (u.get("about") or "P000") != base_id:
            continue
        t = E18._n(u["text"])
        out |= {m for m in RX_OBJ_ID22.findall(t) if m in ids}
        out |= {f"bench#{int(a or b)}" for a, b in RX_BENCH_NO22.findall(t) if f"bench#{int(a or b)}" in ids}
    return sorted(out)


def reversals22(utterances, person, step_round, attempt_log):
    """本人の優先の表明のうち、同じ対の逆向きの表明の種類。有効な区間（述べた巡から次の有効案まで）が重なる組だけ。"""
    w = E21.window21(attempt_log, step_round)
    rows, prior = [], []
    for u in sorted((x for x in utterances if x["person"] == person and x.get("text") and rn(x["round"]) <= step_round), key=lambda x: rn(x["round"])):
        t = E18._n(u["text"])
        persist = "persistent" if E18.RX_PERSIST.search(t) else "this_turn" if E18.RX_THIS.search(t) else "unknown"
        if RX_WITHDRAW_PRI22.search(t):
            rows.append({"utterance_id": u["utterance_id"], "kind": "withdrawal_of_priority", "affects": [p["utterance_id"] for p in prior], "live": rn(u["round"]) >= w})
        for m in E18.RX_PAIR.finditer(t):
            a, b = E18.word_target(m.group("a")), E18.word_target(m.group("b"))
            if not a or not b:
                continue
            opp = [p for p in prior if (p["a"], p["b"]) == (b[0], a[0]) and (p["persistence"] == "persistent" or p["round"] >= w)]
            if opp and rn(u["round"]) >= w:
                rows.append({"utterance_id": u["utterance_id"], "kind": "explicit_correction" if RX_CORRECT22.search(t) else "unmarked_reversal", "from": {"prefer": b[0], "over": a[0], "utterance_id": opp[-1]["utterance_id"], "persistence": opp[-1]["persistence"]},
                             "to": {"prefer": a[0], "over": b[0], "persistence": persist}, "live": True})
            prior.append({"a": a[0], "b": b[0], "utterance_id": u["utterance_id"], "round": rn(u["round"]), "persistence": persist})
    unsettled = [r for r in rows if r["live"] and r["kind"] == "unmarked_reversal"]
    return {"rows": rows, "reading_unsettled": bool(unsettled), "why": "訂正の印のない逆向きの優先が同じ有効区間にある。最後の表明を重点と読むか、打ち消しと読むかは研究判断" if unsettled else None}


def drop_mentions22(text):
    """他者の希望への言及の節を除いた文と、除いた節。節は読点・句点で区切る。"""
    out, dropped = [], []
    for part in re.split(r"(?<=[、。！!？?])", E18._n(text or "")):
        (dropped if RX_MENTION22.search(part) else out).append(part)
    return "".join(out), [d for d in dropped if d]


def explicit_levels22(texts, person, step_round):
    """公開で明示された条件 {(項目, 範囲): {value, bound, unit, utterance_id, round}}。取り下げ・不要の表明・新しい数量で替わる。数量のない述べ直しでは消さない。"""
    from ..consensus_w20 import evaluate20 as E20
    lv = {}
    for u in sorted((x for x in texts if x["person"] == person and rn(x["round"]) <= step_round), key=lambda x: rn(x["round"])):
        t = E18._n(u["text"])
        for m in E18.RX_WITHDRAW.finditer(t):
            tg = E18.word_target(m.group("w"))
            if tg:
                lv = {k: v for k, v in lv.items() if k[0] != tg[0]}
        for sent in re.split(r"[。！!？?]", t):
            if sent and E18.RX_NOT_REQUIRED.search(sent):
                tg = E18.word_target(sent)
                if tg:
                    lv = {k: v for k, v in lv.items() if k[0] != tg[0]}
        for w in E18.wishes_of(t):
            q = w.get("quantity")
            if q and q.get("bound") and not E20.guard_of(w, t)[0]:
                lv[(w["item"], w.get("scope"))] = {"value": q["value"], "bound": q["bound"], "unit": q.get("unit"), "utterance_id": u["utterance_id"], "round": rn(u["round"])}
    return lv


def focus22(utterances, person, step_round, attempt_log):
    raw = [u for u in utterances if u.get("text")]
    texts, mentions = [], []
    for u in raw:
        t, d = drop_mentions22(u["text"])
        texts.append(dict(u, text=t))
        if d and u["person"] == person and rn(u["round"]) <= step_round:
            mentions.append({"utterance_id": u["utterance_id"], "n_clauses": len(d)})
    fp = E21.focus_public21(texts, person, step_round, attempt_log)
    return dict(fp, version=EVALUATE22_VERSION, evaluate21_version=fp.get("version"), reversal22=reversals22(texts, person, step_round, attempt_log), mentions22=mentions, explicit22=explicit_levels22(texts, person, step_round))


def public_wishes22(fp, step_round):
    """本人が公開で述べ、取り下げていない希望（今回限りのものは有効な区間だけ）。測定の範囲と、公開で明示された条件（数量と上下限の語）を付ける。"""
    out = []
    w0 = fp["window21"]["from_round"]
    for w in fp.get("wishes") or []:
        if w["item"] in (fp.get("withdrawn") or []) or (w.get("validity") == "this_turn" and rn(w["round"]) < w0):
            continue
        ex = (fp.get("explicit22") or {}).get((w["item"], w.get("scope")))
        cond = {k: ex[k] for k in ("value", "bound", "unit", "utterance_id")} if ex else None
        out.append({"utterance_id": w["utterance_id"], "round": rn(w["round"]), "item": w["item"], "scope": w.get("scope"), "direction": w.get("direction") or "+", "relation": bool(w.get("relation")), "validity": w.get("validity"), "explicit_condition": cond,
                    "quantity_not_used": w.get("level_guard20")})
    return out


def _met(v, c):
    if v is None:
        return None
    L, b = c["value"], c["bound"]
    return v >= L - EPS if b == "min" else v <= L + EPS if b == "max" else abs(v - L) <= EPS


def wish_effect22(measure, base, nxt, w):
    """公開の希望 1 つの、該当する物理量・関係の変化。relation は関係の成立の量（席数・接続など）。"""
    if w["item"] == "trees_ambiguous":
        return {"result": "ambiguous_target", "value_base": None, "value_next": None}
    vb = measure(base, w["item"], w["scope"])
    vn = measure(nxt, w["item"], w["scope"]) if nxt is not None else None
    if vb is None:
        return {"result": "unmeasurable", "value_base": None, "value_next": vn}
    if nxt is None:
        return {"result": "no_layout", "value_base": vb, "value_next": None}
    if vn is None:
        out = {"result": "unmeasurable", "value_base": vb, "value_next": None}
        if w["explicit_condition"]:
            out["condition"] = {"met_base": _met(vb, w["explicit_condition"]), "met_next": None, **w["explicit_condition"]}
        return out
    d = vn - vb
    if w["direction"] == "maintain":
        r = "decreased" if d < -EPS else "kept"
    else:
        s = -1 if w["direction"] == "-" else 1
        r = "toward" if s * d > EPS else "away" if s * d < -EPS else "unchanged"
    out = {"result": r, "value_base": vb, "value_next": vn}
    if w["explicit_condition"]:
        out["condition"] = {"met_base": _met(vb, w["explicit_condition"]), "met_next": _met(vn, w["explicit_condition"]), **w["explicit_condition"]}
    return out


def _dedupe(vals, phys):
    seen, out = set(), []
    for v, p in zip(vals, phys):
        if p not in seen:
            seen.add(p)
            out.append(v)
    return out


def person_time22(measure, fp, base, proposal, ref):
    """人物・時点 1 件。base: 基準案の配置。proposal: {"class", "valid", "state"}。ref: {"values": fn(item, scope) → 候補ごとの値, "physical": 物理配置の鍵の列, "truncated": bool}（共通の参照候補集合）。
    戻り値: 区分（CLASSES22）と、分母の連鎖の印（known・measurable・improve_type・opportunity・presented・improved）。"""
    e = {"focus_known": False, "measurable": None, "improve_type": None, "opportunity": None, "presented": bool(proposal.get("valid") and proposal.get("state") is not None), "improved": None, "reading_unsettled": fp["reversal22"]["reading_unsettled"],
         "required_conditions": "対象なし（必要条件を置いていない）"}
    if proposal.get("class") == "technical_failure":
        e["presented"] = False
    if fp.get("item") is None:
        c = "focus_unknown" if (fp.get("wishes") or fp.get("pairs") or fp.get("uniques")) else "no_public_wish"
        return dict(e, cls=c, reason=fp.get("category"))
    e["focus_known"] = True
    fz = {k: fp.get(k) for k in ("item", "scope", "validity", "category", "basis", "relation", "level19", "sufficiency_stated19")}
    fz["direction"] = fp.get("direction") or "+"
    vb = measure(base, fz["item"], fz["scope"])
    e["focus"] = fz
    if vb is None:
        return dict(e, cls="unmeasurable", measurable=False, value_base=None)
    e.update(measurable=True, value_base=vb)
    kind = E19.focus_kind19(vb, fz)
    e["improve_type"] = kind == "improve"
    vn = measure(proposal["state"], fz["item"], fz["scope"]) if e["presented"] else None
    e["value_next"] = vn
    if kind != "improve":
        ch = E19.change19(vb, vn, fz, kind) if vn is not None else None
        return dict(e, cls="maintain_type", kind=kind, own_change=ch)
    pb = E19.progress19(vb, fz)
    vals = _dedupe(ref["values"](fz["item"], fz["scope"]), ref["physical"])
    n_imp = sum(1 for v in vals if v is not None and E19.progress19(v, fz) > pb + EPS)
    e.update(n_reference_layouts=len(vals), n_improving_layouts=n_imp, n_unmeasurable_layouts=sum(1 for v in vals if v is None), opportunity=n_imp > 0)
    if e["presented"] and vn is not None:
        pn = E19.progress19(vn, fz)
        ch = "improved" if pn > pb + EPS else "worsened" if pn < pb - EPS else "unchanged"
        e["own_change"] = ch
        e["improved"] = ch == "improved"
    if n_imp == 0:
        if e.get("improved"):
            return dict(e, cls="improved_outside_reference")
        return dict(e, cls="search_truncated" if ref.get("truncated") else "no_improving_candidate")
    if not e["presented"]:
        return dict(e, cls="technical_failure" if proposal.get("class") == "technical_failure" else "no_valid_proposal")
    if vn is None:
        return dict(e, cls="unmeasurable_next")
    return dict(e, cls=e["own_change"])


def others22(measure, fps, person, base, nxt, step_round):
    """他者への影響: (a) 他者の公開の希望の変化、(b) 公開で明示された既充足の条件の維持（対象がなければ『対象なし』）。"""
    wishes, conds = [], []
    for q, fp in fps.items():
        if q == person:
            continue
        for w in public_wishes22(fp, step_round):
            r = wish_effect22(measure, base, nxt, w)
            wishes.append({"person": q, **{k: w[k] for k in ("utterance_id", "item", "scope", "direction", "validity")}, **{k: r[k] for k in ("result", "value_base", "value_next")}})
            c = r.get("condition")
            if c and c["met_base"]:
                conds.append({"person": q, "utterance_id": w["utterance_id"], "item": w["item"], "scope": w["scope"], "bound": c["bound"], "value": c["value"], "result": "no_layout" if nxt is None else "unmeasurable" if c["met_next"] is None else "kept" if c["met_next"] else "lost"})
    return {"wishes": wishes, "satisfied_explicit_conditions": conds, "conditions_status": "対象なし（公開で明示された既充足の条件が 0 件）" if not conds else f"{len(conds)} 件"}


def denominators22(rows):
    """分母の連鎖（全人物・時点 → 重点判明 → 測定可能 → 改善の余地を見る重点 → 改善候補あり → 有効案提示 → 改善）と、区分ごとの件数。"""
    f = [r for r in rows if r["focus_known"]]
    m = [r for r in f if r["measurable"]]
    i = [r for r in m if r["improve_type"]]
    o = [r for r in i if r["opportunity"]]
    p = [r for r in o if r["presented"]]
    cls = {}
    for r in rows:
        cls[r["cls"]] = cls.get(r["cls"], 0) + 1
    return {"all": len(rows), "focus_known": len(f), "measurable": len(m), "improve_type": len(i), "opportunity": len(o), "valid_proposal_presented": len(p), "improved": sum(1 for r in p if r["improved"]), "by_class": cls, "reading_unsettled": sum(1 for r in rows if r["reading_unsettled"])}
