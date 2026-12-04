# 実保存・実送信例の完全な単位

ページ上の抜粋の参照用付録。以下の各record unitは全キーを保持。selector_viewsは採取した選択用状態の全体で、共通入力全体ではない。distance_stateは実保存distance部分の全体。

```json
{
  "record_units": [
    {
      "name": "旧重み：実保存evidence[0]の全キー",
      "source": "doc/experiments/D/D2-t0/sessions/Q2__E3__explicit_state@explicit_direct_state__t0/committed_scene.json:preference_state.evidence[0]",
      "data": {
        "feature_id": "central_openness",
        "polarity": 1,
        "source_span": "中央を広く使いたい",
        "evidence_type": "general_preference",
        "scope": "task_policy",
        "matched": {
          "by": "llm:openai_chat:gpt-6.2-sol:interp-prompt-v4"
        },
        "evidence_id": "ev001",
        "seq": 1,
        "utterance_id": "ad62c429088f4250abc8dffd047ec7b3",
        "episode_id": "e001",
        "created_revision": 0,
        "related_proposal_id": null,
        "status": "active",
        "supported_feature": true,
        "label_source": "llm:openai_chat:gpt-6.2-sol:interp-prompt-v4",
        "task_id": "t001"
      }
    },
    {
      "name": "距離区間：実保存dv003の全キー",
      "source": "doc/research/distance_v1/dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/committed_scene.json:preference_state.distance.evidence[2]",
      "data": {
        "evidence_id": "dv003",
        "request_id": "8a74631ef1ea4f979f2e4202838ca09e",
        "utterance_id": "8a74631ef1ea4f979f2e4202838ca09e",
        "source_span": "12.1メートルだとまだ遠い",
        "source_kind": "distance_evaluation",
        "extractor_version": "llm:openai_chat:gpt-6.2-sol:interp-prompt-v5",
        "evaluated_proposal_id": "p-a0b2c0fb32",
        "evaluated_is_current": true,
        "scene_revision": 1,
        "target_object_id": "bench-002",
        "target_type": "bench",
        "reference_object_id": "tree-001",
        "reference_policy": "fixed_id",
        "distance_m": 12.1486,
        "feedback_kind": "too_far",
        "explicit_distance_evaluation": true,
        "episode_id": "e002",
        "request_family_id": "rf002",
        "task_id": "t001",
        "scope": {
          "kind": "general",
          "object_id": null,
          "object_type": "bench",
          "task_id": "t001",
          "confirmed_by": null,
          "source_span": "どのベンチでも普段から好きな距離です"
        },
        "status": "active",
        "duplicate_of": null,
        "supersedes": null,
        "superseded_by": null,
        "retracted_by": null,
        "ended_reason": null,
        "scope_inherited": null
      }
    },
    {
      "name": "v15：保存されたds005の全キー",
      "source": "doc/research/nextver_v15/nv15-prelim-hist-1/sessions/P1__sim-404-0__no_preference__t0/committed_scene.json",
      "data": {
        "statement_id": "ds005",
        "observation_id": "ob004",
        "request_id": "aeaa295e3aee43aa8fbfccd5b2ca5299",
        "turn": 11,
        "source_text": "普段から、どのベンチでも木の幹から3〜4mくらいが落ち着きます。4.8mだとまだ少し遠いので、もう少し近づけてください。",
        "source_span": "普段から、どのベンチでも木の幹から3〜4mくらいが落ち着きます",
        "source_kind": "preferred_band",
        "value": {
          "type": "range",
          "a": 3,
          "b": 4,
          "unit": "m",
          "direction": null,
          "a_m": 3,
          "b_m": 4
        },
        "value_text": "3〜4m",
        "target_object_id": "bench-002",
        "target_type": "bench",
        "target_cue": "unknown",
        "reference_object_id": "tree-001",
        "task_id": "t001",
        "request_family_id": "rf002",
        "scope": {
          "objects": "all_benches",
          "duration": "lasting",
          "exception": false,
          "source_span": "普段から、どのベンチでも"
        },
        "status": "superseded",
        "supersedes": [],
        "superseded_by": "ds008",
        "retracted_by": null,
        "ended_reason": null,
        "dp_evidence_ids": [],
        "extractor": "llm:openai_chat:gpt-6.2-sol:interp-prompt-v6"
      }
    },
    {
      "name": "圧縮C：実送信preferences[0]の全キー",
      "source": "doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/api_calls.jsonl:L5:preference_state.preferences[0]",
      "data": {
        "id": "ds001",
        "meaning": "希望帯",
        "value": "2〜3m",
        "said": "普段はどのベンチも、木から2〜3mくらいが落ち着きます",
        "turn": 4,
        "about_object": "bench-001",
        "task": "t001",
        "scope": {
          "objects": "all_benches",
          "duration": "lasting",
          "exception": false
        },
        "range_m": [
          2,
          3
        ]
      }
    }
  ],
  "selector_views": {
    "v15": {
      "source": "doc/research/nextver_v15/nv15-prelim-ab-1/api_calls.jsonl:L7",
      "preference_state": {
        "state_version": "b-state-v1",
        "stated_version": "stated-distance-v1",
        "about": {
          "target_object_id": "bench-002",
          "reference_tree_id": "tree-001",
          "reference_how": "single_tree",
          "task_id": "t002"
        },
        "stated_by_user": [
          {
            "id": "ds005",
            "meaning": "preferred_band",
            "meaning_ja": "適用範囲を伴う希望帯",
            "value": "3〜4m",
            "said": "普段から、どのベンチでも木の幹から3〜4mくらいが落ち着きます",
            "turn": 11,
            "about_object": "bench-002",
            "task": "t001",
            "scope": {
              "objects": "all_benches",
              "duration": "lasting",
              "exception": false
            },
            "range_m": [
              3,
              4
            ],
            "applies": "scope_all_benches_lasting"
          }
        ],
        "estimated_boundaries": {
          "status": "upper_side_only",
          "layer": "general",
          "sources": [
            {
              "evidence_id": "dv001",
              "source": "distance_evaluation",
              "evaluation": "too_far",
              "distance_m": 5.31,
              "scope": "general",
              "about_object": "bench-002",
              "said": "5.3mだとまだ少し遠いです。"
            },
            {
              "evidence_id": "dv002",
              "source": "distance_evaluation",
              "evaluation": "too_far",
              "distance_m": 4.81,
              "scope": "general",
              "about_object": "bench-002",
              "said": "4.8mだとまだ少し遠い"
            }
          ],
          "constraints": "U < 4.81",
          "boundary_hypotheses_m": {
            "L_range": null,
            "U_range": [
              0,
              4.75
            ],
            "note": "受容境界 L・U の仮説が取り得る範囲。利用者の受容帯・希望帯そのものではない"
          }
        },
        "uncertain": [
          {
            "id": "ds001",
            "meaning": "preferred_band",
            "meaning_ja": "適用範囲を伴う希望帯",
            "value": "3〜4m",
            "said": "普段から、木の幹から3〜4mくらい離れていると落ち着きます",
            "turn": 1,
            "about_object": "bench-001",
            "task": "t001",
            "scope": {
              "objects": "unknown",
              "duration": "lasting",
              "exception": false
            },
            "range_m": [
              3,
              4
            ],
            "reason": "scope_unknown",
            "kind": "stated_scope_unknown"
          }
        ],
        "not_applicable": [
          {
            "id": "ds002",
            "meaning": "relative_wish",
            "meaning_ja": "相対的な希望・訂正",
            "value": "木に近づける",
            "said": "もう少し木に近づけて",
            "turn": 6,
            "about_object": "bench-002",
            "task": "t001",
            "scope": {
              "objects": "unknown",
              "duration": "unknown",
              "exception": false
            },
            "reason": "task_ended"
          },
          {
            "id": "ds003",
            "meaning": "operation_target",
            "meaning_ja": "今回の操作目標",
            "value": "3〜4m",
            "said": "幹から3〜4mくらいにしてもらえますか？",
            "turn": 6,
            "about_object": "bench-002",
            "task": "t001",
            "scope": {
              "objects": "unknown",
              "duration": "this_request",
              "exception": false
            },
            "range_m": [
              3,
              4
            ],
            "reason": "task_ended"
          },
          {
            "id": "ds004",
            "meaning": "operation_target",
            "meaning_ja": "今回の操作目標",
            "value": "3〜4m",
            "said": "木の幹から3〜4mくらいにしてください。",
            "turn": 9,
            "about_object": "bench-002",
            "task": "t001",
            "scope": {
              "objects": "unknown",
              "duration": "this_request",
              "exception": false
            },
            "range_m": [
              3,
              4
            ],
            "reason": "task_ended"
          },
          {
            "id": "ds006",
            "meaning": "relative_wish",
            "meaning_ja": "相対的な希望・訂正",
            "value": "木に近づける",
            "said": "もう少し近づけてください",
            "turn": 11,
            "about_object": "bench-002",
            "task": "t001",
            "scope": {
              "objects": "unknown",
              "duration": "unknown",
              "exception": false
            },
            "reason": "task_ended"
          }
        ],
        "counts": {
          "stated_applicable": 1,
          "uncertain": 1,
          "not_applicable": 4,
          "not_applicable_shown": 4
        },
        "notes": [
          "状態に無いことは、利用者が否定したことを意味しない。",
          "estimated_boundaries の L・U の範囲は、受容境界の仮説が取り得る範囲で、利用者の受容帯・希望帯そのものではない。",
          "current_request（今回の指示・操作目標）は、ここにある好みより優先する。"
        ],
        "reading_guide": [
          "stated_by_user は利用者が明言し、今回の対象・課題に当てはまる内容。",
          "estimated_boundaries は提示した案への評価から推定した受容境界の制約で、L・U の範囲は境界の仮説が取り得る範囲です（利用者の受容帯・希望帯そのものではありません）。",
          "uncertain は適用範囲が言われていない等で未確定の情報、not_applicable は別の物体・別の課題・別の要求について述べられた情報です。",
          "状態に無いことは、利用者が否定したことを意味しません。"
        ]
      }
    },
    "compression_C": {
      "source": "doc/research/nextver_v15/compress_long_v1/stage2/nv15-cmplong-sel-1/api_calls.jsonl:L5",
      "preference_state": {
        "memory_version": "compress-mem-v2",
        "about": {
          "target_object_id": "bench-002",
          "reference_tree_id": "tree-001",
          "task_id": "t001"
        },
        "preferences": [
          {
            "id": "ds001",
            "meaning": "希望帯",
            "value": "2〜3m",
            "said": "普段はどのベンチも、木から2〜3mくらいが落ち着きます",
            "turn": 4,
            "about_object": "bench-001",
            "task": "t001",
            "scope": {
              "objects": "all_benches",
              "duration": "lasting",
              "exception": false
            },
            "range_m": [
              2,
              3
            ]
          }
        ],
        "evaluation_constraints": null,
        "restrictions": [],
        "uncertain": [],
        "reading_guide": [
          "この欄は、直近の対話履歴に無い過去のやり取りも含めて、今回の対象の距離についてシステムが整理した記憶です。原文の抜き出し（said）と手番（turn）を残しています。",
          "preferences は、利用者が述べ、今回の対象・課題に当てはまる好みです。",
          "evaluation_constraints は、提示した案への評価から分かる境界の制約です。片側だけの制約は、希望する帯全体や最適な距離を表しません。",
          "restrictions は、利用者が取り消した・言い直した・限定した・一時的な例外とした距離の指定で、今回の好みの根拠にしません。",
          "uncertain は、範囲（どのベンチに・いつまで）が言われていない等で、今回に当てはまるか確定していない情報です。",
          "記憶に無いことは、利用者が否定したことを意味しません。今回の指示（current_request）が優先します。"
        ]
      },
      "dialogue_history": [
        {
          "turn": 17,
          "role": "user",
          "text": "露店を木から少し離してください。"
        },
        {
          "turn": 18,
          "role": "system",
          "text": "stall-001 を木から離す案です（元の位置から0.5m移動、いちばん近い木まで 4.5m→5.0m）。ほかの物体はそのままです。"
        },
        {
          "turn": 19,
          "role": "user_feedback",
          "text": "採用"
        },
        {
          "turn": 20,
          "role": "user",
          "text": "こっちのベンチも、いい感じに配置してください。"
        }
      ],
      "current_request": {
        "text": "こっちのベンチも、いい感じに配置してください。",
        "structured": {
          "action": "relocate",
          "target_ids": [
            "bench-002"
          ],
          "reference_tree_id": "tree-001",
          "operation_targets": [],
          "relative_wishes": []
        }
      },
      "reference_tree_id": "tree-001",
      "candidate_0": {
        "candidate_id": "c000",
        "moved_m": 7.82,
        "targets": {
          "bench-002": {
            "new_xz": [
              1,
              1
            ],
            "distance_to_reference_tree_m": 9.58,
            "distance_to_nearest_tree_m": 9.58
          }
        }
      }
    }
  },
  "distance_state": {
    "source": "doc/research/distance_v1/dist-C2-t0/sessions/R1__sim-303-0__distance_S__t0/committed_scene.json",
    "data": {
      "version": "distance_evidence_v1.1",
      "settings": {
        "version": "distance_evidence_v1.1",
        "d_min_m": 0,
        "d_max_m": 15,
        "grid_m": 0.25,
        "cost_scale_m": 1,
        "alpha_per_scale": 0.1,
        "fixed_interval_m": [
          2,
          4
        ],
        "ask_scope_when_unknown": true,
        "max_questions_per_evidence": 1,
        "max_questions_per_family": 1,
        "reference_policy": "fixed_id",
        "note": "暫定値（doc/10 2026-11-28・2026-12-01）。v1.1: 系列の事前判定、確認済み範囲の同じ系列での継承、確認は対象・参照木・系列が一致する時だけまとめる、明示された参照木IDの優先。fixed_interval_m は条件 F 専用（開発データの中央値）"
      },
      "evidence": [
        {
          "evidence_id": "dv001",
          "request_id": "6cc07891f782434682e7e863b06cabcd",
          "utterance_id": "6cc07891f782434682e7e863b06cabcd",
          "source_span": "まだ近い",
          "source_kind": "distance_evaluation",
          "extractor_version": "llm:openai_chat:gpt-6.2-sol:interp-prompt-v5",
          "evaluated_proposal_id": "p-828e6f61d2",
          "evaluated_is_current": true,
          "scene_revision": 0,
          "target_object_id": "bench-001",
          "target_type": "bench",
          "reference_object_id": "tree-001",
          "reference_policy": "fixed_id",
          "distance_m": 2.3424,
          "feedback_kind": "too_close",
          "explicit_distance_evaluation": true,
          "episode_id": "e001",
          "request_family_id": "rf001",
          "task_id": "t001",
          "scope": {
            "kind": "unknown",
            "object_id": "bench-001",
            "object_type": "bench",
            "task_id": "t001",
            "confirmed_by": null,
            "source_span": null
          },
          "status": "task_ended",
          "duplicate_of": null,
          "supersedes": null,
          "superseded_by": null,
          "retracted_by": null,
          "ended_reason": "task_end",
          "scope_inherited": null
        },
        {
          "evidence_id": "dv002",
          "request_id": "4fe31c81563b41b5b66fa36dd39e5990",
          "utterance_id": "4fe31c81563b41b5b66fa36dd39e5990",
          "source_span": "まだ木から遠いですね。",
          "source_kind": "distance_evaluation",
          "extractor_version": "llm:openai_chat:gpt-6.2-sol:interp-prompt-v5",
          "evaluated_proposal_id": "p-f8cf7f944f",
          "evaluated_is_current": true,
          "scene_revision": 1,
          "target_object_id": "bench-002",
          "target_type": "bench",
          "reference_object_id": "tree-001",
          "reference_policy": "fixed_id",
          "distance_m": 12.8351,
          "feedback_kind": "too_far",
          "explicit_distance_evaluation": true,
          "episode_id": "e002",
          "request_family_id": "rf002",
          "task_id": "t001",
          "scope": {
            "kind": "general",
            "object_id": null,
            "object_type": "bench",
            "task_id": "t001",
            "confirmed_by": "dq002",
            "source_span": null
          },
          "status": "active",
          "duplicate_of": null,
          "supersedes": null,
          "superseded_by": null,
          "retracted_by": null,
          "ended_reason": null,
          "scope_inherited": null
        },
        {
          "evidence_id": "dv003",
          "request_id": "8a74631ef1ea4f979f2e4202838ca09e",
          "utterance_id": "8a74631ef1ea4f979f2e4202838ca09e",
          "source_span": "12.1メートルだとまだ遠い",
          "source_kind": "distance_evaluation",
          "extractor_version": "llm:openai_chat:gpt-6.2-sol:interp-prompt-v5",
          "evaluated_proposal_id": "p-a0b2c0fb32",
          "evaluated_is_current": true,
          "scene_revision": 1,
          "target_object_id": "bench-002",
          "target_type": "bench",
          "reference_object_id": "tree-001",
          "reference_policy": "fixed_id",
          "distance_m": 12.1486,
          "feedback_kind": "too_far",
          "explicit_distance_evaluation": true,
          "episode_id": "e002",
          "request_family_id": "rf002",
          "task_id": "t001",
          "scope": {
            "kind": "general",
            "object_id": null,
            "object_type": "bench",
            "task_id": "t001",
            "confirmed_by": null,
            "source_span": "どのベンチでも普段から好きな距離です"
          },
          "status": "active",
          "duplicate_of": null,
          "supersedes": null,
          "superseded_by": null,
          "retracted_by": null,
          "ended_reason": null,
          "scope_inherited": null
        },
        {
          "evidence_id": "dv004",
          "request_id": "64b10983050e4de18e895fe5c7aabe9b",
          "utterance_id": "64b10983050e4de18e895fe5c7aabe9b",
          "source_span": "まだ遠いです",
          "source_kind": "distance_evaluation",
          "extractor_version": "llm:openai_chat:gpt-6.2-sol:interp-prompt-v5",
          "evaluated_proposal_id": "p-09f94e4f51",
          "evaluated_is_current": true,
          "scene_revision": 1,
          "target_object_id": "bench-002",
          "target_type": "bench",
          "reference_object_id": "tree-001",
          "reference_policy": "fixed_id",
          "distance_m": 11.6486,
          "feedback_kind": "too_far",
          "explicit_distance_evaluation": true,
          "episode_id": "e002",
          "request_family_id": "rf002",
          "task_id": "t001",
          "scope": {
            "kind": "general",
            "object_id": null,
            "object_type": "bench",
            "task_id": "t001",
            "confirmed_by": "dq002",
            "source_span": null
          },
          "status": "active",
          "duplicate_of": null,
          "supersedes": null,
          "superseded_by": null,
          "retracted_by": null,
          "ended_reason": null,
          "scope_inherited": "dq002"
        }
      ],
      "events": [
        {
          "event_id": "de001",
          "kind": "evidence_added",
          "evidence_id": "dv001",
          "request_id": "6cc07891f782434682e7e863b06cabcd",
          "duplicate_of": null
        },
        {
          "event_id": "de002",
          "kind": "question_asked",
          "question_id": "dq001",
          "evidence_ids": [
            "dv001"
          ]
        },
        {
          "event_id": "de003",
          "kind": "plain_accept",
          "proposal_id": "p-1261dc2579",
          "request_id": "ff152daec4c04f0ca62715959334faad",
          "note": "距離の証拠は作らない"
        },
        {
          "event_id": "de004",
          "kind": "evidence_added",
          "evidence_id": "dv002",
          "request_id": "4fe31c81563b41b5b66fa36dd39e5990",
          "duplicate_of": null
        },
        {
          "event_id": "de005",
          "kind": "question_asked",
          "question_id": "dq002",
          "evidence_ids": [
            "dv002"
          ]
        },
        {
          "event_id": "de006",
          "kind": "question_answered",
          "question_id": "dq002",
          "answer": "general",
          "request_id": "8a74631ef1ea4f979f2e4202838ca09e"
        },
        {
          "event_id": "de007",
          "kind": "evidence_added",
          "evidence_id": "dv003",
          "request_id": "8a74631ef1ea4f979f2e4202838ca09e",
          "duplicate_of": null
        },
        {
          "event_id": "de008",
          "kind": "evidence_added",
          "evidence_id": "dv004",
          "request_id": "64b10983050e4de18e895fe5c7aabe9b",
          "duplicate_of": null
        },
        {
          "event_id": "de009",
          "kind": "plain_reject",
          "proposal_id": "p-08727eb3c2",
          "request_id": "72c4c3a8e9e74bada4ae856afac51b84",
          "note": "距離の証拠は作らない"
        },
        {
          "event_id": "de010",
          "kind": "question_expired",
          "question_id": "dq001"
        },
        {
          "event_id": "de011",
          "kind": "task_ended",
          "task_id": "t001",
          "ended_evidence_ids": [
            "dv001"
          ],
          "request_id": "9bcd9000e5e141f3939cae5f8a1fc341"
        },
        {
          "event_id": "de012",
          "kind": "plain_reject",
          "proposal_id": "p-28c9f86523",
          "request_id": "15790855493045e1a93f281fa5bf2642",
          "note": "距離の証拠は作らない"
        }
      ],
      "families": [
        {
          "family_id": "rf001",
          "target_id": "bench-001",
          "reference_id": null,
          "task_id": "t001",
          "episode_ids": [
            "e001"
          ],
          "status": "closed",
          "confirmed_scope": null,
          "closed_reason": "new_request"
        },
        {
          "family_id": "rf002",
          "target_id": "bench-002",
          "reference_id": null,
          "task_id": "t001",
          "episode_ids": [
            "e002"
          ],
          "status": "closed",
          "confirmed_scope": {
            "kind": "general",
            "question_id": "dq002"
          },
          "closed_reason": "task_end"
        },
        {
          "family_id": "rf003",
          "target_id": "bench-002",
          "reference_id": null,
          "task_id": "t002",
          "episode_ids": [
            "e003"
          ],
          "status": "open",
          "confirmed_scope": null
        }
      ],
      "questions": [
        {
          "question_id": "dq001",
          "evidence_ids": [
            "dv001"
          ],
          "text": "この距離感を、今回のほかのベンチにも使いますか。それとも、このベンチだけですか。普段の好みですか。",
          "options": {
            "this_object": "このベンチだけ",
            "task": "今回のほかのベンチにも",
            "general": "普段の好み"
          },
          "task_id": "t001",
          "request_family_id": "rf001",
          "target_object_id": "bench-001",
          "reference_object_id": "tree-001",
          "status": "expired",
          "answer": null
        },
        {
          "question_id": "dq002",
          "evidence_ids": [
            "dv002"
          ],
          "text": "この距離感を、今回のほかのベンチにも使いますか。それとも、このベンチだけですか。普段の好みですか。",
          "options": {
            "this_object": "このベンチだけ",
            "task": "今回のほかのベンチにも",
            "general": "普段の好み"
          },
          "task_id": "t001",
          "request_family_id": "rf002",
          "target_object_id": "bench-002",
          "reference_object_id": "tree-001",
          "status": "answered",
          "answer": "general"
        }
      ],
      "seq": {
        "evidence": 4,
        "family": 3,
        "question": 2,
        "event": 12
      }
    }
  }
}
```
