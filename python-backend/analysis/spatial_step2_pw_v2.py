"""pw-dev-v2: 人物別の希望を対象範囲つきで候補の評価・編集・共有案の選択へ反映する仕組みの無料の開発診断（2026-12-14）。API 0。

  python analysis/spatial_step2_pw_v2.py r1recheck   # §1 R1 の保存応答を通常の選択処理で照合（事後の探索的分析。R1 の事前採点は変えない）
  python analysis/spatial_step2_pw_v2.py regions     # §2 範囲つき希望・地理的範囲と用途領域・C2_019/C2_020・中央のイベント空間・希望の更新
  python analysis/spatial_step2_pw_v2.py expand      # §3 置き場を増やした共通候補の生成と、候補の存在・実際の選択の集計
  python analysis/spatial_step2_pw_v2.py suff        # §4 重要度・十分性・人物別の効用変化の分離
  python analysis/spatial_step2_pw_v2.py sakai       # §5 境南を参考にした近似初期配置・3班4班の構造化と実現例・公開発話からの共有編集
  python analysis/spatial_step2_pw_v2.py all
v0（consensus_w）・R1 / 追加確認（consensus_w1）のコードと保存結果は読むだけで変えない。結果は doc/.../pref_weights/v2/runs/<RUN_ID>/ に置く。
支援側の記録（support/）と評価側だけの記録（evaluator_only/）を分ける。評価側の模擬設定は支援側の計算に渡さない。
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
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ.setdefault("PLAZA_API_DISABLED", "1")

import spatial_step2_pw as PW  # noqa: E402
import spatial_step2_pw_followup as FU  # noqa: E402
import spatial_step2_pw_r1 as R1  # noqa: E402
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import evaluate_w as EW  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import select as SL  # noqa: E402
from plaza_backend.consensus_w.wishset import WishStore  # noqa: E402
from plaza_backend.consensus_w2 import PW2_VERSION  # noqa: E402
from plaza_backend.consensus_w2 import extract2 as X2  # noqa: E402
from plaza_backend.consensus_w2 import geo as G  # noqa: E402
from plaza_backend.consensus_w2 import select2 as S2  # noqa: E402
from plaza_backend.consensus_w2 import wishset2 as W2  # noqa: E402

RUN_ID = "pw-v2-20261214a"
OUT = PW.OUT / "v2"
RUN = OUT / "runs" / RUN_ID
SUP, EVD, POST = RUN / "support", RUN / "evaluator_only", RUN / "posthoc_r1"
ITEMS4 = ("lawn_area", "event_area", "seats", "rest_seats")
G3_ITEMS = FU.G3_ITEMS
_SAVED = {}
_EV2 = {}


def jdump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=_ser), encoding="utf-8")


def _ser(o):
    if hasattr(o, "tolist"):
        return None
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def file_sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def saved(sid):
    if sid not in _SAVED:
        _SAVED[sid] = FU.saved(sid)
    return _SAVED[sid]


def ev2_of(sid):
    if sid not in _EV2:
        S = saved(sid)
        _EV2[sid] = S2.Evaluator2(S["scene"], S["tr"]["normalization"])
    return _EV2[sid]


def feats(c):
    return {k: c["features"][k] for k in ITEMS4}


def row_brief(r):
    return {"rank": r["rank"], "cand_id": r["cand_id"], "geom": r["geom"], "op_unmet": r["op_unmet"], "total": r["total"], "F": r["F"],
            "n_edits": r["n_edits"], "U": {p: v["U"] for p, v in r["per_person"].items()}}


def chosen_reason(sc):
    rows = sc["rows"]
    b = rows[0]
    nxt = next((r for r in rows[1:] if r["cand_id"] not in sc.get("ties", sc.get("tied_at_best_total", []))), None)
    why = []
    if nxt is not None:
        if b["geom"] != nxt["geom"]:
            why.append("幾何違反の有無")
        elif b["op_unmet"] != nxt["op_unmet"]:
            why.append(f"操作目標の未達数（{b['op_unmet']} 対 次点 {nxt['op_unmet']}）")
        elif b["total"] != nxt["total"]:
            why.append(f"F+M（{b['total']} 対 次点 {nxt['total']}）")
        else:
            why.append("同点（編集数・候補順で決定）")
    return {"key": ["geom>0", "op_unmet", "round(F+M,9)", "n_edits", "order"], "decided_by": why,
            "chosen": {k: b[k] for k in ("geom", "op_unmet", "total", "n_edits", "order")},
            "runner_up": None if nxt is None else {"cand_id": nxt["cand_id"], **{k: nxt[k] for k in ("geom", "op_unmet", "total", "n_edits", "order")}}}


# ==================================================================================== §1 R1 の保存応答を通常の処理で照合
def r1_outputs():
    cm = load(R1.EVAL / "call_map.json")
    out = {}
    for c, v in sorted(cm.items()):
        o = load(R1.RUNS / "pw-r1-20261214a" / "support" / "outputs" / f"{c}.json")
        out.setdefault(v["item_key"], []).append({"call": c, "rep": v["rep"], "events": o.get("events")})
    return out


def gold_events(it):
    return [R1.gold_to_llm(e, it["text"]) for e in it["gold"] if not e.get("optional")]


def v0_store(it, events):
    store = WishStore(["G3", "G4"])
    R1.apply_history(store, it["pre"], it["scene"])
    before = {p: R1.snapshot(store, p) for p in ("G3", "G4")}
    classes, evs = [], []
    for e in events:
        ev = dict(R1.to_ev(e, it["text"], it["speaker"], it["key"], it["scene"]), person=it["speaker"])
        evs.append(ev)
        classes.append(store.apply(ev)["class"])
    after = {p: R1.snapshot(store, p) for p in ("G3", "G4")}
    return store, before, after, classes, evs


def v0_normal(it, store):
    """pw-dev-v0 の通常の P002 選択（spatial_step2_pw.ab_scene と同じ関数）: 人物モデル（範囲つき）・操作目標・基準案 P001 を渡す。"""
    sid = R1.SCENE_OF[it["scene"]]
    S = saved(sid)
    ev = SL.Evaluator(S["scene"], S["tr"]["normalization"])
    base = S["by_id"]["C2_000"]
    og = PW.op_goals_active(store, "P001")
    out = {"op_goals_passed": [{"ev_id": g["ev_id"], "person": g["person"], "item": g["target"]["item"],
                                "region_ids": g["target"].get("region_ids"), "region_resolution": g["target"].get("region_resolution")} for g in og],
           "op_goals_not_passed": [{"ev_id": e["ev_id"], "person": q, "reason": f"region_resolution={e['target'].get('region_resolution')}"}
                                   for q, ps in store.p.items() for e in ps.other if e["kind"] == "op_goal" and e not in og]}
    for mode in ("A", "B"):
        pm = PW.support_person_models(store, mode)
        sh = SL.score(ev, S["c2"], pm, None, og, base)
        al = SL.score(ev, S["c2"], {it["speaker"]: pm[it["speaker"]]}, None, [g for g in og if g["person"] == it["speaker"]], base)
        out[mode] = {"person_models": {p: {"weights": m["weights"], "scopes": m["scopes"]} for p, m in pm.items()},
                     "shared": {"chosen": sh["chosen"], "ties": sh["tied_at_best_total"], "top": [row_brief(r) for r in sh["rows"][:8]],
                                "reason": chosen_reason(sh), "persons_scored": sh["persons"]},
                     "alone": {"chosen": al["chosen"], "ties": al["tied_at_best_total"], "reason": chosen_reason(al)}}
    return out


def simplified(it, store):
    """R1 の selection_effect と同じ簡略計算（期待重みだけ。範囲・操作目標・基準案を渡さない）。"""
    sid = R1.SCENE_OF[it["scene"]]
    S = saved(sid)
    ev = SL.Evaluator(S["scene"], S["tr"]["normalization"])
    pms = {p: {"weights": store.expected_weights(p), "scopes": {}} for p in ("G3", "G4")}
    sh = FU.score_rows(ev, S["c2"], pms)
    al = FU.score_rows(ev, S["c2"], {it["speaker"]: pms[it["speaker"]]})
    return {"shared": {"chosen": sh["chosen"], "ties": sh["ties"]}, "alone": {"chosen": al["chosen"], "ties": al["ties"]},
            "inputs": {"weights": {p: m["weights"] for p, m in pms.items()}, "scopes": "{}（渡さない）", "op_goals": "渡さない", "base": "使わない"}}


def v2_path(it, events):
    sid = R1.SCENE_OF[it["scene"]]
    S = saved(sid)
    ev2 = ev2_of(sid)
    geo, regions = ev2.rv.scopes, list(S["scene"].spec["initial"]["regions"])
    base = S["by_id"]["C2_000"]
    bvf = lambda item, sc: ev2.value(base, item, sc)  # noqa: E731
    t2i = R1.text_to_item()
    st = W2.WishStore2(["G3", "G4"])
    for p, t in it["pre"]:
        h = t2i[t]
        for e in gold_events(h):
            st.apply(dict(X2.from_llm(e, t, p, f"h:{h['key']}", "P001", geo, regions, bvf), person=p))
    before = {p: st.snapshot(p) for p in ("G3", "G4")}
    classes, evs = [], []
    for e in events:
        x = dict(X2.from_llm(e, it["text"], it["speaker"], it["key"], "P001", geo, regions, bvf), person=it["speaker"])
        evs.append(x)
        classes.append(st.apply(x)["class"])
    after = {p: st.snapshot(p) for p in ("G3", "G4")}
    og = st.op_goals_active("P001")
    out = {"classes": classes, "events_v2": evs, "before": before, "after": after,
           "op_goals": [{"ev_id": g["ev_id"], "item": g["target"]["item"], "scope": g["target"].get("scope"), "direction": g.get("direction"),
                         "usable": g["usable"]} for g in og]}
    for mode in ("A", "B"):
        pms = {p: st.person_model(p, mode, "P001") for p in ("G3", "G4")}
        sh = S2.score2(ev2, S["c2"], pms, og, base)
        al = S2.score2(ev2, S["c2"], {it["speaker"]: pms[it["speaker"]]}, [g for g in og if g["person"] == it["speaker"]], base)
        out[mode] = {"person_models": {p: {"weights": m["weights"], "subs": m["subs"], "suff": {f"{k[0]}|{k[1]}": v for k, v in m["suff"].items()}}
                                       for p, m in pms.items()},
                     "shared": {"chosen": sh["chosen"], "ties": sh["ties"], "top": [row_brief(r) for r in sh["rows"][:8]], "reason": chosen_reason(sh)},
                     "alone": {"chosen": al["chosen"], "ties": al["ties"], "reason": chosen_reason(al)}}
    return out, st


def phys_and_impact(sid, cid, store_v0=None, truths=True):
    S = saved(sid)
    base, c = S["by_id"]["C2_000"], S["by_id"][cid]
    P1s = SW.State.from_json(base["state"])
    P2, log = SW.apply_edits(S["scene"], P1s, c["ops"])
    f2 = S["scene"].features(P2)
    f2.pop("_masks")
    ev2 = ev2_of(sid)
    reg = {}
    for lab, sc in ev2.rv.scopes.items():
        if sc.get("unresolved") or lab == "外周":
            continue
        reg[lab] = {"seats": ev2.value(c, "seats", {"kind": "geographic", "label": lab}), "event_M1": ev2.value(c, "event_area", {"kind": "geographic", "label": lab}),
                    "seats_P001": ev2.value(base, "seats", {"kind": "geographic", "label": lab}),
                    "event_M1_P001": ev2.value(base, "event_area", {"kind": "geographic", "label": lab})}
    out = {"cand_id": cid, "ops_text": FU.ops_text(c), "applied": all(l["result"] == "applied" for l in log),
           "features_P001": feats(base), "features_after": {k: f2[k] for k in ITEMS4},
           "recomputed_matches_saved": all(f2[k] == c["features"][k] for k in ITEMS4),
           "delta": {k: round(f2[k] - base["features"][k], 4) for k in ITEMS4}, "regional": reg}
    if truths:
        tr = S["truths"]
        out["evaluator_only_simulated_U"] = {"_label": "評価側だけの模擬の真の効用（支援側へは渡していない。説明用）",
                                            "G3:base": {"P001": round(EW.true_utility(base["features"], tr["G3"]), 4),
                                                        "after": round(EW.true_utility(c["features"], tr["G3"]), 4)}}
    return out


def r1recheck():
    t0 = time.time()
    items = {it["key"]: it for it in R1.items_all()}
    outs = r1_outputs()
    per_item, flags, dir_scan = {}, [], []
    for key, it in items.items():
        sid = R1.SCENE_OF[it["scene"]]
        g_store, g_b, g_a, g_cls, g_evs = v0_store(it, gold_events(it))
        g_norm, g_simp = v0_normal(it, g_store), simplified(it, g_store)
        g_v2, _ = v2_path(it, gold_events(it))
        rec = {"key": key, "set": it["set"], "scene": sid, "speaker": it["speaker"], "text": it["text"], "pre": it["pre"], "gold": it["gold"],
               "gold_path": {"classes": g_cls, "after": g_a[it["speaker"]], "v0_normal": g_norm, "simplified": g_simp, "v2": g_v2}, "llm": []}
        for o in outs.get(key, []):
            for e in o["events"] or []:
                if e["kind"] in ("wish", "op_goal"):
                    d, cue = X2.direction_of(e.get("span"))
                    if d != "+":
                        dir_scan.append({"call": o["call"], "key": key, "kind": e["kind"], "span": e.get("span"), "direction_v2": d, "cue": cue,
                                         "v0_conversion": "+（固定）"})
            l_store, l_b, l_a, l_cls, l_evs = v0_store(it, o["events"] or [])
            l_norm, l_simp = v0_normal(it, l_store), simplified(it, l_store)
            l_v2, _ = v2_path(it, o["events"] or [])
            w_same = all(abs(g_a[p]["weights"].get(k, 0) - l_a[p]["weights"].get(k, 0)) <= 1e-9
                         for p in ("G3", "G4") for k in set(g_a[p]["weights"]) | set(l_a[p]["weights"]))
            items_same = all(g_a[p]["items"] == l_a[p]["items"] for p in ("G3", "G4"))
            other_same = all(g_a[p]["other_kinds"] == l_a[p]["other_kinds"] for p in ("G3", "G4"))
            diff = {}
            for path, gp, lp in (("simplified", g_simp, l_simp), ("v0_normal_A", g_norm["A"], l_norm["A"]), ("v0_normal_B", g_norm["B"], l_norm["B"]),
                                 ("v2_A", g_v2["A"], l_v2["A"]), ("v2_B", g_v2["B"], l_v2["B"])):
                for who in ("shared", "alone"):
                    gc, lc = gp[who]["chosen"], lp[who]["chosen"]
                    diff[f"{path}:{who}"] = {"gold": gc, "llm": lc, "changed": gc != lc and lc not in gp[who]["ties"]}
            cause = []
            if not (items_same and w_same):
                cause.append("希望の項目・重み")
            og_g = [(g["item"], g.get("region_ids")) for g in g_norm["op_goals_passed"]]
            og_l = [(g["item"], g.get("region_ids")) for g in l_norm["op_goals_passed"]]
            if og_g != og_l:
                cause.append("操作目標")
            if not other_same:
                cause.append("重みに入らない記録（十分性・受容・未対応など）")
            v2keys = all(g_v2["after"][p]["active_wish_keys"] == l_v2["after"][p]["active_wish_keys"] for p in ("G3", "G4"))
            if not v2keys:
                cause.append("範囲つき希望の鍵（v2）")
            rec["llm"].append({"call": o["call"], "rep": o["rep"], "events": o["events"], "classes_v0": l_cls, "after_v0": l_a[it["speaker"]],
                               "v0_normal": l_norm, "simplified": l_simp, "v2": l_v2, "weights_same": w_same, "items_same": items_same,
                               "other_records_same": other_same, "op_goals_gold": og_g, "op_goals_llm": og_l, "selection_diff": diff,
                               "difference_sources": cause})
            for k2, v in diff.items():
                if v["changed"]:
                    flags.append({"key": key, "call": o["call"], "path": k2, "gold": v["gold"], "llm": v["llm"], "weights_same": w_same,
                                  "difference_sources": cause})
        per_item[key] = rec
    summary = {"n_items": len(per_item), "n_llm_calls": sum(len(r["llm"]) for r in per_item.values()), "flags": flags,
               "flag_counts_by_path": {}, "direction_scan": dir_scan, "elapsed_sec": round(time.time() - t0, 1)}
    for f in flags:
        summary["flag_counts_by_path"][f["path"]] = summary["flag_counts_by_path"].get(f["path"], 0) + 1
    summary["calls_with_any_change"] = sorted({f["call"] for f in flags})
    summary["calls_changed_with_same_weights"] = sorted({f["call"] for f in flags if f["weights_same"]})
    jdump(POST / "r1_normal_path_all.json", per_item)
    jdump(POST / "r1_normal_path_summary.json", summary)
    k02 = k02_record(per_item["K02"])
    jdump(POST / "k02_recheck.json", k02)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("flags",)}, ensure_ascii=False)[:2500])
    print(json.dumps(k02["result_summary"], ensure_ascii=False, indent=1))
    return per_item, summary


def k02_record(rec):
    it = next(x for x in R1.items_all() if x["key"] == "K02")
    sid = rec["scene"]
    S = saved(sid)
    llm = rec["llm"][0]
    tr = S["tr"]
    g_norm, l_norm = rec["gold_path"]["v0_normal"], llm["v0_normal"]
    chosen = {"simplified_gold": rec["gold_path"]["simplified"]["shared"]["chosen"], "simplified_llm": llm["simplified"]["shared"]["chosen"],
              "normal_v0_gold_A": g_norm["A"]["shared"]["chosen"], "normal_v0_gold_B": g_norm["B"]["shared"]["chosen"],
              "normal_v0_llm_A": l_norm["A"]["shared"]["chosen"], "normal_v0_llm_B": l_norm["B"]["shared"]["chosen"],
              "v2_gold_B": rec["gold_path"]["v2"]["B"]["shared"]["chosen"], "v2_llm_B": llm["v2"]["B"]["shared"]["chosen"]}
    impacts = {k: phys_and_impact(sid, v) for k, v in sorted(set((kk, vv) for kk, vv in chosen.items()), key=lambda x: x[0])}
    return {
        "_status": "事後の探索的分析（基準案 P001 と保存済み P002 候補160件を固定）。元の対話時系列の再現・二人の合意形成の結果ではない。R1 の事前採点・正解は変えていない",
        "utterance": it["text"], "call": llm["call"], "speaker": "G3", "scene": sid,
        "timing_and_base": {
            "original_pw_dev_v0": "G3-in-2 は入力段階の発話で、基準は P000（公開初期配置、ベンチ3台＝9席）。この発話は P001 の生成に使われた",
            "r1_sent": "R1 の実LLMへの送信本文は、中立ラベル『案X』・直前の公開発話（G3-in-1）・場面の公開の領域ラベルだけ。P001 の配置や座席数は送っていない",
            "r1_posthoc_and_this_recheck": f"P001（{tr['P001']['cand_id']}、{tr['P001']['ops_text']}、座席 {tr['P001']['features']['seats']}）を基準として保存済み P002 候補 {len(S['c2'])} 件を評価する。"
                                           "P001 は入力段階の4発話（G3-in-1〜3・G4-in-1）をすべて取り込んで選ばれた案で、今回の更新前状態（G3-in-1 だけ・G4 は発話なし）とは時点が異なる",
            "P001_features": tr["P001"]["features"], "P000_seats": 9},
        "pre_state": "G3-in-1 の正解イベント（希望 イベント＠中央、不要 芝生）だけ。G4 の発話なし（G4 の人物モデルは空で、共有の採点は G3 だけ）",
        "gold_events": it["gold"], "llm_events_saved": llm["events"],
        "records": {"gold_v0_after": rec["gold_path"]["after"], "llm_v0_after": llm["after_v0"], "gold_classes": rec["gold_path"]["classes"],
                    "llm_classes": llm["classes_v0"], "gold_v2_after": rec["gold_path"]["v2"]["after"]["G3"], "llm_v2_after": llm["v2"]["after"]["G3"]},
        "input_difference_simplified_vs_normal": {
            "simplified": rec["gold_path"]["simplified"]["inputs"] | {"function": "spatial_step2_pw_r1.selection_effect → followup.score_rows"},
            "normal_v0": {"function": "spatial_step2_pw.support_person_models / op_goals_active → consensus_w.select.score（ab_scene と同じ）",
                          "weights_gold": g_norm["B"]["person_models"], "weights_llm": l_norm["B"]["person_models"],
                          "op_goals_gold": g_norm["op_goals_passed"], "op_goals_llm": l_norm["op_goals_passed"], "base": "C2_000（P001）"}},
        "selection": {"gold_normal_v0_B": g_norm["B"]["shared"], "llm_normal_v0_B": l_norm["B"]["shared"],
                      "gold_v2_B": rec["gold_path"]["v2"]["B"]["shared"], "llm_v2_B": llm["v2"]["B"]["shared"]},
        "chosen": chosen, "impacts": impacts,
        "result_summary": {"chosen": chosen, "difference_sources": llm["difference_sources"],
                           "op_goal_unmet_at_llm_choice": next(r["op_unmet"] for r in l_norm["B"]["shared"]["top"] if r["cand_id"] == chosen["normal_v0_llm_B"])},
        "not_confirmable": ["G4 の反応・受容（G4 は発話なし）", "P000 から対話をやり直したときの P001 の違い（今回は求められていない）",
                            "LLM がこの発話を操作目標と読んだ理由（出力に根拠の説明は無い）", "本人が『今回の操作』と『継続的な希望』のどちらを意図したか"],
    }


# ==================================================================================== §2 範囲つき希望・地理的範囲と用途領域
SEQ_SCOPED = [   # 東西二広場の G4 の開発用の系列（研究者が作った。範囲の追加・再言及・変更・取り下げ・再追加・条件付き・向き・比較の確認用）
    ("q01", "座れる場所が欲しい", "敷地全体の座席（新しい親項目）"),
    ("q02", "東側に座席がほしい", "東側の座席（同じ親項目の範囲の追加）"),
    ("q03", "東側の芝生を広げたい", "ラベル『東』の芝生領域（用途領域の参照）"),
    ("q04", "東側に座席がほしい", "再言及"),
    ("q05", "東側じゃなくて西側に座席がほしい", "範囲の変更（東 → 西）"),
    ("q06", "西側の座席の希望は取り下げます", "範囲を指定した取り下げ（敷地全体の座席は残る）"),
    ("q07", "座れる場所がほしい", "範囲なしの再言及（取り下げた西・置き換えた東を戻さない）"),
    ("q08", "西側に座席がほしい", "取り下げた範囲の明示的な再追加"),
    ("q09", "イベントの日は西側に座席がほしい", "条件付きの希望（日常の評価に入れない）"),
    ("q10", "東側の座席は減らしてほしい", "減らす向き（増加へ変換しない・効用に入れない）"),
    ("q11", "芝生の近くに座席がほしい", "芝生と座席の近接関係（区分4。芝生・座席の二つの希望にしない）"),
    ("q12", "芝生より座席を重視したい", "重要度の比較（親項目どうし）"),
]
SCOPE_DEMO = [   # §2 の6種類の希望と、評価に使う範囲（東西二広場・中央・狭い）
    ("site_seats", "sk_split_path", "seats", None, "広場全体の座席"),
    ("east_seats", "sk_split_path", "seats", {"kind": "geographic", "label": "東"}, "東側の座席"),
    ("west_seats", "sk_split_path", "seats", {"kind": "geographic", "label": "西"}, "西側の座席"),
    ("center_event", "sk_center_limited", "event_area", {"kind": "geographic", "label": "中央"}, "中央のイベント空間（M1）"),
    ("lawn_east_region", "sk_split_path", "lawn_area", {"kind": "use_region", "region_ids": ["R_lawn_e"], "label": "東"}, "指定領域（東の芝生領域）の芝生"),
    ("rest_east", "sk_split_path", "rest_seats", {"kind": "geographic", "label": "東"}, "東側で木の近くにある利用可能な座席"),
]


def regions_diag():
    t0 = time.time()
    out = {"geo_rules": G.RULES, "scopes": {}}
    for sid in ("sk_center_coexist", "sk_center_limited", "sk_split_path"):
        S = saved(sid)
        out["scopes"][sid] = {k: {kk: vv for kk, vv in v.items()} for k, v in G.geo_scopes(S["scene"]).items()}
    # (a) C2_019・C2_020: 従来の4指標で区別できない案を、東側の座席で区別できるか（評価器の動作確認）
    S = saved("sk_split_path")
    ev2 = ev2_of("sk_split_path")
    a = {"_status": "評価器の動作確認。選ばれることや本人の満足を示すものではない", "east_definition": ev2.rv.scopes["東"], "rows": {}}
    for cid in ("C2_000", "C2_019", "C2_020"):
        c = S["by_id"][cid]
        tot, rows = ev2.rv.seats_detail(c, "東")
        a["rows"][cid] = {"ops_text": FU.ops_text(c), "features_v0": feats(c), "east_seats": tot,
                          "west_seats": ev2.value(c, "seats", {"kind": "geographic", "label": "西"}),
                          "east_rest_seats": ev2.value(c, "rest_seats", {"kind": "geographic", "label": "東"}), "benches": rows}
    a["v0_features_identical"] = feats(S["by_id"]["C2_019"]) == feats(S["by_id"]["C2_020"])
    a["expected"] = {"C2_019": 6, "C2_020": 9}
    a["pass"] = a["rows"]["C2_019"]["east_seats"] == 6 and a["rows"]["C2_020"]["east_seats"] == 9 and a["v0_features_identical"]
    out["a_C2_019_020"] = a
    # (b) 6種類の希望の評価値（同じ候補で、範囲を変えると値が変わること）
    demo = {}
    for name, sid, item, sc, label in SCOPE_DEMO:
        Sx = saved(sid)
        e2 = ev2_of(sid)
        ids = ["C2_000", "C2_019", "C2_020", "C2_124", "C2_136", "C2_041", "C2_005"] if sid == "sk_split_path" else ["C2_000", "C2_072", "C2_084", "C2_004", "C2_107", "C2_047"]
        demo[name] = {"label": label, "scene": sid, "item": item, "scope": sc,
                      "values": {cid: e2.value(Sx["by_id"][cid], item, sc) for cid in ids},
                      "site_values": {cid: Sx["by_id"][cid]["features"][item] for cid in ids}}
    out["b_scope_demo"] = demo
    # (c) 中央のイベント空間: 範囲で切り出してから（M1）と、敷地全体の最大成分を先に求めてから（M0）
    cen = {}
    for sid in ("sk_center_coexist", "sk_center_limited", "sk_split_path"):
        Sx = saved(sid)
        e2 = ev2_of(sid)
        sc = e2.rv.scopes["中央"]
        if sc.get("unresolved"):
            cen[sid] = {"unresolved": sc["unresolved"], "basis": sc["basis"], "note": "範囲が決まらないので未確定のまま（敷地全体の値で数え、記録する）"}
            continue
        rows, nd = {}, 0
        for c in Sx["c2"]:
            r = e2.rv.event_in_scope(c, "中央")
            rows[c["cand_id"]] = {"site": c["features"]["event_area"], "M1": r["M1"], "M0": r["M0"]}
            nd += r["M1"] != r["M0"]
        rk1 = sorted(rows, key=lambda k: (-rows[k]["M1"], k))[:5]
        rk0 = sorted(rows, key=lambda k: (-rows[k]["M0"], k))[:5]
        cen[sid] = {"rect": sc["rect"], "basis": sc["basis"], "n_candidates": len(rows), "n_M1_ne_M0": nd,
                    "P001": rows["C2_000"], "top5_by_M1": {k: rows[k] for k in rk1}, "top5_by_M0": {k: rows[k] for k in rk0},
                    "examples": {k: rows[k] for k in ("C2_072", "C2_084", "C2_004", "C2_107") if k in rows},
                    "order_rules": {"M1": "使える面（event_uses から通路・植栽・障害物＋余裕0.5m を除く）→ 範囲で切り出す → 6m 正方形のオープニング → 最大連結成分",
                                    "M0": "使える面 → 6m 正方形のオープニング → 敷地全体の最大連結成分 → 範囲に入るセルの面積",
                                    "seats_rule": "ベンチは敷地内・重なりなし・正面0.6mの余地・通路や芝生の上でない時に利用可能（scene_w.object_checks）"}}
    out["c_center_event"] = cen
    # (d) 希望の更新の系列（範囲の追加・再言及・変更・取り下げ・再追加・条件付き・向き・関係・比較）
    scene = S["scene"]
    X = X2.ScopedExtractor(scene, ev2.rv.scopes)
    st = W2.WishStore2(["G3", "G4"])
    seq = []
    g3_before = json.dumps(st.snapshot("G3"), sort_keys=True, ensure_ascii=False)
    for uid, text, note in SEQ_SCOPED:
        evs = X.extract(text, "G4", uid, "P001")
        res = [st.apply(dict(e, person="G4")) for e in evs]
        snap = st.snapshot("G4")
        seq.append({"uid": uid, "text": text, "note": note,
                    "evidence": [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "scope": (e.get("target") or {}).get("scope"),
                                  "from_scope": (e.get("target") or {}).get("from_scope"), "relation": (e.get("target") or {}).get("relation"),
                                  "direction": e.get("direction"), "cue": e.get("direction_cue"), "evaluability": e.get("evaluability"),
                                  "rule": e.get("rule")} for e in evs],
                    "classes": [r["class"] for r in res], "active_wish_keys": snap["active_wish_keys"], "active_items": snap["active_items"],
                    "statuses": {k: v["status"] for k, v in snap["wishes"].items()}, "expected_weights": snap["expected_weights"],
                    "comparisons": snap["comparisons"]})
    checks = {
        "q05_east_superseded_west_active": seq[4]["statuses"].get("seats|geo:東") == "superseded" and "seats|geo:西" in seq[4]["active_wish_keys"],
        "q06_only_west_withdrawn_site_kept": "seats|site" in seq[5]["active_wish_keys"] and seq[5]["statuses"].get("seats|geo:西") == "withdrawn",
        "q07_old_scopes_not_reused": seq[6]["active_wish_keys"] == ["lawn_area|use:R_lawn_e", "seats|site"],
        "q08_west_re_added": "seats|geo:西" in seq[7]["active_wish_keys"] and seq[7]["classes"] == ["re_added"],
        "q09_conditional_not_active": seq[8]["active_wish_keys"] == seq[7]["active_wish_keys"],
        "q10_decrease_held_not_plus": seq[9]["evidence"][0]["direction"] == "-" and "seats|geo:東" not in seq[9]["active_wish_keys"],
        "q11_relation_held_category4": seq[10]["evidence"][0]["evaluability"]["category"] == 4 and seq[10]["active_wish_keys"] == seq[9]["active_wish_keys"],
        "weights_parent_items_only": set(seq[-1]["expected_weights"]) == {"lawn_area", "seats"},
        "G3_untouched": json.dumps(st.snapshot("G3"), sort_keys=True, ensure_ascii=False) == g3_before,
    }
    out["d_sequence"] = {"steps": seq, "checks": checks, "all_pass": all(checks.values()),
                         "final_wishes": st.snapshot("G4")["wishes"]}
    # (e) 発話から選択・編集までの追跡（少数例）: 範囲の有無だけを変え、他（候補・基準案・重み・集約）は同じ
    out["e_traces"] = scope_traces()
    out["elapsed_sec"] = round(time.time() - t0, 1)
    jdump(SUP / "regions" / "regions_diag.json", out)
    print(json.dumps({"a_pass": a["pass"], "seq_checks": checks, "center": {k: (v.get("n_M1_ne_M0"), v.get("P001")) for k, v in cen.items()},
                      "traces": {k: v["summary"] for k, v in out["e_traces"].items()}}, ensure_ascii=False, indent=1))
    return out


def scope_traces():
    """例1 東西二広場: 入力段階のあと G4『東側にも座って休める場所がほしいです』。例2 中央・狭い: 入力段階だけ（G3-in-1 の『中央』）。
    v0（範囲を使わない）と v2（範囲つき）で、同じ候補・基準案・人物間集約で選ぶ。選んだ編集を Scene に適用して再計算する。"""
    out = {}
    cases = [("split_east_seats_N03_text", "sk_split_path", [("G4", "東側にも座って休める場所がほしいです")]),   # R1 の N03 と同じ文（v0 の規則では抽出されない）
             ("split_east_seats", "sk_split_path", [("G4", "東側にも座れる場所がほしいです")]),            # 規則の語彙に入る言い方（開発用）
             ("limited_center_event", "sk_center_limited", [])]
    for name, sid, extra in cases:
        S = saved(sid)
        ev2 = ev2_of(sid)
        scene = S["scene"]
        base = S["by_id"]["C2_000"]
        X = X2.ScopedExtractor(scene, ev2.rv.scopes)
        st2 = W2.WishStore2(["G3", "G4"])
        st0 = WishStore(["G3", "G4"])
        X0 = PW.EV.Extractor(list(scene.initial_state().regions.values()))
        log = []
        for p, uid, text in PW.INPUT_PHASE + [(p, f"x{i}", t) for i, (p, t) in enumerate(extra)]:
            evs = X.extract(text, p, uid, "P000" if uid.startswith(("G3-in", "G4-in")) else "P001")
            cls = [st2.apply(dict(e, person=p))["class"] for e in evs]
            PW.run_utterance(st0, X0, p, uid, text, "P000" if uid.startswith(("G3-in", "G4-in")) else "P001")
            log.append({"uid": uid, "person": p, "text": text, "classes_v2": cls,
                        "evidence_v2": [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "scope": (e.get("target") or {}).get("scope"),
                                         "direction": e.get("direction"), "evaluability": e.get("evaluability")} for e in evs]})
        pm0 = PW.support_person_models(st0, "B")
        sc0 = SL.score(SL.Evaluator(scene, S["tr"]["normalization"]), S["c2"], pm0, None, PW.op_goals_active(st0, "P001"), base)
        pm2 = {p: st2.person_model(p, "B", "P001") for p in ("G3", "G4")}
        sc2 = S2.score2(ev2, S["c2"], pm2, st2.op_goals_active("P001"), base)
        res = {}
        for nm, sc in (("v0", sc0), ("v2", sc2)):
            cid = sc["chosen"]
            res[nm] = {"chosen": cid, "ties": sc.get("ties", sc.get("tied_at_best_total")), "top": [row_brief(r) for r in sc["rows"][:5]],
                       "applied": phys_and_impact(sid, cid)}
        # 各人の v2 推定効用: P001 と選択案（同じ更新後のモデルで比べる）
        b2 = S2.score2(ev2, [base] + [S["by_id"][res["v0"]["chosen"]], S["by_id"][res["v2"]["chosen"]]], pm2, None, base)
        out[name] = {"scene": sid, "utterances": log, "v2_person_models": {p: {"weights": m["weights"], "subs": m["subs"]} for p, m in pm2.items()},
                     "results": res, "v2_U_same_model": {r["cand_id"]: {p: v["U"] for p, v in r["per_person"].items()} for r in b2["rows"]},
                     "summary": {"v0": res["v0"]["chosen"], "v2": res["v2"]["chosen"], "changed": res["v0"]["chosen"] != res["v2"]["chosen"]}}
    return out


# ==================================================================================== §3 置き場を増やした共通候補
FOCUS = {"V2_lawn_first": "lawn_area", "V3_seats_first": "seats"}
OTHER4 = {"lawn_area": "seats", "seats": "lawn_area"}
SCENES3 = ("sk_center_limited", "sk_split_path", "sk_center_coexist")


def gen_light(scene, base_state, prefix, max_edits=2):
    """consensus_w.candidates.generate と同じ規則・同じ順序（マスクは保持しない＝大きな候補集合でもメモリを使い切らない）。"""
    import itertools
    singles = CA.single_ops(scene, base_state)
    combos = [()]
    n_combo_conflict = 0
    for n in range(1, max_edits + 1):
        for c in itertools.combinations(range(len(singles)), n):
            ops = [singles[i] for i in c]
            if any(CA._conflict(a, b) for a, b in itertools.combinations(ops, 2)):
                n_combo_conflict += 1
                continue
            rv = [o for o in ops if o["op"] == "set_region_variant"]
            if len(rv) > 1 and len({o["id"] for o in rv}) < len(rv):
                n_combo_conflict += 1
                continue
            combos.append(tuple(c))
    out, seen, excl = [], set(), {"duplicate": 0, "geometry": 0, "rejected": 0}
    for c in combos:
        ops = [dict(singles[i]) for i in c]
        ids = CA._next_ids(base_state, sum(1 for o in ops if o["op"] == "add_object"))
        for o in ops:
            if o["op"] == "add_object":
                o["id"] = ids.pop(0)
        st, log = SW.apply_edits(scene, base_state, ops)
        if any(l["result"] != "applied" for l in log):
            excl["rejected"] += 1
            continue
        k = CA.physical_key(st)
        if k in seen:
            excl["duplicate"] += 1
            continue
        seen.add(k)
        if scene.geometry_violations(st):
            excl["geometry"] += 1
            continue
        f = scene.features(st)
        f.pop("_masks", None)
        out.append({"cand_id": f"{prefix}{len(out):05d}", "order": len(out), "base_id": "P001", "ops": ops, "n_edits": len(ops),
                    "state": st.to_json(), "physical_key": k, "features": f})
    meta = {"n_single_ops": len(singles), "single_ops_by_kind": {}, "n_combos_enumerated": len(combos), "n_combo_conflicts": n_combo_conflict,
            "excluded": excl, "n_valid": len(out), "max_edits": max_edits}
    for o in singles:
        meta["single_ops_by_kind"][o["op"]] = meta["single_ops_by_kind"].get(o["op"], 0) + 1
    return out, meta


def tally(c_set, P1, focus, res, extra=None):
    imp = [c for c in c_set if c["features"][focus] > P1[focus] + 1e-9]
    g3k = [c for c in imp if all(c["features"][k] >= P1[k] - 1e-9 for k in G3_ITEMS)]
    g4o = [c for c in imp if c["features"][OTHER4[focus]] >= P1[OTHER4[focus]] - 1e-9]
    both = [c for c in g3k if c["features"][OTHER4[focus]] >= P1[OTHER4[focus]] - 1e-9]
    bind = {}
    for c in imp:
        fails = [k for k in G3_ITEMS if c["features"][k] < P1[k] - 1e-9]
        key = "+".join(fails) if fails else "none"
        bind[key] = bind.get(key, 0) + 1
    near = {}
    for tol in (0.01, 0.05):
        near[f"G3_within_{int(tol * 100)}pct"] = sum(1 for c in imp if all(c["features"][k] >= P1[k] * (1 - tol) - 1e-9 for k in G3_ITEMS))
    st = S2.simultaneous_status(res, [c["cand_id"] for c in g3k])
    return {"focus_improved": len(imp), "and_G3_all_maintained": len(g3k), "and_G4_other_maintained": len(g4o), "and_both": len(both),
            "G3_binding_items_among_focus_improved": bind, "near_miss": near, "status_after_selection": st,
            "simultaneous_ids": [c["cand_id"] for c in g3k][:40], "_g3k": g3k}


def method_e(tr, cond):
    pm = pm_from_saved_v(tr, cond, "B")
    pr = FOCUS[cond]
    w = FU.DEFINITIONS["method_E"]["two_item_weights"]
    pm["G4"]["weights"] = {pr: w["preferred"], OTHER4[pr]: w["over"]}
    return pm


def pm_from_saved_v(tr, cond, mode):
    return FU.pm_from_saved(tr, cond, mode)


def expand():
    from plaza_backend.consensus_w2 import slots as SLT
    t_all = time.time()
    out = {"rule": SLT.RULE, "interpretation": "『既存の3場面・重点6条件』= 3場面 × 重点の明示2条件（V2 芝生重視・V3 座席重視）の6組と解釈した。V1・V4・V5 は重点項目がないので集計の対象外（候補集合は共通）",
           "fixed": ["P001（保存済み C2_000）", "人物内の重み（保存済み A・B と E）", "人物間集約 compromise-v1", "編集費用 λ=1e-4", "編集上限 max_edits=2（場面の権限）",
                     "比較の尺度＝保存済みの v0 の正規化（rest_seats の上限は従来の置き場から計算した値のまま。超えた値は s=1 で切り詰め、件数を記録）"],
           "ops_origin": "この比較の候補の操作はすべて生成器が選んだもの（台本で指定した操作はない）。P001 自体は v0 の入力段階の選択結果で、ここでは固定の基準",
           "scenes": {}}
    for sid in SCENES3:
        t0 = time.time()
        S = saved(sid)
        scene, tr = S["scene"], S["tr"]
        norm = tr["normalization"]
        P1s = SW.State.from_json(S["by_id"]["C2_000"]["state"])
        P1 = S["by_id"]["C2_000"]["features"]
        spec_x, kept, rejected = SLT.expanded_spec(scene)
        scene_x = SW.Scene(spec_x)
        old_re, meta_old = gen_light(scene, P1s, "O_")
        new, meta_new = gen_light(scene_x, P1s, "N_")
        saved_keys = [c["physical_key"] for c in S["c2"]]
        old_keys = [c["physical_key"] for c in old_re]
        new_by_key = {c["physical_key"]: c for c in new}
        contained = [k for k in saved_keys if k in new_by_key]
        feat_same = all(all(new_by_key[c["physical_key"]]["features"][k] == c["features"][k] for k in ITEMS4) for c in S["c2"] if c["physical_key"] in new_by_key)
        norm_x = scene_x.normalization()
        trunc = {k: sum(1 for c in new if c["features"][k] > norm[k]["hi"] + 1e-9) for k in ITEMS4}
        sc_out = {"slots": {"existing": len(scene.spec["slots"]), "added": len(kept), "rejected": len(rejected),
                            "added_by_family": {f: sum(1 for k in kept if k["family"] == f) for f in RULE_FAMILIES},
                            "added_near_tree": sum(1 for k in kept if k["near_tree"]),
                            "rejected_reasons": _count([r["reasons"][0].split(":")[0] for r in rejected]),
                            "added_list": kept, "rejected_list": rejected},
                  "old_regenerated": meta_old, "old_regenerated_equals_saved": old_keys == saved_keys,
                  "expanded": meta_new, "containment": {"saved_old": len(saved_keys), "contained_in_expanded": len(contained),
                                                       "all_contained": len(contained) == len(saved_keys), "features_identical_for_contained": feat_same},
                  "scale": {"fixed_norm_used": norm, "expanded_scene_norm_not_used": norm_x,
                            "n_expanded_above_fixed_hi": trunc,
                            "note": "rest_seats の上限は置き場の数に依存する（rest_slots_x_capacity）。比較では保存済みの上限に固定し、超えた候補は s=1 に切り詰めた"},
                  "conditions": {}}
        ev_old = SL.Evaluator(scene, norm)
        ev_new = SL.Evaluator(scene_x, norm)
        P1x = next(c for c in new if c["physical_key"] == S["by_id"]["C2_000"]["physical_key"])
        for cond, focus in FOCUS.items():
            row = {"focus": focus, "modes": {}}
            for mode in ("A", "B", "E"):
                pm = method_e(tr, cond) if mode == "E" else pm_from_saved_v(tr, cond, mode)
                r = {"weights": {p: m["weights"] for p, m in pm.items()}}
                for tag, cs, ev in (("old", S["c2"], ev_old), ("expanded", new, ev_new)):
                    sh = FU.score_rows(ev, cs, pm)
                    al = FU.score_rows(ev, cs, {"G4": pm["G4"]})
                    g3 = FU.score_rows(ev, cs, {"G3": pm["G3"]})
                    by = {c["cand_id"]: c for c in cs}
                    tl = tally(cs, P1, focus, sh)
                    g3k = tl.pop("_g3k")
                    ch = by[sh["chosen"]]
                    rec = {"n": len(cs), "tally": tl, "shared": {"chosen": sh["chosen"], "ties": sh["ties"][:10], "n_ties": len(sh["ties"]),
                                                                "ops_text": FU.ops_text(ch), "features": feats(ch), "delta_vs_P001": {k: round(ch["features"][k] - P1[k], 4) for k in ITEMS4},
                                                                "U": {p: v["U"] for p, v in sh["by_id"][sh["chosen"]]["per_person"].items()},
                                                                "rank_in_G4_only": al["rank"][sh["chosen"]], "rank_in_G3_only": g3["rank"][sh["chosen"]]},
                           "G4_only": {"chosen": al["chosen"], "ops_text": FU.ops_text(by[al["chosen"]]), "features": feats(by[al["chosen"]]),
                                       "rank_in_shared": sh["rank"][al["chosen"]]},
                           "G3_only": {"chosen": g3["chosen"], "rank_in_shared": sh["rank"][g3["chosen"]]}}
                    if g3k:
                        bb = min(g3k, key=lambda c: sh["rank"][c["cand_id"]])
                        rec["best_simultaneous"] = {"cand_id": bb["cand_id"], "ops_text": FU.ops_text(bb), "features": feats(bb),
                                                    "rank_shared": sh["rank"][bb["cand_id"]], "rank_G4_only": al["rank"][bb["cand_id"]],
                                                    "rank_G3_only": g3["rank"][bb["cand_id"]],
                                                    "U": {p: v["U"] for p, v in sh["by_id"][bb["cand_id"]]["per_person"].items()},
                                                    "dF_vs_chosen": round(sh["by_id"][bb["cand_id"]]["total"] - sh["by_id"][sh["chosen"]]["total"], 9)}
                    if tag == "expanded":
                        rec["chosen_is_new_layout"] = sh["chosen"] in {c["cand_id"] for c in new if c["physical_key"] not in set(saved_keys)}
                        rec["evaluator_only_simulated_U"] = {"_label": "評価側だけの模擬効用（支援側の計算には使っていない）",
                                                             "G3": round(EW.true_utility(ch["features"], S["truths"]["G3"]), 4),
                                                             "G4": {t["truth_id"]: round(EW.true_utility(ch["features"], t), 4) for t in S["truths"]["G4"][cond]},
                                                             "P001": {"G3": round(EW.true_utility(P1, S["truths"]["G3"]), 4),
                                                                      "G4": {t["truth_id"]: round(EW.true_utility(P1, t), 4) for t in S["truths"]["G4"][cond]}}}
                    r[tag] = rec
                row["modes"][mode] = r
            # 敷地全体 vs 範囲指定（G3 の『中央はイベントに…』を範囲 中央 で数える。東西二広場は 中央 が未確定 → 敷地全体で数え記録）
            pm = pm_from_saved_v(tr, cond, "B")
            sc_res = {}
            for tag, cs, scn in (("old", S["c2"], scene), ("expanded", new, scene_x)):
                e2 = S2.Evaluator2(scn, norm)
                pms_site = {p: {"weights": m["weights"], "subs": {}, "suff": {}} for p, m in pm.items()}
                pms_sc = copy.deepcopy(pms_site)
                pms_sc["G3"]["subs"] = {"event_area": [{"wish_id": "G3:event_area@geo:中央", "scope": {"kind": "geographic", "label": "中央"}, "scope_key": "geo:中央"}]}
                cs_eval = cs if len(cs) <= 20000 else None
                if cs_eval is None:
                    sc_res[tag] = {"skipped": f"候補 {len(cs)} 件。範囲つきイベント空間の計算が重いので、この組は数えない（理由を記録）"}
                    continue
                a = S2.score2(e2, cs_eval, pms_site, None, P1x if tag == "expanded" else S["by_id"]["C2_000"])
                b = S2.score2(e2, cs_eval, pms_sc, None, P1x if tag == "expanded" else S["by_id"]["C2_000"])
                fb = any(d.get("site_fallback") for d in b["by_id"][b["chosen"]]["per_person"]["G3"]["detail"].get("event_area", []))
                by = {c["cand_id"]: c for c in cs_eval}
                sc_res[tag] = {"site": {"chosen": a["chosen"], "ops_text": FU.ops_text(by[a["chosen"]]), "n_ties": len(a["ties"])},
                               "scoped_center": {"chosen": b["chosen"], "ops_text": FU.ops_text(by[b["chosen"]]), "n_ties": len(b["ties"]), "site_fallback": fb,
                                                 "center_event_M1": e2.value(by[b["chosen"]], "event_area", {"kind": "geographic", "label": "中央"})},
                               "changed": a["chosen"] != b["chosen"], "clipped": e2.clipped}
            row["site_vs_scoped_B"] = sc_res
            # 十分性あり・なし（G4 の『芝生は今くらいの広さで十分』を P001 の値で。V3・B）
            if cond == "V3_seats_first":
                sf = {}
                for tag, cs, ev in (("old", S["c2"], ev_old), ("expanded", new, ev_new)):
                    off = FU.score_rows(ev, cs, pm)
                    on = FU.score_rows(ev, cs, pm, suff={("G4", "lawn_area"): P1["lawn_area"]})
                    by = {c["cand_id"]: c for c in cs}
                    sf[tag] = {"off": {"chosen": off["chosen"], "ops_text": FU.ops_text(by[off["chosen"]]), "features": feats(by[off["chosen"]])},
                               "on": {"chosen": on["chosen"], "ops_text": FU.ops_text(by[on["chosen"]]), "features": feats(by[on["chosen"]])},
                               "changed": off["chosen"] != on["chosen"]}
                row["sufficiency_on_off_B"] = sf
            sc_out["conditions"][cond] = row
        sc_out["cause_analysis"] = cause_analysis(sid, S, scene, scene_x, P1s, P1, kept)
        sc_out["elapsed_sec"] = round(time.time() - t0, 1)
        out["scenes"][sid] = sc_out
        print(sid, "slots+", len(kept), "old", len(S["c2"]), "regen==saved", old_keys == saved_keys, "new", len(new), "contained", len(contained) == len(saved_keys),
              "trunc", trunc, round(time.time() - t0, 1), "s", flush=True)
        for cond, row in sc_out["conditions"].items():
            for m in ("A", "B", "E"):
                r = row["modes"][m]
                print("  ", cond, m, "old", r["old"]["shared"]["chosen"], r["old"]["tally"]["and_G3_all_maintained"], r["old"]["tally"]["status_after_selection"]["status"],
                      "| new", r["expanded"]["shared"]["chosen"], r["expanded"]["shared"]["ops_text"], r["expanded"]["tally"]["focus_improved"],
                      r["expanded"]["tally"]["and_G3_all_maintained"], r["expanded"]["tally"]["status_after_selection"]["status"],
                      (r["expanded"].get("best_simultaneous") or {}).get("rank_shared"), flush=True)
    out["elapsed_sec"] = round(time.time() - t_all, 1)
    jdump(SUP / "expand" / "expand_summary.json", out)
    return out


RULE_FAMILIES = ("E1", "E2", "E3")


def notched_rect(rect, notches):
    """矩形から、辺に接する矩形の切り欠きを除いた多角形（辺に接しない切り欠き・角にかかる切り欠きは表せないので返さない）。"""
    x0, z0, x1, z1 = rect
    side = {"S": [], "E": [], "N": [], "W": []}
    skipped = []
    for n in notches:
        a0, b0, a1, b1 = max(n[0], x0), max(n[1], z0), min(n[2], x1), min(n[3], z1)
        if a0 >= a1 or b0 >= b1:
            continue
        gaps = {"W": a0 - x0, "E": x1 - a1, "S": b0 - z0, "N": z1 - b1}
        if min(gaps.values()) > 1e-9:          # 辺から 1.0 m 以内の切り欠きは、その辺まで延ばす（細い芝生の帯を残さない一般規則）
            sd = min(gaps, key=gaps.get)
            if gaps[sd] <= 1.0:
                a0, a1, b0, b1 = (x0 if sd == "W" else a0), (x1 if sd == "E" else a1), (z0 if sd == "S" else b0), (z1 if sd == "N" else b1)
        t = [s for s, ok in (("S", b0 <= z0 + 1e-9), ("N", b1 >= z1 - 1e-9), ("W", a0 <= x0 + 1e-9), ("E", a1 >= x1 - 1e-9)) if ok]
        if len(t) != 1:
            skipped.append({"notch": n, "touches": t})
            continue
        side[t[0]].append((a0, b0, a1, b1))
    pts = [(x0, z0)]
    for a0, b0, a1, b1 in sorted(side["S"]):
        pts += [(a0, z0), (a0, b1), (a1, b1), (a1, z0)]
    pts.append((x1, z0))
    for a0, b0, a1, b1 in sorted(side["E"], key=lambda n: n[1]):
        pts += [(x1, b0), (a0, b0), (a0, b1), (x1, b1)]
    pts.append((x1, z1))
    for a0, b0, a1, b1 in sorted(side["N"], key=lambda n: -n[0]):
        pts += [(a1, z1), (a1, b0), (a0, b0), (a0, z1)]
    pts.append((x0, z1))
    for a0, b0, a1, b1 in sorted(side["W"], key=lambda n: -n[1]):
        pts += [(x0, b1), (a1, b1), (a1, b0), (x0, b0)]
    return {"type": "polygon", "pts": [[round(x, 3), round(z, 3)] for x, z in pts]}, skipped


def partial_lawn_spec(scene):
    """芝生の部分的な形の小さな別条件（§3 の原因分析で芝生の形の制限が直接関係した場合だけ）。
    規則: 各芝生領域の最大の形の候補（large）から、公開の置き場すべてのベンチの外形＋正面の余地＋障害物の余裕の外接矩形を切り欠いた形
    『large_slotsafe』を形の候補に1つ加える（P001・希望・評価結果を見ない。置き場は従来のまま）。"""
    spec = copy.deepcopy(scene.spec)
    st = scene.st
    pad = st["obstacle_clearance_m"]
    info = []
    for r in spec["initial"]["regions"]:
        if r["use"] != "lawn" or "large" not in (r.get("variants") or {}):
            continue
        lg = r["variants"]["large"]
        if lg["type"] != "rect":
            continue
        notches = []
        for s in spec["slots"]:
            o = {"id": "p", "type": "bench", "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}
            poly = SW.object_poly(o, pad)[0] + SW.front_zone_poly(o, st["front_clear_m"] + pad)
            xs, zs = [p[0] for p in poly], [p[1] for p in poly]
            notches.append((min(xs), min(zs), max(xs), max(zs)))
        shp, skipped = notched_rect((lg["x0"], lg["z0"], lg["x1"], lg["z1"]), notches)
        r["variants"]["large_slotsafe"] = shp
        for rr in spec["initial"]["regions"]:
            if rr["id"] == r["id"]:
                rr["variants"]["large_slotsafe"] = shp
        info.append({"region": r["id"], "area_large": SW.shape_area(lg), "area_large_slotsafe": round(SW.shape_area(shp), 3), "skipped_notches": skipped,
                     "n_vertices": len(shp["pts"])})
    return spec, info


def expand_lawn():
    t0 = time.time()
    out = {"_status": "§3 の小さな別条件（芝生の部分的な形）。置き場・P001・重み・集約・尺度・編集上限は従来のまま。形の候補を1つ加えただけ",
           "reason_added": "原因分析: 中央・狭いでは large への切り替えで P001 のベンチ5台がすべて利用不可、東西二広場では各芝生で2台が利用不可。"
                           "最大3編集でも芝生の改善と G3 の3項目の維持を両立する候補は0（12/14 追加確認）。中央・両立しうるは芝生が既に最大で対象外",
           "scenes": {}}
    for sid in ("sk_center_limited", "sk_split_path"):
        S = saved(sid)
        scene, tr = S["scene"], S["tr"]
        norm = tr["normalization"]
        spec_p, info = partial_lawn_spec(scene)
        scene_p = SW.Scene(spec_p)
        P1s = SW.State.from_json(S["by_id"]["C2_000"]["state"])
        for it in info:      # 基準案の領域にも同じ形の候補を加える（現在の形は変えない）
            P1s.regions[it["region"]]["variants"]["large_slotsafe"] = copy.deepcopy(
                next(r for r in spec_p["initial"]["regions"] if r["id"] == it["region"])["variants"]["large_slotsafe"])
        P1 = S["by_id"]["C2_000"]["features"]
        cands, meta = gen_light(scene_p, P1s, "L_")
        keys = {c["physical_key"] for c in cands}
        ev = SL.Evaluator(scene_p, norm)
        trunc = {k: sum(1 for c in cands if c["features"][k] > norm[k]["hi"] + 1e-9) for k in ITEMS4}
        res = {"variant_info": info, "meta": meta, "contains_saved_old": all(c["physical_key"] in keys for c in S["c2"]), "n_above_fixed_hi": trunc, "conditions": {}}
        for cond, focus in FOCUS.items():
            row = {}
            for mode in ("A", "B", "E"):
                pm = method_e(tr, cond) if mode == "E" else pm_from_saved_v(tr, cond, mode)
                sh = FU.score_rows(ev, cands, pm)
                al = FU.score_rows(ev, cands, {"G4": pm["G4"]})
                tl = tally(cands, P1, focus, sh)
                g3k = tl.pop("_g3k")
                by = {c["cand_id"]: c for c in cands}
                ch = by[sh["chosen"]]
                r = {"tally": tl, "shared": {"chosen": sh["chosen"], "ops_text": FU.ops_text(ch), "features": feats(ch), "n_ties": len(sh["ties"]),
                                             "U": {p: v["U"] for p, v in sh["by_id"][sh["chosen"]]["per_person"].items()}},
                     "G4_only": {"chosen": al["chosen"], "ops_text": FU.ops_text(by[al["chosen"]]), "features": feats(by[al["chosen"]]), "rank_in_shared": sh["rank"][al["chosen"]]}}
                if g3k:
                    bb = min(g3k, key=lambda c: sh["rank"][c["cand_id"]])
                    r["best_simultaneous"] = {"cand_id": bb["cand_id"], "ops_text": FU.ops_text(bb), "features": feats(bb), "rank_shared": sh["rank"][bb["cand_id"]],
                                              "rank_G4_only": al["rank"][bb["cand_id"]], "dF_vs_chosen": round(sh["by_id"][bb["cand_id"]]["total"] - sh["by_id"][sh["chosen"]]["total"], 9),
                                              "U": {p: v["U"] for p, v in sh["by_id"][bb["cand_id"]]["per_person"].items()},
                                              "evaluator_only_true_U": {"G3": round(EW.true_utility(bb["features"], S["truths"]["G3"]), 4),
                                                                        "G4": {t["truth_id"]: round(EW.true_utility(bb["features"], t), 4) for t in S["truths"]["G4"][cond]}}}
                row[mode] = r
            res["conditions"][cond] = row
        out["scenes"][sid] = res
        for cond, row in res["conditions"].items():
            for m, r in row.items():
                print(sid, cond, m, len(cands), r["shared"]["chosen"], r["shared"]["ops_text"], r["tally"]["focus_improved"], r["tally"]["and_G3_all_maintained"],
                      r["tally"]["status_after_selection"]["status"], (r.get("best_simultaneous") or {}).get("ops_text"), (r.get("best_simultaneous") or {}).get("rank_shared"),
                      "G4only", r["G4_only"]["ops_text"], flush=True)
        print(info)
    out["elapsed_sec"] = round(time.time() - t0, 1)
    jdump(SUP / "expand" / "partial_lawn_condition.json", out)
    return out


def _count(xs):
    d = {}
    for x in xs:
        d[x] = d.get(x, 0) + 1
    return d


def cause_analysis(sid, S, scene, scene_x, P1s, P1, kept):
    """候補不足の原因の切り分け（重点 6 条件の旧候補について）。"""
    norm = S["tr"]["normalization"]
    chk = scene.object_checks(P1s)
    occupied = {o.get("slot") for o in P1s.objects.values() if o.get("slot")}
    free = [s for s in scene.spec["slots"] if s["id"] not in occupied]
    free_status = []
    for s in free:
        probe = {"id": "probe", "type": "bench", "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}
        tmp = SW.State(list(P1s.objects.values()) + [probe], list(P1s.regions.values()))
        c = scene.object_checks(tmp)["probe"]
        free_status.append({"slot": s["id"], "available_now": c["available"], "near_tree": c["near_tree"], "reasons": c["reasons"]})
    lawn_regs = [r for r in P1s.regions.values() if r["use"] == "lawn"]
    lawn_info = []
    for r in lawn_regs:
        vs = r.get("variants") or {}
        lawn_info.append({"id": r["id"], "current_variant": r.get("variant"), "variants": {k: SW.shape_area(v) for k, v in vs.items()},
                          "current_area": SW.shape_area(r["shape"]), "max_area": max([SW.shape_area(v) for v in vs.values()] or [SW.shape_area(r["shape"])])})
    benches_on_larger_lawn = []
    for r in lawn_regs:
        for v, shp in (r.get("variants") or {}).items():
            if SW.shape_area(shp) <= SW.shape_area(r["shape"]) + 1e-9:
                continue
            st, log = SW.apply_edits(scene, P1s, [{"op": "set_region_variant", "id": r["id"], "variant": v}])
            ck = scene.object_checks(st)
            lost = [oid for oid, c in ck.items() if chk[oid]["available"] and not c["available"]]
            f = scene.features(st)
            f.pop("_masks", None)
            benches_on_larger_lawn.append({"region": r["id"], "variant": v, "benches_made_unavailable": lost,
                                           "delta": {k: round(f[k] - P1[k], 4) for k in ITEMS4}})
    return {
        "already_at_max": {k: {"P001": P1[k], "fixed_hi": norm[k]["hi"], "at_hi": P1[k] >= norm[k]["hi"] - 1e-9} for k in ITEMS4},
        "P001_benches": {oid: {"available": c["available"], "near_tree": c["near_tree"], "slot": P1s.objects[oid].get("slot"), "reasons": c["reasons"]}
                         for oid, c in chk.items()},
        "free_slots_at_P001": free_status,
        "n_free_slots_available": sum(1 for f in free_status if f["available_now"]),
        "n_free_slots_near_tree_available": sum(1 for f in free_status if f["available_now"] and f["near_tree"]),
        "front_or_orientation_blocked_free_slots": [f["slot"] for f in free_status if any("front" in r for r in f["reasons"])],
        "lawn_regions": lawn_info, "larger_lawn_variant_effects": benches_on_larger_lawn,
        "added_slots_near_tree": sum(1 for k in kept if k["near_tree"]),
        "edit_cap": {"max_edits": scene.spec["edit_permission"]["per_proposal"]["max_edits"], "max_edits_3_reused": "runs/pw-followup-20261214a/diag_D_edit_extension.json"},
    }


# ==================================================================================== §4 重要度・十分性・人物別の効用変化
DEF_SUFF = {
    "version": "pw-v2-suff-defs-v1",
    "fixed_at_note": "2026-12-14。§4 の計算の前に保存（§1〜§3 の結果は既に見ている。十分性の条件・対照の模擬条件は §1〜§3 の結果に合わせて選んでいない）",
    "scenes": ["sk_center_limited", "sk_split_path"],
    "base": "P001（保存済み C2_000）。候補は保存済み P002（変更しない）",
    "persons": "G3・G4 とも入力段階の4発話のあと、下の1巡目の発話だけを加える（v0 の規則抽出器＋十分性の規則 consensus_w1.sufficiency）",
    "rule": "suff-cap-v1（γ=0。基準量 b までは元の s、b を超える分の追加利益だけ 0。重み・優先関係・操作目標は変えない）",
    "conditions": {
        "S0_none": {},
        "S1_G4_suff": {"G4": "座席は今の数で十分です"},
        "S2_both_suff": {"G4": "座席は今の数で十分です", "G3": "座席は今の数で十分です"},
        "S3_G4_suff_G3_add_wish": {"G4": "座席は今の数で十分です", "G3": "座れる場所をもっと増やしたいです"},
        "S3op_G4_suff_G3_add_op_goal": {"G4": "座席は今の数で十分です", "G3": "次の案では座れる場所を増やしてください"},
    },
    "concurrent_change_check": "各条件で、優先関係（比較）・操作目標・有効な希望集合・重みが S0 と比べて変わったかを記録する。S3op は操作目標が同時に加わる対照（十分性だけの効果と混ぜない）",
    "evaluator_control": {"id": "G3:seats_need21", "label": "増席が評価上も必要な模擬条件（評価側だけ・任意）",
                          "rule": "G3 の模擬の真の選好の座席の飽和目標を 15 → 21 に変える（重み・他の曲線は同じ）。元の模擬選好 G3:base は保持し、別条件として並べる",
                          "support_side": "支援側の推定・候補・選択には渡さない（同じ選択結果を二つの模擬選好で採点するだけ）"},
    "not_inferred_from_sufficiency": ["重要度の低下", "撤去の許可", "絶対上限", "永久の不要", "基準未満の許容"],
    "delta_u": "同じ更新後のモデルで、編集前（P001）と編集後の配置を比べる。配置を固定して重みだけ変えた差と、重みを固定して配置を変えた差を分ける",
    "trace_pair": {"scene": "sk_split_path", "ids": ["C2_124", "C2_005"], "condition": "V3_seats_first"},
}


def store_after(sid, extra):
    """入力段階 + 1巡目の発話（人物ごと）。v0 の規則抽出器と十分性の規則。"""
    S = saved(sid)
    scene = S["scene"]
    P1 = S["by_id"]["C2_000"]["features"]
    X = PW.EV.Extractor(list(scene.initial_state().regions.values()))
    st = WishStore(["G3", "G4"])
    for person, uid, t in PW.INPUT_PHASE:
        PW.run_utterance(st, X, person, uid, t, "P000")
    suff, evlog = {}, []
    for person in ("G4", "G3"):
        text = extra.get(person)
        if not text:
            continue
        sv = FU.SU.extract(text, person, f"{person}-r1", "P001", P1)
        rest = text
        for e in sv:
            if e["kind"] == "sufficiency":
                rest = rest.replace(e["span"] + "。", "").replace(e["span"], "")
                suff[(person, e["target"]["item"])] = e["base_value"]
        rest = rest.strip("。 ")
        v0e = []
        if rest:
            v0e, _ = PW.run_utterance(st, X, person, f"{person}-r1", rest, "P001")
        evlog.append({"person": person, "text": text, "sufficiency": [{"item": e["target"]["item"], "base_value": e["base_value"], "span": e["span"]} for e in sv if e["kind"] == "sufficiency"],
                      "other_evidence": [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "rule": e.get("rule")} for e in v0e]})
    return st, suff, evlog


def item_changes(f, P1, items=ITEMS4):
    return {k: ("improve" if f[k] > P1[k] + 1e-9 else "worsen" if f[k] < P1[k] - 1e-9 else "maintain") for k in items}


def suff_check():
    t0 = time.time()
    defs_path = OUT / "protocol" / "definitions_pw_v2_suff.json"
    jdump(defs_path, DEF_SUFF)
    out = {"definitions": str(defs_path.relative_to(PW.ROOT)), "definitions_sha256": file_sha(defs_path), "scenes": {}}
    for sid in DEF_SUFF["scenes"]:
        S = saved(sid)
        ev = SL.Evaluator(S["scene"], S["tr"]["normalization"])
        P1 = S["by_id"]["C2_000"]["features"]
        base = S["by_id"]["C2_000"]
        tr3 = S["truths"]["G3"]
        tr3c = copy.deepcopy(tr3)
        tr3c["truth_id"] = "G3:seats_need21"
        tr3c["curves"]["seats"]["target"] = 21
        res, ref = {}, None
        for cname, extra in DEF_SUFF["conditions"].items():
            st, suff, evlog = store_after(sid, extra)
            og = PW.op_goals_active(st, "P001")
            snap = {p: R1.snapshot(st, p) for p in ("G3", "G4")}
            sig = {"comparisons": {p: snap[p]["comparisons"] for p in snap}, "op_goals": [(g["person"], g["target"]["item"]) for g in og],
                   "items": {p: snap[p]["items"] for p in snap}, "weights_B": {p: snap[p]["weights"] for p in snap}}
            if ref is None:
                ref = sig
            conc = {k: sig[k] != ref[k] for k in sig}
            mc = {}
            for mode in ("A", "B"):
                pm = PW.support_person_models(st, mode)
                pm_site = {p: {"weights": m["weights"], "scopes": {}} for p, m in pm.items()}
                if og:
                    sel = SL.score(SL.Evaluator(S["scene"], S["tr"]["normalization"]), S["c2"], pm, None, og, base)
                    off = sel
                    chosen_on = None
                    note = "操作目標あり: consensus_w.select.score（十分性の上限は v0 の採点に無いので、この条件は十分性なしの選択だけ）"
                    rows_on = None
                else:
                    off = FU.score_rows(ev, S["c2"], pm_site)
                    rows_on = FU.score_rows(ev, S["c2"], pm_site, suff=suff, gamma=0.0) if suff else off
                    note = None
                sel_on = rows_on if rows_on is not None else off
                rec = {"weights": {p: m["weights"] for p, m in pm.items()}, "note": note, "variants": {}}
                for vn, sc in (("suff_off", off), ("suff_on", sel_on)):
                    cid = sc["chosen"]
                    c = S["by_id"][cid]
                    P2, _ = SW.apply_edits(S["scene"], SW.State.from_json(base["state"]), c["ops"])
                    f2 = S["scene"].features(P2)
                    f2.pop("_masks")
                    rec["variants"][vn] = {
                        "chosen": cid, "ties": (sc.get("ties") or sc.get("tied_at_best_total"))[:8], "ops_text": FU.ops_text(c),
                        "features_recomputed": {k: f2[k] for k in ITEMS4}, "matches_stored": all(f2[k] == c["features"][k] for k in ITEMS4),
                        "changes_vs_P001": item_changes(f2, P1),
                        "focus_G4": {k: item_changes(f2, P1)[k] for k in ("lawn_area", "seats")},
                        "G3_items": {k: item_changes(f2, P1)[k] for k in G3_ITEMS},
                        "U_est": {p: v["U"] for p, v in sc["by_id"][cid]["per_person"].items()},
                        "below_sufficiency_base": {f"{p}:{it}": f2[it] < bv - 1e-9 for (p, it), bv in suff.items()},
                        "evaluator_only": {"_label": "評価側だけの模擬効用（支援側の計算に使っていない）",
                                           "G3:base": round(EW.true_utility(f2, tr3), 4), "G3:seats_need21": round(EW.true_utility(f2, tr3c), 4),
                                           "P001": {"G3:base": round(EW.true_utility(P1, tr3), 4), "G3:seats_need21": round(EW.true_utility(P1, tr3c), 4)},
                                           "G4_V1": {t["truth_id"]: round(EW.true_utility(f2, t), 4) for t in S["truths"]["G4"]["V1_no_priority"]}},
                        "explicit_tolerance": "なし（この条件の発話に許容の表明はない）", "actual_acceptance": "なし（実対話をしていない）"}
                # 評価側の対照: 座席を増やす候補のうち、G3:seats_need21 で最良のもの（支援側は知らない）
                best_ctrl = max(S["c2"], key=lambda c: (round(EW.true_utility(c["features"], tr3c), 9), -c["order"]))
                rec["evaluator_control_best"] = {"cand_id": best_ctrl["cand_id"], "ops_text": FU.ops_text(best_ctrl), "features": feats(best_ctrl),
                                                 "G3:seats_need21": round(EW.true_utility(best_ctrl["features"], tr3c), 4)}
                rec["changed_by_sufficiency"] = rec["variants"]["suff_off"]["chosen"] != rec["variants"]["suff_on"]["chosen"]
                mc[mode] = rec
            res[cname] = {"utterances": extra, "evidence": evlog, "suff_base": {f"{p}:{k}": v for (p, k), v in suff.items()},
                          "op_goals": sig["op_goals"], "concurrent_changes_vs_S0": conc, "modes": mc}
        out["scenes"][sid] = res
    out["delta_u"] = delta_u_trace()
    out["importance_sequence"] = importance_sequence()
    out["elapsed_sec"] = round(time.time() - t0, 1)
    jdump(SUP / "suff" / "suff_importance.json", out)
    for sid, res in out["scenes"].items():
        for cn, r in res.items():
            print(sid, cn, {m: (r["modes"][m]["variants"]["suff_off"]["chosen"], r["modes"][m]["variants"]["suff_on"]["chosen"]) for m in "AB"},
                  "conc", {k: v for k, v in r["concurrent_changes_vs_S0"].items() if v})
    print(json.dumps(out["delta_u"]["summary"], ensure_ascii=False, indent=1))
    return out


def delta_u_trace():
    sid = "sk_split_path"
    S = saved(sid)
    tr = S["tr"]
    ev = SL.Evaluator(S["scene"], tr["normalization"])
    P1c = S["by_id"]["C2_000"]
    ids = ["C2_000", "C2_124", "C2_005"]
    pmA, pmB = FU.pm_from_saved(tr, "V3_seats_first", "A"), FU.pm_from_saved(tr, "V3_seats_first", "B")
    pmE = method_e(tr, "V3_seats_first")
    def U(pm, cid, p):
        r = FU.score_rows(ev, [S["by_id"][cid]], {p: pm[p]})
        return r["by_id"][cid]["per_person"][p]
    rows = {}
    for cid in ids:
        c = S["by_id"][cid]
        rows[cid] = {"ops_text": FU.ops_text(c), "features": feats(c), "changes_vs_P001": item_changes(c["features"], P1c["features"]),
                     "s_and_U": {m: {p: U(pm, cid, p) for p in ("G3", "G4")} for m, pm in (("A", pmA), ("B", pmB), ("E", pmE))}}
    dec = {}
    for p in ("G3", "G4"):
        dec[p] = {
            "layout_fixed_weights_change_B_minus_A": {cid: round(rows[cid]["s_and_U"]["B"][p]["U"] - rows[cid]["s_and_U"]["A"][p]["U"], 6) for cid in ids},
            "weights_fixed_layout_change": {m: {f"{cid}_minus_P001": round(rows[cid]["s_and_U"][m][p]["U"] - rows["C2_000"]["s_and_U"][m][p]["U"], 6) for cid in ids[1:]}
                                            for m in ("A", "B", "E")},
            "C2_005_minus_C2_124": {m: round(rows["C2_005"]["s_and_U"][m][p]["U"] - rows["C2_124"]["s_and_U"][m][p]["U"], 6) for m in ("A", "B", "E")}}
    sh = {m: FU.score_rows(ev, S["c2"], pm) for m, pm in (("A", pmA), ("B", pmB), ("E", pmE))}
    g4 = {m: FU.score_rows(ev, S["c2"], {"G4": pm["G4"]}) for m, pm in (("A", pmA), ("B", pmB), ("E", pmE))}
    P1 = P1c["features"]
    sim = [c for c in S["c2"] if c["features"]["seats"] > P1["seats"] + 1e-9 and all(c["features"][k] >= P1[k] - 1e-9 for k in G3_ITEMS)]
    controls = {}
    for m in ("A", "B", "E"):
        r = sh[m]
        best_sim = min(sim, key=lambda c: r["rank"][c["cand_id"]]) if sim else None
        g4best = g4[m]["chosen"]
        min_g3_loss = min(S["c2"], key=lambda c: (-r["by_id"][c["cand_id"]]["per_person"]["G3"]["U"], r["rank"][c["cand_id"]]))
        max_g4 = max(S["c2"], key=lambda c: (r["by_id"][c["cand_id"]]["per_person"]["G4"]["U"], -r["rank"][c["cand_id"]]))
        def brief(cid):
            rr = r["by_id"][cid]
            c = S["by_id"][cid]
            return {"cand_id": cid, "ops_text": FU.ops_text(c), "rank_shared": rr["rank"], "total": rr["total"], "U": {p: v["U"] for p, v in rr["per_person"].items()},
                    "dU_vs_P001": {p: round(v["U"] - r["by_id"]["C2_000"]["per_person"][p]["U"], 6) for p, v in rr["per_person"].items()},
                    "changes_vs_P001": item_changes(c["features"], P1),
                    "evaluator_only_true_U": {"G3": round(EW.true_utility(c["features"], S["truths"]["G3"]), 4),
                                              "G4": {t["truth_id"]: round(EW.true_utility(c["features"], t), 4) for t in S["truths"]["G4"]["V3_seats_first"]}}}
        controls[m] = {"chosen_shared": brief(r["chosen"]), "best_among_simultaneous": brief(best_sim["cand_id"]) if best_sim else None,
                       "G4_only_choice": brief(g4best), "max_G3_U": brief(min_g3_loss["cand_id"]), "max_G4_U": brief(max_g4["cand_id"]),
                       "n_simultaneous": len(sim),
                       "legacy_metric_all_others_non_worsening": "G3 の3項目すべてが P001 以上（従来指標。必須制約にしていない）"}
    summary = {m: {"chosen": controls[m]["chosen_shared"]["cand_id"], "best_simultaneous": (controls[m]["best_among_simultaneous"] or {}).get("cand_id"),
                   "best_simultaneous_rank": (controls[m]["best_among_simultaneous"] or {}).get("rank_shared"),
                   "dU_C2_005_minus_C2_124": {p: dec[p]["C2_005_minus_C2_124"][m] for p in ("G3", "G4")}} for m in ("A", "B", "E")}
    return {"scene": sid, "condition": "V3_seats_first", "rows": rows, "decomposition": dec, "controls": controls, "summary": summary,
            "note": "推定効用は支援側の人物モデル（A 等重み・B 発話更新・E 固定順位）。評価側の模擬効用は別欄。平均効用最大化と平均改善量最大化は同じ順位なので別方式にしない"}


def importance_sequence():
    """新しい希望を加えた時の事前分布・既存比較の再適用・反復・矛盾・取り下げ・再追加（v0 の WishStore と E 固定順位の対照）。"""
    S = saved("sk_split_path")
    X = PW.EV.Extractor(list(S["scene"].initial_state().regions.values()))
    st = WishStore(["G3", "G4"])
    seq = [("G4", "芝生も座れる場所も欲しい"), ("G4", "座席を増やすことより芝生を広くすることを重視したい"),
           ("G4", "座席を増やすことより芝生を広くすることを重視したい"), ("G4", "イベントに使える広さもほしい"),
           ("G4", "芝生を広くすることより座席を増やすことを重視したい"), ("G4", "芝生の希望は取り下げます"), ("G4", "やっぱり芝生も欲しい")]
    out = []
    for i, (p, t) in enumerate(seq):
        evs, _ = PW.run_utterance(st, X, p, f"q{i}", t, "P001")
        snap = R1.snapshot(st, p)
        det = st.posterior_detail(p)
        out.append({"uid": f"q{i}", "text": t, "evidence": [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "comparison": e.get("comparison"), "rule": e.get("rule")} for e in evs],
                    "items": snap["items"], "weights_B": snap["weights"], "comparisons": snap["comparisons"],
                    "posterior": {k: v for k, v in det.items() if k in ("n_hypotheses", "applied", "set_aside", "expected")}})
    return {"steps": out, "note": "新しい項目の追加・取り下げで仮説空間を作り直し、有効な比較を掛け直す（v0）。E は比較の線形拡大ごとの順位重みの平均（学習しない）"}


# ==================================================================================== §5 境南の近似環境
SAKAI_SCRIPT = {
    "version": "pw-v2-sakai-script-v1",
    "fixed_at_note": "2026-12-14。抽出器の語彙に入るかだけを事前に確かめ（選択は走らせていない）、その後この台本を固定した。結果を見て変えない",
    "status": "研究者が3班・4班を参考に書いた開発用の公開発話（本人役の実際の発話ではない）",
    "round0": [("G3", "G3-s1", "中央はイベントに使える広い空間にしたいです。芝生でなくてもかまいません"),
               ("G3", "G3-s2", "ベンチを増やして、座れる場所を増やしたいです"),
               ("G4", "G4-s1", "芝生を広くしたいです"),
               ("G4", "G4-s2", "座れる場所もほしいです")],
    "round1": [("G3", "G3-c1", "西側にも木の近くで休める場所がほしいです"),
               ("G4", "G4-c1", "座席を増やすことより芝生を広くすることを重視したい")],
    "mode": "B（発話更新の期待重み）。比較用に A も記録",
    "max_edits": 2,
}


def sakai_support(scene, private_for_evaluator_only=None):
    """支援側の処理（公開の場面・公開発話だけ）。引数の私的設定はここでは使わない（評価側へそのまま返すだけ）。"""
    from plaza_backend.consensus_w2 import sakaiminami as SK  # noqa: F401
    ev2 = S2.Evaluator2(scene, scene.normalization())
    X = X2.ScopedExtractor(scene, ev2.rv.scopes)
    st = W2.WishStore2(["G3", "G4"])
    rec = {"rounds": []}
    state = scene.initial_state()
    base_id = "P000"
    base_c = None
    for rname, n_next in (("round0", "P001"), ("round1", "P002")):
        ulog = []
        for p, uid, text in SAKAI_SCRIPT[rname]:
            evs = X.extract(text, p, uid, base_id)
            cls = [st.apply(dict(e, person=p))["class"] for e in evs]
            ulog.append({"person": p, "uid": uid, "text": text, "classes": cls,
                         "evidence": [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "scope": (e.get("target") or {}).get("scope"),
                                       "direction": e.get("direction"), "evaluability": e.get("evaluability")} for e in evs]})
        cands, meta = gen_light(scene, state, f"{n_next}_", SAKAI_SCRIPT["max_edits"])
        base_c = next(c for c in cands if c["n_edits"] == 0)
        og = st.op_goals_active(base_id)
        res = {}
        for mode in ("A", "B"):
            pms = {p: st.person_model(p, mode, base_id) for p in ("G3", "G4")}
            r = S2.score2(ev2, cands, pms, og, base_c)
            res[mode] = {"chosen": r["chosen"], "ties": r["ties"][:10], "n_ties": len(r["ties"]),
                         "top": [row_brief(x) for x in r["rows"][:5]], "weights": {p: m["weights"] for p, m in pms.items()},
                         "subs": {p: m["subs"] for p, m in pms.items()}}
        by = {c["cand_id"]: c for c in cands}
        ch = by[res["B"]["chosen"]]
        new_state, alog = SW.apply_edits(scene, state, ch["ops"])
        f = scene.features(new_state)
        f.pop("_masks", None)
        regional = {lab: {"seats": ev2.value(ch, "seats", {"kind": "geographic", "label": lab}),
                          "rest_seats": ev2.value(ch, "rest_seats", {"kind": "geographic", "label": lab})} for lab in ("東", "西", "北", "南")}
        regional["中央"] = {"event_M1": ev2.value(ch, "event_area", {"kind": "geographic", "label": "中央"})}
        rec["rounds"].append({"round": rname, "base": base_id, "next": n_next, "utterances": ulog,
                              "wish_snapshots": {p: st.snapshot(p) for p in ("G3", "G4")}, "op_goals": og,
                              "candidates": {"n": len(cands), "meta": meta, "set_hash": CA.candidate_set_hash(cands)},
                              "selection": res, "chosen_ops": ch["ops"], "chosen_ops_text": FU.ops_text(ch), "apply_log": alog,
                              "features_after": {k: f[k] for k in ITEMS4 + ("bench_count",)}, "recomputed_matches": all(f[k] == ch["features"][k] for k in ITEMS4),
                              "regional_after": regional, "state_after": new_state.to_json()})
        state, base_id = new_state, n_next
    return rec


def _support_fingerprint(rec):
    keep = []
    for r in rec["rounds"]:
        keep.append({"utterances": r["utterances"], "wish": r["wish_snapshots"], "cands": r["candidates"]["set_hash"],
                     "sel": {m: r["selection"][m]["chosen"] for m in ("A", "B")}, "ops": r["chosen_ops"], "state": r["state_after"]})
    return hashlib.sha256(json.dumps(keep, sort_keys=True, ensure_ascii=False, default=_ser).encode("utf-8")).hexdigest()


def sakai():
    from plaza_backend.consensus_w2 import sakaiminami as SK
    from plaza_backend.consensus_w2 import sakaiminami_private as SKP
    t0 = time.time()
    scene = SK.scene()
    d_sup, d_ev = SUP / "sakai", EVD / "sakai"
    # ① 保存・読込・再設定
    st0 = scene.initial_state()
    SK.save_state(st0, d_sup / "initial_state.json")
    st1 = SK.load_state(d_sup / "initial_state.json")
    st2 = SK.reset()
    f0 = scene.features(st0)
    f0.pop("_masks", None)
    io = {"save_load_same": CA.physical_key(st0) == CA.physical_key(st1), "reset_same": CA.physical_key(st0) == CA.physical_key(st2),
          "spec_hash": scene.spec_hash(), "n_trees": sum(1 for o in st0.objects.values() if o["type"] == "tree"), "n_slots": len(scene.spec["slots"]),
          "features_initial": {k: f0[k] for k in ITEMS4 + ("bench_count",)}, "normalization": scene.normalization(),
          "geo_scopes": {k: {kk: vv for kk, vv in v.items()} for k, v in G.geo_scopes(scene).items()}}
    jdump(d_sup / "scene_public.json", {"spec": scene.public_view(), "io_check": io})
    jdump(OUT / "protocol" / "sakai_script_pw_v2.json", SAKAI_SCRIPT)
    # ② ③ 構造化と実現例（本人役・評価側だけ）
    ev2 = S2.Evaluator2(scene, scene.normalization())
    reals = {}
    for g in ("group3", "group4"):
        r = SKP.realization(scene, g)
        cand = {"cand_id": f"REAL_{g}", "state": r["state"], "features": r["features"], "physical_key": f"REAL_{g}"}
        r["regional"] = {"rest_seats@西": ev2.value(cand, "rest_seats", {"kind": "geographic", "label": "西"}),
                         "rest_seats@東": ev2.value(cand, "rest_seats", {"kind": "geographic", "label": "東"}),
                         "seats@南": ev2.value(cand, "seats", {"kind": "geographic", "label": "南"}),
                         "event_M1@中央": ev2.value(cand, "event_area", {"kind": "geographic", "label": "中央"})}
        reals[g] = r
    jdump(d_ev / "structured_and_realizations.json", {"_label": "本人役・評価側だけ（支援側へ渡さない）", "source": SKP.SOURCE_NOTE,
                                                      "correspondence_4groups": SKP.CORRESPONDENCE, "structured": SKP.STRUCTURED, "realizations": reals})
    # ④ 公開発話だけの共有案（私的設定を二通りに変えても支援側が同じか）
    runs, fps = {}, {}
    for ps in ("PS_a", "PS_b"):
        rec = sakai_support(scene, private_for_evaluator_only=SKP.PRIVATE_SETTINGS[ps])
        runs[ps] = rec
        fps[ps] = _support_fingerprint(rec)
    inv = {"fingerprints": fps, "identical": fps["PS_a"] == fps["PS_b"],
           "what_is_compared": "公開発話の抽出・人物別希望の状態・候補集合のハッシュ・A/B の選択・適用した編集・編集後の配置（2巡）"}
    sup_rec = runs["PS_a"]
    jdump(d_sup / "pipeline_support.json", {"script": SAKAI_SCRIPT, "record": sup_rec, "private_swap_invariance": inv})
    # 評価側: 模擬設定ごとの採点（支援側に戻さない）
    evals = {}
    states = {"P000": st0.to_json()} | {r["next"]: r["state_after"] for r in sup_rec["rounds"]}
    for ps in ("PS_a", "PS_b"):
        pv = SKP.PRIVATE_SETTINGS[ps]
        evals[ps] = {}
        for pid, sj in states.items():
            stt = SW.State.from_json(sj)
            f = scene.features(stt)
            f.pop("_masks", None)
            evals[ps][pid] = {p: round(EW.true_utility(f, pv[p]), 4) for p in ("G3", "G4")}
    cover = {}
    for g, r in reals.items():
        cover[g] = {"realization_features": r["features"], "realization_regional": r["regional"], "unsupported": r["unsupported"],
                    "P002_features": sup_rec["rounds"][-1]["features_after"], "P002_regional": sup_rec["rounds"][-1]["regional_after"]}
    jdump(d_ev / "evaluation.json", {"_label": "評価側だけ（支援側に戻さない）", "simulated_U": evals, "coverage_vs_realization": cover,
                                     "not_concluded": ["本人役の満足・受容", "合意形成の有効性", "境南の実際の住民の選好"]})
    out = {"io": io, "invariance": inv, "rounds": [{"next": r["next"], "chosen_B": r["selection"]["B"]["chosen"], "chosen_A": r["selection"]["A"]["chosen"],
                                                   "ops": r["chosen_ops_text"], "features": r["features_after"], "n_cands": r["candidates"]["n"],
                                                   "classes": [u["classes"] for u in r["utterances"]]} for r in sup_rec["rounds"]],
           "realizations": {g: {"features": r["features"], "regional": r["regional"], "n_hand": len(r["hand_placed"]), "geom": r["geometry_violations"]} for g, r in reals.items()},
           "simulated_U": evals, "elapsed_sec": round(time.time() - t0, 1)}
    print(json.dumps(out, ensure_ascii=False, indent=1, default=_ser)[:4000])
    return out


# ==================================================================================== main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["r1recheck", "regions", "expand", "expand_lawn", "suff", "sakai", "all"])
    a = ap.parse_args()
    if a.cmd in ("r1recheck", "all"):
        r1recheck()
    if a.cmd in ("regions", "all"):
        regions_diag()
    if a.cmd in ("expand", "all"):
        expand()
    if a.cmd in ("expand_lawn", "all"):
        expand_lawn()
    if a.cmd in ("suff", "all"):
        suff_check()
    if a.cmd in ("sakai", "all"):
        sakai()


if __name__ == "__main__":
    main()
