"""12/8 報告・助教相談の図表（保存済みの結果だけを読む。LLM・研究 API は使わない。新しい結果を作らない）。

実行（matplotlib が入った環境。リポジトリの根から）:
  /opt/miniconda3/envs/master-moc/bin/python doc/presentations/2026-12-08_copy_ready/figures/make_figures.py
出力: figures/figNN_*.svg（編集用、文字は text のまま）・.png（閲覧用 200dpi）・data/figNN_*.json（図の値と原出典）
共通の約束:
- F／R／C の色・模様・記号は全図で共通（F 青・模様なし・丸、R 橙・斜線・三角、C 緑・点・四角）。色だけに依存しない（文字ラベルを付ける）。
- 適合の縦軸は 0〜100%。全棒に分子／分母を付ける。短系列と長系列は別のパネル。
- 実測（実 API の使用量）とモデル試算は別のパネル・別の軸にし、文字ラベルで区別する。
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402
from matplotlib import font_manager                   # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
DATA = OUT / "data"
DATA.mkdir(exist_ok=True)
NV = ROOT / "doc/research/nextver_v15"
LONG = NV / "compress_long_v1/stage2"
SRC = {
    "long_report": LONG / "nv15-cmplong-sel-1/report.json",
    "long_selections": LONG / "nv15-cmplong-sel-1/selections.jsonl",
    "short_report": LONG / "nv15-cmplong-short-1/report_short_v2.json",
    "input_checks": LONG / "input_checks.json",
    "compress_v1_report": NV / "compress_v1/nv15-compress-sel-1/report.json",
    "ledger": ROOT / "doc/presentations/2026-12-08_materials/ledger/experiment_ledger.json",
}

for f in ("/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc", "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc"):
    if Path(f).exists():
        font_manager.fontManager.addfont(f)
plt.rcParams.update({"font.family": ["Hiragino Sans", "sans-serif"], "svg.fonttype": "none", "text.parse_math": False,
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 11, "axes.titleweight": "bold"})
COL = {"F": "#2F6FB2", "R": "#B8621B", "C": "#2E7D5B"}
HATCH = {"F": "", "R": "///", "C": "..."}
MARK = {"F": "o", "R": "^", "C": "s"}
NAME = {"F": "F 過去のやり取りを\nすべて渡す", "R": "R 最近のやり取り\nだけ渡す", "C": "C 最近のやり取り\n＋好みの記録"}
INK, SOFT, LINE, BAND = "#1F2A37", "#4A5568", "#D5D0C4", "#E6EEF7"


def rel(p):
    return str(Path(p).resolve().relative_to(ROOT))


def load(name):
    p = SRC[name]
    if p.suffix == ".jsonl":
        return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
    return json.loads(p.read_text(encoding="utf-8"))


def save(fig, stem, data):
    fig.savefig(OUT / f"{stem}.svg", bbox_inches="tight")
    fig.savefig(OUT / f"{stem}.png", dpi=200, bbox_inches="tight")
    plt.close(fig)
    (DATA / f"{stem}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


# ----------------------------------------------------------------------------------------------- fig03 適合
def fig03():
    lr, sr = load("long_report"), load("short_report")
    short = {c: sr["main_C_v2_with_reused_F_R"][c] for c in "FRC"}
    long_ = {c: lr["main"][c] for c in "FRC"}
    fig, axes = plt.subplots(1, 2, figsize=(13.8, 7.0), sharey=True)
    fig.subplots_adjust(top=0.78, bottom=0.38, left=0.08, right=0.99, wspace=0.17)
    panels = [("短い対話例：8系列・16か所で比較\n距離を採点できる14か所 × 2回 ＝ 28回／方式", short,
               "F・Rは以前の選択結果を再利用。\nCは新規28回＋入力が同じだった以前の4回。\n3方式すべてを同時期に再取得した比較ではない。"),
              ("長い対話例：3系列・8か所で比較\n距離を採点できる6か所 × 2回 ＝ 12回／方式", long_,
               "3方式 × 8か所 × 2回 ＝ 48回を新規取得。\n記録を足して成功へ変わったのは3か所 × 2回。\nすべて渡す方式との差は、範囲不明の1か所 × 2回。")]
    data = {"source": {"short": rel(SRC["short_report"]) + " main_C_v2_with_reused_F_R", "long": rel(SRC["long_report"]) + " main"}, "panels": {}}
    for ax, (title, d, foot) in zip(axes, panels):
        vals = []
        for i, c in enumerate("FRC"):
            k, n = d[c]["in_interval"], d[c]["defined_cells"]
            pct = 100 * k / n
            ax.bar(i, pct, width=0.62, color=COL[c], hatch=HATCH[c], edgecolor=INK, linewidth=0.8)
            ax.text(i, pct + 2, f"{k}/{n}", ha="center", va="bottom", fontsize=13, fontweight="bold", color=INK)
            vals.append({"cond": c, "in_interval": k, "defined_cells": n, "pct": round(pct, 1)})
        ax.set_xticks(range(3), [NAME[c] for c in "FRC"], fontsize=10.2)
        ax.set_ylim(0, 110)
        ax.set_yticks(range(0, 101, 20), [f"{v}%" for v in range(0, 101, 20)])
        ax.set_title(title, fontsize=11.5, loc="left")
        ax.text(0, -0.29, foot, transform=ax.transAxes, fontsize=9.2, color=SOFT, va="top", linespacing=1.5)
        data["panels"][title.replace("\n", " ")] = vals
    axes[0].set_ylabel("設定した許容距離内に入った割合")
    fig.suptitle("最近のやり取りだけでは失われる好みを、記録を足して補った", x=0.01, y=0.97, ha="left", fontsize=15, fontweight="bold")
    fig.text(0.01, 0.025, "台本と応答規則から作った同じ対話例を使い、LLMへ渡す過去情報だけを変えて比較した。\n許容距離は対話例の意図から設定したもので、人の満足の実測ではない。過去情報をすべて渡す方式への優位・統計的同等性は示していない。",
             fontsize=9, color=SOFT, linespacing=1.5)
    save(fig, "fig03_fit_short_long", data)


# ----------------------------------------------------------------------------------------------- fig04 L3E3
def fig04():
    sel = [r for r in load("long_selections") if r["opp_id"] == "L3|E3"]
    per = load("long_report")["per_opportunity"]["L3|E3"]
    lo, hi = per["truth"]
    rb = per["restricted"]
    dist = {}
    for r in sel:
        dist.setdefault(r["cond"], []).append(r["distance_m"])
    fig = plt.figure(figsize=(13.5, 5.4))
    ax = fig.add_axes([0.21, 0.28, 0.48, 0.54])
    ax.axvspan(lo, hi, color=BAND, zorder=0)
    ax.text((lo + hi) / 2, 3.35, f"この対話例で設定した\n許容距離 [{lo:.1f}, {hi:.1f}] m", ha="center", fontsize=9.6, color=COL["F"])
    for (a, b) in rb:
        ax.axvspan(a, min(b, 4.2), facecolor="none", hatch="xx", edgecolor="#C9C2B4", lw=0, zorder=0)
        ax.text((a + min(b, 4.2)) / 2, 3.35, f"撤回済みの距離\n[{a}, {b}] m", ha="center", fontsize=9.6, color=SOFT,
                bbox=dict(fc="white", ec="none", pad=1))
    rows = {"F": 2.5, "R": 1.5, "C": 0.5}
    for c in "FRC":
        for j, d in enumerate(dist[c]):
            ax.scatter(d, rows[c] + (0.12 if j else -0.12), marker=MARK[c], s=90, color=COL[c], edgecolor=INK, zorder=3)
    ax.set_yticks([rows[c] for c in "CRF"], [f"{NAME[c]}\n{dist[c][0]:.2f} m（2回とも）" for c in "CRF"], fontsize=9.3)
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(0.3, 4.2)
    ax.set_ylim(0, 3.7)
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("ベンチ中心と木中心の水平距離（m）")
    fig.text(0.01, 0.94, "『木から3mくらいが落ち着く』を、どのベンチにも使えるか不明な例", fontsize=14, fontweight="bold")
    ins = fig.add_axes([0.75, 0.28, 0.23, 0.54])
    ins.axvspan(lo, hi, color=BAND)
    ins.axvline(hi, color=COL["F"], lw=1.5)
    ins.scatter([dist["R"][0]], [1.1], marker=MARK["R"], s=110, color=COL["R"], edgecolor=INK, zorder=3)
    ins.scatter([dist["C"][0]], [0.7], marker=MARK["C"], s=110, color=COL["C"], edgecolor=INK, zorder=3)
    ins.text(dist["R"][0] + 0.008, 1.1, "R", va="center", fontsize=10)
    ins.text(dist["C"][0] + 0.008, 0.7, "C", va="center", fontsize=10)
    ins.text(hi - 0.004, 1.3, "区間の上端 3.50", ha="right", fontsize=8.5, color=COL["F"])
    gap = round(dist["C"][0] - hi, 2)
    ins.annotate("", xy=(hi, 0.4), xytext=(dist["C"][0], 0.4), arrowprops=dict(arrowstyle="<->", color=INK))
    ins.text((hi + dist["C"][0]) / 2, 0.15, f"{gap:.2f} m 外", ha="center", fontsize=11, fontweight="bold")
    ins.set_xlim(3.40, 3.60)
    ins.set_ylim(0, 1.45)
    ins.set_yticks([])
    ins.set_xticks([3.40, 3.45, 3.50, 3.55, 3.60])
    ins.set_title("境界の拡大（3.40〜3.60 m）", fontsize=10)
    fig.text(0.02, 0.06, "同じ1か所で2回選択し、Cは2回とも許容距離の外。成功率差は16.7ポイントだが、距離のずれは0.04m。\n"
             "好みの記録には『使える範囲が不明』として残っている。許容距離や採点は結果を見てから変えていない。", fontsize=9.2, color=SOFT, linespacing=1.5)
    save(fig, "fig04_l3e3_distance", {"source": rel(SRC["long_selections"]) + "（opp_id L3|E3）・" + rel(SRC["long_report"]) + " per_opportunity",
                                      "truth": [lo, hi], "restricted": rb, "distances": dist, "C_outside_by_m": gap})


# ----------------------------------------------------------------------------------------------- fig05 入力削減
def category(per):
    f, r, c = (per[k][0] for k in "FRC")
    if per["truth"] is None:
        return "nomem"
    if c[1] == 1 and r[1] == 0:
        return "recovered"
    if c[1] == 1 and r[1] == 1:
        return "both"
    if c[1] == 0:
        return "cfail"
    return "other"


CAT = {"recovered": ("好みの記録を足して成功（C○・R×）", "s", COL["C"], "full"),
       "both": ("最近のやり取りだけでも成功（C○・R○）", "o", "white", "none"),
       "nomem": ("追加する好みの記録なし（許容距離の採点なし）", "X", "#7A7A7A", "full"),
       "cfail": ("記録を足しても失敗（C×、使える範囲が不明）", "v", "#C0392B", "full")}


def fig05():
    lr = load("long_report")
    rows = []
    for p in lr["inputs_by_point"]:
        oid = p["opp_id"]
        per = lr["per_opportunity"][oid]
        rows.append({"opp_id": oid, "turns_F": p["turns_F"], "reduction_C_vs_F_measured": p["reduction_C_vs_F_measured"],
                     "C_minus_R_measured": p["C_minus_R_measured"], "category": category(per), "measured_prompt_tokens": p["measured_prompt_tokens"]})
    tot = {c: sum(lr["eval_point_api"][c]["prompt_tokens_sum"] for _ in [0]) for c in "FRC"}
    overall = 1 - tot["C"] / tot["F"]
    fig, ax = plt.subplots(figsize=(12.5, 6.2))
    ax.axhline(30, color=SOFT, ls="--", lw=1)
    ax.text(21, 31, "30% の補助線", fontsize=9, color=SOFT)
    seen = set()
    for r in rows:
        lab, mk, fc, fill = CAT[r["category"]]
        ax.scatter(r["turns_F"], 100 * r["reduction_C_vs_F_measured"], marker=mk, s=140, facecolor=fc, edgecolor=INK, linewidth=1.2,
                   label=lab if r["category"] not in seen else None, zorder=3)
        seen.add(r["category"])
        off = {"L3|E3": (-62, 6), "L2|E2": (-58, -22), "L1|E3": (10, -6)}.get(r["opp_id"], (8, -4))
        ax.annotate(f"{r['opp_id'].replace('|', '・')}\n{100 * r['reduction_C_vs_F_measured']:.1f}%", (r["turns_F"], 100 * r["reduction_C_vs_F_measured"]),
                    textcoords="offset points", xytext=off, fontsize=8.5, color=INK)
    ax.set_xlim(15, 78)
    ax.set_ylim(0, 50)
    ax.set_xlabel("過去のやり取りをすべて渡す方式F：履歴のメッセージ数（上限80）")
    ax.set_ylabel("LLMへ渡す入力の量の削減率\n（好みの記録を使うCを、すべて渡すFと比較）")
    ax.legend(loc="upper left", fontsize=9, frameon=False)
    ax.set_title("LLMへ渡す入力は、どの程度減ったか（長い対話例の8か所）", loc="left", fontsize=13)
    ax.text(0.99, 0.02, f"全 8 時点・2 反復の入力合計：C は F 比 −{100 * overall:.1f}%\n（時点別の削減率の単純平均ではない）", transform=ax.transAxes,
            ha="right", va="bottom", fontsize=9.5, bbox=dict(boxstyle="round", fc="white", ec=LINE))
    fig.text(0.01, -0.06, "入力の量はトークン数（LLMへ送る文字列の計量単位）で測定。R/Cは最近の4メッセージと対応する提示案を使う。\n"
             "記録を足して成功した3か所でも8.2%・25.9%・13.7%は削減したが、30%以上削減したか所とは重ならなかった。", fontsize=9, color=SOFT, linespacing=1.5)
    save(fig, "fig05_input_reduction", {"source": rel(SRC["long_report"]) + " inputs_by_point・per_opportunity・eval_point_api",
                                        "points": rows, "prompt_tokens_sum": tot, "overall_reduction_C_vs_F": round(overall, 4)})


# ----------------------------------------------------------------------------------------------- fig06 費用
def last_eval(costs):
    out = {}
    for seq, v in costs.items():
        ev = [p for p in v["points"] if p["opportunity"]]
        out[seq] = ev[-1]
    return out


def fig06():
    lr = load("long_report")
    api = lr["eval_point_api"]
    cm = lr["costs_prefix_model_estimate"]
    allp = last_eval(cm["all_proposals"])
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(14.6, 6.7), gridspec_kw={"width_ratios": [1, 1.35]})
    fig.subplots_adjust(left=0.065, right=0.985, top=0.78, bottom=0.36, wspace=0.24)
    for i, c in enumerate("FRC"):
        v = api[c]["cost_usd_ledger"]
        a1.bar(i, v, width=0.6, color=COL[c], hatch=HATCH[c], edgecolor=INK)
        a1.text(i, v + 0.004, f"${v:.3f}", ha="center", fontsize=12, fontweight="bold")
    a1.set_xticks(range(3), [NAME[c] for c in "FRC"], fontsize=9.5)
    a1.set_ylabel("16回の配置選択にかかった費用（米ドル）")
    a1.set_ylim(0, 0.24)
    a1.set_title("実際の入力・出力の量 × 設定単価\n評価時点の選択費用（概算）", loc="left", fontsize=11.5)
    a1.text(0, -0.38, f"好みの記録を使うCは、すべて渡すFより27.9%低い。\n"
            "設定単価による概算で、請求額ではない。\n発話を解釈する費用$0.659（予約分$0.030を含む）は別。", transform=a1.transAxes, fontsize=9, color=SOFT, va="top", linespacing=1.5)
    scen = [("shared_0", "記録を作る追加費用を0とする"), ("allocated_increment", "記録用の追加部分だけを負担"), ("full_interpreter", "発話の解釈費用をすべて負担")]
    rng = {}
    for j, (k, lab) in enumerate(scen):
        vals = [allp[s]["net_usd"][k] for s in sorted(allp)]
        lo, hi = min(vals), max(vals)
        rng[k] = {"min": lo, "max": hi, "by_sequence": {s: allp[s]["net_usd"][k] for s in sorted(allp)}}
        a2.plot([lo, hi], [j, j], color=INK, lw=6, solid_capstyle="butt", alpha=0.35)
        for s in sorted(allp):
            a2.scatter(allp[s]["net_usd"][k], j, marker="|", s=300, color=INK)
        a2.text(max(hi, 0) + 0.01, j, f"{lab}\n{lo:+.3f}〜{hi:+.3f} $".replace("-", "−"), va="center", fontsize=9.5)
    a2.axvline(0, color=SOFT, lw=1)
    a2.set_yticks([])
    a2.spines["left"].set_visible(False)
    a2.set_xlim(-0.22, 0.2)
    a2.set_ylim(-0.6, 2.6)
    a2.set_xlabel("選択費用の削減額 − 好みの記録を作る費用（米ドル／対話系列）")
    a2.set_title("記録を作る費用も含めて試算\nキャッシュ割引なし・3対話系列の範囲", loc="left", fontsize=11.5)
    a2.text(0, -0.38, "各方式で会話を最後まで進めて測った総費用ではなく、入力の量から計算した試算。\n"
            "費用の負担方法を変えた3通りで比較した。キャッシュなどの別前提は付録A28。", transform=a2.transAxes, fontsize=9, color=SOFT, va="top", linespacing=1.5)
    fig.suptitle("LLMへ渡す入力が減っても、記録を作る費用まで安くなるとは限らない", x=0.01, ha="left", fontsize=14, fontweight="bold")
    save(fig, "fig06_cost_measured_vs_model", {"source": rel(SRC["long_report"]) + " eval_point_api・costs_prefix_model_estimate.all_proposals",
                                               "measured_selection_cost_usd": {c: api[c]["cost_usd_ledger"] for c in "FRC"},
                                               "model_net_at_last_eval_point_usd": rng})


# ----------------------------------------------------------------------------------------------- fig08 A28
def fig08():
    lr = load("long_report")
    chk = {p["opp_id"]: p for p in load("input_checks")["points"]}
    cm = lr["costs_prefix_model_estimate"]
    meas = {p["opp_id"]: p for p in lr["inputs_by_point"]}
    order = [p["opp_id"] for p in lr["inputs_by_point"]]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(13, 10.5), gridspec_kw={"height_ratios": [1.1, 1]})
    fig.subplots_adjust(left=0.24, right=0.78, hspace=0.42)
    x = range(len(order))
    rows = []
    for i, oid in enumerate(order):
        e = chk[oid]["est_calibrated"]
        a1.bar(i - 0.2, e["K"], 0.38, color="#BFC6CF", edgecolor=INK)
        a1.bar(i - 0.2, e["H"], 0.38, bottom=e["K"], color=COL["F"], edgecolor=INK)
        a1.bar(i + 0.2, e["K"], 0.38, color="#BFC6CF", edgecolor=INK)
        a1.bar(i + 0.2, e["R"], 0.38, bottom=e["K"], color=COL["R"], hatch=HATCH["R"], edgecolor=INK)
        a1.bar(i + 0.2, e["M"], 0.38, bottom=e["K"] + e["R"], color=COL["C"], hatch=HATCH["C"], edgecolor=INK)
        mt = meas[oid]["measured_prompt_tokens"]
        a1.scatter(i - 0.2, mt["F"], marker="_", s=300, color="black", zorder=4)
        a1.scatter(i + 0.2, mt["C"], marker="_", s=300, color="black", zorder=4)
        rows.append({"opp_id": oid, "estimate": {k: e[k] for k in ("K", "H", "R", "M")}, "measured": mt})
    a1.set_xticks(list(x), [o.replace("|", "・") for o in order], fontsize=9)
    a1.set_ylabel("選択入力のトークン数")
    a1.set_title("入力の分解（左棒 F ＝ K＋H、右棒 C ＝ K＋R＋M、補正推定）と実測（黒線）", loc="left", fontsize=10.5)
    from matplotlib.patches import Patch
    a1.legend(handles=[Patch(fc="#BFC6CF", ec=INK, label="K 共通（プロンプト・現在要求・配置・候補）"), Patch(fc=COL["F"], ec=INK, label="H F の全履歴＋提示案"),
                       Patch(fc=COL["R"], hatch="///", ec=INK, label="R 最近のやり取り＋対応する提示案"), Patch(fc=COL["C"], hatch="...", ec=INK, label="M 追加する好みの記録"),
                       plt.Line2D([], [], color="black", marker="_", ls="none", ms=14, label="実測の prompt_tokens")], fontsize=8.5, frameon=False,
               loc="upper left", bbox_to_anchor=(1.01, 1.0))
    bases = [("all_proposals", "全提案（実装どおり）"), ("multi_candidate_only", "候補 2 件以上だけ（保守的）")]
    scen = [("shared_0", "共通処理"), ("allocated_increment", "追加配分"), ("full_interpreter", "全額")]
    y = 0
    out = {}
    labels = []
    for bk, bl in bases:
        last = last_eval(cm[bk])
        for sk, sl in scen:
            vals = [last[s]["net_usd"][sk] for s in sorted(last)]
            c50 = [last[s]["cache_sensitivity"]["discount_0.5"]["net_" + sk] for s in sorted(last)]
            c90 = [last[s]["cache_sensitivity"]["discount_0.9"]["net_" + sk] for s in sorted(last)]
            a2.plot([min(vals), max(vals)], [y, y], color=INK, lw=6, alpha=0.4, solid_capstyle="butt")
            a2.plot([min(c50), max(c50)], [y - 0.25, y - 0.25], color="#7A7A7A", lw=3, ls="-", solid_capstyle="butt")
            a2.plot([min(c90), max(c90)], [y - 0.45, y - 0.45], color="#7A7A7A", lw=3, ls=":", solid_capstyle="butt")
            labels.append((y, f"{bl}｜{sl}"))
            out[f"{bk}.{sk}"] = {"no_cache": [min(vals), max(vals)], "cache_50pct_assumed": [min(c50), max(c50)], "cache_90pct_assumed": [min(c90), max(c90)]}
            y -= 1
    a2.axvline(0, color=SOFT, lw=1)
    a2.set_yticks([p for p, _ in labels], [t for _, t in labels], fontsize=8.5)
    a2.set_xlabel("最後の評価時点での累積の純額（米ドル／系列、3 系列の範囲）")
    a2.set_title("【モデル試算】全提案経路の累積収支：抽出費用の配分 3 通り × 利用の数え方 2 通り", loc="left", fontsize=10.5)
    a2.legend(handles=[plt.Line2D([], [], color=INK, lw=6, alpha=0.4, label="キャッシュ割引なし（基本）"),
                       plt.Line2D([], [], color="#7A7A7A", lw=3, label="割引 50% の仮定（未確認）"),
                       plt.Line2D([], [], color="#7A7A7A", lw=3, ls=":", label="割引 90% の仮定（未確認）")], fontsize=8.5, frameon=False,
               loc="upper left", bbox_to_anchor=(1.01, 1.0))
    fig.text(0.01, -0.04, "K・H・R・M は estimate_tokens に部分ごとの補正比（compress-v1 の実測から）を掛けた推定。主要値は実測の prompt_tokens。"
             "キャッシュの仮定は文字列の共通前置きによる推定で、実際の割引率の確認ではない。反復を利用回数に数えない。", fontsize=8.5, color=SOFT)
    save(fig, "fig08_a28_decomposition_balance", {"source": rel(SRC["input_checks"]) + " est_calibrated・" + rel(SRC["long_report"]) + " inputs_by_point・costs_prefix_model_estimate",
                                                   "points": rows, "balance_ranges_usd": out})


# ----------------------------------------------------------------------------------------------- fig01 方法の処理図
def box(ax, x, y, w, h, title, body, fc="#FDFCF9", ec=LINE, tc=INK, lw=1.5, ls="-", title_size=11.8, body_size=10.6):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=fc, ec=ec, lw=lw, ls=ls))
    ax.text(x + 0.12, y + h - 0.18, title, fontsize=title_size, fontweight="bold", color=tc, va="top")
    ax.text(x + 0.12, y + h - 0.65, body, fontsize=body_size, color=INK, va="top", linespacing=1.5)


def arrow(ax, x1, y1, x2, y2, color=INK, lw=1.6, ls="-", text=None):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=color, lw=lw, ls=ls, shrinkA=2, shrinkB=2))
    if text:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.12, text, fontsize=8, color=color, ha="center")


def fig01():
    fig, ax = plt.subplots(figsize=(16, 8.8))
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 8.8)
    ax.axis("off")
    ax.text(0.2, 8.55, "発話から好みを記録し、次の移動候補を選ぶ（compress-v2）", fontsize=16, fontweight="bold", va="top")
    ax.text(0.2, 8.05, "好みの記録はモデルの外に保存するデータ。LLMを訓練し直すのではなく、次の判断に使う情報を整理する。",
            fontsize=10.8, color=SOFT, va="top")
    top, h = 5.1, 2.4
    box(ax, 0.2, top, 2.6, h, "① 発話と配置案", "利用者が述べた言葉\n選んだベンチ・木\n案の距離は計算で求める")
    box(ax, 3.2, top, 2.9, h, "② 意味を読み取る", "LLM：希望・対象・期間\nプログラム：原文・数値・\n単位が合うか確認")
    box(ax, 6.5, top, 3.3, h, "③ 好みと根拠を保存", "望む距離・どのベンチか\nいつ使えるか・元の発言\n取り消しや変更も記録",
        fc="#F1EFE9", ec="#9C9384", lw=2)
    box(ax, 10.2, top, 2.5, h, "④ 今回使えるか", "今のベンチ・課題・\n期間に合うか確認\n分からない範囲は保留")
    box(ax, 13.1, top, 2.7, h, "⑤ 渡す記録を選ぶ", "今回使える好み・評価\n使える対象・期間\n不明な情報は不明と示す",
        fc="#E3F1EA", ec=COL["C"], lw=2)
    for x1, x2 in ((2.8, 3.2), (6.1, 6.5), (9.8, 10.2), (12.7, 13.1)):
        arrow(ax, x1, top + h / 2, x2, top + h / 2)
    box(ax, 0.2, 2.6, 8.0, 1.95, "今の依頼・現在の配置・同じ移動候補", "プログラムが、衝突などの条件を満たす移動候補を計算する\n3方式で選ぶLLMと候補は同じ。渡す過去情報だけを変える\n最近の会話にある操作指示は、会話の一部として残る", fc=BAND, ec=COL["F"], lw=2)
    arrow(ax, 4.65, top, 4.65, 4.55, color=COL["F"], lw=2)
    ax.text(4.8, 4.82, "好みの記録とは別に、全方式へ渡す", fontsize=9.5, color=COL["F"], va="center")
    box(ax, 0.2, 1.05, 8.0, 1.25, "元の記録に残しても、持続的な好みとしては使わないもの", "今回だけの操作目標／取り消した好み／使える期間が終わった希望",
        fc="white", ec="#9C9384", lw=1.5, body_size=10.3)
    box(ax, 9.0, 1.05, 6.8, 3.5, "⑥ 同じLLMが移動候補から1つ選ぶ", "F：過去のやり取りをすべて渡す\nR：最近のやり取りだけ渡す\nC：最近のやり取り＋好みの記録\n\n座標を自由に生成するのではなく、\n計算済みの候補から次の配置を選ぶ",
        fc="#FDFCF9", ec=INK, lw=2)
    arrow(ax, 14.45, top, 14.45, 4.55, color=COL["C"], lw=2.2)
    ax.text(14.6, 4.82, "C だけ", fontsize=10, color=COL["C"], fontweight="bold")
    arrow(ax, 8.2, 3.4, 9.0, 3.4, color=COL["F"], lw=2)
    ax.text(0.2, 0.55, "採点用の正解・まだ起きていない発言は、好みの記録にもLLMへの入力にも含めない。採点用データは別に管理する。",
            fontsize=10.5, color="#A63C30", va="center", fontweight="bold")
    save(fig, "fig01_method_flow", {"source": "python-backend/plaza_backend/nextver/{session.py,stated.py,compress.py,compress_v2.py}、selector.make_common",
                                    "note": "方法の模式図。観測済み記録と評価専用情報、Cのメモリ欄と全入力を区別。数値の実験結果は含まない"})


# ----------------------------------------------------------------------------------------------- fig02 記録・提示・非推論の対応表
TABLE02 = [
    ("このベンチを 3〜4m に", "今回の操作目標", "記録", "同じ依頼の配置選択で\n全方式共通に使う", "追加しない（過去の依頼）", "持続的な好み・許容距離の境界へ変換しない"),
    ("普段はどのベンチも 3〜4m が好き", "好みの距離範囲", "記録", "同じ依頼なら使う", "範囲が合えば好みとして追加", "範囲の外が嫌い・3m が最適とはしない\n（許容距離の境界推定とは別に保持）"),
    ("ほかは 3m くらいで大丈夫", "この距離でよい\nという発言", "記録＋\n許容距離の根拠", "同じ依頼なら使う", "好みと\n距離判断の条件", "1つの観測として数える（範囲の外を拒否とはしない）"),
    ("（案 d m に）遠すぎる", "距離の評価", "記録（U < d、d は幾何）", "—", "範囲が合えば評価の制約", "d を LLM に推測させない。範囲を勝手に広げない"),
    ("もう少し寄せて", "相対の希望", "記録", "同じ要求系列の中だけ", "渡さない", "最適距離・受容の境界・一般的な好みにしない"),
    ("木から 3m くらいが落ち着く", "使える範囲が不明", "記録（保留）", "—", "使える範囲が不明\nと示す", "すべてのベンチに使えるとは推測しない"),
    ("今日はこのベンチだけ 6m 以上", "一時的な例外", "記録", "同じ要求で使う", "窓に見える時だけ制限として", "一般の好みにしない。窓外の値は再掲しない"),
    ("さっきの 6〜7m は取り消し", "撤回", "記録（無効化）", "—", "窓に見える時だけ制限として", "撤回済みの値を好みに戻さない"),
    ("（採用・却下のボタンだけ）", "採否", "履歴に記録", "—", "証拠にしない", "採否だけから受容・好みを推定しない"),
]


def fig02():
    cols = ["発話・操作の例", "意味", "保存する記録", "今回の指示", "Cへ追加する\n好みの記録", "発言にないことを推測しない"]
    widths = [2.4, 1.5, 1.7, 1.8, 1.9, 3.9]
    fig, ax = plt.subplots(figsize=(16, 6.8))
    ax.axis("off")
    W = sum(widths)
    ax.set_xlim(0, W)
    n = len(TABLE02) + 1
    ax.set_ylim(0, n * 0.62 + 0.4)
    y = n * 0.62
    x = 0
    for c, w in zip(cols, widths):
        ax.add_patch(Rectangle((x, y - 0.62), w, 0.62, fc=INK, ec="white"))
        ax.text(x + 0.08, y - 0.31, c, color="white", fontsize=10, fontweight="bold", va="center")
        x += w
    for i, row in enumerate(TABLE02):
        y -= 0.62
        x = 0
        for j, (v, w) in enumerate(zip(row, widths)):
            fc = "#F6F4EF" if i % 2 == 0 else "white"
            if j == 4:
                fc = "#E3F1EA" if "渡さない" not in v and "証拠にしない" not in v else "#FBEDEA"
            ax.add_patch(Rectangle((x, y - 0.62), w, 0.62, fc=fc, ec=LINE))
            ax.text(x + 0.08, y - 0.31, v, fontsize=8.6, va="center", color=INK, linespacing=1.3)
            x += w
    ax.text(0, n * 0.62 + 0.15, "何を保存し、次のLLM判断へどう渡すか（compress-v2）", fontsize=12.5, fontweight="bold")
    ax.text(0, -0.20, "表の「渡さない」は選択用メモリ欄への追加を指す。現在要求と直近履歴は別の共通入力として残り、その中の操作目標等まで除去しない。",
            fontsize=9.1, color=SOFT, va="top")
    ax.text(0, -0.53, "評価用真値・その時点より未来の発話は、支援側の記録・状態形成・選択入力へ入れない。評価データは別管理。",
            fontsize=9.1, color="#A63C30", va="top")
    save(fig, "fig02_record_present_noninfer", {"source": "python-backend/plaza_backend/nextver/stated.py（USAGE・applicability・current_request_info）、compress_v2.build_memory、distance_pref.py",
                                               "columns": cols, "rows": [list(r) for r in TABLE02]})


# ----------------------------------------------------------------------------------------------- fig07 全実験の索引
TYPE_COL = {"structured": "#8E9AAF", "math": "#5B7DB1", "fixed_nl": "#C9A227", "fixed_history_llm": "#2E7D5B", "branching_dialogue": "#B8621B",
            "reanalysis": "#7A7A7A"}
TYPE_MARK = {"structured": "s", "math": "D", "fixed_nl": "^", "fixed_history_llm": "o", "branching_dialogue": "P", "reanalysis": "X"}


def fig07():
    led = load("ledger")
    # 設定版名の日付は run の実行日ではない。元台帳を変更せず表示用コピーだけを訂正する。
    ex = [dict(r, date="実行日未記録") if r["id"] in ("E04", "E05") else dict(r) for r in led["experiments"]]
    fig, ax = plt.subplots(figsize=(14, 8.4))
    ax.axis("off")
    ax.set_xlim(0, 14)
    ax.set_ylim(0, len(ex) + 2.2)
    seen = set()
    for i, r in enumerate(ex):
        y = len(ex) - i
        t = r["data_type"]
        ax.scatter(0.35, y, marker=TYPE_MARK[t], s=80, color=TYPE_COL[t], edgecolor=INK, zorder=3,
                   label=led["data_types"][t] if t not in seen else None)
        seen.add(t)
        ax.text(0.7, y, f"{r['id']}｜{r['appendix']}｜{r['date']}", fontsize=8.2, va="center", color=SOFT)
        ax.text(3.7, y, r["name"], fontsize=8.6, va="center", color=INK)
        res = r["finding"]
        ax.text(8.6, y, (res[:46] + "…") if len(res) > 47 else res, fontsize=7.8, va="center", color=INK)
    ax.text(0.35, len(ex) + 1.4, "全実験の索引（効果を調べた 28 群。技術確認 11 件は別表）", fontsize=13, fontweight="bold")
    ax.text(0.7, len(ex) + 0.7, "ID｜付録｜日付", fontsize=9, color=SOFT)
    ax.text(3.7, len(ex) + 0.7, "実験", fontsize=9, color=SOFT)
    ax.text(8.6, len(ex) + 0.7, "主な結果（全文と分母・手番・窓・費用は experiment_ledger.csv）", fontsize=9, color=SOFT)
    ax.legend(loc="upper left", bbox_to_anchor=(0.02, 0.02), ncol=3, fontsize=8.5, frameon=True, title="データの種類（形と色）", title_fontsize=8.5)
    save(fig, "fig07_experiment_index", {"source": rel(SRC["ledger"]), "rows": [{k: r[k] for k in ("id", "appendix", "date", "name", "data_type")} for r in ex]})


# ----------------------------------------------------------------------------------------------- fig09 A27 の 8 行表
def fig09():
    lr = load("long_report")
    chk = {p["opp_id"]: p for p in load("input_checks")["points"]}
    meas = {p["opp_id"]: p for p in lr["inputs_by_point"]}
    GJ = {"appropriate_transfer": "適切転用", "restriction_expiry": "制限・失効", "no_evidence": "無証拠", "scope_unknown": "範囲不明"}
    cols = ["時点", "群", "履歴\n件数", "設定した\n許容距離", "F", "R", "C", "記録の増分\nC − R", "入力の削減"]
    widths = [1.0, 1.3, 0.9, 1.4, 1.2, 1.2, 1.2, 1.5, 1.2]
    rows, data = [], []
    for oid, per in lr["per_opportunity"].items():
        def cell(c):
            d, s, _ = per[c][0]
            mark = "" if s == "" else ("○" if s == 1 else "×")
            return f"{d:.2f} {mark}".strip()
        m = meas[oid]
        tr = "なし" if per["truth"] is None else f"[{per['truth'][0]}, {per['truth'][1]}]"
        cr = int(m["C_minus_R_measured"])
        row = [oid.replace("|", "・"), GJ[per["group"]], str(chk[oid]["turns_F"]), tr, cell("F"), cell("R"), cell("C"),
               ("0（null）" if cr == 0 else str(cr)), f"{100 * m['reduction_C_vs_F_measured']:.1f}%"]
        rows.append(row)
        data.append(dict(zip(cols, row)))
    fig, ax = plt.subplots(figsize=(13, 4.6))
    ax.axis("off")
    W = sum(widths)
    ax.set_xlim(0, W)
    ax.set_ylim(0, (len(rows) + 1) * 0.5 + 0.5)
    y = (len(rows) + 1) * 0.5
    x = 0
    for c, w in zip(cols, widths):
        ax.add_patch(Rectangle((x, y - 0.5), w, 0.5, fc=INK, ec="white"))
        ax.text(x + 0.06, y - 0.25, c, color="white", fontsize=9.5, fontweight="bold", va="center")
        x += w
    for i, row in enumerate(rows):
        y -= 0.5
        x = 0
        for v, w in zip(row, widths):
            ax.add_patch(Rectangle((x, y - 0.5), w, 0.5, fc="#F6F4EF" if i % 2 == 0 else "white", ec=LINE))
            ax.text(x + 0.06, y - 0.25, v, fontsize=9, va="center")
            x += w
    ax.text(0, (len(rows) + 1) * 0.5 + 0.2, "長系列の全 8 時点（距離 m は 2 反復とも同じ候補。○ 区間内・× 区間外。restrictions_visible は全時点 0）", fontsize=11.5, fontweight="bold")
    save(fig, "fig09_a27_long_points", {"source": rel(SRC["long_report"]) + " per_opportunity・inputs_by_point・" + rel(SRC["input_checks"]), "rows": data})


# ----------------------------------------------------------------------------------------------- fig10 A26 短系列 v1／v2
def fig10():
    sr = load("short_report")["main_C_v2_with_reused_F_R"]
    v1 = load("compress_v1_report")["main"]
    bars = [("F 過去のやり取りを\nすべて渡す（旧結果）", sr["F"], "F"), ("R 最近のやり取り\nだけ渡す（旧結果）", sr["R"], "R"),
            ("C v1（参考、保持）\n2026-12-04 夜", v1["C"], "C"), ("C v2（新規 28＋入力不変の旧 4）\n第 2 段階", sr["C"], "C")]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    vals = []
    for i, (lab, d, c) in enumerate(bars):
        k, n = d["in_interval"], d["defined_cells"]
        ax.bar(i, 100 * k / n, width=0.6, color=COL[c], hatch=HATCH[c], edgecolor=INK, alpha=0.55 if i == 2 else 1.0)
        ax.text(i, 100 * k / n + 2, f"{k}/{n}", ha="center", fontsize=13, fontweight="bold")
        vals.append({"label": lab.replace("\n", " "), "in_interval": k, "defined_cells": n})
    ax.set_xticks(range(4), [b[0] for b in bars], fontsize=9.5)
    ax.set_ylim(0, 112)
    ax.set_yticks(range(0, 101, 20), [f"{v}%" for v in range(0, 101, 20)])
    ax.set_ylabel("設定した許容距離内に入った割合\n（14か所 × 2回 ＝ 28回）")
    ax.set_title("短系列：修正後の異時点取得で 1 セルが成功へ変化（Q7・O1）。範囲不明の 2 セルは残る", loc="left", fontsize=11.5)
    fig.text(0.01, -0.06, "C v1 と C v2 は取得時期が違う。F・R は v1 の選択を再利用（送信本文の一致を確認）。\n"
             "同時期に全条件を取り直した比較ではなく、適用範囲の出力修正だけの一般的な因果効果を確定した結果ではない。", fontsize=8.5, color=SOFT)
    save(fig, "fig10_a26_short_v1_v2", {"source": rel(SRC["short_report"]) + "・" + rel(SRC["compress_v1_report"]) + " main", "bars": vals})


# ----------------------------------------------------------------------------------------------- fig11 比較する3方式の入力
def fig11():
    fig, ax = plt.subplots(figsize=(16, 9.3))
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 9.3)
    ax.axis("off")
    ax.text(0.2, 9.05, "比較するのは、LLMへ渡す過去情報の量・まとめ方", fontsize=16, fontweight="bold", va="top")
    ax.text(0.2, 8.50, "説明用の会話例（実験結果ではない）", fontsize=11.2, fontweight="bold", color=SOFT, va="top")
    ax.text(0.2, 8.02, "『普段はどのベンチも木から3〜4mが好き』 → 別の作業のやり取り → 『別のベンチもいい感じに』",
            fontsize=11, color=INK, va="top")
    y, h, w = 3.0, 4.35, 4.9
    box(ax, 0.2, y, w, h, "過去のやり取りをすべて渡す（F）",
        "利用者の指示・訂正\nシステムが示した案\n比較時点までのやり取りを渡す\n\n古い発言『普段は3〜4mが好き』も\n会話の文章としてLLMに見せる。",
        fc="#E6EEF7", ec=COL["F"], lw=2, title_size=11, body_size=11.2)
    box(ax, 5.55, y, w, h, "最近のやり取りだけ渡す（R）",
        "今の依頼のやり取り\n直前に終わった依頼のやり取り\n\nそれより前の好みの発言は渡さない。\n\n今回の比較では4メッセージ。",
        fc="#FBF0E5", ec=COL["R"], lw=2, title_size=11, body_size=11.2)
    box(ax, 10.9, y, w, h, "最近のやり取り＋好みの記録（C）",
        "Rと同じ最近のやり取り\n＋ 保存した好みの記録\n\n・距離：3〜4m\n・対象：どのベンチも\n・期間：普段の好み",
        fc="#E3F1EA", ec=COL["C"], lw=2, title_size=11, body_size=11.2)
    box(ax, 0.2, 0.95, 15.6, 1.45, "3方式で共通：今の依頼 ＋ 現在の配置 ＋ 同じ移動候補",
        "同じLLMが、計算済みの候補一覧から次の配置を1つ選ぶ。座標を自由に生成する比較ではない。",
        fc="white", ec=INK, lw=2, title_size=12.5, body_size=11.6)
    for x in (2.65, 8.0, 13.35):
        arrow(ax, x, y, x, 2.4, lw=1.8)
    ax.text(0.2, 0.37, "『すべて』は比較時点までの記録（上限80メッセージ）。Cでも元の会話記録は保存し、今回LLMへ渡す情報を短くする。",
            fontsize=10.3, color=SOFT, va="center")
    save(fig, "fig11_comparison_inputs", {
        "source": "python-backend/plaza_backend/nextver/compress.py（windowed_common・condition_input）、compress_v2.build_memory、selector.build_user",
        "kind": "説明用の模式図。会話例・好みの値は説明用で、実測の送信本文や実験結果ではない。",
        "common": ["現在要求", "現在の配置", "共通の移動候補", "同じ候補選択LLM"],
        "conditions": {"F": "比較時点までの過去のやり取りと提示案", "R": "現在要求の系列と直前の完了系列のやり取り・対応する提示案", "C": "Rと同じ入力と、今回に関係する好み・適用条件の記録"},
    })


if __name__ == "__main__":
    for f in (fig01, fig02, fig03, fig04, fig05, fig06, fig07, fig08, fig09, fig10, fig11):
        f()
        print("ok", f.__name__)
