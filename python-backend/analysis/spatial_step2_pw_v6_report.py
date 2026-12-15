"""pw-dev-v6 の図（教授向けの資料を含む）。保存済みの記録から描くだけで、送信・再採点はしない。

  v6_1_supp_plans.png        … v5 の補足分析: 基準案 P001 と 3 案（y・x・z）を同じ視点・縮尺で
  r2_overview.png            … R2 の全予定対話の条件と結果の一覧
  r2_<対話ID>.png            … 対話ごとの推移（各人の模式図・公開の初期配置・提示した各案・最終案）を同じ視点・縮尺で
  r2_weights.png             … 各巡の B の重み（人物別・項目別）と、同じ時点の A・B の案の異同
図に入れる私的な情報（模式図・私的条件の充足）は評価側の資料で、本人役・支援側へ戻さない。
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"

import spatial_step2_pw_report as RP  # noqa: E402
import spatial_step2_pw_v3_report as V3R  # noqa: E402
import spatial_step2_pw_v6_r2 as R  # noqa: E402
import spatial_step2_pw_v6_r2_eval as EV  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w2 import sakaiminami_private as SKP  # noqa: E402
from plaza_backend.consensus_w3.env import EnvScene  # noqa: E402

FIG = R.OUT / "report" / "figures"
C = RP.C
STATUS_JA = {"accept": "受容", "accept_with_request": "受容＋要望", "conditional_accept": "条件付き受容", "hold": "保留", "revise": "修正要求", "request": "要望・依頼", "no_response": "無回答",
             "technical_failure": "技術失敗", "interpretation_unresolved": "受容（解釈に保留）", "none": "反応なし", "accept_other_proposal": "別の案の受容", "reaction_target_unresolved": "対象不明",
             "accept_target_unresolved": "受容（対象不明）", "reaction_to_other_proposal_only": "旧案への反応だけ", None: "—"}
REASON_JA = {"all_explicit_accept": "全員の明示受容で終了", "max_proposals": "上限（10 案）で終了（システムの合意終了は不成立）", "no_valid_proposal": "有効な次案なし", None: "未完了"}
COLL_JA = {"accept_unconditional": "受容", "accept_with_restatement_only": "受容（既出の希望に触れる）", "accept_with_new_request": "受容＋新しい要望", "conditional_accept": "条件付き受容", "hold": "保留",
           "change_request": "変更要求", "no_reaction": "反応なし", "undeterminable": "判定不能"}
ITEM_JA = {"lawn_area": "芝生", "event_area": "イベント", "seats": "座席", "rest_seats": "木の近くの席"}


def _draw(ax, scene, state_json, title):
    scene_ns = EnvScene(dict(json.loads(json.dumps(scene.spec)), slots=[]))
    st = SW.State.from_json(state_json)
    state_ns = SW.State(list(st.objects.values()), [{k: v for k, v in r.items() if k != "variants"} for r in st.regions.values()])
    V3R.draw_env(ax, scene_ns, state_ns, title, slots=None)


def fig_supp_plans(plt):
    import spatial_step2_pw_v5 as V5
    import spatial_step2_pw_v6_supp as SP
    ctx = V5.contexts()["LS1"]
    scene = ctx["cx"]["scene"]
    cands = next(v[0] for v in V5.CAND_CACHE.values() if v[0] and len(v[0]) == 340)
    by = {c["cand_id"]: c for c in cands}
    base = next(c for c in cands if c["n_edits"] == 0)
    fig, axs = plt.subplots(1, 4, figsize=(19, 5.6))
    f = lambda c: f"芝生 {c['features']['lawn_area']:.2f} m²・イベント {c['features']['event_area']:.2f} m²・座席 {c['features']['seats']}・木の近くの席 {c['features']['rest_seats']}"  # noqa: E731
    panels = [(base, "基準案 P001（提示済みの案）"), (by[SP.PLANS3["y"]], "y（P002_00128）: A の案。優先の証拠がない時は B・E も y"),
              (by[SP.PLANS3["x"]], "x（P002_00108）: 座席・木陰の席を優先した発話での B・E の案"), (by[SP.PLANS3["z"]], "z（P002_00131）: 芝生を保つ操作目標の時の案（v5 §3 の別の確認）")]
    for ax, (c, t) in zip(axs, panels):
        _draw(ax, scene, c["state"], f"{t}\n{f(c)}")
    fig.suptitle("v5 の補足分析（事後）: L字型・通常形の 340 候補のうち、指定 36 発話で選ばれた 2 案（y・x）と、別の機構確認で選ばれた z。同じ視点・縮尺。A と B の差 8/36 は全て y→x の切替", fontsize=10, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / "v6_1_supp_plans.png", dpi=130)
    plt.close(fig)


def fig_dialogue(plt, base, d, e):
    did = d["dialogue"]
    st = R.load(base / "dialogues" / did / "state.json")
    props = {p["proposal_id"]: p for p in st["proposals"]}
    panels = []
    for p in R.PERSONS:
        real = SKP.realization(e["scene_base"], R.PERSONA_SPEC[p]["group"])
        panels.append((e["scene_base"], real["state"], f"{p} だけに見える模式図（研究用の配置例。原図ではない）\n参考にした班の題: {R.PERSONA_SPEC[p]['concept_source'][:22]}…"))
    panels.append((e["scene"], e["scene"].initial_state().to_json(), "公開の初期配置 P000（ベンチ 0 台・芝生なし）"))
    for pr in d["proposals"]:
        per = pr["per_person"]
        rx = "、".join(f"{p}={STATUS_JA.get(per[p]['system_status'], per[p]['system_status'])}" for p in R.PERSONS)
        pm = "、".join(f"{p} {pr['private_n_met'][p]}" for p in R.PERSONS)
        last = pr is d["proposals"][-1]
        cl = "、".join(f"{p}={COLL_JA.get((per[p]['collation'] or {}).get('reaction'), '未照合')}" for p in R.PERSONS)
        t = f"{pr['proposal_id']}（{pr['k']} 案目{'・最後の案' if last else ''}）: {pr['ops_text']}\n原発話の照合: {cl}\nシステムの判定: {rx}\n私的条件の充足（評価側）: {pm}"
        panels.append((e["scene"], props[pr["proposal_id"]]["state"], t))
    n = len(panels)
    cols = 4
    rows = -(-n // cols)
    fig, axs = plt.subplots(rows, cols, figsize=(4.9 * cols, 5.5 * rows))
    axs = axs.reshape(rows, cols) if rows > 1 else [axs]
    flat = [a for r_ in axs for a in r_]
    for ax, (sc, sj, t) in zip(flat, panels):
        _draw(ax, sc, sj, t)
        ax.title.set_fontsize(7.2)
    for ax in flat[n:]:
        ax.axis("off")
    term = d.get("terminated") or {}
    fig.suptitle(f"R2 対話 {did}（反復 {d['rep']}・方式 {d['method']}＝{'等重み' if d['method'] == 'A' else 'ベイズ更新'}・発話の順 {'→'.join(d['order'])}）　{REASON_JA.get(term.get('reason'))}・提示 {d['n_presented']} 案。"
                 "同じ視点・縮尺。本人役は LLM（人ではない）", fontsize=10.5, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 1 - 0.035 * 3 / rows))
    fig.savefig(FIG / f"r2_{did}.png", dpi=110)
    plt.close(fig)


def fig_overview(plt, ds, summary):
    rows = []
    for d in ds:
        if d["status"] == "not_run":
            rows.append([d["dialogue"], str(d["rep"]), d["method"], "—", "未実行", "—", "—", "—", "—", "—"])
            continue
        o, t = d["outcome"], d.get("terminated") or {}
        ca = o["collation_all_accept_of_final"]
        rows.append([d["dialogue"], str(d["rep"]), d["method"], "→".join(d["order"]), str(d["n_presented"]), {"max_proposals": "上限（10 案）で終了"}.get(t.get("reason"), REASON_JA.get(t.get("reason"))), "○" if o["system_consensus_termination"] else "×",
                     "未照合" if ca is None else ("○" if ca else "×"), "・".join(f"{p}{'○' if (o['private_met_final'] or {}).get(p) else '×'}" for p in R.PERSONS),
                     "未到達" if not d["fourth_proposal"]["presented"] else "提示済み"])
    cols = ["対話", "反復", "方式", "発話の順", "提示した案", "終了", "システムの\n合意終了", "原発話の照合:\n最終案への全員受容", "私的条件\n（最終案）", "第4案"]
    fig, ax = plt.subplots(figsize=(15.5, 0.62 * (len(rows) + 2) + 0.8))
    ax.axis("off")
    tb = ax.table(cellText=rows, colLabels=cols, loc="center", cellLoc="center", colWidths=[0.06, 0.05, 0.05, 0.09, 0.08, 0.2, 0.1, 0.15, 0.12, 0.08])
    tb.auto_set_font_size(False)
    tb.set_fontsize(9)
    tb.scale(1, 2.0)
    for (r_, c_), cell in tb.get_celld().items():
        cell.set_edgecolor("#cccccc")
        if r_ == 0:
            cell.set_facecolor("#eef2f7")
            cell.set_height(cell.get_height() * 1.25)
    ax.set_title("R2 の全予定対話（6 対話）の条件と結果。本人役は LLM。方式 A＝等重み、B＝ベイズ更新。○×は記録上の判定で、人の受容・満足ではない", fontsize=10, loc="left")
    fig.tight_layout()
    fig.savefig(FIG / "r2_overview.png", dpi=140)
    plt.close(fig)


def fig_weights(plt, ds):
    done = [d for d in ds if d["status"] != "not_run" and d["abe_by_round"]]
    if not done:
        return
    fig, axs = plt.subplots(len(done), 2, figsize=(11.5, 2.3 * len(done)), squeeze=False)
    col = {"lawn_area": C["green"], "seats": C["blue"], "event_area": C["orange"], "rest_seats": C.get("purple", "#7b5ea7")}
    for i, d in enumerate(done):
        for j, p in enumerate(R.PERSONS):
            ax = axs[i][j]
            xs = list(range(1, len(d["abe_by_round"]) + 1))
            items = sorted({k for x in d["abe_by_round"] for k in (x["weights"]["B"].get(p) or {})})
            for it in items:
                ax.plot(xs, [(x["weights"]["B"].get(p) or {}).get(it) for x in d["abe_by_round"]], marker="o", ms=4, lw=1.4, color=col.get(it, "#555555"), label=ITEM_JA.get(it, it))
                ax.plot(xs, [(x["weights"]["A"].get(p) or {}).get(it) for x in d["abe_by_round"]], lw=0.8, ls=":", color=col.get(it, "#555555"))
            for x_, r_ in zip(xs, d["abe_by_round"]):
                if r_["A_vs_B_layout_differs"]:
                    ax.axvline(x_, color=C["orange"], lw=6, alpha=0.18)
            ax.set_ylim(0, 1.02)
            ax.set_xticks(xs)
            ax.set_title(f"{d['dialogue']}（方式 {d['method']}）・{p} の重み。実線＝B（ベイズ更新）、点線＝A（等重み）", fontsize=8, loc="left")
            if i == len(done) - 1:
                ax.set_xlabel("次に提示する案の番号（その案を選ぶ時点）", fontsize=8)
            if items:
                ax.legend(fontsize=7, ncol=4, loc="lower left", frameon=False)
    n_r = sum(len(d["abe_by_round"]) for d in done)
    n_w = sum(1 for d in done for x in d["abe_by_round"] if any(x["weights_B_differ_from_A"].values()))
    n_l = sum(1 for d in done for x in d["abe_by_round"] if x["A_vs_B_layout_differs"])
    fig.suptitle(f"R2: 各時点の重み（同じ公開履歴・記録から計算）。橙の帯＝同じ時点で A と B の案（配置）が違った巡。{n_r} 巡のうち、B の重みが A と違う巡 {n_w}、A と B の配置が違う巡 {n_l}"
                 "（実線と点線が重なっている）", fontsize=9.5, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(FIG / "r2_weights.png", dpi=130)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["supp", "r2", "all"])
    ap.add_argument("--run-id", default="pw-r2-20261215b")
    ap.add_argument("--base", default=None, help="無料確認の保存先で試す時だけ")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    global FIG
    if a.out:
        FIG = Path(a.out)
    plt = RP._plt()
    FIG.mkdir(parents=True, exist_ok=True)
    if a.what in ("supp", "all"):
        fig_supp_plans(plt)
    if a.what in ("r2", "all"):
        base = Path(a.base) if a.base else R.RUNS / a.run_id
        ds = R.load(base / "evaluator_only" / "score_by_dialogue.json")
        summary = R.load(base / "evaluator_only" / "score_summary.json")
        e = R.env()
        fig_overview(plt, ds, summary)
        fig_weights(plt, ds)
        for d in ds:
            if d["status"] != "not_run" and d["proposals"]:
                fig_dialogue(plt, base, d, e)
    print(sorted(p.name for p in FIG.glob("*.png")))


if __name__ == "__main__":
    main()
