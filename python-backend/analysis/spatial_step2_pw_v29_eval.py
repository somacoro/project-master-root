"""pw-dev-v29 の評価（評価側だけ。支援側・本人役へ戻さない）。送信しない。評価の仕様は protocol/evaluator_only/eval_priority_v29.json（送信前に固定）。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_eval.py quick <実行の保存先> <対話>            … 配置・記録・重み・受容・費用（列挙し直さない。速い）
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_eval.py joint <実行の保存先> <対話> <k> [並列数]  … 第 k 案の候補集合に、双方の第 1 希望などを満たす候補があったか（列挙し直す）
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_eval.py text  <実行の保存先> <対話>            … 公開の発話・反応・抽出・記録の対応を表示（読み合わせ用）
出力は、この作業の保存先の evaluator_only/eval29/<実行 ID>/（M.eval_dir）。
"""
import json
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
import spatial_step2_pw_v29_lib as M  # noqa: E402
import spatial_step2_pw_v29_sim as SM  # noqa: E402
from plaza_backend.consensus_w25 import evaluate25 as E25  # noqa: E402
from plaza_backend.consensus_w29 import criteria29 as CR  # noqa: E402
from plaza_backend.consensus_w29 import downstream29 as DS  # noqa: E402
from plaza_backend.consensus_w29 import live29 as LV  # noqa: E402
from plaza_backend.consensus_w29 import pipeline29 as PL  # noqa: E402

sys.argv = _A
V, PERSONS, EN = M.V, SM.PERSONS, SM.EN
EPS = CR.EPS
SPEC = V.load(M.SPEC)
LAWN = {"kind": "use_region", "region_ids": ["R_lawn_c"]}


def scope_of(s):
    return None if s == "site" else LAWN if s == "use:R_lawn_c" else {"kind": "geographic", "label": s.split(":", 1)[1]}


def wishes_of(d):
    """対話の人物ごとの、評価側だけの希望 2 つ。"""
    return {p: SPEC["groups"][str(g)] for p, g in zip(PERSONS, SM.S28.SCENES[d.split("_")[0]])}


def outdir(run_dir):
    return M.eval_dir(run_dir)


def write(p, obj):
    n, q, txt = 0, p, json.dumps(obj, ensure_ascii=False, indent=1, default=float) + "\n"
    while q.exists():
        if q.read_text(encoding="utf-8") == txt:
            return q
        n += 1
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
    q.write_text(txt, encoding="utf-8")
    print("written", q.name)
    return q


def layouts(st):
    out = {"P000": json.loads(json.dumps(EN.env21("CS2")["st0"]))}
    out.update({p["proposal_id"]: p["state"] for p in st["proposals"] if p.get("valid") and p.get("state")})
    return out


def realized(w, v, v0):
    """realized_when の判定（存在と向き）: 全ての測定量が 0 より大きく、初期配置より大きい。"""
    return None if any(x is None for x in v) else all(x > EPS and x > y + EPS for x, y in zip(v, v0))


def rank_status(w1, w2, w):
    a, b = w1 in w, w2 in w
    if not (a and b):
        return "判定しない（片方が対象外）"
    if w1 == w2:
        return "判定しない（親項目が同じ）"
    x, y = w[w1], w[w2]
    return "同率" if abs(x - y) < 1e-9 else "一致" if x > y else "逆転"


def head_status(k, w):
    if k not in w:
        return "対象外"
    top = max(w.values())
    n = sum(1 for x in w.values() if abs(x - top) < 1e-9)
    return "首位でない" if w[k] < top - 1e-9 else "単独首位" if n == 1 else "同率首位"


def quick(run_dir, d):
    st = SM.state_of(run_dir, d, "B")
    E, W, L = EN.env21("CS2"), wishes_of(d), layouts(st)
    fac = {k: E25.facts25(json.loads(json.dumps(s)), E["scopes"]) for k, s in L.items()}
    ids = list(L)
    rows = []
    for k in ids[1:]:
        v = ((st["support_trace"].get(k) or {}).get("selection29") or {}).get("B")
        if not v:
            continue
        r = {"proposal_id": k, "base_id": v["base_id"], "status": v["status"], "chosen": v["chosen"], "n_candidates": v["n_candidates"], "decided_by": v.get("decided_by"), "changed_by_adjustment": v["first_without_adjustment"] != v["chosen"], "rank_without_adjustment": v["rank_without_adjustment_of_chosen"], "hards": v["hards"], "hard_met": v["hard_met_chosen"],
             "named": v["named_conditions"], "persons": {}}
        for p in PERSONS:
            x = v["persons"][p]
            it = x["items"]
            cor = []
            for w in W[p]:
                hit = [i for i in it if i["parent"] == w["parent_item"] and i["scope_key"].replace("#op", "") in w["scopes"]]
                rel = [i for i in it if i["parent"] in w["related_parents"] or (i["parent"] == w["parent_item"] and i not in hit)]
                oth = [h for h in x["held"] + x["recorded"] if h.get("item") == w["parent_item"]]
                cor.append({"id": w["id"], "rank": w["rank"], "parent": w["parent_item"], "match": bool(hit), "types": sorted({i["type"] for i in hit}), "utterance_ids": sorted({u for i in hit for u in i["utterance_ids"]}), "related": [[i["parent"], i["scope_key"], i["type"]] for i in rel],
                            "held_or_recorded": [[h.get("scope_key"), h.get("kind")] for h in oth], "in_weights": w["parent_item"] in x["w"], "head_b": head_status(w["parent_item"], x["b"]), "head_w": head_status(w["parent_item"], x["w"])})
            a, b = W[p][0]["parent_item"], W[p][1]["parent_item"]
            eq = lambda q: len(q) <= 1 or max(q.values()) - min(q.values()) < 1e-9  # noqa: E731
            r["persons"][p] = {"K": x["K"], "b": x["b"], "w": x["w"], "r": x["r"], "equal_b": eq(x["b"]), "equal_w": eq(x["w"]), "comparisons": x["comparisons"], "wishes": cor, "order_b": rank_status(a, b, x["b"]), "order_w": rank_status(a, b, x["w"]), "order_identified": not eq(x["w"]) and rank_status(a, b, x["w"]) in ("一致", "逆転"),
                               "U": x["U_chosen"], "items": [{q: i[q] for q in ("parent", "item", "scope_key", "type", "q", "a", "base_value", "value", "s", "flag")} | {"change": None if i["value"] is None or i["base_value"] is None else "改善" if i["value"] > i["base_value"] + EPS else "悪化" if i["value"] < i["base_value"] - EPS else "同じ"} for i in it],
                               "rerequest": [[e["parent"], e["scope_key"], e["proposal_id"], e["unresolved"]] for e in x["rerequest"]["evidence"]], "rejected": [[e["parent"], e["scope_key"], e["proposal_id"], e.get("why") or e.get("reason") or e.get("unresolved")] for e in x["rerequest"]["rejected"]], "lapsed": x["rerequest"]["lapsed"]}
        rows.append(r)
    react = [{"utterance_id": u["utterance_id"], "person": u["person"], "round": u["round"], "about": u.get("about"), "choice": u.get("reaction_choice"), "to": u.get("reaction_to")} for u in st["utterances"]]
    out = {"dialogue": d, "terminated": st["terminated"], "n_proposals": len(st["proposals"]), "valid": ids[1:], "selections": rows, "reactions": react, "facts25": {k: {f"{a}|{b}": v for (a, b), v in f.items() if isinstance(v, (int, float, bool))} for k, f in fac.items()}}
    write(outdir(run_dir) / f"quick_{d}.json", out)
    return out


class Done(Exception):
    pass


def capture(st, k):
    """第 k 案の選択の入口まで、保存した応答を同じ経路に通し、評価器と候補を取り出す（それより後の発話は渡さない）。"""
    box, f0 = {}, PL.LV29.choose29
    rd = {u["utterance_id"]: u["round"] for u in st["utterances"]}
    outs = {u: v["raw"] for u, v in st["iprime"].items() if v.get("raw") and rd[u] < k}

    def hook(ev, cands, pms, og, base_cand, settings, **kw):
        box.update(ev=ev, cands=cands, pms=pms, og=og, base_cand=base_cand, kw=kw)
        raise Done()
    PL.LV29.choose29 = hook
    try:
        DS.run_downstream29(EN.env21("CS2"), EN.KB.INT12, st, outs, upto=k - 1, select=True, rules26=SM.RULES26, rules28=SM.RULES28, selection_rule="2", stage29=SM.STAGE, lam29=SM.LAM)
    except Done:
        pass
    finally:
        PL.LV29.choose29 = f0
    return box


def joint(run_dir, d, k, n_proc=4):
    t0 = time.time()
    st = SM.state_of(run_dir, d, "B")
    nid = f"P{k:03d}"
    W, B = wishes_of(d), capture(st, k)
    v = st["support_trace"][nid]["selection29"]["B"]
    ids = [c["cand_id"] for c in B["cands"]]
    from plaza_backend.consensus_w29 import match29 as MT
    arr, meta = MT.load29(run_dir, d, "B", nid)
    same_ids = ids == meta["cand_id"]
    src = LV.LiveSrc(B["ev"], B["cands"], B["base_cand"], B["pms"], None, n_proc)
    need = [(m["item"], scope_of(m["scope"])) for p in PERSONS for w in W[p] for m in w["measures"]]
    src.prepare(need)
    shared = [q for q in arr if q.startswith("col:") and q[4:] in src._c]
    same_cols = all(np.array_equal(arr[q], src._c[q[4:]], equal_nan=True) for q in shared)
    # 初期配置の値は、選択の経路と同じ評価器で測る
    init = B["kw"]["props"].get("P000") if v["base_id"] != "P000" else B["base_cand"]
    val0 = lambda it, sc: None if init is None else src._val(init, it, sc)  # noqa: E731
    ok = np.array([len(c["features"].get("geometry_violations") or []) == 0 for c in B["cands"]])
    hard = np.zeros(len(ids), dtype=int)
    for h in v["hards"]:
        c = src.col(h["item"], h["scope"])
        q = float(h.get("q") if h.get("q") is not None else h.get("value"))
        hard += ((c > q + EPS) if h.get("bound") == "max" else (c < q - EPS)).astype(int)
    ok &= hard == 0
    got, vals = {}, {}
    i = ids.index(v["chosen"]) if v["chosen"] in ids else None
    for p in PERSONS:
        for w in W[p]:
            col = [src.col(m["item"], scope_of(m["scope"])) for m in w["measures"]]
            v0 = [val0(m["item"], scope_of(m["scope"])) for m in w["measures"]]
            vals[w["id"]] = {"measures": [f"{m['item']}|{m['scope']}" for m in w["measures"]], "initial": v0, "base": [src.base(m["item"], scope_of(m["scope"])) for m in w["measures"]], "chosen": [None if i is None or c is None else float(c[i]) for c in col], "max_in_set": [None if c is None else float(np.nanmax(c[ok])) for c in col]}
            got[w["id"]] = None if any(c is None for c in col) or any(x is None for x in v0) else np.all([(c > EPS) & (c > y + EPS) for c, y in zip(col, v0)], axis=0)

    def cls(m):
        if m is None:
            return {"class": "判定不能"}
        q = m & ok
        r = {"class": "集合内になし" if not q.any() else "あり・選択" if i is not None and q[i] else "あり・未選択", "n": int(q.sum())}
        if q.any():
            j = int(np.where(q)[0][np.argmin(arr["rank"][q])])
            r["best"] = {"cand_id": ids[j], "rank": int(arr["rank"][j]), "F_plus_M": float(arr["total"][j]), "ops": meta["ops"][j], "U": {p: float(arr[f"U:{p}"][j]) for p in PERSONS}, "values": {z: [float(src.col(*x)[j]) for x in [(m_["item"], scope_of(m_["scope"])) for m_ in w_["measures"]]] for p in PERSONS for w_ in W[p] for z in [w_["id"]]}}
        return r
    a, b = got[W["X"][0]["id"]], got[W["Y"][0]["id"]]
    first = None if a is None or b is None else a & b
    sec = [got[W[p][1]["id"]] for p in PERSONS]
    plus = None if first is None or any(x is None for x in sec) else first & (sec[0] | sec[1])
    out = {"dialogue": d, "proposal_id": nid, "base_id": v["base_id"], "n_candidates": len(ids), "same_candidates_as_run": same_ids, "same_values_as_run": same_cols, "n_shared_columns": len(shared), "chosen": v["chosen"], "chosen_F_plus_M": None if i is None else float(arr["total"][i]), "wishes": vals,
           "chosen_realizes": {z: None if x is None or i is None else bool(x[i]) for z, x in got.items()}, "first_wishes": cls(first), "plus_second": cls(plus), "each": {z: cls(x) for z, x in got.items()}, "sec": round(time.time() - t0, 1), "note": SPEC["joint_feasibility"]["note"]}
    write(outdir(run_dir) / f"joint_{d}_{nid}.json", out)
    print(json.dumps({q: out[q] for q in ("proposal_id", "n_candidates", "same_candidates_as_run", "same_values_as_run", "chosen_realizes", "sec")} | {"first": out["first_wishes"].get("class"), "plus_second": out["plus_second"].get("class")}, ensure_ascii=False))
    return out


def text(run_dir, d):
    """読み合わせ用の表示（公開の発話と I′ の応答、支援側の記録）。"""
    st = SM.state_of(run_dir, d, "B")
    for u in st["utterances"]:
        print(f"\n[{u['utterance_id']}] about={u.get('about')} reaction={u.get('reaction_choice')}→{u.get('reaction_to')}\n  {u.get('text')}")
        raw = (st["iprime"].get(u["utterance_id"]) or {}).get("raw")
        for e in (json.loads(raw) if isinstance(raw, str) else raw or {}).get("evidence") or []:
            q = e.get("quantity")
            sc = e.get("scope") or {}
            print(f"    - {e['type']:<16} {str(e.get('item')):<26} {'/'.join(sc.get('labels') or []) or sc.get('text') or '-'}{('(' + sc['logic'] + ')') if sc.get('logic') else ''} dir={e.get('direction')} q={None if not q else (q.get('value'), q.get('unit'), q.get('mode'))} {e.get('persistence')} cmp={e.get('comparison')} 「{e.get('span')}」 {e.get('unresolved') or ''}")
    print("\nterminated", st["terminated"])
    for k, t in st["support_trace"].items():
        v = (t.get("selection29") or {}).get("B")
        if v:
            print(f"\n== {k} (base {v['base_id']}) {v['status']} {v['decided_by']}; hards {[(h['item'], h.get('scope_key'), h.get('bound'), h.get('q', h.get('value'))) for h in v['hards']]} named {v['named_conditions']}")
            for p in PERSONS:
                x = v["persons"][p]
                print(f"  {p} U={x['U_chosen']} w={ {a: round(b, 3) for a, b in x['w'].items()} } r={x['r']} cmp={x['comparisons']} dropped={x['dropped']} held={[(h.get('item'), h.get('scope_key'), h.get('kind'), h.get('reason')) for h in x['held']]}")
                for i in x["items"]:
                    print(f"     {i['parent']}|{i['scope_key']} {i['type']} q={i['q']} a={i['a']} base={i['base_value']} → {i['value']} s={i['s']} {i['flag'] or ''}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] in ("quick", "text"):
        r_ = {"quick": quick, "text": text}[a[0]](Path(a[1]), a[2])
        if a[0] == "quick":
            print(json.dumps({"terminated": r_["terminated"], "valid": r_["valid"]}, ensure_ascii=False))
    elif len(a) >= 4 and a[0] == "joint":
        joint(Path(a[1]), a[2], int(a[3]), int(a[4]) if len(a) > 4 else 4)
    else:
        raise SystemExit(__doc__)
