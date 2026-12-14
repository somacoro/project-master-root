"""pw-dev-v0 の後続の診断（pw-followup-v1、2026-12-14）。実API・実LLMは使わない。

  python analysis/spatial_step2_pw_followup.py prereg   # 新しい無料確認の定義（E方式・十分性の例・尺度の感度・集約の変種・掃引）を結果を見る前に固定
  python analysis/spatial_step2_pw_followup.py diag     # 定義が固定と一致すれば実行（不一致なら拒否）

入力: runs/pw-confirm-20261214a の保存結果（P001・P002 候補 808件・人物別記録・重み・選択・評価用選好・保持ペア）。
      v0 のコード（plaza_backend/consensus_w/・analysis/spatial_step2_pw.py）は変えない。評価用選好は保存済み truths.json を固定して読む
      （evaluator_truths() は場面の正規化を参照するので、支援側の尺度を変える感度分析で再生成しない）。
出力: runs/pw-followup-20261214a/diag_*.json（支援側と評価側の値を並べた分析結果。分析者用で、支援側の入力には戻さない）。
区分: §2〜§4・§6 の集計は保存結果からの事後の探索的分析。§5 の十分性の例と E 方式は、この prereg で事前に定義を固定した小さな確認。
"""
import copy
import hashlib
import itertools
import json
import math
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ.setdefault("PLAZA_API_DISABLED", "1")

import numpy as np  # noqa: E402

import spatial_step2_pw as PW  # noqa: E402
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import evaluate_w as EW  # noqa: E402
from plaza_backend.consensus_w import evidence as EV  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import scenes_pw as SP  # noqa: E402
from plaza_backend.consensus_w import select as SL  # noqa: E402
from plaza_backend.consensus_w import weights as WT  # noqa: E402
from plaza_backend.consensus_w.wishset import WishStore  # noqa: E402
from plaza_backend.consensus_w1 import sufficiency as SU  # noqa: E402

OUT = PW.OUT
RUN = OUT / "runs" / PW.CONFIRM_RUN
FU = OUT / "runs" / "pw-followup-20261214a"
PREREG = OUT / "protocol" / "prereg_pw_followup.json"
SCN = {"sk_center_coexist": SP.sk_center_coexist, "sk_center_limited": SP.sk_center_limited, "sk_split_path": SP.sk_split_path}
SNAME = {"sk_center_coexist": "中央・両立しうる", "sk_center_limited": "中央・狭い", "sk_split_path": "東西二広場"}
G3_ITEMS = ["event_area", "seats", "rest_seats"]
G4_ITEMS = ["lawn_area", "seats"]
PRIOR = {"V2_lawn_first": "lawn_area", "V3_seats_first": "seats"}
OTHER = {"lawn_area": "seats", "seats": "lawn_area"}
CONDS = list(PW.CONDITIONS)

# ==================================================================================== 事前に固定する定義（結果を見る前）
DEFINITIONS = {
    "version": "pw-followup-defs-v1",
    "fixed_at_note": "2026-12-14。§5 の十分性の例と §4 の E 方式は、この定義を保存してから計算する。§2〜§4・§6 の保存結果の集計は事後の探索的分析",
    "method_E": {
        "name": "E_fixed_rank",
        "rule": "明示された順序の線形拡大ごとに小西 式9 の順位重み (n−r+1)/Σ を当て、線形拡大の平均を取る（2項目・1比較なら上位 2/3・下位 1/3）。"
                "比較がない・矛盾して線形拡大がないときは等重み。学習・評価結果への適合はしない。事後分布を持たない点で C（式9の順位仮説の事後平均）と異なる",
        "two_item_weights": {"preferred": 2 / 3, "over": 1 / 3},
    },
    "heldout_outcomes": "正解・誤り・同点・保留・評価不能（|ΔU*|<0.005）。判定可能率 = (正解+誤り)/(全組−評価不能)。同じ150組を方式・模擬重みの間で再利用するので独立標本として数えない",
    "scale_sensitivity": {
        "name": "S1_connected_shape_bound",
        "rule": "支援側の正規化の上限だけを、形の上で連結しうる最大値に変える: lawn_area は芝生領域ごとの形の候補の最大面積のうち最大（領域をまたぐ連結を数えない）、"
                "event_area は物体なしの使える範囲（用途 event_uses から通路・植栽を除く）の最大の連結成分。障害物・6m 開口を含めた達成可能性は別",
        "fixed": ["保存済み truths.json（評価用選好）", "保持ペア heldout_pool.json と案対", "P002 候補集合", "基準案 P001", "人物内の重み（A・B）"],
        "scenes": "全3場面（中央の2場面は芝生領域が1つ・使える範囲が連結なので上限は変わらないはず）",
    },
    "aggregation_variants": {
        "G4_only": "G4 の効用だけ（本人単独）", "G3_only": "G3 の効用だけ", "mean_only": "mean_p D_p（smoothmax なし）",
        "current": "mean_p D_p + smoothmax_τ(D)（compromise-v1、τ=0.05）", "smoothmax_only": "smoothmax_τ(D) だけ",
        "no_edit_cost": "現行の集約で λ_edit=0",
        "note": "代表条件（明示優先 V2・V3、A・B）だけ。人物間の重みは等しいまま。採用の変更ではない",
    },
    "weight_sweep": {"items": ["lawn_area", "seats"], "w_lawn": [round(0.05 * i, 2) for i in range(1, 20)],
                     "note": "人工的な掃引（本人の推定値ではない）。発話由来の点 A 0.5・C 0.556・B 0.633・E 0.667 は別に示す"},
    "identification_categories": {
        "a_invariant": "G4 単独の第一候補が掃引の全点で同じ（優先順位にかかわらず同じ案が望ましい）",
        "b_alone_changes": "G4 単独の第一候補が重みで変わる",
        "c_shared_changes": "人物間集約後の共有案も重みで変わる",
        "d_alone_only": "G4 単独では変わるが、集約後の共有案は掃引の全点で同じ",
    },
    "sufficiency_check": {
        "rule": "suff-cap-v1（γ=0。基準量までは元の s、超える分の追加利益を0にする。重みは変えない）。対照 suff-as-weight-drop（ρ=0.5、採用しない）",
        "base": "P001（各場面の保存済み初案）。十分性の基準量は P001 の公開の特徴量",
        "scenes": ["sk_center_limited", "sk_split_path"],
        "candidates": "保存済み P002 候補（変更しない）",
        "persons": "G3 は入力段階の3発話のまま（追加発話なし）。G4 は入力段階の後に下の発話を1つ",
        "utterances": {
            "U1_suff": "座席は今の数で十分です",
            "U2_suff_then_lawn_first": "座席は今の数で十分です。座席を増やすことより芝生を広くすることを重視したい",
            "U3_lawn_first_only": "座席を増やすことより芝生を広くすることを重視したい",
        },
        "weights": "A（等重み）と B（consensus_w の事後分布の期待重み）。十分性は重みを動かさない",
        "metrics": ["G4 単独・共有の第一候補と順位", "選んだ編集を Scene に適用した物理量（再計算）", "支援側の推定効用", "評価側の模擬効用（保存済み truths）",
                    "G3 の各項目の維持", "十分性の基準量を下回ったか"],
        "status": "機構の動作確認（研究者が模擬の真の選好を知ったうえで書いた発話）。有効性の証拠にしない。結果を見て発話・規則・γ を変えない",
    },
    "edit_extension_check": {
        "rule": "保存済み P001 から max_edits=3 で候補を作り直し（探索的。v0 の候補集合・権限は変えない）、"
                "本人の重点項目の改善と G3 の3項目の維持を両立する候補が存在するかを数える",
        "scenes": ["sk_center_limited", "sk_split_path", "sk_center_coexist"],
    },
    "central_zone_proxy": {
        "label_based": "場面の領域のうちラベル『中央』を持つ芝生領域の最大の形の候補の外接矩形（中央の2場面だけ。東西二広場には該当がなく未解決）",
        "middle_third": "敷地の中央 1/3 × 1/3 の矩形（全場面。研究者の設定する代理の範囲）",
        "measure": "イベントに使える最大連結成分のうち、その範囲に入るセルの面積（探索的。支援側の評価には使わない）",
    },
}


def defs_sha():
    return hashlib.sha256(json.dumps(DEFINITIONS, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def file_sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def jdump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


# ==================================================================================== 保存結果の読み込みと採点
def saved(sid):
    scene = SW.Scene(SCN[sid]())
    sup, evd = RUN / "support" / sid, RUN / "evaluator_only" / sid
    c2 = load(sup / "candidates_P002.json")["candidates"]
    tr = load(sup / "ab_trace.json")
    return {"scene": scene, "c2": c2, "tr": tr, "truths": load(evd / "truths.json"), "pool": load(evd / "heldout_pool.json"),
            "heldout": load(evd / "heldout_eval.json"), "effects": load(evd / "effects.json"), "by_id": {c["cand_id"]: c for c in c2},
            "P001_cand": "C2_000"}


def pm_from_saved(tr, cond, mode):
    return {p: {"weights": dict(w), "scopes": {}} for p, w in tr["conditions"][cond]["weights"][mode].items()}


def score_rows(ev, cands, pms, agg=None, lam=1e-4, suff=None, gamma=0.0):
    """select.score と同じ式・同じ丸め・同じ並べ方（今回の V1〜V5 には操作目標がない）。suff: {(人物, 項目): 基準量}。"""
    agg = agg or dict(SL.SETTINGS["aggregation"])
    persons = sorted(p for p, m in pms.items() if m["weights"])
    rows = []
    for c in cands:
        per = {}
        for p in persons:
            w = pms[p]["weights"]
            s = {}
            for k in w:
                if suff and (p, k) in suff:
                    n = ev.norm_for(k)
                    s[k] = SU.s_capped(lambda v, n=n: SL.s_value(v, n["lo"], n["hi"]), ev.value(c, k), suff[(p, k)], gamma)
                else:
                    s[k] = ev.s(c, k)
            U = sum(w[k] * s[k] for k in s)
            per[p] = {"s": {k: round(v, 6) for k, v in s.items()}, "U": round(U, 9), "D": round(1.0 - U, 9)}
        Ds = [per[p]["D"] for p in persons]
        F = agg["mean_weight"] * (sum(Ds) / len(Ds)) + agg["max_weight"] * SL.smoothmax(Ds, agg["softmax_tau"])
        M = lam * c["n_edits"]
        rows.append({"cand_id": c["cand_id"], "order": c["order"], "n_edits": c["n_edits"], "per_person": per, "F": round(F, 9),
                     "M": round(M, 9), "total": round(F + M, 9), "geom": len(c["features"].get("geometry_violations") or [])})
    rows.sort(key=lambda r: (r["geom"] > 0, r["total"], r["n_edits"], r["order"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    best = rows[0]
    ties = [r["cand_id"] for r in rows if r["geom"] == best["geom"] and r["total"] == best["total"]]
    return {"rows": rows, "chosen": best["cand_id"], "ties": ties, "rank": {r["cand_id"]: r["rank"] for r in rows},
            "by_id": {r["cand_id"]: r for r in rows}}


def feat(c):
    return {k: c["features"][k] for k in SW.FEATURES + ("bench_count",)}


def ops_text(c):
    return PW.ops_text(c["ops"])


def true_u(f, truth):
    return round(EW.true_utility(f, truth), 6)


# ==================================================================================== §2 808候補の分解
def a_candidates(S):
    out = {"unique_candidates": {}, "evaluations_note": "同じ P002 候補集合を 5条件 × 2方式（A・B）× 集約の変種で再利用する。固有候補は場面ごとに1集合",
           "scenes": {}}
    for sid, d in S.items():
        scene, c2, tr = d["scene"], d["c2"], d["tr"]
        ev = SL.Evaluator(scene, tr["normalization"])
        P1 = tr["P001"]["features"]
        out["unique_candidates"][sid] = {"n": len(c2), "meta": tr["candidates_P002"]}
        sc = {"P001": {"cand_id": tr["P001"]["cand_id"], "ops_text": tr["P001"]["ops_text"], "features": P1}, "conditions": {}}
        n_geom = sum(1 for c in c2 if c["features"].get("geometry_violations"))
        for cond in CONDS:
            pr = PRIOR.get(cond)
            row = {"prioritized": pr, "n_candidates": len(c2), "n_geometry_violation": n_geom,
                   "op_goals": tr["conditions"][cond]["op_goals"], "modes": {}}
            if pr:
                imp = [c for c in c2 if c["features"][pr] > P1[pr] + 1e-9]
                g3k = [c for c in imp if all(c["features"][k] >= P1[k] - 1e-9 for k in G3_ITEMS)]
                g4o = [c for c in imp if c["features"][OTHER[pr]] >= P1[OTHER[pr]] - 1e-9]
                both = [c for c in g3k if c["features"][OTHER[pr]] >= P1[OTHER[pr]] - 1e-9]
                row["counts"] = {"prioritized_improved": len(imp), "and_G3_all_maintained": len(g3k),
                                 "and_G4_other_maintained": len(g4o), "and_G3_all_and_G4_other": len(both),
                                 "G3_maintained_ids": [c["cand_id"] for c in g3k]}
                # 物理的に両立しない（どの候補でも重点の改善と G3 の維持が同時に成り立たない）か、候補はあるが選ばれないか
                row["status"] = ("exists_not_chosen" if g3k else "no_candidate_in_set")
            for m in ("A", "B"):
                pm = pm_from_saved(tr, cond, m)
                shared = score_rows(ev, c2, pm)
                assert shared["chosen"] == tr["conditions"][cond]["chosen"][m], (sid, cond, m)
                alone = score_rows(ev, c2, {"G4": pm["G4"]})
                g3a = score_rows(ev, c2, {"G3": pm["G3"]})
                mean_only = score_rows(ev, c2, pm, agg={"mean_weight": 1.0, "max_weight": 0.0, "softmax_tau": 0.05})
                smax_only = score_rows(ev, c2, pm, agg={"mean_weight": 0.0, "max_weight": 1.0, "softmax_tau": 0.05})
                no_cost = score_rows(ev, c2, pm, lam=0.0)
                alone_nc = score_rows(ev, c2, {"G4": pm["G4"]}, lam=0.0)
                best_total = shared["by_id"][shared["chosen"]]["total"]
                near = [r["cand_id"] for r in shared["rows"] if r["total"] - best_total <= 2e-4 + 1e-12]
                mm = {"weights_G4": pm["G4"]["weights"], "weights_G3": pm["G3"]["weights"],
                      "shared": {"chosen": shared["chosen"], "ties": shared["ties"], "ops_text": ops_text(d["by_id"][shared["chosen"]]),
                                 "rank_in_G4_only": alone["rank"][shared["chosen"]], "rank_in_G3_only": g3a["rank"][shared["chosen"]]},
                      "G4_only": {"chosen": alone["chosen"], "ties": alone["ties"], "ops_text": ops_text(d["by_id"][alone["chosen"]]),
                                  "rank_in_shared": shared["rank"][alone["chosen"]], "features": feat(d["by_id"][alone["chosen"]])},
                      "G3_only": {"chosen": g3a["chosen"], "rank_in_shared": shared["rank"][g3a["chosen"]]},
                      "mean_only": {"chosen": mean_only["chosen"], "ties": mean_only["ties"]},
                      "smoothmax_only": {"chosen": smax_only["chosen"], "ties": smax_only["ties"]},
                      "no_edit_cost": {"chosen": no_cost["chosen"], "ties": no_cost["ties"]},
                      "G4_only_no_edit_cost": {"chosen": alone_nc["chosen"], "ties": alone_nc["ties"]},
                      "within_2e-4_of_best": near}
                if pr and row["counts"]["G3_maintained_ids"]:
                    ids = row["counts"]["G3_maintained_ids"]
                    bb = min(ids, key=lambda i: shared["rank"][i])
                    mm["best_simultaneous"] = {"cand_id": bb, "rank_shared": shared["rank"][bb], "rank_G4_only": alone["rank"][bb],
                                               "dF_vs_chosen": round(shared["by_id"][bb]["total"] - best_total, 9),
                                               "ops_text": ops_text(d["by_id"][bb]), "features": feat(d["by_id"][bb])}
                row["modes"][m] = mm
            row["B_vs_A"] = {"shared_same": row["modes"]["A"]["shared"]["chosen"] == row["modes"]["B"]["shared"]["chosen"],
                             "G4_only_same": row["modes"]["A"]["G4_only"]["chosen"] == row["modes"]["B"]["G4_only"]["chosen"]}
            sc["conditions"][cond] = row
        out["scenes"][sid] = sc
    out["unique_total"] = sum(v["n"] for v in out["unique_candidates"].values())
    return out


TRACE_IDS = {"sk_split_path": ["C2_000", "C2_124", "C2_005", "C2_101", "C2_041", "C2_009", "C2_016"],
             "sk_center_limited": ["C2_000", "C2_072", "C2_047"],
             "sk_center_coexist": ["C2_000"]}


def a_trace(S, A):
    """候補ごとの対応付け: 公開発話 → 証拠・人物別記録 → 重み・満足度 → 編集 → 物理量 → 推定効用 → 集約・編集費用 → 順位 → 模擬効用。"""
    out = {}
    for sid, d in S.items():
        scene, c2, tr, truths = d["scene"], d["c2"], d["tr"], d["truths"]
        ev = SL.Evaluator(scene, tr["normalization"])
        P1 = tr["P001"]["features"]
        ids = list(TRACE_IDS[sid])
        for cond in ("V2_lawn_first", "V3_seats_first"):
            for m in ("A", "B"):
                for k in ("shared", "G4_only"):
                    cid = A["scenes"][sid]["conditions"][cond]["modes"][m][k]["chosen"]
                    if cid not in ids:
                        ids.append(cid)
                bs = A["scenes"][sid]["conditions"][cond]["modes"][m].get("best_simultaneous")
                if bs and bs["cand_id"] not in ids:
                    ids.append(bs["cand_id"])
        rows = {}
        for cid in ids:
            c = d["by_id"][cid]
            f = feat(c)
            r = {"cand_id": cid, "ops": c["ops"], "ops_text": ops_text(c), "n_edits": c["n_edits"], "features": f,
                 "delta_vs_P001": {k: round(f[k] - P1[k], 4) for k in SW.FEATURES},
                 "benches_unavailable": c["features"].get("benches_unavailable"),
                 "G3_maintained": {k: f[k] >= P1[k] for k in G3_ITEMS},
                 "true_utility_G3": true_u(f, truths["G3"]), "conditions": {}}
            for cond in ("V1_no_priority", "V2_lawn_first", "V3_seats_first"):
                cc = {}
                for m in ("A", "B"):
                    pm = pm_from_saved(tr, cond, m)
                    sh = score_rows(ev, c2, pm)
                    al = score_rows(ev, c2, {"G4": pm["G4"]})
                    rr = sh["by_id"][cid]
                    cc[m] = {"U": {p: v["U"] for p, v in rr["per_person"].items()}, "s": {p: v["s"] for p, v in rr["per_person"].items()},
                             "F": rr["F"], "M": rr["M"], "total": rr["total"], "rank_shared": sh["rank"][cid], "rank_G4_only": al["rank"][cid]}
                cc["true_utility_G4"] = {t["truth_id"]: true_u(f, t) for t in truths["G4"][cond]}
                r["conditions"][cond] = cc
            rows[cid] = r
        out[sid] = {"P001": P1, "rows": rows,
                    "explicit_tolerance": "未設定（V2・V3 の公開発話に許容条件はない。V4 の譲歩は量が未解決）",
                    "explicit_reaction": "記録なし（本人役の対話を行っていない。反応を仮定して補完しない）"}
    return out


def a_decompose(S, A):
    """P001→P002 の変化（同じ重み）と、等重みに対する更新重みの追加効果、重み自体の変化による効用値の変化を分ける。"""
    out = {}
    for sid, d in S.items():
        tr = d["tr"]
        ev = SL.Evaluator(d["scene"], tr["normalization"])
        res = {}
        for cond in ("V2_lawn_first", "V3_seats_first"):
            pmA, pmB = pm_from_saved(tr, cond, "A"), pm_from_saved(tr, cond, "B")
            xA, xB = tr["conditions"][cond]["chosen"]["A"], tr["conditions"][cond]["chosen"]["B"]
            shA, shB = score_rows(ev, d["c2"], pmA), score_rows(ev, d["c2"], pmB)

            def U(sh, cid, p):
                return sh["by_id"][cid]["per_person"][p]["U"]
            r = {"x_A": xA, "x_B": xB, "persons": {}}
            for p in ("G3", "G4"):
                r["persons"][p] = {
                    "P001_to_P002_same_weights_A": round(U(shA, xA, p) - U(shA, "C2_000", p), 6),
                    "P001_to_P002_same_weights_B": round(U(shB, xB, p) - U(shB, "C2_000", p), 6),
                    "layout_part_B_weights": round(U(shB, xB, p) - U(shB, xA, p), 6),
                    "weight_part_at_x_A": round(U(shB, xA, p) - U(shA, xA, p), 6),
                    "total_UB_xB_minus_UA_xA": round(U(shB, xB, p) - U(shA, xA, p), 6),
                    "note": "total = layout_part（同じ B の重みで案だけ違う）+ weight_part（同じ案 x_A で重みだけ違う）。layout_part=0 なら更新方式の追加効果はない"}
            out.setdefault(sid, {})[cond] = r
    return out


# ==================================================================================== §3 空間的意味・尺度・満足度・集約
def central_zone_masks(scene):
    g = scene.grid
    W, H = scene.W, scene.H
    zones = {"middle_third": g.poly_mask(SW.shape_poly({"type": "rect", "x0": W / 3, "z0": H / 3, "x1": 2 * W / 3, "z1": 2 * H / 3}))}
    lab = [r for r in scene.spec["initial"]["regions"] if "中央" in (r.get("labels") or []) and r["use"] == "lawn"]
    if lab:
        r = lab[0]
        vs = list((r.get("variants") or {}).values()) or [r["shape"]]
        big = max(vs, key=SW.shape_area)
        zones["label_based"] = g.poly_mask(SW.shape_poly(big))
    return zones


def b_spatial(S, A):
    out = {"utterance_map": [], "central_event_proxy": {}}
    any_tr = S["sk_split_path"]["tr"]
    for ent in any_tr["input_phase"]:
        for e in ent["extracted"]:
            t = e.get("target") or {}
            out["utterance_map"].append({
                "utterance_id": ent["utterance_id"], "person": ent["person"], "text": ent["text"], "kind": e["kind"], "span": e["span"],
                "item": t.get("item"), "region_labels_in_text": EV.find_region_labels(e["span"]),
                "region_resolution": t.get("region_resolution"), "region_ids": t.get("region_ids"),
                "count_word": t.get("count_word"),
                "evaluated_as": {"event_area": "敷地全体の『芝生∪舗装−通路・植栽−障害物』で 6m 角が入る開口の最大連結成分の面積（場所の指定は使わない）",
                                 "seats": "3 × 利用可能なベンチ（台数ではない）。利用不可: 芝生上・正面0.6m が塞がれる・通路上など",
                                 "rest_seats": "木から 3.5m 以内の利用可能な座席（seats の部分集合）",
                                 "lawn_area": "芝生（範囲の指定がなければ全芝生領域の和）から障害物を除いた最大連結成分"}.get(t.get("item"))})
    for sid, d in S.items():
        scene = d["scene"]
        zones = central_zone_masks(scene)
        ids = ["C2_000"] + sorted({A["scenes"][sid]["conditions"][c]["modes"][m]["shared"]["chosen"] for c in ("V2_lawn_first", "V3_seats_first")
                                   for m in ("A", "B")} | {A["scenes"][sid]["conditions"][c]["modes"][m]["G4_only"]["chosen"]
                                                           for c in ("V2_lawn_first", "V3_seats_first") for m in ("A", "B")})
        if sid == "sk_split_path":
            ids += [i for i in ("C2_009", "C2_016", "C2_005") if i not in ids]
        rows = {}
        for cid in ids:
            st = SW.State.from_json(d["by_id"][cid]["state"])
            f = scene.features(st)
            m = f["_masks"]["event_cc"]
            rows[cid] = {"event_area_site": f["event_area"],
                         "event_in_zone_m2": {z: round(float((m & zm).sum()) * scene.grid.cell_area, 2) for z, zm in zones.items()},
                         "zone_area_m2": {z: round(float(zm.sum()) * scene.grid.cell_area, 2) for z, zm in zones.items()}}
        out["central_event_proxy"][sid] = {"zones": list(zones), "rows": rows,
                                           "label_based_available": "label_based" in zones}
    return out


def connected_bounds(scene):
    """S1: 形の上で連結しうる上限（障害物を含めた達成可能性ではない）。"""
    st = scene.st
    lawn_each = []
    for r in scene.spec["initial"]["regions"]:
        if r["use"] == "lawn":
            vs = [SW.shape_area(v) for v in (r.get("variants") or {}).values()] or [SW.shape_area(r["shape"])]
            lawn_each.append({"region": r["id"], "max_variant_m2": max(vs)})
    tmp = scene.initial_state()
    m = np.zeros(scene.grid.X.shape, dtype=bool)
    for r in tmp.regions.values():
        if r["use"] in st["event_uses"]:
            for v in ((r.get("variants") or {}).values() or [r["shape"]]):
                m |= scene.grid.poly_mask(SW.shape_poly(v))
            m |= scene._region_mask(r)
    m &= ~scene.use_mask(tmp, ("path", "planting"))
    n_cc, _ = SW.largest_component(m)
    return {"lawn_area_hi_S1": max(x["max_variant_m2"] for x in lawn_each), "lawn_regions": lawn_each,
            "event_area_hi_S1": round(n_cc * scene.grid.cell_area, 4), "event_usable_total": round(float(m.sum()) * scene.grid.cell_area, 4)}


def heldout_counts(pool, pairs_rows, norm, w_by_method, truth, items=("lawn_area", "seats")):
    sv = {h["hid"]: {k: SL.s_value(h["features"][k], norm[k]["lo"], norm[k]["hi"]) for k in items} for h in pool}
    feats = {h["hid"]: h["features"] for h in pool}
    res = {m: {o: 0 for o in EW.RULES["outcomes"]} for m in w_by_method}
    for row in pairs_rows:
        a, b = row["pair"]
        dt = EW.true_utility(feats[a], truth) - EW.true_utility(feats[b], truth)
        for m, w in w_by_method.items():
            dd = sum(w[k] * (sv[a][k] - sv[b][k]) for k in items)
            res[m][EW.classify(dd, dt)] += 1
    return res


def b_scale(S, A):
    out = {}
    for sid, d in S.items():
        scene, tr, c2 = d["scene"], d["tr"], d["c2"]
        b = connected_bounds(scene)
        norm0 = tr["normalization"]
        norm1 = copy.deepcopy(norm0)
        norm1["lawn_area"]["hi"] = b["lawn_area_hi_S1"]
        norm1["event_area"]["hi"] = b["event_area_hi_S1"]
        changed = norm1["lawn_area"]["hi"] != norm0["lawn_area"]["hi"] or norm1["event_area"]["hi"] != norm0["event_area"]["hi"]
        ev0, ev1 = SL.Evaluator(scene, norm0), SL.Evaluator(scene, norm1)
        r = {"bounds": b, "norm_saved": {k: norm0[k]["hi"] for k in norm0}, "norm_S1": {k: norm1[k]["hi"] for k in norm1}, "changed": changed,
             "P001_s_saved": {k: round(SL.s_value(tr["P001"]["features"][k], 0, norm0[k]["hi"]), 4) for k in SW.FEATURES},
             "P001_s_S1": {k: round(SL.s_value(tr["P001"]["features"][k], 0, norm1[k]["hi"]), 4) for k in SW.FEATURES},
             "max_s_in_candidates_saved": {k: round(max(ev0.s(c, k) for c in c2), 4) for k in SW.FEATURES},
             "max_s_in_candidates_S1": {k: round(max(ev1.s(c, k) for c in c2), 4) for k in SW.FEATURES},
             "conditions": {}}
        if changed:
            for cond in ("V1_no_priority", "V2_lawn_first", "V3_seats_first"):
                cc = {}
                for m in ("A", "B"):
                    pm = pm_from_saved(tr, cond, m)
                    sh0, sh1 = score_rows(ev0, c2, pm), score_rows(ev1, c2, pm)
                    al0, al1 = score_rows(ev0, c2, {"G4": pm["G4"]}), score_rows(ev1, c2, {"G4": pm["G4"]})
                    cc[m] = {"shared": {"saved": sh0["chosen"], "S1": sh1["chosen"], "S1_ops": ops_text(d["by_id"][sh1["chosen"]]),
                                        "S1_features": feat(d["by_id"][sh1["chosen"]])},
                             "G4_only": {"saved": al0["chosen"], "S1": al1["chosen"], "S1_ops": ops_text(d["by_id"][al1["chosen"]]),
                                         "S1_features": feat(d["by_id"][al1["chosen"]])},
                             "trace_ranks_S1": {cid: {"shared": sh1["rank"][cid], "G4_only": al1["rank"][cid]}
                                                for cid in TRACE_IDS[sid] if cid in sh1["rank"]},
                             "U_G4_S1_at": {cid: sh1["by_id"][cid]["per_person"]["G4"]["U"] for cid in TRACE_IDS[sid]},
                             "U_G3_S1_at": {cid: sh1["by_id"][cid]["per_person"]["G3"]["U"] for cid in TRACE_IDS[sid]}}
                # 保持ペア（評価用選好・案対は保存済みを固定。支援側の尺度だけ変える）
                hd = d["heldout"][cond]
                held = []
                for pt in hd["per_truth"]:
                    truth = next(t for t in d["truths"]["G4"][cond] if t["truth_id"] == pt["truth_id"])
                    held.append({"truth_id": pt["truth_id"],
                                 "saved_scale": heldout_counts(d["pool"], pt["rows"], norm0, {"A": hd["wA"], "B": hd["wB"]}, truth),
                                 "S1_scale": heldout_counts(d["pool"], pt["rows"], norm1, {"A": hd["wA"], "B": hd["wB"]}, truth)})
                cc["heldout"] = held
                r["conditions"][cond] = cc
        out[sid] = r
    return out


def b_overlap():
    """座席と木の近くの座席の包含、同義の反復、希望項目の追加・細分化による相対重みの変化（無料・代表例）。"""
    out = {}
    # 1) 包含: G3 の等重み（1/3）で、木の近くのベンチ1台と、それ以外のベンチ1台の推定効用への寄与（東西二広場の正規化）
    n = {"seats": 24.0, "rest_seats": 12.0}
    w = 1 / 3
    out["inclusion_G3_split"] = {"near_tree_bench": round(w * 3 / n["seats"] + w * 3 / n["rest_seats"], 6),
                                 "other_bench": round(w * 3 / n["seats"], 6),
                                 "note": "rest_seats は seats の部分集合。木の近くの1台は両方の項目に入り、寄与が3倍になる（二重計上ではなく、別の希望として加算）"}
    # 2) 同義の反復・細分化
    seqs = {
        "restated_synonym": [("G4", "u1", "芝生も座れる場所も欲しい"), ("G4", "u2", "ベンチを増やしたい")],
        "refined_rest": [("G4", "u1", "芝生も座れる場所も欲しい"), ("G4", "u2", "木の近くで休める場所も欲しい")],
        "refined_rest_then_lawn_first": [("G4", "u1", "芝生も座れる場所も欲しい"), ("G4", "u2", "木の近くで休める場所も欲しい"),
                                         ("G4", "u3", "座席を増やすことより芝生を広くすることを重視したい")],
        "lawn_first_then_refined": [("G4", "u1", "芝生も座れる場所も欲しい"), ("G4", "u3", "座席を増やすことより芝生を広くすることを重視したい"),
                                    ("G4", "u2", "木の近くで休める場所も欲しい")],
    }
    X = EV.Extractor([])
    for name, seq in seqs.items():
        st = WishStore(["G4"])
        steps = []
        for p, uid, text in seq:
            evs = X.extract(text, p, uid, "P001")
            cls = []
            for e in evs:
                r = st.apply(dict(e, person=p, utterance_id=uid, base_proposal_id="P001"))
                cls.append(r["class"])
            steps.append({"utterance_id": uid, "text": text, "kinds": [e["kind"] for e in evs], "classes": cls,
                          "items": st.p["G4"].active_items(), "expected": st.expected_weights("G4")})
        out[name] = steps
    return out


def b_aggregation_examples(S, A):
    """補償の例: 東西 V3 の C2_000（P001）・C2_005・C2_124。G3 の支援側効用は面積減を座席増で補う。維持の指標は項目ごと。"""
    d = S["sk_split_path"]
    tr = d["tr"]
    ev = SL.Evaluator(d["scene"], tr["normalization"])
    out = {}
    for cond in ("V2_lawn_first", "V3_seats_first"):
        pm = pm_from_saved(tr, cond, "B")
        sh = score_rows(ev, d["c2"], pm)
        rows = {}
        for cid in ("C2_000", "C2_005", "C2_124", "C2_041", "C2_101"):
            c = d["by_id"][cid]
            f = feat(c)
            rr = sh["by_id"][cid]
            g3s = rr["per_person"]["G3"]["s"]
            rows[cid] = {"ops_text": ops_text(c), "features": f, "U_G3": rr["per_person"]["G3"]["U"], "U_G4": rr["per_person"]["G4"]["U"],
                         "G3_terms": {k: round(pm["G3"]["weights"][k] * g3s[k], 6) for k in g3s},
                         "G3_each_maintained_vs_P001": {k: f[k] >= tr["P001"]["features"][k] for k in G3_ITEMS},
                         "F": rr["F"], "total": rr["total"], "rank": rr["rank"]}
        out[cond] = rows
    return out


# ==================================================================================== §4 A〜E の比較（保持ペア）
def e_weights(cond_entry):
    """E: 明示順序の線形拡大の平均に式9の順位重み（2項目・1比較なら 2/3・1/3）。"""
    rel = cond_entry.get("relations") or []
    items = ["lawn_area", "seats"]
    exts = []
    for perm in itertools.permutations(items):
        pos = {it: i for i, it in enumerate(perm)}
        if all(pos[r["preferred"]] < pos[r["over"]] for r in rel):
            exts.append(perm)
    if not rel or not exts:
        return {k: 0.5 for k in items}
    n = len(items)
    tot = n * (n + 1) / 2
    w = {k: 0.0 for k in items}
    for perm in exts:
        for r, it in enumerate(perm):
            w[it] += (n - r) / tot / len(exts)
    return w


def c_methods(S):
    out = {}
    for sid, d in S.items():
        tr = d["tr"]
        norm = tr["normalization"]
        res = {}
        for cond in CONDS:
            hd = d["heldout"][cond]
            rel = tr["conditions"][cond]["ordinal_G4_B_vs_A"]["relations"]
            wE = e_weights({"relations": rel})
            per = []
            for pt in hd["per_truth"]:
                truth = next(t for t in d["truths"]["G4"][cond] if t["truth_id"] == pt["truth_id"])
                cE = heldout_counts(d["pool"], pt["rows"], norm, {"E": wE}, truth)["E"]
                cnt = {"A_equal": pt["counts"]["A_equal"], "B_grid_posterior": pt["counts"]["B_posterior"],
                       "C_rank_posterior_konishi": pt["counts"]["B_rank_konishi"], "D_ordinal_finite_H": pt["counts"]["ordinal_only"],
                       "E_fixed_rank": cE}
                n = sum(cnt["A_equal"].values())
                ev_n = n - cnt["A_equal"]["unevaluable"]
                det = {m: round((c["correct"] + c["wrong"]) / ev_n, 4) if ev_n else None for m, c in cnt.items()}
                per.append({"truth_id": pt["truth_id"], "true_w_lawn": truth["weights"]["lawn_area"], "n_pairs": n, "n_evaluable": ev_n,
                            "counts": cnt, "determinable_rate": det})
            # B の予測を再現する固定係数の範囲（2項目: ΔU(w) = w Δs_l + (1−w) Δs_s の符号が全組で B と同じ w の区間）
            wB = hd["wB"]["lawn_area"] if "lawn_area" in hd["wB"] else None
            iv = reproduce_interval(d["pool"], hd["per_truth"][0]["rows"], norm, wB) if wB is not None else None
            res[cond] = {"weights": {"A": hd["wA"], "B": hd["wB"], "C": hd["w_rank"], "E": wE}, "n_ordinal_feasible": hd["n_ordinal_feasible"],
                         "per_truth": per, "B_reproducing_fixed_w_interval": iv}
        out[sid] = res
    return out


def reproduce_interval(pool, rows, norm, w0, items=("lawn_area", "seats")):
    sv = {h["hid"]: {k: SL.s_value(h["features"][k], norm[k]["lo"], norm[k]["hi"]) for k in items} for h in pool}
    lo, hi = 0.0, 1.0
    for row in rows:
        a, b = row["pair"]
        dl, ds = sv[a]["lawn_area"] - sv[b]["lawn_area"], sv[a]["seats"] - sv[b]["seats"]
        if abs(dl - ds) < 1e-12:
            continue
        wstar = -ds / (dl - ds)        # ΔU(w)=ds + w(dl−ds)=0
        if not (0.0 < wstar < 1.0):
            continue
        if wstar <= w0:
            lo = max(lo, wstar)
        else:
            hi = min(hi, wstar)
    return {"w0": w0, "lower_exclusive": round(lo, 6), "upper_exclusive": round(hi, 6),
            "note": "この開区間の固定重みなら、150組すべてで B と同じ符号の予測になる（同点の境界は除く）"}


def c_pair_analysis(S):
    """H014 対 H055（東西②）など: 支援側と評価側の尺度、閾値の重み、飽和の有無を分ける。"""
    d = S["sk_split_path"]
    norm = d["tr"]["normalization"]
    pool = {h["hid"]: h for h in d["pool"]}
    out = {}
    for a, b in (("H014", "H055"),):
        fa, fb = pool[a]["features"], pool[b]["features"]
        sa = {k: SL.s_value(fa[k], 0, norm[k]["hi"]) for k in G4_ITEMS}
        sb = {k: SL.s_value(fb[k], 0, norm[k]["hi"]) for k in G4_ITEMS}
        tcur = d["truths"]["G4"]["V2_lawn_first"][0]["curves"]
        ta = {k: EW.true_curve(fa[k], tcur[k]) for k in G4_ITEMS}
        tb = {k: EW.true_curve(fb[k], tcur[k]) for k in G4_ITEMS}
        dl, ds = sa["lawn_area"] - sb["lawn_area"], sa["seats"] - sb["seats"]
        tl, ts = ta["lawn_area"] - tb["lawn_area"], ta["seats"] - tb["seats"]
        w_sup = -ds / (dl - ds)
        w_tru = -ts / (tl - ts)
        out[f"{a}_vs_{b}"] = {
            "features": {a: {k: fa[k] for k in G4_ITEMS}, b: {k: fb[k] for k in G4_ITEMS}},
            "support_scale": {k: norm[k]["hi"] for k in G4_ITEMS}, "evaluator_target": {k: tcur[k]["target"] for k in G4_ITEMS},
            "saturated": {a: {k: fa[k] >= tcur[k]["target"] for k in G4_ITEMS}, b: {k: fb[k] >= tcur[k]["target"] for k in G4_ITEMS}},
            "support_delta_s": {"lawn_area": round(dl, 6), "seats": round(ds, 6)}, "evaluator_delta_t": {"lawn_area": round(tl, 6), "seats": round(ts, 6)},
            "flip_w_support": round(w_sup, 6), "flip_w_evaluator": round(w_tru, 6),
            "slope_ratio_seats_over_lawn": {"support": round((1 / norm["seats"]["hi"]) / (1 / norm["lawn_area"]["hi"]), 4),
                                            "evaluator": round((1 / tcur["seats"]["target"]) / (1 / tcur["lawn_area"]["target"]), 4)},
            "reading": "両案とも評価側の飽和点の手前（線形部分）。支援側は w_芝生 > 閾値で a を、評価側は真の w_芝生 > 閾値で a を選ぶ。"
                       "閾値の差は基準幅（支援側 442 m²・24席、評価側 353.6 m²・15席）の比による。飽和ではなく尺度の違いが逆転の原因",
            "method_predictions_w_lawn": {"A": 0.5, "C": 0.5556, "B": 0.6333, "E": 0.6667},
        }
    return out


def c_distribution_value():
    """確率分布を保持する意義（無料・代表例）: 複数の比較・矛盾・反復・変更・取り下げで、B（事後分布）と E（固定順位重み）を並べる。"""
    X = EV.Extractor([])

    def run(seq, settings=None):
        st = WishStore(["G4"], settings)
        steps = []
        for uid, text in seq:
            for e in X.extract(text, "G4", uid, "P001"):
                st.apply(dict(e, person="G4", utterance_id=uid, base_proposal_id="P001"))
            post = st.post["G4"]
            items = post["items"]
            mean = post["expected"]
            sd = {k: round(math.sqrt(max(0.0, sum(q * h[k] ** 2 for q, h in zip(post["post"], post["H"])) - mean[k] ** 2)), 4)
                  for k in items} if post["H"] else {}
            rel = [{"preferred": c["preferred"], "over": c["over"]} for c in st.p["G4"].active_comparisons()]
            Hord = WT.ordinal_feasible(post["H"], rel) if post["H"] else []
            ent = -sum(q * math.log(q) for q in post["post"] if q > 0) if post["post"] else 0.0
            steps.append({"utterance_id": uid, "text": text, "items": items, "B_mean": mean, "B_sd": sd,
                          "posterior_entropy": round(ent, 4), "n_H": len(post["H"]), "n_ordinal_feasible": len(Hord),
                          "active_relations": rel, "E_fixed_rank": e_rank_general(items, rel)})
        return steps
    base = [("u0", "芝生も座れる場所も欲しい")]
    return {
        "one_comparison": run(base + [("u1", "座席を増やすことより芝生を広くすることを重視したい")]),
        "two_comparisons_three_items": run(base + [("u2", "イベントにも使える広さがほしい"),
                                                  ("u1", "座席を増やすことより芝生を広くすることを重視したい"),
                                                  ("u3", "イベントより芝生を重視したい")]),
        "contradiction_unmarked": run(base + [("u1", "芝生より座席を重視したい"), ("u2", "座席より芝生を重視する")]),
        "repeat_count_once": run(base + [("u1", "座席を増やすことより芝生を広くすることを重視したい"),
                                         ("u2", "座席を増やすことより芝生を広くすることを重視したい")]),
        "repeat_count_each": run(base + [("u1", "座席を増やすことより芝生を広くすることを重視したい"),
                                         ("u2", "座席を増やすことより芝生を広くすることを重視したい")], {"repeat_policy": "count_each"}),
        "change_marked": run(base + [("u1", "座席を増やすことより芝生を広くすることを重視したい"),
                                     ("u2", "やっぱり、芝生を広くすることより座席を増やすことを重視したい")]),
        "add_then_withdraw": run(base + [("u2", "イベントにも使える広さがほしい"), ("u1", "座席を増やすことより芝生を広くすることを重視したい"),
                                         ("u3", "イベントの希望は取り下げます")]),
    }


def e_rank_general(items, rel):
    if not items:
        return {}
    exts = [p for p in itertools.permutations(sorted(items))
            if all(p.index(r["preferred"]) < p.index(r["over"]) for r in rel if r["preferred"] in p and r["over"] in p)]
    n = len(items)
    tot = n * (n + 1) / 2
    if not rel or not exts:
        return {k: round(1 / n, 4) for k in sorted(items)}
    w = {k: 0.0 for k in items}
    for p in exts:
        for r, it in enumerate(p):
            w[it] += (n - r) / tot / len(exts)
    return {k: round(v, 4) for k, v in sorted(w.items())}


# ==================================================================================== §5 十分性・編集候補
def d_sufficiency(S):
    cfg = DEFINITIONS["sufficiency_check"]
    out = {"settings": SU.SETTINGS, "definitions_ref": "DEFINITIONS.sufficiency_check", "scenes": {}}
    for sid in cfg["scenes"]:
        d = S[sid]
        scene, tr, c2, truths = d["scene"], d["tr"], d["c2"], d["truths"]
        ev = SL.Evaluator(scene, tr["normalization"])
        P1 = tr["P001"]["features"]
        S0 = scene.initial_state()
        X = EV.Extractor(list(S0.regions.values()))
        res = {}
        for uname, text in cfg["utterances"].items():
            st = WishStore(["G3", "G4"])
            for person, uid, t in PW.INPUT_PHASE:
                PW.run_utterance(st, X, person, uid, t, "P000")
            suff_evs = SU.extract(text, "G4", f"G4-r1-{uname}", "P001", P1)
            rest = text
            for e in suff_evs:
                if e["kind"] == "sufficiency":
                    rest = rest.replace(e["span"] + "。", "").replace(e["span"], "")
            rest = rest.strip("。 ")
            v0_evs = []
            if rest:
                v0_evs, _ = PW.run_utterance(st, X, "G4", f"G4-r1-{uname}", rest, "P001")
            suff = {("G4", e["target"]["item"]): e["base_value"] for e in suff_evs if e["kind"] == "sufficiency"}
            pmA, pmB = PW.support_person_models(st, "A"), PW.support_person_models(st, "B")
            modes = {}
            for m, pm in (("A", pmA), ("B", pmB)):
                variants = {"no_rule": score_rows(ev, c2, pm), "suff_cap": score_rows(ev, c2, pm, suff=suff, gamma=SU.SETTINGS["gamma"])}
                pm_drop = copy.deepcopy(pm)
                for (p, it) in suff:
                    pm_drop[p]["weights"] = SU.weight_drop(pm_drop[p]["weights"], it, SU.SETTINGS["contrast_rho"])
                variants["contrast_weight_drop"] = score_rows(ev, c2, pm_drop)
                alone = {"no_rule": score_rows(ev, c2, {"G4": pm["G4"]}),
                         "suff_cap": score_rows(ev, c2, {"G4": pm["G4"]}, suff=suff, gamma=SU.SETTINGS["gamma"]),
                         "contrast_weight_drop": score_rows(ev, c2, {"G4": pm_drop["G4"]})}
                mm = {"weights_G4": pm["G4"]["weights"], "weights_G4_contrast": pm_drop["G4"]["weights"], "variants": {}}
                for vn in variants:
                    for who, sc in (("shared", variants[vn]), ("G4_only", alone[vn])):
                        cid = sc["chosen"]
                        c = d["by_id"][cid]
                        P2, log = SW.apply_edits(scene, SW.State.from_json(d["by_id"]["C2_000"]["state"]), c["ops"])
                        f2 = scene.features(P2)
                        f2.pop("_masks")
                        fr = {k: f2[k] for k in SW.FEATURES + ("bench_count",)}
                        mm["variants"].setdefault(vn, {})[who] = {
                            "chosen": cid, "ties": sc["ties"], "ops_text": ops_text(c), "features_recomputed": fr,
                            "matches_stored": all(fr[k] == c["features"][k] for k in SW.FEATURES),
                            "U_est": {p: v["U"] for p, v in sc["by_id"][cid]["per_person"].items()},
                            "below_sufficiency_base": {it: fr[it] < bv for (p, it), bv in suff.items()},
                            "G3_maintained": {k: fr[k] >= P1[k] for k in G3_ITEMS},
                            "true_G3": true_u(fr, truths["G3"]),
                            "true_G4": {t["truth_id"]: true_u(fr, t) for t in truths["G4"]["V2_lawn_first"] + truths["G4"]["V1_no_priority"]}}
                modes[m] = mm
            res[uname] = {"text": text, "sufficiency_evidence": suff_evs,
                          "v0_extractor_on_full_text": [{"kind": e["kind"], "rule": e["rule"], "span": e["span"]} for e in X.extract(text, "G4", "chk", "P001")],
                          "other_evidence_kinds": [e["kind"] for e in v0_evs], "suff_base": {f"{p}:{it}": v for (p, it), v in suff.items()},
                          "modes": modes}
        out["scenes"][sid] = res
    return out


def d_edits(S, A):
    out = {"unsupported_ops": {
        "rotate": "ベンチの向きは置き場（slot）の yaw に固定。回転は独立した編集候補にない（未対応）",
        "region_create_delete": "権限で不可（形の候補の切り替えだけ）",
        "partial_region_shape": "芝生の形は small・mid・large の候補だけ（ベンチを避けて一部だけ広げる形はない）",
        "tree_add_remove_move": "対話中は不可（初期位置の変更は場面定義の変更）",
        "new_types": "カタログ外（テーブル・ステージ等）は登録しない",
        "more_than_2_edits": "1案の編集は最大2件（権限 per_proposal.max_edits）"}, "scenes": {}}
    for sid, d in S.items():
        c2, tr = d["c2"], d["tr"]
        ev = SL.Evaluator(d["scene"], tr["normalization"])
        P1 = tr["P001"]["features"]
        kinds = {}
        for c in c2:
            k = "+".join(sorted(o["op"] for o in c["ops"])) or "none"
            kinds[k] = kinds.get(k, 0) + 1
        # 同じ希望（重点項目の改善）を満たす編集の種類ごとの最良（V2・V3、B）
        alt = {}
        for cond in ("V2_lawn_first", "V3_seats_first"):
            pr = PRIOR[cond]
            pm = pm_from_saved(tr, cond, "B")
            sh = score_rows(ev, c2, pm)
            groups = {}
            for c in c2:
                if c["features"][pr] <= P1[pr] + 1e-9:
                    continue
                k = "+".join(sorted(o["op"] for o in c["ops"]))
                g = groups.setdefault(k, [])
                g.append(c)
            rows = {}
            for k, cs in groups.items():
                b = min(cs, key=lambda c: sh["rank"][c["cand_id"]])
                f = feat(b)
                rows[k] = {"n": len(cs), "best": b["cand_id"], "ops_text": ops_text(b), "rank_shared_B": sh["rank"][b["cand_id"]],
                           "gain_prioritized": round(f[pr] - P1[pr], 4), "other_G4": round(f[OTHER[pr]] - P1[OTHER[pr]], 4),
                           "G3_delta": {kk: round(f[kk] - P1[kk], 4) for kk in G3_ITEMS}, "n_edits": b["n_edits"],
                           "U_B": {p: v["U"] for p, v in sh["by_id"][b["cand_id"]]["per_person"].items()}}
            alt[cond] = rows
        out["scenes"][sid] = {"op_kinds": kinds, "alternatives_by_edit_kind_B": alt}
    # 東西: ベンチ2の削除と移動（同じ「中央の東の広さ」を増やす別の編集）
    d = S["sk_split_path"]
    ev = SL.Evaluator(d["scene"], d["tr"]["normalization"])
    pm = pm_from_saved(d["tr"], "V2_lawn_first", "B")
    sh = score_rows(ev, d["c2"], pm)
    out["split_remove_vs_move"] = {cid: {"ops_text": ops_text(d["by_id"][cid]), "features": feat(d["by_id"][cid]),
                                         "U_B": {p: v["U"] for p, v in sh["by_id"][cid]["per_person"].items()},
                                         "rank_shared_B": sh["rank"][cid], "n_edits": d["by_id"][cid]["n_edits"]}
                                   for cid in ("C2_009", "C2_016")}
    return out


def d_edit_extension(S):
    """探索的: max_edits=3 で P001 から候補を作り直し、両立する候補の有無を数える（v0 の候補・権限は変えない）。"""
    out = {}
    for sid in DEFINITIONS["edit_extension_check"]["scenes"]:
        d = S[sid]
        scene, tr = d["scene"], d["tr"]
        P1s = SW.State.from_json(d["by_id"]["C2_000"]["state"])
        t0 = time.time()
        c3, m3 = CA.generate(scene, P1s, "P001", "X3_", max_edits=3)
        P1 = tr["P001"]["features"]
        ev = SL.Evaluator(scene, tr["normalization"])
        r = {"n_candidates": len(c3), "meta": {k: v for k, v in m3.items() if k != "set_hash"}, "elapsed_sec": round(time.time() - t0, 1),
             "conditions": {}}
        for cond in ("V2_lawn_first", "V3_seats_first"):
            pr = PRIOR[cond]
            imp = [c for c in c3 if c["features"][pr] > P1[pr] + 1e-9]
            g3k = [c for c in imp if all(c["features"][k] >= P1[k] - 1e-9 for k in G3_ITEMS)]
            cc = {"prioritized_improved": len(imp), "and_G3_all_maintained": len(g3k),
                  "by_n_edits": {n: sum(1 for c in g3k if c["n_edits"] == n) for n in (1, 2, 3)}}
            for m in ("A", "B"):
                pm = pm_from_saved(tr, cond, m)
                sh = score_rows(ev, c3, pm)
                ch = next(c for c in c3 if c["cand_id"] == sh["chosen"])
                cc[m] = {"chosen": sh["chosen"], "ops_text": ops_text(ch), "features": feat(ch), "n_edits": ch["n_edits"]}
                if g3k:
                    b = min(g3k, key=lambda c: sh["rank"][c["cand_id"]])
                    cc[m]["best_simultaneous"] = {"cand_id": b["cand_id"], "ops_text": ops_text(b), "rank": sh["rank"][b["cand_id"]],
                                                  "features": feat(b), "dF": round(sh["by_id"][b["cand_id"]]["total"] - sh["by_id"][sh["chosen"]]["total"], 6)}
            r["conditions"][cond] = cc
        out[sid] = r
    return out


# ==================================================================================== §6 識別の観点（掃引）
def f_identify(S, A):
    grid = DEFINITIONS["weight_sweep"]["w_lawn"]
    out = {}
    for sid, d in S.items():
        tr = d["tr"]
        ev = SL.Evaluator(d["scene"], tr["normalization"])
        base = pm_from_saved(tr, "V2_lawn_first", "A")
        pts = {}
        for w in grid + [0.5, 0.5556, 0.6333, 0.6667]:
            pm = copy.deepcopy(base)
            pm["G4"]["weights"] = {"lawn_area": w, "seats": round(1 - w, 10)}
            sh, al = score_rows(ev, d["c2"], pm), score_rows(ev, d["c2"], {"G4": pm["G4"]})
            pts[f"{w:.4f}"] = {"shared": sh["chosen"], "G4_only": al["chosen"]}
        sw = [pts[f"{w:.4f}"] for w in grid]
        alone_set, shared_set = sorted({p["G4_only"] for p in sw}), sorted({p["shared"] for p in sw})
        cat = ("a_invariant" if len(alone_set) == 1 else "b_alone_changes")
        if len(shared_set) > 1:
            cat2 = "c_shared_changes"
        elif len(alone_set) > 1:
            cat2 = "d_alone_only"
        else:
            cat2 = "a_invariant"
        flips_alone = [(grid[i], sw[i]["G4_only"]) for i in range(len(grid)) if i == 0 or sw[i]["G4_only"] != sw[i - 1]["G4_only"]]
        flips_shared = [(grid[i], sw[i]["shared"]) for i in range(len(grid)) if i == 0 or sw[i]["shared"] != sw[i - 1]["shared"]]
        out[sid] = {"category_alone": cat, "category": cat2, "G4_only_choices": alone_set, "shared_choices": shared_set,
                    "G4_only_change_points": flips_alone, "shared_change_points": flips_shared,
                    "utterance_derived": {k: pts[k] for k in ("0.5000", "0.5556", "0.6333", "0.6667")},
                    "note": "掃引は人工の重み（本人の推定値ではない）。発話由来は A 0.5・C 0.556・B 0.633・E 0.667。G3 は入力段階のまま"}
    return out


# ==================================================================================== コマンド
def cmd_prereg():
    rec = {"definitions": DEFINITIONS, "definitions_sha256": defs_sha(), "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "inputs": {"confirm_run": str(RUN.relative_to(OUT)), "confirm_manifest_sha256": file_sha(RUN / "manifest.json")},
           "code_sha256_at_prereg": {"analysis/spatial_step2_pw_followup.py": file_sha(__file__),
                                      "plaza_backend/consensus_w1/sufficiency.py": file_sha(HERE.parent / "plaza_backend/consensus_w1/sufficiency.py")},
           "note": "結果を見る前に定義を固定する。diag は定義の sha が一致しないと実行しない。コードの sha は記録だけ（不具合修正は版と差分を記録する）"}
    if PREREG.exists():
        old = load(PREREG)
        if old["definitions_sha256"] != rec["definitions_sha256"]:
            raise SystemExit("prereg exists with different definitions; refusing to overwrite (record a new version instead)")
        print("prereg already saved:", old["definitions_sha256"][:16])
        return
    jdump(PREREG, rec)
    print("saved", PREREG, rec["definitions_sha256"][:16])


def cmd_diag():
    if not PREREG.exists():
        raise SystemExit("prereg missing: run prereg first")
    pr = load(PREREG)
    if pr["definitions_sha256"] != defs_sha():
        raise SystemExit("definitions differ from prereg; refusing")
    if PW.check_prereg()[0]:
        raise SystemExit("v0 prereg (spatial_step2_pw) does not match; refusing")
    t0 = time.time()
    S = {sid: saved(sid) for sid in SCN}
    A = a_candidates(S)
    res = {"A_candidates": A, "A_trace": a_trace(S, A), "A_decompose": a_decompose(S, A), "B_spatial": b_spatial(S, A),
           "B_scale": b_scale(S, A), "B_overlap": b_overlap(), "B_aggregation_examples": b_aggregation_examples(S, A),
           "C_methods": c_methods(S), "C_pair_analysis": c_pair_analysis(S), "C_distribution_value": c_distribution_value(),
           "D_sufficiency": d_sufficiency(S), "D_edits": d_edits(S, A), "D_edit_extension": d_edit_extension(S), "F_identify": f_identify(S, A)}
    for k, v in res.items():
        jdump(FU / f"diag_{k}.json", v)
    man = {"run_id": FU.name, "kind": "post-hoc exploratory analysis of saved results + small pre-defined free checks (sufficiency, method E)",
           "prereg_definitions_sha256": pr["definitions_sha256"], "v0_prereg_match": True,
           "inputs": {"confirm_run": PW.CONFIRM_RUN, "confirm_manifest_sha256": file_sha(RUN / "manifest.json")},
           "code_sha256": {"analysis/spatial_step2_pw_followup.py": file_sha(__file__),
                           "plaza_backend/consensus_w1/sufficiency.py": file_sha(HERE.parent / "plaza_backend/consensus_w1/sufficiency.py")},
           "api_calls": 0, "elapsed_sec": round(time.time() - t0, 1), "files": sorted(p.name for p in FU.glob("diag_*.json")),
           "boundary": "分析者用（支援側と評価側の値を並べる）。支援側の入力・状態・候補・ログへ戻さない（U10）"}
    jdump(FU / "manifest.json", man)
    print(json.dumps({"elapsed": man["elapsed_sec"], "files": man["files"]}, ensure_ascii=False))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "diag"
    {"prereg": cmd_prereg, "diag": cmd_diag}[cmd]()
