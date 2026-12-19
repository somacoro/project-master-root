"""pw-dev-v8: 十分性の基準と、数値を含まない希望・反応の無送信診断（新規の研究 API は使わない。送信 0 回）。

  suff     … R2 の r2B、P002〜P005 を基準案とする 4 時点で、G4 の全域の座席の十分性の基準量だけを
              S-current（直近の値。実行時の方式）と S-first（最初に述べた 9 席を保つ診断条件）で比べる。
              先に S-current が保存した候補集合・選択 ID・主要な評価値を再現することを確かめる。
  nonnum   … 数値を含まない希望・反応 10 文について、期待する意味と、記録・評価方法が表す意味を対応付ける。
              N1: 既存の実LLM応答（v5 の対照例、R2 の保存応答）、N2: 模擬の抽出出力の変換・状態適用（実LLMではない）、
              N3: R2 の保存記録での未言及・再言及・不満・再要求の後の記録の変化。
  figures  … 修論と説明用の図（保存値から。新しい計算はしない）。
  manifest … 終了時の照合（旧版のコード・保存結果・台帳が変わっていないこと）。

診断の条件は protocol/prereg_v8.json（S-first の計算と人工例の変換の前に保存）。原記録を使う分析は全て事後・探索的分析。
出力: doc/research/spatial_consensus/step2_v2/pref_weights/v8/runs/<run_id>/。v7 以前の保存先には書かない。旧版のコードは変えない。
"""
import argparse
import copy
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.setdefault("PW_V7_SCRATCH", os.environ.get("PW_V8_SCRATCH", "/private/tmp/claude-501/s/285078672794/scratchpad/v8_work"))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw_v7 as V7  # noqa: E402  （R2 の保存記録の読み込み・候補集合の作り直し・旧版の採点を再利用する。v7 の出力先には書かない）
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w3 import select3 as S3  # noqa: E402
from plaza_backend.consensus_w5 import select5 as S5  # noqa: E402
from plaza_backend.consensus_w5.eventlog5 import EventLog5  # noqa: E402

sys.argv = _ARGV
R = V7.R
OUT8 = V7.PW.OUT / "v8"
RUN_ID = "pw-v8-20261219a"
RUN8 = OUT8 / "runs" / RUN_ID
PERSONS = V7.PERSONS
MODES = V7.MODES
DID = "r2B"
TIME_POINTS = (2, 3, 4, 5)
TARGET_BENCH = "bench#3"          # 南西の階段そばのベンチ（v7 の診断で公開の目印から特定）
SUFF_KEY = ("seats", "site")
jdump, load, sha_obj = V7.jdump, V7.load, V7.sha_obj


def prereg_sha():
    return (OUT8 / "protocol" / "prereg_v8.sha256").read_text(encoding="utf-8").split()[0]


def file_sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ==================================================================================== 十分性の基準（S-current と S-first）
_ROWS = {}


def event_rows(did):
    """保存した確定イベント（発話の順）。"""
    if did not in _ROWS:
        _ROWS[did] = EventLog5.from_json(V7.dialogue(did)["state"]["event_log"]).rows
    return _ROWS[did]


def first_sufficiency(did, person=None, key=SUFF_KEY):
    """person が key（項目, 範囲）について最初に明示的に十分と述べた確定イベント。保存した確定イベントから機械的に探す。"""
    person = person or "G4"
    st = V7.dialogue(did)["state"]
    rounds = {u["utterance_id"]: int(u["round"][5:]) for u in st["utterances"]}
    for row in event_rows(did):
        ev = row["event"]
        if ev.get("person") != person or ev.get("kind") != "sufficiency":
            continue
        sc = (ev.get("target") or {}).get("scope")
        if (ev["target"].get("item"), "site" if not sc or sc.get("kind") in (None, "site") else None) != key:
            continue
        return {"utterance_id": row["utterance_id"], "round": rounds[row["utterance_id"]], "event_id": row["event_id"], "base_proposal_id": row["base_proposal_id"], "base_value": ev.get("base_value"), "span": ev.get("span")}
    return None


def explicit_changes(did, k, first, person="G4", key=SUFF_KEY):
    """最初の十分性の表明より後、round k までに、person が key について明示した変更（事前の規則の (a)〜(c)）。"""
    st = V7.dialogue(did)["state"]
    rounds = {u["utterance_id"]: int(u["round"][5:]) for u in st["utterances"]}
    found, seen_restate = [], []
    for row in event_rows(did):
        ev = row["event"]
        j = rounds[row["utterance_id"]]
        if ev.get("person") != person or j <= first["round"] or j > k:
            continue
        t = ev.get("target") or {}
        sc = t.get("scope")
        site = not sc or sc.get("kind") in (None, "site")
        items = [t.get("item")] + list(t.get("items") or [])
        if key[0] not in items or not site:
            continue
        kind = ev.get("kind")
        if kind == "sufficiency":
            seen_restate.append({"utterance_id": row["utterance_id"], "round": j, "span": ev.get("span")})
        elif kind in ("withdraw", "withdrawal", "level_goal") or (kind == "wish" and ev.get("direction") == "+") or (kind == "op_goal" and ev.get("usable", True) and (ev.get("direction") == "+" or (ev.get("quantity") or {}).get("mode") in ("delta", "total"))):
            found.append({"utterance_id": row["utterance_id"], "round": j, "kind": kind, "direction": ev.get("direction"), "span": ev.get("span")})
    return found, seen_restate


def op_class(cand, base_seats):
    ops = cand["ops"]
    kinds = {o["op"] for o in ops}
    seats = cand["features"]["seats"]
    cls = []
    if cand["n_edits"] == 0:
        cls.append("維持")
    if seats > base_seats:
        cls.append("増席")
    if seats < base_seats:
        cls.append("減席")
    if ops and kinds == {"move_object"} and seats == base_seats:
        cls.append("移動のみ")
    if any(o["op"] == "move_object" and o.get("id") == TARGET_BENCH for o in ops):
        cls.append("対象のベンチの移動（参考）")
    return cls


CLASSES = ("維持", "増席", "減席", "移動のみ", "対象のベンチの移動（参考）")


def _scope_south(pms):
    for sb in (pms["G3"].get("subs") or {}).get("seats") or []:
        if sb["scope_key"].startswith("geo:"):
            return sb["scope"], sb["scope_key"]
    return None, None


def _row(row, cand, ev, south):
    pp = {}
    for p, v in row["per_person"].items():
        pp[p] = {"U": v["U"], "s": v["s"], "w": v["w"],
                 "detail": {k: [{kk: d.get(kk) for kk in ("scope_key", "value", "s", "suff_base") if d.get(kk) is not None} for d in ds] for k, ds in v["detail"].items()}}
    return {"cand_id": row["cand_id"], "rank": row["rank"], "n_edits": row["n_edits"], "ops_text": V7.P6.P3.ops_text(cand["ops"]) if cand["ops"] else "（変更なし）",
            "features": {f: cand["features"][f] for f in V7.FEATS}, "seats_south": ev.value(cand, "seats", south) if south else None,
            "F": row["F"], "M": row["M"], "total": row["total"], "op_unmet": row["op_unmet"], "geom": row["geom"], "per_person": pp,
            "op_goals": [{kk: g.get(kk) for kk in ("person", "item", "scope", "goal_type", "direction", "met", "skipped") if g.get(kk) is not None} for g in row["op_goals"]]}


def _score(ev, cands, pms, og, base_cand):
    e = R.env()
    return S5.score5(ev, cands, pms, og, base_cand, {"tie_rule": e["settings"]["tie_rule"]})


def suff_point(k):
    t0 = time.time()
    e = R.env()
    dl = V7.dialogue(DID)
    rr = dl["rounds"][f"round{k}"]
    base_id = rr["base"]
    cands = V7.get_set(DID, k)                      # 旧版の生成規則で作り直し、保存した集合ハッシュ・件数と照合（合わなければ停止する）
    set_hash = CA.candidate_set_hash(cands)
    cx = V7.context_at(DID, k)
    ev = cx["ev"]
    store = V7.old_store(DID, k)                    # 保存した確定イベントを round k まで適用（読み直さない）
    by = {c["cand_id"]: c for c in cands}
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    base_seats = base_cand["features"]["seats"]
    og = store.op_goals_active(base_id)
    first = first_sufficiency(DID)
    changes, restated = explicit_changes(DID, k, first)

    # ---- S-current（実行時の方式）と、保存値との照合
    cur = {}
    for m in MODES:
        pms = {p: store.person_model(p, m, base_id) for p in PERSONS}
        cur[m] = {"pms": pms, "r": _score(ev, cands, pms, og, base_cand)}
    south, south_key = _scope_south(cur["B"]["pms"])
    rep = {"set_hash": set_hash == rr["candidates"]["set_hash"], "n_candidates": len(cands) == rr["candidates"]["n"]}
    for m in MODES:
        sv, r = rr["selection"][m], cur[m]["r"]
        top = r["by_id"][r["chosen"]]
        bs = r["by_id"][base_cand["cand_id"]]
        rep[m] = {"chosen": r["chosen"] == sv["chosen"], "n_ties": r["n_ties"] == sv["n_ties"], "total": top["total"] == sv["total_chosen"], "F": top["F"] == sv["F_chosen"], "M": top["M"] == sv["M_chosen"],
                  "U": {p: top["per_person"][p]["U"] == sv["U_chosen"][p] for p in PERSONS}, "op_unmet": top["op_unmet"] == sv["op_unmet_chosen"],
                  "top5": [x["cand_id"] for x in r["rows"][:5]] == [x["cand_id"] for x in sv["top"]], "top5_total": [x["total"] for x in r["rows"][:5]] == [x["total"] for x in sv["top"]],
                  "base_row": {"rank": bs["rank"] == sv["base_row"]["rank"], "total": bs["total"] == sv["base_row"]["total"], "U": {p: bs["per_person"][p]["U"] == sv["base_row"]["per_person"][p]["U"] for p in PERSONS}},
                  "suff": {f"{kk[0]}|{kk[1]}": v for kk, v in cur[m]["pms"]["G4"]["suff"].items()} == sv["suff"]["G4"]}

    def flat(o):
        if isinstance(o, dict):
            return all(flat(v) for v in o.values() if v is not None)
        return bool(o)
    reproduced = flat(rep)

    out = {"round": f"round{k}", "base": base_id, "next": rr["next"], "n_candidates": len(cands), "set_hash": set_hash, "saved_choice": rr["selection"]["B"]["chosen"],
           "reproduction_S_current": {"all_match": reproduced, "checks": rep}, "first_sufficiency": first, "restated_sufficiency_after_first": restated, "explicit_changes_after_first": changes,
           "weights": {m: {p: cur[m]["pms"][p]["weights"] for p in PERSONS} for m in MODES}, "modes_agree_S_current": len({cur[m]["r"]["chosen"] for m in MODES}) == 1,
           "op_goals_active": [{kk: g.get(kk) for kk in ("person", "goal_type", "direction", "usable") if g.get(kk) is not None} | {"item": g["target"]["item"], "scope": (g["target"].get("scope") or {}).get("label")} for g in og],
           "south_scope_key": south_key, "base_features": {f: base_cand["features"][f] for f in V7.FEATS}, "base_seats_south": ev.value(base_cand, "seats", south) if south else None}
    if not reproduced:
        out["S_first"] = {"computed": False, "reason": "S-current が保存値を再現しなかった"}
        return out, None
    if changes:
        out["S_first"] = {"computed": False, "reason": "最初の十分性の表明より後に、同じ項目・範囲の明示の変更がある（事前の規則）", "changes": changes}
        return out, None

    # ---- S-first（G4 の (座席, 全域) の基準量だけを、最初に述べた時の値に保つ）
    first_value = first["base_value"]              # 最初の十分性の表明の基準量（確定イベントに保存された、参照する案の公開の値）
    if first_value is None:
        out["S_first"] = {"computed": False, "reason": "最初の十分性の表明に基準量がない"}
        return out, None
    fst = {}
    for m in MODES:
        pms = copy.deepcopy(cur[m]["pms"])
        pms["G4"]["suff"][SUFF_KEY] = first_value
        fst[m] = {"pms": pms, "r": _score(ev, cands, pms, og, base_cand)}
    out["suff_base_G4_seats_site"] = {"S-current": cur["B"]["pms"]["G4"]["suff"].get(SUFF_KEY), "S-first": first_value}

    conds = {"S-current": cur, "S-first": fst}
    cls_of = {c["cand_id"]: op_class(c, base_seats) for c in cands}
    out["class_counts"] = {cl: sum(1 for v in cls_of.values() if cl in v) for cl in CLASSES}
    res = {}
    for name, cd in conds.items():
        r = cd["B"]["r"]
        top = r["by_id"][r["chosen"]]
        bs = r["by_id"][base_cand["cand_id"]]
        reps = {}
        for cl in CLASSES:
            x = next((x for x in r["rows"] if cl in cls_of[x["cand_id"]]), None)
            reps[cl] = _row(x, by[x["cand_id"]], ev, south) if x else None
        res[name] = {"chosen_by_mode": {m: cd[m]["r"]["chosen"] for m in MODES}, "modes_agree": len({cd[m]["r"]["chosen"] for m in MODES}) == 1, "n_ties": r["n_ties"], "ties_first10": r["ties"][:10],
                     "decided_by": S3.decided_by(r),
                     "chosen": _row(top, by[r["chosen"]], ev, south), "no_edit": _row(bs, base_cand, ev, south), "runner_up_non_tie": next((_row(x, by[x["cand_id"]], ev, south) for x in r["rows"] if x["cand_id"] not in r["ties"]), None),
                     "representatives": reps, "top10": [{"rank": x["rank"], "cand_id": x["cand_id"], "total": x["total"], "seats": by[x["cand_id"]]["features"]["seats"], "n_edits": x["n_edits"], "U": {p: x["per_person"][p]["U"] for p in PERSONS}} for x in r["rows"][:10]]}
    out["conditions"] = res

    # ---- 同じ候補の評価差と、順位の変化
    rc, rf = cur["B"]["r"], fst["B"]["r"]
    cross = {}
    for cl in CLASSES:
        rep_c = res["S-current"]["representatives"][cl]
        if rep_c:
            x = rf["by_id"][rep_c["cand_id"]]
            cross[cl] = {"cand_id": rep_c["cand_id"], "S-current": {"rank": rep_c["rank"], "total": rep_c["total"], "U": {p: rep_c["per_person"][p]["U"] for p in PERSONS}},
                         "S-first": {"rank": x["rank"], "total": x["total"], "U": {p: x["per_person"][p]["U"] for p in PERSONS}}}
    n_val = sum(1 for c in cands if rc["by_id"][c["cand_id"]]["total"] != rf["by_id"][c["cand_id"]]["total"])
    n_u4 = sum(1 for c in cands if rc["by_id"][c["cand_id"]]["per_person"]["G4"]["U"] != rf["by_id"][c["cand_id"]]["per_person"]["G4"]["U"])
    n_u3 = sum(1 for c in cands if rc["by_id"][c["cand_id"]]["per_person"]["G3"]["U"] != rf["by_id"][c["cand_id"]]["per_person"]["G3"]["U"])
    n_rank = sum(1 for c in cands if rc["rank"][c["cand_id"]] != rf["rank"][c["cand_id"]])
    by_seats = {}
    for c in cands:
        s = c["features"]["seats"]
        d = by_seats.setdefault(s, {"n": 0, "best_rank_S-current": None, "best_rank_S-first": None, "G4_s_seats": {}})
        d["n"] += 1
        for nm, r in (("S-current", rc), ("S-first", rf)):
            rk = r["rank"][c["cand_id"]]
            if d[f"best_rank_{nm}"] is None or rk < d[f"best_rank_{nm}"]:
                d[f"best_rank_{nm}"] = rk
            d["G4_s_seats"][nm] = r["by_id"][c["cand_id"]]["per_person"]["G4"]["s"]["seats"]
    out["effect"] = {"level1_values": {"n_candidates_total_changed": n_val, "n_candidates_G4_U_changed": n_u4, "n_candidates_G3_U_changed": n_u3},
                     "level2_ranks": {"n_candidates_rank_changed": n_rank, "top10_same": [x["cand_id"] for x in rc["rows"][:10]] == [x["cand_id"] for x in rf["rows"][:10]],
                                      "rank_of_S-current_choice_under_S-first": rf["rank"][rc["chosen"]], "rank_of_S-first_choice_under_S-current": rc["rank"][rf["chosen"]]},
                     "level3_choice": {"same_chosen_id": rc["chosen"] == rf["chosen"], "same_physical": by[rc["chosen"]]["physical_key"] == by[rf["chosen"]]["physical_key"],
                                       "S-current": rc["chosen"], "S-first": rf["chosen"]},
                     "same_candidate_cross_scoring": cross, "by_total_seats": {str(s): by_seats[s] for s in sorted(by_seats)}}

    # ---- G3 の記録と評価関数の対応
    ps3 = store.p["G3"]
    utt = {u["person"]: u for u in rr["utterances"]}
    g3s = sorted({(c["features"]["seats"], ev.value(c, "seats", south)) for c in cands}) if south else []
    south_vals = sorted({v for _, v in g3s})
    out["G3_check"] = {"utterance_at_base": {"utterance_id": utt["G3"]["utterance_id"], "text": utt["G3"]["text"]} if "G3" in utt else None,
                       "reaction_status": rr["termination_basis"]["statuses"].get("G3"), "evaluable_items_and_weights": cur["B"]["pms"]["G3"]["weights"],
                       "note_weight": "重み 1.0 は評価可能な項目が 1 つ（座席）であることによる。本人が座席を他の全ての希望より重要と述べた記録ではない",
                       "active_wishes": [{kk: w.get(kk) for kk in ("item", "scope_key", "direction", "status") if w.get(kk) is not None} for w in ps3.active_wishes()],
                       "held_wishes": rr["records_after"]["G3"]["held_wish_keys"], "sufficiency": rr["records_after"]["G3"]["sufficiency"], "floor": rr["records_after"]["G3"]["floor"],
                       "scale_seats": cx["ev"].norm["seats"] if hasattr(cx["ev"], "norm") else None,
                       "south_seats_values_in_candidates": south_vals,
                       "U_G3_by_south_seats": {str(v): next(rc["by_id"][c["cand_id"]]["per_person"]["G3"]["U"] for c in cands if ev.value(c, "seats", south) == v) for v in south_vals} if south else None}
    full = [{"cand_id": c["cand_id"], "seats": c["features"]["seats"], "seats_south": ev.value(c, "seats", south) if south else None, "n_edits": c["n_edits"], "classes": cls_of[c["cand_id"]],
             "S-current": {"rank": rc["rank"][c["cand_id"]], "total": rc["by_id"][c["cand_id"]]["total"], "U_G3": rc["by_id"][c["cand_id"]]["per_person"]["G3"]["U"], "U_G4": rc["by_id"][c["cand_id"]]["per_person"]["G4"]["U"], "op_unmet": rc["by_id"][c["cand_id"]]["op_unmet"]},
             "S-first": {"rank": rf["rank"][c["cand_id"]], "total": rf["by_id"][c["cand_id"]]["total"], "U_G3": rf["by_id"][c["cand_id"]]["per_person"]["G3"]["U"], "U_G4": rf["by_id"][c["cand_id"]]["per_person"]["G4"]["U"], "op_unmet": rf["by_id"][c["cand_id"]]["op_unmet"]}}
            for c in cands]
    out["all_rows_sha256"] = sha_obj(full)
    out["sec"] = round(time.time() - t0, 1)
    # 評価側だけ: 各条件の選択案が満たす私的条件（処理には使わない）
    ev_only = {"round": f"round{k}", "private_conditions_met_by_chosen": {nm: {p: {kk: (r_ := R.eval_conditions(p, by[conds[nm]["B"]["r"]["chosen"]], ev))[kk] for kk in ("n_met", "n", "all_met")} for p in PERSONS} for nm in conds}}
    return out, {"full": full, "ev_only": ev_only}


def cmd_suff(a):
    t0 = time.time()
    rows, ev_only = [], []
    for k in TIME_POINTS:
        out, extra = suff_point(k)
        rows.append(out)
        jdump(RUN8 / "sufficiency" / f"suff_round{k}.json", out)
        if extra:
            ev_only.append(extra["ev_only"])
            work = Path(os.environ["PW_V7_SCRATCH"]) / "v8_rows"
            work.mkdir(parents=True, exist_ok=True)
            (work / f"suff_rows_round{k}.json").write_text(json.dumps(extra["full"], ensure_ascii=False), encoding="utf-8")
        print(json.dumps({"round": out["round"], "reproduced": out["reproduction_S_current"]["all_match"], "suff": out.get("suff_base_G4_seats_site"),
                          "choice": (out.get("effect") or {}).get("level3_choice"), "sec": out.get("sec")}, ensure_ascii=False), flush=True)
    summ = {"version": "pw-v8-sufficiency-v1", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "dialogue": DID, "api_calls": 0,
            "all_S_current_reproduced": all(r["reproduction_S_current"]["all_match"] for r in rows),
            "points": [{"round": r["round"], "base": r["base"], "n_candidates": r["n_candidates"], "set_hash": r["set_hash"], "reproduced": r["reproduction_S_current"]["all_match"],
                        "suff_base": r.get("suff_base_G4_seats_site"), "explicit_changes": r["explicit_changes_after_first"], "restated": len(r["restated_sufficiency_after_first"]),
                        "level1_values": (r.get("effect") or {}).get("level1_values"), "level2_ranks": (r.get("effect") or {}).get("level2_ranks"), "level3_choice": (r.get("effect") or {}).get("level3_choice"),
                        "chosen": {nm: {"cand_id": c["chosen"]["cand_id"], "ops_text": c["chosen"]["ops_text"], "seats": c["chosen"]["features"]["seats"], "seats_south": c["chosen"]["seats_south"], "total": c["chosen"]["total"],
                                        "U": {p: c["chosen"]["per_person"][p]["U"] for p in PERSONS}, "U_no_edit": {p: c["no_edit"]["per_person"][p]["U"] for p in PERSONS}, "total_no_edit": c["no_edit"]["total"], "n_ties": c["n_ties"]}
                                   for nm, c in (r.get("conditions") or {}).items()},
                        "class_counts": r.get("class_counts"), "all_rows_sha256": r.get("all_rows_sha256")} for r in rows],
            "wall_sec": round(time.time() - t0, 1),
            "note": "各時点は、実際に提示した基準案からの 1 巡の比較。別の案が選ばれた後の反応は観測していない。候補ごとの全行は作業用の場所に置き、ここには要約値（all_rows_sha256）だけを残す"}
    jdump(RUN8 / "sufficiency" / "suff_summary.json", summ)
    jdump(RUN8 / "sufficiency" / "evaluator_only" / "suff_private_conditions.json", {"version": "pw-v8-sufficiency-evaluator-only-v1", "note": "評価側だけの照合。支援側の処理には使っていない", "rows": ev_only})
    print(json.dumps({k_: v for k_, v in summ.items() if k_ != "points"}, ensure_ascii=False))


# ==================================================================================== 数値を含まない希望・反応（N1〜N3）
MEANINGS = {
    "M01": "座席を増やしたい", "M02": "12席以上ほしい", "M03": "座れる場所がほしい", "M04": "人が集まって座れる場所がほしい", "M05": "今の座れる場所を残したい",
    "M06": "座席はもう十分", "M07": "芝生はもう少し広くしたい", "M08": "芝生が残るなら座席は少し減ってもよい", "M09": "席を増やすより、既存のベンチを移してほしい", "M10": "今回はこの案でよい"}
# N1: 既存の実LLM応答がある例の指定（変換の結果を見る前に決めた。v5 は主評価反復 #1、R2 は対話と発話 ID）
EXISTING = {
    "M01": {"v5": ["e09", "P13a", "P24b"], "r2": [("r2B", "G3-k01")]},
    "M02": {"v5": ["e13"], "r2": [("r1A", "G3-open"), ("r1A", "G4-open"), ("r2B", "G3-open")]},
    "M03": {"v5": ["P16b", "e04"], "r2": []},
    "M04": {"v5": [], "r2": [("r1A", "G3-open"), ("r2B", "G3-open")]},
    "M05": {"v5": ["P22b"], "r2": [("r2B", "G3-k03"), ("r2B", "G3-k09")]},
    "M06": {"v5": ["e16", "P08a"], "r2": [("r2B", "G4-k02"), ("r2B", "G4-k03")]},
    "M07": {"v5": ["e30", "P04b"], "r2": []},
    "M08": {"v5": ["e17", "e22", "P09a", "P08b", "P05b"], "r2": []},
    "M09": {"v5": [], "r2": [("r2B", "G4-k05"), ("r2B", "G4-k06"), ("r2B", "G4-k09")]},
    "M10": {"v5": ["e25", "P21a", "P22a", "P23a"], "r2": [("r2B", "G3-k03")]},
    "再言及・不満・根拠不足": {"v5": ["P16b", "P04b", "P20b", "e27", "P03b"], "r2": []},
}


def _mk(**kw):
    from plaza_backend.consensus_w5 import iprime3 as I3
    it = copy.deepcopy(I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(kw)
    return it


def mock_outputs():
    """模擬の抽出出力（I′ の出力仕様に沿って開発担当が書いたもの。実LLMの抽出ではない）。M01・M03・M07 は許容する別の読みも置く。"""
    site = {"type": "none", "labels": [], "logic": None, "text": None}
    T = MEANINGS
    return {
        "M01": [("wish", [_mk(type="wish", span=T["M01"], item="seats", scope=site, direction="+", persistence="persistent")]),
                ("op_request", [_mk(type="op_request", span=T["M01"], item="seats", scope=site, direction="+", persistence="this_turn")])],
        "M02": [("wish+quantity", [_mk(type="wish", span=T["M02"], item="seats", scope=site, direction="+", quantity={"value": 12, "unit": "席", "mode": "total"}, persistence="persistent")])],
        "M03": [("wish(+)", [_mk(type="wish", span=T["M03"], item="seats", scope=site, direction="+", persistence="persistent")]),
                ("wish(向きなし)", [_mk(type="wish", span=T["M03"], item="seats", scope=site, direction=None, persistence="persistent")])],
        "M04": [("wish(+)", [_mk(type="wish", span=T["M04"], item="seats", scope=site, direction="+", persistence="persistent")]),
                ("wish(+)と未対応", [_mk(type="wish", span="座れる場所がほしい", item="seats", scope=site, direction="+", persistence="persistent"),
                                   _mk(type="unsupported", span="人が集まって座れる", persistence="persistent", topic="席のまとまり（集まって座れること）")])],
        "M05": [("wish(維持)", [_mk(type="wish", span=T["M05"], item="seats", scope=site, direction="maintain", persistence="persistent")])],
        "M06": [("sufficiency", [_mk(type="sufficiency", span=T["M06"], item="seats", scope=site, persistence="until_changed")])],
        "M07": [("op_request", [_mk(type="op_request", span=T["M07"], item="lawn_area", scope=site, direction="+", persistence="this_turn")]),
                ("wish", [_mk(type="wish", span=T["M07"], item="lawn_area", scope=site, direction="+", persistence="persistent")])],
        "M08": [("conditional_concession", [_mk(type="conditional_concession", span=T["M08"], comparison={"preferred": "lawn_area", "over": "seats", "form": "indirect"},
                                                concession={"decrease_of": "seats", "magnitude_word": "少し"}, condition_text="芝生が残るなら", persistence="conditional")])],
        "M09": [("op_request(個別の物体)", [_mk(type="op_request", span=T["M09"], object_text="ベンチ", object_id_text="既存のベンチ", persistence="this_turn")])],
        "M10": [("acceptance", [_mk(type="acceptance", span=T["M10"], persistence="this_proposal", proposal_ref={"reference": "current", "label": None})])],
    }


def _probe_cands(cands, saved_choice):
    """探針の候補（r2B の P002 からの候補集合。規則で選ぶ）。"""
    base = next(c for c in cands if c["n_edits"] == 0)
    one = [c for c in cands if c["n_edits"] == 1]

    def first(fn):
        xs = sorted((c for c in one if fn(c)), key=lambda c: c["order"])
        return xs[0] if xs else None
    lawn_small = sorted((c for c in one if c["ops"][0]["op"] == "set_region_variant" and c["features"]["lawn_area"] < base["features"]["lawn_area"]), key=lambda c: -c["features"]["lawn_area"])
    return {"変更なし": base, "増席（保存した次案。ベンチ 2 台追加）": next(c for c in cands if c["cand_id"] == saved_choice),
            "減席（ベンチ 1 台撤去）": first(lambda c: c["ops"][0]["op"] == "remove_object"),
            "移動のみ（ベンチ 1 台）": first(lambda c: c["ops"][0]["op"] == "move_object" and c["features"]["seats"] == base["features"]["seats"]),
            "芝生を狭める（形の切替）": lawn_small[0] if lawn_small else None,
            "芝生を広げる（形の切替）": first(lambda c: c["ops"][0]["op"] == "set_region_variant" and c["features"]["lawn_area"] > base["features"]["lawn_area"])}


def _store_view(store, q, base_id, levels=False):
    ps = store.p[q]
    pm = store.person_model(q, "B", base_id)
    v = {"active_wishes": [f"{w['item']}|{w['scope_key']}|{w.get('direction')}" for w in ps.active_wishes()],
         "held_wishes": sorted(f"{k_[0]}|{k_[1]}" for k_, w in ps.wishes.items() if w["status"] == "held_needs_new_evaluation"),
         "weights_B": pm["weights"], "sufficiency": {f"{k_[0]}|{k_[1]}": b for k_, b in pm["suff"].items()}, "comparisons": [f"{c['preferred']}>{c['over']}" for c in ps.active_comparisons()],
         "lists": {name: len(xs) for name, xs in ps.lists.items() if xs},
         "op_goals_active": [{"item": g["target"]["item"], "goal_type": g.get("goal_type"), "direction": g.get("direction"), "usable": g.get("usable", True)} for g in store.op_goals_active(base_id) if g.get("person") == q]}
    if levels:
        v["levels"] = [f"{e_['target']['item']}|{(e_['target'].get('scope') or {}).get('label') or 'site'}:{e_['level']['bound']}>={e_['level']['value']}" for e_ in store.levels_active() if e_["person"] == q]
    return v


def nonnum_artificial():
    from plaza_backend.consensus_w5 import iprime3 as I3
    from plaza_backend.consensus_w6 import convert6 as C6
    from plaza_backend.consensus_w6.records6 import RecordStore6
    from plaza_backend.consensus_w7 import interpret7 as I7
    from plaza_backend.consensus_w7 import select7 as S7
    from plaza_backend.consensus_w7.records7 import RecordStore7
    e = R.env()
    k, q = 2, "G4"
    rr = V7.dialogue(DID)["rounds"][f"round{k}"]
    base_id = rr["base"]
    cx = V7.context_at(DID, k)
    cands = V7.get_set(DID, k)
    probes = _probe_cands(cands, rr["selection"]["B"]["chosen"])
    pc = [c for c in probes.values() if c is not None]
    base_cand = probes["変更なし"]
    rows = []
    for mid, variants in mock_outputs().items():
        for vname, items in variants:
            uu = {"utterance_id": f"{q}-{mid}", "person": q, "text": MEANINGS[mid], "base_proposal_id": base_id}
            out = {"evidence": items}
            rec = {"meaning": mid, "text": MEANINGS[mid], "mock_variant": vname, "speaker": q, "base": base_id, "source": "模擬の抽出出力（開発担当が出力仕様に沿って書いた。実LLMの抽出ではない）", "paths": {}}
            for path in ("v6_runtime", "v7_alt_C3") + (("v7_alt_ALL",) if mid == "M09" else ()):
                if path == "v6_runtime":
                    res = C6.interpret6(out, uu, cx["X"], cx["vocab"], cx["order"], source_label=f"{I3.IPRIME3_VERSION}(iprime_mock)")
                    store = RecordStore6(PERSONS, e["settings"].get("store"))
                else:
                    res = I7.interpret7(out, uu, cx["X"], cx["vocab"], cx["order"], source_label=f"{I3.IPRIME3_VERSION}(iprime_mock)", rules=V7.RULES_ALL if path == "v7_alt_ALL" else V7.RULES["C3"], scene_spec=e["spec"])
                    store = RecordStore7(PERSONS, e["settings"].get("store"))
                log = V7.EventLog5()
                rws, _ = log.confirm5(uu, res["events"], "iprime_mock", I3.IPRIME3_VERSION, type(store).version, res["validation"])
                classes = [store.apply_event(row)["class"] for row in log.rows]
                val = res["validation"]
                view = _store_view(store, q, base_id, levels=path != "v6_runtime")
                pms = {p: store.person_model(p, "B", base_id) for p in PERSONS}
                og = store.op_goals_active(base_id)
                pr = {}
                if pms[q]["weights"]:
                    if path == "v6_runtime":
                        r = S5.score5(cx["ev"], pc, pms, og, base_cand, {"tie_rule": e["settings"]["tie_rule"]})
                    else:
                        r = S7.score7(cx["ev"], pc, pms, og, base_cand, {"tie_rule": e["settings"]["tie_rule"]}, levels=store.levels_active(), moves=(), use_levels=True, use_moves=False)
                    for name, c in probes.items():
                        if c is None:
                            pr[name] = None
                            continue
                        x = r["by_id"][c["cand_id"]]
                        pr[name] = {"seats": c["features"]["seats"], "lawn_area": c["features"]["lawn_area"], "s": x["per_person"][q]["s"], "U": x["per_person"][q]["U"], "op_unmet": x["op_unmet"], "level_unmet": x.get("level_unmet")}
                else:
                    pr = {"note": "話者に評価できる希望がなく、効用は計算されない（この発話だけでは人物の効用による候補の順位は変わらない）",
                          "op_unmet": {name: (sum(1 for g in [S5.goal_status5(cx["ev"], g_, c, base_cand, 1e-6) for g_ in og] if "met" in g and not g["met"]) if c is not None else None) for name, c in probes.items()} if og else None}
                if og:
                    met = sum(1 for c in cands if all(g.get("met") for g in [S5.goal_status5(cx["ev"], g_, c, base_cand, 1e-6) for g_ in og] if "met" in g))
                    pr["op_goal_met_in_full_candidate_set"] = {"n_met": met, "n_candidates": len(cands)}
                rec["paths"][path] = {"validation": {"n_items": len(val["items"]), "n_rejected": len(val["rejected"]), "errors": [x["errors"] for x in val["rejected"]], "output_errors": val["output_errors"]},
                                      "events": [{"kind": ev_["kind"], "item": (ev_.get("target") or {}).get("item"), "scope": ((ev_.get("target") or {}).get("scope") or {}).get("label") or ((ev_.get("target") or {}).get("scope") or {}).get("kind"),
                                                  "direction": ev_.get("direction"), "valid": (ev_.get("valid") or {}).get("scope"), "usable": ev_.get("usable"), "goal_type": ev_.get("goal_type"),
                                                  "evaluability": (ev_.get("evaluability") or {}).get("category"), "needs_clarification": ev_.get("needs_clarification"), "level": ev_.get("level"), "base_value": ev_.get("base_value"),
                                                  "comparison": ev_.get("comparison"), "reaction": ev_.get("reaction"), "topic": ev_.get("topic")} for ev_ in res["events"]],
                                      "classes": classes, "interpretation_status": log.status_of(uu["utterance_id"])["status"], "record": view, "probes": pr}
            rows.append(rec)
    return {"context": {"dialogue": DID, "base": base_id, "base_features": {f: base_cand["features"][f] for f in V7.FEATS}, "set_hash": rr["candidates"]["set_hash"],
                        "probes": {name: ({"cand_id": c["cand_id"], "ops_text": V7.P6.P3.ops_text(c["ops"]) if c["ops"] else "（変更なし）", "seats": c["features"]["seats"], "lawn_area": c["features"]["lawn_area"]} if c else None) for name, c in probes.items()},
                        "note": "記録は空の状態から、その発話だけを適用した。話者は G4。探針の候補は r2B の P002 からの候補集合から規則で選んだ"}, "rows": rows}


def nonnum_existing():
    PW5 = V7.PW.OUT / "v5" / "iprime3"
    gold = load(PW5 / "evaluator_only" / "gold.json")["cases"]
    sc = load(PW5 / "runs" / "pw-i3-20261215a" / "evaluator_only" / "score_by_call.json")
    out = {}
    for mid, d in EXISTING.items():
        rows = []
        for cid in d["v5"]:
            key = f"{cid}#1"
            r, g = sc[key], gold[cid]
            rows.append({"source": "v5 の対照例（開発担当が作成。実LLMの保存応答・主評価反復）", "id": key, "text": g["text"], "expected_types": [x["type"] for x in g["gold"]], "alt_allowed": bool(g.get("alts")),
                         "extracted_types": [x["type"] for x in r["evidence"]], "extracted": [{kk: x.get(kk) for kk in ("type", "item", "direction", "persistence") if x.get(kk) is not None} | ({"scope": x["scope"]["type"]} if x.get("scope") else {}) for x in r["evidence"]],
                         "evidence_match": r["evidence_score"].get("interpretation") if r["evidence_score"].get("exact") or r["evidence_score"].get("interpretation") else False, "state_ok": r["state_ok"],
                         "record_changed": r["outcome"].get("changed"), "classes": r["outcome"].get("classes"), "weights_B_now": r["outcome"].get("wB_now"), "error_stage": r["error_stage"]})
        for did, uid in d["r2"]:
            dl = V7.dialogue(did)
            u = next(x for x in dl["state"]["utterances"] if x["utterance_id"] == uid)
            rnd = dl["rounds"][u["round"]]
            ch = [c for c in rnd["record_changes"] if c["utterance_id"] == uid]
            head = dl["state"]["event_log"]["utterances"][uid]
            rows.append({"source": "R2 の公開発話（本人役は LLM。保存した I′ の応答と確定イベント）", "id": f"{did}:{uid}", "text": u["text"], "interpretation_status": (head.get("interpretation") or {}).get("status"),
                         "events": [{"kind": c["kind"], "class": c.get("class"), "item": (c.get("target") or {}).get("item"), "scope": ((c.get("target") or {}).get("scope") or {}).get("label") or ((c.get("target") or {}).get("scope") or {}).get("kind") or "site",
                                     "direction": c.get("direction"), "valid": (c.get("valid") or {}).get("scope"), "span": c.get("span")} for c in ch]})
        out[mid] = rows
    return out


def nonnum_silence():
    """R2 の保存記録: 希望に触れなかった巡の後の記録、重みの変化、十分性・取り下げの出所。"""
    tally = {"wish_item_rounds": 0, "mentioned": {"still_active": 0, "not_active": 0}, "not_mentioned": {"still_active": 0, "not_active": 0}, "examples_not_mentioned": []}
    suff = {"entries_active_or_superseded": 0, "explicit_sufficiency_events": 0}
    weights = {"person_rounds": 0, "weights_changed": 0, "changed_with_item_set_change": 0, "changed_without_item_set_change": 0, "changes": []}
    reactions = {"revise_or_request_rounds": 0, "weights_changed_in_those": 0}
    comparisons_recorded = 0
    for did in V7.DIDS:
        dl = V7.dialogue(did)
        rows = event_rows(did)
        by_utt = {}
        for row in rows:
            by_utt.setdefault(row["utterance_id"], []).append(row["event"])
        rounds = dl["rounds"]
        keys = sorted(rounds, key=lambda x: int(x[5:]))
        for q in PERSONS:
            suff["explicit_sufficiency_events"] += sum(1 for row in rows if row["person"] == q and row["event"].get("kind") == "sufficiency")
            suff["entries_active_or_superseded"] += len(rounds[keys[-1]]["records_after"][q]["sufficiency"])
            comparisons_recorded += len(rounds[keys[-1]]["records_after"][q]["comparisons"])
            prev = None
            for rk in keys:
                ra = rounds[rk]["records_after"][q]
                if prev is not None:
                    weights["person_rounds"] += 1
                    utt = next((u for u in rounds[rk]["utterances"] if u["person"] == q), None)
                    evs = by_utt.get(utt["utterance_id"], []) if utt else []
                    touched = set()
                    for ev in evs:
                        t = ev.get("target") or {}
                        for it in [t.get("item")] + list(t.get("items") or []):
                            if it:
                                touched.add(it)
                    before = {w.split("|")[0] for w in prev["active_wish_keys"]}
                    after = {w.split("|")[0] for w in ra["active_wish_keys"]}
                    for it in sorted(before):
                        tally["wish_item_rounds"] += 1
                        grp = "mentioned" if it in touched else "not_mentioned"
                        still = it in after
                        tally[grp]["still_active" if still else "not_active"] += 1
                        if grp == "not_mentioned" and len(tally["examples_not_mentioned"]) < 6 and utt:
                            tally["examples_not_mentioned"].append({"dialogue": did, "person": q, "round": rk, "item": it, "still_active": still, "utterance_id": utt["utterance_id"]})
                    if prev["weights_B"] != ra["weights_B"]:
                        weights["weights_changed"] += 1
                        same_items = set(prev["weights_B"]) == set(ra["weights_B"])
                        weights["changed_without_item_set_change" if same_items else "changed_with_item_set_change"] += 1
                        weights["changes"].append({"dialogue": did, "person": q, "round": rk, "before": prev["weights_B"], "after": ra["weights_B"]})
                    st = rounds[rk]["reactions_to_base"].get(q)
                    if st in ("request", "revise", "revise_request", "accept_with_request"):
                        reactions["revise_or_request_rounds"] += 1
                        if prev["weights_B"] != ra["weights_B"]:
                            reactions["weights_changed_in_those"] += 1
                prev = ra
    return {"unmentioned_wishes": tally, "sufficiency_source": suff, "weights": weights, "requests_and_weights": reactions, "comparisons_recorded_total": comparisons_recorded,
            "note": "「触れた」は、その巡の本人の発話から確定したイベントの対象にその項目があること。項目の単位（範囲は区別しない）。初発の巡は前の状態がないので数えない"}


def cmd_nonnum(a):
    t0 = time.time()
    out = {"version": "pw-v8-nonnumeric-v1", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0, "meanings": MEANINGS,
           "N1_existing_real_llm": nonnum_existing(), "N2_artificial_mock": nonnum_artificial(), "N3_saved_records": nonnum_silence(), "wall_sec": None}
    out["wall_sec"] = round(time.time() - t0, 1)
    jdump(RUN8 / "nonnumeric" / "nonnumeric.json", out)
    print(json.dumps({"N1": {k_: len(v) for k_, v in out["N1_existing_real_llm"].items()}, "N2_rows": len(out["N2_artificial_mock"]["rows"]), "N3": {k_: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items() if kk not in ("changes", "examples_not_mentioned")}) for k_, v in out["N3_saved_records"].items()}}, ensure_ascii=False))


# ==================================================================================== 終了時の照合
def cmd_manifest(a):
    import datetime
    import glob
    import subprocess
    start = load(OUT8 / "protocol" / "start_state_pw_v8.json")
    code_now = {k_: (file_sha(ROOT / k_) if (ROOT / k_).exists() else None) for k_ in start["code_sha256"]}
    inp_now = {k_: (file_sha(ROOT / k_) if (ROOT / k_).exists() else None) for k_ in start["input_sha256"]}
    led = ROOT / start["ledger"]["path"]
    new_code = sorted(str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "python-backend/analysis/spatial_step2_pw_v8*.py")) + glob.glob(str(ROOT / "python-backend/tests/test_spatial_step2_pw_w8.py")))
    outs = sorted(str(q.relative_to(ROOT)) for q in list(RUN8.rglob("*.json")) + list((OUT8 / "report" / "figures").glob("*.png")) + list((OUT8 / "protocol").glob("*")) if q.name != "manifest.json")
    docs = sorted(set(start["docs_at_start"]) | {str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "doc/thesis_draft/sc_*.md"))} | {"doc/research/spatial_consensus/step2_v2/pref_weights/v8/results_v8_2026-12-19.md"})
    st = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True, text=True).stdout.split("\n")
    out = {"version": "pw-v8-manifest-v1", "run_id": RUN_ID, "recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "prereg_sha256": prereg_sha(),
           "git_head": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(), "git_head_at_start": start["git_head"],
           "old_code_unchanged": {"n": len(code_now), "all_same": all(code_now[k_] == v for k_, v in start["code_sha256"].items()), "changed": sorted(k_ for k_, v in start["code_sha256"].items() if code_now[k_] != v)},
           "old_inputs_unchanged": {"n": len(inp_now), "all_same": all(inp_now[k_] == v for k_, v in start["input_sha256"].items()), "changed": sorted(k_ for k_, v in start["input_sha256"].items() if inp_now[k_] != v)},
           "ledger": {"rows_at_start": start["ledger"]["rows"], "rows_now": sum(1 for _ in open(led, "rb")), "sha256_unchanged": file_sha(led) == start["ledger"]["sha256"]}, "api_calls_this_version": 0, "cost_usd": 0.0,
           "new_code_sha256": {k_: file_sha(ROOT / k_) for k_ in new_code}, "outputs_sha256": {k_: file_sha(ROOT / k_) for k_ in outs},
           "docs_now": {k_: {"sha256": file_sha(ROOT / k_), "changed_since_start": (k_ not in start["docs_at_start"]) or file_sha(ROOT / k_) != start["docs_at_start"][k_]["sha256"]} for k_ in docs if (ROOT / k_).exists()},
           "git_status_porcelain": [x for x in st if x],
           "how_to_rerun": ["cd python-backend", "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v8.py suff      # 約 100 秒。候補集合 4 件を旧版の規則で作り直し、保存した集合ハッシュと照合する",
                            "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v8.py nonnum    # 数秒", "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v8_report.py  # 図",
                            "PLAZA_API_DISABLED=1 python -m unittest tests.test_spatial_step2_pw_w8", "PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v8.py manifest"],
           "note": "候補集合の本体と候補ごとの全行は作業用の場所（環境変数 PW_V8_SCRATCH）に置き、リポジトリには要約とハッシュだけを残す。v7 以前の保存先には書いていない"}
    jdump(RUN8 / "manifest.json", out)
    print(json.dumps({k_: out[k_] for k_ in ("old_code_unchanged", "old_inputs_unchanged", "ledger", "api_calls_this_version")}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("suff")
    sub.add_parser("nonnum")
    sub.add_parser("manifest")
    a = ap.parse_args()
    {"suff": cmd_suff, "nonnum": cmd_nonnum, "manifest": cmd_manifest}[a.cmd](a)


if __name__ == "__main__":
    main()
