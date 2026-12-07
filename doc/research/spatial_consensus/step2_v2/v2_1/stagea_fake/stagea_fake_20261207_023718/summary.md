# 実 LLM 用ランナーの偽通信での通し（stagea_fake_20261207_023718、実 API 呼び出し 0）

偽の応答は規則（I）・台本（P）・規則＋数値生成（FH の代わり）で作った。経路・検証・記録・上限の確認であり、LLM の性能・利用者役の忠実度・合意形成支援の有効性ではない。usage は送信本文の大きさからの推定（実トークンではない）。

## A1（36 件）

- 実行 36・未実行 0・状態 {'clarification': 1, 'ok': 34, 'unsupported': 1}・gold 一致 36/36（偽の I は規則なので規則の一致率と同じ。性能ではない）
- 故障の注入（6件）: [('d1_agree/A-in-1', 'ok', None, 2), ('d1_agree/A-in-2', 'ok', None, 2), ('d1_agree/B-in-1', 'technical_failure', 'format_invalid', 2), ('d1_agree/B-in-2', 'technical_failure', 'format_invalid', 2), ('d1_agree/A-r1-1', 'technical_failure', 'format_invalid', 2), ('d1_agree/B-r1-1', 'ok', None, 1)]

## A2（4対話）

| 対話 | 終了 | 案の状態 | I の結果 | P の手番 | 送信 | 受容方針の違反 | 記録の理想整合 | ディスク往復 |
|---|---|---|---|---|---|---|---|---|
| d3_partial_FH | agreed・2 | proposed, proposed | {'not_interpreted_in_condition': 9} | {'acts': 6, 'no_utterance': 0, 'technical_failure': 0} | {'P:A': 3, 'P:B': 3, 'G_full_history': 2} | 0 | {'A': '0/0', 'B': '0/0'} | True |
| d3_partial_RG | agreed・2 | proposed, proposed | {'clarification': 1, 'ok': 8} | {'acts': 6, 'no_utterance': 0, 'technical_failure': 0} | {'P:A': 3, 'P:B': 3, 'I': 9} | 0 | {'A': '2/2', 'B': '2/2'} | True |
| d4_hard_withdraw_FH | agreed・2 | declined_by_generator, proposed | {'not_interpreted_in_condition': 7} | {'acts': 6, 'no_utterance': 0, 'technical_failure': 0} | {'P:A': 3, 'P:B': 3, 'G_full_history': 2} | 0 | {'A': '0/0', 'B': '0/0'} | True |
| d4_hard_withdraw_RG | agreed・2 | confirmed_contradiction, proposed | {'ok': 7} | {'acts': 6, 'no_utterance': 0, 'technical_failure': 0} | {'P:A': 3, 'P:B': 3, 'I': 7} | 0 | {'A': '1/1', 'B': '1/1'} | True |
| d3_partial_RG_faults | agreed・1 | proposed | {'no_match': 2, 'ok': 5, 'technical_failure': 2} | {'acts': 4, 'no_utterance': 0, 'technical_failure': 0} | {'P:A': 3, 'P:B': 2, 'I': 12} | 0 | {'A': '1/1', 'B': '2/2'} | True |
| d3_partial_FH_faults | agreed・2 | proposed, proposed | {'not_interpreted_in_condition': 9} | {'acts': 6, 'no_utterance': 0, 'technical_failure': 0} | {'P:A': 3, 'P:B': 4, 'G_full_history': 3} | 0 | {'A': '0/0', 'B': '0/0'} | True |
| d4_hard_withdraw_RG_faults | round_limit・3 | confirmed_contradiction, confirmed_contradiction, confirmed_contradiction | {'ok': 5, 'state_apply_failed': 1, 'technical_failure': 1} | {'acts': 6, 'no_utterance': 2, 'technical_failure': 0} | {'P:A': 4, 'P:B': 4, 'I': 8} | 0 | {'A': '1/1', 'B': '2/2'} | True |

## 場面

- 対話の再実行: 失敗 technical_failure（d4_hard_withdraw_FH）→ 再実行 agreed（両方保存、同じ上限で計上）
- 上限での停止（試行16・$0.5）: A1 {'n_targets': 4, 'n_run': 4, 'not_run': 0}、A2 [('d3_partial_FH', 'agreed', None), ('d3_partial_RG', 'stopped_budget', 'attempt_cap')]、not_run 3 件（[('A2', 'd3_partial', 'RG', 'dialogue_remainder'), ('A2', 'd4_hard_withdraw', 'FH', 'not_run'), ('A2', 'd4_hard_withdraw', 'RG', 'not_run')]）。同じ上限での再開: 追加の試行 0・停止のまま True・A1 の行の再利用 4。上限を上げた再開は拒否（True）
- 私的情報の交換（LLM 経路、公開 act を固定）: 支援側一致 True、I の送信本文一致 True、識別値 支援側 0／P・E 側 56、公開発話の変更で I の送信本文が変化 True
- 比較入力の監査: [{'dialogue': 'd3_partial_FH', 'unmet_in_support_requests': 0, 'per_person_in_support_requests': 0, 'unmet_in_p_public': 0, 'ask_in_p_public': 0, 'notices_shown': 0, 'notices_with_layout': 0}, {'dialogue': 'd3_partial_RG', 'unmet_in_support_requests': 0, 'per_person_in_support_requests': 0, 'unmet_in_p_public': 0, 'ask_in_p_public': 0, 'notices_shown': 0, 'notices_with_layout': 0}, {'dialogue': 'd4_hard_withdraw_FH', 'unmet_in_support_requests': 0, 'per_person_in_support_requests': 0, 'unmet_in_p_public': 0, 'ask_in_p_public': 0, 'notices_shown': 2, 'notices_with_layout': 0}, {'dialogue': 'd4_hard_withdraw_RG', 'unmet_in_support_requests': 0, 'per_person_in_support_requests': 0, 'unmet_in_p_public': 0, 'ask_in_p_public': 0, 'notices_shown': 2, 'notices_with_layout': 0}]
- 送信本文の自動監査（A1・A2、実 API と同じ関数）: {'support_requests': 56, 'p_requests': 24, 'private_keys_in_support': 0, 'state_derived_keys_in_support': 0, 'p_private_note_in_support': 0, 'other_person_condition_desc_in_p_public': 0, 'pass': True}
- P の私的根拠の推定トークン（私的ビューだけ）: {'ideal_json': {'max': 168, 'mean': 151}, 'image_extracted': {'max': 1619, 'mean': 960}}

上限の状態（主）: {'budget_version': 'budget-guard-v1', 'caps': {'approved_usd': 100.0, 'max_attempts': 10000, 'max_output_tokens': 10000000, 'per_call_output_cap': 1000, 'prices': {'gpt-6.2-sol': {'input': 2.0, 'output': 10.0}}, 'mode': 'fake (no network; usage is estimated from the request size, not real tokens)'}, 'spent_usd': 1.35133, 'held_usd': 0.107256, 'attempts': 191, 'output_tokens': 33370, 'stopped': None, 'resumed': 0, 'events': 382, 'created_at': '2026-12-06T17:37:19.461126+00:00', 'open_reservations': 0, 'committed_usd': 1.458586}

時間: 14.3 秒
