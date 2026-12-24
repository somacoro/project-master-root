"""pw-dev-v28 V28-7（図）: 保存した公開の配置図と独立評価だけから、同じ視点・同じ縮尺の配置図と、項目別の変化の表の図を作る。送信しない。

  layouts_<組>.png     … 組ごとに、初期配置・FH の最終有効案・B の最終有効案（同じ公開配置図の様式・同じ縮小率）
  sequence_<対話>.png  … 対話ごとに、提示した全ての案を順に並べる
  opening_items.png    … 共通の初発の項目ごとの、初期配置から最終有効案への変化（人物・方式別）
図に、私的資料・内部の採点・本人役の図は載せない。題と文字は公開の発話と公開の変更点だけから作る。
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v28 as M  # noqa: E402
import spatial_step2_pw_v28_real as RE  # noqa: E402
import spatial_step2_pw_v28_sim as SM  # noqa: E402

sys.argv = _ARGV
V = M.V
FIG = M.RUN28 / "figures"
MARK = {"改善": ("●", "#1b7837"), "維持（成り立ったまま）": ("○", "#1b7837"), "維持（未達のまま）": ("–", "#777777"), "悪化": ("▲", "#b2182b"), "測定不能": ("?", "#777777"), "未確定": ("?", "#777777"), "欠測": ("×", "#777777"), "非該当": ("・", "#777777")}
END = {"all_explicit_accept": "双方の明示の受容", "consecutive_no_layout_attempts": "配置なし 2 回", "max_proposals_after_final_reaction": "最大 10 試行"}


def plt_():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager as FM
    names = {f.name for f in FM.fontManager.ttflist}
    plt.rcParams["font.family"] = next((n for n in ("Hiragino Sans", "Hiragino Maru Gothic Pro", "Noto Sans CJK JP", "IPAexGothic") if n in names), "sans-serif")
    return plt


def img_of(run_dir, d, m, pid, st):
    if pid == "P000":
        return next((Path(run_dir) / "images" / d / "shown_initial").rglob("P000_*.png"), None) or next((Path(run_dir) / "images").rglob("P000_*.png"), None)
    p = next((x for x in st["proposals"] if x["proposal_id"] == pid), {})
    return Path(run_dir) / p["image"]["path"] if p.get("image") else None


def change_text(p):
    c = p.get("ops_text") or p.get("public_changes") or ""
    return c if isinstance(c, str) else "／".join(map(str, c))


def wrap(s, n):
    return "\n".join(s[i:i + n] for i in range(0, len(s), n))


def panels(plt, items, cols, title, out, w=4.2, h=4.9, fs=9):
    rows = -(-len(items) // cols)
    fig, ax = plt.subplots(rows, cols, figsize=(w * cols, h * rows), squeeze=False)
    for x in ax.flat:
        x.axis("off")
    for x, (t, p) in zip(ax.flat, items):
        x.set_title(t, fontsize=fs, loc="left")
        if p is None:
            x.text(0.5, 0.5, "配置なし", ha="center", va="center", fontsize=12, color="#555555", transform=x.transAxes)
        else:
            x.imshow(plt.imread(p))
    fig.suptitle(title, fontsize=fs + 2, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return {"path": M.rel_root(out), "n_panels": len(items)}


def name_new(p):
    """既にある図は上書きしない。"""
    n, q = 1, p
    while q.exists():
        n, q = n + 1, p.with_name(f"{p.stem}.rerun{n}{p.suffix}")
    return q


def make(unit, ev, out_dir):
    plt, d0, plan, log = plt_(), RE.real_dir(unit), RE.PLANS[unit], []
    for d, ms in plan:
        items = []
        for m in ("FH", "B"):
            if m not in ms:
                continue
            st, x = SM.state_of(d0, d, m), ev["dialogues"][f"{d}|{m}"]
            if not items and st is not None:
                items.append(("初期配置（P000）", img_of(d0, d, m, "P000", st)))
            if st is None:
                items.append((f"{m}: 未実行", None))
                continue
            f, why = x["final_presented_valid"], END.get((x["terminated"] or {}).get("reason"), "技術的に未完了")
            items.append((f"{m}: 最終の有効案 {f or 'なし'}（{x['n_attempts']} 試行・{why}）" + ("" if x["status"] == "技術的に完遂" else "\n途中の観測"), img_of(d0, d, m, f, st) if f else None))
        g = SM.SCENES[d.split("_")[0]]
        log.append(panels(plt, items, len(items), f"{d}: 境南 {g[0]} 班（X）× {g[1]} 班（Y）", name_new(out_dir / f"layouts_{d}.png")))
        for m in ms:
            st = SM.state_of(d0, d, m)
            if st is None:
                continue
            its = [("P000 初期配置", img_of(d0, d, m, "P000", st))]
            for a in st["attempt_log"]:
                p = next((q for q in st["proposals"] if q["proposal_id"] == a["proposal_id"]), {})
                its.append((f"{a['proposal_id']} {a['class']}（基準 {a['base']}）\n{wrap(change_text(p), 26)[:80]}", img_of(d0, d, m, a["proposal_id"], st)))
            log.append(panels(plt, its, 4, f"{d}・{m}: 提示した案の順", name_new(out_dir / f"sequence_{d}_{m}.png"), fs=8))
    return log


def items_fig(ev, plan, out):
    """初発の項目 × 方式の変化。行 = 項目、列 = FH・B。印と文字の両方で示す。"""
    plt = plt_()
    rows = ev["opening_wishes"]
    ds = [d for d, _ in plan]
    keys = {d: [(p, i) for p in SM.PERSONS for i in dict.fromkeys(r["id"] for r in rows if r["dialogue"].startswith(d + "|") and r["person"] == p)] for d in ds}
    n = max(1, max(len(v) for v in keys.values()))
    fig, ax = plt.subplots(1, len(ds), figsize=(5.0 * len(ds), 0.42 * n + 1.9), squeeze=False)
    for x, d in zip(ax[0], ds):
        ms = [m for m in ("FH", "B") if any(r["dialogue"] == f"{d}|{m}" for r in rows)]
        x.set_xlim(-0.6, len(ms) - 0.4)
        x.set_ylim(n - 0.4, -1.0)
        for s in x.spines.values():
            s.set_visible(False)
        x.set_xticks(range(len(ms)), ms, fontsize=10)
        x.xaxis.tick_top()
        x.tick_params(length=0)
        lab = []
        for j, (p, i) in enumerate(keys[d]):
            rs = {r["dialogue"].split("|")[1]: r for r in rows if r["dialogue"].startswith(d + "|") and r["id"] == i}
            r0 = next(iter(rs.values()))
            lab.append(f"{p}  {r0['label']}" + (f"（{r0['scope']}）" if r0.get("scope") else ""))
            for k, m in enumerate(ms):
                if m in rs:
                    g, c = MARK[rs[m]["change"]]
                    x.text(k, j, g, ha="center", va="center", fontsize=13, color=c)
        x.set_yticks(range(len(lab)), lab, fontsize=8.5)
        x.set_title(d, fontsize=10, loc="left", pad=22)
    note = "● 求めた向きに変化　○ 成り立ったまま　– 未達のまま　▲ 反対の向きに変化　? 測定不能・未確定　× 欠測　・ 非該当"
    note = note.replace("　▲", "\n▲") if len(ds) == 1 else note
    fig.text(0.01, 0.01, note, fontsize=9, color="#333333")
    fig.tight_layout(rect=(0, 0.1 if "\n" in note else 0.05, 1, 1))
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=130)
    plt.close(fig)
    return {"path": M.rel_root(out), "n_items": sum(len(v) for v in keys.values())}


def cmd_figures(a):
    unit = a.unit or "main"
    ev = V.load(M.latest(M.RUN28 / ("v7/main_eval.json" if unit == "main" else "v5/pilot_eval.json")))
    sub = FIG / unit
    log = make(unit, ev, sub)
    log.append(items_fig(ev, RE.PLANS[unit], name_new(sub / "opening_items.png")))
    p = name_new(sub / "figures_index.json")
    M.check_normal(json.dumps(log, ensure_ascii=False), "figures_index", p.name)
    V.jdump(p, {"at": M.now(), "unit": unit, "figures": log, "source": "公開の配置図（実行の保存先の images）と、独立評価の表。私的資料・内部の採点は載せない"})
    print(json.dumps(log, ensure_ascii=False)[:2500])


COMMANDS = {"figures": cmd_figures}
