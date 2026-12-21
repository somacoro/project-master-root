"""独立評価の数量の読みの保護（pw-evaluate-v20、開発版・未採用）。評価側だけで使う。evaluate19 は変えない。

evaluate19 の focus_public19 は、公開発話の数量（evaluate18.word_quantity）を、重点の項目の水準（level19）としてそのまま使う。V20-3 の対照で、次の形が意味と食い違う達成判定になり得ると分かった:
  1. 増分（「あと 1 本」「もう 2 台」「1 本増やして」）を合計の水準（1 本以上）と読む。基準案に既に 2 本あると「既充足の維持」になり、改善の機会を数えない
  2. 項目の単位と違う単位（「ベンチを 3 台」を席数の項目で読み、席数 3 以上とする）
  3. 範囲別の数量（「東側にも西側にも 1 基ずつ」）を、最初の範囲だけの水準にする
  4. 維持の語（「今の数のまま」）を増やす希望と読む（evaluate18 の維持の語は「そのまま」「残す」等で、「〜のまま」を含まない）
focus_public20 は focus_public19 の結果を受け取り、1〜3 の時は水準を当てず（level19 を None にし、理由を level_guard20 に残す）、4 の時は向きを維持にする。
水準を当てない時は、向きだけで改善を判定する（evaluate19 の水準なしの場合と同じ）。数量の水準を自分で推し量らない（増分を基準案の値に足して作り直すことはしない）。
"""
import re

from ..consensus_w18 import evaluate18 as E18
from ..consensus_w19 import evaluate19 as E19
from ..consensus_w13 import measures13 as M13
from . import EVALUATE20_VERSION

RX_DELTA = re.compile(r"あと\s*\d|もう\s*\d|\d+\s*(?:本|基|台|席|か所|箇所|区画)\s*(?:増や|追加|足[しす])|追加で\s*\d")
RX_EACH = re.compile(r"ずつ|それぞれ|各\s*\d")
RX_MAINTAIN20 = re.compile(r"(?:今|いま)の(?:数|本数|台数|席数|広さ|面積)?のまま|現状のまま|今のまま")
UNITS = dict({k: v["unit"] for k, v in M13.ITEMS13.items()}, seats="席", rest_seats="席", bench_count="台", lawn_area="m2", event_area="m2", surf_paved="m2", surf_lawn="m2")
UNIT_ALIASES = {"箇所": "か所"}


def _part_of(text, matched):
    t = E18._n(text)
    for sent in re.split(r"[。！!？?]", t):
        if matched and matched in sent:
            return sent
    return t


def guard_of(wish, text):
    """一つの希望の数量の読みの保護。戻り値: (理由の一覧, 維持の語があるか)。"""
    reasons = []
    q = wish.get("quantity")
    part = _part_of(text, wish.get("matched"))
    if q:
        if RX_DELTA.search(part):
            reasons.append("delta_not_total（増分の数量。合計の水準として当てない）")
        if RX_EACH.search(part):
            reasons.append("per_scope_each（範囲ごとの数量。一つの範囲の水準として当てない）")
        u = UNIT_ALIASES.get(q.get("unit"), q.get("unit"))
        exp = UNITS.get(wish.get("item"))
        if exp is None:
            reasons.append("unit_unknown（項目の単位の定義がない。水準として当てない）")
        elif u != exp:
            reasons.append(f"unit_mismatch（数量の単位 {u}・項目 {wish.get('item')} の単位 {exp}）")
    return reasons, bool(RX_MAINTAIN20.search(part))


def focus_public20(utterances, person, step_round):
    fp = E19.focus_public19(utterances, person, step_round)
    texts = {u["utterance_id"]: u["text"] for u in utterances}
    wishes = []
    for w in fp.get("wishes") or []:
        w = dict(w)
        rs, mt = guard_of(w, texts.get(w.get("utterance_id"), ""))
        w["level_guard20"] = rs or None
        if mt and w.get("direction") == "+":
            w["direction_v19"], w["direction"] = "+", "maintain"
            w["direction_note20"] = "維持の語（〜のまま）。増やす希望にしない"
        wishes.append(w)
    fp = dict(fp, wishes=wishes, version=EVALUATE20_VERSION, evaluate19_version=fp.get("version"))
    if fp.get("item") is None:
        return fp
    w = next((x for x in wishes if x["item"] == fp["item"]), None)
    if w is not None and w.get("level_guard20") and fp.get("level19"):
        fp["level19_v19"], fp["level19"] = fp["level19"], None
        fp["level_guard20"] = w["level_guard20"]
    if w is not None and w.get("direction_v19") and fp.get("direction") == "+":
        fp["direction_v19"], fp["direction"] = "+", "maintain"
    return fp


def level_if_focus(wish, guarded=True):
    """その希望が重点になった時に当てる水準（評価側）。保護で当てない時は None と理由。"""
    q = wish.get("quantity")
    if not q:
        return None, None
    if guarded and wish.get("level_guard20"):
        return None, wish["level_guard20"]
    return {"value": q["value"], "unit": q.get("unit"), "bound": q.get("bound") or "min"}, None


# ------------------------------------------------------------------------------------ 必要条件の初回充足と公開の明示受容（評価側）
SA_CLASSES = {"sufficient_and_accepted": "必要条件を満たした後に、満たした案へ明示受容", "sufficient_not_accepted": "必要条件を満たした案があるが、満たした案への明示受容がない（未受容）",
              "not_sufficient": "必要条件を満たす有効案がない（未充足）", "unmeasurable": "必要条件のどれかを測れない有効案があり、充足を決められない（評価不能）",
              "missing": "技術失敗で対話が止まり、その後を観測していない（欠測）", "no_conditions": "評価側の条件がない"}


def sufficiency_acceptance20(measurer, conditions, pub, strip=None):
    """人物ごとに、評価側の必要条件の初回充足の試行と、公開の明示受容の試行を別々に記録する。発話されていない希望や心理は推し量らない。
    pub: 公開の欄だけ（utterances・proposals・attempt_log・terminated）。strip: 配置の前処理（形の候補の除去など）。"""
    st = {p["proposal_id"]: p["state"] for p in pub["proposals"] if p.get("valid") and p.get("state")}
    rn = lambda u: int(str(u["round"]).replace("round", ""))  # noqa: E731
    valid = [a["proposal_id"] for a in pub["attempt_log"] if a.get("valid")]
    term = pub.get("terminated") or {}
    persons = sorted({c["person"] for c in conditions} | {u["person"] for u in pub["utterances"]})
    out = {}
    for q in persons:
        cs = [c for c in conditions if c["person"] == q]
        rows = []
        for aid in valid:
            s_ = strip(st[aid]) if strip else st[aid]
            vals = {c["id"]: measurer.value(s_, c["item"], c.get("scope")) for c in cs}
            met = {c["id"]: E18.cond_status(vals[c["id"]], c) for c in cs}
            allm = (False if any(v is False for v in met.values()) else None if any(v is None for v in met.values()) else True) if cs else None   # 測れない条件があり、満たさない条件がない時は不明（None）
            rows.append({"attempt": aid, "values": vals, "met": met, "all_met": allm, "unmeasurable": [k for k, v in met.items() if v is None]})
        first = next((r["attempt"] for r in rows if r["all_met"]), None)
        mine = [u for u in pub["utterances"] if u["person"] == q]
        acc = [{"utterance_id": u["utterance_id"], "to": u.get("reaction_to"), "round": rn(u), "valid_target": u.get("reaction_to") in valid,
                "target_all_met": next((r["all_met"] for r in rows if r["attempt"] == u.get("reaction_to")), None),
                "remaining_wishes_in_utterance": [{"item": w["item"], "scope": w.get("scope"), "direction": w.get("direction")} for w in E18.wishes_of(u.get("text") or "")]}
               for u in mine if u.get("reaction_choice") == "accept"]
        acc_ok = [x for x in acc if x["valid_target"] and x["target_all_met"]]
        a_round = {a["proposal_id"]: rn(a) for a in pub["attempt_log"]}   # 試行は、その巡の発話の後に作られる（反応は次の巡）
        after_first = [] if first is None else [u["utterance_id"] for u in mine if rn(u) > a_round[first] and (u.get("reaction_choice") in ("request_change", "conditional_accept") or E18.wishes_of(u.get("text") or ""))]
        if not cs:
            cls = "no_conditions"
        elif term.get("reason") == "technical_failure" and not acc_ok:
            cls = "missing"
        elif first is not None:
            cls = "sufficient_and_accepted" if acc_ok else "sufficient_not_accepted"
        elif any(r["unmeasurable"] for r in rows):
            cls = "unmeasurable"
        else:
            cls = "not_sufficient"
        out[q] = {"class": cls, "first_sufficiency_attempt": first, "explicit_accepts": acc, "first_accept_of_sufficient": acc_ok[0]["utterance_id"] if acc_ok else None,
                  "accepted_without_sufficiency": [x["utterance_id"] for x in acc if x["valid_target"] and x["target_all_met"] is False], "accept_to_invalid_or_unknown": [x["utterance_id"] for x in acc if not x["valid_target"]],
                  "requests_after_first_sufficiency": after_first, "all_accept_proposal": term.get("proposal_id") if term.get("reason") == "all_explicit_accept" else None,
                  "termination": term.get("reason"), "last_reaction": next(({"choice": u.get("reaction_choice"), "to": u.get("reaction_to")} for u in reversed(mine) if u.get("reaction_choice")), None),
                  "unobserved_after_end": "終了後の反応・充足は観測しない（推し量らない）", "per_attempt": rows,
                  "ideal_correspondence": "理想配置との差は別の欄（V20-6 の補助指標案）。ここでは合算しない"}
    return out
