"""独立評価の参照候補集合と、実際の試行（調べた候補・候補別の採点・適用した配置）の照合（pw-match-v24、開発版・未採用。評価側だけで使う）。

v23 までの問題: 候補 ID は『次の案の番号_順番』なので、配置のない試行・変更なしの試行の後では、参照（基準案の番号＋1）と実際（試行の番号）で番号が違う。ID で突き合わせると、同じ候補でも『候補不足』『対応なし』と読めた。
v24 は ID を対応に使わない（違いは参考として記録する）。次を、それぞれ別の入力から求めて比べる。
  基準案       試行の記録から求め直した最新の有効案 ⇔ 記録した基準・採点の時の基準・その物理配置
  名指しの ID  公開発話から求め直した集合 ⇔ 支援処理が使った集合（どちらも基準案の配置にある物体だけ）
  候補の集合   参照（公開環境から列挙し直したもの）の物理配置の多重集合 ⇔ 採点表の候補の物理配置の多重集合
  候補別の採点 採点表の満足度が、参照側で測った物理量の関数になっているか（行の取り違えがあれば、同じ物理量に違う満足度が付く）・効用＝重み×満足度の和・選ばれた候補が記録した順位の先頭か
  適用の結果   基準案の配置に、記録した操作を評価側で適用し直した配置 ⇔ 保存した案の配置 ⇔ 採点表の選ばれた候補の物理配置。参照の集合に含まれるか
選ばれた案の欄を写した値どうしの一致は、根拠にしない。
状態: match（一致）・mismatch（不一致）・unverifiable（照合に要る記録がない）・truncated（探索打切り。集合の全体は比べられない）・no_candidates（候補なし）・not_applicable（この試行・方式には当てはまらない）
"""
import json
from collections import Counter, defaultdict

from ..consensus_w import candidates as CA
from ..consensus_w import scene_w as SW
from ..consensus_w14.keys14 import state_key
from ..consensus_w22 import evaluate22 as EV22
from . import MATCH24_VERSION

NA, OK, NG, UV, TR, NC = "not_applicable", "match", "mismatch", "unverifiable", "truncated", "no_candidates"
STATUS24 = {OK: "一致", NG: "不一致", UV: "照合不能", TR: "探索打切り", NC: "候補なし", NA: "当てはまらない"}
rn = lambda x: int(str(x).replace("round", ""))  # noqa: E731
short = lambda k: str(k)[:16]  # noqa: E731


def _st(state_json):
    return state_json if isinstance(state_json, SW.State) else SW.State.from_json(state_json)


def physical24(state_json):
    return CA.physical_key(_st(state_json))


def expected_base24(st, i):
    """i 番目の試行の基準案: それより前の試行のうち、提示された有効な配置のある最後の案（記録の base の欄は読まない）。"""
    props = {p["proposal_id"]: p for p in st["proposals"]}
    for a in reversed(st["attempt_log"][:i]):
        p = props.get(a["proposal_id"]) or {}
        if a.get("valid") and p.get("state") is not None:
            return a["proposal_id"]
    return "P000"


def reapply24(sc, base_json, ops):
    """基準案の配置に操作を適用し直す（支援処理・FH の適用の関数は使わない）。戻り値: (配置 or None, 理由)。"""
    st, log = SW.apply_edits(sc, _st(base_json), json.loads(json.dumps(ops or [])))
    bad = [x for x in log if x.get("result") != "applied"]
    if bad:
        return None, f"rejected:{bad[0].get('reason')}"
    return st, None


def pair_ids24(ref, table):
    """参照の候補 → 採点表の候補 ID（同じ物理配置どうし。同じ物理配置が複数ある時は、並びの順に対にする）。戻り値: (対応した ID の一覧（なければ None）, 余った採点表の ID の数)。"""
    by = defaultdict(list)
    for cid in table["order"]:
        by[table["phys"][cid]].append(cid)
    out = []
    for p in ref["physical"]:
        q = by.get(short(p))
        out.append(q.pop(0) if q else None)
    return out, sum(len(v) for v in by.values())


def remap_reference24(ref, table):
    """参照の候補 ID を、物理配置で対応づけた実際の ID に替えた写し。集合が一致しない時は None（推測で対応させない）。"""
    if table is None or not table.get("phys"):
        return None
    ids, rest = pair_ids24(ref, table)
    return None if rest or any(x is None for x in ids) else dict(ref, ids=ids)


def scoring24(ref, table, persons):
    """候補別の採点と、参照側で測った物理量の対応。"""
    out = {"status": UV, "items": {}, "utility_is_weighted_sum": None, "chosen_is_head_by_rank": None}
    rows, ids = table["rows"], pair_ids24(ref, table)[0]
    bad_u = 0
    for cid, q in rows.items():
        for i, p in enumerate(persons):
            w = table["weights"].get(p) or {}
            its = table["items"][p]
            if its and w and abs(sum(w[t] * s for t, s in zip(its, q[7 + i])) - q[5 + i]) > 2e-5 * max(1, len(its)):
                bad_u += 1
    out["utility_is_weighted_sum"], out["n_utility_bad"] = bad_u == 0, bad_u
    head = min(rows, key=lambda c: rows[c][4])
    out["chosen_is_head_by_rank"] = table["chosen"] == head and all(tuple(rows[head][:4]) <= tuple(q[:4]) for q in rows.values())
    # 項目ごとに、公開の希望から測った範囲（全体・場所つき）のどれか一つ、または全範囲の組の、関数になっているか（どの範囲の量から満足度が作られたかは記録の側の情報なので、推測しない）
    cols = {k: [None if v is None else round(v, 6) for v in vals] for k, vals in ref["values"].items()}
    st = {}
    for i, p in enumerate(persons):
        for j, item in enumerate(table["items"][p]):
            keys, best = [k for k in cols if k.split("|")[0] == item], None
            for ks in [[k] for k in keys] + ([keys] if len(keys) > 1 else []):
                g = defaultdict(list)
                for n, cid in enumerate(ids):
                    v = tuple(cols[k][n] for k in ks)
                    if cid is not None and cid in rows and None not in v:
                        g[v].append(rows[cid][7 + i][j])
                if not g:
                    continue
                spread = max(max(x) - min(x) for x in g.values())
                q = {"status": OK if spread <= 1e-5 else NG, "measured": ks, "n_distinct_values": len(g), "n_distinct_satisfaction": len({round(x, 6) for v in g.values() for x in v}), "max_spread_of_satisfaction_at_same_value": round(spread, 6)}
                if best is None or (best["status"] == NG and q["status"] == OK):
                    best = q
            out["items"][f"{p}|{item}"] = best or {"status": UV, "why": "公開の希望からこの項目の量を測っていない"}
            st[f"{p}|{item}"] = out["items"][f"{p}|{item}"]["status"]
    out["by_item"] = st
    if out["utility_is_weighted_sum"] is False or out["chosen_is_head_by_rank"] is False or NG in st.values():
        out["status"] = NG
    else:
        out["status"] = UV if UV in st.values() else OK if st else NA
    return out


def match_attempt24(st, i, ref, table, sc, initial_state, persons, method):
    """i 番目の試行の照合。table: 採点表（方式 B。items・weights・rows・chosen・phys・order・base_id・base_physical・named・chosen_ops・n・truncated）or None。"""
    a = st["attempt_log"][i]
    nid, props = a["proposal_id"], {p["proposal_id"]: p for p in st["proposals"]}
    prop, tr = props.get(nid) or {}, (st.get("support_trace") or {}).get(nid) or {}
    out = {"version": MATCH24_VERSION, "attempt": nid, "class": a["class"], "note": {}}
    # 基準案
    eb = expected_base24(st, i)
    base = initial_state if eb == "P000" else props[eb]["state"]
    bp = physical24(base)
    chk = {"attempt_log": a.get("base") == eb, "utterances_about": all((u.get("about") or "P000") == eb for u in st["utterances"] if rn(u["round"]) == rn(a["round"])),
           "reference": ref.get("base") == eb and short(ref.get("base_physical")) == short(bp)}
    if prop.get("base_proposal_id") is not None:
        chk["proposal"] = prop["base_proposal_id"] == eb
    if table is not None:
        chk["scoring_table"] = table.get("base_id") == eb and short(table.get("base_physical")) == short(bp)
    out["base"] = {"status": OK if all(chk.values()) else NG, "expected": eb, "checks": chk}
    # 名指し
    nm = EV22.named_public22(st["utterances"], eb, base if isinstance(base, dict) else base.to_json(), rn(a["round"]))
    if method != "B":
        out["named"] = {"status": NA, "public": nm}
    elif table is None:                                                  # 候補がない試行には採点表もない。照合不能とは分ける
        out["named"] = {"status": NC if a["class"] == "no_candidates" else UV, "public": nm}
    else:
        ids = {o["id"] for o in (base if isinstance(base, dict) else base.to_json())["objects"]}
        used = sorted(x for x in table.get("named") or [] if x in ids)
        out["named"] = {"status": OK if used == nm == sorted(ref.get("named") or []) else NG, "public": nm, "used_by_support": used, "used_by_reference": sorted(ref.get("named") or [])}
    # 候補の集合
    n_sup = (tr.get("candidates") or {}).get("n")
    if method != "B":
        out["candidates"] = {"status": NA, "n_reference": ref["n"]}
    elif ref.get("truncated") or (tr.get("candidates") or {}).get("truncated"):
        out["candidates"] = {"status": TR, "n_reference": ref["n"], "n_support": n_sup}
    elif table is None:
        none = n_sup == 0 or a["class"] == "no_candidates"
        out["candidates"] = {"status": NC if none else UV, "n_reference": ref["n"], "n_support": n_sup, "note": "支援側に候補がない（参照側にはある: 件数を見る）" if none and ref["n"] else None}
    else:
        x, y = Counter(short(p) for p in ref["physical"]), Counter(table["phys"].values())
        ids, _ = pair_ids24(ref, table)
        out["candidates"] = {"status": OK if x == y and len(table["rows"]) == ref["n"] else NG, "n_reference": ref["n"], "n_support": len(table["rows"]), "only_in_reference": sum((x - y).values()), "only_in_support": sum((y - x).values()),
                             "ids_equal": ids == list(ref["ids"]), "id_example": [ref["ids"][0], next((z for z in ids if z), None)] if ref["ids"] else None}
    # 採点
    out["scoring"] = {"status": NA} if method != "B" else {"status": {TR: TR, NC: NC}.get(out["candidates"]["status"], UV)} if table is None or out["candidates"]["status"] != OK else scoring24(ref, table, persons)
    # 適用
    if a["class"] not in ("proposed", "no_change") or prop.get("state") is None:
        out["applied"] = {"status": NA, "layout_saved": prop.get("state") is not None}
        if prop.get("state") is not None:
            out["applied"]["status"] = NG
    else:
        ops, src = prop.get("ops"), "proposal"
        if ops is None and table is not None:                            # 方式 B の案の欄には操作の表示文と候補 ID だけがある。操作そのものは、採点の直後に残した表から取る
            ops, src = table.get("chosen_ops"), "scoring_table"
        if ops is None:
            out["applied"] = {"status": UV, "why": "操作の記録がない"}
        else:
            s2, why = reapply24(sc, base, ops)
            sp = physical24(prop["state"])
            c = {"reapplied_equals_saved_layout": s2 is not None and CA.physical_key(s2) == sp, "state_key_recomputed": state_key(_st(prop["state"])) == prop.get("state_key"), "class_agrees_with_layout": (sp == bp) == (a["class"] == "no_change")}
            if table is not None:
                c["scored_choice_equals_saved_layout"] = table["phys"].get(table["chosen"]) == short(sp)
                s3, _ = reapply24(sc, base, table.get("chosen_ops"))
                c["scored_ops_reapplied_equal_saved_layout"] = s3 is not None and CA.physical_key(s3) == sp
                if prop.get("cand_id") is not None:
                    c["published_candidate_is_scored_choice"] = prop["cand_id"] == table["chosen"]
            out["applied"] = {"status": OK if all(c.values()) else NG, "checks": c, "ops_source": src, "why": why, "in_reference_set": sp in set(ref["physical"]) if not ref.get("truncated") else None}
            if method == "B" and out["applied"]["in_reference_set"] is False:
                out["applied"]["status"] = NG
    sts = [out[k]["status"] for k in ("base", "named", "candidates", "scoring", "applied")]
    out["overall"] = NG if NG in sts else UV if UV in sts else TR if TR in sts else NC if NC in sts else OK
    out["overall_text"] = STATUS24[out["overall"]]
    return out


def table_row24(mode, r, cands, cx, persons, by=None):
    """支援処理の採点の直後に残す表（候補の選択には影響しない）。候補の物理配置・基準案の物理配置・名指し・選ばれた操作を、提案の欄とは別に残す。"""
    by = by or {c["cand_id"]: c for c in cands}
    items = {p: sorted(cx["pms"][p].get("weights") or {}) for p in persons}
    rows = {x["cand_id"]: [int(x["geom"] > 0), x["unmet_total"], round(x["total"], 9), x["n_edits"], x["rank"]] + [round(x["per_person"][p]["U"], 9) for p in persons] + [[round(x["per_person"][p]["s"].get(i, 0.0), 6) for i in items[p]] for p in persons] for x in r["rows"]}
    b0 = next((c for c in cands if not c["ops"]), None)
    return {"version": MATCH24_VERSION, "mode": mode, "items": items, "weights": {p: cx["pms"][p].get("weights") for p in persons}, "rows": rows, "chosen": r["chosen"], "order": [c["cand_id"] for c in sorted(cands, key=lambda c: c["order"])], "phys": {c["cand_id"]: short(c["physical_key"]) for c in cands},
            "base_id": cx["base_id"], "next_id": cx["next_id"], "base_physical": b0["physical_key"] if b0 is not None else None, "named": sorted(cx.get("named_ids") or []), "chosen_ops": by[r["chosen"]]["ops"]}
