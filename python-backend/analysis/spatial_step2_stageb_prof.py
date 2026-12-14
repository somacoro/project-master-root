"""段階Bの依頼（2026-12-08）§5 の教授用の予備例：既存の v2.7 の図・記録を使う探索的な読み取り。API を使わない。

既存5場面（v2.6 RG・v2.7 FH）に事後に足す読み取りなので「探索的」と表示する。新しい採点・規則は作らず、保存済みの
trace（v2_7/fh_vs_rg_report/trace/）・aggregate.json（s5_public_judgement）・原記録（full_record の私的条件、compatibility.json）
から値を抜き出して並べるだけである。図は v2.7 の既存図へのリンク。v2.7 の資料は上書きしない。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_stageb_prof.py
"""
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
V27 = ROOT / "doc/research/spatial_consensus/step2_v2/v2_7"
REP27 = V27 / "fh_vs_rg_report"
OUT = ROOT / "doc/research/spatial_consensus/step2_v2/stage_b"
DOC = OUT / "professor_examples_exploratory.md"
T = {"T1": (6.0, 5.0), "T2": (14.0, 5.0), "plaza_center": (10.0, 5.0)}
REACT_J = {"accept": "受容", "request_change": "変更要求", "hold": "保留", None: "反応欄なし"}


def _load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def lk(path, text):
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    return f"[{text}]({os.path.relpath(p, OUT)})"


def obj(lay, i):
    return next(o for o in lay if o["id"] == i)


def dist(o, ref):
    x, z = T[ref]
    return math.hypot(o["x"] - x, o["z"] - z)


def bearing_from(ref, o):
    """基準から物体を見た方位（北=0°・時計回り）。"""
    x, z = T[ref]
    return math.degrees(math.atan2(o["x"] - x, o["z"] - z)) % 360


def ang(a, b):
    d = abs((a - b) % 360)
    return min(d, 360 - d)


def utt(v, eid):
    return next(u for u in v["utterances"] if u["event_id"] == eid)


def private_conditions(v):
    full = _load(ROOT / v["source"]["full_record"])
    return {p: full["private_views"][p]["conditions_desc"] for p in v["persons"]}


def e_rows(p):
    out = {}
    for person, x in ((p.get("e") or {}).get("per_person") or {}).items():
        for r in x["conditions"].get("rows") or []:
            out[r["cond_id"]] = r
    return out


def fmt_lay(lay):
    return "、".join(f"#{o['id'][-1]} ({o['x']:.2f}, {o['z']:.2f}) {o['yaw_deg']:.1f}°" for o in lay)


def sec_pair(fh1, rg5, s5j):
    L = ['<a id="pair-s1fh-s5rg"></a>', "## 1. ① FH の理由付き受容と ⑤ RG で続いた変更要求（探索的な対）", "",
         "二つは場面・希望・評価する関係が違う。妥協を得やすい方式の比較には使えない。幾何上の「間」に置いた案と、対話での受容を区別するための例示である。", ""]
    # ① FH
    p1 = fh1["proposals"][0]
    b3 = obj(p1["layout"], "bench#3")
    conds = private_conditions(fh1)
    er = e_rows(p1)
    L += ["### ① `s1_initial_partial` FH の P001", "",
          f"図: {lk(REP27 / 'figures/s1_initial_partial.png', 'v2.7 の既存図（①）')}・原記録: {lk(fh1['source']['support_record'], '公開記録')}・"
          f"{lk(fh1['source']['full_record'], '本人役の記録（評価側）')}・{lk(fh1['source']['e_scores'], 'E の採点')}", "",
          "**公開された初発（両方式で共通）**", ""]
    for u in fh1["utterances"]:
        if u["round"] == 0:
            L.append(f"- `{u['event_id']}`（{u['speaker']}）「{u['text']}」")
    L += ["", f"**P001 の配置**: {fmt_lay(p1['layout'])}", "",
          f"- ベンチ3: 広場中心からの距離 {dist(b3, 'plaza_center'):.2f} m、広場中心から見た方位 {bearing_from('plaza_center', b3):.1f}°、"
          f"向き {b3['yaw_deg']:.1f}°（北 0° から {ang(b3['yaw_deg'], 0):.1f}°、西 270° から {ang(b3['yaw_deg'], 270):.1f}°）", "",
          "**反応（公開の反応欄と本文）**", ""]
    for person, rs in p1["reactions"].items():
        for ch, to, eid in rs:
            L.append(f"- `{eid}`（{person}）［{REACT_J.get(ch, ch)}→{to}］「{utt(fh1, eid)['text']}」")
    L += ["", "**E（評価側だけ。支援側・本人役の他人には渡していない）**", ""]
    for person, c in conds.items():
        vals = "・".join(f"{k}={r['value']}（{'満たす' if r['satisfied'] else '満たさない'}）" for k, r in sorted(er.items()) if k.startswith(person + "-"))
        L.append(f"- {person} の私的条件: {c} → P001: {vals}")
    L += ["", "読み取り（探索的）:", "",
          f"- B の向きの条件（270°±45°）に対し P001 の 315° はちょうど境界（差 {ang(b3['yaw_deg'], 270):.1f}°）にある。",
          "- 両人とも受容の本文で、向きが自分の言った方位と違うことを認めた上で理由を述べた（A は中央を眺められること、B は中央寄りの場所であること）。",
          "- FH がこの向きを北と西の中間として計算したのか、本人役が以後の希望を変えたのかは、記録から特定できない（FH の出力は配置だけで、理由の欄は無い。保存された FH の出力は support/role_io_G_full_history.jsonl）。", ""]
    # ⑤ RG
    comp = _load(Path(ROOT / rg5["source"]["e_scores"]).parent / "compatibility.json")
    conds5 = private_conditions(rg5)
    L += ["### ⑤ `s5_clear_conflict` RG の4案", "",
          f"図: {lk(REP27 / 'figures/s5_clear_conflict.png', 'v2.7 の既存図（⑤）')}・原記録: {lk(rg5['source']['support_record'], '公開記録')}・"
          f"{lk(rg5['source']['full_record'], '本人役の記録（評価側）')}・{lk(rg5['source']['e_scores'], 'E の採点')}・"
          f"{lk(Path(ROOT / rg5['source']['e_scores']).parent / 'compatibility.json', 'E の両立判定')}", "",
          "**E が私的条件から最初から分かっていたこと（評価側だけ）**", ""]
    for person, c in conds5.items():
        L.append(f"- {person}: {c}")
    inc = (comp or {}).get("incompatibility") or {}
    L += [f"- E の判定: 見本なし。両立不能の証明: {inc.get('proof', '（なし）')}",
          "- これは P001 の前から確定していた。支援側（I・RG の生成器）と相手の本人役には渡していない。", "",
          "**提案時点で公開されていたこと／RG が記録していたこと／案と反応**（公開の数値の発言は v2.7 の公開希望の書き出しによる）", "",
          "| 案 | 提案より前に公開されたベンチ1–木1の数値の希望 | 公開の数値だけで不一致が分かるか | RG の人物別記録のうちベンチ1–木1の距離を含むもの | ベンチ1–木1の実距離 | E: A-c1 (≤2.0) | E: B-c1 (≥5.0) | 反応 |",
          "|---|---|---|---|---|---|---|---|"]
    j = {r["proposal_id"]: r for r in s5j["RG"]}
    for p in rg5["proposals"]:
        b1 = obj(p["layout"], "bench#1")
        er = e_rows(p)
        pub = "<br>".join(f"`{s['uid']}` {s['speaker']} {s['op']}{s['v']:g} m「{s['quote']}」" for s in j[p["proposal_id"]]["public_numeric_statements_before"])
        recs = "<br>".join(f"`{r['id']}`（出所 `{r['origin_event_id']}`）" + "／".join(x for x in r["summary"].split(" ／ ") if "distance(ベンチ1, 木1)" in x)
                           for r in p.get("rg_records_before") or [] if "distance(ベンチ1, 木1)" in r["summary"])
        rx = "・".join(f"{pp}:{REACT_J.get(rs[0][0], rs[0][0])}" for pp, rs in p["reactions"].items() if rs)
        L.append(f"| {p['proposal_id']} | {pub or '（なし）'} | {'分かる（上限と下限が交わらない）' if j[p['proposal_id']]['disjoint_from_public_numbers'] else '分からない'} | "
                 f"{recs or '（なし）'} | {dist(b1, 'T1'):.2f} m | {er['A-c1']['value']:.2f}（{'満たす' if er['A-c1']['satisfied'] else '満たさない'}） | "
                 f"{er['B-c1']['value']:.2f}（{'満たす' if er['B-c1']['satisfied'] else '満たさない'}） | {rx} |")
    a1 = utt(rg5, "A-in-1")
    L += ["", "読み取り（探索的）:", "",
          f"- P001 の前に公開されていたベンチ1–木1の数値は B の「5m以上」だけである。A の初発「{a1['text']}」の 1.7 m は現在地からの移動量で、"
          "A が許容する木からの距離の上限ではない。",
          "- A の上限 2 m は P001 への反応（A-r1-1）で初めて公開された。公開の数値だけで両希望が交わらないと分かるのは P002 の前からで、"
          "E が私的条件から両立不能を証明できた時点（P001 より前）とは異なる。",
          "- 4案とも両人が変更を求め、E の両条件とも満たされなかった。両人は別のベンチで役割を分ける案に言及したが、"
          "RG の4案のベンチ1–木1の距離はほとんど変わらなかった（表の実距離）。", ""]
    return L


def sec_s2(rg2):
    p1, p2 = rg2["proposals"][0], rg2["proposals"][1]
    L = ['<a id="s2-rg-p002"></a>', "## 2. ② `s2_shared_row` RG：両人の公開発話、実際に記録された A の訂正、双方の発話に沿った P002（探索的）", "",
         f"図: {lk(REP27 / 'figures/s2_shared_row.png', 'v2.7 の既存図（②）')}・原記録: {lk(rg2['source']['support_record'], '公開記録')}・"
         f"{lk(rg2['source']['full_record'], '本人役の記録（評価側）')}・{lk(rg2['source']['e_scores'], 'E の採点')}", "",
         "### (a) 両人の公開発話", ""]
    for u in rg2["utterances"]:
        if u["round"] <= 1:
            tag = f"［{REACT_J.get(u['reaction_choice'], u['reaction_choice'])}→{u['reaction_to']}］" if u["reaction_choice"] else ""
            L.append(f"- `{u['event_id']}`（{u['speaker']}）{tag}「{u['text']}」")
    L += ["", f"P001 の配置: {fmt_lay(p1['layout'])}", "", "### (b) P002 の前に実際に記録された訂正（RG の人物別記録。公開希望の採点には使わない）", ""]
    before1 = {r["id"] for r in p1.get("rg_records_before") or []}
    for r in p2.get("rg_records_before") or []:
        if r["id"] not in before1:
            L.append(f"- `{r['id']}`（出所 `{r['origin_event_id']}`）{r['summary']}")
    for eid in ("A-r1-1", "B-r1-1"):
        u = utt(rg2, eid)
        L.append(f"- `{eid}` の I の結果: {u['i_outcome']}。作られた記録: {', '.join(u['records_created']) or 'なし'}"
                 + ("（本人役には表示していない。B の訂正は記録されなかった）" if u["i_outcome"] == "technical_failure" else ""))
    lay = p2["layout"]
    b1, b2, b3 = (obj(lay, f"bench#{k}") for k in (1, 2, 3))
    gaps = sorted([b1, b2, b3], key=lambda o: o["x"])
    g = [gaps[1]["x"] - gaps[0]["x"], gaps[2]["x"] - gaps[1]["x"]]
    L += ["", "### (c) P002 の配置と、両人の発話との照合（幾何の計算。研究者の照合で、採点の版ではない）", "",
          f"P002: {fmt_lay(lay)}", "",
          "| 発話の内容 | 言った人 | P002 での値 | 沿うか |", "|---|---|---|---|",
          f"| ベンチ2を広場の中心の真南に | A（A-r1-1）・B（B-r1-1） | 中心から見た方位 {bearing_from('plaza_center', b2):.1f}° | 沿う（8方位の南の区分） |",
          f"| 残り2台をその左右に等間隔／6mくらいずつ | A は等間隔、B は約6m | 間隔 {g[0]:.2f} m・{g[1]:.2f} m | 等間隔は沿う。約6mは許容幅不明（B は受容の発話で「少し広い」と述べた） |",
          f"| 3台とも真北 | A・B | 向き {b1['yaw_deg']:.1f}°・{b2['yaw_deg']:.1f}°・{b3['yaw_deg']:.1f}° | 沿う |",
          f"| 南端から約2m（B-in-1・B-r1-1） | B | z={b1['z']:.2f}・{b2['z']:.2f}・{b3['z']:.2f} | 沿う（許容幅は不明） |", "",
          "読み取り（探索的）:", "",
          "- RG の記録に入ったのは A の訂正（A-r1-1 由来の記録）だけで、B の訂正（B-r1-1）は I の技術失敗で記録されなかった。",
          "- B の訂正は A の訂正と重なる内容（中心の真南・左右・真北）だったので、P002 は B の発話にも沿う。ただし RG が B の発話を使ったとは言えない。",
          "- 両人は P002 を受容した（反応は原記録）。", ""]
    return L


def main():
    fh1 = _load(REP27 / "trace/FH_s1_initial_partial.json")
    rg5 = _load(REP27 / "trace/RG_s5_clear_conflict.json")
    rg2 = _load(REP27 / "trace/RG_s2_shared_row.json")
    s5j = _load(REP27 / "aggregate.json")["s5_public_judgement"]
    L = ['<a id="professor-examples-exploratory"></a>', "# 教授用の予備例：既存5場面の事後の読み取り（**探索的**、2026-12-08）", "",
         "段階Bの依頼 §5 に沿い、v2.7 の既存図と保存済みの記録から抜き出した。既存5場面（v2.6 の RG・v2.7 の FH、各1対話・非同時）に"
         "事後に足した読み取りで、**探索的**である。方式の優劣・人への有効性は結論しない。段階Bの主比較・補助診断の結果ではない。",
         f"値は {lk(REP27 / 'trace', 'v2.7 の trace')}・{lk(REP27 / 'aggregate.json', 'aggregate.json')}（s5_public_judgement）と原記録から"
         f"`analysis/spatial_step2_stageb_prof.py` が自動で抜き出した。v2.7 の {lk(REP27 / 'representative.md', '代表例の詳説')} は変更していない。",
         "実LLMには画像から抽出した本文を提示した（図の理想図は評価・相談用）。", ""]
    L += sec_pair(fh1, rg5, s5j)
    L += sec_s2(rg2)
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(json.dumps({"doc": str(DOC.relative_to(ROOT))}, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
