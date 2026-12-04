# ステップ1 実行結果（confirm）

- run: `confirm_20261204_200416`、凍結: sc1-576281ad27e1
- 処理: 画像（実画素）→観測→関係JSON・短文→再構成（metric / coarse）→評価。API 呼び出しなし。

## 画像経路

| case | variant | 完走 | ①抽出 | 抽出 最大位置誤差m | 最大yaw誤差° | 関係の誤差内 | ②metric充足 | ③metric再現 | 復元 最大位置誤差m | 最大yaw誤差° | coarse充足 | coarse 最大位置差m | 未解決・注記 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cf_basic | clean | ✓ | 合格 | 0.0023 | 0.083 | 7/7 | 7/7 | 合格 | 0.0 | 0.083 | 7/7 | 0.5322 | – |
| cf_basic | degraded | ✓ | 合格 | 0.0018 | 0.046 | 7/7 | 7/7 | 合格 | 0.0008 | 0.046 | 7/7 | 0.5322 | – |
| cf_ring_stall | clean | ✓ | 合格 | 0.0023 | 0.036 | 34/34 | 34/34 | 合格 | 0.0004 | 0.037 | 34/34 | 0.3005 | – |
| cf_ring_stall | degraded | ✓ | 合格 | 0.0032 | 0.075 | 34/34 | 34/34 | 合格 | 0.0028 | 0.076 | 34/34 | 0.3005 | – |
| cf_rows | clean | ✓ | 合格 | 0.0023 | 0.0 | 46/46 | 46/46 | 合格 | 0.0 | 0.0 | 46/46 | 0.2307 | – |
| cf_rows | degraded | ✓ | 合格 | 0.0043 | 0.115 | 46/46 | 46/46 | 合格 | 0.003 | 0.068 | 46/46 | 0.2502 | – |
| cf_ambiguous | clean | ✓ | 合格 | 0.0023 | 0.02 | 6/6 | 6/6 | 合格 | 0.0 | 0.02 | 6/6 | 2.2999 | bench#1: front (yaw known only modulo 180 deg); inventory:bench: count_mismatch:bench:expected=3:detected=2; count_mismatch:bench:expected=3:detected=2 |
| cf_ambiguous | degraded | ✓ | 合格 | 0.0034 | 0.091 | 6/6 | 6/6 | 合格 | 0.0034 | 0.091 | 6/6 | 2.2999 | bench#1: front (yaw known only modulo 180 deg); inventory:bench: count_mismatch:bench:expected=3:detected=2; count_mismatch:bench:expected=3:detected=2 |
| cf_point_sym | clean | ✓ | 合格 | 0.0023 | 0.061 | 30/30 | 30/30 | 合格 | 0.0 | 0.061 | 30/30 | 0.353 | – |
| cf_point_sym | degraded | ✓ | 合格 | 0.0029 | 0.102 | 30/30 | 30/30 | 合格 | 0.0026 | 0.074 | 30/30 | 0.353 | – |

## JSON補助経路（正解JSONから直接。画像経路の証拠ではない）

| case | 完走 | 関係数 | ③metric再現 | 最大位置誤差m | 最大yaw誤差° | coarse 最大位置差m |
|---|---|---|---|---|---|---|
| cf_basic | ✓ | 7 | 合格 | 0.0 | 0.0 | 0.5322 |
| cf_ring_stall | ✓ | 34 | 合格 | 0.0 | 0.0 | 0.6478 |
| cf_rows | ✓ | 46 | 合格 | 0.0 | 0.0 | 0.3156 |
| cf_ambiguous | ✓ | 7 | 合格 | 0.0 | 0.0 | 0.5783 |
| cf_point_sym | ✓ | 30 | 合格 | 0.0 | 0.0 | 0.3199 |

## 集計（画像経路）

- 完走 10/10、①抽出合格 10/10、③metric再現合格 10/10、coarse充足 10/10、短文整合 10/10
- 完走（処理が最後まで動いた）と品質（事前に固定した許容誤差内）は別に判定している。
- coarse は短文と同じ粗さの関係だけから解いた別配置で、元配置との差は判定に使わない（自由度の確認）。
