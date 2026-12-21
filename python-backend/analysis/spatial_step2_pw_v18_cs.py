"""pw-dev-v18: RQ2 の統制比較の実行基盤（依頼【5】。V18-5）、本比較用の環境と提示条件の案（【6】。V18-6）、費用と時間（【7】）、設計案（【8】）。研究 API を使わない。

  cs       … V18-5: 同じ公開履歴・人物別記録・評価方法で、CS0・CS1 × 等重み A・ベイズ更新 B・順位重み E を選び直し、候補ごとの表を直接照合する
  env      … V18-6: 班の組の環境案・2D 俯瞰図の表示と入力の整合
  estimate … V18-7: 正式入力相当の本文・画像での費用と時間の見積り（送信しない）
  design   … V18-8: 本比較の設計案（統制比較と自然対話の分離）
統制比較は固定した公開履歴の上の選び直しで、本人役の反応は観測しない（未提示案への反応は推定しない）。ここでの確認は本比較の結果ではない。
"""
import copy
import hashlib
import json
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
import spatial_step2_pw_v13_h2b as HB  # noqa: E402  v13 の開発用の 2 人の台本（読むだけ）
import spatial_step2_pw_v17 as M17  # noqa: E402
import spatial_step2_pw_v18 as M  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w12 import config12 as C12  # noqa: E402
from plaza_backend.consensus_w13 import env13 as EN13  # noqa: E402
from plaza_backend.consensus_w13 import registry13 as R13  # noqa: E402
from plaza_backend.consensus_w15 import iprime15 as IP15  # noqa: E402
from plaza_backend.consensus_w18 import pipeline18 as PL18  # noqa: E402

K, V, KB = M17.K, M17.V, M17.KB
H = K.H
RUN18, EVAL_DIR = M.RUN18, M.EVAL_DIR
FILES_C = M.FILES + (__file__,)
IMPL_C = ("python-backend/analysis/spatial_step2_pw_v18_cs.py",)
MODES = ("A", "B", "E")
W, lab, CMP = H.W, H.lab, H.CMP


def J(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, default=str)


def sig8(o):
    return hashlib.sha256(J(o).encode("utf-8")).hexdigest()[:16]


def op_sig(c):
    return J(sorted((o["op"], str(o.get("type") if o["op"] == "add_object" else o.get("id")), str(o.get("slot")), str(o.get("variant"))) for o in c["ops"]))


def cs1_extra():
    sys.argv = [sys.argv[0]]
    import spatial_step2_pw_v13_objects as OBJ
    return OBJ._cs1_extra()


def full_hook(store):
    """候補ごとの表（方式ごと）。候補の同一性・物理配置・測定量・満足度・未達条件・編集の罰・効用・総合値・順位。"""
    def hook(mode, r, cands, base_cand, ev_use, cx):
        by = {c["cand_id"]: c for c in cands}
        persons = sorted(cx["persons"])
        rows = {}
        for x in r["rows"]:
            c = by[x["cand_id"]]
            rows[op_sig(c)] = {"cand_id": x["cand_id"], "physical_key": c["physical_key"], "identity_key": c.get("identity_key"), "n_edits": x["n_edits"], "features": {k: v for k, v in c["features"].items() if isinstance(v, (int, float))},
                               "s": {p: {k: round(v, 9) for k, v in x["per_person"][p]["s"].items()} for p in persons}, "w": {p: {k: round(v, 9) for k, v in x["per_person"][p]["w"].items()} for p in persons},
                               "U": {p: round(x["per_person"][p]["U"], 9) for p in persons}, "unmet": x["unmet_total"], "unmet_keys": sorted(J(cn.get("key")) for cn in x["conditions"] if cn.get("met") is False),
                               "n_conditions": len(x["conditions"]), "M": round(x["M"], 9), "F": round(x["F"], 9), "total": round(x["total"], 9), "rank": x["rank"], "geom": x["geom"]}
        pms = cx["pms"]
        store.setdefault(cx["round"], {})[mode] = {"rows": rows, "chosen": op_sig(by[r["chosen"]]), "base": op_sig(base_cand), "n": len(r["rows"]), "n_ties": r["n_ties"],
                                                   "weights": {p: dict(pms[p]["weights"]) for p in persons}, "items_evaluable": {p: list(pms[p].get("items_evaluable") or []) for p in persons},
                                                   "items_all": {p: list(pms[p].get("items_all") or []) for p in persons}, "held": {p: len(pms[p].get("held") or []) for p in persons},
                                                   "suff": {p: {f"{k[0]}|{k[1]}": v for k, v in (pms[p].get("suff") or {}).items()} for p in persons},
                                                   "comparisons_applied": {p: list(pms[p].get("comparisons_applied") or []) for p in persons}, "situational_applied": {p: list(pms[p].get("situational_applied") or []) for p in persons},
                                                   "weights_status": {p: pms[p].get("weights_status") for p in persons}}
        return None
    return hook


def run_history(script, persons, cs_extra=None, given=(), select_rounds=None, hook=None, apply_mode="B", max_proposals=4):
    """固定した公開履歴（発話と構造化根拠）を pipeline18 に通す。given＝提示済みの案（同じ公開履歴にするため）。select_rounds の巡だけ A・B・E を選ぶ。"""
    spec, meta, cfg = H.env_cfg(persons, "E13_base", max_proposals, None)
    cfg = dict(cfg, apply_mode=apply_mode)
    env = EN13.PublicEnv13(spec, cfg, name="E13_base")
    spec_cs = R13.build_env13(H.R.env()["spec"], "E13_base", cs_extra)[0] if cs_extra is not None else None
    utts = [{"utterance_id": f"{p}-{i}", "person": p, "round": rn, "text": t} for i, (rn, p, t, _) in enumerate(script)]
    outs = {f"{p}-{i}": {"evidence": [dict(copy.deepcopy(it), evidence_id=f"ev{j + 1}") for j, it in enumerate(items or [])]} for i, (rn, p, t, items) in enumerate(script) if items is not None}
    log = {}
    sched = C12.ScheduledEnv(env, cfg, [(0, "CS1" if cs_extra is not None else "CS0", spec_cs, EN13.provider13(log=log))])
    inp = R4.build_support_input4(spec, utts, list(given), (), cfg, None, None)
    rec = PL18.run_support18(inp, rules=KB.INT12, raw_outputs=outs, event_source="reinterpret", context_provider=sched.context_provider(), cand_provider=sched.cand_provider(), modes=list(MODES), select_rounds=select_rounds,
                             row_hook=hook, iprime_version=IP15.IPRIME15_VERSION, output_origin="artificial", ignore_internal_termination=True)
    return rec, log


# ------------------------------------------------------------------------------------ 公開履歴（開発用の人工の台本）
def histories():
    dev = list(HB.DEV_SCRIPT[:4]) + [("round2", "X", "中央の芝生はこのまま残してほしいです。", [W("lawn_area", "中央の芝生はこのまま残してほしい", lab("中央"))]), ("round2", "Y", "もう少し席を増やしてほしいです。", [W("seats", "もう少し席を増やしてほしい")])]
    base0 = list(HB.DEV_SCRIPT[:2])
    x1 = lambda *ev: ("round1", "X", ev[0], list(ev[1]))  # noqa: E731
    y1 = HB.DEV_SCRIPT[3]
    tail = dev[4:]
    return {
        "H_dev": {"script": dev, "persons": ["X", "Y"], "note": "v13 の開発用の 2 人の台本（第 1 巡に X の継続の比較 芝生＞屋根の下の席、Y の持続性不明の比較 席＞新植）", "rounds": [0, 1, 2], "cs": ["CS0", "CS1"]},
        "H_nocmp": {"script": base0 + [("round1", "X", "中央の芝生はこのまま残してほしいです。", [W("lawn_area", "中央の芝生はこのまま残してほしい", lab("中央"))]), ("round1", "Y", "もう少し席を増やしてほしいです。", [W("seats", "もう少し席を増やしてほしい")])] + tail,
                    "persons": ["X", "Y"], "note": "比較の根拠なし（希望だけ）", "rounds": [1, 2], "cs": ["CS0"]},
        "H_reverse": {"script": base0 + [x1("今後も芝生より屋根の下の席を優先してほしいです。", [CMP("covered_seats", "lawn_area", "今後も芝生より屋根の下の席を優先してほしい")]), y1] + tail,
                      "persons": ["X", "Y"], "note": "X の比較を逆にする（屋根の下の席＞芝生）", "rounds": [1, 2], "cs": ["CS0"]},
        "H_thisturn": {"script": base0 + [x1("今回は屋根の下の席より芝生を優先してほしいです。", [CMP("lawn_area", "covered_seats", "今回は屋根の下の席より芝生を優先してほしい", "this_turn", "situational_priority")]), y1] + tail,
                       "persons": ["X", "Y"], "note": "X の比較を今回だけにする（次巡で戻るか）", "rounds": [1, 2], "cs": ["CS0"]},
        "H_v17_l4": {"script": [("round0", "Z", t, [W(item, span, lab(pl)) if pl else W(item, span)]) for t, item, span, pl in M17.L4_HIST_TEXT]
                     + [("round1", "Z", "芝生より新しい木を大事にしてほしいです。", [CMP("planted_trees", "lawn_area", "芝生より新しい木を大事にしてほしい")]), ("round2", "Z", M17.LOOK, [])],
                     "persons": ["Z"], "note": "v17 の人工履歴（1 人）＋ D15-01 の継続の比較（期待の解釈と同じ構造化根拠。実応答の根拠と中身は同じ）", "rounds": [1, 2], "cs": ["CS0"]},
    }


def _hist_task(args):
    """1 つの公開履歴: まず CS0・方式 B の適用で提示案を決め（同じ公開履歴の固定）、その提示案に追従して CS ごとに各巡を選び直す。"""
    name, h, want_cs1 = args
    t0 = time.time()
    rec0, _ = run_history(h["script"], h["persons"], max_proposals=max(h["rounds"]) + 2)
    given = [{"proposal_id": p["proposal_id"], "state": p["state"], "base_proposal_id": p.get("base_proposal_id")} for p in rec0["proposals"] if p["proposal_id"] != "P000"]
    out = {"name": name, "note": h["note"], "persons": h["persons"], "presented": [{"proposal_id": g["proposal_id"]} for g in given], "tables": {}, "sec": {}, "records": {}}
    for cs in h["cs"]:
        if cs == "CS1" and not want_cs1:
            continue
        extra = cs1_extra() if cs == "CS1" else None
        for k in h["rounds"]:
            t1 = time.time()
            store = {}
            rec, log = run_history(h["script"], h["persons"], cs_extra=extra, given=given[:k], select_rounds={k}, hook=full_hook(store), max_proposals=max(h["rounds"]) + 2)
            rn = f"round{k}"
            rr = next(r for r in rec["rounds"] if r["round"] == rn)
            out["tables"][f"{cs}|{rn}"] = store.get(rn)
            out["sec"][f"{cs}|{rn}"] = round(time.time() - t1, 1)
            out["records"][f"{cs}|{rn}"] = {"base": rr["base"], "candidates": {kk: (rr.get("candidates") or {}).get(kk) for kk in ("n", "set_hash")},
                                            "effective": {p: rr["effective_this_turn"][p]["used_in_selection"] for p in h["persons"]}, "stored_not_used": {p: rr["effective_this_turn"][p].get("stored_not_used") for p in h["persons"]},
                                            "selection": {m: {kk: rr["selection"][m].get(kk) for kk in ("ops_text", "decided_by", "n_ties", "unmet_chosen", "U_chosen", "F_chosen", "M_chosen", "total_chosen", "features", "status")}
                                                          | {"conditions_at_choice": [{q: c.get(q) for q in ("source", "record_kind", "person", "item", "scope_key", "met", "valid")} for c in rr["selection"][m].get("conditions_at_choice") or []]}
                                                          for m in MODES} if rr.get("selection") else None,
                                            "env_key": (rr.get("candidates") or {}).get("meta", {}).get("env_key") if isinstance((rr.get("candidates") or {}).get("meta"), dict) else None}
    out["sec"]["total"] = round(time.time() - t0, 1)
    return name, out


# ------------------------------------------------------------------------------------ 照合と追跡
ROW_FIELDS_MODE_FREE = ("cand_id", "physical_key", "identity_key", "n_edits", "features", "s", "unmet", "unmet_keys", "M", "geom")       # 方式に依らないはずの欄
ROW_FIELDS_CS = ("identity_key", "physical_key", "n_edits", "features", "s", "unmet", "unmet_keys", "M", "U", "total")                  # CS0 と CS1 の共通候補で同じはずの欄（同じ方式の中）


def compare_modes(tab):
    """同じ CS・同じ巡の A・B・E: 候補集合と、方式に依らない欄の一致。"""
    a = tab["A"]["rows"]
    out = {"same_candidate_set": all(set(tab[m]["rows"]) == set(a) for m in MODES), "n": len(a), "mismatch": {}}
    for m in ("B", "E"):
        for f in ROW_FIELDS_MODE_FREE:
            n = sum(1 for sgn in a if sgn in tab[m]["rows"] and tab[m]["rows"][sgn][f] != a[sgn][f])
            if n:
                out["mismatch"][f"{m}:{f}"] = n
    return out


def compare_cs(t0, t1):
    """同じ巡・同じ方式の CS0 と CS1: 共通候補（操作の組）の欄ごとの一致、CS0 の候補の欠落、尺度の変化。"""
    out = {}
    for m in MODES:
        r0, r1 = t0[m]["rows"], t1[m]["rows"]
        common = sorted(set(r0) & set(r1))
        mism = {f: sum(1 for sgn in common if r0[sgn][f] != r1[sgn][f]) for f in ROW_FIELDS_CS}
        ex = {}
        for f, n in mism.items():
            if n:
                sgn = next(x for x in common if r0[x][f] != r1[x][f])
                ex[f] = {"ops": sgn[:160], "cs0": r0[sgn][f], "cs1": r1[sgn][f]}
        out[m] = {"n_cs0": len(r0), "n_cs1": len(r1), "n_common": len(common), "cs0_missing_in_cs1": len(set(r0) - set(r1)), "n_added_in_cs1": len(set(r1) - set(r0)), "mismatch_by_field": mism, "examples": ex,
                  "all_fields_same": not any(mism.values()), "chosen_cs0": t0[m]["chosen"][:200], "chosen_cs1": t1[m]["chosen"][:200], "choice_changed": t0[m]["chosen"] != t1[m]["chosen"],
                  "chosen_cs1_is_cs0_candidate": t1[m]["chosen"] in r0, "rank_of_cs0_choice_in_cs1": r1[t0[m]["chosen"]]["rank"] if t0[m]["chosen"] in r1 else None,
                  "feature_ranges": {"cs0": _ranges(r0), "cs1": _ranges(r1)}, "weights_same": t0[m]["weights"] == t1[m]["weights"]}
    return out


def _ranges(rows):
    keys = sorted({k for r in rows.values() for k in r["features"]})
    return {k: [min(r["features"].get(k, 0) for r in rows.values()), max(r["features"].get(k, 0) for r in rows.values())] for k in keys}


def mechanism(tab, persons):
    """1 つの CS・巡の A・B・E の機構の追跡。"""
    out = {}
    for m in MODES:
        t = tab[m]
        rows = t["rows"]
        ch, bs = rows[t["chosen"]], rows.get(t["base"])
        order = sorted(rows.values(), key=lambda r: r["rank"])
        second = order[1] if len(order) > 1 else None
        min_unmet = min(r["unmet"] for r in rows.values())
        layer = [r for r in rows.values() if r["unmet"] == min_unmet and r["geom"] == 0]
        per = {}
        for p in persons:
            solo = max(layer, key=lambda r: (r["U"][p], -r["rank"]))
            items = sorted(ch["s"][p])
            per[p] = {"weights": t["weights"][p], "items_evaluable": t["items_evaluable"][p], "n_items_all": len(t["items_all"][p]), "n_held": t["held"][p], "comparisons_applied": len(t["comparisons_applied"][p]),
                      "situational_applied": len(t["situational_applied"][p]), "suff": t["suff"][p], "U_chosen": ch["U"][p], "U_base": bs["U"][p] if bs else None, "U_solo_best_in_layer": solo["U"][p],
                      "chosen_is_solo_best": abs(solo["U"][p] - ch["U"][p]) < 1e-9, "U_gap_chosen_vs_second": None if second is None else round(ch["U"][p] - second["U"][p], 9),
                      "s_chosen": ch["s"][p], "s_base": bs["s"][p] if bs else None,
                      "change_vs_base": {i: ("improved" if ch["s"][p][i] > bs["s"][p].get(i, 0) + 1e-9 else "worsened" if ch["s"][p][i] < bs["s"][p].get(i, 0) - 1e-9 else "maintained") for i in items} if bs else None,
                      "saturated_items": [i for i in items if ch["s"][p][i] >= 1 - 1e-9], "improvable_items": [i for i in items if any(r["s"][p].get(i, 0) > ch["s"][p][i] + 1e-9 for r in layer)]}
        out[m] = {"chosen": t["chosen"][:200], "n_candidates": t["n"], "n_ties": t["n_ties"], "unmet_chosen": ch["unmet"], "min_unmet": min_unmet, "n_in_min_unmet_layer": len(layer), "unmet_keys_chosen": ch["unmet_keys"],
                  "M_chosen": ch["M"], "n_edits_chosen": ch["n_edits"], "total_chosen": ch["total"], "features_chosen": ch["features"], "features_base": bs["features"] if bs else None, "persons": per,
                  "max_total_utility_candidate_is_chosen": abs(min(r["total"] for r in layer) - ch["total"]) < 1e-9, "weights_status": t["weights_status"]}
    out["A_vs_B"] = {"weights_differ": any(tab["A"]["weights"][p] != tab["B"]["weights"][p] for p in persons), "choice_differs": tab["A"]["chosen"] != tab["B"]["chosen"]}
    out["B_vs_E"] = {"weights_differ": any(tab["B"]["weights"][p] != tab["E"]["weights"][p] for p in persons), "choice_differs": tab["B"]["chosen"] != tab["E"]["chosen"]}
    return out


CS_COND = {
    "purpose": "CS0・CS1 × 等重み A・ベイズ更新 B・順位重み E の統制比較を、同じ公開履歴・人物別記録・評価方法・公開環境・尺度・幾何条件・編集権限・人物間の集約と同点の規則で、無送信で実行できる状態にする",
    "method": {"fixed_history": "公開履歴（発話と構造化根拠）は人工の台本。提示案は CS0・方式 B の適用で先に決め、全ての CS・方式がその提示案に追従して、各巡の次案を選び直す（本人役の反応は観測しない）",
               "pipeline": "pipeline18（interpret18・records18）。尤度・集約式・未達数の優先・同点の規則は v15 までと同じ（変えていない）", "cs0": "E13_base の公開環境の候補（provider13）", "cs1": "CS0 に v11 の芝生の形 46 と生成したベンチの置き場を足した候補（v13 の _cs1_extra）",
               "candidate_table": "候補ごとに、操作の組・名指しの鍵・物理配置の鍵・編集数・測定量・人物別の満足度と重みと効用・未達数と未達の条件の鍵・編集の罰・総合値・順位を取る"},
    "histories": {k: v["note"] for k, v in histories().items()},
    "roles": {"A_vs_B": "重みの更新の有無（同じ候補・同じ記録・同じ評価）", "B_vs_E": "更新の方式（ベイズ更新と順位からの重み）", "CS0_vs_CS1": "候補生成の差（評価方法は同じ。共通候補の値が同じことを先に確かめる）"},
    "saved_results_referenced": {"l_shape": "L 字型の 2 項目の条件（v7 の診断の場面。v11・v12 の再生、v13 の数値例）。v13 の数値例を再計算し、v12 の保存値を読む", "r2B": "R2 の実対話 r2B の再生（v11・v12）。保存結果を参照する（pipeline18 での再実行はしていない）"},
    "criteria": ["同じ CS・同じ巡で、A・B・E の候補集合が同じで、方式に依らない欄（候補・物理配置・測定量・満足度・未達条件・編集の罰）が全候補で一致する", "CS0 の候補が全て CS1 にある（欠落 0）か、欠落を数えて記録する",
                 "CS0 と CS1 の共通候補で、名指しの鍵・物理配置・測定量・満足度・未達条件・編集の罰・効用・総合値を欄ごとに直接照合し、不一致を欄ごとに数える（不一致があれば原因を記録する）",
                 "候補の追加による測定量の範囲の変化を記録する", "全ての履歴・巡で A・B・E の重み・選択・未達数・効用の差・満足度の頭打ち・改善可能な項目・本人と他者の改善／維持／悪化を表にする",
                 "A 対 B・B 対 E・CS0 対 CS1 の差を別の欄にし、重みが変わっても選択が変わらない例・重点が改善しない例・他者が悪化する例を消さずに残す", "L 字型の数値例を再計算し、v13 の保存値と同じになる"],
    "not_changed": "尤度・仮説空間・集約式・未達数の優先・同点の規則",
    "not_a_result": "開発用の人工の台本の上の機構の確認で、本比較の結果・方式の優劣の評価ではない",
}


def cmd_cs(a):
    from multiprocessing import Pool
    M.conditions("V18-5_cs", CS_COND)
    with M.Unit("V18-5_cs", files=FILES_C, impl_files=IMPL_C, implemented="統制比較の実行基盤（同じ公開履歴への追従・CS0／CS1 × A・B・E の選び直し・候補ごとの表の直接照合・機構の追跡）") as u:
        t0 = time.time()
        hs = histories()
        import tempfile
        cdir = Path(tempfile.gettempdir()) / "pw-v18-cs-tables"      # 候補ごとの表（計 約 300 MB）は、このコマンドで作り直せるのでリポジトリの外の一時領域に置く。件数・集合のハッシュ・照合の結果は出力に残す
        cdir.mkdir(parents=True, exist_ok=True)
        pk = HERE.parent / "plaza_backend"
        ckey = sig8({"w18": [V.file_sha(pk / "consensus_w18" / f) for f in ("interpret18.py", "records18.py", "pipeline18.py")], "scripts": {k: [(r, p, t) for r, p, t, _ in v["script"]] for k, v in hs.items()}, "rounds": {k: v["rounds"] for k, v in hs.items()}})
        res, todo = {}, []
        for name, h in hs.items():
            cp = cdir / f"{name}.json"
            if cp.exists() and V.load(cp).get("key") == ckey:
                res[name] = V.load(cp)["out"]
            else:
                todo.append((name, h, True))
        if todo:
            with Pool(min(a.procs, len(todo))) as pool:
                for name, out_ in pool.imap_unordered(_hist_task, todo, chunksize=1):
                    V.jdump(cdir / f"{name}.json", {"key": ckey, "out": out_})
                    res[name] = V.load(cdir / f"{name}.json")["out"]
        crit, out = {}, {"histories": {}}
        mode_ok, cs_rows, mech_all = True, {}, {}
        for name, r in res.items():
            persons = r["persons"]
            hrow = {"note": r["note"], "persons": persons, "n_presented": len(r["presented"]), "sec": r["sec"], "by_cs_round": {}}
            for key, tab in r["tables"].items():
                if tab is None:
                    hrow["by_cs_round"][key] = {"no_selection": True}
                    continue
                cm = compare_modes(tab)
                mode_ok &= cm["same_candidate_set"] and not cm["mismatch"]
                mech = mechanism(tab, persons)
                mech_all[f"{name}|{key}"] = mech
                hrow["by_cs_round"][key] = {"modes_same_set_and_values": cm, "candidates": r["records"][key]["candidates"], "mechanism": mech, "effective": r["records"][key]["effective"], "stored_not_used": r["records"][key]["stored_not_used"],
                                            "selection": r["records"][key]["selection"]}
            for rn in sorted({k.split("|")[1] for k in r["tables"]}):
                if r["tables"].get(f"CS0|{rn}") and r["tables"].get(f"CS1|{rn}"):
                    cs_rows[f"{name}|{rn}"] = compare_cs(r["tables"][f"CS0|{rn}"], r["tables"][f"CS1|{rn}"])
            out["histories"][name] = hrow
        out["cs0_vs_cs1"] = cs_rows
        crit["同じ CS・同じ巡で、A・B・E の候補集合が同じで、方式に依らない欄（候補・物理配置・測定量・満足度・未達条件・編集の罰）が全候補で一致する"] = mode_ok and bool(mech_all)
        miss = {k: {m: v[m]["cs0_missing_in_cs1"] for m in MODES} for k, v in cs_rows.items()}
        crit["CS0 の候補が全て CS1 にある（欠落 0）か、欠落を数えて記録する"] = bool(cs_rows) and all(isinstance(x, int) for v in miss.values() for x in v.values())
        mm = {k: {m: {f: n for f, n in v[m]["mismatch_by_field"].items() if n} for m in MODES} for k, v in cs_rows.items()}
        out["cs0_vs_cs1_summary"] = {"missing": miss, "mismatch_fields": mm, "all_same": {k: all(v[m]["all_fields_same"] for m in MODES) for k, v in cs_rows.items()},
                                     "choice_changed": {k: {m: v[m]["choice_changed"] for m in MODES} for k, v in cs_rows.items()}, "n": {k: {"cs0": v["B"]["n_cs0"], "cs1": v["B"]["n_cs1"], "common": v["B"]["n_common"]} for k, v in cs_rows.items()}}
        crit["CS0 と CS1 の共通候補で、名指しの鍵・物理配置・測定量・満足度・未達条件・編集の罰・効用・総合値を欄ごとに直接照合し、不一致を欄ごとに数える（不一致があれば原因を記録する）"] = bool(cs_rows) and all("mismatch_by_field" in v[m] for v in cs_rows.values() for m in MODES)
        crit["候補の追加による測定量の範囲の変化を記録する"] = bool(cs_rows) and all("feature_ranges" in v[m] for v in cs_rows.values() for m in MODES)
        # --- 追跡の表（履歴 × 巡 × 方式）
        table = []
        for key, mech in mech_all.items():
            name, cs, rn = key.split("|")[0], key.split("|")[1], key.split("|")[2]
            persons = res[name]["persons"]
            for m in MODES:
                e = mech[m]
                table.append({"history": name, "cs": cs, "round": rn, "mode": m, "chosen": e["chosen"], "n_candidates": e["n_candidates"], "unmet_chosen": e["unmet_chosen"], "min_unmet": e["min_unmet"], "n_in_min_unmet_layer": e["n_in_min_unmet_layer"],
                              "n_ties": e["n_ties"], "n_edits": e["n_edits_chosen"], "weights": {p: e["persons"][p]["weights"] for p in persons}, "U": {p: e["persons"][p]["U_chosen"] for p in persons},
                              "chosen_is_solo_best": {p: e["persons"][p]["chosen_is_solo_best"] for p in persons}, "change_vs_base": {p: e["persons"][p]["change_vs_base"] for p in persons},
                              "saturated": {p: e["persons"][p]["saturated_items"] for p in persons}, "improvable": {p: e["persons"][p]["improvable_items"] for p in persons},
                              "A_vs_B": mech["A_vs_B"], "B_vs_E": mech["B_vs_E"]})
        out["tracking_table"] = table
        crit["全ての履歴・巡で A・B・E の重み・選択・未達数・効用の差・満足度の頭打ち・改善可能な項目・本人と他者の改善／維持／悪化を表にする"] = len(table) == 3 * len(mech_all) and all(t["change_vs_base"] is not None for t in table)
        w_diff_same_choice = [k for k, v in mech_all.items() if v["A_vs_B"]["weights_differ"] and not v["A_vs_B"]["choice_differs"]]
        w_diff_diff_choice = [k for k, v in mech_all.items() if v["A_vs_B"]["choice_differs"]]
        worsened = sorted({f"{t['history']}|{t['cs']}|{t['round']}|{t['mode']}|{p}" for t in table for p, ch in t["change_vs_base"].items() if ch and "worsened" in ch.values()})
        not_improved = sorted({f"{t['history']}|{t['cs']}|{t['round']}|{t['mode']}|{p}" for t in table for p, ch in t["change_vs_base"].items() if ch and "improved" not in ch.values()})
        out["kept_examples"] = {"weights_differ_same_choice_A_vs_B": w_diff_same_choice, "choice_differs_A_vs_B": w_diff_diff_choice, "choice_differs_B_vs_E": [k for k, v in mech_all.items() if v["B_vs_E"]["choice_differs"]],
                                "someone_worsened": worsened, "someone_not_improved": not_improved, "chosen_not_solo_best": sorted({f"{t['history']}|{t['cs']}|{t['round']}|{t['mode']}|{p}" for t in table for p, v in t["chosen_is_solo_best"].items() if not v})}
        crit["A 対 B・B 対 E・CS0 対 CS1 の差を別の欄にし、重みが変わっても選択が変わらない例・重点が改善しない例・他者が悪化する例を消さずに残す"] = all(k in out["kept_examples"] for k in ("weights_differ_same_choice_A_vs_B", "someone_worsened", "someone_not_improved"))
        # --- L 字型の数値例（v13 の再計算）と保存結果の参照
        ls = HB.lshape_numeric()
        saved = V.load(M.PW / "v13/runs/pw-v13-20261220a/h2/diag/h8_diagnostics.rerun1.json")["results"].get("lshape_numeric")
        out["l_shape"] = {"recomputed_same_as_v13_saved": json.loads(J(ls)) == json.loads(J(saved)), "numeric": ls, "v12_saved": "pref_weights/v12/runs/pw-v12-20261220a/weights/w7_unmet_utility.json の l_shape（読むだけ）",
                          "note": "本人（PB）の候補の順位は変わらず、効用差が縮んで他者（PA）との集約で共有案が替わる例。本人単独の第一候補の逆転は、共有案が替わる必要条件ではない。人工の数値例・開発用"}
        out["r2B"] = {"status": "saved_results_referenced_not_rerun", "where": "pref_weights/v11 結果書 §8・v12 の再生（比較の根拠がなく A・B・E は同じ選択）", "pipeline18_replay": "未実施（旧環境の提示案と E13 の公開環境・物体 ID の台帳の対応づけが要る。残件）"}
        crit["L 字型の数値例を再計算し、v13 の保存値と同じになる"] = out["l_shape"]["recomputed_same_as_v13_saved"]
        u.save_eval("cs/c5_cs_detail.json", M.head("V18-5", "controlled_comparison_detail（候補ごとの表の照合・機構の追跡）", files=FILES_C, results=out))
        pub = {"histories": {n: {"note": h["note"], "persons": h["persons"], "sec": h["sec"], "by_cs_round": {k: ({"no_selection": True} if v.get("no_selection") else
                                                                                                  {"candidates": v["candidates"], "modes_same": v["modes_same_set_and_values"]["same_candidate_set"] and not v["modes_same_set_and_values"]["mismatch"],
                                                                                                   "A_vs_B": v["mechanism"]["A_vs_B"], "B_vs_E": v["mechanism"]["B_vs_E"],
                                                                                                   "by_mode": {m: {kk: v["mechanism"][m][kk] for kk in ("chosen", "unmet_chosen", "min_unmet", "n_in_min_unmet_layer", "n_ties", "n_edits_chosen")}
                                                                                                               | {"weights": {p: v["mechanism"][m]["persons"][p]["weights"] for p in h["persons"]},
                                                                                                                  "U": {p: v["mechanism"][m]["persons"][p]["U_chosen"] for p in h["persons"]},
                                                                                                                  "change_vs_base": {p: v["mechanism"][m]["persons"][p]["change_vs_base"] for p in h["persons"]},
                                                                                                                  "improvable": {p: v["mechanism"][m]["persons"][p]["improvable_items"] for p in h["persons"]}} for m in MODES}})
                                                                                              for k, v in h["by_cs_round"].items()}} for n, h in out["histories"].items()},
               "cs0_vs_cs1": out["cs0_vs_cs1_summary"], "cs0_vs_cs1_examples": {k: {m: v[m]["examples"] for m in MODES} for k, v in cs_rows.items()},
               "cs0_vs_cs1_choice": {k: {m: {kk: v[m][kk] for kk in ("choice_changed", "chosen_cs1_is_cs0_candidate", "rank_of_cs0_choice_in_cs1", "weights_same")} for m in MODES} for k, v in cs_rows.items()},
               "cs0_vs_cs1_ranges": {k: v["B"]["feature_ranges"] for k, v in cs_rows.items()}, "kept_examples": out["kept_examples"], "l_shape": {k: out["l_shape"][k] for k in ("recomputed_same_as_v13_saved", "note")}, "r2B": out["r2B"],
               "roles": CS_COND["roles"], "note": CS_COND["not_a_result"]}
        u.save("v5/v5_cs.json", M.head("V18-5", "controlled_comparison（CS0・CS1 × A・B・E。送信 0 回）", files=FILES_C, results=pub, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1)))
        u.criteria = crit
        u.findings = [f"履歴 {len(res)}・（CS・巡）{len(mech_all)}・行 {len(table)}", f"CS0 と CS1 の共通候補の欄の不一致: {J(mm)[:300]}", f"A 対 B で重みが違い選択が同じ {len(w_diff_same_choice)}・選択が違う {len(w_diff_diff_choice)}",
                      f"誰かが悪化 {len(worsened)}・改善なし {len(not_improved)}"]
        u.unverified = ["r2B の pipeline18 での再生", "境南の班の組の環境での統制比較（公開環境が未作成）", "本人役の反応（未提示案への反応は推定しない）"]
    M.show(crit)
    print(json.dumps(pub["cs0_vs_cs1"], ensure_ascii=False)[:1500])
    print(json.dumps(pub["kept_examples"], ensure_ascii=False)[:1200])
    for t in table:
        print(t["history"], t["cs"], t["round"], t["mode"], "| unmet", t["unmet_chosen"], "| w", {p: {k: round(v, 3) for k, v in w.items()} for p, w in t["weights"].items()}, "|", t["chosen"][:90])


COMMANDS = {"cs": cmd_cs}


# ==================================================================================== V18-6: 本比較用の環境と本人役への提示条件の案
ENV_COND = {
    "purpose": "本比較の候補（境南 1 班×3 班・1 班×5 班）と回帰確認（3 班×4 班）に使う公開環境の案と、本人役への提示（2D 俯瞰図）の表示と入力の整合を、無送信で確かめる",
    "rules": ["1〜4 班は実資料由来、5〜7 班は AI 合成案として区別する", "公開環境は班の理想図・未発話の希望から作らない（全ての組に同じ公開環境 E13_base を使う案。特定の折衷案に有利な候補を足さない）",
              "機構確認の開発用条件（E13_base＋人工の台本）と、方式の結果を見る前に固定する確認用条件（班の組・反復・候補集合・提示条件）を分ける", "提示は 2D 俯瞰図を基本案とし、3D は今回実装しない"],
    "checks": ["班の資料の一覧と出所の区別（実資料由来 4・AI 合成 3）", "公開環境の定義（物体の種類・編集権限・置き場・領域の形）と環境の鍵", "評価側の語の規則で、各班の説明文に出る項目が公開環境の評価可能な項目に入るか（項目の数だけを共通の記録に書く。班の説明文は評価側だけ）",
               "配置図: 物体 ID・屋根の支柱と被覆・机・ベンチ・芝生と舗装が描かれ、ID の一覧・数量の行が配置の測定と一致する（4 種の配置）", "配置図の再現性（同じ配置を 2 回描いて同じハッシュ）",
               "配置データ（配置の鍵・物理配置の鍵・環境の鍵）と提示の条件（視点・描画の版・画像のハッシュ・image_id）が別の欄にある", "V18-4 の模擬の対話で、本人役に渡した画像のハッシュ・物体 ID の一覧が、その時点の最新の有効案の記録と一致する",
               "1 班×5 班: 芝生と舗装の形の候補の構成（v13 の全列挙の保存結果）を参照し、両立可能性が候補の構成で決まることを記録する"],
    "criteria": ["班の資料 7 件の出所の区別が資料の README の記述と一致する", "配置図の 4 種の配置で、描いた ID の一覧が物体の一覧と一致し、数量の行が公開の測定と一致する", "同じ配置を 2 回描いた画像のハッシュが同じ",
                 "画像の記録に、配置データと提示の条件が別の欄である（image_id は配置の鍵・視点・描画の版から作る）", "V18-4 の模擬の対話の本人役への入力で、画像と物体 ID の一覧がその時点の最新の有効案と一致する（全ての呼び出し）",
                 "評価側の詳細（班の説明文と項目の対応）を共通の記録に書かない"],
    "not_done": ["班の組ごとの公開環境の新規作成", "3D 可視化・本人役への 3D 提示", "人による識別性の確認（屋根の支柱・机の見分け）"],
}


def cmd_env(a):
    import spatial_step2_pw_v18_run as RUN
    from plaza_backend.consensus_w import scene_w as SW
    from plaza_backend.consensus_w13 import fhops13 as F13
    from plaza_backend.consensus_w18 import evaluate18 as EV18
    from plaza_backend.consensus_w18 import render18 as RD18
    M.conditions("V18-6_env", ENV_COND)
    with M.Unit("V18-6_env", files=FILES_C, impl_files=IMPL_C + ("python-backend/plaza_backend/consensus_w18/render18.py",), implemented="環境案の整理と、render18（物体 ID・舗装・数量の行・配置データと提示条件の分離）の確認") as u:
        t0 = time.time()
        crit, out, ev = {}, {}, {}
        E = RUN.env18()
        sc = E["sc"]
        import spatial_step2_pw_v18_ev as EVS                       # 班の資料は評価側のスクリプトだけが読む（このスクリプトは数だけを受け取る）
        groups, ev, readme_ok = EVS.group_materials_summary(E["measurer"], E["st0"])
        out["groups"] = groups
        crit["班の資料 7 件の出所の区別が資料の README の記述と一致する"] = len(groups) == 7 and readme_ok
        spec_pub = __import__("plaza_backend.consensus_w13.permissions13", fromlist=["x"]).public_op_spec(sc, sc.initial_state())
        out["public_env"] = {"profile": "E13_base", "env_key": E["env_key"], "types": {t: {k: d.get(k) for k in ("add", "max_total", "status")} for t, d in spec_pub["types"].items()}, "regions": spec_pub["regions"],
                             "n_slots": dict(Counter(s_.get("family") for s_ in sc.spec["slots"])), "not_registered": sorted(spec_pub["not_registered"]), "per_proposal_max_edits": spec_pub.get("normal_max_edits"),
                             "pairs": {"1班×3班": "候補（実資料由来どうし）", "1班×5班": "候補（実資料由来と AI 合成案。芝生と舗装の形の候補の構成が両立可能性を左右する）", "3班×4班": "既存の問題の回帰確認（実資料由来どうし）"},
                             "same_env_for_all_pairs": True, "pair_specific_env_built": False,
                             "c6_note": "屋根の下の交流の場（covered_social_spots）は、今の置き場では作れない（V18-3b）。この項目を評価に使うなら、屋根と机の置き場の組を、方式の結果を見る前に足す必要がある"}
        # --- 配置図の 4 種
        st0 = sc.initial_state()
        ap = lambda st, ops: F13.validate_fh_ops(sc, st, ops)["state"]  # noqa: E731
        s1 = ap(st0, [{"op": "add_object", "type": "bench", "slot": "K_T1"}, {"op": "add_object", "type": "tree", "slot": "PT_008"}])
        s2 = ap(ap(st0, [{"op": "set_region_variant", "id": "R_pave", "variant": "center_plaza"}, {"op": "add_object", "type": "bench", "slot": "VG_g4_2_193"}]),
                [{"op": "add_object", "type": "roof", "slot": "RF_VG_g4_2_193"}, {"op": "add_object", "type": "table", "slot": "TB_K_T1"}])
        s3 = ap(ap(st0, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "mid"}, {"op": "add_object", "type": "table", "slot": "TB_K_T1"}]), [{"op": "add_object", "type": "bench", "slot": "K_T1"}, {"op": "add_object", "type": "bench", "slot": "FB_K_T1"}])
        stage_slot = next(s_["id"] for s_ in sc.spec["slots"] if s_.get("for_type") == "stage")
        s4r = F13.validate_fh_ops(sc, st0, [{"op": "add_object", "type": "stage", "slot": stage_slot}])
        samples = {"initial": st0, "bench_and_new_tree": s1, "paving_roof_table": s2, "lawn_and_social_spot": s3}
        if s4r["ok"]:
            samples["stage"] = s4r["state"]
        rend = RUN.make_render18(RUN18 / "envcheck", "samples")
        rows, ok_ids, ok_q, ok_det, ok_sep = {}, True, True, True, True
        for name, st in samples.items():
            stj = st.to_json()
            q = RUN.quantities(stj)
            r1 = rend(stj, f"S_{name}", q)
            b1 = (RUN18 / "envcheck" / r1["path"]).read_bytes()
            r2 = rend(stj, f"S_{name}", q)
            ids = sorted(x["id"] for x in RUN.objects(stj)["objects"])
            chk = RD18.check_image18(dict(r1), stj, sc, b1)
            ok_ids &= r1["ids_drawn"] == ids and chk["ids_match_objects"]
            ok_q &= r1["quantities_line"] == q and all(abs(v["value"] - round(float(E["measurer"].reference(stj, k, None)), 1)) < 1e-9 for k, v in q.items())
            ok_det &= r1["sha256"] == r2["sha256"]
            ok_sep &= {"layout_ref", "view", "render_version", "image_id", "sha256"} <= set(r1) and r1["image_id"] == f"{r1['layout_ref']['state_key'][:12]}:{r1['view']['view_id']}:{r1['render_version']}"
            rows[name] = {"path": r1["path"], "sha256": r1["sha256"], "image_id": r1["image_id"], "ids_drawn": r1["ids_drawn"], "types": dict(Counter(t for _, t in r1["objects"])), "quantities": {k: v["value"] for k, v in q.items()}, "check": chk,
                          "width_px": r1["width_px"], "height_px": r1["height_px"], "bytes": r1["bytes"]}
        out["images"] = rows
        out["image_record_fields"] = {"layout": ["layout_ref の state_key", "layout_ref の physical_key", "layout_ref の env_key"], "presentation": ["view（view_id・種類・大きさ）", "render_version", "sha256", "image_id", "width_px・height_px"],
                                      "views_available": ["top2d"], "views_not_implemented": ["3D（後から足す時は view_id を足し、同じ layout_ref に別の image_id の画像を並べる）"]}
        crit["配置図の 4 種の配置で、描いた ID の一覧が物体の一覧と一致し、数量の行が公開の測定と一致する"] = len(rows) >= 4 and ok_ids and ok_q
        crit["同じ配置を 2 回描いた画像のハッシュが同じ"] = ok_det
        crit["画像の記録に、配置データと提示の条件が別の欄である（image_id は配置の鍵・視点・描画の版から作る）"] = ok_sep
        # --- V18-4 の模擬の対話の本人役への入力と画像の対応
        rd = RUN18 / "runner"
        n_p, bad = 0, 0
        for g, sk, ms, o in RUN.SCENARIOS4:
            if o:
                continue
            S = {m: RUN.load_state(rd, g, m) for m in ms}
            img_by_sha = {p["image"]["sha256"]: p for s_ in S.values() for p in s_["proposals"] if p.get("image")}
            for r in RUN.calls(rd, g):
                if r["role"] != "P":
                    continue
                n_p += 1
                p = r["p"]
                if p["current"] == "P000":
                    continue
                pr = img_by_sha.get(p["image_sha"])
                if pr is None or pr["proposal_id"] != p["current"] or len(pr["image"]["ids_drawn"]) != p["n_objects"]:
                    bad += 1
        out["persona_inputs_vs_images"] = {"n_persona_calls": n_p, "n_mismatch": bad}
        crit["V18-4 の模擬の対話の本人役への入力で、画像と物体 ID の一覧がその時点の最新の有効案と一致する（全ての呼び出し）"] = n_p > 0 and bad == 0
        lp = V.load(M.PW / "v13/runs/pw-v13-20261220a/lawn_paving/e_lawn_paving.json")
        out["lawn_paving_1x5"] = {"source": "v13 の全列挙の保存結果（再計算なし）", "saved_file": "pref_weights/v13/runs/pw-v13-20261220a/lawn_paving/e_lawn_paving.json", "saved_keys": sorted(lp)[:12],
                                  "reading": "基準の形（芝生 5 × 舗装 6）では、芝生と舗装の面での通過・中央の舗装のまとまりを同時に満たす組がない。形の候補を足すと一部が両立する（v13 結果書 §4.3）。"
                                             "1 班×5 班で使う形の候補は、方式の結果を見る前に固定し、候補がないことを選択の失敗と分けて数える"}
        u.save_eval("pubenv/e6_env_detail.json", M.head("V18-6", "env_detail（班の説明文からの項目。評価側）", files=FILES_C, results={"groups": ev}))
        pubtxt = J(out)
        crit["評価側の詳細（班の説明文と項目の対応）を共通の記録に書かない"] = not any((ev[g]["concept"] or "###") in pubtxt for g in ev)
        u.save("v6/v6_env.json", M.head("V18-6", "environment_and_presentation（案。送信 0 回）", files=FILES_C, results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1)))
        u.criteria = crit
        u.findings = [f"配置図 {len(rows)} 種: ID・数量・再現性・記録の欄を確認", f"本人役への入力 {n_p} 件で画像と最新の有効案の不一致 {bad}", "公開環境は全ての組に E13_base を使う案（組ごとの環境は作っていない）"]
        u.unverified = ENV_COND["not_done"]
    M.show(crit)
    print(json.dumps(out["groups"], ensure_ascii=False)[:600])
    print(json.dumps({k: {kk: v[kk] for kk in ("ids_drawn", "types", "quantities")} for k, v in rows.items()}, ensure_ascii=False)[:1500])


COMMANDS["env"] = cmd_env


# ==================================================================================== V18-7: 費用と時間（正式入力相当の本文・画像。送信しない）
PRICE18 = {"conservative": {"in_per_m": 2.50, "out_per_m": 10.00, "note": "台帳の保守的な計上（入力を全てキャッシュなしの高い方の単価で数える。v17 と同じ）"},
           "official_recheck": {"in_per_m": 2.00, "cached_in_per_m": 0.10, "out_per_m": 10.00, "cache_write_30min_per_m": 2.50, "regional_surcharge": 0.10, "long_context_over_272k": {"in_per_m": 4.00, "out_per_m": 15.00},
                                "source": "v17 の 2026-12-21 の公式資料の再確認（v17 結果書 §6）。v18 では新しい照会をしていない。実行前に再確認する"}}
LIMITS18 = {"P": {"model": "gpt-6.2-sol", "max_completion_tokens": 1000, "reasoning_effort": "low", "n_images": 2}, "I": {"model": "gpt-6.2-sol", "max_completion_tokens": 1200, "reasoning_effort": "low", "n_images": 0},
            "FH": {"model": "（未定）", "max_completion_tokens": 1500, "n_images": 0, "note": "FH のモデル・出力の上限は未固定（v14 の仮定のまま）"}, "max_attempts_per_call": 2, "image_token_bound": 3000,
            "stop": ["課金不明は自動で再試行せず留保（通算 2 回で以後の対話を始めない）", "累積の試行・費用の上限を超える試行は送る前に止める", "予約だけで応答の記録がない試行は再開で送り直さない", "台帳の印と合わなければ再開しない", "境界の検査に落ちた本文は送らない"]}
PERSONA18_EXTRA = ("\n出力の reaction は全員に見える明示の反応です。choice は accept（そのまま受け入れる）・conditional_accept（条件つきで受け入れる）・request_change（変えてほしい）・hold（決められない）のどれか、"
                   "to はその反応の対象の案の ID（proposals の proposal_id）です。まだ案がない時は reaction を null にしてください。")


def _bound(messages, n_images, image_tokens=3000):
    return len(json.dumps(messages, ensure_ascii=False).encode("utf-8")) + 16 * len(messages) + 64 + image_tokens * n_images


def rebuild_inputs(run_dir, group, method):
    """保存した状態から、各呼び出しの入力（本人役・I′・FH）を作り直す。作り直した入力のハッシュが、実行時に記録した入力のハッシュと合うことを確かめる（合った呼び出しだけを見積りに使う）。"""
    import spatial_step2_pw_v18_run as RUN
    from plaza_backend.consensus_w13 import fh13 as FH13
    from plaza_backend.consensus_w13 import roles13 as RL13
    from plaza_backend.consensus_w14 import runner14 as RN14
    from plaza_backend.consensus_w16 import iprime16 as IP16
    from plaza_backend.consensus_w18 import runner18 as RN18
    from plaza_backend.consensus_w6 import persona6 as PS6
    E = RUN.env18()
    s = RUN.load_state(run_dir, group, method)
    img_b = RUN.image_bytes18(run_dir)
    rows = []
    n_rounds = max(u["round"] for u in s["utterances"]) + 1
    for k in range(n_rounds):
        props = s["proposals"][:k]                                    # 巡 k の反応の時点で提示済みの試行（巡 k の後に k+1 個目ができる）
        valid = [p for p in props if p["valid"]]
        lv = valid[-1] if valid else None
        pv = props[-1] if props else None
        shown = lv["state"] if lv else E["st0"]
        hist = [{"speaker": u["person"], "text": u["text"], "reaction": u.get("reaction_choice"), "reaction_to": u.get("reaction_to")} for u in s["utterances"] if u["round"] < k]
        pub_props, nv = [], 0
        for i, p in enumerate(props, 1):
            pub_props.append({"proposal_id": p["proposal_id"], "attempt_index": i, "valid": p["valid"], "notice": RN18.public_notice18(p), "changes": p.get("public_changes"), "quantities": p.get("public_quantities")})
        if lv is not None:
            row = lv["image"]
            b = img_b(row)
            img = {"label": f"全員に見えている現在の配置図（{lv['proposal_id']}）", "png_base64": __import__("base64").b64encode(b).decode("ascii"), "sha256": row["sha256"], "image_id": row.get("image_id")}
        else:
            ip = next((Path(run_dir) / "images" / group).glob("P000_*.png"))
            b = ip.read_bytes()
            img = {"label": "全員に見えている現在の配置図（初期の配置 P000）", "png_base64": __import__("base64").b64encode(b).decode("ascii"), "sha256": hashlib.sha256(b).hexdigest(),
                   "image_id": f"{__import__('plaza_backend.consensus_w14.keys14', fromlist=['x']).state_key(__import__('plaza_backend.consensus_w.scene_w', fromlist=['x']).State.from_json(E['st0']))[:12]}:top2d:pw-render-v18"}
        la = None if pv is None else {"proposal_id": pv["proposal_id"], "valid": pv["valid"], "notice": RN18.public_notice18(pv)}
        public = {"scene": E["public_scene"], "utterances": hist, "proposals": pub_props, "current_proposal_id": lv["proposal_id"] if lv else "P000", "latest_attempt": la, "objects": RUN.objects(shown), "quantities_now": RUN.quantities(shown),
                  "image": img, "turn": {"kind": "opening" if k == 0 else "reaction", "proposal_index": len(props)}}
        for u in [u for u in s["utterances"] if u["round"] == k]:
            body = RL13.persona_input(u["person"], RUN.MOCK_PRIVATE18[u["person"]], public)
            sha = RL13.sha(RN14.for_check(body))
            txt = json.loads(json.dumps(RN14.for_check(body), ensure_ascii=False))
            msgs = [{"role": "system", "content": PS6.PERSONA_PROMPT + PERSONA18_EXTRA}, {"role": "user", "content": [{"type": "text", "text": json.dumps(txt, ensure_ascii=False)}, {"type": "text", "text": "[画像1] 自分だけの模式図"}, {"type": "text", "text": "[画像2] 現在の公開配置図"}]}]
            rows.append({"role": "P", "round": k, "person": u["person"], "sha_same_as_run": sha == s["call_inputs"].get(f"P:{u['utterance_id']}"), "text_bytes": len(json.dumps(msgs, ensure_ascii=False).encode("utf-8")), "bound": _bound(msgs, 2)})
        if method != "FH":
            labels = [p["proposal_id"] for p in valid]
            base = lv["proposal_id"] if lv else "P000"
            for u in [u for u in s["utterances"] if u["round"] == k and u["text"]]:
                prior = [{"person": x["person"], "text": x["text"], "base_proposal_id": x.get("about") or "P000"} for x in s["utterances"] if x["text"] and (x["round"] < k or (x["round"] == k and x["utterance_id"] < u["utterance_id"]))]
                ctx, _ = IP15.context15(prior)
                objs = IP15.objects15(shown, E["scopes"], E["sc"].spec)
                pay = IP15.build_user_payload15(u["text"], u["person"], base, E["vocab15"], ["P000"] + labels, ctx, objs)
                body = RL13.iprime_input(u["text"], u["person"], base, pay, ["P000"] + labels, objs)
                msgs = [{"role": "system", "content": IP16.SYSTEM_PROMPT16}, {"role": "user", "content": json.dumps(pay, ensure_ascii=False)}]
                rows.append({"role": "I", "round": k, "person": u["person"], "sha_same_as_run": RL13.sha(RN14.for_check(body)) == s["call_inputs"].get(f"I:{u['utterance_id']}"), "text_bytes": len(json.dumps(msgs, ensure_ascii=False).encode("utf-8")), "bound": _bound(msgs, 0)})
        if method == "FH" and k < len(s["proposals"]):
            hist2 = [{"round": f"round{u['round']}", "speaker": u["person"], "text": u["text"], "reaction": u.get("reaction_choice"), "reaction_to": u.get("reaction_to")} for u in s["utterances"] if u["round"] <= k]
            fpp = [{k_: (RN18.public_notice18(p) if k_ == "notice" else v) for k_, v in p.items() if k_ in RN18.FH_PUBLIC_KEYS} for p in props]
            inp = FH13.public_input(E["sc"], shown, hist2, fpp, k, lv["proposal_id"] if lv else "P000", lv["proposal_id"] if lv else None)
            msgs = [{"role": "system", "content": FH13.CONTRACT}, {"role": "user", "content": json.dumps(inp, ensure_ascii=False)}]
            rows.append({"role": "FH", "round": k, "person": None, "sha_same_as_run": RL13.sha(RN14.for_check(inp)) == s["call_inputs"].get(f"FH:round{k}"), "text_bytes": len(json.dumps(msgs, ensure_ascii=False).encode("utf-8")), "bound": _bound(msgs, 0),
                         "has_reason": "reason" in json.dumps(fpp, ensure_ascii=False)})
    return rows, s


EST_COND = {
    "purpose": "本比較の候補について、正式入力相当の本文・画像を使って、役割別の入力・出力・呼び出し数・最大試行・見積りと上限・停止条件・計算時間を整理する（送信しない）",
    "inputs": "V18-4 の模擬の対話（台本 max: 受容なし・10 試行。FH と B）の保存した状態から、各呼び出しの入力を作り直し、実行時に記録した入力のハッシュと合うことを確かめてから、要求本文の大きさを測る",
    "bound_rule": "入力トークンの上界＝要求本文（画像を除く）の UTF-8 バイト数＋メッセージごとに 16＋1 送信 64＋画像 1 枚 3,000（R2・v14 と同じ bytes-upper-bound-v1）",
    "plans": {"natural_FH_A_B": "2 場面 × 2 反復 × FH・A・B＝12 対話（初発と I′ の初回の解釈を共有）", "natural_FH_B": "2 場面 × 2 反復 × FH・B＝8 対話", "controlled_cs": "固定履歴の CS0・CS1 × A・B・E（計算だけ。API なし）"},
    "levels": {"upper": "全ての論理呼び出しが 2 試行・入力は対話の中の最大の上界・出力は上限いっぱい・保守的な単価", "conservative": "1 試行・入力は上界の平均・出力は上限いっぱい・保守的な単価",
               "reference": "1 試行・入力は上界の平均 × 0.254（v17 の I′ の実測の比。本人役・FH には実測がなく同じ比を仮に使う）・出力は I′ 166（v17 の実測の平均）／本人役 200・FH 400（仮定）・公式の単価（キャッシュなし）"},
    "criteria": ["作り直した入力のハッシュが、実行時に記録した入力のハッシュと全ての呼び出しで合う", "役割別の入力の上界（最小・平均・最大）と出力の上限・呼び出し数・最大試行を出す", "3 つの水準の見積りと、停止条件・上限の案を出す",
                 "計算時間（候補生成・選択・描画・通信の待ちの仮定）を内訳つきで出す", "FH の入力に未公開の理由がない状態で測る", "単価は v17 の同日の公式資料の再確認を使い、実行前の再確認を残す"],
    "not_done": ["境南の班の組の実際の場面での測定（公開環境が未作成のため E13_base・模擬の 2 人で測る）", "本人役の 1 枚目の画像（自分の模式図）は模擬（大きさは 3,000 トークンの上界で数える）", "FH のモデルと出力の上限の固定"],
}


def cmd_estimate(a):
    import spatial_step2_pw_v18_run as RUN
    M.conditions("V18-7_estimate", EST_COND)
    t0 = time.time()
    rd = RUN18 / "runner"
    crit, out = {}, {}
    rows = {}
    for m in ("FH", "B"):
        rows[m], _ = rebuild_inputs(rd, "max", m)
    allr = [r for m in rows for r in rows[m]]
    crit["作り直した入力のハッシュが、実行時に記録した入力のハッシュと全ての呼び出しで合う"] = bool(allr) and all(r["sha_same_as_run"] for r in allr)
    st = lambda xs: {"n": len(xs), "min": min(xs), "mean": round(sum(xs) / len(xs), 1), "max": max(xs)}  # noqa: E731
    sizes = {role: {"bound_tokens": st([r["bound"] for r in allr if r["role"] == role]), "text_bytes": st([r["text_bytes"] for r in allr if r["role"] == role]),
                    "by_round": {str(k): max(r["bound"] for r in allr if r["role"] == role and r["round"] == k) for k in sorted({r["round"] for r in allr if r["role"] == role}) if k in (0, 5, 9, 10)}} for role in ("P", "I", "FH")}
    out["sizes"] = sizes
    calls = {"natural_FH_A_B": {"P": 248, "I": 168, "FH": 40, "dialogues": 12}, "natural_FH_B": {"P": 168, "I": 88, "FH": 40, "dialogues": 8}, "controlled_cs": {"P": 0, "I": 0, "FH": 0, "dialogues": 0}}
    out["calls"] = {k: dict(v, max_attempts={r: 2 * v[r] for r in ("P", "I", "FH")}, rule="1 対話は初案込み最大 10 試行・11 巡の発話（2 人）。初発は FH・A・B で共有、I′ の初回の解釈は A・B で共有") for k, v in calls.items()}
    crit["役割別の入力の上界（最小・平均・最大）と出力の上限・呼び出し数・最大試行を出す"] = all(sizes[r]["bound_tokens"]["n"] > 0 for r in sizes) and all(k in out["calls"] for k in calls)
    pc, po = PRICE18["conservative"], PRICE18["official_recheck"]
    ref_out = {"P": 200, "I": 166, "FH": 400}
    per = {r: {"upper_per_attempt": round((sizes[r]["bound_tokens"]["max"] * pc["in_per_m"] + LIMITS18[r]["max_completion_tokens"] * pc["out_per_m"]) / 1e6, 5),
               "conservative": round((sizes[r]["bound_tokens"]["mean"] * pc["in_per_m"] + LIMITS18[r]["max_completion_tokens"] * pc["out_per_m"]) / 1e6, 5),
               "reference": round((sizes[r]["bound_tokens"]["mean"] * 0.254 * po["in_per_m"] + ref_out[r] * po["out_per_m"]) / 1e6, 5)} for r in ("P", "I", "FH")}
    out["per_call_usd"] = per
    plans = {}
    for k, v in calls.items():
        up = sum(2 * v[r] * per[r]["upper_per_attempt"] for r in ("P", "I", "FH"))
        cons = sum(v[r] * per[r]["conservative"] for r in ("P", "I", "FH"))
        ref = sum(v[r] * per[r]["reference"] for r in ("P", "I", "FH"))
        plans[k] = {"upper_usd": round(up, 2), "conservative_usd": round(cons, 2), "reference_usd": round(ref, 2), "reference_with_regional_surcharge_usd": round(ref * 1.1, 2),
                    "suggested_stop_cap_usd": None if not cons else round(cons * 1.25, 2), "by_role_conservative": {r: round(v[r] * per[r]["conservative"], 2) for r in ("P", "I", "FH")}}
    out["plans"] = plans
    out["prices"], out["limits"] = PRICE18, LIMITS18
    out["cache_note"] = "見積りはキャッシュの読み出しの割引を数えない（参考の水準も入力は全てキャッシュなし）。v17 の I′ 単独では入力の 68% がキャッシュの読み出しだった。キャッシュの書き込みの料金・地域の加算・長い入力（272K 超。今回の最大の上界は超えない）の扱いは実行前に確かめる"
    crit["3 つの水準の見積りと、停止条件・上限の案を出す"] = all(p["upper_usd"] >= p["conservative_usd"] >= p["reference_usd"] for p in plans.values()) and bool(LIMITS18["stop"])
    # --- 時間
    summ = {g: V.load(rd / "summaries" / f"{g}.json") for g in ("max", "exact4", "early")}
    tb = summ["max"]["methods"]["B"]["timing_sec"]
    tf = summ["max"]["methods"]["FH"]["timing_sec"]
    n_sel = 10
    cs_out = sorted((RUN18 / "v5").glob("v5_cs*.json"))
    cs_sec = V.load(cs_out[-1])["results"]["histories"]["H_dev"]["sec"] if cs_out else None
    comm = {"P": 4.0, "I": 3.2, "FH": 8.0}
    out["time"] = {"measured_mock_dialogue_B_10_attempts_sec": tb, "measured_mock_dialogue_FH_10_attempts_sec": tf, "support_selection_per_attempt_sec": round(tb.get("support_selection", 0) / n_sel, 1), "render_per_proposal_sec": round(tb.get("render", 0) / n_sel, 2),
                   "controlled_cs_sec": cs_sec, "communication_wait_assumed_sec_per_call": dict(comm, basis="I′ は v17 の実測の中央値 3.2 秒。本人役は R2 の実測に近い仮定、FH は長い入力のための仮定（実測なし）"),
                   "by_plan_hours": {k: {"communication_sequential": round(sum(v[r] * comm[r] for r in ("P", "I", "FH")) / 3600, 2),
                                         "support_selection": round({"natural_FH_A_B": 8, "natural_FH_B": 4, "controlled_cs": 0}[k] * tb.get("support_selection", 0) / 3600, 2),
                                         "note": "支援処理の時間は、A・B の対話 1 本（10 試行）の実測 × 対話の本数。対話を並べれば短くなる"} for k, v in calls.items()},
                   "breakdown_note": "支援処理の 1 試行の時間は、公開履歴の全体の解釈し直し＋候補生成＋測定＋選択（候補生成と測定は選択の時間に含まれる。分けた実測は v14 の結果書 §9）。評価（evaluate18）は共通の候補の列挙 1 回あたり約 10 秒"}
    crit["計算時間（候補生成・選択・描画・通信の待ちの仮定）を内訳つきで出す"] = bool(tb) and "support_selection" in tb
    crit["FH の入力に未公開の理由がない状態で測る"] = not any(r.get("has_reason") for r in rows["FH"])
    crit["単価は v17 の同日の公式資料の再確認を使い、実行前の再確認を残す"] = "実行前に再確認" in PRICE18["official_recheck"]["source"]
    out["v14_comparison"] = {"v14_plan4": {"reference_usd": 10.44, "padded_usd": 40.37, "limit_upper_usd": 50.28, "sizes_upper_tokens": {"P_round10": 14055, "I": 13208, "FH_round9": 57805}},
                             "note": "v14 の本人役の入力は正式の形ではなく、FH の入力は自分の理由を含んでいた。v18 は本人役に提案の数量・物体の一覧を足し、I′ に公開の履歴と物体を足し、FH から理由を除いた"}
    out["api_delegation"] = "既存の API 判断の委任条件（1 回 30 米ドル以上は事前確認）は維持する。今回は金額にかかわらず実送信をしない。v17 の承認は使用済みで、本比較には別の承認が要る"
    rel_, how = M.save_result("v7/v7_estimate.json", M.head("V18-7", "estimate（正式入力相当の本文での費用と時間。送信 0 回）", files=FILES_C, results=out, criteria=crit, all_criteria_met=all(crit.values()), sec=round(time.time() - t0, 1)))
    M.progress_update("V18-7_fake", estimate={"output": f"runs/{M.RUN_ID}/{rel_}", "how": how, "criteria_ok": sum(1 for v in crit.values() if v), "criteria_n": len(crit)})
    M.show(crit)
    print(json.dumps({"sizes": {r: sizes[r]["bound_tokens"] for r in sizes}, "per_call": per, "plans": plans}, ensure_ascii=False)[:1500])
    print(json.dumps(out["time"], ensure_ascii=False)[:900])


COMMANDS["estimate"] = cmd_estimate


# ==================================================================================== V18-8: 本比較の設計案（条件案。正式採用・実行承認ではない）
DESIGN18 = {
    "status": "設計案（未採用）。今回の無送信の確認は本比較の結果ではない。条件案の作成と、正式採用・実行承認は別",
    "separation": {"controlled": "固定した公開履歴での統制比較（計算だけ。同じ履歴・同じ人物別記録の上で、重みの方式と候補集合だけを替える。本人役の反応は観測しない）",
                   "natural": "本人役（LLM）との自然対話（方式ごとに提示案と履歴が分かれる。支援方式の全体の比較）"},
    "controlled": {
        "purpose": "RQ2: 同じ公開履歴・人物別記録で、重みの方式（等重み A・ベイズ更新 B・順位重み E）と候補集合（CS0・CS1）の差が、共有配置の選択・物理量・本人と他者の改善／維持／悪化にどう出るか",
        "roles": {"A_vs_B": "重みの更新の有無", "B_vs_E": "更新の方式", "CS0_vs_CS1": "候補生成の差（共通候補の値が同じことを先に確かめる）"},
        "histories": ["自然対話（下）の保存した公開履歴（公開発話・I′ の保存出力・提示案）を固定履歴に使う（追加の API なし）", "自然対話に現れなかった条件は、方式の結果を見る前に書いた人工の台本で補う（開発用の台本とは別に固定する）"],
        "conditions_needed": {"C1_no_improving_candidate": "本人の重点を改善する候補が共通の候補にない", "C2_compatible": "本人の重点の改善と他者の既充足条件の維持が両立する候補がある", "C3_within_person_tradeoff": "本人の 2 つの希望が候補の上で交換関係にある",
                              "C4_between_person_conflict": "本人の重点の改善が、他者の既充足条件を崩す候補にしかない", "C5_reversed_priority": "同じ希望で比較の向きだけを逆にした対", "C6_temporary_vs_persistent": "今回だけの優先と継続の優先（次巡で戻るか）",
                              "C7_no_comparison": "比較の根拠がない（希望だけ。A・B・E が同じ重みになる基準）"},
        "condition_assignment": "各（履歴・巡・人物）を C1〜C4 のどれに入れるかは、評価側の重点の判定と共通の候補だけで決める（evaluate18。方式の選択結果を使わない）。C5〜C7 は公開発話の形で決める。全ての組合せは実施しない（各条件に 1 つ以上の履歴・巡があればよい）",
        "cells": "履歴 × 巡 × CS（CS0・CS1）× 方式（A・B・E）。同じ CS の中の A・B・E は同じ候補集合",
        "planned_denominator": "（履歴の数）×（選び直す巡）×（人物）。評価可能（重点が決まる・測定できる）→ 機会あり → 本人の改善 → 他者の既充足を保った改善、の連鎖で数える",
        "exclusions": ["重点不明・対象が決まらない・持続性が決まらない・測定不能は、評価可能の分母から除き理由ごとに数える", "改善候補なし・候補不足・探索打切りは機会なしとして別に数える", "他者の既充足 0 件・測定不能は維持成功に含めない",
                       "方式が適用できない巡（B の仮説なし K≥11）は方式の欠測として数える"],
        "primary_metric_candidates": ["A 対 B: 同じ（履歴・巡・CS）で選択が違う割合と、その時の本人の重点・他者の既充足の区分の差", "機会ありの中の『他者の既充足を保った本人の重点の改善』の数（方式ごと）"],
        "secondary": ["重みの差・効用の差の変化・未達数・編集数・同点の数", "重みが変わっても選択が変わらない巡の数（消さずに残す）", "本人の重点が改善しない巡・他者が悪化する巡"],
        "cost": "API 0（計算だけ）",
    },
    "natural": {
        "purpose": "支援方式の全体の比較（FH 対 B）。優先の表明の機会 → 実際の表明 → 抽出 → 人物別記録 → 重み → 配置の変更 → 本人と他者の反応、の各段を分けて追う（RQ2 の経路と RQ3 の探索）",
        "center": "FH 対 B（2 場面 × 2 反復 × 2 方式＝8 対話）",
        "A_inclusion": {"need": "自然対話では方式ごとに提示案と履歴が分かれるので、A 対 B の差は重みの更新だけの差にならない。重みの更新の効果は統制比較（同じ履歴）で見る。A を自然対話に入れる利点は、更新のない提案方式の対話全体の基準（FH 対 A・A 対 B）が得られること",
                        "recommendation": "中心は FH 対 B の 8 対話。A は任意（費用と時間が許せば 12 対話）。A を入れない場合も、B の対話の保存履歴の上で A・E の選択を無送信で出す（非提示の選択で、反応は観測しない）"},
        "scenes": {"candidates": ["境南 1 班 × 3 班", "境南 1 班 × 5 班"], "regression_only": "3 班 × 4 班（既存の問題の回帰確認。本比較の分母に入れない）", "note": "1〜4 班は実資料由来、5〜7 班は AI 合成案。公開環境は全ての組に同じもの（班の理想図から作らない）"},
        "per_dialogue": "初案込み最大 10 提案試行。最終の反応を取ってから終える。全員の明示受容（最新の有効案）で早期終了。第 4 試行の後・第 4 有効案の後の状態を保存",
        "tracked": ["優先の表明の機会（本人の公開の希望が 2 つ以上あるか。評価側）", "実際の表明（公開発話の比較・重点の語。評価側の語の規則）", "抽出（I′ の構造化出力。B だけ）", "人物別記録・重み（B だけ）", "配置の変更（提示案の物理量）", "本人と他者の反応（明示反応・発話）",
                    "他者の希望を取り入れた発言・代替案・譲歩と、配置への反映・受容（RQ3 の探索。評価側の読み）"],
        "rules": ["比較の表明が自然に出なかった対話・巡も結果として残す（分母に入れ、表明なしとして数える）", "未提示の案への反応は推定しない", "独立照合で実行時の履歴を遡って変えない", "技術失敗・課金不明で止まった対話は未完了として数え、差し替えない"],
        "planned_denominator": "対話 8（または 12）。巡 × 人物ごとの区分は、試行の数（最大 10）で決まる。無効案・合意案なし・早期終了・未実行は区分して数える",
        "primary_metric_candidates": ["共通の独立評価（evaluate18）の『他者の既充足を保った本人の重点の改善』の数（機会ありの中。方式ごと）", "終了の種類（全員の明示受容・最大試行）と試行の数"],
        "secondary": ["最終の有効案での評価側の条件の充足（人物ごと）", "優先の表明の機会に対する実際の表明・抽出・重みへの反映の数", "無効案・合意案なし・技術失敗の数"],
    },
    "fixing_confirmation_conditions": ["場面（班の組）・反復の数・人物の私的資料の版・公開環境と候補集合（CS1 を使う時は足す形）・指示文と版・終了規則・試行と費用の上限・評価の規則と分母を、実行の前に条件書に保存し、ハッシュを承認記録に入れる",
                                       "開発用の条件（E13_base の人工の台本・v17 の 60 発話・v13 の開発用の 2 人）で見た方式の結果から、場面・条件を選ばない", "確認用の公開環境を足す時（班の組の環境・屋根と机の置き場など）は、方式の結果を見る前に足す"],
    "decisions_needed": ["公開の明示反応の欄（choice・to）を本人役の正式な出力に足し、共通の終了判定に使うか（開発設定のまま検証した）", "自然対話に A を入れるか", "FH のモデルと出力の上限", "確認用の場面を 1 班×3 班・1 班×5 班にするか、公開環境に何を足すか（CS1 の形・屋根と机の置き場）",
                         "統制比較の主指標と、S0（基準）・S2（感度）の扱い", "B の仮説なし（K≥11）の扱い", "数量の条件・対象の記録・今回だけの譲歩の依頼（v18 の別版）と、I′ v18 の指示文の案を採るか（採るなら別の発話での実抽出の確認が要る）",
                         "人の注釈による期待・重点の判定の確認の要否と規模", "A・B の無効な提案（候補なし・適用の失敗）を FH と同じく試行として続けるか"],
}


def cmd_design(a):
    with M.Unit("V18-8_design", files=FILES_C, impl_files=IMPL_C, implemented="本比較の設計案（統制比較と自然対話の分離・条件・分母・除外・主指標の案・確認用条件の固定方法・判断事項）") as u:
        est = V.load(sorted((RUN18 / "v7").glob("v7_estimate*.json"))[-1])["results"]
        cs = V.load(sorted((RUN18 / "v5").glob("v5_cs*.json"))[-1])["results"]
        d = json.loads(json.dumps(DESIGN18, ensure_ascii=False))
        d["natural"]["cost_time"] = {"FH_B_8_dialogues": dict(est["plans"]["natural_FH_B"], calls={k: est["calls"]["natural_FH_B"][k] for k in ("P", "I", "FH")}, hours=est["time"]["by_plan_hours"]["natural_FH_B"]),
                                     "FH_A_B_12_dialogues": dict(est["plans"]["natural_FH_A_B"], calls={k: est["calls"]["natural_FH_A_B"][k] for k in ("P", "I", "FH")}, hours=est["time"]["by_plan_hours"]["natural_FH_A_B"]),
                                     "A_added_cost": {k: round(est["plans"]["natural_FH_A_B"][k] - est["plans"]["natural_FH_B"][k], 2) for k in ("upper_usd", "conservative_usd", "reference_usd")},
                                     "note": "E13_base・模擬の 2 人の入力で測った見積り。単価は v17 の同日の公式資料の再確認で、実行前に再確認する。承認は別（v17 の承認は使用済み）"}
        d["controlled"]["time"] = {"measured_dev_histories_sec": {k: v["sec"] for k, v in cs["histories"].items()}, "note": "開発用の人工の履歴での実測（CS0 は 1 巡あたり 10〜20 秒、CS1 は候補が 2〜4 倍）"}
        d["controlled"]["dev_check"] = {"where": f"runs/{M.RUN_ID}/v5/v5_cs.json", "note": "開発用の履歴での機構の確認（本比較の結果ではない）"}
        crit = {"統制比較と自然対話を分け、それぞれの目的・規模・予定の分母・除外・主指標の案・無効案／未実行／早期終了の扱いがある": all(k in d["controlled"] for k in ("purpose", "planned_denominator", "exclusions", "primary_metric_candidates")) and all(
                    k in d["natural"] for k in ("purpose", "planned_denominator", "rules", "primary_metric_candidates")),
                "統制比較の必要な条件（改善候補なし・両立可能・本人内／人物間の競合・優先の逆転・一時と継続）が並び、条件の割り当てが方式の結果を使わない": len(d["controlled"]["conditions_needed"]) >= 6 and "方式の選択結果を使わない" in d["controlled"]["condition_assignment"],
                "自然対話に A を入れる必要性と費用の検討がある": "A_added_cost" in d["natural"]["cost_time"] and "recommendation" in d["natural"]["A_inclusion"],
                "確認用条件の固定方法と、残る判断事項がある": len(d["fixing_confirmation_conditions"]) >= 3 and len(d["decisions_needed"]) >= 6,
                "設計案であり、正式採用・実行承認ではないと明記する": "未採用" in d["status"]}
        u.save("v8/v8_design.json", M.head("V18-8", "comparison_design_proposal（設計案。未採用）", files=FILES_C, results=d, criteria=crit, all_criteria_met=all(crit.values())))
        u.criteria = crit
        u.findings = ["設計案: 統制比較（計算だけ）と自然対話（FH 対 B の 8 対話を中心、A は任意）", f"自然対話の見積り（保守）: 8 対話 {d['natural']['cost_time']['FH_B_8_dialogues']['conservative_usd']} 米ドル・12 対話 {d['natural']['cost_time']['FH_A_B_12_dialogues']['conservative_usd']} 米ドル"]
        u.unverified = ["設計案の採否（著者・指導教員の判断）", "確認用の場面の公開環境"]
    M.show(crit)
    print(json.dumps(d["natural"]["cost_time"], ensure_ascii=False)[:1200])


COMMANDS["design"] = cmd_design
