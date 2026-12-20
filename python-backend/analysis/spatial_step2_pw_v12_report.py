"""pw-dev-v12 の図と表（送信なし）。保存した診断の出力と、作り直せる候補集合（作業用の場所）から作る。

  v12_fig1_composite.png … P002 からの芝生の形の変更＋対象の移動＋増設（同じ視点・同じ縮尺）
  v12_fig2_objects.png   … E12 の人工の対話で選ばれた、木の新植・机とベンチの交流の場・舗装の案（同じ視点・同じ縮尺）
  tables_v12.json        … 結果書に使う表の値（保存した出力からの抜き出し）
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
import spatial_step2_pw_v11_report as RP11  # noqa: E402
import spatial_step2_pw_v12 as V12  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402
from plaza_backend.consensus_w7 import fast7 as F7  # noqa: E402
from plaza_backend.consensus_w12 import objects12 as O12  # noqa: E402

FIG = V12.OUT12 / "report" / "figures"
C = RP.C
load, out_path = V12.load, V12.out_path


def fig_composite(plt):
    e = V12.R.env()
    specL, cx = V12._w4_ctx()
    cx0 = V12.V11.context("r2B", 2)
    base_state = cx0["props"]["P002"]["state"]
    pool = {c["cand_id"]: c for c in V12._w4_pool("all")}
    flags = V12.merged_flags(load(out_path("composite", "w4_flags.json"))["flags"])
    s_plain = load(out_path("composite", "w4_sel_S-act_gather_composite_only.json"))["chosen"]
    s_count = load(out_path("composite", "w4_sel_S-act_gather_all_count.json"))["chosen"]
    s_net = load(out_path("composite", "w4_sel_S-net_gather_all.json"))["chosen"]
    v11_b = load(V12.RUN11 / "expand" / "expand_B_S-act_gather.json")
    v11_a = load(V12.RUN11 / "p002" / "p002_S-act_gather.json")
    panels = [("基準案 P002（実際の提示案）", pool[v11_a["base"]["cand_id"]] if v11_a["base"]["cand_id"] in pool else None, v11_a["base"]),
              ("S-act・まとまり: 既存候補だけ／既存＋複合編集の集合（同じ案）", pool.get(v11_a["chosen"]["cand_id"]), v11_a["chosen"]),
              ("S-act・まとまり: 複合編集の候補だけ（周回は記録だけ）", pool[s_plain["cand_id"]], s_plain),
              ("S-act・まとまり＋周回を移動の依頼の達成に数える（診断条件。両集合で同じ案）", pool[s_count["cand_id"]], s_count),
              ("S-net・まとまり: 既存＋複合編集の集合", pool[s_net["cand_id"]], s_net)]
    fig, axs = plt.subplots(2, 3, figsize=(19.8, 15.6))
    axs = list(axs.flat)
    axs[-1].axis("off")
    for ax, (label, c, v) in zip(axs, panels):
        f = flags.get(c["cand_id"]) if c is not None else None
        if c is None or f is None:
            ax.axis("off")
            continue
        checks = dict(f, seats12=f["seats12"])
        vv = {"checks": checks, "n_edits": c["n_edits"], "U": v["U"], "total": v["total"], "unmet": v["unmet"]}
        RP11._panel(ax, e, cx, c, base_state, f"{label}\n{V12.ops_text(c)}", RP11._foot(vv, {"loop_clear": f["loop_clear"]}) + f"、芝生 {f['lawn_value']:.0f} m²")
    fig.suptitle("r2B の P002 から選ばれる案: 芝生の形の変更 1＋名指しのベンチの移動 1＋増設 1 を候補に含めた場合（同じ視点・同じ縮尺。事後・探索的な開発診断）\n"
                 "桃色の丸＝追加されたベンチ、青の矢印＝名指しされたベンチ（南西の階段そば）の移動、橙の線＝中心間 3.5 m 以内で連結した南側のベンチ。周回は芝生の外側 4 m の帯を幅 1.5 m で一周できるか。\n"
                 "どれも保存した履歴の上の 1 巡の選び直しで、提示していない案への本人役の反応は観測していない", fontsize=9.6, x=0.01, ha="left", color=C["text"])
    fig.tight_layout(rect=(0, 0.02, 1, 0.94), h_pad=9.5)
    fig.savefig(FIG / "v12_fig1_composite.png", dpi=100)
    plt.close(fig)


def _draw_e12(ax, sc, st, title, foot):
    W, H = sc.W, sc.H
    ax.add_patch(plt_rect(0, 0, W, H, "#f7f7f7", "#bbbbbb"))
    for r in st.regions.values():
        if not r.get("shape") or SW.shape_area(r["shape"]) <= 0:
            continue
        p = SW.shape_poly(r["shape"])
        col = {"lawn": "#bfe3c8", "facility": "#c9d6ea", "outside": "#e3e3e3"}.get(r["use"])
        if r.get("surface") == "paved":
            col = "#d9c9a8"
        if col and r["id"] != "R_ground":
            ax.fill([q[0] for q in p], [q[1] for q in p], color=col, alpha=0.9, zorder=2)
    for o in st.objects.values():
        if o["type"] == "tree":
            planted = O12.is_planted(o["id"])
            ax.add_patch(plt_circle(o["x"], o["z"], 0.6 if not planted else 0.9, C["green"] if not planted else C["magenta"]))
            if planted:
                ax.add_patch(plt_circle(o["x"], o["z"], O12.SET["planting"]["near_planted_dist_m"], None, edge=C["magenta"]))
        else:
            p, _ = SW.object_poly(o)
            ax.fill([q[0] for q in p], [q[1] for q in p], color="#333333" if o["type"] == "bench" else "#a0522d", zorder=5)
    for en in sc.spec["site"].get("entries") or []:
        ax.plot(en["x"], en["z"], marker="D", ms=6, color=C["orange"], zorder=6, clip_on=False)
    ax.add_patch(plt_circle(W / 2, H / 2, O12.SET["route"]["center_core_r_m"], None, edge=C["blue"], ls=(0, (3, 3))))
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.set_aspect("equal")
    ax.grid(False)
    ax.set_title(title, fontsize=9.0, loc="left", color=C["text"])
    ax.text(0.0, -0.09, foot, transform=ax.transAxes, fontsize=7.8, color=C["text2"], va="top")


def plt_rect(x, z, w, h, fc, ec):
    import matplotlib.patches as mp
    return mp.Rectangle((x, z), w, h, facecolor=fc, edgecolor=ec, zorder=1)


def plt_circle(x, z, r, fc, edge=None, ls="-"):
    import matplotlib.patches as mp
    return mp.Circle((x, z), r, facecolor=fc if fc else "none", edgecolor=edge or (fc or "none"), linestyle=ls, lw=1.0 if fc is None else 0.5, zorder=4 if fc else 3)


def fig_objects(plt):
    d = load(out_path("objects", "w5_objects.json"))
    spec, _ = O12.build_e12(V12.R.env()["spec"])
    sc = F7.FastEnvScene(spec)
    picks = [("D-tree/base", 0, "木の新植（1 巡目。H1: 西側に新しく木を植えたい）"), ("D-tree/base", 1, "新しい範囲の席（2 巡目。H1: 北側にも座れる場所）"),
             ("D-table/base", 1, "机とベンチの交流の場（2 巡目。H3: 南側にベンチとテーブルで集まれる場所）"),
             ("D-pave/base", 0, "舗装の広場（1 巡目。H5: 中央を舗装した広場、真ん中を通り抜けられる道）"), ("D-pave/base", 1, "舗装の道で中央を通る（2 巡目。H1: 芝生は 440 m² 以上は残して）")]
    fig, axs = plt.subplots(2, 3, figsize=(18.6, 13.6))
    axs = list(axs.flat)
    axs[-1].axis("off")
    for ax, (run, i, label) in zip(axs, picks):
        rr = d["runs"][run]["rounds"][i]
        ch = rr.get("chosen") or {}
        st = sc.initial_state()
        for x in d["runs"][run]["rounds"][:i + 1]:
            c = x.get("chosen") or {}
            if c.get("ops"):
                st, _ = SW.apply_edits(sc, st, c["ops"])
        lab = {"D-tree/base": "西" if i == 0 else "北", "D-table/base": "南", "D-pave/base": "中央"}[run]
        names = {"planted_trees": "新植の木", "seats_near_planted": "新植の木の近くの席", "table_count": "机", "social_spots": "交流の場", "social_seats": "交流の場の席"}
        mm = (ch.get("measures_scoped") or {}).get(lab, {})
        mtxt = "、".join(f"{names[k]} {mm.get(k)}" for k in names if mm.get(k)) or "（新しい種類なし）"
        rt = ch.get("route") or {}
        un = "・".join(f"{x['person']} {x['item']}" for x in ch.get("unmet_breakdown") or []) or "なし"
        yn = lambda v, none="—": none if v is None else ("可" if v else "不可")  # noqa: E731
        foot = (f"{ch.get('ops_text')}（未達: {un}）\n範囲『{lab}』: {mtxt}\n"
                f"出入口の接続 {rt.get('connect', {}).get('n_connected')}/{rt.get('connect', {}).get('n_pairs')}・中央を通る {yn(rt.get('route_center'))}・舗装で中央を通る {yn(rt.get('route_center_paved'))}・芝生の周回 {yn(rt.get('loop_clear'), '対象外（芝生なし）')}")
        _draw_e12(ax, sc, st, label, foot)
    fig.suptitle("E12（R2 の公開環境＋木の新植・机・舗装の編集）の人工の対話で選ばれた案（同じ視点・同じ縮尺。人工の発話と模擬の抽出出力による動作確認）\n"
                 "桃色の円＝新植の木（細い円は近くの席を数える 3.5 m）、緑の円＝既存の木、黒＝ベンチ、茶＝机、薄茶＝舗装、緑の面＝芝生、青の破線＝中央を通る動線の判定に使う中心の円（半径 3 m）、橙の ◆＝出入口",
                 fontsize=9.4, x=0.01, ha="left", color=C["text"])
    fig.subplots_adjust(left=0.04, right=0.98, top=0.9, bottom=0.08, hspace=0.42, wspace=0.18)
    fig.savefig(FIG / "v12_fig2_objects.png", dpi=100)
    plt.close(fig)


def tables():
    out = {"w1": load(out_path("recheck", "w1_summary.json")), "w3": {k: v for k, v in load(out_path("perm", "w3_permissions.json")).items() if k in ("set_checks", "composite_generation", "criteria", "named_from_records")},
           "w4": {k: v for k, v in load(out_path("composite", "w4_summary.json")).items() if k in ("pools", "physical", "joint", "selections", "by_lawn_shape_in_composite")}}
    V12.jdump(V12.OUT12 / "report" / "tables_v12.json", dict({"run_id": V12.RUN_ID, "version_key": V12.version_key(), "note": "保存した出力からの抜き出し（結果書の表の元の値）"}, **out))


def main():
    plt = RP._plt()
    FIG.mkdir(parents=True, exist_ok=True)
    tables()
    fig_composite(plt)
    fig_objects(plt)
    print("saved", sorted(p.name for p in FIG.glob("v12_fig*.png")))


if __name__ == "__main__":
    main()
