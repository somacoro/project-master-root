"""pw-dev-v9 担当 S: 地表の種類別のまとまった利用可能面積の無送信の確認（新規の研究 API は使わない。送信 0 回）。

  contrasts … 幾何の人工対照（機構の動作確認）: 一体／分断／幅不足／地表なし／芝生と舗装の重なり／範囲で切る／地表が不明／障害物
  shapes    … 境南の近似の公開の初期配置で、中央の芝生の形だけを 5 種に替え、既存の event_area と地表別の値を並べる（条件 E0・EP_center）
  mechanism … 4 班型（芝生）と 5 班型（舗装のまとまり）の希望を、記録 → 評価 → 選択の経路で区別できるかの機構確認（人工イベント R3、追加の解釈 R2、既存の構造化項目 R1）
  weights   … 項目の追加による重みの再正規化と、比較の証拠による更新の区別
  materials … 資料の照合の記録（班別の図・説明 JSON・既存の対応表。ローカルで読んだ内容）。班の資料の内容を含むので evaluator_only/ に置く
  figure    … 5 種の芝生の形の地表の図（E0 の土、EP_center の硬質舗装）
条件は protocol/prereg_v9.json の D8_surface と protocol/prereg_v9_surface.json（計算の前に保存）。
出力: doc/research/spatial_consensus/step2_v2/pref_weights/v9/runs/pw-v9-20261219a/surface/。v8 以前の保存先には書かない。旧版のコードは変えない。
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
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.setdefault("PW_V7_SCRATCH", "/private/tmp/claude-501/s/285078672794/scratchpad/v8_work")
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw_v7 as V7  # noqa: E402  （R2 の保存記録の読み込み・候補集合・文脈を再利用する。v7 の出力先には書かない）
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import scenes_pw as SP  # noqa: E402
from plaza_backend.consensus_w2.geo import geo_scopes  # noqa: E402
from plaza_backend.consensus_w2.wishset2 import scope_key  # noqa: E402
from plaza_backend.consensus_w3 import select3 as S3  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w5 import select5 as S5  # noqa: E402
from plaza_backend.consensus_w5.eventlog5 import EventLog5  # noqa: E402
from plaza_backend.consensus_w6 import convert6 as C6  # noqa: E402
from plaza_backend.consensus_w6.records6 import RecordStore6  # noqa: E402
from plaza_backend.consensus_w7.fast7 import FastEnvScene  # noqa: E402
from plaza_backend.consensus_w9 import surface9 as SF  # noqa: E402

sys.argv = _ARGV
R = V7.R
OUT9 = V7.PW.OUT / "v9"
RUN_ID = "pw-v9-20261219a"
RUN = OUT9 / "runs" / RUN_ID / "surface"
FIG = OUT9 / "report" / "figures"
MODES = ("A", "B", "E")
jdump, load, sha_obj = V7.jdump, V7.load, V7.sha_obj
SHAPES5 = ("none", "small", "mid", "large", "octagon")
SHAPE_JA = {"none": "なし", "small": "小", "mid": "中", "large": "大", "octagon": "八角形", "large_slotsafe": "大（置き場を避ける部分形）"}


def prereg_sha():
    return {"prereg_v9": (OUT9 / "protocol" / "prereg_v9.sha256").read_text(encoding="utf-8").split()[0],
            "prereg_v9_surface": (OUT9 / "protocol" / "prereg_v9_surface.sha256").read_text(encoding="utf-8").split()[0]}


# ==================================================================================== 幾何の人工対照
def box_spec(regions, objects=()):
    """人工の小さな場面（24 m × 12 m）。地面は用途 paving・地表の注記なし（不明）。"""
    W, H = 24.0, 12.0
    base = [{"id": "R_ground", "use": "paving", "labels": [], "shape": SP._rect(0, 0, W, H)}]
    s = {"scene_id": "surface_contrast_box", "title": "地表の対照用の人工の場面", "purpose": "地表別の面積の幾何計算の確認（人工対照）",
         "source": {"kind": "researcher_artificial", "note": "研究者が作った人工の場面。実在の場所・班の図は使っていない"},
         "site": {"width_m": W, "depth_m": H, "landmarks": [], "entries": [], "axes": "x 東・z 北（m）"},
         "initial": {"regions": base + list(regions), "objects": list(objects)}, "slots": [],
         "edit_permission": copy.deepcopy(SP.PERMISSION_COMMON), "settings": copy.deepcopy(SP.SETTINGS_COMMON)}
    s["settings"]["excluded_uses"] = ["outside", "facility"]
    return s


def _paved(rid, x0, z0, x1, z1):
    return {"id": rid, "use": "paving", "labels": ["硬質舗装（人工）"], "surface": "paved", "shape": SP._rect(x0, z0, x1, z1)}


CONTRASTS = {
    "C1_contiguous": {"regions": [_paved("R_p1", 2, 3, 14, 9)], "expected": {"surf_paved.usable": 72.0, "surf_paved.raw_total": 72.0}},
    "C2_split_same_total": {"regions": [_paved("R_p1", 2, 3, 8, 9), _paved("R_p2", 10, 3, 16, 9)], "expected": {"surf_paved.usable": 36.0, "surf_paved.raw_total": 72.0}},
    "C3_too_narrow": {"regions": [_paved("R_p1", 2, 4, 20, 8)], "expected": {"surf_paved.usable": 0.0, "surf_paved.raw_total": 72.0}},
    "C4_surface_absent": {"regions": [], "expected": {"surf_paved.usable": 0.0, "surf_paved.raw_total": 0.0, "surf_paved.absent": True}},
    "C5_lawn_over_paved": {"regions": [_paved("R_p1", 2, 3, 14, 9), {"id": "R_lawn", "use": "lawn", "labels": [], "shape": SP._rect(8, 3, 14, 9)}],
                           "expected": {"surf_paved.usable": 36.0, "surf_lawn.usable": 36.0, "raw_lawn_plus_raw_paved": 72.0}},
    "C6_scope_cut": {"regions": [_paved("R_p1", 6, 3, 18, 9)], "expected": {"surf_paved.usable": 72.0, "surf_paved@東.usable": 36.0, "surf_paved@西.usable": 36.0}},
    "C7_unknown": {"regions": [], "expected": {"surf_unknown.usable": 288.0, "surf_paved.usable": 0.0, "surf_soil.usable": 0.0}},
    "C8_obstacle": {"regions": [_paved("R_p1", 2, 3, 14, 9)], "objects": [SP._tree(1, 8.0, 6.0)], "expected": {"surf_paved.usable": "<72"}},
}


def contrast_values(name):
    c = CONTRASTS[name]
    scene = EnvScene(box_spec(c["regions"], c.get("objects", ())))
    model = SF.SurfaceModel(scene, scopes=geo_scopes(scene))
    st = scene.initial_state()
    got = {}
    for item, surfs in SF.SURFACE_ITEMS.items():
        a = model.area(st, surfs)
        got[f"{item}.usable"], got[f"{item}.raw_total"], got[f"{item}.absent"] = a["usable"], a["raw_total"], a["absent"]
    for lab in ("東", "西"):
        a = model.area(st, ("paved",), lab)
        got[f"surf_paved@{lab}.usable"] = a["usable"]
    got["raw_lawn_plus_raw_paved"] = round(got["surf_lawn.raw_total"] + got["surf_paved.raw_total"], 4)
    f = scene.features(st)
    got["event_area_existing"] = f["event_area"]
    got["lawn_area_existing"] = f["lawn_area"]
    return got, model.describe(st)


def cmd_contrasts(a):
    rows, ok_all = [], True
    for name, c in CONTRASTS.items():
        got, desc = contrast_values(name)
        checks = {}
        for k, v in c["expected"].items():
            checks[k] = {"expected": v, "got": got[k], "ok": (got[k] < 72.0) if v == "<72" else (got[k] == v)}
        checks["surf_any == event_area（既存）"] = {"expected": got["event_area_existing"], "got": got["surf_any.usable"], "ok": got["surf_any.usable"] == got["event_area_existing"]}
        ok = all(x["ok"] for x in checks.values())
        ok_all &= ok
        rows.append({"case": name, "regions": [{k: r.get(k) for k in ("id", "use", "surface", "shape")} for r in c["regions"]], "objects": c.get("objects", []), "checks": checks, "all_ok": ok, "values": got,
                     "surface_of_regions": [{k: r[k] for k in ("id", "use", "surface", "surface_source", "layer")} for r in desc["regions"]]})
    out = {"version": "pw-v9-surface-contrasts-v1", "kind": "人工対照（機構の動作確認）", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0,
           "scene": "人工の小さな場面（24 m × 12 m、木なし。地面は用途 paving・地表の注記なし）", "min_width_m": 6.0, "all_ok": ok_all, "n_cases": len(rows), "n_ok": sum(1 for r in rows if r["all_ok"]), "cases": rows}
    jdump(RUN / "contrasts.json", out)
    print(json.dumps({"contrasts_all_ok": ok_all, "by_case": {r["case"]: r["all_ok"] for r in rows}}, ensure_ascii=False))
    return out


# ==================================================================================== 境南の近似: 条件 E0 と EP_center
def sakai_context(did="r1A", k=0):
    cx = V7.context_at(did, k)
    return cx


def models_for(cx):
    scene, ev = cx["scene"], cx["ev"]
    scopes = ev.rv.scopes
    x0, z0, x1, z1 = scopes["中央"]["rect"]
    overlay = SF.paved_overlay("A_paved_center", SP._rect(x0, z0, x1, z1),
                               "人工の環境条件 EP_center: 地理的範囲『中央』（芝生の形の候補の外接矩形）を硬質舗装とする。研究者の設定で、班の図・説明 JSON・市の資料に基づく現況ではない")
    m0 = SF.SurfaceModel(scene, scopes=scopes)
    mp = SF.SurfaceModel(scene, overlays=[overlay], scopes=scopes)
    return {"E0": m0, "EP_center": mp}, overlay


def cmd_shapes(a):
    cx = sakai_context()
    scene, ev = cx["scene"], cx["ev"]
    models, overlay = models_for(cx)
    st0 = scene.initial_state()
    lawn = next(r for r in st0.regions.values() if r["use"] == "lawn")
    variants = [v for v in SHAPES5 if v in (lawn.get("variants") or {})]
    rows = []
    for v in variants:
        st, log = SW.apply_edits(scene, st0, [{"op": "set_region_variant", "id": lawn["id"], "variant": v}]) if v != lawn.get("variant") else (st0, [])
        f = scene.features(st)
        f.pop("_masks", None)
        cand = {"cand_id": f"shape_{v}", "state": st.to_json(), "features": f, "physical_key": CA.physical_key(st)}
        row = {"variant": v, "variant_ja": SHAPE_JA[v], "applied": all(x["result"] == "applied" for x in log) if log else True,
               "existing": {"lawn_area": f["lawn_area"], "lawn_total_m2": f["lawn_total_m2"], "event_area_site": f["event_area"],
                            "event_area_center_M1": ev.rv.value(cand, "event_area", {"kind": "geographic", "label": "中央"}), "seats": f["seats"]},
               "conditions": {}}
        for cname, m in models.items():
            row["conditions"][cname] = m.table(st, (None, "中央"))
        row["surf_any_equals_event_area"] = {c: row["conditions"][c]["site"]["surf_any"]["usable"] == f["event_area"] for c in models}
        rows.append(row)
    out = {"version": "pw-v9-surface-shapes-v1", "kind": "同じ配置での定義の比較（公開の初期配置。ベンチ 0 台）", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0,
           "scene_id": scene.id, "spec_hash": scene.spec_hash(), "center_scope_rect": list(ev.rv.scopes["中央"]["rect"]), "center_scope_basis": ev.rv.scopes["中央"]["basis"],
           "surface_setup": {c: m.describe(st0) for c, m in models.items()}, "normalization_hi_event_area": ev.norm["event_area"]["hi"], "rows": rows,
           "event_area_same_for_all_shapes": len({r["existing"]["event_area_site"] for r in rows}) == 1,
           "note": "E0 は既存の環境のまま（R_ground＝土の注記）。EP_center は人工の環境条件（中央を硬質舗装とする層を足す。配置と既存の 4 項目の値は変わらない）"}
    jdump(RUN / "shape_table.json", out)
    print(json.dumps({"event_area_same_for_all_shapes": out["event_area_same_for_all_shapes"],
                      "rows": [{"v": r["variant"], "lawn": r["existing"]["lawn_area"], "ev": r["existing"]["event_area_site"], "evC": r["existing"]["event_area_center_M1"],
                                "E0_soil": r["conditions"]["E0"]["site"]["surf_soil"]["usable"], "E0_soilC": r["conditions"]["E0"]["中央"]["surf_soil"]["usable"],
                                "E0_lawnC": r["conditions"]["E0"]["中央"]["surf_lawn"]["usable"], "EP_pavedC": r["conditions"]["EP_center"]["中央"]["surf_paved"]["usable"],
                                "EP_paved_raw": r["conditions"]["EP_center"]["中央"]["surf_paved"]["raw_total"], "EP_soil": r["conditions"]["EP_center"]["site"]["surf_soil"]["usable"]} for r in rows]}, ensure_ascii=False))
    return out


# ==================================================================================== 4 班型 × 5 班型の機構確認
PERSONS_M = ["H4", "H5"]
UTT = {"H4": "中央に広い芝生の広場がほしいです", "H5": "中央に、催しに使える広くて平らな舗装の広場がほしいです"}
TIME_POINTS = (("T0", "r1A", 0), ("T1", "r2B", 2))


def _mock_item(type_, span, item, label, direction="+"):
    it = copy.deepcopy(I3.EMPTY)
    it.pop("evidence_id", None)
    it.pop("note", None)
    it.update(type=type_, span=span, item=item, scope={"type": "label", "labels": [label], "logic": None, "text": None}, direction=direction, persistence="persistent")
    return it


def _r1_events(cx, person, base_id):
    """R1: 既存の I′ の出力仕様で表せる構造化項目だけの模擬の抽出出力（実LLM ではない）を、既存の検証と変換（v6）に通す。"""
    text = UTT[person]
    item = "lawn_area" if person == "H4" else "event_area"
    uu = {"utterance_id": f"{person}-s01", "person": person, "text": text, "base_proposal_id": base_id}
    res = C6.interpret6({"evidence": [_mock_item("wish", text, item, "中央")]}, uu, cx["X"], cx["vocab"], cx["order"], source_label=f"{I3.IPRIME3_VERSION}(iprime_mock)")
    for ev in res["events"]:
        ev["acquired_by"] = "R1_structured（模擬の抽出出力）"
    return uu, res


def build_store(cx, base_id, scheme):
    """方式ごとの人物別の記録。戻り値: store、適用したイベントの要約。"""
    e = R.env()
    Store = SF.surface_store_class(RecordStore6)
    store = Store(PERSONS_M, e["settings"].get("store"))
    log = EventLog5()
    applied = []
    for p in PERSONS_M:
        uu, res = _r1_events(cx, p, base_id)
        evs = res["events"]
        route = "R1_structured"
        if p == "H5" and scheme in ("Sb_R2",):
            new = []
            for ev in evs:
                ev2, reading = SF.retarget_event_surface(ev)
                new.append(ev2)
            evs, route = new, "R2_added_rule"
        elif p == "H5" and scheme in ("Sb_R3", "Sc", "Sd"):
            surf = "surf_soil" if scheme == "Sd" else "surf_paved"
            new = []
            for ev in evs:
                if ev.get("kind") == "wish":
                    ev = copy.deepcopy(ev)
                    ev["target"] = dict(ev["target"], item=surf)
                    ev["acquired_by"] = "R3_artificial"
                    ev["rule"] = "artificial"
                    ev["extractor"] = "pw-v9-surface-artificial"
                    ev["evaluability"] = {"category": 2, "reason": f"地表別の項目 {surf}（開発版の評価）"}
                new.append(ev)
            evs, route = new, "R3_artificial"
        rows, _ = log.confirm5(uu, evs, "iprime_mock", I3.IPRIME3_VERSION, Store.version, res["validation"])
        cls, changes = [], []
        for r in rows:
            cls.append(store.apply_event(r)["class"])
            cl = store.change_log[-1]
            changes.append({"event_id": cl.get("event_id"), "source": cl.get("source"), "class": cl.get("class"), "changed": cl.get("changed"), "others_changed": cl.get("others_changed")})
        applied.append({"person": p, "utterance_id": uu["utterance_id"], "text": uu["text"], "base_proposal_id": base_id, "route": route, "validation_rejected": len(res["validation"]["rejected"]),
                        "events": [{"kind": ev["kind"], "item": (ev.get("target") or {}).get("item"), "scope_key": scope_key((ev.get("target") or {}).get("scope")),
                                    "direction": ev.get("direction"), "valid": (ev.get("valid") or {}).get("scope"), "acquired_by": ev.get("acquired_by"), "retargeted_from": ev.get("retargeted_from"),
                                    "surface_reading": ev.get("surface_reading")} for ev in evs], "classes": cls, "changes_before_after": changes})
    return store, applied


SCHEMES = {"Sa": ("E0", "H4＝lawn_area@中央、H5＝event_area@中央（R1。既存の項目だけ）"),
           "Sb_R2": ("EP_center", "H5 を R2（根拠部分の地表の語）で surf_paved@中央 に付け替え。条件 EP_center"),
           "Sb_R3": ("EP_center", "H5 に surf_paved@中央 を R3（人工イベント）で与える。条件 EP_center"),
           "Sc": ("E0", "H5＝surf_paved@中央 を条件 E0 で評価（硬質舗装が存在しない）"),
           "Sd": ("E0", "参考: H5＝surf_soil@中央 を条件 E0 で評価")}


def _variant_of(cand):
    r = next((r for r in cand["state"]["regions"] if r["use"] == "lawn"), None)
    return (r or {}).get("variant")


def _row_view(row, cand, ev, pms):
    per = {}
    for p, v in row["per_person"].items():
        per[p] = {"U": v["U"], "s": v["s"], "w": v["w"], "values": {k: [{"scope": d.get("scope_key"), "value": d.get("value"), "s": d.get("s")} for d in ds] for k, ds in v["detail"].items()}}
    return {"cand_id": row["cand_id"], "rank": row["rank"], "n_edits": row["n_edits"], "ops_text": V7.P6.P3.ops_text(cand["ops"]) if cand["ops"] else "（変更なし）", "lawn_variant": _variant_of(cand),
            "features": {f: cand["features"][f] for f in V7.FEATS}, "F": row["F"], "M": row["M"], "total": row["total"], "op_unmet": row["op_unmet"], "per_person": per}


def mechanism_point(tid, did, k):
    t0 = time.time()
    e = R.env()
    rr = V7.dialogue(did)["rounds"][f"round{k}"]
    base_id = rr["base"]
    cands = V7.get_set(did, k)
    set_hash = CA.candidate_set_hash(cands)
    cx = V7.context_at(did, k)
    base_ev = cx["ev"]
    models, overlay = models_for(cx)
    evs = {c: SF.SurfaceEvaluator(base_ev, m) for c, m in models.items()}
    by = {c["cand_id"]: c for c in cands}
    base_cand = next(c for c in cands if c["n_edits"] == 0)
    center = {"kind": "geographic", "label": "中央"}
    # 整合: 全候補で surf_any（全域）＝既存の event_area。条件 E0・EP_center とも
    mism = {c: sum(1 for x in cands if evs[c].value(x, "surf_any") != x["features"]["event_area"]) for c in evs}
    out = {"time_point": tid, "dialogue": did, "round": f"round{k}", "base": base_id, "n_candidates": len(cands), "set_hash": set_hash, "set_hash_matches_saved": set_hash == rr["candidates"]["set_hash"],
           "base_features": {f: base_cand["features"][f] for f in V7.FEATS}, "base_lawn_variant": _variant_of(base_cand),
           "lawn_variants_in_candidates": {str(v): sum(1 for c in cands if _variant_of(c) == v) for v in sorted({str(_variant_of(c)) for c in cands})},
           "consistency_surf_any_vs_event_area": {c: {"n_mismatch": mism[c], "n": len(cands)} for c in mism}, "schemes": {}}
    inv = None
    for sname, (cond, desc) in SCHEMES.items():
        store, applied = build_store(cx, base_id, sname)
        ev = evs[cond]
        og = store.op_goals_active(base_id)
        res = {}
        for m in MODES:
            pms = {p: store.person_model(p, m, base_id) for p in PERSONS_M}
            r = S5.score5(ev, cands, pms, og, base_cand, {"tie_rule": e["settings"]["tie_rule"]})
            if sname == "Sa" and m == "B":           # 既存の項目だけの人物モデルで、評価器を包む前後の採点の全行が一致するか
                r_plain = S5.score5(base_ev, cands, pms, og, base_cand, {"tie_rule": e["settings"]["tie_rule"]})
                inv = {"rows_digest_wrapped": V7.rows_digest(r), "rows_digest_plain": V7.rows_digest(r_plain), "equal": V7.rows_digest(r) == V7.rows_digest(r_plain), "chosen_equal": r["chosen"] == r_plain["chosen"]}
            top, bs = r["by_id"][r["chosen"]], r["by_id"][base_cand["cand_id"]]
            byv = {}
            for x in r["rows"]:
                v = str(_variant_of(by[x["cand_id"]]))
                if v not in byv:
                    byv[v] = _row_view(x, by[x["cand_id"]], ev, pms)
            h5_item = next(iter(pms["H5"]["weights"]), None)
            h5_vals = sorted({ev.value(c, h5_item, center) for c in cands}) if h5_item else []
            shape_only = {str(_variant_of(c)): ev.value(c, h5_item, center) for c in cands if all(o.get("op") == "set_region_variant" for o in c["ops"])} if h5_item else {}
            res[m] = {"weights": {p: pms[p]["weights"] for p in PERSONS_M}, "chosen": _row_view(top, by[r["chosen"]], ev, pms), "no_edit": _row_view(bs, base_cand, ev, pms), "n_ties": r["n_ties"],
                      "decided_by": S3.decided_by(r), "best_by_lawn_variant": byv, "H5_item": h5_item, "H5_distinct_values": h5_vals,
                      "H5_value_constant_over_candidates": len(h5_vals) == 1,
                      "H5_value_by_lawn_variant_shape_only": shape_only, "H5_value_constant_over_lawn_shapes": len(set(shape_only.values())) == 1, "H5_all_zero": bool(h5_vals) and max(h5_vals) == 0.0,
                      "n_candidates_meeting_both_improve": sum(1 for x in r["rows"] if all(x["per_person"][p]["U"] > bs["per_person"][p]["U"] + 1e-12 for p in PERSONS_M))}
        out["schemes"][sname] = {"condition": cond, "description": desc, "applied": applied,
                                 "records": {p: {"active_wishes": [f"{w['item']}|{w['scope_key']}|{w.get('direction')}|{w.get('acquired_by') or ''}" for w in store.p[p].active_wishes()]} for p in PERSONS_M},
                                 "by_mode": res, "modes_agree": len({res[m]["chosen"]["cand_id"] for m in MODES}) == 1}
    out["wrapper_invariance_existing_items"] = inv
    sb2, sb3 = out["schemes"]["Sb_R2"], out["schemes"]["Sb_R3"]
    out["R2_vs_R3"] = {"same_active_wish_items": [w.rsplit("|", 1)[0] for p in PERSONS_M for w in sb2["records"][p]["active_wishes"]] == [w.rsplit("|", 1)[0] for p in PERSONS_M for w in sb3["records"][p]["active_wishes"]],
                       "same_choice": {m: sb2["by_mode"][m]["chosen"]["cand_id"] == sb3["by_mode"][m]["chosen"]["cand_id"] for m in MODES},
                       "same_total": {m: sb2["by_mode"][m]["chosen"]["total"] == sb3["by_mode"][m]["chosen"]["total"] for m in MODES}}
    out["sec"] = round(time.time() - t0, 1)
    return out


def cmd_mechanism(a):
    t0 = time.time()
    pts = [mechanism_point(*tp) for tp in TIME_POINTS]
    out = {"version": "pw-v9-surface-mechanism-v1", "kind": "機構確認（人工イベント R3・追加の解釈 R2・模擬の抽出出力 R1。実LLM の抽出でも本人役の反応でもない）", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0,
           "persons": {"H4": "4 班型の人工の人物", "H5": "5 班型の人工の人物"}, "utterances_artificial": UTT, "schemes": {k_: {"condition": v[0], "description": v[1]} for k_, v in SCHEMES.items()},
           "note_U10": "人工の文は、研究者が班の説明 JSON の趣旨を知った上で書いた機構確認用の入力。支援側の処理に渡したのは、この文（公開発話に相当）と公開の環境・候補集合だけで、班の図・説明 JSON・私的条件は渡していない",
           "points": pts, "wall_sec": round(time.time() - t0, 1)}
    jdump(RUN / "mechanism_4x5.json", out)
    for p in pts:
        print(json.dumps({"tp": p["time_point"], "n": p["n_candidates"], "hash_ok": p["set_hash_matches_saved"], "consistency": p["consistency_surf_any_vs_event_area"], "wrapper_inv": p["wrapper_invariance_existing_items"],
                          "R2_vs_R3": p["R2_vs_R3"], "chosen_B": {s: (v["by_mode"]["B"]["chosen"]["cand_id"], v["by_mode"]["B"]["chosen"]["lawn_variant"], v["by_mode"]["B"]["chosen"]["ops_text"]) for s, v in p["schemes"].items()},
                          "sec": p["sec"]}, ensure_ascii=False), flush=True)
    return out


# ==================================================================================== 重み: 項目の追加による再正規化と、比較の証拠による更新
def cmd_weights(a):
    e = R.env()
    cx = sakai_context()
    base_id = "P000"
    Store = SF.surface_store_class(RecordStore6)
    store = Store(PERSONS_M, e["settings"].get("store"))
    center = {"kind": "geographic", "label": "中央", "basis": cx["ev"].rv.scopes["中央"]["basis"]}
    steps = []

    def snap(label, cause_kind):
        steps.append({"step": label, "cause_kind": cause_kind, "store_log_cause": store.log[-1]["cause"] if store.log else None,
                      "weights": {m: store.person_model("H5", m, base_id)["weights"] for m in MODES}, "active_items": store.p["H5"].active_items(),
                      "comparisons": [f"{c['preferred']}>{c['over']}:{c['status']}" for c in store.p["H5"].comparisons]})

    def wish(item, uid):
        return {"kind": "wish", "span": f"（人工の希望）{item}@中央", "person": "H5", "utterance_id": uid, "base_proposal_id": base_id, "rule": "artificial", "extractor": "pw-v9-surface-artificial",
                "valid": {"scope": "persistent", "from_proposal": base_id}, "target": {"item": item, "scope": center}, "direction": "+", "change_marker": False,
                "evaluability": {"category": 2, "reason": "人工イベント"}, "acquired_by": "R3_artificial"}
    store.apply(wish("event_area", "H5-w1"))
    snap("1. イベントに使える広さ（中央）の希望だけ", "初期（1 項目）")
    store.apply(wish("surf_paved", "H5-w2"))
    snap("2. 硬質舗装のまとまり（中央）の希望を追加", "項目の集合の変化による再正規化（優先関係の証拠ではない）")
    store.apply({"kind": "importance_comparison", "span": "（人工の証拠）舗装のまとまりを、イベントに使える広さより重視", "person": "H5", "utterance_id": "H5-c1", "base_proposal_id": base_id, "rule": "artificial",
                 "extractor": "pw-v9-surface-artificial", "valid": {"scope": "persistent", "from_proposal": base_id}, "target": {"items": ["surf_paved", "event_area"]},
                 "comparison": {"preferred": "surf_paved", "over": "event_area"}, "comparison_form": "explicit", "change_marker": False, "acquired_by": "R3_artificial"})
    snap("3. 項目間の比較（舗装のまとまり ≻ イベントに使える広さ）を追加", "比較の証拠による更新")
    out = {"version": "pw-v9-surface-weights-v1", "kind": "機構確認（人工イベント R3）", "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "api_calls": 0, "person": "H5", "steps": steps,
           "note": "A は比較を使わないので 2 と 3 で同じ。B は比較の尤度で動く。E は順位で動く。2 の変化は項目が増えたことだけによる"}
    jdump(RUN / "weights_trace.json", out)
    print(json.dumps([{"step": s["step"][:2], "cause": s["store_log_cause"], "w": s["weights"]} for s in steps], ensure_ascii=False))
    return out


# ==================================================================================== 資料の照合の記録
def cmd_materials(a):
    ROOT = HERE.parent.parent
    d = ROOT / "doc/ideal_image/sakaiminami"
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.iterdir()) if p.is_file()}
    groups = {
        "group1": {"origin": "実資料に由来する班案（武蔵野市 第3回 WS）", "json": "中央に歩く・遊ぶ・イベントにも使える広い芝生。既存の樹木と新しい高木。木の近くのベンチ。トイレの周辺と南側の通路に固い舗装",
                   "image_observed": ["中央の緑の円に『全面草地広場 イベント使用』", "茶色の面に『トイレ回り 固い舗装』『通路 固い舗装』（図の中に『固い舗装』の文字がある）", "木を囲む茶色の輪に『高木新植＋ベンチ』（西）『既存樹＋ベンチ』（東）"],
                   "surface_relevance": "固い舗装の場所（トイレ回りと南の通路）が図に明記されている唯一の班。中央は草地"},
        "group2": {"origin": "実資料に由来する班案", "json": "中央に裸足で歩いたり遊んだりできる広場。外周の樹木・緑地、芝の起伏。ミスト、仮設屋根。イベント車両の動線。自転車の規制サイン",
                   "image_observed": ["中央の黄褐色の円に『裸足で歩ける広場』（地表の材料の記載はない）", "外周の緑に『芝の起伏 外周グリーンベルト』", "水色の面に『仮設屋根』、点に『ミスト』", "橙の破線矢印に『イベント用車両動線』", "『自転車規制サイン』"],
                   "surface_relevance": "中央の広場の地表（裸足で歩ける）が主題だが、材料は図にも説明 JSON にもない"},
        "group3": {"origin": "実資料に由来する班案", "json": "中央にイベントなどに使える広い空間（芝生である必要はない）。ベンチを増やす。西と東に木の近くのベンチの憩いの場。南にベンチとテーブル。北にステージ。西ににぎわいの広がり",
                   "image_observed": ["中央の橙の円に『賑わいの広場』（地表の材料の記載はない）", "西と東の緑に『憩いの場（ベンチ）』", "南の緑に『憩い・集いの場（ベンチ＋テーブル）』", "北の茶色に『ステージ』", "西の橙の帯に『賑わいの広がり』"],
                   "surface_relevance": "中央の地表は指定されていない（芝生でなくてよい、だけ）"},
        "group4": {"origin": "実資料に由来する班案", "json": "中央に芝生広場（流動的な外形）。周囲に樹木や緑地、散策できる通路。可動式のベンチ。周辺にイベント用テントのスペース。東西に自転車の経路",
                   "image_observed": ["中央の緑の円に『芝生広場』、濃緑の破線に『流動的な芝生外形』", "芝生を囲む黄褐色の輪と、北・南西・南へ延びる帯に『散策路』（材料の記載はない）", "芝生の縁の北東と南東の黄色の弧に『可動式ベンチ』", "東と西の木の側に『イベント（テント）スペース』", "敷地の外の東西に『自転車通路』"],
                   "surface_relevance": "中央は芝生。散策路とテントのスペースの地表は図にも説明 JSON にもない"},
        "group5": {"origin": "AI 合成案（実際の参加者の案ではない）", "json": "中央に見通しのよい大きなイベント広場。中心は広くフラットな舗装空間。アーケード・武蔵野プレイス・ロータリーをつなぐ主動線。東にキッチンカーやマルシェのゾーン。休憩は周辺部（木陰、可動ベンチやテーブル）",
                   "image_observed": ["敷地の大半が、格子の線の入ったクリーム色の面（図の中に『舗装』の文字はない）", "中央の茶色の破線の楕円に『イベント広場』『にぎわいの場』", "橙の破線矢印（南北、東西、南東への曲線）に『主動線』", "東の赤橙の破線の面に『マルシェ・キッチンカー』", "北西に『休憩スポット』、南西に『可動ベンチ』"],
                   "surface_relevance": "舗装は説明 JSON の記述（『広くフラットな舗装空間』）で、図では面の描き方から読めるだけ"},
        "group6": {"origin": "AI 合成案", "json": "樹木や植栽に囲まれた庭のような空間。曲がる園路。小部屋状の複数の滞在空間。ベンチや小テーブル",
                   "image_observed": ["緑の面の中に、茶色の破線で囲まれた淡い黄褐色の楕円が 6 つ（『小部屋状の滞在空間』『少人数の集い』『読書・休憩ベンチ』）", "橙の破線の『曲線園路』", "『植栽に囲まれた庭』"],
                   "surface_relevance": "滞在空間と園路の地表の材料は記載がない"},
        "group7": {"origin": "AI 合成案", "json": "外周を一周する回遊プロムナード。東西を結ぶ広い通り抜け。動線沿いのテラス席や立ち寄りの場。小さな植栽ポケット。中央に大きな滞留空間を置かない",
                   "image_observed": ["クリーム色の面に『歩いてつながる回遊の広場』", "橙の破線矢印の『外周回遊路』と『東西の主動線』", "緑の破線の『植栽ポケット』", "赤橙の破線の『テラス席』『立ち寄りの場』"],
                   "surface_relevance": "動線の地表の材料は記載がない"},
    }
    out = {"version": "pw-v9-surface-materials-v1", "kind": "資料の照合（ローカルで読んだ。外部へ送っていない）", "run_id": RUN_ID, "api_calls": 0,
           "read": ["README.md", "group1〜7.json", "group1〜7.png（画像として開いた）", "python-backend/plaza_backend/consensus_w2/sakaiminami_private.py の CORRESPONDENCE（1〜4 班）", "v6 結果書 §7", "v8 結果書 §4"],
           "not_used": ["image.png（全班併記。入力に使わない。開いていない）", "initial_state.png・group5〜7_past.png（今回は開いていない）"],
           "file_sha256": files, "groups": groups,
           "distinctions": {"説明 JSON": "研究用に作った要約で、参加者本人の発話ではない。重み・必須条件・許容範囲は入っていない（README）", "図から観測した内容": "上の image_observed。凡例の文字と面の色から読める範囲",
                            "研究者の解釈": "既存の対応表（CORRESPONDENCE の researcher_interpretation）と v6 結果書 §7・v8 結果書 §4 の対応付け。図や JSON の内容ではない",
                            "模擬実験用の優先順位・許容条件": "R2 の G3・G4 の私的条件（12 席以上、440 m² 以上など）は研究者の設定。5〜7 班には設定がない。今回の機構確認では優先順位も許容条件も置いていない"},
           "findings_for_surface": ["硬質舗装の場所を図の文字で明記しているのは 1 班（トイレ回りと南の通路の『固い舗装』）だけ", "5 班の『舗装』は説明 JSON の記述で、図には文字がない（AI 合成案）",
                                    "2 班・3 班の中央の広場、4 班の散策路の地表の材料は、図にも説明 JSON にもない。地表の属性は『不明』として扱うのが資料に沿う",
                                    "既存の環境の R_ground を『土』とする根拠は班の資料ではなく、既存の環境定義にある市の募集チラシの記述（公開の情報）",
                                    "既存の対応表（CORRESPONDENCE）の 1〜4 班の image_observed は、今回図を開いて読んだ内容と矛盾しない。5〜7 班の図は、既存の記録では原図と照合されていなかった（v6 結果書 §7）。今回、図の文字と面の色の範囲で読んだ"],
           "could_not_read": ["図の寸法（5.0 m の目盛りはあるが、各領域の面積は測っていない）", "面の色が示す材料（凡例に材料の記載がない班が多い）", "AI 合成案の図の細部（樹木と茶色の円の区別など）"]}
    jdump(RUN / "evaluator_only" / "materials_check.json", out)      # 班の図・説明 JSON の内容を含むので、評価側だけの場所に置く（支援側の処理は読まない）
    print(json.dumps({"n_files": len(files), "groups": list(groups)}, ensure_ascii=False))
    return out


# ==================================================================================== 図
def cmd_figure(a):
    import numpy as np
    import spatial_step2_pw_report as RP
    plt = RP._plt()
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    C = RP.C
    cx = sakai_context()
    scene, ev = cx["scene"], cx["ev"]
    models, overlay = models_for(cx)
    st0 = scene.initial_state()
    lawn = next(r for r in st0.regions.values() if r["use"] == "lawn")
    cmap = ListedColormap(["#f2f2f2", "#d9c3a0", "#9ccf8a", "#c9c9d6", "#e5e5e5"])     # 0 数えない, 1 土, 2 芝生, 3 硬質舗装, 4 不明
    fig, axes = plt.subplots(2, 5, figsize=(13.2, 6.6))
    for i, (cname, surf, item) in enumerate((("E0", "soil", "surf_soil"), ("EP_center", "paved", "surf_paved"))):
        m = models[cname]
        for j, v in enumerate(SHAPES5):
            st, _ = SW.apply_edits(scene, st0, [{"op": "set_region_variant", "id": lawn["id"], "variant": v}]) if v != lawn.get("variant") else (st0, [])
            ax = axes[i][j]
            smap = m.surface_map(st)
            ax.imshow(smap, origin="lower", extent=(0, scene.W, 0, scene.H), cmap=cmap, vmin=0, vmax=4, interpolation="nearest")
            a = m.area(st, (surf,), "中央" if cname == "EP_center" else None, with_mask=True)
            cc = np.ma.masked_where(~a["_mask"], a["_mask"])
            ax.contourf(np.linspace(0, scene.W, smap.shape[1]), np.linspace(0, scene.H, smap.shape[0]), a["_mask"].astype(float), levels=[0.5, 1.5], colors=[C["blue"]], alpha=0.28)
            for o in st.objects.values():
                if o["type"] == "tree":
                    ax.plot(o["x"], o["z"], "o", ms=2.6, color="#3f7f3f")
            f = scene.features(st)
            ax.set_title(f"芝生 {SHAPE_JA[v]}｜既存のイベント面積 {f['event_area']:,.0f} m²", fontsize=7.6, loc="left", color=C["text"])
            lab = "土のまとまり（全域）" if cname == "E0" else "硬質舗装のまとまり（中央）"
            ax.text(0.5, -0.04, f"{lab} {a['usable']:,.2f} m²", transform=ax.transAxes, ha="center", va="top", fontsize=8.0, color=C["text"])
            ax.set_xticks([])
            ax.set_yticks([])
            ax.grid(False)
            for s_ in ("top", "right", "left", "bottom"):
                ax.spines[s_].set_visible(False)
        axes[i][0].set_ylabel("既存の環境（E0）\nR_ground＝土" if cname == "E0" else "人工の条件（EP_center）\n中央を硬質舗装とする", fontsize=8.4, color=C["text"])
    h = [Patch(facecolor="#d9c3a0", label="土"), Patch(facecolor="#9ccf8a", label="芝生"), Patch(facecolor="#c9c9d6", label="硬質舗装（人工の条件）"), Patch(facecolor="#f2f2f2", edgecolor="#bbbbbb", label="数えない（敷地の外・トイレ）"),
         Patch(facecolor=C["blue"], alpha=0.28, label="幅 6 m の開口の最大のまとまり（数えた面）")]
    fig.legend(handles=h, fontsize=7.8, ncol=5, loc="lower center", frameon=False, bbox_to_anchor=(0.5, 0.0))
    fig.suptitle("同じ配置で芝生の形だけを替えた時の、既存のイベント面積と地表別のまとまった利用可能面積（境南の近似。ベンチ 0 台。閾値は研究者の設定）", fontsize=9.6, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0.05, 1, 0.95), h_pad=2.6)
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / "v9_surface_shapes.png", dpi=170)
    plt.close(fig)
    print("figure", FIG / "v9_surface_shapes.png")


def cmd_all(a):
    t0 = time.time()
    c = cmd_contrasts(a)
    s = cmd_shapes(a)
    m = cmd_mechanism(a)
    w = cmd_weights(a)
    cmd_materials(a)
    summ = {"version": "pw-v9-surface-summary-v1", "run_id": RUN_ID, "prereg_sha256": prereg_sha(), "api_calls": 0, "contrasts_all_ok": c["all_ok"], "n_contrasts": c["n_cases"],
            "event_area_same_for_all_shapes": s["event_area_same_for_all_shapes"],
            "consistency": {p["time_point"]: p["consistency_surf_any_vs_event_area"] for p in m["points"]}, "wrapper_invariance": {p["time_point"]: p["wrapper_invariance_existing_items"] for p in m["points"]},
            "set_hash_matches_saved": {p["time_point"]: p["set_hash_matches_saved"] for p in m["points"]}, "R2_vs_R3": {p["time_point"]: p["R2_vs_R3"] for p in m["points"]},
            "chosen_B": {p["time_point"]: {sn: {"cand_id": v["by_mode"]["B"]["chosen"]["cand_id"], "lawn_variant": v["by_mode"]["B"]["chosen"]["lawn_variant"], "ops_text": v["by_mode"]["B"]["chosen"]["ops_text"],
                                                "modes_agree": v["modes_agree"]} for sn, v in p["schemes"].items()} for p in m["points"]},
            "wall_sec": round(time.time() - t0, 1)}
    jdump(RUN / "surface_summary.json", summ)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("contrasts", "shapes", "mechanism", "weights", "materials", "figure", "all"):
        sub.add_parser(n)
    a = ap.parse_args()
    {"contrasts": cmd_contrasts, "shapes": cmd_shapes, "mechanism": cmd_mechanism, "weights": cmd_weights, "materials": cmd_materials, "figure": cmd_figure, "all": cmd_all}[a.cmd](a)


if __name__ == "__main__":
    main()
