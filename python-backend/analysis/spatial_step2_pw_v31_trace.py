"""実対話の後の追跡（送信しない。pw-dev-v31）。4 条件の分析（compare の run）の出力と保存した状態だけを読み、選択ごとに、発話・重み・実際の変更・各人の公開の希望への影響・提示後の反応を並べる。計算し直しはしない。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_trace.py trace <対話の保存先> <対話名>     … trace_<対話名>.json・.md（評価側の置き場所）
  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v31_trace.py sheet <対話の保存先> <対話名>     … 公開の配置図を時点順に並べた図（図の内容は変えない）→ figures/
影響の区分（事前条件の effects）: 編集前の案と比べ、公開の希望の項目・範囲の生の量が、求めた向きに変わったら改善、同じなら維持、逆なら悪化。十分性・利用目的の達成・本人の満足は表さない。
"""
import json
import os
import sys
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
_A, sys.argv = sys.argv[:], sys.argv[:1]
import spatial_step2_pw_v31_lib as M  # noqa: E402
import spatial_step2_pw_v31_sim as SM  # noqa: E402

sys.argv = _A
V, PERSONS = M.V, SM.PERSONS
UP, DOWN, KEEP, GOAL = ("increase", "op_increase"), ("less", "op_less", "max", "op_upper"), ("maintain", "retain_part", "op_keep"), ("target", "sufficiency", "exact", "op_target")


def effect(x):
    """1 つの評価の項目への影響。x: compare の plan_view の行。目標の量（target など）は、量そのものを保存していないので満足度の向きで決める。"""
    a, b, t = x["base_value"], x["value"], x["type"]
    if a is None or b is None:
        return "測定不能"
    if abs(a - b) <= 1e-9:
        return "維持"
    if t in UP:
        return "改善" if b > a else "悪化"
    if t in DOWN:
        return "改善" if b < a else "悪化"
    if t in KEEP:
        return "悪化" if b < a else "維持（増）"
    return "目標に対し " + ("増" if b > a else "減")


def rows_of(plan, before):
    """選ばれた案の、人ごとの項目の行。編集前の案の満足度（同じ評価・同じ時点）を並べる。"""
    out = {}
    for p, xs in plan["items"].items():
        b = {(y["item"], y["scope_key"], y["type"]): y["s"] for y in (before or {"items": {}})["items"].get(p, [])}
        out[p] = [dict({k: x[k] for k in ("item", "scope_key", "type", "base_value", "value", "s", "relief", "utterance_ids")}, s_before=b.get((x["item"], x["scope_key"], x["type"])), effect=effect(x)) for x in xs]
        for x in out[p]:
            if x["effect"].startswith("目標") and x["s_before"] is not None:
                x["effect"] = "改善" if x["s"] > x["s_before"] + 1e-9 else "悪化" if x["s"] < x["s_before"] - 1e-9 else "維持（満足度は同じ）"
    return out


def trace(run_dir, d):
    e = Path(run_dir)
    ev = M.eval_dir(e) if e.name.startswith("nd31-") else Path(os.environ["PW31_EVAL"])
    C, st = V.load(M.latest(ev / f"compare_{d}.json")), SM.state_of(e, d, "B")
    pr, U, out = {p["proposal_id"]: p for p in st["proposals"]}, {u["utterance_id"]: u for u in st["utterances"]}, []
    for s in C["selections"]:
        nid = s["proposal_id"]
        if "compare" not in s or not s.get("plans"):
            out.append({"proposal_id": nid, "round": s["round"], "no_selection": s.get("no_selection") or "選択なし"})
            continue
        act = next((q for q in s["plans"] if "B+R" in q["first_in"]), None)
        w, ch = s["compare"]["weights"], {c: v["chosen"] for c, v in s["compare"]["choice"].items()}
        be = s.get("before_edit")
        rnd = int(s["round"][5:])
        its = rows_of(act, be)
        pri = [{"person": p, "item": c["preferred"], "over": c["over"], "use": c["use"], "why": c.get("why"), "this_turn": bool(c.get("situational")), "preferred_effect": [(x["scope_key"], x["effect"]) for x in its[p] if x["item"] == c["preferred"]], "over_effect": [(x["scope_key"], x["effect"]) for x in its[p] if x["item"] == c["over"]]} for p in PERSONS for c in w["B+R"][p]["comparisons"]]
        out.append({"proposal_id": nid, "round": s["round"], "base_id": s["base_id"], "utterances": [{k: u.get(k) for k in ("utterance_id", "person", "about", "reaction_choice", "text")} for u in st["utterances"] if u["round"] == rnd], "n_candidates": s["n_candidates"], "public_changes": pr[nid].get("public_changes"), "image": (pr[nid].get("image") or {}).get("path"),
                    "weights": {p: {k: w["B+R"][p][k] for k in ("b", "w", "r_original", "r_used", "dropped", "original_conflict")} for p in PERSONS}, "first": ch, "first_differs_from_actual": sorted(c for c in ch if ch[c] != ch["B+R"]), "comparisons": pri, "items": its, "ops": act["ops"], "U_same_weights": {c: {"before": be and be["U"][c], "after": act["U"][c]} for c in act["U"]},
                    "other_firsts": [{"first_in": q["first_in"], "ops": q["ops"], "U": q["U"], "items": rows_of(q, be)} for q in s["plans"] if "B+R" not in q["first_in"]], "improvement": [{k: r.get(k) for k in ("person", "parent", "s_chosen", "s_max_in_set", "class")} for r in s["improvement"]["rows"]], "unmeasured": s["improvement"]["unmeasured"], "reactions": s["after_presentation"]})
    res = {"at": M.now(), "run_dir": e.name, "dialogue": d, "terminated": st["terminated"], "selections": out, "outcomes": C["public_wish_outcomes"], "note": "影響は公開の希望の測定量の向きだけを示す。推定の効用は、その時点の評価と、名前を書いた条件の重みでの計算値で、本人の満足ではない"}
    saved = M.save(f"trace_{d}.json", res, base=ev)
    f = lambda v: "—" if v is None else f"{v:g}"  # noqa: E731
    ls = [f"# {d} の追跡（評価側の作業表）", ""]
    for x in out:
        ls += [f"## {x['proposal_id']}（{x['round']}）", ""]
        if "items" not in x:
            ls += [f"- 選択なし: {x['no_selection']}", ""]
            continue
        ls += [f"- {u['utterance_id']}（{u['about']}、{u['reaction_choice']}）: {u['text']}" for u in x["utterances"]] + ["", f"変更: {x['public_changes']}／候補 {x['n_candidates']}／B+R と第一候補が違う条件: {x['first_differs_from_actual'] or 'なし'}", ""]
        for p in PERSONS:
            w = x["weights"][p]
            ls += [f"**{p}**　b {json.dumps({k: round(v, 3) for k, v in w['b'].items()}, ensure_ascii=False)}／w {json.dumps({k: round(v, 3) for k, v in w['w'].items()}, ensure_ascii=False)}／r {[k for k, v in w['r_original'].items() if v]}／除外 {[q['item'] for q in w['dropped']]}", "", "| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |", "|---|---|---|---:|---:|---:|---:|---|"]
            ls += [f"| {r['item']} | {r['scope_key']} | {r['type']} | {f(r['base_value'])} | {f(r['value'])} | {f(r['s_before'])} | {f(r['s'])} | {r['effect']} |" for r in x["items"][p]] + [""]
        ls += [f"- 比較 {c['person']}: {c['item']}＞{c['over']}（{c['use']}{'・今回だけ' if c['this_turn'] else ''}{'・' + c['why'] if c['why'] else ''}）優先側 {c['preferred_effect']}／他方 {c['over_effect']}" for c in x["comparisons"]] + [f"- 測定不能: {json.dumps(x['unmeasured'], ensure_ascii=False)[:300]}"] * bool(x["unmeasured"]) + ["", f"推定の効用（B+R の重み）: 前 {x['U_same_weights']['B+R']['before']} → 後 {x['U_same_weights']['B+R']['after']}", "", "提示後: " + "／".join(f"{r['person']} {r['reaction_choice']}「{r['text']}」" for r in x["reactions"]), ""]
    q = saved.with_suffix(".md")
    q.write_text("\n".join(ls) + "\n", encoding="utf-8")
    print(saved.name, q.name, len(out))
    return res


def sheet(run_dir, d):
    """公開の配置図（保存した画像）を時点順に並べる。"""
    from PIL import Image, ImageDraw, ImageFont
    e, st = Path(run_dir), SM.state_of(run_dir, d, "B")
    ps = [p for p in st["proposals"] if p.get("image")]
    ims = [Image.open(e / p["image"]["path"]).convert("RGB") for p in ps]
    w, cols = 560, 4
    ims = [i.resize((w, round(i.height * w / i.width))) for i in ims]
    h, rows = max(i.height for i in ims) + 44, -(-len(ims) // cols)
    fp = next((x for x in ("/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc") if Path(x).exists()), None)
    font = ImageFont.truetype(fp, 24) if fp else ImageFont.load_default()
    out = Image.new("RGB", (cols * w + (cols + 1) * 12, rows * h + 12), "white")
    g = ImageDraw.Draw(out)
    for n, (p, i) in enumerate(zip(ps, ims)):
        x, y = 12 + (n % cols) * (w + 12), 12 + (n // cols) * h
        g.text((x + 4, y + 2), "初期の配置" if p["proposal_id"] == "P000" else p["proposal_id"], fill="black", font=font)
        out.paste(i, (x, y + 36))
    f = (M.RUN31 / "figures" if e.name.startswith("nd31-") else Path(os.environ["PW31_EVAL"])) / f"layouts_{d}.png"
    f.parent.mkdir(parents=True, exist_ok=True)
    if f.exists():
        raise SystemExit("図がすでにある")
    out.save(f)
    print(f, len(ps), out.size)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 3 and a[0] in ("trace", "sheet"):
        {"trace": trace, "sheet": sheet}[a[0]](a[1], a[2])
    else:
        raise SystemExit(__doc__)
