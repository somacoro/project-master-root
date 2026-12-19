"""pw-dev-v10 の図。保存済みの記録と集計から描くだけで、送信・再採点はしない（配置図は、候補の配置を読むために作業用の場所の候補集合を使う）。

  v10_fig1_r2b_conditions.png … r2B の P002〜P005: 条件ごとに、その時点の基準案から選ばれる案の区分（変更なし／増設だけ／移動だけ／併用）と席数
  v10_fig2_r2b_P002_layouts.png … P002 から選ばれる案の配置（同じ視点・同じ縮尺）: 基準案、実際に提示された P003、記録と評価の統合（INT-A）、統合条件（INT-C）
  v10_fig3_r2b_P005_layouts.png … P005 から選ばれる案の配置（同じ視点・同じ縮尺）: 基準案、実際に提示された P006、操作優先だけ（PR）、移動先まで評価（MV）、統合条件（INT-C）
出力: doc/research/spatial_consensus/step2_v2/pref_weights/v10/report/figures/
地表の図（v10_surface_*.png）は担当のスクリプトが描く。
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
import spatial_step2_pw_v10 as V10  # noqa: E402

sys.argv = _ARGV
V7, V9 = V10.V7, V10.V9
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w9 import meaning9 as M9  # noqa: E402

FIG = V10.OUT10 / "report" / "figures"
C = RP.C
load = V10.load
RUN = V10.RUN10
ROUNDS = ("round2", "round3", "round4", "round5")
CLASS_COL = {"現状維持": C["text2"], "増設だけ": C["blue"], "移動だけ": C["orange"], "移動と増設の併用": C["aqua"], "その他": C["magenta"]}
CLASS_JA = {"現状維持": "変更なし", "増設だけ": "増設だけ", "移動だけ": "移動だけ", "移動と増設の併用": "移動と増設の併用", "その他": "その他（芝生の形の変更・撤去を含む）"}
ROWS = [("V6", "旧版（実行時と同じ。実際に提示した案）"), ("Q", "単位＋最低水準＋維持"), ("MEAN", "希望の意味（まとまりの代理評価）"), ("EXIST", "存在の希望（人工）"),
        ("V6+ID", "名指し ID の重複除去だけ"), ("PR", "操作間の優先だけ"), ("MV", "個別の移動（移動先まで評価）"), ("MV+PR", "個別の移動＋操作優先"), ("MV+PR+CW", "＋条件付きの希望"),
        ("INT-A", "記録と評価の統合（移動なし）"), ("INT-B", "＋個別の移動＋操作優先"), ("INT-C", "統合条件（＋条件付きの希望）"), ("INT-C-ft", "統合条件＋原発話全文の追加解釈"),
        ("INT-C[linear]", "統合条件で、席の評価を線形に"), ("INT-C[strict]", "統合条件で、操作優先の厳しい読み")]


def fig_conditions(plt):
    d = load(RUN / "r2b" / "r2b_summary.json")
    fig, axs = plt.subplots(1, 2, figsize=(15.2, 7.4), sharey=True)
    for ax, how, title in zip(axs, ("rebuild", "local"), ("初発から読み直して状態を再構築（実際に提示した案列は固定）", "当該巡の変更前の状態を固定した 1 巡の比較")):
        t = d["table"][how]
        for yi, (name, label) in enumerate(ROWS):
            row = t.get(name)
            if not isinstance(row, dict):
                row = d["table"]["rebuild"][name]
            for xi, rn in enumerate(ROUNDS):
                v = row[rn]
                base = d["table"]["rebuild"]["V6"][rn]
                base_seats = base["geo"]["seats_site"] - {"round2": 6, "round3": 6, "round4": 6, "round5": 3}[rn]
                col = CLASS_COL[v["class"]]
                ax.scatter([xi], [yi], s=250, marker="s", color=col, zorder=3, edgecolor="white", linewidth=1.5)
                dv = v["geo"]["seats_site"] - base_seats
                txt = ("±0" if dv == 0 else f"{dv:+d}") + " 席" + ("・対象を移動" if v["target_moved"] else "")
                ax.text(xi + 0.13, yi, txt, va="center", ha="left", fontsize=8.0, color=C["text"])
                if v["same_as_presented"]:
                    ax.scatter([xi], [yi], s=420, marker="s", facecolor="none", edgecolor=C["text"], linewidth=1.2, zorder=4)
        ax.set_xticks(range(len(ROUNDS)))
        ax.set_xticklabels([f"{d['table']['rebuild']['V6'][rn]['base']} から" for rn in ROUNDS], fontsize=8.6)
        ax.set_xlim(-0.35, len(ROUNDS) - 0.05)
        ax.set_ylim(len(ROWS) - 0.4, -0.6)
        ax.set_yticks(range(len(ROWS)))
        ax.set_yticklabels([f"{label}  [{name}]" for name, label in ROWS], fontsize=8.2)
        ax.tick_params(length=0)
        for s_ in ("top", "right", "left", "bottom"):
            ax.spines[s_].set_visible(False)
        ax.set_title(title, fontsize=9.0, loc="left", color=C["text"])
        for yy in (3.5, 8.5):
            ax.axhline(yy, color=C["grid"], linewidth=0.8, zorder=1)
    for cl in ("現状維持", "増設だけ", "移動だけ", "移動と増設の併用"):
        axs[0].scatter([], [], s=110, marker="s", color=CLASS_COL[cl], label=CLASS_JA[cl])
    axs[0].scatter([], [], s=170, marker="s", facecolor="none", edgecolor=C["text"], linewidth=1.2, label="実際に提示した案と同じ配置")
    fig.legend(loc="lower center", ncol=5, fontsize=8.4, frameon=False, bbox_to_anchor=(0.5, 0.005))
    fig.suptitle("r2B の P002〜P005: 規則を個別に、また組み合わせて切り替えた時に、その時点の基準案から選ばれる案（事後・探索的な診断。新規 API 0 回）\n"
                 "同じ公開履歴・実際に提示した基準案・重み・集約・研究者の設定値。「席」は基準案からの全域の席数の増減。A・B・E は全条件・全時点で同じ案。別の案への本人役の反応は観測していない",
                 fontsize=9.0, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0.045, 1, 0.92))
    fig.savefig(FIG / "v10_fig1_r2b_conditions.png", dpi=130)
    plt.close(fig)


def _cand(did, k, cid, named):
    cx = V7.context_at(did, k)
    if named:
        ctx, cand = V10.providers10(did)
        base_state = SW.State.from_json(cx["props"][f"P{k:03d}"]["state"])
        cands, _ = cand(f"P{k:03d}", f"P{k + 1:03d}", base_state, cx, named_ids=named)
    else:
        cands = V7.get_set(did, k)
    return next(c for c in cands if c["cand_id"] == cid), cx


def _panel(ax, e, cx, c, base_state, title, foot, target="bench#3"):
    ev = cx["ev"]
    south = V10.scope_of(cx, "南")
    RP7._draw(ax, e["scene"], c["state"], title)
    objs = {o["id"]: o for o in c["state"]["objects"]}
    base_objs = {o["id"]: o for o in base_state["objects"]}
    cl = M9.cluster_seats(ev, c, south, 3.5)
    for g in cl["groups"][:1]:
        pts = [objs[i] for i in g["ids"]]
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                if math.hypot(pts[i]["x"] - pts[j]["x"], pts[i]["z"] - pts[j]["z"]) <= 3.5 + 1e-9:
                    ax.plot([pts[i]["x"], pts[j]["x"]], [pts[i]["z"], pts[j]["z"]], color=C["orange"], linewidth=3.2, zorder=19, solid_capstyle="round")
        if len(pts) > 1:
            mx, mz = sum(p["x"] for p in pts) / len(pts), sum(p["z"] for p in pts) / len(pts)
            ax.annotate(f"南側の最大のまとまり {g['seats']} 席", (mx, mz), xytext=(mx + 1.5, mz + 3.6), fontsize=8.6, color=C["text"], arrowprops=dict(arrowstyle="-", color=C["text2"], lw=0.8), zorder=23)
    for oid, o in objs.items():
        if o.get("type") == "bench" and oid not in base_objs:
            ax.plot(o["x"], o["z"], "o", ms=18, mfc="none", mec=C["magenta"], mew=2.2, zorder=21)
    if target in objs and target in base_objs:
        o, b = objs[target], base_objs[target]
        if (round(o["x"], 3), round(o["z"], 3)) != (round(b["x"], 3), round(b["z"], 3)):
            ax.annotate("", xy=(o["x"], o["z"]), xytext=(b["x"], b["z"]), arrowprops=dict(arrowstyle="-|>", color=C["blue"], lw=2.0), zorder=22)
            ax.plot(b["x"], b["z"], "s", ms=11, mfc="none", mec=C["blue"], mew=1.6, zorder=21)
        else:
            ax.plot(b["x"], b["z"], "s", ms=15, mfc="none", mec=C["blue"], mew=1.8, zorder=21)
    ax.text(0.01, -0.02, foot, transform=ax.transAxes, fontsize=8.2, color=C["text2"], va="top")


def _foot(v, extra=""):
    g = v["geo"]
    return (f"全域 {g['seats_site']} 席、南側 {g['seats_south']} 席（最大のまとまり {g['cluster_south_3.5']} 席）、木の近く 東 {g['rest_seats_east']}・西 {g['rest_seats_west']} 席\n"
            f"イベントに使える広さ 全域 {g['event_area_site']:.0f} m²・中央 {g['event_area_center']:.0f} m²\n"
            f"推定効用 G3 {v['U']['G3']:.3f}・G4 {v['U']['G4']:.3f}、F+M {v['total']:.4f}、未達 {v['unmet']} 件{extra}")


def fig_layouts(plt, k, panels, name, title):
    did = "r2B"
    e = V7.R.env()
    cx = V7.context_at(did, k)
    base_state = cx["props"][f"P{k:03d}"]["state"]
    ncol = 2 if len(panels) <= 4 else 3
    nrow = -(-len(panels) // ncol)
    fig, axs = plt.subplots(nrow, ncol, figsize=(6.6 * ncol, 7.7 * nrow))
    axs = list(axs.flat)
    for ax in axs[len(panels):]:
        ax.axis("off")
    for ax, (cond, key, label, named) in zip(axs, panels):
        d = load(RUN / "r2b" / "rebuild" / f"r2b_{V10._e9_fn(cond)}.json")["rounds"][f"round{k}"]
        v = d["diagnostic"][key]
        c, cxx = _cand(did, k, v["cand_id"], named)
        extra = f"（この条件での順位 {v['rank']} 位）"
        _panel(ax, e, cxx, c, base_state, f"{label}\n{v['ops_text']}", _foot(v, extra))
    fig.suptitle(title, fontsize=9.6, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0.03, 1, 0.93), h_pad=7.5)
    fig.savefig(FIG / name, dpi=110)
    plt.close(fig)


def main():
    plt = RP._plt()
    FIG.mkdir(parents=True, exist_ok=True)
    fig_conditions(plt)
    note = ("\n同じ視点・同じ縮尺。桃色の丸＝追加されたベンチ、青の矢印＝名指しされたベンチ（南西の階段そば）の移動、青の四角＝そのベンチの元の位置、\n橙の線＝中心間 3.5 m 以内で連結した南側のベンチ。"
            "保存した本人役の反応があるのは「実際に提示された案」だけで、他の案は保存した履歴の上の選び直し（事後・探索的）。\n閾値は研究者の設定で、本人の必須条件ではない")
    fig_layouts(plt, 2, [("V6", "base", "基準案 P002（存在の希望の条件では、変更なしが選ばれる）", None), ("V6", "chosen", "旧版で選ばれた案（実際に提示された P003）", None),
                         ("INT-A", "chosen", "記録と評価の統合（移動なし。まとまりの代理評価）", None), ("INT-C", "chosen", "統合条件（個別の移動・操作優先・条件付きの希望）", ["bench#3"])],
                "v10_fig2_r2b_P002_layouts.png", "r2B の P002 から選ばれる案。G4 は「南西の階段そばのベンチを西側の芝生の縁へ」と依頼し、G3 の発話は I′ の技術失敗で解釈がない。" + note)
    fig_layouts(plt, 5, [("V6", "base", "基準案 P005（記録と評価の統合 INT-A では、変更なしが選ばれる）", None), ("V6", "chosen", "旧版で選ばれた案（実際に提示された P006）", None),
                         ("PR", "chosen", "操作間の優先だけ（移動先は評価しない）", ["bench#3"]), ("MV", "chosen", "個別の移動（移動先の関係まで評価。席は線形）", ["bench#3"]),
                         ("INT-C", "chosen", "統合条件（対象だけを芝生の西の縁へ移す案）", ["bench#3"])],
                "v10_fig3_r2b_P005_layouts.png", "r2B の P005 から選ばれる案。G4 は「席を増やすより、そのベンチを芝生の西の縁へ」、G3 は賛成し「移すなら、南側に人が集まって座れる場所を残しつつ…西側の木の近く」と述べた。" + note)
    print("saved", sorted(p.name for p in FIG.glob("v10_fig*.png")))


if __name__ == "__main__":
    main()
