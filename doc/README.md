# Unity都市広場編集システム 開発資料

更新日: 2026-11-28。距離の受容証拠・適用範囲・訂正系列を扱う研究への引き継ぎを追加。以下の旧日付の計画・実装状況は履歴として扱う。

## 目的
自然言語で都市広場を編集し、利用者の好みを学んで後続の曖昧な指示への提案に反映する。設計、実装状況、実験結果を区別して記録する。仕様の存在や動作テストの成功を、有効性の実証と同一視しない。

## 今回の引き継ぎ
まず [13：現在の研究方針・実装順・Claudeへの依頼](13_distance_preference_handoff_2026-11-28.md) を読む。

- 主軸: 訂正系列から得た距離の受容証拠を、対象・課題範囲と結び付けて保持・転用する。
- 詳細: [距離選好の仕様](research/distance_preference_spec_2026-11-28.md)、[評価計画と人の実験への移行条件](research/distance_preference_eval_2026-11-28.md)。新方式は2026-11-28に実装し、固定シナリオ・数理比較まで実施（[結果](research/distance_v1/README.md)）。実LLM・ペルソナ・人での検証は未実施。ペルソナ評価の手順・指標・基準は[実API計画 v3](research/distance_v1/api_plan_2026-12-02.md)（2026-12-02、未承認）。研究全体の到達目標は、非人間実験の結果を踏まえた人による比較実験（[13](13_distance_preference_handoff_2026-11-28.md) 末尾の追記）。
- 現在地: v12のD1構造化120試行、D1自然言語30試行、D2ペルソナ60対話を実施済み。直接方式の保持・利用には限定的な支持があるが、差分方式の効果は弱く、履歴LLMへの優位は未確認。[既存結果](research/D_results_2026-11-26.md)を保存する。
- 直近の目標は非人間実験で改善の寄与と限界を検証すること。資料だけ整えて人の比較実験を開始しない。新しいAPI予算は未承認。
- [旧12](12_implementation_handoff.md)は2026-11-17の初週計画・当初合意の記録。現在の優先順位は13を優先する。

## 読む順序
最初に13とその仕様・評価計画を読み、次を既存方式・実装基盤の資料として参照する。06の「採用時だけ更新」、05の固定Gaussian、全6特徴・全操作を優先する旧記述を、新方式の制限として流用しない。

1. [研究範囲](01_research_scope.md)
2. [要件](02_requirements.md)
3. [構成](03_architecture.md)
4. [データ契約](04_data_contracts.md)
5. [幾何・特徴・探索](05_geometry_and_features.md)
6. [選好学習](06_preference_learning.md)
7. [対話・画面](07_interaction_flow.md)
8. [実験計画](08_experiment_plan.md)
9. [実装計画・動作テスト](09_implementation_plan.md)
10. [決定事項・未決事項](10_decisions_and_open_questions.md)
11. [Claude Codeへの開始指示](11_claude_code_start.md)

## 文書の扱い
- 「確定」は利用者が合意した要件。「暫定」は初稿の実装案であり、研究上の正解ではない。
- 暫定案は小さな実装・動作確認に用いてよい。変更時は理由と影響を決定記録に残す。研究目的や必須範囲を変更する場合は利用者と相談する。
- 当初の初期仕様は単一案提示・6特徴固定。現在の研究は単一の距離関係に限定して先に検証する。距離評価の固定形式のパラメータ推定と、LLMによる動的特徴式生成は別である。
- 仕様の確定状況と、未実装／実装中／動作確認済み／実験検証済みは別に管理する。
- 本文の新しい明示的決定を、過去資料の計画より優先する。資料と異なる計算式・パラメータは変更として記録する。
- examplesのJSONは入力形式・テストデータの案。システム実装、JSON Schema、テストランナーそのものではない。

## 成果物の使い方
最新の設計資料はリポジトリ直下のdoc/。別チャットには [11の現在の開始指示](11_claude_code_start.md) を渡し、13から引き継ぐ。既存コード・設定・結果を確認し、変更は別版で記録する。

## 出典
初稿は利用者との2026-10-13〜14の設計協議を主たる仕様根拠とする。背景は中間試問会資料 A05_Watanabe_Soma(5).pdf、Watanabe_Soma(20261013-051400).pdf、および利用者提供の舩冨・川﨑・伊藤先生の査読コメント。添付PDFはこのパッケージに複製していない。初稿では関連研究の新規調査を含めていない。2026-11-28の方針と確認した一次資料は13を参照する。


## 2026-11-21 追加
- 研究目的に対応する実験計画と段階記録: experiment_plan_2026-11-21.md
- 研究設計メモ（事実・仮説・確認事項）: research_design_memo_2026-11-21.md
- B比較の事前登録と結果: research/b_comparison_prereg_2026-11-21.md、experiments/b_comparison/
- 予備実験の準備: pilot/

## 2026-11-25 追加
- 選好状態の形成の原因・変更・結果・限界: research/state_formation/README.md（仕様: research/state_formation_spec_2026-11-25.md）
- 次の実API確認と再比較の計画・費用案（未承認）: research/eval_v2/plan_2026-11-25.md

- 抽出診断A の結果と次の計画: research/state_formation/diagA-sol-1/README.md、research/eval_v2/plan_B_2026-11-25.md

- 抽出と保持範囲の改善（scope_v3）: research/scope_v3/README.md、本比較Dの準備状況: research/eval_v2/plan_D_2026-11-25.md、P3型の指標案: research/eval_v2/p3_metric_2026-11-25.md

## 2026-11-26 追加
- 本比較D の前の確認: research/pre_D/README.md（決定待ち decisions_needed.md）、手動確認: unity_manual_check_2026-11-26.md、D計画: research/eval_v2/plan_D_final_2026-11-26.md、別作成者・人手の資料: research/eval_v2/human_material_kit_2026-11-26.md

- v12（今回の評価を課題内で使う・量 v2・通信断）: research/scope_v4/README.md、D の固定計画: research/eval_v2/plan_D_fixed_2026-11-26.md、人の確認項目: research/eval_v2/human_check_items_2026-11-26.md
