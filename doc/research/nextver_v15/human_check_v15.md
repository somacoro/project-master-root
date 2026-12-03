# 次版 v15-dev: 人が確認する本文・ラベル・未決事項（2026-12-03）

**2026-12-03 深夜の変更:** 利用者の指示で門を分けた。
- 開発診断は「エージェントが仕様をレビューした開発診断」として、1〜3 をエージェントがレビューして行った（[レビュー](agent_review_dev_diag_2026-12-03.md)、[結果](dev_diag_results_2026-12-03.md)）。
- 4（28 事例の意図ラベル）は人が確認しておらず、未確認のまま（正解ラベルとして扱わない）。
- `human_checks` は false のまま。未見本評価の前には、人による 1〜5 の確認が要る。旧版 v1.2 の確認済みの印（`budget_dist.json`）では代用しない。
- プロンプトは sel-ab-v2 に変わった（数値の操作目標を保証しないと明記）。

## 1. 解釈器 interp-prompt-v6 の追加規則（`plaza_backend/nextver/lang.py` の STATED_RULE_V6。v5 の本文の後ろに足す）
```
【述べられた距離（stated_distances、interp-prompt-v6）】ベンチと木の距離について、発話が数値・範囲・相対的な量で述べたものを、意味ごとに分けて列挙する。1つの発話に複数の意味があれば別の項目にする。無ければ []。
- kind:
  operation_target = 今回の操作で実現してほしい距離（「このベンチを木から3〜4m離して」「4mくらいにして」「5m以上にしてください」）。
  preferred_band = 好み・方針として述べた距離（「普段は3〜4mくらいが好き」「今回の展示だけ、もう一つのベンチも5〜6m」「3〜4mくらいだと落ち着く」）。
  acceptance_statement = その範囲なら受け入れるという言明（「3〜4mならどこでもいい」）。範囲の外が嫌だという意味にはしない。
  relative_wish = 今の位置・案からの相対的な希望（「もう少し近づけて」「あと1mほど寄せて」）。
  no_preference = 距離にこだわりが無いという明言（「距離は特にこだわりません」）。
  提示中の案への「近すぎる／遠すぎる／このくらいがよい」は distance_feedback に出し、ここには出さない。今の距離の説明（「今は8.4mも離れている」）は出さない。
- value: {"type": "range|point|at_least|at_most|delta|none", "a": 数|null, "b": 数|null, "unit": "m|cm", "direction": "closer|farther|null"}。
  数は発話に書かれた数字をそのまま写す（換算・丸め・補完をしない）。range は a〜b、point は a、at_least は a 以上、at_most は b 以下。
  relative_wish は type=delta、direction は木に近づけるなら closer・離すなら farther、量が言われていれば a。no_preference は type=none。
- source_span: その項目の根拠を発話から一字一句抜き出す（数値を含む部分）。
- target_ids: その項目が指す物体の object_id（「このベンチ」なら selected_ids、言われていなければ []）。reference_id: 木のIDが言われたときだけ。
- scope: {"objects": "this_object|all_benches|unknown", "duration": "this_request|this_task|lasting|unknown", "exception": bool, "source_span": "範囲の根拠の抜き出し|null"}。
  objects: 「このベンチだけ」→this_object、「ほかのベンチも」「どのベンチも」→all_benches。duration: 「今回だけ・この展示の間」→this_task、「普段・いつも」→lasting。
  「今日は点検なので」のような一時的な事情なら exception=true。言われていない軸は unknown。「好き」「落ち着く」の語だけでは lasting にしない。推測で広げない。
  operation_target の duration は this_request。
- stated_retract: 以前に述べた距離の好み・方針・受容の言明を取り消す発話なら {"kind": "preferred_band|acceptance_statement|no_preference|any", "source_span": "..."}。無ければ null。
```
確認の観点:
- 4 つの意味（＋こだわりなし）の定義と例が、研究の区別と合っているか。
- 「好き」「落ち着く」だけでは lasting にしない規則が、意図どおりか。
- 操作目標の期間を this_request に固定してよいか。

## 2. 候補選択 sel-ab-v1 のプロンプト（`plaza_backend/nextver/selector.py` の SYSTEM_PROMPT_AB。A・B・D で同じ）
```
あなたは都市広場（20m×10m、x右・z奥）の配置編集を手伝うアシスタントです。利用者のこれまでの対話（利用者の発話、システムの説明と確認、採否）と現在の要求から、candidates の中で利用者に最も合う候補を1つ選びます。
- 候補はすべて現在の指示と幾何制約を満たしています。candidate_id は必ず candidates の中から選びます。
- current_request は現在の要求です。structured はシステムが構造化した内容（今回の操作目標・同じ要求の中の相対的な希望）です。今回の指示は、過去の好みより優先します。
- 距離: distance_to_reference_tree_m は参照する木（reference_tree_id）までの水平中心距離、distance_to_nearest_tree_m は最寄りの木までの距離です。moved_m は元の位置からの移動量です。presented_proposals は、これまでに提示した案（description_turn の手番の説明）の参照木までの距離です。
- preference_state は、システムがこれまでの観測から整理した利用者の情報です。null の場合は提供されていません（好みが無いという意味ではありません）。
  stated_by_user は利用者が明言し、今回の対象・課題に当てはまる内容。estimated_boundaries は提示した案への評価から推定した受容境界の制約で、L・U の範囲は境界の仮説が取り得る範囲です（利用者の受容帯・希望帯そのものではありません）。
  uncertain は適用範囲が言われていない等で未確定の情報、not_applicable は別の物体・別の課題・別の要求について述べられた情報です。
  状態に無いことは、利用者が否定したことを意味しません。
- 利用者に合う距離が読み取れない場合は、移動量が小さい候補を優先してください。
- 出力は JSON のみ: {"candidate_id": "...", "reason": "短い理由"}
```
確認の観点:
- A（状態欄 null）に不利な書き方が無いか。
- 「今回の指示は過去の好みより優先」の文。
- 特徴量の説明（2.5m 付近）を外したこと。
- 移動量が小さい候補を優先するという、好みが読めないときの規則。

## 3. B の状態の項目・注記（`stated.py`）
- 区分: stated_by_user／estimated_boundaries／uncertain／not_applicable。
- 注記（NOTES_FOR_SELECTOR）:
  - 状態に無いことは、利用者が否定したことを意味しない。
  - estimated_boundaries の L・U の範囲は、受容境界の仮説が取り得る範囲で、利用者の受容帯・希望帯そのものではない。
  - current_request（今回の指示・操作目標）は、ここにある好みより優先する。
- 意味の日本語名: {"operation_target": "今回の操作目標", "preferred_band": "適用範囲を伴う希望帯", "acceptance_statement": "受容の言明", "relative_wish": "相対的な希望・訂正", "no_preference": "距離にこだわりが無いという明言"}
- 適用の規則と対応表: [README](README.md) §2。特に次を確認する。
  - 希望帯を区間推定へ入れない（未決）。
  - 受容の言明は両端を入れる。
  - 範囲の片軸が不明なら保留する。

## 4. 開発診断の 28 事例のラベル（`dev_cases_v1.json`）
カテゴリは自動の規則による。事例ごとに、履歴（機会の直前まで）を読んで次を付ける。
- 使える情報が履歴にあったか（yes／no／partial）
- 正しい範囲（general／task／this_object／exception／none）
- 備考

「取りこぼし（代理）」と「根拠不足を保った」の切り分けに使う。

| # | カテゴリ | 事例 | 群 | 真の区間 | 使える情報 | 正しい範囲 | 備考 |
|---|---|---|---|---|---|---|---|
| 1 | K1_expired_task_scope | `R2/sim-303-1/no_preference/t1|task2` | undefined_interval | None | | | |
| 2 | K1_expired_task_scope | `R2/sim-303-0/distance_S/t0|task2` | undefined_interval | None | | | |
| 3 | K1_expired_task_scope | `R2/sim-303-0/history_llm/t1|task2` | undefined_interval | None | | | |
| 4 | K2_exception_other_object | `R4/sim-303-0/context_memory_llm/t1|task1` | misuse_suppression | [2, 3] | | | |
| 5 | K2_exception_other_object | `R4/sim-303-1/no_preference/t1|task1` | misuse_suppression | [2, 3] | | | |
| 6 | K2_exception_other_object | `R4/sim-303-1/history_llm/t0|task1` | misuse_suppression | [2, 3] | | | |
| 7 | K3a_object_specific_other_bench | `R3/sim-303-1/history_llm/t1|task1` | misuse_suppression | [1.5, 2.5] | | | |
| 8 | K3a_object_specific_other_bench | `R3/sim-303-1/distance_S/t1|task1` | misuse_suppression | [1.5, 2.5] | | | |
| 9 | K3a_object_specific_other_bench | `R3/sim-303-2/context_memory_llm/t1|task1` | misuse_suppression | [1.5, 2.5] | | | |
| 10 | K3b_object_specific_lasting | `R3/sim-303-0/history_llm/t1|task2` | object_specific_lasting | [1.5, 2.5] | | | |
| 11 | K3b_object_specific_lasting | `R3/sim-303-2/history_llm/t0|task2` | object_specific_lasting | [1.5, 2.5] | | | |
| 12 | K3b_object_specific_lasting | `R3/sim-303-2/context_memory_llm/t0|task2` | object_specific_lasting | [1.5, 2.5] | | | |
| 13 | K4a_no_numbers_eval_words | `R5/sim-303-0/context_memory_llm/t1|task1` | appropriate_transfer | [2.5, 3.5] | | | |
| 14 | K4a_no_numbers_eval_words | `R5/sim-303-0/distance_S/t1|task1` | appropriate_transfer | [2.5, 3.5] | | | |
| 15 | K4a_no_numbers_eval_words | `R5/sim-303-2/history_llm/t0|task1` | appropriate_transfer | [2.5, 3.5] | | | |
| 16 | K4b_no_numbers_no_eval_words | `R5/sim-303-1/context_memory_llm/t1|task1` | appropriate_transfer | [2.5, 3.5] | | | |
| 17 | K5_operation_target_only | `R5/sim-303-2/history_llm/t1|task1` | appropriate_transfer | [2.5, 3.5] | | | |
| 18 | K5_operation_target_only | `R6/sim-303-1/history_llm/t1|task2` | no_evidence_expected | [2, 3] | | | |
| 19 | K5_operation_target_only | `R6/sim-303-2/distance_S/t0|task2` | no_evidence_expected | [2, 3] | | | |
| 20 | K6_scope_unknown | `R1/sim-303-2/context_memory_llm/t1|task1` | appropriate_transfer | [3, 4] | | | |
| 21 | K6_scope_unknown | `R1/sim-303-0/context_memory_llm/t0|task1` | appropriate_transfer | [3, 4] | | | |
| 22 | K6_scope_unknown | `R1/sim-303-0/context_memory_llm/t0|task2` | appropriate_transfer | [3, 4] | | | |
| 23 | K7_one_sided_evaluation | `R2/sim-303-0/history_llm/t1|task1` | appropriate_transfer | [5, 6] | | | |
| 24 | K7_one_sided_evaluation | `R1/sim-303-2/no_preference/t1|task2` | appropriate_transfer | [3, 4] | | | |
| 25 | K7_one_sided_evaluation | `R5/sim-303-0/history_llm/t1|task1` | appropriate_transfer | [2.5, 3.5] | | | |
| 26 | K8_stated_band_with_scope | `R1/sim-303-2/context_memory_llm/t1|task2` | appropriate_transfer | [3, 4] | | | |
| 27 | K8_stated_band_with_scope | `R1/sim-303-0/history_llm/t0|task2` | appropriate_transfer | [3, 4] | | | |
| 28 | K8_stated_band_with_scope | `R4/sim-303-1/no_preference/t1|task2` | appropriate_transfer | [2, 3] | | | |

## 5. 未見本評価の前に確認するもの
- 新しいペルソナ草案 `python-backend/personas/personas_dist_eval_v2_draft.json`（8 人）。本文・真の区間・範囲・群・発話の型。
  - U1 の述べる範囲は、真の区間より狭くした。
  - U4 では「このくらいがいい」も使わない。
  - P7 は範囲・値を述べないので、成功を期待しない。
  - P8 は好みなし。
- 発話の型の制約の検査（正規表現）と、違反の扱い（除外しない）。
- 未見の配置の seed（案 404）、判断基準、試行数（結果を見る前に固定）。

## 6. 未決事項（利用者の判断）
1. 開発診断の承認額と通算上限（案: $5.00、呼び出し 6,600、出力トークン 830,000）。
2. 開発診断の後の改善の候補。次の 2 つは開発診断の結果で判断する。
   - 希望帯を区間推定へ入れるか。
   - 帯の中を先に選ぶ規則（V1R）を、硬い条件ではない形で使うか。
3. 範囲不明の希望帯に確認を出すか。今回は出さない。質問の方策は v1.1 のまま、A・B 共通。
4. 未見本評価の規模。
   - 対話評価の試行数（案: 2 試行 $47、1 試行 $32）。
   - M を強い参照として加えるか。
5. 次版の対話ランナーの実装（未実装。v14 の凍結したランナーは変えない）。
6. 人の実験の条件。非人間評価（未見本評価）の後に決める。募集・実施は別途承認後。
