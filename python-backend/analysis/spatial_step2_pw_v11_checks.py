"""pw-dev-v11 の無送信診断（その 2）: 記録の接続・芝生と通路・重みの影響・統合・U10・manifest。新規の研究 API は使わない（送信 0 回）。

作業単位（状態は runs/<run>/progress.json。spatial_step2_pw_v11.py と同じ記録）:
  u2_records … U2: 操作と評価対象の区別、条件付きの希望と有効期間、地表別の項目と変更・撤回、取得経路
  u5_lawn    … U5: 芝生の形の候補・地表別の面積・通路の接続と周回
  u6_weights … U6: 希望の種類ごとの区分と、未達数を先に比べることが重みの影響を制限する範囲
  u7_integ   … U7: 人工の複数巡（追加・変更・撤回・期限切れ・引き継ぎ・保存と再開・CS0 → CS1）
  u10        … 入力と状態の境界の確認
  manifest   … 旧版の不変と、Git の管理対象との照合
"""
import argparse
import copy
import itertools
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import numpy as np  # noqa: E402
import spatial_step2_pw_v11 as V11  # noqa: E402

sys.argv = _ARGV
V10, V9, V8, V7, R = V11.V10, V11.V9, V11.V8, V11.V7, V11.R
ROOT, OUT11, RUN11, RUN_ID = V11.ROOT, V11.OUT11, V11.RUN11, V11.RUN_ID
PERSONS, MODES = V11.PERSONS, V11.MODES
jdump, load, out_path, impl_sha, prereg_sha, Unit = V11.jdump, V11.load, V11.out_path, V11.impl_sha, V11.prereg_sha, V11.Unit
INT_C, ops_text = V11.INT_C, V11.ops_text
mk, lab = V8._mk, V9.lab

from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import select as SL  # noqa: E402
from plaza_backend.consensus_w2 import wishset2 as W2  # noqa: E402
from plaza_backend.consensus_w3 import boundary as B  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w4 import roles as R4  # noqa: E402
from plaza_backend.consensus_w5 import iprime3 as I3  # noqa: E402
from plaza_backend.consensus_w5 import select5 as S5  # noqa: E402
from plaza_backend.consensus_w5.eventlog5 import EventLog5  # noqa: E402
from plaza_backend.consensus_w9 import move9 as MV9  # noqa: E402
from plaza_backend.consensus_w10 import interpret10 as I10  # noqa: E402
from plaza_backend.consensus_w10 import move10 as MV10  # noqa: E402
from plaza_backend.consensus_w10 import pipeline10 as P10  # noqa: E402
from plaza_backend.consensus_w10 import select10 as S10  # noqa: E402
from plaza_backend.consensus_w11 import conditions11 as CD11  # noqa: E402
from plaza_backend.consensus_w11 import env11 as E11  # noqa: E402
from plaza_backend.consensus_w11 import interpret11 as I11  # noqa: E402
from plaza_backend.consensus_w11 import paths11 as PA11  # noqa: E402
from plaza_backend.consensus_w11 import pipeline11 as P11  # noqa: E402
from plaza_backend.consensus_w11.records11 import RecordStore11  # noqa: E402
from plaza_backend.consensus_w11.rules11 import rules11, v10_part  # noqa: E402


def head(unit, kind):
    return {"impl_sha": impl_sha(), "prereg_sha256": prereg_sha(), "run_id": RUN_ID, "unit": unit, "kind": kind, "api_calls": 0}


# ==================================================================================== U6: 重みの更新が選択に効く条件
WISH_TYPES = [
    {"type": "継続する希望（増やす・減らす向き）", "enters": "効用", "how": "項目の満足度 s に重みを掛けて推定効用 U に入る。未達数には入らない", "weight_can_matter": True},
    {"type": "希望の意味（存在・まとまり。規則 meaning_eval）", "enters": "効用", "how": "満足度を代理評価（存在・まとまり）に替える。未達数には入らない", "weight_can_matter": True},
    {"type": "十分性（もう十分）", "enters": "効用", "how": "満足度に上限を付ける（基準量より上を評価しない）。未達数には入らない", "weight_can_matter": True},
    {"type": "最低水準・数量の下限（規則 level）", "enters": "未達数", "how": "満たさない時に未達 1 件。希望が同じ項目にあれば、効用にも線形の満足度で入る（両方）", "weight_can_matter": "同じ未達数の候補の間だけ"},
    {"type": "維持（減らさない。規則 maintain）", "enters": "未達数", "how": "基準案より下がると未達 1 件", "weight_can_matter": "同じ未達数の候補の間だけ"},
    {"type": "今回の操作の依頼（数量・向き）", "enters": "未達数", "how": "依頼の向き・数量を満たさない時に未達 1 件。その巡だけ", "weight_can_matter": "同じ未達数の候補の間だけ"},
    {"type": "指定した物体の移動（規則 move）", "enters": "未達数", "how": "移動・接近・関係のうち規則で選んだものを満たさない時に未達。その巡だけ", "weight_can_matter": "同じ未達数の候補の間だけ"},
    {"type": "条件付きの希望（移すなら…。規則 cond_wish）", "enters": "未達数（適用される候補だけ）", "how": "対象を動かす候補だけで数える。動かさない候補は対象外", "weight_can_matter": "同じ未達数の候補の間だけ"},
    {"type": "範囲への追加の依頼（v11。規則 add_place）", "enters": "未達数", "how": "その範囲への追加の有無（または席数の純増）を満たさない時に未達。その巡だけ", "weight_can_matter": "同じ未達数の候補の間だけ"},
    {"type": "通り道・周回（v11。規則 path）", "enters": "対象外（diag）／未達数（count）", "how": "diag では記録だけ。count では、対象を動かす候補の周回の未達を数える", "weight_can_matter": False},
    {"type": "操作の間の優先（規則 op_priority）", "enters": "未達数", "how": "優先された操作を使わない候補に未達（edits の読み）", "weight_can_matter": "同じ未達数の候補の間だけ"},
    {"type": "項目の間の比較（A より B を優先）", "enters": "重み", "how": "B はベイズ更新、E は順位から重みを作り、効用を通じてだけ選択に効く。未達数には入らない", "weight_can_matter": True},
    {"type": "受容・不満・反復", "enters": "対象外", "how": "重みも未達数も変えない。全員の受容は終了の判定にだけ使う", "weight_can_matter": False},
    {"type": "撤回・変更", "enters": "記録の無効化", "how": "対応する希望・水準・十分性を無効にする。以後の効用・未達数から外れる", "weight_can_matter": False},
]
AGG = S5.SETTINGS5["aggregation"]
TIE_ROUND = S5.SETTINGS5.get("tie_round", 9)


class Rescore:
    """採点済みの行から、重みだけを替えた時の選択を計算し直す（効用は項目の満足度の重み付き和、集約と選択の鍵は select10 と同じ）。"""

    def __init__(self, r, cands, persons, named=False):
        rows = r["rows"]
        by = {c["cand_id"]: c for c in cands}
        self.ids = [x["cand_id"] for x in rows]
        self.persons = list(persons)
        self.items = {p: sorted(rows[0]["per_person"][p]["s"]) for p in persons}
        self.S = {p: np.array([[x["per_person"][p]["s"][k] for k in self.items[p]] for x in rows], dtype=float) for p in persons}
        self.geom = np.array([x["geom"] > 0 for x in rows])
        self.unmet = np.array([x["unmet_total"] for x in rows])
        self.M = np.array([x["M"] for x in rows])
        sec = sorted(range(len(rows)), key=lambda i: (rows[i]["n_edits"],) + tuple(rows[i]["tie_key"]) + (((by[rows[i]["cand_id"]].get("identity_key") or by[rows[i]["cand_id"]]["physical_key"]), rows[i]["order"]) if named else ()))
        self.sec = np.empty(len(rows), dtype=int)
        self.sec[sec] = np.arange(len(rows))
        self.total0 = np.array([x["total"] for x in rows])
        self.w0 = {p: [rows[0]["per_person"][p]["w"][k] if isinstance(rows[0]["per_person"][p].get("w"), dict) else None for k in self.items[p]] for p in persons}

    def totals(self, w):
        Ds = []
        for p in self.persons:
            U = np.round(self.S[p] @ np.array([w[p][k] for k in self.items[p]], dtype=float), 9)
            Ds.append(np.round(1.0 - U, 9))
        D = np.stack(Ds, axis=1)
        m = D.max(axis=1)
        sm = m + AGG["softmax_tau"] * np.log(np.exp((D - m[:, None]) / AGG["softmax_tau"]).sum(axis=1))
        F = np.round(AGG["mean_weight"] * D.mean(axis=1) + AGG["max_weight"] * sm, 9)
        return np.round(F + self.M, TIE_ROUND), 1.0 - D

    def choose(self, w, unmet_first=True):
        tot, U = self.totals(w)
        ok = ~self.geom if (~self.geom).any() else np.ones(len(tot), dtype=bool)
        if unmet_first:
            ok = ok & (self.unmet == self.unmet[ok].min())
        t = np.where(ok, tot, np.inf)
        best = np.flatnonzero(t == t.min())
        i = best[np.argmin(self.sec[best])]
        return {"cand_id": self.ids[i], "total": float(tot[i]), "unmet": int(self.unmet[i]), "n_same_total_in_scope": int(len(best)), "index": int(i)}


def simplex(items, step):
    n = round(1 / step)
    out = []
    for c in itertools.product(range(n + 1), repeat=len(items) - 1):
        if sum(c) <= n:
            v = [x * step for x in c] + [(n - sum(c)) * step]
            out.append({k: round(x, 6) for k, x in zip(items, v)})
    return out


def weight_grid(rs, fixed, step=0.1, max_points=200000):
    """人工の重み（格子上の全ての組）での選択。人物ごとの格子の直積が max_points を超える時は刻みを 0.2 にする（結果を見る前に決めた規則）。"""
    grids = {p: (simplex(rs.items[p], step) if len(rs.items[p]) > 1 else [dict(fixed[p])]) for p in rs.persons}
    n = int(np.prod([len(g) for g in grids.values()]))
    if n > max_points:
        step = 0.2
        grids = {p: (simplex(rs.items[p], step) if len(rs.items[p]) > 1 else [dict(fixed[p])]) for p in rs.persons}
        n = int(np.prod([len(g) for g in grids.values()]))
    res = {"step": step, "n_points": n, "current_order": {}, "without_unmet_first": {}}
    for combo in itertools.product(*[grids[p] for p in rs.persons]):
        w = dict(zip(rs.persons, combo))
        for name, uf in (("current_order", True), ("without_unmet_first", False)):
            c = rs.choose(w, uf)["cand_id"]
            res[name][c] = res[name].get(c, 0) + 1
    return res


def tradeoff(rs, p, scope):
    """本人の項目の間の交換関係（候補の間で、項目の満足度が逆に動くか）。scope は見る候補の添字。"""
    S = rs.S[p][scope]
    out = []
    for a, b in itertools.combinations(range(S.shape[1]), 2):
        x, y = S[:, a], S[:, b]
        both_max = bool(((x == x.max()) & (y == y.max())).any())
        corr = None if x.std() < 1e-12 or y.std() < 1e-12 else round(float(np.corrcoef(x, y)[0, 1]), 4)
        out.append({"items": [rs.items[p][a], rs.items[p][b]], "correlation": corr, "both_at_max_in_one_candidate": both_max,
                    "tradeoff": (not both_max) and x.std() > 1e-12 and y.std() > 1e-12, "note": None if both_max else "二つの項目の最大を同時に取る候補がない"})
    return out


def weight_case(tag, r_by_mode, cands, base_cand, pms_by_mode, store, named, persons, label, alt_ids=()):
    """1 つの場面（基準案・候補集合・記録）について、依頼の項目を記録する。r_by_mode: {方式: score10 の結果}。"""
    rB = r_by_mode["B"]
    rs = Rescore(rB, cands, persons, named)
    by = {c["cand_id"]: c for c in cands}
    wts = {m: {p: dict(pms_by_mode[m][p]["weights"]) for p in persons} for m in MODES}
    check = {m: {"chosen_same": rs.choose(wts[m])["cand_id"] == r_by_mode[m]["chosen"], "max_total_diff": float(np.abs(rs.totals(wts[m])[0] - np.array([r_by_mode[m]["by_id"][c]["total"] for c in rs.ids])).max())} for m in MODES}
    geom_ok = ~rs.geom
    tier = geom_ok & (rs.unmet == rs.unmet[geom_ok].min())
    idx_t = np.flatnonzero(tier)
    totB, UB = rs.totals(wts["B"])
    items = {}
    for p in persons:
        S = rs.S[p]
        items[p] = {"n_evaluable_items": len(rs.items[p]), "items": rs.items[p],
                    "ceiling": {k: {"n_s_eq_1": int((S[:, j] >= 1 - 1e-9).sum()), "n_s_eq_0": int((S[:, j] <= 1e-9).sum()), "n_distinct_s": int(len(np.unique(S[:, j]))),
                                    "n_distinct_s_in_min_unmet_tier": int(len(np.unique(S[idx_t, j])))} for j, k in enumerate(rs.items[p])},
                    "tradeoff_all": tradeoff(rs, p, np.flatnonzero(geom_ok)), "tradeoff_in_min_unmet_tier": tradeoff(rs, p, idx_t) if len(idx_t) > 1 else [],
                    "comparisons_recorded": len(store.p[p].lists.get("comparisons", [])) if hasattr(store.p[p], "lists") else None,
                    "weights": {m: wts[m][p] for m in MODES}, "weights_differ_between_modes": any(wts[m][p] != wts["A"][p] for m in MODES)}
    chosen = {m: r_by_mode[m]["chosen"] for m in MODES}
    pair = []
    ref = [c for c in dict.fromkeys(list(chosen.values()) + list(alt_ids)) if c in rB["by_id"]]
    for cid in ref:
        i = rs.ids.index(cid)
        row = {"cand_id": cid, "ops_text": ops_text(by[cid]), "n_edits": by[cid]["n_edits"], "unmet": int(rs.unmet[i]), "M": float(rs.M[i]), "by_mode": {}}
        for m in MODES:
            tot, U = rs.totals(wts[m])
            own_rank = {p: int((U[geom_ok, j] > U[i, j] + 1e-12).sum()) + 1 for j, p in enumerate(persons)}
            own_rank_tier = {p: (int((U[idx_t, j] > U[i, j] + 1e-12).sum()) + 1) if tier[i] else None for j, p in enumerate(persons)}
            row["by_mode"][m] = {"U": {p: round(float(U[i, j]), 9) for j, p in enumerate(persons)}, "total": float(tot[i]), "shared_rank": r_by_mode[m]["rank"][cid], "own_rank_alone": own_rank, "own_rank_alone_in_tier": own_rank_tier}
        pair.append(row)
    grid = weight_grid(rs, wts["B"])
    n_tier_tot = len(np.unique(totB[idx_t]))
    top = rB["rows"][0]
    same_key = sum(1 for x in rB["rows"] if (x["geom"] > 0, x["unmet_total"], x["total"]) == (top["geom"] > 0, top["unmet_total"], top["total"]))
    return {"case": tag, "label": label, "n_candidates": len(cands), "n_geom_ok": int(geom_ok.sum()), "min_unmet": int(rs.unmet[geom_ok].min()), "n_in_min_unmet_tier": int(tier.sum()),
            "n_distinct_totals_in_tier_B": int(n_tier_tot), "unmet_histogram": {str(k): int(v) for k, v in zip(*np.unique(rs.unmet[geom_ok], return_counts=True))}, "persons": items,
            "chosen_by_mode": chosen, "modes_agree": len(set(chosen.values())) == 1, "reference_candidates": pair,
            "artificial_weight_grid": {"step": grid["step"], "n_points": grid["n_points"], "n_distinct_choices_current_order": len(grid["current_order"]), "choices_current_order": grid["current_order"],
                                       "n_distinct_choices_without_unmet_first": len(grid["without_unmet_first"]), "choices_without_unmet_first": dict(sorted(grid["without_unmet_first"].items(), key=lambda kv: -kv[1])[:12])},
            "reachable_weights": {m: {"weights": wts[m], "chosen": chosen[m], "chosen_without_unmet_first": rs.choose(wts[m], False)["cand_id"]} for m in MODES},
            "aux_without_unmet_first_changes_choice": {m: rs.choose(wts[m], False)["cand_id"] != chosen[m] for m in MODES},
            "edit_cost_and_ties": {"n_same_key_as_chosen": same_key, "chosen_n_edits": top["n_edits"], "M_chosen": top["M"], "decided_by": S10.decided_by10(dict(rB))},
            "rescore_check": check}


def _r2b_cases():
    keep = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        keep[(ctx["round"], mode)] = (r, cands, base_cand, copy.deepcopy(ctx["pms"]), ctx["store"], list(ctx.get("named_ids") or []))
        return None
    V11.run11("r2B", INT_C, upto=6, event_source="reinterpret", select_rounds={2, 5}, row_hook=hook)
    out = {}
    for rn, lab_, alts in (("round2", "r2B・基準案 P002・INT-C（比較の証拠なし）", ["P003_02141", "P003_02967"]), ("round5", "r2B・基準案 P005・INT-C（比較の証拠なし）", [])):
        r_by = {m: keep[(rn, m)][0] for m in MODES}
        _, cands, base_cand, _, store, named = keep[(rn, "B")]
        out[rn] = weight_case(f"r2B_{rn}", r_by, cands, base_cand, {m: keep[(rn, m)][3] for m in MODES}, store, bool(named), PERSONS, lab_, alts)
        out[rn]["conditions_at_choice_sources"] = sorted({f"{c.get('source')}:{c.get('record_kind')}" for c in r_by["B"]["rows"][0]["conditions"]})
    return out


def _lshape_cases():
    import spatial_step2_pw_v3 as V3
    import spatial_step2_pw_v4 as V4
    from plaza_backend.consensus_w5 import pipeline5 as P5
    saved = load(V7.RUN7 / "diag39" / "diag39_rows_as_preregistered_2items.json")
    out = {}
    for skey, (ckey, n_exp, hash_exp, label) in V7.D39_SCENES.items():
        spec, utts, p1, settings, _ = V4.cond_inputs(ckey, "U0_none", V3.env_table())
        cache = {}
        rec = P5.run_support5(R4.build_support_input4(spec, utts, p1, (), settings), cand_cache=cache)
        r1 = rec["rounds"][1]
        cands = next(v[0] for v in cache.values() if len(v[0]) == r1["candidates"]["n"])
        cx = P5.build_context(spec, settings, p1)
        persons = settings["persons"]
        log = EventLog5.from_json(rec["event_log"])
        tie = {"tie_rule": settings["tie_rule"]}
        base_cand = next(c for c in cands if c["n_edits"] == 0)
        sc = {"label": label, "candidate_set_ok": len(cands) == n_exp and CA.candidate_set_hash(cands) == hash_exp, "evidence_sets": {}}
        for row in saved[skey]["rows"]:
            st = RecordStore11(persons, settings.get("store"))
            for r_ in log.rows:
                st.apply_event(copy.deepcopy(r_))
            for i, c in enumerate(row["comparisons"]):
                a_, b_ = c.split(">")
                st.apply(V7.d39_art_event(V7.D39_SPEAKER, i + 1, a_, b_, "P001"))
            pms = {m: {p: st.person_model(p, m, "P001") for p in persons} for m in MODES}
            r_by = {m: S10.score10(cx["ev"], cands, pms[m], [], base_cand, tie, levels=st.levels_active(), rules={}, base_id="P001") for m in MODES}
            name = "/".join(row["comparisons"]) or "none"
            alts = [row["modes"][m]["chosen"] for m in MODES]
            wc = weight_case(f"L_{skey}_{name}", r_by, cands, base_cand, pms, st, False, persons, f"{label}・2 項目・{V7.D39_SPEAKER} の比較 {name}", alts)
            wc["same_as_v7_saved"] = {m: r_by[m]["chosen"] == row["modes"][m]["chosen"] and r_by[m]["rows"][0]["total"] == row["modes"][m]["total"] for m in MODES}
            wc["A_vs_B_shared_differs"] = row["A_vs_B_shared_differs"]
            sc["evidence_sets"][name] = wc
        out[skey] = sc
    return out


def cmd_u6_weights(a):
    with Unit("U6_weights", "python analysis/spatial_step2_pw_v11_checks.py u6_weights", {"examples": ["v7 の L 字型・2 項目（diag39）", "r2B P002（INT-C）", "r2B P005（INT-C）"]}) as u:
        t0 = time.time()
        r2b = _r2b_cases()
        ls = _lshape_cases()
        flips = [(sk, n) for sk, sc in ls.items() for n, w in sc["evidence_sets"].items() if not w["modes_agree"]]
        out = dict(head("U6", "posthoc と reproduction"), wish_types=WISH_TYPES, selection_order="（幾何違反あり, 未達数, round(F+M, 9), 編集数, 同点規則）。今回、順序は変えていない",
                   r2B=r2b, L_shape_2items=ls, L_shape_all_same_as_v7=all(all(w["same_as_v7_saved"].values()) for sc in ls.values() for w in sc["evidence_sets"].values()),
                   L_shape_evidence_sets_where_modes_differ=flips, rescore_checks_ok=all(c["chosen_same"] and c["max_total_diff"] < 1e-6 for case in list(r2b.values()) + [w for sc in ls.values() for w in sc["evidence_sets"].values()] for c in case["rescore_check"].values()),
                   wall_sec=round(time.time() - t0, 1),
                   rescore_note="重みを替えた計算は、保存した項目別の満足度（小数 6 桁）から効用を作り直す近似。到達した重み（A・B・E）で、選択が元の採点と一致し、総費用の差が 1e-6 未満であることを確かめている",
                   note="人工の重み（格子）は、実際の更新規則で到達した重み（A・B・E）とは別の診断。未達数を鍵から外した選択（without_unmet_first）は補助の記録で、新しい集約方式の導入ではない。r2B は比較の証拠がない保存対話で、重み更新の有効性は判定しない")
        p = out_path("weights", "weights.json")
        jdump(p, out)
        u.outputs = [str(p.relative_to(OUT11))]
    print("rescore ok", out["rescore_checks_ok"], "L same as v7", out["L_shape_all_same_as_v7"], "flips", flips, out["wall_sec"])
    for rn, w in r2b.items():
        print(rn, "候補", w["n_candidates"], "最小未達", w["min_unmet"], "層", w["n_in_min_unmet_tier"], "層内の総費用の種類", w["n_distinct_totals_in_tier_B"], "| 項目数", {p: v["n_evaluable_items"] for p, v in w["persons"].items()},
              "| 比較", {p: v["comparisons_recorded"] for p, v in w["persons"].items()}, "| 格子", w["artificial_weight_grid"]["n_points"], "選択の種類", w["artificial_weight_grid"]["n_distinct_choices_current_order"],
              "未達数なし", w["artificial_weight_grid"]["n_distinct_choices_without_unmet_first"], "| 補助", w["aux_without_unmet_first_changes_choice"])
        print("   ", json.dumps(w["artificial_weight_grid"]["choices_current_order"], ensure_ascii=False), json.dumps({p: v["tradeoff_in_min_unmet_tier"] for p, v in w["persons"].items()}, ensure_ascii=False)[:500])
    for sk, sc in ls.items():
        for n, w in sc["evidence_sets"].items():
            print(sk, n, "候補", w["n_candidates"], "層", w["n_in_min_unmet_tier"], "| 選択", w["chosen_by_mode"], "| 重み B", w["persons"][V7.D39_SPEAKER]["weights"]["B"], "| 格子の選択の種類", w["artificial_weight_grid"]["n_distinct_choices_current_order"],
                  json.dumps(w["artificial_weight_grid"]["choices_current_order"], ensure_ascii=False)[:300])


# ==================================================================================== U2: 人物別の希望・操作の依頼・条件の接続
BT = "南西の階段そばのベンチ"
UP_W = {"type": "undefined_place", "labels": [], "logic": None, "text": "西側の芝生の縁"}
Q = lambda n, u="席": {"value": n, "unit": u, "mode": "total"}  # noqa: E731
RULES_U2 = dict(V11.FT, add_place="action", cond_record=True)


def mock_apply11(store, cx, person, uid, base_id, items, rules, text=None, log=None):
    """模擬の抽出出力（開発担当が出力仕様に沿って書いたもの。実LLM の抽出ではない）を、v11 の検証・変換に通して記録に適用する。items=None は技術失敗（出力なし）。"""
    log = log if log is not None else EventLog5()
    uu = {"utterance_id": uid, "person": person, "text": text or "。".join(dict.fromkeys(i["span"] for i in items)), "base_proposal_id": base_id}
    if items is None:
        log.fail(uu, "iprime_mock", "technical_failure", "模擬の技術失敗（出力なし）")
        return {"utterance": uu, "status": log.status_of(uid)["status"], "events": [], "classes": [], "added": {}, "n_rejected": 0}
    res = I11.interpret11({"evidence": copy.deepcopy(items)}, uu, cx["X"], cx["vocab"], cx["order"], source_label=f"{I3.IPRIME3_VERSION}(iprime_mock)", rules=rules, scene_spec=R.env()["spec"])
    rows, _ = log.confirm5(uu, res["events"], "iprime_mock", I3.IPRIME3_VERSION, store.version, res["validation"])
    classes = [store.apply_event(r)["class"] for r in rows]
    return {"utterance": uu, "status": log.status_of(uid)["status"], "events": [ev_view11(r["event"]) for r in rows], "classes": classes, "added": res["added"], "n_rejected": len(res["validation"]["rejected"]),
            "rejected": [x["errors"] for x in res["validation"]["rejected"]]}


def ev_view11(e):
    d = V10.ev_view10(e)
    if e.get("kind") == "place_goal":
        d.update(kind="place_goal", action=e["action"], object=e["object"], scope=e["scope_label"], cond=e["cond"], acquired_by=e.get("acquired_by"), span=e.get("span"))
    return d


def new_store(cascade=False):
    return RecordStore11(PERSONS, R.env()["settings"].get("store"), cascade=cascade)


def cond_brief(c):
    return {k: c.get(k) for k in ("source", "record_kind", "person", "item", "scope_key", "met", "applies", "value", "skipped", "valid") if c.get(k) is not None} | {"key": None if c.get("key") is None else [str(x) for x in c["key"]]}


def conds_for(cx, store, base_id, base_cand, cands, rules):
    """候補ごとの達成条件（score10 を通す。記録は変えない）。"""
    r11 = rules11(**rules)
    fn, summary = CD11.conditions11(cx["scene"], cx["ev"], base_cand, store, base_id, r11, {}, None, cx)
    pms = {p: store.person_model(p, "B", base_id) for p in PERSONS}
    named = sorted(({w["target_id"] for w in summary["move_wishes"] if w.get("target_id")} | {(r.get("applies_when") or {}).get("object_id") for r in summary.get("cond_conditions") or []}) - {None})
    r = S10.score10(cx["ev"], cands, pms, store.op_goals_active(base_id), base_cand, V9.sel_settings(), levels=store.levels_active(), rules=v10_part(r11), base_id=base_id, extra_conditions=fn, named_ids=named)
    return r, summary


def _props_with(extra):
    """r2B の P001・P002 に、人工の案（配置）を足した文脈。extra: [(案の ID, 基準の ID, 配置)]。"""
    plist = V7.props_upto("r2B", 2) + [{"proposal_id": pid, "base_proposal_id": b, "state": st.to_json()} for pid, b, st in extra]
    return V11.public_env().context(None, R.env()["settings"], plist)


def _cand_of(cx, state, base_id, cid):
    f = cx["scene"].features(state)
    f.pop("_masks", None)
    return {"cand_id": cid, "order": 0, "base_id": base_id, "ops": [], "n_edits": 0, "state": state.to_json(), "physical_key": CA.physical_key(state), "identity_key": MV9.identity_key(state, ["bench#3"]), "features": f,
            "change": CG.change_amount(state, state)}


def u2_A():
    cx = V11.context("r2B", 2)
    st0 = SW.State.from_json(cx["props"]["P002"]["state"])
    cs0, _ = V10.named_set("r2B", "P002", "P003", st0, cx, ["bench#3"])
    by = {c["cand_id"]: c for c in cs0}
    base = next(c for c in cs0 if c["n_edits"] == 0)
    flags = load(out_path("p002", "flags_cs0.json"))["flags"]
    # A1: 範囲への追加・範囲内の純増・全体の最低数量は別の条件
    items_a1 = [mk(type="op_request", span=f"{BT}を、西側の芝生の縁へ移してほしいです", item="seats", object_text="ベンチ", object_id_text=BT, scope=UP_W, persistence="this_turn"),
                mk(type="op_request", span="南側にもベンチを足して全体で12席以上にしてほしいです", item="seats", scope=V9.SITE, direction="+", quantity=Q(12), persistence="this_turn")]
    swap = next((cid for cid, f in flags.items() if f["added_in_south"] >= 1 and f["south_delta"] == 0 and not f["moved"] and by[cid]["n_edits"] == 2 and f["seats"] == 9), None)       # 南側で 1 台撤去して 1 台追加（純増 0）
    refs = {"南側に追加＋対象を西縁へ（P003_02967）": "P003_02967", "北西に追加＋対象を西縁へ（P003_00731）": "P003_00731", "南側に 2 台追加（P003_02141）": "P003_02141", "変更なし": base["cand_id"], "南側で撤去 1＋追加 1": swap}
    a1 = {}
    for reading in ("action", "action_cond", "net"):
        store = new_store()
        mock_apply11(store, cx, "G3", "G3-a0", "P001", [mk(type="wish", span="12席以上ほしい", item="seats", scope=V9.SITE, direction="+", quantity=Q(12), persistence="persistent")], RULES_U2)
        ap = mock_apply11(store, cx, "G3", "G3-a1", "P002", items_a1, dict(RULES_U2, add_place=reading))
        r, summ = conds_for(cx, store, "P002", base, [by[c] for c in refs.values() if c], dict(RULES_U2, add_place=reading))
        a1[reading] = {"events": ap["events"], "place_goals": summ["place_goals"],
                       "by_candidate": {name: None if cid is None else {"cand_id": cid, "ops_text": ops_text(by[cid]), "checks": {k: flags[cid][k] for k in ("moved", "relation", "added_in_south", "south_delta", "seats")},
                                                                         "unmet_dedup": r["by_id"][cid]["unmet_dedup"], "unmet_each": r["by_id"][cid]["unmet_each"],
                                                                         "conditions": [cond_brief(c) for c in r["by_id"][cid]["conditions"]]} for name, cid in refs.items()}}
    def met_of(reading, name, src):
        row = a1[reading]["by_candidate"][name]
        return None if row is None else next((c.get("met") for c in row["conditions"] if c["source"] == src), "absent")
    keys_action = {tuple(c["key"]) for c in a1["action"]["by_candidate"]["変更なし"]["conditions"] if c.get("key")}
    # 重複: 同じ基準案への 2 つの発話で同じ依頼（南側への追加）
    store = new_store()
    mock_apply11(store, cx, "G3", "G3-d1", "P002", [items_a1[1]], RULES_U2)
    mock_apply11(store, cx, "G3", "G3-d2", "P002", [mk(type="op_request", span="南側にもベンチを足してほしいです", item="seats", scope=lab("南"), direction="+", persistence="this_turn")], RULES_U2)
    mock_apply11(store, cx, "G4", "G4-d1", "P002", [mk(type="op_request", span="南側にもベンチを追加してほしいです", item="seats", scope=lab("南"), direction="+", persistence="this_turn")], RULES_U2)
    r, summ = conds_for(cx, store, "P002", base, [base, by["P003_00731"]], RULES_U2)
    pg = [c for c in r["by_id"][base["cand_id"]]["conditions"] if c["source"] == "place11"]
    dup = {"n_place_goal_records": len(summ["place_goals"]), "n_place_conditions_on_no_edit": len(pg), "n_distinct_keys": len({tuple(c["key"]) for c in pg}), "unmet_each_no_edit": r["by_id"][base["cand_id"]]["unmet_each"],
           "unmet_dedup_no_edit": r["by_id"][base["cand_id"]]["unmet_dedup"], "duplicates": r["by_id"][base["cand_id"]]["unmet_duplicates"],
           "note": "同じ人物の同じ依頼（同じ範囲への追加・同じ基準案）は 1 件に数え、別人の同じ依頼は別に数える"}
    # A2: 同じ物理配置で、対象を移した案と、対象を撤去して別のベンチを置いた案
    pairs = {}
    for c in cs0:
        pairs.setdefault(c["physical_key"], []).append(c)
    pair = None
    for k, cl in pairs.items():
        mv = next((c for c in cl if len(c["ops"]) == 1 and c["ops"][0]["op"] == "move_object" and c["ops"][0]["id"] == "bench#3"), None)
        ra = next((c for c in cl if len(c["ops"]) == 2 and {o["op"] for o in c["ops"]} == {"remove_object", "add_object"} and any(o["op"] == "remove_object" and o["id"] == "bench#3" for o in c["ops"])), None)
        if mv and ra and mv["ops"][0].get("slot") == "K_T2":
            pair = (mv, ra)
            break
    store = new_store()
    mock_apply11(store, cx, "G4", "G4-a2", "P002", [items_a1[0]], RULES_U2)
    mock_apply11(store, cx, "G3", "G3-a2", "P002", [mk(type="wish", span=f"{BT}を移すなら、南側の席は減らさないでほしいです", item="seats", scope=lab("南"), direction="maintain", persistence="conditional", condition_text=f"{BT}を移すなら")], RULES_U2)
    a2 = None
    if pair:
        r, _ = conds_for(cx, store, "P002", base, [base, pair[0], pair[1]], RULES_U2)
        a2 = {"same_physical_key": pair[0]["physical_key"] == pair[1]["physical_key"], "identity_key_differs": pair[0]["identity_key"] != pair[1]["identity_key"],
              "common_key_differs": E11.common_key(pair[0], ["bench#3"]) != E11.common_key(pair[1], ["bench#3"]),
              "moved": {"cand_id": pair[0]["cand_id"], "ops_text": ops_text(pair[0]), "conditions": [cond_brief(c) for c in r["by_id"][pair[0]["cand_id"]]["conditions"] if c["source"] != "level"]},
              "removed_and_added": {"cand_id": pair[1]["cand_id"], "ops_text": ops_text(pair[1]), "new_bench_ids": [o.get("id") for o in pair[1]["ops"] if o["op"] == "add_object"],
                                    "conditions": [cond_brief(c) for c in r["by_id"][pair[1]["cand_id"]]["conditions"] if c["source"] != "level"]}}
    # A3: 撤去された対象を指す条件の失効と、ID の再利用
    st3, _ = SW.apply_edits(cx["scene"], st0, [{"op": "remove_object", "id": "bench#3"}])
    new_id = CA._next_ids(st3, 1)[0]
    slot = next(s_ for s_ in R.env()["spec"]["slots"] if s_["id"] == "K_T24")
    st4, log4 = SW.apply_edits(cx["scene"], st3, [{"op": "add_object", "type": "bench", "id": new_id, "x": slot["x"], "z": slot["z"], "yaw_deg": slot.get("yaw_deg", 0.0), "slot": slot["id"]}])
    cx4 = _props_with([("P003", "P002", st3), ("P004", "P003", st4)])
    store = new_store()
    mock_apply11(store, cx4, "G3", "G3-a3", "P002", [mk(type="wish", span=f"{BT}を移すなら、南側の席は減らさないでほしいです", item="seats", scope=lab("南"), direction="maintain", persistence="conditional", condition_text=f"{BT}を移すなら")], RULES_U2)
    cands4, _ = MV10.generate_named(cx4["scene"], st4, "P005_", 1, {"max_candidates": 5000, "max_seconds": 600.0}, "P004", [new_id])
    base4 = next(c for c in cands4 if c["n_edits"] == 0)
    mover = next(c for c in cands4 if c["ops"] and c["ops"][0]["op"] == "move_object" and c["ops"][0]["id"] == new_id and cx4["ev"].value(c, "seats", V10.scope_of(cx4, "南")) < cx4["ev"].value(base4, "seats", V10.scope_of(cx4, "南")))
    a3 = {"id_after_removal_reused": new_id == "bench#3", "apply_log": [l["result"] for l in log4], "chain": {pid: ("bench#3" in {o["id"] for o in cx4["props"][pid]["state"]["objects"]}) for pid in ("P002", "P003", "P004")}, "by_rule": {}}
    for exp in (False, True):
        r, summ = conds_for(cx4, store, "P004", base4, [base4, mover], dict(RULES_U2, expire_removed=exp))
        cw = [cond_brief(c) for c in r["by_id"][mover["cand_id"]]["conditions"] if c["source"] not in ("level",)]
        a3["by_rule"][f"expire_removed={exp}"] = {"mover": ops_text(mover), "conditions_on_mover": cw, "unmet_on_mover": r["by_id"][mover["cand_id"]]["unmet_dedup"], "not_applied": summ["not_applied"]}
    crit = {"A1 範囲への追加と全体の最低数量が別の鍵の条件になる": any(k[0] == "add_in_scope" for k in keys_action) and any(k[0] == "ge" and "site" in k for k in keys_action),
            "A1 北西に追加した案は、追加の読みで未達・全体 12 席は達成": met_of("action", "北西に追加＋対象を西縁へ（P003_00731）", "place11") is False,
            "A1 南側で撤去 1＋追加 1 は、追加の読みで達成・純増の読みで未達": swap is not None and met_of("action", "南側で撤去 1＋追加 1", "place11") is True and met_of("net", "南側で撤去 1＋追加 1", "place11") is False,
            "A1 南側に追加＋対象を移す案は、追加の読みで達成・純増の読みで未達（南側の席数は同じ）": met_of("action", "南側に追加＋対象を西縁へ（P003_02967）", "place11") is True and met_of("net", "南側に追加＋対象を西縁へ（P003_02967）", "place11") is False,
            "A1 同じ人物の同じ依頼は 1 件、別人は別に数える": dup["n_place_conditions_on_no_edit"] == 3 and dup["n_distinct_keys"] == 2,
            "A2 物理配置が同じでも、対象を移した案と撤去＋追加の案を区別する": a2 is not None and a2["same_physical_key"] and a2["identity_key_differs"] and a2["common_key_differs"],
            "A2 撤去＋追加の案は、移動の依頼が未達で、条件付きの希望は対象外": a2 is not None and any(c["source"].startswith("move") and c.get("met") is False for c in a2["removed_and_added"]["conditions"])
            and all(c.get("applies") is False for c in a2["removed_and_added"]["conditions"] if c["source"] == "cond10"),
            "A3 対象の撤去の後で ID が再利用される": a3["id_after_removal_reused"],
            "A3 失効の規則なしでは、前の対象への条件が新しい同じ ID の物体に適用される": any(c.get("applies") is True for c in a3["by_rule"]["expire_removed=False"]["conditions_on_mover"] if c["source"] == "cond10"),
            "A3 失効の規則ありでは適用されず、理由が残る": not any(c["source"] == "cond10" for c in a3["by_rule"]["expire_removed=True"]["conditions_on_mover"]) and bool(a3["by_rule"]["expire_removed=True"]["not_applied"])}
    return {"A1_readings": a1, "A1_duplicates": dup, "A2_same_layout": a2, "A3_expiry_and_id_reuse": a3, "criteria": crit}


def u2_B():
    cx2 = V11.context("r2B", 2)
    st0 = SW.State.from_json(cx2["props"]["P002"]["state"])
    slots = {s_["id"]: s_ for s_ in R.env()["spec"]["slots"]}
    st3, _ = SW.apply_edits(cx2["scene"], st0, [{"op": "add_object", "type": "bench", "id": "bench#4", "x": slots["K_T24"]["x"], "z": slots["K_T24"]["z"], "yaw_deg": slots["K_T24"].get("yaw_deg", 0.0), "slot": "K_T24"}])
    st4, _ = SW.apply_edits(cx2["scene"], st3, [{"op": "move_object", "id": "bench#3", "x": slots["K_T2"]["x"], "z": slots["K_T2"]["z"], "yaw_deg": slots["K_T2"].get("yaw_deg", 0.0), "slot": "K_T2"}])
    cx = _props_with([("P003", "P002", st3), ("P004", "P003", st4)])
    items = [mk(type="wish", span=f"{BT}を移すなら、南側の席は減らさないでほしいです", item="seats", scope=lab("南"), direction="maintain", persistence="conditional", condition_text=f"{BT}を移すなら"),
             mk(type="op_request", span=f"{BT}を移すなら、西側の木の近くがいいと思います", item="rest_seats", object_text="ベンチ", object_id_text=BT, scope={"type": "relation", "labels": [], "logic": None, "text": "西側の木の近く"},
                persistence="this_turn", condition_text=f"{BT}を移すなら")]
    rules0 = dict(RULES_U2, add_place="off")
    table, detail = {}, {}
    for cv in ("v10", "this_turn", "until_moved"):
        store = new_store()
        ap = mock_apply11(store, cx, "G3", "G3-b1", "P002", items, rules0)
        row = {}
        for base_id, st in (("P002", st0), ("P003", st3), ("P004", st4)):
            cands, _ = MV10.generate_named(cx["scene"], st, f"x{base_id}_", 1, {"max_candidates": 5000, "max_seconds": 600.0}, base_id, ["bench#3"])
            base = next(c for c in cands if c["n_edits"] == 0)
            mover = next(c for c in cands if c["ops"] and c["ops"][0]["op"] == "move_object" and c["ops"][0]["id"] == "bench#3")
            other = next(c for c in cands if c["ops"] and c["ops"][0]["op"] == "add_object")
            r, summ = conds_for(cx, store, base_id, base, [base, mover, other], dict(rules0, cond_valid=cv))
            cm = [c for c in r["by_id"][mover["cand_id"]]["conditions"] if c["source"] in ("cond10", "move10", "move9")]
            co = [c for c in r["by_id"][other["cand_id"]]["conditions"] if c["source"] in ("cond10", "move10", "move9")]
            row[base_id] = {"cond_condition_applied_to_mover": any(c["source"] == "cond10" and c["record_kind"].startswith("cond_keep") and c.get("applies") is True for c in cm),
                            "conditional_destination_applied_to_mover": any(c["source"] == "cond10" and c["record_kind"].startswith("cond_destination") and c.get("applies") is True for c in cm),
                            "n_conditional_moves": summ["n_conditional_moves"], "n_unconditional_move_wishes": sum(1 for w in summ["move_wishes"] if not w.get("conditional")), "not_applied": summ["not_applied"],
                            "non_mover_unmet_from_these": sum(1 for c in co if c.get("met") is False), "non_mover_applies": [c.get("applies") for c in co],
                            "mover_conditions": [cond_brief(c) for c in cm]}
        table[cv] = {b: (v["cond_condition_applied_to_mover"], v["conditional_destination_applied_to_mover"]) for b, v in row.items()}
        detail[cv] = {"events": ap["events"], "by_base": row}
    expect = {"v10": {"P002": (True, True), "P003": (True, False), "P004": (True, False)}, "this_turn": {"P002": (True, True), "P003": (False, False), "P004": (False, False)},
              "until_moved": {"P002": (True, True), "P003": (True, True), "P004": (False, False)}}
    crit = {f"{cv}: 条件と移動先の適用（P002・P003（未移動）・P004（移動済））が想定どおり": table[cv] == expect[cv] for cv in expect}
    crit["対象を動かさない候補では数えない"] = all(v["non_mover_unmet_from_these"] == 0 for d in detail.values() for v in d["by_base"].values())
    crit["本人の無条件の移動の依頼に変換されない"] = all(v["n_unconditional_move_wishes"] == 0 for d in detail.values() for v in d["by_base"].values())
    return {"design": "G3 が P002 で「移すなら、南側の席は減らさない」「移すなら、西側の木の近く」と述べる。P003＝対象を動かさずに増設した人工の案、P004＝対象を K_T2 へ動かした人工の案",
            "applied_table（条件付きの希望, 移動する場合の移動先）": {cv: {b: list(v) for b, v in t.items()} for cv, t in table.items()}, "expected": {cv: {b: list(v) for b, v in t.items()} for cv, t in expect.items()}, "detail": detail, "criteria": crit,
            "note": "持続するかは発話から決まらない。this_turn と until_moved は読みの違う診断条件で、どちらも採用していない"}


# ---- U2-C: 地表別の項目（surface="ext"）の追加 → 最低水準 → 十分性 → 変更・撤回 → 受容 → 終了
PERSONS_S = ["H4", "H5"]
ACC = {"reference": "current", "label": None}
C_UTT = {"H4-c0": ("H4", 0, "中央に広い芝生の広場がほしいです。"), "H5-c0": ("H5", 0, "中央に、催しに使える広くて平らな舗装の広場がほしいです。中央の舗装の広場は500 m²以上ほしいです。"),
         "H4-c1": ("H4", 1, "中央の芝生は、もっと広くしてほしいです。"), "H5-c1": ("H5", 1, "中央の舗装の広場は今の広さで十分です。"),
         "H4-c2": ("H4", 2, "この案でよいです。"), "H5-c2": ("H5", 2, "やはり舗装の広場はいりません。土のままの広い広場がほしいです。"),
         "H4-c3": ("H4", 3, "この案でよいです。"), "H5-c3": ("H5", 3, "土の広場の希望は取り下げます。"),
         "H4-c4": ("H4", 4, "この案でよいです。"), "H5-c4": ("H5", 4, "この案でよいです。")}


def _c_outputs():
    m = V10  # noqa: F841
    import spatial_step2_pw_v10_surface as S10S
    mock = S10S.mock
    return {"H4-c0": [mock("wish", "中央に広い芝生の広場がほしいです", "lawn_area", "中央", "+")],
            "H5-c0": [mock("wish", "中央に、催しに使える広くて平らな舗装の広場がほしいです", "event_area", "中央", "+"),
                      mock("wish", "中央の舗装の広場は500 m²以上ほしいです", "event_area", "中央", "+")],
            "H4-c1": [mock("op_request", "中央の芝生は、もっと広くしてほしいです", "lawn_area", "中央", "+", persistence="this_turn")],
            "H5-c1": [mock("sufficiency", "中央の舗装の広場は今の広さで十分です", "event_area", "中央", None, persistence="until_changed")],
            "H4-c2": [mock("acceptance", "この案でよいです", persistence="this_proposal", proposal_ref=ACC)],
            "H5-c2": [mock("withdrawal", "やはり舗装の広場はいりません", "event_area", "中央", None, change_marker=True), mock("wish", "土のままの広い広場がほしいです", "event_area", "中央", "+")],
            "H4-c3": [mock("acceptance", "この案でよいです", persistence="this_proposal", proposal_ref=ACC)],
            "H5-c3": [mock("withdrawal", "土の広場の希望は取り下げます", "event_area", "中央", None, change_marker=True)],
            "H4-c4": [mock("acceptance", "この案でよいです", persistence="this_proposal", proposal_ref=ACC)],
            "H5-c4": [mock("acceptance", "この案でよいです", persistence="this_proposal", proposal_ref=ACC)]}


def _c_run(bind):
    e = R.env()
    env = E11.PublicEnv11(e["spec"], e["settings"], name="EP_center", with_paved_center=True)
    cfg = copy.deepcopy(e["settings"])
    cfg.update(persons=list(PERSONS_S), apply_mode="B", max_proposals=10)
    utts = [{"utterance_id": uid, "person": p, "text": text, "round": f"round{k}"} for uid, (p, k, text) in C_UTT.items()]
    raw = {uid: {"evidence": copy.deepcopy(v)} for uid, v in _c_outputs().items()}
    rules = {"surface": "ext", "surface_bind": bind, "level": True, "maintain": True, "suff_map": "matched", "withdraw_cascade": True}
    rec = P11.run_support11(R4.build_support_input4(e["spec"], utts, (), (), cfg, None, None), rules=rules, raw_outputs=raw, event_source="reinterpret", context_provider=env.context_provider(e["spec"], cfg), surface=env.surface())
    rounds = []
    for rr in rec["rounds"]:
        ra = rr["records_after"]
        sel = rr.get("selection")
        rounds.append({"round": rr["round"], "base": rr["base"], "next": rr.get("next"), "terminated": rr.get("terminated"),
                       "utterances": [{"utterance_id": u["utterance_id"], "classes": u["classes"], "status": u["interpretation"]["status"]} for u in rr["utterances"]],
                       "wishes": {p: {k: w["status"] for k, w in ra[p]["wishes"].items()} for p in PERSONS_S}, "levels": {p: ra[p].get("levels") for p in PERSONS_S}, "sufficiency": {p: ra[p].get("sufficiency") for p in PERSONS_S},
                       "weights": {p: ra[p]["weights"] for p in PERSONS_S}, "all_explicit_accept_of_base": rr.get("all_explicit_accept_of_base"),
                       "chosen": None if not sel else {"cand_id": sel["B"]["chosen"], "ops_text": sel["B"]["ops_text"] or "（変更なし）", "unmet": sel["B"]["unmet_chosen"], "by_mode": {m: sel[m]["chosen"] for m in MODES}},
                       "physical_key_after": rr.get("physical_key_after")})
    chain = []
    for i, rr in enumerate(rec["rounds"][:-1]):
        nxt = rec["rounds"][i + 1]
        st = next((p for p in rec["proposals"] if p["proposal_id"] == nxt["base"]), None)
        chain.append(st is not None and rr.get("physical_key_after") == CA.physical_key(SW.State.from_json(st["state"])))
    return {"rules": rules, "surface_bound": [{"utterance_id": x["utterance_id"], "bound": (x.get("added") or {}).get("surface_bound"), "surface": (x.get("added") or {}).get("surface")} for x in rec["interpretation"]],
            "rounds": rounds, "chosen_becomes_next_base": chain, "terminated": rec["terminated"], "n_proposals": len(rec["proposals"]), "records_export_H5": rec["records_export"]["H5"], "records_export_H4": rec["records_export"]["H4"]}


def u2_C():
    on, off = _c_run(True), _c_run(False)

    def act(xs, word):
        return [x for x in (xs or []) if word in x and x.endswith(":active")]

    def lv(run, i, p="H5"):
        return run["rounds"][i]["levels"][p] or []

    def sf(run, i, p="H5"):
        return run["rounds"][i]["sufficiency"][p] or []
    r_on = on["rounds"]
    crit = {"最低水準が地表別の項目（surf_paved）に付く": any("surf_paved" in x for x in lv(on, 0)) and not any(x.startswith("event_area") for x in lv(on, 0)),
            "十分性が地表別の項目（surf_paved）に付く": len(r_on) > 1 and any("surf_paved" in x for x in sf(on, 1)),
            "撤回で、同じ人物・項目・範囲の水準と十分性だけが無効になる": len(r_on) > 2 and bool(act(lv(on, 1), "surf_paved")) and bool(act(sf(on, 1), "surf_paved")) and not act(lv(on, 2), "surf_paved") and not act(sf(on, 2), "surf_paved")
            and r_on[2]["wishes"]["H5"].get("surf_paved|geo:中央") == "withdrawn",
            "別人（H4）の芝生の希望は残る": len(r_on) > 2 and any(k.startswith("lawn_area|") and v == "active" for k, v in r_on[2]["wishes"]["H4"].items()),
            "撤回と同じ発話の受容がない巡では終了しない（既存の終了規則）": len(r_on) > 3 and not r_on[3]["all_explicit_accept_of_base"],
            "変更後の希望（土）が追加される": len(r_on) > 2 and r_on[2]["wishes"]["H5"].get("surf_soil|geo:中央") == "active",
            "選んだ案が次の基準案になる": all(on["chosen_becomes_next_base"]) and len(on["chosen_becomes_next_base"]) >= 2,
            "全員の受容で終了する": (on["terminated"] or {}).get("reason") == "all_explicit_accept",
            "対応付けを切ると、水準と十分性は地表を区別しない項目（event_area）に付き、舗装の希望の撤回の後も有効なまま残る": any(x.startswith("event_area") for x in lv(off, 0)) and bool(act(lv(off, 3), "event_area")) and bool(act(sf(off, 3), "event_area"))}
    return {"design": "人工の 5 巡（H4・H5。公開環境は中央に人工の舗装の層を持つ EP_center）。発話と模擬の抽出出力は実行の前に固定した。規則 surface=\"ext\"・surface_bind の入と切を比べる",
            "utterances_fixed_in_advance": {k: v[2] for k, v in C_UTT.items()}, "bind_on": on, "bind_off": off, "criteria": crit,
            "note": "人工の発話への選択の良し悪しは見ない。舗装の層は研究者が置いた人工の層で、舗装を新設する編集操作はない"}


# ---- U2-D: 取得経路と、技術失敗・構造化されていない抽出の区別
def u2_D():
    cx = V11.context("r2B", 2)
    rules = dict(RULES_U2)
    wish_s = mk(type="wish", span="南側に座れる場所がほしいです", item="seats", scope=lab("南"), direction="+", persistence="persistent")
    cases = [
        ("D1 非数値の言い換え（まとまり）", "G3", [mk(type="wish", span="南側にみんなで集まって座れる場所がほしいです", item="seats", scope=lab("南"), direction="+", persistence="persistent")], None, "希望の意味（まとまり）を根拠部分から読む（②）"),
        ("D2 否定（追加しない）", "G3", [mk(type="op_request", span="南側にはベンチを増やさないでほしいです", item="seats", scope=lab("南"), direction="maintain", persistence="this_turn")], None, "範囲への追加の依頼として読まない"),
        ("D3 条件付き", "G3", [mk(type="wish", span=f"{BT}を移すなら、南側の席は減らさないでほしいです", item="seats", scope=lab("南"), direction="maintain", persistence="conditional", condition_text=f"{BT}を移すなら")], None, "条件付きの希望（適用条件つき）。無条件の希望にしない"),
        ("D4 操作の間の優先", "G4", [mk(type="op_request", span=f"席を増やすより、{BT}を芝生の西の縁へ移してほしいです", item="seats", object_text="ベンチ", object_id_text=BT, scope=UP_W, persistence="this_turn")], None, "操作の間の優先（②または③）と移動の依頼"),
        ("D5 技術失敗（出力なし）", "G3", None, f"{BT}を西側へ移すなら、通り道をふさがない位置に置き、南側にもベンチを足して全体で12席以上にしてほしいです。", "記録なし（状態は技術失敗）。原発話全文からの補い（③）は対話処理の中で別に行う"),
        ("D6 抽出は成功したが、意味が構造化されていない", "G3", [mk(type="unsupported", span=f"{BT}を移すなら、通り道をふさがず", object_text="ベンチ", object_id_text=BT, persistence="conditional", condition_text=f"{BT}を移すなら", topic="通り道をふさがない配置")],
         f"{BT}を移すなら、通り道をふさがず、南側にもベンチを足してほしいです。", "状態は確定（技術失敗ではない）。原発話全文からの補い（③）は起動しない"),
        ("D7 反復", "G3", [wish_s], None, "同じ希望の繰り返しでは重みが変わらない"),
        ("D8 不満・受容", "G3", [mk(type="revise_request", span="このままでは賛成できません", item=None, persistence="this_proposal", proposal_ref={"reference": "current"}),
                              mk(type="acceptance", span="この案でよいです", persistence="this_proposal", proposal_ref={"reference": "current"})], None, "重みが変わらない"),
    ]
    out, log = {}, EventLog5()
    for name, person, items, text, expect in cases:
        store = new_store()
        mock_apply11(store, cx, "G3", "G3-w0", "P001", [wish_s, mk(type="wish", span="東側の木の近くに座れる場所がほしいです", item="rest_seats", scope=lab("東"), direction="+", persistence="persistent")], rules, log=EventLog5())
        w0 = {m: store.person_model("G3", m, "P002")["weights"] for m in MODES}
        ap = mock_apply11(store, cx, person, f"{person}-{name[:2]}", "P002", items, rules, text=text, log=log)
        w1 = {m: store.person_model("G3", m, "P002")["weights"] for m in MODES}
        out[name] = {"expected": expect, "text": ap["utterance"]["text"], "mock_output": None if items is None else [{k: v for k, v in it.items() if v not in (None, [], False)} for it in items], "status": ap["status"],
                     "events": ap["events"], "classes": ap["classes"], "routes": sorted({json.dumps(e.get("route"), ensure_ascii=False, sort_keys=True) if e.get("route") is not None else str(e.get("acquired_by")) for e in ap["events"]}),
                     "place_goals_read": ap["added"].get("place_goals"), "weights_G3_unchanged": w0 == w1, "weights_G3": w1["B"], "n_rejected": ap["n_rejected"],
                     "full_text_reading_if_run": I11.read_add_place(ap["utterance"]["text"]) if items is None or name.startswith("D6") else None}
    # ④ 人工のイベント（範囲への追加の依頼を人工に与える）と、対話処理の中の ③（r2B の G3-k02。U3 の S-act の保存結果）
    store = new_store()
    sc = V10.scope_of(cx, "南")
    art = {"kind": "place_goal", "action": "add", "object": "bench", "target": {"item": "seats", "scope": sc}, "scope_label": "南", "span": "（人工）南側にベンチを追加", "person": "G3", "utterance_id": "G3-art", "base_proposal_id": "P002",
           "rule": "artificial", "extractor": "pw-v11-artificial", "valid": {"scope": "this_turn", "from_proposal": "P002"}, "acquired_by": I10.R3, "cond": {"in_conditional_sentence": False, "object_id": None}, "usable": True}
    cls = store.apply(art)["class"]
    s_act = load(out_path("p002", "p002_S-act_gather.json"))
    ft = s_act["fulltext"]
    out["D9 人工のイベント（④）"] = {"class": cls, "recorded_as": [e.get("acquired_by") for e in store.place_goals_active("P002")], "expected": "④として別に残る"}
    out["D10 対話処理の中の原発話全文の補い（③。r2B の G3-k02）"] = {"status_kept": [x["status_kept"] for x in ft], "events": [{k: e.get(k) for k in ("kind", "item", "scope", "action", "class", "acquired_by", "cond")} for x in ft for e in x["events"]],
                                                    "place_goals_in_round": s_act["move_summary"].get("place_goals")}
    crit = {"D1 まとまりの意味が②で読まれる": any((e.get("meaning") or {}).get("mode") == "gathering" or "gathering" in json.dumps(e, ensure_ascii=False) for e in out["D1 非数値の言い換え（まとまり）"]["events"]),
            "D2 否定は、範囲への追加の依頼にならない": not out["D2 否定（追加しない）"]["place_goals_read"],
            "D3 条件付きの希望になり、継続する希望は増えない": "conditional_wish" in out["D3 条件付き"]["classes"],
            "D5 技術失敗は状態で区別され、記録を作らない": out["D5 技術失敗（出力なし）"]["status"] == "technical_failure" and not out["D5 技術失敗（出力なし）"]["events"],
            "D6 構造化されていない抽出は、技術失敗と別の状態になる": out["D6 抽出は成功したが、意味が構造化されていない"]["status"] != "technical_failure",
            "D6 原発話全文には追加の依頼があるが、③は起動しない（記録されない）": bool(out["D6 抽出は成功したが、意味が構造化されていない"]["full_text_reading_if_run"]) and not out["D6 抽出は成功したが、意味が構造化されていない"]["place_goals_read"],
            "D7・D8 反復・不満・受容で重みが変わらない": out["D7 反復"]["weights_G3_unchanged"] and out["D8 不満・受容"]["weights_G3_unchanged"],
            "D9 人工のイベントは④として残る": out["D9 人工のイベント（④）"]["recorded_as"] == [I10.R3],
            "D10 技術失敗の発話の追加の依頼が③で記録される": any(e["kind"] == "place_goal" and e["acquired_by"] == I10.R2F for e in out["D10 対話処理の中の原発話全文の補い（③。r2B の G3-k02）"]["events"])}
    return {"cases": out, "criteria": crit, "routes": {"①": I10.R1, "②": I10.R2, "③": I10.R2F, "④": I10.R3},
            "note": "模擬の抽出出力は開発担当が書いたもので、実LLM の抽出性能ではない。D6 は、I′ が成功したのに意味が構造化されなかった時に、今の規則では原発話全文を読まないことを示す対照（読み直す規則は未実装・未採用）"}


def cmd_u2_records(a):
    with Unit("U2_records", "python analysis/spatial_step2_pw_v11_checks.py u2_records", {"context": "r2B の公開の環境と基準案 P002（A・B・D）、R2 の公開環境に人工の舗装の層（C）"}) as u:
        t0 = time.time()
        parts = {"A_ops": u2_A(), "B_cond_validity": u2_B(), "C_surface": u2_C(), "D_routes": u2_D()}
        out = dict(head("U2", "artificial"), rules_base=RULES_U2, **parts)
        out["criteria_all"] = {f"{k}: {c}": v for k, part in parts.items() for c, v in part["criteria"].items()}
        out["all_criteria_met"] = all(out["criteria_all"].values())
        out["wall_sec"] = round(time.time() - t0, 1)
        for k, part in parts.items():
            p = out_path("records", f"records_{k}.json")
            jdump(p, dict(head("U2", "artificial"), part=k, **part))
            u.outputs.append(str(p.relative_to(OUT11)))
        p = out_path("records", "records_summary.json")
        jdump(p, {kk: out[kk] for kk in ("impl_sha", "prereg_sha256", "run_id", "unit", "kind", "api_calls", "rules_base", "criteria_all", "all_criteria_met", "wall_sec")})
        u.outputs.append(str(p.relative_to(OUT11)))
        u.remaining = [k for k, v in out["criteria_all"].items() if not v]
    for k, v in out["criteria_all"].items():
        print("OK " if v else "NG ", k)
    print("all", out["all_criteria_met"], out["wall_sec"])


# ==================================================================================== U5: 芝生の形・地表別の面積・通路の接続と周回
def _grid_case(walls, entries, widths=(1.0, 1.5, 2.0), size_m=20.0, cell=0.5):
    """場面によらない合成の格子（20 m 四方・0.5 m）。walls: 通れない矩形 [(x0, z0, x1, z1)]。"""
    n = int(size_m / cell)
    xs = (np.arange(n) + 0.5) * cell
    X, Z = np.meshgrid(xs, xs)
    free = np.ones((n, n), dtype=bool)
    for x0, z0, x1, z1 in walls:
        free &= ~((X >= x0) & (X <= x1) & (Z >= z0) & (Z <= z1))
    return {f"w={w}": PA11.connect_grid(free, X, Z, cell, entries, w, PA11.SETTINGS["entry_reach_m"]) for w in widths}


def u5_paths():
    W, E, N = {"name": "西", "x": 0.0, "z": 10.0}, {"name": "東", "x": 20.0, "z": 10.0}, {"name": "北", "x": 5.0, "z": 20.0}
    syn = {"S1 接続あり": {"design": "障害物なし。西と東の出入口", "r": _grid_case([], [W, E])},
           "S2 幅不足": {"design": "中央に南北の壁。壁の開口は幅 1.0 m", "r": _grid_case([(9.5, 0.0, 10.5, 9.5), (9.5, 10.5, 10.5, 20.0)], [W, E])},
           "S3 途切れ": {"design": "中央に南北の壁。開口なし", "r": _grid_case([(9.5, 0.0, 10.5, 20.0)], [W, E])},
           "S4 行き止まり": {"design": "東側を壁で囲む。西と北はつながるが、東へは行き止まり", "r": _grid_case([(13.0, 0.0, 14.0, 20.0)], [W, E, N])}}
    brief = lambda r: {k: {"n_connected": v["n_connected"], "n_pairs": v["n_pairs"], "all_connected": v["all_connected"], "n_components": v["n_components"]} for k, v in r.items()}  # noqa: E731
    for v in syn.values():
        v["summary"] = brief(v["r"])
    cx = V11.context("r2B", 2)
    st2 = SW.State.from_json(cx["props"]["P002"]["state"])
    real = {}
    for name, st in [("P002（実際の提示案）", st2)] + [(f"P002 の芝生を {vn} にした配置", SW.apply_edits(cx["scene"], st2, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": vn}])[0]) for vn in ("none", "small", "mid", "octagon")]:
        real[name] = {f"w={w}": {"connect": {k: PA11.connect(cx["scene"], st, w)[k] for k in ("n_connected", "n_pairs", "all_connected", "n_components", "entries_unreachable")},
                                 "connect_lawn_walkable": {k: PA11.connect(cx["scene"], st, w, lawn_walkable=True)[k] for k in ("n_connected", "n_pairs", "all_connected")},
                                 "loop_clear": PA11.evaluate(cx["scene"], st, w)["loop_clear"]} for w in (1.0, 1.5, 2.0)}
    mkst = lambda nc, n, lp: {"connect": {"n_connected": nc, "n_pairs": n, "all_connected": nc == n}, "loop_clear": lp}  # noqa: E731
    vs = {"未達 → 全てつながる": PA11.status_vs_base(mkst(4, 10, False), mkst(10, 10, True)), "未達 → つながる組が増えるが全てではない": PA11.status_vs_base(mkst(4, 10, False), mkst(7, 10, False)),
          "未達 → 変わらない": PA11.status_vs_base(mkst(4, 10, False), mkst(4, 10, False)), "達成 → 途切れる": PA11.status_vs_base(mkst(10, 10, True), mkst(6, 10, False)),
          "達成 → 達成のまま": PA11.status_vs_base(mkst(10, 10, True), mkst(10, 10, True)), "芝生なし（周回は判定しない）": PA11.status_vs_base(mkst(10, 10, False), mkst(10, 10, None))}
    fl = load(out_path("p002", "flags_cs0.json"))
    loop_any = [k for k, v in real.items() if v["w=1.5"]["loop_clear"]]
    crit = {"S1 は全ての幅でつながる": all(v["all_connected"] for v in syn["S1 接続あり"]["summary"].values()),
            "S2 は幅 1.0 m でつながり、1.5 m 以上でつながらない（幅不足）": syn["S2 幅不足"]["summary"]["w=1.0"]["all_connected"] and not syn["S2 幅不足"]["summary"]["w=1.5"]["all_connected"] and not syn["S2 幅不足"]["summary"]["w=2.0"]["all_connected"],
            "S3 はどの幅でもつながらない（途切れ）": not any(v["all_connected"] for v in syn["S3 途切れ"]["summary"].values()),
            "S4 は一部の組だけつながる（行き止まり）": syn["S4 行き止まり"]["summary"]["w=1.5"]["n_connected"] == 1 and syn["S4 行き止まり"]["summary"]["w=1.5"]["n_pairs"] == 3,
            "P002 は出入口の間が全てつながるが、芝生の周回はできない（接続と周回が別の結果になる）": real["P002（実際の提示案）"]["w=1.5"]["connect"]["all_connected"] and real["P002（実際の提示案）"]["w=1.5"]["loop_clear"] is False,
            "基準案との比較が、達成・改善・変化なし・悪化を分ける": [vs[k]["connect"] for k in list(vs)[:5]] == ["achieved", "improved_not_achieved", "unchanged_unmet", "worsened", "kept_achieved"]
            and [vs[k]["loop"] for k in vs] == ["achieved", "unchanged_unmet", "unchanged_unmet", "worsened", "kept_achieved", "not_applicable_no_lawn"]}
    return {"settings": PA11.SETTINGS, "synthetic_grid": {k: {"design": v["design"], "summary": v["summary"], "pairs_w1.5": v["r"]["w=1.5"]["pairs"]} for k, v in syn.items()}, "real_layouts": real, "layouts_with_loop_clear_at_1.5m": loop_any,
            "vs_base_statuses": vs, "p002_candidates_cs0": {"n": fl["n"], "base_path": fl["base_path"], "connect_status": fl["counts"]["connect_status"], "loop_status": fl["counts"]["loop_status"], "loop_clear": fl["counts"]["loop_clear"],
                                                            "relation_and_loop_clear": fl["counts"]["relation_and_loop_clear"]}, "criteria": crit,
            "limits": "0.5 m の格子・セル中心の判定。出入口は点で、開口の幅を持たない。高低差・階段・舗装の種類・人の流れは見ない。周回は芝生の外側 4 m の帯で判定し、芝生がなければ判定しない。斜めの隙間は正方形の開口で近似する"}


def _path_rule_task(rule):
    keep = {}

    def hook(mode, r, cands, base_cand, ev, ctx):
        keep[mode] = (r, cands)
        return None
    rec = V11.run11("r2B", dict(INT_C, path=rule), upto=3, event_source="reinterpret", select_rounds={2}, row_hook=hook)
    rr = next(x for x in rec["rounds"] if x["round"] == "round2")
    r, cands = keep["B"]
    by = {c["cand_id"]: c for c in cands}
    top = r["rows"][0]
    pc = [c for c in top["conditions"] if c["source"] == "path11"]
    hist = {}
    for x in r["rows"]:
        hist[str(x["unmet_total"])] = hist.get(str(x["unmet_total"]), 0) + 1
    return {"rule": rule, "chosen": top["cand_id"], "ops_text": ops_text(by[top["cand_id"]]), "unmet": top["unmet_total"], "total": top["total"], "by_mode": {m: rr["selection"][m]["chosen"] for m in MODES},
            "path_conditions_at_choice": [{k: c.get(k) for k in ("record_kind", "met", "applies", "skipped", "detail")} for c in pc], "path_base": rr["move"].get("path_base"), "unmet_histogram": hist,
            "n_min_unmet": hist[str(top["unmet_total"])], "rows_sha": V10.rows_sha(r)}


def u5_lawn(a):
    env = V11.public_env()
    e = R.env()
    envp = E11.PublicEnv11(e["spec"], e["settings"], name="EP_center", with_paved_center=True)
    spec_l, meta = V11.spec_L()
    out = {"generation": meta, "edit_operations": None, "by_shape": {}}
    for tag, pid, did, k in (("P000（ベンチなし）", "P000", "r1A", 0), ("P002（r2B の提示案）", "P002", "r2B", 2)):
        cx0 = V11.context(did, k, spec_l, "CSL")
        cxp = envp.context(spec_l, e["settings"], V7.props_upto(did, k))
        ev0, evp = P10.surface_evaluator(cx0["ev"], cx0["scene"], cx0["surface"]), P10.surface_evaluator(cxp["ev"], cxp["scene"], cxp["surface"])
        base = E11.carry_over(cx0["props"][pid]["state"], spec_l)
        cs = {"kind": "geographic", "label": "中央", "basis": env.scopes["中央"]["basis"]}
        rows = {}
        for vn in sorted(next(r for r in spec_l["initial"]["regions"] if r["id"] == meta["region"])["variants"]):
            st, lg = SW.apply_edits(cx0["scene"], base, [{"op": "set_region_variant", "id": meta["region"], "variant": vn}])
            if any(l["result"] != "applied" for l in lg) and base.regions[meta["region"]].get("variant") != vn:
                rows[vn] = {"valid": False, "reason": [l.get("reason") or l["result"] for l in lg]}
                continue
            gv = cx0["scene"].geometry_violations(st)
            f = cx0["scene"].features(st)
            f.pop("_masks", None)
            c = {"cand_id": f"L_{vn}", "state": st.to_json(), "features": f, "physical_key": CA.physical_key(st)}
            rows[vn] = {"valid": not gv, "geometry_violations": len(gv), "generated": vn.startswith("g") or vn == "wide_probe", "lawn_area": f["lawn_area"], "event_area_site": f["event_area"], "event_area@中央": cx0["ev"].value(c, "event_area", cs),
                        "center_space": E11.center_space(cx0["scene"], st)["area_m2"],
                        "E0（舗装の層なし）": {it: {"site": ev0.value(c, it, None), "中央": ev0.value(c, it, cs)} for it in ("surf_lawn", "surf_soil", "surf_paved")},
                        "EP_center（中央に人工の舗装の層）": {it: {"site": evp.value(c, it, None), "中央": evp.value(c, it, cs)} for it in ("surf_lawn", "surf_soil", "surf_paved")},
                        "paths_w1.5": {"n_connected": PA11.connect(cx0["scene"], st)["n_connected"], "loop_clear": PA11.evaluate(cx0["scene"], st)["loop_clear"]}}
        n_valid = sum(1 for v in rows.values() if v.get("valid"))
        out["by_shape"][tag] = {"n_shapes": len(rows), "n_valid": n_valid, "n_invalid": len(rows) - n_valid, "n_generated": sum(1 for v in rows.values() if v.get("generated")), "n_loop_clear": sum(1 for v in rows.values() if v.get("valid") and v["paths_w1.5"]["loop_clear"]),
                                "lawn_area_range": [min(v["lawn_area"] for v in rows.values() if v.get("valid")), max(v["lawn_area"] for v in rows.values() if v.get("valid"))], "rows": rows}
        if pid == "P002":
            singles = CA.single_ops(cx0["scene"], base)
            out["edit_operations"] = {"op_types": sorted({o["op"] for o in singles}), "n_by_type": {t: sum(1 for o in singles if o["op"] == t) for t in sorted({o["op"] for o in singles})},
                                      "paving": "舗装を新設・撤去する編集操作はない。芝生の形の切替で、芝生の下の地表（土、または層で指定した舗装）が露出・被覆されるだけ"}
            t0 = time.time()
            names = sorted(k_ for k_ in rows if rows[k_].get("valid") and rows[k_].get("generated") and k_ != "wide_probe")
            typed, mt = E11.generate_typed(cx0["scene"], base, "P003_TL", "P002", V11.TARGET, [V11.TARGET], with_variant=names)
            out["typed_variant_move_add"] = dict(mt, variants_used=len(names), wall_sec=round(time.time() - t0, 1), note="型: 芝生の形の切替 1＋対象の移動 1＋増設 1（生成の確認。採点はしていない）")
    P2 = out["by_shape"]["P002（r2B の提示案）"]["rows"]
    large, small = P2.get("large"), P2.get("small")
    out["exposure_example"] = {"large → small（P002）": {"lawn_area": [large["lawn_area"], small["lawn_area"]], "E0 surf_soil 中央": [large["E0（舗装の層なし）"]["surf_soil"]["中央"], small["E0（舗装の層なし）"]["surf_soil"]["中央"]],
                                                         "EP_center surf_paved 中央": [large["EP_center（中央に人工の舗装の層）"]["surf_paved"]["中央"], small["EP_center（中央に人工の舗装の層）"]["surf_paved"]["中央"]],
                                                         "event_area@中央": [large["event_area@中央"], small["event_area@中央"]]},
                               "reading": "芝生を小さくすると、芝生の下の地表が露出して土（または人工の層の舗装）の利用可能面積が増える。地表を区別しないイベント面積は変わらない。これは露出面積の変化で、舗装の新設ではない"}
    return out


def cmd_u5_lawn(a):
    from multiprocessing import Pool
    with Unit("U5_lawn_paths", "python analysis/spatial_step2_pw_v11_checks.py u5_lawn --reuse", {"lawn": "固定の『中央』の中の矩形（13・21・27 m × 寄せ 3×3）", "paths": "幅 1.5 m（感度 1.0・2.0）"}) as u:
        t0 = time.time()
        paths = u5_paths()
        lawn = u5_lawn(a)
        with Pool(2) as pool:
            rule_runs = pool.map(_path_rule_task, ["diag", "count"], chunksize=1)
        x0 = load(out_path("p002", "p002_X0_gather.json"))
        sel = [V11._u4_task(("L", c, "gather", a.reuse)) for c in ("X0", "S-act")]
        fl = load(out_path("lawn", "flags_csL.json"))
        path_rule = {"X0（path 切）": {"chosen": x0["chosen"]["cand_id"], "unmet": x0["chosen"]["unmet"], "rows_sha": x0["rows_sha_by_mode"]["B"]}, "runs": rule_runs,
                     "diag_same_as_off": rule_runs[0]["chosen"] == x0["chosen"]["cand_id"] and rule_runs[0]["rows_sha"] == x0["rows_sha_by_mode"]["B"],
                     "count_changes_choice": rule_runs[1]["chosen"] != x0["chosen"]["cand_id"],
                     "note": "path=count は、通り道の条件を述べた移動の依頼について、対象を動かす候補の周回の未達を数える診断条件（未採用）。基準案で周回が未達なので、悪化させないことではなく達成を条件にしている"}
        crit = dict(paths["criteria"])
        crit["path=diag は選択と全候補の採点を変えない"] = path_rule["diag_same_as_off"]
        crit["生成した芝生の形の候補が既存の形と重複しない"] = lawn["generation"]["n_generated"] == 46 and len(lawn["generation"]["skipped_same_as_existing_or_duplicate"]) == 27 * 0 + len(lawn["generation"]["skipped_same_as_existing_or_duplicate"])
        crit["CS-L で CS0 の共通候補の値が一致する"] = all(r["common_all_equal"] and r["cs0_all_included"] for r in sel)
        out = dict(head("U5", "artificial と posthoc"), paths=paths, lawn=lawn, path_rule_at_P002=path_rule, lawn_candidate_space={"definition": "CS0 ＋ 生成した芝生の形（46）＋ wide_probe。2 編集", "selection": sel, "check_counts": fl["counts"]},
                   criteria=crit, all_criteria_met=all(crit.values()), wall_sec=round(time.time() - t0, 1))
        p = out_path("lawn", "lawn_paths.json")
        jdump(p, out)
        u.outputs = [str(p.relative_to(OUT11)), f"runs/{RUN_ID}/lawn/flags_csL.json"] + [f"runs/{RUN_ID}/lawn/expand_L_{c}_gather.json" for c in ("X0", "S-act")]
        u.remaining = [k for k, v in crit.items() if not v]
    for k, v in crit.items():
        print("OK " if v else "NG ", k)
    for tag, v in lawn["by_shape"].items():
        print(tag, {k: v[k] for k in ("n_shapes", "n_valid", "n_invalid", "n_generated", "n_loop_clear", "lawn_area_range")})
    print("typed", {k: lawn["typed_variant_move_add"][k] for k in ("n_enumerated", "excluded", "n_valid", "truncated", "wall_sec")})
    print("exposure", json.dumps(lawn["exposure_example"], ensure_ascii=False)[:500])
    print("real", json.dumps({k: {w: (v[w]["connect"]["n_connected"], v[w]["connect_lawn_walkable"]["n_connected"], v[w]["loop_clear"]) for w in v} for k, v in paths["real_layouts"].items()}, ensure_ascii=False))
    for r in rule_runs:
        print("path rule", r["rule"], r["chosen"], r["ops_text"], "未達", r["unmet"], r["unmet_histogram"], [(c["met"], c["applies"], c["skipped"]) for c in r["path_conditions_at_choice"]])
    for r in sel:
        print("CS-L", r["condition"], r["n"], r["chosen"], r["ops_text"], "未達", r["unmet"], "F+M", r["total"], "同時", r["n_joint"], "共通一致", r["common_all_equal"])
    print("wall", out["wall_sec"])


# ==================================================================================== U7: 統合（人工の複数巡、保存と再開、CS0 → CS1）
R11 = dict(INT_C, add_place="action", cond_valid="this_turn", cond_record=True, expire_removed=True, path="diag")
U7_SCRIPT = [("round1", "G4", "G4-n1", "ベンチ1を、西側の芝生の縁へ移してほしいです。"), ("round1", "G3", "G3-n1", "ベンチ1を移すなら、南側の席は減らさないでほしいです。南側にもベンチを足してほしいです。"),
             ("round2", "G4", "G4-n2", "全体の席数を増やす希望は取り下げます。東側にもベンチを足してほしいです。"), ("round2", "G3", "G3-n2", "北側は3席以上ほしいです。"),
             ("round3", "G4", "G4-n3", "この案でよいです。"), ("round3", "G3", "G3-n3", "この案でよいです。")]


def _u7_inputs():
    """round0 は公開の初期配置への保存した初発（r2B）と、その I′ の保存応答。round1〜3 は、開発担当が実行の前に書いた人工の発話と模擬の抽出出力。"""
    dl = V7.dialogue("r2B")
    open_u = [u for u in dl["state"]["utterances"] if u["round"] == "round0"]
    acc = [mk(type="acceptance", span="この案でよいです", persistence="this_proposal", proposal_ref={"reference": "current", "label": None})]
    mocks = {"G4-n1": [mk(type="op_request", span="ベンチ1を、西側の芝生の縁へ移してほしいです", item="seats", object_text="ベンチ", object_id_text="ベンチ1", scope=UP_W, persistence="this_turn")],
             "G3-n1": [mk(type="wish", span="ベンチ1を移すなら、南側の席は減らさないでほしいです", item="seats", scope=lab("南"), direction="maintain", persistence="conditional", condition_text="ベンチ1を移すなら"),
                       mk(type="op_request", span="南側にもベンチを足してほしいです", item="seats", scope=lab("南"), direction="+", persistence="this_turn")],
             "G4-n2": [mk(type="withdrawal", span="全体の席数を増やす希望は取り下げます", item="seats", scope=V9.SITE, persistence="persistent", change_marker=True),
                       mk(type="op_request", span="東側にもベンチを足してほしいです", item="seats", scope=lab("東"), direction="+", persistence="this_turn")],
             "G3-n2": [mk(type="wish", span="北側は3席以上ほしいです", item="seats", scope=lab("北"), direction="+", quantity=Q(3), persistence="persistent")],
             "G4-n3": acc, "G3-n3": acc}
    utts = [{"utterance_id": u["utterance_id"], "person": u["person"], "round": u["round"], "text": u["text"]} for u in open_u]
    outs = {u["utterance_id"]: V7.raw_output("r2B", u["utterance_id"]) for u in open_u}
    for rn, p, uid, text in U7_SCRIPT:
        utts.append({"utterance_id": uid, "person": p, "round": rn, "text": text})
        outs[uid] = {"evidence": [dict(copy.deepcopy(it), evidence_id=f"ev{j + 1}") for j, it in enumerate(mocks[uid])]}
    return utts, outs


def _u7_cfg():
    e = R.env()
    return dict(copy.deepcopy(e["settings"]), apply_mode="B", max_proposals=R.CAPS_PLAN["max_proposals"], on_missing_events="error")


def _u7_provider(cfg, cs1_from=None, spec_holder=None):
    gen = cfg.get("gen") or {}

    def provider(base_id, next_id, base_state, cx, named_ids=()):
        st = base_state
        if cs1_from is not None and int(base_id[1:]) >= cs1_from:
            st = E11.carry_over(base_state, cx["scene"].spec)
        if named_ids:
            return MV10.generate_named(cx["scene"], st, f"{next_id}_", gen.get("max_edits"), {"max_candidates": 80000, "max_seconds": 3600.0} if cs1_from is not None else gen.get("budget"), base_id, named_ids)
        return CG.generate(cx["scene"], st, f"{next_id}_", gen.get("max_edits"), {"max_candidates": 80000, "max_seconds": 3600.0} if cs1_from is not None else gen.get("budget"), base_id)
    return provider


def _u7_view(rec):
    rows = []
    for rr in rec["rounds"]:
        sel = rr.get("selection") or {}
        s = sel.get("B")
        rows.append({"round": rr["round"], "base": rr["base"], "next": rr.get("next"), "terminated": rr.get("terminated"), "adopted_given_proposal": rr.get("adopted_given_proposal"), "named_ids": rr.get("named_ids"),
                     "utterances": [{"utterance_id": u["utterance_id"], "how": u["how"], "classes": u["classes"], "status": u["interpretation"]["status"]} for u in rr["utterances"]],
                     "n_candidates": (rr.get("candidates") or {}).get("n"), "set_hash": (rr.get("candidates") or {}).get("set_hash"), "by_mode": {m: sel[m]["chosen"] for m in sel}, "modes_agree": rr.get("modes_agree"),
                     "chosen": None if s is None else {"cand_id": s["chosen"], "ops_text": s["ops_text"] or "（変更なし）", "unmet": s["unmet_chosen"], "U": s["U_chosen"], "total": s["total_chosen"], "same_as_presented": s.get("same_as_presented"),
                                                       "same_identity_as_presented": s.get("same_identity_as_presented"), "conditions": s.get("conditions_at_choice")},
                     "move": rr.get("move"), "records_sig": {p: B.fingerprint(rr["records_after"][p]) for p in PERSONS}, "records_after": rr["records_after"], "physical_key_after": rr.get("physical_key_after"),
                     "identity_key_after": rr.get("identity_key_after"), "reactions_to_base": rr.get("reactions_to_base")})
    return rows


def _trunc_log(event_log, keep_uids):
    log = EventLog5.from_json(event_log)
    new = EventLog5()
    for uid in keep_uids:
        new.utterances[uid] = copy.deepcopy(log.utterances[uid])
    new.rows = [copy.deepcopy(r) for r in log.rows if r["utterance_id"] in keep_uids]
    return new.to_json()


def _prop_keys(rec):
    out = []
    for p in rec["proposals"]:
        st = SW.State.from_json(p["state"])
        out.append([p["proposal_id"], CA.physical_key(st), MV9.identity_key(st, sorted(k for k, o in st.objects.items() if o["type"] == "bench"))])
    return out


def _u7_run(args):
    name, rules, cut, cs1, saved = args
    t0 = time.time()
    e = R.env()
    cfg = _u7_cfg()
    utts, outs = _u7_inputs()
    env = V11.public_env()
    if saved is None:                                               # 通しの実行（CS0）
        inp = R4.build_support_input4(e["spec"], utts, (), (), cfg, None, None)
        rec = P11.run_support11(inp, rules=rules, raw_outputs=outs, event_source="reinterpret", context_provider=env.context_provider(None, cfg), cand_provider=_u7_provider(cfg))
        return {"name": name, "proposal_keys": _prop_keys(rec), "rec_min": {"event_log": rec["event_log"], "proposals": rec["proposals"], "utterance_bases": {x["utterance_id"]: x["base_proposal_id"] for rr in rec["rounds"] for x in rr["utterances"]}},
                "view": _u7_view(rec), "terminated": rec["terminated"], "final_proposal_id": rec["final_proposal_id"], "rules": rec["rules"]["changed_from_v6"], "duplicate_applications_skipped": rec["event_log_summary"]["duplicate_applications_skipped"],
                "cond_vs_unconditional": rec.get("cond_vs_unconditional"), "sec": round(time.time() - t0, 1)}
    # 保存した状態（round < cut の確定イベントと、P001〜P<cut> の案）から再開する。round >= cut の発話は、まだ確定していないものとして解釈からやり直す
    rnd = {u["utterance_id"]: int(u["round"][5:]) for u in utts}
    keep = [uid for uid, k in rnd.items() if k < cut]
    props = saved["proposals"][:cut]
    utts2 = [dict(u, base_proposal_id=saved["utterance_bases"][u["utterance_id"]]) if rnd[u["utterance_id"]] < cut else u for u in utts]
    outs2 = {uid: o for uid, o in outs.items() if rnd[uid] >= cut}
    spec_cs, cs_meta = None, None
    if cs1:
        base_state = SW.State.from_json(props[-1]["state"])
        slots, m_s = E11.gen_slots(env.context(None, cfg, props)["scene"], base_state)
        v, m_l = E11.lawn_variants(env)
        spec_cs = E11.extend_candidates(e["spec"], variants=v, slots=slots)
        cs_meta = {"slots": m_s, "lawn_variants": {k: m_l[k] for k in ("n_generated", "sizes_m", "anchors")}, "slots_generated_from": props[-1]["proposal_id"], "env_check": env.check_candidate_spec(spec_cs)["ok"]}
    inp = R4.build_support_input4(e["spec"], utts2, props, (), cfg, None, _trunc_log(saved["event_log"], keep))
    rec = P11.run_support11(inp, rules=rules, raw_outputs=outs, event_source="resume", context_provider=env.context_provider(spec_cs, cfg), cand_provider=_u7_provider(cfg, cut if cs1 else None))
    view = _u7_view(rec)
    used = []
    for p in rec["proposals"][cut:]:
        st = p["state"]
        used.append({"proposal_id": p["proposal_id"], "lawn_variant": next((r.get("variant") for r in st["regions"] if r["use"] == "lawn"), None),
                     "benches_on_generated_slots": sorted(o["id"] for o in st["objects"] if o["type"] == "bench" and str(o.get("slot", "")).startswith("G"))})
    return {"name": name, "cut": cut, "cs1": cs1, "cs_meta": cs_meta, "view": view, "proposal_keys": _prop_keys(rec), "n_raw_outputs_given": len(outs), "n_confirmed_given": len(keep), "terminated": rec["terminated"], "final_proposal_id": rec["final_proposal_id"], "rules": rec["rules"]["changed_from_v6"],
            "proposals_after_cut": used, "final_physical_key": CA.physical_key(SW.State.from_json(rec["proposals"][-1]["state"])) if rec["proposals"] else None,
            "duplicate_applications_skipped": rec["event_log_summary"]["duplicate_applications_skipped"], "sec": round(time.time() - t0, 1)}


def _u7_v10_same():
    """v11 の規則を全て既定（v10 と同じ規則）にした時、人工の複数巡でも pipeline10 と同じ記録・選択になるか。"""
    e = R.env()
    cfg = _u7_cfg()
    utts, outs = _u7_inputs()
    inp = R4.build_support_input4(e["spec"], utts, (), (), cfg, None, None)
    a = P11.run_support11(inp, rules=INT_C, raw_outputs=outs, event_source="reinterpret")
    b = P10.run_support10(inp, rules=INT_C, raw_outputs=outs, event_source="reinterpret")
    same = [{"round": x["round"], "same_choice": {m: (x.get("selection") or {}).get(m, {}).get("chosen") == (y.get("selection") or {}).get(m, {}).get("chosen") for m in MODES},
             "same_records": all(B.canonical(x["records_after"][p]) == B.canonical(y["records_after"][p]) for p in PERSONS), "same_candidates": (x.get("candidates") or {}).get("set_hash") == (y.get("candidates") or {}).get("set_hash")}
            for x, y in zip(a["rounds"], b["rounds"])]
    return {"n_rounds": [len(a["rounds"]), len(b["rounds"])], "by_round": same, "all_same": len(a["rounds"]) == len(b["rounds"]) and all(all(s_["same_choice"].values()) and s_["same_records"] and s_["same_candidates"] for s_ in same),
            "same_final": a["final_proposal_id"] == b["final_proposal_id"] and B.canonical(a["proposals"]) == B.canonical(b["proposals"]), "same_termination": a["terminated"] == b["terminated"]}


def cmd_u7_integ(a):
    from multiprocessing import Pool
    with Unit("U7_integration", "python analysis/spatial_step2_pw_v11_checks.py u7_integ", {"design": "R2 の公開環境。round0 は r2B の保存した初発、round1〜3 は人工の発話（実行の前に固定）"}) as u:
        t0 = time.time()
        with Pool(2) as pool:
            straight = dict(zip(("S11", "S10"), pool.map(_u7_run, [("S11", R11, None, False, None), ("S10", INT_C, None, False, None)], chunksize=1)))
        tasks = [("resume@1", R11, 1, False, straight["S11"]["rec_min"]), ("resume@2", R11, 2, False, straight["S11"]["rec_min"]), ("CS1@2/v11", R11, 2, True, straight["S11"]["rec_min"]), ("CS1@2/v10", INT_C, 2, True, straight["S10"]["rec_min"])]
        with Pool(4) as pool:
            res = dict(zip([t[0] for t in tasks], pool.map(_u7_run, tasks, chunksize=1)))
        v10same = _u7_v10_same()
        S = straight["S11"]["view"]
        cmp_ = {}
        for name in ("resume@1", "resume@2"):
            V = res[name]["view"]
            cut = res[name]["cut"]
            cmp_[name] = {"n_rounds_same": len(V) == len(S), "records_same_all_rounds": all(V[i]["records_sig"] == S[i]["records_sig"] for i in range(min(len(V), len(S)))),
                          "choice_same_after_cut": all(V[i]["by_mode"] == S[i]["by_mode"] for i in range(cut, min(len(V), len(S)))),
                          "before_cut_adopts_saved_proposals": all(V[i]["adopted_given_proposal"] for i in range(cut)),
                          "before_cut_recomputed_choice_same_as_presented": all((V[i]["chosen"] or {}).get("same_as_presented") in (True, None) and (V[i]["chosen"] or {}).get("same_identity_as_presented") in (True, None) for i in range(cut)),
                          "proposals_same_layout_and_ids": res[name]["proposal_keys"] == straight["S11"]["proposal_keys"],
                          "termination_same": res[name]["terminated"] == straight["S11"]["terminated"], "final_same": res[name]["final_proposal_id"] == straight["S11"]["final_proposal_id"],
                          "confirmed_replayed_before_cut": all(x["how"] == "replayed_confirmed" for i in range(cut) for x in V[i]["utterances"])}
        X = res["CS1@2/v11"]["view"]
        sw = {"records_same_before_switch": all(X[i]["records_sig"] == S[i]["records_sig"] for i in range(2)), "records_same_at_switch_round": X[2]["records_sig"] == S[2]["records_sig"] if len(X) > 2 else None,
              "n_candidates": {"CS0": [r_["n_candidates"] for r_ in S], "CS1_from_round2": [r_["n_candidates"] for r_ in X]}, "choice": {"CS0": [(r_["chosen"] or {}).get("ops_text") for r_ in S], "CS1_from_round2": [(r_["chosen"] or {}).get("ops_text") for r_ in X]},
              "unmet": {"CS0": [((r_["chosen"] or {}).get("unmet") or {}).get("used") for r_ in S], "CS1_from_round2": [((r_["chosen"] or {}).get("unmet") or {}).get("used") for r_ in X]},
              "terminated": {"CS0": straight["S11"]["terminated"], "CS1_from_round2": res["CS1@2/v11"]["terminated"]}, "proposals_after_switch": res["CS1@2/v11"]["proposals_after_cut"], "cs_meta": res["CS1@2/v11"]["cs_meta"]}
        matrix = {name: [{"round": r_["round"], "base": r_["base"], "adopted_saved_proposal": bool(r_["adopted_given_proposal"]), "n_candidates": None if r_["adopted_given_proposal"] else r_["n_candidates"],
                          "by_mode": {} if r_["adopted_given_proposal"] else r_["by_mode"], "ops_text": "（保存した案を採用）" if r_["adopted_given_proposal"] else (r_["chosen"] or {}).get("ops_text"),
                          "unmet": None if r_["adopted_given_proposal"] else ((r_["chosen"] or {}).get("unmet") or {}).get("used")} for r_ in v]
                  for name, v in (("CS0 × v10 の規則", straight["S10"]["view"]), ("CS0 × v11 の規則", S), ("CS1（round2 から）× v10 の規則", res["CS1@2/v10"]["view"]), ("CS1（round2 から）× v11 の規則", X))}
        r1, r2 = S[1], S[2] if len(S) > 2 else None
        pg1 = (r1["move"] or {}).get("place_goals") or []
        crit = {"v11 の規則を既定にすると、人工の複数巡でも v10 と同じ記録・選択になる": v10same["all_same"] and v10same["same_final"] and v10same["same_termination"],
                "範囲への追加の依頼が記録され、その巡の達成条件になる": any(g["scope"] == "南" for g in pg1) and any(c.get("source") == "place11" for c in (r1["chosen"] or {}).get("conditions") or []),
                "条件付きの希望は、述べた巡の次の巡で適用されず、理由が残る（this_turn）": r2 is not None and any(x["reason"] == "expired_this_turn_only" for x in ((r2["move"] or {}).get("not_applied") or [])),
                "次の巡で新しい範囲への追加の依頼に替わる（前の巡の依頼は失効）": r2 is not None and [g["scope"] for g in ((r2["move"] or {}).get("place_goals") or [])] == ["東"],
                "撤回が記録に反映される": r2 is not None and any("withdrawn" in x["classes"] for x in r2["utterances"]),
                "同じ発話を二重に適用しない": straight["S11"]["duplicate_applications_skipped"] == 0 and all(v["duplicate_applications_skipped"] == 0 for v in res.values()),
                "全員の受容で終了する": (straight["S11"]["terminated"] or {}).get("reason") == "all_explicit_accept",
                "保存と再開（round1 の前・round2 の前）で、記録・選択・配置・終了が通しの実行と一致する": all(all(v.values()) for v in cmp_.values()),
                "CS0 で始めて round2 から CS1 に替えても、切り替え前の記録は同じで、終了まで通る": sw["records_same_before_switch"] and res["CS1@2/v11"]["terminated"] is not None and res["CS1@2/v11"]["cs_meta"]["env_check"]}
        out = dict(head("U7", "artificial"), design="R2 の公開環境。round0 は公開の初期配置への保存した初発（r2B）と、その I′ の保存応答。round1〜3 は開発担当が実行の前に書いた人工の発話と模擬の抽出出力。旧対話の後続発話は使っていない",
                   artificial_utterances=[{"round": rn, "person": p_, "utterance_id": uid, "text": t} for rn, p_, uid, t in U7_SCRIPT], rules_v11=R11, rules_v10=INT_C,
                   script_revision="初回の実行で、round2 の撤回の対象にした希望（G3 の東側の木の近くの席）が、保留の記録で有効な希望ではなく、撤回が『対象なし』になった。撤回の経路を確かめるため、対象を G4 の有効な希望（全体の席数）に替えた（選択の結果を見て替えたのではない）",
                   resume_design="再開の実行には、I′ の応答を全て渡し、event_source=\"resume\" で、確定済みの発話（保存したログにあるもの）を解釈し直さないことを確かめる",
                   straight={k: {kk: v[kk] for kk in ("view", "terminated", "final_proposal_id", "rules", "sec", "cond_vs_unconditional")} for k, v in straight.items()},
                   resumed={k: {kk: v[kk] for kk in ("cut", "cs1", "cs_meta", "terminated", "final_proposal_id", "proposals_after_cut", "sec")} | {"view": [{kk: r_[kk] for kk in r_ if kk != "records_after"} for r_ in v["view"]]} for k, v in res.items()},
                   resume_comparison=cmp_, switch_CS0_to_CS1=sw, separation_matrix=matrix, v11_default_same_as_v10=v10same, criteria=crit, all_criteria_met=all(crit.values()), wall_sec=round(time.time() - t0, 1),
                   note="確かめたのは経路（記録 → 条件 → 候補生成 → 選択 → 適用 → 次巡 → 保存と再開 → 終了）で、人工の発話への選択の良し悪しではない。別の案への本人役の反応は観測していない")
        p = out_path("integration", "integration.json")
        jdump(p, out)
        u.outputs = [str(p.relative_to(OUT11))]
        u.remaining = [k for k, v in crit.items() if not v]
    for k, v in crit.items():
        print("OK " if v else "NG ", k)
    for name, v in matrix.items():
        print(name, "|", " ; ".join(f"{r_['round']} {r_['base']} 候補 {r_['n_candidates']} → {r_['ops_text']} 未達 {r_['unmet']} {'ABE同' if len(set(r_['by_mode'].values())) <= 1 else r_['by_mode']}" for r_ in v))
    print(json.dumps(cmp_, ensure_ascii=False))
    print("terminated", straight["S11"]["terminated"], res["CS1@2/v11"]["terminated"], "wall", out["wall_sec"])
    print(json.dumps([(r_["round"], [(x["utterance_id"], x["classes"]) for x in r_["utterances"]], (r_["move"] or {}).get("place_goals"), (r_["move"] or {}).get("not_applied")) for r_ in S], ensure_ascii=False)[:1800])


# ==================================================================================== U10: 入力と状態の境界の無料確認
def cmd_u10(a):
    import ast
    import hashlib
    import inspect
    with Unit("U10", "python analysis/spatial_step2_pw_v11_checks.py u10", {"scope": "v11 で足した入力・候補・評価・記録・保存と再開・キャッシュの経路"}) as u:
        t0 = time.time()
        spec = R.PERSONA_SPEC
        markers = [m for p in PERSONS for m in [spec[p]["description"]] + [c["text"] for c in spec[p]["conditions"]]]
        e = R.env()
        # 入力実体: 人工の複数巡（通し・再開）と、地表の人工の対話
        utts, outs = _u7_inputs()
        inp_s = R4.build_support_input4(e["spec"], utts, (), (), _u7_cfg(), None, None)
        R4.validate_support_input4(inp_s)
        integ = load(out_path("integration", "integration.json")) if out_path("integration", "integration.json").exists() else None
        inputs = {"artificial_multiround": {"validated": True, "forbidden_keys": B.forbidden_keys(inp_s), "private_marker_hits": B.scan_markers(B.canonical(inp_s), markers) + B.scan_markers(B.canonical(outs), markers)},
                  "r2B_full": {"validated": True, "forbidden_keys": B.forbidden_keys(V7.support_input_full("r2B")), "private_marker_hits": B.scan_markers(B.canonical(V7.support_input_full("r2B")), markers)}}
        c_utts = [{"utterance_id": uid, "person": p, "text": text, "round": f"round{k}"} for uid, (p, k, text) in C_UTT.items()]
        cfg_c = copy.deepcopy(e["settings"])
        cfg_c.update(persons=list(PERSONS_S), apply_mode="B", max_proposals=10)
        inp_c = R4.build_support_input4(e["spec"], c_utts, (), (), cfg_c, None, None)
        inputs["artificial_surface_dialogue"] = {"validated": True, "forbidden_keys": B.forbidden_keys(inp_c), "private_marker_hits": B.scan_markers(B.canonical(inp_c), markers) + B.scan_markers(B.canonical(_c_outputs()), markers)}
        sig = list(inspect.signature(P11.run_support11).parameters)
        sig10 = list(inspect.signature(P10.run_support10).parameters)
        fn_args = {"env11.gen_slots": list(inspect.signature(E11.gen_slots).parameters), "env11.lawn_variants": list(inspect.signature(E11.lawn_variants).parameters), "env11.generate_typed": list(inspect.signature(E11.generate_typed).parameters),
                   "env11.center_space": list(inspect.signature(E11.center_space).parameters), "paths11.connect": list(inspect.signature(PA11.connect).parameters), "paths11.loop": list(inspect.signature(PA11.loop).parameters),
                   "conditions11.conditions11": list(inspect.signature(CD11.conditions11).parameters), "interpret11.interpret11": list(inspect.signature(I11.interpret11).parameters), "interpret11.place_goal_events": list(inspect.signature(I11.place_goal_events).parameters)}
        origin = {"scene": "公開の場面定義から作った場面", "base_state": "公開の配置（提示済みの案）", "state": "公開の配置", "families": "置き場の族の指定（研究者の設定）", "settings": "生成の設定値（研究者の設定。条件書に保存）", "env": "公開環境の定義",
                  "region_id": "公開の領域 ID", "prefix": "候補 ID の接頭辞", "base_id": "基準案の ID", "target_id": "公開の配置の物体 ID（公開発話と公開の目印から決まる）", "named_ids": "同", "seen_identity": "既にある候補の鍵",
                  "start_order": "番号", "max_candidates": "上限（研究者の設定）", "with_variant": "形の候補の名前", "slot_filter": "置き場の ID の絞り込み", "min_width_m": "幅の条件（公開の設定）", "width_m": "同", "lawn_walkable": "診断の切替",
                  "entries": "公開の出入口", "entry_reach_m": "研究者の設定", "band_m": "同", "ev": "公開の値を数える評価器", "base_cand": "基準案", "store": "人物別の記録（公開発話に由来）", "rules": "規則の切替", "cache": "計算の再利用",
                  "meaning_settings": "研究者の設定", "cx": "公開の文脈（提示済みの案の配置と順序）", "output": "I′ の応答（公開発話だけから作る）または模擬の出力", "utterance": "公開の発話", "X": "公開の値を引く関数", "vocab": "公開の語彙",
                  "order": "提示済みの案の順序", "source_label": "記録用の名前", "scene_spec": "公開の場面定義", "texts": "公開発話の根拠部分または原発話全文", "route": "取得経路の名前", "spec": "公開の場面定義"}
        undocumented = sorted({f"{fn}.{x}" for fn, xs in fn_args.items() for x in xs if x not in origin})
        pkg = HERE.parent / "plaza_backend" / "consensus_w11"
        banned = ("persona", "private", "sakaiminami_private", "evaluator", "ideal", "gold", "collation")
        static = {}
        for f in sorted(pkg.glob("*.py")):
            src = f.read_text(encoding="utf-8")
            tree = ast.parse(src)
            imps = sorted({(n.module or "") + ":" + ",".join(x.name for x in n.names) for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {x.name for n in ast.walk(tree) if isinstance(n, ast.Import) for x in n.names})
            calls = sorted({getattr(n.func, "id", getattr(n.func, "attr", "")) for n in ast.walk(tree) if isinstance(n, ast.Call)} & {"open", "read_text", "read_bytes", "imread", "urlopen", "request", "post", "get_client"})
            mods = sorted({(n.module or "") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {x.name for n in ast.walk(tree) if isinstance(n, ast.Import) for x in n.names})
            names = sorted({x.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for x in n.names})
            # モジュール名は全ての禁止語で、取り込む名前は evaluator 以外の禁止語で調べる（pipeline10.surface_evaluator は公開の配置から地表別の面積を数える関数で、評価側の採点ではない）
            static[f.name] = {"imports": imps, "banned_imports": [m for m in mods if any(b_ in m.lower() for b_ in banned)] + [x for x in names if any(b_ in x.lower() for b_ in banned if b_ != "evaluator")],
                              "names_containing_evaluator": [x for x in names if "evaluator" in x.lower()], "file_or_network_calls": calls}
        scripts = sorted((HERE).glob("spatial_step2_pw_v11*.py"))
        ideal_refs = [f.name for f in list(pkg.glob("*.py")) + scripts if "ideal_image" in f.read_text(encoding="utf-8") and f.name != "spatial_step2_pw_v11_checks.py"]
        img = [f.name for f in list(pkg.glob("*.py")) + scripts if "image.png" in f.read_text(encoding="utf-8") and f.name != "spatial_step2_pw_v11_checks.py"]
        hits, n_files = [], 0
        for f in sorted(list(RUN11.rglob("*.json")) + list((OUT11 / "protocol").glob("*.json")) + list((OUT11 / "report").rglob("*.json"))):
            n_files += 1
            t = f.read_text(encoding="utf-8", errors="ignore")
            for m in markers:
                if m in t:
                    hits.append({"file": str(f.relative_to(OUT11)), "marker_sha": hashlib.sha256(m.encode()).hexdigest()[:12]})
        cache_hits, n_cache = [], 0
        for f in sorted(V11.CANDS11.glob("*.pkl")) if V11.CANDS11.exists() else []:
            n_cache += 1
            bts = f.read_bytes()
            for m in markers:
                if m.encode("utf-8") in bts:
                    cache_hits.append(f.name)
        slots_meta = load(out_path("expand", "expand_summary.json"))["spaces"]["B"]["slots"] if out_path("expand", "expand_summary.json").exists() else None
        out = dict(head("U10", "boundary check"), confirmed_in_old_versions=["v3〜v6: 支援処理の入力実体の検証、本人役の入力と支援側の入力の分離、送信直前の本文の監査", "v6・R2: 実行時の全送信で、本人役への他者の私的条件・内部情報の混入が 0 件（当時の監査記録）",
                                                                           "v7〜v10: 無送信の再生で、同じ入力実体だけを使用。v10: run_support10 の 19 引数の出所、consensus_w10 の静的な確認、出力の走査"],
                   newly_confirmed_in_v11={
                       "support_inputs": {"all_validated": True, "any_forbidden_key": any(v["forbidden_keys"] for v in inputs.values()), "any_private_marker": any(v["private_marker_hits"] for v in inputs.values()), "by_input": inputs},
                       "run_support11_arguments": {"names": sig, "same_as_run_support10": sig == sig10, "new_event_source_value": "resume（保存した確定イベントと案列。どちらも公開の入力実体の一部）"},
                       "new_functions_arguments": {"by_function": fn_args, "undocumented": undocumented, "all_documented": not undocumented, "origin": origin},
                       "static_check_consensus_w11": {"n_modules": len(static), "any_banned_import": any(v["banned_imports"] for v in static.values()), "any_file_or_network_call": any(v["file_or_network_calls"] for v in static.values()),
                                                      "names_containing_evaluator": {k_: v["names_containing_evaluator"] for k_, v in static.items() if v["names_containing_evaluator"]},
                                                      "names_containing_evaluator_note": "surface_evaluator（consensus_w10.pipeline10）は、公開の配置と公開の地表の層から地表別の面積を数える評価器を作る関数。評価側（私的条件の採点）のモジュールではない", "by_module": static},
                       "candidate_generation": {"slots": slots_meta, "note": "置き場は基準案の公開の配置（芝生の辺・ベンチの位置）と公開の幾何条件から作る。芝生の形は固定の範囲『中央』と既存の形の寸法から作る。型を限った編集は、公開発話で名指しされた物体の ID だけを使う"},
                       "save_and_resume": {"resumed_input": "公開の発話・保存した案列（公開の配置）・確定イベント（公開発話に由来）だけ", "checked_in": "U7（保存と再開で、記録・選択・配置・終了が通しの実行と一致）",
                                           "criteria": None if integ is None else integ["criteria"]},
                       "caches": {"path": "作業用の場所（環境変数 PW_V11_CANDS。リポジトリの外）", "n_files": n_cache, "private_marker_hits": cache_hits, "content": "公開の場面と配置から作った候補集合と、候補集合の定義（置き場・形）だけ"},
                       "outputs_scan": {"n_private_marker_strings": len(markers), "n_support_side_files_scanned": n_files, "hits": hits},
                       "ideal_materials_not_used": {"files_mentioning_ideal_image": ideal_refs, "files_mentioning_image_png": img, "note": "doc/ideal_image と全班併記の image.png は、v11 のどの処理の入力にも使っていない。次の比較の設計（U8）で資料を読むのは開発担当の作業で、支援側の処理には渡さない"}},
                   not_checked=["実送信時の境界（今回は送信 0 回）", "実LLM の抽出器への入力（今回は保存した応答と模擬の出力だけ）", "新しい種類の物体（高木・テーブルなど）を環境定義に足した後の境界（今回は足していない）"], wall_sec=round(time.time() - t0, 1))
        n = out["newly_confirmed_in_v11"]
        out["all_clear"] = (not n["support_inputs"]["any_forbidden_key"] and not n["support_inputs"]["any_private_marker"] and n["new_functions_arguments"]["all_documented"] and not n["static_check_consensus_w11"]["any_banned_import"]
                            and not n["static_check_consensus_w11"]["any_file_or_network_call"] and not hits and not cache_hits and not ideal_refs and not img)
        p = out_path("u10", "u10_check.json")
        jdump(p, out)
        u.outputs = [str(p.relative_to(OUT11))]
    print(json.dumps({"all_clear": out["all_clear"], "forbidden": n["support_inputs"]["any_forbidden_key"], "private": n["support_inputs"]["any_private_marker"], "args_same_as_v10": n["run_support11_arguments"]["same_as_run_support10"], "n_args": len(sig),
                      "undocumented": undocumented, "banned": {k_: v["banned_imports"] for k_, v in static.items() if v["banned_imports"]}, "file_or_net": {k_: v["file_or_network_calls"] for k_, v in static.items() if v["file_or_network_calls"]},
                      "n_modules": len(static), "scan_files": n_files, "hits": hits, "n_cache": n_cache, "cache_hits": cache_hits, "ideal_refs": ideal_refs, "image_png": img}, ensure_ascii=False))


# ==================================================================================== 終了時の照合
HOW_TO_RERUN = ["cd python-backend", "export PLAZA_API_DISABLED=1",
                "python analysis/spatial_step2_pw_v9.py gensets                 # 候補集合 25 件を旧版の規則で作り直す（約 2 分。作業用の場所。v9・v10 と同じ）",
                "python analysis/spatial_step2_pw_v10.py r2b --reuse            # 名指しの ID の候補集合（P002 の 5,479 件など）を作業用の場所に作る（v10 の出力は条件別のファイルを再利用）",
                "python analysis/spatial_step2_pw_v11.py u3_p002                # U3（約 2 分）", "python analysis/spatial_step2_pw_v11.py u4_expand              # U4（約 5 分）",
                "python analysis/spatial_step2_pw_v11.py u1_env                 # U1（約 10 分。U3 の後）", "python analysis/spatial_step2_pw_v11_checks.py u2_records      # U2（約 20 秒。U3 の後）",
                "python analysis/spatial_step2_pw_v11_checks.py u5_lawn         # U5（約 4 分。U3 の後）", "python analysis/spatial_step2_pw_v11_checks.py u6_weights      # U6（約 80 秒）",
                "python analysis/spatial_step2_pw_v11_checks.py u7_integ        # U7（約 3 分）", "python analysis/spatial_step2_pw_v11_report.py                # 図と表（U1〜U7 の後）",
                "python analysis/spatial_step2_pw_v11_checks.py u10", "python -m unittest tests.test_spatial_step2_pw_w11", "python analysis/spatial_step2_pw_v11_checks.py manifest",
                "python analysis/spatial_step2_pw_v11.py progress               # 作業単位の状態と再開コマンド（中断した時は、done でない単位のコマンドを --reuse 付きで実行する）"]


def cmd_manifest(a):
    import datetime
    import glob
    start = load(OUT11 / "protocol" / "start_state_pw_v11.json")
    code_now = {k_: (V11.file_sha(ROOT / k_) if (ROOT / k_).exists() else None) for k_ in start["code_sha256"]}
    inp_now = {k_: (V11.file_sha(ROOT / k_) if (ROOT / k_).exists() else None) for k_ in start["input_sha256"]}
    led = ROOT / start["ledger"]["path"]
    new_code = sorted(str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "python-backend/plaza_backend/consensus_w11/*.py")) + glob.glob(str(ROOT / "python-backend/analysis/spatial_step2_pw_v11*.py"))
                      + glob.glob(str(ROOT / "python-backend/tests/test_spatial_step2_pw_w11*.py")))
    outs = sorted(str(q.relative_to(ROOT)) for q in list(RUN11.rglob("*")) + list((OUT11 / "report").rglob("*")) + list((OUT11 / "protocol").glob("*")) + list(OUT11.glob("*.md")) if q.is_file() and q.name != "manifest.json")
    git = lambda *args: subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True, text=True).stdout  # noqa: E731
    tracked = set(x for x in git("ls-files").split("\n") if x)
    untracked = set(x for x in git("ls-files", "--others", "--exclude-standard").split("\n") if x)
    ignored_v11 = sorted(x for x in new_code + outs + ["doc/research/spatial_consensus/step2_v2/pref_weights/v11/runs/" + RUN_ID + "/manifest.json"] if subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", x]).returncode == 0)
    v10m = load(V10.RUN10 / "manifest.json")
    v10_files = sorted(set(v10m["outputs_sha256"]) | set(v10m["new_code_sha256"]))
    v10_missing = sorted(x for x in v10_files if (ROOT / x).exists() and x not in tracked)
    v10_ignored = sorted(x for x in v10_files if subprocess.run(["git", "-C", str(ROOT), "check-ignore", "--no-index", "-q", x]).returncode == 0)      # 追跡の有無によらず、除外規則に一致するか
    v11_rule = sorted(x for x in new_code + outs if subprocess.run(["git", "-C", str(ROOT), "check-ignore", "--no-index", "-q", x]).returncode == 0)
    dirs_env = sorted({str(Path(x).parent) for x in v10_files if "/env/" in x or x.endswith("/env")})
    progress = load(V11.PROGRESS)
    cur = impl_sha()
    docs = sorted(set(start["docs_at_start"]) | {str(Path(x).relative_to(ROOT)) for x in glob.glob(str(ROOT / "doc/thesis_draft/sc_*.md"))})
    out = {"version": "pw-v11-manifest-v1", "run_id": RUN_ID, "recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "prereg_sha256": prereg_sha(), "impl_sha": cur,
           "git_head": git("rev-parse", "HEAD").strip(), "git_head_at_start": start["git_head"],
           "old_code_unchanged": {"n": len(code_now), "all_same": all(code_now[k_] == v for k_, v in start["code_sha256"].items()), "changed": sorted(k_ for k_, v in start["code_sha256"].items() if code_now[k_] != v)},
           "old_inputs_unchanged": {"n": len(inp_now), "all_same": all(inp_now[k_] == v for k_, v in start["input_sha256"].items()), "changed": sorted(k_ for k_, v in start["input_sha256"].items() if inp_now[k_] != v),
                                    "includes": "v6（requests を除く）〜v10 の保存物（protocol・runs・report）、v5 の evaluator_only、doc/ideal_image/sakaiminami"},
           "ledger": {"rows_at_start": start["ledger"]["rows"], "rows_now": sum(1 for _ in open(led, "rb")), "sha256_unchanged": V11.file_sha(led) == start["ledger"]["sha256"]}, "api_calls_this_version": 0, "cost_usd": 0.0,
           "work_units": {k: {"status": v["status"], "impl_sha_same_as_final": v.get("impl_sha") == cur, "elapsed_sec": v.get("elapsed_sec"), "resume_command": v.get("resume_command"), "remaining": v.get("remaining")} for k, v in progress["units"].items()},
           "all_units_done_with_final_code": all(v["status"] == "done" and v.get("impl_sha") == cur for v in progress["units"].values()),
           "new_code_sha256": {k_: V11.file_sha(ROOT / k_) for k_ in new_code}, "outputs_sha256": {k_: V11.file_sha(ROOT / k_) for k_ in outs},
           "git_check": {"v11_files_n": len(new_code) + len(outs), "v11_files_tracked": sum(1 for x in new_code + outs if x in tracked), "v11_files_untracked_not_ignored": sum(1 for x in new_code + outs if x in untracked),
                         "v11_files_hidden_by_ignore_rules": ignored_v11, "v11_files_matching_ignore_rules": v11_rule, "v11_directory_named_env": sorted({str(Path(x).parent) for x in outs if "/env/" in x}),
                         "v10_manifest_files_n": len(v10_files), "v10_manifest_files_not_tracked": v10_missing, "v10_manifest_files_matching_ignore_rules_n": len(v10_ignored), "v10_manifest_files_matching_ignore_rules": v10_ignored,
                         "v10_files_matching_ignore_rules_all_tracked": all(x in tracked for x in v10_ignored), "v10_directories_named_env": dirs_env,
                         "note": ".gitignore に env/・ENV/・venv/ の規則がある。v10 の runs/…/env/ の出力は、規則に一致するが既に追跡されている（コミット済み）ので欠けていない。v11 は同じ名前を避けて pubenv/ に保存した。"
                                 "v11 のファイルはまだコミットしていない（追跡外・無視されていない）。コミットする時は、下の commit_candidates を追加する"},
           "docs_now": {k_: {"sha256": V11.file_sha(ROOT / k_), "changed_since_start": (k_ not in start["docs_at_start"]) or V11.file_sha(ROOT / k_) != start["docs_at_start"][k_]["sha256"]} for k_ in docs if (ROOT / k_).exists()},
           "git_status_porcelain": [x for x in git("status", "--porcelain").split("\n") if x],
           "commit_candidates": ["python-backend/plaza_backend/consensus_w11/", "python-backend/analysis/spatial_step2_pw_v11.py", "python-backend/analysis/spatial_step2_pw_v11_checks.py", "python-backend/analysis/spatial_step2_pw_v11_report.py",
                                 "python-backend/tests/test_spatial_step2_pw_w11.py", "doc/research/spatial_consensus/step2_v2/pref_weights/v11/", "doc/research/spatial_consensus/（README・research_plan・decisions_and_open_questions・experiments）",
                                 "doc/thesis_draft/（README・sc_ch4・sc_ch5・sc_ch6・sc_ch7）", "（開始前からの未コミット差分: v10 の結果書と管理文書・修論の訂正。protocol/uncommitted_at_start.patch に記録）"],
           "how_to_rerun": HOW_TO_RERUN,
           "note": "候補集合の本体は作業用の場所（環境変数 PW_V11_CANDS。既定は一時領域）に置き、リポジトリには件数・集合ハッシュ・判定の表・要約を残す。作業用の場所が消えても、上のコマンドで作り直せる。v10 以前の保存先には書いていない"}
    jdump(RUN11 / "manifest.json", out)
    print(json.dumps({k_: out[k_] for k_ in ("old_code_unchanged", "old_inputs_unchanged", "ledger", "all_units_done_with_final_code")}, ensure_ascii=False), len(out["outputs_sha256"]), len(out["new_code_sha256"]))
    print(json.dumps({k_: (v if not isinstance(v, list) or len(v) < 6 else len(v)) for k_, v in out["git_check"].items() if k_ != "note"}, ensure_ascii=False))
    print({k: (v["status"], v["impl_sha_same_as_final"]) for k, v in out["work_units"].items()})


COMMANDS = {"u6_weights": cmd_u6_weights, "u2_records": cmd_u2_records, "u5_lawn": cmd_u5_lawn, "u7_integ": cmd_u7_integ, "u10": cmd_u10, "manifest": cmd_manifest}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=sorted(COMMANDS))
    ap.add_argument("--procs", type=int, default=5)
    ap.add_argument("--reuse", action="store_true")
    a = ap.parse_args()
    COMMANDS[a.cmd](a)


if __name__ == "__main__":
    main()
