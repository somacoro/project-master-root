"""pw-dev-v7 の図。保存済みの集計（v7/runs/<run_id>/）から描くだけで、送信・再採点はしない。

  v7_accept.png        … 受容の判定（終了規則だけの変更）: 人物×提示案ごとの v7 の状態と、既存の AI 照合・実行時（v6）の判定
  v7_quantity.png      … r1A の round0〜5: 条件（旧版・単位・単位＋最低水準・単位＋最低水準＋維持）ごとの、その巡で選ばれる案の物理量
  v7_move.png          … r2B の 2 時点: 対象のベンチ、移動先の置き場の診断、実行時の案と移動の操作目標を入れた時の案
  v7_diag39_simplex.png … 重み仮説の格子の上の選択の地図（PB の 3 項目）と、27 通りの証拠集合での B・E の重みの位置
  v7_timing.png        … 処理時間（旧版・高速化の一段目・二段目）
評価側の照合ラベルを使う図（v7_accept.png）は評価側の資料で、本人役・支援側へ戻さない。
"""
import json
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
import spatial_step2_pw_v3_report as V3R  # noqa: E402
import spatial_step2_pw_v7 as V7  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene  # noqa: E402

sys.argv = _ARGV
FIG = V7.OUT7 / "report" / "figures"
RUN = V7.RUN7
C = RP.C
load = V7.load
ST_COLOR = {"accept": C["green"], "accept_restated": C["aqua"], "accept_with_hypothetical": C["blue"], "accept_with_unmatched_content": C["yellow"], "accept_with_new_request": C["orange"],
            "technical_failure": "#bdbdbd"}
ST_JA = {"accept": "明示受容だけ", "accept_restated": "受容＋既出希望の再言及", "accept_with_hypothetical": "受容＋今後の変更についての条件", "accept_with_unmatched_content": "受容＋既出と確認できない内容（判定不能）",
         "accept_with_new_request": "受容＋新しい変更要求", "technical_failure": "I′ の技術失敗", "other": "受容の表明なし（修正要求・依頼など）"}


def fig_accept(plt):
    from matplotlib.patches import Patch, Rectangle
    rows = load(RUN / "accept" / "evaluator_only" / "accept_rows.json")
    summ = load(RUN / "accept" / "evaluator_only" / "accept_summary.json")
    fig, ax = plt.subplots(figsize=(13.5, 6.4))
    ylab, y = [], 0
    for did in V7.DIDS:
        for p in V7.PERSONS:
            for r in [x for x in rows if x["dialogue"] == did and x["person"] == p]:
                col = ST_COLOR.get(r["V1_status"], "#f0f0f0")
                ax.add_patch(Rectangle((r["k"] - 0.46, y - 0.4), 0.92, 0.8, facecolor=col, edgecolor="white", linewidth=1.5))
                if r["collation_accept"]:
                    ax.plot(r["k"] - 0.25, y, "o", ms=5, color=C["text"])
                if r["V0_accept"]:
                    ax.plot(r["k"] + 0.25, y, "s", ms=5, mfc="white", mec=C["text"], mew=1.2)
            ylab.append((y, f"{did}・{p}"))
            y += 1
        f = summ["first_all_accept_proposal"][did]
        for key, dy, txt in (("V1", 0.0, "v7"), ("collation", 0.0, "照合")):
            if f[key] is not None:
                ax.text(f[key], y - 2.62 if key == "V1" else y - 0.38, f"▲{txt} 初めて全員受容" if key == "V1" else f"▼{txt} 初めて全員受容", fontsize=6.5, color=C["text2"], ha="center", va="center")
        y += 0.55
    ax.set_yticks([a for a, _ in ylab])
    ax.set_yticklabels([b for _, b in ylab], fontsize=8)
    ax.set_xticks(range(1, 11))
    ax.set_xticklabels([f"P{k:03d}" for k in range(1, 11)], fontsize=8)
    ax.set_xlim(0.4, 10.6)
    ax.set_ylim(y - 0.2, -0.9)
    for s_ in ("top", "right", "left", "bottom"):
        ax.spines[s_].set_visible(False)
    ax.tick_params(length=0)
    t = summ["tally_comparable"]
    h = [Patch(facecolor=ST_COLOR[k], label=ST_JA[k]) for k in ("accept", "accept_restated", "accept_with_hypothetical", "accept_with_unmatched_content", "accept_with_new_request", "technical_failure")]
    h.append(Patch(facecolor="#f0f0f0", label=ST_JA["other"]))
    h += [plt.Line2D([], [], marker="o", ls="", color=C["text"], ms=5, label="既存の AI 照合が受容とした反応"), plt.Line2D([], [], marker="s", ls="", mfc="white", mec=C["text"], ms=5, label="実行時（v6）が受容に数えた反応")]
    ax.legend(handles=h, fontsize=7.5, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.05), frameon=False)
    ax.set_title("R2 の人物×提示案 120 反応: 終了規則だけを変えた試算（配置列・発話・確定イベントは実行時のまま。保存した反応は未提示の案への反応ではない）\n"
                 f"比較できる 117 件（I′ の技術失敗 3 件を除く）: 照合上の受容 92 に対し、v6 は 受容 {t['V0']['system_accept']}・見逃し {t['V0']['miss']}・誤検出 {t['V0']['false_detection']}、"
                 f"v7 は 受容 {t['V1']['system_accept']}・見逃し {t['V1']['miss']}（全て『既出と確認できない』）・誤検出 {t['V1']['false_detection']}\n"
                 "照合は AI によるもので、人の正解ではない", fontsize=9, loc="left", color=C["text"])
    fig.tight_layout()
    fig.savefig(FIG / "v7_accept.png", dpi=130)
    plt.close(fig)


def fig_quantity(plt):
    summ = load(RUN / "quantity" / "quantity_summary.json")
    chain = summ["r1A_chain"]
    conds = [("C0", "旧版（v6）", C["text2"], "-"), ("C1", "単位", C["blue"], "-"), ("C2", "単位＋最低水準", C["orange"], "-"), ("C3", "単位＋最低水準＋維持", C["text"], "--")]
    feats = [("seats", "座席数（広場全体）"), ("rest_seats", "木の近くの席（広場全体）"), ("lawn_area", "芝生の広さ（m²）"), ("event_area", "イベントに使える広さ（m²）")]
    fig, axs = plt.subplots(1, 4, figsize=(15.5, 4.2))
    rounds = sorted(chain, key=lambda r: int(r[5:]))
    xs = list(range(len(rounds)))
    for ax, (f, title) in zip(axs, feats):
        for i, (c, lab, col, ls) in enumerate(conds):
            ys = [chain[r][c]["features"][f] for r in rounds]
            ax.plot(xs, ys, ls, color=col, lw=(6.5, 4.4, 2.6, 1.3)[i], marker="o", ms=(9, 7.5, 6, 4)[i], mec="white", mew=1.0, label=lab, zorder=2 + i, alpha=0.55 if i == 0 else 1.0)   # 重なる線が見えるよう、下の線ほど太くする
        ax.set_xticks(xs)
        ax.set_xticklabels([f"P{int(r[5:]):03d}→" for r in rounds], fontsize=7.5)
        ax.set_title(title, fontsize=9, loc="left", color=C["text"])
        ax.grid(axis="y", color=C["grid"], lw=0.8)
        ax.set_axisbelow(True)
        for s_ in ("top", "right"):
            ax.spines[s_].set_visible(False)
    axs[0].legend(fontsize=8, frameon=False, loc="upper left")
    s18 = summ["seat_additions_18"]
    fig.suptitle("r1A: 実際に提示された案（横軸の基準案）から、記録の作り方だけを変えて 1 巡だけ選び直した時の、選ばれる案の物理量（初発から再構築。選択が実際の次案と違った巡より後は、元の履歴に基づく局所診断）\n"
                 f"増席の 18 回（6 対話 × P003〜P005 から）: 席を足す案が選ばれた回数は 旧版 {s18['C0']['choice_adds_seats']}・単位 {s18['C1']['choice_adds_seats']}・単位＋最低水準 {s18['C2']['choice_adds_seats']}・"
                 f"＋維持 {s18['C3']['choice_adds_seats']}。当該巡だけの変更では 18 回とも実際の次案と同じ（{s18['C3_local']['same_as_presented_next']}/18）",
                 fontsize=9, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(FIG / "v7_quantity.png", dpi=130)
    plt.close(fig)


def _draw(ax, scene, state_json, title):
    scene_ns = EnvScene(dict(json.loads(json.dumps(scene.spec)), slots=[]))
    st = SW.State.from_json(state_json)
    state_ns = SW.State(list(st.objects.values()), [{k: v for k, v in r.items() if k != "variants"} for r in st.regions.values()])
    V3R.draw_env(ax, scene_ns, state_ns, title, slots=None)


def fig_move(plt):
    mv = load(RUN / "move" / "move_summary.json")
    e = V7.R.env()
    slots = {s["id"]: s for s in e["spec"]["slots"]}
    fig, axs = plt.subplots(1, 2, figsize=(14.5, 7.4))
    for ax, tp in zip(axs, mv["timepoints"]):
        did, k = tp["dialogue"], int(tp["round"][5:])
        state = next(p for p in V7.dialogue(did)["state"]["proposals"] if p["proposal_id"] == tp["base"])["state"]
        c = tp["counts_among_existing_candidates"]
        m1 = tp["selection"]["M1_move_goal_only"]
        _draw(ax, e["scene"], state, f"{tp['timepoint']}: {did} の {tp['base']}（{tp['label']}）\n対象を動かす候補 {c['moves_target']}（芝生の西の縁に近づく {c['closer_to_lawn_west_edge']}、5 条件を全て満たす {c['all_criteria_with_relative_passage（補足）']['1.0']}）")
        tgt = next(o for o in state["objects"] if o["id"] == tp["target_object_id"])
        ax.plot(tgt["x"], tgt["z"], "o", ms=17, mfc="none", mec=C["magenta"], mew=2.2, zorder=20)
        ax.annotate("対象のベンチ（南西の階段そば）", (tgt["x"], tgt["z"]), xytext=(tgt["x"] + 2.2, tgt["z"] + 2.0), fontsize=8, color=C["text"], arrowprops=dict(arrowstyle="-", color=C["text2"], lw=0.8), zorder=21)
        for srow in tp["single_edit_moves"]:
            s = slots[srow["slot"]]
            ok = srow["closer_to_lawn_edge"] and srow["target_available_after"]
            ax.plot(s["x"], s["z"], "D" if ok else "x", ms=6 if ok else 5, mfc=C["aqua"] if ok else "none", mec=C["aqua"] if ok else C["text2"], mew=1.2, zorder=18)
        to = (m1["chosen"]["diagnostics"] or {}).get("to")
        if to:
            ax.annotate("", (to["x"], to["z"]), (tgt["x"], tgt["z"]), arrowprops=dict(arrowstyle="->", color=C["orange"], lw=2), zorder=22)
            ax.text(to["x"] + 0.8, to["z"] + 0.6, "移動の操作目標を入れた時の移動先", fontsize=7.5, color=C["text"], zorder=23)
        ax.text(0.01, -0.03, f"実行時の案: {tp['selection']['M0_as_run']['chosen']['ops_text']}\n移動の操作目標を入れた時: {m1['chosen']['ops_text']}", transform=ax.transAxes, fontsize=7.5, color=C["text2"], va="top")
    fig.suptitle("r2B: 個別のベンチの移動の依頼（事後の診断）。◆＝対象を 1 編集で移せて、芝生の西の縁に近づき、利用できる置き場。×＝縁から遠ざかる・利用できない置き場。橙の矢印＝『対象を動かす』だけを今回の操作目標に数えた時に選ばれる移動\n"
                 "芝生の縁・通り道の条件は鍵に入れていない（T2 では、対象が南の縁沿いに東へ動く案が選ばれる）。保存した反応は、これらの案への反応ではない", fontsize=9, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0.03, 1, 0.93))
    fig.savefig(FIG / "v7_move.png", dpi=130)
    plt.close(fig)


def _tern(w, items):
    a, b, c = (w[i] for i in items)
    return b + c / 2.0, c * 0.8660254


def fig_diag39(plt):
    rows = load(RUN / "diag39" / "diag39_rows_main_3items.json")
    ITEM = {"event_area": "イベントの広さ", "rest_seats": "木の近くの席", "seats": "座席"}
    fig, axs = plt.subplots(1, 2, figsize=(13.5, 6.0))
    for ax, (skey, sc) in zip(axs, rows.items()):
        items = sc["speaker_items"]
        cells = sc["simplex"]["PB"]["cells"]
        shared = sorted({c["shared"] for c in cells}, key=lambda x: -sum(1 for c in cells if c["shared"] == x))
        alone = sorted({c["alone"] for c in cells}, key=lambda x: -sum(1 for c in cells if c["alone"] == x))
        cs = [C["blue"], C["orange"], C["aqua"]]
        mk = ["o", "s", "^"]
        tri = [_tern({items[0]: 1, items[1]: 0, items[2]: 0}, items), _tern({items[0]: 0, items[1]: 1, items[2]: 0}, items), _tern({items[0]: 0, items[1]: 0, items[2]: 1}, items)]
        ax.plot([p[0] for p in tri + tri[:1]], [p[1] for p in tri + tri[:1]], color=C["grid"], lw=1.2)
        for c in cells:
            x, y = _tern(c["w"], items)
            ax.plot(x, y, mk[alone.index(c["alone"])], ms=13, mfc=cs[shared.index(c["shared"])], mec="white", mew=1.5, alpha=0.9)
        for r in sc["rows"]:
            for m, col, marker in (("B", C["text"], "."), ("E", C["text"], "+")):
                x, y = _tern(r["modes"][m]["weights"]["PB"], items)
                ax.plot(x, y, marker, ms=7 if marker == "." else 8, color=col, mew=1.3, zorder=10)
        for (x, y), it, ha, va in zip(tri, items, ("right", "left", "center"), ("top", "top", "bottom")):
            ax.text(x + {"right": 0.08, "left": -0.08, "center": 0.0}[ha], y + (0.03 if va == "bottom" else -0.035), f"{ITEM[it]}＝1", fontsize=8.5, ha=ha, va=va, color=C["text"])
        h = [plt.Line2D([], [], marker="o", ls="", mfc=cs[i], mec="white", ms=10, label=f"共有の第一候補 {sid}（{sc['simplex']['PB']['shared_choice_counts'][sid]}/36 仮説）") for i, sid in enumerate(shared)]
        h += [plt.Line2D([], [], marker=mk[i], ls="", mfc="#cccccc", mec="white", ms=10, label=f"本人単独の第一候補 {aid}（{sc['simplex']['PB']['alone_choice_counts'][aid]}/36）") for i, aid in enumerate(alone)]
        h += [plt.Line2D([], [], marker=".", ls="", color=C["text"], ms=8, label="B（ベイズ更新）の期待重み（27 集合）"), plt.Line2D([], [], marker="+", ls="", color=C["text"], ms=8, label="E（順位方式）の重み（27 集合）")]
        ax.legend(handles=h, fontsize=7.5, frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.02), ncol=2)
        ax.set_title(f"{skey}: {sc['label']}（既存の {sc['candidate_set']['n']} 候補、基準 P001）", fontsize=9.5, loc="left", color=C["text"])
        ax.set_xlim(-0.06, 1.06)
        ax.set_ylim(-0.09, 0.93)
        ax.set_aspect("equal")
        ax.axis("off")
    fig.suptitle("PB の重みを 1 つの仮説（0.1 刻みの格子、36 個）に固定した時の第一候補（色＝他者 PA と集約した共有案、形＝PB 単独）。小さい印は、比較 0〜3 件の 27 通りの証拠集合で B・E が実際に取る重み\n"
                 "共有案が変わる仮説は 36 個のうち 1 個（イベントの広さに 0.8）だけで、B・E の重み（最大 0.48・0.50）はそこに届かない。27 集合の全てで A・B・E の共有案は同じ。人工の証拠による機構確認",
                 fontsize=9, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(FIG / "v7_diag39_simplex.png", dpi=130)
    plt.close(fig)


def fig_timing(plt):
    t = load(RUN / "timing" / "timing.json")
    fig, axs = plt.subplots(1, 4, figsize=(15, 3.9))
    for ax, r in zip(axs, t["rounds"]):
        parts = [("旧版", r["old"], C["text2"]), ("一段目", r.get("fast_stage1_only"), C["blue"]), ("二段目まで", r["fast"], C["aqua"])]
        for i, (lab, d, col) in enumerate(parts):
            if not d:
                continue
            g, s_ = d["generation"]["generate_total"], sum(d["scoring_by_mode"].values())
            ax.barh(i, g, height=0.55, color=col, edgecolor="white", linewidth=2)
            ax.barh(i, s_, left=g, height=0.55, color=col, alpha=0.55, edgecolor="white", linewidth=2)
            ax.text(g + s_, i, f"  {d['total']:.1f} 秒", va="center", fontsize=8, color=C["text"])
        ax.set_yticks(range(3))
        ax.set_yticklabels(["旧版", "高速化の一段目", "二段目まで"], fontsize=8)
        ax.invert_yaxis()
        ax.set_xlim(0, r["old"]["total"] * 1.28)
        ax.set_title(f"{r['label']}\n旧版の {r['speedup_total']:.1f} 倍。結果は{'全項目一致' if r['all_equal'] else '不一致あり'}", fontsize=8.5, loc="left", color=C["text"])
        ax.set_xlabel("秒（濃い部分＝候補生成、淡い部分＝A・B・E の採点）", fontsize=7.5)
        for s_ in ("top", "right"):
            ax.spines[s_].set_visible(False)
        ax.grid(axis="x", color=C["grid"], lw=0.8)
        ax.set_axisbelow(True)
    fig.suptitle("1 巡の候補生成と採点の時間（r1A の 4 巡。同じ計算機で並列 4。旧版と一段目は同時に、二段目は別の実行で測った）。照合: 候補集合のハッシュ・選択ID・物理配置・各人の s と U・適用した操作・同点の集合",
                 fontsize=9, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(FIG / "v7_timing.png", dpi=130)
    plt.close(fig)


def main():
    plt = RP._plt()
    FIG.mkdir(parents=True, exist_ok=True)
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    for name, fn in (("accept", fig_accept), ("quantity", fig_quantity), ("move", fig_move), ("diag39", fig_diag39), ("timing", fig_timing)):
        if what in ("all", name):
            fn(plt)
    print(sorted(p.name for p in FIG.glob("*.png")))


if __name__ == "__main__":
    main()
