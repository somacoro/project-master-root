# 個人別の空間的希望による共有配置形成研究

**2026-12-21　v19 で v18 の指摘の局所修正と、確認用の人工履歴 6 本による無送信の統制比較（A・B・E × CS0・CS1）を実施。自然対話は無送信の実行準備まで（研究 API 0 回）。統合版の実 LLM 自然対話比較は未実施。**　[次の再開点](#resume-next) ｜ [タスク表](research_plan.md#tasks) ｜ [v19 結果](step2_v2/pref_weights/v19/results_v19_2026-12-21.md) ｜ [論文管理](../../thesis_draft/README.md)

## 目的と採用済み条件

複数人の公開発話から空間的な希望を人物別に把握・更新し、本人と他者の希望を考慮した共有配置の生成・編集を支援する。

- **[研究課題と貢献の候補](../../thesis_draft/sc_ch1_background_rq.md#rq-after-pw-v5)**　RQ1 は発話から区別できる希望・優先関係・条件、中心の RQ2 は選好更新がどの候補条件で編集に届き誰の希望がどう変わるか、RQ3 は他者を踏まえた再提案・譲歩と受容の過程を問う。情報境界と監査、人物別記録、発話から物理量・反応までの追跡、重みと配置選択の対応を貢献候補とする。著者・指導教員の確認前。
- **[U10](decisions_and_open_questions.md#management-20261206) は採用済み**。本人役は自分の理想図を持つ。理想図・未発話の関係・真の許容条件は各本人役と評価側に限り、支援側は公開環境・配置・発話・反応を使う。[入力境界と実行前条件](step2_v1/comparison_plan_and_api_estimate.md#information-boundary)を参照。規則の採用、個々の実装、実送信時の確認を区別する。

## 現在地（証拠の強さを分離）

- **既存の比較**　[段階B](step2_v2/stage_b/results_2026-12-08.md) は全履歴 LLM 方式 FH と初期の人物別空間制約方式 RG の主比較。[旧版の R2 と統制診断](experiments.md)で扱った対話、固定履歴の選び直し、人工例は、それぞれ条件・分母が異なる。後続のベイズ更新 B と FH の本比較には数えない。

<a id="resume-pw-v19"></a>

- **v19（12/21、無送信）**　[SC2PW-V19](experiments.md#sc2pw-v19)。v18 の CS1 の適用失敗の原因の特定と別版での修正、数量の経路・独立評価の局所修正、方式の結果を見る前に固定した人工履歴 6 本での統制比較、自然対話の実行処理と通算の偽通信。統制比較では第一候補の相違が A 対 B で 1/18、B 対 E で 0/18、本人の重点の改善と他者の既充足の維持は 3 方式で同じだった（[結果§6](step2_v2/pref_weights/v19/results_v19_2026-12-21.md#v19-confirm)）。[終了後の照合](step2_v2/pref_weights/v19/results_v19_2026-12-21.md#v19-review)で固定範囲・集約の説明・既充足喪失の分母を訂正。規則・指示文案・本比較案は未採用。

<a id="resume-pw-v18"></a>

- **v18（12/21、無送信）**　[SC2PW-V18](experiments.md#sc2pw-v18)。v17 保存応答の事後追跡、意味処理・独立評価・対話実行の開発確認。人工履歴で重みにより候補間の順位が逆転しても最上位群と第一候補は共通だった。CS1 の編集適用などに未確認点がある（[事後照合](step2_v2/pref_weights/v18/results_v18_2026-12-21.md#v18-review)）。規則・本比較案は未採用。

<a id="resume-pw-v17"></a>

- **v17（12/21、実抽出 1 回）**　[SC2PW-V17](experiments.md#sc2pw-v17) で期待 8 発話と変換の文脈を直し、保存応答からの全段の採点と、承認照合を通る中断・再開を無送信で確認した。条件付き承認の範囲で I′ 単独の実抽出を 1 回行った（60 試行、台帳 0.85 米ドル、停止・再試行なし）。構造化出力の意味が期待に合ったのは 50/60、変換後に必要なイベントができたのは 40/42。主な失敗は種類の区別・下限の数量・欄の付加。期待は AI の作成と自己点検、1 回の実行の値。[結果書](step2_v2/pref_weights/v17/results_v17_2026-12-21.md#v17-summary)。新しい規則は未採用。

<a id="resume-pw-v16"></a>

- **v16（12/21、無送信）**　[SC2PW-V16](experiments.md#sc2pw-v16) で期待・採点・指示を修正。模擬データで段階別の採点、偽通信で中断点ごとの再開を確認した。[終了後の再照合](step2_v2/pref_weights/v16/results_v16_2026-12-21.md#v16-review)で、指定 run の全段の採点と、承認照合を通る再開の未確認箇所を特定。新しい規則は未採用。

<a id="resume-pw-v15"></a>

- **実装済み**　[SC2PW-V15](experiments.md#sc2pw-v15) で I′ の否定・条件・単位・順序・語彙と文脈を局所修正し、技術失敗と空の根拠を区別した。約 60 発話の診断条件（公開の入力と評価側の期待を分離）と送信の経路を用意した。全て未採用。
- **動作確認と開発例の比較**　模擬の構造化出力の 30 対照で v14 の不整合 20 件を解消し 10 件を維持、重みの回帰は v14 の最終の保存値と同じ。偽通信では試した中断点で再送なし。終了時の U10 走査は不合格を含む。[再照合](step2_v2/pref_weights/v15/results_v15_2026-12-21.md#v15-review)を参照。
- **未検証・判断待ち**　新しい発話での実LLM の抽出性能、本人役の反応、方式の優劣。期待は AI の作成と自己点検（人の注釈なし）。見積りは参考 0.64・保守 1.04 米ドル、停止上限の提案 2.50（未承認）。[判断事項](decisions_and_open_questions.md#pw-v15-20261221)は未決。

<a id="resume-next"></a>
## 次の再開点

1. **執筆を並行**　[提出用原稿の現在地と研究側の分担](../../thesis_draft/README.md#v19-thesis-note)に沿い、12/25・12/26 は既存成果で進める。
2. **[v19 後の次案](research_plan.md#after-v19-review)**　実支援の継続・再開と画像を含む入力を無送信で照合する案。自然対話の[条件は未決](decisions_and_open_questions.md#pw-v19-20261221)。v17 の承認は使用済み。

## 正本と読む順序

| 情報 | 正本 | 本書以外で重複管理しないもの |
|---|---|---|
| 現在地・次の着手点 | 本README | 上位入口には詳細状態を複製しない |
| 研究目的・工程、IMP／RES／THS、採否・進捗・必須度・依存・締切・完了根拠 | [研究計画・タスク表](research_plan.md#tasks) | 別のTODO／STATUS表を作らない |
| 相談に基づく事項、利用者の採用決定、暫定案、未決 | [決定記録](decisions_and_open_questions.md) | 研究上の変更や承認を進捗から推測しない |
| 主比較の情報条件・役割・手順・実行前ゲート | [比較計画](step2_v1/comparison_plan_and_api_estimate.md) | 詳細な入力契約・比較案・費用前提を別文書で再定義しない |
| 実装・方法・原結果・版・実行ログ | [実験索引](experiments.md)から各step／runへ | 索引は入口。数値・実行条件は原記録を参照 |
| 論文章構成・原稿状態 | [論文管理](../../thesis_draft/README.md) | タスク期限は研究計画、本文・出典は各章 |
| 関連研究 | [既存の文献索引](../related_work/README.md) | 採用判断は決定記録、実装した部分は方法書 |
| 共通開発・保存・検証・APIの規則 | [共通開発ルール](../../03_architecture.md#development-rules) | AGENTS／CLAUDEは同じ正本への短い入口 |
| 旧研究の保存先・再利用方針 | [旧資料索引](../../archive/README.md) | 原資料を移動せず元の索引・パスを利用 |

## 過去の再開記録

[旧入口の保存版](README_history_2026-12-21.md)の「次」は各時点の記録。以後はこの入口の要約と再開点を更新し、版ごとの履歴は実験索引、採否は決定記録、依存と期限はタスク表に残す。

<a id="resume-pw-v14"></a> [v14 当時の記録](README_history_2026-12-21.md#resume-pw-v14)・[終了記録](research_plan.md#pw-v14-done)（再照合で C1・C6 は部分確認、終了時の出力検査は PH-18 で不合格と明記）

<a id="resume-pw-v6"></a> [v6 当時の記録](README_history_2026-12-21.md#resume-pw-v6)

<a id="resume-pw-v13"></a> [v13 当時の記録](README_history_2026-12-21.md#resume-pw-v13)

<a id="resume-pw-v12"></a> [v12 当時の記録](README_history_2026-12-21.md#resume-pw-v12)

<a id="resume-pw-v11"></a> [v11 当時の記録](README_history_2026-12-21.md#resume-pw-v11)

<a id="resume-pw-v9"></a> [v9 当時の記録](README_history_2026-12-21.md#resume-pw-v9)

<a id="resume-pw-v8"></a> [v8 当時の記録](README_history_2026-12-21.md#resume-pw-v8)

<a id="resume-after-v7-integration"></a> [v7 後の原稿統合 当時の記録](README_history_2026-12-21.md#resume-after-v7-integration)

<a id="resume-pw-v7"></a> [v7 当時の記録](README_history_2026-12-21.md#resume-pw-v7)
