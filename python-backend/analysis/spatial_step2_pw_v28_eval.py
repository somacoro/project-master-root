"""pw-dev-v28 V28-7: 共通初発の希望の一覧の固定（evalfix）と、保存した対話からの独立評価（evaluate）。研究 API を使わない。評価の結果は支援側・本人役へ戻さない。

  evalfix  --unit pilot|main  … 一覧がなければ、初発の公開発話だけを表示して終わる（方式の結果・I′・記録・採点は開かない）。一覧があれば、形を検査してハッシュを固定する
  evaluate --unit pilot|main  … 固定した一覧がある時だけ動く。全ての予定枠を分母に残す
評価の本体（evaluate_run28）は、無送信の通し・予備・本比較に同じ関数を使う。
"""
import json
import lzma
import os
import pickle
import shutil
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
import spatial_step2_pw_v20_dlg as DLG  # noqa: E402  読むだけ
import spatial_step2_pw_v22_trace as TR  # noqa: E402  読むだけ（参照候補集合・段の切り分け）
import spatial_step2_pw_v28 as M  # noqa: E402
import spatial_step2_pw_v28_sim as SM  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w14.keys14 import state_key  # noqa: E402
from plaza_backend.consensus_w19 import evaluate19 as E19  # noqa: E402
from plaza_backend.consensus_w21 import accept21 as A21  # noqa: E402
from plaza_backend.consensus_w22 import evaluate22 as EV22  # noqa: E402
from plaza_backend.consensus_w23 import link23 as LK  # noqa: E402
from plaza_backend.consensus_w24 import evaluate24 as EV  # noqa: E402
from plaza_backend.consensus_w24 import match24 as MT  # noqa: E402
from plaza_backend.consensus_w25 import evaluate25 as E25  # noqa: E402
from plaza_backend.consensus_w25 import match25 as MT25  # noqa: E402
from plaza_backend.consensus_w26 import evaluate26 as E26  # noqa: E402
from plaza_backend.consensus_w26 import paving26 as PV  # noqa: E402
from plaza_backend.consensus_w28 import evaluate28 as E28  # noqa: E402
from plaza_backend.consensus_w28 import match28 as MT28  # noqa: E402

V, PERSONS, EN, CF, FC = M.V, SM.PERSONS, SM.EN, TR.CF, TR.FC
MAX_EDITS = 2
REF22 = M.OUT22 / "protocol/evaluator_only/eval_reference_v22.json"
OK_ENDS = ("all_explicit_accept", "consecutive_no_layout_attempts", "max_proposals_after_final_reaction")
wishes_path = lambda unit: M.EVAL_PROT / f"opening_wishes_{unit}_v28.json"  # noqa: E731
fixed_path = lambda unit: M.PROT / f"opening_wishes_{unit}_fixed_v28.json"  # noqa: E731
LATER = M.EVAL_PROT / "later_readings_v28.json"                                # 初発の後の発話の読み（語の規則の読み違いだけを人の読みで直す。理由を書く）


def groups_of(plan):
    return {d: SM.SCENES[d.split("_")[0]] for d, _ in plan}


# ==================================================================================== 初発の一覧
def openings(run_dir, plan):
    """初発の公開発話だけを読む。戻り値: {(対話, 人物): 文}。両方式で同じ文かも確かめる。"""
    out, diff = {}, []
    for d, ms in plan:
        for m in ms:
            p = Path(run_dir) / "states" / f"{d}_{m}_state.json"
            if not p.exists():
                continue
            for u in SM.state_of(run_dir, d, m)["utterances"]:
                if LK.rn(u["round"]) == 0 and u.get("text"):
                    if out.setdefault((d, u["person"]), u["text"]) != u["text"]:
                        diff.append([d, u["person"]])
    if diff:
        raise RuntimeError(f"初発の公開発話が方式の間で違う: {diff}")
    return out


def cmd_evalfix(a):
    import spatial_step2_pw_v28_real as RE
    unit = a.unit or "pilot"
    ops = openings(RE.real_dir(unit), RE.PLANS[unit])
    p = wishes_path(unit)
    if not p.exists():
        print("一覧がない。初発の公開発話だけを表示する（結果は表示しない）")
        for (d, q), t in ops.items():
            print(json.dumps({"dialogue": d, "person": q, "group": groups_of(RE.PLANS[unit])[d][PERSONS.index(q)], "text": t}, ensure_ascii=False))
        return
    E, lst = EN.env21("CS2"), V.load(p)
    bad = E28.list_problems28(lst, ops, {x["key"] for x in E["vocab15"]["available_items"]}, E["scopes"])
    if bad:
        raise SystemExit("一覧の形が合わない: " + json.dumps(bad[:10], ensure_ascii=False))
    s = V.file_sha(p)
    if fixed_path(unit).exists():
        if V.load(fixed_path(unit))["sha256"] != s:
            raise SystemExit("固定した後に一覧が変わっている")
        print("固定済み（変更なし）")
        return
    evaluated = (M.RUN28 / ("v5" if unit == "pilot" else "v7") / f"{unit}_eval.json").exists()
    V.jdump(fixed_path(unit), {"kind": "opening_wishes_fixed", "unit": unit, "fixed_at": M.now(), "path": M.rel_root(p), "sha256": s, "n_wishes": len(lst["wishes"]), "n_by_dialogue_person": {f"{d}|{q}": sum(1 for w in lst["wishes"] if (w["dialogue"], w["person"]) == (d, q)) for d, q in ops},
                               "openings_sha256": {f"{d}|{q}": SM.sha(t) for (d, q), t in ops.items()}, "evaluated_before_fixing": evaluated, "seen_when_fixed": lst["seen_when_written"], "note": "方式の結果・解釈の応答・記録・採点を開く前に固定した。書き手は Claude（AI）で、第三者の注釈ではない"})
    print(json.dumps({"fixed": M.rel_root(fixed_path(unit)), "n": len(lst["wishes"]), "sha256": s[:16]}, ensure_ascii=False))


# ==================================================================================== 参照候補集合（同じ基準案と名指しの計算を使い回す。保存は一時領域）
def reference_cached(need, procs, tmp, cs="CS2"):
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    name = lambda k, items: SM.sha(json.dumps([k, sorted(map(str, items))], ensure_ascii=False))[:24]  # noqa: E731
    out, todo = {}, []
    for k, v in need.items():
        p = tmp / f"{name(k, v[3])}.refpkl"
        if p.exists():
            with open(p, "rb") as f:
                out[k] = pickle.load(f)                                       # この評価が自分で作った一時ファイル
        else:
            todo.append((k, v, p))
    n = max(1, procs)
    for i in range(0, len(todo), n):                                          # 記憶域を抑えるため、同時に動かす分だけまとめて作り、終わるごとに残す
        part = todo[i:i + n]
        res = TR.reference_sets([(k, cs, v[0], v[1], v[2], sorted(v[3], key=str)) for k, v, _ in part], procs, tmp)
        for k, _, p in part:
            q = p.with_suffix(".tmp")
            with open(q, "wb") as f:
                pickle.dump(res[k], f, protocol=4)
            q.replace(p)
            out[k] = res[k]
    return out


def base_key(st_json, named):
    return MT25.set_key25(st_json, named)


def js(state):
    return state if isinstance(state, dict) else state.to_json()


# ==================================================================================== 重点の段（方式 B）と、同時に改善できる候補
def simultaneous(ref, meas_base, fps, person, k):
    """共通の参照候補の中で、重点を改善する配置と、それ以外の公開の希望（本人・他者）を求める向きと反対へ動かさない配置の数。"""
    vals = lambda it, sc: ref["values"].get(f"{it}|{sc or ''}")  # noqa: E731
    fz = fps[person]
    if not fz.get("item") or vals(fz["item"], fz.get("scope")) is None:
        return None
    vb = meas_base(fz["item"], fz.get("scope"))
    if vb is None:
        return None
    f = dict({q: fz.get(q) for q in ("item", "scope", "relation", "level19", "sufficiency_stated19")}, direction=fz.get("direction") or "+")
    pb = E19.progress19(vb, f)
    ws, skipped = [], 0
    for p, fp in fps.items():
        for w in EV.wishes23(fp, k):
            if (p, w["item"], w["scope"]) == (person, fz["item"], fz.get("scope")):
                continue
            v, b = vals(w["item"], w["scope"]), meas_base(w["item"], w["scope"])
            if v is None or b is None:
                skipped += 1
                continue
            ws.append((p, -1 if w["direction"] == "-" else 1, v, b))
    n = {"improving": set(), "no_loss_own": set(), "no_loss_all": set()}
    vf = vals(fz["item"], fz.get("scope"))
    for i, ph in enumerate(ref["physical"]):
        if vf[i] is None or E19.progress19(vf[i], f) <= pb + 1e-9:
            continue
        n["improving"].add(ph)
        loss = [p for p, s, v, b in ws if v[i] is None or s * (v[i] - b) < -1e-9]
        if person not in loss:
            n["no_loss_own"].add(ph)
        if not loss:
            n["no_loss_all"].add(ph)
    return {"n_layouts": len(set(ref["physical"])), **{f"n_{q}": len(v) for q, v in n.items()}, "n_other_wishes": len(ws), "n_wishes_not_measured": skipped}


def chain_row(st, nid, person, pt, tab, same, method):
    """重点が分かる（人物, 時点）の、表明 → 抽出 → 記録 → 重み → 順位 → 選択。"""
    fz = pt["focus"]
    out = {"stated": True, "selected_change": pt.get("own_change"), "presented": pt["presented"]}
    if method != "B":
        return dict(out, extracted="対象外", recorded="対象外", weighted="対象外", ranked="対象外")
    tr, basis, item = (st.get("support_trace") or {}).get(nid) or {}, fz.get("basis") or [], fz["item"]
    pref, wish = [], []
    for uid in basis:
        raw = (st["iprime"].get(uid) or {}).get("raw")
        for e in json.loads(raw)["evidence"] if raw else []:
            cp = e.get("comparison") if isinstance(e.get("comparison"), dict) else {}
            if cp.get("preferred") == item:
                pref.append([uid, e.get("evidence_id"), cp.get("over"), e.get("persistence")])
            elif e.get("item") == item:
                wish.append([uid, e.get("evidence_id"), e.get("type")])
    w = ((tr.get("weights") or {}).get("B") or {}).get(person) or {}
    ex = [r for r in (tr.get("records_export") or {}).get(person) or [] if set(basis) & set((r.get("utterance_ids") or []) + [r.get("utterance_id")])]
    out.update(extracted={"priority_on_focus": pref, "wish_on_focus": wish, "ok": bool(pref)}, recorded={"n_records_from_basis": len(ex), "kinds": dict(Counter(str(r.get("kind")) for r in ex)), "ok": bool(ex)},
               weighted={"weights": w, "focus_weight": w.get(item), "equal": 1 / len(w) if w else None, "is_largest": bool(w) and item in w and w[item] >= max(w.values()) - 1e-9 and (len(w) == 1 or w[item] > min(w.values()) + 1e-9)})
    if tab is None or same is None:
        return dict(out, ranked={"status": "照合不能"})
    vals = dict(zip(same["ids"], same["values"][f"{item}|{fz['scope'] or ''}"]))
    if pt.get("value_base") is None:
        return dict(out, ranked={"status": "測定不能"})
    pb, rows, ch = E19.progress19(pt["value_base"], fz), tab["rows"], tab["chosen"]
    imp = [c for c in rows if rows[c][0] == 0 and vals.get(c) is not None and E19.progress19(vals[c], fz) > pb + 1e-9]
    best = min(imp, key=lambda c: rows[c][4]) if imp else None
    t28 = tab["table28"]
    return dict(out, ranked={"status": "改善候補なし" if not imp else "計算済み", "n_improving": len(imp), "best_improving_rank": rows[best][4] if best else None, "chosen_rank": rows[ch][4], "chosen_improves": ch in imp, "chosen_rule1": t28["chosen_rule1"], "rule1_choice_improves": t28["chosen_rule1"] in imp,
                             "rule2_changed_choice": t28["chosen_rule1"] != ch})


# ==================================================================================== 採点の照合（記録の場所で測る。PH28-6）
CHECK_N, CHECK_TOP = 6000, 1500                                                # 候補がこれより多い時は、選ばれた候補・上位・全ての満足度の値の代表・等間隔の抜き取り


def _op_of(x, slots):
    """保存した操作の文字列 → 適用の形。置き場の座標は、公開の置き場の一覧から入れる。"""
    q = x.split("|")
    at = lambda i: {"slot": i, **{k: slots[i][k] for k in ("x", "z", "yaw_deg") if k in slots[i]}}  # noqa: E731
    if q[0] == "add_object":
        return dict({"op": q[0], "type": q[1], "id": q[3]}, **at(q[2]))
    if q[0] == "move_object":
        return dict({"op": q[0], "id": q[2]}, **at(q[1]))
    return {"op": q[0], "id": q[1]} if q[0] == "remove_object" else {"op": q[0], "id": q[1], "variant": q[2]}


def scope_label(E, item, key):
    """記録の範囲の鍵 → 評価側の測り方の範囲。(測れるか, 範囲)。芝生の用途の範囲は、評価側では中央の芝生の領域と同じ。"""
    if key == "site":
        return True, None
    if key == "use:R_lawn_c" and item == "lawn_area":
        return True, "中央"
    lb = key.split(":", 1)[1] if key.startswith("geo:") else None
    return (lb in E["scopes"], lb)


def check_worker(args):
    """候補を、基準案と操作から作り直し、物理配置が表と同じかを見てから、評価側の測り方で測る。"""
    base, part, keys = args
    E = EN.env21("CS2")
    Mz, out, slots = E["measurer"], [], {x["id"]: x for x in E["sc"].spec["slots"]}
    Mz.cache = False
    for cid, ops, phys in part:
        st, why = MT.reapply24(E["sc"], base, sorted((_op_of(x, slots) for x in ops), key=lambda o: o["op"] != "remove_object"))      # 撤去を先に適用する（支援側は 2 件を同時に適用する。順に適用すると、途中で本数の上限に当たる）
        if st is None or MT.short(MT.physical24(js(st))) != phys:
            out.append((cid, False, None))
            continue
        q = CF.strip_variants(js(st))
        out.append((cid, True, [Mz.value(q, it, sc) for it, sc in keys]))
    return out


def scoring28(E, base, tab, records, public_by_item, utility_ok, head_ok, pool, procs):
    """満足度が、記録に書かれた場所の量だけで決まっているか。場所は記録から取り、量は評価側が測る。記録の場所を評価側が測れない項目は『照合できない』（一致にも不一致にも数えない）。
    場所の読みが発話に合うかは、ここでは見ない（読み合わせで見る）。public_by_item: 評価側が発話から読んだ場所での対応（場所が違えば対応しないので、参考として残す）。"""
    rows, need, plan = tab["rows"], [], {}
    for i, p in enumerate(PERSONS):
        for j, it in enumerate(tab["items"][p]):
            ks = sorted({r["scope_key"] for r in records.get(p) or [] if r.get("type") == "wish" and r.get("item") == it and r.get("status") == "active"})
            lb = [scope_label(E, it, k) for k in ks]
            plan[f"{p}|{it}"] = {"i": i, "j": j, "record_scopes": ks, "ok": bool(ks) and all(a for a, _ in lb), "keys": [(it, b) for a, b in lb if a]}
            need += [k for k in plan[f"{p}|{it}"]["keys"] if k not in need]
    order = sorted(rows, key=lambda c: rows[c][4])
    pick = list(order)
    if len(order) > CHECK_N:
        rep = {}
        for c in order:
            for i in range(len(PERSONS)):
                for j, v in enumerate(rows[c][5 + len(PERSONS) + i]):
                    rep.setdefault((i, j, round(v, 6)), c)
        rest = order[CHECK_TOP:]
        pick = list(dict.fromkeys([tab["chosen"]] + order[:CHECK_TOP] + sorted(set(rep.values())) + rest[::max(1, len(rest) // (CHECK_N - CHECK_TOP))]))
    ex = tab["table28"]["extra"]
    jobs = [(c, ex[c][7], tab["phys"][c]) for c in pick]
    n = max(1, len(jobs) // (procs * 4) + 1)
    got = {c: (ok, dict(zip(need, v)) if ok else None) for part in pool.imap_unordered(check_worker, [(js(base), jobs[a:a + n], need) for a in range(0, len(jobs), n)]) for c, ok, v in part}
    bad = [c for c, (ok, _) in got.items() if not ok]
    items = {}
    for k, x in plan.items():
        r = {"record_scopes": x["record_scopes"], "public_scope_result": public_by_item.get(k)}
        g = {}
        for c, (ok, v) in got.items():
            t = tuple(None if v[z] is None else round(v[z], 6) for z in x["keys"]) if ok else None
            if t is not None and None not in t:
                g.setdefault(t, []).append(rows[c][5 + len(PERSONS) + x["i"]][x["j"]])
        spread = max((max(q) - min(q) for q in g.values()), default=None)
        r.update(n_distinct_values=len(g), n_distinct_satisfaction=len({round(z, 6) for q in g.values() for z in q}), max_spread=None if spread is None else round(spread, 6))
        r["status"] = MT.UV if not x["ok"] or spread is None else MT.OK if spread <= 1e-5 else MT.NG
        if r["status"] == MT.UV:
            r["why"] = "記録の場所を、評価側の測り方で測れない"
        items[k] = r
    ss = [r["status"] for r in items.values()]
    st = MT.NG if bad or utility_ok is False or head_ok is False or MT.NG in ss else MT.UV if MT.UV in ss else MT.OK if ss else MT.NA
    return {"status": st, "n_rows": len(rows), "n_checked": len(got), "n_physical_mismatch": len(bad), "utility_is_weighted_sum": utility_ok, "chosen_is_head_by_rank": head_ok, "items": items}


def applied28(sc, base, prop, tab, first):
    """適用の照合で、操作を並んだ順に当てると不一致になり、かつ追加と撤去の両方を含む案だけを、撤去を先に当てて照合し直す（PH28-10）。支援側は 1 案の操作を同時に適用するので、並んだ順では途中で本数の上限に当たることがある。
    見る項目は match24 と同じで、緩めない。元の結果は as_listed に残す。"""
    ops = prop.get("ops") or (tab or {}).get("chosen_ops")
    kinds = {("remove" if o["op"] == "remove_object" else "add") for o in ops or [] if o["op"] in ("remove_object", "add_object")}
    if first["status"] != MT.NG or kinds != {"remove", "add"} or prop.get("state") is None:
        return first
    head, sp = (lambda xs: sorted(xs, key=lambda o: o["op"] != "remove_object")), MT.physical24(prop["state"])
    same = lambda xs: (lambda st: st is not None and MT.physical24(js(st)) == sp)(MT.reapply24(sc, js(base), head(xs))[0])  # noqa: E731
    c = dict(first.get("checks") or {}, reapplied_equals_saved_layout=same(ops))
    if tab is not None:
        c["scored_ops_reapplied_equal_saved_layout"] = same(tab["chosen_ops"])
    ok = all(c.values()) and first.get("in_reference_set") is not False
    return dict(first, status=MT.OK if ok else MT.NG, checks=c, order="撤去を先に適用", as_listed={q: first.get(q) for q in ("status", "checks", "why")})


# ==================================================================================== 評価の本体
def evaluate_run28(run_dir, plan, wishes, procs, tmp, readings=None, with_refs=True, only_refs=False):
    """plan: [(対話, [方式, …])]。wishes: 固定した初発の希望の一覧（なければ初発の表は作らない）。戻り値: (結果, 参考項目の詳細（評価側だけに保存する）)。"""
    run_dir, t0, tmp = Path(run_dir), time.time(), Path(tmp)
    E, groups = EN.env21("CS2"), groups_of(plan)
    Mz, cache, fcache, pcache = E["measurer"], {}, {}, {}
    s0, quant = js(E["st0"]), SM.Q25.quantities25(EN.quantities21(E), E["measurer"])

    def meas(state, item, scope):
        if state is None:
            return None
        k = (state_key(SW.State.from_json(js(state))), item, scope)
        if k not in cache:
            cache[k] = Mz.value(CF.strip_variants(js(state)), item, scope)
        return cache[k]

    def facts(state):
        k = state_key(SW.State.from_json(js(state)))
        if k not in fcache:
            fcache[k], pcache[k] = E25.facts25(js(state), E["scopes"]), PV.measure(E["sc"], js(state), routes=False)
        return fcache[k], pcache[k]
    sts = {(d, m): SM.state_of(run_dir, d, m) for d, ms in plan for m in ms if (run_dir / "states" / f"{d}_{m}_state.json").exists()}
    items22 = V.load(REF22)["groups"]
    todo, need = [], {}
    for (d, m), s in sts.items():
        props = {p["proposal_id"]: p for p in s["proposals"]}
        for i, at in enumerate(s["attempt_log"]):
            k = LK.rn(at["round"])
            eb = MT.expected_base24(s, i)
            base = s0 if eb == "P000" else props[eb]["state"]
            fps = {p: EV.focus23(s["utterances"], p, k, [x for x in s["attempt_log"] if LK.rn(x["round"]) < k]) for p in PERSONS}
            named = EV22.named_public22(s["utterances"], eb, base, k)
            key = base_key(base, named)
            n = need.setdefault(key, [base, eb, named, set()])
            n[3] |= {(fp["item"], fp.get("scope")) for fp in fps.values() if fp.get("item")} | {(w["item"], w.get("scope")) for fp in fps.values() for w in EV.wishes23(fp, k)}
            todo.append((d, m, i, k, at, fps, named, key, base, eb))
    refs = reference_cached(need, procs, tmp / "refs") if need and with_refs else {}
    if only_refs:                                                              # 終わった対話の参照候補だけを先に作る（結果は表示しない）
        return len(refs), None
    from multiprocessing import Pool
    pool = Pool(procs) if with_refs and any(m == "B" for _, m in sts) else None
    out = {"reference_sec": round(time.time() - t0, 1), "with_reference": with_refs, "reference_sets": {k: {q: r[q] for q in ("n", "set_hash", "truncated")} | {"n_physical": len(set(r["physical"])), "first_base": need[k][1], "named": need[k][2]} for k, r in refs.items()}}
    links = {x: LK.link_utterances23(s) for x, s in sts.items()}
    bodies = {(d, m): SM.persona_bodies28(run_dir, d, m) for d, m in sts}
    rows, atts, detail = [], [], {}
    for d, m, i, k, at, fps, named, key, base, eb in todo:
        s, nid, name = sts[(d, m)], at["proposal_id"], f"{d}|{m}"
        prop = next((p for p in s["proposals"] if p["proposal_id"] == nid), {})
        proposal = {"class": at["class"], "valid": at["valid"], "state": prop.get("state")}
        tab = MT28.load28(run_dir, d, "B", nid) if m == "B" else None
        rec = {"dialogue": name, "attempt": nid, "round": k, "base": eb, "class": at["class"], "valid": at["valid"], "cand_id": prop.get("cand_id"), "ops_text": prop.get("ops_text") or prop.get("public_changes"),
               "public_quantities": {q: v["value"] for q, v in (prop.get("public_quantities") or {}).items()}}
        ref = same = None
        if with_refs:
            ref = dict(refs[key], key=key, first_base=need[key][1], named=need[key][2], base_physical=MT.physical24(need[key][0]))
            mt = MT25.match_attempt25(s, i, ref, tab, E["sc"], E["st0"], PERSONS, m, bodies[(d, m)])
            ks_ = ("base_id", "reference_set", "named", "candidates", "scoring", "applied", "presented", "reaction")
            mt["applied"] = applied28(E["sc"], base, prop, tab, mt["applied"])
            if tab is not None and mt["candidates"]["status"] == MT.OK:         # 採点: 記録の場所で測り直して照合する（PH28-6）
                z = mt["scoring"]
                mt["scoring"] = scoring28(E, base, tab, ((s.get("support_trace") or {}).get(nid) or {}).get("records_export") or {}, z.get("by_item") or {}, z.get("utility_is_weighted_sum"), z.get("chosen_is_head_by_rank"), pool, procs)
            if mt["applied"].get("as_listed") or tab is not None and mt["candidates"]["status"] == MT.OK:
                ss_ = [mt[q]["status"] for q in ks_]
                mt["overall"], mt["not_matched"] = next((q for q in (MT.NG, MT.UV, MT.TR, MT.NC) if q in ss_), MT.OK), [q for q in ks_ if mt[q]["status"] == MT.NG]
            same = MT.remap_reference24(ref, tab) if tab is not None and mt["candidates"]["status"] == MT.OK else None
            ch = FC.chain_checks(s, k, {"attempt": nid, "base": eb, "class": at["class"], "n_candidates": None, "set_hash": None, "cand_ids_has_chosen": None, "chosen_cand_state_key": None}, run_dir, m)
            flag = lambda q: True if q in (MT.OK, MT.NA) else False if q == MT.NG else None  # noqa: E731
            if prop.get("state"):                                             # 旧い検査は v21 の表示の量と比べる。v28 の公開の量（舗装の表示案 A を含む）と比べ直す
                im = prop.get("image") or {}
                f_, lr = run_dir / im.get("path", "x"), im.get("layout_ref") or {}
                ch["c8"] = lr.get("state_key") == prop.get("state_key") == state_key(SW.State.from_json(prop["state"])) and lr.get("env_key") == E["env_key"] and f_.exists() and SM.sha(f_.read_bytes()) == im.get("sha256") and quant(prop["state"]) == prop.get("public_quantities")
            if m == "B":                                                      # 無発話・反応だけの巡は I′ を呼ばない（記録は残る）。呼んだ分だけを、文のある発話と比べる
                ip = {u: v for u, v in s["iprime"].items() if u.startswith(f"round{k}-")}
                called = {u: v for u, v in ip.items() if v.get("status") != "no_utterance"}
                ch["c2"] = {u["utterance_id"] for u in s["utterances"] if u["round"] == k and u.get("text")} == set(called) and all(v.get("base") == eb for v in ip.values())
                cs_, ok6 = ((s.get("support_trace") or {}).get(nid) or {}).get("candidate_set") or {}, flag(mt["candidates"]["status"])
                ch["c6"] = (ok6 and cs_.get("cs") == "CS2" and cs_.get("base_id") == eb and mt["named"]["status"] == MT.OK and mt["scoring"]["status"] != MT.NG if ok6 else ok6) if at["class"] in ("proposed", "no_change") else True
            ch["c7"] = flag(mt["applied"]["status"]) if at["class"] in ("proposed", "no_change") else mt["applied"]["status"] == MT.NA
            ch["c12_base"], ch["c13_presented"], ch["c14_reaction"] = flag(mt["base_id"]["status"]), flag(mt["presented"]["status"]), flag(mt["reaction"]["status"])
            rec.update(match={q: mt[q]["status"] for q in ("base_id", "reference_set", "named", "candidates", "scoring", "applied", "presented", "reaction", )} | {"overall": mt["overall"], "not_matched": mt["not_matched"]} | ({"applied_detail": {q: mt["applied"].get(q) for q in ("order", "checks", "as_listed")}} if mt["applied"].get("as_listed") else {}), scoring_by_item=mt["scoring"].get("items") or mt["scoring"].get("by_item"), scoring_summary={q: mt["scoring"].get(q) for q in ("n_rows", "n_checked", "n_physical_mismatch", "utility_is_weighted_sum", "chosen_is_head_by_rank")}, chain=ch, reactions={p: x for p, x in (mt["reaction"].get("by_person") or {}).items()})
        if tab is not None:
            t28 = tab["table28"]
            rec["selection"] = {"chosen": tab["chosen"], "chosen_rule1": t28["chosen_rule1"], "from_table": {"rule1": MT28.first_by_rule(tab, "1"), "rule2": MT28.first_by_rule(tab, "2")}, "n_levels": len(t28["levels"]), "n_auto_not_ranked": sum(1 for z in t28["levels"] if not z["in_ranking"]), "origins": dict(Counter(z["origin"] for z in t28["levels"])),
                                "weights": tab["weights"], "unmet_of_choice": t28["extra"][tab["chosen"]][:3]}
        atts.append(rec)
        for p in PERSONS:
            pack = {"values": (lambda it, sc_, _r=ref: _r["values"][f"{it}|{sc_ or ''}"]), "physical": ref["physical"], "truncated": bool(ref["truncated"])} if ref else {"values": lambda it, sc_: [], "physical": [], "truncated": True}
            pt = EV.person_time23(meas, fps, p, base, proposal, pack, k)
            row = dict({"dialogue": name, "method": m, "attempt": nid, "round": k, "base": eb, "person": p, "group": groups[d][PERSONS.index(p)], "attempt_class": at["class"], "focus_category": fps[p].get("category"), "window": fps[p].get("window21"), "stated_round": fps[p].get("stated_round21"),
                        "priority_withdrawal_unresolved24": fps[p]["priority_withdrawal_unresolved24"], "reference_set_hash": ref["set_hash"] if ref else None, "max_edits": MAX_EDITS, "next_reaction": LK.next_reaction23(s, links[(d, m)]["history"], nid, p)}, **{q: v for q, v in pt.items() if q != "direction"})
            if pt["focus_known"] and pt.get("measurable"):
                row["chain28"] = chain_row(s, nid, p, pt, tab, same, m)
                row["simultaneous28"] = simultaneous(ref, lambda it, sc_, _b=base: meas(_b, it, sc_), fps, p, k) if ref else None
            if pt["cls"] in ("unchanged", "worsened"):
                if m != "B":
                    row["first_stage"] = {"stage": "原因不明", "why": "FH は内部の記録がない（提案の理由は見ない・推測しない）"}
                elif same is None:
                    row["first_stage"] = {"stage": "照合不能"}
                else:
                    q = tmp / "stage" / d / "tables" / f"{nid}.json.xz"
                    q.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(MT25.table_path25(run_dir, d, "B", nid), q)
                    row["first_stage"] = {z: v for z, v in TR.stage_of(d, nid, p, pt, s, same, tmp / "stage").items() if z in ("stage", "why", "weights", "n_improving_rows")}
            rows.append(row)
    if pool is not None:
        pool.close()
        pool.join()
    out["person_time"], out["attempts"] = rows, atts
    out["denominators"] = {"all": EV.denominators23(rows), **{m: EV.denominators23([r for r in rows if r["method"] == m]) for m in sorted({m for _, xs in plan for m in xs}) if any(r["method"] == m for r in rows)}}
    dl, opening, later = {}, [], []
    for d, ms in plan:
        for m in ms:
            name = f"{d}|{m}"
            s = sts.get((d, m))
            if s is None:
                dl[name] = {"status": "未実行", "completion": None}
                for w in [w for w in (wishes or {}).get("wishes", []) if w["dialogue"] == d]:
                    opening.append(dict(E28.state_rows28(w, None, None, missing="未実行"), dialogue=name, method=m))
                continue
            L, props = links[(d, m)], {p["proposal_id"]: p for p in s["proposals"]}
            comp = EV.completion23(s, PERSONS)
            seen_ids = [u["about"] for u in s["utterances"] if u.get("about")]
            final = next((a["proposal_id"] for a in reversed(s["attempt_log"]) if a["valid"] and props[a["proposal_id"]].get("state") is not None and a["proposal_id"] in seen_ids), None)      # 最終の『提示済み』の有効案
            tech = comp["technical_completion"]
            tc, rq = A21.termination_check21(s, PERSONS), EV.re_requests23(s, L)
            recs = None if m == "FH" else {u["utterance_id"]: k4(s, u["utterance_id"], LK.rn(u["round"])) for u in s["utterances"]}
            dl[name] = {"status": "技術的に完遂" if tech else "技術的に未完了", "terminated": s["terminated"], "final_presented_valid": final, "n_attempts": len(s["attempt_log"]), "attempt_classes": dict(Counter(a["class"] for a in s["attempt_log"])), "completion": comp, "termination_consistent": tc["consistent"], "seen_mismatches": L.get("seen_mismatch") or [],
                        "utterances": [{q: u.get(q) for q in ("utterance_id", "person", "round", "about", "text", "reaction_choice", "reaction_to", "output_class")} for u in s["utterances"]], "reactions": dict(Counter(str(u.get("reaction_choice") or "無回答・初発") for u in s["utterances"] if LK.rn(u["round"]) > 0)),
                        "process": EV.process23(s, L, EV.utterance_effects23(meas, s, E["st0"], L), rq, DLG.coord_candidates({"utterances": s["utterances"]}), recs), "opportunity": EV.opportunity_log23([r for r in rows if r["dialogue"] == name]) if with_refs else []}
            fs = props[final]["state"] if final else None
            miss = None if tech and fs is not None else "有効案なし" if tech else "技術的に未完了"
            for w in [w for w in (wishes or {}).get("wishes", []) if w["dialogue"] == d]:
                val = lambda st_: (None if not w.get("public") else meas(st_, w["public"][0], w["public"][1]), None if not w.get("independent") else E28.independent28(E, js(st_), w["independent"], facts(st_)[1], facts(st_)[0]))  # noqa: E731,B023
                pair = None
                if fs is not None and w["how"] in ("直接", "代理"):
                    a0, a1 = val(s0), val(fs)
                    pair = [None if a0[z] is None or a1[z] is None else (a0[z], a1[z]) for z in (0, 1)]
                r = E28.state_rows28(w, *(pair or (None, None)), missing=miss)
                r.update(dialogue=name, method=m, final=final, later_validity=(readings or {}).get("opening_status", {}).get(f"{name}|{w['id']}"))
                if miss == "技術的に未完了" and pair:
                    r["observed_midway"] = {q: v for q, v in E28.state_rows28(w, *pair).items() if q in ("state_final", "change", "by_measure")}      # 途中の観測（完遂した時の値にしない）
                opening.append(r)
            for p in PERSONS:
                if fs is not None:
                    detail[f"{name}|{p}"] = {"final": final, "group": groups[d][PERSONS.index(p)], "complete": tech, "rows": E28.reference_two28(A21.reference_eval21(type("Q", (), {"value": staticmethod(lambda st_, it, sc_: meas(st_, it, sc_))}), items22[str(groups[d][PERSONS.index(p)])], s0, fs))}
                else:
                    detail[f"{name}|{p}"] = {"final": None, "group": groups[d][PERSONS.index(p)], "complete": tech, "rows": None, "why": miss}
            later += later_rows(name, s, L, props, s0, facts, (readings or {}).get("later") or {})
            dl[name]["layout"] = {pid: dict(zip(("facts", "paving"), ({f"{a}|{b or ''}": v for (a, b), v in facts(st_)[0].items()}, facts(st_)[1]))) for pid, st_ in [("P000", s0)] + ([(final, fs)] if final else [])}
    out.update(dialogues=dl, opening_wishes=opening, later_wishes=later)
    out["opening_tally"] = {f"{x}|{p}": E28.tally28([r for r in opening if r["dialogue"] == x and r["person"] == p]) for x in dl for p in PERSONS} if wishes else None
    out["reference_tally"] = {k: ({dc: dict(Counter(r.get("change") or "測定不能・非該当" for r in v["rows"] if str(r["d_class"]) == dc)) for dc in ("D3", "D4")} if v["rows"] else {"欠測": v["why"]}) for k, v in detail.items()}
    out["sec"] = round(time.time() - t0, 1)
    return out, detail


def k4(st, uid, k):
    tr = next((st["support_trace"][a["proposal_id"]] for a in st["attempt_log"] if LK.rn(a["round"]) == k and a["proposal_id"] in (st.get("support_trace") or {})), None)
    return None if tr is None else {"records": sum(1 for q in PERSONS for x in (tr.get("records_export") or {}).get(q) or [] if uid in ((x.get("utterance_ids") or []) + [x.get("utterance_id")])),
                                    "this_turn_items": sum(1 for x in (tr.get("this_turn_timeline21") or {}).get("stated") or [] if x.get("utterance_id") == uid)}


def later_rows(name, s, L, props, s0, facts, fix):
    """初発の後の発話で具体化した希望（方式別）: 発話の時に見ていた案・直前の有効案・次の提示案での値と、本人・他者の次の反応。読みは評価側（語の規則＋登録した直し）。"""
    out, val = [], lambda i: s0 if i in (None, "P000") else props[i]["state"]  # noqa: E731
    for r in L["rows"]:
        u = next(x for x in s["utterances"] if x["utterance_id"] == r["utterance_id"])
        if LK.rn(u["round"]) == 0 or not u.get("text"):
            continue
        key = f"{name}|{u['utterance_id']}"
        read, how = (fix[key], "登録した読み") if key in fix else (E25.read25(u["text"]), "語の規則")
        nv = r["next_valid"]
        now = nv["attempt_id"] if nv["status"] == "presented" else None
        F = {k: facts(val(i))[0] for k, i in (("initial", "P000"), ("seen", u.get("about") or "P000"), ("prev", (nv.get("base") if now else u.get("about")) or "P000"))}
        if now:
            F["now"] = facts(val(now))[0]
        rx = r["reactions_to_next"]
        for w in read:
            if w["act"] in ("satisfied", "unresolved") and how == "語の規則":
                out.append({"dialogue": name, "utterance_id": u["utterance_id"], "person": u["person"], "round": r["round"], "read_by": how, **{q: w.get(q) for q in ("item", "scope", "act", "span")}, "result": "希望として数えない" if w["act"] == "satisfied" else "読めない（未確定）"})
                continue
            act, k = E26.act26(w["act"], w.get("span")), (w["item"], w.get("scope"))
            if act in ("withdraw", "withdraw_priority"):
                res, vs = {"result": "撤回・訂正（分母を変えない）", "change": None}, None
            elif k not in F["seen"]:
                res, vs = {"result": "測定不能", "change": None}, None
            else:
                vs = {q: F[q][k] if q in F else None for q in ("initial", "seen", "prev", "now")}
                res = E26.outcome26(vs, act)
            q = w.get("quantity")
            met = E25.quantity_met25(q, w["item"], vs["prev"], vs["now"]) if q and q.get("kind") and vs and vs["now"] is not None else None
            out.append({"dialogue": name, "utterance_id": u["utterance_id"], "person": u["person"], "round": r["round"], "read_by": how, "item": w["item"], "scope": w.get("scope"), "act": act, "span": w.get("span"), "quantity": q, "quantity_met_next": met, "seen": u.get("about") or "P000", "next": now, "values": vs, **res,
                        "own_next_reaction": None if rx is None else (rx["own"].get("first") or {}).get("choice"), "others_next_reaction": None if rx is None else {p: (v.get("first") or {}).get("choice") for p, v in rx["others"].items()}})
    return out


def cost_time(run_dir, plan):
    """対話ごとの費用・使用量・時間（精算した試行だけ。留保は別の欄）。"""
    d = Path(run_dir)
    j, rp = SM.rows(d / "ledgers/journal.jsonl"), SM.rows(d / "ledgers/responses.jsonl")
    out = {}
    for r in j:
        k = f"{r.get('dialogue')}|{r.get('method')}"
        x = out.setdefault(k, {"n_sent": 0, "settled_usd": 0.0, "by_role": {}, "invalid_or_empty": 0, "billing_unknown": 0})
        if r.get("status") == "send_begin":
            x["n_sent"] += 1
        if r.get("settled_usd") is not None and r.get("status") == "settled":
            x["settled_usd"] = round(x["settled_usd"] + float(r["settled_usd"]), 8)
            z = x["by_role"].setdefault(r.get("role"), {"n": 0, "usd": 0.0})
            z["n"], z["usd"] = z["n"] + 1, round(z["usd"] + float(r["settled_usd"]), 8)
        x["invalid_or_empty"] += r.get("status") in ("invalid_output", "no_output")
        x["billing_unknown"] += r.get("status") == "billing_unknown"
    us = Counter()
    for r in rp:
        u = r.get("usage") or (r.get("response") or {}).get("usage") or {}
        us["prompt_tokens"] += u.get("prompt_tokens") or 0
        us["completion_tokens"] += u.get("completion_tokens") or 0
        us["cached_tokens"] += ((u.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0
        us["reasoning_tokens"] += ((u.get("completion_tokens_details") or {}).get("reasoning_tokens")) or 0
    return {"by_dialogue": {k: v for k, v in out.items() if v["n_sent"]}, "usage_total": dict(us), "settled_total_usd": round(sum(v["settled_usd"] for v in out.values()), 8)}


def judge(ev, plan):
    """評価そのものの確認（方式の良し悪しではない）。"""
    dn, rw = ev["denominators"]["all"], ev["person_time"]
    names = [f"{d}|{m}" for d, ms in plan for m in ms]
    return {"Q1 予定した全ての枠が表に残る": set(ev["dialogues"]) == set(names), "Q2 全ての（人物, 時点）に区分が 1 つ付き、分母の合計が合う": len(rw) == 2 * len(ev["attempts"]) and dn["all"] == len(rw) == sum(dn["by_class"].values()) and all(r["cls"] in EV22.CLASSES22 for r in rw),
            "Q3 終了の再計算が記録と一致し、見ていた案の記録と提示の履歴が一致する": all(x["status"] == "未実行" or (x["termination_consistent"] and not x["seen_mismatches"]) for x in ev["dialogues"].values()),
            "Q4 段のつながりに不一致がない": all(v is not False for a in ev["attempts"] for v in (a.get("chain") or {}).values()), "Q5 参照候補・採点・適用・提示の照合に不一致がない": all((a.get("match") or {}).get("overall") != MT.NG for a in ev["attempts"]),
            "Q6 採点表から計算し直した選択が記録と同じ": all(a["selection"]["from_table"] == {"rule1": a["selection"]["chosen_rule1"], "rule2": a["selection"]["chosen"]} for a in ev["attempts"] if "selection" in a)}


def next_free(p):
    """既にある結果は上書きせず、rerunN にする。"""
    n, q = 0, Path(p)
    while q.exists():
        n += 1
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
    return q


def cmd_refs(a):
    """本比較の実行中に、終わった対話の参照候補だけを先に作る（評価の結果は計算も表示もしない）。"""
    import spatial_step2_pw_v28_real as RE
    unit = a.unit or "main"
    d = RE.real_dir(unit)
    plan = [(x, [m]) for x, ms in RE.PLANS[unit] for m in ms if ((SM.state_of(d, x, m) or {}).get("terminated"))] if d.exists() else []
    n = evaluate_run28(d, plan, None, a.procs, M.TMP / f"eval_{unit}", only_refs=True)[0] if plan else 0
    print(json.dumps({"finished_dialogues": len(plan), "reference_sets": n}))


def cmd_evaluate(a):
    import spatial_step2_pw_v28_real as RE
    unit = a.unit or "main"
    lst = V.load(wishes_path(unit))
    if V.load(fixed_path(unit))["sha256"] != V.file_sha(wishes_path(unit)):
        raise SystemExit("固定した一覧と違う")
    plan = RE.PLANS[unit]
    ev, det = evaluate_run28(RE.real_dir(unit), plan, lst, a.procs, M.TMP / f"eval_{unit}", V.load(LATER) if LATER.exists() else None)
    ev["cost_time"], ck = cost_time(RE.real_dir(unit), plan), judge(ev, plan)
    if unit == "pilot":                                                      # 予備の評価は、移行判定（V28-5）の材料として保存する
        M.EVAL_DIR.mkdir(parents=True, exist_ok=True)
        M.check_normal(json.dumps(ev, ensure_ascii=False, default=str), "pilot_eval", "pilot_eval.json")
        V.jdump(next_free(M.RUN28 / "v5" / "pilot_eval.json"), dict({"checks": ck, "evaluator_version": E28.EVALUATE28_VERSION, "at": M.now()}, **json.loads(json.dumps(ev, ensure_ascii=False, default=str))))
        V.jdump(next_free(M.EVAL_DIR / "pilot_reference_items.json"), json.loads(json.dumps(det, ensure_ascii=False, default=str)))
        M.show(ck)
        return
    files = M.FILES + (__file__, RE.__file__, SM.__file__, E28.__file__)
    with M.Unit("V28-7_eval", files=files, impl_files=("python-backend/analysis/spatial_step2_pw_v28_eval.py", "python-backend/plaza_backend/consensus_w28/evaluate28.py"), implemented="初発の希望の一覧・初期と最終の達成状態・人物別の参考項目・重点の段・照合") as u:
        u.criteria = ck
        u.save("v7/main_eval.json", M.head("V28-7_eval", "main_independent_evaluation", files, criteria=dict(ck), **ev))
        u.save_eval("main_reference_items.json", det)
        u.findings = [f"{k}: {v['status']}（終了 {(v.get('terminated') or {}).get('reason')}、試行 {v.get('n_attempts')}）" for k, v in ev["dialogues"].items()]
        u.unverified = ["第三者の注釈", "方式の優劣・頻度の一般化"]
    M.show(ck)


COMMANDS = {"evalfix": cmd_evalfix, "evaluate": cmd_evaluate, "refs": cmd_refs}
