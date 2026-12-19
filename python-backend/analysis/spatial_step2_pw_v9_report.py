"""pw-dev-v9 の図。保存済みの記録と集計から描くだけで、送信・再採点はしない（図2 は候補の配置を読むために、作業用の場所の候補集合を使う）。

  v9_fig1_r2b_conditions.png … r2B の P002〜P005: 条件ごとに、その時点の基準案から選ばれる案の追加席数と、南側のまとまった席数（基準案 → 選ばれた案）
  v9_fig2_r2b_P002_layouts.png … r2B の P002 から選ばれる案の配置（同じ視点・同じ縮尺）: 変更なし（存在の代理評価）、実際に提示された P003（既存の評価）、まとまりの代理評価
出力: doc/research/spatial_consensus/step2_v2/pref_weights/v9/report/figures/
個別の移動の図（v9_move_*.png）と地表の図（v9_surface_shapes.png）は、それぞれの担当のスクリプトが描く。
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
import spatial_step2_pw_v7_report as RP7  # noqa: E402
import spatial_step2_pw_v9 as V9  # noqa: E402

sys.argv = _ARGV
V7 = V9.V7
M9 = V9.M9
FIG = V9.OUT9 / "report" / "figures"
C = RP.C
load = V9.load
ROUNDS = ("round2", "round3", "round4", "round5")
GROUPS = [("既存の評価（G0）。S-first・TF も同じ案", "G0", C["blue"]),
          ("まとまりの代理評価（G-R2＝G-R3-gather。d=3.5 m、g=6 席）", "G-R3-gather", C["orange"]),
          ("存在の代理評価（G-R3-exist。3 席以上）", "G-R3-exist", C["aqua"])]


def fig_conditions(plt):
    d = load(V9.RUN9 / "r2b" / "r2b_summary.json")
    t = d["table"]
    same_as_g0 = [n for n in ("S-first", "TF") if all(t[n][rn]["chosen"] == t["G0"][rn]["chosen"] for rn in ROUNDS)]
    same_r2 = all(d["G-R2_equals_G-R3-gather"].values())
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(13.0, 4.9), gridspec_kw={"width_ratios": [1.0, 1.15]})
    w = 0.26
    for gi, (label, name, col) in enumerate(GROUPS):
        xs = [i + (gi - 1) * w for i in range(len(ROUNDS))]
        add = [t[name][rn]["seats"] - load_base_seats(d, rn) for rn in ROUNDS]
        ax.bar(xs, add, width=w - 0.03, color=col, label=label, zorder=3)
        for x, a in zip(xs, add):
            ax.text(x, a + 0.15, f"+{a}" if a else "0", ha="center", va="bottom", fontsize=8, color=C["text"])
    ax.set_xticks(range(len(ROUNDS)))
    ax.set_xticklabels([f"{t['G0'][rn]['base']}\n（{load_base_seats(d, rn)} 席）" for rn in ROUNDS], fontsize=8.2)
    ax.set_ylim(0, 9.4)
    ax.set_yticks(range(0, 7, 3))
    ax.set_ylabel("選ばれた案の追加席数（席）", fontsize=8.5)
    ax.set_xlabel("基準案（実際に提示された案）と、その全域の座席数", fontsize=8.2)
    ax.grid(axis="y", color=C["grid"], linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    ax.legend(fontsize=7.6, frameon=False, loc="upper right")
    ax.set_title("その時点の基準案から 1 巡だけ選び直した時の追加席数", fontsize=8.8, loc="left", color=C["text"])
    # 右: 南側のまとまった席数（基準案 → 選ばれた案）
    for gi, (label, name, col) in enumerate(GROUPS):
        for i, rn in enumerate(ROUNDS):
            f = load(V9.RUN9 / "r2b" / f"r2b_{name}.json")["rounds"][rn]["diagnostic"]
            b, c = f["base"]["cluster_3.5"], f["chosen"]["cluster_3.5"]
            x = i + (gi - 1) * w
            ax2.plot([x, x], [b, c], color=col, linewidth=2.2, zorder=3)
            ax2.scatter([x], [b], s=30, facecolor="white", edgecolor=col, linewidth=1.6, zorder=4)
            ax2.scatter([x], [c], s=34, color=col, zorder=5)
            ax2.text(x, max(b, c) + 0.45, f"{b}→{c}" if b != c else f"{b}", ha="center", va="bottom", fontsize=7.8, color=C["text"])
    ax2.axhline(6, color=C["text2"], linewidth=1.0, linestyle=(0, (4, 3)), zorder=1)
    ax2.text(len(ROUNDS) - 0.52, 6.25, "まとまりの閾値 6 席（研究者の設定）", fontsize=7.6, color=C["text2"], ha="right", va="bottom")
    ax2.scatter([], [], s=30, facecolor="white", edgecolor=C["text2"], linewidth=1.6, label="基準案")
    ax2.scatter([], [], s=34, color=C["text2"], label="選ばれた案")
    ax2.set_xticks(range(len(ROUNDS)))
    ax2.set_xticklabels([t["G0"][rn]["base"] for rn in ROUNDS], fontsize=8.2)
    ax2.set_ylim(0, 12.5)
    ax2.set_yticks(range(0, 13, 3))
    ax2.set_ylabel("南側のまとまった席数（席）", fontsize=8.5)
    ax2.grid(axis="y", color=C["grid"], linewidth=0.8, zorder=0)
    ax2.set_axisbelow(True)
    for s_ in ("top", "right"):
        ax2.spines[s_].set_visible(False)
    ax2.legend(fontsize=7.6, frameon=False, loc="upper left", ncol=2)
    ax2.set_title("南側のまとまった席数（中心間 3.5 m 以内で連結したベンチの群の最大。色は左と同じ条件）", fontsize=8.8, loc="left", color=C["text"])
    fig.suptitle("r2B の P002〜P005: G3 の南側の座席の評価方法だけを替えた時に選ばれる案（事後の診断と人工対照。新規 API 0 回）\n"
                 "公開履歴・確定イベント・候補集合・重み・集約・編集費用・同点規則は固定。各時点は実際に提示した基準案からの 1 巡の比較で、別の案への本人役の反応は観測していない。\n"
                 f"A・B・E は全条件・全時点で同じ案。{'・'.join(same_as_g0)} は G0 と同じ案。追加の解釈（G-R2）と人工の指定（G-R3-gather）の採点は{'全行一致' if same_r2 else '不一致あり'}",
                 fontsize=8.6, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0, 1, 0.86))
    fig.savefig(FIG / "v9_fig1_r2b_conditions.png", dpi=130)
    plt.close(fig)


def load_base_seats(d, rn):
    return _BASE_SEATS[rn]


_BASE_SEATS = {}


def _fill_base_seats():
    dl = V7.dialogue("r2B")
    for rn in ROUNDS:
        _BASE_SEATS[rn] = dl["rounds"][rn]["features_before"]["seats"]


def fig_layouts(plt):
    did, k = "r2B", 2
    d = load(V9.RUN9 / "r2b" / "r2b_summary.json")
    t = d["table"]
    e = V7.R.env()
    cx = V7.context_at(did, k)
    ev = cx["ev"]
    cands = {c["cand_id"]: c for c in V7.get_set(did, k)}
    south = V9.south_scope(did)
    panels = [("G-R3-exist", "存在の代理評価で選ばれる案: 変更なし（基準案 P002）"), ("G0", "既存の評価で選ばれた案（実際に提示された P003）"), ("G-R3-gather", "まとまりの代理評価で選ばれる案")]
    base_ids = {o["id"] for o in cands[next(cid for cid, c in cands.items() if c["n_edits"] == 0)]["state"]["objects"]}
    fig, axs = plt.subplots(1, 3, figsize=(18.6, 7.2))
    for ax, (name, title) in zip(axs, panels):
        row = t[name]["round2"]
        c = cands[row["chosen"]]
        cl = M9.cluster_seats(ev, c, south, 3.5)
        RP7._draw(ax, e["scene"], c["state"], f"{title}\n{row['ops_text']}")
        objs = {o["id"]: o for o in c["state"]["objects"]}
        for g in cl["groups"]:
            pts = [objs[i] for i in g["ids"]]
            if len(pts) > 1:
                for i in range(len(pts)):
                    for j in range(i + 1, len(pts)):
                        if math.hypot(pts[i]["x"] - pts[j]["x"], pts[i]["z"] - pts[j]["z"]) <= 3.5 + 1e-9:
                            ax.plot([pts[i]["x"], pts[j]["x"]], [pts[i]["z"], pts[j]["z"]], color=C["orange"], linewidth=3.2, zorder=19, solid_capstyle="round")
                mx, mz = sum(p["x"] for p in pts) / len(pts), sum(p["z"] for p in pts) / len(pts)
                ax.annotate(f"まとまり {g['seats']} 席", (mx, mz), xytext=(mx + 2.0, mz + 3.2), fontsize=9, color=C["text"], arrowprops=dict(arrowstyle="-", color=C["text2"], lw=0.8), zorder=23)
        for oid, o in objs.items():
            if o.get("type") == "bench" and oid not in base_ids:
                ax.plot(o["x"], o["z"], "o", ms=18, mfc="none", mec=C["magenta"], mew=2.2, zorder=21)
        ax.text(0.01, -0.02, f"全域 {row['seats']} 席、南側 {row['south_seats']} 席、南側のまとまった席数 {row['cluster_3.5']} 席（3.5 m 以内で連結）\n"
                             f"推定効用 G3 {row['U']['G3']:.3f}・G4 {row['U']['G4']:.3f}、F+M {row['total']:.4f}、この条件での順位 1 位",
                transform=ax.transAxes, fontsize=8.4, color=C["text2"], va="top")
    fig.suptitle("r2B の P002 から選ばれる案（同じ視点・同じ縮尺。桃色の丸＝追加されたベンチ、橙の線＝中心間 3.5 m 以内で連結した南側のベンチ）\n"
                 "G3 の初発は「南側にも人が集まって座れる場所をつくりたい」。既存の評価は南側の席数を尺度の上限まで線形に数える。存在・まとまりの閾値は研究者の設定で、本人の必須条件ではない。"
                 "保存した本人役の反応は、中央の案（実際に提示された P003）への反応だけである", fontsize=9.2, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0.04, 1, 0.92))
    fig.savefig(FIG / "v9_fig2_r2b_P002_layouts.png", dpi=120)
    plt.close(fig)


def main():
    plt = RP._plt()
    FIG.mkdir(parents=True, exist_ok=True)
    _fill_base_seats()
    fig_conditions(plt)
    fig_layouts(plt)
    print("saved", sorted(p.name for p in FIG.glob("v9_fig*.png")))


if __name__ == "__main__":
    main()
