# pw-dev-v31 の再開

**2026-12-24 に全ての作業を終えた。再開は不要。** 2 対話の送信承認は使用済みで、下の実送信のコマンドを再び動かさない。結果は `results_v31_2026-12-24.md` の §9。以下は経過の記録で、「承認額は 0 米ドル」は準備の時点のものである。

更新 2026-12-24T19:47:59+09:00。作業ディレクトリは `python-backend/`。無送信の作業は `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python` で動かす。実送信は `analysis/spatial_step2_pw_v31_real.py` だけ（著者の承認の本文・承認記録・実行 ID・環境変数の全てが要る）。
停止の記録（`halt.json`）がある実行は、原因を確認するまで再開しない。v30 以前の保存物・承認・実行 ID は使わない。依頼は `protocol/request_pw_v31_2026-12-24.md`（準備と無送信確認まで。送信の承認額は 0 米ドル）、条件は `protocol/prereg_v31.json`、その後の変更は `protocol/posthoc_additions_v31.json`。

## 1_start 開始時の状態と依頼の写し — done

- 記録: 開始時の状態・依頼の写しを保存
- ファイル: protocol/start_state_pw_v31.json

## 2_prereg 教示・比較の範囲・判定・停止の固定 — done

- 記録: 教示・比較の範囲・判定・停止・移行の条件を固定
- ファイル: protocol/prereg_v31.json

## 3_impl 実験用の処理と固定作例 — done

- 記録: consensus_w31 と v31 の入口・分析。固定作例 15 件
- ファイル: python-backend/plaza_backend/consensus_w31/

## 4_ready 無送信の確認・再見積り・開始条件 — done

- 記録: 無送信の確認と再見積もり。開始条件 16 項目が合格。実施日が変わる時は公式資料の確認と ready をやり直す
- ファイル: v4/
- 再開: `python analysis/spatial_step2_pw_v31_ready.py ready`

## 5_d5 実対話 1 班×5 班（承認の後だけ） — done

- 記録: 実対話 1 班×5 班を完遂（28 件・0.7655 米ドル・1,964 秒）。会計と移行の 7 条件が合格。意味の判断は抽出の分析の前に固定
- ファイル: ../nd31-d5-20261224a/, v5/account_d5.json, v5/v5_d5.json
- 再開: `python analysis/spatial_step2_pw_v31_real.py approve d5`

## 6_d3 実対話 1 班×3 班（承認の後、移行の条件が成立した時だけ） — done

- 記録: 実対話 1 班×3 班を完遂（28 件・0.7261 米ドル・1,090 秒）。会計の照合が合格
- ファイル: ../nd31-d3-20261224a/, v5/account_d3.json
- 再開: `env -u PLAZA_API_DISABLED PLAZA_STEP2_REAL_API=nd31-d3-20261224a python analysis/spatial_step2_pw_v31_real.py run d3`

## 7_after 意味の判断・4 条件・追跡・方法と結果書 — done

- 記録: 意味の判断の固定、抽出の照合、4 条件（12 選択を再現）、追跡、診断、結果書と管理文書の更新。残りは終了時の照合だけ
- ファイル: evaluator_only/eval31/, figures/, ../../results_v31_2026-12-24.md
