"""pw-dev-v21: 候補集合 CS2 の妥当性と実際の支援処理への接続（依頼【5】。V21-5）。研究 API を使わない。全候補の測定は作り直さない（v20 の保存した表を読む）。

  cs2   … (1) 実効尺度（旧 4 項目・地表別・v13 の項目の満足度の下限と上限）を CS0・CS1・CS2 で比べる（v20 の same_settings.norm は空の辞書どうしの比較だった）
          (2) v20 の保存した候補別の表（evaluator_only/v4/）で、CS1 と CS2 の共通候補の測定値・満足度、物理量の改善と満足度の改善（尺度の頭打ち）
          (3) 公開環境そのものを CS2 の定義から作った場合（env21）の候補が、v20 の保存した CS2 の候補と同じか
          (4) FH と B: 公開入力・操作の仕様・形の候補、CS2 だけの候補の操作を FH の検証に通した時の配置と測定
          (5) 追加した舗装の形を適用する局所対照（機構の確認。注入で舗装の形の候補だけを残す）: 適用後の領域・物体 ID・公開配置図・数量・次巡・再開。FH が同じ形を提案した場合
          (6) 独立評価の候補集合と、実際の支援の候補集合の対応（同じ環境・基準案・名指し → 同じ数・同じ集合のハッシュ）
  child … 中断と再開の確認用の子プロセス
"""
import copy
import hashlib
import json
import lzma
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v20_turns as TU  # noqa: E402  読むだけ（台本・模擬の本人役）
import spatial_step2_pw_v21 as M  # noqa: E402
import spatial_step2_pw_v21_env as EN  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w9 import surface9 as SF9  # noqa: E402
from plaza_backend.consensus_w10.pipeline10 import surface_evaluator  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import fh13 as FH13  # noqa: E402
from plaza_backend.consensus_w13 import measures13 as M13  # noqa: E402
from plaza_backend.consensus_w13 import permissions13 as P13  # noqa: E402
from plaza_backend.consensus_w13 import roles13 as RL13  # noqa: E402
from plaza_backend.consensus_w14.keys14 import state_key  # noqa: E402
from plaza_backend.consensus_w19 import config19 as C19  # noqa: E402
from plaza_backend.consensus_w19 import runner19 as RN19  # noqa: E402
from plaza_backend.consensus_w20 import runner20 as RN20  # noqa: E402

R18, R19, EV20 = EN.R18, EN.R19, EN.EV20
V, H, CF = M.V, R18.H, EV20.CF
FILES_C = M.FILES + (__file__, EN.__file__)
IMPL_C = ("python-backend/analysis/spatial_step2_pw_v21_cs2.py", "python-backend/analysis/spatial_step2_pw_v21_env.py", "python-backend/plaza_backend/consensus_w21/support21.py")
TMP5 = M.TMP / "v5_cs2"
T20 = M.OUT20 / "runs" / "pw-v20-20261222a" / "evaluator_only" / "v4"
ITEMS = EV20.ITEMS
CELLS = [(cs, b) for cs in ("CS0", "CS1", "CS2") for b in ("P000", "P001")]

COND = {
    "request": "【5】（RES-07・IMP-05）",
    "purpose": "自然対話の候補集合の第一候補 CS2 を両場面で使う場合の妥当性を、保存した候補別の表の読み直しと、追加形の適用の局所対照（機構の確認）で確かめる。FH と B を同じ公開環境で比べるために、公開環境そのものを CS2 の定義から作る（env21）",
    "materials": {"saved_tables": "v20 の evaluator_only/v4/cands_{CS0,CS1,CS2}_{P000,P001}.json.xz（読むだけ。測定は作り直さない）", "env21": "公開環境を CS の定義の spec から作る（場面・FH の検証・描画・候補の列挙が同じ spec）。v20 は実行環境が CS0、候補集合だけ CS2 だった",
                  "dialogues": "台本の本人役・模擬の I′・模擬の FH・runner20・support21（B）。注入（舗装の形への切替を含む候補だけを残す）は機構の確認で、自然な選択の結果ではない"},
    "denominators": {"cells": [f"{c}|{b}" for c, b in CELLS], "items": len(ITEMS), "scale_contexts": ["env21:CS0", "env21:CS1", "env21:CS2", "v20_schedule:CS1", "v20_schedule:CS2"], "fh_sample": "CS2 だけの候補（P000 から）のうち、舗装の形の切替 1 操作の全てと、2 操作の候補を 200 件おきに抽出",
                     "dialogues": ["PV_B（P001 の候補を舗装の形の切替を含むものだけにする）", "PV_B の中断と再開（適用の後・状態の保存の前）", "PV_FH（FH が同じ舗装の形を提案）"]},
    "expected": {"scales": "5 つの文脈で、旧 4 項目・地表別・v13 の項目の下限と上限が同じ", "common": "CS1 と CS2 の共通候補の測定値・満足度が全件で同じ", "capped": "物理量は増えるが満足度が増えない候補のある項目を列挙する（東の設置区画は尺度の上限 6 で頭打ち）",
                 "env21_candidates": "env21(CS2) の P000 からの候補は、v20 の保存した CS2|P000 と同じ数・同じ操作の署名・同じ物理配置の鍵", "fh": "FH の公開入力に舗装の形 49 が入り、抽出した候補の操作は全て FH の検証で成立し、配置と測定が B の候補と同じ",
                 "PV_B": "P001 が舗装の形の適用で有効案になる。適用後の領域の形が追加形、物体 ID の集合は操作の分だけ変わり、公開配置図と数量（舗装の面積 > 0）が同じ配置から作られ、P002 は P001 を基準案に候補を列挙して進む",
                 "resume": "再開の結果（配置の鍵の列・終了）が中断なしと同じ。適用の二重の記録なし", "PV_FH": "FH の提案が有効案になり、物理配置の鍵が B の P001 と同じ", "eval_set": "評価側の列挙が支援の記録の候補数・集合のハッシュと同じ"},
    "criteria": ["K1 実効尺度（旧 4 項目・地表別・v13 の項目）が CS0・CS1・CS2 と v20 の作り方の全ての文脈で同じ", "K2 保存した表で、CS1 と CS2 の共通候補の測定値と満足度が全件で同じ（P000・P001）",
                 "K3 物理量の改善と満足度の改善を、6 区画 × 尺度のある全項目で数え、頭打ちの項目を列挙した", "K4 env21(CS2) の P000 からの候補が v20 の保存した CS2|P000 と同じ（数・操作の署名・物理配置の鍵）。打ち切りなし",
                 "K5 FH の公開入力と操作の仕様が B の環境と同じで、抽出した CS2 だけの候補の操作が全て FH の検証で成立し、物理配置の鍵と測定値が B の候補と同じ",
                 "K6 PV_B: 追加した舗装の形が適用され、領域・物体 ID・公開配置図・公開の数量・次巡の基準案と候補の列挙がつながる", "K7 PV_B の中断と再開の結果が中断なしと同じで、適用の二重の記録がない",
                 "K8 PV_FH: FH が同じ形を提案すると有効案になり、物理配置の鍵が B の P001 と同じ", "K9 評価側の候補の列挙（同じ環境・基準案・名指し）が、支援の記録の候補数・集合のハッシュと同じ（P001・P002 の両方）",
                 "K10 芝生と舗装面の併存・両面積の増加・人物別の希望の改善を別々に数えた（保存した表）"],
    "not_claimed": "機構の確認。注入した対話の選択は自然な選択ではない。CS2 の採用は判断事項。新しい物体・3 編集の探索・尺度と選択規則の変更はしていない",
}


def _sha(o):
    return hashlib.sha256(B.canonical(o).encode("utf-8")).hexdigest()[:16]


def scales_of(cx):
    ev = cx["ev"]
    sf = cx.get("surface")
    ev_use = surface_evaluator(ev, cx["scene"], sf)
    ev13 = M13.Evaluator13(ev_use, cx["scene"], SF9.SurfaceModel(cx["scene"], annotations=(sf or {}).get("annotations"), overlays=(sf or {}).get("overlays"), scopes=ev.rv.scopes), scopes=ev.rv.scopes)
    tab = {"base": {k: [v["lo"], v["hi"]] for k, v in ev.norm.items()}, "surface": {k: [v["lo"], v["hi"]] for k, v in ev_use.surface_norm.items()}, "v13": {k: [v["lo"], v["hi"]] for k, v in ev13.norm13.items()}}
    return tab, ev13


def contexts():
    out = {}
    for cs in ("CS0", "CS1", "CS2"):
        E = EN.env21(cs)
        cfg = dict(E["cfg"], apply_mode="B", max_proposals=None)
        sched = C19.ScheduledEnv19(EN13.PublicEnv13(E["spec"], cfg, name="E13_base"), cfg, [(0, cs, None, EN13.provider13(log={}))])
        out[f"env21:{cs}"] = sched.context_provider()([])
    for cs in ("CS1", "CS2"):
        spec, meta, cfg = H.env_cfg(EN.PERSONS, "E13_base", 4, None)
        sched = C19.ScheduledEnv19(EN13.PublicEnv13(spec, cfg, name="E13_base"), cfg, [(0, cs, EV20.spec_for(cs), EN13.provider13(log={}))])
        out[f"v20_schedule:{cs}"] = sched.context_provider()([])
    return out


def load_table(cs, b):
    return json.load(lzma.open(T20 / f"cands_{cs}_{b}.json.xz", "rt", encoding="utf-8"))


def s_fn(ev13):
    def f(v, item):
        if v is None:
            return None
        try:
            return ev13.s_of(float(v), item)
        except Exception:  # noqa: BLE001
            return None
    return f


def table_stats(ev13):
    """保存した表の読み直し: 共通候補の一致、物理量の改善と満足度の改善。"""
    s = s_fn(ev13)
    tabs = {(cs, b): load_table(cs, b) for cs, b in CELLS}
    common, improve, lp = {}, {}, {}
    for b in ("P000", "P001"):
        r1 = {tuple(r["sig"]): r for r in tabs[("CS1", b)]["rows"]}
        r2 = {tuple(r["sig"]): r for r in tabs[("CS2", b)]["rows"]}
        both = sorted(set(r1) & set(r2))
        same_v = sum(1 for k in both if r1[k]["v"] == r2[k]["v"])
        same_s = sum(1 for k in both if [s(v, it) for v, (it, _) in zip(r1[k]["v"], ITEMS)] == [s(v, it) for v, (it, _) in zip(r2[k]["v"], ITEMS)])
        common[b] = {"n_cs1": len(r1), "n_cs2": len(r2), "n_common": len(both), "n_same_values": same_v, "n_same_satisfaction": same_s, "n_cs2_only": len(set(r2) - set(r1)), "n_cs1_only": len(set(r1) - set(r2))}
    for (cs, b), t in tabs.items():
        rows, base = t["rows"], t["base"]
        cell = {}
        for i, (it, sc) in enumerate(ITEMS):
            vb = base[i]
            sb = s(vb, it)
            n_phys = sum(1 for r in rows if r["v"][i] is not None and vb is not None and r["v"][i] > vb + 1e-9)
            n_sat = sum(1 for r in rows if sb is not None and s(r["v"][i], it) is not None and s(r["v"][i], it) > sb + 1e-12) if sb is not None else None
            cell[f"{it}@{sc or 'site'}"] = {"base_value": vb, "base_satisfaction": None if sb is None else round(sb, 4), "n_phys_improved": n_phys, "n_sat_improved": n_sat, "has_scale": sb is not None,
                                           "capped": (n_sat is not None and n_phys > n_sat), "max_value": max((r["v"][i] for r in rows if r["v"][i] is not None), default=None)}
        improve[f"{cs}|{b}"] = cell
        il, ip = [i for i, x in enumerate(ITEMS) if x == ("lawn_area", "中央")][0], [i for i, x in enumerate(ITEMS) if x == ("surf_paved", "中央")][0]
        lp[f"{cs}|{b}"] = {"n": len(rows), "n_both_positive": sum(1 for r in rows if (r["v"][il] or 0) > 0 and (r["v"][ip] or 0) > 0), "n_both_increase": sum(1 for r in rows if (r["v"][il] or 0) > (base[il] or 0) + 1e-9 and (r["v"][ip] or 0) > (base[ip] or 0) + 1e-9),
                           "n_lawn_increase": sum(1 for r in rows if (r["v"][il] or 0) > (base[il] or 0) + 1e-9), "n_paved_increase": sum(1 for r in rows if (r["v"][ip] or 0) > (base[ip] or 0) + 1e-9), "base_lawn": base[il], "base_paved": base[ip]}
    return common, improve, lp, tabs


def env21_vs_saved(tabs):
    E = EN.env21("CS2")
    cands, cx, meta = EN.enumerate21(E)
    saved = tabs[("CS2", "P000")]
    a = sorted((tuple(map(str, EV20.CS.op_sig(c))), c["physical_key"]) for c in cands)
    b = sorted((tuple(r["sig"]), r["phys"]) for r in saved["rows"])
    return {"n_env21": len(cands), "n_saved": len(saved["rows"]), "same_sig_and_physical": a == b, "meta": meta, "saved_set_hash": saved["meta"]["set_hash"], "set_hash_same": meta["set_hash"] == saved["meta"]["set_hash"]}, cands, cx


def fh_vs_b(cands):
    E = EN.env21("CS2")
    sc, st0 = E["sc"], SW.State.from_json(E["st0"])
    fh_in = FH13.public_input(sc, E["st0"], [], [], 0, "P000", None)
    pv_in = sorted(k for r in fh_in["regions"] if r["id"] == "R_pave" for k in (r.get("variants") or {}) if k.startswith("pv_"))
    spec_pv = sorted(k for r in E["st0"]["regions"] if r["id"] == "R_pave" for k in (r.get("variants") or {}) if k.startswith("pv_"))
    ops_same = B.canonical({k: v for k, v in fh_in["operations"].items() if k not in ("fhops_version", "geometry_details")}) == B.canonical(P13.public_op_spec(sc, st0))     # FH の入力は、権限の公開仕様に版と幾何の説明を足したもの
    pv = [c for c in cands if any(str(o.get("variant") or "").startswith("pv_") for o in c["ops"])]
    one = [c for c in pv if c["n_edits"] == 1]
    two = [c for c in pv if c["n_edits"] == 2][::200]
    Mz = E["measurer"]
    n_ok = n_phys = n_meas = 0
    fails = []
    for c in one + two:
        ops = [{k: v for k, v in o.items() if v is not None and k in ("op", "type", "id", "slot", "variant")} for o in c["ops"]]
        r = FH13.FO.validate_fh_ops(sc, st0, ops)
        if not r.get("ok"):
            fails.append({"n_edits": c["n_edits"], "failure": r.get("failure")})
            continue
        n_ok += 1
        n_phys += int(CA.physical_key(r["state"]) == c["physical_key"])
        a, b = CF.strip_variants(r["state"].to_json()), CF.strip_variants(c["state"])
        n_meas += int(all(Mz.value(a, it, s_) == Mz.value(b, it, s_) for it, s_ in ITEMS[:8]))
    return {"n_pv_in_fh_input": len(pv_in), "n_pv_in_env": len(spec_pv), "pv_names_same": pv_in == spec_pv, "op_spec_same_as_permissions": ops_same, "edit_permissions_same": B.canonical(E["public_scene"]["edit_permissions"]) == B.canonical(E["vocab14"]["edit_permissions"]),
            "n_cs2_only_candidates": len(pv), "n_sample": len(one) + len(two), "n_single_op": len(one), "n_fh_valid": n_ok, "n_same_physical": n_phys, "n_same_measure": n_meas, "fh_failures": fails[:5]}


def run_pv(run_dir, method, opts):
    """追加形の適用の対話（PV）。opts: inject・stop_at・fh_ops（FH の 1 回目の提案の操作）。"""
    run_dir = Path(run_dir)
    E = EN.env21("CS2")
    ledger = RL13.TempLedger(run_dir / "ledgers" / f"PV_{method}.jsonl")
    T_ = RN19.Transport19(ledger, R18.markers18(), max_attempts=2, budget=R19.BUDGET0)
    rec = R18.Recorder18(run_dir / "mock_calls" / f"PV_{method}.jsonl")
    keep = []
    good = R19.fh_mock19()

    def fh(body, a):
        if opts.get("fh_ops") and len(body["proposals"]) == 0:
            return {"text": json.dumps({"status": "proposed", "ops": opts["fh_ops"], "reason": "模擬の理由（舗装の形の切替）"}, ensure_ascii=False)}
        return good(body, a)
    resp = {"P": rec.wrap("P", TU.persona_mock20(TU.SCRIPTS20["normal"])), "I": rec.wrap("I", R18.iprime_mock18(TU.textmap20())), "FH": rec.wrap("FH", fh)}
    sup = EN.support21(E, keep=keep, inject=opts.get("inject"))
    cfg = EN.make_cfg21(E, "PV", method, run_dir, rec, resp, R18.MOCK_PRIVATE18, sup, max_proposals=6, stop_at=opts.get("stop_at"), condition="v21-cs2-pv-control")
    R = RN20.Runner20(cfg, T_)
    s = R.run()
    return {"terminated": s["terminated"], "support": keep}


def child_main(argv):
    run_dir, method, opts = argv[0], argv[1], json.loads(argv[2])
    r = run_pv(run_dir, method, opts)
    (Path(run_dir) / f"result_{method}.json").write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8")


def child(run_dir, method, opts):
    env = dict(os.environ, PLAZA_API_DISABLED="1")
    env.pop("PLAZA_STEP2_REAL_API", None)
    t0 = time.time()
    p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "child", str(run_dir), method, json.dumps(opts, ensure_ascii=False)], cwd=str(HERE.parent), env=env, capture_output=True, text=True)
    return {"returncode": p.returncode, "sec": round(time.time() - t0, 1), "stderr_tail": "\n".join(x for x in (p.stderr or "").splitlines() if "findfont" not in x)[-400:] or None}


def state_of(run_dir, method):
    return json.loads((Path(run_dir) / "states" / f"PV_{method}_state.json").read_text(encoding="utf-8"))


def pv_checks(s, run_dir):
    E = EN.env21("CS2")
    p1 = s["proposals"][0]
    st0, st1 = E["st0"], p1["state"]
    rp0 = next(r for r in st0["regions"] if r["id"] == "R_pave")
    rp1 = next(r for r in st1["regions"] if r["id"] == "R_pave")
    ids0, ids1 = sorted(o["id"] for o in st0["objects"]), sorted(o["id"] for o in st1["objects"])
    img = p1.get("image") or {}
    img_path = Path(run_dir) / img.get("path", "")
    q = p1.get("public_quantities") or {}
    tr1, tr2 = s["support_trace"].get("P001") or {}, s["support_trace"].get("P002") or {}
    return {"attempts": [(a["proposal_id"], a["class"], a["valid"], a["base"]) for a in s["attempt_log"]], "terminated": (s["terminated"] or {}).get("reason"), "P001_ops_text": p1.get("ops_text"),
            "P001_variant": rp1.get("variant"), "P001_variant_is_pv": str(rp1.get("variant") or "").startswith("pv_"), "P000_variant": rp0.get("variant"), "P001_region_shape_area": round(SW.shape_area(rp1["shape"]), 2) if rp1.get("shape") else None,
            "object_ids_added": sorted(set(ids1) - set(ids0)), "object_ids_removed": sorted(set(ids0) - set(ids1)), "image_state_key_same": (img.get("layout_ref") or {}).get("state_key") == p1.get("state_key"),
            "image_file_sha_same": img_path.exists() and hashlib.sha256(img_path.read_bytes()).hexdigest() == img.get("sha256"), "image_env_key_same": (img.get("layout_ref") or {}).get("env_key") == E["env_key"],
            "quantity_paved": (q.get("surf_paved") or {}).get("value"), "measured_paved": E["measurer"].value(st1, "surf_paved", None), "P001_state_key_matches": p1.get("state_key") == state_key(SW.State.from_json(st1)),
            "P002_base": (tr2.get("plan") or [{}])[-1].get("base_id"), "P002_candidate_set": tr2.get("candidate_set"), "P002_candidates": tr2.get("candidates"), "P001_candidate_set": tr1.get("candidate_set"), "P001_candidates": tr1.get("candidates"),
            "P001_injected": tr1.get("injected"), "proposal_state_keys": [p.get("state_key") for p in s["proposals"]], "n_applied_rows": None}


def cmd_cs2(a):
    M.conditions("V21-5_cs2", COND)
    with M.Unit("V21-5_cs2", files=FILES_C, impl_files=IMPL_C, implemented="公開環境を候補集合の定義から作る env21・追加形の適用の注入（support21）・保存した表の読み直し") as u:
        crit, out = {}, {}
        if TMP5.exists():
            shutil.rmtree(TMP5)
        TMP5.mkdir(parents=True)
        # (5) の対話を先に子プロセスで並行して始める（重い）
        from concurrent.futures import ThreadPoolExecutor
        inj = {"P001": {"keep_variant_prefix": "pv_"}}
        ex = ThreadPoolExecutor(3)
        f_full = ex.submit(child, TMP5 / "pv_full", "B", {"inject": inj})
        f_stop = ex.submit(child, TMP5 / "pv_resume", "B", {"inject": inj, "stop_at": "round0:applied_before_state_append"})
        # (1) 実効尺度
        cxs = contexts()
        sc_tabs = {}
        ev13 = None
        for k, cx in cxs.items():
            sc_tabs[k], e_ = scales_of(cx)
            if k == "env21:CS2":
                ev13 = e_
        ref = B.canonical(sc_tabs["env21:CS0"])
        out["scales"] = {"same_as_env21_CS0": {k: B.canonical(v) == ref for k, v in sc_tabs.items()}, "n_items": {q: len(sc_tabs["env21:CS2"][q]) for q in ("base", "surface", "v13")}, "table": sc_tabs["env21:CS2"],
                         "v20_note": "v20 の same_settings.norm は、評価器に norm の欄がなく空の辞書どうしの比較だった"}
        crit[COND["criteria"][0]] = all(out["scales"]["same_as_env21_CS0"].values())
        # (2) 保存した表
        common, improve, lp, tabs = table_stats(ev13)
        out["common_candidates"] = common
        crit[COND["criteria"][1]] = all(v["n_common"] > 0 and v["n_common"] == v["n_same_values"] == v["n_same_satisfaction"] and v["n_cs1_only"] == 0 for v in common.values())
        capped = {cell: sorted(k for k, v in items.items() if v["capped"]) for cell, items in improve.items()}
        out["improvement"] = {cell: {k: {q: v[q] for q in ("base_value", "base_satisfaction", "n_phys_improved", "n_sat_improved", "capped", "max_value")} for k, v in items.items() if v["has_scale"]} for cell, items in improve.items()}
        out["capped_items"] = capped
        out["items_without_scale"] = sorted(k for k, v in improve["CS2|P000"].items() if not v["has_scale"])
        crit[COND["criteria"][2]] = len(improve) == 6 and all(len(v) > 0 for v in out["improvement"].values()) and "setup_units@東" in capped["CS2|P001"]
        out["lawn_paving"] = lp
        crit[COND["criteria"][9]] = all(k in lp for k in ("CS2|P000", "CS2|P001")) and all(set(v) >= {"n_both_positive", "n_both_increase", "n_lawn_increase", "n_paved_increase"} for v in lp.values())
        # (3) env21 の候補
        ev_saved, cands, cx2 = env21_vs_saved(tabs)
        out["env21_vs_saved"] = ev_saved
        crit[COND["criteria"][3]] = ev_saved["n_env21"] == ev_saved["n_saved"] and ev_saved["same_sig_and_physical"] and not ev_saved["meta"]["truncated"]
        # (4) FH と B
        fb = fh_vs_b(cands)
        out["fh_vs_b"] = fb
        crit[COND["criteria"][4]] = (fb["n_pv_in_fh_input"] == 49 and fb["pv_names_same"] and fb["op_spec_same_as_permissions"] and fb["n_sample"] > 0 and fb["n_fh_valid"] == fb["n_sample"] == fb["n_same_physical"] == fb["n_same_measure"])
        # (5) 対話
        r_full, r_stop = f_full.result(), f_stop.result()
        r_res = child(TMP5 / "pv_resume", "B", {"inject": inj})
        s_full, s_res = state_of(TMP5 / "pv_full", "B"), state_of(TMP5 / "pv_resume", "B")
        pv = pv_checks(s_full, TMP5 / "pv_full")
        led_res = [json.loads(x) for x in (TMP5 / "pv_resume" / "ledgers" / "PV_B.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        n_app = {}
        for r_ in led_res:
            if r_.get("status") == "applied":
                n_app[r_["proposal_id"]] = n_app.get(r_["proposal_id"], 0) + 1
        out["PV_B"] = dict(pv, child=r_full, support_sec=[k["sec"] for k in json.loads((TMP5 / "pv_full" / "result_B.json").read_text(encoding="utf-8"))["support"]])
        crit[COND["criteria"][5]] = (r_full["returncode"] == 0 and pv["attempts"][0][1] == "proposed" and pv["attempts"][0][2] and pv["P001_variant_is_pv"] and pv["P000_variant"] in (None, "none") and (pv["P001_region_shape_area"] or 0) > 0
                                     and pv["image_state_key_same"] and pv["image_file_sha_same"] and pv["image_env_key_same"] and (pv["quantity_paved"] or 0) > 0 and abs((pv["quantity_paved"] or 0) - round(pv["measured_paved"] or 0, 1)) < 0.11
                                     and pv["P001_state_key_matches"] and pv["P002_base"] == "P001" and ((pv["P002_candidates"] or {}).get("n") or 0) > 0 and len(pv["attempts"]) >= 2 and pv["attempts"][1][3] == "P001")
        out["PV_B_resume"] = {"returncodes": [r_stop["returncode"], r_res["returncode"]], "same_state_keys": [p.get("state_key") for p in s_res["proposals"]] == pv["proposal_state_keys"], "same_termination": (s_res["terminated"] or {}).get("reason") == pv["terminated"],
                              "applied_rows_per_proposal": n_app, "resumed": s_res.get("resumed"), "stderr": [r_stop["stderr_tail"], r_res["stderr_tail"]]}
        crit[COND["criteria"][6]] = out["PV_B_resume"]["returncodes"] == [19, 0] and out["PV_B_resume"]["same_state_keys"] and out["PV_B_resume"]["same_termination"] and all(v == 1 for v in n_app.values()) and bool(n_app)
        rp1 = next(r for r in s_full["proposals"][0]["state"]["regions"] if r["id"] == "R_pave")
        fh_ops = [{"op": "set_region_variant", "id": "R_pave", "variant": rp1["variant"]}]
        b_ops = s_full["proposals"][0].get("ops_text")
        r_fh = child(TMP5 / "pv_fh", "FH", {"fh_ops": fh_ops})
        s_fh = state_of(TMP5 / "pv_fh", "FH")
        f1 = s_fh["proposals"][0] if s_fh["proposals"] else {}
        b1_state = SW.State.from_json(s_full["proposals"][0]["state"])
        b_only_variant = E_only_variant(s_full["proposals"][0], EN.env21("CS2"))
        out["PV_FH"] = {"returncode": r_fh["returncode"], "attempts": [(a["proposal_id"], a["class"], a["valid"]) for a in s_fh["attempt_log"]], "P001_valid": bool(f1.get("valid")),
                        "P001_variant": next((r.get("variant") for r in (f1.get("state") or {}).get("regions") or [] if r["id"] == "R_pave"), None), "b_P001_ops_text": b_ops, "b_P001_is_single_variant_switch": b_only_variant,
                        "same_physical_as_B": bool(f1.get("state")) and CA.physical_key(SW.State.from_json(f1["state"])) == CA.physical_key(b1_state), "image_has_state_key": ((f1.get("image") or {}).get("layout_ref") or {}).get("state_key") == f1.get("state_key"),
                        "quantity_paved": ((f1.get("public_quantities") or {}).get("surf_paved") or {}).get("value"), "stderr": r_fh["stderr_tail"]}
        crit[COND["criteria"][7]] = (r_fh["returncode"] == 0 and out["PV_FH"]["P001_valid"] and out["PV_FH"]["P001_variant"] == rp1["variant"] and (out["PV_FH"]["same_physical_as_B"] or not b_only_variant) and (out["PV_FH"]["quantity_paved"] or 0) > 0)
        # (6) 評価側の候補集合の対応
        E2 = EN.env21("CS2")
        c1, _, m1 = EN.enumerate21(E2, None, "P000", (pv["P001_candidate_set"] or {}).get("named_ids") or [])
        c2, _, m2 = EN.enumerate21(E2, s_full["proposals"][0]["state"], "P001", (pv["P002_candidate_set"] or {}).get("named_ids") or [])
        out["eval_candidate_set"] = {"P001": {"support_n_before_injection": (pv["P001_candidate_set"] or {}).get("n"), "evaluator_n": m1["n"], "support_n_after_injection": (pv["P001_candidates"] or {}).get("n")},
                                     "P002": {"support_n": (pv["P002_candidates"] or {}).get("n"), "support_set_hash": (pv["P002_candidates"] or {}).get("set_hash"), "evaluator_n": m2["n"], "evaluator_set_hash": m2["set_hash"], "truncated": m2["truncated"], "sec": m2["sec"]},
                                     "cs_recorded": (pv["P002_candidate_set"] or {}).get("cs"), "base_recorded": (pv["P002_candidate_set"] or {}).get("base_id"),
                                     "v20_note": "v20 の独立評価の改善機会は CS0 に固定されていた。v21 は支援の記録（候補集合の名前・基準案・名指し）から同じ環境で列挙する"}
        ec = out["eval_candidate_set"]
        crit[COND["criteria"][8]] = (ec["P001"]["support_n_before_injection"] == ec["P001"]["evaluator_n"] and ec["P002"]["support_n"] == ec["P002"]["evaluator_n"] and ec["P002"]["support_set_hash"] == ec["P002"]["evaluator_set_hash"]
                                     and ec["cs_recorded"] == "CS2" and ec["base_recorded"] == "P001")
        out["timing"] = {"enumerate_P000": ev_saved["meta"], "enumerate_P001": m2, "support_sec_PV_B": out["PV_B"]["support_sec"], "v20_measure_sec_note": "全候補の 23 項目の測定は v20 で 1,234 秒（CS2・P000）。今回は作り直していない"}
        u.criteria = crit
        u.save("v5/v5_cs2.json", M.head("V21-5_cs2", "cs2_validity_and_apply_control", FILES_C, criteria=crit, **out))
        u.findings = [f"実効尺度が同じ文脈 {sum(out['scales']['same_as_env21_CS0'].values())}/{len(sc_tabs)}", f"共通候補 P000 {common['P000']['n_common']}・P001 {common['P001']['n_common']}", f"頭打ちの項目（CS2|P001） {capped['CS2|P001']}",
                      f"FH の検証 {fb['n_fh_valid']}/{fb['n_sample']}", f"PV_B の P001 {pv['P001_ops_text']}"]
        u.unverified = ["自然な選択で追加形が選ばれるか（注入した対照だけ）", "1 班×5 班の本人役の発話での候補の改善機会", "CS2 の採用（判断事項）"]
    M.show(crit)
    print(json.dumps({k: out[k] for k in ("scales", "common_candidates", "capped_items", "lawn_paving", "env21_vs_saved", "fh_vs_b", "PV_B", "PV_B_resume", "PV_FH", "eval_candidate_set")}, ensure_ascii=False, default=str)[:7000])


def E_only_variant(prop, E):
    """B の P001 が舗装の形の切替 1 操作だけか（FH の同じ 1 操作と物理配置を比べられるか）。"""
    st0, st1 = E["st0"], prop["state"]
    same_objs = sorted((o["id"], o["type"], round(o["x"], 3), round(o["z"], 3)) for o in st0["objects"]) == sorted((o["id"], o["type"], round(o["x"], 3), round(o["z"], 3)) for o in st1["objects"])
    lawn0 = next(r.get("variant") for r in st0["regions"] if r["id"] == "R_lawn_c")
    lawn1 = next(r.get("variant") for r in st1["regions"] if r["id"] == "R_lawn_c")
    return same_objs and lawn0 == lawn1


COND_B = {
    "request": "【5】（K5 の補足。PH21-4）",
    "purpose": "V21-5 の基準 K5 は、抽出した CS2 だけの候補 88 件のうち 50 件しか FH の検証で成立せず不合格だった（判定は変えない）。成立しなかった 38 件は全て 2 操作の候補で、検査の側が『物体の追加』の操作に B の候補の物体 ID を付けたまま FH の検証に渡していた"
               "（FH の出力の形式は、追加する物体の ID を書かない。ID は共通側が発行する）。同じ抽出で、追加の操作から ID を除いた形（FH の出力の形）にして確かめる",
    "criteria": ["KB1 同じ抽出（88 件）で、追加の操作から ID を除くと、全て FH の検証で成立し、物理配置の鍵と測定値が B の候補と同じ", "KB2 ID を付けたままの追加の操作は、FH の形式の検査（schema_id_on_add）で止まる（K5 で成立しなかった件数と同じ）"],
}


def cmd_cs2_b(a):
    M.conditions("V21-5b_fh_ops_form", COND_B)
    with M.Unit("V21-5b_fh_ops_form", files=FILES_C, impl_files=IMPL_C, implemented="K5 の補足（FH の出力の形での検証）") as u:
        E = EN.env21("CS2")
        sc, st0 = E["sc"], SW.State.from_json(E["st0"])
        cands, _, meta = EN.enumerate21(E)
        pv = [c for c in cands if any(str(o.get("variant") or "").startswith("pv_") for o in c["ops"])]
        sample = [c for c in pv if c["n_edits"] == 1] + [c for c in pv if c["n_edits"] == 2][::200]
        Mz = E["measurer"]
        n_ok = n_phys = n_meas = n_id_fail = 0
        fails = []
        for c in sample:
            keep = lambda o, with_id: {k: v for k, v in o.items() if v is not None and k in ("op", "type", "id", "slot", "variant") and (with_id or not (o.get("op") == "add_object" and k == "id"))}  # noqa: E731
            r_id = FH13.FO.validate_fh_ops(sc, st0, [keep(o, True) for o in c["ops"]])
            n_id_fail += int(not r_id.get("ok") and r_id.get("failure") == "schema_id_on_add")
            r = FH13.FO.validate_fh_ops(sc, st0, [keep(o, False) for o in c["ops"]])
            if not r.get("ok"):
                fails.append({"n_edits": c["n_edits"], "failure": r.get("failure")})
                continue
            n_ok += 1
            n_phys += int(CA.physical_key(r["state"]) == c["physical_key"])
            x, y = CF.strip_variants(r["state"].to_json()), CF.strip_variants(c["state"])
            n_meas += int(all(Mz.value(x, it, s_) == Mz.value(y, it, s_) for it, s_ in ITEMS[:8]))
        main = V.load(M.latest("v5/v5_cs2.json"))["fh_vs_b"]
        out = {"n_sample": len(sample), "n_fh_valid_without_add_id": n_ok, "n_same_physical": n_phys, "n_same_measure": n_meas, "n_fail_with_add_id": n_id_fail, "failures": fails[:5], "main_run": {k: main[k] for k in ("n_sample", "n_fh_valid")},
               "ops_kinds_in_sample": dict(__import__("collections").Counter(o["op"] for c in sample for o in c["ops"]))}
        crit = {COND_B["criteria"][0]: len(sample) == main["n_sample"] and n_ok == n_phys == n_meas == len(sample), COND_B["criteria"][1]: n_id_fail == main["n_sample"] - main["n_fh_valid"]}
        u.criteria = crit
        u.save("v5/v5b_fh_ops_form.json", M.head("V21-5b_fh_ops_form", "fh_validation_in_fh_output_form", FILES_C, criteria=crit, **out))
        u.findings = [f"FH の出力の形での検証 {n_ok}/{len(sample)}・ID つきの追加で止まる {n_id_fail}"]
    M.show(crit)
    print(json.dumps(out, ensure_ascii=False, default=str)[:1200])


COMMANDS = {"cs2": cmd_cs2, "cs2_b": cmd_cs2_b}

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "child":
    child_main(sys.argv[2:])
