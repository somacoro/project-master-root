# 図表の出典対応（2026-12-04）

**生成の方法**
- すべて `make_figures.py` で生成した。保存済みの結果を読むだけで、LLM・研究 API は使っていない。
- 実行: `/opt/miniconda3/envs/master-moc/bin/python doc/presentations/2026-12-08_materials/figures/make_figures.py`（matplotlib 3.10）

**ファイルの形式**
- **SVG。** 編集用。文字は text 要素のまま（font-family は Hiragino Sans）。無い環境では Noto Sans JP などへ置き換えて編集する。
- **PNG。** 閲覧用、200dpi。
- **data/*.json。** 図に描いた値と、その出典。

**数値の照合**：図の値は、元の記録から独立に計算し直した値と `verification/verify_numbers.py` で突き合わせた（図の項目はすべて一致）。

**表記の約束**（全図で共通）
- F 青・丸・模様なし、R 橙・三角・斜線、C 緑・四角・点。色だけに依存せず、文字ラベルを付ける。
- 適合の図は縦軸 0〜100%、全棒に分子／分母を付ける。

| 図 | 使うページ | 内容 | 値の出典 | 注意 |
|---|---|---|---|---|
| fig01_method_flow | M04 | 記録・適用判定・選択用メモリ・共通の現在要求の処理図 | コード（`nextver/{session,stated,compress,compress_v2,selector}.py`） | 数値なし。L・U の仮説の範囲は記録に残すが、メモリへ渡さない |
| fig02_record_present_noninfer | M05（4 行を抜粋）・A29（全行） | 記録・現在要求・選択用メモリ・推論しないことの対応表 | `stated.py` の USAGE・applicability、`compress_v2.build_memory`、`distance_pref.py` | 「記録しない」と「記録するが渡さない」を分けた |
| fig03_fit_short_long | M07 | 短・長の F／R／C の適合（別パネル） | 短: `stage2/nv15-cmplong-short-1/report_short_v2.json` main_C_v2_with_reused_F_R、長: `stage2/nv15-cmplong-sel-1/report.json` main | 短系列は再利用の注記を付ける。生の成功数を、分母の違うパネルの間で比べない |
| fig04_l3e3_distance | M08 | L3・E3 の区間帯と F 2.94・R 3.54・C 3.54、境界の拡大で 0.04m 外 | `stage2/nv15-cmplong-sel-1/selections.jsonl`（L3\|E3 の 6 セル）・report.json per_opportunity | 許容幅を後から変えない。候補の精度は 2 桁 |
| fig05_input_reduction | M09 | 8 時点の C の入力削減（実測）を、F の手番に対して。回復／両方成功／メモリなし／C 失敗を形で区別 | report.json の inputs_by_point・per_opportunity・eval_point_api | 30% の補助線と、全体の −29.0%（合計の比）を別に表示 |
| fig06_cost_measured_vs_model | M10 | 左：評価時点の選択費用（実測の使用量 × 設定単価）。右：全提案経路の累積収支（モデル試算、全提案の基準） | report.json の eval_point_api・costs_prefix_model_estimate.all_proposals | 台帳値・請求額・モデル値を同じ軸で混ぜない |
| fig07_experiment_index | A01 | 全 28 実験群の索引（データの種類を形と色で） | `ledger/experiment_ledger.json` | 技術確認 11 件は `ledger/technical_checks.csv` |
| fig08_a28_decomposition_balance | A28 | 上：K＋H 対 K＋R＋M（補正推定）と実測。下：配分 3 通り × 数え方 2 通り、キャッシュの仮定 | `stage2/input_checks.json` の est_calibrated、report.json の inputs_by_point・costs_prefix_model_estimate | キャッシュの割引は未確認の仮定 |
| fig09_a27_long_points | A27 | 長系列 8 時点の表（距離・適合・C − R・削減） | report.json の per_opportunity・inputs_by_point、input_checks.json | restrictions_visible は全時点 0 |
| fig10_a26_short_v1_v2 | A26 | 短系列の F・R（再利用）・C v1（参考）・C v2 | report_short_v2.json、`compress_v1/nv15-compress-sel-1/report.json` | 異なる時点の比較 |

**作っていない図**
- M02 の「同じ移動でも意味が違う」の模式図。数値を含まない概念図なので、編集側で作る。
- M12 の相談カード。図は不要。
