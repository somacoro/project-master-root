# システム構成（暫定実装案）

> **2026-12-02 の状態**: 現在の研究目的・期限・実装状況・確定／暫定／未決は [14](14_current_status_2026-12-02.md) を優先する。以下の日付付きの記述は当時の記録。 現行 S は数式による候補選択、H・M は LLM による候補選択（14 §4）。

## 距離選好研究への追加境界（2026-11-28 計画。2026-12-01 時点で `plaza_backend/distance_pref.py`・`distance_lang.py`・session の distance_* 条件として実装）

[13](13_distance_preference_handoff_2026-11-28.md)を現在の引き継ぎとする。既存の候補生成・幾何検査・プレビュー・通信復旧を再利用し、新方式を別IDで追加する。

| 境界 | 新たな責務 |
|---|---|
| LanguageInterpreter | 明示的距離評価、評価した案、対象・参照、範囲・例外を構造化。距離・更新式・座標を推測しない |
| EvidenceStore / RequestFamilyTracker | 提示案と根拠の対応、同じ未達要求の系列、撤回・置換・失効を保持 |
| DistancePreferenceEstimator | 有効な証拠から受容領域の不確実性を再構成。旧weights更新とは別の差し替え境界 |
| ApplicabilityResolver | 今回の対象・課題・一般・例外を判定し、候補ごとに使える証拠を選ぶ |
| ScopeQuestionManager | 保留質問と根拠、回答、無回答・取消・期限を管理 |
| CandidateRanker | 共通候補へ距離評価と変更コストを適用。必須指示・幾何は学習した好みより優先 |
| ResearchLogger / ExperimentRunner | 推定・適用範囲・候補被覆・確認負担を記録し、評価専用の真値を編集処理へ渡さない |

責務の境界案であり、クラス数・ファイル名を固定するものではない。更新は `有効な証拠 + 設定 → 推定 + 監査` として再生可能にし、オンラインと復元を一致させる。[距離選好仕様](research/distance_preference_spec_2026-11-28.md)を参照する。

## モジュール
| モジュール | 責務 |
|---|---|
| Unity SceneAdapter | GameObjectと共通SceneStateの相互変換 |
| Unity InteractionUI | テキスト、選択、プレビュー、採否、視点操作 |
| Python SessionService | セッション、版、提案、採用の整合性管理 |
| LanguageInterpreter | 操作・対象条件・好みの根拠を構造化 |
| TargetResolver | シーン内の実在IDへ条件を解決 |
| CandidateGenerator | 操作と解釈から複数候補を生成 |
| GeometryValidator | footprint、敷地、禁止領域などの検証 |
| FeatureRegistry / FeatureEvaluator | IDと版に基づく特徴定義・計算 |
| CandidateRanker | 指示適合・効用・変更量による順位付け |
| PreferenceLearner | 根拠を選び、重みを更新 |
| ExperimentRunner / UserSimulator | 固定シナリオ、数理・LLM利用者 |
| EventLogger | 再現・分析用の不変イベントを保存 |

## 通信と状態
同一PCのlocalhost HTTP/JSONを初期案とする。具体的なWebフレームワーク、Python版、依存ライブラリは実装開始時に互換性を確認して固定する。
Pythonはセッションの確定SceneState・選好状態を管理する。Unityは起動時にシーンを取り込み、以後は承認された版を描画する。Unity側で手動変更した場合は新しい状態として明示的に再同期し、古い提案を無効化する。
各リクエストにrequest_idとbase_scene_revisionを付与。同一セッションの変更処理を直列化し、二重採用で重みが二重更新されないようにする。

## C#とPythonの境界
PythonはUnityのColliderを直接参照しない。全判定に必要なfootprint・高さ・向き・役割を送る。初期版の正規の幾何判定は共通データに対してPythonが実施し、Unity表示側が同じ寸法を使う。将来Unityの物理判定を追加する場合は判定バージョンと結果を記録し、食い違いを隠さない。
研究用の特徴計算をUnityとPythonで別々に実装しない。ヘッドレス実験でも同じ特徴・探索・学習処理を使う。

## 差し替え境界
- LLMProvider: structured request→validated response。モデル名、温度、制限、再試行を設定化。
- Planner: SceneState + EditIntent + PreferenceState→Candidate[]。
- Learner: Evidence + before/after + prior state→updated state + audit。
- UserSimulator: 観察可能な提案情報→accept/reject/revise/finish。
- FeatureEvaluator: SceneState + FeatureDefinition→value + validity + diagnostics。

## エラー
schema_invalid、target_not_found、target_ambiguous、infeasible、timeout、provider_error、stale_revisionを区別する。失敗時は確定配置・重みを保持し、理由付きイベントを出す。再試行回数は有限。既に採用されたrequest_idの再送には同じ結果を返す。
