# ステップ2 無料の接続確認 run_20261205_035151

台本の利用者役（規則）と構造化イベント／限定した日本語規則での通し確認。**ステップ2の性能評価ではない**。API 呼び出し 0。

## 確認項目

| 項目 | 結果 |
|---|---|
| 1_no_person_object_mixup | OK |
| 2_request_change_then_reproposal | OK |
| 3_acceptance_does_not_change_wishes | OK |
| 4_no_response_and_stale_not_counted | OK |
| 5_compromise_or_reason | OK |
| 6_records_for_all_end_states | OK |

日本語の規則解釈と gold（構造化イベント）の一致: 34/34（期待した解釈状態 34/34）

## 例ごとの終了

| 例 | 入力 | 終了 | ラウンド | 時間 s |
|---|---|---|---|---|
| s2_agree | structured | agreed | 1 | 0.612 |
| s2_agree | ja | agreed | 1 | 0.606 |
| s2_compatible | structured | agreed | 3 | 1.344 |
| s2_compatible | ja | agreed | 3 | 1.345 |
| s2_partial | structured | agreed | 2 | 1.011 |
| s2_partial | ja | agreed | 2 | 1.021 |
| s2_hard_withdraw | structured | agreed | 2 | 0.677 |
| s2_hard_withdraw | ja | agreed | 2 | 0.674 |
| s2_hard_keep | structured | round_limit | 2 | 0.741 |
| s2_hard_keep | ja | round_limit | 2 | 0.737 |

## ラウンド×人物（列を分ける: 理想との差／希望の充足／不満 D／操作目標・不可条件・許容条件／反応／非公開の許容条件）

構造化入力の行だけ（日本語規則の行は results.json。終了と案は同じ）。○＝満たす、×＝満たさない、–＝該当なし。「理想との差」は評価者だけが読む理想配置との一対一対応の中心距離（代理指標）。「非公開条件」は評価者だけが持つ許容条件で、支援側には渡していない。

| 例 | 案 | 状態 | 人物 | 理想との差 平均/最大 m | 希望 充足/有効 | 未充足 | D | 操作目標 | 不可条件 | 許容条件 | 反応 | 非公開条件 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| s2_agree | P001 | proposed | A | 2.972/3.029 | 3/3 | – | 0.0 | – | – | – | accept | ○ |
| s2_agree | P001 | proposed | B | 2.651/4.43 | 2/2 | – | 0.0 | – | – | – | accept | ○ |
| s2_compatible | P001 | proposed | A | 2.18/3.396 | 1/1 | – | 0.0 | – | – | – | accept | ○ |
| s2_compatible | P001 | proposed | B | 4.453/6.354 | 1/1 | – | 0.0 | – | – | – | request_change | ○ |
| s2_compatible | P002 | proposed | A | 2.18/3.396 | 1/1 | – | 0.0 | – | – | – | accept | ○ |
| s2_compatible | P002 | proposed | B | 4.453/6.354 | 2/2 | – | 0.0 | – | – | – | request_change | ○ |
| s2_compatible | P003 | proposed | A | 2.412/3.502 | 1/1 | – | 8e-06 | – | – | – | accept | ○ |
| s2_compatible | P003 | proposed | B | 4.765/6.538 | 2/2 | – | 2e-06 | ○ | – | – | accept | ○ |
| s2_partial | P001 | proposed | A | 4.066/5.025 | 1/2 | A:w001 | 3.380027 | – | – | – | request_change | × |
| s2_partial | P001 | proposed | B | 1.851/3.021 | 1/2 | B:w001 | 3.379973 | – | – | – | accept | ○ |
| s2_partial | P002 | proposed | A | 4.013/5.025 | 1/2 | A:w001 | 2.075239 | ○ | – | – | accept | ○ |
| s2_partial | P002 | proposed | B | 1.936/3.275 | 1/2 | B:w001 | 5.001424 | – | – | – | accept | ○ |
| s2_hard_withdraw | P001 | no_agreement | A | –/– | –/– | – | – | – | – | – | hold | – |
| s2_hard_withdraw | P001 | no_agreement | B | –/– | –/– | – | – | – | – | – | request_change | – |
| s2_hard_withdraw | P002 | proposed | A | 1.323/2.646 | 0/0 | – | None | – | ○ | – | accept | ○ |
| s2_hard_withdraw | P002 | proposed | B | 2.7/5.4 | 0/1 | B:w001 | 37.681797 | – | – | – | accept | ○ |
| s2_hard_keep | P001 | no_agreement | A | –/– | –/– | – | – | – | – | – | hold | – |
| s2_hard_keep | P001 | no_agreement | B | –/– | –/– | – | – | – | – | – | no_response | – |
| s2_hard_keep | P002 | no_agreement | A | –/– | –/– | – | – | – | – | – | hold | – |
| s2_hard_keep | P002 | no_agreement | B | –/– | –/– | – | – | – | – | – | no_response | – |

## ラウンドごとの全員受容（同じ最新案への受容だけを数える。無回答・旧案への受容は数えない）

| 例 | 入力 | ラウンド | 案 | 案の状態 | 反応 | 旧案への反応（数えない） | 全員受容 |
|---|---|---|---|---|---|---|---|
| s2_agree | structured | 1 | P001 | proposed | A:accept, B:accept | – | ○ |
| s2_agree | ja | 1 | P001 | proposed | A:accept, B:accept | – | ○ |
| s2_compatible | structured | 1 | P001 | proposed | A:accept, B:request_change | – | × |
| s2_compatible | structured | 2 | P002 | proposed | A:accept, B:request_change | – | × |
| s2_compatible | structured | 3 | P003 | proposed | A:accept, B:accept | – | ○ |
| s2_compatible | ja | 1 | P001 | proposed | A:accept, B:request_change | – | × |
| s2_compatible | ja | 2 | P002 | proposed | A:accept, B:request_change | – | × |
| s2_compatible | ja | 3 | P003 | proposed | A:accept, B:accept | – | ○ |
| s2_partial | structured | 1 | P001 | proposed | A:request_change, B:accept | – | × |
| s2_partial | structured | 2 | P002 | proposed | A:accept, B:accept | – | ○ |
| s2_partial | ja | 1 | P001 | proposed | A:request_change, B:accept | – | × |
| s2_partial | ja | 2 | P002 | proposed | A:accept, B:accept | – | ○ |
| s2_hard_withdraw | structured | 1 | P001 | no_agreement | A:hold, B:request_change | – | × |
| s2_hard_withdraw | structured | 2 | P002 | proposed | A:accept, B:accept | – | ○ |
| s2_hard_withdraw | ja | 1 | P001 | no_agreement | A:hold, B:request_change | – | × |
| s2_hard_withdraw | ja | 2 | P002 | proposed | A:accept, B:accept | – | ○ |
| s2_hard_keep | structured | 1 | P001 | no_agreement | A:hold, B:no_response | – | × |
| s2_hard_keep | structured | 2 | P002 | no_agreement | A:hold, B:no_response | – | × |
| s2_hard_keep | ja | 1 | P001 | no_agreement | A:hold, B:no_response | – | × |
| s2_hard_keep | ja | 2 | P002 | no_agreement | A:hold, B:no_response | – | × |
