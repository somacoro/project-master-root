<a id="stageb-main-tables"></a>
# 段階B 主比較・補助診断の表（自動生成）

`analysis/spatial_step2_stageb_report.py report` が保存済みの記録・E・書き出しから作る。結果の読み方と限界は結果書を参照。

<a id="primary"></a>
## 1. 主指標（方式別、予定8件）

主指標＝全員が同じ最新の有効案を明示受容して終了し、E もその案で全員の私的条件の充足を確認した件数。失敗・未実行も分母に残す。

| 方式 | 到達/予定 | 初案合意 | 4案の上限 | 提示案数（合計・平均） | 内訳 |
|---|---|---|---|---|---|
| FH | 8/8 | 8 | 0 | 8・1.00 | 到達 8 |
| RG | 6/8 | 4 | 2 | 16・2.00 | 到達 6・未合意（4案の上限） 2 |

場面別の到達（各場面2反復）:

| 場面 | FH | RG |
|---|---|---|
| b1_split_objects | 2/2 | 2/2 |
| b2_shared_distance | 2/2 | 1/2 |
| b3_row_and_yaws | 2/2 | 2/2 |
| b4_partial_initial | 2/2 | 1/2 |

<a id="per-dialogue"></a>
## 2. 対話ごと（予定16件）

反応は案ごとに A/B の公開の反応欄（受＝受容、変＝変更要求、保＝保留）。未合意は最後の有効案、有効な案なしは値なし。理想差は各人の平均（m・°）と二人の和・平均。

| 組 | 方式 | 実行順 | 結果 | 案数 | 反応（案ごと A/B） | 最終案 | E 私的条件 A・B | 理想差 A（m/°） | 理想差 B（m/°） | 和（m/°） | 平均（m/°） | 原記録 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| b1_split_objects__r1 | FH | 1 | 到達 | 1 | P001:受/受 | P001 | satisfied・satisfied | 2.01/30.0 | 1.87/30.0 | 3.88/60.0 | 1.94/30.0 | [公開](../main_real/s2B-main-20261208a/groups/b1_split_objects__r1/FH/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b1_split_objects__r1/FH/evaluator_only/e_scores.json) |
| b1_split_objects__r1 | RG | 2 | 到達 | 1 | P001:受/受 | P001 | satisfied・satisfied | 2.01/30.0 | 1.87/30.0 | 3.88/60.0 | 1.94/30.0 | [公開](../main_real/s2B-main-20261208a/groups/b1_split_objects__r1/RG/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b1_split_objects__r1/RG/evaluator_only/e_scores.json) |
| b2_shared_distance__r1 | FH | 2 | 到達 | 1 | P001:受/受 | P001 | satisfied・satisfied | 0.23/0.0 | 1.20/0.0 | 1.44/0.0 | 0.72/0.0 | [公開](../main_real/s2B-main-20261208a/groups/b2_shared_distance__r1/FH/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b2_shared_distance__r1/FH/evaluator_only/e_scores.json) |
| b2_shared_distance__r1 | RG | 1 | 到達 | 2 | P001:変/変 P002:受/受 | P002 | satisfied・satisfied | 0.33/0.0 | 1.18/0.0 | 1.52/0.0 | 0.76/0.0 | [公開](../main_real/s2B-main-20261208a/groups/b2_shared_distance__r1/RG/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b2_shared_distance__r1/RG/evaluator_only/e_scores.json) |
| b3_row_and_yaws__r1 | FH | 1 | 到達 | 1 | P001:受/受 | P001 | satisfied・satisfied | 1.28/30.0 | 0.82/8.3 | 2.10/38.3 | 1.05/19.2 | [公開](../main_real/s2B-main-20261208a/groups/b3_row_and_yaws__r1/FH/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b3_row_and_yaws__r1/FH/evaluator_only/e_scores.json) |
| b3_row_and_yaws__r1 | RG | 2 | 到達 | 1 | P001:受/受 | P001 | satisfied・satisfied | 2.48/22.1 | 2.01/13.9 | 4.49/36.0 | 2.25/18.0 | [公開](../main_real/s2B-main-20261208a/groups/b3_row_and_yaws__r1/RG/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b3_row_and_yaws__r1/RG/evaluator_only/e_scores.json) |
| b4_partial_initial__r1 | FH | 2 | 到達 | 1 | P001:受/受 | P001 | satisfied・satisfied | 3.35/60.0 | 0.00/60.0 | 3.35/120.0 | 1.68/60.0 | [公開](../main_real/s2B-main-20261208a/groups/b4_partial_initial__r1/FH/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b4_partial_initial__r1/FH/evaluator_only/e_scores.json) |
| b4_partial_initial__r1 | RG | 1 | 未合意（4案の上限） | 4 | P001:変/受 P002:変/受 P003:変/受 P004:変/受 | P004 | violated・satisfied | 3.07/69.9 | 0.32/50.1 | 3.39/120.0 | 1.69/60.0 | [公開](../main_real/s2B-main-20261208a/groups/b4_partial_initial__r1/RG/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b4_partial_initial__r1/RG/evaluator_only/e_scores.json) |
| b1_split_objects__r2 | FH | 2 | 到達 | 1 | P001:受/受 | P001 | satisfied・satisfied | 2.01/30.0 | 1.87/30.0 | 3.88/60.0 | 1.94/30.0 | [公開](../main_real/s2B-main-20261208a/groups/b1_split_objects__r2/FH/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b1_split_objects__r2/FH/evaluator_only/e_scores.json) |
| b1_split_objects__r2 | RG | 1 | 到達 | 1 | P001:受/受 | P001 | satisfied・satisfied | 2.02/25.2 | 1.86/34.8 | 3.88/60.0 | 1.94/30.0 | [公開](../main_real/s2B-main-20261208a/groups/b1_split_objects__r2/RG/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b1_split_objects__r2/RG/evaluator_only/e_scores.json) |
| b2_shared_distance__r2 | FH | 1 | 到達 | 1 | P001:受/受 | P001 | satisfied・satisfied | 0.33/0.0 | 1.18/0.0 | 1.52/0.0 | 0.76/0.0 | [公開](../main_real/s2B-main-20261208a/groups/b2_shared_distance__r2/FH/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b2_shared_distance__r2/FH/evaluator_only/e_scores.json) |
| b2_shared_distance__r2 | RG | 2 | 未合意（4案の上限） | 4 | P001:変/変 P002:変/変 P003:変/変 P004:変/変 | P004 | satisfied・satisfied | 0.40/0.5 | 1.09/0.5 | 1.49/1.0 | 0.74/0.5 | [公開](../main_real/s2B-main-20261208a/groups/b2_shared_distance__r2/RG/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b2_shared_distance__r2/RG/evaluator_only/e_scores.json) |
| b3_row_and_yaws__r2 | FH | 2 | 到達 | 1 | P001:受/受 | P001 | satisfied・satisfied | 0.72/12.0 | 0.82/9.7 | 1.54/21.7 | 0.77/10.8 | [公開](../main_real/s2B-main-20261208a/groups/b3_row_and_yaws__r2/FH/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b3_row_and_yaws__r2/FH/evaluator_only/e_scores.json) |
| b3_row_and_yaws__r2 | RG | 1 | 到達 | 2 | P001:変/変 P002:受/受 | P002 | satisfied・satisfied | 3.19/19.3 | 2.52/10.5 | 5.71/29.8 | 2.86/14.9 | [公開](../main_real/s2B-main-20261208a/groups/b3_row_and_yaws__r2/RG/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b3_row_and_yaws__r2/RG/evaluator_only/e_scores.json) |
| b4_partial_initial__r2 | FH | 1 | 到達 | 1 | P001:受/受 | P001 | satisfied・satisfied | 3.35/60.0 | 0.00/60.0 | 3.35/120.0 | 1.68/60.0 | [公開](../main_real/s2B-main-20261208a/groups/b4_partial_initial__r2/FH/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b4_partial_initial__r2/FH/evaluator_only/e_scores.json) |
| b4_partial_initial__r2 | RG | 2 | 到達 | 1 | P001:受/受 | P001 | satisfied・satisfied | 2.96/57.3 | 0.43/62.7 | 3.38/120.0 | 1.69/60.0 | [公開](../main_real/s2B-main-20261208a/groups/b4_partial_initial__r2/RG/support/support_record.json)・[E](../main_real/s2B-main-20261208a/groups/b4_partial_initial__r2/RG/evaluator_only/e_scores.json) |

E が全員の私的条件の充足を確認したが、全員の受容で終わらなかった案（機会があったのに合意しなかった例）:

- b2_shared_distance__r2 RG: P004
- b3_row_and_yaws__r2 RG: P001

<a id="group-compare"></a>
## 3. 組ごとの対照（同点・悪化）

| 組 | 主指標 | 理想差の和 FH−RG（m・°） | FH 初期比（m・°） | RG 初期比（m・°） |
|---|---|---|---|---|
| b1_split_objects__r1 | 同点（両方到達） | -0.00・0.0 | -0.49・0.0 | -0.48・0.0 |
| b2_shared_distance__r1 | 同点（両方到達） | -0.08・0.0 | -2.47・0.0 | -2.39・0.0 |
| b3_row_and_yaws__r1 | 同点（両方到達） | -2.39・2.3 | -9.40・-180.0 | -7.00・-182.3 |
| b4_partial_initial__r1 | FHのみ到達 | -0.04・0.0 | 0.00・0.0 | 0.04・0.0（位置悪化） |
| b1_split_objects__r2 | 同点（両方到達） | -0.00・0.0 | -0.49・0.0 | -0.49・0.0 |
| b2_shared_distance__r2 | FHのみ到達 | 0.03・-1.0 | -2.39・0.0 | -2.42・1.0（向き悪化） |
| b3_row_and_yaws__r2 | 同点（両方到達） | -4.17・-8.1 | -9.95・-196.7 | -5.78・-188.6 |
| b4_partial_initial__r2 | 同点（両方到達） | -0.03・0.0 | 0.00・0.0 | 0.03・0.0（位置悪化） |

初期比は最終（合意案または最後の有効案）の理想差の和 − 公開初期配置の理想差の和。正の値は理想から遠ざかった（悪化。位置 0.01 m・向き 0.5° を超えるもの）。

<a id="numeric"></a>
## 4. 具体値が初めて指定された時点（stageb-numeric-spec-v1）

両人の公開発話を合わせ、希望として距離・角度・座標・移動量の具体値が初めて指定された時点。自然に生じた言い方の記述で、因果ではない。初発は方式間で共通で、その後に具体化する機会は対話の長さで変わる。

| 方式 | 共有初発から明示 | 初案提示後に初めて明示 | 終了まで指定なし | 分類不能（未実行・欠測・途中終了） |
|---|---|---|---|---|
| FH | 6（到達 6） | 0（到達 0） | 2（到達 2） | 0（到達 0） |
| RG | 6（到達 4） | 0（到達 0） | 2（到達 2） | 0（到達 0） |

| 組 | 方式 | 分類 | 最初の発話 |
|---|---|---|---|
| b1_split_objects__r1 | FH | 共有初発から明示 | A-in-1 |
| b1_split_objects__r1 | RG | 共有初発から明示 | A-in-1 |
| b2_shared_distance__r1 | FH | 共有初発から明示 | A-in-1 |
| b2_shared_distance__r1 | RG | 共有初発から明示 | A-in-1 |
| b3_row_and_yaws__r1 | FH | 終了まで指定なし | — |
| b3_row_and_yaws__r1 | RG | 終了まで指定なし | — |
| b4_partial_initial__r1 | FH | 共有初発から明示 | B-in-2 |
| b4_partial_initial__r1 | RG | 共有初発から明示 | B-in-2 |
| b1_split_objects__r2 | FH | 共有初発から明示 | A-in-1 |
| b1_split_objects__r2 | RG | 共有初発から明示 | A-in-1 |
| b2_shared_distance__r2 | FH | 共有初発から明示 | A-in-1 |
| b2_shared_distance__r2 | RG | 共有初発から明示 | A-in-1 |
| b3_row_and_yaws__r2 | FH | 終了まで指定なし | — |
| b3_row_and_yaws__r2 | RG | 終了まで指定なし | — |
| b4_partial_initial__r2 | FH | 共有初発から明示 | B-in-2 |
| b4_partial_initial__r2 | RG | 共有初発から明示 | B-in-2 |

<a id="public-wish"></a>
## 5. 公開希望の採点（public-wish-score-b-v1、最終案）

最終案（合意案または最後の有効案）で、その案より前に述べられた公開希望の単位を採点した数。出所は共有初発／方式の対話。研究者の採点基準で、本人の受容とは別。

| 組 | 方式 | 最終案 | 共有初発 満/未/不能 | 方式の対話 満/未/不能 | 列（row）の単位 | 台数（count）の単位 | 後続案なしの単位 |
|---|---|---|---|---|---|---|---|
| b1_split_objects__r1 | FH | P001 | 3/0/3 | 0/0/0 | — | — | 0 |
| b1_split_objects__r1 | RG | P001 | 3/1/2 | 0/0/0 | — | — | 0 |
| b2_shared_distance__r1 | FH | P001 | 8/1/2 | 0/0/0 | — | — | 0 |
| b2_shared_distance__r1 | RG | P002 | 8/0/0 | 1/0/3 | — | — | 0 |
| b3_row_and_yaws__r1 | FH | P001 | 15/1/0 | 0/0/0 | A-in-1:2:satisfied（軸 EW・列の幅 0.00 m）、B-in-1:3:satisfied（軸 EW・列の幅 0.00 m） | — | 0 |
| b3_row_and_yaws__r1 | RG | P001 | 11/5/0 | 0/0/0 | A-in-1:2:satisfied（軸 EW・列の幅 0.12 m）、B-in-1:3:satisfied（軸 EW・列の幅 0.12 m） | — | 0 |
| b4_partial_initial__r1 | FH | P001 | 7/1/3 | 0/0/0 | — | — | 0 |
| b4_partial_initial__r1 | RG | P004 | 6/2/3 | 4/1/0 | — | — | 5 |
| b1_split_objects__r2 | FH | P001 | 4/0/2 | 0/0/0 | — | — | 0 |
| b1_split_objects__r2 | RG | P001 | 4/0/2 | 0/0/0 | — | — | 0 |
| b2_shared_distance__r2 | FH | P001 | 11/1/1 | 0/0/0 | — | — | 0 |
| b2_shared_distance__r2 | RG | P004 | 11/1/1 | 1/0/1 | — | — | 10 |
| b3_row_and_yaws__r2 | FH | P001 | 13/2/0 | 0/0/0 | A-in-1:2:satisfied（軸 EW・列の幅 0.00 m）、B-in-1:3:satisfied（軸 EW・列の幅 0.00 m） | — | 0 |
| b3_row_and_yaws__r2 | RG | P002 | 8/7/0 | 1/0/2 | A-in-1:2:unsatisfied（軸 EW・列の幅 0.33 m）、B-in-1:3:unsatisfied（軸 EW・列の幅 0.33 m） | — | 0 |
| b4_partial_initial__r2 | FH | P001 | 7/0/4 | 0/0/0 | — | — | 0 |
| b4_partial_initial__r2 | RG | P001 | 6/1/4 | 0/0/0 | — | — | 0 |

<a id="natural-correction"></a>
## 6. 自然対話の最初の訂正（stageb-natural-correction-v1）

固定履歴での改善（§7）とは別の表。本人役がその案を受容したかは §1・§2。

| 方式 | 初案合意 | 訂正なし | 訂正あり次案なし | 相手の既充足希望なし | 判定不能 | 採点あり | 未実行 | 採点ありのうち ①改善・②維持・③両方 |
|---|---|---|---|---|---|---|---|---|
| FH | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0・0・0 |
| RG | 4 | 0 | 0 | 0 | 0 | 4 | 0 | 3・3・2 |

| 組 | 方式 | 分類 | 訂正の発話（訂正者） | 基準案→次案 | 訂正の対象 | ①改善 | ②維持（対象数） | ③両方 |
|---|---|---|---|---|---|---|---|---|
| b1_split_objects__r1 | FH | 初案合意 | —（—） | —→— | — | — | —（0） | — |
| b1_split_objects__r1 | RG | 初案合意 | —（—） | —→— | — | — | —（0） | — |
| b2_shared_distance__r1 | FH | 初案合意 | —（—） | —→— | — | — | —（0） | — |
| b2_shared_distance__r1 | RG | 採点あり | A-r1-1（A） | P001→P002 | A-r1-1:3 | improved | maintained（4） | both |
| b3_row_and_yaws__r1 | FH | 初案合意 | —（—） | —→— | — | — | —（0） | — |
| b3_row_and_yaws__r1 | RG | 初案合意 | —（—） | —→— | — | — | —（0） | — |
| b4_partial_initial__r1 | FH | 初案合意 | —（—） | —→— | — | — | —（0） | — |
| b4_partial_initial__r1 | RG | 採点あり | A-r1-1（A） | P001→P002 | A-r1-1:4、A-r1-1:5 | not_improved | maintained（3） | not_both |
| b1_split_objects__r2 | FH | 初案合意 | —（—） | —→— | — | — | —（0） | — |
| b1_split_objects__r2 | RG | 初案合意 | —（—） | —→— | — | — | —（0） | — |
| b2_shared_distance__r2 | FH | 初案合意 | —（—） | —→— | — | — | —（0） | — |
| b2_shared_distance__r2 | RG | 採点あり | A-r1-1（A） | P001→P002 | A-r1-1:1、A-r1-1:2 | improved | maintained（4） | both |
| b3_row_and_yaws__r2 | FH | 初案合意 | —（—） | —→— | — | — | —（0） | — |
| b3_row_and_yaws__r2 | RG | 採点あり | A-r1-1（A） | P001→P002 | A-r1-1:1、A-r1-1:2、A-r1-1:3 | improved | not_maintained（6） | not_both |
| b4_partial_initial__r2 | FH | 初案合意 | —（—） | —→— | — | — | —（0） | — |
| b4_partial_initial__r2 | RG | 初案合意 | —（—） | —→— | — | — | —（0） | — |

<a id="aux"></a>
## 7. 補助診断（固定履歴4件×2方式、予定4件／方式）

固定した公開履歴・共通の直前案 P001・訂正1件から、各方式が次案 P002 を1つ作る。①訂正の対象が希望した方向に改善（研究者基準）、②相手の有効な既充足希望をすべて維持、③同じ次案で両方。本人役の受容とは別（P の送信なし）。

| 方式 | ①改善 | ②維持 | ③両方 | 未生成 | 判定不能を含む | 未実行 |
|---|---|---|---|---|---|---|
| FH | 4/4 | 4/4 | 4/4 | 0 | 0 | 0 |
| RG | 2/4 | 4/4 | 2/4 | 0 | 0 | 0 |

| 履歴 | 種類 | 訂正者 | 方式 | P002 | 測った変化 | ①改善 | ②維持（有効な維持対象数） | ③両方 | 記録 |
|---|---|---|---|---|---|---|---|---|---|
| h1_distance | distance | A | FH | proposed | 距離 3.20→1.50 m | improved | maintained（2） | both | [採点](../aux_real/s2B-aux-20261208a/histories/h1_distance/FH/evaluator_only/aux_summary.json) |
| h1_distance | distance | A | RG | proposed | 距離 3.20→3.20 m | not_improved | maintained（2） | not_both | [採点](../aux_real/s2B-aux-20261208a/histories/h1_distance/RG/evaluator_only/aux_summary.json) |
| h2_orientation | orientation | B | FH | proposed | 正面の向きの差 45.0→0.0° | improved | maintained（1） | both | [採点](../aux_real/s2B-aux-20261208a/histories/h2_orientation/FH/evaluator_only/aux_summary.json) |
| h2_orientation | orientation | B | RG | proposed | 正面の向きの差 45.0→0.0° | improved | maintained（1） | both | [採点](../aux_real/s2B-aux-20261208a/histories/h2_orientation/RG/evaluator_only/aux_summary.json) |
| h3_row | row | A | FH | proposed | 列の幅 1.00→0.00 m | improved | maintained（1） | both | [採点](../aux_real/s2B-aux-20261208a/histories/h3_row/FH/evaluator_only/aux_summary.json) |
| h3_row | row | A | RG | proposed | 列の幅 1.00→0.41 m | improved | maintained（1） | both | [採点](../aux_real/s2B-aux-20261208a/histories/h3_row/RG/evaluator_only/aux_summary.json) |
| h4_position | position | B | FH | proposed | 指定方向への移動 1.00 m | improved | maintained（2） | both | [採点](../aux_real/s2B-aux-20261208a/histories/h4_position/FH/evaluator_only/aux_summary.json) |
| h4_position | position | B | RG | proposed | 指定方向への移動 0.00 m | not_improved | maintained（2） | not_both | [採点](../aux_real/s2B-aux-20261208a/histories/h4_position/RG/evaluator_only/aux_summary.json) |

<a id="costs"></a>
## 8. 費用・試行（共有台帳の run ID 別）

| run | 行（試行） | 費用 USD | 役割別（試行・USD） | 出力上限到達 | 課金不明 |
|---|---|---|---|---|---|
| s2B-main-20261208a | 131 | 1.188918 | P 64・0.4189・G_full_history 8・0.0245・I 59・0.7455 | 1 | 0 |
| s2B-aux-20261208a | 18 | 0.136638 | G_full_history 4・0.0129・I 14・0.1238 | 0 | 0 |

共有台帳: 段階B開始時 61.289042 USD・8143 行 → 現在 62.614598 USD・8292 行（差 1.325556 USD・149 行。並行作業があればその分も含む）。cost_usd = prompt x $2 + completion x $10 per 1M tokens (no cache discount; conservative)

