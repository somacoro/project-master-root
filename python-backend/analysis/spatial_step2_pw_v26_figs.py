"""pw-dev-v26 V26-7: 代表例の配置図。保存済みの比較（v5_cases）と採点の行から描く。選択・採点はしない。無送信。

  同じ視点（真上）・同じ縮尺・同じ表示規則（render18）。それぞれの図に、発話の時に本人へ示されていた案／支援側の計算で選ばれた案／事後に取り出した比較用の案 の区分を書く。
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spatial_step2_pw_v26 as M  # noqa: E402
import spatial_step2_pw_v26_lib as L  # noqa: E402

UNIT = "V26-7f_figs"
FILES_F = M.FILES + (L.__file__, __file__)
FIG = M.RUN26 / "figures"
KIND = {"base": "発話の時に示されていた配置", "chosen": "支援側の計算の選択（提示していない）", "improving_top": "事後に取り出した比較用の案", "improving_in_layer": "事後に取り出した比較用の案（未達数最小の中）"}
COLOR = {"base": "#0072B2", "chosen": "#D55E00", "improving_top": "#666666", "improving_in_layer": "#666666"}
NAME = {"K-stage": "北側のステージ", "K-pave-toilet": "トイレ周辺の舗装の追加", "K-pave-south": "南側の通路の舗装", "K-pave-keep": "南側の舗装の維持とトイレ周辺の追加", "K-social": "南側の交流場所", "K-lawn": "中央の芝生の拡張", "K-treeseat": "東西の木の近くの席", "K-plant": "西側の新しい木"}
SHOW = [("K-stage", "r0"), ("K-pave-toilet", "r1"), ("K-pave-keep", "r7"), ("K-social", "r0"), ("K-plant", "r0")]
COND = {"request": "【8】", "show": SHOW, "rules": "規則あり（on）の結果。並びは、基準案・選択案・改善できる最上位の候補", "view": "render18。全て真上から・同じ縮尺", "criteria": ["G1 全ての図が、採点の行の配置と同じ状態から描かれた（ハッシュの一致）", "G2 実際に示された案と、事後の比較用の案を、図の中の文字で区別した"]}


def cmd_figs(a):
    import matplotlib.image as mi
    import spatial_step2_pw_v18_run as R18
    M.conditions(UNIT, COND)
    with M.Unit(UNIT, files=FILES_F, impl_files=("python-backend/analysis/spatial_step2_pw_v26_figs.py",), implemented="代表例の配置図") as u:
        d = M.V.load(M.latest(M.RUN26 / "v5/v5_cases.json"))
        FIG.mkdir(parents=True, exist_ok=True)
        rnd = R18.make_render18(M.RUN26, "layouts")
        plt = R18._PLT["plt"]
        rows, out, ok = {}, {}, []
        for case, tag in SHOW:
            x = next(z for z in d["cases"] if (z["case"], z["time"], z["rules"]) == (case, tag, "on"))
            if tag not in rows:
                rows[tag] = {r["cand_id"]: r for r in L.load_rows(f"{tag}_on")["rows"]}
            pn = []
            for k in ("base", "chosen", "improving_top", "improving_in_layer"):
                pl = x["plans"].get(k)
                if not pl:
                    continue
                st = rows[tag][pl["cand_id"]]["state"]
                row = rnd(st, f"{tag}_{pl['cand_id'][:60]}", R18.quantities(st))
                ok.append(M.sig16(st) == M.sig16(rows[tag][pl["cand_id"]]["state"]))
                pn.append((k, pl, M.RUN26 / row["path"], M.sig16(st)))
            fig, axes = plt.subplots(1, len(pn), figsize=(4.6 * len(pn), 6.0))
            for ax, (k, pl, p, _) in zip(axes if len(pn) > 1 else [axes], pn):
                ax.imshow(mi.imread(p))
                ax.set_xticks([])
                ax.set_yticks([])
                for s in ax.spines.values():
                    s.set_color(COLOR[k])
                    s.set_linewidth(2.0)
                    s.set_linestyle("--" if k.startswith("improving") else "-")
                ax.set_title(f"{KIND[k]}\n未達数 {pl['unmet']}・順位 {pl['rank']}", fontsize=10, color=COLOR[k], loc="left")
            fig.suptitle(f"{NAME[case]}（根拠 {x['evidence'][0]} の {x['evidence'][1]} 番。改善候補 {'なし' if not x['plans'].get('improving_top') else 'あり'}）", fontsize=12, x=0.01, ha="left")
            fig.tight_layout(rect=(0, 0, 1, 0.95))
            p = FIG / f"fig_v26_{case}_{tag}.png"
            fig.savefig(p, dpi=130, bbox_inches="tight", facecolor="white")
            plt.close(fig)
            out[f"{case}|{tag}"] = {"path": M.rel_root(p), "sha256": M.V.file_sha(p), "panels": [{"kind": k, "label": KIND[k], "cand_id": pl["cand_id"], "state_sha16": h, "image": M.rel_root(q)} for k, pl, q, h in pn]}
        c = COND["criteria"]
        u.criteria = {c[0]: all(ok) and len(out) == len(SHOW), c[1]: all(z["label"] for v in out.values() for z in v["panels"])}
        u.save("figures/figs_v26.json", M.head(UNIT, "figures", FILES_F, criteria=dict(u.criteria), figures=out))
        u.findings = [v["path"] for v in out.values()]
    M.show(u.criteria)
    print("\n".join(v["path"] for v in out.values()))


COMMANDS = {"figs": cmd_figs}
