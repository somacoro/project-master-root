"""pw-dev-v3（2026-12-14）の図。保存結果（v3/runs/pw-v3-20261214a）から作る。API は使わない。

  python analysis/spatial_step2_pw_v3_report.py
出力: pref_weights/v3/report/figures/
  公開専用（支援側の保存物だけから作る。本人役に提示できる図の案）:
    v3_public_sakai_initial.png        … 境南の近似の公開初期配置。周辺の目印と出入口を記号で示す
    v3_public_sakai_progression.png    … 公開初期配置と各案の推移（v2 と同じ同点の扱い／開発規則）
    v3_public_lsite.png                … L字型の人工環境と各案
  研究者用（評価側の値を含む。本人役・支援側の入力に使わない）:
    v3_1_chain_suff_opgoal.png         … 発話 → 記録 → 重要度・十分性 → 選択 → 配置編集の例
    v3_2_split_P001_A_B.png            … 東西二広場の P001・A の選択・B の選択の配置・物理量・効用の対照
    v3_3_existence_selection.png       … 候補の存在・選択を分けた集計（比較1）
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
import spatial_step2_pw_v3 as V3  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene  # noqa: E402

C = RP.C
FIG = V3.OUT / "report" / "figures"
SUP, EVD = V3.SUP, V3.EVD
FAM_COLOR = {"existing": "#888888", "T": "#2a9d8f", "B": "#e76f51", "G": "#457b9d"}
JA = {"lawn_area": "芝生", "event_area": "イベント", "seats": "座席", "rest_seats": "木の近く", "bench_count": "台数"}
CH = {"improve": "改善", "maintain": "維持", "worsen": "悪化"}


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def draw_env(ax, scene, state, title, slots="family", entries=True):
    """公開の環境の図（除外領域・建物・出入口・目印つき）。私的な情報は描かない。"""
    from matplotlib.patches import Polygon
    RP.draw_state(ax, scene, state, title)
    for r in state.regions.values():
        if r["use"] in ("outside", "facility"):
            p = SW.shape_poly(r["shape"])
            ax.add_patch(Polygon(p, closed=True, facecolor="#dddddd" if r["use"] == "outside" else "#c9d6e8", edgecolor="#999999", lw=0.6,
                                 hatch="xx" if r["use"] == "outside" else None))
            lab = (r.get("labels") or [""])[0]
            if r["use"] == "facility":
                ax.text(sum(x for x, _ in p) / len(p), sum(z for _, z in p) / len(p), lab, fontsize=6, ha="center", va="center", color=C["text"])
    if slots == "family":
        for s in scene.spec["slots"]:
            fam = (s.get("family") or "existing")[0] if (s.get("family") or "existing") != "existing" else "existing"
            ax.plot(s["x"], s["z"], marker="x", color=FAM_COLOR.get(fam, "#888888"), ms=4.5, mew=1.0)
    if entries:
        W, H = scene.W, scene.H
        for e in scene.spec["site"].get("entries") or []:
            ax.plot(e["x"], e["z"], marker="^", color=C["orange"], ms=7, mec="white", mew=0.6, clip_on=False, zorder=5)
            dx = 0.8 if e["x"] <= 0.01 else -0.8 if e["x"] >= W - 0.01 else 0
            dz = 0.9 if e["z"] <= 0.01 else -0.9 if e["z"] >= H - 0.01 else 0
            ax.text(e["x"] + dx, e["z"] + dz, e["name"], fontsize=6, color=C["orange"], ha="left" if dx >= 0 else "right", va="bottom" if dz >= 0 else "top", zorder=6)
        pos = {"N": (W / 2, H + 2.2), "S": (W / 2, -6.2), "E": (W + 0.8, H / 2), "W": (-0.8, H / 2), "E/SE": (W + 0.8, H * 0.3), "N（北西寄り）": (W * 0.25, H + 2.2), "NW": (W * 0.2, H + 2.2),
               "SW": (0, -6.2)}
        for lm in scene.spec["site"].get("landmarks") or []:
            x, z = pos.get(lm["side"], (W / 2, H + 2.2))
            ax.text(x, z, f"◇{lm['name']}", fontsize=6.5, color=C["text2"], ha="center" if lm["side"].startswith(("N", "S")) else ("left" if x > W else "right"),
                    va="center", rotation=90 if lm["side"] in ("E", "W", "E/SE") else 0, clip_on=False)
        ax.set_xlim(-3.5, W + 3.5)
        ax.set_ylim(-7.2, H + 3.5)


def fig_public_sakai(plt):
    env_b = load(SUP / "candgen" / "env_sakai_base.json")["spec"]
    env_3 = load(SUP / "candgen" / "env_sakai_v3.json")["spec"]
    sb, s3 = EnvScene(env_b), EnvScene(env_3)
    fig, axs = plt.subplots(1, 2, figsize=(11.5, 6.2))
    draw_env(axs[0], sb, sb.initial_state(), "公開の初期配置 P000（近似）と、従来の置き場 23 か所（×、木の近くだけ）")
    draw_env(axs[1], s3, s3.initial_state(), "同じ初期配置と、公開環境から作った置き場（× 灰＝従来、緑＝木の周り、橙＝縁、青＝内部の格子）")
    fig.suptitle("【公開専用】境南を参考にした近似（利用者の推測図と市の募集チラシから。実寸・確定した現況ではない）。△ 出入口、◇ 周辺の目印。"
                 "班別の理想図・評価側の実現例は含まない", fontsize=8.5, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(FIG / "v3_public_sakai_initial.png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    # 推移（v2 と同じ同点の扱い／開発規則／v3 の置き場）
    rows = [("v2 と同じ同点の扱い（候補順）・置き場 23", load(SUP / "boundary" / "sakai_v2slots_support.json"), sb),
            ("開発規則（同点規則・未確定の保留）・置き場 23", load(SUP / "boundary" / "sakai_v2slots_support_v3dev.json"), sb),
            ("開発規則・公開環境から作った置き場", load(SUP / "candgen" / "run_SK_v3slots_full.json"), s3)]
    fig, axs = plt.subplots(3, 3, figsize=(15.5, 17.0))
    for i, (lab, rec, sc) in enumerate(rows):
        draw_env(axs[i][0], sc, sc.initial_state(), f"{lab}\nP000（公開の初期配置）", slots=None)
        for j, r in enumerate(rec["rounds"][:2]):
            reg = r["regional_after"]
            t = (f"{r['next']}: {r['chosen']['ops_text']}\n木の近くの席 西 {reg['西']['rest_seats']}・東 {reg['東']['rest_seats']}、中央のイベント {reg['中央']['event_M1']} m²、"
                 f"同点 {r['selection']['B']['n_ties']} 件、A=B {'○' if r['selection']['A']['chosen'] == r['selection']['B']['chosen'] else '×'}")
            draw_env(axs[i][j + 1], sc, SW.State.from_json(r["state_after"]), t, slots=None)
    fig.suptitle("【公開専用】公開の初期配置と各案の推移（公開の台本 G3-s1〜G4-c1 だけから）。上段は v2 の記述（西 3→9・東 0→0・中央 726.25 m²・A=B）の再現。"
                 "同点の中の別の置き場が選ばれると、東西の内訳が変わる", fontsize=8.5, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(FIG / "v3_public_sakai_progression.png", dpi=140, bbox_inches="tight")
    plt.close(fig)


def fig_public_lsite(plt):
    env = load(SUP / "candgen" / "env_lsite_TBG.json")["spec"]
    sc = EnvScene(env)
    rec = load(SUP / "candgen" / "run_LS_TBG.json")
    fig, axs = plt.subplots(1, 3, figsize=(16.0, 5.6))
    draw_env(axs[0], sc, sc.initial_state(), "P000（L字型の人工環境。× は公開環境から作った置き場）")
    for j, r in enumerate(rec["rounds"][:2]):
        held = sum((v for v in r["selection"]["B"]["held"].values()), [])
        t = f"{r['next']}: {r['chosen']['ops_text']}\n候補 {r['candidates']['n']}・同点 {r['selection']['B']['n_ties']}・保留 {[h['scope_key'] for h in held]}"
        draw_env(axs[j + 1], sc, SW.State.from_json(r["state_after"]), t, slots=None)
    fig.suptitle("【公開専用】開発に使っていない L 字型の人工環境（北東は敷地外、北西に売店）。同じ共通処理で範囲の決定・候補生成・採点・適用・再測定を通した。"
                 "「中央」はラベルの付いた領域がないので未確定のまま保留", fontsize=8.5, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIG / "v3_public_lsite.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_chain(plt):
    d = load(SUP / "integrate" / "suff_and_op_goal.json")["scenes"]["sk_split_path"]
    S = V3.V2.saved("sk_split_path")
    scene = S["scene"]
    cases = [("C2_both_suff", "双方が「十分」"), ("C4_G4_suff_G3_op_goal", "G4「十分」＋G3「次の案では増やして」"), ("C6_both_suff_G3_op_goal_east", "双方「十分」＋G3「次の案では東側の座席を」")]
    fig, axs = plt.subplots(2, 4, figsize=(17.0, 7.4), gridspec_kw={"height_ratios": [2.0, 1.5], "hspace": 0.12})
    RP.draw_state(axs[0][0], scene, SW.State.from_json(S["by_id"]["C2_000"]["state"]), "基準案 P001（15席）")
    axs[1][0].text(0, 1, "入力段階の公開発話（4件）\n G3: 中央はイベントに…／ベンチを増やして…／木の近くで休めるベンチ…\n G4: 芝生も座れる場所も欲しい\n\n"
                   "区別して記録するもの\n ・継続的な希望（項目×範囲×向き）\n ・重要度の比較（重みを更新）\n ・十分性（基準量を超える利益だけ 0。重みは不変）\n"
                   " ・今回の操作目標（今回の選択だけ。達成を先に見る）\n ・受容・譲歩・未確定（重みに入れない）", fontsize=7.2, va="top", transform=axs[1][0].transAxes, color=C["text"])
    axs[1][0].axis("off")
    for k, (cn, lab) in enumerate(cases):
        r = d[cn]["rules"]
        m = r["selection"]["modes"]["B"]
        c = S["by_id"][m["chosen"]]
        RP.draw_state(axs[0][k + 1], scene, SW.State.from_json(c["state"]), f"{lab}\n選択 {m['chosen']}（{m['ops_text']}）")
        us = [u for u in r["utterances"]]
        KJ = {"sufficiency": "十分性", "op_goal": "操作目標", "restated": "再言及"}
        lines = ["1巡目の公開発話:"] + [f" {u['person']}: {u['text']}\n      → {'・'.join(KJ.get(c_, c_) for c_ in u['classes'])}" for u in us]
        lines += ["記録:"] + [f" {p} 十分性 {r['records'][p]['sufficiency'] or '—'}" for p in ("G3", "G4")]
        lines += [f" 操作目標 {[(g['person'], JA[g['item']]) for g in r['selection']['op_goals']] or '—'}",
                  f"重み（B）G3 {{{', '.join(f'{JA[k2]} {v:.2f}' for k2, v in m['weights']['G3'].items())}}}",
                  f"       G4 {{{', '.join(f'{JA[k2]} {v:.2f}' for k2, v in m['weights']['G4'].items())}}}",
                  f"選択: 操作目標の未達 {m['op_unmet']}・同点 {m['n_ties']} 件",
                  f"適用後: 座席 {m['features_after']['seats']}・芝生 {m['features_after']['lawn_area']:.0f}・イベント {m['features_after']['event_area']:.0f}",
                  f"A・B・E の選択: {sorted({r['selection']['modes'][x]['chosen'] for x in ('A', 'B', 'E')})}"]
        axs[1][k + 1].text(0, 1, "\n".join(lines), fontsize=6.9, va="top", transform=axs[1][k + 1].transAxes, color=C["text"])
        axs[1][k + 1].axis("off")
    fig.suptitle("発話 → 記録 → 重要度・十分性 → 選択 → 配置編集（東西二広場、規則抽出から通した結果。開発用の発話による機構確認で、有効性の証拠ではない）",
                 fontsize=9, x=0.01, ha="left")
    fig.savefig(FIG / "v3_1_chain_suff_opgoal.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_split(plt):
    sid = "sk_split_path"
    sup = load(SUP / "partial" / f"{sid}.json")
    ev = load(EVD / "partial" / f"{sid}.json")
    S, scene_p, cands, meta, info = V3.partial_candidates(sid)
    by = {c["cand_id"]: c for c in cands}
    c = sup["conditions"]["V3_seats_first"]
    e = ev["conditions"]["V3_seats_first"]
    ids = [("L_00000", "P001（基準案）"), (c["chosen"]["A"], "A（等重み）の選択"), (c["chosen"]["B"], "B・E の選択")]
    fig, axs = plt.subplots(2, 3, figsize=(15.5, 8.2), gridspec_kw={"height_ratios": [2.0, 1.7], "hspace": 0.1})
    for k, (cid, lab) in enumerate(ids):
        pl = c["plans"][cid]
        RP.draw_state(axs[0][k], scene_p, SW.State.from_json(by[cid]["state"]), f"{lab}: {cid}\n{pl['ops_text']}")
        ln = [f"物理量: 芝生 {pl['features']['lawn_area']:.1f}・イベント {pl['features']['event_area']:.1f}・座席 {pl['features']['seats']}・木の近く {pl['features']['rest_seats']}",
              f"G4 重点（座席）{CH[pl['G4_focus_item']['seats']]}・非重点（芝生）{CH[pl['G4_non_focus_item']['lawn_area']]}",
              f"G3 の各項目: {', '.join(f'{JA[k2]} {CH[v]}' for k2, v in pl['G3_items'].items())}",
              "同じ推定モデルで採点した効用（支援側）と順位:"]
        for m in ("A", "B", "E"):
            b = pl["by_model"][m]
            ln.append(f"  {m}: U_G3 {b['U']['G3']:.3f}・U_G4 {b['U']['G4']:.3f}・F {b['F']:.4f}・共有 {b['rank_shared']} 位・G4単独 {b['rank_G4_alone']} 位")
        er = e["plans"][cid]
        ln.append("評価側の模擬効用（既存の設定／G4 の座席の飽和 21 の感度）:")
        ln.append(f"  G3 {er['G3']['base']:.3f}")
        for tid, v in er["G4"].items():
            ln.append(f"  G4 {tid.split(':')[1]}: {v['base']:.3f} ／ {v['seats21']:.3f}")
        axs[1][k].text(0, 1, "\n".join(ln), fontsize=7.2, va="top", transform=axs[1][k].transAxes, color=C["text"])
        axs[1][k].axis("off")
    fig.suptitle("東西二広場・芝生の部分形の別条件・座席優先（V3）: P001、A の選択、B・E の選択。A の選択時の効用と B の選択時の効用を直接比べず、同じモデルの行どうしで読む。"
                 "評価側の値は研究者用（支援側・本人役へ渡さない）", fontsize=8.6, x=0.01, ha="left")
    fig.savefig(FIG / "v3_2_split_P001_A_B.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_existence(plt):
    c1 = load(SUP / "compare" / "comparison1_candidates.json")
    rows = []
    for grp, glab in (("1a_object_slots", "置き場"), ("1b_region_shape", "形")):
        for k, v in c1[grp].items():
            for w in v["per_wish"] or []:
                f = w["focus"]
                rows.append((f"{glab}・{k.split('_')[0]}\n{f['person']} {JA[f['item']]}@{f['scope_key']}", w["old"], w["new"]))
    n = len(rows)
    fig, ax = plt.subplots(figsize=(13.5, 0.42 * n + 1.8))
    col = {"simultaneous_chosen": "#bfe6d6", "simultaneous_exists_not_chosen": "#f8cfa8", "no_simultaneous_candidate": "#cccccc", "no_candidate_improves_focus": "#e6e6e6"}
    lab = {"simultaneous_chosen": "同時成立が選ばれた", "simultaneous_exists_not_chosen": "あるが選ばれない", "no_simultaneous_candidate": "同時成立なし", "no_candidate_improves_focus": "改善する候補なし"}
    for i, (name, o, nw) in enumerate(rows):
        y = n - 1 - i
        for j, (side, x0) in enumerate(((o, 0.0), (nw, 1.0))):
            ax.barh(y + (0.18 if j == 0 else -0.18), 0.9, left=x0, height=0.32, color=col[side["status_B"]], edgecolor="white")
            ax.text(x0 + 0.02, y + (0.18 if j == 0 else -0.18), f"{'従来' if j == 0 else '拡張'}: 改善 {side['n_improve']}・同時成立 {side['n_simultaneous']}・{lab[side['status_B']]}",
                    fontsize=6.8, va="center", color=C["text"])
        ax.text(-0.02, y, name, fontsize=6.8, ha="right", va="center", color=C["text"])
    ax.set_xlim(-0.75, 2.0)
    ax.set_ylim(-0.7, n - 0.3)
    ax.axis("off")
    ax.set_title("比較1: 候補集合だけを変えた時の、希望ごとの候補の存在と選択（重み B・尺度・集約・基準案は固定。同時成立＝その希望の改善と、他の全ての有効な希望の維持）",
                 fontsize=8.5, loc="left", color=C["text"])
    fig.savefig(FIG / "v3_3_existence_selection.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    plt = RP._plt()
    for fn in (fig_public_sakai, fig_public_lsite, fig_chain, fig_split, fig_existence):
        try:
            fn(plt)
        except FileNotFoundError as e:
            print("skip", fn.__name__, e)
    print("figures", sorted(p.name for p in FIG.glob("*.png")))


if __name__ == "__main__":
    main()
