"""保証付き介入の診断（訂正版）。版: nextver-guarantee-v2（2026-12-04、無料・API なし）

nextver-inventory-v1 の「保証付き介入 0/94」は、① の絶対的な受容保証だけを数えたもので、そのまま残す（遡及変更しない）。
ここでは次の 2 つを別の診断として数える（同じものとして扱わない。0/94 へ数値を合わせない）。

① 絶対的な受容保証: すべての整合区間 [L, U] で区間内になる候補が存在するか。
② A に対する相対的な改善: 保存された実際の A の選択 x について、すべての整合区間で距離損失が x 以下（非悪化）で、
   少なくとも 1 つの整合区間で x より小さい（改善）候補 y が存在するか。
   例: 「4m は遠すぎる」だけ、A は 5m、別候補 3.5m → 3.5m は全区間で受容が保証されないが（L が 3.5 を超えうる）、
   U < 4 なので 5m の損失（5 − U）を超えない。L+U < 8.5 も常に成り立つ。よって A に対して非悪化・一部で改善。

定義（固定）
- 証拠: 選択の直前の状態（b-state-v1）の estimated_boundaries.sources（v1.1 の層の選び方 S で今回に適用された評価と受容の言明）。
  希望帯は区間推定に入れない設定なので使わない。
- 整合区間: 0 <= L <= U <= D（D = 30m、述べられた距離の値域）。acceptable a: L <= a <= U。too_close c: c < L。too_far f: U < f。
  L・U の範囲は端の開閉を区別して扱う（too_close・too_far は開いた端、acceptable・値域は閉じた端）。
- 損失: 区間外距離 loss(z; L, U) = max(L − z, 0, z − U)（独立予備評価・系列診断の violation_m と同じ）。
- 判定は解析的（区間の端と一次式の上限・下限）で行い、格子の列挙は使わない（連続領域全体での判定）。
- 数値精度: 候補・A の選択の距離は記録の 2 桁（候補の記述と同じ値を両方に使う）。証拠の距離は、状態の記述（estimated_boundaries.sources）の
  2 桁を使う（v1.1 の証拠台帳の保存は 4 桁で、状態に出す時に 2 桁へ丸めている）。
  判定に使う比較のどれかで差が 0.005m 以内（受容点と同じ位置の候補など）なら「精度で判定不能」として別に数える。
- 実際の A の選択との対応が取れない記録（A のセルが無い・失敗）は欠測として別掲し、B の選択で代用しない。
"""
import argparse
import json
from collections import Counter
from pathlib import Path

VERSION = "nextver-guarantee-v2"
D = 30.0
EPS = 0.005


class Iv:
    """区間（端の開閉つき）。空なら empty=True。"""

    def __init__(self, lo, lo_c, hi, hi_c):
        self.lo, self.lo_c, self.hi, self.hi_c = lo, lo_c, hi, hi_c

    @property
    def empty(self):
        return self.lo > self.hi or (self.lo == self.hi and not (self.lo_c and self.hi_c))

    def cut(self, lo=None, lo_c=True, hi=None, hi_c=True):
        a, ac, b, bc = self.lo, self.lo_c, self.hi, self.hi_c
        if lo is not None and (lo > a or (lo == a and not lo_c)):
            a, ac = lo, lo_c
        if hi is not None and (hi < b or (hi == b and not hi_c)):
            b, bc = hi, hi_c
        return Iv(a, ac, b, bc)


def ranges(sources):
    acc = [s["distance_m"] for s in sources if s["evaluation"] == "acceptable"]
    tc = [s["distance_m"] for s in sources if s["evaluation"] == "too_close"]
    tf = [s["distance_m"] for s in sources if s["evaluation"] == "too_far"]
    IL = Iv(max(tc), False, min(acc), True) if (tc and acc) else Iv(max(tc), False, D, True) if tc else Iv(0.0, True, min(acc), True) if acc else Iv(0.0, True, D, True)
    IU = Iv(max(acc), True, min(tf), False) if (acc and tf) else Iv(max(acc), True, D, True) if acc else Iv(0.0, True, min(tf), False) if tf else Iv(0.0, True, D, True)
    return IL, IU, acc


def exists_le(A, B):
    """L ∈ A、U ∈ B、L <= U を満たす組があるか。"""
    if A.empty or B.empty:
        return False
    return A.lo < B.hi or (A.lo == B.hi and A.lo_c and B.hi_c)


def consistent(IL, IU):
    return exists_le(IL, IU)


def absolute_guarantee(sources):
    IL, IU, acc = ranges(sources)
    if not consistent(IL, IU):
        return None, "inconsistent"
    if not acc:
        return None, "no_acceptable_evidence"
    return (min(acc), max(acc)), "ok"


def _sup_sum(Lr, Ur):
    """{L ∈ Lr, U ∈ Ur, L <= U} での L+U の上限（存在しなければ None）。"""
    if not exists_le(Lr, Ur):
        return None
    return Ur.hi + min(Lr.hi, Ur.hi)


def _inf_sum(Lr, Ur):
    if not exists_le(Lr, Ur):
        return None
    return Lr.lo + max(Lr.lo, Ur.lo)


def relative_improvement_below(IL, IU, x, y):
    """y < x の時: 全整合区間で loss(y) <= loss(x)、かつ一部で loss(y) < loss(x) か。戻り値 (非悪化, 改善あり)。"""
    # 悪化の組: (i) U >= x かつ L > y、(ii) U < x かつ L > y かつ L+U > x+y
    bad_i = exists_le(IL.cut(lo=y, lo_c=False), IU.cut(lo=x, lo_c=True))
    s = _sup_sum(IL.cut(lo=y, lo_c=False), IU.cut(hi=x, hi_c=False))
    bad_ii = s is not None and s > x + y
    nonworse = not (bad_i or bad_ii)
    # 改善の組: U < x かつ（L <= y または L+U < x+y）
    t1 = exists_le(IL.cut(hi=y, hi_c=True), IU.cut(hi=x, hi_c=False))
    inf2 = _inf_sum(IL, IU.cut(hi=x, hi_c=False))
    t2 = inf2 is not None and inf2 < x + y
    return nonworse, (t1 or t2)


def mirror(IL, IU):
    """距離の向きを反転した区間（z → −z、[L, U] → [−U, −L]）。"""
    return Iv(-IU.hi, IU.hi_c, -IU.lo, IU.lo_c), Iv(-IL.hi, IL.hi_c, -IL.lo, IL.lo_c)


def relative_improvement(sources, x, y):
    IL, IU, _ = ranges(sources)
    if not consistent(IL, IU):
        return None
    if abs(x - y) < 1e-12:
        return (True, False)
    if y < x:
        return relative_improvement_below(IL, IU, x, y)
    ML, MU = mirror(IL, IU)
    return relative_improvement_below(ML, MU, -x, -y)


def near_boundary(sources, vals):
    pts = [s["distance_m"] for s in sources]
    return any(abs(v - p) <= EPS for v in vals for p in pts)


def diagnose(opps, selections, a_cond="llm_A_history", label=""):
    sel = {}
    for r in selections:
        sel[(r["opp_id"], r["condition"], r["repeat"])] = r
    rows = []
    for o in opps:
        if not o.get("reached"):
            continue
        sn = o["snapshot"]
        srcs = (sn["state"].get("estimated_boundaries") or {}).get("sources") or []
        tid = sn["common"]["current_request"]["structured"]["target_ids"][0]
        xs = [(c["candidate_id"], c["targets"][tid]["distance_to_reference_tree_m"]) for c in sn["common"]["candidates"]]
        gs, why = absolute_guarantee(srcs)
        abs_c = [cid for cid, d in xs if gs and d is not None and gs[0] <= d <= gs[1]]
        abs_amb = [cid for cid in abs_c if any(abs(d - b) <= EPS for c2, d in xs if c2 == cid for b in gs)]
        for r in range(2):
            a = sel.get((o["opp_id"], a_cond, r))
            row = {"opp_id": o["opp_id"], "repeat": r, "applied_sources": len(srcs),
                   "applied_evaluations": dict(Counter(s["evaluation"] for s in srcs)),
                   "absolute_guarantee_set": gs, "absolute_why": why, "absolute_candidates": abs_c,
                   "absolute_candidates_precision_ambiguous": abs_amb}
            if not a or a.get("status") != "ok":
                row.update(A="missing")
                rows.append(row)
                continue
            x = a["distance_m"]
            imp = []
            amb = False
            for cid, d in xs:
                if d is None or cid == a["candidate_id"]:
                    continue
                res = relative_improvement(srcs, x, d)
                if res and res[0] and res[1]:
                    imp.append((cid, d))
                    amb = amb or near_boundary(srcs, [x, d])
            row.update(A_candidate=a["candidate_id"], A_distance=x, A_success=a.get("success"),
                       relative_improving_candidates=imp[:8], relative_improving_n=len(imp), precision_ambiguous=amb)
            rows.append(row)
    have = [r for r in rows if r.get("A") != "missing"]
    out = {"version": VERSION, "label": label, "definition": __doc__,
           "A_selections_planned": len(rows), "A_selections_missing": len(rows) - len(have),
           "absolute_guarantee_selections": sum(1 for r in have if r["absolute_candidates"]),
           "absolute_guarantee_opportunities": len({r["opp_id"] for r in rows if r["absolute_candidates"]}),
           "absolute_guarantee_selections_all_precision_ambiguous": sum(1 for r in have if r["absolute_candidates"]
                                                                       and set(r["absolute_candidates"]) == set(r["absolute_candidates_precision_ambiguous"])),
           "absolute_guarantee_A_chose_guaranteed": sum(1 for r in have if r.get("A_candidate") in r["absolute_candidates"]),
           "relative_improvement_selections": sum(1 for r in have if r["relative_improving_n"]),
           "relative_improvement_precision_ambiguous": sum(1 for r in have if r["relative_improving_n"] and r["precision_ambiguous"]),
           "relative_improvement_when_A_failed": sum(1 for r in have if r["relative_improving_n"] and r.get("A_success") == 0),
           "relative_improvement_when_A_succeeded": sum(1 for r in have if r["relative_improving_n"] and r.get("A_success") == 1),
           "selections_with_any_applied_source": sum(1 for r in have if r["applied_sources"]),
           "note": "A_success（真の区間による採点）は判定には使わず、参考として併記するだけ", "rows": rows}
    return out


def _jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def main(argv=None):
    nv = Path(__file__).resolve().parents[2] / "doc" / "research" / "nextver_v15"
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(nv / "seqdiag_v2" / "common" / "guarantee_v2.json"))
    a = ap.parse_args(argv)
    res = {"prelim": diagnose(_jsonl(nv / "nv15-prelim-hist-1" / "opportunities.jsonl"), _jsonl(nv / "nv15-prelim-ab-1" / "selections.jsonl"),
                              label="独立予備評価（到達 47 機会 × A の 2 回）"),
           "seqdiag_v1": diagnose(_jsonl(nv / "seqdiag_v1" / "nv15-seqdiag-hist-1" / "opportunities.jsonl"),
                                  _jsonl(nv / "seqdiag_v1" / "nv15-seqdiag-sel-1" / "selections.jsonl"), label="系列診断 v1（11 機会 × A の 2 回）")}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk not in ("rows", "definition")} for k, v in res.items()}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
