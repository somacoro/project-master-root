"""pw-dev-v19: v18 の CS1 の適用失敗の原因と別版の局所確認（依頼【1】。V19-1）、v18 の保全表からの事後集計の再現（V19-1b）。研究 API を使わない。

  cs1apply … V19-1: v18 の現象の再現 → 別版（apply19・config19・pipeline19）での適用 → 切替・共通候補と CS1 固有候補・A/B/E・適用前後・次巡・保存と再開・失敗時の保存・検査を弱めていない対照
  rank     … V19-1b: v18/supplement/evaluator_only/ の保全表から、順位変化・厳密な逆転・同点の成立と解消・最上位群・第一候補を再計算し、保存済みの集計と照合する
固定履歴の 1 巡の選び直し（reselect_fixed_history）と、選択案を実際に適用して次巡へ進める確認（apply_and_advance）は別の欄に保存する。
"""
import copy
import gzip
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
import spatial_step2_pw_v18_cs as C18  # noqa: E402  v18 の履歴・候補の表の取り方（読むだけ）
import spatial_step2_pw_v19 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w11 import env11 as E11  # noqa: E402
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402
from plaza_backend.consensus_w14.keys14 import state_key  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w18 import pipeline18 as PL18  # noqa: E402
from plaza_backend.consensus_w19 import apply19 as A19  # noqa: E402
from plaza_backend.consensus_w19 import config19 as C19  # noqa: E402
from plaza_backend.consensus_w19 import pipeline19 as PL19  # noqa: E402

K, V, KB, H = C18.K, C18.V, C18.KB, C18.H
RUN19, EVAL_DIR = M.RUN19, M.EVAL_DIR
FILES_C = M.FILES + (__file__,)
IMPL_C = ("python-backend/analysis/spatial_step2_pw_v19_cs.py", "python-backend/analysis/spatial_step2_pw_v19_gen.py", "python-backend/plaza_backend/consensus_w19/apply19.py",
          "python-backend/plaza_backend/consensus_w19/config19.py", "python-backend/plaza_backend/consensus_w19/pipeline19.py", "python-backend/plaza_backend/consensus_w19/__init__.py")
MODES = ("A", "B", "E")
J, sig8, op_sig = C18.J, C18.sig8, C18.op_sig
SUPP18 = M.OUT18 / "supplement/evaluator_only"
_EXTRA = {}


def cs1_extra():
    if "x" not in _EXTRA:
        _EXTRA["x"] = C18.cs1_extra()
    return _EXTRA["x"]


def run_history19(script, persons, cs=None, given=(), select_rounds=None, hook=None, apply_mode="B", max_proposals=4, pipeline="v19", sched_version="v19", apply_probe=True, rules19=None, base_spec=None,
                  origin="artificial", ignore_internal_termination=True):
    """固定した公開履歴を pipeline19（または対照の pipeline18）に通す。cs: None/"CS0"/"CS1"、または [(最初の巡, 名前)] の切替の予定。
    sched_version="v12" は列挙の基準状態を返さない旧版の提供者（v19 の適用でも v14 と同じ動作になる対照）。"""
    spec, meta, cfg = H.env_cfg(persons, "E13_base", max_proposals, None)
    if base_spec is not None:
        spec = base_spec
    cfg = dict(cfg, apply_mode=apply_mode)
    env = EN13.PublicEnv13(spec, cfg, name="E13_base")
    plan = [(0, cs or "CS0")] if not isinstance(cs, (list, tuple)) else list(cs)
    log = {}
    sched_rows = []
    for k0, name in plan:
        spec_cs = R13.build_env13(H.R.env()["spec"], "E13_base", cs1_extra())[0] if name == "CS1" else None
        sched_rows.append((k0, name, spec_cs, EN13.provider13(log=log)))
    cls = C19.ScheduledEnv19 if sched_version == "v19" else C12.ScheduledEnv
    sched = cls(env, cfg, sched_rows)
    utts = [{"utterance_id": f"{p}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(script)]
    outs = {f"{p}-{i}": {"evidence": [dict(copy.deepcopy(it), evidence_id=f"ev{j + 1}") for j, it in enumerate(items or [])]} for i, (rn, p, t, items) in enumerate(script) if items is not None}
    inp = R4.build_support_input4(spec, utts, list(given), (), cfg, None, None)
    kw = dict(rules=KB.INT12, raw_outputs=outs, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(), modes=list(MODES), select_rounds=select_rounds, row_hook=hook,
              iprime_version=IP15.IPRIME15_VERSION, output_origin=origin, ignore_internal_termination=ignore_internal_termination)
    if pipeline == "v18":
        rec = PL18.run_support18(inp, **kw)
    else:
        rec = PL19.run_support19(inp, apply_probe19=apply_probe, rules19=rules19, **kw)
    return rec, log, sched


def round_brief(rr):
    """巡の記録の要約（候補数・集合ハッシュ・選択・適用の検査）。"""
    sel = rr.get("selection") or {}
    c = rr.get("candidates") or {}
    meta = c.get("meta") if isinstance(c.get("meta"), dict) else {}
    return {"round": rr["round"], "base": rr.get("base"), "next": rr.get("next"), "terminated": rr.get("terminated"), "adopted_given_proposal": rr.get("adopted_given_proposal"),
            "candidates": {"n": c.get("n"), "set_hash": c.get("set_hash"), "setting": meta.get("setting"), "env_key": meta.get("env_key"), "enum_base19": meta.get("enum_base19")},
            "chosen": {m: {"cand_id": (sel.get(m) or {}).get("chosen"), "ops_text": (sel.get(m) or {}).get("ops_text"), "op_sig": op_sig({"ops": (sel.get(m) or {}).get("ops") or []}), "physical_key": (sel.get(m) or {}).get("chosen_physical_key"), "n_ties": (sel.get(m) or {}).get("n_ties"),
                           "unmet": ((sel.get(m) or {}).get("unmet_chosen") or {}).get("used"), "total": (sel.get(m) or {}).get("total_chosen"), "apply_probe19": (sel.get(m) or {}).get("apply_probe19")} for m in MODES if m in sel},
            "apply_check": rr.get("apply_check"), "applied_all": rr.get("applied_all"), "physical_key_after": rr.get("physical_key_after"), "named_ids": rr.get("named_ids")}


def state_diff(a, b):
    """2 つの配置の物理的な違い（物体の追加・削除・移動と、領域の現在の形の変更）。形の候補（variants）は比べない。"""
    A, B = (x if isinstance(x, dict) else x.to_json() for x in (a, b))
    oa, ob = {o["id"]: o for o in A["objects"]}, {o["id"]: o for o in B["objects"]}
    ra, rb = {r["id"]: r for r in A["regions"]}, {r["id"]: r for r in B["regions"]}
    strip = lambda r: {k: v for k, v in r.items() if k != "variants"}  # noqa: E731
    return {"added": sorted(f"{ob[i]['type']}:{i}" for i in ob if i not in oa), "removed": sorted(f"{oa[i]['type']}:{i}" for i in oa if i not in ob),
            "changed": sorted(i for i in oa if i in ob and J(oa[i]) != J(ob[i])), "regions_changed": sorted(f"{i}:{ra[i].get('variant')}→{rb[i].get('variant')}" for i in ra if i in rb and J(strip(ra[i])) != J(strip(rb[i]))),
            "variants_n": {"before": {i: len(r.get("variants") or []) for i, r in ra.items() if r.get("variants")}, "after": {i: len(r.get("variants") or []) for i, r in rb.items() if r.get("variants")}}}


def _given_of(rec):
    return [{"proposal_id": p["proposal_id"], "state": p["state"], "base_proposal_id": p.get("base_proposal_id")} for p in rec["proposals"] if p["proposal_id"] != "P000"]


# ------------------------------------------------------------------------------------ V19-1 の各区画
def _t_given(args):
    """CS0・方式 B で提示案を作る（v18 と同じ作り方。同じ公開履歴の固定）。"""
    h = C18.histories()["H_dev"]
    rec0, _, _ = run_history19(h["script"], h["persons"], max_proposals=4, pipeline="v18", sched_version="v12")
    return "given", {"given": _given_of(rec0), "rounds": [round_brief(r) for r in rec0["rounds"]]}


def _t_repro18(args):
    """v18 の pipeline と旧版の提供者で、CS1・第 k 巡を選び直す（v18 の実行と同じ組み立て）。"""
    given, k = args
    h = C18.histories()["H_dev"]
    rec, log, _ = run_history19(h["script"], h["persons"], cs="CS1", given=given[:k], select_rounds={k}, max_proposals=4, pipeline="v18", sched_version="v12")
    rr = next(r for r in rec["rounds"] if r["round"] == f"round{k}")
    return f"repro18_r{k}", {"round": round_brief(rr), "rec_terminated": rec.get("terminated"), "provider_log": {b: {kk: v.get(kk) for kk in ("n_valid", "set_hash", "env_key")} for b, v in log.items()},
                             "presented_variants": A19.variants_sig19(given[k - 1]["state"]["regions"]) if k else None}


def _direct_checks(scene, presented, history_states, cands, named, chosen_id):
    """適用の直接の確認（同じ巡の候補で）。共通候補・CS1 固有候補の適用、適用前後の配置・測定値、検査を弱めていない対照。"""
    enum_base = E11.carry_over(presented, scene.spec)
    spec0 = H.env_cfg(["X", "Y"], "E13_base", 4, None)[0]
    base_var = {r["id"]: set(r.get("variants") or {}) for r in spec0["initial"]["regions"]}                 # 基本の候補集合（CS0）の形の候補の名前
    slots0 = {s["id"] for s in spec0.get("slots") or []}

    def kind(c):
        """候補が CS1 固有の要素（基本の候補集合にない形・置き場）を使うか。"""
        for o in c["ops"]:
            if o["op"] == "set_region_variant" and o.get("variant") not in base_var.get(o.get("id"), set()):
                return "cs1_only_shape"
            if o["op"] == "add_object" and o.get("slot") not in slots0:
                return "cs1_only_slot"
        return "common"
    by_kind = {}
    for c in cands:
        if c["n_edits"] >= 1:
            by_kind.setdefault(kind(c), []).append(c)
    out = {"n_by_kind": {k: len(v) for k, v in by_kind.items()}, "samples": []}
    picks = [("chosen", next(c for c in cands if c["cand_id"] == chosen_id))]
    for k, lst in sorted(by_kind.items()):
        lst = sorted(lst, key=lambda c: c["cand_id"])
        picks += [(k, lst[0]), (k, lst[len(lst) // 2]), (k, lst[-1])]
    for label, c in picks:
        st, alog, chk = A19.apply_chosen19(scene, presented, c, history_states, named, enum_base=enum_base)
        row = {"kind": label, "cand_id": c["cand_id"], "ops": op_sig(c), "n_edits": c["n_edits"], "ok": chk["ok"], "reason": chk.get("reason")}
        if st is not None:
            f_after = scene.features(st)
            f_after.pop("_masks", None)
            feat_same = all(abs(float(f_after[kk]) - float(v)) < 1e-9 for kk, v in c["features"].items() if isinstance(v, (int, float)) and kk in f_after)
            row.update(state_key_equal_candidate=chk["state_key"] == chk["state_key_candidate"], physical_key_equal_candidate=chk["physical_key"] == c["physical_key"], features_after_equal_candidate=feat_same,
                       diff=state_diff(presented, st), ids_added=state_diff(presented, st)["added"], layout_key_changed=chk["layout_key"] != chk["base"]["presented_layout_key"])
        out["samples"].append(row)
    # --- 検査を弱めていない対照（全て止まるはず）
    ch = next(c for c in cands if c["cand_id"] == chosen_id)
    neg = {}
    st, _, chk = A19.apply_chosen19(scene, presented, ch, history_states, named, enum_base=None)
    neg["no_enum_base_v14_behaviour"] = {"stopped": st is None, "reason": chk.get("reason")}
    other = next(c for c in cands if c["n_edits"] >= 1 and c["cand_id"] != chosen_id and any(o["op"] == "add_object" for o in c["ops"]))
    wrong_base = SW.State.from_json(other["state"])                      # 別の配置（物体が 1 つ以上違う）を列挙の基準状態と偽る
    st, _, chk = A19.apply_chosen19(scene, presented, ch, history_states, named, enum_base=wrong_base)
    neg["enum_base_other_layout"] = {"stopped": st is None, "reason": chk.get("reason")}
    st, _, chk = A19.apply_chosen19(scene, presented, ch, history_states, named, enum_base=SW.State.from_json(presented) if isinstance(presented, dict) else presented)
    neg["enum_base_with_other_candidate_set_variants"] = {"stopped": st is None, "reason": chk.get("reason")}
    tam = copy.deepcopy(ch)
    tam["state"] = copy.deepcopy(ch["state"])
    mv = next(o for o in tam["state"]["objects"] if o["type"] in ("bench", "tree", "table"))
    mv["x"] = float(mv["x"]) + 0.5                                         # 採点した候補の配置を 0.5 m ずらして偽る
    st, _, chk = A19.apply_chosen19(scene, presented, tam, history_states, named, enum_base=enum_base)
    neg["candidate_state_tampered"] = {"stopped": st is None, "reason": chk.get("reason")}
    stale = dict(ch, env_key="0000000000000000")
    st, _, chk = A19.apply_chosen19(scene, presented, stale, history_states, named, enum_base=enum_base)
    neg["stale_env_key"] = {"stopped": st is None, "reason": chk.get("reason")}
    out["negative_controls"] = neg
    return out


def _t_v19(args):
    """別版での CS1 の選択と適用。variant: advance（提示案 1 つに追従 → 第 1 巡を適用 → 第 2 巡を適用）、reselect_r2（提示案 2 つに追従 → 第 2 巡の選び直し）、mode_A・mode_E（第 1 巡を方式 A・E で適用）、
    switch（CS0 で第 0 巡 → 第 1 巡から CS1。追従なし）、v12sched（列挙の基準状態を返さない旧版の提供者: 失敗時の保存の対照）、resume（保存した記録から第 2 巡だけをやり直す）。"""
    variant, given, extra = args
    h = C18.histories()["H_dev"]
    t0 = time.time()
    cap = {}

    def hook(mode, r, cands, base_cand, ev_use, cx):
        if mode == "B" and cx["round"] == "round1" and variant == "advance":
            cap.update(cands=cands, scene=cx["scene"], named=cx["named_ids"], chosen=r["chosen"])
        return None
    kw = dict(max_proposals=4)
    if variant == "advance":
        rec, log, sched = run_history19(h["script"], h["persons"], cs="CS1", given=given[:1], select_rounds={1, 2}, hook=hook, **kw)
    elif variant == "reselect_r2":
        rec, log, sched = run_history19(h["script"], h["persons"], cs="CS1", given=given[:2], select_rounds={2}, **kw)
    elif variant in ("mode_A", "mode_E"):
        rec, log, sched = run_history19(h["script"], h["persons"], cs="CS1", given=given[:1], select_rounds={1}, apply_mode=variant[-1], **kw)
    elif variant == "switch":
        rec, log, sched = run_history19(h["script"], h["persons"], cs=[(0, "CS0"), (1, "CS1")], given=(), select_rounds=None, **kw)
    elif variant == "v12sched":
        rec, log, sched = run_history19(h["script"], h["persons"], cs="CS1", given=given[:1], select_rounds={1}, sched_version="v12", **kw)
    elif variant == "resume":
        saved = V.load(extra)                                               # 保存した記録（JSON）から、第 1 巡までの提示案を読み直す
        g2 = [g for g in saved["proposals_after_round1"]]
        rec, log, sched = run_history19(h["script"], h["persons"], cs="CS1", given=g2, select_rounds={2}, **kw)
    else:
        raise ValueError(variant)
    out = {"variant": variant, "rounds": [round_brief(r) for r in rec["rounds"]], "terminated": rec.get("terminated"), "n_proposals": len(rec["proposals"]),
           "proposals": [{"proposal_id": p["proposal_id"], "state_key": state_key(SW.State.from_json(p["state"])), "layout_key": A19.layout_key19(p["state"]), "physical_key": CA.physical_key(SW.State.from_json(p["state"])),
                          "variants": A19.variants_sig19(p["state"]["regions"])} for p in rec["proposals"]],
           "sched_log": sched.log, "sec": round(time.time() - t0, 1)}
    out["transitions"] = [dict(state_diff(a["state"], b["state"]), frm=a["proposal_id"], to=b["proposal_id"]) for a, b in zip(rec["proposals"], rec["proposals"][1:])]
    if variant == "advance":
        props = {p["proposal_id"]: p for p in rec["proposals"]}
        out["direct"] = _direct_checks(cap["scene"], props["P001"]["state"], [cap["scene"].initial_state().to_json(), props["P001"]["state"]], cap["cands"], cap["named"], cap["chosen"])   # 記録の proposals は P000 を含まない（P000＝文脈の初期状態）
        out["_proposals_full"] = [{"proposal_id": p["proposal_id"], "state": p["state"], "base_proposal_id": p.get("base_proposal_id")} for p in rec["proposals"] if p["proposal_id"] in ("P001", "P002")]
    return variant, out


CS1_COND = {
    "request": "【1】", "purpose": "v18 の H_dev・CS1・第 1・2 巡で v5_cs.json の candidates.n と set_hash が null になった原因の特定と、検査を弱めない別版の局所確認",
    "inputs": {"history": "v18 の開発用の 2 人の台本 H_dev（spatial_step2_pw_v18_cs.histories。変えない）", "given": "CS0・方式 B で作った提示案（v18 と同じ作り方）", "cs1": "v13 の _cs1_extra（芝生の形 46 と生成したベンチの置き場）",
               "v18_saved": "v18/runs/pw-v18-20261221a/v5/v5_cs.json（候補数 14,184・9,682。選択の欄）"},
    "expected": {
        "repro": "v18 の組み立て（pipeline18・旧版の提供者）で CS1 の第 1・2 巡を選び直すと、採点の後の適用が apply_failed（理由 state_mismatch）で止まる。巡の記録に candidates がない（v5_cs.json の null の原因）",
        "cause": "候補の列挙は、提示済みの基準案に CS1 の形の候補を持たせた写しから行い、適用は CS0 由来の提示案そのものに行う。配置の内容の鍵は領域の形の候補の一覧を含むので、同じ物理配置でも鍵が合わない",
        "fix": "列挙と同じ基準状態に適用し、提示済みの基準案との配置の同一性・形の候補が今の環境と同じことの検査を足す。適用後の内容の鍵と採点した候補の一致の検査は変えない",
        "local": ["CS1 の第 1・2 巡で B の選択案を適用でき、内容の鍵・物理配置の鍵・測定量が採点した候補と一致する", "候補数と集合ハッシュが v18 の採点表・提供者の記録と同じ（14,184・9,682）", "A・B・E の選択案をそれぞれ適用できる",
                  "CS0 から CS1 への切替（第 0 巡は CS0、第 1 巡から CS1）で適用して次巡へ進める", "共通候補と CS1 固有候補（形・置き場）の両方を適用できる", "保存した記録から次巡をやり直すと、中断なしと同じ候補集合・選択になる",
                  "適用が失敗した時に、原因・候補数・集合ハッシュ・選択結果が巡の記録に残る", "検査を弱めていない: 列挙の基準状態なし／別の配置の基準状態／別の候補集合の形の候補／改変した候補の配置／古い環境の鍵は全て止まる"]},
    "denominators": "対照ごとに 1 件。v18 の採点値は変えない。v18 全体の再実行はしない",
    "separation": "reselect_fixed_history＝固定履歴の 1 巡の選び直し（v18 と同じ設計。適用は検査だけ）、apply_and_advance＝選択案を適用して次巡へ進める確認",
}


def cmd_cs1apply(a):
    from multiprocessing import Pool
    M.conditions("V19-1_cs1apply", CS1_COND)
    with M.Unit("V19-1_cs1apply", files=FILES_C, impl_files=IMPL_C, implemented="apply19（基準状態の同一性の検査つきの適用）・config19（列挙の基準状態の記録）・pipeline19（失敗時の候補の記録・各方式の適用の確認）") as u:
        cdir = EVAL_DIR / "cs1apply"
        cdir.mkdir(parents=True, exist_ok=True)
        ck = sig8({"w19": [V.file_sha(HERE.parent / "plaza_backend/consensus_w19" / f) for f in ("apply19.py", "config19.py", "pipeline19.py", "interpret19.py")], "tasks": "v2"})   # 区画の計算の版（区画の関数を変えたら tasks を上げる）

        def cached(name, fn, arg):
            p = cdir / f"cache_{name}.json"
            if p.exists() and V.load(p).get("key") == ck:
                return V.load(p)["out"]
            _, out = fn(arg)
            V.jdump(p, {"key": ck, "out": out})
            return out
        g = cached("given", _t_given, None)
        given = g["given"]
        tasks = [("repro18_r1", _t_repro18, (given, 1)), ("repro18_r2", _t_repro18, (given, 2))] + [(v, _t_v19, (v, given, None)) for v in ("advance", "reselect_r2", "mode_A", "mode_E", "switch", "v12sched")]
        res = {}
        todo = []
        for name, fn, arg in tasks:
            p = cdir / f"cache_{name}.json"
            if p.exists() and V.load(p).get("key") == ck:
                res[name] = V.load(p)["out"]
            else:
                todo.append((name, fn, arg))
        if todo:
            with Pool(min(a.procs, len(todo))) as pool:
                hs = [(name, pool.apply_async(fn, (arg,))) for name, fn, arg in todo]
                for name, hnd in hs:
                    _, out = hnd.get()
                    V.jdump(cdir / f"cache_{name}.json", {"key": ck, "out": out})
                    res[name] = out
        adv = res["advance"]
        saved_p = cdir / "saved_after_round1.json"
        V.jdump(saved_p, {"note": "apply_and_advance の第 1 巡の後の提示案（保存と再開の確認用。P001 は CS0 由来の提示案、P002 は CS1 で適用した案）", "proposals_after_round1": adv["_proposals_full"]})
        res["resume"] = cached("resume", _t_v19, ("resume", given, str(saved_p)))
        v18 = V.load(M.OUT18 / "runs/pw-v18-20261221a/v5/v5_cs.json")["results"]["histories"]["H_dev"]["by_cs_round"]
        rank18 = {c["cs_round"]: c for c in V.load(SUPP18 / "rank_review_2026-12-21.json")["comparisons"] if c["history"] == "H_dev"}
        crit = {}
        r1, r2 = res["repro18_r1"], res["repro18_r2"]
        crit["v18 の組み立てで CS1 の第 1・2 巡が apply_failed（state_mismatch）で止まり、巡の記録に candidates がない（null の原因の再現）"] = all(
            r["round"]["terminated"] == "apply_failed" and (r["round"]["apply_check"] or {}).get("reason") == "state_mismatch" and r["round"]["candidates"]["n"] is None for r in (r1, r2))
        ar = {x["round"]: x for x in adv["rounds"]}
        rs = {x["round"]: x for x in res["reselect_r2"]["rounds"]}
        n18 = {"round1": 14184, "round2": 9682}
        crit["別版で CS1 の第 1 巡（提示案 P001 から）と第 2 巡の選び直し（提示案 P002 から）で B の選択案を適用でき、内容の鍵が採点した候補と一致する"] = (
            ar["round1"]["apply_check"]["ok"] and ar["round1"]["apply_check"]["state_key"] == ar["round1"]["apply_check"]["state_key_candidate"] and rs["round2"]["apply_check"]["ok"]
            and rs["round2"]["apply_check"]["state_key"] == rs["round2"]["apply_check"]["state_key_candidate"])
        crit["候補数が v18 の採点表と同じ（14,184・9,682）で、集合ハッシュが v18 の組み立ての提供者の記録と同じ"] = (
            ar["round1"]["candidates"]["n"] == n18["round1"] and rs["round2"]["candidates"]["n"] == n18["round2"]
            and ar["round1"]["candidates"]["set_hash"] == r1["provider_log"]["P001"]["set_hash"] and rs["round2"]["candidates"]["set_hash"] == r2["provider_log"]["P002"]["set_hash"])
        same_sel = all(ar["round1"]["chosen"][m]["op_sig"] == v18["CS1|round1"]["by_mode"][m]["chosen"] and rs["round2"]["chosen"][m]["op_sig"] == v18["CS1|round2"]["by_mode"][m]["chosen"] for m in MODES)
        crit["各方式の第一候補が v18 の保存した選択（v5_cs.json）と同じ"] = same_sel
        probes = [ar["round1"]["chosen"][m]["apply_probe19"] for m in MODES] + [rs["round2"]["chosen"][m]["apply_probe19"] for m in MODES]
        crit["A・B・E の選択案をそれぞれ適用できる（各方式の第一候補の適用の確認 6 件と、方式 A・E で実際に適用した 2 件）"] = all(p and p["ok"] and p["applied_all"] for p in probes) and all(
            {x["round"]: x for x in res[v]["rounds"]}["round1"]["apply_check"]["ok"] for v in ("mode_A", "mode_E"))
        sw = {x["round"]: x for x in res["switch"]["rounds"]}
        crit["CS0 から CS1 への切替（第 0 巡 CS0 → 第 1 巡から CS1）で、適用して第 2 巡まで進める（設定の記録が CS0→CS1→CS1）"] = (
            [sw[f"round{k}"]["candidates"]["setting"] for k in (0, 1, 2)] == ["CS0", "CS1", "CS1"] and all(sw[f"round{k}"]["apply_check"]["ok"] for k in (0, 1, 2)) and res["switch"]["n_proposals"] == 3
            and sw["round1"]["apply_check"]["base"]["rebased"] is True and sw["round2"]["apply_check"]["base"]["rebased"] is False)
        d = adv["direct"]
        smp = d["samples"]
        crit["共通候補と CS1 固有候補（形・置き場）の両方を適用でき、適用後の内容の鍵・物理配置の鍵・測定量が採点した候補と一致する"] = (
            {"common", "cs1_only_shape", "cs1_only_slot"} <= set(d["n_by_kind"]) and all(s["ok"] and s["state_key_equal_candidate"] and s["physical_key_equal_candidate"] and s["features_after_equal_candidate"] for s in smp))
        crit["適用して次巡へ進める（第 1 巡の適用 → 第 2 巡の列挙・選択・適用）。次案の形の候補は CS1 のもの"] = (
            ar["round2"]["apply_check"] is not None and ar["round2"]["apply_check"]["ok"] and adv["n_proposals"] == 3 and ar["round2"]["apply_check"]["base"]["rebased"] is False)
        rr = {x["round"]: x for x in res["resume"]["rounds"]}["round2"]
        crit["保存した記録から第 2 巡をやり直すと、中断なしと同じ候補集合・各方式の第一候補・適用後の物理配置になる"] = (
            rr["candidates"]["set_hash"] == ar["round2"]["candidates"]["set_hash"] and all(rr["chosen"][m]["ops_text"] == ar["round2"]["chosen"][m]["ops_text"] for m in MODES) and rr["physical_key_after"] == ar["round2"]["physical_key_after"])
        f = {x["round"]: x for x in res["v12sched"]["rounds"]}["round1"]
        crit["適用が失敗した時（列挙の基準状態を返さない旧版の提供者）に、原因・候補数・集合ハッシュ・選択結果が巡の記録に残る"] = (
            f["terminated"] == "apply_failed" and f["apply_check"]["reason"] == "state_mismatch" and f["candidates"]["n"] == n18["round1"] and f["candidates"]["set_hash"] and all(f["chosen"][m]["ops_text"] for m in MODES))
        neg = d["negative_controls"]
        exp_neg = {"no_enum_base_v14_behaviour": "state_mismatch", "enum_base_other_layout": "enum_base_layout_mismatch", "enum_base_with_other_candidate_set_variants": "enum_base_variants_mismatch",
                   "candidate_state_tampered": "state_mismatch", "stale_env_key": "stale_env"}
        crit["検査を弱めていない: 5 つの不一致の対照が全て、期待した理由で止まる"] = all(neg[k]["stopped"] and neg[k]["reason"] == v for k, v in exp_neg.items())
        adv_pub = {k: v for k, v in adv.items() if k not in ("_proposals_full",)}
        out = M.head("V19-1_cs1apply", "cs1_apply_cause_and_fix", FILES_C,
                     cause={"summary": "CS1 の候補の列挙は、提示済みの基準案に CS1 の形の候補（regions[].variants）を持たせた写し（surface10.rebase_state。config12.ScheduledEnv.cand_provider の中）から行う。"
                                       "pipeline14〜18 の適用（apply14）は CS0 由来の提示案そのもの（形の候補は基本の 5 つ）に行う。配置の内容の鍵（keys14.state_key）は領域の variants を含むので、同じ物理配置・同じ物体 ID でも、"
                                       "適用後の鍵と採点した候補の鍵が合わず state_mismatch で止まった。検査は正しく働いており、列挙と適用の基準状態の不一致が原因",
                            "why_round0_ok": "第 0 巡の基準案 P000 は候補集合の spec の初期状態（文脈の作成時に CS1 の spec から作る）なので、形の候補は CS1 のもの。CS0 で作った提示案 P001・P002 に追従した後の巡だけが失敗する",
                            "ids": "環境の鍵（env_key13。候補集合に属する欄を除く）は CS0 と CS1 で同じ。物体 ID・名指し ID・物理配置の鍵は一致していた（違いは領域の形の候補の一覧だけ）",
                            "v18_effect": "v18 の採点表（14,184・9,682 行）と各方式の選択は適用の前に作られており有効。適用後の状態・次巡への移行は起きていない（v18 は 1 巡の選び直しの設計で、次巡は提示案に追従するので、失敗は記録の欠落として現れた）",
                            "variants_presented_vs_enum": {"presented_P001": r1["presented_variants"], "enum_base_round1": ar["round1"]["candidates"]["enum_base19"]}},
                     fix={"apply19": "列挙と同じ基準状態に適用する。提示済みの基準案との配置の鍵（形の候補を除く）の一致、形の候補が今の環境と同じことの検査を足した。適用後の内容の鍵（v14 と同じ定義）と採点した候補の一致の検査はそのまま",
                          "config19": "候補の提供者が、列挙に使った基準状態を返す（記録には鍵・形の候補の署名だけ）", "pipeline19": "適用の失敗・方式の適用不能でも候補数・集合ハッシュ・選択を残す。各方式の第一候補の適用の確認（apply_probe19）",
                          "not_changed": "候補の列挙・採点・選択・同点の規則・state_key の定義・v18 以前のファイル"},
                     criteria=crit, reproduce_v18={"round1": r1, "round2": r2},
                     reselect_fixed_history={"note": "固定履歴の 1 巡の選び直し（v18 と同じ設計）。提示案は CS0・B の案。適用は検査として行い、次巡へは進めない", "round1_from_P001": ar["round1"], "round2_from_P002": rs["round2"],
                                             "mode_A_round1": {x["round"]: x for x in res["mode_A"]["rounds"]}["round1"]["apply_check"], "mode_E_round1": {x["round"]: x for x in res["mode_E"]["rounds"]}["round1"]["apply_check"]},
                     apply_and_advance={"note": "選択案（方式 B）を実際に適用して次巡へ進める確認。第 2 巡の基準案は CS1 で適用した案（CS0・B の提示案 P002 とは別の配置になり得る）", "cs1_from_P001": adv_pub,
                                        "switch_cs0_to_cs1": res["switch"], "resume_round2": res["resume"]},
                     failure_record_control=res["v12sched"],
                     v18_saved={"candidates_in_v5_cs": {k: v18[k]["candidates"] for k in ("CS1|round0", "CS1|round1", "CS1|round2")}, "n_rows_in_rank_review": {k: rank18[k]["n"] for k in rank18 if k.startswith("CS1")}},
                     unverified=["3 人以上・別の履歴での CS1 の適用（H_dev と統制比較の確認用の履歴で使う範囲だけを確かめる）", "CS1 から CS0 へ戻す切替（配置が CS1 の形の候補を持ったまま列挙される。今回の比較では使わない）"])
        u.criteria = crit
        u.save("v1/v1_cs1apply.json", out)
        u.findings = [f"v18 の CS1 第 1・2 巡は apply_failed（state_mismatch）。原因は列挙と適用の基準状態の不一致（形の候補 5 対 51）", f"別版で適用できた。候補数 {ar['round1']['candidates']['n']}・{rs['round2']['candidates']['n']}",
                      f"基準 {sum(crit.values())}/{len(crit)}"]
        u.unverified = out["unverified"]
        M.show(crit)


# ------------------------------------------------------------------------------------ V19-1b: v18 の保全表からの事後集計
def load_table(name):
    p = next(x for x in SUPP18.glob(f"{name}.json.*"))
    raw = (lzma.open if p.suffix == ".xz" else gzip.open)(p).read()
    return json.loads(raw), {"path": M.rel_root(p), "sha256": V.file_sha(p), "uncompressed_sha256": hashlib.sha256(raw).hexdigest()}


def judge_key(row):
    """選択の判定順（幾何違反の有無・未達数・編集罰込みの総合値）。同点処理（tie_key・候補の同一性）の前の値。"""
    return (row["geom"] > 0, row["unmet"], row["total"])


def pair_stats(ta, tb):
    """2 方式（同じ CS・巡・候補集合）の候補別の表から: 順位の違う候補数、厳密な逆転の対の数、同点の成立・解消、最上位群、同点処理後の第一候補。
    候補は操作の組（op_sig）で対応付ける。厳密な逆転＝両方式で判定値が同点でなく、大小が逆の対（順不同で 1 回）。"""
    ra, rb = ta["rows"], tb["rows"]
    keys = sorted(set(ra) & set(rb))
    out = {"n_a": len(ra), "n_b": len(rb), "n_common": len(keys), "same_set": set(ra) == set(rb)}
    out["rank_changed"] = sum(1 for k in keys if ra[k]["rank"] != rb[k]["rank"])
    grp = Counter((judge_key(ra[k]), judge_key(rb[k])) for k in keys)
    # 厳密な逆転: 判定値の組 (a, b) ごとにまとめ、a が小さく b が大きい群の件数の積を足す（Fenwick 木で数える）
    cells = sorted(grp.items())
    bs = sorted({kb for (ka, kb), _ in cells})
    idx = {v: i + 1 for i, v in enumerate(bs)}
    tree = [0] * (len(bs) + 2)

    def add(i, v):
        while i < len(tree):
            tree[i] += v
            i += i & -i

    def pref(i):
        s = 0
        while i > 0:
            s += tree[i]
            i -= i & -i
        return s
    inv, tot_added = 0, 0
    i = 0
    while i < len(cells):
        j = i
        while j < len(cells) and cells[j][0][0] == cells[i][0][0]:
            j += 1
        for (ka, kb), n in cells[i:j]:                       # a が厳密に小さい既存の群のうち、b が厳密に大きいもの
            inv += n * (tot_added - pref(idx[kb]))
        for (ka, kb), n in cells[i:j]:
            add(idx[kb], n)
            tot_added += n
        i = j
    out["strict_pair_reversals"] = inv
    ca, cb = Counter(judge_key(ra[k]) for k in keys), Counter(judge_key(rb[k]) for k in keys)
    pa = sum(n * (n - 1) // 2 for n in ca.values())
    pb = sum(n * (n - 1) // 2 for n in cb.values())
    pab = sum(n * (n - 1) // 2 for n in grp.values())
    out["tie_pairs"] = {"a": pa, "b": pb, "both": pab, "tie_formed_in_b": pb - pab, "tie_resolved_in_b": pa - pab}
    top_a = min(judge_key(ra[k]) for k in keys)
    top_b = min(judge_key(rb[k]) for k in keys)
    ga, gb = {k for k in keys if judge_key(ra[k]) == top_a}, {k for k in keys if judge_key(rb[k]) == top_b}
    out["top_group"] = {"n_a": len(ga), "n_b": len(gb), "n_common": len(ga & gb), "same": ga == gb}
    members = {}
    for k in keys:
        members.setdefault((judge_key(ra[k]), judge_key(rb[k])), []).append(k)
    out["common_tie_groups_with_reordering"] = sum(1 for g in members.values() if len(g) >= 2 and sorted(g, key=lambda k: ra[k]["rank"]) != sorted(g, key=lambda k: rb[k]["rank"]))
    out["order_within_common_top_group_changed"] = sorted(ga & gb, key=lambda k: ra[k]["rank"]) != sorted(ga & gb, key=lambda k: rb[k]["rank"])
    out["first_candidate"] = {"a": ta["chosen"], "b": tb["chosen"], "same": ta["chosen"] == tb["chosen"], "a_rank1": next((k for k in keys if ra[k]["rank"] == 1), None) == ta["chosen"]}
    out["weights_differ"] = J(ta["weights"]) != J(tb["weights"])
    return out


RANK_COND = {
    "request": "【1】（事後集計の再現）", "purpose": "v18 の保全表（supplement/evaluator_only/ の 5 表）から、順位の変化・厳密な候補対の逆転・同点の成立と解消・最上位群・同点処理後の第一候補を再計算する処理を置き、保存済みの集計（rank_review_2026-12-21.json・結果書 §6.3）と照合する",
    "inputs": {"tables": "v18/supplement/evaluator_only/H_*.json.(xz|gz)", "saved": "v18/supplement/evaluator_only/rank_review_2026-12-21.json"},
    "definitions": {"match": "同じ CS・巡の候補を操作の組（op_sig）で対応付ける", "rank_changed": "保存した rank（同点処理後の順位）が 2 方式で違う候補数",
                    "strict_pair_reversal": "判定順（幾何違反の有無・未達数・編集罰込みの総合値〔小数 9 桁〕）で、両方式とも同点でなく大小が逆の候補対（順不同で 1 回）", "tie": "判定値が同じ候補対。成立＝b だけで同点、解消＝a だけで同点",
                    "top_group": "判定値が最小の候補の集合", "first_candidate": "同点処理後に選ばれた候補（保存した chosen）"},
    "denominators": "履歴×CS×巡の 14 組（H_dev は CS0・CS1 の 3 巡、ほか 4 履歴は CS0 の 2 巡）× 方式対 2（A/B・B/E）。候補対・同じ履歴の各巡を独立標本と数えない",
    "expected": ["展開した表の SHA-256 が保存済みの記録と一致する", "14 組の候補数・順位変化の件数・厳密な逆転の有無・最上位群・第一候補が保存済みの集計と一致する", "結果書 §6.3 の表の値（H_dev の 4 行）と一致する"],
    "no_new_selection": "新しい選択の実行はしない（保存した行だけ）。v18 の値は変えない",
}


def cmd_rank(a):
    M.conditions("V19-1b_rank", RANK_COND)
    with M.Unit("V19-1b_rank", files=FILES_C, impl_files=IMPL_C[:1], implemented="保全表からの事後集計の再現処理（load_table・pair_stats）") as u:
        saved = V.load(SUPP18 / "rank_review_2026-12-21.json")
        rows, arch = [], {}
        for name in ("H_dev", "H_nocmp", "H_reverse", "H_thisturn", "H_v17_l4"):
            d, info = load_table(name)
            arch[name] = dict(info, saved_uncompressed_sha256=saved["archives"][next(k for k in saved["archives"] if k.startswith(name + "."))]["uncompressed_sha256"])
            tabs = d["out"]["tables"] if "out" in d else d["tables"]
            for key, tab in tabs.items():
                if tab is None:
                    continue
                row = {"history": name, "cs_round": key, "n": tab["A"]["n"], "chosen": {m: tab[m]["chosen"] for m in MODES}, "n_ties": {m: tab[m]["n_ties"] for m in MODES},
                       "A_vs_B": pair_stats(tab["A"], tab["B"]), "B_vs_E": pair_stats(tab["B"], tab["E"])}
                rows.append(row)
            del d
        by = {(r["history"], r["cs_round"]): r for r in rows}
        sv = {(c["history"], c["cs_round"]): c for c in saved["comparisons"]}
        crit = {}
        crit["展開した 5 表の SHA-256 が保存済みの記録と一致する"] = all(v["uncompressed_sha256"] == v["saved_uncompressed_sha256"] for v in arch.values())
        crit["14 組（履歴×CS×巡）を再計算した"] = len(rows) == 14 and set(by) == set(sv)
        cmp_rows, ok_all = [], True
        for k, r in sorted(by.items()):
            s = sv[k]
            got = {"n": r["n"]}
            exp = {"n": s.get("n")}
            for pair, key in (("A_vs_B", "AB"), ("B_vs_E", "BE")):
                sp, rp = s[key], r[pair]
                for fld, val, old in (("rank_changed", rp["rank_changed"], sp.get("changed_ordinal_ranks")), ("strict_pair_reversals", rp["strict_pair_reversals"], sp.get("strict_reversed_pairs")),
                                      ("tie_resolved_in_b", rp["tie_pairs"]["tie_resolved_in_b"], sp.get("first_tied_only_pairs")), ("tie_formed_in_b", rp["tie_pairs"]["tie_formed_in_b"], sp.get("second_tied_only_pairs")),
                                      ("common_tie_groups_with_reordering", rp["common_tie_groups_with_reordering"], sp.get("common_tie_groups_with_reordering")), ("top_group_same", rp["top_group"]["same"], sp.get("top_group_same")),
                                      ("choice_differs", not rp["first_candidate"]["same"], sp.get("choice_differs")), ("weights_differ", rp["weights_differ"], sp.get("weights_differ"))):
                    got[f"{pair}.{fld}"] = val
                    exp[f"{pair}.{fld}"] = old
            same = all(exp[q] is None or exp[q] == got[q] for q in got)
            ok_all &= same
            cmp_rows.append({"history": k[0], "cs_round": k[1], "recomputed": got, "saved": exp, "same_where_saved": same, "saved_fields_missing": [q for q in got if exp[q] is None]})
        crit["候補数・順位変化の件数・厳密な逆転の対の数・同点の成立と解消・共通の同点群の並べ替え・最上位群・第一候補・重みの相違が、保存済みの集計の全ての欄で一致する"] = ok_all and all(not c["saved_fields_missing"] for c in cmp_rows)
        doc = {"CS0|round1": (4649, 2843, 0, 78), "CS0|round2": (2424, 624, 126, 494), "CS1|round1": (14184, 8762, 7631, 78), "CS1|round2": (9682, 3367, 414, 626)}
        crit["結果書 §6.3 の H_dev の 4 行（候補数・A/B と B/E の順位変化・共通の最上位群）と一致する"] = all(
            (by[("H_dev", k)]["n"], by[("H_dev", k)]["A_vs_B"]["rank_changed"], by[("H_dev", k)]["B_vs_E"]["rank_changed"], by[("H_dev", k)]["A_vs_B"]["top_group"]["n_common"]) == v for k, v in doc.items())
        n_ab = sum(1 for r in rows if r["A_vs_B"]["strict_pair_reversals"] > 0)
        n_be = sum(1 for r in rows if r["B_vs_E"]["strict_pair_reversals"] > 0)
        crit["厳密な逆転が 1 対以上ある組の数が結果書と同じ（A/B 9/14・B/E 5/14）で、第一候補は全組で 3 方式共通"] = (n_ab, n_be) == (9, 5) and all(r["A_vs_B"]["first_candidate"]["same"] and r["B_vs_E"]["first_candidate"]["same"] for r in rows)
        crit["同点の成立・解消、共通の最上位群の中の順序の変化が 0（結果書と同じ）で、最上位群の構成が 3 方式共通"] = all(
            r[p]["tie_pairs"]["tie_formed_in_b"] == 0 and r[p]["tie_pairs"]["tie_resolved_in_b"] == 0 and r[p]["common_tie_groups_with_reordering"] == 0 and not r[p]["order_within_common_top_group_changed"] and r[p]["top_group"]["same"] for r in rows for p in ("A_vs_B", "B_vs_E"))
        out = M.head("V19-1b_rank", "v18_rank_review_reproduction", FILES_C, criteria=crit, archives=arch, definitions=RANK_COND["definitions"], rows=rows, compare_with_saved=cmp_rows,
                     summary={"n_cells": len(rows), "cells_with_strict_reversal": {"A_vs_B": n_ab, "B_vs_E": n_be}, "cells_with_weight_difference": {"A_vs_B": sum(1 for r in rows if r["A_vs_B"]["weights_differ"]), "B_vs_E": sum(1 for r in rows if r["B_vs_E"]["weights_differ"])},
                              "cells_with_first_candidate_difference": {"A_vs_B": sum(1 for r in rows if not r["A_vs_B"]["first_candidate"]["same"]), "B_vs_E": sum(1 for r in rows if not r["B_vs_E"]["first_candidate"]["same"])}},
                     note="保存した行だけからの再計算。新しい選択の実行はない。候補対・同じ履歴の各巡を独立標本とは数えない。CS1 の第 1・2 巡の行は採点の表で、v18 では適用が失敗していた（V19-1）")
        u.criteria = crit
        u.save("v1/v1b_rank.json", out)
        u.findings = [f"14 組を再計算。厳密な逆転のある組 A/B {n_ab}・B/E {n_be}、第一候補の相違 0", f"基準 {sum(crit.values())}/{len(crit)}"]
        M.show(crit)


COMMANDS = {"cs1apply": cmd_cs1apply, "rank": cmd_rank}
