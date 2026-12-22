"""発話・試行・提示・反応の対応付け（pw-link-v23、開発版・未採用。評価側だけで使う）。支援側からは読まない。測定はしない（どの案とどの反応を結ぶかだけを決める）。

v22 の追跡で分かったこと: K6 は、その発話に付いた反応（発話の時点で見ていた前の案への反応）を『次の案の後の反応』の欄に入れていた。配置のない試行の直後の発話も、person_time では『次の反応』として前の案への反応を入れていた。
v23 では、一つの発話について次を別々に持つ:
  at_utterance        … 発話の時点で見ていた案（about）・最新の試行・その案への反応
  gap_attempts        … 発話の後、次の有効案までの、配置のない試行（提示された通知だけ。配置はない）
  next_valid          … 発話の後に最初に提示された有効案（変更なしの有効案を含む）。ない時は理由（NO_NEXT）
  reactions_to_next   … その有効案が最新の有効案だった間の、本人と他者の反応（人ごとに最初の反応と全部）。取れていない時は理由（REACTION_STATUS）
反応は固有の鍵（対話・方式・発話 ID・対象の案）を持つ。複数の発話が同じ反応へ結ばれるので、反応の件数は鍵の重複を除いて数える。
"""
from ..consensus_w21 import accept21 as A21
from . import LINK23_VERSION

NO_NEXT = {"terminated_all_explicit_accept": "全員の明示受容で終了（次の案は作られない）", "terminated_no_layout_limit": "配置のない試行が続いて終了", "terminated_max_attempts": "試行の上限の後の最終反応で終了",
           "terminated_technical": "技術失敗・停止で終了", "not_reached": "対話が未完了（次の案がまだない）"}
REACTION_STATUS = {"observed": "その案を対象にした明示の反応がある", "other_target": "反応はあるが、対象が別の案", "no_reaction_field": "発話はあるが、明示の反応がない", "no_utterance": "発話がない（反応もない）", "technical_failure": "その反応の発話が技術失敗", "not_obtained": "その案の後の発話の前に対話が終わった"}
TECH = tuple(A21.STOP_INCOMPLETE)


def rn(x):
    return int(str(x).replace("round", ""))


def presentation_history23(st):
    """提示の履歴。巡 k の発話の後の試行は、巡 k+1 の発話の前に提示される。発話の見た案（about・latest_attempt）とも照合する。"""
    rows, lv = [], "P000"
    for a in sorted(st["attempt_log"], key=lambda a: rn(a["round"])):
        k = rn(a["round"])
        valid = bool(a.get("valid"))
        kind = "no_layout" if not valid else "no_change" if a.get("class") == "no_change" else "proposed"
        rows.append({"attempt_id": a["proposal_id"], "after_round": k, "shown_before_round": k + 1, "valid": valid, "kind": kind, "class": a.get("class"), "base": a.get("base") or "P000", "base_matches_latest_valid": (a.get("base") or "P000") == lv})
        if valid:
            lv = a["proposal_id"]
    return rows


def seen_checks23(st, hist):
    """発話の記録（about・latest_attempt）と、提示の履歴から計算した『その時点の最新の有効案・最新の試行』の照合。"""
    bad = []
    for u in st["utterances"]:
        k = rn(u["round"])
        shown = [h for h in hist if h["shown_before_round"] <= k]
        lv = next((h["attempt_id"] for h in reversed(shown) if h["valid"]), "P000")
        la = shown[-1]["attempt_id"] if shown else None
        if (u.get("about") or "P000") != lv or u.get("latest_attempt") != la:
            bad.append({"utterance_id": u["utterance_id"], "about": u.get("about"), "computed_latest_valid": lv, "latest_attempt": u.get("latest_attempt"), "computed_latest_attempt": la})
    return bad


def no_next_reason23(st):
    t = (st.get("terminated") or {}).get("reason")
    if t is None:
        return "not_reached"
    if t == "all_explicit_accept":
        return "terminated_all_explicit_accept"
    if t == "consecutive_no_layout_attempts":
        return "terminated_no_layout_limit"
    if t == "max_proposals_after_final_reaction":
        return "terminated_max_attempts"
    return "terminated_technical"


def reaction_row23(st, u, target):
    """発話 u に付いた反応を、対象 target（案の ID）への反応として読む。"""
    tag = f"{st['dialogue']}|{st['method']}|{u['utterance_id']}"
    b = {"utterance_id": u["utterance_id"], "person": u["person"], "round": rn(u["round"])}
    if u.get("output_class") == "technical_failure" or u.get("status") == "technical_failure":
        return dict(b, status="technical_failure", choice=None, to=None, reaction_key=None)
    ch, to = u.get("reaction_choice"), u.get("reaction_to")
    if ch is None:
        return dict(b, status="no_reaction_field" if u.get("text") else "no_utterance", choice=None, to=to, reaction_key=None)
    cls = A21.reaction_class21(u, st["attempt_log"])
    ok = to == target
    return dict(b, status="observed" if ok else "other_target", choice=ch, to=to, reaction_class=cls, reaction_key=f"{tag}|{to}")


def reactions_to23(st, hist, target):
    """有効案 target が最新の有効案だった間（次の有効案の提示まで）の、人ごとの反応。"""
    i = next(j for j, h in enumerate(hist) if h["attempt_id"] == target)
    start = hist[i]["shown_before_round"]
    end = next((h["shown_before_round"] for h in hist[i + 1:] if h["valid"]), None)          # この巡より前まで
    out = {}
    for p in sorted({u["person"] for u in st["utterances"]}):
        us = [u for u in st["utterances"] if u["person"] == p and rn(u["round"]) >= start and (end is None or rn(u["round"]) < end)]
        rows = [reaction_row23(st, u, target) for u in us]
        obs = next((r for r in rows if r["status"] == "observed"), None)
        out[p] = {"status": obs["status"] if obs else rows[0]["status"] if rows else "not_obtained", "first": obs or (rows[0] if rows else None), "all": rows}
    return out


def link_utterances23(st):
    """全ての発話の対応付け。戻り値: {"history", "seen_mismatch", "rows", "reactions"（固有の反応）}。"""
    hist = presentation_history23(st)
    persons = sorted({u["person"] for u in st["utterances"]})
    cache, rows, uniq = {}, [], {}
    for u in st["utterances"]:
        k = rn(u["round"])
        about = u.get("about") or "P000"
        own_now = reaction_row23(st, u, about) if k > 0 else {"status": "no_target_at_opening", "choice": None, "to": None, "reaction_key": None}
        after = [h for h in hist if h["after_round"] >= k]
        nv = next((h for h in after if h["valid"]), None)
        gap = [h for h in after if not h["valid"] and (nv is None or h["after_round"] < nv["after_round"])]
        r = {"dialogue": st["dialogue"], "method": st["method"], "utterance_id": u["utterance_id"], "person": u["person"], "round": k, "has_text": bool(u.get("text")),
             "at_utterance": {"about": about, "latest_attempt": u.get("latest_attempt"), "latest_attempt_valid": next((h["valid"] for h in hist if h["attempt_id"] == u.get("latest_attempt")), None), "reaction": own_now},
             "gap_attempts": [{"attempt_id": h["attempt_id"], "class": h["class"], "status": "no_layout（配置がないので、反応の対象にしない）"} for h in gap]}
        if nv is None:
            r["next_valid"] = {"status": "none", "reason": no_next_reason23(st)}
            r["reactions_to_next"] = None
        else:
            rx = cache.setdefault(nv["attempt_id"], reactions_to23(st, hist, nv["attempt_id"]))
            r["next_valid"] = {"status": "presented", "attempt_id": nv["attempt_id"], "kind": nv["kind"], "base": nv["base"], "after_round": nv["after_round"], "same_as_utterance_base": nv["base"] == about}
            r["reactions_to_next"] = {"own": dict(rx.get(u["person"]) or {"status": "not_obtained", "first": None, "all": []}), "others": {p: rx[p] for p in persons if p != u["person"] and p in rx}}
            for p in rx.values():
                for x in p["all"]:
                    if x["reaction_key"]:
                        uniq.setdefault(x["reaction_key"], {"target": nv["attempt_id"], "status": x["status"], "choice": x["choice"], "person": x["person"], "utterance_id": x["utterance_id"], "linked_from": []})["linked_from"].append(u["utterance_id"])
        rows.append(r)
    for v in uniq.values():
        v["linked_from"] = sorted(set(v["linked_from"]))
    return {"version": LINK23_VERSION, "dialogue": st["dialogue"], "method": st["method"], "history": hist, "seen_mismatch": seen_checks23(st, hist), "rows": rows, "reactions": uniq,
            "n_unique_reactions": len(uniq), "n_links": sum(len(v["linked_from"]) for v in uniq.values())}


def next_reaction23(st, hist, attempt_id, person):
    """人物時点（試行 attempt_id）の次の反応。有効な試行だけに対象がある。配置のない試行は『対象なし』とし、直後の発話の反応（前の案への反応）を入れない。"""
    h = next(x for x in hist if x["attempt_id"] == attempt_id)
    if not h["valid"]:
        after = [u for u in st["utterances"] if u["person"] == person and rn(u["round"]) == h["shown_before_round"]]
        prev = reaction_row23(st, after[0], after[0].get("about") or "P000") if after else None
        return {"status": "no_layout_no_target", "choice": None, "to": None, "reaction_class": None, "reaction_key": None, "reaction_after_notice": None if prev is None else {k: prev.get(k) for k in ("utterance_id", "status", "choice", "to")}}
    r = reactions_to23(st, hist, attempt_id).get(person) or {"status": "not_obtained", "first": None}
    f = r["first"] or {}
    return {"status": r["status"], "choice": f.get("choice"), "to": f.get("to"), "reaction_class": f.get("reaction_class"), "reaction_key": f.get("reaction_key"), "utterance_id": f.get("utterance_id")}
