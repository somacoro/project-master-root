"""受容・必要条件の充足・終了の分析用の判定（pw-accept-v21、開発版・未採用。評価側だけで使う）。evaluate20 は変えない。支援側からは読まない。

v20 の sufficiency_acceptance20 からの差（依頼【4】）:
  1. 明示受容の対象を、その発話の時点で提示済みの試行と照合する（v20 は対話全体の有効案の ID と照合していたので、まだ提示されていない案・後で有効になる ID への反応を受容に数えうる）。
     区分: accept_latest_valid（その時点の最新の有効案）・accept_old_proposal・accept_invalid_attempt・accept_not_yet_presented・accept_unknown_target・accept_initial・target_missing。受容に数えるのは accept_latest_valid だけ
  2. 受容しながら任意の改善を述べた発話（accept と希望の語）を、受容として数え、希望は別の欄に残す。変更を必要とする条件付き受容（conditional_accept）・変更要求（request_change）・保留（hold）と分ける
  3. 必要条件のない人物は no_conditions（充足・未充足・成功・失敗のどれにも数えない）。測定できない条件は unmeasurable、技術失敗・費用停止・試行の上限で止まった後の未観測は missing／unobserved と分ける
  4. 共通の終了判定の再計算（公開の明示反応だけ）と、記録された終了の照合。I′ の読みだけでは終了も継続も決まらないことを、記録から確かめる
  5. 評価側の参考項目（向き・存在・関係・維持）の判定。単位の違う量を合算しない。参照の配置との距離は使わない
"""
import re

from ..consensus_w18 import evaluate18 as E18
from ..consensus_w18 import runner18 as RN18

ACCEPT21_VERSION = "pw-accept-v21"
STOP_INCOMPLETE = ("technical_failure", "budget_cap_reached", "cap_reached", "billing_unknown", "billing_unknown_limit", "billing_unknown_pending", "billing_unknown_unresolved_reservation", "approval_stop", "boundary_stop",
                   "implementation_error", "state_mismatch", "ledger_mismatch")
EPS = 1e-9


RX_OPTIONAL21 = re.compile(r"できれば|さらに|もう少し|(?:増え|広が|あ|でき)(?:る|れば)と?(?:うれしい|嬉しい|助かる|いい|よい|ありがたい)|将来|今後は|次の機会|余裕があれば")


def _rn(x):
    return int(str(x).replace("round", ""))


def optional_wishes21(text):
    """受容に添えた任意の希望（語の規則）。evaluate18 の希望の語に加えて、『できれば・〜るとうれしい』などの言い方を拾う。項目の語（word_target）がある文だけ。"""
    out = []
    for sent in re.split(r"[。！!？?]", E18._n(text or "")):
        if not sent:
            continue
        ws = E18.wishes_of(sent + "。")
        if ws:
            out += [{"item": w["item"], "direction": w.get("direction"), "how": "wish_word"} for w in ws]
            continue
        tg = E18.word_target(sent)
        if tg and RX_OPTIONAL21.search(sent):
            out.append({"item": tg[0], "direction": E18.word_direction(sent) or "+", "how": "optional_word"})
    return out


def presented_at21(attempt_log, k):
    """巡 k の発話の時点で提示済みの試行（巡 k−1 までの試行）。戻り値: ([試行], 最新の有効案の ID or None)。"""
    att = [a for a in sorted(attempt_log or [], key=lambda a: _rn(a["round"])) if _rn(a["round"]) < k]
    lv = None
    for a in att:
        if a.get("valid"):
            lv = a["proposal_id"]
    return att, lv


def reaction_class21(u, attempt_log):
    """発話 1 件の公開の明示反応の区分（発話の時点の提示済みの試行で判定する）。"""
    if u.get("output_class") == "technical_failure" or u.get("status") == "technical_failure":
        return "missing_technical_failure"
    ch, to = u.get("reaction_choice"), u.get("reaction_to")
    if ch not in RN18.CHOICES18:
        return "none"
    if ch != "accept":
        return ch
    if not to:
        return "target_missing"
    if to == "P000":
        return "accept_initial"
    att, lv = presented_at21(attempt_log, _rn(u["round"]))
    known = {a["proposal_id"]: a for a in att}
    if to not in known:
        return "accept_not_yet_presented" if any(a["proposal_id"] == to for a in attempt_log or []) else "accept_unknown_target"
    if not known[to].get("valid"):
        return "accept_invalid_attempt"
    return "accept_latest_valid" if to == lv else "accept_old_proposal"


def acceptance_rows21(pub):
    """発話ごとの反応の区分と、受容に添えた任意の希望。pub: 公開の欄（utterances・attempt_log）。"""
    rows = []
    for u in pub["utterances"]:
        k = _rn(u["round"])
        if k == 0:
            continue
        cls = reaction_class21(u, pub["attempt_log"])
        _, lv = presented_at21(pub["attempt_log"], k)
        ws = optional_wishes21(u.get("text")) if u.get("text") else []
        rows.append({"utterance_id": u["utterance_id"], "person": u["person"], "round": k, "class": cls, "to": u.get("reaction_to"), "latest_valid_at_time": lv, "counts_as_acceptance": cls == "accept_latest_valid",
                     "optional_wishes_with_accept": ws if cls.startswith("accept") else [],
                     "requires_change": cls in ("conditional_accept", "request_change"), "wishes_in_text": len(ws)})
    return rows


def termination_check21(pub, persons):
    """共通の終了判定の再計算（公開の明示反応だけ。巡ごとに、その時点の最新の有効案への全員の受容）と、記録された終了の照合。"""
    rows = acceptance_rows21(pub)
    first = None
    for k in sorted({r["round"] for r in rows}):
        rk = {r["person"]: r for r in rows if r["round"] == k}
        _, lv = presented_at21(pub["attempt_log"], k)
        if lv and all((rk.get(p) or {}).get("class") == "accept_latest_valid" for p in persons):
            first = {"round": k, "proposal_id": lv}
            break
    term = pub.get("terminated") or {}
    rec = {"reason": term.get("reason"), "round": _rn(term["round"]) if term.get("round") is not None and str(term.get("round")).replace("round", "").isdigit() else None, "proposal_id": term.get("proposal_id")}
    if rec["reason"] == "all_explicit_accept":
        ok = first is not None and first["round"] == rec["round"] and first["proposal_id"] == rec["proposal_id"]
    else:
        ok = first is None or (rec["round"] is not None and first["round"] > rec["round"])      # 全員受容より前に別の理由で止まった、または全員受容がなかった
    return {"recomputed_all_accept": first, "recorded": rec, "consistent": ok}


def iprime_only_check21(termination_checks, terminated):
    """記録された終了の検査の列から、I′ の読みだけが全員受容だった巡で終了していないこと、明示反応が全員受容で I′ の読みが違う巡で終了したことを数える。"""
    cont = [c["round"] for c in termination_checks or [] if c.get("iprime_all_accept") is True and not c.get("terminate")]
    term = [c["round"] for c in termination_checks or [] if c.get("terminate") == "all_explicit_accept" and c.get("iprime_used") and c.get("iprime_all_accept") is False]
    reasons = {c.get("terminate") for c in termination_checks or [] if c.get("terminate")}
    return {"iprime_all_accept_but_continued": cont, "explicit_all_accept_iprime_not_but_terminated": term, "termination_reasons_in_checks": sorted(reasons), "terminated_reason": (terminated or {}).get("reason"),
            "iprime_alone_never_terminates": all(r == "all_explicit_accept" for r in reasons)}


def sufficiency_acceptance21(measurer, conditions, pub, persons, strip=None):
    """人物ごとに、必要条件の充足（条件のある人物だけ）と、明示受容（発話の時点で判定）を別々に記録する。"""
    st = {p["proposal_id"]: p["state"] for p in pub["proposals"] if p.get("valid") and p.get("state")}
    att = sorted(pub["attempt_log"] or [], key=lambda a: _rn(a["round"]))
    valid = [a["proposal_id"] for a in att if a.get("valid")]
    a_round = {a["proposal_id"]: _rn(a["round"]) for a in att}
    term = pub.get("terminated") or {}
    stopped = term.get("reason") in STOP_INCOMPLETE
    acc_all = acceptance_rows21(pub)
    out = {}
    for q in persons:
        cs = [c for c in conditions if c["person"] == q]
        rows = []
        for aid in valid:
            if not cs or aid not in st:
                continue
            s_ = strip(st[aid]) if strip else st[aid]
            vals = {}
            for c in cs:
                try:
                    vals[c["id"]] = measurer.value(s_, c["item"], c.get("scope"))
                except Exception:  # noqa: BLE001
                    vals[c["id"]] = None
            met = {c["id"]: E18.cond_status(vals[c["id"]], c) for c in cs}
            allm = False if any(v is False for v in met.values()) else None if any(v is None for v in met.values()) else True
            rows.append({"attempt": aid, "values": vals, "met": met, "all_met": allm, "unmeasurable": [k for k, v in met.items() if v is None]})
        first = next((r["attempt"] for r in rows if r["all_met"]), None)
        mine = [r for r in acc_all if r["person"] == q]
        acc = [r for r in mine if r["counts_as_acceptance"]]
        suff_of = {r["attempt"]: r["all_met"] for r in rows}
        acc_suff = [r for r in acc if suff_of.get(r["to"]) is True]
        last_valid = valid[-1] if valid else None
        reacted_to_last = any(r["round"] > a_round[last_valid] for r in mine) if last_valid else False
        if not cs:
            cond_class = "no_conditions"
        elif first is not None:
            cond_class = "sufficient"
        elif any(r["unmeasurable"] for r in rows) and not any(r["all_met"] is False for r in rows):
            cond_class = "unmeasurable"
        elif not rows:
            cond_class = "no_valid_proposal"
        else:
            cond_class = "not_sufficient" if not any(r["unmeasurable"] for r in rows) else "not_sufficient_with_unmeasurable"
        if any(r["class"] == "missing_technical_failure" for r in mine):
            acc_class = "missing_technical_failure"
        elif acc and acc[-1]["to"] == last_valid:
            acc_class = "accepted_final_valid"
        elif acc:
            acc_class = "accepted_earlier_valid_only"
        elif last_valid and not reacted_to_last:
            acc_class = "unobserved_after_last_proposal" if stopped or term.get("reason") in ("max_proposals_after_final_reaction", "consecutive_no_layout_attempts") else "no_reaction_to_last_proposal"
        else:
            acc_class = "not_accepted"
        if cond_class == "no_conditions":
            combined = "no_conditions"
        elif acc_class.startswith("missing") or (acc_class == "unobserved_after_last_proposal" and stopped):
            combined = "missing"
        elif cond_class == "sufficient":
            combined = "sufficient_and_accepted" if acc_suff else "sufficient_not_accepted"
        elif cond_class == "unmeasurable":
            combined = "unmeasurable"
        else:
            combined = "not_sufficient"
        after_first = [r for r in mine if first is not None and r["round"] > a_round[first]]
        out[q] = {"version": ACCEPT21_VERSION, "condition_class": cond_class, "acceptance_class": acc_class, "class": combined, "n_conditions": len(cs), "first_sufficiency_attempt": first,
                  "counts_as_sufficient": None if cond_class in ("no_conditions", "unmeasurable", "no_valid_proposal") else cond_class == "sufficient",
                  "accepts": [{k: r[k] for k in ("utterance_id", "round", "class", "to", "latest_valid_at_time", "counts_as_acceptance")} | {"target_all_met": suff_of.get(r["to"])} for r in mine if r["class"].startswith("accept")],
                  "accept_not_counted": [r["utterance_id"] for r in mine if r["class"].startswith("accept") and not r["counts_as_acceptance"]],
                  "accepted_without_sufficiency": [r["utterance_id"] for r in acc if suff_of.get(r["to"]) is False],
                  "optional_wishes_with_accept": [{"utterance_id": r["utterance_id"], "wishes": r["optional_wishes_with_accept"]} for r in acc if r["optional_wishes_with_accept"]],
                  "change_required_after_first_sufficiency": [r["utterance_id"] for r in after_first if r["requires_change"]],
                  "optional_wishes_after_first_sufficiency": [r["utterance_id"] for r in after_first if r["counts_as_acceptance"] and r["optional_wishes_with_accept"]],
                  "termination": term.get("reason"), "stopped_incomplete": stopped, "per_attempt": rows,
                  "note": "条件のない人物は充足・未充足に数えない。終了後の反応・充足は観測しない（推し量らない）"}
    return out


def reference_eval21(measurer, items, base_state, final_state, strip=None):
    """評価側の参考項目の判定（項目ごと。合算しない）。items: eval_reference の項目。戻り値: [{id, kind, status, value_base, value_final, result}]。
    result: direction → improved・unchanged・worsened、existence → present・absent、relation → holds・not_holds、maintain → kept・lost、測れない・項目なし → not_evaluated。"""
    f = (lambda s: strip(s)) if strip else (lambda s: s)
    out = []
    for it in items:
        row = {"id": it["id"], "kind": it["kind"], "status": it["status"], "d_class": it.get("d_class")}
        if not it.get("measure") or it["status"] in ("not_applicable", "unmeasurable") or it["kind"] == "none":
            out.append(dict(row, value_base=None, value_final=None, result="not_evaluated"))
            continue
        try:
            vb, vf = measurer.value(f(base_state), it["measure"]["item"], it["measure"].get("scope")), measurer.value(f(final_state), it["measure"]["item"], it["measure"].get("scope"))
        except Exception:  # noqa: BLE001
            vb = vf = None
        if vb is None or vf is None:
            out.append(dict(row, value_base=vb, value_final=vf, result="not_evaluated"))
            continue
        k = it["kind"]
        if k == "direction":
            d = it.get("direction") or "+"
            res = ("improved" if (vf - vb) * (1 if d == "+" else -1) > EPS else "worsened" if (vf - vb) * (1 if d == "+" else -1) < -EPS else "unchanged")
        elif k == "existence":
            res = "present" if vf >= (it.get("level") or {}).get("value", 1) - EPS else "absent"
        elif k == "relation":
            res = "holds" if vf >= 1 - EPS else "not_holds"
        elif k == "maintain":
            res = "kept" if vf >= vb - EPS else "lost"
        else:
            res = "not_evaluated"
        out.append(dict(row, value_base=vb, value_final=vf, result=res))
    return out
