# pw-dev-v11 の再開の手引き（run `pw-v11-20261219a`）

作業が中断した時に、どこまで終わったかを確かめて再開するための記録。状態の正本は [progress.json](progress.json)（作業単位ごとの状態・実装の版・入力・出力・再開コマンド・所要時間）。結果は[結果書](../../results_v11_2026-12-20.md)。

## 状態の確かめ方

```bash
cd python-backend
export PLAZA_API_DISABLED=1
python analysis/spatial_step2_pw_v11.py progress
```

- `done` で「版 同」の単位は、今のコード（`consensus_w11` のハッシュ）で完了している。
- `running`・`failed`、または「版 違」の単位は、その行の再開コマンドを実行する。`--reuse` を付けると、条件ごとの出力のうち今のコードで作ったものだけを再利用する。
- `consensus_w11` のファイルを変えると、全単位が「版 違」になる。その時は下の順で全て実行し直す。

## 実行の順序と依存

| 順 | 単位 | コマンド | 依存 | 時間 |
|---|---|---|---|---|
| 0 | 候補集合の作り直し（作業用の場所が空の時だけ） | `python analysis/spatial_step2_pw_v9.py gensets`、`python analysis/spatial_step2_pw_v10.py r2b --reuse` | — | 約 2 分＋数分 |
| 1 | U3 P002 の既存候補 | `python analysis/spatial_step2_pw_v11.py u3_p002 --reuse` | 0 | 約 4.5 分 |
| 2 | U4 候補の拡張 | `python analysis/spatial_step2_pw_v11.py u4_expand --reuse` | 1 | 約 5 分 |
| 3 | U1 公開環境 | `python analysis/spatial_step2_pw_v11.py u1_env --reuse` | 1 | 約 9 分 |
| 4 | U2 記録 | `python analysis/spatial_step2_pw_v11_checks.py u2_records` | 1 | 約 20 秒 |
| 5 | U5 芝生と通路 | `python analysis/spatial_step2_pw_v11_checks.py u5_lawn --reuse` | 1 | 約 4 分 |
| 6 | U6 重み | `python analysis/spatial_step2_pw_v11_checks.py u6_weights` | 0 | 約 80 秒 |
| 7 | U7 統合 | `python analysis/spatial_step2_pw_v11_checks.py u7_integ` | — | 約 3 分 |
| 8 | 図と表 | `python analysis/spatial_step2_pw_v11_report.py` | 1〜6 | 約 40 秒 |
| 9 | U10 | `python analysis/spatial_step2_pw_v11_checks.py u10` | 1〜7 | 数秒 |
| 10 | 単体テスト | `python -m unittest tests.test_spatial_step2_pw_w11` | 1〜9（保存した要約の照合） | 数秒 |
| 11 | 終了時の照合 | `python analysis/spatial_step2_pw_v11_checks.py manifest` | 全て | 約 10 秒 |

## 証拠の置き場

- リポジトリ（恒久）: [条件書・依頼・開始時の記録・事後追加](../../protocol/)、この run の出力（条件ごとの結果、判定の表、要約）、[図と表](../../report/)、[検証の記録](verification/)。
- 作業用の場所（一時領域。環境変数 `PW_V11_CANDS`、`PW_V10_CANDS` など）: 候補集合の本体だけ。件数・集合ハッシュ・生成の記録は出力に残してあり、上の順 0〜3 で作り直せる。

## 完了時の状態（2026-12-20 01:10 頃）

全作業単位が最終のコードで完了。残作業は結果書 §12.3（判断・統合仕様の固定・物体の追加・別の場面での確認・確認用の条件の固定・承認・反応の観測）。新規の研究 API は 0 回。コミットはしていない。
