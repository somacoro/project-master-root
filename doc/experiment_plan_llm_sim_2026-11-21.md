# 人を必要としない比較実験の計画と記録（2026-11-21 開始）

前段: experiment_plan_2026-11-21.md（段階1〜6）。本書は数理的模擬利用者とペルソナLLM利用者による比較の段階記録（再開点）。
共通範囲: 2特徴（partial-shade-central-v1）・移動のみ。主方式 explicit_retained_delta、案A（explicit_net_delta）は追加分析。新しい学習方式は追加しない。問いAの反復方式は未実装（A全体は未検証）。

## 段階1: 実API設定と実行計画（完了）

### 3役割の実装状況と設定箇所
| 役割 | 実装 | 設定 | 備考 |
|---|---|---|---|
| 発話解釈（interpreter） | `llm_interpreter.py`（出力検証後に共通の量的規則・幾何・状態管理） | `config.roles.interpreter`、有効化は `api_profiles` | 段階2でプロンプト・スキーマを拡張 |
| 履歴候補選択（history_selector） | `selectors.py` HistoryLLMSelector | `config.roles.history_selector` | 段階3で比較ランナーへ接続 |
| ペルソナ利用者（persona_user） | 段階5で実装 | `config.roles.persona_user` | 編集側と別の履歴・役割 |

- 共通クライアント `llm_client.py`: 3役割すべてが同じ費用台帳（`python-backend/data/api_ledger.jsonl`、git管理外、ファイルロックでプロセス間共有）を通る。各呼び出しの usage（入力・出力・推論・キャッシュトークン）、推定費用、役割、フェーズ、run_id、遅延、成否を記録。キーと認証ヘッダは記録しない。
- 認証: `load_dotenv(override=True)`（python-dotenv）で既存の `~/.env` を読み、`os.environ["OPENAI_API_KEY"]` を使う。実API経路はすべて `llm_client.load_env()` を通る。python-dotenv が無い環境では実APIを使わず失敗する（黙って他の方法にしない）。実行環境は conda env `master-moc`（Python 3.10.20、python-dotenv・openai あり）。基底の Python 3.13 では偽transportのテストのみ。両環境でテスト全件成功を確認。
- モデル（利用者指定）: 接続・応答形式の確認 `gpt-6-luna`、本評価 `gpt-6.2-sol`。プロファイル `connectivity_luna` / `connectivity_sol` / `evaluation_sol`（`config.api_profiles`）で3役割のモデルを一括設定。既定設定は無効（モック）。
- 生成設定（全役割・全条件で共通）: `reasoning_effort=low`、`response_format=json_object`、`max_completion_tokens` 2000（解釈・選択）/ 2500（ペルソナ）。`temperature` は送らない（実APIで 0 は拒否され、既定値1のみ。**生成は非決定的**）。

### 費用管理（利用者指定: 合算8ドル上限、動作確認はまず1ドル以内）
- `config.api`: `budget_usd_total=8.0`、`phase_caps_usd.connectivity=1.0`、`max_calls_total=4000`、`max_output_tokens_total=700000`。
- 単価（公式 https://developers.openai.com/api/docs/pricing と各モデルページ、2026-11-21 確認、Standard・短文脈≤272K、1Mトークンあたり）: gpt-6-luna 入力 $0.10・出力 $0.50、gpt-6.2-sol 入力 $2.00・出力 $10.00。推論トークンを出力として計上するかは公式に明記がないため、completion_tokens 全体を出力単価で計上（保守的）。キャッシュ割引は考慮しない。
- 呼び出し前判定: 推定入力トークン（UTF-8バイト/2.5＋余裕）×入力単価＋`max_completion_tokens`×出力単価 の最悪値を、使用済みに足して総予算・フェーズ上限・回数・出力トークン上限を超えるなら呼ばない。**推定費用は概算であり、請求額の保証ではない**（実際の請求は OpenAI の管理画面で確認が必要）。
- 回数上限は費用上限の保証として扱わない（費用・回数・出力トークンの3つを別々に判定）。

### パラメータ確認（実API、connectivity フェーズ）
| 確認 | gpt-6-luna | gpt-6.2-sol |
|---|---|---|
| JSON モード＋max_completion_tokens＋reasoning_effort=low | 成功（妥当なJSON、推論トークン0） | 成功（同） |
| temperature=0 | HTTP 400（既定値1のみ） | HTTP 400（同） |
| 費用（3回） | $0.000026 | $0.000516 |
記録: doc/research/api_probe_connectivity_luna.json、api_probe_connectivity_sol.json。累計 $0.00054（connectivity）。

### テスト
- `tests/test_llm_client.py` 8件（呼び出し前の拒否、フェーズ上限の役割合算、回数・出力上限、usage と費用、エラー記録、再起動をまたぐ台帳、未登録単価の拒否、既定設定はモデル無し）。テストは環境変数 `PLAZA_API_LEDGER` で一時台帳を使い、実台帳を汚さない。
- 全体: 118 件成功（基底 3.13）。

## 段階2: 実LLMによる発話解釈（完了。Unity からの接続確認は段階3の後にまとめて実施）
- 役割分担: 実LLM（`interp-prompt-v2`）は意味解釈だけ。構造化出力の検証（未知の特徴・発話に無い根拠spanの破棄・存在しないID）、量的対応規則（「少し」等）、幾何検査、状態管理、学習計算は共通処理（ルール解釈器と同じ組み立て規則を使う）。これは「LLMを使わずルールだけで解釈すること」とは別で、LLM の出力が検証に失敗した場合は再試行後に provider_error として失敗させ、ルール解釈へ切り替えない。
- 拡張したスキーマ: retreat / clear_center / relocate、preview（直前提案の操作・対象・参照物＝現在の指示の文脈）、preview_correction（too_close / too_far / more_approach / more_retreat / more_direction）、withdraw、temporary_purpose（今回だけの目的。好みとして記録しない。学習からの除外規則は未決）、unhandled（未対応の内容を列挙し、理解したことにしない）。
- 発話解釈器は全比較条件で共通。LLM 解釈器に渡すのは現在の発話・選択・配置・直前提案（現在の指示の文脈）だけで、過去の対話履歴や好みは渡さない（過去の好みは解釈を通じて好み利用なし条件へ入らない）。
- 共通処理のバグ修正（Luna の dev 実行で発見）: LLM が edit=null と preview_correction だけを返した場合に、訂正を捨てて failed にしていた。検証順序を修正し、偽transportの回帰テストを追加。LLM の出力自体は正しかった。

### 人手期待ラベルとの比較（doc/research/interp_gold_v1.json、実行前に作成、dev 11 / test 22）
| 実行 | 解釈器 | 分割 | 正解 | 費用 |
|---|---|---|---|---|
| interp-rule-all | ルール（mock-rule-v4） | 全33 | 28/33（g03, g05, g07, r04, p04 を誤り） | 0 |
| interp-luna-dev-1 | gpt-6-luna（connectivity） | dev | 8/11（上記の共通処理バグ） | $0.0019 |
| interp-luna-dev-2 | gpt-6-luna（修正後） | dev | 11/11 | $0.0019 |
| interp-sol-dev-1 | gpt-6.2-sol（connectivity） | dev | 11/11 | $0.036 |
| **interp-sol-test-final** | **gpt-6.2-sol（evaluation、設定固定後に1回）** | **test** | **20/22** | **$0.073** |
- Sol の test での誤り: 「木のそばに座りたい」「真ん中は空けておきたい」を、好みではなく編集要求の可能性ありと解釈し、根拠を uncertain＋対象の確認質問にした（期待は general の好み）。解釈として不合理ではないが、期待ラベルとは異なる。uncertain 根拠は episode 内に限定される。
- それ以外のカテゴリ（今回配置への評価、対象・局所移動、近づける／離す／中央を空ける、プレビュー訂正・撤回、一時的目的と好み変更、好みと訂正の混合、未対応）は test で全問正解。「木の近くは好きだが、この案は近すぎる」は dev・test とも好み +1（general）＋直前提案への too_close 訂正として解釈。
- ルール解釈器の 28/33 は、ルールが gold の多くと同じ表現を元に作られているため、LLM との公平な比較ではない。
- 設定の固定: 解釈器は `interp-prompt-v2`・reasoning_effort=low・JSON モードで固定（Sol dev 確認後、test 実行前）。temperature は既定値1のみのため非決定的。
- 結果: doc/research/interp_eval/<run_id>/（results.csv・summary.json）。

### 段階2の追記: Unity 入力からの接続確認と共通処理の修正
- Unity PlayMode `PlazaLLMConnectivityTest`（`PLAZA_EXPECT_LLM=1`、サーバ `run_server.py --api-profile connectivity_luna`）: 1回目は失敗。Luna が polarity を文字列 "1" で返し、共通の検証が数値以外を捨てていた（プロンプトのスキーマ例も文字列表記だった）。検証で "1"/"-1" を数値へ変換し、スキーマ例を数値に修正、回帰テスト追加。再実行で成功（利用者モードではない研究者経路で、好み記録→曖昧要求→履歴LLMの提案→撤回）。
- 段階3でもう1件の共通処理の修正: 参照物のない提案（行き先指定なしの移動）への「もう少し木の近くに」で、LLM が示した参照物を使わず確認になっていた（ペルソナ対話の接続確認で発見）。
- **注意**: 上記2件の修正は interp-sol-test-final（20/22）の実行後に行った。gold の項目にこの2つの場合は含まれていないため test の結果はその項目について有効だが、共通処理の版は変わっている。

## 段階3: 履歴LLMを比較ランナーへ接続（完了）
- `analysis/b_llm_comparison.py`（新しい run として保存、既存の b_comparison は不変）。実際の HistoryLLMSelector を接続し、共通候補集合（candidate_set_id で確認）から 好み利用なし／履歴LLM／明示的選好状態（主・案A）／参照 が選ぶ。
- 候補選択の切り分け（structured トラック）: 好み表明は人手ラベルの構造化根拠（`structured_evidence`）、編集は構造化指示。発話文は観察可能な履歴として残る（履歴LLMは発話文を見る、明示的選好状態はラベルを使う）。自然言語経路（nl トラック）は実LLM解釈器で同じ台本を解釈し、別に集計。
- 構造化指示の拡張: retreat / clear_center / small / relative_to_preview。
- 失敗系（不正ID・API失敗・タイムアウト・上限・予算超過）は偽transportのテスト済み（tests/test_stage3_selection.py ほか）。実APIでは失敗 0。
- 少数の実API確認: conn-sol-hist-measure（L1 の2試行、$0.017）。

## 段階4: 数理的模擬利用者による3条件比較（完了）
事前登録: research/b_llm_comparison_prereg_2026-11-21.md。結果: experiments/b_llm_comparison/<run>/（fixed_input.csv、steps.csv、summary.json、report.json、gap_by_scenario.svg、meta.json）。再実行: `python3 analysis/b_llm_report.py --run <run>`（集計のみ）。

| run | 内容 | 費用 |
|---|---|---|
| eval-structured-tuning-L1 | 調整用 L1、16試行、履歴LLM R=1 | $0.136 |
| eval-structured-evaluation | 評価用 L2〜L5、64試行、履歴LLM R=2（2回の選択一致 60/64） | $1.095 |
| eval-nl-evaluation | 評価用、自然言語経路（Sol 解釈）、20試行 | $0.426 |
| dryrun-mock-tuning | モック履歴（評価対象外。経路確認） | 0 |

### 事前登録の判定（評価用・structured・S_rel・profile≠none、n=12、試行単位）
| 条件対 | 平均 gap | 勝/分/負 | 「改善」の基準 |
|---|---|---|---|
| 明示的選好状態 vs 好み利用なし | 0.120 vs 0.197 | 5/7/0 | **満たす** |
| 履歴LLM vs 好み利用なし | 0.004 vs 0.197 | 8/1/3 | 満たさない（負け 3/12=25%） |
| 履歴LLM vs 明示的選好状態 | 0.004 vs 0.120 | 8/1/3 | 満たさない（負け 25%） |
| 案A vs 主方式 | 同値 | 0/12/0 | — |
- 自然言語経路（nl）でも S_rel は同じ値（0.197 / 0.004 / 0.120）。解釈の失敗はなかった（L2 の近づけるは実行不能）。
- シナリオ別の平均 gap（評価用・structured）: S_only（好みのみ）好み利用なし 0.178・履歴LLM 0.004・明示 0.178、S_side 0.173・0.003・0.173、S_temp 0.210・0.007・明示 0.100・案A 0.153、S_change 0.001・0.004・0.001、S_corr 0.416・0.109・0.311、profile none 0・0.001・0。
- 履歴LLMが負けた3試行はすべて avoid_shade: 「木から離れて座る方が好き」を「木からの距離を最大化」と解釈し 4〜7m 動かしたが、木陰近接度は遠方で既にほぼ0のため改善がなく、変更コストだけ増えた（gap 0.011〜0.025）。
- **解釈上の注意（重要）**: 履歴LLMには候補の特徴値（木陰近接度・中央余白度）を候補情報として渡しており、評価用効用は同じ特徴値の線形和である。明示的な好みの発話が履歴にあれば、履歴LLMは評価指標をほぼ直接最適化できる設計で、この比較は履歴LLMに有利に働きうる。一方、明示的選好状態は関連編集の採用で得た Δf に比例した小さな重み（例 0.08）しか持たず、好みのみの表明では学習しない。この差は「LLMの推論が優れる」ことだけでなく、両条件に与える情報と学習規則の設計の差を含む。

## 段階5: ペルソナLLM利用者（完了）
- `plaza_backend/persona.py`（PersonaAgent、build_observation、persona-prompt-v1）、`plaza_backend/persona_dialogue.py`（対話ループ）、`personas/personas_v1.json`（利用者役だけが読む）、`personas/personas_eval_v1.json`（評価専用 w*）。
- 観察: 構造化（現在の配置、提示中の案の変更内容・木までの距離の前後・中央領域か、中立の提案説明、システムメッセージ、ターン）。**画像なし（image=false を毎回記録）**。観察生成は関数として分離。
- 応答: say / revise / accept / reject / finish、発話、クリック相当の選択、評価した提案ID、非公開理由。提示中の案以外への採否・存在しない物体・空発話は検証で弾き、形式エラーとして再試行（最大1回）。
- 分離: 編集側へは発話・選択・採否のみ。利用者役へは条件名・重み・根拠判定・特徴ID・研究者用メッセージを見せない（好みの記録は「承知しました。」等の中立メッセージ）。非公開理由は評価用 transcripts のみ。
- 停止: 最大ターン、連続失敗3、finish、予算（BudgetExceeded）。
- テスト: tests/test_persona.py 7件（分離と漏洩防止の双方向、提案IDの検証と再試行、提示なしの採否、連続失敗、最大ターン、予算停止、未提示候補を見せない）。
- 接続確認: Luna 2回（1回目で共通処理の不具合＝参照物のない提案への訂正を発見・修正）、Sol 1回（1対話 $0.048〜0.108）。

## 段階6: ペルソナ対話による比較（完了、1セル1試行）
結果: experiments/persona_dialogue/README.md。45/45 対話完了、API 失敗 0、推定 $3.27。
- 事前登録の基準で「改善」: 履歴LLM vs 好み利用なし（7/7/1）、履歴LLM vs 明示的選好状態（7/7/1）。明示的選好状態 vs 好み利用なしは満たさない（1/12/2）。
- 明示的選好状態は15対話中14で重み0（自然な対話では、独立した一般的好みの発話→関連編集の採用、という学習の前提が成り立ちにくかった）。
- 代表的失敗: 直前提案基準の訂正が確定配置より悪化する場合がある（規則の帰結。修正案は未実装）。
- 予算: 残り（8ドル上限まで）約 $2.65 で、追加の独立試行（1反復 ≈ $3.3〜3.8）は実行できない。各セル3試行で比較するには追加で約 $7〜8 が必要。

## 段階7: 結果・再現手順（完了）
- 再現手順: unity_reproduction_2026-11-21.md。再実行コマンドは各 README / meta.json。
- 予備実験資料: pilot/README.md を更新（指定された好みを伝える課題と、参加者本人の好みを扱う課題を区別。後者は未準備）。

## 費用の最終集計（推定、公式単価による概算）
合計 $5.35（1,117 呼び出し、出力 113,453 トークン）。connectivity $0.35（1ドル以内）、evaluation $5.00。モデル別 gpt-6-luna $0.04、gpt-6.2-sol $5.30。役割別 解釈 $1.27、履歴選択 $1.77、ペルソナ $2.32。エラー記録2件（temperature=0 の確認で想定どおりの拒否）。実際の請求額は OpenAI の管理画面で確認が必要。

## 2026-11-25 追記: 選好状態の形成の切り分け（APIなし）
記録の永続化、指標の分離、段階分析、訂正・学習接続 v2、一時的要求の除外、比較用方式 explicit_direct_state、固定シナリオ。結果と前回報告の訂正は [research/state_formation/README.md](research/state_formation/README.md)、次の計画と費用案は [research/eval_v2/plan_2026-11-25.md](research/eval_v2/plan_2026-11-25.md)。段階6の「14/15 対話で重み0」は 1e-3 以上で数えると正しいが、原因の説明は訂正した。
