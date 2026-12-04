# Unity都市広場編集システム 開発資料

更新日: 2026-12-04。**現行の研究目的・着手順は [空間的な希望の共有・調整による共有配置形成](research/spatial_consensus/README.md) を優先する。**

- 目的: 個人別の空間的な希望を表現・共有・調整し、複数人の共有配置形成を支援する。
- 最初に読む: [新研究の現在地・優先順位](research/spatial_consensus/README.md) → [4段階の全体計画](research/spatial_consensus/research_plan.md) → [ステップ1の最小仕様・実装計画](research/spatial_consensus/step1_spec_and_implementation.md)。[相談の方針／今回の目標／暫定案／未決](research/spatial_consensus/decisions_and_open_questions.md)を区別する。
- 日程: 12/7画像を含む抽出・再構成を最優先（調整デモは追加進捗）、12/8報告、**12/16までに共有・調整と小規模比較・結果整理を一周**、12/26一次提出、1/15頃最終提出。
- 共通のシステム基盤: Unity・通信・配置JSON・幾何処理の資料は実コードと照合して再利用する。新しい希望表現が既存APIへ実装済みとは扱わない。
- [旧14](14_current_status_2026-12-02.md)・旧13などは旧研究の結果・判断根拠として元の場所に保存する。旧研究の距離一種類・単一物体等の制限を新研究へ適用しない。旧成果を複数人合意形成の有効性に読み替えない。
- 今回は文書更新・計画作成のみ。新研究のコード・実験・新規API課金は未着手。並行する資料作成・Unity表示改善の成果物は上書きしない。

## 旧研究の更新一覧（結果・判断根拠を保存）

以下は2026-12-02〜12-04の単一利用者研究の記録。[14](14_current_status_2026-12-02.md)は旧研究内の状態・結果の参照先であり、新研究の目的・着手順に優先しない。2026-11-28には距離の受容証拠・適用範囲・訂正系列を扱う研究への引き継ぎを追加した。旧日付の計画・実装状況は当時の履歴として扱う。

- 中心目的（2026-12-02）: 利用者の通常の指示・訂正から選好を学び、LLM による後続の配置判断を改善する。質問あり・なしは手段。
- 期限: 12/8 スライド報告、12/26 論文一次提出、1/15 頃最終提出。
- 新方式 v1.1 は実装済み。固定シナリオ・数理（H1・H2 支持、H3 不支持）を確認。12/2夜にC0・C1を実施し、C2は50/72対話で途中停止、C3未実行・判定なし。人での評価は未実施。
- 2026-12-02 夜: [現行 N・S・H・M の実LLM 評価の結果と失敗診断（C2 途中停止・C3 未実行・判定なし）](research/distance_v1/c2_results_2026-12-02.md)
- 2026-12-03: [C2 の完了と C3（現行 N/S/H/M）](research/distance_v1/c2c3_results_2026-12-03.md)。[凍結の追補（運用上限・再開・集計の修正）](research/distance_v1/freeze_addendum_2026-12-03.md)。[固定履歴での改善分析（開発用）](research/distance_v1/dev_stated_range_v1/README.md)。[次版の中心比較の設計（同日改訂）](research/next_version_design_2026-12-03.md)
- 2026-12-03 夜: [次版 v15-dev の実装と無料確認（実API 未実行）](research/nextver_v15/README.md)。[開発診断・未見本評価の計画と費用](research/nextver_v15/plan_2026-12-03.md)。[人が確認する本文・ラベル・未決事項](research/nextver_v15/human_check_v15.md)
- 2026-12-03 深夜: [v15 の実API 開発診断の結果（28 事例、B が A を下回った・開発データ）](research/nextver_v15/dev_diag_results_2026-12-03.md)。[API の前の仕様レビュー（エージェント）](research/nextver_v15/agent_review_dev_diag_2026-12-03.md)
- 2026-12-03 深夜（続き）: [状態の提示だけを変える比較（A＝B0＝B1、42/50）](research/nextver_v15/presentation_compare_results_2026-12-03.md)。[開発仮説 H-scope-1（普段→どのベンチも、未採用）](research/nextver_v15/hypothesis_lasting_scope.md)
- 2026-12-03 深夜（続き 2）: [独立予備評価の事前の固定](research/nextver_v15/prelim_eval_plan_2026-12-03.md)・[結果（A 50/78・B 45/78、改善・誤転用の抑制とも支持されない）](research/nextver_v15/prelim_eval_results_2026-12-03.md)
- 2026-12-03 朝: [ゲート＋限定履歴制御の系列診断の計画](research/nextver_v15/seqdiag_v1/plan_seqdiag_2026-12-03.md)・[保存ログの棚卸しと保証付き介入の診断](research/nextver_v15/seqdiag_v1/inventory_2026-12-03.md)・[結果（A・B15・G・GH とも 22/22 の天井、行動の差は 1 機会）](research/nextver_v15/seqdiag_v1/seqdiag_results_2026-12-03.md)
- 2026-12-04: [2 トラックの追加診断（共通の R 修正・保証付き介入の訂正、トラック1 例示情報＝判定できず API なし、トラック2 短版／負荷版＝4 条件とも 22/22）](research/nextver_v15/seqdiag_v2/README.md)
- 2026-12-04 夜: [履歴圧縮型の最小検証（計画・結果: F 28・R 2・C 25／28、入力 −5.2%、総費用の削減は成り立たず）](research/nextver_v15/compress_v1/compress_results_2026-12-04.md)
- 2026-12-04 深夜: [長い複数要求系列での履歴圧縮（第1段階の試算・設計固定、第2段階の結果: 長系列 F 12・R 4・C 10／12、短系列 C v2 26/28、実入力は長い時点で F 比 35〜39% 減、総費用の利益は共通処理とみなす試算でだけ）](research/nextver_v15/compress_long_v1/compress_long_results_2026-12-04.md)
- 2026-12-02 関連研究: [近年の主要会議を中心とした候補選定と概要・選出理由・今後の活用案](research/related_work_candidates_2026-12-02.md)（主候補7本、評価設計3本、発展候補5本、12/8の紹介構成案）
- 関連研究の詳細: [論文一覧・比較と28本の論文別メモ](research/related_work/README.md)、[添付対話の正誤確認と研究方針の判断](research/related_work/conversation_review.md)。2026-12-03に添付から11本を追加し、構造化の新規性、ペルソナ評価、主導権と主観評価の注意を整理。
- 12/8の準備一式: [構成・研究要約・出典・図表](presentations/2026-12-08/README.md)。旧草稿は履歴として残す。
- 12/8報告・助教相談の確定資料（2026-12-04）: [本編M01〜M12・付録A01〜A30の原稿、全実験の台帳、図表、旧ページとの対応、数値照合](presentations/2026-12-08_materials/README.md)。追加実験なし
- 2026-12-02 の資料: [旧ログの失敗診断](research/failure_diagnosis_2026-12-02/README.md)、[次の一変更の提案](research/next_change_2026-12-02.md)、[承認前の一括確認資料](research/distance_v1/human_check_packet_2026-12-02.md)、[論文の下書き](thesis_draft/README.md)、[人実験 v2 の準備](human_study_v2/README.md)、[12/8 報告の草稿](presentations/2026-12-08_progress.md)

## 旧研究の目的（履歴）
自然言語で都市広場を編集し、利用者の好みを学んで後続の曖昧な指示への提案に反映する。設計、実装状況、実験結果を区別して記録する。仕様の存在や動作テストの成功を、有効性の実証と同一視しない。

## 旧研究の引き継ぎ（履歴）
以下の[13：距離選好研究の引き継ぎ](13_distance_preference_handoff_2026-11-28.md)等は当時の計画。現行研究の着手は本書冒頭の新方針を使う。

- 主軸: 訂正系列から得た距離の受容証拠を、対象・課題範囲と結び付けて保持・転用する。
- 詳細: [距離選好の仕様](research/distance_preference_spec_2026-11-28.md)、[評価計画と人の実験への移行条件](research/distance_preference_eval_2026-11-28.md)。新方式は2026-11-28に実装し、固定シナリオ・数理比較まで実施（[結果](research/distance_v1/README.md)）。実LLM・ペルソナ・人での検証は未実施。ペルソナ評価の手順・指標・基準は[実API計画 v3](research/distance_v1/api_plan_2026-12-02.md)（2026-12-02、未承認）。研究全体の到達目標は、非人間実験の結果を踏まえた人による比較実験（[13](13_distance_preference_handoff_2026-11-28.md) 末尾の追記）。
- 現在地: v12のD1構造化120試行、D1自然言語30試行、D2ペルソナ60対話を実施済み。直接方式の保持・利用には限定的な支持があるが、差分方式の効果は弱く、履歴LLMへの優位は未確認。[既存結果](research/D_results_2026-11-26.md)を保存する。
- 直近の目標は非人間実験で改善の寄与と限界を検証すること。資料だけ整えて人の比較実験を開始しない。新しいAPI予算は未承認。
- [旧12](12_implementation_handoff.md)は2026-11-17の初週計画・当初合意の記録。現在の優先順位は13を優先する。

## 読む順序
最初に新研究の[入口](research/spatial_consensus/README.md)・計画・ステップ1仕様を読む。以下の03・04・05の幾何部分・07等は共通基盤として、研究範囲・選好・実験・旧開始指示は旧研究の資料として参照する。06の「採用時だけ更新」、05の固定Gaussian、全6特徴・全操作や距離一種類の旧記述を、新研究の制限として流用しない。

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
- 当初の初期仕様は単一案提示・6特徴固定で、旧距離研究は単一関係を先に検証した。新研究全体の制限ではない。距離評価の固定形式の推定と、LLMによる動的特徴式生成は別であり、後者を今回追加する指示ではない。
- 仕様の確定状況と、未実装／実装中／動作確認済み／実験検証済みは別に管理する。
- 本文の新しい明示的決定を、過去資料の計画より優先する。資料と異なる計算式・パラメータは変更として記録する。
- examplesのJSONは入力形式・テストデータの案。システム実装、JSON Schema、テストランナーそのものではない。

## 成果物の使い方
最新の研究方針は[新研究の入口](research/spatial_consensus/README.md)から引き継ぐ。[旧11の開始指示](11_claude_code_start.md)や13は旧研究の再現・経緯の参照先。既存コード・設定・結果を確認し、変更は別版で記録する。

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
