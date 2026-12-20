# pw-dev-v12 の再開の手引き（run `pw-v12-20261220a`）

作業が中断した時に、どこまで終わったかを確かめて再開するための記録。状態の正本は [progress.json](progress.json)（作業単位ごとの状態・段階・実装の版・入力・出力・再開コマンド・所要時間・履歴）。結果は[結果書](../../results_v12_2026-12-20.md)、条件は[条件書](../../protocol/prereg_v12.json)、保存後の変更は[事後追加](../../protocol/posthoc_additions_v12.json)。

## 状態の確かめ方

```bash
cd python-backend
export PLAZA_API_DISABLED=1
python analysis/spatial_step2_pw_v12.py progress
```

- `done` の単位は、その行の `version_key`（`consensus_w12`・依存の `consensus_w11`・`consensus_w10`・分析コード・条件書のハッシュ）で完了している。
- `running`・`failed` の単位、または今のコードと版の鍵が違う単位は、その行の再開コマンドを実行する。
- W4 の判定表（`composite/w4_flags.json`）は、版の鍵・候補集合のハッシュ・評価定義のハッシュが全て一致する時だけ再利用する。一つでも違えば計算し直す（集合ハッシュだけでは再利用しない）。

## 実行の順序と依存

| 順 | 単位 | コマンド | 依存 | 時間（最終の通し） |
|---|---|---|---|---|
| 0 | 候補集合の作り直し（作業用の場所が空の時だけ） | `python analysis/spatial_step2_pw_v9.py gensets`、`python analysis/spatial_step2_pw_v10.py r2b --reuse`、`python analysis/spatial_step2_pw_v11.py u4_expand --reuse` | — | 数分〜10 分 |
| 1 | W1 v11 の限定再照合 | `python analysis/spatial_step2_pw_v12.py w1_recheck` | 0 | 約 2.3 分 |
| 2 | W3 編集権限 | `python analysis/spatial_step2_pw_v12.py w3_perm` | 0 | 約 30 秒（複合編集の作り直しを含む時は約 1 分） |
| 3 | W4 複合編集 | `python analysis/spatial_step2_pw_v12.py w4_comp --procs 4` | 2 | 判定表を再利用すると約 1 分。計算し直すと約 20 分（4 プロセス） |
| 4 | W2 記録 | `python analysis/spatial_step2_pw_v12_checks.py w2_records` | 0 | 約 9 分 |
| 5 | W5 新しい物体・地表 | `python analysis/spatial_step2_pw_v12_checks.py w5_objects --procs 4` | — | 約 3 分 |
| 6 | W6 発話と重み | `python analysis/spatial_step2_pw_v12_checks.py w6_weights` | — | 数十秒 |
| 7 | W7 未達数と効用 | `python analysis/spatial_step2_pw_v12_checks.py w7_unmet` | 0 | 約 8 分 |
| 8 | W8 FH | `python analysis/spatial_step2_pw_v12_fh.py w8_fh` | — | 数秒 |
| 9 | W9 統合確認 | `python analysis/spatial_step2_pw_v12_checks.py w9_integ` | 0 | 約 16 分 |
| 10 | W10 計算量 | `python analysis/spatial_step2_pw_v12_checks.py w10_compute` | 3 | 約 5 分 |
| 11 | 図と表 | `python analysis/spatial_step2_pw_v12_report.py` | 1〜7 | 約 1 分 |
| 12 | U10 | `python analysis/spatial_step2_pw_v12_checks.py u10` | 1〜10 | 数秒 |
| 13 | 単体テスト | `python -m unittest tests.test_spatial_step2_pw_w12`（回帰に `tests.test_spatial_step2_pw_w11`） | 1〜12（保存した要約の照合） | 数十秒 |
| 14 | 終了時の照合 | `python analysis/spatial_step2_pw_v12_checks.py manifest` | 全て | 約 10 秒 |

全体を通すには、上の 1〜13 を順に実行する（最終の通しの記録は [verification/final_rerun.log](verification/final_rerun.log)。U10 の検査を直した後に、同じ分析ファイルを使う単位を計算し直した記録は [verification/final_rerun2.log](verification/final_rerun2.log)）。W9 は約 16 分、W10 は約 5 分かかる。

## 証拠の置き場

- リポジトリ（恒久）: [依頼の写し・条件書・開始時の記録・事後追加](../../protocol/)、この run の出力（作業単位ごとのフォルダ）、[図と表](../../report/)、[検証の記録](verification/)。
- 評価側だけの出力: `evaluator_only/`（W9 の独立評価。支援側の処理は読まない）。
- 作業用の場所（一時領域。環境変数 `PW_V12_CANDS` など）: 候補集合の本体だけ。件数・集合ハッシュ・生成の記録は出力に残してあり、上の順 0・2 で作り直せる。
- 置き換えた出力: `composite/superseded_id_collision/`（候補 ID の重なりを直す前の出力。PA-3）、`records/w2_validity_first_run.json`（PA-1 の前）、`objects/w5_first_run.json`・`w5_second_run.json`（PA-4〜7 の前）、`weights/w6_first_run.json`（PA-2 の前）。どれも消していない。

## 注意

- 旧版の再現コマンド（v9〜v11）には既存の run を書き直す処理がある。v12 の処理は旧版の run・manifest に書き込まない（旧版の出力は読み出しだけ）。旧版のコマンドを直接実行する時は、作業用の出力先を指定する。
- 出力先に `env/` という名前のフォルダを使わない（`.gitignore` で隠れる）。
- 新規の研究 API・実LLM は使わない。全てのコマンドで `PLAZA_API_DISABLED=1` を設定する。

## 完了時の状態（2026-12-20 09:30 頃）

- 全 11 単位が `done`（今のコードの版の鍵）。最終の通しは [final_rerun.log](verification/final_rerun.log)、U10 の検査の修正（PA-10）後の再計算は [final_rerun2.log](verification/final_rerun2.log)。
- 単体テスト: v12 の 23 件、回帰の v11 の 32 件・v10 の 105 件が成功（[unittest.log](verification/unittest.log)）。
- 終了時の照合: [manifest.json](manifest.json)（旧コード・保存物・台帳は不変、v12 のファイルは隠れていない、`composite/w4_flags.json` は約 30 MB）。
- 残作業: なし（v12 の範囲）。次の着手点は [研究計画の完了記録](../../../../../research_plan.md#pw-v12-done)。

