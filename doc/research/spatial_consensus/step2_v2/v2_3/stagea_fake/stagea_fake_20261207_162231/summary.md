# v2.3 段階Aランナーの無料確認（stagea_fake_20261207_162231、実 API 呼び出し 0）

偽の応答（規則・台本）と偽の送信口・偽 HTTP・一時台帳による経路・記録・上限・再開の確認。LLM の性能・利用者役の忠実度・FH と RG の優劣ではない。

## M1 主（A1 36件 → A2 4対話、偽の送信口）

- A1: {'n_targets': 36, 'n_completed': 36, 'n_interrupted': 0, 'n_not_run': 0, 'statuses': {'clarification': 1, 'ok': 34, 'unsupported': 1}, 'match_gold': '36/36', 'reused_from_saved': 0, 'calls_logged_this_process': {'support': 36, 'pe': 0}}
- 再実行の判断: [{'dialogue': 'd3_partial_FH', 'decision': 'not_eligible', 'final_class': None, 'end': 'agreed', 'slot_consumed_by': None}, {'dialogue': 'd3_partial_RG', 'decision': 'not_eligible', 'final_class': None, 'end': 'agreed', 'slot_consumed_by': None}, {'dialogue': 'd4_hard_withdraw_FH', 'decision': 'not_eligible', 'final_class': None, 'end': 'agreed', 'slot_consumed_by': None}, {'dialogue': 'd4_hard_withdraw_RG', 'decision': 'not_eligible', 'final_class': None, 'end': 'agreed', 'slot_consumed_by': None}]
- not_run: []・中断: []
- 送信本文の監査: {'support_requests': 56, 'p_requests': 24, 'private_keys_in_support': 0, 'state_derived_keys_in_support': 0, 'p_private_note_in_support': 0, 'other_person_condition_desc_in_p_public': 0, 'pass': True}
- 整合: {'budget_attempts': 80, 'logged_attempts': 80, 'uncertain_attempts': 0, 'attempts_consistent': True, 'budget_spent_usd': 0.61161, 'logged_spent_usd': 0.61161, 'budget_held_usd': 0.0, 'logged_held_plus_uncertain_usd': 0.0, 'usd_consistent': True, 'open_reservations': 0, 'duplicate_attempt_records': 0, 'units_started_more_than_once': []}
- 試行単位の照合: {'attempt_rows_equal_budget_attempts': True, 'sum_local_usd_equals_budget': True, 'sum_local_output_equals_budget': True, 'no_duplicate_send_records': True, 'send_record_missing_only_for_recovered_or_in_flight': True, 'no_open_reservations': True, 'all': True}

| 対話 | 終了 | 案 | ③終了判定（値） | ③の出所・根拠 | ①明示なしの理由 | 同じ案IDの全員受容（①／③） | 遅れた反応 | O22 |
|---|---|---|---|---|---|---|---|---|
| d3_partial_FH | agreed | ['proposed', 'proposed'] | [{'A': 'request_change', 'B': 'accept'}, {'A': 'accept', 'B': 'accept'}] | [{'A': ('explicit', 'A-r1-1'), 'B': ('explicit', 'B-r1-1')}, {'A': ('explicit', 'A-r2-1'), 'B': ('explicit', 'B-r2-1')}] | {} | {'P001': {'explicit_accept_all_same_pid': False, 'end_judgement_all_accept': False}, 'P002': {'explicit_accept_all_same_pid': True, 'end_judgement_all_accept': True}} | 0 | {'applicable': False, 'opportunities': 0, 'evaluable_opportunities': 0, 'recovery_rate': 'not_applicable'} |
| d3_partial_RG | agreed | ['proposed', 'proposed'] | [{'A': 'request_change', 'B': 'accept'}, {'A': 'accept', 'B': 'accept'}] | [{'A': ('explicit', 'A-r1-1'), 'B': ('explicit', 'B-r1-1')}, {'A': ('explicit', 'A-r2-1'), 'B': ('explicit', 'B-r2-1')}] | {} | {'P001': {'explicit_accept_all_same_pid': False, 'end_judgement_all_accept': False}, 'P002': {'explicit_accept_all_same_pid': True, 'end_judgement_all_accept': True}} | 0 | {'applicable': True, 'opportunities': 1, 'evaluable_opportunities': 0, 'recovery_rate': 'not_evaluated'} |
| d4_hard_withdraw_FH | agreed | ['declined_by_generator', 'proposed'] | [{'A': 'no_response', 'B': 'no_response'}, {'A': 'accept', 'B': 'accept'}] | [{'A': ('system', None), 'B': ('system', None)}, {'A': ('explicit', 'A-r2-1'), 'B': ('explicit', 'B-r2-1')}] | {'no_reaction_field': 2} | {'P001': {'explicit_accept_all_same_pid': False, 'end_judgement_all_accept': False}, 'P002': {'explicit_accept_all_same_pid': True, 'end_judgement_all_accept': True}} | 0 | {'applicable': False, 'opportunities': 0, 'evaluable_opportunities': 0, 'recovery_rate': 'not_applicable'} |
| d4_hard_withdraw_RG | agreed | ['confirmed_contradiction', 'proposed'] | [{'A': 'hold', 'B': 'request_change'}, {'A': 'accept', 'B': 'accept'}] | [{'A': ('i_interpreted', 'A-r1-1'), 'B': ('i_interpreted', 'B-r1-2')}, {'A': ('explicit', 'A-r2-1'), 'B': ('explicit', 'B-r2-1')}] | {'no_reaction_field': 2} | {'P001': {'explicit_accept_all_same_pid': False, 'end_judgement_all_accept': False}, 'P002': {'explicit_accept_all_same_pid': True, 'end_judgement_all_accept': True}} | 0 | {'applicable': True, 'opportunities': 0, 'evaluable_opportunities': 0, 'recovery_rate': 'not_evaluated'} |

## C1 識別値の役割別監査（検出した本文／監査した本文）

| 区分 | 検出／監査 | 状態 |
|---|---|---|
| owner_P | 6/6 | observed |
| other_P_same_case | 0/6 | observed |
| other_P_other_cases | 0/12 | observed |
| support_I | 0/52 | observed |
| support_G_full_history | 0/4 | observed |

完了条件: True・想定外の検出: []

## d4 人物B（評価側の読み取りによる時点別の判定）

- d4_hard_withdraw_FH: n=2・判定不能=0・配置無し=1・充足率={'numerator': 1, 'denominator': 1, 'value': 1.0}・方針=0/1
  - r1 P001: no_layout（before_withdrawal_or_unknown）生の評価値=None・①=none(no_reaction_field)・③=no_response(system)・終了=agreed
  - r2 P002: satisfied（after_withdrawal）生の評価値=True・①=accept(None)・③=accept(explicit)・終了=agreed
- d4_hard_withdraw_RG: n=2・判定不能=0・配置無し=1・充足率={'numerator': 1, 'denominator': 1, 'value': 1.0}・方針=0/1
  - r1 P001: no_layout（before_withdrawal_or_unknown）生の評価値=None・①=none(no_reaction_field)・③=request_change(i_interpreted)・終了=agreed
  - r2 P002: satisfied（after_withdrawal）生の評価値=True・①=accept(None)・③=accept(explicit)・終了=agreed

## M2 実送信と同じランナー（偽 HTTP・一時台帳）: ok=True

```json
{
 "local": {
  "attempts": 80,
  "spent_usd": 0.52657,
  "held_usd": 0.0,
  "output_tokens": 3200,
  "open": 0,
  "uncertain": 0
 },
 "ledger": {
  "rows": 80,
  "cost_usd": 0.52657,
  "reserved_usd": 0,
  "output_tokens": 3200,
  "by_status": {
   "ok": 80
  }
 },
 "reruns_in_journal": [],
 "rerun_decisions": [
  [
   "A2:d3_partial_FH",
   "not_eligible"
  ],
  [
   "A2:d3_partial_RG",
   "not_eligible"
  ],
  [
   "A2:d4_hard_withdraw_FH",
   "not_eligible"
  ],
  [
   "A2:d4_hard_withdraw_RG",
   "not_eligible"
  ]
 ],
 "slot_records": 0
}
```

## L 中断と再開（実送信と同じランナー）

- L1_gap_a: ok=True
- L2_gap_b: ok=True
- L3_gap_c: ok=True
- L3b_reflection_before_mark: ok=True
- L4_two_eligible_repeated: ok=True
- L5_same_body_attempts: ok=True

| 間隙 | 修正前（v2.2）手元 vs 台帳 | 修正後（v2.3）手元 vs 台帳 |
|---|---|---|
| gap_a_decision_slot | {'attempts': (20, 20), 'usd': (0.215998, 0.215998), 'output_tokens': (6560, 6560), 'reruns': ['A2:d3_partial_FH_rerun1', 'A2:d4_hard_withdraw_FH_rerun1']} | {'attempts': (12, 12), 'usd': (0.118596, 0.118596), 'output_tokens': (6240, 6240), 'reruns': ['A2:d3_partial_FH_rerun1']} |
| gap_b_ledger_settle | {'attempts': (13, 14), 'usd': (0.122464, 0.132938), 'output_tokens': (1480, 1520), 'reruns': []} | {'attempts': (13, 13), 'usd': (0.048112, 0.048112), 'output_tokens': (520, 520), 'reruns': []} |
| gap_c_hold_ledger | {'attempts': (13, 12), 'usd': (0.122464, 0.10239), 'output_tokens': (1480, 480), 'reruns': []} | {'attempts': (13, 13), 'usd': (0.063768, 0.063768), 'output_tokens': (1480, 1480), 'reruns': []} |

### L1_gap_a

| プロセス | 結果 | 送信 | 手元（試行・実額・留保・出力） | 台帳（行・実額・予約・出力） | 照合 |
|---|---|---|---|---|---|
| P1: crash between the rerun decision save and the slot record (d3 FH) | crashed: injected interruption at checkpoint between_decision_and_slot | 4 | 4・0.007394・0.0327・2080 | 4・0.007394・0.0327・2080 | True |
| P2: resume | completed | 8 | 12・0.021828・0.096768・6240 | 12・0.021828・0.096768・6240 | True |
| P3: resume again (no-op) | completed | 0 | 12・0.021828・0.096768・6240 | 12・0.021828・0.096768・6240 | True |

### L2_gap_b

| プロセス | 結果 | 送信 | 手元（試行・実額・留保・出力） | 台帳（行・実額・予約・出力） | 照合 |
|---|---|---|---|---|---|
| P1: crash after the shared ledger row of send 5, before the local settle | crashed: injected interruption at checkpoint after_ledger_row:5 | 5 | 5・0.014636・0.0・160 | 5・0.019054・0・200 | False |
| P2: resume | completed | 8 | 13・0.048112・0.0・520 | 13・0.048112・0・520 | True |
| P3: resume again (no-op) | completed | 0 | 13・0.048112・0.0・520 | 13・0.048112・0・520 | True |

### L3_gap_c

| プロセス | 結果 | 送信 | 手元（試行・実額・留保・出力） | 台帳（行・実額・予約・出力） | 照合 |
|---|---|---|---|---|---|
| P1: crash in flight at send 5 (no ledger row) | crashed: in flight at send 5 (before any ledger write) | 5 | 5・0.014636・0.0・160 | 4・0.014636・0・160 | False |
| P2: resume; crash after the local hold, before the ledger reflection | crashed: injected interruption at checkpoint after_local_hold | 0 | 5・0.014636・0.020074・1160 | 4・0.014636・0・160 | False |
| P3: resume again (reflection) | completed | 8 | 13・0.043694・0.020074・1480 | 13・0.043694・0.020074・1480 | True |
| P4: resume a third time (no-op) | completed | 0 | 13・0.043694・0.020074・1480 | 13・0.043694・0.020074・1480 | True |

### L3b_reflection_before_mark

| プロセス | 結果 | 送信 | 手元（試行・実額・留保・出力） | 台帳（行・実額・予約・出力） | 照合 |
|---|---|---|---|---|---|
| P1: crash in flight at send 5 (no ledger row) | crashed: in flight at send 5 (before any ledger write) | 5 | 5・0.014636・0.0・160 | 4・0.014636・0・160 | False |
| P2: resume; crash after the reflection row, before the mark | crashed: injected interruption at checkpoint after_ledger_reflection_b | 0 | 5・0.014636・0.020074・1160 | 5・0.014636・0.020074・1160 | True |
| P3: resume again | completed | 8 | 13・0.043694・0.020074・1480 | 13・0.043694・0.020074・1480 | True |
| P4: resume a third time (no-op) | completed | 0 | 13・0.043694・0.020074・1480 | 13・0.043694・0.020074・1480 | True |

### L4_two_eligible_repeated

| プロセス | 結果 | 送信 | 手元（試行・実額・留保・出力） | 台帳（行・実額・予約・出力） | 照合 |
|---|---|---|---|---|---|
| P1: d3 FH ends transient; crash between decision and slot | crashed: injected interruption at checkpoint between_decision_and_slot | 4 | 4・0.007394・0.0327・2080 | 4・0.007394・0.0327・2080 | True |
| P2: resume; the d3 rerun is interrupted after its 3rd ledger row (before the local settle) | crashed: injected interruption after the ledger row of attempt 74b5425 | 3 | 7・0.014788・0.0327・2160 | 7・0.017716・0.0327・2200 | False |
| P3: resume (d4 FH runs, ends transient) | completed | 4 | 11・0.024756・0.064068・4280 | 11・0.024756・0.064068・4280 | True |
| P4: resume again (no-op) | completed | 0 | 11・0.024756・0.064068・4280 | 11・0.024756・0.064068・4280 | True |

### L5_same_body_attempts

| プロセス | 結果 | 送信 | 手元（試行・実額・留保・出力） | 台帳（行・実額・予約・出力） | 照合 |
|---|---|---|---|---|---|
| P1: d4 FH generator answers invalid JSON, retried with the same body; crash after the 2nd attempt's ledger row | crashed: injected interruption after the ledger row of attempt 1b64f02 | 4 | 4・0.009702・0.0・120 | 4・0.012364・0・160 | False |
| P2: resume | completed | 0 | 4・0.012364・0.0・160 | 4・0.012364・0・160 | True |
| P3: resume again (no-op) | completed | 0 | 4・0.012364・0.0・160 | 4・0.012364・0・160 | True |

## 回帰（v2.2 の場面を v2.3 の本体で）

- R1: ok=True・R2: ok=True
- S1_after_main: ok=True
- S2_during_rerun: ok=True
- S3_after_rerun: ok=True
- S4_a1_and_main_in_flight: ok=True
- B1: ok=True・B2: ok=True・P3: ok=True

時間: 50.1 秒（{'M1': 4.0, 'M2': 4.7, 'L': 21.4, 'REG': 20.0}）
