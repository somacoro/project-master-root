"""pw-dev-v2（2026-12-14）の図。保存結果（v2/runs/pw-v2-20261214a）から作る。API は使わない。

  python analysis/spatial_step2_pw_v2_report.py
出力: pref_weights/v2/report/figures/v2_*.png と、12/14 追加確認の図1の訂正版
      pref_weights/report_followup/figures/fu1_split_chain_corrected_20261214.png（元の fu1_split_chain.png は残す）
"""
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
import spatial_step2_pw_v2 as V2  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import select as SL  # noqa: E402
from plaza_backend.consensus_w import evaluate_w as EW  # noqa: E402

C = RP.C
RUN = V2.RUN
FIG = V2.OUT / "report" / "figures"
FU_FIG = PW.OUT / "report_followup" / "figures"
DIAG = PW.OUT / "runs" / "pw-followup-20261214a"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def scope_lines(ax, scene, labels=("東", "西"), center=False):
    from matplotlib.patches import Rectangle
    g = V2.G.geo_scopes(scene)
    for lab in labels:
        sc = g.get(lab) or {}
        if sc.get("rect"):
            x0, z0, x1, z1 = sc["rect"]
            ax.add_patch(Rectangle((x0, z0), x1 - x0, z1 - z0, fill=False, edgecolor=C["blue"] if lab == "東" else C["violet"], lw=0.9, ls=(0, (4, 2))))
            ax.text(x0 + 0.3, z1 - 0.4, lab, fontsize=7, color=C["blue"] if lab == "東" else C["violet"], va="top")
    if center and g.get("中央", {}).get("rect"):
        x0, z0, x1, z1 = g["中央"]["rect"]
        ax.add_patch(Rectangle((x0, z0), x1 - x0, z1 - z0, fill=False, edgecolor=C["orange"], lw=1.0, ls=(0, (2, 2))))
        ax.text(x0 + 0.3, z0 + 0.3, "中央（範囲）", fontsize=7, color=C["orange"])


# ------------------------------------------------------------------ 12/14 追加確認の図1の訂正版
def fig_fu1_corrected(plt):
    sid = "sk_split_path"
    S = FU.saved(sid)
    scene = S["scene"]
    tr = load(DIAG / "diag_A_trace.json")[sid]["rows"]
    panels = [("C2_000", "P001（編集なし）"), ("C2_124", "共有の選択（全条件・A=B）"), ("C2_041", "G4 だけの選択（V2・B）"),
              ("C2_005", "座席↑と G3 維持を同時に満たす最良（V3）")]
    fig, axs = plt.subplots(2, 4, figsize=(14.5, 5.6), gridspec_kw={"height_ratios": [2.2, 1.3], "hspace": 0.15})
    for k, (cid, title) in enumerate(panels):
        ax, tx = axs[0][k], axs[1][k]
        c = S["by_id"][cid]
        RP.draw_state(ax, scene, SW.State.from_json(c["state"]), f"{cid} {title}\n{FU.ops_text(c)}")
        r = tr.get(cid) or {}
        lines = []
        for cond, tag in (("V2_lawn_first", "V2 芝生重視"), ("V3_seats_first", "V3 座席重視")):
            b = (r.get("conditions") or {}).get(cond, {}).get("B", {})
            w = S["tr"]["conditions"][cond]["weights"]["B"]["G4"]
            tu = (r.get("conditions") or {}).get(cond, {}).get("true_utility_G4", {})
            tmid = list(tu.values())[1] if len(tu) >= 2 else None
            if b:
                lines += [f"【{tag}・B】G4 の重み 芝生 {w['lawn_area']:.3f}・座席 {w['seats']:.3f}",
                          f"  推定 U_G3 {b['U']['G3']:.3f}・U_G4 {b['U']['G4']:.3f}",
                          f"  順位 共有 {b['rank_shared']}・G4だけ {b['rank_G4_only']}",
                          f"  評価側 U_G4 {tmid if tmid is None else round(tmid, 3)}（模擬の真値 {list(tu)[1].split(':')[1] if len(tu) >= 2 else ''}）"]
        lines.append(f"評価側 U_G3 {r.get('true_utility_G3', float('nan')):.3f}")
        tx.text(0.0, 1.0, "\n".join(lines), fontsize=6.8, color=C["text"], va="top", transform=tx.transAxes)
        tx.axis("off")
    fig.suptitle("【訂正版 2026-12-14】発話から選択まで（東西二広場）。C2_005 は『芝生↑』ではなく『座席↑』と G3 の3項目の維持を同時に満たす候補（V3）。"
                 "V2・V3 の重み・順位・評価側の効用を別の行に分けた。元の図 fu1_split_chain.png は保持", fontsize=8.2, x=0.01, ha="left")
    fig.text(0.01, 0.01, "評価側の模擬効用は支援側の推定・選択に渡していない。研究者が作った模式（境南の実寸ではない）", fontsize=7, color=C["text2"])
    out = FU_FIG / "fu1_split_chain_corrected_20261214.png"
    fig.savefig(out, dpi=160, bbox_inches="tight")
    plt.close(fig)
    return out


# ------------------------------------------------------------------ 図1 処理の連鎖
def fig_chain(plt):
    from matplotlib.patches import FancyBboxPatch
    steps = [("公開発話", "例: 東側にも座れる場所がほしいです"),
             ("証拠（extract2）", "種類・項目・範囲（地理/用途領域/未確定）・向き(+/−/保つ/未確定)・評価可能性区分1〜5"),
             ("人物別の希望（wishset2）", "鍵=(項目, 範囲)。再言及/変更/取り下げ/再追加/条件付き/保留。話者の記録だけ更新"),
             ("人物モデル", "親項目の重み（A 等重み・B 事後・E 固定順位）＋範囲の内訳（平均）＋十分性の基準量"),
             ("共通候補（generate／slots）", "P001 から最大2編集。置き場の拡張（規則 E1〜E3）・芝生の形の候補"),
             ("採点（select2）", "範囲つきの値・十分性の上限・操作目標（範囲・向き）→ compromise-v1 の F+M"),
             ("選択と集計", "選択の後に同時成立の有無を判定（未選択/選択/同点/失敗/評価不能）"),
             ("編集の適用と再計算", "apply_edits → 特徴量・範囲つきの値を再計算（保存値と一致を確認）")]
    fig, ax = plt.subplots(figsize=(13, 2.9))
    n = len(steps)
    for i, (h, d) in enumerate(steps):
        x = i * 1.0
        ax.add_patch(FancyBboxPatch((x + 0.04, 0.1), 0.86, 0.8, boxstyle="round,pad=0.02", facecolor="#eef4fb" if i % 2 == 0 else "#f6f6f6",
                                    edgecolor="#9db7d5", lw=0.8))
        ax.text(x + 0.47, 0.78, h, ha="center", va="top", fontsize=7.6, color=C["text"], weight="bold")
        ax.text(x + 0.47, 0.6, "\n".join(d[j:j + 13] for j in range(0, len(d), 13)), ha="center", va="top", fontsize=6.0, color=C["text2"])
        if i < n - 1:
            ax.annotate("", xy=(x + 1.04, 0.5), xytext=(x + 0.9, 0.5), arrowprops=dict(arrowstyle="->", color="#777777", lw=0.9))
    ax.set_xlim(0, n)
    ax.set_ylim(0, 1)
    ax.axis("off")
    fig.suptitle("pw-dev-v2 の処理の連鎖（支援側。理想図・私的希望・評価側の設定は入らない）", fontsize=9, x=0.01, ha="left")
    fig.savefig(FIG / "v2_1_chain.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 図2 東西二広場 P001・C2_005・C2_124（＋拡張・部分形）
def fig_split(plt):
    sid = "sk_split_path"
    S = FU.saved(sid)
    scene = S["scene"]
    du = load(RUN / "support" / "suff" / "suff_importance.json")["delta_u"]
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 3.9))
    for ax, cid, title in zip(axes, ("C2_000", "C2_124", "C2_005"), ("P001", "共有の選択（V3・A/B/E とも）", "同時成立の最良（V3、共有4位）")):
        c = S["by_id"][cid]
        RP.draw_state(ax, scene, SW.State.from_json(c["state"]), f"{cid} {title}\n{FU.ops_text(c)}")
        scope_lines(ax, scene)
        row = du["rows"][cid]["s_and_U"]
        ev2 = V2.ev2_of(sid)
        e, w = ev2.value(c, "seats", {"kind": "geographic", "label": "東"}), ev2.value(c, "seats", {"kind": "geographic", "label": "西"})
        tr = S["truths"]
        tx = (f"東の座席 {e}・西の座席 {w}\n推定 U（G3/G4）A {row['A']['G3']['U']:.3f}/{row['A']['G4']['U']:.3f}・B {row['B']['G3']['U']:.3f}/{row['B']['G4']['U']:.3f}"
              f"・E {row['E']['G3']['U']:.3f}/{row['E']['G4']['U']:.3f}\n"
              f"評価側（模擬）G3 {EW.true_utility(c['features'], tr['G3']):.3f}・G4(V3 wl0.25) {EW.true_utility(c['features'], tr['G4']['V3_seats_first'][1]):.3f}")
        ax.text(0, -0.2 * scene.H, tx, fontsize=6.4, color=C["text"], va="top")
    fig.suptitle("東西二広場（V3 座席重視）: C2_124 と C2_005 の人物別の推定効用（同じ更新後のモデル）。破線=東・西の地理的範囲（中央通路の東端・西端）。"
                 "評価側の値は支援側に渡していない", fontsize=8.2, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(FIG / "v2_2_split_P001_C2_005_C2_124.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 図3 候補の存在と実際の選択
def fig_existence(plt):
    ex = load(RUN / "support" / "expand" / "expand_summary.json")
    pl = load(RUN / "support" / "expand" / "partial_lawn_condition.json")
    rows = []
    short = {"no_simultaneous_candidate": "なし", "simultaneous_exists_not_chosen": "あるが未選択", "simultaneous_chosen": "選択",
             "selection_failed": "失敗", "unevaluable": "評価不能"}
    for sid in V2.SCENES3:
        for cond in ("V2_lawn_first", "V3_seats_first"):
            cells = []
            for tag, src in (("従来", ex["scenes"][sid]["conditions"][cond]["modes"]), ("置き場拡張", None), ("芝生の部分形", None)):
                vals = []
                for m in ("A", "B", "E"):
                    if tag == "従来":
                        r = src[m]["old"]
                    elif tag == "置き場拡張":
                        r = ex["scenes"][sid]["conditions"][cond]["modes"][m]["expanded"]
                    else:
                        r = (pl["scenes"].get(sid) or {}).get("conditions", {}).get(cond, {}).get(m)
                    if r is None:
                        vals.append(None)
                        continue
                    t = r["tally"]
                    vals.append((short[t["status_after_selection"]["status"]], t["and_G3_all_maintained"], r["shared"]["chosen"]))
                if all(v is None for v in vals):
                    cells.append("対象外（芝生が最大）")
                    continue
                same = len({v[2] for v in vals}) == 1
                st = "・".join(sorted({v[0] for v in vals}))
                cells.append(f"{st}（同時成立 {vals[0][1]}）\n選択 {'A=B=E ' + vals[0][2] if same else ' / '.join(f'{m}:{v[2]}' for m, v in zip('ABE', vals))}")
            rows.append((f"{RP.SNAME[sid]}\n{PW.CONDITIONS[cond]['label']}", cells))
    fig, ax = plt.subplots(figsize=(12.5, 0.75 * len(rows) + 1.2))
    ax.axis("off")
    cols = ["場面・重点", "従来の候補（808 の内訳）", "置き場の拡張（規則 E1〜E3）", "芝生の部分形（large_slotsafe）"]
    xs = [0.0, 0.2, 0.47, 0.74]
    for x, h in zip(xs, cols):
        ax.text(x, 1.0, h, fontsize=8, weight="bold", color=C["text"], va="bottom", transform=ax.transAxes)
    for i, (lab, cells) in enumerate(rows):
        y = 0.95 - (i + 1) * (0.92 / len(rows))
        ax.text(xs[0], y, lab, fontsize=7.2, color=C["text"], transform=ax.transAxes)
        for x, cell in zip(xs[1:], cells):
            col = C["aqua"] if "選択" in cell.split("（")[0] and "未選択" not in cell.split("（")[0] else (C["orange"] if "未選択" in cell else C["text2"])
            ax.text(x, y, cell, fontsize=7.0, color=col, transform=ax.transAxes)
    fig.suptitle("同時成立候補（重点項目の改善＋G3 の3項目の維持）の有無と、選択の後に判定した状態。同時成立は従来指標で、必須制約ではない", fontsize=8.6, x=0.01, ha="left")
    fig.savefig(FIG / "v2_3_existence_vs_selection.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 図4 範囲の前後
def fig_regions(plt):
    S = FU.saved("sk_split_path")
    L = FU.saved("sk_center_limited")
    fig, axes = plt.subplots(1, 4, figsize=(15, 3.6))
    ev_s, ev_l = V2.ev2_of("sk_split_path"), V2.ev2_of("sk_center_limited")
    for ax, cid in zip(axes[:2], ("C2_019", "C2_020")):
        c = S["by_id"][cid]
        RP.draw_state(ax, S["scene"], SW.State.from_json(c["state"]), f"東西二広場 {cid}\n{FU.ops_text(c)}")
        scope_lines(ax, S["scene"])
        ax.text(0, -0.2 * S["scene"].H, f"従来の4指標は同じ／東の座席 {ev_s.value(c, 'seats', {'kind': 'geographic', 'label': '東'})}"
                f"・西の座席 {ev_s.value(c, 'seats', {'kind': 'geographic', 'label': '西'})}", fontsize=7, color=C["text"], va="top")
    for ax, cid in zip(axes[2:], ("C2_072", "C2_084")):
        c = L["by_id"][cid]
        RP.draw_state(ax, L["scene"], SW.State.from_json(c["state"]), f"中央・狭い {cid}\n{FU.ops_text(c)}")
        scope_lines(ax, L["scene"], labels=(), center=True)
        r = ev_l.rv.event_in_scope(c, "中央")
        ax.text(0, -0.2 * L["scene"].H, f"敷地全体のイベント {c['features']['event_area']:.0f}／中央で切り出し M1 {r['M1']:.0f}・敷地最大成分∩中央 M0 {r['M0']:.0f} m²",
                fontsize=7, color=C["text"], va="top")
    fig.suptitle("範囲の指定で評価値が変わる例。左2: 地理的範囲『東』（中央通路の東端 x>20）の座席 6 対 9。右2: 『中央』のイベント空間（M1）168 対 184 m²",
                 fontsize=8.4, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(FIG / "v2_4_region_scope_before_after.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 図5 十分性の条件
def fig_suff(plt):
    d = load(RUN / "support" / "suff" / "suff_importance.json")
    conds = list(V2.DEF_SUFF["conditions"])
    lab = {"S0_none": "S0 なし", "S1_G4_suff": "S1 G4 十分", "S2_both_suff": "S2 双方 十分", "S3_G4_suff_G3_add_wish": "S3 G4 十分＋G3 追加",
           "S3op_G4_suff_G3_add_op_goal": "S3op（操作目標にならず S3 と同じ）"}
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 3.8), sharey=True)
    for ax, sid in zip(axes, V2.DEF_SUFF["scenes"]):
        res = d["scenes"][sid]
        ys = []
        for i, cn in enumerate(conds):
            v = res[cn]["modes"]["B"]["variants"]["suff_on"]
            ys.append(v["features_recomputed"]["seats"])
            ax.bar(i, v["features_recomputed"]["seats"], color=C["blue"] if v["chosen"] != "C2_000" else "#bbbbbb", width=0.6)
            ax.text(i, v["features_recomputed"]["seats"] + 0.3, f"{v['chosen']}\n評価側 G3 {v['evaluator_only']['G3:base']:.3f}\n対照(21席) {v['evaluator_only']['G3:seats_need21']:.3f}",
                    ha="center", fontsize=6.4, color=C["text"])
        ax.axhline(15, color=C["text2"], lw=0.8, ls=(0, (3, 2)))
        ax.text(len(conds) - 0.5, 15.2, "P001 の座席 15（十分性の基準量）", fontsize=6.5, color=C["text2"], ha="right")
        ax.set_xticks(range(len(conds)))
        ax.set_xticklabels([lab[c] for c in conds], fontsize=6.6, rotation=12)
        ax.set_ylim(0, 27)
        ax.set_title(RP.SNAME[sid] + "（B。A も同じ選択）", fontsize=8.5, loc="left")
    axes[0].set_ylabel("選んだ案の座席数（再計算）")
    fig.suptitle("十分性の条件（suff-cap-v1）。G4 だけが十分と言っても G3 の増席は残り、双方が十分と言うと増席しない。対照（評価側だけ・G3 が21席必要）では S2 の選択が損になる",
                 fontsize=8.4, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(FIG / "v2_5_sufficiency_conditions.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 図6 境南の近似
def fig_sakai(plt):
    from plaza_backend.consensus_w2 import sakaiminami as SK
    from matplotlib.patches import Polygon
    scene = SK.scene()
    sup = load(RUN / "support" / "sakai" / "pipeline_support.json")["record"]
    ev = load(RUN / "evaluator_only" / "sakai" / "structured_and_realizations.json")["realizations"]
    panels = [("初期配置（近似）P000", scene.initial_state(), "公開"),
              ("3班の実現例（評価側）", SW.State.from_json(ev["group3"]["state"]), "評価側だけ"),
              ("4班の実現例（評価側）", SW.State.from_json(ev["group4"]["state"]), "評価側だけ"),
              (f"共有案 P001（{sup['rounds'][0]['chosen_ops_text']}）", SW.State.from_json(sup["rounds"][0]["state_after"]), "公開発話だけ"),
              (f"共有案 P002（{sup['rounds'][1]['chosen_ops_text']}）", SW.State.from_json(sup["rounds"][1]["state_after"]), "公開発話だけ")]
    fig, axes = plt.subplots(1, 5, figsize=(17.5, 4.4))
    for ax, (t, st, who) in zip(axes, panels):
        RP.draw_state(ax, scene, st, f"{t}\n［{who}］")
        for r in st.regions.values():
            if r["use"] in ("outside", "facility"):
                ax.add_patch(Polygon(SW.shape_poly(r["shape"]), closed=True, facecolor="#e2e2e2" if r["use"] == "outside" else "#c9d6e8",
                                     edgecolor="#999999", lw=0.6))
                if r["use"] == "facility":
                    p = SW.shape_poly(r["shape"])
                    ax.text(sum(x for x, _ in p) / len(p), sum(z for _, z in p) / len(p), "トイレ", fontsize=6, ha="center", va="center")
        scope_lines(ax, scene, labels=(), center=True)
    fig.suptitle("境南を参考にした近似（initial_state.png＝利用者の推測図から。実寸・確定した現況ではない）。実現例は評価側だけで、支援側の候補・選択には使っていない。"
                 "テーブル・ステージ・テント・散策路・自転車の経路は未対応", fontsize=8.2, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(FIG / "v2_6_sakaiminami_progression.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    plt = RP._plt()
    fig_fu1_corrected(plt)
    fig_chain(plt)
    fig_split(plt)
    fig_existence(plt)
    fig_regions(plt)
    fig_suff(plt)
    fig_sakai(plt)
    print("figures", sorted(p.name for p in FIG.glob("*.png")), (FU_FIG / "fu1_split_chain_corrected_20261214.png").exists())


if __name__ == "__main__":
    main()
