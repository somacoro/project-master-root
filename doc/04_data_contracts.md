# データ契約（v0.1案）

> **2026-12-02 の状態**: 現在の研究目的・期限・実装状況・確定／暫定／未決は [14](14_current_status_2026-12-02.md) を優先する。以下の日付付きの記述は当時の記録。

> 現在の研究は[13](13_distance_preference_handoff_2026-11-28.md)を優先する。以下のpolarity・weights中心の型は旧方式の契約。新しい距離証拠の追加案は末尾と[仕様](research/distance_preference_spec_2026-11-28.md)を参照。現APIが新契約へ対応済みとは扱わない。

## 共通規約
UTF-8 JSON。内部単位はm、角度はdegree。平面座標はUnityのx,z、高さはy。原点は広場南西、範囲x∈[0,20], z∈[0,10]。yaw=0は+z、yaw=90は+x。方角を画面の左右と混同しない。「右」は初期版では固定俯瞰図の+xとし、画面に方位を表示する。カメラ基準の指定は後続機能。
IDは削除後も再利用しない。数値は有限値のみ。辞書の順序に依存しない。schema_version、feature_set_version、catalog_versionを記録する。

## 主要データ
| 型 | 必須情報 |
|---|---|
| SceneState | session_id, scene_revision, boundary, entrances, forbidden_regions, objects, catalog_version |
| ObjectState | object_id, type_id, position_m{x,y,z}, yaw_deg, dimensions_m{x,y,z}, footprint_local_xz, attributes, roles |
| EditIntent | action, target_selector, resolved_target_ids, relation, requested_scope, preference_evidence, ambiguities |
| PreferenceEvidence | feature_id, polarity(-1/0/+1), source_span, evidence_type, scope, related_proposal_id |
| FeatureDefinition | feature_id, definition_version, description, dependencies, calculator_id, parameters, normalization, empty_case |
| FeatureSnapshot | feature_set_version, values_by_id, validity_by_id, diagnostics |
| PreferenceState | learner_id, learner_version, weights_by_id, feature_set_version, parameters, evidence_history |
| Candidate | proposal_id, base_scene_revision, parent_proposal_id, scene, intent_checks, geometry_checks, features, score_components |
| Feedback | feedback_id, proposal_id, accept/reject/revise, text, selected_ids, timestamp |

footprint_local_xzは物体中心を原点とする多角形。ベンチの前面はlocal +z。境界・footprintへの変換を共通テストする。
requested_scopeはsingle/group/all/global。対象不明をallとして補完しない。複合指示はoperations配列で表現し、初期版は全体を一つのトランザクションとして成功または失敗させる。
PreferenceEvidenceのscopeはcurrent_edit / general / uncertain。LLMの分類結果は真値ではなく解析結果として保存する。

## APIの初期案
| API | 用途 |
|---|---|
| GET /health | 稼働確認 |
| POST /sessions | 初期SceneState・設定からセッション作成 |
| POST /sessions/{id}/proposals | 発話・選択ID・基準版・修正元から提案 |
| POST /sessions/{id}/feedback | 採用／却下。冪等な確定処理 |
| GET /sessions/{id}/state | 確定配置・処理状態を再同期 |
| POST /sessions/{id}/reset | 新しい試行として初期化。過去ログを消さない |

修正はproposalsへparent_proposal_idを渡す。返却statusはproposed / clarification_required / failed。採用応答は新しいscene_revisionと学習監査情報を含む。タイムアウト後はstateを取得し、成功した採用を再実行しない。

## ログ
JSONLのイベント列と、初期設定・シーン・特徴定義のスナップショットを保存する。全イベントにrun_id, session_id, event_id, request_id, UTC timestamp, scene_revisionを付ける。
イベント種: session_started, utterance_received, interpretation_completed, targets_resolved, candidates_generated, proposal_presented, feedback_received, scene_committed, learning_updated, clarification, failure, session_finished。
候補ごとの制約判定、提示前後の特徴、重み、更新マスク、根拠span、探索seed、候補数、処理時間、モデル設定、プロンプト版、利用量を保存。API応答の機密情報は除去する。
システムが読めるログと、真の重み・ペルソナを含む評価専用ログを分離する。学習処理へ評価専用ログを渡さない。

## 保持根拠・反復分析用の追加契約案
PreferenceEvidenceにevidence_id、utterance_id、episode_id、scope、polarity、source_span、対象ID・関係、作成版、状態(active/superseded/consumed/expired)、関連提案IDを追加する。採用時には使用した根拠IDと採用イベントIDの対応を保存する。根拠だけの入力はknowledge_recordedとして返し、提案なし・scene_revision不変・重み不変とする（このstatus追加は暫定API案）。Evidence履歴の保存と、学習器が参照可能な有効根拠は分離する。
操作ログにはepisode_id、retry_of/correction_of、対象ID、操作・関係、前後配置・特徴、達成判定、採否、根拠ID、システム選択と利用者要求の区別を保存する。評価専用ラベル・真の重みは編集系の入力から分離する。

## 2026-11-26 v12 の追記（暫定）
- `POST /sessions/{id}/abort`（request_id, reason, detail）: 試行を技術的失敗として閉じる。以後の更新は `session_aborted`。
- `GET /sessions/{id}/state` に pending_proposal・last_request_id・aborted。保存される preference_state に handled_requests。再起動で結果を失った再送は `request_result_unavailable`。
- edit.reference に object_id（rule=specified_object）。構造化指示は reference_object_id。
- evidence の status に adopted（adopted_task_id / adopted_episode_id / adopted_proposal_id / adopted_revision）。learner の記録に evaluation_weights。

## 2026-11-28 距離証拠の追加契約案（未実装）

| 型 | 追加情報 |
|---|---|
| DistanceEvidence | evidence_id、評価発話のspan、evaluated_proposal_id、対象ID・参照木ID、Pythonで計算したdistance_m、too_close / too_far / acceptable、抽出・検証の版と結果 |
| RequestFamily | request_family_id、複数episodeとの対応、継続／新要求の判定根拠、対象と参照、開始・終了・未確定 |
| Applicability | 対象ID／種類、課題・一般・未確定、例外と期限、明言／確認の根拠ID |
| DistancePreferenceState | 推定器・設定版、有効証拠ID、受容境界の情報・不確実性、無証拠／部分同定／矛盾／未対応、候補評価の係数 |
| ScopeQuestion | question_id、元の証拠ID・要求系列、範囲の選択肢、質問・回答・無回答・取消・失効、解決結果 |
| EvidenceLifecycle | supersedes / retracted_by / expires_at等、再構成の根拠と除外理由、状態前後の版 |

候補ログは、同一の参照木に対する候補距離、適用根拠、距離評価、変更コストを分ける。評価専用の真の受容範囲・適用範囲は編集側の状態へ格納しない。技術的episodeと独立要求系列を同じIDで代用しない。

`scene_revision`は配置の確定版であり、証拠・推定の変更回数を兼ねない。新方式では提示案への明示評価だけで推定が変わり得るため、証拠イベントと推定版を別に監査する。提案の応答喪失・再送でも同じ根拠を二重記録しない。

明示評価をしたあとで案を却下しても、その理由が距離の撤回とは限らない。通常の採否だけでは距離証拠を生成・反転しない。質問への返答と元根拠の対応、撤回・期限切れの再構成、復元を新しいschema版で検証する。具体的なフィールド名・API追加は実装前に記録し、旧結果のJSONを書き換えない。

## 2026-11-28 distance_evidence_v1 の追加（config v13。旧の要求・応答は不変）
要求（POST /sessions/{id}/proposals）に任意で追加:
- `distance_feedback`: `{kind: too_close|too_far|acceptable, proposal_id?, target_id?, reference_id?, source_span?, scope?: {kind: this_object|task|general|exception|unknown}, supersedes?: [evidence_id]}`。距離の値は受け取らない（サーバが評価した提示案の配置から計算）。proposal_id を省くと提示中の案、無ければ最後に提示した案。
- `scope_answer`: `{question_id, answer: this_object|task|general|cancel}`。`distance_retract`: `{evidence_ids: [...]} | {latest: true}`。`continues_family`: bool（採用後の「やっぱり」）。
- 発話から解釈する場合は、解釈器が同じ項目を返す（規則 dist-rule-v1／実LLM interp-prompt-v5）。
応答: `distance`（記録した証拠ID・確認・回答・撤回・推定の要約）。提案には `request_family_id`・`family_link`・`distance_audit`（S/P/R/F の層・推定・使った証拠）。研究者表示 `research.distance_lines`・`distance_question_id`・`distance_question_text`。
状態: `preference_state.distance` = `{version, settings, evidence[], events[], families[], questions[], seq}`。証拠の項目は仕様 §6（evidence_id, request_id, source_span, extractor_version, evaluated_proposal_id, evaluated_is_current, target_object_id, reference_object_id, distance_m, feedback_kind, episode_id, request_family_id, task_id, scope{kind, object_id, task_id, confirmed_by}, status, duplicate_of, supersedes, superseded_by, retracted_by, ended_reason）。推定は保存せず、有効な証拠から毎回作り直す。
選択条件: `distance_S`（提案）、`distance_P`（範囲なし）、`distance_R`（系列の代わりに episode）、`distance_F`（固定区間）、`context_memory_llm`（条件 M）。どの条件でも S/P/R/F の選択を同じ候補集合で比較用に記録する。

### 2026-12-01 v1.1 の追加項目（config v14）
証拠に `scope_inherited`（継承元の質問 ID、または `differs_from:<ID>`）。系列に `confirmed_scope`（`{kind, question_id}`、取消は `declined`）。確認に `target_object_id`・`reference_object_id`。応答の `distance.question.shown_as`（new／reshown）。提案の `distance_audit.family_resolution`（候補選択の前に決めた `{family_id, link}`。新要求は family_id が null）。研究者表示に確認の数（新規・再表示・回答・取消・失効・保留）。分析用 `distance_pref.question_counts(state)`。
