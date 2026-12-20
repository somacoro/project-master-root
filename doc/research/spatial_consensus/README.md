# 個人別の空間的希望による共有配置形成研究

**2026-12-21　v14 の無送信診断を終了。I′ 単独の実抽出診断と統合版の本比較は未実施・未承認。**　[次の再開点](#resume-next) ｜ [タスク表](research_plan.md#tasks) ｜ [v14 再照合](step2_v2/pref_weights/v14/results_v14_2026-12-21.md#v14-review) ｜ [論文管理](../../thesis_draft/README.md)

## 目的と採用済み条件

複数人の公開発話から空間的な希望を人物別に把握・更新し、本人と他者の希望を考慮した共有配置の生成・編集を支援する。

- **[研究課題と貢献の候補](../../thesis_draft/sc_ch1_background_rq.md#rq-after-pw-v5)**　RQ1 は発話から区別できる希望・優先関係・条件、中心の RQ2 は選好更新がどの候補条件で編集に届き誰の希望がどう変わるか、RQ3 は他者を踏まえた再提案・譲歩と受容の過程を問う。情報境界と監査、人物別記録、発話から物理量・反応までの追跡、重みと配置選択の対応を貢献候補とする。著者・指導教員の確認前。
- **[U10](decisions_and_open_questions.md#management-20261206) は採用済み**。本人役は自分の理想図を持つ。理想図・未発話の関係・真の許容条件は各本人役と評価側に限り、支援側は公開環境・配置・発話・反応を使う。[入力境界と実行前条件](step2_v1/comparison_plan_and_api_estimate.md#information-boundary)を参照。規則の採用、個々の実装、実送信時の確認を区別する。

## 現在地（証拠の強さを分離）

- **既存の比較**　[段階B](step2_v2/stage_b/results_2026-12-08.md) は全履歴 LLM 方式 FH と初期の人物別空間制約方式 RG の主比較。[旧版の R2 と統制診断](experiments.md)で扱った対話、固定履歴の選び直し、人工例は、それぞれ条件・分母が異なる。後続のベイズ更新 B と FH の本比較には数えない。

<a id="resume-pw-v14"></a>

- **実装済み**　[SC2PW-V14](experiments.md#sc2pw-v14) で評価器のキャッシュ、解釈・記録、選択案の適用を修正し、本人役・解釈器 I′・FH・等重み A・B の模擬経路を接続した。
- **動作確認と開発例の比較**　保存履歴の再評価・尺度の切替、人工対照、同一履歴での候補集合と A・B・順位重み E の照合、偽通信・再開まで。Y の例では重点改善の候補があっても選択に至らず、尺度だけを替えると選択が変わった。[確認範囲](step2_v2/pref_weights/v14/results_v14_2026-12-21.md#v14-claims)を参照。
- **未達・未検証**　測定の全件照合・一部の変化例が不足し、終了時の出力検査は PH-18 で不合格。新版の実抽出、本人役の反応、方式の優劣は未検証。[開発設定・採否](decisions_and_open_questions.md#pw-v14-20261221)は未決。

<a id="resume-next"></a>
## 次の再開点

1. **執筆を並行**　12/25 の 7〜8 割の草稿と 12/26 の一次提出は v10 までで成立させる。[後続版の追記と残作業](../../thesis_draft/README.md#v14-thesis-note)。
2. **[次回案](research_plan.md#pw-v15-proposal)**　I′ の局所修正、PH-18 の解消確認、単独診断の条件固定、送信経路の無送信監査と再見積もりまで。未着手。実送信・本比較・課金は別判断。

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

<a id="resume-pw-v6"></a> [v6 当時の記録](README_history_2026-12-21.md#resume-pw-v6)

<a id="resume-pw-v13"></a> [v13 当時の記録](README_history_2026-12-21.md#resume-pw-v13)

<a id="resume-pw-v12"></a> [v12 当時の記録](README_history_2026-12-21.md#resume-pw-v12)

<a id="resume-pw-v11"></a> [v11 当時の記録](README_history_2026-12-21.md#resume-pw-v11)

<a id="resume-pw-v9"></a> [v9 当時の記録](README_history_2026-12-21.md#resume-pw-v9)

<a id="resume-pw-v8"></a> [v8 当時の記録](README_history_2026-12-21.md#resume-pw-v8)

<a id="resume-after-v7-integration"></a> [v7 後の原稿統合 当時の記録](README_history_2026-12-21.md#resume-after-v7-integration)

<a id="resume-pw-v7"></a> [v7 当時の記録](README_history_2026-12-21.md#resume-pw-v7)
