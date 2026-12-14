"""pw-followup（2026-12-14）の図表。保存した診断（runs/pw-followup-20261214a）と R1 の採点（r1/report/<run_id>）から作る。API は使わない。

  python analysis/spatial_step2_pw_followup_report.py [--r1-run pw-r1-20261214a]
出力: report_followup/figures/*.png・report_followup/tables_followup.md
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ.setdefault("PLAZA_API_DISABLED", "1")

import spatial_step2_pw as PW  # noqa: E402
import spatial_step2_pw_followup as FU  # noqa: E402
import spatial_step2_pw_report as RP  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import select as SL  # noqa: E402

OUT = PW.OUT
DIAG = OUT / "runs" / "pw-followup-20261214a"
REP = OUT / "report_followup"
FIG = REP / "figures"
C = RP.C
SNAME = RP.SNAME
METHODS = [("A_equal", "A 等重み", C["text2"]), ("B_grid_posterior", "B 格子の事後平均", C["blue"]),
           ("C_rank_posterior_konishi", "C 順位仮説の事後（小西）", C["violet"]), ("D_ordinal_finite_H", "D 順序だけ（保留は正解に数えない）", C["orange"]),
           ("E_fixed_rank", "E 固定順位重み 2/3・1/3", C["aqua"])]


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def fig_chain(plt):
    """東西二広場: P001・共有の選択・本人だけの選択（V2 B）・同時に満たす最良（V3）を並べ、推定 U と模擬の真の U を添える。"""
    sid = "sk_split_path"
    S = FU.saved(sid)
    scene = S["scene"]
    tr = load(DIAG / "diag_A_trace.json")[sid]["rows"]
    panels = [("C2_000", "P001（編集なし）"), ("C2_124", "共有の選択（全条件・A=B）"), ("C2_041", "G4 だけの選択（V2・B）"),
              ("C2_005", "芝生↑と G3 維持を同時に満たす最良（V3）")]
    fig, axes = plt.subplots(1, 4, figsize=(13.5, 3.0))
    for ax, (cid, title) in zip(axes, panels):
        c = S["by_id"][cid]
        st = SW.State.from_json(c["state"])
        r = tr.get(cid) or {}
        cond = "V2_lawn_first" if cid != "C2_005" else "V3_seats_first"
        b = (r.get("conditions") or {}).get(cond, {}).get("B", {})
        tu = (r.get("conditions") or {}).get(cond, {}).get("true_utility_G4", {})
        tu_mid = list(tu.values())[1] if len(tu) >= 2 else None
        RP.draw_state(ax, scene, st, f"{cid} {title}\n{FU.ops_text(c)}")
        if b:
            txt = (f"{'V2' if cond.startswith('V2') else 'V3'}・B: 推定 U_G3 {b['U']['G3']:.3f}・U_G4 {b['U']['G4']:.3f}\n"
                   f"順位 共有 {b['rank_shared']}・G4だけ {b['rank_G4_only']}\n"
                   f"模擬の真の U（評価側）G3 {r.get('true_utility_G3', float('nan')):.3f}・G4 {tu_mid if tu_mid is None else round(tu_mid, 3)}")
            ax.text(0, -0.2 * scene.H, txt, fontsize=7, color=C["text"], va="top")
    fig.suptitle("発話から選択まで（東西二広場）: 「座席を増やすことより芝生を広くすることを重視したい」（B=0.633）は G4 だけの選択を C2_041 に変えるが、"
                 "共有の選択 C2_124 は変えない。研究者が作った模式", fontsize=8.5, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0.0, 1, 0.93))
    fig.savefig(FIG / "fu1_split_chain.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def fig_rank_scatter(plt):
    sid = "sk_split_path"
    S = FU.saved(sid)
    ev = SL.Evaluator(S["scene"], S["tr"]["normalization"])
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.6), sharey=True)
    marks = {"C2_000": ("P001", C["text"]), "C2_124": ("共有の選択", C["blue"]), "C2_041": ("G4だけ（V2 B）", C["orange"]),
             "C2_005": ("同時に満たす最良", C["aqua"]), "C2_009": ("ベンチ撤去", C["magenta"]), "C2_016": ("ベンチ移動", C["violet"])}
    for ax, cond in zip(axes, ("V2_lawn_first", "V3_seats_first")):
        pm = FU.pm_from_saved(S["tr"], cond, "B")
        sh = FU.score_rows(ev, S["c2"], pm)
        al = FU.score_rows(ev, S["c2"], {"G4": pm["G4"]})
        xs = [sh["rank"][c["cand_id"]] for c in S["c2"]]
        ys = [al["rank"][c["cand_id"]] for c in S["c2"]]
        ax.scatter(xs, ys, s=9, color="#c4c4c4", edgecolor="none", label="候補（212）")
        for cid, (lab, col) in marks.items():
            ax.scatter([sh["rank"][cid]], [al["rank"][cid]], s=46, color=col, edgecolor="white", lw=1.2, zorder=3, label=f"{cid} {lab}")
            ax.annotate(cid, (sh["rank"][cid], al["rank"][cid]), xytext=(4, -9 if cid == "C2_000" else 3), textcoords="offset points", fontsize=7,
                        color=C["text"])
        ax.set_xlabel("共有の順位（G3・G4 の集約）")
        ax.set_title(f"{PW.CONDITIONS[cond]['label']}（B）", fontsize=8.5, loc="left")
        ax.invert_xaxis()
    axes[0].invert_yaxis()     # sharey なので1回だけ（2回だと元に戻る）
    axes[0].set_ylabel("G4 だけの順位")
    axes[1].legend(fontsize=6.8, frameon=False, loc="lower left")
    fig.suptitle("東西二広場の P002 候補212: G4 だけの順位と共有の順位（右上ほど良い）。本人の優先が上げる候補は共有では下位", fontsize=9, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIG / "fu2_rank_alone_vs_shared.png", dpi=160)
    plt.close(fig)


def fig_methods(plt):
    m = load(DIAG / "diag_C_methods.json")
    fig, axes = plt.subplots(2, 3, figsize=(12, 5.8), sharey=True)
    for j, sid in enumerate(SNAME):
        for i, cond in enumerate(("V2_lawn_first", "V3_seats_first")):
            ax = axes[i][j]
            pts = m[sid][cond]["per_truth"]
            x = [t["true_w_lawn"] for t in pts]
            for k, lab, col in METHODS:
                y = [t["counts"][k]["correct"] / t["n_evaluable"] for t in pts]
                ax.plot(x, y, "-o", color=col, lw=2, ms=4.5, label=lab)
            ys = {k: [t["counts"][k]["correct"] for t in pts] for k, _, _ in METHODS}
            groups = {}
            for k, _, _ in METHODS:
                groups.setdefault(tuple(ys[k]), []).append(k[0])
            same = ["=".join(v) for v in groups.values() if len(v) > 1]
            if same:
                ax.text(0.98, 0.04, "線が重なる: " + "、".join(same), transform=ax.transAxes, ha="right", fontsize=7, color=C["text2"])
            ax.set_xticks(x)
            ax.set_ylim(0.55, 1.02)
            ax.set_title(f"{SNAME[sid]}：{PW.CONDITIONS[cond]['label']}", fontsize=8.5, loc="left")
            if j == 0:
                ax.set_ylabel("評価可能な保持ペアでの正解率")
            if i == 1:
                ax.set_xlabel("模擬の真の芝生の重み（評価側だけ）")
    axes[0][0].legend(fontsize=6.8, frameon=False, loc="lower left")
    fig.suptitle("A〜E の保持ペア予測（150組。分母=評価可能な組。D の保留は正解に数えない）。B と固定重み E の優劣は場面と真の重みで入れ替わる",
                 fontsize=9, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIG / "fu3_methods_A_to_E.png", dpi=160)
    plt.close(fig)


def fig_scale(plt):
    b = load(DIAG / "diag_B_scale.json")["sk_split_path"]["conditions"]
    rows = []
    for cond, v in b.items():
        for t in v["heldout"]:
            for mode in (("A",) if cond.startswith("V1") else ("A", "B")):
                rows.append((f"{cond.split('_')[0]} 真wl={t['truth_id'].split('wl')[1]} {mode}" + ("（A=B）" if cond.startswith("V1") else ""),
                             t["saved_scale"][mode]["correct"], t["S1_scale"][mode]["correct"]))
    fig, ax = plt.subplots(figsize=(7.2, 0.3 * len(rows) + 1.2))
    for i, (lab, a, s1) in enumerate(rows):
        ax.plot([a, s1], [i, i], color="#bbbbbb", lw=1.5, zorder=1)
        ax.scatter([a], [i], color=C["text2"], s=26, zorder=2, label="保存の正規化幅（442・640）" if i == 0 else None)
        ax.scatter([s1], [i], color=C["blue"], s=26, zorder=2, label="S1（連結の最大 221・320）" if i == 0 else None)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows], fontsize=7)
    ax.set_xlabel("保持ペアの正解数（150組中）")
    ax.legend(fontsize=7, frameon=False, loc="upper left")
    ax.set_title("東西二広場: 支援側の正規化幅だけを変えた感度（truths.json は固定）", fontsize=8.5, loc="left")
    fig.tight_layout()
    fig.savefig(FIG / "fu4_scale_sensitivity_split.png", dpi=160)
    plt.close(fig)


def fig_r1(plt, r1):
    s = load(OUT / "r1" / "report" / r1 / "r1_summary.json")
    kinds = ["wish", "importance_comparison", "op_goal", "conditional_concession", "acceptance", "sufficiency", "withdrawal", "not_required",
             "conditional_wish", "observed_relation", "unsupported", "clarification"]
    ja = {"wish": "希望", "importance_comparison": "優先の比較", "op_goal": "操作目標", "conditional_concession": "条件付き譲歩", "acceptance": "受容",
          "sufficiency": "十分性", "withdrawal": "取り下げ", "not_required": "不要の表明", "conditional_wish": "条件付き希望",
          "observed_relation": "観測", "unsupported": "未対応", "clarification": "確認"}
    new = s["sets"]["new"]
    srcs = [("llm_by_kind", "実LLM I'（3回の合計）", C["blue"]), ("rule_v0_by_kind", "規則 v0", C["text2"]),
            ("rule_v0_plus_suff_by_kind", "規則 v0＋十分性", C["orange"])]
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.2), gridspec_kw={"width_ratios": [1.5, 1]})
    ax = axes[0]
    h = 0.26
    for j, (key, lab, col) in enumerate(srcs):
        ys, xs = [], []
        for i, k in enumerate(kinds):
            d = new[key].get(k)
            if d and d["gold"]:
                ys.append(i + (j - 1) * h)
                xs.append(d["recall"])
        ax.barh(ys, xs, height=h - 0.03, color=col, label=lab)
        for y_, x_ in zip(ys, xs):
            if x_ == 0:
                ax.text(0.01, y_, "0", va="center", fontsize=6.5, color=C["text2"])
    ax.set_yticks(range(len(kinds)))
    ax.set_yticklabels([ja[k] for k in kinds], fontsize=7.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.05)
    ax.set_xlabel("新規40発話の正解イベントの再現率（核: 種類＋対象）")
    ax.legend(fontsize=7, frameon=False, loc="lower right")
    ax.set_title("種類別の再現率", fontsize=8.5, loc="left")
    ax = axes[1]
    st = new["state"]
    ph = load(OUT / "r1" / "report" / r1 / "r1_posthoc.json")["new"]
    st = dict(st, records_same=ph["llm_records_same_incl_nonweight"])
    cats = [("same_as_gold", "希望・比較・重みが正解と一致"), ("records_same", "重みに入らない記録まで一致（許容解釈を含む）"),
            ("event_error_but_state_same", "イベントは誤り・重みは一致"),
            ("weights_differ", "重みが正解と違う"), ("items_differ", "希望の集合が違う"),
            ("wrong_update_when_none_needed", "不要な重みの更新"), ("shared_choice_changed", "保存候補で共有の選択が変わった")]
    vals = [st[k] for k, _ in cats]
    ax.barh(range(len(cats)), vals, color=[C["aqua"], C["aqua"], C["yellow"], C["orange"], C["orange"], C["magenta"], C["violet"]], height=0.6)
    for i, v in enumerate(vals):
        ax.text(v + 1, i, str(v), va="center", fontsize=7.5, color=C["text"])
    ax.set_yticks(range(len(cats)))
    ax.set_yticklabels([l for _, l in cats], fontsize=7.5)
    ax.invert_yaxis()
    ax.set_xlim(0, st["n"] * 1.12)
    ax.set_xlabel(f"呼び出し数（新規40×3＝{st['n']} のうち形式が有効なもの）")
    ax.set_title("状態更新（同じ更新前の状態に正解を適用した結果と比較）\n参考: 規則 v0 は40発話中16、v0＋十分性は18で記録まで一致", fontsize=8.5, loc="left")
    fig.suptitle(f"R1（{r1}、gpt-6.2-sol・reasoning low）: 新規40発話（作成者は開発担当。独立した人の発話ではない）", fontsize=9, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIG / "fu5_r1_extraction_and_state.png", dpi=160)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--r1-run", default=None)
    a = ap.parse_args()
    FIG.mkdir(parents=True, exist_ok=True)
    plt = RP._plt()
    fig_chain(plt)
    fig_rank_scatter(plt)
    fig_methods(plt)
    fig_scale(plt)
    if a.r1_run:
        fig_r1(plt, a.r1_run)
    print("figures", sorted(p.name for p in FIG.glob("*.png")))


if __name__ == "__main__":
    main()
