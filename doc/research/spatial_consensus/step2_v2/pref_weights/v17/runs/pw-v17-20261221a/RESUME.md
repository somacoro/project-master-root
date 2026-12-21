# pw-v17-20261221a 再開の手順

進捗: progress.json（作業単位ごとの状態・出力・再開コマンド）。確定した出力は上書きせず、内容が変われば *.rerunN.json。

| 作業単位 | 内容 | 依存 | 再開コマンド |
|---|---|---|---|
| V17-0_start | 開始状態・依頼の写し・事前登録・進捗 | — | `（リポジトリの直下で）python doc/research/spatial_consensus/step2_v2/pref_weights/v17/protocol/v17_protocol.py; 同 write_prereg_v17.py` |
| V17-1_spec | 期待・指示文・採点の最終点検（重点 10 発話）・別版の修正・変換の文脈 | V17-0_start | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17.py v1 --procs 6` |
| V17-4_send | 送信・精算・停止・再開（偽の送信口・模擬台帳・模擬の承認）と実送信の入口からの通しの経路 | V17-1_spec | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17_send.py design; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17_send.py fake` |
| V17-2a_mock | 模擬の保存応答 M3（M2 と別の構成）と一部の応答を変えた M3x | V17-4_send | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17.py mock` |
| V17-2_batch | 指定した run からの L1〜L4・対・集計の一括採点・拒否と頑健さの確認 | V17-2a_mock | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17.py v2 --procs 6` |
| V17-3_followup | v16 の L1 許容・L2 不合格の 5 変種の切り分けと D15-30 の候補の芝生の広さ（事後の補足） | V17-1_spec | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17.py v3` |
| V17-5_fix | 最終条件の固定・U10 の最終走査・見積り・承認記録 | V17-2_batch・V17-4_send | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17.py u10; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17_send.py estimate; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17.py final; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17_send.py approve --run-id pw-i16-20261221a; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17.py u10（書いた後の再走査）` |
| V17-6_real | 承認の範囲での実抽出（60 発話・各 1 回）と封 | V17-5_fix | `env -u PLAZA_API_DISABLED PLAZA_STEP2_REAL_API=pw-i16-20261221a /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17_send.py real --run-id pw-i16-20261221a --approval ../doc/research/spatial_consensus/step2_v2/pref_weights/v17/protocol/approval/approval_pw-i16-20261221a.json（再開も同じコマンド）` |
| V17-7_analysis | 実応答の採点（事前に固定した版）と分析 | V17-6_real | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17_send.py seal --run-id pw-i16-20261221a; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17.py analysis --procs 6（中で score と同じ batch_score を実応答に適用）` |
| V17-8_docs | 結果書・修論・正本の更新 | V17-7_analysis | `（文書の編集）` |
| V17-8_verify | 終了時の照合・最終の manifest | V17-8_docs | `PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17.py endcheck; PLAZA_API_DISABLED=1 /opt/miniconda3/envs/master-moc/bin/python analysis/spatial_step2_pw_v17.py manifest（最後に 1 回）` |

評価側の詳細（期待・模擬の応答・検出の目印つきの詳細）は evaluator_only/ にだけ置く。共通の記録（progress.json・RESUME.md・検査記録）には件数・状態・安全な識別子だけを書く。
開発版 v17（このディレクトリ、pw-v17-…）と実抽出の run（v17/runs/pw-i16-…）は別の ID・別のディレクトリ。実送信は承認記録・PLAZA_STEP2_REAL_API・PLAZA_API_DISABLED の解除がそろった時だけ。
実送信の run を再開する時は同じコマンドをもう一度実行する（予算・試行の記録・台帳の照合で、送った試行は送り直さない。停止は再起動で解除しない）。
条件の固定ファイル（protocol/diag17_*.json・send/design17.json・承認記録）は一度だけ書く。作り直す時は版を分ける。
