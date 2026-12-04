"""空間的共有配置研究・ステップ1のランナー（画像→関係→再構成→評価）。API を呼ばない（無料の処理だけ）。

使い方（python-backend で実行）:
  python analysis/spatial_step1.py make-cases            # 例・公開条件・入力画像・評価条件を書き出す（確認例の結果を見る前）
  python analysis/spatial_step1.py run --split dev       # 開発例（調整に使う）
  python analysis/spatial_step1.py validation-checks     # JSONレベルの欠損・矛盾・漏洩・衝突・敷地外の確認
  python analysis/spatial_step1.py freeze                # コード・評価条件・例のハッシュを固定
  python analysis/spatial_step1.py run --split confirm   # 確認例（凍結と一致しなければ実行しない）
入力口: 画像抽出器へは公開フォルダの画像と公開条件だけ、再構成器へは関係JSONと公開条件だけを渡す。
元配置（truth/）は画像生成と評価だけが読む。
"""
import argparse
import copy
import hashlib
import json
import math
import platform
import shutil
import sys
import time
import traceback
from pathlib import Path

BACK = Path(__file__).resolve().parents[1]
ROOT = BACK.parent
sys.path.insert(0, str(BACK))

import numpy as np  # noqa: E402
import PIL  # noqa: E402

from plaza_backend.spatial import (EVAL_VERSION, OBS_VERSION, PREF_VERSION, RECON_VERSION, REL_POLICY, REL_VERSION,  # noqa: E402
                                   SPEC_VERSION, TEXT_VERSION, geom)
from plaza_backend.spatial import evaluate as EV  # noqa: E402
from plaza_backend.spatial import extract as EX  # noqa: E402
from plaza_backend.spatial import preference as PF  # noqa: E402
from plaza_backend.spatial import reconstruct as RC  # noqa: E402
from plaza_backend.spatial import relations as RL  # noqa: E402
from plaza_backend.spatial import render as RD  # noqa: E402
from plaza_backend.spatial import spec as SP  # noqa: E402

OUT = ROOT / "doc/research/spatial_consensus/step1_v1"
CASES = OUT / "cases"
DEGRADE = {"seed": 7, "blur": 0.7, "noise_sigma": 5.0, "jpeg_quality": 75}


def _face(x, z, tx, tz):
    return round(geom.yaw_facing(x, z, tx, tz), 4)


def case_definitions():
    """開発例（dev: 調整に使う）と確認例（confirm: 調整に使わない）。すべてここで同時に設計した。"""
    C = []
    # ---- dev
    C.append({"case_id": "dev_basic", "split": "dev", "purpose": "基本例: 2本の木（公開アンカー）とベンチ2台",
              "anchors": [{"id": "T1", "type": "tree", "x": 6.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 14.0, "z": 5.0}],
              "inventory": [{"type": "bench", "count": 2, "interchangeable": True}],
              "movables": [{"id": "b1", "type": "bench", "x": 6.0, "z": 7.5, "yaw_deg": 180.0},
                           {"id": "b2", "type": "bench", "x": 16.2, "z": 3.4, "yaw_deg": 300.0}],
              "expected": {"issues": [], "inventory_unplaced": {}}})
    pos = [(7.0, 6.6), (13.0, 6.6), (7.0, 3.4), (13.0, 3.4)]
    C.append({"case_id": "dev_multi_sym", "split": "dev", "purpose": "複数ベンチ: 中央の木を囲む4台（鏡映・点対称）、固定の露店",
              "anchors": [{"id": "T1", "type": "tree", "x": 10.0, "z": 5.0}, {"id": "S1", "type": "stall", "x": 10.0, "z": 8.6, "yaw_deg": 180.0}],
              "inventory": [{"type": "bench", "count": 4, "interchangeable": True}],
              "movables": [{"id": f"b{k + 1}", "type": "bench", "x": x, "z": z, "yaw_deg": _face(x, z, 10.0, 5.0)} for k, (x, z) in enumerate(pos)],
              "expected": {"issues": [], "inventory_unplaced": {}}, "degraded": True})
    C.append({"case_id": "dev_ambiguous", "split": "dev", "purpose": "曖昧: 前面を描かないベンチ（向き未確定）、端が接する2台",
              "anchors": [{"id": "T1", "type": "tree", "x": 5.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 15.0, "z": 5.0}],
              "inventory": [{"type": "bench", "count": 3, "interchangeable": True}],
              "movables": [{"id": "b1", "type": "bench", "x": 8.0, "z": 2.0, "yaw_deg": 70.0, "draw_front": False},
                           {"id": "b2", "type": "bench", "x": 11.0, "z": 8.0, "yaw_deg": 0.0},
                           {"id": "b3", "type": "bench", "x": 13.0, "z": 8.0, "yaw_deg": 0.0}],
              "expected": {"issues": [], "inventory_unplaced": {}}})
    # ---- confirm（dev の結果を見て変更しない）
    C.append({"case_id": "cf_basic", "split": "confirm", "purpose": "基本例（別配置・軸に沿わない向き）",
              "anchors": [{"id": "T1", "type": "tree", "x": 4.5, "z": 6.0}, {"id": "T2", "type": "tree", "x": 15.5, "z": 4.0}],
              "inventory": [{"type": "bench", "count": 2, "interchangeable": True}],
              "movables": [{"id": "b1", "type": "bench", "x": 6.8, "z": 7.3, "yaw_deg": 237.0},
                           {"id": "b2", "type": "bench", "x": 13.1, "z": 2.2, "yaw_deg": 20.0}],
              "expected": {"issues": [], "inventory_unplaced": {}}, "degraded": True})
    ring = []
    for k, b in enumerate((0.0, 120.0, 240.0)):
        x = 10.0 + 3.0 * math.sin(math.radians(b))
        z = 5.0 + 3.0 * math.cos(math.radians(b))
        ring.append({"id": f"b{k + 1}", "type": "bench", "x": round(x, 4), "z": round(z, 4), "yaw_deg": _face(x, z, 10.0, 5.0)})
    C.append({"case_id": "cf_ring_stall", "split": "confirm", "purpose": "複数ベンチ: 木を囲む3台（120°ごと）と、名前付きの可動露店S1",
              "anchors": [{"id": "T1", "type": "tree", "x": 10.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 3.0, "z": 2.5}],
              "inventory": [{"type": "bench", "count": 3, "interchangeable": True}, {"type": "stall", "count": 1, "interchangeable": False, "ids": ["S1"]}],
              "movables": ring + [{"id": "S1", "type": "stall", "x": 16.5, "z": 7.5, "yaw_deg": 270.0}],
              "expected": {"issues": [], "inventory_unplaced": {}}, "degraded": True})
    C.append({"case_id": "cf_rows", "split": "confirm", "purpose": "複数ベンチ: 東西に並ぶ3台と、向かい合う1台（整列・同じ向き・鏡映）",
              "anchors": [{"id": "T1", "type": "tree", "x": 3.0, "z": 8.0}, {"id": "T2", "type": "tree", "x": 17.0, "z": 8.0}],
              "inventory": [{"type": "bench", "count": 4, "interchangeable": True}],
              "movables": [{"id": "b1", "type": "bench", "x": 7.0, "z": 3.6, "yaw_deg": 0.0}, {"id": "b2", "type": "bench", "x": 10.0, "z": 3.6, "yaw_deg": 0.0},
                           {"id": "b3", "type": "bench", "x": 13.0, "z": 3.6, "yaw_deg": 0.0}, {"id": "b4", "type": "bench", "x": 10.0, "z": 6.4, "yaw_deg": 180.0}],
              "expected": {"issues": [], "inventory_unplaced": {}}, "degraded": True})
    C.append({"case_id": "cf_ambiguous", "split": "confirm", "purpose": "情報不足: 前面を描かないベンチ、公開在庫3台のうち図に2台だけ",
              "anchors": [{"id": "T1", "type": "tree", "x": 6.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 14.0, "z": 5.0}],
              "inventory": [{"type": "bench", "count": 3, "interchangeable": True}],
              "movables": [{"id": "b1", "type": "bench", "x": 9.0, "z": 7.5, "yaw_deg": 160.0, "draw_front": False},
                           {"id": "b2", "type": "bench", "x": 12.5, "z": 2.0, "yaw_deg": 90.0}],
              "expected": {"issues": ["count_mismatch:bench:expected=3:detected=2"], "inventory_unplaced": {"bench": 1}}, "degraded": True})
    C.append({"case_id": "cf_point_sym", "split": "confirm", "purpose": "対称性: 中心について点対称な2台と、南北中心線について鏡映な2台",
              "anchors": [{"id": "T1", "type": "tree", "x": 10.0, "z": 5.0}, {"id": "T2", "type": "tree", "x": 2.5, "z": 8.0}],
              "inventory": [{"type": "bench", "count": 4, "interchangeable": True}],
              "movables": [{"id": "b1", "type": "bench", "x": 6.6, "z": 6.9, "yaw_deg": 30.0}, {"id": "b2", "type": "bench", "x": 13.4, "z": 3.1, "yaw_deg": 210.0},
                           {"id": "b3", "type": "bench", "x": 8.0, "z": 9.0, "yaw_deg": 180.0}, {"id": "b4", "type": "bench", "x": 12.0, "z": 9.0, "yaw_deg": 180.0}],
              "expected": {"issues": [], "inventory_unplaced": {}}, "degraded": True})
    return C


def _truth_objects(c):
    objs = [dict(a, role="anchor", yaw_deg=a.get("yaw_deg")) for a in c["anchors"]]
    objs += [dict(m, role="movable", draw_front=m.get("draw_front", True)) for m in c["movables"]]
    return objs


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _dump(obj, p):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=_np), encoding="utf-8")


def _np(o):
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, np.bool_):
        return bool(o)
    raise TypeError(type(o))


def make_cases(args):
    if CASES.exists() and not args.force:
        print(f"{CASES} は既にある（--force で作り直す。確認例の結果を見た後は作り直さない）")
        return 1
    if CASES.exists():
        shutil.rmtree(CASES)
    from plaza_backend.spatial.reconstruct import geometry_violations
    defs = case_definitions()
    index = []
    for c in defs:
        d = CASES / c["case_id"]
        truth = _truth_objects(c)
        spec = SP.build_public_spec(c["anchors"], c["inventory"])
        SP.assert_public(spec)
        gv = geometry_violations([dict(o, yaw_deg=o.get("yaw_deg") or 0.0) for o in truth], spec)
        if gv:
            raise SystemExit(f"{c['case_id']}: 元配置が幾何違反 {gv}")
        _dump({"case_id": c["case_id"], "split": c["split"], "purpose": c["purpose"], "objects": truth,
               "note": "評価・画像生成専用。抽出器・再構成器へ渡さない"}, d / "truth" / "layout.json")
        _dump({"case_id": c["case_id"], "split": c["split"], "purpose": c["purpose"], "expected": c["expected"],
               "variants": ["clean"] + (["degraded"] if c.get("degraded") else []),
               "note": "事前に固定した期待（公開在庫との不一致など）。評価器だけが読む"}, d / "truth" / "expected.json")
        _dump(spec, d / "public" / "spec.json")
        RD.render_diagram(truth, spec, d / "public" / "input.png")
        if c.get("degraded"):
            RD.render_diagram(truth, spec, d / "public" / "input_degraded.jpg", degrade=DEGRADE)
        RD.render_labeled([dict(o, label=o["id"]) for o in truth], spec, d / "truth" / "layout_labeled.png",
                          title=f"{c['case_id']} (truth, for humans; not an extractor input)")
        index.append({"case_id": c["case_id"], "split": c["split"], "purpose": c["purpose"], "n_movables": len(c["movables"]),
                      "variants": ["clean"] + (["degraded"] if c.get("degraded") else [])})
    _dump({"made_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "spec_version": SPEC_VERSION, "degrade": DEGRADE, "cases": index},
          CASES / "index.json")
    prot = copy.deepcopy(EV.PROTOCOL)
    prot["fixed_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    prot["relation_policy"] = RL.POLICY
    prot["recon_params"] = RC.PARAMS
    prot["extract_params"] = {"class_max_dist": EX.CLASS_MAX_DIST, "min_area_frac": EX.MIN_AREA_FRAC, "dim_tol_frac": EX.DIM_TOL_FRAC,
                              "anchor_match_m": EX.ANCHOR_MATCH_M, "front_min_frac": EX.FRONT_MIN_FRAC}
    prot["splits"] = {"dev": [c["case_id"] for c in defs if c["split"] == "dev"], "confirm": [c["case_id"] for c in defs if c["split"] == "confirm"]}
    prot["degrade"] = DEGRADE
    _dump(prot, OUT / "protocol" / "eval_protocol_step1_v1.json")
    print(json.dumps(index, ensure_ascii=False, indent=1))
    return 0


# ---------------------------------------------------------------- 入力口を分けた各段
def stage_extract(image_path, public_spec_path):
    """画像抽出器: 公開フォルダの画像と公開条件だけ。"""
    spec = json.loads(Path(public_spec_path).read_text(encoding="utf-8"))
    return EX.extract(image_path, spec), spec


def stage_relations(obs, spec):
    g = RL.grounded_from_observation(obs, spec)
    src = {"kind": "image", "image_sha256": obs["image_sha256"], "obs_version": obs["obs_version"], "spec_version": spec["spec_version"],
           "extraction_issues": obs["issues"],
           "unresolved_extra": [{"id": f"inventory:{i.split(':')[1]}", "what": i} for i in obs["issues"] if i.startswith("count_mismatch")]}
    rs = RL.build_relations(g, spec, src)
    return rs, RL.relation_text(rs)


def stage_reconstruct(relset_path, public_spec_path, level):
    """再構成器: 関係JSONと公開条件だけ。"""
    rs = json.loads(Path(relset_path).read_text(encoding="utf-8"))
    spec = json.loads(Path(public_spec_path).read_text(encoding="utf-8"))
    return RC.reconstruct(rs, spec, level=level)


def _img_objs(objs, mapping=None):
    out = []
    for o in objs:
        y = o.get("yaw_deg")
        if y is None:
            y = o.get("yaw_axis_deg") or 0.0
        lab = o["id"] if not mapping else f"{o['id']}={mapping.get(o['id'], '?')}"
        out.append({"id": o["id"], "type": o["type"], "x": o["x"], "z": o["z"], "yaw_deg": y,
                    "draw_front": o.get("yaw_status", "resolved") in ("resolved", "not_applicable") and o.get("draw_front", True), "label": lab})
    return out


def run_case(c_dir, variant, run_dir, log):
    cid = c_dir.name
    truth_doc = json.loads((c_dir / "truth" / "layout.json").read_text(encoding="utf-8"))
    expected = json.loads((c_dir / "truth" / "expected.json").read_text(encoding="utf-8"))["expected"]
    truth = [dict(o, yaw_deg=o.get("yaw_deg")) for o in truth_doc["objects"]]
    pub_spec = c_dir / "public" / "spec.json"
    img = c_dir / "public" / ("input.png" if variant == "clean" else "input_degraded.jpg")
    out = run_dir / cid / variant
    out.mkdir(parents=True, exist_ok=True)
    res = {"case_id": cid, "split": truth_doc["split"], "variant": variant, "stages": {}}
    t0 = time.time()
    try:
        obs, spec = stage_extract(img, pub_spec)
        _dump(obs, out / "observation.json")
        res["stages"]["extract"] = {"status": obs["status"], "seconds": round(time.time() - t0, 3)}
        rs, text = stage_relations(obs, spec)
        _dump(rs, out / "relations.json")
        _dump(text, out / "relations_text.json")
        (out / "relations_text.txt").write_text("\n".join(s["text"] for s in text["sentences"]) + "\n", encoding="utf-8")
        tc = RL.check_text(rs, text)
        _dump(tc, out / "text_check.json")
        res["stages"]["relations"] = {"n": len(rs["relations"]), "text_ok": tc["ok"]}
        ev_ext = EV.evaluate_extraction(obs, rs, [o for o in truth], spec, expected)
        recs = {}
        for level in ("metric", "coarse"):
            t1 = time.time()
            rc = stage_reconstruct(out / "relations.json", pub_spec, level)
            _dump(rc, out / f"recon_{level}.json")
            if rc.get("objects"):
                _dump(RC.to_scene_json(rc["objects"] + rc.get("anchors", []), spec), out / f"recon_{level}_scene.json")
            res["stages"][f"recon_{level}"] = {"status": rc["status"], "seconds": round(time.time() - t1, 3)}
            recs[level] = (rc, EV.evaluate_reconstruction(rc, rs, truth, spec, expected, level))
        ev = {"eval_version": EVAL_VERSION, "case_id": cid, "variant": variant, "extraction": ev_ext,
              "recon_metric": recs["metric"][1], "recon_coarse": recs["coarse"][1], "text_check": tc}
        _dump(ev, out / "eval.json")
        _images(out, truth, spec, obs, recs, ev, cid, variant, img)
        res.update({"complete": True, "extraction_pass": ev_ext["pass"], "recon_metric_pass": recs["metric"][1]["pass"],
                    "recon_coarse_feasible": recs["coarse"][1]["pass"], "text_ok": tc["ok"],
                    "ext_max_pos_err_m": ev_ext["max_pos_err_m"], "ext_max_yaw_err_deg": ev_ext["max_yaw_err_deg"],
                    "recon_max_pos_err_m": recs["metric"][1].get("max_pos_err_m"), "recon_max_yaw_err_deg": recs["metric"][1].get("max_yaw_err_deg"),
                    "coarse_max_pos_err_m": recs["coarse"][1].get("max_pos_err_m"),
                    "n_relations": len(rs["relations"]),
                    "rel_within": sum(1 for r in ev_ext["relation_errors"] if r["status"] == "within"),
                    "rel_evaluable": sum(1 for r in ev_ext["relation_errors"] if r["status"] != "not_evaluable"),
                    "metric_sat": f"{recs['metric'][1].get('relations_satisfied')}/{recs['metric'][1].get('relations_evaluable')}",
                    "coarse_sat": f"{recs['coarse'][1].get('relations_satisfied')}/{recs['coarse'][1].get('relations_evaluable')}",
                    "metric_preserved": recs["metric"][1].get("preservation"), "coarse_preserved": recs["coarse"][1].get("preservation"),
                    "set_agreement": {k: v for k, v in ev_ext["relation_set_agreement"].items() if k.startswith("n_")},
                    "obs_issues": obs["issues"], "unresolved": [u["detail"] for u in recs["metric"][0].get("unresolved", [])],
                    "coarse_dof": {k: v["pos_spread_m"] for k, v in (recs["coarse"][0].get("dof") or {}).items()},
                    "metric_status": recs["metric"][0]["status"], "coarse_status": recs["coarse"][0]["status"]})
    except Exception as e:  # noqa: BLE001 失敗は落とさず記録する
        res.update({"complete": False, "error": f"{type(e).__name__}: {e}", "traceback": traceback.format_exc()})
    res["seconds"] = round(time.time() - t0, 3)
    log.write(json.dumps({k: res.get(k) for k in ("case_id", "variant", "complete", "extraction_pass", "recon_metric_pass",
                                                     "recon_coarse_feasible", "seconds", "error")}, ensure_ascii=False) + "\n")
    log.flush()
    return res


def _images(out, truth, spec, obs, recs, ev, cid, variant, img):
    rc_m = recs["metric"][0]
    mp = ev["recon_metric"].get("match", {}).get("mapping", {}) if isinstance(ev["recon_metric"], dict) else {}
    tm = {o["id"]: o for o in truth}
    anchors = [dict(o, label=o["id"]) for o in truth if o["role"] == "anchor"]
    truth_mov = [o for o in truth if o["role"] == "movable"]
    if rc_m.get("objects"):
        links = [((o["x"], o["z"]), (tm[mp[o["id"]]]["x"], tm[mp[o["id"]]]["z"])) for o in rc_m["objects"] if o["id"] in mp]
        RD.render_labeled(anchors + _img_objs(rc_m["objects"]), spec, out / "recon_metric.png",
                          title=f"{cid}/{variant}: reconstruction from relations (metric level)")
        RD.render_labeled(anchors + _img_objs(rc_m["objects"], mp), spec, out / "compare_metric.png", faint=truth_mov, links=links,
                          title=f"{cid}/{variant}: faint = original, solid = reconstructed (label pred=truth), line = matched pair",
                          notes=f"max pos err {ev['recon_metric'].get('max_pos_err_m')} m, max yaw err {ev['recon_metric'].get('max_yaw_err_deg')} deg, "
                                f"status {rc_m['status']}")
    rc_c = recs["coarse"][0]
    for k, alt in enumerate(rc_c.get("alternatives", [])[:3]):
        RD.render_labeled(anchors + _img_objs(alt["objects"]), spec, out / f"recon_coarse_alt{k + 1}.png", faint=truth_mov,
                          title=f"{cid}/{variant}: coarse-level alternative {k + 1} (faint = original); satisfies the coarse relations")
    pred = [{"id": d["obs_id"], "type": d["type"], "x": d["metric"]["x"], "z": d["metric"]["z"], "yaw_deg": d["metric"]["yaw_deg"],
             "yaw_axis_deg": d["metric"]["yaw_axis_deg"], "yaw_status": "resolved" if d["metric"]["yaw_deg"] is not None else "axis_only"}
            for d in obs["objects"] if d.get("role") == "movable"]
    RD.render_labeled(anchors + _img_objs(pred), spec, out / "extracted.png", faint=truth_mov,
                      title=f"{cid}/{variant}: objects measured from image pixels (faint = original)")
    if (out / "recon_metric.png").exists():
        RD.side_by_side([img, out / "recon_metric.png"], out / "input_vs_recon.png")


def _env():
    files = sorted((BACK / "plaza_backend" / "spatial").glob("*.py")) + [Path(__file__)]
    return {"python": sys.version.split()[0], "numpy": np.__version__, "pillow": PIL.__version__, "platform": platform.platform(),
            "versions": {"spec": SPEC_VERSION, "obs": OBS_VERSION, "rel": REL_VERSION, "policy": REL_POLICY, "text": TEXT_VERSION,
                         "recon": RECON_VERSION, "eval": EVAL_VERSION, "pref": PREF_VERSION},
            "code_sha256": {str(p.relative_to(ROOT)): _sha(p) for p in files},
            "api": "none (no LLM/VLM call; PLAZA_API_DISABLED not needed but set by the runner command)"}


def freeze_files():
    fs = sorted((BACK / "plaza_backend" / "spatial").glob("*.py")) + [Path(__file__), OUT / "protocol" / "eval_protocol_step1_v1.json"]
    fs += sorted(p for p in CASES.rglob("*") if p.is_file())
    return fs


def do_freeze(args):
    files = {str(p.relative_to(ROOT)): _sha(p) for p in freeze_files()}
    fid = "sc1-" + hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:12]
    rec = {"freeze_id": fid, "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "files": files,
           "note": "確認例の実行前に固定。以後、コード・評価条件・例を変えたら確認例は実行しない（変えた場合は別版・確認例は開発データ扱い）"}
    _dump(rec, OUT / "freeze" / f"freeze_{fid}.json")
    print(fid)
    return 0


def check_freeze():
    recs = sorted((OUT / "freeze").glob("freeze_*.json"))
    if not recs:
        return False, ["no freeze record"], None
    rec = json.loads(recs[-1].read_text(encoding="utf-8"))
    now = {str(p.relative_to(ROOT)): _sha(p) for p in freeze_files()}
    diff = [k for k in sorted(set(now) | set(rec["files"])) if now.get(k) != rec["files"].get(k)]
    return not diff, diff, rec["freeze_id"]


def do_run(args):
    if args.split == "confirm":
        ok, diff, fid = check_freeze()
        if not ok:
            print("凍結と一致しないため確認例を実行しない:", diff[:10])
            return 2
    else:
        fid = None
    idx = json.loads((CASES / "index.json").read_text(encoding="utf-8"))
    run_id = f"{args.split}_{time.strftime('%Y%m%d_%H%M%S')}"
    run_dir = OUT / "runs" / run_id
    run_dir.mkdir(parents=True)
    _dump(dict(_env(), run_id=run_id, split=args.split, freeze_id=fid, command=" ".join(sys.argv)), run_dir / "env.json")
    results = []
    with open(run_dir / "run_log.jsonl", "w", encoding="utf-8") as log:
        for c in idx["cases"]:
            if c["split"] != args.split:
                continue
            for v in c["variants"]:
                results.append(run_case(CASES / c["case_id"], v, run_dir, log))
                # JSON 補助経路（別経路・別集計）
            results.append(run_aux(CASES / c["case_id"], run_dir, log))
    _dump(results, run_dir / "results.json")
    _summary(results, run_dir, args.split, fid)
    print(run_dir)
    return 0


def run_aux(c_dir, run_dir, log):
    """JSON補助経路: 正解配置JSONから直接関係を作る（画像を通らない）。画像経路とは別に集計する。"""
    cid = c_dir.name
    truth = json.loads((c_dir / "truth" / "layout.json").read_text(encoding="utf-8"))["objects"]
    expected = json.loads((c_dir / "truth" / "expected.json").read_text(encoding="utf-8"))["expected"]
    spec = json.loads((c_dir / "public" / "spec.json").read_text(encoding="utf-8"))
    out = run_dir / cid / "json_aux"
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    res = {"case_id": cid, "variant": "json_aux", "path": "json_aux"}
    try:
        rs = RL.build_relations(RL.grounded_from_layout(truth, spec), spec, {"kind": "layout_json_aux"})
        _dump(rs, out / "relations.json")
        text = RL.relation_text(rs)
        _dump(text, out / "relations_text.json")
        tc = RL.check_text(rs, text)
        aux_exp = dict(expected, inventory_unplaced=expected.get("inventory_unplaced", {}))
        ev = {}
        for level in ("metric", "coarse"):
            rc = RC.reconstruct(rs, spec, level=level)
            _dump(rc, out / f"recon_{level}.json")
            ev[level] = EV.evaluate_reconstruction(rc, rs, [dict(o) for o in truth], spec, aux_exp, level)
        _dump(ev, out / "eval.json")
        res.update({"complete": True, "text_ok": tc["ok"], "n_relations": len(rs["relations"]), "recon_metric_pass": ev["metric"]["pass"],
                    "recon_coarse_feasible": ev["coarse"]["pass"], "recon_max_pos_err_m": ev["metric"].get("max_pos_err_m"),
                    "recon_max_yaw_err_deg": ev["metric"].get("max_yaw_err_deg"), "metric_status": ev["metric"]["status"],
                    "coarse_max_pos_err_m": ev["coarse"].get("max_pos_err_m")})
    except Exception as e:  # noqa: BLE001
        res.update({"complete": False, "error": f"{type(e).__name__}: {e}", "traceback": traceback.format_exc()})
    res["seconds"] = round(time.time() - t0, 3)
    log.write(json.dumps({k: res.get(k) for k in ("case_id", "variant", "complete", "recon_metric_pass", "seconds", "error")}, ensure_ascii=False) + "\n")
    return res


def _summary(results, run_dir, split, fid):
    img = [r for r in results if r.get("variant") != "json_aux"]
    aux = [r for r in results if r.get("variant") == "json_aux"]
    L = [f"# ステップ1 実行結果（{split}）", "", f"- run: `{run_dir.name}`、凍結: {fid or '（開発例は凍結不要）'}",
         "- 処理: 画像（実画素）→観測→関係JSON・短文→再構成（metric / coarse）→評価。API 呼び出しなし。", "",
         "## 画像経路", "",
         "| case | variant | 完走 | ①抽出 | 抽出 最大位置誤差m | 最大yaw誤差° | 関係の誤差内 | ②metric充足 | ③metric再現 | 復元 最大位置誤差m | 最大yaw誤差° | coarse充足 | coarse 最大位置差m | 未解決・注記 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in img:
        if not r.get("complete"):
            L.append(f"| {r['case_id']} | {r['variant']} | ✗ | – | – | – | – | – | – | – | – | – | – | error: {r.get('error')} |")
            continue
        un = "; ".join(r.get("unresolved", []) + [i for i in r.get("obs_issues", [])])
        L.append(f"| {r['case_id']} | {r['variant']} | ✓ | {'合格' if r['extraction_pass'] else '不合格'} | {r['ext_max_pos_err_m']} | {r['ext_max_yaw_err_deg']} | "
                 f"{r['rel_within']}/{r['rel_evaluable']} | {r['metric_sat']} | {'合格' if r['recon_metric_pass'] else '不合格'} | {r['recon_max_pos_err_m']} | "
                 f"{r['recon_max_yaw_err_deg']} | {r['coarse_sat']} | {r['coarse_max_pos_err_m']} | {un or '–'} |")
    L += ["", "## JSON補助経路（正解JSONから直接。画像経路の証拠ではない）", "",
          "| case | 完走 | 関係数 | ③metric再現 | 最大位置誤差m | 最大yaw誤差° | coarse 最大位置差m |", "|---|---|---|---|---|---|---|"]
    for r in aux:
        if not r.get("complete"):
            L.append(f"| {r['case_id']} | ✗ | – | – | – | – | error: {r.get('error')} |")
            continue
        L.append(f"| {r['case_id']} | ✓ | {r['n_relations']} | {'合格' if r['recon_metric_pass'] else '不合格'} | {r['recon_max_pos_err_m']} | "
                 f"{r['recon_max_yaw_err_deg']} | {r['coarse_max_pos_err_m']} |")
    n = len(img)
    L += ["", "## 集計（画像経路）", "",
          f"- 完走 {sum(1 for r in img if r.get('complete'))}/{n}、①抽出合格 {sum(1 for r in img if r.get('extraction_pass'))}/{n}、"
          f"③metric再現合格 {sum(1 for r in img if r.get('recon_metric_pass'))}/{n}、coarse充足 {sum(1 for r in img if r.get('recon_coarse_feasible'))}/{n}、"
          f"短文整合 {sum(1 for r in img if r.get('text_ok'))}/{n}",
          "- 完走（処理が最後まで動いた）と品質（事前に固定した許容誤差内）は別に判定している。",
          "- coarse は短文と同じ粗さの関係だけから解いた別配置で、元配置との差は判定に使わない（自由度の確認）。"]
    (run_dir / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- JSON レベルの検証（入力層）
def validation_checks(args):
    """関係JSONへ欠損・矛盾・漏洩・衝突・敷地外を人工的に入れ、入力層・再構成が成功扱いにしないことを確認する。"""
    c_dir = CASES / "dev_basic"
    spec = json.loads((c_dir / "public" / "spec.json").read_text(encoding="utf-8"))
    obs, _ = stage_extract(c_dir / "public" / "input.png", c_dir / "public" / "spec.json")
    base, _ = stage_relations(obs, spec)
    out_dir = OUT / "validation_checks"
    out_dir.mkdir(parents=True, exist_ok=True)
    checks = []

    def run(name, rs, expect):
        rc = RC.reconstruct(rs, spec, level="metric", params={"starts": 24, "iters": 400})
        sev = sorted({i["code"] for i in rc["issues"]})
        ok = expect(rc)
        checks.append({"check": name, "status": rc["status"], "issue_codes": sev, "geometry_violations": rc.get("geometry_violations"),
                       "expected_behavior_met": bool(ok)})
        _dump(rc, out_dir / f"{name}.json")
    rs = copy.deepcopy(base)
    del rs["relations"][0]["quantities"]["distance_m"]["metric"]["center"]
    run("missing_value", rs, lambda rc: rc["status"] == "invalid_input")
    rs = copy.deepcopy(base)
    rs["relations"][0]["quantities"]["distance_m"]["value"] = None
    rs["relations"][0]["quantities"]["distance_m"]["metric"]["center"] = float("nan")
    run("nan_value", rs, lambda rc: rc["status"] == "invalid_input")
    rs = copy.deepcopy(base)
    for o in rs["objects"]:
        if o["role"] == "movable":
            o["x"], o["z"] = 1.0, 1.0
    run("leak_coordinates", rs, lambda rc: rc["status"] == "invalid_input")
    rs = copy.deepcopy(base)
    dup = copy.deepcopy(rs["relations"][0])
    dup["rid"] = "r900"
    for lvl in ("metric", "coarse"):
        dup["quantities"]["distance_m"][lvl]["center"] = 5.0
    dup["quantities"]["distance_m"]["value"] = 5.0
    rs["relations"].append(dup)
    run("contradiction_duplicate", rs, lambda rc: rc["status"] == "conflict")
    rs = copy.deepcopy(base)
    tri = copy.deepcopy(rs["relations"][0])
    tri["rid"] = "r901"
    tri["reference"] = {"kind": "object", "id": "T2"}
    for lvl in ("metric", "coarse"):
        tri["quantities"]["distance_m"][lvl]["center"] = 15.0
    tri["quantities"]["distance_m"]["value"] = 15.0
    rs["relations"].append(tri)
    run("contradiction_triangle", rs, lambda rc: rc["status"] == "conflict")
    rs = copy.deepcopy(base)
    for r in rs["relations"]:
        if r["type"] == "distance" and r["subject"] == "bench#1":
            for lvl in ("metric", "coarse"):
                r["quantities"]["distance_m"][lvl]["center"] = 0.3
    run("forced_overlap", rs, lambda rc: rc["status"] in ("geometry_violation", "unsatisfied_relations", "conflict"))
    rs = copy.deepcopy(base)
    for r in rs["relations"]:
        if r["subject"] == "bench#1" and r["type"] == "distance":
            for lvl in ("metric", "coarse"):
                r["quantities"]["distance_m"][lvl]["center"] = 6.5
        if r["subject"] == "bench#1" and r["type"] == "direction":
            for lvl in ("metric", "coarse"):
                r["quantities"]["bearing_deg"][lvl]["center"] = 0.0
    run("forced_outside", rs, lambda rc: rc["status"] in ("geometry_violation", "unsatisfied_relations", "conflict"))
    rs = copy.deepcopy(base)
    rs["relations"] = [r for r in rs["relations"] if not (r.get("subject") == "bench#2" and r["type"] in ("distance", "direction"))]
    run("no_position_relation", rs, lambda rc: any(u["id"] == "bench#2" for u in rc.get("unplaced", [])))
    _dump({"base_case": "dev_basic (image path relations)", "checks": checks}, out_dir / "summary.json")
    for c in checks:
        print(c)
    return 0 if all(c["expected_behavior_met"] for c in checks) else 1


def preference_example(args):
    """次段階への接続例: 観測関係 → 人物別の希望の候補（未確認）→ 本人確認の追記。実験ではない。"""
    rs = json.loads(sorted((OUT / "runs").glob("dev_*"))[-1].joinpath("dev_multi_sym", "clean", "relations.json").read_text(encoding="utf-8"))
    cands = PF.candidates_from_relset(rs, "P1", "dev_multi_sym/clean")
    conf = PF.revise(cands[0], action="confirm", by="P1", utterance_id="u-example-1", note="例: 本人が『木の北側に約2.5m』を希望として確認",
                     now="2026-12-05T00:00:00+0900")
    acc = PF.acceptance_record("prop-example-1", "P1", "hold", utterance_id="u-example-2", unmet_pref_ids=[cands[1]["pref_id"]])
    _dump({"note": "スキーマ例（person-pref-v0、暫定）。値は dev_multi_sym の観測関係。確認・受容の発話は架空の例で、実験データではない",
           "candidates_head": cands[:3], "after_confirm": conf, "acceptance_example": acc, "n_candidates": len(cands)},
          OUT / "handoff" / "preference_schema_example.json")
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make-cases")
    m.add_argument("--force", action="store_true")
    r = sub.add_parser("run")
    r.add_argument("--split", choices=["dev", "confirm"], required=True)
    sub.add_parser("freeze")
    sub.add_parser("validation-checks")
    sub.add_parser("preference-example")
    a = ap.parse_args()
    return {"make-cases": make_cases, "run": do_run, "freeze": do_freeze, "validation-checks": validation_checks,
            "preference-example": preference_example}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
