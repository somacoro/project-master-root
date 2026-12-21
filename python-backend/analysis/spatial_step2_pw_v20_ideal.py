"""pw-dev-v20: 理想配置との差の既存定義の確認と補助指標案（依頼【6】。V20-6）。研究 API を使わない。評価側の無送信対照だけ。

  ideal … (1) 既存の定義（consensus_pub.evaluate_pub、段階 A）と教授相談 P5・利用者決定 U6 の対応の整理
          (2) 班の資料の形（評価側でハッシュと形だけ。内容は写さない）: 理想図はゾーニング図で、物体の ID・座標の配置がない
          (3) 補助指標 D1〜D4（consensus_w20.ideal20）の評価側の対照 10 件（期待は実行の前に書く）
          (4) 正式採用しない事項と選択肢・理由（主指標の変更・異種の合計距離・対応しない物体の罰則・単位の違う量の合算）
"""
import copy
import hashlib
import json
import logging
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
os.environ["PLAZA_API_DISABLED"] = "1"
os.environ.pop("PLAZA_STEP2_REAL_API", None)
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0]]
import spatial_step2_pw_v19_cf as CF  # noqa: E402  読むだけ
import spatial_step2_pw_v20 as M  # noqa: E402
import spatial_step2_pw_v20_trace as TR  # noqa: E402

sys.argv = _ARGV
from plaza_backend.consensus_w13 import geometry13 as G13  # noqa: E402
from plaza_backend.consensus_w14 import evaluate14 as EV14  # noqa: E402
from plaza_backend.consensus_w20 import ideal20 as I20  # noqa: E402

V, H = CF.V, CF.H
FILES_I = M.FILES + (__file__,)
IMPL_I = ("python-backend/analysis/spatial_step2_pw_v20_ideal.py", "python-backend/plaza_backend/consensus_w20/ideal20.py")
GROUP_DIR = "doc/ideal" + "_image/sakaiminami"
SUPPORT_FILES = ("pipeline20.py", "support20.py", "runner20.py", "persona20.py", "__init__.py")
CONTROLS = {
    "IC1_identical": "同じ配置: D1 の全種類の最大の差 0、D2 0、D3 芝生 IoU 1.0・舗装 IoU なし（面積 0）、D4 全て一致",
    "IC2_move_bench": "ベンチ 1 台を x 方向に 3 m: ベンチの最大の差 3.0・平均 1.5、木 0",
    "IC3_swap_ids": "ベンチ 2 台の ID の入れ替え: ベンチの差 0（ID を見ない対応）",
    "IC4_add_bench": "配置にベンチを 1 台追加: ベンチ layout_only 1・ref_only 0・最大の差 0",
    "IC5_remove_bench": "配置からベンチを 1 台撤去: ベンチ ref_only 1・layout_only 0",
    "IC6_lawn_shrink": "中央の芝生 large→mid: 参照 729・配置 441・共通 441（格子の誤差 1 m2 以内）・IoU 0.6049（±0.01）",
    "IC7_paving_add": "舗装 none→south_path（25×3 m）: 参照 0・配置 75・共通 0・IoU 0.0",
    "IC8_type_separation": "ベンチ 1 台の種類を別の種類にする: ベンチ ref_only 1、別の種類 layout_only 1（種類をまたいで対応しない）",
    "IC9_relation_diff": "保存した模擬対話の有効案のうち、関係の項目の値が違う 2 案: その項目の same が False で、値が測定器の直接の値と一致（違う 2 案がなければ『該当なし』と記録し、不合格にしない）",
    "IC10_isolation": "支援側のファイル（pipeline20・support20・runner20・persona20・__init__）に ideal20・evaluate20 の参照がない",
}
COND = {
    "request": "【6】",
    "existing": {"where": "python-backend/plaza_backend/consensus_pub/evaluate_pub.py（段階 A。物体数固定・追加削除なし）",
                 "what": "同種の物体をハンガリアン法（consensus.assign.match_hungarian）で対応付けた位置の差（平均・最大 m）。対応しない物体（missed・spurious）は列挙するだけ。本人別。私的条件の充足・反応と別の欄",
                 "decisions": "教授相談 P5（各人の理想図と最終配置との差を求めて合算し共有配置を評価する。差の定義・集団での要約・主指標の選択は未決）、利用者決定 U6（配置差の合計を代理指標とし、各人の受容・全員の受容と分ける）"},
    "aux_metrics": [{"id": "D1", "label": "同種の物体の位置の差", "unit": "m"}, {"id": "D2", "label": "対応しない物体の数", "unit": "個（種類別）"},
                    {"id": "D3", "label": "領域の面積と重なり（芝生・舗装）", "unit": "m2・比"}, {"id": "D4", "label": "関係（木の近くの席・屋根の下の席・中央とつながるステージ・中央の通り抜け）", "unit": "項目ごとの値"}],
    "not_adopted": {"main_metric_change": "主指標を理想配置との差にしない（重点・私的条件・明示受容を別に報告する方針のまま）",
                    "heterogeneous_total": "異なる種類・単位の量を一つの距離に合算しない（重みと単位の換算の根拠がない）",
                    "unmatched_penalty": "対応しない物体への罰則を置かない（罰則の大きさの根拠がない。D2 で数を別に出す）"},
    "controls": CONTROLS,
    "criteria": ["既存の定義と P5・U6 の対応、班の資料の形（理想図に物体の配置がない）を記録した", "補助指標の評価側の対照 10 件が事前の期待どおり",
                 "補助指標の関数は評価側だけにあり、支援側のファイルから参照されない", "正式採用しない事項に、選択肢と理由を残した"],
    "not_claimed": "補助指標は開発案。班の理想配置（参照）は作らない（新しい理想図の生成に当たる）ので、自然対話の場面での値は出さない",
}
OPTIONS = [
    {"id": "R1", "reference": "参照を作らない（今のまま）", "computable": "なし（重点・私的条件・明示受容だけ）", "pros": "研究者の補完が入らない", "cons": "P5・U6 の理想配置との差を自然対話で出せない"},
    {"id": "R2", "reference": "原資料に近い抽象度の領域だけを、研究者が公開環境の座標に写す（ゾーニングの参照）", "computable": "D3（領域の面積・重なり）と一部の D4", "pros": "原資料の抽象度に近い。物体の数を補わない",
     "cons": "領域の境界の写し方に研究者の判断が入る（由来を研究者の補完と記録する）。物体の差（D1・D2）は出せない"},
    {"id": "R3", "reference": "具体的な配置例の模式図（物体の数・位置まで）を作り、参照にする", "computable": "D1〜D4", "pros": "物体の対応が付く", "cons": "物体の数・位置の多くが研究者の補完になる。本人役に見せる図も変わる（V20-5 の影響範囲）。新しい理想図の生成に当たり、今回は行わない"},
]
SUMMARY_OPTIONS = [
    {"id": "S1", "summary": "本人別に D1〜D4 を並べるだけ（集団の要約なし）", "note": "合算しない。第一候補（開発案）"},
    {"id": "S2", "summary": "本人別の D1（種類別）の最大・平均を 2 人で並べる", "note": "同じ単位の中だけの要約"},
    {"id": "S3", "summary": "P5 の『合算』を、同じ種類・同じ単位の中の合計に限る", "note": "異種・異単位をまたがない。主指標にするかは別の判断"},
]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def groups_shape():
    out = {}
    for g in (1, 3, 5):
        d = V.load(M.ROOT / GROUP_DIR / f"group{g}.json")
        img = (M.ROOT / GROUP_DIR / f"group{g}.png").read_bytes()
        out[f"group{g}"] = {"origin": "実資料由来" if g <= 4 else "AI 合成案", "figure_sha256": sha(img), "json_keys": sorted(d), "has_object_layout": any(k in d for k in ("objects", "layout", "ideal")),
                            "figure_kind": "ゾーニング図（領域・注記・記号）"}
    return out


def cmd_ideal(a):
    M.conditions("V20-6_ideal", COND)
    with M.Unit("V20-6_ideal", files=FILES_I, impl_files=IMPL_I, implemented="consensus_w20.ideal20（補助指標 D1〜D4。評価側だけ）") as u:
        crit, res = {}, {}
        spec = H.env_cfg(["X", "Y"], "E13_base", 4, None)[0]
        sc = G13.Scene13(spec)
        Mz = EV14.Measurer(sc, V.fixed_scopes(), V.surface_model(sc))
        gs = groups_shape()
        u.save_eval("v6/v6_groups_shape.json", M.head("V20-6_ideal", "groups_shape", FILES_I, groups=gs))
        s = TR.load_state("v2", "C01_normal", "B")
        ref = [p for p in s["proposals"] if p.get("state")][-1]["state"]
        benches = [o["id"] for o in ref["objects"] if o["type"] == "bench"]

        def lay_with(fn):
            x = copy.deepcopy(ref)
            fn(x)
            return x

        def ob(x, i):
            return next(o for o in x["objects"] if o["id"] == i)
        # IC1
        d = I20.ideal_diff20(ref, ref, Mz, CF.strip_variants)
        o, rg = d["D1_D2_objects"], {r["use"]: r for r in d["D3_regions"]}
        res["IC1_identical"] = all((v["pos_err_max_m"] or 0) == 0 and v["ref_only"] == 0 and v["layout_only"] == 0 for v in o.values()) and rg["lawn"]["iou"] == 1.0 and rg["paved"]["iou"] is None and all(r["same"] for r in d["D4_relations"])
        # IC2
        o = I20.object_diff(ref, lay_with(lambda x: ob(x, benches[0]).update(x=ob(x, benches[0])["x"] + 3.0)))
        res["IC2_move_bench"] = abs(o["bench"]["pos_err_max_m"] - 3.0) < 1e-6 and abs(o["bench"]["pos_err_mean_m"] - 1.5) < 1e-6 and o["tree"]["pos_err_max_m"] == 0
        # IC3
        def swap(x):  # noqa: E306
            a_, b_ = ob(x, benches[0]), ob(x, benches[1])
            a_["id"], b_["id"] = b_["id"], a_["id"]
        o = I20.object_diff(ref, lay_with(swap))
        res["IC3_swap_ids"] = o["bench"]["pos_err_max_m"] == 0
        # IC4・IC5
        o = I20.object_diff(ref, lay_with(lambda x: x["objects"].append({"id": "bench#add", "type": "bench", "x": 20.0, "z": 20.0, "yaw_deg": 0.0})))
        res["IC4_add_bench"] = o["bench"]["layout_only"] == 1 and o["bench"]["ref_only"] == 0 and o["bench"]["pos_err_max_m"] == 0
        o = I20.object_diff(ref, lay_with(lambda x: x["objects"].remove(ob(x, benches[1]))))
        res["IC5_remove_bench"] = o["bench"]["ref_only"] == 1 and o["bench"]["layout_only"] == 0

        # IC6・IC7
        def var(rid, v):
            def f(x):
                r = next(r for r in x["regions"] if r["id"] == rid)
                r["variant"], r["shape"] = v, r["variants"][v]
            return f
        r6 = I20.region_overlap(ref, lay_with(var("R_lawn_c", "mid")), "lawn")
        res["IC6_lawn_shrink"] = r6["area_ref_m2"] == 729.0 and r6["area_layout_m2"] == 441.0 and abs(r6["intersection_grid_m2"] - 441.0) <= 1.0 and abs(r6["iou"] - 0.6049) <= 0.01
        r7 = I20.region_overlap(ref, lay_with(var("R_pave", "south_path")), "paved")
        res["IC7_paving_add"] = r7["area_ref_m2"] == 0 and r7["area_layout_m2"] == 75.0 and r7["intersection_grid_m2"] == 0 and r7["iou"] == 0.0
        # IC8
        o = I20.object_diff(ref, lay_with(lambda x: ob(x, benches[0]).update(type="other_type")))
        res["IC8_type_separation"] = o["bench"]["ref_only"] == 1 and o.get("other_type", {}).get("layout_only") == 1
        # IC9
        sts = []
        for f in sorted((TR.SIM2 / "states").glob("*_state.json")) + sorted((TR.SIM2B / "states").glob("*_state.json")):
            for p in json.loads(f.read_text(encoding="utf-8"))["proposals"]:
                if p.get("valid") and p.get("state"):
                    sts.append((f"{f.stem}|{p['proposal_id']}", p["state"]))
        vals = {k: [Mz.value(CF.strip_variants(st), it, scp) for it, scp in I20.REL_ITEMS20] for k, st in sts}
        pair = None
        for j in range(len(I20.REL_ITEMS20)):   # 項目ごとに、値の最小と最大の案（全ての有効案から）
            num = [(vals[k][j], k) for k, _ in sts if isinstance(vals[k][j], (int, float))]
            if num and max(num)[0] - min(num)[0] > 1e-9:
                pair = (min(num)[1], max(num)[1], j)
                break
        if pair is None:
            res["IC9_relation_diff"] = "not_applicable"
            ic9 = {"pair": None}
        else:
            k1, k2, j = pair
            rr = I20.relations(Mz, dict(sts)[k1], dict(sts)[k2], CF.strip_variants)[j]
            res["IC9_relation_diff"] = rr["same"] is False and rr["ref"] == vals[k1][j] and rr["layout"] == vals[k2][j]
            ic9 = {"pair": [k1, k2], "item": rr["item"], "ref": rr["ref"], "layout": rr["layout"], "n_states": len(sts)}
        # IC10
        srcs = {f: (M.ROOT / "python-backend/plaza_backend/consensus_w20" / f).read_text(encoding="utf-8") for f in SUPPORT_FILES}
        hits = {f: [w for w in ("ideal20", "evaluate20") if w in t] for f, t in srcs.items()}
        res["IC10_isolation"] = not any(hits.values())
        ctl_ok = {k: (v is True or v == "not_applicable") for k, v in res.items()}
        crit["既存の定義と P5・U6 の対応、班の資料の形（理想図に物体の配置がない）を記録した"] = all(not g["has_object_layout"] for g in gs.values())
        crit["補助指標の評価側の対照 10 件が事前の期待どおり"] = all(ctl_ok.values()) and len(res) == 10
        crit["補助指標の関数は評価側だけにあり、支援側のファイルから参照されない"] = res["IC10_isolation"] is True
        crit["正式採用しない事項に、選択肢と理由を残した"] = bool(OPTIONS) and bool(SUMMARY_OPTIONS) and len(COND["not_adopted"]) == 3
        u.criteria = crit
        out = {"controls": {k: {"expect": CONTROLS[k], "result": res[k]} for k in res}, "ic6": r6, "ic7": r7, "ic9": ic9, "support_file_hits": hits,
               "groups": {g: {k: v[k] for k in ("origin", "figure_kind", "has_object_layout")} for g, v in gs.items()},
               "reference_options": OPTIONS, "summary_options": SUMMARY_OPTIONS, "not_adopted": COND["not_adopted"], "existing": COND["existing"],
               "decision_items": ["参照（評価側の理想配置）を作るか、作るなら R2（領域だけ）か R3（物体まで）か", "集団の要約（S1〜S3）と、P5 の『合算』の範囲", "補助指標を主指標・副指標・記述のどれにするか"]}
        u.save("v6/v6_ideal.json", M.head("V20-6_ideal", "ideal_difference", FILES_I, criteria=crit, **out))
        u.findings = [f"対照 {sum(ctl_ok.values())}/10", "班の理想図に物体の配置がない（参照は作らない）"]
        M.show(crit)
        print(json.dumps({k: out[k] for k in ("controls", "ic9", "support_file_hits", "groups")}, ensure_ascii=False, default=str)[:3000])


COMMANDS = {"ideal": cmd_ideal}
