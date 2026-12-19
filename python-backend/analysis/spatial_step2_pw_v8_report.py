"""pw-dev-v8 の図。保存済みの記録と集計から描くだけで、送信・再採点はしない。

  v8_fig1_pipeline.png     … 公開情報と非公開情報を含む処理の全体図（模式図）
  v8_fig2_lsite_items.png  … L字型の 2 項目条件・3 項目条件: PB の重み、PB の効用（案 x・y）、総費用の差と共有案（v7 の統制診断の保存値）
  v8_fig3_r2b_seats.png    … r2B: 提示案ごとの座席数、G4 の十分性の基準量（S-current・S-first）、G3・G4 の発話、4 時点の推定効用（v8 の診断）
出力: doc/research/spatial_consensus/step2_v2/pref_weights/v8/report/figures/
"""
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]

import spatial_step2_pw_report as RP  # noqa: E402
import spatial_step2_pw_v8 as V8  # noqa: E402

sys.argv = _ARGV
V7 = V8.V7
FIG = V8.OUT8 / "report" / "figures"
C = RP.C
load = V8.load
ITEM_JA = {"event_area": "イベント面積", "rest_seats": "東の木の近くの席", "seats": "全域の座席"}
ITEM_COL = {"event_area": C["blue"], "rest_seats": C["green"], "seats": C["orange"]}
PLAN_COL = {"x": C["violet"], "y": C["aqua"]}


def smoothmax(v, tau=0.05):
    m = max(v)
    return m + tau * math.log(sum(math.exp((x - m) / tau) for x in v))


# ------------------------------------------------------------------------------------ 図1: 処理の全体図
def fig_pipeline(plt):
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
    fig, ax = plt.subplots(figsize=(13.2, 6.6))
    ax.set_xlim(0, 132)
    ax.set_ylim(0, 66.5)
    ax.axis("off")
    pub, prv, evl = "#e8f1fc", "#fdeee6", "#efefef"

    def box(x, y, w, h, text, face, edge="#8a8a8a", fs=8.2, bold=False, hatch=None):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.2,rounding_size=1.0", facecolor=face, edgecolor=edge, linewidth=0.9, hatch=hatch))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=C["text"], fontweight="bold" if bold else None, linespacing=1.35)

    def arrow(p, q, style="-|>", col="#555555", ls="-", rad=0.0):
        ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=11, color=col, linewidth=1.1, linestyle=ls, connectionstyle=f"arc3,rad={rad}"))

    def poly(pts, col="#555555", ls="-"):
        xs, ys = [q[0] for q in pts[:-1]], [q[1] for q in pts[:-1]]
        ax.plot(xs, ys, color=col, linewidth=1.1, linestyle=ls, solid_capstyle="round")
        arrow(pts[-2], pts[-1], col=col, ls=ls)

    # 役割の帯
    for x, w, lab in ((1, 27, "本人役（各人。実験では LLM）"), (30, 73, "支援側（公開情報だけを受け取る）"), (105, 26, "評価側（結果を支援側へ戻さない）")):
        ax.add_patch(Rectangle((x, 1), w, 61, facecolor="none", edgecolor="#c9c9c9", linewidth=0.9, linestyle=(0, (4, 3))))
        ax.text(x + w / 2, 63.6, lab, ha="center", va="center", fontsize=9.2, color=C["text"], fontweight="bold")
    # 本人役
    box(3, 46, 23, 11, "私的な根拠\n理想図・説明・私的条件\n（本人と評価側だけ）", prv, edge=C["orange"])
    box(3, 29, 23, 10, "公開の発話\n希望・依頼・比較・反応", pub, edge=C["blue"])
    box(3, 6, 23, 11, "提示された共有案を見る\n変更点・公開の数量・配置図", pub, edge=C["blue"])
    arrow((14.5, 46), (14.5, 39.4))
    arrow((14.5, 17.4), (14.5, 28.6))
    # 支援側（上段: 発話から効用まで）
    box(32, 47, 15, 10, "意味の抽出 I′\n（言語モデル）\n証拠 17 種", pub, edge=C["blue"])
    box(50, 47, 14, 10, "検証と変換\n違反は適用せず\n確認待ち", pub, edge=C["blue"])
    box(67, 44, 17, 13, "人物別の記録\n希望（項目・範囲・向き）\n比較・十分性\n操作目標・反応", pub, edge=C["blue"], bold=False)
    box(87, 47, 15, 10, "重み\n等重み A\nベイズ更新 B・順位重み E", pub, edge=C["blue"])
    arrow((26.4, 36.5), (32, 50), rad=-0.12)
    arrow((47.4, 52), (49.8, 52))
    arrow((64.4, 52), (66.8, 52))
    arrow((84.4, 52), (86.8, 52))
    # 支援側（下段: 候補と選択）
    box(32, 24, 17, 12, "公開の配置と編集規則\n（置き場・形の候補\n最大 2 編集）", pub, edge=C["blue"])
    box(52, 24, 17, 12, "候補集合の生成\n重複除去・幾何制約\n重みは使わない", pub, edge=C["blue"], bold=True)
    box(72, 24, 14, 12, "満足度と\n人物の効用\ns・U（十分性）", pub, edge=C["blue"])
    box(89, 24, 13, 12, "人物間の集約\n編集費用\n選択の鍵", pub, edge=C["blue"])
    arrow((49.4, 30), (51.8, 30))
    arrow((69.4, 30), (71.8, 30))
    arrow((86.4, 30), (88.8, 30))
    arrow((75.5, 44), (77.5, 36.4))
    arrow((94.5, 47), (82, 36.4), rad=0.1)
    box(52, 6, 34, 10, "共有案の提示（1 案）→ 各人の反応 → 終了判定\n（最新の同じ案への全員の無条件の受容）", pub, edge=C["blue"])
    arrow((95.5, 24), (86.4, 13), rad=-0.15)
    arrow((52, 9.5), (26.4, 9.5))
    poly([(52, 13.5), (40.5, 13.5), (40.5, 23.7)], col="#777777", ls=":")
    ax.text(41.5, 18.6, "選んだ案が次の基準案", fontsize=7.2, color=C["text2"], va="center")
    # 評価側
    box(107, 46, 22, 11, "私的条件の充足\n（各提示案。評価側だけ）", evl)
    box(107, 28, 22, 11, "原発話の照合（別の AI）\n受容・優先の根拠\n他者への言及", evl)
    box(107, 8, 22, 12, "三つの判定を別々に記録\n記録上の合意終了\n発話上の受容\n私的条件の充足", evl)
    poly([(14.5, 57.3), (14.5, 59.6), (118, 59.6), (118, 57.4)], col=C["orange"], ls="--")
    ax.text(66.5, 60.5, "私的な根拠は支援側を通らない（本人役と評価側だけが持つ）", fontsize=7.6, color=C["orange"], ha="center", va="bottom")
    poly([(26.4, 34), (29.0, 34), (29.0, 40.2), (104.0, 40.2), (104.0, 34), (106.8, 34)], col="#777777", ls="--")
    ax.text(66.5, 41.0, "公開の発話と提示案は評価側も読む", fontsize=7.2, color=C["text2"], ha="center", va="bottom")
    arrow((118, 28), (118, 20.4), col="#777777")
    ax.text(66, 1.9, "青い枠: 公開の情報とその処理　橙の枠: 私的な情報　灰色: 評価側。評価側の判定・理想図・未発話の希望は支援側の入力にしない", fontsize=7.8, color=C["text2"], ha="center")
    fig.suptitle("人物別選好・効用方式の処理の全体（公開情報と非公開情報の流れ）", fontsize=10.5, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(FIG / "v8_fig1_pipeline.png", dpi=170)
    plt.close(fig)


# ------------------------------------------------------------------------------------ 図2: L字型の 2 項目・3 項目条件
def _lsite_rows():
    d2 = load(V7.RUN7 / "diag39" / "diag39_rows_as_preregistered_2items.json")["D1"]["rows"]
    d3 = load(V7.RUN7 / "diag39" / "diag39_rows_main_3items.json")["D1"]["rows"]
    r2n = next(r for r in d2 if r["comparisons"] == [])
    r2 = next(r for r in d2 if r["comparisons"] == ["rest_seats>event_area"])
    r3n = next(r for r in d3 if r["comparisons"] == [])
    r3 = next(r for r in d3 if r["comparisons"] == ["event_area>rest_seats", "event_area>seats", "rest_seats>seats"])
    X, Y = "P002_00108", "P002_00128"
    UPA = {"y": r2n["modes"]["A"]["U"]["PA"], "x": r2n["modes"]["A"]["runner_up"]["U"]["PA"]}          # PA の重みは全条件で等しい
    s_y2 = r2n["modes"]["A"]["s"]["PB"]                                                                   # y の満足度（イベント・木の近く）
    s_x3 = r3n["modes"]["A"]["s"]["PB"]                                                                   # x の満足度（3 項目）
    s = {"x": dict(s_x3), "y": {"event_area": s_y2["event_area"], "rest_seats": s_y2["rest_seats"], "seats": 9 / 24}}
    out = {}
    for name, row, items in (("2 項目条件\n比較: 東の木の近くの席 ≻ イベント面積", r2, ("event_area", "rest_seats")), ("3 項目条件（全域の座席を人工に追加）\n比較: イベント ≻ 木の近く ≻ 座席（3 件）", r3, ("event_area", "rest_seats", "seats"))):
        rows = {}
        for m in V8.MODES:
            w = row["modes"][m]["weights"]["PB"]
            U = {p: sum(w[k] * s[p][k] for k in items) for p in ("x", "y")}
            tot = {p: (1 - UPA[p] + 1 - U[p]) / 2 + smoothmax([1 - UPA[p], 1 - U[p]]) + 0.0002 for p in ("x", "y")}
            rows[m] = {"w": w, "U": U, "diff": tot["x"] - tot["y"], "shared": "x" if row["modes"][m]["chosen"] == X else "y" if row["modes"][m]["chosen"] == Y else "他",
                       "alone": "x" if row["modes"][m]["alone"]["PB"]["chosen"] == X else "y" if row["modes"][m]["alone"]["PB"]["chosen"] == Y else "他", "saved_total": row["modes"][m]["total"],
                       "total_of_chosen": tot["x" if row["modes"][m]["chosen"] == X else "y"]}
        out[name] = {"items": items, "rows": rows}
    return out


def fig_lsite(plt):
    data = _lsite_rows()
    fig, axes = plt.subplots(2, 3, figsize=(13.2, 6.3), gridspec_kw={"width_ratios": [1.05, 1.0, 1.0]})
    modes = list(V8.MODES)
    mode_ja = {"A": "等重み A", "B": "ベイズ更新 B", "E": "順位重み E"}
    for i, (name, d) in enumerate(data.items()):
        ax = axes[i][0]
        for j, m in enumerate(modes):
            left = 0.0
            for k in d["items"]:
                v = d["rows"][m]["w"][k]
                ax.barh(j, v, left=left, height=0.55, color=ITEM_COL[k], edgecolor="white", linewidth=2)
                ax.text(left + v / 2, j, f"{v:.3f}", ha="center", va="center", fontsize=7.8, color="white")
                left += v
        ax.set_yticks(range(3))
        ax.set_yticklabels([mode_ja[m] for m in modes], fontsize=8.2)
        ax.invert_yaxis()
        ax.set_xlim(0, 1)
        ax.set_xlabel("PB の重み（人物内で合計 1）", fontsize=8)
        ax.grid(False)
        ax.set_title(name, fontsize=8.6, loc="left", color=C["text"])
        if i == 0:
            from matplotlib.patches import Patch
            ax.legend(handles=[Patch(facecolor=ITEM_COL[k], label=ITEM_JA[k]) for k in ("event_area", "rest_seats", "seats")], fontsize=7.4, ncol=3, loc="lower left", bbox_to_anchor=(-0.02, 1.2), frameon=False, handlelength=1.2, columnspacing=1.0)
        ax = axes[i][1]
        for j, m in enumerate(modes):
            ux, uy = d["rows"][m]["U"]["x"], d["rows"][m]["U"]["y"]
            ax.plot([ux, uy], [j, j], color="#b5b5b5", linewidth=2, zorder=1)
            ax.scatter([ux], [j], s=62, color=PLAN_COL["x"], zorder=2, edgecolor="white", linewidth=1.5)
            ax.scatter([uy], [j], s=62, color=PLAN_COL["y"], zorder=2, edgecolor="white", linewidth=1.5)
            hi = "x" if ux > uy else "y"
            ax.text(max(ux, uy) + 0.004, j, f"単独の首位 {d['rows'][m]['alone']}（差 {abs(ux - uy):.4f}）", fontsize=7.4, va="center", color=C["text2"])
            assert hi == d["rows"][m]["alone"], (name, m, ux, uy, d["rows"][m]["alone"])
        ax.set_yticks(range(3))
        ax.set_yticklabels([])
        ax.invert_yaxis()
        lo = min(min(r["U"].values()) for r in d["rows"].values())
        ax.set_xlim(lo - 0.01, lo + 0.135)
        ax.set_xlabel("PB の推定効用（モデルの計算値）", fontsize=8)
        if i == 0:
            ax.scatter([], [], s=50, color=PLAN_COL["x"], label="案 x（ベンチ 2 台追加）")
            ax.scatter([], [], s=50, color=PLAN_COL["y"], label="案 y（1 台追加・1 台移動）")
            ax.legend(fontsize=7.4, ncol=2, loc="lower left", bbox_to_anchor=(-0.02, 1.2), frameon=False, handletextpad=0.2, columnspacing=1.0)
        ax = axes[i][2]
        for j, m in enumerate(modes):
            v = d["rows"][m]["diff"]
            ax.barh(j, v, height=0.5, color=PLAN_COL["x"] if v < 0 else PLAN_COL["y"])
            ax.text(v + (0.0015 if v >= 0 else -0.0015), j, f"{v:+.6f}　共有案 {d['rows'][m]['shared']}", fontsize=7.6, va="center", ha="left" if v >= 0 else "right", color=C["text"])
        ax.axvline(0, color="#777777", linewidth=0.9)
        ax.set_yticks(range(3))
        ax.set_yticklabels([])
        ax.invert_yaxis()
        mx = max(abs(r["diff"]) for r in d["rows"].values())
        ax.set_xlim(-mx - 0.045, mx + 0.045) if i == 1 else ax.set_xlim(-0.03, 0.03)
        if i == 1:
            ax.set_xticks([-0.10, -0.05, 0.0, 0.05, 0.10])
        ax.set_xlabel("総費用の差（x − y）。負なら x が選ばれる", fontsize=8)
    fig.text(0.012, 0.012, "2 項目条件で A の案 y から B・E の案 x に替わると: PB の東の木の近くの席 9 → 9 席（変化なし）、PB のイベント面積 530.5 → 491.5 m²（−39 m²）、PA の全域の座席 9 → 12 席（＋3 席）。\n"
             "本人単独の首位はモデルの計算値で、本人役が選んだ・受け入れた記録ではない。3 項目条件の総費用の差は保存した満足度と重みから同じ式で計算した。出典: v7 の統制診断（L字型・通常形 340 候補、人工の比較証拠）",
             fontsize=7.6, color=C["text2"], va="bottom")
    fig.suptitle("L字型の敷地: 比較の証拠 → PB の重み → PB の効用 → 人物間の集約 → 共有案（2 項目条件と 3 項目条件の対照）", fontsize=10.2, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    fig.savefig(FIG / "v8_fig2_lsite_items.png", dpi=170)
    plt.close(fig)
    return data


# ------------------------------------------------------------------------------------ 図3: r2B の座席数・十分性・発話・推定効用
def fig_r2b(plt):
    dl = V7.dialogue("r2B")
    rounds = dl["rounds"]
    seats = {0: rounds["round0"]["features_before"]["seats"]}
    for k in range(0, 10):
        rr = rounds[f"round{k}"]
        seats[k + 1] = rr["features_after"]["seats"]
    suff_cur = {}
    for k in range(1, 11):
        for ent in rounds[f"round{k}"]["records_after"]["G4"]["sufficiency"]:
            if ent.startswith("seats|site=") and ent.endswith(":active"):
                suff_cur[k] = int(ent.split("=")[1].split(":")[0])
    utt = {(u["person"], int(u["round"][5:])): u["text"] for u in dl["state"]["utterances"]}
    g3_acc = [k for k in range(1, 11) if "この案に賛成です" in utt.get(("G3", k), "")]
    g4_move = [k for k in range(1, 11) if "移してほしい" in utt.get(("G4", k), "")]
    summ = load(V8.RUN8 / "sufficiency" / "suff_summary.json")
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.0), gridspec_kw={"width_ratios": [1.25, 1.0]})
    ks = list(range(0, 11))
    ax.plot(ks, [seats[k] for k in ks], color=C["text"], linewidth=2, marker="o", ms=5, label="提示案の全域の座席数", zorder=3)
    kc = sorted(suff_cur)
    ax.step(kc, [suff_cur[k] for k in kc], where="post", color=C["orange"], linewidth=2, label="G4 の十分性の基準量: 直近の表明（S-current。実行時）")
    ax.scatter(kc, [suff_cur[k] for k in kc], color=C["orange"], s=26, zorder=4)
    ax.plot([kc[0], 10], [suff_cur[kc[0]]] * 2, color=C["blue"], linewidth=2, linestyle=(0, (5, 2)), label="同: 最初の表明の 9 席を保つ（S-first。診断条件）")
    ax.axhline(12, color=C["green"], linewidth=1.2, linestyle=":", zorder=1)
    ax.text(10.4, 12.5, "G3 の発話「全体で 12 席以上」", fontsize=7.6, color=C["text"], va="bottom", ha="right")
    ax.axhline(30, color="#bbbbbb", linewidth=1.0)
    ax.text(-0.4, 30.4, "座席の尺度の上限 30 席（ベンチ 10 台）", fontsize=7.4, color=C["text2"], va="bottom")
    ymk = 35.2
    ax.scatter(g3_acc, [ymk] * len(g3_acc), marker="s", s=34, color=C["aqua"], zorder=4, label="G3 の発話に「この案に賛成です」")
    ax.scatter(g4_move, [ymk + 2.3] * len(g4_move), marker="^", s=38, color=C["magenta"], zorder=4, label="G4 の発話に、階段そばのベンチの移動の依頼")
    ax.set_xticks(ks)
    ax.set_xticklabels([f"P{k:03d}" for k in ks], fontsize=7.6)
    ax.set_xlim(-0.6, 10.5)
    ax.set_ylim(0, 40)
    ax.set_yticks(range(0, 31, 6))
    ax.set_ylabel("席", fontsize=8.5)
    ax.legend(fontsize=7.4, loc="lower right", bbox_to_anchor=(1.0, 0.0), frameon=True, facecolor="white", edgecolor="none", framealpha=0.92)
    ax.set_title("r2B の提示案の座席数と、G4 の十分性の基準量、G3・G4 の発話", fontsize=8.8, loc="left", color=C["text"])
    # 右: 4 時点の推定効用
    pts = summ["points"]
    xs = range(len(pts))
    lab = [f"{p['base']}→\n{p['chosen']['S-current']['cand_id'][:4]}" for p in pts]
    g3_no = [p["chosen"]["S-current"]["U_no_edit"]["G3"] for p in pts]
    g3_ch = [p["chosen"]["S-current"]["U"]["G3"] for p in pts]
    g4_cur = [p["chosen"]["S-current"]["U"]["G4"] for p in pts]
    g4_fst = [p["chosen"]["S-first"]["U"]["G4"] for p in pts]
    for i in xs:
        ax2.annotate("", xy=(i - 0.13, g3_ch[i]), xytext=(i - 0.13, g3_no[i]), arrowprops=dict(arrowstyle="-|>", color=C["aqua"], lw=2))
        ax2.text(i - 0.2, (g3_no[i] + g3_ch[i]) / 2, f"{g3_no[i]:.1f}→{g3_ch[i]:.1f}", fontsize=7.4, ha="right", va="center", color=C["text"])
        ax2.plot([i + 0.07, i + 0.27], [g4_cur[i]] * 2, color=C["orange"], linewidth=3)
        ax2.plot([i + 0.07, i + 0.27], [g4_fst[i]] * 2, color=C["blue"], linewidth=3)
        ax2.text(i + 0.3, g4_cur[i], f"{g4_cur[i]:.3f}", fontsize=7.2, va="center", color=C["text"])
        if abs(g4_cur[i] - g4_fst[i]) > 1e-9:
            ax2.text(i + 0.3, g4_fst[i], f"{g4_fst[i]:.3f}", fontsize=7.2, va="center", color=C["text"])
    ax2.plot([], [], color=C["aqua"], linewidth=2, label="G3（南側の座席だけ）: 変更なし → 選ばれた案")
    ax2.plot([], [], color=C["orange"], linewidth=3, label="G4: S-current（変更なしと選ばれた案で同じ値）")
    ax2.plot([], [], color=C["blue"], linewidth=3, label="G4: S-first（同上）")
    ax2.set_xticks(list(xs))
    ax2.set_xticklabels(lab, fontsize=7.8)
    ax2.set_xlim(-0.75, len(pts) - 0.25)
    ax2.set_ylim(0.2, 1.12)
    ax2.set_ylabel("推定効用（モデルの計算値）", fontsize=8.5)
    ax2.legend(fontsize=7.4, loc="upper left", frameon=False)
    ax2.set_title("4 時点の 1 巡: 選ばれる案は S-current と S-first で同じ（ベンチの追加）", fontsize=8.8, loc="left", color=C["text"])
    fig.text(0.012, 0.012, "右は、実際に提示した基準案からの 1 巡ずつの比較。別の案が選ばれた後の反応は観測していない。G3 の重み 1.0 は評価できる項目が 1 つ（南側の座席）であることによる。"
             "出典: R2 の保存記録（run pw-r2-20261215b）と v8 の診断（run pw-v8-20261219a）", fontsize=7.6, color=C["text2"], va="bottom")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(FIG / "v8_fig3_r2b_seats.png", dpi=170)
    plt.close(fig)
    return {"seats": seats, "suff_current": suff_cur, "G3_accept": g3_acc, "G4_move": g4_move}


def main():
    plt = RP._plt()
    FIG.mkdir(parents=True, exist_ok=True)
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    out = {}
    for name, fn in (("pipeline", fig_pipeline), ("lsite", fig_lsite), ("r2b", fig_r2b)):
        if what in ("all", name):
            out[name] = fn(plt)
    V8.jdump(V8.RUN8 / "figures_data.json", {"version": "pw-v8-figures-v1", "note": "図に描いた値（保存記録からの転記と、同じ式での計算）", "lsite": out.get("lsite"), "r2b": out.get("r2b")})
    print(sorted(p.name for p in FIG.glob("*.png")))


if __name__ == "__main__":
    main()
