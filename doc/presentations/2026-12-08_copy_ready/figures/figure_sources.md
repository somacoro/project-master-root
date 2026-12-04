# 訂正反映済み図表の出典対応（2026-12-04）

このフォルダの図は、旧図の数値を変えず、確認済みの表現訂正を反映して元の保存データから描き直した別版である。PNG／SVGは、そのまま挿入できる。元の図・原稿・研究結果は変更していない。

**生成の方法**
- すべて `make_figures.py` で生成した。保存済みの結果を読むだけで、LLM・研究 API は使っていない。
- 実行: `/opt/miniconda3/envs/master-moc/bin/python doc/presentations/2026-12-08_copy_ready/figures/make_figures.py`（matplotlib 3.10）
- 実験索引の入力は元の `2026-12-08_materials/ledger/experiment_ledger.json` を読み取り、初期B（E04・E05）の表示日付のみ「実行日未記録」とする。設定版名から実行日を推測しない。

**ファイルの形式**
- **SVG。** 編集用。文字は text 要素のまま（font-family は Hiragino Sans）。無い環境では Noto Sans JP などへ置き換えて編集する。
- **PNG。** 閲覧用、200dpi。
- **data/*.json。** 図に描いた値と、その出典。

**数値の照合**：図の値は、元の記録から独立に計算し直した値と `verification/verify_numbers.py` で突き合わせた（図の項目はすべて一致）。

**表記の約束**（全図で共通）
- F 青・丸・模様なし、R 橙・三角・斜線、C 緑・四角・点。色だけに依存せず、文字ラベルを付ける。
- 適合の図は縦軸 0〜100%、全棒に分子／分母を付ける。
- 方式名は、F「過去のやり取りをすべて渡す」、R「最近のやり取りだけ渡す」、C「最近のやり取り＋好みの記録」と具体化した。記号だけで方法を説明しない。
- LLMは共通の計算済み移動候補から1つを選ぶ。「好みの記録」は外部データであり、LLMを再訓練する比較ではない。

| 図 | 使うページ | 内容 | 値の出典 | 注意 |
|---|---|---|---|---|
| fig01_method_flow | M04 | 観測済み記録・適用判定・Cのメモリ欄・共通入力の処理図 | コード（`nextver/{session,stated,compress,compress_v2,selector}.py`） | 評価用真値・未来は支援状態にも入力しない。メモリ欄への非追加と直近履歴からの除去を区別 |
| fig02_record_present_noninfer | A29（全行） | 観測済み記録・現在要求・Cのメモリ欄・非推論の対応表 | `stated.py` の USAGE・applicability、`compress_v2.build_memory`、`distance_pref.py` | 直近履歴にある操作目標等はCの入力にも残ることを脚注に明記 |
| fig03_fit_short_long | M07 | 短・長の F／R／C の適合（別パネル） | 短: `stage2/nv15-cmplong-short-1/report_short_v2.json` main_C_v2_with_reused_F_R、長: `stage2/nv15-cmplong-sel-1/report.json` main | 短系列は再利用の注記を付ける。生の成功数を、分母の違うパネルの間で比べない |
| fig04_l3e3_distance | M08 | L3・E3 の区間帯と F 2.94・R 3.54・C 3.54、境界の拡大で 0.04m 外 | `stage2/nv15-cmplong-sel-1/selections.jsonl`（L3\|E3 の 6 セル）・report.json per_opportunity | 許容幅を後から変えない。候補の精度は 2 桁 |
| fig05_input_reduction | M09 | 入力削減と適合回復の内訳（8時点） | report.json の inputs_by_point・per_opportunity・eval_point_api | 回復点にも8.2〜25.9%の削減がある。30%以上削減とR回復の同時成立が未観測という範囲で説明 |
| fig06_cost_measured_vs_model | M10 | 左：評価時点の選択費用。右：全提案経路の累積収支 | report.json の eval_point_api・costs_prefix_model_estimate.all_proposals | 右はキャッシュ割引なしのモデル試算とタイトルにも明記 |
| fig07_experiment_index | A01 | 全28実験群の索引 | 元materialsの `ledger/experiment_ledger.json` | E04・E05は実行日未記録。技術確認11件とは別 |
| fig08_a28_decomposition_balance | A28 | 上：K＋H 対 K＋R＋M（補正推定）と実測。下：配分 3 通り × 数え方 2 通り、キャッシュの仮定 | `stage2/input_checks.json` の est_calibrated、report.json の inputs_by_point・costs_prefix_model_estimate | キャッシュの割引は未確認の仮定 |
| fig09_a27_long_points | A27 | 長系列 8 時点の表（距離・適合・C − R・削減） | report.json の per_opportunity・inputs_by_point、input_checks.json | restrictions_visible は全時点 0 |
| fig10_a26_short_v1_v2 | A26 | 短系列のF・R（再利用）・C v1（参考）・C v2 | report_short_v2.json、`compress_v1/nv15-compress-sel-1/report.json` | 修正後の異時点取得で1セル変化。scopeだけの一般的な因果効果とはしない |
| fig11_comparison_inputs | M05 | 3方式が実際に受け取る過去情報を、会話例と共通入力から説明 | `compress.windowed_common`・`compress_v2.build_memory`・`selector.build_user` | 説明用模式図。会話例の3〜4mは説明用で、実測の入力や実験結果ではない |

**作っていない図**
- M02 の「同じ移動でも意味が違う」の模式図。数値を含まない概念図なので、編集側で作る。
- M12 の相談カード。図は不要。
