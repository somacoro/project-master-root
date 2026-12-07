# ステップ2 v2 開発例の閉ループ実行（台本の利用者役。性能・有効性の検証ではない）

| 例 | モード | 終了 | 案の状態 | 反応（ラウンドごと） | 受容と私的条件 | 記録の忠実度（理想JSON／理想図） | 規則と gold | 分類 | 秒 |
|---|---|---|---|---|---|---|---|---|---|
| d1_agree | rules | agreed・1 | proposed | A:accept,B:accept | 受容∧充足 2・受容∧未充足 0・非受容∧充足 0・非受容∧未充足 0・案なし 0 | {'A': '2/2', 'B': '2/2'}／{'A': '2/2', 'B': '2/2'} | 6/6 | new,new,new,new | 0.72 |
| d1_agree | structured | agreed・1 | proposed | A:accept,B:accept | 受容∧充足 2・受容∧未充足 0・非受容∧充足 0・非受容∧未充足 0・案なし 0 | {'A': '2/2', 'B': '2/2'}／{'A': '2/2', 'B': '2/2'} | — | new,new,new,new | 0.679 |
| d2_compatible | rules | agreed・3 | proposed, proposed, proposed | A:accept,B:request_change; A:accept,B:request_change; A:accept,B:accept | 受容∧充足 4・受容∧未充足 0・非受容∧充足 2・非受容∧未充足 0・案なし 0 | {'A': '1/1', 'B': '2/2'}／{'A': '1/1', 'B': '2/2'} | 8/8 | new,new,new,new | 1.401 |
| d2_compatible | structured | agreed・3 | proposed, proposed, proposed | A:accept,B:request_change; A:accept,B:request_change; A:accept,B:accept | 受容∧充足 4・受容∧未充足 0・非受容∧充足 2・非受容∧未充足 0・案なし 0 | {'A': '1/1', 'B': '2/2'}／{'A': '1/1', 'B': '2/2'} | — | new,new,new,new | 1.43 |
| d3_partial | rules | agreed・2 | proposed, proposed | A:request_change,B:accept; A:accept,B:accept | 受容∧充足 3・受容∧未充足 0・非受容∧充足 0・非受容∧未充足 1・案なし 0 | {'A': '2/2', 'B': '3/3'}／{'A': '2/2', 'B': '3/3'} | 11/11 | new,new,new,new,new,new | 1.078 |
| d3_partial | structured | agreed・2 | proposed, proposed | A:request_change,B:accept; A:accept,B:accept | 受容∧充足 3・受容∧未充足 0・非受容∧充足 0・非受容∧未充足 1・案なし 0 | {'A': '2/2', 'B': '3/3'}／{'A': '2/2', 'B': '3/3'} | — | new,new,new,new,new,new | 1.085 |
| d4_hard_withdraw | rules | agreed・2 | confirmed_contradiction, proposed | A:hold,B:request_change; A:accept,B:accept | 受容∧充足 2・受容∧未充足 0・非受容∧充足 0・非受容∧未充足 0・案なし 2 | {'A': '1/1', 'B': '1/1'}／{'A': '1/1', 'B': '1/1'} | 7/7 | new,new,new | 0.594 |
| d4_hard_withdraw | structured | agreed・2 | confirmed_contradiction, proposed | A:hold,B:request_change; A:accept,B:accept | 受容∧充足 2・受容∧未充足 0・非受容∧充足 0・非受容∧未充足 0・案なし 2 | {'A': '1/1', 'B': '1/1'}／{'A': '1/1', 'B': '1/1'} | — | new,new,new | 0.598 |
| d5_hard_keep | rules | round_limit・2 | confirmed_contradiction, confirmed_contradiction | A:hold,B:no_response; A:hold,B:no_response | 受容∧充足 0・受容∧未充足 0・非受容∧充足 0・非受容∧未充足 0・案なし 4 | {'A': '1/1', 'B': '1/1'}／{'A': '1/1', 'B': '1/1'} | 4/4 | new,new | 0.516 |
| d5_hard_keep | structured | round_limit・2 | confirmed_contradiction, confirmed_contradiction | A:hold,B:no_response; A:hold,B:no_response | 受容∧充足 0・受容∧未充足 0・非受容∧充足 0・非受容∧未充足 0・案なし 4 | {'A': '1/1', 'B': '1/1'}／{'A': '1/1', 'B': '1/1'} | — | new,new | 0.515 |
