# ステップ2 無料の接続確認 run_20261205_033725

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

日本語の規則解釈と gold（構造化イベント）の一致: 38/38（期待した解釈状態 35/38）

## 例ごとの終了

| 例 | 入力 | 終了 | ラウンド | 時間 s |
|---|---|---|---|---|
| s2_agree | structured | agreed | 1 | 0.607 |
| s2_agree | ja | agreed | 1 | 0.59 |
| s2_compatible | structured | agreed | 3 | 1.315 |
| s2_compatible | ja | agreed | 3 | 1.327 |
| s2_partial | structured | round_limit | 4 | 1.542 |
| s2_partial | ja | round_limit | 4 | 1.54 |
| s2_hard_withdraw | structured | agreed | 2 | 0.678 |
| s2_hard_withdraw | ja | agreed | 2 | 0.675 |
| s2_hard_keep | structured | round_limit | 2 | 0.745 |
| s2_hard_keep | ja | round_limit | 2 | 0.747 |

## ラウンド×人物（列を分ける: 理想との差／希望の充足／反応／非公開の許容条件）

| 例 | 入力 | 案 | 状態 | 人物 | 理想との差 平均/最大 m | 希望 | 未充足 | 反応 | 非公開条件 |
|---|---|---|---|---|---|---|---|---|---|
| s2_agree | structured | P001 | proposed | A | 2.972/3.029 | 3/3 | – | accept | True |
| s2_agree | structured | P001 | proposed | B | 2.651/4.43 | 2/2 | – | accept | True |
| s2_compatible | structured | P001 | proposed | A | 2.18/3.396 | 1/1 | – | accept | True |
| s2_compatible | structured | P001 | proposed | B | 4.453/6.354 | 1/1 | – | request_change | True |
| s2_compatible | structured | P002 | proposed | A | 2.18/3.396 | 1/1 | – | accept | True |
| s2_compatible | structured | P002 | proposed | B | 4.453/6.354 | 2/2 | – | request_change | True |
| s2_compatible | structured | P003 | proposed | A | 2.268/3.409 | 1/1 | – | accept | True |
| s2_compatible | structured | P003 | proposed | B | 4.54/6.379 | 2/2 | – | accept | True |
| s2_partial | structured | P001 | proposed | A | 4.066/5.025 | 1/2 | A:w001 | request_change | False |
| s2_partial | structured | P001 | proposed | B | 1.851/3.021 | 1/2 | B:w001 | accept | True |
| s2_partial | structured | P002 | proposed | A | 4.106/5.025 | 1/2 | A:w001 | request_change | False |
| s2_partial | structured | P002 | proposed | B | 1.8/2.868 | 1/2 | B:w001 | accept | True |
| s2_partial | structured | P003 | proposed | A | 4.114/5.025 | 1/2 | A:w001 | request_change | False |
| s2_partial | structured | P003 | proposed | B | 1.79/2.839 | 1/2 | B:w001 | accept | True |
| s2_partial | structured | P004 | proposed | A | 4.116/5.025 | 1/2 | A:w001 | request_change | False |
| s2_partial | structured | P004 | proposed | B | 1.789/2.833 | 1/2 | B:w001 | accept | True |
| s2_hard_withdraw | structured | P001 | no_agreement | A | –/– | –/– | – | no_response | – |
| s2_hard_withdraw | structured | P001 | no_agreement | B | –/– | –/– | – | no_response | – |
| s2_hard_withdraw | structured | P002 | proposed | A | 1.323/2.646 | 0/0 | – | accept | True |
| s2_hard_withdraw | structured | P002 | proposed | B | 2.7/5.4 | 0/1 | B:w001 | accept | True |
| s2_hard_keep | structured | P001 | no_agreement | A | –/– | –/– | – | no_response | – |
| s2_hard_keep | structured | P001 | no_agreement | B | –/– | –/– | – | no_response | – |
| s2_hard_keep | structured | P002 | no_agreement | A | –/– | –/– | – | no_response | – |
| s2_hard_keep | structured | P002 | no_agreement | B | –/– | –/– | – | no_response | – |
