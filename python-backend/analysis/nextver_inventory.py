"""保存ログの棚卸し（固有の要求系列単位）と、保証付き介入の再現可能な診断。版: nextver-inventory-v1（2026-12-03、無料・API なし）

入力: 独立予備評価の履歴 nv15-prelim-hist-1/（24 対話の保存状態 committed_scene.json・events.jsonl）と、
      機会の表 opportunities.jsonl（選択の直前の状態）、A／B の選択 nv15-prelim-ab-1/selections.jsonl。
出力: inventory.json（系列ごとの表と集計）・guaranteed_intervention.json。

棚卸しの規則（評価用の真値は使わない。真値に合うことを持続的な好みの根拠とは数えない）:
- 固有の要求系列 = v1.1 の request_family（同じ未達要求への訂正は同じ系列。独立した複数の証拠とは数えない）。
- 利用者が示した情報 = 利用者発話の数値の距離の言及（正規表現）と、提示案への評価（v1.1 の証拠の元の発話）。
- 状態に入った情報 = stated の記録（意味ごと）と、v1.1 の距離の証拠。
- 観測されたが取り込めなかった情報 = 数値の言及があるのに、その要求の記録も検証で捨てた記録も無いもの／検証で捨てたもの（drops）。
- 利用者が明示した制限 = 範囲の根拠の抜き出し（scope.source_span）がある対象限定・課題限定・この要求だけ・例外、撤回、言い直し。
- システム方針で保留・失効 = 操作目標・相対的な希望（後続へ持ち越さない）、範囲不明（保留）、期限が言われていない記録の課題終了での失効。
- 例示接地 = 「さっきの案」「前と同じ」「このくらい」などで、提示した案・前の配置を例として距離を示す発話（正規表現の自動分類、人の確認前）。

保証付き介入の診断（定義をここに固定。0.25m の格子の列挙は連続区間の保証ではない）:
- 対象: 到達した機会での B の状態（b-state-v1）が適用した証拠 estimated_boundaries.sources（評価と受容の言明）。
- 区間モデル: 許容区間 [L, U]。acceptable の距離 a は L <= a <= U、too_close の距離 c は c < L、too_far の距離 f は U < f。
- 連続区間での保証: すべての整合する (L, U) で L <= x <= U となる x の集合は、acceptable が 1 つ以上あり整合する時だけ
  [min a, max a]。acceptable が無ければ保証される x は無い。
- 候補の距離は記録の 2 桁（四捨五入、誤差 0.005m 以内）、証拠の距離は保存の 4 桁。境界から 0.005m 以内の候補は「精度で判定不能」と別に数える。
- 格子の列挙（参考）: L・U を 0〜15m の 0.25m 刻みで列挙し、整合するすべての格子点で区間内なら「格子で保証」。連続の保証とは呼ばない。
"""
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

VERSION = "nextver-inventory-v1"
NUM = re.compile(r"(\d+(?:\.\d+)?)\s*(?:m|メートル)")
EXAMPLE = {
    "current_proposal": re.compile(r"このくらい|この距離|これくらい|今くらい|今の(?:位置|距離|案)"),
    "earlier_example": re.compile(r"さっきの(?:案|位置|距離|ベンチ)|前の(?:案|位置|距離)|前と同じ|前回|さっきと同じ|同じくらい|同じように|最初の(?:位置|案)|元の位置|あのベンチと同じ|あっちのベンチと同じ"),
}


def _jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


def _user_stated_scope(it):
    sc = it.get("scope") or {}
    return bool(sc.get("source_span"))


def restriction_kind(it):
    """利用者が明示した制限（範囲の根拠の抜き出しがあるもの、撤回、言い直し）。無ければ None。"""
    sc = it.get("scope") or {}
    if it["status"] == "retracted":
        return "user_retraction"
    if it["status"] == "superseded":
        return "user_replacement"
    if sc.get("exception"):
        return "user_exception"
    if not _user_stated_scope(it):
        return None
    if sc.get("objects") == "this_object":
        return "user_object_limit"
    if sc.get("duration") == "this_task":
        return "user_task_limit"
    if sc.get("duration") == "this_request" and it["source_kind"] not in ("operation_target", "relative_wish"):
        return "user_request_limit"
    return None


def system_policy(it):
    sc = it.get("scope") or {}
    out = []
    if it["source_kind"] in ("operation_target", "relative_wish"):
        out.append("local_not_carried")
    if it["status"] == "task_ended" and not (sc.get("duration") == "this_task" and _user_stated_scope(it)) and not sc.get("exception"):
        out.append("task_end_expiry_without_user_stated_duration")
    if it["source_kind"] not in ("operation_target", "relative_wish") and "unknown" in (sc.get("objects"), sc.get("duration")) \
            and it["status"] == "active":
        out.append("held_scope_unknown")
    return out


def inventory_session(sdir):
    st = json.loads((sdir / "committed_scene.json").read_text(encoding="utf-8"))["preference_state"]
    ev = _jsonl(sdir / "events.jsonl")
    utt = {e["request_id"]: e.get("utterance") or "" for e in ev if e["event_type"] == "utterance_received"}
    ep2fam = {ep: f["family_id"] for f in st["distance"]["families"] for ep in f["episode_ids"]}
    req2fam = {}
    for e in ev:
        if e["event_type"] == "proposal_presented" and e.get("episode_id") in ep2fam:
            req2fam[e["request_id"]] = ep2fam[e["episode_id"]]
    for it in st["stated"]["items"]:
        if it.get("request_family_id"):
            req2fam.setdefault(it["request_id"], it["request_family_id"])
    fams = {f["family_id"]: f for f in st["distance"]["families"]}
    items_by_req = defaultdict(list)
    for it in st["stated"]["items"]:
        items_by_req[it["request_id"]].append(it)
    drops_by_req = defaultdict(list)
    for d in st["stated"]["drops"]:
        drops_by_req[d["request_id"]].append(d)
    evid_by_fam = defaultdict(list)
    for e in st["distance"]["evidence"]:
        evid_by_fam[e.get("request_family_id")].append(e)
    rows = []
    groups = defaultdict(list)
    for rid, u in utt.items():
        groups[req2fam.get(rid, "no_family:" + rid[:8])].append(rid)
    for fam, rids in groups.items():
        f = fams.get(fam) or {}
        its = [it for r in rids for it in items_by_req[r]]
        drops = [d for r in rids for d in drops_by_req[r]]
        uncaptured = [utt[r] for r in rids if NUM.search(utt[r]) and not items_by_req[r] and not drops_by_req[r]]
        ex = Counter()
        ex_with_number = 0
        for r in rids:
            for k, rx in EXAMPLE.items():
                if rx.search(utt[r]):
                    ex[k] += 1
                    ex_with_number += int(bool(NUM.search(utt[r])))
        evs = evid_by_fam.get(fam, [])
        rows.append({
            "family_id": fam, "task_id": f.get("task_id") or (its[0]["task_id"] if its else None), "target_id": f.get("target_id"),
            "requests": len(rids), "corrections_same_family": max(len(rids) - 1, 0),
            "user_distance_mentions": sum(1 for r in rids if NUM.search(utt[r])),
            "stated_items": dict(Counter(it["source_kind"] for it in its)),
            "stated_final_status": dict(Counter(it["status"] for it in its)),
            "evaluation_evidence": dict(Counter(e["feedback_kind"] for e in evs)),
            "evaluation_scope": dict(Counter(e["scope"]["kind"] for e in evs)),
            "evaluation_independent_observations": int(bool(evs)),          # 同じ系列の訂正は 1 つの系列として数える
            "drops": len(drops), "mentions_not_captured": len(uncaptured), "not_captured_examples": uncaptured[:2],
            "user_restrictions": dict(Counter(k for it in its if (k := restriction_kind(it)))),
            "system_policy": dict(Counter(p for it in its for p in system_policy(it))),
            "user_stated_lasting": sum(1 for it in its if (it.get("scope") or {}).get("duration") == "lasting" and _user_stated_scope(it)),
            "lasting_scope_unknown_objects": sum(1 for it in its if (it.get("scope") or {}).get("duration") == "lasting"
                                                 and (it.get("scope") or {}).get("objects") == "unknown"),
            "confirmed_scope": (f.get("confirmed_scope") or {}).get("kind"),
            "example_grounding": dict(ex), "example_grounding_with_number": ex_with_number,
        })
    return rows


def inventory(hist_dir):
    hist = Path(hist_dir)
    out = []
    for sdir in sorted((hist / "sessions").iterdir()):
        for r in inventory_session(sdir):
            out.append({"session": sdir.name, **r})
    tot = Counter()
    for r in out:
        tot["families"] += 1
        tot["requests"] += r["requests"]
        tot["corrections_same_family"] += r["corrections_same_family"]
        tot["families_with_distance_mention"] += int(r["user_distance_mentions"] > 0)
        tot["families_with_stated_item"] += int(bool(r["stated_items"]))
        tot["families_with_evaluation"] += r["evaluation_independent_observations"]
        tot["evaluation_evidence_records"] += sum(r["evaluation_evidence"].values())
        tot["families_with_not_captured_mention"] += int(r["mentions_not_captured"] > 0)
        tot["families_with_drops"] += int(r["drops"] > 0)
        tot["families_with_user_restriction"] += int(bool(r["user_restrictions"]))
        tot["families_with_system_policy_only_hold"] += int(bool(r["system_policy"]) and not r["user_restrictions"])
        tot["families_with_example_grounding"] += int(bool(r["example_grounding"]))
        tot["families_with_earlier_example"] += int(bool(r["example_grounding"].get("earlier_example")))
        tot["families_with_earlier_example_without_number"] += int(bool(r["example_grounding"].get("earlier_example")) and r["example_grounding_with_number"] == 0)
        for k, v in r["user_restrictions"].items():
            tot["restriction:" + k] += v
        for k, v in r["system_policy"].items():
            tot["policy:" + k] += v
        for k, v in r["stated_items"].items():
            tot["stated:" + k] += v
        tot["user_stated_lasting"] += r["user_stated_lasting"]
        tot["lasting_scope_unknown_objects"] += r["lasting_scope_unknown_objects"]
    return out, dict(tot)


def opportunity_view(opps):
    """機会ごとに、今回に適用できる情報（状態の欄）と、利用者が明示した制限（状態の not_applicable の理由）を数える。"""
    rows = []
    for o in opps:
        if not o.get("reached"):
            continue
        s = o["snapshot"]["state"]
        eb = s.get("estimated_boundaries") or {}
        na = s.get("not_applicable") or []
        rows.append({"opp_id": o["opp_id"], "stated_applicable": len(s.get("stated_by_user") or []),
                     "evaluation_status": eb.get("status"), "evaluation_sources": len(eb.get("sources") or []),
                     "held": sum(1 for x in s.get("uncertain") or [] if x.get("kind") in ("stated_scope_unknown", "evaluation_scope_unknown")),
                     "dropped": sum(1 for x in s.get("uncertain") or [] if x.get("kind") == "extraction_dropped"),
                     "not_applicable_reasons": dict(Counter(x.get("reason") for x in na))})
    return rows


# ===================================================================== 保証付き介入
def guaranteed_set(sources):
    acc = [s["distance_m"] for s in sources if s["evaluation"] == "acceptable"]
    tc = [s["distance_m"] for s in sources if s["evaluation"] == "too_close"]
    tf = [s["distance_m"] for s in sources if s["evaluation"] == "too_far"]
    if not acc:
        return None, "no_acceptable_evidence"
    lo, hi = min(acc), max(acc)
    if (tc and max(tc) >= lo) or (tf and min(tf) <= hi):
        return None, "inconsistent"
    return (lo, hi), "ok"


def grid_guaranteed(sources, x, step=0.25, top=15.0):
    acc = [s["distance_m"] for s in sources if s["evaluation"] == "acceptable"]
    tc = [s["distance_m"] for s in sources if s["evaluation"] == "too_close"]
    tf = [s["distance_m"] for s in sources if s["evaluation"] == "too_far"]
    g = [i * step for i in range(int(top / step) + 1)]
    ok_any, all_in = False, True
    for L in g:
        if any(c >= L for c in tc) or any(a < L for a in acc):
            continue
        for U in g:
            if U < L or any(f <= U for f in tf) or any(a > U for a in acc):
                continue
            ok_any = True
            if not (L <= x <= U):
                all_in = False
    return ok_any and all_in


def guaranteed_intervention(opps, selections):
    sel = defaultdict(list)
    for r in selections:
        if r["status"] == "ok":
            sel[(r["opp_id"], r["condition"])].append(r)
    rows = []
    for o in opps:
        if not o.get("reached"):
            continue
        sn = o["snapshot"]
        srcs = (sn["state"].get("estimated_boundaries") or {}).get("sources") or []
        tid = sn["common"]["current_request"]["structured"]["target_ids"][0]
        xs = [(c["candidate_id"], c["targets"][tid]["distance_to_reference_tree_m"]) for c in sn["common"]["candidates"]]
        gs, why = guaranteed_set(srcs)
        inside = [cid for cid, x in xs if gs and x is not None and gs[0] <= x <= gs[1]]
        ambiguous = [cid for cid, x in xs if gs and x is not None and (abs(x - gs[0]) <= 0.005 or abs(x - gs[1]) <= 0.005)]
        grid = [cid for cid, x in xs if srcs and x is not None and grid_guaranteed(srcs, x)]
        rows.append({"opp_id": o["opp_id"], "applied_sources": len(srcs),
                     "applied_evaluations": dict(Counter(s["evaluation"] for s in srcs)),
                     "source_kinds": dict(Counter(s.get("source") for s in srcs)),
                     "guaranteed_set": gs, "why": why, "candidates_guaranteed_continuous": inside,
                     "candidates_precision_ambiguous": ambiguous, "candidates_guaranteed_grid_0_25": grid,
                     "B_selections": len(sel[(o["opp_id"], "llm_B_state")]), "A_selections": len(sel[(o["opp_id"], "llm_A_history")])})
    n_b = sum(r["B_selections"] for r in rows)
    n_int = sum(r["B_selections"] for r in rows if r["candidates_guaranteed_continuous"])
    return {"version": VERSION, "definition": __doc__.split("保証付き介入の診断")[1].strip(),
            "reached_opportunities": len(rows), "B_selections": n_b,
            "B_selections_with_guaranteed_candidate_continuous": n_int,
            "opportunities_with_guaranteed_set": sum(1 for r in rows if r["guaranteed_set"]),
            "opportunities_with_any_applied_source": sum(1 for r in rows if r["applied_sources"]),
            "opportunities_grid_only": sum(1 for r in rows if r["candidates_guaranteed_grid_0_25"] and not r["candidates_guaranteed_continuous"]),
            "why": dict(Counter(r["why"] for r in rows)),
            "applied_evaluation_kinds": dict(sum((Counter(r["applied_evaluations"]) for r in rows), Counter())),
            "precision": {"evidence_distance_m": "保存 4 桁（distance_pref の round(.,4)）", "candidate_distance_m": "記録 2 桁（候補の記述）",
                          "ambiguous_rule": "保証集合の端から 0.005m 以内の候補は判定不能として別に数える"},
            "rows": rows}


def main(argv=None):
    ap = argparse.ArgumentParser()
    nv = Path(__file__).resolve().parents[2] / "doc" / "research" / "nextver_v15"
    ap.add_argument("--hist-dir", default=str(nv / "nv15-prelim-hist-1"))
    ap.add_argument("--ab-dir", default=str(nv / "nv15-prelim-ab-1"))
    ap.add_argument("--out-dir", default=str(nv / "seqdiag_v1" / "inventory"))
    a = ap.parse_args(argv)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows, tot = inventory(a.hist_dir)
    opps = _jsonl(Path(a.hist_dir) / "opportunities.jsonl")
    ov = opportunity_view(opps)
    otot = Counter()
    for r in ov:
        otot["reached"] += 1
        otot["with_stated_applicable"] += int(r["stated_applicable"] > 0)
        otot["with_evaluation_source"] += int(r["evaluation_sources"] > 0)
        otot["with_held"] += int(r["held"] > 0)
        otot["with_dropped"] += int(r["dropped"] > 0)
        for k, v in r["not_applicable_reasons"].items():
            otot["notap:" + str(k)] += v
    (out / "inventory.json").write_text(json.dumps({"version": VERSION, "hist_dir": a.hist_dir, "totals": tot, "opportunity_totals": dict(otot),
                                                     "families": rows, "opportunities": ov}, ensure_ascii=False, indent=1), encoding="utf-8")
    gi = guaranteed_intervention(opps, _jsonl(Path(a.ab_dir) / "selections.jsonl"))
    (out / "guaranteed_intervention.json").write_text(json.dumps(gi, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"totals": tot, "opportunity_totals": dict(otot),
                      "guaranteed": {k: v for k, v in gi.items() if k not in ("rows", "definition")}}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
