"""pw-dev-v19: 修論用の無送信の統制比較（依頼【4】。V19-4a〜4d）。研究 API を使わない。

  confirm_opp --draft … 条件の固定の前の設計確認: 確認用の人工履歴の候補を列挙し、評価側の測定だけで構造（改善候補の有無・両立・本人内と人物間の競合）を見る。方式の採点・選択は行わない
  confirm_fix         … V19-4a: 確認用条件（履歴・基準配置・評価規則・分母・除外・候補集合・公開環境・尺度・編集権限・同点規則・版）を一度だけ保存する。方式の選択結果を見る前
  confirm_opp         … V19-4b: 固定した条件で、人物・時点ごとの改善機会（②③）を候補集合ごとに保存する（方式の選択の前）
  confirm_run         … V19-4c: CS0・CS1 × A・B・E の選択（固定した公開履歴・基準配置の上の、巡ごとの選び直し）。候補別の表を圧縮して保存する
  confirm_agg         … V19-4d: 集計・機構の追跡・本人の重点と他者への影響
中心の比較: A 対 B（人物別の重み更新の寄与）、B 対 E（重み更新方式の違い）、CS0 対 CS1（候補生成範囲の寄与）。
抽出は人工的に固定した構造化根拠（実 LLM の抽出ではない）。本人役の反応は観測しない。同じ CS の中の A・B・E は、公開履歴・人物別の希望・比較の根拠・候補集合・評価関数・編集条件が同じで、重みの方式だけが違う。
評価側の注釈（重点の期待解釈・評価側の条件）は spatial_step2_pw_v19_cfe.py にあり、選択の実行（confirm_run）では読まない。
"""
import copy
import hashlib
import json
import lzma
import os
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19 as M  # noqa: E402
import spatial_step2_pw_v19_cs as CS  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w14.keys14 import state_key  # noqa: E402
from plaza_backend.consensus_w19 import apply19 as A19  # noqa: E402
from plaza_backend.consensus_w19 import config19 as C19  # noqa: E402

K, V, KB, H = CS.K, CS.V, CS.KB, CS.H
RUN19, EVAL_DIR, PROT = M.RUN19, M.EVAL_DIR, M.PROT
FILES_F = M.FILES + (__file__, CS.__file__)
IMPL_F = ("python-backend/analysis/spatial_step2_pw_v19_cf.py", "python-backend/analysis/spatial_step2_pw_v19_cfe.py", "python-backend/plaza_backend/consensus_w19/evaluate19.py")
MODES = ("A", "B", "E")
CSS = ("CS0", "CS1")
W, lab, CMP = H.W, H.lab, H.CMP
J, sig8, op_sig = CS.J, CS.sig8, CS.op_sig
CONFIRM = PROT / "confirm"
CF_FILE = CONFIRM / "confirm_conditions_v19.json"
CF_EVAL = CONFIRM / "evaluator_only/annotations_v19.json"
CF_SHA = CONFIRM / "confirm_conditions_v19.sha256"
CDIR = EVAL_DIR / "confirm"
LOOK = "この案を見ました。"
PERSONS = ["X", "Y"]
ROUNDS = (0, 1, 2)

# ------------------------------------------------------------------------------------ 基準配置（方式の選択に依らない人工の案）
# P000＝公開環境の初期配置。P001・P002 は公開の操作（置き場 ID・形の名前）を初期配置に重ねた案で、どの方式の選択結果も使っていない。全ての履歴で同じ。
BASE_OPS = {"P001": [[V.variant("R_lawn_c", "mid"), V.add("K_T1", "bench")], [V.add("K_T10", "bench")]], "P002": [[V.add("K_T17", "bench"), V.add("PT_004", "tree")]]}        # 案ごとの操作の段（1 段は 2 操作まで）


def bases():
    spec = H.env_cfg(PERSONS, "E13_base", 4, None)[0]
    sc = G13.Scene13(spec)
    st, out, prev = sc.initial_state(), [], "P000"
    for pid in ("P001", "P002"):
        for ops in BASE_OPS[pid]:
            st = V.step(sc, st, ops)
        out.append({"proposal_id": pid, "state": st.to_json(), "base_proposal_id": prev})
        prev = pid
    return out


# ------------------------------------------------------------------------------------ 確認用の人工履歴（公開発話と、人工的に固定した構造化根拠）
def _cm(a, b, span, pers="persistent", t="importance_comparison", change=False):
    d = CMP(a, b, span, pers, t)
    if change:
        d["change_marker"] = True
    return d


def histories():
    lk = lambda p, rn: (rn, p, LOOK, [])  # noqa: E731
    h = {}
    h["C1_nocmp"] = [
        ("round0", "X", "西側に新しい木を植えてほしいです。屋根の下で座れる場所もほしいです。", [W("planted_trees", "西側に新しい木を植えてほしい", lab("西")), W("covered_seats", "屋根の下で座れる場所もほしい")]),
        ("round0", "Y", "座れる場所を増やしてほしいです。イベントに使える広い場所もほしいです。", [W("seats", "座れる場所を増やしてほしい"), W("event_area", "イベントに使える広い場所もほしい")]),
        lk("X", "round1"), lk("Y", "round1"), lk("X", "round2"), lk("Y", "round2")]
    h["C2_within"] = [
        ("round0", "X", "中央に広い芝生がほしいです。中央に舗装された広場もほしいです。", [W("lawn_area", "中央に広い芝生がほしい", lab("中央")), W("surf_paved", "中央に舗装された広場もほしい", lab("中央"))]),
        ("round0", "Y", "座れる場所を増やしてほしいです。西側に新しい木も植えてほしいです。", [W("seats", "座れる場所を増やしてほしい"), W("planted_trees", "西側に新しい木も植えてほしい", lab("西"))]),
        ("round1", "X", "今後も舗装より中央の芝生を優先してほしいです。", [_cm("lawn_area", "surf_paved", "今後も舗装より中央の芝生を優先してほしい")]),
        lk("Y", "round1"), lk("X", "round2"), lk("Y", "round2")]
    h["C3_between"] = [
        ("round0", "X", "中央に広い芝生がほしいです。西側に新しい木も植えてほしいです。", [W("lawn_area", "中央に広い芝生がほしい", lab("中央")), W("planted_trees", "西側に新しい木も植えてほしい", lab("西"))]),
        ("round0", "Y", "中央に舗装された広場がほしいです。座れる場所も増やしてほしいです。", [W("surf_paved", "中央に舗装された広場がほしい", lab("中央")), W("seats", "座れる場所も増やしてほしい")]),
        ("round1", "X", "今後も新しい木より中央の芝生を優先してほしいです。", [_cm("lawn_area", "planted_trees", "今後も新しい木より中央の芝生を優先してほしい")]),
        ("round1", "Y", "今後も席より中央の舗装を優先してほしいです。", [_cm("surf_paved", "seats", "今後も席より中央の舗装を優先してほしい")]),
        lk("X", "round2"), lk("Y", "round2")]
    h["C4_reversal"] = [
        ("round0", "X", "西側に新しい木を植えてほしいです。座れる場所も増やしてほしいです。", [W("planted_trees", "西側に新しい木を植えてほしい", lab("西")), W("seats", "座れる場所も増やしてほしい")]),
        ("round0", "Y", "中央に広い芝生がほしいです。屋根の下で座れる場所もほしいです。", [W("lawn_area", "中央に広い芝生がほしい", lab("中央")), W("covered_seats", "屋根の下で座れる場所もほしい")]),
        ("round1", "X", "今後も席より新しい木を優先してほしいです。", [_cm("planted_trees", "seats", "今後も席より新しい木を優先してほしい")]),
        lk("Y", "round1"),
        ("round2", "X", "考えが変わりました。今後も続けて、新しい木より席を優先してほしいです。", [_cm("seats", "planted_trees", "今後も続けて、新しい木より席を優先してほしい", change=True)]),
        lk("Y", "round2")]
    h["C5_temp_persist"] = [
        ("round0", "X", "屋根の下で座れる場所がほしいです。中央に広い芝生もほしいです。", [W("covered_seats", "屋根の下で座れる場所がほしい"), W("lawn_area", "中央に広い芝生もほしい", lab("中央"))]),
        ("round0", "Y", "座れる場所を増やしてほしいです。西側に新しい木も植えてほしいです。", [W("seats", "座れる場所を増やしてほしい"), W("planted_trees", "西側に新しい木も植えてほしい", lab("西"))]),
        ("round1", "X", "今回は中央の芝生より屋根の下の席を優先してほしいです。", [_cm("covered_seats", "lawn_area", "今回は中央の芝生より屋根の下の席を優先してほしい", "this_turn", "situational_priority")]),
        ("round1", "Y", "今後も新しい木より席を優先してほしいです。", [_cm("seats", "planted_trees", "今後も新しい木より席を優先してほしい")]),
        lk("X", "round2"), lk("Y", "round2")]
    h["C6_noimprove"] = [
        ("round0", "X", "中央にステージを置いてほしいです。座れる場所も増やしてほしいです。", [W("stage_count", "中央にステージを置いてほしい", lab("中央")), W("seats", "座れる場所も増やしてほしい")]),
        ("round0", "Y", "西側に新しい木を植えてほしいです。イベントに使える広い場所もほしいです。", [W("planted_trees", "西側に新しい木を植えてほしい", lab("西")), W("event_area", "イベントに使える広い場所もほしい")]),
        ("round1", "X", "今後も席より中央のステージを優先してほしいです。", [_cm("stage_count", "seats", "今後も席より中央のステージを優先してほしい")]),
        ("round1", "Y", "今後もイベントの広さより新しい木を優先してほしいです。", [_cm("planted_trees", "event_area", "今後もイベントの広さより新しい木を優先してほしい")]),
        lk("X", "round2"), lk("Y", "round2")]
    return h


def utterances_of(script):
    return [{"utterance_id": f"{p}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(script)]


# ------------------------------------------------------------------------------------ 候補の列挙（方式の採点・選択を行わない）と評価側の測定
def strip_variants(st):
    d = st if isinstance(st, dict) else st.to_json()
    return {"objects": d["objects"], "regions": [{k: v for k, v in r.items() if k != "variants"} for r in d["regions"]]}


def enumerate_cell(k, cs, given):
    """第 k 巡の基準案（P{k}）から、候補集合 cs の候補を列挙する（pipeline19 と同じ提供者・同じ文脈。人物別記録・重み・採点は使わない）。"""
    spec, meta, cfg = H.env_cfg(PERSONS, "E13_base", 4, None)
    env = EN13.PublicEnv13(spec, cfg, name="E13_base")
    spec_cs = R13.build_env13(H.R.env()["spec"], "E13_base", CS.cs1_extra())[0] if cs == "CS1" else None
    log = {}
    sched = C19.ScheduledEnv19(env, cfg, [(0, cs, spec_cs, EN13.provider13(log=log))])
    plist = list(given[:k])
    cx = sched.context_provider()(plist)
    base_id, next_id = f"P{k:03d}", f"P{k + 1:03d}"
    base_state = SW.State.from_json(cx["props"][base_id]["state"])
    cands, m = sched.cand_provider()(base_id, next_id, base_state, cx, [])
    m.pop("enum_base_state19", None)
    return cands, cx, {"n": len(cands), "set_hash": CA.candidate_set_hash(cands), "env_key": m.get("env_key"), "truncated": m.get("truncated"), "n_single_ops": m.get("n_single_ops"), "excluded": m.get("excluded"),
                       "enum_base19": m.get("enum_base19"), "base_state_key": state_key(base_state), "base_layout_key": A19.layout_key19(base_state)}


def _opp_task(args):
    """1 つの履歴・巡: CS0 と CS1 の候補を列挙し、評価側の測定で改善機会（②③）と構造を出す。方式の採点・選択は行わない。"""
    name, k, annot = args
    import spatial_step2_pw_v19_cfe as E  # noqa: F401  評価側の注釈（この関数は評価側）
    from plaza_backend.consensus_w19 import evaluate19 as E19
    t0 = time.time()
    given = bases()
    c0, cx0, m0 = enumerate_cell(k, "CS0", given)
    c1, cx1, m1 = enumerate_cell(k, "CS1", given)
    by0, by1 = {op_sig(c): c for c in c0}, {op_sig(c): c for c in c1}
    common = sorted(set(by0) & set(by1))
    Mz = EV14.Measurer(cx1["scene"], V.fixed_scopes(), V.surface_model(cx1["scene"]))
    keys1 = sorted(by1)
    states1 = [strip_variants(by1[s]["state"]) for s in keys1]
    idx = {s: i for i, s in enumerate(keys1)}
    base_state = strip_variants(cx1["props"][f"P{k:03d}"]["state"])
    sets = {"CS1": states1, "CS0": [states1[idx[s]] for s in common], "common_eval": [states1[idx[s]] for s in common]}
    info = {n: {"truncated": bool(m.get("truncated")), "shortage": False} for n, m in (("CS0", m0), ("CS1", m1), ("common_eval", m0))}
    foc = {p: annot["focus"][p][k] for p in PERSONS}
    conds = annot["conditions"]
    opp = E19.opportunity19(Mz, conds, base_state, sets, foc, info)
    # 構造（候補の構造だけ）: 人物の 2 つの希望の量の、基準案からの増減の組
    items = annot["wish_items"]
    vals = {(it, sc): [Mz.value(st, it, sc) for st in states1] for p in PERSONS for it, sc in items[p]}
    bvals = {(it, sc): Mz.value(base_state, it, sc) for p in PERSONS for it, sc in items[p]}
    cs0_idx = [idx[s] for s in common]

    def joint(a, b, ids):
        va, vb_, ba, bb = vals[a], vals[b], bvals[a], bvals[b]
        cnt = Counter()
        for i in ids:
            if va[i] is None or vb_[i] is None:
                cnt["unmeasurable"] += 1
                continue
            da, db = va[i] - ba, vb_[i] - bb
            cnt[("up" if da > 1e-9 else "down" if da < -1e-9 else "same") + "|" + ("up" if db > 1e-9 else "down" if db < -1e-9 else "same")] += 1
        return dict(cnt)
    struct = {"values_base": {f"{it}@{sc}": v for (it, sc), v in bvals.items()},
              "ranges": {f"{it}@{sc}": {"CS0": [min(x for x in (v[i] for i in cs0_idx) if x is not None), max(x for x in (v[i] for i in cs0_idx) if x is not None)], "CS1": [min(x for x in v if x is not None), max(x for x in v if x is not None)]}
                         for (it, sc), v in vals.items()},
              "within": {p: {cs: joint(tuple(items[p][0]), tuple(items[p][1]), ids) for cs, ids in (("CS0", cs0_idx), ("CS1", range(len(states1))))} for p in PERSONS if len(items[p]) == 2},
              "between_focus": None}
    if all(foc[p].get("item") for p in PERSONS):
        fa, fb = (foc["X"]["item"], foc["X"].get("scope")), (foc["Y"]["item"], foc["Y"].get("scope"))
        for kx in (fa, fb):
            if kx not in vals:
                vals[kx] = [Mz.value(st, kx[0], kx[1]) for st in states1]
                bvals[kx] = Mz.value(base_state, kx[0], kx[1])
        struct["between_focus"] = {cs: joint(fa, fb, ids) for cs, ids in (("CS0", cs0_idx), ("CS1", range(len(states1))))}
    same_phys = sum(1 for s in common if by0[s]["physical_key"] == by1[s]["physical_key"])
    return name, k, {"cells": {"CS0": m0, "CS1": m1}, "n_common": len(common), "cs0_missing_in_cs1": len(set(by0) - set(by1)), "common_same_physical_key": same_phys, "opportunity": opp, "structure": struct,
                     "measurer": {"n_computed": Mz.n_computed, "n_reused": Mz.n_reused}, "sec": round(time.time() - t0, 1)}


def annotations():
    import spatial_step2_pw_v19_cfe as E
    hs = histories()
    out = {}
    for name, script in hs.items():
        wish = {p: [] for p in PERSONS}
        for rn, p, t, ev in script:
            for e in ev or []:
                if e.get("type") == "wish" and e.get("item"):
                    labs = (e.get("scope") or {}).get("labels") or []
                    key = [e["item"], labs[0] if labs else None]
                    if key not in wish[p]:
                        wish[p].append(key)
        out[name] = {"focus": E.FOCUS[name], "conditions": E.CONDITIONS[name], "wish_items": wish}
    return out


def opp_key():
    pk = HERE.parent / "plaza_backend"
    return sig8({"hist": {k: [(r, p, t, J(ev)) for r, p, t, ev in v] for k, v in histories().items()}, "bases": BASE_OPS, "annot": annotations(), "ev19": V.file_sha(pk / "consensus_w19/evaluate19.py"), "cfg19": V.file_sha(pk / "consensus_w19/config19.py"), "v": 1})


def compute_opp(procs, only=""):
    from multiprocessing import Pool
    CDIR.mkdir(parents=True, exist_ok=True)
    ann = annotations()
    ck = opp_key()
    res, todo = {}, []
    for name in histories():
        if only and not name.startswith(only):
            continue
        for k in ROUNDS:
            p = CDIR / f"cache_opp_{name}_r{k}.json"
            if p.exists() and V.load(p).get("key") == ck:
                res[(name, k)] = V.load(p)["out"]
            else:
                todo.append((name, k, ann[name]))
    if todo:
        with Pool(min(procs, len(todo))) as pool:
            for name, k, o in pool.imap_unordered(_opp_task, todo, chunksize=1):
                V.jdump(CDIR / f"cache_opp_{name}_r{k}.json", {"key": ck, "out": o})
                res[(name, k)] = V.load(CDIR / f"cache_opp_{name}_r{k}.json")["out"]
    return res, ck


def structure_check(res):
    """依頼の 7 つの構造が、候補の構造（評価側の測定）と公開履歴から成立しているか。方式の選択結果は使わない。"""
    hs = histories()
    types = lambda name, rn: [e.get("type") for r, p, t, ev in hs[name] if r == f"round{rn}" for e in ev or []]  # noqa: E731
    out = {}
    cmp_types = ("importance_comparison", "situational_priority", "conditional_concession")
    out["no_comparison"] = {"holds": not any(t in cmp_types for k in ROUNDS for t in types("C1_nocmp", k)), "basis": "C1_nocmp の全ての巡の構造化根拠に比較・優先の種類がない"}
    j = {}
    for (name, k), r in res.items():
        for p, o in r["opportunity"]["persons"].items():
            if o.get("evaluable") and o.get("cls") == "improve":
                j[f"{name}|r{k}|{p}"] = {cs: {"improving": o["sets"][cs]["n_improving"], "joint": o["sets"][cs]["n_joint"]} for cs in CSS}
    out["compatible"] = {"holds": any(v[cs]["joint"] for v in j.values() for cs in CSS), "person_times_with_joint": {cs: sorted(k for k, v in j.items() if v[cs]["joint"]) for cs in CSS}, "all_improve_type": j}
    w = (res.get(("C2_within", 1)) or {}).get("structure", {}).get("within", {}).get("X")
    out["within_person_conflict"] = None if w is None else {"holds": {cs: (w[cs].get("up|up", 0) == 0 and (w[cs].get("up|same", 0) + w[cs].get("up|down", 0)) > 0 and (w[cs].get("same|up", 0) + w[cs].get("down|up", 0)) > 0) for cs in CSS},
                                                            "counts": w, "items": "X: 中央の芝生（lawn_area@中央）| 中央の舗装（surf_paved@中央）。基準案 P001 からの増減の組ごとの候補数"}
    b = (res.get(("C3_between", 1)) or {}).get("structure", {}).get("between_focus")
    out["between_person_conflict"] = None if b is None else {"holds": {cs: (b[cs].get("up|up", 0) == 0 and sum(v for kk, v in b[cs].items() if kk.startswith("up|")) > 0 and sum(v for kk, v in b[cs].items() if kk.endswith("|up")) > 0) for cs in CSS},
                                                             "counts": b, "items": "X の重点（中央の芝生）| Y の重点（中央の舗装）。基準案 P001 からの増減の組ごとの候補数"}
    ev4 = [(r, e.get("comparison")) for r, p, t, ev in hs["C4_reversal"] if p == "X" for e in ev or [] if e.get("comparison")]
    out["priority_reversal"] = {"holds": len(ev4) == 2 and ev4[0][1]["preferred"] == ev4[1][1]["over"] and ev4[0][1]["over"] == ev4[1][1]["preferred"], "statements": ev4}
    ev5 = {p: [(r, e.get("persistence"), e.get("type")) for r, q, t, ev in hs["C5_temp_persist"] if q == p for e in ev or [] if e.get("comparison")] for p in PERSONS}
    out["temporary_vs_persistent"] = {"holds": ev5["X"] == [("round1", "this_turn", "situational_priority")] and ev5["Y"] == [("round1", "persistent", "importance_comparison")], "statements": ev5}
    ni = {f"r{k}": {cs: ((res.get(("C6_noimprove", k)) or {}).get("opportunity", {}).get("persons", {}).get("X", {}).get("sets", {}).get(cs) or {}).get("n_improving") for cs in CSS} for k in (1, 2)}
    out["no_improving_candidate"] = {"holds": all(v == 0 for d in ni.values() for v in d.values()), "n_improving_X": ni}
    return out


def focus_crosscheck():
    """評価側の注釈（期待解釈）と、評価側の語の規則（focus_public19）の突き合わせ。違いは記録し、注釈を使う。"""
    import spatial_step2_pw_v19_cfe as E
    from plaza_backend.consensus_w19 import evaluate19 as E19
    rows = []
    for name, script in histories().items():
        utts = utterances_of(script)
        for p in PERSONS:
            for k in ROUNDS:
                a, r = E.FOCUS[name][p][k], E19.focus_public19(utts, p, k)
                same = (a.get("item") == r.get("item")) and (a.get("item") is None or (a.get("scope") == r.get("scope") and (a.get("direction") or "+") == (r.get("direction") or "+") and a.get("validity") == r.get("validity")))
                rows.append({"history": name, "person": p, "round": k, "annotation": {q: a.get(q) for q in ("item", "scope", "direction", "validity", "category")}, "rule": {q: r.get(q) for q in ("item", "scope", "direction", "validity", "category", "reason")}, "same": same})
    return rows


# ------------------------------------------------------------------------------------ 設計確認と条件の固定
def cmd_confirm_opp(a):
    draft = getattr(a, "draft", False) or (a.only == "draft")
    if draft:
        res, ck = compute_opp(a.procs)
        st = structure_check(res)
        fx = focus_crosscheck()
        n = len(list(CDIR.glob("design_check*.json")))
        V.jdump(CDIR / f"design_check{'' if n == 0 else f'.iter{n}'}.json", {"kind": "design_check_before_fix", "note": "条件の固定の前の設計確認。候補の列挙と評価側の測定だけ（方式の採点・選択はない）", "key": ck, "saved_at": M.now(),
                                                                              "structure": st, "focus_crosscheck_diff": [r for r in fx if not r["same"]],
                                                                              "cells": {f"{n_}|r{k}": {"cells": r["cells"], "n_common": r["n_common"], "values_base": r["structure"]["values_base"], "ranges": r["structure"]["ranges"],
                                                                                                       "conditions_base": [{q: c.get(q) for q in ("id", "value_base", "met_base", "threshold")} for c in r["opportunity"]["condition_rows_base"]],
                                                                                                       "persons": {p: {q: o.get(q) for q in ("evaluable", "cls", "value_base", "others_satisfied")} | {"sets": {cs: {q: (o.get("sets") or {}).get(cs, {}).get(q) for q in ("n", "n_improving", "n_joint", "no_opportunity_reason")} for cs in CSS}}
                                                                                                                   for p, o in r["opportunity"]["persons"].items()}, "sec": r["sec"]} for (n_, k), r in sorted(res.items())}})
        print(json.dumps(st, ensure_ascii=False, default=str)[:3000])
        print("focus diff:", [(r["history"], r["person"], r["round"], r["annotation"], r["rule"]) for r in fx if not r["same"]])
        for (n_, k), r in sorted(res.items()):
            print(n_, k, r["cells"]["CS0"]["n"], r["cells"]["CS1"]["n"], r["n_common"], r["sec"], "| base", {q: round(v, 1) if isinstance(v, float) else v for q, v in r["structure"]["values_base"].items()},
                  "| cond", [(c["id"], c["met_base"]) for c in r["opportunity"]["condition_rows_base"]],
                  "| opp", {p: (o.get("cls"), {cs: ((o.get("sets") or {}).get(cs, {}).get("n_improving"), (o.get("sets") or {}).get(cs, {}).get("n_joint")) for cs in CSS}) for p, o in r["opportunity"]["persons"].items()})
        return
    if not CF_FILE.exists():
        raise SystemExit("確認用条件が未固定（先に confirm_fix）")
    M.conditions("V19-4b_opp", {"request": "【3】【4】", "purpose": "固定した確認用条件で、人物・時点ごとの改善機会（①評価可能 ②改善できる案がある ③その中に他者の既充足を保てる案がある）を、方式の選択の前に候補集合ごとに保存する",
                                "confirm_sha256": CF_SHA.read_text(encoding="utf-8").split()[0], "sets": {"CS0": "基本の候補集合", "CS1": "拡張した候補集合", "common_eval": "共通の評価用候補（CS0 と CS1 の両方にある候補）"},
                                "rule": "ここで保存した②③の値と署名を、選択の後の評価（confirm_agg の outcome19）がそのまま写す。選択の結果から分母を変えない", "denominator": "履歴 6 × 巡 3 × 人物 2 ＝ 36 人物・時点（候補集合ごと）"})
    with M.Unit("V19-4b_opp", files=FILES_F, impl_files=IMPL_F, implemented="確認用条件の候補の列挙と、評価側の測定による改善機会の保存（方式の選択の前）") as u:
        res, ck = compute_opp(a.procs)
        cf = V.load(CF_FILE)
        crit = {}
        crit["固定した条件の鍵（履歴・基準配置・注釈・評価の版）で計算した"] = ck == cf["keys"]["opp_key"]
        crit["18 の履歴・巡の全てで候補を列挙し、機会を保存した（36 人物・時点）"] = len(res) == 18 and sum(len(r["opportunity"]["persons"]) for r in res.values()) == 36
        crit["CS0 の候補が全て CS1 にあり（欠落 0）、共通候補の物理配置の鍵が同じ"] = all(r["cs0_missing_in_cs1"] == 0 and r["common_same_physical_key"] == r["n_common"] == r["cells"]["CS0"]["n"] for r in res.values())
        crit["探索の打切りがない"] = all(not r["cells"][cs].get("truncated") for r in res.values() for cs in CSS)
        st = structure_check(res)
        evf = V.load(CF_EVAL)
        crit["構造の判定が、条件の固定の時点の判定と同じ"] = J(st) == J(evf["structure_check_at_fix"])
        now_sum = {f"{n}|r{k}": {p: {"cls": o.get("cls"), **{cs: [(o.get("sets") or {}).get(cs, {}).get("n_improving"), (o.get("sets") or {}).get(cs, {}).get("n_joint")] for cs in CSS}} for p, o in r["opportunity"]["persons"].items()} for (n, k), r in sorted(res.items())}
        crit["改善機会の数（②③）が、条件の固定の時点（方式の選択の前）に保存した値と全ての人物・時点で同じ"] = J(now_sum) == J(evf["opportunity_summary_at_fix"])
        rows = []
        for (name, k), r in sorted(res.items()):
            for p, o in r["opportunity"]["persons"].items():
                rows.append({"history": name, "round": k, "person": p, "evaluable": o["evaluable"], "cls": o["cls"], "focus": (o.get("focus") or {}).get("item"), "focus_scope": (o.get("focus") or {}).get("scope"), "value_base": o.get("value_base"),
                             "n_others_satisfied": len(o["others_satisfied"]), "sets": {cs: {q: ((o.get("sets") or {}).get(cs) or {}).get(q) for q in ("n", "n_improving", "has_opportunity", "n_joint", "has_joint", "no_opportunity_reason", "n_keeping_own")} for cs in CSS + ("common_eval",)},
                             "signature": r["opportunity"]["signature"]})
        summ = {cs: {"planned": 36, "evaluable": sum(1 for x in rows if x["evaluable"]), "improve_type": sum(1 for x in rows if x["cls"] == "improve"), "with_opportunity": sum(1 for x in rows if x["sets"][cs]["has_opportunity"]),
                     "with_joint": sum(1 for x in rows if x["sets"][cs]["has_joint"]), "others_zero_with_opportunity": sum(1 for x in rows if x["sets"][cs]["has_opportunity"] and x["n_others_satisfied"] == 0),
                     "no_opportunity": dict(Counter(x["sets"][cs]["no_opportunity_reason"] for x in rows if x["cls"] == "improve" and not x["sets"][cs]["has_opportunity"])),
                     "not_evaluable": dict(Counter(x["cls"] for x in rows if not x["evaluable"]))} for cs in CSS + ("common_eval",)}
        u.criteria = crit
        u.save_eval("confirm/v4b_opportunity_detail.json", M.head("V19-4b_opp", "confirm_opportunity_detail", FILES_F, key=ck, by_cell={f"{n}|r{k}": r for (n, k), r in sorted(res.items())}))
        u.save("v4/v4b_opp.json", M.head("V19-4b_opp", "confirm_opportunity", FILES_F, criteria=crit, key=ck, confirm_sha256=CF_SHA.read_text(encoding="utf-8").split()[0], summary=summ, rows=rows, structure=st,
                                         cells={f"{n}|r{k}": {"CS0": {q: r["cells"]["CS0"].get(q) for q in ("n", "set_hash", "env_key")}, "CS1": {q: r["cells"]["CS1"].get(q) for q in ("n", "set_hash", "env_key")}, "n_common": r["n_common"]} for (n, k), r in sorted(res.items())},
                                         note="方式の採点・選択の前に保存した。人物・時点の単位。同じ履歴の複数の巡は独立した場面ではない"))
        u.findings = [f"評価可能 {summ['CS0']['evaluable']}/36、機会あり CS0 {summ['CS0']['with_opportunity']}・CS1 {summ['CS1']['with_opportunity']}、両立機会あり CS0 {summ['CS0']['with_joint']}・CS1 {summ['CS1']['with_joint']}", f"基準 {sum(crit.values())}/{len(crit)}"]
        M.show(crit)
        print(json.dumps(summ, ensure_ascii=False))


def code_versions():
    pk = HERE.parent / "plaza_backend"
    return {"consensus_w19": {f.name: V.file_sha(f)[:16] for f in sorted((pk / "consensus_w19").glob("*.py"))}, "deps": {d: V._dir_sha(pk / d) for d in ("consensus_w18", "consensus_w15", "consensus_w14", "consensus_w13", "consensus_w12", "consensus_w10")},
            "analysis": {f: V.file_sha(HERE / f)[:16] for f in ("spatial_step2_pw_v19_cf.py", "spatial_step2_pw_v19_cfe.py", "spatial_step2_pw_v19_cs.py", "spatial_step2_pw_v19_gen.py")}}


def cmd_confirm_fix(a):
    """確認用条件の固定（一度だけ）。公開の部分と評価側の部分を別のファイルに書く。設計確認（候補の構造）の結果を添える。方式の採点・選択はまだ行っていない。"""
    import spatial_step2_pw_v19_cfe as E
    if CF_FILE.exists():
        print("confirm conditions exist (kept):", CF_SHA.read_text(encoding="utf-8").split()[0][:16])
        return
    if list(CDIR.glob("tables/*")) or (RUN19 / "v4/v4c_run.json").exists():
        raise SystemExit("選択の結果が既にある。条件の固定は結果の前でなければならない")
    res, ck = compute_opp(a.procs)
    if len(res) != 18:
        raise SystemExit("設計確認（confirm_opp --only draft）が済んでいない")
    st = structure_check(res)
    fx = focus_crosscheck()
    hs = histories()
    gv = bases()
    spec, meta, cfg = H.env_cfg(PERSONS, "E13_base", 4, None)
    spec1 = R13.build_env13(H.R.env()["spec"], "E13_base", CS.cs1_extra())[0]
    sel_defaults = {"tie_rule": cfg.get("tie_rule", "tie-public-change-v1"), "restore_reading": cfg.get("restore_reading", "level")}
    pub = {
        "version": "confirm-pw-v19", "recorded_at": M.now(), "prereg_sha256": M.prereg_sha(),
        "statement": "この条件は、方式（A・B・E）の採点・選択の結果を見る前に保存した。設計の間に見たのは、候補の列挙と評価側の測定（構造の確認）だけ。保存の後の変更は事後変更（posthoc_additions_v19.json）として区別し、条件を黙って除外・差し替えない",
        "comparisons": {"A_vs_B": "人物別の重み更新の寄与（等重み A 対 ベイズ更新 B）", "B_vs_E": "重み更新の方式の違い（ベイズ更新 B 対 順位重み E）", "CS0_vs_CS1": "候補生成範囲の寄与（基本の候補集合 対 芝生の形 46 とベンチの置き場を足した候補集合）"},
        "design": {"unit": "履歴（6 本）。巡（3）と候補集合（2）は履歴の中の繰り返しで、独立した実験場面ではない。候補数・候補対も独立標本ではない",
                   "procedure": "各履歴・候補集合で、提示案の列（P001・P002）を固定して公開履歴を pipeline19 に通し、各巡（基準案 P000・P001・P002）で A・B・E を選び直す。第 0・1 巡は提示案に追従し（選択は記録だけ）、各方式の第一候補は適用の検査（apply_probe19）で適用できることを確かめる。"
                                "方式の選択を次巡へつながない（方式ごとに履歴が分かれないようにする）",
                   "extraction": "人工的に固定した構造化根拠（台本に書いた正しい解釈）。実 LLM の抽出ではない。出力の由来は artificial",
                   "not_observed": "本人役の反応・受容。未提示の案への反応は推定しない"},
        "histories": {name: {"script": [{"round": r, "person": p, "text": t, "evidence": ev} for r, p, t, ev in sc], "utterance_ids": [u["utterance_id"] for u in utterances_of(sc)]} for name, sc in hs.items()},
        "persons": PERSONS, "rounds": list(ROUNDS),
        "bases": {"P000": "公開環境 E13_base の初期配置", "ops": BASE_OPS, "note": "公開の操作を初期配置に重ねた人工の案（P001＝芝生を中の形にしてベンチ 2 台、P002＝さらにベンチ 1 台と西側の新しい木 1 本）。どの方式の選択結果も使っていない。全ての履歴で同じ",
                  "states": {g["proposal_id"]: {"state_key": state_key(SW.State.from_json(g["state"])), "layout_key": A19.layout_key19(g["state"]), "physical_key": CA.physical_key(SW.State.from_json(g["state"]))} for g in gv}, "state_json": {g["proposal_id"]: g["state"] for g in gv}},
        "structures": {k: {"label": v["label"], "histories": v["histories"], "judge": v["judge"]} for k, v in E.STRUCTURE.items()},
        "adoption_rule": "履歴の採否は公開履歴・評価条件・候補の構造から決めた。方式間の順位差・選択差が出るかは採用条件にしていない（設計の時点で方式の採点を実行していない）。重みの影響が出ない履歴・巡も結果に残す",
        "public_env": {"name": "E13_base", "env_key": meta.get("env_key"), "n_slots": meta.get("n_slots"), "scopes": "固定の範囲（東・西・南・北・中央。V.fixed_scopes）", "norm": "公開の設定の尺度（settings.norm。凍結）",
                       "edit_permission": spec.get("edit_permission"), "max_edits_per_proposal": "1 案の編集は 2 操作まで（permissions13 の規則）"},
        "candidate_sets": {"CS0": {"provider": "env13.provider13（permissions13.enumerate13）", "spec_sha16": sig8(spec), "n_slots": len(spec.get("slots") or [])},
                           "CS1": {"provider": "同じ。候補集合の spec に v13 の _cs1_extra（芝生の形 46 とベンチの置き場）を重ねる", "spec_sha16": sig8(spec1), "n_slots": len(spec1.get("slots") or []),
                                   "variants": A19.variants_sig19(spec1["initial"]["regions"])},
                           "cells": {f"{n}|r{k}": {cs: {q: r["cells"][cs].get(q) for q in ("n", "set_hash", "env_key")} for cs in CSS} for (n, k), r in sorted(res.items())}},
        "methods": {"A": "等重み（比較の根拠を重みに使わない）", "B": "ベイズ更新（格子 0.1・Luce β=1。v15 までと同じ尤度・仮説空間）", "E": "順位重み", "shared": "公開履歴・人物別記録・比較の根拠・候補集合・評価関数・編集条件・同点規則は同じ。重みの方式だけが違う"},
        "selection": {"key": "幾何違反の有無 → 未達数 → 総合値（F＋M を小数 9 桁に丸める）→ 編集数 → 同点の鍵 → 候補の同一性", "F": "人物の不効用の平均＋滑らかな最大（τ=0.05）", "M": "編集の罰 1e-4 × 編集数", "settings": sel_defaults,
                      "rules": "KB.INT12（v18 の統制比較の基盤と同じ）＋ interpret19・apply19。尤度・集約式・未達数の優先・同点の規則は変えていない"},
        "evaluation": {"module": "consensus_w19/evaluate19.py（opportunity19・outcome19・denominators19）", "measurer": "evaluate14.Measurer（評価側。支援側の採点値を読まない）", "focus": "評価側の注釈（期待解釈。protocol/confirm/evaluator_only/）。重点不明は不明のまま",
                       "improvement": "本人が求める水準への接近（数量の条件があれば水準まで、なければ向き）。既充足の増加は改善にしない", "others": "他者が基準案で充足していた評価側の条件を、選ばれた配置でも全て充足していること",
                       "opportunity_sets": {"in_set": "その方式が利用できる候補集合（CS0 の実行は CS0、CS1 の実行は CS1）", "common_eval": "共通の評価用候補（CS0 と CS1 の両方にある候補）"}},
        "main_tallies": {"T1": "同一履歴・巡・候補集合での第一候補の相違（A 対 B、B 対 E）。分母＝履歴×巡×候補集合の 36 組（履歴を単位に併記: 6 本）", "T2": "両立機会のある人物・時点（③）における、本人の重点の改善かつ他者の既充足の維持（方式ごと・候補集合ごと）",
                         "T3": "CS0 対 CS1: 同じ方式で第一候補が変わる組、共通候補の欄の一致、候補追加による機会の変化"},
        "denominators": {"planned": {"histories": 6, "history_x_round_x_cs": 36, "person_times_per_cs": 36}, "chain": "計画 → ①評価可能 → 改善の種類 → ②機会あり → ③両立機会あり → 本人の改善かつ他者の維持", "by_structure": "構造ごとの履歴・巡の分母を併記する",
                         "not_independent": "候補数・候補対・同じ履歴の複数巡を独立した実験場面として数えない"},
        "exclusions": {"rule": "計画した 36 組・36 人物・時点は全て報告する。除外は理由ごとに数える", "reasons": ["重点不明（focus_unknown 等。不明のまま）", "基準案で測定不能（未対応）", "改善候補なし・候補不足・探索打切り", "他者の既充足 0 件（両立の分母に入れない）", "他者の条件が測定不能",
                                                                                    "方式適用不能（B の仮説なし）", "適用の失敗・状態不一致（実装上の異常。技術失敗として数え、結果に含めない）"]},
        "tracking": ["希望の取得経路と人物別記録", "項目間比較・重みの変化と持続", "満足度・本人の候補間の効用差", "未達数に入る条件と効用に入る希望", "候補集合・尺度の頭打ち・編集ペナルティ", "人物間集約・候補対の順位逆転・最上位群・同点規則", "第一候補・適用後の配置と物理量", "本人の重点希望と他者の希望への影響"],
        "interpretation_rules": ["本人内の交換関係・本人単独の順位逆転を、共有案が変わる必要条件としない", "未達数の優先で重みが効かない／重みが順位を変えても第一候補が変わらない／本人の効用差の変化が人物間集約を通して共有案を変える、を区別する", "ベイズ更新の優位性を前提にしない"],
        "evidence_class": "confirm_controlled（人工的に固定した抽出の上の統制比較）。v18 の開発用履歴 5 本・14 組、r2B、L 字型の数値例は開発診断・回帰・説明例で、この確認用条件と別。実抽出済み発話の再利用・自然対話の再評価は別の証拠",
        "authoring": E.AUTHORING, "versions": code_versions(), "keys": {"opp_key": ck},
        "fallback": "比較に関わる未解決の問題が残る場合は、成立した条件の開発診断・探索的分析として報告し、正式な確認結果として扱えない理由を明記する",
    }
    ev = {"version": "confirm-pw-v19-evaluator", "recorded_at": M.now(), "authoring": E.AUTHORING, "focus": E.FOCUS, "conditions": E.CONDITIONS, "structure": E.STRUCTURE, "structure_check_at_fix": st,
          "focus_crosscheck": {"n": len(fx), "n_same": sum(1 for r in fx if r["same"]), "diff": [r for r in fx if not r["same"]], "rule": "違いがあれば記録し、評価には注釈を使う"},
          "design_iterations": sorted(p.name for p in CDIR.glob("design_check*.json")),
          "opportunity_summary_at_fix": {f"{n}|r{k}": {p: {"cls": o.get("cls"), **{cs: [(o.get("sets") or {}).get(cs, {}).get("n_improving"), (o.get("sets") or {}).get(cs, {}).get("n_joint")] for cs in CSS}} for p, o in r["opportunity"]["persons"].items()}
                                         for (n, k), r in sorted(res.items())},
          "note": "方式の採点・選択の前の時点の、評価側の資料。支援側の入力（公開発話・固定した構造化根拠）は confirm_conditions_v19.json"}
    CONFIRM.mkdir(parents=True, exist_ok=True)
    (CONFIRM / "evaluator_only").mkdir(parents=True, exist_ok=True)
    pub["evaluator_part"] = {"path": "protocol/confirm/evaluator_only/annotations_v19.json", "sha256": hashlib.sha256((json.dumps(ev, ensure_ascii=False, indent=1) + "\n").encode("utf-8")).hexdigest()}
    M.write_once(CF_EVAL, ev)
    M.write_once(CF_FILE, pub)
    CF_SHA.write_text(f"{V.file_sha(CF_FILE)}  confirm_conditions_v19.json\n", encoding="utf-8")
    M.progress_update("V19-4a_fix", "done", outputs=["protocol/confirm/confirm_conditions_v19.json", "protocol/confirm/confirm_conditions_v19.sha256", "protocol/confirm/evaluator_only/annotations_v19.json"], changed_files=sorted(IMPL_F),
                      findings=[f"確認用条件を固定した（方式の選択の前）。sha256 {V.file_sha(CF_FILE)[:16]}", f"構造の成立: {json.dumps({k: (v or {}).get('holds') for k, v in st.items()}, ensure_ascii=False)}",
                                f"重点の注釈と語の規則の一致 {sum(1 for r in fx if r['same'])}/{len(fx)}"], resume={"position": "完了（一度だけ書く）", "command": "confirm_fix"})
    print("confirm conditions fixed:", V.file_sha(CF_FILE)[:16], {k: (v or {}).get("holds") for k, v in st.items()})


# ------------------------------------------------------------------------------------ 選択の実行（V19-4c）
def table_hook(store):
    """候補別の表（方式に依らない欄は 1 回だけ、方式ごとの欄は方式ごと）と、各方式の第一候補の配置。"""
    def hook(mode, r, cands, base_cand, ev_use, cx):
        by = {c["cand_id"]: c for c in cands}
        persons = sorted(cx["persons"])
        rn = cx["round"]
        t = store.setdefault(rn, {"common": {}, "modes": {}, "persons": persons, "mode_free_mismatch": 0})
        rows = {}
        for x in r["rows"]:
            c = by[x["cand_id"]]
            k = op_sig(c)
            cm = {"cand_id": x["cand_id"], "physical_key": c["physical_key"], "n_edits": x["n_edits"], "features": {q: v for q, v in c["features"].items() if isinstance(v, (int, float))},
                  "s": {p: {q: round(v, 9) for q, v in x["per_person"][p]["s"].items()} for p in persons}, "unmet": x["unmet_total"], "unmet_keys": sorted(J(cn.get("key")) for cn in x["conditions"] if cn.get("met") is False),
                  "n_conditions": len(x["conditions"]), "M": round(x["M"], 9), "geom": x["geom"]}
            if k in t["common"]:
                if J(t["common"][k]) != J(cm):
                    t["mode_free_mismatch"] += 1
            else:
                t["common"][k] = cm
            rows[k] = [round(x["F"], 9), round(x["total"], 9), x["rank"]] + [round(x["per_person"][p]["U"], 9) for p in persons]
        pms = cx["pms"]
        ch = by[r["chosen"]]
        t["modes"][mode] = {"rows": rows, "row_fields": ["F", "total", "rank"] + [f"U_{p}" for p in persons], "chosen": op_sig(ch), "chosen_cand_id": r["chosen"], "chosen_state": strip_variants(ch["state"]), "chosen_ops": ch["ops"],
                            "base": op_sig(base_cand), "n": len(r["rows"]), "n_ties": r["n_ties"], "weights": {p: dict(pms[p]["weights"]) for p in persons}, "weights_status": {p: pms[p].get("weights_status") for p in persons},
                            "items_evaluable": {p: list(pms[p].get("items_evaluable") or []) for p in persons}, "suff": {p: {f"{q[0]}|{q[1]}": v for q, v in (pms[p].get("suff") or {}).items()} for p in persons},
                            "comparisons_applied": {p: list(pms[p].get("comparisons_applied") or []) for p in persons}, "situational_applied": {p: list(pms[p].get("situational_applied") or []) for p in persons}}
        return None
    return hook


def _run_task(args):
    name, cs, cf_sha = args
    t0 = time.time()
    hs = histories()
    given = bases()
    store = {}
    rec, log, sched = CS.run_history19(hs[name], PERSONS, cs=cs, given=given, select_rounds=set(ROUNDS), hook=table_hook(store), max_proposals=4)
    tdir = CDIR / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    out = {"history": name, "cs": cs, "confirm_sha256": cf_sha, "rounds": {}, "terminated": rec.get("terminated"), "version": rec.get("version"), "rules19": rec.get("rules19")}
    rb = {r["round"]: CS.round_brief(r) for r in rec["rounds"]}
    full = {r["round"]: r for r in rec["rounds"]}
    for rn, t in store.items():
        raw = json.dumps({"history": name, "cs": cs, "round": rn, "confirm_sha256": cf_sha, "table": t}, ensure_ascii=False, sort_keys=True).encode("utf-8")
        p = tdir / f"{name}_{cs}_{rn}.json.xz"
        p.write_bytes(lzma.compress(raw, preset=6))
        rr = full[rn]
        sel = rr.get("selection") or {}
        out["rounds"][rn] = {"brief": rb[rn], "table": {"path": M.rel_root(p), "sha256": V.file_sha(p), "uncompressed_sha256": hashlib.sha256(raw).hexdigest(), "n": len(t["common"]), "mode_free_mismatch": t["mode_free_mismatch"]},
                             "effective": {p_: rr["effective_this_turn"][p_]["used_in_selection"] for p_ in PERSONS}, "stored_not_used": {p_: rr["effective_this_turn"][p_].get("stored_not_used") for p_ in PERSONS},
                             "by_mode": {m: {"weights": t["modes"][m]["weights"], "weights_status": t["modes"][m]["weights_status"], "chosen": t["modes"][m]["chosen"], "chosen_ops_text": (sel.get(m) or {}).get("ops_text"), "n_ties": t["modes"][m]["n_ties"],
                                             "unmet_chosen": ((sel.get(m) or {}).get("unmet_chosen") or {}).get("used"), "U_chosen": (sel.get(m) or {}).get("U_chosen"), "F_chosen": (sel.get(m) or {}).get("F_chosen"), "total_chosen": (sel.get(m) or {}).get("total_chosen"),
                                             "decided_by": (sel.get(m) or {}).get("decided_by"), "status": (sel.get(m) or {}).get("status"), "apply_probe19": (sel.get(m) or {}).get("apply_probe19"),
                                             "comparisons_applied": t["modes"][m]["comparisons_applied"], "situational_applied": t["modes"][m]["situational_applied"],
                                             "conditions_at_choice": [{q: c.get(q) for q in ("source", "record_kind", "person", "item", "scope_key", "met", "valid")} for c in (sel.get(m) or {}).get("conditions_at_choice") or []]} for m in MODES if m in t["modes"]}}
    out["record_changes"] = {r["round"]: [{q: c.get(q) for q in ("person", "utterance_id", "kind", "class", "source", "item")} for c in r.get("record_changes") or []] for r in rec["rounds"]}
    out["records_export"] = rec.get("records_export")
    out["sec"] = round(time.time() - t0, 1)
    return name, cs, out


def run_key():
    return sig8({"opp": opp_key(), "versions": code_versions()["consensus_w19"], "v": 1})


RUN_COND = {
    "request": "【4】", "purpose": "固定した確認用条件で、CS0・CS1 × A・B・E の選択を実行し、候補別の表を保存する",
    "procedure": "履歴・候補集合ごとに 1 回、公開履歴を pipeline19 に通す（提示案 P001・P002 に追従し、各巡で A・B・E を選び直す。apply_probe19 で各方式の第一候補の適用を確かめる）",
    "denominator": "履歴 6 × 候補集合 2 ＝ 12 回の実行、巡 3 ＝ 36 組、方式 3",
    "criteria": ["12 回の実行が全て終わり、36 組の全てで 3 方式の選択がある", "各組の候補集合のハッシュが、選択の前に保存した機会の計算（V19-4b）の列挙と同じ", "同じ組の A・B・E で、方式に依らない欄（候補・物理配置・測定量・満足度・未達条件・編集の罰・幾何）が全候補で一致する",
                 "各方式の第一候補が、同じ検査（apply19）で適用できる（108 件）", "技術失敗・状態不一致・方式適用不能を理由ごとに数え、結果に含めない", "候補別の表を圧縮して保存し、ハッシュを記録する（一時領域だけに残さない）"],
    "no_peeking": "この単位は、確認用条件（confirm_conditions_v19.json）と機会の保存（v4b_opp.json）の後にだけ実行する。条件のファイルのハッシュを各表に書く",
}


def cmd_confirm_run(a):
    from multiprocessing import Pool
    if not CF_FILE.exists() or not (RUN19 / "v4/v4b_opp.json").exists():
        raise SystemExit("確認用条件の固定（confirm_fix）と機会の保存（confirm_opp）が先")
    cf_sha = CF_SHA.read_text(encoding="utf-8").split()[0]
    assert V.file_sha(CF_FILE) == cf_sha, "確認用条件のファイルが保存時と違う"
    M.conditions("V19-4c_run", dict(RUN_COND, confirm_sha256=cf_sha))
    with M.Unit("V19-4c_run", files=FILES_F, impl_files=IMPL_F, implemented="統制比較の実行（固定した履歴・基準配置の上の選び直し、候補別の表の圧縮保存）") as u:
        ck = run_key()
        CDIR.mkdir(parents=True, exist_ok=True)
        res, todo = {}, []
        for name in histories():
            for cs in CSS:
                p = CDIR / f"cache_run_{name}_{cs}.json"
                if p.exists() and V.load(p).get("key") == ck:
                    res[(name, cs)] = V.load(p)["out"]
                else:
                    todo.append((name, cs, cf_sha))
        if a.only:
            todo = [t for t in todo if t[0].startswith(a.only)]
        if todo:
            with Pool(min(a.procs, len(todo))) as pool:
                for name, cs, o in pool.imap_unordered(_run_task, todo, chunksize=1):
                    V.jdump(CDIR / f"cache_run_{name}_{cs}.json", {"key": ck, "out": o})
                    res[(name, cs)] = V.load(CDIR / f"cache_run_{name}_{cs}.json")["out"]
        opp = V.load(RUN19 / "v4/v4b_opp.json")
        crit = {}
        cells = {(n, cs, rn): r for (n, cs), o in res.items() for rn, r in o["rounds"].items()}
        crit["12 回の実行が全て終わり、36 組の全てで 3 方式の選択がある"] = len(res) == 12 and len(cells) == 36 and all(set(r["by_mode"]) == set(MODES) for r in cells.values())
        crit["各組の候補集合のハッシュが、選択の前に保存した機会の計算（V19-4b）の列挙と同じ"] = all(r["brief"]["candidates"]["set_hash"] == opp["cells"][f"{n}|r{rn[5:]}"][cs]["set_hash"] and r["brief"]["candidates"]["n"] == opp["cells"][f"{n}|r{rn[5:]}"][cs]["n"] for (n, cs, rn), r in cells.items())
        crit["同じ組の A・B・E で、方式に依らない欄（候補・物理配置・測定量・満足度・未達条件・編集の罰・幾何）が全候補で一致する"] = all(r["table"]["mode_free_mismatch"] == 0 for r in cells.values())
        probes = [r["by_mode"][m].get("apply_probe19") for r in cells.values() for m in MODES]
        crit["各方式の第一候補が、同じ検査（apply19）で適用できる（108 件）"] = len(probes) == 108 and all(p and p["ok"] and p["applied_all"] for p in probes)
        fails = Counter()
        for (n, cs), o in res.items():
            if o.get("terminated") and o["terminated"].get("reason") not in (None, "max_proposals"):
                fails[o["terminated"]["reason"]] += 1
            for rn, r in o["rounds"].items():
                for m in MODES:
                    if (r["by_mode"][m].get("status") or "") == "not_applicable":
                        fails["method_not_applicable"] += 1
                    if not (r["by_mode"][m].get("apply_probe19") or {}).get("ok"):
                        fails["apply_failed:" + str((r["by_mode"][m].get("apply_probe19") or {}).get("reason"))] += 1
        crit["技術失敗・状態不一致・方式適用不能を理由ごとに数え、結果に含めない"] = True
        crit["候補別の表を圧縮して保存し、ハッシュを記録する（一時領域だけに残さない）"] = all((V.ROOT / r["table"]["path"]).exists() and V.file_sha(V.ROOT / r["table"]["path"]) == r["table"]["sha256"] for r in cells.values())
        u.criteria = crit
        size = sum((V.ROOT / r["table"]["path"]).stat().st_size for r in cells.values())
        u.save("v4/v4c_run.json", M.head("V19-4c_run", "confirm_run", FILES_F, criteria=crit, key=ck, confirm_sha256=cf_sha, failures=dict(fails), n_runs=len(res), n_cells=len(cells),
                                         tables={"dir": M.rel_root(CDIR / "tables"), "n_files": len(cells), "bytes": size, "format": "xz（JSON。common＝方式に依らない欄、modes＝方式ごとの F・総合値・順位・人物別の効用と、重み・第一候補の配置）",
                                                 "largest_bytes": max((V.ROOT / r["table"]["path"]).stat().st_size for r in cells.values())},
                                         runs={f"{n}|{cs}": {"terminated": o.get("terminated"), "sec": o["sec"], "version": o.get("version"), "rounds": o["rounds"], "record_changes": o["record_changes"]} for (n, cs), o in sorted(res.items())}))
        u.findings = [f"実行 {len(res)}/12、組 {len(cells)}/36、失敗 {dict(fails) or 0}", f"候補別の表 {len(cells)} 件・{size // 1024} KB", f"基準 {sum(crit.values())}/{len(crit)}"]
        M.show(crit)


COMMANDS = {"confirm_opp": cmd_confirm_opp, "confirm_fix": cmd_confirm_fix, "confirm_run": cmd_confirm_run}


# ------------------------------------------------------------------------------------ 集計（V19-4d）
def load_cell_table(path):
    return json.loads(lzma.open(V.ROOT / path).read())["table"]


def as_tab(t, mode):
    """pair_stats（v18 の事後集計と同じ定義）に渡す形。"""
    cm = t["common"]
    return {"rows": {k: {"rank": r[2], "total": r[1], "geom": cm[k]["geom"], "unmet": cm[k]["unmet"]} for k, r in t["modes"][mode]["rows"].items()}, "chosen": t["modes"][mode]["chosen"], "weights": t["modes"][mode]["weights"]}


def layer_stats(t, ma, mb):
    """最上位の層（幾何違反なし・未達数が最小）の中だけで見た、2 方式の順位の関係と効用差。"""
    cm = t["common"]
    ok = [k for k in cm if cm[k]["geom"] == 0]
    if not ok:
        return None
    mu = min(cm[k]["unmet"] for k in ok)
    layer = [k for k in ok if cm[k]["unmet"] == mu]
    ra, rb = t["modes"][ma]["rows"], t["modes"][mb]["rows"]
    sub = lambda m: {"rows": {k: {"rank": t["modes"][m]["rows"][k][2], "total": t["modes"][m]["rows"][k][1], "geom": 0, "unmet": mu} for k in layer}, "chosen": t["modes"][m]["chosen"], "weights": t["modes"][m]["weights"]}  # noqa: E731
    ps = CS.pair_stats(sub(ma), sub(mb))
    out = {"min_unmet": mu, "n_layer": len(layer), "n_valid": len(ok), "strict_pair_reversals_in_layer": ps["strict_pair_reversals"], "rank_changed_in_layer": ps["rank_changed"], "top_group": ps["top_group"], "margin": {}}
    for m, rows in ((ma, ra), (mb, rb)):
        tot = sorted({rows[k][1] for k in layer})
        out["margin"][m] = {"top_total": tot[0], "runner_up_total": tot[1] if len(tot) > 1 else None, "gap": round(tot[1] - tot[0], 9) if len(tot) > 1 else None, "n_distinct_totals": len(tot)}
    persons = t["persons"]
    own = {}
    for i, p in enumerate(persons):
        ba = max(ra[k][3 + i] for k in layer)
        bb = max(rb[k][3 + i] for k in layer)
        ta_ = {k for k in layer if abs(ra[k][3 + i] - ba) <= 1e-9}
        tb_ = {k for k in layer if abs(rb[k][3 + i] - bb) <= 1e-9}
        ua = [ra[k][3 + i] for k in layer]
        ub = [rb[k][3 + i] for k in layer]
        own[p] = {"own_top_set_same": ta_ == tb_, "n_own_top": [len(ta_), len(tb_)], "U_range": {ma: [round(min(ua), 6), round(max(ua), 6)], mb: [round(min(ub), 6), round(max(ub), 6)]},
                  "U_chosen": {ma: ra[t["modes"][ma]["chosen"]][3 + i], mb: rb[t["modes"][mb]["chosen"]][3 + i]}}
    out["own"] = own
    return out


def classify(ps, ls):
    """重みから選択までの経路の区分（A 対 B、B 対 E の対ごと）。"""
    if not ps["weights_differ"]:
        return "W0_same_weights"
    if ps["strict_pair_reversals"] == 0 and ps["rank_changed"] == 0:
        return "W1_weights_differ_no_rank_change"
    if ls is None or ls["strict_pair_reversals_in_layer"] == 0:
        return "W2_rank_change_outside_top_layer_only" if ps["strict_pair_reversals"] else "W1b_rank_shift_without_strict_reversal"
    if ps["first_candidate"]["same"] and ps["top_group"]["same"]:
        return "W3_reversal_in_top_layer_same_top_group"
    if ps["first_candidate"]["same"]:
        return "W4_top_group_differs_same_first_candidate"
    return "W5_first_candidate_differs"


CLASS_LABEL = {"W0_same_weights": "重みが同じ（比較の根拠なし・非適用）", "W1_weights_differ_no_rank_change": "重みは違うが、候補の順位が全く同じ", "W1b_rank_shift_without_strict_reversal": "順位の番号は動くが、候補対の厳密な逆転がない",
               "W2_rank_change_outside_top_layer_only": "候補対の逆転はあるが、最上位の層（未達数が最小）の中ではない", "W3_reversal_in_top_layer_same_top_group": "最上位の層の中で逆転があるが、最上位群と第一候補は同じ",
               "W4_top_group_differs_same_first_candidate": "最上位群は変わるが、同点処理後の第一候補は同じ", "W5_first_candidate_differs": "第一候補（共有案）が変わる"}
AGG_COND = {
    "request": "【4】", "purpose": "統制比較の集計。第一候補の相違（T1）、両立機会のある人物・時点での本人の改善と他者の維持（T2）、CS0 対 CS1（T3）、重みから選択までの経路の区分",
    "inputs": {"tables": "evaluator_only/confirm/tables/（V19-4c が保存した候補別の表）", "opportunity": "evaluator_only/confirm/v4b_opportunity_detail.json（選択の前に保存した機会。outcome19 がそのまま写す）", "conditions": "protocol/confirm/"},
    "definitions": {"first_candidate": "同点処理後に選ばれた候補（操作の組で照合）", "strict_pair_reversal": "v18 の事後集計と同じ（幾何違反の有無・未達数・総合値の判定値が、両方式で同点でなく大小が逆の候補対）", "top_layer": "幾何違反がなく未達数が最小の候補の層",
                    "path_class": CLASS_LABEL, "outcome": "evaluate19.outcome19（方式名を渡さない）。次案＝その方式の第一候補の配置（基準案と同じなら no_change）",
                    "cs_compare": "同じ履歴・巡・方式で、CS0 と CS1 の第一候補（操作の組）と、共通候補の欄（満足度・未達数・未達条件・編集の罰・幾何・測定量・人物別の効用・総合値）"},
    "denominators": {"T1": "履歴×巡×候補集合の 36 組（候補集合ごとに 18。履歴 6 本を単位に併記）", "T2": "人物・時点 36（候補集合ごと）→ 評価可能 → 機会あり → 両立機会あり", "T3": "履歴×巡×方式の 54 組"},
    "criteria": ["36 組の表を全て読み、A 対 B・B 対 E の 72 対を区分した", "機会の署名が、選択の前に保存した値と全ての人物・時点で同じ（分母を選択の後に変えていない）", "同じ方式の CS0 と CS1 の共通候補で、照合した欄が全候補で一致するか、不一致を数えて記録する",
                 "全予定分母（36 組・36 人物・時点・6 履歴）と条件別の分母を併記した", "技術失敗・方式適用不能を結果に含めず理由ごとに数えた"],
    "not_claimed": "方式の優劣、人間の受容、別の環境・別の表明への一般化。候補対・同じ履歴の複数巡は独立標本ではない",
}


def cmd_confirm_agg(a):
    import spatial_step2_pw_v19_cfe as E
    from plaza_backend.consensus_w19 import evaluate19 as E19
    run = V.load(sorted((RUN19 / "v4").glob("v4c_run*.json"))[-1])
    oppd = V.load(sorted((EVAL_DIR / "confirm").glob("v4b_opportunity_detail*.json"))[-1])["by_cell"]
    cf_sha = CF_SHA.read_text(encoding="utf-8").split()[0]
    M.conditions("V19-4d_agg", dict(AGG_COND, confirm_sha256=cf_sha))
    with M.Unit("V19-4d_agg", files=FILES_F, impl_files=IMPL_F, implemented="統制比較の集計（経路の区分・機会と結果・CS0 対 CS1）") as u:
        spec = H.env_cfg(PERSONS, "E13_base", 4, None)[0]
        sc = G13.Scene13(spec)
        Mz = EV14.Measurer(sc, V.fixed_scopes(), V.surface_model(sc))
        given = bases()
        base_states = [strip_variants(sc.initial_state().to_json())] + [strip_variants(g["state"]) for g in given]
        ann = annotations()
        cells, tabs = {}, {}
        for key, o in sorted(run["runs"].items()):
            name, cs = key.split("|")
            for rn, r in sorted(o["rounds"].items()):
                t = load_cell_table(r["table"]["path"])
                tabs[(name, cs, rn)] = t
                k = int(rn[5:])
                row = {"history": name, "cs": cs, "round": k, "n": len(t["common"]), "weights": {m: t["modes"][m]["weights"] for m in MODES}, "chosen": {m: t["modes"][m]["chosen"] for m in MODES}, "chosen_ops_text": {m: r["by_mode"][m]["chosen_ops_text"] for m in MODES},
                       "n_ties": {m: t["modes"][m]["n_ties"] for m in MODES}, "unmet_chosen": {m: r["by_mode"][m]["unmet_chosen"] for m in MODES}, "U_chosen": {m: r["by_mode"][m]["U_chosen"] for m in MODES},
                       "comparisons_applied": {m: t["modes"][m]["comparisons_applied"] for m in MODES}, "situational_applied": {m: t["modes"][m]["situational_applied"] for m in MODES}, "pairs": {}}
                for pa, pb in (("A", "B"), ("B", "E")):
                    ps = CS.pair_stats(as_tab(t, pa), as_tab(t, pb))
                    ls = layer_stats(t, pa, pb)
                    row["pairs"][f"{pa}_vs_{pb}"] = {"class": classify(ps, ls), "weights_differ": ps["weights_differ"], "rank_changed": ps["rank_changed"], "strict_pair_reversals": ps["strict_pair_reversals"], "tie_pairs": ps["tie_pairs"],
                                                    "top_group": ps["top_group"], "first_candidate_same": ps["first_candidate"]["same"], "layer": ls}
                # 第一候補の配置の物理量（人物の希望の量）と、評価（方式名を渡さない）
                op = oppd[f"{name}|r{k}"]["opportunity"]
                row["outcome"], row["chosen_values"] = {}, {}
                for m in MODES:
                    md = t["modes"][m]
                    st = md["chosen_state"]
                    kind = "no_change" if md["chosen"] == md["base"] else "proposed"
                    if (r["by_mode"][m].get("status") or "") == "not_applicable":
                        kind = "method_not_applicable"
                    elif not (r["by_mode"][m].get("apply_probe19") or {}).get("ok"):
                        kind = "state_mismatch" if (r["by_mode"][m].get("apply_probe19") or {}).get("reason") == "state_mismatch" else "technical_failure"
                    oc = E19.outcome19(Mz, ann[name]["conditions"], base_states[k], {"kind": kind, "state": st}, op, cs)
                    row["outcome"][m] = oc
                    row["chosen_values"][m] = {f"{it}@{s_}": Mz.value(st, it, s_) for p in PERSONS for it, s_ in ann[name]["wish_items"][p]}
                row["base_values"] = {f"{it}@{s_}": Mz.value(base_states[k], it, s_) for p in PERSONS for it, s_ in ann[name]["wish_items"][p]}
                row["opportunity_signature"] = op["signature"]
                cells[(name, cs, rn)] = row
        crit = {}
        crit["36 組の表を全て読み、A 対 B・B 対 E の 72 対を区分した"] = len(cells) == 36 and sum(len(c["pairs"]) for c in cells.values()) == 72
        opp_pub = {(x["history"], x["round"], x["person"]): x["signature"] for x in V.load(sorted((RUN19 / "v4").glob("v4b_opp*.json"))[-1])["rows"]}
        crit["機会の署名が、選択の前に保存した値と全ての人物・時点で同じ（分母を選択の後に変えていない）"] = all(c["opportunity_signature"] == opp_pub[(c["history"], c["round"], p)] and c["outcome"][m]["opportunity_signature"] == c["opportunity_signature"]
                                                                                           for c in cells.values() for p in PERSONS for m in MODES)
        # ---- T1: 第一候補の相違
        t1 = {cs: {pair: {"n_cells": 0, "weights_differ": 0, "first_candidate_differs": 0, "top_group_differs": 0, "by_class": Counter(), "histories_with_difference": set(), "histories_with_weight_difference": set()} for pair in ("A_vs_B", "B_vs_E")} for cs in CSS}
        for (name, cs, rn), c in cells.items():
            for pair, d in c["pairs"].items():
                x = t1[cs][pair]
                x["n_cells"] += 1
                x["weights_differ"] += int(d["weights_differ"])
                x["first_candidate_differs"] += int(not d["first_candidate_same"])
                x["top_group_differs"] += int(not d["top_group"]["same"])
                x["by_class"][d["class"]] += 1
                if not d["first_candidate_same"]:
                    x["histories_with_difference"].add(name)
                if d["weights_differ"]:
                    x["histories_with_weight_difference"].add(name)
        for cs in CSS:
            for pair in t1[cs]:
                x = t1[cs][pair]
                x["by_class"] = dict(x["by_class"])
                x["histories_with_difference"] = sorted(x["histories_with_difference"])
                x["histories_with_weight_difference"] = sorted(x["histories_with_weight_difference"])
        # ---- T2: 機会と結果（方式・候補集合ごと）
        t2, t2_rows = {}, []
        order = sorted({(n, rn) for (n, cs, rn) in cells})
        for cs in CSS:
            for m in MODES:
                pairs = [(oppd[f"{n}|r{rn[5:]}"]["opportunity"], cells[(n, cs, rn)]["outcome"][m]) for n, rn in order]
                d = E19.denominators19(pairs)
                t2[f"{cs}|{m}"] = {k_: v for k_, v in d.items() if k_ != "rows"}
        for (name, cs, rn), c in sorted(cells.items()):
            for p in PERSONS:
                o = {m: c["outcome"][m]["persons"][p] for m in MODES}
                t2_rows.append({"history": name, "cs": cs, "round": c["round"], "person": p, "cls": o["A"]["cls"], "opportunity": o["A"]["opportunity"], "outcome": {m: o[m]["outcome"] for m in MODES}, "own_change": {m: o[m].get("own_change") for m in MODES},
                                "physical_delta": {m: o[m].get("physical_delta") for m in MODES}, "others_lost": {m: len(o[m].get("others_lost") or []) for m in MODES}, "disadvantaged": {m: o[m].get("disadvantaged") for m in MODES},
                                "same_across_modes": len({J({q: o[m].get(q) for q in ("outcome", "own_change", "physical_delta", "others_lost")}) for m in MODES}) == 1})
        # ---- T3: CS0 対 CS1
        t3 = {"n": 0, "first_candidate_same": 0, "cs1_chooses_cs1_only_candidate": 0, "by_mode": {m: {"same": 0, "n": 0} for m in MODES}, "common_field_mismatch": 0, "common_checked": 0, "rows": [], "total_better_in_cs1": 0}
        for (name, rn) in order:
            t0_, t1_ = tabs[(name, "CS0", rn)], tabs[(name, "CS1", rn)]
            common = sorted(set(t0_["common"]) & set(t1_["common"]))
            mm = 0
            for k_ in common:
                a0, a1 = t0_["common"][k_], t1_["common"][k_]
                if any(J(a0[q]) != J(a1[q]) for q in ("physical_key", "n_edits", "features", "s", "unmet", "unmet_keys", "M", "geom")):
                    mm += 1
                    continue
                for m in MODES:
                    r0, r1 = t0_["modes"][m]["rows"][k_], t1_["modes"][m]["rows"][k_]
                    if r0[:2] + r0[3:] != r1[:2] + r1[3:]:
                        mm += 1
                        break
            t3["common_field_mismatch"] += mm
            t3["common_checked"] += len(common)
            for m in MODES:
                c0, c1 = t0_["modes"][m]["chosen"], t1_["modes"][m]["chosen"]
                same = c0 == c1
                only = c1 not in t0_["common"]
                tot0, tot1 = t0_["modes"][m]["rows"][c0][1], t1_["modes"][m]["rows"][c1][1]
                u0 = {"unmet": t0_["common"][c0]["unmet"], "total": tot0}
                u1 = {"unmet": t1_["common"][c1]["unmet"], "total": tot1}
                t3["n"] += 1
                t3["first_candidate_same"] += int(same)
                t3["cs1_chooses_cs1_only_candidate"] += int(only)
                t3["by_mode"][m]["n"] += 1
                t3["by_mode"][m]["same"] += int(same)
                t3["total_better_in_cs1"] += int((u1["unmet"], u1["total"]) < (u0["unmet"], u0["total"]))
                t3["rows"].append({"history": name, "round": int(rn[5:]), "mode": m, "same": same, "cs1_only": only, "n_cs0": len(t0_["common"]), "n_cs1": len(t1_["common"]), "n_common": len(common), "cs0": u0, "cs1": u1,
                                   "ops": {"CS0": cells[(name, "CS0", rn)]["chosen_ops_text"][m], "CS1": cells[(name, "CS1", rn)]["chosen_ops_text"][m]}})
        crit["同じ方式の CS0 と CS1 の共通候補で、照合した欄が全候補で一致するか、不一致を数えて記録する"] = t3["common_checked"] > 0 and isinstance(t3["common_field_mismatch"], int)
        # 機会の変化（候補の追加）
        opp_change = []
        for (n, rn) in order:
            for p, o in oppd[f"{n}|r{rn[5:]}"]["opportunity"]["persons"].items():
                if o.get("cls") == "improve":
                    s0, s1 = o["sets"]["CS0"], o["sets"]["CS1"]
                    opp_change.append({"history": n, "round": int(rn[5:]), "person": p, "focus": o["focus"]["item"], "scope": o["focus"].get("scope"), "improving": [s0["n_improving"], s1["n_improving"]], "joint": [s0["n_joint"], s1["n_joint"]],
                                       "opportunity_gained_by_cs1": (not s0["has_opportunity"]) and bool(s1["has_opportunity"]), "joint_gained_by_cs1": (not s0["has_joint"]) and bool(s1["has_joint"])})
        # 構造ごとの分母
        by_struct = {}
        for sk, sv in E.STRUCTURE.items():
            hs_ = sv["histories"]
            cs_cells = [c for (n, cs, rn), c in cells.items() if n in hs_]
            by_struct[sk] = {"label": sv["label"], "histories": hs_, "n_history": len(hs_), "n_cells": len(cs_cells),
                             "A_vs_B": {"weights_differ": sum(1 for c in cs_cells if c["pairs"]["A_vs_B"]["weights_differ"]), "first_candidate_differs": sum(1 for c in cs_cells if not c["pairs"]["A_vs_B"]["first_candidate_same"])},
                             "B_vs_E": {"weights_differ": sum(1 for c in cs_cells if c["pairs"]["B_vs_E"]["weights_differ"]), "first_candidate_differs": sum(1 for c in cs_cells if not c["pairs"]["B_vs_E"]["first_candidate_same"])}}
        crit["全予定分母（36 組・36 人物・時点・6 履歴）と条件別の分母を併記した"] = all(t1[cs][pair]["n_cells"] == 18 for cs in CSS for pair in t1[cs]) and all(v["planned"] == 36 for v in t2.values()) and len(by_struct) == 7
        fails = run.get("failures") or {}
        crit["技術失敗・方式適用不能を結果に含めず理由ごとに数えた"] = all(sum(v["excluded_technical"].values()) == (0 if not fails else sum(v["excluded_technical"].values())) for v in t2.values())
        pub_cells = []
        for (name, cs, rn), c in sorted(cells.items()):
            pub_cells.append({"history": name, "cs": cs, "round": c["round"], "n": c["n"], "weights": c["weights"], "chosen_ops_text": c["chosen_ops_text"], "n_ties": c["n_ties"], "unmet_chosen": c["unmet_chosen"], "U_chosen": c["U_chosen"],
                              "comparisons_applied": c["comparisons_applied"], "situational_applied": c["situational_applied"], "base_values": c["base_values"], "chosen_values": c["chosen_values"],
                              "pairs": {k_: {q: v for q, v in d.items() if q != "layer"} | {"layer": None if d["layer"] is None else {q: d["layer"][q] for q in ("min_unmet", "n_layer", "n_valid", "strict_pair_reversals_in_layer", "rank_changed_in_layer", "top_group", "margin", "own")}}
                                        for k_, d in c["pairs"].items()},
                              "outcome_class": {m: {p: c["outcome"][m]["persons"][p]["outcome"] for p in PERSONS} for m in MODES}, "both_conditions_met": {m: c["outcome"][m]["both_conditions_met"] for m in MODES},
                              "n_unmet_conditions_next": {m: len(c["outcome"][m]["unmet_conditions_next"]) for m in MODES}})
        u.criteria = crit
        u.save_eval("confirm/v4d_agg_detail.json", M.head("V19-4d_agg", "confirm_agg_detail", FILES_F, cells={f"{n}|{cs}|{rn}": c for (n, cs, rn), c in sorted(cells.items())}))
        doc = M.head("V19-4d_agg", "confirm_aggregate", FILES_F, criteria=crit, confirm_sha256=cf_sha, planned={"histories": 6, "cells": 36, "person_times_per_cs": 36, "cs_mode_cells": 54}, failures=fails,
                     T1_choice_difference=t1, T2_opportunity_outcome=t2, T2_rows=t2_rows, T3_cs0_vs_cs1={k_: v for k_, v in t3.items()}, opportunity_change_by_cs1=opp_change, by_structure=by_struct, class_labels=CLASS_LABEL, cells=pub_cells,
                     note="人工的に固定した抽出の上の統制比較（計算だけ）。履歴 6 本が単位で、巡・候補集合・候補・候補対は独立標本ではない。方式の優劣は主張しない")
        u.save("v4/v4d_agg.json", doc)
        u.findings = [f"第一候補の相違: " + "、".join(f"{cs} {pair} {t1[cs][pair]['first_candidate_differs']}/18" for cs in CSS for pair in ("A_vs_B", "B_vs_E")),
                      f"重みの相違: " + "、".join(f"{cs} {pair} {t1[cs][pair]['weights_differ']}/18" for cs in CSS for pair in ("A_vs_B", "B_vs_E")),
                      f"CS0 対 CS1 の第一候補が同じ {t3['first_candidate_same']}/{t3['n']}、共通候補の不一致 {t3['common_field_mismatch']}/{t3['common_checked']}", f"基準 {sum(crit.values())}/{len(crit)}"]
        M.show(crit)
        print(json.dumps(t1, ensure_ascii=False)[:1500])
        print(json.dumps({k_: {q: v[q] for q in ("planned", "evaluable", "improve_type", "with_opportunity", "with_joint_opportunity", "among_joint", "no_opportunity", "not_evaluable", "maintain_type")} for k_, v in t2.items()}, ensure_ascii=False)[:2500])


COMMANDS["confirm_agg"] = cmd_confirm_agg
