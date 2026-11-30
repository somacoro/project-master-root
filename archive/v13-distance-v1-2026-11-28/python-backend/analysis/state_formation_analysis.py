"""ペルソナ対話 eval-persona-sol-1 の再集計・段階分析・再生比較（APIを呼ばない）。
仕様: doc/research/state_formation_spec_2026-11-25.md
出力: doc/research/state_formation/<out>/（既にあれば中止）
  metrics_corrected.csv        45対話の分離した指標（復元した配置から）
  metrics_by_condition.csv
  stages_explicit.csv          explicit_state 15対話の段階別の状態
  accepted_edits.csv           全採用編集（45対話）の関連判定・差分・guard・更新
  replay.csv / replay_summary.csv  同じラベル・編集記録での方式比較（explicit_state 15対話）
"""
import argparse
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dialogue_metrics import EPS_W, ambiguous_quality, burden, is_delegation, u     # noqa: E402
from persona_reconstruct import Rebuilder, load_run, parse_evidence                # noqa: E402
from plaza_backend.config import load_config                                       # noqa: E402
from plaza_backend.learners import make_learner                                    # noqa: E402
from plaza_backend.planner import Planner, site_diagonal                           # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
LABELS = ROOT / "doc" / "research" / "state_formation" / "utterance_labels_draft_v1.csv"
EPS_DF = 1e-3
CONDS = ("no_preference", "history_llm", "explicit_state")
FREE = ("relocate_free", "move_direction")


def wcsv(path, rows):
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def delegation(d):
    return next((a for a in d["ambiguous"] if is_delegation(next(t for t in d["turns"] if t["turn"] == a["turn"])["utterance"])), None)


def user_relations(d):
    """記録された操作列に、学習接続 v2（session._connect と同じ規則）を当てはめ、採用ごとの関係列を返す。"""
    out, rels, pend_t = {}, [], None
    for t in d["turns"]:
        if t["status"] == "proposed":
            tg, rel = t["intent"]["resolved_target_ids"], t["relation"]
            act = rel.split(":")[0]
            ref = rel.split("->")[1] if "->" in rel else None
            rec = {"relation_id": rel, "action": act, "reference": ref}
            sem = act in ("approach", "retreat", "clear_center")
            if not pend_t or not rels:
                rels = [rec]
            elif pend_t == tg and sem and all(r["relation_id"] in FREE for r in rels):
                rels = rels + [rec]
            elif t["base_is_preview"]:
                if sem and not any(r["reference"] == ref and r["action"] in ("approach", "retreat") for r in rels):
                    rels = rels + [rec]
            else:
                rels = [rec]
            pend_t = tg
        elif t["status"] == "withdrawn" or t["decision"] in ("accept", "reject"):
            if t["decision"] == "accept":
                out[t["turn"]] = [r["relation_id"] for r in rels]
            rels, pend_t = [], None
    return out


def corrected_row(d, r, w_star, rb):
    amb = delegation(d)
    turns = [{"turn": t["turn"], "decision": t["decision"], "status": t["status"],
              "proposal_id": None} for t in d["turns"]]
    b = burden(turns, amb["turn"] if amb else None, "x")
    if amb and b["amb_outcome"] == "accepted":     # 復元データでは、最初の案の直後に採用されたかで判定
        nxt = next(t for t in d["turns"] if t["turn"] > amb["turn"] and t["decision"] in ("accept", "revise", "reject", "say"))
        b["amb_accepted_as_is"] = int(nxt["decision"] == "accept")
    w = {"shade_proximity": float(r["w_shade"]), "central_openness": float(r["w_central"])}
    ev = parse_evidence(r["evidence"])
    sols = rb.attribute(d, ev, w)
    exact = sols[0][1] if sols else w
    norm = math.sqrt(sum(v * v for v in exact.values()))
    row = {"dialog_id": d["dialog_id"], "persona": d["persona"], "layout": d["layout"], "condition": d["condition"],
           "stop_reason": r["stop_reason"], "adopted_edits": len(d["accepted"]), "final_weight_norm_replayed": f"{norm:.3e}",
           "numeric_nonzero_final_weight": int(norm > 0), "nonzero_final_weight": int(norm >= EPS_W),
           "relocate_free_not_delegated": len(d["ambiguous"]) - sum(
               is_delegation(next(t for t in d["turns"] if t["turn"] == a["turn"])["utterance"]) for a in d["ambiguous"]),
           **b, "u_initial": round(u(w_star, rb.reg.evaluate(d["initial_scene"])["values_by_id"]), 6),
           "u_final": round(u(w_star, d["final_features"]), 6)}
    row["delta_u_total"] = round(row["u_final"] - row["u_initial"], 6)
    if amb:
        cands = [{"candidate_id": c["candidate_id"], "features": c["features"]["values_by_id"], "moved_m": c["moved_m"]} for c in amb["cands"]]
        diag = site_diagonal(d["initial_scene"])
        q = ambiguous_quality(w_star, cands, amb["selected_candidate"], diag)
        zero = rb.planner.rank(amb["cands"], {k: 0.0 for k in w})[0]["candidate_id"]
        fb = rb.reg.evaluate(amb["committed"])["values_by_id"]
        row.update(first_amb_turn=amb["turn"], first_amb_gap=q["gap"], first_amb_rank=q["rank"], first_amb_candidates=q["n"],
                   first_amb_gap_if_no_preference=ambiguous_quality(w_star, cands, zero, diag)["gap"],
                   first_amb_same_as_no_preference=int(zero == amb["selected_candidate"]),
                   delta_u_before_amb=round(u(w_star, fb) - row["u_initial"], 6),
                   delta_u_after_amb=round(row["u_final"] - u(w_star, fb), 6))
    return row, sols, ev


def label_map():
    m = defaultdict(list)
    for x in csv.DictReader(open(LABELS, encoding="utf-8-sig")):
        fs, ps, sp = (x[k].split(";") if x[k] else [] for k in ("feature", "polarity", "span"))
        m[x["dialog_id"]].append({"turn": int(x["turn"]), "cats": x["categories"].split(), "temp": x["temporary"] == "1",
                                  "prefs": list(zip(fs, (int(p) for p in ps), sp))})
    return m


def evidence_from_labels(d, labels, policy):
    """[(turn, episode, feature, polarity, scope)]。policy: strict=EMBはuncertain / inclusive=EMBもgeneral"""
    ep = {t["turn"]: t.get("episode_id") for t in d["turns"]}
    out = []
    for l in labels:
        for f, p, _ in l["prefs"]:
            g = "GEN" in l["cats"] or "CHG" in l["cats"] or policy == "inclusive"
            if ep.get(l["turn"]):
                out.append((l["turn"], ep[l["turn"]], f, p, "general" if g else "uncertain"))
    return out


def replay(d, evs, temps, rels, cfg, learner_id, until=None):
    """until: この手番より前の採用と、この手番までの根拠だけを使う（曖昧要求の時点の状態）。"""
    lc = cfg["learner"]
    ln = make_learner(learner_id, lc)
    w, st, trace = {k: 0.0 for k in ("shade_proximity", "central_openness")}, None, []
    closed = []

    def snap(turn, episode):
        rows = []
        for i, (t, e, f, p, sc) in enumerate(evs):
            if t > turn:
                continue
            status = "active"
            if sc == "uncertain" and e != episode:
                status = "expired"
            if sc == "general" and any(t2 > t and t2 <= turn and f2 == f and s2 == "general" for t2, _, f2, _, s2 in evs):
                status = "superseded"
            rows.append({"evidence_id": f"ev{i + 1:03d}", "seq": i + 1, "feature_id": f, "polarity": p, "scope": sc,
                         "status": status, "episode_id": e})
        return rows
    for a in d["accepted"]:
        if until is not None and a["turn"] > until:
            break
        inp = {"episode_id": a["episode_id"], "proposal_id": f"t{a['turn']}", "relation_id": a["relation_id"],
               "learning_relations": rels[a["turn"]], "temporary": a["episode_id"] in temps, "delta_f": a["delta_f"],
               "evidence": snap(a["turn"], a["episode_id"])}
        w, au, st = ln.step(w, inp, st)
        trace.append((a, au))
    r = ln.on_evidence(w, snap(until if until is not None else 10 ** 6, None), st)
    if r:
        w = r[0]
    return w, trace


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="eval-persona-sol-1")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = ROOT / "doc" / "research" / "state_formation" / a.out
    if out.exists():
        sys.exit(f"{out} は既にある")
    out.mkdir(parents=True)
    rows, by = load_run(a.run)
    w_star = json.loads((ROOT / "python-backend/personas/personas_eval_v1.json").read_text(encoding="utf-8"))["w_star"]
    rb = Rebuilder()
    v7, v8 = rb.cfg, load_config()
    labels = label_map()
    met, stages, acc_rows, rep = [], [], [], []
    for did, turns in by.items():
        d = rb.dialog(did, turns)
        assert d["ok"], did
        ws = w_star[d["persona"]]
        m, sols, ev = corrected_row(d, rows[did], ws, rb)
        met.append(m)
        uniq = len(sols) == 1
        same_before = None
        amb = delegation(d)
        rel2 = user_relations(d)
        lc = make_learner("explicit_retained_delta", v7["learner"])
        eps = [f"e{i + 1:03d}" for i in range(d["n_episodes"])]
        for x in d["accepted"]:
            attr = [list(zip(ev, s[0])) for s in sols]
            def active(sol):
                return [(e, ep) for e, ep in sol if (e[2] == "general" and eps.index(ep) <= eps.index(x["episode_id"])) or ep == x["episode_id"]]
            acts = [active(s) for s in attr]
            variants = {json.dumps(v) for v in acts}
            row = {"dialog_id": did, "turn": x["turn"], "episode_id": x["episode_id"], "root_relation": x["relation_id"],
                   "final_relation": x["final_relation_id"], "user_relations_v2": " ＋ ".join(rel2[x["turn"]]),
                   "df_shade": f"{x['delta_f']['shade_proximity']:+.3e}", "df_central": f"{x['delta_f']['central_openness']:+.3e}",
                   "evidence_active": " ".join(f"{e[0]}{e[1]:+d}:{e[2]}" for e, _ in acts[0]) if acts else "",
                   "evidence_attribution": "一意" if len(variants) <= 1 else "未確認（複数の割当が整合）"}
            stage = []
            if not acts or not acts[0]:
                stage = ["有効な根拠なし"]
            else:
                for e, _ in acts[0]:
                    r1 = v7["learner"]["retained_evidence"]["relation_feature_map"].get(x["relation_id"]) or []
                    r2 = {f for r in rel2[x["turn"]] for f in v7["learner"]["retained_evidence"]["relation_feature_map"].get(r) or []}
                    df = x["delta_f"][e[0]]
                    if e[0] not in r1:
                        stage.append("関連判定で停止" + ("（v2 なら関連）" if e[0] in r2 else "（v2 でも無関連）"))
                    elif e[1] * df < 0 and abs(df) < EPS_DF:
                        stage.append("差分ほぼ0（逆向き, guard除外）")
                    elif e[1] * df < 0:
                        stage.append("guard で除外")
                    elif abs(df) < EPS_DF:
                        stage.append("差分ほぼ0（数値更新のみ）")
                    else:
                        stage.append("実更新")
            row["stage_v1"] = " / ".join(sorted(set(stage)))
            row["in_first_delegation_time"] = "曖昧要求より前" if (amb and x["turn"] < amb["turn"]) else "曖昧要求以後または要求なし"
            acc_rows.append(row)
        if d["condition"] != "explicit_state":
            continue
        ls = labels[did]
        temps = {t["episode_id"] for t in d["turns"] for l in ls if l["temp"] and l["turn"] == t["turn"] and t.get("episode_id")}
        before = [l for l in ls if l["prefs"] and (amb is None or l["turn"] < amb["turn"])]
        kinds = sorted({c for l in before for c in l["cats"] if c in ("GEN", "EMB", "CHG")})
        epb = {t["episode_id"] for t in d["turns"] if t.get("episode_id") and amb and t["turn"] < amb["turn"]}
        ev_before = [sum(1 for e in s[0] if e in epb) for s in sols]
        accb = [x for x in acc_rows if x["dialog_id"] == did and x["in_first_delegation_time"] == "曖昧要求より前"]
        if amb is None:
            first = "任せる依頼に至らず"
        elif not before:
            first = "好みの発話なし（学習を期待しない）"
        elif ev_before and max(ev_before) == 0:
            first = "抽出: 好みの発話あり・根拠記録なし（LLMが出さなかったか検証で破棄されたかは未確認）"
        elif ev_before and len(set(ev_before)) > 1:
            first = "未確認（根拠の所属が一意でない）"
        else:
            first = "根拠あり: " + "; ".join(x["stage_v1"] for x in accb)
        stages.append({"dialog_id": did, "labels_before_delegation": " ".join(kinds) or "なし", "evidence_final": rows[did]["evidence"],
                       "evidence_attribution": "一意" if uniq else f"{len(sols)}通り", "evidence_in_episodes_before_delegation":
                       "" if not ev_before else (str(ev_before[0]) if len(set(ev_before)) == 1 else f"{min(ev_before)}〜{max(ev_before)}"),
                       "adopted_before_delegation": len(accb), "stop_at_first_delegation": first,
                       "final_weight": m["final_weight_norm_replayed"],
                       "after_delegation": "; ".join(f"T{x['turn']} {x['stage_v1']}" for x in acc_rows
                                                     if x["dialog_id"] == did and x not in accb)})
        # 同じラベル・編集記録での方式比較
        for policy in ("strict", "inclusive", "observed"):
            if policy == "observed":       # 当時実際に記録された根拠（所属 episode が一意の対話だけ）。手番は episode 内の最後の発話とみなす
                if not uniq:
                    continue
                evs = []
                for (f, p, sc, _), e in zip(ev, sols[0][0]):
                    last = max(t["turn"] for t in d["turns"] if t.get("episode_id") == e and t["decision"] in ("say", "revise"))
                    evs.append((last, e, f, p, sc))
            else:
                evs = evidence_from_labels(d, ls, policy)
            for name, cfg, lid in (("no_update", v8, "no_update"), ("retained_v1", v7, "explicit_retained_delta"),
                                   ("retained_v2", v8, "explicit_retained_delta"), ("net_v2(追加)", v8, "explicit_net_delta"),
                                   ("direct_state", v8, "explicit_direct_state")):
                wf, trace = replay(d, evs, temps, rel2, cfg, lid)
                r = {"dialog_id": did, "persona": d["persona"], "policy": policy, "method": name,
                     "w_shade": round(wf["shade_proximity"], 6), "w_central": round(wf["central_openness"], 6),
                     "excluded_temporary": sum(bool(t[1].get("excluded_temporary")) for t in trace)}
                kmain = max(ws, key=lambda k: abs(ws[k]))
                r["final_sign"] = "正" if wf[kmain] * ws[kmain] >= EPS_W else ("逆" if wf[kmain] * ws[kmain] <= -EPS_W else "0")
                r["other_feature_nonzero"] = int(any(abs(wf[k]) >= EPS_W for k in wf if k != kmain))
                if amb:
                    wa, _ = replay(d, evs, temps, rel2, cfg, lid, until=amb["turn"])
                    cid = rb.planner.rank(amb["cands"], wa)[0]["candidate_id"]
                    zero = rb.planner.rank(amb["cands"], {k: 0.0 for k in wa})[0]["candidate_id"]
                    cands = [{"candidate_id": c["candidate_id"], "features": c["features"]["values_by_id"], "moved_m": c["moved_m"]}
                             for c in amb["cands"]]
                    r.update(amb_state_norm=round(math.sqrt(sum(v * v for v in wa.values())), 6),
                             amb_gap=ambiguous_quality(ws, cands, cid, site_diagonal(d["initial_scene"]))["gap"],
                             amb_gap_no_pref=ambiguous_quality(ws, cands, zero, site_diagonal(d["initial_scene"]))["gap"],
                             choice_changed=int(cid != zero))
                rep.append(r)
    wcsv(out / "metrics_corrected.csv", met)
    byc = []
    for c in CONDS:
        rs = [r for r in met if r["condition"] == c]
        ra = [r for r in rs if "first_amb_gap" in r]
        mean = lambda xs: round(sum(xs) / len(xs), 4) if xs else None
        byc.append({"condition": c, "dialogs": len(rs), "adopted_any": sum(r["adopted_edits"] > 0 for r in rs),
                    "numeric_nonzero_final": sum(r["numeric_nonzero_final_weight"] for r in rs),
                    "nonzero_final(>=1e-3)": sum(r["nonzero_final_weight"] for r in rs),
                    "delegation_reached": len(ra), "mean_first_amb_gap": mean([r["first_amb_gap"] for r in ra]),
                    "mean_first_amb_gap_if_no_pref": mean([r["first_amb_gap_if_no_preference"] for r in ra]),
                    "first_amb_same_as_no_pref": sum(r["first_amb_same_as_no_preference"] for r in ra),
                    "accepted_as_is": sum(r["amb_accepted_as_is"] for r in ra),
                    "mean_revise_before": mean([r["revise_before_amb"] for r in rs]), "mean_revise_after": mean([r["revise_after_amb"] for r in ra]),
                    "mean_dU_before": mean([r["delta_u_before_amb"] for r in ra]), "mean_dU_after": mean([r["delta_u_after_amb"] for r in ra]),
                    "mean_dU_total": mean([r["delta_u_total"] for r in rs]),
                    "relocate_free_not_delegated": sum(r["relocate_free_not_delegated"] for r in rs)})
    wcsv(out / "metrics_by_condition.csv", byc)
    wcsv(out / "stages_explicit.csv", stages)
    wcsv(out / "accepted_edits.csv", acc_rows)
    wcsv(out / "replay.csv", rep)
    summ = []
    for policy in ("strict", "inclusive", "observed"):
        for name in dict.fromkeys(r["method"] for r in rep):
            rs = [r for r in rep if r["policy"] == policy and r["method"] == name]
            ra = [r for r in rs if "amb_gap" in r]
            summ.append({"policy": policy, "method": name, "dialogs": len(rs), "final_correct_sign": sum(r["final_sign"] == "正" for r in rs),
                         "final_wrong_sign": sum(r["final_sign"] == "逆" for r in rs), "other_feature_nonzero": sum(r["other_feature_nonzero"] for r in rs),
                         "delegations": len(ra), "state_nonzero_at_delegation": sum(r["amb_state_norm"] >= EPS_W for r in ra),
                         "choice_changed": sum(r["choice_changed"] for r in ra), "mean_gap": round(sum(r["amb_gap"] for r in ra) / len(ra), 4),
                         "better_than_no_pref": sum(r["amb_gap"] < r["amb_gap_no_pref"] - 1e-9 for r in ra),
                         "worse_than_no_pref": sum(r["amb_gap"] > r["amb_gap_no_pref"] + 1e-9 for r in ra)})
    wcsv(out / "replay_summary.csv", summ)
    cnt = Counter((r["in_first_delegation_time"], r["stage_v1"]) for r in acc_rows)
    (out / "summary.json").write_text(json.dumps({"by_condition": byc, "replay": summ, "accepted_stage_counts": [
        {"time": k[0], "stage": k[1], "n": v} for k, v in sorted(cnt.items())]}, ensure_ascii=False, indent=1), encoding="utf-8")
    for x in byc + stages + summ:
        print(json.dumps(x, ensure_ascii=False))
    for k, v in sorted(cnt.items()):
        print(v, k)


if __name__ == "__main__":
    main()
