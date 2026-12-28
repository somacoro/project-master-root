"""再要求の根拠（pw-rerequest-v29、開発版・未採用）。提示案を見た本人が、未解決のままの登録済みの希望をもう一度述べ、その案を選んだ時の候補集合にさらに改善できる候補があった時だけ、重みの補正の根拠にする。

使う情報は、その時点までの公開発話・提示案・候補集合の測定値だけ。評価側の判定・理想図・順位・後の発話は使わない。
opps（改善機会の記録）: {案ID: {"人|項目|範囲": {parent, item, scope_key, type, q, base, chosen, best, n_better, state}}}。state: ok／unmeasurable／no_candidate。選択の時に登録されていた増加の希望だけが載る。
"""
import re

from ..consensus_w28 import origin28 as OR
from .criteria29 import EPS, SEEK, RX_SHORT

NOT_COUNTED = ("first_time", "not_presented", "not_effective_proposal", "unmeasurable", "no_candidate_or_failed", "at_best_in_set", "achieved", "partial_improvement_undetermined", "used_in_comparison", "same_proposal_duplicate", "op_expired")


def pno(pid):
    return int(str(pid)[1:]) if pid and str(pid)[1:].isdigit() else -1


def okey(person, slot):
    return f"{person}|{slot[0]}|{slot[1]}"


def opportunity(person, crit, base, chosen, values_ok):
    """1 つの増加の希望について、選択の時の改善機会。values_ok: 幾何・明示必須を守る候補の値（測れないものは除く）。"""
    r = {"person": person, "parent": crit["parent"], "item": crit["item"], "scope_key": crit["scope_key"], "type": crit["type"], "q": crit.get("q"), "base": base, "chosen": chosen, "best": None, "n_better": 0, "state": "ok"}
    if chosen is None or base is None:
        return dict(r, state="unmeasurable")
    if len(values_ok) == 0:
        return dict(r, state="no_candidate")
    return dict(r, best=float(max(values_ok)), n_better=int(sum(1 for v in values_ok if v > chosen + EPS)))


def _short_near(text, span):
    """不足の語が、同じ節か直前の節にあるか。"""
    cl, t, s = [c for c in OR.clauses(text) if re.search(r"\w", c[2])], OR.n(text), OR.n(span)     # 読点だけの区切りは節に数えない
    a = t.find(s) if s else -1
    if a < 0:
        return bool(RX_SHORT.search(s))
    own = [i for i, (x, y, _) in enumerate(cl) if x < a + len(s) and a < y]
    use = ([own[0] - 1] if own and own[0] > 0 else []) + own
    return any(RX_SHORT.search(cl[i][2]) for i in use)


def judge(person, built, opps, base_id, base_val, texts=None):
    """戻り値: {r: {親項目: 0/1}, evidence: [有効な根拠], rejected: [数えなかった再表明と理由], lapsed: [失効]}。"""
    texts, act = texts or {}, {(c["parent"], c["scope_key"]): c for c in built["criteria"]}
    ment, ev, rej, lapsed, seen = built["mentions"], {}, [], [], set()
    order = {}
    for m in ment:
        order.setdefault(m["utterance_id"], len(order))
    for m in ment:
        if m["kind"] != "seek":
            continue
        k, slot = m["about"], tuple(m["slot"])
        key, info = (person, slot[0], slot[1], k), {"person": person, "parent": slot[0], "scope_key": slot[1], "proposal_id": k, "utterance_id": m["utterance_id"], "span": m["span"], "op": bool(m.get("op"))}
        if pno(k) < 1:
            continue                                                                  # 初期配置への最初の表明
        if key in seen:
            rej.append(dict(info, reason="same_proposal_duplicate"))
            if key in ev and not m.get("op"):
                ev[key]["op_only"] = False
            continue
        op = (opps or {}).get(k)
        if op is None:
            rej.append(dict(info, reason="not_effective_proposal"))
            continue
        o = op.get(okey(person, slot))
        if o is None:
            rej.append(dict(info, reason="first_time", note="その案を選ぶ時点で登録されていなかった（初めて、または抽出されていなかった）"))
            continue
        if any(c["kind"] == "comparison" and c["utterance_id"] == m["utterance_id"] and slot[0] in (c.get("items") or []) and (OR.n(c["span"]) in OR.n(m["span"]) or OR.n(m["span"]) in OR.n(c["span"])) for c in ment):
            rej.append(dict(info, reason="used_in_comparison"))
            continue
        if o["state"] != "ok":
            rej.append(dict(info, reason="unmeasurable" if o["state"] == "unmeasurable" else "no_candidate_or_failed"))
            continue
        info.update(base=o["base"], chosen=o["chosen"], best=o["best"], n_better=o["n_better"], q=o["q"], type=o["type"])
        if o["best"] <= o["chosen"] + EPS:
            seen.add(key)
            rej.append(dict(info, reason="at_best_in_set"))
            continue
        if o["type"] == "target" and o["q"] is not None:
            why = "below_target" if o["chosen"] < o["q"] - EPS else None
            if why is None:
                rej.append(dict(info, reason="achieved"))
                continue
        else:
            why = "still_zero" if o["chosen"] <= EPS else ("not_increased" if o["chosen"] <= o["base"] + EPS else ("shortage_stated" if m.get("short") or _short_near(texts.get(m["utterance_id"]) or m["span"], m["span"]) else None))
            if why is None:
                rej.append(dict(info, reason="partial_improvement_undetermined"))
                continue
        seen.add(key)
        ev[key] = dict(info, unresolved=why, op_only=bool(m.get("op")))
    out = []
    for key, e in ev.items():
        slot, c = (key[1], key[2]), act.get((key[1], key[2]))
        later = [m for m in ment if m["slot"] and tuple(m["slot"]) == slot and order[m["utterance_id"]] > order[e["utterance_id"]] and m["kind"] in ("affirm", "maintain", "withdraw", "retain", "less", "max")]
        why = None
        if e["op_only"] and base_id != e["proposal_id"]:
            why = "op_expired"
        elif later:
            why = f"later_{later[0]['kind']}:{later[0]['utterance_id']}"
        elif c is None or c["type"] not in SEEK + ("op_increase", "op_target"):
            why = "no_active_seek"
        elif c["type"] == "target" and e["type"] == "target" and c["q"] != e["q"]:
            why = "target_replaced"
        elif c["type"] == "target":
            v = base_val(c["item"], c["scope"])
            why = "achieved" if v is not None and v >= c["q"] - EPS else None
        (lapsed.append(dict(e, lapsed=why)) if why else out.append(e))
    return {"r": {p: int(any(e["parent"] == p for e in out)) for p in sorted({c["parent"] for c in built["criteria"]})}, "evidence": out, "rejected": rej, "lapsed": lapsed}
