"""pw-dev-v22【2】の事後の補足（PH22-1）: B の未改善で、本人の効用が選ばれた案より下がらない改善候補が、なぜ選ばれなかったか。研究 API を使わない。

V22-6 の段の判定は、最上位の改善候補だけを見ている。本人の他の項目を下げない改善候補が別にある場合に、人物間の集約・未達数・編集数の罰のどれで順位が下がったかを、同じ採点表から数える。V22-6 の判定・件数は変えない。
使い方（V22-6 の後）: PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v22_supp.py
"""
import json
import lzma
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
import spatial_step2_pw_v22 as M  # noqa: E402

TMPT = M.TMP / "trace"
PERSONS = ("X", "Y")


def split_case(r):
    tab = json.load(lzma.open(TMPT / r["run"] / "tables" / f"{r['attempt']}.json.xz", "rt", encoding="utf-8"))
    rows, ch, i = tab["rows"], tab["chosen"], PERSONS.index(r["person"])
    k = tab["items"][r["person"]].index(r["focus"]["item"])
    rc, j = rows[ch], 1 - i
    imp = [c for c in rows if rows[c][0] == 0 and rows[c][7 + i][k] > rc[7 + i][k] + 1e-9]
    own_ok = [c for c in imp if rows[c][5 + i] >= rc[5 + i] - 1e-12]
    why = {"unmet_more": 0, "total_worse_other_person_lower": 0, "total_worse_other_person_not_lower": 0, "total_same_or_better": 0}  # 総合値は小さいほど良い（選ばれた案が最小）
    for c in own_ok:
        q = rows[c]
        if q[1] > rc[1]:
            why["unmet_more"] += 1
        elif q[2] > rc[2] + 1e-12:
            why["total_worse_other_person_lower" if q[5 + j] < rc[5 + j] - 1e-12 else "total_worse_other_person_not_lower"] += 1
        else:
            why["total_same_or_better"] += 1
    best = min(own_ok, key=lambda c: rows[c][4]) if own_ok else None
    f = lambda q: {"rank": q[4], "unmet": q[1], "total": round(q[2], 6), "n_edits": q[3], "U_own": round(q[5 + i], 6), "U_other": round(q[5 + j], 6)}  # noqa: E731
    return {"run": r["run"], "attempt": r["attempt"], "person": r["person"], "item": r["focus"]["item"], "v6_stage": r["stage"]["stage"], "v6_n_improving_rows": r["stage"]["n_improving_rows"], "n_improving_rows": len(imp),
            "n_own_utility_not_lower": len(own_ok), "why_not_chosen": why, "chosen": f(rc), "best_with_own_utility_not_lower": f(rows[best]) if best else None}


def main():
    t = json.loads((M.RUN22 / "v6/v6_trace.json").read_text(encoding="utf-8"))
    rs = [split_case(r) for r in t["person_time"] if r["method"] == "B" and (r.get("stage") or {}).get("n_improving_rows")]
    out = {"run_id": M.RUN_ID, "kind": "posthoc_stage_supplement", "posthoc_id": "PH22-1", "api_calls": 0, "source": "v6/v6_trace.json と、V22-6 の一時領域の採点表（方式 B）", "note": "V22-6 の判定は変えない。結果を見た後の補足で、しきい値・式・設定の変更には使っていない", "cases": rs,
           "checks": {"改善候補の件数が V22-6 と同じ": all(r["n_improving_rows"] == r["v6_n_improving_rows"] for r in rs), "選ばれた案より総合値が良い候補がない（向きの確認）": all(r["why_not_chosen"]["total_same_or_better"] == 0 for r in rs)}, "correction": "最初の保存（v6_stage_supplement.json）は総合値の向き（小さいほど良い）を逆に読み、分類の名前が誤っていた。件数の内訳を正しい向きで数え直した"}
    print(M.save_result("v6/v6_stage_supplement.json", out))
    print(json.dumps(rs, ensure_ascii=False, indent=0)[:5000], out["checks"])
    print(M.posthoc_add({"id": "PH22-1", "unit": "V22-6_trace", "kind": "supplement", "why": "V22-6 の段の判定は最上位の改善候補だけを見る。本人の他の項目を下げない改善候補が残る例（Y の P001 で 1,053 件）では、人物間の集約の影響を分けて示す必要があった", "what": "本人の効用が下がらない改善候補が選ばれなかった理由（未達数・もう 1 人の効用・総合値）を同じ採点表から数えた", "output": "v6/v6_stage_supplement.json", "judgement_changed": False}))
    print(M.posthoc_add({"id": "PH22-2", "unit": "V22-6_trace", "kind": "correction", "why": "PH22-1 の最初の保存は総合値の向き（小さいほど良い）を逆に読んでいた", "what": "向きを直して数え直した。正しい結果は v6/v6_stage_supplement.rerun1.json。最初の保存も残す", "output": "v6/v6_stage_supplement.rerun1.json", "judgement_changed": False}))


if __name__ == "__main__":
    main()
