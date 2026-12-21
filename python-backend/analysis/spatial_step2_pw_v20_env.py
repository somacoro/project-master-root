"""pw-dev-v20: 自然対話の場面の希望の整理と、公開環境による舗装の形の最小限の拡張（依頼【4】。V20-4）。研究 API を使わない。

  envchk … (1) 1 班×3 班・1 班×5 班の主要な希望の対応表（記録・測定・編集・候補・代理・未対応）。班の資料（評価側だけが読む）にある希望と、本人役が公開で述べた希望（未観測）を分ける
           (2) 開発条件 CS2＝CS1＋舗装の形（芝生の形の生成規則 env11.lawn_variants を、舗装の領域 R_pave に同じ設定で当てる）。候補生成の条件は計算の前に protocol/conditions/V20-4_env.json に書く
           (3) 初期配置 P000 と v19 の基準案 P001 からの 1 案の候補（CS0・CS1・CS2）: 中央の芝生とまとまった舗装面がともに正の候補、両面積の大きさと幅、芝生と舗装動線の併存（別の測定量）
           (4) CS1 と CS2 の共通候補の物理配置・特徴量・測定値・満足度の尺度が同じか。CS0／CS1／CS2 の置き場・権限・幾何の設定・範囲が同じか
           (5) FH と B が同じ公開環境・編集権限・幾何制約を使うか（FH の公開入力の形の候補、FH の編集の検証と B の適用で同じ配置になるか）
           (6) 適用・探索の打切り・生成数・時間（pipeline20 を CS2 で通す模擬対話 1 件。方式の選択結果は形・しきい値の調整に使わない）
           (7) 既存の机とベンチによる交流の場（social_spots）の候補が、これらの場面で作れるか
方式間の選択の結果を見て形・しきい値を直さない。CS0・CS1 は変えない。拡張の採否は判断事項。
"""
import copy
import gzip
import hashlib
import json
import logging
import lzma
import os
import sys
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19_cf as CF  # noqa: E402  読むだけ
import spatial_step2_pw_v19_cs as CS  # noqa: E402  読むだけ
import spatial_step2_pw_v20 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w11 import env11 as E11  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import fh13 as FH13  # noqa: E402
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w13 import measures13 as M13  # noqa: E402
from plaza_backend.consensus_w13 import permissions13 as P13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w14.keys14 import state_key  # noqa: E402
from plaza_backend.consensus_w19 import apply19 as A19  # noqa: E402
from plaza_backend.consensus_w19 import config19 as C19  # noqa: E402
from plaza_backend.consensus_w19 import evaluate19 as E19  # noqa: E402

V, H, B = CF.V, CF.H, None
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402,F811

FILES_E = M.FILES + (__file__,)
IMPL_E = ("python-backend/analysis/spatial_step2_pw_v20_env.py",)
PERSONS = ["X", "Y"]
CS2_RULE = {"name": "CS2", "base": "CS1（v13 の _cs1_extra: 芝生の形 46 とベンチの置き場 31。変えない）",
            "added": "舗装の領域 R_pave の形の候補に、芝生の形の生成規則（env11.lawn_variants。固定の範囲『中央』の矩形 [8, 7, 35, 34] の中に、辺 13・21・27 m の矩形を東西 3 通り × 南北 3 通りに寄せて置く。既存の形と同じものは作らない）を同じ設定で当てた形を足す。名前は pv_＋芝生の規則の名前",
            "not": "理想図・班の資料・折衷案・方式の選択結果から形を作らない。間引かない（v19 の検討は 13 形に間引いた）。しきい値を置かない。評価関数・尺度・置き場・権限・幾何の設定・範囲は変えない",
            "status": "開発条件（未採用）。統制比較の CS0・CS1 は変えない"}
ITEMS = [("lawn_area", "中央"), ("surf_paved", "中央"), ("lawn_area", None), ("surf_paved", None), ("surf_lawn", "中央"), ("event_area", "中央"), ("route_center_through_paved", None), ("route_center_reach_paved", None),
         ("route_center_through", None), ("loop_clear", None), ("seats", None), ("rest_seats", "東"), ("rest_seats", "西"), ("seats_near_existing", None), ("planted_trees", "西"), ("seats_near_planted", "西"),
         ("social_spots", None), ("social_spots", "南"), ("stage_count", "北"), ("stage_center_link", None), ("setup_units", "東"), ("covered_seats", None), ("trees_preserved", None)]
# 主要な希望（v13 結果書 §2 の資料の読み。班の資料の写しではない。項目は評価側の測定量）。対応の区分の「代理」「未対応」は v13 の読みで、今回の候補の数え上げで補う
WISHES = {
    "group1": {"source": "実資料由来（ワークショップ資料）", "wishes": [
        {"wish": "中央の広い芝生", "items": [("lawn_area", "中央")], "v13": "扱える", "limit": "円形の外形は表せない"},
        {"wish": "既存樹木を活かした席（東側など）", "items": [("rest_seats", "東"), ("seats_near_existing", None)], "v13": "扱える", "limit": None},
        {"wish": "西側の高木の新植と、そのそばの席", "items": [("planted_trees", "西"), ("seats_near_planted", "西")], "v13": "代理", "limit": "本数と近さだけ。高木・樹冠・木陰は測らない"},
        {"wish": "トイレ回り・南側通路の固い舗装", "items": [("surf_paved", None), ("route_center_reach_paved", None)], "v13": "代理", "limit": "舗装の形（toilet_surround・south_path）の切替。歩きやすさは測らない"}]},
    "group3": {"source": "実資料由来（ワークショップ資料）", "wishes": [
        {"wish": "中央のイベントに使える広い空間", "items": [("event_area", "中央")], "v13": "扱える", "limit": None},
        {"wish": "ベンチを増やす・東西の木のそばの席", "items": [("seats", None), ("rest_seats", "東"), ("rest_seats", "西")], "v13": "扱える", "limit": None},
        {"wish": "南側のベンチと机の集いの場", "items": [("social_spots", "南")], "v13": "扱える（v12）", "limit": "机に向かうベンチ 2 台以上"},
        {"wish": "北側のステージと中央の一体利用", "items": [("stage_count", "北"), ("stage_center_link", None)], "v13": "代理（v13）", "limit": "運営・音響は見ない"},
        {"wish": "西側へのにぎわいの広がり", "items": [], "v13": "未対応", "limit": "測定量が決まっていない"}]},
    "group5": {"source": "AI 合成案", "wishes": [
        {"wish": "中央の大きな舗装の広場（まとまった舗装面）", "items": [("surf_paved", "中央")], "v13": "代理", "limit": "広さは形の候補に依る（CS0・CS1 では芝生と同時に作れない。§3）"},
        {"wish": "中心を通る主動線（舗装）", "items": [("route_center_through_paved", None), ("route_center_through", None)], "v13": "代理（v13）", "limit": "通れる面の判定。舗装の帯の幅・見た目は見ない"},
        {"wish": "東側の出店・車両の空間", "items": [("setup_units", "東")], "v13": "代理（v13）", "limit": "車両は保留"},
        {"wish": "見通し・開放感", "items": [], "v13": "未対応", "limit": "—"}]},
}
SCENES = {"1x3": ("group1", "group3"), "1x5": ("group1", "group5")}
COND = {
    "request": "【4】", "purpose": "自然対話の場面（1 班×3 班・1 班×5 班）の主要な希望の対応と、1 班×5 班の芝生とまとまった舗装面の両立のための舗装の形の最小限の拡張（開発条件 CS2）の確認",
    "sources": {"groups_1_4": "実資料由来（ワークショップ資料）", "groups_5_7": "AI 合成案", "wish_reading": "v13 結果書 §2 の資料の読み（設計要件の確認用）と、v19 の語の規則（evaluate19.focus_public19）による班の説明文の項目の読み。どちらも本人役の公開発話ではない",
                "public_wishes": "本人役が公開で述べた希望は、自然対話が未実行なので未観測（区別して書く）"},
    "cs2_rule": CS2_RULE,
    "bases": {"P000": "公開環境 E13_base の初期配置（芝生なし・舗装なし）", "P001": "v19 の確認用の基準案 P001（芝生を中の形にしてベンチ 2 台）。CS2 で 1 操作の舗装の形の切替だけでは中の芝生と重なるかを見る"},
    "measures": {"both_center": "中央の芝生（lawn_area@中央）と中央のまとまった舗装面（surf_paved@中央。地表別のまとまった利用可能面積）がともに正", "route": "芝生と舗装動線の併存＝芝生が正かつ舗装の面だけでの中央の通過・到達（route_center_*_paved）が 1。中央のまとまった舗装面とは別の測定量",
                 "sizes": "両方が正の候補の、芝生と舗装の面積（最小・中央値・最大）と、面積の組の数", "note": "面積が正であることだけで希望全体を満たすとは判断しない（しきい値は置かない）"},
    "classes": {"recordable": "I′ v15 以降の語彙に項目がある（公開の発話から記録できる）", "measurable": "公開環境で測定量が値を持つ", "editable": "基準案から 1 案で値が変わる候補がある", "candidate": "基準案より改善する候補がある（候補集合ごと）",
                "proxy": "近い測定量で置き換える（v13 の読み）", "unsupported": "項目・測定・編集のどれかがない"},
    "same_env_checks": ["CS1 と CS2 の共通候補（操作の署名が同じ）の物理配置の鍵・特徴量が全件で同じ", "共通候補の測定値（ITEMS の全て）が全件で同じ", "満足度の尺度（評価器の norm）が CS0・CS1・CS2 で同じ", "置き場・権限（rules13）・設定・範囲が CS0・CS1・CS2 で同じ",
                        "FH の公開入力の形の候補に CS2 の舗装の形が入り、FH の編集の検証で通る配置と B の適用の配置が同じ（物理配置の鍵・測定値）。CS0 の場面では同じ操作が拒否される"],
    "integration": "runner20＋support20＋pipeline20 を CS2 で通す模擬対話 1 件（方式 B、v20 の台本 normal、2 巡まで）。候補数・探索の打切り・適用・時間を記録する。選択の結果は形・しきい値の調整に使わない",
    "not_claimed": "候補の有無と測定の確認。選択されるか・受容されるかは示さない。拡張の採否は判断事項",
}


def env_scene(spec=None):
    spec = spec or H.env_cfg(PERSONS, "E13_base", 4, None)[0]
    sc = G13.Scene13(spec)
    return spec, sc, EV14.Measurer(sc, V.fixed_scopes(), V.surface_model(sc))


_X = {}


def cs2_extra():
    if "x" not in _X:
        ex = copy.deepcopy(CS.cs1_extra())
        spec13 = H.env_cfg(PERSONS, "E13_base", 4, None)[0]
        envlike = types.SimpleNamespace(scopes={"中央": {"rect": tuple(V.fixed_scopes()["中央"]["rect"])}}, spec=spec13)
        gen, gm = E11.lawn_variants(envlike, region_id="R_pave")
        ex["variants"]["R_pave"] = {f"pv_{k}": v for k, v in gen["R_pave"].items()}
        _X["x"] = ex
        _X["meta"] = {k: gm[k] for k in ("region", "n_generated", "skipped_same_as_existing_or_duplicate", "sizes_m", "anchors", "within")}
    return _X["x"]


def spec_for(cs):
    base = H.R.env()["spec"]
    if cs == "CS0":
        return None
    return R13.build_env13(base, "E13_base", CS.cs1_extra() if cs == "CS1" else cs2_extra())[0]


def enumerate_from(base_state_json, cs, base_id="P000"):
    spec, meta, cfg = H.env_cfg(PERSONS, "E13_base", 4, None)
    env = EN13.PublicEnv13(spec, cfg, name="E13_base")
    sched = C19.ScheduledEnv19(env, cfg, [(0, cs, spec_for(cs), EN13.provider13(log={}))])
    plist = [] if base_id == "P000" else [{"proposal_id": base_id, "state": base_state_json, "base_proposal_id": "P000"}]
    cx = sched.context_provider()(plist)
    t0 = time.time()
    cands, m = sched.cand_provider()(base_id, f"P{int(base_id[1:]) + 1:03d}", SW.State.from_json(cx["props"][base_id]["state"]), cx, [])
    enum_base = m.pop("enum_base_state19", None)
    return cands, cx, {"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "truncated": m.get("truncated"), "n_single_ops": m.get("n_single_ops"), "excluded": m.get("excluded"), "sec": round(time.time() - t0, 2)}, enum_base


def _measure_task(args):
    cs, base_id = args
    base_json = None if base_id == "P000" else CF.bases()[0]["state"]
    cands, cx, meta, enum_base = enumerate_from(base_json, cs, base_id)
    sc = cx["scene"]
    Mz = EV14.Measurer(sc, V.fixed_scopes(), V.surface_model(sc))
    t0 = time.time()
    rows = []
    for c in cands:
        st = CF.strip_variants(c["state"])
        rows.append({"sig": list(map(str, CS.op_sig(c))), "phys": c["physical_key"], "feat": hashlib.sha256(B.canonical(c["features"]).encode()).hexdigest()[:16], "n_edits": c["n_edits"],
                     "ops": [{k: o.get(k) for k in ("op", "id", "variant", "slot", "type")} for o in c["ops"]], "v": [Mz.value(st, it, s_) for it, s_ in ITEMS]})
    base = [Mz.value(CF.strip_variants(cx["props"][base_id]["state"]), it, s_) for it, s_ in ITEMS]
    ev = M13.Evaluator13(None, sc, V.surface_model(sc), scopes=V.fixed_scopes())
    meta["measure_sec"] = round(time.time() - t0, 1)
    return cs, base_id, {"meta": meta, "rows": rows, "base": base, "norm": json.loads(B.canonical(getattr(ev, "norm", None) or {})), "rules13": B.canonical(sc.spec.get("rules13")), "settings": B.canonical(sc.spec.get("settings")),
                         "slots": B.canonical([{k: x.get(k) for k in ("id", "x", "z", "yaw_deg", "for_type", "family")} for x in sc.spec["slots"]]), "scopes": B.canonical({k: {kk: vv for kk, vv in v.items() if kk in ("rect", "strict", "label")} for k, v in V.G.geo_scopes(sc).items()})}


def stats(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    return {"n": len(xs), "min": xs[0], "median": xs[len(xs) // 2], "max": xs[-1]}


def cmd_envchk(a):
    from multiprocessing import Pool
    from plaza_backend.consensus_w15 import iprime15 as IP15
    cs2_extra()
    M.conditions("V20-4_env", dict(COND, cs2_generated=_X["meta"], cs2_shapes=sorted(_X["x"]["variants"]["R_pave"])))
    with M.Unit("V20-4_env", files=FILES_E, impl_files=IMPL_E, implemented="開発条件 CS2（舗装の形の拡張）の生成と確認、場面の希望の対応表") as u:
        crit, out = {}, {}
        cdir = M.EVAL_DIR / "v4"
        cdir.mkdir(parents=True, exist_ok=True)
        tasks = [(cs, b) for cs in ("CS0", "CS1", "CS2") for b in ("P000", "P001")]
        res = {}
        t0 = time.time()
        with Pool(min(a.procs, len(tasks))) as pool:
            for cs, b, o in pool.imap_unordered(_measure_task, tasks, chunksize=1):
                res[(cs, b)] = o
                print(f"  {cs} {b}: n={o['meta']['n']} enum={o['meta']['sec']}s measure={o['meta']['measure_sec']}s", flush=True)
        out["sec_enumerate_measure"] = round(time.time() - t0, 1)
        for (cs, b), o in res.items():                      # 候補別の表（評価側）を圧縮して保存する
            p = cdir / f"cands_{cs}_{b}.json.xz"
            if not p.exists():
                p.write_bytes(lzma.compress(json.dumps({"items": [f"{it}@{s_}" for it, s_ in ITEMS], **o}, ensure_ascii=False).encode("utf-8"), preset=6))
        ix = {f"{it}@{s_}": i for i, (it, s_) in enumerate(ITEMS)}
        out["cells"] = {f"{cs}|{b}": res[(cs, b)]["meta"] for cs, b in tasks}
        crit["候補の探索の打切りがない（CS0・CS1・CS2 × P000・P001）"] = all(not res[t]["meta"].get("truncated") for t in tasks)
        # (4) 共通候補・尺度・設定
        same = {}
        for b in ("P000", "P001"):
            r1 = {tuple(r["sig"]): r for r in res[("CS1", b)]["rows"]}
            r2 = {tuple(r["sig"]): r for r in res[("CS2", b)]["rows"]}
            r0 = {tuple(r["sig"]): r for r in res[("CS0", b)]["rows"]}
            com = sorted(set(r1) & set(r2))
            same[b] = {"n_cs1": len(r1), "n_cs2": len(r2), "n_common": len(com), "cs1_not_in_cs2": len(set(r1) - set(r2)), "cs0_not_in_cs2": len(set(r0) - set(r2)), "only_cs2": len(set(r2) - set(r1)),
                       "same_phys": sum(1 for k in com if r1[k]["phys"] == r2[k]["phys"]), "same_feat": sum(1 for k in com if r1[k]["feat"] == r2[k]["feat"]), "same_measure": sum(1 for k in com if r1[k]["v"] == r2[k]["v"]),
                       "only_cs2_all_use_pv_shape": all(any(o["op"] == "set_region_variant" and o["id"] == "R_pave" and str(o["variant"]).startswith("pv_") for o in r2[k]["ops"]) for k in set(r2) - set(r1))}
        out["common_candidates"] = same
        crit["CS2 は CS1（と CS0）の候補を全て含み、CS2 だけの候補は全て新しい舗装の形を使う"] = all(v["cs1_not_in_cs2"] == 0 and v["cs0_not_in_cs2"] == 0 and v["only_cs2_all_use_pv_shape"] for v in same.values())
        crit["CS1 と CS2 の共通候補の物理配置の鍵・特徴量・測定値が全件で同じ"] = all(v["same_phys"] == v["same_feat"] == v["same_measure"] == v["n_common"] for v in same.values())
        eq = {k: len({B.canonical(res[(cs, "P000")][k]) for cs in ("CS0", "CS1", "CS2")}) == 1 for k in ("norm", "rules13", "settings", "slots", "scopes")}
        eq["slots_cs1_cs2"] = res[("CS1", "P000")]["slots"] == res[("CS2", "P000")]["slots"]
        out["same_settings"] = eq
        crit["満足度の尺度（norm）・権限（rules13）・設定・範囲が CS0・CS1・CS2 で同じ。置き場は CS1 と CS2 で同じ"] = eq["norm"] and eq["rules13"] and eq["settings"] and eq["scopes"] and eq["slots_cs1_cs2"]
        # (3) 両立
        lp = {}
        for cs, b in tasks:
            rows, base = res[(cs, b)]["rows"], res[(cs, b)]["base"]
            iL, iP, iRT, iRR = ix["lawn_area@中央"], ix["surf_paved@中央"], ix["route_center_through_paved@None"], ix["route_center_reach_paved@None"]
            both = [r for r in rows if (r["v"][iL] or 0) > 0 and (r["v"][iP] or 0) > 0]
            route = [r for r in rows if (r["v"][iL] or 0) > 0 and ((r["v"][iRT] or 0) > 0 or (r["v"][iRR] or 0) > 0)]
            lp[f"{cs}|{b}"] = {"base": {"lawn_area@中央": base[iL], "surf_paved@中央": base[iP]}, "n_both_center_positive": len(both), "n_lawn_and_paved_route": len(route),
                               "n_both_improved_from_base": sum(1 for r in both if r["v"][iL] > (base[iL] or 0) + 1e-9 and r["v"][iP] > (base[iP] or 0) + 1e-9),
                               "lawn_m2": stats([r["v"][iL] for r in both]), "paved_m2": stats([r["v"][iP] for r in both]), "n_distinct_area_pairs": len({(round(r["v"][iL], 2), round(r["v"][iP], 2)) for r in both}),
                               "examples": [{"ops": r["ops"], "lawn_m2": r["v"][iL], "paved_m2": r["v"][iP]} for r in sorted(both, key=lambda r: (-min(r["v"][iL], r["v"][iP]), J(r["ops"])))[:4]]}
        out["lawn_paving"] = lp
        crit["中央の芝生とまとまった舗装面がともに正の候補の数を、CS0・CS1・CS2 × P000・P001 で数え、芝生と舗装動線の併存と分ける"] = all(isinstance(v["n_both_center_positive"], int) for v in lp.values())
        # (1) 希望の対応表
        E18 = __import__("spatial_step2_pw_v18_run").env18()
        vocab_items = {r["key"] for r in E18["vocab15"]["available_items"]}
        out["vocab_items_n"] = len(vocab_items)
        table = {}
        for g, gv in WISHES.items():
            rows_ = []
            for w in gv["wishes"]:
                cells = []
                for it, s_ in w["items"]:
                    key = f"{it}@{s_}"
                    i = ix.get(key)
                    c = {"item": key, "recordable": it in vocab_items, "measurable": i is not None and res[("CS0", "P000")]["base"][i] is not None}
                    for cs in ("CS0", "CS1", "CS2"):
                        if i is None:
                            c[cs] = None
                            continue
                        rows, base = res[(cs, "P000")]["rows"], res[(cs, "P000")]["base"]
                        c[cs] = {"editable": any(r["v"][i] != base[i] for r in rows), "n_improving": sum(1 for r in rows if r["v"][i] is not None and base[i] is not None and r["v"][i] > base[i] + 1e-9)}
                    cells.append(c)
                rows_.append({"wish": w["wish"], "v13_class": w["v13"], "limit": w["limit"], "items": cells, "unsupported": not w["items"], "public_utterance": "未観測（自然対話は未実行）"})
            table[g] = {"source": gv["source"], "wishes": rows_}
        out["wish_table"] = table
        crit["1 班・3 班・5 班の主要な希望ごとに、記録・測定・編集・候補（CS0・CS1・CS2）・代理・未対応を分けた"] = all(r["items"] or r["unsupported"] for g in table.values() for r in g["wishes"])
        # 班の説明文の語の規則による項目の読み（評価側。共通の記録には数だけ）
        gdir = V.ROOT / ("doc/ideal" + "_image/sakaiminami")
        gread = {}
        for g in (1, 3, 5):
            d = V.load(gdir / f"group{g}.json")
            f = E19.focus_public19([{"utterance_id": f"G{g}-{i}", "person": "G", "round": "round0", "text": s_ + "。"} for i, s_ in enumerate(d.get("description", "").replace("\n", "。").split("。")) if s_.strip()], "G", 0)
            gread[f"group{g}"] = sorted({f"{w['item']}@{w.get('scope')}" for w in f.get("wishes") or []})
        u.save_eval("v4/v4_group_items_by_word_rule.json", M.head("V20-4_env", "group_items_evaluator_only", FILES_E, items=gread, note="班の説明文（評価側の資料）を語の規則で読んだ項目。本人役の公開発話ではない"))
        out["group_items_by_word_rule_counts"] = {g: len(v) for g, v in gread.items()}
        # (5) FH と B の同じ環境
        spec2 = spec_for("CS2")
        sc2 = G13.Scene13(spec2)
        st2 = sc2.initial_state()
        fh_in = FH13.public_input(sc2, st2.to_json(), [], [], 0, "P000", None)
        pv_in_fh = sorted(k for r in fh_in["regions"] if r["id"] == "R_pave" for k in (r.get("variants") or {}) if k.startswith("pv_"))
        best = (lp["CS2|P000"]["examples"] or [None])[0]
        fhchk = {"n_pv_shapes_in_fh_input": len(pv_in_fh), "n_pv_shapes": len(_X["x"]["variants"]["R_pave"])}
        if best:
            ops = [{k: v for k, v in o.items() if v is not None} for o in best["ops"]]
            r_fh = FH13.FO.validate_fh_ops(sc2, st2, ops)
            c2 = next(c for c in enumerate_from(None, "CS2")[0] if [{k: o.get(k) for k in ("op", "id", "variant", "slot", "type")} for o in c["ops"]] == best["ops"])
            _, cx2, _, enum_b = enumerate_from(None, "CS2")
            st_b, alog, chk = A19.apply_chosen19(cx2["scene"], cx2["props"]["P000"]["state"], c2, [cx2["props"]["P000"]["state"]], [], enum_base=enum_b)
            _, _, Mz2 = env_scene(spec2)
            fhchk.update(fh_ok=bool(r_fh.get("ok")), b_apply_ok=st_b is not None and chk.get("ok", True), same_physical=bool(r_fh.get("ok")) and st_b is not None and CA.physical_key(r_fh["state"]) == CA.physical_key(st_b),
                         same_measure=bool(r_fh.get("ok")) and st_b is not None and all(Mz2.value(CF.strip_variants(r_fh["state"].to_json()), it, s_) == Mz2.value(CF.strip_variants(st_b.to_json()), it, s_) for it, s_ in ITEMS),
                         state_key_matches_candidate=st_b is not None and state_key(st_b) == c2.get("state_key14", state_key(SW.State.from_json(c2["state"]))) if st_b is not None else False)
            spec0 = H.env_cfg(PERSONS, "E13_base", 4, None)[0]
            sc0 = G13.Scene13(spec0)
            r0 = FH13.FO.validate_fh_ops(sc0, sc0.initial_state(), ops)
            fhchk["cs0_rejects_same_ops"] = not r0.get("ok")
            fhchk["ops"] = best["ops"]
        out["fh_vs_b"] = fhchk
        crit["FH の公開入力に CS2 の舗装の形が全て入り、FH の編集の検証と B の適用で同じ配置（物理配置の鍵・測定値）。CS0 の場面では同じ操作を拒否する"] = (fhchk.get("n_pv_shapes_in_fh_input") == fhchk["n_pv_shapes"] and fhchk.get("fh_ok") and fhchk.get("b_apply_ok") and fhchk.get("same_physical")
                                                                                                  and fhchk.get("same_measure") and fhchk.get("cs0_rejects_same_ops"))
        # (7) 交流の場
        isoc, isocS = ix["social_spots@None"], ix["social_spots@南"]
        out["social_spots"] = {f"{cs}|{b}": {"n_improving_site": sum(1 for r in res[(cs, b)]["rows"] if (r["v"][isoc] or 0) > (res[(cs, b)]["base"][isoc] or 0)),
                                              "n_improving_south": sum(1 for r in res[(cs, b)]["rows"] if (r["v"][isocS] or 0) > (res[(cs, b)]["base"][isocS] or 0)), "base_site": res[(cs, b)]["base"][isoc]} for cs, b in tasks}
        # (6) 統合: CS2 で pipeline20 を通す模擬対話
        import spatial_step2_pw_v20_turns as TT
        from plaza_backend.consensus_w13 import roles13 as RL13
        from plaza_backend.consensus_w16 import iprime16 as IP16
        from plaza_backend.consensus_w19 import runner19 as RN19
        from plaza_backend.consensus_w20 import runner20 as RN20
        from plaza_backend.consensus_w20 import support20 as SP20
        rd = TT.fresh_dir(M.RUN20 / "v4" / "sim_cs2")
        keep = []
        led = RL13.TempLedger(rd / "ledgers" / "CS2_B.jsonl")
        T_ = RN19.Transport19(led, TT.R18.markers18(), max_attempts=2, budget=TT.BUDGET0)
        rec = TT.R18.Recorder18(rd / "mock_calls" / "CS2_B.jsonl")
        ii = TT.R18.make_render18(rd, "CS2")(TT.R18.env18()["st0"], "P000")
        sup = SP20.make_support20(TT.R18.env18(), TT.KB.INT12, cs_name="CS2", spec_cs=spec2, iprime_version=IP16.IPRIME16_VERSION, origin="mock", keep=keep)
        cfg = TT.make_cfg20("CS2", "B", "normal", rd, rec, ii, sup)
        cfg["max_proposals"] = 2
        t1 = time.time()
        s = RN20.Runner20(cfg, T_).run()
        out["integration_cs2"] = {"terminated": s["terminated"], "classes": [x["class"] for x in s["attempt_log"]], "n_candidates": [(tr.get("candidates") or {}).get("n") for tr in s["support_trace"].values()],
                                  "support_sec": [k["sec"] for k in keep], "sec": round(time.time() - t1, 1), "chosen_uses_pv_shape": ["pv_" in (p.get("ops_text") or "") for p in s["proposals"]],
                                  "sim_dir": M.rel_root(rd), "note": "選択の結果は形・しきい値の調整に使わない（記録だけ）"}
        crit["CS2 で pipeline20 を通す模擬対話が技術失敗・状態不一致なしに進む（適用と次巡）"] = all(c in ("proposed", "no_change") for c in out["integration_cs2"]["classes"]) and len(out["integration_cs2"]["classes"]) >= 2
        out["cs2_generated"] = _X["meta"]
        u.criteria = crit
        u.save("v4/v4_env.json", M.head("V20-4_env", "env_scene_cs2", FILES_E, criteria=crit, cs2_rule=CS2_RULE, **out))
        u.findings = [f"CS2 の舗装の形 {len(_X['x']['variants']['R_pave'])}", f"中央の芝生と舗装がともに正（P000 から）: CS0 {lp['CS0|P000']['n_both_center_positive']}・CS1 {lp['CS1|P000']['n_both_center_positive']}・CS2 {lp['CS2|P000']['n_both_center_positive']}"]
        M.show(crit)
        print(json.dumps({"cells": out["cells"], "same": same, "eq": eq, "lp": {k: {q: v[q] for q in ("n_both_center_positive", "n_lawn_and_paved_route", "lawn_m2", "paved_m2", "n_distinct_area_pairs")} for k, v in lp.items()},
                          "fh": fhchk, "social": out["social_spots"], "integration": out["integration_cs2"], "wish": {g: [(r["wish"], [(c["item"], c["recordable"], c["measurable"], {cs: c[cs] for cs in ("CS0", "CS1", "CS2")}) for c in r["items"]]) for r in t["wishes"]] for g, t in table.items()}},
                         ensure_ascii=False, default=str)[:7000])


def J(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, default=str)


COMMANDS = {"envchk": cmd_envchk}
