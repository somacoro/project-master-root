"""pw-dev-v27 V27-2a・V27-2: 自動の存在下限の優先が選択に与えた影響の、保存結果からの診断（無送信・事後分析）。候補の生成・採点・選択はやり直さない。

  tables … v26 の一時領域の候補別採点表（読むだけ）と、保存済みの要約・代表候補の対応を確かめ、鍵・下限・満足度の欄だけを圧縮して残す
  floor  … 未達数に入る条件の由来を、採点表の行・人物別記録・イベントの由来の欄・元の構造化根拠で結び、①現行 ②自動の存在下限だけを優先から除く ③未達数の段を全て除く、の第一候補の関係を保存値から論証する
"""
import gc
import json
import lzma
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spatial_step2_pw_v27 as M  # noqa: E402

V = M.V
FILES_F = M.FILES + (__file__,)
IMPL_F = ("python-backend/analysis/spatial_step2_pw_v27_floor.py",)
JOBS26 = Path("/private/tmp/claude-501/s/487747633275/scratchpad/v26/jobs")
REVIEW_SHA16 = {"r0_on": "336524093f8b6292", "r1_on": "9b7b9704faa8da4b", "r7_on": "500db20c1b256e22"}          # v26 結果書 §13.2
TAGS = ("r0", "r1", "r7")
LABEL = {"r0": "初発 X・Y", "r1": "第 1 巡 X 単独", "r7": "第 7 巡 X 単独"}
CMP2 = ("P001_24960", "P001_06902")
UA, UF = "V27-2a_tables", "V27-2_floor"
COND_A = {"request": "【0】・【2】", "prereg": "prereg_v27.json の units.V27-2a_tables", "tables": [f"{t}_{s}" for t in TAGS for s in ("on", "off")], "dir": str(JOBS26),
          "criteria": ["T1 規則ありの 3 表の SHA-256 の先頭 16 桁が v26 結果書 §13.2 と同じ", "T2 6 表の候補数・選択案・代表候補の全ての欄・未達数最小の件数が、保存済みの要約（v5_cases.json）と一致", "T3 表の順位が、現行の鍵（幾何違反の有無・未達数・総合値・編集数・同点規則）の順と一致", "T4 圧縮保存した欄だけから、T3 の順位と未達数の内訳を読み直せる"]}
COND_F = {"request": "【2】", "prereg": "prereg_v27.json の units.V27-2_floor", "arguments": {"L1": "自動下限以外の条件を全候補が満たす → ②の順序は③と同じ", "L2": "③の第一候補が自動下限以外の条件を全て満たす → ②の第一候補も同じ", "L3": "自動の存在下限がない → ②は①と同じ"},
          "criteria": ["F1 3 条件 × 受け側の規則 2 組で、未達数に入る条件が、採点表の行・人物別記録・イベントの由来・元の根拠に 1 対 1 で対応し、由来の未確定がない", "F2 全候補で、未達数＝未達の下限の数で、自動分と自動以外に分けられる", "F3 ②の第一候補が、L1〜L3 の前提を保存表で確かめて決まる（決まらない条件だけ順位の照合を行う）", "F4 初発の未達数別の件数・81 候補の満足度の差・2 候補の内訳を保存した", "F5 支援側の測定での改善・重視の表明・受容を別の欄にした"]}


# ==================================================================================== 純粋な部品（単体テストの対象）
def class_of(origin, ev):
    """未達数に入る条件の種類。origin: イベントの由来の欄。ev: 元の構造化根拠（なければ None）。値の大きさは使わない。2 つが食い違えば undetermined。"""
    if ev is None:
        return "undetermined"
    q = ev.get("quantity")
    has_q = isinstance(q, dict) and q.get("value") is not None
    if origin == "existence_default" and ev.get("type") == "wish" and ev.get("direction") == "+" and not has_q:
        return "auto_existence"
    if origin == "quantity" and has_q:
        return "explicit_quantity"
    if origin in ("maintain_base_value", "value_at_base_proposal") and ev.get("direction") == "maintain":
        return "maintain"
    return "undetermined"


def split_unmet(met, auto):
    """1 候補の下限の判定（met の列）を、自動の存在下限と、それ以外の未達の数に分ける。"""
    a = sum(1 for m, x in zip(met, auto) if m is False and x)
    return a, sum(1 for m, x in zip(met, auto) if m is False and not x)


def key1(r):
    """①現行の鍵。"""
    return (r["geom"] > 0, r["unmet"], r["total"], r["n_edits"], r["tie_rank"])


def key3(r):
    """③未達数の段を除いた鍵。"""
    return (r["geom"] > 0, r["total"], r["n_edits"], r["tie_rank"])


def argue(rows, auto, top1, top3):
    """②（自動の存在下限だけを未達数から除く）の第一候補を、①・③の第一候補と、下限の判定から決める。並べ替えはしない。rows: {cand_id, geom, met}。"""
    by = {r["cand_id"]: r for r in rows}
    if not any(auto):
        return {"by": "L3", "first": top1, "premise": "自動の存在下限が 0 件", "order_same_as": "①"}
    if all(split_unmet(r["met"], auto)[1] == 0 for r in rows):
        return {"by": "L1", "first": top3, "premise": f"自動下限以外の条件を {len(rows)} 候補の全てが満たす", "order_same_as": "③"}
    if top3 is not None and split_unmet(by[top3]["met"], auto)[1] == 0:
        return {"by": "L2", "first": top3, "premise": "③の第一候補が、自動下限以外の条件を全て満たす", "order_same_as": None}
    return {"by": None, "first": None, "premise": "保存結果だけでは決まらない（順位の照合が要る）", "order_same_as": None}


# ==================================================================================== 一時領域の表
def short_op(o):
    return "|".join(str(o.get(k)) for k in ("op", "type", "slot", "id", "variant", "region") if o.get(k) is not None)


def to_compact(d):
    r0 = d["rows"][0]
    lv = [list(z[:5]) for z in r0["levels"]]
    items = {p: sorted(y["s"]) for p, y in r0["pp"].items()}
    assert all([list(z[:5]) for z in r["levels"]] == lv for r in d["rows"])
    return {"levels": lv, "level_fields": ["person", "item", "scope", "bound", "level"], "items": items, "weights": {p: y["w"] for p, y in r0["pp"].items()}, "chosen": d["chosen"], "mode": d["mode"],
            "row_fields": ["cand_id", "geom", "unmet", "F", "M", "total", "n_edits", "rank", "tie_rank", "ops", "level_values", "level_met", "U（人物の順）", "s（人物・項目の順）"],
            "rows": [[r["cand_id"], r["geom"], r["unmet"], r["F"], r["M"], r["total"], r["n_edits"], r["rank"], r["tie_rank"], [short_op(o) for o in r["ops"]], [z[5] for z in r["levels"]], [z[6] for z in r["levels"]], [r["pp"][p]["U"] for p in items],
                      [r["pp"][p]["s"][i] for p in items for i in items[p]]] for r in d["rows"]]}


def read_compact(name):
    c = json.loads(lzma.open(M.latest(f"v2/tables/{name}.json.xz")).read())
    f = ("cand_id", "geom", "unmet", "F", "M", "total", "n_edits", "rank", "tie_rank", "ops", "values", "met", "U", "s")
    c["dicts"] = [dict(zip(f, r)) for r in c["rows"]]
    return c


def plan_part(r):
    """v5_cases.json の代表候補と同じ欄（物理量を除く）。"""
    from plaza_backend.consensus_w26 import cases26 as CS
    return json.loads(json.dumps(CS.plan_of(r), ensure_ascii=False))


def check_table(name):
    """1 つの表の照合と圧縮保存（1 プロセスに 1 表。終わると記憶域を返す）。"""
    import pickle
    t0 = time.time()
    p = JOBS26 / f"{name}.pkl"
    if not p.exists():
        return name, {"available": False}
    h = V.file_sha(p)
    start = {x["job"]: x["sha256"] for x in V.load(M.PROT / "start_state_pw_v27.json")["v26_temp_tables"]["tables"]}
    with open(p, "rb") as f:
        d = pickle.load(f)          # v26 で自分が作った一時ファイル（ハッシュは開始時の記録と照合）
    gc.collect()
    tag, s = name.split("_")
    v5 = V.load(M.RUN26 / "v5/v5_cases.json")
    by = {r["cand_id"]: r for r in d["rows"]}
    n_ok, bad = 0, []
    for x in v5["cases"]:
        if x["time"] != tag or x["rules"] != s:
            continue
        for k, pl in x["plans"].items():
            if pl is None:
                continue
            want = {a: b for a, b in pl.items() if a != "physical"}
            if plan_part(by[pl["cand_id"]]) == want:
                n_ok += 1
            else:
                bad.append([x["case"], k, pl["cand_id"]])
        if x["n"]["candidates"] != len(d["rows"]):
            bad.append([x["case"], "n_candidates"])
    wr = {k: w for k, w in v5["weight_room"].items() if k.startswith(f"{tag}|{s}|")}
    valid = [r for r in d["rows"] if r["geom"] == 0]
    mu = min(r["unmet"] for r in valid)
    n_layer = sum(1 for r in valid if r["unmet"] == mu)
    wr_ok = all(w["chosen"] == d["chosen"] and w["i"]["n_min_layer"] == n_layer for w in wr.values())
    c = to_compact(d)
    dst = M.RUN27 / f"v2/tables/{name}.json.xz"
    raw = json.dumps(c, ensure_ascii=False).encode("utf-8")
    M.check_normal(raw.decode("utf-8"), "table", name)
    dst.parent.mkdir(parents=True, exist_ok=True)
    how = "new"
    if dst.exists():
        how = "same_as_saved" if lzma.open(dst).read() == raw else "different"
    if how == "new":
        dst.write_bytes(lzma.compress(raw, preset=6))
    rows = d["rows"]
    out = {"available": True, "path": str(p), "sha256": h, "same_as_start": start.get(name) == h, "review_13_2": None if name not in REVIEW_SHA16 else h[:16] == REVIEW_SHA16[name], "n_candidates": len(rows), "chosen": d["chosen"], "n_plans_compared": n_ok + len(bad), "n_plans_same": n_ok, "plans_different": bad, "weight_room_rows": len(wr), "weight_room_ok": wr_ok,
           "n_geom_violation": len(rows) - len(valid), "min_unmet": mu, "n_min_layer": n_layer, "rank_is_key_order": all(r["rank"] == i + 1 for i, r in enumerate(rows)) and all(key1(a) < key1(b) for a, b in zip(rows, rows[1:])), "compact": {"path": M.rel_root(dst), "sha256": V.file_sha(dst), "bytes": dst.stat().st_size, "how": how}, "sec": round(time.time() - t0, 1)}
    return name, out


def cmd_tables(a):
    M.conditions(UA, COND_A)
    with M.Unit(UA, files=FILES_F, impl_files=IMPL_F, implemented="一時領域の採点表と保存済みの要約の対応、鍵・下限・満足度の欄の圧縮保存") as u:
        res = {}
        for x in COND_A["tables"]:          # 1 表 1 プロセス（大きな一時ファイルの記憶域を毎回返す）
            with ProcessPoolExecutor(1) as ex:
                n, o = ex.submit(check_table, x).result()
                res[n] = o
                print(n, {k: o.get(k) for k in ("available", "review_13_2", "n_candidates", "n_plans_same", "n_plans_compared", "rank_is_key_order", "sec")}, flush=True)
        t4 = {}
        for n, o in res.items():
            if not o["available"]:
                continue
            c = read_compact(n)
            rs = c["dicts"]
            t4[n] = len(rs) == o["n_candidates"] and all(r["rank"] == i + 1 for i, r in enumerate(rs)) and all(key1(x) < key1(y) for x, y in zip(rs, rs[1:])) and all(r["unmet"] == sum(1 for m in r["met"] if m is False) for r in rs)
            o["reread_ok"] = t4[n]
        c = COND_A["criteria"]
        u.criteria = {c[0]: all(res[n].get("review_13_2") for n in REVIEW_SHA16), c[1]: all(o["available"] and not o["plans_different"] and o["n_plans_compared"] > 0 and o["weight_room_ok"] for o in res.values()), c[2]: all(o.get("rank_is_key_order") for o in res.values()), c[3]: len(t4) == 6 and all(t4.values())}
        u.save("v2/v2a_tables.json", M.head(UA, "temp_table_correspondence", FILES_F, criteria=dict(u.criteria), tables=res,
                                            note="一時領域の表は正本ではない。規則なしの 3 表には v26 の終了時のハッシュの記録がなく、代表候補の全欄の一致で対応を確かめた。圧縮保存は、鍵・下限の値と判定・人物別の効用と満足度・操作の短い表記だけで、配置の本体は含まない"))
        u.findings = [f"代表候補の一致 {sum(o['n_plans_same'] for o in res.values())}/{sum(o['n_plans_compared'] for o in res.values())}（6 表）、圧縮保存 {sum(o['compact']['bytes'] for o in res.values()) // 1024} KB"]
    M.show(u.criteria)


# ==================================================================================== 由来と論証
def inventory():
    """3 条件 × 規則 2 組の、未達数に入る条件の由来。保存応答を同じ受け側で解釈し直す（候補の列挙・採点はしない）。"""
    import spatial_step2_pw_v26_lib as L
    out = {}
    for t in TAGS:
        for s, rules in (("on", L.ON), ("off", L.OFF)):
            rec = L.interpret_only(L.CASES[t], rules)
            rd = rec["rounds"][-1]
            evs = [r for r in rec["event_log"]["events"]]
            conds = []
            for p in L.PERSONS:
                for lv in rd["records_detail26"][p]["levels"]:
                    tg, l_ = lv["target"], lv["level"]
                    ori = [r for r in evs if r["event"]["kind"] == "level_goal" and r["utterance_id"] == lv["utterance_id"] and r["event"].get("span") == lv["span"] and r["event"]["target"].get("item") == tg["item"]
                           and ((r["event"]["target"].get("scope") or {}).get("label")) == ((tg.get("scope") or {}).get("label"))]
                    raw = L.evidence(lv["utterance_id"])
                    hit = [i for i, e in enumerate(raw) if e.get("span") == lv["span"] and e.get("item") == tg["item"]]
                    if lv.get("evidence_ref26"):
                        hit = [i for i in hit if i + 1 in lv["evidence_ref26"]] or [x - 1 for x in lv["evidence_ref26"]]
                    ev = raw[hit[0]] if len(hit) == 1 else None
                    o1 = ori[0]["event"].get("level_origin14") if len(ori) == 1 else None
                    conds.append({"row_key": [p, tg["item"], (tg.get("scope") or {}).get("label") or "site", l_["bound"], l_["value"]], "person": p, "item": tg["item"], "scope": (tg.get("scope") or {}).get("label") or "site", "bound": l_["bound"], "threshold": l_["value"], "unit": l_.get("unit"),
                                  "utterance_id": lv["utterance_id"], "round": lv["utterance_id"].split("-")[0], "evidence_n": hit[0] + 1 if len(hit) == 1 else None, "span": lv["span"], "evidence": None if ev is None else {k: ev.get(k) for k in ("type", "direction", "quantity", "persistence")},
                                  "event_id": ori[0]["event_id"] if len(ori) == 1 else None, "origin": o1, "record_id": lv.get("ev_id"), "converter": ori[0]["event"].get("converter") if len(ori) == 1 else None, "class": class_of(o1, ev), "base_proposal_id": l_.get("base_proposal_id") or rd["base"]})
            kinds = Counter(r["event"]["kind"] for r in evs)
            types = Counter(e["type"] for uid in L.CASES[t] for e in L.evidence(uid))
            out[f"{t}_{s}"] = {"base": rd["base"], "conditions": conds, "event_kinds": dict(kinds), "n_op_goal_events": kinds.get("op_goal", 0), "evidence_types": dict(types), "n_comparisons": {p: rd["records_detail26"][p]["n_comparisons"] for p in L.PERSONS}}
    return out


def smooth_parts(Us, agg):
    """人物別の効用から、平均の不満と滑らかな最大の不満（保存した F の内訳）。"""
    from plaza_backend.consensus_w26 import cases26 as CS
    D = [1.0 - u for u in Us]
    return {"mean_D": sum(D) / len(D), "smoothmax_D": CS.smoothmax(D, agg["softmax_tau"]), "F": CS.loss(D, agg)}


def initial_detail(c, inv, v5):
    """初発の内訳: 未達数別の件数、最小の層の満足度の差、2 候補。"""
    from plaza_backend.consensus_w5 import select5 as S5
    rs, lv, P = c["dicts"], c["levels"], list(c["items"])
    cls = {tuple(x["row_key"]): x["class"] for x in inv["conditions"]}
    auto = [cls[tuple(z)] == "auto_existence" for z in lv]
    cols = [(p, i) for p in P for i in c["items"][p]]
    layer = [r for r in rs if r["unmet"] == min(x["unmet"] for x in rs)]
    span = {f"{p}:{i}": round(max(r["s"][j] for r in layer) - min(r["s"][j] for r in layer), 9) for j, (p, i) in enumerate(cols)}
    combos = Counter("＋".join(sorted(o.split("|")[1] if o.startswith("add_object") else o.split("|")[0] for o in r["ops"])) for r in layer)
    pat = Counter(tuple(r["met"]) for r in rs)
    agg = dict(S5.SETTINGS5)["aggregation"]
    plans = {}
    src = {pl["cand_id"]: pl for x in v5["cases"] if x["time"] == "r0" and x["rules"] == "on" for pl in x["plans"].values() if pl}
    for cid in CMP2:
        r = next(x for x in rs if x["cand_id"] == cid)
        plans[cid] = {"rank_1": r["rank"], "ops": r["ops"], "n_edits": r["n_edits"], "unmet": r["unmet"], "unmet_conditions": [dict(zip(c["level_fields"], z), value=v, cls=cls[tuple(z)]) for z, v, m in zip(lv, r["values"], r["met"]) if m is False], "U": dict(zip(P, r["U"])), "F": r["F"], "M": r["M"], "total": r["total"],
                      "F_parts": {k: round(v, 9) for k, v in smooth_parts(r["U"], agg).items()}, "persons": src[cid]["persons"], "physical": src[cid]["physical"]}
    a, b = (plans[x] for x in CMP2)
    contrib = {p: {i: round(b["persons"][p]["items"][i]["w"] * (b["persons"][p]["items"][i]["s"] - a["persons"][p]["items"][i]["s"]), 6) for i in a["persons"][p]["items"]} for p in P}
    return {"n_by_unmet": dict(sorted(Counter(r["unmet"] for r in rs).items())), "n_by_unmet_split": {f"自動 {x}・自動以外 {y}": n for (x, y), n in sorted(Counter(split_unmet(r["met"], auto) for r in rs).items())}, "level_order": lv,
            "pattern": [{"met": dict(zip([f"{z[0]}:{z[1]}@{z[2]}" for z in lv], k)), "n": n} for k, n in pat.most_common()],
            "min_layer": {"n": len(layer), "n_edits": dict(Counter(r["n_edits"] for r in layer)), "op_types": dict(combos), "s_span_by_item": span, "s_all_same": not any(span.values()), "n_distinct_total": len({r["total"] for r in layer}), "total": sorted({r["total"] for r in layer})[:3], "n_tied_with_chosen": sum(1 for r in layer if key1(r)[:4] == key1(layer[0])[:4]),
                          "note": "項目別の満足度が層の中で一定なので、人物別の効用・総合値はどの重みでも 81 候補で同じ。順位は編集数（全て同じ）の後の同点規則で決まる。X と Y の満足度が同じという意味ではない"},
            "plans": plans, "difference_second_minus_first": {"U": {p: round(b["U"][p] - a["U"][p], 6) for p in P}, "contribution": contrib, "total": round(b["total"] - a["total"], 9)}}


def wish_table(v2b, plans):
    """初発の根拠ごとに、支援側の測定・優先の経路・重視の表明・受容を分けて並べる。"""
    out = []
    val = {cid: {k: (v, s) for p in pl["persons"].values() for it in p["items"].values() for k, v, s in it["values"]} for cid, pl in plans.items()}
    for r in v2b["rows"]:
        if r["utterance_id"] not in ("round0-X", "round0-Y"):
            continue
        ks = [x["wish_id"].split(":", 1)[1] for x in r["utility"]]
        base = {x["wish_id"].split(":", 1)[1]: x["base"] for x in r["utility"]}
        meas = {cid: {k: {"base": base[k], "value": val[cid][k][0], "increased": val[cid][k][0] > base[k] + 1e-9} for k in ks} for cid in CMP2}
        out.append({"utterance_id": r["utterance_id"], "n": r["n"], "person": r["person"], "type": r["type"], "item": r["item"], "direction": r["direction"], "span": r["span"], "state": r["state"], "floor": [f"{x['scope']} ≥ {x['level']}" for x in r["floor"]], "in_utility": bool(ks),
                    "support_side_measure": meas, "stated_priority": "なし（比較・優先・重視の根拠がない）" if r["type"] not in ("importance_comparison", "situational_priority", "emphasis") else r["type"], "acceptance": "未観測（どちらの案も本人役に提示していない）"})
    return out


def cmd_floor(a):
    M.conditions(UF, COND_F)
    with M.Unit(UF, files=FILES_F, impl_files=IMPL_F, implemented="未達条件の由来の対応、②の第一候補の論証、初発の内訳、希望ごとの表") as u:
        v5, v2b = V.load(M.RUN26 / "v5/v5_cases.json"), V.load(M.RUN26 / "v2/v2b_recheck.json")
        inv = inventory()
        res, f1, f2, f3 = {}, {}, {}, {}
        first_on = None
        for t in TAGS:
            for s in ("on", "off"):
                n = f"{t}_{s}"
                c, iv = read_compact(n), inv[n]
                lv, rs = [tuple(z) for z in c["levels"]], c["dicts"]
                keys = [tuple(x["row_key"]) for x in iv["conditions"]]
                f1[n] = Counter(lv) == Counter(keys) and len(set(keys)) == len(keys) and all(x["class"] != "undetermined" and x["event_id"] and x["evidence_n"] for x in iv["conditions"])
                cls = {tuple(x["row_key"]): x["class"] for x in iv["conditions"]}
                auto = [cls.get(z) == "auto_existence" for z in lv]
                f2[n] = all(r["unmet"] == sum(split_unmet(r["met"], auto)) for r in rs) and iv["n_op_goal_events"] == 0 and all(m in (True, False) for r in rs for m in r["met"])
                wr = [w for k, w in v5["weight_room"].items() if k.startswith(f"{t}|{s}|")]
                top1 = {w["i"]["current"]["cand_id"] for w in wr}
                top3 = {w["ii"]["current"]["cand_id"] for w in wr}
                top3_read = min(rs, key=key3)["cand_id"]          # 保存した③の結果の読み取りの確認（総合値の最小）。②の並べ替えはしない
                arg = argue(rs, auto, next(iter(top1)), next(iter(top3)))
                f3[n] = len(top1) == 1 and len(top3) == 1 and rs[0]["cand_id"] in top1 and top3_read in top3 and arg["first"] is not None
                by = {r["cand_id"]: r for r in rs}
                room = {}
                for k, w in v5["weight_room"].items():
                    if not k.startswith(f"{t}|{s}|"):
                        continue
                    ch3 = [{"cand_id": x["cand_id"], "n_weights": x["n_weights"], "unmet_auto_other": list(split_unmet(by[x["cand_id"]]["met"], auto))} for x in w["ii"]["choices"]]
                    room[k.split("|")[2]] = {"n_weights": w["i"]["n_weights"], "n_choices_1": w["i"]["n_choices"], "n_choices_3": w["ii"]["n_choices"], "choices_3": ch3, "n_weights_where_2_equals_3": sum(x["n_weights"] for x in ch3 if x["unmet_auto_other"][1] == 0), "n_choices_2_known": len({x["cand_id"] for x in ch3 if x["unmet_auto_other"][1] == 0}) if any(auto) else w["i"]["n_choices"]}
                res[n] = {"label": LABEL[t], "receiver_rules": "あり（v26）" if s == "on" else "なし（v25 と同じ）", "n_candidates": len(rs), "n_conditions": len(lv), "n_auto": sum(auto), "n_other": len(lv) - sum(auto), "first_1": next(iter(top1)), "first_3": next(iter(top3)), "first_2": arg["first"], "argument_2": arg,
                          "n_unsatisfied_other": sum(1 for r in rs if split_unmet(r["met"], auto)[1] > 0), "same_1_2": arg["first"] == next(iter(top1)), "same_2_3": arg["first"] == next(iter(top3)), "ops": {k: by[x]["ops"] for k, x in (("①", next(iter(top1))), ("②", arg["first"]), ("③", next(iter(top3)))) if x},
                          "unmet_first": {k: list(split_unmet(by[x]["met"], auto)) for k, x in (("①", next(iter(top1))), ("②", arg["first"]), ("③", next(iter(top3)))) if x}, "weight_diagnosis_saved": room}
        ini = initial_detail(read_compact("r0_on"), inv["r0_on"], v5)
        wt = wish_table(v2b, ini["plans"])
        known_issues = {n: {"evidence_types": inv[n]["evidence_types"], "has_emphasis_or_tolerance_or_bench_count": any(k in inv[n]["evidence_types"] for k in ("emphasis", "tolerance", "conditional_concession"))} for n in inv}
        c = COND_F["criteria"]
        u.criteria = {c[0]: len(f1) == 6 and all(f1.values()), c[1]: all(f2.values()), c[2]: all(f3.values()), c[3]: sum(ini["n_by_unmet"].values()) == 26955 and set(ini["plans"]) == set(CMP2), c[4]: len(wt) == 13 and all({"support_side_measure", "stated_priority", "acceptance"} <= set(x) for x in wt)}
        u.save("v2/v2_floor.json", M.head(UF, "posthoc_argument_from_saved_results", FILES_F, criteria=dict(u.criteria), per_condition={"origin_mapped": f1, "unmet_split": f2, "first_2_determined": f3}, comparisons=res, inventory=inv, initial=ini, wishes_initial=wt, known_receiver_issues_in_scope=known_issues,
                                          method={"derived": "①・③の第一候補は v26 の v5_cases.json の保存値。②は L1〜L3 の前提を保存表で確かめて決めた", "additional_selection_runs": 0, "additional_candidate_generation": 0, "reinterpretation": "保存応答 5 件のうち 4 件を同じ受け側で解釈し直し、下限の由来を照合した（候補の列挙・採点なし）", "weight_grid": "新しい格子は計算していない。v26 の保存した選択の一覧に、下限の判定を結んだ"},
                                          note="②は採用の提案ではない。第 1 巡・第 7 巡は FH の公開履歴を使った X 単独の試算で、B の実対話・他者との調整の検証ではない。発話に比較・優先の根拠がなく、重みの更新は起きていない"))
        u.findings = [f"{n}: ①{x['first_1']} ②{x['first_2']}（{x['argument_2']['by']}）③{x['first_3']}、自動 {x['n_auto']}・それ以外 {x['n_other']}" for n, x in res.items()]
    M.show(u.criteria)
    for x in u.findings:
        print(x)
    print(json.dumps({k: ini[k] for k in ("n_by_unmet", "n_by_unmet_split", "pattern", "min_layer", "difference_second_minus_first")}, ensure_ascii=False)[:3500])


COMMANDS = {"tables": cmd_tables, "floor": cmd_floor}
