"""十分性・操作目標・未確定範囲・同点を同じ経路で扱う採点（pw-select-hold-tie-v1、開発版）。

  s_{p,k,j}(x) = clip((f_{k,j}(x) − lo_k)/(hi_k − lo_k), 0, 1)        f_{k,j}: 項目 k を範囲 j で数えた値。lo・hi は固定の尺度（候補集合で変えない）
  十分性（suff-cap-v1, γ=0）: (p,k,j) に基準量 b があれば s' = s(min(f, b))。基準未満は従来どおり減点、超える分の追加利益だけ 0。重みは変えない
  s_{p,k}(x)   = mean_j s_{p,k,j}(x)（評価できる内訳だけ。parent-mean-v1）。未確定の内訳は平均に入れない。
                 hold_keep_mass の対照では、評価できる内訳がない項目は全候補で 0（重みは残す）
  U_p(x)       = Σ_k w_{p,k} s_{p,k}(x)
  F = mean_p(1 − U_p) + smoothmax_{τ=0.05}(1 − U_p)，M = 1e-4 × 編集数（compromise-v1 と同じ。人物の重みは等しい）
  操作目標（今回だけ。全方式で共通）: 向き（+・−・維持）／目標水準（復元: 基準の値まで戻す）／数量（追加 n・合計 n・範囲ごとに n）。
      使えない操作目標（範囲が未確定・追加か合計か不明）は数えず、記録する。十分性と操作目標は同じ採点で同時に扱う（どちらかで分岐しない）。
  選択の鍵（従来）: (幾何違反あり, 操作目標の未達数, round(F+M, 9), 編集数, 候補の順)
  選択の鍵（開発規則 tie-public-change-v1）: (幾何違反あり, 操作目標の未達数, round(F+M, 9), 編集数,
      変更した物体数, 移動距離の合計, 領域の面積変化, 配置の正準ハッシュ)   … 候補の並び順に依存しない。公開情報だけで決まる
      理由: 推定効用が同じなら、既存配置をより保つ案を先にする。それでも同じなら配置のハッシュ（恣意的だが順序に依存しない）で決め、同点の案を明示する
"""
from ..consensus_w import select as SL
from ..consensus_w2 import select2 as S2
from ..consensus_w2.geo import point_in_scope
from . import SELECT3_VERSION

SETTINGS = dict(SL.SETTINGS, version=SELECT3_VERSION, parent_rule="parent-mean-v1", suff_rule="suff-cap-v1", suff_gamma=0.0,
                tie_rule="tie-public-change-v1", tie_rule_legacy="candidate_order")


class Evaluator3(S2.Evaluator2):
    """v2 の範囲つき評価値に、台数（bench_count）の範囲つきの数え方を足す。尺度 norm は呼び出し側が固定して渡す。"""

    def value(self, cand, item, scope=None):
        if item == "bench_count":
            if scope is None or scope.get("kind") in (None, "site"):
                return cand["features"]["bench_count"]
            if scope.get("kind") != "geographic" or self.rv.scopes[scope["label"]].get("unresolved"):
                return None
            st, _ = self.rv.checks(cand)
            sc = self.rv.scopes[scope["label"]]
            return sum(1 for o in st.objects.values() if o["type"] == "bench" and point_in_scope(sc, o["x"], o["z"], self.scene.W, self.scene.H) is True)
        return super().value(cand, item, scope)


def goal_status(ev, g, cand, base, eps):
    """操作目標1件の達成判定。戻り値に met が無ければ数えない（記録だけ）。"""
    t = g["target"]
    it, sc = t["item"], t.get("scope")
    rec = {"ev_id": g.get("ev_id"), "person": g.get("person"), "item": it, "scope": (sc or {}).get("label") or (sc or {}).get("region_ids"),
           "goal_type": g.get("goal_type", "direction"), "direction": g.get("direction")}
    if not g.get("usable", True):
        return dict(rec, skipped=g.get("needs_clarification") or "unusable (scope unresolved, direction unknown, or reference missing)")
    gt = g.get("goal_type", "direction")
    if gt == "quantity":
        q = g["quantity"]
        n = q["value"]
        if q["mode"] == "per_scope_each":
            parts = {}
            for lab, k in q["per_scope"].items():
                s2 = {"kind": "geographic", "label": lab}
                vc, vb = ev.value(cand, it, s2), ev.value(base, it, s2)
                if vc is None:
                    return dict(rec, skipped=f"scope {lab} unresolved")
                parts[lab] = {"value": vc, "base_value": vb, "met": vc - vb >= k - eps}
            return dict(rec, mode=q["mode"], parts=parts, met=all(p["met"] for p in parts.values()))
        vc, vb = ev.value(cand, it, sc), ev.value(base, it, sc)
        if vc is None:
            return dict(rec, skipped="scope unresolved")
        if q["mode"] == "delta":
            met = vc - vb >= n - eps
        elif q["mode"] == "total":
            met = (abs(vc - n) <= eps) if q["unit"] == "台" else (vc >= n - eps)
        else:
            return dict(rec, skipped=f"quantity mode {q['mode']} not evaluable")
        return dict(rec, mode=q["mode"], quantity=n, unit=q["unit"], value=vc, base_value=vb, met=met)
    vc, vb = ev.value(cand, it, sc), ev.value(base, it, sc)
    if vc is None or vb is None:
        return dict(rec, skipped="scope unresolved")
    if gt == "restore":
        tv = g["target_value"]
        met = (vc >= tv - eps) if tv >= vb else (vc <= tv + eps)
        return dict(rec, target_value=tv, value=vc, base_value=vb, met=met)
    d = g.get("direction", "+")
    met = (vc > vb + eps) if d == "+" else (vc < vb - eps) if d == "-" else (vc >= vb - eps)
    return dict(rec, value=vc, base_value=vb, met=met)


def score3(ev, cands, pms, op_goals=None, base=None, settings=None, gamma=0.0):
    st = dict(SETTINGS, **(settings or {}))
    agg = st["aggregation"]
    persons = sorted(p for p, m in pms.items() if m["weights"])
    rows = []
    for c in cands:
        per = {}
        for p in persons:
            m = pms[p]
            s_parent, detail = {}, {}
            for k, w in m["weights"].items():
                subs = (m.get("subs") or {}).get(k)
                if subs is None:
                    if k in (m.get("zero_items") or []):
                        s_parent[k] = 0.0
                        detail[k] = [{"scope_key": "held", "value": None, "s": 0.0, "held_keep_mass": True}]
                        continue
                    subs = [{"scope": None, "scope_key": "site", "wish_id": None}]
                vals = []
                for sb in subs:
                    v = ev.value(c, k, sb["scope"])
                    rec = {"wish_id": sb.get("wish_id"), "scope_key": sb["scope_key"], "value": v}
                    if v is None:
                        rec["unevaluable"] = "scope_unresolved"
                        detail.setdefault(k, []).append(rec)
                        continue
                    b = (m.get("suff") or {}).get((k, sb["scope_key"]))
                    if b is not None:
                        lo_part = ev.s_of(min(v, b), k)
                        s = lo_part + gamma * (ev.s_of(v, k) - lo_part)
                        rec["suff_base"] = b
                    else:
                        s = ev.s_of(v, k)
                    rec["s"] = round(s, 6)
                    vals.append(s)
                    detail.setdefault(k, []).append(rec)
                if not vals:
                    if m.get("policy", "site_fallback") == "site_fallback":      # v2 の挙動（比較用）。記録つき
                        v = ev.value(c, k, None)
                        s = ev.s_of(v, k)
                        vals = [s]
                        detail.setdefault(k, []).append({"scope_key": "site", "value": v, "s": round(s, 6), "site_fallback": True})
                    else:
                        vals = [0.0]
                        detail.setdefault(k, []).append({"scope_key": "held", "value": None, "s": 0.0, "held": True})
                s_parent[k] = sum(vals) / len(vals)
            U = sum(m["weights"][k] * s_parent[k] for k in s_parent)
            per[p] = {"s": {k: round(v, 6) for k, v in s_parent.items()}, "w": {k: round(v, 6) for k, v in m["weights"].items()},
                      "detail": detail, "U": round(U, 9), "D": round(1.0 - U, 9)}
        Ds = [per[p]["D"] for p in persons]
        F = (agg["mean_weight"] * (sum(Ds) / len(Ds)) + agg["max_weight"] * SL.smoothmax(Ds, agg["softmax_tau"])) if Ds else 0.0
        M = st["lambda_edit"] * c["n_edits"]
        og = [goal_status(ev, g, c, base, st["op_goal_eps"]) for g in (op_goals or [])]
        counted = [g for g in og if "met" in g]
        ch = c.get("change") or {}
        rows.append({"cand_id": c["cand_id"], "order": c["order"], "n_edits": c["n_edits"], "per_person": per, "F": round(F, 9), "M": round(M, 9),
                     "total": round(F + M, st["tie_round"]), "op_goals": og, "op_unmet": sum(1 for g in counted if not g["met"]),
                     "geom": len(c["features"].get("geometry_violations") or []),
                     "tie_key": (ch.get("objects_changed", c["n_edits"]), ch.get("move_distance_m", 0.0), ch.get("region_area_change_m2", 0.0),
                                 c.get("physical_key") or c["cand_id"])})
    if not rows:
        return {"rows": [], "chosen": None, "chosen_legacy": None, "ties": [], "by_id": {}, "rank": {}, "persons": persons, "failure": "no_candidates"}
    head = lambda r: (r["geom"] > 0, r["op_unmet"], r["total"])  # noqa: E731
    legacy = sorted(rows, key=lambda r: head(r) + (r["n_edits"], r["order"]))
    ruled = sorted(rows, key=lambda r: head(r) + (r["n_edits"],) + r["tie_key"])
    use = ruled if st.get("tie_rule") == "tie-public-change-v1" else legacy
    for i, r in enumerate(use):
        r["rank"] = i + 1
    b = use[0]
    ties = [r["cand_id"] for r in use if head(r) == head(b)]
    return {"rows": use, "chosen": b["cand_id"], "chosen_legacy": legacy[0]["cand_id"], "chosen_tie_rule": ruled[0]["cand_id"], "ties": ties,
            "n_ties": len(ties), "tie_rule_changed_choice": legacy[0]["cand_id"] != ruled[0]["cand_id"],
            "by_id": {r["cand_id"]: r for r in use}, "rank": {r["cand_id"]: r["rank"] for r in use}, "persons": persons,
            "settings": {k: v for k, v in st.items()}}


def brief(r):
    return {"rank": r["rank"], "cand_id": r["cand_id"], "geom": r["geom"], "op_unmet": r["op_unmet"], "total": r["total"], "F": r["F"], "M": r["M"],
            "n_edits": r["n_edits"], "U": {p: v["U"] for p, v in r["per_person"].items()}}


def decided_by(res):
    rows = res["rows"]
    if not rows:
        return None
    b = rows[0]
    nxt = next((r for r in rows[1:] if r["cand_id"] not in res["ties"]), None)
    if nxt is None:
        return "全候補が同点（同点規則で決定）"
    if b["geom"] != nxt["geom"]:
        return "幾何違反の有無"
    if b["op_unmet"] != nxt["op_unmet"]:
        return f"操作目標の未達数（{b['op_unmet']} 対 次点 {nxt['op_unmet']}）"
    return f"F+M（{b['total']} 対 次点 {nxt['total']}）" + (f"、同点 {len(res['ties'])} 件は同点規則" if len(res["ties"]) > 1 else "")
