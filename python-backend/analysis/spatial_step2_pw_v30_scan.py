"""pw-dev-v30 C1〜C4: v29 の保存した候補表と状態だけで、比較が得られていた場合の影響・利得の内訳・項目の分かれ方を数える（無送信。v29 の保存物は読むだけ。支援側へは戻さない）。条件は protocol/prereg_stage2_v30.json。
選択の本体は呼ばず、式から書いた計算（U=Σw·s、w∝b(1+λr)、F=平均不満＋smoothmax τ=0.05、M=1e-4×編集数、小数 9 桁）。b は既存の posterior13、E は rank_weights_fast。1 手の計算で、変わった後の対話は分からない。"""
import json, os, sys
from collections import Counter
from pathlib import Path
os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import numpy as np
from plaza_backend.consensus_w13.weights13 import rank_weights_fast
from plaza_backend.consensus_w29 import match29 as MT
from plaza_backend.consensus_w29.weights29 import adjust, base_weights
PW = HERE.parents[1] / "doc/research/spatial_consensus/step2_v2/pref_weights"
RUN = PW / "v30/runs/pw-v30-20261224a"
DLG = {"D1": ("nd29-d5-20261224a", "N1x5_v29", "1 班 × 5 班"), "D2": ("nd29-d3-20261224a", "N1x3_v29", "1 班 × 3 班")}
WS = {"grid_step": 0.1, "luce_beta": 1.0, "hypothesis_space": "grid", "prior": "uniform"}
PRE = json.load(open(PW / "v30/protocol/prereg_stage2_v30.json", encoding="utf-8"))
ANN = json.load(open(RUN / "s1/annotation_v30.json", encoding="utf-8"))["items"]
W2P = PRE["word_to_parents"]
# 別解の語 → 対応表の見出し（C1 の計算の前に固定した対応表を引くためだけの読み替え）
WORD = {"芝生のつながり": ["芝生"], "芝生の広さ": ["芝生"], "芝生": ["芝生"], "中央の芝生": ["芝生"], "舗装（広場）": ["舗装"], "舗装": ["舗装"], "舗装（広場）・催しの面": ["舗装", "催しの広さ"], "席・机": ["席・机"], "木の近くの席・舗装": ["木の近くの席", "舗装"], "木の近くの席": ["木の近くの席"],
        "通路の通しやすさ": ["通路の位置・通しやすさ"], "今の通路の位置": ["通路の位置・通しやすさ"], "動線": ["動線"], "催しに使える広さ": ["催しの広さ"], "新しい木（西）": ["新しい木"], "東の席・舗装": ["木の近くの席", "舗装"], "交流の場": ["交流の場"], "席": ["席"]}
P2 = {"α": "X", "β": "Y"}
EPS = 1e-9


def rank_first(a, ok, w):
    Ps = list(w)
    D = np.array([np.round(1 - np.round(sum(w[q][p] * a[f"s:{q}|{p}"] for p in w[q]), 9), 9) for q in Ps])
    m = D.max(0)
    t = np.round(np.round(D.mean(0) + m + 0.05 * np.log(np.exp((D - m) / 0.05).sum(0)), 9) + 1e-4 * a["n_edits"], 9)
    i = np.lexsort((a["tie_rank"], a["n_edits"], t, ~ok))[0]
    return int(i), t, {q: 1 - D[n] for n, q in enumerate(Ps)}


def main():
    out = {"prereg": "protocol/prereg_stage2_v30.json", "rows": [], "scan": [], "gain": [], "split": []}
    for d, (rid, name, title) in DLG.items():
        rd = PW / "v29/runs" / rid
        st = json.load(open(rd / f"states/{name}_B_state.json", encoding="utf-8"))
        ip = {u: json.loads(v["raw"]) if isinstance(v["raw"], str) else v["raw"] for u, v in st["iprime"].items()}
        for k in range(1, 7):
            nid = f"P{k:03d}"
            v = st["support_trace"][nid]["selection29"]["B"]
            assert not v["hards"] and not v["named_conditions"], (d, nid)
            a, m = MT.load29(rd, name, "B", nid)
            ok, ids = a["geom"] == 0, m["cand_id"]
            chosen = ids.index(v["chosen"])
            base = int(np.where((a["n_edits"] == 0))[0][0])
            b0 = {q: v["persons"][q]["b"] for q in "XY"}
            r = {q: v["persons"][q]["r"] for q in "XY"}
            wt = lambda comps, lam, E=False: {q: (lambda b: adjust(b, r[q], comps.get(q) or [], lam)["w"])(rank_weights_fast(sorted(b0[q]), comps.get(q) or []) if E else base_weights(sorted(b0[q]), comps.get(q) or [], WS)["b"]) for q in "XY"}  # noqa: E731
            i1, t1, _ = rank_first(a, ok, wt({}, 0.25))
            i0, t0, _ = rank_first(a, ok, wt({}, 0.0))
            assert np.array_equal(t1, a["total"]) and i1 == chosen and ids[i0] == v["first_without_adjustment"], (d, nid, "再現しない")
            # C1 別解
            pers, situ, held = {"X": [], "Y": []}, {"X": [], "Y": []}, []
            for uid, an in ANN.items():
                if an["dialogue"] != d or an["round"] >= k:
                    continue
                q = P2[an["person"]]
                for al in an.get("alt") or []:
                    if al["kind"] != "A" or (al["persistence"] in ("当巡", "この案") and an["round"] != k - 1):
                        continue
                    for x in WORD[al["preferred"]]:
                        for y in WORD[al["over"]]:
                            i = next((z for z in W2P[x] if z in b0[q]), None)
                            j = next((z for z in W2P[y] if z in b0[q]), None)
                            if i is None or j is None or i == j:
                                held.append({"id": uid, "person": q, "words": [x, y], "why": "評価項目にない" if i != j or i is None else "同じ項目になる", "missing": [z for z, g in ((x, i), (y, j)) if g is None]})
                                continue
                            box = situ if al["persistence"] in ("当巡", "この案") else pers
                            if not any((c["preferred"], c["over"]) == (i, j) for c in pers[q] + box[q]):
                                box[q].append({"ev_id": f"{uid}:{i}>{j}", "preferred": i, "over": j})
            comps = {q: pers[q] + situ[q] for q in "XY"}
            opp = {q: [f"{c['preferred']}/{c['over']}" for c in comps[q] if any((x["preferred"], x["over"]) == (c["over"], c["preferred"]) for x in comps[q])] for q in "XY"}
            row = {"dialogue": d, "title": title, "proposal": nid, "n_cands": len(ids), "alt_pairs": {q: [f"{c['preferred']}>{c['over']}" for c in comps[q]] for q in "XY"}, "opposite": opp, "alt_held": held, "K": {q: len(b0[q]) for q in "XY"}, "n_hyp": {q: base_weights(sorted(b0[q]), [], WS)["n_hypotheses"] for q in "XY"},
                   "b_alt": {q: {x: round(y, 3) for x, y in base_weights(sorted(b0[q]), comps[q], WS)["b"].items()} for q in "XY"}}
            for lam, ref in ((0.25, i1), (0.0, i0)):
                w = wt(comps, lam)
                j, _, U = rank_first(a, ok, w)
                row[f"alt_lam{lam}"] = {"first": ids[j], "changed": j != ref, "ref": ids[ref]}
                if j != ref:
                    row[f"alt_lam{lam}"].update(dU={q: round(float(U[q][j] - U[q][ref]), 5) for q in "XY"}, ds={f"{q}|{p}": [round(float(a[f's:{q}|{p}'][ref]), 4), round(float(a[f's:{q}|{p}'][j]), 4)] for q in "XY" for p in b0[q] if abs(a[f"s:{q}|{p}"][j] - a[f"s:{q}|{p}"][ref]) > EPS}, ops=[[o.get("variant") or f"{o['op']}:{o.get('type') or o.get('id')}@{o.get('slot') or ''}" for o in m["ops"][x]] for x in (ref, j)])
            out["rows"].append(row)
            # C2 全ての順序対に 1 件
            S = {(q, p): a[f"s:{q}|{p}"] for q in "XY" for p in b0[q]}
            for q in "XY":
                o = "Y" if q == "X" else "X"
                for i in sorted(b0[q]):
                    up = ok & (S[q, i] > S[q, i][base] + EPS)
                    own = np.all([S[q, p] >= S[q, p][base] - EPS for p in b0[q] if p != i], axis=0) if len(b0[q]) > 1 else np.ones(len(ids), bool)
                    oth = np.all([S[o, p] >= S[o, p][base] - EPS for p in b0[o]], axis=0)
                    s_ = "S0" if not up.any() else ("S1" if (up & own & oth).any() else "S2")
                    sub = None if s_ != "S2" else ("本人の項目だけ" if (up & oth).any() and not (up & own).any() else "相手の項目だけ" if (up & own).any() and not (up & oth).any() else "どちらか・両方")
                    for j in sorted(b0[q]):
                        if j == i:
                            continue
                        c = {q: [{"ev_id": "h", "preferred": i, "over": j}]}
                        rec = {"dialogue": d, "proposal": nid, "person": q, "preferred": i, "over": j, "K": len(b0[q]), "structure": s_, "s2": sub}
                        for tag, lam, E, ref in (("B_r", 0.25, False, i1), ("B_0", 0.0, False, i0), ("E_r", 0.25, True, i1)):
                            w = wt(c, lam, E)
                            x, _, U = rank_first(a, ok, w)
                            z = {"changed": x != ref}
                            if x != ref:
                                z.update(first=ids[x], pref=int(np.sign(round(float(S[q, i][x] - S[q, i][ref]), 9))), dU_self=round(float(U[q][x] - U[q][ref]), 5), dU_other=round(float(U[o][x] - U[o][ref]), 5))
                            rec[tag] = z
                        rec["b_pref"] = round(base_weights(sorted(b0[q]), c[q], WS)["b"][i], 4)
                        rec["b_over"] = round(base_weights(sorted(b0[q]), c[q], WS)["b"][j], 4)
                        out["scan"].append(rec)
            # C3 利得の内訳と天井
            w = {q: v["persons"][q]["w"] for q in "XY"}
            for q in "XY":
                evs = ip[f"round{k - 1}-{q}"]["evidence"]
                ask = {("seats" if e["item"] == "bench_count" else e["item"]) for e in evs if e.get("item") and e["type"] in ("wish", "op_request") and e.get("direction") == "+"}
                aff = {("seats" if e["item"] == "bench_count" else e["item"]) for e in evs if e.get("item") and (e["type"] in ("affirmation", "retain_part") or (e["type"] == "wish" and e.get("direction") == "maintain"))} - ask
                for p in sorted(b0[q]):
                    s = S[q, p]
                    mx = float(s[ok].max())
                    out["gain"].append({"dialogue": d, "proposal": nid, "person": q, "item": p, "status": "要求中" if p in ask else "肯定・維持だけ" if p in aff else "言及なし", "w": round(w[q][p], 4), "s_base": round(float(s[base]), 4), "s_chosen": round(float(s[chosen]), 4), "s_max": round(mx, 4),
                                        "n_up": int((ok & (s > s[base] + EPS)).sum()), "ceiling": "既に1" if s[base] >= 1 - EPS else "上げる候補なし" if mx <= s[base] + EPS else "上げられる", "gain": round(float(w[q][p] * (s[chosen] - s[base])), 5)})
            # C4 項目の分かれ方
            G = {"木の近くの席": ["rest_seats", "seats_near_planted", "seats_near_existing", "seats_near_any_tree", "seats"], "動線": ["route_center_reach", "route_center_through", "route_center_through_paved"]}
            for q in "XY":
                for g, xs in G.items():
                    h = [x for x in xs if x in b0[q]]
                    if h:
                        out["split"].append({"dialogue": d, "proposal": nid, "person": q, "group": g, "items": h, "K": len(b0[q]), "sum_b": round(sum(b0[q][x] for x in h), 3), "sum_w": round(sum(w[q][x] for x in h), 3)})
            print(d, nid, "再現", "別解で変化", row["alt_lam0.25"]["changed"], row["alt_lam0.0"]["changed"], row["alt_pairs"], "逆向き", opp, "保留", len(held), flush=True)
    return out


if __name__ == "__main__":
    o = main()
    (RUN / "s2").mkdir(exist_ok=True)
    f = RUN / "s2/scan_v30.json"
    assert not f.exists()
    f.write_text(json.dumps(o, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f.name, len(o["scan"]))
