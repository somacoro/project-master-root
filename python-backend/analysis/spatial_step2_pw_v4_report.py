"""pw-dev-v4（2026-12-14）の図。保存結果（v4/runs/pw-v4-20261214a）から作る。API は使わない。

  python analysis/spatial_step2_pw_v4_report.py
出力: pref_weights/v4/report/figures/（すべて研究者用。評価側の値を含む図は、本人役・支援側の入力に使わない）
  v4_1_priority36_grid.png          … 4条件×3発話条件について A・B・E の次案選択を並べた一覧（同じ色＝同じ案）
  v4_2_trace_lsite_seats.png        … 代表例の追跡: 優先発話 → 重み → 人物別の推定効用 → 集約 → 共有案 → 編集後の量（L字型・座席優先）
  v4_3_physical_estimated_simulated.png … 重点項目の物理量・他者の希望・推定効用・模擬効用を分けた表（模擬効用は評価側の値）
  v4_4_layouts_changed_unchanged.png … 選択が変わった例（L字型・座席優先）と変わらなかった例（境南）の配置図
  v4_5_tie_and_restore.png          … 東西二広場: 同点規則と「元に戻して」の読み分けで、復元される芝生が変わる例
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ.setdefault("PLAZA_API_DISABLED", "1")

import spatial_step2_pw_report as RP  # noqa: E402
import spatial_step2_pw_v3_report as V3R  # noqa: E402
import spatial_step2_pw_v4 as V4  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3 import candgen3 as CG  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene  # noqa: E402

C = RP.C
FIG = V4.OUT / "report" / "figures"
SUP, EVD, AUD = V4.SUP, V4.EVD, V4.AUD
UJA = {"U0_none": "① 優先の明示なし", "U1_lawn_first": "② 芝生優先", "U2_seats_first": "③ 座席優先"}
JA = {"lawn_area": "芝生", "event_area": "イベント", "seats": "座席", "rest_seats": "木の近く"}
CH = {"improve": "改善", "maintain": "維持", "worsen": "悪化", None: "—"}
TILE = ["#dbe9fb", "#fde3d5", "#d6f3ea", "#fdf0cf"]


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def case(ck, uk):
    return load(SUP / "priority" / f"case_{ck}__{uk}.json")


def short_ops(t):
    return t.replace("bench#", "ベンチ").replace("@", "＠").replace("、", "・")


def fig_grid(plt):
    from matplotlib.patches import Rectangle
    fig, ax = plt.subplots(figsize=(15.5, 8.6))
    ax.set_xlim(0, 3.62)
    ax.set_ylim(0, 4.25)
    ax.axis("off")
    for j, uk in enumerate(UJA):
        ax.text(0.62 + j + 0.5, 4.12, UJA[uk], ha="center", va="center", fontsize=11, color=C["text"], weight="bold")
    for i, (ck, c) in enumerate(V4.CONDS.items()):
        y0 = 3 - i
        distinct = []
        cells = {uk: case(ck, uk) for uk in UJA}
        for uk in UJA:
            for m in V4.MODES:
                ch = cells[uk]["modes"][m]["shared"]["chosen"]
                if ch not in distinct:
                    distinct.append(ch)
        n = cells["U0_none"]["candidates"]["n"]
        b = cells["U0_none"]["base"]["features"]
        ax.text(0.02, y0 + 0.62, c["label"], fontsize=10.5, color=C["text"], weight="bold", va="center")
        ax.text(0.02, y0 + 0.36, f"対象 {c['target']}・他者 {c['other']}\n候補 {n:,} 件（3発話条件で同じ集合）\n基準案 P001: 芝生 {b['lawn_area']:.1f}・座席 {b['seats']}\nイベント {b['event_area']:.1f}・木の近く {b['rest_seats']}",
                fontsize=7.4, color=C["text2"], va="center", linespacing=1.5)
        for j, uk in enumerate(UJA):
            cs = cells[uk]
            for k, m in enumerate(V4.MODES):
                md = cs["modes"][m]
                ch = md["shared"]["chosen"]
                x0, yy = 0.62 + j, y0 + 0.66 - k * 0.31
                ax.add_patch(Rectangle((x0 + 0.01, yy - 0.01), 0.97, 0.29, facecolor=TILE[distinct.index(ch) % len(TILE)], edgecolor="white", lw=1.5))
                w = md["weights"][c["target"]]
                f = md["applied_independently"]["features_after"]
                ax.text(x0 + 0.03, yy + 0.205, f"{m}  重み 芝生 {w['lawn_area']:.3f}・座席 {w['seats']:.3f}", fontsize=7.6, color=C["text"], va="center", weight="bold")
                ax.text(x0 + 0.03, yy + 0.125, f"{ch}: {short_ops(md['shared']['ops_text'])}", fontsize=6.6, color=C["text"], va="center")
                ax.text(x0 + 0.03, yy + 0.045, f"芝生 {f['lawn_area']:.1f}・座席 {f['seats']}・イベント {f['event_area']:.1f}・木の近く {f['rest_seats']}"
                        + (f"  同点 {md['shared']['n_ties']}" if md["shared"]["n_ties"] > 1 else ""), fontsize=6.8, color=C["text2"], va="center")
        ax.plot([0, 3.62], [y0 - 0.03, y0 - 0.03], color="#dddddd", lw=0.8)
    fig.suptitle("優先発話だけを変えた 36 通りの次案選択（4条件×3発話条件×3方式）。同じ色＝その条件の中で同じ案。A 等重み、B 発話によるベイズ更新、E 固定順位重み\n"
                 "既に結果を確認した場面・候補を使う探索的な機構分析（独立した 36 標本ではない）。① では優先の証拠がないので 3 方式の重みが同じになる（構成上の帰結）",
                 fontsize=9.5, x=0.01, ha="left", y=0.995)
    fig.savefig(FIG / "v4_1_priority36_grid.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_trace(plt):
    ck = "LS_normal"
    c = V4.CONDS[ck]
    cs = case(ck, "U2_seats_first")
    c0 = case(ck, "U0_none")
    ps = load(SUP / "priority" / f"pairs_and_sweep_{ck}.json")
    pair = ps["pair_analysis"]["pairs"][0]
    sw = ps["artificial_weight_sweep"]
    fig = plt.figure(figsize=(16.5, 8.4))
    gs = fig.add_gridspec(2, 3, width_ratios=[1.25, 1.0, 1.0], height_ratios=[1.0, 1.0], hspace=0.42, wspace=0.28)
    ax = fig.add_subplot(gs[:, 0])
    ax.axis("off")
    st = next(s for s in cs["utterance_trace"] if s["utterance_id"] == c["uid"])
    chg = st["record_changed"][c["target"]]
    post = cs["modes"]["B"]["posterior"]
    lines = ["1. 公開発話（PA・2巡目、基準案 P001）", f"   「{st['text']}」", "",
             "2. 抽出された証拠（限定日本語の規則 C1）", f"   重要度の比較: {JA[st['events'][0]['comparison']['preferred']]} ≻ {JA[st['events'][0]['comparison']['over']]}（継続的）", "",
             "3. 人物別の記録（PA）の変更前後", f"   比較: {'なし' if not chg['comparisons']['before'] else chg['comparisons']['before']} → 座席 ≻ 芝生（有効）",
             f"   期待重み B: 芝生 {chg['weights_B']['before']['lawn_area']:.3f}／座席 {chg['weights_B']['before']['seats']:.3f} → 芝生 {chg['weights_B']['after']['lawn_area']:.3f}／座席 {chg['weights_B']['after']['seats']:.3f}",
             "   希望（芝生＝南側の芝生領域、座席＝敷地全体）は変わらない。PB の記録も変わらない", "",
             "4. 重み仮説と事後分布（B）", f"   格子 {post['grid_step']} の {post['n_hypotheses']} 仮説・一様事前。尤度 w_座席/(w_座席+w_芝生)",
             f"   座席＞芝生 の仮説の事後確率 {post['posterior_mass_preferred_gt_over']['seats>lawn_area']:.3f}",
             "   E は順位だけから 座席 2/3・芝生 1/3、A は 1/2・1/2", "",
             "5. 候補（340 件。3発話条件で同じ集合）の採点", f"   x = {pair['x']}: {short_ops(pair['x_ops'])}", f"       座席 {pair['x_features']['seats']}・イベント {pair['x_features']['event_area']}・芝生 {pair['x_features']['lawn_area']}",
             f"   y = {pair['y']}: {short_ops(pair['y_ops'])}", f"       座席 {pair['y_features']['seats']}・イベント {pair['y_features']['event_area']}・芝生 {pair['y_features']['lawn_area']}",
             "   PA はどの重みでも x の方が高い（芝生は同じで座席が多い）。PB は y の方が高い", "",
             "6. 共有案の選択（F＝平均＋滑らかな最大、M＝編集費用）", f"   A: {cs['modes']['A']['shared']['chosen']}（y）、B・E: {cs['modes']['B']['shared']['chosen']}（x）",
             f"   PA 単独の第一候補は 3 方式とも {cs['modes']['A']['alone']['PA']['chosen']}（同点 {cs['modes']['A']['alone']['PA']['n_ties']} 件）", "",
             "7. 方式ごとの独立適用（同じ P001 から）", "   3 方式とも適用成功・特徴量と配置の指紋が候補と一致・幾何違反 0",
             f"   A: 座席 6→{cs['modes']['A']['applied_independently']['features_after']['seats']}・イベント 511.25→{cs['modes']['A']['applied_independently']['features_after']['event_area']}",
             f"   B・E: 座席 6→{cs['modes']['B']['applied_independently']['features_after']['seats']}・イベント 511.25→{cs['modes']['B']['applied_independently']['features_after']['event_area']}"]
    ax.text(0, 1, "\n".join(lines), fontsize=8.1, va="top", transform=ax.transAxes, color=C["text"], linespacing=1.45)
    rows = [r for r in pair["rows"] if r["utterance_condition"] in ("U0_none", "U1_lawn_first", "U2_seats_first") and not (r["utterance_condition"] != "U0_none" and r["mode"] == "A")]
    rows = [r for r in rows if not (r["utterance_condition"] == "U0_none" and r["mode"] != "A")]
    labs = ["A・①\n座席 0.50"] + [f"{r['mode']}・{'②' if r['utterance_condition'] == 'U1_lawn_first' else '③'}\n座席 {r['target_weights']['seats']:.2f}" for r in rows[1:]]
    order = sorted(range(len(rows)), key=lambda i: rows[i]["target_weights"]["seats"])
    xs = list(range(len(rows)))
    a1 = fig.add_subplot(gs[0, 1])
    a1.bar([x - 0.2 for x in xs], [rows[i]["U_target"]["x_minus_y"] for i in order], width=0.38, color=C["blue"], label="PA（対象者）: U(x)−U(y)")
    a1.bar([x + 0.2 for x in xs], [rows[i]["U_other"]["x_minus_y"] for i in order], width=0.38, color=C["orange"], label="PB（他者）: U(x)−U(y)")
    a1.axhline(0, color="#888888", lw=0.8)
    a1.set_xticks(xs)
    a1.set_xticklabels([labs[i] for i in order], fontsize=7.2)
    a1.set_title("人物別の推定効用の差（x − y）\nPA の符号は変わらず、大きさだけが変わる", fontsize=8.4, loc="left")
    a1.set_ylim(-0.045, 0.1)
    a1.legend(fontsize=7.2, frameon=False, loc="upper left")
    a2 = fig.add_subplot(gs[0, 2])
    d = [rows[i]["F_plus_M"]["x_minus_y"] for i in order]
    a2.bar(xs, d, width=0.55, color=[C["aqua"] if v < 0 else "#bbbbbb" for v in d])
    a2.axhline(0, color="#888888", lw=0.8)
    for x, v in zip(xs, d):
        a2.text(x, v + (0.0015 if v >= 0 else -0.0015), "y を選択" if v > 0 else "x を選択", ha="center", va="bottom" if v >= 0 else "top", fontsize=7.4, color=C["text"])
    a2.set_xticks(xs)
    a2.set_xticklabels([labs[i] for i in order], fontsize=7.2)
    a2.set_ylim(min(d) - 0.008, max(d) + 0.008)
    a2.set_title("集約後の費用 F＋M の差（x − y）\n小さい方を選ぶ（正なら y、負なら x）", fontsize=8.4, loc="left")
    a3 = fig.add_subplot(gs[1, 1:])
    t = [r["share_of_lawn_area"] for r in sw["rows"]]
    ids = sorted(set(r["shared"] for r in sw["rows"]))
    a3.step(t, [ids.index(r["shared"]) for r in sw["rows"]], where="mid", color=C["violet"], lw=1.6)
    a3.set_yticks(range(len(ids)))
    a3.set_yticklabels([f"{i}（{'x' if i == pair['x'] else 'y' if i == pair['y'] else '他'}）" for i in ids], fontsize=7.6)
    for lab, w, col in (("A 0.500", 0.5, "#555555"), ("B② 0.633", 0.6333, C["blue"]), ("E② 0.667", 0.6667, C["blue"]), ("B③ 0.367", 0.3667, C["orange"]), ("E③ 0.333", 0.3333, C["orange"])):
        a3.axvline(w, color=col, lw=0.9, ls=(0, (3, 2)))
        a3.text(w, len(ids) - 0.55, lab, rotation=90, fontsize=7, color=col, ha="right", va="top")
    s0 = sw["switches_shared"][0]["between"] if sw["switches_shared"] else None
    a3.set_xlabel("PA の芝生の重みの比（座席＝1−比）", fontsize=8)
    a3.set_title(f"【人工的な重みの掃引（本人の推定値ではない）】共有の第一候補は比 {s0[0]}〜{s0[1]} の間で切り替わる\n"
                 f"破線＝実際の公開発話から得た重み（A・B・E）。PA 単独の第一候補は全域で {sw['alone_choices'][0]}", fontsize=8.4, loc="left")
    a3.set_ylim(-0.5, len(ids) - 0.3)
    fig.suptitle("代表例の追跡（L字型・通常形・③ 座席優先）: 優先発話 → 証拠 → 記録 → 重み → 人物別の推定効用 → 集約 → 共有案 → 編集結果\n"
                 "本人の中の順位（x ≻ y）が同じでも、効用差の大きさで共有案が変わる例。探索的な機構分析（既に結果を確認した場面・候補）", fontsize=9.3, x=0.01, ha="left", y=0.995)
    fig.savefig(FIG / "v4_2_trace_lsite_seats.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def table_rows():
    """36 通りを、同じ選択をまとめて行にする（条件 × 発話条件 × {A, B・E}）。"""
    tab = load(SUP / "priority" / "priority36_table.json")["rows"]
    ev = load(EVD / "priority" / "evaluation36.json")["conditions"]
    out = []
    for ck, c in V4.CONDS.items():
        for uk in UJA:
            rs = [r for r in tab if r["condition"] == ck and r["utterance_condition"] == uk]
            groups = {}
            for r in rs:
                groups.setdefault(r["shared_choice"], []).append(r)
            for ch, g in groups.items():
                r = g[0]
                e = ev[ck]["selections"][f"{uk}:{r['mode']}"]
                out.append({"cond": c["label"], "utt": UJA[uk], "modes": "・".join(x["mode"] for x in g), "row": r, "eval": e, "target": c["target"], "other": c["other"], "uk": uk})
    return out


def fig_table(plt):
    from matplotlib.patches import Rectangle
    rows = table_rows()
    cols = ["条件", "発話条件", "方式", "重点項目の物理量\n（P001→次案）", "本人の他の公開希望", "他者の評価できる公開希望", "段階", "推定効用（各自の重み）\n本人／他者", "模擬効用の変化 vs P001\n（評価側）本人／他者", "受容"]
    widths = [0.1, 0.09, 0.05, 0.16, 0.13, 0.17, 0.055, 0.095, 0.11, 0.04]
    fig = plt.figure(figsize=(19.0, 0.72 * len(rows) + 1.9))
    ax = fig.add_axes([0.01, 0.01, 0.98, 0.9])
    ax.axis("off")
    xs = [sum(widths[:i]) for i in range(len(widths))]
    h = 1.0 / (len(rows) + 1.2)
    y = 1.0 - h * 0.5
    for x, cn in zip(xs, cols):
        ax.text(x + 0.003, y, cn, fontsize=8.2, weight="bold", va="center", color=C["text"], transform=ax.transAxes, linespacing=1.3)
    y -= h * 1.1

    def wtxt(ws, who=True):
        out = []
        for w in ws:
            sc = "" if w["scope_key"] == "site" else "（" + w["scope_key"].split(":")[-1].replace("R_lawn_s", "南の芝生") + "）"
            out.append(f"{w['person'] + ' ' if who else ''}{JA[w['item']]}{sc} {w['base_value']:g}→{w['value']:g} {CH[w['change']]}")
        return "\n".join(out) or "—"
    for i, t in enumerate(rows):
        r, e = t["row"], t["eval"]
        if i % 2 == 0:
            ax.add_patch(Rectangle((0, y - h * 0.5), 1, h, facecolor="#f5f5f5", edgecolor="none", transform=ax.transAxes))
        if r["m1_focus"] is not None:
            f_txt = wtxt(r["m1_focus"], who=False)
        else:
            f_txt = "（重点を仮定しない）\n" + wtxt(r["m1_no_focus_both_items"], who=False)
        own = "—" if r["m2_own_other_wishes"] is None else wtxt(r["m2_own_other_wishes"], who=False)
        lv = "—" if not r["levels"] else ("・".join(k for k in ("L1", "L2", "L3") if r["levels"][k]) or "なし")
        u = r["m4_estimated_U_own_weights"]
        sim = "\n".join(f"{ps.replace('lsite_sim', 'L字型の設定')}: {d[t['target']]['dU_vs_base']:+.3f}／{d[t['other']]['dU_vs_base']:+.3f}" for ps, d in e.items())
        vals = [t["cond"], t["utt"], t["modes"], f_txt, own, wtxt(r["m3_others_wishes"]), lv, f"{u[t['target']]:.3f}／{u[t['other']]:.3f}", sim, "未評価"]
        for x, v in zip(xs, vals):
            ax.text(x + 0.003, y, v, fontsize=7.3, va="center", color=C["text"], transform=ax.transAxes, linespacing=1.35)
        y -= h
    fig.suptitle("重点項目の物理量・本人の他の希望・他者の希望・推定効用・模擬効用を分けた表（36 通りを、同じ案を選んだ方式でまとめた 16 行）。段階 L1＝重点項目が改善、L2＝L1＋他者の評価できる希望を全て維持、L3＝L2＋本人の非重点項目も維持\n"
                 "推定効用は各方式が自分の重みで出した値（方式間で重みが違うので、大小だけで優劣を言わない）。模擬効用は評価側の既存の設定（発話条件・方式で変えていない。境南は PS_a・PS_b の 2 通り）\n"
                 "未確定で保留中の希望（L字型 PB の「中央にも座席」）は達成・維持に数えず、表に入れていない。受容・満足は、本人役の反応がないので未評価", fontsize=8.8, x=0.01, ha="left", y=0.995)
    fig.savefig(FIG / "v4_3_physical_estimated_simulated.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_layouts(plt):
    envs = V4.V3.env_table()
    ls, sk = EnvScene(envs["lsite_TBG"][0]), EnvScene(envs["sakai_v3"][0])
    cL, cS = case("LS_normal", "U2_seats_first"), case("SK_normal", "U2_seats_first")
    v3L = load(V4.V3RUN / "support" / "candgen" / "run_LS_TBG.json")
    v3S = load(V4.V3RUN / "support" / "candgen" / "run_SK_v3slots_from_same_P001.json")
    fig, axs = plt.subplots(2, 3, figsize=(16.5, 11.2), gridspec_kw={"height_ratios": [0.82, 1.0]})
    V3R.draw_env(axs[0][0], ls, SW.State.from_json(v3L["rounds"][0]["state_after"]), "L字型・基準案 P001", slots=None)
    a, b = cL["modes"]["A"], cL["modes"]["B"]
    V3R.draw_env(axs[0][1], ls, SW.State.from_json(a["applied_independently"]["state_after"]), f"③ 座席優先・A（等重み）: {a['shared']['chosen']}\n{short_ops(a['shared']['ops_text'])}", slots=None)
    V3R.draw_env(axs[0][2], ls, SW.State.from_json(b["applied_independently"]["state_after"]), f"③ 座席優先・B・E: {b['shared']['chosen']}\n{short_ops(b['shared']['ops_text'])}", slots=None)
    V3R.draw_env(axs[1][0], sk, SW.State.from_json(v3S["rounds"][0]["state_after"]), "境南（近似）・基準案 P001", slots=None)
    s = cS["modes"]["B"]
    V3R.draw_env(axs[1][1], sk, SW.State.from_json(s["applied_independently"]["state_after"]),
                 f"①②③・A・B・E の 9 通りすべて同じ案: {s['shared']['chosen']}\n{short_ops(s['shared']['ops_text'])}（同点 {s['shared']['n_ties']} 件の代表）", slots=None)
    axs[1][2].axis("off")
    t = cS["focus_tally"]
    tl = case("SK_normal", "U1_lawn_first")["focus_tally"]
    axs[1][2].text(0, 0.98, "\n".join([
        "変わった例（上段・L字型）", " ③ 座席優先で、B・E はベンチを 2 台追加（座席 6→12）、", "   A はベンチ 1 台追加＋1 台移動（座席 6→9）。",
        " PB のイベント空間は A で 511.25→530.5（改善）、", "   B・E で 511.25→491.5（悪化）。", " PA 単独の第一候補は 3 方式とも同じ。", "",
        "変わらなかった例（下段・境南）", f" ② 芝生優先: 芝生を増やせる候補が {tl['n_L1_focus_improves']}/{tl['n_candidates']:,} 件", "   （P001 で芝生は上限付近 727.5/729）。重みを変えても",
        "   芝生で差がつかない。", f" ③ 座席優先: 座席を増やせる候補は {t['n_L1_focus_improves']}/{t['n_candidates']:,} 件、", f"   他者の希望も本人の芝生も保つ候補は {t['n_L3_and_own_nonfocus_maintained']} 件。",
        "   A（等重み）でも同じ案が首位なので、B・E の追加の", "   効果は 0。", " 人工的な重みの掃引でも 0.05〜0.95 の全域で同じ案。", "",
        "候補集合内で見つからないことは、物理的な両立不能を", "意味しない（1 案最大 2 編集・置き場と形の候補の範囲）。"]), fontsize=8.6, va="top", transform=axs[1][2].transAxes, color=C["text"], linespacing=1.5)
    fig.suptitle("選択が変わった例と変わらなかった例の配置図（各方式の選択案を、同じ基準配置 P001 から独立に適用した結果）。△ 出入口、◇ 周辺の目印。探索的な機構分析", fontsize=9.5, x=0.01, ha="left", y=0.995)
    fig.tight_layout(rect=(0, 0, 1, 0.975))
    fig.savefig(FIG / "v4_4_layouts_changed_unchanged.png", dpi=140, bbox_inches="tight")
    plt.close(fig)


def fig_tie_restore(plt):
    sid = "sk_split_path"
    S0 = V4.V2.saved(sid)
    scene = S0["scene"]
    p2 = V4.V3.constructed_p2(S0, "R_lawn_w")
    st2 = SW.State.from_json(p2["state"])
    c3, _ = CG.generate(scene, st2, "P3_", 2, None, "P002")
    by = {c["cand_id"]: c for c in c3}
    tie = load(AUD / "tie_summary.json")["scenes"][sid]["seqs"]["Q_T_this_turn_only"]
    rs = load(SUP / "local" / "restore_aspects.json")["cases"]
    leg, pre = tie["P003"]["legacy"]["B"], tie["P003"]["prereg"]["B"]
    fig, axs = plt.subplots(1, 4, figsize=(19.0, 5.6))
    RP.draw_state(axs[0], scene, SW.State.from_json(S0["by_id"]["C2_000"]["state"]), "P001（西の芝生 mid・東 small）")
    RP.draw_state(axs[1], scene, st2, "P002（構成した文脈）: 西の芝生を small に＋ベンチ 1 台\n→ G4「ベンチを少し減らしてでも芝生を元に戻してほしい」")
    RP.draw_state(axs[2], scene, SW.State.from_json(by[leg["chosen"]]["state"]), f"P003・候補順（v3 で実際に使った処理）: {leg['chosen']}\n{short_ops(leg['ops_text'])}（東を広げて面積を回復）")
    RP.draw_state(axs[3], scene, SW.State.from_json(by[pre["chosen"]]["state"]), f"P003・事前保存の同点規則: {pre['chosen']}\n{short_ops(pre['ops_text'])}（西を元の形に戻す）")
    t1 = rs["T1_unspecified"]["selection"]
    fig.suptitle(f"東西二広場: 「元に戻して」を水準（最大のまとまりの面積）で判定すると、東を広げる案と西を戻す案は同点 {leg['n_ties']} 件に入り、同点規則で復元される芝生が変わる。"
                 f"4 項目の値・操作目標の達成・評価側の判定は両規則で同じ。\n復元の読みを「形・場所」にすると、同点規則によらず西を戻す案になる（同点 {t1['shape_if_identifiable|candidate_order']['n_ties']} 件）。"
                 "事前条件との差に関する事後の感度確認と、開発版の読み分けの確認", fontsize=9.2, x=0.01, ha="left", y=1.0)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIG / "v4_5_tie_and_restore.png", dpi=140, bbox_inches="tight")
    plt.close(fig)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    plt = RP._plt()
    fig_grid(plt)
    fig_trace(plt)
    fig_table(plt)
    fig_layouts(plt)
    fig_tie_restore(plt)
    print("figures:", sorted(p.name for p in FIG.glob("*.png")))


if __name__ == "__main__":
    main()
