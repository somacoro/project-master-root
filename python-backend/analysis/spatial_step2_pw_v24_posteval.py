"""pw-dev-v24【7】・【8】: 予備実験の結果を見た後の確認（事後。V24-8 の結果・規則・コードは変えない）。

1. 基準案の照合の不一致 5 件の原因と、参照候補集合を物理配置で対応づけた時の結果
2. FH の対話を読んで作った、公開の希望と物理的な変化・反応の対応（開発担当の読み。配置データからの計算を付ける）
3. 舗装の公開量・舗装の形の選択肢の確認
4. 全 37 応答の出力・推論の量と、方式 B の技術的な未完了の記録
送信しない（PLAZA_API_DISABLED=1）。
"""
import json
import math
from pathlib import Path

import spatial_step2_pw_v24 as M
import spatial_step2_pw_v24_evalpilot as EP
import spatial_step2_pw_v24_real as RE
import spatial_step2_pw_v24_sim as SM
from plaza_backend.consensus_w22 import fh22 as F22
from plaza_backend.consensus_w24 import match24 as MT

SW, V = MT.SW, M.V
UNIT = "V24-8b_posthoc"
D = "N1x3_r1"
COND = {
    "request": "【7】・【8】", "purpose": "予備実験の独立評価（V24-8）の結果を見た後に足した確認。事前の判定（Q6 の不合格を含む）は変えない", "kind": "事後（結果を見た後に決めた）",
    "reading": "希望の一覧と、どの変化がどの希望に当たるかは、開発担当（この実行側）が公開発話を読んで付けた。第三者の符号化ではない",
    "criteria": ["H1 基準案の不一致 5 件は、全て参照候補集合の番号の欄だけの違いで、物理配置は基準案と同じ", "H2 読みで挙げた希望の変化が、保存した配置データの計算と一致する", "H3 舗装の公開量が 0 になる理由と、二か所の舗装を同時に選べないことが、公開環境のデータから確かめられる",
                 "H4 方式 B の未完了の 2 応答は、本文が空で、出力の上限が全て推論に使われた記録である"],
}
WISHES = [  # （人物, 希望の要約, 最初の公開発話, 配置データの計算の鍵）
    ("X", "中央の広い芝生", "round0-X", "lawn_m2"), ("X", "今ある木を活かす", "round0-X", "initial_trees"), ("X", "西側に新しい高木", "round0-X", "new_tree_west"), ("X", "木のそばのベンチ", "round0-X", "bench_near_tree"),
    ("X", "南側の通路の舗装", "round0-X", "south_paved_m2"), ("X", "トイレの周りの舗装", "round0-X", "toilet_paved_m2"),
    ("Y", "中央を北側のステージと一緒に使えるように広く空ける", "round0-Y", "stage_north_and_center_free"), ("Y", "東西の木のそばのベンチ", "round0-Y", "bench_tree_east_west"), ("Y", "南側のベンチとテーブル", "round0-Y", "south_bench_table"), ("Y", "西の道路沿いの余地", "round0-Y", None)]


def rect(shape):
    pts = SW.shape_poly(shape)
    return min(x for x, _ in pts), min(z for _, z in pts), max(x for x, _ in pts), max(z for _, z in pts)


def overlap(a, b):
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def facts(state, W):
    """配置データだけからの計算（公開の測定の関数は使わない）。"""
    ob, rg = state["objects"], {r["id"]: r for r in state["regions"]}
    trees0 = [o for o in ob if o["type"] == "tree" and not o["id"].startswith("ntree")]
    new, bn, tb, st = [o for o in ob if o["id"].startswith("ntree")], [o for o in ob if o["type"] == "bench"], [o for o in ob if o["type"] == "table"], [o for o in ob if o["type"] == "stage"]
    near = [min(math.hypot(b["x"] - t["x"], b["z"] - t["z"]) for t in trees0 + new) for b in bn]
    lawn, pave = rect(rg["R_lawn_c"]["shape"]), rg["R_pave"]
    zone_t, zone_s = rect(pave["variants"]["toilet_surround"]), rect(pave["variants"]["south_path"])
    p = rect(pave["shape"]) if pave["variant"] != "none" else None
    c = (W / 3, 41.5 / 3, 2 * W / 3, 2 * 41.5 / 3)
    ne = [b for b, d in zip(bn, near) if d <= 3.0]
    return {"lawn_m2": round((lawn[2] - lawn[0]) * (lawn[3] - lawn[1]), 1), "initial_trees": len(trees0), "new_tree_west": sum(t["x"] < W / 3 for t in new), "bench_near_tree": len(ne),
            "south_paved_m2": round(overlap(p, zone_s), 1) if p else 0.0, "toilet_paved_m2": round(overlap(p, zone_t), 1) if p else 0.0,
            "stage_north_and_center_free": bool(st and all(s["z"] > 2 * 41.5 / 3 for s in st) and not any(c[0] < o["x"] < c[2] and c[1] < o["z"] < c[3] for o in ob)),
            "bench_tree_east_west": [sum(b["x"] > 2 * W / 3 for b in ne), sum(b["x"] < W / 3 for b in ne)], "south_bench_table": bool([b for b in bn if b["z"] < 41.5 / 3] and [t for t in tb if t["z"] < 41.5 / 3])}


def base_check(ev, st):
    props, rows = {p["proposal_id"]: p for p in st["proposals"]}, []
    E = SM.EN.env21("CS2") if hasattr(SM, "EN") else EP.EN.env21("CS2")
    for i, a in enumerate(st["attempt_log"]):
        eb = MT.expected_base24(st, i)
        bp = MT.physical24(E["st0"] if eb == "P000" else props[eb]["state"])
        m = next(x for x in ev["attempts"] if x["dialogue"].endswith("|FH") and x["attempt"] == a["proposal_id"])["match24"]["base"]
        fp = [r for r in ev["person_time"] if r["dialogue"].endswith("|FH") and r["attempt"] == a["proposal_id"]]
        sets = {r["reference_set_hash"] for r in fp}
        used = [v for v in ev["reference_sets"].values() if v["set_hash"] in sets]
        same = bool(used) and all(MT.physical24(E["st0"] if v["base"] == "P000" else props[v["base"]]["state"]) == bp for v in used)
        rows.append({"attempt": a["proposal_id"], "expected_base": eb, "first_result": m["status"], "failed_checks": [k for k, v in m["checks"].items() if not v], "reference_labelled": sorted({v["base"] for v in used}), "reference_same_physical_as_base": same,
                     "after_physical_mapping": "match" if same and all(v for k, v in m["checks"].items() if k != "reference") else "mismatch"})
    return rows, E


def paving(E, st):
    props = {p["proposal_id"]: p for p in st["proposals"]}
    Mz, CF = E["measurer"], EP.CF
    d = Mz._sm().area(MT._st(CF.strip_variants(props["P004"]["state"])), ("paved",), None)
    base = props["P004"]["state"]
    rg = {r["id"]: r for r in base["regions"]}
    vs = rg["R_pave"]["variants"]
    zt, zs = rect(vs["toilet_surround"]), rect(vs["south_path"])
    both = {k: [round(overlap(rect(v), zs), 1), round(overlap(rect(v), zt), 1)] for k, v in vs.items() if k != "none"}
    ok, bad, check = [], [], F22.make_fh22(E["sc"])                      # 本番の FH の案と同じ検証（重なり・到達・編集権限）
    for lv in [None] + [k for k in rg["R_lawn_c"]["variants"] if k not in (rg["R_lawn_c"]["variant"], "none")]:
        ops = ([{"op": "set_region_variant", "id": "R_lawn_c", "variant": lv}] if lv else []) + [{"op": "set_region_variant", "id": "R_pave", "variant": "toilet_surround"}]
        r = check(base, json.dumps({"status": "proposed", "ops": ops, "reason": "確認用"}, ensure_ascii=False), "PX", "P004", [])
        (ok if r.get("valid") else bad).append({"lawn": lv or "今の形のまま", "area_m2": round(SW.shape_area(rg["R_lawn_c"]["variants"][lv or rg["R_lawn_c"]["variant"]]), 1), "failure": None if r.get("valid") else r.get("failure") or r.get("notice"), "detail": None if r.get("valid") else str(r.get("detail"))[:160]})
    return {"measure_P004": {k: d.get(k) for k in ("usable", "raw_total", "free_total", "opened_total", "min_width_m")} if isinstance(d, dict) else str(d)[:300], "public_caption_P004": props["P004"]["public_quantities"]["surf_paved"], "n_paving_shapes": len(both),
            "shapes_touching_both_zones": {k: v for k, v in both.items() if min(v) > 0}, "south_and_toilet_are_one_region": True, "toilet_surround_rect": zt, "current_lawn_rect": rect(rg["R_lawn_c"]["shape"]),
            "alternatives_from_P004_giving_up_south_path": {"n_tried": len(ok) + len(bad), "n_valid": len(ok), "valid_with_lawn_at_least_now": [x for x in ok if x["area_m2"] >= SW.shape_area(rg["R_lawn_c"]["shape"])], "keeping_lawn_as_is": next((x for x in ok + bad if x["lawn"] == "今の形のまま"), None), "n_invalid": len(bad)}}


def tokens():
    out = []
    for u in ("connect", "pilot"):
        d = RE.real_dir(u)
        raw = {r["attempt_id"]: r for r in SM.rows(d / "persona_and_evaluator_only/ledgers/raw_responses.jsonl")}
        for r in SM.rows(d / "ledgers/responses.jsonl"):
            q = r["response"]
            out.append({"unit": u, "attempt_id": r["attempt_id"], "method": r["method"], "round": r["round"], "role": r["role"], "person": r.get("person"), "finish_reason": q["finish_reason"], "input": q["usage"]["prompt_tokens"], "cached": q["usage"]["prompt_tokens_details"]["cached_tokens"], "output": q["usage"]["completion_tokens"], "reasoning": q["usage"]["completion_tokens_details"]["reasoning_tokens"],
                        "text_chars": len(raw[r["attempt_id"]]["response"]["text"] or ""), "latency_ms": q["latency_ms"], "service_tier": q["service_tier"]})
    return out


def cmd_posteval(a):
    M.conditions(UNIT, COND)
    files = M.FILES + (__file__, EP.__file__, RE.__file__, SM.__file__)
    with M.Unit(UNIT, files=files, impl_files=("python-backend/analysis/spatial_step2_pw_v24_posteval.py",), implemented="予備実験の事後の確認") as u:
        run_dir = RE.real_dir("pilot")
        ev, st, sb = V.load(M.RUN24 / "v8/v8_pilot_eval.json"), SM.state_of(run_dir, D, "FH"), SM.state_of(run_dir, D, "B")
        rows, E = base_check(ev, st)
        W = 42.5
        F = {"P000": facts(E["st0"] if isinstance(E["st0"], dict) else E["st0"].to_json(), W)} | {p["proposal_id"]: facts(p["state"], W) for p in st["proposals"]}
        ids = ["P000"] + [p["proposal_id"] for p in st["proposals"]]
        w = []
        for person, wish, uid, key in WISHES:
            vals = {i: F[i][key] for i in ids} if key else None
            z = F["P000"][key] if key else None
            want = (lambda v: v == 29) if key == "initial_trees" else (lambda v: min(v) > 0) if key == "bench_tree_east_west" else bool
            w.append({"person": person, "wish": wish, "first_utterance": uid, "computed_from_layout": vals, "at_start": want(z) if key else None, "first_layout_with_it": next((i for i in ids if want(F[i][key])), None) if key else "測る項目がない", "holds_in_last": want(F[ids[-1]][key]) if key else None})
        re_ = [{"proposal": x["proposal_id"], "class": x["class"], "reactions": {p: next((q["reaction_choice"] for q in st["utterances"] if q["person"] == p and q.get("reaction_to") == x["proposal_id"]), None) for p in ("X", "Y")}} for x in st["attempt_log"]]
        reasons = [p.get("audit_reason") for p in st["proposals"] if p.get("audit_reason")]
        bodies = "".join(p.read_text(encoding="utf-8") for p in sorted((run_dir / "persona_and_evaluator_only/bodies").glob("FH_round*_P_*.json")))
        shown = [r for r in reasons if r[:30] in bodies]
        pv, tk = paving(E, st), tokens()
        ti = [t for t in tk if t["role"] == "I" and t["unit"] == "pilot"]
        keep = [p["proposal_id"] for p in st["proposals"] if MT.physical24(p["state"]) == MT.physical24(st["proposals"][3]["state"])]
        ck = {COND["criteria"][0]: [r["attempt"] for r in rows if r["first_result"] != "match"] == [f"P{n:03d}" for n in range(6, 11)] and all(r["after_physical_mapping"] == "match" and r["failed_checks"] in ([], ["reference"]) for r in rows),
              COND["criteria"][1]: all(x["holds_in_last"] for x in w if x["computed_from_layout"] and x["wish"] != "トイレの周りの舗装") and not next(x for x in w if x["wish"] == "トイレの周りの舗装")["holds_in_last"],
              COND["criteria"][2]: pv["public_caption_P004"]["value"] == 0.0 and pv["measure_P004"]["raw_total"] > 0 and not pv["shapes_touching_both_zones"],
              COND["criteria"][3]: len(ti) == 2 and all(t["text_chars"] == 0 and t["finish_reason"] == "length" and t["reasoning"] == t["output"] == 1200 for t in ti)}
        u.criteria = ck
        out = dict(base_check=rows, wishes=w, layout_facts=F, reactions=re_, layouts_same_as_P004=keep, fh_reasons_recorded=len(reasons), fh_reasons_shown_to_personas=len(shown), paving=pv, tokens=tk, b_terminated=sb["terminated"])
        rel = u.save("v8/v8b_posthoc.json", M.head(UNIT, "pilot_posthoc_checks", files, criteria=ck, **out))
        u.unverified = ["第三者による希望・反応の符号化", "FH が変更なしを続けた理由の因果（応答に書かれた理由と、環境のデータの一致までを確かめた）"]
    M.show(ck)
    print(json.dumps({"out": str(rel), **{k: out[k] for k in ("base_check", "wishes", "reactions", "layouts_same_as_P004", "fh_reasons_recorded", "fh_reasons_shown_to_personas", "paving")}}, ensure_ascii=False, default=str)[:9000])


COMMANDS = {"posteval": cmd_posteval}

if __name__ == "__main__":
    cmd_posteval(None)
