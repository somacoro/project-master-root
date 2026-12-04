# 主要数値・数式の出典対応

2026-12-04。ページ番号は `source_map.md` と `slide_data.json`、実験IDは `experiment_index.md` で対応する。以下の式の計算例は、特記しない限り説明用であり新しい実験ではない。

| 項目 | 式・値・定義 | 一次出典 |
|---|---|---|
| 旧候補選択 O02/O07 | argmax_c {Σ_k w_k f_k(c) − λC_change(c)}、λ=.1。移動量を敷地対角長で正規化 | archive/v12D2-590d1f42d533/python-backend/plaza_backend/planner.py:55–62,272–305,357–364 |
| 旧特徴 O02 | shade=ベンチ平均 exp[−(d−2.5)²/(2×1²)]、中央余白=min(r/5,1)。実日射ではない | 同features.py:46–59,80–97、凍結config features.definitions |
| 差分 O03 | w_new=Π[w_old+.3(m⊙Δf)]、L2上限1。Δfはepisode開始から採用後。極性は方向guard | 同learners.py:29–34,50–67,120–187 |
| 差分の実例 O03/O07 | Δf_shade=.0053867669551698975 → w=.0016160300865509692、centralは関連なしで0 | doc/experiments/D/D1-structured-1/trace/trials.jsonl の E1/shade/S_rel/structured、learning_inputs/learners/selected |
| 直接 O04 | w=Π(.3s)、最新有効極性、真の強さの推定ではない | 凍結learners.py:285–328,353–366,407–441 |
| 合成 O05 | 特徴ごとにtask非0→成立evaluation非0→general、最後に投影。加算しない | 同learners.py:445–454 |
| D1 E11/E12 | gap=候補集合の最大U*−選択U*。構造化120：.1604/.0288/.1525/.0067。自然言語30：.2133/.0499/.1991/.0066（なし/履歴/差分/直接） | D1-structured-1、D1-nl-1 の report/main_table.csv、pairs_main.csv。詳細は evidence/old_weights.md |
| D2 E13 | 60分岐対話、15対応ブロック。初回改善 .0511/.0950/.0822/.0900。任せ後訂正 .8667/.5333/.8571/.8667 | doc/experiments/D/D2-t0/report_v2/d2_table.csv group=全体。対比較はd2_pairs.csv |
| 境界証拠 D02 | too_close(d)⇒L>d、too_far(d)⇒U<d、acceptable(d)⇒L≤d≤U | 凍結一致distance_pref.py:256–320 |
| 区間仮説 D02/D03 | H_E=有効証拠と整合する(L,U)の格子集合、G=0:.25:15m。L_range/U_rangeは境界仮説の範囲 | archive/v14-dist-v1.1-2026-12-01/python-backend/plaza_backend/distance_pref.py:256–320 |
| 距離選択 D03 | argmin_c {.1P_E(d(c))+.1C_change(c)}。平均可能側は仮説平均、未限定片側は確実違反のみ、情報なし側は0 | 同distance_pref.py cost、対話凍結一致session.py:819–835、保存config_snapshot distance settings |
| 計算例 D04 | 1m近すぎ・5m遠すぎ・3m受容⇒1<L≤3≤U<5、64仮説、Lrange[1.25,3]／Urange[3,4.75]、P_E(2)=.3125／P_E(3)=0／P_E(5)=1.125 | 上記式からの説明用計算。evidence/distance.md §2 |
| 数理 E14/E15 | H1 S−F：+.3943/+.5921、n=1400。H2a S−P：+.2543/+.2121、n=1400。H2b=0、n=1200。H3=0、n=50/76 | sim-unseen-1 と sim-indep505-v11 の report/report.json hypotheses、judgement_prereg |
| 数理の95%区間 | H1 preregCI [.3379,.4543]/[.5386,.6443]。H2a [.2207,.2907]/[.1786,.2479]。交差感度は別 | 各report.json、report_sensitivity_v1/sensitivity.json rows[].ci_crossed |
| v14 E16 | 144分岐対話、66採点機会/条件。N8/S10/H49/M33。訂正/課題3.7222/3.6806/1.5/1.5556 | dist-C2-t0/report_v3_combined/report.json by_condition、criteria_S_vs_N |
| v14実失敗 D06/D12 | dv003 too_far/12.1486/general。U<12.1486のみで11.6486mのpenalty0。希望3〜4mはv14 Sの証拠に入らない | dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/committed_scene.json、events.jsonl:30 |
| 再採点 E17 | C2 n29：5→9→14、C3 n28：5→9→14。新方式の未見分岐評価ではない | dev_stated_range_v1 各run summary/rescore.csv |
| v15開発 E18 | 区間あり25×2=50。A43/B33/正解状態D50 | doc/research/nextver_v15/dev-diag-1/report.json by_condition/paired_B_vs_A |
| 提示比較 E19 | A=B0=B1=42/50。入力の提示変更、別実行のため原因確定しない | present-cmp-1/report.json by_condition/pairs |
| 独立予備 E20 | 8利用者役×3配置、47/48到達、予定区間39×2=78。A50/B45、実到達の76対でB悪5/良0 | nv15-prelim-ab-1/report.json main_in_interval_over_planned/pairs_B_vs_A |
| 短圧縮 E25/E26 | 区間14×2=28。v1 F28/R2/C25。v2 C26、F/R再利用。C新規28＋旧C4、F時期差14/14同候補 | compress_v1/nv15-compress-sel-1/report.json、stage2/nv15-cmplong-short-1/report_short_v2.json |
| 長圧縮 E27 | 人工3系列8時点、区間6×2=12。F12/R4/C10。改善6=3固有時点×2、Fとの差2=1時点×2 | compress_long_v1/stage2/nv15-cmplong-sel-1/report.json main/pairs/per_opportunity |
| 残る差 S16 | F2.94m/C3.54m、模擬区間[2.5,3.5]、0.04m外。後から区間変更なし | selections.jsonl L3\|E3、input_checks.json uncertain |
| 入力 S17 | F93698/R60758/C66564 prompt tokens、合計比でCは29.0%減。メモリ増分428〜594、null2時点 | report.json inputs_by_point/eval_point_api、selections.jsonl prompt_tokens |
| 選択費用 S18 | F$0.195926/R$0.129476/C$0.141268、27.9%減。実測使用量×設定単価、請求額ではない | report.json eval_point_api、selections.jsonl cost_usd |
| 解釈費用 | 74送信、$0.659146（タイムアウト1回の最悪予約$0.0299を含む） | report.json interpretation_actual、python-backend/data/api_ledger.jsonl |
| 全系列収支 E28/S19 | 共通処理 +.050〜.051／追加配分 −.017〜−.021／全額 −.16〜−.19ドル/系列。割引なし、22提案/系列のpayloadモデル | report.json costs_prefix_model_estimate.all_proposals、python-backend/analysis/nextver_compress_long.py prefix_costs |
| キャッシュ感度 | 90%割引仮定では共通処理も−.008〜−.014。請求実績・運用割引の確認ではない | 同costs_prefix_model_estimate、長結果§5 |

関連研究の数式・結果は `research_index.md` から各論文ページのノート、`source_map.md` から一次URLと節へ追跡できる。関連研究の成績を本研究の配置成績と直接比較しない。
