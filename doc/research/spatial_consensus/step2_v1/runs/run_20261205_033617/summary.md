# ステップ2 無料の接続確認 run_20261205_033617

台本の利用者役（規則）と構造化イベント／限定した日本語規則での通し確認。**ステップ2の性能評価ではない**。API 呼び出し 0。

## 確認項目

| 項目 | 結果 |
|---|---|
| 1_no_person_object_mixup | NG |
| 2_request_change_then_reproposal | OK |
| 3_acceptance_does_not_change_wishes | OK |
| 4_no_response_and_stale_not_counted | OK |
| 5_compromise_or_reason | OK |
| 6_records_for_all_end_states | OK |

日本語の規則解釈と gold（構造化イベント）の一致: 42/44（期待した解釈状態 39/44）

## 例ごとの終了

| 例 | 入力 | 終了 | ラウンド | 時間 s |
|---|---|---|---|---|
| s2_agree | structured | agreed | 1 | 0.598 |
| s2_agree | ja | round_limit | 3 | 0.901 |
| s2_compatible | structured | agreed | 3 | 1.295 |
| s2_compatible | ja | agreed | 3 | 1.298 |
| s2_partial | structured | round_limit | 4 | 1.522 |
| s2_partial | ja | round_limit | 4 | 1.48 |
| s2_hard_withdraw | structured | round_limit | 3 | 0.86 |
| s2_hard_withdraw | ja | round_limit | 3 | 0.859 |
| s2_hard_keep | structured | round_limit | 2 | 0.721 |
| s2_hard_keep | ja | round_limit | 2 | 0.727 |

## ラウンド×人物（列を分ける: 理想との差／希望の充足／反応／非公開の許容条件）

| 例 | 入力 | 案 | 状態 | 人物 | 理想との差 平均/最大 m | 希望 | 未充足 | 反応 | 非公開条件 |
|---|---|---|---|---|---|---|---|---|---|
| s2_agree | structured | P001 | proposed | A | 2.94/2.987 | 3/3 | – | accept | True |
| s2_agree | structured | P001 | proposed | B | 2.639/4.381 | 2/2 | – | accept | True |
| s2_compatible | structured | P001 | proposed | A | 2.193/3.507 | 1/1 | – | accept | True |
| s2_compatible | structured | P001 | proposed | B | 4.525/6.463 | 1/1 | – | request_change | True |
| s2_compatible | structured | P002 | proposed | A | 2.193/3.507 | 1/1 | – | accept | True |
| s2_compatible | structured | P002 | proposed | B | 4.525/6.463 | 2/2 | – | request_change | True |
| s2_compatible | structured | P003 | proposed | A | 2.271/3.507 | 1/1 | – | accept | True |
| s2_compatible | structured | P003 | proposed | B | 4.591/6.463 | 2/2 | – | accept | True |
| s2_partial | structured | P001 | proposed | A | 4.066/5.025 | 1/2 | A:w001 | request_change | False |
| s2_partial | structured | P001 | proposed | B | 1.851/3.021 | 1/2 | B:w001 | accept | True |
| s2_partial | structured | P002 | proposed | A | 4.106/5.025 | 1/2 | A:w001 | request_change | False |
| s2_partial | structured | P002 | proposed | B | 1.799/2.866 | 1/2 | B:w001 | accept | True |
| s2_partial | structured | P003 | proposed | A | 4.114/5.025 | 1/2 | A:w001 | request_change | False |
| s2_partial | structured | P003 | proposed | B | 1.79/2.839 | 1/2 | B:w001 | accept | True |
| s2_partial | structured | P004 | proposed | A | 4.116/5.025 | 1/2 | A:w001 | request_change | False |
| s2_partial | structured | P004 | proposed | B | 1.789/2.834 | 1/2 | B:w001 | accept | True |
| s2_hard_withdraw | structured | P001 | no_agreement | A | –/– | –/– | – | no_response | – |
| s2_hard_withdraw | structured | P001 | no_agreement | B | –/– | –/– | – | no_response | – |
| s2_hard_withdraw | structured | P002 | hard_limit_not_met_by_solver | A | 1.343/2.685 | 0/0 | – | hold | False |
| s2_hard_withdraw | structured | P002 | hard_limit_not_met_by_solver | B | 2.681/5.361 | 0/1 | B:w001 | accept | True |
| s2_hard_withdraw | structured | P003 | hard_limit_not_met_by_solver | A | 1.343/2.685 | 0/0 | – | hold | False |
| s2_hard_withdraw | structured | P003 | hard_limit_not_met_by_solver | B | 2.681/5.361 | 0/1 | B:w001 | accept | True |
| s2_hard_keep | structured | P001 | no_agreement | A | –/– | –/– | – | no_response | – |
| s2_hard_keep | structured | P001 | no_agreement | B | –/– | –/– | – | no_response | – |
| s2_hard_keep | structured | P002 | no_agreement | A | –/– | –/– | – | no_response | – |
| s2_hard_keep | structured | P002 | no_agreement | B | –/– | –/– | – | no_response | – |
