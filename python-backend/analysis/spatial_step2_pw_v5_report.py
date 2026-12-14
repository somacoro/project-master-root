"""pw-dev-v5（2026-12-15）の図。保存結果（v5/runs/pw-v5-20261215a と v5/iprime3/runs/<run_id>/evaluator_only）から作る。API は使わない。

  python analysis/spatial_step2_pw_v5_report.py [--run-id pw-i3-20261215a]
出力: pref_weights/v5/report/figures/（すべて研究者用。評価側の値を含む。本人役・支援側の入力に使わない）
  v5_1_pipeline.png           … 公開発話から人物別記録・重み・共有配置・終了判定までの処理と、誤りを数える段
  v5_2_mechanism_six.png      … 重要度・十分性・許容条件の6種の発話が、記録と配置選択へどう伝わるか（L字型・通常形の既存 340 候補。モックの出力）
  v5_3_diag_by_type.png       … I′ 診断: 発話の種別ごとの、証拠の一致と適用後の状態の一致
  v5_4_comparison_forms.png   … 明示の比較・間接的な比較・比較根拠不足と、優先の向き・持続性の識別
  v5_5_downstream.png         … 正解の経路と実抽出の経路の下流比較（記録・重み・操作目標・選択・終了判定）
  v5_6_traces.png             … 抽出の誤りが下流へ伝わった例・伝わらなかった例の追跡
"""
import argparse
import json
import os
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ.setdefault("PLAZA_API_DISABLED", "1")

import spatial_step2_pw_report as RP  # noqa: E402
import spatial_step2_pw_v5 as V5  # noqa: E402
import spatial_step2_pw_v5_cases as CS  # noqa: E402

C = RP.C
FIG = V5.OUT / "report" / "figures"
JA = {"lawn_area": "芝生", "event_area": "イベント", "seats": "座席", "rest_seats": "木陰の席", "bench_count": "ベンチ台数"}
GROUP_JA = {"1": "群1 優先の向き・\n有無・比較の形", "2": "群2 持続性・十分性・\n許容・譲歩", "3": "群3 増減・範囲・\n数量・対象", "4": "群4 追加・反復・撤回・\n復元・参照案", "5": "群5 反応と\n終了判定"}
STAGE_JA = {"none": "一致", "extraction_differs_but_state_equivalent": "証拠は違うが状態は同じ", "llm_extraction": "LLM の抽出", "llm_extraction+validation_rejection": "LLM の抽出（検証で停止）",
            "validation_rejection": "検証で停止", "conversion_or_application": "変換・適用", "technical_failure": "技術失敗", "not_run": "未実行"}


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def wrap(s, n):
    return "\n".join(textwrap.wrap(str(s), n)) if s else "—"


def table(plt, cols, widths, rows, title, path, fs=7.6, row_h=0.62, head_h=0.55, figw=18.0, shade=None):
    from matplotlib.patches import Rectangle
    nlines = [max(str(v).count("\n") + 1 for v in r) for r in rows]
    heights = [max(1, n) * 0.2 * row_h / 0.62 + 0.18 for n in nlines]
    total = sum(heights) + head_h
    fig = plt.figure(figsize=(figw, total + 0.9))
    ax = fig.add_axes([0.01, 0.01, 0.98, total / (total + 0.9)])
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, total)
    xs = [sum(widths[:i]) for i in range(len(widths))]
    y = total - head_h / 2
    for x, cn in zip(xs, cols):
        ax.text(x + 0.004, y, cn, fontsize=fs + 0.6, weight="bold", va="center", color=C["text"], linespacing=1.3)
    y = total - head_h
    for i, (r, h) in enumerate(zip(rows, heights)):
        col = (shade[i] if shade else None) or ("#f5f5f5" if i % 2 == 0 else None)
        if col:
            ax.add_patch(Rectangle((0, y - h), 1, h, facecolor=col, edgecolor="none"))
        for x, v in zip(xs, r):
            ax.text(x + 0.004, y - h / 2, v, fontsize=fs, va="center", color=C["text"], linespacing=1.32)
        y -= h
    fig.suptitle(title, fontsize=9.4, x=0.012, ha="left", y=0.995, color=C["text"], linespacing=1.4)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 図1 処理の流れ
def fig_pipeline(plt):
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
    fig, ax = plt.subplots(figsize=(16.5, 7.4))
    ax.set_xlim(0, 16.5)
    ax.set_ylim(0, 7.4)
    ax.axis("off")
    boxes = [
        (0.2, 4.6, 2.2, 1.7, "公開発話\n＋公開の文脈", "話者・最新の案・提示済みの案・\n場所の語彙・これまでの公開発話", "#eef4fd"),
        (2.9, 4.6, 2.2, 1.7, "① 証拠の抽出 I′", "実LLM（gpt-6.2-sol）\n種類・項目・範囲・向き・数量・\n持続性・比較・対象の案", "#fde9df"),
        (5.6, 4.6, 2.2, 1.7, "② 検証", "span・列挙値・必須欄・\n数量の根拠・持続性の整合\n（違反は適用しない）", "#eef4fd"),
        (8.3, 4.6, 2.2, 1.7, "③ イベントへ変換・確定", "範囲・基準量・基準の案を\n公開の場面から解決。\n発話ごとに一度だけ確定", "#eef4fd"),
        (11.0, 4.6, 2.4, 1.7, "④ 人物別記録", "希望／継続的な比較／\n今回限りの優先／十分性／許容／\n譲歩／操作目標／反応\n（種類ごとに別に保持）", "#e3f6f0"),
        (11.0, 1.9, 2.4, 1.7, "人物モデル", "重み A・B・E、十分水準、\nその巡の操作目標\n（保存だけの情報と分ける）", "#e3f6f0"),
        (8.3, 1.9, 2.2, 1.7, "⑤ 候補の採点・集約", "同じ候補集合。\nU＝Σ w·s、F＝平均＋最大、\n操作目標の未達数", "#eef4fd"),
        (5.6, 1.9, 2.2, 1.7, "⑥ 共有配置", "A・B・E の選択。\n公開希望の物理量の変化", "#fdf3d6"),
        (14.0, 4.6, 2.3, 1.7, "⑦ 反応と終了判定", "最新の同じ案への、全員の\n無条件の明示受容だけで終了", "#fdf3d6"),
    ]
    for x, y, w, h, t, d, col in boxes:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.03,rounding_size=0.08", facecolor=col, edgecolor="#bbbbbb", linewidth=0.8))
        ax.text(x + w / 2, y + h - 0.3, t, ha="center", va="center", fontsize=10.2, weight="bold", color=C["text"])
        ax.text(x + w / 2, y + h / 2 - 0.25, d, ha="center", va="center", fontsize=7.8, color=C["text2"], linespacing=1.4)

    def arrow(p, q):
        ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=12, color="#888888", linewidth=1.1))
    for a, b in (((2.4, 5.45), (2.9, 5.45)), ((5.1, 5.45), (5.6, 5.45)), ((7.8, 5.45), (8.3, 5.45)), ((10.5, 5.45), (11.0, 5.45)), ((13.4, 5.45), (14.0, 5.45)),
                 ((12.2, 4.6), (12.2, 3.6)), ((11.0, 2.75), (10.5, 2.75)), ((8.3, 2.75), (7.8, 2.75))):
        arrow(a, b)
    ax.text(0.2, 6.95, "公開発話から人物別記録・重み・共有配置・終了判定までの処理（pw-dev-v5）。LLM は ① だけ。② 以降は数理処理", fontsize=11, weight="bold", color=C["text"])
    ax.text(0.2, 0.95, "診断で分ける誤りの段:  ① LLM の抽出誤り（欠落・余計な抽出・種類・欄・逆向き）／② 検証による停止／③ イベント変換の誤り／④ 記録への適用の誤り／"
                       "⑤ 候補・選択の限界／⑦ 終了判定の違い", fontsize=8.6, color=C["text"])
    ax.text(0.2, 0.5, "評価: 同じ更新前状態の複製に、正解の証拠（人手）と実際の抽出を別々に ②〜⑦ へ通して比べる。期待状態は人手で書いた値と照合する。"
                      "評価側の正解・期待状態・模擬効用は ①〜⑦ へ戻さない", fontsize=8.6, color=C["text2"])
    fig.savefig(FIG / "v5_1_pipeline.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 図2 機構確認
def fig_mech(plt):
    m = load(V5.SUP / "mech" / "mechanism_six_utterances.json")
    rows, shade = [], []
    wtxt = lambda w: "・".join(f"{JA[k]} {v:.3f}" for k, v in sorted(w.items()))  # noqa: E731
    for key, c in m["cases"].items():
        en, ex = c["effective_this_turn"], c["effective_next_turn_without_new_evidence"]
        u = en["used_in_selection"]
        used = [f"重み B: {wtxt(u['weights']['B'])}"]
        if u["sufficiency"]:
            used.append("十分水準: " + "・".join(f"{JA[k.split('|')[0]]}={v:g}" for k, v in u["sufficiency"].items()))
        if u["op_goals_usable"]:
            used.append("操作目標: " + "・".join(g.replace("lawn_area", "芝生").replace(":direction:maintain", " を保つ") for g in u["op_goals_usable"]))
        st = en["stored_not_used"]
        stored = [f"{n}: {'・'.join(JA.get(x.split(':')[0], x) for x in st[k])}" for k, n in (("emphasis", "重視（相手なし）"), ("floor", "下限の表明"), ("tolerance", "許容"), ("reactions", "反応")) if st.get(k)]
        if st.get("concessions"):
            stored.append("条件付き譲歩: 芝生＞座席（今回）")
        nxt = [f"重み B: {wtxt(ex['used_in_selection']['weights']['B'])}"]
        if ex["used_in_selection"]["sufficiency"]:
            nxt.append("十分水準は有効のまま")
        if u["op_goals_usable"] and not ex["used_in_selection"]["op_goals_usable"]:
            nxt.append("操作目標は失効")
        ch = c["selection"]["chosen"]
        names = {v: k for k, v in V5.PLANS3.items()}
        sel = "・".join(f"{md}={names.get(ch[md], ch[md][-5:])}" for md in V5.MODES)
        f = c["selection"]["chosen_features"]["B"]
        rk = "・".join(f"{n} {c['three_plans'][n]['by_mode']['B']['rank']}位" for n in ("y", "x", "z"))
        rows.append([wrap(c["utterance"] or "（PA の発話なし。対照）", 15), wrap(c["meaning"], 14), "\n".join(c["record_classes"]) or "—", "\n".join(used), "\n".join(stored) or "—", "\n".join(nxt),
                     f"{sel}\n座席 {f['seats']}・芝生 {f['lawn_area']:g}", rk, wrap(c.get("ask_the_person") or "—", 17)])
        shade.append("#fdf3d6" if ch != m["cases"]["M0_none"]["selection"]["chosen"] else None)
    table(plt, ["PA の発話", "意味", "記録への適用", "その巡の選択に使う情報", "保存されるだけの情報", "次の巡（新しい証拠なし）", "共有案（A・B・E）\nB の案の量", "3案の順位（B）", "本人に確認が要ること"],
          [0.11, 0.1, 0.09, 0.14, 0.105, 0.125, 0.105, 0.085, 0.14], rows,
          "重要度・十分性・許容条件の違いが、記録と配置選択へどう伝わるか（L字型・通常形、基準 P001、v3・v4 と同じ 340 候補。PB は台本の発話のまま。I′ の出力はモック）。\n"
          "3案: y＝P002_00128（座席 9・芝生 294.5）、x＝P002_00108（座席 12・芝生 294.5）、z＝P002_00131（座席 9・芝生 295.25）。黄色＝共有案が対照と違った行。探索的な機構分析で、有効性の証拠ではない",
          FIG / "v5_2_mechanism_six.png", fs=7.4, figw=19.5, shade=shade)


# ------------------------------------------------------------------ 図3 種別ごとの結果
def fig_by_type(plt, S):
    import numpy as np
    groups = [("既存30発話\n（開発例・各1回）", S["existing30"])] + [(GROUP_JA[g] + "\n（新規・1回目）", S["new50_first_by_group"][g]) for g in sorted(S["new50_first_by_group"])] + \
             [("新規50発話\n1回目 計", S["new50_first"]), ("新規50発話\n2回目 計", S["new50_second"])]
    fig, ax = plt.subplots(figsize=(15.5, 5.6))
    x = np.arange(len(groups))
    w = 0.26
    series = [("証拠が正解と一致（primary）", "exact_primary", C["blue"]), ("証拠が正解か事前の別解と一致", "acceptable", C["aqua"]), ("適用後の状態が期待どおり", "state_ok", C["orange"])]
    for i, (lab, key, col) in enumerate(series):
        vals = [g[1][key] / g[1]["n"] for g in groups]
        bars = ax.bar(x + (i - 1) * w, vals, w - 0.03, color=col, label=lab)
        for b, g in zip(bars, groups):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.012, f"{g[1][key]}/{g[1]['n']}", ha="center", va="bottom", fontsize=7.6, color=C["text"])
    ax.set_xticks(x)
    ax.set_xticklabels([g[0] for g in groups], fontsize=8)
    ax.set_ylim(0, 1.13)
    ax.set_ylabel("割合（棒の上は 件数/分母）")
    ax.axvline(0.5, color="#bbbbbb", linewidth=0.8)
    ax.axvline(5.5, color="#bbbbbb", linewidth=0.8)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3, fontsize=8.8, frameon=False)
    ax.set_title("I′ 新版（pw-iprime-v3、gpt-6.2-sol・low）の抽出診断: 発話の種別ごとの、証拠の一致と適用後の状態の一致。\n"
                 "既存30発話は開発例、新規50発話は実装と指示文を固定した後に書いた対照例（開発担当の作成。実利用者の発話ではない）。2回目は一貫性の確認用で、独立した発話として数えない",
                 fontsize=9.4, loc="left", color=C["text"])
    fig.savefig(FIG / "v5_3_diag_by_type.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 図4 比較の形と持続性
def fig_forms(plt, forms):
    rows = []
    PJA = {"persistent": "継続", "this_turn": "今回限り", "unknown": "未確定", None: "—"}
    for f, name in (("explicit", "明示の比較"), ("indirect", "間接的な比較"), ("insufficient", "比較根拠不足")):
        for x in sorted(forms.get(f, {}).get("cases", []), key=lambda z: z["case"]):
            c = next(k for k in CS.all_cases() if k["key"] == x["case"])
            if f == "insufficient":
                rows.append([x["case"], name, wrap(c["text"], 34), "比較にしない", "—", "抽出された（誤り）" if x["comparison_extracted"] else "抽出なし（正しい）", "—", "—",
                             "継続的な重みの証拠を作った" if x["persistent_weight_evidence_created"] else "作っていない"])
            else:
                rows.append([x["case"], name, wrap(c["text"], 34), "比較", PJA[x["gold_persistence"]],
                             ("向きも一致" if x["direction_ok"] else "逆向き") if x["comparison_extracted"] else ("譲歩として抽出" if x["read_as_concession_instead"] else "抽出なし"),
                             PJA.get(x["pred_persistence"], "—"), {"explicit": "明示", "indirect": "間接", None: "—"}.get(x["pred_form"], "—"),
                             "一致" if x["persistence_ok"] else ("継続的な更新に使う（正解は使わない）" if x["usable_for_persistent_update_pred"] and not x["usable_for_persistent_update_gold"] else
                                                               "継続的な更新に使わない（正解は使う）" if x["usable_for_persistent_update_gold"] and not x["usable_for_persistent_update_pred"] else "不一致")])
    shade = [None if (r[5] in ("向きも一致", "抽出なし（正しい）") and r[8] in ("一致", "作っていない")) else "#fde3d5" for r in rows]
    table(plt, ["ID", "比較の形（正解）", "発話（新規・1回目）", "正解", "正解の持続性", "比較の抽出", "出力の持続性", "出力の形", "継続的な重み更新への使用"],
          [0.04, 0.085, 0.3, 0.07, 0.075, 0.115, 0.075, 0.06, 0.18], rows,
          "明示の比較・間接的な比較・比較根拠不足の発話ごとの、比較の抽出・向き・持続性（新規発話の1回目）。比較の表現形式と、継続的な重み更新に使えるかは別々に判定する。\n"
          "薄い赤＝正解と違う行。別解（譲歩・許容として読む）で証拠が一致と数えた場合も、ここでは比較として抽出されたかを数える",
          FIG / "v5_4_comparison_forms.png", fs=7.6, figw=18.0, shade=shade)


# ------------------------------------------------------------------ 図5 下流比較
def fig_downstream(plt, S):
    import numpy as np
    sets = [("既存30発話", S["existing30"]), ("新規50発話・1回目", S["new50_first"]), ("新規50発話・2回目", S["new50_second"])]
    keys = [("証拠が正解・別解と不一致", lambda a: a["status"]["ok"] - a["acceptable"]), ("検証で止まった証拠あり", lambda a: a["validation_rejected_cases"]), ("技術失敗", lambda a: a["status"]["technical_failure"]),
            ("記録が正解の経路と違う", lambda a: a["records_differ_from_gold_path"]), ("重みが違う（その巡）", lambda a: a["weights_now_differ"]), ("重みが違う（次の巡だけ）", lambda a: a["weights_next_only_differ"]),
            ("操作目標・復元が違う", lambda a: a["goals_differ_from_gold_path"]), ("反応の状態が違う", lambda a: a["reaction_differ_from_gold_path"]), ("期待状態と不一致", lambda a: a["n"] - a["state_ok"])]
    fig, axes = plt.subplots(1, 2, figsize=(18.0, 5.8), gridspec_kw={"width_ratios": [2.0, 1], "wspace": 0.62})
    ax = axes[0]
    y = np.arange(len(keys))
    h = 0.26
    for i, ((name, a), col) in enumerate(zip(sets, (C["blue"], C["orange"], C["yellow"]))):
        vals = [f(a) for _, f in keys]
        bars = ax.barh(y + (i - 1) * h, vals, h - 0.03, color=col, label=f"{name}（n={a['n']}）")
        for b, v in zip(bars, vals):
            ax.text(b.get_width() + 0.15, b.get_y() + b.get_height() / 2, str(v), va="center", fontsize=7.8, color=C["text"])
    ax.set_yticks(y)
    ax.set_yticklabels([k for k, _ in keys], fontsize=8.6)
    ax.invert_yaxis()
    ax.set_xlabel("発話の件数")
    mx = max(f(a) for _, a in sets for _, f in keys)
    ax.set_xlim(0, mx + 1.6)
    ax.set_xticks(range(0, mx + 2))
    ax.legend(fontsize=8.4, loc="lower right", frameon=True)
    ax.set_title("正解の証拠の経路と、実際の抽出の経路の違い（同じ更新前状態の複製に別々に適用）", fontsize=9.6, loc="left", color=C["text"])
    ax2 = axes[1]
    sel, term = S["selection"], S["termination"]
    items = [("選択: 指定 36 発話のうち\nA・B・E のどれかが違う", sel["n_changed_any_mode"], sel["evaluated"]), ("選択: 記録・重み・目標は違うが\n共有案は同じ", len(sel["records_or_weights_differ_but_same_selection"]), sel["evaluated"]),
             ("終了: 誤った合意終了", len(term["false_consensus"]), term["evaluated"]), ("終了: 合意の見逃し", len(term["missed_consensus"]), term["evaluated"]),
             ("対照組: 不合格（事前の規則）", S["pairs"]["n"] - S["pairs"]["n_pass"], S["pairs"]["n"]), ("対照組: 不合格（全ての鍵）", S["pairs"]["n"] - S["pairs"]["n_pass_strict"], S["pairs"]["n"])]
    yy = np.arange(len(items))
    bars = ax2.barh(yy, [v for _, v, _ in items], 0.55, color=C["aqua"])
    for b, (_, v, n) in zip(bars, items):
        ax2.text(b.get_width() + 0.1, b.get_y() + b.get_height() / 2, f"{v}/{n}", va="center", fontsize=8.2, color=C["text"])
    ax2.set_yticks(yy)
    ax2.set_yticklabels([k for k, _, _ in items], fontsize=8.2)
    ax2.invert_yaxis()
    ax2.set_xlim(0, max(3, max(v for _, v, _ in items) + 2))
    ax2.set_xlabel("件数（新規発話の1回目。終了は既存の3発話を含む）")
    ax2.set_title("配置の選択・終了判定・対照組", fontsize=9.6, loc="left", color=C["text"])
    fig.savefig(FIG / "v5_5_downstream.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 図6 追跡
def _ev_txt(evs):
    out = []
    for e in evs or []:
        if not isinstance(e, dict):
            continue
        c, q, pr = e.get("comparison") or {}, e.get("quantity") or {}, e.get("proposal_ref") or {}
        bits = [e.get("type")]
        if e.get("item"):
            bits.append(JA.get(e["item"], e["item"]))
        if c:
            bits.append(f"{JA.get(c.get('preferred'), c.get('preferred'))}＞{JA.get(c.get('over'), c.get('over'))}")
        if e.get("direction"):
            bits.append(f"向き {e['direction']}")
        if q:
            bits.append(f"{q.get('value')}{q.get('unit')}・{q.get('mode')}")
        sc = e.get("scope") or {}
        if sc.get("type") not in (None, "none"):
            bits.append(f"範囲 {sc.get('type')}:{'/'.join(sc.get('labels') or []) or sc.get('text') or ''}")
        if e.get("persistence"):
            bits.append(e["persistence"])
        if pr:
            bits.append(f"対象 {pr.get('reference')}{(':' + pr['label']) if pr.get('label') else ''}")
        if e.get("object_id_text"):
            bits.append(f"物体 {e['object_id_text']}")
        out.append("・".join(str(b) for b in bits))
    return "\n".join(out) or "（証拠なし）"


def fig_traces(plt, by, S):
    cases = {c["key"]: c for c in CS.all_cases()}
    picks = []
    for k in sorted(S["selection"]["changed_cases"]):
        picks.append((k + "#1", "配置の選択が変わった"))
    for k in S["termination"]["false_consensus"]:
        picks.append((k + "#1", "誤った合意終了"))
    for k in S["termination"]["missed_consensus"]:
        picks.append((k + "#1", "合意の見逃し"))
    for ck, r in sorted(by.items()):       # 期待状態と一致しなかった呼び出し（既存30・新規の1回目と2回目）
        if r["status"] == "ok" and not r["state_ok"]:
            picks.append((ck, "期待状態と不一致" + ("（2回目だけ）" if ck.endswith("#2") else "")))
    for ck, r in sorted(by.items()):
        if r["status"] == "ok" and r["state_ok"] and r["error_stage"] == "extraction_differs_but_state_equivalent":
            picks.append((ck, "証拠は違うが、状態は同じ" + ("（2回目）" if ck.endswith("#2") else "")))
    for k in S["selection"]["records_or_weights_differ_but_same_selection"][:3]:
        picks.append((k + "#1", "任意の証拠で記録は違うが、重み・共有案は同じ"))
    for ck, r in sorted(by.items()):
        if r["status"] == "ok" and r["state_ok"] not in (None, "primary") and len(picks) < 10:
            picks.append((ck, "事前の別解と一致"))
    seen, uniq = set(), []
    for k, why in picks:
        if k not in seen:
            seen.add(k)
            uniq.append((k, why))
    rows, shade = [], []
    gold_evs = lambda c: _ev_txt(V5.gold_output(c, c["gold"])["evidence"])  # noqa: E731
    for k, why in uniq[:10]:
        c, r = cases[k[:-2]], by[k]
        o = r["outcome"]
        d = r["differs"]
        dif = "・".join(n for n, key in (("記録", "records"), ("重み", "weights"), ("操作目標", "goals"), ("次の巡", "next_turn"), ("反応", "reaction"), ("終了", "terminate")) if d[key]) or "なし"
        sel = "—"
        if r.get("selection"):
            s = r["selection"]
            sel = "正解: " + "・".join(f"{m}={s['gold_path'][m][-5:]}" for m in V5.MODES) + "\n抽出: " + "・".join(f"{m}={s['llm_path'][m][-5:]}" for m in V5.MODES)
            if s["modes_differ"]:
                m0 = s["modes_differ"][0]
                fg, fl = s["features_gold"][m0], s["features_llm"][m0]
                sel += f"\n{m0}: 座席 {fg['seats']}→{fl['seats']}・芝生 {fg['lawn_area']:g}→{fl['lawn_area']:g}・イベント {fg['event_area']:g}→{fl['event_area']:g}"
        if r.get("termination"):
            t = r["termination"]
            sel = f"終了 正解: {'する' if t['gold_path'] else 'しない'}\n終了 抽出: {'する' if t['llm_path'] else 'しない'}（状態 {t['llm_reaction']}）"
        wn = "・".join(f"{JA.get(a, a)} {b:.2f}" for a, b in (o.get("wB_now") or {}).items())
        wx = "・".join(f"{JA.get(a, a)} {b:.2f}" for a, b in (o.get("wB_next") or {}).items())
        rows.append([f"{k}\n{wrap(why, 11)}", wrap(c["text"], 22), gold_evs(c), _ev_txt(r.get("evidence")) if r["status"] == "ok" else f"（{r['status']}）", STAGE_JA.get(r["error_stage"], r["error_stage"]),
                     dif, f"今: {wn}\n次: {wx}", sel])
        shade.append("#fde3d5" if ("変わった" in why or "合意" in why) else "#fdf3d6" if "不一致" in why else None)
    if not rows:
        rows = [["該当なし", "抽出の誤りが記録・重み・選択・終了判定を変えた例は、この診断では観測されなかった", "—", "—", "—", "—", "—", "—"]]
        shade = [None]
    table(plt, ["ID・分類", "発話", "正解の証拠（人手）", "実際の抽出", "誤りの段", "正解の経路との違い", "抽出の経路の重み B\n（その巡／次の巡）", "共有案・終了判定"],
          [0.085, 0.14, 0.19, 0.2, 0.075, 0.09, 0.105, 0.115], rows,
          "抽出の違いが下流へ伝わった例と、伝わらなかった例の追跡（ID の #1・#2 は1回目・2回目。発話ID・イベント・候補・原ログは iprime3/runs/<run>/evaluator_only/score_by_call.json から引ける）。\n"
          f"配置の選択が変わった例 {S['selection']['n_changed_any_mode']} 件、誤った合意終了 {len(S['termination']['false_consensus'])} 件、合意の見逃し {len(S['termination']['missed_consensus'])} 件（新規の1回目）。"
          "黄色＝期待状態と一致しなかった呼び出し。案IDは P002_ の下5桁。人が実際に受容した・満足したという意味ではない",
          FIG / "v5_6_traces.png", fs=7.2, figw=19.5, shade=shade)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="pw-i3-20261215a")
    a = ap.parse_args()
    FIG.mkdir(parents=True, exist_ok=True)
    plt = RP._plt()
    plt.rcParams["axes.grid"] = False
    fig_pipeline(plt)
    fig_mech(plt)
    ev = V5.D_RUNS / a.run_id / "evaluator_only"
    if (ev / "score_summary.json").exists():
        S = load(ev / "score_summary.json")
        plt.rcParams["axes.grid"] = True
        fig_by_type(plt, S)
        fig_downstream(plt, S)
        plt.rcParams["axes.grid"] = False
        fig_forms(plt, load(ev / "score_comparison_forms.json"))
        fig_traces(plt, load(ev / "score_by_call.json"), S)
    print("figures →", FIG, sorted(p.name for p in FIG.glob("*.png")))


if __name__ == "__main__":
    main()
