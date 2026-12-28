"""pw-dev-v30 の追加の確認 2（事後）。B2: 重みをどこまで上げれば、求めた項目が上がるか（C6）。B3: C2 の内訳（再要求の印の位置・比較が保たれるか・補正なしとの関係）。B4: 照合と探りの結果の保存。無送信。読むだけ。"""
import io, json, contextlib
from collections import Counter
import numpy as np
import spatial_step2_pw_v30_scan as S
from spatial_step2_pw_v30_after import add
PW, RUN = S.PW, S.RUN
B2 = {"id": "B2", "at": None, "known": "C1〜C5 の結果を見た後に足した",
  "what": "C6: 12 選択 × 2 人 × 評価項目 i ごとに、i の重みを (a) i が他の全項目より大事という比較（K−1 件）で更新した値、(b) 格子で i が取れる最大（1−0.1(K−1)、他は 0.1）にして、第一候補の i の満足度が、保存した選択案より上がるかを見る。候補集合・満足度・r・補正 λ=0.25・相手の重みは保存値。全項目を報告し、要求中の項目を分けて数える",
  "why": "求めた項目が上がらなかった理由が、重みの不足か、候補・測定の側かを分ける。(b) でも上がらなければ、この候補集合では重みを変えても上がらない",
  "not": "本人がその優先を持つという意味ではない。係数の提案ではない"}
B3 = {"id": "B3", "at": None, "known": "C2 の件数（補正あり 7/616、補正なし 39/616）を見た後に足した",
  "what": "C2 の 616 対を、再要求の印が優先側だけ・相手側だけ・両方・なしに分け、変化の件数、比較どおりの向き（w_i＞w_j）が保たれた件数、補正の一部を外した件数を数える。補正なしで変わった先が、補正ありの第一候補と同じかも数える", "why": "再要求の補正と比較が同じ項目に働く時の作用を確かめる（依頼の統制確認の項目）"}
B4 = {"id": "B4", "at": None, "known": "—", "what": "check_v30.json を s2/ から evaluator_only/ へ移した。本人役の送信本文の欄の有無を数えた結果を含むため。内容（順位・役柄の文）は含まない。値は変えていない", "why": "評価側の出力は評価側の保存先に置く規則に合わせる"}


def main():
    c6, c2 = [], []
    for d, (rid, name, _) in S.DLG.items():
        rd = PW / "v29/runs" / rid
        st = json.load(open(rd / f"states/{name}_B_state.json", encoding="utf-8"))
        gain = {(g["dialogue"], g["proposal"], g["person"], g["item"]): g for g in json.load(open(RUN / "s2/scan_v30.json", encoding="utf-8"))["gain"]}
        scan = [r for r in json.load(open(RUN / "s2/scan_v30.json", encoding="utf-8"))["scan"] if r["dialogue"] == d]
        for k in range(1, 7):
            nid = f"P{k:03d}"
            v = st["support_trace"][nid]["selection29"]["B"]
            a, m = S.MT.load29(rd, name, "B", nid)
            ok, ids = a["geom"] == 0, m["cand_id"]
            ref = ids.index(v["chosen"])
            P = v["persons"]
            w0 = {q: P[q]["w"] for q in "XY"}
            for q in "XY":
                its = sorted(P[q]["b"])
                K = len(its)
                for i in its:
                    comps = [{"ev_id": f"h{n}", "preferred": i, "over": j} for n, j in enumerate(x for x in its if x != i)]
                    s = a[f"s:{q}|{i}"]
                    rec = {**{x: gain[d, nid, q, i][x] for x in ("dialogue", "proposal", "person", "item", "status", "ceiling")}, "K": K, "s_chosen": round(float(s[ref]), 4), "s_max": round(float(s[ok].max()), 4)}
                    for tag, b in (("all", S.base_weights(its, comps, S.WS)["b"]), ("corner", {x: (1 - 0.1 * (K - 1) if x == i else 0.1) for x in its})):
                        ad = S.adjust(b, P[q]["r"], comps, 0.25)
                        x, _, U = S.rank_first(a, ok, {**w0, q: ad["w"]})
                        rec[tag] = {"w": round(ad["w"][i], 3), "changed": x != ref, "s": round(float(s[x]), 4), "rose": bool(s[x] > s[ref] + S.EPS)}
                        if x != ref:
                            o = "Y" if q == "X" else "X"
                            rec[tag]["other_dU"] = round(float(U[o][x] - U[o][ref]), 4)
                    c6.append(rec)
            i0 = v["first_without_adjustment"]
            for r in (x for x in scan if x["proposal"] == nid):
                q = r["person"]
                its = sorted(P[q]["b"])
                c = [{"ev_id": "h", "preferred": r["preferred"], "over": r["over"]}]
                ad = S.adjust(S.base_weights(its, c, S.WS)["b"], P[q]["r"], c, 0.25)
                ri, rj = bool(P[q]["r"].get(r["preferred"])), bool(P[q]["r"].get(r["over"]))
                c2.append({"role": "両方" if ri and rj else "優先側だけ" if ri else "相手側だけ" if rj else "なし", "B_r": r["B_r"]["changed"], "B_0": r["B_0"]["changed"], "kept": ad["w"][r["preferred"]] > ad["w"][r["over"]], "dropped": len(ad["dropped"]), "B0_to_adjusted_first": r["B_0"].get("first") == v["chosen"], "base_differs": i0 != v["chosen"], "K": r["K"]})
    return c6, c2


if __name__ == "__main__":
    for b in (B2, B3, B4):
        add(b)
    old = RUN / "s2/check_v30.json"
    if old.exists():
        old.rename(RUN / "evaluator_only/check_v30.json")
    c6, c2 = main()
    assert not (RUN / "s2/c6_v30.json").exists()
    (RUN / "s2/c6_v30.json").write_text(json.dumps({"c6": c6, "c2_breakdown": c2}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    ask = [r for r in c6 if r["status"] == "要求中"]
    for nm, R in (("要求中", ask), ("全項目", c6)):
        print(nm, len(R), Counter((r["ceiling"], "選択案で最大" if r["s_chosen"] >= r["s_max"] - 1e-9 else "余地あり", "(a)で上がる" if r["all"]["rose"] else "(b)だけで上がる" if r["corner"]["rose"] else "上がらない") for r in R))
    for r in ask:
        if r["s_chosen"] < r["s_max"] - 1e-9:
            print(r["dialogue"], r["proposal"], r["person"], r["item"], r["K"], r["s_chosen"], r["s_max"], r["all"], r["corner"])
    print("C2", len(c2))
    for role in ("なし", "優先側だけ", "相手側だけ", "両方"):
        R = [r for r in c2 if r["role"] == role]
        print(role, len(R), "補正あり変化", sum(r["B_r"] for r in R), "補正なし変化", sum(r["B_0"] for r in R), "向き維持", sum(r["kept"] for r in R), "外した", sum(r["dropped"] > 0 for r in R), Counter(r["K"] for r in R if r["dropped"]))
    print("補正なしの変化", sum(r["B_0"] for r in c2), "うち補正ありの第一候補と同じ", sum(r["B_0"] and r["B0_to_adjusted_first"] for r in c2), "基準が違う時点", sum(r["B_0"] and r["base_differs"] for r in c2))
