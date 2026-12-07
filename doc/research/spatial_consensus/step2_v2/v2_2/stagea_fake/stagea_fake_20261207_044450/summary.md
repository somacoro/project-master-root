# v2.2 段階Aランナーの偽通信での確認（stagea_fake_20261207_044450、実 API 呼び出し 0）

偽の応答（規則・台本）と偽の送信口による経路・記録・上限・再開の確認。LLM の性能・利用者役の忠実度・FH と RG の優劣ではない。

## M1 主（A1 36件 → A2 4対話）

- A1: {'n_targets': 36, 'n_completed': 36, 'n_interrupted': 0, 'n_not_run': 0, 'statuses': {'clarification': 1, 'ok': 34, 'unsupported': 1}, 'match_gold': '36/36', 'reused_from_saved': 0, 'calls_logged_this_process': {'support': 36, 'pe': 0}}
- 再実行の判断: [{'dialogue': 'd3_partial_FH', 'decision': 'not_eligible', 'final_class': None, 'end': 'agreed', 'slot_consumed_by': None}, {'dialogue': 'd3_partial_RG', 'decision': 'not_eligible', 'final_class': None, 'end': 'agreed', 'slot_consumed_by': None}, {'dialogue': 'd4_hard_withdraw_FH', 'decision': 'not_eligible', 'final_class': None, 'end': 'agreed', 'slot_consumed_by': None}, {'dialogue': 'd4_hard_withdraw_RG', 'decision': 'not_eligible', 'final_class': None, 'end': 'agreed', 'slot_consumed_by': None}]
- not_run: []・中断: []
- 送信本文の監査: {'support_requests': 56, 'p_requests': 24, 'private_keys_in_support': 0, 'state_derived_keys_in_support': 0, 'p_private_note_in_support': 0, 'other_person_condition_desc_in_p_public': 0, 'pass': True}
- 整合: {'budget_attempts': 80, 'logged_attempts': 80, 'uncertain_attempts': 0, 'attempts_consistent': True, 'budget_spent_usd': 0.61161, 'logged_spent_usd': 0.61161, 'budget_held_usd': 0.0, 'logged_held_plus_uncertain_usd': 0.0, 'usd_consistent': True, 'open_reservations': 0, 'duplicate_attempt_records': 0, 'units_started_more_than_once': []}

| 対話 | 終了 | 終了原因 | 役割別の失敗 | 案 | ③終了判定の反応 | ①明示なしの理由 | 同じ案IDの明示全員受容 | O22 |
|---|---|---|---|---|---|---|---|---|
| d3_partial_FH | agreed | None | [] | ['proposed', 'proposed'] | [{'A': 'request_change', 'B': 'accept'}, {'A': 'accept', 'B': 'accept'}] | {} | {'P001': {'explicit_accept_all_same_pid': False, 'end_judgement_all_accept': False}, 'P002': {'explicit_accept_all_same_pid': True, 'end_judgement_all_accept': True}} | {'applicable': False, 'opportunities': 0, 'recovery_rate': 'not_evaluated'} |
| d3_partial_RG | agreed | None | [] | ['proposed', 'proposed'] | [{'A': 'request_change', 'B': 'accept'}, {'A': 'accept', 'B': 'accept'}] | {} | {'P001': {'explicit_accept_all_same_pid': False, 'end_judgement_all_accept': False}, 'P002': {'explicit_accept_all_same_pid': True, 'end_judgement_all_accept': True}} | {'applicable': True, 'opportunities': 1, 'recovery_rate': 'not_evaluated'} |
| d4_hard_withdraw_FH | agreed | None | [] | ['declined_by_generator', 'proposed'] | [{'A': 'no_response', 'B': 'no_response'}, {'A': 'accept', 'B': 'accept'}] | {'no_reaction_field': 2} | {'P001': {'explicit_accept_all_same_pid': False, 'end_judgement_all_accept': False}, 'P002': {'explicit_accept_all_same_pid': True, 'end_judgement_all_accept': True}} | {'applicable': False, 'opportunities': 0, 'recovery_rate': 'not_evaluated'} |
| d4_hard_withdraw_RG | agreed | None | [] | ['confirmed_contradiction', 'proposed'] | [{'A': 'hold', 'B': 'request_change'}, {'A': 'accept', 'B': 'accept'}] | {'no_reaction_field': 2} | {'P001': {'explicit_accept_all_same_pid': False, 'end_judgement_all_accept': False}, 'P002': {'explicit_accept_all_same_pid': True, 'end_judgement_all_accept': True}} | {'applicable': True, 'opportunities': 0, 'recovery_rate': 'not_evaluated'} |

## C1 識別値の役割別監査

| 区分 | 監査した本文 | 検出 | 状態 |
|---|---|---|---|
| owner_P | 6 | 6 | observed |
| other_P_same_case | 6 | 0 | observed |
| other_P_other_cases | 12 | 0 | observed |
| support_I | 52 | 0 | observed |
| support_G_full_history | 4 | 0 | observed |

完了条件: True・想定外の検出: []・支援側の保存 JSON での検出ファイル数: 0

## 反応の集計（①明示×私的条件の状態、条件別）

```json
{
 "FH": {
  "n_observations": 8,
  "explicit_by_private_status": {
   "satisfied": {
    "accept": 5,
    "request_change": 0,
    "hold": 0,
    "none": 0,
    "n": 5
   },
   "unsatisfied": {
    "accept": 0,
    "request_change": 1,
    "hold": 0,
    "none": 0,
    "n": 1
   },
   "no_layout": {
    "accept": 0,
    "request_change": 0,
    "hold": 0,
    "none": 2,
    "n": 2
   },
   "undeterminable": {
    "accept": 0,
    "request_change": 0,
    "hold": 0,
    "none": 0,
    "n": 0
   }
  },
  "explicit_none_reasons": {
   "no_reaction_field": 2
  },
  "private_satisfaction_rate": {
   "numerator": 5,
   "denominator": 6,
   "value": 0.8333
  },
  "acceptance_policy": {
   "violations": 0,
   "denominator_determinable_with_layout": 6,
   "value": "0/6",
   "explicit_accept_when_satisfied": 5,
   "explicit_accept_when_unsatisfied": 0
  },
  "excluded_undeterminable": 0,
  "no_layout": 2,
  "end_judgement_by_private_status": {
   "unsatisfied": {
    "request_change(explicit)": 1
   },
   "satisfied": {
    "accept(explicit)": 5
   },
   "no_layout": {
    "no_response(system_no_response)": 2
   }
  }
 },
 "RG": {
  "n_observations": 8,
  "explicit_by_private_status": {
   "satisfied": {
    "accept": 5,
    "request_change": 0,
    "hold": 0,
    "none": 0,
    "n": 5
   },
   "unsatisfied": {
    "accept": 0,
    "request_change": 1,
    "hold": 0,
    "none": 0,
    "n": 1
   },
   "no_layout": {
    "accept": 0,
    "request_change": 0,
    "hold": 0,
    "none": 2,
    "n": 2
   },
   "undeterminable": {
    "accept": 0,
    "request_change": 0,
    "hold": 0,
    "none": 0,
    "n": 0
   }
  },
  "explicit_none_reasons": {
   "no_reaction_field": 2
  },
  "private_satisfaction_rate": {
   "numerator": 5,
   "denominator": 6,
   "value": 0.8333
  },
  "acceptance_policy": {
   "violations": 0,
   "denominator_determinable_with_layout": 6,
   "value": "0/6",
   "explicit_accept_when_satisfied": 5,
   "explicit_accept_when_unsatisfied": 0
  },
  "excluded_undeterminable": 0,
  "no_layout": 2,
  "end_judgement_by_private_status": {
   "unsatisfied": {
    "request_change(explicit)": 1
   },
   "satisfied": {
    "accept(explicit)": 5
   },
   "no_layout": {
    "hold(i_interpreted)": 1,
    "request_change(i_interpreted)": 1
   }
  }
 }
}
```

## R1 再実行の対象（原因別）

| 場面 | 終了 | 最終の分類 | 判断 | 再実行 |
|---|---|---|---|---|
| transient | technical_failure | transport_transient | rerun | [('d4_hard_withdraw_FH_rerun1', 'agreed')] |
| transient_429 | technical_failure | transport_transient | rerun | [('d4_hard_withdraw_FH_rerun1', 'agreed')] |
| mixed | technical_failure | mixed_transport_format | not_eligible | [] |
| format | technical_failure | format_invalid | not_eligible | [] |
| auth | technical_failure | transport_auth_config | not_eligible | [] |
| exception | technical_failure | exception | not_eligible | [] |
| budget_stop | stopped_budget | None | not_eligible | 0 |
| round_limit | round_limit | None | not_eligible | 0 |
| p_failure | agreed | None | not_eligible | 0 |
| i_failure | round_limit | None | not_eligible | 0 |

## R2 対象2セル: [{'dialogue': 'd3_partial_FH', 'decision': 'rerun', 'final_class': 'transport_transient', 'end': 'technical_failure', 'slot_consumed_by': None}, {'dialogue': 'd4_hard_withdraw_FH', 'decision': 'eligible_but_slot_used', 'final_class': 'transport_transient', 'end': 'technical_failure', 'slot_consumed_by': 'd3_partial_FH'}] → 再実行 [('d3_partial_FH_rerun1', 'd3_partial_FH', 'agreed')]

## S 中断と再開

- S1_after_main: ok=True … {"crashed": true, "decision_on_resume": [{"dialogue": "d4_hard_withdraw_FH", "decision": "rerun", "final_class": "transport_transient", "end": "technical_failure", "slot_consumed_by": null}], "reruns": [["d4_hard_withdraw_FH_rerun1", "agreed"]], "original_summary_unchanged": true, "sends_on_resume_by_dialogue": {"d4_hard_withdraw_FH_rerun1": 8}, "consistency": {"budget_attempts": 12, "logged_attempts": 12, "uncertain_attempts": 0, "attempts_consistent": true, "budget_spent_usd": 0.038928, "logged_spent_usd": 0.038928, "budget_held_usd": 0.031368, "logged_held_plus_uncertain_usd": 0.031368, "usd_consistent": true, "open_reservations": 0, "duplicate_attempt_records": 0, "units_started_more_than_once": []}}
- S2_during_rerun: ok=True … {"crashed": true, "open_before_resume": 1, "uncertain_after": [{"reservation_id": "065348fd0517", "reserved_usd": 0.018742, "reserved_output_tokens": 1000, "reserved_input_tokens": 4371, "model": "gpt-6.2-sol", "reserved_at": "2026-12-06T19:45:08.945639+00:00", "meta": {"run_id": "S2_during_rerun", "stage": "A2", "case_id": "d4_hard_withdraw", "condition": "FH", "variant": "_rerun1", "turn": "r1", "person": "A", "role": "P", "call_no": 2, "request_sha256": "4011cec349fe12d9eb99290db5c16dfb32ba073531ecf7404faa258ea6eee8ba"}, "held_at": "2026-12-06T19:45:08.946414+00:00", "status": "uncertain_send_held", "note": "interrupted in flight; not resent automatically; held at the reserved amount"}], "interrupted": [{"stage": "A2", "unit": "A2:d4_hard_withdraw_FH_rerun1", "dialogue": "d4_hard_withdraw_FH_rerun1", "kind": "rerun", "partial_dir": "A2/d4_hard_withdraw_FH_rerun1"}], "not_run": [{"stag
- S3_after_rerun: ok=True … {"crashed": true, "sends_on_resume": 0, "attempts_added": 0, "reruns_collected": [["d4_hard_withdraw_FH_rerun1", "agreed", true]], "summaries_unchanged": true, "consistency": {"budget_attempts": 12, "logged_attempts": 12, "uncertain_attempts": 0, "attempts_consistent": true, "budget_spent_usd": 0.038928, "logged_spent_usd": 0.038928, "budget_held_usd": 0.031368, "logged_held_plus_uncertain_usd": 0.031368, "usd_consistent": true, "open_reservations": 0, "duplicate_attempt_records": 0, "units_started_more_than_once": []}}
- S4_a1_and_main_in_flight: ok=True … {"crashed_first": true, "crashed_second": true, "sends_in_second_process": {"A1:d1_agree/B-in-1": 1, "d3_partial_RG": 5}, "sends_in_third_process": 0, "A1": {"n_targets": 3, "n_completed": 2, "n_interrupted": 1, "n_not_run": 1, "statuses": {"ok": 2}, "match_gold": "2/2", "reused_from_saved": 2, "calls_logged_this_process": {"support": 0, "pe": 0}}, "interrupted": [{"stage": "A1", "unit": "A1:d1_agree/A-in-2", "item_id": "d1_agree/A-in-2", "logged_attempts": 0}, {"stage": "A2", "unit": "A2:d3_partial_RG", "dialogue": "d3_partial_RG", "kind": "dialogue", "partial_dir": "A2/d3_partial_RG"}], "not_run": [{"stage": "A1", "unit": "A1:d1_agree/A-in-2", "item_id": "d1_agree/A-in-2", "kind": "a1_item_interrupted", "reason": "interrupted"}, {"stage": "A2", "unit": "A2:d3_partial_RG", "dialogue": "d3_partial_RG", "kind": "dialogue_remainder_after_interruption"}], "uncertain": [{"reservation_id": "b

## P3 明示反応が無い理由の区別: ok=True（終了 round_limit）

| 人物-ラウンド | ①明示・無い理由 | 期待 |
|---|---|---|
| A-r1 | ('none', 'dropped_over_cap') | ('none', 'dropped_over_cap') |
| A-r2 | ('none', 'stale_only') | ('none', 'stale_only') |
| A-r3 | ('none', 'p_technical_failure') | ('none', 'p_technical_failure') |
| A-r4 | ('accept', None) | ('accept', None) |
| B-r1 | ('none', 'dropped_invalid') | ('none', 'dropped_invalid') |
| B-r2 | ('none', 'no_utterance') | ('none', 'no_utterance') |
| B-r3 | ('none', 'p_technical_failure') | ('none', 'p_technical_failure') |
| B-r4 | ('none', 'no_reaction_field') | ('none', 'no_reaction_field') |

O22（B-r4-1）: [{'event_id': 'B-r4-1', 'person': 'B', 'text': 'えっと', 'i_outcome': 'technical_failure', 'failure_class': 'format_invalid', 'i_message': None, 'shown_to_p': False, 'next_turn': None, 'opportunity': False, 'later_utterances': [], 'gold_ops': None, 'spontaneous_rerequest': 'no_next_turn', 'record_recovered': 'not_evaluated'}]

## B1 上限停止と再開: ok=True

```json
{
 "first": {
  "A1": {
   "n_targets": 4,
   "n_completed": 4,
   "n_interrupted": 0,
   "n_not_run": 0,
   "statuses": {
    "ok": 4
   },
   "match_gold": "4/4",
   "reused_from_saved": 0,
   "calls_logged_this_process": {
    "support": 4,
    "pe": 0
   }
  },
  "A2": [
   [
    "d3_partial_FH",
    "agreed",
    null
   ],
   [
    "d3_partial_RG",
    "stopped_budget",
    "attempt_cap"
   ]
  ],
  "not_run": [
   {
    "kind": "dialogue_remainder",
    "case_id": "d3_partial",
    "condition": "RG",
    "p_calls_not_run_upper": 8,
    "rounds_not_completed": 4,
    "note": "stopped by the budget guard before sending; the remainder is recorded as not_run, not as a result",
    "stage": "A2",
    "dialogue": "d3_partial_RG"
   },
   {
    "stage": "A2",
    "unit": "A2:d4_hard_withdraw_FH",
    "dialogue": "d4_hard_withdraw_FH",
    "kind": "dialogue_not_started",
    "reason": "attempt_cap"
   },
   {
    "stage": "A2",
    "unit": "A2:d4_hard_withdraw_RG",
    "dialogue": "d4_hard_withdraw_RG",
    "kind": "dialogue_not_started",
    "reason": "attempt_cap"
   }
  ],
  "budget": {
   "budget_version": "budget-guard-v1",
   "caps": {
    "approved_usd": 0.5,
    "max_attempts": 16,
    "max_output_tokens": 10000000,
    "per_call_output_cap": 1000,
    "prices": {
     "gpt-6.2-sol": {
      "input": 2.0,
      "output": 10.0
     }
    },
    "mode": "fake (no network; usage is estimated from the request size, not real tokens)",
    "reservation_rule": "bytes-upper-bound-v1",
    "stop_on_bound_exceeded": true
   },
   "spent_usd": 0.108154,
   "held_usd": 0.0,
   "attempts": 16,
   "output_tokens": 2884,
   "stopped": {
    "reason": "attempt_cap",
    "detail": "16 + 1 > 16",
    "at": "2026-12-06T19:45:14.266118+00:00",
    "meta": {
     "run_id": "B1",
     "stage": "A2",
     "case_id": "d3_partial",
     "condition": "RG",
     "repeat": 1,
     "variant": "main",
     "turn": "in",
     "person": "B",
     "event_id": "B-in-1",
     "role": "I",
     "call_no": 3,
     "prompt_version": "llm-role-prompts-draft-v1",
     "prompt_sha256": "f19712304713eefebb9bcf50a0fd9322649c2287f3bbeec9a5f9ca3215ff5e19",
     "model": "gpt-6.2-sol",
     "transport": "fake-chat-plan-v22",
     "est_input_tokens": 3592,
     "reserved_input_tokens": 8995,
     "max_completion_tokens": 1000,
     "request_sha256": "9ae2b769a584ada3606f47b7f9462111ab3020426e5c167f92e7edac2da15808"
    }
   },
   "resumed": 0,
   "events": 32,
   "created_at": "2026-12-06T19:45:12.360298+00:00",
   "open_reservations": 0,
   "committed_usd": 0.108154
  }
 },
 "resume": {
  "attempts_added": 0,
  "still_stopped": true,
  "not_run": [
   {
    "kind": "dialogue_remainder",
    "case_id": "d3_partial",
    "condition": "RG",
    "p_calls_not_run_upper": 8,
    "rounds_not_completed": 4,
    "note": "stopped by the budget guard before sending; the remainder is recorded as not_run, not as a result",
    "stage": "A2",
    "dialogue": "d3_partial_RG"
   },
   {
    "stage": 
```

## B2 留保と上界: ok=True

```json
{
 "held_rows": [
  {
   "item_id": "d1_agree/A-in-1",
   "attempt": 1,
   "status": "received",
   "billing_unknown": true,
   "held_usd": 0.02785,
   "reserved_usd": 0.02785
  },
  {
   "item_id": "d1_agree/A-in-2",
   "attempt": 1,
   "status": "transport_error",
   "billing_unknown": true,
   "held_usd": 0.029182,
   "reserved_usd": 0.029182
  }
 ],
 "held_usd_total": 0.057032,
 "held_equals_reservations": true,
 "bound_exceeded": [
  {
   "reserved_input_tokens": 8925,
   "prompt_tokens": 1000000,
   "reserved_output_tokens": 1000,
   "completion_tokens": 378,
   "at": "2026-12-06T19:45:14.290951+00:00"
  }
 ],
 "stopped": "bound_exceeded",
 "not_run_after_bound": [
  {
   "stage": "A1",
   "unit": "A1:d1_agree/A-in-2",
   "item_id": "d1_agree/A-in-2",
   "kind": "not_started",
   "reason": "bound_exceeded"
  },
  {
   "stage": "A1",
   "unit": "A1:d1_agree/B-in-1",
   "item_id": "d1_agree/B-in-1",
   "kind": "not_started",
   "reason": "bound_exceeded"
  }
 ],
 "consistency_held": {
  "budget_attempts": 4,
  "logged_attempts": 4,
  "uncertain_attempts": 0,
  "attempts_consistent": true,
  "budget_spent_usd": 0.021204,
  "logged_spent_usd": 0.021204,
  "budget_held_usd": 0.057032,
  "logged_held_plus_uncertain_usd": 0.057032,
  "usd_consistent": true,
  "open_reservations": 0,
  "duplicate_attempt_records": 0,
  "units_started_more_than_once": []
 },
 "ok": true
}
```

時間: 23.3 秒
