# 旧研究資料・保存先の索引

整理日: 2026-12-06。**論理的な区分だけを行い、原資料は移動しない。** 現行研究は[共有配置形成](../research/spatial_consensus/README.md)、現行実験は[実験索引](../research/spatial_consensus/experiments.md)を参照する。古い「現在」「次」「承認済み」は当時の範囲であり、現在の実行許可ではない。

## フォルダ単位の役割

| 主な区分 | 資料・保存先 | 継続利用・注意 |
|---|---|---|
| 共通の技術・知見 | [構成](../03_architecture.md)、[データ契約](../04_data_contracts.md)、[幾何等](../05_geometry_and_features.md)、[対話](../07_interaction_flow.md)、[表示改善](../unity_visuals/primitive_v1/README.md) | 現コードと照合して再利用。旧の全6特徴・距離一種類・単一対象という研究範囲まで新研究へ適用しない |
| 比較・再現に使える旧方式 | [旧D結果](../research/D_results_2026-11-26.md)、[距離証拠研究](../research/distance_v1/README.md)、[旧数理・学習比較](../experiments/)、リポジトリ直下の [archive](../../archive/) | 旧条件・設定・版の再現資料。新主実験の比較条件として採用するかは別途設計する |
| 採用しなかった方式・判断根拠 | [次版v15と負の結果](../research/nextver_v15/README.md)、[状態形成](../research/state_formation/README.md)、[旧14](../14_current_status_2026-12-02.md)、[旧決定記録](../10_decisions_and_open_questions.md) | 不支持・失敗も保存。個人の記憶・抽出等の知見として利用し、合意形成の有効性に読み替えない |
| 旧計画・引き継ぎ | [09](../09_implementation_plan.md)、[11](../11_claude_code_start.md)、[12](../12_implementation_handoff.md)、[13](../13_distance_preference_handoff_2026-11-28.md)、[plan](../plan.md)、[旧評価準備](../research/eval_v2/) | 当時の計画・判断の記録。現行タスク管理は新研究の計画へ集約 |
| 旧発表・集計の索引 | [資料一式](../presentations/2026-12-08_materials/README.md)、[実験索引](../presentations/2026-12-08_materials/ledger/experiment_index.md)、[技術確認の表](../presentations/2026-12-08_materials/ledger/technical_checks.csv) | 詳細の再調査はせず既存索引を再利用。方針転換前の原稿を新研究の最新発表資料としない |
| 旧論文・人実験準備 | [旧本文を含む論文管理](../thesis_draft/README.md)、[旧人実験準備](../human_study_v2/README.md)、[旧pilot](../pilot/) | 旧本文は転用元。募集・人の実験の承認や新研究の条件固定を意味しない |

一つのフォルダが複数の役割を持ってよい。「古い」「負の結果」であることを削除理由にしない。全資料の個別分類は今回の範囲外。

## 移動を保留するもの

| 候補 | 現在の扱い・将来の確認 |
|---|---|
| 旧発表のコピー・旧開始指示・過去の計画 | 将来の整理候補。相対リンクと利用中の参照を確認してから判断。今回は本文とパスを保持 |
| 原結果・入力・条件・ログ・設定・凍結・台帳 | 移動しない。ランナーのパス、ハッシュ対象、文書リンク、再現手順が依存 |
| リポジトリ直下のarchive内の旧ソース | そのまま保持。文書へのリンクやシンボリックリンクを含むため、一括移動しない |
| 旧論文章本文 | 現行章構成へ転用する箇所を決めるまで保持。今回、章の全面改稿・移動はしない |

運用入口を短くする前のCLAUDE.mdは、[2026-12-06の保存コピー](claude_before_management_2026-12-06.md)へ原文を保存した。これは新規の保存コピーで、旧研究の原資料・フォルダの物理移動ではない。有効な開発規則は[共通開発ルール](../03_architecture.md#development-rules)へ引き継ぐ。保存コピーは過去の記録で、現在の指示の正本ではない。
