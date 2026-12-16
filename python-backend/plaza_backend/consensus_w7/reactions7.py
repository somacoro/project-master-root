"""受容の判定（pw-reactions-restatement-v1、開発版。O-pw35 の別版）。公開発話・確定イベント・保存した I′ の生応答（止まった証拠の種類と span）だけを使う。
評価側の照合ラベル・本人役の自己申告は引数にない（使えない）。

v6（reactions6）の反例（R2 の保存記録。analysis/spatial_step2_pw_v7.py accept）:
  「この案を受け入れます。…芝生の周りを歩ける通り道は空けておきたいです」のように、最新案への明示受容と同じ発話で、評価項目にない既出の希望に触れると、
  未対応の印（unsupported）が付いて解釈保留になり、受容に数えなかった（見逃し）。一方、未対応を一律に無視すると、同じ形の発話に入った新しい要望も受容になる。
v7 の扱い: 受容と同じ巡の、その人の他の証拠を 1 件ずつ分ける。
  statement    … 十分性・強調・許容・不要の表明（妨げない。v6 と同じ）
  new_request  … 使える操作目標（増やす・減らす・数量）・復元の依頼・使える移動の依頼で、仮定の語がないもの
  hypothetical … 証拠の span か、その span を含む文に、仮定の語（なら・のであれば・場合 など）がある。現在の案への依頼ではなく、今後の変更についての条件
  restated     … 上のどれでもなく、内容語（漢字の連続と 2 文字以上のカタカナの連続）が全て、同じ本人のそれより前の公開発話に現れ、否定・取り下げの語がない
  unmatched    … 上のどれでもない（既出と確認できない。新しい内容か言い換えかを、公開情報の照合では判定できない）
  検証で止まった証拠は、生応答の種類が反応（保留・修正要求・条件付き受容）なら reaction_unresolved、それ以外は種類と span で上と同じに分ける
一人の状態（最新の有効案 latest に対して）。上から順に当てはめる:
  accept_with_request            … 最新案への受容と、最新案への保留・修正要求・条件付き受容が併存（v6 と同じ）
  accept_with_new_request        … 新しい変更要求を伴う受容
  reaction_target_unresolved     … 対象の決まらない保留・修正要求・条件、または止まった反応がある
  accept_with_unmatched_content  … 既出と確認できない内容を伴う受容（判定不能。受容に数えない）
  accept_with_hypothetical       … 今後の変更についての条件を伴う受容
  accept_restated                … 既出希望の再言及を伴う受容
  accept                         … 最新案への明示受容だけ
  受容の表明がない場合・旧案への受容・対象未確定・技術失敗・無回答は v6 と同じ
合意による終了（variant）: V1 … 全員が accept・accept_restated・accept_with_hypothetical ／ V1s … 全員が accept・accept_restated。latest が P000 の時は終了しない。
限界: 内容語の一致は言い換えを拾えない（unmatched に入る）。同じ語で意味が逆の発話は、否定の語の表でしか防げない。他の人の発話にだけある語は既出にしない。
"""
import re
import unicodedata

from ..consensus_w5.reactions5 import REQUEST_KINDS, WISH_CHANGE_CLASSES
from ..consensus_w6 import reactions6 as RX6
from . import REACTIONS7_VERSION

RX_TOKEN = re.compile(r"[一-龥々]+|[ァ-ヶー]{2,}")
RX_HYPO = re.compile(r"なら|のであれば|とすれば|としたら|場合")
RX_NEG = re.compile(r"なくて(?:も)?(?:いい|よい|良い|構|かま)|不要|いらな|要らな|やめ|取り下げ|撤回|構いません|かまいません")
STATEMENT_KINDS = ("sufficiency", "emphasis", "tolerance", "not_required", "level_goal")
ACCEPT_SETS = {"V1": ("accept", "accept_restated", "accept_with_hypothetical"), "V1s": ("accept", "accept_restated")}
REACTION_RAW = ("hold", "revise_request", "conditional_acceptance")


def nfkc(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))


def tokens(span):
    return RX_TOKEN.findall(nfkc(span))


def coverage(span, prior_text):
    """内容語が、同じ本人の先行する公開発話に全て現れるか。戻り値: {covered, tokens, missing, negation}。"""
    toks = tokens(span)
    prior = nfkc(prior_text)
    missing = [t for t in toks if t not in prior]
    neg = bool(RX_NEG.search(nfkc(span)))
    return {"covered": bool(toks) and not missing and not neg, "tokens": toks, "missing": missing, "negation": neg, "no_content_tokens": not toks}


def sentence_of(text, span):
    t, s = nfkc(text), nfkc(span)
    i = t.find(s)
    if i < 0:
        return s
    a = t.rfind("。", 0, i) + 1
    b = t.find("。", i + len(s))
    return t[a:(b + 1 if b >= 0 else len(t))]


def is_hypothetical(text, span):
    """span の中、または span を含む文の、span より前の部分に仮定の語があるか。"""
    s = nfkc(span)
    if RX_HYPO.search(s):
        return True
    sent = sentence_of(text, span)
    i = sent.find(s)
    return bool(i > 0 and RX_HYPO.search(sent[:i]))


def classify_evidence(kind, span, text, prior_text, usable=None, direction=None, goal_type=None, record_class=None, raw_type=None):
    """受容と同じ巡の証拠 1 件の区分。"""
    if raw_type in REACTION_RAW:
        return {"class": "reaction_unresolved"}
    k = kind
    if k is None and raw_type is not None:         # 検証で止まった証拠: 生応答の種類から読む
        k = {"op_request": "op_goal", "restore_request": "restore_request", "wish": "wish", "sufficiency": "sufficiency", "emphasis": "emphasis", "tolerance": "tolerance",
             "not_required": "not_required", "acceptance": "acceptance"}.get(raw_type, "unsupported")
        usable = direction in ("+", "-") if k == "op_goal" else usable
    if k == "acceptance":
        return {"class": "acceptance_duplicate"}
    if k in STATEMENT_KINDS:
        return {"class": "statement"}
    hypo = is_hypothetical(text, span)
    if k in REQUEST_KINDS and usable and not (k == "op_goal" and direction == "maintain" and goal_type in (None, "direction")):
        return {"class": "hypothetical" if hypo else "new_request"}
    if hypo:
        return {"class": "hypothetical"}
    cv = coverage(span, prior_text)
    if k == "wish" and record_class in ("restated", "restated_maintain", "repeat"):
        return {"class": "restated", "by": "record_class", "coverage": cv}
    return {"class": "restated" if cv["covered"] else "unmatched", "coverage": cv}


def person_status7(rows, classes_by_event, latest, interp_by_utt, has_utterance, texts_by_utt, prior_text, raw_rejected_by_utt=None):
    """rows: その巡・その人の確定イベントの行。texts_by_utt: その巡のその人の発話ID → 本文。prior_text: 同じ本人のそれより前の公開発話の連結。
    raw_rejected_by_utt: 発話ID → 検証で止まった生応答の証拠 [{type, span, direction}]（なければ、止まった証拠は判定不能として扱う）。"""
    s6, basis = RX6.person_status6(rows, classes_by_event, latest, interp_by_utt, has_utterance)
    basis = dict(basis, v6_status=s6, version=REACTIONS7_VERSION)
    if not basis.get("acceptance_of_latest"):
        return s6, basis                                       # 受容の表明がない・技術失敗・無回答・旧案への受容などは v6 と同じ
    on = basis.get("on_latest") or {}
    if any(on.get(k) for k in ("hold", "revise", "conditional_accept")):
        basis["blocked_by"] = [k for k in ("hold", "revise", "conditional_accept") if on.get(k)]
        return "accept_with_request", basis
    detail = []
    for r in rows:
        e = r["event"]
        k = e["kind"]
        if k in ("acceptance", "plan_reaction"):
            continue
        text = texts_by_utt.get(r["utterance_id"], "")
        if k == "clarification" and e.get("validation_rejected"):
            raws = (raw_rejected_by_utt or {}).get(r["utterance_id"])
            if raws is None:
                raws = e.get("rejected_raw") or [{"type": None, "span": None, "direction": None} for _ in e.get("rejected") or []]
            for x in raws:
                if not x.get("type") and not x.get("span"):
                    detail.append({"event_id": r["event_id"], "kind": "validation_rejected", "class": "unmatched", "note": "止まった証拠の中身が分からない"})
                    continue
                c = classify_evidence(None, x.get("span"), text, prior_text, direction=x.get("direction"), raw_type=x.get("type"))
                detail.append(dict(c, event_id=r["event_id"], kind=f"rejected:{x.get('type')}", span=x.get("span")))
            continue
        c = classify_evidence(k, e.get("span"), text, prior_text, usable=e.get("usable", k in ("op_goal", "restore_request")), direction=e.get("direction"), goal_type=e.get("goal_type"),
                              record_class=classes_by_event.get(r["event_id"]))
        if k in ("wish", "wish_scope_change", "withdrawal") and classes_by_event.get(r["event_id"]) in WISH_CHANGE_CLASSES and c["class"] in ("unmatched",):
            c = dict(c, **{"class": "new_request", "by": "wish_change_class"})
        detail.append(dict(c, event_id=r["event_id"], kind=k, span=e.get("span")))
    classes = [d["class"] for d in detail]
    basis["evidence_classes"] = detail
    if "new_request" in classes:
        basis["blocked_by"] = ["new_request"]
        return "accept_with_new_request", basis
    if any((basis.get("target_unresolved") or {}).values()) or "reaction_unresolved" in classes:
        basis["blocked_by"] = ["reaction_target_unresolved"]
        return "reaction_target_unresolved", basis
    if "unmatched" in classes:
        basis["blocked_by"] = ["unmatched_content"]
        return "accept_with_unmatched_content", basis
    basis["blocked_by"] = []
    if "hypothetical" in classes:
        return "accept_with_hypothetical", basis
    if "restated" in classes:
        return "accept_restated", basis
    return "accept", basis


def decide7(latest, statuses, variant="V1"):
    ok_set = ACCEPT_SETS[variant]
    ok = latest not in (None, "P000") and bool(statuses) and all(s in ok_set for s, _ in statuses.values())
    return {"version": REACTIONS7_VERSION, "variant": variant, "latest_proposal_id": latest, "terminate": ok, "reason": "all_accept_latest" if ok else None,
            "statuses": {p: s for p, (s, _) in statuses.items()}, "basis": {p: b for p, (_, b) in statuses.items()},
            "not_accepting": sorted(p for p, (s, _) in statuses.items() if s not in ok_set),
            "note": "記録上の終了条件の判定。人が実際に受容したという意味ではない"}
