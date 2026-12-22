"""pw-dev-v23【1】: 発話・配置・反応の対応の修正と、v22 の保存記録の再照合（V23-1 link）。研究 API を使わない。

v22 の状態（v23/supplement_v22_trace の写し）と v22 の結果（v22 の v6_trace.json）を読み、対応付けと条件の読みだけを新しい規則で作り直す。提案・候補の列挙・採点はやり直さない。
v22 の結果は変えず、旧結果との差を全件保存する。
"""
import hashlib
import json
import lzma
import os
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20_dlg as DLG  # noqa: E402  読むだけ（K1〜K3 の候補の規則）
import spatial_step2_pw_v21_env as EN  # noqa: E402
import spatial_step2_pw_v23 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w22 import evaluate22 as EV22  # noqa: E402
from plaza_backend.consensus_w23 import evaluate23 as EV23  # noqa: E402
from plaza_backend.consensus_w23 import link23 as LK  # noqa: E402

V = M.V
PERSONS = ("X", "Y")
KEEP = M.OUT23 / "supplement_v22_trace"
TRACE22 = M.OUT22 / "runs/pw-v22-20261222a/v6/v6_trace.json"
SUPP22 = M.OUT22 / "runs/pw-v22-20261222a/v6/v6_stage_supplement.rerun1.json"
FILES_L = M.FILES + (__file__,)
IMPL_L = ("python-backend/plaza_backend/consensus_w23/link23.py", "python-backend/plaza_backend/consensus_w23/evaluate23.py", "python-backend/analysis/spatial_step2_pw_v23_link.py")

COND = {
    "request": "【1】",
    "purpose": "発話の時点の案への反応と、次の有効案への反応を分ける。配置の変化（K5）は次の有効案だけに結ぶ。公開の数量条件の最初の根拠・再言及・変更・期限を分け、配置のない試行でも基準案での既充足を残す。v22 の 7 対話の保存記録で、旧結果との差を全件示す",
    "source": "v23/supplement_v22_trace（v22 の状態の写し）、v22 の v6_trace.json（区分・分母・重点は写して照合し、再計算しない）",
    "rules": {"at_utterance": "発話に付いた反応は、発話の時点で見ていた案への反応", "next_valid": "発話の後に最初に提示された有効案（変更なしの有効案を含む）。配置のない試行は gap_attempts に残す", "reaction_to_next": "その有効案が最新だった間の、対象が一致する最初の反応。本人と他者を別に持つ",
              "unique": "同じ反応へ複数の発話が結ばれる時は、固有の鍵で 1 件と数える", "K5": "その発話で述べた希望の量を、次の有効案の基準案とその有効案で測る", "conditions": "条件の ID は最初の根拠の発話から作る。再言及では変えない。適用対象は基準案で満たしていた条件", "no_layout": "条件の存在を残し『次案なしのため判定不能』。適用対象なしとは分ける"},
    "expected_T4_round1_Y": {"at_utterance": ["P001", "request_change"], "gap": ["P002"], "next_valid": "P003", "own_reaction_to_next": ["round3-Y", "accept"], "other_reaction_to_next": ["round3-X", "accept"], "K5": {"attempt": "P003", "item": "seats", "result": "toward"}},
    "controls": ["C1 変更なしの有効案（配置は同じでも、反応の対象になる）", "C2 配置のない試行の後の再要求（二つの発話が同じ次の有効案・同じ反応へ結ばれ、固有の反応は 1 件）", "C3 全員の受容で終了した発話は次の案なし", "C4 配置のない試行が続いて終了（次の案なし・反応なし）", "C5 有効案の後、反応の前に技術失敗（反応未取得と技術失敗を分ける）", "C6 古い案への反応は、最新の案への反応に数えない", "C7 発話なし・反応の欄なしを分ける",
                 "C8 条件: 最初の根拠と再言及の区別・数量の変更・取り下げ・今回限りの期限・下限と上限の併存", "C9 条件: 配置のない試行で『次案なしのため判定不能』、適用対象なしとの区別、維持・喪失・測定不能", "C10 条件: 後の発話が同じ項目を別の範囲で述べても、元の範囲の条件を失わない"],
    "criteria": ["L1 T4 の round1-Y で、期待の 4 段（P001 への変更要求・P002 の配置なし・P003・P003 への反応）と K5 が区別される", "L2 7 対話の全発話で、発話の記録（見た案）と提示の履歴が一致する", "L3 K5 は全て次の有効案だけに結ばれ、配置のない試行の行が入らない。次の有効案がある巡 1 以降の発話に K5 の区分が付く", "L4 発話時の反応と次の有効案への反応が別の欄にあり、本人と他者を分けて持つ。固有の反応の件数が、反応つきの発話の件数を超えない",
                 "L5 T2 の数量条件の根拠が最初の発話（round0-Y）になり、再言及は別の欄にある", "L6 配置のない試行（T4 の P002）で、条件の存在と『次案なしのため判定不能』を区別できる（T4 に条件がない時は『条件の表明なし』）", "L7 区分・重点・分母の件数が v22 と同じ（対応付けの訂正で評価の区分を変えない）", "L8 旧結果との差が、定めた理由のどれかで全件説明できる（理由のない差が 0）", "L9 対照 C1〜C10 が期待どおり", "L10 B の未改善の代表例で、全改善候補の件数が v22 の補足と同じで、重なる理由と最初に順位が分かれる段を別々に出せる"],
    "not_claimed": "対応付けの訂正であり、改善の件数・方式の比較は変えない。人工的に固定した抽出と台本の反応の記録である",
}


def load_states():
    out = {}
    with tarfile.open(KEEP / "states_and_conditions.tar.xz") as t:
        for m in t.getmembers():
            if m.name.endswith("_state.json"):
                s = json.load(t.extractfile(m))
                out[f"{m.name.split('/')[0]}|{s['method']}"] = s
    return out


# ------------------------------------------------------------------------------------ 人工の対照
def mk_state(utts, atts, term=None, d="CT", m="FH"):
    """utts: [(巡, 人, 文, 反応, 対象)]。atts: [(巡, ID, 有効か, 区分)]。見た案は提示の履歴から作る（seen_checks23 の対照は別に行う）。"""
    al, base = [], "P000"
    for k, pid, ok, cls in atts:
        al.append({"proposal_id": pid, "round": f"round{k}", "valid": ok, "class": cls, "base": base})
        base = pid if ok else base
    us = []
    for k, p, t, ch, to, *oc in utts:
        sh = [a for a in al if int(a["round"][5:]) < k]
        us.append({"utterance_id": f"round{k}-{p}", "person": p, "round": k, "text": t, "reaction_choice": ch, "reaction_to": to, "about": next((a["proposal_id"] for a in reversed(sh) if a["valid"]), "P000"), "latest_attempt": sh[-1]["proposal_id"] if sh else None, "output_class": oc[0] if oc else None})
    return {"dialogue": d, "method": m, "utterances": us, "attempt_log": al, "terminated": term, "proposals": [{"proposal_id": a["proposal_id"], "valid": a["valid"], "state": a["proposal_id"] if a["valid"] else None} for a in al]}


def controls():
    A = lambda r: next(x for x in r["rows"])  # noqa: E731,F841
    row = lambda l, i: next(x for x in l["rows"] if x["utterance_id"] == i)  # noqa: E731
    O = [(0, "X", "席がほしいです。", None, None), (0, "Y", "木を植えたいです。", None, None)]  # noqa: E741
    out = {}
    s = mk_state(O + [(1, "X", "席を増やしてほしいです。", "request_change", "P001"), (1, "Y", "はい。", "accept", "P001"), (2, "X", "これでよいです。", "accept", "P002"), (2, "Y", "これでよいです。", "accept", "P002")], [(0, "P001", True, "proposed"), (1, "P002", True, "no_change")], {"reason": "all_explicit_accept", "round": "round2", "proposal_id": "P002"})
    l_ = LK.link_utterances23(s)
    r = row(l_, "round1-X")
    e = EV23.utterance_effects23(lambda st, i, sc: 3.0, s, "P000", l_)["round1-X"]
    out["C1"] = {"got": [r["next_valid"]["kind"], r["reactions_to_next"]["own"]["first"]["choice"], [x["result"] for x in e["effects"]]], "ok": r["next_valid"]["kind"] == "no_change" and r["reactions_to_next"]["own"]["first"]["choice"] == "accept" and [x["result"] for x in e["effects"]] == ["unchanged"]}
    out["C3"] = {"got": row(l_, "round2-X")["next_valid"], "ok": row(l_, "round2-X")["next_valid"] == {"status": "none", "reason": "terminated_all_explicit_accept"} and row(l_, "round2-X")["reactions_to_next"] is None}
    s = mk_state(O + [(1, "X", "席を増やしてほしいです。", "request_change", "P001"), (1, "Y", "はい。", "accept", "P001"), (2, "X", "もう少し席を増やしてほしいです。", "request_change", "P001"), (2, "Y", "はい。", "accept", "P001"), (3, "X", "よいです。", "accept", "P003"), (3, "Y", "よいです。", "accept", "P003")],
                 [(0, "P001", True, "proposed"), (1, "P002", False, "invalid_content"), (2, "P003", True, "proposed")], {"reason": "all_explicit_accept", "round": "round3", "proposal_id": "P003"})
    l_ = LK.link_utterances23(s)
    a, b = row(l_, "round1-X"), row(l_, "round2-X")
    rq = EV23.re_requests23(s, l_)
    key = a["reactions_to_next"]["own"]["first"]["reaction_key"]
    n_rx = sum(1 for u in s["utterances"] if u["reaction_choice"])
    out["C2"] = {"got": {"gap": [x["attempt_id"] for x in a["gap_attempts"]], "same_reaction": key == b["reactions_to_next"]["own"]["first"]["reaction_key"], "linked_from": l_["reactions"][key]["linked_from"], "re_request": [rq["round1-X"]["re_requested_later"], rq["round2-X"]["is_re_request"]], "n_unique": l_["n_unique_reactions"], "n_links": l_["n_links"], "n_reactions": n_rx},
                 "ok": [x["attempt_id"] for x in a["gap_attempts"]] == ["P002"] and not b["gap_attempts"] and key == b["reactions_to_next"]["own"]["first"]["reaction_key"] and l_["n_unique_reactions"] == n_rx and l_["n_links"] > n_rx and rq["round1-X"]["re_requested_later"][0]["when"] == "before_next_valid" and rq["round2-X"]["is_re_request"]}
    s = mk_state(O + [(1, "X", "席を増やしてほしいです。", "request_change", "P001"), (1, "Y", "はい。", "accept", "P001"), (2, "X", "席を増やしてほしいです。", "request_change", "P001"), (2, "Y", "はい。", "accept", "P001")], [(0, "P001", True, "proposed"), (1, "P002", False, "no_candidates"), (2, "P003", False, "no_candidates")], {"reason": "consecutive_no_layout_attempts"})
    l_ = LK.link_utterances23(s)
    r = row(l_, "round1-X")
    out["C4"] = {"got": [r["next_valid"], len(r["gap_attempts"])], "ok": r["next_valid"] == {"status": "none", "reason": "terminated_no_layout_limit"} and len(r["gap_attempts"]) == 2 and LK.next_reaction23(s, l_["history"], "P002", "X")["status"] == "no_layout_no_target"}
    s = mk_state(O + [(1, "X", None, None, None, "technical_failure")], [(0, "P001", True, "proposed")], {"reason": "technical_failure"})
    l_ = LK.link_utterances23(s)
    r = row(l_, "round0-X")["reactions_to_next"]
    out["C5"] = {"got": [r["own"]["status"], r["others"]["Y"]["status"], row(l_, "round1-X")["next_valid"]["reason"]], "ok": r["own"]["status"] == "technical_failure" and r["others"]["Y"]["status"] == "not_obtained" and row(l_, "round1-X")["next_valid"]["reason"] == "terminated_technical"}
    s = mk_state(O + [(1, "X", "はい。", "request_change", "P001"), (1, "Y", "はい。", "request_change", "P001"), (2, "X", "前の案がよいです。", "accept", "P001"), (2, "Y", None, None, None, "no_output"), (3, "X", "はい。", None, None), (3, "Y", "はい。", "accept", "P003")], [(0, "P001", True, "proposed"), (1, "P002", True, "proposed"), (2, "P003", True, "proposed")])
    l_ = LK.link_utterances23(s)
    r1, r2 = row(l_, "round1-X")["reactions_to_next"], row(l_, "round2-X")["reactions_to_next"]
    out["C6"] = {"got": [r1["own"]["status"], r1["own"]["first"]["reaction_class"]], "ok": r1["own"]["status"] == "other_target" and r1["own"]["first"]["reaction_class"] == "accept_old_proposal"}
    out["C7"] = {"got": [r1["others"]["Y"]["status"], r2["own"]["status"]], "ok": r1["others"]["Y"]["status"] == "no_utterance" and r2["own"]["status"] == "no_reaction_field"}
    U = lambda k, t: {"utterance_id": f"round{k}-Y", "person": "Y", "round": k, "text": t}  # noqa: E731
    seq = [U(0, "席は少なくとも3席はほしいです。"), U(1, "もう少し席を増やしてほしいです。"), U(2, "席は少なくとも5席はほしいです。"), U(3, "席は20席までにしてほしいです。"), U(4, "席はもういいです。")]
    c = [EV23.focus23(seq, "Y", k, [])["conditions23"] for k in range(5)]
    act = lambda x: [(z["source_utterance_id"], z["bound"], z["value"]) for z in x if z["status"] == "active"]  # noqa: E731
    tt = [U(0, "今回は席を少なくとも3席ほしいです。"), U(1, "はい。")]
    exp_t = [EV23.focus23(tt, "Y", k, [{"proposal_id": "P001", "round": "round0", "valid": True}][:k])["conditions23"][0]["status"] for k in (0, 1)]
    out["C8"] = {"got": [act(x) for x in c] + [exp_t], "ok": act(c[0]) == act(c[1]) == [("round0-Y", "min", 3)] and [x["utterance_id"] for x in c[1][0]["restated_by"]] == ["round1-Y"] and act(c[2]) == [("round2-Y", "min", 5)] and c[2][0]["status"] == "changed" and c[2][1]["replaces"] == c[2][0]["condition_id"]
                 and act(c[3]) == [("round2-Y", "min", 5), ("round3-Y", "max", 20)] and not act(c[4]) and exp_t == ["active", "expired_this_turn"]}
    fps = {"X": EV23.focus23([dict(U(0, "屋根がほしいです。"), person="X", utterance_id="round0-X")], "X", 0, []), "Y": EV23.focus23(seq[:1], "Y", 0, [])}
    oc = lambda b_, n_, nx="N": EV23.others23(lambda st_, i, sc_: {"B": b_, "N": n_}.get(st_), fps, "X", "B", nx, 0)  # noqa: E731
    g = {"kept": oc(3.0, 6.0), "lost": oc(3.0, 0.0), "unmeasurable": oc(3.0, None), "no_next_proposal": oc(3.0, None, None), "not_applicable": oc(0.0, 3.0)}
    out["C9"] = {"got": {k: [[x["result"] for x in v["conditions"]], v["conditions_status"]] for k, v in g.items()}, "ok": all(g[k]["conditions"][0]["result"] == k for k in ("kept", "lost", "unmeasurable", "no_next_proposal")) and g["not_applicable"]["conditions"][0]["applies"] is False and "適用対象 0 件" in g["not_applicable"]["conditions_status"] and "判定不能" in g["no_next_proposal"]["conditions_status"]
                 and EV23.others23(lambda *a: 3.0, {"Y": fps["Y"], "X": fps["X"]}, "Y", "B", "N", 0)["conditions_status"].startswith("条件の表明なし")}
    f = EV23.focus23([seq[0], U(1, "南側に席を増やしてほしいです。")], "Y", 1, [])
    out["C10"] = {"got": [(x["scope"], x["status"]) for x in f["conditions23"]], "ok": [(x["scope"], x["status"]) for x in f["conditions23"]] == [(None, "active")]}
    return out


# ------------------------------------------------------------------------------------ v22 の保存記録
def recheck(E):
    old = V.load(TRACE22)
    sts = load_states()
    Mz = E["measurer"]
    cache = {}

    def meas(s, it, sc):
        if s is None:
            return None
        k = (json.dumps(s, sort_keys=True), it, sc)
        if k not in cache:
            cache[k] = Mz.value(s, it, sc)
        return cache[k]
    pt_old = {(f"{r['run']}|{r['method']}", r["attempt"], r["person"]): r for r in old["person_time"]}
    out = {"dialogues": {}, "diff_process": [], "diff_person_time": [], "person_time": []}
    for name, s in sorted(sts.items()):
        L = LK.link_utterances23(s)
        eff = EV23.utterance_effects23(meas, s, E["st0"], L)
        rq = EV23.re_requests23(s, L)
        old_p = {r["utterance_id"]: r for r in old["process"][name]}
        rec = None if s["method"] == "FH" else {i: r["K4_records"] for i, r in old_p.items()}
        proc = EV23.process23(s, L, eff, rq, DLG.coord_candidates({"utterances": s["utterances"]}), rec)
        for r in proc:
            o = old_p[r["utterance_id"]]
            on = sorted({x["attempt"] for x in o["K5_change_at_next_valid"]})
            nv = (r["K6_reaction_to_next_valid"] or {}).get("attempt")
            e = r["K5_change_at_next_valid"]
            why = []
            if o["K6_reaction"]["choice"] is not None:
                why.append("K6: 発話時の案への反応を『次の案の後の反応』の欄に入れていた → 発話時の欄へ移し、次の有効案への反応を別に付けた")
            sig = lambda xs: sorted((x["item"], x["scope"], x["result"]) for x in xs)  # noqa: E731
            if e["status"] == "measured" and not o["K5_change_at_next_valid"]:
                why.append("K5: 後の再言及で希望の根拠の発話 ID が替わり、空欄になっていた → その発話で述べた希望を、次の有効案で測り直した")
            elif any(x not in (nv, None) for x in on):
                why.append("K5: 配置のない試行の行が入っていた → 次の有効案に結び直した")
            elif e["status"] == "measured" and sig(e["effects"]) != sig(o["K5_change_at_next_valid"]):
                why.append("K5: 有効な希望の一覧から引いていた → その発話で述べた希望だけにした（項目の集合が違う）")
            same5 = (e["status"] == "measured" and sig(e["effects"]) == sig(o["K5_change_at_next_valid"]) and on == [nv]) or (e["status"] != "measured" and not o["K5_change_at_next_valid"])
            out["diff_process"].append({"dialogue": name, "utterance_id": r["utterance_id"], "old": {"next_valid": o["next_valid"], "K5_attempts": on, "K5": [{k: x[k] for k in ("attempt", "item", "scope", "result")} for x in o["K5_change_at_next_valid"]], "K6": o["K6_reaction"]},
                                        "new": {"next_valid": nv, "K5_status": e["status"], "K5": [{k: x[k] for k in ("item", "scope", "result", "value_base", "value_next")} | {"attempt": e.get("attempt")} for x in e["effects"]], "K6_at_utterance": {k: r["K6_reaction_at_utterance"].get(k) for k in ("status", "choice", "to")}, "K6_next": r["K6_reaction_to_next_valid"]},
                                        "K5_same": same5, "why": why, "explained": same5 or any(w.startswith("K5") for w in why)})
        rows = []
        for a in s["attempt_log"]:
            k, nid = LK.rn(a["round"]), a["proposal_id"]
            props = {p["proposal_id"]: p for p in s["proposals"]}
            bs = E["st0"] if a["base"] == "P000" else props[a["base"]]["state"]
            nx = props[nid].get("state") if a["valid"] else None
            alog = [x for x in s["attempt_log"] if LK.rn(x["round"]) < k]
            fps = {p: EV23.focus23(s["utterances"], p, k, alog) for p in PERSONS}
            for p in PERSONS:
                o = pt_old[(name, nid, p)]
                oth = EV23.others23(meas, fps, p, bs, nx, k)
                own = EV23.condition_effects23(meas, fps[p], bs, nx)
                nr = LK.next_reaction23(s, L["history"], nid, p)
                n_row = {"dialogue": name, "attempt": nid, "person": p, "round": k, "base": a["base"], "cls_v22": o["cls"], "focus_v22": o["focus"]["item"], "focus_v23": fps[p].get("item"), "focus_known": o["focus_known"], "next_reaction": nr, "others_conditions": oth["conditions"], "others_conditions_status": oth["conditions_status"],
                         "own_conditions": own, "own_conditions_status": EV23._cond_status(own), "others_wishes": [{k_: w[k_] for k_ in ("person", "utterance_id", "item", "scope", "direction", "result", "value_base", "value_next")} for w in oth["wishes"]]}
                rows.append(n_row)
                old_c = [(c["person"], c["item"], c["scope"], c["value"], c["result"], c["utterance_id"]) for c in o["others_satisfied_conditions"]]
                new_c = [(c["person"], c["item"], c["scope"], c["value"], c["result"], c["source_utterance_id"]) for c in oth["conditions"] if c["applies"]]
                why = []
                if old_c != new_c:
                    if [x[:5] for x in old_c] == [x[:5] for x in new_c]:
                        why.append("条件の根拠の発話 ID が再言及の ID になっていた → 最初の根拠の ID にし、再言及は別の欄にした")
                    elif nx is None and not old_c:
                        why.append("配置のない試行で、既充足の条件の存在が落ちていた → 『次案なしのため判定不能』として残した")
                    elif len(new_c) > len(old_c) and all(x[:5] in [y[:5] for y in new_c] for x in old_c):
                        why.append("希望の行を通して条件を引いていたため、希望の範囲が替わると条件が落ちていた → 条件を独立に持つ")
                orx, nrx = o["next_reaction"], nr["reaction_class"] if nr["status"] in ("observed", "other_target") else None
                rx_same = orx == nrx or (orx is None and nrx is None)
                if not rx_same:
                    why.append("配置のない試行の直後の反応（前の案への反応）を『次の反応』に入れていた → 対象なしにし、通知の後の反応として別に残した" if not a["valid"] else "")
                out["diff_person_time"].append({"dialogue": name, "attempt": nid, "person": p, "old": {"next_reaction": orx, "conditions": old_c}, "new": {"next_reaction": [nr["status"], nr["reaction_class"], nr.get("utterance_id")], "conditions": new_c, "conditions_status": oth["conditions_status"]}, "conditions_same": old_c == new_c, "reaction_same": rx_same, "focus_same": o["focus"]["item"] == fps[p].get("item"),
                                                "why": [w for w in why if w], "explained": (old_c == new_c or any("条件" in w for w in why)) and (rx_same or any("反応" in w for w in why if w))})
        out["person_time"] += rows
        out["dialogues"][name] = {"history": L["history"], "seen_mismatch": L["seen_mismatch"], "links": L["rows"], "reactions": L["reactions"], "n_unique_reactions": L["n_unique_reactions"], "n_links": L["n_links"], "n_reaction_utterances": sum(1 for u in s["utterances"] if u.get("reaction_choice")), "process": proc, "completion": EV23.completion23(s, PERSONS),
                                   "opportunity": EV23.opportunity_log23([dict(r, reference_set_hash=(next(x for x in old["attempts"] if f"{x['run']}|{x['method']}" == name and x["attempt"] == r["attempt"])["reference"] or {}).get("set_hash"), max_edits=2) for r in old["person_time"] if f"{r['run']}|{r['method']}" == name])}
    return out, old


def nonimprove(old):
    """B の未改善の代表例: 保全した採点表で、全改善候補の理由を数える（重点の値は採点表の中の本人の満足度の成分）。"""
    idx = {(r["run"], Path(r["source"]).name.split(".")[0]): r for r in V.load(KEEP / "source_index.json")["tables"]}
    supp = {(r["run"], r["attempt"], r["person"]): r for r in V.load(SUPP22)["cases"]}
    out = []
    for r in old["person_time"]:
        if r["method"] != "B" or r["cls"] not in ("unchanged", "worsened"):
            continue
        e = idx[(r["run"], r["attempt"])]
        tab = json.load(lzma.open(KEEP / e["stored"], "rt", encoding="utf-8"))
        i = PERSONS.index(r["person"])
        k = tab["items"][r["person"]].index(r["focus"]["item"])
        ch = tab["rows"][tab["chosen"]][7 + i][k]
        vals = {c: q[7 + i][k] for c, q in tab["rows"].items()}
        d = EV23.nonimprovement23(tab, i, r["focus"]["item"], vals, ch, lambda v, _c=ch: v > _c + 1e-9)
        s = supp.get((r["run"], r["attempt"], r["person"]))
        out.append(dict({"dialogue": f"{r['run']}|B", "attempt": r["attempt"], "person": r["person"], "table": e["stored"]}, **d, v22_n_improving=(s or {}).get("n_improving_rows")))
    return out


def cmd_link(a):
    M.conditions("V23-1_link", COND)
    with M.Unit("V23-1_link", files=FILES_L, impl_files=IMPL_L, implemented="link23（提示の履歴・発話時の反応・次の有効案への本人と他者の反応）と evaluate23（条件の列・配置のない試行・K1〜K7）") as u:
        c, crit = COND["criteria"], {}
        E = EN.env21("CS2")
        r, old = recheck(E)
        ct = controls()
        ni = nonimprove(old)
        D = r["dialogues"]
        t4 = next(x for x in D["T4_1x3_nolayout_FH|FH"]["links"] if x["utterance_id"] == "round1-Y")
        p4 = next(x for x in D["T4_1x3_nolayout_FH|FH"]["process"] if x["utterance_id"] == "round1-Y")
        ex = COND["expected_T4_round1_Y"]
        rx = t4["reactions_to_next"]
        got = {"at_utterance": [t4["at_utterance"]["about"], t4["at_utterance"]["reaction"]["choice"]], "gap": [g["attempt_id"] for g in t4["gap_attempts"]], "next_valid": t4["next_valid"]["attempt_id"], "own_reaction_to_next": [rx["own"]["first"]["utterance_id"], rx["own"]["first"]["choice"]],
               "other_reaction_to_next": [rx["others"]["X"]["first"]["utterance_id"], rx["others"]["X"]["first"]["choice"]], "K5": {"attempt": p4["K5_change_at_next_valid"]["attempt"], "item": p4["K5_change_at_next_valid"]["effects"][0]["item"], "result": p4["K5_change_at_next_valid"]["effects"][0]["result"]}}
        crit[c[0]] = got == ex
        crit[c[1]] = all(not d["seen_mismatch"] for d in D.values())
        pr = [x for d in D.values() for x in d["process"]]
        crit[c[2]] = all(x["K5_change_at_next_valid"]["status"] in ("measured", "no_wish_stated_in_utterance") and x["K5_change_at_next_valid"]["attempt"] == x["K6_reaction_to_next_valid"]["attempt"] for x in pr if x["K6_reaction_to_next_valid"]) and all(e["result"] != "no_next_proposal" for x in pr for e in x["K5_change_at_next_valid"]["effects"])
        crit[c[3]] = all(d["n_unique_reactions"] <= d["n_reaction_utterances"] and d["n_links"] >= d["n_unique_reactions"] for d in D.values()) and all(set(x["K6_reaction_to_next_valid"]) == {"attempt", "own", "others"} for x in pr if x["K6_reaction_to_next_valid"])
        t2 = [z for x in r["person_time"] if x["dialogue"].startswith("T2") and x["person"] == "X" for z in x["others_conditions"]]
        crit[c[4]] = bool(t2) and {z["source_utterance_id"] for z in t2} == {"round0-Y"} and any(z["restated_by"] for z in t2)
        p2 = [x for x in r["person_time"] if x["dialogue"].startswith("T4") and x["attempt"] == "P002"]
        crit[c[5]] = all(("判定不能" in x["others_conditions_status"]) == any(z["applies"] for z in x["others_conditions"]) for x in p2) and ct["C9"]["ok"]
        crit[c[6]] = all(x["focus_same"] for x in r["diff_person_time"]) and len(r["person_time"]) == old["denominators"]["all"]["all"] == 34
        crit[c[7]] = all(x["explained"] for x in r["diff_process"]) and all(x["explained"] for x in r["diff_person_time"]) and len(r["diff_process"]) == 34
        crit[c[8]] = all(x["ok"] for x in ct.values())
        crit[c[9]] = bool(ni) and all(x["v22_n_improving"] in (None, x["n_improving_geometry_ok"]) and sum(x["first_stage_where_rank_differs"].values()) == x["n_improving_geometry_ok"] and x["first_stage_where_rank_differs"]["ranked_above_chosen"] == 0 for x in ni)
        dp, dt = r["diff_process"], r["diff_person_time"]
        summ = {"n_utterances_round1_plus": len(dp), "K5_same": sum(x["K5_same"] for x in dp), "K5_changed": sum(not x["K5_same"] for x in dp), "K5_blank_now_measured": sum(any("空欄" in w for w in x["why"]) for x in dp), "K5_no_layout_relinked": sum(any("配置のない試行の行" in w for w in x["why"]) for x in dp),
                "K5_status": {z: sum(1 for x in dp if x["new"]["K5_status"] == z) for z in sorted({x["new"]["K5_status"] for x in dp})}, "next_valid_reaction_own": {z: sum(1 for x in dp if x["new"]["K6_next"] and x["new"]["K6_next"]["own"]["status"] == z) for z in ("observed", "other_target", "not_obtained", "no_utterance", "no_reaction_field", "technical_failure")},
                "person_time": len(dt), "conditions_changed": sum(not x["conditions_same"] for x in dt), "reaction_changed": sum(not x["reaction_same"] for x in dt), "n_unique_reactions": {n: [d["n_unique_reactions"], d["n_reaction_utterances"], d["n_links"]] for n, d in D.items()}}
        u.save("v1/v1_link.json", M.head("V23-1_link", "link_recheck", FILES_L, criteria=crit, summary=summ, T4_round1_Y=got, controls=ct, diff_process=dp, diff_person_time=dt, person_time=r["person_time"], dialogues=D, nonimprovement=ni,
                                        source={"trace22_sha256": hashlib.sha256(TRACE22.read_bytes()).hexdigest(), "states": "v23/supplement_v22_trace/states_and_conditions.tar.xz"}, note="v22 の結果は変えていない。区分・分母・重点は v22 の値を写して照合した"))
        u.criteria.update(crit)
        u.findings += [f"巡 1 以降の発話 {len(dp)} 件: K5 が同じ {summ['K5_same']}・変わった {summ['K5_changed']}", f"人物時点 {len(dt)} 件: 条件の欄が変わった {summ['conditions_changed']}・次の反応が変わった {summ['reaction_changed']}"]
        M.show(crit)
        print(json.dumps(summ, ensure_ascii=False))
        for k, v in ct.items():
            if not v["ok"]:
                print("control NG", k, v["got"])
        for x in dp + dt:
            if not x["explained"]:
                print("unexplained", json.dumps(x, ensure_ascii=False)[:700])
        for x in ni:
            print({k: x[k] for k in ("dialogue", "attempt", "person", "item", "n_improving_geometry_ok", "overlapping_reasons", "first_stage_where_rank_differs", "total_worse_detail")})


COMMANDS = {"link": cmd_link}
