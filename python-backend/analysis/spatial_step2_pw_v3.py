"""pw-dev-v3: 人物別の選好を配置編集へ反映する仕組みの追加開発と、効果を切り分ける無料検証（2026-12-14）。API 0。

  python analysis/spatial_step2_pw_v3.py boundary    # §1 U10 の入力境界（支援側の入力実体・私的設定の入れ替え・合成識別値・保存と復元・キャッシュ）
  python analysis/spatial_step2_pw_v3.py partial     # §2 芝生の部分形で共有案が変わった理由の事後分析（探索的）と評価設定の感度
  python analysis/spatial_step2_pw_v3.py integrate   # §3 十分性と操作目標・範囲と未確定・配置への反応・矛盾する比較
  python analysis/spatial_step2_pw_v3.py prereg      # §5 統制比較の条件を保存（計算の前）
  python analysis/spatial_step2_pw_v3.py candgen     # §4 候補の多様性・異なる敷地・複数台・同点と順序
  python analysis/spatial_step2_pw_v3.py compare     # §5 候補生成・人物内の重み・訂正後の選択の統制比較
  python analysis/spatial_step2_pw_v3.py r2dry       # §6 R2 の無送信確認と再見積り
  python analysis/spatial_step2_pw_v3.py all
v0・追加確認・R1・v2 のコードと保存結果は読むだけで変えない。結果は doc/.../pref_weights/v3/runs/<RUN_ID>/ に置く。
支援側の記録（support/。公開入力だけから作る）と評価側だけの記録（evaluator_only/）は、別の関数・別の保存先にする。
"""
import argparse
import copy
import hashlib
import inspect
import json
import os
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ.setdefault("PLAZA_API_DISABLED", "1")

import spatial_step2_pw as PW  # noqa: E402
import spatial_step2_pw_followup as FU  # noqa: E402
import spatial_step2_pw_v2 as V2  # noqa: E402  （v2 の関数は読み込んで呼ぶだけ。v2 の保存先には書かない）
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import evaluate_w as EW  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import select as SL  # noqa: E402
from plaza_backend.consensus_w2 import extract2 as X2  # noqa: E402
from plaza_backend.consensus_w2 import geo as G  # noqa: E402
from plaza_backend.consensus_w2 import wishset2 as W2  # noqa: E402
from plaza_backend.consensus_w3 import PW3_VERSION  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w3 import envs as ENVS  # noqa: E402
from plaza_backend.consensus_w3 import pipeline3 as P3  # noqa: E402
from plaza_backend.consensus_w3 import select3 as S3  # noqa: E402
from plaza_backend.consensus_w3 import slots3 as SL3  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene, env_summary  # noqa: E402
from plaza_backend.consensus_w3.extract3 import Extractor3  # noqa: E402
from plaza_backend.consensus_w3.records3 import RecordStore3, rank_weights  # noqa: E402

RUN_ID = "pw-v3-20261214a"
OUT = PW.OUT / "v3"
RUN = OUT / "runs" / RUN_ID
SUP, EVD, AUD = RUN / "support", RUN / "evaluator_only", RUN / "audit"
PROTO = OUT / "protocol"
V2RUN = PW.OUT / "v2" / "runs" / "pw-v2-20261214a"
ITEMS4 = ("lawn_area", "event_area", "seats", "rest_seats")
G3_ITEMS = FU.G3_ITEMS
SNAME = FU.SNAME


def jdump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=B._default), encoding="utf-8")


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def file_sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def rel(p):
    return str(Path(p).relative_to(PW.ROOT))


def feats(c):
    return {k: c["features"][k] for k in ITEMS4}


def item_changes(f, base, items=ITEMS4):
    return {k: ("improve" if f[k] > base[k] + 1e-9 else "worsen" if f[k] < base[k] - 1e-9 else "maintain") for k in items}


# ==================================================================================== §1 U10 の入力境界
SAKAI_SCRIPT = load(PW.OUT / "v2" / "protocol" / "sakai_script_pw_v2.json")     # v2 で固定した公開の台本をそのまま使う（変えない）
CANARY = {"tag_G3": "CANARY-G3-9f1c7a52", "tag_G4": "CANARY-G4-3be0d481", "w1": 0.41739217, "w2": 0.58260783, "t1": 913.5771, "t2": 17.31337}


def sakai_utterances():
    out = []
    for rname in ("round0", "round1"):
        for p, uid, text in SAKAI_SCRIPT[rname]:
            out.append({"person": p, "utterance_id": uid, "text": text, "round": rname})
    return out


def sakai_settings(norm, tie_rule=None, policy="hold_renorm", **kw):
    s = {"persons": ["G3", "G4"], "modes": ["A", "B", "E"], "apply_mode": "B", "norm": norm, "tie_rule": tie_rule or S3.SETTINGS["tie_rule"],
         "store": {"unresolved_policy": policy, "contradiction_policy": "keep_both_and_flag"}, "gen": {"max_edits": 2, "budget": dict(CG.BUDGET_DEFAULT)}}
    s.update(kw)
    return s


def private_settings():
    """評価側だけが持つ模擬設定（v2 の二通り＋合成識別値を入れた三つ目）。支援側の関数には渡さない。"""
    from plaza_backend.consensus_w2 import sakaiminami_private as SKP
    ps = {k: copy.deepcopy(v) for k, v in SKP.PRIVATE_SETTINGS.items() if k.startswith("PS_")}
    ps["PS_canary"] = {
        "G3": {"tag": CANARY["tag_G3"], "weights": {"event_area": CANARY["w1"], "seats": round(1 - CANARY["w1"] - 0.2, 8), "rest_seats": 0.2},
               "curves": {"event_area": {"type": "saturating", "target": CANARY["t1"]}, "seats": {"type": "saturating", "target": CANARY["t2"]},
                          "rest_seats": {"type": "saturating", "target": 9}}},
        "G4": {"tag": CANARY["tag_G4"], "weights": {"lawn_area": CANARY["w2"], "seats": round(1 - CANARY["w2"], 8)},
               "curves": {"lawn_area": {"type": "saturating", "target": CANARY["t1"]}, "seats": {"type": "saturating", "target": CANARY["t2"]}}}}
    return ps


def canary_markers():
    return [CANARY["tag_G3"], CANARY["tag_G4"], repr(CANARY["w1"]), repr(CANARY["w2"]), repr(CANARY["t1"]), repr(CANARY["t2"])]


def evaluate_sakai(support_rec, private):
    """評価側の採点（評価側だけ）。入力は支援側の公開の出力と、評価側が独立に持つ私的設定。戻り値は支援側へ渡さない。"""
    out = {}
    states = {"P000": support_rec["initial"]["features"]} | {r["next"]: r["features_after"] for r in support_rec["rounds"]}
    for pid, f in states.items():
        out[pid] = {p: round(EW.true_utility(f, private[p]), 6) for p in ("G3", "G4")}
    return {"private_setting_echo": private, "simulated_U": out}


def boundary():
    t0 = time.time()
    d_sup, d_ev = SUP / "boundary", EVD / "boundary"
    base = ENVS.sakai_base()
    scene = EnvScene(base)
    norm = scene.normalization()
    pset = private_settings()
    markers = canary_markers()
    configs = {"v2_reproduction": sakai_settings(norm, tie_rule="candidate_order", policy="site_fallback"),      # v2 と同じ同点の扱い・未確定の扱い
               "v3_dev": sakai_settings(norm)}                                                                   # 開発規則（同点規則・未確定の保留）
    all_runs, all_fps, all_same = {}, {}, {}
    for cname, cfg in configs.items():
        runs, evals, inputs = {}, {}, {}
        for name, priv in pset.items():
            ses = B.Session(base, cfg, seed=None)
            for u in sakai_utterances():
                ses.add_utterance(u["person"], u["utterance_id"], u["text"], None, u["round"])
            ses.set_private("evaluator", priv)                 # 評価側の記録。support_view() は触れない
            inp = ses.support_view()
            inputs[name] = inp
            rec = P3.run_support(inp)                          # 引数は公開の入力実体だけ
            runs[name] = rec
            evals[name] = evaluate_sakai(rec, ses.evaluator_view()["private"])
        fps = {n: P3.fingerprint_outputs(r) for n, r in runs.items()}
        in_fp = {n: B.fingerprint(i) for n, i in inputs.items()}
        names = sorted(runs)
        same = {k: len({fps[n][k] for n in names}) == 1 for k in ("input", "state_and_records", "candidates", "selection", "applied_layout", "all")}
        same["input_entity_bytes"] = len(set(in_fp.values())) == 1
        all_runs[cname], all_fps[cname], all_same[cname] = (runs, evals, inputs, in_fp), fps, same
    dev = all_runs["v3_dev"][0]["PS_a"]
    B.save_support(d_sup / "sakai_v2slots_support_v3dev.json", dev)
    runs, evals, inputs, in_fp = all_runs["v2_reproduction"]
    fps, same = all_fps["v2_reproduction"], all_same["v2_reproduction"]
    names = sorted(runs)
    # 保存（支援側は1件だけ保存する。私的設定ごとに同じなので）
    ref = runs["PS_a"]
    sup_fp = B.save_support(d_sup / "sakai_v2slots_support.json", ref)
    B.save_support(d_sup / "support_input_entity.json", inputs["PS_a"])
    for n in names:
        jdump(d_ev / f"evaluation_{n}.json", {"_label": "評価側だけ（支援側・本人役へ戻さない）", "private_setting": n, **evals[n]})
    # 合成識別値の走査（支援側の入力・出力・保存物・キャッシュ）
    cache = B.SupportCache(d_sup / "cache")
    r0 = ref["rounds"][0]
    ckey = cache.key(scene=base, base=ref["initial"]["physical_key"], gen=inputs["PS_a"]["settings_public"]["gen"], rule=CG.CANDGEN3_VERSION)
    cache.put(ckey, {"set_hash": r0["candidates"]["set_hash"], "n": r0["candidates"]["n"], "meta": r0["candidates"]["meta"]})
    ckeys = {n: cache.key(scene=inputs[n]["scene_public"], base=runs[n]["initial"]["physical_key"], gen=inputs[n]["settings_public"]["gen"], rule=CG.CANDGEN3_VERSION)
             for n in names}
    scan = {"support_inputs": {n: B.scan_markers(inputs[n], markers) for n in names},
            "support_outputs": {n: B.scan_markers(runs[n], markers) for n in names},
            "support_saved_files": B.scan_path(d_sup, markers),
            "cache_get_ok": cache.get(ckey, markers) is not None, "cache_key_same_across_private": len(set(ckeys.values())) == 1}
    # 負の対照: わざと混入させた入力・保存物・キャッシュが検出されること
    neg = {}
    try:
        B.build_support_input(base, sakai_utterances() + [{"person": "G3", "utterance_id": "x", "text": "t", "private_weights": {"a": 1}}])
        neg["extra_key_in_utterance"] = "not detected"
    except B.BoundaryError as e:
        neg["extra_key_in_utterance"] = f"detected: {e}"
    try:
        bad = copy.deepcopy(inputs["PS_a"])
        bad["settings_public"]["truth_G3"] = {"w": 1}
        P3.run_support(bad)
        neg["forbidden_key_in_settings"] = "not detected"
    except B.BoundaryError as e:
        neg["forbidden_key_in_settings"] = f"detected: {e}"
    try:
        bad = copy.deepcopy(inputs["PS_a"])
        bad["evaluator_only"] = {}
        P3.run_support(bad)
        neg["unknown_top_level_key"] = "not detected"
    except B.BoundaryError as e:
        neg["unknown_top_level_key"] = f"detected: {e}"
    leak = copy.deepcopy(inputs["PS_a"])
    leak["utterances"][0]["text"] += CANARY["tag_G3"]
    neg["canary_in_text_scan"] = B.scan_markers(leak, markers)
    tmp = d_ev / "_negative_control_contaminated_support_file.json"
    jdump(tmp, {"note": "負の対照（わざと識別値を入れた支援側の保存物の模擬。評価側の保存先に置く）", "value": CANARY["w1"]})
    try:
        B.load_support(tmp, markers)
        neg["contaminated_file_load"] = "not detected"
    except B.BoundaryError as e:
        neg["contaminated_file_load"] = f"detected: {e}"
    # 正の対照: 評価側では私的設定の違いが検出できること
    pos = {"evaluator_outputs_differ": len({B.fingerprint(evals[n]["simulated_U"]) for n in names}) == len(names),
           "canary_in_evaluator_files": sorted(B.scan_path(d_ev, markers)),
           "simulated_U_P002": {n: evals[n]["simulated_U"]["P002"] for n in names}}
    # 保存・復元: 支援側の保存物を読み直して同じ入力・同じ出力になること
    re_inp = B.load_support(d_sup / "support_input_entity.json", markers)
    re_rec = P3.run_support(re_inp)
    restore = {"input_fingerprint_same": B.fingerprint(re_inp) == in_fp["PS_a"], "outputs_same": P3.fingerprint_outputs(re_rec)["all"] == fps["PS_a"]["all"],
               "saved_support_record_fingerprint": sup_fp}
    # 関数の引数と読み込み（静的な確認）
    sig = list(inspect.signature(P3.run_support).parameters)
    v2sig = list(inspect.signature(V2.sakai_support).parameters)
    pkg = HERE.parent / "plaza_backend" / "consensus_w3"
    imports = {}
    for f in sorted(pkg.glob("*.py")):
        src = f.read_text(encoding="utf-8")
        hits = [ln.strip() for ln in src.splitlines() if ln.strip().startswith(("import ", "from ")) and ("sakaiminami_private" in ln or "evaluate_w" in ln or "r1_score" in ln)]
        imports[f.name] = hits
    static = {"run_support_parameters": sig, "run_support_has_no_private_parameter": sig == ["inp"],
              "v2_sakai_support_parameters": v2sig, "v2_had_private_parameter": "private_for_evaluator_only" in v2sig,
              "consensus_w3_imports_of_private_or_evaluator_modules": imports,
              "no_private_imports_in_w3": all(not v for v in imports.values())}
    # v2 の事実の維持（P001→P002）
    r1, r2 = ref["rounds"][0], ref["rounds"][1]
    facts = {"P001": r1["chosen"]["ops_text"], "P002": r2["chosen"]["ops_text"],
             "west_rest_seats": [r2["regional_before"]["西"]["rest_seats"], r2["regional_after"]["西"]["rest_seats"]],
             "east_rest_seats": [r2["regional_before"]["東"]["rest_seats"], r2["regional_after"]["東"]["rest_seats"]],
             "center_event_M1": [r2["regional_before"]["中央"]["event_M1"], r2["regional_after"]["中央"]["event_M1"]],
             "site_event_area": [r2["features_before"]["event_area"], r2["features_after"]["event_area"]],
             "A_equals_B": [r["selection"]["A"]["chosen"] == r["selection"]["B"]["chosen"] for r in ref["rounds"]],
             "n_candidates": [r["candidates"]["n"] for r in ref["rounds"]], "n_ties_B": [r["selection"]["B"]["n_ties"] for r in ref["rounds"]],
             "east_wish_spoken": False,
             "note": "東側の希望は3班の構想にはあるが、公開の台本では述べていない。支援側の抽出漏れには数えない",
             "difference_from_v2": "候補数は v2 の 373・692 に対し、厳密な幾何判定で置き場 K_T9（トイレの外形と交差）が使えなくなった分だけ減る。選択・適用した編集は v2 と同じ"}
    paths = {
        "confirmed": [
            "規則抽出（extract3）→ 記録（records3）→ 候補生成（candgen3）→ 採点・選択（select3）→ 適用・再測定（pipeline3.run_support）: 引数は公開の入力実体だけ",
            "初期配置・候補生成: 環境データ（公開）と現在配置だけから作る",
            "保存・復元: boundary.save_support / load_support（鍵名と合成識別値を読み書きの両方で検査）",
            "キャッシュ: 鍵は公開入力の指紋だけ。私的設定を変えても鍵は同じ",
            "評価側の採点: evaluate_* 関数と evaluator_only/ の保存先に分離（支援側の関数からは読まない）",
        ],
        "not_confirmed": [
            "本人役 P の実行器（未実装。入力の形 persona_view だけ定義）",
            "実LLM の抽出器 I′ の実送信経路（今回は送信なし。R1 の送信本文の監査は R1 の記録にある）",
            "段階A・B の FH・RG の経路（別の監査記録。今回は触れていない）",
            "v2 の解析スクリプト（spatial_step2_pw_v2.py）: sakai_support は私的設定を引数に取り、support/expand・support/suff の集計は評価用の模擬効用を含む。"
            "旧記録として保持し、支援入力には再利用しない",
            "図の生成（report スクリプト）: 公開専用の図と評価側の図を別の関数に分けたが、同じプロセスで両方を読む",
        ]}
    facts["v3_dev_settings"] = {
        "P001": dev["rounds"][0]["chosen"]["ops_text"], "P002": dev["rounds"][1]["chosen"]["ops_text"],
        "west_rest_seats": [dev["rounds"][1]["regional_before"]["西"]["rest_seats"], dev["rounds"][1]["regional_after"]["西"]["rest_seats"]],
        "east_rest_seats": [dev["rounds"][1]["regional_before"]["東"]["rest_seats"], dev["rounds"][1]["regional_after"]["東"]["rest_seats"]],
        "center_event_M1": [dev["rounds"][1]["regional_before"]["中央"]["event_M1"], dev["rounds"][1]["regional_after"]["中央"]["event_M1"]],
        "features": [r["features_after"] for r in dev["rounds"]], "n_ties_B": [r["selection"]["B"]["n_ties"] for r in dev["rounds"]],
        "A_equals_B": [r["selection"]["A"]["chosen"] == r["selection"]["B"]["chosen"] for r in dev["rounds"]],
        "tie_rule_changed_choice": [r["selection"]["B"]["tie_rule_changed_choice"] for r in dev["rounds"]],
        "note": "同点規則を候補順から開発規則に変えると、同点集合の中の別の案（特徴量は同じ・置き場が違う）が選ばれる。v2 の『西 3→9・東 0→0』は候補順による選択の記述で、"
                "同点の中では東西どちらの置き場も同じ推定効用だった"}
    out = {"version": B.BOUNDARY_VERSION, "role_inputs": B.ROLE_INPUTS, "configs": {k: {kk: vv for kk, vv in v.items() if kk != "norm"} for k, v in configs.items()},
           "identical_across_private_settings_by_config": all_same, "fingerprints_by_config": all_fps, "allowed": {"top": B.ALLOWED_TOP, "utterance": B.ALLOWED_UTTERANCE, "proposal": B.ALLOWED_PROPOSAL},
           "private_settings_compared": names, "fingerprints": fps, "input_entity_fingerprints": in_fp, "identical_across_private_settings": same,
           "canary": {"markers": markers, "scan": scan, "n_hits_support": sum(len(v) for v in scan["support_inputs"].values()) + sum(len(v) for v in scan["support_outputs"].values())
                      + len(scan["support_saved_files"])},
           "negative_controls": neg, "positive_controls": pos, "save_restore": restore, "static_checks": static, "sakai_facts_kept": facts, "paths": paths,
           "elapsed_sec": round(time.time() - t0, 1)}
    out["save_guard_note"] = "この監査記録は鍵名に private 等を含むので、支援側の保存の検査（save_support）は保存を拒否する。監査用の保存先 audit/ に置く"
    jdump(RUN / "audit" / "boundary_check.json", {k: v for k, v in out.items() if k not in ("positive_controls",)})
    jdump(d_ev / "boundary_positive_controls.json", {"_label": "評価側だけ", "positive_controls": pos, "private_settings": pset})
    print(json.dumps({"same": same, "canary_hits_support": out["canary"]["n_hits_support"], "neg": neg, "pos": {k: pos[k] for k in ("evaluator_outputs_differ", "canary_in_evaluator_files")},
                      "restore": restore, "static": {k: static[k] for k in ("run_support_parameters", "v2_had_private_parameter", "no_private_imports_in_w3")},
                      "facts": facts}, ensure_ascii=False, indent=1))
    return out


# ==================================================================================== §2 部分形で共有案が変わった理由（事後・探索的）
FOCUS = V2.FOCUS
OTHER4 = V2.OTHER4


def partial_candidates(sid):
    """v2 と同じ規則で部分形の候補集合を作り直す（決定的。保存済みの選択と一致することを確かめる）。"""
    S = V2.saved(sid)
    scene = S["scene"]
    spec_p, info = V2.partial_lawn_spec(scene)
    scene_p = SW.Scene(spec_p)
    P1s = SW.State.from_json(S["by_id"]["C2_000"]["state"])
    for it in info:
        P1s.regions[it["region"]]["variants"]["large_slotsafe"] = copy.deepcopy(
            next(r for r in spec_p["initial"]["regions"] if r["id"] == it["region"])["variants"]["large_slotsafe"])
    cands, meta = V2.gen_light(scene_p, P1s, "L_")
    return S, scene_p, cands, meta, info


def models_for(tr, cond):
    return {"A": V2.pm_from_saved_v(tr, cond, "A"), "B": V2.pm_from_saved_v(tr, cond, "B"), "E": V2.method_e(tr, cond)}


def partial_support(sid):
    """支援側の計算（公開情報と公開発話から決まる重みだけ）。評価用の模擬設定は読まない。"""
    S, scene_p, cands, meta, info = partial_candidates(sid)
    tr = S["tr"]
    norm = tr["normalization"]
    ev = SL.Evaluator(scene_p, norm)
    P1 = S["by_id"]["C2_000"]["features"]
    by = {c["cand_id"]: c for c in cands}
    p1c = next(c for c in cands if c["n_edits"] == 0)
    saved_pl = load(V2RUN / "support" / "expand" / "partial_lawn_condition.json")["scenes"][sid]
    out = {"scene": sid, "n_candidates": len(cands), "variant_info": info, "normalization": norm, "P001": {"cand_id": p1c["cand_id"], "features": feats(p1c)},
           "conditions": {}}
    for cond, focus in FOCUS.items():
        pms = models_for(tr, cond)
        sh = {m: FU.score_rows(ev, cands, pm) for m, pm in pms.items()}
        al4 = {m: FU.score_rows(ev, cands, {"G4": pm["G4"]}) for m, pm in pms.items()}
        al3 = {m: FU.score_rows(ev, cands, {"G3": pm["G3"]}) for m, pm in pms.items()}
        chosen = {m: sh[m]["chosen"] for m in pms}
        match_saved = {m: chosen[m] == saved_pl["conditions"][cond][m]["shared"]["chosen"] for m in pms}
        sim = [c for c in cands if c["features"][focus] > P1[focus] + 1e-9 and all(c["features"][k] >= P1[k] - 1e-9 for k in G3_ITEMS)]
        ids = sorted(set(chosen.values()) | {p1c["cand_id"]})
        plans = {}
        for cid in ids:
            c = by[cid]
            ch = item_changes(c["features"], P1)
            plans[cid] = {"ops_text": FU.ops_text(c), "n_edits": c["n_edits"], "features": feats(c), "delta_vs_P001": {k: round(c["features"][k] - P1[k], 4) for k in ITEMS4},
                          "chosen_by": [m for m in pms if chosen[m] == cid],
                          "G4_focus_item": {focus: ch[focus]}, "G4_non_focus_item": {OTHER4[focus]: ch[OTHER4[focus]]},
                          "G3_items": {k: ch[k] for k in G3_ITEMS},
                          "is_simultaneous": cid in {x["cand_id"] for x in sim},
                          "by_model": {m: {"U": {p: v["U"] for p, v in sh[m]["by_id"][cid]["per_person"].items()},
                                           "s": {p: v["s"] for p, v in sh[m]["by_id"][cid]["per_person"].items()},
                                           "dU_vs_P001": {p: round(v["U"] - sh[m]["by_id"][p1c["cand_id"]]["per_person"][p]["U"], 6) for p, v in sh[m]["by_id"][cid]["per_person"].items()},
                                           "F": sh[m]["by_id"][cid]["F"], "M_edit_cost": sh[m]["by_id"][cid]["M"], "total": sh[m]["by_id"][cid]["total"],
                                           "rank_shared": sh[m]["rank"][cid], "rank_G4_alone": al4[m]["rank"][cid], "rank_G3_alone": al3[m]["rank"][cid],
                                           "in_tie_set": cid in sh[m]["ties"]} for m in pms}}
        per_mode = {}
        for m in pms:
            st = V2.S2.simultaneous_status(sh[m], [c["cand_id"] for c in sim])
            best = min(sim, key=lambda c: sh[m]["rank"][c["cand_id"]]) if sim else None
            nxt = sh[m]["rows"][len(sh[m]["ties"])] if len(sh[m]["ties"]) < len(sh[m]["rows"]) else None
            per_mode[m] = {"weights": {p: pm_["weights"] for p, pm_ in pms[m].items()}, "chosen": chosen[m], "n_ties": len(sh[m]["ties"]), "ties": sh[m]["ties"][:8],
                           "runner_up": None if nxt is None else {"cand_id": nxt["cand_id"], "ops_text": FU.ops_text(by[nxt["cand_id"]]), "total": nxt["total"],
                                                                  "d_total": round(nxt["total"] - sh[m]["rows"][0]["total"], 9)},
                           "G4_alone_choice": {"cand_id": al4[m]["chosen"], "ops_text": FU.ops_text(by[al4[m]["chosen"]]), "features": feats(by[al4[m]["chosen"]]),
                                               "rank_shared": sh[m]["rank"][al4[m]["chosen"]]},
                           "G3_alone_choice": {"cand_id": al3[m]["chosen"], "ops_text": FU.ops_text(by[al3[m]["chosen"]]), "rank_shared": sh[m]["rank"][al3[m]["chosen"]]},
                           "simultaneous": {"n": len(sim), "status_after_selection": st,
                                            "best": None if best is None else {"cand_id": best["cand_id"], "ops_text": FU.ops_text(best), "rank_shared": sh[m]["rank"][best["cand_id"]],
                                                                               "features": feats(best)}}}
        # 同じ候補の上での A 対 B 対 E（配置を固定して重みだけ変えた差）と、同じモデルでの案どうしの差
        pair = sorted(set(chosen.values()))
        same_layout = {cid: {p: {m: plans[cid]["by_model"][m]["U"][p] for m in pms} for p in ("G3", "G4")} for cid in pair}
        same_model = {}
        if len(pair) == 2:
            a_id, b_id = chosen["A"], chosen["B"]
            same_model = {m: {p: round(plans[b_id]["by_model"][m]["U"][p] - plans[a_id]["by_model"][m]["U"][p], 6) for p in ("G3", "G4")} |
                          {"dF_Bchoice_minus_Achoice": round(plans[b_id]["by_model"][m]["F"] - plans[a_id]["by_model"][m]["F"], 9)} for m in pms}
        out["conditions"][cond] = {"focus": focus, "chosen": chosen, "regenerated_choice_matches_saved_v2": match_saved, "per_mode": per_mode, "plans": plans,
                                   "same_layout_weights_change": same_layout, "same_model_Bchoice_minus_Achoice": same_model,
                                   "note": "A の選択時の効用と B の選択時の効用を直接比べて本人の改善とはしない。案どうしの差は同じモデルの行で読む"}
    # 既存の記録の対照（従来・置き場拡張）
    ex = load(V2RUN / "support" / "expand" / "expand_summary.json")["scenes"][sid]["conditions"]
    out["contrast_from_saved_v2"] = {cond: {m: {"old": {"chosen": ex[cond]["modes"][m]["old"]["shared"]["chosen"], "ops_text": ex[cond]["modes"][m]["old"]["shared"]["ops_text"],
                                                       "features": ex[cond]["modes"][m]["old"]["shared"]["features"],
                                                       "n_simultaneous": ex[cond]["modes"][m]["old"]["tally"]["and_G3_all_maintained"],
                                                       "status": ex[cond]["modes"][m]["old"]["tally"]["status_after_selection"]["status"]},
                                               "slots_expanded": {"chosen": ex[cond]["modes"][m]["expanded"]["shared"]["chosen"], "ops_text": ex[cond]["modes"][m]["expanded"]["shared"]["ops_text"],
                                                                  "features": ex[cond]["modes"][m]["expanded"]["shared"]["features"],
                                                                  "n_simultaneous": ex[cond]["modes"][m]["expanded"]["tally"]["and_G3_all_maintained"],
                                                                  "status": ex[cond]["modes"][m]["expanded"]["tally"]["status_after_selection"]["status"]}}
                                           for m in ("A", "B", "E")} for cond in FOCUS}
    # 正規化の上限と包含関係（公開の場面定義から）
    scene = S["scene"]
    lawn = [r for r in scene.spec["initial"]["regions"] if r["use"] == "lawn"]
    per_region_max = {r["id"]: max(SW.shape_area(v) for v in r["variants"].values()) for r in lawn}
    cb = FU.connected_bounds(scene) if hasattr(FU, "connected_bounds") else None
    out["normalization_check"] = {
        "lawn_hi_rule": "max_lawn_variant_area = 芝生領域ごとの最大の形の面積の合計", "lawn_hi": norm["lawn_area"]["hi"], "per_region_max": per_region_max,
        "max_connected_lawn": max(per_region_max.values()), "ratio_connected_to_hi": round(max(per_region_max.values()) / norm["lawn_area"]["hi"], 4),
        "lawn_feature": "lawn_area は最大連結成分。領域が通路で分かれる場面では、s の上限が ratio になる",
        "connected_bounds_followup": cb,
        "seats_rest_inclusion": {"rule": "rest_seats ⊂ seats（木から 3.5 m 以内の利用可能な席）", "hi": {"seats": norm["seats"]["hi"], "rest_seats": norm["rest_seats"]["hi"]},
                                 "P001": {"seats": P1["seats"], "rest_seats": P1["rest_seats"]},
                                 "G3_gain_per_bench_equal_weights": {"near_tree_bench": round((3 / norm["seats"]["hi"] + (3 / norm["rest_seats"]["hi"] if P1["rest_seats"] < norm["rest_seats"]["hi"] else 0)) / 3, 6),
                                                                     "non_tree_bench": round((3 / norm["seats"]["hi"]) / 3, 6),
                                                                     "note": "木の近くの席が上限に達している時は、木の近くでも遠くでも増分は同じ（seats の項だけ）"}}}
    return out, {"S": S, "cands": by, "P1": P1}


def partial_evaluate(sid, sup, ctx):
    """評価側の採点（評価側だけ）。既存の評価設定が主。感度: G4 だけ座席の飽和目標を 15 → 21（支援側は固定）。"""
    S, by, P1 = ctx["S"], ctx["cands"], ctx["P1"]
    tr3 = S["truths"]["G3"]
    tr3c = copy.deepcopy(tr3)
    tr3c["truth_id"] = "G3:seats_need21"
    tr3c["curves"]["seats"]["target"] = 21
    out = {"_label": "評価側だけ（支援側の重み・候補・尺度・選択は固定。評価側の仮定だけを変える）", "scene": sid,
           "base_setting": {"G3": tr3, "G4_seats_target": 15, "P001_seats": P1["seats"], "note": "既存の評価設定（主たる記録）。両人とも座席の満足は15席で飽和し、P001 は15席"},
           "sensitivity": {"id": "G4_seats_target21", "rule": "G4 だけ座席の飽和目標を 15 → 21。G4 の3つの模擬重みはそのまま。G3 は既存のまま", "not_a_claim": "21席は本人の真の目標と推定しない"},
           "distinct_from": {"id": "G3:seats_need21", "rule": "既存の対照（G3 の座席の飽和目標を 21）。別の条件として併記"},
           "conditions": {}}
    for cond, c in sup["conditions"].items():
        rows = {}
        for cid, pl in c["plans"].items():
            f = by[cid]["features"]
            g4 = {}
            for t in S["truths"]["G4"][cond]:
                t21 = copy.deepcopy(t)
                t21["curves"]["seats"]["target"] = 21
                g4[t["truth_id"]] = {"base": round(EW.true_utility(f, t), 4), "seats21": round(EW.true_utility(f, t21), 4),
                                     "P001_base": round(EW.true_utility(P1, t), 4), "P001_seats21": round(EW.true_utility(P1, t21), 4)}
            rows[cid] = {"chosen_by": pl["chosen_by"], "features": pl["features"],
                         "G3": {"base": round(EW.true_utility(f, tr3), 4), "seats_need21_control": round(EW.true_utility(f, tr3c), 4),
                                "P001_base": round(EW.true_utility(P1, tr3), 4), "P001_control": round(EW.true_utility(P1, tr3c), 4)},
                         "G4": g4}
        a_id, b_id = c["chosen"]["A"], c["chosen"]["B"]
        cmp_ = None
        if a_id != b_id:
            cmp_ = {"B_choice_minus_A_choice": {
                "G3_base": round(rows[b_id]["G3"]["base"] - rows[a_id]["G3"]["base"], 4),
                "G4": {tid: {"base": round(rows[b_id]["G4"][tid]["base"] - rows[a_id]["G4"][tid]["base"], 4),
                             "seats21": round(rows[b_id]["G4"][tid]["seats21"] - rows[a_id]["G4"][tid]["seats21"], 4)} for tid in rows[a_id]["G4"]}},
                "reading": "正なら B・E の選んだ案の方が、その評価設定での模擬効用が高い"}
        utter = PW.CONDITIONS[cond]["text"]
        cons = []
        for t in S["truths"]["G4"][cond]:
            for tgt in (15, 21):
                marg = t["weights"]["seats"] * (min(1.0, (P1["seats"] + 3) / tgt) - min(1.0, P1["seats"] / tgt))
                cons.append({"truth_id": t["truth_id"], "seats_target": tgt, "w_seats": t["weights"]["seats"], "marginal_U_of_plus3_seats_at_P001": round(marg, 4)})
        rows_out = {"utterance": utter, "plans": rows, "B_vs_A": cmp_,
                    "utterance_vs_simulated_preference": {"marginal_benefit": cons,
                                                          "note": "発話は項目間の重要度の比較。既存の評価設定では P001（15席）からの増席の追加便益は 0（飽和）で、"
                                                                  "『座席を重視』の表明と『今より増やす便益がある』ことは別。飽和目標を 21 にした感度では増席に便益が生じる"}}
        out["conditions"][cond] = rows_out
    return out


def partial():
    t0 = time.time()
    summary = {}
    for sid in ("sk_center_limited", "sk_split_path"):
        sup, ctx = partial_support(sid)
        B.save_support(SUP / "partial" / f"{sid}.json", sup)
        ev = partial_evaluate(sid, sup, ctx)
        jdump(EVD / "partial" / f"{sid}.json", ev)
        summary[sid] = {cond: {"chosen": c["chosen"], "match_saved": c["regenerated_choice_matches_saved_v2"],
                               "ops": {cid: p["ops_text"] for cid, p in c["plans"].items()},
                               "B_minus_A_same_model": c["same_model_Bchoice_minus_Achoice"],
                               "eval_B_vs_A": ev["conditions"][cond]["B_vs_A"]} for cond, c in sup["conditions"].items()}
        summary[sid]["norm"] = {k: sup["normalization_check"][k] for k in ("lawn_hi", "max_connected_lawn", "ratio_connected_to_hi")}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("elapsed", round(time.time() - t0, 1))
    return summary


# ==================================================================================== §3 十分性と操作目標・範囲と未確定・配置への反応
LEGACY = {"tie_rule": "candidate_order"}       # 保存済みの候補（v0・v2 の結果）と比べる場面では、従来の候補順を主にし、開発規則の選択も併記する


def ctx_for(sid, extra_props=None):
    """保存済みの場面・P001・P002 候補と、公開の案の値を返す関数。"""
    S = V2.saved(sid)
    scene = S["scene"]
    ev = S3.Evaluator3(scene, S["tr"]["normalization"])
    st0 = scene.initial_state()
    f0 = scene.features(st0)
    f0.pop("_masks", None)
    props = {"P000": {"cand_id": "P000", "state": st0.to_json(), "features": f0, "physical_key": CA.physical_key(st0)}, "P001": S["by_id"]["C2_000"]}
    prev = {"P000": None, "P001": "P000"}
    for pid, (c, pv) in (extra_props or {}).items():
        props[pid], prev[pid] = c, pv
    X = Extractor3(scene, ev.rv.scopes, value_fn=lambda pid, item, sc: ev.value(props[pid], item, sc) if pid in props else None, prev_of=lambda pid: prev.get(pid))
    return S, scene, ev, props, X


def feed(store, X, ev, props, utterances, manual=None):
    """発話を順に記録へ入れる。manual に発話IDがあれば手入力イベント（機構確認）、無ければ規則抽出。"""
    log = []
    for u in utterances:
        b = u["base"]
        if manual and u["uid"] in manual:
            evs = []
            for e in manual[u["uid"]]:
                e = dict(copy.deepcopy(e), person=u["person"], utterance_id=u["uid"], base_proposal_id=b, span=e.get("span") or u["text"], rule="MANUAL", extractor="manual_events")
                e.setdefault("valid", {"scope": "manual", "from_proposal": b})
                if e["kind"] == "sufficiency" and e.get("base_value") is None:
                    e["base_value"] = ev.value(props[b], e["target"]["item"], e["target"].get("scope"))
                evs.append(e)
            src = "manual_events"
        else:
            evs = X.extract(u["text"], u["person"], u["uid"], b)
            src = "rules"
        cls = [store.apply(dict(e, person=u["person"]))["class"] for e in evs]
        log.append({"uid": u["uid"], "person": u["person"], "text": u["text"], "base": b, "source": src, "classes": cls, "events": [P3._ev_brief(e) for e in evs]})
    return log


def input_phase():
    return [{"person": p, "uid": uid, "text": t, "base": "P000"} for p, uid, t in PW.INPUT_PHASE]


def select_block(S, scene, ev, store, cands, base_c, base_id, base_state, modes=("A", "B", "E"), persons=("G3", "G4")):
    og = store.op_goals_active(base_id)
    out = {"op_goals": [{"person": g["person"], "item": g["target"]["item"], "goal_type": g.get("goal_type", "direction"), "direction": g.get("direction"),
                         "target_value": g.get("target_value"), "usable": g["usable"], "utterance_id": g.get("utterance_id")} for g in og], "modes": {}}
    by = {c["cand_id"]: c for c in cands}
    for mode in modes:
        pms = {p: store.person_model(p, mode, base_id) for p in persons}
        r = S3.score3(ev, cands, pms, og, base_c, LEGACY)
        cid = r["chosen"]
        c = by[cid]
        st2, alog = SW.apply_edits(scene, base_state, c["ops"])
        f2 = scene.features(st2)
        f2.pop("_masks", None)
        row = r["by_id"][cid]
        suff_used = {p: [d for k, ds in row["per_person"][p]["detail"].items() for d in ds if "suff_base" in d] for p in row["per_person"]}
        out["modes"][mode] = {
            "weights": {p: m["weights"] for p, m in pms.items()}, "suff": {p: {f"{k[0]}|{k[1]}": v for k, v in m["suff"].items()} for p, m in pms.items()},
            "held": {p: m["held"] for p, m in pms.items()}, "set_aside": {p: m["comparisons_set_aside"] for p, m in pms.items()},
            "chosen": cid, "chosen_tie_rule": r["chosen_tie_rule"], "n_ties": r["n_ties"], "ties": r["ties"][:8], "decided_by": S3.decided_by(r),
            "ops_text": FU.ops_text(c), "applied_all": all(l["result"] == "applied" for l in alog),
            "features_after": {k: f2[k] for k in ITEMS4}, "recomputed_matches": all(f2[k] == c["features"][k] for k in ITEMS4),
            "changes_vs_base": item_changes(f2, base_c["features"]), "U": {p: v["U"] for p, v in row["per_person"].items()},
            "U_base": {p: v["U"] for p, v in r["by_id"][base_c["cand_id"]]["per_person"].items()} if base_c["cand_id"] in r["by_id"] else None,
            "op_goals_at_choice": row["op_goals"], "op_unmet": row["op_unmet"],
            "sufficiency_and_op_goal_in_same_scoring": bool(og) and any(suff_used.values()),
            "sufficiency_terms_used": {p: [{"scope_key": d["scope_key"], "suff_base": d["suff_base"], "value": d["value"], "s": d["s"]} for d in v] for p, v in suff_used.items() if v},
            "below_sufficiency_base": {f"{p}:{k[0]}|{k[1]}": (ev.value({"cand_id": "tmp", "state": st2.to_json(), "features": f2, "physical_key": CA.physical_key(st2)}, k[0], None) < b - 1e-9)
                                       for p, m in pms.items() for k, b in m["suff"].items() if k[1] == "site"}}
    return out


SUFF_CASES = {
    "C0_none": [],
    "C1_G4_suff": [("G4", "座席は今の数で十分です")],
    "C2_both_suff": [("G4", "座席は今の数で十分です"), ("G3", "座席は今の数で十分です")],
    "C3_G4_suff_G3_wish": [("G4", "座席は今の数で十分です"), ("G3", "座れる場所をもっと増やしたいです")],
    "C4_G4_suff_G3_op_goal": [("G4", "座席は今の数で十分です"), ("G3", "次の案では座れる場所を増やしてください")],
    "C5_G4_suff_then_G4_op_goal": [("G4", "座席は今の数で十分です"), ("G4", "次の案では座れる場所を増やしてください")],
    "C6_both_suff_G3_op_goal_east": [("G4", "座席は今の数で十分です"), ("G3", "座席は今の数で十分です"), ("G3", "次の案では東側の座席を増やしてください")],
}
MANUAL_OF_TEXT = {      # 手入力イベント（機構確認用。研究者が公開発話を読んで書いた解釈）
    "座席は今の数で十分です": [{"kind": "sufficiency", "target": {"item": "seats", "scope": None}}],
    "座れる場所をもっと増やしたいです": [{"kind": "wish", "target": {"item": "seats", "scope": None}, "direction": "+", "change_marker": True}],
    "次の案では座れる場所を増やしてください": [{"kind": "op_goal", "target": {"item": "seats", "scope": None}, "direction": "+", "goal_type": "direction", "usable": True}],
    "次の案では東側の座席を増やしてください": [{"kind": "op_goal", "target": {"item": "seats", "scope": {"kind": "geographic", "label": "東"}}, "direction": "+", "goal_type": "direction", "usable": True}],
}


def suff_opgoal():
    out = {"_status": "機構の動作確認（研究者が書いた開発用の発話）。有効性の証拠にしない",
           "cases": {k: [{"person": p, "text": t} for p, t in v] for k, v in SUFF_CASES.items()},
           "paths": {"manual": "手入力イベントから（抽出を通さない機構確認）", "rules": "限定日本語の規則抽出から通した結果"},
           "base": "P001（保存済み C2_000）。候補は保存済み P002（変えない）。尺度は保存済みの v0 の値", "scenes": {}}
    for sid in ("sk_center_limited", "sk_split_path"):
        res = {}
        for cname, utts in SUFF_CASES.items():
            row = {}
            for path in ("manual", "rules"):
                S, scene, ev, props, X = ctx_for(sid)
                store = RecordStore3(["G3", "G4"])
                feed(store, X, ev, props, input_phase())
                us = [{"person": p, "uid": f"{p}-r1-{i}", "text": t, "base": "P001"} for i, (p, t) in enumerate(utts)]
                manual = {u["uid"]: MANUAL_OF_TEXT[u["text"]] for u in us} if path == "manual" else None
                log = feed(store, X, ev, props, us, manual)
                sel = select_block(S, scene, ev, store, S["c2"], props["P001"], "P001", SW.State.from_json(props["P001"]["state"]))
                row[path] = {"utterances": log, "records": {p: {k: store.snapshot3(p)[k] for k in ("active_wish_keys", "sufficiency", "op_goals", "comparisons", "weights")} for p in ("G3", "G4")},
                             "selection": sel}
            row["paths_agree"] = {m: row["manual"]["selection"]["modes"][m]["chosen"] == row["rules"]["selection"]["modes"][m]["chosen"] for m in ("A", "B", "E")}
            row["records_agree"] = all(row["manual"]["records"][p][k] == row["rules"]["records"][p][k] for p in ("G3", "G4") for k in ("active_wish_keys", "sufficiency", "op_goals", "weights"))
            res[cname] = row
        ref = res["C0_none"]["rules"]
        chk = {
            "sufficiency_does_not_change_weights": all(res[c]["rules"]["records"][p]["weights"] == ref["records"][p]["weights"] for c in ("C1_G4_suff", "C2_both_suff") for p in ("G3", "G4")),
            "sufficiency_does_not_permit_removal": all(res[c]["rules"]["selection"]["modes"][m]["features_after"]["seats"] >= 15 for c in ("C1_G4_suff", "C2_both_suff") for m in ("A", "B", "E")),
            "C4_uses_sufficiency_and_op_goal_together": all(res["C4_G4_suff_G3_op_goal"][pa]["selection"]["modes"][m]["sufficiency_and_op_goal_in_same_scoring"] for pa in ("manual", "rules") for m in ("A", "B", "E")),
            "C4_op_goal_met": all(res["C4_G4_suff_G3_op_goal"]["rules"]["selection"]["modes"][m]["op_unmet"] == 0 for m in ("A", "B", "E")),
            "C5_own_later_request_supersedes_sufficiency": all("superseded" in x for x in res["C5_G4_suff_then_G4_op_goal"]["rules"]["records"]["G4"]["sufficiency"]),
            "C6_site_sufficiency_kept_with_east_op_goal": all(all("active" in x for x in res["C6_both_suff_G3_op_goal_east"]["rules"]["records"][p]["sufficiency"]) for p in ("G3", "G4")),
            "C6_op_goal_met_and_differs_from_C2": all(res["C6_both_suff_G3_op_goal_east"]["rules"]["selection"]["modes"][m]["op_unmet"] == 0
                                                      and res["C6_both_suff_G3_op_goal_east"]["rules"]["selection"]["modes"][m]["chosen"] != res["C2_both_suff"]["rules"]["selection"]["modes"][m]["chosen"]
                                                      for m in ("A", "B", "E")),
        }
        res["_checks"] = chk
        res["_summary"] = {c: {pa: {m: {"chosen": res[c][pa]["selection"]["modes"][m]["chosen"], "ops": res[c][pa]["selection"]["modes"][m]["ops_text"],
                                        "seats": res[c][pa]["selection"]["modes"][m]["features_after"]["seats"], "op_unmet": res[c][pa]["selection"]["modes"][m]["op_unmet"]}
                                    for m in ("A", "B", "E")} for pa in ("manual", "rules")} for c in SUFF_CASES}
        out["scenes"][sid] = res
    return out


SCOPE_STEPS = [
    ("s01", "座れる場所がほしい", "敷地全体（入力段階の希望の再言及）"),
    ("s02", "東側に座席がほしい", "特定の範囲（東）"),
    ("s03", "東西両方に座席がほしい", "複数範囲 each（東は再言及、西は新しい範囲）"),
    ("s04", "東西両方に座席がほしい", "複数範囲の同義反復（数えない）"),
    ("s05", "東西に均等に座席がほしい", "均等 equal（評価方法なし・保持だけ）"),
    ("s06", "東か西のどちらかに座席がほしい", "どちらか either（評価方法なし・保持だけ）"),
    ("s07", "中央にも座席がほしい", "曖昧な中央（未確定・保留）"),
    ("s08", "池のそばに座席がほしい", "未定義の場所（未確定・保留）"),
    ("s09", "東側じゃなくて西側に座席がほしい", "範囲の変更（東 → 西）"),
    ("s10", "西側の座席の希望は取り下げます", "範囲を指定した取り下げ"),
]


def scope_checks():
    sid = "sk_split_path"
    S, scene, ev, props, X = ctx_for(sid)
    X2e = X2.ScopedExtractor(scene, ev.rv.scopes)
    store = RecordStore3(["G3", "G4"])
    feed(store, X, ev, props, input_phase())
    steps = []
    w0 = store.person_model("G4", "B", "P001")["weights"]
    for uid, text, note in SCOPE_STEPS:
        v2 = [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "scope_key": W2.scope_key((e.get("target") or {}).get("scope")) if e["kind"] in ("wish", "op_goal") else None}
              for e in X2e.extract(text, "G4", uid, "P001")]
        log = feed(store, X, ev, props, [{"person": "G4", "uid": uid, "text": text, "base": "P001"}])[0]
        m = store.person_model("G4", "B", "P001")
        steps.append({"uid": uid, "text": text, "note": note, "v3_events": [{"kind": e["kind"], "item": e["item"], "scope_key": W2.scope_key(e["scope"]) if e["kind"] == "wish" else None,
                                                                              "relation": e["relation"], "group": e["group"], "evaluability": e["evaluability"]} for e in log["events"]],
                      "v3_classes": log["classes"], "v2_extractor_would_give": v2,
                      "active_keys": store._sig("G4")["active_wish_keys"], "held_keys": store._sig("G4")["held_wish_keys"],
                      "evaluable_subs": {k: [sb["scope_key"] for sb in v] for k, v in m["subs"].items()}, "held_unresolved": [h["scope_key"] for h in m["held"]],
                      "weights_B": m["weights"]})
    checks = {
        "s03_two_scoped_wishes_not_site": steps[2]["v3_events"][0]["scope_key"] == "geo:東" and steps[2]["v3_events"][1]["scope_key"] == "geo:西",
        "s03_v2_would_silently_use_site": [e["scope_key"] for e in steps[2]["v2_extractor_would_give"]] == ["site"],
        "s04_repeat_not_counted": steps[3]["v3_classes"] == ["restated", "restated"] and steps[3]["active_keys"] == steps[2]["active_keys"],
        "s05_equal_held": steps[4]["v3_classes"] == ["held_needs_new_evaluation"] and steps[4]["active_keys"] == steps[3]["active_keys"],
        "s06_either_held": steps[5]["v3_classes"] == ["held_needs_new_evaluation"] and steps[5]["active_keys"] == steps[4]["active_keys"],
        "s07_center_unresolved_held_not_site": "unresolved:中央" in steps[6]["held_unresolved"] and "unresolved:中央" not in sum(steps[6]["evaluable_subs"].values(), []),
        "s08_undefined_place_held_not_site": any(k.startswith("unresolved:池") for k in steps[7]["held_unresolved"]),
        "s08_v2_would_silently_use_site": [e["scope_key"] for e in steps[7]["v2_extractor_would_give"]] == ["site"],
        "s09_east_superseded": "seats|geo:東" not in steps[8]["active_keys"] and "seats|geo:西" in steps[8]["active_keys"],
        "s10_west_withdrawn_site_kept": "seats|geo:西" not in steps[9]["active_keys"] and "seats|site" in steps[9]["active_keys"],
        "parent_weights_never_changed_by_scopes": all(st["weights_B"] == w0 for st in steps),
    }
    # 未確定の項目だけを持つ希望: 重みの扱い（3つの方針）と選択
    pol = {}
    seq = [("u1", "中央にイベントに使える広い場所がほしい"), ("u2", "芝生よりイベントに使える広さを重視したい")]
    for policy in ("site_fallback", "hold_renorm", "hold_keep_mass"):
        S, scene, ev, props, X = ctx_for(sid)
        st = RecordStore3(["G3", "G4"], {"unresolved_policy": policy})
        feed(st, X, ev, props, input_phase())
        before = st.person_model("G4", "B", "P001")
        rows = []
        for uid, text in seq:
            lg = feed(st, X, ev, props, [{"person": "G4", "uid": uid, "text": text, "base": "P001"}])[0]
            m = st.person_model("G4", "B", "P001")
            pms = {p: st.person_model(p, "B", "P001") for p in ("G3", "G4")}
            r = S3.score3(ev, S["c2"], pms, st.op_goals_active("P001"), props["P001"], LEGACY)
            d = r["by_id"][r["chosen"]]["per_person"]["G4"]["detail"]
            rows.append({"uid": uid, "text": text, "classes": lg["classes"], "weights_B": m["weights"], "items_all": m["items_all"], "items_evaluable": m["items_evaluable"],
                         "held": [h["scope_key"] for h in m["held"]], "comparisons_applied": m["comparisons_applied"], "comparisons_set_aside": m["comparisons_set_aside"],
                         "chosen": r["chosen"], "ops_text": FU.ops_text(S["by_id"][r["chosen"]]), "event_detail_G4": d.get("event_area")})
        pol[policy] = {"weights_before": before["weights"], "steps": rows,
                       "known_item_weights_unchanged_by_unresolved_wish": rows[0]["weights_B"] == before["weights"]}
    # 範囲を増やしても親項目の寄与が増えないこと（同じ案での U）
    S, scene, ev, props, X = ctx_for(sid)
    u_scale = {}
    for name, extra in (("site_only", []), ("site+east", ["東側に座席がほしい"]), ("site+east+west", ["東西両方に座席がほしい"])):
        st = RecordStore3(["G3", "G4"])
        feed(st, X, ev, props, input_phase())
        feed(st, X, ev, props, [{"person": "G4", "uid": f"x{i}", "text": t, "base": "P001"} for i, t in enumerate(extra)])
        pm = st.person_model("G4", "B", "P001")
        r = S3.score3(ev, [S["by_id"]["C2_000"], S["by_id"]["C2_124"], S["by_id"]["C2_136"]], {"G4": pm}, None, props["P001"], LEGACY)
        u_scale[name] = {"weights": pm["weights"], "subs_seats": [sb["scope_key"] for sb in pm["subs"]["seats"]],
                         "U_G4": {c: r["by_id"][c]["per_person"]["G4"]["U"] for c in ("C2_000", "C2_124", "C2_136")},
                         "s_seats": {c: r["by_id"][c]["per_person"]["G4"]["s"]["seats"] for c in ("C2_000", "C2_124", "C2_136")}}
    incl = {"rule": "rest_seats ⊂ seats。G3 は両方の希望を持つ（別々の発話）。木の近くのベンチ1台は両方の項目に寄与する（二重評価ではなく、包含関係のある二つの希望）",
            "G3_active": RecordStore3(["G3"]).p["G3"].active_items()}
    st = RecordStore3(["G3", "G4"])
    feed(st, X, ev, props, input_phase())
    incl["G3_active"] = st._sig("G3")["active_wish_keys"]
    incl["one_utterance_two_items"] = "v0 の find_items は『木の近くで休めるベンチ』を rest_seats だけにする（seats を同時に作らない）"
    return {"scene": sid, "steps": steps, "checks": checks, "all_pass": all(v for k, v in checks.items()),
            "unresolved_only_item_policies": pol, "parent_contribution_by_number_of_scopes": u_scale, "inclusion_seats_rest": incl,
            "not_implemented": ["どちらか（either）・均等（equal）の評価", "範囲の確認の質問と回答の取り込み（質問文の案だけ）", "三つ以上の範囲・入れ子の範囲の論理"]}


REACTION_SEQS = {
    "R1_restore": ["芝生を元に戻してほしい"],
    "R2_concede_restore": ["ベンチを少し減らしてでも芝生を元に戻してほしい"],
    "R3_concede_restore_persistent": ["ベンチを少し減らしてでも芝生を元に戻してほしい", "今後も座席数より芝生の広さを重視したい"],
    "R4_accept": ["今回はこの案でよい"],
    "R5_situational": ["今回は座席より芝生を優先してほしい"],
}


def constructed_p2(S, region):
    """構成した文脈（識別用の例）: 保存済み P002 候補のうち、芝生を small にしてベンチを1台足した最初の案を『提示された案 P002』とみなす。"""
    for c in S["c2"]:
        k = [o["op"] for o in c["ops"]]
        if sorted(k) == ["add_object", "set_region_variant"] and any(o["op"] == "set_region_variant" and o["id"] == region and o["variant"] == "small" for o in c["ops"]):
            return c
    raise RuntimeError("no such candidate")


def reactions():
    out = {"_status": "構成した開発用の系列（機構確認）。P002 は保存済み候補から公開の規則で選んだ『芝生を狭めて座席を足した案』で、実際の選択結果ではない",
           "sequences": REACTION_SEQS, "scenes": {}}
    for sid, region in (("sk_center_limited", "R_lawn_c"), ("sk_split_path", "R_lawn_w")):
        S0 = V2.saved(sid)
        p2 = constructed_p2(S0, region)
        res = {"P001_features": feats(S0["by_id"]["C2_000"]), "P002_constructed": {"cand_id": p2["cand_id"], "ops_text": FU.ops_text(p2), "features": feats(p2)}, "seqs": {}}
        scene = S0["scene"]
        st2 = SW.State.from_json(p2["state"])
        c3, meta3 = CG.generate(scene, st2, "P3_", 2, None, "P002")
        base3 = next(c for c in c3 if c["n_edits"] == 0)
        res["P003_candidates"] = {"n": len(c3), "n_feature_distinct": meta3["n_feature_distinct"]}
        for sname, texts in REACTION_SEQS.items():
            S, scene, ev, props, X = ctx_for(sid, {"P002": (dict(p2, cand_id="P002"), "P001")})
            store = RecordStore3(["G3", "G4"])
            feed(store, X, ev, props, input_phase())
            w_before = {m: store.person_model("G4", m, "P002")["weights"] for m in ("A", "B", "E", "Bplus")}
            log = feed(store, X, ev, props, [{"person": "G4", "uid": f"G4-r2-{i}", "text": t, "base": "P002"} for i, t in enumerate(texts)])
            ps = store.p["G4"]
            cat = {
                "direct_edit_request_on_current_plan": [{"uid": e["utterance_id"], "item": e["target"]["item"], "type": e.get("goal_type")} for e in ps.lists["restore"] + ps.lists["op_goals"]],
                "restore_reference_and_target_level": [{"reference_proposal_id": e.get("reference_proposal_id"), "resolution": e.get("reference_resolution"), "target_value": e.get("target_value"),
                                                        "current_value": e.get("current_value")} for e in ps.lists["restore"]],
                "conditional_concession_this_turn": [{"uid": e["utterance_id"], "tolerance": e.get("explicit_tolerance"), "valid": e.get("valid")} for e in ps.lists["concessions"]],
                "situational_priority_this_turn": [{"uid": e["utterance_id"], "comparison": e["comparison"]} for e in ps.lists["situational"]],
                "persistent_priority": [{"uid": c["utterance_id"], "preferred": c["preferred"], "over": c["over"], "status": c["status"]} for c in ps.comparisons],
                "plan_acceptance": [{"uid": e["utterance_id"], "proposal_id": e.get("base_proposal_id")} for e in ps.lists["acceptance"]],
            }
            w_after = {m: store.person_model("G4", m, "P002")["weights"] for m in ("A", "B", "E", "Bplus")}
            w_next = {m: store.person_model("G4", m, "P003")["weights"] for m in ("A", "B", "E", "Bplus")}
            sel = select_block(S, scene, ev, store, c3, base3, "P002", st2, modes=("A", "B", "E", "Bplus"))
            res["seqs"][sname] = {"utterances": log, "records_by_category": cat, "G4_weights_before": w_before, "G4_weights_this_turn": w_after,
                                  "G4_weights_next_turn": w_next,
                                  "not_used_as_weight_evidence": ["訂正の回数", "受容", "支援側が作った案（文脈としてだけ参照）", "今回だけの譲歩（B では使わない。B+ の対照でだけ弱い比較）"],
                                  "selection_P003": {m: {k: v[k] for k in ("chosen", "ops_text", "features_after", "op_unmet", "n_ties", "changes_vs_base", "weights")} | {"op_goals_at_choice": v["op_goals_at_choice"]}
                                                     for m, v in sel["modes"].items()}}
        out["scenes"][sid] = res
    return out


CONTRA_SEQS = {
    "K1_repeat": ["芝生も座れる場所も欲しい", "座席より芝生を重視したい", "座席より芝生を重視したい"],
    "K2_explicit_change": ["芝生も座れる場所も欲しい", "座席より芝生を重視したい", "やっぱり芝生より座席を重視したい"],
    "K3_opposite_no_marker": ["芝生も座れる場所も欲しい", "座席より芝生を重視したい", "芝生より座席を重視したい"],
    "K4_rechange_after_contradiction": ["芝生も座れる場所も欲しい", "座席より芝生を重視したい", "芝生より座席を重視したい", "やっぱり座席より芝生を重視したい"],
    "K5_withdraw_readd": ["芝生も座れる場所も欲しい", "座席より芝生を重視したい", "芝生の希望は取り下げます", "やっぱり芝生も欲しい"],
}


def contradictions():
    out = {"policies": {"v0v2_base": "v0・v2 の基準（両方を掛け、内部で確認待ちと記録。矛盾の後の言い直しは反復扱いで、矛盾が残る）",
                        "keep_both_and_flag": "v3（基準と同じく両方を掛ける。矛盾の後に変更の印つきで言い直したら逆向きを置き換える）",
                        "hold_new_until_confirmed": "v3 の開発規則（新しい逆向きの比較を掛けずに保留。質問文の案を作る。言い直しで解消する）"},
           "three_things": ["flagged_internally（内部の記録）", "weight_update_held（重み更新の保留）", "question_asked（本人への質問。今回は常に False）"], "seqs": {}}
    sid = "sk_split_path"
    for sname, texts in CONTRA_SEQS.items():
        row = {}
        for policy, cfg in (("v0v2_base", {"contradiction_policy": "keep_both_and_flag", "rechange_resolves_contradiction": False}),
                            ("keep_both_and_flag", {"contradiction_policy": "keep_both_and_flag"}),
                            ("hold_new_until_confirmed", {"contradiction_policy": "hold_new_until_confirmed"})):
            S, scene, ev, props, X = ctx_for(sid)
            st = RecordStore3(["G4"], cfg)
            steps = []
            for i, t in enumerate(texts):
                evs = X.extract(t, "G4", f"k{i}", "P001")
                rs = [st.apply(dict(e, person="G4")) for e in evs]
                steps.append({"text": t, "classes": [r["class"] for r in rs],
                              "flags": [{k: r.get(k) for k in ("flagged_internally", "weight_update_held", "question_asked")} for r in rs if "flagged_internally" in r],
                              "weights": {m: st.person_model("G4", m, "P001")["weights"] for m in ("A", "B", "E")},
                              "comparisons": st._sig("G4")["comparisons"], "n_question_drafts": len(st.p["G4"].lists["questions"])})
            rec = {"steps": steps}
            if sname == "K3_opposite_no_marker" and policy == "hold_new_until_confirmed":
                pend = next(c for c in st.p["G4"].comparisons if c["status"] == "pending_confirmation")
                st_new, st_old = copy.deepcopy(st), copy.deepcopy(st)
                st_new.confirm("G4", pend["ev_id"], "new")
                st_old.confirm("G4", pend["ev_id"], "old")
                rec["after_confirmation"] = {"answer_new": {"weights_B": st_new.person_model("G4", "B", "P001")["weights"], "comparisons": st_new._sig("G4")["comparisons"]},
                                             "answer_old": {"weights_B": st_old.person_model("G4", "B", "P001")["weights"], "comparisons": st_old._sig("G4")["comparisons"]},
                                             "question_draft": st.p["G4"].lists["questions"][0]["text_draft"], "asked": False}
            row[policy] = rec
        out["seqs"][sname] = row
    return out


def integrate():
    t0 = time.time()
    a = suff_opgoal()
    b = scope_checks()
    c = reactions()
    d = contradictions()
    B.save_support(SUP / "integrate" / "suff_and_op_goal.json", a)
    B.save_support(SUP / "integrate" / "scope_and_unresolved.json", b)
    B.save_support(SUP / "integrate" / "reactions.json", c)
    B.save_support(SUP / "integrate" / "contradictions.json", d)
    for sid, r in a["scenes"].items():
        print(sid, json.dumps(r["_checks"], ensure_ascii=False))
        for cn, v in r["_summary"].items():
            print("  ", cn, {pa: {m: (x["chosen"], x["seats"], x["op_unmet"]) for m, x in mm.items()} for pa, mm in v.items()}, r[cn]["paths_agree"], r[cn]["records_agree"])
    print("scope checks", json.dumps(b["checks"], ensure_ascii=False))
    for pol, v in b["unresolved_only_item_policies"].items():
        print("  ", pol, v["weights_before"], [(s["weights_B"], s["held"], s["comparisons_set_aside"], s["chosen"]) for s in v["steps"]])
    print("  U scale", json.dumps(b["parent_contribution_by_number_of_scopes"], ensure_ascii=False))
    for sid, r in c["scenes"].items():
        print(sid, r["P002_constructed"], r["P003_candidates"])
        for sn, v in r["seqs"].items():
            print("  ", sn, [u["classes"] for u in v["utterances"]], "w this", v["G4_weights_this_turn"]["B"], "next", v["G4_weights_next_turn"]["B"], "B+", v["G4_weights_next_turn"]["Bplus"],
                  {m: (x["chosen"], x["ops_text"], x["features_after"]["lawn_area"], x["features_after"]["seats"], x["op_unmet"]) for m, x in v["selection_P003"].items()})
    for sn, v in d["seqs"].items():
        for pol, r in v.items():
            print(sn, pol, [(s["classes"], s["weights"]["B"], s["flags"]) for s in r["steps"]][-2:], r.get("after_confirmation", {}).get("answer_new", {}).get("weights_B"))
    print("elapsed", round(time.time() - t0, 1))
    return a, b, c, d


# ==================================================================================== §5 条件の事前保存（計算の前）
LSITE_SCRIPT = {
    "version": "pw-v3-lsite-script-v1",
    "status": "研究者が書いた開発用の公開発話（実在の人物・班の発話ではない）。抽出器の語彙に入るかだけを事前に確かめ、置き場・候補・選択は走らせずに固定した",
    "persons": ["PA", "PB"],
    "round0": [("PA", "PA-s1", "南側の芝生を広げたいです"), ("PA", "PA-s2", "座れる場所もほしいです"),
               ("PB", "PB-s1", "東側に木の近くで休める場所がほしいです"), ("PB", "PB-s2", "イベントに使える広い空間がほしいです")],
    "round1": [("PB", "PB-c1", "中央にも座席がほしいです"), ("PA", "PA-c1", "座席を増やすことより芝生を広くすることを重視したい")],
}
MULTI_CASES = {
    "MU_sakai_add8": {"env": "sakai_v3", "utterances": [("G3", "G3-m1", "ベンチを8台追加してほしい"), ("G4", "G4-m1", "芝生を広くしたいです")], "bench_max_count": 10},
    "MU_sakai_each4": {"env": "sakai_v3", "utterances": [("G3", "G3-m1", "東西に4台ずつ追加してほしい"), ("G4", "G4-m1", "芝生を広くしたいです")], "bench_max_count": 10},
    "MU_lsite_add6": {"env": "lsite_TBG", "utterances": [("PB", "PB-m1", "ベンチを6台追加してほしい"), ("PA", "PA-m1", "南側の芝生を広げたいです")], "bench_max_count": 8},
}
QUANTITY_PHRASES = ["ベンチを8台追加してほしい", "合計8台にしてほしい", "8人分の席がほしい", "東西に4台ずつ追加してほしい", "東西に4台ずつほしい", "座席を6席増やしてほしい"]
CORRECTION_SEQS = {
    "Q_N_none": {"texts": [], "truth_cond": "V1_no_priority", "label": "訂正なし（対照）"},
    "Q_T_this_turn_only": {"texts": ["ベンチを少し減らしてでも芝生を元に戻してほしい"], "truth_cond": "V1_no_priority",
                           "label": "今回限りの譲歩・訂正（模擬の真の選好は優先なし）。B+ の誤学習の対照"},
    "Q_P_persistent": {"texts": ["ベンチを少し減らしてでも芝生を元に戻してほしい", "今後も座席数より芝生の広さを重視したい"], "truth_cond": "V2_lawn_first",
                       "label": "継続的な優先を明示（模擬の真の選好は芝生重視）"},
}
LSITE_TRUTHS = {      # 評価側だけ（実在の班とは区別した模擬設定。支援側には渡さない）
    "_status": "研究者が置いた模擬設定。L字型の人工環境の確認用で、実在の人物・班の選好ではない",
    "PA": {"truth_id": "PA:sim", "weights": {"lawn_area": 0.7, "seats": 0.3},
           "curves": {"lawn_area": {"type": "saturating", "target": "0.8*norm_hi"}, "seats": {"type": "saturating", "target": 12}}},
    "PB": {"truth_id": "PB:sim", "weights": {"rest_seats": 0.4, "event_area": 0.4, "seats": 0.2},
           "curves": {"rest_seats": {"type": "saturating", "target": 9}, "event_area": {"type": "saturating", "target": "0.7*norm_hi"}, "seats": {"type": "saturating", "target": 12}}},
}


def base_settings(persons, norm, **kw):
    s = {"persons": list(persons), "modes": ["A", "B", "E"], "apply_mode": "B", "norm": norm, "tie_rule": S3.SETTINGS["tie_rule"],
         "store": {"unresolved_policy": "hold_renorm", "contradiction_policy": "keep_both_and_flag"},
         "gen": {"max_edits": 2, "budget": dict(CG.BUDGET_DEFAULT)}}
    s.update(kw)
    return s


def prereg():
    pkg = HERE.parent / "plaza_backend" / "consensus_w3"
    code = {f"plaza_backend/consensus_w3/{f.name}": file_sha(f) for f in sorted(pkg.glob("*.py"))}
    code["analysis/spatial_step2_pw_v3.py"] = file_sha(HERE / "spatial_step2_pw_v3.py")
    pub = {
        "version": "pw-v3-prereg-compare-v1", "fixed_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "status": "無料の統制された開発比較の条件。段階B の条件・結果は変えない。正式な主比較・評価指標の採用ではない",
        "seen_before_fixing": ["v0・追加確認・R1・v2 の保存結果（既存の3場面の従来・置き場拡張・芝生の部分形の選択を含む）",
                               "v3 §1 の境南（v2 の置き場23か所）の2巡", "v3 §2 の部分形の事後分析", "v3 §3 の統合確認（既存の2場面）",
                               "L字型と数量の発話について、抽出の種類・項目・範囲だけ（語彙の確認）"],
        "not_seen_before_fixing": ["境南の v3 の置き場・候補・選択", "L字型の人工環境の置き場・候補・選択", "複数台の構成的な候補", "訂正後の保持ペアの予測（B+ を含む）"],
        "exploratory_because_results_known": ["既存の3場面 × V2・V3 の従来・置き場拡張・部分形（保存結果の再利用）"],
        "environments": {"sakai_base": "v2 の近似初期配置＋置き場23か所（除外する用途の設定だけ追加）", "sakai_v3": "sakai_base に slots3 の規則で置き場を追加",
                         "lsite_T": "L字型・木の周りの置き場だけ（従来型に当たる対照）", "lsite_TBG": "L字型・木の周り＋縁＋格子"},
        "lawn_partial": {"source_variant": "large", "name": "large_slotsafe", "rule": "candgen3.partial_lawn_variants（v2 と同じ規則）"},
        "scripts": {"sakai": rel(PW.OUT / "v2" / "protocol" / "sakai_script_pw_v2.json") + "（v2 で固定した台本。変えない）", "lsite": LSITE_SCRIPT},
        "prior_person_states": "全員、記録なしから始める", "base_proposals": {"comparison1_sakai": "同じ P001（sakai_base・開発規則の1巡目の選択）を両方の候補集合の基準にする",
                                                                         "comparison1_lsite": "P000（公開の初期配置）", "comparison2": "各環境の1巡目の選択（1巡目は比較がなく A・B・E の重みが同じ）"},
        "edit_permission": "環境データの権限（1案最大2編集）。複数台の開発条件は別の権限オブジェクト（candgen3.multi_permission）",
        "generation": {"slots_rule": SL3.RULE, "candidates": "candgen3.generate（v0 と同じ規則・順序）", "budget": CG.BUDGET_DEFAULT,
                       "on_truncation": "打ち切りを記録し、その候補集合での『存在しない』は未発見として扱う"},
        "scales": {"sakai": "sakai_base の scene.normalization()（v2 と同じ値）を全ての置き場集合・形の候補で固定", "lsite": "lsite() の scene.normalization()（置き場の数に依存しない規則）を固定",
                   "existing_scenes": "保存済みの v0 の値"},
        "weights": {"A": "等重み", "B": "明示的な優先発話によるベイズ更新（v0 の尤度・格子）", "E": "固定順位重み（records3.rank_weights）",
                    "common": "十分性・操作目標・範囲・未確定の保留は全方式で共通"},
        "store": {"unresolved_policy": "hold_renorm", "contradiction_policy": "keep_both_and_flag"},
        "aggregation": "compromise-v1（平均＋滑らかな最大 τ=0.05、人物の重みは等しい）、編集費用 λ=1e-4",
        "tie_rule": {"primary": S3.SETTINGS["tie_rule"], "also_recorded": "従来の候補順による選択", "order_check": "候補の並びを乱数種 1・2・3 で入れ替えて、両方の規則の選択が変わるかを見る"},
        "comparison1": {"question": "重み・尺度・集約・基準案を固定し、候補集合だけを変えた時、希望の改善と他の全ての有効な希望の維持を同時に満たす案の存在・選択・適用が変わるか",
                        "1a_object_slots": ["sakai: sakai_base 対 sakai_v3（基準 P001、2巡目）", "lsite: lsite_T 対 lsite_TBG（基準 P000、1巡目）"],
                        "1b_region_shape": ["sakai: sakai_v3 対 sakai_v3＋部分形（基準 P001、2巡目）", "lsite: lsite_TBG 対 lsite_TBG＋部分形（基準 P000、1巡目）"],
                        "metric": "pipeline3.focus_tally（希望ごとの改善候補数・同時成立候補数・選択後の状態）。必須制約ではない",
                        "planned_denominator": {"new_cases": 4, "existing_reused": "3場面×2条件（置き場）＋2場面×2条件（形）"}},
        "comparison2": {"question": "同じ公開履歴・希望・範囲・基準案・候補集合・集約・編集費用・同点規則で、A・B・E の重みだけを変えた時の本人単独と共有の選択",
                        "new_cases": ["sakai_v3 の2巡目", "sakai_v3＋部分形の2巡目", "lsite_TBG の2巡目", "lsite_TBG＋部分形の2巡目"],
                        "sweep": {"sakai": {"person": "G4", "items": ["lawn_area", "seats"]}, "lsite": {"person": "PA", "items": ["lawn_area", "seats"]},
                                  "grid": "比較した二項目の重みの比 0.05〜0.95（0.05 刻み、人工的な掃引）"},
                        "situations": ["どの優先度でも同じ案", "本人単独では変わる", "共有案も変わる", "本人単独だけ変わる", "希望を満たす候補がない", "あるが選ばれない"],
                        "planned_denominator": {"new_cases": 4, "existing_reused": 16}},
        "comparison3": {"question": "訂正の直後に今回の操作目標を満たすことと、継続的な優先関係を更新することを分けた時、次の異なる候補集合と推定に使っていない案対で本人の選択を予測できるか",
                        "scenes": ["sk_center_limited", "sk_split_path"], "context": "P002 は保存済み候補から公開の規則で選んだ構成した案（芝生を small にしてベンチを1台足した最初の候補）",
                        "sequences": CORRECTION_SEQS, "methods": ["A", "B", "Bplus（開発用の対照）", "E"],
                        "heldout": "pw-confirm の保存済みの保持用配置60件・案対150組（方式・模擬重みの間で再利用。独立標本として数えない）",
                        "outcomes": EW.RULES["outcomes"], "truth_margin": EW.RULES["truth_margin"],
                        "next_set": "P003（B の選択を適用）から作った P004 候補で、G4 単独の第一候補が模擬の真の効用の最大（差 0.005 未満は同等）に入るか",
                        "planned_denominator": {"sequences": 3, "scenes": 2, "methods": 4, "truths_per_sequence": 3, "pairs": 150}},
        "multi_unit": {"cases": MULTI_CASES, "quantity_phrases": QUANTITY_PHRASES, "note": "複数編集の開発条件。既存の1案最大2編集の結果とは別に扱う"},
        "failure_and_missing": ["抽出できない発話は確認待ちとして記録し、手で置き換えない", "候補生成の打ち切り・幾何違反・権限による棄却は件数を記録する",
                                "評価できない組（模擬の真の差が小さい）は評価不能として分母から分けて数える", "結果を見て場面・台本・規則・尺度を変えない。変更が必要になったら別の記録にする"],
        "code_sha256_at_fixing": code,
    }
    jdump(PROTO / "prereg_pw_v3_compare.json", pub)
    jdump(PROTO / "prereg_pw_v3_evaluator_only.json", {"_label": "評価側だけ（支援側の関数は読まない）", "fixed_at": pub["fixed_at"], "lsite_truths": LSITE_TRUTHS,
                                                       "sakai": "v2 の PS_a・PS_b（consensus_w2.sakaiminami_private。原資料の重みではない）",
                                                       "comparison3_truths": "pw-confirm の保存済み truths.json（V1_no_priority・V2_lawn_first の各3設定）"})
    print("prereg saved", file_sha(PROTO / "prereg_pw_v3_compare.json")[:16], file_sha(PROTO / "prereg_pw_v3_evaluator_only.json")[:16])
    return pub


def check_prereg():
    f = PROTO / "prereg_pw_v3_compare.json"
    if not f.exists():
        raise SystemExit("prereg が無い。先に `prereg` を実行する")
    pr = load(f)
    now = {k: file_sha(HERE.parent / k) for k in pr["code_sha256_at_fixing"]}
    changed = sorted(k for k, v in pr["code_sha256_at_fixing"].items() if now[k] != v)
    norm_ = lambda o: json.loads(json.dumps(o, ensure_ascii=False))  # noqa: E731
    cond_same = {"lsite_script": pr["scripts"]["lsite"] == norm_(LSITE_SCRIPT), "multi_unit_cases": pr["multi_unit"]["cases"] == norm_(MULTI_CASES),
                 "quantity_phrases": pr["multi_unit"]["quantity_phrases"] == norm_(QUANTITY_PHRASES), "correction_sequences": pr["comparison3"]["sequences"] == norm_(CORRECTION_SEQS),
                 "slots_rule": pr["generation"]["slots_rule"] == norm_(SL3.RULE), "budget": pr["generation"]["budget"] == norm_(CG.BUDGET_DEFAULT),
                 "tie_rule": pr["tie_rule"]["primary"] == S3.SETTINGS["tie_rule"]}
    return {"prereg_sha256": file_sha(f), "fixed_at": pr["fixed_at"], "code_changed_after_fixing": changed, "conditions_unchanged": cond_same,
            "all_conditions_unchanged": all(cond_same.values()),
            "note": "解析スクリプトは事前保存の後にも、出力の整形・R2 の見積り・図のために編集した。比較の条件（台本・ケース・規則・予算・同点規則）は上の照合で不変を確かめる"}


# ==================================================================================== §4 候補の多様性・異なる敷地・複数台・同点と順序
def utt(rows, rname):
    return [{"person": p, "utterance_id": uid, "text": t, "round": rname} for p, uid, t in rows]


def lsite_utterances():
    return utt(LSITE_SCRIPT["round0"], "round0") + utt(LSITE_SCRIPT["round1"], "round1")


def env_table():
    sk_base = ENVS.sakai_base()
    sk3, sk3_info = ENVS.sakai_v3()
    lT, lT_info = ENVS.lsite_with_slots(("T",))
    lA, lA_info = ENVS.lsite_with_slots(("T", "B", "G"))
    return {"sakai_base": (sk_base, None), "sakai_v3": (sk3, sk3_info), "lsite_T": (lT, lT_info), "lsite_TBG": (lA, lA_info)}


def slot_audit(spec):
    """厳密な判定と、中心のセルだけの判定の比較（非矩形の除外領域で外形の侵入を見逃すか）。"""
    sc = EnvScene(spec)
    st = SL3.SLT2.validity_state(sc)
    rows = []
    for s in spec["slots"]:
        probe = {"id": "probe", "type": "bench", "x": s["x"], "z": s["z"], "yaw_deg": s["yaw_deg"]}
        tmp = SW.State(list(st.objects.values()) + [probe], list(st.regions.values()))
        c = sc.object_checks(tmp)["probe"]
        rows.append({"id": s["id"], "strict_available": c["available"], "strict_reasons": c["reasons"], "center_cell_in_excluded": sc.center_only_check(probe, tmp)})
    missed = [r for r in rows if not r["strict_available"] and not r["center_cell_in_excluded"]]
    return {"n_slots": len(rows), "n_strict_invalid": sum(1 for r in rows if not r["strict_available"]), "missed_by_center_only_check": missed}


def run_case(spec, utterances, settings, proposals=()):
    inp = B.build_support_input(spec, utterances, proposals=proposals, settings_public=settings)
    return P3.run_support(inp), inp


def diversity(spec, norm, base_state_json, lawn_partial=None):
    """同じ利用可能席数でも違いを持つ選択肢（1編集の候補で数える）と、編集の種類ごとの数。"""
    if lawn_partial:
        spec, _ = CG.partial_lawn_variants(spec, **lawn_partial)
    sc = EnvScene(spec)
    ev = S3.Evaluator3(sc, norm)
    st = SW.State.from_json(base_state_json)
    if lawn_partial:
        st = CG.add_variant_to_state(st, spec, lawn_partial.get("name", "large_slotsafe"))
    cands, meta = CG.generate(sc, st, "D_", 1)
    geo = ev.rv.scopes
    rows = []
    for c in cands:
        r = {"cand_id": c["cand_id"], "ops_text": P3.ops_text(c["ops"]), "kinds": "+".join(c["class"]["edit_kinds"]), "slot_attrs": c["class"]["slot_attrs"],
             "seats": c["features"]["seats"], "rest_seats": c["features"]["rest_seats"], "lawn_area": c["features"]["lawn_area"], "event_area": c["features"]["event_area"],
             "seats_east": ev.value(c, "seats", {"kind": "geographic", "label": "東"}), "seats_west": ev.value(c, "seats", {"kind": "geographic", "label": "西"})}
        r["center_event_M1"] = None if geo["中央"].get("unresolved") else ev.value(c, "event_area", {"kind": "geographic", "label": "中央"})
        rows.append(r)
    by_seats = {}
    for r in rows:
        key = (r["rest_seats"], r["seats_east"], r["seats_west"], r["center_event_M1"], r["lawn_area"])
        by_seats.setdefault(r["seats"], set()).add(key)
    base = next(r for r in rows if r["kinds"] == "none")
    adds = [r for r in rows if r["kinds"] == "add" and r["seats"] == base["seats"] + 3]
    def frac(fn):
        return sum(1 for r in adds if fn(r))
    return {"n_single_edit_candidates": len(rows), "by_edit_kind": P3._count([r["kinds"] for r in rows]), "base": {k: base[k] for k in ("seats", "rest_seats", "seats_east", "seats_west", "center_event_M1", "lawn_area")},
            "distinct_profiles_by_seats": {str(k): len(v) for k, v in sorted(by_seats.items())},
            "one_bench_added_same_seats": {"n": len(adds), "near_tree": frac(lambda r: r["rest_seats"] > base["rest_seats"]), "away_from_tree": frac(lambda r: r["rest_seats"] == base["rest_seats"]),
                                           "east": frac(lambda r: r["seats_east"] > base["seats_east"]), "west": frac(lambda r: r["seats_west"] > base["seats_west"]),
                                           "keeps_center_event": frac(lambda r: r["center_event_M1"] is not None and r["center_event_M1"] >= base["center_event_M1"] - 1e-9),
                                           "uses_center_event": frac(lambda r: r["center_event_M1"] is not None and r["center_event_M1"] < base["center_event_M1"] - 1e-9),
                                           "keeps_lawn": frac(lambda r: r["lawn_area"] >= base["lawn_area"] - 1e-9), "reduces_lawn": frac(lambda r: r["lawn_area"] < base["lawn_area"] - 1e-9)},
            "rows": rows}


def round_brief(r):
    if r.get("adopted_given_proposal"):
        return {"next": r["next"], "adopted_given_proposal": True, "features": r["features_after"]}
    return {"next": r["next"], "n_candidates": r["candidates"]["n"], "n_feature_distinct": r["candidates"]["meta"]["n_feature_distinct"], "truncated": r["candidates"]["meta"]["truncated"],
            "gen_sec": r["candidates"]["meta"]["elapsed_sec"], "by_edit_kinds": r["candidates"]["by_edit_kinds"],
            "chosen": {m: v["chosen"] for m, v in r["selection"].items()}, "chosen_legacy_order": {m: v["chosen_legacy_order"] for m, v in r["selection"].items()},
            "n_ties": {m: v["n_ties"] for m, v in r["selection"].items()}, "ops": {m: v["ops_text"] for m, v in r["chosen_by_mode"].items()},
            "applied": r["chosen"]["ops_text"], "features_after": r["features_after"], "regional_after": r["regional_after"], "modes_agree": r["modes_agree"],
            "classes": [u["classes"] for u in r["utterances"]], "held": r["selection"]["B"]["held"], "weights_B": r["selection"]["B"]["weights"]}


def order_check(spec, norm, rec_round, store_utts, settings, proposals, seeds=(1, 2, 3)):
    """候補の並びを入れ替えて、従来（候補順）と開発規則の選択が変わるかを見る。配置の指紋で比べる。"""
    sc = EnvScene(spec)
    ev = S3.Evaluator3(sc, norm)
    props = {"P000": None}
    store = RecordStore3(settings["persons"], settings["store"])
    st0 = sc.initial_state()
    f0 = sc.features(st0)
    f0.pop("_masks", None)
    props = {"P000": {"cand_id": "P000", "state": st0.to_json(), "features": f0, "physical_key": CA.physical_key(st0)}}
    prev = {"P000": None}
    for g in proposals:
        gst = SW.State.from_json(g["state"])
        gf = sc.features(gst)
        gf.pop("_masks", None)
        props[g["proposal_id"]] = {"cand_id": g["proposal_id"], "state": gst.to_json(), "features": gf, "physical_key": CA.physical_key(gst)}
        prev[g["proposal_id"]] = g.get("base_proposal_id")
    X = Extractor3(sc, ev.rv.scopes, value_fn=lambda pid, item, s_: ev.value(props[pid], item, s_) if pid in props else None, prev_of=lambda pid: prev.get(pid))
    base_id = rec_round["base"]
    for u in store_utts:
        for e in X.extract(u["text"], u["person"], u["utterance_id"], u["base"]):
            store.apply(dict(e, person=u["person"]))
    base_state = SW.State.from_json(props[base_id]["state"])
    cands, _ = CG.generate(sc, base_state, "O_", 2)
    base_c = next(c for c in cands if c["n_edits"] == 0)
    og = store.op_goals_active(base_id)
    pms = {p: store.person_model(p, "B", base_id) for p in settings["persons"]}
    out = {"n_candidates": len(cands), "runs": []}
    for seed in (None,) + tuple(seeds):
        cs = [dict(c) for c in cands]
        if seed is not None:
            random.Random(seed).shuffle(cs)
            for i, c in enumerate(cs):
                c["order"] = i
        r_leg = S3.score3(ev, cs, pms, og, base_c, {"tie_rule": "candidate_order"})
        r_new = S3.score3(ev, cs, pms, og, base_c, {"tie_rule": S3.SETTINGS["tie_rule"]})
        by = {c["cand_id"]: c for c in cs}
        out["runs"].append({"seed": seed, "legacy_choice_key": by[r_leg["chosen"]]["physical_key"], "legacy_ops": P3.ops_text(by[r_leg["chosen"]]["ops"]),
                            "tie_rule_choice_key": by[r_new["chosen"]]["physical_key"], "tie_rule_ops": P3.ops_text(by[r_new["chosen"]]["ops"]), "n_ties": r_new["n_ties"]})
    out["legacy_choice_changes_with_order"] = len({r["legacy_choice_key"] for r in out["runs"]}) > 1
    out["tie_rule_choice_changes_with_order"] = len({r["tie_rule_choice_key"] for r in out["runs"]}) > 1
    return out


def candgen():
    t0 = time.time()
    pr = check_prereg()
    envs = env_table()
    d = SUP / "candgen"
    out = {"prereg": pr, "envs": {}, "runs": {}}
    norms = {"sakai": EnvScene(envs["sakai_base"][0]).normalization(), "lsite": EnvScene(ENVS.lsite()).normalization()}
    for name, (spec, info) in envs.items():
        sc = EnvScene(spec)
        e = {"summary": env_summary(sc), "slot_audit_strict_vs_center_only": slot_audit(spec), "normalization_if_recomputed_from_this_env": sc.normalization(),
             "fixed_norm_used": norms["sakai" if name.startswith("sakai") else "lsite"]}
        e["norm_would_change_with_slots"] = e["normalization_if_recomputed_from_this_env"] != e["fixed_norm_used"]
        if info:
            e["slots_meta"] = info["meta"]
            e["slots"] = spec["slots"]
            e["rejected_examples"] = info["rejected"][:12]
        out["envs"][name] = e
        B.save_support(d / f"env_{name}.json", {"spec": spec, **e})
    # ---- 境南: 置き場 v2 対 v3、形の候補の追加
    su = sakai_utterances()
    sweep_sk = {"person": "G4", "items": ["lawn_area", "seats"]}
    part = {"source_variant": "large", "name": "large_slotsafe"}
    rec_a, _ = run_case(envs["sakai_base"][0], su, base_settings(["G3", "G4"], norms["sakai"], sweep=sweep_sk))
    p1 = [{"proposal_id": "P001", "state": rec_a["rounds"][0]["state_after"], "ops": rec_a["rounds"][0]["chosen"]["ops"], "base_proposal_id": "P000"}]
    rec_b, _ = run_case(envs["sakai_v3"][0], su, base_settings(["G3", "G4"], norms["sakai"], sweep=sweep_sk), proposals=p1)       # 同じ P001 から（比較1a）
    rec_c, _ = run_case(envs["sakai_v3"][0], su, base_settings(["G3", "G4"], norms["sakai"], sweep=sweep_sk, lawn_partial=part), proposals=p1)   # 比較1b
    rec_d, _ = run_case(envs["sakai_v3"][0], su, base_settings(["G3", "G4"], norms["sakai"], sweep=sweep_sk))                       # v3 の置き場で初めから
    # ---- L字型
    lu = lsite_utterances()
    sweep_ls = {"person": "PA", "items": ["lawn_area", "seats"]}
    rec_lT, _ = run_case(envs["lsite_T"][0], lu, base_settings(["PA", "PB"], norms["lsite"], sweep=sweep_ls))
    rec_lA, _ = run_case(envs["lsite_TBG"][0], lu, base_settings(["PA", "PB"], norms["lsite"], sweep=sweep_ls))
    rec_lP, _ = run_case(envs["lsite_TBG"][0], lu, base_settings(["PA", "PB"], norms["lsite"], sweep=sweep_ls, lawn_partial=part))
    runs = {"SK_v2slots": rec_a, "SK_v3slots_from_same_P001": rec_b, "SK_v3slots_partial_from_same_P001": rec_c, "SK_v3slots_full": rec_d,
            "LS_T": rec_lT, "LS_TBG": rec_lA, "LS_TBG_partial": rec_lP}
    for k, r in runs.items():
        B.save_support(d / f"run_{k}.json", r)
        out["runs"][k] = {"rounds": [round_brief(x) for x in r["rounds"]], "clipped_above_norm_hi": r["clipped_above_norm_hi"], "elapsed_sec": r["elapsed_sec"],
                          "lawn_partial": r["lawn_partial"]}
    # ---- 多様性（同じ席数で違う選択肢）と、希望ごとの代替案
    div = {"sakai_base@P001": diversity(envs["sakai_base"][0], norms["sakai"], p1[0]["state"]),
           "sakai_v3@P001": diversity(envs["sakai_v3"][0], norms["sakai"], p1[0]["state"]),
           "sakai_v3_partial@P001": diversity(envs["sakai_v3"][0], norms["sakai"], p1[0]["state"], part),
           "lsite_T@P000": diversity(envs["lsite_T"][0], norms["lsite"], EnvScene(envs["lsite_T"][0]).initial_state().to_json()),
           "lsite_TBG@P000": diversity(envs["lsite_TBG"][0], norms["lsite"], EnvScene(envs["lsite_TBG"][0]).initial_state().to_json())}
    B.save_support(d / "diversity.json", div)
    out["diversity"] = {k: {kk: vv for kk, vv in v.items() if kk != "rows"} for k, v in div.items()}
    alt = {}
    for k in ("SK_v2slots", "SK_v3slots_from_same_P001", "LS_T", "LS_TBG"):
        r = [x for x in runs[k]["rounds"] if not x.get("adopted_given_proposal")][-1 if k.startswith("SK") else 0]
        alt[k] = {"round": r["round"], "wish_alternatives": [{"focus": t["focus"], "n_improve": t["n_improve_focus"], "n_simultaneous": t["n_simultaneous_all_wishes_maintained"],
                                                               "status_B": t["by_mode"]["B"]["status"]} for t in r["focus_tally"]],
                  "tie_alternatives": r["tie_alternatives"], "chosen": r["chosen"]}
    out["alternatives_per_wish"] = alt
    # ---- 複数台（一つの操作目標として構成する開発条件）
    mu = {"quantity_parsing": {}, "cases": {}}
    Xq = Extractor3(EnvScene(envs["sakai_v3"][0]), G.geo_scopes(EnvScene(envs["sakai_v3"][0])))
    for t in QUANTITY_PHRASES:
        mu["quantity_parsing"][t] = [{"kind": e["kind"], "item": (e.get("target") or {}).get("item"), "quantity": e.get("quantity"), "usable": e.get("usable"),
                                      "needs_clarification": e.get("needs_clarification")} for e in Xq.extract(t, "G3", "q", "P000")]
    for cname, c in MULTI_CASES.items():
        spec = envs[c["env"]][0]
        fam = "sakai" if c["env"].startswith("sakai") else "lsite"
        persons = ["G3", "G4"] if fam == "sakai" else ["PA", "PB"]
        r, _ = run_case(spec, utt(c["utterances"], "round0"), base_settings(persons, norms[fam], constructive={"bench_max_count": c["bench_max_count"]}))
        B.save_support(d / f"run_{cname}.json", r)
        x = r["rounds"][0]
        mu["cases"][cname] = {"utterances": [(u["text"], u["classes"], [e["quantity"] for e in u["events"] if e.get("quantity")]) for u in x["utterances"]],
                              "n_candidates": x["candidates"]["n"], "constructive": x["candidates"]["constructive"],
                              "chosen": x["chosen"], "op_goals_at_choice": x["selection"]["B"]["op_goals_at_choice"],
                              "features_before": x["features_before"], "features_after": x["features_after"], "regional_after": x["regional_after"],
                              "applied_all": x["applied_all"], "semantic_ops": x["chosen"]["semantic_ops"], "objects_changed": x["chosen"]["objects_changed"],
                              "note": "1案最大2編集の通常の候補では、この数量の操作目標は満たせない（未達のまま）。構成的な候補は別の権限（複数編集の開発条件）で適用した"}
    B.save_support(d / "multi_unit.json", mu)
    out["multi_unit"] = mu
    # ---- 同点と順序
    oc = {}
    r1 = rec_b["rounds"][1]
    st_utts = [{"person": u["person"], "utterance_id": u["utterance_id"], "text": u["text"], "base": "P000" if u["round"] == "round0" else "P001"} for u in su]
    oc["sakai_v3_round1"] = order_check(envs["sakai_v3"][0], norms["sakai"], r1, st_utts, base_settings(["G3", "G4"], norms["sakai"]), p1)
    r0 = rec_lA["rounds"][0]
    oc["lsite_TBG_round0"] = order_check(envs["lsite_TBG"][0], norms["lsite"], r0, [{"person": u["person"], "utterance_id": u["utterance_id"], "text": u["text"], "base": "P000"}
                                                                                  for u in lu if u["round"] == "round0"], base_settings(["PA", "PB"], norms["lsite"]), [])
    B.save_support(d / "order_check.json", oc)
    out["order_check"] = oc
    out["elapsed_sec"] = round(time.time() - t0, 1)
    B.save_support(d / "candgen_summary.json", out)
    for k, v in out["envs"].items():
        print(k, v["summary"]["n_slots"], (v.get("slots_meta") or {}).get("by_family"), (v.get("slots_meta") or {}).get("by_stratum"), "audit", v["slot_audit_strict_vs_center_only"]["n_strict_invalid"],
              len(v["slot_audit_strict_vs_center_only"]["missed_by_center_only_check"]), "norm_changes", v["norm_would_change_with_slots"])
    for k, v in out["runs"].items():
        for x in v["rounds"]:
            print(" ", k, json.dumps({kk: x.get(kk) for kk in ("next", "adopted_given_proposal", "n_candidates", "n_feature_distinct", "truncated", "gen_sec", "chosen", "n_ties", "applied", "features_after", "modes_agree")}, ensure_ascii=False))
    print(json.dumps(out["diversity"], ensure_ascii=False)[:3000])
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk in ("n_candidates", "constructive", "chosen", "op_goals_at_choice", "features_after", "semantic_ops", "objects_changed")} for k, v in mu["cases"].items()}, ensure_ascii=False)[:3500])
    print(json.dumps({k: {kk: v[kk] for kk in ("n_candidates", "legacy_choice_changes_with_order", "tie_rule_choice_changes_with_order")} | {"runs": [(r["seed"], r["legacy_ops"], r["tie_rule_ops"], r["n_ties"]) for r in v["runs"]]} for k, v in oc.items()}, ensure_ascii=False))
    print("elapsed", out["elapsed_sec"])
    return out


# ==================================================================================== §5 統制比較
def _live(rec, idx):
    rs = [r for r in rec["rounds"]]
    return rs[idx]


def pair_c1(old, new, idx, label_old, label_new, changed):
    a, b = _live(old, idx), _live(new, idx)
    same_base = (old["rounds"][idx - 1]["physical_key_after"] == new["rounds"][idx - 1]["physical_key_after"]) if idx > 0 else (old["initial"]["physical_key"] == new["initial"]["physical_key"])
    def side(r):
        return {"n_candidates": r["candidates"]["n"], "n_feature_distinct": r["candidates"]["meta"]["n_feature_distinct"], "truncated": r["candidates"]["meta"]["truncated"],
                "chosen_B": r["selection"]["B"]["chosen"], "ops": r["chosen"]["ops_text"], "n_ties_B": r["selection"]["B"]["n_ties"], "applied_all": r["applied_all"],
                "recomputed_matches_candidate": r["recomputed_matches_candidate"], "features_before": r["features_before"], "features_after": r["features_after"],
                "modes_agree": r["modes_agree"], "achievements": r["achievements"],
                "focus": [{"focus": t["focus"], "n_improve": t["n_improve_focus"], "n_simultaneous": t["n_simultaneous_all_wishes_maintained"],
                           "status_B": t["by_mode"]["B"]["status"], "best_simultaneous_rank_B": t["by_mode"]["B"]["best_simultaneous_rank"]} for t in r["focus_tally"]]}
    A, Bn = side(a), side(b)
    wishes_same = [t["focus"] for t in a["focus_tally"]] == [t["focus"] for t in b["focus_tally"]]
    return {"old": label_old, "new": label_new, "changed_only": changed, "same_base_layout": same_base, "same_wishes": wishes_same,
            "same_weights_B": a["selection"]["B"]["weights"] == b["selection"]["B"]["weights"], "same_norm": old["norm"] == new["norm"],
            "old_side": A, "new_side": Bn,
            "per_wish": [{"focus": x["focus"], "old": {k: x[k] for k in ("n_improve", "n_simultaneous", "status_B")}, "new": {k: y[k] for k in ("n_improve", "n_simultaneous", "status_B")}}
                         for x, y in zip(A["focus"], Bn["focus"])] if wishes_same else None}


def situations(r):
    """比較2の状況の分類（1件の巡について）。"""
    sel = r["selection"]
    shared = {m: sel[m]["chosen"] for m in sel}
    persons = sorted(sel["B"]["alone"])
    alone = {p: {m: sel[m]["alone"][p]["chosen"] for m in sel} for p in persons}
    sw = r.get("weight_sweep") or {}
    tl = r["focus_tally"]
    return {"shared_by_mode": shared, "shared_changes_across_ABE": len(set(shared.values())) > 1,
            "alone_by_mode": alone, "alone_changes_across_ABE": {p: len(set(v.values())) > 1 for p, v in alone.items()},
            "sweep_category": sw.get("category"), "sweep_alone_choices": sw.get("alone_choices"), "sweep_shared_choices": sw.get("shared_choices"), "sweep_first_switch_shared": sw.get("first_switch_shared"),
            "wishes_without_improving_candidate": [t["focus"] for t in tl if t["n_improve_focus"] == 0],
            "wishes_exists_not_chosen_B": [t["focus"] for t in tl if t["by_mode"]["B"]["status"] == "simultaneous_exists_not_chosen"],
            "wishes_simultaneous_chosen_B": [t["focus"] for t in tl if t["by_mode"]["B"]["status"] == "simultaneous_chosen"],
            "weights": {m: sel[m]["weights"] for m in sel}, "n_ties": {m: sel[m]["n_ties"] for m in sel},
            "chosen_by_mode": r["chosen_by_mode"], "U_base_by_model": r["U_base_by_model"]}


def lsite_truths(norm):
    t = copy.deepcopy(LSITE_TRUTHS)
    t["PA"]["curves"]["lawn_area"]["target"] = round(0.8 * norm["lawn_area"]["hi"], 2)
    t["PB"]["curves"]["event_area"]["target"] = round(0.7 * norm["event_area"]["hi"], 2)
    return {k: v for k, v in t.items() if not k.startswith("_")}


def evaluate_case(r, truths_by_person):
    """評価側: 各方式が選んだ案と基準案の模擬効用（同じ評価設定で比べる）。"""
    out = {"base": {p: round(EW.true_utility(r["features_before"], t), 4) for p, t in truths_by_person.items()}, "chosen_by_mode": {}}
    for m, c in r["chosen_by_mode"].items():
        out["chosen_by_mode"][m] = {"cand_id": c["cand_id"], "U": {p: round(EW.true_utility(c["features"], t), 4) for p, t in truths_by_person.items()}}
        out["chosen_by_mode"][m]["dU_vs_base"] = {p: round(out["chosen_by_mode"][m]["U"][p] - out["base"][p], 4) for p in truths_by_person}
    return out


def correction_support(sid, region):
    S0 = V2.saved(sid)
    p2 = constructed_p2(S0, region)
    scene = S0["scene"]
    st2 = SW.State.from_json(p2["state"])
    c3, _ = CG.generate(scene, st2, "P3_", 2, None, "P002")
    base3 = next(c for c in c3 if c["n_edits"] == 0)
    methods = ("A", "B", "Bplus", "E")
    out = {"scene": sid, "P001_features": feats(S0["by_id"]["C2_000"]), "P002_constructed": {"cand_id": p2["cand_id"], "ops_text": FU.ops_text(p2), "features": feats(p2)},
           "n_P003_candidates": len(c3), "seqs": {}}
    ctx = {}
    for qname, q in CORRECTION_SEQS.items():
        S, scene, ev, props, X = ctx_for(sid, {"P002": (dict(p2, cand_id="P002"), "P001")})
        store = RecordStore3(["G3", "G4"])
        feed(store, X, ev, props, input_phase())
        log = feed(store, X, ev, props, [{"person": "G4", "uid": f"G4-q-{i}", "text": t, "base": "P002"} for i, t in enumerate(q["texts"])])
        sel = select_block(S, scene, ev, store, c3, base3, "P002", st2, modes=methods)
        w_next = {m: store.person_model("G4", m, "P003")["weights"] for m in methods}
        by3 = {c["cand_id"]: c for c in c3}
        p3 = by3[sel["modes"]["B"]["chosen"]]
        st3 = SW.State.from_json(p3["state"])
        c4, _ = CG.generate(scene, st3, "P4_", 2, None, "P003")
        base4 = next(c for c in c4 if c["n_edits"] == 0)
        nxt = {}
        for m in methods:
            pm = {"G4": store.person_model("G4", m, "P003")}
            r = S3.score3(ev, c4, pm, [], base4, LEGACY)
            nxt[m] = {"alone_top": r["chosen"], "alone_ties": r["ties"][:20], "n_ties": r["n_ties"], "features": feats({c["cand_id"]: c for c in c4}[r["chosen"]])}
        out["seqs"][qname] = {"utterances": log, "explicit_persistent_comparisons": [c for c in store._sig("G4")["comparisons"]],
                              "P003_selection": {m: {k: v[k] for k in ("chosen", "ops_text", "features_after", "op_unmet", "n_ties")} for m, v in sel["modes"].items()},
                              "op_goal_met_all_methods": all(v["op_unmet"] == 0 for v in sel["modes"].values()) if sel["op_goals"] else None,
                              "P003_same_across_methods": len({v["chosen"] for v in sel["modes"].values()}) == 1,
                              "G4_weights_next_turn": w_next, "n_P004_candidates": len(c4), "P004_alone_top": nxt}
        ctx[qname] = {"c4": c4, "w_next": w_next, "nxt": nxt}
    return out, {"S": S0, "ctx": ctx}


def correction_evaluate(sid, sup, c):
    S = c["S"]
    norm = S["tr"]["normalization"]
    rows = S["heldout"]["V1_no_priority"]["per_truth"][0]["rows"]
    out = {"_label": "評価側だけ（模擬の真の選好は実在の班と区別した設定。支援側へ戻さない）", "scene": sid, "n_pairs": len(rows), "seqs": {}}
    for qname, q in CORRECTION_SEQS.items():
        cx = c["ctx"][qname]
        per = {}
        for t in S["truths"]["G4"][q["truth_cond"]]:
            cnt = FU.heldout_counts(S["pool"], rows, norm, cx["w_next"], t)
            tu = {x["cand_id"]: EW.true_utility(x["features"], t) for x in cx["c4"]}
            best, worst = max(tu.values()), min(tu.values())
            nx = {}
            for m, v in cx["nxt"].items():
                if best - worst < EW.RULES["truth_margin"]:
                    oc = "unevaluable"
                elif len({round(tu[x], 6) for x in v["alone_ties"]}) > 1 and v["n_ties"] > 1:
                    oc = "tie"
                else:
                    oc = "correct" if tu[v["alone_top"]] >= best - EW.RULES["truth_margin"] else "wrong"
                nx[m] = {"outcome": oc, "true_U_of_model_top": round(tu[v["alone_top"]], 4), "true_U_best": round(best, 4), "regret": round(best - tu[v["alone_top"]], 4)}
            per[t["truth_id"]] = {"true_weights": t["weights"], "heldout_pairs": cnt,
                                  "determinable_correct_rate": {m: (round(cv["correct"] / (cv["correct"] + cv["wrong"]), 4) if (cv["correct"] + cv["wrong"]) else None) for m, cv in cnt.items()},
                                  "next_candidate_set": nx}
        out["seqs"][qname] = {"truth_cond": q["truth_cond"], "weights_next_turn": cx["w_next"], "per_truth": per}
    return out


def compare():
    t0 = time.time()
    pr = check_prereg()
    d = SUP / "candgen"
    runs = {k: load(d / f"run_{k}.json") for k in ("SK_v2slots", "SK_v3slots_from_same_P001", "SK_v3slots_partial_from_same_P001", "LS_T", "LS_TBG", "LS_TBG_partial")}
    fixed = ["人物内の重み（B）", "尺度（固定の正規化）", "人物間集約 compromise-v1・編集費用 λ=1e-4", "基準案", "公開発話と希望・範囲", "同点規則", "編集上限 2・探索上限"]
    c1 = {"fixed": fixed,
          "1a_object_slots": {
              "sakai_round1": pair_c1(runs["SK_v2slots"], runs["SK_v3slots_from_same_P001"], 1, "置き場 23（v2、木の近くだけ）", "置き場 v3（木の近く＋縁＋格子）", "置き場の集合"),
              "lsite_round0": pair_c1(runs["LS_T"], runs["LS_TBG"], 0, "木の周りの置き場だけ", "木の周り＋縁＋格子", "置き場の集合")},
          "1b_region_shape": {
              "sakai_round1": pair_c1(runs["SK_v3slots_from_same_P001"], runs["SK_v3slots_partial_from_same_P001"], 1, "芝生の形の候補 5", "＋large_slotsafe", "芝生の形の候補"),
              "lsite_round0": pair_c1(runs["LS_TBG"], runs["LS_TBG_partial"], 0, "芝生の形の候補 3", "＋large_slotsafe", "芝生の形の候補")}}
    ex = load(V2RUN / "support" / "expand" / "expand_summary.json")["scenes"]
    pl = load(V2RUN / "support" / "expand" / "partial_lawn_condition.json")["scenes"]
    reused = {"_status": "保存済みの v2 の結果の再利用（結果は既知なので探索的）。同時成立の定義は従来の指標（G4 の重点項目の改善＋G3 の全域3項目の維持）", "1a": {}, "1b": {}}
    for sid in ex:
        for cond in FOCUS:
            m = ex[sid]["conditions"][cond]["modes"]["B"]
            reused["1a"][f"{sid}:{cond}"] = {"old": {"n_simultaneous": m["old"]["tally"]["and_G3_all_maintained"], "status": m["old"]["tally"]["status_after_selection"]["status"], "chosen": m["old"]["shared"]["chosen"]},
                                             "new": {"n_simultaneous": m["expanded"]["tally"]["and_G3_all_maintained"], "status": m["expanded"]["tally"]["status_after_selection"]["status"], "chosen": m["expanded"]["shared"]["chosen"]}}
    for sid in pl:
        for cond in FOCUS:
            m = pl[sid]["conditions"][cond]["B"]
            o = ex[sid]["conditions"][cond]["modes"]["B"]["old"]
            reused["1b"][f"{sid}:{cond}"] = {"old": {"n_simultaneous": o["tally"]["and_G3_all_maintained"], "status": o["tally"]["status_after_selection"]["status"], "chosen": o["shared"]["chosen"]},
                                             "new": {"n_simultaneous": m["tally"]["and_G3_all_maintained"], "status": m["tally"]["status_after_selection"]["status"], "chosen": m["shared"]["chosen"]}}
    c1["existing_scenes_reused"] = reused
    # ---- 比較2
    c2 = {"fixed": ["公開履歴", "希望項目・範囲", "基準案", "候補集合", "人物間集約・編集費用・同点規則", "十分性・操作目標・未確定の保留（全方式で共通）"], "new_cases": {}}
    cases2 = {"sakai_v3_round1": runs["SK_v3slots_from_same_P001"]["rounds"][1], "sakai_v3_partial_round1": runs["SK_v3slots_partial_from_same_P001"]["rounds"][1],
              "lsite_TBG_round1": runs["LS_TBG"]["rounds"][1], "lsite_TBG_partial_round1": runs["LS_TBG_partial"]["rounds"][1]}
    for k, r in cases2.items():
        c2["new_cases"][k] = situations(r) | {"n_candidates": r["candidates"]["n"], "base": r["base"], "utterances_this_round": [(u["utterance_id"], u["text"], u["classes"]) for u in r["utterances"]],
                                              "record_changes": r["record_changes"], "features_before": r["features_before"]}
    ex2 = {}
    for sid in ex:
        for cond in FOCUS:
            row = {"old": {m: ex[sid]["conditions"][cond]["modes"][m]["old"]["shared"]["chosen"] for m in ("A", "B", "E")},
                   "slots_expanded": {m: ex[sid]["conditions"][cond]["modes"][m]["expanded"]["shared"]["chosen"] for m in ("A", "B", "E")}}
            if sid in pl:
                row["lawn_partial"] = {m: pl[sid]["conditions"][cond][m]["shared"]["chosen"] for m in ("A", "B", "E")}
            ex2[f"{sid}:{cond}"] = {k: {"chosen": v, "shared_changes_across_ABE": len(set(v.values())) > 1} for k, v in row.items()}
    c2["existing_scenes_reused"] = {"_status": "保存済みの結果の再利用（探索的）", "cases": ex2,
                                    "n_cases": sum(len(v) for v in ex2.values()), "n_shared_changes": sum(1 for v in ex2.values() for x in v.values() if x["shared_changes_across_ABE"])}
    # ---- 比較3
    c3s, c3e = {}, {}
    for sid, region in (("sk_center_limited", "R_lawn_c"), ("sk_split_path", "R_lawn_w")):
        sup, cx = correction_support(sid, region)
        c3s[sid] = sup
        c3e[sid] = correction_evaluate(sid, sup, cx)
    B.save_support(SUP / "compare" / "comparison1_candidates.json", c1)
    B.save_support(SUP / "compare" / "comparison2_weights.json", c2)
    B.save_support(SUP / "compare" / "comparison3_corrections.json", {"sequences": {k: {"texts": v["texts"]} for k, v in CORRECTION_SEQS.items()}, "scenes": c3s})
    # ---- 評価側
    from plaza_backend.consensus_w2 import sakaiminami_private as SKP
    ev2 = {}
    for k, r in cases2.items():
        if k.startswith("sakai"):
            ev2[k] = {ps: evaluate_case(r, {p: SKP.PRIVATE_SETTINGS[ps][p] for p in ("G3", "G4")}) for ps in ("PS_a", "PS_b")}
        else:
            ev2[k] = {"lsite_sim": evaluate_case(r, lsite_truths(runs["LS_TBG"]["norm"]))}
    jdump(EVD / "compare" / "comparison2_evaluation.json", {"_label": "評価側だけ（支援側へ戻さない）", "cases": ev2})
    jdump(EVD / "compare" / "comparison3_evaluation.json", {"_label": "評価側だけ", "scenes": c3e})
    summary = {"prereg": pr, "c1": {g: {k: {"same_base": v["same_base_layout"], "same_wishes": v["same_wishes"], "n": (v["old_side"]["n_candidates"], v["new_side"]["n_candidates"]),
                                            "chosen": (v["old_side"]["ops"], v["new_side"]["ops"]), "per_wish": v["per_wish"]} for k, v in c1[g].items()} for g in ("1a_object_slots", "1b_region_shape")},
               "c2": {k: {kk: v[kk] for kk in ("shared_by_mode", "shared_changes_across_ABE", "alone_changes_across_ABE", "sweep_category", "sweep_shared_choices", "wishes_without_improving_candidate",
                                               "wishes_exists_not_chosen_B", "n_ties")} | {"ops": {m: c["ops_text"] for m, c in v["chosen_by_mode"].items()}} for k, v in c2["new_cases"].items()},
               "c2_existing": {"n_cases": c2["existing_scenes_reused"]["n_cases"], "n_shared_changes": c2["existing_scenes_reused"]["n_shared_changes"]},
               "c2_eval": ev2,
               "c3": {sid: {q: {"P003": {m: (x["chosen"], x["op_unmet"]) for m, x in v["P003_selection"].items()}, "w_next": v["G4_weights_next_turn"],
                                "eval": {tid: {"pairs": {m: (cv["correct"], cv["wrong"], cv["tie"], cv["unevaluable"]) for m, cv in pt["heldout_pairs"].items()},
                                               "next": {m: (x["outcome"], x["regret"]) for m, x in pt["next_candidate_set"].items()}} for tid, pt in c3e[sid]["seqs"][q]["per_truth"].items()}}
                            for q, v in sup["seqs"].items()} for sid, sup in c3s.items()},
               "elapsed_sec": round(time.time() - t0, 1)}
    jdump(AUD / "compare_summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=1)[:14000])
    return summary


# ==================================================================================== §6 R2 の無送信確認と再見積り
R2_DESIGN = {
    "version": "pw-v3-r2-design-v2", "status": "設計と無送信確認だけ。実行していない・未承認",
    "personas": ["P_G3（3班を参考）", "P_G4（4班を参考）"], "flow": "各人の初発を一巡受け取ってから共有案を生成。各案（初案を含む全案）へ各人が反応。全員が同じ最新の有効案を明示受容したら終了",
    "max_proposals": {"candidate": 10, "checkpoint": 4, "note": "4案時点と10案時点を同じ対話の途中・終了として記述する（別の実行にしない）"},
    "reactions": ["明示受容", "修正要求", "保留", "無回答"], "forced": "訂正・保留・譲歩を強制しない",
    "termination_vs_evaluation": "同じ最新の有効案への全員の明示受容（終了条件）と、評価側による当該時点の私的条件の充足（評価）を別の欄にする",
    "methods": ["A 等重み", "B 明示的な優先発話によるベイズ更新"], "repeats": 3,
    "shared_first_utterances": "反復ごとに各人の初発を一度だけ生成し、両方式で共有する（段階B と同じ）",
    "image": {"persona_input": "自分の班の図（利用条件が確認できた場合）または研究者作成の模式図・説明文", "never": "全班併記の image.png はどの役割にも送らない",
              "image_llm_judge": "本人役への画像提示とは独立。今回は実行しない"},
}
R2_ASSUME = {"price_per_1M_usd": {"input": 2.5, "output": 10.0}, "price_basis": "R1 の計上と同じ保守的な単価（入力はすべて書き込み単価で数える。gpt-6.2-sol・low）。実行前に単価表で再確認する",
             "instruction_tokens": {"P": 1500, "I": 1800}, "tokens_per_char_ja": 1.1, "proposal_description_tokens": 450, "utterance_tokens": 120,
             "output_tokens": {"P_typical": 250, "I_typical": 400, "max": 1000}, "attempts_per_call_max": 2, "image_tokens_assumed": 2000,
             "seconds_per_attempt": 7.4, "seconds_basis": "段階B の主比較 131 試行・964.6 秒（逐次）"}


def r2_counts(K, reps=3, methods=2, interpret_final=True, images=False, own_text_tokens=1200, scene_tokens=2200):
    """呼び出し数とトークンの見積り（最大 K 案まで続いた場合）。"""
    a = R2_ASSUME
    dialogs = reps * methods
    P_first, I_first = reps * 2, reps * 2
    P_react = dialogs * 2 * K
    I_react = dialogs * 2 * (K if interpret_final else K - 1)
    img = a["image_tokens_assumed"] if images else 0
    in_P = P_first * (a["instruction_tokens"]["P"] + own_text_tokens + scene_tokens + img)
    for k in range(1, K + 1):          # k 案目への反応: 履歴は (k−1) 巡ぶんの発話2件と案の説明、今回の案の説明
        hist = (k - 1) * (2 * a["utterance_tokens"] + a["proposal_description_tokens"]) + 2 * a["utterance_tokens"]
        in_P += dialogs * 2 * (a["instruction_tokens"]["P"] + own_text_tokens + scene_tokens + img + hist + a["proposal_description_tokens"])
    in_I = (I_first + I_react) * (a["instruction_tokens"]["I"] + 2 * a["utterance_tokens"] + 300)
    calls = {"P_first": P_first, "I_first": I_first, "P_reaction": P_react, "I_reaction": I_react, "total": P_first + I_first + P_react + I_react}
    nP, nI = P_first + P_react, I_first + I_react
    typ_out = nP * a["output_tokens"]["P_typical"] + nI * a["output_tokens"]["I_typical"]
    pr = a["price_per_1M_usd"]
    typical = (in_P + in_I) * pr["input"] / 1e6 + typ_out * pr["output"] / 1e6
    worst = a["attempts_per_call_max"] * ((in_P + in_I) * pr["input"] / 1e6 + calls["total"] * a["output_tokens"]["max"] * pr["output"] / 1e6)
    return {"K": K, "calls": calls, "max_attempts": calls["total"] * a["attempts_per_call_max"], "input_tokens": {"P": in_P, "I": in_I}, "output_tokens_typical": typ_out,
            "output_tokens_max": calls["total"] * a["attempts_per_call_max"] * a["output_tokens"]["max"],
            "cost_usd": {"typical": round(typical, 2), "worst": round(worst, 2)},
            "minutes_sequential": {"typical": round(calls["total"] * a["seconds_per_attempt"] / 60, 1), "worst": round(calls["total"] * a["attempts_per_call_max"] * a["seconds_per_attempt"] / 60, 1)}}


def r2dry():
    from plaza_backend.consensus_w2 import sakaiminami_private as SKP
    t0 = time.time()
    sk3, _ = ENVS.sakai_v3()
    norm = EnvScene(ENVS.sakai_base()).normalization()
    img_dir = PW.ROOT / "doc" / "ideal_image" / "sakaiminami"
    own = {g: (img_dir / f"group{g[-1]}.json").read_text(encoding="utf-8") for g in ("G3", "G4")}
    def strings(t):
        out = []
        def walk(o):
            if isinstance(o, dict):
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
            elif isinstance(o, str) and len(o) >= 10:
                out.append(o)
        walk(json.loads(t))
        return out
    s3, s4 = set(strings(own["G3"])), set(strings(own["G4"]))
    ses = B.Session(sk3, base_settings(["G3", "G4"], norm))
    for u in sakai_utterances():
        ses.add_utterance(u["person"], u["utterance_id"], u["text"], None, u["round"])
    ses.set_private("persona", {"G3": {"own_description": own["G3"], "structured": SKP.STRUCTURED["group3"], "tolerance_now": "研究者が定める仮定（未固定）"},
                                "G4": {"own_description": own["G4"], "structured": SKP.STRUCTURED["group4"], "tolerance_now": "研究者が定める仮定（未固定）"}})
    ses.set_private("evaluator", {"settings": SKP.PRIVATE_SETTINGS, "structured": SKP.STRUCTURED})
    sup_view = ses.support_view()
    pv3, pv4 = ses.persona_view("G3"), ses.persona_view("G4")
    only3, only4 = sorted(s3 - s4), sorted(s4 - s3)
    audit = {"support_input_valid": B.validate_support_input(sup_view),
             "support_contains_group3_strings": B.scan_markers(sup_view, only3), "support_contains_group4_strings": B.scan_markers(sup_view, only4),
             "persona_G3_contains_group4_only_strings": B.scan_markers(pv3, only4), "persona_G4_contains_group3_only_strings": B.scan_markers(pv4, only3),
             "persona_G3_has_own": bool(B.scan_markers(pv3, only3)), "persona_G4_has_own": bool(B.scan_markers(pv4, only4)),
             "image_png_all_groups_referenced": {"support": B.scan_markers(sup_view, ["image.png"]), "P_G3": B.scan_markers(pv3, ["image.png"]), "P_G4": B.scan_markers(pv4, ["image.png"])},
             "n_distinct_strings": {"group3_only": len(only3), "group4_only": len(only4)}, "sent": 0, "transport": "なし（入力の組み立てと検査だけ。送信関数を呼んでいない）"}
    audit["pass"] = (not audit["support_contains_group3_strings"] and not audit["support_contains_group4_strings"] and not audit["persona_G3_contains_group4_only_strings"]
                     and not audit["persona_G4_contains_group3_only_strings"] and audit["persona_G3_has_own"] and audit["persona_G4_has_own"]
                     and not any(audit["image_png_all_groups_referenced"].values()))
    own_tok = {g: int(len(t) * R2_ASSUME["tokens_per_char_ja"]) for g, t in own.items()}
    scene_tok = int(len(B.canonical(env_summary(EnvScene(sk3)))) * 0.6)
    measured = {"own_description_tokens": dict(own_tok), "public_scene_summary_tokens": scene_tok}
    own_tok = {g: max(v, 1200) for g, v in own_tok.items()}       # 見積りは保守的な下限（本人の説明 1,200・公開環境の説明 2,200 トークン）を使う
    scene_tok = max(scene_tok, 2200)
    est = {}
    for label, images in (("text_or_schematic_description", False), ("with_image_input", True)):
        est[label] = {f"K{K}": r2_counts(K, images=images, own_text_tokens=max(own_tok.values()), scene_tokens=scene_tok) for K in (4, 10)}
        est[label]["K10_without_final_interpretation"] = r2_counts(10, interpret_final=False, images=images, own_text_tokens=max(own_tok.values()), scene_tokens=scene_tok)
    # 終了規則の無送信確認（台本の反応で 4案時点・10案時点の記録の形を確かめる）
    def mock(accept_at):
        log, done = [], None
        for k in range(1, R2_DESIGN["max_proposals"]["candidate"] + 1):
            reacts = {p: ("accept" if accept_at.get(p) is not None and k >= accept_at[p] else "revise" if k % 3 else "hold") for p in ("G3", "G4")}
            allacc = all(v == "accept" for v in reacts.values())
            log.append({"proposal": f"P{k:03d}", "reactions": reacts, "all_accept_same_latest_valid_proposal": allacc})
            if allacc:
                done = k
                break
        return {"ended_at": done, "n_proposals": len(log), "state_at_4": log[min(3, len(log) - 1)], "final": log[-1],
                "final_reaction_recorded": True, "termination": "all_accept" if done else "max_proposals", "log": log}
    mocks = {"never_accept": mock({}), "accept_at_3_and_5": mock({"G3": 3, "G4": 5}), "one_never_accepts": mock({"G3": 2})}
    out = {"design": R2_DESIGN, "assumptions": R2_ASSUME, "token_inputs_measured": measured, "token_inputs_used_for_estimate": {"own_description_tokens": own_tok, "public_scene_summary_tokens": scene_tok,
                                                                                     "note": "実測より大きい保守的な下限を使った"},
           "estimates": est, "no_send_audit": audit, "termination_dry_run": mocks,
           "old_estimate_note": "v2 の設計案の 96 呼び出しは最終案への反応を含まない。今回は初発の共有・全案への反応・最後の反応・履歴の増加・再試行を含めた",
           "image_judge": {"purpose": "幾何計算で測れない視覚的なまとまり・構成（例: ベンチの並びが揃って見えるか、芝生と周辺の構成が班の図の趣旨に近いか）を、補助の記述として足すため",
                           "not_for": "合意・満足の判定、幾何指標の代替", "optional_reading_check": "既存の文献調査にある 4案×6問の読図確認（必要性を判断するための任意の案。今回は実行しない）",
                           "independent_of": "本人役への画像提示（入力）とは別の設計"},
           "start_conditions": ["利用者による有料実行と停止上限の承認", "画像の利用条件の確認（または模式図・説明文だけで行う決定）", "本人役の私的条件（研究者の仮定）の固定",
                                "評価規則・採点分母・終了規則の事前固定", "本人役の実行器と I′（範囲・向き・数量の欄つき）の実装と、送信本文の監査の無料確認", "主比較・最大案数（4 か 10 か）の相談"],
           "elapsed_sec": round(time.time() - t0, 1)}
    jdump(AUD / "r2_dry_run.json", out)
    print(json.dumps({"audit": {k: v for k, v in audit.items() if k not in ("n_distinct_strings",)}, "tokens": out["token_inputs_measured"],
                      "est": {lab: {k: {"calls": v["calls"]["total"], "attempts": v["max_attempts"], "cost": v["cost_usd"], "min": v["minutes_sequential"]} for k, v in e.items()} for lab, e in est.items()},
                      "mock": {k: {kk: v[kk] for kk in ("ended_at", "n_proposals", "termination")} for k, v in mocks.items()}}, ensure_ascii=False, indent=1))
    return out


# ==================================================================================== main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["boundary", "partial", "integrate", "prereg", "candgen", "compare", "r2dry", "all"])
    a = ap.parse_args()
    if a.cmd in ("boundary", "all"):
        boundary()
    if a.cmd in ("partial", "all"):
        partial()
    if a.cmd in ("integrate", "all"):
        integrate()
    if a.cmd in ("prereg", "all"):
        prereg()
    if a.cmd in ("candgen", "all"):
        candgen()
    if a.cmd in ("compare", "all"):
        compare()
    if a.cmd in ("r2dry", "all"):
        r2dry()


if __name__ == "__main__":
    main()
