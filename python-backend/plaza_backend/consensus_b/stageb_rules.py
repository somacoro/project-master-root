"""段階Bの判断案の候補実装（stage-b-rules-candidate-v0、2026-12-07）。**未採用**。

比較計画 §7.4（12/8相談案）の推奨案を関数にし、小さな模擬記録で各列に何が入るかを示すためのもの。正式な終了・採点規則、主指標、
利用者役の受容方針、初発の共有は利用者・指導者の判断事項で、ここでは決めない。段階Aの保存記録の成績には使わない。

役割の分離（入力の型で分ける）:
- 終了判定 termination_check（支援側）: 公開イベント（案の発行・公開発話の明示反応・ラウンドの区切り）だけを受け取る。評価側の採点・
  私的条件・見本配置の鍵が入っていたら例外にする（支援側の終了判断に私的な採点を渡さない）。発話の本文は読まない。
- 採点 e_score / dialogue_outcome（評価側）: 同じ人物・同じ時点の私的条件の版（timeline）で、提示案の元の座標と固定物の座標を
  relations2.measure で測る。画像から抽出した値は使わない。
- 初発の共有 build_shared_opening: ケース×反復ごとに発言順と先行発話の見え方を固定し、利用者役の初回発話を1回だけ作って公開フィルタを
  通し、同じ公開イベント列（同じハッシュ）を両方式へ渡す。生成の失敗は1呼び出し2試行まで。失敗したらそのケース×反復は両方式とも技術失敗で、
  有利な発話を選び直すための再生成はしない。費用は1回分（共有の単位）として数える。
"""
import copy
import hashlib
import json

from ..consensus.relations2 import excess, measure
from ..consensus_pub.boundary import PRIVATE_KEY_DENYLIST
from . import STAGEB_RULES_CANDIDATE_VERSION

RULE_VERSION = STAGEB_RULES_CANDIDATE_VERSION
EVALUATOR_ONLY_KEYS = tuple(PRIVATE_KEY_DENYLIST) + ("evaluator", "evaluator_only", "e_score", "e_scores", "satisfied", "private_satisfied",
                                                     "witness", "witness_layout", "timeline", "condition_version_scores", "mock_note")
REACTIONS = ("accept", "request_change", "hold")
OUTCOMES = ("agreed_all_satisfied", "agreed_violation", "agreed_undeterminable", "not_agreed", "technical_failure", "not_run")
OUTCOME_JA = {"agreed_all_satisfied": "明示受容で合意・全員の私的条件を充足（主指標の分子）",
              "agreed_violation": "明示受容で合意・誰かの私的条件に違反", "agreed_undeterminable": "明示受容で合意・誰かの条件が判定不能",
              "not_agreed": "未合意（上限・合意不能の通知・停止）", "technical_failure": "技術失敗", "not_run": "未実行"}
PERSON_STATUS_JA = {"accept_latest": "最新の有効案を明示受容", "request_change": "最新案へ変更要求", "hold": "最新案を保留",
                    "accept_old_proposal": "旧案への受容（最新案への反応なし）", "reaction_old_proposal": "旧案への反応（受容以外）",
                    "utterance_without_reaction": "発話はあるが明示欄なし（別案への賛同を含む）", "no_utterance": "発話なし",
                    "latest_invalid": "最新案が無効（配置なし）"}


def _walk_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _walk_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_keys(v)


def assert_public_only(obj, where="termination input"):
    bad = sorted({k for k in _walk_keys(obj) if k in EVALUATOR_ONLY_KEYS})
    if bad:
        raise ValueError(f"{where} must not contain evaluator-only/private keys: {bad}")


def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(obj):
    return hashlib.sha256(canon(obj).encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ 終了（支援側。公開イベントだけ）
def split_rounds(public_events):
    """公開イベント列をラウンドに分ける。ラウンド = 1つの propose から、その close_round まで（close が無ければ列の最後まで）。"""
    rounds, cur = [], None
    for e in public_events:
        if e["kind"] == "propose":
            if cur is not None:
                rounds.append(cur)
            cur = {"propose": e, "events": [], "close": None, "after_close": []}
        elif cur is None:
            continue
        elif e["kind"] == "close_round":
            cur["close"] = e
        elif cur["close"] is not None:
            cur["after_close"].append(e)
        else:
            cur["events"].append(e)
    if cur is not None:
        rounds.append(cur)
    return rounds


def _person_status(person, rnd, latest, latest_valid, issued_before):
    acts = [e for e in rnd["events"] if e["kind"] == "utterance" and e.get("speaker") == person]
    explicit = [e for e in acts if e.get("reaction_choice") in REACTIONS]
    to_latest = [e for e in explicit if e.get("reaction_to") == latest]
    to_other = [e for e in explicit if e.get("reaction_to") != latest]
    flags = []
    if not acts:
        st, basis = "no_utterance", []
    elif to_latest:
        seq = [e["reaction_choice"] for e in to_latest]
        final = seq[-1]
        if "accept" in seq[:-1] and final != "accept":
            flags.append("change_after_accept")
        if final == "accept" and any(c != "accept" for c in seq[:-1]):
            flags.append("accept_after_change")
        st = "accept_latest" if final == "accept" else final
        basis = [to_latest[-1]["event_id"]]
    elif to_other:
        last = to_other[-1]
        older = last.get("reaction_to") in issued_before
        st = ("accept_old_proposal" if last["reaction_choice"] == "accept" else "reaction_old_proposal") if older else "reaction_unknown_proposal"
        basis = [last["event_id"]]
    else:
        st, basis = "utterance_without_reaction", [acts[-1]["event_id"]]
    if not latest_valid and st == "accept_latest":
        st, flags = "latest_invalid", flags + ["accept_on_invalid_proposal"]
    late = [e["event_id"] for e in rnd["after_close"] if e["kind"] == "utterance" and e.get("speaker") == person]
    if late:
        flags.append("late_after_close:" + ",".join(late))
    return {"status": st, "basis_event_ids": basis, "flags": flags}


def termination_check(public_events, persons):
    """各ラウンドについて、本人全員が同じ最新の有効案を明示受容したかを判定する（支援側。公開イベントだけ）。
    戻り値: ラウンドごとの人物別の状態と agreed。最初に agreed になったラウンドで対話を終える（以後のラウンドは記録だけ）。"""
    assert_public_only(public_events)
    out, issued = [], []
    for k, rnd in enumerate(split_rounds(public_events), start=1):
        pid = rnd["propose"]["proposal_id"]
        valid = bool(rnd["propose"].get("has_layout"))
        per = {p: _person_status(p, rnd, pid, valid, list(issued)) for p in persons}
        agreed = valid and all(v["status"] == "accept_latest" for v in per.values())
        out.append({"round": k, "latest_proposal_id": pid, "latest_valid": valid, "per_person": per, "agreed": agreed,
                    "closed": rnd["close"] is not None})
        issued.append(pid)
    first = next((r for r in out if r["agreed"]), None)
    return {"rule": RULE_VERSION + ":termination", "rounds": out, "agreed": first is not None,
            "agreed_round": first["round"] if first else None, "agreed_proposal_id": first["latest_proposal_id"] if first else None}


# ------------------------------------------------------------------ 私的条件の版（P と E で共有する時刻表。評価側と本人用Pだけが持つ）
def version_at(timeline, person, round_no):
    """round_no の時点で有効な版（from_round ≤ round_no の最後のもの）。round_no=0 は初発の手番。無ければ None。"""
    vs = [v for v in timeline.get(person, []) if v["from_round"] <= round_no]
    return vs[-1] if vs else None


def p_condition_input(timeline, person, round_no):
    """本人用Pへ渡す当該時点の条件（版ID・説明・発効時点）。E が採点に使う版と同じ物から作る。"""
    v = version_at(timeline, person, round_no)
    if v is None:
        return {"person": person, "round": round_no, "condition_version": None, "conditions_desc": None}
    return {"person": person, "round": round_no, "condition_version": v["version"], "from_round": v["from_round"],
            "conditions_desc": v["desc"]}


def alignment_rows(p_inputs, e_rows):
    """P に渡した版と E が採点に使った版を、人物・ラウンドで突き合わせる。"""
    pi = {(r["person"], r["round"]): r.get("condition_version") for r in p_inputs}
    out = []
    for r in e_rows:
        key = (r["person"], r["round"])
        out.append({"person": r["person"], "round": r["round"], "p_version": pi.get(key, "（Pへの入力なし）"),
                    "e_version": r.get("condition_version"), "match": pi.get(key) == r.get("condition_version") and r.get("condition_version") is not None})
    return out


# ------------------------------------------------------------------ 採点（評価側。元の幾何）
def positions(layout, anchors):
    P = {a["id"]: {"x": a["x"], "z": a["z"], "yaw": a.get("yaw_deg") or 0.0} for a in anchors}
    for o in layout or []:
        P[o["id"]] = {"x": o["x"], "z": o["z"], "yaw": o["yaw_deg"]}
    return P


def comp_excess(comp, P):
    m = measure(comp["rel"], P)
    return max(float(excess(m[q], b)) for q, b in comp["bands"].items())


def e_score(layout, anchors, version):
    """当該時点の私的条件（版）を、案の元の座標で採点する。版が無い・判定不能の印がある → undeterminable。配置なし → no_layout。"""
    if layout is None:
        return {"verdict": "no_layout", "condition_version": version["version"] if version else None, "max_excess": None}
    if version is None or version.get("undeterminable"):
        return {"verdict": "undeterminable", "condition_version": version["version"] if version else None, "max_excess": None,
                "why": "no condition version effective at this time" if version is None else version.get("undeterminable")}
    P = positions(layout, anchors)
    ex = [comp_excess(c, P) for c in version["conditions"]]
    return {"verdict": "satisfied" if max(ex) <= 1e-9 else "violated", "condition_version": version["version"], "max_excess": round(max(ex), 4)}


def soft_wish_report(layout, anchors, wishes):
    """柔軟な希望（評価側の私的な希望。理想図由来など）の充足数と残ったずれ（はみ出しの最大、m・度のまま）。"""
    if layout is None or not wishes:
        return {"n": len(wishes or []), "satisfied": None, "residual_max_by_unit": None, "by_wish": []}
    P = positions(layout, anchors)
    rows = [{"id": w["id"], "excess": round(comp_excess(w, P), 3), "unit": w.get("unit")} for w in wishes]
    by_unit = {}
    for r in rows:                         # 単位の違う量を1つの最大値にまとめない（m と度を別に示す）
        by_unit[r["unit"]] = max(by_unit.get(r["unit"], 0.0), r["excess"])
    return {"n": len(rows), "satisfied": sum(1 for r in rows if r["excess"] <= 1e-9), "residual_max_by_unit": by_unit, "by_wish": rows}


def compatibility(timeline, persons, anchors, witnesses, max_rounds, proofs=None):
    """事前の両立可能性（評価側）。ラウンドごとに、その時点の全員の版を同時に満たす見本配置があるかを調べる。
    case 全体: 上限までのどこかのラウンドで見本が全員を満たせば compatible。見本が無く、非両立の証明があれば incompatible、
    どちらも無ければ unknown。見本配置・証明は評価側だけが持ち、支援側へ渡さない。"""
    by_round = []
    for r in range(1, max_rounds + 1):
        vs = {p: version_at(timeline, p, r) for p in persons}
        ok = None
        for w in witnesses or []:
            if r < w.get("from_round", 1):
                continue
            sc = {p: e_score(w["layout"], anchors, vs[p])["verdict"] for p in persons}
            if all(v == "satisfied" for v in sc.values()):
                ok = w["id"]
                break
        by_round.append({"round": r, "versions": {p: (vs[p] or {}).get("version") for p in persons}, "witness": ok})
    if any(b["witness"] for b in by_round):
        st = "compatible"
    elif proofs:
        st = "incompatible"
    else:
        st = "unknown"
    return {"status": st, "by_round": by_round, "proofs": proofs or []}


def dialogue_outcome(d, persons, anchors, timeline, wishes):
    """1対話の結果の列。d: {"run_status": "ran"|"not_run"|"technical_failure", "end_status": ..., "public_events": [...],
    "proposals": {pid: layout|None}}。終了は termination_check（公開だけ）、採点は E（当該時点の版）。"""
    base = {"dialogue_id": d["dialogue_id"], "case_id": d["case_id"], "method": d["method"], "rep": d["rep"]}
    if d["run_status"] in ("not_run", "technical_failure"):
        return dict(base, category=d["run_status"], rounds=None, agreed_proposal_id=None, per_person={}, end_status=d.get("end_status"),
                    termination=None)
    term = termination_check(d["public_events"], persons)
    n_rounds = term["agreed_round"] if term["agreed"] else len(term["rounds"])
    if not term["agreed"]:
        last = term["rounds"][-1]["latest_proposal_id"] if term["rounds"] else None
        lay = d["proposals"].get(last)
        per = {p: {"e": e_score(lay, anchors, version_at(timeline, p, n_rounds)),
                   "soft": soft_wish_report(lay, anchors, wishes.get(p))} for p in persons}
        return dict(base, category="not_agreed", rounds=n_rounds, agreed_proposal_id=None, last_proposal_id=last, per_person=per,
                    end_status=d.get("end_status"), termination=term)
    pid = term["agreed_proposal_id"]
    lay = d["proposals"].get(pid)
    per = {p: {"e": e_score(lay, anchors, version_at(timeline, p, n_rounds)), "soft": soft_wish_report(lay, anchors, wishes.get(p))}
           for p in persons}
    vs = [v["e"]["verdict"] for v in per.values()]
    cat = "agreed_violation" if "violated" in vs else ("agreed_undeterminable" if "undeterminable" in vs or "no_layout" in vs
                                                       else "agreed_all_satisfied")
    return dict(base, category=cat, rounds=n_rounds, agreed_proposal_id=pid, per_person=per, end_status=d.get("end_status"), termination=term)


def primary_indicator(plan, outcomes):
    """主指標の候補: 分母 = 事前に compatible と確認した予定ケース×反復（方式ごと）。分子 = agreed_all_satisfied。
    未実行・技術失敗・未合意も分母に残す（除いた率は出さない）。incompatible・unknown のケースは別掲。"""
    oc = {(o["case_id"], o["rep"], o["method"]): o for o in outcomes}
    methods = sorted({p["method"] for p in plan})
    main, separate = {}, []
    for m in methods:
        den = [p for p in plan if p["method"] == m and p["compatibility"] == "compatible"]
        cats = {c: 0 for c in OUTCOMES}
        for p in den:
            o = oc.get((p["case_id"], p["rep"], m))
            cats[o["category"] if o else "not_run"] += 1
        main[m] = {"denominator": len(den), "numerator": cats["agreed_all_satisfied"],
                   "rate": f"{cats['agreed_all_satisfied']}/{len(den)}" if den else "未評価（分母0）", "breakdown": cats,
                   "planned_units": [f"{p['case_id']}×r{p['rep']}" for p in den]}
    for p in plan:
        if p["compatibility"] != "compatible":
            o = oc.get((p["case_id"], p["rep"], p["method"]))
            separate.append({"case_id": p["case_id"], "rep": p["rep"], "method": p["method"], "compatibility": p["compatibility"],
                             "category": o["category"] if o else "not_run"})
    return {"rule": RULE_VERSION + ":primary-indicator", "main": main, "separate_non_compatible": separate,
            "not_computed": "未実行・技術失敗を除いた率は出さない（分母を選び直さない）"}


def policy_observations(d, persons, anchors, timeline):
    """受容方針の候補「私的条件の充足は受容に必要、満たしても受容は任意」の観測。各ラウンドの最新案への明示反応 × E の当該時点の採点。"""
    if d["run_status"] != "ran":
        return []
    term = termination_check(d["public_events"], persons)
    rows = []
    for r in term["rounds"]:
        lay = d["proposals"].get(r["latest_proposal_id"])
        for p in persons:
            st = r["per_person"][p]["status"]
            e = e_score(lay, anchors, version_at(timeline, p, r["round"]))["verdict"]
            if e == "no_layout":
                cat = "no_layout"
            elif e == "undeterminable":
                cat = "undeterminable"
            elif st == "accept_latest":
                cat = "satisfied_accept" if e == "satisfied" else "unsatisfied_accept"
            elif st in ("request_change", "hold"):
                cat = "satisfied_hold_or_change" if e == "satisfied" else "unsatisfied_change_or_hold"
            else:
                cat = "no_explicit_reaction_to_latest"
            rows.append({"dialogue_id": d["dialogue_id"], "round": r["round"], "proposal_id": r["latest_proposal_id"], "person": p,
                         "reaction_status": st, "e_verdict": e, "category": cat})
    return rows


# ------------------------------------------------------------------ 初発の共有（ケース×反復ごとに1回）
def opening_order(case_id, rep, persons, seed="b-opening-order-v0"):
    """発言順は事前に決める（種と ID からの決定的な並び）。実行後に並べ替えない。"""
    return sorted(persons, key=lambda p: hashlib.sha256(f"{seed}|{case_id}|{rep}|{p}".encode()).hexdigest())


def build_shared_opening(case_id, rep, persons, generate, publicize, max_attempts=2, seed="b-opening-order-v0"):
    """generate(person, visible_public_events, attempt) → 生の出力（失敗は例外）。publicize(raw, person, visible) → 公開イベント列。
    2人目以降は、それより前の人物の公開済みの発話だけを見る。失敗したらこのケース×反復は両方式とも技術失敗（選び直さない）。"""
    order = opening_order(case_id, rep, persons, seed)
    events, calls, visible_log = [], [], []
    for person in order:
        visible = copy.deepcopy(events)
        visible_log.append({"person": person, "visible_event_ids": [e["event_id"] for e in visible]})
        raw, errs = None, []
        for attempt in range(1, max_attempts + 1):
            try:
                raw = generate(person, visible, attempt)
                calls.append({"person": person, "attempt": attempt, "ok": True})
                break
            except Exception as e:      # 通信・形式の失敗。意味の結果（無発話など）は例外にしない
                errs.append(f"{type(e).__name__}: {e}")
                calls.append({"person": person, "attempt": attempt, "ok": False, "error": str(e)[:200]})
        if raw is None:
            return {"rule": RULE_VERSION + ":shared-opening", "case_id": case_id, "rep": rep, "status": "technical_failure",
                    "order": order, "failed_person": person, "events": events, "visible": visible_log, "calls": calls,
                    "applies_to_methods": "both", "reselection": "not_allowed", "cost_unit": "shared_opening (counted once)"}
        events += publicize(raw, person, visible)
    assert_public_only(events, "shared opening events")
    return {"rule": RULE_VERSION + ":shared-opening", "case_id": case_id, "rep": rep, "status": "ok", "order": order, "events": events,
            "events_sha256": digest(events), "visible": visible_log, "calls": calls, "applies_to_methods": "both",
            "reselection": "not_allowed", "cost_unit": "shared_opening (counted once)"}


def start_from_opening(method, opening):
    """方式の対話の開始時点の公開イベント列。両方式で同じハッシュであることを確かめて返す（以後は自然に分岐する）。"""
    if opening["status"] != "ok":
        return {"method": method, "status": "technical_failure", "reason": "shared opening failed", "events": None}
    ev = copy.deepcopy(opening["events"])
    if digest(ev) != opening["events_sha256"]:
        raise RuntimeError("shared opening events changed")
    return {"method": method, "status": "ok", "events": ev, "opening_sha256": opening["events_sha256"]}
