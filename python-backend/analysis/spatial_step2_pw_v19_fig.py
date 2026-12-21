"""pw-dev-v19: 統制比較の図（依頼【4】【8】。V19-4d）。研究 API を使わない。保存済みの集計（v4d_agg.json）と評価側の詳細だけから描く（新しい選択の実行はない）。

  confirm_fig … 図 1: 重みから順位・最上位群・選択までの経路（A 対 B・B 対 E。候補集合ごと。履歴×巡の 18 組）
                図 2: 本人の重点希望と他者の既充足条件への影響（方式・候補集合ごと。人物・時点の 36 件）
                図 3: 基準配置と各方式の選択配置（同じ視点・同じ縮尺の 2D 俯瞰図。代表の組）
配色は色覚の多様性に配慮した固定の順（Okabe–Ito）。同じ区分は全ての図で同じ色。数値は図の中に直接書き、凡例を付ける。図ごとに、同じ内容の表（JSON）を保存する。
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
import spatial_step2_pw_v19 as M  # noqa: E402

sys.argv = _ARGV
V = M.V
RUN19, EVAL_DIR = M.RUN19, M.EVAL_DIR
FIG = RUN19 / "figures"
INK, GRID = "#222222", "#D9D9D9"
PATH_ORDER = ["W0_same_weights", "W1_weights_differ_no_rank_change", "W1b_rank_shift_without_strict_reversal", "W2_rank_change_outside_top_layer_only", "W3_reversal_in_top_layer_same_top_group", "W4_top_group_differs_same_first_candidate",
              "W5_first_candidate_differs"]
PATH_LABEL = {"W0_same_weights": "重みが同じ", "W1_weights_differ_no_rank_change": "重みは違うが順位は同じ", "W1b_rank_shift_without_strict_reversal": "順位の番号だけ動く（逆転なし）", "W2_rank_change_outside_top_layer_only": "逆転は最上位の層の外だけ",
              "W3_reversal_in_top_layer_same_top_group": "最上位の層で逆転・最上位群は同じ", "W4_top_group_differs_same_first_candidate": "最上位群が変わる・第一候補は同じ", "W5_first_candidate_differs": "第一候補が変わる"}
PATH_COLOR = {"W0_same_weights": "#BBBBBB", "W1_weights_differ_no_rank_change": "#56B4E9", "W1b_rank_shift_without_strict_reversal": "#9FD3F0", "W2_rank_change_outside_top_layer_only": "#0072B2",
              "W3_reversal_in_top_layer_same_top_group": "#009E73", "W4_top_group_differs_same_first_candidate": "#E69F00", "W5_first_candidate_differs": "#D55E00"}
OUT_ORDER = ["improved_kept", "improved_lost", "improved_others_zero", "unchanged", "worsened", "maintain_kept", "maintain_worsened", "no_opportunity", "not_evaluable"]
OUT_LABEL = {"improved_kept": "本人が改善・他者の既充足を維持", "improved_lost": "本人が改善・他者の既充足を喪失", "improved_others_zero": "本人が改善（他者の既充足 0 件・測定不能）", "unchanged": "機会はあるが変化なし", "worsened": "機会はあるが悪化",
             "maintain_kept": "既充足・維持の重点を保つ", "maintain_worsened": "既充足・維持の重点が悪化", "no_opportunity": "改善候補なし", "not_evaluable": "重点不明（評価の対象外）"}
OUT_COLOR = {"improved_kept": "#009E73", "improved_lost": "#D55E00", "improved_others_zero": "#8FD1B8", "unchanged": "#E69F00", "worsened": "#CC79A7", "maintain_kept": "#56B4E9", "maintain_worsened": "#0072B2", "no_opportunity": "#999999",
             "not_evaluable": "#DDDDDD"}


def _plt():
    import spatial_step2_pw_report as RP
    return RP._plt()


def out_bucket(o):
    if o == "own_improved_others_kept":
        return "improved_kept"
    if o == "own_improved_others_lost":
        return "improved_lost"
    if o.startswith("own_improved"):
        return "improved_others_zero"
    if o == "own_unchanged_with_opportunity":
        return "unchanged"
    if o == "own_worsened_with_opportunity":
        return "worsened"
    if o in ("maintain_kept", "satisfied_kept"):
        return "maintain_kept"
    if o in ("maintain_worsened", "satisfied_worsened"):
        return "maintain_worsened"
    if o in ("no_improving_candidate", "candidate_shortage", "search_truncated"):
        return "no_opportunity"
    return "not_evaluable"


def stacked(ax, rows, order, colors, labels, total):
    """rows: [(行の名前, {区分: 件数})]。横の積み上げ棒。区分の境に白の隙間、件数を棒の中に直接書く。"""
    ys = list(range(len(rows)))[::-1]
    for y, (name, cnt) in zip(ys, rows):
        left = 0
        for k in order:
            n = cnt.get(k, 0)
            if not n:
                continue
            ax.barh(y, n, left=left, height=0.56, color=colors[k], edgecolor="white", linewidth=1.5)
            if n / total >= 0.055:
                ax.text(left + n / 2, y, str(n), ha="center", va="center", fontsize=9, color=INK)
            left += n
    ax.set_yticks(ys)
    ax.set_yticklabels([r[0] for r in rows], fontsize=10, color=INK)
    ax.set_xlim(0, total)
    ax.xaxis.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(axis="both", length=0, colors=INK)


def legend(fig, order, colors, labels, used, ncol=3, y=0.02):
    import matplotlib.patches as mp
    hs = [mp.Patch(facecolor=colors[k], edgecolor="white", label=labels[k]) for k in order if k in used]
    fig.legend(handles=hs, loc="lower center", ncol=ncol, frameon=False, fontsize=9, bbox_to_anchor=(0.5, y))


def cmd_confirm_fig(a):
    plt = _plt()
    agg = V.load(sorted((RUN19 / "v4").glob("v4d_agg*.json"))[-1])
    FIG.mkdir(parents=True, exist_ok=True)
    out = {"figures": {}}
    # ---- 図 1: 経路
    t1 = agg["T1_choice_difference"]
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 3.4), sharey=True)
    used, tab1 = set(), {}
    for ax, cs in zip(axes, ("CS0", "CS1")):
        rows = [("A 対 B\n（重み更新の有無）", t1[cs]["A_vs_B"]["by_class"]), ("B 対 E\n（更新方式の違い）", t1[cs]["B_vs_E"]["by_class"])]
        stacked(ax, rows, PATH_ORDER, PATH_COLOR, PATH_LABEL, 18)
        ax.set_title(f"候補集合 {cs}（履歴 6 × 巡 3 ＝ 18 組）", fontsize=11, color=INK, loc="left")
        ax.set_xlabel("組の数", fontsize=9, color=INK)
        for _, c in rows:
            used |= {k for k, v in c.items() if v}
        tab1[cs] = {"A_vs_B": t1[cs]["A_vs_B"]["by_class"], "B_vs_E": t1[cs]["B_vs_E"]["by_class"]}
    fig.suptitle("重みの違いは、順位・最上位群・第一候補のどこまで届いたか", fontsize=12, color=INK, x=0.01, ha="left")
    legend(fig, PATH_ORDER, PATH_COLOR, PATH_LABEL, used, ncol=3, y=-0.02)
    fig.tight_layout(rect=(0, 0.14, 1, 0.94))
    p1 = FIG / "fig_v19_1_weight_to_choice.png"
    fig.savefig(p1, dpi=170, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    out["figures"]["fig1"] = {"path": M.rel_root(p1), "sha256": V.file_sha(p1), "title": "重みから順位・最上位群・選択までの経路", "table": tab1, "unit": "履歴×巡の組（候補集合ごとに 18）。同じ履歴の巡は独立した場面ではない"}
    # ---- 図 2: 影響
    rows2 = agg["T2_rows"]
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 3.9), sharey=True)
    used, tab2 = set(), {}
    for ax, cs in zip(axes, ("CS0", "CS1")):
        rs = []
        for m, lab in (("A", "A（等重み）"), ("B", "B（ベイズ更新）"), ("E", "E（順位重み）")):
            cnt = {}
            for r in rows2:
                if r["cs"] == cs:
                    b = out_bucket(r["outcome"][m])
                    cnt[b] = cnt.get(b, 0) + 1
            rs.append((lab, cnt))
            used |= set(cnt)
            tab2[f"{cs}|{m}"] = cnt
        stacked(ax, rs, OUT_ORDER, OUT_COLOR, OUT_LABEL, 36)
        ax.set_title(f"候補集合 {cs}（人物・時点 36）", fontsize=11, color=INK, loc="left")
        ax.set_xlabel("人物・時点の数", fontsize=9, color=INK)
    fig.suptitle("選ばれた配置は、本人の重点希望と他者の既充足条件をどうしたか", fontsize=12, color=INK, x=0.01, ha="left")
    legend(fig, OUT_ORDER, OUT_COLOR, OUT_LABEL, used, ncol=3, y=-0.04)
    fig.tight_layout(rect=(0, 0.16, 1, 0.94))
    p2 = FIG / "fig_v19_2_focus_and_others.png"
    fig.savefig(p2, dpi=170, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    out["figures"]["fig2"] = {"path": M.rel_root(p2), "sha256": V.file_sha(p2), "title": "本人の重点希望と他者の既充足条件への影響", "table": tab2, "unit": "人物・時点（履歴 6 × 巡 3 × 人物 2）。重点不明は評価の対象外として残す"}
    # ---- 図 3: 基準配置と選択配置（同じ視点・同じ縮尺）
    out["figures"]["fig3"] = layouts_figure(plt, agg)
    p, how = M.save_result("v4/v4e_figures.json", M.head("V19-4d_agg", "confirm_figures", M.FILES + (__file__,), **out, palette="Okabe–Ito（色覚の多様性に配慮した固定の順）", note="保存済みの集計だけから描いた。同じ内容の表を table に置く"))
    M.progress_update("V19-4d_agg", None, figures={"output": f"runs/{M.RUN_ID}/{p}", "files": [v["path"] for v in out["figures"].values() if isinstance(v, dict) and v.get("path")]})
    print(json.dumps({k: (v.get("path"), v.get("cells") if k == "fig3" else None) for k, v in out["figures"].items()}, ensure_ascii=False))


def pick_cells(agg):
    """代表の組（集計の結果から機械的に選ぶ規則）: ① A 対 B か B 対 E で第一候補が違う組があれば、その最初の組（履歴名・候補集合・巡の順）。なければ、重みが違って第一候補が同じ組の最初。
    ② 同じ方式で CS0 と CS1 の第一候補が違う組の最初（B）。"""
    cells = agg["cells"]
    diff = [c for c in cells if any(not c["pairs"][p]["first_candidate_same"] for p in c["pairs"])]
    wd = [c for c in cells if any(c["pairs"][p]["weights_differ"] for p in c["pairs"])]
    first = (diff or wd or cells)[0]
    t3 = [r for r in agg["T3_cs0_vs_cs1"]["rows"] if not r["same"] and r["mode"] == "B"]
    return first, (t3[0] if t3 else None), {"rule": "① 第一候補が方式で違う組の最初（なければ重みが違う組の最初）、② B で CS0 と CS1 の第一候補が違う組の最初", "n_choice_diff_cells": len(diff), "n_weight_diff_cells": len(wd), "n_cs_diff_rows_B": len(t3)}


def layouts_figure(plt, agg):
    import spatial_step2_pw_v18_run as R18
    import spatial_step2_pw_v19_cf as CF
    from plaza_backend.consensus_w import scene_w as SW
    det = V.load(sorted((EVAL_DIR / "confirm").glob("v4d_agg_detail*.json"))[-1])["cells"]
    first, csd, info = pick_cells(agg)
    E = R18.env18()
    given = CF.bases()
    base_states = [E["st0"]] + [g["state"] for g in given]
    rnd = R18.make_render18(RUN19, "figures/layouts")
    panels = []

    def add(title, state, key):
        st = SW.State.from_json(state) if "regions" in state and any("variants" in r for r in state["regions"]) else None
        full = state if st is not None else _with_variants(state, base_states[0])
        row = rnd(full, key, R18.quantities(full))
        panels.append((title, RUN19 / row["path"]))
    k = first["round"]
    tables = {}
    for cs in ("CS0", "CS1") if csd is None or (csd["history"], csd["round"]) == (first["history"], first["round"]) else (first["cs"],):
        t = CF.load_cell_table(V.load(sorted((RUN19 / "v4").glob("v4c_run*.json"))[-1])["runs"][f"{first['history']}|{cs}"]["rounds"][f"round{k}"]["table"]["path"])
        tables[cs] = t
    add(f"基準配置 P00{k}（{first['history']}・第 {k} 巡）", base_states[k], f"base_{first['history']}_r{k}")
    seen = {}
    for cs, t in tables.items():
        for m in ("A", "B", "E"):
            sig = t["modes"][m]["chosen"]
            seen.setdefault((cs, sig), []).append(m)
    for (cs, sig), ms in seen.items():
        m0 = ms[0]
        add(f"{cs}・方式 {'・'.join(ms)} の第一候補", tables[cs]["modes"][m0]["chosen_state"], f"{first['history']}_r{k}_{cs}_{''.join(ms)}")
    if csd is not None and (csd["history"], csd["round"]) != (first["history"], first["round"]):
        run = V.load(sorted((RUN19 / "v4").glob("v4c_run*.json"))[-1])["runs"]
        add(f"基準配置 P00{csd['round']}（{csd['history']}・第 {csd['round']} 巡）", base_states[csd["round"]], f"base_{csd['history']}_r{csd['round']}")
        for cs in ("CS0", "CS1"):
            t = CF.load_cell_table(run[f"{csd['history']}|{cs}"]["rounds"][f"round{csd['round']}"]["table"]["path"])
            add(f"{cs}・方式 B の第一候補", t["modes"]["B"]["chosen_state"], f"{csd['history']}_r{csd['round']}_{cs}_B")
    n = len(panels)
    cols = min(n, 3)
    rows_ = (n + cols - 1) // cols
    fig, axes = plt.subplots(rows_, cols, figsize=(4.6 * cols, 5.4 * rows_))
    axes = [axes] if n == 1 else list(getattr(axes, "flat", axes))
    import matplotlib.image as mi
    for ax, (title, p) in zip(axes, panels):
        ax.imshow(mi.imread(p))
        ax.set_title(title, fontsize=10, color=INK, loc="left")
        ax.axis("off")
    for ax in axes[n:]:
        ax.axis("off")
    fig.suptitle("基準配置と選ばれた配置（同じ視点・同じ縮尺の 2D 俯瞰図）", fontsize=12, color=INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.95), h_pad=4.0)             # 行の間をあける（上の行の数量の行と下の行の題が重ならないように）
    p3 = FIG / "fig_v19_3_layouts.png"
    fig.savefig(p3, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return {"path": M.rel_root(p3), "sha256": V.file_sha(p3), "title": "基準配置と各方式の選択配置", "panels": [{"title": t, "image": M.rel_root(p)} for t, p in panels], "cells": {"first": {q: first[q] for q in ("history", "cs", "round")}, "cs_diff": csd and {q: csd[q] for q in ("history", "round", "mode")}},
            "selection_rule": info, "render": "render18（pw-render-v18b）。全ての図で同じ視点（真上）・同じ縮尺"}


def _with_variants(stripped, ref_state):
    """形の候補を除いた配置に、描画に要る欄（領域の形の候補）を基準の配置から戻す（描画だけに使う。物体と領域の現在の形は変えない）。"""
    import copy
    ref = {r["id"]: r for r in ref_state["regions"]}
    out = copy.deepcopy(stripped)
    for r in out["regions"]:
        if "variants" not in r and ref.get(r["id"], {}).get("variants"):
            r["variants"] = copy.deepcopy(ref[r["id"]]["variants"])
    return out


COMMANDS = {"confirm_fig": cmd_confirm_fig}
