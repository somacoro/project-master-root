"""pw-dev-v29 V29-3: 保存した生の物理量の表から、D0〜D3 を同じ候補集合で比べる。無送信。v28 の結果を見た後の事後診断（prereg_v29.json）。

  python analysis/spatial_step2_pw_v29_replay.py check                … D1 の計算経路の照合（v28 の希望だけを入れると、保存した U・F+M と一致するか）
  python analysis/spatial_step2_pw_v29_replay.py run <反復> <k> …      … 1 時点の D1〜D3（RP・MC、反復 1 の P008 は補足も）
  python analysis/spatial_step2_pw_v29_replay.py all [--partial]      … 測定が終わった時点の全部と、まとめ
"""
import copy
import json
import lzma
import os
import sys
import time
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import numpy as np  # noqa: E402
import spatial_step2_pw_v29_measure as MS  # noqa: E402
from plaza_backend.consensus_w28 import downstream28 as D28  # noqa: E402
from plaza_backend.consensus_w28 import match28 as MT28  # noqa: E402
from plaza_backend.consensus_w29 import criteria29 as CR  # noqa: E402
from plaza_backend.consensus_w29 import interpret29 as I29  # noqa: E402
from plaza_backend.consensus_w29 import live29 as LV  # noqa: E402
from plaza_backend.consensus_w29 import records29 as RC  # noqa: E402
from plaza_backend.consensus_w29 import rerequest29 as RR  # noqa: E402
from plaza_backend.consensus_w29 import select29 as SL  # noqa: E402

sys.argv = _A
SM, V29 = MS.SM, MS.SM.M.OUT28.parent / "v29"
MEAS, OUT = MS.OUT, MS.OUT.parent.parent / "v3"
PRE = json.loads((V29 / "protocol" / "prereg_v29.json").read_text(encoding="utf-8"))
PERSONS = SM.PERSONS
# 争点の希望（人, 親項目, 測定量の名前, 向き）。prereg の outputs
FOCUS = {1: [("Y", "surf_paved", "surf_paved|geo:中央"), ("Y", "route_center_through_paved", "route_center_through_paved|site"), ("X", "lawn_area", "lawn_area|use:R_lawn_c")],
         2: [("X", "lawn_area", "lawn_area|use:R_lawn_c"), ("Y", "surf_paved", "surf_paved|geo:中央")]}


class Table:
    """保存した 1 時点の測定の表。"""

    def __init__(self, r, k):
        tag = f"r{r}_P{k:03d}"
        z = np.load(MEAS / f"{tag}.npz")
        self.meta = json.loads((MEAS / f"{tag}_meta.json").read_text(encoding="utf-8"))
        with lzma.open(MEAS / f"{tag}_cands.json.xz", "rt", encoding="utf-8") as f:
            c = json.load(f)
        self.ids, self.ops, self.phys = c["cand_id"], c["ops"], c["physical_key"]
        self.M, self.n_edits, self.geom, self.order, tie = z["M"], z["n_edits"], z["geom"], z["order"], z["tie"]
        self.names = {a: j for j, (a, _, _) in enumerate(self.meta["pairs"])}
        self.n, self.idx = len(self.ids), {x: i for i, x in enumerate(self.ids)}
        ks = [(*tie[i], self.phys[i], int(self.order[i])) for i in range(self.n)]
        self.tie_rank = np.empty(self.n, dtype=int)
        self.tie_rank[sorted(range(self.n), key=ks.__getitem__)] = np.arange(self.n)
        self.chosen = self.idx[self.meta["check"]["saved_chosen"]]

    def base_of(self, name):
        v = self.meta["base_values"][self.names[name]]
        return None if v is None else float(v)


class TableSrc:
    def __init__(self, tab, crits=None, pms=None):
        self.t, self.n, self.crits, self.pms, self.init_trees = tab, tab.n, crits or {}, pms or {}, 29

    @staticmethod
    def name(item, scope):
        return f"{item}|{CR.skey(scope)}"

    def col(self, item, scope):
        nm = self.name(item, scope)
        if nm not in self.t.names:
            raise KeyError(f"測っていない項目・範囲: {nm}")
        return self.t.M[:, self.t.names[nm]]

    def base(self, item, scope):
        return self.t.base_of(self.name(item, scope))

    def H(self, item):
        u = self.t.meta["s_at_1"].get(item)
        return None if not u else round(1.0 / u, 6)                       # 尺度の上限（逆数の丸め誤差を除く）

    def meaning(self, c):
        return (((self.pms.get(c["person"]) or {}).get("meaning") or {}).get((c["item"], c["scope_key"])) or {}).get("mode")

    def proxy(self, item, scope, mode):
        raise RuntimeError("この表では、存在・まとまりの代理評価の値を測っていない")

    def met(self, ev_id):
        return None

    increased = LV.LiveSrc.increased


def fix_outputs(outs, r, only=None):
    """公開の原発話に基づく意味の修正（prereg の表）。応答の写しを直して返す。only: (発話の接尾辞, 行き先) に限る。"""
    out = {u: copy.deepcopy(json.loads(v) if isinstance(v, str) else v) for u, v in outs.items()}
    n = 0
    for x in PRE["extraction_systems"]["MC"] and PRE["meaning_corrections"][f"N1x5_r{r}_B"]:
        u, to = x["utterance_id"], x["to"]
        if u not in out or (only and not (u.endswith(only[0]) and to == only[1])):
            continue
        ev = out[u]["evidence"]
        e = ev[x["evidence"] - 1]
        n += 1
        if to == "affirmation":
            e.update(type="affirmation", direction=None, persistence="this_proposal")
        elif to == "retain_part":
            e.update(type="retain_part", direction=None, persistence="until_changed", quantity=None)
        elif to.startswith("logic=each"):
            e["scope"]["logic"] = "each"
        elif to.startswith("split:"):
            sc = {"南": {"type": "label", "labels": ["南"], "logic": None, "text": None}, "トイレ周り": {"type": "relation", "labels": [], "logic": None, "text": "トイレ周り"}}
            a, b = [s.strip() for s in to[6:].split("/")]
            ev.append(dict(copy.deepcopy(e), scope=sc[b]))
            e["scope"] = sc[a]
        else:
            raise ValueError(to)
    return out, n


def store_at(r, st, k, system):
    """第 k 案の選択の時点の記録（第 k−1 巡までの発話・提示案だけ）。戻り値: (記録, 本文, 修正の件数)。"""
    outs, box, n = MS.outs_of(st, k), [], 0
    if system == "MC":
        outs, n = fix_outputs(outs, r)
    elif system == "RP_Yretain":
        outs, n = fix_outputs(outs, r, ("-Y", "retain_part"))
    PL = D28.PL28
    f0, s0 = PL.I28.interpret28, PL.RecordStore28
    new = system != "RP"

    class Store(RC.RecordStore29 if new else s0):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            box.append(self)
    try:
        PL.RecordStore28 = Store
        if system == "MC":
            PL.I28 = _Swap(PL.I28, I29.interpret29)
        elif system == "RP_Yretain":                                          # Y の 5 件だけを新しい受け側に通し、残りは旧い受け側のまま
            PL.I28 = _Swap(PL.I28, _only_retain)
        D28.run_downstream28(SM.EN.env21("CS2"), SM.EN.KB.INT12, st, outs, upto=k - 1, select=False, rules26=SM.RULES26, rules28=SM.RULES28, selection_rule="2")
    finally:
        PL.RecordStore28 = s0
        if isinstance(PL.I28, _Swap):
            PL.I28 = PL.I28._m
        assert PL.I28.interpret28 is f0
    return box[-1], {u["utterance_id"]: u["text"] for u in st["utterances"] if u["round"] < k and u.get("text")}, n


class _Swap:
    def __init__(self, mod, fn):
        self._m, self.interpret28 = mod, fn

    def __getattr__(self, q):
        return getattr(self._m, q)


def _only_retain(output, utterance, X, vocab, order=(), **kw):
    has = any(isinstance(e, dict) and e.get("type") == "retain_part" for e in output.get("evidence") or [])
    return (I29.interpret29 if has else I29.I28.interpret28)(output, utterance, X, vocab, order, **kw)


TAB = {}


def table(r, k):
    if (r, k) not in TAB:
        TAB[(r, k)] = Table(r, k)
    return TAB[(r, k)]


def val_at_fn(r):
    """案 P_j の値＝第 j+1 時点の基準案の測定値（保存済みの測定だけを使う）。"""
    def f(pid, item, scope):
        j = RR.pno(pid)
        return table(r, j + 1).base_of(TableSrc.name(item, scope))
    return f


def model_at(r, st, k, system, with_opps=True):
    """第 k 案の選択の時点の、評価の一覧・比較・再要求の判定（改善機会は、それ以前の各時点の記録と測定から復元する）。"""
    base_id = f"P{k - 1:03d}"
    store, texts, nfix = store_at(r, st, k, system)
    built = RC.build_all29(store, PERSONS, base_id, val_at_fn(r), texts)
    src = TableSrc(table(r, k), pms={p: store.person_model(p, "B", base_id) for p in PERSONS})
    og = store.op_goals_active(base_id)
    crits, ops, comps = {}, {}, {}
    for p in PERSONS:
        add, ops[p] = CR.op_criteria29(p, built[p], og, src.base)
        crits[p] = built[p]["criteria"] + add
        comps[p] = RC.comparisons29(store, p, base_id)[0]
    src.crits = crits
    m = {"built": built, "crits": crits, "ops": ops, "comps": comps, "src": src, "hards": [h for p in PERSONS for h in built[p]["hards"]], "store": store, "texts": texts, "base_id": base_id, "n_corrections": nfix}
    if with_opps:
        opps = {}
        for j in range(1, k):
            mj = model_at(r, st, j, system, with_opps=False)
            t = table(r, j)
            hm, _ = SL.hard_status(mj["hards"], mj["src"])
            fake = {"hard_unmet": (hm != 1.0).sum(axis=0) if len(mj["hards"]) else np.zeros(t.n, dtype=int)}
            opps[f"P{j:03d}"] = LV.opportunities(PERSONS, mj["built"], mj["src"], fake, t.geom, t.chosen)
        m["opps"] = opps
        m["rr"] = {p: RR.judge(p, built[p], opps, base_id, src.base, texts) for p in PERSONS}
    return m


def score(m, stage, lam=None, r=None):
    t = m["src"].t
    return SL.score29(PERSONS, m["crits"], m["hards"], m["comps"], r if r is not None else {p: m["rr"][p]["r"] for p in PERSONS}, m["src"], stage, t.geom, t.n_edits, t.tie_rank, lam=lam, wset=m["store"].settings)


def check():
    """計算経路の照合: v28 の人物モデルの希望だけを『増加』として D1 に入れると、保存した U・F・M と全候補で一致するか。"""
    out = {}
    for r, k in ((1, 2), (1, 8), (2, 2), (2, 8)):
        if not (MEAS / f"r{r}_P{k:03d}_meta.json").exists():
            continue
        st, t = MS.state_of(r), table(r, k)
        store, _, _ = store_at(r, st, k, "RP")
        base_id = f"P{k - 1:03d}"
        pms = {p: store.person_model(p, "B", base_id) for p in PERSONS}
        crits = {p: [{"person": p, "parent": it, "item": it, "scope": s["scope"], "scope_key": s["scope_key"], "type": "increase", "q": None, "a": None, "ev_id": None, "utterance_id": None, "utterance_ids": [], "span": None} for it, v in pms[p]["subs"].items() for s in v] for p in PERSONS}
        src = TableSrc(t, crits, pms)
        res = SL.score29(PERSONS, crits, [], {p: RC.comparisons29(store, p, base_id)[0] for p in PERSONS}, {}, src, "D1", t.geom, t.n_edits, t.tie_rank, wset=store.settings)
        old = MT28.load28(MS.RUN28, f"N1x5_r{r}", "B", f"P{k:03d}")
        d = {"U_X": 5, "U_Y": 6}
        diff = {q: max(abs(float(old["rows"][c][j]) - float(res["per"][p]["U"][i])) for i, c in enumerate(t.ids)) for p, (q, j) in zip(PERSONS, d.items())}
        diff["total"] = max(abs(float(old["rows"][c][2]) - float(res["total"][i])) for i, c in enumerate(t.ids))
        neq = {q: sum(1 for i, c in enumerate(t.ids) if round(float(old["rows"][c][j]), 9) != round(float(res["per"][p]["U"][i]), 9)) for p, (q, j) in zip(PERSONS, d.items())}
        neq["total"] = sum(1 for i, c in enumerate(t.ids) if round(float(old["rows"][c][2]), 9) != round(float(res["total"][i]), 9))
        out[f"r{r}_P{k:03d}"] = {"n": t.n, "max_abs_diff": diff, "n_different_at_9_digits": neq, "weights_same": all(abs(pms[p]["weights"][q] - res["per"][p]["weights"]["w"][q]) < 1e-9 for p in PERSONS for q in pms[p]["weights"])}
    return out


def delta(v, ref):
    return None if v is None or ref is None else ("improved" if v > ref + CR.EPS else "worsened" if v < ref - CR.EPS else "same")


def layout_row(m, i, res_by, t):
    """1 つの配置の、生の量と、各尺度での満足度・効用。"""
    return {"cand_id": t.ids[i], "ops": t.ops[i], "n_edits": int(t.n_edits[i]), "raw": {nm: float(t.M[i, j]) for nm, j in t.names.items()},
            "by_scale": {s: {"F_plus_M": float(x["total"][i]), "F": float(x["F"][i]), "rank": int(x["rank"][i]), "U": {p: float(x["per"][p]["U"][i]) for p in PERSONS}, "s": {p: {q: round(float(v[i]), 6) for q, v in x["per"][p]["s"].items()} for p in PERSONS}} for s, x in res_by.items()}}


def run_point(r, k, systems=None):
    st, t, t0 = MS.state_of(r), table(r, k), time.time()
    old = MT28.load28(MS.RUN28, f"N1x5_r{r}", "B", f"P{k:03d}")
    old_rank = np.array([old["rows"][c][4] for c in t.ids])
    rec = {"tag": f"r{r}_P{k:03d}", "label": PRE["label"], "n_candidates": t.n, "D0": {"chosen": t.ids[t.chosen], "check": {q: t.meta["check"]["d0"][q] for q in ("first", "all_same", "weights_same", "conditions_same")} if t.meta["check"].get("d0") else None}, "systems": {}}
    d0 = t.chosen
    old_unmet, old_total = np.array([old["rows"][c][1] for c in t.ids]), np.array([old["rows"][c][2] for c in t.ids])
    rec["D0"]["focus"] = []
    for p, item, nm in FOCUS[r]:
        v = t.M[:, t.names[nm]]
        b = np.where((v > v[d0] + CR.EPS) & (t.geom == 0))[0]
        q = {"person": p, "item": item, "measure": nm, "base": t.base_of(nm), "D0_value": float(v[d0]), "max_in_set": float(np.nanmax(v[t.geom == 0])), "n_better": int(len(b)), "n_better_with_geometry_violation": int(((v > v[d0] + CR.EPS) & (t.geom > 0)).sum())}
        if len(b):
            top = b[np.argmin(old_rank[b])]
            q.update(best_rank=int(old_rank[top]), best_id=t.ids[top], best_value=float(v[top]), best_ops=t.ops[top], stages={"unmet_more": int((old_unmet[b] > old_unmet[d0]).sum()), "unmet_same_total_worse": int(((old_unmet[b] == old_unmet[d0]) & (old_total[b] > old_total[d0])).sum()),
                     "total_better_but_unmet_more": int(((old_unmet[b] > old_unmet[d0]) & (old_total[b] < old_total[d0])).sum())},
                     cause="excluded_by_unmet" if (old_unmet[b] > old_unmet[d0]).all() else "utility_or_below" if (old_unmet[b] == old_unmet[d0]).all() else "mixed")
        else:
            q["cause"] = "no_candidate"
        rec["D0"]["focus"].append(q)
    for system in systems or (["RP", "MC"] + (["RP_Yretain"] if (r, k) == (1, 8) else [])):
        m = model_at(r, st, k, system)
        res = {s: score(m, s) for s in SL.STAGES}
        old_scale = {}
        pick = {"base": next(i for i in range(t.n) if t.n_edits[i] == 0), "D0": d0, **{s: x["chosen"] for s, x in res.items()}}
        S = {"n_corrections": m["n_corrections"], "base_id": m["base_id"], "status": {s: x["status"] for s, x in res.items()}, "chosen": {s: None if i is None else t.ids[i] for s, i in pick.items()}, "rank_of_D0": {s: int(x["rank"][d0]) for s, x in res.items()},
             "rank_in_D0_of": {s: None if i is None else int(old_rank[i]) for s, i in pick.items()}, "layouts": {s: layout_row(m, i, res, t) for s, i in pick.items() if i is not None}}
        S["persons"] = {p: LV.person_view(p, m["built"][p], m["ops"][p], m["rr"][p], res["D3"], res["D3"]["first_by_key"], m["src"], m["comps"][p]) for p in PERSONS}
        for p in PERSONS:
            S["persons"][p]["K_wishes_v28"] = len(m["src"].pms[p]["weights"])
            S["persons"][p]["weights_v28"] = m["src"].pms[p]["weights"]
        S["hards"], S["held_in_scoring"] = m["hards"], {s: x["held"] for s, x in res.items()}
        S["opportunities"] = m["opps"]
        S["focus"] = []
        for p, item, nm in FOCUS[r]:
            v = t.M[:, t.names[nm]]
            b = np.where((v > v[d0] + CR.EPS) & (t.geom == 0))[0]
            f = {"person": p, "item": item, "measure": nm, "n_better": int(len(b)), "chosen_value": {s: None if i is None else float(v[i]) for s, i in pick.items()}, "best": {}}
            for s, x in res.items():
                if len(b):
                    top = b[np.argmin(x["rank"][b])]
                    f["best"][s] = {"cand_id": t.ids[top], "rank": int(x["rank"][top]), "value": float(v[top]), "why_not_first": SL.why_below(x, top, x["order"][0], t.geom, t.n_edits, t.tie_rank), "total": float(x["total"][top]), "total_of_first": float(x["total"][x["order"][0]])}
            S["focus"].append(f)
        S["changes"] = {}
        for ref, i0 in (("base", pick["base"]), ("D0", d0)):
            S["changes"][ref] = {}
            for s in ("D0",) + SL.STAGES:
                i = pick[s]
                if i is None:
                    continue
                S["changes"][ref][s] = {p: [{"item": c["item"], "scope_key": c["scope_key"], "type": c["type"], "ref": float(m["src"].col(c["item"], c["scope"])[i0]), "value": float(m["src"].col(c["item"], c["scope"])[i]),
                                             "change": delta(float(m["src"].col(c["item"], c["scope"])[i]), float(m["src"].col(c["item"], c["scope"])[i0]))} for c in m["crits"][p]] for p in PERSONS}
        S["formula_same_D2_D3"] = all(np.array_equal(res["D2"]["per"][p]["s"][q], res["D3"]["per"][p]["s"][q]) for p in PERSONS for q in res["D2"]["per"][p]["s"]) and all(sorted(res["D2"]["per"][p]["s"]) == sorted(res["D3"]["per"][p]["s"]) for p in PERSONS)
        S["same_items_D1_D2"] = all(sorted(res["D1"]["per"][p]["s"]) == sorted(res["D2"]["per"][p]["s"]) for p in PERSONS)
        S["n_ties_first"] = {s: int((x["total"] == x["total"][x["order"][0]]).sum()) for s, x in res.items()}
        rec["systems"][system] = S
        del old_scale
    rec["sec"] = round(time.time() - t0, 1)
    return rec


def ready(r, k):
    return all((MEAS / f"r{r}_P{j:03d}_meta.json").exists() for j in range(1, k + 1))


def save(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    p, i = OUT / name, 1
    s = json.dumps(obj, ensure_ascii=False, indent=1, default=float) + "\n"
    if p.exists():
        a, b = json.loads(p.read_text(encoding="utf-8")), json.loads(s)
        if {q: v for q, v in a.items() if q != "sec"} == {q: v for q, v in b.items() if q != "sec"}:
            print(p.name, "same as saved")
            return p
        while p.exists():                                                     # 確定した出力は上書きしない
            p, i = OUT / name.replace(".json", f".rerun{i}.json"), i + 1
    p.write_text(s, encoding="utf-8")
    print(p.name, "written")
    return p


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "check":
        print(json.dumps(check(), ensure_ascii=False, indent=1))
    elif a and a[0] == "run":
        x = run_point(int(a[1]), int(a[2]))
        save(f"replay_{x['tag']}.json", x)
    elif a and a[0] == "all":
        for r_, k_ in ((1, 2), (1, 8), (2, 2), (2, 8)):
            if ready(r_, k_):
                x = run_point(r_, k_)
                save(f"replay_{x['tag']}.json", x)
            else:
                print(f"r{r_}_P{k_:03d}: 測定が未完了")
        if "--partial" not in a:
            save("check_v1.json", check())
    else:
        raise SystemExit(__doc__)
