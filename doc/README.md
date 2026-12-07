# 研究・開発資料の入口

更新日: 2026-12-06。現行研究は**個人別の空間的な希望を表現・共有・調整し、複数人の共有配置形成を支援する研究**。現在地と正本の対応は [spatial_consensus/README](research/spatial_consensus/README.md) を最初に読む。

## 現行研究と管理

- [現在地・正本の対応・再開点](research/spatial_consensus/README.md)
- [研究計画・IMP／RES／THSタスク表・依存・期限](research/spatial_consensus/research_plan.md#tasks)
- [教授相談／利用者の採用決定／暫定設計／未決事項](research/spatial_consensus/decisions_and_open_questions.md)
- [主実験の情報条件・比較計画・実行前ゲート](research/spatial_consensus/step2_v1/comparison_plan_and_api_estimate.md)
- [実験・確認の索引](research/spatial_consensus/experiments.md)、[論文の章計画・執筆状況](thesis_draft/README.md)

主実験で理想図・未発話の関係・真の許容条件を持つのは利用者役と評価側だけ。これは採用済み方針だが、現行の理想図公開版プロトタイプは未改修。文書反映を実装・漏洩確認の完了としない。

## 共通のシステム基盤

- [構成・共通開発ルール](03_architecture.md)、[配置JSON・通信の資料](04_data_contracts.md)、[幾何・旧特徴の資料](05_geometry_and_features.md)、[対話・画面](07_interaction_flow.md)
- [Unity表示改善](unity_visuals/primitive_v1/README.md)

各資料は実コードと照合する。旧研究固有の重み・距離一種類・単一対象等を新研究の制限にしない。共通資料が新しい比較や非公開入力条件へ対応済みであることも意味しない。

## 関連研究

- [既存の論文一覧・メモと現行研究への読み方](research/related_work/README.md)
- ステップ別の採用部分・自前実装との違いは[実験索引](research/spatial_consensus/experiments.md)から方法書へ進む。全資料を毎回調べ直さない。

## 旧研究・過去の判断

[旧資料索引](archive/README.md)から、再利用する技術・比較資料・負の結果と判断根拠・旧準備へ進む。旧14、旧13、旧plan等の本文、結果・条件・ログ・設定・凍結・台帳は元の場所で保持する。今回、原資料の物理移動はしていない。

AGENTS.mdとCLAUDE.mdは同じ正本への短い入口。作業範囲は最新の依頼に従い、管理整備フェーズの制限を恒久的な実装禁止にしない。
