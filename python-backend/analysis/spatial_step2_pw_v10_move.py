"""pw-dev-v10（担当 M）: 個別のベンチの移動・操作間の優先・移動する場合の条件付きの希望を、対話処理（pipeline10）に通した無送信の確認と開発診断（新規の研究 API は使わない。送信 0 回）。

  connect  … E6: r2B の T1（round2。P002→P003）と T2（round5。P005→P006）を、移動に関係する規則だけを入れた対話処理で動かし、v9 の D7 の保存値（別処理）と照合する。
              E8 の区分ごとの比較（現状維持／移動だけ／増設だけ／併用／その他）と、E11 の対象だけを動かす案の診断も、同じ実行の中で集計する
  idcheck  … E6 の ID の取り違えの確認（I1〜I8。人工対照を含む）
  idreact  … 事後追加: dedup="named_id" だけを入れた時の、反応の状態・終了判定・記録への影響（選択は計算しない）
  cond     … E7: 「移すなら」の条件付きの希望（round3〜5。on と off を、同じ候補集合・人物モデル・名指しの ID のまま採点の中で切り替える）
  condreq  … 事後追加: cond_wish の "on" と "on+req"（I′ が今回の依頼として構造化した「移すなら」の証拠も条件付きとして扱う。メインが条件書の保存後に足した値）の比較
  priority … E8: G4-k06（round6）の取得経路と観察機会、増設の側の範囲の機構確認（人工）
  summary  … 上の出力から要約と図の材料（figure_material.json）を作る
  all      … 上を順に実行する
条件は protocol/prereg_v10.json の E6・E7・E8・E11 と protocol/prereg_v10_move.json（計算の前に保存）。保存記録を使う分析は事後・探索的、人工の対照は機構の動作確認。
出力: doc/research/spatial_consensus/step2_v2/pref_weights/v10/runs/pw-v10-20261219a/move/。v9 以前の保存先には書かない。旧版のコードは変えない。評価側の値（私的条件・照合ラベル）は使っていない。
"""
import argparse
import copy
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw_v10 as V10  # noqa: E402  （run10・候補集合の出し方を再利用する）
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w7 import move7 as M7  # noqa: E402
from plaza_backend.consensus_w9 import meaning9 as M9  # noqa: E402
from plaza_backend.consensus_w9 import move9 as MV9  # noqa: E402
from plaza_backend.consensus_w10 import fulltext10 as FT  # noqa: E402
from plaza_backend.consensus_w10 import interpret10 as I10  # noqa: E402
from plaza_backend.consensus_w10 import move10 as MV10  # noqa: E402
from plaza_backend.consensus_w10 import pipeline10 as P10  # noqa: E402
from plaza_backend.consensus_w10 import select10 as S10  # noqa: E402
from plaza_backend.consensus_w10.rules10 import rules10  # noqa: E402

sys.argv = _ARGV
V9, V7, R = V10.V9, V10.V7, V10.R
RUN = V10.RUN10 / "move"
RUN9M = V10.RUN9 / "move"
PERSONS, MODES = V10.PERSONS, V10.MODES
jdump, load, sha_obj = V10.jdump, V10.load, V10.sha_obj
DID = "r2B"
TGT = "bench#3"                     # 診断の表示に使う対象（各実行で、記録から得た名指しの ID と一致することを確かめる）
POINTS = {"T1": 2, "T2": 5}
SOUTH = {"kind": "geographic", "label": "南"}
CENTER = {"kind": "geographic", "label": "中央"}
PASSAGE_W = (1.0, 1.5, 2.0)
PASSAGE_BAND = 4.0
ID = {"dedup": "named_id"}
MAP = {"K0": {}, "K1": {"move": "moved"}, "K2": {"move": "closer"}, "K3": {"move": "relation"}, "P": {"op_priority": "edits"}, "K1P": {"move": "moved", "op_priority": "edits"},
       "K3P": {"move": "relation", "op_priority": "edits"}, "K3Ps": {"move": "relation", "op_priority": "edits_strict"}, "K2c": {"move": "closer", "move_count": "per_check"},
       "K3c": {"move": "relation", "move_count": "per_check"}, "K3Pc": {"move": "relation", "op_priority": "edits", "move_count": "per_check"}}
LABEL = {"K0": "移動の依頼を数えない（実行時と同じ）", "K1": "対象を動かす（c2）", "K2": "動かし、縁に近づく（c2＋c3）", "K3": "動かし、移動先の関係を満たす（c2＋c4）", "P": "操作間の優先だけ（候補の編集から判定）",
         "K1P": "K1＋操作間の優先", "K3P": "K3＋操作間の優先", "K3Ps": "K3＋操作間の優先（厳しい読み）", "K2c": "K2 を確認項目ごとに数える", "K3c": "K3 を確認項目ごとに数える", "K3Pc": "K3P を確認項目ごとに数える"}
SETS = {"physical": {}, "named_id": ID}
V9SET = {"physical": "old", "named_id": "named_id"}
ops_text = lambda c: P10.P3.ops_text(c["ops"]) if c["ops"] else "（変更なし）"  # noqa: E731


def prereg():
    return {"prereg_v10": V10.prereg_sha("prereg_v10"), "prereg_v10_move": V10.prereg_sha("prereg_v10_move")}


def sel_settings():
    cfg = R.env()["settings"]
    return {"tie_rule": cfg.get("tie_rule", "tie-public-change-v1"), "restore_reading": cfg.get("restore_reading", "level")}


# ==================================================================================== 共通の照合項目（公開の配置だけから数える）
def _wish(rel, side="西"):
    return {"utterance_id": f"diag:{rel}", "ev_id": f"diag:{rel}", "person": None, "target_id": TGT, "resolution": {"unique": True}, "usable": True, "conditional": False,
            "destination": {"relation": rel, "side": side}, "unsupported": []}


def passage_of(scene, state_json):
    st = SW.State.from_json(state_json)
    out = {}
    for w in PASSAGE_W:
        r = M7.loop_clear(scene, st, w, PASSAGE_BAND)
        out[str(w)] = None if r is None else {"clear": bool(r["clear"]), "n_walk_cells": int(r["n_walk_cells_in_band"])}
    return out


def geo_diag(scene, ev, base_cand, cand, with_passage=True, base_passage=None):
    """候補 1 件を、同じ公開希望・幾何の基準で照合する（E7 の共通の照合項目、E11 の診断）。各項目は別々の判定で、まとめた合否は作らない。"""
    ce = MV9.move_checks(scene, ev, base_cand, cand, _wish("lawn_edge"))
    ct = MV9.move_checks(scene, ev, base_cand, cand, _wish("near_tree"))
    cl = {}
    for d in (3.5, 5.0):
        cb, cc = MV10.cluster_id_safe(scene, ev, base_cand, SOUTH, d), MV10.cluster_id_safe(scene, ev, cand, SOUTH, d)
        gk = MV10.group_kept(cb, cc, TGT)
        cl[str(d)] = {"base_max_seats": cb["max_seats"], "cand_max_seats": cc["max_seats"], "base_groups": cb["groups"], "cand_groups": cc["groups"], "kept": gk,
                      "ge_base": cc["max_seats"] >= cb["max_seats"], "ge_6": cc["max_seats"] >= M9.SETTINGS["cluster_min_seats"]}
    val = lambda c, item, sc=None: ev.value(c, item, sc)  # noqa: E731
    out = {"cand_id": cand["cand_id"], "ops_text": ops_text(cand), "class": MV10.edit_class(cand),
           "target": {"id": TGT, "moved": ce["c2_moved"], "from_xz": ce.get("from_xz"), "to_xz": ce.get("to_xz"), "to_slot": (M7.moved_to(cand, TGT) or {}).get("slot"), "move_distance_m": ce.get("move_distance_m"),
                      "available_after": ce.get("target_available_after")},
           "west_edge": {"c3_closer": ce.get("c3_closer"), "c4_relation": ce.get("c4_relation"), "edge_distance_ref_before_m": ce.get("edge_distance_ref_before_m"), "edge_distance_ref_after_m": ce.get("edge_distance_ref_after_m"),
                         "edge_distance_cand_after_m": ce.get("edge_distance_cand_after_m"), "relation_detail": ce.get("relation_detail"), "relation_by_theta": ce.get("relation_by_theta"),
                         "closer_by_lawn_change_only": ce.get("closer_by_lawn_change_only")},
           "west_tree": {"c4_relation": ct.get("c4_relation"), "relation_detail": ct.get("relation_detail")},
           "seats": {"site": {"base": base_cand["features"]["seats"], "cand": cand["features"]["seats"]}, "south": {"base": val(base_cand, "seats", SOUTH), "cand": val(cand, "seats", SOUTH)},
                     "rest_east": {"base": val(base_cand, "rest_seats", {"kind": "geographic", "label": "東"}), "cand": val(cand, "rest_seats", {"kind": "geographic", "label": "東"})},
                     "rest_west": {"base": val(base_cand, "rest_seats", {"kind": "geographic", "label": "西"}), "cand": val(cand, "rest_seats", {"kind": "geographic", "label": "西"})},
                     "rest_site": {"base": base_cand["features"]["rest_seats"], "cand": cand["features"]["rest_seats"]}, "bench_count": {"base": base_cand["features"]["bench_count"], "cand": cand["features"]["bench_count"]}},
           "south_cluster": cl,
           "area": {"event_site": {"base": base_cand["features"]["event_area"], "cand": cand["features"]["event_area"]}, "event_center": {"base": val(base_cand, "event_area", CENTER), "cand": val(cand, "event_area", CENTER)},
                    "lawn": {"base": base_cand["features"]["lawn_area"], "cand": cand["features"]["lawn_area"]}}}
    if with_passage:
        pb = base_passage if base_passage is not None else passage_of(scene, base_cand["state"])
        pc = passage_of(scene, cand["state"])
        out["passage"] = {"base": pb, "cand": pc, "can_loop_base": {w: (v or {}).get("clear") for w, v in pb.items()}, "can_loop_cand": {w: (v or {}).get("clear") for w, v in pc.items()},
                          "walk_cells_delta": {w: (None if pb[w] is None or pc[w] is None else pc[w]["n_walk_cells"] - pb[w]["n_walk_cells"]) for w in pb},
                          "judgement": "未評価（通り道・周回の希望は未対応。一周できる時だけ『周回できる』と書く。基準案で一周できない場合、非悪化を達成としない）"}
    return out


def compact_geo(g):
    """区分の代表候補に付ける、照合項目の短い写し（群の一覧と、基準案の通り道の値を省く）。"""
    if g is None:
        return None
    d = dict(g)
    d["south_cluster"] = {k: {kk: v[kk] for kk in ("base_max_seats", "cand_max_seats", "kept", "ge_base", "ge_6")} for k, v in g["south_cluster"].items()}
    if g.get("passage"):
        d["passage"] = {kk: g["passage"][kk] for kk in ("can_loop_base", "can_loop_cand", "walk_cells_delta")}
    return d


def person_view(row):
    return {p: {"U": v["U"], "w": v["w"], "items": {k: {"s": v["s"][k], "values": [{kk: d.get(kk) for kk in ("scope_key", "value", "s", "suff_base") if d.get(kk) is not None} for d in v["detail"][k]]} for k in v["s"]}}
            for p, v in row["per_person"].items()}


def conds_brief(row):
    out = []
    for c in row["conditions"]:
        d = {kk: c.get(kk) for kk in ("source", "record_kind", "person", "utterance_id", "item", "scope_key", "met", "applies", "skipped", "value", "tier", "add_scope") if c.get(kk) is not None}
        if c.get("parts"):
            d["parts"] = c["parts"]
        if c.get("source") == "cond10" and c.get("detail"):
            d["detail"] = {kk: c["detail"].get(kk) for kk in ("value", "base_value", "met_keep_base", "met_threshold", "threshold", "same_benches_still_one_group", "target_in_base_group", "others_still_one_group",
                                                               "largest_group_ids", "base_group_ids", "relation", "side", "to_xz", "relation_detail", "used") if c["detail"].get(kk) is not None}
        out.append(d)
    return out


def row_view(x, cand, top=None, full=True):
    d = {"cand_id": x["cand_id"], "rank": x["rank"], "class": MV10.edit_class(cand), "target_moved": M7.moved_to(cand, TGT) is not None, "ops_text": ops_text(cand), "n_edits": x["n_edits"],
         "physical_key": cand["physical_key"], "identity_key_for_target": MV10.identity_key(cand["state"], [TGT]), "features": {f: cand["features"][f] for f in V7.FEATS},
         "geom": x["geom"], "unmet_used": x["unmet_total"], "unmet_each": x["unmet_each"], "unmet_dedup": x["unmet_dedup"], "op_unmet": x["op_unmet"], "F": x["F"], "M": x["M"], "total": x["total"],
         "U": {p: v["U"] for p, v in x["per_person"].items()}}
    if top is not None:
        d["why"] = S10.why_below(x, top)
    if full:
        d["persons"] = person_view(x)
        d["conditions"] = conds_brief(x)
    return d


CLASS_KEYS = ("現状維持", "移動だけ（対象を動かす）", "移動だけ（対象は動かさない）", "増設だけ", "併用（対象を動かす）", "併用（対象は動かさない）", "その他")


def class_key(cand):
    cl = MV10.edit_class(cand)
    tm = M7.moved_to(cand, TGT) is not None
    if cl == "移動だけ":
        return "移動だけ（対象を動かす）" if tm else "移動だけ（対象は動かさない）"
    if cl == "移動と増設の併用":
        return "併用（対象を動かす）" if tm else "併用（対象は動かさない）"
    return cl


def v9_sha(rows, next_id, named):
    """v9 の D7 と同じ形の、全候補の（候補 ID・順位・未達数・総費用）のハッシュ。v9 の名指し集合の候補 ID は接頭辞が <次案>n_ なので、その形に直して比べる。"""
    pre_old, pre_new = f"{next_id}_", f"{next_id}n_" if named else f"{next_id}_"
    return sha_obj([{"c": x["cand_id"].replace(pre_old, pre_new, 1), "r": x["rank"], "u": x["unmet_total"], "t": x["total"]} for x in rows])


def implication(rows):
    """操作間の優先の未達が、同じ発話の移動の確認項目の未達に含まれるかを候補ごとに数える。"""
    n_prio_unmet = n_prio_unmet_move_met = n_move_unmet = n_units = 0
    for x in rows:
        prio_unmet, move_parts = False, []
        for c in x["conditions"]:
            if c.get("source") != "move10":
                continue
            if c.get("record_kind") == "move_request_unit":
                n_units += 1
                for pt in c.get("parts") or []:
                    if pt["check"].startswith("op_priority"):
                        prio_unmet = prio_unmet or (pt["met"] is False)
                    else:
                        move_parts.append(pt["met"])
            elif str(c.get("record_kind", "")).startswith("op_priority"):
                prio_unmet = prio_unmet or (c.get("met") is False)
            else:
                move_parts.append(c.get("met"))
        mv_unmet = any(m is False for m in move_parts)
        n_prio_unmet += prio_unmet
        n_move_unmet += mv_unmet
        n_prio_unmet_move_met += (prio_unmet and bool(move_parts) and not mv_unmet)
    return {"n_candidates": len(rows), "n_priority_unmet": n_prio_unmet, "n_move_checks_unmet": n_move_unmet, "n_priority_unmet_while_move_checks_all_met": n_prio_unmet_move_met,
            "priority_unmet_implies_move_unmet": n_prio_unmet_move_met == 0}


def make_hook(extra=None, detail_modes=None, geo=True):
    """row_hook: 採点・選択は変えず、診断用の集計だけを返す。extra(mode, r, cands, base_cand, ev, ctx, by) があれば、その戻り値を足す。"""
    def hook(mode, r, cands, base_cand, ev, ctx):
        by = {c["cand_id"]: c for c in cands}
        rows = r["rows"]
        top = rows[0]
        named = list(ctx.get("named_ids") or [])
        method_mode = detail_modes is None or mode in detail_modes
        zero = sum(1 for x in rows if x["unmet_total"] == 0)
        dist = {}
        for x in rows:
            dist[x["unmet_total"]] = dist.get(x["unmet_total"], 0) + 1
        d = {"named_ids": named, "rows_sha256_v9style": v9_sha(rows, ctx["next_id"], bool(named)), "n_unmet_zero": zero, "unmet_distribution": {str(k): v for k, v in sorted(dist.items())},
             "n_candidates": len(rows), "n_physical_layouts": len({c["physical_key"] for c in cands}), "chosen_identity_key_for_target": MV10.identity_key(by[top["cand_id"]]["state"], [TGT]),
             "implication": implication(rows)}
        if method_mode:
            counts, reps = {k: 0 for k in CLASS_KEYS}, {}
            for x in rows:
                ck = class_key(by[x["cand_id"]])
                counts[ck] += 1
                if ck not in reps:
                    reps[ck] = x
            sc = ctx["scene"]
            bp = passage_of(sc, base_cand["state"]) if geo else None
            g = (lambda cid: geo_diag(sc, ev, base_cand, by[cid], True, bp)) if geo else (lambda cid: None)
            d["class_counts"] = counts
            d["class_reps"] = {k: (None if k not in reps else dict(row_view(reps[k], by[reps[k]["cand_id"]], top), geo=compact_geo(g(reps[k]["cand_id"])))) for k in CLASS_KEYS}
            d["chosen"] = dict(row_view(top, by[top["cand_id"]], top), geo=g(top["cand_id"]), state=by[top["cand_id"]]["state"], ops=by[top["cand_id"]]["ops"])
            bs = r["by_id"][base_cand["cand_id"]]
            d["base"] = dict(row_view(bs, base_cand, top), state=base_cand["state"])
            pres = [x for x in rows if by[x["cand_id"]]["physical_key"] == ctx.get("given_key")]
            if named and ctx.get("given_identity_key") is not None:
                pres = [x for x in pres if by[x["cand_id"]].get("identity_key") == ctx["given_identity_key"]]
            d["presented"] = None if not pres else dict(row_view(pres[0], by[pres[0]["cand_id"]], top), geo=g(pres[0]["cand_id"]), state=by[pres[0]["cand_id"]]["state"])
            tonly = [x for x in rows if x["n_edits"] == 1 and M7.moved_to(by[x["cand_id"]], TGT) is not None]
            d["target_only_moves"] = {"n": len(tonly), "top5": [row_view(x, by[x["cand_id"]], top, full=False) for x in tonly[:5]]}
            kt2 = next((x for x in tonly if (M7.moved_to(by[x["cand_id"]], TGT) or {}).get("slot") == "K_T2"), None)
            d["target_only_K_T2"] = None if kt2 is None else dict(row_view(kt2, by[kt2["cand_id"]], top), geo=g(kt2["cand_id"]), state=by[kt2["cand_id"]]["state"], ops=by[kt2["cand_id"]]["ops"])
        if extra is not None:
            e = extra(mode, r, cands, base_cand, ev, ctx, by)
            if e is not None:
                d["extra"] = e
        return d
    return hook


def sel_view(rr, mode="B"):
    s = rr["selection"][mode]
    return {"chosen": s["chosen"], "ops_text": s["ops_text"] or "（変更なし）", "edit_class": s["edit_class"], "chosen_physical_key": s["chosen_physical_key"], "chosen_identity_key": s.get("chosen_identity_key"),
            "unmet": s["unmet_chosen"], "total": s["total_chosen"], "F": s["F_chosen"], "M": s["M_chosen"], "U": s["U_chosen"], "n_ties": s["n_ties"], "decided_by": s["decided_by"],
            "same_as_presented": s["same_as_presented"], "same_identity_as_presented": s["same_identity_as_presented"], "n_candidates_with_presented_physical_layout": s["n_candidates_with_presented_physical_layout"],
            "features": s["features"]}


def round_of(rec, k):
    return next(rr for rr in rec["rounds"] if rr["round"] == f"round{k}")


# ==================================================================================== E6: 接続の回帰（v9 の D7 と照合）と、E8・E11 の集計
def _connect_task(args):
    tp, setname, cid = args
    t0 = time.time()
    k = POINTS[tp]
    rules = dict(MAP[cid], **SETS[setname])
    rec = V10.run10(DID, rules, upto=k + 1, event_source="reinterpret", select_rounds={k}, row_hook=make_hook(detail_modes=("B",)))
    rr = round_of(rec, k)
    sel = rr["selection"]
    out = {"timepoint": tp, "round": rr["round"], "base": rr["base"], "next": rr["next"], "set": setname, "condition": cid, "label": LABEL[cid], "rules": rec["rules"]["changed_from_v6"], "rules_full": rec["rules"]["rules"],
           "event_source": rec["event_source"], "named_ids": rr["named_ids"], "n_candidates": rr["candidates"]["n"], "set_hash": rr["candidates"]["set_hash"],
           "candidates_meta": {kk: rr["candidates"]["meta"].get(kk) for kk in ("dedup", "named_ids", "n_physical_layouts", "n_kept_only_by_named_id", "cache_key", "set_hash", "source") if rr["candidates"]["meta"].get(kk) is not None},
           "move": rr["move"], "modes_agree": rr["modes_agree"], "by_mode": {m: dict(sel_view(rr, m), rows_sha256_v9style=sel[m]["diagnostic"]["rows_sha256_v9style"], n_unmet_zero=sel[m]["diagnostic"]["n_unmet_zero"],
                                                                               implication=sel[m]["diagnostic"]["implication"], chosen_identity_key_for_target=sel[m]["diagnostic"]["chosen_identity_key_for_target"]) for m in MODES},
           "diagnostic_B": sel["B"]["diagnostic"], "weights_B": sel["B"]["weights"], "suff_B": sel["B"]["suff"], "technical_failures_kept": rec["event_log_summary"]["technical_failures_kept"],
           "interpretation_moves": [{"utterance_id": x["utterance_id"], "moves": x.get("moves"), "added": x.get("added")} for x in rec["interpretation"] if x.get("round") == rr["round"] and x.get("how") == "reinterpreted_from_saved_output"],
           "sec": round(time.time() - t0, 1)}
    return out


def _collate_v9(res):
    """v9 の保存値（方式 B）との照合。"""
    ref = {tp: load(RUN9M / f"move_{tp}.json") for tp in POINTS}
    rows = []
    for r in res:
        v9 = ref[r["timepoint"]]["conditions"][V9SET[r["set"]]][r["condition"]]
        b = r["by_mode"]["B"]
        ch9 = v9["chosen"]
        eq = {"physical_key": b["chosen_physical_key"] == ch9["physical_key"], "ops_text": b["ops_text"] == ch9["ops_text"], "unmet": b["unmet"]["used"] == ch9["unmet9"], "total": b["total"] == ch9["total"],
              "n_ties": b["n_ties"] == v9["n_ties"], "n_unmet_zero": b["n_unmet_zero"] == v9["n_unmet9_zero"], "rows_sha256": b["rows_sha256_v9style"] == v9["rows_sha256"]}
        rows.append({"timepoint": r["timepoint"], "set": r["set"], "condition": r["condition"], "equal": eq, "all_equal": all(eq.values()),
                     "v10": {"chosen": b["chosen"], "ops_text": b["ops_text"], "class": b["edit_class"]["class"], "unmet": b["unmet"]["used"], "total": b["total"], "n_ties": b["n_ties"], "n_unmet_zero": b["n_unmet_zero"]},
                     "v9": {"chosen": ch9["cand_id"], "ops_text": ch9["ops_text"], "class": ch9["class"], "unmet": ch9["unmet9"], "total": ch9["total"], "n_ties": v9["n_ties"], "n_unmet_zero": v9["n_unmet9_zero"]},
                     "A_B_E_same_choice": r["modes_agree"], "A_B_E_same_rows": len({r["by_mode"][m]["rows_sha256_v9style"] for m in MODES}) == 1})
    sets = {}
    for r in res:
        key = (r["timepoint"], r["set"])
        v9s = ref[r["timepoint"]]["candidate_sets"][V9SET[r["set"]]]
        sets.setdefault(f"{key[0]}:{key[1]}", {"n": r["n_candidates"], "set_hash": r["set_hash"], "v9_n": v9s["n"], "v9_set_hash": v9s["set_hash"], "n_equal": r["n_candidates"] == v9s["n"],
                                               "n_physical_layouts": r["diagnostic_B"]["n_physical_layouts"], "v9_n_physical_layouts": v9s.get("n_physical_layouts", v9s["n"]), "named_ids": r["named_ids"] if r["set"] == "named_id" else []})
    return rows, sets


def cmd_connect(a):
    from multiprocessing import Pool
    t0 = time.time()
    tasks = [(tp, s, c) for tp in POINTS for s in SETS for c in MAP]
    tasks.sort(key=lambda t: (t[1] != "named_id", t[0] != "T2"))
    with Pool(a.procs) as pool:
        res = pool.map(_connect_task, tasks, chunksize=1)
    res.sort(key=lambda r: (r["timepoint"], r["set"], list(MAP).index(r["condition"])))
    rows, sets = _collate_v9(res)
    by = {(r["timepoint"], r["set"], r["condition"]): r for r in res}
    for tp in POINTS:
        jdump(RUN / f"move_{tp}.json", {"version": "pw-v10-move-connect-v1", "prereg_sha256": prereg(), "run_id": V10.RUN_ID, "api_calls": 0, "timepoint": tp, "dialogue": DID, "kind": "posthoc（保存記録の上の 1 巡の比較。対話処理の経路）",
                                        "conditions": {s: {c: by[(tp, s, c)] for c in MAP} for s in SETS}})
    # K3 対 K3P、K0 対 P、数え方（方式ごと）
    pairs = {}
    for tp in POINTS:
        for s in SETS:
            for x, y, what in (("K0", "P", "移動先の評価がない場合の操作優先（K0 対 P）"), ("K3", "K3P", "移動先まで評価した場合の操作優先の追加（K3 対 K3P）"), ("K3", "K3Ps", "厳しい読み（K3 対 K3Ps）"),
                               ("K3c", "K3Pc", "確認項目ごとに数える時の操作優先の追加（K3c 対 K3Pc）"), ("K2", "K2c", "数え方（K2 対 K2c）"), ("K3", "K3c", "数え方（K3 対 K3c）"), ("K3P", "K3Pc", "数え方（K3P 対 K3Pc）")):
                rx, ry = by[(tp, s, x)], by[(tp, s, y)]
                pairs[f"{tp}:{s}:{x}_vs_{y}"] = {"what": what, "by_mode": {m: {"same_choice": rx["by_mode"][m]["chosen"] == ry["by_mode"][m]["chosen"], "same_all_rows": rx["by_mode"][m]["rows_sha256_v9style"] == ry["by_mode"][m]["rows_sha256_v9style"],
                                                                              "chosen": [rx["by_mode"][m]["ops_text"], ry["by_mode"][m]["ops_text"]], "unmet": [rx["by_mode"][m]["unmet"]["used"], ry["by_mode"][m]["unmet"]["used"]],
                                                                              "total": [rx["by_mode"][m]["total"], ry["by_mode"][m]["total"]], "n_unmet_zero": [rx["by_mode"][m]["n_unmet_zero"], ry["by_mode"][m]["n_unmet_zero"]]} for m in MODES},
                                                 "implication_in_second": ry["by_mode"]["B"]["implication"]}
    out = {"version": "pw-v10-move-connect-v1", "prereg_sha256": prereg(), "run_id": V10.RUN_ID, "api_calls": 0, "kind": "reproduction（v9 の D7 の保存値を対話処理の経路で再現）",
           "how": "run10（pipeline10.run_support10）。event_source=reinterpret、対象の巡だけ選択。移動に関係する規則だけを入れた", "excluded": "K1Pb（両方の目標がある時だけ働く優先）は v10 の規則にない",
           "n_comparisons": len(rows), "n_all_equal": sum(1 for r in rows if r["all_equal"]), "not_equal": [r for r in rows if not r["all_equal"]], "rows": rows, "candidate_sets": sets,
           "A_B_E": {"n": len(rows), "n_same_choice": sum(1 for r in rows if r["A_B_E_same_choice"]), "n_same_all_rows": sum(1 for r in rows if r["A_B_E_same_rows"]),
                     "note": "v9 の D7 は方式 B だけ。A・E は保存値がないので、B との一致だけを記録した"},
           "pairs": pairs, "wall_sec": round(time.time() - t0, 1)}
    jdump(RUN / "move_connection.json", out)
    print(json.dumps({"n": out["n_comparisons"], "equal": out["n_all_equal"], "not_equal": [(r["timepoint"], r["set"], r["condition"], [k for k, v in r["equal"].items() if not v]) for r in out["not_equal"]],
                      "sets": sets, "ABE": out["A_B_E"], "sec": out["wall_sec"]}, ensure_ascii=False)[:3000])


# ==================================================================================== E7: 条件付きの移動希望
COND_ON = {"ID+CW": dict(ID, cond_wish="on"), "MV+CW": dict(ID, move="relation", cond_wish="on"), "MV+PR+CW": dict(ID, move="relation", op_priority="edits", cond_wish="on")}
COND_OFF = {"ID": dict(ID), "MV": dict(ID, move="relation"), "MV+PR": dict(ID, move="relation", op_priority="edits")}
COND_PAIR = {"ID+CW": "ID", "MV+CW": "MV", "MV+PR+CW": "MV+PR"}
COND_ROUNDS = (3, 4, 5)


def _rescore(ev, cands, base_cand, ctx, rules, extra_fn=None, og=None):
    """同じ候補集合・人物モデル・名指しの ID のまま、規則（と追加の達成条件）だけを替えて採点し直す。記録は変えない。"""
    rl = rules10(**rules)
    fn = extra_fn
    if fn is None and (rl["move"] != "off" or rl["op_priority"] != "off" or rl["cond_wish"] != "off"):
        fn, _ = MV10.conditions10(ctx["scene"], ev, base_cand, ctx["store"], ctx["base_id"], rl, {}, None)
    return S10.score10(ev, cands, ctx["pms"], ctx["op_goals"] if og is None else og, base_cand, sel_settings(), levels=ctx["levels"], rules=rl, base_id=ctx["base_id"], extra_conditions=fn, named_ids=ctx["named_ids"])


def _cmp_rows(r_off, r_on, by):
    """off と on の全候補の比較。"""
    off, on = r_off["by_id"], r_on["by_id"]
    n_unmet_diff = n_rank_diff = n_u_diff = n_total_diff = n_nonmoving_unmet_diff = 0
    d_unmet = {}
    for cid, x in on.items():
        y = off[cid]
        du = x["unmet_total"] - y["unmet_total"]
        d_unmet[du] = d_unmet.get(du, 0) + 1
        n_unmet_diff += du != 0
        n_rank_diff += x["rank"] != y["rank"]
        n_u_diff += any(abs(x["per_person"][p]["U"] - y["per_person"][p]["U"]) > 1e-12 for p in x["per_person"])
        n_total_diff += x["total"] != y["total"]
        if M7.moved_to(by[cid], TGT) is None and du != 0:
            n_nonmoving_unmet_diff += 1
    return {"n_candidates": len(on), "same_choice": r_off["chosen"] == r_on["chosen"], "n_unmet_changed": n_unmet_diff, "unmet_delta_distribution": {str(k): v for k, v in sorted(d_unmet.items())},
            "n_rank_changed": n_rank_diff, "n_utility_changed": n_u_diff, "n_total_cost_changed": n_total_diff, "n_non_moving_candidates_with_unmet_changed": n_nonmoving_unmet_diff}


def _cond_stats(r_on, by):
    """条件付きの希望の達成条件の、全候補での内訳（適用対象外・達成・未達・保留）。keep_base と threshold の両方の読み。"""
    st = {}
    n_moving = sum(1 for c in by.values() if M7.moved_to(c, TGT) is not None)
    for x in r_on["rows"]:
        for c in x["conditions"]:
            if c.get("source") != "cond10":
                continue
            key = f"{c['record_kind']}|{c.get('person')}|{c.get('utterance_id')}"
            s = st.setdefault(key, {"record_kind": c["record_kind"], "person": c.get("person"), "utterance_id": c.get("utterance_id"), "n_not_applicable": 0, "n_applicable": 0, "n_met": 0, "n_unmet": 0, "n_skipped": 0,
                                    "skipped_reasons": {}, "keep_base": {"met": 0, "unmet": 0}, "threshold": {"met": 0, "unmet": 0}, "same_benches_still_one_group": {"true": 0, "false": 0},
                                    "others_still_one_group": {"true": 0, "false": 0, "none": 0}, "values": {}})
            if c.get("applies") is False:
                s["n_not_applicable"] += 1
                continue
            s["n_applicable"] += 1
            if c.get("skipped"):
                s["n_skipped"] += 1
                s["skipped_reasons"][c["skipped"]] = s["skipped_reasons"].get(c["skipped"], 0) + 1
                continue
            s["n_met" if c.get("met") else "n_unmet"] += 1
            d = c.get("detail") or {}
            if "met_keep_base" in d:
                s["keep_base"]["met" if d["met_keep_base"] else "unmet"] += 1
                s["threshold"]["met" if d["met_threshold"] else "unmet"] += 1
                s["same_benches_still_one_group"]["true" if d.get("same_benches_still_one_group") else "false"] += 1
                o = d.get("others_still_one_group")
                s["others_still_one_group"]["none" if o is None else "true" if o else "false"] += 1
                s["values"][str(d.get("value"))] = s["values"].get(str(d.get("value")), 0) + 1
                s["base_value"], s["target_in_base_group"], s["base_group_ids"] = d.get("base_value"), d.get("target_in_base_group"), d.get("base_group_ids")
    return {"n_candidates": len(by), "n_candidates_moving_target": n_moving, "conditions": list(st.values())}


def _cond_of_row(x):
    return [c for c in conds_brief(x) if c.get("source") == "cond10"]


def _k04_goal(og):
    return [g for g in og if g.get("person") == "G3" and g.get("utterance_id") == "G3-k04" and (g.get("target") or {}).get("item") == "seats" and g.get("direction") == "maintain"]


def _cond_extra(name):
    def extra(mode, r, cands, base_cand, ev, ctx, by):
        k = int(ctx["round"][5:])
        rules_on = COND_ON[name]
        rules_off = dict(rules_on, cond_wish="off")
        rules_th = dict(rules_on, cond_gather="threshold")
        r_off = _rescore(ev, cands, base_cand, ctx, rules_off)
        r_th = _rescore(ev, cands, base_cand, ctx, rules_th)
        top_on, top_off, top_th = r["rows"][0], r_off["rows"][0], r_th["rows"][0]
        on_by = r["by_id"]
        off_choice_in_on = on_by[top_off["cand_id"]]
        cs = _cond_of_row(off_choice_in_on)
        if not cs:
            status = "条件付きの希望の記録がない"
        elif all(c.get("applies") is False for c in cs):
            status = "適用対象外（対象を移動しない案）"
        elif any(c.get("met") is False for c in cs):
            status = "使わない時の選択案は、条件付きの希望を満たしていなかった"
        elif any(c.get("met") is True for c in cs):
            status = "使わなくても満たされていた" + ("（一部は未評価）" if any(c.get("skipped") for c in cs) else "")
        else:
            status = "未評価（保留・未対応だけ）"
        d = {"round": ctx["round"], "base": ctx["base_id"], "named_ids": list(ctx["named_ids"]), "rows_sha256_off": v9_sha(r_off["rows"], ctx["next_id"], bool(ctx["named_ids"])),
             "chosen": {"off": top_off["cand_id"], "on_keep_base": top_on["cand_id"], "on_threshold": top_th["cand_id"]},
             "chosen_keys": {lab: {"cand_id": x["cand_id"], "ops_text": ops_text(by[x["cand_id"]]), "class": MV10.edit_class(by[x["cand_id"]]), "physical_key": by[x["cand_id"]]["physical_key"],
                                   "identity_key_for_target": MV10.identity_key(by[x["cand_id"]]["state"], [TGT])} for lab, x in (("off", top_off), ("on_keep_base", top_on), ("on_threshold", top_th))},
             "off_vs_on_keep_base": _cmp_rows(r_off, r, by), "off_vs_on_threshold": _cmp_rows(r_off, r_th, by),
             "keep_base_vs_threshold": _cmp_rows(r, r_th, by), "off_choice_status_under_cond": status, "off_choice_cond_detail": cs}
        if mode == "B":
            sc = ctx["scene"]
            bp = passage_of(sc, base_cand["state"])
            d["cond_stats"] = _cond_stats(r, by)
            d["cond_stats_threshold_run"] = _cond_stats(r_th, by)
            d["collation"] = {lab: dict(row_view(rows_[x["cand_id"]], by[x["cand_id"]], top_), geo=geo_diag(sc, ev, base_cand, by[x["cand_id"]], True, bp), state=by[x["cand_id"]]["state"], ops=by[x["cand_id"]]["ops"])
                              for lab, x, rows_, top_ in (("off", top_off, r_off["by_id"], top_off), ("on_keep_base", top_on, on_by, top_on), ("on_threshold", top_th, r_th["by_id"], top_th))}
            d["off_choice_row_under_on"] = row_view(off_choice_in_on, by[top_off["cand_id"]], top_on)
            d["store_cond_conditions"] = [{kk: c.get(kk) for kk in ("person", "item", "scope_key", "direction", "measure", "utterance_ids", "base_proposal_id", "status", "valid")} | {"applies_when": (c.get("applies_when") or {}).get("type"),
                                           "object_id": (c.get("applies_when") or {}).get("object_id")} for c in ctx["store"].cond_conditions_active()]
            d["cond_vs_unconditional_G3"] = ctx["store"].cond_vs_unconditional("G3")
            d["op_goals_active"] = [{"person": g.get("person"), "utterance_id": g.get("utterance_id"), "item": (g.get("target") or {}).get("item"), "scope": ((g.get("target") or {}).get("scope") or {}).get("label"),
                                     "goal_type": g.get("goal_type", "direction"), "direction": g.get("direction"), "usable": g.get("usable"), "span": g.get("span")} for g in ctx["op_goals"]]
            if k == 4:
                d["k04_contrast"] = _k04_contrast(ev, cands, base_cand, ctx, by, rules_off)
        return d
    return extra


def _k04_contrast(ev, cands, base_cand, ctx, by, rules_off):
    """人工（開発担当の読み替え）: G3-k04 の「南側に人が集まって座れる場所を残しつつ」は、I′ が今回の依頼として構造化したため、無条件の今回の操作目標（南の座席を保つ）になっている。
    (a) 実行時どおり、(b) 数えない、(c) 対象を移動する候補にだけ適用（席数で判定）、(c2) 同（最大のまとまりの席数で判定）を、同じ候補集合・人物モデルで採点し直す。記録は変えない。"""
    og = ctx["op_goals"]
    tg = _k04_goal(og)
    if not tg:
        return {"found": False, "note": "G3-k04 の該当の操作目標が、その巡の操作目標にない"}
    rest = [g for g in og if g not in tg]
    rl = rules10(**rules_off)
    base_fn = None
    if rl["move"] != "off" or rl["op_priority"] != "off":
        base_fn, _ = MV10.conditions10(ctx["scene"], ev, base_cand, ctx["store"], ctx["base_id"], rl, {}, None)
    vb = ev.value(base_cand, "seats", SOUTH)
    cb = MV10.cluster_id_safe(ctx["scene"], ev, base_cand, SOUTH, M9.SETTINGS["cluster_dist_m"])["max_seats"]

    def mk(measure):
        def fn(row, cand):
            out = list(base_fn(row, cand)) if base_fn else []
            if M7.moved_to(cand, TGT) is None:
                out.append({"source": "cond10", "record_kind": f"k04_conditional_{measure}", "person": "G3", "utterance_id": "G3-k04", "valid": "conditional", "item": "seats", "scope_key": "geo:南", "key": None, "key9": None,
                            "met": None, "applies": False, "skipped": None, "value": None})
                return out
            v = ev.value(cand, "seats", SOUTH) if measure == "count" else MV10.cluster_id_safe(ctx["scene"], ev, cand, SOUTH, M9.SETTINGS["cluster_dist_m"])["max_seats"]
            ref = vb if measure == "count" else cb
            out.append({"source": "cond10", "record_kind": f"k04_conditional_{measure}", "person": "G3", "utterance_id": "G3-k04", "valid": "conditional", "item": "seats", "scope_key": "geo:南", "key": None, "key9": None,
                        "met": bool(v >= ref - 1e-9), "applies": True, "skipped": None, "value": v})
            return out
        return fn
    runs = {"a_unconditional_as_run": _rescore(ev, cands, base_cand, ctx, rules_off, base_fn, og), "b_not_counted": _rescore(ev, cands, base_cand, ctx, rules_off, base_fn, rest),
            "c_conditional_count": _rescore(ev, cands, base_cand, ctx, rules_off, mk("count"), rest), "c2_conditional_gathering": _rescore(ev, cands, base_cand, ctx, rules_off, mk("gathering"), rest)}
    out = {"found": True, "kind": "artificial（開発担当の読み替え。規則ではない）", "goal": {"person": "G3", "utterance_id": "G3-k04", "span": tg[0].get("span"), "item": "seats", "scope": "南", "direction": "maintain", "valid": "this_turn",
                                                                                  "base_value_south_seats": vb, "base_value_south_cluster": cb},
           "runs": {}}
    a = runs["a_unconditional_as_run"]
    for name, r in runs.items():
        top = r["rows"][0]
        n_unmet_by_goal = None
        if name == "a_unconditional_as_run":
            n_unmet_by_goal = sum(1 for x in r["rows"] if any(c.get("utterance_id") == "G3-k04" and c.get("source") == "op_goal" and c.get("item") == "seats" and c.get("met") is False for c in x["conditions"]))
        out["runs"][name] = {"chosen": row_view(top, by[top["cand_id"]], top, full=False), "same_choice_as_a": top["cand_id"] == a["chosen"], "n_ties": r["n_ties"], "decided_by": S10.decided_by10(r),
                             "n_unmet_zero": sum(1 for x in r["rows"] if x["unmet_total"] == 0), "n_candidates_unmet_by_this_goal": n_unmet_by_goal, "vs_a": _cmp_rows(a, r, by),
                             "south_seats_chosen": ev.value(by[top["cand_id"]], "seats", SOUTH), "south_cluster_chosen": MV10.cluster_id_safe(ctx["scene"], ev, by[top["cand_id"]], SOUTH, M9.SETTINGS["cluster_dist_m"])["max_seats"]}
    return out


def _cond_task(args):
    kind, name = args
    t0 = time.time()
    if kind == "on":
        rec = V10.run10(DID, COND_ON[name], upto=max(COND_ROUNDS) + 1, event_source="reinterpret", select_rounds=set(COND_ROUNDS), row_hook=make_hook(extra=_cond_extra(name), detail_modes=(), geo=False))
    else:
        rec = V10.run10(DID, COND_OFF[name], upto=max(COND_ROUNDS) + 1, event_source="reinterpret", select_rounds=set(COND_ROUNDS), row_hook=make_hook(detail_modes=(), geo=False))
    out = {"kind": kind, "name": name, "rules": rec["rules"]["changed_from_v6"], "rounds": {}, "records_after_round5": rec["rounds"][5]["records_after"] if len(rec["rounds"]) > 5 else None,
           "cond_vs_unconditional": rec["cond_vs_unconditional"], "interpretation": [{kk: x.get(kk) for kk in ("utterance_id", "round", "how", "n_events", "moves", "added")} for x in rec["interpretation"] if x.get("round") in ("round3", "round4", "round5")]}
    for k in COND_ROUNDS:
        rr = round_of(rec, k)
        if not rr.get("selection"):
            out["rounds"][f"round{k}"] = {"base": rr["base"], "selection": None, "named_ids": rr.get("named_ids")}
            continue
        sel = rr["selection"]
        out["rounds"][f"round{k}"] = {"base": rr["base"], "next": rr["next"], "named_ids": rr["named_ids"], "n_candidates": rr["candidates"]["n"], "set_hash": rr["candidates"]["set_hash"], "move": rr["move"], "modes_agree": rr["modes_agree"],
                                      "records_after": rr["records_after"], "by_mode": {m: dict(sel_view(rr, m), rows_sha256_v9style=sel[m]["diagnostic"]["rows_sha256_v9style"], weights=sel[m]["weights"], suff=sel[m]["suff"],
                                                                                           chosen_identity_key_for_target=sel[m]["diagnostic"]["chosen_identity_key_for_target"],
                                                                                           extra=sel[m]["diagnostic"].get("extra")) for m in MODES}}
    out["sec"] = round(time.time() - t0, 1)
    return out


def _records_diff(a, b):
    """二つの記録の写し（records_after）の差の欄名。"""
    out = {}
    for p in a:
        ks = sorted(k for k in set(a[p]) | set(b[p]) if a[p].get(k) != b[p].get(k))
        if ks:
            out[p] = ks
    return out


def acquisition_cond():
    """G3-k03・k04・k05（と k06）の「移すなら」が、取得経路 ①②③ で何として取れるか（取得の成否。適用とは別）。"""
    dl = V7.dialogue(DID)
    e = R.env()
    rows = []
    for uid in ("G3-k03", "G3-k04", "G3-k05", "G3-k06"):
        u = next(x for x in dl["state"]["utterances"] if x["utterance_id"] == uid)
        k = int(u["round"][5:])
        out = V7.raw_output(DID, uid)
        cx = V7.context_at(DID, k)
        uu = {kk: u[kk] for kk in ("utterance_id", "person", "text", "base_proposal_id")}
        ev1 = []
        for it in (out or {}).get("evidence") or []:
            if it.get("condition_text") or it.get("persistence") == "conditional":
                ev1.append({"type": it.get("type"), "item": it.get("item"), "scope": (it.get("scope") or {}).get("labels") or (it.get("scope") or {}).get("text"), "direction": it.get("direction"), "persistence": it.get("persistence"),
                            "condition_text": it.get("condition_text"), "object_id_text": it.get("object_id_text"), "span": it.get("span")})
        res_off = I10.interpret10(out, uu, cx["X"], cx["vocab"], cx["order"], rules=dict(ID), scene_spec=e["spec"])
        res_on = I10.interpret10(out, uu, cx["X"], cx["vocab"], cx["order"], rules=dict(ID, cond_wish="on"), scene_spec=e["spec"])
        kinds = lambda evs: [{"kind": x["kind"], "goal_type": x.get("goal_type"), "item": (x.get("target") or {}).get("item"), "scope": ((x.get("target") or {}).get("scope") or {}).get("label"), "direction": x.get("direction"),  # noqa: E731
                              "valid": (x.get("valid") or {}).get("scope"), "usable": x.get("usable"), "conditional_move": (x.get("move") or {}).get("conditional"), "applies_when": (x.get("applies_when") or {}).get("type"),
                              "object_id": (x.get("applies_when") or {}).get("object_id") or (x.get("target") or {}).get("object_id"), "measure": x.get("cond_measure"),
                              "destination": {kk: ((x.get("move") or {}).get("destination") or {}).get(kk) for kk in ("text", "side", "near_tree", "lawn_edge", "passage_condition")} if x.get("move") else None,
                              "span": x.get("span")} for x in evs if x["kind"] in ("conditional_wish", "op_goal", "unsupported")]
        ft = FT.read_utterance(u["text"], u["person"], uid, u["base_proposal_id"], cx["X"], e["spec"], cx["props"][u["base_proposal_id"]]["state"])
        e_on = kinds(res_on["events"])
        rows.append({"utterance_id": uid, "round": u["round"], "base": u["base_proposal_id"], "text": u["text"],
                     "route1_structured": {"evidence_with_condition": ev1, "conditional_wish_typed": any(x["type"] == "wish" and x["persistence"] == "conditional" for x in ev1),
                                           "typed_as_op_request_with_condition_text": [x["span"] for x in ev1 if x["type"] == "op_request" and x.get("condition_text")]},
                     "events_cond_off": kinds(res_off["events"]), "events_cond_on": e_on,
                     "route2_rule": {"cond_condition_recorded": [x for x in e_on if x["kind"] == "conditional_wish" and x["applies_when"] == "target_moved"],
                                     "cond_held": [x for x in e_on if x["kind"] == "conditional_wish" and x["applies_when"] not in (None, "target_moved")],
                                     "conditional_move_destination": [x for x in e_on if x["kind"] == "op_goal" and x.get("conditional_move")],
                                     "became_unconditional_op_goal": [x for x in e_on if x["kind"] == "op_goal" and x.get("goal_type") == "direction" and x["span"] in [y["span"] for y in ev1 if y["type"] == "op_request"]]},
                     "route3_full_text（読みだけ。技術失敗ではないので適用しない）": {"conditional": ft["conditional"], "n_events": len(ft["events"]), "skipped": ft["skipped"]}})
    return rows


def cmd_cond(a):
    from multiprocessing import Pool
    t0 = time.time()
    tasks = [("on", n) for n in COND_ON] + [("off", n) for n in COND_OFF]
    with Pool(min(a.procs, len(tasks))) as pool:
        res = pool.map(_cond_task, tasks, chunksize=1)
    on = {r["name"]: r for r in res if r["kind"] == "on"}
    off = {r["name"]: r for r in res if r["kind"] == "off"}
    pairs = {}
    for name, base in COND_PAIR.items():
        rows = {}
        for k in COND_ROUNDS:
            rn = f"round{k}"
            ro, rf = on[name]["rounds"][rn], off[base]["rounds"][rn]
            row = {"base": ro["base"], "named_ids_on": ro.get("named_ids"), "named_ids_off_pipeline": rf.get("named_ids"), "n_candidates_on": ro.get("n_candidates"), "n_candidates_off_pipeline": rf.get("n_candidates"),
                   "same_candidate_set_as_off_pipeline": ro.get("set_hash") == rf.get("set_hash"), "by_mode": {}}
            if ro.get("by_mode") is None:
                rows[rn] = dict(row, note="on の条件で選択が計算されなかった")
                continue
            for m in MODES:
                ex = ro["by_mode"][m]["extra"]
                pf = (rf.get("by_mode") or {}).get(m)
                row["by_mode"][m] = {"chosen_off_in_scoring": ex["chosen"]["off"], "chosen_on_keep_base": ex["chosen"]["on_keep_base"], "chosen_on_threshold": ex["chosen"]["on_threshold"],
                                     "off_vs_on_keep_base": ex["off_vs_on_keep_base"], "off_vs_on_threshold": ex["off_vs_on_threshold"], "keep_base_vs_threshold": ex["keep_base_vs_threshold"],
                                     "off_choice_status_under_cond": ex["off_choice_status_under_cond"],
                                     "chosen_keys": ex["chosen_keys"],
                                     "off_in_scoring_equals_off_pipeline": None if pf is None else {"same_set": ro.get("set_hash") == rf.get("set_hash"), "same_choice": pf["chosen"] == ex["chosen"]["off"],
                                                                                                     "same_all_rows": pf["rows_sha256_v9style"] == ex["rows_sha256_off"],
                                                                                                     "same_layout_and_target_position": pf["chosen_identity_key_for_target"] == ex["chosen_keys"]["off"]["identity_key_for_target"],
                                                                                                     "off_pipeline_ops_text": pf["ops_text"], "off_in_scoring_ops_text": ex["chosen_keys"]["off"]["ops_text"],
                                                                                                     "off_pipeline_same_as_presented": pf["same_as_presented"]},
                                     "weights_same_as_off_pipeline": None if pf is None else pf["weights"] == ro["by_mode"][m]["weights"], "suff_same_as_off_pipeline": None if pf is None else pf["suff"] == ro["by_mode"][m]["suff"]}
            row["detail_B"] = {kk: ro["by_mode"]["B"]["extra"].get(kk) for kk in ("cond_stats", "cond_stats_threshold_run", "collation", "off_choice_row_under_on", "off_choice_cond_detail", "store_cond_conditions",
                                                                                 "cond_vs_unconditional_G3", "op_goals_active", "k04_contrast")}
            row["records_diff_on_vs_off_pipeline"] = _records_diff(ro["records_after"], rf["records_after"]) if rf.get("records_after") else None
            row["move_on"] = ro.get("move")
            rows[rn] = row
        pairs[f"{base}_vs_{name}"] = rows
    out = {"version": "pw-v10-move-cond-v1", "prereg_sha256": prereg(), "run_id": V10.RUN_ID, "api_calls": 0, "kind": "posthoc（保存記録の上の比較）。k04_contrast は artificial",
           "how": "on の条件で対話処理を動かし、同じ巡・同じ候補集合・同じ人物モデル・同じ名指しの ID のまま、条件付きの希望の達成条件だけを外して採点し直した結果を off とした。cond_wish=off で対話処理を動かした結果（off_pipeline）との一致も記録した",
           "acquisition": acquisition_cond(), "pairs": pairs, "interpretation_on": {n: on[n]["interpretation"] for n in on}, "wall_sec": round(time.time() - t0, 1),
           "note": "別の案が選ばれた後の本人役の反応は観測していない。未提示案への受容は推定していない。閾値は研究者の設定"}
    jdump(RUN / "cond_wish.json", out)
    for pn, rows in pairs.items():
        for rn, row in rows.items():
            b = (row.get("by_mode") or {}).get("B")
            if b:
                print(pn, rn, "sameset", row["same_candidate_set_as_off_pipeline"], "off", b["chosen_off_in_scoring"], "on", b["chosen_on_keep_base"], "th", b["chosen_on_threshold"], "| unmet changed", b["off_vs_on_keep_base"]["n_unmet_changed"],
                      "rank changed", b["off_vs_on_keep_base"]["n_rank_changed"], "U changed", b["off_vs_on_keep_base"]["n_utility_changed"], "nonmoving", b["off_vs_on_keep_base"]["n_non_moving_candidates_with_unmet_changed"],
                      "|", b["off_choice_status_under_cond"], "| pipe", b["off_in_scoring_equals_off_pipeline"], "| recdiff", row.get("records_diff_on_vs_off_pipeline"))
    print("sec", out["wall_sec"])


# ==================================================================================== 事後追加（メインの依頼）: cond_wish="on+req"
REQ_BASE = {"ID": dict(ID), "MV+PR": dict(ID, move="relation", op_priority="edits")}
REQ_NOTE = {"kind": "posthoc_addition（条件書 prereg_v10_move.json の保存後・E7 の 1 回目の結果の確認後に足した比較）",
            "reason": "E7 で、G3-k04 の「移すなら…残しつつ」が I′ の構造化で今回の依頼（op_request）になり、cond_wish=on では条件付きの希望として拾えないことが分かった。メインがコアに cond_wish=\"on+req\" を足した"
                      "（I′ が op_request としながら condition_text に「（対象）を移すなら」を取り出していた証拠を、条件付きの希望・移動する場合の条件として扱う）ので、on と on+req を同じ候補集合で比べる",
            "not_changed": "E7 の on／off の結果（cond_wish.json）は差し替えていない。閾値・数え方・集約は同じ"}


def _rows_extra(mode, r, cands, base_cand, ev, ctx, by):
    out = {"rows": {x["cand_id"]: [x["rank"], x["unmet_total"], x["total"]] + [x["per_person"][p]["U"] for p in PERSONS] for x in r["rows"]}}
    if mode == "B":
        sc = ctx["scene"]
        top = r["rows"][0]
        out["cond_stats"] = _cond_stats(r, by)
        out["op_goals_active"] = [{"person": g.get("person"), "utterance_id": g.get("utterance_id"), "item": (g.get("target") or {}).get("item"), "scope": ((g.get("target") or {}).get("scope") or {}).get("label"),
                                   "goal_type": g.get("goal_type", "direction"), "direction": g.get("direction"), "usable": g.get("usable"), "span": g.get("span")} for g in ctx["op_goals"]]
        out["store_cond_conditions"] = [{kk: c.get(kk) for kk in ("person", "item", "scope_key", "direction", "measure", "utterance_ids", "base_proposal_id", "status")} | {"applies_when": (c.get("applies_when") or {}).get("type"),
                                         "object_id": (c.get("applies_when") or {}).get("object_id")} for c in ctx["store"].cond_conditions_active()]
        out["move_wishes"] = [{"person": w_.get("person"), "utterance_id": w_.get("utterance_id"), "usable": w_.get("usable"), "conditional": w_.get("conditional"), "target_id": w_.get("target_id"),
                               "destination": {kk: (w_.get("destination") or {}).get(kk) for kk in ("relation", "side", "text")}} for w_ in MV10.wishes_from_store(ctx["store"], ctx["base_id"])]
        out["chosen"] = dict(row_view(top, by[top["cand_id"]], top), geo=geo_diag(sc, ev, base_cand, by[top["cand_id"]], True))
        out["n_unmet_zero"] = sum(1 for x in r["rows"] if x["unmet_total"] == 0)
    return out


def _condreq_task(base):
    t0 = time.time()
    recs = {cw: V10.run10(DID, dict(REQ_BASE[base], cond_wish=cw), upto=max(COND_ROUNDS) + 1, event_source="reinterpret", select_rounds=set(COND_ROUNDS), row_hook=make_hook(extra=_rows_extra, detail_modes=(), geo=False))
            for cw in ("on", "on+req")}
    out = {"base_rules": base, "rounds": {}, "converted_conditional_requests": [{"utterance_id": x["utterance_id"], "round": x["round"], "converted": (x.get("added") or {}).get("converted_conditional_requests")}
                                                                                 for x in recs["on+req"]["interpretation"] if (x.get("added") or {}).get("converted_conditional_requests")]}
    for k in COND_ROUNDS:
        ra, rb = round_of(recs["on"], k), round_of(recs["on+req"], k)
        row = {"base": ra["base"], "named_ids": {"on": ra["named_ids"], "on+req": rb["named_ids"]}, "n_candidates": {"on": ra["candidates"]["n"], "on+req": rb["candidates"]["n"]},
               "same_candidate_set": ra["candidates"]["set_hash"] == rb["candidates"]["set_hash"], "records_diff": _records_diff(ra["records_after"], rb["records_after"]), "by_mode": {}}
        for m in MODES:
            xa, xb = ra["selection"][m]["diagnostic"]["extra"]["rows"], rb["selection"][m]["diagnostic"]["extra"]["rows"]
            du, n_rank, n_u, n_tot = {}, 0, 0, 0
            if row["same_candidate_set"]:
                for cid, a in xa.items():
                    b = xb[cid]
                    d = b[1] - a[1]
                    du[d] = du.get(d, 0) + 1
                    n_rank += a[0] != b[0]
                    n_tot += a[2] != b[2]
                    n_u += any(abs(x - y) > 1e-12 for x, y in zip(a[3:], b[3:]))
            sa, sb = sel_view(ra, m), sel_view(rb, m)
            row["by_mode"][m] = {"chosen": {"on": sa["chosen"], "on+req": sb["chosen"]}, "ops_text": {"on": sa["ops_text"], "on+req": sb["ops_text"]}, "same_choice": sa["chosen"] == sb["chosen"] and row["same_candidate_set"],
                                 "unmet_chosen": {"on": sa["unmet"]["used"], "on+req": sb["unmet"]["used"]}, "total_chosen": {"on": sa["total"], "on+req": sb["total"]}, "n_ties": {"on": sa["n_ties"], "on+req": sb["n_ties"]},
                                 "unmet_delta_distribution（on+req − on）": {str(kk): v for kk, v in sorted(du.items())}, "n_unmet_changed": sum(v for kk, v in du.items() if kk != 0), "n_rank_changed": n_rank,
                                 "n_utility_changed": n_u, "n_total_cost_changed": n_tot}
        da, db = ra["selection"]["B"]["diagnostic"]["extra"], rb["selection"]["B"]["diagnostic"]["extra"]
        row["detail_B"] = {cw: {kk: d[kk] for kk in ("op_goals_active", "store_cond_conditions", "move_wishes", "cond_stats", "chosen", "n_unmet_zero")} for cw, d in (("on", da), ("on+req", db))}
        out["rounds"][f"round{k}"] = row
    out["sec"] = round(time.time() - t0, 1)
    return out


def cmd_condreq(a):
    from multiprocessing import Pool
    t0 = time.time()
    with Pool(min(a.procs, len(REQ_BASE))) as pool:
        res = pool.map(_condreq_task, list(REQ_BASE), chunksize=1)
    e = R.env()
    dl = V7.dialogue(DID)
    acq = []
    for uid in ("G3-k03", "G3-k04", "G3-k05", "G3-k06"):
        u = next(x for x in dl["state"]["utterances"] if x["utterance_id"] == uid)
        cx = V7.context_at(DID, int(u["round"][5:]))
        uu = {kk: u[kk] for kk in ("utterance_id", "person", "text", "base_proposal_id")}
        r_ = I10.interpret10(V7.raw_output(DID, uid), uu, cx["X"], cx["vocab"], cx["order"], rules=dict(ID, cond_wish="on+req"), scene_spec=e["spec"])
        acq.append({"utterance_id": uid, "converted": r_["added"].get("converted_conditional_requests"),
                    "cond_conditions": [{"item": (x.get("target") or {}).get("item"), "scope": ((x.get("target") or {}).get("scope") or {}).get("label"), "direction": x.get("direction"), "measure": x.get("cond_measure"),
                                         "applies_when": (x.get("applies_when") or {}).get("type"), "object_id": (x.get("applies_when") or {}).get("object_id"), "converted_from": x.get("converted_from"), "span": x.get("span")}
                                        for x in r_["events"] if x["kind"] == "conditional_wish"],
                    "conditional_moves": [{"object_id": (x.get("target") or {}).get("object_id"), "destination": {kk: ((x.get("move") or {}).get("destination") or {}).get(kk) for kk in ("text", "side", "near_tree", "lawn_edge", "passage_condition")},
                                           "converted_from": x.get("converted_from"), "span": x.get("span")} for x in r_["events"] if x["kind"] == "op_goal" and (x.get("move") or {}).get("conditional")],
                    "unconditional_op_goals": [{"item": (x.get("target") or {}).get("item"), "scope": ((x.get("target") or {}).get("scope") or {}).get("label"), "direction": x.get("direction"), "goal_type": x.get("goal_type", "direction"),
                                                "usable": x.get("usable"), "span": x.get("span")} for x in r_["events"] if x["kind"] == "op_goal" and not (x.get("move") or {}).get("conditional")]})
    out = {"version": "pw-v10-move-cond-req-posthoc-v1", "prereg_sha256": prereg(), "run_id": V10.RUN_ID, "api_calls": 0, "posthoc_addition": REQ_NOTE, "acquisition_on+req": acq, "pairs": {r["base_rules"]: r for r in res},
           "wall_sec": round(time.time() - t0, 1), "note": "別の案が選ばれた後の本人役の反応は観測していない。on と on+req は解釈（記録）が違うので、対話処理を 2 回動かして同じ候補集合の全候補を比べた"}
    jdump(RUN / "cond_wish_req_posthoc.json", out)
    for r in res:
        for rn, row in r["rounds"].items():
            b = row["by_mode"]["B"]
            print(r["base_rules"], rn, "sameset", row["same_candidate_set"], "|", b["ops_text"], "| unmet", b["unmet_chosen"], "| changed", b["n_unmet_changed"], b["unmet_delta_distribution（on+req − on）"], "rank", b["n_rank_changed"], "U", b["n_utility_changed"],
                  "| ABE same", [row["by_mode"][m]["same_choice"] for m in MODES], "| recdiff", row["records_diff"])
    print("converted", json.dumps(res[0]["converted_conditional_requests"], ensure_ascii=False)[:900])
    print("sec", out["wall_sec"])


# ==================================================================================== E8: G4-k06 の取得と観察機会、増設の側の範囲の機構確認
PRIO_R6 = {"ID": dict(ID), "PR-span": dict(ID, op_priority="edits", priority_source="span"), "PR-full": dict(ID, op_priority="edits", priority_source="full_text"),
           "MV+PR-full": dict(ID, move="relation", op_priority="edits", priority_source="full_text")}


def _r6_extra(mode, r, cands, base_cand, ev, ctx, by):
    if mode != "B":
        return None
    sc, scopes = ctx["scene"], ev.rv.scopes
    n_add = sum(1 for c in cands if any(o["op"] == "add_object" for o in c["ops"]))
    n_add_south = sum(1 for c in cands if (MV10.adds_in_scope(sc, scopes, c, "南") or 0) > 0)
    n_rm_add = sum(1 for c in cands if any(o["op"] == "add_object" for o in c["ops"]) and any(o["op"] == "remove_object" for o in c["ops"]))
    kinds = {}
    for c in cands:
        for o in c["ops"]:
            kinds[o["op"]] = kinds.get(o["op"], 0) + 1
    prios = ctx["store"].op_priorities_active(ctx["base_id"])
    tiers = {}
    for rec in prios:
        t = {}
        for c in cands:
            ps = MV10.priority_status10(rec, base_cand, c, sc, scopes, False)
            t[ps.get("tier") or "skipped"] = t.get(ps.get("tier") or "skipped", 0) + 1
        tiers[f"{rec.get('person')}:{rec.get('utterance_id')}:{rec['priority']}:{(rec.get('add_scope') or {}).get('label') or 'any'}"] = t
    return {"base_bench_count": base_cand["features"]["bench_count"], "base_seats": base_cand["features"]["seats"], "n_candidates": len(cands), "n_candidates_with_add": n_add, "n_candidates_with_add_in_south": n_add_south,
            "n_candidates_with_remove_and_add": n_rm_add, "op_kind_counts": kinds, "max_benches": (sc.spec.get("edit_permission") or {}).get("max_benches") or (sc.spec.get("edit_permission") or {}).get("per_proposal"),
            "op_priorities_in_record": [{"person": x.get("person"), "utterance_id": x.get("utterance_id"), "priority": x["priority"], "add_scope": x.get("add_scope"), "matched": x.get("matched"), "acquired_by": x.get("acquired_by"),
                                         "target_ids": x.get("target_ids"), "valid": x.get("valid"), "not_inferred": x.get("not_inferred")} for x in prios], "tier_counts_by_priority": tiers}


def _r6_task(name):
    t0 = time.time()
    rec = V10.run10(DID, PRIO_R6[name], upto=7, event_source="reinterpret", select_rounds={6}, row_hook=make_hook(extra=_r6_extra, detail_modes=("B",), geo=False))
    rr = round_of(rec, 6)
    sel = rr["selection"]
    return {"name": name, "rules": rec["rules"]["changed_from_v6"], "base": rr["base"], "next": rr["next"], "named_ids": rr["named_ids"], "n_candidates": rr["candidates"]["n"], "set_hash": rr["candidates"]["set_hash"], "move": rr["move"],
            "modes_agree": rr["modes_agree"], "by_mode": {m: dict(sel_view(rr, m), rows_sha256_v9style=sel[m]["diagnostic"]["rows_sha256_v9style"]) for m in MODES}, "class_counts": sel["B"]["diagnostic"]["class_counts"],
            "extra": sel["B"]["diagnostic"].get("extra"), "interpretation_round6": [x for x in rec["interpretation"] if x.get("round") == "round6"], "sec": round(time.time() - t0, 1)}


def acquisition_priority():
    """r2B の全発話で、操作間の優先が ① 構造化項目、② 依頼の根拠部分、③ 公開の原発話全文のどれで取得できるか（増設の側の範囲つき）。"""
    dl = V7.dialogue(DID)
    rows = []
    for u in dl["state"]["utterances"]:
        out = V7.raw_output(DID, u["utterance_id"])
        full = I10.read_op_priority10(u["text"])
        if out is None:
            span = None
        else:
            span = []
            for it in out.get("evidence") or []:
                if isinstance(it, dict) and it.get("type") == "op_request":
                    span.extend(I10.read_op_priority10(it.get("span")))
        if not full and not span:
            continue
        rows.append({"utterance_id": u["utterance_id"], "person": u["person"], "round": u["round"], "base": u["base_proposal_id"], "iprime": "technical_failure" if out is None else "ok",
                     "route1_structured_field": "欄なし（取得できない）", "route2_op_request_span": None if span is None else [{"kind": x["kind"], "add_scope": (x["add_scope"] or {}).get("label"), "matched": x["matched"]} for x in span],
                     "route3_full_text": [{"kind": x["kind"], "add_scope": (x["add_scope"] or {}).get("label"), "matched": x["matched"]} for x in full],
                     "op_request_spans": None if out is None else [it.get("span") for it in out.get("evidence") or [] if isinstance(it, dict) and it.get("type") == "op_request"]})
    return {"n_utterances": len(dl["state"]["utterances"]), "n_with_priority_route2": sum(1 for r in rows if r["route2_op_request_span"]), "n_with_priority_route3": sum(1 for r in rows if r["route3_full_text"]), "rows": rows}


def scope_mechanism():
    """人工: P005 の名指し集合で、増設の側の範囲つきの優先（南）と範囲なしの優先を、候補が含む編集から判定して並べる。記録は開発担当が与える（G4-k06 の発話を P005 への反応としては使わない）。"""
    k = 5
    cx = V7.context_at(DID, k)
    cands, base_state = named_cands(k)
    scene, ev = cx["scene"], cx["ev"]
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    rec0 = {"priority": "prefer_move_over_add", "person": "ART", "utterance_id": "ART-scope", "target_ids": [TGT], "add_scope": None}
    recS = dict(rec0, add_scope={"label": "南"})
    recN = dict(rec0, add_scope={"label": "北"})
    table, ex = {}, {}
    for c in cands:
        a, s, n = (MV10.priority_status10(r, base_cand, c, scene, ev.rv.scopes, False) for r in (rec0, recS, recN))
        key = f"範囲なし:{a['tier']}|南:{s['tier']}|北:{n['tier']}"
        table[key] = table.get(key, 0) + 1
        if key not in ex:
            ex[key] = {"cand_id": c["cand_id"], "ops_text": ops_text(c), "met": {"範囲なし": a["met"], "南": s["met"], "北": n["met"]}, "n_add_all": a["n_add_all"], "n_add_south": s["n_add_counted"], "n_add_north": n["n_add_counted"]}
    strict = {}
    for c in cands:
        a, s = MV10.priority_status10(rec0, base_cand, c, scene, ev.rv.scopes, True), MV10.priority_status10(recS, base_cand, c, scene, ev.rv.scopes, True)
        key = f"範囲なし:{'達成' if a['met'] else '未達'}|南:{'達成' if s['met'] else '未達'}"
        strict[key] = strict.get(key, 0) + 1
    diff = sum(v for kk, v in table.items() if "範囲なし:add_without_move" in kk and "南:add_without_move" not in kk)
    return {"kind": "artificial（機構の動作確認）", "base": "P005", "n_candidates": len(cands), "tier_table": table, "examples": ex, "strict_table": strict,
            "n_unmet_without_scope_but_met_with_south_scope": diff, "expected": "南以外にだけ増設して対象を動かさない候補は、範囲なしでは未達、範囲（南）つきでは未達にならない", "as_expected": diff > 0}


def cmd_priority(a):
    from multiprocessing import Pool
    t0 = time.time()
    names = list(PRIO_R6)
    named_cands(6)                                      # round6 の名指し集合を先に 1 回だけ作る（並列の作業が同じ集合を重ねて作らないように）
    with Pool(min(a.procs, len(names))) as pool:
        res = pool.map(_r6_task, names, chunksize=1)
    by = {r["name"]: r for r in res}
    ex = by["PR-full"]["extra"]
    opp = ex["n_candidates_with_add"] > 0
    out = {"version": "pw-v10-move-priority-v1", "prereg_sha256": prereg(), "run_id": V10.RUN_ID, "api_calls": 0,
           "acquisition_all_utterances": acquisition_priority(),
           "G4-k06": {"round": "round6", "base": "P006", "acquisition": {"route1_structured": "I′ の出力仕様に操作間の優先の欄はない（取得できない）",
                                                                           "route2_op_request_span": by["PR-span"]["extra"]["op_priorities_in_record"], "route3_full_text": by["PR-full"]["extra"]["op_priorities_in_record"]},
                      "opportunity": {"base_bench_count": ex["base_bench_count"], "base_seats": ex["base_seats"], "n_candidates": ex["n_candidates"], "n_candidates_with_add": ex["n_candidates_with_add"],
                                      "n_candidates_with_add_in_south": ex["n_candidates_with_add_in_south"], "n_candidates_with_remove_and_add": ex["n_candidates_with_remove_and_add"], "op_kind_counts": ex["op_kind_counts"],
                                      "class_counts": by["PR-full"]["class_counts"], "tier_counts": ex["tier_counts_by_priority"],
                                      "observable": opp, "judgement": "増設と移動を比べられる候補がある" if opp else "観察機会なし（P006 からの候補に増設を含む案がない。上限・編集規則は変えていない）"},
                      "runs": {n: {"rules": by[n]["rules"], "named_ids": by[n]["named_ids"], "n_candidates": by[n]["n_candidates"], "by_mode": {m: {kk: by[n]["by_mode"][m][kk] for kk in ("chosen", "ops_text", "unmet", "total", "n_ties", "same_as_presented")} for m in MODES},
                                   "same_choice_as_ID": {m: by[n]["by_mode"][m]["chosen"] == by["ID"]["by_mode"][m]["chosen"] for m in MODES},
                                   "same_all_rows_as_ID": {m: by[n]["by_mode"][m]["rows_sha256_v9style"] == by["ID"]["by_mode"][m]["rows_sha256_v9style"] for m in MODES}} for n in names},
                      "note": "選択への影響は、観察機会がある時だけ意味を持つ。機会がない時の一致は、優先が判定上どの候補でも未達にならないことの帰結である"},
           "scope_mechanism_P005": scope_mechanism(), "wall_sec": round(time.time() - t0, 1)}
    jdump(RUN / "op_priority.json", out)
    print(json.dumps({"k06_route2": out["G4-k06"]["acquisition"]["route2_op_request_span"], "k06_route3": [{kk: x.get(kk) for kk in ("priority", "add_scope", "acquired_by")} for x in out["G4-k06"]["acquisition"]["route3_full_text"]],
                      "opportunity": {kk: v for kk, v in out["G4-k06"]["opportunity"].items() if kk not in ("tier_counts",)}, "runs": {n: out["G4-k06"]["runs"][n]["same_choice_as_ID"] for n in names},
                      "scope": {kk: out["scope_mechanism_P005"][kk] for kk in ("tier_table", "n_unmet_without_scope_but_met_with_south_scope", "as_expected")}, "acq": {kk: out["acquisition_all_utterances"][kk] for kk in ("n_with_priority_route2", "n_with_priority_route3")}},
                     ensure_ascii=False)[:3500])


# ==================================================================================== ID の取り違えの確認（I1〜I8）
def named_cands(k, named=(TGT,)):
    """round k の名指し集合（対話処理と同じ出し方・同じキャッシュの鍵）。"""
    e = R.env()
    cx = V7.context_at(DID, k)
    base_id = f"P{k:03d}"
    base_state = SW.State.from_json(cx["props"][base_id]["state"])
    if cx.get("partial_info"):
        base_state = CG.add_variant_to_state(base_state, cx["scene"].spec, e["settings"]["lawn_partial"].get("name", "large_slotsafe"))
    cands, _ = V10.named_set(DID, base_id, f"P{k + 1:03d}", base_state, cx, list(named))
    return cands, base_state


def _variant_pairs(cands):
    by_pk = {}
    for c in cands:
        by_pk.setdefault(c["physical_key"], []).append(c)
    return {pk: v for pk, v in by_pk.items() if len(v) > 1}


def _i4_i5_task(which):
    """I4（提示済みの案との照合）と I5（実行の経路）。人工対照: 入力の次案だけを置き換える。"""
    k = 5
    rules = dict(ID, move="moved")                      # v9 の K1・名指し ID
    ctx, cand = V10.providers10(DID)
    raw = V9.raw_outputs(DID)
    if which == "I5":
        inp = V7.support_input_full(DID, k)             # 次案 P006 が与えられていない入力 → round5 で選び、適用する
        rec = P10.run_support10(inp, rules=dict(ID, move="relation"), raw_outputs=raw, event_source="reinterpret", cand_provider=cand, context_provider=ctx, select_rounds={k})
        rr = rec["rounds"][-1]
        s = rr["selection"]["B"]
        st = SW.State.from_json(rr["state_after"])
        cands, _ = named_cands(k)
        c = next(x for x in cands if x["cand_id"] == s["chosen"])
        cs = SW.State.from_json(c["state"])
        variants = [x for x in cands if x["physical_key"] == c["physical_key"] and x["cand_id"] != c["cand_id"]]
        return {"check": "I5", "kind": "artificial（次案を与えない入力で、選んだ案を適用する経路）", "round": rr["round"], "adopted_given_proposal": rr["adopted_given_proposal"], "next": rr["next"], "chosen": s["chosen"], "ops_text": s["ops_text"],
                "applied_all": rr["applied_all"], "target_position_in_applied_state": [st.objects[TGT]["x"], st.objects[TGT]["z"]], "target_position_in_chosen_candidate": [cs.objects[TGT]["x"], cs.objects[TGT]["z"]],
                "target_position_matches": (st.objects[TGT]["x"], st.objects[TGT]["z"]) == (cs.objects[TGT]["x"], cs.objects[TGT]["z"]), "identity_key_after": rr["identity_key_after"], "chosen_identity_key": s["chosen_identity_key"],
                "identity_key_after_equals_chosen": rr["identity_key_after"] == s["chosen_identity_key"], "physical_key_after_equals_chosen": rr["physical_key_after"] == s["chosen_physical_key"],
                "id_variants_of_chosen_layout": [{"cand_id": x["cand_id"], "ops_text": ops_text(x), "identity_key_differs": x["identity_key"] != c["identity_key"]} for x in variants],
                "proposal_list_last": rec["proposals"][-1]["proposal_id"], "as_expected": bool(rr["applied_all"] and rr["identity_key_after"] == s["chosen_identity_key"] and not rr["adopted_given_proposal"])}
    inp0 = V7.support_input_full(DID, k + 1)
    rec0 = P10.run_support10(inp0, rules=rules, raw_outputs=raw, event_source="reinterpret", cand_provider=cand, context_provider=ctx, select_rounds={k})
    s0 = round_of(rec0, k)["selection"]["B"]
    cands, _ = named_cands(k)
    A = next(x for x in cands if x["cand_id"] == s0["chosen"])
    Bs = [x for x in cands if x["physical_key"] == A["physical_key"] and x["cand_id"] != A["cand_id"]]
    out = {"check": "I4", "kind": "artificial（入力の次案 P006 だけを、選択案と同じ物理配置で対象の ID の位置が違う配置に置き換える）", "rules": "v9 の K1・名指し ID（対象を動かす）", "round": f"round{k}",
           "real_input": {"chosen": s0["chosen"], "ops_text": s0["ops_text"], "same_as_presented": s0["same_as_presented"], "same_identity_as_presented": s0["same_identity_as_presented"],
                          "n_candidates_with_presented_physical_layout": s0["n_candidates_with_presented_physical_layout"], "presented_cand": (s0["presented_row"] or {}).get("cand_id")},
           "chosen_A": {"cand_id": A["cand_id"], "ops_text": ops_text(A)}, "id_variants_B": [{"cand_id": x["cand_id"], "ops_text": ops_text(x)} for x in Bs], "cases": {}}
    if not Bs:
        return dict(out, as_expected=None, note="選択案と同じ物理配置で ID の位置が違う候補がない")
    Bc = Bs[0]
    for lab, given in (("given_is_B（ID の位置が違う）", Bc), ("given_is_A（選択案そのもの）", A)):
        inp = copy.deepcopy(inp0)
        for g in inp["proposals"]:
            if g["proposal_id"] == f"P{k + 1:03d}":
                g["state"] = copy.deepcopy(given["state"])
        rec = P10.run_support10(inp, rules=rules, raw_outputs=raw, event_source="reinterpret", cand_provider=cand, context_provider=ctx, select_rounds={k})
        s = round_of(rec, k)["selection"]["B"]
        out["cases"][lab] = {"given": {"cand_id": given["cand_id"], "ops_text": ops_text(given)}, "chosen": s["chosen"], "same_as_presented": s["same_as_presented"], "same_identity_as_presented": s["same_identity_as_presented"],
                             "n_candidates_with_presented_physical_layout": s["n_candidates_with_presented_physical_layout"], "presented_row_cand": (s["presented_row"] or {}).get("cand_id"),
                             "presented_row_points_to_given": (s["presented_row"] or {}).get("cand_id") == given["cand_id"]}
    cb, ca = out["cases"]["given_is_B（ID の位置が違う）"], out["cases"]["given_is_A（選択案そのもの）"]
    out["as_expected"] = bool(cb["same_as_presented"] is True and cb["same_identity_as_presented"] is False and cb["presented_row_points_to_given"] and cb["n_candidates_with_presented_physical_layout"] == 1 + len(Bs)
                              and ca["same_as_presented"] is True and ca["same_identity_as_presented"] is True and ca["presented_row_points_to_given"])
    return out


def _i7_task(did):
    """名指しのない巡では、dedup=named_id でも旧版と同じ候補集合・選択になるか。名指しのある巡は一覧にして、照合の分母から外す（その巡の候補集合は作らない）。"""
    t0 = time.time()
    dl = V7.dialogue(did)
    ctx, cand = V10.providers10(did)
    named_rounds = {}

    def provider(base_id, next_id, base_state, cx, named_ids=()):
        if named_ids:
            named_rounds[base_id] = list(named_ids)
            return [], {"skipped": "named round (not in the denominator of this check)"}
        return cand(base_id, next_id, base_state, cx)
    rec = P10.run_support10(V7.support_input_full(did), rules=dict(ID), raw_outputs=V9.raw_outputs(did), event_source="reinterpret", cand_provider=provider, context_provider=ctx)
    rows = []
    for rr in rec["rounds"]:
        saved = dl["rounds"].get(rr["round"]) or {}
        if rr["base"] in named_rounds or not saved.get("selection"):
            continue
        if not rr.get("selection"):
            rows.append({"round": rr["round"], "base": rr["base"], "selection": None})
            continue
        rows.append({"round": rr["round"], "base": rr["base"], "set_hash_same": rr["candidates"]["set_hash"] == saved["candidates"]["set_hash"], "n_same": rr["candidates"]["n"] == saved["candidates"]["n"],
                     "choice_same": {m: rr["selection"][m]["chosen"] == saved["selection"][m]["chosen"] for m in MODES}, "total_same": {m: rr["selection"][m]["total_chosen"] == saved["selection"][m]["total_chosen"] for m in MODES},
                     "same_identity_field_is_none": all(rr["selection"][m]["same_identity_as_presented"] is None for m in MODES)})
    ok = [r for r in rows if r.get("selection", True) is not None and r["set_hash_same"] and r["n_same"] and all(r["choice_same"].values()) and all(r["total_same"].values())]
    return {"dialogue": did, "n_rounds_with_saved_selection": sum(1 for rn, v in dl["rounds"].items() if v.get("selection")), "named_rounds": named_rounds, "n_no_named_rounds": len(rows), "n_same_as_saved": len(ok),
            "not_same": [r for r in rows if r not in ok], "event_bodies_same_as_v6": rec["event_log_summary"]["event_bodies_same_as_v6"], "n_move_events": sum(len(x.get("moves") or []) for x in rec["interpretation"]), "sec": round(time.time() - t0, 1)}


def _same_named_set_as_v9():
    """v10 の名指し集合が、v9 の D7 の名指し集合と同じ内容か。集合ハッシュは候補 ID を含むので、v9 の接頭辞（<次案>n_）に直して比べる。"""
    out = {}
    for tp, k in POINTS.items():
        cands, _ = named_cands(k)
        nid = f"P{k + 1:03d}"
        h = CA.candidate_set_hash([dict(c, cand_id=c["cand_id"].replace(f"{nid}_", f"{nid}n_", 1)) for c in cands])
        v9s = load(RUN9M / f"move_{tp}.json")["candidate_sets"]["named_id"]
        out[tp] = {"n": len(cands), "v9_n": v9s["n"], "set_hash_with_v9_id_prefix": h, "v9_set_hash": v9s["set_hash"], "same": h == v9s["set_hash"] and len(cands) == v9s["n"]}
    return out


def id_static_checks():
    """I1（候補生成）・I2（採点）・I3（キャッシュの鍵）・I6（選択の一致の判定）・I8（値のキャッシュ）。r2B の round5 の名指し集合と保存した集合を使う。"""
    k = 5
    e = R.env()
    cx = V7.context_at(DID, k)
    scene, ev = cx["scene"], cx["ev"]
    cands, base_state = named_cands(k)
    old = V7.get_set(DID, k)
    pairs = _variant_pairs(cands)
    i1 = {"named_set": {"n": len(cands), "n_physical_layouts": len({c["physical_key"] for c in cands}), "n_layouts_with_id_variants": len(pairs), "n_candidates_in_those_layouts": sum(len(v) for v in pairs.values()),
                        "max_variants_per_layout": max((len(v) for v in pairs.values()), default=1), "all_identity_keys_unique": len({c["identity_key"] for c in cands}) == len(cands)},
          "physical_set": {"n": len(old), "n_physical_layouts": len({c["physical_key"] for c in old}), "n_layouts_with_more_than_one_candidate": len(_variant_pairs(old))},
          "same_physical_layouts_in_both_sets": {c["physical_key"] for c in cands} == {c["physical_key"] for c in old},
          "named_set_same_as_v9": _same_named_set_as_v9(),
          "as_expected": len(pairs) > 0 and len(_variant_pairs(old)) == 0 and {c["physical_key"] for c in cands} == {c["physical_key"] for c in old}}
    # I2: 同じ物理配置の 2 候補の採点（人物別の推定効用は同じ、移動の確認項目は各候補自身の ID の位置から）
    store, _, _, _ = V7.build_state(DID, k, V7.RULES_MOVE_ONLY, "rebuild")
    base_id = f"P{k:03d}"
    wish = next(MV9.wish_from_move_event(m) for m in store.moves_active(base_id) if m.get("usable"))
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    pms = {p: store.person_model(p, "B", base_id) for p in PERSONS}
    pick = None
    for pk, v in pairs.items():
        chk = [MV9.move_checks(scene, ev, base_cand, c, wish) for c in v]
        if len({bool(x["c4_relation"]) for x in chk}) > 1:
            pick = (pk, v, chk)
            break
    i2 = {"found_pair_with_different_relation": pick is not None}
    if pick:
        pk, v, chk = pick
        from plaza_backend.consensus_w7 import select7 as S7
        r7 = S7.score7(ev, v + [base_cand], pms, store.op_goals_active(base_id), base_cand, sel_settings(), levels=(), moves=(), use_levels=False, use_moves=False)
        rows = {c["cand_id"]: r7["by_id"][c["cand_id"]] for c in v}
        i2.update(physical_key=pk, candidates=[{"cand_id": c["cand_id"], "ops_text": ops_text(c), "identity_key": c["identity_key"], "target_to": x.get("to_xz"), "c2_moved": x["c2_moved"], "c3_closer": x.get("c3_closer"),
                                                "c4_relation": x.get("c4_relation"), "U": {p: rows[c["cand_id"]]["per_person"][p]["U"] for p in PERSONS}, "F": rows[c["cand_id"]]["F"], "total": rows[c["cand_id"]]["total"]} for c, x in zip(v, chk)],
                  same_utilities=len({json.dumps({p: rows[c["cand_id"]]["per_person"][p]["U"] for p in PERSONS}, sort_keys=True) for c in v}) == 1, same_F=len({rows[c["cand_id"]]["F"] for c in v}) == 1,
                  checks_differ=len({(x["c2_moved"], bool(x.get("c4_relation")), tuple(x.get("to_xz") or ())) for x in chk}) > 1)
        i2["as_expected"] = bool(i2["same_utilities"] and i2["same_F"] and i2["checks_differ"])
    # I3: 候補集合のキャッシュの鍵
    gen = e["settings"]["gen"]
    lp = e["settings"].get("lawn_partial")
    k0 = MV10.cand_cache_key(e["spec"], lp, base_state, gen, "P006", "P005", ())
    k1 = MV10.cand_cache_key(e["spec"], lp, base_state, gen, "P006", "P005", (TGT,))
    k2 = MV10.cand_cache_key(e["spec"], lp, base_state, gen, "P006", "P005", ("bench#1",))
    from plaza_backend.consensus_w3 import boundary as B
    k_old = B.fingerprint([e["spec"], lp, CA.physical_key(base_state), gen, "P006", "P005"])
    moved_state = SW.State.from_json(next(c for c in cands if c["n_edits"] == 1 and M7.moved_to(c, TGT) is not None)["state"])
    k3 = MV10.cand_cache_key(e["spec"], lp, moved_state, gen, "P006", "P005", (TGT,))
    i3 = {"key_without_named_equals_old_content": k0 == k_old, "key_with_named_differs": k1 != k0, "key_differs_by_which_id_is_named": k1 != k2, "key_differs_by_base_position_of_named_id": k3 != k1,
          "named_set_cache_is_separate_from_physical_set": str(V10.SCRATCH10) != str(V7.SCRATCH / "cands"), "as_expected": bool(k0 == k_old and k1 != k0 and k1 != k2 and k3 != k1)}
    # I8: 値のキャッシュ（物理配置の鍵）と、ID に依る値
    n_max_diff = n_ids_wrong = n_checked = 0
    wrong_ex = None
    for c in cands:
        a = M9.cluster_seats(ev, c, SOUTH, 3.5)
        b = MV10.cluster_id_safe(scene, ev, c, SOUTH, 3.5)
        n_checked += 1
        n_max_diff += a["max_seats"] != b["max_seats"] or a["total_seats"] != b["total_seats"]
        ga, gb = sorted(tuple(g["ids"]) for g in a["groups"]), sorted(tuple(g["ids"]) for g in b["groups"])
        if ga != gb:
            n_ids_wrong += 1
            if wrong_ex is None:
                wrong_ex = {"cand_id": c["cand_id"], "ops_text": ops_text(c), "groups_from_physical_key_cache": ga, "groups_from_own_state": gb}
    i8 = {"n_candidates_checked": n_checked, "n_quantity_differs（最大のまとまりの席数・範囲の席数）": int(n_max_diff), "n_group_member_ids_differ": n_ids_wrong, "example": wrong_ex,
          "note": "範囲つきの値のキャッシュは物理配置の鍵で引くので、量は同じになり、群を構成するベンチの ID は、同じ物理配置で ID の割り当てが違う候補で取り違えることがある。条件付きの希望の判定は候補自身の状態から数える（cluster_id_safe）",
          "as_expected": n_max_diff == 0}
    return {"I1_generation": i1, "I2_scoring": i2, "I3_cache_key": i3, "I8_value_cache": i8}


def i6_choice_comparison():
    """I6: 選択が同じかの判定を、物理配置の鍵だけで行う場合と、対象の ID の位置を含めて行う場合（E6 の出力から）。"""
    rows = []
    for tp in POINTS:
        d = load(RUN / f"move_{tp}.json")["conditions"]
        for c in MAP:
            a, b = d["physical"][c]["by_mode"]["B"], d["named_id"][c]["by_mode"]["B"]
            rows.append({"timepoint": tp, "condition": c, "physical_set": a["ops_text"], "named_set": b["ops_text"], "same_physical_layout": a["chosen_physical_key"] == b["chosen_physical_key"],
                         "same_including_target_id_position": a["chosen_identity_key_for_target"] == b["chosen_identity_key_for_target"]})
    mis = [r for r in rows if r["same_physical_layout"] and not r["same_including_target_id_position"]]
    return {"n": len(rows), "n_same_physical": sum(1 for r in rows if r["same_physical_layout"]), "n_same_including_id": sum(1 for r in rows if r["same_including_target_id_position"]),
            "n_same_physical_but_different_id_position": len(mis), "examples_same_physical_but_different_id_position": mis, "rows": rows,
            "note": "物理配置の鍵だけで比べると、対象の行き先が違う 2 案を「同じ選択」と数える。選択の一致は、名指しの ID の位置を含む鍵で判定する"}


def cmd_idcheck(a):
    from multiprocessing import Pool
    t0 = time.time()
    with Pool(min(a.procs, 8)) as pool:
        r45 = pool.map_async(_i4_i5_task, ["I4", "I5"], chunksize=1)
        r7 = pool.map_async(_i7_task, list(V10.DIDS), chunksize=1)
        static = id_static_checks()
        i4, i5 = r45.get()
        i7 = r7.get()
    i7sum = {"n_dialogues": len(i7), "n_no_named_rounds": sum(x["n_no_named_rounds"] for x in i7), "n_same_as_saved": sum(x["n_same_as_saved"] for x in i7), "named_rounds": {x["dialogue"]: x["named_rounds"] for x in i7 if x["named_rounds"]},
             "all_event_bodies_same_as_v6": {x["dialogue"]: x["event_bodies_same_as_v6"] for x in i7}, "by_dialogue": i7,
             "as_expected": all(x["n_no_named_rounds"] == x["n_same_as_saved"] for x in i7)}
    out = {"version": "pw-v10-move-idcheck-v1", "prereg_sha256": prereg(), "run_id": V10.RUN_ID, "api_calls": 0, "kind": "artificial（機構の動作確認）と reproduction（I7）", **static,
           "I4_presented_match": i4, "I5_execution": i5, "I6_choice_comparison": i6_choice_comparison() if (RUN / "move_T2.json").exists() else None, "I7_no_named": i7sum, "wall_sec": round(time.time() - t0, 1)}
    out["all_as_expected"] = {kk: (out[kk] or {}).get("as_expected") for kk in ("I1_generation", "I2_scoring", "I3_cache_key", "I4_presented_match", "I5_execution", "I7_no_named", "I8_value_cache")}
    jdump(RUN / "id_checks.json", out)
    print(json.dumps({"as_expected": out["all_as_expected"], "I1": static["I1_generation"]["named_set"], "I4": i4.get("cases"), "I5": {kk: i5.get(kk) for kk in ("chosen", "ops_text", "target_position_matches", "identity_key_after_equals_chosen")},
                      "I6": None if out["I6_choice_comparison"] is None else {kk: out["I6_choice_comparison"][kk] for kk in ("n", "n_same_physical", "n_same_including_id", "n_same_physical_but_different_id_position")},
                      "I7": {kk: i7sum[kk] for kk in ("n_no_named_rounds", "n_same_as_saved", "named_rounds")}, "I8": {kk: v for kk, v in static["I8_value_cache"].items() if kk != "note"}, "sec": out["wall_sec"]}, ensure_ascii=False)[:3500])


def cmd_idreact(a):
    """事後追加: dedup="named_id" だけを入れた時（移動の読みが入る）の、反応の状態・終了判定・記録への影響。選択は計算しない。"""
    from plaza_backend.consensus_w3 import boundary as B
    t0 = time.time()
    out = {"version": "pw-v10-move-idcheck-reactions-posthoc-v1", "prereg_sha256": prereg(), "run_id": V10.RUN_ID, "api_calls": 0,
           "posthoc_addition": {"kind": "posthoc_addition（I7 の結果の確認後に足した確認）",
                                "reason": "I7 で、dedup=named_id だけでもイベント本体が v6 と同じでない（移動の読みが入る）ことが分かったので、反応の状態・終了判定・記録への影響を別に確かめた。選択は計算していない"},
           "dialogues": {}}
    core = lambda r: {p: {k: v for k, v in r["records_after"][p].items() if k in ("active_wish_keys", "weights_B", "sufficiency", "comparisons", "weights")} for p in r["records_after"]}  # noqa: E731
    og = lambda r: {p: r["records_after"][p].get("op_goals") for p in r["records_after"]}  # noqa: E731
    for did in V10.DIDS:
        x = V10.run10(did, {}, event_source="reinterpret", select=False, with_cands=False)
        y = V10.run10(did, dict(ID), event_source="reinterpret", select=False, with_cands=False)
        rows = []
        for ra, rb in zip(x["rounds"], y["rounds"]):
            rows.append({"round": ra["round"], "reactions_same": B.canonical(ra["reactions_to_base"]) == B.canonical(rb["reactions_to_base"]), "termination_same": ra["all_explicit_accept_of_base"] == rb["all_explicit_accept_of_base"],
                         "wishes_weights_sufficiency_same": B.canonical(core(ra)) == B.canonical(core(rb)), "op_goals_signature_same": og(ra) == og(rb),
                         "interpretation_status_same": [u["interpretation"]["status"] for u in ra["utterances"]] == [u["interpretation"]["status"] for u in rb["utterances"]],
                         "reactions": None if ra["reactions_to_base"] == rb["reactions_to_base"] else {"off": ra["reactions_to_base"], "named_id": rb["reactions_to_base"]},
                         "interpretation_status": None if [u["interpretation"]["status"] for u in ra["utterances"]] == [u["interpretation"]["status"] for u in rb["utterances"]]
                         else {u["utterance_id"]: [u["interpretation"]["status"], v["interpretation"]["status"]] for u, v in zip(ra["utterances"], rb["utterances"])}})
        flags = ("reactions_same", "termination_same", "wishes_weights_sufficiency_same", "op_goals_signature_same", "interpretation_status_same")
        out["dialogues"][did] = {"n_rounds": len(rows), "first_termination": {"off": x["first_termination"], "named_id": y["first_termination"]}, **{f"n_{f}": sum(r[f] for r in rows) for f in flags},
                                 "event_bodies_same_as_v6": {"off": x["event_log_summary"]["event_bodies_same_as_v6"], "named_id": y["event_log_summary"]["event_bodies_same_as_v6"]},
                                 "rounds_not_same": [r for r in rows if not all(r[f] for f in flags)]}
    out["totals"] = {f: sum(d[f] for d in out["dialogues"].values()) for f in ("n_rounds", "n_reactions_same", "n_termination_same", "n_wishes_weights_sufficiency_same", "n_op_goals_signature_same", "n_interpretation_status_same")}
    out["wall_sec"] = round(time.time() - t0, 1)
    jdump(RUN / "id_checks_reactions_posthoc.json", out)
    print(json.dumps(out["totals"], ensure_ascii=False), {d: v["first_termination"] for d, v in out["dialogues"].items()})


# ==================================================================================== 要約と図の材料
def cmd_summary(a):
    t0 = time.time()
    conn = load(RUN / "move_connection.json")
    T = {tp: load(RUN / f"move_{tp}.json")["conditions"] for tp in POINTS}
    cond = load(RUN / "cond_wish.json") if (RUN / "cond_wish.json").exists() else None
    prio = load(RUN / "op_priority.json") if (RUN / "op_priority.json").exists() else None
    idc = load(RUN / "id_checks.json") if (RUN / "id_checks.json").exists() else None
    req = load(RUN / "cond_wish_req_posthoc.json") if (RUN / "cond_wish_req_posthoc.json").exists() else None
    # E11: 対象だけを K_T2 へ移す案（P005。名指し集合）
    t2 = T["T2"]["named_id"]
    k0 = t2["K0"]["diagnostic_B"]
    tgt = {"version": "pw-v10-move-target-only-v1", "prereg_sha256": prereg(), "run_id": V10.RUN_ID, "api_calls": 0, "kind": "posthoc", "timepoint": "T2（P005）", "target": TGT, "candidate_set": "名指し ID",
           "person_models": "移動に関係する規則だけ（他の記録は v6 と同じ）。方式 B", "candidate": k0["target_only_K_T2"], "base": {kk: v for kk, v in k0["base"].items() if kk != "state"},
           "presented_P006": None if k0["presented"] is None else {kk: v for kk, v in k0["presented"].items() if kk != "state"},
           "rank_by_condition": {c: (None if t2[c]["diagnostic_B"]["target_only_K_T2"] is None else {kk: t2[c]["diagnostic_B"]["target_only_K_T2"][kk] for kk in ("cand_id", "rank", "unmet_used", "total", "why", "U")}) for c in MAP},
           "target_only_moves_by_condition": {c: t2[c]["diagnostic_B"]["target_only_moves"] for c in ("K0", "K3")},
           "T1_reference": None if T["T1"]["named_id"]["K0"]["diagnostic_B"]["target_only_K_T2"] is None else {kk: v for kk, v in T["T1"]["named_id"]["K0"]["diagnostic_B"]["target_only_K_T2"].items() if kk not in ("state",)},
           "v9_reference": "v9 の D7: 対象だけを K_T2 へ移す案で南側 27→24 席、G3 の線形の満足度 0.9→0.8（v9 結果書 §5）",
           "note": "通り道・周回は未対応の希望で、選択に使わず未評価。別の案が選ばれた後の本人役の反応は観測していない"}
    if tgt["candidate"] is not None:
        tgt["candidate"] = {kk: v for kk, v in tgt["candidate"].items() if kk != "state"}
    jdump(RUN / "target_only_P005.json", tgt)
    # E8: 区分ごとの比較（P005。名指し集合）
    cls = {}
    for c in ("K0", "P", "K3", "K3P", "K3Ps", "K3c", "K3Pc"):
        dg = t2[c]["diagnostic_B"]
        cls[c] = {"label": LABEL[c], "class_counts": dg["class_counts"], "chosen": {kk: dg["chosen"][kk] for kk in ("cand_id", "class", "target_moved", "ops_text", "unmet_used", "F", "M", "total", "U", "features")}, "n_ties": t2[c]["by_mode"]["B"]["n_ties"],
                  "decided_by": t2[c]["by_mode"]["B"]["decided_by"], "n_unmet_zero": dg["n_unmet_zero"], "unmet_distribution": dg["unmet_distribution"], "implication": dg["implication"],
                  "class_reps": {kk: (None if v is None else {x: v[x] for x in ("cand_id", "rank", "ops_text", "n_edits", "unmet_used", "F", "M", "total", "U", "why", "features", "persons", "conditions")} |
                                       {"south_seats": v["geo"]["seats"]["south"]["cand"], "south_cluster_3.5": v["geo"]["south_cluster"]["3.5"]["cand_max_seats"], "rest_east": v["geo"]["seats"]["rest_east"]["cand"],
                                        "rest_west": v["geo"]["seats"]["rest_west"]["cand"], "event_site": v["geo"]["area"]["event_site"]["cand"], "event_center": v["geo"]["area"]["event_center"]["cand"],
                                        "west_edge_c4": v["geo"]["west_edge"]["c4_relation"], "west_tree_c4": v["geo"]["west_tree"]["c4_relation"]}) for kk, v in dg["class_reps"].items()}}
    jdump(RUN / "op_priority_classes_P005.json", {"version": "pw-v10-move-priority-classes-v1", "prereg_sha256": prereg(), "run_id": V10.RUN_ID, "api_calls": 0, "kind": "posthoc", "timepoint": "T2（P005）", "candidate_set": "名指し ID",
                                                  "classes_note": "区分は候補が実際に含む編集から決める。候補が存在しない区分は件数 0、存在しても選ばれない区分は最上位の候補の順位と、選択案より下になった鍵（why）を示す",
                                                  "conditions": cls, "pairs": {kk: v for kk, v in conn["pairs"].items() if kk.startswith("T2:named_id")}})
    # 図の材料（公開の配置だけ）
    fm = {"version": "pw-v10-move-figure-material-v1", "run_id": V10.RUN_ID, "note": "配置は全て公開の配置（基準案・実際に提示した次案・候補）。同じ視点・縮尺で描くための材料。図はメインが作る", "target": TGT, "points": {}}
    for tp, k in POINTS.items():
        tn = T[tp]["named_id"]
        dg0 = tn["K0"]["diagnostic_B"]
        seen, choices = {}, {}
        for s in SETS:
            for c in MAP:
                ch = T[tp][s][c]["diagnostic_B"]["chosen"]
                key = ch["identity_key_for_target"]
                if key not in seen:
                    seen[key] = f"{s}:{c}"
                    choices[f"{s}:{c}"] = {"state": ch["state"], "ops": ch["ops"], "ops_text": ch["ops_text"], "class": ch["class"], "target_moved": ch["target_moved"], "same_as": []}
                else:
                    choices[seen[key]]["same_as"].append(f"{s}:{c}")
        pt = {"round": f"round{k}", "base_id": f"P{k:03d}", "next_id": f"P{k + 1:03d}", "base": {"state": dg0["base"]["state"], "label": f"基準案 P{k:03d}"},
              "presented": None if dg0["presented"] is None else {"state": dg0["presented"]["state"], "ops_text": dg0["presented"]["ops_text"], "label": f"実際に提示した P{k + 1:03d}"},
              "target_only_K_T2": None if dg0["target_only_K_T2"] is None else {"state": dg0["target_only_K_T2"]["state"], "ops": dg0["target_only_K_T2"]["ops"], "ops_text": dg0["target_only_K_T2"]["ops_text"], "label": "対象だけを K_T2 へ移す案（提示していない）"},
              "choices": choices, "notes": ["選択案は保存記録の上の選び直しで、対話では提示していない（K0 を除く）", "対象のベンチ（bench#3）は南西の階段そばのベンチ。芝生の西の縁の関係を満たす置き場は K_T2"]}
        if tp == "T2" and cond is not None:
            pr = cond["pairs"]["MV+PR_vs_MV+PR+CW"]["round5"]["detail_B"]["collation"]
            pt["cond_wish"] = {lab: {"state": pr[lab]["state"], "ops": pr[lab]["ops"], "ops_text": pr[lab]["ops_text"], "class": pr[lab]["class"]} for lab in ("off", "on_keep_base", "on_threshold")}
        fm["points"][tp] = pt
    jdump(RUN / "figure_material.json", fm)
    summ = {"version": "pw-v10-move-summary-v1", "prereg_sha256": prereg(), "run_id": V10.RUN_ID, "api_calls": 0, "move10_version": MV10.MOVE10_VERSION,
            "researcher_settings": {"edge_theta_m": MV9.EDGE_THETA_M, "edge_theta_sensitivity_m": list(MV9.EDGE_THETA_SENS), "closer_eps_m": MV9.CLOSER_EPS_M, "edge_tie_m": MV9.EDGE_TIE_M, "object_margin_m": M7.MARGIN_M, "near_max_m": M7.NEAR_MAX_M,
                                    "cluster_dist_m": M9.SETTINGS["cluster_dist_m"], "cluster_min_seats": M9.SETTINGS["cluster_min_seats"], "passage_widths_m": list(PASSAGE_W), "passage_band_m": PASSAGE_BAND},
            "E6": {"n_comparisons": conn["n_comparisons"], "n_all_equal": conn["n_all_equal"], "not_equal": [(r["timepoint"], r["set"], r["condition"]) for r in conn["not_equal"]], "candidate_sets": conn["candidate_sets"], "A_B_E": conn["A_B_E"],
                   "id_checks": None if idc is None else idc["all_as_expected"]},
            "E7": None if cond is None else {pn: {rn: (None if not row.get("by_mode") else {"same_candidate_set_as_off_pipeline": row["same_candidate_set_as_off_pipeline"],
                                                                                         "B": {kk: row["by_mode"]["B"][kk] for kk in ("chosen_off_in_scoring", "chosen_on_keep_base", "chosen_on_threshold", "off_choice_status_under_cond", "off_in_scoring_equals_off_pipeline")},
                                                                                         "off_vs_on_keep_base_B": row["by_mode"]["B"]["off_vs_on_keep_base"], "off_vs_on_threshold_B": row["by_mode"]["B"]["off_vs_on_threshold"],
                                                                                         "modes_same_pattern": len({json.dumps(row["by_mode"][m]["off_vs_on_keep_base"]["same_choice"]) for m in MODES}) == 1})
                                                  for rn, row in rows.items()} for pn, rows in cond["pairs"].items()},
            "E8": {"P005_pairs_named": {kk: {m: {x: v["by_mode"][m][x] for x in ("same_choice", "same_all_rows")} for m in MODES} | {"implication": v["implication_in_second"]} for kk, v in conn["pairs"].items() if kk.startswith("T2:named_id")},
                   "G4-k06": None if prio is None else {"route2": prio["G4-k06"]["acquisition"]["route2_op_request_span"], "route3": [{kk: x.get(kk) for kk in ("priority", "add_scope", "acquired_by", "matched")} for x in prio["G4-k06"]["acquisition"]["route3_full_text"]],
                                                        "opportunity": {kk: prio["G4-k06"]["opportunity"][kk] for kk in ("n_candidates", "n_candidates_with_add", "n_candidates_with_add_in_south", "observable", "judgement")}},
                   "scope_mechanism": None if prio is None else {kk: prio["scope_mechanism_P005"][kk] for kk in ("n_unmet_without_scope_but_met_with_south_scope", "as_expected")}},
            "E7_posthoc_on+req": None if req is None else {"posthoc_addition": req["posthoc_addition"]["kind"],
                                                           "pairs": {b: {rn: {"same_candidate_set": row["same_candidate_set"], "B": {kk: row["by_mode"]["B"][kk] for kk in ("ops_text", "same_choice", "unmet_chosen", "n_unmet_changed", "n_rank_changed", "n_utility_changed")},
                                                                              "A_B_E_same_choice": [row["by_mode"][m]["same_choice"] for m in MODES]} for rn, row in r["rounds"].items()} for b, r in req["pairs"].items()},
                                                           "converted": req["pairs"]["ID"]["converted_conditional_requests"]},
            "E11": {"candidate": None if tgt["candidate"] is None else {"cand_id": tgt["candidate"]["cand_id"], "ops_text": tgt["candidate"]["ops_text"]}},
            "evaluator_side": "評価側の値（私的条件・照合ラベル・理想図）は、この診断では使っていない。evaluator_only の出力はない", "wall_sec": round(time.time() - t0, 1)}
    jdump(RUN / "move_summary.json", summ)
    print(json.dumps({"E6": summ["E6"]["n_all_equal"], "of": summ["E6"]["n_comparisons"], "files": sorted(p.name for p in RUN.glob("*.json"))}, ensure_ascii=False))


def cmd_all(a):
    cmd_connect(a)
    cmd_cond(a)
    cmd_condreq(a)                                      # 事後追加
    cmd_priority(a)
    cmd_idcheck(a)
    cmd_idreact(a)                                      # 事後追加
    cmd_summary(a)


COMMANDS = {"connect": cmd_connect, "cond": cmd_cond, "condreq": cmd_condreq, "priority": cmd_priority, "idcheck": cmd_idcheck, "idreact": cmd_idreact, "summary": cmd_summary, "all": cmd_all}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=6)
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
