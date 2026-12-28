"""pw-dev-v29 の図。保存した公開の配置図・公開の発話と反応・quick 評価の量だけから作る。私的な順位・評価側の判定・内部の採点は載せない。送信しない。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_figs.py <実行の保存先> <対話> <出力先>
  sequence_<対話>.png   … 初期配置と、提示した全ての案（同じ視点・同じ縮尺）。見出しに変更点と、その案への反応
  quantities_<対話>.png … 案ごとの主な物理量（量ごとに 1 枚。単位が違うものを重ねない）
"""
import json
import os
import re
import sys
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import spatial_step2_pw_v29_lib as M  # noqa: E402
import spatial_step2_pw_v29_sim as SM  # noqa: E402

sys.argv = _A
END = {"all_explicit_accept": "双方の明示の受容で終了", "consecutive_no_layout_attempts": "配置なし 2 回で終了", "max_proposals_after_final_reaction": "最大の 6 案の後、最終の反応を取って終了"}
RX = {"accept": "受容", "conditional_accept": "条件つき受容", "request_change": "変更を要求", "hold": "保留", None: "反応なし"}
QTY = [("lawn_area|中央", "中央の芝生（㎡）"), ("surf_paved|中央", "中央の舗装（細い通路も含む、㎡）"), ("planted_trees|西", "西側の新しい木（本）"), ("seats|None", "ベンチ（全体、台）"), ("table_count|None", "机（台）"), ("seats_near_any_tree|None", "木の近くのベンチ（台）")]
INK, SUB, GRID, C1 = "#191919", "#666666", "#e3e3e3", "#257de0"


def plt_():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager as FM
    names = {f.name for f in FM.fontManager.ttflist}
    plt.rcParams["font.family"] = next((n for n in ("Hiragino Sans", "Hiragino Maru Gothic Pro", "Noto Sans CJK JP") if n in names), "sans-serif")
    return plt


def free(p):
    n, q = 0, p
    while q.exists():
        n += 1
        q = p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
    return q


def ja(c):
    """変更点の記号（公開の変更点の文）を、読める言葉にする。読み替えられないものは元のまま。"""
    out = []
    for x in [y for y in c.split("、") if y]:
        m = re.match(r"([+\-−])?(R_lawn_c|R_pave|ntree|table|bench|roof|stage|tree)", x)
        if m and m.group(2) == "R_lawn_c":
            out.append("中央の芝生をなくす" if re.search(r"→(none|なし|-)$", x) else "中央の芝生の形を変える")
        elif m and m.group(2) == "R_pave":
            out.append("舗装をなくす" if re.search(r"→(none|なし|-)$", x) else "舗装の形を変える")
        elif m and m.group(1):
            out.append({"ntree": "新しい木", "table": "机", "bench": "ベンチ", "roof": "屋根", "stage": "ステージ", "tree": "既存の木"}[m.group(2)] + ("を追加" if m.group(1) == "+" else "を撤去"))
        elif m and "→" in x:
            out.append({"ntree": "新しい木", "table": "机", "bench": "ベンチ", "roof": "屋根", "stage": "ステージ", "tree": "既存の木"}[m.group(2)] + "を移す")
        else:
            out.append(x)
    return "、".join(f"{k}{'' if out.count(k) == 1 else ' ×' + str(out.count(k))}" for k in dict.fromkeys(out))


def wrap(s, n):
    return "\n".join(s[i:i + n] for i in range(0, len(s), n))


def main(run_dir, d, out):
    run_dir, out = Path(run_dir), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    plt, st = plt_(), SM.state_of(run_dir, d, "B")
    g = SM.S28.SCENES[d.split("_")[0]]
    title = f"境南 {g[0]} 班（X）× {g[1]} 班（Y）　改善版 B の短い自然対話　— {END.get((st['terminated'] or {}).get('reason'), '技術的に未完了')}"
    items = [("初期配置", next((run_dir / "images").rglob("P000_*.png")))]
    for p in st["proposals"]:
        c = p.get("ops_text") or p.get("public_changes") or ""
        c = c if isinstance(c, str) else "／".join(map(str, c))
        r = {u["person"]: RX.get(u.get("reaction_choice"), u.get("reaction_choice")) for u in st["utterances"] if u.get("about") == p["proposal_id"] and u.get("reaction_to") == p["proposal_id"]}
        items.append((f"第 {int(p['proposal_id'][1:])} 案　{wrap(ja(c), 30)[:95]}\n反応  X: {r.get('X', '—')}　Y: {r.get('Y', '—')}", run_dir / p["image"]["path"] if p.get("image") else None))
    cols = 4 if len(items) > 4 else len(items)
    rows = -(-len(items) // cols)
    fig, ax = plt.subplots(rows, cols, figsize=(4.3 * cols, 5.0 * rows), squeeze=False)
    for x in ax.flat:
        x.axis("off")
    for x, (t, p) in zip(ax.flat, items):
        x.set_title(t, fontsize=8.5, loc="left", color=INK)
        if p is None:
            x.text(.5, .5, "配置なし", ha="center", va="center", fontsize=12, color=SUB, transform=x.transAxes)
        else:
            x.imshow(plt.imread(p))
    fig.suptitle(title, fontsize=11, x=.01, ha="left", color=INK)
    fig.tight_layout(rect=(0, 0, 1, .96))
    a = free(out / f"sequence_{d}.png")
    fig.savefig(a, dpi=130)
    plt.close(fig)
    q = json.loads(M.latest(M.eval_dir(run_dir) / f"quick_{d}.json").read_text(encoding="utf-8"))["facts25"]
    ids = list(q)
    use = [(k, n) for k, n in QTY if any(q[i].get(k) is not None for i in ids)]
    fig, ax = plt.subplots(2, 3, figsize=(10, 5.4), squeeze=False)
    for x in ax.flat[len(use):]:
        x.axis("off")
    for x, (k, n) in zip(ax.flat, use):
        v = [float(q[i].get(k) or 0) for i in ids]
        xs = [int(i[1:]) for i in ids]
        x.plot(xs, v, color=C1, lw=2, marker="o", ms=7, mec="white", mew=1.5, clip_on=False, zorder=3)
        x.set_title(n, fontsize=10, loc="left", color=INK)
        x.set_ylim(0, max(max(v) * 1.18, 1))
        x.set_xticks(xs, ["初期" if i == 0 else str(i) for i in xs])
        x.yaxis.set_major_locator(plt.MaxNLocator(nbins=5, integer=True))
        x.tick_params(colors=SUB, labelsize=8, length=0)
        x.grid(axis="y", color=GRID, lw=.8)
        x.spines[["top", "right", "left"]].set_visible(False)
        x.spines["bottom"].set_color("#bbbbbb")
        for i in sorted({0, len(v) - 1}):
            x.annotate(f"{v[i]:g}", (xs[i], v[i]), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=8, color=INK)
        x.set_xlabel("案の番号", fontsize=8, color=SUB)
    fig.suptitle(f"案ごとの主な物理量（境南 {g[0]} 班 × {g[1]} 班）", fontsize=11, x=.01, ha="left", color=INK)
    fig.tight_layout(rect=(0, 0, 1, .95))
    b = free(out / f"quantities_{d}.png")
    fig.savefig(b, dpi=150)
    plt.close(fig)
    print(json.dumps({"figures": [str(a), str(b)]}, ensure_ascii=False))


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) != 3:
        raise SystemExit(__doc__)
    main(*a)
