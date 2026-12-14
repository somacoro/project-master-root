"""pw-dev-v0 の集計・図表と、固定後に追加した探索的分析（事前固定の対象外）。実API・実LLMは使わない。

  python analysis/spatial_step2_pw_report.py
入力: runs/pw-confirm-20261214a（確認例の保存結果）。確認例の本体（spatial_step2_pw.py）は変更せず、関数を読み込んで決定的に再計算する。
出力: report/tables.md・report/aggregate.json・report/figures/*.png、runs/pw-explore-20261214a/（探索的: 複数ラウンドの連鎖、本人だけの順位）。
"""
import copy
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ.setdefault("PLAZA_API_DISABLED", "1")

import spatial_step2_pw as PW  # noqa: E402
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w import scenes_pw as SP  # noqa: E402
from plaza_backend.consensus_w import select as SL  # noqa: E402
from plaza_backend.consensus_w import weights as WT  # noqa: E402

OUT = PW.OUT
RUN = OUT / "runs" / PW.CONFIRM_RUN
EXP = OUT / "runs" / "pw-explore-20261214a"
REP = OUT / "report"
FIG = REP / "figures"
SCENES = [SP.sk_center_coexist, SP.sk_center_limited, SP.sk_split_path]
SNAME = {"sk_center_coexist": "中央・両立しうる", "sk_center_limited": "中央・狭い", "sk_split_path": "東西二広場・中央通路"}
COND3 = ("V1_no_priority", "V2_lawn_first", "V3_seats_first")
C = {"blue": "#257de0", "orange": "#f47230", "aqua": "#00b894", "yellow": "#f2a600", "magenta": "#ee7fac", "green": "#008a17",
     "violet": "#6a4ce2", "text": "#191919", "text2": "#666666", "grid": "#e6e6e6"}


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def kendall(order_a, order_b):
    pos = {c: i for i, c in enumerate(order_b)}
    n, disc = len(order_a), 0
    for i in range(n):
        for j in range(i + 1, n):
            if pos[order_a[i]] > pos[order_a[j]]:
                disc += 1
    tot = n * (n - 1) // 2
    return {"n": n, "discordant_pairs": disc, "tau": round(1 - 2 * disc / tot, 6) if tot else 1.0}


# ==================================================================================== 決定的な再計算（順位の全体・P001 の差・本人だけの順位）
def recompute():
    out = {}
    cache = {}
    for fn in SCENES:
        scene, summ, c1, c2, P1, store, ev = PW.ab_scene(fn, RUN, save=False, cand_cache=cache)
        saved = load(RUN / "support" / scene.id / "ab_trace.json")
        pmA0, pmB0 = PW.support_person_models(store, "A"), PW.support_person_models(store, "B")
        sA0, sB0 = SL.score(ev, c1, pmA0), SL.score(ev, c1, pmB0)
        tA = {r["cand_id"]: r["total"] for r in sA0["rows"]}
        tB = {r["cand_id"]: r["total"] for r in sB0["rows"]}
        rawA = {r["cand_id"]: r["F"] for r in sA0["rows"]}
        p001 = {"max_abs_total_diff": max(abs(tA[k] - tB[k]) for k in tA), "chosen_A": sA0["chosen"], "chosen_B": sB0["chosen"],
                "order_identical": [r["cand_id"] for r in sA0["rows"]] == [r["cand_id"] for r in sB0["rows"]],
                "G3_expected_vs_equal": {"B": pmB0["G3"]["weights"], "A": pmA0["G3"]["weights"]}}
        per = {}
        for cond in PW.CONDITIONS:
            st = copy.deepcopy(store)
            PW.run_utterance(st, PW.EV.Extractor(list(scene.initial_state().regions.values())), "G4", f"G4-r1-{cond}",
                             PW.CONDITIONS[cond]["text"], "P001")
            pmA, pmB = PW.support_person_models(st, "A"), PW.support_person_models(st, "B")
            scA, scB = SL.score(ev, c2, pmA), SL.score(ev, c2, pmB)
            oA, oB = [r["cand_id"] for r in scA["rows"]], [r["cand_id"] for r in scB["rows"]]
            g4A = SL.score(ev, c2, {"G4": pmA["G4"]})
            g4B = SL.score(ev, c2, {"G4": pmB["G4"]})
            chA, chB = PW.cand_by_id(c2, g4A["chosen"]), PW.cand_by_id(c2, g4B["chosen"])
            per[cond] = {"chosen_matches_saved": scA["chosen"] == saved["conditions"][cond]["chosen"]["A"] and
                                                  scB["chosen"] == saved["conditions"][cond]["chosen"]["B"],
                         "kendall_A_vs_B": kendall(oA, oB),
                         "top5_A": oA[:5], "top5_B": oB[:5],
                         "G4_only": {"A": {"cand": g4A["chosen"], "ops": PW.ops_text(chA["ops"]),
                                           "lawn": chA["features"]["lawn_area"], "seats": chA["features"]["seats"]},
                                     "B": {"cand": g4B["chosen"], "ops": PW.ops_text(chB["ops"]),
                                           "lawn": chB["features"]["lawn_area"], "seats": chB["features"]["seats"]},
                                     "kendall_A_vs_B": kendall([r["cand_id"] for r in g4A["rows"]], [r["cand_id"] for r in g4B["rows"]])}}
        out[scene.id] = {"P001": p001, "conditions": per, "n_P002_candidates": len(c2)}
    return out, cache


# ==================================================================================== 探索的: 複数ラウンドの連鎖（事前固定の対象外）
def explore_chains(cache, rounds=5):
    res = {}
    gen_cache = {}
    for fn in SCENES:
        scene, summ, c1, c2, P1, store, ev = PW.ab_scene(fn, RUN, save=False, cand_cache=cache)
        X = PW.EV.Extractor(list(scene.initial_state().regions.values()))
        res[scene.id] = {}
        for cond in COND3:
            st = copy.deepcopy(store)
            PW.run_utterance(st, X, "G4", f"G4-r1-{cond}", PW.CONDITIONS[cond]["text"], "P001")
            chains = {}
            for m in ("A", "B"):
                pm = PW.support_person_models(st, m)
                state, rows = P1, [{"proposal": "P001", "features": {k: summ["P001"]["features"][k] for k in ("lawn_area", "seats", "event_area", "rest_seats", "bench_count")},
                                     "ops": summ["P001"]["ops_text"], "key": CA.physical_key(P1)}]
                for r in range(2, rounds + 1):
                    k = (scene.id, CA.physical_key(state))
                    if k not in gen_cache:
                        gen_cache[k] = CA.generate(scene, state, f"P{r - 1:03d}", f"X{r}_")
                    cands, meta = gen_cache[k]
                    sc = SL.score(ev, cands, pm)
                    ch = PW.cand_by_id(cands, sc["chosen"])
                    state, _ = SW.apply_edits(scene, state, ch["ops"])
                    f = scene.features(state)
                    rows.append({"proposal": f"P{r:03d}", "ops": PW.ops_text(ch["ops"]), "n_candidates": meta["n_candidates"],
                                 "features": {kk: f[kk] for kk in ("lawn_area", "seats", "event_area", "rest_seats", "bench_count")},
                                 "U": sc["rows"][0]["per_person"] and {p: v["U"] for p, v in sc["rows"][0]["per_person"].items()},
                                 "key": CA.physical_key(state)})
                chains[m] = rows
            div = next((a["proposal"] for a, b in zip(chains["A"], chains["B"]) if a["key"] != b["key"]), None)
            res[scene.id][cond] = {"chains": chains, "first_divergence": div,
                                   "wB_G4": st.expected_weights("G4")}
    EXP.mkdir(parents=True, exist_ok=True)
    (EXP / "chains.json").write_text(json.dumps({"status": "exploratory (not pre-registered; added after seeing confirmation results)",
                                                 "rule": "same generator and selection as confirmation; G4's round-1 utterance persists; no new utterances; "
                                                         "chains A and B are generated separately from their own previous proposals",
                                                 "results": res}, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def explore_saturated_sweep(cache, ex):
    """探索的: 置き場が埋まった時点（A の系列で編集なしが続いた最初の案）から次案の候補を作り、G4 の重みを掃引する。
    人物間集計（G3＋G4）と G4 だけの選択を並べる。事前固定の対象外。"""
    out = {}
    for fn in SCENES:
        scene, summ, c1, c2, P1, store, ev = PW.ab_scene(fn, RUN, save=False, cand_cache=cache)
        rows = ex[scene.id]["V1_no_priority"]["chains"]["A"]
        k = next((i for i in range(1, len(rows)) if rows[i]["ops"] == "編集なし"), len(rows) - 1)
        base_pid = rows[k]["proposal"]
        state = P1
        # 系列を再現して状態を得る
        st_ = copy.deepcopy(store)
        PW.run_utterance(st_, PW.EV.Extractor(list(scene.initial_state().regions.values())), "G4", "G4-r1-V1", PW.CONDITIONS["V1_no_priority"]["text"], "P001")
        pm = PW.support_person_models(st_, "A")
        for r in range(2, k + 2):
            cands, _ = CA.generate(scene, state, f"P{r - 1:03d}", f"Y{r}_")
            ch = PW.cand_by_id(cands, SL.score(ev, cands, pm)["chosen"])
            state, _ = SW.apply_edits(scene, state, ch["ops"])
        cands, meta = CA.generate(scene, state, base_pid, "Z_")
        pts = []
        for i in range(1, 20):
            wl = round(i * 0.05, 2)
            pm2 = copy.deepcopy(pm)
            pm2["G4"]["weights"] = {"lawn_area": wl, "seats": round(1 - wl, 10)}
            both = PW.cand_by_id(cands, SL.score(ev, cands, pm2)["chosen"])
            solo = PW.cand_by_id(cands, SL.score(ev, cands, {"G4": pm2["G4"]})["chosen"])
            pts.append({"w_lawn": wl, "shared": {"ops": PW.ops_text(both["ops"]), "lawn": both["features"]["lawn_area"], "seats": both["features"]["seats"],
                                                 "event": both["features"]["event_area"]},
                        "G4_only": {"ops": PW.ops_text(solo["ops"]), "lawn": solo["features"]["lawn_area"], "seats": solo["features"]["seats"]}})
        f = scene.features(state)
        out[scene.id] = {"base": base_pid, "base_features": {kk: f[kk] for kk in ("lawn_area", "seats", "bench_count", "event_area")},
                         "n_candidates": meta["n_candidates"], "points": pts}
    (EXP / "saturated_sweep.json").write_text(json.dumps({"status": "exploratory (not pre-registered)", "results": out}, ensure_ascii=False, indent=1),
                                              encoding="utf-8")
    return out


# ==================================================================================== 図
def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for f in font_manager.findSystemFonts():
        if "ヒラギノ角ゴシック W3" in f or "Hiragino" in f and "W3" in f:
            font_manager.fontManager.addfont(f)
    plt.rcParams.update({"font.family": ["Hiragino Sans", "Hiragino Kaku Gothic ProN", "sans-serif"], "font.size": 9,
                         "axes.edgecolor": "#bbbbbb", "axes.labelcolor": C["text"], "xtick.color": C["text2"], "ytick.color": C["text2"],
                         "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": C["grid"],
                         "grid.linewidth": 0.6, "axes.axisbelow": True})
    return plt


def draw_state(ax, scene, state, title, show_variants=True):
    from matplotlib.patches import Circle, Polygon, Rectangle
    W, H = scene.W, scene.H
    ax.add_patch(Rectangle((0, 0), W, H, facecolor="#f6f6f6", edgecolor="#999999", lw=0.8))
    for r in sorted(state.regions.values(), key=lambda r: {"paving": 0, "planting": 1, "path": 2, "lawn": 3}.get(r["use"], 4)):
        poly = SW.shape_poly(r["shape"])
        fc = {"paving": "#f6f6f6", "planting": "#dfeedd", "path": "#dcdcdc", "lawn": "#bfe6d6"}.get(r["use"], "#ffffff")
        if r["use"] != "paving":
            ax.add_patch(Polygon(poly, closed=True, facecolor=fc, edgecolor="#8fbfa9" if r["use"] == "lawn" else "#bbbbbb", lw=0.8))
        if show_variants and r.get("variants"):
            for v, shp in r["variants"].items():
                if v != r.get("variant"):
                    ax.add_patch(Polygon(SW.shape_poly(shp), closed=True, fill=False, edgecolor="#8fbfa9", lw=0.6, ls=(0, (2, 2))))
    for s in scene.spec["slots"]:
        ax.plot(s["x"], s["z"], marker="x", color="#aaaaaa", ms=4, mew=0.8)
    chk = scene.object_checks(state)
    for o in state.objects.values():
        p, c = SW.object_poly(o)
        if c:
            ax.add_patch(Circle((c[0], c[1]), c[2], facecolor=C["green"], edgecolor="white", lw=0.6))
        else:
            ok = chk.get(o["id"], {}).get("available", True)
            ax.add_patch(Polygon(p, closed=True, facecolor="#444444" if ok else "white", edgecolor="#444444" if ok else C["orange"],
                                 lw=1.0, hatch=None if ok else "////"))
            fx, fz = __import__("plaza_backend.spatial.geom", fromlist=["front_vec"]).front_vec(o["yaw_deg"])
            ax.plot([o["x"], o["x"] + 0.9 * fx], [o["z"], o["z"] + 0.9 * fz], color="#444444" if ok else C["orange"], lw=0.8)
    f = scene.features(state)
    ax.set_title(title, fontsize=8.5, loc="left", color=C["text"])
    ax.text(0, -0.08 * H, f"芝生(連結) {f['lawn_area']:.0f}m²・座席 {f['seats']}（{f['bench_count']}台）・イベント {f['event_area']:.0f}m²・木の近く {f['rest_seats']}席",
            fontsize=7, color=C["text2"], va="top")
    ax.set_xlim(-0.5, W + 0.5)
    ax.set_ylim(-0.5, H + 0.5)
    ax.set_aspect("equal")
    ax.grid(False)
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)


def fig_scenes(plt):
    fig, axes = plt.subplots(3, 3, figsize=(12, 10.8), gridspec_kw={"hspace": 0.45})
    for i, fn in enumerate(SCENES):
        scene = SW.Scene(fn())
        tr = load(RUN / "support" / scene.id / "ab_trace.json")
        S0 = scene.initial_state()
        P1, _ = SW.apply_edits(scene, S0, tr["P001"]["ops"])
        c2 = load(RUN / "support" / scene.id / "candidates_P002.json")["candidates"]
        chB = next(c for c in c2 if c["cand_id"] == tr["conditions"]["V2_lawn_first"]["chosen"]["B"])
        P2 = SW.State.from_json(chB["state"])
        draw_state(axes[i][0], scene, S0, f"{SNAME[scene.id]}\nP000 公開初期配置")
        draw_state(axes[i][1], scene, P1, f"P001 システムの初案\n{tr['P001']['ops_text']}")
        draw_state(axes[i][2], scene, P2, f"P002（A・B とも全5条件で同じ）\n{PW.ops_text(chB['ops'])}")
    fig.suptitle("確認例の3場面（研究者が作った模式。実寸・班の画像ではない）　緑の円=木・黒い矩形=ベンチ（線=正面）・"
                 "白斜線=芝生上などで利用不可・×=ベンチの置き場・点線=芝生の形の候補", fontsize=9, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(FIG / "f1_scenes_p000_p001_p002.png", dpi=160)
    plt.close(fig)


def fig_posterior(plt):
    items = ["lawn_area", "seats"]
    H = WT.grid_hypotheses(items, 0.1)
    xs = [h["lawn_area"] for h in H]
    post = {"事前（等重み A と同じ期待値）": WT.posterior(items, [], WT.DEFAULTS),
            "②「座席を増やすことより芝生を…重視」の後": WT.posterior(items, [{"ev_id": "e", "preferred": "lawn_area", "over": "seats"}], WT.DEFAULTS),
            "③「芝生を広くすることより座席を…重視」の後": WT.posterior(items, [{"ev_id": "e", "preferred": "seats", "over": "lawn_area"}], WT.DEFAULTS)}
    rank = {"②（小西 式9の順位仮説）": WT.posterior(items, [{"ev_id": "e", "preferred": "lawn_area", "over": "seats"}],
                                              dict(WT.DEFAULTS, hypothesis_space="rank"))}
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.0), sharey=True)
    cols = [C["text2"], C["blue"], C["orange"]]
    for ax, (lab, p), col in zip(axes, post.items(), cols):
        ax.bar(xs, p["post"], width=0.07, color=col)
        e = p["expected"]["lawn_area"]
        ax.axvline(e, color=C["text"], lw=1.0, ls=(0, (3, 2)))
        ax.text(e + 0.02, max(p["post"]) * 1.02, f"期待重み 芝生 {e:.3f}", fontsize=8, color=C["text"])
        ax.set_title(lab, fontsize=8.5, loc="left")
        ax.set_xlabel("仮説 h の芝生の重み w_芝生（座席 = 1 − w_芝生）")
        ax.set_xticks([0.1, 0.3, 0.5, 0.7, 0.9])
    axes[0].set_ylabel("確率 q(h)")
    r = rank["②（小西 式9の順位仮説）"]
    axes[1].text(0.02, max(post["②「座席を増やすことより芝生を…重視」の後"]["post"]) * 0.88,
                 f"順位仮説（2個: 2/3・1/3）なら期待重み {r['expected']['lawn_area']:.3f}", fontsize=7.5, color=C["text2"])
    fig.suptitle("人物内の重み仮説（単体格子 step 0.1、9個）と1回の論点比較による更新（小西 表5の尤度 w_C/(w_C+w_D)）。1発話で重みは確定しない",
                 fontsize=9, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(FIG / "f2_posterior_grid.png", dpi=160)
    plt.close(fig)


def fig_sweep(plt):
    c3 = load(RUN / "checks" / "c3_sensitivity.json")["w_sweep"]
    fig, axes = plt.subplots(2, 3, figsize=(11.5, 5.2), sharex=True)
    for j, sid in enumerate(SNAME):
        pts = c3[sid]["points"]
        x = [p["w_lawn"] for p in pts]
        for i, (key, lab, col) in enumerate((("lawn_area", "選ばれた次案の芝生（連結）m²", C["aqua"]), ("seats", "選ばれた次案の座席数", C["blue"]))):
            ax = axes[i][j]
            ax.step(x, [p[key] for p in pts], where="mid", color=col, lw=2)
            ax.plot(x, [p[key] for p in pts], "o", color=col, ms=3.5)
            for w, lb in ((0.5, "A 等重み"), (0.6333, "B ②"), (0.3667, "B ③")):
                ax.axvline(w, color=C["text2"], lw=0.8, ls=(0, (3, 2)))
                if i == 0:
                    ax.text(w, ax.get_ylim()[1], lb, fontsize=7, color=C["text2"], ha="center", va="bottom")
            ax.set_ylabel(lab, fontsize=8)
            if i == 0:
                ax.set_title(SNAME[sid], fontsize=9, loc="left", pad=14)
            if i == 1:
                ax.set_xlabel("G4 の芝生の重み（G3 は等重みに固定）")
    fig.suptitle("P002 の共通候補から選ばれる案と G4 の重み（掃引）。中央の2場面ではどの重みでも同じ案、東西二広場では w_芝生 ≥ 0.85 で切り替わる",
                 fontsize=9, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIG / "f3_weight_sweep.png", dpi=160)
    plt.close(fig)


def fig_sequence(plt):
    c5 = load(RUN / "checks" / "c5_sequence.json")
    rows = c5["rows"]
    items = [("lawn_area", "芝生", C["aqua"]), ("seats", "座席", C["blue"]), ("event_area", "イベント", C["yellow"])]
    fig, ax = plt.subplots(figsize=(12, 4.4))
    for i, r in enumerate(rows):
        b = 0
        for k, lab, col in items:
            v = r["expected_after"].get(k, 0.0)
            if v:
                ax.bar(i, v, bottom=b, color=col, width=0.62, edgecolor="white", lw=1.5)
                if v >= 0.12:
                    ax.text(i, b + v / 2, f"{v:.2f}", ha="center", va="center", fontsize=7, color="white")
                b += v
        causes = [x["cause"] for x in r["weight_log"]]
        short = {"wishset_reinit": "集合の変化", "priority_update": "優先度で更新", "priority_change": "優先度の変更",
                 "repeat_not_counted": "反復(数えない)", "no_weight_change": "重み不変", "contradiction_kept": "矛盾"}
        ax.text(i, 1.03, "・".join(sorted({short.get(c, c) for c in causes})), ha="center", fontsize=6.5, color=C["text2"], rotation=0)
    ax.set_xticks(range(len(rows)))
    short = {"新しい希望（既知の評価項目）": "新しい希望", "優先度の発話": "優先度", "一回の操作（今回の操作目標）": "操作目標",
             "条件付きの希望": "条件付き", "未対応の新項目": "未対応", "反復": "反復", "優先度の明示的な変更": "優先度の変更",
             "取り下げ": "取り下げ", "対象不明": "対象不明", "案の受容": "受容"}
    newitem = {"s01": "芝生", "s02": "座席", "s04": "イベント", "s10": "イベント"}
    ax.set_xticklabels([f"{r['utterance_id']}\n{short.get(r['intended'], r['intended'])}" + (f"\n（{newitem[r['utterance_id']]}）" if r['utterance_id'] in newitem else "")
                        for r in rows], fontsize=7)
    ax.set_axisbelow(True)
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("G4 の期待重み（有効な希望の項目だけ）")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=c, label=l) for _, l, c in items], loc="upper left", bbox_to_anchor=(1.005, 0.9), fontsize=7.5, frameon=False)
    ax.set_title("増えていく希望（C5）: 追加・変更・取り下げで希望集合が変わると仮説空間を作り直し（集合の変化）、優先度の発話だけが更新する",
                 fontsize=9, loc="left")
    fig.tight_layout()
    fig.savefig(FIG / "f4_sequence_weights.png", dpi=160)
    plt.close(fig)


def fig_heldout(plt):
    s = load(RUN / "evaluator_only" / "summary.json")
    methods = [("A_equal", "A 等重み", C["text2"]), ("B_posterior", "B 事後の期待重み", C["blue"]),
               ("B_rank_konishi", "B' 順位仮説（小西 式9）", C["violet"]), ("ordinal_only", "順序だけ（保留は分母に含め、正解に数えない）", C["orange"])]
    fig, axes = plt.subplots(2, 3, figsize=(11.5, 5.6), sharey=True)
    for j, sid in enumerate(SNAME):
        for i, cond in enumerate(("V2_lawn_first", "V3_seats_first")):
            ax = axes[i][j]
            pts = s[sid]["heldout_summary"][cond]["per_truth"]
            x = [t["true_weights"]["lawn_area"] for t in pts]
            for k, lab, col in methods:
                y = []
                for t in pts:
                    c = t["counts"][k]
                    ev = c["correct"] + c["wrong"] + c["tie"] + c["hold"]
                    y.append(c["correct"] / ev if ev else 0)
                ax.plot(x, y, "-o", color=col, lw=2, ms=4.5, label=lab)
            ax.set_ylim(0.4, 1.02)
            ax.set_xticks(x)
            ys = [[t["counts"][k]["correct"] for t in pts] for k, _, _ in methods]
            if all(y == ys[0] for y in ys):
                ax.text(0.5, 0.55, "4方式が同じ値で重なる", transform=ax.transAxes, ha="center", fontsize=7.5, color=C["text2"])
            ax.set_title(f"{SNAME[sid]}：{PW.CONDITIONS[cond]['label']}", fontsize=8.5, loc="left")
            if j == 0:
                ax.set_ylabel("評価可能な保持ペアでの正解率")
            if i == 1:
                ax.set_xlabel("模擬の真の芝生の重み（評価側だけ）")
    axes[0][0].legend(fontsize=7, frameon=False, loc="lower left")
    fig.suptitle("推定から独立した評価（C4）: 更新に使っていない保持ペア150組で模擬ペルソナの選択を予測。真の満足曲線は飽和型で支援側の線形の s と異なる",
                 fontsize=9, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIG / "f5_heldout_accuracy.png", dpi=160)
    plt.close(fig)


def fig_saturated(plt, sat):
    fig, axes = plt.subplots(2, 3, figsize=(11.5, 5.2), sharex=True)
    for j, sid in enumerate(SNAME):
        pts = sat[sid]["points"]
        x = [p["w_lawn"] for p in pts]
        for i, (key, lab) in enumerate((("lawn", "選ばれた次案の芝生（連結）m²"), ("seats", "選ばれた次案の座席数"))):
            ax = axes[i][j]
            ax.step(x, [p["shared"][key] for p in pts], where="mid", color=C["blue"], lw=2, label="人物間集計（G3＋G4）")
            ax.step(x, [p["G4_only"][key] for p in pts], where="mid", color=C["orange"], lw=2, ls=(0, (4, 2)), label="G4 だけで選ぶ")
            for w, lb in ((0.5, "A"), (0.6333, "B②"), (0.3667, "B③")):
                ax.axvline(w, color=C["text2"], lw=0.8, ls=(0, (3, 2)))
                if i == 0:
                    ax.text(w, ax.get_ylim()[1], lb, fontsize=7, color=C["text2"], ha="center", va="bottom")
            ax.set_ylabel(lab, fontsize=8)
            if i == 0:
                bf = sat[sid]["base_features"]
                ax.set_title(f"{SNAME[sid]}（基準 {sat[sid]['base']}: 芝 {bf['lawn_area']:.0f}・席 {bf['seats']}）", fontsize=8.5, loc="left", pad=14)
            if i == 1:
                ax.set_xlabel("G4 の芝生の重み（G3 は等重み）")
    axes[0][0].legend(fontsize=7, frameon=False, loc="center left")
    fig.suptitle("探索的（固定の対象外）: 置き場が埋まり座席の追加で改善できなくなった時点での G4 の重みの掃引。人物間集計と G4 だけの選択の違い",
                 fontsize=9, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIG / "f6_exploratory_saturated_sweep.png", dpi=160)
    plt.close(fig)


# ==================================================================================== 表
def fmt_w(w):
    return "・".join(f"{ {'lawn_area': '芝生', 'seats': '座席', 'event_area': 'イベント', 'rest_seats': '休む席'}.get(k, k)} {v:.3f}" for k, v in sorted(w.items()))


def tables(rc, ex, sat):
    L = ["# pw-dev-v0 集計表（自動生成: analysis/spatial_step2_pw_report.py）", "",
         f"確認例の実行: `{PW.CONFIRM_RUN}`（固定 `protocol/prereg_pw_confirm.json` と一致を確認してから実行）。探索的な分析（事前固定の対象外）は §T6 に分けて示す。", ""]
    man = load(RUN / "manifest.json")
    L += ["<a id='t0'></a>", "## T0. 確認例の機械的な確認", "", "| 確認 | 結果 |", "|---|---|"]
    for k, v in man["checks"].items():
        L.append(f"| {k} | {json.dumps(v, ensure_ascii=False)} |")
    L += ["", "- `c2_P001_A_equals_B` が中央の2場面で false: P001 の選択は A・B で同じ（"
          + "・".join(f"{SNAME[s]} {rc[s]['P001']['chosen_A']}={rc[s]['P001']['chosen_B']}" for s in rc)
          + "）。総合値の差の最大は " + "・".join(f"{rc[s]['P001']['max_abs_total_diff']:.1e}" for s in rc)
          + "。原因は B の期待重みを小数10桁で丸めて保存している（G3 の 1/3 が 0.3333333333）ため、9桁で丸めた総合値が一部の候補で1単位ずれること。"
            "選択と順序は同じ（順序の一致: " + "・".join(str(rc[s]["P001"]["order_identical"]) for s in rc) + "）。確認の判定式（総合値の完全一致）を固定したまま記録する。", ""]
    # T1 A/B
    L += ["<a id='t1'></a>", "## T1. 固定候補での A（人物内等重み）と B（公開発話で更新した重み）", "",
          "同じ公開履歴（入力段階: G3 3発話・G4「芝生も座れる場所も欲しい」）・同じ P001・同じ P002 候補集合（場面ごとに1回生成、ハッシュ固定）。"
          "1巡目に G4 が下の発話をし、G3 は発話なし。人物間集計は compromise-v1 と同じ（平均＋滑らかな最大、τ=0.05）。", "",
          "| 場面 | 条件（G4 の1巡目の発話） | G4 の重み A | G4 の重み B | 選択 A | 選択 B | 選んだ編集 | 全候補の順位の Kendall τ（A 対 B） | G4 だけで選ぶと A / B |",
          "|---|---|---|---|---|---|---|---|---|"]
    for sid in SNAME:
        tr = load(RUN / "support" / sid / "ab_trace.json")
        for cond, r in tr["conditions"].items():
            k = rc[sid]["conditions"][cond]
            g = k["G4_only"]
            L.append(f"| {SNAME[sid]} | {PW.CONDITIONS[cond]['label']}「{r['text']}」 | {fmt_w(r['weights']['A']['G4'])} | {fmt_w(r['weights']['B']['G4'])} | "
                     f"{r['chosen']['A']} | {r['chosen']['B']} | {r['applied']['B']['ops_text']} | {k['kendall_A_vs_B']['tau']:.3f}（逆転 {k['kendall_A_vs_B']['discordant_pairs']}組/{rc[sid]['n_P002_candidates']}候補） | "
                     f"{g['A']['ops']}（芝 {g['A']['lawn']:.0f}・席 {g['A']['seats']}） / {g['B']['ops']}（芝 {g['B']['lawn']:.0f}・席 {g['B']['seats']}） |")
    L += ["", "選んだ編集を実際の Scene に適用して再計算した値（A・B 同じ案なので1行）:", "",
          "| 場面 | P001 → P002 | 芝生（連結）m² | 座席 | 台数 | イベント m² | 木の近くの席 | G3 の公開希望の項目（イベント・座席・休む席）の維持 | 再計算と保存値の一致 |", "|---|---|---|---|---|---|---|---|---|"]
    for sid in SNAME:
        tr = load(RUN / "support" / sid / "ab_trace.json")
        f1 = tr["P001"]["features"]
        a = tr["conditions"]["V2_lawn_first"]["applied"]["B"]
        f2 = a["features_recomputed"]
        keep = all(f2[k] >= f1[k] for k in ("event_area", "seats", "rest_seats"))
        L.append(f"| {SNAME[sid]} | {tr['P001']['ops_text']} → {a['ops_text']} | {f1['lawn_area']:.1f} → {f2['lawn_area']:.1f} | {f1['seats']} → {f2['seats']} | "
                 f"{f1['bench_count']} → {f2['bench_count']} | {f1['event_area']:.1f} → {f2['event_area']:.1f} | {f1['rest_seats']} → {f2['rest_seats']} | "
                 f"{'維持' if keep else '一部低下'}（イベント {f1['event_area']:.1f}→{f2['event_area']:.1f}） | {a['matches_stored_features']} |")
    L += ["", "条件付き譲歩（V4）の適用範囲: " + "・".join(
        f"{SNAME[s]} {load(RUN / 'support' / s / 'ab_trace.json')['conditions']['V4_concession'].get('concession_scope', {}).get('B', {}).get('status')}" for s in SNAME)
          + "（次案は座席を減らしていないので「少し」の範囲の判定は不要。重みは変えていない）", ""]
    # T2 held-out
    s = load(RUN / "evaluator_only" / "summary.json")
    L += ["<a id='t2'></a>", "## T2. 推定から独立した評価（保持ペア150組/場面、評価側だけの模擬の真の選好）", "",
          "正=正解・誤=誤り・同=同点・保=保留・不=評価不能（|ΔU*|<0.005）。真の満足曲線は飽和型（芝生: 0.8×最大面積で飽和、座席: 15席で飽和）で、支援側の線形の s とは異なる。", "",
          "| 場面 | 条件 | 真の w_芝生 | A 等重み | B 事後 | B' 順位仮説 | 順序だけ | 組の種類（支配・順序で決まる・数値が必要） |", "|---|---|---|---|---|---|---|---|"]

    def cc(c):
        return f"正{c['correct']} 誤{c['wrong']} 同{c['tie']} 保{c['hold']} 不{c['unevaluable']}"
    for sid in SNAME:
        for cond in PW.CONDITIONS:
            h = s[sid]["heldout_summary"][cond]
            for t in h["per_truth"]:
                bt = t["by_type"]
                ty = "・".join(f"{n}" for n in (sum(bt.get(k, {}).get("A_equal", {}).values()) for k in ("dominance", "tradeoff_order_decides", "tradeoff_needs_numbers")))
                L.append(f"| {SNAME[sid]} | {PW.CONDITIONS[cond]['label']} | {t['true_weights']['lawn_area']:.2f} | {cc(t['counts']['A_equal'])} | {cc(t['counts']['B_posterior'])} | "
                         f"{cc(t['counts']['B_rank_konishi'])} | {cc(t['counts']['ordinal_only'])} | {ty} |")
    L += ["", "V4（条件付き譲歩）・V5（受容）・V1（優先度なし）では B の予測が A と全組で一致（"
          + "・".join(f"{SNAME[sid]} " + "/".join(str(s[sid]["heldout_summary"][c]["B_predictions_identical_to_A"]) for c in ("V1_no_priority", "V4_concession", "V5_acceptance")) for sid in SNAME)
          + "）。条件付き譲歩は全域の重みへ一般化されていない。", ""]
    # T3 sensitivity
    c3 = load(RUN / "checks" / "c3_sensitivity.json")
    L += ["<a id='t3'></a>", "## T3. 設定を変えたときに選択（P001・P002 の A・B）が変わるか", "", "| 設定 | " + " | ".join(SNAME[x] for x in SNAME) + " |", "|---|---|---|---|"]
    for name in c3[next(iter(SNAME))]["changed_vs_default"]:
        cells = []
        for sid in SNAME:
            ch = c3[sid]["changed_vs_default"][name]
            changed = [k for k, v in ch.items() if v]
            cells.append("変化あり: " + "・".join(changed) if changed else "変化なし")
        L.append(f"| {name} | " + " | ".join(cells) + " |")
    L += ["", "重みの掃引（G3 は等重み、G4 の w_芝生 を 0.05〜0.95）で選ばれる P002 が切り替わる点:", ""]
    for sid in SNAME:
        pts = c3["w_sweep"][sid]["points"]
        seg, prev = [], None
        for p in pts:
            if p["chosen"] != prev:
                seg.append(f"w≥{p['w_lawn']:.2f}: {p['ops']}（芝 {p['lawn_area']:.0f}・席 {p['seats']}）")
                prev = p["chosen"]
        L.append(f"- {SNAME[sid]}: " + " → ".join(seg))
    # T4 sequence
    c5 = load(RUN / "checks" / "c5_sequence.json")
    L += ["", "<a id='t4'></a>", "## T4. 増えていく希望の系列（C5、sk_center_limited、G4。G3 は入力段階の3発話）", "",
          "| ID | 発話 | 想定 | 抽出 | 記録の分類 | 重みの記録 | 有効な項目 | G4 の期待重み（後） |", "|---|---|---|---|---|---|---|---|"]
    for r in c5["rows"]:
        L.append(f"| {r['utterance_id']} | {r['text']} | {r['intended']} | {'・'.join(r['extracted_kinds'])} | {'・'.join(r['store_class'])} | "
                 f"{'・'.join(x['cause'] for x in r['weight_log'])} | {'・'.join(r['active_items_after'])} | {fmt_w(r['expected_after'])} |")
    un = c5["unsupported"]
    L += ["", "未対応として記録した内容: " + "；".join(f"「{u['span']}」→ 意味: {u['meaning']}／必要な情報と処理: {u['needs']}" for u in un),
          f"参照の確認（integrity）: {json.dumps(c5['integrity'], ensure_ascii=False)}", ""]
    # T5 C1
    c1 = load(RUN / "checks" / "c1_extraction.json")
    L += ["<a id='t5'></a>", "## T5. 必須の4発話（実際の文入力の経路: 限定日本語の規則 → 人物別の記録 → 重み）", "",
          "| 発話 | 抽出（種類・対象・範囲） | 正解イベントと一致 | 記録 | 期待重み 前 → 後 |", "|---|---|---|---|---|"]
    for r in c1["rows"]:
        ex_ = "；".join(f"{e['kind']}（{(e.get('target') or {}).get('item') or (e.get('target') or {}).get('items')}・{e.get('scope')}"
                       + (f"・領域 {(e.get('target') or {}).get('region_ids')}" if (e.get('target') or {}).get('region_ids') else "")
                       + (f"・量 {e.get('magnitude') or (e.get('condition') or {}).get('magnitude')}" if e.get('magnitude') or (e.get('condition') or {}).get('magnitude') else "") + "）"
                       for e in r["extracted"])
        L.append(f"| {r['text']} | {ex_} | {r['gold_check']['match']} | {'・'.join(r['store_class'])} | {fmt_w(r['expected_before'])} → {fmt_w(r['expected_after'])} |")
    k = c1["contradiction"]["rows"]
    L += ["", "矛盾（変更の印なし）: " + " → ".join(f"「{x['text']}」{'・'.join(x['classes'])}（{fmt_w(x['expected'])}）" for x in k),
          f"反復の扱いの感度: 同じ比較を2回数える（count_each）と {fmt_w(c1['repeat_sensitivity_count_each']['expected'])}（既定の count_once では 芝生 0.633）", ""]
    # T6 exploratory
    L += ["<a id='t6'></a>", "## T6. 探索的（固定後に追加・事前固定の対象外）: 新しい発話なしで案を重ねたときの A・B の系列", "",
          "| 場面 | 条件 | 最初に分かれる案 | A の系列（芝生/座席） | B の系列（芝生/座席） |", "|---|---|---|---|---|"]
    for sid in SNAME:
        for cond in COND3:
            e = ex[sid][cond]

            def seq(rows):
                return " → ".join(f"{r['features']['lawn_area']:.0f}/{r['features']['seats']}" for r in rows)
            L.append(f"| {SNAME[sid]} | {PW.CONDITIONS[cond]['label']} | {e['first_divergence'] or 'なし（P005まで同じ）'} | {seq(e['chains']['A'])} | {seq(e['chains']['B'])} |")
    L += ["", "系列の編集（A・B 共通）: " + "；".join(f"{SNAME[sid]} " + " → ".join(r["ops"] for r in ex[sid]["V1_no_priority"]["chains"]["A"][1:]) for sid in SNAME), "",
          "<a id='t7'></a>", "## T7. 探索的（固定の対象外）: 置き場が埋まった時点での重みの掃引（人物間集計と G4 だけ）", ""]
    for sid in SNAME:
        pts = sat[sid]["points"]
        for who in ("shared", "G4_only"):
            seg, prev = [], None
            for p in pts:
                if p[who]["ops"] != prev:
                    seg.append(f"w≥{p['w_lawn']:.2f}: {p[who]['ops']}（芝 {p[who]['lawn']:.0f}・席 {p[who]['seats']}）")
                    prev = p[who]["ops"]
            L.append(f"- {SNAME[sid]}（基準 {sat[sid]['base']}、候補 {sat[sid]['n_candidates']}）{'人物間集計' if who == 'shared' else 'G4 だけ'}: " + " → ".join(seg))
    L.append("")
    (REP / "tables.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    rc, cache = recompute()
    ex = explore_chains(cache)
    sat = explore_saturated_sweep(cache, ex)
    plt = _plt()
    fig_scenes(plt)
    fig_posterior(plt)
    fig_sweep(plt)
    fig_sequence(plt)
    fig_heldout(plt)
    fig_saturated(plt, sat)
    tables(rc, ex, sat)
    agg = {"recompute": rc, "exploratory_first_divergence": {s: {c: ex[s][c]["first_divergence"] for c in COND3} for s in ex}}
    (REP / "aggregate.json").write_text(json.dumps(agg, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(agg["exploratory_first_divergence"], ensure_ascii=False))
    print(json.dumps({s: {c: (v["kendall_A_vs_B"]["tau"], v["G4_only"]["A"]["ops"], v["G4_only"]["B"]["ops"]) for c, v in rc[s]["conditions"].items()} for s in rc},
                     ensure_ascii=False, indent=0))


if __name__ == "__main__":
    main()
