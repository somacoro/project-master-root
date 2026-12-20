# pw-dev-v13 の再開の手引き（run `pw-v13-20261220a`、前半・後半で共通）

作業が中断した時に、どこまで終わったかを確かめて再開するための記録。状態の正本は [progress.json](progress.json)（作業単位ごとの状態・版の鍵・変更ファイル・コマンド・出力・判定できたこと・未確認事項・再開位置・後半への引継ぎ）。結果は[方法・結果書](../../results_v13_2026-12-20.md)、条件は[条件書（前半）](../../protocol/prereg_v13_first_half.json)、保存後の変更は[事後追加](../../protocol/posthoc_additions_v13.json)。

## 状態の確かめ方

```bash
cd python-backend
export PLAZA_API_DISABLED=1
python analysis/spatial_step2_pw_v13.py progress
```

- `done` で「実装の版 同」の単位は、今のコードで完了している。「違」の単位は、完了後に `consensus_w13` を変えたので、その行のコマンドで作り直す。
- `running` のまま残っている単位は、実行中に止まったもの。`running.pid` のプロセスがなければ、その単位のコマンドを最初から実行する（途中の出力は使わない）。
- `failed` の単位は `error` を見て、その単位のコマンドを実行し直す。
- 確定した出力は上書きしない。作り直して内容が変わると `*.rerunN.json` に保存される（時間と版の鍵だけの違いは同じ内容として扱う）。番号の最も大きいものが最新。

## 実行の順序と依存（前半）

| 順 | 単位 | コマンド（`python-backend/` で） | 依存 | 時間の目安 |
|---|---|---|---|---|
| 0 | 依頼の写し・開始時の記録・条件書 | （保存済み。再実行しても上書きしない） | — | — |
| 1 | H1-B 共通定義・権限・ID | `python analysis/spatial_step2_pw_v13.py b_registry` | 0 | 約 70 秒 |
| 2 | H1-C 中央への到達と通過 | `python analysis/spatial_step2_pw_v13.py c_routes` | 1 | 数秒 |
| 3 | H1-D 木 | `python analysis/spatial_step2_pw_v13.py d_trees` | 1 | 数秒 |
| 4 | H1-E 芝生と舗装 | `python analysis/spatial_step2_pw_v13.py e_lawn_paving` | 2 | 約 1 分 |
| 5 | H1-F 屋根 | `python analysis/spatial_step2_pw_v13_objects.py f_roof --procs 6` | 1 | 約 1 分（6 プロセス） |
| 6 | H1-G ステージ | `python analysis/spatial_step2_pw_v13_objects.py g_stage` | 1 | 数秒 |
| 7 | H1-H 設置可能空間 | `python analysis/spatial_step2_pw_v13_objects.py h_setup` | 1 | 数秒 |
| 8 | H1-I 候補生成と計算量 | `python analysis/spatial_step2_pw_v13_objects.py i_compute --procs 6` | 5・6 | 約 4.5 分。最大で約 5 GB のメモリを使う |
| 9 | H1-J 屋根と交流の場 | `python analysis/spatial_step2_pw_v13_objects.py j_roof_social` | 5 | 約 30 秒 |
| 10 | 単体テスト（新規と回帰） | `python -m unittest tests.test_spatial_step2_pw_w13`、回帰に `tests.test_spatial_step2_pw_w12`・`tests.test_spatial_step2_pw_w11` | 1〜9 | 約 1 分＋回帰 |
| 11 | U10 | `python analysis/spatial_step2_pw_v13_objects.py u10` | 1〜10 | 数秒 |
| 12 | 終了時の照合 | `python analysis/spatial_step2_pw_v13_objects.py manifest` | 全て | 約 10 秒 |

作業単位は並べて実行できる（進捗の記録はロックで排他）。H1-I は時間を測るので、他の単位と並べない方がよい。

## 証拠の置き場

- リポジトリ（恒久）: [依頼の写し・開始時の記録・条件書・事後追加](../../protocol/)、この run の出力（単位ごとのフォルダ `registry/`・`routes/`・`trees/`・`lawn_paving/`・`roof/`・`stage/`・`setup/`・`compute/`・`roof_social/`・`verification/`）、[manifest.json](manifest.json)。
- 一時領域には何も置いていない。候補集合の本体は保存していない（件数・集合ハッシュ・除外の内訳を出力に残した。コマンドで作り直せる）。
- 直す前の出力: `registry/b_registry_permissions.json`（PA-4）、`compute/i_generation_compute.json`（PA-9）。直した後は同じ名前の `*.rerun1.json`。

## 注意

- 新規の研究 API・実LLM は使わない。全てのコマンドで `PLAZA_API_DISABLED=1` を設定する（分析スクリプトも起動時に設定する）。
- v12 以前のコード・run・条件書・台帳には書き込まない。旧版のスクリプトは `spatial_step2_pw_v6_r2.env()`（R2 の公開環境）を読むだけ。
- 出力先に `env/` という名前のフォルダを使わない（`.gitignore` で隠れる）。
- コミット・プッシュはしていない。

## 実行の順序と依存（後半）

| 順 | 単位 | コマンド（`python-backend/` で） | 依存 | 時間の目安 |
|---|---|---|---|---|
| 0 | 後半の依頼の写し・開始時の記録・条件書 | （保存済み。再実行しても上書きしない） | — | — |
| 1 | H2-1 v12 の訂正・留保の読み直し | `python analysis/spatial_step2_pw_v13_h2.py h1_regress` | 0 | 数秒 |
| 2 | H2-2 新旧の項目の比較証拠と重み | `python analysis/spatial_step2_pw_v13_h2.py h2_weights --procs 7` | 0 | 約 7 分（40 対話） |
| 3 | H2-3 否定・十分性・撤回・C1b | `python analysis/spatial_step2_pw_v13_h2.py h3_meaning` | 2 | 約 3 分 |
| 4 | H2-4 利用不可・未対応 | `python analysis/spatial_step2_pw_v13_h2.py h4_unsupp` | 3 | 約 1 分 |
| 5 | H2-5 FH の終了判定 | `python analysis/spatial_step2_pw_v13_h2b.py h5_fh` | 0 | 数十秒 |
| 6 | H2-6 偽通信・保存と再開 | `python analysis/spatial_step2_pw_v13_h2b.py h6_fake` | 5 | 数秒 |
| 7 | H2-7 統制比較と独立評価 | `python analysis/spatial_step2_pw_v13_h2b.py h7_compare --procs 3` | 2・5 | 約 5 分 |
| 8 | H2-8 診断 | `python analysis/spatial_step2_pw_v13_h2b.py h8_diag` | 7 | 約 3 分 |
| 9 | H2-10 見積もり | `python analysis/spatial_step2_pw_v13_h2b.py h10_estimate` | 7 | 数十秒 |
| 10 | 図 | `python analysis/spatial_step2_pw_v13_h2b.py figures` | 1 | 数十秒 |
| 11 | 単体テスト（後半・前半・回帰） | `python -m unittest tests.test_spatial_step2_pw_w13h2`、`tests.test_spatial_step2_pw_w13`、回帰に `tests.test_spatial_step2_pw_w12`・`_w11`・`_w10` | 1〜10 | 数分 |
| 12 | U10 | `python analysis/spatial_step2_pw_v13_h2b.py u10` | 1〜11 | 数秒 |
| 13 | 終了時の照合 | `python analysis/spatial_step2_pw_v13_h2b.py manifest` | 全て | 約 10 秒 |

最終のコードで前半・後半の全単位を通すには [verification/final_pass_second_half.sh](verification/final_pass_second_half.sh) を実行する（約 35 分。記録は [final_rerun_second_half.log](verification/final_rerun_second_half.log)）。
後半の出力は `h2/` の下（単位ごとのフォルダ）、評価側の条件と結果は `evaluator_only/`、偽通信の一時台帳は `h2/fakecomm/*.jsonl`（実 API の台帳とは別）。

## 次の着手点（後半の後）

本比較にはまだ進めない（[方法・結果書§20.2](../../results_v13_2026-12-20.md#v13-h2-claims)）。次は、全文の規則の範囲の判断、本比較のランナーへの fh13・roles13 の接続と全役割の偽通信、未採用の規則と設定の判断、FH の入力の圧縮の検討、確認用の条件の固定。実LLM の実行と課金は承認の後に行う。

## 後半の着手位置（前半の保存点で書いたもの。後半は完了）


1. `python doc/research/spatial_consensus/step2_v2/pref_weights/v13/protocol/v13_protocol.py second_half`（リポジトリの直下で）で依頼の写しを足す。開始時の記録は前半のものを保持する。
2. 後半の条件書 `protocol/prereg_v13_second_half.json` を計算の前に保存する。
3. 接続点は[方法・結果書の引継ぎ](../../results_v13_2026-12-20.md#v13-handoff)と `registry13.HANDOFF`。最初に、対話処理（`consensus_w12/pipeline12.py` の候補の提供）へ `permissions13.enumerate13` と `measures13.Evaluator13` をつなぎ、提示済みの案から `IdLedger` を作り直す所から始める。
4. 前半で未採用のまま残した判断（屋根の規則と置き場、ステージの判定、設置可能空間の尺度、E13_ct と舗装の矩形の拡張を使うか）は、後半の比較条件を固定する前に決める。
