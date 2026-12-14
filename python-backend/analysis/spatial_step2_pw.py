"""人物別の選好推定・重要度更新と共有配置への反映の無料確認（pw-dev-v0、2026-12-14）。実API・実LLMは使わない。

  python analysis/spatial_step2_pw.py dev       … 開発例（dev_box）。規則・計算の調整に使う
  python analysis/spatial_step2_pw.py prereg    … 確認例の前の固定（発話・正解イベント・候補規則・特徴量・正規化・仮説・尤度・集計・
                                                   指標・同点/保留/失敗の扱い・模擬の真の選好・乱数種・コードのハッシュ）
  python analysis/spatial_step2_pw.py confirm   … 固定と一致することを確かめてから確認例を実行（C1〜C7）
入力の種類を区別する: 限定日本語の規則（Extractor）・手入力の正解イベント（GOLD）・模擬ペルソナ（研究者が台本化した発話と、
評価側だけの模擬の真の選好）。実LLM・人は使っていない。
支援側の記録（support/）と評価側だけの記録（evaluator_only/）を分け、支援側の入力・状態・候補・初期値・履歴に
班の画像・説明JSON・他人の理想・未発話の希望・私的優先順位・評価側の正解を入れない（U10。C7 で監査）。
"""
import copy
import hashlib
import json
import os
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ.setdefault("PLAZA_API_DISABLED", "1")

from plaza_backend.consensus_w import (EVAL_VERSION, EVIDENCE_VERSION, PW_VERSION, SCENE_VERSION, SELECT_VERSION,  # noqa: E402
                                       WEIGHTS_VERSION)
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import evaluate_w as EW  # noqa: E402
from plaza_backend.consensus_w import evidence as EV  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import scenes_pw as SP  # noqa: E402
from plaza_backend.consensus_w import select as SL  # noqa: E402
from plaza_backend.consensus_w import weights as WT  # noqa: E402
from plaza_backend.consensus_w.wishset import WishStore  # noqa: E402

ROOT = HERE.parent.parent
OUT = ROOT / "doc/research/spatial_consensus/step2_v2/pref_weights"
PREREG = OUT / "protocol/prereg_pw_confirm.json"
DEV_RUN = "pw-dev-20261214a"
CONFIRM_RUN = "pw-confirm-20261214a"
CODE_FILES = ["plaza_backend/consensus_w/__init__.py", "plaza_backend/consensus_w/evidence.py", "plaza_backend/consensus_w/wishset.py",
              "plaza_backend/consensus_w/weights.py", "plaza_backend/consensus_w/scene_w.py", "plaza_backend/consensus_w/scenes_pw.py",
              "plaza_backend/consensus_w/candidates.py", "plaza_backend/consensus_w/select.py", "plaza_backend/consensus_w/evaluate_w.py",
              "analysis/spatial_step2_pw.py"]
SUPPORT_MODULES = CODE_FILES[:8]

# ==================================================================================== 公開の発話（模擬ペルソナの台本）
# 研究者が班の説明JSONを読んで書いた模擬の発話（実際の班の参加者の発話ではない）。3班の「芝生はなくてもよい」は反対ではない。
PERSONAS_PUBLIC = {
    "G3": {"label": "3班をもとにした模擬ペルソナ", "based_on": "group3（ベンチを増やして憩いの場・芝生はなくてもにぎわい空間）"},
    "G4": {"label": "4班をもとにした模擬ペルソナ", "based_on": "group4（芝生を主役に・可動ベンチ・周辺のイベント用スペース）"},
}
INPUT_PHASE = [
    ("G3", "G3-in-1", "中央はイベントに使える広い空間にしたいです。芝生でなくてもよいです。"),
    ("G3", "G3-in-2", "ベンチを増やして、座れる場所を増やしたいです。"),
    ("G3", "G3-in-3", "木の近くで休めるベンチが欲しいです。"),
    ("G4", "G4-in-1", "芝生も座れる場所も欲しい"),
]
CONDITIONS = {   # 1巡目の G4 の発話（G3 は発話なし）。A・B とも同じ解釈・同じ有効な希望集合を使う
    "V1_no_priority": {"text": "芝生も座れる場所も欲しい", "label": "①優先度なし（再言及）", "prioritized": None},
    "V2_lawn_first": {"text": "座席を増やすことより芝生を広くすることを重視したい", "label": "②芝生を重視", "prioritized": "lawn_area"},
    "V3_seats_first": {"text": "芝生を広くすることより座席を増やすことを重視したい", "label": "③座席を重視", "prioritized": "seats"},
    "V4_concession": {"text": "座席が少し減っても、芝生は広く残したい", "label": "条件付き譲歩", "prioritized": None},
    "V5_acceptance": {"text": "今回はこの案でよい", "label": "案の受容", "prioritized": None},
}
# 手入力の正解イベント（抽出結果と照合し、抽出の失敗を重み計算・生成の失敗と分ける）
def _g(kind, item=None, items=None, comparison=None, scope=None, region_ids=None):
    return {"kind": kind, "item": item, "items": sorted(items) if items else None, "comparison": comparison, "scope": scope,
            "region_ids": region_ids}


CMP_L = {"preferred": "lawn_area", "over": "seats"}
CMP_S = {"preferred": "seats", "over": "lawn_area"}
GOLD = {
    "G3-in-1": [_g("wish", "event_area", scope="persistent"), _g("not_required", "lawn_area", scope="persistent")],
    "G3-in-2": [_g("wish", "seats", scope="persistent")],
    "G3-in-3": [_g("wish", "rest_seats", scope="persistent")],
    "G4-in-1": [_g("wish", "lawn_area", scope="persistent"), _g("wish", "seats", scope="persistent")],
    "V1_no_priority": [_g("wish", "lawn_area", scope="persistent"), _g("wish", "seats", scope="persistent")],
    "V2_lawn_first": [_g("importance_comparison", items=["lawn_area", "seats"], comparison=CMP_L, scope="persistent")],
    "V3_seats_first": [_g("importance_comparison", items=["lawn_area", "seats"], comparison=CMP_S, scope="persistent")],
    "V4_concession": [_g("conditional_concession", items=["lawn_area", "seats"], comparison=CMP_L, scope="conditional"),
                      _g("wish", "lawn_area", scope="persistent")],
    "V5_acceptance": [_g("acceptance", scope="this_proposal")],
}
# 必須の4発話と、反復・変更・取り下げ・矛盾・対象不明・優先度の根拠なしの確認（C1）
C1_UTTERANCES = [
    ("req1", "中央の芝生をもう少し広げたい", [_g("op_goal", "lawn_area", scope="this_turn", region_ids="@lawn_center")]),
    ("req2", "座席を増やすことより芝生を広くすることを重視したい", [_g("importance_comparison", items=["lawn_area", "seats"], comparison=CMP_L, scope="persistent")]),
    ("req3", "座席が少し減っても、芝生は広く残したい", [_g("conditional_concession", items=["lawn_area", "seats"], comparison=CMP_L, scope="conditional"),
                                              _g("wish", "lawn_area", scope="persistent")]),
    ("req4", "今回はこの案でよい", [_g("acceptance", scope="this_proposal")]),
]
# 増えていく希望の系列（C5、G4 の発話。G3 は入力段階の3発話だけ）
SEQUENCE = [
    ("s01", "芝生を広くしたい", "新しい希望（既知の評価項目）"),
    ("s02", "座れる場所も欲しい", "新しい希望（既知の評価項目）"),
    ("s03", "座席を増やすことより芝生を広くすることを重視したい", "優先度の発話"),
    ("s04", "イベントにも使える広さがほしい", "新しい希望（既知の評価項目）"),
    ("s05", "中央の芝生をもう少し広げたい", "一回の操作（今回の操作目標）"),
    ("s06", "イベントの日は座れる場所を増やしたい", "条件付きの希望"),
    ("s07", "雨の日にも使える場所がほしい", "未対応の新項目"),
    ("s08", "座席を増やすことより芝生を広くすることを重視したい", "反復"),
    ("s09", "やっぱり、芝生を広くすることより座席を増やすことを重視したい", "優先度の明示的な変更"),
    ("s10", "イベントの希望は取り下げます", "取り下げ"),
    ("s11", "あれをもう少し広くしてほしい", "対象不明"),
    ("s12", "今回はこの案でよい", "案の受容"),
]
CONTRADICTION = [("k01", "芝生も座れる場所も欲しい"), ("k02", "芝生より座席を重視したい"), ("k03", "座席より芝生を重視する")]

# ==================================================================================== 評価側だけの模擬設定（支援側へ渡さない）
TRUTH_SEED = 2026121401
HELDOUT_SEED = 2026121402


def evaluator_truths(scene):
    """模擬の真の選好（評価側だけ）。重み・満足曲線（本人の目標）は推定と独立に事前に固定する。研究者の模擬設定であり班の実際の希望ではない。"""
    n = scene.normalization()
    lawn_t, ev_t = round(0.8 * n["lawn_area"]["hi"], 2), round(0.7 * n["event_area"]["hi"], 2)
    g4_curves = {"lawn_area": {"type": "saturating", "target": lawn_t}, "seats": {"type": "saturating", "target": 15}}
    g4 = {}
    for cond, ws in {"V1_no_priority": (0.35, 0.5, 0.65), "V2_lawn_first": (0.6, 0.75, 0.9), "V3_seats_first": (0.1, 0.25, 0.4),
                     "V4_concession": (0.6,), "V5_acceptance": (0.5,)}.items():
        g4[cond] = [{"truth_id": f"{cond}:wl{w:.2f}", "weights": {"lawn_area": w, "seats": round(1 - w, 10)}, "curves": g4_curves} for w in ws]
    g3 = {"truth_id": "G3:base", "weights": {"event_area": 0.35, "seats": 0.4, "rest_seats": 0.25},
          "curves": {"event_area": {"type": "saturating", "target": ev_t}, "seats": {"type": "saturating", "target": 15},
                     "rest_seats": {"type": "saturating", "target": 9}}}
    return {"status": "simulated (researcher-set, evaluator-only)", "G4": g4, "G3": g3,
            "note": "3班の『芝生はなくてもよい』は芝生への反対ではないので、G3 の真の重みに芝生を入れない（負の重みも置かない）"}


# ==================================================================================== 共通
def jdump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=False), encoding="utf-8")


def file_sha(p):
    return hashlib.sha256((HERE.parent / p).read_bytes()).hexdigest()


def support_person_models(store, mode):
    """mode A: 有効な希望の項目に等重み。B: 事後分布の期待重み。範囲は芝生の希望の領域（あれば）。"""
    pm = {}
    for q, ps in store.p.items():
        items = ps.active_items()
        w = WT.equal_weights(items) if mode == "A" else store.expected_weights(q)
        scopes = {it: ps.wishes[it].get("region_ids") for it in items}
        pm[q] = {"weights": w, "scopes": scopes}
    return pm


def run_utterance(store, X, person, uid, text, base):
    evs = X.extract(text, person, uid, base)
    res = []
    for e in evs:
        e = dict(e, person=person, utterance_id=uid, base_proposal_id=base)
        r = store.apply(e)
        res.append({"evidence": store.p[person].evidence[-1], "class": r["class"], "weight_log": r["log"]})
    return evs, res


def op_goals_active(store, base_id):
    out = []
    for q, ps in store.p.items():
        for e in ps.other:
            if e["kind"] == "op_goal" and e.get("base_proposal_id") == base_id and (e["target"].get("region_resolution") in ("resolved", "unspecified")):
                out.append(e)
    return out


def top_rows(sc, n=8):
    return [{k: r[k] for k in ("rank", "cand_id", "total", "F", "n_edits", "op_unmet")} | {"U": {p: v["U"] for p, v in r["per_person"].items()}}
            for r in sc["rows"][:n]]


def cand_by_id(cands, cid):
    return next(c for c in cands if c["cand_id"] == cid)


def ops_text(ops):
    t = []
    for o in ops:
        if o["op"] == "set_region_variant":
            t.append(f"{o['id']}→{o['variant']}")
        elif o["op"] == "add_object":
            t.append(f"+{o['id']}@{o['slot']}")
        elif o["op"] == "remove_object":
            t.append(f"-{o['id']}")
        elif o["op"] == "move_object":
            t.append(f"{o['id']}→{o['slot']}")
    return "、".join(t) or "編集なし"


# ==================================================================================== 1シーンの A/B（C2）
def ab_scene(scene_fn, run_dir, store_settings=None, select_settings=None, norm=None, save=True, cand_cache=None):
    scene = SW.Scene(scene_fn())
    sid = scene.id
    sup = run_dir / "support" / sid
    S0 = scene.initial_state()
    s0_hash = S0.key()
    X = EV.Extractor(list(S0.regions.values()))
    store = WishStore(["G3", "G4"], store_settings)
    log_in = []
    for person, uid, text in INPUT_PHASE:
        evs, res = run_utterance(store, X, person, uid, text, "P000")
        log_in.append({"utterance_id": uid, "person": person, "text": text, "base_proposal_id": "P000", "extracted": evs,
                       "store_result": [{"class": r["class"], "weight_cause": r["weight_log"]["cause"]} for r in res],
                       "gold_check": EV.compare_to_gold(evs, GOLD[uid])})
    ev = SL.Evaluator(scene, norm)
    # P001（システムの初案）: 公開初期配置から候補を一度作り、A・B で選ぶ（優先度の根拠がまだないので一致するはず）
    if cand_cache is not None and (sid, "C1") in cand_cache:
        c1, m1 = cand_cache[(sid, "C1")]
    else:
        c1, m1 = CA.generate(scene, S0, "P000", "C1_")
        if cand_cache is not None:
            cand_cache[(sid, "C1")] = (c1, m1)
    scA1 = SL.score(ev, c1, support_person_models(store, "A"), select_settings)
    scB1 = SL.score(ev, c1, support_person_models(store, "B"), select_settings)
    p001 = cand_by_id(c1, scA1["chosen"])
    P1_state, ap_log = SW.apply_edits(scene, S0, p001["ops"])
    f1 = scene.features(P1_state)
    f1.pop("_masks")
    p001_check = {k: f1[k] == p001["features"][k] for k in SW.FEATURES}
    # P002 の共通候補（P001 から一度だけ生成して固定。A・B と全条件で同じ集合）
    if cand_cache is not None and (sid, "C2", p001["cand_id"]) in cand_cache:
        c2, m2 = cand_cache[(sid, "C2", p001["cand_id"])]
    else:
        c2, m2 = CA.generate(scene, P1_state, "P001", "C2_")
        if cand_cache is not None:
            cand_cache[(sid, "C2", p001["cand_id"])] = (c2, m2)
    m2_hash_before = CA.candidate_set_hash(c2)
    results = {}
    for cond, cd in CONDITIONS.items():
        st = copy.deepcopy(store)
        evs, res = run_utterance(st, X, "G4", f"G4-r1-{cond}", cd["text"], "P001")
        gold = EV.compare_to_gold(evs, GOLD[cond])
        pmA, pmB = support_person_models(st, "A"), support_person_models(st, "B")
        og = op_goals_active(st, "P001")
        scA = SL.score(ev, c2, pmA, select_settings, og, p001)
        scB = SL.score(ev, c2, pmB, select_settings, og, p001)
        rank_of = {"A": {r["cand_id"]: r["rank"] for r in scA["rows"]}, "B": {r["cand_id"]: r["rank"] for r in scB["rows"]}}
        out = {"condition": cond, "label": cd["label"], "text": cd["text"], "extracted": evs,
               "store_result": [{"class": r["class"], "weight_cause": r["weight_log"]["cause"]} for r in res], "gold_check": gold,
               "weights": {"A": {p: pmA[p]["weights"] for p in pmA}, "B": {p: pmB[p]["weights"] for p in pmB}},
               "posterior_G4": st.posterior_detail("G4"), "weight_log": st.weight_log,
               "chosen": {"A": scA["chosen"], "B": scB["chosen"]}, "tied": {"A": scA["tied_at_best_total"], "B": scB["tied_at_best_total"]},
               "rank_cross": {"A_choice_rank_in_B": rank_of["B"][scA["chosen"]], "B_choice_rank_in_A": rank_of["A"][scB["chosen"]]},
               "top": {"A": top_rows(scA), "B": top_rows(scB)}, "op_goals": [g["ev_id"] for g in og]}
        # 選んだ編集を実際の Scene に適用して再計算
        applied = {}
        for m in ("A", "B"):
            c = cand_by_id(c2, out["chosen"][m])
            P2_state, log = SW.apply_edits(scene, P1_state, c["ops"])
            f2 = scene.features(P2_state)
            f2.pop("_masks")
            rowm = next(r for r in (scA if m == "A" else scB)["rows"] if r["cand_id"] == c["cand_id"])
            applied[m] = {"cand_id": c["cand_id"], "ops": c["ops"], "ops_text": ops_text(c["ops"]), "apply_log": log,
                          "features_recomputed": {k: f2[k] for k in SW.FEATURES + ("bench_count", "lawn_total_m2")},
                          "benches_unavailable": f2["benches_unavailable"],
                          "matches_stored_features": all(f2[k] == c["features"][k] for k in SW.FEATURES),
                          "per_person_estimated": rowm["per_person"], "F": rowm["F"]}
        out["applied"] = applied
        # 条件付き譲歩の適用範囲: 次案が直前の案より座席を減らしたなら、「少し」の範囲内かは未確定（本人に確認）。重みは変えていない
        if any(e["kind"] == "conditional_concession" for e in evs):
            out["concession_scope"] = {m: {"seats_delta": applied[m]["features_recomputed"]["seats"] - f1["seats"],
                                           "lawn_delta": round(applied[m]["features_recomputed"]["lawn_area"] - f1["lawn_area"], 4),
                                           "status": ("needs_confirmation_magnitude_unresolved"
                                                      if applied[m]["features_recomputed"]["seats"] < f1["seats"] else "seats_not_reduced")}
                                       for m in ("A", "B")}
        # 順序だけで B の選択と A の選択の比較が決まるか（G4）
        Hb = WT.hypotheses(st.p["G4"].active_items(), st.settings)
        rel = [{"preferred": c["preferred"], "over": c["over"]} for c in st.p["G4"].active_comparisons()]
        Hord = WT.ordinal_feasible(Hb, rel)
        cA, cB = cand_by_id(c2, out["chosen"]["A"]), cand_by_id(c2, out["chosen"]["B"])
        sA = {k: ev.s(cA, k) for k in st.p["G4"].active_items()}
        sB = {k: ev.s(cB, k) for k in st.p["G4"].active_items()}
        out["ordinal_G4_B_vs_A"] = {"relations": rel, "n_feasible": len(Hord), "dominance": WT.dominance(sB, sA),
                                    "decision": WT.ordinal_decide(Hord, sB, sA)}
        results[cond] = out
    same_set = CA.candidate_set_hash(c2) == m2_hash_before
    s0_unchanged = scene.initial_state().key() == s0_hash
    summary = {"scene_id": sid, "scene_hash": scene.spec_hash(), "normalization": ev.norm, "P001": {
        "cand_id": p001["cand_id"], "ops": p001["ops"], "ops_text": ops_text(p001["ops"]), "chosen_A": scA1["chosen"], "chosen_B": scB1["chosen"],
        "A_equals_B": scA1["chosen"] == scB1["chosen"] and [r["total"] for r in scA1["rows"]] == [r["total"] for r in scB1["rows"]],
        "features": {k: f1[k] for k in SW.FEATURES + ("bench_count", "lawn_total_m2")}, "recomputed_matches": p001_check,
        "top": top_rows(scA1)},
        "candidates_P001": {k: v for k, v in m1.items()}, "candidates_P002": {k: v for k, v in m2.items()},
        "candidate_set_unchanged_across_conditions": same_set, "initial_state_unchanged": s0_unchanged,
        "input_phase": log_in, "store_after_input": store.snapshot(), "conditions": results}
    if save:
        jdump(sup / "scene_public.json", scene.public_view())
        jdump(sup / "candidates_P001.json", {"meta": m1, "candidates": [CA.strip(c) for c in c1]})
        jdump(sup / "candidates_P002.json", {"meta": m2, "candidates": [CA.strip(c) for c in c2]})
        jdump(sup / "scores_P001_A.json", scA1)
        jdump(sup / "ab_trace.json", summary)
    return scene, summary, c1, c2, P1_state, store, ev


# ==================================================================================== 評価側（C4 の保持ペア・C2 の独立評価）
def heldout_pool(scene, S0, exclude_keys, n_states=60, seed=HELDOUT_SEED):
    rnd = random.Random(seed)
    pool, seen = [], set(exclude_keys)
    tries = 0
    while len(pool) < n_states and tries < 4000:
        tries += 1
        st = S0
        ops_all = []
        for _ in range(rnd.choice((3, 4))):
            ops = CA.single_ops(scene, st)
            op = dict(rnd.choice(ops))
            if op["op"] == "add_object":
                op["id"] = CA._next_ids(st, 1)[0]
            st2, log = SW.apply_edits(scene, st, [op])
            if log[0]["result"] == "applied":
                st = st2
                ops_all.append(op)
        k = CA.physical_key(st)
        if k in seen or scene.geometry_violations(st):
            continue
        seen.add(k)
        f = scene.features(st)
        f.pop("_masks")
        pool.append({"hid": f"H{len(pool):03d}", "ops_from_initial": ops_all, "state": st.to_json(), "features": f, "key": k})
    return pool


def heldout_eval(scene, ev, store_by_cond, truths, pool, n_pairs=150, seed=HELDOUT_SEED + 1):
    rnd = random.Random(seed)
    pairs = []
    idx = list(range(len(pool)))
    seen = set()
    n_pairs = min(n_pairs, len(pool) * (len(pool) - 1) // 2)
    while len(pairs) < n_pairs:
        a, b = rnd.sample(idx, 2)
        if (a, b) in seen or (b, a) in seen:
            continue
        seen.add((a, b))
        pairs.append((a, b))
    items = ["lawn_area", "seats"]
    norm = ev.norm
    sv = [{k: SL.s_value(h["features"][k], norm[k]["lo"], norm[k]["hi"]) for k in items} for h in pool]
    res = {}
    for cond, st in store_by_cond.items():
        wA = WT.equal_weights(st.p["G4"].active_items())
        wB = st.expected_weights("G4")
        rank_settings = dict(st.settings, hypothesis_space="rank")
        comps = [{"ev_id": c["ev_id"], "preferred": c["preferred"], "over": c["over"]} for c in st.p["G4"].active_comparisons()]
        wR = WT.posterior(st.p["G4"].active_items(), comps, rank_settings)["expected"]
        Hb = WT.hypotheses(st.p["G4"].active_items(), st.settings)
        Hord = WT.ordinal_feasible(Hb, [{"preferred": c["preferred"], "over": c["over"]} for c in st.p["G4"].active_comparisons()])
        per_truth = []
        for tr in truths["G4"][cond]:
            counts = {m: {o: 0 for o in EW.RULES["outcomes"]} for m in ("A_equal", "B_posterior", "B_rank_konishi", "ordinal_only")}
            by_type = {}
            rows = []
            for a, b in pairs:
                fa, fb = pool[a]["features"], pool[b]["features"]
                dt = EW.true_utility(fa, tr) - EW.true_utility(fb, tr)
                sa, sb = sv[a], sv[b]
                dA = sum(wA[k] * (sa[k] - sb[k]) for k in items)
                dB = sum(wB[k] * (sa[k] - sb[k]) for k in items)
                dR = sum(wR[k] * (sa[k] - sb[k]) for k in items)
                od = WT.ordinal_decide(Hord, sa, sb)
                dom = WT.dominance(sa, sb)
                o = {"A_equal": EW.classify(dA, dt), "B_posterior": EW.classify(dB, dt), "B_rank_konishi": EW.classify(dR, dt),
                     "ordinal_only": EW.classify({"x": 1.0, "y": -1.0, "tie": 0.0}.get(od["decision"], 0.0), dt, hold=od["decision"] == "hold")}
                for m, v in o.items():
                    counts[m][v] += 1
                ptype = "dominance" if dom in ("x", "y", "equal") else ("tradeoff_order_decides" if od["decision"] in ("x", "y") else "tradeoff_needs_numbers")
                bt = by_type.setdefault(ptype, {m: {oo: 0 for oo in EW.RULES["outcomes"]} for m in o})
                for m, v in o.items():
                    bt[m][v] += 1
                rows.append({"pair": [pool[a]["hid"], pool[b]["hid"]], "type": ptype, "dU_true": round(dt, 6), "dU_A": round(dA, 6),
                             "dU_B": round(dB, 6), "dU_rank": round(dR, 6), "ordinal": od["decision"], "outcomes": o})
            per_truth.append({"truth_id": tr["truth_id"], "true_weights": tr["weights"], "counts": counts, "by_type": by_type, "rows": rows})
        res[cond] = {"wA": wA, "wB": wB, "w_rank": wR, "n_ordinal_feasible": len(Hord), "per_truth": per_truth,
                     "B_predictions_identical_to_A": all((r["dU_A"] > 0) == (r["dU_B"] > 0) and (abs(r["dU_A"]) <= 1e-9) == (abs(r["dU_B"]) <= 1e-9)
                                                         for t in per_truth for r in t["rows"])}
    return res, pairs


def independent_effect(c2, P1feat, res_cond, truths, cond):
    """②: 推定効用とは別に、実際の幾何（特徴量）と模擬の真の効用で A・B の選択を見る。"""
    out = {}
    pr = CONDITIONS[cond]["prioritized"]
    for m in ("A", "B"):
        f = res_cond["applied"][m]["features_recomputed"]
        g3_items = ["event_area", "seats", "rest_seats"]
        eff = EW.layout_effect(P1feat, f, pr, g3_items) if pr else {"prioritized_item": None,
                                                                   "others_maintained": {k: f[k] >= P1feat[k] for k in g3_items}}
        tru = {tr["truth_id"]: round(EW.true_utility(f, tr), 6) for tr in truths["G4"][cond]}
        out[m] = {"layout_effect": eff, "true_utility_G4": tru, "true_utility_G3": round(EW.true_utility(f, truths["G3"]), 6),
                  "geometry": {k: f[k] for k in ("lawn_area", "seats", "event_area", "rest_seats", "bench_count")}}
    return out


# ==================================================================================== C1 抽出の確認
def c1_extraction(run_dir):
    scene = SW.Scene(SP.sk_center_limited())
    S0 = scene.initial_state()
    X = EV.Extractor(list(S0.regions.values()))
    lawn_center = SW.region_by_label(S0, "中央", "lawn")
    rows = []
    store = WishStore(["G4"])
    run_utterance(store, X, "G4", "pre-1", "芝生も座れる場所も欲しい", "P000")
    for uid, text, gold in C1_UTTERANCES:
        g = [dict(x, region_ids=lawn_center if x["region_ids"] == "@lawn_center" else x["region_ids"]) for x in gold]
        before = store.posterior_detail("G4")
        st_before = store.snapshot()["G4"]
        evs, res = run_utterance(store, X, "G4", uid, text, "P001")
        after = store.posterior_detail("G4")
        rows.append({"utterance_id": uid, "text": text, "base_proposal_id": "P001", "extracted": evs,
                     "gold": g, "gold_check": EV.compare_to_gold(evs, g),
                     "store_class": [r["class"] for r in res], "weight_causes": [r["weight_log"]["cause"] for r in res],
                     "expected_before": before["expected"], "expected_after": after["expected"],
                     "wishes_before": {k: v["status"] for k, v in st_before["wishes"].items()},
                     "wishes_after": {k: v["status"] for k, v in store.snapshot()["G4"]["wishes"].items()}})
    # 矛盾（変更の印なし）
    st2 = WishStore(["G4"])
    krows = []
    for uid, text in CONTRADICTION:
        evs, res = run_utterance(st2, X, "G4", uid, text, "P001")
        krows.append({"utterance_id": uid, "text": text, "classes": [r["class"] for r in res], "expected": st2.expected_weights("G4")})
    # 反復の扱いの感度（count_each）
    st3 = WishStore(["G4"], {"repeat_policy": "count_each"})
    for uid, text in [("r1", "芝生も座れる場所も欲しい"), ("r2", CONDITIONS["V2_lawn_first"]["text"]), ("r3", CONDITIONS["V2_lawn_first"]["text"])]:
        run_utterance(st3, X, "G4", uid, text, "P001")
    out = {"rows": rows, "contradiction": {"rows": krows, "comparisons": st2.p["G4"].comparisons, "other": st2.p["G4"].other},
           "repeat_sensitivity_count_each": {"expected": st3.expected_weights("G4")}, "store_final": store.snapshot(),
           "weight_log": store.weight_log}
    jdump(run_dir / "checks" / "c1_extraction.json", out)
    return out


# ==================================================================================== C5 増えていく希望
def c5_sequence(run_dir, scene_fn=SP.sk_center_limited):
    scene = SW.Scene(scene_fn())
    S0 = scene.initial_state()
    X = EV.Extractor(list(S0.regions.values()))
    store = WishStore(["G3", "G4"])
    for person, uid, text in INPUT_PHASE[:3]:
        run_utterance(store, X, person, uid, text, "P000")
    ev = SL.Evaluator(scene)
    c1, m1 = CA.generate(scene, S0, "P000", "C1_")
    base = cand_by_id(c1, SL.score(ev, c1, support_person_models(store, "A"))["chosen"])
    P1_state, _ = SW.apply_edits(scene, S0, base["ops"])
    c2, m2 = CA.generate(scene, P1_state, "P001", "C2_")
    rows = []
    for uid, text, label in SEQUENCE:
        nlog = len(store.weight_log)
        before = store.snapshot()["G4"]
        evs, res = run_utterance(store, X, "G4", uid, text, "P001")
        after = store.snapshot()["G4"]
        og = op_goals_active(store, "P001")
        og = [g for g in og if g["utterance_id"] == uid] or [g for g in og]
        sc = SL.score(ev, c2, support_person_models(store, "B"), None, [g for g in og if g["person"] == "G4"], base)
        ch = cand_by_id(c2, sc["chosen"])
        rows.append({"utterance_id": uid, "text": text, "intended": label, "extracted_kinds": [e["kind"] for e in evs],
                     "store_class": [r["class"] for r in res], "weight_log": store.weight_log[nlog:],
                     "active_items_before": before["active_items"], "active_items_after": after["active_items"],
                     "expected_before": before["expected_weights"], "expected_after": after["expected_weights"],
                     "wish_status_after": {k: v["status"] for k, v in after["wishes"].items()},
                     "comparisons_after": [{k: c[k] for k in ("ev_id", "preferred", "over", "status")} for c in after["comparisons"]],
                     "chosen_next": sc["chosen"], "chosen_ops": ops_text(ch["ops"]),
                     "chosen_features": {k: ch["features"][k] for k in SW.FEATURES}})
    rec = {"scene_id": scene.id, "P001": base["cand_id"], "candidates_P002_hash": m2["set_hash"], "rows": rows,
           "store_final": store.snapshot(), "integrity": store.integrity(P1_state),
           "unsupported": [e for e in store.p["G4"].other if e["kind"] == "unsupported"]}
    jdump(run_dir / "checks" / "c5_sequence.json", rec)
    return rec


# ==================================================================================== C6 物体・領域・初期配置
def c6_objects_regions(run_dir):
    out = {}
    # 初期状態の保存・読み込み・初期化（2つの初期状態）
    for fn in (SP.sk_center_limited, SP.sk_split_path):
        sc = SW.Scene(fn())
        p = run_dir / "support" / "scenes" / f"{sc.id}.json"
        jdump(p, sc.public_view())
        sc2 = SW.Scene(json.loads(p.read_text(encoding="utf-8")))
        st = sc2.initial_state()
        st_mod, _ = SW.apply_edits(sc2, st, [{"op": "remove_object", "id": "bench#1"}])
        out[f"save_load_reset:{sc.id}"] = {"hash_equal_after_reload": sc2.spec_hash() == sc.spec_hash(),
                                            "initial_unchanged_after_edit": sc2.initial_state().key() == st.key(),
                                            "edit_changed_state": st_mod.key() != st.key(),
                                            "trees": [o["id"] for o in st.objects.values() if o["type"] == "tree"],
                                            "benches": {o["id"]: o["slot"] for o in st.objects.values() if o["type"] == "bench"},
                                            "lawn_regions": {r["id"]: r.get("variant") for r in st.regions.values() if r["use"] == "lawn"}}
    sc = SW.Scene(SP.sk_center_limited())
    S0 = sc.initial_state()
    # 対話中の木の移動（既定の権限では不可）と、初期の木の位置の変更（場面定義の変更）
    _, log = SW.apply_edits(sc, S0, [{"op": "move_object", "id": "T1", "x": 3.0, "z": 6.0}])
    spec2 = SP.sk_center_limited()
    spec2["scene_id"] = "sk_center_limited__tree_variant"
    spec2["initial"]["objects"] = [dict(o, z=8.0) if o["id"] == "T1" else o for o in spec2["initial"]["objects"]]
    scv = SW.Scene(spec2)
    f0, fv = sc.features(S0), scv.features(scv.initial_state())
    out["tree_move_vs_initial_variant"] = {"move_during_dialogue": log, "initial_variant_scene_hash": scv.spec_hash(),
                                           "rest_seats_original": f0["rest_seats"], "rest_seats_tree_variant": fv["rest_seats"],
                                           "note": "初期の木の位置の変更は場面定義の変更（別の場面ID・別のハッシュ）。対話中の移動は編集で、既定の権限では不可"}
    perm_dev = copy.deepcopy(sc.spec["edit_permission"])
    perm_dev["types"]["tree"]["move"] = True
    st_t, log_t = SW.apply_edits(sc, S0, [{"op": "move_object", "id": "T1", "x": 0.75, "z": 8.0}], perm_dev)
    ft = sc.features(st_t)
    out["tree_move_dev_permission"] = {"log": log_t, "rest_seats_before": f0["rest_seats"], "rest_seats_after": ft["rest_seats"],
                                       "note": "開発用に木の移動を許した場合の再計算（既定では不可）"}
    # 新しい種類の登録（テーブル）
    _, log_k = SW.apply_edits(sc, S0, [{"op": "add_object", "type": "table", "id": "table#1", "x": 12, "z": 2}])
    out["new_kind_table"] = {"log": log_k, "needed_for_table": {"kind": "table", "size_m": "例 1.8×0.9（未定）", "use": "ベンチと組にして集まる場所（3班の南側）",
                                                                "needs": "カタログ登録・定員・ベンチとの組の判定・座席への換算"},
                             "needed_for_stage": {"kind": "stage", "size_m": "例 6×4（未定）", "use": "北側で中央と一体利用（3班）",
                                                  "needs": "カタログ登録・向き・中央のイベント面積との隣接の判定"}}
    # 領域の作成・形の変更・削除と参照切れ
    perm_r = copy.deepcopy(sc.spec["edit_permission"])
    perm_r["regions"].update(create=True, delete=True)
    st_r, log_r = SW.apply_edits(sc, S0, [{"op": "create_region", "id": "R_lawn_n", "use": "lawn", "labels": ["北"],
                                          "shape": {"type": "rect", "x0": 6, "z0": 13.5, "x1": 18, "z1": 15.5}},
                                         {"op": "set_region_variant", "id": "R_lawn_c", "variant": "small"}], perm_r)
    fr = sc.features(st_r)
    X = EV.Extractor(list(st_r.regions.values()))
    store = WishStore(["G4"])
    run_utterance(store, X, "G4", "o1", "北側の芝生を広くしたい", "P000")
    st_r2, log_r2 = SW.apply_edits(sc, st_r, [{"op": "delete_region", "id": "R_lawn_n"}], perm_r)
    integ = store.integrity(st_r2)
    out["region_create_edit_delete"] = {"log": log_r + log_r2, "lawn_after_create_and_small": fr["lawn_area"], "lawn_total": fr["lawn_total_m2"],
                                        "wish": store.snapshot()["G4"]["wishes"], "integrity_after_delete": integ,
                                        "note": "領域の削除は本人の取り下げではない。希望は active のまま target_missing を記録する"}
    # 物体の削除と根拠の参照
    store2 = WishStore(["G4"])
    e = {"kind": "observed_relation", "person": "G4", "utterance_id": "o2", "span": "bench#3 の前が狭い", "target": {"item": "seats", "object_ids": ["bench#3"]},
         "base_proposal_id": "P000", "rule": "manual"}
    store2.apply(e)
    st_d, log_d = SW.apply_edits(sc, S0, [{"op": "remove_object", "id": "bench#3"}])
    out["object_delete_reference"] = {"log": log_d, "integrity": store2.integrity(st_d)}
    # 台数と座席数（正面の余地が木で塞がると、台数は同じで座席が減る）
    st_b, _ = SW.apply_edits(sc, S0, [{"op": "move_object", "id": "bench#1", "x": 2.0, "z": 4.0, "yaw_deg": 270.0}])
    fb = sc.features(st_b)
    out["bench_count_vs_seats"] = {"before": {"bench_count": f0["bench_count"], "seats": f0["seats"]},
                                   "after_front_blocked": {"bench_count": fb["bench_count"], "seats": fb["seats"],
                                                           "unavailable": fb["benches_unavailable"]},
                                   "note": "台数は同じ・座席は減る。定員3と利用可能の判定は研究者の模擬設定"}
    # 芝生とイベント利用の重なり（芝生を広げてもイベント面積は減らない例）
    st_l, _ = SW.apply_edits(sc, S0, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "small"}])
    st_L, _ = SW.apply_edits(sc, S0, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "large"}])
    fl, fL = sc.features(st_l), sc.features(st_L)
    out["lawn_event_overlap"] = {"small": {"lawn": fl["lawn_area"], "event": fl["event_area"], "seats": fl["seats"]},
                                 "mid(initial)": {"lawn": f0["lawn_area"], "event": f0["event_area"], "seats": f0["seats"]},
                                 "large": {"lawn": fL["lawn_area"], "event": fL["event_area"], "seats": fL["seats"],
                                           "unavailable": fL["benches_unavailable"]}}
    for k in list(out):
        out[k] = json.loads(json.dumps(out[k], default=lambda o: None))
    jdump(run_dir / "checks" / "c6_objects_regions.json", out)
    return out


# ==================================================================================== C3 感度・重みの掃引
def c3_sensitivity(run_dir, cand_cache, scene_fns=None):
    scene_fns = scene_fns or (SP.sk_center_coexist, SP.sk_center_limited, SP.sk_split_path)
    out = {}
    variants = {
        "default": ({}, {}, None),
        "grid_step_0.05": ({"grid_step": 0.05}, {}, None),
        "grid_step_0.2": ({"grid_step": 0.2}, {}, None),
        "rank_konishi_eq9": ({"hypothesis_space": "rank"}, {}, None),
        "luce_beta_0.5": ({"luce_beta": 0.5}, {}, None),
        "luce_beta_2": ({"luce_beta": 2.0}, {}, None),
        "tau_0.02": ({}, {"aggregation": dict(SL.SETTINGS["aggregation"], softmax_tau=0.02)}, None),
        "tau_0.10": ({}, {"aggregation": dict(SL.SETTINGS["aggregation"], softmax_tau=0.10)}, None),
        "lambda_edit_0": ({}, {"lambda_edit": 0.0}, None),
        "lambda_edit_1e-3": ({}, {"lambda_edit": 1e-3}, None),
        "norm_lawn_lo_min_variant": ({}, {}, "lawn_lo_min"),
    }
    for fn in scene_fns:
        sid = fn()["scene_id"]
        res = {}
        for name, (ws, ss, nv) in variants.items():
            norm = None
            if nv == "lawn_lo_min":
                scn = SW.Scene(fn())
                norm = scn.normalization()
                lo = 0.0
                for r in scn.spec["initial"]["regions"]:
                    if r["use"] == "lawn":
                        lo += min(SW.shape_area(v) for v in r["variants"].values())
                norm["lawn_area"]["lo"] = lo
            _, summ, _, _, _, _, _ = ab_scene(fn, run_dir, ws, ss, norm, save=False, cand_cache=cand_cache)
            res[name] = {c: {"A": summ["conditions"][c]["chosen"]["A"], "B": summ["conditions"][c]["chosen"]["B"],
                             "wB_G4": summ["conditions"][c]["weights"]["B"]["G4"]} for c in ("V1_no_priority", "V2_lawn_first", "V3_seats_first")}
            res[name]["P001"] = summ["P001"]["cand_id"]
        base = res["default"]
        flips = {n: {c: (r[c]["B"] != base[c]["B"]) or (r[c]["A"] != base[c]["A"]) for c in ("V1_no_priority", "V2_lawn_first", "V3_seats_first")}
                 | {"P001": r["P001"] != base["P001"]} for n, r in res.items()}
        out[sid] = {"variants": res, "changed_vs_default": flips}
    # 重みの掃引（G3 は等重み。G4 の芝生の重みを 0.05〜0.95）
    sweep = {}
    for fn in scene_fns:
        scene, summ, c1, c2, P1, store, ev = ab_scene(fn, run_dir, save=False, cand_cache=cand_cache)
        pm = support_person_models(store, "A")
        pts = []
        for i in range(1, 20):
            wl = round(i * 0.05, 2)
            pm2 = copy.deepcopy(pm)
            pm2["G4"]["weights"] = {"lawn_area": wl, "seats": round(1 - wl, 10)}
            sc = SL.score(ev, c2, pm2)
            ch = cand_by_id(c2, sc["chosen"])
            pts.append({"w_lawn": wl, "chosen": sc["chosen"], "ops": ops_text(ch["ops"]),
                        "lawn_area": ch["features"]["lawn_area"], "seats": ch["features"]["seats"]})
        sweep[scene.id] = {"points": pts, "markers": {c: summ["conditions"][c]["weights"]["B"]["G4"].get("lawn_area")
                                                      for c in ("V1_no_priority", "V2_lawn_first", "V3_seats_first")}}
    out["w_sweep"] = sweep
    jdump(run_dir / "checks" / "c3_sensitivity.json", out)
    return out


# ==================================================================================== C7 情報境界の監査
def c7_audit(run_dir):
    ideal = ROOT / "doc/ideal_image/sakaiminami"
    markers = ["group1.json", "group2.json", "group3.json", "group4.json", "image.png", "group3.png", "group4.png", "ideal_image",
               "evaluator_only", "true_utility", "truth_id", "saturating", "curves"]
    for g in ("group3", "group4"):
        d = json.loads((ideal / f"{g}.json").read_text(encoding="utf-8"))
        markers.append(d["concept"])
        markers += [s for s in d["description"].split("。") if len(s) >= 12]
    hits = {}
    n_files = 0
    for p in sorted((run_dir / "support").rglob("*.json")):
        n_files += 1
        h = EW.audit_text(p.read_text(encoding="utf-8"), markers)
        if h:
            hits[str(p.relative_to(run_dir))] = h
    code_hits = {}
    for f in SUPPORT_MODULES:
        t = (HERE.parent / f).read_text(encoding="utf-8")
        imports = [ln for ln in t.splitlines() if ln.lstrip().startswith(("import ", "from "))]
        h = [m for m in ("ideal_image", "evaluator_only", "group3.json", "group4.json", "image.png", "true_utility(") if m in t]
        h += [f"import:{ln.strip()}" for ln in imports if "evaluate_w" in ln]
        if h:
            code_hits[f] = h
    out = {"n_support_files": n_files, "marker_count": len(markers), "support_hits": hits, "support_code_hits": code_hits,
           "ok": not hits and not code_hits,
           "scope": "support/ の全JSON（場面・候補・得点・抽出・記録・重みの記録）と支援側のモジュールのソース。"
                    "模擬ペルソナの発話は研究者の台本（画像は使っていない・外部送信なし）"}
    jdump(run_dir / "checks" / "c7_audit.json", out)
    return out


# ==================================================================================== 固定（prereg）
def prereg_payload():
    truths = {sid: evaluator_truths(SW.Scene(SP.ALL[sid]())) for sid in ("sk_center_coexist", "sk_center_limited", "sk_split_path")}
    return {
        "prereg_version": "pw-prereg-v0", "written_before_confirmation": True,
        "dev_examples": {"scene": "dev_box", "note": "規則・計算の調整に使った。確認例の結果を見て規則・設定を直さない（直した場合は逸脱として記録）"},
        "development_exposure": {
            "seen_before_freeze": ["C1 の4発話・C2 の入力段階と1巡目の5発話・C5 の系列の発話は、規則を作る途中で抽出結果を確認した"
                                   "（したがって C1・C2・C5 の抽出と正解イベントの一致は、規則の当てはめの確認であり、未知の発話への汎化の証拠ではない）",
                                   "C6 の物体・領域の仕組み（sk_center_limited・sk_split_path の初期状態の特徴量、芝生の形と座席の競合）は実装の確認として見た",
                                   "sk_center_limited は『芝生の形を広げると縁の置き場が芝生に覆われて座席と競合する』ように研究者が意図して作った"],
            "not_seen_before_freeze": ["確認例3場面での A・B の選択と順位", "保持ペアの予測結果", "感度分析・重みの掃引の結果", "C5 の系列で選ばれる次案"]},
        "confirmation_examples": {"scenes": ["sk_center_coexist", "sk_center_limited", "sk_split_path"],
                                  "input_phase": INPUT_PHASE, "conditions": CONDITIONS, "gold": GOLD, "c1": C1_UTTERANCES,
                                  "sequence": SEQUENCE, "contradiction": CONTRADICTION},
        "candidates": "candidates.generate: P000 → C1_（P001 を選ぶ）、P001 → C2_（P002 を選ぶ）。各1回だけ生成し、A・B・全条件で同じ集合",
        "features": SW.FEATURE_INFO, "settings_scene": SP.SETTINGS_COMMON, "permission": SP.PERMISSION_COMMON,
        "weights": WT.DEFAULTS, "weights_reasons": WT.REASONS, "select": SL.SETTINGS, "eval_rules": EW.RULES,
        "metrics": {"C2": "A・B の選択・順位・期待重み・実際の幾何（再計算）・他者の公開希望の項目の維持・模擬の真の効用",
                    "C4": "保持ペア150組×真の設定ごとに A_equal・B_posterior・B_rank_konishi・ordinal_only の5区分の件数（組の種類別にも）"},
        "ties_holds_failures": {"selection_tie": "鍵 (幾何, 操作目標未達, round(F+M,9), 編集数, 候補の順)",
                                "prediction_tie": "|ΔÛ| ≤ 1e-9", "hold": "順序だけの方式で符号が決まらない組",
                                "unevaluable": "|ΔU*| < 0.005", "extraction_failure": "正解イベントとの不一致（重み計算・生成の失敗と別に数える）"},
        "seeds": {"truth": TRUTH_SEED, "heldout_pool": HELDOUT_SEED, "heldout_pairs": HELDOUT_SEED + 1},
        "truth_hash": SW.sha(truths),
        "code_sha256": {f: file_sha(f) for f in CODE_FILES},
    }


def cmd_prereg():
    p = prereg_payload()
    jdump(PREREG, p)
    print("prereg written", PREREG, SW.sha(p))


def check_prereg():
    saved = json.loads(PREREG.read_text(encoding="utf-8"))
    now = json.loads(json.dumps(prereg_payload(), ensure_ascii=False))
    diff = [k for k in now if json.dumps(now[k], sort_keys=True, ensure_ascii=False) != json.dumps(saved.get(k), sort_keys=True, ensure_ascii=False)]
    return diff, saved


# ==================================================================================== 実行
def cmd_dev():
    run_dir = OUT / "runs" / DEV_RUN
    scene = SW.Scene(SP.dev_box())
    S0 = scene.initial_state()
    X = EV.Extractor(list(S0.regions.values()))
    store = WishStore(["D1", "D2"])
    log = []
    for person, uid, text in [("D1", "d1", "芝生を広げたい"), ("D1", "d2", "ベンチが欲しい"), ("D2", "d3", "イベントに使いたい"),
                              ("D1", "d4", "ベンチより芝生が大事"), ("D2", "d5", "座れる場所が欲しい")]:
        evs, res = run_utterance(store, X, person, uid, text, "P000")
        log.append({"uid": uid, "text": text, "kinds": [e["kind"] for e in evs], "classes": [r["class"] for r in res],
                    "expected": {q: store.expected_weights(q) for q in store.p}})
    ev = SL.Evaluator(scene)
    c1, m1 = CA.generate(scene, S0, "P000", "D_")
    scA = SL.score(ev, c1, support_person_models(store, "A"))
    scB = SL.score(ev, c1, support_person_models(store, "B"))
    out = {"run_id": DEV_RUN, "scene": scene.id, "log": log, "candidates": m1, "chosen": {"A": scA["chosen"], "B": scB["chosen"]},
           "top": {"A": top_rows(scA), "B": top_rows(scB)}, "weight_log": store.weight_log}
    jdump(run_dir / "dev_trace.json", out)
    print(json.dumps({k: out[k] for k in ("chosen",)}, ensure_ascii=False), [l["kinds"] for l in log])


def run_all(run_dir, scene_fns, c5_scene, saved_prereg_sha):
    cache = {}
    manifest = {"run_id": run_dir.name, "pw_version": PW_VERSION,
                "versions": {"evidence": EVIDENCE_VERSION, "weights": WEIGHTS_VERSION, "scene": SCENE_VERSION, "select": SELECT_VERSION,
                             "eval": EVAL_VERSION}, "prereg_sha": saved_prereg_sha, "api": "none (PLAZA_API_DISABLED=1)",
                "scenes": [fn()["scene_id"] for fn in scene_fns],
                "input_kinds": {"extraction": "limited-Japanese rules (Extractor)", "gold": "hand-entered gold events",
                                "personas": "researcher-scripted simulated personas; evaluator-only simulated truths", "llm": "not used",
                                "humans": "not used"},
                "procedure": ["python analysis/spatial_step2_pw.py prereg（確認前に1回）", "python analysis/spatial_step2_pw.py confirm",
                              "python analysis/spatial_step2_pw_report.py"]}
    c1 = c1_extraction(run_dir)
    summaries = {}
    ev_only = {}
    for fn in scene_fns:
        scene, summ, c1c, c2c, P1, store, ev = ab_scene(fn, run_dir, cand_cache=cache)
        truths = evaluator_truths(scene)
        P1feat = summ["P001"]["features"]
        eff = {c: independent_effect(c2c, P1feat, summ["conditions"][c], truths, c) for c in CONDITIONS}
        stores = {}
        for cond, cd in CONDITIONS.items():
            st = copy.deepcopy(store)
            run_utterance(st, EV.Extractor(list(scene.initial_state().regions.values())), "G4", f"G4-r1-{cond}", cd["text"], "P001")
            stores[cond] = st
        excl = [c["physical_key"] for c in c1c] + [c["physical_key"] for c in c2c]
        pool = heldout_pool(scene, scene.initial_state(), excl)
        ho, pairs = heldout_eval(scene, ev, stores, truths, pool)
        ev_only[scene.id] = {"truths": truths, "effects": eff,
                             "heldout_summary": {c: {"wA": v["wA"], "wB": v["wB"], "w_rank": v["w_rank"], "n_ordinal_feasible": v["n_ordinal_feasible"],
                                                     "B_predictions_identical_to_A": v["B_predictions_identical_to_A"],
                                                     "per_truth": [{k: t[k] for k in ("truth_id", "true_weights", "counts", "by_type")}
                                                                   for t in v["per_truth"]]} for c, v in ho.items()}}
        jdump(run_dir / "evaluator_only" / scene.id / "truths.json", truths)
        jdump(run_dir / "evaluator_only" / scene.id / "effects.json", eff)
        jdump(run_dir / "evaluator_only" / scene.id / "heldout_pool.json", pool)
        jdump(run_dir / "evaluator_only" / scene.id / "heldout_eval.json", ho)
        summaries[scene.id] = summ
    c3_sensitivity(run_dir, cache, scene_fns)
    c5_sequence(run_dir, c5_scene)
    c6_objects_regions(run_dir)
    c7 = c7_audit(run_dir)
    manifest["checks"] = {"c1_gold_all_match": all(r["gold_check"]["match"] for r in c1["rows"]),
                          "c2_gold_all_match": all(all(x["gold_check"]["match"] for x in s["input_phase"]) and
                                                   all(c["gold_check"]["match"] for c in s["conditions"].values()) for s in summaries.values()),
                          "c2_P001_A_equals_B": {k: s["P001"]["A_equals_B"] for k, s in summaries.items()},
                          "c2_V1_A_equals_B": {k: s["conditions"]["V1_no_priority"]["chosen"]["A"] == s["conditions"]["V1_no_priority"]["chosen"]["B"]
                                               for k, s in summaries.items()},
                          "c2_candidate_sets_fixed": {k: s["candidate_set_unchanged_across_conditions"] for k, s in summaries.items()},
                          "c2_initial_unchanged": {k: s["initial_state_unchanged"] for k, s in summaries.items()},
                          "c2_applied_matches_stored": {k: all(c["applied"][m]["matches_stored_features"] for c in s["conditions"].values() for m in "AB")
                                                        for k, s in summaries.items()},
                          "c7_audit_ok": c7["ok"]}
    jdump(run_dir / "evaluator_only" / "summary.json", ev_only)
    jdump(run_dir / "manifest.json", manifest)
    print(json.dumps(manifest["checks"], ensure_ascii=False, indent=1))
    return summaries


def cmd_devfull():
    """実装の動作確認（落ちないか）だけを開発例 dev_box で行う。確認例の場面は使わない。"""
    run_all(OUT / "runs" / (DEV_RUN + "-full"), [SP.dev_box], SP.dev_box, None)


def cmd_confirm():
    diff, saved = check_prereg()
    if diff:
        print("REFUSED: prereg mismatch", diff)
        sys.exit(2)
    summaries = run_all(OUT / "runs" / CONFIRM_RUN, [SP.sk_center_coexist, SP.sk_center_limited, SP.sk_split_path], SP.sk_center_limited,
                        SW.sha(saved))
    for sid, s in summaries.items():
        print(sid, "P001", s["P001"]["cand_id"], s["P001"]["ops_text"])
        for c, r in s["conditions"].items():
            print("  ", c, "A", r["chosen"]["A"], r["applied"]["A"]["ops_text"], "| B", r["chosen"]["B"], r["applied"]["B"]["ops_text"],
                  "| wB", r["weights"]["B"]["G4"])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "dev"
    {"dev": cmd_dev, "devfull": cmd_devfull, "prereg": cmd_prereg, "confirm": cmd_confirm}[cmd]()
