# 数値照合の結果（2026-12-04 06:55）

- 合計 69 項目、一致 69、不一致 0。
- 期待値は原稿・図表・台帳に書いた値。実際値は元の記録（selections.jsonl・台帳・保存した payload・meta/report）から独立に計算し直した値。

| 区分 | 項目 | 期待 | 実際 | 一致 | 出典 |
|---|---|---|---|---|---|
| 長系列 | F 区間内 | 12 | 12 | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | R 区間内 | 4 | 4 | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | C 区間内 | 10 | 10 | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | 区間ありのセル（各条件） | 12 | 12 | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | 全選択（成功） | 48 | 48 | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | C 対 F（悪化・不変） | {"worse": 2, "same": 10} | {"same": 10, "worse": 2} | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | C 対 F の悪化の固有時点 | ["worse:L3|E3"] | ["worse:L3|E3"] | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | C 対 R（改善・不変） | {"better": 6, "same": 6} | {"better": 6, "same": 6} | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | C 対 R の改善の固有時点 | ["better:L1|E1", "better:L1|E2", "better:L2|E1"] | ["better:L1|E1", "better:L1|E2", "better:L2|E1"] | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | 入力合計 F・R・C（prompt_tokens） | {"F": 93698, "R": 60758, "C": 66564} | {"F": 93698, "R": 60758, "C": 66564} | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | C の入力合計の F 比削減（%） | 29.0 | 29.0 | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | 30% 以上の時点 | ["L1|E3", "L2|E2", "L3|E2", "L3|E3"] | ["L1|E3", "L2|E2", "L3|E2", "L3|E3"] | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | 回復した 3 時点の削減（%） | {"L1|E1": 8.2, "L1|E2": 25.9, "L2|E1": 13.7} | {"L1|E1": 8.2, "L1|E2": 25.9, "L2|E1": 13.7} | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | メモリありの時点数・null の時点数 | [6, 2] | [6, 2] | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | メモリの実増分 C−R の範囲（トークン） | [428, 594] | [428, 594] | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | 30% 以上でメモリありの成功 2 時点は R も成功 | {"L1|E3": true, "L2|E2": true} | {"L1|E3": true, "L2|E2": true} | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | L3・E3 の距離（m） | {"F": [2.94], "R": [3.54], "C": [3.54]} | {"F": [2.94], "R": [3.54], "C": [3.54]} | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | L3・E3 の C の区間外距離（m） | 0.04 | 0.04 | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | 評価時点の選択費用（台帳推計） | {"F": 0.195926, "R": 0.129476, "C": 0.141268} | {"F": 0.195926, "R": 0.129476, "C": 0.141268} | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | 選択費用の C の F 比（%） | -27.9 | -27.9 | ○ | doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/selections.jsonl |
| 長系列 | restrictions_visible（全 8 時点） | [0, 0, 0, 0, 0, 0, 0, 0] | [0, 0, 0, 0, 0, 0, 0, 0] | ○ | stage2/input_checks.json |
| 長系列 | F の手番（L1・L2・L3） | [20, 44, 70, 29, 67, 31, 45, 66] | [20, 44, 70, 29, 67, 31, 45, 66] | ○ | stage2/input_checks.json |
| 長系列 | R・C の手番 | [4, 4, 4, 4, 4, 4, 4, 4] | [4, 4, 4, 4, 4, 4, 4, 4] | ○ | stage2/input_checks.json |
| 長系列 | R・C の窓内の提示案の数 | [1, 1, 1, 1, 1, 1, 1, 1] | [1, 1, 1, 1, 1, 1, 1, 1] | ○ | stage2/opportunities.jsonl（presented_proposals × window_start） |
| 長系列 | 構造の検査の合格 | true | true | ○ | stage2/input_checks.json |
| 長系列 | 実状態の要約と仮状態の差（時点数） | 0 | 0 | ○ | stage2/input_checks.json |
| 台帳 | 第 2 段階の送信数 | 164 | 164 | ○ | python-backend/data/api_ledger.jsonl |
| 台帳 | 第 2 段階の費用（予約込み） | 1.511558 | 1.511558 | ○ | api_ledger.jsonl |
| 台帳 | 解釈の送信・失敗・費用・予約 | [74, 1, 0.659146, 0.029872] | [74, 1, 0.659146, 0.029872] | ○ | api_ledger.jsonl |
| 台帳 | 短系列の送信・費用 | [42, 0.385742] | [42, 0.385742] | ○ | api_ledger.jsonl |
| 台帳 | 台帳全体（送信・費用・出力） | [7951, 59.74666, 1011227] | [7951, 59.74666, 1011227] | ○ | api_ledger.jsonl |
| 短系列 | C v2 区間内（新規 28＋入力不変の旧 C 4） | 26 | 26 | ○ | stage2/nv15-cmplong-short-1/selections.jsonl＋compress_v1 の旧 C |
| 短系列 | 旧 F 区間内（再利用） | 28 | 28 | ○ | compress_v1/nv15-compress-sel-1/selections.jsonl |
| 短系列 | 旧 R 区間内（再利用） | 2 | 2 | ○ | compress_v1/nv15-compress-sel-1/selections.jsonl |
| 短系列 | 参考 C v1 区間内（保持） | 25 | 25 | ○ | compress_v1/nv15-compress-sel-1/selections.jsonl |
| 短系列 | F の時期差の確認（同じ候補） | 14 | 14 | ○ | nv15-cmplong-short-1/selections.jsonl |
| 短系列 | 旧 v1 の C の入力の F 比（実測、%） | -5.2 | -5.2 | ○ | compress_v1/nv15-compress-sel-1/selections.jsonl |
| 短系列 | C v2 の入力の F 比（同時期に取得した F・14 機会、実測、%） | -3.1 | -3.1 | ○ | nv15-cmplong-short-1/selections.jsonl（C 28・F 14） |
| 短系列 | F の手番の範囲 | [7, 25] | [7, 25] | ○ | compress_v1/nv15-compress-hist-1/opportunities.jsonl |
| 図 | fig03 長系列の分子／分母 | [[12, 12], [4, 12], [10, 12]] | [[12, 12], [4, 12], [10, 12]] | ○ | figures/data/fig03 |
| 図 | fig03 短系列の分子／分母 | [[28, 28], [2, 28], [26, 28]] | [[28, 28], [2, 28], [26, 28]] | ○ | figures/data/fig03 |
| 図 | fig04 距離と区間外 | [[2.94, 2.94], [3.54, 3.54], [3.54, 3.54], 0.04, [2.5, 3.5]] | [[2.94, 2.94], [3.54, 3.54], [3.54, 3.54], 0.04, [2.5, 3.5]] | ○ | figures/data/fig04 |
| 図 | fig05 8 点の削減（%） | {"L1|E1": 8.2, "L1|E2": 25.9, "L1|E3": 35.8, "L2|E1": 13.7, "L2|E2": 37.5, "L3|E1": 26.6, "L3|E2": 34.7, "L3|E3": 38.8} | {"L1|E1": 8.2, "L1|E2": 25.9, "L1|E3": 35.8, "L2|E1": 13.7, "L2|E2": 37.5, "L3|E1": 26.6, "L3|E2": 34.7, "L3|E3": 38.8} | ○ | figures/data/fig05 |
| 図 | fig05 分類 | {"L1|E1": "recovered", "L1|E2": "recovered", "L2|E1": "recovered", "L1|E3": "both", "L2|E2": "both", "L3|E1": "nomem", "L3|E2": "nomem", "L3|E3": "cfail"} | {"L1|E1": "recovered", "L1|E2": "recovered", "L1|E3": "both", "L2|E1": "recovered", "L2|E2": "both", "L3|E1": "nomem", "L3|E2": "nomem", "L3|E3": "cfail"} | ○ | figures/data/fig05 |
| 図 | fig05 全体の削減 | 0.2896 | 0.2896 | ○ | figures/data/fig05 |
| 図 | fig06 選択費用 | {"F": 0.195926, "R": 0.129476, "C": 0.141268} | {"F": 0.195926, "R": 0.129476, "C": 0.141268} | ○ | figures/data/fig06 |
| 図 | fig06 モデル試算の範囲（共通・配分・全額） | [[0.0499, 0.0512], [-0.0213, -0.0173], [-0.1881, -0.1567]] | [[0.0499, 0.0512], [-0.0213, -0.0173], [-0.1881, -0.1567]] | ○ | figures/data/fig06 |
| 図 | fig10 短系列 F・R・C v1・C v2 | [[28, 28], [2, 28], [25, 28], [26, 28]] | [[28, 28], [2, 28], [25, 28], [26, 28]] | ○ | figures/data/fig10 |
| 図 | fig09 C−R（実測） | ["442", "428", "594", "497", "497", "0（null）", "0（null）", "445"] | ["442", "428", "594", "497", "497", "0（null）", "0（null）", "445"] | ○ | figures/data/fig09 |
| 実験台帳 | E04 試行・API・費用 | [64, 128, 1.094852] | [64, 128, 1.094852] | ○ | b_llm_comparison/eval-structured-evaluation/meta.json |
| 実験台帳 | E05 試行・API・費用 | [20, 96, 0.425672] | [20, 96, 0.425672] | ○ | b_llm_comparison/eval-nl-evaluation/meta.json |
| 実験台帳 | E04 履歴LLM 対 なし（勝・分・負） | [8, 1, 3] | [8, 1, 3] | ○ | eval-structured-evaluation/report.json |
| 実験台帳 | E04・E05・E06 の生の API 本文の保存 | [0, 0, 0] | [0, 0, 0] | ○ | doc/experiments（api_calls.jsonl の有無） |
| 実験台帳 | 凍結設定 v7 の履歴の上限 | 30 | 30 | ○ | python-backend/config/frozen/config_v7_2026-11-21.json |
| 実験台帳 | E11 履歴LLM の実入力の範囲 | [0, 8] | [0, 8] | ○ | D/D1-structured-1/trace/trials.jsonl |
| 実験台帳 | E12 履歴LLM の実入力の範囲 | [1, 8] | [1, 8] | ○ | D/D1-nl-1/record/api_calls.jsonl |
| 実験台帳 | E12 送信数 | 126 | 126 | ○ | D/D1-nl-1/record/api_calls.jsonl |
| 実験台帳 | E13 送信数・実入力の範囲 | [634, [1, 10]] | [634, [1, 10]] | ○ | D/D2-t0/record/api_calls.jsonl |
| 実験台帳 | E14 系列数・各仮説の n | [2200, 1400, 1400, 1200, 50] | [2200, 1400, 1400, 1200, 50] | ○ | sim-unseen-1/report/report.json |
| 実験台帳 | E16 H・M の選択入力の履歴の範囲 | [[1, 24], [1, 24]] | [[1, 24], [1, 24]] | ○ | distance_v1/dist-C2-t0・dist-C3-t1/record/api_calls.jsonl |
| 実験台帳 | E18 履歴の範囲 | [4, 25] | [4, 25] | ○ | nextver_v15/dev-diag-1/snapshots.jsonl |
| 実験台帳 | E20 履歴の範囲 | [4, 25] | [4, 25] | ○ | nextver_v15/nv15-prelim-hist-1/opportunities.jsonl |
| 実験台帳 | E21 履歴の範囲 | [9, 29] | [9, 29] | ○ | seqdiag_v1/nv15-seqdiag-hist-1/opportunities.jsonl |
| 実験台帳 | E23 履歴の範囲（短・負荷） | [[9, 29], [59, 79]] | [[9, 29], [59, 79]] | ○ | seqdiag_v2/track2 |
| 実験台帳 | E09 未見の発話数（構成案の 42 を訂正） | 43 | 43 | ○ | scope_v3/unseen-v4-1/summary.json |
| 実験台帳 | E18・E19・E20・E21・E23・E25 の送信数 | [323, 179, 695, 153, 88, 160] | [323, 179, 695, 153, 88, 160] | ○ | nextver_v15/budget_nextver.json |
| 実験台帳 | E18・E19・E20・E21・E23・E25 の費用 | [3.311166, 2.242848, 6.582874, 1.590122, 1.654104, 1.399954] | [3.311166, 2.242848, 6.582874, 1.590122, 1.654104, 1.399954] | ○ | nextver_v15/budget_nextver.json |
| 実験台帳 | E02 行数・固有記録・方式数 | [200, 37, 5] | [200, 37, 5] | ○ | net_delta_comparison/judgements.csv |
| 整合 | 台帳・予算・凍結・元結果のハッシュが開始時と同じ（111 ファイル） | [] | [] | ○ | verification/integrity_before.json → integrity_after.json |
