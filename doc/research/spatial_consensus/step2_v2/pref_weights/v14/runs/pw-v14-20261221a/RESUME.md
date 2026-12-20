# pw-dev-v14 の再開の手引き（run `pw-v14-20261221a`）

作業が中断した時に、どこまで終わったかを確かめて再開するための記録。状態の正本は [progress.json](progress.json)（作業単位ごとの状態・版の鍵・変更ファイル・コマンド・出力・判定できたこと・未確認事項・再開位置・引継ぎ）。結果は[方法・結果書](../../results_v14_2026-12-21.md)、条件は[条件書](../../protocol/prereg_v14.json)（実装と計算の前に保存）、保存後の変更は[事後追加](../../protocol/posthoc_additions_v14.json)、依頼は[依頼の写し](../../protocol/request_pw_v14_2026-12-21.md)。

## 状態の確かめ方

```bash
cd python-backend
export PLAZA_API_DISABLED=1
/opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v14.py progress
```

- `done` で版の鍵が今と同じ単位は、今のコードで完了している。違う単位は、完了後にコードを変えたので、その単位のコマンドで作り直す。
- `running` のまま残った単位は実行中に止まったもの。`running.pid` のプロセスがなければ、その単位のコマンドを最初から実行する。
- 確定した出力は上書きしない。作り直して内容が変わると `*.rerunN.json` に保存される。番号の最も大きいものが最新。
- 統合実行処理（V14-7）は、対話ごとの状態（`runner/states/`）と一時台帳（`runner/ledgers/`）から途中で再開する。終わった対話は作り直さない（作り直す時は `runner/` を別名に移してから実行する）。

## 実行の順序と依存（`python-backend/` で。全て `PLAZA_API_DISABLED=1`）

| 順 | 単位 | コマンド | 依存 | 時間の目安 |
|---|---|---|---|---|
| 0 | 開始時の記録・依頼の写し・条件書 | （保存済み。再実行しても上書きしない） | — | — |
| 1 | V14-1 独立評価の修正・v13 H2-7 の再評価 | `python analysis/spatial_step2_pw_v14.py k1_eval` | 0 | 数分 |
| 2 | V14-1b 支援側の評価器と参照測定（C7） | `python analysis/spatial_step2_pw_v14.py k1_support` | 1 | 数分 |
| 3 | V14-2 重点の独立判定と分母 | `python analysis/spatial_step2_pw_v14.py k2_focus` | 1 | 数秒 |
| 4 | V14-3 意味・取得経路・達成条件 | `python analysis/spatial_step2_pw_v14_b.py k3_meaning` | 0 | 数分 |
| 5 | V14-4 I′ 新版と重み更新（模擬応答） | `python analysis/spatial_step2_pw_v14_b.py k4_iprime --procs 3` | 4 | 約 40 分（3 プロセス） |
| 6 | V14-5 重み・尺度・未達数・選択の診断 | `python analysis/spatial_step2_pw_v14_b.py k5_scale` | 1 | 数分 |
| 7 | V14-6 編集の検証・適用・配置図 | `python analysis/spatial_step2_pw_v14_b.py k6_apply --procs 4` | 0 | 約 30 分（H2-2 の 35 対話） |
| 8 | V14-7 統合実行処理（無送信） | `python analysis/spatial_step2_pw_v14_c.py k7_runner --procs 4` | 4・7 | 約 35〜40 分（4 プロセス。支援処理は負荷の下で 1 巡 65〜110 秒） |
| 9 | V14-8 U10・偽通信・保存再開 | `python analysis/spatial_step2_pw_v14_c.py k8_fake` | 8 | 数分（子プロセスの中断を含む） |
| 10 | V14-9 呼び出し数・費用・時間 | `python analysis/spatial_step2_pw_v14_c.py k9_estimate` | 8 | 数分 |
| 11 | 単体テストと回帰 | `python -m unittest tests.test_spatial_step2_pw_w14`、回帰に `tests.test_spatial_step2_pw_w13`・`w13h2`・`w12`・`w11`・`w10` | 1〜10 | 数分 |
| 12 | U10・終了時の照合 | `python analysis/spatial_step2_pw_v14_c.py u10`、`python analysis/spatial_step2_pw_v14_c.py manifest`、`python analysis/spatial_step2_pw_v14_gen.py` | 全て | 数十秒 |

## 証拠の置き場

- リポジトリ（恒久）: [protocol/](../../protocol/)（依頼の写し・開始時の記録・条件書・事後追加）、この run の単位ごとのフォルダ（`evaluator_only/`・`meaning/`・`iprime/`・`scale/`・`apply/`・`runner/`・`fakecomm/`・`estimate/`・`verification/`）、[manifest.json](manifest.json)。
- 評価側の保存物は `evaluator_only/` に分ける（支援入力に使わない）。`runner/`・`fakecomm/` の状態・台帳・画像には評価側の識別値を入れない（V14-8 で検査）。
- 模擬の一時台帳は run の中の jsonl。既存の研究 API 台帳（`python-backend/data/api_ledger.jsonl`）には書かない。
