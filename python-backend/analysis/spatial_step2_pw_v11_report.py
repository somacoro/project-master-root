"""pw-dev-v11 の図と表（送信なし）。保存した診断の出力（runs/<run>/）と、作り直せる候補集合（作業用の場所）から作る。

  v11_fig1_p002_expansion.png … P002 から選ばれる案を、評価だけを変えた時（CS0）と、候補生成を広げた時（A・B）で並べる（同じ視点・同じ縮尺）
  v11_fig2_paths.png          … 幅 1.5 m の通れる面と連結成分（接続）、芝生の周回の可否（P002 と、芝生を中の形にした配置）
  tables_v11.json             … 結果書に使う表の値（保存した出力からの抜き出し）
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
import spatial_step2_pw_v11 as V11  # noqa: E402

sys.argv = _ARGV
import numpy as np  # noqa: E402

from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w9 import meaning9 as M9  # noqa: E402
from plaza_backend.consensus_w11 import paths11 as PA11  # noqa: E402

V10, V7 = V11.V10, V11.V7
FIG = V11.OUT11 / "report" / "figures"
C = RP.C
load, out_path = V11.load, V11.out_path
TARGET = V11.TARGET


def _panel(ax, e, cx, c, base_state, title, foot, slots=None):
    ev = cx["ev"]
    south = V10.scope_of(cx, "南")
    RP7._draw(ax, e["scene"], c["state"], title)
    ax.axhline(20.75, color=C["text2"], lw=0.7, ls=(0, (4, 4)), zorder=5)
    ax.text(0.4, 21.0, "南北の中線（南側＝これより下）", fontsize=7.2, color=C["text2"], zorder=6)
    for s in slots or []:
        ax.plot(s["x"], s["z"], marker="^", ms=5.5, mfc="none", mec=C["violet"], mew=0.9, zorder=18)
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
            ax.annotate(f"南側の最大のまとまり {g['seats']} 席", (mx, mz), xytext=(mx + 2.5, mz + 4.2), fontsize=8.4, color=C["text"], arrowprops=dict(arrowstyle="-", color=C["text2"], lw=0.8), zorder=23)
    for oid, o in objs.items():
        if o.get("type") == "bench" and oid not in base_objs:
            ax.plot(o["x"], o["z"], "o", ms=18, mfc="none", mec=C["magenta"], mew=2.2, zorder=21)
    if TARGET in objs and TARGET in base_objs:
        o, b = objs[TARGET], base_objs[TARGET]
        if (round(o["x"], 3), round(o["z"], 3)) != (round(b["x"], 3), round(b["z"], 3)):
            ax.annotate("", xy=(o["x"], o["z"]), xytext=(b["x"], b["z"]), arrowprops=dict(arrowstyle="-|>", color=C["blue"], lw=2.0), zorder=22)
            ax.plot(b["x"], b["z"], "s", ms=11, mfc="none", mec=C["blue"], mew=1.6, zorder=21)
        else:
            ax.plot(b["x"], b["z"], "s", ms=15, mfc="none", mec=C["blue"], mew=1.8, zorder=21)
    ax.text(0.01, -0.02, foot, transform=ax.transAxes, fontsize=8.0, color=C["text2"], va="top")


def _foot(v, path=None):
    ck = v["checks"]
    lp = (path or {}).get("loop_clear", ck.get("loop_clear"))
    return (f"全域 {ck['seats']} 席、南側の席数の変化 {ck['south_delta']:+d} 席（南側への追加 {ck['added_in_south']} 台、最大のまとまり {ck['cluster_south']} 席）\n"
            f"対象の移動 {'あり' if ck['moved'] else 'なし'}・西の縁の関係 {'達成' if ck['relation'] else '未達'}、編集 {v['n_edits']} 件、周回 {'可' if lp else '不可'}\n"
            f"推定効用 G3 {v['U']['G3']:.3f}・G4 {v['U']['G4']:.3f}、F+M {v['total']:.6f}、未達 {v['unmet']} 件")


def fig_expansion(plt):
    did, k = "r2B", 2
    e = V7.R.env()
    cx0 = V11.context(did, k)
    base_state = cx0["props"]["P002"]["state"]
    st0 = SW.State.from_json(base_state)
    cs0, _ = V10.named_set(did, "P002", "P003", st0, cx0, [TARGET])
    by0 = {c["cand_id"]: c for c in cs0}
    x0, sa, sn = (load(out_path("p002", f"p002_{c}_gather.json")) for c in ("X0", "S-act", "S-net"))
    ea, eb = load(out_path("expand", "expand_A_X0_gather.json")), load(out_path("expand", "expand_B_X0_gather.json"))
    spec_b, _, slots_b = V11.spec_B(did, k)
    cxb = V11.context(did, k, spec_b, "CSB")
    ca = {c["cand_id"]: c for c in V11.cs_candidates("A", did, k, cx0, st0, [TARGET])[0]}
    cb = {c["cand_id"]: c for c in V11.cs_candidates("B", did, k, cxb, st0, [TARGET])[0]}
    panels = [("基準案 P002（実際の提示案）", x0["base"], by0[x0["base"]["cand_id"]], cx0, None, None),
              ("既存の候補・評価 X0／X1（v10 の統合条件。南側への追加は見ない）", x0["chosen"], by0[x0["chosen"]["cand_id"]], cx0, None, None),
              ("既存の候補・評価 S-act／S-cond（南側への追加を独立に見る）", sa["chosen"], by0[sa["chosen"]["cand_id"]], cx0, None, None),
              ("既存の候補・評価 S-net（南側の席数の純増として見る。増設だけの案）", sn["chosen"], by0[sn["chosen"]["cand_id"]], cx0, None, None),
              ("候補の拡張 A（既存の置き場。対象の移動 1＋増設 2 の 3 編集）", ea["chosen"], ca[ea["chosen"]["cand_id"]], cx0, None, ea["chosen"]["path"]),
              ("候補の拡張 B（生成した置き場 △ を足す。2 編集）", eb["chosen"], cb[eb["chosen"]["cand_id"]], cxb, slots_b, eb["chosen"]["path"])]
    fig, axs = plt.subplots(2, 3, figsize=(19.8, 15.6))
    for ax, (label, v, c, cx, slots, path) in zip(axs.flat, panels):
        _panel(ax, e, cx, c, base_state, f"{label}\n{v['ops_text']}", _foot(v, path), slots)
    fig.suptitle("r2B の P002 から選ばれる案: 希望の記録と評価だけを変えた時（上段中・右、下段左）と、候補生成を広げた時（下段中・右）。同じ視点・同じ縮尺。\n"
                 "桃色の丸＝追加されたベンチ、青の矢印＝名指しされたベンチ（南西の階段そば）の移動、青の四角＝そのベンチの元の位置、橙の線＝中心間 3.5 m 以内で連結した南側のベンチ、紫の △＝生成した置き場。\n"
                 "どれも保存した履歴の上の 1 巡の選び直し（事後・探索的）で、提示していない案への本人役の反応は観測していない。閾値と生成の設定は研究者の設定", fontsize=9.6, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0.02, 1, 0.94), h_pad=9.5)
    fig.savefig(FIG / "v11_fig1_p002_expansion.png", dpi=105)
    plt.close(fig)


def fig_paths(plt):
    cx = V11.context("r2B", 2)
    scene = cx["scene"]
    g = scene.grid
    st2 = SW.State.from_json(cx["props"]["P002"]["state"])
    stm, _ = SW.apply_edits(scene, st2, [{"op": "set_region_variant", "id": "R_lawn_c", "variant": "mid"}])
    fig, axs = plt.subplots(1, 2, figsize=(13.6, 7.0))
    ext = (0, scene.W, 0, scene.H)
    for ax, (name, st) in zip(axs, (("P002（芝生は大の形）", st2), ("P002 の芝生を中の形にした配置", stm))):
        m = PA11.walk_mask(scene, st, 1.5)
        lab_, n = PA11.components(m)
        con = PA11.connect(scene, st, 1.5)
        lp = PA11.loop(scene, st, 1.5)
        img = np.where(lab_ > 0, lab_, np.nan)
        ax.imshow(img, origin="lower", extent=ext, cmap="Blues", vmin=0, vmax=max(n, 1) + 1, alpha=0.55, zorder=1)
        for r in st.regions.values():
            if r["use"] == "lawn" and SW.shape_area(r["shape"]) > 0:
                p = SW.shape_poly(r["shape"])
                ax.fill([q[0] for q in p], [q[1] for q in p], color=C["green"], alpha=0.25, zorder=2)
                ax.plot([q[0] for q in p] + [p[0][0]], [q[1] for q in p] + [p[0][1]], color=C["green"], lw=1.2, zorder=3)
        for o in st.objects.values():
            ax.plot(o["x"], o["z"], "s" if o["type"] == "bench" else "o", ms=7 if o["type"] == "bench" else 4, color=C["orange"] if o["type"] == "bench" else C["text2"], zorder=4)
        for en in scene.spec["site"].get("entries") or []:
            ax.plot(en["x"], en["z"], marker="D", ms=8, color=C["magenta"], zorder=6, clip_on=False)
            ax.annotate(en["name"], (en["x"], en["z"]), xytext=(6, -12) if en["z"] >= scene.H - 1e-6 else (4, 4), textcoords="offset points", fontsize=8.2, color=C["text"], zorder=7)
        ax.set_xlim(0, scene.W)
        ax.set_ylim(0, scene.H)
        ax.set_aspect("equal")
        ax.grid(False)
        ax.set_title(f"{name}\n出入口の組 {con['n_connected']}/{con['n_pairs']} がつながる（成分 {con['n_components']}）、芝生の周回 {'可' if lp and lp['clear'] else '不可'}", fontsize=9.4, loc="left", color=C["text"], pad=12)
    fig.suptitle("幅 1.5 m の正方形が通れる面（青。芝生と物体の外形を除く）と、出入口（桃色の ◆）。橙の ■＝ベンチ、灰色の ●＝木。\n"
                 "接続（出入口の間がつながるか）と周回（芝生の外側 4 m の帯を一周できるか）は別の評価で、P002 は接続が全て成り立つが周回はできない。0.5 m の格子の近似（開発診断）", fontsize=9.4, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIG / "v11_fig2_paths.png", dpi=110)
    plt.close(fig)


def tables():
    p002 = load(out_path("p002", "p002_summary.json"))
    exp = load(out_path("expand", "expand_summary.json"))
    u1 = load(out_path("pubenv", "u1_summary.json"))
    w = load(out_path("weights", "weights.json"))
    lw = load(out_path("lawn", "lawn_paths.json"))
    row = lambda r: {k: r[k] for k in ("condition", "seat_eval", "chosen", "ops_text", "class", "unmet", "F", "M", "total", "U", "checks", "n_same_key", "modes_agree")}  # noqa: E731
    out = {"p002_existing": {"check_counts": p002["check_counts"], "table": [dict(row(r), ref_ranks=r["ref_ranks"], best_ranks=r["best_ranks"], n_tier=r["n_tier"], unmet_histogram=r["unmet_histogram"]) for r in p002["table"]]},
           "expansion": {k: {"n": v["check_counts"]["n"], "counts": v["check_counts"], "generation": v["generation"], "slots": v.get("slots")} for k, v in exp["spaces"].items()},
           "expansion_table": [dict({k: r[k] for k in ("space", "condition", "seat_eval", "n", "chosen", "ops_text", "n_edits", "unmet", "F", "M", "total", "U", "checks", "path", "n_joint", "joint_best", "u3_choice_rank_here", "common_all_equal", "timing_sec", "sec")}) for r in exp["table"]],
           "u1": {"regression": u1["regression_vs_v10_saved"], "CS1": u1["CS1"], "saturation": u1["saturation"]["by_site_feature"], "carry_over": u1["carry_over"], "level_reading_counts": u1["two_measures"]["level_reading_counts"],
                  "selection": u1["selection"]},
           "weights": {k: {kk: v[kk] for kk in ("n_candidates", "min_unmet", "n_in_min_unmet_tier", "n_distinct_totals_in_tier_B", "chosen_by_mode", "artificial_weight_grid", "aux_without_unmet_first_changes_choice", "reachable_weights")} for k, v in w["r2B"].items()},
           "lawn": {"by_shape": {k: {kk: v[kk] for kk in v if kk != "rows"} for k, v in lw["lawn"]["by_shape"].items()}, "typed": lw["lawn"]["typed_variant_move_add"], "path_rule": lw["path_rule_at_P002"], "selection": lw["lawn_candidate_space"]["selection"]}}
    V11.jdump(V11.OUT11 / "report" / "tables_v11.json", dict({"impl_sha": V11.impl_sha(), "run_id": V11.RUN_ID, "note": "保存した出力からの抜き出し（結果書の表の元の値）"}, **out))


def main():
    plt = RP._plt()
    FIG.mkdir(parents=True, exist_ok=True)
    tables()
    fig_expansion(plt)
    fig_paths(plt)
    print("saved", sorted(p.name for p in FIG.glob("v11_fig*.png")))


if __name__ == "__main__":
    main()
