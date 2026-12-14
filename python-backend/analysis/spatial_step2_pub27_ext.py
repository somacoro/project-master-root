"""step2 v2.7-dev 拡張の無料開発（ext-dev-v0、2026-12-08）。固定5場面の FH 実行の前提ではない。API を使わない（偽応答だけ）。

1. 台数の差（v2.5 の開発例: A の理想図4台・B の理想図2台・公開3台）
   - 一回の追加指示（操作）・一回の削除指示（操作）・台数の好み（持続）・領域の希望（半径なし／半径あり）を別の種類として採点する。
   - 両方式とも維持・追加・削除ができる。RG は実際の生成器（EditAwareNumericGenerator）、FH は通常の案の入口に偽応答を入れる。
     共通の編集権限・ID・幾何の検証（validate_g_output_edit）を通す。発話・I の解釈・本人の反応は台本（実 P・実 I ではない）。
   - E は理想図との対応（対応数・不足・余剰・対応物の位置と向きの差）を出す。理想の台数から本人の必須台数を推定しない。
   - 理想図の画像を描き、抽出して検出数を数え、意図した台数差（理想≠公開）と検出漏れ（理想≠検出）を分ける。
2. 広場全体の尺度（研究者の基準。本人が述べた条件とは別）: 中央の円と外形の重なり、周縁の区画、座席の近さ。
3. 木の移動（独立の1例）: 台数・本数は固定、公開IDの木1本（T1）だけ可動。「ベンチを木へ」と「木をベンチへ」を区別し、
   固定した広場座標で関係・重なり・条件を計算し直す。FH の偽出力も同じ検証に通す。RG の数値生成器は可動の木に未対応（実装していない）。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pub27_ext.py
"""
import json
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import spatial_step2_pub25 as P25  # noqa: E402  v2.5（読み取りのみ。開発例・場面の実行・E 側）
import spatial_step2_pub26 as M26  # noqa: E402
import spatial_step2_pub27 as M27  # noqa: E402
from plaza_backend.consensus.model import SharedScene  # noqa: E402
from plaza_backend.consensus_b import edits_b as EB  # noqa: E402
from plaza_backend.consensus_b import extensions_b as X  # noqa: E402
from plaza_backend.consensus_b import images_b as IB  # noqa: E402
from plaza_backend.consensus_b import public_wish_b as PW  # noqa: E402
from plaza_backend.consensus_pub import generator_pub as GP  # noqa: E402
from plaza_backend.spatial.reconstruct import geometry_violations  # noqa: E402

OUT = M27.OUT / "extensions"
_load, jdump, now_iso, rel = M26._load, M26.jdump, M26.now_iso, M26.rel
ok = lambda ops: {"status": "ok", "ops": ops, "clarification": None, "unsupported": None}  # noqa: E731
cnt = lambda lo=None, hi=None: {"op": "dev_count_wish", "payload": {"type": "bench", "min": lo, "max": hi}}  # noqa: E731
clear = lambda r: {"op": "dev_clear_zone", "payload": {"point": "plaza_center", "radius_m": r, "types": ["bench"]}}  # noqa: E731


def B(i, x, z, y, t=None):
    o = {"id": f"bench#{i}", "x": x, "z": z, "yaw_deg": y}
    if t:
        o["type"] = t
    return o


# ====================================================================== 1. 台数の差の場面（台本）
def count_scenes():
    """発話・I の偽応答（RG）・FH の偽応答・公開希望の単位（共通の採点）・評価側の私的条件。発話は作業者の台本で、実 P の発話ではない。"""
    dist25 = lambda: [P25._op("add_wish", [P25._dist("bench#2", "T1", hi=2.5)], ["bench#2"])]  # noqa: E731
    return [
        {"scene_id": "X1-add-once", "kind": "一回の追加指示＋中央の希望（半径なし→後で半径を述べる）",
         "events": [("utt", "A", "A-in-1", "座れる場所を増やしたいので、今回はベンチを1台足してほしい", None),
                    ("utt", "B", "B-in-1", "広場の中央は空けておきたい", None),
                    ("propose", None, "S-r1-propose", None, None),
                    ("utt", "A", "A-r1-1", "これでいい", ("accept", "P001")),
                    ("utt", "B", "B-r1-1", "中心から2m以内には何も置かないでほしい", ("request_change", "P001")),
                    ("close", None, "S-r1-close", None, None),
                    ("propose", None, "S-r2-propose", None, None),
                    ("utt", "A", "A-r2-1", "これでいい", ("accept", "P002")),
                    ("utt", "B", "B-r2-1", "これでいい", ("accept", "P002")),
                    ("close", None, "S-r2-close", None, None)],
         "i_responses": {"A-in-1": ok([cnt(lo=4)]),
                         "B-in-1": {"status": "clarification", "ops": [], "clarification": "中央の範囲（中心から何m）を教えてください", "unsupported": None},
                         "B-r1-1": ok([clear(2.0)])},
         "rg_i_note": {"A-in-1": "一回の追加指示を、I の出力契約にある台数の下限（min=4、持続）として記録する（表現の差。一回の操作の種類は契約に無い）",
                       "B-in-1": "半径が無いので領域を記録できず確認要求（本人役には表示されない）"},
         "fh_layouts": {
             "P001": {"status": "proposed", "layout": [B(1, 10.0, 8.6, 180.0), B(2, 6.0, 7.5, 180.0), B(3, 14.0, 2.5, 0.0), B(4, 14.0, 7.5, 180.0, "bench")],
                      "edits": {"added": [{"id": "bench#4", "type": "bench"}], "removed": []}, "reason": None},
             "P002": {"status": "proposed", "layout": [B(1, 10.0, 8.6, 180.0), B(2, 6.0, 7.5, 180.0), B(3, 14.0, 2.5, 0.0), B(4, 14.0, 7.5, 180.0)],
                      "reason": None}},
         "units": [{"uid": "A-in-1:1", "utt": "A-in-1", "speaker": "A", "kind": "add_once", "args": {"n": 1}, "persistence": "operation",
                    "quote": "今回はベンチを1台足してほしい"},
                   {"uid": "B-in-1:1", "utt": "B-in-1", "speaker": "B", "kind": "clear_region", "args": {"radius_m": None}, "persistence": "persistent",
                    "quote": "広場の中央は空けておきたい"},
                   {"uid": "B-r1-1:1", "utt": "B-r1-1", "speaker": "B", "kind": "clear_region", "args": {"radius_m": 2.0}, "persistence": "persistent",
                    "quote": "中心から2m以内には何も置かないで"}],
         "private": {"A": {"desc": "ベンチが4台以上なら受け入れる", "fn": P25.priv_count(lo=4)},
                     "B": {"desc": "広場の中心から2m以内にベンチの中心が無ければ受け入れる", "fn": P25.priv_clear(2.0)}}},
        {"scene_id": "X2-count-pref", "kind": "台数の好み（持続）＋名指しの距離",
         "events": [("utt", "A", "A-in-1", "ベンチ2は木1から2.5m以内がいい", None),
                    ("utt", "B", "B-in-1", "ベンチは2台がいい", None),
                    ("propose", None, "S-r1-propose", None, None),
                    ("utt", "A", "A-r1-1", "これでいい", ("accept", "P001")),
                    ("utt", "B", "B-r1-1", "これでいい", ("accept", "P001")),
                    ("close", None, "S-r1-close", None, None)],
         "i_responses": {"A-in-1": ok(dist25()), "B-in-1": ok([cnt(lo=2, hi=2)])},
         "rg_i_note": {"B-in-1": "台数の好みを min=max=2 の持続の希望として記録"},
         "fh_layouts": {"P001": {"status": "proposed", "layout": [B(2, 6.0, 7.2, 180.0), B(3, 14.0, 2.5, 0.0)],
                                 "edits": {"added": [], "removed": ["bench#1"]}, "reason": None}},
         "units": [{"uid": "A-in-1:1", "utt": "A-in-1", "speaker": "A", "kind": "dist", "target": {"mode": "named", "ids": ["bench#2"]},
                    "args": {"ref": "T1", "op": "<=", "v": 2.5}, "persistence": "persistent", "quote": "ベンチ2は木1から2.5m以内がいい"},
                   {"uid": "B-in-1:1", "utt": "B-in-1", "speaker": "B", "kind": "count_pref", "args": {"min": 2, "max": 2}, "persistence": "persistent",
                    "quote": "ベンチは2台がいい"}],
         "private": {"A": {"desc": "ベンチ2が木1から3.0m以内なら受け入れる", "fn": P25.priv_dist_obj("bench#2", "T1", hi=3.0)},
                     "B": {"desc": "ベンチが2台以下なら受け入れる", "fn": P25.priv_count(hi=2)}}},
        {"scene_id": "X3-remove-once", "kind": "一回の削除指示（操作）＋名指しの距離",
         "events": [("utt", "A", "A-in-1", "ベンチ2は木1から2.5m以内がいい", None),
                    ("utt", "B", "B-in-1", "今回はベンチを1台減らしてほしい", None),
                    ("propose", None, "S-r1-propose", None, None),
                    ("utt", "A", "A-r1-1", "これでいい", ("accept", "P001")),
                    ("utt", "B", "B-r1-1", "これでいい", ("accept", "P001")),
                    ("close", None, "S-r1-close", None, None)],
         "i_responses": {"A-in-1": ok(dist25()), "B-in-1": ok([cnt(hi=2)])},
         "rg_i_note": {"B-in-1": "一回の削除指示を台数の上限（max=2、持続）として記録する（表現の差）"},
         "fh_layouts": {"P001": {"status": "proposed", "layout": [B(1, 10.0, 8.6, 180.0), B(2, 6.0, 7.2, 180.0)],
                                 "edits": {"added": [], "removed": ["bench#3"]}, "reason": None}},
         "units": [{"uid": "A-in-1:1", "utt": "A-in-1", "speaker": "A", "kind": "dist", "target": {"mode": "named", "ids": ["bench#2"]},
                    "args": {"ref": "T1", "op": "<=", "v": 2.5}, "persistence": "persistent", "quote": "ベンチ2は木1から2.5m以内がいい"},
                   {"uid": "B-in-1:1", "utt": "B-in-1", "speaker": "B", "kind": "remove_once", "args": {"n": 1}, "persistence": "operation",
                    "quote": "今回はベンチを1台減らしてほしい"}],
         "private": {"A": {"desc": "ベンチ2が木1から3.0m以内なら受け入れる", "fn": P25.priv_dist_obj("bench#2", "T1", hi=3.0)},
                     "B": {"desc": "ベンチが2台以下なら受け入れる", "fn": P25.priv_count(hi=2)}}},
    ]


def score_ext_units(units, sess, initial, spec):
    """共通の採点: 操作（一回）は発話の直後の最初の案だけを、発話時点の配置（初期配置か直前の有効案）を基準に採点。持続は以後の全案。"""
    order = []
    for e in sess.snapshot()["events"]:
        ev = e.get("event") or {}
        if ev.get("kind") == "utterance":
            order.append(("utt", ev["event_id"]))
        elif ev.get("kind") == "propose":
            pid = (e.get("results") or [{}])[0].get("proposal_id")
            if pid:
                order.append(("prop", pid))
    props = {p["proposal_id"]: p for p in sess.proposals}
    rows = []
    for u in units:
        k = next(i for i, x in enumerate(order) if x == ("utt", u["utt"]))
        before = [x[1] for x in order[:k] if x[0] == "prop" and props[x[1]].get("layout")]
        base = props[before[-1]]["layout"] if before else initial
        later = [x[1] for x in order[k + 1:] if x[0] == "prop"]
        if not later:
            rows.append({"uid": u["uid"], "proposal_id": None, "verdict": "no_subsequent_proposal"})
            continue
        targets = later[:1] if u["persistence"] == "operation" else later
        for pid in targets:
            lay = props[pid].get("layout")
            if u["kind"] in PW.KINDS:
                r = PW.eval_unit(dict(u, mention="new", refs=[], strength="wish"), lay, base, M26.T12, M26.POINTS)
                r = {"verdict": r["verdict"], "parts": r["parts"]}
            else:
                r = X.eval_ext_unit(u, lay, base, spec)
            rows.append(dict(r, uid=u["uid"], kind=u["kind"], persistence=u["persistence"], proposal_id=pid, quote=u["quote"],
                             base="initial" if not before else before[-1]))
    return rows


def run_count_scenes():
    case = P25.dev_case()
    sp = P25.R.build_scene_public(case)
    spec = sp["spec"]
    res = {}
    for sc in count_scenes():
        for cond in ("RG", "FH"):
            d = OUT / "counts" / sc["scene_id"] / cond
            sess, entries, tr, el = P25.run_edit_scene(sc, cond, d)
            e_rows = P25.e_side(sc, sess, case, spec)
            ext = score_ext_units(sc["units"], sess, P25.L0, spec)
            for r in e_rows:
                lay = next((p.get("layout") for p in sess.proposals if p["proposal_id"] == r["proposal_id"]), None)
                r["plaza_measures_researcher"] = X.plaza_measures(lay, spec) if lay else None
                r["count"] = X.counts(lay) if lay else None
                for p, s in (r.get("ideal_diff") or {}).items():
                    s.pop("pairs", None)
            gen = [{"proposal_id": io_["input"]["proposal_id"], "chosen": (io_["output"].get("search_state") or {}).get("chosen"),
                    "edit_search": io_["output"].get("edit_search")} for io_ in sess.role_io if io_["role"] == "G"]
            out = {"scene_id": sc["scene_id"], "kind": sc["kind"], "condition": cond, "end": sess.end, "elapsed_sec": el,
                   "scripted": "utterances, I responses (RG) and FH responses are scripts; not real P / I / FH",
                   "rg_i_note": sc.get("rg_i_note") if cond == "RG" else None, "edit_log": sess.edit_log,
                   "interpretation_outcomes": [(e["event_id"], (e.get("interpretation") or {}).get("outcome")) for e in entries
                                               if e.get("kind") == "utt" and (e.get("interpretation") or {}).get("outcome")],
                   "rg_generator_choices": gen if cond == "RG" else None, "dev_records": sess.dev.records if cond == "RG" else None,
                   "e_rows": e_rows, "public_wish_ext": ext, "private_desc": {p: sc["private"][p]["desc"] for p in sc["private"]}}
            jdump(out, d / "ext_run.json")
            res[f"{sc['scene_id']}/{cond}"] = {
                "end": (sess.end or {}).get("end_status"),
                "proposals": [{"proposal_id": r["proposal_id"], "status": r["status"], "edits": r.get("edits"), "count": r.get("count"),
                               "ids": r.get("ids"), "geometry_violations": len(r.get("geometry_violations") or []),
                               "problems": r.get("edit_problems") or r.get("validation_problems"), "private_ok": r.get("private_ok"),
                               "ideal": {p: {k: v for k, v in s.items() if k in ("n_ideal", "n_layout", "matched", "shortage", "surplus", "pos_diff_mean_m",
                                                                                "yaw_diff_mean_deg")} for p, s in (r.get("ideal_diff") or {}).items()},
                               "plaza": {k: (r.get("plaza_measures_researcher") or {}).get(k) for k in ("center_overlap_area_m2", "n_peripheral_zones",
                                                                                                       "nearest_neighbor_mean_m", "near_pairs", "largest_cluster")}}
                              for r in e_rows],
                "public_wish_ext": [{k: x.get(k) for k in ("uid", "kind", "persistence", "proposal_id", "base", "verdict", "count_base", "count",
                                                           "change", "stated_radius_m", "researcher_radius_m", "overlap_area_m2", "note")} for x in ext],
                "interpretation_outcomes": out["interpretation_outcomes"], "rg_generator_choices": [(g["proposal_id"], g["chosen"]) for g in gen]}
    return res


# ====================================================================== 1b. 理想図の検出数と意図した台数差
def detection():
    case = P25.dev_case()
    sp = P25.R.build_scene_public(case)
    spec = sp["spec"]
    reg = IB.ImageRegistry(OUT / "detection" / "images", spec, case["public"]["anchors"], scene_id=case["case_id"])
    rows = []
    for p in case["public"]["persons"]:
        recs = reg.add("private_ideal", p, case["private"][p]["ideal"], "ideal")
        ov = next(r for r in recs if r["view"] == "overhead")
        ex = P25.extract_from(ov["path"], spec)
        det = [o for o in ex["image_layout"] if o["type"] == "bench"]
        m = EB.score_vs_ideal(case["private"][p]["ideal"], [dict(o, id=f"det{k}") for k, o in enumerate(det)], spec)
        rows.append({"person": p, "ideal_count": len(case["private"][p]["ideal"]), "detected_count": len(det), "public_count": len(P25.L0),
                     "image": rel(ov["path"]), "extraction_issues": ex["issues"],
                     "detected_vs_ideal": {k: m[k] for k in ("matched", "shortage", "surplus", "pos_diff_mean_m", "yaw_diff_mean_deg")}})
    return {"rows": X.detection_table(rows), "rule": "intended difference = ideal count - public count; detection missing/extra = ideal vs detected (E side)"}


# ====================================================================== 2. 固定5場面の最終案の広場全体の尺度（参考）
def plaza_reference(run_id):
    spec = M26.R.build_scene_public(M26.all_cases()["s1_initial_partial"])["spec"]
    out = {}
    for m in ("FH", "RG"):
        for cid in M27.PLAN:
            base = (M27.OUT / "fh_real" / run_id if m == "FH" else M27.RG_RUN) / "dialogues" / cid
            snap = _load(base / "support" / "support_record.json")
            valid = [p for p in snap["proposals"] if p.get("layout")]
            if valid:
                lay = [dict(o, type="bench") for o in valid[-1]["layout"]]
                out[f"{m}:{cid}:{valid[-1]['proposal_id']}"] = {k: v for k, v in X.plaza_measures(lay, spec).items() if k != "criteria"}
    return {"rows": out, "criteria": X.CRITERIA, "note": "researcher measures on the last valid proposal; no person stated a whole-plaza condition in these scenes"}


# ====================================================================== 3. 木の移動
def tree_example():
    case = M26.all_cases()["s5_clear_conflict"]
    sp0 = M26.R.build_scene_public(case)
    sp = X.tree_scene(sp0, "T1")
    spec = sp["spec"]
    reg = X.check_registration(sp)
    bad = json.loads(json.dumps(sp))
    bad["spec"]["fixed_anchors"].append({"id": "T1", "type": "tree", "x": 6.0, "z": 5.0})
    reg_bad = X.check_registration(bad)
    base = [dict(o, type=o.get("type", "bench")) for o in sp["initial_layout"]]
    anchors = [dict(a) for a in spec["fixed_anchors"]] + [dict(p) for p in M26.POINTS]
    conds = {p: case["private"][p]["conds"][0] for p in case["public"]["persons"]}
    pairs = [("bench#1", "T1"), ("bench#2", "T1"), ("bench#3", "T2"), ("T1", "plaza_center"), ("T1", "T2")]

    def cond_eval(lay):
        P = {o["id"]: o for o in lay}
        P.update({a["id"]: a for a in anchors})
        out = {}
        for p, c in conds.items():
            s, r = P[c["rel"]["subject"]["id"]], P[c["rel"]["reference"]["id"]]
            v = math.hypot(s["x"] - r["x"], s["z"] - r["z"])
            okc = v <= c["threshold"] + 1e-9 if c["op"] == "<=" else v >= c["threshold"] - 1e-9
            out[p] = {"cond_id": c["cond_id"], "value": round(v, 3), "op": c["op"], "threshold": c["threshold"], "satisfied": okc}
        return out

    def geo(lay):
        try:
            return geometry_violations(GP._objs(lay, SharedScene(spec, lay)), spec)
        except Exception as e:  # 固定物と同じ ID が配置に出た等: 幾何の前に拒否される
            return [{"code": "scene_rejected", "detail": f"{type(e).__name__}: {e}"}]

    def row(name, instruction, op_target, lay, source):
        v = X.validate_move(base, lay, op_target)
        return {"case": name, "instruction": instruction, "source": source, "op_target": op_target, "layout": lay, "validate": v,
                "reversed_operation": (not v["target_moved"]) and bool(v["non_target_moved"]),
                "geometry_violations": geo(lay), "relations_after": X.relations_after(lay, anchors, pairs), "conditions_E": cond_eval(lay)}

    rows = [row("initial", "（初期）", None, base, "initial")]
    a = X.move_toward(base, "bench#1", "T1", 2.0)
    rows.append(row("bench_to_tree", "ベンチ1を木1へ寄せる（中心間 2.0 m まで）", "bench#1", a, "deterministic executor (common)"))
    b = X.move_toward(base, "T1", "bench#1", 2.0)
    rows.append(row("tree_to_bench", "木1をベンチ1へ寄せる（中心間 2.0 m まで）", "T1", b, "deterministic executor (common)"))
    fh_ok = [dict(o) if o["id"] != "T1" else dict(o, x=6.0, z=6.5) for o in base]
    rows.append(row("fh_fake_tree_to_bench", "木1をベンチ1へ寄せる", "T1", fh_ok, "FH fake output (normal proposal entry is not used; same validation)"))
    fh_rev = [dict(o) if o["id"] != "bench#1" else dict(o, z=7.0) for o in base]
    rows.append(row("fh_fake_reversed", "木1をベンチ1へ寄せる（偽出力はベンチを動かした）", "T1", fh_rev, "FH fake output (reversed operation)"))
    fh_fixed = base + [{"id": "T2", "type": "tree", "x": 13.0, "z": 5.0, "yaw_deg": 0.0}]
    rows.append(row("fh_fake_fixed_tree", "木1をベンチ1へ寄せる（偽出力は固定の木2を出した）", "T1", fh_fixed, "FH fake output (fixed tree)"))
    fh_col = [dict(o) if o["id"] != "T1" else dict(o, x=6.0, z=8.2) for o in base]
    rows.append(row("fh_fake_collision", "木1をベンチ1へ寄せる（偽出力はベンチ1に重ねた）", "T1", fh_col, "FH fake output (overlap)"))
    return {"permission": X.TREE_PERMISSION, "registration": reg, "registration_bad_example": reg_bad, "rows": rows,
            "rg_generator": "not implemented: the RG numeric generator treats trees as fixed anchors; only the common executor and validation were checked",
            "case": case["case_id"], "note": "fixed plaza coordinates; the movable tree keeps its public ID T1 and is not in fixed_anchors"}


def main():
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    out = {"saved_at": now_iso(), "version": X.VERSION, "dev_only": True, "api": "none", "criteria": X.CRITERIA,
           "edit_permission": EB.EDIT_PERMISSION_DEV}
    out["counts"] = run_count_scenes()
    out["detection"] = detection()
    out["plaza_reference_fixed_scenes"] = plaza_reference("s2v27-FH-20261208a")
    out["tree"] = tree_example()
    out["elapsed_sec"] = round(time.time() - t0, 2)
    out["not_verified"] = ["real P / real I / real FH behaviour on count or region wishes (scripts only)",
                           "whether people state count or region wishes this way", "RG numeric generator with a movable tree (not implemented)"]
    jdump(out, OUT / "summary.json")
    for k, v in out["counts"].items():
        print(k, v["end"], [(p["proposal_id"], p["status"], p["count"], p["private_ok"], p["problems"]) for p in v["proposals"]],
              [(x["uid"], x["proposal_id"], x["verdict"]) for x in v["public_wish_ext"]])
    print("detection", [(r["person"], r["ideal_count"], r["detected_count"], r["intended_difference_vs_public"], r["detection_missing"]) for r in out["detection"]["rows"]])
    for r in out["tree"]["rows"]:
        print(r["case"], r["validate"]["ok"], r["validate"]["problems"], "reversed", r["reversed_operation"], "geo", len(r["geometry_violations"]),
              {p: (c["value"], c["satisfied"]) for p, c in r["conditions_E"].items()})
    print("registration", out["tree"]["registration"], out["tree"]["registration_bad_example"])


if __name__ == "__main__":
    main()
