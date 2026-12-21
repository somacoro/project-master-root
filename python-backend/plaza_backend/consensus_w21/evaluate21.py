"""独立評価の局所修正（pw-evaluate-v21、開発版・未採用。評価側だけで使う）。evaluate18〜20 は変えない。支援側（pipeline21・support21・runner）からは読まない。

v20 からの差（依頼【3】②）: 一時的な優先・今回限りの希望の有効期間を、公開の履歴（発話・提案試行の有効／無効）だけから判定する。
  ・発話の時点（巡）と、適用できる期間（その巡の提案試行から、次の有効案〔変更なしの有効案を含む〕が出るまで）を分けて記録する
  ・evaluate18〜20 は、今回限りの表明を「述べた巡だけ」有効としていた。配置のない試行が続く間は、同じ基準案への依頼がまだ応えられていないので、次の有効案が出るまで有効として読む（開発上の第一候補。未採用）
  ・撤回・言い直しは、evaluate18 の規則（後の発話が前の同じ対・同じ項目を置き換える。取り下げの語）をそのまま使う
  ・支援側の内部記録（人物別記録・重み・有効な依頼）は入力に取らない
"""
from ..consensus_w20 import evaluate20 as E20
from . import EVALUATE21_VERSION

WINDOW_RULE21 = "今回限りの表明は、述べた巡の提案試行から、次の有効案（変更なしの有効案を含む）が出るまで有効。配置のない試行をまたぐ"


def _rn(x):
    return int(str(x).replace("round", ""))


def window21(attempt_log, step_round):
    """step_round の提案試行に効く『有効案の出ていない区間』の最初の巡。attempt_log: 公開の試行の記録（round・valid）。
    巡 j の試行は巡 j の発話の後に作られる。巡 w..step_round−1 の試行が全て配置なし（無効）なら、巡 w の今回限りの表明は step_round の試行にも効く。"""
    valid = {_rn(a["round"]): bool(a.get("valid")) for a in attempt_log or []}
    w = step_round
    while w - 1 >= 0 and (w - 1) in valid and not valid[w - 1]:
        w -= 1
    return w


def focus_public21(utterances, person, step_round, attempt_log=None):
    """公開の原発話からの重点の判定（evaluate20 の保護つき）に、有効期間の区間を足す。戻り値に window21（区間）・stated_round21（重点の根拠の発話の巡）・carried21（述べた巡より後の試行に効いているか）を足す。"""
    w = window21(attempt_log, step_round)
    if w == step_round:
        fp = E20.focus_public20(utterances, person, step_round)
    else:
        us = [dict(u, round=(step_round if w <= _rn(u["round"]) <= step_round else _rn(u["round"]))) for u in utterances]
        fp = E20.focus_public20(us, person, step_round)
    actual = {u["utterance_id"]: _rn(u["round"]) for u in utterances}
    basis = fp.get("basis") or []
    basis = basis if isinstance(basis, list) else [basis]
    st = sorted({actual[b] for b in basis if b in actual})
    fp = dict(fp, version=EVALUATE21_VERSION, evaluate20_version=fp.get("version"), window21={"from_round": w, "to_round": step_round, "rule": WINDOW_RULE21},
              stated_round21=st or None, carried21=bool(st) and max(st) < step_round and fp.get("validity") in ("this_turn", "unknown"))
    return fp


def focus_timeline21(utterances, person, attempt_log, n_rounds):
    """巡ごとの重点（v20 の読みと v21 の読み）。評価側の有効期間の判定の記録。"""
    rows = []
    for s in range(n_rounds):
        f20 = E20.focus_public20(utterances, person, s)
        f21 = focus_public21(utterances, person, s, attempt_log)
        rows.append({"step_round": s, "v20": {"item": f20.get("item"), "category": f20.get("category"), "validity": f20.get("validity")},
                     "v21": {"item": f21.get("item"), "category": f21.get("category"), "validity": f21.get("validity"), "window": f21["window21"], "stated_round": f21.get("stated_round21"), "carried": f21.get("carried21"),
                             "over": next((p_["b"] for p_ in f21.get("pairs") or [] if p_.get("a") == f21.get("item")), None)}})
    return rows


def this_turn_requests21(wishes_of, utterances, person, attempt_log, proposals, initial_state, measurer, strip=None):
    """公開の発話の今回限りの希望（語の規則 wishes_of と『今回は』などの語）について、述べた時点の基準案と、その後の最初の有効案で、項目の値が述べた向きに変わったかを測る（評価側。支援側の記録は使わない）。
    戻り値: [{utterance_id, stated_round, item, scope, direction, base, next_valid, value_base, value_next, outcome}]。outcome: improved・unchanged・worsened・no_valid_proposal・unmeasurable。"""
    from ..consensus_w18 import evaluate18 as E18
    st = {p["proposal_id"]: p["state"] for p in proposals if p.get("valid") and p.get("state")}
    st["P000"] = initial_state
    att = sorted(attempt_log or [], key=lambda a: _rn(a["round"]))
    out = []
    for u in utterances:
        if u["person"] != person or not u.get("text") or not E18.RX_THIS.search(E18._n(u["text"])):
            continue
        r = _rn(u["round"])
        base = "P000"
        for a in att:
            if _rn(a["round"]) < r and a.get("valid"):
                base = a["proposal_id"]
        nxt = next((a["proposal_id"] for a in att if _rn(a["round"]) >= r and a.get("valid")), None)
        for w in wishes_of(u["text"]):
            _, mt = E20.guard_of(w, u["text"])
            if mt and (w.get("direction") or "+") == "+":
                w = dict(w, direction="maintain")                     # 『今のまま』などの維持の語（evaluate20 の保護と同じ読み）
            row = {"utterance_id": u["utterance_id"], "stated_round": r, "item": w["item"], "scope": w.get("scope"), "direction": w.get("direction") or "+", "quantity_stated": bool(w.get("quantity")), "base": base, "next_valid": nxt,
                   "no_layout_attempts_between": [a["proposal_id"] for a in att if _rn(a["round"]) >= r and not a.get("valid") and (nxt is None or a["proposal_id"] < nxt)]}
            if nxt is None:
                out.append(dict(row, value_base=None, value_next=None, outcome="no_valid_proposal"))
                continue
            f = (lambda s: strip(s)) if strip else (lambda s: s)
            try:
                vb, vn = measurer.value(f(st[base]), w["item"], w.get("scope")), measurer.value(f(st[nxt]), w["item"], w.get("scope"))
            except Exception:  # noqa: BLE001
                vb = vn = None
            if vb is None or vn is None:
                out.append(dict(row, value_base=vb, value_next=vn, outcome="unmeasurable"))
                continue
            d = row["direction"]
            oc = ("improved" if vn > vb + EPS21 else "worsened" if vn < vb - EPS21 else "unchanged") if d == "+" else ("improved" if vn < vb - EPS21 else "worsened" if vn > vb + EPS21 else "unchanged") if d == "-" else (
                "worsened" if vn < vb - EPS21 else "unchanged")
            out.append(dict(row, value_base=vb, value_next=vn, outcome=oc))
    return out


EPS21 = 1e-9
